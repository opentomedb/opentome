"""Unit tests for tier0/new_series.py (stage 3h: series the catalogue does not have yet, report only).
Run: python3 tier0/test_new_series.py

No network, no build/: every catalogue is built from schema/schema.sql, the registry is a stand-in.
"""
import json, os, sqlite3, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for d in (HERE, os.path.join(ROOT, "schema")):
    sys.path.insert(0, d)
import new_series as N
import release_lists as R
from load import load, _id

FAILS = []


def eq(label, got, want):
    ok = got == want
    print(("  ok   " if ok else "  FAIL ") + label + ("" if ok else f"  got={got!r} want={want!r}"))
    if not ok:
        FAILS.append(label)


def isbn(n, stem="97819750"):
    d = "%s%0*d" % (stem, 12 - len(stem), n)
    return d + str((10 - sum((1 if k % 2 == 0 else 3) * int(c) for k, c in enumerate(d)) % 10) % 10)


# ---- 1. one person, two spellings ----------------------------------------------------------------------
print("names")
eq("a kana reading in Latin letters", [N.latin(x) for x in ("サイガン, リョウヘイ", "ヨシダ, ショウコ", "マッキ, ジュン", "ヴァン, チャコ")],
   ["saigan ryouhei", "yoshida shouko", "makki jun", "van chako"])
for a, b, want in (("Ryohei Saigan", "サイガン, リョウヘイ", True), ("Shouko Yoshida", "ヨシダ, ショウコ", True), ("Shoko Yoshida", "ヨシダ, ショウコ", True),
                   ("Jun Makki", "マッキ, ジュン", True), ("Eiichirō Oda", "オダ, エイイチロウ", True), ("Rumi Ember", "ヨシダ, ショウコ", False),
                   ("Kim Jung-hyun", "Kim, Junghyun", True), ("Blue-Deep", "Blue Deep", True)):
    eq("%s / %s" % (a, b), N.person(a) == N.person(b), want)
eq("a name too short to tell people apart has no key", [N.person(x) for x in ("Oh", "", None)], [None] * 3)

# ---- 2. a catalogue ------------------------------------------------------------------------------------
TMP = tempfile.mkdtemp(prefix="opentome-new-")
JP = lambda n: isbn(n, "97840880")


def catalogue(name):
    db = sqlite3.connect(os.path.join(TMP, name + ".db"))
    db.executescript(open(os.path.join(ROOT, "schema", "schema.sql"), encoding="utf8").read())
    db.executescript(R.STAGING_DDL)
    for title, author, market, n in (("Ember Vale", "Ada Ember", "JP", 1), ("Hollow Road", None, "JP", 2), ("Tin Harbour", None, "KR", 3)):
        load(db, title, [{"volume": "1", "line": title, "medium": "manga", "markets": {"original": {
            "market": market, "isbn13": JP(n) if market == "JP" else isbn(n, "97911600"), "date": "2020-01-0%d" % n, "date_precision": "day"}}}], work_key=title.lower())
        if author:
            db.execute("INSERT INTO claim(entity,entity_id,field,value,source,licence,retrieved_at) VALUES('work',?,'author',?,'wikipedia','facts','x')",
                       (_id("w_", title.lower()), json.dumps([author])))
    # a library work: its line's name is no article's (the matcher reads those of any work)
    db.execute("UPDATE claim SET source='dnb' WHERE field='line_name' AND entity_id IN (SELECT id FROM release_line WHERE work_id=?)", (_id("w_", "tin harbour"),))
    db.execute("INSERT OR REPLACE INTO meta VALUES('krcn:works_made',?)", (json.dumps([_id("w_", "tin harbour")]),))
    db.execute("INSERT OR REPLACE INTO meta VALUES('krcn:authors',?)", (json.dumps({_id("w_", "tin harbour"): ["Kim, Junghyun"]}),))
    db.commit()
    return db


def lists(db, *rows):
    """rows: (source, title, [isbn numbers]) as unattached lines of stage 3g."""
    for source, title, books in rows:
        key = "%s:ember press|%s" % (source, title.casefold())
        db.execute("INSERT INTO list_line VALUES(?,?,?,?,?,NULL,NULL,0)", (key, source, title, "Ember Press", len(books)))
        for k, n in enumerate(books, 1):
            db.execute("INSERT INTO list_member VALUES(?,?,?,?,?,?,'not_added',NULL,NULL,0)",
                       (source, key, str(k), isbn(n), "2026-0%d-01" % k, "https://example.org/%d" % n))
    db.commit()


def fact(n, authors, kind="Manga"):
    return {"isbn": isbn(n), "authors": authors, "kind": kind}


READ = {JP(2): ["サイガン, リョウヘイ"]}
db = catalogue("one")
lists(db,
      ("mangarelease", "Lantern Weather", [10, 11]), ("prh", "Lantern Weather", [10, 11]),        # two sources, all new
      ("mangarelease", "Paper Moons", [20]),                                                      # one source
      ("mangarelease", "Ember Vale", [30]), ("prh", "Ember Vale", [30]),                          # the title is known
      ("mangarelease", "Tin Harbour", [40]), ("prh", "Tin Harbour", [40]),                        # ... of a work stage 3f made
      ("mangarelease", "The Long Way Home", [50]), ("prh", "The Long Way Home", [50]),            # Hollow Road's author
      ("mangarelease", "Salt Stories", [60]), ("prh", "Salt Stories", [60]),                      # Tin Harbour's
      ("mangarelease", "Quiet Engine", [70]), ("prh", "Quiet Engine", [70]),                      # nobody named
      ("mangarelease", "Lantern Weather Omnibus", [80]), ("prh", "Lantern Weather Omnibus", [80]),
      ("lnrelease", "Glass Orchard", [90]), ("mangarelease", "Glass Orchard", [90]),              # two lists, one publisher's site
      ("prh", "A Superhero Book", [95]),                                                          # neither manga nor novel
      ("mangarelease", "Birch Letters", [97]))                                                    # the library is the second source
FACTS = [fact(10, ["Eve Holt"]), fact(11, ["Eve Holt"]), fact(30, ["Someone Else"]), fact(40, ["Kim Jung-hyun"]), fact(50, ["Ryohei Saigan"]),
         fact(60, ["Kim Jung-hyun"]), fact(70, []), fact(80, ["Eve Holt"]), fact(95, ["Max Power"], "Graphic Novel")]
LIBRARY = {isbn(97): {"authors": ["Ben Vale"], "titles": ["Shirakaba no tegami"], "id": "2026000001"}}
got = {g["name"]: g for g in N.judge(db, FACTS, READ, LIBRARY)}
eq("each series and what becomes of it", {n: g["verdict"] for n, g in got.items()},
   {"Lantern Weather": "ready", "Paper Moons": "one_source", "Ember Vale": "known", "Tin Harbour": "known", "The Long Way Home": "author_known",
    "Salt Stories": "author_known", "Quiet Engine": "no_author", "Lantern Weather Omnibus": "edition", "Glass Orchard": "one_source", "Birch Letters": "ready"})
eq("the works a held series could be", [got[n]["works"] for n in ("Tin Harbour", "The Long Way Home", "Salt Stories")],
   [[_id("w_", "tin harbour")], [_id("w_", "hollow road")], [_id("w_", "tin harbour")]])
eq("one series is one entry however many sources have it", (got["Lantern Weather"]["isbns"], got["Lantern Weather"]["sources"]),
   ([isbn(10), isbn(11)], ["distributor", "publisher"]))
eq("the library's second word", got["Birch Letters"]["sources"], ["library", "publisher"])
db.execute("UPDATE list_member SET fate='elsewhere' WHERE isbn13=? AND source='prh'", (isbn(11),))
eq("a book of it is on an English line of the catalogue already", {g["name"]: g["verdict"] for g in N.judge(db, FACTS, READ, LIBRARY)}["Lantern Weather"], "overlaps")
db.execute("UPDATE list_member SET fate='not_added'")
LIBRARY[isbn(97)]["titles"] = ["Hollow Road"]
eq("the library's original title finds a known work", {g["name"]: (g["verdict"], g["works"]) for g in N.judge(db, FACTS, READ, LIBRARY)}["Birch Letters"],
   ("known", [_id("w_", "hollow road")]))
eq("without the registry's readings Hollow Road's author is not recognised: nothing may count as checked",
   {g["name"]: g["verdict"] for g in N.judge(db, FACTS, None, LIBRARY)}["Lantern Weather"], "unchecked")

# ---- 3. the registry -----------------------------------------------------------------------------------
print("registry")
eq("asked about: the first Japanese book of a work without an author or an English line", N.unnamed(db), [JP(2)])
RECORD = lambda *names: {"onix": {"DescriptiveDetail": {"Contributor": [{"PersonName": {"content": "x", "collationkey": n}} for n in names]}}}


class Registry:
    def __init__(self, answers):
        self.answers, self.asked = answers, []

    def __call__(self, isbns):
        self.asked.append(list(isbns))
        if isinstance(self.answers, Exception):
            raise self.answers
        return [self.answers.get(i) for i in isbns]


cache = tempfile.mkdtemp(prefix="opentome-new-")
web = Registry({JP(2): RECORD("サイガン, リョウヘイ", None)})
eq("the readings", N.readings([JP(2), JP(5)], cache, web, pause=0), {JP(2): ["サイガン, リョウヘイ"], JP(5): []})
eq("... are kept: no second question", (N.readings([JP(2), JP(5)], cache, web, pause=0), len(web.asked)), ({JP(2): ["サイガン, リョウヘイ"], JP(5): []}, 1))
eq("no answer for a new one: None, and what is kept stays", (N.readings([JP(2), JP(6)], cache, Registry(OSError("down")), pause=0),
   N.readings([JP(2)], cache, web, pause=0)), (None, {JP(2): ["サイガン, リョウヘイ"]}))
eq("fewer answers than questions: none of them is trusted", N.readings([JP(7), JP(8)], cache, lambda isbns: [None], pause=0), None)
many = Registry({})
N.readings([JP(100 + k) for k in range(170)], tempfile.mkdtemp(prefix="opentome-new-"), many, pause=0)
eq("asked in blocks", [len(b) for b in many.asked], [80, 80, 10])

# ---- 4. the waiting list -------------------------------------------------------------------------------
print("waiting")
G = lambda name, verdict, *books: {"name": name, "verdict": verdict, "isbns": [isbn(n) for n in books]}
path = os.path.join(cache, "waiting.json")
turn = lambda day, *gs: [(g["name"], g["passed"]) for g in N.wait(list(gs), path, day)]
eq("first build", turn("2027-01-03", G("Lantern Weather", "ready", 10, 11), G("Paper Moons", "one_source", 20)), [("Lantern Weather", 0), ("Paper Moons", 0)])
eq("the same build run again the same day", turn("2027-01-03", G("Lantern Weather", "ready", 10, 11)), [("Lantern Weather", 0)])
eq("a second build the same week does not count", turn("2027-01-05", G("Lantern Weather", "ready", 10, 11)), [("Lantern Weather", 1)])
eq("the next weekly build", turn("2027-01-10", G("Lantern Weather", "ready", 10, 11)), [("Lantern Weather", 1)])
eq("the one after: two weekly builds passed; a new name or a new volume changes nothing",
   turn("2027-01-17", G("Lantern Weather (Manga)", "ready", 10, 11, 12)), [("Lantern Weather (Manga)", 2)])
eq("a build in which it is not ready starts the count again", [turn("2027-01-24", G("Lantern Weather", "author_known", 10, 11, 12)),
   turn("2027-01-31", G("Lantern Weather", "ready", 10, 11, 12))], [[("Lantern Weather", 0)], [("Lantern Weather", 0)]])
turn("2027-02-07", G("Lantern Weather", "ready", 10))
eq("a build that could not check leaves the count alone", [turn("2027-02-14", G("Lantern Weather", "unchecked", 10)),
   turn("2027-02-15", G("Lantern Weather", "ready", 10))], [[("Lantern Weather", 0)], [("Lantern Weather", 2)]])
open(path, "w").write("{broken")
eq("a lost or broken list only means waiting longer", turn("2027-02-21", G("Lantern Weather", "ready", 10)), [("Lantern Weather", 0)])
open(path, "w").write("{}")
eq("a build that could not check is not one it passed", [turn("2027-03-07", G("Lantern Weather", "unchecked", 10)),
   turn("2027-03-14", G("Lantern Weather", "ready", 10))][1], [("Lantern Weather", 0)])

# ---- 5. the stage writes nothing into the catalogue ----------------------------------------------------
print("stage")
db.commit()
db.close()
file = os.path.join(TMP, "one.db")
dump = lambda: [r for r in sqlite3.connect(file).iterdump()]
before = dump()
out = N.run(file, facts=FACTS, library=LIBRARY, ask=web, cache=cache, day="2027-03-07", listing=os.path.join(TMP, "new.tsv"), pause=0)
eq("the catalogue is unchanged", dump() == before, True)
eq("the listing has one line per series", len(open(os.path.join(TMP, "new.tsv"), encoding="utf8").read().splitlines()), len(out) + 1)

print("all new series tests passed" if not FAILS else "%d FAILED: %s" % (len(FAILS), FAILS))
sys.exit(1 if FAILS else 0)
