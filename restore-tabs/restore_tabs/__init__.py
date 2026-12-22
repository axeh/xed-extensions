"""Restore Tabs: reopen the files that were open when xed was last closed.

Closing a window (its × or Ctrl+Q) saves the list of its named files; the first
window of the next xed process reopens them. With several windows, the last one
closed wins. Untitled tabs are not handled here (see Scratch Tabs).
"""

import sys

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Xed", "1.0")
from gi.repository import Gio, GLib, GObject, Gtk, Xed  # noqa: E402

from . import filelist  # noqa: E402

_RESTORED = False
_QUIT_HOOK_INSTALLED = False
_INSTANCES = set()


def _uris(docs):
    """URIs of the named files among ``docs``, in order."""
    locations = (doc.get_file().get_location() for doc in docs)
    return list(dict.fromkeys(loc.get_uri() for loc in locations if loc is not None))


def _save(docs):
    try:
        filelist.save(filelist.default_path(), _uris(docs))
    except OSError as e:
        print(f"restore-tabs: could not save the file list: {e}", file=sys.stderr)


def _openable(uris):
    """Files worth opening: local ones must exist and not be folders.

    Remote ones are not checked, so startup never waits for the network.
    """
    files = [Gio.File.new_for_uri(uri) for uri in uris]
    missing = (Gio.FileType.UNKNOWN, Gio.FileType.DIRECTORY)
    return [f for f in files
            if not f.is_native() or f.query_file_type(Gio.FileQueryInfoFlags.NONE, None) not in missing]


def _on_action_activate(action):
    """Emission hook: Ctrl+Q closes its window without a delete-event."""
    if action.get_name() == "FileQuit":
        for instance in _INSTANCES:
            groups = instance.window.get_ui_manager().get_action_groups()
            if any(group.get_action("FileQuit") == action for group in groups):
                instance._on_closing()
    return True


class RestoreTabsWindowActivatable(GObject.Object, Xed.WindowActivatable):
    window = GObject.Property(type=Xed.Window)

    def do_activate(self):
        global _QUIT_HOOK_INSTALLED, _RESTORED
        self._delete_handler = self.window.connect("delete-event", self._on_delete_event)
        self._saved_handlers = []
        _INSTANCES.add(self)
        if not _QUIT_HOOK_INSTALLED:
            _QUIT_HOOK_INSTALLED = True
            GObject.add_emission_hook(Gtk.Action, "activate", _on_action_activate)
        if not _RESTORED:
            _RESTORED = True
            # High priority: after xed opens its startup tab, but before Scratch
            # Tabs restores its notes, so files come first.
            GLib.idle_add(self._restore, priority=GLib.PRIORITY_HIGH)

    def do_deactivate(self):
        self.window.disconnect(self._delete_handler)
        self._stop_watching()
        _INSTANCES.discard(self)

    def _on_delete_event(self, window, event):
        self._on_closing()
        return False

    def _on_closing(self):
        """Save the list, and again whenever xed's closing prompt saves a file.

        That can name an untitled tab after other tabs are already gone, so
        the list is always built from the tabs open when closing started.
        """
        self._stop_watching()
        docs = self.window.get_documents()
        _save(docs)
        self._saved_handlers = [(doc, doc.connect("saved", lambda *args: _save(docs))) for doc in docs]

    def _stop_watching(self):
        for doc, handler in self._saved_handlers:
            doc.disconnect(handler)
        self._saved_handlers = []

    def _restore(self):
        files = _openable(filelist.load(filelist.default_path()))
        if files:
            active = self.window.get_active_tab()
            # Reuses xed's blank startup tab; a file already open is not opened twice.
            Xed.commands_load_locations(self.window, files, None, 0)
            if active is not None and active.get_document().get_file().get_location() is not None:
                self.window.set_active_tab(active)  # the file xed was launched with
        return False
