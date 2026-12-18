"""Headings."""
import re

HEADING = re.compile(r"^(#{1,6}) (.*)$")


def heading(line, inline):
    match = HEADING.match(line)
    if match is None:
        return None
    level = len(match.group(1))
    return f"<h{level}>{inline(match.group(2).strip())}</h{level}>"
