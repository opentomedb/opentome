#!/usr/bin/env python3
"""export/fetch_build.py: a publish ships the file of the build-only run that was read. No network: the GitHub
calls are passed in. Invented data only."""
import contextlib, hashlib, io, json, os, sys, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fetch_build as F

COMMIT = "a" * 40
OTHER = "b" * 40
BYTES = b"Kuro Quest, the built file"
SHA = hashlib.sha256(BYTES).hexdigest()


def run_json(**over):
    run = {"id": 9001, "path": ".github/workflows/catalogue.yml", "status": "completed", "conclusion": "success",
           "head_sha": COMMIT, "run_number": 165, "run_attempt": 1, "event": "workflow_dispatch"}
    run.update(over)
    return run


def downloader(files=None, calls=None):
    """A stand-in for `gh run download`: writes the artifact's files into the directory it is given."""
    files = {"manga-metadata.sqlite": BYTES, "version.json": json.dumps({"sha256": SHA}).encode(),
             "anilist-resolve-report.tsv": b"line\tid\n"} if files is None else files

    def download(run_id, name, dest):
        if calls is not None:
            calls.append((run_id, name))
        for rel, data in files.items():
            with open(os.path.join(dest, rel), "wb") as f:
                f.write(data)
    return download


class RefusalTests(unittest.TestCase):
    def test_a_successful_run_of_this_workflow_on_this_commit_is_accepted(self):
        self.assertEqual(F.refusals(run_json(), COMMIT), [])

    def test_a_scheduled_run_is_accepted_too(self):
        self.assertEqual(F.refusals(run_json(event="schedule"), COMMIT), [])

    def test_a_run_of_another_workflow_is_refused(self):
        r = F.refusals(run_json(path=".github/workflows/pages.yml"), COMMIT)
        self.assertEqual(len(r), 1)
        self.assertIn("not a run of the catalogue workflow", r[0])

    def test_a_run_still_going_is_refused(self):
        r = F.refusals(run_json(status="in_progress", conclusion=None), COMMIT)
        self.assertEqual(len(r), 1)
        self.assertIn("has not finished", r[0])

    def test_a_run_that_failed_a_gate_is_refused(self):
        r = F.refusals(run_json(conclusion="failure"), COMMIT)
        self.assertEqual(len(r), 1)
        self.assertIn("failure", r[0])

    def test_a_cancelled_run_is_refused(self):
        self.assertEqual(len(F.refusals(run_json(conclusion="cancelled"), COMMIT)), 1)

    def test_a_run_built_from_another_commit_is_refused_and_both_commits_are_named(self):
        r = F.refusals(run_json(head_sha=OTHER), COMMIT)
        self.assertEqual(len(r), 1)
        self.assertIn(OTHER[:10], r[0])
        self.assertIn(COMMIT[:10], r[0])
        # a dispatch runs on a branch's head and nowhere else: the way out is a new build, and the text says so
        self.assertIn("build-only run", r[0])

    def test_the_artifact_name_carries_run_number_and_attempt(self):
        self.assertEqual(F.artifact_name(run_json(run_number=171, run_attempt=2)), "catalogue-171-2")


class FetchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out = os.path.join(self.tmp.name, "build")

    def gh(self, run=None, asked=None):
        def gh_json(path):
            if asked is not None:
                asked.append(path)
            return run_json() if run is None else run
        return gh_json

    def test_the_read_file_lands_in_the_output_directory_with_its_reports(self):
        asked, calls = [], []
        got = F.fetch("9001", COMMIT, self.out, SHA, gh_json=self.gh(asked=asked), download=downloader(calls=calls))
        self.assertEqual(got, (SHA, "catalogue-165-1"))
        self.assertEqual(asked, ["repos/opentomedb/opentome/actions/runs/9001"])
        self.assertEqual(calls, [("9001", "catalogue-165-1")])
        with open(os.path.join(self.out, "manga-metadata.sqlite"), "rb") as f:
            self.assertEqual(f.read(), BYTES)
        self.assertTrue(os.path.isfile(os.path.join(self.out, "anilist-resolve-report.tsv")))

    def test_without_a_hash_the_file_is_fetched_and_its_hash_reported(self):
        self.assertEqual(F.fetch("9001", COMMIT, self.out, gh_json=self.gh(), download=downloader())[0], SHA)

    def test_an_upper_case_hash_is_the_same_hash(self):
        self.assertEqual(F.fetch("9001", COMMIT, self.out, SHA.upper(), gh_json=self.gh(),
                                 download=downloader())[0], SHA)

    def test_another_file_than_the_one_read_is_refused_and_nothing_is_left_to_publish(self):
        with self.assertRaises(F.Refused) as c:
            F.fetch("9001", COMMIT, self.out, "0" * 64, gh_json=self.gh(), download=downloader())
        self.assertIn(SHA, str(c.exception))
        self.assertIn("0" * 64, str(c.exception))
        self.assertFalse(os.path.exists(os.path.join(self.out, "manga-metadata.sqlite")))

    def test_a_refused_run_is_never_downloaded(self):
        calls = []
        with self.assertRaises(F.Refused):
            F.fetch("9001", COMMIT, self.out, SHA, gh_json=self.gh(run_json(conclusion="failure")),
                    download=downloader(calls=calls))
        self.assertEqual(calls, [])
        self.assertFalse(os.path.exists(os.path.join(self.out, "manga-metadata.sqlite")))

    def test_a_run_that_built_nothing_is_refused(self):
        def no_artifact(run_id, name, dest):
            raise F.Refused("no artifact named %s" % name)
        with self.assertRaises(F.Refused) as c:
            F.fetch("9001", COMMIT, self.out, SHA, gh_json=self.gh(), download=no_artifact)
        self.assertIn("catalogue-165-1", str(c.exception))

    def test_an_artifact_without_the_catalogue_file_is_refused(self):
        with self.assertRaises(F.Refused) as c:
            F.fetch("9001", COMMIT, self.out, gh_json=self.gh(), download=downloader({"version.json": b"{}"}))
        self.assertIn("manga-metadata.sqlite", str(c.exception))

    def test_a_file_that_is_not_the_one_its_own_manifest_names_is_refused(self):
        files = {"manga-metadata.sqlite": BYTES, "version.json": json.dumps({"sha256": "1" * 64}).encode()}
        with self.assertRaises(F.Refused) as c:
            F.fetch("9001", COMMIT, self.out, gh_json=self.gh(), download=downloader(files))
        self.assertIn("version.json", str(c.exception))
        self.assertFalse(os.path.exists(os.path.join(self.out, "manga-metadata.sqlite")))

    def test_a_directory_that_already_holds_anything_is_refused(self):
        # publish.sh uploads what it finds beside the catalogue file: a report left by an earlier build would
        # go out with this one, and a local build must never be overwritten
        for left_over in ("manga-metadata.sqlite", "anilist-resolve-report.tsv"):
            with self.subTest(left_over=left_over):
                out = os.path.join(self.tmp.name, "holds-" + left_over)
                os.makedirs(out)
                mine = os.path.join(out, left_over)
                with open(mine, "wb") as f:
                    f.write(b"from an earlier build")
                calls = []
                with self.assertRaises(F.Refused) as c:
                    F.fetch("9001", COMMIT, out, SHA, gh_json=self.gh(), download=downloader(calls=calls))
                self.assertIn("not empty", str(c.exception))
                self.assertEqual(calls, [])
                self.assertEqual(os.listdir(out), [left_over])
                with open(mine, "rb") as f:
                    self.assertEqual(f.read(), b"from an earlier build")

    def test_an_empty_directory_will_do(self):
        os.makedirs(self.out)
        self.assertEqual(F.fetch("9001", COMMIT, self.out, SHA, gh_json=self.gh(), download=downloader())[0], SHA)

    def test_a_failure_while_placing_the_files_leaves_no_catalogue_file(self):
        real_move = F.shutil.move

        def move(src, dst):
            if os.path.basename(src) == "version.json":
                raise OSError("disk full")
            return real_move(src, dst)
        with mock.patch.object(F.shutil, "move", move):
            with self.assertRaises(F.Refused) as c:
                F.fetch("9001", COMMIT, self.out, SHA, gh_json=self.gh(), download=downloader())
        self.assertIn("disk full", str(c.exception))
        self.assertFalse(os.path.exists(os.path.join(self.out, "manga-metadata.sqlite")))

    def test_a_catalogue_file_damaged_on_its_way_in_is_removed_and_refused(self):
        real_move = F.shutil.move

        def move(src, dst):
            real_move(src, dst)
            if os.path.basename(dst) == "manga-metadata.sqlite":
                with open(dst, "ab") as f:
                    f.write(b"!")
        with mock.patch.object(F.shutil, "move", move):
            with self.assertRaises(F.Refused):
                F.fetch("9001", COMMIT, self.out, SHA, gh_json=self.gh(), download=downloader())
        self.assertFalse(os.path.exists(os.path.join(self.out, "manga-metadata.sqlite")))

    def test_values_that_are_not_a_run_id_a_hash_or_a_commit_are_refused_before_any_request(self):
        for run_id, commit, sha in (("9001; rm -rf x", COMMIT, SHA), ("", COMMIT, SHA), ("9001", "main", SHA),
                                    ("9001", COMMIT, "5faa8a8d"), ("9001", COMMIT[:39], None)):
            asked = []
            with self.assertRaises(F.Refused, msg=(run_id, commit, sha)):
                F.fetch(run_id, commit, self.out, sha, gh_json=self.gh(asked=asked), download=downloader())
            self.assertEqual(asked, [])

    def test_a_run_the_api_cannot_show_is_refused(self):
        def boom(path):
            raise F.Refused("gh api: HTTP 404")
        with self.assertRaises(F.Refused):
            F.fetch("9001", COMMIT, self.out, SHA, gh_json=boom, download=downloader())


class GhTests(unittest.TestCase):
    """The real calls, against a stand-in `gh` on the PATH."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def gh(self, script):
        path = os.path.join(self.tmp.name, "gh")
        with open(path, "w") as f:
            f.write("#!/bin/sh\n" + script + "\n")
        os.chmod(path, 0o755)
        return mock.patch.dict(os.environ, {"PATH": self.tmp.name + os.pathsep + os.environ["PATH"]})

    def test_an_answer_is_read_as_json(self):
        with self.gh("echo '{\"id\": 9001}'"):
            self.assertEqual(F.gh_json("repos/x/y/actions/runs/9001"), {"id": 9001})

    def test_an_answer_that_is_not_json_is_a_refusal(self):
        with self.gh("echo '<html>Bad gateway</html>'"):
            with self.assertRaises(F.Refused) as c:
                F.gh_json("repos/x/y/actions/runs/9001")
        self.assertIn("repos/x/y/actions/runs/9001", str(c.exception))

    def test_a_failing_call_is_a_refusal_that_says_why(self):
        with self.gh("echo 'gh: Not Found (HTTP 404)' >&2; exit 1"):
            with self.assertRaises(F.Refused) as c:
                F.gh_json("repos/x/y/actions/runs/1")
        self.assertIn("HTTP 404", str(c.exception))

    def test_a_download_that_fails_is_a_refusal(self):
        with self.gh("echo 'no artifact matches' >&2; exit 1"):
            with self.assertRaises(F.Refused) as c:
                F.download("9001", "catalogue-165-1", self.tmp.name)
        self.assertIn("catalogue-165-1", str(c.exception))


class MainTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out = os.path.join(self.tmp.name, "build")

    def call(self, *argv, run=None):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = F.main(list(argv), gh_json=lambda path: run_json() if run is None else run,
                          download=downloader())
        return code, out.getvalue(), err.getvalue()

    def test_a_good_fetch_exits_zero_and_prints_the_hash(self):
        code, out, err = self.call("--run", "9001", "--commit", COMMIT, "--out", self.out, "--sha256", SHA)
        self.assertEqual(code, 0, err)
        self.assertIn(SHA, out)
        self.assertIn("catalogue-165-1", out)

    def test_a_refusal_exits_one_and_says_why(self):
        code, out, err = self.call("--run", "9001", "--commit", OTHER, "--out", self.out, "--sha256", SHA)
        self.assertEqual(code, 1)
        self.assertIn("refusing:", err)
        self.assertIn(COMMIT[:10], err)

    MAIN = ("--publish=true", "--ref", "refs/heads/main")

    def test_a_publish_without_the_hash_that_was_read_is_refused(self):
        code, out, err = self.call("--run", "9001", "--commit", COMMIT, "--out", self.out, *self.MAIN)
        self.assertEqual(code, 1)
        self.assertIn("sha256", err)
        self.assertFalse(os.path.exists(os.path.join(self.out, "manga-metadata.sqlite")))

    def test_a_publish_without_a_run_is_refused_with_the_way_to_publish(self):
        code, out, err = self.call("--run", "", "--commit", COMMIT, "--out", self.out, *self.MAIN)
        self.assertEqual(code, 1)
        self.assertIn("from_run", err)

    def test_a_publish_from_main_with_the_run_and_its_hash_goes_ahead(self):
        code, out, err = self.call("--run=9001", "--commit=" + COMMIT, "--out", self.out, "--sha256=" + SHA,
                                   *self.MAIN)
        self.assertEqual(code, 0, err)
        self.assertTrue(os.path.isfile(os.path.join(self.out, "manga-metadata.sqlite")))

    def test_a_publish_from_a_branch_is_refused(self):
        # the repository's rule is "publish after merge": the live release's build commit is always on main
        for ref in ("refs/heads/publish-what-was-read", "refs/tags/v1", ""):
            with self.subTest(ref=ref):
                code, out, err = self.call("--run", "9001", "--commit", COMMIT, "--out", self.out, "--sha256", SHA,
                                           "--publish=true", "--ref", ref)
                self.assertEqual(code, 1)
                self.assertIn("main", err)
                self.assertFalse(os.path.exists(os.path.join(self.out, "manga-metadata.sqlite")))

    def test_a_rehearsal_may_run_on_a_branch(self):
        code, out, err = self.call("--run", "9001", "--commit", COMMIT, "--out", self.out, "--publish=false",
                                   "--ref", "refs/heads/publish-what-was-read")
        self.assertEqual(code, 0, err)

    def test_a_publish_value_that_is_neither_true_nor_false_stops_everything(self):
        with self.assertRaises(SystemExit) as c:
            self.call("--run", "9001", "--commit", COMMIT, "--out", self.out, "--sha256", SHA, "--publish=yes")
        self.assertEqual(c.exception.code, 2)
        self.assertFalse(os.path.exists(os.path.join(self.out, "manga-metadata.sqlite")))


if __name__ == "__main__":
    unittest.main()
