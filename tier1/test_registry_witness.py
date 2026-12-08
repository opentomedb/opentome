#!/usr/bin/env python3
"""tier1/registry_witness.py -- Japan's book registry as a witness against an article's ISBN (2026-12-08).
Run: python3 tier1/test_registry_witness.py     (no network, invented series only)"""
import os, sqlite3, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import registry_witness as W
import verify as V
import enrich as E
from load import LICENCE          # schema/ is on the path once registry_witness is imported

FAILS = []
def eq(label, got, want):
    ok = got == want
    print(("  ok   " if ok else "  FAIL ") + label + ("" if ok else f"  got={got!r} want={want!r}"))
    if not ok: FAILS.append(label)


# ---- months ----------------------------------------------------------------------------------------------
eq("month: a day", W.month("2015-03-17"), "2015-03")
eq("month: a month", W.month("2015-03"), "2015-03")
eq("month: a bare year is not a month", W.month("2015"), None)
eq("month: nothing", (W.month(None), W.month("")), (None, None))
eq("month: not a date", W.month("2015-13"), None)
eq("apart: the same month", W.apart("2015-03", "2015-03"), 0)
eq("apart: across a year, either way", (W.apart("2014-12", "2015-02"), W.apart("2015-02", "2014-12")), (2, 2))


# ---- one line ----------------------------------------------------------------------------------------------
QUEST = "クロ クエスト"            # the line's work
def row(n, text, month="2015-03", own=("2015-03",), isbn=None):
    return {"id": "v%d" % n, "isbn": isbn or "97840000%05d" % n, "text": text, "month": month, "own": set(own)}

named = lambda text: "クエスト" in text and "クロ" in text
OWNED = {"9784000000048": "w_bound"}          # ISBNs another work's Japanese line carries, and the record names it
owner = lambda isbn, text: OWNED.get(isbn) if "バウンド" in text else None
home = [row(1, "クロ クエスト 1"), row(2, "クロ クエスト 2"), row(3, "クエスト : クロ 3")]
pasted = lambda **kw: row(48, "クロ バウンド 4", **dict(dict(month="2015-03", own=("2019-08",), isbn="9784000000048"), **kw))
judge = lambda rows: W.judge(rows, named, owner)

eq("a row whose record is another work's book, dated years from it, on a line with a home",
   judge(home + [pasted()]), {"v48": "w_bound"})
eq("a line registered under its work throughout: nothing", judge(home), {})
eq("the row's own date is the registry's month: one book listed twice, left alone",
   judge(home + [pasted(own=("2015-03",))]), {})
eq("one month apart is still the same book", (judge(home + [pasted(own=("2015-04",))]), judge(home + [pasted(own=("2015-02",))])), ({}, {}))
eq("two months apart is another book", judge(home + [pasted(own=("2015-05",))]), {"v48": "w_bound"})
eq("two articles date the row: both must be far from the registry's month",
   (judge(home + [pasted(own=("2019-08", "2019-09"))]), judge(home + [pasted(own=("2019-08", "2015-03"))])), ({"v48": "w_bound"}, {}))
eq("a row with no date of its own stays", judge(home + [pasted(own=())]), {})
eq("a record with no month stays", judge(home + [pasted(month=None)]), {})
eq("one other row registered under the work is not a home", judge(home[:1] + [pasted()]), {})
eq("two are", judge(home[:2] + [pasted()]), {"v48": "w_bound"})
eq("one ISBN copied down two rows is one record, not two",
   judge([row(1, "クロ クエスト 1"), row(2, "クロ クエスト 1", isbn="9784000000001"), pasted()]), {})
eq("a spin-off's section under its parent: no row is registered under the parent, nothing is judged",
   judge([pasted(), row(49, "クロ バウンド 5", own=("2019-12",), isbn="9784000000048")]), {})
eq("the record names no other work that carries the ISBN: stays",
   judge(home + [row(7, "エクストラ デイズ 1", own=("2019-08",))]), {})
eq("another work is named but does not carry this ISBN: stays",
   judge(home + [pasted(isbn="9784000000055")]), {})
eq("a record that names the line's work is never judged, whatever else it names",
   judge(home + [row(48, "クロ クエスト × クロ バウンド", own=("2019-08",), isbn="9784000000048")]), {})
eq("every pasted row of a line is named, each with its own work",
   W.judge(home + [pasted(), row(49, "クロ ファイル 2", own=("2018-01",), isbn="9784000000062")], named,
           lambda isbn, text: {"9784000000048": "w_bound", "9784000000062": "w_files"}.get(isbn)),
   {"v48": "w_bound", "v49": "w_files"})


# ---- the catalogue -----------------------------------------------------------------------------------------
def catalogue():
    db = sqlite3.connect(":memory:")
    db.executescript(open(os.path.join(os.path.dirname(HERE), "schema", "schema.sql"), encoding="utf8").read())
    works = (("w_quest", "Kuro Quest", "クロ クエスト"), ("w_bound", "Kuro Bound", "クロ バウンド"),
             ("w_files", "Kuro Files", None), ("w_side", "Kuro Side", None), ("w_twin", "Kuro Twin", "クロ ツイン"))
    for wid, title, native in works:
        db.execute("INSERT INTO work(id,primary_title,native_title,created_at,updated_at) VALUES(?,?,?,'x','x')", (wid, title, native))
    db.execute("INSERT INTO work_title(work_id,language,title,kind) VALUES('w_files','ja','クロ ファイル','official')")
    db.execute("INSERT INTO work_title(work_id,language,title,kind) VALUES('w_bound','en','Kuro Bound','official')")
    lines = (("rl_quest", "w_quest", "JP"), ("rl_bound", "w_bound", "JP"), ("rl_files", "w_files", "JP"),
             ("rl_side", "w_side", "JP"), ("rl_twin", "w_twin", "JP"), ("rl_twin_fr", "w_twin", "FR"), ("rl_quest_fr", "w_quest", "FR"))
    for rid, wid, market in lines:
        db.execute("INSERT INTO release_line(id,work_id,medium,market,language,created_at,updated_at) VALUES(?,?,'manga',?,?,'x','x')",
                   (rid, wid, market, market.lower()))
    return db

def vol(db, rid, n, isbn, wikipedia=None, publisher=None, via="en"):
    vid = "v_%s_%s" % (rid, n)
    db.execute("INSERT INTO volume(id,release_line_id,number,isbn13,created_at,updated_at) VALUES(?,?,?,?,'x','x')", (vid, rid, str(n), isbn))
    for source, date in (("wikipedia", wikipedia), ("publisher", publisher)):
        if date:
            db.execute("""INSERT INTO claim(entity,entity_id,field,value,source,source_url,licence,retrieved_at,via)
                          VALUES('volume',?,'release_date',?,?,NULL,'facts_only','x',?)""", (vid, date, source, via))
    return vid

I = lambda n: "97840000%05d" % n
def library():
    """Kuro Quest's line: rows 1-3 its own books; 4 and 5 carry Kuro Bound's volumes 4 and 5 (4 dated years away,
    5 dated like the registry's book); 6 carries Kuro Files 1's; 7 a book nobody else lists; 8 a Kuro Twin book
    only Kuro Twin's FRENCH line lists; 9 Kuro Bound 9's, and the article gives the row a bare year; 10 a book
    of Kuro Bound's line that the registry titles in English only."""
    db = catalogue()
    for n in (1, 2, 3):
        vol(db, "rl_quest", n, I(n), wikipedia="2014-0%d-04" % n)
    vol(db, "rl_quest", 4, I(104), wikipedia="2019-08-02")
    vol(db, "rl_quest", 5, I(105), wikipedia="2015-06-02")
    vol(db, "rl_quest", 6, I(201), publisher="2019-12-04")
    vol(db, "rl_quest", 7, I(301), wikipedia="2020-02-04")
    vol(db, "rl_quest", 8, I(401), wikipedia="2020-06-04")
    vol(db, "rl_quest", 9, I(109), wikipedia="2021")
    vol(db, "rl_quest", 10, I(107), wikipedia="2022-02-04")
    for n in (1, 2, 3, 4, 5, 7, 9):
        vol(db, "rl_bound", n, I(100 + n), wikipedia="2015-0%d-17" % min(n, 9))
    vol(db, "rl_files", 1, I(201), wikipedia="2016-05-09")
    vol(db, "rl_twin_fr", 1, I(401), wikipedia="2017-01-11")
    vol(db, "rl_quest_fr", 4, I(104), wikipedia="2022-03-02")          # a French row holding the same Japanese ISBN
    db.commit()
    return db

RECORDS = dict({I(n): {"title": "クロ クエスト %d" % n, "series": "ランタン文庫", "pubdate": "2014-0%d" % n} for n in (1, 2, 3)},
               **{I(100 + n): {"title": "クロ バウンド %d" % n, "series": "", "pubdate": "2015-0%d-17" % n} for n in (1, 2, 3, 4, 5, 9)})
RECORDS.update({I(107): {"title": "Kuro Bound 7", "series": "", "pubdate": "2015-07-17"},      # the work's ENGLISH title only
                I(201): {"title": "ファイル : クロ 1", "series": None, "pubdate": "201605"},
                I(301): {"title": "エクストラ デイズ 1", "series": "", "pubdate": "2016-01"},
                I(401): {"title": "クロ ツイン 1", "series": "", "pubdate": "2017-01"}})
URL = "https://api.openbd.jp/v1/get?isbn="
claims = lambda db: sorted(db.execute("""SELECT entity_id, value, source, source_url, licence, via FROM claim
                                         WHERE entity='volume' AND field='isbn_refuted'""").fetchall())

db = library()
out = W.refute(db, RECORDS, verbose=False)
eq("refute: the rows carrying another work's book, each with the work that owns it",
   out, {"v_rl_quest_4": (I(104), "w_bound"), "v_rl_quest_6": (I(201), "w_files")})
eq("refute: one claim per refuted ISBN -- the ISBN, the registry's title for it, the record; the registry is its source "
   "(it quotes the registry and is derived from it), so it carries the registry's licence",
   claims(db), [("v_rl_quest_4", I(104) + "|series:クロ バウンド 4", "openbd", URL + I(104), "noncommercial", ""),
                ("v_rl_quest_6", I(201) + "|series:ファイル : クロ 1", "openbd", URL + I(201), "noncommercial", "")])
# the audit (tier2/audit.py) fails a build on any claim whose licence is not its source's: a full rebuild stopped
# there on 2026-12-08, when this claim was filed under 'opentome' with the registry's licence
eq("refute: every claim it writes carries the licence of its source (schema/load.py LICENCE)",
   [(s, l) for _, _, s, _, l, _ in claims(db) if LICENCE.get(s) != l], [])
eq("refute: row 5 is dated like the registry's book (listed twice), 7 names nobody, 8's owner lists it in French only, "
   "9 has a bare year, 10's record carries no Japanese title of the other work",
   sorted(set("v_rl_quest_%d" % n for n in (5, 7, 8, 9, 10)) & set(out)), [])
eq("refute: the owner's own rows and the French row are untouched",
   [v for v in out if not v.startswith("v_rl_quest_")], [])
db2 = library()
db2.execute("UPDATE work SET native_title=NULL WHERE id='w_quest'")
eq("refute: a work with no Japanese title has no home, nothing of its line is judged", W.refute(db2, RECORDS, verbose=False), {})
db2 = library()
db2.execute("DELETE FROM volume WHERE id IN ('v_rl_quest_2', 'v_rl_quest_3')")
eq("refute: one registered row is not a home", W.refute(db2, RECORDS, verbose=False), {})
db2 = library()
db2.execute("""INSERT INTO claim(entity,entity_id,field,value,source,source_url,licence,retrieved_at,via)
               VALUES('volume','v_rl_quest_4','release_date','2015-04-20','wikipedia',NULL,'facts_only','x','fr')""")
eq("refute: a second article dating the row like the registry's book keeps it",
   sorted(W.refute(db2, RECORDS, verbose=False)), ["v_rl_quest_6"])
db2 = library()
db2.execute("""INSERT INTO claim(entity,entity_id,field,value,source,source_url,licence,retrieved_at,via)
               VALUES('volume','v_rl_quest_4','release_date','2015-04','openbd',NULL,'noncommercial','x','')""")
eq("refute: a date the registry itself filled in is not the row's own",
   sorted(W.refute(db2, RECORDS, verbose=False)), ["v_rl_quest_4", "v_rl_quest_6"])
eq("refute: no records, nothing judged", W.refute(library(), {}, verbose=False), {})
partial = {k: v for k, v in RECORDS.items() if k != I(2)}
eq("refute: only the records read count toward a home (one of three missing still leaves two)",
   sorted(W.refute(library(), partial, verbose=False)), ["v_rl_quest_4", "v_rl_quest_6"])
partial = {k: v for k, v in RECORDS.items() if k not in (I(2), I(3))}
eq("refute: ... and with one left there is no home", W.refute(library(), partial, verbose=False), {})
bare = dict(RECORDS, **{I(104): {"title": "クロ バウンド 4", "series": "", "pubdate": "2015"}})
eq("refute: a registry date that is only a year is not a month", sorted(W.refute(library(), bare, verbose=False)), ["v_rl_quest_6"])


# ---- the other ISBN a refuted row carries (2026-12-08, after the first full build) -----------------------------
# Of 74 rows refuted, 12 carried a different ISBN from another article. confirm() may CONFIRM such an ISBN: the
# registry's record for it names the row's work, its month is the row's own, and no other Japanese row lists it
# (another work's, or another volume of this one). It supplies nothing -- the ISBN is the article's claim -- it
# only says which claim is the registered book (tier2/resolve.py takes a confirmed ISBN in place of a refuted
# one, and no other). It is a pass of its own, run before each resolve: two of the 12 rows got their other ISBN
# only when a duplicate line was folded into theirs, after the enrichment.
def isbn_claim(db, vid, isbn, source="wikipedia", via="fr"):
    db.execute("""INSERT INTO claim(entity,entity_id,field,value,source,source_url,licence,retrieved_at,via)
                  VALUES('volume',?,'isbn13',?,?,NULL,'facts_only','x',?)""", (vid, isbn, source, via))

confirmed = lambda db: sorted(db.execute("""SELECT entity_id, value, source, source_url, licence, via FROM claim
                                            WHERE entity='volume' AND field='isbn_confirmed'""").fetchall())
OWN4 = {"title": "クロ クエスト 4", "series": "ランタン文庫", "pubdate": "2019-08"}     # row 4's own book, dated like the row
def other(alt=I(4), record=OWN4, via="fr", source="wikipedia", typed=None):
    """library(), refuted, where the English article types Kuro Bound 4's ISBN on row 4 and another claim gives
    the row `alt`. -> (db, what the registry answers when asked, the ISBNs it was asked)."""
    db = library()
    isbn_claim(db, "v_rl_quest_4", I(104), via="en")
    isbn_claim(db, "v_rl_quest_4", typed or alt, source=source, via=via)
    W.refute(db, RECORDS, verbose=False)
    asked = []
    def fetch(isbns):
        asked.append(list(isbns))
        return {alt: record} if record and alt in isbns else {}
    return db, fetch, asked

db, fetch, asked = other()
eq("confirm: the refutation itself confirms nothing and asks nothing more", (confirmed(db), asked), ([], []))
eq("confirm: the other ISBN's record names the row's work, in the row's own month: the row and its ISBN are returned",
   W.confirm(db, fetch, verbose=False), {"v_rl_quest_4": [I(4)]})
eq("confirm: ... and recorded -- the registry's claim, its licence, the record as its source",
   confirmed(db), [("v_rl_quest_4", I(4), "openbd", URL + I(4), "noncommercial", "")])
eq("confirm: the registry is asked once, about the other ISBN only", asked, [[I(4)]])
eq("confirm: its claim carries the licence of its source",
   [(s, l) for _, _, s, _, l, _ in confirmed(db) if LICENCE.get(s) != l], [])
eq("confirm: it claims no date for the row (the registry was asked which book this is, nothing else)",
   db.execute("SELECT COUNT(*) FROM claim WHERE entity_id='v_rl_quest_4' AND field='release_date' AND source='openbd'").fetchone()[0], 0)
before = (claims(db), confirmed(db))
W.confirm(db, fetch, verbose=False)
eq("confirm: a second pass changes nothing", (claims(db), confirmed(db)), before)

db, fetch, asked = other(record=None)
eq("confirm: the registry has no record for the other ISBN: not confirmed",
   (W.confirm(db, fetch, verbose=False), confirmed(db), asked), ({}, [], [[I(4)]]))
db, fetch, asked = other(record={"title": "エクストラ デイズ 4", "series": "", "pubdate": "2019-08"})
W.confirm(db, fetch, verbose=False)
eq("confirm: its record names another book: not confirmed", confirmed(db), [])
db, fetch, asked = other(record=dict(OWN4, pubdate="2015-01"))
W.confirm(db, fetch, verbose=False)
eq("confirm: its record names the work but is dated years from the row (another volume, a reprint): not confirmed",
   confirmed(db), [])
db, fetch, asked = other(record=dict(OWN4, pubdate="2019-09"))
W.confirm(db, fetch, verbose=False)
eq("confirm: one month apart is the row's book", [c[1] for c in confirmed(db)], [I(4)])
db, fetch, asked = other(record=dict(OWN4, pubdate="2019-10"))
W.confirm(db, fetch, verbose=False)
eq("confirm: two months apart is not", confirmed(db), [])
db, fetch, asked = other(record=dict(OWN4, pubdate="2019"))
W.confirm(db, fetch, verbose=False)
eq("confirm: a record dated to the year only says nothing", confirmed(db), [])
db, fetch, asked = other(record=dict(OWN4, pubdate=None))
W.confirm(db, fetch, verbose=False)
eq("confirm: nor does a record with no date", confirmed(db), [])

db, fetch, asked = other()
vol(db, "rl_files", 4, I(4), wikipedia="2019-08-20")
W.confirm(db, fetch, verbose=False)
eq("confirm: another work's Japanese line lists that ISBN as its own row: not confirmed", confirmed(db), [])
db, fetch, asked = other()
vol(db, "rl_files", 4, I(999), wikipedia="2019-08-20")
isbn_claim(db, "v_rl_files_4", I(4), via="de")
W.confirm(db, fetch, verbose=False)
eq("confirm: ... or one of its articles claims it for a row there: not confirmed", confirmed(db), [])
db, fetch, asked = other()
vol(db, "rl_files", 4, I(999), wikipedia="2019-08-20")
isbn_claim(db, "v_rl_files_4", "978-4-00-000000-4" if I(4) == "9784000000004" else I(4), via="de")
W.confirm(db, fetch, verbose=False)
eq("confirm: ... however that article types it (hyphens)", confirmed(db), [])
db, fetch, asked = other()
vol(db, "rl_twin_fr", 4, I(4), wikipedia="2019-08-20")
W.confirm(db, fetch, verbose=False)
eq("confirm: another work's FRENCH line listing it does not count (a Japanese ISBN in a French table)",
   [c[1] for c in confirmed(db)], [I(4)])
db, fetch, asked = other()
vol(db, "rl_twin_fr", 4, I(998), wikipedia="2019-08-20")
isbn_claim(db, "v_rl_twin_fr_4", I(4), via="fr")
W.confirm(db, fetch, verbose=False)
eq("confirm: ... nor does an article's claim on another work's French row", [c[1] for c in confirmed(db)], [I(4)])

# Another volume of the row's own work. A cell pasted up one row gives row 4 the ISBN of volume 5; were it taken,
# the line would hold it twice, the lower number would keep it (tier2/sanity.py rule B) and volume 5 would ship
# without its own ISBN. The record names the work, and two volumes out in one month pass the date test.
db, fetch, asked = other()
vol(db, "rl_quest", 44, I(4), wikipedia="2019-08-02")
W.confirm(db, fetch, verbose=False)
eq("confirm: another volume of the row's own work carries that ISBN: not confirmed (it is that volume's)", confirmed(db), [])
db, fetch, asked = other()
vol(db, "rl_quest", 44, I(997), wikipedia="2019-08-02")
isbn_claim(db, "v_rl_quest_44", I(4), via="de")
W.confirm(db, fetch, verbose=False)
eq("confirm: ... or an article claims it for another volume of the work: not confirmed", confirmed(db), [])
db, fetch, asked = other()
db.execute("INSERT INTO release_line(id,work_id,medium,market,language,created_at,updated_at) VALUES('rl_quest_b','w_quest','manga','JP','jp','x','x')")
vol(db, "rl_quest_b", 4, I(4), wikipedia="2019-08-02")
W.confirm(db, fetch, verbose=False)
eq("confirm: the same volume number on a second Japanese line of the work (a duplicate line, not folded yet) is "
   "the same book: confirmed", [c[1] for c in confirmed(db)], [I(4)])

db, fetch, asked = other(typed="978-4-00-000000-4" if I(4) == "9784000000004" else I(4))
W.confirm(db, fetch, verbose=False)
eq("confirm: an ISBN typed with hyphens is the same ISBN", ([c[1] for c in confirmed(db)], asked), ([I(4)], [[I(4)]]))
db, fetch, asked = other(typed="4000000041")
W.confirm(db, fetch, verbose=False)
eq("confirm: a claim that is not thirteen digits is never asked about", (confirmed(db), asked), ([], []))
db, fetch, asked = other(alt=I(104), record=None)
W.confirm(db, fetch, verbose=False)
eq("confirm: a second article carrying the refuted ISBN itself is not another ISBN", (confirmed(db), asked), ([], []))
db, fetch, asked = other()
eq("confirm: with nothing to ask the registry through, nothing is confirmed", (W.confirm(db, None, verbose=False), confirmed(db)), ({}, []))

db, fetch, asked = other()
isbn_claim(db, "v_rl_quest_4", I(5), via="de")
two = {I(4): OWN4, I(5): dict(OWN4, title="クロ クエスト 4 新装版")}
W.confirm(db, lambda isbns: {i: two[i] for i in isbns if i in two}, verbose=False)
eq("confirm: two other ISBNs, both the row's book by the record (two editions in one month): both are named, in order",
   confirmed(db), [("v_rl_quest_4", I(4) + "," + I(5), "openbd", URL + I(4), "noncommercial", "")])

db = library()
isbn_claim(db, "v_rl_quest_1", I(1), via="en")
isbn_claim(db, "v_rl_quest_1", I(4), via="fr")
W.refute(db, RECORDS, verbose=False)
asked = []
W.confirm(db, lambda isbns: asked.append(list(isbns)) or {}, verbose=False)
eq("confirm: a row that is not refuted is never looked at, whatever its articles disagree on", (confirmed(db), asked), ([], []))
db.execute("""INSERT INTO claim(entity,entity_id,field,value,source,source_url,licence,retrieved_at,via)
              VALUES('volume','v_rl_quest_1','isbn_refuted',?,'opentome',NULL,'open','x','')""", (I(1) + "|series:Other Thing",))
W.confirm(db, lambda isbns: asked.append(list(isbns)) or {I(4): OWN4}, verbose=False)
eq("confirm: nor is a row a LIBRARY refuted (the French witness: the registry holds no French books)", (confirmed(db), asked), ([], []))
db = library()
W.refute(db, RECORDS, verbose=False)
asked = []
W.confirm(db, lambda isbns: asked.append(list(isbns)) or {}, verbose=False)
eq("confirm: refuted rows with no other ISBN: the registry is not asked", (confirmed(db), asked), ([], []))

# Rows folded together after the refutation (stage 6c: a duplicate line merges into the work's own, and the
# dropped row's claims move to the kept one). Assassination Classroom 1 and 3 on 2026-12-08: the refuted ISBN came
# from one line's row and the right one from the other's, and they met only after the merge.
db = library()
isbn_claim(db, "v_rl_quest_4", I(104), via="en")
W.refute(db, RECORDS, verbose=False)
fetch = lambda isbns: {I(4): OWN4} if I(4) in isbns else {}
eq("confirm: before the fold the row carries no other ISBN", W.confirm(db, fetch, verbose=False), {})
isbn_claim(db, "v_rl_quest_4", I(4), via="fr")
eq("confirm: the pass after the fold confirms the ISBN the folded row brought", W.confirm(db, fetch, verbose=False), {"v_rl_quest_4": [I(4)]})
db.execute("DELETE FROM claim WHERE entity_id='v_rl_quest_4' AND field='isbn13' AND value=?", (I(4),))
eq("confirm: a confirmation is withdrawn once the row no longer carries that ISBN",
   (W.confirm(db, fetch, verbose=False), confirmed(db)), ({}, []))
isbn_claim(db, "v_rl_quest_4", I(4), via="fr")
W.confirm(db, fetch, verbose=False)
vol(db, "rl_files", 4, I(4), wikipedia="2019-08-20")
eq("confirm: ... or once another work's row turns up with it", (W.confirm(db, fetch, verbose=False), confirmed(db)), ({}, []))
db, fetch, asked = other()
W.confirm(db, fetch, verbose=False)
db.execute("DELETE FROM claim WHERE entity_id='v_rl_quest_4' AND field='isbn_refuted'")
eq("confirm: ... or once the row is no longer refuted", (W.confirm(db, fetch, verbose=False), confirmed(db)), ({}, []))


# ---- inside the enrichment ---------------------------------------------------------------------------------
asked = []
def fake_fetch(url, interval=0.35, retries=3, fresh=False, cache=True):
    asked.append(url)
    return [({"summary": dict(RECORDS[i], isbn=i)} if RECORDS.get(i) else None) for i in url.split("isbn=")[1].split(",")]
V._fetch = fake_fetch
E._fetch = fake_fetch
def empty_cache():
    """A cache with no answer of the registry's in it (they are kept by ISBN: tier1/test_registry_store.py)."""
    V.CACHE = tempfile.mkdtemp(prefix="registry-witness-")
    del asked[:]
empty_cache()

db = library()
n, ins = E.enrich_openbd(db)
dated = lambda db: sorted(v for (v,) in db.execute("SELECT entity_id FROM claim WHERE field='release_date' AND source='openbd'"))
eq("enrich_openbd: the refuted ISBNs are recorded", [c[0] for c in claims(db)], ["v_rl_quest_4", "v_rl_quest_6"])
eq("enrich_openbd: the registry's date for a refuted ISBN is the other book's and is not claimed for the row",
   [v for v in dated(db) if v in ("v_rl_quest_4", "v_rl_quest_6")], [])
eq("enrich_openbd: every other row keeps its date -- the owners' rows and the row listed twice",
   [v for v in ("v_rl_bound_4", "v_rl_files_1", "v_rl_quest_5", "v_rl_quest_1") if v in dated(db)],
   ["v_rl_bound_4", "v_rl_files_1", "v_rl_quest_5", "v_rl_quest_1"])
eq("enrich_openbd: the registry's title stays on the refuted row (the twin check reads it)",
   db.execute("SELECT COUNT(*) FROM claim WHERE field='registry_title' AND entity_id='v_rl_quest_4'").fetchone()[0], 1)
eq("enrich_openbd: one request, as before", len(asked), 1)
eq("enrich_openbd: its tally counts the dates written", (n, ins), (18, len(dated(db))))
before = (claims(db), dated(db))
E.enrich_openbd(db)
eq("enrich_openbd: a second pass changes nothing (a refuted row is still without the other book's date)",
   (claims(db), dated(db)), before)

RECORDS[I(4)] = OWN4
db = library()
isbn_claim(db, "v_rl_quest_4", I(104), via="en")
isbn_claim(db, "v_rl_quest_4", I(4), via="fr")
empty_cache()
E.enrich_openbd(db)
eq("enrich_openbd: the enrichment refutes and stops there -- one request, nothing confirmed (the pass before resolve does that)",
   (len(asked), [c[0] for c in claims(db)], confirmed(db)), (1, ["v_rl_quest_4", "v_rl_quest_6"], []))

# ---- the pass, as the build runs it: python3 tier1/registry_witness.py DB ------------------------------------
path = os.path.join(tempfile.mkdtemp(), "t.db")
disk = sqlite3.connect(path)
db.backup(disk)
disk.close()
del asked[:]
eq("the pass: exit 0", W.main([path]), 0)
disk = sqlite3.connect(path)
eq("the pass: it asks the registry about the other ISBN through the project's client, and its claim is saved",
   ([u.split("isbn=")[1] for u in asked], [c[:2] for c in confirmed(disk)]), ([I(4)], [("v_rl_quest_4", I(4))]))
eq("the pass: no date of the registry's is claimed for the row", [v for v in dated(disk) if v == "v_rl_quest_4"], [])
disk.close()

# The registry does not answer (an outage; the ISBN was never asked, so the cache has nothing). Carrying on
# would ship those rows without the ISBN an article gives them, and say nothing: the pass stops the build instead.
failed = []
empty_cache()
V._fetch = lambda url, interval=0.35, retries=3, fresh=False, cache=True: {"_error": "timed out"}
eq("openbd_records: an unanswered request is skipped as before, and named when the caller asks",
   (V.openbd_records([I(4), I(5)]), V.openbd_records([I(4), I(5)], failed=failed), failed), ({}, {}, [I(4), I(5)]))
disk = sqlite3.connect(path)
disk.execute("DELETE FROM claim WHERE field='isbn_confirmed'")
disk.commit()
disk.close()
eq("the pass: the registry does not answer -> exit 1, the build stops", W.main([path]), 1)
disk = sqlite3.connect(path)
eq("the pass: ... and nothing is confirmed", confirmed(disk), [])
disk.close()
V._fetch = fake_fetch
eq("the pass: wrong arguments -> exit 2", W.main([]), 2)
del RECORDS[I(4)]

# ---- the build runs the pass before EVERY resolve -----------------------------------------------------------
# A resolve that runs without it reads no confirmation: the refuted ISBN wins, the hold empties the row, and the
# ISBN the row should ship is lost without a word (after the 6c merges: two rows on 2026-12-08).
script = open(os.path.join(os.path.dirname(HERE), "tier0", "rebuild_all.sh"), encoding="utf8").read().splitlines()
runs = [l for l in script if not l.lstrip().startswith("#")]
resolves = [i for i, l in enumerate(runs) if 'tier2/resolve.py "$DB"' in l and "--dates" not in l]
eq("rebuild_all.sh: resolve runs twice (stage 6, and again after the 6c merges)", len(resolves), 2)
eq("rebuild_all.sh: the confirmation pass is the command right before each of them",
   [i for i in resolves if 'python3 tier1/registry_witness.py "$DB"' not in runs[i - 1]
    and not ('python3 tier1/registry_witness.py "$DB"' in runs[i] and runs[i].index("registry_witness.py") < runs[i].index("tier2/resolve.py"))], [])

print("\n%d FAILED: %s" % (len(FAILS), FAILS) if FAILS else "\nall registry witness tests passed")
sys.exit(1 if FAILS else 0)
