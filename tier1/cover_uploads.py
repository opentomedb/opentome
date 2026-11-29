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
import json, os, sys, time, urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import verify as _V

CACHE_DIR = os.path.join(_V.CACHE, "ol-covers")
THRESHOLD = 450          # a current cover narrower than this is "small"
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
        return False
    return (time.time() - os.path.getmtime(p)) / 86400 > NEG_REFRESH_DAYS


def is_ok(rec):
    """An ok record with positive integer width and height -- the only kind that can be chosen."""
    if not rec or not rec.get("ok"):
        return False
    w, h = rec.get("width"), rec.get("height")
    return isinstance(w, int) and isinstance(h, int) and w > 0 and h > 0


# ── the choice ──────────────────────────────────────────────────────────────────────────────────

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
        floor = current["width"]
    else:
        floor = 0                      # a dead or unusable current: any portrait upload is better
    best = None
    for cid in sorted(set(ids)):
        if cid == current_id:
            continue
        rec = read_size(cid)
        if not is_ok(rec) or rec["height"] < rec["width"] or rec["width"] <= floor:
            continue
        if best is None or rec["width"] > best[0]:
            best = (rec["width"], cid)
    return best[1] if best else None
