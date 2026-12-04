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
    eq("a real article is no redirect stub", by["List of Alpha chapters"]["stub"], False)

with tempfile.TemporaryDirectory() as cache:
    put_page(cache, "en", "Old Name", "#REDIRECT [[New Name]]\n{{R from move}}", 1)
    put_page(cache, "de", "Alter Name", "#WEITERLEITUNG [[Neuer Name]]", 1)
    put_page(cache, "fr", "Ancien", "#REDIRECTION [[Nouveau]]", 1)
    stubs = {p["title"]: p["stub"] for p in R.cached_pages(cache)[0]}
    eq("a cached redirect stub is flagged (en, de, fr)", stubs, {"Old Name": True, "Alter Name": True, "Ancien": True})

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
    redirects = []
    if "Moved_Away" in titles:              # renamed on Wikipedia: the old title now redirects
        out = [o for o in out if o["title"] != "Moved Away"] + [{"title": "Its New Name", "revisions": [{"timestamp": iso(2)}]}]
        redirects = [{"from": "Moved Away", "to": "Its New Name"}]
    return {"query": {"normalized": norm, "redirects": redirects, "pages": out}}


titles = [f"T{i}" for i in range(117)] + ["Under_score", "Gone", "Moved_Away"]
revs = R.latest_revisions("en", titles, get=fake_get)
eq("120 titles take 3 calls", len(calls), 3)
eq("every call is forced (never served from the cache)", all(c[2] for c in calls), True)
eq("the revision query asks for timestamps", (calls[0][1]["prop"], calls[0][1]["rvprop"]), ("revisions", "timestamp"))
eq("the revision query follows redirects", all(c[1].get("redirects") == "1" for c in calls), True)
eq("a normalized title maps back to the requested one", "Under_score" in revs, True)
eq("a missing page is left out", "Gone" in revs, False)
eq("117 + 1 + 1 titles have a revision", len(revs), 119)
eq("an unmoved page has no move", revs["T0"][1], None)
eq("a renamed page maps back to its old title, with the new title and the new page's revision",
   (revs["Moved_Away"][1], revs["Moved_Away"][0][:10]), ("Its New Name", iso(2)[:10]))

# plan: changed = revision later than the cache file; ongoing first, then oldest; capped
now = time.time()
P = lambda t, ongoing, age, stub=False: {"lang": "en", "title": t, "path": t, "ongoing": ongoing, "stub": stub,
                                          "mtime": now - age * 86400}
pages = [P("old-done", False, 90), P("new-ongoing", True, 20), P("old-ongoing", True, 60),
         P("unchanged", True, 5), P("no-rev", True, 99)]
revs = {("en", "old-done"): (iso(30), None), ("en", "new-ongoing"): (iso(10), None), ("en", "old-ongoing"): (iso(1), None),
        ("en", "unchanged"): (iso(30), None)}
todo, changed = R.plan(pages, revs, budget=2)
eq("changed counts pages edited after their cache file", changed, 3)
eq("ongoing first, oldest first, capped at the budget", [p["title"] for p in todo], ["old-ongoing", "new-ongoing"])
todo, _ = R.plan(pages, revs, budget=10)
eq("the rest follows, a page with no revision never", [p["title"] for p in todo], ["old-ongoing", "new-ongoing", "old-done"])
todo, changed = R.plan(pages + [P("stub-unchanged", False, 1, stub=True)], {**revs, ("en", "stub-unchanged"): (iso(30), "Target")}, budget=2)
eq("a cached redirect stub is re-fetched first, edited or not, inside the budget", [p["title"] for p in todo], ["stub-unchanged", "old-ongoing"])
todo, changed = R.plan(pages, revs, budget=10, hold={("en", "old-ongoing")})
eq("a held article is never re-fetched, and not counted as due", ([p["title"] for p in todo], changed), (["new-ongoing", "old-done"], 2))

with tempfile.TemporaryDirectory() as d:
    hp = os.path.join(d, "hold.tsv")
    with open(hp, "w", encoding="utf8") as f:
        f.write("# lang\ttitle\twhy\nen\tLife (manga)\tLife 2 split off to its own article\n\nfr\tListe des chapitres de X\tarcs split off\n")
    eq("the hold file reads (lang, title) pairs, comments and blank lines skipped", R.read_hold(hp),
       {("en", "Life (manga)"), ("fr", "Liste des chapitres de X")})
    eq("a missing hold file holds nothing", R.read_hold(os.path.join(d, "none.tsv")), set())
eq("the shipped hold file names a reason for every article", all(len(l.rstrip("\n").split("\t")) == 3 and l.split("\t")[2].strip()
   for l in open(R.HOLD_FILE, encoding="utf8") if l.strip() and not l.startswith("#")), True)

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

# main with a budget: no discovery request; a renamed page keeps its old key and takes the new page's text
with tempfile.TemporaryDirectory() as cache:
    old_cache, WV.CACHE = WV.CACHE, cache
    try:
        put_page(cache, "en", "Plain", "vol 1 2020", 90)
        put_page(cache, "en", "Renamed", "vol 1 2019", 90)
        put_page(cache, "en", "Stubbed", "#REDIRECT [[Stub Target]]", 0)
        put_page(cache, "en", "Broken", "vol 1 2018", 90)
        asked = []

        def main_get(lang, params, force=False):
            asked.append(dict(params))
            if params.get("list") == "embeddedin":
                raise AssertionError("discovery must not be re-fetched this round")
            if params["action"] == "query":
                ts = iso(1)
                return {"query": {"redirects": [{"from": "Renamed", "to": "Renamed Now"}, {"from": "Broken", "to": "Nowhere"}],
                                  "pages": [{"title": "Plain", "revisions": [{"timestamp": ts}]},
                                            {"title": "Renamed Now", "revisions": [{"timestamp": ts}]},
                                            {"title": "Nowhere", "revisions": [{"timestamp": ts}]},
                                            {"title": "Stubbed", "revisions": [{"timestamp": iso(30)}]}]}}
            page, follow = params["page"], params.get("redirects") == "1"
            if page == "Plain" and not follow:      # the real _get writes its own cache file
                d = {"parse": {"title": "Plain", "pageid": 1, "wikitext": "vol 1 2020 vol 2 2026"}}
                json.dump(d, open(WV.cache_path(lang, params), "w"))
                return d
            if page == "Renamed" and follow:
                return {"parse": {"title": "Renamed Now", "pageid": 2, "wikitext": "vol 1 2019 vol 2 2026"}}
            if page == "Stubbed" and follow:
                return {"parse": {"title": "Stub Target", "pageid": 3, "wikitext": "vol 1 2024 vol 2 2025"}}
            if page == "Broken" and follow:
                return {"error": {"code": "missingtitle"}}
            raise AssertionError(f"unexpected request {params}")

        os.environ["WIKI_REFRESH_BUDGET"] = "10"
        summary = R.main(get=main_get)
        read = lambda t: json.load(open(WV.cache_path("en", {"action": "parse", "page": t, "prop": "wikitext"}, cache)))["parse"]
        eq("discovery is not re-fetched", any(a.get("list") == "embeddedin" for a in asked), False)
        eq("an edited page is re-fetched in place", read("Plain")["wikitext"], "vol 1 2020 vol 2 2026")
        eq("a renamed page keeps its old key and title, with the new page's text",
           (read("Renamed")["title"], read("Renamed")["wikitext"]), ("Renamed", "vol 1 2019 vol 2 2026"))
        eq("a cached redirect stub heals under its old title", (read("Stubbed")["title"], read("Stubbed")["wikitext"]),
           ("Stubbed", "vol 1 2024 vol 2 2025"))
        eq("a follow that fails keeps the old copy", read("Broken")["wikitext"], "vol 1 2018")
        eq("the summary counts the followed moves", (summary["refetched"], summary["moved"]), (3, 2))
    finally:
        WV.CACHE = old_cache
        os.environ.pop("WIKI_REFRESH_BUDGET", None)

# no budget = no network
os.environ.pop("WIKI_REFRESH_BUDGET", None)
calls.clear()
eq("without WIKI_REFRESH_BUDGET the refresh does nothing", R.main(get=fake_get), "skipped")
eq("and asks for nothing", calls, [])

print("FAILED: " + ", ".join(FAILS) if FAILS else "all ok")
sys.exit(1 if FAILS else 0)
