"""Unit tests for export/resolve_anilist.py: the rules, no recorded pages.
Run: python3 export/test_resolve_anilist.py

The recorded half (AniList pages for the lines of a real library's metadata audit, and the
verdicts that must keep holding) is private: export/private/test_resolve_anilist_recorded.py
with its pages in export/private/fixtures/anilist/, fetched by CI from the private cache repo
and never committed here. It imports this file and adds its own checks.
"""
import json, os, sqlite3, sys

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault("ANILIST_CACHE", os.path.join(HERE, "private", "fixtures", "anilist"))
if not os.environ.get("ANILIST_RECORD"):
    os.environ.setdefault("ANILIST_OFFLINE", "1")
sys.path.insert(0, HERE)
import resolve_anilist as R  # noqa: E402

FAILS = []


def eq(label, got, want):
    ok = got == want
    print(("  ok   " if ok else "  FAIL ") + label + ("" if ok else f"  got={got!r} want={want!r}"))
    if not ok:
        FAILS.append(label)


# ---- the rules, no fixtures --------------------------------------------
eq("key: punctuation, case, spacing", R.key("Re:ZERO -Starting Life-"), "rezerostartinglife")
eq("for_search: U+2019 -> '", R.for_search("Let\u2019s Do It Already!"), "Let's Do It Already!")
eq("for_search: dashes + NBSP + spaces", R.for_search("A\u00a0\u2013 B  \u2014 C"), "A - B - C")
# the Latin-only accent strip (2026-09-24; the broad NFKD fold it replaces was reverted): a mark
# goes only with a Latin base letter, everything else comes back byte for byte
for raw, want in [("Fushigi Y\u00fbgi", "Fushigi Yugi"), ("\u00dcbel Blatt", "Ubel Blatt"), ("Saintia Sh\u014d", "Saintia Sho"),
                  ("\u014coku", "Ooku"), ("Bak\u00e9Gyamon", "BakeGyamon"), ("W\u0101qw\u0101q", "Waqwaq"),
                  ("Vi\u1ec7t", "Viet"), ("u\u0302x", "ux")]:
    eq("for_search strips the Latin accent: %r" % raw, R.for_search(raw), want)
for raw in ["\u30b2\u30fc\u30e0", "\u30d1\u30f3", "\ud55c\uad6d\uc5b4", "\u0439", "1\u0302", " \u0302x", "\uf900"]:
    eq("fold leaves a non-Latin base's marks alone: %r" % raw, R.fold(raw), raw)
eq("key: an accented title and its ASCII spelling are one key", R.key("Fushigi Y\u00fbgi"), R.key("Fushigi Yugi"))
eq("key: kana voicing marks still count (\u30ac != \u30ab)", R.key("\u30ac") != R.key("\u30ab"), True)
eq("deslug of an accented name keeps the letter", R.deslug("Fushigi Y\u00fbgi"), "fushigi yugi")
# the numeric-symbol fold: No / Nl only, NFKC per character, the fraction slash -> "/" (AniList's "Ranma 1/2")
for raw, want in [("Ranma \u00bd", "Ranma 1/2"), ("Ranma \u00b9\u2044\u2082", "Ranma 1/2"), ("\u2161", "II"), ("x\u00b2", "x2"), ("\u2460", "1")]:
    eq("for_search folds the numeric symbol: %r" % raw, R.for_search(raw), want)
eq("key: Ranma \u00bd = Ranma 1/2 = Ranma \u00b9\u2044\u2082", {R.key("Ranma \u00bd"), R.key("Ranma 1/2"), R.key("Ranma \u00b9\u2044\u2082")}, {"ranma12"})
for raw in ["\uff32\uff41\uff4e\uff4d\uff41", "\ufb01"]:
    eq("fold leaves full-width / ligatures alone: %r" % raw, R.fold(raw), raw)

one_shot = {"id": 1, "format": "ONE_SHOT", "volumes": 1, "popularity": 9, "status": "FINISHED",
            "title": {"english": "X"}, "synonyms": []}
serial = {"id": 2, "format": "MANGA", "volumes": 20, "popularity": 5, "status": "FINISHED",
          "title": {"english": "X"}, "synonyms": []}
syn = {"id": 3, "format": "MANGA", "volumes": 21, "popularity": 99, "status": "FINISHED",
       "title": {"english": "Y"}, "synonyms": ["X"]}
m, via, rej = R.pick([one_shot, syn, serial], "X", 20)
eq("ONE_SHOT rejected; primary beats a more popular synonym (R1: the carrier is logged, not ranked)", (m["id"], via, rej),
   (2, "primary", ["1:ONE_SHOT", "3:synonym only (a primary-title candidate is on the page)"]))
m, via, _ = R.pick([syn, {**syn, "id": 4, "popularity": 100}], "X", 20)
eq("synonym ties break on popularity", (m["id"], via), (4, "synonym"))
# R1 (the 2026-09-15 live run): a synonym-only carrier never wins while ANY candidate on the page has
# primary-title equality, even one the rules rejected -- a primary rejected on volumes says "this is
# the work but the count disagrees", a same-named ONE_SHOT is the serial's pilot; either way the
# carrier is a chapter title wearing the name, and unresolved is recoverable where a wrong bind is not
eq("R1: synonym carrier never wins beside a primary-title candidate rejected on volumes (Doll-shaped)",
   R.pick([{**serial, "id": 31566, "volumes": 1}, {**syn, "id": 128084, "volumes": 4}], "X", 6),
   (None, None, ["31566:volumes 1 vs 6", "128084:synonym only (a primary-title candidate is on the page)"]))
eq("R1: synonym carrier never wins beside a same-named ONE_SHOT",
   R.pick([one_shot, {**syn, "volumes": 3}], "X", None),
   (None, None, ["1:ONE_SHOT", "3:synonym only (a primary-title candidate is on the page)"]))
m, via, _ = R.pick([{**syn, "volumes": 3}], "X", None)
eq("R1 does not fire without a primary-title candidate on the page", (m["id"], via), (3, "synonym"))
# the ONE-SIDED volume rule (contract "Volume rule"): smaller than the line by more than
# max(3, 40 %) rejects (x2 tolerance while RELEASING); larger than 4x the line rejects;
# larger within 4x never does (2-in-1 English lines, a catalogue that lags an ongoing series)
m, _, rej = R.pick([{**serial, "volumes": 1}], "X", 63)
eq("smaller by more than the tolerance (1 vs 63) rejects", (m, rej), (None, ["2:volumes 1 vs 63"]))
m, _, _ = R.pick([{**serial, "volumes": 5}], "X", 11)
eq("5 vs 11: 6 > max(3, 4.4) rejects", m, None)
m, _, _ = R.pick([{**serial, "volumes": 8}], "X", 11)
eq("8 vs 11: 3 <= max(3, 4.4) passes", m["id"], 2)
m, _, _ = R.pick([{**serial, "volumes": 4, "status": "RELEASING"}], "X", 11)
eq("RELEASING doubles the tolerance (11-4 = 7 <= 8.8)", m["id"], 2)
m, _, _ = R.pick([{**serial, "volumes": 9}], "X", 5)
eq("larger within 4x passes (Erased: 9 tankobon vs 5 English 2-in-1 books)", m["id"], 2)
m, _, _ = R.pick([{**serial, "volumes": 29}], "X", 15)
eq("larger within 4x passes (Vinland Saga: 29 vs 15)", m["id"], 2)
m, via, rej = R.pick([{**serial, "volumes": 63}], "X", 5)
eq("larger than 4x the line is rejected (63 vs 5) -- only R4's fallback tier then binds it",
   ((m or {}).get("id"), via, rej), (2, "ceiling", ["2:volumes 63 > 4x 5"]))
m, _, _ = R.pick([{**serial, "volumes": 20}], "X", 5)
eq("exactly 4x passes (20 vs 5)", m["id"], 2)
# R2 (the 2026-09-15 live run): no 4x ceiling for a line of 1-2 volumes -- a one-book release or a
# run cut short binds the full Japanese serial; the smaller-side rule still applies
m, _, _ = R.pick([{**serial, "volumes": 5}], "X", 1)
eq("R2: a 1-volume line has no ceiling (Pupa: 5 vs 1)", m["id"], 2)
m, _, _ = R.pick([{**serial, "volumes": 63}], "X", 2)
eq("R2: a 2-volume line has no ceiling (63 vs 2)", m["id"], 2)
m, via, rej = R.pick([{**serial, "volumes": 13}], "X", 3)
eq("R2 stops at 3 volumes: 13 > 4x 3 is rejected (only R4's fallback tier then binds it)",
   ((m or {}).get("id"), via, rej), (2, "ceiling", ["2:volumes 13 > 4x 3"]))
m, via, _ = R.pick([{**serial, "volumes": 5, "popularity": 12000}, {**syn, "volumes": 1, "popularity": 300}], "X", 1)
eq("R2 + primary over synonym: the tiny line binds the full serial, not the 1-volume carrier", (m["id"], via), (2, "primary"))
# R3 (the 2026-09-15 live run): the lifted ceiling is for the line's OWN name (and its de-slugged
# form); an alias retry always keeps it, or a spin-off's bare franchise alias binds the main serial
m, _, rej = R.pick([{**serial, "volumes": 34}], "X", 2, own_name=False)
eq("R3: an alias term keeps the ceiling for a tiny line (34 vs 2)", (m, rej), (None, ["2:volumes 34 > 4x 2"]))
m, _, _ = R.pick([{**serial, "volumes": 9}], "X", 2, own_name=False)
eq("R3: 9 > 4x 2 rejects on an alias term", m, None)
m, _, _ = R.pick([{**serial, "volumes": 8}], "X", 2, own_name=False)
eq("R3: exactly 4x passes on an alias term (8 vs 2)", m["id"], 2)
m, _, _ = R.pick([{**serial, "volumes": 34}], "X", 2, own_name=True)
eq("R3 leaves the own-name exemption alone (34 vs 2 passes on the name)", m["id"], 2)
m, _, _ = R.pick([{**serial, "volumes": 13}], "X", 3, own_name=False)
eq("R3: a 3-volume line never had the exemption (13 > 4x 3 rejects on an alias term)", m, None)
# R4 (Weed, 2026-09-24): an exact title match rejected SOLELY by the 4x ceiling binds when nothing
# passed the ceiling -- a short English run of the full Japanese serial (Weed: 3 English volumes of
# the 60-volume Ginga Densetsu Weed). Own-name terms only (R3), never over a ceiling-passing candidate.
m, via, _ = R.pick([{**serial, "volumes": 60}], "X", 3)
eq("R4: an exact primary rejected only by the ceiling binds when nothing else did (60 vs 3)", (m["id"], via), (2, "ceiling"))
m, via, _ = R.pick([{**syn, "volumes": 60}], "X", 3)
eq("R4: an exact synonym rejected only by the ceiling binds too", (m["id"], via), (3, "ceiling"))
m, via, _ = R.pick([{**serial, "volumes": 60}], "X", 3, own_name=False)
eq("R4 never fires on an alias term (R3 keeps the ceiling)", (m, via), (None, None))
m, via, _ = R.pick([{**serial, "id": 31741, "volumes": 33}, {**serial, "id": 147044, "volumes": 4}], "X", 3)
eq("R4 never replaces a candidate that passes the ceiling (Worst-shaped: 4 vols beats 33)", (m["id"], via), (147044, "primary"))
m, via, _ = R.pick([{**syn, "id": 8, "volumes": 60, "popularity": 999}, {**syn, "id": 9, "volumes": 3}], "X", 3)
eq("R4 never outranks a ceiling-passing synonym either", (m["id"], via), (9, "synonym"))
m, via, rej = R.pick([{**serial, "volumes": 60}, {**syn, "id": 9, "volumes": 3}], "X", 3)
eq("R4 never outranks a ceiling-passing synonym carrier, even one R1 rejected: nothing binds",
   (m, via, "9:synonym only (a primary-title candidate is on the page)" in rej), (None, None, True))
m, via, _ = R.pick([{**one_shot, "volumes": 60}], "X", 3)
eq("R4: a ONE_SHOT is never bound, whatever its volumes", (m, via), (None, None))
m, via, _ = R.pick([{**serial, "volumes": 1}, {**syn, "volumes": 60}], "X", 6)
eq("R4 keeps R1: an oversized synonym carrier never wins beside a primary-title candidate",
   (m, via), (None, None))
m, via, _ = R.pick([{**serial, "title": {"english": "X Gaiden"}, "volumes": 60}], "X", 3)
eq("R4 needs exact equality: a longer title rejected on the ceiling stays out", (m, via), (None, None))
# R5 (2026-09-24): no equality anywhere on the page -> ONE candidate whose title key contains the
# term's key (or sits inside it, shorter side >= 4) AND whose volumes equal the line's exactly binds.
# The exact count does the real work: "It's Just Not My Night" (3) is "It's Just Not My Night: Tale
# of a Fallen Vampire Queen" (3); "Ascendance of a Bookworm (Part 2: ...)" (4) is AniList's shorter
# "Ascendance of a Bookworm: Part 2" (4).
sub = {**serial, "id": 50, "volumes": 3, "title": {"english": "Night Shift: Tale of a Vampire"}}
m, via, _ = R.pick([sub], "Night Shift", 3)
eq("R5: the term inside a longer title, exact volumes, unique -> binds", (m["id"], via), (50, "substring"))
m, via, _ = R.pick([{**sub, "title": {"english": "Night Shift"}}], "Night Shift (Part 2: The Dawn)", 3)
eq("R5: a shorter title inside the term (the Bookworm Part N direction) -> binds", (m["id"], via), (50, "substring"))
m, via, _ = R.pick([{**sub, "synonyms": ["Night Shift: Tale"], "title": {"english": "Yakin"}}], "Night Shift", 3)
eq("R5 reads synonyms too", (m["id"], via), (50, "substring"))
eq("R5 never fires on an alias term", R.pick([sub], "Night Shift", 3, own_name=False)[:2], (None, None))
eq("R5 needs a unique candidate: two on the page -> nothing",
   R.pick([sub, {**sub, "id": 51, "title": {"english": "Night Shift Zero"}}], "Night Shift", 3)[:2], (None, None))
eq("R5 needs the exact count: off by one (4 vs 3) -> nothing", R.pick([{**sub, "volumes": 4}], "Night Shift", 3)[:2], (None, None))
eq("R5 needs the exact count: off by one (2 vs 3) -> nothing", R.pick([{**sub, "volumes": 2}], "Night Shift", 3)[:2], (None, None))
eq("R5 never compares null volumes", R.pick([{**sub, "volumes": None}], "Night Shift", 3)[:2], (None, None))
eq("R5: a ONE_SHOT is never bound", R.pick([{**sub, "format": "ONE_SHOT"}], "Night Shift", 3)[:2], (None, None))
eq("R5: the shorter side must be >= 4 characters ('Hou' inside 'Houseki')",
   R.pick([{**sub, "title": {"english": "Houseki"}}], "Hou", 3)[:2], (None, None))
eq("R5 does not fire beside an equal title rejected on volumes (Doll-shaped: the work, a disputed count)",
   R.pick([{**serial, "id": 31566, "volumes": 1}, {**sub, "volumes": 6, "title": {"english": "X: IC in a X"}}], "X", 6)[:2],
   (None, None))
eq("R5 does not fire beside a same-named ONE_SHOT either",
   R.pick([{**one_shot, "title": {"english": "Night Shift"}}, sub], "Night Shift", 3)[:2], (None, None))
m, via, _ = R.pick([{**sub, "title": {"english": "Night Shift"}}, {**sub, "id": 51}], "Night Shift", 3)
eq("R5 never outranks equality: the equal title wins, the substring one is ignored", (m["id"], via), (50, "primary"))
# R7 (2026-09-24): equality after dropping one leading the / a / an from both sides, a tier below
# exact equality ("Hollow Regalia" is AniList's "The Hollow Regalia")
art = {**serial, "id": 70, "title": {"english": "The Night Shift"}}
m, via, _ = R.pick([art], "Night Shift", 20)
eq("R7: 'Night Shift' binds 'The Night Shift'", (m["id"], via), (70, "article"))
m, via, _ = R.pick([{**art, "title": {"english": "Night Shift"}}], "A Night Shift", 20)
eq("R7: the article on the term's side drops too", (m["id"], via), (70, "article"))
m, via, _ = R.pick([art, {**serial, "id": 71, "title": {"english": "Night Shift"}}], "Night Shift", 20)
eq("R7 never outranks exact equality", (m["id"], via), (71, "primary"))
eq("R7: only a whole leading word is an article ('Theater' is not 'the ater')",
   R.pick([{**art, "title": {"english": "Theater Night"}}], "ater Night", 19)[:2], (None, None))
eq("R7 keeps the volume rule (1 vs 20)", R.pick([{**art, "volumes": 1}], "Night Shift", 20)[:2], (None, None))
eq("R7 keeps ONE_SHOT out", R.pick([{**art, "format": "ONE_SHOT"}], "Night Shift", 20)[:2], (None, None))
eq("R7 keeps R1: an article-equal synonym carrier never wins beside an article-equal primary rejected on volumes",
   R.pick([{**art, "volumes": 1}, {**syn, "id": 72, "synonyms": ["The Night Shift"]}], "Night Shift", 20)[:2], (None, None))
m, via, _ = R.pick([{**syn, "id": 72, "synonyms": ["The Night Shift"]}], "Night Shift", 20)
eq("R7 reads synonyms (no primary-title candidate on the page)", (m["id"], via), (72, "article"))
# R7 respects R1 ACROSS tiers (review, 2026-09-24): an exact primary-title candidate on the page -- even
# one rejected on volumes, or a same-named ONE_SHOT -- is the work with a disputed count, so an
# article-equal candidate beside it never binds; and R4 never binds an oversized exact title over an
# article-equal candidate that passes the ceiling
eq("R7 + R1 (Doll-shaped): 'Doll' 1 vol rejected on volumes beside 'The Doll' 6 vols -> nothing",
   R.pick([{**serial, "id": 31566, "volumes": 1, "title": {"english": "Doll"}},
           {**serial, "id": 80, "volumes": 6, "title": {"english": "The Doll"}}], "Doll", 6)[:2], (None, None))
eq("R7 + R1: a 'Doll' ONE_SHOT beside 'The Doll' 6 vols -> nothing",
   R.pick([{**one_shot, "title": {"english": "Doll"}},
           {**serial, "id": 80, "volumes": 6, "title": {"english": "The Doll"}}], "Doll", 6)[:2], (None, None))
eq("R4 + R7: an oversized 'Weed' (60) beside a 3-volume 'The Weed' -> nothing",
   R.pick([{**serial, "id": 34010, "volumes": 60, "title": {"english": "Weed"}},
           {**serial, "id": 81, "volumes": 3, "title": {"english": "The Weed"}}], "Weed", 3)[:2], (None, None))
m, _, _ = R.pick([{**serial, "volumes": None}], "X", 63)
eq("null volumes are never compared", m["id"], 2)
eq("no equality -> no pick, no rejection", R.pick([serial], "Z", 20), (None, None, []))
eq("alias terms: dedupe by key, skip the name and list articles, never capped (only searches are)",
   R.alias_terms("Fairy Tail", ["Fairy Tail", "List of Fairy Tail volumes", "Feari Teiru", "feari teiru",
                                "Fairy Tail (anime)", "Plot of Fairy Tail", "A", "B", "C", "D", "E", "F"]),
   ["Feari Teiru", "Fairy Tail (anime)", "A", "B", "C", "D", "E", "F"])
# the seen seed (2026-09-24, the Fushigi Yugi trace): the exporter's ASCII alias row of an accented
# name ("fushigi y gi") is the name, not a fresh search that burns one of ALIAS_LIMIT's slots
eq("alias terms: the name's stored ASCII normalize() row is skipped",
   R.alias_terms("Fushigi Yûgi", ["Fushigi Yûgi", "fushigi y gi", "Curious Play"]), ["Curious Play"])
from to_mangarr import normalize  # noqa: E402
eq("ascii_normalize() is the exporter's normalize()",
   [R.ascii_normalize(x) for x in ("Fushigi Yûgi", "Let’s Do It!", " Ranma ½ ", "Ⅰ Ａ")],
   [normalize(x) for x in ("Fushigi Yûgi", "Let’s Do It!", " Ranma ½ ", "Ⅰ Ａ")])
eq("deslug: Mangarr's de-slugged foreign id form", R.deslug("Let\u2019s Do It Already!"), "let s do it already")
eq("deslug keeps the name's key", R.key(R.deslug("Re:Zero (The Sanctuary and the Witch of Greed)")),
   R.key("Re:Zero (The Sanctuary and the Witch of Greed)"))
eq("retry order: de-slugged form first, then the aliases",
   R.retry_terms(dict(name="Blue Box", aliases=["Blue Box", "Blue Box (Manga)", "Ao no Hako"])),
   ["blue box", "Blue Box (Manga)", "Ao no Hako"])

def _gap_terms():
    try:
        R.search(["No Such Series XYZ"], False)
    except R.OfflineMiss as e:
        return e.terms
    return "no OfflineMiss raised"


eq("offline: an uncached term raises OfflineMiss naming the term (the replay reports it, never aborts)",
   _gap_terms(), ["No Such Series XYZ"])

# ---- the spread (spread(), 2026-11-13): a work's id onto its NULL lines, by name or main line ----
def spread_db(rows, unbind=frozenset()):
    """In-memory artifact rows (sid, tome_id, name, language, medium, is_main, anilist_id, work)."""
    db = sqlite3.connect(":memory:")
    db.execute("""CREATE TABLE series (gcd_series_id INTEGER PRIMARY KEY, tome_id TEXT, name TEXT,
                  language TEXT, medium TEXT, is_main INTEGER, anilist_id INTEGER, tome_work_id TEXT)""")
    db.executemany("INSERT INTO series VALUES (?,?,?,?,?,?,?,?)", rows)
    res = R.spread(db, unbind)
    return res, dict(db.execute("SELECT tome_id, anilist_id FROM series"))


eq("family", [R.family(m) for m in ("manga", "manhwa", "manhua", "light_novel", "novel", None, "artbook")],
   ["comic", "comic", "comic", "novel", "novel", "comic", "artbook"])
res, ids = spread_db([
    (1, "rl_en1", "Wind Breaker", "en", "manga", 1, 135083, "w1"),
    (2, "rl_ja1", "Wind Breaker", "ja", "manga", 1, None, "w1"),      # name
    (3, "rl_de1", "Windbrecher", "de", "manga", 1, None, "w1"),       # main
    (4, "rl_de2", "Wind Breaker \u2013 Perfect Edition", "de", "manga", 0, None, "w1"),  # neither
    (5, "rl_en2", "Wind Breaker: The Novel", "en", "light_novel", 1, None, "w1"),   # other family
    (6, "rl_en3", "Re:Zero", "en", "manga", 1, 85737, "w2"),
    (7, "rl_en4", "Re:Zero (Truth of Zero)", "en", "manga", 0, 87259, "w2"),
    (8, "rl_de3", "Re:Zero", "de", "manga", 1, None, "w2"),           # name beats the 2-id family
    (9, "rl_fr1", "Re:Zero, la vie dans un autre monde", "fr", "manga", 1, None, "w2"),  # main, but the family holds 2 ids: nothing
    (10, "rl_fr2", "Bastard", "fr", "manhwa", 1, 100001, "w3"),
    (11, "rl_de4", "Bastard", "de", "manhwa", 1, 100001, "w3"),
    (12, "rl_ko1", "\ubc30\uc2a4\ud0c0\ub4dc", "ko", "manhwa", 1, None, "w3"),  # main, non-EN donors
    (13, "rl_en5", "Twin", "en", "manga", 1, 1, "w4"),
    (14, "rl_en6", "Twin", "en", "manga", 0, 2, "w4"),
    (15, "rl_ja2", "Twin", "ja", "manga", 1, None, "w4"),             # same-named donors disagree, 2 ids in the family: nothing
    (16, "rl_de5", "Wind Breaker", "de", "manga", 0, None, "w1"),     # unbind-pinned: skipped
    (17, "rl_ja3", "Wind Breaker", "ja", "manga", 0, 135083, "w1"),   # already bound: untouched, a donor
], unbind={"rl_de5"})
eq("spread: name rule", ids["rl_ja1"], 135083)
eq("spread: main rule", ids["rl_de1"], 135083)
eq("spread: non-main unmatched name stays NULL", ids["rl_de2"], None)
eq("spread: other family stays NULL", ids["rl_en2"], None)
eq("spread: name beats a two-id family", ids["rl_de3"], 85737)
eq("spread: main needs one id in the family (an arc beside the main: nothing)", ids["rl_fr1"], None)
eq("spread: main from non-EN donors", ids["rl_ko1"], 100001)
eq("spread: same-named donors with two ids write nothing", ids["rl_ja2"], None)
eq("spread: unbind pin skipped", ids["rl_de5"], None)
eq("spread: bound line untouched", ids["rl_ja3"], 135083)
eq("spread: counts", res["by"], {"name": 2, "main": 2})
eq("spread: rows", res["rows"], [
    ("rl_de1", "w1", "de", "manga", "Windbrecher", "main", 135083, "rl_en1"),
    ("rl_de3", "w2", "de", "manga", "Re:Zero", "name", 85737, "rl_en3"),
    ("rl_ja1", "w1", "ja", "manga", "Wind Breaker", "name", 135083, "rl_en1"),
    ("rl_ko1", "w3", "ko", "manhwa", "\ubc30\uc2a4\ud0c0\ub4dc", "main", 100001, "rl_de4"),
])
eq("spread: left in one-id families", res["left"], 1)
res3, ids3 = spread_db([
    (1, "rl_de7", "Bastard", "de", "manhwa", 1, 777, "w5"),       # a lifted work: FR/DE main lines bound
    (2, "rl_fr7", "Bastard", "fr", "manhwa", 1, 777, "w5"),
    (3, "rl_en7", "Bastard", "en", "manhwa", 1, None, "w5"),      # an EN line takes no id from non-EN donors
    (4, "rl_ko7", "\ubc30\uc2a4\ud0c0\ub4dc", "ko", "manhwa", 1, None, "w5"),  # a KO line does
])
eq("spread: an EN line needs an EN donor", (ids3["rl_en7"], ids3["rl_ko7"]), (None, 777))
res4, ids4 = spread_db([
    (1, "rl_en9", "Series (Arc)", "en", "manga", 0, 500, "w6"),   # the only donor is an arc (non-main)
    (2, "rl_en10", "Series", "en", "manga", 1, None, "w6"),       # the EN main line stays NULL
    (3, "rl_de9", "Serie", "de", "manga", 1, None, "w6"),         # so does the DE main line
    (4, "rl_ja9", "Series (Arc)", "ja", "manga", 0, None, "w6"),  # the JP arc matches by name
])
eq("spread: the main rule needs a main donor", (ids4["rl_en10"], ids4["rl_de9"], ids4["rl_ja9"]), (None, None, 500))
res5, ids5 = spread_db([
    (1, "rl_en11", "X", "en", "manga", 1, 9, "w7"),
    (2, "rl_en12", "X (Artbooks)", "en", "artbook", 1, None, "w7"),   # an artbook is its own family: no donor
    (3, "rl_ja11", "X (Artbooks)", "ja", "artbook", 1, None, "w7"),
    (4, "rl_ja12", "X", "ja", "manga", 1, None, "w7"),
])
eq("spread: artbooks take no comic id", (ids5["rl_en12"], ids5["rl_ja11"], ids5["rl_ja12"]), (None, None, 9))
res6, ids6 = spread_db([
    (1, "rl_en30", "Solo Leveling", "en", "manhwa", 1, 5, "w9"),
    (2, "rl_fr30", "Solo Leveling FR", "fr", "manhwa", 1, None, "w9"),         # two FR main lines in one family:
    (3, "rl_fr31", "Solo Leveling (Roman web)", "fr", "manga", 1, None, "w9"),  # the main rule trusts neither
    (4, "rl_de30", "Solo Leveling DE", "de", "manhwa", 1, None, "w9"),         # the sole DE main line: fine
])
eq("spread: a double main line gets nothing by the main rule", (ids6["rl_fr30"], ids6["rl_fr31"], ids6["rl_de30"]), (None, None, 5))
res7, ids7 = spread_db([
    (1, "rl_en20", "Alpha", "en", "manga", 1, 11, "w8"),
    (2, "rl_de20", "Alfa", "de", "manga", 1, None, "w8"),      # main rule, pass 1
    (3, "rl_de21", "Alfa", "de", "manga", 0, None, "w8"),      # name rule off the DE main line, pass 2
])
eq("spread: a run repeats until nothing more is written", (ids7["rl_de20"], ids7["rl_de21"], res7["by"]), (11, 11, {"name": 1, "main": 1}))
eq("spread: the chained row names its donor", res7["rows"][1], ("rl_de21", "w8", "de", "manga", "Alfa", "name", 11, "rl_de20"))   # rl_de2 (rl_de5 is pinned, rl_en2 is another family)
res2, ids2 = spread_db([(1, "rl_en1", "A", "en", "manga", 1, 7, "w1"), (2, "rl_ja1", "A", "ja", "manga", 1, 7, "w1")])
eq("spread: nothing to do is 0 rows", (res2["by"], res2["rows"], res2["left"]), ({"name": 0, "main": 0}, [], 0))

# ---- --spread: the stage-8a call, its TSV and its log lines; idempotent ---------------------
import contextlib, io, tempfile
_tmp = tempfile.mkdtemp()
_art = os.path.join(_tmp, "a.sqlite")
_db = sqlite3.connect(_art)
_db.execute("""CREATE TABLE series (gcd_series_id INTEGER PRIMARY KEY, tome_id TEXT, name TEXT,
               language TEXT, medium TEXT, is_main INTEGER, anilist_id INTEGER, tome_work_id TEXT)""")
_db.executemany("INSERT INTO series VALUES (?,?,?,?,?,?,?,?)",
                [(1, "rl_en1", "A", "en", "manga", 1, 7, "w1"), (2, "rl_ja1", "A", "ja", "manga", 1, None, "w1"),
                 (3, "rl_de1", "A: Edition", "de", "manga", 0, None, "w1"),
                 (4, "rl_de2", "Alpha", "de", "manga", 1, None, "w1"), (5, "rl_de3", "Alpha", "de", "manga", 0, None, "w1")])
_db.commit(); _db.close()
_out = io.StringIO()
with contextlib.redirect_stdout(_out):
    R.main([_art, "--spread"])
_lines = _out.getvalue().splitlines()
eq("--spread: log line", _lines[0], "anilist: spread 3 line(s) onto NULL lines (2 via name, 1 via main; de 2, ja 1)")
eq("--spread: leftover line", _lines[1], "anilist: spread left 1 NULL line(s) in one-id families (non-main, no name match)")
eq("--spread: tsv", open(os.path.join(_tmp, "anilist-spread.tsv"), encoding="utf8").read().splitlines(),
   ["\t".join(R.SPREAD_HEADER), "rl_de2\tw1\tde\tmanga\tAlpha\tmain\t7\trl_en1",
    "rl_de3\tw1\tde\tmanga\tAlpha\tname\t7\trl_de2", "rl_ja1\tw1\tja\tmanga\tA\tname\t7\trl_en1"])
_out = io.StringIO()
with contextlib.redirect_stdout(_out):
    R.main([_art, "--spread"])
eq("--spread again: idempotent", _out.getvalue().splitlines()[0],
   "anilist: spread 0 line(s) onto NULL lines (0 via name, 0 via main)")
eq("--spread again: header-only tsv",
   open(os.path.join(_tmp, "anilist-spread.tsv"), encoding="utf8").read().splitlines(), ["\t".join(R.SPREAD_HEADER)])


# ---- the JP binding: Japanese main lines with no English line in their family -----------------
def jp_db(series, aliases=(), infobox=None):
    """In-memory artifact: series rows (sid, tome_id, name, local_name, language, medium, is_main, anilist_id,
    work, volume_count, year_began); series_alias rows (sid, alias, language, kind); infobox: the tome_ids meta
    local_name_from_infobox lists (None: an artifact without the row)."""
    db = sqlite3.connect(":memory:")
    db.execute("""CREATE TABLE series (gcd_series_id INTEGER PRIMARY KEY, tome_id TEXT, name TEXT, local_name TEXT,
                  language TEXT, medium TEXT, is_main INTEGER, anilist_id INTEGER, tome_work_id TEXT,
                  volume_count INTEGER, year_began INTEGER, orig_series_id INTEGER)""")
    db.execute("CREATE TABLE series_alias (gcd_series_id INTEGER, alias TEXT, language TEXT, kind TEXT)")
    db.executemany("INSERT INTO series VALUES (?,?,?,?,?,?,?,?,?,?,?,NULL)", series)
    db.executemany("INSERT INTO series_alias VALUES (?,?,?,?)", aliases)
    if infobox is not None:
        db.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT)")
        db.execute("INSERT INTO meta VALUES ('local_name_from_infobox', ?)", (json.dumps(sorted(infobox)),))
    return db

_jdb = jp_db([
    (1, "rl_j1", "Ghost Sweeper Mikami", "GS美神 極楽大作戦!!", "ja", "manga", 1, None, "w1", 39, 1992),
    (2, "rl_j2", "Ghost Sweeper Mikami (Wide-ban)", None, "ja", "manga", 0, None, "w1", 20, 2004),   # non-main: never
    (3, "rl_j3", "Bound", "縛", "ja", "manga", 1, None, "w2", 5, 2000),
    (4, "rl_e3", "Bound", None, "en", "manga", 1, None, "w2", 5, 2001),                              # EN line in the family: never
    (5, "rl_j4", "Novel Side", "小説", "ja", "light_novel", 1, None, "w2", 3, 2002),           # novel family of w2: considered
    (6, "rl_j5", "Done", "済", "ja", "manga", 1, None, "w3", 4, 2010),
    (7, "rl_j6", "Done Deluxe", "済 豪華", "ja", "manga", 0, 500, "w3", 4, 2015),          # bound line in the family: never
    (8, "rl_j7", "Art", None, "ja", "artbook", 1, None, "w4", 1, 2011),                               # artbook: never
    (9, "rl_j8", "Pinned", "ピン", "ja", "manga", 1, None, "w5", 2, 2012),                    # unbind-pinned: never
    (10, "rl_j9", "Same Key", "Same Key", "ja", "manga", 1, None, "w6", 7, 2013),                    # local_name key == name key
], aliases=[
    (1, "Ghost Sweeper Mikami", None, "line"),
    (1, "GS Mikami", "en", "alias"), (1, "Ghost Sweeper", "en", "alias"), (1, "GS Mikami Gokuraku", "en", "alias"),
    (1, "Ghost Sweeper Mikami Gokuraku Daisakusen", "en", "alias"),
    (1, "Ghost Sweeper Mikami: Gokuraku Daisakusen!!", "en", "official"),
    (1, "GS美神", "ja", "official"),
    (10, "Same Key!", "en", "alias"),
])
_jl = R.jp_lines(_jdb, skip={"rl_j8"})
eq("jp_lines: the considered lines, by tome_id", [ln["tome_id"] for ln in _jl], ["rl_j1", "rl_j4", "rl_j9"])
eq("jp_lines: fields", {k: _jl[0][k] for k in ("id", "work", "name", "medium", "novel", "volume_count", "year_began")},
   {"id": 1, "work": "w1", "name": "Ghost Sweeper Mikami", "medium": "manga", "novel": False, "volume_count": 39, "year_began": 1992})
eq("jp_lines: official aliases ja first, then en", _jl[0]["official"],
   ["GS美神", "Ghost Sweeper Mikami: Gokuraku Daisakusen!!"])
eq("jp_lines: alias-kind aliases in stored order", _jl[0]["aliases"],
   ["GS Mikami", "Ghost Sweeper", "GS Mikami Gokuraku", "Ghost Sweeper Mikami Gokuraku Daisakusen"])
eq("jp_lines: novel family considered beside an EN comic line", (_jl[1]["novel"], _jl[1]["work"]), (True, "w2"))
eq("jp_terms: order and kinds, alias capped at ALIAS_LIMIT", R.jp_terms(_jl[0]), [
    ("Ghost Sweeper Mikami", True, "name"), ("GS美神 極楽大作戦!!", False, "native"),
    ("GS美神", False, "official"), ("Ghost Sweeper Mikami: Gokuraku Daisakusen!!", False, "official"),
    ("GS Mikami", False, "alias"), ("Ghost Sweeper", False, "alias"), ("GS Mikami Gokuraku", False, "alias")])
eq("jp_terms: a local_name key-equal to the name is one term; an alias key-equal to the name is dropped",
   R.jp_terms(_jl[2]), [("Same Key", True, "name")])
# 2026-12-08: a local_name the export took from the work's infobox (meta local_name_from_infobox: a Japanese main
# line whose work has no Japanese article) is a name to show. It is not searched: the line is looked up as it was
# before it had one (the infobox names the work, and 1,223 lines gained such a name in one build).
_jdb.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT)")
_jdb.execute("INSERT INTO meta VALUES ('local_name_from_infobox', ?)", (json.dumps(["rl_j1"]),))
_jm = R.jp_lines(_jdb, skip={"rl_j8"})
eq("jp_terms: a local_name from the infobox is no search term", R.jp_terms(_jm[0]), [
    ("Ghost Sweeper Mikami", True, "name"),
    ("GS美神", False, "official"), ("Ghost Sweeper Mikami: Gokuraku Daisakusen!!", False, "official"),
    ("GS Mikami", False, "alias"), ("Ghost Sweeper", False, "alias"), ("GS Mikami Gokuraku", False, "alias")])
eq("jp_lines: ...and the line still carries it (the report shows it)", _jm[0]["local_name"], "GS美神 極楽大作戦!!")
eq("jp_terms: a line the row does not list keeps its native term", R.jp_terms(_jm[1]),
   [("Novel Side", True, "name"), ("小説", False, "native")])
_jdb.execute("DROP TABLE meta")
eq("JP_HEADER", R.JP_HEADER, ["work", "line", "name", "local_name", "medium", "volume_count", "year_began",
                               "anilist_id", "title", "via", "term", "note"])

_jcache_saved, R.CACHE = R.CACHE, tempfile.mkdtemp()

def jp_page(term, media, novel=False):
    R._cache_put(R._cache_path("search", R.jp_family(novel), term), media)

def media(i, romaji=None, english=None, native=None, synonyms=(), volumes=None, year=None, fmt="MANGA",
          status="FINISHED", popularity=1):
    return {"id": i, "format": fmt, "volumes": volumes, "chapters": None, "popularity": popularity, "status": status,
            "title": {"romaji": romaji, "english": english, "native": native}, "synonyms": list(synonyms),
            "startDate": {"year": year}}

eq("jp_family", (R.jp_family(False), R.jp_family(True)), ("jp-manga", "jp-novel"))
eq("jp query: countryOfOrigin JP, type MANGA, the family's format",
   (all(x in R._search_query(1, False, "JP") for x in ('countryOfOrigin: "JP"', "type: MANGA", "format_not: NOVEL")),
    "format: NOVEL" in R._search_query(1, True, "JP")), (True, True))
eq("FIELDS carries startDate.year", "startDate { year }" in R.FIELDS, True)
jp_page("Only JP", [media(1, romaji="Only JP")])
eq("search: the jp-manga family reads its own page", R.search(["Only JP"], False, country="JP")["Only JP"][0]["id"], 1)
R._cache_put(R._cache_path("search", "manga", "Only EN"), [media(2, romaji="Only EN")])
try:
    R.search(["Only EN"], False, country="JP"); eq("search: a manga-family page is not a jp-manga hit", "hit", "miss")
except R.OfflineMiss as e:
    eq("search: a manga-family page is not a jp-manga hit", e.terms, ["Only EN"])
jp_page("Novel JP", [media(3, romaji="Novel JP", fmt="NOVEL")], novel=True)
eq("search: jp-novel is its own family", R.search(["Novel JP"], True, country="JP")["Novel JP"][0]["id"], 3)

def jp_resolve(rows, aliases=(), pages=(), skip=(), infobox=None):
    for term, m, novel in pages:
        jp_page(term, m, novel)
    db = jp_db(rows, aliases, infobox)
    lines = R.resolve_jp(R.jp_lines(db, skip))
    return db, {ln["tome_id"]: (ln["pick"]["id"] if ln["pick"] else None, ln["via"], ln["term"], ln["kind"]) for ln in lines}, lines

_, got, _ = jp_resolve([
    (1, "rl_a", "Name Hit", None, "ja", "manga", 1, None, "wa", 10, 2000),
    (2, "rl_b", "Romaji Miss", "ネイティブ", "ja", "manga", 1, None, "wb", 10, 2000),
    (3, "rl_c", "Sub", None, "ja", "manga", 1, None, "wc", 10, 2000),
    (4, "rl_d", "Decade", None, "ja", "manga", 1, None, "wd", 10, 2000),
    (5, "rl_e", "Close", None, "ja", "manga", 1, None, "we", 10, 2000),
    (6, "rl_f", "Unknown Year", None, "ja", "manga", 1, None, "wf", 10, None),
    (7, "rl_g", "Big Gap", None, "ja", "manga", 1, None, "wg", 2, 2000),
    (8, "rl_h", "Bang", "バン！", "ja", "manga", 1, None, "wh", 3, 2000),
    (9, "rl_i", "Novel Line", None, "ja", "light_novel", 1, None, "wi", 3, 2000),
    (10, "rl_k", "Alias Walk", None, "ja", "manga", 1, None, "wk", 3, 2000),
], aliases=[(10, "Walk One", "en", "alias"), (10, "Walk Two", "en", "alias"), (10, "Walk Three", "en", "alias"),
            (10, "Walk Four", "en", "alias"), (10, "Walk Official", "en", "official")],
   pages=[
    ("Name Hit", [media(11, romaji="Name Hit", volumes=10, year=2000)], False),
    ("Romaji Miss", [], False), ("ネイティブ", [media(12, native="ネイティブ", volumes=10, year=1999)], False),
    ("Sub", [media(13, romaji="Sub Title", volumes=10, year=2000)], False),                    # strict: no substring tier
    ("Decade", [media(14, romaji="Decade", volumes=10, year=1990)], False),                    # year guard: 10 off
    ("Close", [media(15, romaji="Close", volumes=10, year=2002)], False),                      # 2 off: fine
    ("Unknown Year", [media(16, romaji="Unknown Year", volumes=10, year=None)], False),        # no guard
    ("Big Gap", [media(17, romaji="Big Gap", volumes=20, year=2000)], False),                  # 4x ceiling holds (own name, strict)
    ("Bang", [], False), ("バン！", [media(18, native="バン!", volumes=3, year=2000)], False),
    ("Novel Line", [media(19, romaji="Novel Line", volumes=3, year=2000, fmt="NOVEL")], True),
    ("Alias Walk", [], False), ("Walk Official", [], False), ("Walk One", [], False), ("Walk Two", [], False),
    ("Walk Three", [media(20, romaji="Walk Three", volumes=3, year=2000)], False),           # Walk Four is never searched
])
eq("resolve_jp: name via primary", got["rl_a"], (11, "primary", "Name Hit", "name"))
eq("resolve_jp: native when the romanized name misses", got["rl_b"], (12, "primary", "ネイティブ", "native"))
eq("resolve_jp: strict -- a substring candidate never binds", got["rl_c"], (None, None, None, None))
eq("resolve_jp: year guard rejects 10 years off", got["rl_d"], (None, None, None, None))
eq("resolve_jp: year guard passes 2 years off", got["rl_e"][0], 15)
eq("resolve_jp: year guard skipped when a year is unknown", got["rl_f"][0], 16)
eq("resolve_jp: the 4x ceiling holds for the own name (fallback off)", got["rl_g"], (None, None, None, None))
eq("resolve_jp: native with a full-width bang matches the ASCII form", got["rl_h"][0], 18)
eq("resolve_jp: a light-novel line searches the jp-novel family", got["rl_i"], (19, "primary", "Novel Line", "name"))
eq("resolve_jp: official before alias, alias capped at ALIAS_LIMIT, the 4th alias never searched",
   got["rl_k"], (20, "primary", "Walk Three", "alias"))
eq("year_ok", [R.year_ok(media(1, year=y), 2000) for y in (1996, 1997, 2003, 2004, None)] + [R.year_ok(media(1, year=2020), None)],
   [False, True, True, False, True, True])
_, got, _ = jp_resolve([
    (1, "rl_sh", "Shown Only", "ヒョウジ", "ja", "manga", 1, None, "ws", 10, 2000),
    (2, "rl_ar", "Article Named", "キジ", "ja", "manga", 1, None, "wt", 10, 2000),
], pages=[("Shown Only", [], False), ("ヒョウジ", [media(21, native="ヒョウジ", volumes=10, year=2000)], False),
          ("Article Named", [], False), ("キジ", [media(22, native="キジ", volumes=10, year=2000)], False)], infobox=["rl_sh"])
eq("resolve_jp: a line is not bound by a name the infobox gave it; a name from the Japanese article binds as before",
   (got["rl_sh"], got["rl_ar"]), ((None, None, None, None), (22, "primary", "キジ", "native")))

_cdb, _cgot, _clines = jp_resolve([
    (1, "rl_p", "Taken", None, "ja", "manga", 1, None, "wp", 5, 2000),
    (2, "rl_en", "Other", None, "en", "manga", 1, 31, "wq", 5, 2000),      # another work already carries 31
    (3, "rl_r1", "Twin A", None, "ja", "manga", 1, None, "wr", 5, 2000),
    (4, "rl_r2", "Twin B", None, "ja", "manga", 1, None, "ws", 5, 2000),    # two JP lines, one id
    (5, "rl_t1", "Two Fam", None, "ja", "manga", 1, None, "wt", 5, 2000),
    (6, "rl_t2", "Two Fam", None, "ja", "light_novel", 1, None, "wt", 2, 2001),   # one work, two families, two ids
    (7, "rl_u", "Nothing", None, "ja", "manga", 1, None, "wu", 5, 2000),
], pages=[("Taken", [media(31, romaji="Taken", volumes=5, year=2000)], False),
          ("Twin A", [media(32, romaji="Twin A", volumes=5, year=2000)], False),
          ("Twin B", [media(32, romaji="Twin B", volumes=5, year=2000)], False),
          ("Two Fam", [media(33, romaji="Two Fam", volumes=5, year=2000)], False),
          ("Two Fam", [media(34, romaji="Two Fam", volumes=2, year=2001, fmt="NOVEL")], True),
          ("Nothing", [media(35, romaji="Nothing Else", volumes=5, year=2000)], False)])
R.jp_collisions(_cdb, _clines)
_byid = {ln["tome_id"]: ln for ln in _clines}
eq("jp_collisions: an id another work carries", (_byid["rl_p"]["via"], _byid["rl_p"]["note"]), ("collision", "wq"))
eq("jp_collisions: two JP lines picking one id are both collisions",
   [(_byid[t]["via"], _byid[t]["note"]) for t in ("rl_r1", "rl_r2")], [("collision", "rl_r2"), ("collision", "rl_r1")])
eq("jp_collisions: one work's manga and novel main lines bind separately",
   [(_byid[t]["via"], _byid[t]["pick"]["id"]) for t in ("rl_t1", "rl_t2")], [("primary", 33), ("primary", 34)])
_jtsv = os.path.join(_tmp, "jp.tsv")
eq("write_jp: dry run writes nothing", (R.write_jp(_cdb, _clines, True), _cdb.execute("SELECT COUNT(*) FROM series WHERE anilist_id IS NOT NULL").fetchone()[0]), (0, 1))
eq("write_jp: the eligible lines", (R.write_jp(_cdb, _clines, False), dict(_cdb.execute("SELECT tome_id, anilist_id FROM series WHERE language='ja'"))),
   (2, {"rl_p": None, "rl_r1": None, "rl_r2": None, "rl_t1": 33, "rl_t2": 34, "rl_u": None}))
R.report_jp(_clines, _jtsv)
_rows = open(_jtsv, encoding="utf8").read().splitlines()
eq("report_jp: header", _rows[0], "\t".join(R.JP_HEADER))
eq("report_jp: a collision row", _rows[1], "wp\trl_p\tTaken\t\tmanga\t5\t2000\t\tTaken\tcollision\tTaken\twq")
eq("report_jp: a bound row", _rows[4], "wt\trl_t1\tTwo Fam\t\tmanga\t5\t2000\t33\tTwo Fam\tprimary\tTwo Fam\t")
eq("report_jp: an unresolved row carries the rejections", _rows[6].split("\t")[9:], ["unresolved", "", ""])
eq("jp_counts", R.jp_counts(_clines), {"considered": 6, "bound": 2, "by_via": {"primary": 2, "synonym": 0, "article": 0},
   "by_kind": {"name": 2, "native": 0, "official": 0, "alias": 0}, "collisions": 3, "unresolved": 1})

_jart = os.path.join(_tmp, "j.sqlite")
_jx = jp_db([(1, "rl_m1", "Main Hit", None, "ja", "manga", 1, None, "wm", 4, 2000),
             (2, "rl_m2", "Main Miss", None, "ja", "manga", 1, None, "wn", 4, 2000)])
_jx.execute("ATTACH ? AS out", (_jart,)); _jx.execute("CREATE TABLE out.series AS SELECT * FROM series")
_jx.execute("CREATE TABLE out.series_alias AS SELECT * FROM series_alias"); _jx.commit(); _jx.close()
jp_page("Main Hit", [media(41, romaji="Main Hit", volumes=4, year=2000)]); jp_page("Main Miss", [])
_out = io.StringIO()
with contextlib.redirect_stdout(_out):
    R.main([_jart])
_jlog = [l for l in _out.getvalue().splitlines() if l.startswith("anilist: JP main lines")]
eq("main: the JP log line", _jlog, ["anilist: JP main lines with no English line in their family: 2 considered, 1 bound "
   "(1 via primary, 0 via synonym, 0 via article; by term: name 1, native 0, official 0, alias 0), 0 collision(s), "
   "1 unresolved -> %s" % os.path.join(_tmp, "jp-anilist-bindings.tsv")])
eq("main: the JP id written", sqlite3.connect(_jart).execute("SELECT anilist_id FROM series WHERE tome_id='rl_m1'").fetchone()[0], 41)
eq("main: the JP tsv", len(open(os.path.join(_tmp, "jp-anilist-bindings.tsv"), encoding="utf8").read().splitlines()), 3)
_sl = [dict(id=1, tome_id="rl_tab", work="wx", name="Tab\tName", local_name="Line\nBreak", medium="manga", novel=False,
            volume_count=1, year_began=2000, official=[], aliases=[], anilist_id=None,
            pick=None, via=None, term=None, kind=None, rejected=["1:volumes 9 vs 1\twide"])]
_stsv = os.path.join(_tmp, "jp-sanitised.tsv")
R.report_jp(_sl, _stsv)
_srows = open(_stsv, encoding="utf8").read().splitlines()
eq("report_jp: a tab or newline inside a field never splits the row", (len(_srows), _srows[1].count("\t")), (2, 11))
eq("report_jp: the whitespace is folded to a space", _srows[1].split("\t")[2:4], ["Tab Name", "Line Break"])
_gdb, _ggot, _glines = jp_resolve([
    (1, "rl_z1", "Agree", None, "ja", "manga", 1, None, "wz", 4, 2024),
    (2, "rl_z2", "Agree", None, "ja", "manga", 1, None, "wz", 3, 2026),    # one work and family, one entry: both bind
    (3, "rl_y1", "Split A", None, "ja", "manga", 1, None, "wy", 5, 2000),
    (4, "rl_y2", "Split B", None, "ja", "manga", 1, None, "wy", 5, 2000),  # one work and family, two entries: both collisions
], pages=[("Agree", [media(36, romaji="Agree", volumes=4, year=2024)], False),
          ("Split A", [media(37, romaji="Split A", volumes=5, year=2000)], False),
          ("Split B", [media(38, romaji="Split B", volumes=5, year=2000)], False)])
R.jp_collisions(_gdb, _glines)
_gb = {ln["tome_id"]: ln for ln in _glines}
eq("jp_collisions: two main lines of one work and family agreeing on one entry both bind",
   [(_gb[t]["via"], _gb[t]["pick"]["id"]) for t in ("rl_z1", "rl_z2")], [("primary", 36), ("primary", 36)])
eq("jp_collisions: two main lines of one work and family disagreeing are both collisions",
   [(_gb[t]["via"], _gb[t]["note"]) for t in ("rl_y1", "rl_y2")], [("collision", "rl_y2"), ("collision", "rl_y1")])
eq("write_jp: the agreeing pair is written", R.write_jp(_gdb, _glines, False), 2)
R.CACHE = _jcache_saved

# ---- arc lines (2026-11-28, the Re:Zero finding): an alias without the arc names the work, not the line ----
ARC_ALIASES = ["Nullpoint", "nullpoint", "Memory Snow", "Null: Life From Nothing", "Sanctum Arc", "Nullpoint kara: Dai-3 Shou - Sanctum Arc"]
eq("alias_terms: an arc line beside a same-base sibling walks only the aliases that carry its arc (the bare work "
   "name, its translations and a sibling's name identify the work, not the arc)",
   R.alias_terms("Nullpoint (Sanctum Arc)", ARC_ALIASES, sibling_bases={R.key("Nullpoint")}),
   ["Sanctum Arc", "Nullpoint kara: Dai-3 Shou - Sanctum Arc"])
eq("alias_terms: the same name with no same-base sibling is a subtitle, every alias walks",
   R.alias_terms("Nullpoint (Sanctum Arc)", ARC_ALIASES, sibling_bases={R.key("Other Work")}),
   ["Nullpoint", "Memory Snow", "Null: Life From Nothing", "Sanctum Arc", "Nullpoint kara: Dai-3 Shou - Sanctum Arc"])
sdb = sqlite3.connect(":memory:")
sdb.execute("""CREATE TABLE series (gcd_series_id INTEGER PRIMARY KEY, name TEXT, medium TEXT, volume_count INTEGER,
               anilist_id INTEGER, orig_series_id INTEGER, tome_work_id TEXT, language TEXT)""")
sdb.execute("CREATE TABLE series_alias (gcd_series_id INTEGER, alias TEXT)")
sdb.executemany("INSERT INTO series VALUES (?,?,?,?,?,?,?,?)", [
    (1, "Nullpoint (Sanctum Arc)", "manga", 11, None, None, "w1", "en"),
    (2, "Nullpoint (Witch Arc)", "manga", 11, None, None, "w1", "en"),
    (3, "Nullpoint", "light_novel", 30, None, None, "w1", "en"),          # another family: no sibling here
    (4, "Nullpoint (Sanctum Arc)", "manga", 11, None, None, "w1", "ja"),  # another market: no sibling here
    (5, "Lone Title: A Subtitle", "manga", 5, None, None, "w2", "en")])
eq("load_line: sibling_bases = the bases of the work's other EN lines in the line's family",
   (R.load_line(sdb, 1)["sibling_bases"], R.load_line(sdb, 3)["sibling_bases"], R.load_line(sdb, 5)["sibling_bases"]),
   ({R.key("Nullpoint")}, set(), set()))
NP = {R.key("Nullpoint")}
eq("alias_terms: an alias that is the arc without its franchise prefix carries the arc (kept); the bare base does not",
   R.alias_terms("Nullpoint (Nullpoint: Even More Arcs on This World!)", ["Even More Arcs on This World!", "Nullpoint"], NP),
   ["Even More Arcs on This World!"])
eq("alias_terms: the arc's plural matches the alias's singular",
   R.alias_terms("Nullpoint (Short story collections)", ["Nullpoint: Short Story Collection", "Nullpoint"], NP),
   ["Nullpoint: Short Story Collection"])
eq("alias_terms: a dash-cut qualifier is an edition / publisher, not an arc: every alias walks",
   R.alias_terms("Nullpoint - English - CMX", ["Nullpoint", "Zero Point Comic"], NP), ["Nullpoint", "Zero Point Comic"])
eq("alias_terms: a part / ordinal / year qualifier partitions the same work, not an arc: every alias walks",
   [R.alias_terms(n, ["Nullpoint"], NP) for n in ("Nullpoint (First part)", "Nullpoint (Part 2: Project N)",
                                                   "Nullpoint (2004\u20132010", "Nullpoint (2nd series)")],
   [["Nullpoint"]] * 4)
eq("alias_terms: a line without an arc walks every alias as before",
   R.alias_terms("Lone Title", ["Lone Title", "The Other Name"], sibling_bases={R.key("Lone Title")}), ["The Other Name"])
eq("alias_terms: an edition-qualified name (R6) has no arc, its aliases all walk",
   R.alias_terms("The Wallflower (Chapter and volume list)", ["Yamato Nadeshiko Shichihenge"]), ["Yamato Nadeshiko Shichihenge"])

def arc_line(name, aliases, vc=11):
    return {"id": 1, "name": name, "medium": "manga", "volume_count": vc, "anilist_id": None,
            "aliases": [name] + list(aliases), "novel": False, "orig_vc": None, "sibling_bases": {R.key("Nullpoint")}}

_shared_cache, R.CACHE = R.CACHE, tempfile.mkdtemp()    # its own: two runs at once wrote over each other's pages
def manga_page(term, page):
    R._cache_put(R._cache_path("search", "manga", term), page)

ch3 = media(9001, english="Nullpoint: Starting Over, Chapter 3: Sanctum Arc", volumes=11)
ch4 = media(9002, english="Nullpoint: Starting Over, Chapter 4: Witch Arc", volumes=None, synonyms=["Nullpoint"])
manga_page("Nullpoint (Sanctum Arc)", [ch3])
manga_page("Nullpoint", [ch4, ch3])
manga_page("Sanctum Arc", [])
manga_page(R.deslug("Nullpoint (Sanctum Arc)"), []); manga_page(R.deslug("Nullpoint (Witch Arc)"), [])
ln = arc_line("Nullpoint (Sanctum Arc)", ["Nullpoint", "Sanctum Arc"])
R.resolve([ln])
eq("an arc line that is its work's main line (so it carries the work-name alias) binds its own arc, not the sibling "
   "arc whose synonym is the bare work name", ((ln["pick"] or {}).get("id"), ln["via"]), (9001, "arc"))
manga_page("Nullpoint (Witch Arc)", [ch4])
ln = arc_line("Nullpoint (Witch Arc)", [])
R.resolve([ln])
eq("V2 arc: a title AniList leaves uncounted binds nothing, even alone (the audit's Magia Record rule; a hand-checked "
   "id is a pin, corrections/anilist.json)", ln["pick"], None)
manga_page("Nullpoint (Witch Arc)", [ch4, media(9004, english="Nullpoint: Starting Over, Chapter 4: Witch Arc", volumes=11)])
ln = arc_line("Nullpoint (Witch Arc)", [])
R.resolve([ln])
eq("V2 arc: a blank count never outranks the title whose count is the line's", ((ln["pick"] or {}).get("id"), ln["via"]), (9004, "arc"))

# ---- the MyAnimeList id (mal_ids(), 2026-11-28): AniList's idMal on every line that carries an anilist_id ----
def mal_db(rows):
    """In-memory artifact rows (sid, tome_id, anilist_id, mal_id)."""
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE series (gcd_series_id INTEGER PRIMARY KEY, tome_id TEXT, anilist_id INTEGER, mal_id INTEGER)")
    db.executemany("INSERT INTO series VALUES (?,?,?,?)", rows)
    return db

def mal_cache(aid, idmal):
    R._cache_put(R._cache_path("mal", "id", str(aid)), {"idMal": idmal})

eq("mal query: the ids by id_in, type MANGA, id + idMal only, MAL_BATCH per page",
   all(x in R._mal_query() for x in ("id_in: $ids", "type: MANGA", "{ id idMal }", "perPage: %d" % R.MAL_BATCH)), True)
mal_cache(100, 1000); mal_cache(200, None)
db = mal_db([(1, "rl_a", 100, None), (2, "rl_b", 100, None), (3, "rl_c", 200, None), (4, "rl_d", None, 77), (5, "rl_e", 100, 1000)])
res = R.mal_ids(db)
eq("mal_ids: every line of a bound AniList id carries its MyAnimeList id; an entry without one stays NULL; "
   "a line without an anilist_id is cleared",
   dict(db.execute("SELECT tome_id, mal_id FROM series")), {"rl_a": 1000, "rl_b": 1000, "rl_c": None, "rl_d": None, "rl_e": 1000})
eq("mal_ids: counts (distinct AniList ids, with a MAL id, lines written, cleared, fetched)",
   (res["ids"], res["with_mal"], res["written"], res["cleared"], res["fetched"]), (2, 1, 2, 1, 0))
res = R.mal_ids(db)
eq("mal_ids: a second run writes nothing", (res["written"], res["cleared"], res["fetched"]), (0, 0, 0))
db = mal_db([(1, "rl_s", 100, 5)])
R.mal_ids(db)
eq("mal_ids: a stale mal_id follows the line's current anilist_id", db.execute("SELECT mal_id FROM series").fetchone()[0], 1000)
try:
    R.mal_ids(mal_db([(1, "rl_x", 300, None), (2, "rl_y", 100, None)]))
    eq("mal_ids offline: an uncached AniList id raises OfflineMiss naming it (cached ids are not named)", "no raise", [300])
except R.OfflineMiss as e:
    eq("mal_ids offline: an uncached AniList id raises OfflineMiss naming it (cached ids are not named)", e.terms, [300])

R.CACHE = _shared_cache     # the recorded half (export/private) goes on from here with its fixtures


def summary():
    print()
    if FAILS:
        print(f"{len(FAILS)} FAILED: {FAILS}")
        sys.exit(1)
    print("all resolve_anilist tests passed")


if __name__ == "__main__":
    summary()
