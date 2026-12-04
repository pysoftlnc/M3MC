"""Тесты загрузчиков и раскладки папок."""
import json
import os
import shutil
import tempfile
import unittest

from m3mc.core import loaders
from m3mc.core.installer import Installer
from m3mc.core.version import inherits_merge


class TestFabric(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_install_writes_profile(self):
        orig = loaders.fabric_meta
        loaders.fabric_meta = lambda gv, lv=None: {
            "id": "fabric-loader-0.16.9-1.20.1", "inheritsFrom": "1.20.1",
            "mainClass": "net.fabricmc.loader.impl.launch.knot.KnotClient",
            "libraries": [{"name": "a:b:1"}], "arguments": {"game": [], "jvm": []},
        }
        try:
            vid = loaders.install_fabric(self.tmp, "1.20.1")
        finally:
            loaders.fabric_meta = orig
        self.assertEqual(vid, "fabric-loader-0.16.9-1.20.1")
        path = os.path.join(self.tmp, "versions", vid, f"{vid}.json")
        self.assertTrue(os.path.isfile(path))
        data = json.load(open(path, encoding="utf-8"))
        self.assertEqual(data["inheritsFrom"], "1.20.1")
        self.assertIn("KnotClient", data["mainClass"])


class TestForge(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_version_id(self):
        self.assertEqual(loaders.forge_version_id("1.20.1", "47.4.28"),
                         "1.20.1-forge-47.4.28")

    def test_ensure_profiles_creates_file(self):
        loaders.ensure_profiles(self.tmp)
        path = os.path.join(self.tmp, "launcher_profiles.json")
        self.assertTrue(os.path.isfile(path))
        self.assertEqual(json.load(open(path, encoding="utf-8"))["profiles"], {})
        # повторный вызов не перезаписывает
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"profiles": {"x": 1}}, fh)
        loaders.ensure_profiles(self.tmp)
        self.assertIn("x", json.load(open(path, encoding="utf-8"))["profiles"])

    def test_skips_existing_install(self):
        vid = "1.20.1-forge-47.4.28"
        d = os.path.join(self.tmp, "versions", vid)
        os.makedirs(d)
        json.dump({"id": vid}, open(os.path.join(d, f"{vid}.json"), "w"))
        # без java и сети: должен вернуть id, не пытаясь ставить
        self.assertEqual(loaders.install_forge(self.tmp, "1.20.1", "java", "47.4.28"), vid)


class TestGameLayout(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_prepare_game_dir_creates_subfolders(self):
        path = loaders.prepare_game_dir(os.path.join(self.tmp, "game", "1.20.1-fabric"))
        for name in ("mods", "logs", "resourcepacks", "shaderpacks", "saves", "config"):
            self.assertTrue(os.path.isdir(os.path.join(path, name)), name)
        self.assertTrue(os.path.isfile(os.path.join(path, "options.txt")))

    def test_each_loader_has_own_dir(self):
        inst = Installer(self.tmp)
        vanilla = inst.game_dir("1.20.1")
        fabric = inst.game_dir("1.20.1-fabric")
        forge = inst.game_dir("1.20.1-forge")
        self.assertNotEqual(vanilla, fabric)
        self.assertNotEqual(fabric, forge)
        for path in (vanilla, fabric, forge):
            self.assertTrue(os.path.isdir(os.path.join(path, "mods")))


class TestMergeLocal(unittest.TestCase):
    def test_local_parent_gives_classpath(self):
        parent = {"id": "1.20.1", "mainClass": "Vanilla", "libraries": [{"name": "a:b:1"}],
                  "arguments": {"game": ["--username", "${auth_player_name}"], "jvm": ["-cp", "${classpath}"]}}
        child = {"id": "1.20.1-forge-47.4.28", "inheritsFrom": "1.20.1",
                 "mainClass": "Bootstrap", "libraries": [{"name": "c:d:2"}]}
        out = inherits_merge(parent, child)
        self.assertEqual(out["mainClass"], "Bootstrap")
        self.assertEqual(len(out["libraries"]), 2)
        self.assertIn("${classpath}", out["arguments"]["jvm"])


if __name__ == "__main__":
    unittest.main()
