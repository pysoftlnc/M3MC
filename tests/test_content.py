"""Тесты менеджера контента: список, вкл/выкл, удаление, обновления."""
import os
import shutil
import tempfile
import unittest

from m3mc.core import content, modrinth


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.game = os.path.join(self.tmp, "game", "1.20.1-fabric")
        os.makedirs(os.path.join(self.game, "mods"), exist_ok=True)
        os.makedirs(os.path.join(self.game, "resourcepacks"), exist_ok=True)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def touch(self, kind: str, name: str) -> str:
        folder = content.kind_dir(self.game, kind)
        path = os.path.join(folder, name)
        with open(path, "wb") as fh:
            fh.write(b"x")
        return path


class TestInstalled(Base):
    def test_empty(self):
        self.assertEqual(content.list_installed(self.game, "mod"), [])

    def test_lists_mods_and_packs(self):
        self.touch("mod", "sodium.jar")
        self.touch("resourcepack", "pack.zip")
        self.touch("mod", "readme.txt")
        mods = content.list_installed(self.game, "mod")
        packs = content.list_installed(self.game, "resourcepack")
        self.assertEqual([m["filename"] for m in mods], ["sodium.jar"])
        self.assertEqual([p["filename"] for p in packs], ["pack.zip"])

    def test_toggle_disables_and_enables(self):
        self.touch("mod", "sodium.jar")
        content.toggle(self.game, "mod", "sodium.jar", enabled=False)
        items = content.list_installed(self.game, "mod")
        self.assertEqual(items[0]["filename"], "sodium.jar")
        self.assertFalse(items[0]["enabled"])
        self.assertTrue(os.path.isfile(os.path.join(self.game, "mods", "sodium.jar.disabled")))

        content.toggle(self.game, "mod", "sodium.jar", enabled=True)
        items = content.list_installed(self.game, "mod")
        self.assertTrue(items[0]["enabled"])
        self.assertTrue(os.path.isfile(os.path.join(self.game, "mods", "sodium.jar")))

    def test_toggle_is_idempotent(self):
        self.touch("mod", "a.jar")
        content.toggle(self.game, "mod", "a.jar", enabled=True)
        self.assertTrue(os.path.isfile(os.path.join(self.game, "mods", "a.jar")))

    def test_delete_removes_both_states(self):
        self.touch("mod", "a.jar")
        content.toggle(self.game, "mod", "a.jar", enabled=False)
        content.delete(self.game, "mod", "a.jar")
        self.assertEqual(content.list_installed(self.game, "mod"), [])
        self.assertEqual(os.listdir(os.path.join(self.game, "mods")), [])

    def test_remember_stores_project(self):
        self.touch("mod", "sodium.jar")
        content.remember(self.game, "sodium.jar", project_id="AANobbMI",
                         title="Sodium", game_version="1.20.1", loader="fabric", kind="mod")
        items = content.list_installed(self.game, "mod")
        self.assertEqual(items[0]["project_id"], "AANobbMI")
        self.assertEqual(items[0]["title"], "Sodium")


class TestOutdated(Base):
    def test_detects_newer_version(self):
        self.touch("mod", "sodium-1.0.jar")
        content.remember(self.game, "sodium-1.0.jar", project_id="p1", title="Sodium",
                         game_version="1.20.1", loader="fabric", kind="mod")
        orig = modrinth.latest_version
        modrinth.latest_version = lambda *a, **k: {
            "files": [{"filename": "sodium-2.0.jar", "url": "u"}]}
        try:
            found = content.outdated(self.game, "mod", "1.20.1", "fabric")
        finally:
            modrinth.latest_version = orig
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["new_filename"], "sodium-2.0.jar")

    def test_no_update_when_same_file(self):
        self.touch("mod", "sodium-2.0.jar")
        content.remember(self.game, "sodium-2.0.jar", project_id="p1", title="Sodium",
                         game_version="1.20.1", loader="fabric", kind="mod")
        orig = modrinth.latest_version
        modrinth.latest_version = lambda *a, **k: {
            "files": [{"filename": "sodium-2.0.jar", "url": "u"}]}
        try:
            self.assertEqual(content.outdated(self.game, "mod", "1.20.1", "fabric"), [])
        finally:
            modrinth.latest_version = orig

    def test_unknown_project_skipped(self):
        self.touch("mod", "random.jar")
        self.assertEqual(content.outdated(self.game, "mod", "1.20.1", "fabric"), [])


class TestDependencies(unittest.TestCase):
    def test_dependency_ids_only_required(self):
        version = {"dependencies": [
            {"project_id": "a", "dependency_type": "required"},
            {"project_id": "b", "dependency_type": "optional"},
            {"project_id": "a", "dependency_type": "required"},
            {"version_id": "x", "dependency_type": "required"},
        ]}
        self.assertEqual(modrinth.dependency_ids(version), ["a"])

    def test_no_dependencies(self):
        self.assertEqual(modrinth.dependency_ids({"dependencies": []}), [])


if __name__ == "__main__":
    unittest.main()
