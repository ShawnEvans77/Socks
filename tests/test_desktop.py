"""The downloaded programs: where they keep files, and the window."""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.utils import places


class TempFolder(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve()


class PlacesTests(TempFolder):
    def test_source_folder_keeps_everything_inside_it(self):
        with patch.dict(os.environ, {"SOCKS_HOME": ""}):
            self.assertEqual(places.database(), places.ROOT / "resources" / "database" / "socks.db")
            self.assertEqual(places.timesheets(), places.ROOT / "timesheets")
        self.assertTrue(places.template_pdf().is_file())
        self.assertTrue(places.starter_database().is_file())

    def test_downloaded_programs_never_write_beside_themselves(self):
        with patch.dict(os.environ, {"SOCKS_HOME": ""}), patch.object(places, "PACKAGED", True):
            for path in (places.database(), places.timesheets()):
                self.assertFalse(path.is_relative_to(places.ROOT), path)

    def test_chosen_home_holds_both(self):
        with patch.dict(os.environ, {"SOCKS_HOME": str(self.home)}):
            self.assertEqual(places.database(), self.home / "socks.db")
            self.assertEqual(places.timesheets(), self.home / "timesheets")


@unittest.skipUnless(sys.platform == "win32", "The window is for Windows")
class WindowTests(TempFolder):
    def setUp(self):
        super().setUp()
        from desktop import window
        self.window = window

    def test_size_and_colors_are_remembered(self):
        path = self.home / "window.json"
        memory = self.window.Memory(path)
        memory.width, memory.height = 700, 600
        self.assertTrue(memory.set_colors("#5f1430", "#191317"))
        memory.save()
        again = self.window.Memory(path)
        self.assertEqual((again.width, again.height, again.page), (700, 600, "#191317"))

    def test_bad_memory_is_ignored(self):
        path = self.home / "window.json"
        for text in ("", "[]", "{}", json.dumps({"width": "wide"})):
            with self.subTest(text=text):
                path.write_text(text, encoding="utf-8")
                self.assertFalse(self.window.Memory(path).maximized)
        self.assertFalse(self.window.Memory(path).set_colors("red", "#191317"))

    def test_window_fits_a_small_screen(self):
        with patch.object(self.window.windows, "room_on_screen", return_value=(1024, 560)):
            memory = self.window.Memory(self.home / "none.json")
        self.assertEqual((memory.width, memory.height), (1024, 560))

    def test_only_saved_timesheets_can_be_opened(self):
        sheets = self.home / "timesheets"
        sheets.mkdir()
        (sheets / "Person_Timesheet_4.pdf").write_bytes(b"%PDF")
        (self.home / "secret.pdf").write_bytes(b"%PDF")
        shell = self.window.Shell("http://127.0.0.1:1/", None)
        with patch.dict(os.environ, {"SOCKS_HOME": str(self.home)}), \
             patch.object(self.window.os, "startfile") as opened, \
             patch.object(self.window.windows, "say") as say:
            for name in ("../secret.pdf", str(self.home / "secret.pdf"), "nope.pdf", None):
                shell.open_timesheet(name)
            opened.assert_not_called()
            self.assertEqual(say.call_count, 4)
            shell.open_timesheet("Person_Timesheet_4.pdf")
            opened.assert_called_once_with(sheets / "Person_Timesheet_4.pdf")

    def test_server_answers_on_another_port_when_its_own_is_taken(self):
        from desktop.server import Server
        first = Server(0)
        port = int(first.url.rsplit(":", 1)[1].strip("/"))
        second = Server(port)
        self.assertNotEqual(first.url, second.url)
        first._socket.close()
        second._socket.close()


if __name__ == "__main__":
    unittest.main()
