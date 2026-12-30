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
                   ("Jun Makki", "マッキ, ジュン", True), ("Koichi Morita", "モリタ, コウイチ", True), ("Kōichi Ember", "Kouichi Ember", True),
                   ("Fujino Ohmori", "ｵｵﾓﾘ, ﾌｼﾞﾉ", True), ("Ken Inoue", "イノウエ, ケン", True), ("Eiichirō Oda", "オダ, エイイチロウ", True), ("Rumi Ember", "ヨシダ, ショウコ", False),
                   ("Kim Jung-hyun", "Kim, Junghyun", True), ("Blue-Deep", "Blue Deep", True)):
    eq("%s / %s" % (a, b), N.person(a) == N.person(b), want)
eq("a name too short to tell people apart has no key", [N.person(x) for x in ("Oh", "", None)], [None] * 3)

for joined, one in (("Ada Ember, Ben Marlow, Eve", "Ben Marlow"), ("No Last Name, Porridge", "Porridge"), ("Ember, Ada", "Ada Ember"),
                    ("Ember, Ada & Marlow, Ben", "Marlow, Ben"), ("Based on Tin Men (Ada Ember)", "Ada Ember"), ("Park, Jin Hwan", "Jin Hwan Park")):
    eq("%r names %r" % (joined, one), N.person(one) in N.persons(joined), True)
eq("nobody is named by these", [sorted(N.persons(x)) for x in ("No Last Name", "Various Artists", "Various", "Anonymous", "concept", "KENT", "")], [[]] * 7)

# ---- 2. a catalogue ------------------------------------------------------------------------------------
TMP = tempfile.mkdtemp(prefix="opentome-new-")
JP = lambda n: isbn(n, "97840880")
W = lambda title: _id("w_", title.lower())


def catalogue(name):
    db = sqlite3.connect(os.path.join(TMP, name + ".db"))
    db.executescript(open(os.path.join(ROOT, "schema", "schema.sql"), encoding="utf8").read())
    db.executescript(R.STAGING_DDL)
    for title, author, market, n in (("Ember Vale", "Ada Ember", "JP", 1), ("Hollow Road", None, "JP", 2), ("Tin Harbour", None, "KR", 3),
                                     ("Stone Garden", None, "JP", 4)):
        markets = {"original": {"market": market, "isbn13": JP(n) if market == "JP" else isbn(n, "97911600"), "date": "2020-01-0%d" % n,
                                "date_precision": "day"}}
        if title == "Stone Garden":                 # has an English line, and no author either
            markets["licensed"] = {"market": "EN", "isbn13": isbn(1), "date": "2021-01-01", "date_precision": "day"}
        load(db, title, [{"volume": "1", "line": title, "medium": "manga", "markets": markets}], work_key=title.lower())
        if author:
            db.execute("INSERT INTO claim(entity,entity_id,field,value,source,licence,retrieved_at) VALUES('work',?,'author',?,'wikipedia','facts','x')",
                       (W(title), json.dumps([author])))
    # a library work: its line's name is no article's (the matcher reads those of any work)
    db.execute("UPDATE claim SET source='dnb' WHERE field='line_name' AND entity_id IN (SELECT id FROM release_line WHERE work_id=?)", (W("Tin Harbour"),))
    db.execute("INSERT OR REPLACE INTO meta VALUES('krcn:works_made',?)", (json.dumps([W("Tin Harbour")]),))
    db.execute("INSERT OR REPLACE INTO meta VALUES('krcn:authors',?)", (json.dumps({W("Tin Harbour"): ["Kim, Junghyun"]}),))
    db.commit()
    return db


def lists(db, *rows):
    """rows: (sources, title, [isbn numbers]) as unattached lines of stage 3g."""
    for sources, title, books in rows:
        for source in sources.split():
            key = "%s:ember press|%s" % (source, title.casefold())
            db.execute("INSERT INTO list_line VALUES(?,?,?,?,?,NULL,NULL,0)", (key, source, title, "Ember Press", len(books)))
            for k, n in enumerate(books, 1):
                db.execute("INSERT INTO list_member VALUES(?,?,?,?,?,?,'not_added',NULL,NULL,0)",
                           (source, key, str(k), isbn(n), "2026-0%d-01" % k, "https://example.org/%d" % n))
    db.commit()


def fact(n, authors, kind="Manga"):
    return {"isbn": isbn(n), "authors": authors, "kind": kind}


READ = {JP(2): ["サイガン, リョウヘイ"], JP(4): ["オオモリ, フジノ"]}
BOTH = "mangarelease prh"
CASES = (   # sources, title, books, what the title service gives as makers, verdict, works
    (BOTH, "Lantern Weather", [10, 11], ["Eve Holt"], "ready", []),
    ("mangarelease", "Paper Moons", [20], None, "one_source", []),
    ("lnrelease mangarelease", "Glass Orchard", [21], None, "one_source", []),              # two lists, one publisher's page
    (BOTH, "Ember Vale", [30], ["Someone Else"], "known", ["Ember Vale"]),
    (BOTH, "Tin Harbour", [31], ["Kim Jung-hyun"], "known", ["Tin Harbour"]),               # a work stage 3f made
    (BOTH, "Ember Vale: The Novel", [32], ["Someone Else"], "title_like", ["Ember Vale"]),  # a known title begins it
    (BOTH, "The Long Way Home", [40], ["Ryohei Saigan"], "author_known", ["Hollow Road"]),
    (BOTH, "Salt Stories", [41], ["Kim Jung-hyun"], "author_known", ["Tin Harbour"]),
    (BOTH, "Iron Letters", [42], ["Fujino Ohmori"], "author_known", ["Stone Garden"]),      # its work has an English line
    (BOTH, "River of Glass", [43], ["Holt Vale, Ryohei Saigan, Mo"], "author_known", ["Hollow Road"]),   # names run together
    (BOTH, "Quiet Engine", [50], [], "uncheckable", []),
    (BOTH, "Copper Birds", [51], ["KENT"], "uncheckable", []),                              # too short to compare
    (BOTH, "Silver Birds", [52], ["Various Artists"], "uncheckable", []),
    (BOTH, "-N", [53], ["Eve Holt"], "uncheckable", []),                                    # no title to compare
    (BOTH, "Lantern Weather Omnibus", [60], ["Eve Holt"], "edition", []),
    (BOTH, "Visions of Snow: Illustrators Book", [61], ["Eve Holt"], "edition", []),
    (BOTH, "The Art of Snow", [62], ["Eve Holt"], "edition", []),
    (BOTH, "Snow Lights Fan Book", [63], ["Eve Holt"], "edition", []),
    ("prh", "A Superhero Book", [70], ["Max Power"], None, None),                           # neither manga nor novel
    ("mangarelease", "Birch Letters", [80], None, "ready", []),                             # the library is the second source
    ("mangarelease", "Early Birds", [81], None, "one_source", []),                          # its record was made before the book
    ("mangarelease", "Cold Harbour Song", [82], None, "uncheckable", []))                   # an original title, but nobody named
db = catalogue("one")
lists(db, *[c[:3] for c in CASES])
FACTS = [fact(n, c[3], "Graphic Novel" if c[4] is None else "Manga") for c in CASES if c[3] is not None for n in c[2]]
LIBRARY = {isbn(80): {"authors": ["Marlow, Ben"], "titles": ["Shirakaba no tegami"], "id": "1", "prelim": False},
           isbn(81): {"authors": ["Marlow, Ben"], "titles": [], "id": "2", "prelim": True},
           isbn(82): {"authors": [], "titles": ["Samui minato no uta"], "id": "3", "prelim": False}}
judged = lambda read=READ, library=LIBRARY: {g["name"]: g for g in N.judge(db, FACTS, read, library)}
got = judged()
for _, title, _, _, verdict, works in CASES:
    g = got.get(title)
    eq("%s: %s" % (title, verdict), g and (g["verdict"], g["works"]), verdict and (verdict, [W(w) for w in works]))
eq("one series is one entry however many sources have it", (got["Lantern Weather"]["isbns"], got["Lantern Weather"]["sources"]),
   ([isbn(10), isbn(11)], ["distributor", "publisher"]))
eq("the library's second word", got["Birch Letters"]["sources"], ["library", "publisher"])
eq("the library's original title finds a known work",
   (lambda g: (g["verdict"], g["works"]))(judged(library={isbn(80): dict(LIBRARY[isbn(80)], titles=["Hollow Road"])})["Birch Letters"]),
   ("known", [W("Hollow Road")]))
eq("without the registry's readings nothing may count as checked", judged(read=None)["Lantern Weather"]["verdict"], "unchecked")
db.execute("DELETE FROM meta WHERE key='krcn:authors'")
eq("... nor without the makers stage 3f leaves", judged()["Lantern Weather"]["verdict"], "unchecked")
db.rollback()
db.execute("UPDATE list_member SET fate='elsewhere' WHERE isbn13=? AND source='prh'", (isbn(11),))
eq("a book of it is on an English line already", judged()["Lantern Weather"]["verdict"], "overlaps")
db.rollback()
vol = db.execute("SELECT v.id FROM volume v JOIN release_line r ON r.id=v.release_line_id WHERE r.market='EN'").fetchone()[0]
db.execute("UPDATE volume SET isbn13=? WHERE id=?", (isbn(11), vol))        # another list made the volume after this line was read
eq("... also when stage 3g did not see it", judged()["Lantern Weather"]["verdict"], "overlaps")
db.rollback()
db.execute("INSERT INTO claim(entity,entity_id,field,value,source,licence,retrieved_at) VALUES('volume',?,'isbn13',?,'openlibrary','facts','x')", (vol, isbn(11)))
eq("... or only a claim says so", judged()["Lantern Weather"]["verdict"], "overlaps")
db.rollback()

# ---- 3. the registry -----------------------------------------------------------------------------------
print("registry")
eq("asked about: the first Japanese book of every work without an author", sorted(N.unnamed(db)), [JP(2), JP(4)])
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
eq("... are kept; only the book it had no name for is asked about again", (N.readings([JP(2), JP(5)], cache, web, pause=0), len(web.asked)), ({JP(2): ["サイガン, リョウヘイ"], JP(5): []}, 2))
eq("no answer for a new one: None, and what is kept stays", (N.readings([JP(2), JP(6)], cache, Registry(OSError("down")), pause=0),
   N.readings([JP(2)], cache, web, pause=0)), (None, {JP(2): ["サイガン, リョウヘイ"]}))
eq("fewer answers than questions: none of them is trusted", N.readings([JP(7), JP(8)], cache, lambda isbns: [None], pause=0), None)
real, R.OFFLINE, asked = (N._ask, R.OFFLINE), True, []
N._ask = lambda isbns: asked.append(isbns) or [None] * len(isbns)
eq("offline: a new one is not asked about, what is kept is read", (N.readings([JP(9)], cache, pause=0), N.readings([JP(2)], cache, pause=0), asked),
   (None, {JP(2): ["サイガン, リョウヘイ"]}, []))
N._ask, R.OFFLINE = real
many = Registry({})
N.readings([JP(100 + k) for k in range(170)], tempfile.mkdtemp(prefix="opentome-new-"), many, pause=0)
eq("asked in blocks", [len(b) for b in many.asked], [80, 80, 10])

# ---- 4. the waiting list -------------------------------------------------------------------------------
print("waiting")
G = lambda name, verdict, *books: {"name": name, "verdict": verdict, "isbns": [isbn(n) for n in books]}
path, pending = os.path.join(cache, "waiting.json"), os.path.join(TMP, "pending.json")


def turn(day, *gs, passes=True):
    """One build that read its sources on `day`; `passes`: it reached its end."""
    out = [(g["name"], g["passed"]) for g in N.wait(list(gs), path, day, pending)]
    if passes:
        N.settle(pending, path)
    return out


LW = lambda *b, name="Lantern Weather", verdict="ready": G(name, verdict, *(b or (10, 11)))
eq("first build", turn("2027-01-03", LW(), G("Paper Moons", "one_source", 20)), [("Lantern Weather", 0), ("Paper Moons", 0)])
eq("another build on the same reading", turn("2027-01-03", LW()), [("Lantern Weather", 0)])
eq("another reading the same week does not count", [turn("2027-01-05", LW()), turn("2027-01-08", LW())], [[("Lantern Weather", 1)]] * 2)
eq("a build that fails after this stage counts for nothing", [turn("2027-01-10", LW(), passes=False), turn("2027-01-16", LW(), passes=False)],
   [[("Lantern Weather", 1)]] * 2)
eq("the next weekly build, and the one after: two passed; a new name changes nothing",
   [turn("2027-01-17", LW()), turn("2027-01-24", LW(name="Lantern Weather (Manga)"))], [[("Lantern Weather", 1)], [("Lantern Weather (Manga)", 2)]])
eq("a book that was not judged with it before starts the count again", turn("2027-01-31", LW(10, 11, 12)), [("Lantern Weather", 0)])
eq("... so does a build in which it is not ready", [turn("2027-02-07", LW(10, verdict="author_known")), turn("2027-02-14", LW(10))],
   [[("Lantern Weather", 0)]] * 2)
turn("2027-02-21", LW(10))
eq("a build that could not check leaves the count alone", [turn("2027-02-28", LW(10, verdict="unchecked")), turn("2027-03-01", LW(10))],
   [[("Lantern Weather", 0)], [("Lantern Weather", 2)]])
open(path, "w").write("{broken")
eq("a lost or broken list only means waiting longer", turn("2027-03-07", LW(10)), [("Lantern Weather", 0)])
open(path, "w").write("{}")
eq("a build that could not check is not one it passed", [turn("2027-03-07", LW(10, verdict="unchecked")), turn("2027-03-14", LW(10))][1], [("Lantern Weather", 0)])
open(path, "w").write("{}")
eq("six days apart is another week's reading", [turn(d, LW(10)) for d in ("2027-04-04", "2027-04-10", "2027-04-11")][2], [("Lantern Weather", 2)])
os.path.exists(pending) and os.remove(pending)
N.settle(pending, path)
eq("nothing to settle: the list stays", isbn(10) in json.load(open(path)), True)

# ---- 5. the library's records --------------------------------------------------------------------------
print("library")
import dnb_marc as M
import loc_sru as LS
REC = ('<record xmlns="http://www.loc.gov/MARC21/slim"><leader>00000cam a22000008%si 4500</leader><controlfield tag="001">%s</controlfield>'
       '<datafield tag="020" ind1=" " ind2=" "><subfield code="a">%s (paperback)</subfield></datafield>'
       '<datafield tag="040" ind1=" " ind2=" "><subfield code="a">%s</subfield></datafield></record>')
xml = "<c>%s</c>" % "".join(REC % x for x in ((" ", "1", isbn(80), "DLC"), (" ", "2", isbn(81), "YDX"), (" ", "3", isbn(82), "DLC")))
xml = xml.replace("00000cam a22000008 i 4500", "00000cam a2200000 i 4500", 1)
asked = []
real, LS.enumerate_loc = LS.enumerate_loc, lambda **kw: (asked.append((LS.LOC.offline, LS.REPORT)) or ({r["cf"]["001"]: r for r in M.records(xml)}, {}))
LS.LOC.offline, LS.REPORT = False, "x"
recs = N.library_records()
LS.enumerate_loc = real
eq("read from the cache only, and the library step's own report is left alone", asked, [(True, None)])
eq("only records the library made itself; one made before the book says so", {i: r["prelim"] for i, r in recs.items()}, {isbn(80): False, isbn(82): True})

# ---- 6. the stage writes nothing into the catalogue ----------------------------------------------------
print("stage")
for source, fetched in (("mangarelease", "2027-05-02T08:00:00+00:00"), ("prh", "2027-05-09T08:00:00+00:00")):
    db.execute("INSERT OR REPLACE INTO meta VALUES(?,?)", ("release_list:" + source, json.dumps({"fetched": fetched})))
db.commit()
db.close()
file = os.path.join(TMP, "one.db")
dump = lambda: [r for r in sqlite3.connect(file).iterdump()]
before, kept = dump(), open(path).read()
web = Registry({JP(2): RECORD("サイガン, リョウヘイ"), JP(4): RECORD("オオモリ, フジノ")})
out = N.run(file, facts=FACTS, library=LIBRARY, ask=web, cache=cache, listing=os.path.join(TMP, "new.tsv"), pending=pending, pause=0)
eq("the catalogue and the waiting list are unchanged", (dump() == before, open(path).read() == kept), (True, True))
eq("the listing has one line per series", len(open(os.path.join(TMP, "new.tsv"), encoding="utf8").read().splitlines()), len(out) + 1)
N.settle(pending, path)
eq("the day that counts is that of the oldest reading, not the build's", json.load(open(path))[isbn(80)], ["2027-05-02"])
opened = []
real, N.sqlite3.connect = N.sqlite3.connect, lambda *a, **kw: opened.append(a[0]) or real(*a, **kw)
N.run(file, facts=FACTS, library=LIBRARY, ask=web, cache=cache, listing=os.path.join(TMP, "new.tsv"), pending=pending, pause=0)
N.sqlite3.connect = real
eq("the catalogue is opened read-only", [p.endswith("?mode=ro") for p in opened], [True])

print("all new series tests passed" if not FAILS else "%d FAILED: %s" % (len(FAILS), FAILS))
sys.exit(1 if FAILS else 0)
