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
import argparse
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
from collections import Counter
from urllib.request import pathname2url

DEGRADED_KEYS = ("dnb_degraded", "loc_degraded", "bnf_degraded")
MAX_REDIRECT_HOPS = 5

# The automatic bar. Zero limits are the spec's; the others are provisional: set from shadow data.
LIMITS = {
    "degraded": 0,
    "retired": 0,
    "merged": 0,               # a line or work id that moved (merge or re-key)
    "rekeyed": 50,             # provisional: set from shadow data (37 on 11-07, 33 in 11-23..29)
    "renamed": 0,              # Mangarr keeps the name from add time; a bad rename sticks
    "new_library_works": 0,    # where duplicate works come from
    "isbn_overwrites": 5,      # provisional: set from shadow data ("a handful")
    "year_overwrites": 10,     # provisional: set from shadow data (a year counts more than a day)
    "date_overwrites": 100,    # provisional: set from shadow data
    "line_moves": 0,           # a volume that changed line (same id, or re-keyed onto a line its own did not go to)
    "restructured": 0,         # a volume renumbered; a line that changed language or work
    "anilist_overwrites": 0,   # a line's AniList id replaced or removed (filling an empty one is growth)
    "overwrites_one_line": 3,
    "market_surge": 300,       # provisional: becomes ~3x the shadow-week median per market
}
REPO = "opentomedb/opentome"
# Every dispatched run, whatever became of it: a publish whose upload succeeded is live even when a later
# step or a re-run of the run failed.
RUNS_API = "repos/%s/actions/workflows/catalogue.yml/runs?event=workflow_dispatch&per_page=100" % REPO
# The last release published before a publish run's title named its file (2026-12-08): opentome-2026-12-08,
# built and published by run 48010591538. file sha256 -> the commit that built it. Earlier releases are unknown.
BEFORE_THE_TITLE = {"5faa8a8da014c8a2b130e609f55c894b8ec7c03c1576eb15831d1e70966f9539":
                    "0fb88cb2dc3aa1f461340a81626c64657a00200f"}
# Paths whose commits can change what a build produces. A commit touching any of them since the live release
# means a person reviews the release (code rounds are reviewed today; the bar is for data-only weeks).
PIPELINE_PATHS = ("tier0", "tier1", "tier2", "export", "schema", "corrections", ".github/workflows/catalogue.yml")
CHANGE_KEYS = ("filled", "overwritten", "titles_changed", "renamed", "rekeyed", "merged", "retired",
               "restructured", "anilist", "new_library_works")
GIT_TIMEOUT = 60               # seconds; a stalled git or gh call means "unknown", never a hung job
# the published file's sha256 in a publish run's title (catalogue.yml `run-name`), as it was typed
_TITLE_SHA256 = re.compile(r"(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])", re.I)


def _empty(v):
    return v is None or str(v).strip() == ""


def _val(v):
    return None if _empty(v) else str(v).strip()


def _open(path):
    return sqlite3.connect("file:%s?mode=ro" % pathname2url(os.path.abspath(path)), uri=True)


def _tables(db):
    return {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def _load(path):
    """One artifact, as plain dicts: lines {tome_id: (work, name, language, anilist_id)}, volumes {tome_id: (line,
    date, isbn, title, volume_number)}, works {tome_work_id}, redirects {old: (new, reason)}, meta {key: value}.
    A volume's date is release_date_raw (every precision; release_date holds day dates only), else release_date."""
    db = _open(path)
    try:
        tables = _tables(db)
        line_of_gcd, lines = {}, {}
        for gcd, tid, work, name, lang, anilist in db.execute(
                "SELECT gcd_series_id, tome_id, tome_work_id, name, language, anilist_id FROM series"):
            if _empty(tid):
                continue
            line_of_gcd[gcd] = tid
            lines[tid] = (_val(work), _val(name), _val(lang), _val(anilist))
        volumes = {}
        for tid, gcd, date, raw, isbn, title, num in db.execute(
                """SELECT tome_id, gcd_series_id, release_date, release_date_raw, isbn13, title, volume_number
                   FROM volumes"""):
            if _empty(tid):
                continue
            volumes[tid] = (line_of_gcd.get(gcd), _val(raw) or _val(date), _val(isbn), _val(title), _val(num))
        redirects = {}
        if "id_redirect" in tables:
            for old, new, reason in db.execute("SELECT old_tome_id, new_tome_id, reason FROM id_redirect"):
                if not _empty(old):
                    redirects[old] = (_val(new), _val(reason))
        meta = dict(db.execute("SELECT key, value FROM meta")) if "meta" in tables else {}
    finally:
        db.close()
    works = {line[0] for line in lines.values() if line[0]}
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
           "restructured": [], "anilist": [], "new_library_works": [], "degraded": {}}
    absorbed = set()     # redirect targets of explained moves: not "added"

    # live ids gone from the new artifact
    for vid in sorted(set(live["volumes"]) - set(new["volumes"])):
        target, reason = _resolve(new["redirects"], vid)
        isbn = live["volumes"][vid][2]
        if target in new["volumes"] and isbn and new["volumes"][target][2] == isbn and reason != "retired":
            if target in live["volumes"]:       # folded into a volume that was already live: a merge
                out["merged"].append({"old": vid, "new": target, "entity": "volume"})
            else:
                out["rekeyed"].append({"old": vid, "new": target, "isbn": isbn,
                                       "old_line": live["volumes"][vid][0], "new_line": new["volumes"][target][0]})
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
        market = new["lines"].get(line, (None, None, None, None))[2] or "unknown"
        out["added"]["volumes"].append({"id": vid, "line": line, "market": market})
        markets[market] += 1
    out["added_by_market"] = dict(markets)

    # lines in both: renamed, restructured, AniList
    for tid in sorted(set(new["lines"]) & set(live["lines"])):
        o_work, o_name, o_lang, o_al = live["lines"][tid]
        n_work, n_name, n_lang, n_al = new["lines"][tid]
        if o_name != n_name:
            out["renamed"].append({"line": tid, "old": o_name, "new": n_name})
        for field, o, n in (("language", o_lang, n_lang), ("tome_work_id", o_work, n_work)):
            if o != n:
                out["restructured"].append({"id": tid, "entity": "line", "field": field, "old": o, "new": n})
        if o_al != n_al:
            kind = "fill" if o_al is None else ("remove" if n_al is None else "replace")
            out["anilist"].append({"line": tid, "old": o_al, "new": n_al, "kind": kind})

    # volumes in both: values
    for vid in sorted(set(new["volumes"]) & set(live["volumes"])):
        o_line, o_date, o_isbn, o_title, o_num = live["volumes"][vid]
        n_line, n_date, n_isbn, n_title, n_num = new["volumes"][vid]
        if o_num != n_num:
            out["restructured"].append({"id": vid, "entity": "volume", "field": "volume_number", "old": o_num,
                                        "new": n_num})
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


def _kinds(changes, *kinds):
    return sum(1 for o in changes["overwritten"] if o["kind"] in kinds)


def verdict(changes, code_commits, stale):
    """Would an automatic publish ship this change list? code_commits: pipeline commits since the live release's
    build commit (a list), or None when that is unknown. stale: the live file is not the one the build carried
    ids from. -> {decision, data_decision, reasons, rules}; data_decision ignores the code rule."""
    per_line = Counter(o["line"] for o in changes["overwritten"])
    line_dest = {m["old"]: m["new"] for m in changes["merged"] if m["entity"] == "line"}
    rekey_moves = sum(1 for r in changes["rekeyed"]
                      if r.get("new_line") != line_dest.get(r.get("old_line"), r.get("old_line")))
    values = {
        "degraded": len(changes["degraded"]),
        "retired": len(changes["retired"]),
        "merged": len(changes["merged"]),
        "rekeyed": len(changes["rekeyed"]),
        "renamed": len(changes["renamed"]),
        "new_library_works": len(changes["new_library_works"]),
        "isbn_overwrites": _kinds(changes, "isbn", "isbn_removed"),
        "year_overwrites": _kinds(changes, "year", "date_removed"),
        "date_overwrites": _kinds(changes, "date"),
        "line_moves": _kinds(changes, "line") + rekey_moves,
        "restructured": len(changes["restructured"]),
        "anilist_overwrites": sum(1 for a in changes["anilist"] if a["kind"] != "fill"),
        "overwrites_one_line": max(per_line.values()) if per_line else 0,
        "market_surge": max(changes["added_by_market"].values()) if changes["added_by_market"] else 0,
    }
    rules = [{"rule": "stale_comparison", "value": bool(stale), "limit": False, "ok": not stale},
             {"rule": "code_changed", "value": "unknown" if code_commits is None else len(code_commits),
              "limit": 0, "ok": code_commits is not None and len(code_commits) == 0}]
    rules += [{"rule": k, "value": v, "limit": LIMITS[k], "ok": v <= LIMITS[k]} for k, v in values.items()]
    rules.append({"rule": "frozen_source", "value": "not evaluated in shadow", "limit": None, "ok": None})

    def reason(r):
        if r["value"] == "unknown":
            return "%s unknown" % r["rule"]
        if r["rule"] == "stale_comparison":
            return "stale_comparison: the live file is not the one this build carried ids from"
        return "%s %s > %s" % (r["rule"], r["value"], r["limit"])

    changed = any(changes[k] for k in CHANGE_KEYS) or any(changes["added"].values())
    failed = [r for r in rules if r["ok"] is False]
    data_failed = [r for r in failed if r["rule"] != "code_changed"]
    if not changed:
        decision = data_decision = "nothing_changed"
    else:
        decision = "would_hold" if failed else "would_publish"
        data_decision = "would_hold" if data_failed else "would_publish"
    return {"decision": decision, "data_decision": data_decision,
            "reasons": [reason(r) for r in failed] if changed else [], "rules": rules}


def gh_api(path):
    """GET a GitHub REST path through the gh CLI (GH_TOKEN from the environment)."""
    out = subprocess.run(["gh", "api", path], capture_output=True, text=True, check=True,
                         timeout=GIT_TIMEOUT).stdout
    return json.loads(out)


def live_build_commit(gh_json, live_sha):
    """The commit that built the live release, or None: unknown, which holds. A wrong commit is worse than none.

    A publish ships the file of a build-only run of the very commit it runs on (catalogue.yml's `publish` job,
    export/fetch_build.py), and its run's title names that file's sha256. So the commit is the head_sha of a
    dispatched run whose title names the live file's sha256 and whose `publish` step succeeded, in any attempt
    (a rehearsal names the same file and uploads nothing: its `publish` step is skipped). Nothing is guessed
    from dates. The one release published before titles said anything is listed in BEFORE_THE_TITLE; a
    workstation publish, a rollback to an older release and an API failure all end as None."""
    if live_sha in BEFORE_THE_TITLE:
        return BEFORE_THE_TITLE[live_sha]
    try:
        for run in gh_json(RUNS_API).get("workflow_runs", []):
            named = _TITLE_SHA256.search(run.get("display_title") or "")
            if not named or named.group(0).lower() != live_sha:
                continue
            jobs = gh_json("repos/%s/actions/runs/%s/jobs?filter=all&per_page=100" % (REPO, run["id"]))
            if any(step.get("name") == "publish" and step.get("conclusion") == "success"
                   for job in jobs.get("jobs", []) if job.get("name") == "publish"
                   for step in job.get("steps", [])):
                return run["head_sha"]
    except Exception:
        return None
    return None


def pipeline_commits(base, head, repo_dir):
    """Commits in base..head touching PIPELINE_PATHS (newest first), or None when git cannot tell (unknown
    base, shallow clone)."""
    try:
        r = subprocess.run(["git", "-C", repo_dir, "log", "--format=%H", "%s..%s" % (base, head), "--"]
                           + list(PIPELINE_PATHS), capture_output=True, text=True, timeout=GIT_TIMEOUT)
    except (subprocess.TimeoutExpired, OSError):
        return None
    if r.returncode != 0:
        return None
    return [line for line in r.stdout.split() if line]


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _meta(path, *keys):
    db = _open(path)
    try:
        return {k: (db.execute("SELECT value FROM meta WHERE key=?", (k,)).fetchone() or (None,))[0] for k in keys}
    finally:
        db.close()


def summary_markdown(result):
    """The job summary: decision, reasons, every rule, the main counts. Short by design."""
    v, c = result["verdict"], result["changes"]
    lines = ["## Release check (shadow — publishes nothing)", "",
             "Live `%s` (%s) · new `%s` (%s), built from `%s`" % (
                 result["live"]["label"], result["live"]["sha256"][:12], result["new"]["label"],
                 result["new"]["sha256"][:12], (result["new"]["build_sha"] or "?")[:7]), "",
             "**Decision:** `%s` · **data only:** `%s`" % (v["decision"], v["data_decision"]), ""]
    if v["reasons"]:
        lines += ["- " + r for r in v["reasons"][:15]] + [""]
    lines += ["| Rule | Value / limit | OK |", "|---|---|---|"]
    lines += ["| %s | %s / %s | %s |" % (r["rule"], r["value"], r["limit"],
                                          {True: "yes", False: "**no**", None: "—"}[r["ok"]]) for r in v["rules"]]
    lines += ["", "Added: %d works, %d lines, %d volumes %s · filled %d · overwritten %d · titles changed %d" % (
        len(c["added"]["works"]), len(c["added"]["lines"]), len(c["added"]["volumes"]),
        json.dumps(c["added_by_market"], sort_keys=True), len(c["filled"]), len(c["overwritten"]),
        len(c["titles_changed"]))]
    return "\n".join(lines) + "\n"


def main(argv):
    ap = argparse.ArgumentParser(description="Shadow release check: publishes nothing.")
    ap.add_argument("new")
    ap.add_argument("live")
    ap.add_argument("--build-sha", required=True)
    ap.add_argument("--repo-dir", default=".")
    ap.add_argument("--out", required=True)
    ap.add_argument("--summary")
    ap.add_argument("--no-github", action="store_true", help="skip the GitHub API (code commits unknown)")
    a = ap.parse_args(argv)

    changes = diff_artifacts(a.new, a.live)
    live_meta = _meta(a.live, "gcd_dump")
    new_meta = _meta(a.new, "gcd_dump", "carried_sha256")
    live_sha, new_sha = sha256_file(a.live), sha256_file(a.new)
    stale = new_meta["carried_sha256"] != live_sha
    live_build_sha = code_commits = None
    if not a.no_github:
        live_build_sha = live_build_commit(gh_api, live_sha)
        if live_build_sha:
            code_commits = pipeline_commits(live_build_sha, a.build_sha, a.repo_dir)
    result = {"shadow": True,
              "live": {"label": live_meta["gcd_dump"], "sha256": live_sha},
              "new": {"label": new_meta["gcd_dump"], "sha256": new_sha,
                      "carried_sha256": new_meta["carried_sha256"], "build_sha": a.build_sha},
              "live_build_sha": live_build_sha, "code_commits": code_commits,
              "changes": changes, "verdict": verdict(changes, code_commits, stale)}
    if os.path.dirname(a.out):
        os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "w", encoding="utf8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
    if a.summary:
        with open(a.summary, "a", encoding="utf8") as f:
            f.write(summary_markdown(result))
    print("release check (shadow): %s (data only: %s)" % (result["verdict"]["decision"],
                                                         result["verdict"]["data_decision"]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
