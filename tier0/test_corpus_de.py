"""The German pass files every table as manga; a light novel's Japanese volumes must not land in the manga line
(tier0/build_corpus_de.py, 2026-12-08).

    python3 tier0/test_corpus_de.py
"""
import os, sqlite3, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "schema"))
import build_corpus_de as G
import de_tables as T
from de_tables import extract
from load import load, _id

FAILS = []
def eq(name, got, want):
    ok = got == want
    print("  %s %s" % ("ok  " if ok else "FAIL", name) + ("" if ok else "  got=%r want=%r" % (got, want)))
    if not ok:
        FAILS.append(name)


def I(n):
    """An invented Japanese ISBN-13 with a valid check digit."""
    body = "9784000%05d" % n
    return body + str((10 - sum(int(d) * (1 if i % 2 == 0 else 3) for i, d in enumerate(body)) % 10) % 10)


def D(n):
    """An invented German one."""
    body = "9783000%05d" % n
    return body + str((10 - sum(int(d) * (1 if i % 2 == 0 else 3) for i, d in enumerate(body)) % 10) % 10)


def rec(volume, jp=None, de=None):
    markets = {}
    if jp:
        markets["JP"] = {"isbn13": jp}
    if de:
        markets["DE"] = {"isbn13": de, "date": "2020-01-0%d" % (int(volume) % 9 + 1), "date_precision": "day"}
    return {"volume": str(volume), "markets": markets, "article": "Kuro Quest (Light Novel)", "wiki": "de"}


# ---- the rows of one article --------------------------------------------------------------------------------
prose = {I(101), I(102), I(103), I(104), I(105)}
recs = [rec(1, I(101)), rec(2, I(102), D(2)), rec(3, I(201)), rec(4, I(104)), rec(5, I(205), D(5)), rec(6, None, D(6))]
kept, dropped = T.without_prose(recs, prose)
eq("without_prose: a Japanese entry whose ISBN the work's light-novel line carries is not loaded; the row's German "
   "entry stays, a row left with no market goes",
   [(r["volume"], sorted(r["markets"])) for r in kept],
   [("2", ["DE"]), ("3", ["JP"]), ("5", ["DE", "JP"]), ("6", ["DE"])])
eq("without_prose: it counts what it left out", dropped, 3)
eq("without_prose: the records it was given are not changed", sorted(recs[1]["markets"]), ["DE", "JP"])
eq("without_prose: nothing known to be prose -> everything as it was",
   T.without_prose(recs, set()), (recs, 0))
eq("without_prose: a hyphenated ISBN in a row is the same book",
   [sorted(r["markets"]) for r in T.without_prose([{"volume": "1", "markets": {"JP": {"isbn13": I(101)[:3] + "-" + I(101)[3:]}}}], prose)[0]],
   [])


# ---- inside a catalogue: the English article is loaded first (stage 2), the German pass after it ------------
def catalogue():
    db = sqlite3.connect(":memory:")
    db.executescript(open(os.path.join(ROOT, "schema", "schema.sql"), encoding="utf8").read())
    def article(medium, numbers, base, title="Kuro Quest"):
        load(db, title, [{"volume": str(n), "wiki": "en", "article": "Kuro Quest", "medium": medium,
                          "markets": {"original": {"market": "JP", "isbn13": I(base + n), "date": "2015-%02d-10" % n,
                                                   "date_precision": "day"}}} for n in numbers], work_key="kuro-quest")
    article("light_novel", range(1, 6), 100)        # the light novel, five volumes
    article("manga", range(1, 4), 200)              # its manga, three
    article("novel", range(1, 3), 300)              # and a novelization, two
    load(db, "Kuro Bound", [{"volume": "1", "wiki": "en", "article": "Kuro Bound", "medium": "light_novel",
                             "markets": {"original": {"market": "JP", "isbn13": I(401)}}}], work_key="kuro-bound")
    db.execute("""INSERT INTO release_line(id,work_id,medium,market,language,created_at,updated_at)
                  VALUES('rl_fr_ln',?,'light_novel','FR','fr','x','x')""", (_id("w_", "kuro-quest"),))
    db.execute("""INSERT INTO volume(id,release_line_id,number,isbn13,created_at,updated_at)
                  VALUES('v_fr_1','rl_fr_ln','1',?,'x','x')""", (I(501),))
    return db


db = catalogue()
wid = _id("w_", "kuro-quest")
eq("prose_isbns: the Japanese ISBNs of the work's own light-novel and novel lines; not its manga's, not another "
   "work's, not another market's",
   G.prose_isbns(db, wid), {I(100 + n) for n in range(1, 6)} | {I(301), I(302)})
eq("prose_isbns: a work with no prose line", G.prose_isbns(db, _id("w_", "nothing-here")), set())

# The German article lists the light novel's table first (volumes 1-5, Japanese ISBNs only) and the manga's after
# it (1-3). The pass reads no headings, and de_tables keeps the FIRST table's entry per (volume, market).
WIKITEXT = """== Medien ==
=== Webroman und Light-Novel-Reihe ===
{| class="wikitable"
! Band !! Veröffentlichung (Japan) !! ISBN (Japan)
%s
|}
=== Manga ===
{| class="wikitable"
! Band !! ISBN (Japan) !! ISBN (Deutschland)
%s
|}
""" % ("\n".join("|-\n| %d || 10. März 2015 || ISBN %s" % (n, I(100 + n)) for n in range(1, 6)),
       "\n".join("|-\n| %d || ISBN %s || ISBN %s" % (n, I(200 + n), D(n)) for n in range(1, 4)))
recs = extract(WIKITEXT, "Kuro Quest (Light Novel)")
eq("the German article as the extractor read it: the light novel's table comes first and takes volumes 1-5 of the "
   "Japanese market; the manga's rows keep only their German entry",
   [(r["volume"], r["markets"].get("JP", {}).get("isbn13")) for r in recs],
   [(str(n), I(100 + n)) for n in range(1, 6)] + [(str(n), None) for n in range(1, 4)])
kept = extract(WIKITEXT, "Kuro Quest (Light Novel)", prose=G.prose_isbns(db, wid))
eq("extract, told the work's prose ISBNs: the manga table's own rows take volumes 1-3, the novel's are gone",
   [(r["volume"], r["markets"].get("JP", {}).get("isbn13"), r["markets"].get("DE", {}).get("isbn13")) for r in kept],
   [(str(n), I(200 + n), D(n)) for n in range(1, 4)])
load(db, "Kuro Quest", G.to_load_shape(kept), work_key="kuro-quest")
manga = _id("rl_", wid, "manga", "JP", "Kuro Quest")
eq("loaded: the Japanese manga line keeps its three volumes and their ISBNs",
   db.execute("SELECT number, isbn13 FROM volume WHERE release_line_id=? ORDER BY number", (manga,)).fetchall(),
   [(str(n), I(200 + n)) for n in range(1, 4)])
eq("... the German article now agrees with the English one on them",
   db.execute("""SELECT v.number, c.value FROM claim c JOIN volume v ON v.id=c.entity_id WHERE v.release_line_id=? AND c.via='de'
                 AND c.field='isbn13' ORDER BY v.number""", (manga,)).fetchall(), [(str(n), I(200 + n)) for n in range(1, 4)])
eq("... and the German edition's rows are loaded", db.execute(
    "SELECT number, isbn13 FROM volume WHERE release_line_id=? ORDER BY number", (_id("rl_", wid, "manga", "DE", "Kuro Quest"),)).fetchall(),
   [(str(n), D(n)) for n in range(1, 4)])

# without the filter (what the pass did): the light novel's volumes 4 and 5 become manga volumes 4 and 5
db2 = catalogue()
load(db2, "Kuro Quest", G.to_load_shape(recs), work_key="kuro-quest")
eq("(the defect, for the record: unfiltered, the manga line grows to five volumes)",
   db2.execute("SELECT COUNT(*) FROM volume WHERE release_line_id=?", (manga,)).fetchall(), [(5,)])

# a light novel's table that also lists the GERMAN edition: only the Japanese entry is left out. The row's German
# entry is loaded as before, and still holds its number against the manga table's (the German side is unchanged)
BOTH = WIKITEXT.replace("! Band !! Veröffentlichung (Japan) !! ISBN (Japan)", "! Band !! ISBN (Japan) !! ISBN (Deutschland)")
for n in range(1, 6):
    BOTH = BOTH.replace("| %d || 10. März 2015 || ISBN %s" % (n, I(100 + n)), "| %d || ISBN %s || ISBN %s" % (n, I(100 + n), D(100 + n)))
eq("a novel table with German ISBNs: its Japanese entries go, its German ones stay as they were",
   [(r["volume"], r["markets"].get("JP", {}).get("isbn13"), r["markets"].get("DE", {}).get("isbn13"))
    for r in extract(BOTH, "Kuro Quest (Light Novel)", prose=G.prose_isbns(db2, wid))],
   [(str(n), None, D(100 + n)) for n in range(1, 6)] + [(str(n), I(200 + n), None) for n in range(1, 4)])
eq("... which is what the German entries were before",
   [(r["volume"], r["markets"].get("DE", {}).get("isbn13")) for r in extract(BOTH, "Kuro Quest (Light Novel)")
    if "DE" in r["markets"]], [(str(n), D(100 + n)) for n in range(1, 6)])

# ---- the pass itself, one article: the work the English article names is the work whose prose lines are read ----
IDENTITY = {"en:List of Kuro Quest volumes": {"canonical": "kuro-quest", "titles": {"en": "Kuro Quest"}}}
db3 = catalogue()
n = G.load_article(db3, WIKITEXT, "Kuro Quest (Light Novel)", "List of Kuro Quest volumes", IDENTITY)
eq("load_article: the article's three manga rows, Japanese and German (3 + 3 volumes), and nothing of the light novel's",
   (n, db3.execute("SELECT number, isbn13 FROM volume WHERE release_line_id=? ORDER BY number", (manga,)).fetchall()),
   ((3, 6), [(str(n), I(200 + n)) for n in range(1, 4)]))
eq("load_article: ... loaded into the work the identity map names (its manga line now has the German article's word too)",
   db3.execute("""SELECT COUNT(*) FROM claim c JOIN volume v ON v.id=c.entity_id WHERE v.release_line_id=? AND c.via='de'
                  AND c.field='isbn13'""", (manga,)).fetchone()[0], 3)
eq("load_article: an article with no table loads nothing", G.load_article(db3, "== Handlung ==\nText.", "Leer", "Empty", {}), (0, 0))
eq("load_article: only the work's OWN prose lines count -- the same tables under a work that has none load whole "
   "(5 Japanese rows, 3 German)",
   G.load_article(catalogue(), WIKITEXT, "Kuro Quest (Light Novel)", "Kuro Unknown", {}), (8, 8))

if FAILS:
    print("FAILED: " + ", ".join(FAILS))
    sys.exit(1)
print("all corpus-de tests passed")
