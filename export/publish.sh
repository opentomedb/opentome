#!/bin/bash
# Publish the artifact + version manifest to the GitHub release Mangarr's
# in-app updater already polls. NEVER runs as part of a rebuild: publishing is
# public distribution, which needs an explicit go-ahead every time.
#
#   bash export/publish.sh            # dry run: print the manifest, change nothing
#   REHEARSE=1 bash export/publish.sh # every check a publish makes, then stop: nothing is uploaded
#   PUBLISH=1 bash export/publish.sh  # upload
#   PUBLISH=1 ROLLBACK_TO=opentome-YYYY-MM-DD bash export/publish.sh
#                                     # re-point the alias at an earlier build (below)
#
# Every published build gets its own release, tagged with the artifact's
# version label (opentome-YYYY-MM-DD): the artifact, version.json and the
# AniList report -- one release per build; a re-run replaces its assets. The
# alias tag (`metadata`, TAG) is what Mangarr polls; it is re-pointed by
# uploading the same artifact + manifest to it with --clobber.
# ROLLBACK_TO downloads an earlier build's two files and uploads them to the
# alias the same way -- every install downgrades on its next check, because the
# updater compares the date label in version.json. Nothing else is touched.
# A rollback past a release that published id redirects UN-publishes them (ids consumers already
# stored stop resolving) -- it needs Nick's explicit go-ahead (docs/carried-ids.md).
#
# Mangarr's MetadataUpdateService fetches version.json from the release, compares
# `gcd_dump` against the artifact it already has (IsNewer parses the date out of
# either label), downloads `artifact_url`, verifies sha256, checks the file opens
# as SQLite carrying that same `gcd_dump`, then swaps it in atomically.
#
# Auth: `gh` reads GH_TOKEN on its own (CI passes the fine-grained PAT that way);
# without it the logged-in `gh` on the workstation is used.
set -euo pipefail
cd "$(dirname "$0")/.."

REPO="${REPO:-opentomedb/mangarr-metadata}"
TAG="${TAG:-metadata}"
ART="${1:-build/manga-metadata.sqlite}"

need_gh() {
  command -v gh >/dev/null || { echo "gh CLI not installed" >&2; exit 1; }
  if [ -z "${GH_TOKEN:-}" ]; then
    gh auth status >/dev/null 2>&1 || { echo "gh is not authenticated and GH_TOKEN is unset" >&2; exit 1; }
  fi
}

# Three ways to run. The dry run prints the manifest and only REPORTS what a publish would refuse: the weekly
# build runs it, and must not fail over a source outage. REHEARSE=1 makes every check a publish makes and
# fails where the publish would be refused, then stops before the first upload (the catalogue workflow's
# publish job without publish=true). PUBLISH=1 uploads. Never both: a rehearsal that uploads is not one.
if [ "${PUBLISH:-0}" = "1" ] && [ "${REHEARSE:-0}" = "1" ]; then
  echo "refusing: PUBLISH=1 and REHEARSE=1 are both set. A rehearsal uploads nothing: set one of them." >&2
  exit 1
fi
ENFORCE=0
if [ "${PUBLISH:-0}" = "1" ] || [ "${REHEARSE:-0}" = "1" ]; then ENFORCE=1; fi

if [ -n "${ROLLBACK_TO:-}" ]; then
  case "$ROLLBACK_TO" in
    opentome-[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]) ;;
    *) echo "refusing: ROLLBACK_TO is '$ROLLBACK_TO', expected opentome-YYYY-MM-DD (a per-build release tag)." >&2
       exit 1 ;;
  esac
  echo "repo        $REPO  (tag $TAG)"
  echo "rollback    $TAG -> release $ROLLBACK_TO (its manga-metadata.sqlite + version.json)"
  if [ "${PUBLISH:-0}" != "1" ]; then
    echo
    echo "DRY RUN. Nothing was uploaded. This re-points the PUBLIC alias every Mangarr polls:"
    echo "  - get Nick's explicit go-ahead"
    echo "  - then: PUBLISH=1 ROLLBACK_TO=$ROLLBACK_TO bash export/publish.sh"
    exit 0
  fi
  need_gh
  TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
  gh release download "$ROLLBACK_TO" --repo "$REPO" --pattern manga-metadata.sqlite --pattern version.json --dir "$TMP"
  [ -f "$TMP/manga-metadata.sqlite" ] && [ -f "$TMP/version.json" ] \
    || { echo "release $ROLLBACK_TO does not carry both manga-metadata.sqlite and version.json" >&2; exit 1; }
  # artifact first, manifest second -- same reason as below
  gh release upload "$TAG" "$TMP/manga-metadata.sqlite" --repo "$REPO" --clobber
  gh release upload "$TAG" "$TMP/version.json" --repo "$REPO" --clobber
  echo
  echo "ROLLED BACK $TAG -> $ROLLBACK_TO ($REPO)"
  echo "Mangarr picks it up within 24h, or immediately via Settings -> Metadata Source -> Check Now."
  exit 0
fi
[ -f "$ART" ] || { echo "no artifact at $ART -- run tier0/rebuild_all.sh first" >&2; exit 1; }

q() { sqlite3 "$ART" "SELECT value FROM meta WHERE key='$1'"; }

VERSION="$(q gcd_dump)"
case "$VERSION" in
  opentome-[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]) ;;
  *) echo "refusing: meta.gcd_dump is '$VERSION', expected opentome-YYYY-MM-DD." >&2
     echo "The updater parses the date out of this label to decide what is newer." >&2
     exit 1 ;;
esac

# CLEAN ROOM. An artifact whose aliases were merged from the GCD-derived
# artifact is a derivative of CC BY-SA data and cannot be published. The pure
# build matches the live library exactly as well (40/41, docs/cleanup-v2.md),
# so this costs nothing.
PROV="$(q alias_provenance)"
if [ "$PROV" != "opentome" ]; then
  echo "refusing: meta.alias_provenance is '${PROV:-(absent)}', expected 'opentome'." >&2
  echo "Either aliases were merged from another artifact, or this predates the" >&2
  echo "stamp. Rebuild with PREV_ARTIFACT unset and publish that build." >&2
  exit 1
fi

SHA="$(shasum -a 256 "$ART" | cut -d' ' -f1)"
# The build's size in the site's words: a series is a work, an edition is a release line. The `series` table
# holds one row per edition, so its row count is the editions. export/notice.py says the same in the publish
# notice; export/test_publish.py keeps the two equal.
COUNTS="$(sqlite3 "$ART" "SELECT printf('%,d series, %,d editions, %,d volumes', (SELECT COUNT(DISTINCT tome_work_id) FROM series), (SELECT COUNT(*) FROM series), (SELECT COUNT(*) FROM volumes))" 2>/dev/null || true)"
SIZE="$(wc -c < "$ART" | tr -d ' ')"
URL="https://github.com/$REPO/releases/download/$TAG/manga-metadata.sqlite"

cat > build/version.json <<JSON
{
  "gcd_dump": "$VERSION",
  "sha256": "$SHA",
  "size": $SIZE,
  "artifact_url": "$URL"
}
JSON

echo "repo        $REPO  (tag $TAG)"
echo "release     $VERSION  (one release per build; a re-run replaces its assets; $TAG is re-pointed at it)"
echo "artifact    $ART"
echo "version     $VERSION"
echo "sha256      $SHA"
echo "size        $SIZE bytes"
echo "counts      ${COUNTS:-(not counted)}"
echo "licence     $(q licence)"
echo
echo "manifest -> build/version.json"

# The live release IS this file: CARRY_SHA256 is the sha256 the live manifest names, and the manifest is the
# last thing a publish uploads. So this publish already happened -- a re-run of a run that succeeded, or of
# one that stopped after its last upload. There is nothing to check and nothing to upload, and it must not
# end as "refused: not carried from the release it would replace".
if [ "$ENFORCE" = "1" ] && [ -n "${CARRY_SHA256:-}" ] && [ "$CARRY_SHA256" = "$SHA" ]; then
  echo
  echo "ALREADY PUBLISHED. The live release is this file (sha256 $SHA). Nothing was uploaded."
  exit 0
fi

# A build whose DNB refresh degraded (tier0/build_dnb.py: DNB failed and some German result
# sets kept last week's page set) is built and gated, but never published -- only a clean
# refresh, or an offline rebuild of a complete cache, may replace the live artifact. Checked
# before the dry-run exit so the manifest step says so, but only a real publish stops on it
# (the weekly build must not fail over a DNB outage).
DEGRADED="$(q dnb_degraded)"
if [ -n "$DEGRADED" ]; then
  echo
  echo "DNB DEGRADED: $DEGRADED" >&2
  if [ "$ENFORCE" = "1" ]; then
    echo "refusing: meta.dnb_degraded is set -- rebuild once DNB answers, then publish that build." >&2
    exit 1
  fi
fi
# The offline rebuild of a complete cache: the workflow's DNB reachability probe found DNB down
# before the build started (DNB_OFFLINE=1 + DNB_UNREACHABLE=1), so no set was asked for and every
# set is the cache's complete copy (tier0/build_dnb.py offline_note -> meta.dnb_offline). Publishable;
# said here so the publish log states that the German data was not refreshed, and from when it dates.
OFFLINE_NOTE="$(q dnb_offline)"
if [ -n "$OFFLINE_NOTE" ]; then
  echo
  echo "DNB OFFLINE (German data not refreshed this build; the complete cache served): $OFFLINE_NOTE" >&2
fi
# The KR/CN sources (docs/krcn-design.md §3): a LoC or BnF refresh that kept a previous complete result
# set is built and gated, never published.
for SRC_FLAG in loc_degraded bnf_degraded; do
  VAL="$(q "$SRC_FLAG")"
  if [ -n "$VAL" ]; then
    echo
    echo "$SRC_FLAG: $VAL" >&2
    if [ "$ENFORCE" = "1" ]; then
      echo "refusing: meta.$SRC_FLAG is set -- rebuild once the source answers, then publish that build." >&2
      exit 1
    fi
  fi
done
# KR/CN ids (plan P3): a build that staged KR/CN lines (meta.krcn_lines has roles) must carry
# meta.krcn_ids, the library-born works and lines the next build's carry lookup reads -- without it
# that build cannot find them. Fail closed: an unreadable krcn_lines counts as staged.
KRCN_ROWS="$(sqlite3 "$ART" "SELECT COUNT(*) FROM meta, json_each(meta.value, '\$.roles') WHERE meta.key='krcn_lines'" 2>/dev/null)" \
  || KRCN_ROWS="unreadable"
if [ "$KRCN_ROWS" != "0" ] && [ -z "$(q krcn_ids)" ]; then
  echo
  echo "KRCN IDS: meta.krcn_lines has staged KR/CN lines ($KRCN_ROWS roles) but meta.krcn_ids is absent" >&2
  if [ "$ENFORCE" = "1" ]; then
    echo "refusing: meta.krcn_ids is absent -- the next build could not carry the library-born ids." >&2
    exit 1
  fi
fi

# Ids are a public contract: a build that did not carry them from the last published artifact
# (meta.carried_from absent) re-issued every integer and redirected nothing, and one that carried
# them from a STALE copy redirects against the wrong release. A real publish needs:
#   - meta.carried_from, and for a cold-start build ("cold-start") OPENTOME_COLD_START=1 here too;
#   - otherwise CARRY_SHA256 = the sha256 of the release this one replaces, equal to the
#     artifact's meta.carried_sha256. In CI the publish job passes the sha256 the live manifest names
#     at publish time (catalogue.yml "the live release": version.json is a publish's last upload, so a
#     publish that stopped half way can be run again); the build job's dry run passes the sha of the
#     carry it restored (build/carry.sha256). LOCAL RULE: a workstation publish sets it by hand from the
#     live release's version.json (`sha256`); without it publish.sh refuses, so a build carried
#     from a stale build/manga-metadata.sqlite can never replace the live one.
# Same shape as above: the dry run says what is wrong, only a real publish refuses.
CARRIED="$(q carried_from)"
CARRIED_SHA="$(q carried_sha256)"
COLD="${OPENTOME_COLD_START:-0}"
carry_refusal=""
if [ -z "$CARRIED" ]; then
  [ "$COLD" = "1" ] || carry_refusal="meta.carried_from is absent: this build did not carry ids from the published artifact (set OPENTOME_COLD_START=1 only for a deliberate cold start)."
elif [ "$CARRIED" = "cold-start" ]; then
  [ "$COLD" = "1" ] || carry_refusal="this is a cold-start build (meta.carried_from=cold-start): publishing it needs OPENTOME_COLD_START=1 at publish time too."
elif [ -z "${CARRY_SHA256:-}" ]; then
  carry_refusal="CARRY_SHA256 is unset: give the sha256 of the release this replaces (the live version.json's sha256; CI's publish job reads it there)."
elif [ "$CARRY_SHA256" != "$CARRIED_SHA" ]; then
  carry_refusal="this build carried ids from ${CARRIED} (sha256 ${CARRIED_SHA:-absent}), not from the release it would replace (sha256 $CARRY_SHA256) -- rebuild against the live release."
fi
echo "carried     ${CARRIED:-(none)}${CARRIED_SHA:+  sha256 $CARRIED_SHA}"
if [ -n "$carry_refusal" ]; then
  echo
  echo "ID CARRY: $carry_refusal" >&2
  if [ "$ENFORCE" = "1" ]; then
    echo "refusing: $carry_refusal" >&2
    exit 1
  fi
fi

# What "read" means (CLAUDE.md "Deploys"): the list of what this build changes, every column of every table
# against the release it replaces (export/change_list.py). The build job makes it and stores it beside the
# file, and export/fetch_build.py puts it back there. A publish finds that list, made from THIS file against
# the release it carried from (which the check above has just held to be the live one), or it refuses: the
# step that makes the list may fail without failing the build, and until 2026-12-08 the run's page then still
# showed the publish command. A cold-start build replaces nothing, so there is nothing to list.
# Same shape as above: the dry run says what is wrong, only a real publish refuses.
LIST="$(dirname "$ART")/change-list"
list_refusal=""
if [ -n "$CARRIED" ] && [ "$CARRIED" != "cold-start" ]; then
  if [ ! -s "$LIST.md" ] || [ ! -s "$LIST.tsv" ]; then
    list_refusal="no list of what this build changes ($LIST.md and $LIST.tsv, made by export/change_list.py in the build job): a build without it has not been read. Start a new build-only run and read its list."
  elif ! grep -qF "| new | \`$SHA\` |" "$LIST.md" || ! grep -qF "| old | \`$CARRIED_SHA\` |" "$LIST.md"; then
    list_refusal="the list beside this build was not made from this file (sha256 $SHA) against the release it replaces (sha256 ${CARRIED_SHA:-absent}): $LIST.md names other files."
  else
    echo "change list $LIST.tsv ($(($(wc -l < "$LIST.tsv") - 1)) differences from the release it replaces)"
  fi
fi
if [ -n "$list_refusal" ]; then
  echo
  echo "CHANGE LIST: $list_refusal" >&2
  if [ "$ENFORCE" = "1" ]; then
    echo "refusing: $list_refusal" >&2
    exit 1
  fi
fi

if [ "${REHEARSE:-0}" = "1" ]; then
  echo
  echo "REHEARSAL. Every check a publish makes passed. Nothing was uploaded."
  exit 0
fi
if [ "${PUBLISH:-0}" != "1" ]; then
  echo
  echo "DRY RUN. Nothing was uploaded. This publishes a dataset PUBLICLY:"
  echo "  - re-read docs/legal-position.md (free/non-commercial; attribution ships in meta)"
  echo "  - get Nick's explicit go-ahead"
  echo "  - then: PUBLISH=1 bash export/publish.sh"
  exit 0
fi

need_gh

# (a) The per-build release. A re-run for the same version must not fail: if
# the tag exists the assets are replaced, the release is not recreated.
ASSETS=("$ART" build/version.json)
[ -f build/anilist-resolve-report.tsv ] && ASSETS+=(build/anilist-resolve-report.tsv)
if gh release view "$VERSION" --repo "$REPO" >/dev/null 2>&1; then
  gh release upload "$VERSION" "${ASSETS[@]}" --repo "$REPO" --clobber
else
  gh release create "$VERSION" --repo "$REPO" --title "OpenTome $VERSION" \
    --notes "$(printf 'OpenTome %s: %s.\n\nLicence: %s' "$VERSION" "$COUNTS" "$(q licence)")" \
    "${ASSETS[@]}"
fi

# (b) Re-point the alias. The alias release is created once and never deleted.
gh release view "$TAG" --repo "$REPO" >/dev/null 2>&1 \
  || gh release create "$TAG" --repo "$REPO" --title "Metadata artifact" \
       --notes "Rolling release. version.json is the manifest Mangarr's updater polls."

# Upload the artifact FIRST: the manifest is the signal that a new version
# exists, so a client that polls between the two uploads must never see a
# manifest pointing at bytes that are not there yet.
gh release upload "$TAG" "$ART" --repo "$REPO" --clobber
gh release upload "$TAG" build/version.json --repo "$REPO" --clobber

echo
echo "PUBLISHED $VERSION -> $REPO (release $VERSION; alias $TAG re-pointed)"
echo "Mangarr picks it up within 24h, or immediately via Settings -> Metadata Source -> Check Now."
