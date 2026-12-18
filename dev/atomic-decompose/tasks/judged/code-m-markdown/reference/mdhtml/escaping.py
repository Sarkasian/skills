"""Escaping of the four characters that are special in HTML."""

_REPLACEMENTS = (("&", "&amp;"), ("<", "&lt;"), (">", "&gt;"), ('"', "&quot;"))


def escape(text):
    for char, entity in _REPLACEMENTS:
        text = text.replace(char, entity)
    return text
