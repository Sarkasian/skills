"""Saving uploaded files."""
import os


def save_upload(folder, name, data):
    """Write the uploaded bytes into the folder under the file's own name; returns the path written."""
    path = os.path.join(folder, name)
    with open(path, "wb") as f:
        f.write(data)
    return path
