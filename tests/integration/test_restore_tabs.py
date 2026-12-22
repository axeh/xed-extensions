"""End-to-end checks of Restore Tabs against a real, sandboxed xed."""

import json
import unittest

from xedsandbox import XedSandbox, last

QUIT = "    Xed.App.get_default().quit()\n    yield 200\n"

LOG = '''
def scenario(d):
    yield 1500
    d.log(tabs=d.tabs(), windows=len(d.windows()),
          active=d.window.get_active_tab().get_document().get_short_name_for_display())
''' + QUIT

CLOSE = '''
def scenario(d):
    yield 700
    d.close_window()
    yield 1000
'''

# Window 1 keeps a.txt, window 2 gets b.txt.
TWO_WINDOWS = '''
def scenario(d):
    yield 700
    d.window.set_active_tab(d.tab(1))
    d.action("DocumentsMoveToNewWindow")
    yield 1000
    w2 = [w for w in d.windows() if w != d.window][0]
    d.log(w1=[t["title"] for t in d.tabs()], w2=[t["title"] for t in d.tabs(w2)])
'''


class RestoreTabsTest(unittest.TestCase):
    plugins = ("restore_tabs", "scratch_driver")

    def setUp(self):
        self.use(self.plugins)

    def use(self, plugins):
        sb = self.sb = XedSandbox(plugins=plugins)
        self.addCleanup(sb.cleanup)

    def make(self, *names):
        paths = [self.sb.root / name for name in names]
        for path in paths:
            path.write_text(path.stem + "\n")
        return paths

    def seed(self, *paths):
        self.sb.file_list.write_text(json.dumps([p.as_uri() for p in paths]))

    def saved(self):
        return json.loads(self.sb.file_list.read_text())

    def run_xed(self, scenario, *args):
        entries, self.out = self.sb.run(scenario, args=[str(a) for a in args])
        for e in entries:
            self.assertNotIn("error", e)
        self.assertNotIn("Traceback", self.out)
        self.assertIn("[sandbox] exit 0", self.out)
        return entries

    def start(self, *args):
        """Start xed again: (tab titles, active title, the whole log entry)."""
        entry = last(self.run_xed(LOG, *args), "tabs")
        return [t["title"] for t in entry["tabs"]], entry["active"], entry

    def test_window_close_then_restore(self):
        a, b = self.make("a.txt", "b.txt")
        self.run_xed(CLOSE, a, b)
        titles, _, entry = self.start()
        self.assertEqual(titles, ["a.txt", "b.txt"])
        self.assertEqual([(t["text"], t["modified"]) for t in entry["tabs"]], [("a", False), ("b", False)])

    def test_ctrl_q_saves_the_window_it_closes(self):
        self.run_xed('''
def scenario(d):
    yield 700
    d.action("FileQuit")
    yield 1000
''', *self.make("a.txt", "b.txt"))
        self.assertEqual(self.start()[0], ["a.txt", "b.txt"])

    def test_file_saved_from_the_closing_prompt_is_reopened(self):
        for close in ("d.close_window()", 'd.action("FileQuit")'):
            with self.subTest(close=close):
                self.use(self.plugins)
                entries = self.run_xed(f"FOLDER = {str(self.sb.root)!r}\nCLOSE = lambda d: {close}\n" + '''
def scenario(d):
    yield 700
    d.new_tab("new text")
    CLOSE(d)
    yield 800
    d.respond(Gtk.ResponseType.YES)
    yield 1000
    chooser = [w for w in Gtk.Window.list_toplevels()
               if isinstance(w, Gtk.FileChooserDialog) and w.get_visible()][0]
    chooser.set_current_folder(FOLDER)
    chooser.set_current_name("new.txt")
    yield 300
    d.log(saving=True)
    chooser.response(Gtk.ResponseType.OK)
    yield 2000
''', *self.make("a.txt"))
                self.assertTrue(last(entries, "saving")["saving"])
                self.assertEqual((self.sb.root / "new.txt").read_text(), "new text\n")
                self.assertEqual(self.start()[0], ["a.txt", "new.txt"])

    def test_last_closed_window_wins(self):
        # xed's Ctrl+Q closes only its own window, so both ways of closing count.
        for first, second in (("d.close_window()", 'd.action("FileQuit", w2)'),
                              ('d.action("FileQuit")', "d.close_window(w2)")):
            with self.subTest(first=first):
                self.use(self.plugins)
                entries = self.run_xed(TWO_WINDOWS + f"    {first}\n    yield 1000\n    {second}\n    yield 1000\n",
                                       *self.make("a.txt", "b.txt"))
                self.assertEqual((last(entries, "w1")["w1"], last(entries, "w2")["w2"]), (["a.txt"], ["b.txt"]))
                self.assertEqual(self.start()[0], ["b.txt"])

    def test_second_window_does_not_restore(self):
        self.seed(*self.make("a.txt"))
        entries = self.run_xed('''
def scenario(d):
    yield 700
    d.new_tab("x")
    d.action("DocumentsMoveToNewWindow")
    yield 1500
    d.log(all=[[t["title"] for t in d.tabs(w)] for w in d.windows()])
''' + QUIT)
        windows = last(entries, "all")["all"]
        self.assertEqual(len(windows), 2)
        self.assertEqual(sum(w.count("a.txt") for w in windows), 1)

    def test_launch_file_keeps_focus(self):
        a, b, c = self.make("a.txt", "b.txt", "c.txt")
        self.seed(a, b)
        titles, active, _ = self.start(c)
        self.assertEqual(titles, ["c.txt", "a.txt", "b.txt"])
        self.assertEqual(active, "c.txt")

    def test_launch_file_already_in_list(self):
        a, b = self.make("a.txt", "b.txt")
        self.seed(a, b)
        titles, active, _ = self.start(b)
        self.assertEqual(sorted(titles), ["a.txt", "b.txt"])
        self.assertEqual(active, "b.txt")

    def test_missing_and_folder_skipped(self):
        a, = self.make("a.txt")
        folder = self.sb.root / "folder"
        folder.mkdir()
        self.seed(self.sb.root / "deleted.txt", folder, a)
        self.assertEqual(self.start()[0], ["a.txt"])

    def test_spaces_and_non_ascii(self):
        path, = self.make("Podaci čšž 1.txt")
        self.run_xed(CLOSE, path)
        titles, _, entry = self.start()
        self.assertEqual(titles, ["Podaci čšž 1.txt"])
        self.assertEqual(entry["tabs"][0]["text"], "Podaci čšž 1")

    def test_all_closed_saves_empty(self):
        self.seed(*self.make("a.txt"))
        entries = self.run_xed('''
def scenario(d):
    yield 700
    d.log(before=[t["title"] for t in d.tabs()])
    d.action("FileCloseAll")
    yield 500
    d.close_window()
    yield 1000
''')
        self.assertEqual(last(entries, "before")["before"], ["a.txt"])
        self.assertEqual(self.saved(), [])
        _, _, entry = self.start()
        self.assertEqual([(t["untitled"], t["text"]) for t in entry["tabs"]], [(True, "")])

    def test_first_new_tab_stays_open(self):
        a, b = self.make("a.txt", "b.txt")
        self.seed(b)
        entries = self.run_xed('''
def scenario(d):
    yield 700
    d.new_tab("")
    yield 500
    d.log(titles=[t["untitled"] for t in d.tabs()])
''' + QUIT, a)
        self.assertEqual(last(entries, "titles")["titles"], [False, False, True])

    def test_unwritable_list_still_closes(self):
        self.sb.file_list.mkdir()
        self.run_xed(CLOSE, *self.make("a.txt"))
        self.assertIn("restore-tabs: could not save the file list:", self.out)

    def test_named_edit_still_prompts(self):
        entries = self.run_xed('''
def scenario(d):
    yield 700
    d.type(d.tab(0), "edit ")
    d.action("FileQuit")
    yield 800
    d.log(dialog=d.dialog() is not None)
    d.respond(Gtk.ResponseType.CANCEL)
    yield 800
    d.log(tabs=d.tabs())
''' + QUIT, *self.make("a.txt"))
        self.assertTrue(last(entries, "dialog")["dialog"])
        self.assertEqual([(t["title"], t["modified"]) for t in last(entries, "tabs")["tabs"]], [("a.txt", True)])

    def test_files_before_notes(self):
        for plugins in (("restore_tabs", "scratch_tabs", "scratch_driver"),
                        ("scratch_tabs", "restore_tabs", "scratch_driver")):
            with self.subTest(plugins=plugins):
                self.use(plugins)
                self.run_xed('''
def scenario(d):
    yield 700
    d.new_tab("n")
    yield 300
    d.close_window()
    yield 1000
''', *self.make("a.txt"))
                self.assertEqual([t["text"] for t in self.start()[2]["tabs"]], ["a", "n"])


if __name__ == "__main__":
    unittest.main()
