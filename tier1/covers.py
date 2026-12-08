"""Per-volume cover URLs, keyed by the edition's ISBN. Cache only -- zero requests.

The rule that makes a cover right: it is looked up by the ISBN of the exact
edition, never by a title search. A title search returns *a* cover for *some*
edition of *something* with that name, which is how a volume ends up wearing
another volume's face. Both sources below are queried by ISBN and both were
already fetched for date/page enrichment, so every URL here comes from the
disk cache.

  Open Library `api/books?bibkeys=ISBN:…&jscmd=data`  -> rec.cover.large   (EN, FR)
  openBD      `v1/get?isbn=…`                          -> summary.cover       (JP)

Only a URL and its source are stored -- never the image. Mangarr fetches at
display time into its own cache; nothing is hosted. A record without a cover
yields no claim. One placeholder does exist: Open Library sometimes answers with a
cover whose id is -1 (".../b/id/-1-L.jpg" -- a removed or never-uploaded cover), which
redirects to a 404 on archive.org (15 volumes in opentome-2026-09-24, e.g. Kaiju No. 8
Relax, Haikyu!!). `ol_cover_ok` drops any Open Library cover id that isn't positive;
openBD leaves `cover` empty when it has none.
"""
import datetime, glob, json, os, re, sqlite3, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "schema"))
from load import LICENCE

CACHE = os.path.join(ROOT, ".cache")
NOW = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


_OL_ID = re.compile(r"/b/id/(-?\d+)-[SML]\.jpg")


def ol_cover_ok(url):
    """False for an Open Library cover URL whose numeric id is not positive (-1 = no cover)."""
    m = _OL_ID.search(url or "")
    return not (m and int(m.group(1)) <= 0)


def covers_from_cache(verbose=True):
    """-> {isbn13: (url, source)} from every cached Open Library / openBD response. An Open
    Library ISBN prefers its per-ISBN entry (tier1/enrich_more.ol_entry) when one exists --
    deterministic, since ol_adopt ranks conflicting cached variants instead of picking by
    glob/filesystem order -- and falls back to today's raw-batch scan (first cached batch
    encountered wins) only for an ISBN ol_adopt has never derived an entry for. The registry's
    cover for an ISBN is its own newest answer for that ISBN (tier1/verify.py keeps them by ISBN,
    and takes the records of the request blocks cached before 2026-12-08 over), or none when that
    answer has no cover; a block's record serves only until the store exists."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import enrich_more as _EM
    out, files = {}, 0
    for f in glob.glob(os.path.join(CACHE, "*.json")):
        try:
            with open(f, encoding="utf8") as fh:
                d = json.load(fh)
        except Exception:
            continue
        files += 1
        if isinstance(d, dict) and d and all(k.startswith("ISBN:") for k in list(d)[:3]):
            for key, rec in d.items():
                isbn = key.split(":", 1)[1]
                if isbn in out:
                    continue
                entry = _EM.ol_entry(isbn)
                pick = rec if entry is None else entry
                cover = (pick or {}).get("cover") or {}
                url = cover.get("large") or cover.get("medium")
                if url and ol_cover_ok(url):
                    out[isbn] = (url, "openlibrary")
        elif isinstance(d, list) and any(isinstance(x, dict) and "summary" in x for x in d):
            # openBD answers a batch as a list with a null per unknown ISBN; a batch whose
            # FIRST ISBN was unknown used to be skipped whole (164 covers lost).
            for rec in d:
                if not isinstance(rec, dict):
                    continue
                s = rec.get("summary") or {}
                isbn, url = s.get("isbn"), s.get("cover")
                if isbn and url and isbn not in out:
                    out[isbn] = (url, "openbd")
    for isbn, url in _EM._V.openbd_covers().items():
        if out.get(isbn, (None, "openbd"))[1] != "openbd":
            continue                               # an Open Library cover is not displaced
        if url:
            out[isbn] = (url, "openbd")
        else:
            out.pop(isbn, None)
    if verbose:
        by = {}
        for _, src in out.values():
            by[src] = by.get(src, 0) + 1
        print("  cache files %s -> cover URLs for %s ISBNs (%s)" % (
            format(files, ","), format(len(out), ","),
            ", ".join("%s %s" % (k, format(v, ",")) for k, v in sorted(by.items()))))
    return out


_OL_SIZED_ID = re.compile(r"(/b/id/)(\d+)(-[SML]\.jpg)$")


def swap_url(url, isbn):
    """An Open Library -L URL with the id of the edition's larger upload in place of the current
    one, when tier1/cover_uploads.best_cover names one (a small current cover, a larger portrait
    upload of the SAME edition, both measured); otherwise the URL as given. Same -L form, so
    export/to_mangarr.original_cover_url still turns it into the original-size route."""
    m = _OL_SIZED_ID.search(url or "")
    if not m or "covers.openlibrary.org" not in url:
        return url
    try:
        import cover_uploads as _CU
        best = _CU.best_cover(isbn, int(m.group(2)))
    except Exception:                  # a corrupt cache file must never fail the cover stage
        return url
    if best is None:
        return url
    return url[:m.start(2)] + str(best) + url[m.end(2):]


def run(dbpath, verbose=True):
    db = sqlite3.connect(dbpath, timeout=60)
    covers = covers_from_cache(verbose)
    rows = db.execute("SELECT id, isbn13 FROM volume WHERE isbn13 IS NOT NULL").fetchall()
    ins = swapped = 0
    for vid, isbn in rows:
        hit = covers.get(isbn)
        if not hit:
            continue
        url, src = hit
        if src == "openlibrary":
            larger = swap_url(url, isbn)
            if larger != url:
                url, swapped = larger, swapped + 1
        db.execute("""INSERT OR REPLACE INTO claim
            (entity,entity_id,field,value,source,source_url,licence,retrieved_at)
            VALUES('volume',?,'cover_url',?,?,?,?,?)""",
            (vid, url, src, url, LICENCE[src], NOW))
        ins += 1
    db.commit()
    if verbose:
        print("  volumes with an ISBN %s -> cover_url claims %s (%.1f%%); swapped %s cover ids for a larger upload"
              % (format(len(rows), ","), format(ins, ","), 100.0 * ins / max(1, len(rows)), format(swapped, ",")))
    return ins


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "build", "opentome.db"))
