"""Counts of lines, words and characters."""


def count_text(text):
    lines = text.count("\n")
    if text and not text.endswith("\n"):
        lines += 1
    return {"lines": lines, "words": len(text.split()), "characters": len(text)}
