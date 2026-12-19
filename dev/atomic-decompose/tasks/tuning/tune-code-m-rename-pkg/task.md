# Rename the package

The package `pkg` in this folder prices a shopping basket: six modules, a few checks of its own (`python3 -m unittest` runs them from this folder) and `README.md`. Rename the package to `basket`, and its function `calc_total` to `compute_total`, everywhere: in the six modules, in the checks and in the README. Behaviour does not change: every function does after the rename what it does now, and `compute_total` accepts and returns what `calc_total` did. Afterwards `python3 -m unittest` passes from this folder, `python3 -m basket 10 20` works, the old folder `pkg/` is gone, and neither the word `pkg` nor `calc_total` appears any more in the new package, in the checks or in the README. Standard library only, Python 3.9 or later.

There is no user to ask. Where this text leaves something open, decide for yourself and keep to your decision.

## The six places

Every module of `pkg/` moves to the same name under `basket/`, and the package keeps an empty `basket/__init__.py`. Imports between the modules point at `basket`; nothing in the new package imports from `pkg`. Each function is imported from its module (`from basket.pricing import compute_total`, and so on).

- `basket/pricing.py` holds `compute_total(prices, tax_rate)`, the renamed `calc_total`: the sum of the prices with the tax added, rounded to two places, as `pkg/pricing.py` has it. With it go the two places that name the function outside the modules: the checks, and the README, which documents `compute_total(prices, tax_rate)` from `basket.pricing` as it documents `calc_total` now.
- `basket/cart.py` holds `cart_total(cart)`, which uses `compute_total`.
- `basket/invoice.py` holds `invoice_total(lines)`, which uses `compute_total`.
- `basket/discounts.py` holds `apply_discount(prices, percent)` and `discounted_total(prices, percent, tax_rate)`, which uses `compute_total`.
- `basket/report.py` holds `summary(cart, lines)`, which uses `cart_total` and `invoice_total` from the new package.
- `basket/__main__.py` holds `main(argv=None)` and runs it, so that `python3 -m basket 10 20` prints `36.00` (the total with 20% tax) and exits 0, and `python3 -m basket` with no price, or with one that is not a number, prints the usage on standard error and exits 2. The usage line names `python3 -m basket`.
