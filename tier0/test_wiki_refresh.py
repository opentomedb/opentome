"""Unit tests for tier0/wiki_refresh.py and _get(force=True). Run: python3 tier0/test_wiki_refresh.py

No network: the fetch is a fake, the cache a temp directory.
"""
import io, json, os, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import wikipedia_volumes as WV
import wiki_refresh as R

FAILS = []


def eq(label, got, want):
    ok = got == want
    print(("  ok   " if ok else "  FAIL ") + label + ("" if ok else f"  got={got!r} want={want!r}"))
    if not ok:
        FAILS.append(label)


def put_page(cache, lang, title, text, age_days):
    path = WV.cache_path(lang, {"action": "parse", "page": title, "prop": "wikitext"}, cache)
    with open(path, "w", encoding="utf8") as f:
        json.dump({"parse": {"title": title, "pageid": 1, "wikitext": text}}, f)
    t = time.time() - age_days * 86400
    os.utime(path, (t, t))
    return path


def iso(days_ago):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - days_ago * 86400))


THIS_YEAR = time.gmtime().tm_year

with tempfile.TemporaryDirectory() as cache:
    a = put_page(cache, "en", "List of Alpha chapters", f"vol 1 {THIS_YEAR - 1}", 90)
    b = put_page(cache, "fr", "Liste des chapitres de Bêta", "tome 1 2009", 80)
    put_page(cache, "de", "Gamma", "Band 1 2015", 10)
    with open(os.path.join(cache, "0" * 32 + ".json"), "w") as f:       # a parse response under a foreign key
        json.dump({"parse": {"title": "Stray", "wikitext": "x"}}, f)
    with open(os.path.join(cache, "1" * 32 + ".json"), "w") as f:       # not a parse response (a DNB / query cache)
        json.dump({"query": {"pages": []}}, f)

    pages, skipped = R.cached_pages(cache)
    eq("cached_pages finds the three articles by their own cache key",
       sorted((p["lang"], p["title"]) for p in pages),
       [("de", "Gamma"), ("en", "List of Alpha chapters"), ("fr", "Liste des chapitres de Bêta")])
    eq("a parse response under a foreign key is skipped and counted", skipped, 1)
    by = {p["title"]: p for p in pages}
    eq("ongoing = the cached text names a year >= this year - 2", by["List of Alpha chapters"]["ongoing"], True)
    eq("an old-only text is not ongoing", by["Liste des chapitres de Bêta"]["ongoing"], False)

# latest_revisions: 50 titles a call, normalized titles mapped back, missing pages left out
calls = []


def fake_get(lang, params, force=False):
    calls.append((lang, params, force))
    titles = params["titles"].split("|")
    out = []
    for t in titles:
        if t == "Gone":
            out.append({"title": t, "missing": True})
        else:
            out.append({"title": t.replace("_", " "), "revisions": [{"timestamp": iso(1)}]})
    norm = [{"from": t, "to": t.replace("_", " ")} for t in titles if "_" in t]
    return {"query": {"normalized": norm, "pages": out}}


titles = [f"T{i}" for i in range(118)] + ["Under_score", "Gone"]
revs = R.latest_revisions("en", titles, get=fake_get)
eq("120 titles take 3 calls", len(calls), 3)
eq("every call is forced (never served from the cache)", all(c[2] for c in calls), True)
eq("the revision query asks for timestamps", (calls[0][1]["prop"], calls[0][1]["rvprop"]), ("revisions", "timestamp"))
eq("a normalized title maps back to the requested one", "Under_score" in revs, True)
eq("a missing page is left out", "Gone" in revs, False)
eq("118 + 1 titles have a revision", len(revs), 119)

# plan: changed = revision later than the cache file; ongoing first, then oldest; capped
now = time.time()
P = lambda t, ongoing, age: {"lang": "en", "title": t, "path": t, "ongoing": ongoing, "mtime": now - age * 86400}
pages = [P("old-done", False, 90), P("new-ongoing", True, 20), P("old-ongoing", True, 60),
         P("unchanged", True, 5), P("no-rev", True, 99)]
revs = {("en", "old-done"): iso(30), ("en", "new-ongoing"): iso(10), ("en", "old-ongoing"): iso(1),
        ("en", "unchanged"): iso(30)}
todo, changed = R.plan(pages, revs, budget=2)
eq("changed counts pages edited after their cache file", changed, 3)
eq("ongoing first, oldest first, capped at the budget", [p["title"] for p in todo], ["old-ongoing", "new-ongoing"])
todo, _ = R.plan(pages, revs, budget=10)
eq("the rest follows, a page with no revision never", [p["title"] for p in todo], ["old-ongoing", "new-ongoing", "old-done"])

# _get(force=True) re-fetches a cached response and overwrites it
with tempfile.TemporaryDirectory() as cache:
    old_cache, old_open, old_last = WV.CACHE, WV.urllib.request.urlopen, WV._last[0]
    WV.CACHE = cache
    served = []

    class Resp(io.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def fake_open(req, timeout=None):
        served.append(req.full_url)
        return Resp(json.dumps({"n": len(served)}).encode())

    WV.urllib.request.urlopen = fake_open
    WV.MIN_INTERVAL, old_interval = 0, WV.MIN_INTERVAL
    try:
        p = {"action": "parse", "page": "X", "prop": "wikitext"}
        eq("first call fetches", WV._get("en", p), {"n": 1})
        eq("second call is served from the cache", WV._get("en", p), {"n": 1})
        eq("force re-fetches", WV._get("en", p, force=True), {"n": 2})
        eq("and the cache now holds the new response", WV._get("en", p), {"n": 2})
    finally:
        WV.CACHE, WV.urllib.request.urlopen, WV.MIN_INTERVAL = old_cache, old_open, old_interval
        WV._last[0] = old_last

# no budget = no network
os.environ.pop("WIKI_REFRESH_BUDGET", None)
calls.clear()
eq("without WIKI_REFRESH_BUDGET the refresh does nothing", R.main(get=fake_get), "skipped")
eq("and asks for nothing", calls, [])

print("FAILED: " + ", ".join(FAILS) if FAILS else "all ok")
sys.exit(1 if FAILS else 0)
