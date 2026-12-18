"""Reading the format into a configuration dict."""


def parse(text):
    config = {}
    current = None
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line[0] in "#;":
            continue
        if line.startswith("[") and line.endswith("]"):
            name = line[1:-1].strip()
            if not name:
                raise ValueError(f"line {number}: empty section name")
            current = config.setdefault(name, {})
            continue
        if "=" in line:
            key, _, value = line.partition("=")
            key = key.strip()
            if not key:
                raise ValueError(f"line {number}: empty key")
            if current is None:
                raise ValueError(f"line {number}: key before the first section")
            current[key] = value.strip()
            continue
        raise ValueError(f"line {number}: not a section header, key line or comment")
    return config


def load(path):
    with open(path, encoding="utf-8") as f:
        return parse(f.read())
