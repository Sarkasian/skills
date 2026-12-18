"""The most common words of a text."""
from collections import Counter


def _clean(word):
    word = word.lower()
    start, end = 0, len(word)
    while start < end and not word[start].isalnum():
        start += 1
    while end > start and not word[end - 1].isalnum():
        end -= 1
    return word[start:end]


def top_words(text, n=10):
    counts = Counter(w for w in (_clean(raw) for raw in text.split()) if w)
    ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return ordered[:n]
