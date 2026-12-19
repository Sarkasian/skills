"""python3 -m basket PRICE [PRICE ...]: the total of the prices with 20% tax."""
import sys

from basket.pricing import compute_total

USAGE = "usage: python3 -m basket PRICE [PRICE ...]"


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    try:
        prices = [float(a) for a in args]
    except ValueError:
        prices = []
    if not prices:
        print(USAGE, file=sys.stderr)
        return 2
    print(f"{compute_total(prices, 0.2):.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
