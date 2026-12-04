"""Тесты установки модпаков Modrinth (.mrpack): индекс, файлы, overrides."""
import json
import os
import shutil
import tempfile
import unittest
import zipfile

from m3mc.core import modpack


def make_mrpack(path: str, index: dict, overrides: dict = None) -> None:
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("modrinth.index.json", json.dumps(index))
        for name, data in (overrides or {}).items():
            zf.writestr(name, data)


INDEX = {
    "formatVersion": 1,
    "game": "minecraft",
    "versionId": "1.0",
    "name": "Test Pack",
    "files": [
        {"path": "mods/sodium.jar", "hashes": {"sha1": "aa"},
         "env": {"client": "required", "server": "required"},
         "downloads": ["http://example/sodium.jar"], "fileSize": 100},
        {"path": "mods/serveronly.jar", "hashes": {},
         "env": {"client": "unsupported", "server": "required"},
         "downloads": ["http://example/server.jar"], "fileSize": 50},
        {"path": "../evil.jar", "hashes": {},
         "env": {"client": "required"}, "downloads": ["http://example/e.jar"]},
        {"path": "mods/nourl.jar", "hashes": {}, "env": {"client": "required"},
         "downloads": []},
    ],
    "dependencies": {"minecraft": "1.20.1", "fabric-loader": "0.15.0"},
}


class TestIndex(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.pack = os.path.join(self.tmp, "pack.mrpack")
        make_mrpack(self.pack, INDEX)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_read_index(self):
        self.assertEqual(modpack.read_index(self.pack)["name"], "Test Pack")

    def test_dependencies(self):
        deps = modpack.dependencies(modpack.read_index(self.pack))
        self.assertEqual(deps["minecraft"], "1.20.1")
        self.assertEqual(deps["fabric"], "0.15.0")
        self.assertEqual(deps.get("forge"), "")

    def test_client_files_filters_unsupported_and_unsafe(self):
        files = modpack.client_files(modpack.read_index(self.pack))
        names = [f["path"] for f in files]
        self.assertEqual(names, ["mods/sodium.jar"])

    def test_plan_counts_only_client_files(self):
        self.assertEqual(modpack.plan(modpack.read_index(self.pack)), 100)

    def test_install_downloads_and_copies_overrides(self):
        calls = []

        def fake_download(url, dest, *, sha1=None, size=None, progress=None, retries=3):
            calls.append((url, dest, sha1, size))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, "wb") as fh:
                fh.write(b"jar")

        game = os.path.join(self.tmp, "game")
        pack2 = os.path.join(self.tmp, "pack2.mrpack")
        make_mrpack(pack2, INDEX, {"overrides/config/a.txt": "cfg",
                                   "client-overrides/options.txt": "opt",
                                   "server-overrides/x.txt": "srv"})
        orig = modpack.dl.download
        modpack.dl.download = fake_download
        try:
            result = modpack.install(pack2, game)
        finally:
            modpack.dl.download = orig

        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][0], "http://example/sodium.jar")
        self.assertTrue(calls[0][1].endswith(os.path.join("mods", "sodium.jar")))
        self.assertTrue(os.path.isfile(os.path.join(game, "mods", "sodium.jar")))
        self.assertTrue(os.path.isfile(os.path.join(game, "config", "a.txt")))
        self.assertTrue(os.path.isfile(os.path.join(game, "options.txt")))
        self.assertFalse(os.path.exists(os.path.join(game, "server-overrides")))
        self.assertEqual(result["minecraft"], "1.20.1")
        self.assertEqual(result["fabric"], "0.15.0")

    def test_install_project_downloads_mrpack(self):
        seen = {}

        def fake_download(url, dest, *, sha1=None, size=None, progress=None, retries=3):
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            if url.endswith(".mrpack"):
                shutil.copyfile(self.pack, dest)
                seen["url"] = url
            else:
                with open(dest, "wb") as fh:
                    fh.write(b"jar")
            return True

        orig_dl = modpack.dl.download
        orig_version = modpack.modrinth.latest_version
        modpack.dl.download = fake_download
        modpack.modrinth.latest_version = lambda *a, **k: {
            "files": [{"filename": "pack.mrpack", "url": "http://example/pack.mrpack",
                       "size": 10, "primary": True, "hashes": {}}]}
        orig_pick = modpack.modrinth.pick_file
        modpack.modrinth.pick_file = lambda v: {
            "filename": "pack.mrpack", "url": "http://example/pack.mrpack",
            "size": 10, "hashes": {}}
        try:
            game = os.path.join(self.tmp, "g2")
            result = modpack.install_project("pid", game)
        finally:
            modpack.dl.download = orig_dl
            modpack.modrinth.latest_version = orig_version
            modpack.modrinth.pick_file = orig_pick
        self.assertEqual(seen["url"], "http://example/pack.mrpack")
        self.assertTrue(os.path.isfile(os.path.join(game, "mods", "sodium.jar")))
        self.assertEqual(result["minecraft"], "1.20.1")

    def test_install_project_without_version_raises(self):
        orig = modpack.modrinth.latest_version
        modpack.modrinth.latest_version = lambda *a, **k: None
        try:
            with self.assertRaises(RuntimeError):
                modpack.install_project("x", os.path.join(self.tmp, "g3"))
        finally:
            modpack.modrinth.latest_version = orig


if __name__ == "__main__":
    unittest.main()
