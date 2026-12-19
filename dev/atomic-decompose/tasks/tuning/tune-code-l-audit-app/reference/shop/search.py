"""Product search."""


def search(items, query):
    """The items that contain every word of the query."""
    words = [word.lower() for word in query.split()]
    return [item for item in items if all(word in item.lower() for word in words)]
