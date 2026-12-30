# Schema v1 — design notes

Every table traces to an empirical finding in `step0-findings.md`
or `tier1-crossverify.md` (or an early private smoke test). Nothing here is speculative.

## The four decisions that matter

### 1. IDs are a public contract
Opaque, prefixed (`w_`, `rl_`, `v_`, `ch_`), never reused, never re-keyed. Merges write
`id_redirect`; retired ids resolve forever and never 404. **This is the commercial moat** —
IMDb and TheTVDB are defensible because of their identifiers, not their bytes. Once
Mangarr or Kavita stores one, churn breaks every consumer simultaneously.

Ids are *derived* from a stable natural key by hash so loads are idempotent, but they are
stored opaquely and never parsed. Verified: re-running the loader against a populated DB
produced 116 volumes before and after.

### 2. `release_line` is the unit of volume numbering
Independence is **forced by the data**, not chosen: Re:Zero *Chapter 3* vol 1 and
*Chapter 4* vol 1 are both volume 1. Merging lines corrupts numbering — the only large
errors in cross-verification were flattened franchises (SAO "v6" was actually
*Progressive 3 (light novel)*).

`medium` is open-ended TEXT, not an enum. Solo Leveling in the reference library is
already manhwa, so a fixed manga/light-novel pair is under-general on day one. Consumer
preference ("I only want manga") shapes **queries**, never storage.

### 3. Dates carry three qualifiers
`release_date` + `_precision` + `_type`. Finding: 49 of 50 cross-source disagreements
were exact multiples of seven days, 45 in the same direction — two sources answering
different questions (publication vs retail on-sale), not one being wrong. A bare date
silently mixes them.

### 4. `claim` / `resolution` split — provenance per field
`claim` stores **every** source's assertion; `resolution` records which won, with a
confidence and a basis. Disagreement is preserved rather than discarded, because the
disagreement *is* the confidence signal.

Commercially this is the load-bearing table. `licence` per claim drives the
`clean_claim` view — the subset filtered to unencumbered provenance. Google Books and
MangaDex forbid database-building outright, so anything sourced from them can never
enter a paid product. **Per-field provenance is cheap now and unrecoverable later.**

## One primitive, three problems

`composition` expresses all of these with one relation:

- an omnibus contains volumes `[1,2,3]`
- a French volume contains Japanese volumes `[1,2]`
- any volume contains chapters `[1..7]`

## Verified end-to-end

Loaded Chainsaw Man (en) and Attack on Titan (fr) — 4 release lines, 116 volumes,
228 claims:

**Retracted:** the *Commercially clean claims* row in this table was later found to be
circular (the `licence` labels it counted were assigned without reading the sources'
terms) — see `docs/legal-position.md`; the verified position is in `LICENSE-DATA.md`.

| Check | Result |
|---|---|
| Consumer filter (`medium=manga`, by market) | ✅ |
| Cross-market join JP↔FR, day precision both sides | ✅ vol 1 JP `2010-03-17` → FR `2013-06-26` |
| Chapter composition | ✅ `[1–7]`, `[8–16]`, `[17–25]` contiguous |
| Idempotent reload | ✅ 116 → 116 |
| **Commercially clean claims** | **✅ 100%** (136 `facts_only`, 92 `open`, 0 restricted) |

*(Written before the retraction above — kept as the record of the smoke test's reasoning.)* That last row was a direct consequence of dropping Google Books: with Wikipedia used as a
**citation index** rather than a data source — every date attributed to the publisher URL
the article itself cites — 40% of claims resolve to `publisher` provenance and *nothing*
is restricted.

## Language support is data, not code

`DIALECTS` in `tier0/wikipedia_volumes.py` maps per-wiki template and field names:

| | en | fr |
|---|---|---|
| template | `{{Graphic novel list}}` | `{{TomeBD}}` |
| volume | `VolumeNumber` | `volume` |
| JP date / ISBN | `RelDate` / `ISBN` | `sortie_1` / `isbn_1` |
| local date / ISBN | `LicensedRelDate` / `LicensedISBN` | `sortie_2` / `isbn_2` |
| chapters | `ChapterListCol*` | `chapitre` |

German is **not** a dialect — de.wikipedia uses wikitables (9 tables, 138 rows,
`{{DatumZelle}}`), so it needs a separate table extractor.

## Correction to an earlier assumption

The plan predicted French would diverge structurally from Japanese volume splits. For
Attack on Titan it does **not** — French tracks Japanese 1:1. The divergent market for
this title is **German**, whose Carlsen omnibus editions run 450–472pp against ~190pp
elsewhere. Cross-market divergence is real, but it is per-title and per-market, not a
property of French.

## 2026-09-21 — volume titles, per-line status, orig_series_id

`volumes.title` is the Wikipedia row title (number-only titles, e.g. "Volume 3", are
dropped rather than exported as if they said something).

`series.status` is now per LINE, not per work, for a licensed market: `completed` |
`ongoing` | `stalled` | `NULL`. The rule lives in `export/line_status.py` — a line is
`stalled` when it is at least two volumes behind its origin-market counterpart and
nothing has shipped in 24 months while the origin kept going. A line that is NOT the
work's main line (an arc, a side story) and has reached its origin's top volume, with
neither market shipping for 24 months, is `completed` even while the work itself is
`ongoing` — a finished arc of a running series. A main line in the same position keeps
the work's status (a hiatus is still `ongoing`). Origin-market and omnibus lines take the
work's own status as before; `release_line.status` in the pipeline DB is not consulted
for a licensed line with a resolved origin (it is the column a future corrections-only
`cancelled` would use).

**Main line per (work, market, medium)** (`export/to_mangarr.py`): the line named after the work,
else the biggest, else -- since 2026-11-26 -- the one whose first dated volume SHIPPED earliest
(a date no later than today: DNB's announced months, "2026-12", are not shipping dates, so an
announced-only line never takes the slot from an undated one); only then the id. The id used to
break the tie, which made Kei Toume's 2018 "Kurogane Kai" the Japanese main line over the 1996 run
once the mis-filed line was split away. Measured on the catalogue: 85 groups tie on name and size,
the date changes 29 picks, every one toward the earlier edition (the original run over its reissue
or sequel, "Volume 1" over "Volume 7", "Première" over "Seconde édition"). A line the display plan
writes in another medium (rule M, "(Roman)") is no candidate while its pipeline group has a line
it keeps: the slot would sit on a line consumers see in another library and the written group
would have no main (Kabaneri of the Iron Fortress). The contract (E1, E3) allows a carried main
line to lose the slot -- and a licensed line's origin to follow -- to a carried sibling that
shipped earlier, and still refuses a loss to a later or undated one.

**The French main article** (`tier0/main_articles.py parse_main_fr`, 2026-11-26): a work whose
only main article is French (407 works) had no author, publisher, dates or demographic -- stage 3c
read the English infobox only. Its French infobox (/Livre + /Entête) now gives the same facts; and
for every work with a French article, `éditeur_francophone` becomes the French lines' publisher
(1,470 French lines had none: the English infobox never names it). The English infobox still wins
where both exist.

`series.orig_series_id` is the origin counterpart line's id for a licensed line — the
same-work, same-medium line the status rule and a cross-market join compare against.

A consumer that maps `status` to its own enum must treat `stalled` as neither
`completed` nor `ongoing`. Mangarr's `MapGcdStatus` does not recognize it yet and falls
back to AniList, which is safe but loses the signal.

## 2026-09-24 — display_anilist_id / display_anilist_via (display only)

Two additive `series` columns (Mangarr selects named columns, so an older Mangarr never
sees them):

- `display_anilist_id INTEGER` — an AniList id to take a **cover / synopsis** from, for an
  English line the resolver left with `anilist_id` NULL. It is **never a binding**: set only
  where `anilist_id IS NULL`, never copied into `anilist_id`, never a source of aliases. A
  consumer must not present it as the line's AniList id (the site links only `anilist_id`).
- `display_anilist_via TEXT` — how it was found:
  - `parent`: the line's name cut at its first ` (`, `: `, ` - ` or ` / ` key-equals the name
    of a **bound** English line of the **same work** (`tome_work_id`, any medium) — that
    line's `anilist_id` (`Re:Zero (Truth of Zero)` → the bound `Re:Zero`). Never across works,
    never when the same-work bound lines of that name carry different ids.
  - `medium`: a `novel` / `light_novel` line whose own (`format: NOVEL`) AniList page has no
    title-equal candidate at all, but whose manga-family page for the same name gives the
    resolver's `pick()` a candidate — AniList lists the adaptation, not the novel (Otherside
    Picnic, Bungo Stray Dogs).

Both columns are NULL or both set. `export/test_artifact.py` asserts: display ids only on
English lines with a NULL `anilist_id`; `via` in {`parent`, `medium`}; `medium` only on novel
mediums; every `parent` id is the unambiguous `anilist_id` of its same-work parent line.
Written by `export/resolve_anilist.py --display` in stage 8a, after `corrections/anilist.json`'s
pins and before `--covers-only`, which fills `build/anilist-covers.json` for display ids too.

## 2026-11-13 — `anilist_id` on every line of the work (the spread)

`series.anilist_id` on a non-English line is the **work's binding for that family** (comic =
manga / manhwa / manhua; novel = novel / light_novel; an artbook line is its own family and
carries none), carried from an English line of the same work by `export/resolve_anilist.py
--spread` in stage 8a, after the pins and before the display fallback — or, for a KR/CN work
with no English comic line, the lift's id over the work's main comic lines (2026-10-01). It
means exactly what it means on the English line: the AniList entry for this work in this
family. A consumer may read it from any line of the work; it is never a display id.

Two rules, no network, run in passes until a pass writes nothing (a line one pass binds is a
donor for the next: a same-named edition of a main line follows it; a second run writes
nothing): **name** — the same-work, same-family lines with an id whose name key-equals the
line's carry one distinct id; else **main** — the line is its market's sole main line in the
family, the family holds exactly one id, and a main line carries it. A family
that holds an arc's id beside the main's decides nothing (a market's main line can itself
be an arc: Higurashi), a family whose only bound line is an arc decides nothing (Pokémon
Adventures), a market with two main lines in one family gets nothing by the main rule (Solo
Leveling's French web novel is tagged manga beside the manhwa), an English line takes an id
only from an English line, and an unbind pin on a line stops the spread for it. Measured on
`opentome-2026-11-13`: 4,692 lines gained an id (4,225 by name, 467 by main line: ja 2,850,
de 1,111, fr 702, ko 27, zh 2); 2,074 of the 2,587 works with any id carry it on every line;
712 non-main lines in one-id families stayed NULL (editions named with their edition).
`build/anilist-spread.tsv` (uploaded with the CI artifact) lists every line written with its
donor; the build log prints both counts.

Mangarr is unchanged: `FindSeriesByAnilistId` already orders the rows that carry an id by
English first, then `is_main`, so the English line keeps winning a by-id lookup; a German or
French line with an id now binds by id where `CatalogueHint` used to fall back to a title
search. `export/test_artifact.py` asserts "non-EN line whose anilist_id is not its work's"
= 0: every non-English id is carried by an English line of the same work and family, or is
the lift's one id over the work's main lines, or is pinned.

## 2026-11-28 — `series.mal_id` (AniList's `idMal`, following `anilist_id`)

`series.mal_id INTEGER` is the MyAnimeList id of the AniList entry in `anilist_id`, on every
line that carries one (bound, pinned, lifted or spread): AniList publishes its own
cross-reference as `idMal`, and the catalogue stores it beside the id it already stores, so a
consumer keyed on MyAnimeList (the Komga / Kavita metadata plugins, the Mihon trackers,
MangaUpdates) gets a second handle on the work without a lookup of its own. It is **not a
binding of its own**: it is set exactly where `anilist_id` is set and means what AniList's
`idMal` means; NULL where AniList names no MyAnimeList entry (AniList-only entries: light-novel
parts, new titles), cleared when a line loses its `anilist_id`; `display_anilist_id` never gets
one (display only). Stage 8a fills it after the spread and before the display fallback
(`export/resolve_anilist.py --mal-ids`, `mal_ids()`): one `id_in` lookup per distinct AniList
id, 50 per request, cached per id under `.cache/anilist/` (the entries without one too), so a
rebuild asks AniList only about ids it has not seen. Measured on `opentome-2026-11-28`: 5,074
distinct AniList ids, 4,941 with a MyAnimeList id (97 %), 10,184 of the 10,355 lines with an
`anilist_id`; 102 requests, 3.5 min, once.

`volumes.cover_url` (same day): an Open Library cover is carried at its original upload size,
`covers.openlibrary.org/b/id/<id>.jpg`, instead of the `-L` variant (500 px tall at most; the
original is never smaller and was 600 px or wider for half of a real library's sample). A
consumer that cached the `-L` URL sees a new URL and re-downloads on its next refresh. The
contract refuses a `-S`/`-M`/`-L` Open Library URL in the artifact.

`export/test_artifact.py` asserts: no `mal_id` on a line without an `anilist_id`; one `mal_id`
per `anilist_id`; and the column is not empty while `anilist_id` is set (the stage ran). Mangarr
is unchanged: its reader names its columns, so an extra one is ignored (`mangaupdates_id` and
`mangadex_id`, both NULL on every row, keep their places).

## 2026-09-24 — the German market from DNB: `projected` dates, `volumes.release_date_type`

`volume.release_date_type` gains **`projected`**: a planned publication month (MARC `263`,
`YYYYMM`) from a DNB announcement record -- a book announced but not yet deposited. It is
always month precision, it is only used for a volume that has no published / on-sale date
from any source, and an announcement whose year is after the current year produces no
volume at all (2027-2030 placeholders are often cancellations). DNB's deposited records give
`published` at year precision (the `008` year). See `docs/dnb-design.md`.

The artifact's `volumes` table gains **`release_date_type TEXT`** (additive; Mangarr selects
named columns): the milestone `release_date_raw` states -- `published`, `on_sale`,
`projected`, `unknown` -- and NULL exactly when the volume is undated. Without it a
projected month would ship indistinguishable from a published one.

Claims: a DNB published year is `field='release_date'`; a projected month is its own field,
`projected_date` (the claim key is `(entity, entity_id, field, source)`, and one DNB volume
can carry both kinds of record). In `tier2/resolve.py` a bare-year claim never beats a finer
claim it disagrees with, whatever the source precedence says -- a late-December release is
catalogued by DNB under the next year.

Pipeline staging tables, written by `tier0/build_dnb.py` and never exported: `dnb_line`
(every DNB line, exported or not: its key, the `rl_` id it is or would be, the linker's tier
and work, its role -- merged / sibling / linked / review / unlinked / absorbed -- and, for
lines that share ISBNs with a German Wikipedia line, that line's work as ground truth) and
`dnb_member` (every DNB volume record kept: its line, number, ISBN, the volume it reached and
its fate). The contract test and the measure gate read them.

## 2026-11-13 — Japanese main lines bound by native title (the JP binding)

`series.anilist_id` on a Japanese `is_main` line of a family (comic / novel) whose work has no English line
in that family is the resolver's **own binding** (`export/resolve_anilist.py resolve_jp()`, stage 8a, after the
English lines and the KR/CN lift, before the pins and the spread), not a copy. The line's name, its native
title (`local_name`; not one the export took from the work's infobox, meta `local_name_from_infobox`,
2026-12-08: that is a name to show), its official aliases, then up to three aliases are searched under AniList's
`countryOfOrigin: "JP"` in the cache families `jp-manga` / `jp-novel` (the family's format) and ranked by exact
title equality only (the KR/CN strict mode: no substring or ceiling tier, the 4x volume ceiling for every
term), then a year guard (the candidate's start year within 3 of `year_began` when both are known) and a
collision guard (an id any line of the artifact already carries, or two Japanese lines picking one id, binds
nothing and is reported). The same meaning as on an English line; the spread copies it to the work's other
lines (same-named editions by name, the German and French main lines by the main rule). Every considered line
is in `build/jp-anilist-bindings.tsv` (bound: id, title, tier, term; collision: the other work or line;
unresolved: the rejections). A wrong binding is pinned on the Japanese line (`corrections/anilist.json`, an id
or `null`). In code and docs this is "the JP binding"; "round C" is the line-names round (`docs/round-c.md`).

Measured on the spread build of `opentome-2026-11-13` (2026-11-13): 2,580 lines considered, 2,021 bound
(manga 1,770, light novel 231, novel 19, manhwa 1; 1,668 by primary title, 347 by synonym, 6 by article; by
term: name 1,497, native 458, official 19, alias 47), 18 collisions (12 of them works the catalogue holds
twice, French-sourced doubles of English-sourced works), 541 unresolved (volume-count disagreements 392, no
equal title on any page 377, year 159, one-shots 138). Japanese lines with an id: 2,850 -> 4,871.

Contract: the info line `JP main lines bound with no English line in their family`; the rule "non-EN line whose
anilist_id is not its work's" admits the binding (no English line of the family, the family's bound main
lines share the id). Mangarr: no change -- `FindSeriesByAnilistId` finds the Japanese line by id, no English
line competes; `CatalogueHint` for a Japanese, German or French title of such a work binds by id.

## 2026-11-23 — one claim per article (`claim.via`), the resolution on the row, page counts (the corrections round)

`claim` gains `via TEXT NOT NULL DEFAULT ''` in its key: the wiki (`en`, `fr`, `de`, `ja`) a Wikipedia-derived claim
(`wikipedia`, `publisher`) was read from, `''` for every other source. Finding: a Japanese volume is read from the
English article's original slot and the French article's; one key per source kept only the last article's value
as a claim while `schema/load.py`'s `INSERT OR IGNORE` kept the first article's on the volume row, and the export
read the row for `release_date` and `isbn13` -- 12,366 Japanese, 478 English and 141 French dates in
opentome-2026-11-13 differed from their resolution (Moonlight Act vol 12: row 2010-01-18, claim 2011-01-18, openBD
2011-01, artifact 2010-01-18). Now every article's value is a claim; `tier2/resolve.py` ranks by source precedence,
then the value more claims of that rank carry, then the article (`en`, `ja`, `fr`, `de`: measured against openBD on
1,702 disagreeing Japanese volumes, the English article agreed 1,138 times, the French 563). Dates: a LONE day no
coarse month backs, while a month of another source sits two months or more away, loses to the month
(`coarse_outranks`; 1,214 volumes: a year typo in one article, Ocha Nigosu vol 2); two claims agreeing on a day
win over a disagreeing month (`day_majority`; 2,636 volumes: openBD's month is a reprint, Dragon Ball vol 1
1985-09-10 against 1992-11, or the colophon); a lone day the next-door month disagrees with stands
(`adjacent_month`; 6,388 volumes, 6,191 of them the day just BEFORE openBD's month -- openBD carries the
colophon month, which follows the sale date, so the old precedence had exported those a month late). Only a
day next to the month stands: a second day months away is the typo the month refutes (2026-12-07: Isekai Cheat
Magician vol 3, the French article's 2014-09-29 beside openBD's 2014-10, where the English article's 2014-04-29 used to
win on article order; 12 volumes) -- unless the line's own order says otherwise: the near day is earlier than the
day-dated volume before it or later than the one after, and the set-aside day is not (`line_order`; Peace Maker
Kurogane vol 4, where openBD's 2003-03 and the French article's 2003-02-02 are both a year early, volumes 3 and 5
are 2003-07-10 and 2005-03-10, and the national library's record of the ISBN says 2004.3); two sources' day
dates a year or more apart and week-aligned are an edition and its reissue, the earlier is the first printing
(`first_printing`; 69 volumes: Given vol 1, the list's 2026-11-10 against Open Library's 2020-02-11).
Resolve writes `release_date` (with its precision) and `isbn13` back onto the volume row; the artifact's
`release_date` column stays day-only, a month or year travels in `release_date_raw` with its precision. A cited publisher page
whose address carries an ISBN-13 is the `publisher` claim's value; the cell's stays `wikipedia`'s.

Stage 6b (`tier2/sanity.py`) then holds, with an `opentome` claim (`isbn_held`, `date_held`) and a report
(`build/isbn-held.tsv`, `build/date-order.tsv`): an ISBN of another market's registration group, the same ISBN on a
second volume of a line (the lowest number keeps it), a day date earlier than both its neighbours whose plus-one-year
value falls back between them, and (2026-12-07) the newest numbered volume's day date when it is more than a month
earlier than the numbered volume before it, that volume is already out, and a year on is still to come -- a volume
announced for next January and typed with this year; the hold lasts while that is so. It is not made when an earlier
pair of the line is out of order or another of its dates is held (a line numbered against its release order), nor
when a library record or a correction dates the volume in the typed year (`wikipedia` and `publisher` claims are
both an article's row and do not count). A date a correction set is never held. Claims and the resolution are never
deleted.

Stage 6c (`tier0/round_c_merge.py --resolved`) then folds duplicate lines on the rows resolve wrote (`docs/round-c.md`
classes P, D, C): judged on the raw first-article rows at stage 4c2, identical twins stayed apart over one article's
ISBN typo or a blank. A dropped twin volume's claims move to the kept volume of the same number (the kept volume's own
rows win on a clash), so a date or ISBN only the twin's article carried survives; resolve and sanity run again.

`volumes.page_count`: a count Open Library alone gave is not exported (TypNull's 12 of 12 wrong English volumes;
Open Library exact for 14% of 762 French ISBNs against BnF). BnF, DNB, LoC and corrections stay; since 2026-12-29 also
Penguin Random House's title data service (`prh`), the first broad source of them for English volumes,
and since 2026-12-30 the Media Arts Database (`madb`), the first for Japanese ones.

## 2026-12-06 — `volumes.release_date_source`, `volumes.isbn13_source` (where each shipped value was read)

Two additive artifact columns (Mangarr names the columns it selects, so it ignores them). Each names the strongest
source we READ that carries the shipped value (`export/value_sources.py`, filled at the end of stage 8): `correction`,
`dnb`, `bnf`, `loc`, `publisher`, `openbd`, `openlibrary`, `wikipedia`, `lnrelease`, `mangarelease`, `prh` (the last
three since 2026-12-29), `madb` (since 2026-12-30), or `derived` when no single claim gave the
value (a day no source carries: 8 in the 12-04 data). A planned month (`release_date_type` `projected`) names the
source that announced it (DNB MARC 263, LoC), read from its `projected_date` claim. It is not the resolver's winner: a `publisher` claim
read from a Wikipedia article is Wikipedia's citation of a page we never fetched, so it reads `wikipedia`. NULL
exactly when the value is NULL (no `release_date` / `release_date_raw`, no `isbn13`). Stage 8c fails a volume
whose label disagrees with its value or is not one of these names. The series pages on opentomedb.com show them.

## 2026-12-06 — AniList ids from Wikidata (P8731), meta `anilist_wikidata`

Stage 8a, after `--spread`: for a work with no AniList id on any line, its English or French Wikipedia article's
Wikidata item (CC0) may name an "AniList manga ID" (P8731). It binds the work's main lines that have no id and no
unbind pin only under the strict check of the opentome-upkeep-live debate (`export/wikidata_anilist.py`): exactly one
non-deprecated P8731; AniList's entry for it is type MANGA with format MANGA (manga / manhwa / manhua lines) or NOVEL
(light novel / novel lines); one of its titles (romaji, English, native, synonyms) equals one of the work's titles or
the line's name after normalizing (`resolve_anilist.key`, a Wikipedia medium disambiguator dropped, Hepburn macrons
written out); its start year within 1 of the work's; its volume count, when it has one, equal to the largest main-line
count of that format; the id on no other work and claimed by no second work. Never replaces an id. Meta
`anilist_wikidata` maps each line it bound to its item (`{"rl_...": "Q..."}`); build/wikidata-anilist.tsv lists every
offered line with its verdict. Wikidata answers are cached 28 days, AniList entries per id. Wikidata unreachable
(network errors and 429/503 are retried first; no maxlag, which on Wikidata counts the query service lag): an expired answer is reused, and while any title stays
unanswered a passing line binds only the id the last published artifact gave it (verdict `partial` otherwise),
since the "offered to two works" count is incomplete.

Review minors (2026-12-06): every live id of every item counts toward "claimed by a second work", so an id on a
two-id item (which binds nothing) is not free for another work. A non-English line keeps its id only if its work has
no English line of that medium family or one ends the run with that id (verdict `english` otherwise): the contract's
"non-EN line whose anilist_id is not its work's" would fail the build. An AniList answer that carries errors is used
for that build only: nothing from it is cached, and the ids it leaves out stay unfetched. A title Wikidata answers under another name is
cached as no item, like a missing page.

## 2026-12-07 — work claims from Wikidata: `wikidata_item`, `wikidata_names`, `creator_gnd` (pipeline only)

Stage 3d2 (`tier0/wikidata_names.py`) writes three claims on each work whose English or French Wikipedia article has
a Wikidata item: source `wikidata`, licence `cc0`, `source_url` the item's page, `via` the wiki whose article led to
the item (`en` / `fr`), each value a JSON list -- the item id(s), the item's German names (label, aliases, German
Wikipedia title), and the GND ids (P227) of its authors and illustrators (P50 / P110). The German linker reads the
last two as its final step (`docs/dnb-design.md`, "The second authority"). Pipeline meta `wikidata_names:unfetched`
is the number of titles and persons Wikidata left unanswered in this build (0 on a complete read; the linker reads
the names only then). Nothing new is exported: the artifact's schema, meta, titles and aliases are unchanged, and a
line placed this way is an ordinary `dnb` line of its work.

## 2026-12-08 — `stalled`, a second way; a Japanese ISBN refuted by the registry; German tables

**`series.status = 'stalled'` has a second way in** (`export/line_status.py`). The first (2026-09-21) needs the
original to have kept going after the edition's last volume, so a licence that outlived its original and then
stopped read `ongoing` for good (Eden: It's an Endless World! in English: 14 of 18, last volume 2014, the original
ended in 2008). The second way: the work has ended, the edition's first numbered volume is dated no later than
the original's last numbered volume, the edition is two or more volumes behind, and no volume of it is dated in
the last 36 months. Dates count to the day or the month only (a year-only date says nothing here), and "began" and
"ended" are read on the numbered volumes, 1 and up: a fan book years after the last volume, or a preview before
the first, is no part of either run. It does not judge:

- an edition that began after the original ended. Complete re-editions in another format sit there (2-in-1
  hardcovers at 9 of 17, a deluxe edition at 15 of 23) beside licences dropped early, and no count tells them apart;
- an edition with a sibling: another exported line of its work in the same market and medium, an omnibus line
  included (the rest of the run may be on the other line);
- an edition of thick books: three or more known page counts with a median of 320 or more, or a line its own
  name or the catalogue's format calls an omnibus (`is_omnibus = 1` with no contents listed: its 6 books may be
  all 18 volumes). Until 2026-12-29 only French volumes carried page counts; English ones do where Penguin Random
  House distributes the book, elsewhere the name is what there is;
- an edition whose whole-numbered volumes are not every number from 1 to its top. A hole means a combined book
  took one number of the several it holds, or a row is missing; either way the top number does not say where the
  edition stands;
- **every list that is not English** (`KEPT_UP_MARKETS`). The rule reads "the list has no later volume" as "the
  edition stopped", which is only as true as the list is kept up. Measured on the 33 editions the rule would have
  marked, each one checked: of 17 English ones, 15 are licences that were dropped, one was a defect of the
  Japanese line (below) and one is complete in combined books (the hole rule). Of 16 French ones, the French
  national library holds later volumes for 12 -- the edition went on and the article's list is behind (Shine: 17
  of 22 listed, 22 published). German lines had no candidate. French and German editions are read this way once a
  library can say whether a later volume exists.

15 English editions read `stalled` by it on 2026-12-08. The first way is unchanged, guards and all. A consumer
needs no change: `stalled` is a value it already reads.

Known, and not told apart: an edition that is complete in fewer books than the original, with no gap in its
numbers and no word for it in its name, reads like one that stopped short. Ranma ½'s first English release is
36 books for the original's 38 volumes; it is spared today only because the later 2-in-1 edition is its sibling.
No count separates that shape from a licence dropped two volumes from the end (Cannon God Exaxxion, 5 of 7).

**A Japanese ISBN can be refuted by the registry** (`tier1/registry_witness.py`, stage 4). Some Japanese volume
tables were started from another series' table and kept its ISBNs. Japan's book registry (openBD, already read
for its date) titles each ISBN. A row's ISBN is recorded as refuted when the record names none of the Japanese
titles of the row's work, names another catalogue work that carries the same ISBN on a Japanese line of its own,
at least two other ISBNs of the line are registered under the row's work, and every date the articles give the
row is more than a month from the registry's month (a row dated like the registry's book is that book listed
twice on purpose: a spin-off under its parent and under its own article). The evidence is the registry's claim:
`isbn_refuted` = `<isbn>|series:<the registry's title>`, source `openbd` with that source's licence, its
`source_url` the record -- it quotes the registry, so it stays out of `clean_claim` (the French witness's claim,
from an open library record, is `opentome` / `open` as before). The registry's date for that ISBN is the other
book's and is not claimed for the row.

For a refuted row a pass of the same module says which OTHER ISBN the row's own claims carry is the row's
book: `isbn_confirmed` = `<isbn>[,<isbn>]`, filed like the refutation. An ISBN is confirmed when the registry's
record for it names the row's work, the record's month is within one month of a date the articles give the row,
and no other Japanese row lists it -- another work's row makes it that work's book, another volume of the same
work a cell pasted up a row. The same volume number on a second line of the work is the same book (the twin
row of a duplicate line). The pass runs before each resolve (stage 6a): the stage 6c merges fold a duplicate
line's rows into the kept line's, and a row can meet its other ISBN only then. It is one small request, cached;
no record, no confirmation; and if the registry does not answer, the build stops rather than ship those rows
without their ISBN.

What becomes of a refuted row:

- **precedence picks the refuted ISBN and a confirmed one is on the row**: the resolver takes the confirmed
  one (`tier2/resolve.py`, basis `witness_confirmed`, confidence 0.90). The registry supplies nothing: the ISBN
  is an article's claim, the registry only says which claim is the registered book. An ISBN nobody confirmed
  is not taken;
- **precedence picks another ISBN anyway** (a cited publisher page, two articles against one): nothing changes;
- **otherwise**: stage 6b's rule D holds the refuted ISBN. `isbn13` is nulled and an `isbn_held` claim of ours
  says why -- `library:series:<title>` for the French library as before, `registry:series` for the registry
  (the kind only, never the registry's words; `build/isbn-held.tsv` names the title for the reader, and the
  stage prints the two counts apart). A correction always stands. The French witness confirms nothing, so a
  French row resolves exactly as before.

Measured 2026-12-08 (the first full build): 74 rows refuted on 39 lines of 38 works, each read. 56 ship without
an ISBN. 18 carry another ISBN: the registry confirms it on 17, and 12 of those ship it in place of the refuted
one (each read against the registry: the row's own work and volume); the other 6 ship the ISBN precedence picks
anyway (a cited publisher page's on five rows, the English article's over a refuted French one on one). Two of
the 12 met their other ISBN only when a duplicate line merged into theirs; they had shipped the right ISBN
before the merge and would have lost it. The ISBN judged is the one the row has when the registry is asked (the
first article's), so a row whose typed ISBN is right and whose cited page is another work's is not caught (two
known rows).

**German tables** (`tier0/de_tables.py`, stage 3). The German pass reads no headings and files every table as
manga. An article that also lists the light novel put the novel's Japanese volumes into the Japanese MANGA line:
23 manga lines carried such rows above their own last volume. A Japanese entry whose ISBN the work's own
light-novel or novel line already carries (the English and French articles are loaded first) is that book and is
not loaded as a manga row; only the Japanese entry -- the row's German entry loads as before. Measured
2026-12-08: 503 Japanese entries on 39 articles are left out; 23 Japanese manga lines lose their phantom rows
(86: 14 to 3, Accel World: 26 to 8, Rascal Does Not Dream: 15 to 4). The ids of the vanished rows are not lost:
a carried volume whose ISBN one present volume of its market carries redirects to it (147 rows, to the
light-novel volume), 38 went with three duplicate lines that could now merge, and 11 retire. A status that
leaned on the phantom rows changes with them (13 lines; The Misfit of Demon King Academy in English is
`completed` at 4 of 4, not four behind). Known, not fixed here: a German table of several manga series is still
read as one list by number, the German entry of a light-novel row still loads as a German manga row, and a
French or English article that itself files a light novel's table as manga is not touched.

## 2026-12-09 — `stalled`: not when the edition went on past its list; `release_line.held_volumes` (pipeline only)

Both ways into `series.status = 'stalled'` read "the list has no later volume" as "the edition stopped". Two
things can say the list is simply behind its edition, and a line they speak for is not stalled
(`export/line_status.py`, `goes_on` and `extent`). Neither makes a line `completed` and neither stalls a line:
they only take `stalled` away, and the line then reads as the rule's other steps say, on the list's own numbers.

**A sibling line starts at the very next number.** The catalogue lists some editions in parts -- seasons, arcs,
"volumes 31 to 37" -- each part a line of its own. A part is behind the original's whole run by construction,
and when the next part begins where it stops, it did not stop. The sibling is a line of the same work, market
and medium whose lowest whole-numbered volume, from 1 up, is this line's last plus one; a sibling that starts
two numbers on carries nothing on. Nor does one from another publisher: that is another edition picking the
title up where this one stopped, and this one did stop. Two lines are told apart by the first word of their
publishers' names, folded, so that one house under two spellings is one house (`TOKYOPOP GmbH` and `Tokyopop`,
`Egmont-Verl.-Ges.` and `Egmont Manga`); a line that names no publisher is not told apart from either. Every
market. 15 lines on 2026-12-09, 12 French and 3 English (Air Gear's volumes 1 to 30, the five seasons of Hajime
no Ippo, Monogatari's First and Second Season): 5 pairs name the same publisher and 10 name none. The last part
of such an edition is judged as before.

**The national library holds later volumes of the line's set** (French lines; `tier1/bnf_held.py`, stage 7c,
after the audit and before the export). For each French line the export would call stalled, the stage reads
which set the line's own volumes belong to and asks the Bibliothèque nationale de France what that set holds:

- the candidates come from a dry run of the exporter itself, with this stage's earlier claims taken out, so a
  line it cleared is asked about again in the next build;
- the set is the library's own link between its records (UNIMARC 461 $0), read from the records of the line's
  ISBNs that stage 4 has already cached (nothing is asked; an ISBN the witness refuted is not read). A set is
  asked about when two of the line's records name it, or when it is the only set they name. No title is
  compared, so a publisher's rename, or a list kept under another name, changes nothing;
- its volumes are one request, `bib.ens2bib any "<set number>"`, through the client the French library lines
  are read with (`tier0/lib_sru.py`: 3 s apart, a set cached whole or not at all, refreshed when older than
  `BNF_REFRESH_DAYS`). A volume's number is the book's own (200 $h) and its place in the set (461 $v), which
  must agree when both are numbers; a boxed set, an extra and a record of several volumes are no volume. Its
  year is the library's coded publication year (100 $a, a book published within one year) and nothing else:
  the publication statement also carries legal-deposit and printing years, which are other kinds of date (3 of
  642 records), and a volume whose record codes no such year has none;
- an answer that lists none of the line's own records says nothing about the set, and nothing is written from
  it (the interface does not list every set: 1 of the 64 asked).

What the library answered is its claim: entity `release_line`, field `held_volumes`, source `bnf`, licence
`open`, `source_url` the set's own record (its ark, made from the set number with the library's check
character), `retrieved_at` the time the library was asked. The value is JSON:
`{"sets": ["<set number>", ...], "volumes": [[<number>, "<year>" or null, "<the volume's record>"], ...],
"date_precision": "year", "date_type": "published"}` -- the volumes in order of number, a volume's record its
ark (or its record number where the library gives no ark), and the two last keys saying what the years are, so
that no date is stored bare. The status rule reads it, only under that label, and nothing else does: no volume
row, date or ISBN comes of it, and it is not in the published file (`meta.claim_sources` counts it under
`bnf`). The contract gate's list of the fields the French library may write gains `held_volumes`, and the gate
checks the claim's shape.

How the rule reads it. A held volume counts when it is numbered past the line's last listed volume and carries
a year no earlier than the year of the line's last dated volume: a set can hold an older run under the same
numbers, and a record with no year may have been made ahead of a book that never came. The counted volumes say
how far the edition goes: its highest volume, and the end of its latest year (the library dates by the year,
and December is the latest the volume can be). The line stays `stalled` only if the edition read that far is
stalled too. Both ways are asked of it, the second whatever the language: the second way is kept from French
lists because a list may be behind its edition (2026-12-08), and for this line the library has said how far
the edition goes. The second way's own guards hold there as well (a sibling line, thick books, a hole in the
list's numbers, an edition begun after the original ended: not judged). So an edition that went on and stopped
again is still stalled; one that reached the original, or had a volume in the last two years, is not.

Measured 2026-12-09 on a local build: 72 French lines stalled by their lists. The library answered for 63 (64
sets asked; of 642 records naming their set, 638 are numbered). 7 lines have no library record of their own
ISBNs, the records of 1 name no set, and 1 set the interface does not list: those 9 keep `stalled`. Of the 63,
37 sets hold nothing past the list; 23 lines are not stalled (13 had a volume in the last two years, 9 stand
within one volume of the original, 1 went on after its original had ended and is inside the second way's 36
months); and 3 went on and stopped again, and stay stalled (Futari Ecchi: 44 volumes listed, 50 held, the last
from 2017, the original still coming out).

Failure. No answer means the label the list gives. Offline, the cache answers and a set never asked is simply
not read. When the library fails during the stage, one set it does not answer (a server error after the
client's retries, a timeout) may be a slow minute or that one query, and the next set is still asked; after
it turns the client away, or after two sets in a row, it is not asked again in that build. A set it could not
refresh keeps its earlier answer, and that marks nothing: the answer is whole, as the one an offline build
reads, and every fourth week all the sets are asked again (in CI on 2026-12-09 the library timed out on the
24th set of a run). A line it left without any answer marks the build (`meta.bnf_degraded`): it is not
published, because with a lost cache that line would otherwise lose the label an earlier build gave it. A
failure that is one set's own is not the library failing, and marks nothing either: the library rejects the
request for that set, miscounts its answer, or has stopped listing a set the cache holds. The set's earlier
answer stands, or its line goes unanswered, and the next set is asked. (The sets come from records cached for
good, so a set the library drops is asked about in every build from then on; were that a failure of the
library, no later build could be published.) More than three sets failing so in one build, with no earlier
answer, is the library failing after all.

A first build with no sets in its cache asks about every candidate's set (64 on 2026-12-09). One set left
without an answer marks that build, and its other answers are kept, so the next build asks only for the rest:
a cold cache can take more than one build to fill, and none of them publishes until it has.

A consumer needs no change: `stalled` and `ongoing` are values it already reads.

Known, and not told apart:

- a line the library clears reads `ongoing` even when the library holds the whole run (Cross Game: 10 volumes
  listed, 17 held, 17 in the original). `completed` is read from the catalogue's own volumes, and the volumes
  the library holds are not added as rows;
- the year. An edition whose last held volume is from 2024 reads as active until January 2027, up to eleven
  months longer than a dated list would say;
- a finished part reads `ongoing` where `completed` would be truer (a first series whose sequel is its
  sibling). What a part's status means is a definition this change leaves alone;
- the last part of an edition listed in parts, the 9 lines the library could not be asked about, and every
  German line are judged by their lists as before;
- the library holds what was deposited and catalogued: a later volume it has no record of is not held.
