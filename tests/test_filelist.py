import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from filelist import default_path, load, save


class FileListTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "xed" / "restore-tabs.json"

    def test_round_trip_keeps_order(self):
        save(self.path, ["file:///b", "file:///a%20%C4%8D"])
        self.assertEqual(load(self.path), ["file:///b", "file:///a%20%C4%8D"])

    def test_file_is_private_and_no_temp_left(self):
        save(self.path, ["file:///a"])
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(os.listdir(self.path.parent), ["restore-tabs.json"])

    def test_empty_list_replaces_old_one(self):
        save(self.path, ["file:///a"])
        save(self.path, [])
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


if __name__ == "__main__":
    unittest.main()
