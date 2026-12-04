"""Тесты настроек: смена корневой папки должна сразу применяться."""
import os
import shutil
import tempfile
import unittest

from m3mc.config import Settings


class TestSettings(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_root_set_updates_attribute(self):
        s = Settings(self.tmp)
        new_root = os.path.join(self.tmp, "other")
        s.set("root", new_root, save=False)
        self.assertEqual(s.root, new_root)
        self.assertEqual(s.data["root"], new_root)

    def test_defaults_and_set(self):
        s = Settings(self.tmp)
        self.assertEqual(s.workers, 16)
        s.set("workers", 8, save=False)
        self.assertEqual(s.workers, 8)

    def test_unknown_key_rejected(self):
        s = Settings(self.tmp)
        with self.assertRaises(KeyError):
            s.set("nope", 1, save=False)

    def test_persists_to_disk(self):
        s = Settings(self.tmp)
        s.set("player", "Alex")
        again = Settings(self.tmp)
        self.assertEqual(again.player, "Alex")


if __name__ == "__main__":
    unittest.main()
