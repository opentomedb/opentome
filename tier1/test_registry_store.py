"""The Japanese registry's answers are kept by ISBN (tier1/verify.py openbd_records, .cache/openbd.sqlite).

    python3 tier1/test_registry_store.py

Until 2026-12-08 an answer was kept under the request that fetched it: a block of 80 sorted ISBNs. One new ISBN
moved every later block onto another address, and a block that came round again was served its old answer, as
old as the cache. A record the registry had gained since was missing from that build: no registry date, no
"published" date type, nothing for the wrong-ISBN check to read (70 rows changed their date type that way in
the release of 2026-12-08). No network.
"""
import io, json, os, sqlite3, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import verify as V

FAILS = []
def eq(name, got, want):
    ok = got == want
    print("  %s %s" % ("ok  " if ok else "FAIL", name) + ("" if ok else "  got=%r want=%r" % (got, want)))
    if not ok:
        FAILS.append(name)

DAY = 86400.0
T0 = 1800000000.0
def I(n):
    return "9784000%06d" % n

BOOKS = {}
asked, kept = [], []
def shelf():
    """The registry as the tests start: volume 1 dated, volume 2 held but not dated yet, volume 3 not held."""
    BOOKS.clear()
    BOOKS.update({I(1): {"title": "クロ クエスト 1", "pubdate": "20140317", "cover": "https://cover.openbd.jp/1.jpg"},
                  I(2): {"title": "クロ クエスト 2", "pubdate": ""},
                  I(3): None})

def registry(url, interval=0.35, retries=3, fresh=False, cache=True):
    asked.append(url.split("isbn=")[1].split(","))
    kept.append(cache)
    return [({"summary": dict(BOOKS[i], isbn=i), "onix": {"long": "x" * 400}} if BOOKS.get(i) else None) for i in asked[-1]]

def down(url, interval=0.35, retries=3, fresh=False, cache=True):
    asked.append(url.split("isbn=")[1].split(","))
    return {"_error": "timed out"}

def new_store():
    V.CACHE = tempfile.mkdtemp(prefix="registry-store-")
    V._fetch = registry
    shelf()
    del asked[:], kept[:]

REAL_FETCH = V._fetch
ALL = [I(1), I(2), I(3)]

# ---- an answer is kept by ISBN ------------------------------------------------------------------------------
new_store()
first = V.openbd_records(ALL, now=T0)
eq("the summary of every ISBN the registry holds, as before",
   {i: (s.get("title"), s.get("pubdate")) for i, s in first.items()},
   {I(1): ("クロ クエスト 1", "20140317"), I(2): ("クロ クエスト 2", "")})
eq("one request for the three", asked, [ALL])
eq("the request itself is not kept in the cache: its answers are, each under its ISBN", kept, [False])
eq("... in one file", os.listdir(V.CACHE), ["openbd.sqlite"])
eq("the same question again asks nothing", (V.openbd_records(ALL, now=T0), asked), (first, [ALL]))

BOOKS[I(0)] = {"title": "クロ クエスト 0", "pubdate": "2013-12"}
with_new = V.openbd_records([I(0)] + ALL, now=T0 + DAY)
eq("a new ISBN, sorted in front of the others, is the only one asked (the old fault: every block after it moved)",
   asked[1:], [[I(0)]])
eq("... and every answer is there", sorted(with_new), [I(0), I(1), I(2)])

# ---- what has no date yet is asked again; what has one is final --------------------------------------------
V.openbd_records([I(0)] + ALL, now=T0 + 13 * DAY)
eq("inside %d days nothing is asked again" % V.OPENBD_REFRESH_DAYS, len(asked), 2)
BOOKS[I(2)]["pubdate"] = "2026-10"                                        # the registry dated volume 2
BOOKS[I(3)] = {"title": "クロ クエスト 3", "pubdate": "202611"}            # ... and gained volume 3
later = V.openbd_records([I(0)] + ALL, now=T0 + 15 * DAY)
eq("after them, the ISBN the registry did not hold and the record it had not dated are asked again -- only those",
   asked[2:], [[I(2), I(3)]])
eq("... and what the registry says now is what is served",
   (later[I(2)]["pubdate"], later[I(3)]["title"]), ("2026-10", "クロ クエスト 3"))
V.openbd_records([I(0)] + ALL, now=T0 + 4000 * DAY)
eq("a dated record is final: never asked again", len(asked), 3)

# ---- the registry does not answer ---------------------------------------------------------------------------
new_store()
V.openbd_records(ALL, now=T0)
V._fetch = down
failed = []
during = V.openbd_records(ALL, failed=failed, now=T0 + 15 * DAY)
eq("an outage while refreshing: the answer the registry gave before still serves",
   {i: s.get("title") for i, s in during.items()}, {I(1): "クロ クエスト 1", I(2): "クロ クエスト 2"})
eq("... nothing is named as failed (each was answered once), and the request was tried twice",
   (failed, asked[1:]), ([], [[I(2), I(3)], [I(2), I(3)]]))
V._fetch = registry
V.openbd_records(ALL, now=T0 + 15 * DAY + 60)
eq("... and it is asked again at the next build: a refresh that failed does not restart the clock", asked[3:], [[I(2), I(3)]])

new_store()
V._fetch = down
failed = []
eq("an ISBN that was never answered: nothing served, without raising, and named when the caller asks",
   (V.openbd_records(ALL, now=T0), V.openbd_records(ALL, failed=failed, now=T0), failed), ({}, {}, ALL))

new_store()
once = set()
def flaky(url, interval=0.35, retries=3, fresh=False, cache=True):
    if url in once:
        return registry(url)
    once.add(url)
    asked.append(["timed out"])
    return {"_error": "timed out"}
V._fetch = flaky
failed = []
eq("a request that got no answer is tried once more at the end of the same call",
   (sorted(V.openbd_records(ALL, size=2, failed=failed, now=T0)), failed, asked),
   ([I(1), I(2)], [], [["timed out"], ["timed out"], [I(1), I(2)], [I(3)]]))

new_store()
V._fetch = lambda url, interval=0.35, retries=3, fresh=False, cache=True: [None]
failed = []
eq("an answer that is not one entry per ISBN asked is no answer (it would pair records with the wrong ISBNs)",
   (V.openbd_records(ALL, failed=failed, now=T0), failed), ({}, ALL))
V._fetch = registry
eq("... and nothing of it was kept", sorted(V.openbd_records(ALL, now=T0)), [I(1), I(2)])

# ---- the shape of a call ------------------------------------------------------------------------------------
new_store()
BOOKS.update({I(n): None for n in range(4, 6)})
V.openbd_records([I(n) for n in range(1, 6)], size=2, now=T0)
eq("requests of the size given", [len(x) for x in asked], [2, 2, 1])

new_store()
stats = {}
V.openbd_records([I(1), I(1), I(2), I(3)], now=T0, stats=stats)
eq("an ISBN named twice is asked once", asked, [ALL])
eq("the caller can have the tally of a call", stats, {"isbns": 3, "asked": 3, "requests": 1, "unanswered": 0})
stats = {}
V.openbd_records(ALL, now=T0 + DAY, stats=stats)
eq("... also of a call that asked nothing", stats, {"isbns": 3, "asked": 0, "requests": 0, "unanswered": 0})
store = sqlite3.connect(os.path.join(V.CACHE, "openbd.sqlite"))
eq("what is kept is the record's summary, with the time it was asked",
   [(i, a, None if s is None else sorted(json.loads(s))) for i, a, s in store.execute("SELECT isbn, asked, summary FROM entry ORDER BY isbn")],
   [(I(1), T0, ["cover", "isbn", "pubdate", "title"]), (I(2), T0, ["isbn", "pubdate", "title"]), (I(3), T0, None)])
store.close()
eq("the covers of the ISBNs that were asked: None where the registry has no record or no cover",
   V.openbd_covers(), {I(1): "https://cover.openbd.jp/1.jpg", I(2): None, I(3): None})
V.CACHE = tempfile.mkdtemp(prefix="registry-store-")
eq("no store yet: no covers, and reading makes no file", (V.openbd_covers(), os.listdir(V.CACHE)), ({}, []))

# ---- _fetch(cache=False): a live request that leaves the cache alone ----------------------------------------
V._fetch = REAL_FETCH
V.CACHE = tempfile.mkdtemp(prefix="registry-store-")
url = "https://api.openbd.jp/v1/get?isbn=" + I(1)
saved = V.urllib.request.urlopen
V.urllib.request.urlopen = lambda req, timeout=30: io.BytesIO(b'[{"summary": {"title": "old"}}]')
try:
    eq("an ordinary fetch keeps the answer under its address", (V._fetch(url, interval=0), len(os.listdir(V.CACHE))),
       ([{"summary": {"title": "old"}}], 1))
    V.urllib.request.urlopen = lambda req, timeout=30: io.BytesIO(b'[{"summary": {"title": "new"}}]')
    eq("... and serves it from there", V._fetch(url, interval=0), [{"summary": {"title": "old"}}])
    eq("cache=False asks the source, whatever is kept under the address", V._fetch(url, interval=0, cache=False),
       [{"summary": {"title": "new"}}])
    eq("... and keeps nothing: the kept answer is the old one still", V._fetch(url, interval=0), [{"summary": {"title": "old"}}])
    other = "https://api.openbd.jp/v1/get?isbn=" + I(2)
    V._fetch(other, interval=0, cache=False)
    eq("... nor writes a file for an address it had none for", len(os.listdir(V.CACHE)), 1)
finally:
    V.urllib.request.urlopen = saved

print("\n%s" % ("ALL OK" if not FAILS else "%d FAILED: %s" % (len(FAILS), FAILS)))
sys.exit(1 if FAILS else 0)
