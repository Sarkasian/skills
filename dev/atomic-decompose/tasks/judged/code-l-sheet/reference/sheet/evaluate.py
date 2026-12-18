"""Evaluating a whole sheet: references, order, and the value of each cell."""
from .aggregate import NAMES as AGGREGATES
from .aggregate import aggregate
from .arith import binary, negate
from .cycles import tainted
from .errors import parse_literal
from .logic import COUNTS as LOGIC
from .logic import logic
from .names import make_name, parse_name
from .parser import parse
from .ranges import expand
from .text import COUNTS as TEXT
from .text import text_function
from .tokens import tokenize


def _range_names(first, last):
    return [make_name(c, r) for c, r in expand(parse_name(first), parse_name(last))]


def references(ast):
    kind = ast[0]
    if kind == "cell":
        return {ast[1]}
    if kind == "range":
        return set(_range_names(ast[1], ast[2]))
    if kind == "neg":
        return references(ast[1])
    if kind == "bin":
        return references(ast[2]) | references(ast[3])
    if kind == "call":
        found = set()
        for arg in ast[2]:
            found |= references(arg)
        return found
    return set()


def topological_order(deps):
    cells = set(deps)
    for reads in deps.values():
        cells |= set(reads)
    placed, order = set(), []
    while len(order) < len(cells):
        ready = sorted(c for c in cells - placed if set(deps.get(c, ())) <= placed)
        if not ready:
            raise ValueError("the dependencies hold a cycle")
        order.append(ready[0])
        placed.add(ready[0])
    return order


def _call(name, args):
    if name in AGGREGATES:
        return aggregate(name, args)
    if name in LOGIC:
        return logic(name, args)
    if name in TEXT:
        return text_function(name, args)
    return ("#NAME?",)


def _value(ast, values):
    kind = ast[0]
    if kind in ("num", "str"):
        return ast[1]
    if kind == "cell":
        return values.get(ast[1])
    if kind == "range":
        return ("#VALUE!",)
    if kind == "neg":
        return negate(_value(ast[1], values))
    if kind == "bin":
        return binary(ast[1], _value(ast[2], values), _value(ast[3], values))
    args = []
    for arg in ast[2]:
        if arg[0] == "range":
            args.extend(values.get(n) for n in _range_names(arg[1], arg[2]))
        else:
            args.append(_value(arg, values))
    return _call(ast[1], args)


def evaluate(sheet):
    values, trees, deps = {}, {}, {}
    for name, text in sheet.items():
        if not text.startswith("="):
            values[name] = parse_literal(text)
            continue
        try:
            trees[name] = parse(tokenize(text[1:]))
        except ValueError:
            values[name] = ("#PARSE!",)
            continue
        deps[name] = references(trees[name])
    for name in tainted(deps):
        values[name] = ("#CYCLE!",)
        del deps[name]
    for name in topological_order(deps):
        if name in trees and name not in values:
            values[name] = _value(trees[name], values)
    return {name: values.get(name) for name in sheet}
