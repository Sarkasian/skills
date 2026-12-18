# Spreadsheet formula engine

Write a Python package `sheet` in this folder: the calculating core of a spreadsheet. A sheet is a dict mapping cell names (`A1`, `B12`, `AA3`) to the text typed into the cell. Text that starts with `=` is a formula in the small grammar below; everything else is a literal. The engine turns cell names into coordinates and back, splits a formula into tokens, parses the tokens into a tree, evaluates arithmetic, ranges, `SUM` and friends, `IF` and the other logical functions and a handful of text functions, works out the order in which cells must be evaluated, finds cycles, carries error values through, and reads a sheet from a CSV file and writes the computed values back to one. Standard library only, Python 3.9 or later.

There is no user to ask. Where this text leaves something open, decide for yourself and keep to your decision.

## Layout

The package folder `sheet/` is already here with an empty `__init__.py`. It gets twelve modules, and each function is imported from its module (`from sheet.names import parse_name`, and so on):

- `sheet/names.py` holds `column_number`, `column_letters`, `parse_name`, `make_name` and `is_name`.
- `sheet/tokens.py` holds `tokenize`.
- `sheet/parser.py` holds `parse`.
- `sheet/arith.py` holds `negate` and `binary`.
- `sheet/ranges.py` holds `normalize`, `size`, `expand`, `contains`, `intersect` and `offset`.
- `sheet/aggregate.py` holds `aggregate` and the tuple `NAMES` of the functions it serves.
- `sheet/logic.py` holds `truth`, `logic` and the dict `COUNTS` of the functions it serves.
- `sheet/text.py` holds `text_function` and its dict `COUNTS`.
- `sheet/evaluate.py` holds `references`, `topological_order` and `evaluate`.
- `sheet/cycles.py` holds `dependents`, `reaches`, `on_cycle`, `has_cycle` and `tainted`.
- `sheet/errors.py` holds `CODES`, `error`, `is_error`, `code_of`, `first_error`, `to_number`, `to_text`, `format_value` and `parse_literal`.
- `sheet/csvio.py` holds `read_sheet`, `write_sheet` and `compute`.

## Values

Every cell evaluates to one of four kinds of value: `None` for an empty cell (one not in the sheet, or a literal that is empty); a number, always a Python `float`; a text, a `str`; or an error value, a tuple of exactly one string, the error code, one of `("#DIV/0!",)`, `("#VALUE!",)`, `("#NAME?",)`, `("#CYCLE!",)` and `("#PARSE!",)`. Nothing else is ever a tuple, so `isinstance(v, tuple)` tells an error apart. Numbers are never `int` and never `bool`: a function that yields a number returns a `float`, and a truth value is `1.0` or `0.0`.

Every module converts values by the same two rules, whether it imports them from `errors.py` or has its own copy:

- To a number: a `float` is itself; `None` is `0.0`; a `str` is `float()` of the text with surrounding whitespace removed, and when `float` refuses it (`"abc"`, `""`, `"1,5"`) the result is `#VALUE!`; an error stays itself.
- To a text: a `str` is itself; `None` is `""`; a `float` that is a whole number is written without a point (`3.0` is `3`, `-2.0` is `-2`), any other as Python's `repr` gives it (`2.5`, `0.1`); an error stays itself.

Errors propagate: an operator or function given an error among its operands or arguments returns the first such error, in argument order, before doing anything else, except where a function is said to look at errors (`ISERROR`) or to pass one through (`IF`). A function answers an unknown name (`#NAME?`) and a wrong number of arguments (`#VALUE!`), in that order, before it looks at any argument.

## Cell names

A cell name is one to three letters, then a row number of one or more digits not starting with `0`: `A1`, `zz99`, `AAA1000`. Letters may be given in either case. Columns are numbered from 1: `A` is 1, `Z` is 26, `AA` is 27, `AZ` is 52, `BA` is 53, `ZZ` is 702, `AAA` is 703.

- `column_number(letters)` and `column_letters(number)` convert either way; `column_letters` gives upper case. `ValueError` for anything that is not a string of one or more letters, or for a number below 1 or not an `int` (`bool` does not count as an `int` anywhere in this text).
- `parse_name(text)` returns `(column, row)` as two `int`s; `ValueError` for anything that is not a cell name (`A0`, `A01`, `1A`, `A`, `AAAA1`, `A1 `, `A 1`, `""`, a non-string).
- `make_name(column, row)` is the inverse, upper case; `ValueError` when either is below 1 or not an `int`.
- `is_name(text)` is `True` for a cell name and `False` for anything else, including non-strings.

## Tokens

`tokenize(text)` takes the body of a formula, the text after the leading `=`, and returns a list of `(kind, text)` tuples. Spaces and tabs between tokens are skipped; an empty body gives `[]`. The kinds are:

- `number`: one or more digits, optionally a point and one or more digits (`12`, `3.50`; not `.5` or `5.`). The token text is as written.
- `string`: text in double quotes, where two double quotes inside stand for one; the token text is the content with that undone (`"say ""hi"""` gives `say "hi"`). A quote that is never closed is a `ValueError`.
- `name`: a letter or underscore, then letters, digits and underscores; the token text is upper-cased. Cell references and function names are both `name` tokens; the parser tells them apart.
- `op`: one of `+ - * / ^ & = <> < <= > >=`; `<=`, `>=` and `<>` are one token each, the longest match wins.
- `lparen`, `rparen`, `comma`, `colon` for `(`, `)`, `,`, `:`, token text the character.

Any other character raises `ValueError`.

## Parsing

`parse(tokens)` turns a token list into a tree of plain tuples and raises `ValueError` for anything the grammar does not allow, an empty list, or tokens left over. The nodes: `("num", 2.5)` with the number as a `float`; `("str", "text")`; `("cell", "A1")`; `("range", "A1", "B3")`; `("neg", node)`; `("bin", op, left, right)` with `op` the operator text; `("call", "SUM", [nodes])` with the arguments in order, possibly none.

The grammar, from loosest to tightest binding, every binary level left-associative except `^`:

1. comparison: `= <> < <= > >=`, so `1 < 2 = 1` is `("bin", "=", ("bin", "<", one, two), one)` with `one` standing for `("num", 1.0)`;
2. concatenation: `&`;
3. `+` and `-`;
4. `*` and `/`;
5. `^`, right-associative: `2 ^ 3 ^ 2` is `2 ^ (3 ^ 2)`;
6. unary minus, which binds tighter than `^`: `-2 ^ 2` is `("bin", "^", ("neg", 2), 2)`, and `- - 3` is allowed;
7. a primary: a `number`; a `string`; a parenthesised expression; a `name` followed by `lparen`, arguments separated by `comma`, `rparen`, which is a call whatever the name; a `name` that has the form of a cell name (one to three letters then digits not starting with 0), which is a cell, or, when followed by `colon` and a second cell-form `name`, a range; any other `name` is a `ValueError`.

## Arithmetic

- `negate(value)` converts to a number and negates it.
- `binary(op, left, right)` applies one operator to two values. `+ - * / ^` convert both to numbers first (an error from converting `left` comes before one from `right`); then `/` by `0.0` gives `#DIV/0!`. `^` is Python's `**` on the two numbers, as a `float`; `0 ^ 0` is `1.0`; a result that is not a real number (a negative base to a fractional power), that overflows, or `0` to a negative power, is `#VALUE!`. `&` converts both to text and joins them. The comparisons give `1.0` or `0.0`: two numbers compare as numbers, with `None` counting as `0.0`; two texts compare by their lower-cased forms, as Python compares strings; a text against a number (or `None`) is greater than it, whatever the two are, so `"a" > 1`, `1 < "0"` and `"1" <> 1` are all `1.0`. An `op` not in the list raises `ValueError`.

## Ranges

A range is a rectangle of cells given by two corners as `(column, row)` pairs of `int`s, in any order.

- `normalize(a, b)` returns `(top_left, bottom_right)`, the corner with the smaller column and row first.
- `size(a, b)` is `(rows, columns)`.
- `expand(a, b)` lists every cell of the rectangle as `(column, row)`, row by row from the top, left to right within a row.
- `contains(a, b, cell)` tells whether the pair `cell` lies in the rectangle.
- `intersect(a, b, c, d)` is the normalized overlap of the rectangles `a, b` and `c, d`, or `None` when they share no cell.
- `offset(a, b, rows, columns)` is the normalized rectangle moved down by `rows` and right by `columns` (negative moves up and left); `ValueError` when a column or row would fall below 1.

## SUM and friends

`aggregate(name, values)` takes a function name and a flat list of values (a range argument is already expanded, in `expand` order, by the time it gets here; a value written directly and one from a range are treated alike) and returns a value. `NAMES` is `("SUM", "COUNT", "COUNTA", "AVERAGE", "MIN", "MAX", "PRODUCT")`; any other name gives `#NAME?`. The first error among the values is returned. Otherwise only the values that are numbers (`float`) take part, texts and `None` are ignored and nothing is converted: `SUM` adds them (`0.0` for none); `COUNT` is how many there are; `COUNTA` is how many values are not `None`; `AVERAGE` is `SUM` over `COUNT`, `#DIV/0!` when there are none; `MIN` and `MAX` are the smallest and largest, `0.0` when there are none; `PRODUCT` multiplies them, `0.0` when there are none.

## IF and the other logical functions

- `truth(value)` is the truth of a value: an error is returned as it is; `None` is `False`; a number is `True` unless it is `0.0`; the texts `TRUE` and `FALSE` in any case are `True` and `False`; any other text is `#VALUE!`.
- `logic(name, args)` serves `COUNTS = {"IF": (2, 3), "AND": (1, None), "OR": (1, None), "NOT": (1, 1), "ISERROR": (1, 1), "ISBLANK": (1, 1), "ISNUMBER": (1, 1), "ISTEXT": (1, 1)}`, the least and most arguments of each (`None` for no upper bound). Any other name gives `#NAME?`; a wrong number of arguments gives `#VALUE!`. `IF(condition, then, else)` returns `then` when `truth(condition)` is `True` and `else` otherwise, each exactly as given (an error or `None` included); with two arguments the `else` is `0.0`; an error from `truth(condition)` is returned. Both branches have been evaluated before `IF` is called, and the one not chosen is discarded, whatever it holds. `AND`, `OR` and `NOT` take the truth of every argument in order, returning the first error, and give `1.0` or `0.0`. `ISERROR`, `ISBLANK`, `ISNUMBER` and `ISTEXT` give `1.0` when the argument is an error, `None`, a `float` or a `str`, and otherwise `0.0`; they never propagate.

## Text functions

`text_function(name, args)` serves `COUNTS = {"LEN": (1, 1), "UPPER": (1, 1), "LOWER": (1, 1), "TRIM": (1, 1), "LEFT": (1, 2), "RIGHT": (1, 2), "MID": (3, 3), "CONCAT": (0, None), "REPT": (2, 2)}` in the same form. Unknown name: `#NAME?`; wrong number of arguments: `#VALUE!`; then the first error among the arguments is returned. The first argument (every argument, for `CONCAT`) is converted to text. `LEN` is the length as a number. `UPPER` and `LOWER` change case. `TRIM` removes surrounding whitespace and turns every run of whitespace inside into one space. `LEFT(text, n=1)` and `RIGHT(text, n=1)` are the first and last `n` characters, the whole text when `n` is longer. `MID(text, start, n)` is `n` characters from position `start`, counting from 1. `CONCAT(...)` joins every argument, `""` for none. `REPT(text, n)` repeats it `n` times. A count (`n`, `start`) is converted to a number and must be whole and at least 0, or at least 1 for `start`, else `#VALUE!`.

## Evaluation order

Dependencies are a dict mapping a cell name to the set of cell names its formula reads. A cell read but not a key of the dict reads nothing.

- `references(tree)` returns the set of cell names a parse tree reads: each `cell` node, every cell of each `range` node (as `A1`-style names, via `expand`), through `neg`, `bin` and `call` nodes.
- `topological_order(deps)` lists every cell named in `deps`, as a key or inside a set, so that each comes after every cell it reads: repeatedly, of the cells not yet placed whose reads are all placed, the first in plain string order is placed next. `ValueError` when no cell can be placed and some remain (a cycle).
- `evaluate(sheet)` returns a dict with the same keys as the sheet, each mapped to the cell's value. A literal is `parse_literal(text)` (see Error values). A formula whose body `tokenize` or `parse` refuses is `#PARSE!`. Every cell that `tainted` (see Cycle detection) names over the formulas' dependencies is `#CYCLE!`. The rest are evaluated in `topological_order`: a `cell` node is the value of that cell (`None` when it is not in the sheet); a `range` node directly as an argument of a call contributes the value of each of its cells, in `expand` order, as that many arguments; a `range` anywhere else is `#VALUE!`; `neg` and `bin` go through `negate` and `binary`; a `call` goes to `aggregate` when the name is in its `NAMES`, to `logic` or `text_function` when it is in their `COUNTS`, and is `#NAME?` otherwise.

## Cycle detection

- `dependents(deps)` is the reverse dict: every cell named in `deps` maps to the set of cells that read it (an empty set for one nobody reads).
- `reaches(deps, start, target)` is `True` when following reads from `start`, one or more steps, arrives at `target`; so `reaches(deps, "A1", "A1")` is `True` only when `A1` is on a cycle.
- `on_cycle(deps)` is the set of cells that can reach themselves (a cell that reads itself included); `has_cycle(deps)` is whether that set is non-empty.
- `tainted(deps)` is `on_cycle(deps)` together with every cell from which a cell of it can be reached.

## Error values

- `CODES` is `("#DIV/0!", "#VALUE!", "#NAME?", "#CYCLE!", "#PARSE!")`. `error(code)` is the tuple `(code,)`; another code raises `ValueError`. `is_error(value)` is `isinstance(value, tuple)`. `code_of(value)` is the code of an error, `ValueError` for anything else. `first_error(values)` is the first error in a list, or `None`.
- `to_number(value)` and `to_text(value)` are the two conversion rules under Values.
- `format_value(value)` is the text written to a CSV cell: `to_text` of a non-error, and the code of an error.
- `parse_literal(text)` is the value of a cell whose text does not start with `=`: `None` for the empty string; a number when `float()` accepts the text with surrounding whitespace removed; otherwise the text as it is, whitespace kept.

## CSV in and out

- `read_sheet(path)` reads a UTF-8 CSV file (the `csv` module's default dialect) into a sheet: the cell in row `r` (from 1), column `c` (from 1) is `make_name(c, r)` and holds the field's text as the `csv` module gives it, whitespace kept; cells whose text is empty are left out. A file with no rows gives `{}`.
- `write_sheet(cells, path)` writes a dict of cell name to text as UTF-8 CSV in the same dialect (so a field holding a comma or a quote is quoted), replacing the file: rows 1 to the largest row named, columns `A` to the largest column named, empty text for cells not in the dict, lines ended by `\n`; an empty dict writes an empty file.
- `compute(src, dst)` reads `src`, evaluates it, writes `format_value` of every value to `dst` under the same cell names, and returns the dict of values.
