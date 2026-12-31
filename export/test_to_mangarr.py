#!/usr/bin/env python3
"""Unit tests for export/to_mangarr.py's pure functions -- no database, no network.
Run: python3 export/test_to_mangarr.py
"""
import datetime
import contextlib, io, json, os, re, shutil, sqlite3, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tier2"))
sys.path.insert(0, os.path.join(ROOT, "schema"))
sys.path.insert(0, os.path.join(ROOT, "tier0"))
from to_mangarr import title_for_export, pick_origin, origin_markets, export, local_title, local_name_for, pick_cover, prefix_run, pick_chapters
import corrections as corr

FAILS = []


def eq(label, got, want):
    ok = got == want
    print(("  ok   " if ok else "  FAIL ") + label + ("" if ok else f"  got={got!r} want={want!r}"))
    if not ok:
        FAILS.append(label)


def run():
    # ---- title_for_export: redundancy (2026-09-23 follow-up) --------------
    # A LicensedTitle like "Mushoku Tensei: Jobless Reincarnation (Light Novel)
    # Vol. 14" survived the old redundancy check: the bracketed qualifier
    # between the name and the number wasn't in _REDUNDANT_SUFFIX's shape.
    NAME = "Mushoku Tensei: Jobless Reincarnation"
    TITLE = NAME + " (Light Novel) Vol. 14"
    eq("bracketed qualifier + 'Vol.' + number is now redundant",
       title_for_export(TITLE, NAME, True), None)
    eq("bracketed qualifier + bare number is now redundant",
       title_for_export(NAME + " (Light Novel) 14", NAME, True), None)
    eq("a real subtitle after the bracket still survives (not just digits)",
       title_for_export(NAME + " (Light Novel): A Real Subtitle", NAME, True),
       NAME + " (Light Novel): A Real Subtitle")

    # ---- regressions: unaffected by the widened suffix ---------------------
    eq("plain redundant name+number (pre-existing behaviour)",
       title_for_export("X 5", "X", True), None)
    eq("prefix lead-in still strips (a different regex, _PREFIX_LEAD_IN)",
       title_for_export("Sword Art Online 1: Aincrad", "Sword Art Online", True), "Aincrad")
    eq("a real subtitle with no bracket still survives",
       title_for_export("Sword Art Online: Aincrad", "Sword Art Online", True),
       "Sword Art Online: Aincrad")
    eq("trusted titles still round-trip verbatim, redundant shape or not",
       title_for_export(TITLE, NAME, True, trusted=True), TITLE)
    eq("markup is still refused regardless of trusted",
       title_for_export("{{x}}", NAME, True, trusted=True), None)
    eq("number-only is still refused regardless of trusted",
       title_for_export("14", NAME, True, trusted=True), None)

    # ---- pick_origin (2026-09-23 follow-up: lifted from a closure inside
    # export() to module level, so it's independently testable and a
    # corrections-driven medium override can be exercised without a database).
    # Denma's real dates (build/opentome.db, 2026-09-22): JP's main line shipped
    # 2008-10-14, KR's 2015-01-20 (a late collected edition of an ongoing web
    # serialization). Tagged plain 'manga' upstream, Denma has no medium hint, so
    # step 2 (earliest date) picks JP -- the accepted, documented defect
    # (HANDOFF.md 2026-09-21). A corrections/lines.json medium override that
    # retags Denma's lines 'manhwa' routes it through step 1 instead.
    DENMA_MARKETS = {"JP", "KR"}
    DENMA_DATES = {"JP": "2008-10-14", "KR": "2015-01-20"}
    eq("Denma (medium 'manga', no hint): JP wins on date -- the accepted defect",
       pick_origin("manga", DENMA_MARKETS, DENMA_DATES), "JP")
    eq("Denma retagged 'manhwa' (medium override applied): KR wins on the hint",
       pick_origin("manhwa", DENMA_MARKETS, DENMA_DATES), "KR")
    eq("manhwa hint wins even when the JP date is earlier",
       pick_origin("manhwa", {"JP", "KR"}, {"JP": "2000-01-01", "KR": "2015-01-20"}), "KR")
    eq("manhua hint prefers CN over TW", pick_origin("manhua", {"TW", "CN"}, {}), "CN")
    eq("no hint, no dates: falls back to the fixed JP>KR>CN>TW order",
       pick_origin("manga", {"TW", "KR"}, {}), "KR")
    eq("no candidate markets at all: None", pick_origin("manga", set(), {}), None)

    # ---- shared_cover_ids: a looked-up cover that is not this volume's (2026-12-06) ----
    # 482 volumes of opentome-2026-12-04 shared a cover URL: a repeated ISBN held from the export kept the cover
    # it looked up (86), and Open Library answers some different ISBNs with one picture (the rest)
    from to_mangarr import shared_cover_ids
    A, B, C = ("https://covers.openlibrary.org/b/id/%d.jpg" % n for n in (5, 6, 7))
    eq("shared covers: a volume without its ISBN, and one picture for two ISBNs, lose the looked-up cover",
       shared_cover_ids([("v1", "9781", A, "openlibrary"), ("v2", None, A, "openlibrary"),
                         ("v3", "9782", B, "openlibrary"), ("v4", "9783", B, "openlibrary"),
                         ("v5", "9784", A, "correction"), ("v6", "9785", "https://cover.openbd.jp/9785.jpg", "openbd"),
                         ("v7", "9786", C, "openlibrary"), ("v8", "9786", C, "openlibrary"),
                         ("v9", None, None, None)]),
       {"v2", "v3", "v4"})

    def covered(db):
        for vid, isbn, url, src in (("v_rl_c_1", "9780000000011", A, "openlibrary"), ("v_rl_c_2", None, A, "openlibrary"),
                                    ("v_rl_c_3", "9780000000028", B, "openlibrary"),
                                    ("v_rl_c_4", "9780000000035", B, "openlibrary"),
                                    ("v_rl_c_5", "9780000000042", B, "correction")):
            db.execute("UPDATE volume SET isbn13=? WHERE id=?", (isbn, vid))
            db.execute("""INSERT INTO claim(entity,entity_id,field,value,source,licence,retrieved_at)
                          VALUES('volume',?,'cover_url',?,?,'x','x')""", (vid, url, src))
    art = sqlite3.connect(rc_export(True, [("w_c", "Copper Wren")], [("rl_c", "w_c", "manga", "EN", "Copper Wren", 5)],
                                    setup=covered)["path"])
    eq("export: only the volume whose own ISBN found the picture keeps it; a picked cover always stays",
       dict(art.execute("SELECT tome_id, cover_url FROM volumes ORDER BY tome_id")),
       {"v_rl_c_1": A, "v_rl_c_2": None, "v_rl_c_3": None, "v_rl_c_4": None, "v_rl_c_5": B})
    art.close()

    # ---- value sources: each shipped date and ISBN names the strongest source we read (2026-12-06) ----
    def sourced(db):
        rows = (("v_rl_s_1", "2021-04-09", "day", "9780000000011"),     # DNB date, Open Library ISBN
                ("v_rl_s_2", "2021-08", "month", "9780000000028"),      # a month read from Wikipedia; nobody's ISBN
                ("v_rl_s_3", None, None, None))                         # nothing shipped -> NULL
        for vid, date, prec, isbn in rows:
            db.execute("UPDATE volume SET release_date=?, release_date_precision=?, release_date_type=?, isbn13=? "
                       "WHERE id=?", (date, prec, "published" if date else None, isbn, vid))
        for vid, field, value, src, via in (("v_rl_s_1", "release_date", "2021-04-09", "dnb", ""),
                                            ("v_rl_s_1", "release_date", "2021-04-09", "publisher", "en"),
                                            ("v_rl_s_1", "isbn13", "978-0-00-000001-1", "openlibrary", ""),
                                            ("v_rl_s_2", "release_date", "2021-08", "publisher", "en")):
            db.execute("""INSERT INTO claim(entity,entity_id,field,value,source,via,licence,retrieved_at)
                          VALUES('volume',?,?,?,?,?,'x','x')""", (vid, field, value, src, via))
    art = sqlite3.connect(rc_export(True, [("w_s", "Kuro Files")], [("rl_s", "w_s", "manga", "EN", "Kuro Files", 3)],
                                    setup=sourced)["path"])
    eq("export: each volume ships its date source and ISBN source (the strongest read; derived; NULL when unshipped)",
       {t: (d, i) for t, d, i in art.execute("SELECT tome_id, release_date_source, isbn13_source FROM volumes")},
       {"v_rl_s_1": ("dnb", "openlibrary"), "v_rl_s_2": ("wikipedia", "derived"), "v_rl_s_3": (None, None)})
    art.close()

    # ---- write_value_sources keys on the integer id: volumes.tome_id has no index (review 2026-12-06: a scan per
    # row took 13 minutes on 124,917 volumes) ----
    import time
    from to_mangarr import write_value_sources
    mem = sqlite3.connect(":memory:")
    mem.execute("CREATE TABLE volumes (id INTEGER PRIMARY KEY, tome_id TEXT, release_date_source TEXT, isbn13_source TEXT)")
    mem.executemany("INSERT INTO volumes (id, tome_id) VALUES (?, ?)", [(i, "v_%06d" % i) for i in range(1, 30001)])
    t0 = time.time()
    write_value_sources(mem, {"v_%06d" % i: {"release_date": "dnb", "isbn13": None} for i in range(1, 30001)})
    took = time.time() - t0
    eq("write_value_sources: 30,000 volumes labelled in under 3 s (took %.1f s)" % took,
       (took < 3, mem.execute("SELECT COUNT(*) FROM volumes WHERE release_date_source='dnb'").fetchone()[0]), (True, 30000))
    mem.close()

    # ---- pick_cover: a correction picks a cover, or removes a wrong one (2026-10-20) ----
    OL = "https://covers.openlibrary.org/b/id/1-L.jpg"
    PICK = "https://example.org/cover.jpg"
    eq("one ISBN lookup: it is the cover (at its original size, below)", pick_cover({"openlibrary": OL}, "EN"),
       ("https://covers.openlibrary.org/b/id/1.jpg", "openlibrary"))
    eq("JP prefers openBD", pick_cover({"openlibrary": OL, "openbd": PICK}, "JP"), (PICK, "openbd"))
    eq("a picked cover wins", pick_cover({"openlibrary": OL, "correction": PICK}, "EN"), (PICK, "correction"))
    eq("a 'none' correction removes the lookup's cover",
       pick_cover({"openlibrary": OL, "correction": corr.NO_COVER}, "EN"), (None, None))
    eq("no claim: no cover", pick_cover({}, "EN"), (None, None))
    # 2026-11-28: Open Library's -L variant caps at 500 px tall; the unsuffixed id URL serves the original
    # upload (849x1200 for one of three checked; never smaller than -L). The artifact carries the original.
    eq("an Open Library -L cover ships as the original-size URL",
       pick_cover({"openlibrary": "https://covers.openlibrary.org/b/id/8746614-L.jpg"}, "EN"),
       ("https://covers.openlibrary.org/b/id/8746614.jpg", "openlibrary"))
    eq("an Open Library ISBN-keyed -L cover too; other hosts untouched",
       (pick_cover({"openlibrary": "https://covers.openlibrary.org/b/isbn/9781234567897-L.jpg"}, "EN")[0],
        pick_cover({"openbd": "https://cover.openbd.jp/9784088701234.jpg"}, "JP")[0], pick_cover({"correction": PICK}, "EN")[0]),
       ("https://covers.openlibrary.org/b/isbn/9781234567897.jpg", "https://cover.openbd.jp/9784088701234.jpg", PICK))

    # ---- prefix_run: a line numbered only "Ex, Ex2 ... Ex6" reads as volumes 1..6 (2026-10-20) ----
    eq("Re:Zero Ex: bare prefix is 1", prefix_run(["Ex", "Ex2", "Ex3", "Ex4", "Ex5", "Ex6"]),
       {"Ex": 1, "Ex2": 2, "Ex3": 3, "Ex4": 4, "Ex5": 5, "Ex6": 6})
    eq("spaced labels, case kept", prefix_run(["Ex 1", "Ex 2"]), {"Ex 1": 1, "Ex 2": 2})
    eq("APPEND1..5", prefix_run(["APPEND%d" % n for n in range(1, 6)]),
       {"APPEND%d" % n: n for n in range(1, 6)})
    eq("one label is no run", prefix_run(["Roman"]), {})
    eq("a gap is no run", prefix_run(["SP1", "SP3"]), {})
    eq("a duplicate is no run", prefix_run(["Ex", "Ex1"]), {})
    eq("two prefixes are no run", prefix_run(["SS1", "SP2"]), {})
    eq("a line with a numbered volume keeps its specials", prefix_run(["1", "Ex", "Ex2"]), {})
    eq("fractions are not a prefix", prefix_run(["4.5", "6.5"]), {})

    # ---- origin_markets (heading cleanup, 2026-09-29): the export's origin loop at module level, so
    # stage 4b2 (tier0/comic_medium.py) decides a work's origin exactly as the export does. Recast: a
    # ko 'manga' + ko 'manhwa' + fr 'manga' line; King of Hell DE: only a DE 'manga' line and a ko manhwa.
    mo = {("w", "manga"): {"KR", "FR"}, ("w", "manhwa"): {"KR"}, ("d", "manga"): {"DE"}, ("d", "manhwa"): {"KR"},
          ("j", "manga"): {"JP", "KR"}}
    mn = {("w", "KR", "manga"): "a", ("w", "FR", "manga"): "b", ("w", "KR", "manhwa"): "c",
          ("d", "DE", "manga"): "e", ("d", "KR", "manhwa"): "f", ("j", "JP", "manga"): "g", ("j", "KR", "manga"): "h"}
    og, fam = origin_markets(mo, mn, {"a": "2010-01-01", "c": "2010-01-01", "f": "2012-05-01",
                                      "g": "2009-01-01", "h": "2015-01-01"})
    eq("origin_markets: a ko 'manga' line makes KR the manga origin", og[("w", "manga")], "KR")
    eq("origin_markets: the manhwa hint", og[("w", "manhwa")], "KR")
    eq("origin_markets: a DE-only 'manga' finds KR through the comic family (E3)",
       (og[("d", "manga")], ("d", "manga") in fam), ("KR", True))
    eq("origin_markets: an earlier JP 'manga' main line wins the date step (Denma)", og[("j", "manga")], "JP")
    eq("origin_markets: a same-medium origin is not a family origin", ("w", "manga") in fam, False)

    # ---- origin_line pin, end to end (2026-09-24, Roxy Gets Serious): two
    # same-work, same-medium JP lines -- a main line and a spin-off whose
    # line_name claim cannot exact-match an EN line's own name (mirrors the
    # real JP Roxy line's French cross-parsed name). Without a pin, an EN
    # line resolves to the JP MAIN line (the defect); with one, to the spin-off.
    pinned_rid, unpinned_rid, orig_of, gcd_of = fixture_origin_line_pin()
    eq("origin_line pin: resolves to the pinned JP spin-off",
       orig_of[pinned_rid], gcd_of["rl_jp_spinoff"])
    eq("origin_line pin: not the JP main line",
       orig_of[pinned_rid] == gcd_of["rl_jp_main"], False)
    eq("no pin: an EN line with no name match falls back to the JP main line (the defect, reproduced)",
       orig_of[unpinned_rid], gcd_of["rl_jp_main"])

    # ---- a line that says it is an omnibus is flagged, composition or not (2026-11-06) ----
    # is_omnibus was set only where a volume lists the ORIGINAL volumes it holds. A line named "(Omnibus
    # edition)" whose table gives no such list, and a DNB line whose edition statement says "Massiv", shipped
    # as an ordinary line, and a consumer read its 6 books as volumes 1-6 of the original.
    from to_mangarr import omnibus_named
    eq("omnibus_named: the edition part of a line's name, never the work's own title",
       [omnibus_named(n, "Sample Saga") for n in ("Sample Saga (Omnibus edition)", "Sample Saga (English omnibus volumes)",
                                                   "Sample Saga (2014 English release (2-in-1 Edition)", "Sample Saga (3-in-1)",
                                                   "Sample Saga (VizBig edition)", "Sample Saga (Volumes doubles)",
                                                   "Sample Saga (Édition double)", "Sample Saga (Format double)",
                                                   "Sample Saga (Édition intégrale)", "Sample saga massiv",
                                                   "Sample Saga (Sammelband, deutsche Ausgabe)")],
       [True] * 11)
    eq("omnibus_named: other editions, a box, double issues, no name, a title that holds the word -- not decided here",
       [omnibus_named(n, t) for n, t in (("Sample Saga (Deluxe edition)", "Sample Saga"), ("Sample Saga (Perfect Edition)", "Sample Saga"),
                                         ("Sample Saga (Kanzenban edition)", "Sample Saga"), ("Sample Saga (Bunkoban edition)", "Sample Saga"),
                                         ("Sample Saga (Collector's edition)", "Sample Saga"), ("Sample Saga (Box sets)", "Sample Saga"),
                                         ("Sample Saga (English double issues)", "Sample Saga"), (None, "Sample Saga"),
                                         ("Sample Saga", "Sample Saga"), ("Omnibus Tales", "Omnibus Tales"),
                                         ("Omnibus Tales (Deluxe edition)", "Omnibus Tales"), ("Massive Sample", "Sample"))],
       [False] * 12)
    import time as _time
    _t0 = _time.perf_counter()
    eq("omnibus_named: a name made of long runs of spaces is read in no time, and says nothing",
       ([omnibus_named("Sample Saga (2" + " " * 20000 + "x)", "Sample Saga"), omnibus_named("volumes" + " " * 20000 + "x", "Sample")],
        _time.perf_counter() - _t0 < 2.0), ([False, False], True))
    from to_mangarr import collects_by_count, edition_named
    thin8 = [(n, 190) for n in range(1, 9)]
    eq("collects_by_count: fewer and thicker; not when the main line is short, not when the counts are unknown, "
       "320 pages when the main line's are",
       [collects_by_count([(n, 400) for n in range(1, 5)], thin8), collects_by_count([(n, 400) for n in range(1, 5)], thin8[:3]),
        collects_by_count([(1, 400), (2, 400), (3, None), (4, None)], thin8), collects_by_count([(n, 330) for n in range(1, 5)], [(n, None) for n in range(1, 9)]),
        collects_by_count([(n, 300) for n in range(1, 5)], [(n, None) for n in range(1, 9)]), collects_by_count([(n, 240) for n in range(1, 5)], thin8)],
       [True, False, False, True, False, False])
    eq("edition_named: the editions the name alone cannot decide; never the work's own title",
       [edition_named(n, "Sample Saga") for n in ("Sample Saga (Deluxe edition)", "Sample Saga (Kanzenban)", "Sample Saga (Édition Shinsōban)",
                                                   "Sample Saga (Star Edition)", "Sample Saga", "Sample Saga (Omnibus edition)")],
       [True, True, True, True, False, False])
    om, om_meta = fixture_omnibus_flag()
    eq("export: flagged by name or by the catalogue's line format; a composition still flags; the rest are not",
       {t: v[0] for t, v in om.items()},
       {"rl_main": 0, "rl_omni": 1, "rl_2in1": 1, "rl_big": 1, "rl_fr": 1, "rl_frd": 1, "rl_de": 1, "rl_dem": 1, "rl_comp": 1,
        "rl_dlx": 1, "rl_dlx7": 0, "rl_dlx_thin": 0, "rl_dlx_few": 0, "rl_dld": 0, "rl_dbl": 0, "rl_box": 0, "rl_b": 0, "rl_bd": 0})
    eq("export: a line flagged by its name or its count carries no composition (nothing is invented); the one with a list keeps it",
       ({t for t, v in om.items() if v[1]}, om_meta.get("omnibus_lines"), json.loads(om_meta.get("omnibus_lines_named") or "null")),
       ({"rl_comp"}, "9", ["rl_2in1", "rl_big", "rl_de", "rl_dem", "rl_dlx", "rl_fr", "rl_frd", "rl_omni"]))

    # ---- stalled, the second way (2026-12-08): the work ended and the licence stopped short of it ----
    st = fixture_stalled()
    eq("export: an English edition that ran beside its original and stopped short of it is stalled (thin books change "
       "nothing); the French one is not read this way, its list may be behind",
       (st["rl_a_en"], st["rl_a_fr"], st["rl_a_jp"]), ("stalled", "ongoing", "completed"))
    eq("export: an edition that began after the original ended is left alone", st["rl_b_en"], "ongoing")
    eq("export: an edition with a sibling line in its language and medium is left alone, and so is the sibling",
       (st["rl_c_en"], st["rl_c_en2"]), ("ongoing", "ongoing"))
    eq("export: an edition of thick books is left alone", st["rl_d_en"], "ongoing")
    eq("export: an edition whose list skips a number (a combined book, or a row missing) is left alone", st["rl_g_en"], "ongoing")
    eq("export: a line of the same work in another medium is no sibling", (st["rl_f_en"], st["rl_f_en_ln"]), ("stalled", "stalled"))
    eq("export: neither guard touches the first way (the original kept going after the edition stopped)",
       (st["rl_e_en"], st["rl_e_en2"], st["rl_e_fr"]), ("stalled", "stalled", "stalled"))
    eq("export: an edition its NAME calls an omnibus is a line of thick books, whether or not its books list what "
       "they hold: left alone (and flagged as before)", (st["rl_h_en"], st["flagged"]), ("ongoing", ["rl_h_en"]))
    eq("export: a special on the original's line, dated after its last numbered volume, does not keep the original "
       "'still coming out': an edition that began after volume 8 is left alone", st["rl_i_en"], "ongoing")
    # ---- an edition known to have gone on past its list is not stalled (2026-12-09) ----
    eq("export: a line whose sibling starts at the very next number is one part of an edition listed in parts: not "
       "stalled (the sibling's volume 0 is no part of its run); the last part, which nothing carries on, still is",
       (st["rl_k_en"], st["rl_k_en2"]), ("ongoing", "stalled"))
    eq("export: a sibling that starts two numbers on carries nothing on", (st["rl_k_fr"], st["rl_k_fr2"]), ("stalled", "stalled"))
    eq("export: a sibling from ANOTHER publisher at the very next number is another edition picking the title up: the "
       "first publisher's edition stopped, and its line is stalled", st["rl_r_en"], "stalled")
    eq("export: ... one house under two spellings is one edition in parts; and so, for want of anything to tell them "
       "apart by, is a pair of which one names no publisher", (st["rl_s_en"], st["rl_t_en"]), ("ongoing", "ongoing"))
    eq("export: novels numbered 4 and 5 do not carry a manga's volumes 1 to 3 on: a sibling is a line of the same medium",
       st["rl_v_en"], "stalled")
    eq("export: a French line the national library holds a volume of from last year is not stalled; one it holds "
       "nothing later of still is", (st["rl_l_fr"], st["rl_m_fr"]), ("ongoing", "stalled"))
    eq("export: an edition that went on for one more volume years ago, while the original ran on, is stalled all the same",
       st["rl_n_fr"], "stalled")
    eq("export: an edition the library holds to the original's last volume is not stalled -- and not 'completed' on "
       "the library's word: its list is still three volumes", st["rl_o_fr"], "ongoing")
    eq("export: an edition that went one volume further in the year its original ended, and nothing since, is stalled "
       "all the same: the year cannot say the original went on after it, but the edition as held stopped five short "
       "of a finished work (the second way, asked of what the library holds whatever the language)", st["rl_p_fr"], "stalled")
    eq("export: ... and one whose last held volume is from three years ago is not (the second way waits 36 months)",
       st["rl_q_fr"], "ongoing")
    eq("export: held years are read only when the claim says they are the library's publication years, to the year "
       "(a date of another kind, or of another precision, is not read as one)", (st["rl_u_fr"], st["rl_w_fr"]),
       ("stalled", "stalled"))
    eq("export: the build's log counts the lines each of the two kept from 'stalled'",
       [l.strip() for l in st["log"].splitlines() if "the edition went on" in l],
       ["not stalled, the edition went on past the list: 3 carried on by a sibling line, 3 held later by the "
        "national library (2 more went on and stopped again: still stalled)"])
    eq("export: nor does an unnumbered first book make the edition begin earlier: its run starts with volume 1",
       st["rl_j_en"], "ongoing")

    # ---- a redirected line keeps its consumer-facing integer (2026-09-24, DNB) --------
    # A DNB line whose source key changed (a parent record appeared) gets a new rl_ id and
    # an id_redirect row; the integer a Mangarr stored for the old id must follow it.
    sid, rtype, red, idmap, markets = fixture_redirect_carry()
    eq("a redirected line carries the old line's integer id", sid, 424242)
    eq("release_date_type ships with a dated volume", rtype, "projected")
    eq("the artifact's id_redirect resolves the retired id (chained) to the line that exists",
       red.get("rl_older"), ("rl_new", "release_line", None))
    eq("a successor that already had an integer keeps it; the retired integer resolves through id_redirect",
       red.get("rl_twin"), ("rl_new", "release_line", 555555))
    eq("a retired integer stays reserved in id_map", idmap.get("rl_twin"), (555555, "retired"))
    eq("a degraded DNB refresh reaches the artifact as meta.dnb_degraded (publish.sh refuses it)",
       FIX_META.get("dnb_degraded"), '{"reason": "HTTP 502"}')
    eq("an offline DNB build (the CI probe found DNB unreachable) reaches the artifact as meta.dnb_offline",
       FIX_META.get("dnb_offline"), '{"reason": "unreachable"}')
    eq("meta markets counts lines per language", markets, {"de": 1})
    eq("meta.krcn_ids carries the library-born works and lines to the next build's carry (P3)",
       json.loads(FIX_META.get("krcn_ids") or "null"), {"works": ["w_r"], "created": ["w_r"], "lines": {"rl_new": "loc"}})
    eq("a degraded LoC refresh reaches the artifact as meta.loc_degraded", FIX_META.get("loc_degraded"),
       '{"reason": "LadderExhausted"}')
    eq("the attribution names the Library of Congress", "Library of Congress" in (FIX_META.get("attribution") or ""), True)
    lic = open(os.path.join(ROOT, "LICENSE-DATA.md"), encoding="utf8").read()
    eq("LICENSE-DATA.md carries meta.attribution byte-for-byte", "\n> %s\n" % FIX_META.get("attribution") in lic, True)
    eq("the attribution names both release lists, and LICENSE-DATA.md carries the notice its MIT licence asks for",
       ("LNRelease and mangarelease" in (FIX_META.get("attribution") or ""), "Copyright (c) 2023 LNRelease" in lic,
        "The above copyright notice and this permission notice shall be included" in lic), (True, True, True))
    eq("meta.source and the attribution name both release lists and the title data service",
       ("LNRelease, mangarelease, Penguin Random House" in (FIX_META.get("source") or ""),
        "Penguin Random House (title data service" in (FIX_META.get("attribution") or "")), (True, True))
    eq("... and the Media Arts Database, whose terms ask to say that its data was edited",
       ("Media Arts Database" in (FIX_META.get("source") or ""),
        "Media Arts Database, National Center for Art Research, Japan (CC BY 4.0; edited" in (FIX_META.get("attribution") or "")), (True, True))

    # ---- romanised titles of library-born works stay (2026-11-06) ---------------------------
    rc = fixture_roman_continuity()
    ROM = lambda rows: sorted(a for a, l, k in rows if k == "romanized")
    eq("romanised continuity: without a carry the build ships what the catalogue has",
       (ROM(rc["cold"]["rl_de"]), ROM(rc["cold"]["rl_en"])), (["Ji go ji sun"], ["Ji go ji sun"]))
    eq("... with the carry, a romanised title the catalogue lost stays on every line that shipped it, as it shipped "
       "(the row's own spelling, language and kind)",
       ([r for r in rc["carried"]["rl_de"] if r[0] == "Jigojisun"], ROM(rc["carried"]["rl_en"])),
       ([("Jigojisun", "ko", "romanized")], ["JI GO JI SUN", "Ji go ji sun", "Jigojisun"]))
    eq("... never another work's own title, never a title in the line's own language (a DNB title fix stays E1's)",
       [a for a, _, _ in rc["carried"]["rl_de"] if a in ("Other Work", "Alte Ausgabe")], [])
    eq("... the original's own-script official title is carried the same way (2026-11-23: DNB's catalogued parts "
       "carry only the set's romanised 240; the Korean 240 sat on the announcement records)",
       [r for r in rc["carried"]["rl_de"] if r[0] == "Old Official"], [("Old Official", "ko", "official")])
    eq("... and only for library-born works (a Wikipedia work's alias loss stays E1's to judge)",
       ROM(rc["carried"].get("rl_j", [])), [])
    eq("... a curated removal (corrections/aliases.json) still wins, on its line only",
       (ROM(rc["removed"]["rl_en"]), ROM(rc["removed"]["rl_de"])),
       (["JI GO JI SUN", "Ji go ji sun"], ["Ji go ji sun", "Jigojisun"]))
    eq("... with the normalize() form a build makes beside a title: under alias policy 2 that form is a row of its own "
       "(kind 'search'), and a carried title without it has no lookup key (the first weekly build, 2026-12-13)",
       [r for r in rc["search"]["rl_de"] if r[0] in ("Ji-go: Jisun 01", "ji go jisun 01")],
       [("Ji-go: Jisun 01", "ko", "romanized"), ("ji go jisun 01", "ko", "search")])
    eq("... made as a build makes it: none when the title is its own form but for capitals, none of one character",
       [r for r in rc["search"]["rl_de"] if r[0] in ("jigojisun", "j")], [])
    eq("... the counts are in the artifact's meta", (rc["meta"], rc["meta_removed"]),
       ({"romanised_aliases_carried": "3", "original_aliases_carried": "1"},
        {"romanised_aliases_carried": "3", "original_aliases_carried": "1"}))

    # ---- KR/CN library lines (krcn-design §8, controller rulings 2, 3, 5) --------------------
    k = fixture_krcn()
    eq("a library line with no Wikipedia name: series.name is the builder's, not an earlier line_name claim",
       k["K"]["line_name"].get("rl_lib2"), "Omniscient Reader")
    eq("... its series.publisher the builder's publisher string", k["K"]["line_pub"].get("rl_lib2"), "Ize Press")
    eq("... the line's own name is its first alias (kind 'line')", k["line_alias"], "Omniscient Reader")
    eq("a library line Wikipedia names keeps the Wikipedia name (controller ruling), the builder's publisher",
       (k["K"]["line_name"].get("rl_lib"), k["K"]["line_pub"].get("rl_lib")), ("Wiki Name", "Ize Press"))
    eq("a correction's line_name claim (a lines.json name override) is the line's name, whatever its rowid",
       k["K"]["line_name"].get("rl_corr"), "Corr Work (Short Story Collection)")
    eq("... the origin counterpart is still found by the source's name (the override is a search name, not a "
       "re-pairing: Re:Zero's short stories stay paired with the Japanese short-story line)",
       k["corr_orig"], ("rl_corr_ko_ss",))
    eq("... and the source's name stays a 'line' alias (a folder named after it still resolves)",
       {"Corr Work (Short story collections)", "Short story collections"} <= k["corr_alias"], True)
    eq("a merged krcn_line row never renames the existing line it ships inside", (k["K"]["line_name"].get("rl_wiki"),
       k["K"]["line_pub"].get("rl_wiki")), ("Wiki Line", "Yen Press"))
    eq("meta.krcn_ids keeps only ids the artifact ships (a held line's id, a gone work: dropped)",
       (sorted(k["K"]["works"]), k["K"]["lines"]), (["w_k"], {"rl_lib": "loc", "rl_lib2": "loc"}))
    eq("an alternative ISBN claim (isbn13_alt) never reaches the artifact", k["alt_found"], 0)
    eq("meta.krcn_lines tallies roles overall and per market (held included)", k["krcn_lines"],
       {"roles": {"held": 1, "merged": 1, "new_work": 2},
        "by_market": {"DE": {}, "EN": {"held": 1, "merged": 1, "new_work": 2}, "FR": {}}})
    eq("the licence gate flags an isbn13_alt claim (not in the loc field allowlist)", k["alt_gate"],
       ["dnb / loc / bnf claims outside the source's field allowlist"])
    eq("the artifact passes the KR/CN licence and R6 rules", k["licence_fails"], [])
    eq("... and a non-exported line's id listed in meta.krcn_ids fails R6", k["r6_fails"],
       ["held / review / unlinked KR/CN line ids in release_line, series, id_map or meta.krcn_ids"])
    eq("the carry lookup reads each carried line's market (build_krcn's fragment rule)",
       k["K"].get("line_market", {}).get("rl_lib"), "EN")

    # ---- main-line tie-break (2026-11-26) --------------------------------------------------------
    mt = fixture_main_tie()
    eq("tie on name and size: the line that shipped first is main, not the lower id",
       (mt["rl_a_kai"], mt["rl_b_orig"]), (0, 1))
    eq("a line named after the work still beats an earlier, bigger unnamed one",
       (mt["rl_c_named"], mt["rl_d_bigger"]), (1, 0))
    eq("a dated line beats an undated one of the same size", (mt["rl_e_later"], mt["rl_f_undated"]), (1, 0))
    eq("a line whose only date is an announcement has not shipped: the tie stays with the id order",
       (mt["rl_g_undated"], mt["rl_h_announced"]), (1, 0))
    eq("a projected month already begun is still an announcement, not a shipping date (2026-12-01 Chainsaw Man DE)",
       (mt["rl_m_year"], mt["rl_n_projected"]), (1, 0))
    eq("a line the display plan writes in another medium is no candidate while the group has one it keeps",
       (mt["_medium"]["rl_j_novel"], mt["rl_j_novel"], mt["rl_b_orig"]), ("novel", 0, 1))

    # ---- a carried main keeps its slot against a later line that only outgrew it (2026-12-31) ----
    mk = fixture_main_kept()
    eq("the fixture's carry: the line that shipped first, or the bigger one, is main",
       [mk["carry"][t] for t in ("rl_arc3", "rl_arc4", "rl_de_late", "rl_fr_late", "rl_es_main")], [1, 0, 1, 1, 1])
    eq("a new volume on a LATER arc does not move the slot", (mk["now"]["rl_arc3"], mk["now"]["rl_arc4"]), (1, 0))
    eq("... without a carry the bigger line is main, as before", (mk["cold"]["rl_arc3"], mk["cold"]["rl_arc4"]), (0, 1))
    eq("... an EARLIER edition that outgrows it takes the slot", (mk["now"]["rl_de_late"], mk["now"]["rl_de_first"]), (0, 1))
    eq("... and so does a line now named after the work", (mk["now"]["rl_fr_late"], mk["now"]["rl_fr_named"]), (0, 1))
    eq("... years are compared where a day is missing (most German volumes): the later line does not take it",
       (mk["now"]["rl_it_2015"], mk["now"]["rl_it_2018"]), (1, 0))
    eq("... nor does a bigger line of which nothing has shipped yet", (mk["now"]["rl_ko_main"], mk["now"]["rl_ko_soon"]), (1, 0))
    eq("... nor one whose first volume came out the same day", (mk["now"]["rl_cn_a"], mk["now"]["rl_cn_b"]), (1, 0))
    eq("what still moves is shown by the gate: an earlier edition known by its year, an undated line",
       [(mk["now"][a], mk["now"][b]) for a, b in (("rl_es_main", "rl_es_year"), ("rl_tw_main", "rl_tw_undated"))], [(0, 1), (0, 1)])
    eq("a main that LOST volumes is not kept: the gate has to see it", (mk["now"]["rl_zz_a"], mk["now"]["rl_zz_b"]), (0, 1))
    eq("... nor one the other line has more than twice the volumes of", (mk["now"]["rl_yy_a"], mk["now"]["rl_yy_b"]), (0, 1))
    eq("... nor a line that was another work's main", (mk["now"]["rl_xx_moved"], mk["now"]["rl_xx_first"]), (0, 1))
    eq("the gate names each of those", mk["gate"], [(t, "is_main lost") for t in ("rl_es_main", "rl_tw_main", "rl_yy_a", "rl_zz_a")])
    eq("every kept slot is printed", sorted(re.findall(r"main line kept: (\S+)", mk["log"])),
       ["rl_arc3", "rl_cn_a", "rl_it_2015", "rl_ko_main"])

    # ---- E1 and the tie-break: a carried main that lost the slot to an earlier-shipped sibling ----
    import test_artifact as TA
    mt_art = fixture_main_tie(artifact=True)
    carry = mt_art + ".carry"
    shutil.copy(mt_art, carry)
    C_ = sqlite3.connect(carry)
    C_.execute("UPDATE series SET is_main=1 WHERE tome_id='rl_a_kai'")      # the carry's pick under the old rule
    C_.execute("UPDATE series SET is_main=0 WHERE tome_id='rl_b_orig'")
    C_.commit()
    A_ = sqlite3.connect(mt_art)
    eq("E1: a carried main that lost the slot to a carried sibling that shipped earlier is explained",
       [r for r in TA.carried_regressions(A_, C_) if r[0] == "rl_a_kai"], [])
    C_.execute("UPDATE series SET is_main=0 WHERE tome_id='rl_a_kai'")      # control: the later line lost it
    C_.execute("UPDATE series SET is_main=1 WHERE tome_id='rl_b_orig'")
    C_.commit()
    A_.execute("UPDATE series SET is_main=1 WHERE tome_id='rl_a_kai'")
    A_.execute("UPDATE series SET is_main=0 WHERE tome_id='rl_b_orig'")
    A_.commit()
    eq("E1: ... but a main lost to a LATER sibling is still a regression",
       [r[:2] for r in TA.carried_regressions(A_, C_) if r[0] == "rl_b_orig"], [("rl_b_orig", "is_main lost")])
    # E3: the licensed line's origin follows the group's main line -- the carry had it on the sequel
    A_.execute("UPDATE series SET is_main=0 WHERE tome_id='rl_a_kai'")
    A_.execute("UPDATE series SET is_main=1 WHERE tome_id='rl_b_orig'")
    C_.execute("UPDATE series SET is_main=1 WHERE tome_id='rl_a_kai'")
    C_.execute("UPDATE series SET is_main=0 WHERE tome_id='rl_b_orig'")
    sid = dict(C_.execute("SELECT tome_id, gcd_series_id FROM series"))
    C_.execute("UPDATE series SET orig_series_id=? WHERE tome_id='rl_i_en'", (sid["rl_a_kai"],))
    A_.commit(); C_.commit()
    eq("E3: the English line's origin is the Japanese main line", 
       A_.execute("SELECT orig_series_id FROM series WHERE tome_id='rl_i_en'").fetchone()[0], sid["rl_b_orig"])
    eq("E3: an origin that moved to the earlier-shipped carried main of the same group is explained",
       [r for r in TA.carried_orig_changes(A_, C_) if r[0] == "rl_i_en"], [])
    C_.execute("UPDATE series SET orig_series_id=? WHERE tome_id='rl_i_en'", (sid["rl_b_orig"],))
    A_.execute("UPDATE series SET orig_series_id=? WHERE tome_id='rl_i_en'", (sid["rl_a_kai"],))
    A_.commit(); C_.commit()
    eq("E3: ... an origin moved to the LATER line is still a regression",
       [r[0] for r in TA.carried_orig_changes(A_, C_) if r[0] == "rl_i_en"], ["rl_i_en"])
    A_.close(); C_.close()

    # ---- export fixes (2026-09-28, krcn-consumer-findings §3 / §7 / §8 "Solo Leveling") ---------
    x = fixture_export_fixes()
    s = x["after"]
    # E1: a new library line named after the work used to win main_of over a carried sub-named line
    # ("Solo Leveling (Médias)"), become its parent (named_line) and take the work aliases + FR local_name
    eq("E1: the carried FR line keeps is_main", s["rl_med"]["is_main"], 1)
    eq("E1: ... keeps no parent (never a child of the new library line)", s["rl_med"]["parent"], None)
    eq("E1: ... keeps its local_name", s["rl_med"]["local_name"], "Solo Leveling")
    eq("E1: ... keeps every alias it had in the carry", sorted(x["carry"]["rl_med"]["aliases"] - s["rl_med"]["aliases"]), [])
    eq("E1: the new library line is not main in that group", s["rl_lib"]["is_main"], 0)
    eq("E1: ... and takes no counterpart slot the carried FR line does not share (its KR origin differs)",
       (s["rl_lib"]["orig"], s["rl_med"]["orig"], x["cold"]["rl_lib"]["orig"]),
       (None, s["rl_krmed"]["sid"], s["rl_kr"]["sid"]))
    eq("E1: the carried-line gate finds nothing", x["gate_after"], [])
    eq("E1: cold export (no carry): the named library line wins main as before -- the rule is carry-scoped",
       (x["cold"]["rl_lib"]["is_main"], x["cold"]["rl_med"]["is_main"]), (1, 0))
    eq("E1 gate: a carried line losing is_main / local_name / aliases and parented under a new line is caught",
       sorted({w for _, w, _ in x["gate_regressed"]}), ["alias rows lost", "is_main lost", "local_name lost",
                                                         "parent is a line absent from the carry"])
    eq("E1 gate: a listed alias loss (ALIAS_LOSS_OK) and a redirect-explained parent are not failures",
       x["gate_exempt"], [])
    eq("E1 gate: a retired carried line of the group redirected elsewhere explains nothing (review fix)",
       x["gate_elsewhere"], [("rl_hde8", "is_main lost", "")])
    # E2 gate: a bare language name as an alias or a title (normalize(): the Hangul title '... English' -> 'english')
    eq("E2 gate: a language-name alias / name / local_name is caught", sorted(x["lang_rows"]),
       [("local_name", "rl_hde8", "Deutsch"), ("series_alias", "rl_med", "english"),
        ("series_alias", "rl_med", "살인마 르웰린 씨의 낭만적인 정찬. English")])
    eq("E2 gate: the clean artifact has none", x["lang_rows_clean"], [])
    # E3: a manhwa line whose origin market's line is tagged manga (King of Hell DE) finds it
    eq("E3: King of Hell DE manhwa -> the ko 'manga' line", s["rl_hde"]["orig"], s["rl_hkr"]["sid"])
    eq("E3: ... the carried DE manga line keeps its origin", s["rl_hde8"]["orig"], s["rl_hkr"]["sid"])
    eq("E3: a manhua line with only a zh 'manga' line (Biao Ren DE) gains its origin", s["rl_bde"]["orig"],
       s["rl_bzh"]["sid"])
    eq("E3: a same-medium origin still wins over the family (Solo Leveling DE manga -> ko manga)",
       s["rl_sde"]["orig"], s["rl_krm"]["sid"])
    eq("E3: carried lines' orig_series_id unchanged (gate)", x["orig_changes"], [])
    eq("E3 gate: an unlisted carried orig change is caught", x["orig_regressed"], [("rl_sde", "rl_krm", "rl_kr")])
    eq("E3 gate: ... a listed one is not", x["orig_listed"], [])
    eq("E3 gate: ... a listed line with a DIFFERENT change still fails (keyed by line, old, new)",
       [r[:3] for r in x["orig_other"]], [("rl_sde", "rl_krm", "rl_kr")])
    # E3 contract rule (run()): a cross-comic origin pair only when the origin market has no line of the
    # licensed line's own medium; never a novel
    import test_artifact as TA
    om = sqlite3.connect(":memory:")
    om.execute("""CREATE TABLE series (gcd_series_id INTEGER, tome_work_id TEXT, language TEXT, country TEXT,
                  medium TEXT, orig_series_id INTEGER)""")
    om.executemany("INSERT INTO series VALUES(?,?,?,?,?,?)", [
        (1, "w1", "ko", "KR", "manga", None), (2, "w1", "de", "DE", "manhwa", 1),       # KR has no manhwa: ok
        (3, "w2", "ko", "KR", "manga", None), (4, "w2", "ko", "KR", "manhwa", None),
        (5, "w2", "de", "DE", "manhwa", 3),                                             # KR has manhwa: bad
        (6, "w3", "ko", "KR", "manga", None), (7, "w3", "de", "DE", "novel", 6)])      # novel -> comic: bad
    eq("E3 contract: orig mismatches = the same-medium-available pair + the novel", TA.orig_mismatches(om), [5, 7])
    # E4: a library-born FR line whose work has no official fr title takes its BnF line name
    eq("E4: library-born FR line, no fr work title -> the bnf line name", s["rl_dfr"]["local_name"],
       "Dites-moi, princesse !")
    eq("E4: library-born FR line, the work has a fr title -> the official title, unchanged",
       s["rl_nfr"]["local_name"], "Noblesse")
    eq("E4: a Wikipedia FR line (not library-born) with no fr work title stays NULL", s["rl_wfr"]["local_name"], None)

    # ---- local_title / local_name_for (2026-09-24, Preferred Edition v0) -------------
    # Measured on build/opentome.db: FR official work titles are raw Wikipedia article
    # names; work_title() strips the common list kinds but not every one, and article
    # disambiguators ride along.
    eq("fr list article -> the title", local_title("Liste des chapitres de L'Attaque des Titans"),
       "L'Attaque des Titans")
    eq("fr list of spin-off volumes -> the work", local_title("Liste des volumes dérivés de One Piece"),
       "One Piece")
    eq("fr light-novel list -> the title", local_title("Liste des light novel de L'Odyssée de Kino"),
       "L'Odyssée de Kino")
    eq("fr d' form", local_title("Liste des chapitres d'Ushio et Tora"), "Ushio et Tora")
    eq("fr d’ form (curly apostrophe)", local_title("Liste des chapitres d’Ushio et Tora"), "Ushio et Tora")
    eq("fr 'chapitres et épisodes' list (Love Hina shape)",
       local_title("Liste des chapitres et épisodes de Love Hina"), "Love Hina")
    # 'de' must not eat the start of 'des' (review ruling, 2026-09-24): the old
    # alternation turned this into "s Chevaliers du Zodiaque". des = de + les, du = de + le,
    # so the title's own article comes back (fix round 1 ruling).
    eq("fr des form restores Les", local_title("Liste des chapitres des Chevaliers du Zodiaque"),
       "Les Chevaliers du Zodiaque")
    eq("fr des form, measured title", local_title("Liste des chapitres des Gouttes de Dieu"),
       "Les Gouttes de Dieu")
    eq("fr du form restores Le", local_title("Liste des chapitres du Prince du tennis"),
       "Le Prince du tennis")
    # work_title (ingest, tier0/build_corpus.py) and local_title (export) share the article
    # fragment; on every list article both read, they must give the same title (alias-fix).
    from build_corpus import work_title
    for art in ("Liste des chapitres des Gouttes de Dieu", "Liste des tomes des Enquêtes de Kindaichi",
                "Liste des chapitres du Prince du tennis", "Liste des chapitres de L'Attaque des Titans",
                "Liste des chapitres d'Ushio et Tora", "Liste des chapitres d’Ushio et Tora",
                "Liste des light novels des Enquêtes de Kindaichi", "Liste des volumes de One Piece"):
        eq("work_title agrees with local_title: " + art, work_title(art), local_title(art))
    eq("fr chronologie branch", local_title("Chronologie des volumes de Dragon Ball"), "Dragon Ball")
    eq("fr chronologie branch, des form", local_title("Chronologie des tomes des Enquêtes de Kindaichi"),
       "Les Enquêtes de Kindaichi")
    eq("trailing disambiguator dropped", local_title("Radiant (bande dessinée)"), "Radiant")
    eq("trailing disambiguator with a year dropped", local_title("Gestalt (manga, 1992)"), "Gestalt")
    eq("ja qualifier dropped", local_title("Wish (漫画)"), "Wish")
    # A full-width bracket is part of a Japanese title, not a disambiguator (measured).
    eq("full-width reading kept", local_title("オトメン（乙男）"), "オトメン（乙男）")
    eq("full-width subtitle kept", local_title("男女の友情は成立する?（いや、しないっ!!）"),
       "男女の友情は成立する?（いや、しないっ!!）")
    eq("plain title unchanged", local_title("Princesse Mononoké"), "Princesse Mononoké")
    # a Japanese list article ("<title>の漫画エピソード一覧", "the list of <title>'s manga episodes"): opentome-2026-12-07
    # showed five lines under such a name, two of the best-known series among them
    for raw, want in (("カンテラ港の漫画エピソード一覧", "カンテラ港"), ("カンテラ港のエピソード一覧", "カンテラ港"),
                      ("カンテラ港シリーズの作品一覧", "カンテラ港シリーズ"), ("カンテラ港の単行本一覧", "カンテラ港"),
                      ("カンテラ13の一覧", "カンテラ13"), ("カンテラ港の漫画エピソード一覧 (漫画)", "カンテラ港")):
        eq("ja list article -> the title: " + raw, local_title(raw), want)
    for raw in ("一覧表の男", "カンテラ一覧", "森の一覧と港", "の一覧"):
        eq("ja title that is no list article is unchanged: " + raw, local_title(raw), raw)
    eq("markup is not a title", local_title("{{nihongo|X}}"), None)
    eq("empty is None", local_title(""), None)

    eq("EN lines carry no local name", local_name_for("EN", True, None, ["Attack on Titan"]), None)
    eq("FR main line: the cleaned official title",
       local_name_for("FR", True, None, ["Liste des chapitres de L'Attaque des Titans"]), "L'Attaque des Titans")
    eq("FR arc (not main): none", local_name_for("FR", False, None, ["Liste des chapitres de L'Attaque des Titans"]), None)
    eq("DE: the DNB line name wins", local_name_for("DE", False, "Die rothaarige Schneeprinzessin", ["X"]),
       "Die rothaarige Schneeprinzessin")
    eq("DE main line without a DNB name: the official title", local_name_for("DE", True, None, ["Nah bei dir"]),
       "Nah bei dir")
    eq("JP main line: the native official title", local_name_for("JP", True, None, ["天空のエスカフローネ"]),
       "天空のエスカフローネ")
    eq("first usable official title wins", local_name_for("FR", True, None, ["{{x}}", "Naruto"]), "Naruto")
    # 2026-12-07: 1,365 Japanese main lines had no Japanese name -- their work has no Japanese article, but the
    # main article's infobox gives the title in Japanese script (work.native_title) for 1,226 of them.
    eq("JP main line, no ja article: the infobox's Japanese title",
       local_name_for("JP", True, None, None, native_title="カンテラ港"), "カンテラ港")
    eq("JP main line: the ja article's title still wins over the infobox",
       local_name_for("JP", True, None, ["カンテラ港物語"], native_title="カンテラ港"), "カンテラ港物語")
    eq("JP main line: an unusable ja article title falls back to the infobox",
       local_name_for("JP", True, None, ["{{x}}"], native_title="カンテラ港"), "カンテラ港")
    eq("JP side line: no infobox title (it names the work, not the arc)",
       local_name_for("JP", False, None, None, native_title="カンテラ港"), None)
    eq("FR main line: the Japanese title is no French name", local_name_for("FR", True, None, None, native_title="カンテラ港"), None)
    eq("KR main line: none either", local_name_for("KR", True, None, None, native_title="カンテラ港"), None)
    eq("a Korean title in the infobox's Japanese field is not a Japanese name",
       local_name_for("JP", True, None, None, native_title="랜턴 항구"), None)
    eq("an infobox title with markup left in it is not used",
       local_name_for("JP", True, None, None, native_title="カンテラ港 <small>(かんてらみなと)</small>"), None)
    eq("a Japanese title in Latin letters is a Japanese title", local_name_for("JP", True, None, None, native_title="LANTERN"), "LANTERN")

    # ---- end to end: country + local_name land in the artifact --------------------
    got = fixture_local_names()
    eq("FR line: country is the market code", got["rl_fr"][0], "FR")
    eq("FR line: local_name from the fr official title", got["rl_fr"][1], "L'Attaque des Titans")
    eq("DE line: local_name from the DNB line name", got["rl_de"][1], "Angriff der Titanen")
    eq("EN line: country EN, no local_name", got["rl_en"], ("EN", None))
    eq("JP line of a work with no ja article: local_name from the infobox's Japanese title", got["rl_jp"], ("JP", "カンテラ港"))
    # ...and it is a name to show, not a title to look the series up by: the AniList binder searches a line by its
    # native title, and a work's infobox title was ruled out of search (it names the work, and another work's
    # edition may carry the same one). The artifact says which names these are (review 2026-12-08).
    _m = {}
    fixture_local_names(meta=_m)
    eq("meta local_name_from_infobox: the lines named by the infobox's title", json.loads(_m.get("local_name_from_infobox", "null")), ["rl_jp"])
    _m = {}
    got = fixture_local_names(ja_title="カンテラ港物語", meta=_m)
    eq("meta local_name_from_infobox: a line named by its Japanese article is not one of them",
       (got["rl_jp"], json.loads(_m.get("local_name_from_infobox", "null"))), (("JP", "カンテラ港物語"), []))
    # 2026-12-07: three German lines named by hand (Bibimtoon, Fünfzehn Schnüre Käsch, Kaikan phrase: special)
    # kept the library's series name as their German display name.
    got = fixture_local_names(hand_set_de="Der Zaunkönig")
    eq("DE line named by hand: the display name is the hand-set name, not the library's", got["rl_de"][1], "Der Zaunkönig")
    eq("DE line named by hand: the FR line beside it is untouched", got["rl_fr"][1], "L'Attaque des Titans")

    # ---- series_alias.language / kind (2026-09-24, Preferred Edition v0 b) ------------
    tags = fixture_alias_tags()
    eq("the line's own name is kind 'line', no language", tags["Attack on Titan"], (None, "line"))
    eq("the cleaned fr official title keeps fr/official", tags["L'Attaque des Titans"], ("fr", "official"))
    eq("an en alias row (romaji arrives this way) is en/alias", tags["Shingeki no Kyojin"], ("en", "alias"))
    eq("a ja official title is ja/official", tags["進撃の巨人"], ("ja", "official"))
    # Alternative titles that are titles (2026-12-01): a normalised search form is a row of its own kind, never
    # a title of the source's kind; a raw Wikipedia page name ships only as its cleaned form.
    eq("a normalised form is kind 'search' (the fr official's language)", tags["l attaque des titans"], ("fr", "search"))
    eq("a title whose normalised form differs only by case has no second row (NOCASE lookup; as before)", "attack on titan" in tags, False)
    eq("the raw list-page name is not an alias", "Liste des chapitres de L'Attaque des Titans" in tags, False)
    eq("a disambiguated page name ships only as its cleaned form", "Shingeki no Kyojin (manga)" in tags, False)
    eq("the artifact records the alias policy", fixture_alias_policy(), "3")
    # Follow-ups (2026-12-01): a subtitle-cut head two works produce names a franchise, not either work ("Transformers"
    # from "Transformers: Beast Wars II" and "Transformers: Infiltration") -- no work gets it, as a redirect two works
    # share is dropped; a head one work produces stays ("Frieren"). A normalize() form of a single character ("3" from
    # ルパン3世) is no search key -- a folder named "3" is no series; two characters stay ("86").
    hd = fixture_alias_heads()
    eq("a head two works produce goes to neither", ("Transformers" in hd["rl_bw"], "Transformers" in hd["rl_im"]), (False, False))
    eq("... nor its normalised form", ("transformers" in hd["rl_bw"], "transformers" in hd["rl_im"]), (False, False))
    eq("each work keeps its own full title", ("Transformers: Beast Wars II" in hd["rl_bw"], "Transformers: Infiltration" in hd["rl_im"]), (True, True))
    eq("a head one work produces stays", "Frieren" in hd["rl_fr"], True)
    eq("a single-character normalised form is no search key", "3" in hd["rl_lu"], False)
    eq("the title it came from stays", hd["rl_lu"].get("ルパン3世"), "alias")
    eq("a two-character normalised form stays", hd["rl_86"].get("86"), "search")

    # ---- a held heading group keeps its heading alias (heading cleanup fix F1; C3 finding E1 i) ------
    # The round added "Bande dessinée" & co. to GENERIC, which the alias rule reads: a group the collision
    # guard HOLDS (named after its heading again) lost the heading-word alias it shipped before the round.
    ha = fixture_heading_alias()
    eq("a held group's line keeps its heading word as an alias (Goblin Slayer (Bande dessinée))",
       sorted(a for a in ha["rl_bd"] if a.lower().startswith("bande")), ["Bande dessinée", "bande dessin e"])
    eq("a heading generic before the round still gives no alias (Liste des tomes)",
       sorted(a for a in ha["rl_lt"] if a.lower().startswith("liste")), [])

    # ---- round C display names (spec 2026-10-02 §2, §3.1): names change, ids and decisions do not ------
    off, on = fixture_round_c(False), fixture_round_c(True)
    eq("round C: tome_ids identical with display names off and on", sorted(off["series"]), sorted(on["series"]))
    eq("round C: is_main identical", {t: r["is_main"] for t, r in off["series"].items()},
       {t: r["is_main"] for t, r in on["series"].items()})
    eq("round C off: names are the pipeline names", off["series"]["rl_mg"]["name"],
       "The Water Magician (novel series) (Part 1)")
    eq("round C off: no report, no meta", (off["report"], off["meta"]), (None, None))
    eq("round C D: the manga line drops the work's disambiguator", on["series"]["rl_mg"]["name"],
       "The Water Magician (Part 1)")
    # Mangarr 10.0.0.897 ranks the library's class before an exact name, so the bare LN title no longer
    # takes the manga library's lookup: the rename goes through (it was held-lookup before)
    eq("round C lookup: the LN line drops the disambiguator too", on["series"]["rl_ln"]["name"],
       "The Water Magician")
    eq("round C W: a section word alone in its group is dropped", on["series"]["rl_ww"]["name"], "Whispered Words")
    eq("round C: mediums unchanged here", {t: r["medium"] for t, r in on["series"].items()},
       {t: r["medium"] for t, r in off["series"].items()})
    eq("round C alias: the manga line keeps its pipeline name as an alias",
       ("rl_mg", "The Water Magician (novel series) (Part 1)") in on["aliases"], True)
    eq("round C alias: the manga line's display name is an alias",
       ("rl_mg", "The Water Magician (Part 1)") in on["aliases"], True)
    eq("round C alias (I1): every off-run (alias, language, kind) row is present unchanged",
       {k: v for k, v in off["aliases"].items() if on["aliases"].get(k) != v}, {})
    eq("round C alias (I1): the FR official work title keeps fr/official on the renamed FR line",
       on["aliases"][("rl_wwfr", "Whispered Words")], ("fr", "official"))
    rep = {r["tome_id"]: r for r in on["report"]}
    eq("round C report: manga row", {k: rep["rl_mg"][k] for k in ("work_id", "market", "name_before", "name_after",
                                                                  "rules", "held")},
       {"work_id": "w_wm", "market": "EN", "name_before": "The Water Magician (novel series) (Part 1)",
        "name_after": "The Water Magician (Part 1)", "rules": "D", "held": ""})
    eq("round C report: LN row is a plain D rename, not held",
       (rep["rl_ln"]["name_after"], rep["rl_ln"]["rules"], rep["rl_ln"]["held"]),
       ("The Water Magician", "D", ""))
    eq("round C report: W row", (rep["rl_ww"]["name_after"], rep["rl_ww"]["rules"]), ("Whispered Words", "W"))
    mr = rc_export(True, [("w_wm", "The Water Magician (novel series)")],
                   [("rl_mg", "w_wm", "manga", "EN", "The Water Magician (novel series) (Part 1)", 3)],
                   carry_rows=[("The Water Magician (Tomes 4-6)", "manga", "en", "EN", "w_wm", "rl_gone")],
                   merged=[["rl_gone", "rl_mg", "T", "extend", 3, 0, "rule"]])
    mrep = {r["tome_id"]: r for r in mr["report"]}
    eq("round C report: a D row and a T-extend row",
       sorted((t, r["rules"]) for t, r in mrep.items()), [("rl_gone", "T-extend"), ("rl_mg", "D")])
    eq("round C report: T-extend row = the candidate's carried name, the target's written name and work",
       {k: mrep["rl_gone"][k] for k in ("work_id", "market", "medium_before", "medium_after", "name_before",
                                        "name_after", "held")},
       {"work_id": "w_wm", "market": "EN", "medium_before": "manga", "medium_after": "manga",
        "name_before": "The Water Magician (Tomes 4-6)", "name_after": "The Water Magician (Part 1)", "held": ""})
    eq("round C meta: merge rows do not count as renames", mr["meta"]["renamed"], 1)
    eq("round C meta", on["meta"], {"renamed": 4, "retagged": 0, "held": {}})
    eq("round C report: lookup column = the replay for a renamed EN line, empty otherwise",
       (rep["rl_mg"]["lookup"], rep["rl_ln"]["lookup"], rep["rl_ww"]["lookup"]), ("unchanged", "unchanged", ""))
    ga = rc_export(True, [("w_g", "Gate (novel series)")],
                   [("rl_a", "w_g", "manga", "EN", "Gate (novel series)", 4),
                    ("rl_b", "w_g", "manga", "EN", "Gate (novel series) (Part 2)", 9)])
    eq("round C report: a pick the rename moves (same work, same class) is shown per query",
       {r["tome_id"]: r["lookup"] for r in ga["report"]},
       {"rl_a": "comic:rl_b\u2192rl_a; novel:-\u2192-",
        "rl_b": '"Gate (Part 2)" comic:rl_b\u2192rl_b; novel:-\u2192- | "Gate" comic:rl_b\u2192rl_a; novel:-\u2192-'})
    eq("round C artifact meta round_c_merges: [cand, target, verdict, kind, the candidate's name]",
       json.loads(sqlite3.connect(mr["path"]).execute(
           "SELECT value FROM meta WHERE key='round_c_merges'").fetchone()[0]),
       [["rl_gone", "rl_mg", "extend", "T", "The Water Magician (Tomes 4-6)"]])
    rh = rc_export(True, [("w_t", "Kuro Files"), ("w_f", "Kuro Sample (1re partie)")],
                   [("rl_x", "w_t", "manga", "FR", "Kuro Sample (1re partie)", 2), ("rl_t", "w_t", "manga", "JP", "Kuro Files", 3)],
                   setup=lambda d: d.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('roundc:rehomed',?)",
                                             (json.dumps([["rl_x", "w_f", "w_t", "rule"]]),)))
    eq("round C artifact meta round_c_rehomed: [line, the work it now belongs to] (kind X re-homes, for the carry)",
       json.loads((sqlite3.connect(rh["path"]).execute(
           "SELECT value FROM meta WHERE key='round_c_rehomed'").fetchone() or ["null"])[0]), [["rl_x", "w_t"]])
    # build 2: the candidate is gone from the carry's series; its name comes from the carry's round_c_merges
    m2 = rc_export(True, [("w_wm", "The Water Magician (novel series)")],
                   [("rl_mg", "w_wm", "manga", "EN", "The Water Magician (novel series) (Part 1)", 6)],
                   carry_rows=[], merged=[["rl_gone", "rl_mg", "T", "extend", 3, 0, "carry"]],
                   carry_merges=[["rl_gone", "rl_mg", "extend", "T", "The Water Magician (Tomes 4-6)"]])
    eq("round C report (build 2): a merge row names the candidate from the carry's round_c_merges",
       {r["tome_id"]: r["name_before"] for r in m2["report"]}["rl_gone"], "The Water Magician (Tomes 4-6)")
    # a kept candidate with its own name/medium row folds into it (one row per tome_id); a kept row alone keeps
    # the pipeline medium on both sides; held carries the full reason
    kb = rc_export(True, [("w_a", "Anna"), ("w_f", "Foo (Bar Baz)")],
                   [("rl_a", "w_a", "manga", "FR", "Anna", 3), ("rl_ar", "w_a", "manga", "FR", "Anna (Roman)", 2),
                    ("rl_f", "w_f", "manga", "FR", "Foo (Bar Baz)", 1)],
                   merged=[["rl_ar", "rl_a", "W2", "kept", 0, 0, "rule", "verdict"],
                           ["rl_f", "rl_a", "T", "kept", 0, 0, "rule", "gap"]])
    eq("round C report: one row per tome_id", sorted(r["tome_id"] for r in kb["report"]), ["rl_ar", "rl_f"])
    kr = {r["tome_id"]: r for r in kb["report"]}
    eq("round C report: an M row and a kept row fold (rules and held joined)",
       {k: kr["rl_ar"][k] for k in ("medium_before", "medium_after", "name_after", "rules", "held")},
       {"medium_before": "manga", "medium_after": "novel", "name_after": "Anna", "rules": "M,kept",
        "held": "verdict:kept"})
    eq("round C report: a kept/gap row keeps the pipeline medium and name",
       {k: kr["rl_f"][k] for k in ("medium_before", "medium_after", "name_before", "name_after", "rules", "held")},
       {"medium_before": "manga", "medium_after": "manga", "name_before": "Foo (Bar Baz)",
        "name_after": "Foo (Bar Baz)", "rules": "kept", "held": "gap"})
    kdir = os.path.dirname(kb["path"])
    with open(os.path.join(kdir, "round-c-unmatched-disambiguators.tsv"), encoding="utf8") as fh:
        eq("round C unmatched disambiguators: a work title's ' (...)' that DISAMBIG does not match",
           fh.read().splitlines(), ["work_id\twork_title\tparenthetical\tlines", "w_f\tFoo (Bar Baz)\tBar Baz\t1"])
    with open(os.path.join(kdir, "round-c-mainless.tsv"), encoding="utf8") as fh:
        eq("round C mainless: an M retag that leaves a (work, language, medium) group without a main line",
           fh.read().splitlines(), ["work_id\tlanguage\tmedium\ttome_ids", "w_a\tfr\tnovel\trl_ar"])
    eq("round C mainless: is_main is not changed",
       {t: r["is_main"] for t, r in kb["series"].items()}, {"rl_a": 1, "rl_ar": 0, "rl_f": 1})
    with open(os.path.join(os.path.dirname(on["path"]), "round-c-unmatched-disambiguators.tsv"), encoding="utf8") as fh:
        eq("round C unmatched disambiguators: '(novel series)' is matched -> header only", len(fh.read().splitlines()), 1)

    # ---- round C medium guard (fix I2): an M retag that breaks origin / is_main / parents is held ----------
    hy = rc_export(True, [("w_hy", "Hyouka"), ("w_lb", "Lonely Book")],
                   [("rl_hy_jpm", "w_hy", "manga", "JP", "Hyouka", 3),
                    ("rl_hy_jpn", "w_hy", "novel", "JP", "Hyouka", 2),
                    ("rl_hy_frn", "w_hy", "novel", "FR", "Hyouka Deluxe", 1),
                    ("rl_hy_frm", "w_hy", "manga", "FR", "Hyouka (Roman)", 2),
                    ("rl_lb", "w_lb", "manga", "FR", "Lonely Book (Roman)", 2)])
    s_hy = hy["series"]["rl_hy_frm"]
    eq("round C M: Hyouka (Roman) beside its JP manga origin and an FR novel main keeps name and medium",
       (s_hy["name"], s_hy["medium"]), ("Hyouka (Roman)", "manga"))
    rep_hy = {r["tome_id"]: r for r in hy["report"]}
    eq("round C M: reported held-medium", (rep_hy["rl_hy_frm"]["held"], rep_hy["rl_hy_frm"]["rules"]),
       ("held-medium", ""))
    eq("round C M: a free retag still applies (Lonely Book (Roman) -> novel)",
       (hy["series"]["rl_lb"]["name"], hy["series"]["rl_lb"]["medium"], rep_hy["rl_lb"]["rules"]),
       ("Lonely Book", "novel", "M"))
    from test_artifact import orig_mismatches
    hdb = sqlite3.connect(hy["path"])
    eq("round C M: orig_series_id contract clean", orig_mismatches(hdb), [])
    eq("round C M: one main line per (work, language, medium)", hdb.execute(
        """SELECT COUNT(*) FROM (SELECT tome_work_id, language, medium FROM series WHERE is_main=1
           GROUP BY 1,2,3 HAVING COUNT(*)>1)""").fetchone()[0], 0)
    hdb.close()

    # ---- round C (fix I3): a held-lookup revert that recreates a within-work clash holds the other line too --
    xf = rc_export(True, [("w1", "X: Foo"), ("w2", "X: Foo Again")],
                   [("rl_a", "w1", "manga", "EN", "X: Foo (Médias)", 5),
                    ("rl_b", "w1", "manga", "EN", "X: Foo (Médias) (Médias)", 1),
                    ("rl_c", "w2", "manga", "EN", "X: Foo", 2)])
    eq("round C I3: written names", {t: r["name"] for t, r in xf["series"].items()},
       {"rl_a": "X: Foo (Médias)", "rl_b": "X: Foo (Médias) (Médias)", "rl_c": "X: Foo"})
    eq("round C I3: held labels", {r["tome_id"]: r["held"] for r in xf["report"]},
       {"rl_a": "held-lookup", "rl_b": "held-clash"})

    # ---- round C held-origin (build 1): a licensed rename onto an origin-market line that is not its origin ----
    # A Condition Called Love: JA "(Médias)" 18 (held: renaming it clashes with the JA main line) and JA main 19;
    # the FR "(Médias)" line's origin is the JA Médias line. Rule W would write FR "X" -- the JA MAIN line's name,
    # a false pairing for the contract's status rule and Mangarr.
    ho = rc_export(True, [("w_x", "X")],
                   [("rl_xjm", "w_x", "manga", "JP", "X (Médias)", 18),
                    ("rl_xj", "w_x", "manga", "JP", "X", 19),
                    ("rl_xfr", "w_x", "manga", "FR", "X (Médias)", 18)])
    eq("round C held-origin: the FR line keeps its pipeline name and medium",
       (ho["series"]["rl_xfr"]["name"], ho["series"]["rl_xfr"]["medium"]), ("X (Médias)", "manga"))
    eq("round C held-origin: its orig_series_id is the JA Médias line",
       ho["series"]["rl_xfr"]["orig_series_id"], ho["series"]["rl_xjm"]["gcd_series_id"])
    rep_ho = {r["tome_id"]: r for r in ho["report"]}
    eq("round C held-origin: reported held-origin", (rep_ho["rl_xfr"]["held"], rep_ho["rl_xfr"]["rules"]),
       ("held-origin", ""))
    hodb = sqlite3.connect(ho["path"])
    eq("round C held-origin: no licensed line shares a name with an origin-market line other than its origin",
       hodb.execute("""SELECT COUNT(*) FROM series l JOIN series o
                       ON o.tome_work_id=l.tome_work_id AND o.medium=l.medium AND o.name=l.name
                       AND o.language IN ('ja','ko','zh') AND l.language NOT IN ('ja','ko','zh')
                       WHERE o.gcd_series_id IS NOT l.orig_series_id""").fetchone()[0], 0)
    hodb.close()

    # ---- round C born (ruling): a DNB-born line keeps its name; a Wikipedia line of the same work does not ----
    dn = rc_export(True, [("w_g", "Gate (novel series)")],
                   [("rl_dnb", "w_g", "light_novel", "DE", "Gate (novel series)", 2),
                    ("rl_wk", "w_g", "manga", "DE", "Gate (novel series) (Manga)", 2)], dnb_born=["rl_dnb"])
    eq("round C born: the DNB-keyed line keeps its disambiguator", dn["series"]["rl_dnb"]["name"],
       "Gate (novel series)")
    eq("round C born: control line renamed", dn["series"]["rl_wk"]["name"], "Gate (Manga)")

    # ---- round C carry_pairs from a real carry artifact (with and without series.country) ------------------
    gate = ([("w_g1", "Gate (novel series)"), ("w_g2", "Gate")],
            [("rl_g1", "w_g1", "manga", "EN", "Gate (novel series)", 1), ("rl_g2", "w_g2", "manga", "EN", "Gate", 3)])
    pair = [("Gate", "manga", "en", "EN", "w_g1"), ("Gate", "manhwa", "en", "EN", "w_g2")]
    eq("round C carry: no carry -> cross-work guard keeps the disambiguator",
       rc_export(True, *gate)["series"]["rl_g1"]["name"], "Gate (novel series)")
    eq("round C carry: a carry pair (same comic family, two works) releases the rename",
       rc_export(True, *gate, carry_rows=pair)["series"]["rl_g1"]["name"], "Gate")
    eq("round C carry: a carry without series.country maps language back to the market",
       rc_export(True, *gate, carry_rows=pair, carry_country=False)["series"]["rl_g1"]["name"], "Gate")
    eq("round C carry: a pair of ONE work is no pair",
       rc_export(True, *gate, carry_rows=[("Gate", "manga", "en", "EN", "w_g1")] * 2)["series"]["rl_g1"]["name"],
       "Gate (novel series)")

    # ---- reviewed base-drift allowances (2026-11-30: DNB's set re-cataloguing week) ------------------------
    # Each gate keeps tripping on unreviewed drift; an id a person reviewed and recorded with its reason passes.
    import test_artifact as TA
    rv_art = fixture_main_tie(artifact=True)
    rv_carry = rv_art + ".carry"
    shutil.copy(rv_art, rv_carry)
    RA, RC = sqlite3.connect(rv_art), sqlite3.connect(rv_carry)
    RC.execute("UPDATE series SET is_main=1 WHERE tome_id='rl_b_orig'")       # the carry's main
    RC.execute("UPDATE series SET is_main=0 WHERE tome_id='rl_a_kai'")
    RC.commit()
    RA.execute("UPDATE series SET is_main=1 WHERE tome_id='rl_a_kai'")        # lost to the LATER line
    RA.execute("UPDATE series SET is_main=0 WHERE tome_id='rl_b_orig'")
    RA.commit()
    eq("E1: a main lost to a later line is a regression without a reviewed reason",
       [r[:2] for r in TA.carried_regressions(RA, RC) if r[0] == "rl_b_orig"], [("rl_b_orig", "is_main lost")])
    TA.MAIN_LOSS_OK["rl_b_orig"] = "test: reviewed"
    try:
        eq("E1: MAIN_LOSS_OK explains the lost slot (and the alias rows that follow it)",
           [r for r in TA.carried_regressions(RA, RC) if r[0] == "rl_b_orig"], [])
    finally:
        del TA.MAIN_LOSS_OK["rl_b_orig"]
    # Alternative titles that are titles (2026-12-01): the policy bump explains the rows it drops, once
    RC.execute("INSERT INTO series_alias (gcd_series_id, alias, language, kind) SELECT gcd_series_id, 'Some Character', 'en', 'alias' FROM series WHERE tome_id='rl_e_later'")
    RC.execute("INSERT INTO series_alias (gcd_series_id, alias, language, kind) SELECT gcd_series_id, 'List of Kurogane chapters', 'en', 'official' FROM series WHERE tome_id='rl_e_later'")
    RC.execute("DELETE FROM meta WHERE key='alias_policy'")                 # the carry predates the policy
    RC.commit()
    # the artifact no longer carries the normalised form of a row it still has
    RA.execute("DELETE FROM series_alias WHERE alias='kurogane neuauflage' AND gcd_series_id=(SELECT gcd_series_id FROM series WHERE tome_id='rl_e_later')")
    RA.execute("DELETE FROM meta WHERE key='alias_policy'")
    RA.commit()
    eq("E1: without a policy bump the dropped alias rows are a regression",
       [r[:2] for r in TA.carried_regressions(RA, RC) if r[0] == "rl_e_later"], [("rl_e_later", "alias rows lost")])
    RA.execute("INSERT OR REPLACE INTO meta VALUES('alias_policy', '2')")
    RA.commit()
    eq("E1: under the bump, lost alias/official rows and the normalised form of a surviving row are explained",
       [r for r in TA.carried_regressions(RA, RC) if r[0] == "rl_e_later"], [])
    # a subtitle-cut head (here of kind line: heads of a work's own title inherit it) the carry had and the artifact
    # dropped, while the row it was cut from survives
    for d in (RA, RC):
        d.execute("INSERT INTO series_alias (gcd_series_id, alias, language, kind) SELECT gcd_series_id, 'Kurogane Zwei: Erstdruck', NULL, 'line' FROM series WHERE tome_id='rl_e_later'")
    RC.execute("INSERT INTO series_alias (gcd_series_id, alias, language, kind) SELECT gcd_series_id, 'Kurogane Zwei', NULL, 'line' FROM series WHERE tome_id='rl_e_later'")
    RA.commit(); RC.commit()
    eq("E1: under the bump, a lost subtitle-cut head of a surviving row is explained (even of kind line)",
       [r for r in TA.carried_regressions(RA, RC) if r[0] == "rl_e_later"], [])
    RC.execute("DELETE FROM series_alias WHERE alias='Kurogane Zwei'")
    RC.commit()
    RC.execute("INSERT INTO series_alias (gcd_series_id, alias, language, kind) SELECT gcd_series_id, 'Kurogane (Erstdruck)', NULL, 'line' FROM series WHERE tome_id='rl_e_later'")
    RC.commit()
    eq("E1: a lost line-kind row (a line's own name) is never explained by the bump",
       [r[:2] for r in TA.carried_regressions(RA, RC) if r[0] == "rl_e_later"], [("rl_e_later", "alias rows lost")])
    RC.execute("DELETE FROM series_alias WHERE alias IN ('Some Character', 'List of Kurogane chapters', 'Kurogane (Erstdruck)')")
    RC.commit()
    # the heading-cleaner fix (2026-12-01): a line's cut name ("<w> (<arc> (<romaji>)", the trim ate its ")") or the
    # name a deleted French ordinal left ("<w> (: <arc>)") is explained by the corrected name the line carries now
    def alias_row(d, x):
        d.execute("INSERT INTO series_alias (gcd_series_id, alias, language, kind) SELECT gcd_series_id, ?, NULL, 'line' "
                  "FROM series WHERE tome_id='rl_e_later'", (x,))
    for old, new in (("Kurogane (Arc (Iyashi-hen)", "Kurogane (Arc (Iyashi-hen))"),
                     ("Kurogane (: Kaze-hen)", "Kurogane (2de partie : Kaze-hen)")):
        alias_row(RC, old); alias_row(RA, new); RA.commit(); RC.commit()
        eq("E1: a corrected heading's old name %r is explained by %r" % (old, new),
           [r for r in TA.carried_regressions(RA, RC) if r[0] == "rl_e_later"], [])
        RA.execute("DELETE FROM series_alias WHERE alias=?", (new,)); RA.commit()
        eq("E1: ... and still lost when the line does not carry the corrected name",
           [r[:2] for r in TA.carried_regressions(RA, RC) if r[0] == "rl_e_later"], [("rl_e_later", "alias rows lost")])
        RC.execute("DELETE FROM series_alias WHERE alias=?", (old,)); RC.commit()
    # ... with the rows derived from it: the bare heading a line also ships (": <arc>") and normalize() forms
    for old, new in ((": Kaze-hen", "2de partie : Kaze-hen"), ("Kurogane (: Kaze-hen)", "Kurogane (2de partie : Kaze-hen)")):
        alias_row(RC, old); alias_row(RA, new)
    alias_row(RC, "kurogane kaze hen"); alias_row(RC, "kaze hen"); RA.commit(); RC.commit()
    eq("E1: ... and the bare heading and normalize() forms derived from the old name",
       [r for r in TA.carried_regressions(RA, RC) if r[0] == "rl_e_later"], [])
    for d in (RA, RC):
        d.execute("DELETE FROM series_alias WHERE alias IN (': Kaze-hen', '2de partie : Kaze-hen', 'Kurogane (: Kaze-hen)', "
                  "'Kurogane (2de partie : Kaze-hen)', 'kurogane kaze hen', 'kaze hen')")
        d.commit()
    # a row replaced by the same text in other capitals (2026-12-13, the first weekly build): the export keeps one
    # row per lower-cased text (to_mangarr's `seen`) and lookups ignore case (idx_alias_alias_nc), so which capitals
    # ship follows the order of the candidates -- a new title "Kurogane Zwei 01" takes the row that was the
    # normalize() form "kurogane zwei 01" of a hyphenated one. Nothing a lookup finds is lost. No policy bump here
    # (a bump explains a normalize() form by itself): the carry is given the artifact's policy for these checks.
    RC.execute("INSERT OR REPLACE INTO meta VALUES('alias_policy', '2')")
    alias_row(RC, "kurogane zwei 01"); alias_row(RA, "Kurogane Zwei 01"); RA.commit(); RC.commit()
    named = lambda: any("'kurogane zwei 01'" in r[2] for r in TA.carried_regressions(RA, RC) if r[0] == "rl_e_later")
    eq("E1: a row the line still carries in other capitals is not lost", named(), False)
    RA.execute("DELETE FROM series_alias WHERE alias='Kurogane Zwei 01'"); RA.commit()
    eq("E1: ... and lost when no row of the line reads the same without case", named(), True)
    RC.execute("DELETE FROM series_alias WHERE alias='kurogane zwei 01'")
    RC.execute("DELETE FROM meta WHERE key='alias_policy'"); RC.commit()
    # the German retirement gate (2026-11-30, gate semantics): a carried DE volume whose ISBN this artifact exports
    # under the id its redirect names is the same book re-keyed -- moved, not retired (DNB's set re-cataloguing
    # re-keys dozens in a week); one whose ISBN is gone, or redirected to a line, counts
    RC.execute("UPDATE volumes SET isbn13='9783000000011' WHERE tome_id='v_rl_e_later_1'")
    RC.commit()
    RA.execute("DELETE FROM volumes WHERE tome_id='v_rl_e_later_1'")
    RA.commit()
    de_label = "more than %d carried German volumes retired in one build" % 0
    saved_max, TA.MAX_RETIRED_DE_VOLUMES = TA.MAX_RETIRED_DE_VOLUMES, 0
    try:
        TA.FAILS.clear()
        with contextlib.redirect_stdout(io.StringIO()):
            TA.run_ids(rv_art, rv_carry)
        eq("a DE volume whose ISBN is gone trips the gate", de_label in TA.FAILS, True)
        sid = RA.execute("SELECT gcd_series_id FROM series WHERE tome_id='rl_e_later'").fetchone()[0]
        RA.execute("INSERT INTO volumes (gcd_series_id, volume_number, isbn13, tome_id) VALUES (?, 1, '9783000000011', 'v_rl_e_later_1_rekeyed')", (sid,))
        RA.execute("INSERT INTO id_redirect (old_tome_id, new_tome_id, entity, reason) VALUES ('v_rl_e_later_1', 'v_rl_e_later_1_rekeyed', 'volume', 'correction')")
        RA.commit()
        TA.FAILS.clear()
        with contextlib.redirect_stdout(io.StringIO()):
            TA.run_ids(rv_art, rv_carry)
        eq("a re-keyed DE volume (its ISBN exported under the redirect target) is not retired", de_label in TA.FAILS, False)
        RA.execute("UPDATE volumes SET isbn13='9783000000028' WHERE tome_id='v_rl_e_later_1_rekeyed'")
        RA.commit()
        TA.FAILS.clear()
        with contextlib.redirect_stdout(io.StringIO()):
            TA.run_ids(rv_art, rv_carry)
        eq("a redirect to a volume of another ISBN still counts as retired", de_label in TA.FAILS, True)
    finally:
        TA.MAX_RETIRED_DE_VOLUMES = saved_max
        TA.FAILS.clear()
    # within-work same-name lines: a NEW duplicate group fails -- unless reviewed
    row = RA.execute("SELECT * FROM series WHERE tome_id='rl_e_later'").fetchone()
    cols = [r[1] for r in RA.execute("PRAGMA table_info(series)")]
    d = dict(zip(cols, row))
    d["gcd_series_id"] = RA.execute("SELECT MAX(gcd_series_id) + 1 FROM series").fetchone()[0]
    d["tome_id"] = "rl_dup_test"
    RA.execute("INSERT INTO series(%s) VALUES(%s)" % (",".join(d), ",".join("?" * len(d))), list(d.values()))
    RA.commit()
    dup_label = "lines of one work, language and medium sharing a name (new or grown)"
    dup_key = (d["tome_work_id"], d["language"], d["medium"], d["name"].lower())
    TA.FAILS.clear()
    with contextlib.redirect_stdout(io.StringIO()):
        TA.name_collisions(RA, RC)
    eq("a new same-name pair trips the round C name gate", dup_label in TA.FAILS, True)
    TA.NAME_DUP_OK[dup_key] = "test: reviewed"
    try:
        TA.FAILS.clear()
        with contextlib.redirect_stdout(io.StringIO()):
            TA.name_collisions(RA, RC)
        eq("NAME_DUP_OK passes the reviewed pair", dup_label in TA.FAILS, False)
    finally:
        del TA.NAME_DUP_OK[dup_key]
        TA.FAILS.clear()
    RA.close()
    RC.close()

    # ---- the author field is a name: a trailing note that is not one goes (2026-12-07) --------------------
    # opentome-2026-12-07 showed works under "Sei Ito (author)", "Sei Ito ( 1-41)", "Sei Ito (Mori Aki" ...
    from to_mangarr import _first_author
    fa = lambda *names: _first_author(json.dumps(list(names)))
    # what the person did as a creator of the work, which volumes or years, which series -- the forms the author
    # claims of that day carry
    for note in ("author", "story", "original story", "composition", "storyboards",
                 " 1\u201341", "1\u2013130", " 1", "vol. 1\u20136", "1968\u20132021", "131\u2013present", "vol. 42\u2013",
                 "1 & 2", "2\u20134", "vol. 5, 7\u2013", "2021\u2013present", "File and Case series", "other series",
                 "1-41", "Story", "Vol. 3"):
        eq("author: a trailing '(%s)' is not part of the name" % note, fa("Sei Ito (%s)" % note, "Mori Aki"), "Sei Ito")
    # review 2026-12-07: a note that says the person is NOT the work's creator stays -- four works list one name
    # only, "(collaboration)" or "(cooperation)", the artist being in another field, and the note is all that says so
    for note in ("collaboration", "cooperation", "supervision", "original concept", "concept works"):
        eq("author: '(%s)' says the name is not the creator's and stays" % note,
           fa("Sei Ito (%s)" % note, "Mori Aki"), "Sei Ito (%s)" % note)
    for name in ("Sei Ito (Mori Aki)", "Lamp (Paper Lantern-P)", "Sei Ito (as Mori Aki)", "Lamp500", "Code:000",
                 "Sei Ito", "Sei (Mori) Ito", "Sei Ito (Story Teller)", "Sei Ito (Author Lamp)", "Sei Ito (2nd Lamp)",
                 "Lamp (Kuroseries)"):
        eq("author: '%s' is kept as it is" % name, fa(name), name)
    eq("author: an unbalanced tail is cut", fa("Sei Ito (Mori Aki"), "Sei Ito")
    eq("author: ... and the note before it goes too", fa("Sei Ito (story) (Mori Aki"), "Sei Ito")
    eq("author: ... however deep it was cut", fa("Sei Ito (Mori Aki (Lamp)"), "Sei Ito")
    eq("author: two notes in a row both go", fa("Sei Ito (story) (1\u20136)"), "Sei Ito")
    eq("author: a note after a second name keeps the name", fa("Sei Ito (Mori Aki) (story)"), "Sei Ito (Mori Aki)")
    eq("author: an entry that is only a note is not a name", fa("(story)", "(1994-1998)", "Mori Aki (story)"), "Mori Aki")
    eq("author: a nested template's leftovers still go", fa("Sei Ito ({{nowrap| 1-41}})"), "Sei Ito")
    eq("author: nothing but notes is no author", fa("(story)", "(vol. 1)"), None)
    eq("author: an entry that is only a bracket is not a name, whatever is in it", fa("(Mori Aki)", "(collaboration)", "Sei Ito"),
       "Sei Ito")

    if FAILS:
        print("FAILED: " + ", ".join(FAILS))
        sys.exit(1)
    print("to_mangarr ok")


def fixture_redirect_carry():
    tmp = tempfile.mkdtemp(prefix="opentome-redirect-")
    src_path, out_path, carry = (os.path.join(tmp, n) for n in ("pipeline.db", "artifact.sqlite", "carry.sqlite"))
    db = sqlite3.connect(src_path)
    db.executescript(open(os.path.join(ROOT, "schema", "schema.sql"), encoding="utf8").read())
    db.execute("INSERT INTO work(id,primary_title,created_at,updated_at) VALUES('w_r','Redirect Work','x','x')")
    db.execute("""INSERT INTO release_line(id,work_id,medium,market,language,created_at,updated_at)
                 VALUES('rl_new','w_r','manga','DE','de','x','x')""")
    db.execute("""INSERT INTO volume(id,release_line_id,number,isbn13,release_date,release_date_precision,
                  release_date_type,created_at,updated_at)
                  VALUES('v_new1','rl_new','1','9783753935874','2026-11','month','projected','x','x')""")
    db.execute("INSERT INTO id_redirect VALUES('rl_old','rl_new','release_line','correction','x')")
    db.execute("INSERT INTO id_redirect VALUES('rl_older','rl_old','release_line','correction','x')")
    db.execute("INSERT INTO id_redirect VALUES('rl_twin','rl_new','release_line','duplicate_merge','x')")
    db.execute("""INSERT INTO meta VALUES('dnb:degraded','{"reason": "HTTP 502"}')""")
    db.execute("""INSERT INTO meta VALUES('dnb:offline','{"reason": "unreachable"}')""")
    db.execute("""INSERT INTO meta VALUES('krcn:ids','{"works": ["w_r"], "created": ["w_r"], "lines": {"rl_new": "loc"}}')""")
    db.execute("""INSERT INTO meta VALUES('loc:degraded','{"reason": "LadderExhausted"}')""")
    db.commit()
    c = sqlite3.connect(carry)
    c.execute("CREATE TABLE id_map (opentome_id TEXT PRIMARY KEY, int_id INTEGER UNIQUE NOT NULL, kind TEXT NOT NULL)")
    c.execute("INSERT INTO id_map VALUES('rl_old', 424242, 'release_line')")
    c.execute("INSERT INTO id_map VALUES('rl_twin', 555555, 'release_line')")
    c.commit()
    real_dir = corr.DIR
    corr.DIR = tempfile.mkdtemp(prefix="opentome-nocorr-")      # no corrections in play
    try:
        export(src_path, out_path, carry)
    finally:
        corr.DIR = real_dir
    out = sqlite3.connect(out_path)
    sid = out.execute("SELECT gcd_series_id FROM series WHERE tome_id='rl_new'").fetchone()[0]
    rtype = out.execute("SELECT release_date_type FROM volumes WHERE tome_id='v_new1'").fetchone()[0]
    red = {o: (n, e, oi) for o, n, e, oi in out.execute(
        "SELECT old_tome_id, new_tome_id, entity, old_series_id FROM id_redirect")}
    idmap = {o: (i, k) for o, i, k in out.execute("SELECT opentome_id, int_id, kind FROM id_map")}
    FIX_META["dnb_degraded"] = (out.execute("SELECT value FROM meta WHERE key='dnb_degraded'").fetchone() or [None])[0]
    for k in ("krcn_ids", "loc_degraded", "dnb_offline", "attribution", "source"):
        FIX_META[k] = (out.execute("SELECT value FROM meta WHERE key=?", (k,)).fetchone() or [None])[0]
    markets = json.loads(out.execute("SELECT value FROM meta WHERE key='markets'").fetchone()[0])
    return sid, rtype, red, idmap, markets


def fixture_krcn():
    """A LoC-born EN line (krcn_line, exported) whose line_name claims are a Wikipedia one inserted
    FIRST and the builder's; a held line; a library claim the export must never carry."""
    import build_krcn as BK, krcn_identity as KI, test_artifact as TA
    from load import _id
    tmp = tempfile.mkdtemp(prefix="opentome-krcn-")
    src_path, out_path = os.path.join(tmp, "pipeline.db"), os.path.join(tmp, "artifact.sqlite")
    db = sqlite3.connect(src_path)
    db.executescript(open(os.path.join(ROOT, "schema", "schema.sql"), encoding="utf8").read())
    db.executescript(BK.STAGING_DDL)
    db.execute("INSERT INTO work(id,primary_title,created_at,updated_at) VALUES('w_k','Solo Leveling','x','x')")
    db.execute("INSERT INTO work(id,primary_title,created_at,updated_at) VALUES('w_o','Other Work','x','x')")
    db.execute("INSERT INTO work(id,primary_title,created_at,updated_at) VALUES('w_c','Corr Work','x','x')")
    for rid, wid, pub in (("rl_lib", "w_k", "Yen Press"), ("rl_wiki", "w_o", "Yen Press"), ("rl_lib2", "w_k", None),
                          ("rl_corr", "w_c", "Yen Press")):
        db.execute("""INSERT INTO release_line(id,work_id,medium,market,language,publisher,created_at,updated_at)
                      VALUES(?,?,'manhwa','EN','en',?,'x','x')""", (rid, wid, pub))
    # the renamed line's work in its origin market: a main run (2 volumes) and the short-story line the renamed
    # line was paired with by its source name
    for rid in ("rl_corr_ko_main", "rl_corr_ko_ss"):
        db.execute("""INSERT INTO release_line(id,work_id,medium,market,language,publisher,created_at,updated_at)
                      VALUES(?,'w_c','manhwa','KR','ko','Pub','x','x')""", (rid,))
    for vid, rid, n in (("v_ckm1", "rl_corr_ko_main", "1"), ("v_ckm2", "rl_corr_ko_main", "2"),
                        ("v_cks1", "rl_corr_ko_ss", "1")):
        db.execute("""INSERT INTO volume(id,release_line_id,number,created_at,updated_at)
                      VALUES(?,?,?,'x','x')""", (vid, rid, n))
    for rid, name, src, url, lic in (("rl_lib", "Wiki Name", "wikipedia", "https://en.wikipedia.org/wiki/X", "facts_only"),
                                     ("rl_lib", "Solo Leveling", "loc", "https://lccn.loc.gov/2020950228", "us_gov_pd"),
                                     ("rl_lib2", "Stale Name", "opentome", None, "open"),
                                     ("rl_lib2", "Omniscient Reader", "loc", "https://lccn.loc.gov/2021011111", "us_gov_pd"),
                                     ("rl_wiki", "Wiki Line", "wikipedia", "https://en.wikipedia.org/wiki/Y", "facts_only"),
                                     # a name override (corrections/lines.json, 2026-12-04) after the source's claim
                                     ("rl_corr", "Corr Work (Short story collections)", "wikipedia",
                                      "https://en.wikipedia.org/wiki/Z", "facts_only"),
                                     ("rl_corr", "Corr Work (Short Story Collection)", "correction",
                                      "https://example.org/ss", "facts_only"),
                                     ("rl_corr_ko_main", "Corr Work", "wikipedia",
                                      "https://en.wikipedia.org/wiki/Z", "facts_only"),
                                     ("rl_corr_ko_ss", "Corr Work (Short story collections)", "wikipedia",
                                      "https://en.wikipedia.org/wiki/Z", "facts_only")):
        db.execute("INSERT INTO claim VALUES('release_line',?,'line_name',?,?,?,?,'x','')", (rid, name, src, url, lic))
    db.execute("""INSERT INTO volume(id,release_line_id,number,isbn13,created_at,updated_at)
                  VALUES('v_lib1','rl_lib','1','9781975319434','x','x')""")
    db.execute("""INSERT INTO claim VALUES('volume','v_lib1','isbn13_alt','9781975399990','loc',
                  'https://lccn.loc.gov/2020950228','us_gov_pd','x','')""")
    held = "loc:2099000001"
    db.execute("""INSERT INTO krcn_line(key,source,market,rl_id,carried,work,name,publisher,role,exported,target)
                  VALUES('loc:2021000001','loc','EN','rl_wiki',0,'w_o','Merged Lib Title','Lib Pub',
                         'merged',1,'rl_wiki')""")
    db.execute("""INSERT INTO krcn_line(key,source,market,rl_id,carried,work,name,publisher,role,exported)
                  VALUES('loc:2020950228','loc','EN','rl_lib',0,'w_k','Solo Leveling','Ize Press','new_work',1)""")
    db.execute("""INSERT INTO krcn_line(key,source,market,rl_id,carried,work,name,publisher,role,exported)
                  VALUES('loc:2021011111','loc','EN','rl_lib2',0,'w_k','Omniscient Reader','Ize Press','new_work',1)""")
    db.execute("""INSERT INTO krcn_line(key,source,market,rl_id,carried,work,name,publisher,role,exported)
                  VALUES(?,'loc','EN',NULL,0,NULL,'Held Title','Ize Press','held',0)""", (held,))
    db.execute("INSERT INTO meta VALUES('krcn:ids',?)", (json.dumps(
        {"works": ["w_k", "w_gone"], "created": ["w_k"], "lines": {"rl_lib": "loc", "rl_lib2": "loc", _id("rl_", held): "loc"}}),))
    db.commit()
    real_dir = corr.DIR
    corr.DIR = tempfile.mkdtemp(prefix="opentome-nocorr-")
    try:
        export(src_path, out_path)
    finally:
        corr.DIR = real_dir
    out = sqlite3.connect(out_path)
    r = {"K": KI.read_carry(out_path),
         "line_alias": out.execute("""SELECT a.alias FROM series_alias a JOIN series s USING(gcd_series_id)
                                      WHERE s.tome_id='rl_lib2' AND a.kind='line'""").fetchone()[0],
         "alt_found": out.execute("""SELECT (SELECT COUNT(*) FROM volumes WHERE isbn13='9781975399990' OR isbn10='9781975399990')
                                     + (SELECT COUNT(*) FROM volumes_special WHERE isbn13='9781975399990')""").fetchone()[0],
         "krcn_lines": json.loads(out.execute("SELECT value FROM meta WHERE key='krcn_lines'").fetchone()[0]),
         "corr_orig": out.execute("""SELECT o.tome_id FROM series s JOIN series o ON o.gcd_series_id=s.orig_series_id
                                     WHERE s.tome_id='rl_corr'""").fetchone(),
         "corr_alias": {a for (a,) in out.execute("""SELECT a.alias FROM series_alias a JOIN series s USING(gcd_series_id)
                                                     WHERE s.tome_id='rl_corr'""")}}
    out.close()
    n = len(TA.FAILS)
    with contextlib.redirect_stdout(io.StringIO()):
        TA.run_krcn_licence(out_path, src_path)
    r["alt_gate"] = TA.FAILS[n:]
    c = sqlite3.connect(src_path)
    c.execute("DELETE FROM claim WHERE field='isbn13_alt'")
    c.commit()
    c.close()
    n = len(TA.FAILS)
    TA.run_krcn_licence(out_path, src_path)
    r["licence_fails"] = TA.FAILS[n:]
    # the same artifact with the held line's id put back into meta.krcn_ids: R6 must fail
    out = sqlite3.connect(out_path)
    out.execute("UPDATE meta SET value=? WHERE key='krcn_ids'",
                (json.dumps({"works": ["w_k"], "lines": {_id("rl_", held): "loc"}}),))
    out.commit()
    out.close()
    n = len(TA.FAILS)
    with contextlib.redirect_stdout(io.StringIO()):      # the expected FAIL line stays out of the log
        TA.run_krcn_licence(out_path, src_path)
    r["r6_fails"] = TA.FAILS[n:]
    del TA.FAILS[:]
    return r


def fixture_roman_continuity():
    """A library-born work whose romanised title left the catalogue (DNB drops a publisher-supplied 240 once
    it catalogues the volume) while the carry still ships it; a Wikipedia work in the same position; a carried
    romanised alias that is another work's title; a curated removal. -> {name: {tome_id: [(alias, language, kind)]}}"""
    import build_krcn as BK
    tmp = tempfile.mkdtemp(prefix="opentome-roman-")
    src_path = os.path.join(tmp, "pipeline.db")
    db = sqlite3.connect(src_path)
    db.executescript(open(os.path.join(ROOT, "schema", "schema.sql"), encoding="utf8").read())
    db.executescript(BK.STAGING_DDL)
    for wid, t in (("w_k", "Love so pure"), ("w_o", "Other Work"), ("w_j", "Wiki Manga")):
        db.execute("INSERT INTO work(id,primary_title,created_at,updated_at) VALUES(?,?,'x','x')", (wid, t))
    for rid, wid, market, lang, medium, src in (("rl_de", "w_k", "DE", "de", "manhwa", "dnb"), ("rl_en", "w_k", "EN", "en", "manhwa", "loc"),
                                                ("rl_o", "w_o", "EN", "en", "manhwa", "loc"), ("rl_j", "w_j", "EN", "en", "manga", None)):
        db.execute("""INSERT INTO release_line(id,work_id,medium,market,language,publisher,created_at,updated_at)
                      VALUES(?,?,?,?,?,NULL,'x','x')""", (rid, wid, medium, market, lang))
        if src:
            db.execute("""INSERT INTO krcn_line(key,source,market,rl_id,carried,work,name,publisher,role,exported)
                          VALUES(?,?,?,?,1,?,?,NULL,'new_work',1)""", (src + ":" + rid, src, market, rid, wid,
                                                                      db.execute("SELECT primary_title FROM work WHERE id=?", (wid,)).fetchone()[0]))
    db.execute("INSERT INTO work_title VALUES('w_k','ko','Ji go ji sun','romanized')")      # the 240 form is gone
    db.execute("INSERT INTO meta VALUES('krcn:ids',?)", (json.dumps(
        {"works": ["w_k", "w_o"], "created": [], "lines": {"rl_de": "dnb", "rl_en": "loc", "rl_o": "loc"}}),))
    db.commit()
    db.close()

    def exp(name, carry=None, corrections=None):
        out_path = os.path.join(tmp, name)
        real_dir, corr.DIR = corr.DIR, tempfile.mkdtemp(prefix="opentome-nocorr-", dir=tmp)
        if corrections:
            with open(os.path.join(corr.DIR, "aliases.json"), "w", encoding="utf8") as f:
                json.dump(corrections, f)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                export(src_path, out_path, carry)
        finally:
            corr.DIR = real_dir
        o = sqlite3.connect(out_path)
        got = {}
        for t, a, l, k in o.execute("""SELECT s.tome_id, a.alias, a.language, a.kind FROM series_alias a
                                       JOIN series s USING(gcd_series_id) WHERE a.kind<>'line' ORDER BY 1, 2"""):
            got.setdefault(t, []).append((a, l, k))
        meta = dict(o.execute("SELECT key, value FROM meta WHERE key IN ('romanised_aliases_carried', 'original_aliases_carried')"))
        o.close()
        return out_path, got, meta

    first, a0, _ = exp("a0.sqlite")
    carry = os.path.join(tmp, "carry.sqlite")
    shutil.copy(first, carry)
    c = sqlite3.connect(carry)
    sid = dict(c.execute("SELECT tome_id, gcd_series_id FROM series"))
    c.executemany("INSERT INTO series_alias VALUES(?,?,?,?)", [
        (sid["rl_de"], "Jigojisun", "ko", "romanized"), (sid["rl_en"], "Jigojisun", "ko", "romanized"),
        (sid["rl_en"], "JI GO JI SUN", "ko", "romanized"),          # another spelling of a row the build still makes
        (sid["rl_de"], "Other Work", "ko", "romanized"),            # another work's own title
        (sid["rl_de"], "Old Official", "ko", "official"),           # the original's own-script title (2026-11-23: carried too)
        (sid["rl_de"], "Alte Ausgabe", "de", "official"),           # the edition's own-language title: a title fix stays E1's
        (sid["rl_j"], "Wiki Romaji", "ja", "romanized")])           # not a library-born work
    c.commit()
    c.close()
    _, a1, m1 = exp("a1.sqlite", carry)
    _, a2, m2 = exp("a2.sqlite", carry, [{"line": "rl_en", "alias": "Jigojisun", "remove": True,
                                           "source_url": "https://example.org/x", "checked": "2026-11-06"}])
    # a carry made under alias policy 2: a title's normalize() form is a row of its own, kind 'search'
    carry3 = os.path.join(tmp, "carry3.sqlite")
    shutil.copy(carry, carry3)
    c = sqlite3.connect(carry3)
    c.executemany("INSERT INTO series_alias VALUES(?,?,?,?)", [
        (sid["rl_de"], "Ji-go: Jisun 01", "ko", "romanized"), (sid["rl_de"], "ji go jisun 01", "ko", "search"),
        (sid["rl_de"], "J", "ko", "romanized")])                    # a form of one character is no search key
    c.commit()
    c.close()
    _, a3, _ = exp("a3.sqlite", carry3)
    shutil.rmtree(tmp, ignore_errors=True)
    return {"cold": a0, "carried": a1, "removed": a2, "meta": m1, "meta_removed": m2, "search": a3}


def fixture_omnibus_flag():
    """Lines that say they are an omnibus without saying which original volumes each book holds: by their own
    name (a Wikipedia section heading) or by the catalogue's line format (DNB's edition statement).
    -> ({tome_id: (is_omnibus, volumes with a composition)}, meta)"""
    tmp = tempfile.mkdtemp(prefix="opentome-omni-")
    src_path, out_path = os.path.join(tmp, "pipeline.db"), os.path.join(tmp, "artifact.sqlite")
    db = sqlite3.connect(src_path)
    db.executescript(open(os.path.join(ROOT, "schema", "schema.sql"), encoding="utf8").read())
    db.execute("INSERT INTO work(id,primary_title,created_at,updated_at) VALUES('w_a','Sample Saga','x','x')")
    db.execute("INSERT INTO work(id,primary_title,created_at,updated_at) VALUES('w_b','Omnibus Tales','x','x')")
    # per line: (volumes, pages each) -- the main line has 8 thin books; a deluxe line of 4 thick books collects,
    # one of 7 thick books does not (not clearly fewer), one of 4 thin books does not, one with 2 known page
    # counts cannot be told
    shape = {"rl_main": (8, 190), "rl_dlx": (4, 400), "rl_dlx7": (7, 400), "rl_dlx_thin": (4, 200), "rl_dlx_few": (4, None)}
    rows = (("rl_main", "w_a", "EN", "en", None, None), ("rl_omni", "w_a", "EN", "en", None, "Sample Saga (Omnibus edition)"),
            ("rl_2in1", "w_a", "EN", "en", None, "Sample Saga (2014 English release (2-in-1 Edition)"),
            ("rl_big", "w_a", "EN", "en", None, "Sample Saga (VizBig edition)"),
            ("rl_fr", "w_a", "FR", "fr", None, "Sample Saga (Édition intégrale)"),
            ("rl_frd", "w_a", "FR", "fr", None, "Sample Saga (Volumes doubles)"),
            ("rl_de", "w_a", "DE", "de", "omnibus", "Sample Saga"),              # DNB: the edition statement said so
            ("rl_dem", "w_a", "DE", "de", None, "Sample saga massiv"),
            ("rl_comp", "w_a", "EN", "en", None, "Sample Saga (Collected)"),     # says what each book holds
            ("rl_dlx", "w_a", "EN", "en", None, "Sample Saga (Deluxe edition)"),
            ("rl_dlx7", "w_a", "EN", "en", None, "Sample Saga (Perfect edition)"),
            ("rl_dlx_thin", "w_a", "EN", "en", None, "Sample Saga (Kanzenban edition)"),
            ("rl_dlx_few", "w_a", "EN", "en", None, "Sample Saga (Collector's edition)"),
            ("rl_dld", "w_a", "DE", "de", "deluxe", "Sample Saga Deluxe"),
            ("rl_dbl", "w_a", "EN", "en", None, "Sample Saga (English double issues)"),
            ("rl_box", "w_a", "EN", "en", None, "Sample Saga (Box sets)"),
            ("rl_b", "w_b", "EN", "en", None, None), ("rl_bd", "w_b", "EN", "en", None, "Omnibus Tales (Deluxe edition)"))
    for rid, wid, market, lang, fmt, name in rows:
        db.execute("""INSERT INTO release_line(id,work_id,medium,market,language,format,created_at,updated_at)
                      VALUES(?,?,'manga',?,?,?,'x','x')""", (rid, wid, market, lang, fmt))
        if name:
            db.execute("""INSERT INTO claim(entity,entity_id,field,value,source,licence,retrieved_at)
                          VALUES('release_line',?,'line_name',?,'wikipedia','facts_only','x')""", (rid, name))
        n_vols, pp = shape.get(rid, (2, None))
        for k in range(1, n_vols + 1):
            num = str(k)
            db.execute("""INSERT INTO volume(id,release_line_id,number,release_date,release_date_precision,
                                            created_at,updated_at) VALUES(?,?,?,?,'day','x','x')""",
                       ("v_%s_%s" % (rid, num), rid, num, "2020-01-%02d" % k))
            if pp and (rid != "rl_dlx_few" or k <= 2):          # resolved page counts (the export reads `resolution`)
                db.execute("INSERT INTO resolution(entity,entity_id,field,value,confidence,basis) VALUES('volume',?,'page_count',?,1.0,'single_source')",
                           ("v_%s_%s" % (rid, num), str(pp)))
    db.execute("INSERT INTO composition(volume_id,contains,ref_list) VALUES('v_rl_comp_1','volume','[1, 2]')")
    db.execute("INSERT INTO composition(volume_id,contains,ref_list) VALUES('v_rl_omni_1','chapter','[1, 2, 3]')")
    db.commit()
    db.close()
    real_dir, corr.DIR = corr.DIR, tempfile.mkdtemp(prefix="opentome-nocorr-", dir=tmp)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            export(src_path, out_path)
    finally:
        corr.DIR = real_dir
    o = sqlite3.connect(out_path)
    got = {t: (om, n) for t, om, n in o.execute("""SELECT s.tome_id, s.is_omnibus, (SELECT COUNT(*) FROM volumes v
               WHERE v.gcd_series_id=s.gcd_series_id AND v.composition IS NOT NULL) FROM series s""")}
    meta = dict(o.execute("SELECT key, value FROM meta WHERE key IN ('omnibus_lines','omnibus_lines_named')"))
    o.close()
    shutil.rmtree(tmp, ignore_errors=True)
    return got, meta


LAST_MONTH = (datetime.date.today().replace(day=1) - datetime.timedelta(days=1)).strftime("%Y-%m")


def fixture_main_tie(artifact=False):
    """The main-line tie-break (2026-11-26): among a group's lines that are equally (un)named after the
    work and equally big, the one whose first dated volume shipped earliest is main -- the original run,
    not the sequel or the reissue the id order happened to favour (Kei Toume's Kurogane: "Kurogane Kai
    volumes", 2018, rl_52b4… sorted before "Kurogane volumes", 1996, rl_5a2e…)."""
    tmp = tempfile.mkdtemp(prefix="opentome-maintie-", dir=os.path.join(ROOT, "build"))
    src_path = os.path.join(tmp, "pipeline.db")
    db = sqlite3.connect(src_path)
    db.executescript(open(os.path.join(ROOT, "schema", "schema.sql"), encoding="utf8").read())
    db.execute("INSERT INTO work(id,primary_title,created_at,updated_at) VALUES('w_k','Kurogane','x','x')")
    LINES = [  # rid, medium, market, lang, line name, [(number, date)]
        ("rl_a_kai", "manga", "JP", "ja", "Kurogane Kai volumes", [(1, "2018-03-19"), (2, "2018-09-19"), (3, "2019-03-19"), (4, "2019-09-19"), (5, "2020-03-19")]),
        ("rl_b_orig", "manga", "JP", "ja", "Kurogane volumes", [(1, "1996-08-21"), (2, "1996-12-14"), (3, "1998-02-20"), (4, "1999-02-19"), (5, "2001-10-20")]),
        ("rl_c_named", "manga", "FR", "fr", "Kurogane", [(1, "2010-01-01")]),
        ("rl_d_bigger", "manga", "FR", "fr", "Kurogane (Première édition)", [(1, "2005-01-01"), (2, "2005-06-01")]),
        ("rl_e_later", "manga", "DE", "de", "Kurogane (Neuauflage)", [(1, "2015-01-01")]),
        ("rl_f_undated", "manga", "DE", "de", "Kurogane (Erstausgabe)", [(1, None)]),
        ("rl_g_undated", "manga", "ES", "es", "Kurogane (Edición deluxe)", [(1, None)]),
        ("rl_h_announced", "manga", "ES", "es", "Kurogane (Edición coleccionista)", [(1, "2099-12")]),
        ("rl_i_en", "manga", "EN", "en", "Kurogane", [(1, "2006-05-01"), (2, "2006-09-01")]),
        # tagged manga upstream, written as a novel by the display plan ("(Roman)" names the medium, rule M):
        # earliest of the Japanese group, but it is not a candidate for a slot in a group it is not written in
        ("rl_j_novel", "manga", "JP", "ja", "Kurogane (Roman)", [(1, "1990-01-01"), (2, "1990-06-01"), (3, "1991-01-01"), (4, "1991-06-01"), (5, "1992-01-01")]),
        # 2026-12-01: a DNB announcement for a month that has since begun ("2026-12", projected) compared as shipped
        # at midnight UTC and took Chainsaw Man's German slot from the carried main (E1 failed the publish run an
        # hour after the build-only run passed). A projected date is never a shipping date, whatever the day.
        ("rl_m_year", "manga", "IT", "it", "Kurogane (Edizione)", [(1, "2022")]),
        ("rl_n_projected", "manga", "IT", "it", "Kurogane (Ristampa)", [(1, LAST_MONTH, "projected")]),
    ]
    for rid, medium, market, lang, lname, vols in LINES:
        db.execute("""INSERT INTO release_line(id,work_id,medium,market,language,created_at,updated_at)
                      VALUES(?,'w_k',?,?,?,'x','x')""", (rid, medium, market, lang))
        for n, date, *rtype in vols:
            precision = {4: "year", 7: "month"}.get(len(date), "day") if date else None
            db.execute("""INSERT INTO volume(id,release_line_id,number,release_date,release_date_precision,
                          release_date_type,created_at,updated_at) VALUES(?,?,?,?,?,?,'x','x')""",
                       ("v_%s_%d" % (rid, n), rid, str(n), date, precision,
                        rtype[0] if rtype else ("projected" if (date or "") > "2090" else "published")))
        db.execute("""INSERT INTO claim(entity,entity_id,field,value,source,licence,retrieved_at)
                      VALUES('release_line',?,'line_name',?,'wikipedia','facts_only','x')""", (rid, lname))
    db.commit()
    db.close()
    out = os.path.join(tmp, "artifact.sqlite")
    real_dir, corr.DIR = corr.DIR, tempfile.mkdtemp(prefix="opentome-nocorr-", dir=tmp)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            export(src_path, out)
    finally:
        corr.DIR = real_dir
    if artifact:
        return out
    o = sqlite3.connect(out)
    main = {t: m for t, m in o.execute("SELECT tome_id, is_main FROM series")}
    main["_medium"] = dict(o.execute("SELECT tome_id, medium FROM series"))
    o.close()
    return main


def fixture_main_kept():
    """The carried main line and a sibling that grew (2026-12-31: Re:Zero's third manga arc, 11 volumes, lost the slot
    and the work's titles when a twelfth volume of the fourth was announced, and E1 stopped the build).
    -> is_main per line in the carry, in the build after it, and in the same build without a carry."""
    import test_artifact as TA
    tmp = tempfile.mkdtemp(prefix="opentome-mainkept-", dir=os.path.join(ROOT, "build"))
    LINES = [  # rid, market, lang, line name in the carry / now, dates in the carry, dates added since
        ("rl_arc3", "EN", "en", "Zanka (Arc 3)", None, ["2017-10-31", "2018-01-30"], []),
        ("rl_arc4", "EN", "en", "Zanka (Arc 4)", None, ["2021-01-26", "2021-12-28"], ["2099-06-22"]),
        ("rl_de_late", "DE", "de", "Zanka (Neuauflage)", None, ["2015-01-01", "2015-06-01"], []),
        ("rl_de_first", "DE", "de", "Zanka (Erstausgabe)", None, ["2005-01-01"], ["2005-06-01", "2006-01-01"]),
        ("rl_fr_late", "FR", "fr", "Zanka (Perfect)", None, ["2015-01-01", "2015-06-01"], []),
        ("rl_fr_named", "FR", "fr", "Zanka (Simple)", "Zanka", ["2018-01-01"], []),
        ("rl_es_main", "ES", "es", "Zanka (Norma)", None, ["2015-01-01", "2015-06-01"], []),
        ("rl_es_year", "ES", "es", "Zanka (Planeta)", None, ["2003"], ["2004", "2005"]),
        ("rl_it_2015", "IT", "it", "Zanka (Prima parte)", None, ["2015", "2015"], []),
        ("rl_it_2018", "IT", "it", "Zanka (Seconda parte)", None, ["2018", "2019"], ["2020"]),
        ("rl_ko_main", "KR", "ko", "Zanka (1)", None, ["2015-01-01", "2015-06-01"], []),
        ("rl_ko_soon", "KR", "ko", "Zanka (2)", None, ["2099-01-01"], ["2099-02-01", "2099-03-01"]),
        ("rl_cn_a", "CN", "zh", "Zanka (A)", None, ["2015-01-01", "2015-06-01"], []),
        ("rl_cn_b", "CN", "zh", "Zanka (B)", None, ["2015-01-01"], ["2015-06-01", "2015-09-01"]),
        ("rl_tw_main", "TW", "zh-TW", "Zanka (A)", None, ["2015-01-01", "2015-06-01"], []),
        ("rl_tw_undated", "TW", "zh-TW", "Zanka (B)", None, [None], [None, None]),
        # the volumes since: None = a line that loses all but its first
        ("rl_zz_a", "PT", "pt", "Zanka (Arc 3)", None, ["2015-01-01", "2015-06-01", "2016-01-01"], None),
        ("rl_zz_b", "PT", "pt", "Zanka (Arc 4)", None, ["2018-01-01", "2018-06-01"], []),
        ("rl_yy_a", "PL", "pl", "Zanka (Special)", None, ["2015-01-01"], []),
        ("rl_yy_b", "PL", "pl", "Zanka (Series)", None, ["2015-03-01"], ["2015-06-01", "2015-09-01"]),
        # the 2005 edition outgrows the 2015 one, and a line that was the main one of another work joins the group
        ("rl_xx_main", "RU", "ru", "Zanka (2015)", None, ["2015-01-01", "2015-06-01"], []),
        ("rl_xx_first", "RU", "ru", "Zanka (2005)", None, ["2005-01-01", ], ["2005-06-01", "2006-01-01"]),
        ("rl_xx_moved", "RU", "ru", "Zanka (Vorher)", None, ["2001-01-01", "2001-02-01"], []),
    ]

    def build(name, grown, carry=None):
        src_path, out = os.path.join(tmp, name + ".db"), os.path.join(tmp, name + ".sqlite")
        db = sqlite3.connect(src_path)
        db.executescript(open(os.path.join(ROOT, "schema", "schema.sql"), encoding="utf8").read())
        db.executemany("INSERT INTO work(id,primary_title,created_at,updated_at) VALUES(?,?,'x','x')",
                       [("w_z", "Zanka"), ("w_other", "Vorher")])
        for rid, market, lang, was, now, dates, more in LINES:
            db.execute("""INSERT INTO release_line(id,work_id,medium,market,language,created_at,updated_at)
                          VALUES(?,?,'manga',?,?,'x','x')""",
                       (rid, "w_other" if rid == "rl_xx_moved" and not grown else "w_z", market, lang))
            for n, date in enumerate(dates if not grown else dates[:1] if more is None else dates + more, 1):
                db.execute("""INSERT INTO volume(id,release_line_id,number,release_date,release_date_precision,
                              release_date_type,created_at,updated_at) VALUES(?,?,?,?,?,'published','x','x')""",
                           ("v_%s_%d" % (rid, n), rid, str(n), date, {4: "year", 10: "day"}.get(len(date or ""))))
            db.execute("""INSERT INTO claim(entity,entity_id,field,value,source,licence,retrieved_at)
                          VALUES('release_line',?,'line_name',?,'wikipedia','facts_only','x')""",
                       (rid, now if grown and now else was))
        db.commit()
        db.close()
        with contextlib.redirect_stdout(io.StringIO()) as log:
            export(src_path, out, carry)
        logs[name] = log.getvalue()
        return out

    logs = {}
    mains = lambda path: dict(sqlite3.connect(path).execute("SELECT tome_id, is_main FROM series"))
    real_dir, corr.DIR = corr.DIR, tempfile.mkdtemp(prefix="opentome-nocorr-", dir=tmp)
    try:
        carry = build("carry", False)
        now, cold = build("now", True, carry), build("cold", True)
    finally:
        corr.DIR = real_dir
    gate = sorted(r[:2] for r in TA.carried_regressions(sqlite3.connect(now), sqlite3.connect(carry), rehomed=("rl_xx_moved",))
                  if r[1] == "is_main lost"
                  and r[0] != "rl_fr_late")       # a renamed line: only this fixture renames one
    return {"carry": mains(carry), "now": mains(now), "cold": mains(cold), "gate": gate, "log": logs["now"]}


def fixture_export_fixes():
    """E1 / E3 / E4 (2026-09-28). One catalogue, exported twice: first WITHOUT the library-born lines (that
    artifact is the carry), then with them against that carry. Works:
      Solo Leveling -- KR manhwa + KR manga (the duplicate ko line) + KR 'Solo Leveling (Médias)', EN manhwa,
        FR 'Solo Leveling (Médias)' (a Wikipedia sub-line name), DE manga; library-born: FR 'Solo leveling'
        (bnf, vols 4/15/17);
      King of Hell -- KR manga, EN manga, DE manga vol 8 (carried); library-born: DE manhwa vols 1-3;
      Biao Ren -- CN manga; library-born: DE manhua;
      Who Made Me a Princess -- EN manhwa; library-born FR (bnf 'Dites-moi, princesse !'), no fr work title;
      Noblesse -- EN manhwa, fr official 'Noblesse (manhwa)'; library-born FR (bnf 'Noblesse');
      Wiki FR -- a Wikipedia FR line (not library-born) with a bnf line_name claim, no fr work title."""
    import test_artifact as TA
    tmp = tempfile.mkdtemp(prefix="opentome-exportfix-", dir=os.path.join(ROOT, "build"))
    src_path = os.path.join(tmp, "pipeline.db")
    db = sqlite3.connect(src_path)
    db.executescript(open(os.path.join(ROOT, "schema", "schema.sql"), encoding="utf8").read())
    works = {"w_s": "Solo Leveling", "w_h": "King of Hell", "w_b": "Biao Ren", "w_d": "Who Made Me a Princess",
             "w_n": "Noblesse", "w_w": "Wiki FR Work"}
    for wid, t in works.items():
        db.execute("INSERT INTO work(id,primary_title,created_at,updated_at) VALUES(?,?,'x','x')", (wid, t))
    for wid, lang, t in (("w_s", "fr", "Solo Leveling"), ("w_s", "en", "Solo Leveling: ARISE"),
                         ("w_n", "fr", "Noblesse (manhwa)")):
        db.execute("INSERT INTO work_title(work_id,language,title,kind) VALUES(?,?,?,'official')", (wid, lang, t))
    LINES = [  # rid, work, medium, market, lang, vols, line_name (source, value) or None, library-born
        ("rl_kr", "w_s", "manhwa", "KR", "ko", (1, 2, 3), None, False),
        ("rl_krm", "w_s", "manga", "KR", "ko", (1, 2, 3), None, False),
        ("rl_krmed", "w_s", "manhwa", "KR", "ko", (1, 2), ("wikipedia", "Solo Leveling (Médias)"), False),
        ("rl_sen", "w_s", "manhwa", "EN", "en", (1, 2), None, False),
        ("rl_med", "w_s", "manhwa", "FR", "fr", (1, 2, 3, 4, 5), ("wikipedia", "Solo Leveling (Médias)"), False),
        ("rl_sde", "w_s", "manga", "DE", "de", (1, 2), None, False),
        ("rl_lib", "w_s", "manhwa", "FR", "fr", (4, 15, 17), ("bnf", "Solo leveling"), True),
        ("rl_hkr", "w_h", "manga", "KR", "ko", (1, 2, 3, 4), None, False),
        ("rl_hen", "w_h", "manga", "EN", "en", (1, 2), None, False),
        ("rl_hde8", "w_h", "manga", "DE", "de", (8,), ("dnb", "King of hell"), False),
        ("rl_hde", "w_h", "manhwa", "DE", "de", (1, 2, 3), ("dnb", "King of hell"), True),
        ("rl_bzh", "w_b", "manga", "CN", "zh", (1, 2), None, False),
        ("rl_bde", "w_b", "manhua", "DE", "de", (1,), ("dnb", "Die Klingen der Wächter"), True),
        ("rl_den", "w_d", "manhwa", "EN", "en", (1,), None, False),
        ("rl_dfr", "w_d", "manhwa", "FR", "fr", (1, 2), ("bnf", "Dites-moi, princesse !"), True),
        ("rl_nen", "w_n", "manhwa", "EN", "en", (1,), None, False),
        ("rl_nfr", "w_n", "manhwa", "FR", "fr", (1,), ("bnf", "Noblesse"), True),
        ("rl_wfr", "w_w", "manga", "FR", "fr", (1,), ("bnf", "Wiki FR Titre"), False)]
    born = {r[0]: "bnf" if r[3] == "FR" else "dnb" for r in LINES if r[7]}

    def add(rows):
        for rid, wid, medium, market, lang, vols, lname, _ in rows:
            db.execute("""INSERT INTO release_line(id,work_id,medium,market,language,created_at,updated_at)
                          VALUES(?,?,?,?,?,'x','x')""", (rid, wid, medium, market, lang))
            for n in vols:
                db.execute("""INSERT INTO volume(id,release_line_id,number,release_date,release_date_precision,
                              release_date_type,created_at,updated_at) VALUES(?,?,?,?,'day','published','x','x')""",
                           ("v_%s_%d" % (rid, n), rid, str(n), "20%02d-01-02" % (10 + n) if market in ("KR", "CN") else
                            "20%02d-01-02" % (15 + n)))
            if lname:
                db.execute("""INSERT INTO claim(entity,entity_id,field,value,source,licence,retrieved_at)
                              VALUES('release_line',?,'line_name',?,?,'facts_only','x')""", (rid, lname[1], lname[0]))

    def exp(out_path, carry=None):
        real_dir, corr.DIR = corr.DIR, tempfile.mkdtemp(prefix="opentome-nocorr-", dir=tmp)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                export(src_path, out_path, carry)
        finally:
            corr.DIR = real_dir

    def rows(path):
        o = sqlite3.connect(path)
        sid = dict(o.execute("SELECT gcd_series_id, tome_id FROM series"))
        r = {t: {"sid": s, "is_main": m, "parent": sid.get(p), "local_name": ln, "orig": o_, "aliases": set()}
             for s, t, m, p, ln, o_ in o.execute("""SELECT gcd_series_id, tome_id, is_main, parent_series_id,
                                                    local_name, orig_series_id FROM series""")}
        for t, a in o.execute("SELECT s.tome_id, a.alias FROM series_alias a JOIN series s USING(gcd_series_id)"):
            r[t]["aliases"].add(a)
        o.close()
        return r
    add([r for r in LINES if not r[7]])
    db.commit()
    carry = os.path.join(tmp, "carry.sqlite")
    exp(carry)
    add([r for r in LINES if r[7]])
    db.execute("INSERT INTO meta VALUES('krcn:ids',?)", (json.dumps({"works": [], "created": [], "lines": born}),))
    db.commit()
    db.close()
    out, cold = os.path.join(tmp, "artifact.sqlite"), os.path.join(tmp, "cold.sqlite")
    exp(out, carry)
    exp(cold)
    x = {"carry": rows(carry), "after": rows(out), "cold": rows(cold)}
    A, C = sqlite3.connect(out), sqlite3.connect("file:%s?mode=ro" % carry, uri=True)
    x["gate_after"] = TA.carried_regressions(A, C)
    x["orig_changes"] = TA.carried_orig_changes(A, C)
    x["lang_rows_clean"] = TA.language_name_rows(A)
    # a regressed copy: the 67451c2 shape for the Medias line, junk language rows, a moved carried origin
    reg = os.path.join(tmp, "regressed.sqlite")
    A.close()
    shutil.copy(out, reg)
    R_ = sqlite3.connect(reg)
    s = x["after"]
    R_.execute("UPDATE series SET is_main=0, local_name=NULL, parent_series_id=? WHERE tome_id='rl_med'",
               (s["rl_lib"]["sid"],))
    R_.execute("DELETE FROM series_alias WHERE gcd_series_id=? AND alias='Solo Leveling: ARISE'", (s["rl_med"]["sid"],))
    R_.execute("UPDATE series SET local_name='Deutsch' WHERE tome_id='rl_hde8'")
    for a in ("english", "살인마 르웰린 씨의 낭만적인 정찬. English"):
        R_.execute("INSERT INTO series_alias VALUES(?,?,'ko','official')", (s["rl_med"]["sid"], a))
    R_.execute("UPDATE series SET orig_series_id=? WHERE tome_id='rl_sde'", (s["rl_kr"]["sid"],))
    R_.commit()
    x["gate_regressed"] = TA.carried_regressions(R_, C)
    x["lang_rows"] = TA.language_name_rows(R_)
    x["orig_regressed"] = [(t, a, b) for t, a, b, _ in TA.carried_orig_changes(R_, C, listed={})]
    x["orig_listed"] = TA.carried_orig_changes(R_, C, listed={("rl_sde", "rl_krm", "rl_kr"): "fixture"})
    x["orig_other"] = TA.carried_orig_changes(R_, C, listed={("rl_sde", "rl_krm", "rl_hkr"): "fixture"})
    # exemptions: the alias loss listed (ALIAS_LOSS_OK); the parent change explained by a redirect of the carried
    # parent; an is_main loss explained by a carried line of the same work and market retired by a redirect
    saved = dict(TA.ALIAS_LOSS_OK)
    TA.ALIAS_LOSS_OK[("rl_med", "Solo Leveling: ARISE")] = "fixture"
    R_.execute("UPDATE series SET is_main=1, local_name='Solo Leveling' WHERE tome_id='rl_med'")
    R_.execute("INSERT INTO id_redirect VALUES('rl_krm2','rl_lib','release_line','fixture',NULL,NULL)")
    R_.execute("UPDATE series SET is_main=0 WHERE tome_id='rl_hde8'")
    R_.execute("""INSERT INTO series(gcd_series_id,name,language,country,medium,is_main,tome_id,tome_work_id)
                  VALUES(9003,'King of hell','de','DE','manga',1,'rl_hsucc','w_h')""")
    R_.execute("INSERT INTO id_redirect VALUES('rl_hghost','rl_hsucc','release_line','fixture',NULL,NULL)")
    R_.commit()
    Cx = os.path.join(tmp, "carry-x.sqlite")
    shutil.copy(carry, Cx)
    cx = sqlite3.connect(Cx)
    cx.execute("INSERT INTO series(gcd_series_id,name,tome_id,tome_work_id,country) VALUES(9001,'x','rl_krm2','w_s','KR')")
    cx.execute("UPDATE series SET parent_series_id=9001 WHERE tome_id='rl_med'")
    cx.execute("""INSERT INTO series(gcd_series_id,name,tome_id,tome_work_id,country,medium)
                  VALUES(9002,'x','rl_hghost','w_h','DE','manga')""")
    cx.commit()
    x["gate_exempt"] = TA.carried_regressions(R_, cx)
    # the same retired carried line, redirected ELSEWHERE (the new manhwa line, another group): not an explanation
    R_.execute("UPDATE id_redirect SET new_tome_id='rl_hde' WHERE old_tome_id='rl_hghost'")
    R_.commit()
    x["gate_elsewhere"] = TA.carried_regressions(R_, cx)
    TA.ALIAS_LOSS_OK.clear()
    TA.ALIAS_LOSS_OK.update(saved)
    R_.close(), cx.close(), C.close()
    shutil.rmtree(tmp, ignore_errors=True)
    return x


def fixture_local_names(hand_set_de=None, ja_title=None, meta=None):
    """One work with an EN, a FR and a DE line; a fr official work title and a DNB line
    name. hand_set_de: a name override (corrections/lines.json) on the DE line, as stage 5b writes it.
    ja_title: an official Japanese title of the work (its Japanese article's). meta: a dict to fill with the
    artifact's meta rows. Returns {tome_id: (country, local_name)}."""
    tmp = tempfile.mkdtemp(prefix="opentome-localname-")
    src_path, out_path = (os.path.join(tmp, n) for n in ("pipeline.db", "artifact.sqlite"))
    db = sqlite3.connect(src_path)
    db.executescript(open(os.path.join(ROOT, "schema", "schema.sql"), encoding="utf8").read())
    db.execute("""INSERT INTO work(id,primary_title,native_title,created_at,updated_at)
                  VALUES('w_aot','Attack on Titan','カンテラ港','x','x')""")
    for rid, market, lang in (("rl_en", "EN", "en"), ("rl_fr", "FR", "fr"), ("rl_de", "DE", "de"), ("rl_jp", "JP", "ja")):
        db.execute("""INSERT INTO release_line(id,work_id,medium,market,language,created_at,updated_at)
                      VALUES(?,?,'manga',?,?,'x','x')""", (rid, "w_aot", market, lang))
        db.execute("""INSERT INTO volume(id,release_line_id,number,release_date,release_date_precision,
                      release_date_type,created_at,updated_at) VALUES(?,?,'1','2019-01-02','day','published','x','x')""",
                   ("v_" + rid, rid))
    db.execute("INSERT INTO work_title(work_id,language,title,kind) VALUES('w_aot','fr','Liste des chapitres de L''Attaque des Titans','official')")
    db.execute("""INSERT INTO claim(entity,entity_id,field,value,source,source_url,licence,retrieved_at)
                  VALUES('release_line','rl_de','line_name','Angriff der Titanen','dnb','https://d-nb.info/1','cc0','x')""")
    if hand_set_de:
        db.execute("""INSERT INTO claim(entity,entity_id,field,value,source,source_url,licence,retrieved_at)
                      VALUES('release_line','rl_de','line_name',?,'correction','https://d-nb.info/2','open','x')""",
                   (hand_set_de,))
    if ja_title:
        db.execute("INSERT INTO work_title(work_id,language,title,kind) VALUES('w_aot','ja',?,'official')", (ja_title,))
    db.commit(); db.close()
    real_dir, corr.DIR = corr.DIR, tempfile.mkdtemp(prefix="opentome-nocorr-")
    try:
        export(src_path, out_path)
    finally:
        corr.DIR = real_dir
    out = sqlite3.connect(out_path)
    rows = {t: (c, n) for t, c, n in out.execute("SELECT tome_id, country, local_name FROM series")}
    if meta is not None:
        meta.update(out.execute("SELECT key, value FROM meta"))
    out.close()
    return rows


def fixture_alias_tags():
    """The FR main line of a work with fr/ja official titles and an en alias. Returns
    {alias: (language, kind)} for that line."""
    tmp = tempfile.mkdtemp(prefix="opentome-aliastags-")
    src_path, out_path = (os.path.join(tmp, n) for n in ("pipeline.db", "artifact.sqlite"))
    db = sqlite3.connect(src_path)
    db.executescript(open(os.path.join(ROOT, "schema", "schema.sql"), encoding="utf8").read())
    db.execute("INSERT INTO work(id,primary_title,created_at,updated_at) VALUES('w_aot','Attack on Titan','x','x')")
    db.execute("""INSERT INTO release_line(id,work_id,medium,market,language,created_at,updated_at)
                  VALUES('rl_fr','w_aot','manga','FR','fr','x','x')""")
    db.execute("""INSERT INTO volume(id,release_line_id,number,created_at,updated_at)
                  VALUES('v1','rl_fr','1','x','x')""")
    for lang, title, kind in (("fr", "Liste des chapitres de L'Attaque des Titans", "official"),
                              ("ja", "進撃の巨人", "official"),
                              ("en", "Shingeki no Kyojin", "alias"),
                              ("en", "Shingeki no Kyojin (manga)", "alias")):
        db.execute("INSERT INTO work_title(work_id,language,title,kind) VALUES('w_aot',?,?,?)", (lang, title, kind))
    db.commit(); db.close()
    real_dir, corr.DIR = corr.DIR, tempfile.mkdtemp(prefix="opentome-nocorr-")
    try:
        export(src_path, out_path)
    finally:
        corr.DIR = real_dir
    out = sqlite3.connect(out_path)
    rows = {a: (l, k) for a, l, k in out.execute("SELECT alias, language, kind FROM series_alias")}
    out.close()
    return rows


def fixture_alias_heads():
    """Four works, one EN main line each (2026-12-01 follow-ups). Two Transformers works whose titles cut to the shared head
    'Transformers'; Frieren, whose head is its own; Lupin with a Japanese title whose normalize() form is the single
    character '3'; and 86, whose Japanese title normalises to the two-character '86'. -> {tome_id: {alias: kind}}"""
    tmp = tempfile.mkdtemp(prefix="opentome-aliasheads-")
    src_path, out_path = (os.path.join(tmp, n) for n in ("pipeline.db", "artifact.sqlite"))
    db = sqlite3.connect(src_path)
    db.executescript(open(os.path.join(ROOT, "schema", "schema.sql"), encoding="utf8").read())
    WORKS = [("w_bw", "Beast Wars II", [("en", "Transformers: Beast Wars II", "official")]),
             ("w_im", "Transformers: Infiltration", [("en", "Transformers: Infiltration", "official")]),
             ("w_fr", "Frieren: Beyond Journey's End", [("en", "Frieren: Beyond Journey's End", "official")]),
             ("w_lu", "Lupin the Third", [("ja", "ルパン3世", "alias")]),
             ("w_86", "86 Eighty-Six", [("ja", "86-エイティシックス-", "official")])]
    for wid, title, titles in WORKS:
        db.execute("INSERT INTO work(id,primary_title,created_at,updated_at) VALUES(?,?,'x','x')", (wid, title))
        db.execute("""INSERT INTO release_line(id,work_id,medium,market,language,created_at,updated_at)
                      VALUES(?,?,'manga','EN','en','x','x')""", ("rl_" + wid[2:], wid))
        db.execute("INSERT INTO volume(id,release_line_id,number,created_at,updated_at) VALUES(?,?,'1','x','x')", ("v_" + wid[2:], "rl_" + wid[2:]))
        for lang, t, kind in titles:
            db.execute("INSERT INTO work_title(work_id,language,title,kind) VALUES(?,?,?,?)", (wid, lang, t, kind))
    db.commit(); db.close()
    real_dir, corr.DIR = corr.DIR, tempfile.mkdtemp(prefix="opentome-nocorr-")
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            export(src_path, out_path)
    finally:
        corr.DIR = real_dir
    out = sqlite3.connect(out_path)
    rows = {}
    for t, a, k in out.execute("SELECT s.tome_id, a.alias, a.kind FROM series_alias a JOIN series s USING(gcd_series_id)"):
        rows.setdefault(t, {})[a] = k
    out.close()
    return rows


def fixture_alias_policy():
    """meta alias_policy of a fresh export (the alias-tags fixture's artifact)."""
    tmp = tempfile.mkdtemp(prefix="opentome-aliaspolicy-")
    src_path, out_path = (os.path.join(tmp, n) for n in ("pipeline.db", "artifact.sqlite"))
    db = sqlite3.connect(src_path)
    db.executescript(open(os.path.join(ROOT, "schema", "schema.sql"), encoding="utf8").read())
    db.execute("INSERT INTO work(id,primary_title,created_at,updated_at) VALUES('w_p','Policy','x','x')")
    db.execute("""INSERT INTO release_line(id,work_id,medium,market,language,created_at,updated_at)
                  VALUES('rl_p','w_p','manga','EN','en','x','x')""")
    db.execute("INSERT INTO volume(id,release_line_id,number,created_at,updated_at) VALUES('v_p','rl_p','1','x','x')")
    db.commit(); db.close()
    real_dir, corr.DIR = corr.DIR, tempfile.mkdtemp(prefix="opentome-nocorr-")
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            export(src_path, out_path)
    finally:
        corr.DIR = real_dir
    out = sqlite3.connect(out_path)
    row = out.execute("SELECT value FROM meta WHERE key='alias_policy'").fetchone()
    out.close()
    return row[0] if row else None


def fixture_heading_alias():
    """Goblin Slayer's JP manga lines: the main line, a held heading group 'Goblin Slayer (Bande dessinée)'
    and a line named after a heading that was generic before the round. -> {tome_id: [aliases]}"""
    tmp = tempfile.mkdtemp(prefix="opentome-headingalias-")
    src_path, out_path = (os.path.join(tmp, n) for n in ("pipeline.db", "artifact.sqlite"))
    db = sqlite3.connect(src_path)
    db.executescript(open(os.path.join(ROOT, "schema", "schema.sql"), encoding="utf8").read())
    db.execute("INSERT INTO work(id,primary_title,created_at,updated_at) VALUES('w_gs','Goblin Slayer','x','x')")
    for rid, name, n in (("rl_main", "Goblin Slayer", 3), ("rl_bd", "Goblin Slayer (Bande dessinée)", 2),
                         ("rl_lt", "Goblin Slayer (Liste des tomes)", 1)):
        db.execute("""INSERT INTO release_line(id,work_id,medium,market,language,created_at,updated_at)
                      VALUES(?,'w_gs','manga','JP','ja','x','x')""", (rid,))
        db.execute("""INSERT INTO claim(entity,entity_id,field,value,source,licence,retrieved_at)
                      VALUES('release_line',?,'line_name',?,'wikipedia','facts_only','x')""", (rid, name))
        for k in range(1, n + 1):
            db.execute("""INSERT INTO volume(id,release_line_id,number,created_at,updated_at)
                          VALUES(?,?,?,'x','x')""", ("v_%s_%d" % (rid, k), rid, str(k)))
    db.commit(); db.close()
    real_dir, corr.DIR = corr.DIR, tempfile.mkdtemp(prefix="opentome-nocorr-")
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            export(src_path, out_path)
    finally:
        corr.DIR = real_dir
    out = sqlite3.connect(out_path)
    rows = {}
    for tid, alias in out.execute("""SELECT s.tome_id, a.alias FROM series_alias a
                                     JOIN series s ON s.gcd_series_id=a.gcd_series_id"""):
        rows.setdefault(tid, []).append(alias)
    out.close()
    return rows


def rc_export(display, works, lines, titles=(), dnb_born=(), carry_rows=None, carry_country=True, merged=None,
              carry_merges=None, setup=None):
    """Round C export harness. works: [(wid, primary_title)]; lines: [(rid, wid, medium, market, name, n_vols)];
    titles: [(wid, lang, title, kind)]; dnb_born: rids given a DNB staging row (tier0/build_dnb.py);
    carry_rows: [(name, medium, language, market, tome_work_id)] for a minimal carry artifact (with or without
    series.country; an optional 6th element sets the carry row's tome_id); merged: the roundc:merged meta rows
    (tier0/round_c_merge.py); carry_merges: the carry's meta round_c_merges rows; setup(db): more pipeline rows,
    written before the export. Exported with
    to_mangarr.DISPLAY_NAMES = `display`.
    -> {"series": {tome_id: row}, "aliases": {(tome_id, alias): (language, kind)}, "report": [row] | None,
        "meta": dict | None, "path": artifact path}"""
    import to_mangarr
    from build_dnb import STAGING_DDL
    tmp = tempfile.mkdtemp(prefix="opentome-roundc-")
    src_path, out_path = (os.path.join(tmp, n) for n in ("pipeline.db", "artifact.sqlite"))
    db = sqlite3.connect(src_path)
    db.executescript(open(os.path.join(ROOT, "schema", "schema.sql"), encoding="utf8").read())
    for wid, title in works:
        db.execute("INSERT INTO work(id,primary_title,created_at,updated_at) VALUES(?,?,'x','x')", (wid, title))
    for rid, wid, medium, market, name, n in lines:
        db.execute("""INSERT INTO release_line(id,work_id,medium,market,language,created_at,updated_at)
                      VALUES(?,?,?,?,?,'x','x')""", (rid, wid, medium, market, market.lower()))
        db.execute("""INSERT INTO claim(entity,entity_id,field,value,source,licence,retrieved_at)
                      VALUES('release_line',?,'line_name',?,'wikipedia','facts_only','x')""", (rid, name))
        for k in range(1, n + 1):
            db.execute("""INSERT INTO volume(id,release_line_id,number,created_at,updated_at)
                          VALUES(?,?,?,'x','x')""", ("v_%s_%d" % (rid, k), rid, str(k)))
    for wid, lang, title, kind in titles:
        db.execute("INSERT INTO work_title(work_id,language,title,kind) VALUES(?,?,?,?)", (wid, lang, title, kind))
    if dnb_born:
        db.executescript(STAGING_DDL)
        for i, rid in enumerate(dnb_born):
            db.execute("""INSERT INTO dnb_line(key,rl_id,role,exported) VALUES(?,?,'linked',1)""",
                       ("dnb:%d" % (1000 + i), rid))
    if merged is not None:
        db.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('roundc:merged',?)", (json.dumps(merged),))
    if setup:
        setup(db)
    db.commit(); db.close()
    carry = None
    if carry_rows is not None:
        carry = os.path.join(tmp, "carry.sqlite")
        c = sqlite3.connect(carry)
        c.execute("CREATE TABLE series (tome_id TEXT, status TEXT, name TEXT, medium TEXT, language TEXT%s, "
                  "tome_work_id TEXT)" % (", country TEXT" if carry_country else ""))
        for i, (name, medium, language, market, cwid, *tid) in enumerate(carry_rows):
            if tid:
                c.execute("INSERT INTO series(tome_id,name,medium,language,tome_work_id) VALUES(?,?,?,?,?)",
                          (tid[0], name, medium, language, cwid))
            elif carry_country:
                c.execute("INSERT INTO series(tome_id,name,medium,language,country,tome_work_id) VALUES(?,?,?,?,?,?)",
                          ("rl_old%d" % i, name, medium, language, market, cwid))
            else:
                c.execute("INSERT INTO series(tome_id,name,medium,language,tome_work_id) VALUES(?,?,?,?,?)",
                          ("rl_old%d" % i, name, medium, language, cwid))
        if carry_merges is not None:
            c.execute("CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT)")
            c.execute("INSERT INTO meta VALUES('round_c_merges', ?)", (json.dumps(carry_merges),))
        c.commit(); c.close()
    real_dir, corr.DIR = corr.DIR, tempfile.mkdtemp(prefix="opentome-nocorr-")
    real_flag, to_mangarr.DISPLAY_NAMES = to_mangarr.DISPLAY_NAMES, display
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            export(src_path, out_path, carry)
    finally:
        corr.DIR, to_mangarr.DISPLAY_NAMES = real_dir, real_flag
    out = sqlite3.connect(out_path)
    out.row_factory = sqlite3.Row
    series = {r["tome_id"]: dict(r) for r in out.execute("SELECT * FROM series")}
    aliases = {(r["tome_id"], r["alias"]): (r["language"], r["kind"]) for r in out.execute(
        "SELECT s.tome_id, a.alias, a.language, a.kind FROM series_alias a JOIN series s USING(gcd_series_id)")}
    meta = out.execute("SELECT value FROM meta WHERE key='round_c_names'").fetchone()
    out.close()
    rp = os.path.join(tmp, "round-c-report.tsv")
    report = None
    if os.path.exists(rp):
        with open(rp, encoding="utf8") as fh:
            head, *body = fh.read().splitlines()
        report = [dict(zip(head.split("\t"), l.split("\t"))) for l in body]
    return {"series": series, "aliases": aliases, "report": report, "meta": json.loads(meta[0]) if meta else None,
            "path": out_path}


def fixture_round_c(display):
    """The Water Magician (MangarrBot request #1): EN light-novel line named after the work and an EN manga
    line '<work title> (Part 1)'; 'Whispered Words (Médias)', its work's only JP and only FR manga line, with
    an FR official work title 'Whispered Words' (fix I1: the display alias must not take that row)."""
    return rc_export(display,
                     [("w_wm", "The Water Magician (novel series)"), ("w_ww", "Whispered Words")],
                     [("rl_ln", "w_wm", "light_novel", "EN", "The Water Magician (novel series)", 4),
                      ("rl_mg", "w_wm", "manga", "EN", "The Water Magician (novel series) (Part 1)", 3),
                      ("rl_ww", "w_ww", "manga", "JP", "Whispered Words (Médias)", 2),
                      ("rl_wwfr", "w_ww", "manga", "FR", "Whispered Words (Médias)", 2)],
                     titles=[("w_ww", "fr", "Whispered Words", "official")])


FIX_META = {}


def fixture_origin_line_pin():
    """Build a tiny pipeline DB with two same-work, same-medium JP manga lines --
    a main line and a spin-off whose line_name claim does not match either new
    EN line's own name (exactly the shape of the real Mushoku Tensei JP Roxy
    line, whose line_name is the French string cross-parsed from the FR
    Wikipedia table) -- then run the real corrections.apply_line_corrections()
    and export() against it. Returns (pinned EN rid, unpinned EN rid,
    {tome_id: orig_series_id}, {tome_id: gcd_series_id})."""
    tmp = tempfile.mkdtemp(prefix="opentome-originline-")
    src_path = os.path.join(tmp, "pipeline.db")
    out_path = os.path.join(tmp, "artifact.sqlite")
    db = sqlite3.connect(src_path)
    db.executescript(open(os.path.join(ROOT, "schema", "schema.sql"), encoding="utf8").read())
    db.execute("INSERT INTO work(id,primary_title,created_at,updated_at) VALUES('w_t','Test Work','x','x')")
    db.execute("""INSERT INTO release_line(id,work_id,medium,market,language,created_at,updated_at)
                 VALUES('rl_jp_main','w_t','manga','JP','ja','x','x')""")
    db.execute("""INSERT INTO release_line(id,work_id,medium,market,language,created_at,updated_at)
                 VALUES('rl_jp_spinoff','w_t','manga','JP','ja','x','x')""")
    db.execute("""INSERT INTO claim(entity,entity_id,field,value,source,licence,retrieved_at)
                 VALUES('release_line','rl_jp_spinoff','line_name','Something Else Entirely',
                        'wikipedia','facts_only','x')""")
    for num, date in (("1", "2019-01-01"), ("2", "2019-06-01")):
        db.execute("""INSERT INTO volume(id,release_line_id,number,release_date,release_date_precision,
                                        created_at,updated_at) VALUES(?,?,?,?,'day','x','x')""",
                  ("v_jpmain%s" % num, "rl_jp_main", num, date))
    for num, date in (("1", "2020-01-01"), ("2", "2020-06-01")):
        db.execute("""INSERT INTO volume(id,release_line_id,number,release_date,release_date_precision,
                                        created_at,updated_at) VALUES(?,?,?,?,'day','x','x')""",
                  ("v_jpspin%s" % num, "rl_jp_spinoff", num, date))
    db.commit()

    PINNED = {"work": "w_t", "market": "EN", "medium": "manga", "name": "Test Work Spin-off",
              "publisher": "Example Press", "origin_line": "rl_jp_spinoff",
              "volumes": [{"number": "1", "isbn13": "978-1-64505-000-1", "release_date": "2020-10-06", "contains": [1]},
                          {"number": "2", "isbn13": "9798888779347", "release_date": "2021-02-01", "contains": [2]}],
              "source_url": "https://example.test/pin", "checked": "2026-09-24"}
    UNPINNED = {"work": "w_t", "market": "EN", "medium": "manga", "name": "Test Work Unrelated",
                "publisher": "Example Press",
                "volumes": [{"number": "1", "isbn13": "978-1-64505-100-1", "release_date": "2020-10-06", "contains": [1]}],
                "source_url": "https://example.test/unpinned", "checked": "2026-09-24"}
    corr.apply_line_corrections(db, entries=[PINNED, UNPINNED], verbose=False)
    db.commit(); db.close()

    # export() also applies corrections/aliases.json (load_aliases /
    # load_alias_removals, imported from this same module) against whatever
    # DB it's exporting -- the real repo's aliases target real lines this
    # fixture doesn't have. Point corr.DIR at an empty directory for the
    # export call only; load_aliases/load_alias_removals resolve `DIR` at
    # call time, so to_mangarr.py's already-imported references see it too.
    real_dir, corr.DIR = corr.DIR, tempfile.mkdtemp(prefix="opentome-empty-corrections-")
    try:
        export(src_path, out_path)
    finally:
        corr.DIR = real_dir
    out = sqlite3.connect(out_path)
    pinned_rid = corr._id("rl_", "w_t", "manga", "EN", "Test Work Spin-off")
    unpinned_rid = corr._id("rl_", "w_t", "manga", "EN", "Test Work Unrelated")
    orig_of = dict(out.execute("SELECT tome_id, orig_series_id FROM series"))
    gcd_of = dict(out.execute("SELECT tome_id, gcd_series_id FROM series"))
    out.close()
    return pinned_rid, unpinned_rid, orig_of, gcd_of


def fixture_stalled():
    """Licensed editions of works that have ended, each beside its Japanese original of 8 volumes (2001-2008, or
    every second year to 2015 for the work whose original kept going). -> {tome_id: status}"""
    tmp = tempfile.mkdtemp(prefix="opentome-stalled-")
    src_path, out_path = os.path.join(tmp, "pipeline.db"), os.path.join(tmp, "artifact.sqlite")
    db = sqlite3.connect(src_path)
    db.executescript(open(os.path.join(ROOT, "schema", "schema.sql"), encoding="utf8").read())
    works = {"w_a": "Sample Saga", "w_b": "Kuro Quest", "w_c": "Kuro Bound", "w_d": "Kuro Files", "w_e": "Kuro Gamble",
             "w_f": "Kuro Twin", "w_g": "Kuro Single", "w_h": "Kuro Renamed", "w_i": "Kuro Missing", "w_j": "Kuro Never",
             "w_k": "Kuro Offline", "w_l": "Kuro Comics", "w_m": "Kuro Unknown", "w_n": "Kuro Sample", "w_o": "Kuro Jumeau",
             "w_p": "Détective Kuro", "w_q": "Kuro Quest Saga", "w_u": "Extra Days", "w_r": "Kuro Side",
             "w_s": "Other Thing", "w_t": "Partly", "w_v": "Lantern Harbor", "w_w": "Der Hafen"}
    for wid, title in works.items():
        db.execute("INSERT INTO work(id,primary_title,status,created_at,updated_at) VALUES(?,?,'ended','x','x')", (wid, title))
    # line: (work, market, language, medium, name, volumes, first year, years between volumes, pages each)
    rows = {"rl_a_jp": ("w_a", "JP", "ja", "manga", None, 8, 2001, 1, None),
            "rl_a_en": ("w_a", "EN", "en", "manga", None, 5, 2005, 1, 190),          # 5 of 8, 2005-2009, thin books
            "rl_a_fr": ("w_a", "FR", "fr", "manga", None, 5, 2005, 1, None),
            "rl_b_jp": ("w_b", "JP", "ja", "manga", None, 8, 2001, 1, None),
            "rl_b_en": ("w_b", "EN", "en", "manga", None, 5, 2010, 1, None),         # began two years after the last original
            "rl_c_jp": ("w_c", "JP", "ja", "manga", None, 8, 2001, 1, None),
            "rl_c_en": ("w_c", "EN", "en", "manga", None, 5, 2005, 1, None),
            "rl_c_en2": ("w_c", "EN", "en", "manga", "Kuro Bound (Part 2)", 2, 2008, 1, None),   # 2008, 2009
            "rl_d_jp": ("w_d", "JP", "ja", "manga", None, 8, 2001, 1, None),
            "rl_d_en": ("w_d", "EN", "en", "manga", None, 5, 2005, 1, 400),          # five thick books
            "rl_e_jp": ("w_e", "JP", "ja", "manga", None, 8, 2001, 2, None),         # 2001, 2003 ... 2015
            "rl_e_en": ("w_e", "EN", "en", "manga", None, 3, 2005, 1, None),
            "rl_e_en2": ("w_e", "EN", "en", "manga", "Kuro Gamble (Part 2)", 2, 2006, 1, None),
            "rl_e_fr": ("w_e", "FR", "fr", "manga", None, 3, 2005, 1, 400),
            "rl_f_jp": ("w_f", "JP", "ja", "manga", None, 8, 2001, 1, None),
            "rl_f_jp_ln": ("w_f", "JP", "ja", "light_novel", None, 8, 2001, 1, None),
            "rl_f_en": ("w_f", "EN", "en", "manga", None, 5, 2005, 1, None),
            "rl_f_en_ln": ("w_f", "EN", "en", "light_novel", None, 5, 2005, 1, None),
            "rl_g_jp": ("w_g", "JP", "ja", "manga", None, 8, 2001, 1, None),
            "rl_g_en": ("w_g", "EN", "en", "manga", None, 5, 2005, 1, None),         # its volume 4 is taken out below
            "rl_h_jp": ("w_h", "JP", "ja", "manga", None, 8, 2001, 1, None),
            "rl_h_en": ("w_h", "EN", "en", "manga", "Kuro Renamed (Omnibus)", 3, 2007, 1, None),   # 2007-2009, no contents listed
            "rl_i_jp": ("w_i", "JP", "ja", "manga", None, 8, 2001, 1, None),         # and a special in 2013, added below
            "rl_i_en": ("w_i", "EN", "en", "manga", None, 5, 2010, 1, None),         # began two years after volume 8
            "rl_j_jp": ("w_j", "JP", "ja", "manga", None, 8, 2001, 1, None),
            "rl_j_en": ("w_j", "EN", "en", "manga", None, 5, 2010, 1, None),         # and a preview book in 2005, added below
            # editions known to have gone on past their list (the originals run to 2015, as w_e's does)
            "rl_k_jp": ("w_k", "JP", "ja", "manga", None, 8, 2001, 2, None),
            "rl_k_en": ("w_k", "EN", "en", "manga", None, 3, 2005, 1, None),         # 1-3 ...
            "rl_k_en2": ("w_k", "EN", "en", "manga", "Kuro Offline (Part 2)", 2, 2008, 1, None),     # ... 4, 5 and a 0 (below)
            "rl_k_fr": ("w_k", "FR", "fr", "manga", None, 3, 2005, 1, None),         # 1-3 ...
            "rl_k_fr2": ("w_k", "FR", "fr", "manga", "Kuro Offline (Partie 2)", 2, 2008, 1, None),   # ... and 5, 6: a hole
            "rl_l_jp": ("w_l", "JP", "ja", "manga", None, 8, 2001, 2, None),
            "rl_l_fr": ("w_l", "FR", "fr", "manga", None, 3, 2005, 1, None),         # the library holds a volume 4 from last year
            "rl_m_jp": ("w_m", "JP", "ja", "manga", None, 8, 2001, 2, None),
            "rl_m_fr": ("w_m", "FR", "fr", "manga", None, 3, 2005, 1, None),         # the library holds 1-3 and no more
            "rl_n_jp": ("w_n", "JP", "ja", "manga", None, 8, 2001, 2, None),
            "rl_n_fr": ("w_n", "FR", "fr", "manga", None, 3, 2005, 1, None),         # the library holds a volume 4 from 2009
            "rl_o_jp": ("w_o", "JP", "ja", "manga", None, 8, 2001, 2, None),
            "rl_o_fr": ("w_o", "FR", "fr", "manga", None, 3, 2005, 1, None),         # the library holds all 8, the last from 2016
            # ... and of originals that ended in 2008
            "rl_p_jp": ("w_p", "JP", "ja", "manga", None, 8, 2001, 1, None),
            "rl_p_fr": ("w_p", "FR", "fr", "manga", None, 3, 2005, 1, None),         # the library holds a volume 4 from 2008
            "rl_q_jp": ("w_q", "JP", "ja", "manga", None, 8, 2001, 1, None),
            "rl_q_fr": ("w_q", "FR", "fr", "manga", None, 3, 2005, 1, None),         # ... a volume 4 from three years ago
            "rl_u_jp": ("w_u", "JP", "ja", "manga", None, 8, 2001, 2, None),
            "rl_u_fr": ("w_u", "FR", "fr", "manga", None, 3, 2005, 1, None),         # held years of a kind nobody named
            "rl_w_jp": ("w_w", "JP", "ja", "manga", None, 8, 2001, 2, None),
            "rl_w_fr": ("w_w", "FR", "fr", "manga", None, 3, 2005, 1, None),         # held dates said to be to the day
            # a sibling at the very next number, and who published each (the publishers are set below)
            "rl_r_jp": ("w_r", "JP", "ja", "manga", None, 8, 2001, 2, None),
            "rl_r_en": ("w_r", "EN", "en", "manga", None, 3, 2005, 1, None),         # 1-3 from one publisher ...
            "rl_r_en2": ("w_r", "EN", "en", "manga", "Kuro Side (Part 2)", 2, 2008, 1, None),        # ... 4, 5 from another
            "rl_s_jp": ("w_s", "JP", "ja", "manga", None, 8, 2001, 2, None),
            "rl_s_en": ("w_s", "EN", "en", "manga", None, 3, 2005, 1, None),         # 1-3 ...
            "rl_s_en2": ("w_s", "EN", "en", "manga", "Other Thing (Part 2)", 2, 2008, 1, None),      # ... 4, 5: one house, two spellings
            "rl_t_jp": ("w_t", "JP", "ja", "manga", None, 8, 2001, 2, None),
            "rl_t_en": ("w_t", "EN", "en", "manga", None, 3, 2005, 1, None),         # 1-3 from a publisher ...
            "rl_t_en2": ("w_t", "EN", "en", "manga", "Partly (Part 2)", 2, 2008, 1, None),           # ... 4, 5 from nobody named
            "rl_v_jp": ("w_v", "JP", "ja", "manga", None, 8, 2001, 2, None),
            "rl_v_en": ("w_v", "EN", "en", "manga", None, 3, 2005, 1, None),         # the manga, 1-3 ...
            "rl_v_en2": ("w_v", "EN", "en", "light_novel", "Lantern Harbor (Novel)", 2, 2008, 1, None)}   # ... and novels numbered 4, 5
    for rid, (wid, market, lang, medium, name, n_vols, year, step, pp) in rows.items():
        db.execute("""INSERT INTO release_line(id,work_id,medium,market,language,created_at,updated_at)
                      VALUES(?,?,?,?,?,'x','x')""", (rid, wid, medium, market, lang))
        if name:
            db.execute("""INSERT INTO claim(entity,entity_id,field,value,source,licence,retrieved_at)
                          VALUES('release_line',?,'line_name',?,'wikipedia','facts_only','x')""", (rid, name))
        for k in range(1, n_vols + 1):
            vid = "v_%s_%d" % (rid, k)
            db.execute("""INSERT INTO volume(id,release_line_id,number,release_date,release_date_precision,
                                            created_at,updated_at) VALUES(?,?,?,?,'day','x','x')""",
                       (vid, rid, str(k), "%d-06-15" % (year + (k - 1) * step)))
            if pp:
                db.execute("INSERT INTO resolution(entity,entity_id,field,value,confidence,basis) VALUES('volume',?,'page_count',?,1.0,'single_source')",
                           (vid, str(pp)))
    db.execute("DELETE FROM volume WHERE id='v_rl_g_en_4'")       # 1, 2, 3, 5: the list has a hole
    for rid, publisher in (("rl_r_en", "Copper Wren"), ("rl_r_en2", "Paper Lantern"), ("rl_s_en", "Copper Wren"),
                           ("rl_s_en2", "COPPER WREN Books"), ("rl_t_en", "Copper Wren")):
        db.execute("UPDATE release_line SET publisher=? WHERE id=?", (publisher, rid))
    for rid, shift in (("rl_k_en2", 3), ("rl_k_fr2", 4), ("rl_r_en2", 3), ("rl_s_en2", 3), ("rl_t_en2", 3),
                       ("rl_v_en2", 3)):                          # the second parts are numbered 4, 5 (rl_k_fr2: 5, 6)
        db.execute("UPDATE volume SET number=CAST(CAST(number AS INTEGER)+? AS TEXT) WHERE release_line_id=?", (shift, rid))
    held = [[1, "2005", "ark:/12148/cb400000011"], [2, "2006", "ark:/12148/cb400000022"], [3, "2007", "ark:/12148/cb400000033"]]
    more = lambda *pairs: held + [[n, str(year), "ark:/12148/cb4000000%d%d" % (n, n)] for n, year in pairs]
    from to_mangarr import TODAY                                  # the day the export counts its months from
    for rid, vols in (("rl_l_fr", more((4, TODAY.year - 1))), ("rl_m_fr", held), ("rl_n_fr", more((4, 2009))),
                      ("rl_o_fr", more((4, 2009), (5, 2011), (6, 2013), (7, 2015), (8, 2016))),
                      ("rl_p_fr", more((4, 2008))), ("rl_q_fr", more((4, TODAY.year - 3)))):
        db.execute("""INSERT INTO claim(entity,entity_id,field,value,source,source_url,licence,retrieved_at)
                      VALUES('release_line',?,'held_volumes',?,'bnf','https://catalogue.bnf.fr/api/SRU','open','x')""",
                   (rid, json.dumps({"sets": ["40000001"], "volumes": vols, "date_precision": "year", "date_type": "published"})))
    # ... and one whose years are not said to be the library's publication years: a later volume from last year
    for rid, dates in (("rl_u_fr", {"date_precision": "year", "date_type": "on_sale"}),
                       ("rl_w_fr", {"date_precision": "day", "date_type": "published"})):
        db.execute("""INSERT INTO claim(entity,entity_id,field,value,source,source_url,licence,retrieved_at)
                      VALUES('release_line',?,'held_volumes',?,'bnf','https://catalogue.bnf.fr/api/SRU','open','x')""",
                   (rid, json.dumps(dict({"sets": ["40000001"], "volumes": more((4, TODAY.year - 1))}, **dates))))
    for vid, rid, number, date in (("v_rl_i_jp_sp", "rl_i_jp", "8.5", "2013-06-15"),      # a fan book after the last volume
                                   ("v_rl_j_en_pre", "rl_j_en", "0.5", "2005-06-15"),     # a preview before volume 1
                                   ("v_rl_k_en2_pre", "rl_k_en2", "0", "2007-06-15")):    # a volume 0 on a second part
        db.execute("""INSERT INTO volume(id,release_line_id,number,release_date,release_date_precision,
                                        created_at,updated_at) VALUES(?,?,?,?,'day','x','x')""", (vid, rid, number, date))
    db.commit()
    db.close()
    real_dir, corr.DIR = corr.DIR, tempfile.mkdtemp(prefix="opentome-nocorr-", dir=tmp)
    log = io.StringIO()
    try:
        with contextlib.redirect_stdout(log):
            export(src_path, out_path)
    finally:
        corr.DIR = real_dir
    o = sqlite3.connect(out_path)
    got = dict(o.execute("SELECT tome_id, status FROM series"))
    got["log"] = log.getvalue()
    got["flagged"] = sorted(t for (t,) in o.execute("SELECT tome_id FROM series WHERE is_omnibus=1"))
    o.close()
    shutil.rmtree(tmp, ignore_errors=True)
    return got


def fixture_pages():
    """The corrections round (2026-11-23): a page count Open Library alone gave is not exported; a national
    library's, Open Library's beside one, or a resolution with no claim behind it (a test's) is. -> {number: page_count}"""
    tmp = tempfile.mkdtemp(prefix="opentome-pages-")
    src_path, out_path = os.path.join(tmp, "pipeline.db"), os.path.join(tmp, "artifact.sqlite")
    db = sqlite3.connect(src_path)
    db.executescript(open(os.path.join(ROOT, "schema", "schema.sql"), encoding="utf8").read())
    db.execute("INSERT INTO work(id,primary_title,created_at,updated_at) VALUES('w_p','Sample Saga','x','x')")
    db.execute("INSERT INTO release_line(id,work_id,medium,market,language,created_at,updated_at) VALUES('rl_p','w_p','manga','EN','en','x','x')")
    for k, (pages, sources) in enumerate([(190, ["openlibrary"]), (200, ["openlibrary", "bnf"]), (210, []), (220, ["loc"])], 1):
        vid = "v_p_%d" % k
        db.execute("""INSERT INTO volume(id,release_line_id,number,release_date,release_date_precision,created_at,updated_at)
                      VALUES(?,?,?,?,'day','x','x')""", (vid, "rl_p", str(k), "2020-01-%02d" % k))
        db.execute("INSERT INTO resolution(entity,entity_id,field,value,confidence,basis) VALUES('volume',?,'page_count',?,1.0,'single_source')",
                   (vid, str(pages)))
        for src in sources:
            db.execute("INSERT INTO claim(entity,entity_id,field,value,source,licence,retrieved_at) VALUES('volume',?,'page_count',?,?,'open','x')",
                       (vid, str(pages), src))
    db.commit(); db.close()
    real_dir, corr.DIR = corr.DIR, tempfile.mkdtemp(prefix="opentome-nocorr-", dir=tmp)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            export(src_path, out_path)
    finally:
        corr.DIR = real_dir
    out = sqlite3.connect(out_path)
    got = dict(out.execute("SELECT volume_number, page_count FROM volumes ORDER BY volume_number"))
    out.close()
    return got


def fixture_two_chapter_lists():
    """A Japanese volume with a list from the English article and one from the French article's original slot:
    the published file takes the one that goes on from its neighbours. -> {volume_number: volume_chapters}"""
    tmp = tempfile.mkdtemp(prefix="opentome-twolists-")
    src_path, out_path = os.path.join(tmp, "pipeline.db"), os.path.join(tmp, "artifact.sqlite")
    db = sqlite3.connect(src_path)
    db.executescript(open(os.path.join(ROOT, "schema", "schema.sql"), encoding="utf8").read())
    db.execute("INSERT INTO work(id,primary_title,created_at,updated_at) VALUES('w_a','Sample Saga','x','x')")
    db.execute("INSERT INTO release_line(id,work_id,medium,market,language,created_at,updated_at) VALUES('rl_a','w_a','manga','JP','ja','x','x')")
    for k, lists in ((1, ("[1, 2, 3]",)), (2, ("[2, 3]", "[4, 5, 6]", "[6]")), (3, ("[7, 8, 9]",))):
        db.execute("""INSERT INTO volume(id,release_line_id,number,release_date,release_date_precision,created_at,updated_at)
                      VALUES(?,'rl_a',?,?,'day','x','x')""", ("v_%d" % k, str(k), "2020-01-%02d" % k))
        for l in lists:
            db.execute("INSERT INTO composition(volume_id,contains,ref_list) VALUES(?,'chapter',?)", ("v_%d" % k, l))
    db.commit(); db.close()
    real_dir, corr.DIR = corr.DIR, tempfile.mkdtemp(prefix="opentome-nocorr-", dir=tmp)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            export(src_path, out_path)
    finally:
        corr.DIR = real_dir
    out = sqlite3.connect(out_path)
    got = dict(out.execute("SELECT volume_number, volume_chapters FROM volumes"))
    out.close()
    shutil.rmtree(tmp, ignore_errors=True)
    return got


def run_chapter_picks():
    """pick_chapters({volume number: its lists, in the order they were stored}) -> {volume number: one list}"""
    cases = (
        ("one list is kept whatever it says", {1: [[5, 9]]}, {1: [5, 9]}),
        ("the list that goes on from its neighbours, whichever was stored first",
         {1: [[1, 2, 3]], 2: [[6], [4, 5, 6]], 3: [[7, 8], [2]]}, {1: [1, 2, 3], 2: [4, 5, 6], 3: [7, 8]}),
        ("a stray number in one of them", {2: [[1, 2, 3, 6, 7, 8], [6, 7, 8]], 3: [[9, 10]]}, {2: [6, 7, 8], 3: [9, 10]}),
        ("two whole numberings one apart: the first stored, all the way through",
         {1: [[1, 2], [2, 3]], 2: [[3, 4], [4, 5]], 3: [[5, 6], [6, 7]]}, {1: [1, 2], 2: [3, 4], 3: [5, 6]}),
        ("the fuller list when both go on", {1: [[1, 2]], 2: [[3, 4], [3, 4, 5]]}, {1: [1, 2], 2: [3, 4, 5]}),
        ("... but not over the next volume's first chapter",
         {1: [[1, 2]], 2: [[3, 4], [3, 4, 5]], 3: [[5, 6]]}, {1: [1, 2], 2: [3, 4], 3: [5, 6]}),
        ("a half chapter between two volumes is no break",
         {1: [[1, 2.5]], 2: [[8], [3, 4]]}, {1: [1, 2.5], 2: [3, 4]}),
        ("a missing volume between: no neighbour, the first stored unless it has a hole",
         {1: [[1, 2]], 3: [[7, 8], [3, 4]], 5: [[2, 11, 12], [11, 12]]}, {1: [1, 2], 3: [7, 8], 5: [11, 12]}),
        ("nothing", {}, {}),
        ("a volume without a list moves nobody else's", {1: [[1, 2]], 2: [], 3: [[5, 6]]}, {1: [1, 2], 2: [], 3: [5, 6]}),
        ("numbers stored as text, as the schema allows", {1: [["1", "2.5"]], 2: [["9"], ["3", "4"]]}, {1: ["1", "2.5"], 2: ["3", "4"]}),
    )
    bad = 0
    for label, given, want in cases:
        got = pick_chapters(given)
        bad += got != want
        print(("  ok   " if got == want else "  FAIL ") + "two chapter lists: " + label + ("" if got == want else "  got=%r want=%r" % (got, want)))
    got, want = fixture_two_chapter_lists(), {1: "[1, 2, 3]", 2: "[4, 5, 6]", 3: "[7, 8, 9]"}
    bad += got != want
    print(("  ok   " if got == want else "  FAIL ") + "export: volume_chapters takes the list that goes on" + ("" if got == want else "  got=%r" % got))
    return bad


if __name__ == "__main__":
    run()
    if run_chapter_picks():
        sys.exit(1)
    got = fixture_pages()
    want = {1: None, 2: 200, 3: 210, 4: 220}
    print(("  ok   " if got == want else "  FAIL ") + "pages: Open Library alone is not exported; a library's, a corroborated one and an unsourced one are"
          + ("" if got == want else "  got=%r want=%r" % (got, want)))
    if got != want:
        sys.exit(1)
