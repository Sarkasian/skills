"""Code spans on a line and fenced code blocks."""
import re

from .escaping import escape

SPAN = re.compile(r"`([^`]+)`")
FENCE = "```"


def code_spans(text, outside):
    out = []
    last = 0
    for match in SPAN.finditer(text):
        out.append(outside(text[last:match.start()]))
        out.append("<code>" + escape(match.group(1)) + "</code>")
        last = match.end()
    out.append(outside(text[last:]))
    return "".join(out)


def code_block(lines, i):
    if lines[i] != FENCE:
        return None
    content = []
    j = i + 1
    while j < len(lines) and lines[j] != FENCE:
        content.append(lines[j])
        j += 1
    html = "<pre><code>" + "".join(escape(line) + "\n" for line in content) + "</code></pre>"
    return html, min(j + 1, len(lines))
