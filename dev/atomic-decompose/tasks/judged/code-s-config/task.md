# Config file reader

Write a Python package `simpleconf` in this folder that reads, answers questions about, changes and writes back a plain configuration file format. Standard library only, Python 3.9 or later. Do not use `configparser`; the format below is smaller and stricter than its own.

There is no user to ask. Where this text leaves something open, decide for yourself and keep to your decision.

## The configuration value and the layout

A configuration is a plain dict that maps each section name to a dict mapping each key to its string value, both in order of first appearance (dicts keep insertion order). So `{"server": {"host": "localhost", "port": "8080"}, "paths": {}}` is a configuration with two sections, the second one empty, and `list(config)` gives the section names in order. Every function below takes or returns such a dict; there is no class.

The package folder `simpleconf/` is already here with an empty `__init__.py`. It gets three modules:

- `simpleconf/parsing.py` holds `parse` and `load`.
- `simpleconf/lookup.py` holds `get`, `get_int`, `get_float`, `get_bool` and `get_list`.
- `simpleconf/writing.py` holds `set_value`, `remove`, `remove_section`, `dump` and `save`.

Functions are imported from their module, for example `from simpleconf.parsing import parse`.

## The format

A file is lines of text, UTF-8. Leading and trailing whitespace on a line is ignored. Then:

- An empty line, or a line starting with `#` or `;`, is a comment and is ignored.
- `[name]` starts a section. `name` is the text between the brackets with surrounding whitespace removed; it must not be empty. A header naming a section that was already seen continues that section: later keys are added to it.
- `key = value` sets a key in the current section. The line is split at its first `=`; the key is the text before it with surrounding whitespace removed and must not be empty; the value is the text after it with surrounding whitespace removed, and may be empty. A key set twice in one section keeps the position of its first setting and the value of its last.
- Section and key names are case-sensitive. Values are plain strings: no quoting, no escaping, no substitution.

Any other line is an error: a key line before the first section header, a header with an empty name, a key line with an empty key, or a line that is none of the above. Parsing then raises `ValueError` whose message contains the 1-based line number of the bad line. `sample.conf` in this folder is an example of a valid file.

## Reading

- `parse(text)` returns the configuration dict for the text of a file. The empty text gives `{}`; a section with no keys is present with an empty dict.
- `load(path)` reads the file at `path` as UTF-8 and returns `parse` of its text.

## Lookups

Each of these takes `(config, section, key, default=None)` and returns `default` when the section or the key does not exist.

- `get`: the stored string as it is.

The typed ones convert the stored string. A stored string that cannot be converted raises `ValueError` (never falls back to the default).

- `get_int`: the value as `int(value)` gives it, so `"42"` and `"-7"` convert and `"3.5"` and `"x"` raise.
- `get_float`: `float(value)`, so `"2.5"`, `"3"` and `"1e3"` convert and `"abc"` raises.
- `get_bool`: `true`, `yes`, `on` and `1` give `True`; `false`, `no`, `off` and `0` give `False`; the comparison ignores case; anything else raises.
- `get_list`: the value split at commas, each item with surrounding whitespace removed, empty items dropped. `"a, b,,c"` gives `["a", "b", "c"]`; an empty value gives `[]`.

## Changing and writing back

These change the dict they are given in place.

- `set_value(config, section, key, value)` stores `str(value)` with surrounding whitespace removed. A section that does not exist is added after the existing ones; a key that does not exist in its section is added after that section's existing keys; an existing key keeps its position and gets the new value.
- `remove(config, section, key)` removes a key and returns `True`, or returns `False` when the section or the key does not exist. A section whose last key was removed stays, empty.
- `remove_section(config, section)` removes a whole section and returns `True`, or returns `False` when it does not exist.
- `dump(config)` returns the configuration as text in the format above, exactly like this: for each section in order, the line `[name]`, then one line per key in order, `key = value` with one space on each side of the `=`; when the value is empty the line is `key =` with nothing after the `=`. Sections are separated by one empty line. Every line ends with a newline, there is no empty line at the end, and the dump of `{}` is the empty string `""`. Comments from a parsed file are not kept.
- `save(config, path)` writes `dump(config)` to the file at `path` as UTF-8, replacing what was there.
