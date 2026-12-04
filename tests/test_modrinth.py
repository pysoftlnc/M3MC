"""Тесты Modrinth: выбор файла, поиск, установка (с подменой HTTP)."""
import os
import shutil
import tempfile
import unittest

from m3mc.core import modrinth


class TestPickFile(unittest.TestCase):
    def test_prefers_primary_zip(self):
        version = {"files": [
            {"filename": "a.jar", "url": "u1"},
            {"filename": "pack.zip", "url": "u2", "primary": True},
        ]}
        self.assertEqual(modrinth.pick_file(version)["url"], "u2")

    def test_zip_without_primary(self):
        version = {"files": [{"filename": "a.jar", "url": "u1"},
                             {"filename": "b.zip", "url": "u2"}]}
        self.assertEqual(modrinth.pick_file(version)["url"], "u2")

    def test_no_files(self):
        self.assertIsNone(modrinth.pick_file({"files": []}))

    def test_only_jar_falls_back(self):
        version = {"files": [{"filename": "a.jar", "url": "u1"}]}
        self.assertEqual(modrinth.pick_file(version)["url"], "u1")


class TestSearch(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_install_downloads_into_resourcepacks(self):
        calls = {}

        def fake_get(url, params=None):
            calls["url"] = url
            calls["params"] = params
            if url.endswith("/version"):
                return [{"files": [{"filename": "MyPack.zip", "url": "http://example/pack.zip",
                                    "size": 4, "hashes": {}}]}]
            return {}

        def fake_download(url, dest, *, sha1=None, size=None, progress=None, retries=3):
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, "wb") as fh:
                fh.write(b"data")
            return True

        orig_get, orig_dl = modrinth._get, modrinth.dl.download
        modrinth._get = fake_get
        modrinth.dl.download = fake_download
        try:
            path = modrinth.install({"id": "abc", "title": "T", "slug": "mypack"},
                                    self.tmp, "1.20.1")
        finally:
            modrinth._get, modrinth.dl.download = orig_get, orig_dl
        self.assertTrue(path.endswith(os.path.join("resourcepacks", "MyPack.zip")))
        self.assertTrue(os.path.isfile(path))
        self.assertIn("game_versions", calls["params"] or {})

    def test_install_raises_without_versions(self):
        orig = modrinth.project_versions
        modrinth.project_versions = lambda *a, **k: []
        try:
            with self.assertRaises(RuntimeError):
                modrinth.install({"id": "x", "title": "T"}, self.tmp)
        finally:
            modrinth.project_versions = orig


if __name__ == "__main__":
    unittest.main()
