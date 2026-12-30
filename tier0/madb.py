#!/usr/bin/env python3
"""Stage 3i: page counts and missing volumes for Japanese lines, from Japan's Media Arts Database (docs/madb-design.md).

The database (National Center for Art Research, Japan) publishes its records of printed manga as a file on GitHub about
once a month, for any use with credit (CC BY). A record is one book: ISBN, title, volume, pages, the month on its
imprint page, and the series the database files it under.

  - A comic line that is one of the database's series (it shares its books: release_lists.attach) gains the volumes
    that carry it on, and an ISBN where a volume has none.
  - A Japanese volume whose ISBN has one page count there gains it: at the end of stage 7b, when no later stage
    withholds or corrects an ISBN any more. Nothing else is said of a volume we have: the file's days are the
    imprint page's or the day a record was imported, not the day of sale.
  - No line and no work is made.

    python3 tier0/madb.py build/opentome.db [the published artifact]     # stage 3i
    python3 tier0/madb.py build/opentome.db --pages                      # end of stage 7b
"""
import collections, datetime, io, json, os, re, sqlite3, sys, unicodedata, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for d in (HERE, os.path.join(ROOT, "schema"), os.path.join(ROOT, "tier2")):
    if d not in sys.path:
        sys.path.insert(0, d)
import krcn_identity as KI
import release_lists as R
from load import _id

FILE = "https://github.com/mediaarts-db/dataset/releases/latest/download/metadata101_json.zip"
RECORD = "https://mediaarts-db.artmuseums.go.jp/id/"
OWN = "メディア芸術データベース"            # ma:dataPublisher of the database's own records
LIBRARY = "https://ndlsearch.ndl.go.jp/books/R100000002-"    # the National Diet Library's own catalogue: CC BY too
FILES = ("volumes.tsv",)
MIN_ROWS = 150000               # 2026-12-18: 193,000 books with a series and a number, 291,000 with pages, 354,000 with a month
REFRESH_DAYS = 13               # the file is monthly
PAGES = re.compile(r"(\d{2,4})\s*(?:p\b\.?(?:\s*:.*)?|ページ|頁)?", re.I)
NUMBER = re.compile(r"(?:第|vol(?:ume)?\.?|v\.|no\.|#)?\s*(\d{1,3})\s*巻?", re.I)
MONTH = re.compile(r"(\d{4}-(?:0[1-9]|1[0-2]))(?:-\d\d)?")
LATE = 2                        # the imprint page may be this many months behind the day of sale
FAR, USUAL = 1.6, 4             # a count 1.6 times off the line's median is a slip; a median needs four counts


# ---- the file ---------------------------------------------------------------------------------------------
def _texts(v):
    """A field's plain values: the readings in kana carry a language tag and are objects."""
    return [" ".join(x.split()) for x in (v if isinstance(v, list) else [v]) if isinstance(x, str) and x.strip()]


def _first(v):
    return (_texts(v) or [""])[0]


def pages(s):
    """'188p' -> 188: the last printed page. A count in parts, of booklets or in brackets (counted by hand) is none."""
    m = PAGES.fullmatch(unicodedata.normalize("NFKC", s or "").strip())
    return int(m.group(1)) if m and 20 <= int(m.group(1)) <= 2000 else None


def number(s):
    m = NUMBER.fullmatch(unicodedata.normalize("NFKC", s or "").strip())
    return str(int(m.group(1))) if m else None


def _records(raw):
    """The records of the zipped JSON file, one at a time: whole, it takes gigabytes. The dataset indents by two."""
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for name in z.namelist():
            with io.TextIOWrapper(z.open(name), encoding="utf8") as f:
                buf = None
                for ln in f:
                    if buf is None:
                        buf = ["{"] if ln.startswith("    {") else None
                    elif ln.startswith("    }"):
                        yield json.loads("".join(buf) + "}")
                        buf = None
                    else:
                        buf.append(ln)


def distil(raw):
    """The file -> the lines this stage reads, as text to keep: id, ISBN, number, pages, month, series, title."""
    out = []
    for r in _records(raw):
        if not _first(r.get("ma:dataPublisher")).startswith(OWN) \
                and not _first(r.get("ma:dataUrl")).startswith(LIBRARY):
            continue
        isbns = {R._isbn(i) for i in _texts(r.get("schema:isbn"))}
        if len(isbns) != 1 or not (min(isbns, key=str) or "").startswith("9784"):
            continue
        of = r.get("schema:isPartOf")
        of = of[0] if isinstance(of, list) and of else of
        name = _first(r.get("schema:name"))
        series = of["@id"].rsplit("/", 1)[-1] if isinstance(of, dict) and of.get("@id") else "|".join(
            (name, _first(r.get("schema:publisher")), _first(r.get("schema:brand"))))
        month = MONTH.fullmatch(_first(r.get("schema:datePublished")))
        out.append("\t".join((r["@id"].rsplit("/", 1)[-1], isbns.pop(), number(_first(r.get("schema:volumeNumber"))) or "",
                              str(pages(_first(r.get("schema:numberOfPages"))) or ""), month.group(1) if month else "", series, name)))
    return ("\n".join(out) + "\n").encode("utf8")


def read_rows(text):
    out = []
    for ln in filter(None, text.split("\n")):
        i, isbn, num, n, month, series, name = ln.split("\t")
        out.append({"id": i, "isbn": isbn, "number": num or None, "pages": int(n) if n else None, "month": month or None,
                    "series": series, "name": name})
    return out


def usable(text):
    """How many books still carry what the stage lives on: a renamed field empties one of the three."""
    rows = read_rows(text[FILES[0]])
    return min(sum(1 for r in rows if r["pages"]), sum(1 for r in rows if r["month"]),
               sum(1 for r in rows if r["number"] and "|" not in r["series"]))


def fetch(cache=None, get=None, now=None, offline=None, min_rows=MIN_ROWS):
    """The kept copy, or the current release's file (release_lists.keep's rules)."""
    return R.keep("madb", FILES, lambda: {FILES[0]: distil((get or R._get)(FILE, R.UA))},
                  usable, min_rows, cache, now, offline, REFRESH_DAYS)


# ---- the catalogue ----------------------------------------------------------------------------------------
def unload(c):
    """Remove what a previous run of this stage wrote, so a rerun is a clean reload."""
    c.execute("CREATE TABLE IF NOT EXISTS madb_volume (volume_id TEXT PRIMARY KEY, fate TEXT NOT NULL)")    # created | filled
    unload_pages(c)
    c.execute("DELETE FROM volume WHERE id IN (SELECT volume_id FROM madb_volume WHERE fate='created')")
    c.execute("UPDATE volume SET isbn13=NULL WHERE id IN (SELECT volume_id FROM madb_volume WHERE fate='filled')")
    c.execute("DELETE FROM madb_volume")
    c.execute("DELETE FROM claim WHERE source='madb'")
    c.execute("DELETE FROM meta WHERE key='madb'")


def unload_pages(c):
    c.execute("CREATE TABLE IF NOT EXISTS madb_pages (volume_id TEXT PRIMARY KEY, isbn13 TEXT NOT NULL)")   # the counted book
    c.execute("DELETE FROM resolution WHERE entity='volume' AND field='page_count' AND entity_id IN (SELECT volume_id FROM madb_pages)")
    c.execute("DELETE FROM claim WHERE source='madb' AND field='page_count'")
    c.execute("DELETE FROM madb_pages")


def published(carry):
    """{volume id: ISBN} of the Japanese volumes the last build published; no artifact, none."""
    if not carry or not os.path.exists(carry):
        return {}
    a = sqlite3.connect("file:%s?mode=ro" % carry, uri=True)
    try:
        return dict(a.execute("SELECT tome_id, isbn13 FROM volumes WHERE isbn13 LIKE '9784%' ORDER BY tome_id"))
    finally:
        a.close()


def _months(date):
    """'2019-04-05' -> a count of months; a year alone or no date is None."""
    return int(date[:4]) * 12 + int(date[5:7]) if date and len(date) >= 7 else None


def carries_on(v, months, last):
    """Why a record cannot be its line's next volume, or None: it needs a month, the volume before it, and a place
    in the order of publication. Another edition of the same comic breaks one of these."""
    if v["date"] > last:
        return "no_month"
    n, m = int(v["number"]), _months(v["date"])
    if str(n - 1) not in months:
        return "gap"
    before, after = months[str(n - 1)], months.get(str(n + 1))
    return "out_of_order" if (before and m < before) or (after and m > after + LATE) else None


def add_volumes(c, rows, today, out):
    """The volumes and ISBNs the database's series give the comic lines they are -> {fate: books}. `out`: published().
    A volume that is out under the same ISBN stays while the file has the book on that line: an id is for good, and
    one slip in a date or a gap would take every volume after it along."""
    E, e_isbn = KI.existing_lines(c, "JP")
    series_of = collections.defaultdict(set)
    for r in rows:
        series_of[r["isbn"]].add(r["series"])
    near = {r["series"] for r in rows if r["isbn"] in e_isbn}
    ours = set(out.values())
    settled = {(r["series"], r["number"]) for r in rows if r["isbn"] in ours}       # another edition changes nothing
    last = (today + datetime.timedelta(days=R.MAX_AHEAD)).isoformat()[:7]
    lines = R.lines([{"title": r["series"], "publisher": "", "number": r["number"], "isbn": r["isbn"], "format": "",
                      "date": r["month"] or "9999", "url": RECORD + r["id"]}
                     for r in rows if r["series"] in near and r["number"] and len(series_of[r["isbn"]]) == 1
                     and ((r["series"], r["number"]) not in settled or r["isbn"] in ours)], "madb")
    R.attach(lines, E, e_isbn)
    claimed = R.claimed_isbns(c, "JP")
    on_claim = collections.defaultdict(set)
    for vid, isbns in claimed.items():
        for i in isbns:
            on_claim[i].add(vid)
    fates = collections.Counter()
    for ln in lines:
        if ln["role"] != "attached" or E[ln["target"]]["medium"] != "manga":
            continue
        months = {n: _months(d) for n, d in c.execute("SELECT number, release_date FROM volume WHERE release_line_id=?", (ln["target"],))}
        plan = R.plan(ln, E, e_isbn, claimed, on_claim)
        # a pasted ISBN makes one book shared: one of the shared books must have come out when the row says
        known = any(fate == "attached" and months.get(v["number"]) and v["date"] <= last
                    and abs(_months(v["date"]) - months[v["number"]]) <= LATE for v, fate, _ in plan)
        for v, fate, vid in plan:
            if fate == "created":
                vid = _id("v_", ln["target"], v["number"])
                why = None if out.get(vid) == v["isbn"] else carries_on(v, months, last) if known else "no_shared_date"
                if why:
                    fates[why] += 1
                    continue
                day = v["date"] if v["date"] <= last else None
                months[v["number"]] = _months(day)
                c.execute("""INSERT INTO volume (id,release_line_id,number,isbn13,release_date,release_date_precision,
                             release_date_type,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)""",
                          (vid, ln["target"], v["number"], v["isbn"], day, day and "month", day and "published", R.NOW, R.NOW))
                R._claim(c, vid, "volume_number", v["number"], "madb", v["url"])
                if day:
                    R._claim(c, vid, "release_date", day, "madb", v["url"])
            elif fate == "filled":
                if not known:
                    fates["no_shared_date"] += 1
                    continue
                c.execute("UPDATE volume SET isbn13=? WHERE id=?", (v["isbn"], vid))
            if fate in ("created", "filled"):
                R._claim(c, vid, "isbn13", v["isbn"], "madb", v["url"])
                c.execute("INSERT INTO madb_volume VALUES(?,?)", (vid, fate))
            if fate not in ("attached", "elsewhere"):
                fates[fate] += 1
    return dict(fates)


def add_pages(c, rows):
    """The page counts of the Japanese volumes, by the ISBN each will ship -> {"claimed": n, "far": n, ...}. Resolved
    here as tier2/resolve.py resolves a single source: it does not run again."""
    said = {vid for vid, in c.execute("""SELECT entity_id FROM claim WHERE entity='volume' AND field='page_count' AND source<>'openlibrary'
                                         UNION SELECT entity_id FROM override WHERE entity='volume' AND field='page_count'""")}
    counts, numbers, url = collections.defaultdict(set), collections.defaultdict(set), {}
    for r in rows:
        if r["pages"]:
            counts[r["isbn"]].add(r["pages"])
            numbers[r["isbn"]].add(r["number"])
            url.setdefault(r["isbn"], RECORD + r["id"])
    of, done = collections.defaultdict(list), collections.Counter()
    for vid, rid, num, isbn in c.execute("""SELECT v.id, v.release_line_id, v.number, v.isbn13 FROM volume v JOIN release_line rl
                                       ON rl.id=v.release_line_id WHERE rl.market='JP' AND v.isbn13 IS NOT NULL ORDER BY v.id"""):
        if len(counts.get(isbn, ())) == 1 and vid not in said:
            if numbers[isbn] <= {num, None}:
                of[rid].append((vid, isbn, min(counts[isbn])))
            else:
                done["other_number"] += 1       # one of the two is wrong, and the count may be another book's
    for rid, vols in of.items():
        ns = sorted(n for *_, n in vols)
        usual = ns[len(ns) // 2] if len(ns) >= USUAL else None
        for vid, isbn, n in vols:
            if usual and not usual / FAR <= n <= usual * FAR:
                done["far"] += 1
                continue
            R._claim(c, vid, "page_count", n, "madb", url[isbn])
            c.execute("""INSERT OR REPLACE INTO resolution (entity,entity_id,field,value,confidence,basis,n_agree,n_sources)
                         VALUES('volume',?,'page_count',?,0.70,'single_source',1,1)""", (vid, str(n)))
            c.execute("INSERT INTO madb_pages VALUES(?,?)", (vid, isbn))
            done["claimed"] += 1
    return dict(done)


def run(dbpath, carry=None, got=None):
    got = got or fetch()
    rows = read_rows(got["text"][FILES[0]])
    db = sqlite3.connect(dbpath)
    c = db.cursor()
    unload(c)
    stats = {"books": len(rows), "volumes": add_volumes(c, rows, datetime.date.fromisoformat(got["fetched"][:10]), published(carry)),
             "fetched": got["fetched"], "stale": got["stale"], "why": got["why"]}
    c.execute("INSERT OR REPLACE INTO meta(key, value) VALUES('madb',?)",
              (json.dumps(dict(got["sha256"], fetched=got["fetched"], rows=len(rows)), sort_keys=True),))
    db.commit()
    db.close()
    return stats


def run_pages(dbpath, got=None):
    got = got or fetch(offline=True)        # the copy stage 3i read
    db = sqlite3.connect(dbpath)
    c = db.cursor()
    unload_pages(c)
    done = add_pages(c, read_rows(got["text"][FILES[0]]))
    db.commit()
    db.close()
    return done


def said(d):
    return ", ".join("%s %s" % (k, format(n, ",")) for k, n in sorted(d.items())) or "none"


def report(st):
    if st["stale"]:
        print("::warning::the Media Arts Database file could not be read (%s): this build used the copy of %s" % (st["why"], st["fetched"][:10]))
    print("   Media Arts Database: %s books, read %s" % (format(st["books"], ","), st["fetched"][:10]))
    print("      volumes: %s" % said(st["volumes"]))


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--pages"] or [os.path.join(ROOT, "build", "opentome.db")]
    if "--pages" in sys.argv:
        print("   Media Arts Database: page counts of Japanese volumes: %s" % said(run_pages(args[0])))
    else:
        report(run(*args[:2]))
