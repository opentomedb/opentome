"""Unit tests for tier0/prh_titles.py (stage 3g: print titles from Penguin Random House's title data service).
Run: python3 tier0/test_prh_titles.py

No network, no build/, no key: the service is a stand-in, every catalogue is built from schema/schema.sql.
"""
import contextlib, datetime, hashlib, io, json, os, sqlite3, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for d in (HERE, os.path.join(ROOT, "schema"), os.path.join(ROOT, "tier2"), os.path.join(ROOT, "export")):
    sys.path.insert(0, d)
import prh_titles as P
import release_lists as R
import resolve as RES
from load import load, _id, LICENCE

FAILS = []
KEY = "k3y" * 8
TODAY = datetime.date.today()
SOON = (TODAY + datetime.timedelta(days=120)).isoformat()


def eq(label, got, want):
    ok = got == want
    print(("  ok   " if ok else "  FAIL ") + label + ("" if ok else f"  got={got!r} want={want!r}"))
    if not ok:
        FAILS.append(label)


def isbn(n):
    d = "97819750%04d" % n
    return d + str((10 - sum((1 if k % 2 == 0 else 3) * int(c) for k, c in enumerate(d)) % 10) % 10)


def title(n, name, number, day="2026-01-20", pages=192, **kw):
    """A title as the service answers it, with the fields this project must never keep."""
    t = {"isbn": int(isbn(n)), "title": name, "subtitle": None, "author": "Ada Ember", "onsale": day, "pages": pages,
         "seriesNumber": number, "format": {"code": "TR", "description": "Trade Paperback"},
         "imprint": {"code": "EP", "description": "Ember Press"}, "language": "E", "graphicCategory": "Manga",
         "seoFriendlyUrl": "/books/%d/ember/%s" % (n, isbn(n)), "price": [{"amount": 12.99}],
         "keynote": "The story of a town...", "_links": [{"href": "https://images.example/cover/%d" % n}]}
    t.update(kw)
    return t


def rows_of(*titles):
    return P.read_rows([P.facts(t) for t in titles])


# ---- 1. what is kept of a title ------------------------------------------------------------------------
print("facts")
f = P.facts(title(1, "Ember Vale 1", 1))
eq("only plain facts are kept: no description, price, cover or link", sorted(f),
   ["authors", "format", "imprint", "isbn", "kind", "language", "number", "onsale", "pages", "title", "url"])
eq("... with their values", (f["isbn"], f["title"], f["number"], f["onsale"], f["pages"], f["imprint"], f["url"]),
   (isbn(1), "Ember Vale 1", 1, "2026-01-20", 192, "Ember Press", "https://www.penguinrandomhouse.com/books/1/ember/" + isbn(1)))

for line, sort, want in (
        ("Ada Ember", "Ember", ["Ada Ember"]), ("Ada Ember; Illustrated by Ben Vale", "Ember", ["Ada Ember", "Ben Vale"]),
        ("Written by Ada Ember; Illustrated by Ben Vale", "Ember", ["Ada Ember", "Ben Vale"]),
        ("Written and illustrated by Ada Ember. Translated by Cy Moor. Lettering by Di Fell at Studio Fen.", "Ember", ["Ada Ember"]),
        ("Story by Ada Ember, Art by Ben Vale", "Ember", ["Ada Ember", "Ben Vale"]),
        ("Written by Ada Ember, Eve Holt & Ben Vale, with art by Flo Reed and letters by Di Fell.", "Ember Holt Vale",
         ["Ada Ember", "Eve Holt", "Ben Vale", "Flo Reed"]),
        ("By Ada Ember; created and supervised by Ben Vale", "Ember", ["Ada Ember", "Ben Vale"]),
        ("Based on the novel by Ada Ember; Character Designs by Ben Vale", "Ember", ["Ada Ember", "Ben Vale"]),
        ("Story and Art by Ada Ember", "Ember", ["Ada Ember"]), ("Art Ember", "Ember", ["Art Ember"]),
        ("Original Story and Illustrations by Ada Ember and Eve Holt, Art by Ben Vale", "Ember Holt Vale", ["Ada Ember", "Eve Holt", "Ben Vale"]),
        # the writer stands in the sort field alone; a cover artist, a translator and an editor did not make the work
        ("Cover art by Gil Marsh; Illustrated by Ben Vale; Translated by Cy Moor and Di Fell", "Ada Em Ber", ["Ben Vale", "Ada Em Ber"]),
        ("Ada Em Ber; Cover art and illustrations by Ben Vale; Translated by Cy Moor", "Ada Em Ber", ["Ada Em Ber", "Ben Vale"]),
        ("Written, drawn, and lettered by Ada Ember.", None, []),
        ("Ada Ember: creator, writer, illustrator", "Ember", ["Ada Ember"]), ("Ada Ember: writer; Cy Moor: translator", "Ember", ["Ada Ember"]),
        ("Written and illustrated: Ada Ember. Translated: Cy L. Moor, Di Fell", "Ember", ["Ada Ember"]),
        ("Manga by Studio Vale. Produced by Ada Ember.", "Studio Vale", ["Studio Vale"]),
        ("Ada Ember; translated and lettered by Studio Fen", "Ember", ["Ada Ember"]),
        ("Cover art by Gil Marsh", "Ada Em Ber", ["Ada Em Ber"]), ("Ada Ember", "Vale", ["Ada Ember"]),
        ("Ada Ember; Ada Ember", None, ["Ada Ember"]), ("", "Ember", ["Ember"]), (None, None, [])):
    eq("authors %r / %r" % (line, sort), P.facts(title(1, "Ember Vale 1", 1, author=line, sortByAuthor=sort))["authors"], want)

# ---- 2. title -> series name and volume number ---------------------------------------------------------
print("titles")
for name, number, want in (
        ("Ember Vale 3", 3, ("Ember Vale", "3")), ("Ember Vale Vol. 3", 3, ("Ember Vale", "3")),
        ("Ember Vale, Volume 3", 3, ("Ember Vale", "3")), ("Ember Vale, Vol. 3", 3, ("Ember Vale", "3")),
        ("Ember Vale (Light Novel) Vol. 3", 3, ("Ember Vale (Light Novel)", "3")),
        ("Ember Vale 03 (Manga)", 3, ("Ember Vale (Manga)", "3")), ("Ember Vale 3 (light novel)", 3, ("Ember Vale (light novel)", "3")),
        ("Ember Vale, Volume 3: The Mill", 3, ("Ember Vale", "3")), ("Ember Vale 12.5", None, None),
        ("Ember Vale Vol. 12.5", None, ("Ember Vale", "12.5")), ("Ember Vale: Year 2 Vol. 3", 9, ("Ember Vale: Year 2", "3")),
        ("Ember Vale Vol. 0", None, ("Ember Vale", "0")),
        ("Ember Vale 3", 9, None), ("Ember 451", None, None), ("Ember Vale", 1, None), ("Ember Vale", None, None),
        ("Ember Vale Omnibus 3 (Vol. 7-9)", 3, None), ("Ember Vale Vol. 3 Special Edition", 3, None),
        ("Ember Vale (Special Edition) Vol. 3", 3, None), ("Ember Vale Box Set 3", 3, None), ("Ember Vale Vol. 3: Part 2", 3, None),
        ("Ember Vale Collector's Edition Vol. 3", 3, ("Ember Vale Collector's Edition", "3")), ("Ember Vale Vol. 4.1", None, None)):
    eq("%r, series number %r" % (name, number), P.split(name, number), want)

# ---- 3. which titles become rows -----------------------------------------------------------------------
print("rows")
rows, skipped = rows_of(title(1, "Ember Vale 1", 1))
eq("a numbered print title is a row the release-list stage reads",
   [(r["publisher"], r["title"], r["number"], r["isbn"], r["date"], r["pages"], r["url"]) for r in rows],
   [("Ember Press", "Ember Vale", "1", isbn(1), "2026-01-20", 192, "https://www.penguinrandomhouse.com/books/1/ember/" + isbn(1))])
far = (TODAY + datetime.timedelta(days=731)).isoformat()
for label, t, reason in (("a title in another language", title(2, "Ember Vale 1", 1, language="SP"), "language"),
                         ("a title with no number", title(3, "Ember Vale Guide", None), "no_number"),
                         ("a title with no day", title(4, "Ember Vale 1", 1, day=None), "no_date"),
                         ("a placeholder day", title(5, "Ember Vale 1", 1, day=far), "too_far"),
                         ("another country's ISBN", title(6, "Ember Vale 1", 1, isbn=9784088820118), "foreign_isbn"),
                         ("a broken ISBN", title(7, "Ember Vale 1", 1, isbn=9781975000109), "bad_isbn"),
                         ("a title without its page", title(8, "Ember Vale 1", 1, seoFriendlyUrl=None), "no_page"),
                         ("a page address with a query", title(8, "Ember Vale 1", 1, seoFriendlyUrl="/books/8/x?api_key=x"), "no_page")):
    eq(label + " is left out", (lambda r, s: (r, dict(s)))(*rows_of(t)), ([], {reason: 1}))
eq("the page count of a book not out yet is a plan: not kept", [r["pages"] for r in rows_of(title(9, "Ember Vale 2", 2, day=SOON))[0]], [None])
eq("... nor when the copy it comes from was read before the book was out, however long ago that is now",
   [[r["pages"] for r in P.read_rows([P.facts(title(1, "Ember Vale 1", 1, "2026-01-20"))], read_on)[0]] for read_on in ("2026-01-19", "2026-01-20")],
   [[None], [192]])
eq("an implausible page count is none", [r["pages"] for k in (0, None, 12, 2400) for r in rows_of(title(9, "Ember Vale 2", 2, pages=k))[0]],
   [None] * 4)


# ---- 4. reading the service ----------------------------------------------------------------------------
print("fetch")


class Service:
    """The service: `books` {division: [title]}; remembers what it was asked."""
    def __init__(self, books, fail=None, short=None):
        self.books, self.fail, self.short, self.asked = books, fail, short, []

    def __call__(self, params, key):
        self.asked.append((dict(params), key))
        q = dict(params)
        if self.fail:
            raise self.fail
        all_ = self.books.get(q["divisionCode"], [])
        got = all_[q["start"]:q["start"] + q["rows"]]
        return {"recordCount": len(all_), "data": {"titles": got[:self.short] if self.short is not None else got}}


CFG = {"divisions": {"AA": "Ember Press", "BB": "Vale Books"}, "min_rows": 1, "page": 2}
BOOKS = {"AA": [title(n, "Ember Vale %d" % n, n) for n in range(1, 6)], "BB": [title(9, "Hollow Road 1", 1)]}
NOW = "2026-12-29T10:00:00+00:00"
LATER = "2027-01-05T10:00:00+00:00"


def attempt(cache, get, now=NOW, key=KEY, **kw):
    try:
        return P.fetch("prh", kw.pop("cfg", CFG), cache=cache, get=get, now=now, key=key, pause=0, **kw)
    except Exception as e:
        return "%s: %s" % (type(e).__name__, e)


tmp = lambda: tempfile.mkdtemp(prefix="opentome-prh-")
class Reordered(Service):
    """Books of one day come back in another order on the next page: one is read twice, one never."""
    def __call__(self, params, key):
        if dict(params)["start"]:
            self.books = {"AA": BOOKS["AA"][1:] + BOOKS["AA"][:1], "BB": BOOKS["BB"]}
        return super().__call__(params, key)


class Shrinking(Service):
    """A title is withdrawn between two pages: the rest move up and one is never read."""
    def __call__(self, params, key):
        if dict(params)["start"]:
            self.books = {"AA": BOOKS["AA"][1:], "BB": BOOKS["BB"]}
        return super().__call__(params, key)


cache, web = tmp(), Service(BOOKS)
got = attempt(cache, web)
eq("every division is read page by page, print formats only", [(q["divisionCode"], q["start"], q["rows"], q["formatFamily"]) for q, _ in web.asked],
   [("AA", 0, 2, ("Paperback", "Hardcover")), ("AA", 2, 2, ("Paperback", "Hardcover")), ("AA", 4, 2, ("Paperback", "Hardcover")),
    ("BB", 0, 2, ("Paperback", "Hardcover"))])
eq("... and all its titles are returned", (len(got["titles"]), got["fetched"], got["stale"]), (6, NOW, False))
kept_text = "".join(open(os.path.join(cache, f), encoding="utf8").read() for f in sorted(os.listdir(cache)))
eq("the kept copy holds neither the key nor anything but the plain facts",
   (KEY in kept_text, "keynote" in kept_text, "story of a town" in kept_text, "images.example" in kept_text, "price" in kept_text),
   (False,) * 5)
web2 = Service(BOOKS)
got = attempt(cache, web2, now="2027-01-02T10:00:00+00:00")
eq("within the refresh days: no request", (len(web2.asked), len(got["titles"])), (0, 6))
for label, bad in (("the service refuses", Service(BOOKS, fail=RuntimeError("HTTP 403"))), ("a page comes back short", Service(BOOKS, short=1)),
                   ("it answers with fewer than half the books", Service({"AA": BOOKS["AA"][:1], "BB": BOOKS["BB"]})),
                   ("a title is read twice and another never", Reordered(BOOKS)), ("a title goes while it is read", Shrinking(BOOKS)),
                   ("one division is empty", Service({"AA": BOOKS["AA"], "BB": []}))):
    got = attempt(cache, bad, now=LATER)
    eq(label + ": the kept copy is read and the run says so", isinstance(got, dict) and (len(got["titles"]), got["stale"], got["fetched"]),
       (6, True, NOW))
got = attempt(cache, web2, now=LATER, key="")
eq("no key: the kept copy is read, nothing is asked, and the run says so", (len(got["titles"]), got["stale"], len(web2.asked), "PRH_API_KEY" in got["why"]),
   (6, True, 0, True))
old, web3 = tmp(), Service(BOOKS)             # a copy kept before the authors were: its age does not matter
attempt(old, Service(BOOKS))
path, state = os.path.join(old, "prh-titles.json"), os.path.join(old, "prh.json")
body = json.dumps([{k: v for k, v in t.items() if k != "authors"} for t in json.load(open(path, encoding="utf8"))]).encode("utf8")
open(path, "wb").write(body)
json.dump({"fetched": NOW, "sha256": {"titles.json": hashlib.sha256(body).hexdigest()}}, open(state, "w"))
eq("a kept copy without authors is read when there is no key", [len(attempt(old, web3, key="")["titles"]), len(web3.asked)], [6, 0])
got = attempt(old, Service(BOOKS, fail=RuntimeError("HTTP 403")))
eq("... and when the service does not answer", (len(got["titles"]), got["stale"]), (6, True))
got = attempt(old, web3)
eq("... else the service is asked at once", (len(web3.asked) > 0, got["stale"], {tuple(t["authors"]) for t in got["titles"]}), (True, False, {("Ada Ember",)}))
eq("no key and nothing kept: the stage has no such source (a contributor's build)", attempt(tmp(), web2, key=""), None)
got = attempt(tmp(), Service(BOOKS, fail=RuntimeError("HTTP 500")))
eq("a key, nothing kept and no answer is an error", str(got).startswith("RuntimeError"), True)
eq("an error never carries the key", KEY in str(attempt(tmp(), Service(BOOKS, fail=OSError("https://x/?api_key=" + KEY)))), False)
eq("the titles are asked for in one order on every page", {(q["sort"], q["dir"]) for q, _ in web.asked}, {("onsale", "asc")})

# the real request, against a stand-in on this machine: what it does with an answer that is not one
import http.server, threading


class Answers(http.server.BaseHTTPRequestHandler):
    seen = []

    def do_GET(self):
        Answers.seen.append(self.path)
        kind = self.path.split("?")[0]
        if kind == "/cut":                      # says 100 bytes, sends 2
            self.send_response(200); self.send_header("Content-Length", "100"); self.end_headers(); self.wfile.write(b"{}")
        elif kind == "/moved":
            self.send_response(302); self.send_header("Location", "/elsewhere?" + self.path.split("?")[1]); self.end_headers()
        else:
            self.send_response(403 if kind == "/refused" else 200); self.end_headers(); self.wfile.write(b"<html>")

    def log_message(self, *a):
        pass


server = http.server.HTTPServer(("127.0.0.1", 0), Answers)
threading.Thread(target=server.serve_forever, daemon=True).start()
said, service = {}, P.SERVICE
for kind in ("refused", "moved", "cut", "page"):
    P.SERVICE = "http://127.0.0.1:%d/%s" % (server.server_port, kind)
    try:
        said[kind] = P._get([("rows", 1)], KEY)
    except Exception as e:
        said[kind] = (type(e).__name__, str(e), e.__suppress_context__)
P.SERVICE = service
server.shutdown()
eq("a refusal, a redirect, a cut-off answer and a page that is no answer are errors that name no address", said,
   {"refused": ("RuntimeError", "HTTP 403", True), "moved": ("RuntimeError", "HTTP 302", True),
    "cut": ("RuntimeError", "IncompleteRead", True), "page": ("RuntimeError", "JSONDecodeError", True)})
eq("a redirect is never followed: the key would travel with it", [p for p in Answers.seen if p.startswith("/elsewhere")], [])
eq("the real source has a floor and names its divisions", (R.LISTS["prh"]["min_rows"] >= 5000, sorted(R.LISTS["prh"]["divisions"])),
   (True, ["DJ", "DQ", "EA", "EK", "FY", "H3", "HA", "HC"]))

# ---- 5. through the stage --------------------------------------------------------------------------------
print("stage")
TMP = tmp()
EMBER = _id("rl_", _id("w_", "ember"), "manga", "EN", "Ember Vale")
vid = lambda number: _id("v_", EMBER, number)


def catalogue(name):
    path = os.path.join(TMP, name + ".db")
    db = sqlite3.connect(path)
    db.executescript(open(os.path.join(ROOT, "schema", "schema.sql"), encoding="utf8").read())
    recs = [{"volume": n, "line": "Ember Vale", "medium": "manga",
             "markets": {"licensed": {"market": "EN", "isbn13": i, "date": d, "date_precision": p}}}
            for n, i, d, p in (("1", isbn(1), "2024-01-16", "day"), ("2", isbn(2), None, None), ("3", isbn(3), None, None),
                               ("4", isbn(4), None, None))]
    load(db, "Ember Vale", recs, work_key="ember")
    db.commit()
    db.close()
    return path


TITLES = [P.facts(t) for t in (title(1, "Ember Vale 1", 1, "2024-01-16", 176), title(2, "Ember Vale 2", 2, "2023-07-25", 192),
                               title(3, "Ember Vale 3", 3, "2024-01-09", 200), title(4, "Ember Vale 4", 4, "2024-09-10", 208),
                               title(5, "Ember Vale 5", 5, SOON, 192))]
LISTS = {"prh": R.LISTS["prh"]}
GOT = {"prh": {"titles": TITLES, "sha256": {"titles.json": "a" * 64}, "fetched": NOW, "stale": False}}
path = catalogue("stage")
R.run(path, lists=LISTS, texts=GOT)
db = sqlite3.connect(path)
eq("a volume the line lacks is created with its day", db.execute("SELECT isbn13, release_date, release_date_type FROM volume WHERE id=?",
   (vid("5"),)).fetchone(), (isbn(5), SOON, "on_sale"))
eq("the page count of every released book it meets is claimed, under the service's own label",
   db.execute("SELECT entity_id, value, licence FROM claim WHERE source='prh' AND field='page_count' ORDER BY value").fetchall(),
   [(vid(n), p, LICENCE["prh"]) for n, p in (("1", "176"), ("2", "192"), ("3", "200"), ("4", "208"))])
eq("the service's facts stay out of the commercially clean subset", db.execute("SELECT COUNT(*) FROM clean_claim WHERE source='prh'").fetchone()[0], 0)
for number, day in (("2", "2012-08-07"), ("3", "2023"), ("4", "2012")):
    db.execute("""INSERT INTO claim(entity,entity_id,field,value,source,licence,retrieved_at)
                  VALUES('volume',?,'release_date',?,'openlibrary','noncommercial','t')""", (vid(number), day))
db.execute("""INSERT INTO claim(entity,entity_id,field,value,source,licence,retrieved_at)
              VALUES('volume',?,'page_count','147','openlibrary','noncommercial','t')""", (vid("1"),))
db.commit()
with contextlib.redirect_stdout(io.StringIO()):
    RES.resolve(db)
got = {n: db.execute("SELECT release_date FROM volume WHERE id=?", (vid(n),)).fetchone()[0] for n in "2345"}
eq("a released book's day a year or more after another source's date is a reissue's: the earlier date stands",
   (got["2"], got["4"]), ("2012-08-07", "2012"))
eq("a January book under the year before is not: the day is published", got["3"], "2024-01-09")
eq("fifty days apart is a late book, not a reissue; a day still to come is a schedule, whatever an old plan said",
   (RES._reissue("2024-09-10", ["2024-07-23"]), RES._reissue(SOON, ["2012-08-07"])), (False, False))
eq("the service's page count outranks Open Library's", db.execute(
    "SELECT value FROM resolution WHERE entity_id=? AND field='page_count'", (vid("1"),)).fetchone()[0], "176")
eq("the service ranks below the two lists (they read the publisher's own page), above Open Library",
   (RES.RANK["mangarelease"] < RES.RANK["prh"], RES.RANK["prh"] < RES.RANK.get("openlibrary", 99)), (True, True))
db.close()
path = catalogue("old-copy")
R.run(path, lists=LISTS, texts={"prh": dict(GOT["prh"], fetched="2024-01-10T10:00:00+00:00", stale=True)})
eq("a copy read on 2024-01-10 gives page counts of the books out by then, and of no later one", [r[0] for r in sqlite3.connect(path).execute(
    "SELECT entity_id FROM claim WHERE source='prh' AND field='page_count' ORDER BY value")], [vid("2"), vid("3")])
path = catalogue("no-key")
with contextlib.redirect_stdout(io.StringIO()) as said:
    stats = R.run(path, lists=LISTS, texts={"prh": None})
    R.report(stats)
eq("a build without the source goes on and says so", ("prh" in said.getvalue(), "::warning::" in said.getvalue()), (True, True))

# ---- 6. the gate -----------------------------------------------------------------------------------------
print("gate")
import test_artifact as TA


def gate(change=None, attribution="...; Penguin Random House (title data service; plain facts only); ..."):
    path = os.path.join(tmp(), "c.db")
    os.replace(catalogue("g"), path)
    R.run(path, lists=LISTS, texts=GOT)
    db = sqlite3.connect(path)
    db.executescript(change or "")
    db.commit()
    db.close()
    art = os.path.join(tmp(), "art.sqlite")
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


eq("gate: what the stage writes passes, page counts included", gate(), [])
eq("gate: a description or a cover from the service fails", gate("""INSERT INTO claim(entity,entity_id,field,value,source,source_url,licence,retrieved_at)
   SELECT 'volume', entity_id, 'cover_url', 'x', 'prh', source_url, licence, 't' FROM claim WHERE source='prh' AND field='volume_number'"""),
   ["release list claims outside the field allowlist"])
eq("gate: a page count from a release list still fails", gate("UPDATE claim SET source='lnrelease', licence='mit', source_url='https://yenpress.com/titles/1' WHERE field='page_count'", "LNRelease; Penguin Random House"),
   ["release list claims outside the field allowlist"])
eq("gate: a source address carrying a query (where a key would sit) fails", gate("UPDATE claim SET source_url=source_url||'?api_key=x' WHERE source='prh'"),
   ["release list claims whose address carries a query"])
eq("gate: the artifact must credit the service", gate(attribution="..."), ["meta.attribution does not name a release list the catalogue carries"])

print()
if FAILS:
    print("%d FAILED: %s" % (len(FAILS), FAILS))
    sys.exit(1)
print("all title service tests passed")
