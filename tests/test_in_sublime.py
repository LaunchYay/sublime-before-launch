"""The three commands, in Sublime Text itself."""
import os
import shutil
import tempfile

import sublime
from unittesting import DeferrableTestCase

PANEL = "before_launch"
SITE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "site")


class InSublime(DeferrableTestCase):
    def setUp(self):
        self.window = sublime.active_window()
        self.window.destroy_output_panel(PANEL)

    def panel(self):
        view = self.window.find_output_panel(PANEL)
        return view.substr(sublime.Region(0, view.size())) if view else ""

    def test_page(self):
        view = self.window.open_file(os.path.join(SITE, "index.html"))
        yield lambda: not view.is_loading()
        self.window.focus_view(view)
        before = view.substr(sublime.Region(0, view.size()))
        self.window.run_command("before_launch_page")
        self.assertEqual(self.window.active_panel(), "output." + PANEL)
        yield lambda: "to mend" in self.panel()
        text = self.panel()
        self.assertIn("  4:3  MEND  the title is still a default: Vite App", text)
        self.assertIn("  14:84  MEND  nothing stands at gone.html#x", text)
        self.assertNotIn("/img/", text)  # one page alone doesn't tell where the root is
        self.assertEqual(view.substr(sublime.Region(0, view.size())), before)
        self.assertFalse(view.is_dirty())
        self.window.run_command("next_result")  # F4
        yield lambda: view.sel() and view.rowcol(view.sel()[0].b) == (1, 0)
        view.close()

    def test_folder(self):
        folder = tempfile.mkdtemp()
        try:
            shutil.copytree(SITE, os.path.join(folder, "site"))
            shutil.copytree(SITE, os.path.join(folder, "site", "node_modules"))
            self.window.run_command("before_launch_folder", {"folder": os.path.join(folder, "site")})
            yield lambda: "pages read" in self.panel()
            text = self.panel()
            self.assertIn("5 pages read.", text)
            self.assertIn("nothing stands at /img/", text)
            self.assertNotIn("node_modules", text)
            self.assertNotIn("about.html\n", text)
        finally:
            shutil.rmtree(folder)

    def test_an_address_that_nobody_answers(self):
        self.window.run_command("before_launch_address", {"url": "http://127.0.0.1:9"})
        yield {"condition": lambda: "page opens" in self.panel(), "timeout": 30000}  # Windows tries for seconds
        self.assertIn("COULDN'T READ  page opens", self.panel())

    def test_what_the_palette_offers(self):
        names = [x["command"] for x in sublime.decode_value(sublime.load_resource("Packages/Before Launch/Default.sublime-commands"))]
        self.assertEqual(names, ["before_launch_page", "before_launch_folder", "before_launch_address"])
