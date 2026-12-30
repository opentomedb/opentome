"""Stage 3g: English print volumes from the release lists (docs/release-lists-design.md).

    python3 tier0/release_lists.py <pipeline db>            # after 3f, before the enrichment (stage 4)

Two release lists and one publisher's data service (tier0/prh_titles.py) go through the same steps. A release list
is a public, MIT-licensed table of English-language volumes that its maintainers build every day
from publisher and store pages: one published row per book (books.csv) and, behind it, the raw rows each page
gave (info.csv). This stage reads the two files, never a publisher's or a store's page.

What it takes (the row rule, design §2): a published PRINT row, with a whole or .5 volume number, a valid English
ISBN and a real day, whose ISBN and day the list read on the publisher's OWN site -- the raw row of that site's
own scraper carries both. Rows the list filled from a store, a distributor or an aggregator are left out, and so
are the publishers whose sites are not in the list's `sites` table.

What it does with a row (design §3): the list's lines (publisher + title) attach to an English line the catalogue
already has by shared ISBNs, the German round's majority rule. On that line a volume the catalogue lacks is
created; a volume it has by number without an ISBN gains the ISBN; everything else is only recorded.

Days (design §4): on a volume the catalogue already has, the list's day is a claim unless an article, a correction
or an override gives a date that disagrees with it -- then nothing is claimed and the difference is recorded. The
resolver ranks a list below every article and library, above Open Library. No line and no work is created here
(design §8: later rounds).
"""
import collections
import csv
import datetime
import hashlib
import io
import json
import os
import re
import sqlite3
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _d in (HERE, os.path.join(ROOT, "schema")):
    if _d not in sys.path:
        sys.path.insert(0, _d)
import isbn as I
import krcn_identity as KI
from load import LICENCE, _id

# The lists, and for each the publishers whose OWN site its scraper reads and whose terms let a program read it
# (docs/release-lists-design.md §2, checked 2026-12-29): {the list's name for that scraper: the site's host}.
LISTS = {
    "lnrelease": {
        "repo": "LNRelease/lnrelease.github.io", "branch": "main",
        "min_rows": 1000,       # a read with fewer usable books is a broken read (2,800 on 2026-12-29)
        # NOT here, and why (design §2): J-Novel Club (the list reads its data service, whose robots.txt turns every
        # robot away), VIZ, TOKYOPOP, Hanashi Media, Square Enix, Denpa, Udon (their terms forbid robots or scraping),
        # Kodansha USA, Dark Horse, Titan, Ablaze (terms not readable), and every store, distributor and aggregator.
        "sites": {"Yen Press": "yenpress.com", "Seven Seas Entertainment": "sevenseasentertainment.com",
                  "One Peace Books": "onepeacebooks.com", "Cross Infinite World": "crossinfworld.com"},
    },
    # the same engine for manga, manhwa and manhua (approved by the maintainer 2026-12-29)
    "mangarelease": {
        "repo": "mangarelease/mangarelease.github.io", "branch": "main",
        "min_rows": 4000,       # 9,900 on 2026-12-29
        # NOT here: Penguin Random House (a distributor; its books belong to its own data service), VIZ, Dark Horse,
        # J-Novel Club, Udon, Denpa, Ablaze, Square Enix (as above) and the stores (Crunchyroll, Amazon).
        "sites": {"Yen Press": "yenpress.com", "Seven Seas Entertainment": "sevenseasentertainment.com",
                  "One Peace Books": "onepeacebooks.com"},
    },
    # not a list but read the same way (approved by the maintainer 2026-12-29): Penguin Random House's title data
    # service, tier0/prh_titles.py. The divisions that sell manga and light novels; their other titles never share a
    # book with a line of the catalogue.
    "prh": {
        "divisions": {"EA": "Kodansha Comics", "DJ": "Kodansha USA", "H3": "Seven Seas", "FY": "Square Enix",
                      "HC": "Tokyopop", "EK": "Dark Horse", "DQ": "Titan", "HA": "Wattpad WEBTOON"},
        "page": 1000, "min_rows": 6000,     # 10,800 on 2026-12-29
        "sites": {"Penguin Random House": "penguinrandomhouse.com"},
    },
}
FILES = ("books.csv", "info.csv")
RAW = "https://raw.githubusercontent.com/%s/%s/%s"
UA = ("OpenTome/0.1 (open manga/light-novel catalogue; reads release lists once a week; "
      "https://github.com/opentomedb/opentome)")
CACHE = os.environ.get("LISTS_CACHE", os.path.join(ROOT, ".cache", "release-lists"))
REFRESH_DAYS = float(os.environ.get("LISTS_REFRESH_DAYS", "6") or 6)
OFFLINE = os.environ.get("LISTS_OFFLINE") == "1"
NOW = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
# an existing date of one of these stands in the list's way: the list's other day is recorded, never claimed
ARTICLE_SOURCES = ("wikipedia", "publisher", "correction")

STAGING_DDL = """
CREATE TABLE IF NOT EXISTS list_line (        -- one row per line of a release list, attached or not
    key TEXT PRIMARY KEY,                     -- '<list>:<publisher>|<title>', folded
    source TEXT NOT NULL,                     -- the list
    name TEXT, publisher TEXT, n_volumes INTEGER,
    role TEXT,                                -- attached | numbering | sibling | NULL (no English line shares a book)
    rl_id TEXT,                               -- the existing line it is, or shares books with
    shared INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS list_member (      -- one row per book of a line
    source TEXT NOT NULL, line_key TEXT NOT NULL, number TEXT NOT NULL, isbn13 TEXT NOT NULL,
    release_date TEXT, url TEXT,
    fate TEXT NOT NULL,                       -- release_lists.plan()
    volume_id TEXT,                           -- the volume it is: made, filled or met (NULL: none)
    date_note TEXT,                           -- created | filled | claimed | differs:<the catalogue's date> | NULL
    isbn_filled INTEGER NOT NULL DEFAULT 0,   -- 1: the volume's empty ISBN column was filled from this row
    PRIMARY KEY (line_key, number, isbn13));
"""

PRINT = ("Physical", "Paperback", "Hardcover", "Hardback")     # the lists' print formats
NUMBER = re.compile(r"(\d{1,4})(?:\.([05]))?")
DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
HOST = re.compile(r"https://(?:www\.)?([a-z0-9.-]+)/")
MAX_AHEAD = 730                 # days: tier2/clean.py and resolve.py write_back drop a date further out


def number(s):
    """The list's volume number as the catalogue writes one: '7', '4.5'. None for a range, a label, another decimal
    (a part of a volume: '4.1'), anything else."""
    m = NUMBER.fullmatch((s or "").strip())
    if not m:
        return None
    whole, half = str(int(m.group(1))), m.group(2)
    return whole if half in (None, "0") else "%s.%s" % (whole, half)


def _num_key(n):
    return float(n)


def host(url):
    """The host of an https page, without www. ('' for anything else): as strict as the contract gate's
    (export/test_artifact.py _host), so a link the gate would refuse is a skipped row, never a failed build."""
    m = HOST.match((url or "").strip())
    return m.group(1) if m else ""


def _isbn(s):
    """-> the 13 digits when they are an ISBN with a right check digit, else None."""
    i13, i10 = I.normalise_isbn(s)
    if i10 and sum((10 - k) * (10 if ch in "Xx" else int(ch)) for k, ch in enumerate(i10)) % 11:
        return None         # normalise_isbn computes a new check digit: a mistyped ISBN-10 would become another book's
    return i13 if i13 and I.isbn13_check(i13) else None


def _day(s):
    """-> the day when it is one a calendar has, after 1900 (the lists write 0001-01-01 for 'no date')."""
    s = (s or "").strip()
    if not DAY.fullmatch(s):
        return None
    try:
        d = datetime.date.fromisoformat(s)
    except ValueError:
        return None
    return s if d.year >= 1900 else None


def read_rows(books_text, info_text, sites):
    """The published rows this stage may use -> (rows, skipped).

    `sites`: {the list's name for a publisher's own scraper: that publisher's host}. A published row counts when
    a raw row of the scraper that owns the row's host has the same link, ISBN and day. `skipped` counts the rest
    by the first reason that applies."""
    horizon = (datetime.date.today() + datetime.timedelta(days=MAX_AHEAD)).isoformat()
    owner = {h: name for name, h in sites.items()}
    own = collections.defaultdict(set)              # link -> {(isbn, day)} its site's own scraper recorded
    for r in csv.reader(io.StringIO(info_text)):
        if len(r) < 9:
            continue
        link, source = r[1].strip(), r[2].strip()
        if owner.get(host(link)) == source:
            own[link].add((_isbn(r[7]), r[8].strip()))
    rows, skipped = [], collections.Counter()
    for r in csv.reader(io.StringIO(books_text)):
        if len(r) < 8:
            skipped["malformed"] += 1
            continue
        key, link, publisher, title, vol, fmt, isbn, day = (x.strip() for x in r[:8])
        if fmt not in PRINT:
            skipped["not_print"] += 1
        elif link not in own:
            skipped["not_own_site"] += 1
        elif number(vol) is None:
            skipped["no_number"] += 1
        elif _isbn(isbn) is None:
            skipped["bad_isbn"] += 1
        elif I.isbn_market(_isbn(isbn)) != "EN":
            skipped["foreign_isbn"] += 1
        elif _day(day) is None:
            skipped["no_date"] += 1
        elif day > horizon:
            skipped["too_far"] += 1             # a placeholder; claimed, it would empty the date another source gives
        elif (_isbn(isbn), day) not in own[link]:
            skipped["not_confirmed"] += 1
        else:
            rows.append({"series": key, "url": link, "publisher": publisher, "title": title, "number": number(vol),
                         "format": fmt, "isbn": _isbn(isbn), "date": day})
    return rows, skipped


def _fold(s):
    return " ".join((s or "").split()).casefold()


def _edition(vols):
    """Of a list's books under one number of one line, the ISBN that is the volume: the one published first, of a
    hardcover and a paperback on one day the paperback. So a later binding or printing moves nothing: the volume made
    while the first was the only one keeps its id, ISBN and day. None when two are left: the list does not say."""
    rank = lambda v: (v["date"], bool(re.match("hard", v["format"] or "", re.I)))
    first = [v["isbn"] for v in vols if rank(v) == min(map(rank, vols))]
    return first[0] if len(first) == 1 else None


def lines(rows, source):
    """The list's lines, one per publisher and title, each with its volumes in number order.

    A volume is marked `unsure` when the list itself does not settle where the book belongs: 'two_numbers' (one
    ISBN under two numbers of the line), 'two_editions' (another ISBN of the same number is the volume: _edition),
    'two_lines' (one ISBN in two of the list's lines). Such a book is never created."""
    by, first = collections.defaultdict(dict), {}
    for r in sorted(rows, key=lambda r: (_fold(r["publisher"]), _fold(r["title"]), _num_key(r["number"]), r["isbn"])):
        k = "%s:%s|%s" % (source, _fold(r["publisher"]), _fold(r["title"]))
        first.setdefault(k, r)
        by[k].setdefault((r["number"], r["isbn"]), r)
    in_lines = collections.Counter(i for k in by for i in {i for _, i in by[k]})
    out = []
    for k in sorted(by):
        vols = [dict(r) for r in by[k].values()]
        under = collections.defaultdict(list)
        for v in vols:
            under[v["number"]].append(v)
        volume = {n: _edition(vs) for n, vs in under.items()}
        isbns = collections.Counter(v["isbn"] for v in vols)
        for v in vols:
            v["unsure"] = ("two_numbers" if isbns[v["isbn"]] > 1 else "two_editions" if volume[v["number"]] != v["isbn"]
                           else "two_lines" if in_lines[v["isbn"]] > 1 else None)
        vols.sort(key=lambda v: (_num_key(v["number"]), v["isbn"]))
        out.append({"key": k, "source": source, "name": first[k]["title"], "publisher": first[k]["publisher"],
                    "vols": vols, "role": None, "target": None, "shared": 0})
    return out


def held(v, E, e_isbn, x=None):
    """The existing volume that carries the book's ISBN -> (line, volume id, its number) or None: one of line `x`
    before any other line's, and in a line the one under the list's own number before another. An ISBN copied down
    onto two rows is on both, and e_isbn knows only one of them."""
    hit = e_isbn.get(v["isbn"])
    if not hit:
        return None
    for rid in ([x] if x else []) + [hit[0]]:
        on = sorted((num != v["number"], vid, num) for num, (vid, i) in E[rid]["vols"].items() if i == v["isbn"])
        if on:
            return rid, on[0][1], on[0][2]
    return None


def attach(lines_, E, e_isbn):
    """Which English line each list line is (tier0/build_dnb.py assign_roles' test; E, e_isbn as
    tier0/krcn_identity.py existing_lines returns them). Sets on every line:

    role 'attached'  -- it shares an ISBN with an existing line `target`, and the shared books are at least half of
                        the smaller side's ISBN-bearing volumes; every shared book has the same number on both;
         'numbering' -- the same, but a shared book is numbered otherwise there: the line may add nothing;
         'sibling'   -- another list line shares more with the same target: it may add nothing either;
         None        -- no existing line (a later round's)."""
    best = collections.defaultdict(list)
    for ln in lines_:
        ln["role"], ln["target"], ln["shared"] = None, None, 0
        shared = collections.Counter(e_isbn[v["isbn"]][0] for v in ln["vols"] if v["isbn"] in e_isbn)
        if not shared:
            continue
        x, n = max(shared.items(), key=lambda kv: (kv[1], len(E[kv[0]]["vols"]), kv[0]))
        mine = len({v["isbn"] for v in ln["vols"]})
        theirs = sum(1 for _, i in E[x]["vols"].values() if i)
        if 2 * n >= min(mine, theirs):
            best[x].append((n, ln))
    for x, cands in best.items():
        cands.sort(key=lambda t: (-t[0], t[1]["key"]))
        for k, (n, ln) in enumerate(cands):
            ln["target"], ln["shared"] = x, n
            if k:
                ln["role"] = "sibling"
                continue
            on = [(held(v, E, e_isbn, x), v["number"]) for v in ln["vols"]]
            same = all(h[2] == number_ for h, number_ in on if h and h[0] == x)
            ln["role"] = "attached" if same else "numbering"


def plan(ln, E, e_isbn, claimed=None, on_claim=None):
    """What becomes of each volume of a list line -> [(volume, fate, the existing volume's id or None)].
    `claimed`: {volume id: the ISBNs its claims give} -- a row can be without an ISBN while a source names one;
    `on_claim`: the same the other way round, {ISBN: the volumes whose claims give it}.

    'attached'      the book is a volume of the line's target already, under the same number;
    'elsewhere'     the book is a volume of another existing line, under the same number;
    'other_number'  an existing volume carries the ISBN under another number: one of the two is wrong, or an ISBN was
                    copied down a column. Reported: a day written there could be another volume's;
    'not_added'     the line is not attached (no target, a sibling, numbered otherwise): nothing is created;
    the volume's `unsure` reason: the list does not settle where the book belongs;
    'claimed_elsewhere'  no row carries the ISBN, but a claim gives it to another volume: reported, nothing is made;
    'filled'        the target has the number without an ISBN, and no source gives it another: it gains this one;
    'number_clash'  the target has the number with another ISBN (an e-book's, a later printing's), in its row or in
                    a claim: reported;
    'created'       the target lacks the number: a new volume."""
    x = ln["target"]
    have = E[x]["vols"] if x else {}
    out = []
    for v in ln["vols"]:
        hit = held(v, E, e_isbn, x)
        others = sorted(set((on_claim or {}).get(v["isbn"], ())) - {have.get(v["number"], (None,))[0]})
        if hit:
            out.append((v, "other_number" if hit[2] != v["number"] else "attached" if hit[0] == x else "elsewhere", hit[1]))
        elif ln["role"] != "attached":
            out.append((v, "not_added", None))
        elif v["unsure"]:
            out.append((v, v["unsure"], None))
        elif others:
            out.append((v, "claimed_elsewhere", others[0]))
        elif v["number"] in have:
            vid, isbn = have[v["number"]]
            other = (claimed or {}).get(vid, set()) - {v["isbn"]}
            out.append((v, "number_clash" if isbn or other else "filled", vid))
        else:
            out.append((v, "created", None))
    return out


# ---- the files -------------------------------------------------------------------------------------------
def _get(url, ua):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": ua}), timeout=60) as r:
        return r.read()


def _age_days(then, now):
    return (datetime.datetime.fromisoformat(now) - datetime.datetime.fromisoformat(then)).total_seconds() / 86400


def _paths(name, files, cache):
    cache = cache or CACHE
    return os.path.join(cache, name + ".json"), {f: os.path.join(cache, "%s-%s" % (name, f)) for f in files}


def _texts(raw, fetched):
    return {"text": {f: raw[f].decode("utf8") for f in raw}, "fetched": fetched, "stale": False, "why": None,
            "sha256": {f: hashlib.sha256(raw[f]).hexdigest() for f in raw}}


def kept(name, files, cache=None):
    """The kept copy of a source's files, or None. One that does not match its state file counts as not kept."""
    state_path, paths = _paths(name, files, cache)
    try:
        with open(state_path, encoding="utf8") as f:
            state = json.load(f)
        raw = {}
        for f, p in paths.items():
            with open(p, "rb") as body:
                raw[f] = body.read()
        got = _texts(raw, state["fetched"])
        return got if got["sha256"] == state["sha256"] else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def keep(name, files, ask, usable, min_rows, cache=None, now=None, offline=None, refresh_days=None):
    """A source's files, asked for (`ask() -> {file: bytes}`) at most once in `refresh_days`: the weekly build reads
    fresh ones, a rebuild the same day the kept copy. -> {"text": {file: str}, "sha256": {file: hex}, "fetched": iso
    time, "stale": bool, "why": text}.

    New files replace the kept ones only when they are usable: they arrived, are text, and hold at least `min_rows`
    books (`usable(text) -> int`) and half of what the kept copy holds -- an error page or an emptied file would take
    every volume the source made with it. Otherwise the kept copy is read and `stale` / `why` say so; with nothing
    kept it is an error. LISTS_OFFLINE=1 never asks."""
    now = now or NOW
    offline = OFFLINE if offline is None else offline
    refresh_days = REFRESH_DAYS if refresh_days is None else refresh_days
    state_path, paths = _paths(name, files, cache)

    def put(path, body):
        with open(path + ".new", "wb") as out:
            out.write(body)
        os.replace(path + ".new", path)

    have = kept(name, files, cache)
    if have and (offline or _age_days(have["fetched"], now) < refresh_days):
        return have
    if offline:
        raise RuntimeError("LISTS_OFFLINE=1 and no kept copy of the %s files" % name)
    try:
        raw = ask()
        new = _texts(raw, now)
        n, floor = usable(new["text"]), max(min_rows, (usable(have["text"]) + 1) // 2 if have else 0)
        why = None if n >= floor else "%d usable books, at least %d expected" % (n, floor)
    except Exception as e:      # no route, a timeout, an HTTP error, bytes that are not text
        why = "%s: %s" % (type(e).__name__, e)
    if why:
        if have:
            return dict(have, stale=True, why=why)
        raise RuntimeError("the %s files could not be used (%s) and no copy is kept" % (name, why))
    os.makedirs(os.path.dirname(state_path), exist_ok=True)
    for f in files:
        put(paths[f], raw[f])
    put(state_path, json.dumps({"fetched": now, "sha256": new["sha256"]}).encode("utf8"))    # last: it vouches for them
    return new


def fetch(name, cfg, cache=None, get=None, now=None, offline=None, refresh_days=None):
    """A list's two files -> {"books", "info", "sha256", "fetched", "stale", "why"}, under keep()'s rules."""
    get = get or _get
    got = keep(name, FILES, lambda: {f: get(RAW % (cfg["repo"], cfg["branch"], f), UA) for f in FILES},
               lambda text: len(read_rows(text["books.csv"], text["info.csv"], cfg["sites"])[0]),
               cfg.get("min_rows", 1), cache, now, offline, refresh_days)
    text = got.pop("text")
    return dict(got, books=text["books.csv"], info=text["info.csv"])


# ---- the catalogue ---------------------------------------------------------------------------------------
def _claim(c, vid, field, value, source, url):
    c.execute("""INSERT OR REPLACE INTO claim (entity,entity_id,field,value,source,source_url,licence,retrieved_at)
                 VALUES('volume',?,?,?,?,?,?,?)""", (vid, field, str(value), source, url, LICENCE[source], NOW))


def _as_claimed(day):
    """The list's day as the catalogue claims a date: a January 1st is a bare year (tier2/resolve.py write_back)."""
    return (day[:4], "year") if day.endswith("-01-01") else (day, "day")


def _agree(a, b):
    """Do two dates agree at the coarser one's precision (tier2/resolve.py _compatible)?"""
    a, b = _as_claimed(a)[0] if len(a) == 10 else a, _as_claimed(b)[0] if len(b) == 10 else b
    n = min(len(a), len(b))
    return n > 0 and a[:n] == b[:n]


def _in_the_way(c, vid, day):
    """The date of an article, a correction or a hand-made override that says another day than the list -> that
    date, else None. A library's year and a source that comes later do not stand in the way: the resolver ranks."""
    ov = c.execute("SELECT value FROM override WHERE entity='volume' AND entity_id=? AND field='release_date'",
                   (vid,)).fetchone()
    if ov:
        return None if _agree(ov[0], day) else ov[0]
    for (value,) in c.execute("""SELECT value FROM claim WHERE entity='volume' AND entity_id=? AND field='release_date'
                                 AND source IN (%s) ORDER BY source, via""" % ",".join("?" * len(ARTICLE_SOURCES)),
                              (vid, *ARTICLE_SOURCES)):
        if not _agree(value, day):
            return value
    return None


def unload(c):
    """Remove what a previous run of this stage wrote, so a rerun is a clean reload."""
    try:
        made = [r[0] for r in c.execute("SELECT volume_id FROM list_member WHERE fate='created'")]
        isbn_filled = [r[0] for r in c.execute("SELECT volume_id FROM list_member WHERE isbn_filled=1")]
        date_filled = [r[0] for r in c.execute("SELECT volume_id FROM list_member WHERE date_note='filled'")]
        sources = [r[0] for r in c.execute("SELECT DISTINCT source FROM list_line")]
    except sqlite3.OperationalError:
        return
    c.executemany("UPDATE volume SET isbn13=NULL WHERE id=?", [(v,) for v in isbn_filled])
    c.executemany("""UPDATE volume SET release_date=NULL, release_date_precision=NULL, release_date_type='unknown'
                     WHERE id=?""", [(v,) for v in date_filled])
    c.executemany("DELETE FROM volume WHERE id=?", [(v,) for v in made])
    for s in sorted(set(sources) | set(LISTS)):
        c.execute("DELETE FROM claim WHERE source=?", (s,))
        c.execute("DELETE FROM meta WHERE key=?", ("release_list:" + s,))
    c.execute("DELETE FROM list_line")
    c.execute("DELETE FROM list_member")


def claimed_isbns(db, market="EN"):
    """{volume id: the ISBNs its claims give}, for the market's volumes."""
    out = collections.defaultdict(set)
    for vid, value in db.execute("""SELECT c.entity_id, c.value FROM claim c JOIN volume v ON v.id=c.entity_id
                                    JOIN release_line rl ON rl.id=v.release_line_id
                                    WHERE c.entity='volume' AND c.field='isbn13' AND rl.market=?""", (market,)):
        out[vid].add(_isbn(value) or value)
    return out


def load(db, source, lines_, E, e_isbn, claimed=None):
    """Write one list's lines: the volumes it creates, the ISBNs and days it fills, its claims, its record.
    -> {"fates": {fate: n}, "dates": {note: n}, "roles": {role: n}}."""
    c = db.cursor()
    on_claim = collections.defaultdict(set)
    for vid, isbns in (claimed or {}).items():
        for i in isbns:
            on_claim[i].add(vid)
    fates, dates, roles = collections.Counter(), collections.Counter(), collections.Counter()
    for ln in lines_:
        roles[ln["role"] or "none"] += 1
        c.execute("INSERT OR REPLACE INTO list_line VALUES(?,?,?,?,?,?,?,?)",
                  (ln["key"], source, ln["name"], ln["publisher"], len(ln["vols"]), ln["role"], ln["target"], ln["shared"]))
        for v, fate, vid in plan(ln, E, e_isbn, claimed, on_claim):
            note, isbn_filled = None, 0
            value, precision = _as_claimed(v["date"])
            if fate == "created":
                vid, note = _id("v_", ln["target"], v["number"]), "created"
                c.execute("""INSERT INTO volume (id,release_line_id,number,isbn13,release_date,release_date_precision,
                             release_date_type,created_at,updated_at) VALUES(?,?,?,?,?,?,'on_sale',?,?)""",
                          (vid, ln["target"], v["number"], v["isbn"], value, precision, NOW, NOW))
                _claim(c, vid, "isbn13", v["isbn"], source, v["url"])
                _claim(c, vid, "release_date", value, source, v["url"])
                _claim(c, vid, "volume_number", v["number"], source, v["url"])
            elif fate in ("attached", "elsewhere", "filled"):
                if fate == "filled":
                    c.execute("UPDATE volume SET isbn13=? WHERE id=?", (v["isbn"], vid))
                    isbn_filled = 1
                _claim(c, vid, "isbn13", v["isbn"], source, v["url"])
                other = _in_the_way(c, vid, v["date"])
                if other:
                    note = "differs:" + other
                else:
                    _claim(c, vid, "release_date", value, source, v["url"])
                    note = "claimed"
                    dated, by_hand = c.execute("""SELECT release_date, EXISTS(SELECT 1 FROM override o WHERE o.entity='volume'
                                                  AND o.entity_id=v.id AND o.field='release_date') FROM volume v
                                                  WHERE id=?""", (vid,)).fetchone()
                    if not dated and not by_hand:
                        c.execute("""UPDATE volume SET release_date=?, release_date_precision=?, release_date_type='on_sale'
                                     WHERE id=?""", (value, precision, vid))
                        note = "filled"
            if v.get("pages") and fate in ("created", "attached", "elsewhere", "filled"):
                _claim(c, vid, "page_count", v["pages"], source, v["url"])
            fates[fate] += 1
            if note:
                dates[note.split(":")[0]] += 1
            c.execute("INSERT OR REPLACE INTO list_member VALUES(?,?,?,?,?,?,?,?,?,?)",
                      (source, ln["key"], v["number"], v["isbn"], v["date"], v["url"], fate, vid, note, isbn_filled))
    return {"fates": dict(fates), "dates": dict(dates), "roles": dict(roles)}


def run(dbpath, lists=None, texts=None):
    """The stage. `texts`: {list: fetch()'s result} for the tests; else each list's files are read (fetch). A source
    whose reader returns None (no key and no kept copy) is reported and left out."""
    import prh_titles                       # here: that module reads this one's helpers
    lists = LISTS if lists is None else lists
    db = sqlite3.connect(dbpath)
    c = db.cursor()
    c.executescript(STAGING_DDL)
    unload(c)
    out = {}
    for name in sorted(lists):
        service = "divisions" in lists[name]
        got = texts[name] if texts else (prh_titles.fetch if service else fetch)(name, lists[name])
        if got is None:
            out[name] = None
            continue
        rows, skipped = (prh_titles.read_rows(got["titles"], got["fetched"][:10]) if service
                         else read_rows(got["books"], got["info"], lists[name]["sites"]))
        E, e_isbn = KI.existing_lines(db, "EN")
        ls = lines(rows, name)
        attach(ls, E, e_isbn)
        st = load(db, name, ls, E, e_isbn, claimed_isbns(db))
        c.execute("INSERT OR REPLACE INTO meta(key, value) VALUES(?,?)", ("release_list:" + name, json.dumps(
            dict(got["sha256"], fetched=got["fetched"], rows=len(rows)), sort_keys=True)))
        st.update(rows=len(rows), skipped=dict(skipped), stale=bool(got.get("stale")), why=got.get("why"),
                  fetched=got["fetched"])
        out[name] = st
    db.commit()
    db.close()
    return out


def report(stats):
    for name, st in stats.items():
        if st is None:
            print("::warning::%s was not read: no key in PRH_API_KEY and no kept copy" % name)
            continue
        print("   %s: files of %s" % (name, st["fetched"][:10]))
        if st["stale"]:
            print("::warning::%s could not be read (%s): this build used the kept copy of %s -- no "
                  "new volume or day from the list this build" % (name, st.get("why"), st["fetched"][:10]))
        print("      books read: %s | left out: %s" % (
            format(st["rows"], ","), ", ".join("%s %s" % (k, format(n, ",")) for k, n in sorted(st["skipped"].items())) or "none"))
        print("      lines: %s" % ", ".join("%s %s" % (k, format(n, ",")) for k, n in sorted(st["roles"].items())))
        print("      books: %s" % ", ".join("%s %s" % (k, format(n, ",")) for k, n in sorted(st["fates"].items())))
        print("      days:  %s" % ", ".join("%s %s" % (k, format(n, ",")) for k, n in sorted(st["dates"].items())))


if __name__ == "__main__":
    report(run(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "build", "opentome.db")))
