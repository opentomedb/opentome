"""Tests for export/value_sources.py. Run: python3 export/test_value_sources.py (no network; invented data)."""
import os
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import value_sources as V  # noqa: E402

ISBN = "9780000000002"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.pipe = os.path.join(self.tmp.name, "pipe.db")
        self.art = os.path.join(self.tmp.name, "art.sqlite")

    def tearDown(self):
        self.tmp.cleanup()

    def make(self, volumes, claims=(), overrides=()):
        """volumes: (tome_id, release_date, release_date_raw, isbn13); claims: (entity_id, field, value, source,
        via); overrides: (entity_id, field, value)."""
        p = sqlite3.connect(self.pipe)
        p.executescript("""CREATE TABLE claim (entity TEXT, entity_id TEXT, field TEXT, value TEXT, source TEXT,
                                              via TEXT NOT NULL DEFAULT '');
                           CREATE TABLE override (entity TEXT, entity_id TEXT, field TEXT, value TEXT);""")
        p.executemany("INSERT INTO claim VALUES ('volume',?,?,?,?,?)", claims)
        p.executemany("INSERT INTO override VALUES ('volume',?,?,?)", overrides)
        p.commit()
        p.close()
        a = sqlite3.connect(self.art)
        a.execute("CREATE TABLE volumes (tome_id TEXT, release_date TEXT, release_date_raw TEXT, isbn13 TEXT)")
        a.executemany("INSERT INTO volumes VALUES (?,?,?,?)", volumes)
        a.commit()
        a.close()
        return V.volume_sources(self.pipe, self.art)


class SourceTests(Base):
    def test_label_publisher_via_wikipedia(self):
        self.assertEqual(V.source_label("publisher", "en"), "wikipedia")
        self.assertEqual(V.source_label("publisher", ""), "publisher")
        self.assertEqual(V.source_label("publisher", None), "publisher")
        self.assertEqual(V.source_label("override", None), "correction")
        self.assertEqual(V.source_label("dnb", ""), "dnb")

    def test_strongest_carrying_source_wins(self):
        s = self.make([("v_1", "2024-03-05", "2024-03-05", None)],
                      [("v_1", "release_date", "2024-03-05", "wikipedia", "en"),
                       ("v_1", "release_date", "2024-03-05", "dnb", "")])
        self.assertEqual(s["v_1"]["release_date"], "dnb")

    def test_non_carrying_source_ignored(self):
        s = self.make([("v_1", "2024-03-05", "2024-03-05", None)],
                      [("v_1", "release_date", "2024-03-09", "dnb", ""),
                       ("v_1", "release_date", "2024-03-05", "wikipedia", "fr")])
        self.assertEqual(s["v_1"]["release_date"], "wikipedia")

    def test_jan_first_coarsened(self):
        s = self.make([("v_1", None, "2024", None)], [("v_1", "release_date", "2024-01-01", "openbd", "")])
        self.assertEqual(s["v_1"]["release_date"], "openbd")

    def test_override_is_correction(self):
        s = self.make([("v_1", None, None, ISBN)], [("v_1", "isbn13", ISBN, "wikipedia", "en")],
                      [("v_1", "isbn13", ISBN)])
        self.assertEqual(s["v_1"]["isbn13"], "correction")

    def test_isbn_digits_compare(self):
        s = self.make([("v_1", None, None, ISBN)], [("v_1", "isbn13", "978-0-00-000000-2", "loc", "")])
        self.assertEqual(s["v_1"]["isbn13"], "loc")

    def test_no_claim_is_derived_and_no_value_is_none(self):
        s = self.make([("v_1", None, "2025-06", None)])
        self.assertEqual(s["v_1"], {"release_date": "derived", "isbn13": None})


if __name__ == "__main__":
    unittest.main()
