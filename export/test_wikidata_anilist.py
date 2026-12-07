"""Tests for export/wikidata_anilist.py. Run: python3 export/test_wikidata_anilist.py (no network; invented data)."""
import csv
import http.client
import io
import json
import os
import sqlite3
import sys
import tempfile
import time
import unittest
import urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
_CACHES = tempfile.mkdtemp(prefix="opentome-wd-")
os.environ["ANILIST_OFFLINE"] = "1"
os.environ["WIKIDATA_OFFLINE"] = "1"
os.environ["ANILIST_CACHE"] = os.path.join(_CACHES, "anilist")
os.environ["WIKIDATA_CACHE"] = os.path.join(_CACHES, "wikidata")
import wikidata_anilist as W  # noqa: E402


def setUpModule():
    # Run alongside other suites (unittest discover), resolve_anilist may already be imported with another suite's
    # cache (export/private/fixtures, recorded answers): point it at this file's scratch cache while these tests run.
    global _RA_SAVED
    _RA_SAVED = (W.RA.CACHE, W.RA.OFFLINE)
    W.RA.CACHE, W.RA.OFFLINE = os.path.join(_CACHES, "anilist"), True


def tearDownModule():
    W.RA.CACHE, W.RA.OFFLINE = _RA_SAVED

WORK = {"id": "w_k", "titles": ["Kuro Files", "クロファイル"], "year": 2015}


def line(tid, name="Kuro Files", medium="manga", vols=10, main=1, pinned=False):
    return {"tome_id": tid, "name": name, "medium": medium, "volume_count": vols, "is_main": main,
            "anilist_id": None, "pinned": pinned}


def media(**kw):
    m = {"id": 900, "type": "MANGA", "format": "MANGA", "title": {"romaji": "Kuro Files", "english": None,
         "native": "クロファイル"}, "synonyms": [], "startDate": {"year": 2014}, "volumes": None}
    m.update(kw)
    return m


class Judge(unittest.TestCase):
    def j(self, lines, ids=(900,), m="default", taken=(), work=WORK):
        return W.judge(work, lines, list(ids), media() if m == "default" else m, set(taken))

    def test_all_rules_pass_binds_each_null_main_line(self):
        self.assertEqual(self.j([line("rl_ja"), line("rl_fr", "Kuro Files (fr)", vols=8)]),
                         [("rl_fr", 900, "bound"), ("rl_ja", 900, "bound")])

    def test_a_non_main_line_is_never_offered(self):
        self.assertEqual(self.j([line("rl_ja"), line("rl_side", "Kuro Files Side", main=0)]), [("rl_ja", 900, "bound")])

    def test_no_id_and_several_ids(self):
        self.assertEqual(self.j([line("rl_ja")], ids=()), [("rl_ja", None, "no-id")])
        self.assertEqual(self.j([line("rl_ja")], ids=(900, 901)), [("rl_ja", None, "several-ids")])

    def test_no_manga_entry_for_the_id(self):
        self.assertEqual(self.j([line("rl_ja")], m=None), [("rl_ja", None, "not-manga")])

    def test_format_one_shot_and_medium_mismatch(self):
        self.assertEqual(self.j([line("rl_ja")], m=media(format="ONE_SHOT")), [("rl_ja", None, "format")])
        self.assertEqual(self.j([line("rl_ja"), line("rl_ln", "Kuro Files", medium="light_novel", vols=3)]),
                         [("rl_ja", 900, "bound"), ("rl_ln", None, "format")])
        self.assertEqual(self.j([line("rl_ln", medium="light_novel")], m=media(format="NOVEL")), [("rl_ln", 900, "bound")])
        self.assertEqual(self.j([line("rl_art", medium="artbook")]), [("rl_art", None, "format")])

    def test_title_exact_after_normalizing_synonyms_count(self):
        other = {"id": "w_k", "titles": ["Kuro Quest"], "year": 2015}
        self.assertEqual(self.j([line("rl_ja", "Kuro Quest")], work=other), [("rl_ja", None, "title")])
        self.assertEqual(self.j([line("rl_ja", "Kuro Quest")], work=other, m=media(synonyms=["KURO-QUEST!"])),
                         [("rl_ja", 900, "bound")])
        self.assertEqual(self.j([line("rl_ja", "Kuro Quest")], work=other,
                                m=media(title={"romaji": "Kuro Quest 2", "english": None, "native": None})),
                         [("rl_ja", None, "title")])

    def test_a_wikipedia_disambiguator_is_not_part_of_the_title(self):
        other = {"id": "w_k", "titles": ["Kuro Files (2012 manga)"], "year": 2015}
        self.assertEqual(self.j([line("rl_ja", "Kuro Files (Kuro Sample manga)")], work=other), [("rl_ja", 900, "bound")])
        self.assertEqual(self.j([line("rl_ja", "Kuro Files (novel series)")], work=other), [("rl_ja", 900, "bound")])
        # an edition's own qualifier is not a disambiguator
        anth = {"id": "w_k", "titles": ["Kuro Files (Anthologies)"], "year": 2015}
        self.assertEqual(self.j([line("rl_en", "Kuro Files (Anthologies)")], work=anth), [("rl_en", None, "title")])

    def test_hepburn_long_vowels_match_anilist_romaji(self):
        other = {"id": "w_k", "titles": ["Kuro Shōnen Gunjū"], "year": 2015}
        m = media(title={"romaji": "Kuro Shounen Gunjuu", "english": None, "native": None})
        self.assertEqual(self.j([line("rl_ja", "Kuro Shōnen Gunjū")], work=other, m=m), [("rl_ja", 900, "bound")])
        m2 = media(title={"romaji": "Kuro Shonen Gunju", "english": None, "native": None})   # a plain-o spelling too
        self.assertEqual(self.j([line("rl_ja", "Kuro Shōnen Gunjū")], work=other, m=m2), [("rl_ja", 900, "bound")])

    def test_the_lines_own_name_is_a_witness(self):
        other = {"id": "w_k", "titles": ["Kuro Gamble"], "year": 2015}
        self.assertEqual(self.j([line("rl_ja", "Kuro Files")], work=other), [("rl_ja", 900, "bound")])

    def test_year_within_one(self):
        self.assertEqual(self.j([line("rl_ja")], m=media(startDate={"year": 2016})), [("rl_ja", 900, "bound")])
        self.assertEqual(self.j([line("rl_ja")], m=media(startDate={"year": 2012})), [("rl_ja", None, "year")])
        self.assertEqual(self.j([line("rl_ja")], m=media(startDate={"year": None})), [("rl_ja", None, "year")])
        self.assertEqual(self.j([line("rl_ja")], work=dict(WORK, year=None)), [("rl_ja", None, "year")])

    def test_volumes_equal_the_largest_main_line_of_the_format(self):
        lines = [line("rl_ja", vols=9), line("rl_fr", "Kuro Files (fr)", vols=7)]
        self.assertEqual(self.j(lines, m=media(volumes=10)), [("rl_fr", None, "volumes"), ("rl_ja", None, "volumes")])
        self.assertEqual(self.j(lines, m=media(volumes=9)), [("rl_fr", 900, "bound"), ("rl_ja", 900, "bound")])
        # a light-novel line's count does not decide a MANGA entry
        self.assertEqual(self.j(lines + [line("rl_ln", medium="light_novel", vols=12)], m=media(volumes=9)),
                         [("rl_fr", 900, "bound"), ("rl_ja", 900, "bound"), ("rl_ln", None, "format")])

    def test_taken_and_pinned(self):
        self.assertEqual(self.j([line("rl_ja")], taken={900}), [("rl_ja", None, "taken")])
        self.assertEqual(self.j([line("rl_ja", pinned=True), line("rl_fr", "Kuro Files (fr)", vols=8)]),
                         [("rl_fr", 900, "bound"), ("rl_ja", None, "pinned")])



def statement(value, rank="normal"):
    return {"mainsnak": {"datavalue": {"value": str(value)}}, "rank": rank}


class Parse(unittest.TestCase):
    def test_entities_keyed_by_the_asked_title(self):
        resp = {"entities": {
            "Q1": {"id": "Q1", "sitelinks": {"enwiki": {"title": "Kuro Files"}},
                   "claims": {"P8731": [statement(900)]}},
            "Q2": {"id": "Q2", "sitelinks": {"enwiki": {"title": "Kuro Gamble"}},
                   "claims": {"P8731": [statement(901, "deprecated"), statement(902)]}},
            "Q3": {"id": "Q3", "sitelinks": {"enwiki": {"title": "Kuro Quest (manga)"}}, "claims": {}},
            "-1": {"site": "enwiki", "title": "Kuro Sample", "missing": ""}}}
        got = W.parse_entities(resp, "enwiki", ["Kuro Files", "Kuro Gamble", "Kuro Quest", "Kuro Sample"])
        self.assertEqual(got["Kuro Files"], {"qid": "Q1", "p8731": [["900", "normal"]]})
        self.assertEqual(got["Kuro Gamble"]["p8731"], [["901", "deprecated"], ["902", "normal"]])
        self.assertEqual(got["Kuro Sample"], {"qid": None, "p8731": []})
        self.assertNotIn("Kuro Quest", got)                 # a redirect we cannot map: never guessed

    def test_live_ids_drop_deprecated_and_non_numbers(self):
        self.assertEqual(W.live_ids([["901", "deprecated"], ["902", "normal"], ["x", "normal"]]), [902])
        self.assertEqual(W.live_ids([["5", "preferred"], ["6", "normal"]]), [5, 6])

    def test_article_title_from_url(self):
        self.assertEqual(W.article("https://en.wikipedia.org/wiki/Kuro_Files_(manga)"), ("enwiki", "Kuro Files (manga)"))
        self.assertEqual(W.article("https://fr.wikipedia.org/wiki/D%C3%A9tective_Kuro"), ("frwiki", "Détective Kuro"))
        self.assertIsNone(W.article("https://example.org/x"))


def seed_wikidata(site, title, qid, values):
    W._wd_put(site, title, {"qid": qid, "p8731": values})


def seed_media(aid, title, year, fmt="MANGA", volumes=None):
    W._media_put(aid, {"id": aid, "type": "MANGA", "format": fmt, "title": {"romaji": title, "english": None,
                 "native": None}, "synonyms": [], "startDate": {"year": year}, "volumes": volumes})


class Unreachable(unittest.TestCase):
    """Review 2026-12-06: every cached answer expires together at 28 days; a refresh that fails must not drop the
    ids those answers gave, and a network error is retried like a 429."""

    def setUp(self):
        self.saved = (W.WD_OFFLINE, W._wd_request, W.MIN_INTERVAL, time.sleep, W.urllib.request.urlopen)
        W.WD_OFFLINE, W.MIN_INTERVAL = False, 0
        time.sleep = lambda s: None

    def tearDown(self):
        W.WD_OFFLINE, W._wd_request, W.MIN_INTERVAL, time.sleep, W.urllib.request.urlopen = self.saved

    def test_an_expired_answer_is_used_when_wikidata_cannot_be_reached(self):
        seed_wikidata("enwiki", "Kuro Old", "Q9", [["990", "normal"]])
        path = W._wd_path("enwiki", "Kuro Old")
        c = json.load(open(path, encoding="utf8"))
        c["fetched"] = time.time() - 40 * 86400
        json.dump(c, open(path, "w", encoding="utf8"))

        def down(site, titles):
            raise urllib.error.URLError("down")
        W._wd_request = down
        found, unfetched = W.fetch_items([("enwiki", "Kuro Old"), ("enwiki", "Kuro Never")])
        self.assertEqual(found.get(("enwiki", "Kuro Old")), {"qid": "Q9", "p8731": [["990", "normal"]]})
        self.assertEqual(unfetched, {("enwiki", "Kuro Never")})

    def test_a_lagged_query_service_does_not_block_a_read(self):
        # CI 2026-12-06: with maxlag=5 every read was refused ("Waiting for wdqs1011: 409 seconds lagged"); the query
        # service's lag counts toward maxlag on Wikidata, and maxlag is for edits, not ~9 cached reads a month.
        class Resp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def wikidata(req, timeout=None):
            if "maxlag=" in req.full_url:
                return Resp(b'{"error": {"code": "maxlag", "info": "Waiting for wdqs1011: 409 seconds lagged."}}')
            return Resp(b'{"entities": {}}')
        W.urllib.request.urlopen = wikidata
        self.assertEqual(W._wd_request("enwiki", ["Kuro Files"]), {"entities": {}})

    def test_a_network_error_is_retried(self):
        calls = []

        class Resp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def flaky(req, timeout=None):
            calls.append(1)
            if len(calls) == 1:
                raise urllib.error.URLError("connection reset")
            if len(calls) == 2:
                raise http.client.IncompleteRead(b"{")
            return Resp(b'{"entities": {}}')
        W.urllib.request.urlopen = flaky
        self.assertEqual(W._wd_request("enwiki", ["Kuro Files"]), {"entities": {}})
        self.assertEqual(len(calls), 3)

    def test_a_title_answered_under_another_name_is_cached(self):
        # review 2026-12-06: such a title has no item for us (never guessed), but it was re-asked every build and,
        # with Wikidata down, counted as never answered
        W._wd_request = lambda site, titles: {"entities": {"Q5": {"id": "Q5", "claims": {},
                                                                  "sitelinks": {"enwiki": {"title": "Kuro Renamed"}}}}}
        none = {"qid": None, "p8731": []}
        self.assertEqual(W.fetch_items([("enwiki", "Kuro renamed")])[0], {("enwiki", "Kuro renamed"): none})

        def down(site, titles):
            raise urllib.error.URLError("down")
        W._wd_request = down
        self.assertEqual(W.fetch_items([("enwiki", "Kuro renamed")]), ({("enwiki", "Kuro renamed"): none}, set()))


class Fetch(unittest.TestCase):
    """Review 2026-12-06: AniList's answer for a batch of ids. An id a clean answer leaves out has no MANGA entry and
    is cached as such for good. An answer that carries errors is used for this build only: an entry in it may have
    a field the error nulled, and the cache is permanent; an id it leaves out is unknown, so not bound either."""

    def setUp(self):
        self.saved = (W.RA.OFFLINE, W.RA._post)
        W.RA.OFFLINE = False

    def tearDown(self):
        W.RA.OFFLINE, W.RA._post = self.saved

    def answer(self, body):
        W.RA._post = lambda b, retries=4: body

    def page(self, entries, errors=None):
        body = {"data": {"Page": {"media": entries}}}
        if errors:
            body["errors"] = [{"message": errors}]
        return body

    def test_a_clean_answer_caches_every_asked_id(self):
        self.answer(self.page([media(id=910)]))
        found, unfetched = W.fetch_media([910, 911])
        self.assertEqual((found[910]["id"], found[911], unfetched), (910, None, set()))
        self.assertEqual(W._media_get(911), {"media": None})

    def test_a_partly_failed_answer_is_used_for_this_build_only(self):
        self.answer(self.page([media(id=920)], errors="Internal Server Error"))
        found, unfetched = W.fetch_media([920, 921])
        self.assertEqual((list(found), unfetched), ([920], {921}))
        self.assertEqual((W._media_get(920), W._media_get(921)), (None, None))
        W.RA.OFFLINE = True
        with self.assertRaises(W.RA.OfflineMiss):
            W.fetch_media([920])

    def test_a_null_entry_in_a_partly_failed_answer_is_skipped(self):
        # GraphQL nulls a list item whose non-null field failed; it used to raise TypeError and stop the build
        self.answer(self.page([None, media(id=940)], errors="Internal Server Error"))
        found, unfetched = W.fetch_media([940, 941])
        self.assertEqual((list(found), unfetched), ([940], {941}))

    def test_an_answer_with_errors_and_a_null_page_caches_nothing(self):
        self.answer({"data": {"Page": None}, "errors": [{"message": "Internal Server Error"}]})
        self.assertEqual(W.fetch_media([950, 951]), ({}, {950, 951}))
        self.assertIsNone(W._media_get(950))

    def test_an_error_only_answer_caches_nothing(self):
        self.answer({"data": None, "errors": [{"message": "Too Many Requests"}]})
        self.assertEqual(W.fetch_media([930, 931]), ({}, {930, 931}))
        self.assertIsNone(W._media_get(930))


class Run(unittest.TestCase):
    WORKS = [("w_a", "Kuro Files", 2015, "Kuro_Files"), ("w_b", "Kuro Gamble", None, "Kuro_Gamble"),
             ("w_c", "Kuro Quest", 2015, "Kuro_Quest"), ("w_d", "Kuro Sample", 2015, "Kuro_Sample"),
             ("w_e", "Kuro Bound", 2015, "Kuro_Bound")]
    LINES = [  # tome_id, work, name, language, medium, vols, is_main, anilist_id
        ("rl_a_ja", "w_a", "Kuro Files", "ja", "manga", 10, 1, None),
        ("rl_a_fr", "w_a", "Kuro Files", "fr", "manga", 6, 1, None),
        ("rl_a_side", "w_a", "Kuro Files Side", "ja", "manga", 2, 0, None),
        ("rl_a_pin", "w_a", "Kuro Files", "de", "manga", 4, 1, None),
        ("rl_b", "w_b", "Kuro Gamble", "ja", "manga", 5, 1, None),
        ("rl_c", "w_c", "Kuro Quest", "ja", "manga", 5, 1, None),
        ("rl_d", "w_d", "Kuro Sample", "ja", "manga", 5, 1, None),
        ("rl_e1", "w_e", "Kuro Bound", "ja", "manga", 5, 1, 700),
        ("rl_e2", "w_e", "Kuro Bound", "en", "manga", 5, 1, None)]

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.art = os.path.join(self.tmp.name, "manga-metadata.sqlite")
        self.pipe = os.path.join(self.tmp.name, "opentome.db")
        a = sqlite3.connect(self.art)
        a.executescript("""CREATE TABLE series (gcd_series_id INTEGER, tome_id TEXT, tome_work_id TEXT, name TEXT,
                             language TEXT, medium TEXT, volume_count INTEGER, is_main INTEGER, anilist_id INTEGER);
                           CREATE TABLE volumes (gcd_series_id INTEGER, release_date TEXT, release_date_raw TEXT);
                           CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);""")
        for i, (t, w, n, lang, med, v, main, aid) in enumerate(self.LINES):
            a.execute("INSERT INTO series VALUES (?,?,?,?,?,?,?,?,?)", (i, t, w, n, lang, med, v, main, aid))
        a.execute("INSERT INTO volumes VALUES (4, NULL, '2019-03')")          # w_b's only date: its start year
        a.commit(); a.close()
        p = sqlite3.connect(self.pipe)
        p.executescript(open(os.path.join(ROOT, "schema", "schema.sql"), encoding="utf8").read())
        for w, title, year, slug in self.WORKS:
            p.execute("INSERT INTO work(id,primary_title,year_started,created_at,updated_at) VALUES(?,?,?,'x','x')",
                      (w, title, year))
            p.execute("""INSERT INTO claim(entity,entity_id,field,value,source,source_url,licence,retrieved_at)
                         VALUES('work',?,'first','x','wikipedia',?,'facts_only','x')""",
                      (w, "https://en.wikipedia.org/wiki/" + slug))
        p.commit(); p.close()
        seed_wikidata("enwiki", "Kuro Files", "Q1", [["900", "normal"]])
        seed_wikidata("enwiki", "Kuro Gamble", "Q2", [["901", "deprecated"], ["902", "normal"]])
        seed_wikidata("enwiki", "Kuro Quest", "Q3", [["903", "normal"]])
        seed_wikidata("enwiki", "Kuro Sample", "Q4", [["903", "normal"]])
        seed_media(900, "Kuro Files", 2014)
        seed_media(902, "Kuro Gamble", 2018)
        seed_media(903, "Kuro Quest", 2015)
        self.real_pins, W.unbind_pins = W.unbind_pins, lambda: {"rl_a_pin"}

    def tearDown(self):
        W.unbind_pins = self.real_pins
        self.tmp.cleanup()

    def ids(self):
        a = sqlite3.connect(self.art)
        try:
            return dict(a.execute("SELECT tome_id, anilist_id FROM series"))
        finally:
            a.close()

    def report(self):
        with open(os.path.join(self.tmp.name, "wikidata-anilist.tsv"), encoding="utf8") as f:
            return {r["tome_id"]: r["verdict"] for r in csv.DictReader(f, delimiter="\t")}

    def test_binds_only_passing_null_main_lines_and_records_the_source(self):
        before = self.ids()
        counts = W.run(self.art, self.pipe)
        after = self.ids()
        self.assertEqual({t for t in after if after[t] != before[t]}, {"rl_a_ja", "rl_a_fr", "rl_b"})
        self.assertEqual((after["rl_a_ja"], after["rl_a_fr"], after["rl_b"]), (900, 900, 902))
        self.assertEqual(after["rl_e1"], 700)
        a = sqlite3.connect(self.art)
        meta = json.loads(a.execute("SELECT value FROM meta WHERE key='anilist_wikidata'").fetchone()[0])
        a.close()
        self.assertEqual(meta, {"rl_a_fr": "Q1", "rl_a_ja": "Q1", "rl_b": "Q2"})
        self.assertEqual(self.report(), {"rl_a_ja": "bound", "rl_a_fr": "bound", "rl_a_pin": "pinned",
                                         "rl_b": "bound", "rl_c": "taken", "rl_d": "taken"})
        self.assertEqual(counts["bound"], 3)

    def test_while_a_lookup_failed_only_the_last_releases_ids_bind(self):
        # review 2026-12-06: w_c and w_d both offer 903 (neither binds); with w_d's answer missing, w_c must not
        # take 903 on partial data. While anything is unanswered, a line binds only the id the last release had.
        os.remove(W._wd_path("enwiki", "Kuro Sample"))
        saved = (W.WD_OFFLINE, W._wd_request)

        def down(site, titles):
            raise urllib.error.URLError("down")
        W.WD_OFFLINE, W._wd_request = False, down
        try:
            before = self.ids()
            W.run(self.art, self.pipe)
            self.assertEqual(self.ids(), before)
            self.assertEqual(self.report(), {"rl_a_ja": "partial", "rl_a_fr": "partial", "rl_a_pin": "pinned",
                                             "rl_b": "partial", "rl_c": "partial", "rl_d": "unfetched"})
            carry = os.path.join(self.tmp.name, "carry.sqlite")
            c = sqlite3.connect(carry)
            c.execute("CREATE TABLE series (tome_id TEXT, anilist_id INTEGER)")
            c.executemany("INSERT INTO series VALUES (?,?)", [("rl_c", 903), ("rl_a_ja", 900), ("rl_b", 555)])
            c.commit(); c.close()
            W.run(self.art, self.pipe, carry=carry)
            after = self.ids()
            self.assertEqual({t for t in after if after[t] != before[t]}, {"rl_a_ja", "rl_c"})
            self.assertEqual((after["rl_a_ja"], after["rl_c"]), (900, 903))
        finally:
            W.WD_OFFLINE, W._wd_request = saved

    def add_lines(self, *lines):
        a = sqlite3.connect(self.art)
        for i, (t, w, n, lang, med, v, main, aid) in enumerate(lines, start=100):
            a.execute("INSERT INTO series VALUES (?,?,?,?,?,?,?,?,?)", (i, t, w, n, lang, med, v, main, aid))
        a.commit(); a.close()

    def add_work(self, w, title, year, slug):
        p = sqlite3.connect(self.pipe)
        p.execute("INSERT INTO work(id,primary_title,year_started,created_at,updated_at) VALUES(?,?,?,'x','x')",
                  (w, title, year))
        p.execute("""INSERT INTO claim(entity,entity_id,field,value,source,source_url,licence,retrieved_at)
                     VALUES('work',?,'first','x','wikipedia',?,'facts_only','x')""",
                  (w, "https://en.wikipedia.org/wiki/" + slug))
        p.commit(); p.close()

    # review 2026-12-06: test_artifact fails the build on a non-English line whose id no English line of its work
    # and medium family carries; this stage starts from works with no id anywhere, so it holds those binds instead
    def test_a_non_english_bind_waits_for_the_english_line(self):
        self.add_lines(("rl_a_en", "w_a", "Kuro Files", "en", "manga", 9, 1, None))
        W.unbind_pins = lambda: {"rl_a_pin", "rl_a_en"}
        before = self.ids()
        W.run(self.art, self.pipe)
        self.assertEqual({t: self.ids()[t] for t in ("rl_a_en", "rl_a_ja", "rl_a_fr")},
                         {t: before[t] for t in ("rl_a_en", "rl_a_ja", "rl_a_fr")})
        r = self.report()
        self.assertEqual((r["rl_a_en"], r["rl_a_ja"], r["rl_a_fr"]), ("pinned", "english", "english"))

    def test_an_english_line_of_the_other_family_does_not_hold(self):
        self.add_lines(("rl_a_en_ln", "w_a", "Kuro Files", "en", "light_novel", 3, 1, None))
        W.run(self.art, self.pipe)
        r = self.report()
        self.assertEqual((r["rl_a_en_ln"], r["rl_a_ja"], r["rl_a_fr"]), ("format", "bound", "bound"))
        self.assertEqual((self.ids()["rl_a_ja"], self.ids()["rl_a_fr"]), (900, 900))

    def test_an_english_non_main_line_holds_too(self):
        self.add_lines(("rl_a_en_side", "w_a", "Kuro Files Side", "en", "manga", 2, 0, None))
        W.run(self.art, self.pipe)
        r = self.report()
        self.assertEqual((r["rl_a_ja"], r["rl_a_fr"]), ("english", "english"))
        self.assertIsNone(self.ids()["rl_a_ja"])

    def test_the_hold_reads_the_lines_after_the_partial_rule(self):
        # the English line would bind but the last release did not have it, so it ends empty: the others wait
        self.add_lines(("rl_a_en", "w_a", "Kuro Files", "en", "manga", 9, 1, None))
        os.remove(W._wd_path("enwiki", "Kuro Sample"))
        carry = os.path.join(self.tmp.name, "carry.sqlite")
        c = sqlite3.connect(carry)
        c.execute("CREATE TABLE series (tome_id TEXT, anilist_id INTEGER)")
        c.executemany("INSERT INTO series VALUES (?,?)", [("rl_a_ja", 900), ("rl_a_fr", 900)])
        c.commit(); c.close()
        saved = (W.WD_OFFLINE, W._wd_request)

        def down(site, titles):
            raise urllib.error.URLError("down")
        W.WD_OFFLINE, W._wd_request = False, down
        try:
            W.run(self.art, self.pipe, carry=carry)
        finally:
            W.WD_OFFLINE, W._wd_request = saved
        r = self.report()
        self.assertEqual((r["rl_a_en"], r["rl_a_ja"], r["rl_a_fr"]), ("partial", "english", "english"))
        self.assertIsNone(self.ids()["rl_a_ja"])

    def test_an_id_on_a_two_id_item_counts_as_offered(self):
        # review 2026-12-06: an item listing 904 and 905 offers 904 too, so another work's lone 904 is not free
        self.add_work("w_f", "Kuro Twin", 2015, "Kuro_Twin")
        self.add_work("w_g", "Kuro Single", 2015, "Kuro_Single")
        self.add_lines(("rl_f", "w_f", "Kuro Twin", "ja", "manga", 5, 1, None),
                       ("rl_g", "w_g", "Kuro Single", "ja", "manga", 5, 1, None))
        seed_wikidata("enwiki", "Kuro Twin", "Q6", [["904", "normal"], ["905", "normal"]])
        seed_wikidata("enwiki", "Kuro Single", "Q7", [["904", "normal"]])
        seed_media(904, "Kuro Single", 2015)
        W.run(self.art, self.pipe)
        r = self.report()
        self.assertEqual((r["rl_f"], r["rl_g"]), ("several-ids", "taken"))
        self.assertIsNone(self.ids()["rl_g"])

    def test_dry_run_writes_the_report_only(self):
        before = self.ids()
        W.run(self.art, self.pipe, dry_run=True)
        self.assertEqual(self.ids(), before)
        a = sqlite3.connect(self.art)
        self.assertIsNone(a.execute("SELECT value FROM meta WHERE key='anilist_wikidata'").fetchone())
        a.close()
        self.assertEqual(self.report()["rl_a_ja"], "bound")

if __name__ == "__main__":
    unittest.main()
