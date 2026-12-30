"""Stage 3g: English print volumes from the release lists (docs/release-lists-design.md).

    python3 tier0/release_lists.py <pipeline db>            # after 3f, before the enrichment (stage 4)

A release list is a public, MIT-licensed table of English-language volumes that its maintainers build every day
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
import urllib.parse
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
        # NOT here, and why (design §2): J-Novel Club (the list reads its data service, whose robots.txt turns every
        # robot away), VIZ, TOKYOPOP, Hanashi Media, Square Enix, Denpa, Udon (their terms forbid robots or scraping),
        # Kodansha USA, Dark Horse, Titan, Ablaze (terms not readable), and every store, distributor and aggregator.
        "sites": {"Yen Press": "yenpress.com", "Seven Seas Entertainment": "sevenseasentertainment.com",
                  "One Peace Books": "onepeacebooks.com", "Cross Infinite World": "crossinfworld.com"},
    },
}
FILES = ("books.csv", "info.csv")
RAW = "https://raw.githubusercontent.com/%s/%s/%s"
UA = ("OpenTome/0.1 (open manga/light-novel catalogue; reads two list files a week; "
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
NUMBER = re.compile(r"(\d{1,4})(?:\.(\d))?")
DAY = re.compile(r"\d{4}-\d{2}-\d{2}")


def number(s):
    """The list's volume number as the catalogue writes one: '7', '4.5'. None for a range, a label, anything else."""
    m = NUMBER.fullmatch((s or "").strip())
    if not m:
        return None
    whole, half = str(int(m.group(1))), m.group(2)
    return whole if half in (None, "0") else "%s.%s" % (whole, half)


def _num_key(n):
    return float(n)


def host(url):
    try:
        h = urllib.parse.urlsplit((url or "").strip()).hostname or ""
    except ValueError:
        return ""
    return h[4:] if h.startswith("www.") else h


def _isbn(s):
    """-> the 13 digits when they are an ISBN with a right check digit, else None."""
    i13, _ = I.normalise_isbn(s)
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
        elif (_isbn(isbn), day) not in own[link]:
            skipped["not_confirmed"] += 1
        else:
            rows.append({"series": key, "url": link, "publisher": publisher, "title": title, "number": number(vol),
                         "format": fmt, "isbn": _isbn(isbn), "date": day})
    return rows, skipped


def _fold(s):
    return " ".join((s or "").split()).casefold()


def lines(rows, source):
    """The list's lines, one per publisher and title, each with its volumes in number order.

    A volume is marked `unsure` when the list itself does not settle where the book belongs: 'two_numbers' (one
    ISBN under two numbers of the line), 'two_editions' (two ISBNs under one number: a hardcover beside the
    paperback), 'two_lines' (one ISBN in two of the list's lines). Such a book is never created."""
    by, first = collections.defaultdict(dict), {}
    for r in sorted(rows, key=lambda r: (_fold(r["publisher"]), _fold(r["title"]), _num_key(r["number"]), r["isbn"])):
        k = "%s:%s|%s" % (source, _fold(r["publisher"]), _fold(r["title"]))
        first.setdefault(k, r)
        by[k].setdefault((r["number"], r["isbn"]), r)
    in_lines = collections.Counter(i for k in by for i in {i for _, i in by[k]})
    out = []
    for k in sorted(by):
        vols = [dict(r) for r in by[k].values()]
        numbers = collections.Counter(v["number"] for v in vols)
        isbns = collections.Counter(v["isbn"] for v in vols)
        for v in vols:
            v["unsure"] = ("two_numbers" if isbns[v["isbn"]] > 1 else "two_editions" if numbers[v["number"]] > 1
                           else "two_lines" if in_lines[v["isbn"]] > 1 else None)
        vols.sort(key=lambda v: (_num_key(v["number"]), v["isbn"]))
        out.append({"key": k, "source": source, "name": first[k]["title"], "publisher": first[k]["publisher"],
                    "vols": vols, "role": None, "target": None, "shared": 0})
    return out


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
        number_of = {vid: num for num, (vid, _) in E[x]["vols"].items()}
        for k, (n, ln) in enumerate(cands):
            ln["target"], ln["shared"] = x, n
            if k:
                ln["role"] = "sibling"
                continue
            same = all(number_of.get(e_isbn[v["isbn"]][1]) == v["number"] for v in ln["vols"]
                       if v["isbn"] in e_isbn and e_isbn[v["isbn"]][0] == x)
            ln["role"] = "attached" if same else "numbering"


def plan(ln, E, e_isbn, claimed=None):
    """What becomes of each volume of a list line -> [(volume, fate, the existing volume's id or None)].
    `claimed`: {volume id: the ISBNs its claims give} -- a row can be without an ISBN while a source names one.

    'attached'      the book is a volume of the line's target already;
    'elsewhere'     the book is a volume of another existing line;
    'not_added'     the line is not attached (no target, a sibling, numbered otherwise): nothing is created;
    the volume's `unsure` reason: the list does not settle where the book belongs;
    'filled'        the target has the number without an ISBN, and no source gives it another: it gains this one;
    'number_clash'  the target has the number with another ISBN (an e-book's, a later printing's), in its row or in
                    a claim: reported;
    'created'       the target lacks the number: a new volume."""
    x = ln["target"]
    have = E[x]["vols"] if x else {}
    out = []
    for v in ln["vols"]:
        hit = e_isbn.get(v["isbn"])
        if hit:
            out.append((v, "attached" if hit[0] == x else "elsewhere", hit[1]))
        elif ln["role"] != "attached":
            out.append((v, "not_added", None))
        elif v["unsure"]:
            out.append((v, v["unsure"], None))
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


def fetch(name, cfg, cache=None, get=None, now=None, offline=None, refresh_days=None):
    """A list's two files -> {"books", "info", "sha256": {file: hex}, "fetched": iso time, "stale": bool}.

    Two requests, at most once in `refresh_days` (the weekly build reads fresh files, a rebuild the same day reads
    the kept copy); the pair is kept only when both arrived. A site that cannot be reached is not an error while a
    kept pair exists (`stale`: the build says so); LISTS_OFFLINE=1 never asks."""
    cache = cache or CACHE
    get, now = get or _get, now or NOW
    offline = OFFLINE if offline is None else offline
    refresh_days = REFRESH_DAYS if refresh_days is None else refresh_days
    state_path = os.path.join(cache, name + ".json")
    paths = {f: os.path.join(cache, "%s-%s" % (name, f)) for f in FILES}

    def kept(stale):
        if not (os.path.exists(state_path) and all(os.path.exists(p) for p in paths.values())):
            return None
        state = json.load(open(state_path, encoding="utf8"))
        text = {f: open(p, encoding="utf8", newline="").read() for f, p in paths.items()}
        return {"books": text["books.csv"], "info": text["info.csv"], "sha256": state["sha256"],
                "fetched": state["fetched"], "stale": stale}

    have = kept(False)
    if have and (offline or _age_days(have["fetched"], now) < refresh_days):
        return have
    if offline:
        raise RuntimeError("LISTS_OFFLINE=1 and no kept copy of the %s files in %s" % (name, cache))
    try:
        raw = {f: get(RAW % (cfg["repo"], cfg["branch"], f), UA) for f in FILES}
    except Exception as e:      # no route, a timeout, an HTTP error: the kept pair, or nothing to build from
        have = kept(True)
        if have:
            return have
        raise RuntimeError("the %s files could not be read (%s) and no copy is kept in %s" % (name, e, cache))
    os.makedirs(cache, exist_ok=True)
    for f, body in raw.items():
        with open(paths[f] + ".new", "wb") as out:
            out.write(body)
    for f in FILES:
        os.replace(paths[f] + ".new", paths[f])
    state = {"fetched": now, "sha256": {f: hashlib.sha256(raw[f]).hexdigest() for f in FILES}}
    with open(state_path, "w", encoding="utf8") as out:
        json.dump(state, out)
    return kept(False)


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
    fates, dates, roles = collections.Counter(), collections.Counter(), collections.Counter()
    for ln in lines_:
        roles[ln["role"] or "none"] += 1
        c.execute("INSERT OR REPLACE INTO list_line VALUES(?,?,?,?,?,?,?,?)",
                  (ln["key"], source, ln["name"], ln["publisher"], len(ln["vols"]), ln["role"], ln["target"], ln["shared"]))
        for v, fate, vid in plan(ln, E, e_isbn, claimed):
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
            fates[fate] += 1
            if note:
                dates[note.split(":")[0]] += 1
            c.execute("INSERT OR REPLACE INTO list_member VALUES(?,?,?,?,?,?,?,?,?,?)",
                      (source, ln["key"], v["number"], v["isbn"], v["date"], v["url"], fate, vid, note, isbn_filled))
    return {"fates": dict(fates), "dates": dict(dates), "roles": dict(roles)}


def run(dbpath, lists=None, texts=None):
    """The stage. `texts`: {list: fetch()'s result} for the tests; else each list's files are read (fetch)."""
    lists = LISTS if lists is None else lists
    db = sqlite3.connect(dbpath)
    c = db.cursor()
    c.executescript(STAGING_DDL)
    unload(c)
    out = {}
    for name in sorted(lists):
        got = texts[name] if texts else fetch(name, lists[name])
        rows, skipped = read_rows(got["books"], got["info"], lists[name]["sites"])
        E, e_isbn = KI.existing_lines(db, "EN")
        ls = lines(rows, name)
        attach(ls, E, e_isbn)
        st = load(db, name, ls, E, e_isbn, claimed_isbns(db))
        c.execute("INSERT OR REPLACE INTO meta(key, value) VALUES(?,?)", ("release_list:" + name, json.dumps(
            dict(got["sha256"], fetched=got["fetched"], rows=len(rows)), sort_keys=True)))
        st.update(rows=len(rows), skipped=dict(skipped), stale=bool(got.get("stale")), fetched=got["fetched"])
        out[name] = st
    db.commit()
    db.close()
    return out


def report(stats):
    for name, st in stats.items():
        print("   %s: files of %s" % (name, st["fetched"][:10]))
        if st["stale"]:
            print("::warning::the %s release list could not be reached: this build read the kept copy of %s -- no "
                  "new volume or day from the list this build" % (name, st["fetched"][:10]))
        print("      rows read from a publisher's own site: %s | left out: %s" % (
            format(st["rows"], ","), ", ".join("%s %s" % (k, format(n, ",")) for k, n in sorted(st["skipped"].items())) or "none"))
        print("      lines: %s" % ", ".join("%s %s" % (k, format(n, ",")) for k, n in sorted(st["roles"].items())))
        print("      books: %s" % ", ".join("%s %s" % (k, format(n, ",")) for k, n in sorted(st["fates"].items())))
        print("      days:  %s" % ", ".join("%s %s" % (k, format(n, ",")) for k, n in sorted(st["dates"].items())))


if __name__ == "__main__":
    report(run(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "build", "opentome.db")))
