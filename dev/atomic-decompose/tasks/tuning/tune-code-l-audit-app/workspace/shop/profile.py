"""A customer's display name."""

MAX_LENGTH = 40


def display_name(name):
    """The name tidied for display: trimmed, inner whitespace collapsed, at most MAX_LENGTH characters."""
    tidy = " ".join(name[:MAX_LENGTH].split())
    return tidy or "Anonymous"
