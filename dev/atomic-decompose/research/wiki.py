#!/usr/bin/env python3
"""Search and read an offline copy of Wikipedia, served by kiwix-serve at $WIKI_URL. research.py puts this file
in the agent's container as `wiki`."""
import html
import html.parser
import json
import os
import re
import signal
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

USAGE = """Search and read an offline copy of Wikipedia.

  wiki search "<words>" [-n 8]        pages that match, each with a snippet
  wiki open "<page title>" [--part N] the text of a page; a long page comes in parts"""
PART = 12000  # characters of one part: about 3,000 tokens
LOG = "/probe/wiki.jsonl"
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
BLOCK = {"p", "div", "li", "tr", "br", "section", "table", "dd", "dt", "blockquote", "figcaption", "summary", "ul", "ol"}
DROP = re.compile(r"\b(references|reflist|reference|navbox|mw-editsection|noprint|metadata|mw-empty-elt)\b")
TAIL = re.compile(r"^## (References|Citations|Notes|Footnotes|External links|Further reading)\s*$", re.M)


def get(path):
    with urllib.request.urlopen(os.environ["WIKI_URL"].rstrip("/") + path, timeout=60) as r:
        return r.read().decode("utf-8", "replace")


def log(**what):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": round(time.time(), 1), **what}) + "\n")
    except OSError:
        pass  # outside the container there is no log


def plain(text):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", text))).strip()


def hits(xml):
    """(title, path, snippet, words) of every result in kiwix-serve's search answer."""
    out = []
    for item in re.findall(r"<item>(.*?)</item>", xml, re.S):
        field = lambda name: (re.search(rf"<{name}>(.*?)</{name}>", item, re.S) or [None, ""])[1]  # noqa: E731
        out.append((plain(field("title")), plain(field("link")), plain(field("description")), plain(field("wordCount"))))
    return out


def book():
    """The name kiwix-serve gives the file, read from the link of any search result."""
    found = hits(get("/search?" + urllib.parse.urlencode({"pattern": "the", "format": "xml", "pageLength": 1})))
    if not found:
        sys.exit("wiki: the Wikipedia copy answers, but a search finds nothing in it")
    return found[0][1].split("/content/", 1)[1].split("/", 1)[0]


class Text(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.out, self.skip, self.title, self.in_title = [], 0, "", False

    def handle_starttag(self, tag, attrs):
        if tag in VOID:
            if tag == "br" and not self.skip:
                self.out.append("\n")
            return
        if self.skip or tag in ("script", "style") or DROP.search(dict(attrs).get("class") or ""):
            self.skip += 1
            return
        self.in_title = tag == "title"
        if re.fullmatch(r"h[1-6]", tag):
            self.out.append("\n\n" + "#" * int(tag[1]) + " ")
        elif tag in ("td", "th"):
            self.out.append(" | ")
        elif tag in BLOCK:
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        if self.skip:
            self.skip -= 1
            return
        self.in_title = False
        if tag in BLOCK or re.fullmatch(r"h[1-6]", tag):
            self.out.append("\n")

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        elif not self.skip:
            self.out.append(data)


def text_of(page):
    """(title, text) of a page: headings as `## `, one paragraph a line, no citations, nothing after the references."""
    p = Text()
    p.feed(page)
    lines = [re.sub(r"[ \t\xa0]+", " ", line).strip() for line in "".join(p.out).split("\n")]
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    cut = TAIL.search(text)
    return p.title.strip(), (text[:cut.start()].rstrip() if cut else text)


def parts(text, size=PART):
    """The text in pieces of at most `size` characters, cut between lines."""
    out, now = [], ""
    for line in text.split("\n"):
        while len(line) > size:  # one line longer than a part (a table row): cut it
            out, now, line = out + ([now] if now else []) + [line[:size]], "", line[size:]
        if now and len(now) + len(line) + 1 > size:
            out, now = out + [now], ""
        now += line + "\n"
    return out + ([now] if now.strip() else []) or [""]


def cmd_search(query, n):
    found = hits(get("/search?" + urllib.parse.urlencode({"pattern": query, "format": "xml", "pageLength": n})))
    log(cmd="search", query=query, hits=len(found))
    if not found:
        print(f"no page matches: {query}")
    for title, _, snippet, words in found:
        print(f"{title}  ({words} words)\n    {snippet}\n")


def cmd_open(title, part):
    name = book()
    path = title.strip().replace(" ", "_")
    path = path[:1].upper() + path[1:]
    try:
        page = get(f"/content/{name}/" + urllib.parse.quote(path))
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
        near = [s for s in json.loads(get("/suggest?" + urllib.parse.urlencode({"content": name, "term": title, "count": 8})))
                if s.get("kind") == "path"]
        same = [s for s in near if s["value"].lower() == title.strip().lower()]
        if not same:
            log(cmd="open", title=title, found=False)
            print(f"no page is titled: {title}")
            if near:
                print("titles like it: " + "; ".join(s["value"] for s in near))
            print('find the title with: wiki search "<words>"')
            return 1
        page = get(f"/content/{name}/" + urllib.parse.quote(same[0]["path"]))
    real, text = text_of(page)
    pieces = parts(text)
    part = min(max(part, 1), len(pieces))
    log(cmd="open", title=title, page=real, part=part, parts=len(pieces), found=True)
    print(f"# {real}: part {part} of {len(pieces)}")
    if part == 1 and len(pieces) > 1:
        print("sections: " + "; ".join(f"{h} (part {k})" for k, piece in enumerate(pieces, 1)
                                       for h in re.findall(r"^## (.+)$", piece, re.M)))
    print("\n" + pieces[part - 1].strip())
    if part < len(pieces):
        print(f'\n[the page goes on: wiki open "{real}" --part {part + 1}]')
    return 0


def main(argv):
    if len(argv) < 2 or argv[0] not in ("search", "open"):
        print(USAGE)
        return 2
    extra = argv[2:]
    number = int(extra[1]) if len(extra) == 2 and extra[0] in ("-n", "--part") and extra[1].isdigit() else None
    if extra and number is None:
        print(USAGE)
        return 2
    try:
        if argv[0] == "search":
            return cmd_search(argv[1], number or 8) or 0
        return cmd_open(argv[1], number or 1)
    except (OSError, ValueError) as e:  # the server is down or answers something else
        log(cmd=argv[0], error=str(e)[:200])
        print(f"wiki: the Wikipedia copy cannot be read ({type(e).__name__}: {e})")
        return 1


if __name__ == "__main__":
    signal.signal(signal.SIGPIPE, signal.SIG_DFL)  # `wiki open ... | head` ends quietly
    sys.exit(main(sys.argv[1:]))
