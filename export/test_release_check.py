"""Tests for export/release_check.py (the shadow release check). Run: python3 export/test_release_check.py

Invented series names only. No network."""
import json
import os
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import release_check as R  # noqa: E402


def make_db(path, series, volumes, redirects=(), meta=()):
    """series: (gcd_series_id, tome_id, tome_work_id, name, language);
    volumes: (tome_id, gcd_series_id, volume_number, release_date, isbn13, title);
    redirects: (old_tome_id, new_tome_id, entity, reason); meta: (key, value)."""
    db = sqlite3.connect(path)
    db.executescript("""
        CREATE TABLE series (gcd_series_id INTEGER, tome_id TEXT, tome_work_id TEXT, name TEXT, language TEXT);
        CREATE TABLE volumes (tome_id TEXT, gcd_series_id INTEGER, volume_number TEXT, release_date TEXT,
                              isbn13 TEXT, title TEXT);
        CREATE TABLE id_redirect (old_tome_id TEXT, new_tome_id TEXT, entity TEXT, reason TEXT);
        CREATE TABLE meta (key TEXT, value TEXT);
    """)
    db.executemany("INSERT INTO series VALUES (?,?,?,?,?)", series)
    db.executemany("INSERT INTO volumes VALUES (?,?,?,?,?,?)", volumes)
    db.executemany("INSERT INTO id_redirect VALUES (?,?,?,?)", redirects)
    db.executemany("INSERT INTO meta VALUES (?,?)", meta)
    db.commit()
    db.close()


LINE_A = (1, "rl_a", "w_a", "Lantern Harbor", "en")
LINE_B = (2, "rl_b", "w_b", "Copper Wren", "en")
ISBN_X = "9780000000002"
ISBN_Y = "9780000000019"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.live = os.path.join(self.tmp.name, "live.sqlite")
        self.new = os.path.join(self.tmp.name, "new.sqlite")

    def tearDown(self):
        self.tmp.cleanup()

    def diff(self, live_args, new_args):
        make_db(self.live, *live_args)
        make_db(self.new, *new_args)
        return R.diff_artifacts(self.new, self.live)


def vol(vid, line=1, date="2026-05-12", isbn=ISBN_X, title="Volume 1", num="1"):
    return (vid, line, num, date, isbn, title)


class DiffTests(Base):
    def test_added_volume_and_market(self):
        d = self.diff(([LINE_A], [vol("v_1")]), ([LINE_A], [vol("v_1"), vol("v_new", isbn=ISBN_Y, num="2")]))
        self.assertEqual(d["added"]["volumes"], [{"id": "v_new", "line": "rl_a", "market": "en"}])
        self.assertEqual(d["added_by_market"], {"en": 1})

    def test_fill_is_not_overwrite(self):
        d = self.diff(([LINE_A], [vol("v_1", date=None, isbn="")]), ([LINE_A], [vol("v_1")]))
        self.assertEqual(len(d["filled"]), 2)
        self.assertEqual(d["overwritten"], [])

    def test_date_refinement_is_fill(self):
        d = self.diff(([LINE_A], [vol("v_1", date="2026")]), ([LINE_A], [vol("v_1", date="2026-05-12")]))
        self.assertEqual([f["field"] for f in d["filled"]], ["release_date"])
        self.assertEqual(d["overwritten"], [])

    def test_year_and_date_overwrite(self):
        live = ([LINE_A], [vol("v_1"), vol("v_2", num="2"), vol("v_3", num="3")])
        new = ([LINE_A], [vol("v_1", date="2027-05-12"), vol("v_2", num="2", date="2026-06-01"),
                          vol("v_3", num="3", date=None)])
        d = self.diff(live, new)
        kinds = {o["volume"]: o["kind"] for o in d["overwritten"]}
        self.assertEqual(kinds, {"v_1": "year", "v_2": "date", "v_3": "date_removed"})

    def test_isbn_replaced_and_removed(self):
        live = ([LINE_A], [vol("v_1"), vol("v_2", num="2", isbn=ISBN_Y)])
        new = ([LINE_A], [vol("v_1", isbn=ISBN_Y), vol("v_2", num="2", isbn=None)])
        d = self.diff(live, new)
        kinds = {o["volume"]: o["kind"] for o in d["overwritten"]}
        self.assertEqual(kinds, {"v_1": "isbn", "v_2": "isbn_removed"})

    def test_volume_moved_line(self):
        d = self.diff(([LINE_A, LINE_B], [vol("v_1", line=1)]), ([LINE_A, LINE_B], [vol("v_1", line=2)]))
        self.assertEqual([(o["volume"], o["kind"], o["old"], o["new"]) for o in d["overwritten"]],
                         [("v_1", "line", "rl_a", "rl_b")])

    def test_null_and_empty_equal(self):
        d = self.diff(([LINE_A], [vol("v_1", date=None, isbn=None, title=None)]),
                      ([LINE_A], [vol("v_1", date="", isbn=" ", title="")]))
        for key in ("filled", "overwritten", "titles_changed"):
            self.assertEqual(d[key], [], key)

    def test_renamed_line(self):
        renamed = (1, "rl_a", "w_a", "Lantern Harbour", "en")
        d = self.diff(([LINE_A], []), ([renamed], []))
        self.assertEqual(d["renamed"], [{"line": "rl_a", "old": "Lantern Harbor", "new": "Lantern Harbour"}])

    def test_rekey_keeps_isbn(self):
        d = self.diff(([LINE_A], [vol("v_old")]),
                      ([LINE_A], [vol("v_new")], [("v_old", "v_new", "volume", "duplicate_merge")]))
        self.assertEqual(d["rekeyed"], [{"old": "v_old", "new": "v_new", "isbn": ISBN_X}])
        self.assertEqual(d["retired"], [])
        self.assertEqual(d["added"]["volumes"], [])

    def test_redirect_to_other_isbn_is_retired(self):
        d = self.diff(([LINE_A], [vol("v_old")]),
                      ([LINE_A], [vol("v_new", isbn=ISBN_Y)], [("v_old", "v_new", "volume", "duplicate_merge")]))
        self.assertEqual(d["rekeyed"], [])
        self.assertEqual(d["retired"], [{"id": "v_old", "entity": "volume"}])

    def test_line_merge(self):
        d = self.diff(([LINE_A, LINE_B], []),
                      ([LINE_A], [], [("rl_b", "rl_a", "line", "duplicate_merge")]))
        self.assertIn({"old": "rl_b", "new": "rl_a", "entity": "line"}, d["merged"])
        self.assertNotIn({"id": "rl_b", "entity": "line"}, d["retired"])

    def test_excluded_work_is_retired(self):
        d = self.diff(([LINE_A, LINE_B], [vol("v_1", line=1), vol("v_2", line=2, isbn=ISBN_Y)]),
                      ([LINE_A], [vol("v_1", line=1)]))
        self.assertEqual(sorted((r["entity"], r["id"]) for r in d["retired"]),
                         [("line", "rl_b"), ("volume", "v_2"), ("work", "w_b")])

    def test_new_library_work(self):
        ids = json.dumps({"works": ["w_c"], "lines": {}, "created": []})
        d = self.diff(([LINE_A], []), ([LINE_A], [], (), [("krcn_ids", ids)]))
        self.assertEqual(d["new_library_works"], ["w_c"])

    def test_degraded_flag(self):
        d = self.diff(([LINE_A], []), ([LINE_A], [], (), [("dnb_degraded", "x"), ("loc_degraded", "")]))
        self.assertEqual(d["degraded"], {"dnb_degraded": "x"})

    def test_title_change_listed(self):
        d = self.diff(([LINE_A], [vol("v_1")]), ([LINE_A], [vol("v_1", title="Volume One")]))
        self.assertEqual(d["titles_changed"], [{"volume": "v_1", "old": "Volume 1", "new": "Volume One"}])
        self.assertEqual(d["overwritten"], [])


if __name__ == "__main__":
    unittest.main()
