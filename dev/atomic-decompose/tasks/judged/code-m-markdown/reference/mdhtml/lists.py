"""Unordered and ordered lists."""
import re

UNORDERED = re.compile(r"^- (.*)$")
ORDERED = re.compile(r"^\d+\. (.*)$")


def list_item(line):
    """("ul" | "ol", item text) for an item line, else None."""
    match = UNORDERED.match(line)
    if match:
        return "ul", match.group(1).strip()
    match = ORDERED.match(line)
    if match:
        return "ol", match.group(1).strip()
    return None


def list_block(lines, i, inline):
    first = list_item(lines[i])
    if first is None:
        return None
    kind = first[0]
    items = []
    j = i
    while j < len(lines):
        item = list_item(lines[j])
        if item is None or item[0] != kind:
            break
        items.append(f"<li>{inline(item[1])}</li>")
        j += 1
    return f"<{kind}>{''.join(items)}</{kind}>", j
