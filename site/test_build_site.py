"""Tests for the work pages in site/build_site.py. Run: python3 site/test_build_site.py (no network; invented data)."""
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_site as B  # noqa: E402


def line(tome_id, name, language, numbers, medium="manga", is_main=1, anilist=None, work="w_a", gcd=None,
         is_omnibus=0):
    return {"tome_id": tome_id, "name": name, "language": language, "medium": medium, "publisher": "Pub",
            "status": "ongoing", "is_main": is_main, "anilist_id": anilist, "gcd_series_id": gcd,
            "is_omnibus": is_omnibus,
            "volumes": [{"number": n, "date": "2024-01-0%d" % (n % 9 + 1), "isbn": "97800000%05d" % n,
                         "tome_id": "v_%s_%d" % (tome_id, n)} for n in numbers]}


def body_text(work_id, lines, sources=None):
    return "\n".join(str(v) for v in B.work_body(work_id, lines, sources or {}).values())


class HelperTests(unittest.TestCase):
    def test_compact_ranges(self):
        self.assertEqual(B.compact_ranges([9, 4, 5, 6]), "4–6, 9")
        self.assertEqual(B.compact_ranges([1]), "1")
        self.assertEqual(B.compact_ranges([]), "")
        self.assertEqual(B.compact_ranges([3, 4, 4]), "3–4")

    def test_report_url_prefill(self):
        url = B.report_url("wrong-fact.yml", "rl_a", "en", "Lantern & Harbor")
        for part in ("template=wrong-fact.yml", "tome_id=rl_a", "market=EN", "title=Lantern%20%26%20Harbor"):
            self.assertIn(part, url)
        self.assertNotIn("market=", B.report_url("wrong-fact.yml", "rl_a", "xx", "t"))


class WorkBodyTests(unittest.TestCase):
    def test_gap_sentence_against_same_medium_ja_main(self):
        lines = [line("rl_j", "Kantera Minato", "ja", range(1, 10)),
                 line("rl_e", "Lantern Harbor", "en", [1, 2, 3, 7]),
                 line("rl_n", "Lantern Harbor (novel)", "ja", range(1, 20), medium="light_novel")]
        text = body_text("w_a", lines)
        self.assertIn("No English edition recorded for Japanese volumes 4–6, 8–9.", text)

    def test_single_gap_is_singular(self):
        lines = [line("rl_j", "Kantera Minato", "ja", range(1, 4)), line("rl_e", "Lantern Harbor", "en", [1, 2])]
        self.assertIn("No English edition recorded for Japanese volume 3.", body_text("w_a", lines))

    def test_no_gap_for_an_omnibus_line(self):
        lines = [line("rl_j", "Kantera Minato", "ja", range(1, 11)),
                 line("rl_e", "Lantern Harbor Omnibus", "en", range(1, 6), is_omnibus=1)]
        self.assertNotIn("edition recorded", body_text("w_a", lines))

    def test_no_gap_when_numbering_differs(self):
        # a number the Japanese line lacks means the line is numbered its own way
        lines = [line("rl_j", "Kantera Minato", "ja", range(1, 11)),
                 line("rl_e", "Lantern Harbor", "en", [1, 2, 3, 50])]
        self.assertNotIn("edition recorded", body_text("w_a", lines))

    def test_volume_zero_is_not_a_gap(self):
        lines = [line("rl_j", "Kantera Minato", "ja", range(0, 6)), line("rl_e", "Lantern Harbor", "en", [1, 2, 3])]
        self.assertIn("No English edition recorded for Japanese volumes 4–5.", body_text("w_a", lines))

    def test_no_legend_without_sources(self):
        lines = [line("rl_e", "Lantern Harbor", "en", [1])]
        self.assertEqual(B.work_body("w_a", lines, {})["legend"], "")
        self.assertIn("derived", B.work_body("w_a", lines, {"v_rl_e_1": {"release_date": "dnb"}})["legend"])

    def test_each_line_shows_its_own_anilist(self):
        lines = [line("rl_m", "Kantera Minato", "ja", [1], anilist=5),
                 line("rl_n", "Kantera Minato (novel)", "ja", [1], medium="light_novel", anilist=6)]
        body = B.work_body("w_a", lines, {})
        self.assertIn("anilist.co/manga/5", body["sections"])
        self.assertIn("anilist.co/manga/6", body["sections"])
        self.assertNotIn("anilist.co", body["work_meta"])

    def test_no_gap_for_a_non_main_line(self):
        # a sequel or spin-off line is not the Japanese main line's edition; comparing them invents gaps
        lines = [line("rl_j", "Kantera Minato", "ja", range(1, 26)),
                 line("rl_s", "Kantera Minato (Sequel)", "en", range(1, 13), is_main=0)]
        self.assertNotIn("edition recorded", body_text("w_a", lines))

    def test_no_gap_without_ja_main(self):
        text = body_text("w_a", [line("rl_e", "Lantern Harbor", "en", [1, 2])])
        self.assertNotIn("edition recorded", text)

    def test_no_gap_against_other_medium(self):
        lines = [line("rl_n", "Kantera Minato", "ja", range(1, 10), medium="light_novel"),
                 line("rl_e", "Lantern Harbor", "en", [1])]
        self.assertNotIn("edition recorded", body_text("w_a", lines))

    def test_names_escaped(self):
        text = body_text("w_a", [line("rl_e", '<Copper & "Wren">', "en", [1])])
        self.assertNotIn('<Copper & "Wren">', text)
        self.assertIn("&lt;Copper &amp; &quot;Wren&quot;&gt;", text)

    def test_sources_shown_and_dash_without(self):
        lines = [line("rl_e", "Lantern Harbor", "en", [1])]
        with_src = body_text("w_a", lines, {"v_rl_e_1": {"release_date": "dnb", "isbn13": "loc"}})
        # mobile-first: three columns; each source is a small line under its value
        self.assertIn('<td>2024-01-02<span class="src">dnb</span></td>', with_src)
        self.assertIn('<span class="src">loc</span>', with_src)
        self.assertNotIn("Date source", with_src)
        without = body_text("w_a", lines)
        self.assertNotIn('class="src"', without)
        self.assertIn("<td>2024-01-02</td>", without)

    def test_heading_prefers_english_main(self):
        lines = [line("rl_j", "Kantera Minato", "ja", [1]), line("rl_e", "Lantern Harbor", "en", [1])]
        self.assertEqual(B.work_body("w_a", lines, {})["work_name"], "Lantern Harbor")


def make_artifact(path):
    db = sqlite3.connect(path)
    db.executescript("""
        CREATE TABLE meta (key TEXT, value TEXT);
        CREATE TABLE series (gcd_series_id INTEGER, name TEXT, language TEXT, medium TEXT, publisher TEXT,
            status TEXT, volume_count INTEGER, dated_count INTEGER, anilist_id INTEGER, tome_id TEXT,
            tome_work_id TEXT, is_main INTEGER, is_omnibus INTEGER DEFAULT 0);
        CREATE TABLE volumes (gcd_series_id INTEGER, volume_number INTEGER, release_date TEXT,
            release_date_raw TEXT, isbn13 TEXT, tome_id TEXT);
    """)
    db.executemany("INSERT INTO meta VALUES (?,?)", [("gcd_dump", "opentome-2026-12-05"),
                                                     ("generated_at", "2026-12-05T00:00:00Z"),
                                                     ("attribution", "x"), ("licence", "y")])
    db.executemany("INSERT INTO series (gcd_series_id, name, language, medium, publisher, status, volume_count,"
                   " dated_count, anilist_id, tome_id, tome_work_id, is_main) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", [
        (1, "Kantera Minato", "ja", "manga", "P", "ongoing", 3, 3, 5, "rl_j", "w_a", 1),
        (2, "Lantern Harbor", "en", "manga", "P", "ongoing", 1, 1, None, "rl_e", "w_a", 1)])
    db.executemany("INSERT INTO volumes VALUES (?,?,?,?,?,?)", [
        (1, 1, "2024-01-05", "2024-01-05", "9780000000002", "v_1"), (1, 2, None, "2024-05", None, "v_2"),
        (1, 3, None, None, None, "v_3"), (2, 1, "2025-02-01", "2025-02-01", "9780000000019", "v_4")])
    db.commit()
    db.close()


class BuildTests(unittest.TestCase):
    def test_build_writes_work_pages_and_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            art = os.path.join(tmp, "art.sqlite")
            make_artifact(art)
            man = os.path.join(tmp, "version.json")
            with open(man, "w") as f:
                json.dump({"gcd_dump": "opentome-2026-12-05", "sha256": "0" * 64, "size": 1}, f)
            out = os.path.join(tmp, "site")
            real = B.releases
            B.releases = lambda label: None
            try:
                B.build(art, man, out, sources={"v_4": {"release_date": "dnb", "isbn13": "dnb"}})
            finally:
                B.releases = real
            page = Path(out, "w", "w_a", "index.html").read_text(encoding="utf-8")
            self.assertIn("No English edition recorded for Japanese volumes 2–3.", page)
            self.assertIn("<title>OpenTomeDB — Lantern Harbor</title>", page)
            self.assertIn('href="../w/w_a/"', Path(out, "browse", "en.html").read_text(encoding="utf-8"))
            r = subprocess.run([sys.executable, os.path.join(HERE, "check_site.py"), out],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
