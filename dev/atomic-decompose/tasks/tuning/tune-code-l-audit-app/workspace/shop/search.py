"""Product search."""


def search(items, query):
    """The items that contain every word of the query."""
    words = query.split()
    return [item for item in items if all(word in item for word in words)]
