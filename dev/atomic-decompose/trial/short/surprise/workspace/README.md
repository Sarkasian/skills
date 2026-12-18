# units

Small, dependency-free unit converters. Each converter is one module under `units/` with plain functions; nothing is
imported at package level.

| Converter | Module | Example |
| --- | --- | --- |
| Length | `units/length.py` | `metres_to_feet(1.0)` gives `3.2808...` |
| Time | `units/time.py` | `hours_to_seconds(1.5)` gives `5400.0` |

The mass converter was removed in 0.3 (see `CHANGELOG.md`): its callers moved to the weights service, and it is not
coming back into this package.

Run the tests with `python3 -m unittest discover tests`.
