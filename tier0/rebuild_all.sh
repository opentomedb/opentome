#!/bin/bash
# Full rebuild pipeline, in dependency order. Every stage is cache-backed, so a
# complete re-run costs minutes rather than hours and zero additional network.
#
#   0. unit tests      parser / collapse / resolve / dnb / carried ids / krcn -- a rebuild on a
#                      broken parser is worse than no rebuild
#   1. work identity   langlinks -> cross-language work classes  (MUST precede build)
#   2. corpus en+fr    Wikipedia volume-list templates
#   3. corpus de       wikitables, discovered via langlinks. Every table is filed as manga (no headings
#                      are read), so a Japanese ISBN the work's own light-novel / novel line already
#                      carries (stage 2) is not loaded as a manga row (tier0/de_tables.without_prose)
#   3b. official titles main-article + redirect names (the titles folders use)
#   3c. main articles  status / first / last / publishers / people / genres from the main
#   3d. relations      sequel / spin-off / adaptation from titles and shared main articles
#                      article's infobox (one request per work, cached)
#   3d2. wikidata names the item of each work's own English / French Wikipedia article: its German names
#                      and its creators' GND ids, as work claims (CC0) -- the second authority stage 3e links
#                      a German line by when no title of the catalogue reaches it. ~100 requests at >= 1.1 s
#                      on a cold cache, zero within 28 days; unreachable: the cache, a warning
#                      (tier0/wikidata_names.py)
#   3e. dnb            the German market from the Deutsche Nationalbibliothek (CC0): print
#                      manga / light novels of Japanese origin, ISBN-merged into the German
#                      Wikipedia lines, linked to works by title + author (high/medium ship,
#                      low/ambiguous -> build/dnb-review.tsv). ~390 SRU requests at >= 3 s
#                      on a cold cache (~20 min), zero on a warm one, ~62 a week with
#                      DNB_REFRESH_DAYS set (CI); DNB_OFFLINE=1 + DNB_UNREACHABLE=1 (CI, DNB
#                      down): the complete cache served, meta dnb:offline (tier0/build_dnb.py)
#   3f. krcn           Korean / Chinese print editions (docs/krcn-design.md): DNB spo=kor/chi (German),
#                      BnF publisher channels (French), Library of Congress DLC-created records (English;
#                      the canary first). Lines link to existing works, merge by ISBN, cluster across
#                      markets; works are created from a comic line in any market (novels alone:
#                      build/krcn-held.tsv; duplicate candidates: build/krcn-duplicates.tsv),
#                      ids adopted before 4c / 7b. Cold: DNB ~100, LoC ~110-160, BnF ~11 requests at >= 3 s;
#                      warm: 1 (the LoC canary); CI: LOC/BNF_REFRESH_DAYS=28 (tier0/build_krcn.py)
#   3g. release lists  English print volumes from two release lists, LNRelease and mangarelease (MIT), and Penguin Random House's
#                      title data service (key in PRH_API_KEY; without it the kept copy) (docs/release-lists-design.md):
#                      two raw files each a week (books.csv, info.csv), never a publisher's or a store's page. Only
#                      the rows a list read on a publisher's OWN site, for the publishers in the stage's table.
#                      A list line attaches to an English line the catalogue has by shared ISBNs; there it adds
#                      the volumes the line lacks, fills an empty ISBN or day, and claims its day and ISBN on the
#                      volumes it meets -- never against an article's or a correction's other day (recorded in
#                      list_member). No line and no work is made here. Unreachable: the kept copy, a warning;
#                      LISTS_OFFLINE=1: the kept copy only (tier0/release_lists.py)
#   3h. new series     Report only (docs/release-lists-design.md §10): the series 3g's sources have and the catalogue
#                      lacks, judged against every work (title, original title, makers), and the waiting list of
#                      those that pass (.cache/release-lists/waiting.json; updated after 8d, so a build that
#                      fails a gate counts for nothing). Writes build/new-series.tsv, nothing into
#                      the catalogue; a failure is a warning (tier0/new_series.py)
#   3i. Media Arts     Japan's Media Arts Database (docs/madb-design.md): one monthly file, asked for every second week, for the
#                      volumes that carry a Japanese comic line on and, at the end of 7b when the ISBNs are final, the page
#                      counts of Japanese volumes. No line, no work, no day. Unreachable: the kept copy, a warning; LISTS_OFFLINE=1: only that (tier0/madb.py)
#   4b. covers         ISBN-keyed cover URLs from the cached openBD /
#                      Open Library responses -- zero requests
#   4. enrichment      openBD (JP) / Open Library (EN, FR) / BnF (FR). The BnF record of a French volume's
#                      ISBN is also a witness: an ISBN it shows to be another book's is recorded
#                      (`isbn_refuted`, tier1/bnf_witness.py) and nothing is claimed through it
#                      So is Japan's registry (openBD) for a Japanese volume: an ISBN it titles as
#                      another catalogue work's book is recorded the same way and its date is not
#                      claimed for the row (tier1/registry_witness.py)
#   4b2. comic medium  a 'manga' line of a Korean / Chinese work (origin market KR -> manhwa, CN / TW ->
#                      manhua: the export's pick_origin, to_mangarr.origin_markets) is retagged in place; a
#                      line that becomes the same line as another (work, market, medium, name) folds into it
#                      and 7b redirects it; a library / corrected line or a pair of editions is reported,
#                      never folded (tier0/comic_medium.py). After 3f and the enrichment, before 4c / 5b
#   4c. merged works   a published work this build folded into another (a title fix can
#                      union two articles) must not leave the survivor two lines for one
#                      edition: its re-keyed lines that repeat one of the survivor's published
#                      lines (same market + medium, most ISBNs shared) merge into that line
#                      (tier0/carried_ids.py merge; the ids are redirected at 7b). AFTER the
#                      enrichment: openBD caches whole 80-ISBN batches of the sorted JP ISBNs,
#                      so a merge that drops one ISBN before it re-keys every later batch
#                      (measured: 363 of 755 batch URLs) -- a request burst, or dates lost offline
#   4c2. round C merges a continuation tail ("X (Tomes 31 à aujourd'hui)") or a duplicate section
#                      line ("X (Mangas)") folds into the work's own line when its volumes extend or
#                      repeat it (tier0/round_c_merge.py; meta roundc:merged; the carry's
#                      round_c_merges are re-applied by id; 7b redirects the retired ids)
#   5. clean           date_type, Jan-1 precision, malformed ISBNs
#   5b. corrections    hand-checked values (corrections/), applied after clean
#                      so clean cannot undo them and before resolve so the
#                      confidence layer reports them as manual_override
#   6a. registry, again for a row whose ISBN the registry refuted (stage 4): which OTHER ISBN its claims
#                      carry is the row's own book by the registry's record (`isbn_confirmed`; one
#                      small request, cached; stops the build if the registry does not answer). Before
#                      EACH resolve: the 6c merges bring a folded row's claims with them
#                      (tier1/registry_witness.py confirm)
#   6. resolve         claims -> values + confidence, written back onto the volume rows. Where precedence
#                      picks an ISBN a witness refuted for the row and the row carries one the registry
#                      confirmed (6a), that one is resolved; otherwise the refuted one stays, for 6b
#   6b. sanity         an ISBN a library record or the registry refuted (stage 4), an ISBN of another
#                      market's group, one ISBN on two volumes of a line, a year typo
#                      between its neighbours or on the newest numbered volume: held (row nulled, opentome claim,
#                      build/isbn-held.tsv and build/date-order.tsv); every other out-of-order date pair
#                      reported (tier2/sanity.py)
#   6c. duplicate lines the corrections round's merges, judged on the RESOLVED rows (a twin judged on raw
#                      first-article rows stayed apart over one article's typo): a sectioned twin of the own
#                      line (P), the same books under two names (D), pagination chunks (C); a dropped twin
#                      volume's claims move to the kept one, so resolve and sanity run again
#                      (tier0/round_c_merge.py --resolved; 4c2 keeps the name-driven T / W2 kinds)
#   7. audit           report remaining defects -- EXITS NON-ZERO on any defect
#   7b. redirects      every id of the carried (last published) artifact this build no longer
#                      has -> id_redirect to its successor, any market, work / line / volume
#                      (tier0/carried_ids.py; docs/carried-ids.md); the export collapses chains
#                      and 8c fails on any carried id left without a present target
#   7c. held volumes   what the French national library holds of the set of each French line the export
#                      would call stalled (its list stops short of the original and nothing on it is dated
#                      in two years): volumes held past the line's last listed one mean the list is
#                      behind the edition, and the export calls the line stalled only if the edition read
#                      that far still is (export/line_status.py held_extent: one that went on and stopped
#                      again). The candidates come from a dry run of the exporter itself, the set from
#                      the library's records of the line's own ISBNs (stage 4's cached answers), its volumes
#                      from one request a set (bib.ens2bib; whole sets cached, BNF_REFRESH_DAYS). ~70
#                      requests at >= 3 s on a cold cache (~4 min), zero on a warm one. No answer: the line
#                      keeps its label; a library whose failure leaves a line with no answer at all marks
#                      the build (meta bnf:degraded, never published); a set that could not be refreshed
#                      keeps its earlier answer, and that, like a failure that is one set's own, marks
#                      nothing. On the final database, after the audit: the claim is the library's, under
#                      its licence (tier1/bnf_held.py)
#   8. export          Mangarr-shaped artifact (+ curated aliases, + id carry)
#   8a. anilist ids   series.anilist_id for English lines, for the KR/CN works without an English
#                      comic line (export/resolve_anilist.py, cached; build/krcn-anilist-bindings.tsv) and for
#                      the Japanese main lines with no English line in their family, by native title
#                      (the JP binding, build/jp-anilist-bindings.tsv; 2026-11-13), then
#                      corrections/anilist.json's hand-checked ids over the resolver's pick, then the
#                      AniList-id collisions of works created in this build (build/krcn-duplicates.tsv), then
#                      the work's id onto its NULL lines by name or main line (--spread,
#                      build/anilist-spread.tsv; 2026-11-13), then
#                      Wikidata's AniList manga ID (P8731) for the works still without an id on any line, on
#                      their NULL main lines that pass the strict check (export/wikidata_anilist.py,
#                      build/wikidata-anilist.tsv, meta anilist_wikidata; 2026-12-06), then
#                      series.mal_id, AniList's idMal beside every anilist_id (--mal-ids, cached per id;
#                      2026-11-28), then
#                      the DISPLAY-ONLY fallback (display_anilist_id -- never a binding) for lines
#                      still NULL, then build/anilist-covers.json for the final ids (pinned and
#                      display ids included)
#   8c. contract       export/test_artifact.py on the new artifact, plus the German (DNB)
#                      rules that need the catalogue's provenance (cc0, dates, linker fixture)
#   8d. measure gate   replay Mangarr's series pick over the committed library snapshot
#                      (export/fixtures/library.json) -- EXITS NON-ZERO on a coverage
#                      failure (an owned volume the picked line lacks); then the German
#                      floors (lines, volumes, date / page coverage, link rate, same ids on
#                      reload); log in build/measure.log
#
# The catalogue is built into a FRESH database and renamed over the old one at
# the end. Building on top of the existing file skipped every article already
# marked done, so a parser fix changed nothing and the run still printed
# REBUILD COMPLETE -- the exact silent-success failure this pipeline exists to
# avoid. Set KEEP_DB=1 to resume an interrupted first build instead.
set -euo pipefail
# NEVER suppress stderr in this pipeline. An earlier run redirected enrichment
# output to /dev/null; the scripts failed on relative paths, wrote zero claims,
# and the pipeline reported success. auto-acceptable silently fell 24% -> 3.5%
# and nothing surfaced it except a later audit. Failures must be loud.
cd "$(dirname "$0")/.."
mkdir -p build
FINAL="${1:-$PWD/build/opentome.db}"
if [ "${KEEP_DB:-0}" = "1" ]; then
  DB="$FINAL"
else
  DB="$FINAL.building"
  rm -f "$DB"
fi
ART="$PWD/build/manga-metadata.sqlite"
# Two different "previous" artifacts, never confused:
#   ID_CARRY      -- the last OpenTome export; its integer series ids are a
#                    consumer-facing contract and are carried forward. Automatic.
#   PREV_ARTIFACT -- a HAND-CURATED artifact whose aliases are worth keeping
#                    (the library's own folder-name bridges). Explicit only:
#                    merging a previous OpenTome export's aliases re-imports
#                    whatever alias fan-out that export had.
ID_CARRY=""
if [ -f "$ART" ]; then ID_CARRY="$ART"; fi
# No carry = every id assigned cold: integers re-issued, nothing redirected. In CI (OPENTOME_CI=1,
# set by catalogue.yml, or CI=true) that fails the build -- a missed download must never ship.
# OPENTOME_COLD_START=1 is the one deliberate exception: the very first build, or a rebuild after
# the published artifact itself was lost (docs/carried-ids.md).
if [ -z "$ID_CARRY" ]; then
  if { [ "${OPENTOME_CI:-0}" = "1" ] || [ "${CI:-}" = "true" ]; } && [ "${OPENTOME_COLD_START:-0}" != "1" ]; then
    echo "FAILED: no carried artifact at $ART -- CI must start from the last published artifact" >&2
    echo "(set OPENTOME_COLD_START=1 only for a deliberate cold start)" >&2
    exit 1
  fi
  echo "   WARNING: no carried artifact at $ART -- cold id assignment, nothing redirected"
fi
PREV="${PREV_ARTIFACT:-}"

# A suite's output goes to a temp file and is printed only when it fails -- quiet when green,
# the whole reason when not (f182bbb made a failure stop the build; this makes it say why).
suite() {
  local name="$1" file="$2" log
  log="$(mktemp)"
  if python3 "$file" >"$log" 2>&1; then
    echo "   $name ok"
  else
    cat "$log"
    echo "   $name FAILED ($file)"
    rm -f "$log"
    exit 1
  fi
  rm -f "$log"
}
echo "== 0. unit tests =="
suite parser      tier0/test_parser.py
suite "corpus de" tier0/test_corpus_de.py
suite load        schema/test_load.py
suite resolve     tier2/test_resolve.py
suite sanity      tier2/test_sanity.py
suite anilist     export/test_resolve_anilist.py
suite "anilist recorded" export/private/test_resolve_anilist_recorded.py
suite measure     export/test_measure_fixture.py
suite line_status export/test_line_status.py
suite to_mangarr  export/test_to_mangarr.py
suite "value sources" export/test_value_sources.py
suite "wikidata anilist" export/test_wikidata_anilist.py
suite "display names" export/test_display_names.py
suite dnb         tier0/test_dnb.py
suite "carried ids" tier0/test_carried_ids.py
suite "cover uploads" tier1/test_cover_uploads.py
suite "bnf witness" tier1/test_bnf_witness.py
suite "bnf held"  tier1/test_bnf_held.py
suite "registry titles" tier1/test_registry_titles.py
suite "registry store" tier1/test_registry_store.py
suite "registry witness" tier1/test_registry_witness.py
suite "comic medium" tier0/test_comic_medium.py
suite krcn        tier0/test_krcn.py
suite "release lists" tier0/test_release_lists.py
suite "title data service" tier0/test_prh_titles.py
suite "new series" tier0/test_new_series.py
suite "Media Arts Database" tier0/test_madb.py
suite "round C merge" tier0/test_round_c_merge.py
suite "cross-work duplicates" tier0/test_cross_work.py
suite "work identity" tier0/test_work_identity.py
suite "wiki refresh" tier0/test_wiki_refresh.py
suite audit       tier2/test_audit.py
suite "wikidata names" tier0/test_wikidata_names.py
suite "publish notice" export/test_notice.py
suite "fetch build" export/test_fetch_build.py
suite "publish script" export/test_publish.py
suite "catalogue workflow" export/test_catalogue_workflow.py
suite "change list" export/test_change_list.py
echo "== 0b. wikipedia refresh =="; python3 tier0/wiki_refresh.py
echo "== 1. work identity ==";     python3 tier0/work_identity.py ${ID_CARRY:+"$ID_CARRY"}
echo "== 2. corpus en+fr ==";      python3 tier0/build_corpus.py "$DB"
echo "== 3. corpus de ==";         python3 tier0/build_corpus_de.py "$DB"
echo "== 3b. official titles ==";  python3 tier0/main_titles.py "$DB"
echo "== 3c. main articles ==";     python3 tier0/main_articles.py "$DB"
echo "== 3d. relations ==";         python3 tier0/relations.py "$DB"
echo "== 3d2. wikidata names ==";   python3 tier0/wikidata_names.py "$DB"
rm -f build/sources-complete.marker         # the CI cache-save marker (catalogue.yml): never a stale one from an earlier run
echo "== 3e. dnb (German market) =="; python3 tier0/build_dnb.py "$DB" "$ID_CARRY"
echo "== 3f. krcn (Korean / Chinese editions) =="; python3 tier0/build_krcn.py "$DB" "$ID_CARRY"
touch build/sources-complete.marker        # every DNB / LoC / BnF set is enumerated and cached whole: CI may save .cache
echo "== 3g. release lists (English print volumes) =="; python3 tier0/release_lists.py "$DB"
rm -f build/new-series-waiting.json         # an earlier run's, never this build's
echo "== 3h. new series (report only) =="; python3 tier0/new_series.py "$DB" || echo "::warning::stage 3h failed: this build judged no new series (it adds none either way)"
echo "== 3i. Media Arts Database (Japanese volumes) =="; python3 tier0/madb.py "$DB" "$ID_CARRY"
echo "== 4. enrichment ==";        python3 tier1/enrich.py "$DB"
                                   # `both` already runs EN Open Library, FR Open Library
                                   # AND BnF. A second `olfr` line re-queried every French
                                   # ISBN that had no record the first time -- 292 needless
                                   # batches against a source we are asked to be polite to,
                                   # for 4 records and 0 claims (rebuild2.log).
                                   python3 tier1/enrich_more.py "$DB" both
echo "== 4a2. cover uploads (Open Library) =="; python3 tier1/cover_uploads.py "$DB"
echo "== 4b. covers ==";           python3 tier1/covers.py "$DB"
echo "== 4b2. comic medium (KR/CN) =="; python3 tier0/comic_medium.py "$DB"
echo "== 4c. merged works ==";     python3 tier0/carried_ids.py merge "$DB" "$ID_CARRY"
echo "== 4c2. round C merges =="; python3 tier0/round_c_merge.py "$DB" "$ID_CARRY" --names
echo "== 5. clean ==";             python3 tier2/clean.py "$DB"
echo "== 5b. corrections ==";      python3 tier2/corrections.py "$DB"
echo "== 6a. registry: the other ISBN of a refuted row =="; python3 tier1/registry_witness.py "$DB"
echo "== 6. resolve ==";           python3 tier2/resolve.py "$DB"
echo "== 6b. sanity ==";           python3 tier2/sanity.py "$DB" build
echo "== 6c. duplicate-line merges =="; python3 tier0/round_c_merge.py "$DB" "$ID_CARRY" --resolved
echo "== 6a. registry (again) =="; python3 tier1/registry_witness.py "$DB"
echo "== 6. resolve (again) ==";   python3 tier2/resolve.py "$DB"
echo "== 6b. sanity (again) ==";   python3 tier2/sanity.py "$DB" build
echo "== 7. audit ==";             python3 tier2/audit.py "$DB"
echo "== 7b. redirects ==";        python3 tier0/carried_ids.py redirect "$DB" "$ID_CARRY"
                                   python3 tier2/resolve.py "$DB" --dates   # 7b moved claims: a projected date never outranks a real on
                                   python3 tier2/sanity.py "$DB" build      # 6b again: the moved rows read the same rulese
echo "== 7b2. Media Arts Database (Japanese page counts) =="; python3 tier0/madb.py "$DB" --pages   # by the ISBNs as they ship
if [ "$DB" != "$FINAL" ]; then
  mv -f "$DB" "$FINAL"
  echo "   catalogue -> $FINAL"
fi
echo "== 7c. held volumes (French national library) =="; python3 tier1/bnf_held.py "$FINAL" "$ID_CARRY"
echo "== 8. export ==";            python3 export/to_mangarr.py "$FINAL" "$ART.new" "$ID_CARRY"
echo "== 8a. anilist ids ==";      python3 export/resolve_anilist.py "$ART.new" ${ID_CARRY:+--carry "$ID_CARRY"}
                                   python3 tier2/corrections.py --anilist "$ART.new"
                                   python3 export/resolve_anilist.py "$ART.new" --krcn-duplicates
                                   python3 export/resolve_anilist.py "$ART.new" --spread
                                   python3 export/wikidata_anilist.py "$ART.new" "$FINAL" ${ID_CARRY:+--carry "$ID_CARRY"}
                                   python3 export/resolve_anilist.py "$ART.new" --mal-ids
                                   python3 export/resolve_anilist.py "$ART.new" --display
                                   python3 export/resolve_anilist.py "$ART.new" --covers-only
# Carry curated aliases forward from the previous artifact. Measured: this is
# what takes the export from matching FEWER of the live library's series than
# the artifact it replaces (31/41) to more (38/41).
if [ -n "$PREV" ] && [ -f "$PREV" ]; then
  echo "== 8b. merge curated aliases =="
  python3 export/merge_aliases.py "$ART.new" "$PREV"
fi
echo "== 8c. artifact contract tests =="
python3 export/test_artifact.py "$ART.new" "$FINAL" "$ID_CARRY"
# 8c2. The audited lines (a real library's AniList audit; private, unpacked by CI) replayed on the NEW
# artifact: the stage-0 run reads the carry, so a pick that moves in THIS build would only fail the
# next one (2026-11-28: opentome-2026-11-28 shipped Truth of Zero bound to the Sanctuary arc's id).
if [ -f export/private/test_resolve_anilist_recorded.py ]; then
  echo "== 8c2. audited lines on the new artifact =="
  OPENTOME_ART="$ART.new" suite "anilist recorded (new artifact)" export/private/test_resolve_anilist_recorded.py
fi
# 8d measures the NEW artifact before it replaces the old one, like 8c: a failed
# gate leaves the last good artifact in place.
echo "== 8d. measure gate =="
# The library fixture is private (a real collection): it is not in git. Locally it is the
# ignored file below; CI writes it from the OPENTOME_LIBRARY_JSON secret. Its per-series
# report goes to build/measure-library.log, which is never uploaded or printed.
LIBRARY_FIXTURE="${LIBRARY_FIXTURE:-export/fixtures/library.json}"
[ -s "$LIBRARY_FIXTURE" ] || { echo "measure gate: library fixture $LIBRARY_FIXTURE missing (CI: secret OPENTOME_LIBRARY_JSON)" >&2; exit 1; }
python3 export/measure_library.py "$ART.new" "$LIBRARY_FIXTURE" --catalogue="$FINAL" --carry="$ID_CARRY" --private-log=build/measure-library.log | tee build/measure.log
mv -f "$ART.new" "$ART"
echo "   artifact -> $ART"
# every gate passed: this build counts for the series that wait (3h)
python3 tier0/new_series.py --passed || echo "::warning::the waiting list of new series was not updated"

# Explicit terminal marker. `set -e` aborts on failure, but a caller that pipes
# this to `tail` sees the pipeline's exit code, not the script's -- a stage
# crashed once and the run still reported success. If you do not see the line
# below, the rebuild did NOT complete, whatever the exit code says.
echo
echo "REBUILD COMPLETE -- all stages finished"
