"""Tests for the work pages in site/build_site.py. Run: python3 site/test_build_site.py (no network; invented data)."""
import csv
import io
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import re
import shutil
import unittest
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_site as B  # noqa: E402


OL = "https://covers.openlibrary.org/b/id/%d.jpg"
AS_OF = "2026-12-05"


def line(tome_id, name, language, numbers, medium="manga", is_main=1, anilist=None, work="w_a", gcd=None,
         is_omnibus=0, covers=None, titles=None, dates=None, author=None, year=None, mal=None, local_name=None,
         status="ongoing", publisher="Pub"):
    covers, titles, dates = covers or {}, titles or {}, dates or {}
    return {"tome_id": tome_id, "name": name, "language": language, "medium": medium, "publisher": publisher,
            "status": status, "is_main": is_main, "anilist_id": anilist, "gcd_series_id": gcd,
            "is_omnibus": is_omnibus, "author": author, "year_began": year, "local_name": local_name,
            "mal_id": mal,
            "volumes": [{"number": n, "date": dates.get(n, "2024-01-0%d" % (n % 9 + 1)),
                         "isbn": "97800000%05d" % n, "tome_id": "v_%s_%d" % (tome_id, n),
                         "title": titles.get(n), "pages": None, "cover": covers.get(n)} for n in numbers]}


SEARCH_HARNESS = r"""
const rows = JSON.parse(process.argv[2]), query = process.argv[3];
const script = require('fs').readFileSync(0, 'utf8');
function node() {
  const n = {children: [], appendChild(c) { this.children.push(c); }, addEventListener() {}, _t: ''};
  Object.defineProperty(n, 'textContent', {get() { return this._t; }, set(v) { this._t = v; this.children = []; }});
  return n;
}
const els = {};
global.document = {getElementById: id => els[id] || (els[id] = node()), createElement: node, querySelector: node};
global.location = {search: '?q=' + encodeURIComponent(query)};
global.fetch = () => Promise.resolve({json: () => rows});
eval(script);
setTimeout(() => console.log(JSON.stringify(els.results.children.map(
    li => process.argv[4] ? [li.children[0].href, li.children[1].textContent] : li.children[0].href))), 0);
"""


def run_search(rows, query, facts=False):
    """The search page's own script, run under node against rows for ?q=query; the result links in order (with
    the line under each title when facts is set)."""
    page = (Path(HERE) / "templates" / "search.html").read_text(encoding="utf-8")
    script = page[page.index("<script>") + len("<script>"):page.index("</script>")]
    with tempfile.TemporaryDirectory() as tmp:
        harness = os.path.join(tmp, "harness.js")
        Path(harness).write_text(SEARCH_HARNESS, encoding="utf-8")
        r = subprocess.run(["node", harness, json.dumps(rows), query] + (["facts"] if facts else []), input=script,
                           capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def body_text(work_id, lines, sources=None):
    return "\n".join(str(v) for v in B.work_body(work_id, lines, sources or {}, as_of=AS_OF).values())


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
        self.assertIn("volume_number=4", B.report_url("missing-volume.yml", "rl_a", "en", "t", volume=4))

    def test_is_upcoming(self):
        for date, want in (("2026-12-06", True), ("2026-12-05", False), ("2026-12", True), ("2026-11", False),
                           ("2026", False), ("2025", False), ("2027-01", True), (None, False)):
            self.assertEqual(B.is_upcoming(date, AS_OF), want, date)

    def test_cover_size_only_on_openlibrary_ids(self):
        self.assertEqual(B.cover_size(OL % 123, "M"), "https://covers.openlibrary.org/b/id/123-M.jpg")
        jp = "https://cover.openbd.jp/9784000000000.jpg"
        self.assertEqual(B.cover_size(jp, "M"), jp)


class SitePageTests(unittest.TestCase):
    def test_publisher_slugs(self):
        # names that read alike once a trailing note, case, accents and punctuation go are one publisher
        names = ["Kōdansha", "Kodansha", "Kodansha (1998–2000)", "Kodansha (", "講談社", "集英社", "(", "Yen Press", ""]
        slugs = B.publisher_slugs(names)
        self.assertEqual({slugs[n] for n in names[:4]}, {"kodansha"})
        self.assertEqual(slugs["Yen Press"], "yen-press")
        self.assertTrue(slugs["講談社"].startswith("p-") and slugs["(" ].startswith("p-"))
        self.assertEqual(len({slugs["講談社"], slugs["集英社"], slugs["("]}), 3)
        self.assertNotIn("", slugs)

    def test_publisher_slug_hashes_names_with_non_latin_letters(self):
        # a Latin prefix alone ("NTT") would hand two different publishers one page
        slugs = B.publisher_slugs(["NTTソルマーレ (digital)", "NTTドコモ", "Kōdansha"])
        self.assertTrue(slugs["NTTソルマーレ (digital)"].startswith("p-"))
        self.assertNotEqual(slugs["NTTソルマーレ (digital)"], slugs["NTTドコモ"])
        self.assertEqual(slugs["Kōdansha"], "kodansha")

    def test_publisher_base_strips_notes_and_punctuation_in_any_order(self):
        for name in ("Foo (bar) /", "Foo / (bar)", "Foo (bar) / (baz) ,"):
            self.assertEqual(B.publisher_base(name), "Foo", name)
        slugs = B.publisher_slugs(["Foo (bar) /", "Foo"])
        self.assertEqual(slugs["Foo (bar) /"], slugs["Foo"])

    def test_publisher_groups_merge_spellings(self):
        works = {"w_a": [line("rl_a", "Copper Wren", "en", [1], publisher="Kodansha"),
                         line("rl_b", "Copper Wren Deluxe", "en", [1], is_main=0, publisher="Kodansha")],
                 "w_b": [line("rl_c", "Iron Finch", "en", [1], work="w_b", publisher="Kōdansha"),
                         line("rl_d", "Iron Finch 2", "en", [1], work="w_b", is_main=0, publisher="Kodansha (1998–2000)")]}
        groups = B.publisher_groups(works)
        self.assertEqual(list(groups), ["kodansha"])
        g = groups["kodansha"]
        self.assertEqual(g["name"], "Kodansha")
        self.assertEqual(g["spellings"], ["Kodansha (1998–2000)", "Kōdansha"])
        self.assertEqual(len(g["editions"]), 4)
        page = B.publisher_page_html(g["editions"], AS_OF)
        self.assertEqual(page.count("<li>"), 4)

    def test_rss_self_link(self):
        import xml.etree.ElementTree as ET
        rss = ET.fromstring(B.upcoming_rss([], "https://example.test", "opentome-2026-12-05"))
        self_link = rss.find("./channel/{http://www.w3.org/2005/Atom}link")
        self.assertEqual((self_link.get("rel"), self_link.get("href")), ("self", "https://example.test/upcoming.xml"))

    def test_search_status_is_announced(self):
        self.assertIn('id="status" aria-live="polite"',
                      (Path(HERE) / "templates" / "search.html").read_text(encoding="utf-8"))

    def test_search_index(self):
        works = {"w_a": [line("rl_j", "Kantera Minato", "ja", [1], author="Aki Mori"),
                         line("rl_e", "Lantern Harbor", "en", [1]),
                         line("rl_n", "Lantern Harbor", "en", [1], medium="light_novel", is_main=0)]}
        self.assertEqual(B.search_index(works),
                         [["w_a", "Lantern Harbor", "Kantera Minato", "Aki Mori", "manga, light novel", ""]])

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_search_haystack_excludes_media(self):
        # a query "manga" must not match every work: the haystack is name, other names and author only
        rows = [["w_a", "Copper Wren", "Kantera", "Aki Mori", "manga"],
                ["w_b", "Manga Hearts", "", "", "manga, light novel"]]
        self.assertEqual(run_search(rows, "manga"), ["../w/w_b/"])
        self.assertEqual(run_search(rows, "mori"), ["../w/w_a/"])
        self.assertEqual(run_search(rows, "kantera wren"), ["../w/w_a/"])

    def test_medium_links(self):
        from collections import Counter
        counts = Counter({"light_novel": 3, "manga": 5, "novel": 1, None: 2})
        href = lambda m: "all.html" if m is None else B.medium_slug(m) + ".html"
        html = B.medium_links(counts, "light_novel", href)
        self.assertLess(html.index("Manga 5"), html.index("Light novels 3"))
        self.assertLess(html.index("Light novels 3"), html.index("Novels 1"))
        self.assertIn('<a href="all.html">All 11</a>', html)
        self.assertIn('<a href="light-novel.html" aria-current="page">Light novels 3</a>', html)
        self.assertEqual(B.medium_links(Counter({"manga": 4, None: 1}), None, href), "")
        self.assertNotIn("All", B.medium_links(counts, None, href, with_all=False))
        self.assertIn('aria-label="Medium"', html)
        self.assertIn('aria-label="English by medium"',
                      B.medium_links(counts, None, href, with_all=False, label="English by medium"))

    def test_medium_links_marks_current_medium_with_nothing(self):
        from collections import Counter
        href = lambda m: "all.html" if m is None else B.medium_slug(m) + ".html"
        html = B.medium_links(Counter({"manga": 3, "light_novel": 2}), "artbook", href)
        self.assertIn('<a href="artbook.html" aria-current="page">Artbooks 0</a>', html)
        self.assertIn('<a href="all.html">All 5</a>', html)
        one = B.medium_links(Counter({"manga": 3}), "novel", href)
        self.assertIn('aria-current="page">Novels 0</a>', one)
        self.assertNotIn("Artbooks", B.medium_links(Counter({"manga": 3, "light_novel": 2}), None, href))

    def test_publisher_page_grouped_by_medium(self):
        mixed = [("w_a", "Copper Wren", line("rl_a", "Copper Wren", "en", [1])),
                 ("w_b", "Iron Finch", line("rl_b", "Iron Finch", "en", [1, 2], medium="light_novel", work="w_b"))]
        html = B.publisher_page_html(mixed, AS_OF)
        self.assertIn('<a href="#light-novel">Light novels 1</a>', html)
        self.assertLess(html.index('id="manga"'), html.index('id="light-novel"'))
        self.assertIn("<h2>Light novels</h2>", html)
        self.assertNotIn("<h2>", B.publisher_page_html(mixed[:1], AS_OF))
        self.assertIn('<span class="ed-facts">English · 1 volume', html)
        self.assertNotIn("English · manga", html)
        self.assertNotIn("English · light novel", html)
        self.assertIn("English · manga · 1 volume", B.publisher_page_html(mixed[:1], AS_OF))

    def test_upcoming_html_grouping(self):
        items = [{"date": d, "work_id": "w_a", "work": "Copper Wren", "line": "rl_a", "number": n, "language": "en",
                  "medium": "manga", "publisher": "P"}
                 for n, d in ((1, "2027-01"), (2, "2027-03-02"), (3, "2027"), (4, "2028-02"))]
        heads = re.findall(r"<h2>([^<]*)</h2>", B.upcoming_html(items))
        self.assertEqual(heads, ["January 2027", "March 2027", "2027, month not announced", "February 2028"])

    def test_upcoming_items_and_rss(self):
        import xml.etree.ElementTree as ET
        works = {"w_a": [line("rl_e", "Copper & Wren", "en", [1, 2], dates={1: "2024-01-02", 2: "2027-03"})]}
        items = B.upcoming_items(works, AS_OF)
        self.assertEqual([(i["number"], i["date"], i["line"]) for i in items], [(2, "2027-03", "rl_e")])
        rss = ET.fromstring(B.upcoming_rss(items, "https://example.test", "opentome-2026-12-05"))
        found = rss.findall("./channel/item")
        self.assertEqual(len(found), 1)
        self.assertIn("Copper & Wren", found[0].find("title").text)
        self.assertEqual(found[0].find("link").text, "https://example.test/w/w_a/#rl_e")


class WorkBodyTests(unittest.TestCase):
    def test_gap_sentence_against_same_medium_ja_main(self):
        lines = [line("rl_j", "Kantera Minato", "ja", range(1, 10)),
                 line("rl_e", "Lantern Harbor", "en", [1, 2, 3, 7]),
                 line("rl_n", "Lantern Harbor (novel)", "ja", range(1, 20), medium="light_novel")]
        text = body_text("w_a", lines)
        # an internal hole is a row of its own; the trailing run stays a sentence
        self.assertIn("No English edition recorded for Japanese volumes 8–9.", text)
        self.assertEqual(text.count('class="gap"'), 1)          # one row per run of missing volumes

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

    def test_legend_does_not_call_a_planned_month_derived(self):
        # review 2026-12-06: a planned month names the library that announced it (dnb / loc), never "derived"
        self.assertNotIn("planned month", B.SOURCE_LEGEND)
        self.assertIn("derived", B.SOURCE_LEGEND)

    def test_no_legend_without_sources(self):
        lines = [line("rl_e", "Lantern Harbor", "en", [1])]
        self.assertEqual(B.work_body("w_a", lines, {}, as_of=AS_OF)["legend"], "")
        self.assertIn("derived", B.work_body("w_a", lines, {"v_rl_e_1": {"release_date": "dnb"}},
                                             as_of=AS_OF)["legend"])

    def test_no_legend_on_a_page_without_a_label(self):
        # review 2026-12-06: the catalogue has labels, this work's volumes have none
        lines = [line("rl_e", "Lantern Harbor", "en", [1])]
        self.assertEqual(B.work_body("w_a", lines, {"v_other_1": {"release_date": "dnb"}}, as_of=AS_OF)["legend"], "")

    def test_legend_names_the_sources_strongest_first(self):
        sys.path.insert(0, os.path.join(os.path.dirname(HERE), "export"))
        import value_sources
        self.assertEqual(re.findall(r"<strong>(\w+)</strong>", B.SOURCE_LEGEND),
                         list(value_sources.DISPLAY_ORDER) + ["derived"])

    def test_each_line_shows_its_own_anilist(self):
        lines = [line("rl_m", "Kantera Minato", "ja", [1], anilist=5),
                 line("rl_n", "Kantera Minato (novel)", "ja", [1], medium="light_novel", anilist=6)]
        body = B.work_body("w_a", lines, {}, as_of=AS_OF)
        self.assertIn("anilist.co/manga/5", body["sections"])
        self.assertIn("anilist.co/manga/6", body["sections"])
        self.assertIn("anilist.co/manga/5", body["work_head"])      # the original line's own id
        self.assertNotIn("anilist.co/manga/6", body["work_head"])

    def test_line_summary_latest_and_next(self):
        ln = line("rl_e", "Lantern Harbor", "en", [1, 2, 3], dates={1: "2024-01-02", 2: "2025-05", 3: "2027-03"})
        s = B.line_summary(ln, None, AS_OF)
        self.assertEqual((s["recorded"], s["count"], s["of"]), ("1–3", 3, None))
        self.assertEqual(s["latest"], (2, "2025-05"))
        self.assertEqual(s["next"], (3, "2027-03"))
        self.assertEqual(B.line_summary(ln, line("rl_j", "Kantera Minato", "ja", range(1, 6)), AS_OF)["of"], 5)

    def test_poster_prefers_original_volume_one(self):
        ja = line("rl_j", "Kantera Minato", "ja", [1, 2], covers={1: OL % 11})
        en = line("rl_e", "Lantern Harbor", "en", [1, 2], covers={1: OL % 21, 2: OL % 22})
        self.assertIn("b/id/11-L.jpg", B.work_body("w_a", [ja, en], {}, as_of=AS_OF)["poster"])
        ja_bare = line("rl_j", "Kantera Minato", "ja", [1, 2])
        self.assertIn("b/id/21-L.jpg", B.work_body("w_a", [ja_bare, en], {}, as_of=AS_OF)["poster"])
        poster = B.work_body("w_a", [ja_bare, line("rl_e", "Lantern Harbor", "en", [1])], {}, as_of=AS_OF)["poster"]
        self.assertIn('class="title-card"', poster)
        self.assertIn("Lantern Harbor", poster)
        self.assertNotIn("<img", poster)

    def test_editions_label_names_the_line_when_labels_repeat(self):
        lines = [line("rl_e", "Lantern Harbor", "en", [1]), line("rl_x", "Lantern Harbor Deluxe", "en", [1], is_main=0)]
        editions = B.work_body("w_a", lines, {}, as_of=AS_OF)["editions"]
        self.assertIn("Lantern Harbor Deluxe", editions)

    def test_editions_labels_always_distinct(self):
        lines = [line("rl_a", "Copper Wren", "de", [1], year=1999), line("rl_b", "Copper Wren", "de", [1], is_main=0, year=2009),
                 line("rl_c", "Copper Wren", "de", [1], is_main=0, year=2009)]
        editions = B.work_body("w_a", lines, {}, as_of=AS_OF)["editions"]
        import re
        labels = re.findall(r'<li><a href="#[^"]*">([^<]*)</a>', editions)
        self.assertEqual(len(set(labels)), 3, labels)
        self.assertIn("(1999)", editions)

    def test_poster_skips_other_editions_and_media(self):
        ja = line("rl_j", "Kantera Minato", "ja", [1, 2])                       # original, no covers
        perfect = line("rl_p", "Kantera Minato Perfect", "ja", [33], is_main=0, covers={33: OL % 33})
        novel = line("rl_n", "Kantera Minato (novel)", "en", [1], medium="light_novel", covers={1: OL % 44})
        en = line("rl_e", "Lantern Harbor", "en", [1, 2], covers={2: OL % 52, 1: OL % 51})
        self.assertIn("b/id/51-L.jpg", B.work_body("w_a", [ja, perfect, novel, en], {}, as_of=AS_OF)["poster"])

    def test_header_ids_and_year_from_the_original_edition_only(self):
        ja = line("rl_j", "Kantera Minato", "ja", [1], year=2006)
        sequel = line("rl_s", "Kantera Minato Twin", "ja", [1], is_main=0, anilist=9, mal=99, year=2015)
        en = line("rl_e", "Lantern Harbor", "en", [1], anilist=5, mal=7, year=2010)
        head = B.work_body("w_a", [ja, sequel, en], {}, as_of=AS_OF)["work_head"]
        self.assertIn("anilist.co/manga/5", head)
        self.assertIn("myanimelist.net/manga/7", head)
        self.assertNotIn("manga/9", head)
        self.assertIn("2006", head)
        self.assertNotIn("2010", head)

    def test_latest_is_latest_dated(self):
        ln = line("rl_e", "Lantern Harbor", "en", [3, 4, 5, 6], dates={3: "2021-01-05", 4: "2023-02-01",
                                                                         5: "2020-06-01", 6: None})
        self.assertEqual(B.line_summary(ln, None, AS_OF)["latest"], (4, "2023-02-01"))
        self.assertIn("latest dated 4, 2023-02-01", B.work_body("w_a", [ln], {}, as_of=AS_OF)["editions"])

    def test_cover_strip_only_with_covers(self):
        lines = [line("rl_e", "Lantern Harbor", "en", [1, 2, 3, 4], covers={1: OL % 1, 3: OL % 3}),
                 line("rl_f", "Lanterne", "fr", [1])]
        sections = B.work_body("w_a", lines, {}, as_of=AS_OF)["sections"]
        self.assertEqual(sections.count("<img"), 2)
        self.assertEqual(sections.count('loading="lazy"'), 2)
        self.assertEqual(sections.count('referrerpolicy="no-referrer"'), 2)
        self.assertIn("2 of 4 volumes have a cover", sections)
        self.assertEqual(sections.count('class="covers"'), 1)

    def test_internal_gap_row_with_volume_link(self):
        lines = [line("rl_j", "Kantera Minato", "ja", range(1, 7)), line("rl_e", "Lantern Harbor", "en", [1, 2, 5])]
        text = body_text("w_a", lines)
        self.assertEqual(text.count('class="gap"'), 1)
        self.assertIn('<tr class="gap"><td>3–4</td>', text)
        self.assertIn("volume_number=3", text)
        self.assertIn("No English edition recorded for Japanese volume 6.", text)

    def test_gap_run_link_prefills_the_run(self):
        lines = [line("rl_j", "Kantera Minato", "ja", range(1, 7)), line("rl_e", "Lantern Harbor", "en", [1, 2, 5, 6])]
        text = body_text("w_a", lines)
        self.assertIn("volume_number=3%E2%80%934", text)
        self.assertIn("Lantern%20Harbor%203%E2%80%934", text)

    def test_cover_note_grammar(self):
        one = line("rl_e", "Lantern Harbor", "en", [1, 2, 3], covers={2: OL % 2})
        self.assertIn("1 of 3 volumes has a cover", B.work_body("w_a", [one], {}, as_of=AS_OF)["sections"])

    def test_volume_zero_only_and_empty_lines(self):
        zero = line("rl_z", "Lantern Harbor Extra", "en", [0], is_main=0, dates={0: "2023-05-01"})
        empty = line("rl_x", "Lantern Harbor Box", "en", [], is_main=0)
        body = B.work_body("w_a", [line("rl_e", "Lantern Harbor", "en", [1]), zero, empty], {}, as_of=AS_OF)
        self.assertNotIn("latest dated 0", body["editions"])
        self.assertIn("no numbered volumes recorded", body["editions"])
        self.assertEqual(B.line_summary(zero, None, AS_OF)["latest"], None)

    def test_of_is_highest_japanese_number(self):
        ja = line("rl_j", "Kantera Minato", "ja", [1, 2, 3, 4, 6])
        en = line("rl_e", "Lantern Harbor", "en", [1, 2])
        self.assertEqual(B.line_summary(en, ja, AS_OF)["of"], 6)

    def test_of_counts_from_the_first_japanese_volume(self):
        # a split work's Japanese line numbered 101-117: a French line 101-115 is 15 of 17, not of 117
        ja = line("rl_j", "Kantera Minato", "ja", range(101, 118))
        fr = line("rl_f", "Lanterne du port", "fr", range(101, 116))
        self.assertEqual(B.line_summary(fr, ja, AS_OF)["of"], 17)

    def test_leading_gap_goes_to_sentence(self):
        lines = [line("rl_j", "Kantera Minato", "ja", range(1, 7)), line("rl_e", "Lantern Harbor", "en", [3, 4])]
        text = body_text("w_a", lines)
        self.assertNotIn('class="gap"', text)
        self.assertIn("No English edition recorded for Japanese volumes 1–2, 5–6.", text)

    def test_common_source_named_once(self):
        lines = [line("rl_e", "Lantern Harbor", "en", [1, 2, 3])]
        src = {"v_rl_e_1": {"release_date": "dnb", "isbn13": "dnb"}, "v_rl_e_2": {"release_date": "dnb", "isbn13": "dnb"},
               "v_rl_e_3": {"release_date": "loc", "isbn13": "loc"}}
        sections = B.work_body("w_a", lines, src, as_of=AS_OF)["sections"]
        self.assertIn("Unless a row names another, source: dnb.", sections)
        self.assertEqual(sections.count("source: dnb"), 1)
        self.assertEqual(sections.count('<tr class="sub">'), 1)
        self.assertIn("source: loc", sections)

    def test_editions_summary_links_sections(self):
        lines = [line("rl_j", "Kantera Minato", "ja", [1, 2]), line("rl_e", "Lantern Harbor", "en", [1])]
        body = B.work_body("w_a", lines, {}, as_of=AS_OF)
        self.assertIn('href="#rl_e"', body["editions"])
        self.assertIn('id="rl_e"', body["sections"])
        self.assertIn("1 of 2", body["editions"])

    def test_header_facts_and_also_on(self):
        lines = [line("rl_j", "Kantera Minato", "ja", [1], anilist=5, mal=7, author="Aki Mori", year=2006,
                      local_name="カンテラ港", status="completed"),
                 line("rl_e", "Lantern Harbor", "en", [1])]
        head = B.work_body("w_a", lines, {}, as_of=AS_OF)["work_head"]
        for part in ("Aki Mori", "2006", "completed", "myanimelist.net/manga/7", "anilist.co/manga/5", "カンテラ港",
                     "w_a"):
            self.assertIn(part, head)

    def test_title_and_sources_on_one_subline(self):
        lines = [line("rl_e", "Lantern Harbor", "en", [1], titles={1: "Harbor Lights"})]
        sections = B.work_body("w_a", lines, {"v_rl_e_1": {"release_date": "dnb", "isbn13": "loc"}},
                               as_of=AS_OF)["sections"]
        self.assertEqual(sections.count('<tr class="sub">'), 1)
        self.assertIn("Harbor Lights", sections)
        self.assertIn("date: dnb · ISBN: loc", sections)
        same = B.work_body("w_a", lines, {"v_rl_e_1": {"release_date": "dnb", "isbn13": "dnb"}},
                           as_of=AS_OF)["sections"]
        self.assertIn("source: dnb", same)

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
        # mobile-first: three columns; the sources sit on one quiet line under the volume
        self.assertIn("date: dnb · ISBN: loc", with_src)
        self.assertIn("<td>2024-01-02</td>", with_src)
        self.assertNotIn("Date source", with_src)
        without = body_text("w_a", lines)
        self.assertNotIn('class="src"', without)
        self.assertNotIn('<tr class="sub">', without)
        self.assertIn("<td>2024-01-02</td>", without)

    def test_heading_prefers_english_main(self):
        lines = [line("rl_j", "Kantera Minato", "ja", [1]), line("rl_e", "Lantern Harbor", "en", [1])]
        self.assertEqual(B.work_body("w_a", lines, {}, as_of=AS_OF)["work_name"], "Lantern Harbor")


def make_artifact(path, labelled=False):
    """labelled: the artifact carries volumes.release_date_source / isbn13_source (2026-12-06), v_4 from DNB."""
    db = sqlite3.connect(path)
    db.executescript("""
        CREATE TABLE meta (key TEXT, value TEXT);
        CREATE TABLE series (gcd_series_id INTEGER, name TEXT, language TEXT, medium TEXT, publisher TEXT,
            status TEXT, volume_count INTEGER, dated_count INTEGER, anilist_id INTEGER, tome_id TEXT,
            tome_work_id TEXT, is_main INTEGER, is_omnibus INTEGER DEFAULT 0, author TEXT, year_began INTEGER,
            local_name TEXT, mal_id INTEGER);
        CREATE TABLE volumes (gcd_series_id INTEGER, volume_number INTEGER, release_date TEXT,
            release_date_raw TEXT, isbn13 TEXT, tome_id TEXT, title TEXT, page_count INTEGER, cover_url TEXT);
    """)
    db.executemany("INSERT INTO meta VALUES (?,?)", [("gcd_dump", "opentome-2026-12-05"),
                                                     ("generated_at", "2026-12-05T00:00:00Z"),
                                                     ("attribution", "x"), ("licence", "y")])
    db.executemany("INSERT INTO series (gcd_series_id, name, language, medium, publisher, status, volume_count,"
                   " dated_count, anilist_id, tome_id, tome_work_id, is_main) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", [
        (1, "Kantera Minato", "ja", "manga", "P", "ongoing", 3, 3, 5, "rl_j", "w_a", 1),
        (2, "Lantern Harbor", "en", "manga", "P", "ongoing", 1, 1, None, "rl_e", "w_a", 1),
        (3, "Lantern Harbor (novel)", "en", "light_novel", "P", "ongoing", 1, 0, None, "rl_n", "w_a", 1)])
    db.executemany("INSERT INTO volumes (gcd_series_id, volume_number, release_date, release_date_raw, isbn13,"
                   " tome_id) VALUES (?,?,?,?,?,?)", [
        (1, 1, "2024-01-05", "2024-01-05", "9780000000002", "v_1"), (1, 2, None, "2024-05", None, "v_2"),
        (1, 3, None, "2027-01", None, "v_3"), (2, 1, "2025-02-01", "2025-02-01", "9780000000019", "v_4"),
        (3, 1, None, "2027-03", None, "v_5")])
    if labelled:
        db.execute("ALTER TABLE volumes ADD COLUMN release_date_source TEXT")
        db.execute("ALTER TABLE volumes ADD COLUMN isbn13_source TEXT")
        db.execute("UPDATE volumes SET release_date_source='dnb', isbn13_source='dnb' WHERE tome_id='v_4'")
    db.commit()
    db.close()


class LoadTests(unittest.TestCase):
    def test_shared_cover_urls_dropped(self):
        # a cover link on more than one volume is another volume's or another work's picture: no cover beats it
        with tempfile.TemporaryDirectory() as tmp:
            art = os.path.join(tmp, "art.sqlite")
            make_artifact(art)
            db = sqlite3.connect(art)
            db.execute("UPDATE volumes SET cover_url=? WHERE tome_id IN ('v_1', 'v_4')", (OL % 7,))
            db.execute("UPDATE volumes SET cover_url=? WHERE tome_id='v_2'", (OL % 8,))
            db.commit()
            db.close()
            covers = {v["tome_id"]: v["cover"] for ln in B.load_works(art)["w_a"] for v in ln["volumes"]}
            self.assertEqual(covers, {"v_1": None, "v_2": OL % 8, "v_3": None, "v_4": None, "v_5": None})


class BuildTests(unittest.TestCase):
    def test_build_writes_site_pages(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = self._build(tmp)
            for rel in ("search/index.html", "search/works.json", "upcoming/index.html", "upcoming.xml",
                        "publishers/index.html", "publishers/p/index.html"):
                self.assertTrue(Path(out, rel).is_file(), rel)
            self.assertIn('href="../../publishers/p/"',
                          Path(out, "w", "w_a", "index.html").read_text(encoding="utf-8"))
            r = subprocess.run([sys.executable, os.path.join(HERE, "check_site.py"), out],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_build_writes_medium_pages(self):
        import xml.etree.ElementTree as ET
        with tempfile.TemporaryDirectory() as tmp:
            out = self._build(tmp)
            read = lambda rel: Path(out, rel).read_text(encoding="utf-8")
            for rel in ("browse/en-manga.html", "browse/en-light-novel.html", "upcoming/manga.html",
                        "upcoming/light-novel.html", "upcoming-manga.xml", "upcoming-light-novel.xml"):
                self.assertTrue(Path(out, rel).is_file(), rel)
            self.assertFalse(Path(out, "browse/ja-manga.html").exists())      # one medium: no slice
            self.assertIn('<a href="en-light-novel.html">Light novels 1</a>', read("browse/en.html"))
            self.assertIn('href="en-light-novel.html"', read("browse/index.html"))
            ln = read("browse/en-light-novel.html")
            self.assertIn('aria-current="page">Light novels 1</a>', ln)
            self.assertIn("Lantern Harbor (novel)", ln)
            self.assertNotIn(">Lantern Harbor</a>", ln)
            up = read("upcoming/light-novel.html")
            self.assertIn('<link rel="alternate" type="application/rss+xml"', up)
            self.assertIn('href="../upcoming-light-novel.xml"', up)
            self.assertIn("Lantern Harbor 1", up)
            self.assertNotIn("2027-01", up)
            feed = ET.fromstring(read("upcoming-light-novel.xml"))
            self.assertEqual(len(feed.findall("./channel/item")), 1)
            self.assertTrue(feed.find("./channel/{http://www.w3.org/2005/Atom}link").get("href")
                            .endswith("/upcoming-light-novel.xml"))
            self.assertIn('<h2>Light novels</h2>', read("publishers/p/index.html"))
            r = subprocess.run([sys.executable, os.path.join(HERE, "check_site.py"), out],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_browse_index_labels_each_medium_row(self):
        with tempfile.TemporaryDirectory() as tmp:
            index = Path(self._build(tmp), "browse", "index.html").read_text(encoding="utf-8")
            self.assertIn('<nav class="media" aria-label="English by medium">', index)
            self.assertNotIn('aria-label="Medium"', index)

    def test_merged_spelling_links_to_one_publisher_page(self):
        def digital(art):
            db = sqlite3.connect(art)
            db.execute("UPDATE series SET publisher='P (digital)' WHERE tome_id='rl_e'")
            db.commit()
            db.close()
        with tempfile.TemporaryDirectory() as tmp:
            out = self._build(tmp, tweak=digital)
            page = Path(out, "w", "w_a", "index.html").read_text(encoding="utf-8")
            self.assertIn(">P (digital)</a>", page)
            self.assertNotIn('href="../../publishers/p-', page)
            self.assertEqual(page.count('href="../../publishers/p/"'), 3)
            self.assertEqual(sorted(d.name for d in Path(out, "publishers").iterdir() if d.is_dir()), ["p"])
            self.assertIn("P (digital)", Path(out, "publishers", "p", "index.html").read_text(encoding="utf-8"))

    def test_nav_has_search_and_upcoming(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(self._build(tmp), "index.html").read_text(encoding="utf-8")
            nav = home[home.index('<nav class="site-nav"'):home.index("</nav>")]
            self.assertLess(nav.index('browse/"'), nav.index('search/"'))
            self.assertLess(nav.index('search/"'), nav.index('upcoming/"'))

    def _build(self, tmp, tweak=None, labelled=False):
        art = os.path.join(tmp, "art.sqlite")
        make_artifact(art, labelled=labelled)
        if tweak:
            tweak(art)
        man = os.path.join(tmp, "version.json")
        with open(man, "w") as f:
            json.dump({"gcd_dump": "opentome-2026-12-05", "sha256": "0" * 64, "size": 1}, f)
        out = os.path.join(tmp, "site")
        real = B.releases
        B.releases = lambda label: None
        try:
            B.build(art, man, out)
        finally:
            B.releases = real
        return out

    def test_retired_work_id_gets_a_page_that_redirects_to_its_successor(self):
        def tweak(art):
            db = sqlite3.connect(art)
            db.execute("CREATE TABLE id_redirect (old_tome_id TEXT, new_tome_id TEXT, entity TEXT, reason TEXT)")
            db.executemany("INSERT INTO id_redirect VALUES (?,?,?,?)", [
                ("w_old", "w_a", "work", "duplicate_merge"),     # retired into a present work: a page
                ("w_lost", "w_absent", "work", "correction"),    # its target is not in this build: none
                ("rl_old", "rl_j", "line", "duplicate_merge"),   # a line has no page of its own
                ("w_a", "w_old", "work", "correction")])         # stale row: w_a is a live work, untouched
            db.commit()
            db.close()
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(self._build(tmp, tweak))
            html = (out / "w" / "w_old" / "index.html").read_text(encoding="utf-8")
            self.assertIn('<meta http-equiv="refresh" content="0; url=../w_a/">', html)
            self.assertIn('<link rel="canonical" href="https://opentomedb.com/w/w_a/">', html)
            self.assertIn('<a href="../w_a/">', html)
            self.assertFalse((out / "w" / "w_lost").exists())
            self.assertFalse((out / "w" / "rl_old").exists())
            self.assertNotIn('http-equiv="refresh"', (out / "w" / "w_a" / "index.html").read_text(encoding="utf-8"))
            check = subprocess.run([sys.executable, os.path.join(HERE, "check_site.py"), str(out)],
                                   capture_output=True, text=True)
            self.assertEqual(check.returncode, 0, check.stdout)

    def test_build_without_a_redirect_table_writes_no_redirect_pages(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(self._build(tmp))
            self.assertEqual(sorted(p.name for p in (out / "w").iterdir()), ["w_a"])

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
            self.assertIn("<title>Lantern Harbor — volume release dates and ISBNs | OpenTomeDB</title>", page)
            self.assertIn('href="../w/w_a/"', Path(out, "browse", "en.html").read_text(encoding="utf-8"))
            r = subprocess.run([sys.executable, os.path.join(HERE, "check_site.py"), out],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


    def test_data_page_says_which_fields_carry_their_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(self._build(tmp, labelled=True))
            page = (out / "data" / "index.html").read_text(encoding="utf-8")
            self.assertIn("names the source of each volume's release date and ISBN", page)
            self.assertNotIn("does not carry that provenance per field", page)

    def test_data_page_of_a_file_without_the_columns_does_not_claim_them(self):
        # review 2026-12-06: the provenance sentence describes the file the site was built from
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(self._build(tmp))
            page = (out / "data" / "index.html").read_text(encoding="utf-8")
            self.assertIn("does not carry that provenance per field", page)
            self.assertNotIn("names the source of each volume's release date and ISBN", page)

    def test_dnb_is_not_described_as_unused(self):
        # review 2026-12-06: DNB has been read since the German round; its volumes are labelled dnb
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(self._build(tmp, labelled=True))
            for rel in ("index.html", "data/index.html"):
                self.assertNotIn("not yet wired", (out / rel).read_text(encoding="utf-8"), rel)

    def test_works_without_an_anilist_id_listed_with_a_csv(self):
        def tweak(art):
            db = sqlite3.connect(art)
            db.executemany("INSERT INTO series (gcd_series_id, name, language, medium, publisher, status, volume_count,"
                           " dated_count, anilist_id, tome_id, tome_work_id, is_main) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", [
                (4, "Kuro Files", "ja", "manga", "P", "ongoing", 1, 0, None, "rl_kj", "w_k", 1),
                (5, "Kuro Files", "fr", "manga", "P", "ongoing", 1, 0, None, "rl_kf", "w_k", 1)])
            db.commit(); db.close()
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(self._build(tmp, tweak))
            page = (out / "missing-anilist" / "index.html").read_text(encoding="utf-8")
            self.assertIn('<a href="../w/w_k/">Kuro Files</a>', page)
            self.assertNotIn("../w/w_a/", page)                      # one of its lines carries an id
            rows = list(csv.reader(io.StringIO((out / "missing-anilist" / "works.csv").read_text(encoding="utf-8"))))
            self.assertEqual(rows[0], ["work_id", "name", "markets", "editions", "url"])
            self.assertEqual(rows[1:], [["w_k", "Kuro Files", "Japanese; French", "2",
                                         "https://opentomedb.com/w/w_k/"]])
            self.assertIn('href="../missing-anilist/"', (out / "data" / "index.html").read_text(encoding="utf-8"))
            check = subprocess.run([sys.executable, os.path.join(HERE, "check_site.py"), str(out)],
                                   capture_output=True, text=True)
            self.assertEqual(check.returncode, 0, check.stdout)

    def test_csv_text_cells_cannot_start_a_spreadsheet_formula(self):
        self.assertEqual([B.csv_cell(v) for v in ("+Anima", "=HYPERLINK(1)", "-x", "@x", "\tx", "Kuro", "", 3)],
                         ["'+Anima", "'=HYPERLINK(1)", "'-x", "'@x", "'\tx", "Kuro", "", 3])

    def test_artifact_sources_read_from_the_columns_or_empty_without_them(self):
        with tempfile.TemporaryDirectory() as tmp:
            old, new = os.path.join(tmp, "old.sqlite"), os.path.join(tmp, "new.sqlite")
            make_artifact(old)
            make_artifact(new, labelled=True)
            self.assertEqual(B.artifact_sources(old), {})
            got = B.artifact_sources(new)
            self.assertEqual(got["v_4"], {"release_date": "dnb", "isbn13": "dnb"})
            self.assertEqual(got["v_1"], {"release_date": None, "isbn13": None})

    def test_live_build_labels_sources_from_the_artifact(self):
        with tempfile.TemporaryDirectory() as tmp:
            art = os.path.join(tmp, "art.sqlite")
            make_artifact(art, labelled=True)
            man = os.path.join(tmp, "version.json")
            with open(man, "w") as f:
                json.dump({"gcd_dump": "opentome-2026-12-05", "sha256": "0" * 64, "size": 1}, f)
            out = os.path.join(tmp, "site")
            real = B.releases
            B.releases = lambda label: None
            try:
                B.build(art, man, out)                     # no --sources: the pages.yml call
            finally:
                B.releases = real
            page = Path(out, "w", "w_a", "index.html").read_text(encoding="utf-8")
            self.assertIn("source: dnb", page)
            self.assertIn('class="source-note"', page)


REDIRECT = """CREATE TABLE id_redirect (old_tome_id TEXT, new_tome_id TEXT, entity TEXT, reason TEXT);
              INSERT INTO id_redirect VALUES ('w_old', 'w_a', 'work', 'duplicate_merge');"""
SITE = "https://opentomedb.com/"


class FindabilityTests(unittest.TestCase):
    """2026-12-07: what a search engine and a link preview read -- sitemap.xml, robots.txt, and on every page
    its own description, its address, and the card tags."""
    _build = BuildTests._build

    def _site(self, tmp):
        def tweak(art):
            db = sqlite3.connect(art)
            db.executescript(REDIRECT)
            db.execute("UPDATE series SET author='Mori Aki' WHERE tome_id='rl_j'")
            db.execute("UPDATE volumes SET cover_url=? WHERE tome_id='v_1'", (OL % 7,))
            db.commit()
            db.close()
        return Path(self._build(tmp, tweak))

    def test_sitemap_lists_every_page_once_and_no_redirect_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = self._site(tmp)
            text = (out / "sitemap.xml").read_text(encoding="utf-8")
            self.assertTrue(text.startswith('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns='
                                            '"http://www.sitemaps.org/schemas/sitemap/0.9">\n'), text[:120])
            import xml.dom.minidom
            xml.dom.minidom.parseString(text)                      # well-formed
            locs = re.findall(r"<url><loc>([^<]+)</loc></url>", text)
            self.assertEqual(len(locs), len(set(locs)))
            for want in ("", "w/w_a/", "browse/", "browse/en.html", "publishers/", "publishers/p/", "upcoming/",
                         "search/", "data/", "contribute/", "changelog/", "missing-anilist/"):
                self.assertIn(SITE + want, locs)
            self.assertNotIn(SITE + "w/w_old/", locs)               # a redirect page is not an address of its own
            pages = set()
            for f in out.rglob("*.html"):
                rel = f.relative_to(out).as_posix()
                pages.add(SITE + (rel[:-len("index.html")] if rel.endswith("index.html") else rel))
            self.assertEqual(set(locs), pages - {SITE + "w/w_old/"})

    def test_robots_allows_everything_and_names_the_sitemap(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual((self._site(tmp) / "robots.txt").read_text(encoding="utf-8"),
                             "User-agent: *\nAllow: /\n\nSitemap: https://opentomedb.com/sitemap.xml\n")

    def test_home_page_alone_carries_the_search_console_tag(self):
        """2026-12-08: Google Search Console proves who owns https://opentomedb.com/ by a tag in the home page's
        head. Dropping or changing it un-verifies the property; no other page needs it."""
        tag = '<meta name="google-site-verification" content="Bc1Qnz_J4IjIVUCTFG-NToaYhQ_AE21dWPlZHzPd5F0">'
        with tempfile.TemporaryDirectory() as tmp:
            out = self._site(tmp)
            home = (out / "index.html").read_text(encoding="utf-8")
            self.assertEqual(home[:home.index("</head>")].count(tag), 1)
            self.assertEqual(home.count("google-site-verification"), 1)
            others = [f for f in out.rglob("*.html") if f != out / "index.html"]
            self.assertGreater(len(others), 5)
            for f in others:
                self.assertNotIn("google-site-verification", f.read_text(encoding="utf-8"), f)

    def test_every_page_has_one_description_one_address_and_the_card_tags(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = self._site(tmp)
            for f in sorted(out.rglob("*.html")):
                html = f.read_text(encoding="utf-8")
                rel = f.relative_to(out).as_posix()
                desc = re.findall(r'<meta name="description" content="([^"]*)">', html)
                self.assertEqual(len(desc), 1, rel)
                self.assertTrue(desc[0].strip(), rel)
                self.assertNotIn(" -- ", desc[0], rel)
                canon = re.findall(r'<link rel="canonical" href="([^"]+)">', html)
                want = SITE + ("w/w_a/" if rel == "w/w_old/index.html" else
                               rel[:-len("index.html")] if rel.endswith("index.html") else rel)
                self.assertEqual(canon, [want], rel)
                title = re.findall(r"<title>([^<]*)</title>", html)[0]
                self.assertIn('<meta property="og:title" content="%s">' % title, html, rel)
                self.assertIn('<meta property="og:description" content="%s">' % desc[0], html, rel)
                self.assertIn('<meta property="og:url" content="%s">' % want, html, rel)
                self.assertIn('<meta property="og:site_name" content="OpenTomeDB">', html, rel)
                self.assertIn('<meta name="twitter:card" content="summary">', html, rel)

    def test_work_page_describes_the_work_from_catalogue_facts(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = self._site(tmp)
            html = (out / "w" / "w_a" / "index.html").read_text(encoding="utf-8")
            self.assertIn('<meta name="description" content="Lantern Harbor by Mori Aki: manga volume release dates '
                          'and ISBNs — Japanese 3, English 1. Plus 1 other edition.">', html)
            self.assertIn('<meta property="og:image" content="%s">' % B.cover_size(OL % 7, "L"), html)
            home = (out / "index.html").read_text(encoding="utf-8")
            self.assertIn('<meta name="description" content="%s">' % B.SITE_DESCRIPTION, home)
            self.assertNotIn("og:image", home)
            pub = (out / "publishers" / "p" / "index.html").read_text(encoding="utf-8")
            self.assertIn('<meta name="description" content="P: 3 editions and 5 volumes in the OpenTome catalogue '
                          '(Japanese, English).">', pub)

    def test_work_description_wording(self):
        ja = line("rl_j", "Kantera Minato", "ja", [1, 2, 3])
        self.assertEqual(B.work_description([ja], "Kantera Minato"),
                         "Kantera Minato: manga volume release dates and ISBNs — Japanese 3. "
                         "No English edition recorded.")
        fr = line("rl_f", "Le Port", "fr", [1, 2])
        box = line("rl_b", "Kantera Minato (box)", "ja", [1], is_main=0)
        nov = line("rl_n", "Kantera Minato (novel)", "ja", [1, 2], medium="light_novel")
        self.assertEqual(B.work_description([ja, fr, box, nov], "Kantera Minato"),
                         "Kantera Minato: manga volume release dates and ISBNs — Japanese 3, French 2. "
                         "Plus 2 other editions. No English edition recorded.")
        only = line("rl_k", "Dal", "ko", [1], medium="manhwa", is_main=0)      # no main line at all
        self.assertEqual(B.work_description([only], "Dal"),
                         "Dal: manhwa volume release dates and ISBNs — Korean 1. No English edition recorded.")

    def test_work_page_carries_its_facts_as_structured_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            html = (self._site(tmp) / "w" / "w_a" / "index.html").read_text(encoding="utf-8")
            blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
            self.assertEqual(len(blocks), 1)
            data = json.loads(blocks[0])
            self.assertEqual(data, {"@context": "https://schema.org", "@type": "BookSeries", "name": "Lantern Harbor",
                                    "url": SITE + "w/w_a/", "identifier": "w_a",
                                    "alternateName": ["Kantera Minato"],     # not the novel line's label
                                    "author": {"@type": "Person", "name": "Mori Aki"},
                                    "inLanguage": ["ja", "en"], "sameAs": ["https://anilist.co/manga/5"]})

    def test_structured_data_cannot_close_its_script(self):
        ln = line("rl_e", "A </script><b>", "en", [1])
        block = B.work_json_ld("w_a", [ln], "A </script><b>", SITE + "w/w_a/")
        self.assertEqual(block.count("</script>"), 1)
        self.assertTrue(block.endswith("</script>"))
        self.assertEqual(json.loads(block[len('<script type="application/ld+json">'):-len("</script>")])["name"],
                         "A </script><b>")
        # "<!--" followed by "<script" would keep the element open past its own end tag
        name = "A <!--<script>"
        block = B.work_json_ld("w_a", [line("rl_e", name, "en", [1])], name, SITE + "w/w_a/")
        inner = block[len('<script type="application/ld+json">'):-len("</script>")]
        self.assertNotIn("<", inner)
        self.assertEqual(json.loads(inner)["name"], name)

    def test_work_description_counts_every_edition_it_gives_no_number(self):
        ja = line("rl_j", "Kantera Minato", "ja", [1, 2, 3])
        fr = line("rl_f", "Le Port", "fr", [])                       # a translation with no numbered volume
        de = line("rl_d", "Der Hafen", "de", [1])
        box = line("rl_b", "Kantera Minato (box)", "ja", [1], is_main=0)
        self.assertEqual(B.work_description([ja, fr, de, box], "Kantera Minato"),
                         "Kantera Minato: manga volume release dates and ISBNs — Japanese 3, German 1. "
                         "Plus 2 other editions. No English edition recorded.")
        ja0 = line("rl_j0", "Kantera Minato", "ja", [])              # the original itself has none
        de2 = line("rl_d2", "Der Hafen", "de", [1, 2])
        self.assertEqual(B.work_description([ja0, de2], "Kantera Minato"),
                         "Kantera Minato: manga volume release dates and ISBNs — German 2. "
                         "Plus 1 other edition. No English edition recorded.")
        self.assertEqual(B.work_description([ja0, fr], "Kantera Minato"),
                         "Kantera Minato: manga volume release dates and ISBNs. 2 editions. "
                         "No English edition recorded.")
        en0 = line("rl_e0", "Lantern Harbor", "en", [])
        self.assertEqual(B.work_description([en0], "Lantern Harbor"),
                         "Lantern Harbor: manga volume release dates and ISBNs. 1 edition.")

    def test_work_description_one_count_per_language_and_english_anywhere(self):
        ja = line("rl_j", "Kantera Minato", "ja", [1, 2, 3])
        fr = line("rl_f", "Le Port", "fr", [1, 2])
        fr2 = line("rl_g", "Le Port (autre éditeur)", "fr", [1])     # a second main line of that language
        self.assertEqual(B.work_description([ja, fr, fr2], "Kantera Minato"),
                         "Kantera Minato: manga volume release dates and ISBNs — Japanese 3, French 2. "
                         "Plus 1 other edition. No English edition recorded.")
        omni = line("rl_o", "Lantern Harbor (omnibus)", "en", [1], is_main=0, is_omnibus=1)
        self.assertEqual(B.work_description([ja, omni], "Kantera Minato"),      # English exists, off the header
                         "Kantera Minato: manga volume release dates and ISBNs — Japanese 3. "
                         "Plus 1 other edition.")

    def test_work_description_without_a_medium(self):
        ja = line("rl_j", "Kantera Minato", "ja", [1, 2], medium=None)
        self.assertEqual(B.work_description([ja], "Kantera Minato"),
                         "Kantera Minato: volume release dates and ISBNs — Japanese 2. "
                         "No English edition recorded.")

    def test_head_values_are_escaped(self):
        meta = B.page_meta('A & "B" <1>', 'D & "E" <2>', SITE + "w/w_a/?x=1&y=2", image="https://c.example/?a=1&b=2")
        self.assertIn('<meta name="description" content="D &amp; &quot;E&quot; &lt;2&gt;">', meta)
        self.assertIn('<meta property="og:description" content="D &amp; &quot;E&quot; &lt;2&gt;">', meta)
        self.assertIn('<meta property="og:title" content="A &amp; &quot;B&quot; &lt;1&gt;">', meta)
        self.assertIn('<link rel="canonical" href="%sw/w_a/?x=1&amp;y=2">' % SITE, meta)
        self.assertIn('<meta property="og:url" content="%sw/w_a/?x=1&amp;y=2">' % SITE, meta)
        self.assertIn('<meta property="og:image" content="https://c.example/?a=1&amp;b=2">', meta)

    def test_structured_data_names_and_ids_come_from_the_original_and_its_translations(self):
        ja = line("rl_j", "Kantera Minato", "ja", [1, 2], anilist=5, mal=50, local_name="カンテラ港")
        en = line("rl_e", "Lantern Harbor", "en", [1])
        side = line("rl_s", "Lantern Harbor: Copper Wren", "en", [1], is_main=0, anilist=9, mal=90)
        ko = line("rl_k", "Lantern Harbor (novel)", "ko", [1], medium="light_novel")
        block = B.work_json_ld("w_a", [ja, en, side, ko], "Lantern Harbor", SITE + "w/w_a/")
        data = json.loads(block[len('<script type="application/ld+json">'):-len("</script>")])
        self.assertEqual(data["alternateName"], ["Kantera Minato", "カンテラ港"])    # no spin-off, no line label
        self.assertEqual(data["sameAs"], ["https://anilist.co/manga/5", "https://myanimelist.net/manga/50"])
        self.assertEqual(data["inLanguage"], ["ja", "en", "ko"])                   # every language with an edition


class WorkTitleTests(unittest.TestCase):
    """2026-12-07: a work's page is titled with the work's own title, not with an edition's label. Measured on the
    live catalogue that day: 234 of 5,062 works led with a line's name such as "X (English-language volume
    list)", in the page title, the description, the link preview and the structured data."""
    _build = BuildTests._build

    def test_split_label(self):
        self.assertEqual(B.split_label("Lantern Harbor (English-language volume list)"),
                         ("Lantern Harbor", "English-language volume list"))
        self.assertEqual(B.split_label("Lantern Harbor (Tankōbon edition (Wren Comics))"),
                         ("Lantern Harbor", "Tankōbon edition (Wren Comics)"))      # the whole last parenthesis
        for whole in ("Lantern Harbor", "Lantern (Harbor) Deluxe",      # none, or not at the end
                      "Harbor(s)",                                       # no space before it: part of the word
                      "(Lantern Harbor)",                                # nothing before it
                      "Lantern Harbor (Wren))", "Lantern Harbor Wren)",  # not a closed pair
                      "カンテラ港（上）",                                  # full-width: the title's own
                      "Lantern Harbor ()", ""):
            self.assertEqual(B.split_label(whole), (whole, ""), whole)

    def test_label_dropped_when_another_line_bears_the_title(self):
        lines = [line("rl_e", "Lantern Harbor (English-language volume list)", "en", [1]),
                 line("rl_f", "lantern harbor", "fr", [1])]
        self.assertEqual(B.work_name(lines), "Lantern Harbor")

    def test_label_dropped_when_two_lines_differ_only_by_their_label(self):
        lines = [line("rl_e", "Lantern Harbor (Black chapter)", "en", [1]),
                 line("rl_x", "Lantern Harbor (White chapter)", "en", [1], is_main=0)]
        self.assertEqual(B.work_name(lines), "Lantern Harbor")

    def test_one_label_on_every_line_is_not_two_labels(self):
        lines = [line("rl_e", "Lantern Harbor (Copper Wren)", "en", [1]),
                 line("rl_j", "Lantern Harbor (Copper Wren)", "ja", [1])]
        self.assertEqual(B.work_name(lines), "Lantern Harbor (Copper Wren)")

    def test_label_dropped_when_the_rest_is_an_official_title(self):
        ln = line("rl_e", "Lantern Harbor (Print)", "en", [1])
        self.assertEqual(B.work_name([ln]), "Lantern Harbor (Print)")       # nothing says so yet
        ln["titles"] = ["Kantera Minato", "LANTERN HARBOR"]
        self.assertEqual(B.work_name([ln]), "Lantern Harbor")

    def test_label_dropped_when_it_is_a_list_caption(self):
        for label in ("List of volumes and chapters", "Liste des tomes", "volumes 101–present",
                      "Omnibus edition", "English release", "Édition originale"):
            self.assertEqual(B.work_name([line("rl_e", "Lantern Harbor (%s)" % label, "en", [1])]),
                             "Lantern Harbor", label)

    def test_label_kept_when_nothing_says_the_rest_is_the_title(self):
        # an article's own qualifier, a title with a parenthesis, a part named in the label
        for name in ("Lantern Harbor (2012 manga)", "LH (Lantern Harbor)", "Lantern Harbor (Copper Wren)",
                     "Lantern Harbor (Japanese TV series)"):
            self.assertEqual(B.work_name([line("rl_e", name, "en", [1])]), name)

    def test_a_persons_list_keeps_its_label(self):
        # an author's article lists their books: "Mori Aki (Anthologies)" is not a series called "Mori Aki"
        ln = line("rl_e", "Mori Aki (Anthologies)", "en", [1])
        ln["titles"] = ["Mori Aki"]
        other = line("rl_x", "Mori Aki (Art books)", "en", [1], is_main=0)
        self.assertEqual(B.work_name([ln, other]), "Mori Aki (Anthologies)")
        # ... and whatever the label says, a name the catalogue knows as an author or a publisher is not a title
        for field in ("author", "publisher"):
            works = {"w_a": [line("rl_a", "Mori Aki (List of volumes)", "ja", [1])],
                     "w_b": [line("rl_b", "Copper Wren", "ja", [1], **{field: "mori aki"})]}
            B.name_works(works)
            self.assertEqual(B.work_name(works["w_a"]), "Mori Aki (List of volumes)", field)
            self.assertEqual(B.work_name(works["w_b"]), "Copper Wren")

    def test_label_kept_when_the_title_alone_is_another_works_name(self):
        works = {"w_a": [line("rl_a", "Lantern Harbor (volumes 101–present)", "ja", [1])],
                 "w_b": [line("rl_b", "Lantern Harbor", "ja", [1])],
                 "w_c": [line("rl_c", "Copper Wren (First edition)", "ja", [1])],
                 "w_d": [line("rl_d", "copper wren (Second edition)", "ja", [1])],
                 "w_e": [line("rl_e", "Paper Lantern (New edition)", "ja", [1])]}
        B.name_works(works)
        self.assertEqual({w: B.work_name(lines) for w, lines in works.items()},
                         {"w_a": "Lantern Harbor (volumes 101–present)", "w_b": "Lantern Harbor",
                          "w_c": "Copper Wren (First edition)", "w_d": "copper wren (Second edition)",
                          "w_e": "Paper Lantern"})

    def test_editions_show_the_label_not_the_title_twice(self):
        lines = [line("rl_e", "Lantern Harbor (English-language volume list)", "en", [1]),
                 line("rl_j", "Lantern Harbor (Japanese volume list)", "ja", [1]),
                 line("rl_s", "Lantern Harbor: Copper Wren", "en", [1], is_main=0)]
        body = B.work_body("w_a", lines, {}, as_of=AS_OF)
        self.assertEqual(body["work_name"], "Lantern Harbor")
        labels = re.findall(r'<li><a href="#[^"]*">([^<]*)</a>', body["editions"])
        self.assertEqual(labels, ["Japanese · manga · Pub — Japanese volume list",
                                  "English · manga · Pub — English-language volume list",
                                  "English · manga · Pub — Lantern Harbor: Copper Wren"])

    def test_structured_data_leaves_out_the_titles_own_labels(self):
        ja = line("rl_j", "Lantern Harbor (Japanese volume list)", "ja", [1], local_name="カンテラ港")
        en = line("rl_e", "Lantern Harbor (English-language volume list)", "en", [1])
        name = B.work_name([ja, en])
        block = B.work_json_ld("w_a", [ja, en], name, SITE + "w/w_a/")
        data = json.loads(block[len('<script type="application/ld+json">'):-len("</script>")])
        self.assertEqual((data["name"], data["alternateName"]), ("Lantern Harbor", ["カンテラ港"]))

    def test_search_finds_a_line_by_its_label_under_the_works_title(self):
        works = {"w_a": [line("rl_e", "Lantern Harbor (Black chapter)", "en", [1]),
                         line("rl_x", "Lantern Harbor (White chapter)", "en", [1], is_main=0),
                         line("rl_f", "Le Port", "fr", [1])]}
        B.name_works(works)
        row = B.search_index(works)[0]
        # the title's own labels are searched, not shown as the work's other names; another market's title is both
        self.assertEqual(row[1:3], ["Lantern Harbor", "Le Port"])
        self.assertEqual(row[5], "Lantern Harbor (Black chapter) / Lantern Harbor (White chapter)")

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_search_page_reads_the_search_only_names(self):
        works = {"w_a": [line("rl_e", "Lantern Harbor (Black chapter)", "en", [1]), line("rl_f", "Le Port", "fr", [1])],
                 "w_b": [line("rl_b", "Copper Wren", "en", [1], work="w_b")]}
        B.name_works(works)
        rows = B.search_index(works)
        for query in ("black chapter", "Lantern Harbor (Black chapter)", "le port", "lantern"):
            self.assertEqual(run_search(rows, query, facts=True), [["../w/w_a/", "manga · Le Port"]], query)
        self.assertEqual(run_search(rows, "manga"), [])              # the media are still not searched
        # an index written before the sixth column (a cached works.json) still searches
        self.assertEqual(run_search([r[:5] for r in rows], "le port"), ["../w/w_a/"])

    def test_label_dropped_when_another_line_bears_the_title_whatever_the_label(self):
        lines = [line("rl_e", "Lantern Harbor (Copper Wren)", "en", [1]), line("rl_f", "lantern harbor", "fr", [1])]
        self.assertEqual(B.work_name(lines), "Lantern Harbor")

    def test_label_dropped_when_two_lines_carry_two_labels_whatever_they_say(self):
        lines = [line("rl_e", "Lantern Harbor (Copper Wren)", "en", [1]),
                 line("rl_x", "Lantern Harbor (Paper Kite)", "en", [1], is_main=0)]
        self.assertEqual(B.work_name(lines), "Lantern Harbor")

    def test_a_persons_art_books_and_published_works_keep_their_label(self):
        for label in ("Art books", "Artbooks", "Art book", "Published works"):
            ln = line("rl_e", "Mori Aki (%s)" % label, "en", [1])
            ln["titles"] = ["Mori Aki"]
            self.assertEqual(B.work_name([ln]), "Mori Aki (%s)" % label, label)

    def test_name_guards_reach_the_built_site(self):
        def tweak(art):
            db = sqlite3.connect(art)
            db.executemany("INSERT INTO series (gcd_series_id, name, language, medium, publisher, status, volume_count,"
                           " dated_count, anilist_id, tome_id, tome_work_id, is_main, author) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", [
                (4, "Lantern Harbor (volumes 101–present)", "ja", "manga", "P", "ongoing", 1, 0, None, "rl_l", "w_l", 1, None),
                (5, "Mori Aki (List of volumes)", "ja", "manga", "P", "ongoing", 1, 0, None, "rl_m", "w_m", 1, None),
                (6, "Copper Wren", "ja", "manga", "P", "ongoing", 1, 0, None, "rl_c", "w_c", 1, "Mori Aki")])
            db.execute("INSERT INTO volumes (gcd_series_id, volume_number, release_date_raw, tome_id) VALUES (4, 101, '2027-02', 'v_l')")
            db.commit()
            db.close()
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(self._build(tmp, tweak))
            names = {r[0]: r[1] for r in json.loads((out / "search" / "works.json").read_text(encoding="utf-8"))}
            self.assertEqual(names["w_l"], "Lantern Harbor (volumes 101–present)")     # another work is "Lantern Harbor"
            self.assertEqual(names["w_m"], "Mori Aki (List of volumes)")               # an author's name is no title

    def test_every_other_page_uses_the_works_title(self):
        def tweak(art):
            db = sqlite3.connect(art)
            db.execute("UPDATE series SET name='Lantern Harbor (Japanese volume list)', anilist_id=NULL WHERE tome_id='rl_j'")
            db.execute("UPDATE series SET name='Lantern Harbor (English-language volume list)' WHERE tome_id='rl_e'")
            db.executescript(REDIRECT)
            db.commit()
            db.close()
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(self._build(tmp, tweak))
            read = lambda *parts: out.joinpath(*parts).read_text(encoding="utf-8")
            self.assertIn(">Lantern Harbor 3</a>", read("upcoming", "index.html"))
            self.assertIn("<title>Lantern Harbor 3 — ", read("upcoming.xml"))
            self.assertIn('<a href="../w/w_a/">Lantern Harbor</a>', read("missing-anilist", "index.html"))
            self.assertIn("w_a,Lantern Harbor,", read("missing-anilist", "works.csv"))
            self.assertIn("<title>OpenTomeDB — Lantern Harbor (moved)</title>", read("w", "w_old", "index.html"))
            # ... and a list of editions names the edition without a label that is only the list's caption
            self.assertNotIn("volume list)", read("upcoming.xml"))
            self.assertIn("<description>Lantern Harbor volume 3, ", read("upcoming.xml"))
            for page in (("browse", "en.html"), ("browse", "ja.html")):
                self.assertIn('<a href="../w/w_a/">Lantern Harbor</a>', read(*page), page)
                self.assertNotIn("volume list)", read(*page), page)
            pubs = "".join(p.read_text(encoding="utf-8") for p in (out / "publishers").glob("*/index.html"))
            self.assertIn(">Lantern Harbor</a>", pubs)
            self.assertNotIn("volume list)", pubs)

    def test_an_edition_keeps_a_label_that_names_it(self):
        works = {"w_a": [line("rl_j", "Lantern Harbor", "ja", [1]),
                         line("rl_n", "Lantern Harbor (New edition)", "ja", [1], is_main=0),
                         line("rl_e", "Lantern Harbor (English release)", "en", [1]),
                         line("rl_l", "Lantern Harbor (Liste des tomes et des chapitres)", "fr", [1]),
                         line("rl_o", "Lantern Harbor (Omnibus edition)", "fr", [1], is_main=0),
                         line("rl_s", "Lantern Harbor: Copper Wren", "en", [1], is_main=0),
                         line("rl_p", "Paper Lantern (List of volumes)", "en", [1], is_main=0)]}
        B.name_works(works)
        self.assertEqual({ln["tome_id"]: B.edition_name(ln) for ln in works["w_a"]},
                         {"rl_j": "Lantern Harbor", "rl_n": "Lantern Harbor (New edition)", "rl_e": "Lantern Harbor",
                          "rl_l": "Lantern Harbor", "rl_o": "Lantern Harbor (Omnibus edition)",
                          "rl_s": "Lantern Harbor: Copper Wren",
                          "rl_p": "Paper Lantern (List of volumes)"})      # not the work's title: left as it is

    def test_a_caption_stays_when_two_editions_of_a_market_would_read_alike(self):
        works = {"w_a": [line("rl_v", "Lantern Harbor (List of volumes)", "en", [1]),
                         line("rl_c", "Lantern Harbor (List of chapters)", "en", [1], is_main=0),
                         line("rl_n", "Lantern Harbor (List of volumes)", "en", [1], medium="light_novel", is_main=0),
                         line("rl_j", "Lantern Harbor (Japanese volumes)", "ja", [1]),
                         line("rl_k", "Lantern Harbor", "ja", [1], is_main=0)]}
        B.name_works(works)
        self.assertEqual({ln["tome_id"]: B.edition_name(ln) for ln in works["w_a"]},
                         {"rl_v": "Lantern Harbor (List of volumes)", "rl_c": "Lantern Harbor (List of chapters)",
                          "rl_n": "Lantern Harbor",                         # the only light novel edition in English
                          "rl_j": "Lantern Harbor (Japanese volumes)", "rl_k": "Lantern Harbor"})

    def test_an_edition_named_before_the_works_were_named_keeps_its_name(self):
        self.assertEqual(B.edition_name(line("rl_e", "Lantern Harbor (List of volumes)", "en", [1])),
                         "Lantern Harbor (List of volumes)")

    def test_official_titles_read_from_the_artifact(self):
        with tempfile.TemporaryDirectory() as tmp:
            art = os.path.join(tmp, "art.sqlite")
            make_artifact(art)
            db = sqlite3.connect(art)
            db.execute("UPDATE series SET name='Copper Wren (Print)', tome_work_id='w_b' WHERE gcd_series_id=3")
            db.commit()
            self.assertEqual(B.work_name(B.load_works(art)["w_b"]), "Copper Wren (Print)")   # no alias table
            db.executescript("""CREATE TABLE series_alias (gcd_series_id INTEGER, alias TEXT, language TEXT, kind TEXT);
                INSERT INTO series_alias VALUES (3, 'Copper Wren (Print)', NULL, 'line'), (3, 'Copper Wren', 'en', 'alias'),
                                                (3, 'Print', NULL, 'line');""")
            db.commit()
            self.assertEqual(B.work_name(B.load_works(art)["w_b"]), "Copper Wren (Print)")   # an alias is not a title
            db.execute("INSERT INTO series_alias VALUES (3, 'Der Zaunkönig', 'de', 'official'), (3, 'Copper Wren', 'en', 'official')")
            db.commit()
            db.close()
            works = B.load_works(art)
            self.assertEqual(B.work_name(works["w_b"]), "Copper Wren")
            self.assertEqual(B.work_name(works["w_a"]), "Lantern Harbor")

    def test_built_page_is_titled_with_the_works_title_everywhere(self):
        def tweak(art):
            db = sqlite3.connect(art)
            db.execute("UPDATE series SET name='Lantern Harbor (Japanese volume list)' WHERE tome_id='rl_j'")
            db.execute("UPDATE series SET name='Lantern Harbor (English-language volume list)' WHERE tome_id='rl_e'")
            db.commit()
            db.close()
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(self._build(tmp, tweak))
            html = (out / "w" / "w_a" / "index.html").read_text(encoding="utf-8")
            head = html[:html.index("</head>")]
            self.assertIn("<title>Lantern Harbor — volume release dates and ISBNs | OpenTomeDB</title>", head)
            self.assertIn('<meta name="description" content="Lantern Harbor: manga', head)
            self.assertIn('<meta property="og:title" content="Lantern Harbor — ', head)
            self.assertNotIn("volume list)", head)
            self.assertIn("<h1>Lantern Harbor</h1>", html)
            rows = json.loads((out / "search" / "works.json").read_text(encoding="utf-8"))
            self.assertEqual([r[1] for r in rows], ["Lantern Harbor"])
            self.assertNotIn("volume list)", rows[0][2])                                 # not shown under the title
            self.assertIn("Lantern Harbor (English-language volume list)", rows[0][5])   # still searchable


if __name__ == "__main__":
    unittest.main()
