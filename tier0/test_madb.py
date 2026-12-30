"""Unit tests for tier0/madb.py (stage 3i: Japanese page counts and volumes from the Media Arts Database).
Run: python3 tier0/test_madb.py

No network, no build/: the records are written here in the dataset's own layout, every catalogue is built from
schema/schema.sql with schema/load.py (ids hash exactly as in a real build).
"""
import io, json, os, sqlite3, sys, tempfile, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for d in (HERE, os.path.join(ROOT, "schema"), os.path.join(ROOT, "tier2")):
    sys.path.insert(0, d)
import madb as D
from load import load, _id, LICENCE

FAILS = []
TMP = tempfile.mkdtemp(prefix="opentome-madb-")
LIBRARY = "https://ndlsearch.ndl.go.jp/books/R100000002-I03%07d"


def eq(label, got, want):
    ok = got == want
    print(("  ok   " if ok else "  FAIL ") + label + ("" if ok else f"  got={got!r} want={want!r}"))
    if not ok:
        FAILS.append(label)


def isbn(n):
    d = "97840910%04d" % n
    return d + str((10 - sum((1 if k % 2 == 0 else 3) * int(c) for k, c in enumerate(d)) % 10) % 10)


def rec(n, number="", pages="188p", name="灯の谷", series=None, date="2019-04-05", isbns=None, brand="谷コミックス",
        publisher="谷出版", library=False, **more):
    r = {"@id": "https://mediaarts-db.artmuseums.go.jp/id/M%d" % n, "schema:name": [name, {"@value": "ヒ", "@language": "ja-hrkt"}],
         "schema:isbn": isbn(n) if isbns is None else isbns, "schema:volumeNumber": number, "schema:numberOfPages": pages,
         "schema:datePublished": date, "schema:brand": [brand], "schema:publisher": publisher,
         "ma:dataPublisher": "メディア芸術データベース"}
    if series:
        r["schema:isPartOf"] = {"@id": "https://mediaarts-db.artmuseums.go.jp/id/" + series}
    if library:
        r["ma:dataPublisher"], r["ma:dataUrl"] = "NDLサーチ", LIBRARY % n
    return dict(r, **more)


def packed(records):
    """The dataset's file: a zip with one pretty-printed JSON-LD graph."""
    body = io.BytesIO()
    with zipfile.ZipFile(body, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("metadata101.json", json.dumps({"@context": {}, "@graph": records}, ensure_ascii=False, indent=2))
    return body.getvalue()


def rows(*records):
    return D.read_rows(D.distil(packed(records)).decode("utf8"))


def catalogue(name, works):
    """works: [(work_key, title, [(market, medium, line, [(number, isbn, date, precision)])])] -> db path."""
    path = os.path.join(TMP, name + ".db")
    if os.path.exists(path):
        os.remove(path)
    db = sqlite3.connect(path)
    db.executescript(open(os.path.join(ROOT, "schema", "schema.sql"), encoding="utf8").read())
    for key, title, lines in works:
        load(db, title, [{"volume": n, "line": line, "medium": med,
                          "markets": {"licensed": {"market": market, "isbn13": i, "date": d, "date_precision": p}}}
                         for market, med, line, vols in lines for n, i, d, p in vols], work_key=key)
    db.commit()
    db.close()
    return path


def line(key, name, medium="manga", market="JP"):
    return _id("rl_", _id("w_", key), medium, market, name)


def carry(volumes):
    """The artifact the last build published: {volume id: ISBN} of Japanese lines."""
    path = os.path.join(TMP, "carry.sqlite")
    if os.path.exists(path):
        os.remove(path)
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE volumes (tome_id TEXT, isbn13 TEXT)")
    db.executemany("INSERT INTO volumes VALUES(?,?)", volumes.items())
    db.commit()
    db.close()
    return path


def run(name, works, records, published=None, between=""):
    """Stage 3i, then `between` (SQL: what the later stages do to a row), then the page counts at the end of 7b."""
    path = catalogue(name, works)
    got = {"text": {"volumes.tsv": D.distil(packed(records)).decode("utf8")}, "fetched": "2027-01-10T09:00:00+00:00",
           "sha256": {"volumes.tsv": "x"}, "stale": False, "why": None}
    stats = D.run(path, carry(published) if published else "", got)
    eq("(%s) no page count before the ISBNs are final" % name, claims(path, "page_count"), [])
    db = sqlite3.connect(path); db.executescript(between); db.commit(); db.close()
    return path, dict(stats, pages=D.run_pages(path, got))


def q(path, sql, *a):
    db = sqlite3.connect(path)
    try:
        return db.execute(sql, a).fetchall()
    finally:
        db.close()


def claims(path, field):
    return q(path, """SELECT v.number, c.value FROM claim c JOIN volume v ON v.id=c.entity_id
                      WHERE c.source='madb' AND c.field=? ORDER BY CAST(v.number AS REAL)""", field)


# ---- 1. a record ----------------------------------------------------------------------------------
print("records")
for given, want in (("188p", 188), ("188 p", 188), ("188ｐ", 188), ("188", 188), ("[188]p", None), ("186p\u3000／\u300023p", None),
                    ("188冊", None), ("1冊(ページ付なし)", None), ("v. : ill. ; 19 cm.", None), ("", None), ("8p", None),
                    ("192, 4p", None), ("192 p. : ill. ; 18 cm.", 192), ("2400p", None)):
    eq("pages(%r)" % given, D.pages(given), want)
for given, want in (("7", "7"), ("第7巻", "7"), ("vol.7", "7"), ("Volume 7", "7"), ("７", "7"), ("07", "7"), ("no.7", "7"), ("#7", "7"),
                    ("7 / 第7巻", None), ("上", None), ("第7話", None), ("7-8", None), ("", None), ("2019", None)):
    eq("number(%r)" % given, D.number(given), want)
one, = rows(rec(1, "3", series="C11"))
eq("a record as the stage reads it", one, {"id": "M1", "isbn": isbn(1), "number": "3", "pages": 188, "month": "2019-04",
                                           "series": "C11", "name": "灯の谷"})
ten = isbn(1)[3:12]
ten += "0123456789X"[-sum((10 - k) * int(ch) for k, ch in enumerate(ten)) % 11]
eq("a ten-digit ISBN is the same book; a mistyped one is none", [r["isbn"] for r in rows(rec(1, isbns=ten), rec(2, isbns="4091999998"))], [isbn(1)])
eq("without a series record, the title, publisher and imprint are the series",
   [r["series"] for r in rows(rec(1), rec(2, brand="谷文庫"), rec(3, publisher="別の谷"))],
   ["灯の谷|谷出版|谷コミックス", "灯の谷|谷出版|谷文庫", "灯の谷|別の谷|谷コミックス"])
eq("a record without exactly one ISBN names no book", rows(rec(1, isbns=""), rec(2, isbns=[isbn(2), isbn(3)]), rec(3, isbns="9784091000000")), [])
eq("one ISBN written twice is one", [r["isbn"] for r in rows(rec(1, isbns=[isbn(1), isbn(1)[:3] + "-" + isbn(1)[3:]]))], [isbn(1)])
eq("a date is read to its month; a year alone or none is no month",
   [r["month"] for r in rows(rec(1, date="2019-04-05"), rec(2, date="2019-04"), rec(3, date="2019"), rec(4, date=""), rec(5, date="2019-13"))],
   ["2019-04", "2019-04", None, None, None])
eq("a record taken from the national library's own catalogue counts; one it holds for somebody else does not",
   [r["isbn"] for r in rows(rec(1, library=True), dict(rec(2, library=True), **{"ma:dataUrl": "https://ndlsearch.ndl.go.jp/books/R100000137-I1"}),
                            dict(rec(3), **{"ma:dataPublisher": "Somebody"}), dict(rec(4), **{"ma:dataPublisher": ""}))], [isbn(1)])
eq("another country's ISBN is no Japanese book", rows(rec(1, isbns="9781975300005")), [])
eq("a tab or a line break in a title does not break the kept copy", [r["name"] for r in rows(rec(1, name="灯\tの\n谷"))], ["灯 の 谷"])

# ---- 2. page counts -------------------------------------------------------------------------------
print("page counts")
VOLS = [(str(n), isbn(n), "2019-0%d-04" % n, "day") for n in range(1, 6)]
path, stats = run("pages", [("ember", "Ember Vale", [("JP", "manga", "Ember Vale", VOLS), ("EN", "manga", "Ember Vale", [("1", isbn(1), None, None)])])],
                  [rec(1, "1", "188p"), rec(2, "2", "190p"), rec(3, "3", "1冊(ページ付なし)"), rec(4, "4", "186p"), rec(104, "4", "250p", isbns=isbn(4)),
                   rec(5, "", "192p"), rec(105, "5", "192p", isbns=isbn(5))])
eq("a count goes to the Japanese volume with the ISBN; two records that disagree give none", claims(path, "page_count"),
   [("1", "188"), ("2", "190"), ("5", "192")])
eq("... on the Japanese line only", q(path, "SELECT DISTINCT rl.market FROM claim c JOIN volume v ON v.id=c.entity_id JOIN release_line rl ON rl.id=v.release_line_id WHERE c.source='madb'"), [("JP",)])
eq("... with its licence and the record's address", q(path, "SELECT DISTINCT licence, source_url FROM claim WHERE source='madb' AND value='188'"),
   [(LICENCE["madb"], "https://mediaarts-db.artmuseums.go.jp/id/M1")])
eq("the licence allows any use with credit", LICENCE["madb"], "open")
eq("a page count is all it says of a volume the catalogue has", q(path, "SELECT DISTINCT field FROM claim WHERE source='madb'"), [("page_count",)])
eq("... and its date stays", q(path, "SELECT release_date FROM volume v JOIN release_line rl ON rl.id=v.release_line_id WHERE rl.market='JP' AND number='1'"), [("2019-01-04",)])
COUNT = "SELECT v.number, r.value, r.basis FROM resolution r JOIN volume v ON v.id=r.entity_id WHERE r.field='page_count' ORDER BY 1"
eq("the count is resolved at once: no resolve pass follows", q(path, COUNT), [(n, p, "single_source") for n, p in (("1", "188"), ("2", "190"), ("5", "192"))])
ONLY = [("ember", "Ember Vale", [("JP", "manga", "Ember Vale", VOLS[:3])])]
three = [rec(1, "1", "181p"), rec(2, "2", "182p"), rec(3, "3", "183p"), rec(9, "3", "199p")]
VOL = lambda n: _id("v_", line("ember", "Ember Vale"), n)
path, stats = run("held", ONLY, three, between="UPDATE volume SET isbn13=NULL WHERE number='2'; UPDATE volume SET isbn13='%s' WHERE number='3'" % isbn(9))
eq("a count is the book's whose ISBN the volume ends with: none for a withheld ISBN, the corrected one's for a corrected one",
   claims(path, "page_count"), [("1", "181"), ("3", "199")])
path, stats = run("othernumber", ONLY, [rec(1, "2", "181p"), rec(2, "", "182p"), rec(3, "3", "183p")])
eq("a record that numbers the book otherwise gives no count: one of the two is wrong", (claims(path, "page_count"), stats["pages"]),
   ([("2", "182"), ("3", "183")], {"claimed": 2, "other_number": 1}))
SAID = """INSERT INTO claim(entity,entity_id,field,value,source,licence,retrieved_at) VALUES('volume','%s','page_count','%s','%s','open','t');
          INSERT INTO resolution(entity,entity_id,field,value,confidence,basis) VALUES('volume','%s','page_count','%s',0.5,'single_source');"""
path, stats = run("said", ONLY, three[:3], between=SAID % (VOL("1"), "177", "openlibrary", VOL("1"), "177") + SAID % (VOL("2"), "178", "correction", VOL("2"), "178"))
eq("it outranks Open Library's count, never another source's or a hand entry's", q(path, COUNT),
   [("1", "181", "single_source"), ("2", "178", "single_source"), ("3", "183", "single_source")])
path, stats = run("byhand", ONLY, three[:3], between="INSERT INTO override(entity,entity_id,field,value,reason,created_at) VALUES('volume','%s','page_count','179','x','t')" % VOL("2"))
eq("nor a count typed in by hand", claims(path, "page_count"), [("1", "181"), ("3", "183")])
path, stats = run("said", ONLY, three[:3], between=SAID % (VOL("1"), "177", "openlibrary", VOL("1"), "177") + SAID % (VOL("2"), "178", "correction", VOL("2"), "178"))
eq("... and says nothing where another has spoken", claims(path, "page_count"), [("1", "181"), ("3", "183")])
far = [rec(n, str(n), "%dp" % p) for n, p in ((1, 180), (2, 188), (3, 741), (4, 92), (5, 250))]
path, stats = run("far", [("ember", "Ember Vale", [("JP", "manga", "Ember Vale", VOLS)])], far)
eq("a count far from the line's others is a slip of the pen: left out", claims(path, "page_count"), [("1", "180"), ("2", "188"), ("5", "250")])
eq("... and reported", stats["pages"], {"claimed": 3, "far": 2})
path, stats = run("few", [("ember", "Ember Vale", [("JP", "manga", "Ember Vale", VOLS[:3])])], far[:3])
eq("with fewer than four counts there is no usual one", claims(path, "page_count"), [("1", "180"), ("2", "188"), ("3", "741")])
path, stats = run("novel", [("ember", "Ember Vale", [("JP", "light_novel", "Ember Vale", VOLS[:1])])], [rec(1, "1", "300p", date="2019-01"), rec(2, "2", date="2019-02")])
eq("a novel's count counts, but only a comic line gains volumes", (claims(path, "page_count"), claims(path, "volume_number")), ([("1", "300")], []))

# ---- 3. volumes -----------------------------------------------------------------------------------
print("volumes")
LINE = [("ember", "Ember Vale", [("JP", "manga", "Ember Vale", VOLS[:3])])]
more = [rec(n, str(n), series="C11") for n in (1, 2, 3, 4, 5)]
path, stats = run("made", LINE, more)
eq("the volumes that carry a line on are added", q(path, """SELECT id, number, isbn13, release_date, release_date_precision, release_date_type
                                                           FROM volume WHERE number IN ('4','5') ORDER BY number"""),
   [(_id("v_", line("ember", "Ember Vale"), n), n, isbn(int(n)), "2019-04", "month", "published") for n in ("4", "5")])
eq("... with what they rest on", [claims(path, f) for f in ("volume_number", "isbn13", "release_date", "page_count")],
   [[("4", "4"), ("5", "5")], [("4", isbn(4)), ("5", isbn(5))], [("4", "2019-04"), ("5", "2019-04")], [(str(n), "188") for n in range(1, 6)]])
eq("... and counted", stats["volumes"], {"created": 2})
eq("no line and no work is made", q(path, "SELECT (SELECT COUNT(*) FROM work), (SELECT COUNT(*) FROM release_line)"), [(1, 1)])
for label, records in (
        ("a gap before it", [m for m in more if m["schema:volumeNumber"] != "4"]),
        ("no month", more[:3] + [rec(4, "4", series="C11", date="")]),
        ("a book the catalogue numbers otherwise", [rec(1, "2", series="C11"), rec(2, "1", series="C11")] + more[2:4]),
        ("another series' number", more[:3] + [rec(4, "4", series="C99")]),
        ("a book older than the volume before it: an earlier edition's", more[:3] + [rec(4, "4", series="C11", date="2018-12")]),
        ("a book two series claim", more[:4] + [rec(204, "4", series="C99", isbns=isbn(4))]),
        ("a book under two numbers", more[:4] + [rec(204, "6", series="C11", isbns=isbn(4))])):
    path, stats = run("not", LINE, records)
    eq("not added: " + label, claims(path, "volume_number"), [])
path, stats = run("hole", [("ember", "Ember Vale", [("JP", "manga", "Ember Vale", [VOLS[0], VOLS[1], VOLS[3]])])], more[:4])
eq("a hole in a line is filled", claims(path, "volume_number"), [("3", "3")])
path, stats = run("hole-late", [("ember", "Ember Vale", [("JP", "manga", "Ember Vale", [VOLS[0], VOLS[1], VOLS[3]])])],
                  more[:2] + [rec(3, "3", series="C11", date="2024-06"), more[3]])
eq("... not by a book much younger than the volume after it: a later edition's", claims(path, "volume_number"), [])
path, stats = run("hole-imprint", [("ember", "Ember Vale", [("JP", "manga", "Ember Vale", [VOLS[0], VOLS[1], VOLS[3]])])],
                  more[:2] + [rec(3, "3", series="C11", date="2019-06"), more[3]])
eq("... the imprint page may run a month or two late", claims(path, "volume_number"), [("3", "3")])
path, stats = run("two", LINE, more[:3] + [rec(4, "4", series="C11", date="2019-08"), rec(204, "4", series="C11", date="2019-07")])
eq("of two books under one number the first published is the volume", claims(path, "isbn13"), [("4", isbn(204))])
path, stats = run("minor", LINE, [rec(3, "3", series="C11")] + [rec(n, str(n), series="C11") for n in range(301, 306)] + [rec(4, "4", series="C11")])
eq("a series that shares one book of three is another", claims(path, "volume_number"), [])
path, stats = run("fill", [("ember", "Ember Vale", [("JP", "manga", "Ember Vale", VOLS[:3] + [("4", None, "2019-07-04", "day")])])], more[:4])
eq("a volume without an ISBN gains it, and the count; its day stays", (claims(path, "isbn13"), claims(path, "page_count")[-1:], q(path, "SELECT isbn13, release_date FROM volume WHERE number='4'")),
   ([("4", isbn(4))], [("4", "188")], [(isbn(4), "2019-07-04")]))
db = sqlite3.connect(path); D.unload(db.cursor()); db.commit(); db.close()
eq("... and loses it again when the stage's work is undone", q(path, "SELECT isbn13, release_date FROM volume WHERE number='4'"), [(None, "2019-07-04")])
path, stats = run("clash", [("ember", "Ember Vale", [("JP", "manga", "Ember Vale", VOLS[:3] + [("4", isbn(44), "2019-07-04", "day")])])], more[:4])
eq("a volume with another ISBN keeps it", (claims(path, "isbn13"), stats["volumes"]), ([], {"number_clash": 1}))
print("what was published stays")
P4 = {VOL("4"): isbn(4)}
twin = rec(204, "4", series="C11", isbns=isbn(204))
path, stats = run("tie", LINE, more[:4] + [twin])
eq("two books under one number in one month: neither is the volume", claims(path, "volume_number"), [])
for label, records in (("a second edition of the same month", more[:4] + [twin]),
                       ("an older second edition", more[:4] + [dict(twin, **{"schema:datePublished": "2019-02"})]),
                       ("the volume before it is gone", more[:2] + [more[3]]),
                       ("a slip in the date before it", more[:3] + [rec(4, "4", series="C11", date="2019-01")])):
    works = [("ember", "Ember Vale", [("JP", "manga", "Ember Vale", VOLS[:2])])] if "gone" in label else LINE
    path, stats = run("stays", works, records, P4)
    eq("a published volume stays: " + label, claims(path, "isbn13"), [("4", isbn(4))])
path, stats = run("undated", LINE, more[:3] + [rec(4, "4", series="C11", date="")] + more[4:], P4)
eq("... without a day when its record has lost the month, and the next one still follows",
   (q(path, "SELECT number, release_date, release_date_precision, release_date_type FROM volume WHERE number IN ('4','5') ORDER BY 1"), claims(path, "release_date")),
   ([("4", None, None, None), ("5", "2019-04", "month", "published")], [("5", "2019-04")]))
path, stats = run("otherisbn", LINE, more[:3] + [rec(4, "4", series="C11", date="")], {VOL("4"): isbn(44)})
eq("... not under another ISBN than the published one", claims(path, "volume_number"), [])
path, stats = run("leftfile", LINE, more[:3], P4)
eq("... and not when the file no longer has the book", claims(path, "volume_number"), [])
print("a pasted ISBN")
for label, day, want in (("in another year is no match", "2008-04-04", []), ("in the same season is one", "2019-02-20", [str(n) for n in (2, 3, 4, 5)])):
    path, stats = run("pasted", [("ember", "Ember Vale", [("JP", "manga", "Ember Vale", [("1", isbn(1), day, "day")])])], more)
    eq("one shared book " + label, [n for n, _ in claims(path, "volume_number")], want)
path, stats = run("pastedfill", [("ember", "Ember Vale", [("JP", "manga", "Ember Vale", [("1", isbn(1), "2008-04-04", "day"), ("2", None, None, None)])])], more)
eq("... and fills no ISBN either", claims(path, "isbn13"), [])
path, stats = run("later", LINE, more[:3] + [rec(4, "4", series="C11", date="2031-05")])
eq("a month more than two years ahead is no plan", claims(path, "volume_number"), [])

# ---- 4. again, and without ------------------------------------------------------------------------
print("reruns")
path, stats = run("again", LINE, more)
first = q(path, "SELECT id, number, isbn13, release_date FROM volume ORDER BY id"), q(path, "SELECT entity_id, field, value FROM claim ORDER BY 1, 2, 3")
db = sqlite3.connect(path); D.unload(db.cursor()); db.commit(); db.close()
eq("unloading leaves the catalogue as it was", (q(path, "SELECT COUNT(*) FROM volume"), q(path, "SELECT COUNT(*) FROM claim WHERE source='madb'"), q(path, "SELECT COUNT(*) FROM resolution")), ([(3,)], [(0,)], [(0,)]))
got = {"text": {"volumes.tsv": D.distil(packed(more)).decode("utf8")}, "fetched": "2027-01-10T09:00:00+00:00", "sha256": {}, "stale": False, "why": None}
D.run(path, "", got); D.run_pages(path, got); D.run_pages(path, got)
eq("a second run gives the same", (q(path, "SELECT id, number, isbn13, release_date FROM volume ORDER BY id"), q(path, "SELECT entity_id, field, value FROM claim ORDER BY 1, 2, 3")), first)
eq("the build records which copy it read", json.loads(q(path, "SELECT value FROM meta WHERE key='madb'")[0][0])["fetched"], "2027-01-10T09:00:00+00:00")

# ---- 5. the file ----------------------------------------------------------------------------------
print("the file")
cache, asked = os.path.join(TMP, "cache"), []


def get(url, ua):
    asked.append((url, ua))
    return packed(more)


got = D.fetch(cache=cache, get=get, now="2027-01-10T09:00:00+00:00", offline=False, min_rows=3)
eq("the current release's volume file is asked for, by the project's name", (len(asked), asked[0][0].endswith("/releases/latest/download/metadata101_json.zip"),
   "OpenTome" in asked[0][1]), (1, True, True))
eq("... and kept without what is not used", [r["isbn"] for r in D.read_rows(got["text"]["volumes.tsv"])], [isbn(n) for n in range(1, 6)])
D.fetch(cache=cache, get=get, now="2027-01-17T09:00:00+00:00", offline=False, min_rows=3)
eq("a monthly file is not asked for every week", len(asked), 1)
D.fetch(cache=cache, get=get, now="2027-01-25T09:00:00+00:00", offline=False, min_rows=3)
eq("... but every second one", len(asked), 2)
bad = D.fetch(cache=cache, get=lambda u, a: b"<html>", now="2027-03-01T09:00:00+00:00", offline=False, min_rows=3)
for label, change in (("pages", lambda r: {k: v for k, v in r.items() if k != "schema:numberOfPages"}),
                      ("series", lambda r: dict(r, **{"schema:isPartOf": "C11"})), ("month", lambda r: dict(r, **{"schema:datePublished": "05/04/2019"}))):
    lost = D.fetch(cache=cache, get=lambda u, a: packed([change(r) for r in more]), now="2027-03-01T09:00:00+00:00", offline=False, min_rows=3)
    eq("a file that lost its %s leaves the kept copy" % label, lost["stale"], True)
eq("an answer that is no such file leaves the kept copy", (bad["stale"], len(D.read_rows(bad["text"]["volumes.tsv"]))), (True, 5))

# ---- 6. what guards the published file ------------------------------------------------------------
print("gate")
import contextlib
sys.path.insert(0, os.path.join(ROOT, "export"))
import test_artifact as TA
import corrections as C


def gate(change="", credit="...; Media Arts Database (CC BY) ..."):
    """The rules a catalogue this stage wrote fails, after `change` (SQL run on it)."""
    path, _ = run("gate", LINE, more)
    db = sqlite3.connect(path); db.executescript(change); db.commit(); db.close()
    art = os.path.join(tempfile.mkdtemp(prefix="opentome-madbgate-"), "art.sqlite")
    A = sqlite3.connect(art)
    A.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT)"); A.execute("INSERT INTO meta VALUES('attribution',?)", (credit,))
    A.execute("CREATE TABLE volumes (tome_id TEXT, isbn13 TEXT)")
    A.executemany("INSERT INTO volumes VALUES(?,?)", q(path, "SELECT id, isbn13 FROM volume"))
    A.commit(); A.close()
    n = len(TA.FAILS)
    with contextlib.redirect_stdout(io.StringIO()):
        TA.run_madb(art, path)
    got = TA.FAILS[n:]
    del TA.FAILS[n:]
    return got


ANY = " WHERE source='madb' AND field='page_count'"
for label, change, want in (
        ("what the stage writes passes", "", []),
        ("a claim on another market's volume fails", "UPDATE release_line SET market='EN'", ["Media Arts Database claims on an entity that is not a volume of a Japanese line"]),
        ("a field outside the allowlist fails", "UPDATE claim SET field='description'" + ANY, ["Media Arts Database claims outside the field allowlist"]),
        ("a claim under another licence fails", "UPDATE claim SET licence='mit'" + ANY, ["Media Arts Database claims not licensed as schema/load.py says"]),
        ("a claim cited to another site fails", "UPDATE claim SET source_url='https://ndlsearch.ndl.go.jp/x'" + ANY, ["Media Arts Database claims not cited to a record of the database"]),
        ("a day fails: the file's days are imprint and import days", "UPDATE claim SET value='2019-04-05' WHERE source='madb' AND field='release_date'", ["Media Arts Database dates finer than a month"]),
        ("a count on a volume that ships another ISBN fails", "UPDATE madb_pages SET isbn13='9784091000002' WHERE volume_id='%s'" % VOL("1"), ["Media Arts Database page counts on a volume that does not ship the counted book's ISBN"]),
        ("a line only this stage stands behind fails", "DELETE FROM volume WHERE number IN ('1','2','3'); DELETE FROM claim WHERE entity_id NOT IN (SELECT id FROM volume)", ["Japanese lines no source but the Media Arts Database stands behind"])):
    eq("gate: " + label, gate(change), want)
eq("gate: the artifact must credit it", gate(credit="..."), ["meta.attribution does not name the Media Arts Database"])
path, _ = run("byhand", LINE, more)
db = sqlite3.connect(path)
eq("a hand-entered volume goes onto the one this stage made", _id("v_", line("ember", "Ember Vale"), "4") in C.listed_volumes(db.cursor()), True)
db.close()

print()
if FAILS:
    print("%d FAILED: %s" % (len(FAILS), FAILS))
    sys.exit(1)
print("all Media Arts Database tests passed")
