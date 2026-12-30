"""Unit tests for tier0/release_lists.py (stage 3g: English print volumes from the release lists).
Run: python3 tier0/test_release_lists.py

No network, no build/: the list files are small texts written here, every catalogue is built from
schema/schema.sql with schema/load.py (ids hash exactly as in a real build).
"""
import os, sqlite3, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for d in (HERE, os.path.join(ROOT, "schema"), os.path.join(ROOT, "tier2")):
    sys.path.insert(0, d)
import release_lists as R
import isbn as I
from load import load, _id, LICENCE

FAILS = []
TMP = tempfile.mkdtemp(prefix="opentome-lists-")
SITES = {"Ember Press": "emberpress.example", "Vale Books": "valebooks.example"}


def eq(label, got, want):
    ok = got == want
    print(("  ok   " if ok else "  FAIL ") + label + ("" if ok else f"  got={got!r} want={want!r}"))
    if not ok:
        FAILS.append(label)


def isbn(n):
    """A valid ISBN-13 for test book n."""
    d = "97819750%04d" % n
    return d + str((10 - sum((1 if k % 2 == 0 else 3) * int(c) for k, c in enumerate(d)) % 10) % 10)


def csv_line(*cells):
    return ",".join('"%s"' % c.replace('"', '""') if ("," in c or '"' in c) else c for c in cells) + "\n"


def book(key, link, pub, title, vol, fmt, isbn_, date):
    return csv_line(key, link, pub, title, vol, fmt, isbn_, date)


def raw(key, link, source, pub, title, index, fmt, isbn_, date):
    return csv_line(key, link, source, pub, title, index, fmt, isbn_, date)


def page(n, site="emberpress.example"):
    return "https://%s/titles/%d" % (site, n)


def both(pub, title, vol, fmt, n, date, link=None, source=None, key="embervale"):
    """One published row and the list's own raw row behind it -> (books line, info line)."""
    link = link or page(n, SITES.get(pub, "emberpress.example"))
    return (book(key, link, pub, title, vol, fmt, isbn(n), date),
            raw(key, link, source or pub, pub, "%s Vol. %s" % (title, vol), vol, fmt, isbn(n), date))


def rows_of(pairs):
    return R.read_rows("".join(b for b, _ in pairs), "".join(i for _, i in pairs), SITES)


def catalogue(name, works):
    """works: [(work_key, title, [(market, medium, line, [(number, isbn, date, precision)])])] -> db path."""
    path = os.path.join(TMP, name + ".db")
    if os.path.exists(path):
        os.remove(path)
    db = sqlite3.connect(path)
    db.executescript(open(os.path.join(ROOT, "schema", "schema.sql"), encoding="utf8").read())
    for key, title, lines in works:
        recs = [{"volume": n, "line": line, "medium": med,
                 "markets": {"licensed": {"market": market, "isbn13": i, "date": d, "date_precision": p}}}
                for market, med, line, vols in lines for n, i, d, p in vols]
        load(db, title, recs, work_key=key)
    db.commit()
    db.close()
    return path


def rl(key, line, medium="manga", market="EN"):
    return _id("rl_", _id("w_", key), medium, market, line)


# ---- 1. volume numbers ----------------------------------------------------------------------------
print("volume numbers")
for given, want in (("1", "1"), ("07", "7"), ("4.5", "4.5"), ("12.0", "12"), ("0", "0"), ("4-6", None),
                    ("EX", None), ("7Fi", None), ("", None), (" 3 ", "3"), ("-1", None), ("1.25", None)):
    eq("number(%r)" % given, R.number(given), want)

# ---- 2. which published rows count ----------------------------------------------------------------
print("rows")
keep = both("Ember Press", "Ember Vale", "1", "Paperback", 1, "2026-01-20")
rows, skipped = rows_of([keep])
eq("a print row the list read from the publisher's own page is kept", [(r["publisher"], r["title"], r["number"], r["isbn"],
   r["date"], r["url"]) for r in rows], [("Ember Press", "Ember Vale", "1", isbn(1), "2026-01-20", page(1))])
eq("... and nothing is skipped", dict(skipped), {})
for label, pair, reason in (
        ("a digital row", both("Ember Press", "Ember Vale", "1", "Digital", 2, "2026-01-20"), "not_print"),
        ("an audiobook row", both("Ember Press", "Ember Vale", "1", "Audiobook", 3, "2026-01-20"), "not_print"),
        ("a row read from a store", both("Ember Press", "Ember Vale", "1", "Paperback", 4, "2026-01-20",
                                         link="https://store.example/b/4", source="Some Store"), "not_own_site"),
        ("a row of a publisher whose site is not on the list", both("Hollow Media", "Ember Vale", "1", "Paperback", 5,
                                                                   "2026-01-20", link="https://hollow.example/5"), "not_own_site"),
        ("a row on the publisher's host that a store row supplied", both("Ember Press", "Ember Vale", "1", "Paperback", 6,
                                                                        "2026-01-20", source="Some Store"), "not_own_site"),
        ("the placeholder date", both("Ember Press", "Ember Vale", "1", "Paperback", 7, "0001-01-01"), "no_date"),
        ("an omnibus numbered as a range", both("Ember Press", "Ember Vale", "1-3", "Paperback", 8, "2026-01-20"), "no_number")):
    rows, skipped = rows_of([pair])
    eq(label + " is left out", (rows, dict(skipped)), ([], {reason: 1}))
b, i = both("Ember Press", "Ember Vale", "1", "Paperback", 9, "2026-01-20")
rows, skipped = R.read_rows(b, i.replace("2026-01-20", "2026-02-03"), SITES)
eq("a published row whose date the publisher's own raw row does not carry is left out", (rows, dict(skipped)),
   ([], {"not_confirmed": 1}))
rows, skipped = R.read_rows(book("embervale", page(10), "Ember Press", "Ember Vale", "1", "Paperback", "9781975000109", "2026-01-20"),
                            raw("embervale", page(10), "Ember Press", "Ember Press", "Ember Vale Vol. 1", "1", "Paperback",
                                "9781975000109", "2026-01-20"), SITES)
eq("an ISBN with a wrong check digit is left out", (rows, dict(skipped)), ([], {"bad_isbn": 1}))
rows, skipped = R.read_rows(book("embervale", page(14), "Ember Press", "Ember Vale", "1", "Paperback", "9784088820118", "2026-01-20"),
                            raw("embervale", page(14), "Ember Press", "Ember Press", "Ember Vale Vol. 1", "1", "Paperback",
                                "9784088820118", "2026-01-20"), SITES)
eq("an ISBN of another country's range is left out", (rows, dict(skipped)), ([], {"foreign_isbn": 1}))
b, i = both("Ember Press", "Ember Vale", "1", "Paperback", 15, "2026-02-30")
rows, skipped = R.read_rows(b, i, SITES)
eq("a day that does not exist is no date", (rows, dict(skipped)), ([], {"no_date": 1}))
b, i = both("Ember Press", "Ember Vale", "1", "Paperback", 11, "2026-01-20")
rows, skipped = R.read_rows(b.replace(isbn(11), isbn(11)[:3] + "-" + isbn(11)[3:]), i, SITES)
eq("a hyphenated ISBN is the same book", [r["isbn"] for r in rows], [isbn(11)])
b, i = both("Vale Books", "Ember Vale", "2", "Hardcover", 12, "2026-03-03", link="https://www.valebooks.example/t/12")
rows, skipped = R.read_rows(b, i, SITES)
eq("www. is the same host", [r["isbn"] for r in rows], [isbn(12)])
b, i = both("Hollow Media", "Ember Vale", "3", "Paperback", 13, "2026-03-03", link=page(13), source="Ember Press")
rows, skipped = R.read_rows(b, i, SITES)
eq("another publisher's book read from an allowed site is kept under its own publisher",
   [(r["publisher"], r["isbn"]) for r in rows], [("Hollow Media", isbn(13))])
rows, skipped = R.read_rows("only,three,cells\n" + keep[0], "short\n" + keep[1], SITES)
eq("a malformed line is skipped, the rest read", ([r["isbn"] for r in rows], dict(skipped)), ([isbn(1)], {"malformed": 1}))

# ---- 3. lines ---------------------------------------------------------------------------------------
print("lines")
rows, _ = rows_of([both("Ember Press", "Ember Vale", "2", "Paperback", 22, "2026-02-17"),
                   both("Ember Press", "Ember Vale", "1", "Paperback", 21, "2026-01-20"),
                   both("Ember Press", "Ember Vale", "10", "Paperback", 30, "2027-02-17"),
                   both("Ember Press", "Ember Vale", "1", "Hardcover", 41, "2026-06-09"),
                   both("Ember Press", "Ember Vale: Year 2", "1", "Paperback", 51, "2026-08-18"),
                   both("Vale Books", "Ember Vale", "1", "Paperback", 61, "2026-09-01")])
ls = R.lines(rows, "lnrelease")
eq("one line per publisher and title, in order", [(l["key"], l["name"], l["publisher"]) for l in ls],
   [("lnrelease:ember press|ember vale", "Ember Vale", "Ember Press"),
    ("lnrelease:ember press|ember vale: year 2", "Ember Vale: Year 2", "Ember Press"),
    ("lnrelease:vale books|ember vale", "Ember Vale", "Vale Books")])
eq("volumes in number order, a number with two editions marked: the list does not say which one the line's is",
   [(v["number"], v["isbn"], v["unsure"]) for v in ls[0]["vols"]],
   [("1", isbn(21), "two_editions"), ("1", isbn(41), "two_editions"), ("2", isbn(22), None), ("10", isbn(30), None)])
rows, _ = rows_of([both("Ember Press", "Ember Vale", "1", "Paperback", 21, "2026-01-20"),
                   both("Ember Press", "Ember Vale", "1", "Paperback", 21, "2026-01-20")])
eq("the same book listed twice is one volume", [(v["number"], v["unsure"]) for v in R.lines(rows, "lnrelease")[0]["vols"]],
   [("1", None)])

rows, _ = rows_of([both("Ember Press", "Ember Vale", "3", "Paperback", 23, "2026-03-17"),
                   both("Ember Press", "Ember Vale", "4", "Paperback", 23, "2026-03-17"),
                   both("Ember Press", "Ember Vale", "5", "Paperback", 25, "2026-05-19"),
                   both("Ember Press", "Ember Vale (Novel)", "5", "Paperback", 25, "2026-05-19"),
                   both("Ember Press", "Ember Vale", "6", "Paperback", 26, "2026-06-16")])
ls = R.lines(rows, "lnrelease")
eq("a book under two numbers, or in two of the list's lines, is marked: the list is unsure where it belongs",
   [(v["number"], v["unsure"]) for v in ls[0]["vols"]] + [(v["number"], v["unsure"]) for v in ls[1]["vols"]],
   [("3", "two_numbers"), ("4", "two_numbers"), ("5", "two_lines"), ("6", None), ("5", "two_lines")])

# ---- 4. which existing line a list line belongs to --------------------------------------------------
print("attach")


def E_of(lines_):
    """{rl: {number: isbn}} -> (E, e_isbn) as tier0/krcn_identity.existing_lines returns them."""
    E, e_isbn = {}, {}
    for rid, vols in lines_.items():
        E[rid] = {"work": "w_" + rid, "medium": "light_novel", "vols": {n: ("v_%s_%s" % (rid, n), i) for n, i in vols.items()}}
        for n, i in vols.items():
            if i:
                e_isbn[i] = (rid, "v_%s_%s" % (rid, n))
    return E, e_isbn


def line_of(vols, name="Ember Vale", pub="Ember Press"):
    """[(number, n)] -> one list line."""
    rows, _ = rows_of([both(pub, name, num, "Paperback", n, "2026-01-20") for num, n in vols])
    return R.lines(rows, "lnrelease")[0]


E, e_isbn = E_of({"rl_a": {"1": isbn(101), "2": isbn(102), "3": isbn(103)}, "rl_b": {"1": isbn(201)}})
ln = line_of([("1", 101), ("2", 102), ("3", 103), ("4", 104)])
R.attach([ln], E, e_isbn)
eq("a line sharing most ISBNs with an existing line attaches to it", (ln["role"], ln["target"], ln["shared"]),
   ("attached", "rl_a", 3))
ln = line_of([("1", 301), ("2", 302)])
R.attach([ln], E, e_isbn)
eq("a line sharing no ISBN attaches to nothing", (ln["role"], ln["target"]), (None, None))
E2, e2 = E_of({"rl_a": {str(n): isbn(100 + n) for n in range(1, 9)}})
ln = line_of([("1", 101)] + [(str(n), 400 + n) for n in range(2, 9)])
R.attach([ln], E2, e2)
eq("one shared ISBN of eight on either side is not a majority", (ln["role"], ln["target"]), (None, None))
ln = line_of([("1", 101), ("2", 103), ("3", 102), ("4", 104)])
R.attach([ln], E, e_isbn)
eq("shared ISBNs under other numbers: the line attaches but may add nothing", (ln["role"], ln["target"]),
   ("numbering", "rl_a"))
big, wee = line_of([("1", 101), ("2", 102), ("3", 103)]), line_of([("1", 101)], name="Ember Vale (Special)")
R.attach([wee, big], E, e_isbn)
eq("two list lines on one existing line: the one sharing more attaches, the other is its sibling",
   (big["role"], wee["role"], wee["target"]), ("attached", "sibling", "rl_a"))

# ---- 5. what happens to each volume -----------------------------------------------------------------
print("plan")
E, e_isbn = E_of({"rl_a": {"1": isbn(101), "2": isbn(102), "3": None, "5": isbn(999)}, "rl_b": {"7": isbn(207)}})
rows, _ = rows_of([both("Ember Press", "Ember Vale", n, f, k, "2026-01-20") for n, f, k in (
    ("1", "Paperback", 101), ("2", "Paperback", 102), ("3", "Paperback", 103), ("4", "Paperback", 104),
    ("5", "Paperback", 105), ("6", "Paperback", 106), ("6", "Hardcover", 606), ("7", "Paperback", 207))])
ln = R.lines(rows, "lnrelease")[0]
R.attach([ln], E, e_isbn)
eq("each volume's fate", [(v["number"], v["isbn"] == isbn(606) and "hc" or "pb", fate, vid) for v, fate, vid in R.plan(ln, E, e_isbn)],
   [("1", "pb", "attached", "v_rl_a_1"), ("2", "pb", "attached", "v_rl_a_2"), ("3", "pb", "filled", "v_rl_a_3"),
    ("4", "pb", "created", None), ("5", "pb", "number_clash", "v_rl_a_5"), ("6", "pb", "two_editions", None),
    ("6", "hc", "two_editions", None), ("7", "pb", "elsewhere", "v_rl_b_7")])
ln["role"] = "sibling"
eq("a sibling or a line numbered otherwise only meets the volumes it shares",
   sorted({fate for _, fate, _ in R.plan(ln, E, e_isbn)}), ["attached", "elsewhere", "not_added"])

ln["role"] = "attached"
fate3 = lambda claimed: [f for v, f, _ in R.plan(ln, E, e_isbn, claimed) if v["number"] == "3"]
eq("a volume without an ISBN in its row is filled only when no source says another ISBN for it",
   (fate3(None), fate3({"v_rl_a_3": {isbn(103)}}), fate3({"v_rl_a_3": {isbn(333)}}), fate3({"v_rl_a_3": {isbn(103), isbn(333)}})),
   (["filled"], ["filled"], ["number_clash"], ["number_clash"]))

# ---- 6. the stage: what it writes -----------------------------------------------------------------
print("stage")
import json
import resolve as RES

LISTS = {"lnrelease": {"sites": SITES}}
EMBER = rl("ember", "Ember Vale", "light_novel")
vid = lambda number, line=EMBER: _id("v_", line, number)


def stage_catalogue(name):
    path = catalogue(name, [("ember", "Ember Vale", [("EN", "light_novel", "Ember Vale", [
        ("1", isbn(101), "2026-01-20", "day"), ("2", isbn(102), "2026-02", "month"), ("3", None, None, None),
        ("5", isbn(999), "2026-05-19", "day"), ("8", isbn(108), "2026-08-04", "day"), ("9", isbn(109), None, None)])])])
    db = sqlite3.connect(path)
    # volume 10: a library's volume (a bare year, no article behind it)
    db.execute("""INSERT INTO volume (id,release_line_id,number,isbn13,release_date,release_date_precision,
                  release_date_type,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)""",
               (vid("10"), EMBER, "10", isbn(110), "2025", "year", "published", "t", "t"))
    for field, value in (("isbn13", isbn(110)), ("release_date", "2025")):
        db.execute("""INSERT INTO claim(entity,entity_id,field,value,source,source_url,licence,retrieved_at)
                      VALUES('volume',?,?,?,'loc','https://lccn.loc.gov/2025000001',?,'t')""",
                   (vid("10"), field, value, LICENCE["loc"]))
    db.commit()
    db.close()
    return path


def texts_of(vols):
    pairs = [both("Ember Press", "Ember Vale", n, "Paperback", k, d) for n, k, d in vols]
    return {"lnrelease": {"books": "".join(b for b, _ in pairs), "info": "".join(i for _, i in pairs),
                          "sha256": {"books.csv": "b" * 64, "info.csv": "1" * 64}, "fetched": "2026-12-29T00:00:00+00:00"}}


VOLS = (("1", 101, "2026-01-20"), ("2", 102, "2026-02-17"), ("3", 103, "2026-03-17"), ("4", 104, "2026-04-21"),
        ("4.5", 145, "2026-04-28"), ("5", 105, "2026-06-16"), ("6", 106, "2027-06-15"), ("8", 108, "2026-09-01"),
        ("9", 109, "2026-09-29"), ("10", 110, "2026-01-13"), ("11", 111, "2027-01-01"))


def dump(path, mine=None):
    """The catalogue's volumes and claims, without the clock."""
    db = sqlite3.connect(path)
    vols = db.execute("""SELECT id, release_line_id, number, isbn13, release_date, release_date_precision,
                                release_date_type FROM volume ORDER BY id""").fetchall()
    q = "SELECT entity, entity_id, field, value, source, source_url, licence, via FROM claim %s ORDER BY 1,2,3,5,8"
    claims = db.execute(q % ("" if mine is None else "WHERE source %s 'lnrelease'" % ("=" if mine else "<>"))).fetchall()
    db.close()
    return vols, claims


path = stage_catalogue("stage")
before = dump(path)
stats = R.run(path, lists=LISTS, texts=texts_of(VOLS))
vols, claims = dump(path, mine=True)
row = {v[0]: v[3:] for v in vols}
eq("a volume the line lacks is created under the line's id and the list's number, with the publisher's day",
   [(n, row.get(vid(n))) for n in ("4", "4.5", "6")],
   [("4", (isbn(104), "2026-04-21", "day", "on_sale")), ("4.5", (isbn(145), "2026-04-28", "day", "on_sale")),
    ("6", (isbn(106), "2027-06-15", "day", "on_sale"))])
eq("a January 1st in the list is a year, as everywhere in the catalogue", row.get(vid("11")),
   (isbn(111), "2027", "year", "on_sale"))
eq("a volume the line has without an ISBN gains the list's, and the day when it had none", row[vid("3")],
   (isbn(103), "2026-03-17", "day", "on_sale"))
eq("a volume with its ISBN and no date gains the day", row[vid("9")], (isbn(109), "2026-09-29", "day", "on_sale"))
eq("every other existing row is left as it was", [row[vid(n)] for n in ("1", "2", "5", "8", "10")],
   [(isbn(101), "2026-01-20", "day", "unknown"), (isbn(102), "2026-02", "month", "unknown"),
    (isbn(999), "2026-05-19", "day", "unknown"), (isbn(108), "2026-08-04", "day", "unknown"),
    (isbn(110), "2025", "year", "published")])
by = {}
for e, eid, f, v, s, url, lic, via in claims:
    by.setdefault(eid, {})[f] = v
eq("claims: the ISBN on every volume the list's book is; the day unless an article or a correction says another",
   {n: by.get(vid(n)) for n in ("1", "2", "3", "5", "8", "9", "10")},
   {"1": {"isbn13": isbn(101), "release_date": "2026-01-20"}, "2": {"isbn13": isbn(102), "release_date": "2026-02-17"},
    "3": {"isbn13": isbn(103), "release_date": "2026-03-17"}, "5": None, "8": {"isbn13": isbn(108)},
    "9": {"isbn13": isbn(109), "release_date": "2026-09-29"}, "10": {"isbn13": isbn(110), "release_date": "2026-01-13"}})
eq("claims of a created volume: ISBN, day and the number the list gave", by.get(vid("4.5")),
   {"isbn13": isbn(145), "release_date": "2026-04-28", "volume_number": "4.5"})
eq("a list's year is claimed as a year", by.get(vid("11"), {}).get("release_date"), "2027")
eq("every claim is the list's: MIT, the publisher's page as its url, no article behind it",
   sorted({(e, s, lic, via, url == page(145)) for e, eid, f, v, s, url, lic, via in claims if eid == vid("4.5")}),
   [("volume", "lnrelease", "mit", "", True)])
eq("nobody else's claim is touched", dump(path, mine=False)[1], before[1])
db = sqlite3.connect(path)
eq("the line is on record with what it is",
   db.execute("SELECT key, source, name, publisher, n_volumes, role, rl_id, shared FROM list_line").fetchall(),
   [("lnrelease:ember press|ember vale", "lnrelease", "Ember Vale", "Ember Press", 11, "attached", EMBER, 5)])
eq("every book is on record with its fate, its volume and what became of its day",
   db.execute("SELECT number, isbn13, fate, volume_id, date_note FROM list_member ORDER BY CAST(number AS REAL)").fetchall(),
   [("1", isbn(101), "attached", vid("1"), "claimed"), ("2", isbn(102), "attached", vid("2"), "claimed"),
    ("3", isbn(103), "filled", vid("3"), "filled"), ("4", isbn(104), "created", vid("4"), "created"),
    ("4.5", isbn(145), "created", vid("4.5"), "created"), ("5", isbn(105), "number_clash", vid("5"), None),
    ("6", isbn(106), "created", vid("6"), "created"), ("8", isbn(108), "attached", vid("8"), "differs:2026-08-04"),
    ("9", isbn(109), "attached", vid("9"), "filled"), ("10", isbn(110), "attached", vid("10"), "claimed"),
    ("11", isbn(111), "created", vid("11"), "created")])
eq("the files read are on record", json.loads(db.execute(
    "SELECT value FROM meta WHERE key='release_list:lnrelease'").fetchone()[0]),
   {"books.csv": "b" * 64, "info.csv": "1" * 64, "fetched": "2026-12-29T00:00:00+00:00", "rows": 11})
db.close()
eq("the run reports what it did", (stats["lnrelease"]["fates"], stats["lnrelease"]["dates"], stats["lnrelease"]["roles"]),
   ({"attached": 5, "filled": 1, "created": 4, "number_clash": 1}, {"claimed": 3, "filled": 2, "created": 4, "differs": 1},
    {"attached": 1}))
first = dump(path)
R.run(path, lists=LISTS, texts=texts_of(VOLS))
eq("a second run changes nothing", dump(path), first)
R.run(path, lists=LISTS, texts=texts_of([v for v in VOLS if v[0] not in ("6", "9")]))
row = {v[0]: v[3:] for v in dump(path)[0]}
eq("a book the list no longer has: its created volume is gone, its filled day is given back",
   (vid("6") in row, row[vid("9")]), (False, (isbn(109), None, None, "unknown")))
db = sqlite3.connect(path)
R.unload(db.cursor())
db.commit()
db.close()
eq("unloading puts the catalogue back as it was", dump(path), before)

# a correction's date, and a hand-made override, stand in the list's way like an article's
path = stage_catalogue("blocked")
db = sqlite3.connect(path)
db.execute("DELETE FROM claim WHERE entity_id=? AND field='release_date'", (vid("8"),))
db.execute("""INSERT INTO claim(entity,entity_id,field,value,source,licence,retrieved_at)
              VALUES('volume',?,'release_date','2026-08-04','correction','facts_only','t')""", (vid("8"),))
db.execute("DELETE FROM claim WHERE entity_id=? AND field='release_date'", (vid("1"),))
db.execute("UPDATE volume SET release_date=NULL, release_date_precision=NULL WHERE id=?", (vid("1"),))
db.execute("INSERT INTO override(entity,entity_id,field,value,reason,created_at) VALUES('volume',?,'release_date','2026-01-06','hand','t')",
           (vid("1"),))
db.commit()
db.close()
R.run(path, lists=LISTS, texts=texts_of(VOLS))
db = sqlite3.connect(path)
eq("a correction's other day and an override's stand: no claim, the difference on record",
   db.execute("SELECT number, date_note FROM list_member WHERE number IN ('1','8') ORDER BY number").fetchall(),
   [("1", "differs:2026-01-06"), ("8", "differs:2026-08-04")])
eq("... and the row an override dates is not filled", db.execute(
    "SELECT release_date FROM volume WHERE id=?", (vid("1"),)).fetchone()[0], None)
db.close()

# a row without an ISBN, for which an article's page gives another ISBN, is not filled
path = stage_catalogue("claimed")
db = sqlite3.connect(path)
db.execute("""INSERT INTO claim(entity,entity_id,field,value,source,licence,retrieved_at,via)
              VALUES('volume',?,'isbn13',?,'publisher','facts_only','t','en')""", (vid("3"), isbn(333)))
db.commit()
db.close()
R.run(path, lists=LISTS, texts=texts_of(VOLS))
db = sqlite3.connect(path)
eq("a row without an ISBN that a source gives another ISBN is left alone: the clash is on record",
   (db.execute("SELECT isbn13 FROM volume WHERE id=?", (vid("3"),)).fetchone()[0],
    db.execute("SELECT fate, date_note FROM list_member WHERE number='3'").fetchall(),
    db.execute("SELECT COUNT(*) FROM claim WHERE source='lnrelease' AND entity_id=?", (vid("3"),)).fetchone()[0]),
   (None, [("number_clash", None)], 0))
db.close()

# lines that are not attached write nothing but their record
path = stage_catalogue("unattached")
pairs = [both("Vale Books", "Hollow Road", n, "Paperback", k, "2026-03-03") for n, k in (("1", 301), ("2", 302))] + \
        [both("Ember Press", "Ember Vale (Special)", "1", "Paperback", 101, "2026-01-20")] + \
        [both("Ember Press", "Ember Vale", n, "Paperback", k, d) for n, k, d in VOLS[:4]]
t = {"lnrelease": {"books": "".join(b for b, _ in pairs), "info": "".join(i for _, i in pairs),
                   "sha256": {"books.csv": "b" * 64, "info.csv": "1" * 64}, "fetched": "2026-12-29T00:00:00+00:00"}}
R.run(path, lists=LISTS, texts=t)
db = sqlite3.connect(path)
eq("a line the catalogue has no line for, and a sibling, are on record and create nothing",
   (db.execute("SELECT name, role, rl_id FROM list_line ORDER BY key").fetchall(),
    db.execute("SELECT l.name, m.number, m.fate FROM list_member m JOIN list_line l ON l.key=m.line_key ORDER BY 1, 2").fetchall(),
    db.execute("SELECT COUNT(*) FROM volume").fetchone()[0]),
   ([("Ember Vale", "attached", EMBER), ("Ember Vale (Special)", "sibling", EMBER), ("Hollow Road", None, None)],
    [("Ember Vale", "1", "attached"), ("Ember Vale", "2", "attached"), ("Ember Vale", "3", "filled"),
     ("Ember Vale", "4", "created"), ("Ember Vale (Special)", "1", "attached"),
     ("Hollow Road", "1", "not_added"), ("Hollow Road", "2", "not_added")], 8))
db.close()

# ---- 7. the resolver: where the list ranks ----------------------------------------------------------
print("resolver")
path = stage_catalogue("resolved")
R.run(path, lists=LISTS, texts=texts_of(VOLS))
db = sqlite3.connect(path)
for number, day in (("9", "2026-10-06"), ("4", "2026-05-05")):      # Open Library comes later (stage 4) and says otherwise
    db.execute("""INSERT INTO claim(entity,entity_id,field,value,source,licence,retrieved_at)
                  VALUES('volume',?,'release_date',?,'openlibrary','noncommercial','t')""", (vid(number), day))
db.commit()
import contextlib, io
with contextlib.redirect_stdout(io.StringIO()):
    RES.resolve(db)
got = {n: db.execute("SELECT release_date, release_date_precision FROM volume WHERE id=?", (vid(n),)).fetchone()
       for n in ("1", "2", "4", "8", "9", "10")}
eq("resolved: the same day stays, a month is refined by the list's day, an article's other day stands",
   (got["1"], got["2"], got["8"]), (("2026-01-20", "day"), ("2026-02-17", "day"), ("2026-08-04", "day")))
eq("resolved: the publisher's day outranks Open Library's, on a new volume and on one it dated first",
   (got["4"], got["9"]), (("2026-04-21", "day"), ("2026-09-29", "day")))
eq("resolved: the list's day replaces a library's bare year, even another year's", got["10"], ("2026-01-13", "day"))
eq("resolved: two sources on one day agree", db.execute(
    "SELECT basis FROM resolution WHERE entity_id=? AND field='release_date'", (vid("1"),)).fetchone()[0], "agreed")
eq("the list ranks below every article and library, above the sources nobody ranked",
   (RES.RANK["wikipedia"] < RES.RANK["lnrelease"], RES.RANK["lnrelease"] < RES.RANK.get("openlibrary", 99)), (True, True))
db.close()

# ---- 8. reading the files ------------------------------------------------------------------------------
print("fetch")
CFG = {"repo": "example/list.example", "branch": "main", "sites": SITES}


class Web:
    def __init__(self, files=None, fail=False):
        self.files, self.fail, self.asked = files or {}, fail, []

    def __call__(self, url, ua):
        self.asked.append((url, ua))
        if self.fail:
            raise OSError("no route")
        return self.files[url.rsplit("/", 1)[1]].encode("utf8")


cache = tempfile.mkdtemp(prefix="opentome-listcache-")
web = Web({"books.csv": "b,1\n", "info.csv": "i,1\n"})
got = R.fetch("lnrelease", CFG, cache=cache, get=web, now="2026-12-29T10:00:00+00:00")
eq("the first read asks for the two files once, by their raw address, and says who is asking",
   ([u for u, _ in web.asked], all("OpenTome" in ua for _, ua in web.asked)),
   (["https://raw.githubusercontent.com/example/list.example/main/books.csv",
     "https://raw.githubusercontent.com/example/list.example/main/info.csv"], True))
import hashlib
eq("... and returns them with their fingerprints and the time",
   (got["books"], got["info"], got["sha256"], got["fetched"], got["stale"]),
   ("b,1\n", "i,1\n", {"books.csv": hashlib.sha256(b"b,1\n").hexdigest(), "info.csv": hashlib.sha256(b"i,1\n").hexdigest()},
    "2026-12-29T10:00:00+00:00", False))
web2 = Web({"books.csv": "b,2\n", "info.csv": "i,2\n"})
got = R.fetch("lnrelease", CFG, cache=cache, get=web2, now="2027-01-03T09:00:00+00:00")
eq("within the refresh days the kept copy is read: no request", (web2.asked, got["books"], got["fetched"]),
   ([], "b,1\n", "2026-12-29T10:00:00+00:00"))
got = R.fetch("lnrelease", CFG, cache=cache, get=web2, now="2027-01-05T10:00:00+00:00")
eq("after them the files are read again", (len(web2.asked), got["books"], got["fetched"]),
   (2, "b,2\n", "2027-01-05T10:00:00+00:00"))
down = Web(fail=True)
got = R.fetch("lnrelease", CFG, cache=cache, get=down, now="2027-02-01T10:00:00+00:00")
eq("a site that cannot be reached: the kept copy is read and the run says so", (got["books"], got["stale"]), ("b,2\n", True))
asked = len(down.asked)
got = R.fetch("lnrelease", CFG, cache=cache, get=down, now="2027-02-01T10:00:00+00:00", offline=True)
eq("offline: the kept copy, and no request", (got["books"], len(down.asked) - asked), ("b,2\n", 0))
for label, kw in (("offline with nothing kept", {"offline": True}), ("unreachable with nothing kept", {})):
    try:
        R.fetch("lnrelease", CFG, cache=tempfile.mkdtemp(prefix="opentome-listcache-"), get=down, now="2027-02-01T10:00:00+00:00", **kw)
        eq(label + " is an error", "no error", "error")
    except RuntimeError as e:
        eq(label + " is an error", "lnrelease" in str(e), True)
half = Web({"books.csv": "b,3\n"})
try:
    R.fetch("lnrelease", CFG, cache=cache, get=half, now="2027-03-01T10:00:00+00:00")
except Exception:
    pass
got = R.fetch("lnrelease", CFG, cache=cache, get=Web(fail=True), now="2027-03-01T10:00:00+00:00")
eq("a read that got one file only keeps the earlier pair", (got["books"], got["info"]), ("b,2\n", "i,2\n"))

ST = {"fetched": "2026-12-29T10:00:00+00:00", "rows": 1, "skipped": {}, "roles": {}, "fates": {}, "dates": {}}
said = []
for stale in (True, False):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        R.report({"lnrelease": dict(ST, stale=stale)})
    said.append("::warning::" in buf.getvalue())
eq("a build that read the kept copy says so as a warning; a fresh read does not", said, [True, False])

# ---- 9. the contract gate (export/test_artifact.py run_release_lists) ------------------------------------
print("gate")
sys.path.insert(0, os.path.join(ROOT, "export"))
import test_artifact as TA

CREDIT = "Bibliographic data: ...; LNRelease (MIT licence; publishers' own pages only); ..."


def gate(change=None, attribution=CREDIT):
    """The rules a catalogue the stage wrote fails, after `change` (SQL run on the catalogue)."""
    path = stage_catalogue("gate")
    R.run(path, lists=LISTS_REAL, texts=texts_real(VOLS))
    db = sqlite3.connect(path)
    if change:
        db.executescript(change)
    db.commit()
    db.close()
    art = os.path.join(tempfile.mkdtemp(prefix="opentome-listgate-"), "art.sqlite")
    A = sqlite3.connect(art)
    A.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT)")
    A.execute("INSERT INTO meta VALUES('attribution', ?)", (attribution,))
    A.commit()
    A.close()
    n = len(TA.FAILS)
    with contextlib.redirect_stdout(io.StringIO()):
        TA.run_release_lists(art, path)
    got = TA.FAILS[n:]
    del TA.FAILS[n:]
    return got


# the gate knows the real sites, so its catalogue is read from one of them
LISTS_REAL = {"lnrelease": {"sites": {"Ember Press": "yenpress.com"}}}


def texts_real(vols):
    pairs = [both("Ember Press", "Ember Vale", n, "Paperback", k, d, link="https://yenpress.com/titles/%d" % k)
             for n, k, d in vols]
    return {"lnrelease": {"books": "".join(b for b, _ in pairs), "info": "".join(i for _, i in pairs),
                          "sha256": {"books.csv": "b" * 64, "info.csv": "1" * 64}, "fetched": "2026-12-29T00:00:00+00:00"}}


eq("the stage reads exactly the sites the gate allows",
   {k: sorted(v["sites"].values()) for k, v in R.LISTS.items()}, {k: sorted(v) for k, v in TA.LIST_HOSTS.items()})
eq("a publisher whose own site or data service turns robots away is not in the table (J-Novel Club: the list reads "
   "its data service, which does)", [h for h in R.LISTS["lnrelease"]["sites"].values() if "j-novel" in h], [])
ONE = "(SELECT entity_id FROM claim WHERE source='lnrelease' AND field='volume_number' LIMIT 1)"
eq("gate: what the stage writes passes", gate(), [])
eq("gate: a claim cited to a store's page fails",
   gate("UPDATE claim SET source_url='https://www.amazon.com/dp/1975300000' WHERE source='lnrelease' AND entity_id=" + ONE),
   ["release list claims not cited to a publisher's own site the list may read"])
eq("gate: a claim cited to a publisher outside the table fails (the stage's own table is not the gate's)",
   gate("UPDATE claim SET source_url='https://www.viz.com/read/manga/x/product/1' WHERE source='lnrelease' AND entity_id=" + ONE),
   ["release list claims not cited to a publisher's own site the list may read"])
eq("gate: a look-alike host fails", gate(
    "UPDATE claim SET source_url='https://yenpress.com.example.net/titles/1' WHERE source='lnrelease' AND entity_id=" + ONE),
   ["release list claims not cited to a publisher's own site the list may read"])
eq("gate: a claim under another licence fails",
   gate("UPDATE claim SET licence='facts_only' WHERE source='lnrelease' AND entity_id=" + ONE),
   ["release list claims not licensed as schema/load.py says"])
eq("gate: a field outside the allowlist fails (no cover, no description can come from a list)",
   gate("""INSERT INTO claim(entity,entity_id,field,value,source,source_url,licence,retrieved_at)
           SELECT 'volume', entity_id, 'description', 'A story of...', 'lnrelease', source_url, 'mit', 't'
           FROM claim WHERE source='lnrelease' AND field='volume_number' LIMIT 1"""),
   ["release list claims outside the field allowlist"])
eq("gate: a claim on anything but a volume fails",
   gate("""INSERT INTO claim(entity,entity_id,field,value,source,source_url,licence,retrieved_at)
           VALUES('work', 'w_x', 'isbn13', '9781975300001', 'lnrelease', 'https://yenpress.com/titles/1', 'mit', 't')"""),
   ["release list claims on an entity that is not a volume of an English line"])
eq("gate: a claim on a volume of another market's line fails",
   gate("UPDATE release_line SET market='FR', language='fr'"),
   ["release list claims on an entity that is not a volume of an English line"])
eq("gate: a value that is a link fails",
   gate("UPDATE claim SET value='https://yenpress.com/titles/1' WHERE source='lnrelease' AND field='volume_number' AND entity_id=" + ONE),
   ["release list claims whose value is a link"])
eq("gate: a line only a list stands behind fails (a list makes volumes, never a line)",
   gate("DELETE FROM claim WHERE source<>'lnrelease'"),
   ["release lines no source but a release list stands behind"])
eq("gate: the artifact must credit the list it carries", gate(attribution="Bibliographic data: ..."),
   ["meta.attribution does not name a release list the catalogue carries"])
path = stage_catalogue("gate-none")
art = os.path.join(tempfile.mkdtemp(prefix="opentome-listgate-"), "art.sqlite")
A = sqlite3.connect(art)
A.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT)")
A.commit()
A.close()
n = len(TA.FAILS)
with contextlib.redirect_stdout(io.StringIO()):
    TA.run_release_lists(art, path)
eq("gate: a catalogue no list wrote to passes (no credit is asked for)", TA.FAILS[n:], [])
del TA.FAILS[n:]

print()
if FAILS:
    print("%d FAILED: %s" % (len(FAILS), FAILS))
    sys.exit(1)
print("all release list tests passed")
