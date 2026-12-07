"""Unit tests for tier0/wikidata_names.py. Run: python3 tier0/test_wikidata_names.py

No network: the Wikidata call is a fake, the cache a temp directory. Invented titles and people.
"""
import json, os, sqlite3, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
_CACHE = tempfile.mkdtemp(prefix="opentome-wdn-")
os.environ["WIKIDATA_CACHE"] = _CACHE
os.environ["WIKIDATA_OFFLINE"] = "0"
import wikidata_names as N

N.WA.MIN_INTERVAL = 0
FAILS = []


def eq(label, got, want):
    ok = got == want
    print(("  ok   " if ok else "  FAIL ") + label + ("" if ok else f"  got={got!r} want={want!r}"))
    if not ok:
        FAILS.append(label)


def ent(qid, site, title, de=None, de_alias=(), en=None, dewiki=None, p31=(), authors=(), artists=(), dead=()):
    """One wbgetentities entity the way the API answers it."""
    def stmts(ids, rank="normal"):
        return [{"mainsnak": {"datavalue": {"value": {"id": q}}}, "rank": rank} for q in ids]
    labels = {l: {"language": l, "value": v} for l, v in (("de", de), ("en", en)) if v}
    links = {site: {"site": site, "title": title}}
    if dewiki:
        links["dewiki"] = {"site": "dewiki", "title": dewiki}
    return {"id": qid, "labels": labels, "aliases": {"de": [{"language": "de", "value": a} for a in de_alias]},
            "sitelinks": links, "claims": {"P31": stmts(p31), "P50": stmts(authors) + stmts(dead, "deprecated"),
                                           "P110": stmts(artists)}}


def person(qid, gnd=(), en=None, dead=()):
    ids = [{"mainsnak": {"datavalue": {"value": g}}, "rank": "normal"} for g in gnd] + \
          [{"mainsnak": {"datavalue": {"value": g}}, "rank": "deprecated"} for g in dead]
    return {"id": qid, "labels": {"en": {"language": "en", "value": en}} if en else {}, "claims": {"P227": ids}}


# ---- parsing ---------------------------------------------------------------------------------------------
resp = {"entities": {
    "Q1": ent("Q1", "enwiki", "Lantern Harbor", de="Der Hafen", de_alias=["Laternenhafen", "Der Hafen"],
              en="Lantern Harbor", dewiki="Der Hafen (Manga)", authors=["Q10"], artists=["Q11", "Q10"], dead=["Q99"]),
    "Q2": ent("Q2", "enwiki", "List of Lantern Harbor chapters", de="Liste der Kapitel", p31=["Q13406463"]),
    "Q3": ent("Q3", "enwiki", "Copper Wren (manga)"),
    "-1": {"site": "enwiki", "title": "Kuro Missing", "missing": ""},
    "Q4": ent("Q4", "enwiki", "Kuro Renamed Target", de="Umbenannt")}}
got = N.parse_items(resp, "enwiki", ["Lantern Harbor", "List of Lantern Harbor chapters", "Copper Wren (manga)",
                                     "Kuro Missing", "Kuro Renamed"])
eq("an item: its German label, aliases and article title once each, its creators without the deprecated one",
   got["Lantern Harbor"], {"qid": "Q1", "names": ["Der Hafen", "Laternenhafen", "Der Hafen (Manga)"], "list": False,
                           "creators": ["Q10", "Q11"]})
eq("a list article is marked, and gives no names", got["List of Lantern Harbor chapters"],
   {"qid": "Q2", "names": [], "list": True, "creators": []})
eq("an item with no German name", got["Copper Wren (manga)"], {"qid": "Q3", "names": [], "list": False, "creators": []})
eq("a missing page has no item", got["Kuro Missing"], {"qid": None, "names": [], "list": False, "creators": []})
eq("a title answered under another name is left out, never guessed", "Kuro Renamed" in got, False)

eq("a person: the GND ids that are not deprecated",
   N.parse_persons({"entities": {"Q10": person("Q10", ["118999001", "118999002"], "Mori Aki", dead=["000"]),
                                 "Q11": person("Q11"), "Q12": {"id": "Q12", "missing": ""}}}, ["Q10", "Q11", "Q12", "Q13"]),
   {"Q10": {"gnd": ["118999001", "118999002"]}, "Q11": {"gnd": []}, "Q12": {"gnd": []}})

# ---- the works' articles ---------------------------------------------------------------------------------
def catalogue(rows):
    """rows: [(work id, title, [source urls])] -> an open pipeline db."""
    db = sqlite3.connect(os.path.join(tempfile.mkdtemp(prefix="opentome-wdn-db-"), "c.db"))
    db.executescript(open(os.path.join(ROOT, "schema", "schema.sql"), encoding="utf8").read())
    for wid, title, urls in rows:
        db.execute("INSERT INTO work (id, primary_title, created_at, updated_at) VALUES (?,?,'t','t')", (wid, title))
        for i, u in enumerate(urls):
            db.execute("INSERT INTO claim VALUES ('work',?,?,'x','wikipedia',?,'facts_only','t','')", (wid, "f%d" % i, u))
    db.commit()
    return db


db = catalogue([("w_lh", "Lantern Harbor", ["https://en.wikipedia.org/wiki/Lantern_Harbor",
                                            "https://en.wikipedia.org/wiki/List_of_Lantern_Harbor_chapters",
                                            "https://fr.wikipedia.org/wiki/Le_Port#Manga",
                                            "https://de.wikipedia.org/wiki/Der_Hafen", "https://example.org/x"]),
                ("w_cw", "Copper Wren", ["https://en.wikipedia.org/wiki/Copper_Wren_(manga)"]),
                ("w_none", "Kuro Single", [])])
eq("each work's English and French articles, the fragment dropped; other sites and other wikis are not asked",
   N.articles(db), {("enwiki", "Lantern Harbor"): {"w_lh"}, ("enwiki", "List of Lantern Harbor chapters"): {"w_lh"},
                    ("frwiki", "Le Port"): {"w_lh"}, ("enwiki", "Copper Wren (manga)"): {"w_cw"}})

# ---- the fetch: one request a batch, cached, re-asked when old, stale when unreachable -------------------
CALLS = []
WORLD = {"enwiki": resp["entities"], "frwiki": {"Q1": ent("Q1", "frwiki", "Le Port", de="Der Hafen", authors=["Q10"])}}
PEOPLE = {"Q10": person("Q10", ["118999001"], "Mori Aki"), "Q11": person("Q11")}


def fake_call(params):
    CALLS.append(dict(params))
    if "ids" in params:
        return {"entities": {q: PEOPLE.get(q, {"id": q, "missing": ""}) for q in params["ids"].split("|")}}
    want = params["titles"].split("|")
    out = {}
    for q, e in WORLD[params["sites"]].items():
        t = e.get("title") or e["sitelinks"][params["sites"]]["title"]
        if t in want or (t == "Kuro Renamed Target" and "Kuro Renamed" in want):
            out[q] = e
    return {"entities": out}


N.WA._wd_call = fake_call
pairs = [("enwiki", "Lantern Harbor"), ("enwiki", "Kuro Missing"), ("enwiki", "Kuro Renamed"), ("frwiki", "Le Port")]
found, unfetched = N.fetch_items(pairs)
eq("one request a site", [(c["sites"], c["titles"]) for c in CALLS],
   [("enwiki", "Kuro Missing|Kuro Renamed|Lantern Harbor"), ("frwiki", "Le Port")])
eq("the request asks for names, links and claims of the item, German labels only",
   (CALLS[0]["props"], CALLS[0]["languages"], CALLS[0]["sitefilter"]), ("labels|aliases|sitelinks|claims", "de", "dewiki|enwiki"))
eq("every title is answered: an item, no item, or no item for a title answered under another name",
   ({k: v["qid"] for k, v in found.items()}, unfetched),
   ({("enwiki", "Lantern Harbor"): "Q1", ("enwiki", "Kuro Missing"): None, ("enwiki", "Kuro Renamed"): None,
     ("frwiki", "Le Port"): "Q1"}, set()))
del CALLS[:]
found2, _ = N.fetch_items(pairs)
eq("a second run asks nothing and reads the same", (CALLS, found2), ([], found))
eq("persons: one request, then the cache", (N.fetch_persons(["Q11", "Q10", "Q10"]), [c["ids"] for c in CALLS], N.fetch_persons(["Q10"]),
                                             len(CALLS)),
   (({"Q10": {"gnd": ["118999001"]}, "Q11": {"gnd": []}}, set()), ["Q10|Q11"], ({"Q10": {"gnd": ["118999001"]}}, set()), 1))

old = time.time() - (N.WA.WD_TTL_DAYS + 1) * 86400
for name in os.listdir(_CACHE):
    os.utime(os.path.join(_CACHE, name), (old, old))
    with open(os.path.join(_CACHE, name), encoding="utf8") as f:
        d = json.load(f)
    d["fetched"] = old
    with open(os.path.join(_CACHE, name), "w", encoding="utf8") as f:
        json.dump(d, f)
del CALLS[:]
N.fetch_items([("frwiki", "Le Port")])
eq("an answer older than the refresh window is asked again", len(CALLS), 1)


def down(params):
    raise OSError("unreachable")


N.WA._wd_call = down
found3, unfetched3 = N.fetch_items([("enwiki", "Lantern Harbor"), ("enwiki", "Kuro Never")])
eq("unreachable: an expired answer is reused, a title never answered stays unfetched",
   ({k: v["qid"] for k, v in found3.items()}, unfetched3), ({("enwiki", "Lantern Harbor"): "Q1"}, {("enwiki", "Kuro Never")}))
eq("unreachable persons: the expired answer, and the one never asked reported",
   N.fetch_persons(["Q10", "Q77"]), ({"Q10": {"gnd": ["118999001"]}}, {"Q77"}))

N.OFFLINE = True
try:
    N.fetch_items([("enwiki", "Kuro Offline")])
    eq("offline: a miss is an error, never a request", "no error", "RuntimeError")
except RuntimeError as e:
    eq("offline: a miss is an error, never a request", "Kuro Offline" in str(e), True)
N.OFFLINE = False

# ---- the stage: claims on the works ----------------------------------------------------------------------
for name in os.listdir(_CACHE):
    os.remove(os.path.join(_CACHE, name))
N.WA._wd_call = fake_call
counts = N.run(db)
rows = db.execute("""SELECT entity_id, field, value, via, source_url, licence FROM claim WHERE source='wikidata'
                     ORDER BY entity_id, field, via""").fetchall()
eq("a work's claims: its item, the names, its creators' GND ids -- per wiki, the list article's item left out",
   rows,
   [("w_cw", "wikidata_item", '["Q3"]', "en", "https://www.wikidata.org/wiki/Q3", "cc0"),
    ("w_lh", "creator_gnd", '["118999001"]', "en", "https://www.wikidata.org/wiki/Q1", "cc0"),
    ("w_lh", "creator_gnd", '["118999001"]', "fr", "https://www.wikidata.org/wiki/Q1", "cc0"),
    ("w_lh", "wikidata_item", '["Q1"]', "en", "https://www.wikidata.org/wiki/Q1", "cc0"),
    ("w_lh", "wikidata_item", '["Q1"]', "fr", "https://www.wikidata.org/wiki/Q1", "cc0"),
    ("w_lh", "wikidata_names", '["Der Hafen", "Laternenhafen", "Der Hafen (Manga)"]', "en", "https://www.wikidata.org/wiki/Q1", "cc0"),
    ("w_lh", "wikidata_names", '["Der Hafen"]', "fr", "https://www.wikidata.org/wiki/Q1", "cc0")])
eq("the counts", (counts["works"], counts["with_item"], counts["with_names"], counts["with_gnd"], counts["unfetched"]), (2, 2, 1, 1, 0))
db.execute("INSERT INTO claim VALUES ('work','w_none','wikidata_names','[\"Stale\"]','wikidata',NULL,'cc0','t','en')")
N.run(db)
eq("a rerun replaces: the same rows, nothing left from before",
   db.execute("SELECT entity_id, field, value, via, source_url, licence FROM claim WHERE source='wikidata' "
              "ORDER BY entity_id, field, via").fetchall(), rows)
eq("no claim from another source is touched",
   db.execute("SELECT COUNT(*) FROM claim WHERE source='wikipedia'").fetchone()[0], 6)

# ---- an incomplete read is recorded: stage 3e reads no Wikidata name while a title of this build is unanswered ----
unanswered = lambda: db.execute("SELECT value FROM meta WHERE key='wikidata_names:unfetched'").fetchone()
eq("a complete run records that nothing is unanswered", unanswered(), ("0",))
for name in os.listdir(_CACHE):
    os.remove(os.path.join(_CACHE, name))
N.WA._wd_call = down
partial = N.run(db)
eq("unreachable on a cold cache: the number of unanswered titles is recorded",
   (partial["unfetched"] > 0, unanswered()), (True, (str(partial["unfetched"]),)))
N.WA._wd_call = fake_call
N.run(db)
eq("... and cleared by the next complete run", unanswered(), ("0",))

if FAILS:
    print("FAILED:", FAILS)
    sys.exit(1)
print("all wikidata-names checks passed")
