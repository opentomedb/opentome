#!/usr/bin/env python3
"""What .github/workflows/catalogue.yml must keep true for a publish to ship only a build that was read.

The workflow is read as text (no YAML library in the build): which job holds the release token, which step can
upload, what the weekly check needs to find a publishing run, and that dispatch inputs reach a shell only
through the environment. The code the file carries inline is run: the failure report, and the two shell steps
of the publish job that decide something (which release is live; a notice that cannot be posted)."""
import json, os, re, shutil, subprocess, sys, tempfile, textwrap, types, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
WORKFLOW = os.path.join(HERE, "..", ".github", "workflows", "catalogue.yml")


def workflow():
    """The file without its comment lines (prose about a secret is not a use of it). A comment that holds an
    expression stays: GitHub expands ${{ }} everywhere in a `run:` block, shell comments included."""
    with open(WORKFLOW, encoding="utf-8") as f:
        return "".join(line for line in f.read().splitlines(keepends=True)
                       if not re.match(r"\s*#", line) or "${{" in line)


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


def script(step):
    """A step's shell script, as the runner hands it to bash."""
    m = re.search(r"(?m)^        run: (.*)\n", step)
    if m.group(1) not in ("|", "|-"):
        return m.group(1)
    lines = []
    for line in step[m.end():].splitlines():
        if line.strip() and not line.startswith(" " * 10):
            break
        lines.append(line)
    return textwrap.dedent("\n".join(lines)) + "\n"


def after(step, *commands):
    """A step whose script first runs `commands` (the files a step finds, made where it runs)."""
    head, body = step.split("        run: |\n", 1)
    return head + "        run: |\n" + "".join("          %s\n" % c for c in commands) + body


def run_step(step, tools, **env):
    """Run a step's script as the runner does, with stand-ins for the named tools first on the PATH.
    tools: {name: shell script}. The runner's default is `bash -e`, and `bash -eo pipefail` once a step says
    `shell: bash`: the step is run both ways and must not care which.
    -> .code, .out, .env (the lines written to $GITHUB_ENV), .calls (what a stand-in logged to $CALLS),
       .summary (what was written to $GITHUB_STEP_SUMMARY)."""
    seen = []
    for options in ("-e", "-eo"):
        tmp = tempfile.mkdtemp(prefix="opentome-step-")
        try:
            for name, body in tools.items():
                path = os.path.join(tmp, name)
                with open(path, "w") as f:
                    f.write("#!/bin/sh\n" + body + "\n")
                os.chmod(path, 0o755)
            files = {k: os.path.join(tmp, k) for k in ("env", "calls", "summary")}
            for path in files.values():
                open(path, "w").close()
            full = {"PATH": tmp + ":/usr/bin:/bin", "RUNNER_TEMP": tmp, "GITHUB_ENV": files["env"],
                    "CALLS": files["calls"], "GITHUB_STEP_SUMMARY": files["summary"]}
            full.update(env)
            argv = ["bash", "--noprofile", "--norc", options] + (["pipefail"] if options == "-eo" else [])
            r = subprocess.run(argv + ["-c", script(step)], env=full, capture_output=True, text=True, cwd=tmp)
            read = {k: open(path).read() for k, path in files.items()}
            seen.append(types.SimpleNamespace(code=r.returncode, out=(r.stdout + r.stderr).replace(tmp, "TMP"),
                                              env=read["env"].splitlines(), calls=read["calls"],
                                              summary=read["summary"]))
        finally:
            shutil.rmtree(tmp, True)
    if vars(seen[0]) != vars(seen[1]):
        raise AssertionError("the step depends on pipefail:\n%r\n%r" % (vars(seen[0]), vars(seen[1])))
    return seen[0]


class CatalogueWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.text = workflow()
        self.jobs = jobs(self.text)

    def where(self, needle):
        return [(job, name) for job, block in self.jobs.items() for name, step in steps(block) if needle in step]

    def test_only_the_publish_step_of_the_publish_job_can_upload(self):
        self.assertEqual(self.text.count("secrets.MANGARR_METADATA_TOKEN"), 1)
        self.assertNotIn("toJSON(secrets", self.text.replace(" ", ""))
        self.assertNotIn("secrets[", self.text.replace(" ", ""))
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

    def test_dispatch_inputs_and_secrets_reach_a_shell_only_through_the_environment(self):
        # GitHub pastes an expression's value into the script before bash reads it, in a comment as well
        lines = shell_lines(self.text)
        self.assertGreater(len(lines), 40)
        for line in lines:
            for expression in re.findall(r"\$\{\{(.*?)\}\}", line):
                self.assertNotIn("inputs", expression, line)
                self.assertNotIn("secrets", expression, line)

    def test_a_started_build_can_re_read_the_german_records_sooner_and_the_weekly_one_keeps_six_days(self):
        # 2026-12-17: 24 German volumes were published undated from a four-day-old copy of their records,
        # most of which the library had finished that evening; the only way to re-read them was to wait
        declared = re.search(r"(?ms)^      dnb_refresh_days:\n(.*?)(?=^      \w|^\S)", self.text)
        self.assertIsNotNone(declared, "no dnb_refresh_days input")
        self.assertRegex(declared.group(1), r"(?m)^        default: '6'$")
        rebuild = dict(steps(self.jobs["build"]))["rebuild (every gate)"]
        # a scheduled run has no inputs: the expression must fall back to the weekly window
        self.assertRegex(rebuild, r"(?m)^          DNB_REFRESH_DAYS: \$\{\{ inputs\.dnb_refresh_days \|\| '6' \}\}$")

    def test_a_window_that_would_switch_the_re_read_off_stops_the_build_before_it_starts(self):
        # tier0/dnb_sru.py reads 0 as "no refresh": the value somebody types to re-read everything now
        rebuild = after(dict(steps(self.jobs["build"]))["rebuild (every gate)"], "mkdir -p tier0",
                        """printf 'echo rebuilt >> "$CALLS"\\n' > tier0/rebuild_all.sh""")
        for days in ("6", "4", "1", "12"):
            r = run_step(rebuild, {}, DNB_REFRESH_DAYS=days)
            self.assertEqual((r.code, r.calls.strip()), (0, "rebuilt"), days)
        for days in ("0", "", "00", "-1", "2.5", "soon", "4 "):
            r = run_step(rebuild, {}, DNB_REFRESH_DAYS=days)
            self.assertEqual((r.code, r.calls), (1, ""), repr(days))
            self.assertIn("dnb_refresh_days", r.out)

    def test_nothing_but_the_checkout_runs_before_the_upload(self):
        # an action can write the environment of every later step; the upload step holds the release token
        uses = [name for name, step in steps(self.jobs["publish"]) if step.startswith("uses:")]
        self.assertEqual(uses, ["actions/checkout@v4"])

    def live_release_step(self):
        found = [(name, step) for name, step in steps(self.jobs["publish"]) if "CARRY_SHA256=" in step]
        self.assertEqual(len(found), 1)
        return found[0]

    @staticmethod
    def curl_answering(text):
        """A stand-in curl that prints exactly this (a quoted here-document: the shell changes nothing in it)."""
        return "cat <<'ANSWER'\n%s\nANSWER" % text

    def test_the_live_release_is_the_one_its_manifest_names(self):
        # version.json is the last upload of a publish: a publish that stopped half way can be run again,
        # and one that finished is recognised as done (export/publish.sh, "ALREADY PUBLISHED")
        name, step = self.live_release_step()
        self.assertIn("releases/download/metadata/version.json", step)
        self.assertNotIn("manga-metadata.sqlite", step)
        names = [n for n, _ in steps(self.jobs["publish"])]
        self.assertLess(names.index(name), names.index("publish"))
        sha = "5a" * 32
        manifest = json.dumps({"gcd_dump": "opentome-2026-12-08", "sha256": sha, "size": 1})
        r = run_step(step, {"curl": self.curl_answering(manifest)})
        self.assertEqual((r.code, r.env), (0, ["CARRY_SHA256=" + sha]), r.out)
        self.assertNotIn("::warning::", r.out)

    def test_a_manifest_that_cannot_be_read_names_no_release(self):
        _, step = self.live_release_step()
        sha = "5a" * 32
        for what, curl in (("no answer", "exit 22"),
                           ("not json", self.curl_answering("<html>")),
                           ("no hash", self.curl_answering(json.dumps({"gcd_dump": "x"}))),
                           ("not a hash", self.curl_answering(json.dumps({"sha256": "x"}))),
                           # a value that would add a line of its own to the job's environment
                           ("a hash and more", self.curl_answering(json.dumps({"sha256": sha + "\nEVIL=1"}))),
                           ("more and a hash", self.curl_answering(json.dumps({"sha256": "EVIL=1\n" + sha}))),
                           ("upper case", self.curl_answering(json.dumps({"sha256": sha.upper()}))),
                           ("a number", self.curl_answering(json.dumps({"sha256": 5})))):
            with self.subTest(what=what):
                r = run_step(step, {"curl": curl})
                # the step goes on (publish.sh then refuses everything but a deliberate cold start)
                self.assertEqual((r.code, r.env), (0, []), r.out)
                self.assertIn("::warning::", r.out)

    def test_a_notice_that_cannot_be_posted_does_not_fail_a_publish_that_succeeded(self):
        step = dict(steps(self.jobs["publish"]))["announce on Discord"]
        ok_python = "echo '{\"username\": \"OpenTome\"}'"
        ok_curl = "echo \"$@\" >> \"$CALLS\"; echo 'discord: 204'"
        hook = "https://discord.invalid/hook"
        r = run_step(step, {"python3": ok_python, "curl": ok_curl}, HOOK=hook)
        self.assertEqual(r.code, 0, r.out)
        self.assertNotIn("::warning::", r.out)
        self.assertIn(hook, r.calls)
        self.assertRegex(r.calls, r"(^| )-m \d+ ")                   # a hung connection must not hang the job
        r = run_step(step, {"python3": "exit 1", "curl": ok_curl}, HOOK=hook)
        self.assertEqual((r.code, r.calls), (0, ""), r.out)
        self.assertIn("::warning::", r.out)
        r = run_step(step, {"python3": ok_python, "curl": "exit 28"}, HOOK=hook)
        self.assertEqual(r.code, 0, r.out)
        self.assertIn("::warning::", r.out)

    def test_a_build_says_on_its_page_what_a_publish_of_it_takes(self):
        # the rule that surprises: a dispatch runs on main's head, so the build is publishable only while
        # main's head is still the commit that was built
        step = dict(steps(self.jobs["build"]))["how to publish this build"]
        sha, commit = "5a" * 32, "c0ffee" + "0" * 34
        tools = {"python3": "echo '2 series, 4 editions, 1,234 volumes'",
                 "sha256sum": "echo '%s  build/manga-metadata.sqlite'" % sha}
        where = dict(GITHUB_REPOSITORY="opentomedb/opentome", GITHUB_RUN_ID="4242", GITHUB_SHA=commit)
        r = run_step(after(step, "mkdir -p build", ": > build/live.sqlite", "echo x > build/change-list.tsv"), tools, **where)
        self.assertEqual(r.code, 0, r.out)
        self.assertNotIn("::error::", r.out)
        self.assertIn("2 series, 4 editions, 1,234 volumes", r.summary)
        self.assertIn("    " + sha, r.summary)
        self.assertIn("-R opentomedb/opentome --ref main -f publish=true -f from_run=4242 -f sha256=" + sha,
                      r.summary)
        self.assertIn("main's head", r.summary)
        self.assertIn(commit[:10], r.summary)
        self.assertIn("build-only run", r.summary)
        # what "read" means: the list this run made, not a comparison written by hand
        self.assertIn("build/change-list.tsv", r.summary)
        # a build that replaces a release and has no list (the list's step failed: it may, without failing the
        # build) is stored, and its page says it cannot be published instead of how to. export/publish.sh
        # refuses it as well (export/test_publish.py)
        for found in ([], [": > build/change-list.tsv"]):                     # no list; an empty file is not one
            with self.subTest(found=found):
                r = run_step(after(step, "mkdir -p build", ": > build/live.sqlite", *found), tools, **where)
                self.assertEqual(r.code, 0, r.out)
                self.assertIn("::error::", r.out)
                self.assertNotIn("gh workflow run", r.summary)
                self.assertIn("cannot be published", r.summary)
                self.assertIn("    " + sha, r.summary)
        # a cold start replaces nothing: there is nothing to list
        r = run_step(step, tools, **where)
        self.assertEqual(r.code, 0, r.out)
        self.assertNotIn("::error::", r.out)
        self.assertIn("-f from_run=4242 -f sha256=" + sha, r.summary)

    def change_list_step(self):
        return next((name, step) for name, step in steps(self.jobs["build"]) if "export/change_list.py" in step)

    def test_a_build_lists_what_it_changes_before_it_is_stored(self):
        # the list that is read before a publish: made by the build itself, against the file it would replace,
        # every column of every table (export/change_list.py), and stored with the file
        name, step = self.change_list_step()
        names = [n for n, _ in steps(self.jobs["build"])]
        self.assertGreater(names.index(name), names.index("rebuild (every gate)"))
        self.assertLess(names.index(name), names.index("actions/upload-artifact@v4"))
        # ... and before the dry run of the publish script, which says whether a publish would find it
        self.assertLess(names.index(name), names.index("manifest (dry run)"))
        self.assertEqual(self.where("export/change_list.py"), [("build", name)])
        upload = dict(steps(self.jobs["build"]))["actions/upload-artifact@v4"]
        self.assertIn("            build/change-list.md\n", upload)
        self.assertIn("            build/change-list.tsv\n", upload)
        with open(os.path.join(HERE, "..", "tier0", "rebuild_all.sh"), encoding="utf-8") as f:
            self.assertIn('\nsuite "change list" export/test_change_list.py\n', f.read())

    def test_the_list_cannot_keep_a_gated_build_from_being_stored(self):
        _, step = self.change_list_step()
        self.assertIn("        continue-on-error: true\n", step)
        # the only step of the build that may fail without failing it
        self.assertEqual(self.jobs["build"].count("continue-on-error"), 1)
        self.assertNotIn("continue-on-error", self.jobs["publish"])

    def test_the_list_compares_the_new_file_with_the_live_one_and_goes_on_the_run_page(self):
        _, step = self.change_list_step()
        r = run_step(after(step, "mkdir -p build && : > build/live.sqlite"),
                     {"python3": 'echo "python3 $*" | sed "s#$RUNNER_TEMP#TMP#" >> "$CALLS"'})
        self.assertEqual(r.code, 0, r.out)
        self.assertEqual(r.calls, "python3 export/change_list.py build/manga-metadata.sqlite build/live.sqlite "
                                  "--out build/change-list --summary TMP/summary\n")

    def test_a_cold_start_has_nothing_to_compare_with(self):
        _, step = self.change_list_step()
        r = run_step(step, {"python3": 'echo "python3 $*" >> "$CALLS"'})
        self.assertEqual((r.code, r.calls), (0, ""), r.out)
        self.assertIn("nothing to compare", r.out)
        self.assertIn("nothing to compare", r.summary)                       # on the run's page too

    def test_the_file_a_build_replaces_is_kept_for_the_comparison(self):
        # tier0/rebuild_all.sh moves the new file over the one it carried ids from
        step = dict(steps(self.jobs["build"]))["restore id carry"]
        tools = {"curl": 'while [ $# -gt 1 ]; do [ "$1" = "-o" ] && : > "$2"; shift; done',
                 "sha256sum": "echo 'abc  build/manga-metadata.sqlite'", "cp": 'echo "cp $*" >> "$CALLS"'}
        r = run_step(step, tools)
        self.assertEqual((r.code, r.calls), (0, "cp build/manga-metadata.sqlite build/live.sqlite\n"), r.out)
        cold = run_step(step, dict(tools, curl="exit 22"), OPENTOME_COLD_START="1")
        self.assertEqual((cold.code, cold.calls), (0, ""), cold.out)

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
