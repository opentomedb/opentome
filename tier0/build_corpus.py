"""Build the catalogue at scale from every Wikipedia article we can parse.

Discovery is exact, not guessed: `list=embeddedin` returns every article that
uses the volume-list template, i.e. precisely the parseable set.

Resumable by construction -- responses are disk-cached and completed articles
are recorded in `meta`, so re-running skips finished work and costs no network.
"""
import collections, json, os, re, sqlite3, sys, time, datetime, traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "schema"))

from wikipedia_volumes import _get, wikitext, parse_volumes, DIALECTS
import release_lines as RL
from collapse import collapse_licensed
from load import load, _id

TPL = {"en": "Template:Graphic novel list", "fr": "Modèle:TomeBD"}

# The article between a French list kind and the title: 'des' and 'du' are tried before 'de',
# and 'de' needs a following space, so 'de' never eats the start of 'des' ("Liste des chapitres
# des Gouttes de Dieu" once became "s Gouttes de Dieu"). 'des' and 'du' are contractions of
# de + les / de + le, so the title's own article comes back ("Les Gouttes de Dieu"); 'de' and
# "d'" carry none. Shared with export/to_mangarr.local_title (_LIST_ARTICLE), so the ingest
# title and the Preferred Edition local name read a list article the same way.
FR_LIST_ARTICLE = r"(?:(?P<art>des|du)\s+|de\s+|d['’]\s*)"
CONTRACTED_ARTICLE = {"des": "Les ", "du": "Le "}

# "List of X chapters" / "Liste des chapitres de X" -> X
# Ordered: first match wins. Trailing parentheticals ("(Part I)", "(1-186)")
# are stripped first so the main patterns see a clean tail.
# What some French titles add to the list's kind: "Liste des volumes dérivés de X", "Liste des chapitres et
# épisodes de X". Unread until 2026-12-07, the rest of the title became the work's name ("et épisodes d'Aria")
# and the article a work of its own, apart from the series' English list.
_FR_KIND_TAIL = r"(?:\s+dérivés)?(?:\s+et\s+(?:épisodes|chapitres|volumes|tomes))?"
STRIP = [
    (r"^List of (.+?) (?:manga |anime |)(?:chapters|volumes|books|media|"
     r"light novels|novels|episodes|manga|comics)$", 1),
    (r"^List of (.+?) comics issued by .+$", 1),
    (r"^Liste des (?:chapitres|volumes|tomes|publications dérivées|"
     r"light novels?|publications|romans)" + _FR_KIND_TAIL + r"\s+" + FR_LIST_ARTICLE + r"(?P<t>\S.*)$", "t"),
    (r"^Liste des (?:chapitres|volumes|tomes|mangas|publications dérivées|"
     r"light novels?|publications|romans)" + _FR_KIND_TAIL + r" de (?:la |l\'|l’)?(.+)$", 1),
    (r"^Liste des (?:chapitres|volumes|tomes|mangas) (.+)$", 1),
]

# Trailing parentheticals that qualify a SPLIT of one work, never a different
# work: "(Part I)", "(1-186)", "(101-current)", "(volumes 101-present)", "(series)".
TRAILING_PAREN = re.compile(
    r"\s*\((?:Part\s+[IVX]+(?:,\s*volumes?\s*[\d\u2013-]+)?|"
    r"[\d]+\s*[\u2013-]\s*(?:[\d]+|current|present)|"
    r"volumes?\s*[\d\u2013-]+(?:current|present)?|chapters?\s*[\d\u2013-]+(?:current|present)?|"
    r"series)\)\s*$", re.I)


def work_title(article):
    article = TRAILING_PAREN.sub("", article).strip()
    for pat, g in STRIP:
        m = re.match(pat, article, re.I)
        if m:
            t = m.group(g)
            if "art" in m.re.groupindex:
                t = CONTRACTED_ARTICLE.get((m.group("art") or "").lower(), "") + t
            return TRAILING_PAREN.sub("", t).strip()
    return re.sub(r"\s*\((?:manga|manhwa|light novel|novel|film|anime|série|comics?)\)$",
                  "", article, flags=re.I).strip()


def corpus(lang, force=False):
    """Every article using the volume-list template. force=True re-fetches the list (wiki_refresh:
    the cached list is otherwise what the build reads forever)."""
    titles, cont = [], None
    while True:
        p = {"action": "query", "list": "embeddedin", "eititle": TPL[lang],
             "eilimit": "500", "einamespace": "0"}
        if cont:
            p["eicontinue"] = cont
        d = _get(lang, p, force=force)
        titles += [x["title"] for x in d.get("query", {}).get("embeddedin", [])]
        cont = d.get("continue", {}).get("eicontinue")
        if not cont:
            return titles


def done_set(db):
    return {r[0] for r in db.execute(
        "SELECT key FROM meta WHERE key LIKE 'done:%'")}


def existing_rows(db):
    """(work, medium, market, line name, number, isbn13 or None) of the volumes already in the catalogue --
    a resumed KEEP_DB=1 build: the collision guard compares the new articles against them too (a number
    without an ISBN counts: a volume without one may fall onto it)."""
    return db.execute("""SELECT rl.work_id, rl.medium, rl.market, c.value, v.number, v.isbn13
                         FROM volume v JOIN release_line rl ON rl.id=v.release_line_id
                         JOIN claim c ON c.entity='release_line' AND c.entity_id=rl.id
                          AND c.field='line_name' AND c.source='wikipedia'""").fetchall()


def load_identity(path=None):
    path = path or os.path.join(ROOT, "build", "work_identity.json")
    try:
        return json.load(open(path))
    except Exception:
        print("  WARNING: no work identity map -- works will NOT be merged "
              "across languages", flush=True)
        return {}


def main(dbpath, limit=None, langs=("en", "fr")):
    fresh = not os.path.exists(dbpath)
    db = sqlite3.connect(dbpath)
    if fresh:
        db.executescript(open(os.path.join(ROOT, "schema", "schema.sql")).read())
    done = done_set(db)
    identity = load_identity()

    todo = []
    for lang in langs:
        for a in corpus(lang):
            if f"done:{lang}:{a}" not in done:
                todo.append((lang, a))
    if limit:
        todo = todo[:limit]
    print(f"corpus: {len(todo)} articles to process ({len(done)} already done)", flush=True)

    ok = err = vols = 0
    t0 = time.time()
    # Pass 1: split every article before any is loaded, so the collision guard (release_lines.hold_clashes)
    # sees every article's volumes -- 86 of the 90 measured clashes were across two articles. The same
    # disk-cached wikitext pass 2 used to read; nothing is fetched twice.
    parsed = []
    for lang, article in todo:
        try:
            w = wikitext(article, lang)
            if not w:
                raise ValueError("no wikitext")
            title = work_title(article)
            ident = identity.get("%s:%s" % (lang, article), {})
            key = ident.get("canonical")
            titles = ident.get("titles") or {}
            # prefer the English title as primary when the class has one
            if titles.get("en"):
                title = work_title(titles["en"])
            split = RL.split(w, article, title, parse_volumes(w, article, lang))
            parsed.append((lang, article, title, key, titles, split, collapse_licensed(split)))
        except Exception as e:
            err += 1
            db.execute("INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)",
                       (f"err:{lang}:{article}", f"{type(e).__name__}: {e}"[:200]))
    db.commit()
    held = RL.hold_clashes([(_id("w_", key or title), recs) for _, _, title, key, _, _, recs in parsed],
                           existing_rows(db))
    names_of = collections.defaultdict(set)
    for (b, name), keys in held.items():
        names_of[b].add(name)
        print(f"  collision guard: {parsed[b][0]}:{parsed[b][1]} keeps {name!r} "
              f"({len(keys)} volume(s) not already on the work's line under the same ISBN)", flush=True)
    print(f"collision guard: {len(held)} heading group(s) keep their heading name", flush=True)
    db.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('corpus:held',?)", (json.dumps(
        sorted([parsed[b][0], parsed[b][1], name, len(keys)] for (b, name), keys in held.items())),))
    db.commit()
    # Pass 2: load, the held groups under their heading name again
    for i, (lang, article, title, key, titles, split, recs) in enumerate(parsed, 1):
        try:
            if names_of.get(i - 1):
                recs = collapse_licensed(RL.hold(split, names_of[i - 1]))
            if recs:
                _, nl, nv, _ = load(db, title, recs, work_key=key, titles=titles)
                vols += nv
            db.execute("INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)",
                       (f"done:{lang}:{article}", str(len(recs))))
            db.commit()
            ok += 1
        except Exception as e:
            err += 1
            db.execute("INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)",
                       (f"err:{lang}:{article}", f"{type(e).__name__}: {e}"[:200]))
            db.commit()
        if i % 100 == 0:
            el = time.time() - t0
            rate = i / el if el else 0
            eta = (len(parsed) - i) / rate / 60 if rate else 0
            print(f"  {i}/{len(parsed)}  ok={ok} err={err} vols={vols} "
                  f"{rate:.1f}/s eta={eta:.0f}m", flush=True)
    print(f"DONE  ok={ok} err={err} volumes={vols} elapsed={(time.time()-t0)/60:.1f}m",
          flush=True)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "build", "opentome.db"),
         int(sys.argv[2]) if len(sys.argv) > 2 else None)
