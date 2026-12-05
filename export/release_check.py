"""The release check, in SHADOW form: what changed between a new build and the live release, and whether an
automatic publish would ship it or hold it. It publishes nothing, uploads nothing to a release and posts nothing.

    python3 export/release_check.py NEW LIVE --build-sha SHA [--repo-dir .] --out PATH [--summary PATH] [--no-github]

Design: docs/superpowers/specs/2026-12-04-catalogue-upkeep-design.md (git-ignored), Part 1. Nick, 2026-12-04:
build the shadow check "as long as it doesn't effect myself or current users or negatively alter the database".
The catalogue workflow runs it after every non-publishing build as its own job (continue-on-error: it ships
nothing, so it may never turn a run red); its JSON is a run artifact and its summary is the job summary.

The automatic bar gates on the KIND of change, not its size: growth (new volumes, empty values filled) passes;
anything removed, renamed, re-keyed in bulk, overwritten in bulk or out of pattern holds, and so does any
pipeline commit since the live release (a code round is reviewed by a person). Limits marked "provisional" are
set from the shadow weeks' data before automatic publishing is ever switched on.
"""
import json
import os
import sqlite3
from collections import Counter
from urllib.request import pathname2url

DEGRADED_KEYS = ("dnb_degraded", "loc_degraded", "bnf_degraded")
MAX_REDIRECT_HOPS = 5


def _empty(v):
    return v is None or str(v).strip() == ""


def _val(v):
    return None if _empty(v) else str(v).strip()


def _open(path):
    return sqlite3.connect("file:%s?mode=ro" % pathname2url(os.path.abspath(path)), uri=True)


def _tables(db):
    return {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def _load(path):
    """One artifact, as plain dicts: lines {tome_id: (work, name, language)}, volumes {tome_id: (line, date,
    isbn, title)}, works {tome_work_id}, redirects {old: (new, reason)}, meta {key: value}."""
    db = _open(path)
    try:
        tables = _tables(db)
        line_of_gcd, lines = {}, {}
        for gcd, tid, work, name, lang in db.execute(
                "SELECT gcd_series_id, tome_id, tome_work_id, name, language FROM series"):
            if _empty(tid):
                continue
            line_of_gcd[gcd] = tid
            lines[tid] = (_val(work), _val(name), _val(lang))
        volumes = {}
        for tid, gcd, date, isbn, title in db.execute(
                "SELECT tome_id, gcd_series_id, release_date, isbn13, title FROM volumes"):
            if _empty(tid):
                continue
            volumes[tid] = (line_of_gcd.get(gcd), _val(date), _val(isbn), _val(title))
        redirects = {}
        if "id_redirect" in tables:
            for old, new, reason in db.execute("SELECT old_tome_id, new_tome_id, reason FROM id_redirect"):
                if not _empty(old):
                    redirects[old] = (_val(new), _val(reason))
        meta = dict(db.execute("SELECT key, value FROM meta")) if "meta" in tables else {}
    finally:
        db.close()
    works = {w for w, _, _ in lines.values() if w}
    try:
        krcn_works = set(json.loads(meta.get("krcn_ids") or "{}").get("works") or [])
    except (ValueError, AttributeError):
        krcn_works = set()
    return {"lines": lines, "volumes": volumes, "works": works, "redirects": redirects, "meta": meta,
            "krcn_works": krcn_works}


def _resolve(redirects, old):
    """Follow id_redirect from old (at most MAX_REDIRECT_HOPS hops) -> (final id or None, first hop's reason)."""
    cur, reason = old, None
    for _ in range(MAX_REDIRECT_HOPS):
        hop = redirects.get(cur)
        if not hop or not hop[0]:
            break
        if reason is None:
            reason = hop[1]
        cur = hop[0]
    return (cur if cur != old else None), reason


def _date_change(old, new):
    """(kind, is_fill) for a release date that differs; old and new already normalised."""
    if old is None:
        return None, True
    if new is None:
        return "date_removed", False
    if new.startswith(old):          # "2026" -> "2026-05-12": a finer date, growth
        return None, True
    return ("year" if old[:4] != new[:4] else "date"), False


def diff_artifacts(new_path, live_path):
    """The change list between the new artifact and the live one (see the plan's Task 1 interface)."""
    new, live = _load(new_path), _load(live_path)
    out = {"added": {"works": [], "lines": [], "volumes": []}, "added_by_market": {}, "filled": [],
           "overwritten": [], "titles_changed": [], "renamed": [], "rekeyed": [], "merged": [], "retired": [],
           "new_library_works": [], "degraded": {}}
    absorbed = set()     # redirect targets of explained moves: not "added"

    # live ids gone from the new artifact
    for vid in sorted(set(live["volumes"]) - set(new["volumes"])):
        target, reason = _resolve(new["redirects"], vid)
        isbn = live["volumes"][vid][2]
        if target in new["volumes"] and isbn and new["volumes"][target][2] == isbn and reason != "retired":
            out["rekeyed"].append({"old": vid, "new": target, "isbn": isbn})
            absorbed.add(target)
        else:
            out["retired"].append({"id": vid, "entity": "volume"})
    for kind, have_live, have_new in (("line", live["lines"], new["lines"]), ("work", live["works"], new["works"])):
        for tid in sorted(set(have_live) - set(have_new)):
            target, reason = _resolve(new["redirects"], tid)
            if target in have_new and reason != "retired":
                out["merged"].append({"old": tid, "new": target, "entity": kind})
                absorbed.add(target)
            else:
                out["retired"].append({"id": tid, "entity": kind})

    # added
    out["added"]["works"] = sorted(new["works"] - live["works"] - absorbed)
    out["added"]["lines"] = sorted(set(new["lines"]) - set(live["lines"]) - absorbed)
    markets = Counter()
    for vid in sorted(set(new["volumes"]) - set(live["volumes"]) - absorbed):
        line = new["volumes"][vid][0]
        market = new["lines"].get(line, (None, None, None))[2]
        out["added"]["volumes"].append({"id": vid, "line": line, "market": market})
        markets[market] += 1
    out["added_by_market"] = dict(markets)

    # lines in both: renamed
    for tid in sorted(set(new["lines"]) & set(live["lines"])):
        old_name, new_name = live["lines"][tid][1], new["lines"][tid][1]
        if old_name != new_name:
            out["renamed"].append({"line": tid, "old": old_name, "new": new_name})

    # volumes in both: values
    for vid in sorted(set(new["volumes"]) & set(live["volumes"])):
        o_line, o_date, o_isbn, o_title = live["volumes"][vid]
        n_line, n_date, n_isbn, n_title = new["volumes"][vid]
        if o_line != n_line:
            out["overwritten"].append({"volume": vid, "line": n_line, "field": "line", "old": o_line,
                                       "new": n_line, "kind": "line"})
        if o_date != n_date:
            kind, fill = _date_change(o_date, n_date)
            if fill:
                out["filled"].append({"volume": vid, "line": n_line, "field": "release_date", "new": n_date})
            else:
                out["overwritten"].append({"volume": vid, "line": n_line, "field": "release_date", "old": o_date,
                                           "new": n_date, "kind": kind})
        if o_isbn != n_isbn:
            if o_isbn is None:
                out["filled"].append({"volume": vid, "line": n_line, "field": "isbn13", "new": n_isbn})
            else:
                out["overwritten"].append({"volume": vid, "line": n_line, "field": "isbn13", "old": o_isbn,
                                           "new": n_isbn, "kind": "isbn_removed" if n_isbn is None else "isbn"})
        if o_title != n_title:
            out["titles_changed"].append({"volume": vid, "old": o_title, "new": n_title})

    out["new_library_works"] = sorted(new["krcn_works"] - live["krcn_works"])
    out["degraded"] = {k: new["meta"][k] for k in DEGRADED_KEYS if not _empty(new["meta"].get(k))}
    return out
