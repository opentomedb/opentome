#!/usr/bin/env python3
"""export/publish.sh against a stand-in for gh: what a publish says and uploads, and what a rehearsal refuses.
The script is run from a scratch copy (it cd's to its own repo root and writes build/version.json there), with
a `gh` on the PATH that only records its calls. No network. Invented data only."""
import contextlib, hashlib, io, os, shutil, sqlite3, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import notice as N

LIVE = "7" * 64                 # the sha256 of the release the build carried its ids from
LABEL = "opentome-2026-12-08"
FAKE_GH = """#!/bin/sh
# records every call; `release view` answers "no such release" so the script creates it
for a in "$@"; do printf '%s\\037' "$a"; done >> "$GH_LOG"
printf '\\036' >> "$GH_LOG"
[ "$1 $2" = "release view" ] && exit 1
exit 0
"""


def artifact(path, **meta):
    """A catalogue file with two works: the first has three editions. meta: rows to add, change or (None) drop."""
    db = sqlite3.connect(path)
    db.executescript("""CREATE TABLE series(gcd_series_id INTEGER PRIMARY KEY, name TEXT, tome_work_id TEXT);
                        CREATE TABLE volumes(gcd_series_id INTEGER, volume_number TEXT);
                        CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);""")
    rows = {"gcd_dump": LABEL, "alias_provenance": "opentome", "licence": "CC0-1.0 (test)",
            "carried_from": "opentome-2026-12-07 (2026-12-07T09:00:00+00:00)", "carried_sha256": LIVE}
    rows.update(meta)
    db.executemany("INSERT INTO meta VALUES(?, ?)", [(k, v) for k, v in rows.items() if v is not None])
    for sid, wid, n in ((1, "w_a", 1200), (2, "w_a", 30), (3, "w_a", 4), (4, "w_b", 0)):
        db.execute("INSERT INTO series VALUES(?, 'Kuro Quest', ?)", (sid, wid))
        db.executemany("INSERT INTO volumes VALUES(?, ?)", [(sid, str(i + 1)) for i in range(n)])
    db.commit()
    db.close()
    return path


def sha256_of(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def change_list(art, new=None, old=LIVE):
    """The list of what a build changes, beside its file: the lines of export/change_list.py's summary that say
    which two files it compared (a test below holds the real tool to them), and an empty list."""
    prefix = os.path.join(os.path.dirname(art), "change-list")
    with open(prefix + ".md", "w", encoding="utf-8") as f:
        f.write("## What changed: `a.sqlite` against `live.sqlite`\n\n| | sha256 | bytes |\n|---|---|---|\n"
                "| new | `%s` | 1 |\n| old | `%s` | 1 |\n" % (new or sha256_of(art), old))
    with open(prefix + ".tsv", "w", encoding="utf-8") as f:
        f.write("table\tkey\tlabel\tcolumn\told\tnew\n")
    return prefix


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="opentome-publish-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        os.makedirs(os.path.join(self.tmp, "export"))
        os.makedirs(os.path.join(self.tmp, "build"))
        os.makedirs(os.path.join(self.tmp, "bin"))
        shutil.copy(os.path.join(HERE, "publish.sh"), os.path.join(self.tmp, "export", "publish.sh"))
        gh = os.path.join(self.tmp, "bin", "gh")
        with open(gh, "w") as f:
            f.write(FAKE_GH)
        os.chmod(gh, 0o755)
        self.log = os.path.join(self.tmp, "gh.log")
        self.art = artifact(os.path.join(self.tmp, "a.sqlite"))
        self.list = change_list(self.art)

    def run_script(self, art=None, **env):
        full = {"PATH": os.path.join(self.tmp, "bin") + ":/usr/bin:/bin", "GH_LOG": self.log, "GH_TOKEN": "x",
                "HOME": self.tmp}
        full.update(env)
        return subprocess.run(["bash", os.path.join(self.tmp, "export", "publish.sh"), art or self.art],
                              cwd=self.tmp, env=full, capture_output=True, text=True)

    def gh_calls(self):
        if not os.path.exists(self.log):
            return []
        with open(self.log, encoding="utf-8") as f:
            return [call.split("\x1f")[:-1] for call in f.read().split("\x1e") if call]


class WordsTests(Base):
    def test_the_dry_run_counts_series_editions_and_volumes(self):
        r = self.run_script()
        self.assertEqual(r.returncode, 0, r.stderr)
        lines = r.stdout.splitlines()
        self.assertIn("counts      2 series, 4 editions, 1,234 volumes", lines)
        # the `series` table holds one row per edition: its row count is never called "series" again
        self.assertEqual([ln for ln in lines if ln.startswith(("series ", "volumes "))], [])
        self.assertEqual(self.gh_calls(), [])

    def test_the_script_and_the_publish_notice_use_the_same_words(self):
        r = self.run_script()
        self.assertIn("counts      " + N.words(self.art), r.stdout.splitlines())

    def test_the_release_notes_say_series_editions_and_volumes(self):
        r = self.run_script(PUBLISH="1", CARRY_SHA256=LIVE)
        self.assertEqual(r.returncode, 0, r.stderr)
        created = [c for c in self.gh_calls() if c[:3] == ["release", "create", LABEL]]
        self.assertEqual(len(created), 1, self.gh_calls())
        notes = created[0][created[0].index("--notes") + 1]
        self.assertEqual(notes, "OpenTome %s: 2 series, 4 editions, 1,234 volumes.\n\nLicence: CC0-1.0 (test)" % LABEL)

    def test_a_publish_puts_the_file_on_the_alias_before_its_manifest(self):
        r = self.run_script(PUBLISH="1", CARRY_SHA256=LIVE)
        self.assertEqual(r.returncode, 0, r.stderr)
        to_alias = [c[3] for c in self.gh_calls() if c[:3] == ["release", "upload", "metadata"]]
        self.assertEqual(to_alias, [self.art, "build/version.json"])
        self.assertIn("PUBLISHED " + LABEL, r.stdout)


class RehearsalTests(Base):
    """REHEARSE=1: every check a publish makes, and nothing uploaded. The plain dry run only reports what a
    publish would refuse (the weekly build must not fail over a source outage); a rehearsal fails on it."""

    def test_a_rehearsal_of_a_publishable_build_passes_and_uploads_nothing(self):
        r = self.run_script(REHEARSE="1", CARRY_SHA256=LIVE)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("REHEARSAL", r.stdout)
        self.assertNotIn("PUBLISHED", r.stdout)
        self.assertEqual(self.gh_calls(), [])

    def test_a_rehearsal_refuses_a_build_carried_from_another_release(self):
        r = self.run_script(REHEARSE="1", CARRY_SHA256="0" * 64)
        self.assertEqual(r.returncode, 1)
        self.assertIn("refusing:", r.stderr)
        self.assertIn("not from the release it would replace", r.stderr)
        self.assertEqual(self.gh_calls(), [])

    def test_a_rehearsal_refuses_when_the_live_release_could_not_be_read(self):
        r = self.run_script(REHEARSE="1")
        self.assertEqual(r.returncode, 1)
        self.assertIn("CARRY_SHA256 is unset", r.stderr)

    def test_a_rehearsal_refuses_a_cold_start_build_without_the_flag(self):
        cold = artifact(os.path.join(self.tmp, "cold.sqlite"), carried_from="cold-start", carried_sha256=None)
        self.assertEqual(self.run_script(cold, REHEARSE="1").returncode, 1)
        self.assertEqual(self.run_script(cold, REHEARSE="1", OPENTOME_COLD_START="1").returncode, 0)

    def test_a_rehearsal_refuses_a_build_whose_source_refresh_degraded(self):
        for flag in ("dnb_degraded", "loc_degraded", "bnf_degraded"):
            with self.subTest(flag=flag):
                art = artifact(os.path.join(self.tmp, flag + ".sqlite"), **{flag: "2 result sets kept"})
                r = self.run_script(art, REHEARSE="1", CARRY_SHA256=LIVE)
                self.assertEqual(r.returncode, 1)
                self.assertIn("refusing: meta.%s is set" % flag, r.stderr)
                self.assertEqual(self.run_script(art, CARRY_SHA256=LIVE).returncode, 0)   # the dry run only says so

    def test_a_rehearsal_refuses_staged_library_lines_without_their_ids(self):
        art = artifact(os.path.join(self.tmp, "krcn.sqlite"), krcn_lines='{"roles": ["a line"]}')
        r = self.run_script(art, REHEARSE="1", CARRY_SHA256=LIVE)
        self.assertEqual(r.returncode, 1)
        self.assertIn("refusing: meta.krcn_ids is absent", r.stderr)

    def test_publish_and_rehearse_together_are_refused(self):
        r = self.run_script(PUBLISH="1", REHEARSE="1", CARRY_SHA256=LIVE)
        self.assertEqual(r.returncode, 1)
        self.assertIn("refusing:", r.stderr)
        self.assertEqual(self.gh_calls(), [])


class ChangeListTests(Base):
    """A build is published only with the list of what it changes beside it (export/change_list.py), made from
    this very file against the release it replaces: that list is what "read" means. The build job's step that
    makes the list may fail without failing the build, so the refusal is here (review, 2026-12-08: until then
    "a build without the list is not published" was only a sentence on the run's page)."""

    def drop(self):
        for ext in (".md", ".tsv"):
            os.remove(self.list + ext)

    def test_a_build_without_the_list_is_refused(self):
        self.drop()
        for mode in ("PUBLISH", "REHEARSE"):
            with self.subTest(mode=mode):
                r = self.run_script(CARRY_SHA256=LIVE, **{mode: "1"})
                self.assertEqual(r.returncode, 1)
                self.assertIn("refusing: no list of what this build changes", r.stderr)
                self.assertEqual(self.gh_calls(), [])

    def test_half_a_list_is_refused(self):
        os.remove(self.list + ".tsv")
        r = self.run_script(PUBLISH="1", CARRY_SHA256=LIVE)
        self.assertEqual(r.returncode, 1)
        self.assertIn("refusing: no list of what this build changes", r.stderr)
        self.assertEqual(self.gh_calls(), [])

    def test_a_list_made_from_another_file_is_refused(self):
        change_list(self.art, new="1" * 64)
        r = self.run_script(PUBLISH="1", CARRY_SHA256=LIVE)
        self.assertEqual(r.returncode, 1)
        self.assertIn("refusing: the list beside this build was not made from this file", r.stderr)
        self.assertEqual(self.gh_calls(), [])

    def test_a_list_made_against_another_release_is_refused(self):
        change_list(self.art, old="2" * 64)
        r = self.run_script(REHEARSE="1", CARRY_SHA256=LIVE)
        self.assertEqual(r.returncode, 1)
        self.assertIn("refusing: the list beside this build was not made from this file", r.stderr)

    def test_the_dry_run_only_says_so(self):
        ok = self.run_script(CARRY_SHA256=LIVE)
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertNotIn("CHANGE LIST", ok.stderr)
        self.assertIn("change list ", ok.stdout)
        self.drop()
        r = self.run_script(CARRY_SHA256=LIVE)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("CHANGE LIST: no list of what this build changes", r.stderr)
        self.assertIn("DRY RUN", r.stdout)

    def test_a_cold_start_replaces_nothing_and_needs_no_list(self):
        self.drop()
        cold = artifact(os.path.join(self.tmp, "cold.sqlite"), carried_from="cold-start", carried_sha256=None)
        r = self.run_script(cold, PUBLISH="1", OPENTOME_COLD_START="1")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("PUBLISHED " + LABEL, r.stdout)

    def test_the_list_the_tool_writes_is_the_list_a_publish_accepts(self):
        # the real tool's summary, not this file's stand-in: the two must agree on how a file is named
        import change_list as C
        self.drop()
        live = artifact(os.path.join(self.tmp, "live.sqlite"), gcd_dump="opentome-2026-12-07")
        art = artifact(os.path.join(self.tmp, "new.sqlite"), carried_sha256=sha256_of(live))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(C.main([art, live, "--out", self.list]), 0)
        r = self.run_script(art, REHEARSE="1", CARRY_SHA256=sha256_of(live))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("REHEARSAL", r.stdout)
        # ... and the same list is no list for any other file
        r = self.run_script(REHEARSE="1", CARRY_SHA256=LIVE)
        self.assertEqual(r.returncode, 1)


class AlreadyLiveTests(Base):
    """CARRY_SHA256 is the sha256 the live release's manifest names (version.json, the last upload of a
    publish). When that is this very file, the publish already happened: a re-run of a publish that succeeded,
    or of one that stopped after its last upload, has nothing to do and must not read as refused."""

    def own_sha(self):
        with open(self.art, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()

    def test_a_publish_of_the_file_that_is_already_live_uploads_nothing_and_succeeds(self):
        r = self.run_script(PUBLISH="1", CARRY_SHA256=self.own_sha())
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ALREADY PUBLISHED", r.stdout)
        self.assertNotIn("refusing", r.stderr)
        self.assertEqual(self.gh_calls(), [])

    def test_a_rehearsal_of_the_file_that_is_already_live_says_so(self):
        r = self.run_script(REHEARSE="1", CARRY_SHA256=self.own_sha())
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ALREADY PUBLISHED", r.stdout)
        self.assertEqual(self.gh_calls(), [])

    def test_the_weekly_dry_run_is_not_affected(self):
        r = self.run_script(CARRY_SHA256=self.own_sha())
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("DRY RUN", r.stdout)
        self.assertNotIn("ALREADY PUBLISHED", r.stdout)

    def test_a_publish_that_stopped_before_its_manifest_can_be_run_again(self):
        # the manifest still names the release the build carried from, whatever else was already uploaded
        r = self.run_script(PUBLISH="1", CARRY_SHA256=LIVE)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("PUBLISHED " + LABEL, r.stdout)
        self.assertEqual([c[3] for c in self.gh_calls() if c[:3] == ["release", "upload", "metadata"]],
                         [self.art, "build/version.json"])


if __name__ == "__main__":
    unittest.main()
