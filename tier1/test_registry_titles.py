"""The Japanese registry's title for an ISBN two editions share (tier1/enrich.py, tier1/verify.py).

    python3 tier1/test_registry_titles.py
"""
import json, os, sqlite3, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import verify as V
import enrich as E

FAILS = []
def eq(name, got, want):
    ok = got == want
    print("  %s %s" % ("ok  " if ok else "FAIL", name) + ("" if ok else "  got=%r want=%r" % (got, want)))
    if not ok:
        FAILS.append(name)

BOOKS = {"9784000000017": {"title": "カンテラ港 1", "series": "ランタン文庫", "pubdate": "20140317"},
         "9784000000024": {"title": "カンテラ港 2", "series": "", "pubdate": "2014-07"},
         "9784000000031": {"title": "カンテラ港 3", "pubdate": ""},                    # in the registry, undated
         "9784000000048": None}                                                        # not in the registry
asked = []
def fake_fetch(url, interval=0.35, retries=3, fresh=False, cache=True):
    asked.append(url)
    return [({"summary": dict(BOOKS[i], isbn=i)} if BOOKS.get(i) else None) for i in url.split("isbn=")[1].split(",")]
V._fetch = fake_fetch
def empty_cache():
    """A cache with no answer of the registry's in it (they are kept by ISBN: tier1/test_registry_store.py)."""
    V.CACHE = tempfile.mkdtemp(prefix="registry-titles-")
    del asked[:]
empty_cache()

isbns = sorted(BOOKS)
eq("openbd_records: the summary of every ISBN the registry holds",
   {i: (s.get("title"), s.get("series")) for i, s in V.openbd_records(isbns).items()},
   {"9784000000017": ("カンテラ港 1", "ランタン文庫"), "9784000000024": ("カンテラ港 2", ""), "9784000000031": ("カンテラ港 3", None)})
eq("openbd_records: one request for the batch, the same address openbd_batch always asked",
   asked, ["https://api.openbd.jp/v1/get?isbn=" + ",".join(isbns)])
del asked[:]
eq("openbd_batch: the dates, as before", V.openbd_batch(isbns), {"9784000000017": "2014-03-17", "9784000000024": "2014-07"})
eq("openbd_batch: no request this time, the answers are kept", asked, [])
empty_cache()
V.openbd_records(isbns, size=3)
eq("openbd_records: batches of the size given", [u.count(",") + 1 for u in asked], [3, 1])
empty_cache()
V._fetch = lambda url, interval=0.35, retries=3, fresh=False, cache=True: {"_error": "offline"}
eq("openbd_records: a failed request gives nothing, without raising", V.openbd_records(isbns), {})
V._fetch = fake_fetch

def catalogue():
    db = sqlite3.connect(":memory:")
    db.executescript(open(os.path.join(os.path.dirname(HERE), "schema", "schema.sql"), encoding="utf8").read())
    for wid in ("w_a", "w_b"):
        db.execute("INSERT INTO work(id,primary_title,created_at,updated_at) VALUES(?,?,'x','x')", (wid, wid))
    for rid, wid, market in (("rl_a", "w_a", "JP"), ("rl_b", "w_b", "JP"), ("rl_fr", "w_a", "FR")):
        db.execute("INSERT INTO release_line(id,work_id,medium,market,language,created_at,updated_at) VALUES(?,?,'manga',?,?,'x','x')",
                   (rid, wid, market, market.lower()))
    rows = [("rl_a", 1, "9784000000017"), ("rl_a", 2, "9784000000024"), ("rl_a", 3, "9784000000031"), ("rl_a", 4, "9784000000048"),
            ("rl_b", 1, "9784000000017"), ("rl_b", 3, "9784000000031"), ("rl_b", 4, "9784000000048"),   # another work's line shares 1, 3 and 4
            ("rl_fr", 2, "9784000000024")]                                                           # a French row with volume 2's Japanese ISBN
    for rid, n, isbn in rows:
        db.execute("INSERT INTO volume(id,release_line_id,number,isbn13,created_at,updated_at) VALUES(?,?,?,?,'x','x')",
                   ("v_%s_%d" % (rid, n), rid, str(n), isbn))
    return db

db = catalogue()
empty_cache()
n, ins = E.enrich_openbd(db)
titles = lambda: sorted((vid, json.loads(val), src, lic, url) for vid, val, src, lic, url in db.execute(
    "SELECT entity_id, value, source, licence, source_url FROM claim WHERE field='registry_title'"))
eq("enrich_openbd: the registry's title and series, on each Japanese volume whose ISBN sits on more than one line",
   titles(),
   [("v_rl_a_1", ["カンテラ港 1", "ランタン文庫"], "openbd", "noncommercial", "https://api.openbd.jp/v1/get?isbn=9784000000017"),
    ("v_rl_a_2", ["カンテラ港 2", ""], "openbd", "noncommercial", "https://api.openbd.jp/v1/get?isbn=9784000000024"),
    ("v_rl_a_3", ["カンテラ港 3", ""], "openbd", "noncommercial", "https://api.openbd.jp/v1/get?isbn=9784000000031"),
    ("v_rl_b_1", ["カンテラ港 1", "ランタン文庫"], "openbd", "noncommercial", "https://api.openbd.jp/v1/get?isbn=9784000000017"),
    ("v_rl_b_3", ["カンテラ港 3", ""], "openbd", "noncommercial", "https://api.openbd.jp/v1/get?isbn=9784000000031")])
eq("enrich_openbd: the dates as before (a title without a date gives none)",
   sorted(db.execute("SELECT entity_id, value FROM claim WHERE field='release_date' AND source='openbd'").fetchall()),
   [("v_rl_a_1", "2014-03-17"), ("v_rl_a_2", "2014-07"), ("v_rl_b_1", "2014-03-17")])
eq("enrich_openbd: one request, every Japanese ISBN once", asked, ["https://api.openbd.jp/v1/get?isbn=" + ",".join(isbns)])
eq("enrich_openbd: its tally counts the dates, as before", (n, ins), (7, 3))
before = titles()
E.enrich_openbd(db)
eq("enrich_openbd: a second pass keeps them", titles(), before)

db = catalogue()
db.execute("DELETE FROM volume WHERE release_line_id IN ('rl_b', 'rl_fr')")
E.enrich_openbd(db)
eq("enrich_openbd: no title is kept for an ISBN only one line carries", titles(), [])

# ---- what the build log says about the registry --------------------------------------------------------------
import contextlib, io
def said(fetch):
    empty_cache()
    V._fetch = fetch
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        E.enrich_openbd(catalogue())
    V._fetch = fake_fetch
    return out.getvalue()
eq("enrich_openbd: says how much it asked", "registry: 4 ISBNs, 4 asked in 1 request(s)" in said(fake_fetch), True)
silent = said(lambda url, interval=0.35, retries=3, fresh=False, cache=True: {"_error": "offline"})
eq("enrich_openbd: an ISBN the registry never answered about is said out loud, not skipped in silence",
   "4 got no answer: 4 have none kept (asked again by the next build)" in silent, True)
eq("enrich_openbd: ... and as a warning on the run's page", "::warning::" in silent and "::warning::" not in said(fake_fetch), True)
# some were answered before, some never: the line says both (it used to name only the one kind)
empty_cache()
V._fetch = fake_fetch
with contextlib.redirect_stdout(io.StringIO()):
    V.openbd_records(["9784000000031"], now=V.time.time() - 30 * 86400)     # held, not dated: asked again by now
V._fetch = lambda url, interval=0.35, retries=3, fresh=False, cache=True: {"_error": "offline"}
out = io.StringIO()
with contextlib.redirect_stdout(out):
    E.enrich_openbd(catalogue())
V._fetch = fake_fetch
eq("enrich_openbd: answered before and never answered are both counted",
   [l.strip() for l in out.getvalue().splitlines() if l.strip().startswith("registry:")],
   ["registry: 4 ISBNs, 4 asked in 2 request(s); 4 got no answer: 3 have none kept (asked again by the next build), "
    "1 served by the last answer it got"])

print("\n%d FAILED: %s" % (len(FAILS), FAILS) if FAILS else "\nall registry title tests passed")
sys.exit(1 if FAILS else 0)
