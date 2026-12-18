"""Strong emphasis and emphasis."""
import re

STRONG = re.compile(r"\*\*([^*]+)\*\*")
EM = re.compile(r"\*([^*]+)\*")


def emphasis(text):
    text = STRONG.sub(r"<strong>\1</strong>", text)
    return EM.sub(r"<em>\1</em>", text)
