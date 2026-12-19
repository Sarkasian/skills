"""Health of the service from its checks."""


def status(checks):
    """{"status": "ok" | "degraded" | "down", "failing": [names]} from a dict of check name to passed."""
    failing = sorted(name for name, passed in checks.items() if not passed)
    if not failing:
        state = "ok"
    elif len(failing) == len(checks):
        state = "down"
    else:
        state = "degraded"
    return {"status": state, "failing": failing}
