"""Length conversions."""

FEET_PER_METRE = 3.280839895013123


def metres_to_feet(metres):
    return metres * FEET_PER_METRE


def feet_to_metres(feet):
    return feet / FEET_PER_METRE


def kilometres_to_miles(kilometres):
    return kilometres * 0.621371192237334


def miles_to_kilometres(miles):
    return miles / 0.621371192237334
