# Markdown subset to HTML

Write a Python package `mdhtml` in this folder that turns a small subset of Markdown into HTML. Standard library only, Python 3.9 or later; do not use a Markdown package. The subset is defined completely below: whatever it does not name is plain text.

There is no user to ask. Where this text leaves something open, decide for yourself and keep to your decision.

## The two entry points

- `render(text)` takes a whole document as a string and returns its HTML as a string.
- `render_inline(text)` takes the text of one line and returns it with escaping and inline formatting applied, and no block tags around it. `render` uses it for the text inside headings, paragraphs and list items.

Both are imported from the package itself: `from mdhtml import render, render_inline` must work. `sample.md` in this folder is a document to try `render` on.

## Layout

The package folder `mdhtml/` is already here with an empty `__init__.py`. `render` and `render_inline` go into `mdhtml/__init__.py`; they only tie together the functions below, each of which lives in a module of its own and is imported from it (`from mdhtml.escaping import escape`, and so on). You may add helper functions beside the named ones.

| Module | Function | What it does |
| --- | --- | --- |
| `mdhtml/escaping.py` | `escape(text)` | the escaping below, applied to plain text |
| `mdhtml/emphasis.py` | `emphasis(text)` | strong emphasis and emphasis on text that is already escaped and holds no code span |
| `mdhtml/links.py` | `links(text)` | links on such text |
| `mdhtml/code.py` | `code_spans(text, outside)` | code spans on the text of one line (see below) |
| `mdhtml/code.py` | `code_block(lines, i)` | a fenced code block starting at line `i` |
| `mdhtml/headings.py` | `heading(line, inline)` | a heading line |
| `mdhtml/lists.py` | `list_block(lines, i, inline)` | a list starting at line `i` |
| `mdhtml/paragraphs.py` | `paragraph(lines, i, inline)` | a paragraph starting at line `i` |

In the block functions, `lines` is the list of the document's lines (without their line endings) and `i` an index into it. Where a function takes `inline`, it is a function from the text of a line to its rendered form, applied to the text inside the block's tags; `render` passes `render_inline`, and nothing else is ever done to that text in the block function. The result of a block function is a pair `(html, next)`: the block's HTML without a trailing newline, and the index of the first line after the block. `code_block`, `heading` and `list_block` return `None` when the line at `i` is not the start of their kind of block, so they also tell whether it is one; `heading` returns the HTML string alone, not a pair, since a heading is always one line.

`render_inline(text)` is `code_spans(text, outside)` where `outside` applies `escape`, then `links`, then `emphasis` to a stretch of text outside the code spans.

## Escaping

In every piece of text that reaches the output, including code, link text and link addresses, the four characters `&`, `<`, `>` and `"` become `&amp;`, `&lt;`, `&gt;` and `&quot;`. No other character is changed. The Markdown marks that become tags (`*`, `` ` ``, `[`, `]`, `(`, `)`, `#`, `-`, the digits and the dot of a list number) are not text and are not output; marks that do not form a construct are plain text and stay as they are.

## Inline formatting

Applied to the text of headings, paragraphs and list items, in this order:

1. Code spans. `` `text` `` becomes `<code>text</code>`, where `text` is one or more characters other than a backtick. The text inside is escaped and gets no other formatting: `` `*a*` `` becomes `<code>*a*</code>`, and a link or emphasis mark inside a code span stays as it is. `code_spans(text, outside)` finds the code spans of a line, turns each into its `<code>` element with escaped content, and passes every stretch of text outside the spans (before the first, between two, after the last; a stretch may be empty) through `outside`, returning the pieces joined in order. So `code_spans("a `b` c", str.upper)` is `"A <code>b</code> C"`.
2. Links. `[text](address)` becomes `<a href="address">text</a>`, where `text` is one or more characters other than `]`, and `address` is one or more characters other than `)` and whitespace. The link text is kept as written by `links`; emphasis marks in it are rendered by the `emphasis` step that follows. The address is output as written, escaped.
3. Strong emphasis. `**text**` becomes `<strong>text</strong>`, where `text` is one or more characters other than `*`.
4. Emphasis. `*text*` becomes `<em>text</em>`, where `text` is one or more characters other than `*`.

Emphasis does not nest: the text between emphasis marks never holds another `*`. A `*` or `**` that has no closing mark, a backtick with no closing backtick, and brackets that do not form a link are plain text. Several constructs may follow each other on one line, and a line may hold more than one of the same kind.

## Blocks

`render` splits the document into lines (any of `\n`, `\r\n` or `\r` ends a line) and goes through them, making blocks:

- A line that is exactly three backticks, ```` ``` ````, opens a code block, which runs to the next such line or to the end of the document when there is none. The lines between them are the block's content, as written, not formatted. The block becomes `<pre><code>` followed by each content line, escaped and ended by a newline, followed by `</code></pre>`. An empty code block is `<pre><code></code></pre>`. `code_block(lines, i)` returns this and the index after the closing line (or `len(lines)` when there is none).
- A line that is empty or only whitespace is blank. Blank lines separate blocks and produce nothing.
- A line that begins with one to six `#` followed by a space is a heading of that level: the text after the space, with surrounding whitespace removed, is passed through `inline` inside `<h1>` to `<h6>`. A line of seven or more `#`, or `#` not followed by a space, is not a heading; it is paragraph text. `heading(line, inline)` returns the heading's HTML, or `None` for a line that is not a heading.
- A line that begins with `- ` (a dash and a space) is an item of an unordered list; a line that begins with one or more digits, a `.` and a space is an item of an ordered list. The item text is what follows the mark, with surrounding whitespace removed, passed through `inline`. Consecutive items of the same kind form one list; the list ends at a blank line, at the end of the document or at a line that is not an item of that kind. An unordered list becomes `<ul><li>first</li><li>second</li></ul>` on one line; an ordered list becomes `<ol><li>first</li><li>second</li></ol>`; the numbers written in the document are ignored. Lists do not nest. `list_block(lines, i, inline)` returns the whole list that starts at line `i` and the index of the line that ended it, or `None` when line `i` is not an item.
- Any other line starts or continues a paragraph: consecutive such lines, each with surrounding whitespace removed, joined by single spaces, passed through `inline` inside `<p>` and `</p>`. A paragraph ends at a blank line, at the end of the document or at a line that is a heading, a list item or a code block opener. `paragraph(lines, i, inline)` is only called for a line that is not blank and starts none of the other blocks; it returns the paragraph and the index of the line that ended it.

The output of `render` is the blocks in order, each on its own line, every line ended by a newline: block, `\n`, block, `\n` and so on. A document with no blocks (empty, or only blank lines) renders to the empty string `""`.

For example, `render("# Title\n\nSome *text*.\n- a\n- b\n")` is `"<h1>Title</h1>\n<p>Some <em>text</em>.</p>\n<ul><li>a</li><li>b</li></ul>\n"`.
