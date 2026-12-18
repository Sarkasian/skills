"""mdhtml: a small subset of Markdown to HTML. See README.md."""


def render_inline(text):
    from .code import code_spans
    from .emphasis import emphasis
    from .escaping import escape
    from .links import links

    return code_spans(text, lambda piece: emphasis(links(escape(piece))))


def render(text):
    from .code import code_block
    from .headings import heading
    from .lists import list_block
    from .paragraphs import paragraph

    lines = text.splitlines()
    out = []
    i = 0
    while i < len(lines):
        if not lines[i].strip():
            i += 1
            continue
        block = code_block(lines, i)
        if block is None:
            html = heading(lines[i], render_inline)
            if html is not None:
                block = (html, i + 1)
        if block is None:
            block = list_block(lines, i, render_inline)
        if block is None:
            block = paragraph(lines, i, render_inline)
        html, i = block
        out.append(html + "\n")
    return "".join(out)
