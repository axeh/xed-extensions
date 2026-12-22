# Restore Tabs for xed: design

Date: 2026-12-22. Status: approved in conversation.

## Intent
Reopen the named files that were open when xed was last closed. Replaces tudo75's
xed-restore-tabs-plugin, which was removed just before the xed 3.9.5 upgrade.

## Goals
- Closing a window with × saves its named files, in tab order; the next start reopens them.
- Only the first window of a process restores. With several windows, the last one closed wins.
- Ctrl+Q saves too. (Changed during the build: xed's Ctrl+Q closes only its own window, so it saves
  that window's files, exactly like ×.)
- Files that no longer exist are skipped.
- Works alone and together with Scratch Tabs.

## Non-goals
- Untitled tabs (Scratch Tabs owns those), unsaved edits, cursor position, named sessions.
- An "Enable" checkbox: disabling the plugin does the same.

## Anti-goals
- Closing a tab the user opened (a quirk of the original).
- Suppressing or changing xed's "Save changes?" prompt.

## Constraints
- Minimal packages: only what xed already installs on Debian/Mint (Python 3 stdlib, PyGObject,
  GTK 3, libpeas). No build step, settings schema, or third-party modules. Sandbox tests also
  need broadwayd and dbus-run-session, as they do today.
- New MIT code; the original is GPL-3, so none of its code is copied.
- Tests never touch the user's running xed, settings or files.
- Installing into the real xed, and importing the old file list, each need the user's yes.

## Approaches
1. **Separate Python plugin, `restore-tabs/` (picked).** Independent on/off, no compiling.
2. Rebuild the Vala original: build tools, system-wide install, may break on xed upgrades, GPL-3.
3. Merge into Scratch Tabs: neither feature could be turned off separately.

## Shape
- `restore-tabs/restore-tabs.plugin`, module `restore_tabs` (the old module was `restore-tabs`).
- A pure Python store: JSON list of URIs under `$XDG_DATA_HOME/xed/`, mode 0600, atomic writes;
  a missing or damaged file means an empty list.
- GTK glue: a `Xed.WindowActivatable` that saves on close and quit, and restores once at startup.
- `make install` / `uninstall` cover both plugins. README and tests are updated.
- The sandbox uses this plugin in place of the removed one; Scratch Tabs is rechecked on 3.9.5.

## Left to the builder
- Which xed call opens the files safely from Python on 3.9.5 (prove it in the sandbox).
- Ordering against Scratch Tabs' restore, keeping files before notes.
- What happens to the saved list when a close is cancelled.
