"""The larger Open Library upload per edition (2026-11-29).

The catalogue names one Open Library cover per volume: the id the `api/books ... jscmd=data`
record declares, which is the edition's FIRST upload. Editions often carry several uploads, and
the first is not the best: measured on a real library, 289 of 653 Open Library covers were under
450 px wide, and a sample of those found a larger upload of the same edition for about one in ten
(196 -> 1,280 px for one). This module learns each edition's cover ids from the batched
`jscmd=details` call (50 ISBNs a request), the size of every id of an edition with two or more
from `covers.openlibrary.org/b/id/<id>.json`, and answers `best_cover`: the largest portrait
upload when the current one is small. Still the same edition, looked up by ISBN -- never a title
search, never another edition's face (the rule in tier1/covers.py).

Caches live under `.cache/ol-covers/` (a subdirectory, so tier1/covers.py's flat `*.json` scan
never sees them), written whole-or-not-at-all. The fetch is paced at one request a second and
bounded by a per-run budget (`OL_COVER_BUDGET`, default 600): a cold cache fills over builds, a
warm one costs nothing. `OL_COVER_OFFLINE=1`, a budget of 0 or any error makes zero requests and
leaves the caches as they are; the step never fails the build.
"""
import json, os, re, sys, time, urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import verify as _V

CACHE_DIR = os.path.join(_V.CACHE, "ol-covers")
THRESHOLD = 450          # a current cover narrower than this is "small"
MIN_GAIN = 1.5           # an upload must be this many times wider to be worth every reader's re-download
NEG_REFRESH_DAYS = 60    # a not-ok size record is asked again after this many days (mtime)


# ── the two caches ──────────────────────────────────────────────────────────────────────────────

def isbn_path(isbn):
    return os.path.join(CACHE_DIR, "isbn-%s.json" % isbn)


def id_path(cid):
    return os.path.join(CACHE_DIR, "id-%d.json" % int(cid))


def _write(path, obj):
    os.makedirs(CACHE_DIR, exist_ok=True)
    tmp = path + ".part"
    with open(tmp, "w", encoding="utf8") as f:
        json.dump(obj, f)
    os.replace(tmp, path)


def _read(path):
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def read_covers(isbn):
    """-> the edition's cover ids as cached, or None when the edition was never asked about."""
    d = _read(isbn_path(isbn))
    return None if d is None else [int(x) for x in d.get("covers", [])]


def write_covers(isbn, ids):
    _write(isbn_path(isbn), {"covers": [int(x) for x in ids]})


def read_size(cid):
    """-> the size record as written ({"ok": True, "width", "height"} or {"ok": False, "status"}),
    or None when the id was never asked about."""
    return _read(id_path(cid))


def write_size(cid, rec):
    _write(id_path(cid), rec)


def size_needs_fetch(cid):
    """True with no record, or a not-ok record older than NEG_REFRESH_DAYS (Open Library may have
    the cover by then). An ok record is never re-fetched: an upload's size does not change."""
    p = id_path(cid)
    rec = _read(p)
    if rec is None:
        return True
    if rec.get("ok"):
        return "source_url" not in rec        # the first warm-up's records lack the source: ask again once
    return (time.time() - os.path.getmtime(p)) / 86400 > NEG_REFRESH_DAYS


def is_ok(rec):
    """An ok record with positive integer width and height -- the only kind that can be chosen."""
    if not rec or not rec.get("ok"):
        return False
    w, h = rec.get("width"), rec.get("height")
    return isinstance(w, int) and isinstance(h, int) and w > 0 and h > 0


# ── the choice ──────────────────────────────────────────────────────────────────────────────────

_BN_SIDE = re.compile(r"_p[1-9]\d*_")


def excluded_source(url):
    """True for an upload that is often not the front cover (the spot check of 2026-11-29: three of
    five swaps were a back cover or a title page). An archive.org scan page is any leaf of the
    book, and its "cover" leaf is the BACK of an unflipped manga as often as the front; a Barnes
    & Noble image names its side (_p0_ front, _p2_ back). A retailer or publisher jacket, or a
    plain user upload (no source), is the front."""
    u = url or ""
    if "archive.org/" in u:
        return True
    if "images-bn.com/" in u and _BN_SIDE.search(u):
        return True
    return False


def best_cover(isbn, current_id):
    """-> the id of the largest portrait upload of the edition that is wider than the current
    cover, when the current cover is small (under THRESHOLD px wide, or a dead id), else None.
    Cache only. The current id's size must be known: an unknown current is left alone."""
    ids = read_covers(isbn)
    if not ids:
        return None
    current = read_size(current_id)
    if current is None:
        return None
    if is_ok(current):
        if current["width"] >= THRESHOLD:
            return None
        floor = current["width"] * MIN_GAIN - 1    # 23 of 57 swaps measured on 2026-11-29 gained under 25 %
    else:
        floor = 0                      # a dead or unusable current: any portrait upload is better
    best = None
    for cid in sorted(set(ids)):
        if cid == current_id:
            continue
        rec = read_size(cid)
        if not is_ok(rec) or rec["height"] < rec["width"] or rec["width"] <= floor:
            continue
        if excluded_source(rec.get("source_url")):
            continue
        if best is None or rec["width"] > best[0]:
            best = (rec["width"], cid)
    return best[1] if best else None


# ── planning and the budgeted fetch ─────────────────────────────────────────────────────────────

DETAILS_URL = "https://openlibrary.org/api/books?bibkeys=%s&format=json&jscmd=details"
SIZE_URL = "https://covers.openlibrary.org/b/id/%d.json"
BATCH = 50
INTERVAL = 1.0           # seconds between requests (CLAUDE.md: be polite to sources)
BACKOFF_CAP = 60.0
MAX_THROTTLED = 5        # consecutive 429/5xx answers before the run gives up (stopped: throttled)

sleep = time.sleep       # module names so a test can stand in for the network and the clock
_last = [0.0]


def get(url):
    """-> (status, body) for one GET with the build's User-Agent; an HTTP error is its status."""
    from enrich_more import UA
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b""


def parse_details(asked, answer):
    """-> {isbn: [positive cover ids, answer order, deduplicated]} for EVERY asked ISBN; one the
    batch did not answer, or answered without covers, gets []."""
    out = {}
    for isbn in asked:
        rec = (answer or {}).get("ISBN:" + isbn) or {}
        raw = ((rec.get("details") or {}).get("covers")) or []
        if not isinstance(raw, (list, tuple)):
            raw = []
        seen, ids = set(), []
        for x in raw:
            try:
                cid = int(x)
            except (TypeError, ValueError):
                continue
            if cid > 0 and cid not in seen:
                seen.add(cid)
                ids.append(cid)
        out[isbn] = ids
    return out


def plan(current):
    """current = {isbn: current cover id}. -> (ISBNs with no cover list yet, sorted; cover ids
    needing a size record, sorted). Sizes are asked only for an edition with two or more
    distinct ids counting the current one -- a single upload has no alternative."""
    isbns, ids = [], set()
    for isbn, cid in current.items():
        covers = read_covers(isbn)
        if covers is None:
            isbns.append(isbn)
            continue
        pool = set(covers) | {int(cid)}
        if len(pool) < 2:
            continue
        ids.update(x for x in pool if size_needs_fetch(x))
    return sorted(isbns), sorted(ids)


def _paced(url, backoff):
    """One paced request: waits out the interval (times the backoff), returns (status, body)."""
    w = INTERVAL * backoff - (time.time() - _last[0])
    if w > 0:
        sleep(w)
    _last[0] = time.time()
    return get(url)


def _json(body):
    """-> the parsed body, or None when it is not JSON (an HTML error page, an empty body)."""
    try:
        return json.loads(body.decode("utf8"))
    except (ValueError, UnicodeDecodeError, AttributeError):
        return None


def fetch(current, budget):
    """Fill the caches for `current` ({isbn: current id}) with at most `budget` requests: the
    details batches first, then the size lookups. Pacing, backoff on 429/5xx (doubling, capped,
    and at most MAX_THROTTLED in a row), a bad or unparsable details answer skipped (the chunk is
    asked again next run), and a stop on a network error -- what was fetched stays. -> the report."""
    r = {"requests": 0, "details_batches": 0, "sizes": 0, "left_isbns": 0, "left_ids": 0, "stopped": None}
    state = {"backoff": 1.0, "throttled": 0}

    def left():
        a, b = plan(current)
        r["left_isbns"], r["left_ids"] = len(a), len(b)
        return r

    def ask(url):
        """One budgeted request. -> (status, body), or None when the run must stop (the reason
        is already in r["stopped"]): the budget is spent, or the source keeps throttling."""
        for attempt in (1, 2):                      # a URLError (timeout, reset) is tried once more
            if r["requests"] >= budget:
                r["stopped"] = "budget"
                return None
            try:
                status, body = _paced(url, state["backoff"])
            except urllib.error.URLError:
                r["requests"] += 1                  # it reached the network: it counts
                if attempt == 2:
                    raise
                sleep(INTERVAL * 2)
                continue
            r["requests"] += 1
            break
        if status == 429 or status >= 500:
            state["throttled"] += 1
            if state["throttled"] >= MAX_THROTTLED:
                r["stopped"] = "throttled"
                return None
            state["backoff"] = min(state["backoff"] * 2, BACKOFF_CAP / INTERVAL)
            sleep(INTERVAL * state["backoff"])
            return status, body
        state["backoff"], state["throttled"] = 1.0, 0
        return status, body

    if os.environ.get("OL_COVER_OFFLINE"):
        r["stopped"] = "offline"
        return left()
    try:
        isbns, _ = plan(current)
        for i in range(0, len(isbns), BATCH):
            chunk = isbns[i:i + BATCH]
            got = ask(DETAILS_URL % ",".join("ISBN:" + x for x in chunk))
            if got is None:
                return left()
            status, body = got
            answer = _json(body) if status == 200 else None
            if not isinstance(answer, dict):
                continue                            # throttled, refused or unparsable: asked again next run
            for isbn, ids in parse_details(chunk, answer).items():
                write_covers(isbn, ids)
            r["details_batches"] += 1
        _, ids = plan(current)
        for cid in ids:
            while True:
                got = ask(SIZE_URL % cid)
                if got is None:
                    return left()
                status, body = got
                if status == 429 or status >= 500:
                    continue                        # backed off inside ask; the same id again
                break
            rec = {"ok": False, "status": status}
            if status == 200:
                d = _json(body)
                if isinstance(d, dict):
                    w, h = d.get("width"), d.get("height")
                    if not d.get("deleted") and not d.get("failed") and isinstance(w, int) and isinstance(h, int) and w > 0 and h > 0:
                        rec = {"ok": True, "width": w, "height": h, "source_url": d.get("source_url")}
            write_size(cid, rec)
            r["sizes"] += 1
    except Exception as e:                          # a network error twice over: stop, keep the cache
        r["stopped"] = e.__class__.__name__
    return left()


def current_covers(dbpath):
    """-> {isbn: current Open Library cover id} for the volumes tier1/covers.py would claim from."""
    import sqlite3
    import covers as _C
    from enrich_more import _COVER_ID_RE
    db = sqlite3.connect(dbpath, timeout=60)
    isbns = {row[0] for row in db.execute("SELECT isbn13 FROM volume WHERE isbn13 IS NOT NULL")}
    db.close()
    out = {}
    for isbn, (url, src) in _C.covers_from_cache(verbose=False).items():
        if src != "openlibrary" or isbn not in isbns:
            continue
        m = _COVER_ID_RE.search(url)
        if m and int(m.group(1)) > 0:
            out[isbn] = int(m.group(1))
    return out


def warning_line(report):
    """-> a GitHub Actions warning annotation when the run stopped on an error under OPENTOME_CI
    (like the DNB/LoC reachability steps), else None. A spent budget or a throttling source is
    the expected shape of a cold run, not a warning."""
    stopped = report.get("stopped")
    if not os.environ.get("OPENTOME_CI") or stopped in (None, "budget", "throttled", "offline"):
        return None
    return "::warning::cover uploads stopped on %s -- Open Library read from the cache; the fill resumes next build" % stopped


def main(dbpath):
    """The build stage: fetch within the budget, then say what the next `4b. covers` will swap."""
    budget = int(os.environ.get("OL_COVER_BUDGET", "600"))
    current = current_covers(dbpath)
    t0 = time.time()
    r = fetch(current, budget)
    multi = sum(1 for isbn, cid in current.items() if len((set(read_covers(isbn) or [])) | {cid}) >= 2)
    held = sum(1 for p in os.listdir(CACHE_DIR) if p.startswith("id-")) if os.path.isdir(CACHE_DIR) else 0
    swaps = sum(1 for isbn, cid in current.items() if best_cover(isbn, cid))
    print("  Open Library volumes %s; editions with several uploads %s; size records held %s, missing %s; "
          "cover lists missing %s; requests %s (%s details batches, %s sizes) in %.0fs; stopped: %s; "
          "claims 4b will swap for a larger upload: %s"
          % (format(len(current), ","), format(multi, ","), format(held, ","), format(r["left_ids"], ","),
             format(r["left_isbns"], ","), r["requests"], r["details_batches"], r["sizes"],
             time.time() - t0, r["stopped"] or "none", format(swaps, ",")))
    warn = warning_line(r)
    if warn:
        print(warn)
    return swaps


if __name__ == "__main__":
    try:
        main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(HERE), "build", "opentome.db"))
    except Exception as exc:                        # never fails the build: covers stay as they were
        print("  cover uploads skipped: %s: %s" % (exc.__class__.__name__, exc))
