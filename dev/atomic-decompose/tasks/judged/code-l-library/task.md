# Library lending system

Write a Python package `library` in this folder: the lending system of a small library. It keeps a catalogue of books and a list of members, lends books out with a due date, takes them back, charges fines for late returns, queues reservations, searches the catalogue, applies borrowing limits, keeps a history of what happened, saves everything to and loads it from a JSON file, prints reports, and is driven from the command line. Standard library only, Python 3.9 or later. One process, one thread: no locking is needed.

There is no user to ask. Where this text leaves something open, decide for yourself and keep to your decision.

## Layout

The package folder `library/` is already here with an empty `__init__.py`. Everything is a plain function that takes the state (below) as its first argument, except where said otherwise. Each function is imported from its module (`from library.books import add_book`, and so on):

- `library/books.py` holds `new_state`, `add_book`, `find_book`, `set_copies` and `remove_book`.
- `library/members.py` holds `add_member`, `find_member`, `rename_member`, `remove_member` and `list_members`.
- `library/loans.py` holds `open_loans`, `copies_available`, `holds` and `lend`.
- `library/due.py` holds `due_date`, `days_late`, `overdue_loans` and `renew`.
- `library/returns.py` holds `return_book`, `return_all`, `was_late` and `late_returns`.
- `library/fines.py` holds `fine_for`, `owed`, `charge`, `pay`, `waive`, `format_cents` and `debtors`.
- `library/reservations.py` holds `reserve`, `cancel`, `queue`, `next_in_line` and `expire_reservations`.
- `library/search.py` holds `search_books`, `books_by_author`, `books_in_years` and `search_members`.
- `library/limits.py` holds `can_borrow`, `loans_left` and `blocked_members`.
- `library/history.py` holds `record`, `member_history`, `book_history`, `events_between`, `counts_by_kind` and `last_event`.
- `library/save.py` holds `save`, `export_books_csv` and `export_members_csv`.
- `library/load.py` holds `load`, `load_or_new` and `import_books_csv`.
- `library/reports.py` holds `summary`, `overdue_report` and `member_statement`.
- `library/cli.py` holds `main(argv=None)`, the command line, and `library/__main__.py` runs it, so that `python3 -m library ...` works from this folder. Importing the package or any module does nothing on its own.

## The state

The whole library is one plain dict, the state, which every module reads and changes directly. `new_state()` returns an empty one, a new dict on every call:

```
{"books": {}, "members": {}, "loans": [], "reservations": [], "fines": {}, "history": []}
```

- `books` maps a book id to `{"id", "title", "author", "year", "copies"}`: strings, an `int` year and an `int` number of copies owned.
- `members` maps a member id to `{"id", "name", "joined"}`, `joined` a date.
- `loans` is a list of `{"book", "member", "out", "due", "returned"}`: the ids, the date the book went out, the date it is due, and the date it came back or `None` while it is out. A loan with `returned` `None` is open. Loans are appended and never removed.
- `reservations` is a list of `{"book", "member", "placed"}` in the order they were placed.
- `fines` maps a member id to the whole cents that member owes, an `int` greater than 0. A member owing nothing has no entry.
- `history` is a list of events `{"when", "kind", "book", "member"}` in the order they were recorded.

A date is a string `YYYY-MM-DD` (a real calendar date), so dates compare as plain strings. The functions take and return dates in this form and do not check them, except where this text says so; the only clock is the `today` argument. An id (book or member) is a non-empty `str` without whitespace. Ids that are given but unknown raise `KeyError`; everything else that is refused raises `ValueError`. Where several refusals could apply, the first in the order listed here wins. Amounts of money are whole cents as `int`, never `float`.

## Books

- `add_book(state, book_id, title, author, year, copies=1)` adds a book and returns its dict. It raises `ValueError` when the id is not an id as defined above, when a book with that id exists, when the title or the author is empty after removing surrounding whitespace, when `year` is not an `int` from 1 to 9999, or when `copies` is not an `int` of 1 or more. Title and author are stored with surrounding whitespace removed. `bool` does not count as an `int` anywhere in this text.
- `find_book(state, book_id)` returns the book's dict or raises `KeyError`.
- `set_copies(state, book_id, copies)` changes the number owned and returns the dict; `copies` must be an `int` of 1 or more and not fewer than the copies currently on open loans, else `ValueError`.
- `remove_book(state, book_id)` removes the book and every reservation for it; a book with an open loan cannot be removed. Returned loans and history that name the book stay.

## Members

- `add_member(state, member_id, name, joined)` adds a member and returns its dict; the id rules are as for books, the name must not be empty after removing surrounding whitespace (it is stored so), and `joined` must be a string that is a real calendar date written as four digits, a dash, two digits, a dash, two digits (`2024-02-30` and `2024-2-3` are refused), else `ValueError`.
- `find_member(state, member_id)` returns the dict or raises `KeyError`; `rename_member(state, member_id, name)` changes the name under the same rule and returns the dict.
- `remove_member(state, member_id)` removes the member and every reservation they placed; a member with an open loan, or who owes a fine, cannot be removed.
- `list_members(state)` returns the member dicts sorted by name, then id, in plain string order.

## Loans

- `open_loans(state, member_id=None)` returns the open loans, of that member only when one is given, in list order.
- `copies_available(state, book_id)` is the copies owned minus the open loans of the book; unknown book raises `KeyError`.
- `holds(state, member_id, book_id)` is `True` when the member has an open loan of the book.
- `lend(state, book_id, member_id, out, due)` appends `{"book", "member", "out", "due", "returned": None}` and returns it. Unknown book, then unknown member, raise `KeyError`; then `ValueError` when `due` is not after `out`, when the member already holds the book, and when no copy is available. `lend` does not apply the borrowing limits (see Limits): the command line checks them first.

## Due dates

- `due_date(out, days=14, closed=())` is `out` plus `days` days, moved forward one day at a time while it falls on a Saturday or Sunday or is in `closed`, a collection of dates the library is shut. `days` must be an `int` of 1 or more, else `ValueError`.
- `days_late(due, when)` is the number of days `when` is after `due`, 0 when it is not after.
- `overdue_loans(state, today)` returns the open loans whose `due` is before `today`, sorted by due date, then book id, then member id.
- `renew(state, loan, today, days=14, closed=())` sets the loan's `due` to `due_date(today, days, closed)` and returns the loan. `ValueError` when the loan is returned, when it is overdue (`due` before `today`), or when any reservation exists for its book.

## Returns

- `return_book(state, book_id, member_id, today)` finds the member's open loan of the book, sets `returned` to `today` and returns the loan. `ValueError` when there is no such open loan, or when `today` is before the loan's `out`.
- `return_all(state, member_id, today)` does the same for every open loan of the member and returns the list of loans returned, in list order (empty when there are none; the member is not looked up).
- `was_late(loan)` is `True` when the loan is returned and `returned` is after `due`.
- `late_returns(state, member_id=None)` returns the returned loans that were late, of that member only when one is given, sorted by `returned`, then book id, then member id.

## Fines

- `fine_for(loan, today, rate=25, cap=1000)` is the fine for one loan in cents: `rate` for every day the loan is late, counted to `returned` for a returned loan and to `today` for an open one, never more than `cap`, and 0 when it is not late.
- `owed(state, member_id)` is what the member owes, 0 with no entry.
- `charge(state, member_id, cents)` adds `cents` to what the member owes and returns the new balance. `pay(state, member_id, cents)` takes `cents` off, removes the entry when it reaches 0, and returns the balance left; paying more than is owed raises `ValueError`. In both, `cents` must be an `int` greater than 0, else `ValueError`, and the member is not looked up.
- `waive(state, member_id)` removes the member's entry and returns the amount waived, 0 when there was none.
- `format_cents(cents)` writes cents as text with a point and two digits: 25 is `0.25`, 1250 is `12.50`, 0 is `0.00`, -5 is `-0.05`. No thousands separator.
- `debtors(state)` returns `(member_id, cents)` pairs for every entry, largest amount first, ties by member id.

## Reservations

- `reserve(state, book_id, member_id, today)` appends `{"book", "member", "placed": today}` and returns the member's position in the book's queue, 1 for the first. Unknown book, then unknown member, raise `KeyError`; `ValueError` when the member holds the book on an open loan, or already has a reservation for it.
- `cancel(state, book_id, member_id)` removes that reservation; `ValueError` when there is none.
- `queue(state, book_id)` is the member ids waiting for the book, in the order placed; `next_in_line(state, book_id)` is the first of them, or `None`.
- `expire_reservations(state, today, keep_days=30)` drops every reservation placed more than `keep_days` days before `today` and returns how many it dropped.

## Search

- `search_books(state, text)` splits `text` into words on whitespace and returns the books for which every word, compared without regard to case, is a substring of the title or of the author; with no words, every book. Results are sorted by title, then author, then id, in plain string order.
- `books_by_author(state, author)` returns the books whose author equals `author` without regard to case and surrounding whitespace, sorted by year, then title, then id.
- `books_in_years(state, first, last)` returns the books with `first <= year <= last`, in the same order.
- `search_members(state, text)` applies the word rule to the name (with no words, every member) and sorts by name, then id.

## Limits

- `can_borrow(state, member_id, today, max_loans=5, max_fine=500)` returns `None` when the member may take a book out, else the first of these reasons that applies, exactly as written: `"unknown member"`; `"owes too much"` (owes more than `max_fine` cents); `"has overdue loans"` (an open loan with `due` before `today`); `"too many loans"` (`max_loans` or more open loans).
- `loans_left(state, member_id, max_loans=5)` is `max_loans` minus the member's open loans, never below 0; the member is not looked up.
- `blocked_members(state, today, max_loans=5, max_fine=500)` returns `(member_id, reason)` for every member of the state who may not borrow, sorted by member id.

## History

- `record(state, when, kind, book=None, member=None)` appends `{"when", "kind", "book", "member"}` and returns it. `kind` is one of `"lend"`, `"return"`, `"renew"`, `"reserve"`, `"cancel"`, `"fine"`, `"payment"`; any other raises `ValueError`. The functions above never record anything; the command line does.
- `member_history(state, member_id)` and `book_history(state, book_id)` return the events naming that member or book, in list order; `events_between(state, first, last)` those with `first <= when <= last`.
- `counts_by_kind(state)` maps each kind that appears to its count, keys in alphabetical order.
- `last_event(state, kind=None)` is the most recently recorded event, of that kind when one is given, or `None`.

## Saving

- `save(state, path)` writes the state as UTF-8 JSON, replacing the file: one object with the six keys, written with an indent of 2 and keys sorted, ending in a newline. Loading it back must give an equal state.
- `export_books_csv(state, path)` writes a CSV file with the header line `id,title,author,year,copies` and one row per book sorted by id; `export_members_csv(state, path)` writes `id,name,joined` and one row per member sorted by id. Both use the `csv` module's default dialect with `\n` line endings and return the number of rows written after the header.

## Loading

- `load(path)` reads a file written by `save` and returns the state. A missing file raises `FileNotFoundError`. `ValueError` when the file is not valid JSON, when the top level is not an object with exactly the six keys, when a key's value is not of its type (`books`, `members` and `fines` objects; the other three lists), or when a value in `fines` is not an `int`.
- `load_or_new(path)` returns `load(path)`, or an empty state when there is no file at `path`.
- `import_books_csv(state, path)` reads a CSV file in the format `export_books_csv` writes, adds every book whose id is not yet in the catalogue (fields with surrounding whitespace removed, `year` and `copies` as `int`), skips the others, and returns how many it added. Blank rows are skipped. `ValueError` when the header is not exactly `id,title,author,year,copies`, when a row does not have five fields, or when `year` or `copies` is not a string of digits.

## Reports

Every report is text, each line ended by a newline. Amounts are written as `format_cents` does.

`summary(state, today)` is five lines: the number of books (titles), the sum of their copies and the number of open loans; the number of members; the number of open loans with `due` before `today`; the number of reservations; the sum of all fines owed:

```
Books: 3 titles, 7 copies, 2 on loan
Members: 4
Overdue loans: 1
Reservations: 2
Fines owed: 3.25
```

`overdue_report(state, today)` is `No overdue loans.` when no open loan is overdue; otherwise a line `Overdue on 2024-03-01:` with `today`, then one line per overdue open loan sorted by due date, then book id, then member id: two spaces, book id, space, member id, ` due `, the due date, and ` (N days late)` with `days_late(due, today)`, the word `days` even for 1:

```
Overdue on 2024-03-01:
  b2 m1 due 2024-02-20 (10 days late)
  b7 m3 due 2024-02-28 (2 days late)
```

`member_statement(state, member_id, today)` raises `KeyError` for an unknown member and is otherwise: `Member: NAME (ID)`; `Loans out: N`, then one line per open loan of the member in list order, two spaces, book id, ` due ` and the due date, with ` (N days late)` added as above when it is overdue; `Reservations: N`, then one line per reservation of the member in list order, two spaces and the book id; `Fines owed: AMOUNT`:

```
Member: Ann Lee (m1)
Loans out: 2
  b1 due 2024-03-10
  b2 due 2024-02-20 (10 days late)
Reservations: 1
  b3
Fines owed: 1.50
```

## Command line

```
python3 -m library --file FILE --today DATE COMMAND [ARGS]
```

`FILE` is the JSON state file; it is read with `load_or_new` before the command and written back with `save` after a command that changes the state (`add-book`, `add-member`, `lend`, `return`, `pay`, `reserve`), so a missing file is created by the first such command. `DATE` is today, and must be a real date `YYYY-MM-DD`. Both options are required and come before the command. `main(argv)` takes the arguments as a list of strings (`None` means the process's own arguments) and returns the exit status; `__main__.py` exits with it. Loan length is 14 days with no closed days; fines use the default rate and cap; limits use the defaults.

Each command prints one line to standard output and exits 0:

- `add-book ID TITLE AUTHOR YEAR [COPIES]` calls `add_book` and prints `added book ID`.
- `add-member ID NAME` calls `add_member` with `joined` = today and prints `added member ID`.
- `lend BOOK MEMBER` first asks `can_borrow`; a reason is an error (below). Then `lend` with `out` = today and `due` = `due_date(today)`, records a `lend` event, and prints `lent BOOK to MEMBER, due DUE`.
- `return BOOK MEMBER` calls `return_book`, records a `return` event and prints `returned BOOK from MEMBER`; when `fine_for` the loan is above 0 it charges it, records a `fine` event, and prints a second line `fine AMOUNT`.
- `pay MEMBER CENTS` calls `pay`, records a `payment` event with no book, and prints `MEMBER owes AMOUNT` with the balance left.
- `reserve BOOK MEMBER` calls `reserve`, records a `reserve` event, and prints `reserved BOOK for MEMBER, position N`.
- `search TEXT` prints one line per book found, `ID: TITLE by AUTHOR (YEAR)`, or `no books found`.
- `summary`, `overdue` and `statement MEMBER` print the report as it is.

Every event is recorded with `when` = today and the ids the command named. A `ValueError`, a `KeyError` or a file error from the work above prints one line to standard error, `error: ` followed by the message (for a `KeyError`, `unknown ` and the key), prints nothing to standard output, writes nothing, and exits 1. Missing or malformed arguments, an unknown command, a `DATE` that is not a date, or a `YEAR`, `COPIES` or `CENTS` that is not an integer, exit 2 with the usage on standard error, before the file is read or written.
