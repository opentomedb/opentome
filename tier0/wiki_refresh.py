"""Stage 0: bring the cached Wikipedia articles up to date, politely. Run: python3 tier0/wiki_refresh.py

The Wikipedia cache has no expiry (a rebuild must be reproducible offline), so without this stage the
catalogue reads the articles as they were when first fetched, forever. This stage:
  1. re-fetches the discovery lists (every article using the volume-list template, en + fr), so new list
     articles are found;
  2. asks Wikipedia for the latest revision time of every cached article (50 titles a call);
  3. re-fetches the articles edited since they were cached, ongoing ones first (the cached text names a
     year >= this year - 2), then the longest-cached, at most WIKI_REFRESH_BUDGET of them. The rest wait
     for the next run: they are still edited-since-cached and still the oldest.
Active only when WIKI_REFRESH_BUDGET > 0 (CI sets it); unset, it asks for nothing. A network failure
leaves the build on the cache (warning, exit 0). Serial and throttled through _get (>= 1.1 s a call).
"""
import calendar, glob, json, os, re, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import wikipedia_volumes as WV

LANGS = ("en", "fr", "de")
BATCH = 50
_REF = re.compile(r"<ref[^>/]*>.*?</ref>|<ref[^>]*/>", re.S | re.I)
_YEAR = re.compile(r"\b(?:19|20)\d\d\b")


def _parse_params(title):
    return {"action": "parse", "page": title, "prop": "wikitext"}


def _ongoing(text):
    """A year >= this year - 2 outside the references (an access-date is no release)."""
    years = [int(y) for y in _YEAR.findall(_REF.sub(" ", text or ""))]
    return bool(years) and max(years) >= time.gmtime().tm_year - 2


def cached_pages(cache=None):
    """The cached article responses: [{lang, title, path, mtime, ongoing}], and how many parse responses
    did not sit under their own (lang, title) cache key (skipped)."""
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
                      "ongoing": _ongoing(parse.get("wikitext"))})
    return pages, skipped


def latest_revisions(lang, titles, get=None):
    """{requested title: ISO timestamp of its latest revision}; missing pages left out. Never cached."""
    get = get or WV._get
    out = {}
    for i in range(0, len(titles), BATCH):
        chunk = titles[i:i + BATCH]
        q = get(lang, {"action": "query", "prop": "revisions", "rvprop": "timestamp",
                       "titles": "|".join(chunk)}, force=True).get("query", {})
        back = {n["to"]: n["from"] for n in q.get("normalized", [])}
        for p in q.get("pages", []):
            revs = p.get("revisions")
            if p.get("missing") or not revs:
                continue
            out[back.get(p["title"], p["title"])] = revs[0]["timestamp"]
    return out


def _epoch(ts):
    return calendar.timegm(time.strptime(ts, "%Y-%m-%dT%H:%M:%SZ"))


def plan(pages, revs, budget):
    """(the pages to re-fetch now, how many were edited since cached). revs: {(lang, title): ISO time}."""
    changed = [p for p in pages
               if (p["lang"], p["title"]) in revs and _epoch(revs[(p["lang"], p["title"])]) > p["mtime"]]
    changed.sort(key=lambda p: (not p["ongoing"], p["mtime"]))
    return changed[:budget], len(changed)


def main(get=None):
    budget = int(os.environ.get("WIKI_REFRESH_BUDGET", "0") or 0)
    if budget <= 0:
        print("   wikipedia refresh: skipped (WIKI_REFRESH_BUDGET unset)")
        return "skipped"
    get = get or WV._get
    summary = {"pages": 0, "changed": 0, "refetched": 0, "deferred": 0, "skipped": 0, "new_articles": 0}
    try:
        import build_corpus
        before = {l: set(build_corpus.corpus(l)) for l in ("en", "fr")}
        for l in ("en", "fr"):
            summary["new_articles"] += len(set(build_corpus.corpus(l, force=True)) - before[l])
        pages, summary["skipped"] = cached_pages()
        summary["pages"] = len(pages)
        revs = {}
        for l in LANGS:
            for t, ts in latest_revisions(l, [p["title"] for p in pages if p["lang"] == l], get).items():
                revs[(l, t)] = ts
        todo, summary["changed"] = plan(pages, revs, budget)
        for p in todo:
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
