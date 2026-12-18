"""Links."""
import re

LINK = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")


def links(text):
    return LINK.sub(r'<a href="\2">\1</a>', text)
