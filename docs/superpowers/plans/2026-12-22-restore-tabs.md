# Restore Tabs Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A xed plugin that reopens the named files that were open when xed was last closed.

**Architecture:** `filelist.py` (pure Python) loads and saves a JSON list of URIs. `__init__.py` (GTK glue) saves it on window close and on quit, and restores it once per process. It is independent of Scratch Tabs.

**Tech Stack:** Python 3 stdlib, PyGObject, GTK 3, libpeas, `unittest`.

**Spec:** docs/superpowers/specs/2026-12-22-restore-tabs-design.md

## Global Constraints

- Only packages xed already installs on Debian/Mint. No build step, settings schema or third-party modules.
- New MIT code; copy nothing from the GPL-3 original.
- Never touch the user's running xed, settings or files. All xed runs go through `XedSandbox`.
- `make install`, enabling the plugin and importing the old list each need the user's yes.
- Work on branch `restore-tabs`. Run the commit steps only if the user has said yes to commits.
- Don't change `scratch-tabs/` code.

## Verified on xed 3.9.5 (sandbox probes)

- `Xed.commands_load_locations(window, [Gio.File], None, 0)` is safe at startup, reuses xed's blank tab, and focuses the first file it opens.
- Queued from `do_activate` with `GLib.idle_add(cb, priority=GLib.PRIORITY_HIGH)`, it runs after xed's startup tab exists and before Scratch Tabs restores: files came before notes in 12 of 12 runs, in both plugin orders. At default priority, notes came first on a plain start.
- Ctrl+Q (`FileQuit`) emits no `delete-event`, so it needs an emission hook on `Gtk.Action::activate`.
- Baseline before this work: 11/11 unit tests and 17/21 sandbox tests pass. The 4 failures come from the old plugin being gone.

## Review Focus

- The launched file is also in the saved list: one tab, and it has focus (Task 2).
- A saved path was deleted or is now a folder: skipped, the rest open (Task 2).
- The list file is damaged or has the wrong shape: treated as empty, xed starts normally (Task 1).
- File names with spaces or non-ASCII letters: reopened correctly (Task 2).
- The list can't be written: a warning on stderr, and xed still closes (Task 2).

---

### Task 1: File list storage

**Files:**
- Create: `restore-tabs/restore_tabs/filelist.py`
- Create: `tests/test_filelist.py`
- Modify: `Makefile` (`test`: add `restore-tabs/restore_tabs` to PYTHONPATH, pattern `test_*.py`)

**Interfaces:**
- Produces: `default_path() -> Path`, `load(path: Path) -> list[str]`, `save(path: Path, uris: list[str]) -> None` (raises `OSError`)

- [ ] **Step 1: Write the failing tests** (`self.path` is `<tempdir>/xed/restore-tabs.json`; its parent does not exist yet)

```python
def test_round_trip_keeps_order(self):
    save(self.path, ["file:///b", "file:///a%20%C4%8D"])
    self.assertEqual(load(self.path), ["file:///b", "file:///a%20%C4%8D"])

def test_file_is_private_and_no_temp_left(self):
    save(self.path, ["file:///a"])
    self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
    self.assertEqual(os.listdir(self.path.parent), ["restore-tabs.json"])

def test_empty_list_replaces_old_one(self):
    save(self.path, ["file:///a"]); save(self.path, [])
    self.assertEqual(load(self.path), [])

def test_missing_or_damaged_is_empty(self):
    self.assertEqual(load(self.path), [])
    self.path.parent.mkdir(parents=True)
    for bad in (b"", b"{", b'{"a": 1}', b"[1, null]", b"\xff\xfe"):
        self.path.write_bytes(bad)
        self.assertEqual(load(self.path), [], bad)

def test_default_path_uses_xdg_data_home(self):
    with mock.patch.dict(os.environ, {"XDG_DATA_HOME": "/x"}):
        self.assertEqual(default_path(), Path("/x/xed/restore-tabs.json"))
```

- [ ] **Step 2:** Run `make test`. Expected: import error for `filelist`.
- [ ] **Step 3: Implement `filelist.py`.** Plain JSON array, UTF-8. Write to a temp file in the same folder, fsync, then `os.replace`. Without `XDG_DATA_HOME`, use `~/.local/share`. Drop non-string items on load.
- [ ] **Step 4:** Run `make test`. Expected: 16 tests, OK.
- [ ] **Step 5: Commit** `feat: store the list of open files for Restore Tabs`

### Task 2: The plugin

**Files:**
- Create: `restore-tabs/restore-tabs.plugin` (same keys as `scratch-tabs.plugin`; `Module=restore_tabs`, `Name=Restore Tabs`)
- Create: `restore-tabs/restore_tabs/__init__.py`
- Create: `tests/integration/test_restore_tabs.py`
- Modify: `tests/integration/xedsandbox.py` (link `restore-tabs/` too; default plugins `("restore_tabs", "scratch_tabs", "scratch_driver")`; drop the old plugin's keyfile section)

**Interfaces:**
- Consumes: `filelist.default_path/load/save` from Task 1
- Produces: `RestoreTabsWindowActivatable(GObject.Object, Xed.WindowActivatable)`; module functions `_uris(windows) -> list[str]`, `_save(windows) -> None`, `_openable(uris) -> list[Gio.File]`

- [ ] **Step 1: Write the failing sandbox tests.** Seed files under `self.sb.root`. Unless noted, plugins are `("restore_tabs", "scratch_driver")` and tabs are compared by title.

| Test | Session 1 | Assertion |
|---|---|---|
| `test_window_close_then_restore` | open a, b; `d.close_window()` | next start: tabs `["a.txt", "b.txt"]`, no blank tab, none modified |
| `test_ctrl_q_saves_all_windows` | a in window 1, b moved to window 2; `FileQuit` | next start: one window with both files |
| `test_last_closed_window_wins` | same two windows; close window 1, then window 2 | next start: `["b.txt"]` |
| `test_second_window_does_not_restore` | saved `[a]`; start, then move a tab to a new window | a.txt is open once across all windows |
| `test_launch_file_keeps_focus` | saved `[a, b]`; start with c | tabs `["c.txt", "a.txt", "b.txt"]`, active `c.txt` |
| `test_launch_file_already_in_list` | saved `[a, b]`; start with b | a and b once each, active `b.txt` |
| `test_missing_and_folder_skipped` | saved `[deleted, folder, a]` | tabs `["a.txt"]` |
| `test_spaces_and_non_ascii` | open `Podaci čšž 1.txt`; close window | next start: same title and text |
| `test_all_closed_saves_empty` | saved `[a]`; `FileCloseAll`; close window | list is `[]`; next start: one blank tab |
| `test_first_new_tab_stays_open` | start with a; `d.new_tab("")` | the new tab is still open 500 ms later |
| `test_unwritable_list_still_closes` | make the list path a folder; close window | output has `restore-tabs:` and `[sandbox] exit 0` |
| `test_named_edit_still_prompts` | edit a; `FileQuit` | xed's save dialog is showing; Cancel keeps a.txt open and modified |
| `test_files_before_notes` (with `scratch_tabs`, both plugin orders) | open a, note "n"; close window | next start: texts `["a", "n"]` |

- [ ] **Step 2:** Run `PYTHONPATH=tests/integration python3 -m unittest test_restore_tabs -v`. Expected: the restore tests fail.
- [ ] **Step 3: Implement `__init__.py`.**
  - `do_activate`: connect `delete-event` to save this window's files and return False. On the first activation in the process, queue the restore at `GLib.PRIORITY_HIGH` and install the `FileQuit` emission hook, which saves `Xed.App.get_default().get_main_windows()` and returns True.
  - `do_deactivate`: disconnect. The hook does nothing while no instance is active.
  - `_uris`: `doc.get_file().get_location()` for each document in tab order; skip None and duplicates.
  - `_openable`: for native files, keep only existing non-folders. Keep remote URIs unchecked, so startup never waits on the network.
  - Restore: if the active tab already has a file location, make it active again after loading. Do nothing when the list is empty.
  - `_save`: catch `OSError` and print `restore-tabs: could not save the file list: <error>` to stderr.
  - A cancelled close leaves the new list saved; the next real close overwrites it.
- [ ] **Step 4:** Run the same command. Expected: all pass, no `exit 139`.
- [ ] **Step 5: Commit** `feat: Restore Tabs plugin`

### Task 3: Scratch Tabs tests, install and docs

**Files:**
- Modify: `tests/integration/test_scratch_tabs.py`, `Makefile`, `README.md`, `CLAUDE.md` (local, not in git)

- [ ] **Step 1: Update the tests that relied on the old plugin.**
  - Remove the three `d.new_tab("")` throwaway lines and their comments.
  - In `test_m9_closing_one_window_keeps_its_notes` and `test_m7_save_as_turns_note_into_file`, ignore xed's blank, unmodified startup tab in the first session.
  - In `test_tab_closed_by_another_plugin_keeps_note`, close the "three" tab with `d.window.close_tab(tab)`. The new plugin never closes tabs, so the test would otherwise prove nothing.
- [ ] **Step 2:** Run `make test itest`. Expected: 16 unit tests and every sandbox test pass.
- [ ] **Step 3: Extend `install` and `uninstall`** to link and remove `restore-tabs.plugin` and `restore_tabs`. Check with `make install PLUGIN_DIR=<temp folder>`: 4 links that resolve; `uninstall` leaves the folder empty.
- [ ] **Step 4: Docs.** README: cover both plugins, the list's location, the Ctrl+Q behaviour and the packages needed; remove the old plugin's quirks. CLAUDE.md: xed 3.9.5, the new plugin, the verified facts above; remove notes about the old plugin.
- [ ] **Step 5: Commit** `test, docs: use the new Restore Tabs plugin`

### Task 4: Switch over the user's xed (ask first)

- [ ] **Step 1:** Ask for a yes to each: install the links; import the old list; replace the dead `restore-tabs` entry with `restore_tabs` in `active-plugins`.
- [ ] **Step 2:** With xed closed, do only what was approved. Import: read `dconf read /com/github/tudo75/xed-restore-tabs-plugin/uris` and pass it to `filelist.save`, only if no list exists yet. Leave the old dconf key in place.
- [ ] **Step 3:** The user starts xed and confirms their files reopen.
