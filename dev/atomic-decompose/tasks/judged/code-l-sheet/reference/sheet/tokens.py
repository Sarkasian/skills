"""Tokens of a formula body."""
import re

NUMBER = re.compile(r"[0-9]+(\.[0-9]+)?")
WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
OPS = ("<=", ">=", "<>", "+", "-", "*", "/", "^", "&", "=", "<", ">")
SINGLE = {"(": "lparen", ")": "rparen", ",": "comma", ":": "colon"}


def tokenize(text):
    tokens, i = [], 0
    while i < len(text):
        c = text[i]
        if c in " \t":
            i += 1
            continue
        if c == '"':
            j, parts = i + 1, []
            while True:
                if j >= len(text):
                    raise ValueError("unterminated string")
                if text[j] == '"':
                    if j + 1 < len(text) and text[j + 1] == '"':
                        parts.append('"')
                        j += 2
                        continue
                    break
                parts.append(text[j])
                j += 1
            tokens.append(("string", "".join(parts)))
            i = j + 1
            continue
        m = NUMBER.match(text, i)
        if m:
            tokens.append(("number", m.group(0)))
            i = m.end()
            continue
        m = WORD.match(text, i)
        if m:
            tokens.append(("name", m.group(0).upper()))
            i = m.end()
            continue
        if c in SINGLE:
            tokens.append((SINGLE[c], c))
            i += 1
            continue
        for op in OPS:
            if text.startswith(op, i):
                tokens.append(("op", op))
                i += len(op)
                break
        else:
            raise ValueError(f"unexpected character {c!r} at {i}")
    return tokens
