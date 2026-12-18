"""Changing a configuration dict in place and writing it back."""


def set_value(config, section, key, value):
    config.setdefault(section, {})[key] = str(value).strip()


def remove(config, section, key):
    keys = config.get(section)
    if keys is None or key not in keys:
        return False
    del keys[key]
    return True


def remove_section(config, section):
    if section not in config:
        return False
    del config[section]
    return True


def dump(config):
    blocks = []
    for name, keys in config.items():
        lines = [f"[{name}]"]
        for key, value in keys.items():
            lines.append(f"{key} = {value}" if value else f"{key} =")
        blocks.append("\n".join(lines) + "\n")
    return "\n".join(blocks)


def save(config, path):
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(dump(config))
