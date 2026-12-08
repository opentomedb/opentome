#!/usr/bin/env python3
"""tier1/registry_witness.py -- Japan's book registry as a witness against an article's ISBN (2026-12-08).
Run: python3 tier1/test_registry_witness.py     (no network, invented series only)"""
import os, sqlite3, sys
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


# ---- inside the enrichment ---------------------------------------------------------------------------------
asked = []
def fake_fetch(url, interval=0.35, retries=3, fresh=False):
    asked.append(url)
    return [({"summary": dict(RECORDS[i], isbn=i)} if RECORDS.get(i) else None) for i in url.split("isbn=")[1].split(",")]
V._fetch = fake_fetch
E._fetch = fake_fetch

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

print("\n%d FAILED: %s" % (len(FAILS), FAILS) if FAILS else "\nall registry witness tests passed")
sys.exit(1 if FAILS else 0)
