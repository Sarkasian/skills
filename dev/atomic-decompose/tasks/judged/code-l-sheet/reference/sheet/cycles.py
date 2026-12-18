"""Cycles in a dependency graph: a dict mapping a cell to the set of cells its formula reads."""


def dependents(deps):
    reverse = {}
    for cell, reads in deps.items():
        reverse.setdefault(cell, set())
        for other in reads:
            reverse.setdefault(other, set()).add(cell)
    return reverse


def reaches(deps, start, target):
    seen, stack = set(), list(deps.get(start, ()))
    while stack:
        cell = stack.pop()
        if cell == target:
            return True
        if cell not in seen:
            seen.add(cell)
            stack.extend(deps.get(cell, ()))
    return False


def on_cycle(deps):
    return {cell for cell in deps if reaches(deps, cell, cell)}


def has_cycle(deps):
    return bool(on_cycle(deps))


def tainted(deps):
    bad = on_cycle(deps)
    reverse = dependents(deps)
    stack = list(bad)
    while stack:
        cell = stack.pop()
        for user in reverse.get(cell, ()):
            if user not in bad:
                bad.add(user)
                stack.append(user)
    return bad
