#!/usr/bin/env python3
"""Look at a product's home page the way a stranger, a chat app and a search engine get it.

Usage: python3 check_page.py URL [--json] [--links N]
URL may be a local one, such as http://localhost:3000.

It only reads (GET). It sends nothing but these requests, and needs nothing but Python 3.8+.
Exit code: 0 nothing to mend, 1 something to mend, 2 the page could not be read, which says nothing about it.
"""
import argparse
import json
import re
import socket
import struct
import sys
import time
import urllib.error
import urllib.request
import zlib
from html.parser import HTMLParser
from urllib.parse import urldefrag, urljoin, urlparse

AGENT = "Mozilla/5.0 (compatible; launch-readiness/1.1; +https://github.com/LaunchYay/launch-readiness)"
# A title that is nothing else is still a template's. One that only begins with Home names the product too, behind a word that says nothing.
DEFAULT = r"vite(?: app| \+ [\w+ ]+)?|create next app|react app|home(?: ?page)?|untitled(?: document)?|document|index"
VAGUE = r"home(?: ?page)?\s*[•·|:–—-]\s"
UNFINISHED = r"(?i:lorem ipsum)|\bTODO\b|\bFIXME\b"  # "todo" is Spanish for "all"
EXAMPLE = r"(?i)your (?:company|product|tagline) here|john doe|jane doe|acme inc"
WALL = r"(?i)just a moment|attention required|checking your browser|security check|(are|re) (you )?(a )?human|not a robot|you a robot|robot check|client challenge|access denied|(request|page|you) (was |were |has been |have been )?(rejected|blocked|denied)|captcha|one moment|please wait|bot verification|human verification|ddos"
WALL_CODE = r"_cf_chl_opt|_Incapsula_Resource|captcha-delivery\.com|px-captcha|sgcaptcha|awsWafCookieDomainList"
# Those that search for people. GPTBot, ClaudeBot and the like collect for training: keeping them out is a choice.
SEARCH_ROBOTS = ("Googlebot", "Bingbot", "OAI-SearchBot")
PICTURE_MOST = 5_000_000  # bytes
WHATSAPP = 600  # KB: a larger picture may not show there
SKIP_TEXT = {"script", "style", "noscript", "template", "svg"}


def get(url, limit=3_000_000):
    """Return status, final address, headers, body. Status 0: nobody can say, -1: there is no such place."""
    ask = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": "*/*", "Accept-Encoding": "gzip"})
    try:
        with urllib.request.urlopen(ask, timeout=15) as r:
            body = unpack(r.read(limit), r.headers.get("Content-Encoding", ""), limit)
            if body is None:
                return 0, r.geturl(), r.headers, b"it comes packed in a way that this script can't open"
            return r.status, r.geturl(), r.headers, body
    except urllib.error.HTTPError as e:
        return e.code, url, e.headers, b""
    except Exception as e:  # no such host, refused, timed out
        why = getattr(e, "reason", e)
        return -1 if isinstance(why, (socket.gaierror, ConnectionRefusedError)) else 0, url, {}, str(why).encode()


def broken(status):
    """Whether an answer says that a page isn't there, or that its server fails. Any other error can be about who asks: a person may get it."""
    return status in (404, 410) or 500 <= status < 600 and status != 503


def sure(url, limit=3_000_000):
    """get, and once more when it failed: it may have been a moment."""
    got = get(url, limit)
    return get(url, limit) if got[0] < 0 or got[0] >= 500 and broken(got[0]) else got


def unpack(body, how, limit):
    """What came, unpacked. Some servers pack a page also for who didn't ask for that. None: we can't."""
    how = how.strip().lower()
    if how in ("", "identity"):
        return body
    if how not in ("gzip", "x-gzip", "deflate"):
        return None
    for bits in (47, -15):  # gzip and zlib, then bare deflate
        try:
            return zlib.decompressobj(bits).decompress(body, limit)
        except zlib.error:
            pass
    return None


def rules(robots, name):
    """The lines of a robots.txt for one robot: its own group, or else the one for all (RFC 9309)."""
    mine, everybody, here, listing, named = [], [], (), False, False
    for line in robots.lstrip("\ufeff").splitlines():
        key, colon, value = line.split("#")[0].partition(":")
        key, value = key.strip().lower(), value.strip()
        if not colon:
            continue
        if key == "user-agent":  # several in a row are one group
            who = value.split("/")[0].lower()
            here = (here if listing else ()) + ((mine,) if who == name.lower() else (everybody,) if who == "*" else ())
            named, listing = named or who == name.lower(), True
        elif key in ("allow", "disallow", "crawl-delay", "content-signal"):
            listing = False
            for group in here:
                if value and key in ("allow", "disallow") and (key, value) not in group:
                    group.append((key, value))
    return mine if named else everybody


def lets_in(robots, name, path):
    """Whether a robots.txt lets a robot open a path. The longest rule wins, and of two as long the one that allows."""
    best, allowed = -1, True
    for key, rule in rules(robots, name):
        how = ".*".join(re.escape(x) for x in rule.rstrip("$").split("*")) + ("$" if rule.endswith("$") else "")
        if re.match(how, path) and (len(rule) > best or len(rule) == best and key == "allow"):
            best, allowed = len(rule), key == "allow"
    return allowed


class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.meta, self.rel, self.links, self.words = {}, {}, [], []
        self.title, self.h1, self.lang, self._in, self._skip, self._titles = "", 0, "", None, 0, 0

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        if tag in SKIP_TEXT:
            self._skip += 1
        elif self._skip:  # nobody meets what stands in there
            pass
        elif tag == "html":
            self.lang = a.get("lang", "")
        elif tag == "title":
            self._in = "title"
            self._titles += 1
        elif tag == "h1":
            self.h1 += 1
        elif tag == "meta":
            name = (a.get("property") or a.get("name") or "").lower()
            if name:
                self.meta.setdefault(name, a.get("content", "").strip())
        elif tag == "link":
            for r in a.get("rel", "").lower().split():
                self.rel.setdefault(r, a.get("href", ""))
        elif tag == "a" and "href" in a:
            self.links.append(a["href"].strip())

    def handle_endtag(self, tag):
        if tag in SKIP_TEXT and self._skip:
            self._skip -= 1
        elif tag == "title":
            self._in = None

    def handle_data(self, data):
        if self._skip:
            return
        if self._in == "title":
            self.title += data if self._titles == 1 else ""  # a browser takes the first
        else:
            self.words.append(data)


def site(netloc):
    """The site of an address, to compare it: with www or without, and in capitals or its own letters, it is the same one."""
    try:
        netloc = netloc.encode("idna").decode()
    except UnicodeError:
        pass
    return re.sub(r"^www\.", "", netloc.lower())


def size(b):
    """Width and height of a PNG, GIF, JPEG or WebP, else None."""
    try:
        if b[:8] == b"\x89PNG\r\n\x1a\n":
            return struct.unpack(">II", b[16:24])
        if b[:3] == b"GIF":
            return struct.unpack("<HH", b[6:10])
        if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
            if b[12:16] == b"VP8X":
                return 1 + int.from_bytes(b[24:27], "little"), 1 + int.from_bytes(b[27:30], "little")
            if b[12:16] == b"VP8L":
                n = int.from_bytes(b[21:25], "little")
                return (n & 0x3FFF) + 1, ((n >> 14) & 0x3FFF) + 1
            if b[12:16] == b"VP8 ":
                w, h = struct.unpack("<HH", b[26:30])
                return w & 0x3FFF, h & 0x3FFF
        if b[:2] == b"\xff\xd8":
            i = 2
            while i + 9 < len(b):
                if b[i] != 0xFF:
                    i += 1
                elif 0xC0 <= b[i + 1] <= 0xCF and b[i + 1] not in (0xC4, 0xC8, 0xCC):
                    h, w = struct.unpack(">HH", b[i + 5:i + 9])
                    return w, h
                elif b[i + 1] == 0xFF or 0xD0 <= b[i + 1] <= 0xD9 or b[i + 1] == 1:
                    i += 1 if b[i + 1] == 0xFF else 2
                else:
                    i += 2 + struct.unpack(">H", b[i + 2:i + 4])[0]
    except struct.error:
        pass
    return None


def look(url, most):
    out = []

    def say(level, what, why):
        out.append({"level": level, "check": what, "found": why})

    start = time.time()
    status, final, headers, body = sure(url)
    if broken(status):
        say("mend", "page opens", f"it gives an error: status {status}")
        return out, True
    kind = (headers.get("Content-Type") or "").split(";")[0].strip().lower()
    unread = (f"turned away, status {status}" if status >= 400
              else f"no answer: {body.decode('utf8', 'replace')[:120]}" if status < 1
              else f"status {status}" if status != 200
              else "it wants to see a person first" if headers.get("Cf-Mitigated")
              else f"it is {kind} and no page" if kind and kind not in ("text/html", "application/xhtml+xml")
              else "nothing came" if not body.strip() else "")
    if unread:
        say("unread", "page opens", unread)
        return out, False
    say("ok", "page opens", f"{final} in {time.time() - start:.1f} s, {len(body) // 1024} KB of HTML")
    charset = headers.get_content_charset() or "utf-8"
    try:
        html = body.decode(charset, "replace")
    except LookupError:
        html = body.decode("utf-8", "replace")
    p = Page()
    p.feed(html)
    text = " ".join(" ".join(p.words).split())
    if len(text) < 1200 and (re.search(WALL, p.title) or re.search(WALL_CODE, html)):
        out.clear()
        say("unread", "page opens", "it wants to see a person first")
        return out, False
    m, host = p.meta, urlparse(final).netloc
    local = re.match(r"(localhost|127\.|0\.0\.0\.0|\[::1\])", host) is not None

    # what a search engine and a chat app show
    title = " ".join(p.title.split())
    if not title:
        say("mend", "title", "none")
    elif re.fullmatch(DEFAULT, title, re.I):
        say("mend", "title", f"still a default: {title!r}")
    elif re.match(VAGUE, title, re.I):
        say("look", "title", f"it begins with a word that says nothing: {title!r}")
    else:
        say("ok" if len(title) <= 65 else "look", "title", f"{len(title)} characters: {title!r}")
    d = m.get("description", "")
    if not d:
        say("mend", "description", "no meta description")
    else:
        say("ok" if 50 <= len(d) <= 170 else "look", "description", f"{len(d)} characters: {d!r}")
    pic = m.get("og:image") or m.get("og:image:url") or m.get("twitter:image")
    if not pic:
        say("mend", "share picture", "no og:image, so a shared link shows no picture")
    else:
        if not urlparse(pic).scheme:
            say("mend", "share picture address", f"og:image has to be a whole address, not {pic!r}")
        s, _, _, b = sure(urljoin(final, pic), PICTURE_MOST + 1)
        wh, kb = size(b), len(b) // 1024
        if s != 200 and s >= 0 and not broken(s):
            say("unread", "share picture", f"{pic} couldn't be opened from here{f', status {s}' if s else ''}")
        elif s != 200:
            say("mend", "share picture", f"{pic} answers {s if s > 0 else 'nothing'}")
        elif len(b) > PICTURE_MOST:
            say("look", "share picture", f"over {PICTURE_MOST // 1_000_000} MB, which some places don't take")
        elif not wh or not wh[0] or not wh[1]:
            say("look", "share picture", f"{pic} opens, but isn't a PNG, JPEG, GIF or WebP that could be measured")
        elif wh[0] < 600 or not 1.7 <= wh[0] / wh[1] <= 2.1:
            say("look", "share picture", f"{wh[0]}x{wh[1]}; 1200x630 is shown large and uncut in most places")
        else:
            say("ok", "share picture", f"{wh[0]}x{wh[1]}, {kb} KB")
        if s == 200 and WHATSAPP <= kb and len(b) <= PICTURE_MOST:
            say("look", "weight of the share picture", f"{kb} KB; WhatsApp asks for less than {WHATSAPP} KB")
    if pic and m.get("twitter:card") != "summary_large_image":
        say("look", "card on X", "without twitter:card=summary_large_image the picture may be shown small")

    # can it be found
    robots = f"{m.get('robots', '')} {headers.get('X-Robots-Tag', '')}".lower()
    say("mend" if "noindex" in robots else "ok", "open to search engines", "noindex is set" if "noindex" in robots else "no noindex")
    s, _, _, b = get(urljoin(final, "/robots.txt"), 512_000)
    if s in (200, 404, 410):  # without one every robot may come
        path = (urlparse(final).path or "/") + (f"?{urlparse(final).query}" if urlparse(final).query else "")
        robots = b.decode("utf-8", "replace") if s == 200 else ""
        shut = [name for name in SEARCH_ROBOTS if not lets_in(robots, name, path)]
        say("mend" if shut else "ok", "robots.txt", f"keeps out {', '.join(shut)}" if shut else f"lets in {', '.join(SEARCH_ROBOTS)}")
    canon = p.rel.get("canonical")
    elsewhere = site(urlparse(urljoin(final, canon)).netloc if canon else host)
    if elsewhere != site(host) and re.search(r"localhost|127\.0\.0\.1|\.vercel\.app|\.netlify\.app|\.pages\.dev", elsewhere):
        say("mend", "canonical", f"points to a test address: {canon}")
    elif elsewhere != site(host) and not local:
        say("mend", "canonical", f"points to another host: {canon}")

    # what a visitor meets
    n = len(text.split())
    say("mend" if n < 40 else "ok", "text without scripts",
        f"{n} word{'' if n == 1 else 's'} in the HTML that the server sends" + (": if a script draws the rest, many readers never see it" if n < 40 else ""))
    say("ok" if p.h1 == 1 else "look", "main heading", f"{p.h1} h1")
    if "viewport" not in m:
        say("mend", "phone", "no viewport, so a phone shows the wide page made small")
    if not p.lang:
        say("look", "language", "no lang on <html>")
    if "icon" not in p.rel:
        s = get(urljoin(final, "/favicon.ico"))[0]
        if s in (404, 410):
            say("look", "icon", "no icon for the browser tab")
        elif s != 200:
            say("unread", "icon", f"/favicon.ico couldn't be opened from here{f', status {s}' if s > 0 else ''}")
    for name, what in (("left over from a template", UNFINISHED), ("words from an example", EXAMPLE)):  # a page can also write about them
        left = sorted({x.group(0) for x in re.finditer(what, text)})
        if left:
            say("look", name, ", ".join(left))
    empty = [h for h in p.links if h in ("", "#") or h.lower().startswith("javascript:")]
    if empty:
        say("look", "links to nowhere", f"{len(empty)} links have no address (fine if a script handles them)")
    for word, name in (("pric", "price"), ("privacy", "privacy"), ("terms", "terms")):
        if not any(word in h.lower() for h in p.links) and not (word == "pric" and re.search(r"\bfree\b|[$€£]\s?\d", text, re.I)):
            say("look", name, f"no link with {word!r} in it")
    if not any(h.startswith("mailto:") or re.search("contact|support|help|/cdn-cgi/l/email-protection", h, re.I) for h in p.links):
        say("look", "a way to reach you", "no mail address, contact or support link")

    # own links that lead to an error
    own = []
    for h in p.links:
        if re.match(r"\s*(?!https?:)[a-z][a-z0-9+.-]*:", h, re.I):  # tel:, mailto: and the like; Python 3.8 takes tel:1 for a path
            continue
        u = urldefrag(urljoin(final, h))[0]
        if u.startswith("http") and not urlparse(u).path:
            u = urlparse(u)._replace(path="/").geturl()
        if u.startswith("http") and urlparse(u).netloc == host and u not in own and u != final and u != final + "/" \
                and not re.search(r"log-?out|sign-?out|delete|unsubscribe|/cdn-cgi/", u, re.I):  # Cloudflare's own, such as a hidden mail address
            own.append(u)
    bad, opened = [], 0
    for u in own[:most]:
        s = sure(u, 1)[0]
        opened += s != 0
        if s < 0 or broken(s):
            bad.append(f"{u} ({s if s > 0 else 'no answer'})")
    say("mend" if bad else "ok", "own links", ", ".join(bad) if bad else f"{opened} of {len(own)} opened, none broken")
    return out, True


def main():
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("url")
    a.add_argument("--json", action="store_true", help="print JSON")
    a.add_argument("--links", type=int, default=25, metavar="N", help="open at most N own links (25)")
    o = a.parse_args()
    url = o.url if re.match(r"https?://", o.url) else "https://" + o.url
    out, read = look(url, o.links)
    if o.json:
        print(json.dumps({"url": url, "results": out}, indent=2, ensure_ascii=False))
    else:
        for level, word in (("unread", "COULDN'T READ"), ("mend", "MEND "), ("look", "LOOK "), ("ok", "OK   ")):
            for x in out:
                if x["level"] == level:
                    print(f"{word} {x['check']}: {x['found']}")
    sys.exit(2 if not read else 1 if any(x["level"] == "mend" for x in out) else 0)


if __name__ == "__main__":
    main()
