"""Stage 3h: English series the catalogue does not have yet (docs/release-lists-design.md §10). Report only.

    python3 tier0/new_series.py <pipeline db>            # after 3g; reads the catalogue, writes nothing into it

The lines stage 3g could not attach are put together, one entry per series however many sources have it, and each
is judged: is it in the catalogue under another title or through its author, do two independent sources have it,
can its author be checked at all. A series that passes waits: it has to pass in two weekly builds before a later
round may add it. The waiting list lives in the source cache (waiting.json), not in the published file, because a
published work id can never be taken back. A lost list costs time, nothing else.

Every work is compared, also those of stage 3f, which the German round's matcher leaves out. For a work without a
recorded author the author comes from its library records (stage 3f, meta krcn:authors) or from Japan's book
registry, whose record spells the name in kana. A series wrongly held costs a look; one wrongly passed would become
a second id for a work we have. So whatever could not be compared is held.

    python3 tier0/new_series.py --passed                 # after the last gate: this build counts
"""
import collections
import csv
import datetime
import json
import os
import re
import sqlite3
import sys
import time
import unicodedata
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _d in (HERE, os.path.join(ROOT, "schema")):
    if _d not in sys.path:
        sys.path.insert(0, _d)
import dnb_link as L
import release_lists as R

# who says so: the two lists both read the publisher's own page, so together they are one witness
WITNESS = {"lnrelease": "publisher", "mangarelease": "publisher", "prh": "distributor"}
KINDS = ("Manga", "Manhwa", "Manhua", "Light Novel")            # the service's own words for what belongs here
TAG = re.compile(r"\s*\((?:manga|light novel|novel|manhwa|manhua|comic)\)", re.I)
# another edition of a series, or a book about one: never a series of its own
EDITION = re.compile(r"\b(?:omnibus|complete|collect\w*|deluxe|box|edition|anthology|art ?book|art ?works?|art of|illustrat\w*|"
                     r"fan ?book|guide|guidebook|coloring|sampler)\b", re.I)
# what stands where a name should: nobody to compare
NOBODY = re.compile(r"no last name|various(?: artists| authors)?|anonymous|unknown|concept|original(?: story)?|story|art|comic", re.I)
BEGINS = 8                      # a catalogue title this long at the start of a new one holds it ("Ember Vale: The Novel")
APART, BUILDS = 6, 2            # days between two weekly builds that both count; how many a series must pass
PENDING = os.path.join(ROOT, "build", "new-series-waiting.json")
REGISTRY = "https://api.openbd.jp/v1/get?isbn="
BLOCK = 80

# ---- names -----------------------------------------------------------------------------------------------
KANA = dict(zip("アイウエオカキクケコサシスセソタチツテトナニヌネノハヒフヘホマミムメモヤユヨラリルレロワヲンガギグゲゴザジズゼゾダヂヅデドバビブベボパピプペポヴ",
                ("a i u e o ka ki ku ke ko sa shi su se so ta chi tsu te to na ni nu ne no ha hi fu he ho ma mi mu me mo ya yu yo "
                 "ra ri ru re ro wa o n ga gi gu ge go za ji zu ze zo da ji zu de do ba bi bu be bo pa pi pu pe po vu").split()))
SMALL_Y, SMALL_V = {"ャ": "ya", "ュ": "yu", "ョ": "yo"}, dict(zip("ァィゥェォ", "aiueo"))


def latin(kana):
    """'サイガン, リョウヘイ' -> 'saigan ryouhei'. Latin letters pass, anything else is a space."""
    out, double = "", False
    for ch in unicodedata.normalize("NFKC", kana):
        if ch == "ッ":
            double = True
        elif ch in SMALL_Y and out.endswith("i"):
            out = out[:-1] + (SMALL_Y[ch][1:] if out.endswith(("shi", "chi", "ji")) else SMALL_Y[ch])
        elif ch in SMALL_V:
            out = (out[:-1] if out[-1:] in tuple("aiueo") else out) + SMALL_V[ch]
        elif ch != "ー":
            x = KANA.get(ch) or SMALL_Y.get(ch) or (ch.lower() if ch.isascii() and ch.isalpha() else " ")
            out += x[0] + x if double and x != " " else x
            double = False
    return " ".join(out.split())


def person(name):
    """A key two spellings of one name share, kana or Latin letters: accents, long vowels, l / r, the order of the names and the spaces
    between them do not count ('Shoko Yoshida' = 'yoshida shouko'). None when fewer than five letters are left.
    It is loose on purpose: a match only sets a series aside for a look."""
    name = unicodedata.normalize("NFKC", name or "")            # half-width kana too
    name = latin(name) if re.search("[ァ-ヴ]", name) else re.sub(r"\([^()]*\)", " ", name)
    s = "".join(c for c in unicodedata.normalize("NFKD", name) if not unicodedata.combining(c))
    out = ""
    for t in re.split(r"[^a-z]+", s.lower()):
        for a, b in (("tsu", "tu"), ("shi", "si"), ("chi", "ti"), ("fu", "hu"), ("ji", "zi"), ("sh", "sy"), ("ch", "ty"),
                     ("j", "zy"), ("l", "r"), ("mb", "nb"), ("mp", "np")):
            t = t.replace(a, b)
        out += re.sub(r"uu", "u", re.sub(r"oo", "o", re.sub(r"ou|oh(?![aeiou])", "o", t)))
    return "".join(sorted(out)) if len(out) >= 5 else None


def persons(names):
    """The keys of everybody a name field names. Libraries and the service run people together ('A B, C D, E'), and a
    comma also stands between a family and a given name: where it could be either, both readings count."""
    out, s = set(), unicodedata.normalize("NFKC", names or "")
    for text in [re.sub(r"\([^()]*\)", " ", s)] + re.findall(r"\(([^()]*)\)", s):
        for part in re.split(r"\s*(?:&|;|/|\band\b|\bund\b)\s*", text):
            bits = [b.strip() for b in re.split(r"[,、]", part) if b.strip()]
            named = [b for b in bits if not NOBODY.fullmatch(b)]
            if len(named) == len(bits):
                out.add(person(part))
            if len(bits) > 2 or len(named) < len(bits) or any(len(b.split()) > 1 for b in bits):
                out.update(map(person, named))
    return out - {None}


# ---- the works that carry no author ----------------------------------------------------------------------
def unnamed(db):
    """For each work without an author: the ISBN of its earliest Japanese book."""
    return [i for _, i, _ in db.execute(
        """SELECT w.id, v.isbn13, MIN(COALESCE(v.release_date,'9999') || v.id) FROM work w JOIN release_line r ON r.work_id=w.id
           JOIN volume v ON v.release_line_id=r.id WHERE r.market='JP' AND v.isbn13 IS NOT NULL
           AND NOT EXISTS (SELECT 1 FROM claim c WHERE c.entity='work' AND c.entity_id=w.id AND c.field IN ('author','illustrator'))
           GROUP BY w.id ORDER BY w.id""")]


def _ask(isbns):
    with urllib.request.urlopen(urllib.request.Request(REGISTRY + ",".join(isbns), headers={"User-Agent": R.UA}), timeout=60) as r:
        return json.loads(r.read().decode("utf8"))


def readings(isbns, cache=None, ask=None, pause=1.2):
    """{isbn: [the kana readings of its makers' names]} from the registry (openBD), kept once it
    names somebody (records are filled in later). None when one could not be asked: then some work's author is
    unknown to this build."""
    path = os.path.join(cache or R.CACHE, "readings.json")
    try:
        with open(path, encoding="utf8") as f:
            have = json.load(f)
    except (OSError, ValueError):
        have = {}
    new = [i for i in dict.fromkeys(isbns) if not have.get(i)]
    if new and R.OFFLINE and ask is None:
        return None
    try:
        for k in range(0, len(new), BLOCK):
            if k:
                time.sleep(pause)
            part = new[k:k + BLOCK]
            answers = (ask or _ask)(part)
            if len(answers) != len(part):
                raise ValueError("%d answers to %d questions" % (len(answers), len(part)))
            for i, a in zip(part, answers):
                people = (((a or {}).get("onix") or {}).get("DescriptiveDetail") or {}).get("Contributor") or []
                have[i] = [n for n in ((p.get("PersonName") or {}).get("collationkey") for p in people) if n]
    except Exception as e:
        print("::warning::the registry did not answer (%s): new series are not judged in this build" % type(e).__name__)
        return None
    if new:
        _put(path, have)
    return {i: have.get(i) or [] for i in isbns}


def _put(path, value):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".new", "w", encoding="utf8") as f:
        json.dump(value, f, ensure_ascii=False, sort_keys=True)
    os.replace(path + ".new", path)


def _list(value):
    try:
        v = json.loads(value)
    except ValueError:
        v = value
    return [str(x) for x in v] if isinstance(v, list) else [str(v)]


def people(db, read):
    """{a person's key: the works they made}, over every work of the catalogue. `read`: readings()."""
    out = collections.defaultdict(set)
    for w, v in db.execute("SELECT entity_id, value FROM claim WHERE entity='work' AND field IN ('author','illustrator')"):
        for k in set().union(*map(persons, _list(v))):
            out[k].add(w)
    for w, names in (_library_makers(db) or {}).items():
        for k in set().union(*map(persons, names)):
            out[k].add(w)
    for i, names in (read or {}).items():
        for w, in db.execute("""SELECT DISTINCT r.work_id FROM volume v JOIN release_line r ON r.id=v.release_line_id
                                WHERE v.isbn13=? AND r.market='JP'""", (i,)) if names else ():
            for k in set().union(*map(persons, names)):
                out[k].add(w)
    return out


def _library_makers(db):
    """{work: [names]} stage 3f left; None when it left nothing: its works' makers are unknown to this build."""
    row = db.execute("SELECT value FROM meta WHERE key='krcn:authors'").fetchone()
    return json.loads(row[0]) if row else None


# ---- the series ------------------------------------------------------------------------------------------
def groups(db):
    """The lines no English line is (stage 3g), those that share a book together -> [{"lines": [(source, name,
    publisher)], "books": {isbn: (number, day)}, "met": a book of them is in the catalogue}]."""
    lines = {k: (s, n, p) for k, s, n, p in db.execute(
        "SELECT key, source, name, publisher FROM list_line WHERE rl_id IS NULL ORDER BY key")}
    books, met, by = collections.defaultdict(dict), set(), collections.defaultdict(list)
    for k, n, i, d, fate in db.execute("SELECT line_key, number, isbn13, release_date, fate FROM list_member ORDER BY line_key, isbn13"):
        if k in lines:
            books[k][i] = (n, d)
            by[i].append(k)
            if fate != "not_added":
                met.add(k)
    root = {}

    def find(x):
        while root.setdefault(x, x) != x:
            x = root[x]
        return x
    for ks in by.values():
        for k in ks[1:]:
            root[find(k)] = find(ks[0])
    together = collections.defaultdict(list)
    for k in lines:
        together[find(k)].append(k)
    return [{"lines": [lines[k] for k in ks], "books": {i: v for k in ks for i, v in books[k].items()}, "met": bool(met & set(ks))}
            for ks in together.values()]


def judge(db, facts, read, library=None):
    """Every manga or light novel series the sources have and the catalogue has no English line for ->
    [{"name", "verdict", "works", "sources", "authors", "isbns", "first", "last"}], by name.

    `facts`: the title service's (prh_titles.facts); `read`: readings(), None when the registry did not answer;
    `library`: {isbn: {"authors", "titles": original titles, "id", "prelim"}} of records the library made itself; one
    made before the book was out (`prelim`) says what the publisher announced, so it is no second witness.

    'overlaps'      a book of it is on an English line already;
    'known'         its title, or the original title a library gives, is a work of the catalogue;
    'title_like'    a title of the catalogue begins its title: a spin-off, or the work's novel;
    'author_known'  a maker of it made a work of the catalogue: another book, or this one under another title;
    'edition'       an omnibus, a box, an art book, by its name;
    'one_source'    a single witness (WITNESS, or a library's record);
    'uncheckable'   no maker's name, or no title, that can be compared;
    'unchecked'     it would pass, but the registry did not answer or stage 3f left no makers;
    'ready'         none of these."""
    fact, library = {f["isbn"]: f for f in facts}, library or {}
    idx, made = L.Index(db, every=True), people(db, read)
    checked = read is not None and _library_makers(db) is not None
    begins = {k for k in list(idx.official) + list(idx.alias) if len(k) >= BEGINS}
    english = {i for i, in db.execute("""SELECT v.isbn13 FROM volume v JOIN release_line r ON r.id=v.release_line_id
                                         WHERE r.market='EN' AND v.isbn13 IS NOT NULL""")}.union(*R.claimed_isbns(db).values())
    out = []
    for g in groups(db):
        isbns, sources = sorted(g["books"]), {s for s, _, _ in g["lines"]}
        fs, recs = [fact[i] for i in isbns if i in fact], [library[i] for i in isbns if i in library]
        if not sources & {"lnrelease", "mangarelease"} and not any(f.get("kind") in KINDS for f in fs):
            continue
        names = sorted({TAG.sub("", n).strip() for _, n, _ in g["lines"]})
        authors = list(dict.fromkeys(a for r in fs + recs for a in r.get("authors") or []))
        orig = sorted({t for r in recs for t in r["titles"]})
        witnesses = sorted({WITNESS[s] for s in sources} | ({"library"} if any(not r["prelim"] for r in recs) else set()))
        tier, work, candidates, _ = L.link(idx, names + orig, authors, orig=orig, name=names[0])
        makers = set().union(*map(persons, authors))
        same = sorted(set().union(*[made.get(k, set()) for k in makers]))
        ks = L.keys(names + orig)
        like = sorted({w for k in ks for n in range(BEGINS, len(k)) if k[:n] in begins
                       for w in idx.official.get(k[:n], set()) | idx.alias.get(k[:n], set())})
        verdict, works = (("overlaps", []) if g["met"] or english & set(isbns)
                          else ("known", [work] if work else sorted(candidates)) if tier != "none" else ("title_like", like) if like
                          else ("author_known", same) if same else ("edition", []) if any(map(EDITION.search, names))
                          else ("one_source", []) if len(witnesses) < 2 else ("uncheckable", []) if not makers or not ks
                          else ("ready", []) if checked else ("unchecked", []))
        days = sorted(d for _, d in g["books"].values() if d)
        out.append({"name": names[0], "verdict": verdict, "works": works, "sources": witnesses, "authors": authors, "isbns": isbns,
                    "first": days[0] if days else None, "last": days[-1] if days else None})
    return sorted(out, key=lambda g: (g["name"].casefold(), g["isbns"]))


def wait(series, path, day, pending):
    """Give each series `passed`: in how many weekly builds before this one it was ready, without a build in between
    in which it was not. `day`: the one its sources were read on, so a build from a kept copy counts for nothing new.
    The list is kept by book: a new spelling changes nothing; a book that was not there before starts the count again,
    since the series it was judged with may not have been this one. What this build adds goes to `pending`."""
    try:
        with open(path, encoding="utf8") as f:
            seen = {i: list(days) for i, days in json.load(f).items()}
    except (OSError, ValueError, AttributeError, TypeError):
        seen = {}
    now, then = datetime.date.fromisoformat(day), {}
    for g in series:
        mine = min((seen.get(i, []) for i in g["isbns"]), key=len)
        g["passed"] = len([d for d in mine if d < day]) if g["verdict"] == "ready" else 0
        if g["verdict"] == "ready" and (not mine or (now - datetime.date.fromisoformat(mine[-1])).days >= APART):
            mine = mine + [day]
        if g["verdict"] in ("ready", "unchecked") and mine:
            then.update((i, mine) for i in g["isbns"])
    _put(pending, then)
    return series


def settle(pending, path):
    """The build passed every gate: what it added to the waiting list counts."""
    if os.path.exists(pending):
        with open(pending, encoding="utf8") as f:
            _put(path, json.load(f))
        os.remove(pending)


# ---- the stage -------------------------------------------------------------------------------------------
def library_records():
    """{isbn: {"authors", "titles", "id", "prelim"}} from the Library of Congress records stage 3f has just read, served from
    the cache: only records the library made itself (docs/krcn-design.md R4)."""
    import dnb_marc as M
    import loc_marc as LM
    import loc_sru as LS
    LS.LOC.offline, LS.REPORT = True, None
    out = {}
    for prelim, rid, r in sorted(((LM.is_prelim(r), rid, r) for rid, r in LS.enumerate_loc(verbose=False)[0].items()), key=lambda t: t[:2]):
        if LM.is_dlc(r):
            rec = {"authors": LM.creators(r), "titles": sorted(set(LM.original_titles(r) + LM.native_titles(r))), "id": rid,
                   "prelim": prelim}
            for v in M.subs(r, "020", "a") + M.subs(r, "020", "z"):
                i = R._isbn(re.sub(r"[^0-9Xx]", "", (v.split() or [""])[0]))
                if i:
                    out.setdefault(i, rec)
    return out


def run(dbpath, facts=None, library=None, ask=None, cache=None, listing=None, pending=None, pause=1.2):
    """The stage -> the judged series. The catalogue is opened read-only."""
    import prh_titles
    cache = cache or R.CACHE
    db = sqlite3.connect("file:%s?mode=ro" % os.path.abspath(dbpath), uri=True)
    if facts is None:
        got = R.kept("prh", prh_titles.FILES, cache)
        facts = json.loads(got["text"][prh_titles.FILES[0]]) if got else []
    series = judge(db, facts, readings(unnamed(db), cache, ask, pause), library_records() if library is None else library)
    read_on = [json.loads(v)["fetched"][:10] for v, in db.execute("SELECT value FROM meta WHERE key LIKE 'release_list:%'")]
    db.close()
    wait(series, os.path.join(cache, "waiting.json"), min(read_on, default=datetime.date.today().isoformat()), pending or PENDING)
    with open(listing or os.path.join(ROOT, "build", "new-series.tsv"), "w", encoding="utf8", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(("verdict", "passed", "name", "books", "first", "last", "sources", "authors", "works", "isbns"))
        for g in sorted(series, key=lambda g: (g["verdict"] != "ready", g["verdict"], g["name"].casefold())):
            w.writerow((g["verdict"], g["passed"], g["name"], len(g["isbns"]), g["first"], g["last"], " ".join(g["sources"]),
                        "; ".join(g["authors"]), " ".join(g["works"]), " ".join(g["isbns"])))
    return series


def report(series):
    n, books = collections.Counter(g["verdict"] for g in series), collections.Counter()
    for g in series:
        books[g["verdict"]] += len(g["isbns"])
    print("   series without an English line: %s" % (", ".join("%s %d (%d books)" % (k, n[k], books[k]) for k in sorted(n)) or "none"))
    print("   ready and through %d weekly builds: %d (nothing is added: docs/release-lists-design.md §10)" % (
        BUILDS, sum(g["passed"] >= BUILDS for g in series)))


if __name__ == "__main__" and sys.argv[1:] == ["--passed"]:
    settle(PENDING, os.path.join(R.CACHE, "waiting.json"))
elif __name__ == "__main__":
    report(run(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "build", "opentome.db")))
