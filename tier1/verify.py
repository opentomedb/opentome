"""Tier 1: cross-verify tier-0 Wikipedia records against independent sources.

Measures AGREEMENT, which is the calibration signal the product rests on.
Tier-0 gave completeness; this gives correctness.

  JP ISBNs -> openBD   (year-month precision -> compare at month)
  EN ISBNs -> Google Books (day precision -> compare exactly)

Everything is disk-cached so re-runs cost zero network and zero quota.
"""
import hashlib, json, os, re, sqlite3, sys, time, urllib.error, urllib.parse, urllib.request

import os


def _build(name):
    """Default build-output path. Never /tmp: macOS cleaned it and destroyed a
    fully-built catalogue. Outputs belong beside the cache, inside the repo."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    d = os.path.join(root, "build")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, name)


UA = "manga-metadata-research/0.1 (non-commercial catalogue evaluation)"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, ".cache")
_last = [0.0]


def _throttle(interval):
    w = interval - (time.time() - _last[0])
    if w > 0:
        time.sleep(w)
    _last[0] = time.time()


def _fetch(url, interval=0.35, retries=3, fresh=False, cache=True):
    """`fresh=True` bypasses the cache READ (still writes on success): used when the caller knows
    this exact url was cached from a stale answer it's deliberately trying to refresh -- otherwise
    a url that happens to already be cached (e.g. a size-1 chunk, whose url IS its single ISBN's
    own per-ISBN cache key) would just serve the stale answer back and never attempt a live call.
    `cache=False` neither reads nor writes the cache: a live request whose answer the caller keeps
    its own way (the registry's answers are kept by ISBN, see openbd_records)."""
    os.makedirs(CACHE, exist_ok=True)
    key = os.path.join(CACHE, hashlib.sha256(url.encode()).hexdigest()[:32] + ".json")
    if cache and not fresh and os.path.exists(key):
        with open(key, encoding="utf8") as f:
            return json.load(f)
    delay = 2.0
    for a in range(retries):
        _throttle(interval)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                d = json.load(r)
            if cache:
                with open(key, "w", encoding="utf8") as f:
                    json.dump(d, f, ensure_ascii=False)
            return d
        except urllib.error.HTTPError as e:
            if e.code in (429, 503) and a < retries - 1:
                time.sleep(delay); delay *= 2; continue
            return {"_http_error": e.code}
        except Exception as e:
            return {"_error": str(e)[:80]}
    return {"_error": "retries exhausted"}


def isbn13_valid(s):
    s = "".join(c for c in s if c.isdigit())
    if len(s) != 13:
        return None
    chk = sum((1 if i % 2 == 0 else 3) * int(c) for i, c in enumerate(s[:12]))
    return (10 - chk % 10) % 10 == int(s[12])


# The registry's answers are kept by ISBN, each with the time it was asked: .cache/openbd.sqlite, one row an
# ISBN, `summary` NULL where the registry held no record. Until 2026-12-08 an answer was kept under the request
# that fetched it, a block of 80 sorted ISBNs: one new ISBN moved every later block onto another address (up to
# ~760 fresh requests in one build), and a block that came round again was served its old answer, as old as
# the cache, so a record the registry had gained since was missing from that build -- no registry date, no
# "published" date type, nothing for the wrong-ISBN check to read. The request blocks cached before that day
# stay in .cache/ unread by this module (tier1/covers.py still scans them for ISBNs this store does not know).
#
# A record that carries a publication date is final. What has none -- an ISBN the registry did not hold, or a
# record it had not dated -- is asked again once the answer is this many days old: measured over the cache
# (2026-08-26..12-08), 234 records gained their date and whole runs of older volumes gained their record,
# while 5 of 57,000 dated records changed their month. Recurring cost: the undated and the unknown ISBNs
# (about 8,700 of 61,000) in ~110 requests once per window.
OPENBD_REFRESH_DAYS = 14


def _openbd_store(create=True):
    path = os.path.join(CACHE, "openbd.sqlite")
    if not create and not os.path.exists(path):
        return None
    os.makedirs(CACHE, exist_ok=True)
    db = sqlite3.connect(path, timeout=60)
    db.execute("CREATE TABLE IF NOT EXISTS entry (isbn TEXT PRIMARY KEY, asked REAL NOT NULL, summary TEXT)")
    return db


def openbd_records(isbns, size=80, failed=None, now=None, stats=None):
    """-> {isbn: its record's summary (title, series, pubdate, ...)} for the ISBNs the registry holds.

    Each answer is kept under its ISBN, so a new ISBN costs one request for itself and changes nothing for the
    others; what is asked again, and when, is OPENBD_REFRESH_DAYS above. Asked in blocks of `size` (openBD takes
    comma-separated ISBNs -- batched to keep it polite); a block that got no answer is tried once more at the
    end, and while the registry stays silent an ISBN's last answer keeps serving. An ISBN that was never
    answered is skipped; a caller that must tell "no record" from "never answered" passes a list as `failed`
    and finds those ISBNs in it. `stats`, a dict, receives the call's tally."""
    now = time.time() if now is None else now
    isbns = list(dict.fromkeys(isbns))
    db = _openbd_store()
    try:
        have = {}
        for i in range(0, len(isbns), 500):
            part = isbns[i:i + 500]
            for isbn, asked, summary in db.execute(
                    "SELECT isbn, asked, summary FROM entry WHERE isbn IN (%s)" % ",".join("?" * len(part)), part):
                have[isbn] = (asked, None if summary is None else json.loads(summary))

        def due(isbn):
            if isbn not in have:
                return True
            asked, summary = have[isbn]
            if summary is not None and parse_openbd_pubdate(summary.get("pubdate")):
                return False
            return now - asked > OPENBD_REFRESH_DAYS * 86400

        ask = [i for i in isbns if due(i)]
        tally = {"isbns": len(isbns), "asked": len(ask), "requests": 0, "unanswered": 0}
        for _attempt in (1, 2):
            again = []
            for i in range(0, len(ask), size):
                chunk = ask[i:i + size]
                d = _fetch("https://api.openbd.jp/v1/get?isbn=" + ",".join(chunk), interval=0.5, cache=False)
                tally["requests"] += 1
                # one entry per ISBN asked, in order, null where the registry holds nothing: anything else is
                # no answer (pairing a shorter list with the block would give records to the wrong ISBNs)
                if not isinstance(d, list) or len(d) != len(chunk):
                    again.extend(chunk)
                    continue
                for isbn, rec in zip(chunk, d):
                    summary = (rec.get("summary") or {}) if rec else None
                    have[isbn] = (now, summary)
                    db.execute("INSERT OR REPLACE INTO entry VALUES (?,?,?)",
                               (isbn, now, None if summary is None else json.dumps(summary, ensure_ascii=False)))
                db.commit()
            ask = again
            if not ask:
                break
        tally["unanswered"] = len(ask)
    finally:
        db.close()
    if failed is not None:
        failed.extend(i for i in ask if i not in have)
    if stats is not None:
        stats.update(tally)
    return {i: have[i][1] for i in isbns if i in have and have[i][1] is not None}


def openbd_covers():
    """{isbn: its cover's address, or None} for every ISBN the registry was asked about -- None where it holds
    no record, or a record without a cover. Reading never creates the store."""
    db = _openbd_store(create=False)
    if db is None:
        return {}
    try:
        return {isbn: None if summary is None else (json.loads(summary).get("cover") or None)
                for isbn, summary in db.execute("SELECT isbn, summary FROM entry")}
    finally:
        db.close()


def openbd_batch(isbns, size=80):
    """-> {isbn: publication date} for the ISBNs openBD dates (the same requests as openbd_records)."""
    out = {}
    for isbn, summary in openbd_records(isbns, size).items():
        iso = parse_openbd_pubdate(summary.get("pubdate"))
        if iso:
            out[isbn] = iso
    return out


def parse_openbd_pubdate(pd):
    """openBD pubdate shapes seen in the cache: '201003', '20100317',
    '2010-03-17', '2010-3', '2014-5 (第9刷)', '2011-6-30', '2012-7-'.

    The old code stripped every non-digit and cut at 6, so '2014-5 (第9刷)'
    became '2014-59' -- 53 such month-57-to-94 dates WON resolution -- and
    3,568 day-precision dates were thrown away as year-month. Parse the shape
    explicitly, keep the day when it exists, and refuse invalid months/days.
    """
    import datetime
    s = re.sub(r"[（(].*?[)）]", "", pd or "").strip()      # drop reprint notes
    m = re.match(r"^(\d{4})[-/.]?(\d{1,2})?[-/.]?(\d{1,2})?", s)
    if not m or not m.group(1):
        return None
    y = int(m.group(1))
    if not 1900 <= y <= 2100:
        return None
    mo = int(m.group(2)) if m.group(2) else None
    d = int(m.group(3)) if m.group(3) else None
    if mo is not None and not 1 <= mo <= 12:
        return None
    if d is not None:
        try:
            datetime.date(y, mo, d)
            return f"{y:04d}-{mo:02d}-{d:02d}"
        except (ValueError, TypeError):
            d = None
    if mo is not None:
        return f"{y:04d}-{mo:02d}"
    return f"{y:04d}"


def gbooks(isbn, key):
    url = ("https://www.googleapis.com/books/v1/volumes?q=isbn:" + isbn +
           ("&key=" + key if key else ""))
    d = _fetch(url, interval=0.35)
    if not isinstance(d, dict) or d.get("totalItems", 0) == 0 or "items" not in d:
        return None
    return (d["items"][0].get("volumeInfo") or {}).get("publishedDate")


def main():
    key = os.environ.get("GOOGLE_BOOKS_API_KEY", "")
    data = json.load(open(sys.argv[1] if len(sys.argv) > 1 else _build("tier0_16.json")))
    vols = [v for r in data.values() for v in r.get("volumes", [])]

    # records nest per-market data under `markets` since the release-line split
    def M(v, role):
        return (v.get("markets") or {}).get(role) or {}
    for v in vols:                       # flatten for this module's local use
        for role, pre in (("original", "original"), ("licensed", "licensed")):
            m = M(v, role)
            if m.get("date"):
                v[pre + "_date"] = m["date"]
            if m.get("isbn13"):
                v[pre + "_isbn"] = m["isbn13"]
    jp = [v for v in vols if v.get("original_isbn") and v.get("original_date")]
    en = [v for v in vols if v.get("licensed_isbn") and v.get("licensed_date")]
    print(f"records: {len(vols)}  |  JP verifiable: {len(jp)}  EN verifiable: {len(en)}")

    # --- ISBN checksum (free correctness signal) ---
    for label, rows, fld in (("JP", jp, "original_isbn"), ("EN", en, "licensed_isbn")):
        res = [isbn13_valid(v[fld]) for v in rows]
        ok = sum(1 for x in res if x is True); bad = sum(1 for x in res if x is False)
        print(f"  {label} ISBN-13 checksum: {ok} valid, {bad} INVALID, {len(res)-ok-bad} not-13")

    # --- JP vs openBD, compared at month precision ---
    print("\n=== JP: Wikipedia vs openBD (month precision) ===")
    got = openbd_batch(sorted({v["original_isbn"] for v in jp}))
    agree = disagree = missing = 0
    jp_bad = []
    for v in jp:
        o = got.get(v["original_isbn"])
        if not o:
            missing += 1; continue
        if len(o) == 4:
            ok = v["original_date"][:4] == o
        else:
            ok = v["original_date"][:7] == o
        if ok: agree += 1
        else:
            disagree += 1
            jp_bad.append((v.get("article","")[:34], v["volume"], v["original_date"], o))
    tot = agree + disagree
    print(f"  found in openBD: {tot}/{len(jp)}  (not found: {missing})")
    if tot:
        print(f"  AGREE {agree} ({agree/tot*100:.1f}%)   DISAGREE {disagree} ({disagree/tot*100:.1f}%)")
    for r in jp_bad[:12]:
        print(f"    ! {r[0]:<34} v{r[1]:<4} wiki={r[2]}  openBD={r[3]}")

    # --- EN vs Google Books, day precision ---
    print("\n=== EN: Wikipedia vs Google Books (day precision) ===")
    if not key:
        print("  (no GOOGLE_BOOKS_API_KEY set -- skipped)"); return
    ex = near = off = miss = coarse = 0
    en_bad = []
    for i, v in enumerate(en):
        g = gbooks(v["licensed_isbn"], key)
        if not g:
            miss += 1; continue
        if len(g) < 10:
            coarse += 1
            continue
        if g == v["licensed_date"]:
            ex += 1
        else:
            from datetime import date
            try:
                a = date(*map(int, v["licensed_date"].split("-")))
                b = date(*map(int, g.split("-")))
                d = abs((a - b).days)
            except Exception:
                d = 9999
            if d <= 7: near += 1
            else:
                off += 1
                en_bad.append((v.get("article","")[:34], v["volume"], v["licensed_date"], g, d))
        if i % 60 == 0 and i:
            print(f"    ...{i}/{len(en)}")
    tot = ex + near + off
    print(f"  found w/ day precision: {tot}/{len(en)}  (coarse date: {coarse}, not found: {miss})")
    if tot:
        print(f"  EXACT {ex} ({ex/tot*100:.1f}%)  WITHIN-7d {near} ({near/tot*100:.1f}%)  OFF {off} ({off/tot*100:.1f}%)")
    for r in en_bad[:12]:
        print(f"    ! {r[0]:<34} v{r[1]:<4} wiki={r[2]}  gbooks={r[3]}  ({r[4]}d)")


if __name__ == "__main__":
    main()
