#!/usr/bin/env python3
"""What .github/workflows/catalogue.yml must keep true for a publish to ship only a build that was read.

The workflow is read as text (no YAML library in the build): which job holds the release token, which step can
upload, what the weekly check needs to find a publishing run, and that dispatch inputs reach a shell only
through the environment. The one piece of code the file carries inline, the failure report, is run."""
import json, os, re, subprocess, sys, textwrap, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
WORKFLOW = os.path.join(HERE, "..", ".github", "workflows", "catalogue.yml")


def workflow():
    """The file without its comment lines (prose about a secret is not a use of it)."""
    with open(WORKFLOW, encoding="utf-8") as f:
        return re.sub(r"(?m)^\s*#.*\n", "", f.read())


def jobs(text):
    """{job: its block}. A job is a key indented two spaces under `jobs:`."""
    out, name = {}, None
    for line in text.split("\njobs:\n", 1)[1].splitlines(keepends=True):
        m = re.match(r"  ([A-Za-z0-9_-]+):\s*$", line)
        if m:
            name = m.group(1)
            out[name] = ""
        elif name:
            out[name] += line
    return out


def steps(block):
    """[(a step's name, or what it uses; its text)] in order."""
    out = []
    for part in re.split(r"(?m)^      - ", block.split("    steps:\n", 1)[1])[1:]:
        out.append((re.match(r"(?:name|uses): (.+)", part).group(1).strip(), part))
    return out


def shell_lines(text):
    """Every line a shell runs: `run:` one-liners and the lines of `run: |` blocks."""
    out, inside = [], None
    for line in text.splitlines():
        body = line.lstrip(" ")
        depth = len(line) - len(body)
        if inside is not None:
            if body and depth <= inside:
                inside = None
            else:
                out.append(line)
                continue
        m = re.match(r"(- )?run: ?(.*)$", body)
        if m:
            if m.group(2) in ("|", "|-", ">", ">-"):
                inside = depth + (2 if m.group(1) else 0)
            else:
                out.append(m.group(2))
    return out


class CatalogueWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.text = workflow()
        self.jobs = jobs(self.text)

    def where(self, needle):
        return [(job, name) for job, block in self.jobs.items() for name, step in steps(block) if needle in step]

    def test_only_the_publish_step_of_the_publish_job_can_upload(self):
        self.assertEqual(self.text.count("secrets.MANGARR_METADATA_TOKEN"), 1)
        self.assertEqual(self.where("MANGARR_METADATA_TOKEN"), [("publish", "publish")])
        self.assertEqual(self.where("PUBLISH=1"), [("publish", "publish")])

    def test_the_build_job_publishes_nothing_and_announces_nothing(self):
        build = self.jobs["build"]
        for needle in ("PUBLISH=1", "MANGARR_METADATA_TOKEN", "DISCORD_CATALOGUE_WEBHOOK"):
            self.assertNotIn(needle, build)

    def test_a_publish_or_a_rehearsal_builds_nothing(self):
        # the two jobs are opposites of one condition: a dispatch that publishes or names a run takes that
        # run's file, every other run builds
        took = "github.event_name == 'workflow_dispatch' && (inputs.publish || inputs.from_run != '')"
        self.assertIn("    if: ${{ %s }}\n" % took, self.jobs["publish"])
        self.assertIn("    if: ${{ !(%s) }}\n" % took, self.jobs["build"])
        self.assertNotIn("rebuild_all.sh", self.jobs["publish"])

    def test_the_upload_runs_only_when_publish_is_true(self):
        publish = dict(steps(self.jobs["publish"]))["publish"]
        self.assertRegex(publish, r"(?m)^        if: \$\{\{ inputs\.publish \}\}$")
        rehearsal = [step for name, step in steps(self.jobs["publish"]) if "REHEARSE=1" in step]
        self.assertEqual(len(rehearsal), 1)
        self.assertRegex(rehearsal[0], r"(?m)^        if: \$\{\{ !inputs\.publish \}\}$")

    def test_the_file_is_fetched_and_checked_before_any_step_that_could_upload(self):
        names = [name for name, _ in steps(self.jobs["publish"])]
        fetch = [name for name, step in steps(self.jobs["publish"]) if "export/fetch_build.py" in step]
        self.assertEqual(len(fetch), 1)
        self.assertLess(names.index(fetch[0]), names.index("publish"))
        step = dict(steps(self.jobs["publish"]))[fetch[0]]
        for arg in ('--run="$FROM_RUN"', '--sha256="$SHA256"', '--publish="$PUBLISH_INPUT"',
                    '--commit="$GITHUB_SHA"', '--ref="$GITHUB_REF"'):
            self.assertIn(arg, step)

    def test_the_weekly_check_can_tell_which_run_published_the_live_file(self):
        # export/release_check.py live_build_commit: a succeeded step named `publish` in the job named
        # `publish`, in a run whose title names the file's sha256
        self.assertEqual([name for name, _ in steps(self.jobs["publish"])].count("publish"), 1)
        title = re.search(r"(?m)^run-name: (.+)$", self.text)
        self.assertIsNotNone(title)
        self.assertIn("inputs.sha256", title.group(1))
        self.assertIn("inputs.from_run", title.group(1))

    def test_dispatch_inputs_reach_a_shell_only_through_the_environment(self):
        lines = shell_lines(self.text)
        self.assertGreater(len(lines), 40)
        for line in lines:
            self.assertNotIn("inputs.", line)

    def test_a_failure_in_either_job_is_reported(self):
        self.assertIn("    needs: [build, publish]\n", self.jobs["report-failure"])
        self.assertIn("    if: ${{ failure() }}\n", self.jobs["report-failure"])

    def test_the_failure_report_says_what_kind_of_run_stopped(self):
        step = dict(steps(self.jobs["report-failure"]))["report the failed run"]
        code = textwrap.dedent(re.search(r"<<'EOF'\n(.*?)\n\s*EOF\n", step, re.S).group(1))

        def report(event, publish, from_run):
            env = dict(os.environ, EVENT=event, PUBLISH=publish, FROM_RUN=from_run, RUN_URL="https://example.org/run")
            r = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            embed = json.loads(r.stdout)["embeds"][0]
            self.assertEqual(embed["url"], "https://example.org/run")
            return embed["title"], embed["description"]

        self.assertEqual(report("schedule", "", "")[0], "Catalogue build failed (weekly run)")
        self.assertEqual(report("workflow_dispatch", "false", "")[0], "Catalogue build failed (build-only run)")
        self.assertIn("stays as it was", report("workflow_dispatch", "false", "")[1])
        title, text = report("workflow_dispatch", "false", "9001")
        self.assertEqual(title, "Catalogue publish rehearsal failed")
        self.assertIn("uploads nothing", text)
        for from_run in ("9001", ""):
            title, text = report("workflow_dispatch", "true", from_run)
            self.assertEqual(title, "Catalogue publish failed")
            # a publish can stop half way through its uploads: never promise that nothing changed
            self.assertNotIn("stays as it was", text)


if __name__ == "__main__":
    unittest.main()
