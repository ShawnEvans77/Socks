import io
import json
import os
import tempfile
import time
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

from tests.support import SocksDatabase

from app import menu
from src.constants import filenames
from src.utils import places, updates
from web.app import create_app

TEMPLATE_PDF = Path(filenames.asset_folder) / filenames.pdf_input_folder / filenames.starting_pdf
DOWNLOAD = "https://github.com/ShawnEvans77/Socks/releases/download/v9.0.0/SocksSetup.exe"


NOTES = """Socks makes your timesheet.

## What's new in 9.0.0

- A **gold** button, and `u` in the menu.
- *Faster* timesheets.

## What's new in 8.0.0

- Older news.
"""


def answer(tag="v9.0.0", url=DOWNLOAD, name="SocksSetup.exe", size=6):
    body = {
        "tag_name": tag,
        "body": NOTES,
        "html_url": f"https://github.com/ShawnEvans77/Socks/releases/tag/{tag}",
        "assets": [{"name": name, "browser_download_url": url, "size": size}],
    }
    return io.BytesIO(json.dumps(body).encode())


class UpdateTests(unittest.TestCase):
    def setUp(self):
        updates.forget()
        self.addCleanup(updates.forget)
        pretend = patch.dict(os.environ, {"SOCKS_PRETEND_VERSION": "1.3.0"})
        pretend.start()
        self.addCleanup(pretend.stop)

    def ask(self, response):
        with patch.object(updates, "_open", side_effect=[response]) as opened:
            return updates.newer(), opened

    def test_a_newer_release_is_found(self):
        release, _ = self.ask(answer())
        self.assertEqual(release.version, "9.0.0")
        self.assertEqual(release.installer, DOWNLOAD)
        self.assertEqual(release.size, 6)

    def test_the_same_or_an_older_release_is_nothing(self):
        for tag in ("v1.3.0", "v1.2.9", "v0.9.0"):
            with self.subTest(tag=tag):
                updates.forget()
                self.assertIsNone(self.ask(answer(tag))[0])

    def test_versions_compare_as_numbers(self):
        self.assertEqual(self.ask(answer("v1.10.0"))[0].version, "1.10.0")

    def test_no_internet_means_nothing_newer(self):
        for problem in (urllib.error.URLError("offline"), TimeoutError(), OSError()):
            with self.subTest(problem=type(problem).__name__):
                updates.forget()
                with patch.object(updates, "_open", side_effect=problem):
                    self.assertIsNone(updates.newer())

    def test_an_odd_answer_is_nothing(self):
        for response in (io.BytesIO(b"not json"), io.BytesIO(b"{}"), answer(tag="latest")):
            with self.subTest(response=response.getvalue()[:20]):
                updates.forget()
                self.assertIsNone(self.ask(response)[0])

    def test_only_the_installer_from_this_project_is_used(self):
        self.assertIsNone(self.ask(answer(url="https://example.com/SocksSetup.exe"))[0])
        updates.forget()
        self.assertIsNone(self.ask(answer(name="Socks.zip"))[0])

    def test_only_the_latest_version_s_news_is_kept_without_markdown(self):
        release, _ = self.ask(answer())
        self.assertEqual(release.notes, ("A gold button, and u in the menu.", "Faster timesheets."))
        self.assertEqual(updates.whats_new(NOTES, "7.0.0"), ())
        self.assertEqual(updates.whats_new(None, "9.0.0"), ())

    def test_check_now_asks_again_and_knows_the_latest_even_when_it_is_not_newer(self):
        self.ask(answer(tag="v1.3.0"))
        self.assertIsNone(updates.known())
        with patch.object(updates, "_open", side_effect=[answer()]):
            self.assertEqual(updates.check_now().version, "9.0.0")
        self.assertEqual(updates.known().version, "9.0.0")
        self.assertEqual(updates.seen().version, "9.0.0")

    def test_check_now_offline_keeps_what_was_known(self):
        self.ask(answer())
        with patch.object(updates, "_open", side_effect=urllib.error.URLError("offline")):
            self.assertIsNone(updates.check_now())
        self.assertEqual(updates.known().version, "9.0.0")

    def test_github_is_asked_once_per_start(self):
        _, opened = self.ask(answer())
        updates.newer()
        self.assertEqual(opened.call_count, 1)
        self.assertEqual(updates.known().version, "9.0.0")

    def test_a_copy_run_from_source_never_asks(self):
        with patch.dict(os.environ, {"SOCKS_PRETEND_VERSION": ""}), patch.object(updates, "_open") as opened:
            self.assertIsNone(updates.newer())
            updates.check_soon()
        opened.assert_not_called()

    def release(self, size):
        return updates.Release("9.0.0", DOWNLOAD, size, "")

    def test_download_keeps_a_whole_installer(self):
        with patch.object(updates, "_open", return_value=io.BytesIO(b"MZ1234")):
            path = updates.download(self.release(6))
        self.addCleanup(lambda: (path.unlink(), path.parent.rmdir()))
        self.assertEqual(path.read_bytes(), b"MZ1234")

    def downloads(self):
        return set(Path(tempfile.gettempdir()).glob("socks-update-*"))

    def test_a_short_or_wrong_download_is_refused_and_removed(self):
        before = self.downloads()
        for body in (b"MZ12", b"<html>"):
            with self.subTest(body=body), patch.object(updates, "_open", return_value=io.BytesIO(body)):
                with self.assertRaises(updates.UpdateError):
                    updates.download(self.release(6))
        self.assertEqual(self.downloads(), before)

    def test_a_failed_download_says_so_and_leaves_nothing(self):
        before = self.downloads()
        with patch.object(updates, "_open", side_effect=urllib.error.URLError("offline")):
            with self.assertRaisesRegex(updates.UpdateError, "internet"):
                updates.download(self.release(6))
        self.assertEqual(self.downloads(), before)

    def test_disk_trouble_while_downloading_is_explained(self):
        with patch.object(updates.tempfile, "mkdtemp", side_effect=OSError("full")):
            with self.assertRaisesRegex(updates.UpdateError, "disk"):
                updates.download(self.release(6))
        before = self.downloads()
        with patch.object(updates, "_open", return_value=io.BytesIO(b"MZ1234")), \
                patch.object(Path, "stat", side_effect=PermissionError):
            with self.assertRaises(updates.UpdateError):
                updates.download(self.release(6))
        self.assertEqual(self.downloads(), before)

    def test_the_last_update_is_cleared_once_it_is_old(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(updates.tempfile, "gettempdir", return_value=temp):
            old, fresh = Path(temp, "socks-update-old"), Path(temp, "socks-update-fresh")
            for folder in (old, fresh):
                folder.mkdir()
                (folder / "SocksSetup.exe").write_bytes(b"MZ")
            os.utime(old, (0, 0))
            updates._clear_old_downloads()
            self.assertFalse(old.exists())
            self.assertTrue(fresh.exists())

    @unittest.skipUnless(os.name == "nt", "the installer is Windows only")
    def test_the_installer_runs_silently_and_reopens_the_program(self):
        with patch.object(updates.subprocess, "Popen") as popen:
            updates.start_installer(Path("C:/x/SocksSetup.exe"), "cmd")
        command = popen.call_args.args[0]
        self.assertIn("/SILENT", command)
        self.assertIn("/reopen=cmd", command)

    def test_the_menu_offers_an_update_only_when_there_is_one(self):
        self.assertFalse(menu._update())
        self.ask(answer())
        with patch.object(updates, "download", return_value=Path("SocksSetup.exe")), \
                patch.object(places, "INSTALLED", True), \
                patch.object(updates, "start_installer") as start, patch("builtins.print"):
            self.assertTrue(menu._update())
        start.assert_called_once_with(Path("SocksSetup.exe"), reopen="cmd")

    def test_an_unzipped_copy_opens_the_download_page_instead(self):
        self.ask(answer())
        with patch.object(updates, "download") as download, patch("builtins.print"), \
                patch.object(menu.webbrowser, "open") as opened:
            self.assertFalse(menu._update())
        download.assert_not_called()
        opened.assert_called_once_with("https://github.com/ShawnEvans77/Socks/releases/tag/v9.0.0")

    def test_the_first_menu_already_offers_the_update(self):
        def slow(*_):
            time.sleep(0.2)
            return answer()

        printed = io.StringIO()
        with patch.object(updates, "_open", side_effect=slow), \
                patch.object(updates, "_clear_old_downloads"), \
                patch.object(menu.timesheet, "get_ready"), \
                patch("builtins.input", side_effect=["q"]), patch("sys.stdout", printed):
            menu.main()
        self.assertIn("Update to 9.0.0", printed.getvalue())

    def test_waiting_gives_up_when_github_is_slow(self):
        def slower(*_):
            time.sleep(1)
            return answer()

        with patch.object(updates, "_open", side_effect=slower), \
                patch.object(updates, "_clear_old_downloads"):
            updates.check_soon()
            started = time.monotonic()
            self.assertIsNone(updates.wait(0.1))
            self.assertLess(time.monotonic() - started, 0.5)
            self.assertEqual(updates.wait(3).version, "9.0.0")

    def test_the_menu_keeps_going_when_the_download_fails(self):
        self.ask(answer())
        with patch.object(updates, "download", side_effect=updates.UpdateError("No.")), \
                patch.object(places, "INSTALLED", True), \
                patch.object(updates, "start_installer") as start, patch("builtins.print"):
            self.assertFalse(menu._update())
        start.assert_not_called()


class UpdateRouteTests(unittest.TestCase):
    def setUp(self):
        updates.forget()
        self.addCleanup(updates.forget)
        self.tmp = tempfile.TemporaryDirectory(prefix="socks-update-tests-")
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        SocksDatabase(str(root / "socks.db")).ensure_schema()
        app = create_app(root / "socks.db", TEMPLATE_PDF, root / "timesheets", root / "starter.db")
        self.client = app.test_client()

    def test_from_source_there_is_never_an_update(self):
        with patch.object(updates, "_open") as opened:
            body = self.client.get("/api/update").get_json()
        self.assertIsNone(body["latest"])
        opened.assert_not_called()

    def test_checking_from_source_shows_the_latest_release_but_offers_nothing(self):
        with patch.object(updates, "_open", side_effect=[answer()]):
            body = self.client.post("/api/update/check", json={}).get_json()
        self.assertEqual(body["notes"], ["A gold button, and u in the menu.", "Faster timesheets."])
        self.assertTrue(body["reached"])
        self.assertIsNone(body["latest"])
        self.assertEqual(body["newest"], "9.0.0")  # so Settings doesn't say "Up to date"
        with patch.object(updates, "current", return_value="9.0.0"), \
                patch.object(updates, "_open", side_effect=[answer()]):
            self.assertIsNone(self.client.post("/api/update/check", json={}).get_json()["newest"])

    def test_checking_offers_a_newer_release_to_the_programs(self):
        with patch.dict(os.environ, {"SOCKS_PRETEND_VERSION": "1.0.0"}), \
                patch.object(updates, "_open", side_effect=[answer()]):
            body = self.client.post("/api/update/check", json={}).get_json()
        self.assertEqual((body["current"], body["latest"]), ("1.0.0", "9.0.0"))

    def test_checking_offline_says_github_was_not_reached(self):
        with patch.object(updates, "_open", side_effect=urllib.error.URLError("offline")):
            body = self.client.post("/api/update/check", json={}).get_json()
        self.assertFalse(body["reached"])

    def test_a_newer_release_is_reported(self):
        with patch.dict(os.environ, {"SOCKS_PRETEND_VERSION": "1.0.0"}), \
                patch.object(updates, "_open", side_effect=[answer()]):
            body = self.client.get("/api/update").get_json()
        self.assertEqual(body["current"], "1.0.0")
        self.assertEqual(body["latest"], "9.0.0")
        self.assertTrue(body["page"].endswith("/v9.0.0"))
        self.assertFalse(body["installs"])  # only a copy the installer made can
