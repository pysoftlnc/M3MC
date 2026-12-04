"""Инстансы (сборки): создание, список, удаление, сохранение на диск."""
import json
import os
import shutil
import tempfile
import unittest

from m3mc.core import instances


class TestInstances(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_empty(self):
        self.assertEqual(instances.load(self.tmp), [])

    def test_create_and_persist(self):
        inst = instances.create(self.tmp, name="My Pack", icon="*", mc="1.20.1",
                                loader="fabric", loader_version="0.15.0")
        self.assertTrue(inst["id"])
        self.assertEqual(inst["name"], "My Pack")
        again = instances.load(self.tmp)
        self.assertEqual(len(again), 1)
        self.assertEqual(again[0]["loader"], "fabric")
        self.assertEqual(again[0]["loader_version"], "0.15.0")

    def test_create_requires_name(self):
        with self.assertRaises(ValueError):
            instances.create(self.tmp, name="  ", icon="*", mc="1.20.1",
                             loader="vanilla")

    def test_vanilla_has_no_loader_version(self):
        inst = instances.create(self.tmp, name="V", icon="*", mc="1.20.1",
                                loader="vanilla", loader_version="bogus")
        self.assertEqual(inst["loader_version"], "")

    def test_delete(self):
        inst = instances.create(self.tmp, name="A", icon="*", mc="1.20.1", loader="vanilla")
        instances.delete(self.tmp, inst["id"])
        self.assertEqual(instances.load(self.tmp), [])

    def test_unique_ids(self):
        a = instances.create(self.tmp, name="A", icon="*", mc="1.20.1", loader="vanilla")
        b = instances.create(self.tmp, name="B", icon="*", mc="1.20.1", loader="vanilla")
        self.assertNotEqual(a["id"], b["id"])

    def test_update_existing(self):
        inst = instances.create(self.tmp, name="A", icon="*", mc="1.20.1", loader="vanilla")
        instances.update(self.tmp, inst["id"], name="Renamed")
        self.assertEqual(instances.get(self.tmp, inst["id"])["name"], "Renamed")

    def test_game_dir_name(self):
        inst = instances.create(self.tmp, name="A", icon="*", mc="1.20.1", loader="fabric")
        self.assertEqual(instances.game_dir_name(inst), "1.20.1-fabric")
        v = instances.create(self.tmp, name="B", icon="*", mc="1.19.4", loader="vanilla")
        self.assertEqual(instances.game_dir_name(v), "1.19.4")


if __name__ == "__main__":
    unittest.main()
