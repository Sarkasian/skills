"""Paragraphs: runs of lines that are nothing else."""
from .code import code_block
from .headings import heading
from .lists import list_block


def _starts_other_block(lines, j, inline):
    return (code_block(lines, j) is not None or heading(lines[j], inline) is not None
            or list_block(lines, j, inline) is not None)


def paragraph(lines, i, inline):
    parts = [lines[i].strip()]
    j = i + 1
    while j < len(lines) and lines[j].strip() and not _starts_other_block(lines, j, inline):
        parts.append(lines[j].strip())
        j += 1
    return "<p>" + inline(" ".join(parts)) + "</p>", j
