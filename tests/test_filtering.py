"""Тесты фильтра снапшотов в выборе версии."""
import unittest

from m3mc.ui.filtering import filter_versions


ITEMS = [
    {"label": "1.21.8", "value": "1.21.8", "type": "release"},
    {"label": "1.20.1", "value": "1.20.1", "type": "release"},
    {"label": "25w46a", "value": "25w46a", "type": "snapshot"},
    {"label": "26.4-pre-2", "value": "26.4-pre-2", "type": "snapshot"},
]


class TestFilter(unittest.TestCase):
    def test_snapshots_hidden_by_default(self):
        out = filter_versions(ITEMS, show_snapshots=False)
        self.assertEqual([i["value"] for i in out], ["1.21.8", "1.20.1"])

    def test_snapshots_shown_when_enabled(self):
        out = filter_versions(ITEMS, show_snapshots=True)
        self.assertEqual(len(out), 4)

    def test_keeps_order(self):
        out = filter_versions(ITEMS, show_snapshots=True)
        self.assertEqual([i["value"] for i in out], [i["value"] for i in ITEMS])

    def test_only_old_beta_alpha_are_not_snapshots(self):
        items = [
            {"label": "b1.7.3", "value": "b1.7.3", "type": "old_beta"},
            {"label": "a1.2.6", "value": "a1.2.6", "type": "old_alpha"},
        ]
        out = filter_versions(items, show_snapshots=False)
        self.assertEqual(len(out), 2)

    def test_empty_input(self):
        self.assertEqual(filter_versions([], show_snapshots=False), [])

    def test_missing_type_treated_as_release(self):
        out = filter_versions([{"label": "x", "value": "x"}], show_snapshots=False)
        self.assertEqual(len(out), 1)


if __name__ == "__main__":
    unittest.main()
