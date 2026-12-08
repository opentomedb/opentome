#!/usr/bin/env python3
"""Fetch the build that was read (2026-12-08).

A publish ships the file of a build-only run that somebody read, not a fresh build. Until now the publish
dispatch built again from the live sources, and on 2026-12-08 a Wikipedia edit landed between the run that was
read and the run that published: one edition went out without its status, publisher, Japanese name and
AniList id. Two builds are never the same file (`meta.generated_at`), so a sha256 names one run's file.

The catalogue workflow's `publish` job names the run that was read (`from_run`) and its file's sha256 as it was
read. This script refuses unless that run is a finished, successful run of the catalogue workflow on the very
commit the publish runs on, downloads the run's artifact, and refuses again unless the file is that sha256. Only
then does anything land in --out, which must be absent or empty, where `export/publish.sh` finds it. Whether
the build still carries ids from the release it would replace is publish.sh's own check (CARRY_SHA256 against
meta.carried_sha256).

A dispatch runs on a branch's head and nowhere else, so "the very commit" means: the branch has not moved since
the build. Any commit after it, even one that touches only notes, means a new build-only run. That is strict on
purpose: the publish run's commit is what the weekly check takes as the commit that built the live release.

    python3 export/fetch_build.py --run=<run id> --commit=<this commit> --out build [--sha256=<as read>]
                                  [--publish=true --ref=<this ref>]

Without --publish=true it is a rehearsal, or a way to fetch a run's files for reading: the sha256 is optional
and any ref will do. With it (a real publish) the sha256 is required and the ref must be main. The workflow
passes its dispatch inputs straight through, so every rule about them is here, under test.
Exit 0: the file is in --out and its sha256 is printed. Exit 1: refused, with the reason on stderr.
Exit 2: arguments that make no sense (nothing was asked of GitHub).
"""
import argparse, hashlib, json, os, re, shutil, subprocess, sys, tempfile

REPO = "opentomedb/opentome"
WORKFLOW = ".github/workflows/catalogue.yml"
ARTIFACT = "manga-metadata.sqlite"
MAIN_REF = "refs/heads/main"   # CLAUDE.md "Deploys": publish after merge; the live release's commit is on main
GH_TIMEOUT = 600            # seconds; the artifact is a few tens of megabytes
_RUN = re.compile(r"[0-9]{1,20}")
_SHA256 = re.compile(r"[0-9a-f]{64}")
_COMMIT = re.compile(r"[0-9a-f]{40}")


class Refused(Exception):
    """The named run's file may not be published; the message says why."""


def refusals(run, commit):
    """Why a run (the GitHub API's object for it) cannot be published from `commit`; [] when it can."""
    n = run.get("id")
    out = []
    if run.get("path") != WORKFLOW:
        out.append("run %s is not a run of the catalogue workflow (%s)" % (n, run.get("path")))
    if run.get("status") != "completed":
        out.append("run %s has not finished (%s)" % (n, run.get("status")))
    elif run.get("conclusion") != "success":
        out.append("run %s did not pass every gate (conclusion: %s)" % (n, run.get("conclusion")))
    if run.get("head_sha") != commit:
        out.append("run %s was built from commit %s and this run is on %s. A publish takes a build of the very "
                   "commit it runs on, so the branch must not have moved since the build: start a build-only run "
                   "on its head, read that one, and publish it" % (n, str(run.get("head_sha"))[:10], commit[:10]))
    return out


def artifact_name(run):
    """The name the build job uploads its files under (catalogue.yml): run number and attempt."""
    return "catalogue-%d-%d" % (run["run_number"], run["run_attempt"])


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def gh_json(path):
    """GET a GitHub REST path through the gh CLI (GH_TOKEN from the environment)."""
    try:
        r = subprocess.run(["gh", "api", path], capture_output=True, text=True, timeout=GH_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Refused("could not ask GitHub for %s: %s" % (path, e))
    if r.returncode != 0:
        raise Refused("could not ask GitHub for %s: %s" % (path, r.stderr.strip()[-300:]))
    try:
        return json.loads(r.stdout)
    except ValueError:
        raise Refused("GitHub's answer for %s is not JSON: %r" % (path, r.stdout[:120]))


def download(run_id, name, dest):
    """One named artifact of a run, unpacked into dest."""
    try:
        r = subprocess.run(["gh", "run", "download", run_id, "--repo", REPO, "--name", name, "--dir", dest],
                           capture_output=True, text=True, timeout=GH_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Refused("could not download artifact %s of run %s: %s" % (name, run_id, e))
    if r.returncode != 0:
        raise Refused("could not download artifact %s of run %s (a publish or rehearsal run builds nothing; "
                      "artifacts expire after 90 days): %s" % (name, run_id, r.stderr.strip()[-300:]))


def fetch(run_id, commit, out_dir, want_sha=None, gh_json=gh_json, download=download):
    """Put the named run's files into out_dir (absent or empty), the catalogue file last and checked again
    where it lands. -> (the catalogue file's sha256, the artifact's name).
    Raises Refused, and then there is no catalogue file in out_dir."""
    run_id, commit = str(run_id or ""), str(commit or "")
    want_sha = want_sha.lower() if want_sha else None
    if not _RUN.fullmatch(run_id):
        raise Refused("from_run must be a run id (digits), not %r" % run_id)
    if not _COMMIT.fullmatch(commit):
        raise Refused("the commit must be a full 40-character commit id, not %r" % commit)
    if want_sha and not _SHA256.fullmatch(want_sha):
        raise Refused("sha256 must be the file's full 64-character sha256, not %r" % want_sha)
    target = os.path.join(out_dir, ARTIFACT)
    if os.path.lexists(out_dir) and (not os.path.isdir(out_dir) or os.listdir(out_dir)):
        raise Refused("%s is not empty: the named run's files go into a directory that holds nothing else "
                      "(publish.sh uploads what it finds beside the catalogue file, and a local build is "
                      "never overwritten)" % out_dir)

    run = gh_json("repos/%s/actions/runs/%s" % (REPO, run_id))
    why = refusals(run, commit)
    if why:
        raise Refused("; ".join(why))
    try:
        name = artifact_name(run)
    except (KeyError, TypeError):
        raise Refused("run %s carries no run number or attempt" % run_id)

    with tempfile.TemporaryDirectory() as tmp:
        try:
            download(run_id, name, tmp)
        except Refused as e:
            raise Refused(str(e) if name in str(e) else "%s: %s" % (name, e))
        got = os.path.join(tmp, ARTIFACT)
        if not os.path.isfile(got):
            raise Refused("artifact %s of run %s holds no %s" % (name, run_id, ARTIFACT))
        sha = sha256_file(got)
        manifest = os.path.join(tmp, "version.json")
        if os.path.isfile(manifest):
            try:
                with open(manifest, encoding="utf-8") as f:
                    recorded = json.load(f).get("sha256")
            except (ValueError, AttributeError):
                raise Refused("artifact %s: version.json is not a manifest" % name)
            if recorded and recorded != sha:
                raise Refused("artifact %s: its version.json names sha256 %s and the file is %s"
                              % (name, recorded, sha))
        if want_sha and want_sha != sha:
            raise Refused("run %s built sha256 %s, not the %s that was read: nothing is published"
                          % (run_id, sha, want_sha))
        # the reports first and the catalogue file last: whatever stops this half way, publish.sh finds no file
        rest = sorted(os.path.join(folder, fn) for folder, _, files in os.walk(tmp) for fn in files)
        rest.remove(got)
        try:
            for src in rest + [got]:
                dst = os.path.join(out_dir, os.path.relpath(src, tmp))
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.move(src, dst)
            placed = sha256_file(target)
        except OSError as e:
            if os.path.lexists(target):
                os.remove(target)
            raise Refused("could not place the files of artifact %s in %s: %s" % (name, out_dir, e))
        if placed != sha:
            os.remove(target)
            raise Refused("%s is sha256 %s after the move, not the %s that was downloaded" % (target, placed, sha))
    return sha, name


def main(argv, gh_json=gh_json, download=download):
    ap = argparse.ArgumentParser(description="Fetch the build-only run's file that a publish ships.")
    ap.add_argument("--run", required=True, help="the build-only run that was read (its run id)")
    ap.add_argument("--commit", required=True, help="the commit this publish runs on")
    ap.add_argument("--out", required=True, help="where publish.sh expects the build (build/)")
    ap.add_argument("--sha256", default="", help="the catalogue file's sha256 as it was read")
    ap.add_argument("--ref", default="", help="the ref this run is on (refs/heads/main for a publish)")
    ap.add_argument("--publish", default="false", choices=("true", "false"),
                    help="the dispatch's publish input. true: a real publish, refused without --sha256 and "
                         "anywhere but on main. false: a rehearsal")
    a = ap.parse_args(argv)
    try:
        if not a.run.strip():
            raise Refused("a publish needs from_run, the id of the build-only run that was read, and sha256, "
                          "the hash of its %s. Dispatch a build-only run, read it, then publish that run."
                          % ARTIFACT)
        publish = a.publish == "true"
        if publish and not a.sha256.strip():
            raise Refused("a publish needs sha256, the hash of the file that was read (the build-only run's "
                          "page shows it): without it nothing says which file was read.")
        if publish and a.ref != MAIN_REF:
            raise Refused("a publish runs on main only, and this run is on %s: merge first, then publish the "
                          "build-only run of that commit. (A rehearsal, without publish, runs anywhere.)"
                          % (a.ref or "an unnamed ref"))
        sha, name = fetch(a.run.strip(), a.commit.strip(), a.out, a.sha256.strip() or None,
                          gh_json=gh_json, download=download)
    except Refused as e:
        sys.stderr.write("refusing: %s\n" % e)
        return 1
    print("run         %s" % a.run.strip())
    print("artifact    %s" % name)
    print("sha256      %s%s" % (sha, "  (the file that was read)" if a.sha256.strip() else ""))
    print("placed      %s" % os.path.join(a.out, ARTIFACT))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
