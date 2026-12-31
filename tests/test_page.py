import importlib
import os
import sys
import unittest

try:
    page = importlib.import_module("Before Launch.lib.page")  # in Sublime Text
except ImportError:
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from lib import page

SITE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "site")


def read(name):
    path = os.path.join(SITE, name)
    with open(path, encoding="utf-8") as f:
        return [(x.line, x.column, x.level, x.what) for x in page.look(f.read(), os.path.dirname(path), SITE)]


class Pages(unittest.TestCase):
    maxDiff = None

    def test_every_mistake_is_named_at_its_place(self):
        self.assertEqual(read("index.html"), [
            (2, 0, "look", "no lang on <html>: a screen reader guesses the language"),
            (3, 0, "mend", "no meta description: a search engine picks a sentence itself"),
            (3, 0, "mend", "no viewport: a phone shows the wide page made small"),
            (4, 2, "mend", "the title is still a default: Vite App"),
            (5, 2, "mend", "noindex: search engines leave this page out"),
            (6, 2, "mend", "og:image has to be a whole address, with https: /share.png"),
            (7, 2, "mend", "this address works on your own computer only: http://localhost:3000/"),
            (11, 2, "look", "2 h1 on this page"),
            (13, 5, "mend", "left over: Lorem ipsum"),
            (14, 83, "mend", "nothing stands at gone.html#x"),
            (14, 114, "mend", "nothing stands at /img/"),
            (15, 2, "look", "a link that leads nowhere"),
            (16, 31, "mend", "nothing stands at img/b.png"),
            (16, 31, "look", "a picture without alt: write what it shows, or alt=\"\" when it is decoration"),
            (19, 2, "look", "an address of a preview or test site: https://my-app.vercel.app/x"),
        ])

    def test_a_good_page_has_nothing(self):
        for name in ("about.html", "good.html", "blog/index.html"):
            self.assertEqual(read(name), [])

    def test_a_part_of_a_page_is_not_asked_for_a_head(self):
        self.assertEqual(read("_nav.html"), [(1, 64, "mend", "this address works on your own computer only: http://127.0.0.1:8000/x")])

    def test_without_a_folder_no_file_is_looked_up(self):
        self.assertEqual(page.look('<a href="gone.html">x</a><img src="/b.png" alt="">'), [])

    def test_a_link_from_the_root_needs_the_root(self):
        self.assertEqual(page.look('<a href="/gone">x</a>', SITE), [])
        self.assertEqual(len(page.look('<a href="/gone">x</a>', SITE, SITE)), 1)

    def test_broken_html_and_nothing_at_all(self):
        for text in ("", "<", "<html><head><title>", "<p <b>>", "<svg/><p>TODO</p>", "<a href>x</a>", "</script></svg>", "\ufeff<!-- -->"):
            page.look(text, SITE, SITE)
        self.assertEqual([x.what for x in page.look("<svg/><p>TODO</p>")], ["left over: TODO"])

    def test_words_of_a_template(self):
        self.assertEqual([x.what for x in page.look("<p>Hi {{ name }}, Your company here</p>")], ["words of an example: Your company here"])


if __name__ == "__main__":
    unittest.main()
