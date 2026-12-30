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
        """volumes: (tome_id, release_date, release_date_raw, isbn13[, release_date_type]); claims: (entity_id, field,
        value, source, via); overrides: (entity_id, field, value)."""
        p = sqlite3.connect(self.pipe)
        p.executescript("""CREATE TABLE claim (entity TEXT, entity_id TEXT, field TEXT, value TEXT, source TEXT,
                                              via TEXT NOT NULL DEFAULT '');
                           CREATE TABLE override (entity TEXT, entity_id TEXT, field TEXT, value TEXT);""")
        p.executemany("INSERT INTO claim VALUES ('volume',?,?,?,?,?)", claims)
        p.executemany("INSERT INTO override VALUES ('volume',?,?,?)", overrides)
        p.commit()
        p.close()
        a = sqlite3.connect(self.art)
        a.execute("CREATE TABLE volumes (tome_id TEXT, release_date TEXT, release_date_raw TEXT, isbn13 TEXT, "
                  "release_date_type TEXT)")
        a.executemany("INSERT INTO volumes VALUES (?,?,?,?,?)", [tuple(v) + (None,) * (5 - len(v)) for v in volumes])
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

    def test_an_unknown_wikipedia_language_is_an_error(self):
        # review 2026-12-06: a publisher claim reached through a Wikipedia not in WIKI_VIAS would be labelled
        # "publisher", overstating it; the build stops instead, naming the language
        with self.assertRaisesRegex(ValueError, "'ko'"):
            V.source_label("publisher", "ko")
        self.assertEqual(V.source_label("bnf", "ko"), "bnf")

    def test_strongest_carrying_source_wins(self):
        s = self.make([("v_1", "2024-03-05", "2024-03-05", None)],
                      [("v_1", "release_date", "2024-03-05", "wikipedia", "en"),
                       ("v_1", "release_date", "2024-03-05", "dnb", "")])
        self.assertEqual(s["v_1"]["release_date"], "dnb")

    def test_a_release_list_names_a_value_only_where_no_other_source_read_carries_it(self):
        s = self.make([("v_1", "2026-04-21", "2026-04-21", ISBN), ("v_2", "2026-04-21", "2026-04-21", ISBN)],
                      [("v_1", "release_date", "2026-04-21", "lnrelease", ""), ("v_1", "isbn13", ISBN, "lnrelease", ""),
                       ("v_2", "release_date", "2026-04-21", "lnrelease", ""),
                       ("v_2", "release_date", "2026-04-21", "wikipedia", "en"),
                       ("v_2", "isbn13", ISBN, "lnrelease", ""), ("v_2", "isbn13", ISBN, "openlibrary", "")])
        self.assertEqual(s["v_1"], {"release_date": "lnrelease", "isbn13": "lnrelease"})
        self.assertEqual(s["v_2"], {"release_date": "wikipedia", "isbn13": "openlibrary"})
        self.assertEqual(V.DISPLAY_ORDER[-4:], ("lnrelease", "mangarelease", "prh", "madb"))   # named last: no earlier label moves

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

    def test_a_planned_month_names_the_source_that_announced_it(self):
        # review 2026-12-06: 196 DNB / LoC planned months were "derived" -- they live in projected_date claims
        s = self.make([("v_1", None, "2026-10", None, "projected"), ("v_2", None, "2026-10", None, "published")],
                      [("v_1", "projected_date", "2026-10", "dnb", ""), ("v_2", "projected_date", "2026-10", "loc", "")])
        self.assertEqual(s["v_1"]["release_date"], "dnb")
        self.assertEqual(s["v_2"]["release_date"], "derived")      # a plan never names a published date

    def test_no_claim_is_derived_and_no_value_is_none(self):
        s = self.make([("v_1", None, "2025-06", None)])
        self.assertEqual(s["v_1"], {"release_date": "derived", "isbn13": None})



class Contract(unittest.TestCase):
    """export/test_artifact.value_source_misses: the artifact's two label columns (stage 8c)."""

    def art(self, rows, columns=True):
        db = sqlite3.connect(":memory:")
        db.execute("CREATE TABLE volumes (tome_id TEXT, release_date TEXT, release_date_raw TEXT, isbn13 TEXT%s)"
                   % (", release_date_source TEXT, isbn13_source TEXT" if columns else ""))
        db.executemany("INSERT INTO volumes VALUES (%s)" % ",".join("?" * (6 if columns else 4)), rows)
        return db

    def test_clean_artifact_has_no_misses(self):
        import test_artifact as TA
        db = self.art([("v_1", "2021-04-09", "2021-04-09", ISBN, "dnb", "openlibrary"),
                       ("v_2", None, "2021-08", None, "derived", None), ("v_3", None, None, None, None, None),
                       ("v_4", "2026-04-21", "2026-04-21", ISBN, "lnrelease", "lnrelease")])
        self.assertEqual(TA.value_source_misses(db), [])

    def test_each_miss_is_named(self):
        import test_artifact as TA
        db = self.art([("v_1", "2021-04-09", "2021-04-09", ISBN, None, "openlibrary"),   # dated, no date source
                       ("v_2", None, "2021-08", None, "blog", None),                     # a label nobody named
                       ("v_3", None, None, None, "dnb", None),                           # a source for no date
                       ("v_4", None, None, ISBN, None, None),                            # an ISBN with no source
                       ("v_5", None, None, None, None, "loc")])                          # a source for no ISBN
        self.assertEqual(sorted(TA.value_source_misses(db)),
                         [("v_1", "release_date_source"), ("v_2", "release_date_source"),
                          ("v_3", "release_date_source"), ("v_4", "isbn13_source"), ("v_5", "isbn13_source")])

    def test_missing_columns_fail(self):
        import test_artifact as TA
        self.assertEqual(TA.value_source_misses(self.art([("v_1", None, None, None)], columns=False)),
                         [(None, "release_date_source"), (None, "isbn13_source")])

if __name__ == "__main__":
    unittest.main()
