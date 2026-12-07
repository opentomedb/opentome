"""Stage 3d2: what Wikidata holds about the works the catalogue already has -- a second open authority beside
the catalogue's own titles (the German round, 2026-12-07).

    python3 tier0/wikidata_names.py build/opentome.db

Asked from the WORK side: each work's own English / French Wikipedia article -> its Wikidata item (never a search by
name). Claims written on the work, source `wikidata`, licence `cc0` (Wikidata:Licensing; docs/legal-position.md),
source_url the item's page, `via` the wiki whose article led to the item:

    wikidata_item    JSON list of item ids (a list article's item is left out)
    wikidata_names   JSON list: the item's German label, German aliases and German Wikipedia article title
    creator_gnd      JSON list: the GND ids (P227) of the item's authors and illustrators (P50 / P110)

tier0/dnb_link.py reads the last two: a German line no title of the catalogue reaches links to the work whose item
carries its title, when a creator backs it -- by name, or by the library's own id for the person.

Polite like the other Wikidata reads (export/wikidata_anilist.py, whose call and cache directory this shares):
serial, >= 1.1 s apart, 50 titles a request, every answer cached WD_TTL_DAYS. Unreachable: an expired answer is
reused; a title never answered is a warning, and its count goes to meta `wikidata_names:unfetched`: while it is
not 0 the German linker reads no Wikidata name at all (with one work's answer missing, a name two works share would
look like the other's alone) -- a published line keeps shipping without it (build_dnb's `kept`).
WIKIDATA_OFFLINE=1: a miss is an error, never a request.
"""
import collections, datetime, hashlib, http.client, json, os, sqlite3, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "export"))
sys.path.insert(0, os.path.join(ROOT, "schema"))
import wikidata_anilist as WA           # noqa: E402  (the API call, the cache directory, article())
from load import LICENCE                # noqa: E402

OFFLINE = WA.WD_OFFLINE
SRC = "wikidata"
FIELDS = ("wikidata_item", "wikidata_names", "creator_gnd")
LIST_ARTICLE = "Q13406463"              # instance of: Wikimedia list article ("List of ... chapters")
NO_ITEM = {"qid": None, "names": [], "list": False, "creators": []}
NOW = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def _values(ent, prop):
    """The statement values of one property, deprecated statements dropped: item ids for an item-valued
    property, the string for an id-valued one."""
    out = []
    for st in (ent.get("claims") or {}).get(prop, []):
        v = ((st.get("mainsnak") or {}).get("datavalue") or {}).get("value")
        v = v.get("id") if isinstance(v, dict) else v
        if v and st.get("rank") != "deprecated" and v not in out:
            out.append(v)
    return out


def parse_items(resp, site, asked):
    """wbgetentities (sites=<site>, titles=...) -> {asked title: {"qid", "names", "list", "creators"}}. A missing
    page is NO_ITEM; a title the answer names differently (a redirect) is left out -- never guessed."""
    want, out = set(asked), {}
    for qid, ent in (resp.get("entities") or {}).items():
        if "missing" in ent:
            if ent.get("title") in want:
                out[ent["title"]] = dict(NO_ITEM)
            continue
        links = ent.get("sitelinks") or {}
        title = (links.get(site) or {}).get("title")
        if title not in want:
            continue
        is_list = LIST_ARTICLE in _values(ent, "P31")
        names = []
        if not is_list:
            cands = [((ent.get("labels") or {}).get("de") or {}).get("value")]
            cands += [a.get("value") for a in (ent.get("aliases") or {}).get("de", [])]
            cands.append((links.get("dewiki") or {}).get("title"))
            names = list(dict.fromkeys(n for n in cands if n))
        out[title] = {"qid": ent.get("id") or qid, "names": names, "list": is_list,
                      "creators": [] if is_list else list(dict.fromkeys(_values(ent, "P50") + _values(ent, "P110")))}
    return out


def parse_persons(resp, asked):
    """wbgetentities (ids=...) -> {asked person id: {"gnd": [GND ids]}}; an id the answer lacks is left out."""
    want, out = set(asked), {}
    for qid, ent in (resp.get("entities") or {}).items():
        if qid in want:
            out[qid] = {"gnd": [] if "missing" in ent else _values(ent, "P227")}
    return out


def articles(db):
    """{(site, title): {work ids}}: every English / French Wikipedia article a work's claims cite."""
    out = collections.defaultdict(set)
    for wid, url in db.execute("""SELECT DISTINCT entity_id, source_url FROM claim WHERE entity='work'
                                  AND source_url LIKE 'https://%.wikipedia.org/wiki/%'"""):
        a = WA.article(url)
        if a:
            out[a].add(wid)
    return dict(out)


# ---- the cache: one file an answer, beside export/wikidata_anilist.py's ----------------------------------

def _path(kind, key):
    os.makedirs(WA.WD_CACHE, exist_ok=True)
    return os.path.join(WA.WD_CACHE, "%s-%s.json" % (kind, hashlib.sha1(key.encode("utf8")).hexdigest()[:20]))


def _get(kind, key, stale=False):
    """The cached answer, or None; past WD_TTL_DAYS too when stale (a refresh that failed) or offline."""
    try:
        with open(_path(kind, key), encoding="utf8") as f:
            c = json.load(f)
    except (OSError, ValueError):
        return None
    if c.get("key") != key or (not OFFLINE and not stale
                               and time.time() - c.get("fetched", 0) > WA.WD_TTL_DAYS * 86400):
        return None
    return c["answer"]


def _put(kind, key, answer):
    with open(_path(kind, key), "w", encoding="utf8") as f:
        json.dump({"key": key, "answer": answer, "fetched": time.time()}, f, ensure_ascii=False)


def _fetch(kind, keys, ask, what):
    """{key: answer} from the cache or ask(chunk) -> {key: answer}; -> (found, unfetched keys). Offline, a miss
    raises. Unreachable, an expired answer is reused and only a key never answered stays unfetched."""
    found, todo = {}, []
    for k in sorted(set(keys)):
        c = _get(kind, k)
        if c is None:
            todo.append(k)
        else:
            found[k] = c
    if todo and OFFLINE:
        raise RuntimeError("WIKIDATA_OFFLINE=1 and no cached %s answer for %s" % (what, todo[:5]))
    unfetched, down = set(), None
    for i in range(0, len(todo), WA.WD_BATCH):
        chunk = todo[i:i + WA.WD_BATCH]
        got = None
        if down is None:
            try:
                got = ask(chunk)
            except (OSError, RuntimeError, ValueError, http.client.HTTPException) as e:
                down = e
        for k in chunk:
            if got is not None:
                found[k] = got[k]
                _put(kind, k, got[k])
                continue
            old = _get(kind, k, stale=True)
            if old is None:
                unfetched.add(k)
            else:
                found[k] = old
    if down is not None:
        print("::warning::Wikidata unreachable (%s): expired %s answers reused; %d never answered -- the German "
              "linker reads fewer names this build" % (down, what, len(unfetched)))
    return found, unfetched


def fetch_items(pairs):
    """{(site, title): item} for each pair -> (found, unfetched pairs). A title the answer names differently is
    cached as no item, like a missing page."""
    found, unfetched = {}, set()
    by_site = collections.defaultdict(list)
    for site, title in set(pairs):
        by_site[site].append(title)
    for site in sorted(by_site):
        def ask(chunk, site=site):
            got = parse_items(WA._wd_call({"action": "wbgetentities", "sites": site, "titles": "|".join(chunk),
                                           "props": "labels|aliases|sitelinks|claims", "languages": "de",
                                           "sitefilter": "dewiki|" + site, "format": "json"}), site, chunk)
            return {t: got.get(t, dict(NO_ITEM)) for t in chunk}
        f, u = _fetch("names-" + site, by_site[site], ask, "item")
        found.update({(site, t): v for t, v in f.items()})
        unfetched |= {(site, t) for t in u}
    return found, unfetched


def fetch_persons(qids):
    """{person id: {"gnd": [...]}} -> (found, unfetched ids)."""
    def ask(chunk):
        got = parse_persons(WA._wd_call({"action": "wbgetentities", "ids": "|".join(chunk), "props": "claims",
                                         "format": "json"}), chunk)
        return {q: got.get(q, {"gnd": []}) for q in chunk}
    return _fetch("person", qids, ask, "person")


def run(db):
    """Write the three claims for every work with an English / French article. -> counts."""
    arts = articles(db)
    items, unfetched = fetch_items(arts)
    persons, p_unfetched = fetch_persons({q for it in items.values() for q in it["creators"]})
    per = collections.defaultdict(lambda: {"items": [], "names": [], "gnd": []})     # (work, via) -> ...
    for (site, title), works in sorted(arts.items()):
        it = items.get((site, title))
        if not it or not it["qid"] or it["list"]:
            continue
        for w in works:
            p = per[(w, site[:2])]
            p["items"].append(it["qid"])
            p["names"] += it["names"]
            p["gnd"] += [g for q in it["creators"] for g in (persons.get(q) or {"gnd": []})["gnd"]]
    c = db.cursor()
    c.execute("DELETE FROM claim WHERE source=? AND entity='work' AND field IN (?,?,?)", (SRC,) + FIELDS)
    for (w, via), p in sorted(per.items()):
        url = "https://www.wikidata.org/wiki/" + p["items"][0]
        for field, vals in zip(FIELDS, (p["items"], p["names"], p["gnd"])):
            vals = list(dict.fromkeys(vals))
            if vals:
                c.execute("""INSERT OR REPLACE INTO claim (entity, entity_id, field, value, source, source_url,
                             licence, retrieved_at, via) VALUES ('work', ?, ?, ?, ?, ?, ?, ?, ?)""",
                          (w, field, json.dumps(vals, ensure_ascii=False), SRC, url, LICENCE[SRC], NOW, via))
    # stage 3e reads no Wikidata name while a title or a person of this build is unanswered (dnb_link.Index)
    c.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('wikidata_names:unfetched', ?)",
              (str(len(unfetched) + len(p_unfetched)),))
    db.commit()
    works = {w for ws in arts.values() for w in ws}
    have = lambda f: len({w for (w, _), p in per.items() if p[f]})
    return {"works": len(works), "articles": len(arts), "with_item": have("items"), "with_names": have("names"),
            "with_gnd": have("gnd"), "unfetched": len(unfetched) + len(p_unfetched)}


if __name__ == "__main__":
    db = sqlite3.connect(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "build", "opentome.db"))
    n = run(db)
    print("  wikidata names: %(works)d works with an article (%(articles)d articles) -> %(with_item)d with an item, "
          "%(with_names)d with a German name, %(with_gnd)d with a creator's GND id; %(unfetched)d unanswered" % n)
