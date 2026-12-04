"""Stage 0: bring the cached Wikipedia articles up to date, politely. Run: python3 tier0/wiki_refresh.py

The Wikipedia cache has no expiry (a rebuild must be reproducible offline), so without this stage the
catalogue reads the articles as they were when first fetched, forever. This stage:
  1. asks Wikipedia for the latest revision time of every cached article (50 titles a call, redirects
     followed: an article renamed since it was cached reports its new page's revision);
  2. re-fetches the articles edited since they were cached, ongoing ones first (the cached text names a
     year >= this year - 2), then the longest-cached, at most WIKI_REFRESH_BUDGET of them. The rest wait
     for the next run: they are still edited-since-cached and still the oldest.
  A renamed article keeps its old cache key and title and takes the new page's text (the work's id hashes
  the old title; the discovery list still names it). A cached redirect stub -- the text of a renamed page
  re-fetched under its old title -- is always re-fetched first, following the redirect.
  Not done here (2026-12-04): re-fetching the discovery lists. New list articles joining existing works
  re-key them (the union root moves) and a renamed article would arrive as a new work; that needs its own
  id-stability rule first. build_corpus.corpus(force=True) stays for that round.
Active only when WIKI_REFRESH_BUDGET > 0 (CI sets it); unset, it asks for nothing. A network failure
leaves the build on the cache (warning, exit 0). Serial and throttled through _get (>= 1.1 s a call).
"""
import calendar, glob, json, os, re, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import wikipedia_volumes as WV

LANGS = ("en", "fr", "de")
BATCH = 50
# Articles never re-fetched, each with its reason (lang<TAB>title<TAB>why): a refresh that would break a
# published line -- mostly a section Wikipedia split off into a new article that discovery does not read yet.
HOLD_FILE = os.path.join(HERE, "wiki_refresh_hold.tsv")
_REF = re.compile(r"<ref[^>/]*>.*?</ref>|<ref[^>]*/>", re.S | re.I)
_YEAR = re.compile(r"\b(?:19|20)\d\d\b")
_STUB = re.compile(r"\s*#\s*(?:REDIRECT|WEITERLEITUNG|REDIRECTION)\b", re.I)


def _parse_params(title):
    return {"action": "parse", "page": title, "prop": "wikitext"}


def _ongoing(text):
    """A year >= this year - 2 outside the references (an access-date is no release)."""
    years = [int(y) for y in _YEAR.findall(_REF.sub(" ", text or ""))]
    return bool(years) and max(years) >= time.gmtime().tm_year - 2


def _is_stub(text):
    return bool(_STUB.match(text or ""))


def cached_pages(cache=None):
    """The cached article responses: [{lang, title, path, mtime, ongoing, stub}], and how many parse
    responses did not sit under their own (lang, title) cache key (skipped)."""
    cache = cache or WV.CACHE
    pages, skipped = [], 0
    for path in glob.glob(os.path.join(cache, "*.json")):
        try:
            with open(path, encoding="utf8") as f:
                if f.read(9) != '{"parse":':
                    continue
                f.seek(0)
                parse = json.load(f)["parse"]
        except (OSError, ValueError, KeyError):
            continue
        title = parse.get("title")
        lang = next((l for l in LANGS if title and WV.cache_path(l, _parse_params(title), cache) == path), None)
        if lang is None:
            skipped += 1
            continue
        pages.append({"lang": lang, "title": title, "path": path, "mtime": os.path.getmtime(path),
                      "ongoing": _ongoing(parse.get("wikitext")), "stub": _is_stub(parse.get("wikitext"))})
    return pages, skipped


def latest_revisions(lang, titles, get=None):
    """{requested title: (ISO timestamp of its latest revision, the title it now redirects to or None)};
    missing pages left out. Redirects are followed, so a renamed page reports its new page. Never cached."""
    get = get or WV._get
    out = {}
    for i in range(0, len(titles), BATCH):
        chunk = titles[i:i + BATCH]
        q = get(lang, {"action": "query", "prop": "revisions", "rvprop": "timestamp", "redirects": "1",
                       "titles": "|".join(chunk)}, force=True).get("query", {})
        norm = {n["to"]: n["from"] for n in q.get("normalized", [])}
        moved = {r["to"]: r["from"] for r in q.get("redirects", [])}
        for p in q.get("pages", []):
            revs = p.get("revisions")
            if p.get("missing") or not revs:
                continue
            src = moved.get(p["title"], p["title"])
            out[norm.get(src, src)] = (revs[0]["timestamp"], p["title"] if p["title"] in moved else None)
    return out


def _epoch(ts):
    return calendar.timegm(time.strptime(ts, "%Y-%m-%dT%H:%M:%SZ"))


def read_hold(path=None):
    """{(lang, title)} from the hold file; comments and blank lines skipped; no file holds nothing."""
    try:
        with open(path or HOLD_FILE, encoding="utf8") as f:
            rows = [l.rstrip("\n").split("\t") for l in f if l.strip() and not l.startswith("#")]
    except FileNotFoundError:
        return set()
    return {(r[0].strip(), r[1].strip()) for r in rows if len(r) >= 2}


def plan(pages, revs, budget, hold=frozenset()):
    """(the pages to re-fetch now, how many need it). revs: {(lang, title): (ISO time, moved_to)}.
    Redirect stubs first (always), then the pages edited since cached: ongoing first, oldest first.
    A held (lang, title) is never re-fetched."""
    pages = [p for p in pages if (p["lang"], p["title"]) not in hold]
    stubs = [p for p in pages if p.get("stub")]
    changed = [p for p in pages
               if not p.get("stub") and (p["lang"], p["title"]) in revs
               and _epoch(revs[(p["lang"], p["title"])][0]) > p["mtime"]]
    changed.sort(key=lambda p: (not p["ongoing"], p["mtime"]))
    todo = stubs + changed
    return todo[:budget], len(todo)


def _follow(page, get):
    """Re-fetch a renamed article through its redirect and store the new page's text under the old
    title's cache key (the old title kept). False, and the old copy kept, when the follow fails."""
    params = _parse_params(page["title"])
    d = get(page["lang"], {**params, "redirects": "1"}, force=True)
    parse = d.get("parse") if isinstance(d, dict) else None
    if not parse or _is_stub(parse.get("wikitext")):
        return False
    path = WV.cache_path(page["lang"], params)
    with open(path + ".part", "w", encoding="utf8") as f:
        json.dump({"parse": {**parse, "title": page["title"]}}, f, ensure_ascii=False)
    os.replace(path + ".part", path)
    return True


def main(get=None):
    budget = int(os.environ.get("WIKI_REFRESH_BUDGET", "0") or 0)
    if budget <= 0:
        print("   wikipedia refresh: skipped (WIKI_REFRESH_BUDGET unset)")
        return "skipped"
    get = get or WV._get
    summary = {"pages": 0, "changed": 0, "refetched": 0, "moved": 0, "deferred": 0, "skipped": 0, "held": 0}
    try:
        pages, summary["skipped"] = cached_pages()
        summary["pages"] = len(pages)
        revs = {}
        for l in LANGS:
            for t, ts in latest_revisions(l, [p["title"] for p in pages if p["lang"] == l], get).items():
                revs[(l, t)] = ts
        hold = read_hold()
        summary["held"] = sum(1 for p in pages if (p["lang"], p["title"]) in hold)
        todo, summary["changed"] = plan(pages, revs, budget, hold)
        for p in todo:
            moved_to = revs.get((p["lang"], p["title"]), (None, None))[1]
            if p.get("stub") or moved_to:
                if _follow(p, get):
                    summary["moved"] += 1
                    summary["refetched"] += 1
                continue
            get(p["lang"], _parse_params(p["title"]), force=True)
            summary["refetched"] += 1
    except Exception as e:      # offline runner, 5xx after retries: the build goes on from the cache
        print(f"::warning::wikipedia refresh stopped early ({type(e).__name__}: {e}); "
              "the rest of the build reads the cache")
    summary["deferred"] = max(0, summary["changed"] - summary["refetched"])
    print("   wikipedia refresh: " + ", ".join(f"{k} {v}" for k, v in summary.items()), flush=True)
    return summary


if __name__ == "__main__":
    main()
