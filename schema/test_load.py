#!/usr/bin/env python3
"""schema/load.py: one claim per article, the publisher URL's ISBN. Run: python3 schema/test_load.py"""
import os, sqlite3, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import load as L

FAILS = []
def eq(label, got, want):
    ok = got == want
    print(("  ok   " if ok else "  FAIL ") + label + ("" if ok else f"  got={got!r} want={want!r}"))
    if not ok: FAILS.append(label)

def fresh():
    db = sqlite3.connect(":memory:")
    db.executescript(open(os.path.join(HERE, "schema.sql")).read())
    return db

def rec(wiki, article, volume, date, isbn, date_source=None, market="JP", role="original"):
    m = {"date": date, "date_precision": "day", "isbn13": isbn, "market": market}
    if date_source: m["date_source"] = date_source
    return {"article": article, "wiki": wiki, "volume": volume, "markets": {role: m}}

# --- the heading-cleaner fix (2026-12-01): the line id hashes the KEY name, the line_name claim is the written one --
db = fresh()
r = dict(rec("en", "List of Sample Saga chapters", "1", "2010-01-18", "9784091227714"),
         line="Sample Saga (Arc (Iyashi-hen)", line_title={"Sample Saga (Arc (Iyashi-hen)": "Sample Saga (Arc (Iyashi-hen))"})
L.load(db, "Sample Saga", [r])
rid = L._id("rl_", L._id("w_", "Sample Saga"), "manga", "JP", "Sample Saga (Arc (Iyashi-hen)")
eq("a line keyed on its pre-fix name keeps that id and is written with its title",
   db.execute("SELECT entity_id, value FROM claim WHERE entity='release_line' AND field='line_name'").fetchall(),
   [(rid, "Sample Saga (Arc (Iyashi-hen))")])

# two headings of one article that share a key name but not a written one ("Saison ({{1re|partie}})" and "Saison"):
# the line keeps its key name, whatever the record order
for order in (1, -1):
    db = fresh()
    a = dict(rec("en", "List of Sample Saga chapters", "1", "2010-01-18", "9784091227721"), line="Sample Saga (Saison)",
             line_title={"Sample Saga (Saison)": "Sample Saga (Saison (1re partie))"})
    b = dict(rec("en", "List of Sample Saga chapters", "2", "2010-02-18", "9784091227738"), line="Sample Saga (Saison)")
    L.load(db, "Sample Saga", [a, b][::order])
    eq("records disagreeing on a key's written name keep the key name (order %d)" % order,
       db.execute("SELECT value FROM claim WHERE entity='release_line' AND field='line_name'").fetchall(),
       [("Sample Saga (Saison)",)])

# --- R1: two articles, one volume -> two claims, keyed by the article's wiki ---------------------------
db = fresh()
L.load(db, "Sample Saga", [rec("en", "List of Sample Saga chapters", "12", "2010-01-18", "9784091227713")])
L.load(db, "Sample Saga", [rec("fr", "Liste des chapitres de Sample Saga", "12", "2011-01-18", "9784091227713")])
claims = db.execute("""SELECT source, via, value FROM claim WHERE entity='volume' AND field='release_date'
                       ORDER BY via""").fetchall()
eq("two wikipedia date claims, one per article", claims,
   [("wikipedia", "en", "2010-01-18"), ("wikipedia", "fr", "2011-01-18")])
eq("the volume row keeps the first article's value (resolve writes back later)",
   db.execute("SELECT release_date FROM volume").fetchone(), ("2010-01-18",))
eq("the same article loaded twice replaces, never doubles",
   (L.load(db, "Sample Saga", [rec("fr", "Liste des chapitres de Sample Saga", "12", "2011-01-19", "9784091227713")]),
    db.execute("SELECT COUNT(*), MAX(value) FROM claim WHERE entity='volume' AND field='release_date' AND via='fr'").fetchone()),
   ((db.execute("SELECT id FROM work").fetchone()[0], 1, 1, 2), (1, "2011-01-19")))
eq("the line's name stays one claim, the last article's (names do not change with via)",
   db.execute("SELECT via, source_url FROM claim WHERE entity='release_line' AND field='line_name'").fetchall(),
   [("", "Liste des chapitres de Sample Saga")])

# --- one article, two rows for one number (a collected-edition table repeats the number): the FIRST row is the
# article's claim, as it was the row's value before claim.via; the last row's reissue date pushed 19 English
# volumes out of order in the seventh local rebuild ("I'm in Love with the Villainess" vol 3: 2021-06-03, then
# 2024-08-29). A later load of the same article still replaces (a corrected re-run).
db = fresh()
L.load(db, "Sample Saga", [rec("en", "List of Sample Saga chapters", "3", "2021-06-03", "9781645058526"),
                           rec("en", "List of Sample Saga chapters", "3", "2024-08-29", "9798888433874")])
eq("the first row of an article is its claim; a repeated number in the same article is ignored",
   db.execute("SELECT field, value FROM claim WHERE entity='volume' AND via='en' ORDER BY field").fetchall(),
   [("isbn13", "9781645058526"), ("release_date", "2021-06-03")])
L.load(db, "Sample Saga", [rec("en", "List of Sample Saga chapters", "3", "2021-06-10", "9781645058526")])
eq("the same article loaded again (a re-run) replaces the first row's claim",
   db.execute("SELECT value FROM claim WHERE entity='volume' AND via='en' AND field='release_date'").fetchall(), [("2021-06-10",)])

# --- R2: the publisher's URL states the ISBN -------------------------------------------------------------
db = fresh()
L.load(db, "Prison Sample", [rec("en", "List of Prison Sample chapters", "4", "2016-07-19", "9780316346122",
                                 date_source="http://www.hachettebookgroup.com/titles/x/prison-sample-vol-4/9780316346153/?yen",
                                 market="EN", role="licensed")])
got = sorted(db.execute("SELECT source, value FROM claim WHERE entity='volume' AND field='isbn13'").fetchall())
eq("publisher claim = the URL's ISBN; the cell stays the wikipedia claim", got,
   [("publisher", "9780316346153"), ("wikipedia", "9780316346122")])
eq("the date claim is attributed to the publisher URL (the URL carries no date)",
   db.execute("SELECT source, value FROM claim WHERE entity='volume' AND field='release_date'").fetchall(),
   [("publisher", "2016-07-19")])
db = fresh()
L.load(db, "Prison Sample", [rec("ja", "監獄サンプル", "26", "2017-08-04", "9784065104255",
                                 date_source="http://kc.kodansha.co.jp/product?isbn=9784065100912")])
eq("kodansha query-string ISBN", sorted(db.execute("SELECT source, value FROM claim WHERE field='isbn13'").fetchall()),
   [("publisher", "9784065100912"), ("wikipedia", "9784065104255")])
db = fresh()
L.load(db, "Prison Sample", [rec("ja", "監獄サンプル", "27", "2017-11-06", "9784065104255",
                                 date_source="http://kc.kodansha.co.jp/product?isbn=9784065104255")])
eq("URL and cell agree: one publisher claim, no wikipedia double",
   db.execute("SELECT source, value FROM claim WHERE field='isbn13'").fetchall(), [("publisher", "9784065104255")])
db = fresh()
L.load(db, "Prison Sample", [rec("ja", "監獄サンプル", "1", "2011-02-04", "9784063844054",
                                 date_source="https://kc.kodansha.co.jp/product?item=0000016776")])
eq("no ISBN in the URL: the cell's ISBN is the publisher claim, as before",
   db.execute("SELECT source, value FROM claim WHERE field='isbn13'").fetchall(), [("publisher", "9784063844054")])
eq("url_isbn: hyphenated shueisha", L.url_isbn("http://books.shueisha.co.jp/items/contents.html?isbn=978-4-08-880566-5"), "9784088805665")
eq("url_isbn: a bad check digit is ignored", L.url_isbn("https://yenpress.com/9781975372584/x"), None)
eq("url_isbn: no ISBN", L.url_isbn("https://kc.kodansha.co.jp/product?item=0000016776"), None)

# --- a row the article filled by repeating the row above (tier0/collapse.py, 2026-12-07): the volume keeps its
#     number with no data, and the hold is on record the way a stage 6b hold is ------------------------------
db = fresh()
held = {"article": "Sample Saga", "wiki": "fr", "volume": "18", "markets": {"licensed": {"market": "FR", "held": "repeated-row:17"}}}
L.load(db, "Sample Saga", [rec("fr", "Sample Saga", "17", "2017-08-23", "9782344021903", market="FR", role="licensed"), held])
eq("a held row is a volume with its number and no data",
   db.execute("SELECT number, isbn13, release_date FROM volume ORDER BY number").fetchall(),
   [("17", "9782344021903", "2017-08-23"), ("18", None, None)])
eq("the hold is an opentome claim naming the row it repeated",
   db.execute("""SELECT v.number, c.field, c.value, c.source, c.licence FROM claim c JOIN volume v ON v.id=c.entity_id
                 WHERE c.entity='volume' AND c.field='isbn_held'""").fetchall(),
   [("18", "isbn_held", "repeated-row:17", "opentome", "open")])
eq("a held row writes no date or ISBN claim",
   db.execute("""SELECT COUNT(*) FROM claim c JOIN volume v ON v.id=c.entity_id WHERE v.number='18'
                 AND c.field IN ('release_date', 'isbn13')""").fetchone(), (0,))

print("\n%d failure(s)" % len(FAILS)); sys.exit(1 if FAILS else 0)
