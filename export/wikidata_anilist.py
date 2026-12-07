"""AniList ids from Wikidata's "AniList manga ID" (P8731), under the strict check (stage 8a, after --spread).

    python3 export/wikidata_anilist.py <artifact> <pipeline db> [--dry-run]

Design: docs/superpowers/specs/2026-12-04-catalogue-upkeep-design.md, Part 3 and "Decided 2026-12-06" (the
opentome-upkeep-live debate). Only for a work with no AniList id on any line; only its main lines with no id and
no unbind pin; never replaces an id. A line binds only when every rule in judge() passes.
"""
import argparse
import collections
import csv
import hashlib
import http.client
import json
import os
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import resolve_anilist as RA  # noqa: E402
from resolve_anilist import key, unbind_pins  # noqa: E402,F401  (unbind_pins: tests swap it)

WD_API = "https://www.wikidata.org/w/api.php"
WD_CACHE = os.environ.get("WIKIDATA_CACHE", os.path.join(ROOT, ".cache", "wikidata"))
WD_OFFLINE = os.environ.get("WIKIDATA_OFFLINE", "0") == "1"   # tests: a cache miss is an error, never a request
WD_TTL_DAYS = 28            # an item gains or loses its P8731 now and then; a month-old answer is re-asked
WD_BATCH = 50               # wbgetentities' title limit
MIN_INTERVAL = 1.1          # serial, unhurried, like the Wikipedia client
UA = ("OpenTome/0.1 (open manga/light-novel catalogue; Wikidata P8731 lookups, serial, >=1.1s between requests; "
      "https://github.com/opentomedb/opentome)")
SITES = {"en.wikipedia.org": "enwiki", "fr.wikipedia.org": "frwiki"}
MEDIA_BATCH = 50
_last = [0.0]

FORMAT_OF = {"manga": "MANGA", "manhwa": "MANGA", "manhua": "MANGA", "light_novel": "NOVEL", "novel": "NOVEL"}


# A Wikipedia article's disambiguator naming a medium ("Clover (Clamp manga)", "Babel (2012 manga)", "X (novel
# series)") is not part of the title; an edition's own qualifier ("(Anthologies)", "(English release)") is.
_DISAMBIG = re.compile(r"\s*\((?:[^()]*\s)?(?:manga|novels?|novel series|light novels?|light novel series|comics?|"
                       r"manhwa|manhua|webtoons?|series)\)\s*$", re.I)
# Hepburn long vowels: AniList's romaji writes "Shounen", "Gunjuu"; a macron ("Shōnen", "Gunjū") keyed bare
# would be "shonen". Each title is keyed as written, macrons expanded, and (by key's own fold) plain.
_LONG = str.maketrans({"ō": "ou", "Ō": "Ou", "ū": "uu", "Ū": "Uu", "ô": "ou", "Ô": "Ou", "û": "uu", "Û": "Uu"})


def _keys(title):
    out = set()
    for t in {title, _DISAMBIG.sub("", title)}:
        out |= {key(t), key(t.translate(_LONG))}
    return {k for k in out if k}


def _anilist_titles(m):
    t = m.get("title") or {}
    return set().union(*(_keys(x) for x in [t.get("romaji"), t.get("english"), t.get("native")]
                         + list(m.get("synonyms") or []) if x))


def judge(work, lines, item_ids, media, taken):
    """work: {"id", "titles": [str], "year": int or None}; lines: the work's lines ({"tome_id", "name", "medium",
    "volume_count", "is_main", "anilist_id", "pinned"}); item_ids: the item's P8731 values, deprecated dropped;
    media: AniList's MANGA-type entry for the one id, or None; taken: ids another work carries or claims.
    -> [(tome_id, anilist_id or None, reason)] for each main line without an id, sorted by tome_id. Reasons:
    bound | no-id | several-ids | taken | not-manga | year | pinned | format | title | volumes; unfetched,
    partial and english come from run()."""
    offered = sorted((l for l in lines if l["is_main"] and l["anilist_id"] is None), key=lambda l: l["tome_id"])
    why = None
    if not item_ids:
        why = "no-id"
    elif len(item_ids) > 1:
        why = "several-ids"
    elif item_ids[0] in taken:
        why = "taken"
    elif media is None:
        why = "not-manga"
    else:
        start = (media.get("startDate") or {}).get("year")
        if start is None or work.get("year") is None or abs(start - work["year"]) > 1:
            why = "year"
    if why:
        return [(l["tome_id"], None, why) for l in offered]
    aid, fmt, vols = item_ids[0], media.get("format"), media.get("volumes")
    names = _anilist_titles(media)
    work_keys = set().union(*(_keys(t) for t in work["titles"] if t))
    largest = max((l["volume_count"] or 0 for l in lines if l["is_main"] and FORMAT_OF.get(l["medium"]) == fmt),
                  default=0)
    out = []
    for l in offered:
        if l["pinned"]:
            out.append((l["tome_id"], None, "pinned"))
        elif FORMAT_OF.get(l["medium"]) != fmt:
            out.append((l["tome_id"], None, "format"))
        elif not names & (work_keys | _keys(l["name"] or "")):
            out.append((l["tome_id"], None, "title"))
        elif vols is not None and vols != largest:
            out.append((l["tome_id"], None, "volumes"))
        else:
            out.append((l["tome_id"], aid, "bound"))
    return out


# ---------------------------------------------------------------- Wikidata: the work's article -> its item's P8731

def article(url):
    """(site, title) of an English or French Wikipedia article URL, else None."""
    u = urllib.parse.urlsplit(url or "")
    site = SITES.get(u.netloc)
    if not site or not u.path.startswith("/wiki/"):
        return None
    return site, urllib.parse.unquote(u.path[len("/wiki/"):]).replace("_", " ")


def parse_entities(resp, site, asked):
    """wbgetentities (sites=<site>, titles=..., props=claims|sitelinks) -> {asked title: {"qid", "p8731": [[value,
    rank], ...]}}. A missing page is {"qid": None, "p8731": []}; a title the answer names differently (a redirect)
    is left out -- never guessed."""
    want, out = set(asked), {}
    for qid, ent in (resp.get("entities") or {}).items():
        if "missing" in ent:
            if ent.get("title") in want:
                out[ent["title"]] = {"qid": None, "p8731": []}
            continue
        title = ((ent.get("sitelinks") or {}).get(site) or {}).get("title")
        if title in want:
            vals = [[str(((st.get("mainsnak") or {}).get("datavalue") or {}).get("value")), st.get("rank") or "normal"]
                    for st in (ent.get("claims") or {}).get("P8731", [])]
            out[title] = {"qid": ent.get("id") or qid, "p8731": vals}
    return out


def live_ids(p8731):
    """The item's AniList ids, deprecated statements dropped, as ints."""
    return [int(v) for v, rank in p8731 if rank != "deprecated" and v.isdigit()]


def _wd_path(site, title):
    os.makedirs(WD_CACHE, exist_ok=True)
    return os.path.join(WD_CACHE, "%s-%s.json" % (site, hashlib.sha1(title.encode("utf8")).hexdigest()[:20]))


def _wd_get(site, title, stale=False):
    """The cached answer for (site, title), or None; past WD_TTL_DAYS too when stale (a refresh that failed)."""
    try:
        with open(_wd_path(site, title), encoding="utf8") as f:
            c = json.load(f)
    except (OSError, ValueError):
        return None
    if c.get("title") != title or (not WD_OFFLINE and not stale
                                   and time.time() - c.get("fetched", 0) > WD_TTL_DAYS * 86400):
        return None
    return {"qid": c.get("qid"), "p8731": c.get("p8731") or []}


def _wd_put(site, title, value):
    with open(_wd_path(site, title), "w", encoding="utf8") as f:
        json.dump(dict(value, site=site, title=title, fetched=time.time()), f, ensure_ascii=False)


def _wd_request(site, titles, retries=4):
    return _wd_call({"action": "wbgetentities", "sites": site, "titles": "|".join(titles),
                     "props": "claims|sitelinks", "sitefilter": site, "format": "json"}, retries)


def _wd_call(params, retries=4):
    """One read of the Wikidata API (also tier0/wikidata_names.py's): serial, MIN_INTERVAL apart, a 429 / 503 or a
    dropped connection retried with a doubling wait."""
    q = urllib.parse.urlencode(params)
    # no maxlag: on Wikidata it counts the query service's lag (minutes to hours), refusing every read; it is meant
    # for edits, and these are serial reads, MIN_INTERVAL apart, cached WD_TTL_DAYS (CI 2026-12-06)
    delay = 2.0
    for attempt in range(retries):
        wait = MIN_INTERVAL - (time.time() - _last[0])
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()
        try:
            with urllib.request.urlopen(urllib.request.Request(WD_API + "?" + q, headers={"User-Agent": UA}),
                                        timeout=60) as r:
                d = json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (429, 503) and attempt < retries - 1:
                time.sleep(delay); delay *= 2
                continue
            raise
        except (OSError, http.client.HTTPException):     # a reset, a timeout, a cut-off body: retried like a 429
            if attempt < retries - 1:
                time.sleep(delay); delay *= 2
                continue
            raise
        if d.get("error"):
            raise RuntimeError("Wikidata: %s" % d["error"].get("info"))
        return d
    raise RuntimeError("Wikidata: retries exhausted")


def fetch_items(pairs):
    """{(site, title): {"qid", "p8731"}} for each pair, from the cache or Wikidata (WD_BATCH titles per request);
    -> (found, unfetched pairs). Offline, a miss raises. Unreachable, an expired answer is reused (every answer
    expires together at WD_TTL_DAYS) and only a title never answered stays unfetched (a warning)."""
    found, todo = {}, collections.defaultdict(list)
    for site, title in sorted(set(pairs)):
        c = _wd_get(site, title)
        if c is None:
            todo[site].append(title)
        else:
            found[(site, title)] = c
    missing = [(s, t) for s, ts in todo.items() for t in ts]
    if missing and WD_OFFLINE:
        raise RuntimeError("WIKIDATA_OFFLINE=1 and no cached answer for %s" % missing[:5])
    unfetched, down = set(), [None]

    def give_up(site, chunk):
        for t in chunk:
            old = _wd_get(site, t, stale=True)
            if old is None:
                unfetched.add((site, t))
            else:
                found[(site, t)] = old
    for site, titles in sorted(todo.items()):
        for i in range(0, len(titles), WD_BATCH):
            chunk = titles[i:i + WD_BATCH]
            if down[0]:
                give_up(site, chunk)
                continue
            try:
                got = parse_entities(_wd_request(site, chunk), site, chunk)
            except (OSError, RuntimeError, ValueError, http.client.HTTPException) as e:
                down[0] = e
                give_up(site, chunk)
                continue
            for t in chunk:
                ans = got.get(t, {"qid": None, "p8731": []})    # answered under another name: no item, like a miss
                _wd_put(site, t, ans)
                found[(site, t)] = ans
    if down[0]:
        print("::warning::Wikidata unreachable (%s): expired answers reused; %d title(s) never answered, and while any "
              "is, a line binds only the id the last release gave it" % (down[0], len(unfetched)))
    return found, unfetched


# ---------------------------------------------------------------- AniList: the one id's entry (type MANGA only)

def _media_query():
    return ("query ($ids: [Int]) { Page(perPage: %d) { media(id_in: $ids, type: MANGA) { id type format "
            "title { romaji english native } synonyms startDate { year } volumes } } }" % MEDIA_BATCH)


def _media_get(aid):
    c = RA._cache_get(RA._cache_path("wdmedia", "id", str(aid)))
    return c


def _media_put(aid, media):
    RA._cache_put(RA._cache_path("wdmedia", "id", str(aid)), {"media": media})


def fetch_media(ids):
    """{id: AniList MANGA entry or None (an anime id, or none)} -> (found, unfetched ids); cached per id."""
    found, todo = {}, []
    for aid in sorted(set(ids)):
        c = _media_get(aid)
        if c is None:
            todo.append(aid)
        else:
            found[aid] = c.get("media")
    if todo and RA.OFFLINE:
        raise RA.OfflineMiss(todo)
    unfetched = set()
    for i in range(0, len(todo), MEDIA_BATCH):
        chunk = todo[i:i + MEDIA_BATCH]
        try:
            data = RA._post({"query": _media_query(), "variables": {"ids": chunk}})
            if data.get("errors") and not data.get("data"):
                raise RuntimeError(data["errors"][0].get("message"))
        except (OSError, RuntimeError, ValueError, http.client.HTTPException) as e:
            print("::warning::AniList unreachable (%s): no new AniList ids from Wikidata for %d id(s)" % (e, len(chunk)))
            unfetched |= set(chunk)
            continue
        got = {m["id"]: m for m in (((data.get("data") or {}).get("Page") or {}).get("media") or []) if m}
        if data.get("errors"):
            # a partly failed answer is used for this build only: an entry may carry a field the error nulled, and
            # the cache is permanent; an id it leaves out is unknown, not "no entry"
            found.update((aid, got[aid]) for aid in chunk if aid in got)
            unfetched |= set(chunk) - set(got)
            print("::warning::AniList answered with errors (%s): nothing cached; %d id(s) left for the next build"
                  % (data["errors"][0].get("message"), len(set(chunk) - set(got))))
            continue
        for aid in chunk:
            _media_put(aid, got.get(aid))
            found[aid] = got.get(aid)
    return found, unfetched


# ---------------------------------------------------------------- stage 8a

REPORT_COLS = ("work_id", "tome_id", "language", "medium", "name", "volume_count", "article", "qid", "anilist_id",
               "verdict", "anilist_title", "anilist_format", "anilist_start", "work_year", "anilist_volumes")


def _ro(path):
    return sqlite3.connect("file:%s?mode=ro" % urllib.request.pathname2url(os.path.abspath(path)), uri=True)


def _family(medium):
    """A medium's family as test_artifact's spread rule groups them."""
    if medium in ("novel", "light_novel"):
        return "novel"
    return "comic" if medium in ("manga", "manhwa", "manhua", None) else medium


def english_hold(verdicts, lines):
    """verdicts: [(tome_id, id or None, reason)] after the partial rule; lines: all the work's lines. A non-English
    line keeps its id only if the work has no English line of its medium family, or one of them ends with that id;
    otherwise verdict "english". test_artifact fails the build on the alternative ("non-EN line whose anilist_id
    is not its work's"), and this stage only sees works with no id on any line."""
    lang = {l["tome_id"]: l["language"] for l in lines}
    fam = {l["tome_id"]: _family(l["medium"]) for l in lines}
    en_fams = {fam[l["tome_id"]] for l in lines if l["language"] == "en"}
    en_ids = {(fam[t], a) for t, a, _ in verdicts if a is not None and lang[t] == "en"}
    return [(t, None, "english") if a is not None and lang[t] not in (None, "en") and fam[t] in en_fams
            and (fam[t], a) not in en_ids else (t, a, v) for t, a, v in verdicts]


def run(artifact, pipeline_db, dry_run=False, carry=None):
    """Bind the strict-check passes (only NULL main lines of works with no id on any line), record each line's item
    in meta anilist_wikidata, and write <build>/wikidata-anilist.tsv for every offered line. -> counts.
    carry: the last published artifact. While a Wikidata title stays unanswered the "offered to two works" count is
    incomplete, so a passing line binds only the id carry has on it (verdict "partial" otherwise)."""
    art = sqlite3.connect(artifact)
    rows = art.execute("""SELECT tome_id, tome_work_id, name, language, medium, volume_count, is_main, anilist_id,
                          gcd_series_id FROM series""").fetchall()
    by_work = collections.defaultdict(list)
    for t, w, n, lang, med, vc, main, aid, gid in rows:
        by_work[w].append({"tome_id": t, "name": n, "language": lang, "medium": med, "volume_count": vc,
                           "is_main": main, "anilist_id": aid, "gid": gid})
    carried = {aid for (aid,) in art.execute("SELECT DISTINCT anilist_id FROM series WHERE anilist_id IS NOT NULL")}
    cands = sorted(w for w, ls in by_work.items() if all(l["anilist_id"] is None for l in ls)
                   and any(l["is_main"] for l in ls))
    first_year = {}
    for w in cands:
        gids = [l["gid"] for l in by_work[w]]
        y = art.execute("SELECT MIN(SUBSTR(COALESCE(NULLIF(release_date_raw, ''), release_date), 1, 4)) FROM volumes "
                        "WHERE gcd_series_id IN (%s) AND COALESCE(NULLIF(release_date_raw, ''), release_date) "
                        "GLOB '[0-9][0-9][0-9][0-9]*'" % ",".join("?" * len(gids)), gids).fetchone()[0]
        first_year[w] = int(y) if y else None
    pipe = _ro(pipeline_db)
    works, arts = {}, {}
    for w in cands:
        r = pipe.execute("SELECT primary_title, native_title, year_started FROM work WHERE id=?", (w,)).fetchone()
        if not r:
            continue
        titles = [r[0], r[1]] + [t for (t,) in pipe.execute("SELECT title FROM work_title WHERE work_id=?", (w,))]
        works[w] = {"id": w, "titles": [t for t in titles if t], "year": r[2] if r[2] is not None else first_year[w]}
        urls = sorted({u for (u,) in pipe.execute("""SELECT DISTINCT source_url FROM claim WHERE entity='work'
                       AND entity_id=? AND source_url LIKE 'https://%.wikipedia.org/wiki/%'""", (w,))})
        found = [a for a in map(article, urls) if a]
        if len(found) == 1:
            arts[w] = found[0]
    pipe.close()
    items, wd_unfetched = fetch_items(arts.values())
    single = {w: live_ids(items[a]["p8731"]) for w, a in arts.items() if a in items}
    claims = collections.Counter(aid for ids in single.values() for aid in set(ids))   # a two-id item offers both
    taken = carried | {aid for aid, n in claims.items() if n > 1}
    media, md_unfetched = fetch_media([ids[0] for ids in single.values() if len(ids) == 1 and ids[0] not in taken])
    prev = {}
    if wd_unfetched and carry and os.path.exists(carry):
        c = _ro(carry)
        prev = dict(c.execute("SELECT tome_id, anilist_id FROM series WHERE anilist_id IS NOT NULL"))
        c.close()
    pins = unbind_pins()
    report, binds, why = [], {}, collections.Counter()
    for w in sorted(arts):
        a = arts[w]
        lines = [dict(l, pinned=l["tome_id"] in pins) for l in by_work[w]]
        ids = single.get(w, [])
        if a in wd_unfetched or (len(ids) == 1 and ids[0] in md_unfetched):
            verdicts = [(l["tome_id"], None, "unfetched") for l in sorted(lines, key=lambda l: l["tome_id"])
                        if l["is_main"]]
        else:
            verdicts = judge(works[w], lines, ids, media.get(ids[0]) if len(ids) == 1 else None, taken)
        m = media.get(ids[0]) if len(ids) == 1 else None
        line_of = {l["tome_id"]: l for l in lines}
        verdicts = english_hold([(tid, None, "partial") if aid is not None and wd_unfetched and prev.get(tid) != aid
                                 else (tid, aid, verdict) for tid, aid, verdict in verdicts], lines)
        for tid, aid, verdict in verdicts:
            why[verdict] += 1
            if aid is not None:
                binds[tid] = (aid, items[a]["qid"])
            l = line_of[tid]
            report.append((w, tid, l["language"], l["medium"], l["name"], l["volume_count"], "%s:%s" % a,
                           (items.get(a) or {}).get("qid") or "", ids[0] if len(ids) == 1 else ",".join(map(str, ids)),
                           verdict, ((m or {}).get("title") or {}).get("romaji") or "", (m or {}).get("format") or "",
                           ((m or {}).get("startDate") or {}).get("year") or "", works[w]["year"] or "",
                           (m or {}).get("volumes") or ""))
    if not dry_run:
        for tid, (aid, _) in sorted(binds.items()):
            art.execute("UPDATE series SET anilist_id=? WHERE tome_id=? AND anilist_id IS NULL", (aid, tid))
        if binds:
            art.execute("INSERT OR REPLACE INTO meta(key, value) VALUES('anilist_wikidata', ?)",
                        (json.dumps({t: q for t, (_, q) in sorted(binds.items())}, sort_keys=True),))
        art.commit()
    art.close()
    path = os.path.join(os.path.dirname(os.path.abspath(artifact)), "wikidata-anilist.tsv")
    with open(path, "w", encoding="utf8", newline="") as f:
        out = csv.writer(f, delimiter="\t", lineterminator="\n")
        out.writerow(REPORT_COLS)
        out.writerows(report)
    counts = {"candidate_works": len(cands), "with_article": len(arts),
              "with_one_id": sum(1 for ids in single.values() if len(ids) == 1), "bound": len(binds),
              "verdicts": dict(sorted(why.items())), "report": path}
    return counts


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    ap.add_argument("artifact")
    ap.add_argument("pipeline_db")
    ap.add_argument("--dry-run", action="store_true", help="judge and report, write nothing to the artifact")
    ap.add_argument("--carry", help="the last published artifact (stage 8's ID_CARRY): while a Wikidata title stays "
                                    "unanswered, a line binds only the id this gave it")
    a = ap.parse_args(argv)
    c = run(a.artifact, a.pipeline_db, dry_run=a.dry_run, carry=a.carry)
    print("anilist: Wikidata P8731 -- %d work(s) without an id, %d with one article, %d with one id: %d line(s) %s; %s"
          % (c["candidate_works"], c["with_article"], c["with_one_id"], c["bound"],
             "would bind (dry run)" if a.dry_run else "bound", c["verdicts"]))


if __name__ == "__main__":
    main(sys.argv[1:])
