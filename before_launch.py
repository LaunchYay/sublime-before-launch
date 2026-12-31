"""Before Launch: names what visitors would trip over, in the page you edit, in a folder of pages or at an address."""
import os
import threading

import sublime
import sublime_plugin

from .lib import address, page

PANEL = "before_launch"
SKIP = {"node_modules", "bower_components", "vendor", "__pycache__"}
MOST = 2000  # pages of one folder


def show(window, folder, lines):
    """The findings in a panel. F4 and a double click go to their place."""
    panel = window.create_output_panel(PANEL)
    panel.settings().update({
        "result_file_regex": r"^(\S.*)$",
        "result_line_regex": r"^ +(\d+):(\d+) ",
        "result_base_dir": folder or "",
        "word_wrap": True, "line_numbers": False, "gutter": False, "scroll_past_end": False,
    })
    # The second call makes Sublime Text read those settings, else F4 and a double click do nothing
    panel = window.create_output_panel(PANEL)
    panel.run_command("append", {"characters": "\n".join(lines) + "\n", "force": True})
    panel.set_read_only(True)
    window.run_command("show_panel", {"panel": "output." + PANEL})


def count(findings):
    mend = sum(f.level == "mend" for f in findings)
    return "%d to mend, %d to look at" % (mend, len(findings) - mend)


def told(findings):
    return ["  %d:%d  %s  %s" % (f.line, f.column + 1, "MEND" if f.level == "mend" else "look", f.what) for f in findings]


def root_of(path, window):
    """The folder of the window in which a file stands: the closest one."""
    above = [f for f in window.folders() if path.startswith(f + os.sep)]
    return max(above, key=len) if above else None


class BeforeLaunchPageCommand(sublime_plugin.WindowCommand):
    def is_enabled(self):
        view = self.window.active_view()
        return bool(view and view.size() and (view.match_selector(0, "text.html") or (view.file_name() or "").lower().endswith((".html", ".htm"))))

    def run(self):
        view, path = self.window.active_view(), self.window.active_view().file_name()
        # An address that begins with / counts from the root of the site, and which folder that is can't be seen from one page
        findings = page.look(view.substr(sublime.Region(0, view.size())), os.path.dirname(path) if path else None)
        show(self.window, os.path.dirname(path) if path else None,
             [path or "This page isn't saved yet"] + told(findings) + ["", count(findings) if findings else "Nothing to mend in this page."])


class BeforeLaunchFolderCommand(sublime_plugin.WindowCommand):
    def run(self, folder=None):
        folders = self.window.folders()
        if folder:
            self.start(folder)
        elif len(folders) < 2:
            view = self.window.active_view()
            path = view.file_name() if view else None
            self.ask(folders[0] if folders else os.path.dirname(path) if path else os.path.expanduser("~"))
        else:
            self.window.show_quick_panel(folders, lambda i: self.ask(folders[i]) if i >= 0 else None)

    def ask(self, folder):
        view = self.window.show_input_panel("Folder with the pages of the site:", folder, self.start, None, None)
        view.sel().clear()
        view.sel().add(view.size())

    def start(self, folder):
        folder = os.path.expanduser(folder.strip()).rstrip("/\\")
        if not os.path.isdir(folder):
            sublime.status_message("Before Launch: there is no folder %s" % folder)
            return
        sublime.status_message("Before Launch: reading %s" % folder)
        threading.Thread(target=self.read, args=(folder,), daemon=True).start()

    def read(self, folder):
        lines, every, pages = [], [], 0
        for here, folders, files in os.walk(folder):
            folders[:] = sorted(f for f in folders if f not in SKIP and not f.startswith("."))
            for name in sorted(files):
                if pages == MOST or not name.lower().endswith((".html", ".htm")):
                    continue
                pages += 1
                path = os.path.join(here, name)
                with open(path, encoding="utf-8", errors="replace") as f:
                    findings = page.look(f.read(), here, folder)
                if findings:
                    every += findings
                    lines += [os.path.relpath(path, folder)] + told(findings) + [""]
        lines.append("%d page%s read. %s" % (pages, "" if pages == 1 else "s", count(every) if every else "Nothing to mend."))
        if pages == MOST:
            lines.append("It stops after %d pages." % MOST)
        sublime.set_timeout(lambda: show(self.window, folder, lines))


class BeforeLaunchAddressCommand(sublime_plugin.WindowCommand):
    def run(self, url=None):
        if url:
            self.start(url)
        else:
            view = self.window.show_input_panel("Address of the page:", "http://localhost:3000", self.start, None, None)
            view.run_command("select_all")

    def start(self, url):
        url = url.strip()
        if not url:
            return
        if "://" not in url:
            url = "https://" + url
        sublime.status_message("Before Launch: opening %s" % url)
        threading.Thread(target=self.read, args=(url,), daemon=True).start()

    def read(self, url):
        try:
            results, _ = address.look(url, 25)
        except Exception as e:  # an address nobody can open, such as http://[
            results = [{"level": "unread", "check": "page opens", "found": str(e)}]
        words = {"unread": "COULDN'T READ", "mend": "MEND", "look": "look", "ok": "ok"}
        lines = [url] + ["  %s  %s: %s" % (words[level], r["check"], r["found"]) for level in words for r in results if r["level"] == level]
        sublime.set_timeout(lambda: show(self.window, None, lines))
