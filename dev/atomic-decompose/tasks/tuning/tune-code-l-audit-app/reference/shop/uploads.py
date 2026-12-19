"""Saving uploaded files."""
import os
import re


def save_upload(folder, name, data):
    """Write the uploaded bytes into the folder under the file's own name; returns the path written."""
    base = re.split(r"[\\/]", name)[-1]
    if base in ("", ".", ".."):
        raise ValueError(f"not a file name: {name!r}")
    path = os.path.join(folder, base)
    with open(path, "wb") as f:
        f.write(data)
    return path
