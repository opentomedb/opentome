"""Tests for export/release_check.py (the shadow release check). Run: python3 export/test_release_check.py

Invented series names only. No network."""
import json
import os
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import release_check as R  # noqa: E402


def make_db(path, series, volumes, redirects=(), meta=()):
    """series: (gcd_series_id, tome_id, tome_work_id, name, language[, anilist_id]);
    volumes: (tome_id, gcd_series_id, volume_number, release_date, isbn13, title[, release_date_raw]) -- a
    six-field row gets release_date_raw = release_date;
    redirects: (old_tome_id, new_tome_id, entity, reason); meta: (key, value)."""
    db = sqlite3.connect(path)
    db.executescript("""
        CREATE TABLE series (gcd_series_id INTEGER, tome_id TEXT, tome_work_id TEXT, name TEXT, language TEXT,
                             anilist_id INTEGER);
        CREATE TABLE volumes (tome_id TEXT, gcd_series_id INTEGER, volume_number TEXT, release_date TEXT,
                              isbn13 TEXT, title TEXT, release_date_raw TEXT);
        CREATE TABLE id_redirect (old_tome_id TEXT, new_tome_id TEXT, entity TEXT, reason TEXT);
        CREATE TABLE meta (key TEXT, value TEXT);
    """)
    db.executemany("INSERT INTO series VALUES (?,?,?,?,?,?)", [tuple(r) + (None,) * (6 - len(r)) for r in series])
    db.executemany("INSERT INTO volumes VALUES (?,?,?,?,?,?,?)",
                   [tuple(r) + ((r[3],) if len(r) == 6 else ()) for r in volumes])
    db.executemany("INSERT INTO id_redirect VALUES (?,?,?,?)", redirects)
    db.executemany("INSERT INTO meta VALUES (?,?)", meta)
    db.commit()
    db.close()


LINE_A = (1, "rl_a", "w_a", "Lantern Harbor", "en")
LINE_B = (2, "rl_b", "w_b", "Copper Wren", "en")
ISBN_X = "9780000000002"
ISBN_Y = "9780000000019"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.live = os.path.join(self.tmp.name, "live.sqlite")
        self.new = os.path.join(self.tmp.name, "new.sqlite")

    def tearDown(self):
        self.tmp.cleanup()

    def diff(self, live_args, new_args):
        for path in (self.live, self.new):
            if os.path.exists(path):
                os.remove(path)
        make_db(self.live, *live_args)
        make_db(self.new, *new_args)
        return R.diff_artifacts(self.new, self.live)


def vol(vid, line=1, date="2026-05-12", isbn=ISBN_X, title="Volume 1", num="1"):
    return (vid, line, num, date, isbn, title)


class DiffTests(Base):
    def test_added_volume_and_market(self):
        d = self.diff(([LINE_A], [vol("v_1")]), ([LINE_A], [vol("v_1"), vol("v_new", isbn=ISBN_Y, num="2")]))
        self.assertEqual(d["added"]["volumes"], [{"id": "v_new", "line": "rl_a", "market": "en"}])
        self.assertEqual(d["added_by_market"], {"en": 1})

    def test_fill_is_not_overwrite(self):
        d = self.diff(([LINE_A], [vol("v_1", date=None, isbn="")]), ([LINE_A], [vol("v_1")]))
        self.assertEqual(len(d["filled"]), 2)
        self.assertEqual(d["overwritten"], [])

    def test_date_refinement_is_fill(self):
        d = self.diff(([LINE_A], [vol("v_1", date="2026")]), ([LINE_A], [vol("v_1", date="2026-05-12")]))
        self.assertEqual([f["field"] for f in d["filled"]], ["release_date"])
        self.assertEqual(d["overwritten"], [])

    def test_year_and_date_overwrite(self):
        live = ([LINE_A], [vol("v_1"), vol("v_2", num="2"), vol("v_3", num="3")])
        new = ([LINE_A], [vol("v_1", date="2027-05-12"), vol("v_2", num="2", date="2026-06-01"),
                          vol("v_3", num="3", date=None)])
        d = self.diff(live, new)
        kinds = {o["volume"]: o["kind"] for o in d["overwritten"]}
        self.assertEqual(kinds, {"v_1": "year", "v_2": "date", "v_3": "date_removed"})

    def test_isbn_replaced_and_removed(self):
        live = ([LINE_A], [vol("v_1"), vol("v_2", num="2", isbn=ISBN_Y)])
        new = ([LINE_A], [vol("v_1", isbn=ISBN_Y), vol("v_2", num="2", isbn=None)])
        d = self.diff(live, new)
        kinds = {o["volume"]: o["kind"] for o in d["overwritten"]}
        self.assertEqual(kinds, {"v_1": "isbn", "v_2": "isbn_removed"})

    def test_volume_moved_line(self):
        d = self.diff(([LINE_A, LINE_B], [vol("v_1", line=1)]), ([LINE_A, LINE_B], [vol("v_1", line=2)]))
        self.assertEqual([(o["volume"], o["kind"], o["old"], o["new"]) for o in d["overwritten"]],
                         [("v_1", "line", "rl_a", "rl_b")])

    def test_null_and_empty_equal(self):
        d = self.diff(([LINE_A], [vol("v_1", date=None, isbn=None, title=None)]),
                      ([LINE_A], [vol("v_1", date="", isbn=" ", title="")]))
        for key in ("filled", "overwritten", "titles_changed"):
            self.assertEqual(d[key], [], key)

    def test_renamed_line(self):
        renamed = (1, "rl_a", "w_a", "Lantern Harbour", "en")
        d = self.diff(([LINE_A], []), ([renamed], []))
        self.assertEqual(d["renamed"], [{"line": "rl_a", "old": "Lantern Harbor", "new": "Lantern Harbour"}])

    def test_rekey_keeps_isbn(self):
        d = self.diff(([LINE_A], [vol("v_old")]),
                      ([LINE_A], [vol("v_new")], [("v_old", "v_new", "volume", "duplicate_merge")]))
        self.assertEqual(d["rekeyed"], [{"old": "v_old", "new": "v_new", "isbn": ISBN_X, "old_line": "rl_a",
                                         "new_line": "rl_a"}])
        self.assertEqual(d["retired"], [])
        self.assertEqual(d["added"]["volumes"], [])

    def test_redirect_to_other_isbn_is_retired(self):
        d = self.diff(([LINE_A], [vol("v_old")]),
                      ([LINE_A], [vol("v_new", isbn=ISBN_Y)], [("v_old", "v_new", "volume", "duplicate_merge")]))
        self.assertEqual(d["rekeyed"], [])
        self.assertEqual(d["retired"], [{"id": "v_old", "entity": "volume"}])

    def test_line_merge(self):
        d = self.diff(([LINE_A, LINE_B], []),
                      ([LINE_A], [], [("rl_b", "rl_a", "line", "duplicate_merge")]))
        self.assertIn({"old": "rl_b", "new": "rl_a", "entity": "line"}, d["merged"])
        self.assertNotIn({"id": "rl_b", "entity": "line"}, d["retired"])

    def test_excluded_work_is_retired(self):
        d = self.diff(([LINE_A, LINE_B], [vol("v_1", line=1), vol("v_2", line=2, isbn=ISBN_Y)]),
                      ([LINE_A], [vol("v_1", line=1)]))
        self.assertEqual(sorted((r["entity"], r["id"]) for r in d["retired"]),
                         [("line", "rl_b"), ("volume", "v_2"), ("work", "w_b")])

    def test_new_library_work(self):
        ids = json.dumps({"works": ["w_c"], "lines": {}, "created": []})
        d = self.diff(([LINE_A], []), ([LINE_A], [], (), [("krcn_ids", ids)]))
        self.assertEqual(d["new_library_works"], ["w_c"])

    def test_degraded_flag(self):
        d = self.diff(([LINE_A], []), ([LINE_A], [], (), [("dnb_degraded", "x"), ("loc_degraded", "")]))
        self.assertEqual(d["degraded"], {"dnb_degraded": "x"})

    def test_title_change_listed(self):
        d = self.diff(([LINE_A], [vol("v_1")]), ([LINE_A], [vol("v_1", title="Volume One")]))
        self.assertEqual(d["titles_changed"], [{"volume": "v_1", "old": "Volume 1", "new": "Volume One"}])
        self.assertEqual(d["overwritten"], [])


def empty_changes():
    return {"added": {"works": [], "lines": [], "volumes": []}, "added_by_market": {}, "filled": [],
            "overwritten": [], "titles_changed": [], "renamed": [], "rekeyed": [], "merged": [], "retired": [],
            "restructured": [], "anilist": [], "new_library_works": [], "degraded": {}}


def added(n, market="en"):
    return [{"id": "v_%d" % i, "line": "rl_a", "market": market} for i in range(n)]


def overwrite(kind, line="rl_a", i=0):
    return {"volume": "v_%d" % i, "line": line, "field": "release_date", "old": "a", "new": "b", "kind": kind}


class ReviewFixTests(Base):
    def test_volume_number_change_restructured(self):
        d = self.diff(([LINE_A], [vol("v_1", num="1")]), ([LINE_A], [vol("v_1", num="2")]))
        self.assertEqual(d["restructured"], [{"id": "v_1", "entity": "volume", "field": "volume_number",
                                              "old": "1", "new": "2"}])
        self.assertEqual(R.verdict(d, [], False)["decision"], "would_hold")

    def test_line_language_change_restructured(self):
        d = self.diff(([LINE_A], []), ([(1, "rl_a", "w_a", "Lantern Harbor", "fr")], []))
        self.assertEqual([(r["field"], r["old"], r["new"]) for r in d["restructured"]], [("language", "en", "fr")])
        self.assertEqual(R.verdict(d, [], False)["decision"], "would_hold")

    def test_line_moved_to_other_work_restructured(self):
        d = self.diff(([LINE_A, LINE_B], []), ([(1, "rl_a", "w_b", "Lantern Harbor", "en"), LINE_B], []))
        self.assertEqual([(r["id"], r["field"], r["old"], r["new"]) for r in d["restructured"]],
                         [("rl_a", "tome_work_id", "w_a", "w_b")])
        self.assertEqual(d["retired"], [{"id": "w_a", "entity": "work"}])

    def test_anilist_fill_is_growth_replace_and_remove_hold(self):
        a5 = (1, "rl_a", "w_a", "Lantern Harbor", "en", 5)
        d = self.diff(([LINE_A], []), ([a5], []))
        self.assertEqual(d["anilist"], [{"line": "rl_a", "old": None, "new": "5", "kind": "fill"}])
        self.assertEqual(R.verdict(d, [], False)["decision"], "would_publish")
        for new_line, kind in (((1, "rl_a", "w_a", "Lantern Harbor", "en", 6), "replace"), (LINE_A, "remove")):
            d = self.diff(([a5], []), ([new_line], []))
            self.assertEqual([a["kind"] for a in d["anilist"]], [kind])
            v = R.verdict(d, [], False)
            self.assertEqual(v["decision"], "would_hold", kind)
            self.assertTrue(any(r.startswith("anilist_overwrites") for r in v["reasons"]))

    def test_rekey_onto_other_line_is_line_move(self):
        d = self.diff(([LINE_A, LINE_B], [vol("v_old", line=1)]),
                      ([LINE_A, LINE_B], [vol("v_new", line=2)], [("v_old", "v_new", "volume", "duplicate_merge")]))
        self.assertEqual(d["rekeyed"], [{"old": "v_old", "new": "v_new", "isbn": ISBN_X, "old_line": "rl_a",
                                         "new_line": "rl_b"}])
        v = R.verdict(d, [], False)
        self.assertEqual(next(r for r in v["rules"] if r["rule"] == "line_moves")["value"], 1)
        self.assertEqual(v["decision"], "would_hold")

    def test_rekey_following_its_line_is_plain(self):
        line_c = (3, "rl_c", "w_a", "Lantern Harbor", "en")
        d = self.diff(([LINE_A], [vol("v_old", line=1)]),
                      ([line_c], [vol("v_new", line=3)], [("rl_a", "rl_c", "line", "duplicate_merge"),
                                                          ("v_old", "v_new", "volume", "duplicate_merge")]))
        self.assertEqual(len(d["rekeyed"]), 1)
        v = R.verdict(d, [], False)
        self.assertEqual(next(r for r in v["rules"] if r["rule"] == "line_moves")["value"], 0)

    def test_merge_into_live_volume_is_merged(self):
        d = self.diff(([LINE_A], [vol("v_dup"), vol("v_keep", num="2")]),
                      ([LINE_A], [vol("v_keep", num="2")], [("v_dup", "v_keep", "volume", "duplicate_merge")]))
        self.assertEqual(d["rekeyed"], [])
        self.assertEqual(d["merged"], [{"old": "v_dup", "new": "v_keep", "entity": "volume"}])
        self.assertEqual(R.verdict(d, [], False)["decision"], "would_hold")

    def test_month_date_change_seen_through_raw(self):
        d = self.diff(([LINE_A], [("v_1", 1, "1", None, ISBN_X, "Volume 1", "2026-05")]),
                      ([LINE_A], [("v_1", 1, "1", None, ISBN_X, "Volume 1", "2026-07")]))
        self.assertEqual([(o["kind"], o["old"], o["new"]) for o in d["overwritten"]], [("date", "2026-05", "2026-07")])

    def test_market_none_does_not_break_summary(self):
        no_lang = (1, "rl_a", "w_a", "Lantern Harbor", None)
        d = self.diff(([no_lang], []), ([no_lang], [vol("v_1")]))
        result = {"live": {"label": "a", "sha256": "0" * 64}, "new": {"label": "b", "sha256": "1" * 64,
                  "build_sha": "abc"}, "changes": d, "verdict": R.verdict(d, [], False)}
        self.assertIn("unknown", R.summary_markdown(result))
        json.dumps(d, sort_keys=True)

    def test_pipeline_commits_timeout_none(self):
        import subprocess
        real = R.subprocess.run

        def slow(*a, **k):
            raise subprocess.TimeoutExpired(cmd="git", timeout=1)
        R.subprocess.run = slow
        try:
            self.assertIsNone(R.pipeline_commits("a", "b", "."))
        finally:
            R.subprocess.run = real


class VerdictTests(unittest.TestCase):
    def rule(self, v, name):
        return next(r for r in v["rules"] if r["rule"] == name)

    def test_growth_only_would_publish(self):
        c = empty_changes()
        c["added"]["volumes"] = added(10)
        c["added_by_market"] = {"en": 10}
        c["filled"] = [{"volume": "v_x", "line": "rl_a", "field": "isbn13", "new": ISBN_X}] * 5
        v = R.verdict(c, [], False)
        self.assertEqual(v["decision"], "would_publish")
        self.assertEqual(v["data_decision"], "would_publish")
        self.assertEqual(v["reasons"], [])

    def test_nothing_changed(self):
        v = R.verdict(empty_changes(), ["abc"], False)
        self.assertEqual(v["decision"], "nothing_changed")
        self.assertEqual(v["data_decision"], "nothing_changed")

    def test_each_zero_rule_holds(self):
        cases = {
            "retired": lambda c: c["retired"].append({"id": "v_1", "entity": "volume"}),
            "merged": lambda c: c["merged"].append({"old": "rl_b", "new": "rl_a", "entity": "line"}),
            "renamed": lambda c: c["renamed"].append({"line": "rl_a", "old": "A", "new": "B"}),
            "new_library_works": lambda c: c["new_library_works"].append("w_c"),
            "line_moves": lambda c: c["overwritten"].append(overwrite("line")),
            "degraded": lambda c: c["degraded"].update({"dnb_degraded": "x"}),
        }
        for name, change in cases.items():
            c = empty_changes()
            c["added"]["volumes"] = added(1)
            change(c)
            v = R.verdict(c, [], False)
            self.assertEqual(v["decision"], "would_hold", name)
            self.assertTrue(any(r.startswith(name) for r in v["reasons"]), (name, v["reasons"]))
            self.assertIs(self.rule(v, name)["ok"], False, name)

    def test_caps_inclusive(self):
        for name, key, limit, make in (
                ("rekeyed", "rekeyed", 50, lambda i: {"old": "v_o%d" % i, "new": "v_n%d" % i, "isbn": ISBN_X,
                                                      "old_line": "rl_a", "new_line": "rl_a"}),
                ("isbn_overwrites", "overwritten", 5, lambda i: overwrite("isbn", line="rl_%d" % i, i=i))):
            for n, want in ((limit, "would_publish"), (limit + 1, "would_hold")):
                c = empty_changes()
                c[key] = [make(i) for i in range(n)]
                v = R.verdict(c, [], False)
                self.assertEqual(v["decision"], want, (name, n))
                self.assertEqual(self.rule(v, name)["limit"], limit)

    def test_four_overwrites_on_one_line_hold(self):
        c = empty_changes()
        c["overwritten"] = [overwrite("date", i=i) for i in range(4)]
        v = R.verdict(c, [], False)
        self.assertEqual(v["decision"], "would_hold")
        self.assertIs(self.rule(v, "overwrites_one_line")["ok"], False)
        c["overwritten"] = c["overwritten"][:3]
        self.assertEqual(R.verdict(c, [], False)["decision"], "would_publish")

    def test_year_and_date_removed_share_a_cap(self):
        c = empty_changes()
        c["overwritten"] = [overwrite("year", line="rl_%d" % i, i=i) for i in range(10)]
        self.assertEqual(R.verdict(c, [], False)["decision"], "would_publish")
        c["overwritten"].append(overwrite("date_removed", line="rl_x", i=99))
        self.assertIs(self.rule(R.verdict(c, [], False), "year_overwrites")["ok"], False)

    def test_market_surge_holds(self):
        c = empty_changes()
        c["added"]["volumes"] = added(301, "de")
        c["added_by_market"] = {"de": 301, "en": 2}
        v = R.verdict(c, [], False)
        self.assertIs(self.rule(v, "market_surge")["ok"], False)
        self.assertEqual(self.rule(v, "market_surge")["value"], 301)

    def test_unknown_code_commits_hold(self):
        c = empty_changes()
        c["added"]["volumes"] = added(1)
        v = R.verdict(c, None, False)
        self.assertEqual(v["decision"], "would_hold")
        self.assertIn("code_changed unknown", v["reasons"])
        self.assertEqual(v["data_decision"], "would_publish")

    def test_code_change_holds_but_data_decision_publishes(self):
        c = empty_changes()
        c["added"]["volumes"] = added(1)
        v = R.verdict(c, ["abc"], False)
        self.assertEqual(v["decision"], "would_hold")
        self.assertEqual(v["data_decision"], "would_publish")

    def test_stale_holds(self):
        c = empty_changes()
        c["added"]["volumes"] = added(1)
        v = R.verdict(c, [], True)
        self.assertEqual(v["decision"], "would_hold")
        self.assertIs(self.rule(v, "stale_comparison")["ok"], False)

    def test_frozen_source_never_holds(self):
        v = R.verdict(empty_changes(), [], False)
        self.assertIsNone(self.rule(v, "frozen_source")["ok"])


def fake_gh(runs, asked=None):
    """runs: [(id, head_sha, title, what its publish job did)], newest first. The last is "published" (the
    upload step succeeded), "rehearsed" (the upload step was skipped) or "refused" (the job stopped before it).
    asked: a list that collects every path asked for."""
    steps = {"published": [("the build that was read", "success"), ("publish", "success"),
                           ("rehearsal (every check, nothing uploaded)", "skipped")],
             "rehearsed": [("the build that was read", "success"), ("publish", "skipped"),
                           ("rehearsal (every check, nothing uploaded)", "success")],
             "refused": [("the build that was read", "failure"), ("publish", "skipped"),
                         ("rehearsal (every check, nothing uploaded)", "skipped")]}

    def gh_json(path):
        if asked is not None:
            asked.append(path)
        if path == R.RUNS_API:
            return {"workflow_runs": [{"id": i, "head_sha": sha, "display_title": title,
                                       "conclusion": "failure" if did == "refused" else "success"}
                                      for i, sha, title, did in runs]}
        rid = int(path.split("/runs/")[1].split("/")[0])
        did = {i: d for i, _, _, d in runs}[rid]
        return {"jobs": [{"name": "build", "conclusion": "skipped", "steps": []},
                         {"name": "publish", "steps": [{"name": n, "conclusion": c} for n, c in steps[did]]}]}
    return gh_json


class LiveCommitTests(unittest.TestCase):
    """Which commit built the live release. A wrong answer is worse than none: None is "unknown", which holds."""
    LIVE = "5a" * 32
    OTHER = "6b" * 32

    def title(self, sha, run=77, verb="publish"):
        return "%s run %d sha256 %s" % (verb, run, sha)

    def test_the_run_that_published_the_live_file_names_its_commit(self):
        gh = fake_gh([(2, "def", "catalogue", "rehearsed"), (1, "abc", self.title(self.LIVE), "published")])
        self.assertEqual(R.live_build_commit(gh, self.LIVE), "abc")

    def test_only_a_run_whose_title_names_the_live_file_counts(self):
        # the newest publish shipped another file (a workstation publish or a rollback came after it)
        gh = fake_gh([(1, "abc", self.title(self.OTHER), "published")])
        self.assertIsNone(R.live_build_commit(gh, self.LIVE))

    def test_an_earlier_publish_counts_when_its_file_is_live_again(self):
        # a rollback to an earlier release: that release's own run built it
        gh = fake_gh([(2, "def", self.title(self.OTHER, 78), "published"),
                      (1, "abc", self.title(self.LIVE), "published")])
        self.assertEqual(R.live_build_commit(gh, self.LIVE), "abc")

    def test_a_rehearsal_of_the_same_file_is_not_a_publish(self):
        gh = fake_gh([(3, "zzz", self.title(self.LIVE, verb="rehearse publishing"), "rehearsed"),
                      (2, "yyy", self.title(self.LIVE), "refused"),
                      (1, "abc", self.title(self.LIVE), "published")])
        self.assertEqual(R.live_build_commit(gh, self.LIVE), "abc")
        self.assertIsNone(R.live_build_commit(fake_gh([(3, "zzz", self.title(self.LIVE), "rehearsed")]), self.LIVE))

    def test_a_publish_counts_whatever_became_of_its_run_afterwards(self):
        # the upload succeeded and a later step or a re-run failed: the file is live all the same, so the list
        # of runs is not narrowed to successful ones
        self.assertNotIn("status=", R.RUNS_API)
        self.assertIn("event=workflow_dispatch", R.RUNS_API)

    def test_a_run_with_no_hash_in_its_title_never_counts(self):
        # runs from before 2026-12-08 said nothing about their file; guessing by the day they ran could name a
        # commit that did not build the live file
        asked = []
        gh = fake_gh([(2, "def", "catalogue", "published"), (1, "abc", "catalogue", "published")], asked)
        self.assertIsNone(R.live_build_commit(gh, self.LIVE))
        self.assertEqual(asked, [R.RUNS_API])

    def test_the_last_release_published_the_old_way_is_known_by_its_hash(self):
        def boom(path):
            raise AssertionError("no request is needed for it")
        (sha, commit), = R.BEFORE_THE_TITLE.items()
        self.assertEqual((len(sha), len(commit)), (64, 40))
        self.assertEqual(R.live_build_commit(boom, sha), commit)

    def test_a_hash_typed_in_upper_case_is_the_same_file(self):
        gh = fake_gh([(1, "abc", self.title(self.LIVE.upper()), "published")])
        self.assertEqual(R.live_build_commit(gh, self.LIVE), "abc")

    def test_an_api_failure_is_unknown(self):
        def boom(path):
            raise RuntimeError("rate limited")
        self.assertIsNone(R.live_build_commit(boom, self.LIVE))

    def test_no_runs_at_all_is_unknown(self):
        self.assertIsNone(R.live_build_commit(fake_gh([]), self.LIVE))


class PipelineCommitTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = self.tmp.name
        self.git("init", "-q")
        self.shas = [self.commit(p) for p in ("site/x", "tier0/y", "README.md")]

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        import subprocess
        return subprocess.run(["git", "-C", self.repo, "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                               "-c", "commit.gpgsign=false"] + list(args),
                              check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, rel):
        path = os.path.join(self.repo, rel)
        os.makedirs(os.path.dirname(path) or self.repo, exist_ok=True)
        with open(path, "w") as f:
            f.write(rel)
        self.git("add", rel)
        self.git("commit", "-q", "-m", rel)
        return self.git("rev-parse", "HEAD")

    def test_pipeline_commits(self):
        self.assertEqual(R.pipeline_commits(self.shas[0], self.shas[-1], self.repo), [self.shas[1]])

    def test_pipeline_commits_unknown_base_none(self):
        self.assertIsNone(R.pipeline_commits("0000000", self.shas[-1], self.repo))


class MainTests(Base):
    def run_main(self, carried):
        live_meta = [("gcd_dump", "opentome-2026-12-04")]
        make_db(self.live, [LINE_A], [vol("v_1")], (), live_meta)
        live_sha = R.sha256_file(self.live)
        new_meta = [("gcd_dump", "opentome-2026-12-06"), ("carried_sha256", live_sha if carried else "f" * 64)]
        make_db(self.new, [LINE_A], [vol("v_1"), vol("v_2", isbn=ISBN_Y, num="2")], (), new_meta)
        out = os.path.join(self.tmp.name, "out.json")
        summary = os.path.join(self.tmp.name, "summary.md")
        rc = R.main([self.new, self.live, "--build-sha", "abc", "--out", out, "--summary", summary, "--no-github"])
        with open(out) as f:
            result = json.load(f)
        with open(summary) as f:
            text = f.read()
        return rc, result, text, live_sha

    def test_main_writes_json_and_summary(self):
        rc, result, text, live_sha = self.run_main(carried=True)
        self.assertEqual(rc, 0)
        self.assertIs(result["shadow"], True)
        self.assertEqual(result["live"], {"label": "opentome-2026-12-04", "sha256": live_sha})
        self.assertEqual(result["new"]["build_sha"], "abc")
        self.assertIsNone(result["code_commits"])
        self.assertEqual(result["verdict"]["decision"], "would_hold")
        self.assertEqual(result["verdict"]["data_decision"], "would_publish")
        self.assertEqual(len(result["changes"]["added"]["volumes"]), 1)
        self.assertIn("publishes nothing", text)
        self.assertIn("would_hold", text)
        self.assertLess(len(text.splitlines()), 60)

    def test_main_stale(self):
        rc, result, text, _ = self.run_main(carried=False)
        self.assertEqual(rc, 0)
        self.assertTrue(any(r.startswith("stale_comparison") for r in result["verdict"]["reasons"]))


if __name__ == "__main__":
    unittest.main()
