"""Where each shipped volume value came from: the strongest source we READ that carries the value the artifact ships.

    python3 export/value_sources.py <pipeline db> <artifact>      # prints the label counts

Design: docs/superpowers/specs/2026-12-04-catalogue-upkeep-design.md (git-ignored), Part 2. The label names what we
read, not what that page cited: a `publisher` claim read from a Wikipedia article (via = en / fr / de / ja) is
Wikipedia's citation of a publisher page we never fetched, so it is `wikipedia`. It is not the resolver's winner
either (tier2/resolve.py ranks those publisher citations above the national libraries): a later lock may only
rest on a source we actually read, so among the claims carrying the shipped value the strongest one names it.

Filled into the artifact at the end of stage 8 (export/to_mangarr.py); the site reads the columns.
"""
import os
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from urllib.request import pathname2url

WIKI_VIAS = ("en", "fr", "de", "ja")
# A release list (lnrelease, tier0/release_lists.py) is named last: it names a value only where no article, library
# or open database we read carries it, so adding the list moved no label of an earlier release.
DISPLAY_ORDER = ("correction", "dnb", "bnf", "loc", "publisher", "openbd", "openlibrary", "wikipedia", "lnrelease",
                 "mangarelease", "prh", "madb")
_RANK = {s: i for i, s in enumerate(DISPLAY_ORDER)}
FIELDS = ("release_date", "isbn13")


def source_label(source, via):
    if source in ("override", "correction"):
        return "correction"
    if source == "publisher" and via:
        if via not in WIKI_VIAS:     # else a new Wikipedia's citations would pass as read from the publisher
            raise ValueError("publisher claim via %r: not a Wikipedia language in WIKI_VIAS; add it if it is one" % via)
        return "wikipedia"
    return source


def _open(path):
    return sqlite3.connect("file:%s?mode=ro" % pathname2url(os.path.abspath(path)), uri=True)


def _digits(v):
    return re.sub(r"[^0-9]", "", v or "")


def _carries(field, claim_value, shipped):
    if field == "isbn13":
        return _digits(claim_value) == shipped
    v = (claim_value or "").strip()
    return v == shipped or (len(shipped) == 4 and v.endswith("-01-01") and v[:4] == shipped)


def volume_sources(pipeline_db, artifact_db):
    """{tome_id: {"release_date": label or None, "isbn13": label or None}} for every artifact volume."""
    art = _open(artifact_db)
    try:
        shipped, projected = {}, set()
        for tid, date, raw, isbn, kind in art.execute(
                "SELECT tome_id, release_date, release_date_raw, isbn13, release_date_type FROM volumes "
                "WHERE tome_id IS NOT NULL"):
            d = (raw or date or "").strip() or None
            i = _digits(isbn) or None
            shipped[tid] = {"release_date": d, "isbn13": i}
            if kind == "projected":
                projected.add(tid)
    finally:
        art.close()
    claims = defaultdict(list)
    pipe = _open(pipeline_db)
    try:
        for eid, field, value, source, via in pipe.execute(
                "SELECT entity_id, field, value, source, via FROM claim WHERE entity='volume' AND field IN (?, ?)",
                FIELDS):
            if eid in shipped:
                claims[(eid, field)].append((value, source_label(source, via)))
        # a planned month (release_date_type 'projected') is a projected_date claim (DNB 263, LoC), never a date
        for eid, value, source, via in pipe.execute(
                "SELECT entity_id, value, source, via FROM claim WHERE entity='volume' AND field='projected_date'"):
            if eid in projected:
                claims[(eid, "release_date")].append((value, source_label(source, via)))
        for eid, field, value in pipe.execute(
                "SELECT entity_id, field, value FROM override WHERE entity='volume' AND field IN (?, ?)", FIELDS):
            if eid in shipped:
                claims[(eid, field)].append((value, "correction"))
    finally:
        pipe.close()
    out = {}
    for tid, values in shipped.items():
        row = {}
        for field in FIELDS:
            val = values[field]
            if val is None:
                row[field] = None
                continue
            labels = [lab for v, lab in claims.get((tid, field), ()) if _carries(field, v, val)]
            row[field] = min(labels, key=lambda lab: _RANK.get(lab, len(DISPLAY_ORDER))) if labels else "derived"
        out[tid] = row
    return out


if __name__ == "__main__":
    s = volume_sources(sys.argv[1], sys.argv[2])
    for field in FIELDS:
        print(field, Counter(v[field] for v in s.values()).most_common())
