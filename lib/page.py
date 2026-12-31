"""What a visitor, a chat app or a search engine would trip over in a piece of HTML, each with its line and column.

It reads only the text it is given and, for links to files, whether that file exists. Nothing goes over the network.
"""
import os
import re
from html.parser import HTMLParser
from urllib.parse import unquote, urlparse

from .address import DEFAULT, EXAMPLE, UNFINISHED

OWN_COMPUTER = re.compile(
    r"^(?:https?:)?//(?:localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1\]|[\w.-]+\.(?:test|local|localhost))(?=[:/?#]|$)"
    r"|^file:", re.I)
PREVIEW = re.compile(r"\.vercel\.app|\.netlify\.app|\.pages\.dev|\.ngrok(?:-free)?\.app|\.ngrok\.io|\.trycloudflare\.com", re.I)
# {{ x }}, {% x %}, <%= x %>, ${x}, <?php: a template fills these in, so nobody can say what will stand there
FILLED_IN = re.compile(r"\{\{|\{%|<%|\$\{|<\?|\{#")
SILENT = {"script", "style", "noscript", "template", "svg"}
PAGES = ("index.html", "index.htm")


class Finding:
    """level is 'mend' (it hurts) or 'look' (somebody has to judge). line begins at 1, column at 0."""

    def __init__(self, level, what, line=1, column=0, length=0):
        self.level, self.what, self.line, self.column, self.length = level, what, line, column, length

    def __repr__(self):
        return "%s:%s %s %s" % (self.line, self.column + 1, self.level, self.what)


class _Reader(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.meta, self.rel, self.tags = {}, {}, []
        self.words, self.titles, self.h1 = [], [], []
        self.html = self.head = None
        self._silent, self._title = [], False

    def handle_starttag(self, tag, attrs):
        a, at = {k: (v or "") for k, v in attrs}, self.getpos()
        if self._silent:
            if tag == self._silent[-1]:
                self._silent.append(tag)
            return
        if tag in SILENT:
            if not self.get_starttag_text().rstrip().endswith("/>"):
                self._silent.append(tag)
        elif tag == "html":
            self.html = (a, at)
        elif tag == "head":
            self.head = at
        elif tag == "title":
            self._title = True
            self.titles.append(["", at])
        elif tag == "h1":
            self.h1.append(at)
        elif tag == "meta":
            name = (a.get("property") or a.get("name") or "").lower()
            if name:
                self.meta.setdefault(name, (a.get("content", "").strip(), at))
        elif tag == "link":
            for r in a.get("rel", "").lower().split():
                self.rel.setdefault(r, (a.get("href", "").strip(), at))
        self.tags.append((tag, a, at, len(self.get_starttag_text() or "")))

    def handle_startendtag(self, tag, attrs):
        if tag not in SILENT:
            self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if self._silent:
            if tag == self._silent[-1]:
                self._silent.pop()
        elif tag == "title":
            self._title = False

    def handle_data(self, data):
        if self._silent:
            return
        if self._title:
            self.titles[-1][0] += data
        else:
            self.words.append((data, self.getpos()))

    def handle_entityref(self, name):
        self.handle_data("&%s;" % name)

    def handle_charref(self, name):
        self.handle_data("&#%s;" % name)


def _place(data, at, index):
    """Where a character of a text stands, when the text begins at `at`."""
    before = data[:index]
    lines = before.count("\n")
    return at[0] + lines, (index - before.rfind("\n") - 1) if lines else at[1] + index


def _missing(address, folder, root):
    """Whether an address leads to a file that isn't in the folder. None: it can't be said."""
    parts = urlparse(address)
    path = unquote(parts.path)
    if parts.scheme or parts.netloc or not path:
        return None
    if path.startswith("/"):
        if not root:
            return None
        target = os.path.join(root, path.lstrip("/"))
    else:
        target = os.path.join(folder, path)
    target = os.path.normpath(target)
    if os.path.isfile(target) or os.path.isfile(target + ".html"):
        return False
    if os.path.isdir(target):
        return not any(os.path.isfile(os.path.join(target, p)) for p in PAGES)
    return True


def look(text, folder=None, root=None):
    """The findings of one page, in the order in which they stand in it.

    folder: where the page stands. root: the folder that becomes the site. Links to files are looked up only with them.
    """
    r = _Reader()
    r.feed(text)
    r.close()
    out = []

    def say(level, what, at=(1, 0), length=0):
        out.append(Finding(level, what, at[0], at[1], length))

    # a layout, a partial or a component has no head of its own: what it lacks may stand somewhere else
    if r.html and r.head:
        top = r.head
        title = " ".join(r.titles[0][0].split()) if r.titles else ""
        if not title:
            say("mend", "no title: the browser tab and the search result show the address", r.titles[0][1] if r.titles else top)
        elif re.fullmatch(DEFAULT, title, re.I):
            say("mend", "the title is still a default: %s" % title, r.titles[0][1])
        for name, what in (("description", "no meta description: a search engine picks a sentence itself"),
                           ("viewport", "no viewport: a phone shows the wide page made small")):
            if not r.meta.get(name, ("",))[0]:
                say("mend", what, r.meta[name][1] if name in r.meta else top)
        picture = r.meta.get("og:image") or r.meta.get("og:image:url") or r.meta.get("twitter:image")
        if not picture or not picture[0]:
            say("mend", "no og:image: a shared link shows no picture", picture[1] if picture else top)
        elif not FILLED_IN.search(picture[0]) and not re.match(r"https?://", picture[0], re.I):
            say("mend", "og:image has to be a whole address, with https: %s" % picture[0], picture[1])
        if not r.html[0].get("lang"):
            say("look", "no lang on <html>: a screen reader guesses the language", r.html[1])
        if len(r.h1) != 1:
            say("look", "%s h1 on this page" % (len(r.h1) or "no"), r.h1[1] if r.h1 else top)

    for name in ("robots", "googlebot"):
        if "noindex" in r.meta.get(name, ("",))[0].lower():
            say("mend", "noindex: search engines leave this page out", r.meta[name][1])

    for tag, a, at, length in r.tags:
        for key in ("href", "src", "action", "content"):
            value = a.get(key, "").strip()
            if not value or FILLED_IN.search(value):
                continue
            if OWN_COMPUTER.search(value):
                say("mend", "this address works on your own computer only: %s" % value, at, length)
            elif key != "content" and re.match(r"(?:https?:)?//", value) and PREVIEW.search(urlparse(value).netloc):
                say("look", "an address of a preview or test site: %s" % value, at, length)
            elif folder and (key == "src" or key == "href" and tag in ("a", "link", "area")) and _missing(value, folder, root):
                say("mend", "nothing stands at %s" % value, at, length)
        if tag == "a" and "href" in a and a["href"].strip() in ("", "#") and not set(a) & {"onclick", "role", "@click", "x-on:click", "data-toggle", "data-bs-toggle"}:
            say("look", "a link that leads nowhere", at, length)
        elif tag == "img" and "alt" not in a:
            say("look", "a picture without alt: write what it shows, or alt=\"\" when it is decoration", at, length)

    for data, at in r.words + [tuple(t) for t in r.titles]:
        for what, name in ((UNFINISHED, "left over"), (EXAMPLE, "words of an example")):
            for x in re.finditer(what, data):
                say("mend" if "lorem" in x.group(0).lower() else "look", "%s: %s" % (name, x.group(0)),
                    _place(data, at, x.start()) if (data, at) in r.words else at, len(x.group(0)))
    out.sort(key=lambda f: (f.line, f.column))
    return out
