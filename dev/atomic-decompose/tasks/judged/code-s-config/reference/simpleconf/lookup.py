"""Lookups with defaults, plain and typed."""

_MISSING = object()
_TRUE = ("true", "yes", "on", "1")
_FALSE = ("false", "no", "off", "0")


def get(config, section, key, default=None):
    return config.get(section, {}).get(key, default)


def _typed(config, section, key, default, convert):
    value = get(config, section, key, _MISSING)
    if value is _MISSING:
        return default
    return convert(value)


def get_int(config, section, key, default=None):
    return _typed(config, section, key, default, int)


def get_float(config, section, key, default=None):
    return _typed(config, section, key, default, float)


def _to_bool(value):
    lowered = value.lower()
    if lowered in _TRUE:
        return True
    if lowered in _FALSE:
        return False
    raise ValueError(f"not a boolean: {value!r}")


def get_bool(config, section, key, default=None):
    return _typed(config, section, key, default, _to_bool)


def _to_list(value):
    return [item.strip() for item in value.split(",") if item.strip()]


def get_list(config, section, key, default=None):
    return _typed(config, section, key, default, _to_list)
