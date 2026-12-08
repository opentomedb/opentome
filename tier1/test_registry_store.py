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
# the build runs weekly, and never to the second: a window of exactly two weeks would be met by one build and
# missed by the next, three weeks after the answer (the same trap as the German library's "6, not 7")
later = V.openbd_records([I(0)] + ALL, now=T0 + 14 * DAY - 3600)
eq("at the second weekly build after it, even one that starts an hour early, the ISBN the registry did not hold "
   "and the record it had not dated are asked again -- only those", asked[2:], [[I(2), I(3)]])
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

def shuffled(url, interval=0.35, retries=3, fresh=False, cache=True):
    asked.append(url.split("isbn=")[1].split(","))
    return [{"summary": dict(BOOKS[i], isbn=i)} for i in reversed(asked[-1])]
new_store()
BOOKS[I(3)] = {"title": "クロ クエスト 3", "pubdate": "202611"}
V._fetch = shuffled
failed = []
eq("an answer of the right length whose records are not the ISBNs asked, in order, is no answer either "
   "(a dated record under the wrong ISBN would be kept for good)",
   (V.openbd_records(ALL, failed=failed, now=T0), failed), ({}, ALL))
V._fetch = lambda url, interval=0.35, retries=3, fresh=False, cache=True: [{"summary": {"title": "クロ クエスト 1", "pubdate": "2014"}}]
failed = []
eq("... nor is a record that does not say which ISBN it is for",
   (V.openbd_records([I(1)], failed=failed, now=T0), failed), ({}, [I(1)]))
V._fetch = registry
eq("... and nothing of either was kept", sorted(V.openbd_records(ALL, now=T0)), [I(1), I(2), I(3)])

# ---- a date still ahead is a plan ---------------------------------------------------------------------------
# T0 is 2027-01-15. The registry lists a book weeks before it is out: the day can slip, and the cover and the
# rest of the record are filled in near release. New volumes enter the catalogue exactly then.
new_store()
BOOKS[I(4)] = {"title": "クロ クエスト 4", "pubdate": "20270301"}
V.openbd_records([I(4)], now=T0)
V.openbd_records([I(4)], now=T0 + 13 * DAY)
eq("a record dated after the day it was asked: inside the window nothing is asked again", len(asked), 1)
BOOKS[I(4)] = {"title": "クロ クエスト 4", "pubdate": "20270315", "cover": "https://cover.openbd.jp/4.jpg"}
moved = V.openbd_records([I(4)], now=T0 + 14 * DAY)
eq("... after it, it is asked again like a record without a date: the day that slipped and the cover that came "
   "are what is served", (len(asked), moved[I(4)]["pubdate"], V.openbd_covers()[I(4)]),
   (2, "20270315", "https://cover.openbd.jp/4.jpg"))
V.openbd_records([I(4)], now=T0 + 28 * DAY)                               # 2027-02-12: still ahead
V.openbd_records([I(4)], now=T0 + 70 * DAY)                               # 2027-03-26: the book is out
eq("... and again, until it is asked after its day", len(asked), 4)
V.openbd_records([I(4)], now=T0 + 4000 * DAY)
eq("... from then on it is final", len(asked), 4)
new_store()
BOOKS[I(5)] = {"title": "クロ クエスト 5", "pubdate": "2027-01"}
V.openbd_records([I(5)], now=T0)
V.openbd_records([I(5)], now=T0 + 20 * DAY)                               # 2027-02-04
V.openbd_records([I(5)], now=T0 + 4000 * DAY)
eq("a date that names only the month is past once the month is over: asked once more, in February, then final",
   len(asked), 2)

# ---- a registry that stops answering is not asked 760 times --------------------------------------------------
new_store()
V._fetch = down
many = [I(n) for n in range(1, 41)]
failed, stats = [], {}
V.openbd_records(many, size=2, failed=failed, now=T0, stats=stats)
eq("three requests in a row without an answer and the call stops asking: 3 requests for 20 blocks, and no "
   "second round", (len(asked), stats["requests"], stats["stopped"]), (3, 3, True))
eq("... what it did not get to is unanswered like what it asked", (failed, stats["unanswered"]), (many, 40))
new_store()
BOOKS.update({I(n): None for n in range(4, 13)})
turn = [0]
def stutter(url, interval=0.35, retries=3, fresh=False, cache=True):
    turn[0] += 1
    if turn[0] % 3:
        asked.append(["timed out"])
        return {"_error": "timed out"}
    return registry(url)
V._fetch = stutter
stats = {}
V.openbd_records([I(n) for n in range(1, 13)], size=2, now=T0, stats=stats)
eq("a registry that answers now and then is asked to the end (never three in a row), and once more for what "
   "got no answer", (stats["requests"], stats["stopped"], stats["unanswered"]), (10, False, 6))

# ---- the answers cached before 2026-12-08 are taken over, once -----------------------------------------------
def block(name, records, age, now=T0):
    """A request block as it was cached until then: the registry's whole answer under the request's address,
    `age` days before `now`."""
    path = os.path.join(V.CACHE, name + ".json")
    with open(path, "w", encoding="utf8") as f:
        json.dump([r if r is None else {"summary": r, "onix": {"long": "x"}} for r in records], f, ensure_ascii=False)
    os.utime(path, (now - age * DAY, now - age * DAY))

def book(n, **more):
    return dict(BOOKS[I(n)], isbn=I(n), **more)

new_store()
block("old-a", [book(1, title="クロ クエスト 1 (old)"), book(2), None], age=40)
block("old-b", [book(1)], age=10)
with open(os.path.join(V.CACHE, "open-library.json"), "w") as f:
    json.dump({"ISBN:" + I(1): {"cover": {"large": "x"}}}, f)               # other sources' cache files
with open(os.path.join(V.CACHE, "broken.json"), "w") as f:
    f.write("{not json")
block("old-c", [{"title": "no isbn field", "pubdate": "2014"}, {"isbn": "978-4-00-000001-1", "pubdate": "2014"}], age=5)
taken = V.openbd_records(ALL, now=T0)
eq("a cache that already holds a dated record is not asked for it again; the record without a date (its block "
   "is 40 days old) and the ISBN no block names are asked", asked, [[I(2), I(3)]])
eq("... the newest block's record is the one kept, under the time that block was fetched",
   (taken[I(1)]["title"], sqlite3.connect(os.path.join(V.CACHE, "openbd.sqlite")).execute(
       "SELECT asked FROM entry WHERE isbn=?", (I(1),)).fetchone()[0]), ("クロ クエスト 1", T0 - 10 * DAY))
BOOKS[I(7)] = {"title": "クロ クエスト 7", "pubdate": "2015-01"}
block("late", [book(7)], age=1)
V.openbd_records([I(7)], now=T0)
eq("it happens once: a block that appears afterwards is not read (nothing writes them any more)", asked[1:], [[I(7)]])

new_store()
BOOKS[I(2)] = {"title": "クロ クエスト 2", "pubdate": ""}
block("recent", [book(2)], age=5)
V.openbd_records([I(2)], now=T0)
eq("a record taken over is asked again by the store's own rule: undated and five days old, not yet", asked, [])
V.openbd_records([I(2)], now=T0 + 9 * DAY)
eq("... fourteen days after its block was fetched, yes", asked, [[I(2)]])
new_store()
BOOKS[I(6)] = {"title": "クロ クエスト 6", "pubdate": "20270120"}
block("planned", [book(6)], age=40)                                          # fetched 2026-12-06 for a book of 2027-01-20
V.openbd_records([I(6)], now=T0 + 10 * DAY)                                  # 2027-01-25: its day has passed
eq("... and a record its block fetched before the book's day is asked again, although the day has passed since",
   asked, [[I(6)]])

new_store()
store = sqlite3.connect(os.path.join(V.CACHE, "openbd.sqlite"))              # a store made before this was built
store.execute("CREATE TABLE entry (isbn TEXT PRIMARY KEY, asked REAL NOT NULL, summary TEXT)")
store.execute("INSERT INTO entry VALUES (?,?,?)", (I(1), T0 - DAY, json.dumps(book(1, title="クロ クエスト 1 (asked yesterday)"))))
store.commit()
store.close()
block("older", [book(1, title="クロ クエスト 1 (old)"), book(0) if I(0) in BOOKS else {"isbn": I(0), "title": "クロ クエスト 0", "pubdate": "2013-12"}], age=40)
got = V.openbd_records([I(0), I(1)], now=T0)
eq("a store that exists already takes the blocks over too, and keeps its own answer where that is the newer one",
   (asked, got[I(1)]["title"], got[I(0)]["title"]), ([], "クロ クエスト 1 (asked yesterday)", "クロ クエスト 0"))

# ---- the shape of a call ------------------------------------------------------------------------------------
new_store()
BOOKS.update({I(n): None for n in range(4, 6)})
V.openbd_records([I(n) for n in range(1, 6)], size=2, now=T0)
eq("requests of the size given", [len(x) for x in asked], [2, 2, 1])

new_store()
stats = {}
V.openbd_records([I(1), I(1), I(2), I(3)], now=T0, stats=stats)
eq("an ISBN named twice is asked once", asked, [ALL])
eq("the caller can have the tally of a call", stats,
   {"isbns": 3, "asked": 3, "requests": 1, "unanswered": 0, "stopped": False})
stats = {}
V.openbd_records(ALL, now=T0 + DAY, stats=stats)
eq("... also of a call that asked nothing", stats,
   {"isbns": 3, "asked": 0, "requests": 0, "unanswered": 0, "stopped": False})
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
