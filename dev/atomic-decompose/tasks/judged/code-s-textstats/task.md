# Text statistics

Write a small Python package `textstats` in this folder that measures a piece of text: how long it is and which words it uses most. It is used from Python and from the command line. Standard library only, Python 3.9 or later. Importing the package or any of its modules must do nothing on its own; the command line runs only through `python3 -m textstats`.

There is no user to ask. Where this text leaves something open, decide for yourself and keep to your decision.

## Layout

The package folder `textstats/` is already here with an empty `__init__.py`. It gets three modules:

- `textstats/counts.py` holds `count_text`.
- `textstats/words.py` holds `top_words`.
- `textstats/cli.py` holds `main(argv=None)`, the command line, and `textstats/__main__.py` runs it, so that `python3 -m textstats ...` works from this folder.

So `from textstats.counts import count_text` and `from textstats.words import top_words` are how the functions are imported.

## Counts

`count_text(text)` takes a string and returns a dict with three integer entries:

- `"lines"`: the number of lines. Every newline character ends a line, and text after the last newline, when there is any, is one more line. So `""` has 0 lines, `"a"` has 1, `"a\n"` has 1, `"a\nb"` has 2 and `"a\n\n"` has 2.
- `"words"`: the number of words. A word is a maximal run of characters that are not whitespace, exactly what `str.split()` gives, so `"end."` is one word and punctuation stays attached.
- `"characters"`: the length of the string, `len(text)`, newlines included.

## Most common words

`top_words(text, n=10)` returns the `n` most frequent words of the text as a list of `(word, count)` tuples, most frequent first. The words are found as above, then each is lowercased and stripped of leading and trailing characters that are neither letters nor digits (`str.isalnum()` decides; characters inside the word stay, so `don't` keeps its apostrophe and `e-mail` keeps its hyphen). A word that is empty after stripping is dropped. Words with the same count are ordered alphabetically by plain string comparison of the lowercased, stripped word. When the text has fewer than `n` distinct words, the list is shorter; with `n` of 0 it is empty. For example `top_words("Hello, hello! Bye.", 10)` is `[("hello", 2), ("bye", 1)]`.

## Command line

```
python3 -m textstats [--json] [--top N] FILE
```

reads `FILE` as UTF-8 and prints its statistics to standard output. `--top N` says how many of the most common words to list; the default is 5. `N` must be an integer of 0 or more. The options may come in any order before or after `FILE`. `main(argv)` takes the arguments as a list of strings (`None` means the process's own arguments) and returns the exit status; `__main__.py` exits with it.

Plain output (without `--json`) is these lines, each ended by a newline:

```
lines: 3
words: 12
characters: 70
top words:
the 3
cat 2
```

That is: `lines: `, `words: ` and `characters: ` each followed by the count from `count_text`; then the line `top words:`; then one line per listed word, the word, one space, its count, in the order `top_words` gives. With no words to list, nothing follows the `top words:` line.

With `--json`, the output is one JSON object followed by a newline and nothing else: the keys `lines`, `words` and `characters` with their integer counts, and `top_words`, a list of two-element lists `[word, count]` in the same order as the plain output. Nothing else is printed.

When `FILE` cannot be read, print `error: cannot read FILE` (with the path given) to standard error, print nothing to standard output, and exit with status 1. When the arguments are wrong (no `FILE`, an unknown option, or a `--top` value that is not an integer of 0 or more), print a message to standard error and exit with status 2. On success exit with status 0.

`sample.txt` in this folder is a text to try the command on; leave it as it is.
