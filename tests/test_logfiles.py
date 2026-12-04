"""Тесты чтения файлов логов и краш-репортов."""
import os
import shutil
import tempfile
import time
import unittest

from m3mc.core import logfiles


class TestLogFiles(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.tmp, "logs"))
        os.makedirs(os.path.join(self.tmp, "crash-reports"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def touch(self, rel: str, data: str, delay: float = 0.0) -> str:
        path = os.path.join(self.tmp, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(data)
        if delay:
            time.sleep(delay)
        return path

    def test_empty_dirs(self):
        self.assertEqual(logfiles.list_logs(self.tmp), [])
        self.assertEqual(logfiles.list_crashes(self.tmp), [])

    def test_missing_dirs(self):
        empty = os.path.join(self.tmp, "nope")
        self.assertEqual(logfiles.list_logs(empty), [])
        self.assertEqual(logfiles.list_crashes(empty), [])

    def test_lists_newest_first(self):
        self.touch("logs/latest.log", "a")
        time.sleep(0.01)
        self.touch("logs/2024-01-01-1.log", "b")
        names = [name for name, _ in logfiles.list_logs(self.tmp)]
        self.assertEqual(names, ["2024-01-01-1.log", "latest.log"])

    def test_ignores_other_files(self):
        self.touch("logs/debug.json", "{}")
        self.touch("logs/latest.log", "x")
        self.assertEqual([n for n, _ in logfiles.list_logs(self.tmp)], ["latest.log"])

    def test_crashes(self):
        self.touch("crash-reports/crash-1.txt", "boom")
        self.assertEqual([n for n, _ in logfiles.list_crashes(self.tmp)],
                         ["crash-1.txt"])

    def test_read_text_missing(self):
        self.assertEqual(logfiles.read_text(os.path.join(self.tmp, "none.log")), "")

    def test_read_text_roundtrip(self):
        path = self.touch("logs/latest.log", "line1\nline2\n")
        self.assertEqual(logfiles.read_text(path), "line1\nline2\n")

    def test_read_text_truncates_head(self):
        path = self.touch("logs/big.log", "A" * 100 + "TAIL")
        text = logfiles.read_text(path, limit=10)
        self.assertTrue(text.endswith("TAIL"))
        self.assertIn("обрезано", text)


if __name__ == "__main__":
    unittest.main()
