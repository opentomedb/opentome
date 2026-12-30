"""Unit tests for tier0/release_lists.py (stage 3g: English print volumes from the release lists).
Run: python3 tier0/test_release_lists.py

No network, no build/: the list files are small texts written here, every catalogue is built from
schema/schema.sql with schema/load.py (ids hash exactly as in a real build).
"""
import datetime, os, sqlite3, sys, tempfile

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
                    ("EX", None), ("7Fi", None), ("", None), (" 3 ", "3"), ("-1", None), ("1.25", None), ("1.1", None), ("99.9", None)):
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
for label, link in (("an http link", "http://emberpress.example/titles/16"), ("a link with a port", "https://emberpress.example:443/titles/16"),
                    ("a link without a path", "https://emberpress.example?t=16")):
    rows, skipped = rows_of([both("Ember Press", "Ember Vale", "1", "Paperback", 16, "2026-01-20", link=link)])
    eq(label + " is left out here, as the contract gate would refuse it", (rows, dict(skipped)), ([], {"not_own_site": 1}))
far = (datetime.date.today() + datetime.timedelta(days=731)).isoformat()
rows, skipped = rows_of([both("Ember Press", "Ember Vale", "1", "Paperback", 17, far)])
eq("a day more than two years ahead is a placeholder: left out", (rows, dict(skipped)), ([], {"too_far": 1}))
rows, skipped = R.read_rows(book("embervale", page(18), "Ember Press", "Ember Vale", "1", "Paperback", "1975312345", "2026-01-20"),
                            raw("embervale", page(18), "Ember Press", "Ember Press", "Ember Vale Vol. 1", "1", "Paperback",
                                "1975312345", "2026-01-20"), SITES)
eq("a ten-digit ISBN with a wrong check digit is left out, not repaired", (rows, dict(skipped)), ([], {"bad_isbn": 1}))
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
eq("volumes in number order; of two editions of a number the one published first is the volume",
   [(v["number"], v["isbn"], v["unsure"]) for v in ls[0]["vols"]],
   [("1", isbn(21), None), ("1", isbn(41), "two_editions"), ("2", isbn(22), None), ("10", isbn(30), None)])
def editions(*books_):
    rows, _ = rows_of([both("Ember Press", "Ember Vale", "1", f, n, d) for f, n, d in books_])
    return {v["isbn"]: v["unsure"] for v in R.lines(rows, "lnrelease")[0]["vols"]}


eq("a hardcover published first stays the volume when the paperback is listed (its id, ISBN and day do not move)",
   (editions(("Hardcover", 41, "2025-06-10")), editions(("Hardcover", 41, "2025-06-10"), ("Paperback", 21, "2026-01-20"))),
   ({isbn(41): None}, {isbn(41): None, isbn(21): "two_editions"}))
eq("both on one day: the paperback", editions(("Hardback", 41, "2026-01-20"), ("Paperback", 21, "2026-01-20")),
   {isbn(41): "two_editions", isbn(21): None})
eq("two paperbacks on one day: the list does not say which one the line's is",
   editions(("Paperback", 41, "2026-01-20"), ("Paperback", 21, "2026-01-20")), {isbn(41): "two_editions", isbn(21): "two_editions"})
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

# one ISBN copied down onto two rows: existing_lines keeps one of them, whichever id sorts last
for kept_row in ("7", "8"):
    for number_ in ("7", "8"):
        E3, e3 = E_of({"rl_a": {"7": isbn(107), "8": isbn(107)}})
        e3[isbn(107)] = ("rl_a", "v_rl_a_" + kept_row)
        ln = line_of([(number_, 107), ("9", 109)])
        R.attach([ln], E3, e3)
        eq("an ISBN on rows 7 and 8, volume %s in the list: it is that row, and volume 9 is still made (index on row %s)"
           % (number_, kept_row), (ln["role"], [(v["number"], f, i) for v, f, i in R.plan(ln, E3, e3)]),
           ("attached", [(number_, "attached", "v_rl_a_" + number_), ("9", "created", None)]))
E3, e3 = E_of({"rl_a": {"8": isbn(107), "2": isbn(102)}})
ln = line_of([("2", 102), ("7", 107)])
R.attach([ln], E3, e3)
eq("a book the catalogue has under another number is on record as that, never as the same volume",
   (ln["role"], [(v["number"], f, i) for v, f, i in R.plan(ln, E3, e3)]),
   ("numbering", [("2", "attached", "v_rl_a_2"), ("7", "other_number", "v_rl_a_8")]))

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
    ("4", "pb", "created", None), ("5", "pb", "number_clash", "v_rl_a_5"), ("6", "pb", "created", None),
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

# an ISBN only a claim carries, on another volume: the book is that volume's, nothing is made or filled for it
path = stage_catalogue("claimed-other")
db = sqlite3.connect(path)
db.executemany("""INSERT INTO claim(entity,entity_id,field,value,source,licence,retrieved_at,via)
                  VALUES('volume',?,'isbn13',?,'publisher','facts_only','t','en')""",
               [(vid("9"), isbn(104)), (vid("5"), isbn(103))])
db.commit()
db.close()
R.run(path, lists=LISTS, texts=texts_of(VOLS))
db = sqlite3.connect(path)
eq("a book whose ISBN a claim gives to another volume is neither created nor filled",
   (db.execute("SELECT number, fate, volume_id FROM list_member WHERE number IN ('3','4') ORDER BY number").fetchall(),
    db.execute("SELECT COUNT(*) FROM volume WHERE id=?", (vid("4"),)).fetchone()[0],
    db.execute("SELECT isbn13 FROM volume WHERE id=?", (vid("3"),)).fetchone()[0]),
   ([("3", "claimed_elsewhere", vid("5")), ("4", "claimed_elsewhere", vid("9"))], 0, None))
db.close()

# a book under another number writes nothing: its day must not land on the wrong volume
path = stage_catalogue("other-number")
R.run(path, lists=LISTS, texts=texts_of((("1", 101, "2026-01-20"), ("2", 102, "2026-02-17"), ("7", 109, "2026-09-29"))))
db = sqlite3.connect(path)
eq("a book the catalogue numbers otherwise: no day filled, no claim",
   (db.execute("SELECT release_date FROM volume WHERE id=?", (vid("9"),)).fetchone()[0],
    db.execute("SELECT COUNT(*) FROM claim WHERE source='lnrelease' AND entity_id=?", (vid("9"),)).fetchone()[0],
    db.execute("SELECT fate, date_note FROM list_member WHERE number='7'").fetchone()), (None, 0, ("other_number", None)))
db.close()

# a hand correction for a volume the list made is still applied (stage 5b runs after this one)
import contextlib, io
import corrections as CO
path = stage_catalogue("corrected")
R.run(path, lists=LISTS, texts=texts_of(VOLS))
db = sqlite3.connect(path)
with contextlib.redirect_stdout(io.StringIO()):
    CO._apply_line_volumes(db.cursor(), {"line": EMBER, "source_url": "https://emberpress.example/titles/104", "checked": "2026-12-29",
                                         "volumes": [{"number": "4", "release_date": "2026-06-02", "page_count": 200},
                                                     {"number": "1", "release_date": "2026-06-02"}]}, 0)
eq("a hand correction outranks the volume a list made, and is still superseded by one an article has",
   (db.execute("SELECT release_date, page_count, isbn13 FROM volume WHERE id=?", (vid("4"),)).fetchone(),
    db.execute("SELECT field, value FROM override WHERE entity_id=? ORDER BY 1", (vid("4"),)).fetchall(),
    db.execute("SELECT COUNT(*) FROM override WHERE entity_id=?", (vid("1"),)).fetchone()[0]),
   (("2026-06-02", 200, isbn(104)), [("page_count", "200"), ("release_date", "2026-06-02")], 0))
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

# two lists: the second meets what the first made, and each keeps its own record
path = stage_catalogue("two-lists")
before = dump(path)
TWO = {"lnrelease": {"sites": SITES}, "mangarelease": {"sites": SITES}}
both_texts = dict(texts_of(VOLS), mangarelease=texts_of(VOLS + (("12", 112, "2027-03-16"),))["lnrelease"])
R.run(path, lists=TWO, texts=both_texts)
db = sqlite3.connect(path)
eq("two lists with the same book: the first makes the volume, the second meets it, each claims under its own name",
   (db.execute("SELECT source, fate FROM list_member WHERE number='4' ORDER BY 1").fetchall(),
    db.execute("SELECT source, field FROM claim WHERE entity_id=? ORDER BY 1, 2", (vid("4"),)).fetchall(),
    db.execute("SELECT source, fate FROM list_member WHERE number='12'").fetchall(),
    [r[0] for r in db.execute("SELECT key FROM meta WHERE key LIKE 'release_list:%' ORDER BY 1")]),
   ([("lnrelease", "created"), ("mangarelease", "attached")],
    [("lnrelease", "isbn13"), ("lnrelease", "release_date"), ("lnrelease", "volume_number"),
     ("mangarelease", "isbn13"), ("mangarelease", "release_date")],
    [("mangarelease", "created")], ["release_list:lnrelease", "release_list:mangarelease"]))
db.close()
first = dump(path)
R.run(path, lists=TWO, texts=both_texts)
eq("... and a second run changes nothing", dump(path), first)
db = sqlite3.connect(path)
R.unload(db.cursor())
db.commit()
db.close()
eq("... and unloading puts the catalogue back as it was", dump(path), before)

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
eq("the resolver knows every list the stage reads", sorted(RES.LIST_SOURCES), sorted(R.LISTS))
eq("the list ranks below every article and library, above the sources nobody ranked",
   (RES.RANK["wikipedia"] < RES.RANK["lnrelease"], RES.RANK["lnrelease"] < RES.RANK.get("openlibrary", 99)), (True, True))
db.close()

path = stage_catalogue("resolved-under")
R.run(path, lists=LISTS, texts=texts_of(VOLS))
db = sqlite3.connect(path)
for number, day in (("4", "2026-08"), ("4.5", "2025-04-22"), ("6", "2027-06")):
    db.execute("""INSERT INTO claim(entity,entity_id,field,value,source,licence,retrieved_at)
                  VALUES('volume',?,'release_date',?,'openlibrary','noncommercial','t')""", (vid(number), day))
# volume 12: a library's announced month, the list has the day
db.execute("""INSERT INTO volume (id,release_line_id,number,isbn13,release_date,release_date_precision,
              release_date_type,created_at,updated_at) VALUES(?,?,'12',?,'2027-05','month','projected','t','t')""",
           (vid("12"), EMBER, isbn(112)))
# volume 13: announced for 2019 and never dated since; the list's day is another printing's
db.execute("""INSERT INTO volume (id,release_line_id,number,isbn13,release_date,release_date_precision,
              release_date_type,created_at,updated_at) VALUES(?,?,'13',?,'2019-05','month','projected','t','t')""",
           (vid("13"), EMBER, isbn(113)))
for number, source, field, value in (("12", "loc", "projected_date", "2027-05"), ("12", "lnrelease", "release_date", "2027-05-18"),
                                     ("13", "loc", "projected_date", "2019-05"), ("13", "lnrelease", "release_date", "2023-07-25")):
    db.execute("""INSERT INTO claim(entity,entity_id,field,value,source,licence,retrieved_at)
                  VALUES('volume',?,?,?,?,?,'t')""", (vid(number), field, value, source, LICENCE[source]))
db.commit()
with contextlib.redirect_stdout(io.StringIO()):
    RES.resolve(db)
    RES.apply_resolved_dates(db)
got = {n: db.execute("SELECT release_date, release_date_precision, release_date_type FROM volume WHERE id=?", (vid(n),)).fetchone()
       for n in ("4", "4.5", "6", "12", "13")}
eq("resolved: Open Library's other month, and its week-aligned day a year before, do not displace the publisher's day",
   (got["4"], got["4.5"]), (("2026-04-21", "day", "on_sale"), ("2026-04-28", "day", "on_sale")))
eq("resolved: an Open Library month that agrees changes nothing", got["6"], ("2027-06-15", "day", "on_sale"))
eq("resolved: a library's announced month is refined by the publisher's day, future as it is", got["12"],
   ("2027-05-18", "day", "on_sale"))
eq("resolved: a list's day more than a year from the announced month is not that announcement's", got["13"],
   ("2019-05", "month", "projected"))
eq("resolved: what was set aside stays readable in the notes", "openlibrary=2026-08" in (db.execute(
    "SELECT notes FROM resolution WHERE entity_id=? AND field='release_date'", (vid("4"),)).fetchone()[0] or ""), True)
db.close()
heard = lambda *claims: sorted(s for _, s, _ in RES.heard([(v, s, "") for v, s in claims]))
eq("two sources of the stage disagree: the higher-ranked one's day decides, whatever Open Library says beside the other",
   (heard(("2026-05-05", "mangarelease"), ("2026-06-02", "prh"), ("2026-06", "openlibrary")),
    heard(("2021-05-18", "mangarelease"), ("2019-05-21", "prh"))), (["mangarelease"], ["mangarelease"]))
eq("... and one that agrees with it is heard", heard(("2026-05-05", "mangarelease"), ("2026-05-05", "prh"), ("2026-05", "openlibrary")),
   ["mangarelease", "openlibrary", "prh"])
eq("without a list's day the date rules are as they were",
   RES.pick_date([("2026-04-21", "wikipedia", "en"), ("2025-04-01", "openlibrary", "")])[1], "first_printing")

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


def files_of(n, first=1):
    """A list's two files with n books in them."""
    pairs = [both("Ember Press", "Ember Vale", str(k), "Paperback", k, "2026-01-20") for k in range(first, first + n)]
    return {"books.csv": "".join(b for b, _ in pairs), "info.csv": "".join(i for _, i in pairs)}


def attempt(*a, **kw):
    try:
        return R.fetch("lnrelease", CFG, *a, **kw)
    except Exception as e:
        return "%s: %s" % (type(e).__name__, e)


cache = tempfile.mkdtemp(prefix="opentome-listcache-")
F1, F2 = files_of(4), files_of(6)
web = Web(F1)
got = R.fetch("lnrelease", CFG, cache=cache, get=web, now="2026-12-29T10:00:00+00:00")
eq("the first read asks for the two files once, by their raw address, and says who is asking",
   ([u for u, _ in web.asked], all("OpenTome" in ua for _, ua in web.asked)),
   (["https://raw.githubusercontent.com/example/list.example/main/books.csv",
     "https://raw.githubusercontent.com/example/list.example/main/info.csv"], True))
import hashlib
eq("... and returns them with their fingerprints and the time",
   (got["books"], got["info"], got["sha256"], got["fetched"], got["stale"]),
   (F1["books.csv"], F1["info.csv"], {f: hashlib.sha256(F1[f].encode("utf8")).hexdigest() for f in F1},
    "2026-12-29T10:00:00+00:00", False))
web2 = Web(F2)
got = R.fetch("lnrelease", CFG, cache=cache, get=web2, now="2027-01-03T09:00:00+00:00")
eq("within the refresh days the kept copy is read: no request", (web2.asked, got["books"], got["fetched"]),
   ([], F1["books.csv"], "2026-12-29T10:00:00+00:00"))
got = R.fetch("lnrelease", CFG, cache=cache, get=web2, now="2027-01-05T10:00:00+00:00")
eq("after them the files are read again", (len(web2.asked), got["books"], got["fetched"]),
   (2, F2["books.csv"], "2027-01-05T10:00:00+00:00"))
down = Web(fail=True)
got = R.fetch("lnrelease", CFG, cache=cache, get=down, now="2027-02-01T10:00:00+00:00")
eq("a site that cannot be reached: the kept copy is read and the run says so", (got["books"], got["stale"]), (F2["books.csv"], True))
asked = len(down.asked)
got = R.fetch("lnrelease", CFG, cache=cache, get=down, now="2027-02-01T10:00:00+00:00", offline=True)
eq("offline: the kept copy, and no request", (got["books"], len(down.asked) - asked), (F2["books.csv"], 0))
for label, kw in (("offline with nothing kept", {"offline": True}), ("unreachable with nothing kept", {})):
    got = attempt(cache=tempfile.mkdtemp(prefix="opentome-listcache-"), get=down, now="2027-02-01T10:00:00+00:00", **kw)
    eq(label + " is an error", str(got).startswith("RuntimeError") and "lnrelease" in got, True)

LATER = "2027-03-01T10:00:00+00:00"


class Raw(Web):
    def __call__(self, url, ua):
        return self.files[url.rsplit("/", 1)[1]]


html = b"<!doctype html><title>Try again</title>"
for label, bad in (("one file only", Web({"books.csv": F1["books.csv"]})), ("two empty files", Web({"books.csv": "", "info.csv": ""})),
                   ("an error page for the files", Raw({"books.csv": html, "info.csv": html})),
                   ("bytes that are not text", Raw({"books.csv": b"\xff\xfe\x00", "info.csv": b"\xff"})),
                   ("fewer than half the books it had", Web(files_of(2)))):
    got = attempt(cache=cache, get=bad, now=LATER)
    again = attempt(cache=cache, get=down, now=LATER)
    eq("%s: the kept pair is read, the run says so, and the pair stays" % label,
       [(g["books"] == F2["books.csv"], g["stale"], g["fetched"]) if isinstance(g, dict) else g for g in (got, again)],
       [(True, True, "2027-01-05T10:00:00+00:00")] * 2)
got = attempt(cache=tempfile.mkdtemp(prefix="opentome-listcache-"), get=Web({"books.csv": "", "info.csv": ""}), now=LATER)
eq("empty files with nothing kept are an error, never an empty list", str(got).startswith("RuntimeError"), True)
CFG_FLOOR = dict(CFG, min_rows=5)
try:
    got = R.fetch("lnrelease", CFG_FLOOR, cache=tempfile.mkdtemp(prefix="opentome-listcache-"), get=Web(F1), now=LATER)
except RuntimeError:
    got = "error"
eq("a first read below the list's own floor is an error", got, "error")
eq("the real list has a floor", all(cfg.get("min_rows", 0) >= 1000 for cfg in R.LISTS.values()), True)
for label, name, body in (("a half-written state file", "lnrelease.json", b'{"fetched": "2027-'),
                          ("a kept file that is not what the state says", "lnrelease-books.csv", b"x,1\n"),
                          ("a kept file that is not text", "lnrelease-info.csv", b"\xff\xfe")):
    R.fetch("lnrelease", CFG, cache=cache, get=Web(F2), now=LATER, refresh_days=0)
    with open(os.path.join(cache, name), "wb") as out:
        out.write(body)
    got = attempt(cache=cache, get=Web(F2), now=LATER)
    eq(label + " counts as no kept copy: the files are read again", isinstance(got, dict) and (got["books"], got["stale"]),
       (F2["books.csv"], False))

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
eq("a list reads no distributor's page (Penguin Random House's books come from its own data service)",
   [h for cfg in R.LISTS.values() if "repo" in cfg for h in cfg["sites"].values() if "penguin" in h], [])
eq("the gate knows the licence and the credit of every list the stage reads",
   (sorted(TA.LIST_LICENCE), sorted(TA.LIST_CREDIT), {TA.LIST_LICENCE[k] == LICENCE.get(k) for k in TA.LIST_LICENCE}),
   (sorted(R.LISTS), sorted(R.LISTS), {True}))
ONE = "(SELECT entity_id FROM claim WHERE source='lnrelease' AND field='volume_number' LIMIT 1)"
ONLY_LISTED = """DELETE FROM volume WHERE id NOT IN (SELECT entity_id FROM claim WHERE source='lnrelease' AND field='volume_number');
                 DELETE FROM claim WHERE entity_id NOT IN (SELECT id FROM volume);"""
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
   gate(ONLY_LISTED),
   ["release lines no source but a release list stands behind"])
eq("gate: ... and another source's date on the list's own volume does not stand behind the line",
   gate(ONLY_LISTED + """
           INSERT INTO claim(entity,entity_id,field,value,source,licence,retrieved_at)
           SELECT 'volume', id, 'release_date', '2026-04', 'openlibrary', 'noncommercial', 't' FROM volume"""),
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
