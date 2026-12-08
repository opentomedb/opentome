"""Tests for export/change_list.py (what changed between two catalogue files, every column of every table).
Run: python3 export/test_change_list.py

Invented series names only. No network."""
import contextlib
import hashlib
import io
import os
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import change_list as C  # noqa: E402

SCHEMA = """
    CREATE TABLE series (gcd_series_id INTEGER PRIMARY KEY, tome_id TEXT, name TEXT, language TEXT, status TEXT);
    CREATE TABLE volumes (id INTEGER PRIMARY KEY, gcd_series_id INTEGER, volume_number TEXT, isbn13 TEXT,
                          tome_id TEXT, release_date_type TEXT);
    CREATE TABLE volumes_special (gcd_series_id INTEGER, volume_label TEXT, title TEXT, isbn13 TEXT);
    CREATE TABLE series_alias (gcd_series_id INTEGER, alias TEXT, language TEXT, kind TEXT);
    CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
"""
SERIES = [(1, "rl_a", "Lantern Harbor", "en", "ongoing"), (2, "rl_b", "Copper Wren", "ja", "completed")]
VOLUMES = [(1, 1, "1", "9780000000002", "v_a_1", "published"),
           (2, 1, "2", "9780000000019", "v_a_2", "published"),
           (3, 2, "1", "9784000000017", "v_b_1", "published"),
           (4, 2, "2", "9784000000024", "v_b_2", "unknown")]
SPECIAL = [(1, "6.5", "Side Story", "9780000000026"), (1, "7.5", "Side Story 2", None), (2, "0", "Prologue", None)]
ALIAS = [(1, "Kantera Minato", "ja", "romaji"), (1, "Kantera Minato", "ja", "title"), (2, "Der Zaunkönig", "de", "title")]
META = [("version", "one"), ("schema", "3")]


def make(path, schema=SCHEMA, **rows):
    """One catalogue file. rows: table name -> rows; a table left out gets the module's default rows."""
    defaults = {"series": SERIES, "volumes": VOLUMES, "volumes_special": SPECIAL, "series_alias": ALIAS, "meta": META}
    defaults.update(rows)
    if os.path.exists(path):
        os.remove(path)
    db = sqlite3.connect(path)
    db.executescript(schema)
    for table, data in defaults.items():
        for row in data:
            db.execute("INSERT INTO %s VALUES (%s)" % (table, ",".join("?" * len(row))), row)
    db.commit()
    db.close()


def edit(rows, index, **cells):
    """rows with the row at `index` changed: position -> value, given as c0=..., c3=..."""
    out = [list(r) for r in rows]
    for name, value in cells.items():
        out[index][int(name[1:])] = value
    return [tuple(r) for r in out]


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = os.path.join(self.tmp.name, "old.sqlite")
        self.new = os.path.join(self.tmp.name, "new.sqlite")

    def tearDown(self):
        self.tmp.cleanup()

    def compare(self, old=None, new=None):
        make(self.old, **(old or {}))
        make(self.new, **(new or {}))
        return C.compare(self.new, self.old)

    def table(self, result, name):
        return next(t for t in result["tables"] if t["name"] == name)

    def cells(self, result, name):
        return [(c["key"], c["column"], c["old"], c["new"]) for c in self.table(result, name)["changed"]]


class EveryColumn(Base):
    def test_identical_files_report_nothing(self):
        result = self.compare()
        for t in result["tables"]:
            self.assertEqual((t["added"], t["removed"], t["changed"]), ([], [], []), t["name"])
        self.assertEqual(sorted(t["name"] for t in result["tables"]),
                         ["meta", "series", "series_alias", "sqlite_master", "volumes", "volumes_special"])
        self.assertIn("same rows in every table", C.render_md(result))
        self.assertEqual(C.differences(result), 0)
        self.assertEqual(C.render_tsv(result), "table\tkey\tlabel\tcolumn\told\tnew\n")

    def test_a_change_in_any_column_is_reported(self):
        # release_date_type is the column a hand-written list of eight left out on 2026-12-08
        result = self.compare(new={"volumes": edit(VOLUMES, 0, c5="unknown")})
        self.assertEqual(self.cells(result, "volumes"), [(("v_a_1",), "release_date_type", "published", "unknown")])

    def test_a_column_the_tool_has_never_heard_of_is_compared(self):
        schema = SCHEMA.replace("release_date_type TEXT)", "release_date_type TEXT, zz_future TEXT)")
        rows = [r + ("x",) for r in VOLUMES]
        make(self.old, schema, volumes=rows)
        make(self.new, schema, volumes=edit(rows, 2, c6="y"))
        self.assertEqual(self.cells(C.compare(self.new, self.old), "volumes"), [(("v_b_1",), "zz_future", "x", "y")])

    def test_a_table_the_tool_has_never_heard_of_is_compared(self):
        schema = SCHEMA + "CREATE TABLE zz_future (k TEXT PRIMARY KEY, v TEXT);"
        make(self.old, schema, zz_future=[("a", "1"), ("b", "2")])
        make(self.new, schema, zz_future=[("a", "1"), ("b", "3")])
        self.assertEqual(self.cells(C.compare(self.new, self.old), "zz_future"), [(("b",), "v", "2", "3")])

    def test_every_table_lists_the_columns_it_compared(self):
        result = self.compare(new={"volumes": edit(VOLUMES, 0, c5="unknown")})
        t = self.table(result, "volumes")
        self.assertEqual(t["columns"], ["id", "gcd_series_id", "volume_number", "isbn13", "tome_id", "release_date_type"])
        self.assertEqual(t["unchanged_columns"], ["id", "gcd_series_id", "volume_number", "isbn13", "tome_id"])

    def test_null_and_the_empty_string_are_different_values(self):
        result = self.compare(new={"volumes_special": edit(SPECIAL, 2, c3="")})
        self.assertEqual(self.cells(result, "volumes_special"), [((2, "0"), "isbn13", None, "")])

    def test_a_number_and_its_text_are_different_values(self):
        schema = SCHEMA + "CREATE TABLE loose (k TEXT PRIMARY KEY, v);"
        make(self.old, schema, loose=[("a", 1)])
        make(self.new, schema, loose=[("a", "1")])
        self.assertEqual(self.cells(C.compare(self.new, self.old), "loose"), [(("a",), "v", 1, "1")])


class Rows(Base):
    def test_rows_added_and_removed(self):
        result = self.compare(new={"volumes": VOLUMES[:3] + [(4, 2, "3", None, "v_b_3", "unknown")]})
        t = self.table(result, "volumes")
        self.assertEqual([(r["key"], r["row"]["volume_number"]) for r in t["added"]], [(("v_b_3",), "3")])
        self.assertEqual([(r["key"], r["row"]["isbn13"]) for r in t["removed"]], [(("v_b_2",), "9784000000024")])
        self.assertEqual((t["rows_old"], t["rows_new"]), (4, 4))

    def test_the_public_id_matches_rows_not_the_row_number(self):
        # a row inserted in the middle renumbers `id` on every later row: counted, never listed row by row
        rows = [VOLUMES[0], (2, 1, "1.5", None, "v_a_1h", "unknown")] + [(r[0] + 1,) + r[1:] for r in VOLUMES[1:]]
        result = self.compare(new={"volumes": rows})
        t = self.table(result, "volumes")
        self.assertEqual(t["key"], ["tome_id"])
        self.assertEqual([r["key"] for r in t["added"]], [("v_a_1h",)])
        self.assertEqual((t["removed"], t["changed"]), ([], []))
        self.assertEqual(t["renumbered"], {"column": "id", "cells": 3, "same_order": True})
        self.assertNotIn("id", t["unchanged_columns"])
        md = C.render_md(result)
        self.assertIn("`id` is the table's own row number (1 to N in both files, and no other table has a column "
                      "of that name or refers to it): it differs on 3 rows", md)
        self.assertIn("in the same order in both files", md)
        # the list says so in one line of its own, next to the new row's
        body = [x.split("\t") for x in C.render_tsv(result).splitlines()[1:]]
        self.assertEqual(len(body), 2)
        self.assertIn(["volumes", "", "", "~row-number", "", '{"column": "id", "rows": 3, "same_order": true}'], body)

    def test_rows_only_renumbered_are_not_no_differences(self):
        result = self.compare(new={"volumes": [(5 - r[0],) + r[1:] for r in VOLUMES]})
        self.assertEqual(self.table(result, "volumes")["renumbered"], {"column": "id", "cells": 4, "same_order": False})
        md = C.render_md(result)
        self.assertNotIn("No differences: the two files", md)
        self.assertIn("1 difference in all", md)
        self.assertIn("not in the same order in both files", md)
        self.assertEqual(C.differences(result), 1)

    def test_a_whole_number_key_other_tables_name_is_never_a_row_number(self):
        # series.gcd_series_id is the public whole-number id: volumes, aliases and specials carry it. Two series
        # trading ids is the worst thing a release can do, and it is listed cell by cell
        result = self.compare(new={"series": [(2,) + SERIES[0][1:], (1,) + SERIES[1][1:]]})
        t = self.table(result, "series")
        self.assertEqual(t["key"], ["tome_id"])
        self.assertIsNone(t["renumbered"])
        self.assertEqual(self.cells(result, "series"),
                         [(("rl_a",), "gcd_series_id", 1, 2), (("rl_b",), "gcd_series_id", 2, 1)])
        self.assertEqual(len(C.render_tsv(result).splitlines()), 3)
        self.assertIn("2 differences in all", C.render_md(result))

    def test_a_key_another_table_declares_a_reference_to_is_never_a_row_number(self):
        for reference in ("REFERENCES shelf(n)", "REFERENCES shelf"):
            with self.subTest(reference=reference):
                schema = SCHEMA + """CREATE TABLE shelf (n INTEGER PRIMARY KEY, tome_id TEXT, v TEXT);
                                     CREATE TABLE book (k TEXT PRIMARY KEY, shelf_no INTEGER %s);""" % reference
                make(self.old, schema, shelf=[(1, "s_a", "x"), (2, "s_b", "y")], book=[("b", 1)])
                make(self.new, schema, shelf=[(2, "s_a", "x"), (1, "s_b", "y")], book=[("b", 1)])
                t = self.table(C.compare(self.new, self.old), "shelf")
                self.assertIsNone(t["renumbered"])
                self.assertEqual([(c["column"], c["old"], c["new"]) for c in t["changed"]], [("n", 1, 2), ("n", 2, 1)])

    def test_a_whole_number_key_with_holes_is_never_a_row_number(self):
        # 1 to N is a place in the table; anything else is a number somebody gave out
        rows = [(r[0] * 10,) + r[1:] for r in VOLUMES]
        result = self.compare(old={"volumes": rows}, new={"volumes": [(50,) + rows[0][1:]] + rows[1:]})
        self.assertIsNone(self.table(result, "volumes")["renumbered"])
        self.assertEqual(self.cells(result, "volumes"), [(("v_a_1",), "id", 10, 50)])

    def test_the_key_of_a_table_without_row_numbers_is_never_one(self):
        schema = SCHEMA + "CREATE TABLE slim (n INTEGER PRIMARY KEY, tome_id TEXT) WITHOUT ROWID;"
        make(self.old, schema, slim=[(1, "s_a"), (2, "s_b")])
        make(self.new, schema, slim=[(2, "s_a"), (1, "s_b")])
        t = self.table(C.compare(self.new, self.old), "slim")
        self.assertIsNone(t["renumbered"])
        self.assertEqual([(c["column"], c["old"], c["new"]) for c in t["changed"]], [("n", 1, 2), ("n", 2, 1)])

    def test_a_row_number_that_did_not_move_is_an_unchanged_column(self):
        t = self.table(self.compare(new={"volumes": edit(VOLUMES, 0, c5="unknown")}), "volumes")
        self.assertIsNone(t["renumbered"])
        self.assertIn("id", t["unchanged_columns"])

    def test_only_a_whole_number_key_is_a_row_number(self):
        # meta.key is a declared key too, but it is text: a public name, not a row number
        schema = SCHEMA + "CREATE TABLE named (k TEXT PRIMARY KEY, tome_id TEXT, v TEXT);"
        make(self.old, schema, named=[("a", "t1", "x"), ("b", "t2", "y")])
        make(self.new, schema, named=[("c", "t1", "x"), ("b", "t2", "y")])
        t = self.table(C.compare(self.new, self.old), "named")
        self.assertIsNone(t["renumbered"])
        self.assertEqual([(c["column"], c["old"], c["new"]) for c in t["changed"]], [("k", "a", "c")])

    def test_a_declared_key_matches_rows_where_there_is_no_public_id(self):
        result = self.compare(new={"meta": [("version", "two"), ("schema", "3"), ("label", "x")]})
        t = self.table(result, "meta")
        self.assertEqual(t["key"], ["key"])
        self.assertEqual(self.cells(result, "meta"), [(("version",), "value", "one", "two")])
        self.assertEqual([r["key"] for r in t["added"]], [("label",)])

    def test_a_table_without_a_key_is_matched_by_its_leading_columns(self):
        # volumes_special has no key: (series, label) identifies a row, so a new ISBN is one changed cell
        result = self.compare(new={"volumes_special": edit(SPECIAL, 0, c3="9780000000033")})
        t = self.table(result, "volumes_special")
        self.assertEqual(t["key"], ["gcd_series_id", "volume_label"])
        self.assertEqual(self.cells(result, "volumes_special"), [((1, "6.5"), "isbn13", "9780000000026", "9780000000033")])
        self.assertEqual((t["added"], t["removed"]), ([], []))

    def test_a_public_id_that_repeats_is_not_used_as_the_key(self):
        rows = VOLUMES + [(5, 2, "3", None, "v_b_2", "unknown")]
        result = self.compare(old={"volumes": rows}, new={"volumes": edit(rows, 0, c5="unknown")})
        t = self.table(result, "volumes")
        self.assertEqual(t["key"], ["id"])
        self.assertEqual(self.cells(result, "volumes"), [((1,), "release_date_type", "published", "unknown")])

    def test_rows_nothing_identifies_are_counted_one_by_one(self):
        twice = [(1, "Kantera Minato", "ja", "romaji")] * 2
        result = self.compare(old={"series_alias": twice}, new={"series_alias": twice + twice[:1] + [(2, "Le Port", "fr", "title")]})
        t = self.table(result, "series_alias")
        self.assertIsNone(t["key"])
        self.assertEqual([r["row"]["alias"] for r in t["added"]], ["Kantera Minato", "Le Port"])
        self.assertEqual(t["removed"], [])

    def test_the_whole_row_is_the_key_when_no_shorter_one_works(self):
        # the same alias under two kinds: only all four columns tell the rows apart
        result = self.compare(new={"series_alias": ALIAS[:2] + [(2, "Der Zaunkönig", "de", "romaji")]})
        t = self.table(result, "series_alias")
        self.assertEqual(t["key"], ["gcd_series_id", "alias", "language", "kind"])
        self.assertEqual([r["row"]["kind"] for r in t["added"]], ["romaji"])
        self.assertEqual([r["row"]["kind"] for r in t["removed"]], ["title"])
        self.assertEqual(t["changed"], [])


class Shape(Base):
    def test_a_table_only_one_file_has(self):
        make(self.old)
        make(self.new, SCHEMA + "CREATE TABLE extra (k TEXT PRIMARY KEY, v TEXT);", extra=[("a", "1"), ("b", "2")])
        result = C.compare(self.new, self.old)
        t = self.table(result, "extra")
        self.assertEqual((t["only_in"], t["rows_old"], t["rows_new"], len(t["added"])), ("new", 0, 2, 2))
        body = [x.split("\t") for x in C.render_tsv(result).splitlines()[1:]]
        self.assertIn(["extra", "", "", "+table", "", '["k", "v"]'], body)
        # the table, its two rows, and two definitions in sqlite_master (the table and its key's index)
        self.assertEqual(C.differences(result), 5)
        back = C.compare(self.old, self.new)
        gone = self.table(back, "extra")
        self.assertEqual((gone["only_in"], gone["rows_old"], gone["rows_new"], len(gone["removed"])), ("old", 2, 0, 2))
        self.assertIn(["extra", "", "", "-table", '["k", "v"]', ""], [x.split("\t") for x in C.render_tsv(back).splitlines()[1:]])

    def test_an_empty_table_only_one_file_has_is_a_difference(self):
        make(self.old)
        make(self.new, SCHEMA + "CREATE TABLE extra (v TEXT);")
        result = C.compare(self.new, self.old)
        self.assertEqual(C.differences(result), 2)
        self.assertNotIn("No differences", C.render_md(result))

    def test_a_column_only_one_file_has(self):
        schema = SCHEMA.replace("status TEXT)", "status TEXT, local_name TEXT)")
        make(self.old)
        make(self.new, schema, series=[SERIES[0] + ("カンテラ港",), SERIES[1] + (None,)])
        result = C.compare(self.new, self.old)
        t = self.table(result, "series")
        self.assertEqual(t["columns_added"], [{"column": "local_name", "filled": 1}])
        self.assertEqual(t["columns_removed"], [])
        # its values are differences like any other: one line each, with nothing on the side that has no column
        self.assertEqual([(c["key"], c["column"], c["new"]) for c in t["changed"]], [(("rl_a",), "local_name", "カンテラ港")])
        self.assertIs(t["changed"][0]["old"], C.ABSENT)
        body = [x.split("\t") for x in C.render_tsv(result).splitlines()[1:]]
        self.assertIn(["series", "", "", "+column", "", '"local_name"'], body)
        self.assertIn(["series", '["rl_a"]', "Lantern Harbor [en]", "local_name", "", '"カンテラ港"'], body)
        md = C.render_md(result)
        self.assertIn("New column: `local_name` (1 rows with a value).", md)
        line = next(x for x in md.splitlines() if x.startswith("| local_name "))
        self.assertIn("(no column) → \"カンテラ港\" 1", line)
        # the column, its one value, and the table's definition in sqlite_master
        self.assertEqual(C.differences(result), 3)
        self.assertIn("3 differences in all", md)
        gone = C.compare(self.old, self.new)
        back = self.table(gone, "series")
        self.assertEqual(back["columns_removed"], [{"column": "local_name", "filled": 1}])
        self.assertEqual([(c["column"], c["old"]) for c in back["changed"]], [("local_name", "カンテラ港")])
        self.assertIs(back["changed"][0]["new"], C.ABSENT)
        body = [x.split("\t") for x in C.render_tsv(gone).splitlines()[1:]]
        self.assertIn(["series", "", "", "-column", '"local_name"', ""], body)
        self.assertIn(["series", '["rl_a"]', "Lantern Harbor [en]", "local_name", '"カンテラ港"', ""], body)

    def test_a_renamed_column_hides_nothing(self):
        # a rename is a column gone and a new one: every value of both is in the list, changed or not
        make(self.old)
        make(self.new, SCHEMA.replace("release_date_type TEXT)", "date_kind TEXT)"), volumes=edit(VOLUMES, 0, c5="unknown"))
        result = C.compare(self.new, self.old)
        cells = [(c["key"], c["column"], c["old"], c["new"]) for c in self.table(result, "volumes")["changed"]]
        self.assertIn((("v_a_1",), "release_date_type", "published", C.ABSENT), cells)
        self.assertIn((("v_a_1",), "date_kind", C.ABSENT, "unknown"), cells)
        self.assertEqual(len(cells), 8)
        # 8 values, 2 columns, 1 definition
        self.assertEqual(C.differences(result), 11)

    def test_a_new_row_shows_every_column_of_its_own_file(self):
        schema = SCHEMA.replace("status TEXT)", "status TEXT, local_name TEXT)")
        make(self.old)
        make(self.new, schema, series=[r + (None,) for r in SERIES] + [(3, "rl_c", "Paper Lantern", "de", "ongoing", "Die Papierlaterne")])
        t = self.table(C.compare(self.new, self.old), "series")
        self.assertEqual(t["added"][0]["row"]["local_name"], "Die Papierlaterne")
        self.assertEqual(t["changed"], [])
        gone = self.table(C.compare(self.old, self.new), "series")
        self.assertEqual(gone["removed"][0]["row"]["local_name"], "Die Papierlaterne")

    def test_a_column_only_one_file_has_in_a_table_nothing_identifies(self):
        schema = SCHEMA.replace("language TEXT, kind TEXT)", "language TEXT, kind TEXT, note TEXT)")
        twice = [(1, "Kantera Minato", "ja", "romaji")] * 2
        make(self.old, series_alias=twice)
        make(self.new, schema, series_alias=[twice[0] + ("first",), twice[1] + (None,)])
        t = self.table(C.compare(self.new, self.old), "series_alias")
        self.assertIsNone(t["key"])
        self.assertEqual((t["added"], t["removed"]), ([], []))
        self.assertEqual([(c["column"], c["new"], c["label"]) for c in t["changed"]], [("note", "first", "Lantern Harbor [en]")])

    def test_a_definition_only_one_file_has_is_a_difference(self):
        # an index a lookup needs, a view, a trigger: none of them is a row of any other table
        for extra in ("CREATE INDEX ix_series_name ON series(name);", "CREATE VIEW v_names AS SELECT name FROM series;",
                      "CREATE TRIGGER t_meta AFTER INSERT ON meta BEGIN SELECT 1; END;"):
            with self.subTest(extra=extra):
                make(self.old, SCHEMA + extra)
                make(self.new)
                result = C.compare(self.new, self.old)
                t = self.table(result, "sqlite_master")
                self.assertEqual((len(t["removed"]), t["added"], t["changed"]), (1, [], []))
                self.assertEqual(C.differences(result), 1)
                md = C.render_md(result)
                self.assertNotIn("No differences", md)
                self.assertIn("### sqlite_master (what the file defines: tables, indexes, views, triggers)", md)

    def test_a_changed_definition_is_a_difference(self):
        # the same rows under another constraint
        make(self.old)
        make(self.new, SCHEMA.replace("key TEXT PRIMARY KEY", "key TEXT PRIMARY KEY NOT NULL"))
        result = C.compare(self.new, self.old)
        self.assertEqual([(c["key"], c["column"]) for c in self.table(result, "sqlite_master")["changed"]],
                         [(("table", "meta"), "sql")])
        self.assertEqual(C.differences(result), 1)

    def test_a_table_whose_name_begins_like_sqlites_own_is_compared(self):
        schema = SCHEMA + "CREATE TABLE sqlitexdata (k TEXT PRIMARY KEY, v TEXT);"
        make(self.old, schema, sqlitexdata=[("a", "1")])
        make(self.new, schema, sqlitexdata=[("a", "2")])
        self.assertEqual(self.cells(C.compare(self.new, self.old), "sqlitexdata"), [(("a",), "v", "1", "2")])

    def test_sqlites_own_tables_are_compared_too(self):
        schema = SCHEMA + "CREATE TABLE counted (n INTEGER PRIMARY KEY AUTOINCREMENT, v TEXT);"
        make(self.old, schema, counted=[(1, "a")])
        make(self.new, schema, counted=[(1, "a"), (2, "b")])
        self.assertEqual(self.cells(C.compare(self.new, self.old), "sqlite_sequence"), [(("counted",), "seq", 1, 2)])

    def test_a_view_is_not_a_table(self):
        make(self.old, SCHEMA + "CREATE VIEW v_names AS SELECT name FROM series;")
        make(self.new, SCHEMA + "CREATE VIEW v_names AS SELECT name FROM series;")
        self.assertNotIn("v_names", [t["name"] for t in C.compare(self.new, self.old)["tables"]])


class Reading(Base):
    def result(self):
        volumes = edit(edit(edit(VOLUMES, 0, c5="unknown"), 1, c5="unknown"), 3, c5="published", c3=None)
        return self.compare(new={"volumes": volumes[:2] + volumes[3:], "series": edit(SERIES, 0, c4="stalled"),
                                 "volumes_special": SPECIAL[1:], "meta": [("version", "two" * 400), ("schema", "3")]})

    def test_a_row_is_labelled_with_its_series_and_number(self):
        t = self.table(self.result(), "volumes")
        self.assertEqual([c["label"] for c in t["changed"] if c["column"] == "release_date_type"],
                         ["Lantern Harbor [en] #1", "Lantern Harbor [en] #2", "Copper Wren [ja] #2"])
        self.assertEqual([r["label"] for r in t["removed"]], ["Copper Wren [ja] #1"])
        self.assertEqual([r["label"] for r in self.table(self.result(), "volumes_special")["removed"]],
                         ["Lantern Harbor [en] #6.5"])
        self.assertEqual([c["label"] for c in self.table(self.result(), "series")["changed"]], ["Lantern Harbor [en]"])

    def test_the_summary_tallies_each_changed_column(self):
        md = C.render_md(self.result())
        line = next(x for x in md.splitlines() if x.startswith("| release_date_type "))
        self.assertIn('"published" → "unknown" 2', line)
        self.assertIn('"unknown" → "published" 1', line)
        self.assertIn("| 3 |", line)
        # few enough cells to say whose they are
        self.assertIn('"published" → "unknown" 2 (Lantern Harbor [en] #1, Lantern Harbor [en] #2)', line)
        emptied = next(x for x in md.splitlines() if x.startswith("| isbn13 "))
        self.assertIn("1 emptied", emptied)
        self.assertIn('"ongoing" → "stalled" 1', md)

    def test_the_summary_names_the_columns_that_did_not_change(self):
        md = C.render_md(self.result())
        self.assertIn("Unchanged: id, gcd_series_id, volume_number, tome_id", md)

    def test_the_summary_counts_rows_gone_and_new_with_their_labels(self):
        md = C.render_md(self.result())
        self.assertIn("### volumes: 4 → 3 rows", md)
        self.assertIn("Gone (1): Copper Wren [ja] #1", md)
        self.assertIn("### volumes_special: 3 → 2 rows", md)
        self.assertIn("Gone (1): Lantern Harbor [en] #6.5", md)

    def test_rows_gone_are_grouped_by_series(self):
        many = [(i, 1, str(i), None, "v_a_%d" % i, "unknown") for i in range(1, 6)] + [(9, 2, "1", None, "v_b_1", "unknown")]
        md = C.render_md(self.compare(old={"volumes": many}, new={"volumes": many[:2]}))
        self.assertIn("Gone (4): Lantern Harbor [en] ×3, Copper Wren [ja] #1", md)

    def test_a_row_without_a_number_shows_what_identifies_it(self):
        result = self.compare(new={"series_alias": ALIAS + [(2, "Le Port", "fr", "title")],
                                   "meta": META + [("label", "x")]})
        md = C.render_md(result)
        self.assertIn("New (1): Copper Wren [ja]: Le Port, fr, title", md)
        self.assertIn("New (1): label", md)

    def test_a_handful_of_different_changes_is_listed_cell_by_cell(self):
        some = [(i, 1, str(i), "978000000%04d" % i, "v_a_%d" % i, "published") for i in range(1, 9)]
        result = self.compare(old={"volumes": some}, new={"volumes": [r[:3] + ("979000000%04d" % r[0],) + r[4:] for r in some]})
        line = next(x for x in C.render_md(result).splitlines() if x.startswith("| isbn13 "))
        for i in range(1, 9):
            self.assertIn("(Lantern Harbor [en] #%d)" % i, line)

    def test_a_long_series_name_is_cut_before_its_number(self):
        name = "Lantern Harbor and the Very Long Subtitle That Goes On Well Past Any Sensible Width"
        result = self.compare(old={"series": [(1, "rl_a", name, "en", "ongoing"), SERIES[1]]},
                              new={"series": [(1, "rl_a", name, "en", "ongoing"), SERIES[1]],
                                   "volumes": edit(VOLUMES, 1, c5="unknown")})
        line = next(x for x in C.render_md(result).splitlines() if x.startswith("| release_date_type "))
        self.assertIn("… #2)", line)
        self.assertNotIn("Sensible Width", line)

    def test_the_summary_names_both_files_by_sha256(self):
        result = self.result()
        md = C.render_md(result)
        for path in (self.new, self.old):
            with open(path, "rb") as f:
                self.assertIn(hashlib.sha256(f.read()).hexdigest(), md)

    def test_a_long_value_is_cut_in_the_summary_and_whole_in_the_list(self):
        result = self.result()
        self.assertLess(max(len(x) for x in C.render_md(result).splitlines()), 700)
        self.assertIn("two" * 400, C.render_tsv(result))

    def test_many_different_changes_are_counted_with_examples(self):
        many = [(i, 1, str(i), "978000000%04d" % i, "v_a_%d" % i, "published") for i in range(1, 41)]
        result = self.compare(old={"volumes": many}, new={"volumes": [r[:3] + ("979000000%04d" % r[0],) + r[4:] for r in many]})
        line = next(x for x in C.render_md(result).splitlines() if x.startswith("| isbn13 "))
        self.assertIn("40 different changes", line)
        self.assertIn("(Lantern Harbor [en] #1)", line)
        self.assertNotIn("(Lantern Harbor [en] #9)", line)
        self.assertLess(len(line), 700)

    def test_the_list_has_one_line_for_every_difference(self):
        tsv = C.render_tsv(self.result()).splitlines()
        self.assertEqual(tsv[0], "table\tkey\tlabel\tcolumn\told\tnew")
        body = [x.split("\t") for x in tsv[1:]]
        self.assertTrue(all(len(x) == 6 for x in body))
        self.assertIn(["volumes", '["v_a_1"]', "Lantern Harbor [en] #1", "release_date_type", '"published"', '"unknown"'], body)
        self.assertIn(["volumes", '["v_b_2"]', "Copper Wren [ja] #2", "isbn13", '"9784000000024"', "null"], body)
        gone = next(x for x in body if x[0] == "volumes" and x[3] == "-row")
        self.assertEqual((gone[1], gone[5]), ('["v_b_1"]', ""))
        self.assertIn('"isbn13": "9784000000017"', gone[4])
        # 3 date types + 1 isbn + 1 volume row gone + 1 status + 1 special row gone + 1 meta value
        self.assertEqual(len(body), 8)

    def test_the_page_the_list_and_the_count_agree(self):
        result = self.result()
        self.assertEqual(C.differences(result), len(C.render_tsv(result).splitlines()) - 1)
        self.assertIn("8 differences in all; the list (`.tsv`) has one line for each.", C.render_md(result))

    def test_a_tab_or_a_line_break_in_a_value_stays_on_its_line(self):
        result = self.compare(new={"meta": [("version", "a\tb\nc"), ("schema", "3")]})
        tsv = C.render_tsv(result).splitlines()
        self.assertEqual(len(tsv), 2)
        self.assertEqual(tsv[1].split("\t")[5], '"a\\tb\\nc"')


class Main(Base):
    def test_main_writes_the_summary_and_the_list(self):
        make(self.old)
        make(self.new, volumes=edit(VOLUMES, 0, c5="unknown"))
        out = os.path.join(self.tmp.name, "change-list")
        page = os.path.join(self.tmp.name, "page.md")
        with open(page, "w", encoding="utf8") as f:
            f.write("before\n")
        self.assertEqual(C.main([self.new, self.old, "--out", out, "--summary", page]), 0)
        with open(out + ".md", encoding="utf8") as f:
            md = f.read()
        with open(out + ".tsv", encoding="utf8") as f:
            tsv = f.read()
        with open(page, encoding="utf8") as f:
            text = f.read()
        self.assertIn("release_date_type", md)
        self.assertEqual(len(tsv.splitlines()), 2)
        self.assertTrue(text.startswith("before\n"))
        self.assertIn(md, text)

    def test_main_says_in_one_line_how_much_changed(self):
        make(self.old)
        make(self.new, SCHEMA + "CREATE TABLE extra (v TEXT);", volumes=[(5 - r[0],) + r[1:] for r in VOLUMES])
        out, said = os.path.join(self.tmp.name, "change-list"), io.StringIO()
        with contextlib.redirect_stdout(said):
            C.main([self.new, self.old, "--out", out])
        with open(out + ".tsv", encoding="utf8") as f:
            lines = len(f.read().splitlines()) - 1
        # the rows renumbered, the new table, its definition: the same three the list and the page count
        self.assertEqual(lines, 3)
        self.assertIn("change list: 3 differences in 3 of 7 tables", said.getvalue())

    def test_main_refuses_a_file_that_is_not_there(self):
        make(self.old)
        with self.assertRaises(SystemExit):
            C.main([os.path.join(self.tmp.name, "nope.sqlite"), self.old, "--out", os.path.join(self.tmp.name, "x")])
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "nope.sqlite")))


if __name__ == "__main__":
    unittest.main()
