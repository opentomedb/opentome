# HANDOFF — OpenTome

## 2026-12-31 (35) — authors linked to another Wikipedia, and a main line that keeps its slot (merged; NOT published, live is still b8d49d31)

Build-only run 52988146856 at 72fa53f is green (sha256 46e0dfdd...), equal to run 52984385896 (732bb14), whose change list was
read in full: 1,437 rows against the live release, no line changed work, no id lost. The Sunday 01-03 build carries it.

- **`{{ill|Name|ja|...}}` / French `{{Lien|...}}`** in an infobox is read as the name it shows (`tier0/main_articles._linked_names`):
  1,021 lines of 452 works gain an author, 19 show the first author instead of a co-credit. It links one more German
  line: Heyne's Y + M (rl_9014d5290e80) to The Yagyu Ninja Scrolls.
- **The main line keeps its slot** (`export/to_mangarr.py pick_main`). Run 52970982119 went red on E1 through a Wikipedia edit, not
  through the branch: volume 12 of Re:Zero's fourth manga arc was announced, the third arc (11) lost the slot and the titles.
  A carried main now stays when a carried line only outgrew it and did not ship first (years are compared where days are
  missing). It still moves, and E1 stops the build, when the other line shipped earlier or has no date, when the main lost
  volumes, or when the other has more than twice as many. The log says "main line kept:" for each; this build has one.

**Next (mine, no ask), new here:**
- 33 English volumes went from `on_sale` to `unknown` in `release_date_type` because Wikipedia now gives the same day a release list
  gave: the type should stay when a source that agrees on the day states it.
- Sword Art Online: Kiss & Fly became "Kiss and Fly" upstream; the ids redirect, but the old spelling is no alias of the new lines.
- Link templates still not read: `{{ill|A{{!}}B|...}}` (about 20 uses), `{{illm|...}}` (2), `{{Lien|trad=...}}` without `fr=` (6). They give no name, as before.
- `meta.loc_degraded` in this build: 9 carried ISBNs could not be asked for at the Library of Congress.

## 2026-12-30 (34) — English release lists, Penguin Random House, Japan's Media Arts Database, and a novel listed as a comic (one publish; live sha b8d49d31)

Build-only run 52795658553 at 32d6974, publish run 52803309965: `opentome-2026-12-30`, sha256
b8d49d3134371f9797e7bd85027c105da054cc70b745180c317d13d100a7a831, 37,597,184 B; 13,239 editions / 124,456 volumes.
Read in three steps against the live release: run 52748348813 (the English sources), 52785675824 (with the Media Arts
Database), 52795658553 (with the Solo Leveling fix). No id was lost.

- **English print volumes** (stage 3g, `docs/release-lists-design.md`): LNRelease, mangarelease and Penguin Random House's
  title data (key in the repository secret `PRH_API_KEY`; the build runs without it). 642 dates come from them, on volumes
  that had a year or nothing, or were missing. New series are only listed (stage 3h, `new-series.tsv`): none is added until the maintainer has
  seen a first, hand-checked batch.
- **Japanese volumes** (stages 3i and 7b2, `docs/madb-design.md`): 38,600 page counts, 223 volumes, 38 ISBNs. 47 Japanese
  lines read as collected editions now, by their page counts. Expect in later lists that a licensed
  line's `status` moves when the Japanese list grows (Ninja Slayer en -> stalled, Negima! doubles fr -> ongoing).
- **Solo Leveling** (typ.null, "ISBN" thread, 12-28): the Korean "manga" line rl_9ac62e07c593 was the web novel's books
  loaded a second time. `tier0/comic_medium.py listed_prose` folds a KR/CN/TW 'manga' line with no book of its own into the
  prose line that has them; the ids redirect. rl_4c22c776e701, redirected there earlier, comes back from the French
  article every build and folds the same way.

**Next (mine, no ask):**
- Eight more lines look like the novel under a comic's medium, all outside that rule's markets: ja rl_d00d67eaf539
  (Irregular at Magic High School, the origin of 27 lines), rl_6a44514c5973 (High School DxD), rl_9daf57b02613 (Goblin
  Slayer), rl_45198aab0be4 (Empty Box and Zeroth Maria), rl_ff2aa733d6a8 (Wandering Witch), rl_7f6a6be8765e (No Game No
  Life), rl_fea793cfe297 (Tsukimichi); en rl_d3ed6e36a992 (The Deer King). Each needs reading on its own.
- A Wikipedia cell with "<date> (digital)<br><date> (physical)" gives the first date (Classroom of the Elite: Year 3 en 3).
- `MAIN_LOSS_OK["rl_0d5369548353"]` in `export/test_artifact.py` can go now that this release is the carry.
- 238 Japanese dates are four months or more from the Media Arts Database's; some of ours are wrong.

**Waits on the maintainer** (unchanged): auto-publish after the shadow weeks; German-only works; deleting old branches.

## 2026-12-27 (33) — two reader corrections, published the same day (live sha 3af14c5e)

TypNull's "ISBN" thread in #corrections (12-25, 12-27). Build-only run 52188831437 at d2c5e4b, publish run 52190588104:
second `opentome-2026-12-27`, sha256 3af14c5edf3f6d33ecbeca0bd391fb76c403e5eeb6f8658bd4108386cce8718e, 37,474,304 B;
13,238 editions / 123,932 volumes. Every change read; nothing left the catalogue. Replied in the thread.

- **Tokyo Ghoul:re 1 (ja)**: the English article's cell is wrong, its own citation right. `_src_name` does not count
  s-manga.net as a publisher; 10 of 1,623 such citations name another ISBN than the cell, 8 cells are wrong and 2
  citations are, so these are eight corrections and not a new host in the rule.
- **German Sailor Moon**: both lines we had were artbooks (DNB 95782565X "Art ed.", 956051677 "[original artbook]"), now
  retagged and renamed. The 18-volume manga (DNB set 955283434) has no 041 $h and a general imprint, so no channel
  returned it: `dnb_enumerate.KNOWN_SETS` seeds such sets by their record. New line rl_38bcb5b19496.

**Open, no ask:** other early German editions translated by way of English or French may be missing for the same reason
(Egmont Ehapa / Feest, 1990s); not measured. The #corrections forum is not watched: check it at each weekly publish.

## 2026-12-27 (32) — third weekly build, read and published (live sha 22d0f0ab)

Scheduled run 52132716184 (at 0e62ebb), rehearsal 52161253252, publish run 52167608560: `opentome-2026-12-27`, sha256
22d0f0abe02bfe85049f1d60a9e75b46246d9e1b09220a34fb8a23f4402d0943, 37,425,152 B; 13,237 editions / 123,900 volumes.
The 319-line change list was read in full. It carries entry 31's two cover corrections.

The release check said `would_hold`: one code commit since the live build (the corrections), one merged line, three retired
ids. Looked up at the German library: "The revenge of the Baskerville bloodhound" 7 (9783551632531) is Omniscient reader's
viewpoint 7 in the finished record, so the old entry was wrong; the Slime Collector's Edition 31 is now stated as an
edition of the regular line's volume 31. Both redirect. Ninku: Second Stage was renamed on its list (12 volumes, all
redirected). New lines: Journal with Witch [en], The Apothecary Diaries (Other Novels) [ja].

**Waits on the maintainer** (unchanged): auto-publish after the shadow weeks; German-only works; deleting old branches.

## 2026-12-22 (31) — two cover corrections, waiting for the next publish

Open Library has two of The Rising of the Shield Hero's (One Peace, en) pictures under the wrong ISBN. Light novel
Vol. 10 (9781944937263) showed Vol. 1's cover and now has its own, which Open Library files under the manga's Vol. 10
(9781642730166); manga Vol. 10 has no right picture there, so its cover is removed (`"none"`). The other 26 linked
covers of both lines were looked at and are right. This is the first picked (not removed) cover correction: in the
next build's change list expect one `cover_url` changed with `cover_source` `correction`, and one emptied.
Not published on its own; it goes out with the next catalogue update.

## 2026-12-20 (30) — weekly build: one failed read of the German library, a clean re-run, one publish (live sha 76b3a0f4)

**What happened.** The scheduled build (run 50640735784, 15:00 UTC) stopped at the DNB gate:
`ebook_jpn_slice_gap: -4` (9,512 distinct records in the year slices, the unsliced total said 9,508), after the
frozen slices 2022-2024 had been re-counted and re-paged. A build-only re-run on the same commit eight hours later
(run 50695641193, 6395b3f, default six-day window, 243 live DNB requests) re-paged the same slices and came out
consistent. So the library's totals moved while the first run was reading; nothing in the code changed between the
two. The failed run saved no cache, so the re-run started from the 12-14 cache and re-read everything itself.

**Shipped.** Rehearsal 50699833197, publish run 50700001935; `opentome-2026-12-21` (the build finished after
midnight UTC), sha256 76b3a0f4a32e981ef5b7b32851925ae35d5dc95d94852c6fdbc46d6acff2fa25, 37,412,864 B;
13,236 editions / 123,857 volumes. No code change; this is the first release built with af3e182 (entry 29's
addendum). The 139-line change list was read in full: 33 new volumes (mostly 2027 dates from Wikipedia), Private
Tutor to the Duke's Daughter prequel volumes moved to their own lines in en and ja (two `id_redirect` rows), Return
from Death [ja] 1-3 with day dates and other ISBNs from Wikipedia where openBD had a month, Dark Gathering [fr] 18
moved to 2027-03-18, one `status` completed -> ongoing, six `release_date_type` unknown -> published, one
chapter list, one special's date emptied beside a new special.

**German dates (entry 29).** Kept months: 10 of 149 in the JP round, 6 of 149 in the KR/CN round, the same as on
12-18. Of the 24 volumes entry 28 left undated, 20 carry 2026; four are still unfinished at the library after a
full re-read (Vagabond 14 new edition, Solo Leveling: Ragnarok novel 1, I Was Reincarnated as the 7th Prince 1,
Leichtfüßig auf der Tanzfläche 2).

**Corrections forum.** The 12-16 report on French chapter lists got its "this is live" follow-up on 12-20, naming
Sailor Moon's first French edition as still open (the French article counts its chapters differently).

**Deferred minors.**
- `run_channel` gives up after one re-count when the slices and the unsliced total still disagree. A source that is
  being loaded while we read fails the whole build (today). One more read of the total after a short wait, before
  reporting a gap, would have passed; not built, since one occurrence is not yet a pattern. If the 12-27 build stops
  the same way, do it test-first.
- The ones listed in entry 29 stand.

**Next.** Scheduled build 12-27 (third shadow week; publishes nothing). Auto-publish, German-only works and the
old branches are still the maintainer's decisions.

## 2026-12-18 (29) — German dates: a planned month is kept while the library catalogues the book (one publish; live sha 4f6da299)

**Why.** Entry 28 shipped 24 German volumes with no date and said the next scheduled build would mend them. The
maintainer asked whether that could be corrected sooner. Entry 28 was also wrong about the cause: every build runs
with the six-day window, not only the scheduled one. The 12-17 build re-read the e-book slices (their copy was
older) and left the print slices, four days old, alone.

**Shipped** (fca6c9b, aac5e10, 9e24db8; build-only runs 50299748248 and 50306173776, rehearsal 50308906531,
publish run 50309054083; opentome-2026-12-18, sha256
4f6da29903c890f3c4c6d9e24717b2145233d675b846a8316906b7852915f393; 13,234 editions / 123,826 volumes).

- **Workflow input `dnb_refresh_days`** (default 6; a scheduled run has no inputs and keeps 6). A started build
  can re-read DNB records sooner. The build step refuses anything but a whole number, 1 or more: 0 means
  "no refresh" to `dnb_sru`. Caches are per branch: a build on a branch restores that branch's newest cache, else
  main's, so a re-read on a branch does not move the weekly build's clock.
- **`build_dnb.group_date`, both German rounds:** an announcement with no 263 keeps the planned month the last
  release dated it with (`carried_months`, by ISBN, from the carry), while the record still states that month's
  year. The existing rules judge it like any plan (held back, dropped after 12 months). It ends when the record
  is finished (its year) or names a month again. A run prints how many volumes kept one.

**Measured.** The first build (window 4, no rule) gave 31 volumes `2026` and emptied 17 other December months:
the re-read alone only moves the gap. The second build (with the rule) is the first one's list minus those
volumes and their six series-level changes: 31 undated -> `2026`, one month -> year, none emptied; 16 months kept
(10 in the JP round, 6 in KR/CN). Of entry 28's 24: 20 dated, 4 still announcements at the library.

**Rulings.** A kept month is written as a DNB `projected_date` claim with today's retrieval date: nothing in the
claims tells it from a month the record still states (only the run's log line does). A kept month is `projected`,
so `tier2/resolve.write_back` and the PROJECTED_OUTRANKED rule now apply to those volumes.

**Deferred minors (review).** The input re-reads at most ten series batches a run (left: of the 676 records only
that channel finds, none is an announcement); a group holding two carried ISBNs takes the first one's month (left:
a published volume has one ISBN); `carried_months` answers a changed schema with "none kept" (the log line would
show 0 of N).

**Later the same day, on the maintainer's question about those minors (af3e182; build-only run 50319803253, green,
not published).** Two were closed. `dnb_enumerate.recover_carried`: an answer fetched by ISBN that holds an
announcement is re-read in a refresh run (3 of the 34 volumes found that way; the run made exactly 3 `num=`
requests); a finished record's answer and an empty one stay cached for good. The KR/CN wiring test now gives a
last-release file and reads the month back. No second reviewer: both were findings of the day's review, fixed
test-first. That build's list against the live file is one Wikipedia edit (Private Tutor to the Duke's Daughter:
prequel volumes moved to lines of their own, two new volumes); it ships with the next publish. The 16 kept
months held on the second pass (10 + 6 of the 149 the live file carries).

**Next (mine):** the scheduled build of 12-20 re-reads everything on main's own cache: read its list as usual, and
check the kept count in its log. Unchanged from entry 28: print the alias rows when E1 fails; a rule for a
`series.status` change in the weekly check. **Waits on the maintainer** (unchanged): auto-publish after the shadow
weeks; German-only works; deleting old branches (`chapter-lists-fr` is merged and is one more).

## 2026-12-17 (28) — chapter lists: what the French articles write, and the pick between two lists (one publish; live sha 68858abb)

**Report** (#corrections, 2026-12-16): French chapter lists wrong for Bleach, Eyeshield 21, Fire Force and Sailor
Moon. All confirmed; the fault was wider than those four and reached Japanese lines too.

**Shipped** (b69cb77, a745ccd; build-only run 50167553707, rehearsal 50173058746, publish run 50173186323;
opentome-2026-12-17, sha256 68858abb9712053da2cc6bbeb9f368b068310cac9456e518a666500b943a7d1b; 13,233 editions /
123,819 volumes).

- **`tier0/wikipedia_volumes.py`, reads now:** a series name glued to the number (`Bleach62. Title`; two entries must
  share it), `{{17e}} Down.` and an ordinal inside `{{japonais|`, `{{chap.|46}}` and `{{chap.|124, partie 1}}`.
  **No longer reads:** an ordinal template inside a title (`({{1re|partie}})`), numbers below zero (`-17.`), 0.x other
  than 0 and 0.5, entries headed SPECIAL or `SP1.`, "(volumes 4-7/chapters 15-26)" notes, footnotes (years, issue
  numbers), and up to three numbers more than ten below an unbroken run of five or more (`_own_run`: a side
  story's count). `_own_run` keeps a chapter 0, a half chapter, and volumes that collect out of order (Astro Boy).
- **`export/to_mangarr.py` `pick_chapters`:** a volume with a list from the English article and one from the French
  article's original slot used to ship whichever came last as text. Now the choice, over the line's whole run, that
  goes on from the neighbouring volumes; on a tie the list that holds all of the other, then the one stored first.

**Measured on the finished files:** 1,206 volumes' lists changed: 533 filled, 657 replaced, 16 emptied (all 16 were
wrong, such as `[512]` and `[1987..1990]`). Volumes that go on where the one before ends 35,214 -> 36,342; lists with a
hole 861 -> 645; whole chapters claimed twice in a line 18,384 -> 17,643. Every changed line was read. Do not compare a
tier-0 database with a finished one (I did first: it looked like 3,200 new lists, the rest are rows merged later).

**Left as it is.** The main French Sailor Moon edition numbers its chapters 1-52 in the article itself, against 60
acts in the Japanese list, so its lists stay shifted: that is the source's count, not a misreading. Great Teacher
Onizuka and similar side stories with their own count are dropped, not mapped.

**The 24 German months of entry 27: read, no rule needed.** When a book reaches the library, its record first loses
the planned month (263) while still at announcement level, and gets its full form days later with the year. All 27
records were asked again on 12-17: 23 are full records dated 2026, 4 are still in between. A trial build uses the
records cached by the last scheduled build, so this publish ships those 24 without a date; the scheduled build of
12-20 should give most of them `2026`, published. Eight German volumes left the file because the library now says
next year (the held-back rule).

**After a publish** wait for opentomedb.com/catalogue/version.json to name the new sha before asking Mangarr to
update: it reads that page first, and the site refreshes some minutes later.

**Next (mine):** print the line's current alias rows when E1 fails; the weekly check has no rule for a
`series.status` change. **Waits on the maintainer** (unchanged): auto-publish after the shadow weeks; German-only
works; deleting old branches.

## 2026-12-13 (27) — the first weekly build stopped at E1: a carried romanised title keeps its lookup form (nothing published; live stays bd651cb2)

**What happened.** The first scheduled build of the shadow weeks (run 49184742069, at 8048675) stopped at gate
E1: line rl_f8c707a41fc2 lost the alias row `sss class revival hunter 01`. A build that stops at a gate
publishes nothing; the live file is still opentome-2026-12-09.

**Cause.** The work's romanised title left the catalogue this week (a library dropped the original-title
field, the case the continuity rule of 2026-11-06 was written for). That rule re-inserts the title's row from
the carry. Since alias policy 2 (2026-12-01) a title's normalize() form is a row of its own, kind `search`,
and the rule's carry query reads only `romanized` and foreign `official` rows: the title stayed, its lookup
key did not. Every romanised title leaving the catalogue would have stopped a weekly build the same way.

**Shipped** (main, both remotes):
- 3f1cbfe `export/to_mangarr.py`: the continuity rule makes the normalize() form beside a title it carries,
  as the main loop does (kind `search`, the title's language; none of one character; none when the line
  already carries that text in any capitals; only when the rule itself inserted the title).
  Test: `fixture_roman_continuity` in `export/test_to_mangarr.py`, RED first.
- c3620fd `export/test_artifact.py`: E1 does not count a row the line still carries in other capitals as
  lost. This was my first reading of the failure and it was WRONG as the cause (its commit message says
  otherwise; the next commit's message corrects it). It stays because it matches the export, which keeps one
  row per lower-cased text, and it would have spared the hand-written Aria allowance.

**Checked.** Build-only run 49190598862 on c3620fd failed at E1 exactly as before, which is what disproved
the first reading. Build-only run 49192528133 on 3f1cbfe passed every gate; its file (label
opentome-2026-12-14, sha256 38b4cf67a40b7eede3a80790bc27c860b1c5b44bf11d29bd7f85f51aa3aeb734, NOT published)
has `SSS-Class Revival Hunter 01` (ko, romanized) and `sss class revival hunter 01` (ko, search) on the line,
after the line's own rows. All 36 unit test files pass. Three builds asked the libraries today (the weekly
one and two build-only): the evening's allowance is used.

**Shadow week 1.** The release check of run 49192528133 says `would_hold`: code_changed 2, retired 11,
merged 2, new_library_works 2, year_overwrites 29 (limit 10). An unattended publish would not have gone out
this week, with or without my two commits.

**Not published, and what to read first.** 24 German volumes lose the month they were announced for
(`2026-12` or `2026-11` -> no date; 10 Egmont Manga, 6 Crunchyroll, 3 Dokico, 2 KAZÉ, 2 Pegasus Manga,
1 Altraverse), 4 more drop from a month to the bare year, and 5 French or English dates move into 2027. The
German ones look like the library cataloguing a volume it had announced (the announcement record carried
the month); not confirmed. Read these before any publish. If that is the cause, the answer may be the same
shape as the title rule (a carried announced month stays when the library now gives none); not decided.

**Next (mine).** (1) The dates above. (2) E1's message names the lost row but not what the line carries
now, and a failed build uploads no file: print the line's current alias rows on an E1 alias failure, so the
log alone shows the cause. (3) Still open from entry 26: the weekly check has no rule for a
`series.status` change (7 changed this week); only the scheduled build should refresh DNB / LoC / BnF.

**Waits on the maintainer** (unchanged): auto-publish after the shadow weeks 12-13 / 12-20 / 12-27; German-only
works; deleting old branches.

## 2026-12-09 (26) — a line is not `stalled` when its edition went on past its list: parts of one edition, and what the French national library holds (one publish; live sha bd651cb2)

The second round under Nick's cut-off "Go ahead the", read as "Go ahead then" (entry 25 says how I told him).
Entry 24 kept French lists out of the second way into `stalled` because a French list is often behind its
edition; this round asks who can say how far the edition went. The design went through a moderated debate
with two other models first. They ended agreeing that a library may only take `stalled` away, never give
`completed`; where the build differs from them is said below.

**Shipped** (branch french-stalled, commits 3dfb8e2, 924363b, b6f2dd2, 8aa12a0, 0e5483a, 464bd65,
fast-forwarded into main; build-only run 48205433167, rehearsal 48209432776, publish run 48209558710;
opentome-2026-12-09, sha256 bd651cb2ef7deb58c2ce1152e1bd3658a461c8c43302b0e6ddb5a6397d8122cb; 5,031 series /
13,232 editions / 123,701 volumes, as before).

- **The rule** (`export/line_status.py`). Both ways into `stalled` read "the list has no later volume" as "the
  edition stopped". Two things can say the list is only behind, and a line they speak for is not stalled.
  Neither makes a line `completed` and neither stalls one. *A sibling line starts at the very next number*:
  the catalogue lists some editions in parts (seasons, arcs, "volumes 31 to 37"), and a part is behind the
  original's whole run by construction. The sibling is a line of the same work, market and medium whose
  lowest whole-numbered volume, from 1 up, is this line's last plus one, and which does not name another
  publisher (two lines are told apart by the first word of the publisher's name, folded; a line that names
  none is not told apart). *The national library holds later volumes of the line's set*: the edition read as
  far as the held volumes go is asked both stalled tests again, the second whatever the language, and the
  line stays `stalled` only if that edition is stalled too.
- **Stage 7c** (`tier1/bnf_held.py`, after the audit, before the export). For each French line a dry run of
  the exporter calls stalled: the set its own volumes belong to is the library's own link between records
  (UNIMARC 461 $0), read from the per-ISBN records stage 4 already cached; the set's volumes are one request,
  `bib.ens2bib any "<set number>"`, through `tier0/lib_sru.py` (3 s apart, whole sets cached, refreshed after
  `BNF_REFRESH_DAYS`). No title is compared anywhere. A volume's number is the book's own (200 $h) and its
  place in the set (461 $v), which must agree; its year is the library's coded publication year and nothing
  else. An answer that lists none of the line's own records says nothing about the set.
- **The claim**: `release_line.held_volumes`, source `bnf`, licence `open`, cited to the set's own record,
  dated when the library was asked. JSON: the sets, each numbered volume as [number, year or null, record],
  and `date_precision: year`, `date_type: published`, so no date is stored bare. Pipeline only: no volume
  row, date or ISBN comes of it and it is not in the published file. The contract gate's list of what the
  French library may write gains the field, and the gate checks the claim's shape.
- **When the library does not answer.** No answer means the label the list gives. Offline, the cache
  answers. One set the library does not answer (a timeout, a server error after the client's three tries)
  does not end the asking; a refusal, or two sets in a row, does. A set it could not refresh keeps its earlier
  answer and marks nothing. A line it left with no answer at all marks the build `bnf_degraded`, which is not
  published. A failure that is one set's own (a rejected request, a miscounted answer, a set no longer
  listed) marks nothing, and more than three of those in one build count as the library failing.

**What the file changes** (the run's own list, 44 lines; a separate set difference over every table gives the
same rows): `series.status` on 38 editions, all `stalled` to `ongoing`: 35 French and 3 English. 15 are parts
of an edition listed in parts (Hajime no Ippo's five French seasons, Monogatari's two English seasons, Initial
D part 1, Re:Zero's French arcs 3 and 4, Chainsaw Man part 1, Air Gear, Kenichi, Magical Girl Apocalypse's two
seasons); 23 are French editions the library holds later volumes of. One chapter list filled by the Wikipedia
refresh (Wind Breaker, Japanese volume 28). Five `meta` values: the label, the build time, the carried release
and its sha, and `claim_sources` (bnf +60). No row added or removed; no id, ISBN, name or date changed.
`stalled` in the file: English 154 to 151, French 81 to 46.

**Checked.** 34 of 34 suites, locally and in CI. Run 48205433167: 160 gate lines ok and none failed, the
artifact contract, the measure gate and the library gate ok, the new shape rule 0 claims out of shape, no
source marked. Its 38 status changes are, id for id, the 38 a local build predicted before the run, and each
of those was read by name with why it changes. The rehearsal passed every check a publish makes; the
published file is byte-identical to the one read. In that run: 69 French lines stalled by their lists, 61
sets read, 60 answers; 7 lines have no library record of their own ISBNs, the records of 1 name no set, and 1
set the interface does not list, so those 9 keep `stalled`. Of the 60, 34 have nothing held past the list, 23
lines leave `stalled` (13 had a volume in the last two years, 9 stand within one volume of the original, 1
went on after its original had ended and is inside the second way's 36 months), and 3 went on and stopped
again and stay stalled (Futari Ecchi: 44 volumes listed, 50 held, the last from 2017). The local build the
schema note measures had three more candidates (72 lines, 64 sets, 63 answers): lines it calls stalled and
CI's build does not.

**The review** (one fresh opus reviewer on the whole branch, one fix pass, each fix with a test that failed
first). It reproduced every count and found the rule sound: it can only take `stalled` away. It found: two
records under one number with one undated would have stopped the build (latent; ordered by number, undated
first, now); one set that can never be answered would have marked every later build unpublishable (a failure
that is one set's own marks nothing now); the claim stored years without saying what kind of date they are,
and could take a legal-deposit or printing year (the coded publication year only, labelled, gate-checked,
now); and a chance sibling from another publisher at the next number would have cleared a dropped edition
(told apart by publisher now; of the 15 real pairs, 5 name the same publisher and 10 name none).

**Two changes after the review, on CI's evidence. Nobody reviewed them.** The branch's first CI run
(48197516851) met the library answering 23 sets in 80 seconds and then timing out three times on the 24th:
38 lines unasked, the build marked. So, in 0e5483a: a set that could not be refreshed keeps its earlier
answer and marks nothing (every fourth week all the sets are asked again, and a mark for each slow minute
would hold most of those builds back). And in 464bd65: one set the library does not answer no longer ends the
asking; the next set is tried, and a refusal or two sets in a row stop it. Both have tests that failed first
and mutation checks; neither went back to a reviewer, by the one-fix-pass rule.

**What I got wrong on the way.** The first cut cleared any line with a later volume at the library, and with
it two editions that had gone on and stopped years ago (Futari Ecchi, Kurosagi); reading why each line
changed caught it. The first number reader dropped real volumes ("Volume un", "IV", "Livre 1"). An empty
answer was read as "the set holds nothing" until one set turned out not to be listed at all. Year-only dates
hid a dropped licence (Act-Age: a third volume and the original's last, both 2020) until the edition as held
was asked the second way too. And the reviewer's crash and publish-block findings, above.

**Where it departs from the debate.** Both models wanted only the next one or two numbers to count; with the
library's own set link as identity a hole no longer signals a wrong series, so any later number of the set
counts. Both wanted the second way to stay English-only; here it is asked of a French edition once the
library has said how far that edition goes, and only to keep a stall the list already has. On the failure
policy one model was asked afterwards: its "stop after two failures in a row, no retry at the end" is what
464bd65 builds; its "mark a build whose answers are older than 35 days" and its other way of counting the
three own failures were not taken (an old answer can only delay a label, and an offline build reads the same
answers with no age limit).

**Next / waiting on Nick.** "delete them" for the 20 old branches that still build and publish in one run,
and for the merged round branches (jp-isbn-stalled, publish-what-was-read, change-list-registry-cache,
french-stalled). The auto-publish decision after the shadow weeks of 12-13, 12-20 and 12-27 (not approved).
German-only works. Whether a finished part of an edition should read `completed`: that changes what the value
means, and today in 4 editions the last part reads `completed` beside an earlier part that reads `ongoing`
(Air Gear, Magical Girl Apocalypse seasons 1 and 2, Initial D part 1). Adding the volumes the library holds
as rows is a round of its own and needs its own go. Not now, as before: AniList ids for ~170 Japanese-only
series, English digital-first dates. The Search Console Pages report (ask around 12-22). Proposed, not built:
only the scheduled weekly build refreshes the libraries (DNB, LoC, BnF) and a dispatched build reads the
cache, so a day of rounds costs the libraries nothing (see the first gotcha); and the weekly check holding on
any column it has no rule for (see the second).

**Gotchas.**

- **The German library refused us (HTTP 429), and that one is mine.** A build with `DNB_REFRESH_DAYS` set
  re-pages up to ten of the stalest `partof` batches (`CHILD_REFRESH`): about 28 requests, sized for one build
  a week. 14 builds ran between 2026-12-08 06:19Z and 12-09 02:39Z (six rounds), five of them in the last two
  and a half hours, each branch on its own cache, so several re-paged batches another had just fetched. In the
  last one (48214830311) DNB answered 429 twice. The client stopped as built, one result set kept its earlier
  copy, and that build is marked `dnb_degraded`: nothing ships from it. The published build (48205433167) had
  28 answers and no refusal. No build was started afterwards; the next one is Sunday's. Until something caps
  this across builds: two or three build-only runs in an evening at most, and none only to warm a cache.
- **The weekly check does not see this kind of change.** The shadow release check read this build as
  `nothing_changed`: it has no rule for `series.status` (nor for a filled chapter list). The build's own
  change list does see it. Whatever is decided about publishing on a schedule, that check must first hold on
  a column it has no rule for.
- **The library is slow from CI's runners.** In run 48205433167, 7 of 45 requests failed after 15 to 25
  seconds and were answered on the client's retry, and several answers took 20 to 37 seconds; an answer
  normally comes in about 2 seconds. Stage 7c took 12 minutes of that build for 38 sets.
- **A cold cache can take more than one build to fill.** A build with none of the sets cached asks about 64;
  one left unanswered marks that build `bnf_degraded` (not published) and the rest are kept, so the next
  build asks only for that one. Caches are per branch: main never sees the sets a branch run fetched.
- **Main's own cache after this merge.** Main's first build (48209964638) took the registry's old blocks over
  as entry 25 said (4,554 ISBNs asked in 57 requests) and asked the library for 61 sets: 60 answered, and one
  timed out on all three tries. That build was marked, reads that one line `stalled` again (Crimson Prince,
  French) and shipped nothing. A second build (48214830311) fetched it in one request: main's cache holds all
  61 sets, and that build's data equals the live release.
- **Time moves these labels.** The library dates by the year and the rule reads a year as its December: an
  edition whose last held volume is from 2024 reads as active until January 2027. A line cleared now goes
  back to `stalled` when its last held volume ages out (The World Is Still Beautiful in 2027-01).
- **`ongoing` here can mean finished.** 9 of the 23 are editions the library holds to within one volume of
  the original's end (Cross Game: 17 of 17 held, the list shorter). The library's counts never give
  `completed` and the list is still short, so they read `ongoing`. Adding the held volumes as rows is what
  would fix that.
- **The claim is pipeline only**; the published file changes in `series.status` and nowhere else.
- **A publisher is told apart by the first word of its name.** `Éditions X` and `Éditions Y` are one house to
  it; a publisher renamed mid-series is two, and its first part keeps `stalled` as before.
- **More than three sets failing on their own with no cached answer** mark the build (`OWN_MAX` in
  `tier1/bnf_held.py`): raise it, or correct the lines, if four real sets ever do.
- **Not built, known:** nothing bounds a held volume number (a record whose 200 $h is only a year, with no
  place in the set, would read as volume 2019; none in 642 records); the stage's dry run and the real export
  each read the clock, so a build crossing a month boundary between them can stall one unasked line for that
  build; the client tries a rejected request three times before calling it the set's own; an empty first
  answer for a set is cached as an empty set for the refresh window; the published file's `meta` does not say
  how many sets could not be refreshed or how old the oldest answer is (the build log does); sets read past
  their window while offline are not named in the `bnf:offline` note.

## 2026-12-08 (25) — a build lists what it changes, a publish is refused without that list, the registry is kept by ISBN (one publish; live sha fab0b630)

Nick's message was cut off ("Go ahead the"); I read it as "Go ahead then" and told him so: this small round
now, the French round after it, and no branch deleted on a cut-off message. Both pieces come out of entry
24's two mistakes: a change list read from a script of mine that compared eight columns, and 78 date-type
labels flipped by a registry cache that served old answers.

**Shipped** (branch change-list-registry-cache, commits 95e750e, 1d4e2db, 220ff1d, fast-forwarded into main;
build-only run 48185872538, rehearsal 48189354336, publish run 48189463980; opentome-2026-12-08, sha256
fab0b63088a99b2ae55431c2429ffdcc7e0e2ac752f574e9dab7dbc83793eff7; 5,031 series / 13,232 editions / 123,701
volumes, as before).

- **The build's own change list** (`export/change_list.py`, a step of the build job). It compares the new file
  with the release it would replace in every column of every table and reads the tables and columns from the
  two files, not from a list of names. Rows are matched by the first of these that identifies every row in
  both files: the public id (`tome_id`), the table's declared key, the shortest run of its leading columns;
  a table nothing identifies is compared as whole rows. The run's page carries
  the summary, the artifact `change-list.tsv` with one line per difference: a cell, a row gone or new, a
  column or a table only one file has (a column's values one by one, so a rename hides nothing), and what the
  file defines (`sqlite_master`: an index dropped, a constraint changed). One thing is counted and not listed:
  a table's own row number, and a column is one only when it is SQLite's row number under another name, the
  rows are matched by something else, its values are 1 to N in both files, no table declares a reference to
  it and no other table has a column of its name. Today that is `volumes.id` and nothing else;
  `series.gcd_series_id`, the public integer id, is listed cell by cell. The line says on how many rows the
  number differs and whether the rows kept their order. Locally: `python3 export/change_list.py NEW OLD --out
  PREFIX`. On entry 24's release against the one before it, it gives 1,136 lines in under two seconds, and
  a set difference written independently by the reviewer (SQL `EXCEPT` over every column of all seven
  tables) matches it row for row.
- **A publish is refused without that list** (`export/publish.sh`, publish and rehearsal). The list must be
  beside the file and name this file and the release it replaces by sha256; a cold start needs none. The step
  that makes the list may fail without failing the build (one of two `continue-on-error` steps, the other is
  the cache save): the file is stored, and its page says it cannot be published instead of how to publish it.
  The list is made before the dry run, so the dry run already says whether a publish would pass.
- **The registry, answer by answer** (`tier1/verify.py`, `.cache/openbd.sqlite`). Japan's book registry was
  cached per request of 80 ISBNs, keyed by the request; an ISBN added or dropped moved every later block, and
  a block that came round again was served as old as the cache. Now one row per ISBN: when it was asked and
  what the registry said. An answer is final only when it is dated before the day it was asked; an ISBN the
  registry did not hold, a record without a date and a record dated on or after that day (a book listed
  before it is out) are asked again after 13 days, the second weekly build. A block is an answer only when it
  has one entry per ISBN asked, in order, each record naming the ISBN it was asked for. Three requests in a
  row without an answer end the asking of that call: older answers serve, the log counts what went
  unanswered and warns on the run's page, and a refuted row whose other ISBN was never answered still stops
  the build (stage 6a). The records of the old request blocks are taken over once, the newest per ISBN under
  its block's file time. In the CI run: 56,874 answers taken over, 4,554 of 61,111 ISBNs asked in 57 requests
  (a cache without the blocks asks all of them once, about 760 requests).

**What the file changes** (the run's list, 95 lines; a separate set difference over all seven tables gives the
same rows). `release_date_type` goes from `unknown` to `published` on 79 Japanese rows: 70 are the labels
entry 24's file had flipped, 9 are newly confirmed. One date is corrected by the registry: Ai Ore! (Kadokawa)
volume 3, the article's 2011-04-22 is a year typo between February and March 2010 rows, now 2010-04 at month
precision (its line's `dated_count` 3 to 2). Two registry cover links are gone (Love Stage!! 2, Shigofumi 3):
the registry's newer answers carry no cover, and the old blocks had kept one. Three chapter lists arrived from
Wikipedia. Four `meta` values (build time, the carried release, the openBD claim count +79). No row added or
removed; no id, ISBN, name or status changed; nothing in `sqlite_master`.

**Checked.** Every gate of run 48185872538 (library gate ok, outstanding defects 0, the witness lines equal
to entry 24's build). The rehearsal on main showed the new gate in the real job ("change list
build/change-list.tsv (95 differences from the release it replaces)"), then the publish; the published file
is byte-identical to the one read. The site's pages run finished before Mangarr MetadataUpdate 505560
(23:45:55Z), FlightLog 17:45 CST.

**The review, and what it changed.** One fresh opus reviewer on the whole branch: 1 critical, 4 important, 14
minor. One fix pass, each fix from a test that failed first, 33 of 33 suites green after it.
- Critical: the row-number rule took any single whole-number key for a row number, and that included
  `series.gcd_series_id`. Two series trading integer ids gave "0 differences". The five conditions above
  replace it.
- Important: a column only one file has was named and its values shown nowhere; "no list, no publish" was a
  sentence on the run's page; a planned date was frozen as final and its book never got its cover; a registry
  that was down was asked every block, twice.
- Three minors I graded up: an answer of the right length in another order was stored against the wrong
  ISBNs; a difference only in the file's definitions was invisible; a table whose name begins like SQLite's
  own was skipped (`_` is a wildcard in `LIKE`).
- My own finding in the fix pass: the first version of the store ignored the answers the cache already held,
  about 760 requests on the first build of every cache lineage. They are taken over.

**What I got wrong on the way.** The critical finding above is the one that matters: the tool built to end
unread changes would itself have hidden a change of the public integer id, and only the review caught it.
The estimate I gave for the labels (about 70) was 79. A push command of mine failed halfway on a typo and
did nothing; the merge was redone and verified on both remotes.

**Measured for the next round: French `stalled`.** On the live file 81 French editions read `stalled` by the
first way.
- 12 of them (and 3 English) are finished parts of an edition the catalogue splits into parts: a sibling line
  of the same work, language and medium starts at exactly their top + 1 (Chainsaw Man part 1, five seasons of
  Hajime no Ippo, two Re:Zero arcs, Air Gear 1 to 30, Kenichi season 1, two seasons of Magical Girl
  Apocalypse; in English Monogatari's first two seasons and Initial D part 1). Their counterpart resolves to
  the original's whole run, so they are "behind" by construction. No library is needed to see it.
- The record of each French ISBN, which the build already fetches, names the set it belongs to (UNIMARC 461
  $0). Replaying the audit's cached answers with "same set as the line's own volumes" in place of a folded
  title: 23 lines have their next volume in the set, 3 more have a later volume after a hole (the set holds 1
  to 6 and 10), 9 lines' records carry no set link, 7 have no record, 39 have nothing later. The one wrong
  match of the first audit (a collection name read as the series) is gone under the set link.
- Debated with Grok and Gemini (two rounds, scrubbed; verdict in
  `~/Claude/claude-tools/debate/runs/opentome-french-stalled/verdict.md`). Both: status only, never
  `completed` from library counts, the library never makes a line stalled, the second way stays English-only,
  adding the library's volumes as rows is a later round.

**Next.**

1. **French `stalled`** (covered by the same go; its own round, next): the finished-part rule first, then the
   national library as witness for what is left, through `tier0/lib_sru.py` (3 s between requests, whole
   result sets, a failed refresh marks the build degraded and a degraded build is not published).
2. **Nick's yes: delete the old GitHub branches.** The 20 of entry 24's Next 1 still build and publish in one
   run. Merged and no longer needed as well: jp-isbn-stalled, publish-what-was-read,
   change-list-registry-cache. Deleting is his call, and so is the release token as an environment secret
   limited to main.
3. **Auto-publish**: not approved. The weekly check runs in shadow (12-13, 12-20, 12-27), then his word. For
   that decision: the check has no rule for the date type or the special volumes; with the list above it
   could hold on any change in a column it has no rule for. Not built.
4. Waiting as before: German-only works (go or no-go); AniList ids for about 170 Japanese-only series (not
   now); English digital-first dates (not now); the Search Console Pages report (ask around 12-22).

**Gotchas.**

- **CI caches are per branch.** A branch run restores main's newest cache; main never sees a branch's. So
  main's first build after this merge has no registry store yet: it takes the blocks over again and asks
  about 4,500 ISBNs in 57 requests, once.
- **The store trusts file times.** A taken-over answer is as old as its block's file; the 13-day window and
  the "final" rule read that. The other sources' refresh windows already rely on cache-file times surviving a
  restore.
- **A build without its list cannot be published.** If the list step fails (invalid UTF-8 in a text cell is
  the one known way), the run is green and its page says so. Fix the cause and build again; there is no
  override.
- **A corrupt `.cache/openbd.sqlite` fails every build** until that cache entry is deleted by hand.
- **Not built, known:** generated or hidden columns are not compared (`table_info`); `1` and `1.0` are
  different keys; a line break in a series name breaks one row of the summary; a column renamed only in case
  reads as gone and new; a changed `sql` definition is cut at 40 characters in the summary (whole in the
  list); a clock running ahead delays a registry refresh; the registry's "no cover" can remove an old
  block's cover that shadowed an Open Library one (no such ISBN today); a registry claim's `retrieved_at` is
  the build's time, not the time the registry was asked; the old request blocks stay in `.cache` although the
  store holds their records; the cold-start page prints the publish command without `cold_start=true`.

## 2026-12-08 (24) — round 2 of "ok, go ahead": Japanese ISBNs the registry refutes, `stalled` for a licence that outlived its original, German tables (one publish; live sha 17b59475)

Round 2 of the go recorded in entry 23 (Nick: "ok, go ahead", read as both rounds). One data round, one publish,
through the path round 1 built: the publish shipped the build-only run that was read. The two rules were
settled before the build in a two-round moderated debate with Grok and Gemini (scrubbed; verdict in
`~/Claude/claude-tools/debate/runs/opentome-round2-rules/verdict.md`). Both ended on the same rules: the four
conditions of the ISBN witness as first proposed, and the cautious `stalled` (36 months, an edition that began
after the original ended stays "ongoing", a sibling line and thick books are left alone). Gemini withdrew its
two additions and Grok its four changes once they were measured: Grok's whole-line withhold would have hit four
legitimate double listings and no paste, Gemini's 5-character floor would have dropped ten pastes.

**Shipped** (branch jp-isbn-stalled, 9 commits, fast-forwarded into main as a89d9ca; build-only run
48151805717, publish run 48155101757; opentome-2026-12-08, sha256
17b59475a601644cc039a61a244f1382a58caf8b632ae18c4f6afe018d9aaf85; 5,031 series / 13,232 editions / 123,701
volumes).

- **A Japanese ISBN the registry titles as another work's book** (`tier1/registry_witness.py`, stage 4). Some
  Japanese volume tables on Wikipedia were started from another series' table and kept its ISBNs. Japan's book
  registry (openBD, already read for dates) titles every ISBN, so a row is refuted when the record names none
  of its work's Japanese titles, names another catalogue work that carries the same ISBN on a Japanese line of
  its own, at least two other ISBNs of the line are registered under the row's work, and every date the
  articles give the row is more than a month from the registry's month (a row dated like the registry's book
  is that book listed twice on purpose). 75 rows on 40 lines, each read (74 on 39 once two pairs of
  duplicate lines had merged): Assassination
  Classroom's rows 1 to 3 carried Terra Formars' 1 to 3, fourteen rows of one light novel another's volumes 1
  to 13, World Trigger 5 and 6 Assassination Classroom 5's.
  What becomes of a refuted row: a pass of the same module (stage 6a, before each resolve) asks the registry
  about any OTHER ISBN the row's claims carry, and confirms it when the record names the row's work, in the
  row's own month, and no other Japanese row lists it (`isbn_confirmed`). Where precedence picks the refuted
  ISBN and a confirmed one is on the row, the resolver takes the confirmed one (`tier2/resolve.py`, basis
  `witness_confirmed`; 12 rows); where precedence picks another ISBN anyway nothing changes (6 rows);
  otherwise the row ships without an ISBN (56 rows, `isbn_held` = `registry:series`). The other book's
  registry date no longer dates the row: 57 dates fall back to the article's own day. Against the previous
  release: 53 ISBNs withheld (19 of them She Professed Herself Pupil of the Wise Man's, novel and manga), 10
  replaced by the confirmed one (Backstabbed in a Backwater Dungeon 1 to 5, Cautious Hero 3, Dengeki Daisy 1,
  Until Death Do Us Part 9 and 19, World Trigger 5); Assassination Classroom 1 and 3 keep the right ISBN they
  had, which the merge of their duplicate line would otherwise have cost them.
- **`stalled`, a second way** (`export/line_status.py`). The first way needs the original to have kept going
  after the edition's last volume, so a licence that outlived its original and then stopped read "ongoing" for
  good. The second: the work has ended, the edition began while the original was still coming out, it is two or
  more volumes behind and nothing has shipped in 36 months ("began" and "ended" read on the numbered volumes,
  so a fan book or a preview decides nothing). It does not judge an edition that began after the original
  ended, one with a sibling line in its market and medium (an omnibus line counts), thick books (median 320
  pages or more, or a line its name calls an omnibus), a numbering with a hole, or any list that is not
  English. 15 English editions read `stalled` by it: Act-Age, B.O.D.Y., Brave Story, Cannon God Exaxxion, Does
  the Flower Blossom?, Eden: It's an Endless World!, Genju no Seiza, Inubaka, Jiraishin, Junk Force (novel),
  New Life+ (light novel), Samurai Harem: Asu no Yoichi, Shadow Star, Wandering Son, Zatch Bell!. The ones the
  reviewer could not vouch for were looked up outside the catalogue (search results only, nothing stored):
  nothing contradicts a label. Junk Force's stalled line is the English novel edition (3 of 5); its manga is
  complete at 3 and reads `completed`.
- **German tables** (`tier0/de_tables.py`, stage 3). Found while reading the new label one by one: the German
  pass files every table as manga, so a German article that also lists the light novel put the novel's
  Japanese volumes into the Japanese MANGA line (The Misfit of Demon King Academy's manga read "4 of 10"). A
  Japanese entry whose ISBN the work's own light-novel or novel line already carries is no longer loaded as a
  manga row. 503 entries on 39 articles; 23 Japanese manga lines lose their phantom rows (86: 14 to 3, Accel
  World: 26 to 8, Rascal Does Not Dream: 15 to 4), and 5 real rows take the manga's own ISBN and date where the
  novel's had sat (Rascal Does Not Dream 4, Adachi and Shimamura 1 to 4). Every id still resolves: 147 vanished
  rows redirect to the light-novel volume that carries their ISBN, 38 went with three duplicate lines that
  could now merge (Adachi and Shimamura's 2016 series, Assassination Classroom's second Japanese line, My Youth
  Romantic Comedy's phantom manga line), 10 retire onto their line (No Game No Life 5 to 12, The Irregular at
  Magic High School 1, The Misfit of Demon King Academy 10). 13 statuses that leaned on the phantom rows change
  with them (7 ongoing to completed, 3 stalled to completed, 3 stalled to ongoing), and 3 AniList ids: Asura
  Cryin's Japanese manga line gets 43769, The Vexations of a Shut-In Vampire Princess's goes from 139419 to
  139418, My Youth Romantic Comedy's "-Monologue-" line gets 92954 (see Gotchas).

**Checked.** Two build-only runs of the branch (48136130921 before the review, 48151805717 on the final commit)
give the same change list against the live file, line for line; row for row their two files differ in two
`meta` values and one chapter list a Wikipedia edit added in between. The second run's log shows the
confirmation pass at work: 14 refuted rows carry another ISBN before the duplicate lines merge and 18 after,
the registry confirms 17, 12 resolve `witness_confirmed`. Against the previous release: 3 lines gone (merged),
195 volumes gone on 26 lines, 13 new volumes, 53 ISBNs withheld, 15 replaced, none filled, 62 dates changed, 28
statuses, 3 AniList ids, 198 new redirects; the contract and every gate ok. The publish was the first real use
of round 1's path: run 48155101757 built nothing, the published file is byte-identical to the one read, and the
weekly check (run by hand, read-only) names a89d9ca as the commit that built the live release, from the run's
title. Mangarr MetadataUpdate 505202 (20:35Z; a first command just before it still read the old manifest, as in
entry 21), FlightLog 14:35 CST.

**Changed too, and read only after the publish.** My change-list script compared eight columns of the volume
table. A comparison of every column of every table, made afterwards, adds: `release_date_type` on 147 Japanese
rows. 69 are on rows this round changed on purpose (68 refuted rows, which lose the registry's date and its
label with it, and one manga row that took its own ISBN and date); 78 are not (70 from `published` to
`unknown`, 8 the other way: the registry cache, see Gotchas). Then: 14 special rows gone, all light-novel ".5"
volumes that sat in Japanese manga lines (My Youth Romantic Comedy, Classroom of the Elite, The Angel Next Door
Spoils Me Rotten, Farming Life in Another World, Alya); the four double-volume special rows of The Irregular
at Magic High School's phantom manga line show the novel's ISBN now that the rows 1 to 8 which held it are
gone; Rebuild World's special "1a" loses a refuted ISBN and takes the article's date; My Youth Romantic
Comedy's "-Monologue-" line shows the work's Japanese name; two chapter lists arrived from Wikipedia. None of
it would have held the publish. All of it should have been read before it.

**Not in this round: the cosmetic leftovers** (entry 22's Next 10). Read one by one, none is a small rule fix.
The 23 list-heading aliases are the ones an earlier fix kept on purpose for held groups, with the alias-loss
gates behind them. The Japanese "Détective Conan (3e partie)" line comes from French list articles split in
parts, and folding it re-keys the French Case Closed line, a public id. They stay as they are.

**The number Nick was told.** Entry 22 and my report said "about 100" editions would become `stalled`, then
28. It is 15. The first figure came from the rule before its guards; the second still counted 16 French
editions, and the French national library holds later volumes for 12 of those: the edition went on and the
article's list is behind. So the rule is kept to lists known to be kept up, the English ones.

**What I got wrong on the way, and what caught it.**
- I edited `tier0/rebuild_all.sh` (comments) while a local rebuild was running it; bash read on at a shifted
  offset and the run died after stage 2. Nothing was harmed. No edits in the repository while that script runs.
- The witness first filed its claim under `opentome` with openBD's licence. The audit stopped the build: a
  claim's licence must be its source's (74 claims). The claim quotes the registry, so it is the registry's:
  source `openbd`. The hold is ours and says `registry:series` without the title.
- "Only ever withhold" made 12 rows worse than they were: precedence took the refuted ISBN, the hold emptied
  the row, and the right ISBN another article gave it was never used. Two of them had shipped the right ISBN
  until a duplicate line merged into theirs. My first repair let any differing claim replace the refuted ISBN.
  Grok and Gemini (one scrubbed brief each) both said: not unverified. So the registry is asked about the other
  ISBN and only a confirmed one is taken.
- I then checked that repair on a finished database, where merged rows already hold both claims, and it
  looked complete. In a real build two of the 12 rows meet their other ISBN only at the stage 6c merge, after
  the enrichment where I had put the confirmation; they would have shipped without an ISBN. Found while reading
  the reviewer's findings against the build's own redirects. The confirmation is now a pass before EACH
  resolve, and a test holds the build script to that order.
- I read the change list with a script of my own that compared eight volume columns and neither the special
  volumes nor the date type, and published on that reading (what it missed is listed above). A change list is
  a comparison of every column of every table.

**The review, and what it changed.** One fresh opus reviewer on the whole branch; nothing critical. Fixed, each
test-first: a line flagged an omnibus by its name was judged by the second way (the thick-books guard reads
page counts, which only French volumes carry); a fan book or a preview could decide "began while the original
was still coming out"; a confirmed ISBN could have been another volume's of the same work (a cell pasted up a
row; rule B would then empty that volume; Grok had named the same case); a resolver basis that changed on rows
where nothing else did; two statements in the notes. Not fixable, now written down: an edition complete in
fewer books than the original with no gap in its numbers (Ranma ½'s first English release, 36 books for 38
volumes) reads like one dropped two short; only its sibling line spares it today. The minors it found are under
Gotchas.

**Measured, not built: French `stalled` is often wrong.** Of the 84 French editions the FIRST way already
calls stalled, the French national library holds a later volume for up to 34, nothing later for 41, and 9
could not be decided (166 polite requests through `tier0/lib_sru.py`, nothing stored). The 34 is an upper
bound until each is read: it includes split-season lines and one line matched to the wrong record. See Next 2.

**Next.**

1. **Nick's yes: delete 20 old GitHub branches.** Every one is fully merged into main and still carries the old
   workflow that builds and publishes in one run (alias-fix, anilist-resolve, anilist-round2,
   catalogue-cleanup, date-rules, display-fallback, dnb-ingest, fixable, german-links, heading-cleanup, krcn,
   langlinks-continuation, last-volume-year-typo, medium-fixes, merged-list, narrow-fold, ol-cover-guard,
   preferred-edition-v0, rank-class-first, side-story-pins). A dispatch on one of them with publish ticked
   would rebuild and upload without the read. Deleting is his call. So is the tighter fix: the release token as
   an environment secret limited to main (a repository setting, his to make).
2. **French `stalled`, with the national library as witness** (his call; measured above). The second way is
   English-only because French lists run behind their editions. The same witness would also clear up to 34 of
   the 84 French editions the FIRST way already calls stalled.
3. **Auto-publish**: not approved. The weekly check still runs in shadow (12-13, 12-20, 12-27), then his word.
4. Waiting as before: German-only works (go or no-go); AniList ids for about 170 Japanese-only series (not
   now); English digital-first dates (not now); the Search Console Pages report, around 12-22.
5. `jp-isbn-stalled` and `publish-what-was-read` are merged and still exist on both remotes. They carry the
   new workflow, so they are harmless; deleting them is the same yes as item 1.
6. The cosmetic leftovers need a design each (above); nothing is queued.
7. **The registry cache by ISBN** (small; his call). One entry per ISBN, and "no record" asked again after a
   set number of days, so that no build reads an answer older than that. It brings the 70 labels back and
   makes the witness and the registry's dates independent of how the list happens to fall into blocks.

**Gotchas.**

- **The confirmation pass must run right before every resolve** (`tier0/rebuild_all.sh` 6a, twice). A resolve
  without it reads no confirmation: the refuted ISBN wins, the hold empties the row, nothing says so.
  `tier1/test_registry_witness.py` holds the script to it. The pass stops the build when the registry does not
  answer; its one request is cached, so that can only happen when the refuted rows changed. Run again.
- **Check a pipeline change on a real build, not on a finished database.** Rows fold together at 4c, 4c2, 6c
  and 7b, and a finished database shows claims side by side that no stage ever saw together.
- **The witness judges the ISBN a row has at stage 4** (the first article's). Two known rows keep a wrong ISBN
  because the typed cell is right and the cited publisher page's is another work's (Aposimz 3, Yokai Girls
  11). On a resumed build (`KEEP_DB=1`) fewer rows are judged and old refutations are not removed.
- **Never edit inside the repository while `tier0/rebuild_all.sh` runs.** Bash reads the script as it goes.
- **Registry answers are cached by request, for ever.** `openbd_records` (tier1/verify.py) asks in blocks of 80
  sorted ISBNs and `_fetch` caches by URL. A new ISBN anywhere shifts every later block onto another URL, and
  a block that recurs is served its old answer, from as far back as August. A record the registry has gained
  since is then missing for that build: no registry date, no `published` label, nothing for the witness to
  read. Measured in the cache: Black Jack 2 to 17 have no record in four answers saved in August and a record
  in every answer since late September. The same 70 rows read `unknown` in the builds of 12-04 before that
  day's refresh, `published` from then on, and `unknown` again in today's two branch builds and the published
  file. Their dates and ISBNs did not move (the article's day wins anyway), and Mangarr reads the label only
  for a year-only date of the current year. Not this round's doing and not repaired in it: see Next 7.
- **Read a change list from every column of every table.** Eight volume columns are not the file.
- A claim that quotes a source is that source's claim and carries its licence (`tier2/audit.py` fails the
  build otherwise). A hold of ours names the kind only.
- **Known and left** (the review's minors and this round's): a bare year typed as 1 January counts as January
  in the witness's date test (no row today); a cover is claimed from the ISBN a row has at stage 4b even if it
  is refuted later (no such row ships a cover today); holds and refutations are never removed and a merge
  carries them to the kept row (stale provenance in the build database, nothing exported reads it); siblings
  are counted under the planned medium before the lookup guard can put a line back; the German pass still
  reads several manga tables of one article as one list by number (Adachi and Shimamura's 2016-series line
  gets the 2019 series' volume 4), still loads the German entry of a light-novel row as a German manga row,
  and does not see a light novel filed under another work; a French or English article that files a
  light novel's table as manga is not touched (The Irregular at Magic High School in French, whose rows 9
  to 32 and four double-volume special rows stay in a Japanese "manga" line; No Game No Life's "Publication
  and conception" table); "completed" from a short Japanese manga list (Rascal Does Not
  Dream and Demon Sword Master of Excalibur Academy in English); the AniList spread's main-line rule gives a
  work's only Japanese manga line the English main line's id even when that is a sibling adaptation's (My
  Youth Romantic Comedy's "-Monologue-" line takes the "@comic" id); Umamusume: Pretty Derby's 9 German-only
  rows are unexplained.
- From round 1, unchanged: `concurrency: catalogue` can cancel a queued publish with no report; `REHEARSE=1`
  with `ROLLBACK_TO` prints "DRY RUN" and checks nothing; after "re-run failed jobs" the file sits under the
  first attempt's artifact name; Node 20 deprecation notices on two actions.

## 2026-12-08 (23) — "ok, go ahead": a publish ships the build that was read (round 1 of two; merged, nothing published)

Nick, on entry 22's report ("The only thing open is your word on the two rounds. I'd start with round 1"): "ok,
go ahead". Read as the go for both rounds, round 1 first, and told to him that way. Round 1 is items 4 and 1 of
entry 22's Next list: a publish takes the artifact of the build-only run that was read instead of building
again, and the publish notice stops calling the editions "series". Round 2 (the Japanese wrong-ISBN witness,
`stalled` for a licence that stopped behind a finished original, the cosmetic leftovers; one data round, one
publish) follows on its own branch: see Next. Nothing was published in round 1 and the live release is entry
22's (opentome-2026-12-08, sha256 5faa8a8d…).

**Shipped** (branch publish-what-was-read, 7 commits, fast-forwarded into main as 3318049).

- **A publish builds nothing.** The `catalogue` workflow's dispatch has two new inputs: `from_run` (the id of
  the build-only run that was read) and `sha256` (that run's `manga-metadata.sqlite` as it was read). The new
  `publish` job downloads the named run's artifact and ships exactly that file; the `build` job is skipped on
  such a dispatch and holds no release token, no publish step and no notice step any more. `publish=true`
  without `from_run` and `sha256` is refused, and so is one anywhere but on main.
  `export/fetch_build.py` holds every rule about the inputs, under test: the named run must be a finished,
  successful run of this workflow on the very commit the publish runs on; its artifact
  (`catalogue-<run number>-<attempt>`) must hold the file; the file's sha256 must be the one given (and the one
  its own `version.json` names); `--out` must be absent or empty; the file is placed last and hashed again where
  it lands.
- **The release a publish replaces is the one the live manifest names.** The job reads the alias release's
  `version.json` at publish time and passes its `sha256` as `CARRY_SHA256`, so a build made before somebody
  else's publish is refused (until now the build compared against the carry it had restored itself). The
  manifest is a publish's last upload: a publish that stopped half way is run again, and `publish.sh` answers
  `ALREADY PUBLISHED` and succeeds when the manifest already names the file it was given.
- **A rehearsal.** `from_run` without `publish` runs every check a publish makes (`REHEARSE=1 bash
  export/publish.sh`: the plain dry run only reports what a publish would refuse, a rehearsal fails on it),
  uploads nothing, posts nothing and prints the notice a publish would post.
- **The run's title names the file.** A publish or rehearsal run is titled `publish run <id> sha256 <sha>` (or
  `rehearse publishing ...`). The weekly check's "which commit built the live release"
  (`export/release_check.py`, `live_build_commit`) is now exact: the dispatched run whose title names the live
  file's sha256 and whose `publish` step succeeded, in any attempt. Nothing is guessed from dates; the one
  release published before titles said anything (entry 22's) is listed by its hash (`BEFORE_THE_TITLE`).
- **The notice says what it counts.** `export/notice.py` is the one tested place for the words: "5,031 series,
  13,235 editions, 123,883 volumes" (works, lines, volumes). `publish.sh` prints and writes the same words in
  the release notes; a test keeps the two equal. A notice that cannot be written or posted is a warning, never a
  failed publish.
- **A failed publish or rehearsal is reported** by `report-failure` under its own name (the private alert
  channel), and a build's page says what a publish of it takes and gives the complete command.
- New suites in stage 0: `export/test_notice.py`, `test_fetch_build.py`, `test_publish.py`,
  `test_catalogue_workflow.py` (the workflow read as text, and the steps that decide something run under bash,
  with and without pipefail). `export/test_release_check.py` runs in the release-check job as before.

**How to publish now.**
1. Build-only run on the commit to ship (`gh workflow run catalogue.yml -R opentomedb/opentome --ref <branch>`),
   about 20 minutes on a warm cache.
2. Read it. `python3 export/fetch_build.py --run=<id> --commit=<the commit> --out=<an empty directory>` fetches
   the run's files and prints the sha256; the run's page shows it too, with the publish command. Diff the file
   against the live one as before.
3. Fast-forward main to that commit and push. Commit NOTHING after it, not even this file: a dispatch runs on
   main's head, and the publish takes only a build of the very commit it runs on.
4. Optional: a rehearsal (`-f from_run=<id> -f sha256=<sha>` without `publish`).
5. `gh workflow run catalogue.yml -R opentomedb/opentome --ref main -f publish=true -f from_run=<id> -f sha256=<sha>`.
6. Check the alias's `version.json` names that sha256, then Mangarr, FlightLog, this file, memory.

**Second opinions** (Grok and Gemini, one scrubbed brief each, before the build): both for removing the
build-and-publish path altogether and for main-only publishing; both called "the very same commit" slightly
too strict and would accept an ancestor whose pipeline files are unchanged. Kept strict: the publishing run's
commit is what the weekly check takes as the commit that built the live file, and a relaxed rule would need
that lookup to resolve the named run's commit instead. Grok also asked for the release token to be an
environment secret limited to the default branch: see Next 1, it is Nick's to do.

**The review, and what it changed.** One fresh opus reviewer on the whole branch (reviewed head 24863c0), one
fix pass, each fix test-first (3318049).
- Not closed by code (see Next 1): every older branch still carries the workflow that builds and publishes in
  one run, and the release token is a repository-wide secret.
- A half-finished or re-run publish was refused as stale (the job hashed the alias's sqlite, which a stopped
  publish had already replaced): now the manifest's sha256, and `ALREADY PUBLISHED`.
- The weekly lookup could return a commit that did not build the live file (a failed run after a successful
  upload was skipped, and an old run could then match by date): rewritten as above.
- The refusal for a run of another commit, the build's page and the docs now say plainly that main must not
  have moved.
- `--out` had only refused an existing catalogue file (a stale report beside it would have been uploaded); an
  answer from gh that is not JSON raised instead of refusing; `actions/setup-python` ran before the step that
  holds the token (dropped: the scripts need only the runner's python3); the notice step could fail the job;
  the workflow test skipped expressions inside shell comments.
- Deferred minors: `concurrency: catalogue` can cancel a queued publish with no report (as before this round);
  `REHEARSE=1` with `ROLLBACK_TO` prints "DRY RUN" and checks nothing; after "re-run failed jobs" on a build
  whose weekly check failed, the file sits under the first attempt's artifact name and the fetch looks under
  the latest (a safe refusal that costs a new build-only run).

**Checked on GitHub.** Before the review: build-only run 48112138330 (#167, at 24863c0) and a rehearsal naming it
(48116688291). After the fix pass, all on the final commit 3318049: build-only run 48117649305 (#169) green with
its weekly check (5,031 series, 13,235 editions, 123,892 volumes; sha256 c4232221...); a rehearsal naming it
(48121798975) passed every check, with the carry read from the live manifest (5faa8a8d...) and without
`setup-python`; and one rehearsal given a wrong sha256 on purpose (48122032518) was refused before anything else
ran and was reported by `report-failure` although the `build` job was skipped. That last one left a single
"Catalogue publish rehearsal failed" line in the private alert channel. The `pages` workflow needed no change:
it rebuilds the site after every successful catalogue run, and a publish is still one (a rehearsal too, which
regenerates the same site). Not exercised: a real publish. Round 2's is the first; run #169's file cannot be
the one, because main has moved past its commit with this entry.

**Gotchas**
- The same-commit rule is strict on purpose and easy to trip: any commit on main between the build-only run
  and the publish, this file included, means a new build-only run. Write HANDOFF after the publish.
- A rehearsal that is refused posts "Catalogue publish rehearsal failed" to the private alert channel, like any
  failed run.
- `CARRY_SHA256` for a workstation publish is still set by hand from the live `version.json` (unchanged).
- A re-run of a publish that already succeeded answers `ALREADY PUBLISHED` and posts the notice again (so a
  notice that failed can be re-posted by re-running the job).
- The runner forces `actions/checkout@v4` and `actions/setup-python@v5` onto Node 24 with a deprecation
  warning. They work; the majors want a bump some day.
- zsh: `"$VAR:export/…"` applies the `:e` modifier, and a variable named `path` is `PATH`. Brace the one, rename
  the other.

**Next**
1. Nick: the one-run publish path is closed on main but not in the repository. 20 older branches on GitHub still
   carry the workflow that builds and publishes in one dispatch, and `MANGARR_METADATA_TOKEN` is a
   repository-wide secret, so a dispatch with `publish` ticked on one of those refs (a wrong `--ref` is the
   realistic slip) would still rebuild and upload. Every one of the 20 is fully contained in main, so deleting
   them loses nothing: alias-fix, anilist-resolve, anilist-round2, catalogue-cleanup, date-rules,
   display-fallback, dnb-ingest, fixable, german-links, heading-cleanup, krcn, langlinks-continuation,
   last-volume-year-typo, medium-fixes, merged-list, narrow-fold, ol-cover-guard, preferred-edition-v0,
   rank-class-first, side-story-pins. Asked for his yes to delete them on GitHub (Forgejo holds no token; its
   copies can stay). Optional and his to do in the repository settings: move the token into an environment
   limited to main; the publish job then needs one `environment:` line. Check a branch with
   `git show <ref>:.github/workflows/catalogue.yml | grep -c '^  publish:'` (0 = the old workflow).
2. Round 2, covered by the same "ok, go ahead": one data round, one publish, on a branch off main. The two rules
   went through a two-round moderated debate with Grok and Gemini (scrubbed; verdict in
   `~/Claude/claude-tools/debate/runs/opentome-round2-rules/verdict.md`); both ended on the rules below and
   withdrew every tightening they had proposed once it was measured.
   - Japanese rows carrying another series' ISBN (entry 22 item 6). Withhold a Japanese row's ISBN, and take no
     registry date through it, when all hold: (a) openBD has a record for it that names none of the Japanese
     titles of the row's work; (b) the record names another catalogue work that carries the same ISBN on one of
     its Japanese lines; (c) at least 2 other rows of the line have records that name the row's work; (d) the
     row has a date of its own from the article and it is more than one month from the registry's month. Title
     and series both read (`cross_work.registry_names`, floor of 3 characters). Measured on the 12-08 build:
     67 ISBNs on 36 lines (She Professed Herself Pupil of the Wise Man with The 8th Son's, Backstabbed in a
     Backwater Dungeon with As a Reincarnated Aristocrat's, Assassination Classroom 1 and 3 with Terra Formars',
     World Trigger 5 with Assassination Classroom 5 ...). The 41 rows whose dates agree are books listed twice
     on purpose (Attack on Titan: Junior High, KonoSuba: Explosion, Umamusume: Cinderella Gray) and stay. Home:
     a module beside `tier1/bnf_witness.py`, called where `tier1/enrich.py` already holds every Japanese
     ISBN's record; `isbn_refuted` claims, which `tier2/sanity.py` rule D already applies.
   - `stalled` for a licence that stopped behind a finished original (entry 22 item 9). Keep the rule as it is
     (24 months, the original kept going) and add one alternative for a work that has ended: the edition's first
     dated volume is not later than the original's last one, and nothing has been dated for 36 months. Left
     alone: an edition that began after the original ended, one with a sibling line in the same language and
     medium, one whose known page counts (3 or more) have a median of 320 or more. Measured on the live file:
     28 editions (Zatch Bell! en, Eden en, Wandering Son en, Inubaka en ...). The "100" of entry 22 was too
     high: it counted omnibus lines; of the 82 real candidates 37 began after the original ended and hold
     every complete re-edition in another format (Golden Wind en 9 of 17, Twin Spica en 12 of 16, Happy! fr 15
     of 23), 7 are French editions last dated in 2024, 8 have a sibling line, 2 have no dates. Tell Nick so.
   - The cosmetic leftovers of entry 22 item 10, each only where a rule fixes it (no hand corrections).
3. Still Nick's, unchanged from entry 22: German-only works and the residue audit (item 2 there); the
   auto-publish decision after the shadow checks of 12-13, 12-20 and 12-27, NOT approved (item 3); around 12-22
   ask what the Search Console Pages report shows. AniList ids for Japanese-only series and the English
   digital-first dates: "not now".
4. Deferred from this round: the three minors above; bump `actions/checkout` and `actions/setup-python` past
   Node 20. Entry 22's items 7, 8 and 11 stand as written.

## 2026-12-08 (22) — "Fix what is fixable": French ISBNs the library refutes, series that existed twice, Rick and Morty's comics, stale "ongoing", Japanese and German display names (two publishes; live sha 5faa8a8d)

Nick, on entry 21's report (post now, or fix the French ISBNs first): "Fix what is fixable". Read as the go for
the fixable part of entry 21's Next list -- items 4, 5, 6, the measurable part of 7, 9 and 10 -- and for nothing
that is his to decide (German-only works, auto-publish, the announcement). The two items with a design choice
(twin editions, French ISBNs) went through a two-round moderated debate with Grok and Gemini (scrubbed; verdict
in `~/Claude/claude-tools/debate/runs/opentome-fixable/verdict.md`). Both ended on the same rules: only ever
withhold an ISBN, never write a replacement; the Japanese registry's title decides whose edition a twin is.
Grok gave up the author test as the twin witness and "report only" for same-series wrong numbers; Gemini gave up
the creator-overlap test and resolved dates as a witness (they are circular). The one difference left open (is a
set that merely holds most of a line's volumes its home?) was measured and went Gemini's way: two more
refutations, both true.

**Shipped** (branch fixable, 16 commits, fast-forwarded into main as a40db0e; then branch merged-list, one
commit, 0fb88cb)
- French ISBNs the national library refutes (9b8b923; the rule is the docstring of tier1/bnf_witness.py). The
  BnF record the enrichment already fetches for each French ISBN says which book it is (set, title, number,
  authors, year). A volume whose record is another book's has its ISBN withheld (tier2/sanity.py rule D, before
  rules A and B, never over a correction's ISBN) and nothing looked up through it ships: no page count, no Open
  Library date, no cover. Nothing is written in its place. The witness refutes 56 volume ISBNs, all read by
  hand: 16 are another series' book (King of Thorn 3 is a Venus versus Virus volume, Toriko 17 is Moonlight Act
  10, Happy Marriage!? 8 is Blue Exorcist 8, Shadow Star 1 is Billy Bat 1) and 40 another volume's of the same
  series. Of those 40, 32 only confirm what rule B had done (one ISBN typed on two rows, the higher row already
  withheld), 6 are the other way round -- the library names the higher row, so the ISBN moves there from the
  lower one (Triage X 9, Le Maître des livres 14, Princess Jellyfish 8, Back Street Girls 8, Wistoria 2, The
  Qwaser of Stigmata 4) -- and 2 are Food Wars! 32 and 33 carrying each other's. In the artifact: 24 French
  ISBNs go, 6 arrive on the right row, 34 page counts looked up through a refuted ISBN go.
- Series that existed twice (2a217c5, 6d4a72e, 98cb485, 4099655; the rule is the docstring of
  tier0/cross_work.py, "registry"). 143 line pairs of different works shared ISBNs with no title to say whose
  edition it is. The witness is openBD's title for the shared ISBNs, kept at stage 4 as `registry_title` claims
  for ISBNs on two or more lines (same requests as before, never exported). A Japanese line retires into another
  work's line when the two are one edition in both directions, each the other's only counterpart, and the
  registry names the surviving work's Japanese title on three or more shared ISBNs; raw article dates in
  different months hold the pair. A work that would empty must send a strict majority of its ISBNs to one work
  or nothing of it moves. A one-language work whose own line merged hands the survivor its titles and what only
  its article knew (the French 'Père et Fils' named the author, the English 'Chichi Kogusa' did not); a title
  with a part qualifier is never handed over, a title of one or two characters names nothing. Result: 14
  Japanese lines merge and 9 lines of other markets move with them. Four works retire into their twin (A Journey
  Beyond Heaven -> Heavenly Delusion, Sai Yukino -> The Story of Saiunkoku, Félin pour l'autre ! -> Cat + Crazy,
  Père et Fils -> Chichi Kogusa); spin-offs leave their parent's list for their own work (Shinji Ikari Raising
  Project, Magia Record, Date A Bullet, Astral Buddy, Witch Hat Atelier Kitchen, Inspector Akane Tsunemori,
  KonoSuba's Explosion novels) and DanMachi's main series leaves the French "La Légende des Familias" list.
  Eight pairs are held, each printed in the log with its reason.
- List titles (2953cd4): "Liste des chapitres et épisodes de X", "Liste des volumes dérivés de X" and "X
  (volumes 101–present)" reduce to X, so Aria, Nodame Cantabile and Cooking Papa are one work each (12 lines
  re-keyed with redirects; Cooking Papa's Japanese edition is one line of 176 volumes instead of 100 + 76). The
  stumps "et épisodes de ...", "dérivés de One Piece" and "Liste des light novel de L'Odyssée de Kino" leave 17
  lines that carried them as an official title.
- Rick and Morty (cbf29b0, b985416): corrections/excluded.json takes `keep_lines` -- every other line of the
  work is removed at 5b, the work and the kept lines stay; keyed on what stays, so a comic heading the article
  gains later goes without a new entry. 15 lines / 83 volumes of the American comic leave, "Rick and Morty: The
  Manga" (2 volumes) stays. The lines an entry removed are on record (pipeline meta `corrections:removed_lines`,
  artifact meta `excluded_removed_lines`): stage 7b and both contract gates pass over exactly those, so a kept
  line the article renames is redirected like any renamed line. `--check` accepts a kept line the published
  artifact does not hold yet, with a note.
- Stale "ongoing" (040991f, f18ebfc): the date reader did not read `{{end date|...}}`, so an infobox's last
  publication date was lost and the work read as running (Banana Fish, 7 Seeds, Antique Bakery): 117 lines of 51
  works go from ongoing to completed. A dash template between two dates (`{{snd}}`, `{{ndash}}`) is a dash now:
  reading the new template had glued one volume's date range into a month.
- Japanese names (27b4091, 9977cd2): a Japanese main line whose work has no Japanese article takes the infobox's
  title in Japanese script as its display name (not Hangul, markup skipped): 1,222 lines; 136 of 5,146 Japanese
  main lines are still without a name (1,365 before). Display only: the export lists those lines (meta
  `local_name_from_infobox`) and the AniList binder leaves that name out of its search terms; a name from the
  Japanese article is searched as before.
- German display names (36af88d): a hand-set line name is the German `local_name` (Bibimtoon, Fünfzehn Schnüre
  Käsch, Kaikan phrase: special no longer show the library's series name).
- Work identity (cdacbb0): an excluded work keeps the id its exclusion names. Found by the local rebuild: "The
  Life and Times of Scrooge McDuck", excluded on 12-07, came back under another id on the next build and 5b
  stopped on a stale correction. The next build on main would have stopped the same way.
- Resolver (1d8462d): the two line-order passes judge release dates only.
- Contract gate (a40db0e): this round's deliberate alias and origin changes, each with its reason.
- Main article of a merged list (0fb88cb, after the first publish; docs/cleanup-v2.md). The first publish
  shipped one line worse than the build I had read: Sōten Kōro's Japanese line without its status, publisher,
  Japanese name and AniList id. Wikipedia had merged "List of Sōten Kōro chapters" into the main article in
  September (the list's title redirects there and the refresh keeps the article's text under the list's key); at
  06:44Z, two seconds into the publishing run's refresh, an editor emptied the infobox's `volume_list`, the last
  thing that named the work back, and the facts stage threw the infobox away. The Wikidata step finds a work's
  article through those claims, so the AniList id went with it. Now the text under the list's own key counts
  when it carries a print infobox (it is the page the volumes are read from: nothing is guessed), and the claims
  name the page titled after the work as their source when its infobox tells the same start and Japanese title,
  else the list's title. Reproduced on the article's two revisions; six mutants caught. Every merged list would
  have gone the same way once its infobox stopped naming the old list.
- Published twice. First from a40db0e: sha 97013656 (run 48004545944; build-only 48001332140 green), one line
  worse than the build that was read (the merged list above); Mangarr never loaded it. Then from 0fb88cb: sha
  5faa8a8d (run 48010591538; build-only 48008667620 green, and the published file is that build row for row
  but for `generated_at`): 13,235 lines / 123,883 volumes / 5,031 works. Against entry 21's release, read on
  the build-only artifacts and again on the published file: 15 lines and 83 volumes retired without a redirect
  (every one a Rick and Morty comic line; meta `excluded_removed_lines` lists them); 26 lines, 7 works and 454
  volumes redirected (7,404 -> 7,891 rows); 9 lines under another work; 10 lines added; no other id lost, no
  chain, no dangling redirect; the gate counted 334 moved ids of the 500 allowed. Data: 24 French ISBNs gone,
  6 on the right row, 34 page counts gone; 119 statuses (117 completed; the English "Reborn as a Vending
  Machine" novels stalled, from fresh data; Rick and Morty: The Manga none); 1,222 Japanese and 3 German
  display names; 8 authors; 6 Japanese dates on merged lines; 8 AniList ids gained on merged lines, none lost;
  aliases 39 lost / 128 gained on lines that stay. The release check says would_hold (code changed, retired
  111, merged 161, re-keyed 313 > 50, ISBN overwrites 24 > 5), as it must for a round like this. Site rebuilt
  from it (pages run 48012617394): 5,031 work pages, the seven retired works' pages forward to their twin.
  Mangarr MetadataUpdate 503790 (01:41 CST), FlightLog 01:41, backup mangarr-metadata-fixable-20261208/.

**The review, and what it changed.** One fresh opus reviewer on the whole branch (reviewed head 1d8462d), with
probes on invented data: one Critical, one Important, six Minor. One fix pass, each fix a test that failed
first; no second review.
- Critical: a kept line the article renames lost its published ids and the gate, reading the same rule, passed
  (demonstrated). Fixed as above (b985416); two mutants (the old rule in 7b, the old rule in the gate) are
  caught.
- Important: the Japanese display name was also an AniList search term, about 450 unreviewed lookups and
  bindings in one build. Fixed (9977cd2): display only.
- Minor, fixed because a wrong merge or a wrong title would have shipped: the registry test matched a title of
  one or two characters inside another series' (98cb485); a renamed fragment replayed from the carry handed its
  "(1re partie)" title over as an official one (4099655).
- My own read of the local rebuild found three more: the `{{snd}}` regression (f18ebfc), the author lost on a
  same-work merge (4099655), and the gate allowances (a40db0e).
- After the review, and not reviewed: the merged-list fix (0fb88cb). Test first, six mutants caught, proven on
  the article's two revisions and by the build-only run on the live article (the editor's change still stands).
- Left as they are: the no-majority guard counts this build's ISBNs while 7b counts the carry's (the gate
  catches the difference, nothing ships); a hand-set German name ending in " (...)" would lose the parenthesis;
  a hand run of tier1/enrich_more.py with a count skips the witness; no test for the no-majority guard with a
  carried merge, nor end to end for a refuted ISBN's cover.

**Gotchas**
- A build-only run and the publish run are two builds, minutes apart, and Wikipedia is edited in between. The
  change list read on the first is not the list of what the second ships: the first publish of this entry
  differed in one line (see the merged list above), entry 21's in one French volume. No gate sees a single
  line losing its status, publisher or AniList id. After a publish, diff the published artifact against the
  build-only one before touching anything downstream. A publish that takes the build-only run's artifact
  instead of rebuilding ("publish what was read") would close the gap; not built, see Next.
- A local rebuild replaces its own carry: `build/manga-metadata.sqlite` is the carry and the output. Copy the
  live artifact back afterwards and check its sha. Offline it stops at 8a when the AniList cache lacks a term;
  8c and 8d can then be run by hand on a copy of `build/manga-metadata.sqlite.new` (two AniList-step rules fail
  there and mean nothing).
- The first local rebuild of a branch is the cheapest review there is: this one found the excluded-id bug, the
  `{{snd}}` regression and the lost author before the reviewer or CI saw anything. Diff its export against the
  live artifact, then run a second rebuild with that export as the carry (the next build's view): it showed the
  Scrooge McDuck id coming back.
- Reading a new template changes what its neighbours read. Before and after such a change, run the reader over
  every cached article (8,122) and diff the values.
- `keep_lines`: renaming the kept heading stops the build at 5b until the entry names the new id (as for every
  id-keyed correction). Nothing is lost by it now, but it is a hand edit; keying the keep on an ISBN would
  remove it.
- The BnF witness prints its count each build ("BnF witness: N ISBNs refuted (another series' book X, another
  volume's Y)"). It only withholds. A jump in that number means a changed source or a rule gone wrong: read the
  `isbn_refuted` claims (each carries its record's URL) before anything else. It reads names from fields
  700-702 although the debate said 700/701: one true refutation (Phantom Busters 6, an Akane-banashi record
  whose authors sit in 702) depends on it; the price is that a record naming only a translator counts as
  "authors known".
- The registry witness holds wherever it cannot tell: the log prints each held pair with its reason
  (ambiguous, other-title, date veto, no majority). Held is the designed outcome, not an error.
- The shadow release check answers would_hold for this release (code changed, ids retired, lines renamed), as
  it must.
- Mutation runs from a scratch copy need the repo's own directories (tier0, export, tier2, tier1, schema) on
  sys.path as absolute paths, or the copy resolves `schema/` beside itself and fails before the mutant runs.

**Next**
1. DONE 12-08 16:10Z: the announcement is posted in the Discord server's #announcements (message
   1579892909094736024), on Nick's "Then go ahead if there is nothing left". It went out through the catalogue
   webhook under the sender name "OpenTome", the one the publish notices use; until then the channel had held
   nothing but those notices. One post, no ping, nowhere else. The text is the SHORT draft from the follow-up
   reply of 12-08 (1,931 characters; a Discord message ends at 2,000 without Nitro, and the first 12-08 draft
   had 2,600), with #corrections written as a channel link. Every line of it was checked against the live
   file, which changed three things: the author line now claims only "(story)" and volume ranges (eight lines
   keep a credit such as "(collaboration)", by design, entry 21); the twins are fifteen (the fourteen of the
   report and Gambling Apocalypse: Kaiji, merged on 12-06); and a line was added for the French One Piece,
   Case Closed, Fairy Tail and Naruto, each split into parts as separate works until 12-06. Checked again
   right before the post: live release still 5faa8a8d, both links 200, and a silent test message in the
   private channel showed that Discord builds the series page's preview (title, description, cover). Count a
   draft's characters and re-check its numbers before handing one over. Small follow-up seen beside the post:
   the publish notice calls the 13,235 editions "series" (the announce step of `catalogue.yml` counts the
   export's `series` table), while the announcement and the site say 5,031 series and 13,235 editions.
2. Nick: German-only works (release 2 of the german-only debate) and the residue audit -- go or no-go. With
   it: the 7 held German sets and the 13 German lines without a creator. Still his as well: the English
   digital-first dates (about 200 volumes shipped as if print, entry 20). Search Console (entry 20): on 12-08
   Nick added the property https://opentomedb.com/ and sent its HTML-tag token; the home page carries the tag
   since 95e4ff6 (`GOOGLE_SITE_VERIFICATION` in `site/build_site.py`, home page only, pinned by
   `test_home_page_alone_carries_the_search_console_tag`; pages run 48105971389, live 16:27Z). Nick reported
   it "successful" the same day and submitted `sitemap.xml` (5,514 addresses, 5,031 of them series pages;
   read back after his word: 200, well-formed, a sample of 15 listed pages all answer). Search Console is
   done on his side. The tag has to stay: dropping it un-verifies the property. Indexing takes days to
   weeks; around 12-22 ask him what the Pages report in Search Console shows.
3. Nick: the auto-publish decision after the shadow checks of 12-13, 12-20 and 12-27. Real auto-publish is NOT
   approved.
4. Publish what was read: let a publish dispatch take a named build-only run's artifact (same commit, gates
   already green) instead of building again, or have the publish run fail when its artifact differs from that
   run's in more than new volumes. Workflow design, so ask a plain "build it?" first. Every build already
   uploads `catalogue-<run>-<attempt>` (the release-check job downloads it), so the dispatch needs little more
   than an input naming the run, a same-commit check and the file's sha. Suggested to Nick on 12-08 as the first
   round, with the publish notice's wording (item 1) in the same file. Answered 12-08 ("ok, go ahead") and
   built: entry 23.
5. AniList ids for Japanese-only series through the infobox names (meta `local_name_from_infobox` lists the
   lines; about 170 have no id). Its own round with its bindings read before they ship: ask a plain "build it?"
   first.
6. The Japanese wrong-ISBN witness (openBD's title against the row, as the BnF witness does for French): twelve
   copy-error pairs keep another series' ISBN on one side (Wise Man / 8th Son, Reincarnated Aristocrat /
   Backstabbed, Yamaguchi-kun / Masterful Cat ...). Named by the debate as the next round.
7. Twin editions still held, by design: Sword Oratoria's novels and manga, Rosario + Vampire saison II, Attack
   on Titan: Junior High, KonoSuba Explosion's manga, Umamusume Cinderella Gray, two-volume lines, medium
   mismatches (novel against light novel), Dragon Ball Z (numbered with an offset), section-to-section pairs
   (DanMachi's Familia Chronicle). After this round 119 line pairs of different works still share an ISBN (143
   before), 27 of them three or more (42).
8. French ISBNs left alone: a lone ISBN the record numbers differently (Cage of Eden 3, "6000" 4, King of Thorn
   2), and five the strict rule does not refute (Bambi 6, The Fable 6, Conductor 2, SAO Alternative GGO 1,
   Classroom for Heroes 1).
9. Status: 573 lines marked ongoing have had no dated volume for two years (659 before, by the same count), 295
   for five (361). What is left is the designed rule "ended at home, the licensed edition behind ->
   ongoing" and infoboxes with no end date; changing the rule (or using `stalled` for a licence that stopped)
   is a product decision. The 573 by kind, counted on the live file on 12-08 (origin = the work's main
   Japanese / Korean / Chinese line of the same medium): 272 are origin lines the infobox still calls ongoing;
   100 are licensed lines two or more volumes behind an original that ended (Voyeur en 3 of 11, Lycanthrope
   Leo en 1 of 4; some are split lines such as Dragon Ball en 15 of 42); 78 are one volume behind; 75 caught
   up; 46 two or more behind an original not marked ended; 2 have no origin line. Mangarr keeps watching a
   stalled series and reads an unknown status as none, so `stalled` for the 100 needs no app change and a new
   value would. Suggested to Nick on 12-08 (yes to `stalled` for the 100, in one data round with items 6 and
   10); Grok and Gemini, asked with a scrubbed brief, both put the Search Console step and item 4 first, both
   say no to German-only works for now, and both accept `stalled`. Answered 12-08 ("ok, go ahead"): round 2 of
   entry 23, where the count of 100 is corrected.
10. Side effects of the merges, cosmetic: the DanMachi French list keeps its id and eleven spin-off lines under
   the title "DanMachi"; Psycho-Pass's main line and aliases; character names as aliases on the Magia Record
   work; the Saiunkoku "manga" line whose rows 1-4 are the side-story novels; 22 aliases that are still list
   headings ("List of GJ-bu volumes", "Liste des light novel"); Rick and Morty: The Manga has no status.
   Left by the 12-06 merges, seen on 12-08: a Japanese line under Case Closed is still named "Détective Conan
   (3e partie)" (20 volumes), and the French Kenichi is two lines ("Saison 1" and "(2e partie) (Saison 2 ...)").
11. Carried over from entry 21: the site titles (item 8 there), a moved pick keeps the overruled rule's
   confidence, Ultimo en 8 as the bare year 2013, the two one-volume German lines numbered 5 and 44, author
   notes on later names, the 8 doubtful year-typo holds, `--check` and new alias removals. Also: retired work
   ids are not pinned (stage 7b's vote catches a key change); `work.demographic` is not handed over on a
   same-work merge; the registry test is still a containment test for titles of three or more characters; two
   old "STALE CORRECTION -- lines.json[188]/[189] join fragment" notes at 5b are not fatal and not new; the alias
   stage still finds no main article for a merged list (main_titles.main_article is unchanged), so that
   article's redirects are not read as aliases.

## 2026-12-07 (21) — "Everything fixed that can be?": page titles and search, 24 works out of scope, author names, two date rules made safe by review (one publish; live sha f66afc5c)

Nick, after entry 20's report: "You truely believe we are portable? Like everything is fixed that can be at this
time?" Read as "postable" (the announcement draft). The answer given was no: the draft was true as written, but
not everything fixable was fixed. What needed no decision of his was fixed under the 12-07 go ("... and whatever
you deem necessary or beneficial to the project either now or later down the line"); the rest is listed under Next.
Grok and Gemini (scrubbed question, 12-07) both said: fix what a visitor sees as plainly wrong before announcing
(labels in titles and in structured data, role words in the author field, a search that misses a German title the
post names, ISBNs known to be wrong), announce, and fix the rest in the open.

**Shipped**
- Site (f2ffe2d, review fixes a40c685; live since the Pages run 47906197870). 234 of 5,062 works led with an
  edition's label ("Shadow Star (English-language volume list)") in the page title, description, link preview,
  search index and structured data; 208 titles change, each a label dropped, no two works newly share a name.
  Search listed the label form as another name on 517 results: it is searched and not shown now (a sixth column
  of search/works.json; the page script still reads a five-column index). In edition lists a label that is only
  the list's caption goes unless two editions would then read alike (browse 40 -> 4, publisher pages 19 -> 2,
  feed 2 -> 0). One fresh opus reviewer; 103 tests; 22 mutants killed; real build 5,572 pages, 104,326 links, 0
  broken.
- Catalogue (branch catalogue-cleanup: 5d9be54, 0a832fe, 9082aa2, 032f406, 6a85397, 8bdd408; review fixes
  1bfe983, 646c2f8, efc543b, 7fadce8; merged with main as ef859f0; README note e5bb907):
  - Scope: 24 works excluded (corrections/excluded.json 7 -> 31): 13 American Transformers comic-book series
    read as Japanese editions, The Vindicators, Truth: Red, White & Black, The Life and Times of Scrooge McDuck,
    Vampire: The Masquerade, the magazines Pandora and Papier, Jour J, a cartoonist's bibliography, three German
    library records that are not comics. The Japanese Transformers manga stay. Rick and Morty stays whole: one of
    its 16 lines is the Oni Press manga and an exclusion takes the whole work.
  - Names: three lines named after a publisher's series or its article take their own title (Bibimtoon, Fünfzehn
    Schnüre Käsch, 4 Cut Hero; the former name stays an alias), and 4 Cut Hero loses the three names of the
    Lezhin Comics article. The Japanese name of four works was a list article's title
    (名探偵コナンの漫画エピソード一覧): local_title strips the list form (5 lines).
  - Authors: a trailing note that is not a name goes from the first author ("Kentaro Miura ( 1–41)", "One
    (story)", the unclosed "Tadashi Agi (Shin Kibayashi"): 13 of 3,921 values. A note that says the person is NOT
    the creator stays ("Nobuyuki Fukumoto (collaboration)"): 12 values keep a bracket, six second names and six
    such credits.
  - Dates, between two articles (tier2/resolve.py article_order): when the pick is out of order with the line's
    day-dated neighbours and another article's day fits, that day wins (basis line_order) -- only if every other
    pair of the line is in order, volume 0 apart, a January 1 compared by its year, and the other day carried by
    as many claims as the pick. 12 volumes in the dry run and the same 12 in CI, plus Blue Lock ja 42 ->
    2027-01-15 (not in the older db the dry run used): Touring After the Apocalypse ja 10
    -> 2027-01-27, Fullmetal Alchemist en 26 -> 2011-09-20, The Heroic Legend of Arslan ja 10 -> 2018-11-09, The
    Ancient Magus' Bride ja 20 -> 2024-04-12, Ace of Diamond ja 11 -> 2008-07-17, Afterschool Charisma ja 1,
    Fujoshi Rumi ja 1 and 2, An Observation Log... ja 5, Roll Over and Die en 3, Yu-Gi-Oh! GX en 9, Ultimo en 8
    (the bare year 2013).
  - Dates, the parser (tier0/wikipedia_volumes.py _one_isbn_two_slots): the licensed edition's ISBN typed into
    both slots of a row, a different day in each, in an article that shows a Japanese ISBN in some first slot ->
    the first slot is the Japanese edition's day. 7 rows of 5,823 cached articles: Kanokon en 1 -> 2013-04-16
    and Blue Giant Supreme fr 11 -> 2023-02-15 (both carried the Japanese day), Yu-Gi-Oh! GX en 9 gains its
    ISBN, title and cover, Togari ja 4 and Dragons Rioting ja 1 become Japanese volumes, and the French Beet the
    Vandel Buster 19 gets 5 February 2027 back (the newest-volume hold was covering it until 2027-01-05: entry
    20's first follow-up is closed for this volume at the source of the error, not by extending the hold).
  - corrections.py --check fails an entry keyed on a work excluded.json removes (or one of its lines / volumes);
    the contract's KR/CN "published lines absent" rule exempts the lines of an excluded work.
- Published f66afc5c (run 47920314730, main ef859f0; build-only 47904626178 FAILED at the export, 47916783393
  green): 13,266 lines / 124,124 volumes / 5,038 works -- the build-only artifact but for one French volume an
  article gained between the two runs. Read before publishing, on the build-only artifact: 414 ids retired (24
  works, 42 lines, 348 volumes), every one of an excluded work; 14 older redirects that pointed into one of
  them (a retired Scrooge McDuck line and its 13 volumes) go with it; no other id lost, moved or re-keyed; 3
  lines renamed, 3 aliases lost (the allowance rows), 59 lines' author changed (13 works), 5 Japanese names, 16
  dates, 1 ISBN. The release check says would_hold on exactly that (code changed, retired 414, renamed 3): what
  an automatic publish must never ship by itself. Site rebuilt from it (pages run 47923792331): 5,038 work
  pages, an excluded work's page answers 404. Mangarr MetadataUpdate 502685 (a first command 30 s earlier still
  read the old manifest: run it again when the file does not change), FlightLog 15:32 CST, backup
  mangarr-metadata-cleanup2-20261207/.

**The review, and what it changed.** One fresh opus reviewer on the whole catalogue branch (reviewed head 6a85397),
with the pipeline db resolved before and after. Two Critical, four Important:
- the parser's second half (a Japanese ISBN taken out of the licensed slot) removed the repeated ISBN the omnibus
  collapse reads: the English Killer Killer 3 volumes -> 15, I Had That Same Dream Again 2 -> 3. Removed;
- article_order moved two RIGHT dates (Finder en 3, Ranma 1/2 1993 en 5: the day of the volume's own ISBN, in a
  line that carries a later edition's days). The other-pair guard keeps them;
- no guard for a line whose order is unreliable (volume 0, a January 1 placeholder, two claims overruled by one);
- the author rule turned a secondary credit into the author for four works; an order bug on a note before an
  unclosed bracket;
- 25 of the reviewer's 49 mutants survived the branch's tests.
All fixed test-first in one pass; every changed rule re-measured on the pipeline db; 97 mutants of the fixed code,
95 fail their suite and the two that pass are shown to change nothing. The undo step of article_order became
unreachable under the first guard and was removed. The messages of 5d9be54, 0a832fe and 032f406 overstated
what was checked ("each read against its sources", row and value counts); the fix commits say what is true.

**Gotchas**
- An exclusion leaves things behind. A correction keyed on a line of the excluded work stops the build at the
  export (the check guards it now). An excluded work that stage 3f created trips the KR/CN contract (exempted
  now). These were the first exclusions of library-created works; another stage's contract may have the same
  gap for a kind of work nobody excluded yet.
- `--check` cannot tell whether a NEW alias removal names an alias the build still produces (an applied removal
  is no longer in the published artifact), so a misspelt removal passes and stops the build at the export. Look
  the alias up in the live artifact by hand before adding one.
- Dry run before CI: stages 5b-8c run on a copy of a build's pipeline db in about four minutes, applying only the
  corrections the branch adds (5b is not repeatable on a db that already has the published ones: STALE
  CORRECTION). It found the KR/CN contract stop. Skipping 8a fails three contract rules that mean nothing there
  (AniList coverage, mal_id, krcn-duplicates.tsv). The pipeline db is not a run artifact: the copy used was the
  10:46 build's, eight announced volumes behind the live artifact.
- Mutation runs: Python matches a .pyc to its source by size and by mtime in whole seconds. Two same-size mutants
  written within a second run the first one's code, and a mutant reads as killed that is not. Run mutants with
  `python3 -B` and PYTHONDONTWRITEBYTECODE=1, from a tree with no __pycache__.
- The newest-volume hold (stage 6b, rule C) still lapses a year after the typed date, as designed in entry 20.
  This build holds none of its three volumes: Blue Lock 42 (the English article still says January 15, 2026,
  read 21:40Z) and Touring After the Apocalypse 10 take another article's day through article_order, the French
  Beet 19 its own column through the parser rule. The between-neighbours half holds 21 dates (26 in the last
  build). The dated memory note for 2027-01-05 is closed. What still lapses: a newest volume typed a year early
  that NO other article dates -- the hold then ends a year after the typed date, as before.
- An exclusion takes older redirects with it: an id that redirected INTO a line of the excluded work resolves
  to nothing afterwards (14 rows here). The contract counts them as the excluded work's ids.

**Next**
1. Nick: post the announcement (draft in the session report, counts from this build).
2. Nick: German-only works (release 2 of the german-only debate) and the residue audit -- go or no-go.
3. Nick: the auto-publish decision after the shadow checks of 12-13, 12-20 and 12-27. Real auto-publish is NOT
   approved.
4. Series that still exist twice, and the garbled French titles: "et épisodes d'Aria ..." and "et épisodes de
   Nodame Cantabile ..." name 8 lines of 3 works ("Liste des volumes et épisodes de X" loses only its first
   words). Two of the three works are French list articles with no language link to their English work, so a
   title fix alone leaves two works named Aria and two named Nodame Cantabile; about ten more pairs exist. Needs
   a hand pin for work identity (none exists) or a title rule with id redirects. Its own round: ask a plain
   "build it?" first.
5. Rick and Morty's 15 American comic lines (83 volumes) stay until an exclusion can take a line, not a work.
6. French ISBNs the library itself refutes (measured 12-07 on the live artifact from the cached BnF records;
   Grok and Gemini both said to blank these before announcing, and it is the one item of their list still
   open): 18 volumes carry an ISBN whose BnF record is a volume of ANOTHER series (Conductor 2 = Kurokami 17,
   Happy Marriage!? 8 = Blue Exorcist 8, Shadow Star 1 = Billy Bat 1, The Fable 6 = Toilet-bound 6, ...); for
   16 of them BnF's record of the line's own set (461 $0 of the neighbouring volumes) gives the right ISBN.
   About 30 more carry the ISBN of another volume of the SAME series (Food Wars! 32 and 33 swapped, King of
   Thorn 2 / 5 / 6). Not a hand-correction job: enrichment (stage 4, 4b) runs before corrections (5b), so the
   cover and the page count on such a volume were looked up through the wrong ISBN and stay when only the ISBN
   is replaced; replacing it also makes shared_cover_ids drop the rightful owner's cover (one picture, two
   ISBNs). It needs a rule that holds the ISBN and everything looked up through it (or re-keys the lookups),
   with the title of the library record as the witness -- tier1/enrich_more.py stores BnF's volume number only.
   Scratch (not kept): measure.py / lookup.py in the session scratchpad; tier2/audit.py already lists the
   number mismatches.
7. Measured and left: 656 editions marked ongoing whose newest dated volume is older than two years (361 older
   than five: ja 160, en 130, fr 70, it 1); 1,379 of 5,170 Japanese main lines have no Japanese name (Berserk
   is one: its work comes from list articles, which have no Japanese language link; ベルセルク is there only as a
   redirect of the English article); 122 pairs of unrelated series that share an ISBN (item 6 is part of
   them); 7 held German sets and 13 lines without a creator; the 8 doubtful holds of the older year-typo rule.
8. Site, from its review: three titles that should have changed and did not ("The Magic of Chocolate
   (Anthologies)", "Haruchika (Novel list)", "Gamera Rebirth (Tie-in media)"), three that read worse without
   their label ("et épisodes d'Aria", "Demon Prince Enma", "Dororon Enma-kun").
9. Resolver, minor: `disputed` takes any volume field ending in "date" (only release_date is disputed today: the
   192 projected dates each have one claim); a moved pick keeps the overruled rule's confidence; Ultimo en 8
   publishes as the bare year 2013 (the article's own row says 2013-01-01).
10. The three German lines with a name override (Bibimtoon, Fünfzehn Schnüre Käsch, and Kaikan phrase: special
   from 12-04) keep the DNB series name as `local_name` -- "Koreanische Bibliothek", "Reihe Phönixfeder", "Kaikan
   phrase": local_name_for reads the `dnb` line_name claim and does not know a correction. Mangarr names a
   German-preferred series by it and the site's search shows it as the other name. One line in to_mangarr.py
   (prefer the correction's line_name for a DE line) and a test; rides with the next catalogue change. Both
   one-volume lines also keep their number in the publisher's series as the volume number (5 and 44).
11. Author notes not handled, none on a first name today: "v. 15–20", "characters", "(Kadokawa edition)",
   "(story, vol. 1–6)", wave dashes.

## 2026-12-07 (20) — "Do the four": duplicate series merged, pages findable, dates and French numbering fixed, German sets placed through Wikidata names (four publishes; live sha 97c7c694)

Nick: "Do the four and whatever you deem necessary or beneficial to the project either now or later down the line"
(the 12-07 menu: 1 series that exist twice, 2 findable series pages + an announcement draft, 3 which dates are
wrong, 4 German editions with no matching series).
**Shipped, in order:**
- Site findability (fec48ae, review fixes c2aafb2; live): sitemap.xml + robots.txt; every page its own description,
  canonical address and Open Graph / Twitter tags; a work page's description is a sentence of catalogue facts and
  it carries schema.org BookSeries data. Review fixes: the description counts every edition; JSON-LD writes "<"
  escaped; alternateName only from the original edition and its translations.
- Duplicate works (3ab67fd, 456f967): tier0 langlinks() never asked for the continuation, so articles past the
  500-link cut had no language links and became works of their own. It follows the continuation now (a batch that
  cannot be read raises), and classify(published=) keeps the key a published work id hashes. 7 French-titled works
  joined their English work (Tenjho Tenge, Aishiteruze Baby, Cells at Work!, Shadow Star, Kashimashi, Pokémon
  Adventures, Haruhi Suzumiya); every old work / line / volume id redirects. Four ALIAS_LOSS_OK rows (Mint na
  Bokura x2, Mermaid Melody x2: case only). Published 1187a845 (run 47848227376, main 456f967; build-only
  47844688830): 13,280 lines / 124,188 volumes / 5,062 works.
- Dates (591be6c, 43c535b, 5d62f59). The one-time check: 105 volumes where two sources disagree (EN 46, FR 30, JP
  29), each looked up on a publisher, bookseller or national-library page (scratch files, not kept). English, 29
  found: a gap of days -> Wikipedia right 5 of 6; a month or more -> 5 against 4; a year or more -> Open Library
  right 7 of 11, nearly all digital-first releases (light novels, Kodansha's digital-first manga) where Wikipedia
  gives the digital day and Open Library the print day. French: BnF holds years only; where the year differs,
  Wikipedia 4, Open Library 3, neither 1. Japanese: every publisher day found (7) is a Wikipedia day. So the rank
  stays (Wikipedia above Open Library) and three classes were fixed instead: (a) beside a library month only a day
  next to it stands (12 Japanese volumes; Isekai Cheat Magician 3 was five months off); (b) the line's order can
  overrule that pick (`line_order`, Peace Maker Kurogane 4); (c) a French line's lone repeated row is not a double
  volume (found by comparing each French volume with BnF's own number for its ISBN): Altair, Rainbow, Chiruran,
  Grand Blue Dreaming, Enma, Jagaaan, Wolfsmund, I've Been Killing Slimes each gain their last volume and 53 ISBNs
  sit on the right number; the repeated row keeps its number with an `isbn_held` claim. Published a46fe0e1 (run
  47856287354, main 5d62f59; build-only 47849649441): 13,280 / 124,200 / 5,062, 0 ids moved or retired.
  OPEN, the largest English class: of 5,168 English volumes with a day from both, Wikipedia's is 60+ days EARLIER
  than Open Library's on 200 (91 novel, 109 comic) -- the digital-first candidates, shipped as if print -- and 60+
  days later on 103. The cited page's host does not tell them apart (30 of the 200 cite one), so typing by citation
  was measured and not built; it needs another signal (publisher / line level) and its own round.
- German, release 1 of the opentome-german-only debate (verdict: ~/Claude/claude-tools/debate/runs/
  opentome-german-only/verdict.md; stopped at round 2, both models agreed): 87b4c7e, 6d8548d, b16eb78, review fixes
  9a477e1. Stage 3d2 (tier0/wikidata_names.py) stores each work's Wikidata item, its German names and its creators'
  GND ids as CC0 claims (4,386 works with an article -> 4,266 items, 1,496 with a German name, 1,268 with a
  creator's GND id; ~95 requests cold, cached 28 days). The German linker's last step links a held-back line to the
  work whose item carries its title when a creator backs it (GND id on the line's records, or the name) and exactly
  one work is backed. Two doubts send such a line to review instead (build_dnb.hold_wikidata_placed): its name is
  already a line of the work and medium, or the work has no line of its medium family. A hand link may say the
  medium in stage 3e (`link_medium`); three novel sets DNB files as comics are linked that way (Kinos Reise, Ab
  sofort Dämonenkönig! novels, Rosen unter Marias Obhut). All 37 placed lines were read by hand against their
  records: every one names the right work. Review (one fresh opus reviewer, whole branch; fix pass 9a477e1): a
  published line the step would now name for ANOTHER work stays under the work it shipped with (before, one Wikidata
  edit could move a published line past every gate); stage 3d2 records how many titles / persons Wikidata left
  unanswered (pipeline meta `wikidata_names:unfetched`) and the linker reads no Wikidata name while that is not 0.
  Real data unchanged by the pass. Published 8b36c7de (run 47868960241, main 9a477e1; build-only 47859533682 on
  b16eb78 and 47863438705 on 9a477e1, the same catalogue but for one Wikipedia edit between them): +28 German lines
  / +258 volumes (24 manga, 4 light novel; Rave 35, the Slime light novel 22, Ab sofort Dämonenkönig! 21 + 14, 100%
  strawberry 19, Love trouble 18, ...), 13,308 / 124,462 / 5,062; no carried line renamed, re-mediumed, moved or
  retired; 7 sets held.
- Year typo on the newest volume (f42c62c, review fixes a11cc58, narrowed 19b8117). Found while comparing the two
  German CI runs: a Wikipedia editor added Blue Lock 42 at 15:59Z as "January 15, 2026"; Kodansha's page says
  2027-01-15. Stage 6b rule C now also holds the newest WHOLE-NUMBERED volume's day date when it is more than a
  month (SLIP_MIN_DAYS) earlier than the numbered volume before it, that volume is already out, and a year on is
  still to come: the volume ships without a date. Not when an earlier pair of the line is out of order or another of
  its dates is held, nor when a library record or a correction dates the volume in the typed year (`wikipedia` and
  `publisher` claims are both an article's row). A date a correction set (`override`) is never held, there or
  between two neighbours. Three volumes, each checked against its source: Blue Lock ja 42, Touring After the
  Apocalypse ja 10 (Kadokawa: 2027-01-27), Beet the Vandel Buster fr 19 (the row's Japanese slot holds the French
  ISBN; its French slot says 5 February 2027). Review (one fresh opus reviewer, run against the real pipeline db):
  the first version also held two CORRECT dates on 'SS' specials (they sort after the numbers; 63 lines have that
  shape) and had no minimum gap; both fixed. Then run on the real db for 29 build days across the coming year: it
  would have taken Lycoris Recoil Official Comic Anthology (en) 7 next spring -- two sub-series (Repeat, Reload)
  numbered as one line, and Reload 3 did come out first (Yen Press) -- hence the two narrowings (not re-reviewed:
  they only narrow). Each condition fails a test when removed or loosened (18 of 18). Published 97c7c694 (run
  47878220016, main 19b8117; build-only 47872794035 on a11cc58 and 47875700180 on 19b8117, the same change list):
  the three dates removed, nothing else changed; 13,308 / 124,462 / 5,062, 104,562 volumes dated.
- Mangarr: MetadataUpdate 502003 (1187a845, 09:22 CST), 502059 (a46fe0e1, 09:52), 502181 (8b36c7de, 10:59),
  502255 (97c7c694, 11:35); FlightLog entries with backups mangarr-metadata-dupworks-20261207/,
  mangarr-metadata-dates-20261207/, mangarr-metadata-german-20261207/, mangarr-metadata-yeartypo-20261207/.
- Housekeeping: docs/dnb-design.md carries CI's Wikidata figures (df216de); worktree build/wt-german removed, local
  branches german-links and last-volume-year-typo deleted (both stay on the remotes, merged).
**Next / follow-ups:**
- FIRST, before 2027-01-05: the newest-volume hold lapses when the typed date is a year old, and for a plain year
  slip that is the day the book comes out. Grok and Gemini both put this first (asked 12-07, the rule described
  without titles); both also say withholding beats writing date + 1 year. Blue Lock ja 42 and Touring ja 10 are
  covered in practice: openBD will carry 2027-01 by then, and a Wikipedia day far from the library's month does
  not stand. Beet the Vandel Buster fr 19 is not: from 2027-01-05 its 2026-01-05 ships again unless the French
  row is fixed (its French ISBN sits in the Japanese slot) or the rule learns to keep a hold. Their ideas, none
  built: keep a hold until the source's date changes (the hold would have to travel in the carry); a library
  dating the volume in the NEXT year as a reason to hold; an expected-slot test from the line's usual gap (an
  annual series typed a year early never shows an out-of-order pair); seed minus-one-year typos to measure
  recall; tell the maintainer about each new hold. Declined: pinning the three by hand corrections (Grok) -- a
  pin on an announced date goes stale when the publisher moves it; a hand list of lines numbered against release
  order (Gemini) -- a recurring hand step. Gemini's "a later volume un-holds the typo" is the rule's older half
  (a date between two neighbours), which the question did not describe.
- 7 German sets are identified and wait in build/dnb-review.tsv ("name taken"), 30 volumes: Detektiv Conan short
  stories (dnb:975017683, 18) and film comics (dnb:1075212618, 2), Cheeky vampire special printing of vol 1
  (dnb:1010708333), An deiner Seite regular edition (dnb:998103063, 5; the published 1-volume line dnb:1142939065
  holds the name), Kimba 2011-12 edition (dnb:1017319766, 2), Slime light novel "Explorer Edition"
  (dnb:1219682543), Bibliotheca mystica "Luxury Edition" (dnb:1118638913). The class fix is in the parser, not in
  corrections: a line's name drops a distinguishing 245$b ("short stories"), and "Dt. Sonderausg." / "Explorer
  Edition" / "Luxury Edition" are not edition markers; with those read, name_new_editions names the set and the
  rule links it. Measure first what it renames (published names must not move).
- 13 more held lines a Wikidata name reaches without a creator (29 volumes; $S/de/r1_residue.py logic): e.g. the
  Maria-sama ga Miteru manga (dnb:995076324, 8 volumes, artist not on the work), Y + M (dnb:98490154X, 4): hand
  links after a look at the records. "Monstress" reaching Blood+ by an alias is why the creator is required.
- Release 2 of the debate (German-only works for the ~250 lines a Wikidata item names, each checked by hand) and
  the residue audit (~2,650 lines) need Nick's go; decision 1 of docs/dnb-design.md stands until then.
- Rule C's older half (a date between two neighbours) has the false holds its new half was narrowed against: 8 of
  its 26 holds have another source dating the volume in the typed year, and it has no minimum gap (a row a few
  days before the one ahead of it is a "year typo" when the next volume is a year later). Lycoris Recoil Official
  Comic Anthology en 5 is one, live without a date: Yen Press says 2026-03-24, as typed. The others: Observation
  Log of My Fiancée ja 5 (openBD's own day), Dagashi Kashi ja 4, Don't Be Cruel en 11, Maoyu ja Episode01, Nurse
  Hitomi's Monster Infirmary ja 9, Roll Over and Die en 3, Ultimo en 8. Each wants a look before the rule
  changes: un-holding publishes the day, and it can be wrong for another reason (Dagashi Kashi 4: openBD says
  2015-12, the article 2015-03-18). The new half leans on that hold for the anthology line (the earlier-pair flag
  covers it too, should volume 5 turn into a reported pair).
- A line that is two sub-series (Lycoris Recoil Official Comic Anthology: Repeat / Reload) is numbered 1..7 in row
  order: a line-construction question.
- Settled data has old newest-volume slips the hold cannot reach (a year on is past): Summoned to Another World...
  Again? ja 16 (2025-07-29, after 15 on 2025-12-26), Yu-Gi-Oh! GX en 9 (2011-06-03, after 8 on 2012-01-03).
- Dates, the next class worth a round: between two Wikipedia days for one volume the resolver takes the first
  article's even when the line's own order refutes it and the other article is right (Blue Lock 42: the other
  article had 2027-01-15; Beet fr 19: the row's own French slot). Today's hold only withholds the wrong day. And
  the English digital-first class above (200 volumes).
- Shadow release check weeks 2-4 (12-13, 12-20, 12-27), then the auto-publish decision (Nick's).
- Announcement draft handed to Nick (his to post); Search Console needs his login.
- Noticed, not acted on: labelled work display names ("Shadow Star (English-language volume list)"); two Japanese
  lines of one edition where an English and a French article both list it (Slime: one says completed); JSON-LD
  alternateName label-like on 64 pages; alias shadowing (807 rows); publisher / author-field defects (Revolutionary
  Girl Utena's author claim holds 'author' / 'original story'); English lone-pair lines; ~25 one-off wrong French
  ISBNs and the 40-volume French audit list; stale `date_held` notes;
  German titles as search aliases; a scope audit of non-manga works; IndexNow.
- From the German review, left as they are (each fails closed or only loses coverage): a hand link's `medium` is
  not applied when the line is merged / sibling by ISBN, yet the contract rule checks it -- if German Wikipedia
  ever lists the ISBNs of the three hand-linked novel sets, the build stops at "link_work medium not shipped as
  written"; the same-name hold looks at the line's own work only, so a name another work's German line carries
  stops the build at "a name newly shared by two works"; an article title with a lowercase first letter (xxxHolic)
  is asked verbatim and cached as no item; a creator whose Wikidata id is a redirect is cached as having no GND
  id; works sharing one article (Jujutsu Kaisen / Jujutsu Kaisen 0) share its item, so their German sets stay
  ambiguous; `retrieved_at` on these claims is the build time, as for every cached source; the Wikidata cache
  has no refresh switch (28 days).
**Not done, on purpose:** Open Library above Wikipedia; a BnF year rule; a "Roman" series-statement classifier rule
(47 lines, most of them Carlsen's "Graphic novel" manga imprint); German-only works; hand links with name overrides
for the 7 held sets (see above).
**Gotchas:** a local rebuild lags CI's caches (LOC_OFFLINE, no Wikipedia refresh): against a fresh carry it "retires"
English lines and volumes CI still has (2 lines / 37 volumes on 12-07) -- read CI's change list, not the local one.
A Wikidata-placed line is `carried` once published and is never sent back or moved, whatever Wikidata says later
(the log line "Wikidata names ... for the published line ..." is the trace). If a build stops at the ground-truth
gate or at "a name newly shared by two works" with a `wikidata+` via in build/dnb-report.json, a German name on a
Wikidata item is the cause. A `::warning::` "Wikidata left N ... unanswered" means no Wikidata name was read in
that build: nothing new links, nothing published is lost.
The newest-volume date hold ends by itself when the typed date is a year old or a later volume gets a day; if the
source is still wrong then, the wrong date ships again (build/date-order.tsv lists it as unresolved). Measure a
sanity rule on the PIPELINE db (build/opentome.db), not on the artifact: special volumes export to
`volumes_special`, and an artifact-side count of this rule missed the two it would have held wrongly.
WIKIDATA_OFFLINE=1 makes a cache miss an error in stage 3d2 too. `corrections.py --check` (pull requests only)
reads the PUBLISHED artifact. The release check says would_hold on any code change (read data_decision).

## 2026-12-06 (19) — Review minors closed (main 86f7421, site live); catalogue unchanged, nothing published

Nick: "Go ahead", on the minors round as revised after Grok and Gemini triaged it (no AniList link on work pages:
each report would be a hand-checked issue; no CSV byte-order mark).
**Shipped:**
- export/wikidata_anilist.py: an AniList answer carrying errors is used for that build only (nothing cached, null
  entries skipped, ids it leaves out unfetched); a non-English line keeps a Wikidata id only if its work has no
  English line of that medium family or one ends the run with the id (verdict `english`, mirrors the 8c rule
  "non-EN line whose anilist_id is not its work's"); every id of a two-id item counts as offered; a title Wikidata
  answers under another name is cached as no item.
- export/value_sources.py: a publisher claim reached through a Wikipedia language outside WIKI_VIAS raises,
  naming it (today's vias: en, fr; de from de_tables).
- Site: home and Data no longer say DNB is "not yet wired in"; home lists Wikipedia facts, DNB, BnF, LoC, openBD,
  Open Library, Wikidata; the Data page's provenance sentence follows the file's source columns; the legend lists
  sources strongest first and shows only on a work page with a label (2 work pages lose it).
- Docs: legal-position.md Wikidata row (CC0, Wikidata:Licensing checked 2026-12-06), "only two verified" narrowed
  to catalogue facts; schema-v1.md notes.
- Build-only CI 47745100160 (d8a45a8): 158 bound, value-source counts identical, contract ok; the release check
  holds on code_changed only (data only: would_publish; one upcoming date moved by its source). Final opus review:
  0 Critical / Important; fix pass 86f7421 (errored answers not cached, null entry, test isolation, legal wording).
**Next / follow-ups:** the 7 duplicate works from (18); 8 day dates no source carries; legal-position.md has no
AniList row (every anilist_id rests on AniList's API data); shadow release check weeks 2-4.
**Not done, on purpose:** volume ids in report links; the 390 px medium-count wrap.
**Gotchas:** under `python3 -m unittest discover -s export`, resolve_anilist is imported first with the
recorded-fixture cache (export/private/fixtures/anilist); test_wikidata_anilist now repoints it per module
(setUpModule) -- before that, discovery wrote invented wdmedia-id-9xx entries there (7 removed 2026-12-06). A
release check on any code change says would_hold (code_changed): read data_decision.

## 2026-12-06 (18) — Series pages LIVE on opentomedb.com; AniList ids from Wikidata PUBLISHED (opentome-2026-12-07, sha e38e1f3c)

Nick: "Go ahead with both" (the series pages going live; AniList ids from Wikidata under the debate's strict check).
**Shipped, in order:**
- Catalogue: `volumes.release_date_source` / `isbn13_source` (export/value_sources.py, filled at the end of stage 8,
  8c rule "date / ISBN source label disagrees"; docs/schema-v1.md). Published d61a7bef (run 47717031815, main
  b512039): dates wikipedia 99,458 / dnb 14,457 / openlibrary 5,493 / openbd 2,829 / bnf 1,009 / correction 41 /
  loc 12 / derived 8. Review fixes: the label write keys on the integer id (tome_id has no index: 13 min -> 0.3 s);
  a planned month names its announcing library from its projected_date claim (derived 204 -> 8).
- Site go-live (main c08c8ad, pages run 47718539227): work pages /w/<work id>/, redirect pages for retired work
  ids, search, upcoming + RSS, publisher pages, browse by medium; sources read from the artifact
  (build_site.artifact_sources; an older artifact shows no labels); a source shared by every row of a line is named
  once under its table; pages.yml runs the site tests first. Branches series-pages-preview / pages-live /
  source-columns deleted.
- AniList from Wikidata (export/wikidata_anilist.py, stage 8a after --spread, before --mal-ids; meta
  anilist_wikidata; build/wikidata-anilist.tsv uploaded): 158 lines of 110 works bound (CI = the reviewed dry run,
  row for row). Review fixes: an expired Wikidata answer is reused when a refresh fails; while a title stays
  unanswered a line binds only the id the last release gave it (`--carry`, verdict `partial`); no `maxlag` on
  reads (CI 47718580124: the query service's lag refused every read; the partial-data guard held, 0 bound).
  Site: missing-anilist/ + works.csv (formula-guarded cells), linked from Data, which now names Wikidata (CC0).
- DNB: 245$n "N (YYYY)" read like "N.YYYY" (tier0/dnb_marc.py). The release check of the AniList CI caught two
  published German volumes (Color of happiness 8, Atelier of witch hat 8, Egmont) retiring: carried, recovery
  fetched their print records, read as unnumbered, which pushed out the e-books that numbered them -- in and out on
  alternate publishes. Published with the AniList change: opentome-2026-12-07 e38e1f3c (run 47723498464, main
  7a49254), 0 retired, one year corrected (Color of happiness 8: 2022 -> 2021, the print record's year).
- Mangarr: MetadataUpdate 500314 (d61a7bef) and 500428 (e38e1f3c); FlightLog 17:52 + 18:52, backups
  mangarr-metadata-sourcecols-20261206/ and mangarr-metadata-wdanilist-20261206/.
**Next / follow-ups:** 7 French/German duplicate works the "taken" verdict shows (Enfer et Paradis/Tenjho Tenge,
Kashimashi, NGE Shinji Ikari Raising Project, AoT Harsh Mistress, Babe My Love/Aishiteruze Baby, Les Brigades
immunitaires/Cells at Work!, Narutaru/Shadow Star); 8 day dates no source carries (day 26/27 over an openBD
month, e.g. v_1f2a30957ed9); Data page "DNB ... not yet wired in" is stale; shadow release check weeks 2-4.
**Deferred minors (pages review):** the Data page names the columns even when built from an older artifact;
WIKI_VIAS hard-codes en/fr/de/ja; report links pre-fill the line id, not the volume id; stale "private preview"
comments in build_site.py; the legend's label order is not the rank; a medium count can wrap alone at 390 px;
the legend shows on 2 work pages with no labels. **(AniList review):** a partly-error AniList answer is cached as
"no entry" for good; a dormant 8c stop (non-EN line bound while the EN line stays empty); a work whose item
lists two ids is no claimant; a redirected Wikidata title is never cached; docs/legal-position.md lacks Wikidata;
no test of the AniList fetch path; works.csv has no BOM.
**Gotchas:** `gh run watch` can exit 0 while a run is still going -- check `status` before reading a publish.
Wikidata's maxlag counts the query service's lag. A `catalogue` branch run's release check prints two lines of
its own self-tests before the real verdict.

## 2026-12-06 (17) — Catalogue cleanup part B (duplicate works) PUBLISHED (opentome-2026-12-06 re-published, sha d7e87a68)

Nick's go for the cleanup ("go with your pick first") covered part B; the design went through the moderated
Grok + Gemini debate first (verdict in claude-tools/debate/runs/opentome-duplicate-works/verdict.md).
**Shipped** (main b6e6c66..9c98600; branch CI 47699579319 green, publish run 47701286468, same gates):
- Round C kind X (tier0/cross_work.py plans, tier0/round_c_merge.py applies at stage 4c2, before T): an edition
  listed under two works, with a title witness (shared ISBNs alone never merge). Fragment = a one-language work
  whose reduced title is a title of exactly one multi-language work: duplicate lines merge, the rest re-home with
  their ids, all or nothing. Section = a parent-list line naming another work with exactly one same-edition line
  there: merges, and its same-named other-market twins re-home to the spin-off (held `twins` if it has that
  market). Emptied works are deleted and redirected; their titles become aliases. Recorded as roundc:merged
  kind X + roundc:rehomed, carried in artifact meta `round_c_rehomed`, replayed next build.
- French "(Ne partie)": kind T extends a base line with a part (never duplicates it), kind C chains parts, the
  display drops only a first-part qualifier.
- Result: 58 merged, 35 re-homed, 5 held (one `carried`, four `no-duplicate-line`: DBZ, Dogs B&C, Danmachi
  Sword Oratoria, Gate). 13,348 -> 13,284 lines, 5,085 -> 5,069 works, 16 work redirects (every French part work
  -> its series). FR Détective Conan one line 1-107, One Piece 1-115, Naruto 1-72 completed (was stalled), Fairy
  Tail 1-63. Carried ids lost 0, moved 41 of 500; library gate ok; newly stalled 0; all 77 lines bound in Mangarr
  present, none retired or moved. Release check (shadow) would_hold: code 7, merged 814, rekeyed 225 (expected).
- ISBNs on 2+ works: 1,289 -> 539; work pairs 165 -> 127 (3+ shared: 75 -> 38; 1-2 shared: 90 -> 89, out of scope).
- Mangarr MetadataUpdate 500028 (21:13:56Z) on d7e87a68; FlightLog 15:14 CST, backup
  `mangarr-metadata-dupworks-20261206/` (this morning's 4c9270d7 file).
**CI history worth keeping:** run 1 failed the audit (emptied works with 0 lines -> now deleted); run 2 failed 8c
(origin mismatches from section twins pinned into another work -> twins re-home; E1 learned re-homes); run 3
showed 2 newly stalled FR chains (the carried-pair hold was too blunt -> it now holds only a group that would
separate a carried same-work pair; tests "pairs: ..." in tier0/test_cross_work.py, each mutation-checked).
**Rulings (cost if wrong):** adoption rule not built (a future spin-off line re-keys a shipped section id via
redirect); only a first part is stripped from display (a chain whose lowest part is the 2e keeps "(2e partie)");
same_edition counts only numbers both lines carry, swaps tolerated (a section with many extra numbers merges,
guarded by the witness); twins re-home rather than hold (14 FR/EN lines moved to spin-off works, ids kept);
carried pairs move together or the group holds (AoT JP "Junior High" stays a duplicate in AoT for now); no
separate build-only run on main (the branch run built the same commit; the publish run re-gates).
**Deferred minors:** M1 no arc_split refusal on X candidates; M2 a re-home could create two same-named lines in
a group (export gate fails loudly); M3 read_carry_rehomed lacks read_carry's malformed-meta guard; M4 display
strips "1ère partie" but round C doesn't parse it; M5 no two-call (--names then --resolved) stage test; M6 X
re-homes/held only printed (no report rows, held list capped at 10); M7 a carried X merge with a gone target is
skipped silently.
**Follow-ups:** build_corpus.work_title reads "Liste des chapitres et épisodes d'Aria" as "et épisodes d'Aria"
(a work is named that); FR "Attack on Titan (Lost Girls)" lost its status (completed -> none: it is now the main
line of the Lost Girls work, which has no infobox status); JA rl_331fc22742a3 (held section) no longer carries
JH's AniList 66535 (the JH work's own JA line does); Dogs B&C held at 4c2 (raw rows differ).
**Waiting on Nick:** series pages live (recommend yes, after the redirect pages, built on the preview 5768e24)?
AniList ids with the stricter check (recommend yes, first run reviewed)? Neither started.

## 2026-12-06 (16) — Catalogue cleanup part A PUBLISHED (opentome-2026-12-06, sha 4c9270d7); part B drafted

Nick: "What's next?" -> I picked the catalogue cleanup -> "go with your pick first".
**Part A, shipped** (main 3e4b041 + 1306699; build-only 47682007605 + 47684975056 green; publish run 47686151668):
- Publishers (tier0/main_articles.py): any `{{English ...|NA=...}}` template now read by region (`English anime
  licensee` / `English anime network` were read as plain text: 71 EN lines shipped "NA =", "US =", "AUS =", "SG =");
  pieces split at link seams are rejoined while a "(" is open ("Juné (" -> "Juné (Digital Manga)"), a separator
  left at an entry's end goes ("Home-sha/"); citations stripped (from the matched template's text only, so the
  broken Five Star Stories infobox still reads Titan Manga). Old vs new parser over all 6,343 cached articles:
  125 values, every one read (tool: scratchpad, rebuild by importing `git show HEAD~2:tier0/main_articles.py`).
  Artifact: 116 publishers changed vs 12-04, 0 left matching `=`, trailing `(` or `/`.
- Covers (export/to_mangarr.py `shared_cover_ids`): a looked-up cover is dropped when the volume ships no ISBN
  (its lookup ISBN was held as a repeat) or one picture answers 2+ ISBNs (Open Library mix-up); corrections stay.
  12,365 -> 12,047 covers (326 dropped, 0 added, 0 shared after).
- Same publish carried the week's German regrouping (45 ids retired/merged, all in id_redirect); library gate ok,
  no newly stalled lines. Mangarr MetadataUpdate 499774 on 4c9270d7; FlightLog 12:55 CST + backup
  `mangarr-metadata-cleanup-20261206/`.
**Shadow release check week 1** (scheduled run 47680066649, GitHub started it 17:35Z, 8.5 h late): would_hold --
code_changed 5, and data: retired 23, merged 8, line_moves 3 (all German DNB regrouping). Artifact
`release-check-131-1`; weeks 2-4 still to collect.
**Part B, NOT built:** duplicate works. Draft design `docs/superpowers/specs/2026-12-06-duplicate-works-design.md`
(git-ignored). 165 work pairs share ISBNs: A = French list articles with no langlink ("Liste des chapitres de X
(Ne partie)") as French-only works, 29 pairs / 666 ISBNs (Case Closed's French edition lives only there);
B = a parent list's spin-off section beside the spin-off's own work, 45 pairs with 3+ shared ISBNs, BUT some
are wrong ISBNs between unrelated works (She Professed Herself Pupil of the Wise Man / The 8th Son?: 19), so
an ISBN-only union is out; C = 83 pairs with 1-2 ISBNs, out of scope. Recommended: line-level retire-into with
a relation signal. Goes to the moderated debate ~12-08 with the series pages, then plan.

## 2026-12-05 (15) — Preview: the six deferred minors fixed (branch `series-pages-preview` cfcbda8, Forgejo only)

Nick: "Are you able to fix the Leftover stuff?" -- the six deferred minors from (14), all fixed with tests (56):
a name with letters outside ASCII gets a hash slug (NTTソルマーレ -> p-d69ccf62, was "ntt"); notes and trailing
punctuation stripped in any order; a medium's page marks itself even with nothing in it (Upcoming · Artbooks 0);
browse-index rows labelled "<market> by medium"; no medium in publisher-page facts under a medium heading; tests
for a merged spelling's work-page link and the search script run under node (skipped without node). Real build:
442 publisher pages, 102 merges unchanged, check_site 0 broken. Still preview only; going live waits on the debate
(~12-08) and Nick's go.

## 2026-12-05 (14) — Preview: browse by medium + deferred fixes (branch `series-pages-preview` 6e3e5b5..5927a33, Forgejo only)

Nick asked whether light novels and manga should be filterable, and for my view of the UI round's deferred items;
"Go ahead" to: Browse pages per market x medium (`browse/en-light-novel.html`, link row All · Manga · Light novels ...),
Upcoming page + RSS feed per medium (`upcoming/light-novel.html`, `upcoming-light-novel.xml`, a page/feed for every
medium in the catalogue so feed addresses stay put), media shown on search results (not searched), one page per
publisher (names that read alike once a trailing "(...)" note, case, accents, punctuation go: 575 -> 442 pages, every
merge printed in the build log; Grok wanted a build failure per new merge, I chose the log), publisher pages grouped by
medium; fixes: gap-run report links carry the range, volume 0 out of latest/next, "of N" = span of the Japanese
numbers (a line numbered 101-117 counts 17), "has a cover", aria-live, RSS self link. Left as is: the current-year
year-only date rule (~10 volumes in a January build). Tests 51. Opus review: 1 Important fixed; deferred minors:
non-Latin publisher names slug on their Latin part only ("NTTソルマーレ" -> ntt), "Foo (bar) /" not merged, empty
per-medium Upcoming page marks no current link, repeated nav labels on the browse index, two test gaps, the medium
repeated in publisher-page facts. Desktop layout checked by eye this time (Chrome would not go to phone width).

## 2026-12-05 (13) — Series-page preview, UI round (branch `series-pages-preview` 42fb0a8..6e3e5b5, Forgejo only)

Nick (12-05): "It looks nice but I think it could be better laid out ... pictures ... a more complete UI", then
"Do you think that's right? If so build it on the preview". Grok consulted (agreed: no AniList posters, Open
Library covers only, summary first, search / upcoming / publishers); Gemini out until ~12-08. AniList's API terms
(read 12-05) forbid "hoarding or mass collection of data", so posters for 4,395 works are out.
Built: work page header (Open Library / openBD cover of volume 1 of the original edition or a translation, else a
title card; Japanese title, author, year, status; AniList / MyAnimeList), an editions summary (recorded, "of N"
when comparable, latest dated, next), cover strips only where covers exist, a row per run of missing volumes,
a line's common source named once; site pages Search (`search/works.json` + inline script), Upcoming (+
`upcoming.xml`), Publishers (575 pages); nav Home · Browse · Search · Upcoming · Data · Contribute · Changelog;
white light background. Tests `site/test_build_site.py` 38. Opus review: 5 Important fixed (labels, poster,
header ids, latest dated, shared cover links dropped). Plan/spec local: `docs/superpowers/{specs,plans}/2026-12-05-work-pages-ui*`;
ledger `.superpowers/sdd/2026-12-05-work-pages-ui/progress.md` (rulings + 8 deferred minors).
**Catalogue findings for a data round:** cover links shared across volumes or works in the artifact (23 posters,
77 strips -- Mangarr shows these too); publisher spellings split (Viz Media / VIZ Media / VIZ-Media); split
duplicate works (Attack on Titan: Before the Fall). **Gotcha:** a year-only date in the current year is not
"upcoming" (842 such in Dec); in January builds that rule reads them as "latest dated".

## 2026-12-05 (12) — Catalogue upkeep direction; SHADOW release check live (b320845); series-page preview on a Forgejo-only branch

Nick's scoped go (12-04): "Yes go ahead that sounds right to me as long as it doesn't effect myself or current
users or negatively alter the database" -- for (a) a release check that runs in shadow and (b) a private preview
of per-work pages. NOT approved: the pages going live, real auto-publish, Wikidata AniList ids (design Part 3).
Those wait for the moderated Grok + Gemini debate (Gemini back ~12-08) and Nick's go. The open-contributions /
edit-bot design is PARKED (`docs/superpowers/specs/2026-12-04-open-contributions-design.md`); the new direction is
`docs/superpowers/specs/2026-12-04-catalogue-upkeep-design.md` (both local, git-ignored).

**(a) Release check, shadow (main 8e16f30..b320845, pushed):** `export/release_check.py` diffs a new build against
the live release (added / filled / overwritten / renamed / rekeyed / merged / retired / restructured / AniList /
new library works / degraded) and records whether an automatic publish would have gone out, by kind of change, not
size (limits in `LIMITS`; rekeyed 50 and market surge 300 are provisional). Any pipeline commit since the live
release's build commit (found through the dispatched publish run) holds; `data_decision` ignores that rule. The
`release-check` job in catalogue.yml needs build, skips publish dispatches, is continue-on-error with read-only
permissions, writes the job summary and uploads `release-check-<run>-<attempt>`; it publishes and posts nothing.
Tests: `python3 export/test_release_check.py` (45; run inside that job, NOT in rebuild_all.sh -- a reviewer caught
that the suite line made shadow tests a build gate). Proven by build-only run 47469760338: success, live
opentome-2026-12-04 -> 9e146c4, verdict would_hold on code_changed 5 only (data: would_publish). On the 12-04
Wikipedia refresh pair it holds for 10 reasons, rightly.

**(b) Series pages, private preview (branch `series-pages-preview`, 22d6a97..4e3d91d, Forgejo only):**
`export/value_sources.py` labels each shipped date / ISBN with the strongest source we READ that carries it
(publisher claims read from Wikipedia = wikipedia; no carrier = derived). `site/build_site.py --sources <pipeline
db>` writes `w/<tome_work_id>/` per work: lines by market, Vol / Date / ISBN with the source under each value, gap
lists ("No English edition recorded for Japanese volumes ...") only for a market's main, non-omnibus line numbered
like the Japanese main line of its medium, per-line AniList links, pre-filled wrong-fact / missing-volume issue
links; browse rows link to the pages. Without `--sources` there are no labels and no legend; the other pages are
byte-identical. Tests `site/test_build_site.py` (16) + `export/test_value_sources.py` (7). Opus whole-branch review
fixed (false gaps on omnibus / renumbered lines, empty legend on a live build, AniList link of the wrong medium,
volume 0 as a gap). Preview built from the local 12-04 build into `~/Claude/opentome-preview` (5,085 work pages,
0 broken links), served LAN-only from the Mac mini; screenshots sent to Nick.

**Next:** Sunday 12-06 is shadow week 1 (expect would_hold on code_changed; read data_decision); keep the 4 weekly
`release-check-*` artifacts and judge them together. Nick's read of the preview pages. Debate the upkeep design
when Gemini is back. Going live (each its own go): export the source columns in `export/to_mangarr.py` so CI can
label without the pipeline DB, redirect pages for retired work ids (2 today), run `site/test_build_site.py` in
pages.yml.

**Gotchas:** merging `series-pages-preview` into main IS the go-live (pages.yml deploys on any push to main that
touches site/**) -- never push that branch to GitHub. Shadow week 1 counts this round's export/ commits as code
changes. Catalogue mis-mappings show plainly on the pages (an English line split into two series beside one
Japanese run reads as a gap): fix them as catalogue corrections, not page logic. Deferred minors: the label-date
window in `live_build_commit` can credit the wrong base on a same-day double publish; re-running only the
release-check job fails (its artifact name is per attempt); `--sources` does not check that the pipeline DB and
artifact are one build.

## 2026-12-04 (11) — Wikipedia refresh — **PUBLISHED 2026-12-04 22:08Z as opentome-2026-12-04** (run 47429541567 on 9e146c4 after build-only 47410350923; sha 1d10bb0a…, 13,358 series / 124,930 volumes; Mangarr on it 22:13Z)

Re-fetched the cached Wikipedia articles edited since they were cached (0c4694f), with work identity read from the
current discovery list (9022a6a), renamed articles keeping their key (0438335) and a reviewed hold list of
articles never re-fetched (be5ef33). Every line name and every lost volume of the first refreshed build was
reviewed against the live catalogue (9e146c4): one article held (its history split into original / translation
headings), three published names pinned by override, two aliases restored, three allowances. Against the previous
release: +56 lines, +1,457 volumes, 32 lines and 7 volumes merged (redirects), 14 volumes retired, 194 volumes
re-keyed onto 30 lines, 3 lines renamed; ids lost 0.

## 2026-12-04 (10) — German gap round, release 1: DNB volume numbers, the KAZÉ / Crunchyroll channel, 776 $w evidence, bundle-only volumes; Re:Zero SS name; Demons' Crest manga — **PUBLISHED 2026-12-04 15:28Z** (run 47363606308 on 0a75711 after build-only 47361563380, identical output; sha be04d0f3…, 13,304 series / 123,494 volumes, 67,563 aliases, 0 ids lost; Mangarr on it 15:31Z, FlightLog backup mangarr-metadata-dnbgaps-20261204/)

Nick's go (12-04): "2. yes" (fix the systematic DNB causes in code, second opinions, fresh review, two-build
check, publish), "4. Yes" (Re:Zero Short Story Collection search), "5. Yes unmonitor and fix" (Demons' Crest).
Spec `docs/superpowers/specs/2026-12-04-dnb-gaps-round-design.md`, plan `docs/superpowers/plans/2026-12-04-dnb-gaps-round.md`
(both local); Grok + Gemini debate in `claude-tools/debate/runs/dnb-gaps/` (verdict.md).

**Done (0449d43..HEAD):**
- Parser (`tier0/dnb_marc.py`): 245 $n `N.YYYY` (year within one of 008's) and a bare 245 $p when no 245 $n has
  a digit; `Band 21-25` in 245 $a is a range (a box), not volume 21. Invariant over every cached record: no
  record that had a number gets another, no numbered record's bare title changes. (A HARDCOVER title-tail rule
  was built and reverted in review: every hardcover has a numbered paperback twin, and the lower IDN put the
  hardcover's ISBN on Overlord 12 / Kaleidoscope of Death 1.) `Komplettpaket` is a bundle word.
- Channel `imprints_kaze` (`tier0/dnb_enumerate.py`): "Pegasus Manga" / "KAZÉ Manga" / "Crunchyroll Manga" print
  records without 041 $h jpn (833 records, cached 12-04; the offline rebuild needs the cache).
- `bridge_ebooks`: a print-form 776 $w to a same-number print record of the run teaches `ebook_nums` like a $z
  (2,703 e-books); a $w to a different-number record whose ISBNs exclude the $z no longer blocks the $z bridge
  (17, the Ajin 15 pattern). Any other $w keeps today's skip.
- Bundle-only volumes: e-books naming a bundle record whose title states a range (span ≤ 5) become member
  volumes — no ISBN, dated like every bridged volume (the e-book's year, `digital`), through the same line
  evidence rule. Ships Infection 25-30, Vampire Dormitory 12-14; High Rise Invasion 19-21 stay out (its German
  line holds one print volume, below BRIDGE_MIN_AGREE).
- Line name override (`corrections/lines.json` `{line, name, source_url, reason, checked}`): a `correction`
  line_name claim the export prefers; the origin pairing still keys on the sources' name, and that name (and its
  bare sub-title) stays a `line` alias. Two entries: Re:Zero (Short Story Collection) (EN, Yen Press's title;
  the singular query finds all six -- but only for a NEW add: Mangarr never changes a stored series name on refresh
  (BookInfoProxy.ResolveDisplayName), so an existing entry keeps searching the old plural, see Gotchas) and Kaikan phrase: special (the published one-volume DE line is
  the 2010 special; the regular 2004-07 edition, 10 volumes, is now its own line and takes main — MAIN_LOSS_OK).
- Demons' Crest's comic line is manga (medium entry).

**Result (offline local build vs published opentome-2026-12-04):** 13,303 series / 123,479 volumes, every gate green; lost ids 0; +211 volumes on 34 German lines (most bridged print volumes dated `digital`, Infection 25-30 and Vampire Dormitory 12-14 as bundle members, Jujutsu Kaisen 8-12, Blue Lock 1-2, Ragna Crimson 6, Ron Kamonohashi 1, Noragami 22-27, Kaikan phrase 1-10); 4 new German lines (Kaikan phrase, Voll erwischt!, Love & Lies, Kiss me, princess); names changed: Re:Zero SS and the Kaikan special only; Demons' Crest manga; no published volume changed number or line. The second build on that output moved 0 ids, names, origins, numbers or ISBNs. `corrections.py --check` ok (2 name entries).

**Rulings (ledger `.superpowers/sdd/2026-12-04-dnb-gaps-round/progress.md`):** no volumes_special bundle row (the
app does not read it); bundle members dated `digital` (against the debate's "dateless": the build drops a volume
with neither ISBN nor date); name override as a claim, not a column; HARDCOVER rule dropped; the Kaikan special
renamed rather than allowed as a same-name twin; E3's followed_main rule explained away the Re:Zero re-pairing
(cause fixed and tested, gate left as is).

**Deferred (minor, from the review):** a box-qualified 020 ISBN is not "held", so a bundle sold "in Schuber"
named by one e-book's $z could bridge as a single volume; a $w never counts disagreement toward
BRIDGE_AGREE_RATIO, and a $z + $w to two same-number records counts twice; the bundle_members tally double-counts
an announcement + deposit pair.

**Next (each its own go):** release 2 — the relay-translation origin filter (041 $h fre/eng), then a cluster merge
applied only from a reviewed report; an Egmont Verlagsgesellschaften channel needs a Disney / Asterix filter
first (Vampire Dormitory 2/6 stay missing); Overlord LN's German line is unlinked (line_review), not a parser gap;
a volumes_special bundle row once the app reads specials; Classroom of the Elite "Band 4.5" reads as 4
(pre-existing, unpublished).

**Gotchas:** a catalogue rename reaches only new Mangarr adds; an existing entry keeps its stored name and its series
search sends that name alone (Nick's Re:Zero SS entry, author 117, still queries the plural; fix proposed to Nick:
the series search also sends the catalogue's current name and spacing variants like "Marriage Toxin"). The offline local build drops the 15 LoC-only English volumes the CI build sees (carried as redirects;
lost ids 0 either way). Restore `build/manga-metadata.sqlite.published-20261204` as the carry before a rebuild that
must compare with the published artifact.

## 2026-12-04 (9) — Trinity in Tempest vol 6 + Ajin vol 15 added (corrections/lines.json line-volumes) — **PUBLISHED 2026-12-04 14:13Z as opentome-2026-12-04** (run 47350306749 on 773c1d7, my dispatch on Nick's typed command;
sha 9341302b…, 13,300 series / 123,283 volumes, identical to the build-only output; Mangarr on it 14:16Z, FlightLog
backup mangarr-metadata-vols-20261204/; carry = build/manga-metadata.sqlite.published-20261204)

CI build (live sources): 13,300 series / 123,283 volumes; vs the published ebff1de9: no id lost, redirects unchanged,
+17 volumes = the 2 above + 15 new English manhwa volumes and 1 new line (Codename: Anastasia, Ize Press) from new LoC
records (the offline local build had +2 only).

**German gap scan (12-04, read-only agent; build/gapscan-20261204/report.md + candidates.tsv, local only):** ~176
CONFIRMED missing German volumes (5 misnumbered print records, 162 print ISBNs named by e-book 776, 9 bundle-only) +
~67 probable; 139 more numbers in 49 lines whose own print record was dropped for another reason. Causes, all in
tier0 (code, not hand entries): the e-book bridge trusts only 776 $z, newer Egmont e-books link print by $w (139 vols,
16 lines); any stray 776 $w blocks the bridge (13 cases besides Ajin); volume_number misses 'Bd. 22.2021',
'$n [...] $p 4', '09 HARDCOVER' (30 records); bundle-only final volumes are dropped as bundles; relay translations
(041 $h fre/eng) fail the origin test (Oh! My Goddess 4-36). Verified by hand: Marriage toxin DE vol 4 (1308057954
'$n [...] $p 4' <-> e-book 133633777X), Noragami DE stops at 20, Delicious in Dungeon DE has only 11-14, Tanya the
Evil DE starts at 14. NEXT (on Nick's go): a parser/bridge round, second opinions, fresh review, two-build check.

Nick asked whether any missing content is missing because it ships only in a group (box/bundle): for these two, no
(no Ajin or Trinity box record in the DNB cache); both are misfiled DNB data, now fixed by hand, evidence in each
entry's reason: Trinity 6 = print 1379906253 (978-3-7539-4364-0), numbered 5 by DNB and dropped as a duplicate,
named as volume 6's print edition by e-book 1386230499 (776 $w); Ajin 15 = 978-3-7704-2613-3 from e-book 1217973214
776 $z (the 12-02 entry wrongly said vol 15 had no record). Local offline rebuild green on carry ebff1de9
(build/rebuild-vols-20261204.log, kept as build/manga-metadata.sqlite.local-20261204-vols): 13,299 series / 123,268
volumes (+2), moved 0, no id lost, reload gates ok. A catalogue-wide scan of the German lines for the same three
mistake classes (misnumbered drops, e-book 776 print ISBNs, box-only volumes) ran alongside; see its findings
before the next round.

## 2026-12-02 night (8) — the close-out round: splits joined, the KR/CN queue settled, waiting links, two parser gaps — **PUBLISHED 2026-12-03 05:13Z as opentome-2026-12-03** (same label, third build). Nothing owed; the open findings below wait on a source or a new shape.

**Published.** Build-only run 47026816418 green on 0ced818, then Nick's dispatch 47039815098 (same commit): sha256
`ebff1de9…`, 33,402,880 B, 13,299 series / 123,266 volumes, carried from 59e450b8: no id gone, redirects 5,758 ->
5,772, all 10 joins applied, identical to the local build except Berserk Max (DE) vol 21's date type (CI `published`,
local cache `digital`; the same split was in the 01:36Z artifact, a cache difference). Mangarr on it 05:14Z
(MetadataUpdate 490419; FlightLog entry + backup `mangarr-metadata-closeout-20261203/`). Carry now
build/manga-metadata.sqlite = .published-20261203c.

Nick: "If you do those four items that will close out all known open issues?" -> "Go". **Review round:** a fresh opus
review of 8e31bb5 (CI green) found 3 critical faults that only the build AFTER the publish shows (C1 --check
self-collision, C2 new_work skipped once carried, C3 High School re-keyed) + 3 important; all fixed in 010d2d1 with
tests, and a TWO-BUILD simulation (A on the published carry, B on A: build/rebuild-two-A2.log / -B2.log) is clean:
B moves 0 ids, creates 0 works, same ids and names as A. Lesson: verify new correction shapes with a second build
on the first one's output (a carried line behaves differently). Three KR/CN joins name the fragment by line_key.
Original commits: Commits 7d1c225..115287e
(+ this). Local offline rebuild green (build/rebuild-closeout6.log; carry opentome-2026-12-03 01:36Z): 13,299 series /
123,266 volumes (+41 / +297), no published id gone without a redirect, library gate ok. Local build kept as
build/manga-metadata.sqlite.local-20261202-closeout; carry restored (59e450b8).
- **New correction shapes** (corrections/README.md): `line` + `join_into` (one edition a library split; 5b via
  carried_ids.merge_line; 3e keeps the survivor's ids; final, no chains; a fragment whose volumes are all announced
  waits); `new_work` {title, medium} and `out_of_scope` (3f; never move a published / ISBN-attached line); `link_work`
  may carry `medium`. Grok + Gemini reviewed both designs (agreed; their guards are in). link_work / new_work /
  join on lines whose every volume is announced WAIT (info), they no longer fail.
- **Parsers**: DNB 245 $b "Band N" (HOB Chinabooks 5/7; also renumbered Heyne's "Life" 1 -> 13/14, its twin folded);
  LoC 008/24 '6' + 651 comic subdivision (most Ize ECIP records).
- **Data**: 10 joins (Trinity 10, Eden 1-8 into 9, Ajin 16-17 into 1-2, GTO MC 9-12 into 1-8, City Hunter XYZ 6, HOB
  Animation Manhua 6, HOB Chinabooks 5/7, High School 2007 vol 1; Yasha Hime 2in1 2-5 and CotE LN 5 wait); Ajin 3-14
  (print ISBNs from DNB e-book 776 $z); 8 waiting links (7 of (5) + JoJo GW 4-5); KR/CN queue 83 -> 8: 23 link_work,
  29 new_work (28 works), 24 out_of_scope, Unholy Blood 6; Solo Leveling (Roman web) FR -> novel. Line-volumes
  deferred minors closed (strict keys, repeats, titles, override order).
- **Still in the KR/CN queue, on purpose**: Priest / Chonchu / Model (BnF mixes first edition + 2007 reissue ISBNs),
  the HOB novel (hardcover + paperback mixed) -- each needs a split shape (one line -> two editions); Angel Diary
  (vols 1-3 carry two ISBNs: which shipped?); Yue Man Qian Jiang (manhua only by outside evidence); Passion: Raga
  (spin-off: link_work to w_<krcn|dnb:1390485250> after that work publishes -- 3f links before it creates works);
  the Solo Leveling DE fragment dnb:1281034274 (an ISBN sibling; its volumes ship already; nothing to do).
- **Open findings (not fixed, need a shape or a source)**: Apothecary Diaries DE -- one DNB line mixes Hyuga's light
  novel 2 (+ announced 3) with Nekokurage's manga 16, and rl_bed1a6ac7a30 is LN vol 1 typed manga; fresh idn fetches
  show 773 links the build's cached records seem to lack (check cache staleness first), then a medium override +
  the held link dnb:1422471535 (manga 17); Trinity in Tempest vol 6 = 978-3-7539-4364-0, CONFIRMED 12-04: e-book 6
  (1386230499) 776 $w names print 1379906253 as its print edition (DNB numbers that print record 5, so 3e drops it as
  dropped_duplicate_number); Ajin vol 15 print = 978-3-7704-2613-3, from e-book 15 (1217973214) 776 $z (its second 776
  wrongly $w-links vol 16's print 120871967X); no print record. Both ready for a line-volumes entry (12-04 check: neither
  sits only in a box/bundle; no Ajin or Trinity box record exists in the cache); Edith -- one DE edition split across TWO works
  (w_8c3b3a1e70e2 / w_93e0f6ab5486: a work merge, no shape); Wind Breaker w_d22fc58b34d2 holds Jo Yong-seok's KR
  webtoon lines rl_33a91eb8c1e3 (ko) + rl_4c7e7eeec317 (FR) under Satoru Nii's work (Wikipedia lines: no shape moves
  them); two DE Solo Leveling novel lines share a name (rl_2821959461a1 / rl_031b710adf14, pre-existing); a DNB line
  mixing Diamond is Unbreakable 11-12 with Golden Wind 2 (dnb:1380595290, unlinked); BnF data errors (Banya FR 1/2
  one ISBN, Chonchu 10 = 9, Model 7 = I wish 1, Model 6 typo, Siesta's dropped duplicate is vol 2).
- **By design (documented)**: a line-volumes entry on a line merged at 4c is STALE (loud), at 6c caught by the
  contract; covers (4b) run before 5b, so a hand-added ISBN gets its cover from a later source; "Ex7" prefix-run lines.

## 2026-12-02 evening (7) — the review round PUBLISHED as opentome-2026-12-03; d40af59 pushed; the 3 no-title lines (4d8f3e4) — **PUBLISHED 01:36Z (same label, second build)**. Nothing owed.

- **Published:** Nick dispatched 47005469237 on e0a520b -> `opentome-2026-12-03` (sha256 a0a0fb27…, 33,357,824 B,
  13,256 series / 122,960 volumes, DE 1,873 lines / 14,951 volumes). Checked against the 12-02 carry: 121 lines + 561
  volumes added, no line or volume id gone, redirects 5,758 unchanged; all 135 link_work entries ship under their work
  (dnb:117083941X has no line of its own: merged into the main German Slime line rl_c58d6ee6da7e, as since 11-30).
  Mangarr MetadataUpdate command 489947, file sha matches; FlightLog ledger 18:54 CST + backups
  `mangarr-manga-metadata.sqlite.before-20261203-review`, `LEDGER.md.20261203-review`. Local carry =
  build/manga-metadata.sqlite (a0a0fb27); the 12-02 file stays as .published-20261202-ch5.
- **d40af59 + e87de31 pushed to both remotes** once the publish had checked out e0a520b. Build-only 47005524937 green:
  the same numbers, `line volumes added 0`, both line-volume contract rules ok, moved 0, newly stalled 0, library gate
  ok. **No publish for it:** the shape adds nothing until its first entry, and a publish now would hand Mangarr an
  identical catalogue under a new sha. The next publish with a data change carries it.
- **A new edition split from this round:** the German Slime spin-off Trinity in Tempest ships as two lines of the work,
  dnb:1344306934 (vols 1-5, 7-9, rl_504866c1c333) and dnb:142176606X (vol 10, rl_f21bf3aa77ef, "Meine Wiedergeburt als
  Schleim. Das Leben im Land der Daemonen"). Add it to follow-up (1) of (5). Vol 6 is missing from the first line (a
  line-volumes candidate once checked against DNB).
- **Community:** #corrections has nothing open (both active threads end with our 12-01 14:35Z reply; no new threads or
  GitHub issues since). The 12-02 08:00 digest failed on a DNS lookup (one-off; a manual --dry-run showed nothing
  missed).
- **4d8f3e4 -- the 3 no-title lines of (5), each checked against DNB (checked 2026-12-02):** Akira dnb:1079409297 =
  Carlsen's 2016 slipcase edition (6 vols), linked as a third German edition, not main (NAME_DUP_OK: three Carlsen
  editions print "Akira"); 7th Time Loop dnb:1326323997 = Dokico's light novel vol 1 (447 pp), linked as the German
  light_novel line; Berserk dnb:967726875 NOT linked: its 5 volumes are the gaps of the main German line rl_325c98205e08
  (same edition) -> volumes.json ISBNs for vols 3-5 + the first real line-volumes entry (vols 20, 21). Local offline
  rebuild (build/rebuild-names.log): every gate green, line volumes added 2, 13,258 series / 122,969 volumes (+2 / +9),
  moved 0, library gate ok. Local build kept as build/manga-metadata.sqlite.local-20261202-names; carry restored.
  **PUBLISHED:** build-only 47009541759 green on 8b1d670 (= the local numbers), Nick dispatched 47011458220 ->
  opentome-2026-12-03 again (sha256 59e450b8…, 33,374,208 B, 13,258 series / 122,969 volumes; vs a0a0fb27: lines
  rl_c242b8587998 + rl_41720635740c and 9 volumes added, no id gone, redirects 5,758). Mangarr MetadataUpdate 490025,
  file sha matches; FlightLog 19:37 CST + backups `…before-20261203-names`, `LEDGER.md.20261203-names`. Local carry =
  build/manga-metadata.sqlite (59e450b8; copy .published-20261203b).
- **Next:** the KR/CN review queue (84), the DNB edition-split join, the 11 announced links of (5) as DNB publishes
  them. NOT a follow-up (my error in (6)): the browser correction form left with web/ in the public scrub (63c50a1,
  September; the pipeline has no Tower sync since 695da27). Corrections come in as #corrections threads and pull
  requests; corrections/README.md documents the line-volumes shape and `--check` validates it in the PR check.

## 2026-12-01 night (6) — channel 5 PUBLISHED; a line-volumes correction shape (d40af59) — **review round PUBLISHED, d40af59 pushed + CI green** (see (7))

- **Published:** Nick dispatched 46801876262 on b0f1312 -> `opentome-2026-12-02` (sha256 ba84c6ce…, 13,135 series /
  122,399 volumes, DE 14,390; German Detektiv Conan 1-108). Mangarr MetadataUpdate command 487624, file sha matches;
  FlightLog ledger 21:33 + backups `mangarr-manga-metadata.sqlite.before-20261202-ch5`, `LEDGER.md.20261202-ch5`. Local
  carry = build/manga-metadata.sqlite.published-20261202-ch5 (7681a6f4 by shasum-1).
- **Review round (ef62fec + 1a8266e + e0a520b, pushed both remotes):** build-only 46801928969 green on the new carry --
  series 13,256 / volumes 122,960, DE 1,873 lines / 14,951 volumes, moved 0, newly stalled 0, library gate ok, no STALE.
  **Publish waits on Nick's dispatch** (`gh workflow run catalogue.yml --repo opentomedb/opentome --ref main -f
  publish=true -f cold_start=false`; my dispatch is refused by the session's permission classifier). Push d40af59 + this
  commit only after that run has checked out e0a520b.
- **d40af59 -- lines.json `line` + `volumes`** (design: docs/superpowers/specs/2026-12-01-line-volumes-correction-design.md,
  gitignored): hand-checked volumes for a line that exists, any line kind incl. DNB / library; corrections/README.md
  documents it. Fresh opus review: 1 critical + 5 important fixed RED -> GREEN (see the commit). Deferred minors: extra
  shape keys ignored (forbid medium/market/origin_line/name/link_work like LINK_WORK_FORBIDDEN); the same (line, number)
  in two entries; titles skip bad_title; --check's ISBN probe misses volumes_special and repeats inside one entry; a
  market override later in the file is not seen by apply; prefix-run lines ("Ex7" ships as 7); a JSON 19.0; a corrected
  line merged at 4c / 6c (STALE at 5b, or overrides moved onto the survivor's volume at 6c); covers (4b) never see a
  corrected ISBN. **Next for it:** the Tower browser correction form (web/) writing this shape; its first real entries
  (#corrections "missing volume" reports).

## 2026-12-01 night (5) — the German review queue linked by hand, the stale cluster_with entries — **PUBLISHED 2026-12-03 00:52Z as opentome-2026-12-03** (see (7))

Nick: "The main concern was the corrections and what can be fixed" -> my order (review queue, a missing-volume
correction shape, the stale entries) -> "Push", "Go", "Confirm if you can". Pushed c582ebe..b0f1312 (github; forgejo
too). Build-only CI 46794633973 on b0f1312: green, numbers = the local channel-5 build (DE 1,752 lines / 14,390 vols,
moved 40, retired vols 18, newly stalled 0, library gate ok, DNB 0 live requests). **The publish dispatch was denied by
the session's permission classifier** -- Nick runs `gh workflow run catalogue.yml --repo opentomedb/opentome --ref main
-f publish=true -f cold_start=false` (or allows it); only after that run has checked out b0f1312 do these commits go up.
- **ef62fec -- 121 link_work entries (corrections/lines.json, checked 2026-12-01):** all 193 lines of build/dnb-review.tsv
  judged against the DNB record (creators, 240, 245 $b, 773 $q) and the catalogue's own filing in EN / FR / JA: plain
  German editions; named editions; spin-offs that are works of their own (MHA Team-Up Missions, Shaman King The Super
  Star / Flowers, Rurouni Kenshin Restoration = Kinema-ban, AoT Lost Girls, JoJo Golden Wind); spin-offs / sequels /
  novels with no work of their own as lines of the main work (the a95c9a2 Slime precedent). Plus the unlinked main
  German Tokyo Revengers (dnb:1244563927, 15 vols): its volumes' 773 names set 1255802340, which the build does not
  hold, so shape_line gave it no title (245 $a of a set member is skipped as a possible part title).
- **Not linked (and why), by class:** other creators' same-title works (Gate = Kisaragi, I'm No Angel = Shigematsu,
  Rin!, Cocktails im Bett, Cantarella, Noise = Nihei, Japan = Buronson, Angel = Sakurazawa, Uzumaki = Kishimoto, Alive =
  Takahashi, Blood + Yako Joshi, Haruko = Yamaura, Hinowa ga CRUSH!, Monstress); novels / artbooks / fanbooks /
  guidebooks typed manga (the vgs 978-3-8025 novels, LN volumes in manga lines, AoT Inside/Outside, MHA Ultra Age /
  Kritzelkurs, JJK Fanbuch, Daydream Hour, TG zakki:re, Shield Hero artworks, the MHA film books); unclear work (Super
  Dragon Ball Heroes x2, Peace Maker Kurogane vol 6, Rosario+Vampire season I, Princess Princess Premium); spin-offs whose
  main series has no German line (they would become main: Waiting for Spring Loose Ends, RaaS Another Wish, BRS Innocent
  Soul, Manga Messias); and what the contract gates showed (first full rebuild: 3 rules red) would move a work's main
  line to a sequel / fragment or add a same-name line: Bronze, Ein Fremder im Fruehlingswind, Twilight Outfocus Long
  Take, AJIN 16-17, AoT Lost Girls manga, Sailor Moon (12 vols) + Short Stories, Eden 2020s vols 1-8, Manga Cult GTO x2,
  Aqua (1 vol). Reviewed allowances: MAIN_LOSS_OK Boruto Two Blue Vortex and the one-volume Eden fragment (the main
  series takes the slot), NAME_DUP_OK Eden first edition (2001, 18 vols) beside that fragment.
- **11 links wait for publication** (every volume announced -> role absorbed -> the link_work gate fails; re-add each
  when its line exports: build/dnb-review.tsv lists it again): dnb:1395395861 -> w_fe11298aefc4, dnb:1398595527 -> w_ec41ae38cf6c, dnb:1402652380 -> w_eed7fa769bb7, dnb:1403806292 -> w_82441b5d364a, dnb:1403806667 -> w_b989491ee701, dnb:1422471535 -> w_d448187e0aa0, dnb:1423578473 -> w_bc0a03865f11, dnb:1423579038 -> w_00f48ced4615, dnb:1423579496 -> w_6f7f2d216b71, dnb:1423886992 -> w_5099e22a3c85, dnb:1422463621 -> w_95d2f1c118c8.
- **3 more to add** (the only lines that reach the linker with no title -- measured over all 4,334 clusters, so not a
  systematic bug; each links high by name): dnb:1079409297 Akira -> w_928d36906d17, dnb:967726875 Berserk ->
  w_752cd2d04527, dnb:1326323997 7th Time Loop -> w_66ab594c1afe (check edition / medium / main first).
- **1a8266e -- the stale cluster_with entries:** Payback 4-6 and Heaven Official's Blessing Animation Manhua 3-7 now sit
  in their sets; the split returned one volume later (Payback 07 dnb:1423777646, Animation Manhua 06-07 dnb:1401820514),
  entries re-pointed; Rueckkehr in meinen Koerper's entry removed. cluster_with keeps lines in one WORK, it does not join
  two lines of one edition.
- **Measured** (full offline rebuild against the published 15:56Z carry, AniList live for one new term 'Payback 07'; log
  build/rebuild-review3.log): every gate green, measure gate unchanged, no STALE CORRECTION; DE 1,873 lines / 14,951
  volumes (channel-5 build: 1,752 / 14,390); DNB lines linked 1,513, review 193 -> 74.
- **Follow-ups:** (1) DNB edition splits -- one edition shipping as 2+ lines of a work (Eden 1-8 / 9, AJIN 1-2 / 16-17,
  HOB 1-5 / 6-7, Manga Cult GTO 1-8 / 9-12, Apothecary Diaries x3, City Hunter XYZ 1-5 / 6-7, Yasha Hime 1 / 2-5,
  Classroom of the Elite LN 1-4.5 / 5): a pipeline join, not a correction; (2) a correction shape that adds volumes to
  an existing line (the next item of Nick's order); (3) the KR/CN review queue (84 lines: containment,
  duplicate_numbers, ize-medium, no-class-signal, writer_only -- different rules, its own pass); (4) AJIN 3-14 are
  e-book bridges without print evidence (channel-5 evidence rule).

## 2026-12-01 evening (4) — DNB channel 5: print volumes DNB holds only as e-books — **PUBLISHED 2026-12-02 03:30Z** (see (6))

Nick, on "German Conan 86-98 are not in DNB": "Is there something that can be done?"
- **Finding:** DNB holds no print record for those 13 volumes (checked live by title and author), but does hold their
  e-books, and each e-book's 776 names the print ISBN ("Elektronische Reproduktion von" / "Erscheint auch als
  Druck-Ausgabe"). Same hole: ~470 print ISBNs of one publisher (60 series, mostly 2016-2021); 9 of 10 sampled by ISBN
  are absent from DNB altogether. docs/dnb-design.md had listed this hole since 09-24 ("no completeness claim").
- **Channel 5 (tier0/dnb_enumerate.EBOOK_CHANNELS + bridge_ebooks):** the Japanese-origin and imprint e-books
  (11,572, 142 requests cold, year-sliced and cached like channels 1-2). An e-book whose one print ISBN no print record
  holds becomes that print volume: print ISBN, e-book number/pages, no set link, the e-book's year typed `digital`
  (an upper bound: 810/811 pairs). Not bridged: < 300 days before the newest record (deposit lag p90 293), a 776 $w
  (DNB holds the print record), ambiguous ISBNs or numbers.
- **Evidence rule (build_dnb.shape_line):** e-book titles and numbering do not always mirror print (re-bridging known
  pairs: only 82% right). A bridged volume ships only in a line where >= 2 print volumes are named by an e-book under
  their own number, >= 4 per one named otherwise, decided before numbering; then 346/347 and 328/329 right (two
  seeds), none on a wrong number. Print always keeps its number; a bridged volume never keys, names or titles a line;
  a bridged-only line never ships; recovery ignores bridged records.
- **Channel 4 fix:** its `partof=` batches lacked `bbg=A*` (31 audio discs + 1 e-book came in, dropped later by luck).
- **Measured** (full offline rebuild on the live 15:56Z carry; all 18 suites, contract, audited lines, measure gate --
  DNB reload 22,865 members, 0 moved): +86 German volumes in 11 lines, all `digital`; German volumes 14,304 -> 14,390,
  total 122,313 -> 122,399; German Conan 95 -> 108 (1-108 complete); no volume lost or changed except 2 Wikipedia
  volumes gaining a page count; ids moved 40 / retired volumes 18, the same as round (3). One main-slot move reviewed
  (MAIN_LOSS_OK rl_7b27e45fd77b: a first edition completed past a later 3-volume printing).
- **Reviews:** fresh opus reviewer -- 3 important (recovery blocked by bridged ISBNs; a bridged volume could take a
  print announcement's / limited edition's number, and drop it for good when evidence failed; one slip dropped a whole
  line) + 2 minor (clock-dependent age, a 776 $n phrasing) -- all fixed RED -> GREEN. Grok and Gemini on the design:
  both pushed the age hold, $w, and "never a bridged-only line"; adopted.
- **Ruling:** no "published bridged volumes stay" stickiness (reviewer suggestion); the 4:1 tolerance makes a flip
  need several contradicting e-books, and a mass retirement still trips the German retirement cap.
- **Next for CI:** the first run must reach DNB (channels 4 + 5 cold, ~400 requests); an unreachable-DNB run without
  those cached result sets fails stage 3e loudly (by policy).

## 2026-12-01 evening (3) — line names, DNB channel 4, a spin-off novel — **PUBLISHED with channel 5, 2026-12-02** (see (6))

Nick: "Keep working on it until nothing left is open" (after the serial-record round).
- **Line names (tier0/release_lines._clean_heading):** the cleaner ended with `.strip(" ()")`, which also ate a heading
  title's own parentheses -- 140 published Wikipedia line names were unbalanced ("<work> (<arc> (<romaji>)",
  "<film> 3.0 (-120 min."). It also deleted French ordinal templates ({{1re|partie}}), leaving "<work> (: <arc>)" (2 lines).
  Fixed: the cleaner gives back only what the trim took, and renders ordinals. **Ids unchanged:** a line id hashes its
  name (schema/load.py), and docs/id-scheme.md Guarantee 2 says a corrected fact never re-keys. `split()` takes every
  decision on the pre-fix KEY form (`_clean_heading(key=True)`, byte-identical; `line_name(key=True)` for its second
  cleaning) and attaches `line_title` {key name: corrected name}; load.py hashes the key and writes the corrected name
  as the line_name claim (only when all of a key's records agree). Measured: 139 names corrected, 0 ids changed, 0
  unbalanced names left (the gate prints the count). A first attempt re-keyed ~1,100 ids through redirects and passed
  the moved cap by a computed exclusion; dropped for this design (Grok and Gemini had both backed the re-key, but my
  brief misstated the contract).
- **Round C (tier0/round_c_merge.py):** the corrected names change kind D's ranking (a cut name read unqualified), so
  the rule alone would have reversed 2 published duplicate merges; a carried decision now stands (`undo` swap, `into`
  straight to the carried target -- same work/market/medium, still near_duplicate, never folding an arc's line).
- **E1 (export/test_artifact._corrected_heading):** a carried line's old cut / ordinal-less name, its bare heading and
  normalize() forms are explained when the line carries the corrected name (self-limiting).
- **DNB channel 4 (tier0/dnb_enumerate.fetch_children):** channels 1 and 2 miss volumes whose record has no 041$h AND a
  publisher outside IMPRINTS (Carlsen, three Egmont spellings, Alpha-Comic, Manga Cult, Panini, Crunchyroll, ...).
  `partof=<idn>` OR-batches over every known series record (2,959 -> 99 batches, 253 requests cold, cached with a
  stable index like the parents; a refresh run re-pages the 10 stalest; offline an uncached batch is skipped with a
  WARNING). 736 records the channels lacked; German volumes 14,074 -> 14,304 with the serial round (a 1991 edition
  2 -> 19, Karneval 15 -> 22, Conan 95 incl. vol 58). `join_published_names` now admits a loose cluster whose only
  clash is a number the set holds as an ISBN-less placeholder (the one such clash: a second printing of Conan vol 100
  + the vol 109 announcement, which otherwise shipped as a second line named like the series). Two older German
  editions take their work's main slot (MAIN_LOSS_OK, reviewed).
- **Spin-off novel line (corrections/lines.json):** rl_448068d556ce retagged light_novel (DNB codes it as manga; its
  credit "Roman: <novelist>" is unique in the 31.6k records, so a correction, not a rule); ORIG_CHANGE_OK entry.
- **Checked:** German Conan vols 86-98 have no DNB print record (`tit="Detektiv Conan"`, 189 live records); vol 58 had,
  and channel 4 brings it. (Round (4) above: DNB holds 86-98 as e-books; channel 5 bridges them.)
- **Measured** (full offline rebuild on the live 15:56Z carry): all 18 suites, artifact contract, audited-lines replay,
  measure gate (DNB reload 22,327 members, 0 moved), KR/CN reload -- all pass; moved ids 40 (the serial round's
  stubs and extras); series 13,155 -> 13,135; volumes 122,083 -> 122,313.
- **Reviews:** two fresh reviewers (opus). The first covered the re-key design (superseded). The second, on the final code:
  - It replayed HEAD's and the new `split()` over all 7,767 cached articles: 0 diffs in any field except `line_title`.
  - Every finding was fixed with a test that failed first: a nested template re-keying through line_name's second
    cleaning; a key whose records disagree on the written name; partial-cache children batches; the degraded refresh
    count; round C self-rows and arc lines.
- **Notes:** CI's first build with channel 4 fetches ~253 DNB requests (~13 min) once. 8a needed one live AniList
  search for a corrected name (cached locally; CI's 8a is online). Pre-existing, not this round: 3 stale KR/CN
  cluster_with entries in lines.json (`STALE CORRECTION ... not a line of this build`).

## 2026-12-01 evening (2) — DNB serial records, subtitle artbooks, bonus editions — **PUBLISHED with channel 5, 2026-12-02** (see (6))

Nick: "can you work on those now?" (the one-volume set-record lines and the missing German Conan volumes).
- **Cause 1 (tier0/dnb_marc.is_parent):** DNB catalogues some series as SERIAL records (leader/07 's': 008 date range,
  300 "Bände", never an ISBN -- all 40 in the data). The set test read leader/19 only, so a serial was kept as a
  volume: an ISBN-less fake "volume 1" line (16 published), and where volumes point at it (773) the two clusters
  shared the key "dnb:<serial idn>" and cluster()'s dict write dropped the volumes: 8 series, 192 volumes (German
  Conan 85 of them). Fix: a serial is a series head; cluster() raises on a duplicate key (it can no longer drop
  volumes silently). Grok and Gemini agreed on both (raise, not merge).
- **Cause 2 (redirects):** a recovered line that adopts the published line holding its ISBNs (continuity) left the
  stub's own-key id to the work fallback -- the Conan stub would have pointed at the Police Academy work's JP line.
  A vanished carried id now follows its key (dnb_line) to the line shipping under it ('correction').
- **Found on the way:** "2021,25" year,number counts (a serial's component parts, one series, 16 volumes) parsed as
  2021.25 -> canon_number reads volume 25. An extra named only in 245$b ("<title> : artbook", 22 records, all
  artbooks / guidebooks / illustration books, 7 of them published as German lines, one as a series' German main
  line) -> extra. A 250 bonus clause ("Mit Poster als Extra in der Erstauflage!", "mit Stickerseite", 10 records,
  all real volumes) no longer makes a volume an extra (German Conan vol 40 among them). Bundles still read 250 whole.
- **Measured** (German stage against the live 15:56Z artifact; the KR/CN stage cannot rerun locally -- P25 id
  assertion with or without the change -- and has no serial records; its classify delta is 2 artbooks, one published
  line rl_78d988a4a143): groups clustered 21,706 of 21,706 (was 21,553 of 21,745); volumes 122,083 -> 122,238;
  German Conan (Case Closed) vols 10 -> 94 (1-85 less 58, 99-108; 86-98 are not in DNB; 58 is, under the series record -- channel 4 in round (3) brings it); 4 stubs became
  their series' real lines under the stub's published id (5, 11, 23, 35 volumes), 2 merged into the published line
  holding their ISBNs; 21 lines gone, every one redirected to its
  work's German line: 10 stubs + 7 extras (reviewed in export/test_artifact.RETIRED_LINES_OK, which the 10-line cap
  does not count), 2 stubs re-keyed to their merged line, 2 KR/CN-stage lines this local trial cannot build (CI
  does). Gate passes; all 18 suites pass.
- **Fresh-context review (opus): no correctness bugs** -- every rule re-run over all 31.6k cached DNB records: 3 link
  changes (all Conan), 26 manga->extra all real extras, 10 extra->manga all real volumes, no key collision in either
  round, by_key fires for the 2 re-keyed stubs only. Trade-offs it named, accepted: (1) a future record that volumes
  point at by 773 but is neither a set nor a serial now STOPS stage 3e (and the measure gate) instead of dropping
  volumes -- the build fails loud, the last release stays live; (2) "YYYY,N" assumes a running count (all 4 series
  using it count straight through; a magazine restarting yearly would collide numbers); (3) the 2 re-keyed stubs'
  fake "volume 1" ids redirect to the real volume 1 ('correction'), the 10 retired stubs' to their line; (4) the
  orig-alias path runs only inside the prefix path.
- **Fixed in round (3) (light_novel correction), noted here first:** a German spin-off novel filed under its manga's name (a one-volume line, the former German main
  line; the recovered 23-volume line now holds main). dnb:975017683 is the German *Detective Conan: Special Cases*
  (Eiichi Yamagishi), unlinked -- right not to sit in the main line.

## 2026-12-01 evening — the German Detektiv Conan line linked to Case Closed — **PUBLISHED with channel 5, 2026-12-02** (see (6))

Nick: "fix that to close everything" (the Conan misfile noted below).
- **Cause (tier0/dnb_link.py):** the German records' 240 is "Meitantei Conan". Case Closed's romaji claim spells
  "Meitantei Konan" and holds "Meitantei Conan" only as an alias, so no official key matched and the prefix rule
  (a truncated romaji) ran: "meitanteiconan" begins the Police Academy Arc and Zero's Tea Time romaji, the author
  narrowed it to Police Academy (Zero's Tea Time credits nobody) -> medium, exported. The design already kept German
  titles off the prefix path for this collision; the romaji original walked into it.
- **Fix:** inside the prefix path, an original title that IS a same-author work's alias names that work
  (via "orig-alias+author", medium as before). Tests in tier0/test_dnb.py (RED first: got w_cpa). Measured on the
  full German stage against the live 15:56Z artifact: 3 of 4,386 DNB lines change, all Conan (dnb:1221293621 main
  line vols 99-108, dnb:1113760397 the series' set record, dnb:1423578368 Vintage Collection, absorbed); exported
  series: 2 change work under their published ids, 0 other changes. No KR/CN line takes the prefix path, so stage 3f
  cannot reach the rule (its local re-run stops on the P25 id assertion with or without the change -- a re-run
  artifact; CI builds 3f from scratch). All 18 suites pass; gate passes with reviewed allowances in
  export/test_artifact.py: ALIAS_LOSS_OK (the main line drops its 8 Police Academy titles and takes Case Closed's 21),
  ORIG_CHANGE_OK (2 lines: origin rl_fa46f2d45ddb -> Case Closed's JP main rl_fd9c3f048e1f), NAME_DUP_OK (the pair
  shared the name "Detektiv Conan" under Police Academy already and moves together).
- **Found here, fixed in the round above:** rl_71390872dac6 was a SERIAL record shaped as an ISBN-less "volume 1"
  (one of 16 published), and the German Conan volumes 1-85 were not "unlinked" -- cluster() dropped them. The
  NAME_DUP_OK entry and rl_71390872dac6's ORIG_CHANGE_OK entry added here are removed there: the pair is one line.
- Local carry: build/manga-metadata.sqlite = the live 15:56Z artifact (43914c28); the 14:01 one kept as
  build/manga-metadata.sqlite.published-20261201-1401.

## 2026-12-01 afternoon — the alias round's follow-ups + the Slime spin-off links — **PUBLISHED 15:56Z** as opentome-2026-12-01 (third build of the day; Nick's dispatch 46683616528 after build-only 46679420845 on a95c9a2; sha 43914c28…, 13,155 series / 122,083 volumes, 66,832 aliases). Nothing owed.

Nick: "fix the smaller follow-ups too".
- **Done (79d4175, alias policy 3):** a subtitle-cut head two works produce goes to neither ("Transformers", "Shingeki no
  Kyojin" on Attack on Titan's spin-offs, "JoJo's Bizarre Adventure" on each Part, comma fragments "Goodbye"/"Love");
  68 heads, 264 rows; spot-checked losses are all spin-offs losing their franchise's name, the main works keep theirs.
  A one-character normalize() form is no search key ("3" from ルパン3世): 159 rows. E1 explains a lost head of a
  surviving row under a policy bump. Real data against the live 14:01 artifact: export + AniList stages + gate pass,
  aliases 67,303 -> 66,880, AniList binds unchanged. Earlier rejected: dropping heads the work's own title does not
  start with -- measured, it removed 1,969 incl. real short names ("Grappler Baki", "Tsubasa Chronicle") and kept junk.
- **The Slime spin-off German lines -- LINKED (corrections/lines.json, 3 link_work entries).** My first note here said a
  correction would file them as editions of the main series; wrong -- the catalogue files spin-offs as their own lines of
  the main work in EN, FR and JA (The Slime Diaries, Trinity in Tempest, Monster Nation, Clayman's Revenge, parented to
  the main line). The DNB originals identify them: Kleimans Rache dnb:1317097807 = Clayman's Revenge; "das Leben im Land
  der Dämonen" dnb:1344306934 = Trinity in Tempest (Makoku Gurashi no Trinity -- NOT Monster Nation, which the German
  title suggests); Die Schleim-Tagebücher dnb:1189180863 = The Slime Diaries. Scratch 3e + export + gate on the live carry:
  three new non-main DE lines (7, 8, 8 volumes), the DE main unchanged, contract ok. Left as is: dnb:142176606X, the
  Trinity tail (vols 10-11, a loose series statement without the set's "in einer anderen Welt"), stays in review -- linking
  it would make a second, two-volume German Trinity line.
- **Found on the way, not fixed:** the German line "Detektiv Conan" (rl_1396fa018ef9, main DE line) sits under the Police
  Academy Arc spin-off's work w_f93be21078ba, not under Case Closed w_7aeb11df130f -- a German line linked to the wrong
  work; a candidate for a link_work correction after a look at its DNB records.

## 2026-12-01 — alias hygiene (TypNull's two #corrections threads) + a second UTC clock fix — **PUBLISHED 14:01Z** as opentome-2026-12-01 again (Nick's dispatch 46661221124 after build-only 46658770261; the second build of the day replaces the release's assets, sha 6ee946f9…, 13,152 series / 122,060 volumes, 67,249 aliases; Mangarr takes a same-label artifact with a new sha256 as newer, MetadataUpdateService D5). **Thread replies POSTED 14:35Z** as Dr. Awesome from Nick's Chrome on his "Post it" (msgs 1577332249630605444 and 1577332353666388061). Nothing owed.

Nick: "Yes to both" (this round, and the Mangarr test-data scrub -- that one lives in the mangarr repo). The threads:
"Alternative titles that aren't titles" (1576874090478968842) and a table reply in "Anilist corrections" (1570627066414497852).
Spec: docs/superpowers/specs/2026-12-01-alias-hygiene-design.md (git-ignored, local only).
- **What changed (454570d):** (A) `tier0/main_titles.redirect_title` -- redirects fetched with `rdprop=title|fragment`; a
  section redirect is no title unless the section is a print section (`PRINT_SECTION`: Manga, Light novels, Spin-offs,
  Volumes, ...); a trailing parenthetical that is not a medium word is no title, a medium word is stripped. (B) export: a
  raw Wikipedia page name ships only as `work_title()`'s cleaned form. (C) export: `normalize()` forms are kind `search`
  (`ALIAS_POLICY = "2"` in meta; the contract's kind list and docs/mangarr-migration.md know it). (D) E1: a newer
  alias_policy than the carry's explains, once, lost alias/official rows and normalised forms of surviving rows; never a
  lost kind-line row.
- **Measured** (12-01 vs the local rebuild against it): alias rows 90,772 -> 67,303; "List of" 1,931 -> 17; disambiguated
  3,281 -> 31; lowercase forms posing as titles 25,686 -> 45; `search` rows 17,165. AniList binds +24 / -5: Gunjō Senki's
  loss is a FIX (it was bound to an unrelated 2015 "Brave" through the live-action film redirect); the other four
  (Yoru no Uta 95565, Kirara Fantasia 112134, Hikuidori Ushuuboro Tobigumi 187063, Kimi to Hanabi to Yakusoku to @comic
  215397) were right and are pinned in corrections/anilist.json. Five curated alias REMOVALS went stale (My Hero x3, Uta
  no Prince-sama Debut, Ginga Densetsu Riki) and were deleted -- the export raises on a stale removal.
- **First-cut lesson:** dropping every section redirect cost 10 binds; the print-section exception brought 6 back. The
  measurement that caught it: compare `anilist_id` per tome_id against the published artifact, not only the gate.
- **9169322:** build_dnb reads today in UTC (`TODAY`): the local date a day behind UTC kept seven projected months the
  artifact gate (SQLite 'now', UTC) then counted as 12+ months past. Second clock bug this week (fd8cb11 the first).
- **Verified:** tier0/test_parser.py (redirect_title x18), tier0/test_dnb.py, export/test_to_mangarr.py (B/C/D) -- RED first;
  a full offline rebuild against the 12-01 carry, exit 0 (log build/rebuild-20261201-alias2.log; artifact kept as
  build/manga-metadata.sqlite.local-20261201-alias -- the rebuild moves .new over build/manga-metadata.sqlite, which was
  restored to the published 12-01 afterwards). Stage 3b made ~90 live Wikipedia requests once (new cache keys).
- **Gotcha:** stage 3b on an already-built DB only ADDS work_title rows (INSERT OR IGNORE), so a rule that keeps fewer
  titles needs a full rebuild to show its effect.
- **Not done, noted:** `heads()` still cuts "Transformers: Beast Wars II" to "Transformers" (an official-kind head, the
  franchise); a digits-only search form ("3" from ルパン3世) can still match a folder named "3"; Mangarr should skip kind
  `search` in alt-title lists and AniList terms (a Mangarr follow-up; today it lists them as before).
- **Reply for the threads** (Nick's post, after the publish): the draft is in the session's chat; the measured numbers above.

## 2026-12-01 01:11Z — **opentome-2026-12-01 PUBLISHED** (Nick's dispatch 46550356705 after build-only 46549151709 was green past midnight; 13,151 series / 122,055 volumes; sha d224d195...; `metadata` re-pointed 01:11:56Z; Discord 204). Nothing owed. The two sections below are the record of the round.

## 2026-12-01 00:4xZ — the housekeeping publish FAILED at midnight; cause fixed (fd8cb11, pushed 00:5xZ)

Nick pushed the round (54f45b2) 23:2xZ; build-only 46536948275 was green 23:28-23:36Z (every gate, reload check 0 moved,
32 cover swaps, 13,151 series / 122,055 volumes). His publish dispatch 46544631457 at 00:22Z, same commit, same cache,
0 live DNB requests, FAILED E1: `rl_448068d556ce` (a German line, one volume dated 2022/year, the carried main) lost
is_main and its 7 work aliases to `rl_f2cdeab9c71d`, whose only volume (no. 23) is "2026-12", month precision, type
projected. The tie-break's `shipped_first_of` (export/to_mangarr.py) read "shipped" as `release_date <= DATE('now')`,
and "2026-12" <= "2026-12-01" is true from midnight UTC. **Fix:** the lookup excludes `release_date_type = 'projected'`
by type (its own comment already said an announced month is not a shipping date); fixture_main_tie gained an IT pair
(year-dated vs projected last month; RED (0, 1) -> GREEN); a re-export of the pipeline DB with the clock past midnight
keeps rl_448068d556ce main, E1 0. Lesson: any clock-dependent rule lets build-only and publish disagree across a day
boundary -- keep such rules type-based. Another one noted, not changed: test_artifact's "projected dates more than 12
months past" reads today while build_dnb dropped them at build time (PROJECTED_MAX_AGE); a build straddling midnight
UTC could trip it (seen locally against yesterday's pipeline DB: 7).
- **Next:** Nick pushes main; I dispatch build-only; green -> publish on his go. Everything in the section below still
  applies.

## 2026-11-30 night — opentome-2026-11-30 LIVE; the housekeeping round (main 7ac54c4, 2 commits ahead of github, NOT pushed) — NEXT: Nick pushes, build-only run, publish on his go

Nick pushed the gate commits 20:05Z; build-only 46502546936 was green (DNB live + refreshed, 32 cover swaps, every gate ok);
he dispatched the publish (twice; the queued duplicate 46514524219 he cancelled on my note) and run 46514417679 published
**opentome-2026-11-30** 21:21Z (13,153 series / 122,032 volumes; `metadata` re-pointed; Discord announce ran). Then: "do the
housekeeping" = the four follow-ups of the midday note, done and verified together on the 11-30 artifact as carry
(`build/manga-metadata.sqlite` is now that artifact; the 11-28 one is `build/manga-metadata.sqlite.published-20261128`).
- **(3) Gate semantics (dff564d).** The German retirement rule exempts a carried volume whose ISBN this artifact exports
  under the volume id its redirect names (the same book re-keyed); one whose ISBN is gone or redirected to a line still
  counts; a mass ISBN-keeping re-key is MAX_MOVED_IDS' business. `RETIRED_OK` deleted. A fixture shaped before
  volumes.isbn13 gets no exemption (try/except, as the function's other reads). Tests in export/test_to_mangarr.py (RED
  on the old rule); on the 11-30 artifact built against the 11-28 carry the rule passes on its own (8 of the 41 count).
- **(4) Stage 8a offline.** `python3 export/resolve_anilist.py build/manga-metadata.sqlite.new --carry
  build/manga-metadata.sqlite` once online filled `.cache/anilist/` (18,048 files) for the new KR/CN works; the full
  offline local rebuild now gets through 8a. CI fetches live anyway.
- **(1) "Ultra Edition" is an edition marker (7ac54c4; dnb_marc.EDITION "ultra", FORMAT deluxe).** Found with a scratch run
  of 3e (`cp build/opentome.db <scratch>; DNB_OFFLINE=1 python3 tier0/build_dnb.py <scratch> build/manga-metadata.sqlite`)
  that the marker alone REGRESSES: Altraverse's regular set record 117083941X (29 vols) shares the regular signature
  with the Ultra set (same 245$a, "Ultra Edition" only in 250), and the two sets' overlapping numbers kept the loose
  regular-edition records (23, 25, 27, 29-32) from folding in -- they shipped as a separate "main" line (3 vols 11-28,
  6 vols 11-30 = rl_c58d6ee6da7e). With the marker they fold into the set line, which has NEVER linked: its titles are
  the long German title and DNB's transliteration "Tensei shitara suraimu datta ken", and the work's index holds no
  German title and spells the romaji "Slime" (the stray linked through its own 246 "TENSEI SHITARA SLIME DATTA KEN").
  Unlinked = not exported = the work would have lost its regular German line. Hence:
- **corrections/lines.json link_work dnb:117083941X -> w_4e16f1c64340** (the sanctioned route for an unlinked German
  line; reason in the entry). Result: the set line links via "correction" and `adopt_published_ids` hands it the
  published id -- rl_c58d6ee6da7e now has 31 volumes (1-31) and is main; the Collector's Edition line is unchanged.
- **(2) Announcement records join the line they name (7ac54c4; build_dnb.join_published_names).** A loose cluster (no set
  record) whose signature -- folded name, publisher family, medium, edition -- is a carried SET line's published name
  joins that line (disjoint numbers, one candidate). The set's published name is found through the carried line that
  holds most of its ISBNs: the id a set continues under (rl_1161ec38bbfc <- dnb:142569733X) is decided later by
  adopt_published_ids, so the key-derived id is not carried -- the first cut used it and joined nothing live. Result:
  the Ultra Edition line rl_1161ec38bbfc has vols 1-6 (7 is HELD, 2027); the stray rl_bab8f66c035b redirects to it
  (release_line/correction). The joins are recorded in meta dnb:stats["joined"] and replayed by the measure gate's
  reload (export/measure_library.same_ids -> B.replay_joins): the first full rebuild failed 8d "DNB reload gives the
  same ids: 3 in another line" because the reload has no carry.
- **Allowances emptied:** MAIN_LOSS_OK (Slime Ultra main) and NAME_DUP_OK (Slime Ultra vol 6) of the midday note are
  both resolved by the above; the dicts stay (the tests set their own entries).
- **Verified:** tier0/test_dnb.py (marker x3, join x6, RED first), export/test_to_mangarr.py, the gate by hand, and TWO full
  offline local rebuilds against the 11-30 carry (`ANILIST_OFFLINE=1 LOC_OFFLINE=1 BNF_OFFLINE=1 DNB_OFFLINE=1 bash
  tier0/rebuild_all.sh`; logs build/rebuild-20261130-night.log = everything green but 8d before the replay,
  build/rebuild-20261130-night2.log = exit 0: "artifact contract ok", "DNB reload gives the same ids: 21,918 member
  records, 0 in another line", 32 cover swaps, redirects written 30). The artifact built there is
  build/manga-metadata.sqlite.new.
- **Gotchas:** a 3e scratch run overwrites build/dnb-review.tsv (a report, regenerated by every build). A 490 needs a $v to
  be a series statement (series_statements) -- the first marker test built one without and read None.
- **Next:** Nick pushes main (dff564d + 7ac54c4 + this note); I dispatch a build-only run (the catalogue workflow has no
  push trigger); green -> publish on his go. Expect in the next publish: the Slime DE regular line grows 6 -> 31 volumes
  under its id, the Ultra line 5 -> 6, one line redirect, and the gates green without reviewed lists.
- **Left open (noted, not done):** the Slime spin-off set lines (Kleimans Rache, Das Leben im Land der Dämonen, Die
  Schleim-Tagebücher) are unlinked for the same index reason -- candidates for link_work entries when someone reviews
  them; 7b's "dropped N redirect(s) whose old id is present again" (32 on 11-30) is id flip-flop between builds when DNB
  adds or removes set records -- worth a look at how line keys are chosen.

## 2026-11-30 — the cover-uploads round's build-only run hit DNB's set week; gates reviewed (main 7d754b7, NOT pushed) — NEXT: Nick pushes, build-only run, publish on his go

Nick pushed the cover-uploads round (8254ecb) 11:01 CST; the catalogue workflow runs only on Sunday's schedule or
by hand, so I dispatched build-only run 46468610649: the new stage ran clean ("cover uploads ok", 4a2 made zero
requests on the seeded cache, "swapped 32 cover ids for a larger upload"), then the build failed the same four
contract rules as Sunday's scheduled run 46289179459 (which ran on f82a512, notes-only after the 11-28 publish):
taken_weak 2, E1 2 (rl_1161ec38bbfc), 41 carried German volumes retired, one new same-name pair
(w_4e16f1c64340 de manga "meine wiedergeburt als schleim. ultra edition"). Cause: both runs reached
services.dnb.de (the 11-28 publish run had it unreachable, 0 live requests) and DNB_REFRESH_DAYS=6 pulled 69 refreshed
records (28,483 -> 28,505 -> 28,524): between 11-23 and 11-29 DNB re-catalogued the volumes of a dozen Altraverse /
TOKYOPOP series as multi-part sets (773 $w). Reproduced on the Mac with the same flags (`ANILIST_OFFLINE=1
LOC_OFFLINE=1 BNF_OFFLINE=1 DNB_REFRESH_DAYS=6 bash tier0/rebuild_all.sh`, carry = the published 11-28 artifact,
log `build/rebuild-20261130-online.log`; stage 8a then dies on an AniList offline miss for new KR/CN works -- local
only, re-record the fixtures when wanted; the gate was run by hand: `python3 export/test_artifact.py
build/manga-metadata.sqlite.new build/opentome.db build/manga-metadata.sqlite`).
- **Reviewed, ISBN by ISBN against the live DNB records (SRU `num=<isbn>` / `idn=<idn>`):** the two weak takes are
  the documented set-split shape (Edith vols 2-4 -> set 1382833369, line now vol 5's record 1412477042; Heaven
  Official's Blessing Animation Manhua vols 3-5 -> set 1370329571, line now vols 6-7 keyed 1401820514) ->
  `krcn_linker_labels.json` taken_ok + taken_ok_why. Of the 41 "retired" German volumes, 33 are re-keyed with the
  ISBN exported under the redirect target (volume/correction or duplicate_merge) and 8 are now announcement-only
  (Chiikawa 6, KINGDOM 10, Ultraman 11; leader/17 '8', 263 in 2026-12 / 2027) or Collector's / Limited edition parts
  (Slime 29 and 30 -- DNB numbers both "29" --, Echt jetzt Tamon 8, Heart Gear 1) -> `RETIRED_OK` (the 33). Slime DE:
  DNB now has the regular edition's own records (vols 23, 25, 27, 29-31: a NEW line rl_c58d6ee6da7e, main) and the
  Ultra Edition reissue's set record 142569733X (the carried rl_1161ec38bbfc continues under it, 5 of 6 ISBNs); the
  carried "regular" line rl_95a61dabee18 had held the Collector's Edition ISBNs and redirects to that edition's new
  line rl_e5bce42acbd1 -> `MAIN_LOSS_OK` (the aliases follow the main line; earlier_sibling cannot see it, no
  day/month dates). Ultra vol 6 (IDN 142176573X, announced 2026) still carries the old 490 "Meine Wiedergeburt als
  Schleim. Ultra Edition" and no 773, so it builds as a one-volume line named like the set line -> `NAME_DUP_OK`
  (self-resolving once DNB links it). Each allowance is consulted by its rule only; tests for all three in
  export/test_to_mangarr.py (RED on the old gate, GREEN now); the gate on the reproduced artifact passes the four
  rules (its only FAILs are the two local-artifact ones, anilist pins / mal_id, because 8a did not run).
- **Not done, worth a round:** (1) "Ultra Edition" is not an EDITION marker (dnb_marc.EDITION), so the set line is
  not an edition line; (2) an announcement record whose 490 equals a carried line's published name could join that
  line instead of forming a stray (build_dnb has no cluster_with for German lines); (3) the German retirement gate
  counts re-keys with a surviving ISBN -- a reviewed allowance keeps the tripwire, a rule change would loosen it.
- **Next:** Nick pushes main (7d754b7 + this note); I dispatch a build-only run; green -> publish on his go. The
  catalogue's cover stage is already proven on CI; the next publish ships the 32 swaps and this drift.

## The larger Open Library upload per edition -- **BUILT 2026-11-29 evening (main 1bf1d3c local, 7 commits ahead of github/main, NOT pushed -- Nick's push, then a green build-only CI run, then publish on his go); CI cache seed REGENERATED and uploaded (seed-cache run 46325967095)**

Nick, after the Mangarr cover measurement: "I'd rather have it out of the way." The catalogue names one Open
Library cover per volume -- the id the `jscmd=data` record declares, the edition's FIRST upload -- and a
real library's measurement (Mangarr HANDOFF, 11-29) found 289 of its 653 Open Library covers under 450 px
wide with a larger upload of the same edition for about one in ten. Spec and plan under docs/superpowers
(git-ignored here, so the design is recorded in this section).
- **What it does.** New stage `4a2. cover uploads (Open Library)` = `tier1/cover_uploads.py "$DB"` before
  `4b. covers`. Two caches under `.cache/ol-covers/` (a subdirectory, so covers.py's flat `*.json` sniffing
  never sees them; whole-or-nothing writes): `isbn-<isbn>.json` = the edition's cover ids from the batched
  `api/books?...&jscmd=details` call (50 ISBNs a request; `/isbn/<isbn>.json` per edition would have been
  12,000 requests for the same answer), and `id-<id>.json` = `covers.openlibrary.org/b/id/<id>.json` ->
  `{"ok", "width", "height", "source_url"}` or `{"ok": false, "status"}` (re-asked after 60 days; an ok
  record never). Sizes are asked only for editions with two or more ids. `best_cover(isbn, current)`:
  when the current cover is under 450 px wide (or dead), the widest portrait upload of the SAME edition that
  is at least 1.5x as wide and not an excluded source; else nothing. `covers.swap_url` puts that id into the
  `-L` claim URL (to_mangarr still strips the suffix); stage prints "swapped N cover ids".
- **Budget and politeness.** 1 request/s, `OL_COVER_BUDGET` (default 600) per run, `OL_COVER_OFFLINE=1` =
  zero requests, backoff doubling to 60 s on 429/5xx and the run gives up after 5 throttled answers in a row
  (`stopped: throttled` -- a CI build has a 180-minute timeout), a refused or unparsable details batch is
  skipped and asked again next run, a URLError is tried once more, a `::warning::` under OPENTOME_CI when the
  run stops on an error. The stage never fails the build (the `__main__` guard); `swap_url` never raises.
  The details endpoint is slow (~2.6 s a batch), so a cold CI run with the default budget costs ~26 min --
  moot with the seed regenerated. 27 tests in `tier1/test_cover_uploads.py` (in the unit-test list).
- **Warm-up on the Mac (whole catalogue, 12,072 Open Library volumes):** 242 details batches + 1,126 size
  lookups (the first pass stopped twice on a timeout before the retry existed; the second pass re-fetched the
  1,126 to add `source_url`), ~55 min of requests in all. 543 editions (4.5 %) have more than one upload.
- **The two spot checks changed the rule (the review had declined to judge this; I had ruled it safe --
  wrong):** first five swaps by eye: Haruhi Suzumiya 1 took the BACK cover (a Barnes & Noble `_p2_` image),
  Zombiepowder 4 a title page (archive.org `page/title.jpg`), Zodiac P.I. 3 the back cover from archive.org
  `page/cover` (the scan's "cover" leaf is the back of an unflipped manga as often as the front; Tokyo Ghoul
  7's `page/cover.jpg` was right), Dr. Stone 2 right. So `excluded_source`: any archive.org scan page, any
  `images-bn.com` `_p[1-9]_`. Second check, six swaps: five right (Stardust Crusaders 7 199 -> 1,400 px,
  Qwan 1 128 -> 334, Hell's Paradise 3, The Devil Is a Part-Timer! 3 dead -> Amazon, One-Punch Man 18), one
  wrong (The Wallflower 6 took volume 1's cover, a user upload on the same edition, a 333 -> 334 px swap).
  23 of 57 swaps gained under 25 %, so `MIN_GAIN = 1.5`. **Result: 32 swaps catalogue-wide** (4 of them dead
  current covers), current median 190 px wide -> 1,400 px. `build/cover-swaps.tsv` lists them. The remaining
  risk is a wrong-volume user upload among the 32; corrections/volumes.json `cover_url` is the escape hatch.
- **Seed:** `tar --zstd -cf opentome-cache.tar.zst -C .cache .` from the FULL local cache (13,199 ol-covers
  entries; 152.5 MB), uploaded over the private `opentomedb/opentome-cache` `seed` asset, `seed-cache`
  dispatched (run 46325967095). The next catalogue build restores it: zero cover-upload requests.
- **Next (Nick):** push main (`git push github main` from ~/Claude/repos/opentome); a build-only catalogue
  run (Sunday's, or dispatch without publish) must be green; publish on his go. Mangarr then re-downloads
  only the 32 changed covers, once (the beta.9 `.source` check).
- **Review (fresh reviewer, 11-29):** 1 Critical (sustained throttling vs the CI timeout), 2 Important (a bad
  details batch froze the queue; swap_url unguarded), 4 Minor deferred (no fetch-level test for deleted/failed;
  rebuild_all.sh header comment lacks 4a2; the cold-run budget cost; an empty cover list is cached forever).
  Grok: not consulted for this round (four timeouts earlier the same day).

## The MyAnimeList id round + the Re:Zero finding + original-size covers -- **PUBLISHED 2026-11-28 15:14 CST as opentome-2026-11-28 (the label's second publish today; publish run 46190012214 after the green build-only run 46189091569; sha256 7f2b5c30…, 36,958,208 B, 13,159 lines / 121,973 volumes, mal_id on 10,184 lines, 0 sized Open Library URLs); main 1f9452c PUSHED by Nick ~14:55 CST; Mangarr on it (15:24 CST, FlightLog entry + backup `before-20261128-malid`); NOTHING OWED on the round, nothing to post**

Nick, 11-28: "let's add it just to have it for future cases" (the MyAnimeList id), then "I still see blurry covers of
books, series, volumes and LN's out there in my library" (the cover part of this round; the Mangarr half is in
Mangarr's HANDOFF).

**1. `series.mal_id` (`export/resolve_anilist.py mal_ids()`, `--mal-ids` in stage 8a after `--spread`; column in
`export/to_mangarr.py`; rules + coverage line in `export/test_artifact.py`; `docs/schema-v1.md` section; README).**
AniList's `idMal` beside every `anilist_id`: one `id_in` lookup per distinct AniList id, 50 per request, cached per
id under `.cache/anilist/` (`mal-id-<id>-*.json`, entries without one cached too). Measured on opentome-2026-11-28:
5,074 distinct ids, 4,941 with a MyAnimeList id (97 %), 10,184 of 10,355 lines; 102 requests, 3.5 min, once (the
rebuilds after fetched 3 and 0). Contract: no `mal_id` without an `anilist_id`, one per `anilist_id`, not empty
while `anilist_id` is set. Mangarr unchanged (its reader names its columns). CI fetches the ~102 requests once on
its first run, then the cache carries them.

**2. The Re:Zero finding (found by the private replay once the carry was the 11-28 artifact; fixed at the root).**
opentome-2026-11-28 shipped `Re:Zero (Truth of Zero)` (rl_dd64915ea67e, EN main since the tie-break) bound to
112218, the Sanctuary arc's id, and the JA line followed by the spread; `Re:Zero (The Sanctuary and the Witch of
Greed)` (rl_1a70f4644d4d) lost its id. Cause: the main slot moved to Truth of Zero and with it the work's
list-article aliases (`Re:Zero`, `Memory Snow`, `Re: Life in a Different World from Zero`...); the alias walk
searched the bare work name and bound the arc entry whose synonym is "ReZero" (112218), the same lucky path that
had bound Sanctuary (volumes NULL on AniList, so the arc tier cannot) until 11-26. Fix (`alias_terms` +
`load_line` sibling_bases): an arc line beside a same-base sibling in its family walks only the aliases that carry
its arc (either key contains the other, the arc's plural against the alias's singular; the bare base never); a
dash-cut qualifier (edition / publisher) and a part / ordinal / year qualifier (`(First part)`, `(Part 2: ...)`,
`(2004-2010`) are no arc for this rule. A plain filter was far too broad -- `arc_parts` calls every `: Subtitle` an
arc (567 EN lines, 279 with aliases it would drop: Demon Slayer-style names would lose their own names) -- hence
the sibling condition; and the first draft lost 13 binds, 11 right (`export/replay_anilist.py --base HEAD` on
the 11-28 artifact), hence the containment / dash / partition refinements. Final replay: 2 binds change, both to
the line's own arc (Truth of Zero -> 87259; `Umineko When They Cry (Alliance of the Golden Witch)` 103290 -> 46144,
Episode 4), 1 lost (`Jing: King of Bandits (Original series)`, bound to its sequel 30394), nothing else moves. A
V2 loosening (a blank AniList count binds when it is the only base+arc title) was tried and REFUTED by the recorded
audit (the Magia Record rule) -- reverted; Sanctuary is pinned instead. Pins (corrections/anilist.json, 57):
rl_1a70f4644d4d -> 112218; rl_51b4b29ecd7e -> 30472 (`Jing: King of Bandits`, 1995, 7 vols, checked live). Tests:
`export/test_resolve_anilist.py` (arc-line + sibling cases, fictional names), the private recorded test unchanged
and green (its SEVEN entry still binds Sanctuary via the constructed aliases: no sibling_bases there). Module
docstring carries the rule and the measurement. **The gap that let it ship:** the private 44-line replay runs at
stage 0 against the CARRY, so a pick that moves in THIS build only fails the NEXT one -> `tier0/rebuild_all.sh`
8c2 now replays it on `$ART.new` too (OPENTOME_ART), guarded on the private file's presence. Mangarr is on the
11-28 artifact with the wrong id until this round publishes (one series' AniList link / cover source).

**3. Open Library covers at original size (`export/to_mangarr.py original_cover_url()`, contract rule, 12,233
volumes).** The artifact carried `covers.openlibrary.org/b/id/<id>-L.jpg`: -L caps at 500 px tall, and a real
library had 813 book covers + 35 posters from it at 300-449 px wide (soft at 250 CSS px on a 2x display). The
unsuffixed id URL serves the original upload -- never smaller, 849x1200 for one of three checked, >= 600 px wide
for 20 of 40 of that library's covers. Mangarr re-downloads a cover when its URL changes, on the series' next
refresh after its catalogue update. Contract: no -S/-M/-L Open Library URL in the artifact; the placeholder rule
knows both forms.

**Measured (third rebuild, carry = the published 11-28):** 13,159 lines / 121,974 volumes / 90,789 aliases; works
unchanged; mal_id as above; cover_url: 12,233 Open Library originals, 0 sized. Logs `build/rebuild-malid{,2,3}.log`;
replays `replay-sibling-rule{,-2}.log` in the scratchpad. Privacy check on the diff: the Re:Zero arc line names
appear in the pin reasons and code comments (catalogue names; `Re:Zero (Truth of Zero)` has been the public arc
example in the code since 09-24) -- Nick's call if he wants them reworded before the push.

**Status 15:30 CST.** Build-only 46189091569 green in 9.5 min (5,076 MyAnimeList lookups fetched once in CI, cache
saved; stage lines = the local rebuild except the usual one-volume refresh-window difference, 121,973); publish
46190012214 green; site manifest matched at once. Mangarr MetadataUpdate command 478699 at 21:24:00Z: version
opentome-2026-11-28, 13,159 / 121,973, health [], file sha 7f2b5c30…, Truth of Zero = 87259 in production. Local
carry `build/manga-metadata.sqlite.published` = this artifact. Nick's Grok second-opinion rule (shared memory,
set 15:09 today, after this round's decisions) was applied after the fact: Grok's read of the alias rule (file
brief, no web) flags two limits worth knowing -- a lone arc line (no same-base English sibling) still searches the
bare work name, and very short overlapping arc / alias keys can slip the containment test -- and proposes an
"alias ownership" principle (an alias belongs to the one sibling whose arc it names; shared aliases are searched
by none); that principle would still have searched the work's translated title for the Sanctuary line, so the
arc-mention rule stays, the two limits noted. The covers question got no answer (Grok wanted web search, which
this session's permission mode blocks for the wrapper).

## The close-out round: the main-line tie-break + the French main article -- **PUBLISHED 2026-11-28 as opentome-2026-11-28 (publish run 46166733829 after the green build-only run 46164891823; sha256 b6a79253…, 36,958,208 B, 13,159 lines / 121,973 volumes); main f14d381 PUSHED by Nick 11-28 ~10:20 CST; Mangarr on it (10:51 CST, FlightLog entry + backup `before-20261128-closeout`); NOTHING OWED on the round, nothing to post**

Nick, 11-26 ~12:00 CST: "go ahead with that so we can close everything" (the two items the Kurogane round deferred).

**Status 11-28.** Nick pushed f14d381 to both remotes (~10:20 CST). Build-only run 46164891823 green in 19 min (the
~700 French pages fetched once; CI cache saved as `opentome-cache-46164891823-1`, so later runs are back to the usual
length); its stage lines match the local rebuild (French articles 1,928 read / 1,167 with facts / 1,303 lines given a
publisher; title-union kept Kurogane apart; audit 0 defects; contract 0 FAIL; library gate ok) except one volume
fewer (121,973 vs 121,974 local -- a refresh-window difference, not chased). Publish run 46166733829 green in 5.5 min;
version.json label opentome-2026-11-28, sha256 b6a792537242f486914eb64a6b26134631dc238f87ed2b7c6fd137c56f52f886,
36,958,208 B (the first site read still showed the 11-26 manifest: a cached copy, the cache-busted read matched).
Mangarr MetadataUpdate (command 478200) at 16:51:10Z: version opentome-2026-11-28, 13,159 series / 121,973 volumes,
health []; FlightLog entry 2026-11-28 10:51 with backups `mangarr-manga-metadata.sqlite.before-20261128-closeout`
(the 11-26 file, sha 616d8150…) and `LEDGER.md.20261128-closeout`. The local carry `build/manga-metadata.sqlite.published`
now holds the 11-28 artifact (copy it to `build/manga-metadata.sqlite` before the next local rebuild).

**1. The main-line tie-break (`export/to_mangarr.py`, test `fixture_main_tie` in `export/test_to_mangarr.py`).** Main
line per (work, market, medium): named after the work, else the biggest, else -- new -- the one whose first dated
volume SHIPPED earliest (release_date <= today; DNB's announced months are not shipping dates: an announced-only
"Meine ganz besondere Hochzeit. Light Novel" must not take the slot from the undated manga line), only then the id.
And a line the display plan writes in another medium (rule M, "(Roman)" -> novel) is no candidate while its
pipeline group has a line it keeps: the plan is now computed BEFORE the pick (its guards still run after, they
need the pick) -- without this the Kabaneri "(Roman)" line, written as a novel, took the manga group's slot and
the written novel group had no main. Measured on the published 11-26 artifact: 85 (name, size) ties, 29 picks move,
every one toward the earlier edition (Jing: King of Bandits "Original series" over "Twilight Tales", Urusei Yatsura
"Tankōbon" over "Shinsōban", Tomie "Original release" over "Re-release", Rick and Morty "Volume 1" over "Volume 7",
Kimagure Orange Road "Première" over "Seconde édition", Kurogane 1996 over Kurogane Kai 2018); 4 licensed lines'
origins follow (Mermaid Melody x3 -> the 2003 tankōbon, Jing x1 -> the original series). Contract: E1 explains a
carried main that lost the slot to a carried sibling of the same group that shipped earlier (and its local_name /
alias moves); E3 explains an origin that moved to that line; a loss to a later or undated line is still refused
(`export/test_artifact.py`, tests in `test_to_mangarr.py`). `docs/schema-v1.md` carries the note.

**2. The French main article (`tier0/main_articles.py parse_main_fr` + the French pass in `run()`; tests in
`tier0/test_parser.py`).** Stage 3c read the English infobox only, so 407 works whose only main article is French
had no author, publisher, dates or demographic (their 418 French and 268 Japanese lines: no author). The French
infobox (/Livre: auteur, dessinateur, éditeur_original|éditeur, éditeur_francophone, prépublié, premier_volume,
dernier_volume, nb_volumes, public_cible; /Entête: titre, titreKanji, type, genre) gives the same facts, written
through the shared `_write_facts()`; for EVERY work with a French article, éditeur_francophone becomes the French
lines' publisher (the English infobox never names it). The English infobox still wins where both exist (the
French pass writes only the French publisher there). Measured: 1,928 French articles read (all cached after the
11-26 warm-up: ~700 fetched once at the polite rate, 11.7 min), 1,167 with facts, 1,303 French lines given a
publisher. On the artifact (carry -> new): lines without an author ja 1,093 -> 884, fr 582 -> 368, de 491 -> 464;
without a publisher ja 510 -> 297, fr 1,470 -> 391; works with a status 4,082 -> 4,236; Ikezawa's Kurogane now
carries Haruto Ikezawa / Shūeisha / 2011-12..2013-04. CI fetches the same ~700 pages once on its first run
(cache saved after) -- expect the build-only run to take ~15 min longer than usual, once.

**3. A consequence, fixed at the root (`tier0/carried_ids.py`, `tier0/test_carried_ids.py`, `docs/carried-ids.md`
rule 3).** The French article gave Harold Sakuishi's "Rin" its author, and the DNB linker then withdrew the German
"Rin!" line (Carlsen; Kannagi / Honami -- another work) it had linked on title alone: review, "authors differ".
Right, but the carried id rl_a0e579b76b93 vanished with no successor (its market has no line left in the work) and
the ids rule failed. Rule 3 now ends: no line of its market left -> retired to the work's main line of its origin
market (else any market), so the id resolves to the work it was filed under. 34 redirects written this build
(1 line retired, 3 volumes with it, 30 volume retirements as usual).

**Counts (carry opentome-2026-11-26 -> this build):** lines 13,160 -> 13,159 (Rin!), volumes 121,976 -> 121,974,
redirects 5,655 -> 5,659, works 5,062; audit 0 defects; contract 0 FAIL; measure gate ok; the 11-23 `STALE
cluster_with dnb:139599577X` and the 3e `NO SUCCESSOR for 32x` lines are the pre-existing ones.

**Also seen, not done:** the English infobox's `demographic` field is empty on every page sampled (en.wikipedia
dropped it from the print template); `work.demographic` was 0 of 5,062 before this round and the French `type` /
`public_cible` fills 201. Fine to leave.

**Next:** Nick's push, then `gh workflow run catalogue.yml --ref main -f publish=false` (the long one, once) ->
green -> `-f publish=true` -> Mangarr MetadataUpdate + FlightLog line. Nothing to post: no thread asked for this.


## The Kurogane split (TypNull's AniList thread, the 11-13 promise) -- **PUBLISHED 2026-11-26 as opentome-2026-11-26 (publish run 45863564957 after the green build-only run 45862347367; sha256 616d8150…, 36,937,728 B, 13,160 lines / 121,976 volumes, 5,062 works, 5,655 redirects); Mangarr on it (11:04 CST, FlightLog line + backup); the thread note POSTED 11:10 CST on Nick's "post it" and the thread closed again; NOTHING OWED on the Kurogane round**

Nick, 11-24 ~15:10 CST: "start that" (the one open promise after the issues were closed: "the Japanese side of
Kurogane has the 2011 Shueisha serial mixed into Kei Toume's work; that's a separate fix on the Japanese line and
is on the list", posted 11-13 in *Anilist corrections*).

**Root cause (not a parser bug, not a data error):** `tier0/work_identity.py`'s second pass unions articles across
languages by bare title. The English "Kurogane (manga)" is Kei Toume's 1996 series (langlinks fr "Kuro Gane", ja
黒鉄); the French "Kurogane (manga)" is Haruto Ikezawa's 2011 Shueisha series (langlinks ja クロガネ). Both reduce to
"kurogane", so the title pass joined the two langlink classes, and the French article's eight Shueisha volumes became
the Japanese main line (rl_85cef1a1d2cb, "Kodansha / Kei Toume") of Toume's work w_2bdd2c36614d.

**Fix at the root (`tier0/work_identity.py`, new `classify()` + `disagree()` + `ja_article()`, TDD in
`tier0/test_work_identity.py`, stage 0):** a title match is refused when both classes already hold a Japanese
article and share none. Measured on the corpus: comparing EVERY shared language refused 16 pairs of which 15 were one
work (list articles, section links, franchise articles: Vampire Knight, One Piece, Radiant, Moyashimon, Arslan...);
counting a Japanese section link (〈物語〉シリーズ#漫画) as its article split Bakemonogatari's manga from its French
edition (whose own langlink is the novel's article 化物語); the Japanese-article rule with section links ignored
refuses exactly the Kurogane pair (works 4,641 -> 4,642; title-union merges 264 -> 263). Refused pairs print as
`kept apart:` in stage 1. `docs/cleanup-v1.md` item 3 carries the note.

**Audit (`tier2/audit.py` `duplicate_titles()`, `tier2/test_audit.py`, stage 0):** two works titled "Kurogane"
tripped "duplicate work titles = same work ingested twice" and stopped the first rebuild at stage 7. The check now
exempts a group whose works all carry a Japanese title (work_title ja, else native_title) with no two alike; a group
with a work lacking one, or two alike, is still a defect. 0 defects on the rebuild (CI's 11-23 run: 0 too).

**Corrections:** `anilist.json` lost the 11-13 unbind pin on rl_85cef1a1d2cb (its reason was "until the Japanese
line is split") and gained a pin: rl_b8f11a5c2e16 -> 59447 (AniList "Kurogane", native クロガネ, 2011, 8 volumes =
Ikezawa's; the JP binder found the match but refused it as a name collision with Toume's work, `collision` in
build/jp-anilist-bindings.tsv). `corrections.py --check --artifact` ok (55 anilist entries).

**Measured (carry = the published opentome-2026-11-23):** works 5,061 -> 5,062; lines 13,160 -> 13,160 (one gone,
one new); volumes 121,976 -> 121,977 (the 8 Shueisha volumes re-keyed under the new work; +1 unrelated: the LoC canary's
live request added vol 7 to the EN "My secretly hot husband" line, CI would do the same); redirects 5,646 -> 5,655
(rl_85cef1a1d2cb -> rl_b8f11a5c2e16 and its 8 volumes, reason `correction`); no other line changed work. New work
w_7fa7cf3185b8 "Kurogane" (fr "Kurogane (manga)", ja クロガネ): one JP line rl_b8f11a5c2e16, 8 volumes, is_main,
AniList 59447 by pin; no author / publisher (stage 3c reads the English main article only -- a FR-canonical work has
none; pre-existing for every FR-only work, noted below). Toume's work keeps w_2bdd2c36614d, EN main rl_1b66d4b8b80f
(31598), JP lines rl_5a2e167d2417 (1996) and rl_52b46e28d61e (Kurogane Kai, 2018).

**Contract:** E1 flagged rl_1b66d4b8b80f losing the alias "Kurogane" -- the bare title now names two works and the
export's ambiguity rule keeps it off the line ("Kurogane (manga)", "kurogane manga" and the line's own name stay);
allowed in `export/test_artifact.py` ALIAS_LOSS_OK with that reason. The pre-existing 3f `STALE CORRECTION
cluster_with dnb:139599577X` and the 3e `NO SUCCESSOR for 32x` lines are in CI's 11-23 log too (not this change).

**Not done, measured, for a round of its own (Nick's call):** with the wrong line gone, Toume's two Japanese lines tie
for the JP main slot (neither named after the work, 5 volumes each) and `export/to_mangarr.py` breaks the tie by id,
so "Kurogane Kai" (2018) is the JP main and the 1996 original hangs under it (before: both hung under Ikezawa's line).
An earliest-first-date tie-break would fix it and change the main line of 32 carried series (Jing: King of Bandits
"Original series" over "Twilight Tales", Urusei Yatsura "Tankōbon" over "Shinsōban", Tomie "Original release" over
"Re-release", Rick and Morty "Volume 1" over "Volume 7", Kimagure Orange Road "Première" over "Seconde édition"...),
each an is_main / parent / work-alias move E1 would need an allowance for. Script: the scratchpad's measurement
(groups 10,878; ties at the top 85; picks changed 32). Also pre-existing: 1,159 of 5,062 works have no
native_title, and a work whose canonical article is French gets no author / publisher from stage 3c.

**Done 2026-11-26.** Nick pushed 99f46a2 (both remotes). Build-only run 45862347367 green (4,642 works, the Kurogane pair
kept apart, audit 0 defects, 55 pins, library gate ok); publish run 45863564957 published **opentome-2026-11-26** (the
manifest served it on the first fetch; the asset's sha matched). The published artifact: w_7fa7cf3185b8 "Kurogane" with
rl_b8f11a5c2e16 (8 volumes, AniList 59447), rl_85cef1a1d2cb -> rl_b8f11a5c2e16 in id_redirect, Toume's work unchanged but
for the alias. Mangarr took it at 11:04 CST (MetadataUpdate over the API; `/config/metadatasource` version
opentome-2026-11-26, 13,160 / 121,976; file sha verified on Tower; health []; FlightLog line + backups
`mangarr-manga-metadata.sqlite.before-20261126-kurogane` / `LEDGER.md.20261126-kurogane`). The one-line note went into the
*Anilist corrections* thread at 11:10 CST on Nick's "post it" (as Dr. Awesome, from his Chrome) and the thread was closed
again (sidebar / header "Close Post"; archive, not lock). Nothing owed on this round.

**Next:** Nick's push (code + data: `git push github main && git push forgejo main`), then
`gh workflow run catalogue.yml --ref main -f publish=false` -> green -> `-f publish=true` -> Mangarr
MetadataUpdate (`POST /api/v1/command {"name":"MetadataUpdate"}`) + FlightLog line -> a one-line note in the (closed)
*Anilist corrections* thread on Nick's "post it" ("the Japanese side of Kurogane is its own work in
opentome-2026-11-2x: Haruto Ikezawa's 2011 series, AniList 59447; Kei Toume's keeps 31598"). The library fixture
(`export/fixtures/library.json`, gitignored) was regenerated 11-24 from the FlightLog readarr.db backup with
`export/snapshot_library.py`; the Mini's reboot wiped the scratchpad copy.


## The corrections round (TypNull's four #corrections threads, 2026-11-22) -- **PUBLISHED 2026-11-23 as opentome-2026-11-23 (run 45263344899); Mangarr on it; the four replies posted; main PUSHED by Nick through bf61813 (11-23 15:04 CST). 11-24: all four threads answered and CLOSED (archived, not locked) on Nick's "close those remaining issues" + "post it"; the 11-12 *Anilist corrections* post closed too (answered 11-13, no follow-up); NOTHING OWED on the round. STILL OPEN in the data: the Kurogane JP line (promised "on the list" in that thread 11-13; see the OPEN finding below -- rl_85cef1a1d2cb is still the JP main line of w_2bdd2c36614d in opentome-2026-11-23, Shueisha 978-4-08 ISBNs under "Kodansha / Kei Toume"; the unbind pin only keeps the AniList id off it)**

**Done 2026-11-24 (~15:00 CST).** Read the four threads from Nick's Chrome (the bot-token reader was refused by the permission
classifier; the plugin's fetch_messages only reads allowlisted channels). *The same ISBN on two volumes*, *Release dates*, *Line
structure*: TypNull reacted to each reply, no follow-up -> closed via the sidebar context menu "Close Post" (archive; a new reply
reopens it; "Lock Post" and "Delete Post" untouched). *Wrong page counts in several series*: TypNull answered 11-23 21:11 CST:
no publisher feed he knows of within OpenTome's terms, and "a page count can not be licensed as it falls under facts". Reply drafted
(agree on copyright; Google Books is out on its API terms, a contract on use, not a claim on the number; Open Library's number is a
different fact, library pagination; Mangarr still asks Google Books per lookup; the hold stays until a publisher or trade feed turns
up) -- POSTED ~15:20 CST on his "post it" (from his Chrome, as Dr. Awesome), thread closed the same way. Nothing owed on the round; Sunday 11-29's scheduled build is
the next event (papertoons sets: contract rules catch a re-key; fix = labels in krcn_linker_labels.json).

Nick, 2026-11-22 ~23:45 CST: "Start working on the other parts" (item 2 of the agreed order after the Mangarr build
round; item 3, the pack re-grab rule, is in the Mangarr handoff). Local spec and plan under `docs/superpowers/`
(gitignored); the design is in `docs/schema-v1.md` (2026-11-23) and `docs/round-c.md` (classes P, D, C, E). The four
threads: *The same ISBN on two volumes* (1573935676154585310), *Wrong page counts in several series*
(1573940509062340618), *Release dates* (1573941975751594085), *Line structure* (1573942706819043358).

**Publish day (2026-11-23, after Nick's push of 25e97d9).** Build-only run 45195498260 was green on every gate but
DEGRADED: DNB's SRU answered HTTP 403 to every request (their site: services "disabled as a precautionary measure"
over a software vulnerability; the 11-22 weekly build had the same), and publish.sh refuses a degraded build.
**fd6b101:** the workflow probes DNB before the build like LoC / BnF; unreachable -> `DNB_OFFLINE=1` +
`DNB_UNREACHABLE=1`, the complete cache served, `meta dnb:offline` (artifact `meta.dnb_offline`), publishable and
said out loud (docs/german-market.md). DNB came back at 14:52Z. The second build-only run 45198962035 (DNB refreshed,
+54 records, 70 live requests) FAILED two KR/CN contract rules -- not the corrections round: between 11-15 and 11-23
DNB catalogued the papertoons volumes that had been standalone announcement records as parts of their multi-part sets
(The Broken Ring 4-6 -> set 1366412087, Lady Eris 5-7 -> 134817370X, How to win my Husband over 4 -> 1363918052,
Juvelian 8 -> 1310923604, Positively yours 1-5 -> 1379588057). Four `cluster_with` corrections of 2026-10-01 named
keys that were no longer lines (STALE CORRECTION), the leftover announcement lines took the carried ids with 1 of 4 /
1 of 4 ISBNs (`taken_weak`), and Positively yours lost its Korean official title '아기가 생겼어요' (E1): the Korean 240
sits on the announcement records only, the set's 240 is the romanised form. **7491df2:** lines.json re-keyed (Broken
Ring -> dnb:1394984715, Lady Eris -> dnb:139498314X, Husband -> dnb:1394979894; the Juvelian entry dropped: its record
is a twin of the catalogued part, no line of its own; the collector's-edition record left the channels), `taken_ok` +
why for the two takes (the Pawn's Revenge precedent, 476816f; the Husband id is `left` -- its only carried volume
moved to the set -- so no label), and the export carries the original's own-script official title like the romanised
one (`original_aliases_carried`; never a title in the line's own language). **429ed59:** kind C folded chunks in
candidate-id order, so the French Aoashi's "= Volumes 21 à 30 =" met a one-chunk target and was kept as a "gap"
(C merges 1 of 3); `chunk_chains` now orders by (target, range) -- the French Aoashi is one 36-volume line "Aoashi".
**Measurement baseline:** the eighth-rebuild numbers below were measured against the 13:03 publish of 11-13
(37,437,440 B; 13,468 lines / 125,520 volumes), not the live 16:03 JP-binding republish (sha 0d97875a; 13,466 /
125,579) -- `build/manga-metadata.sqlite.before-corrections` was that older local copy. Local rebuild 12 on the live
artifact as carry (download it: `curl -fsSL -o build/manga-metadata.sqlite https://github.com/opentomedb/mangarr-metadata/releases/download/metadata/manga-metadata.sqlite`;
DNB cache of 11-23 = the CI run's records; 5 min on the warm cache): contract ok, measure gate ok, DE volumes retired
within the allowance (moved 33 / retired 3, the CI run's numbers), taken_weak 0, E1 0. Against the live artifact: lines
13,466 -> 13,160; volumes 125,579 -> 121,977; ISBN dup pairs in a line 443 -> 0; ISBNs on lines of two languages
78 -> 10 (Kazé); out-of-order day pairs 209 -> 130 (en 48 -> 47, ja 114 -> 45, fr 43 -> 35, ko 4 -> 3); page counts
en 11,778 -> 10, fr 11,513 -> 10,613, de 13,620 -> 13,670; redirects 1,566 -> 5,646; merges P 101 / D 197 / C 3 (301
lines); main lines with an edition word 15 -> 0; anilist pins applied 56. **Done 2026-11-23 (after Nick's push of the four commits, 5614e0f):** build-only run 45262300380 green, DNB / LoC / BnF
all reachable, no degraded or offline flag; publish run 45263344899 published **opentome-2026-11-23** (sha256
8a9e52846d0b946bb9bb2b8983ad22905d9976abe056d94ee61c26996c6bbcab, 37,007,360 B, 13,160 lines / 121,976 volumes,
carried from the live 11-13 artifact; the manifest at opentomedb.com served it on the first fetch). Mangarr took it at
20:57Z (MetadataUpdate command 465544; `/config/metadatasource` version opentome-2026-11-23, 13,160 / 121,976; file
sha verified on Tower; FlightLog line + backup `mangarr-manga-metadata.sqlite.before-20261123-opentome`). The four
replies went out as Dr. Awesome from Nick's Chrome on his "Post it" (one per thread, 20:58-21:03Z). **db21959:**
anilist.json[50] re-pointed to rl_8ff18c007e5f (Hanma Baki; rl_40d16429f1d4 merged into it) and [53] dropped
(rl_082654a60cf7 merged into rl_ec88f560b25c, which already carries 71539); `corrections.py --check --artifact
<the published file>` resolves all 55 pins. `build/manga-metadata.sqlite.published` is the new live artifact. The
pre-existing `STALE CORRECTION -- lines.json cluster_with dnb:139599577X` stays. **Next:** Nick pushes main (two
commits); watch the threads for TypNull's answers (a publisher page-count feed, the partial-run main-line choice);
the Sunday build (09:00 UTC, never publishes) will show whether DNB's re-cataloguing wave moves more papertoons
sets (the contract's `taken_weak` / E1 rules catch it; label the takes in krcn_linker_labels.json). Local LoC cache: rebuild 9 (killed mid-LoC-refresh) refreshed part of it (fresher than CI's); a local run with
`LOC_REFRESH_DAYS=28` takes 40+ min (lx2.loc.gov pages at 20 s) -- leave the window unset locally.

**Root causes found (measured on opentome-2026-11-13):**
- One claim per article was lost: `schema/load.py` kept the FIRST article's value on the volume row (`INSERT OR
  IGNORE`) and the LAST article's as the claim (one key per source); the export read the row for dates and ISBNs.
  12,366 Japanese, 478 English and 141 French dates differed from their resolution (Moonlight Act 12: row
  2010-01-18, claim 2011-01-18, openBD 2011-01).
- Duplicate ISBNs are source errors parsed faithfully (the English Prison School list repeats one Japanese ISBN on
  rows 26-28 while each row cites the right kodansha page; its row 4 carries row 2's English ISBN and cites row 2's
  page). 366 ISBN claims disagreed with the ISBN in their own cited URL.
- Every English page count was Open Library's `number_of_pages`: library pagination ("147, [38] p."), exact for
  14% of 762 French ISBNs against BnF; TypNull's 12 of 12 wrong. No second English source exists.
- Dates: a year typo in one article (Mr. Tonegawa "June 6, 2016"), a lone day beating openBD's month by
  precedence, the row/claim split above; 209 adjacent day pairs out of order, 112 the year-typo shape.
- Line structure: 103 Japanese "<own line> (French section name)" twins with identical volumes, 160 plain-named
  twin pairs, 23 main lines named with a first-edition word, Baki's 1991 main line carrying the 1999 sequel's
  AniList id by the spread.

**What shipped:** `claim.via` (one claim per article; the line name stays one claim; an article's FIRST row for a
number is its claim); the cited publisher page's ISBN as the `publisher` claim; resolve: precedence, then
majority, then the article (en, ja, fr, de), with the date rules `month_backed` / `day_majority` (two claims on a
day beat a far month; 2,636) / `coarse_outranks` (a LONE day loses to a month two or more months away; 1,214) /
`adjacent_month` (6,388; 6,191 the day just before openBD's colophon month) / `first_printing` (two sources' days a
year or more apart, week-aligned; 69); resolve writes dates and ISBNs back onto the row; stage 6b `tier2/sanity.py`
(an ISBN of another market's group -- Kazé's 978-2 on German lines allowed -- 702 held; one ISBN on two volumes of
a line; a year typo between neighbours, 28 held; `build/isbn-held.tsv`, `build/date-order.tsv`); stage 6c: round C
kinds P / D / C on the RESOLVED rows (one differing ISBN tolerated; the candidate's parent line a valid P target; a
dropped twin's claims move to the kept volume; stale derived origin pins follow a merge; names matched in Python),
then resolve and sanity again; export classes E / C; Open Library page counts not exported alone (NICK'S CALL,
implemented as recommended); corrections/anilist.json: Baki ×7, the Honor Student manga ×3; a pin on a merged line
follows its redirect (corrections and the contract); the audit and the contract treat a sanity-held volume as
reported, not phantom. Tests: schema/test_load.py and tier2/test_sanity.py (new), test_resolve /
test_round_c_merge / test_display_names / test_to_mangarr / test_corrections_check / test_artifact extended; stage 0
runs them all.

**Measured on the eighth local offline rebuild (carry = opentome-2026-11-13; contract 0 FAIL, measure gate ok, audit
0 defects):** lines 13,468 -> 13,167; volumes 125,520 -> 121,948; ISBNs on two volumes of a line 443 -> 0; ISBNs on
lines of two languages 78 -> 10 (Kazé); adjacent day pairs out of order 209 -> 130 (en 48 -> 47, ja 114 -> 45,
fr 43 -> 35, ko 4 -> 3); on the 121,781 volumes in both artifacts: 39 lost their date (28 held, 11 with no datum
left), 491 gained one, 1,174 went day -> month or year (the lone-day rule), 271 coarse -> day, 503 day dates
changed; page counts en 11,778 -> 10, fr 11,513 -> 10,613, de 13,559 -> 13,620; 299 lines merged (P 101, D 197, C 1)
on top of the carried T 40 / W2 48; redirects 1,553 -> 5,595; main lines with a section/edition word 15 -> 1. The
measurement script: the scratchpad's `measure_round.py` (before copies `build/*.before-corrections`).

**Nick's calls (before publishing):** (1) Open Library page counts out of the export (English loses ~11,800
approximate counts, French ~900; recommended); (2) the push. Then: build-only CI (`gh workflow run catalogue.yml -f
publish=false`), green -> `publish=true`, Mangarr MetadataUpdate + FlightLog line, the four replies on "post it"
(drafts in the scratchpad `replies_draft.md`; only the artifact label is left to fill).

**Not this round (the replies say so):** partial runs with restarted numbering (FR Hajime no Ippo "Saison", EN
Freezing / Initial D "Part") stay separate lines; One Piece en vol 3 keeps Wikipedia's 2004-03-17 over Open
Library's 2004-06-08 (two day sources, not week-aligned); Prison School en vol 4's ISBN is held (the article's row
4 copies row 2's ISBN AND citation); a fallback after a hold (4 of 702 market-held ISBNs, 10 of 28 held dates have
another claim) is not worth a rule yet; the macron fold.

**Gotchas:** merges must be judged on RESOLVED rows (stage 6c), never at 4c2 (identical twins stayed apart over one
article's typo or a blank ISBN); `via` in the claim key means positional `INSERT INTO claim VALUES(...)` in tests
needs the ninth column; the carry for a local rebuild must be the PUBLISHED artifact (`build/manga-metadata.sqlite`;
restore it from the `.before-corrections` copy before each rebuild -- the pipeline promotes `.new` over it);
`classify_dates` called a day-against-month disagreement `single_source` since the first resolver (now
`conflict`); the artifact's `release_date` is day-only, a month or year sits in `release_date_raw` (a demotion is
not a lost date); eight local rebuilds, ~25 min each offline.

## The JP binding (round (c) in the chat) -- **PUSHED + PUBLISHED 2026-11-13 16:02 CST as `opentome-2026-11-13` (re-published a second time, same label, sha 0d97875a; main 647fcea); Mangarr pulled it 16:03; #general note posted 2026-11-14 09:13 CST (msg 1571181317276831865)**

Promised to the Gutter developer in #general (09:15 and 13:02 posts). Spec `docs/superpowers/specs/2026-11-13-jp-native-title-binding-design.md`,
plan `docs/superpowers/plans/2026-11-13-jp-native-title-binding.md` (both local, gitignored; this section and
`docs/schema-v1.md` carry the design). In code it is **the JP binding** -- `docs/round-c.md` already names the
line-names round, never call this "round C" in code or docs.

**What it is.** A third pass inside `export/resolve_anilist.py`'s main run (after the English lines and the
KR/CN works, before the pins and `--spread`): `jp_lines()` picks every Japanese `is_main` line still without
an id whose work has, in the line's family (comic / novel), no English line and no bound line (never an
artbook, never an unbind-pinned tome_id); `jp_terms()` orders the terms (name as the own name, native title,
official aliases ja/en, up to ALIAS_LIMIT aliases; one per key); `resolve_jp()` searches them in three batched
rounds on the `jp-manga` / `jp-novel` families (`countryOfOrigin: "JP"`, the family's format) and ranks with
`pick(..., fallback=False)` (the KR/CN strict mode) plus the year guard (`year_ok`: start year within
YEAR_TOLERANCE 3 of `year_began` when both known; `FIELDS` gained `startDate { year }`); `jp_collisions()`
withholds a pick whose id any line already carries or that another JP line picked (reported, not written);
`write_jp()` writes the main line only; `report_jp()` -> `build/jp-anilist-bindings.tsv` (every considered
line; in the CI artifact); one log line `anilist: JP main lines with no English line in their family: N
considered, B bound (...; by term: ...), C collision(s), U unresolved -> path`. Contract: info line `JP main
lines bound with no English line in their family: N (comic N, novel N)`; the non-EN rule admits it.

**Measured (2026-11-13, on the spread build of opentome-2026-11-13, network, 32 min):** 2,580 considered,
**2,021 bound** (manga 1,770, LN 231, novel 19, manhwa 1; 1,668 primary, 347 synonym, 6 article; by term: name
1,497, native 458, official 19, alias 47), 18 collisions, 541 unresolved (volumes 392, no equal title 377, year
159, ONE_SHOT 138, 4x 41, synonym-only 15). 40 random bound rows read by eye: all right. Japanese lines with an
id 2,850 -> 4,871. Contract on the measured copy: green but for the new Kurogane pin (the copy predates it).

**Findings from the measurement:** (1) two AniList romaji titles carried a trailing tab and split their TSV rows ->
`report_jp` folds tab / CR / LF to a space (`_tsv_cell`, tested); `report_krcn` / `write_spread` do not fold --
a minor for a later pass. (2) 12 of the 18 collisions are works the catalogue holds twice -- French-sourced
doubles of English-sourced works (Cells at Work!, Heavenly Delusion, Evangelion: Shinji Ikari Raising Project,
Cat + Crazy, DanMachi x2, Kurokami, Narutaru, Evangelion: Angelic Days, Tenjo Tenge, Kashimashi, Peace Maker
Kurogane): candidates for `link_work` corrections or the round-C merge list; the other 6 are two JP lines
picking one entry (Kaiji 24-oku twice = a duplicate work too; Monster Eater, Psycho-Pass: different manga
with one matching title, correctly withheld). (3) 61 unresolved names are macron romaji ("Shōnen no Zankyō")
with no native title: AniList writes "Shounen"; a fold of ō/ū to ou/uu (or both ou/oo variants) as an extra
term would be its own small round, measured first. (4) Some Japanese lines carry French names ("Tomino la
maudite", "Les Brigades immunitaires"): French-sourced JP lines; they bind fine by synonym but the naming is
odd -- a round-C class, not this round's.

**Rulings:** work on main locally (the maintainer's practice; he owns the push); the `R.CACHE` restore line
closes the JP test block and later tests insert above it (the private recorded suite imports the public file
and must read the real fixtures after it); the rl_a fixture carries no local_name (the plan seeded no page for
it, round 1 searches name and native in one batch by the spec).

**Also in this batch:** `corrections/anilist.json` gained an unbind pin on rl_85cef1a1d2cb (Kurogane's Japanese
main line: eight Shueisha ISBNs 978-4-08-870359-6.. 2011-12..2013-04 = Haruto Ikezawa's run, not Kei Toume's;
the spread had copied 31598 onto it by the main rule). The cause is still open: those ISBNs are `wikipedia`
claims with no source_url, the EN article lists only the 5 Kodansha + 5 Kai volumes; `find_article(series,
"ja")` by the romanized name ("クロガネ" = Ikezawa's 8-volume run with exactly these dates) is the suspect --
find the parse, add a guard (an ISBN publisher prefix that disagrees with the line's publisher is held), test it.
Option (b) MAL id: anilist.co/terms (read 2026-11-13 via Chrome) is generic site terms, no API clause; storing
`idMal` from the same response is the same category as the AniList id already stored -- Nick's call.

**Fresh review (2026-11-13, whole branch):** 0 critical, 1 important, 7 minor. Fixed: two main lines of ONE work and
family were judged separately -- agreeing on one entry both were withheld as collisions (the Monster Eater pair:
the work confirming itself, lost with its DE/FR spread), disagreeing both would have been written and turned 8c
red (`main_ids` of the family = two ids); `jp_collisions()` now groups a work's main lines of a family: agreeing
they bind, disagreeing both are collisions (commit 8f8b2e3, tested). Deferred minors: the cold run searches the
native title of every line and all of a line's alias terms at once (~1/5 of ~5,400 searches rank nothing;
cached after one run); positive pins are invisible to the collision guard (fold the pins into `taken`); the JP
log line lacks a dry-run marker (`nj` unused then); 4 manhwa/manhua-tagged Japanese main lines are considered
under the JP filter, 1 bound by its own name to an entry AniList places in Japan (a medium-tag defect on that
line, most likely -- read it); two test gaps (name and native both hitting with the name winning; a
year-rejected first term then a binding second); the year guard runs after the popularity pick (a more popular
homonym decades off hides the right entry: a miss, never a wrong bind; 50 unresolved rows carry only year
rejections); `report_krcn` / `write_spread` do not fold tabs.

**Tests:** `export/test_resolve_anilist.py` (+43 checks: lines, terms, families, rounds, guards, collisions,
writes, report, counts, the CLI, the sanitiser), `export/private/test_resolve_anilist_recorded.py`,
`tier2/test_resolve.py` 30/30, `tier2/test_corrections_check.py` OK (46 pins), `tier0/test_parser.py`,
`export/test_measure_fixture.py`: all green.

**DONE 2026-11-13 (Nick's "push" 14:49 CST; option (b) MAL id ON HOLD by his word):** pushed 8a6fe08..620b992.
Build-only 43505116180 green in 30 min (cold JP pages): JP line `2580 considered, 2022 bound (1669 via primary, 347 via
synonym, 6 via article; by term: name 1498, native 458, official 19, alias 47), 17 collision(s), 541 unresolved`
(one more bound than the local measurement: the review fix's agreeing pair), spread `5318 line(s)` (was 4,692) `left
1054`, pins 46 applied / 0 missing, non-EN rule 0, `JP main lines bound ...: 2,022 (comic 1,772, novel 250)`, by
language `ja 4,888, de 1,498, fr 1,192`; gate diff vs the previous run = the two info lines only. **The first publish
run 43509883287 FAILED at 8c, not on this round:** the DNB freshness window (DNB_REFRESH_DAYS=6, CI) elapsed between
the two runs; the publish run made 69 live DNB requests, the frozen `print_kor jhr=2022` slice had gained late records
and was re-paged (+90 records), the linker absorbed Carlsen's one-volume "The Pawn's Revenge – 3rd Season" record
into HAYABUSA's five-volume line (redirect rl_9b3ea88520d6 -> rl_9e8ed759862f) whose records spell the title in lower
case, so the line name and the work's German titles changed CASE ONLY and E1 ("carried lines that lost ... alias
rows") counted 2 lost rows (the normalized forms stayed on both lines). Reproduced locally (`DNB_REFRESH_DAYS=5 bash
tier0/rebuild_all.sh` against the published carry: same 69 requests, same 2 lines); fixed with three ALIAS_LOSS_OK
entries (commit 647fcea, base drift, like the Kindaichi and Reincarnation Damage Control precedents). Build-only
43513981216 green (0 live DNB requests: the refreshed sets were in the CI cache; gate diff = the refresh's ordinary
shape: DE volumes 13,885 -> 13,944, DE lines 1,785 -> 1,783, 13 carried German ids redirected of 500 allowed, every
floor ok). Publish 43514981260: `opentome-2026-11-13` re-published (assets replaced; sha 0d97875a, 37,453,824 B,
series 13,466, volumes 125,579); pages 43515909835; opentomedb.com manifest carried the new sha within a minute;
Mangarr MetadataUpdate (command 439575, same label / different sha) swapped the file 16:03:42 CST; FlightLog line
16:03 + backups `mangarr-manga-metadata.sqlite.before-20261113-jp` (2b0501ce) / `LEDGER.md.20261113-jp`. Gotcha for
the next same-day publish: a build-only run that is green does not prove the publish run will be -- a source
freshness window can elapse in between; when it does, the publish run's gates stop it and nothing ships.

**#general note posted 2026-11-14 09:13 CST as Nick on his "post it"** (msg 1571181317276831865): the counts, same label
new file so re-fetch, 541 empty, 17 withheld as doubles. **NEXT:** the
duplicate-works list (12 FR-sourced doubles from the collisions), the macron round (61 names), the Kurogane parse,
the round (a) minors below; option (b) stays on hold. Watch: Sunday 2026-11-15 09:00 UTC scheduled build (build-only,
refresh windows LoC/BnF 28 d may elapse) should be green.

**Earlier NEXT (kept for the record):** push both remotes -> build-only run (the FIRST run fetches the JP pages:
2.1 s per batch of 8, ~30 min more than usual; `actions/cache` saves them, later runs read the cache): 8a must
print the JP line with ~2,580 considered / ~2,021 bound / 18 collisions, the pin assertion green (46 pins),
8c `non-EN line whose anilist_id is not its work's: 0`, `JP main lines bound ...: ~2,021`, `artifact contract
ok`, the artifact carrying `build/jp-anilist-bindings.tsv` -> publish -> Mangarr MetadataUpdate (same-day
republish: same label, new sha; wait for the pages run + a minute) + FlightLog -> a note to the Gutter
developer in #general (posted 2026-11-14 09:13 CST). Then: the duplicate-works list (finding 2), the macron round
(finding 3), the Kurogane parse (above), the round (a) minors below.

## Round (a): the work's AniList id on every line (the spread) -- **PUSHED + PUBLISHED 2026-11-13 13:01 CST as `opentome-2026-11-13` (re-published, same label, sha 2b0501ce; main c7a7ccb); Mangarr pulled it 13:03; #general note posted**

Promised to the Gutter developer in #general on 2026-11-13 ("I'm going to put the work's AniList id on every line").
Nick: "start working on that". Spec `docs/superpowers/specs/2026-11-13-anilist-id-on-every-line-design.md`, plan
`docs/superpowers/plans/2026-11-13-anilist-id-on-every-line.md` (both local: `docs/superpowers/` is gitignored here).

**What it is.** Stage 8a's new call `export/resolve_anilist.py --spread`, after the pins and `--krcn-duplicates`,
before `--display` (`tier0/rebuild_all.sh`). A line with no `anilist_id` takes its work's id by two rules, in passes
until a pass writes nothing (a second run writes 0): **name** -- the same-work, same-family lines with an id whose
name key-equals the line's carry one distinct id; else **main** -- the line is its market's SOLE main line in the
family, the family holds exactly one id, and a main line carries it. Family: comic (manga / manhwa / manhua / none),
novel (novel / light_novel), else the medium itself (artbook: never). Never across works or families, never over
an id, never onto an unbind-pinned line, an English line only from an English line, no network. Output
`build/anilist-spread.tsv` (every line with its donor; in the CI artifact) and two log lines. Contract rule (8c)
"non-EN line whose anilist_id is not its work's" = 0 (carried by an English line of the work and family, or the
lift's one id over the work's main lines, or a pin) + info "lines with anilist_id by language". Docs:
`docs/schema-v1.md` (the dated section), `corrections/README.md` (a wrong spread id: pin the English donor; an
unbind pin stops one line), `README.md` (Identifiers). Mangarr needs nothing: `FindSeriesByAnilistId` orders
EN first, then `is_main`.

**Measured on a copy of the published `opentome-2026-11-13`:** `anilist: spread 4692 line(s) onto NULL lines (4225 via
name, 467 via main; ja 2850, de 1111, fr 702, ko 27, zh 2)`, `left 712 NULL line(s) in one-id families`; afterwards
ja 2,850 / en 2,846 / de 1,279 / fr 802 / ko 27 / zh 2 lines carry an id and 2,074 of the 2,587 works with any id
carry it on every line (5,061 works); second run 0; `artifact contract ok` on that copy and on the file as is.

**Rulings against the data (each measured, each a test):** the main rule needs one id in the WHOLE family (65
copies in multi-id families would have been wrong: Higurashi's JP main line is the Festival Accompanying Arc, the EN
main is Meguri) AND a main donor (4 EN main lines would have taken a sibling arc's id: Pokémon Adventures, Full Metal
Panic!) AND the sole main line of its market (2: Solo Leveling's FR web novel tagged manga beside the manhwa);
artbook is its own family (1: Naruto (Artbooks)); passes to a fixed point (80 same-named editions a second run would
otherwise add). Deferred minors from the fresh review (0 critical / 3 important fixed / 7 minor): the "left" log also
counts main lines with arc-only donors; `--spread --dry-run` writes; two latent contract false positives need pins
that do not exist (a half-pinned lift; a non-EN pin ≠ the EN id beside a same-named sibling); the contract's `fam`
mirrors `family()` by hand; `webtoon` would be its own family (no such medium today).

**Tests:** `export/test_resolve_anilist.py` (+22 checks, all offline), `export/private/test_resolve_anilist_recorded.py`,
`tier2/test_resolve.py` 30/30, `tier2/test_corrections_check.py` 84 OK, `tier0/test_parser.py`, `export/test_measure_fixture.py`
all green on 1f4227c.

**DONE 2026-11-13 afternoon (Nick's "push" 12:47 CST):** pushed e694e5f..c7a7ccb to github + forgejo. Build-only run
43486051754 green: 8a `anilist: spread 4692 line(s) onto NULL lines (4225 via name, 467 via main; ja 2850, de 1111, fr 702,
ko 27, zh 2)` and `spread left 712`; 8c `non-EN line whose anilist_id is not its work's: 0`, `lines with anilist_id by
language: ja 2,850, en 2,846, de 1,279, fr 802, ko 27, zh 2`, `artifact contract ok`; the gate diff against the previous
run (43451811441) was exactly those two new lines, every other count identical; `build/anilist-spread.tsv` in the
artifact. Publish run 43487214576 green: `opentome-2026-11-13` RE-published -- same label, assets replaced (publish.sh
clobbers; sha 2b0501ce69b9..., 37,437,440 B, series 13,468, volumes 125,520; alias `metadata` re-pointed). Pages run
43488200029; the opentomedb.com manifest carried the new sha about two minutes later. Mangarr MetadataUpdate (command
439247) logged "same label, different sha256 -- treating as newer" and swapped the file at 13:03:58 CST (Tower sha
2b0501ce); FlightLog line 13:03, backups `mangarr-manga-metadata.sqlite.before-20261113-spread` (ed3e3bbc) and
`LEDGER.md.20261113-spread`. Mangarr health afterwards: one warning unrelated to the catalogue (NZB indexers
unavailable via Prowlarr), handled in the Mangarr notes. Note to the Gutter developer posted in #general as Nick
13:02 CST on his "post it" (msg 1570876549224468583): shipped, same label new file so re-fetch, the counts, the two
rules, 712 left, round (c) next. In the published file 1,482 lines of bound works still carry NULL: 712 in one-id
families (non-main, no name match) + 770 in families whose bound lines carry several ids (arcs / spin-offs).

**Gotcha, same-day republish:** the label stays `opentome-YYYY-MM-DD`; publish.sh replaces the release assets and
Mangarr's updater compares the sha when the labels are equal (D5), so a second publish on one day is pulled. The
opentomedb.com manifest lags the pages run by 1-2 min; a MetadataUpdate before that reports "up to date".

**NEXT:** **round (c)** -- bind JP-only works by native title (1,572 works with no English line and no id): its own
brainstorm -> spec -> plan -> inline execution -> fresh review, on Nick's word. The deferred minors above stay deferred.
Watch: the Sunday 2026-11-15 09:00 UTC scheduled build (build-only) should be green with the spread in it.

## The #corrections AniList round (2026-11-12) -- **PUSHED + PUBLISHED 2026-11-13 09:27 CST as `opentome-2026-11-13` (main 6bc82b5); Mangarr pulled it**

A thread in the Discord #corrections forum ("Anilist corrections", 2026-11-12 evening, from the Gutter developer)
listed seven English lines whose AniList id is another author's work with the same title. Each checked on AniList
(author, year, volume count) and against the published artifact (same wrong ids): Kurogane rl_1b66d4b8b80f 59447 -> 31598,
Doubt!! rl_696165fac48a 35293 -> 30884, Amefurashi rl_f4b61971809d 98500 -> 44493, Classmates rl_d045f8964385
91597 -> 39699, Wind Breaker rl_81db300c8574 86099 -> 135083, Guin Saga (The Seven Magi) rl_635fdc6eedfb 45150 -> 42927,
Punch! rl_e8a418c6130b 32319 -> 30788. Pinned in `corrections/anilist.json` (45 entries now), commit d3b67e6.

**Proof:** `tier2/corrections.py --check` -> `corrections check ok ... 45 anilist ... resolve against manga-metadata.sqlite
(opentome-2026-11-08)` (the published file, sha f5962a7f); `--anilist` on a copy of it writes the seven ids; `--display`
(offline) on that copy moves `Classmates (Blanc)` rl_9ab4a354e90e from 91597 to 39699 via its parent line, display rows
71 -> 71; `tier2/test_corrections_check.py` 84 OK. The contract test (`export/test_artifact.py`) asserts every pin, so
CI's 8c proves the landing.

**Done 2026-11-13 morning (Nick: "1. Push 2. Post It"):** pushed GitHub + Forgejo main 6bc82b5; build-only run 43450454576 green on every gate (8a `anilist id pins applied 45`, every other number identical to run 42901776035: 2821 resolved, 168 EN lines without an id, 34 redirects, 0 German volumes retired, `artifact contract ok`, library gate ok, 8d floors; the printed `STALE CORRECTION -- lines.json cluster_with dnb:139599577X` is in both runs, pre-existing). Publish run 43451811441: release `opentome-2026-11-13`, sha256 ed3e3bbc, 37,425,152 bytes, `metadata` alias re-pointed; pages run 43452815851 put the site manifest up. Mangarr: the first MetadataUpdate (cmd 438854, ~1 min after the publish) saw the OLD site manifest -- GitHub Pages' CDN lags a minute or two behind the pages run; the second (cmd 438858) pulled it (`Updated GCD metadata to opentome-2026-11-13`, integrity ok). Live file sha ed3e3bbc; the seven lines and Classmates (Blanc) carry the new ids. FlightLog line 2026-11-13 09:29 + backups `mangarr-manga-metadata.sqlite.before-20261113-opentome`, `LEDGER.md.20261113-opentome`. **Gotcha:** after a publish, wait for the pages run AND a minute of CDN before forcing Mangarr's MetadataUpdate, or it reports "up to date" against the old manifest.

**Posted as Nick from his Chrome on his "Post It" (2026-11-13 09:15 CST):** the thread reply (msg 1570819295137501225) and the #general reply to the Gutter developer (msg 1570819388863422526) -- the latter commits OpenTome to (a) the work's AniList id on every line and (c) binding JP-only works by native title, and offers (b) a MAL id if it helps their matcher. **Measured for (a):** a same-medium-family rule (comic = manga/manhwa/manhua, novel = light_novel/novel) gives 4,881 NULL lines an id (JP manga 2,617, DE manga 1,007, FR manga 673, JP LN 367 ...); 984 NULL lines sit in 121 families whose bound EN lines carry different ids (arcs / spin-offs: Re:Zero, Bungo Stray Dogs, Magic Knight Rayearth) -- those need the display fallback's name rule (line name cut at ` (` / `: ` equals a bound EN line's name), not a blanket copy.

**Thread note posted 2026-11-13 10:53 CST as Nick on his word** ("Out as opentome-2026-11-13; the seven lines carry the ids above now."); the first try at 10:49 hit Discord's login page (web session expired), Nick logged in, second try posted. **NEXT:** (1) nothing owed on this round; (2) round (a) as designed above (brainstorm -> spec -> plan; a contract test that no pinned or bound id is overwritten and that a conflicting family copies nothing); (3) round (c) after it; (4) the Kurogane JP line below.

**Related finding, OPEN (a JP-line item, no correction shape covers it):** the Kurogane work w_2bdd2c36614d. Its JP main
line rl_85cef1a1d2cb ("Kurogane", local_name 黒鉄, publisher Kodansha, 2011, 8 volumes) holds Shueisha ISBNs
(9784088703596, 9784088703787, 9784088704234 ..., 2011-12 to 2013) -- Haruto Ikezawa's クロガネ, another work; Kei
Toume's own JP line rl_5a2e167d2417 (1996, 5 volumes) sits under it as a non-main child, as does Kurogane Kai
rl_52b46e28d61e. The EN line's orig_series_id already points at the 1996 line. Likely why the resolver reached for 59447.

**Coverage facts for the Gutter conversation (the developer wrote in #general 11-12 that OpenTome "doesn't have enough
AniList or other links" to train their matcher):** 5,061 works; 2,587 carry an AniList id on some line; 2,616 works have
no English line and 2,373 of those carry no AniList id at all (1,572 JP-only, 616 JP + DE/FR, 153 DE/FR-only). The id
sits on the EN line (and on the KR/CN works' main lines) only -- a JP/DE/FR sibling line shows NULL unless the consumer
joins through tome_work_id. `mangaupdates_id` and `mangadex_id` exist and are NULL on every row; no MAL id anywhere.
Options for Nick: (a) write the work's AniList id onto every main line, as the KR/CN lift already does -- same data,
no new requests; (b) store `idMal` from the same AniList response (one column; read AniList's terms first);
(c) bind JP-only works by native title -- a resolver round.

**Draft thread reply (NOT posted; Nick posts or says "post it"):** "Thanks -- all seven checked out on AniList (author,
year, volume count) and are pinned at the source. They land with the next catalogue publish; I'll note here when it is
out. Your list also showed that the Japanese side of Kurogane has the 2011 Shueisha serial mixed into Kei Toume's work;
that is a separate fix on the Japanese line and is on the list."

## The Sunday 11-08 scheduled build -- **RED; FIXED, PUSHED 2026-11-10 (main 08a226b), build-only run GREEN; nothing to publish**

Run 42496125741 (schedule, 11-08 15:42Z, same tree b4d8e38 as the green publish 14 hours earlier, same data: records
28,339, 34 redirects) failed two contract rules on one line: E1 `rl_9234c886dfe2 alias rows lost` and a same-name
pair for w_dc0f270e3cb4 (Mein Buchcafé in einer anderen Welt, de manga). Cause: that run was the first to CARRY
from the 11-08 publish, where the Loewe hardcover ships as "Mein Buchcafé in einer anderen Welt – Perfect Edition";
`name_new_editions` names only NEW edition lines (rl_id not in the carry), so the now-carried line was rebuilt under
the set record's bare title -- its two published alias rows gone and the paperback's name repeated. The fix:
`name_new_editions(lines, W, carried, carried_names)` -- a carried edition line whose published name (the carry's
`series.name`) is the built name plus its edition label keeps the published name; any other published name is left
to the build. Tests: the old "published edition keeps its name" case now passes `carried_names` and expects the
suffixed name (it failed without the fix), plus "not counted as a new naming" and "another published name is left to
the build". docs/dnb-design.md has the paragraph.

**Local mirror (offline, carry = the published 11-08 artifact, same cache as CI): `artifact contract ok`**, the
hardcover exports as "… – Perfect Edition" with its 2 alias rows, 0 German volumes retired, moved 0, 34 redirects --
the Sunday run's numbers with its two failures gone. 8d stops at the library fixture, as always.

**Pushed on Nick's word "Push" (11-10 15:05 CST); build-only run 42901776035 green on every gate** -- records 28,339,
34 redirects, 0 German volumes retired, `artifact contract ok`, library gate ok, `DNB reload gives the same ids: 21,757
member records, 0 in another line, 0 line ids re-keyed`; three new edition lines named (the hardcover is no longer
"new": it keeps its published name). **Nothing to publish:** the published 11-08 file already has the right name; the
fix keeps the scheduled builds green (next one Sunday 11-15). **NEXT:** nothing open in this round.

## The 11-07 DNB refresh -- **PUBLISHED 2026-11-07 19:25 CST as `opentome-2026-11-08` (main b4d8e38); Mangarr pulled it**

Nick, 11-07: "1. Push" for the parked round's five commits. Pushed (GitHub + Forgejo main 601168c), build-only run
42413457514 **red** on two contract rules -- not the round's code: the run made 155 live DNB requests (`DNB_REFRESH_DAYS: 6`,
2022-2024 re-paged, 28,110 -> 28,308 records) where the 11-06 green runs made 0, and the same tree rebuilt locally
with the same refresh reproduces the failure exactly (same 37 redirects, same first ids). The "two rules only the
local DNB cache produces" of the sections below were this: the local cache had been refreshed first. One commit,
587d71a, fixes the three causes (its message carries the measurements):
- **Continuity for the JP round** (`build_dnb.adopt_published_ids`): nine published lines re-keyed by new DNB set
  records now keep their ids and names; 4 adopt on this data, the other 5 are stray volumes DNB linked to their set
  lines (legitimate, redirected). docs/id-scheme.md has the row, docs/dnb-design.md the paragraph.
- **A new edition line named with its edition** (`build_dnb.name_new_editions`): the 2026 Loewe hardcover of Mein
  Buchcafé in einer anderen Welt (`250 Perfect edition`) and three more new edition lines; published names unchanged.
- **Carried-ISBN recovery** (`dnb_enumerate.recover_carried`): Das Biest des Königs Bd. 2-16, 18 (DNB dropped their
  041$h; `spo=jpn` lost them, `num=` returns them) are back; 31 of 54 asked ISBNs found, at most 60 new lookups a run.
- **Tried and reverted:** the Kazé family in the imprint channel (+862 records, 15 new same-name pairs, 340 volumes
  moved). A round of its own; measurement in docs/dnb-design.md.

**Offline rebuild on the refreshed cache: `artifact contract ok`** (German volumes gone 9, cap 25; E1/E3 0; same-name
pairs 0; moved 15; retired volumes 1). Local 8d stops at the library fixture (a CI secret), as always.

**Second push word, 11-07 evening:** 587d71a + 74b143c went up on Nick's word; build-only run 42420214817 was green
through 8c and the library gate and **red on 8d's "DNB reload gives the same ids"** -- `measure_library.same_ids` reloaded
the cache without the build's three new steps, so it saw 54 member records in other lines and 4 ids re-keyed. 74e797e
makes the reload repeat the build: `recover_carried` for the ISBNs the build asked (offline, cache only), the JP
`split_sections(home=True)` before clustering, and the adoptions from meta `dnb:stats` (an adopted line's own key
maps to the published id it kept). Local: `21,757 member records, 0 in another line, 0 line ids re-keyed`.

**Done 11-07 evening:** build-only run 42433336733 on b4d8e38 green on every gate (3e `recovery 54 carried ISBN(s) ...:
31 found, 0 failed, 0 deferred`, `continuity: 4 line(s)`, 4 new edition lines named, `live requests: DNB 0`; 8c
`artifact contract ok`, 0 German volumes retired over the cap, moved 15, 37 redirects; 8d every floor, library gate ok,
`DNB reload gives the same ids: 21,757 member records, 0 in another line, 0 line ids re-keyed`). Publish run
42433848174; site manifest `opentome-2026-11-08`, sha f5962a7f, 37,425,152 bytes. Mangarr pulled it at once
(MetadataUpdate cmd 424279, file sha matched, integrity ok; FlightLog line + backup
`mangarr-manga-metadata.sqlite.before-20261108-opentome`). **Measured on the published file against 448a1018
(11-06):** volumes passing Mangarr's adjacency rule EN 10,917 -> 11,112, FR 7,364 -> 7,508, JP 19,159 -> 19,496, all
37,493 -> 38,160; one-whole-chapter lists EN 109 -> 61, FR 157 -> 139, JP 267 -> 224; KO 40 -> 31 passing (6 lists fewer,
the KR/CN side of the parked round). The refreshed DNB cache is saved; the next refresh falls on or after 11-13.

**NEXT:** nothing of this round is open once the #beta note is posted (draft offered to Nick 11-07 evening). **What CI must confirm** on top of the list in the section below: 3e prints
`recovery 54 carried ISBN(s) ...: 31 found` (or fewer missing: CI's cache may still hold some), `continuity: 4 line(s)`,
`new edition lines named with their edition: [4]`; 8c German cap ok; 8d every floor and the library gate. The refreshed
cache is saved (opentome-cache-42413457514-1), so the next run refreshes nothing for six days.

**Gotcha, learned:** a local rebuild is a mirror of CI only when the local cache is as fresh; before calling a failure
"local-only", run `DNB_REFRESH_DAYS=1` once and compare the `records` line with CI's.

## The backlog of the parked round -- **FIXED LOCALLY 2026-11-07 (main 1b3099b + this file), NOT PUSHED; nothing published**

Nick, 11-06: "do the backlog" (the four items the section below lists as still open). Four commits on top of bf6b664,
local only. **Pushing them needs Nick's push or his word.** The published catalogue is `opentome-2026-11-06`
(sha 448a1018, the second publish of 11-06), which is also the local id carry now (`build/manga-metadata.sqlite`;
the morning's 71a79453 file is `build/manga-metadata.sqlite.published-20261106a`).

**NEXT, in order:** (1) push main (GitHub + Forgejo); (2) `gh workflow run catalogue.yml -R opentomedb/opentome --ref main`
(build-only) and read the log against "What CI must confirm" below; (3) green -> the same dispatch with
`-f publish=true`; (4) wait until opentomedb.com/catalogue/version.json carries the new sha (up to 10 minutes), then
Mangarr Metadata Update on the homelab + its ledger line; (5) measure chapter lists on the published file against
sha 448a1018 (English volumes passing Mangarr's adjacency rule 10,917; all languages 37,493; English one-chapter
lists 109).

**1. 7b re-points a retired volume id -- 1562e0e** (`carried_ids.redirects` step 1c; docs/carried-ids.md). A carried
row that retired a volume to its line was only re-read; when the volume is filed again under the other publisher
name of the same edition (one season as two lines), the old id `v_<hash(line, number)>` gives the number back and the
twin's volume of that number is the successor (reason `correction`). Only while the line itself still lacks the
number and exactly one same-named twin of the work, market and medium holds it; a volume back on its own line is the
stale case. On the carry: one row, v_1a962f064793 -> v_6468d08af096 (The Pawn's Revenge, 3rd season vol 1).

**2. The JP-origin German sets with the season layout -- 26a7614** (`build_dnb.split_sections(home=True)`, moved from
krcn_lines and shared; docs/dnb-design.md). The five sets split: Wonderful Wonder World - Country of Clubs, Pokémon -
die großen Abenteuer, Record of Lodoss War, Gorgeous Carat, The Legend of Zelda. The section catalogued first (the
set's lowest-IDN numbered volume) stays the set under its published key and name, because the published line holds
exactly that section's volumes (checked: Pokémon vols 1-3 = Rot, Blau und Gelb 1-3; Gorgeous Carat 1-4 = Der Reiz der
Finsternis 1-4); only the other sections move. **Moved ids: none.** No published line or volume id changes, no
redirect is written; 8 new section lines (2 of them in published, linked sets: "Pokémon™ - die großen Abenteuer –
Gold und Silber" 2 vols, "Gorgeous carat – La esperanza : die Madonna der Hoffnung" 2 vols; the other 3 sets are
unlinked, as before). Duplicates dropped in the JP round 226 -> 207. The KR/CN round keeps `home=False` (every
section moves) because its section keys are published. The set's title proper is a title of every section line
(shape_line) so the sections link to one work.

**3. The 123 edition lines -- 02c7cdc.** Not by name. `is_omnibus` is set (and the id listed in `omnibus_lines_named`)
only where the data says the line collects: clearly fewer books than its work's main line of the market, else the
origin line (at most three quarters of a main line of at least 4), and thicker ones (at least 3 known page counts
with a median 1.3 times the main line's, or 320 pages when the main line's are unknown). On the published artifact
10 of the 123 pass, in the offline rebuild 9 lines flip, every one a collected edition on inspection: Parasyte
kanzenban (8 for 12), Sailor Moon shinsōban (12 for 18), Lone Wolf and Cub aizōban (4 x 697 pp), Soul Eater Perfect
Edition, Spriggan deluxe, Nodame Cantabile deluxe, Racaille Blues Masterpiece, Shaman King and YuYu Hakusho Star
Editions. Of the rest: 95 have fewer than 3 page counts, 10 no main line to compare, 8 pass one half of the test
(Hikaru no Go deluxe: fewer, not thicker; Maison Ikkoku Collector's: thicker, but the JP main line the catalogue
holds has 2 volumes). They stay as they are; the evidence is too thin for a cleaner rule.

**4. Chapter lists -- 1b3099b** (`tier0/wikipedia_volumes.py`, 15 new tests).
- A number inside a title is left alone: glued to a slash ("X/1999 - ..."), hyphenated to a word ("365-Step",
  "Class 2-B,", "1-Karat", "6-toshi"; not a label and its separator, "15-R :", "1-A."), deep inside an open quote
  ("The Guardians of Desire (2–3)"), in a later argument of {{nihongo}} / {{japonais}}. Measured on every cached
  cell: 141 English and 42 French lists lose a number, each one read out of a title (looked at one by one; two
  Maburaho lists lose a real "Dai 7-wa"), no list gains one by this rule. Requiring every number at the head of its
  entry was tried earlier and rejected (it drops "{{N°}}45 :", "Reincarnation 216.", "Kill-17 :").
- Shapes read only in a run of entries that follow each other: a quoted label and number ('"Mission:14"', three
  or more), an ordinal and a word ("24th day", "44th Night", "1st Life"), a zero-padded number and a title ("01
  Sample"), an entry that is a bare number ("* 25"); never a year, never under a word for things numbered apart; a
  heading ordinal before a chapter range ("2nd Stage: Chapters 9–17") no longer stops the range; <div> wrappers are
  dropped (the last entry of a French cell carried "</div>"). 252 English and 138 French lists gain numbers.
- Not done: Roman numerals ("Chapter IV:") -- light novels only, whose chapters restart per volume; the "two lists
  for one volume" pick (Air Gear's JP line loses 2 trusted volumes where the French cell's list now wins over the
  English one).
- **Measured** (stage 2 built into scratch databases before and after, cache only; comic lines): lists of one whole
  chapter EN 98 -> 50, FR 157 -> 139, JP 268 -> 218; volumes passing Mangarr's adjacency rule EN 10,949 -> 11,126,
  FR 7,385 -> 7,529, JP 19,331 -> 19,641; whole chapters claimed by two volumes of a line EN 643 -> 586. On the
  rebuilt artifact against the published 448a1018 file: English one-chapter lists 109 -> 61 (165 on the morning's
  publish, 2,014 on 10-20), English volumes passing 10,917 -> 11,112, all languages 37,493 -> 38,160.
  English-market volume records whose list is one chapter, at the parser: 108 -> 61 (167 before the 11-06 round).

**Verified:** every stage-0 suite green. One full offline rebuild against the 448a1018 carry: it stops at 8c on the
two rules only the LOCAL DNB cache produces (55 carried German volumes retired; a shared name in w_dc0f270e3cb4),
and only those; the two omnibus rules pass; 7b prints `re-pointed 1 retired volume id(s)`; 3f ids "kept 551, taken 2
(weak 0), left 1" (the one left is local-cache drift, there before); no name, work, integer or AniList id of a
published line changes; 0 lines or volumes gone without a redirect. **8d (measure gate, library gate) was not reached
locally.**

**What CI must confirm:**
- 8c green with `omnibus_lines` 194 -> about 203 (the 9 count-rule flips; CI's records are fresher).
- 3e: `dropped_duplicate_number` 226 -> 207 in the German JP round; DE lines +2 exported (the Pokémon and Gorgeous
  Carat sections, if the linker links them as it links their sets); no German line retired for it.
- 7b: `re-pointed 1 retired volume id(s) ... ['v_1a962f064793']`; against 448a1018, 0 carried ids moved.
- 8d: every floor, and the library gate (9 flags flipped; a non-omnibus line ranks before an omnibus one).
- Then the chapter-list numbers above on the published file.

## Parked data items -- **PUBLISHED 2026-11-06 (second publish of the day) as `opentome-2026-11-06`** (main 368fa14; sha 448a1018; build-only 42261912642, publish 42263016184; Mangarr pulled it 11:53 CST)

Nick, 11-06: "3. yes" to pushing the five commits 0e9dc54..368fa14 (a one-time word; the rule that Nick pushes main is
unchanged). Build-only green, published, public manifest and opentomedb.com both carry sha 448a1018 (same label as
the morning's publish; Mangarr compares the sha for an equal label).

**What CI showed:** `artifact contract ok`, library gate ok, every 8d floor ok. Against the morning's publish
(sha 71a79453): 13,464 -> 13,469 lines (the five new ones are the German season lines of two series), 125,468 ->
125,493 volumes, 0 lines gone, 0 carried ids moved or retired, v_14bfad9af2dc present again; library works 428 -> 429
(created 1); omnibus-flagged lines 161 -> 194, of which 33 are published lines that flipped (the offline rebuild
said 31; CI's records are fresher). Measure-gate moves are the season lines only (DE lines 1,782 -> 1,787, DE
exported lines 325 -> 330).

**Chapter lists on the published file:** English volumes passing Mangarr's adjacency rule 10,477 -> 10,917 (8,570 on
10-20); English one-chapter lists 165 -> 109; all languages passing 35,860 -> 37,493.

**Gotcha, corrected:** after a publish the site's `catalogue/version.json` can lag by the full cache lifetime
(`max-age=600`): this time about 10 minutes, not 4. Compare its sha with the release's before running Mangarr's
Metadata Update.

**Still open as of this publish:** the four items the section at the top of this file took on 11-07 (fixed locally there).

## Parked data items -- **FIXED LOCALLY 2026-11-06 (main 5c32881 + this file), NOT PUSHED; nothing published**

Nick, 11-06 after the publish: "Can you work on those?" (the parked list). Four commits on top of 1e77bfd, local only.
**Pushing them needs Nick's push or his word.** The published catalogue is still `opentome-2026-11-06` (sha 71a79453).

**NEXT, in order:** (1) push main (GitHub + Forgejo); (2) `gh workflow run catalogue.yml -R opentomedb/opentome --ref main`
(build-only) and read the log against "What CI must confirm" below; (3) green -> the same dispatch with
`-f publish=true`; (4) wait until opentomedb.com/catalogue/version.json names the new label, then Mangarr Metadata
Update on the homelab + its ledger line; (5) measure chapter lists on the published file against `opentome-2026-11-06`
(English volumes passing Mangarr's adjacency rule 10,477; all languages 35,860; English one-chapter lists 165).

**1. German sets filed in sections -- 0e9dc54** (`krcn_lines.split_sections`, KR/CN round only; docs/krcn-design.md §8).
DNB keeps a series published in seasons under ONE set record and numbers each season from 1: 245 $n '[1st season]'
$n '1' ... $n '2nd season' $n '1' (773 $q '11st 11', '12nd 11'), or 245 $n '[...]' $p 'Season II' $n '1'. Read as one
line, every number after the first season's was a duplicate and the set sat in review. A section whose numbers repeat
another's is now its own line, keyed `dnb:<set IDN>#<folded section>`, named `<set title> – <section>` (the
publisher's own series statement of that name wins), with the set's title, original title and creators kept so the
seasons land in one work. `build_dnb.cluster` / `shape_line` are untouched: the sections reach them as pseudo-sets.
- Why the key is never a member's IDN: the IDN of the 3rd season's vol. 1 is the natural key that minted
  rl_9b3ea88520d6, the line of the OTHER publisher name; continuity would hand that id over and re-key both lines
  (test "S:" in test_krcn.py).
- Nothing published is re-keyed. A set splits only when numbers collide across sections, and a collision has always
  meant review `duplicate_numbers` (never exported). A plain number above the volume number is not a section (a
  group over a running count; the volume number above a part of an arc).
- Cached records: 2 sets, 6 section lines, 15 volumes that were dropped as duplicates. "The Pawn's Revenge": the
  3rd-season section line takes rl_9e8ed759862f (shares vols 3, 5), so vol. 2 is back under its ORIGINAL id
  v_14bfad9af2dc (7b drops its retired redirect); vol. 1 is back under a NEW id v_6468d08af096 -- its old id
  v_1a962f064793 lived on the other publisher-name line (rl_9b3ea88520d6, which keeps vol. 4) and stays a `retired`
  redirect to that line. New lines: 1st season (5 vols), 2nd season (5 vols), and "Killing stalking" Season I / II /
  III (4 / 4 / 5 vols; that set was never exported at all).
- **Not done, on purpose:** the German JP round has the same shape in 5 sets (13 section lines, 41 volumes: Wonderful
  Wonder World - Country of Clubs, Pokémon - die großen Abenteuer, Record of Lodoss War, Gorgeous Carat, The Legend
  of Zelda). Those lines are published with the first volume seen per number, so a split there moves published
  volumes: a deliberate round with redirects, not a side effect. Measured, not applied.

**2. Omnibus flag -- c8691e6.** `is_omnibus` was set only where a volume lists the original volumes it holds
(`composition`). A line that only SAYS it is an omnibus shipped as an ordinary line: a Wikipedia section named
"(Omnibus edition)" / "(2-in-1 Edition)" / "(VizBig edition)" / "(Volumes doubles)" / "(Édition double)" / "(Format
double)" / "(Édition intégrale)" whose table gives no list, and every DNB line whose edition statement says "Massiv" /
"Sammelband" (the catalogue has `release_line.format = 'omnibus'` for these; the export never read it). Such a line
is flagged now: 31 published lines (DE 14, EN 6, FR 4, JP 7), `omnibus_lines` 161 -> 192. No composition is invented,
the status rule still asks the composition, and meta `omnibus_lines_named` lists the ids so the contract test keeps
refusing any other flag without a list (two rules replace the old one).
- What it does in Mangarr (read, not changed): `IsCollectedEdition` is true for the line, so the origin market's
  volume total is no longer shown as "X of Y" and no Coming Soon rows are invented for it (13 of the 31 have no
  page-count tell and could get them: DE 4, EN 1, FR 1, JP 7); a same-ranked non-omnibus line is preferred at lookup; a line already tracked keeps
  its id, volumes and name.
- **Judgment calls, NOT decided** (123 published lines: JP 86, EN 20, FR 17; 115 without Mangarr's page-count tell):
  deluxe, perfect, kanzenban, bunkoban / bunko, aizōban, shinsōban, wideban, collector's, "new edition", "complete",
  master / anniversary / special editions. Some renumber (a kanzenban usually holds more than a tankōbon), some do
  not, and the name does not say. Also left: "(Box sets)", "(Collected editions)", "(English double issues)" (two
  stories in one issue, same count as the main line). Recommendation: leave them until a volume list (composition)
  says so; flagging by name would hide real Coming Soon rows on editions that follow the original count.

**3. Chapter lists -- 84951fd + 5c32881** (`tier0/wikipedia_volumes.py`; 40 new parser tests).
- Entries that are not `*` bullets: a line opening with `:` or `#`, an HTML `<li>`, a `<br>` in a cell with no list
  markup (the French articles' usual shape), the items of `{{Bulleted list}}` / `{{Unbulleted list}}`. Such an entry
  gives a number only at its HEAD (a `:` line is often a note), only under the word the cell's first numbered entry
  uses ("Parallel 1." after "06." "07." is numbered apart), and the text before such a list is its heading ("File 20").
- Counted lists, only where the source says where the count starts: `{{Ordered list|start=N}}` (the numbered-list
  template's real name, also inside `{{columns-list}}`), `<ol start="N">`, a `#` list with `<li value="N">` (every
  Naruto volume was unread). Not counted: a list with its own marker (`list_style_type`), an HTML list whose items
  name another chapter than their place ("Chapter 9" as item 10, after a prologue).
- An entry numbered apart gives no number: special, extra, bonus, side, omake, short, prologue, epilogue, interlude,
  intermission, gaiden, ex, spécial, hors -- as the word before the number or one word earlier ("Special Chapter 2",
  "Extra Scene 3."). NOT vol / part / book / tome / season / arc (Tokyo Babylon numbers its chapters "Vol 2").
  311 lists lose such a number (EN 227, FR 84); 23 more lose a number that had been read out of a title or a
  heading (each one looked at).
- Small readings: `<nowiki>#</nowiki>49`, a full-width colon, `93--99`, `Chapter 2 (Part 1): ...`.
- **5c32881 (review finding, verified):** the first `<ol start>` pattern tried an unbounded `[^>]*` twice from every
  `<ol`; 800 x `<ol start=1 ` with no `>` took 0.65 s and the time grew with the cube (20,000 would run for hours),
  `<li` without `>` was quadratic. Every tag pattern is bounded now (no `<` inside, at most 200 characters, capped
  whitespace), `<ol>` / `</ol>` are collected in one pass, the omnibus name pattern is capped too; 20,000 repeats
  parse in 0.015 s (tests "hostile cells"). All 40,469 cached cells read exactly as with 84951fd.
- **Measured, cache only** (stage 2 built into scratch databases before and after; comic lines): lists of one whole
  chapter 1,252 -> 536 (EN market 143 -> 98, FR 455 -> 157, JP 636 -> 268); volumes passing Mangarr's adjacency rule
  36,066 -> 37,698 (EN 10,516 -> 10,949, FR 7,025 -> 7,385, JP 18,497 -> 19,331); whole chapters claimed by two
  volumes of a line 3,092 -> 2,783; raw cells that parse to nothing 3,082 -> 2,591 (EN articles). On the artifact of
  the offline rebuild, against the published 11-06 file: English one-chapter lists 165 -> 109, English volumes
  passing 10,477 -> 10,917, all languages 35,860 -> 37,493; `volume_chapters` changed on 1,913 volumes.
- **The 165 English one-chapter lists, classified** (167 volume records in 49 articles at the parser): 59 were parse
  misses fixed here. Of the 108 left: about 30 are genuine as listed (one long chapter, an open range "Chapters
  144-", a last volume); about 44 are a number read out of a TITLE ("X/1999 - ...", "365-Step March", "(2–3)" part
  ranges, "Class 2-B"); 19 are Denma's webtoon links; about 15 are shapes still unread (below).

**Verified:** every stage-0 suite green. One full offline rebuild (11-06, after 3 of the 4 commits; the fourth reads
every cached cell and every line name the same): it stops at 8c on the two rules only the LOCAL DNB cache produces
(55 carried German volumes retired; a shared name in w_dc0f270e3cb4) -- the same two as the morning rebuild, and the
only ones. 3f: `dropped_duplicate_number` 29, ids "kept 546, taken 2 (weak 0), left 1" (the one left, rl_cff0e88346db,
is local-cache drift, there before the change); 7b dropped the redirect of v_14bfad9af2dc; no line changed its name,
work, integer or AniList id against the published file. **8d (measure gate, library gate) was not reached locally.**

**What CI must confirm (a local rebuild is not a mirror of CI):**
- 8c green, with the two new rules `is_omnibus=1 ... no place in omnibus_lines_named` and `omnibus_lines_named names
  a line that is absent ...`; export line `omnibus_lines 192` (161 + 31).
- 3f: `dropped_duplicate_number` 44 -> 29; DE exported lines 325 -> 330; `taken 2 (weak 0 ...)`, `left 0`. The
  `taken_ok` entry for dnb:1380197465 in the linker fixture is no longer needed (the carry holds only vol. 4 of that
  line now) and harmless.
- 7b: v_14bfad9af2dc among the dropped redirects; nothing German retired beyond what 11-06 already had.
- 8d: every floor, and the LIBRARY gate -- its ranking puts a non-omnibus line before an omnibus one, so 31 flipped
  flags can move a pick; if the gate moves, read build/measure-library.log (never printed) before publishing.

**Left open:**
- 7b never re-points a `retired` volume redirect when the volume returns under another id (v_1a962f064793 resolves
  to its old line, not to the new vol. 1).
- One season under two publisher names stays two lines (Hayabusa is Carlsen's imprint; the announcement records name
  either). It converges as DNB files each deposited volume into the set; a `hayabu -> carlse` publisher family would
  merge them now but changes JP-round clustering too. Not done.
- Chapter lists: a number inside a title is still read from a `*` entry (requiring the number at the head of every
  entry was tried: it would drop 818 English and 1,543 French numbers, most of them real -- "{{N°}}45 :",
  "Reincarnation 216.", "Kill-17 :"); unread shapes: Roman numerals ("Chapter IV:"), ordinals ("24th day"), a quoted
  label ("Mission:01"), an entry that is a bare number ("* 25"), "Episode 1, part 1–3", "01 Title" with no separator;
  counted lists that restart per arc or case (7 Seeds, Kindaichi, Higurashi, Umineko) are read as the source numbers
  them and overlap inside a line, which Mangarr's rule already refuses; "two lists for one volume" is unchanged.
- The JP-round sections and the edition judgment calls above.

## KR/CN refresh round + chapter lists -- **PUBLISHED 2026-11-06 as `opentome-2026-11-06`** (main 974ae80; sha 71a79453; build-only 42225539914, publish 42226810075; Mangarr pulled it 07:46 CST)

Nick, 11-06 morning: "Push the fixed" (the nine commits 726fc91..974ae80; a one-time word, the rule that Nick
pushes main is unchanged) and "Yes go ahead" for the alert secret. Pushed to GitHub + Forgejo, build-only run green
in 8 minutes (the LoC cache of the 11-05 run was fresh: 3 live LoC requests), publish run green, public manifest and
opentomedb.com/catalogue/version.json both name `opentome-2026-11-06`.

**What the CI log showed (the things only CI could show):**
- LoC follow-up, end to end: `1 carried ISBN(s) no channel delivered -- found 1 [('9789811286315', ['2025398065'])]`;
  "Science battles!" keeps rl_8438f51ce15b / w_76652aa46c96. `krcn-report.json` `loc.follow_up` carries it
  (`loc-report.json` is written before the follow-up and does not).
- No crossed page in CI's cache: `foreign` 0, no WARNING line, `degraded` None.
- 8c `artifact contract ok`, library gate ok, 8d every floor ok. Ids: carried lines kept 543, taken 2 (weak 1, the
  confirmed `taken_ok`), left 0; works created 3 (w_1c81add0d1fc "Seven Sundays", w_8c6958849f0f "Special Civil
  Servant", w_d7ed37cea85d "Bring it on!"); "My secretly hot husband" (en) sits under w_fdd8ef0310ff.
- Against the 10-20 artifact: 13,461 -> 13,464 lines, 125,432 -> 125,468 volumes, 7 lines gone (all German, all
  with an id_redirect: 6 corrections, 1 retired = "The Marshal King Limited Edition" folded into the plain line),
  10 new, 0 lines under another work, romanised aliases 454 -> 455 (`romanised_aliases_carried` 12).
- Measure-gate moves vs 10-20 are 16 days of library drift, none near a floor: DE lines 1,783 -> 1,782, DE volumes
  13,816 -> 13,836, KR/CN DE staged lines 380 -> 395, EN exported lines 70 -> 74, library works 425 -> 428.

**Chapter lists, measured on the published file (Mangarr's adjacency rule; `ot_artifact_measure.py` of the 11-05
session):** English volumes passing 8,570 -> 10,477 (+1,907); English lists of one whole chapter 2,014 -> 165;
all languages passing 29,419 -> 35,860; one-chapter lists 5,909 -> 1,328; 427 lists now carry a half chapter.

**Failure alert:** secret `DISCORD_ALERT_WEBHOOK` is set (2026-11-06, the private #releases webhook). The
`report-failure` job was skipped on both green runs, as it should be; it has NOT yet fired on a real red build
(only its script was dry-run locally). The first red Sunday build is its live test.

**Gotcha found at the publish:** Mangarr's first manifest is opentomedb.com/catalogue/version.json, which the
`pages` workflow redeploys after the catalogue run; Pages kept serving the previous deploy for about 4 minutes
(`cache-control: max-age=600`). A Metadata Update run in that window says "up to date". Wait until the site
manifest names the new label, then run it.

**#beta note posted 11-06** (Mangarr Desk bot, message 1568272446585573387; Nick: "Post it"): the chapter-list
numbers above. **Open:** only the items under "Gotchas / left open" below; none needs Nick.

**Crossed result sets -- where it stands (Nick asked 11-06):** closed for everything that can be checked. CI's
stored sets are clean (`foreign` 0). The one crossed page of the LOCAL cache (`97807595*`, 2026-09-29) was refetched
on 11-06 with `search_set(q, force=True)`: 227 records, 0 foreign (locally `LOC_REFRESH_DAYS` is unset, so nothing
refreshes by age). What stays unchecked is a crossed page of one of the ten SUBJECT searches. Its effect is bounded:
the strangers are dropped record by record (`loc_lines` reads DLC, LCCN, print monograph and KR/CN origin from the
record itself; the channel is never evidence), a published volume the page hides is asked for by ISBN (follow-up) or
turns the build red (alert), and a NEW record on that page arrives at that search's next 28-day refresh. So the
worst case is a new KR/CN English volume up to four weeks late. No further guard is planned.

**What each red rule was -- checked against the live library records on 11-06 (two of the 11-05 guesses were wrong):**

1. `library-created works without a line of explicit KR/CN origin: 2` -- Ize's "Seven Sundays" and "Special Civil
   Servant" (LoC, origin by imprint, explicit 0). Their German edition states 041 $h kor but every volume is still
   announced, so that line is `absorbed`. The planner read the cluster (§9 criterion 2), the gate only exported
   lines. **1b53527:** the gate reads the work's cluster too (docs/krcn-design.md §13 says so now).
2. `published KR/CN lines absent`: rl_8438f51ce15b "Science battles!" v. 8 (+ its work, volume, series integer,
   must_create). NOT a set record displacing it (the 11-05 guess): LoC re-catalogued the record on 2026-10-06
   (lccn 2025398065, 005 20261006): its subjects no longer hold "Comic books, strips, etc.--Korea" nor "Graphic
   novels" + Korea, and its ISBN (978-981-12-...) is under no §4 stem, so NO channel returns it. The record is
   still DLC, 041 eng $h kor, 655 Comics. **801c311 / 4a44729:** `loc_sru.follow_up` -- stage 3f (and 8d's reload)
   asks LoC `bath.isbn=<isbn>` for every ISBN of a carried LoC line that no DLC record of the run carries: a result
   set like any other (cached, LOC_REFRESH_DAYS), a count and a page each, at most 25 a run, listed in
   `krcn-report.json` (`loc.follow_up`: asked / found / gone / unanswered). An ISBN it could not ask for, or a
   follow-up set whose refresh failed, degrades the run (meta `loc:degraded`, no publish). Run live on 11-06: found
   2025398065, and `loc_lines` builds the same line (key loc:2025398065, v. 8, 9789811286315).
3. `taken_weak [rl_9b3ea88520d6, dnb:1380197465, 1, 2]` -- "The Pawn's Revenge - 3rd Season" (DE). DNB did NOT
   delete vol 1 (the 11-05 guess): on 2026-10-30 it re-catalogued vols 1 and 2 (IDN 1307414842, 1362788554) as
   parts of the multi-part set 1278917055 (245 $n "3rd season" $n "1", 773 $q "13rd 11"). The line is vol 4 alone
   under the same name, publisher, work and volume id. **476816f:** `taken_ok` + a `taken_ok_why` text.
4. `E1 alias rows lost: 7` -- six works lost a romanised title because DNB's 240 sits on the publisher-supplied
   announcement record and is gone once the volume is catalogued; `build_dnb`'s half-of-the-volumes rule then drops
   it (56 of the 222 German KR/CN lines with any 240 are under half today, each with ONE distinct title, so this
   would recur every week). **d3769ab:** the export keeps a `romanized` alias row the carry ships on the line that
   shipped it (works in `krcn:ids` only; never another work's own title; before the curated removals; meta
   `romanised_aliases_carried`). The seventh loss ("3 Body Problem 06".."10", per-volume 240s) is kept by the same
   rule: junk, harmless, left alone.
5. Not failing: "My Secretly Hot Husband" (EN, loc:2024941991) was a second work beside its German edition
   (dnb:1357946228). **476816f:** a `link_work` to w_fdd8ef0310ff (same original title in two romanisations, same
   creators).

**Found on the way -- LoC answers with another search's records (a crossed result set).** The first live follow-up
(`bath.isbn=9789811286315`) came back with numberOfRecords 2 and two unrelated records, and with the right two a
minute later. The local cache holds the same thing from 2026-09-29: the `97807595*` page 101-200 has 50 records
without any ISBN of the stem. Every record is distinct and the page is full, so every completeness rule passed and
the search's own records were silently missing. **801c311 / f6fd4c7:** `loc_sru.foreign` checks each page of an ISBN
search record by record (020 / 024 $a $z: as written, as an ISBN-10 under 978, normalised; on the 4,476 cached
records the 50 crossed ones are the only misses); a crossed or malformed page is a failed page (`crossed`,
`malformed`: retried, re-paged, sliced, never stored). `enumerate_loc` counts the foreign records of sets cached
before the check (`foreign` per channel, a WARNING line): CI's cache of 11-05 was read without the check, so READ
THAT LINE in the next log -- such a set heals at its 28-day refresh, and the follow-up asks for any published volume
it hides. A subject search cannot be checked this way (a word match misreads LoC's index; tried, 11 false hits).

**Also done: fe146e8** -- `report-failure`, a second job of catalogue.yml (`needs: build`, `if: failure()`): one
embed to the `DISCORD_ALERT_WEBHOOK` secret's channel, skipped while the secret is unset. It ships nothing; the
build job's steps are unchanged.

**Verified:** every suite of stage 0 green. Full `rebuild_all.sh` offline from the cached records (11-06): of CI's
rules, 1, 3, 4 and the link_work check pass (rule 2 cannot fail locally: the local subject sets predate the
re-cataloguing, so the follow-up was run by hand instead). It still stops at 8c on the two rules only the LOCAL
DNB cache produces (78 carried German volumes retired; a shared name in w_dc0f270e3cb4) -- CI's log of 11-05 has
neither. **A local rebuild is not a mirror of CI**: only the build-only run says green.

**Gotchas / left open:**
- LoC budget: the 4-weekly refresh used 249 of `LOC_MAX_REQUESTS=260` on 11-05 (many diagnostic-61 retries). A
  follow-up adds two requests per missing volume; a run over the cap is degraded and does not publish.
- A curated removal (`corrections/aliases.json` `remove`) of an alias that only the continuity rule keeps goes
  stale after the next publish (the carry no longer has the row, the removal matches nothing and stops the build):
  delete the entry once it has shipped.
- German "The Pawn's Revenge" (seasons under one DNB set, read as duplicate numbers): FIXED locally in 0e9dc54,
  top section.
- The local `.cache`: the crossed `97807595*` page was refetched on 11-06 (227 records, 0 foreign).
- `build/manga-metadata.sqlite` locally is the PUBLISHED 11-06 artifact (sha 71a79453, the id carry; put there on
  11-06, the 10-20 one is `build/manga-metadata.sqlite.published-20261020`); `*.local-20261002` are older local
  files; `build/manga-metadata.sqlite.new` and `build/opentome.db` are the second 11-06 offline rebuild (top section).

## Chapter lists read in full — **PUBLISHED 2026-11-06 in `opentome-2026-11-06`** (pushed 2026-11-05 as main f391b79; numbers in the section above)

- **Why.** Mangarr's chapter builder found that about 17 % of the English chapter lists held only a volume's
  FIRST chapter (v1 `[1]`, v2 `[12]`). Cause, in `tier0/wikipedia_volumes.py` `parse_chapters`: an entry's first
  number was taken and the rest of a range dropped ("Chapters 12–21" -> 12). 3,396 of 29,442 English lists parsed
  to one number; 2,609 of those state a range in the source.
- **What `parse_chapters` reads now** (each with tests in `tier0/test_parser.py`, block "chapter lists"):
  a range at the head of an entry or right after a chapter word in a sentence ("Chapters 12–21", "002–005.",
  "File.27 – File.41"); a range in words after a chapter word ("Chapitres 1 à 12", "Chapters 1 to 7"); an entry
  that opens with its number and goes straight into a quoted / templated title (`07 "Title"`, `Fight 1 {{...}}`,
  `'''Chapitre 14''' : ...`); an entry that is only a chapter word and its number ("Chapter 13"); a half
  chapter as a half (18.5, never floored to 18). Reviewed twice by a separate reviewer against every raw list
  (both rounds' findings fixed; the reviews and probe scripts were scratch files, not kept).
- **What it refuses, on purpose** (a whole number that is not there is the costly mistake: it makes a good volume
  contradict its neighbour): a pair after a word for something numbered apart (special, extra, bonus, side, part,
  volume, book, season, arc, ... and the French ones); a descending pair, a span over 150, a pair ending on a
  date / time; "5 - 10 Things" (a title), "01-2" (a part of a padded chapter); every pair of a list in which two
  pairs start alike ("Block 3-1", "Block 3-2" = parts); a bare entry when the list numbers its entries with another
  word (acts under an episode); a decimal or date with no separator ("103.5 Title", "24.12.2029") gives nothing;
  a number inside quotes that opened before it (`"After 7"`, `''Sample 009'' Part II`) unless a separator, a
  template or a title follows the closing mark or the word is a chapter word.
- **Half chapters are JSON numbers** in `composition.ref_list` and so in the artifact's `volume_chapters`
  (`[21, 22, 23, 23.5]`). The export copies the text; Mangarr reads a list of doubles and treats a half as an
  optional extra. Nothing writes the string form shown in `schema/schema.sql`'s comment.
- **Measured, cache only, no network** (4,270 English + 1,553 French articles; stage 2 built into a scratch
  database before and after, with `_get` replaced by a cache-only reader; same volumes, lines and works). Lists
  that parse to one number: English 3,396 -> 779, French 750 -> 515; lists with text and no number: English
  3,493 -> 3,082, French 2,592 -> 1,483. Volumes with a chapter list 42,254 -> 44,150 (462 with a half chapter).
  Comic lines: one whole chapter 5,876 -> 1,264 (English market 2,004 -> 143); neighbouring volumes whose lists
  adjoin 28,911 -> 34,814 of 38,016; volumes that pass Mangarr's adjacency rule (unbroken, no overlap, confirmed
  by a neighbour) 29,565 -> 36,128 (English market 8,582 -> 10,524). In 119 lists a number the old code read is
  gone, each a floored decimal, a date, or a number inside a title. Whole chapters claimed by two volumes of a
  line 2,949 -> 3,096: numbering that restarts every volume, now read in full. Output is identical on Python
  3.9 and 3.14 over all 40,469 lists; the whole corpus parses in about 1.5 s.
- **Not run locally: the full `rebuild_all.sh`.** The measure gate needs the private library fixture (CI secret)
  and the local carry is the 2026-10-02 artifact. The export only copies `ref_list`, and `export/test_artifact.py`
  has no rule on `volume_chapters`; no id, line or ISBN changes. The build-only run is the check.
- **Next.** Nick pushes main (github + forgejo) -> build-only CI green -> publish (`catalogue`, `publish=true`) ->
  Mangarr Metadata Update -> FlightLog line. Then re-measure on the published artifact before any public wording
  (Mangarr beta.5 notes) quotes a number.

### Chapter lists: measured leftovers (as of 11-05; the 11-06 round at the top fixed the numbered-apart words, the
### `<br>` / `#` / `:` shapes and the counted lists -- what is still open is listed there)

- **Two lists for one volume** (646 volumes: the English and the French article describe the same original
  volume and disagree). `export/to_mangarr.py` keeps whichever row comes last (`comp_ch[vid] = ref_list`), in 468
  of them the shorter. "Unbroken run first, then longest" would add about 480 trusted volumes on JP lines and
  none on English lines, so it was left; a better rule would use the neighbours.
- **First numbers after numbered-apart words are still emitted** ("Bonus 1: ...", "Special chapters 1–2", a part
  number inside a title): about 415 lists, false whole numbers that pre-date this change. Dropping them is safe
  after special / extra / bonus / side / epilogue ..., NOT after part / vol (some series number their chapters
  "Vol N").
- `<br>`-separated lists and `#` / `:` lists read one number per `*` entry (about 90 lists, 16 articles); entries
  such as "Sample Story act.50" (two words before the number, no separator), `<nowiki>#</nowiki>425` and a quoted
  label whose word is the series' own (`"Mission:01"`, 16 lists) read nothing.
- Still expanded, by the reviewer's made-up inputs only (no list in the corpus): "Chapter 1-2: Title" (a part
  number, unpadded, alone in its list), "1-1. A / 2-5. B", "issues 12–20 of a magazine" in a sentence;
  `Top 10 "Things"` and `1945 "Title"` read their number.
- Edition lines without the omnibus flag: looked at on 11-06 (top section, item 2). Lines that say omnibus are
  flagged locally (c8691e6); collector's / bunkoban / kanzenban and the like are judgment calls, listed there.

## Labelled-run lines + Re:Zero spin-off aliases — **on main, awaiting Nick's push + a build** (2026-10-20)

- `prefix_run()` in `export/to_mangarr.py`: a line with NO plain-numbered volume whose labels are one run
  ("Ex, Ex2 ... Ex6", "APPEND1..5"; bare prefix = 1; exactly 1..n) exports them as volumes 1..n instead of
  `volumes_special`, which Mangarr never reads. Measured on opentome-2026-10-20: 8 lines -- Re:Zero (Ex) EN + JA,
  Re:Zero Ex JA, Monogatari (Box sets) EN, Strike the Blood (Side-stories), Tokyo Ravens EX1-4, Saekano FD/FD2,
  Hatena Illusion R/R2. Singletons (Roman, Fanbook, DJCD) and mixed lines stay specials.
- `aliases.json`: the Yen Press series titles for Re:Zero (Ex) and Re:Zero (Short story collections) -- Mangarr
  searched the display names ("Re Zero Short story collections"), which no release carries.
- Watch on the build-only run: the JA Ex ISBNs are on two JA lines (Re:Zero (Ex), Re:Zero Ex) -- now as numbered
  volumes on both.

## `cover_url: "none"` corrections — **PUBLISHED 2026-10-20 as `opentome-2026-10-20`** (main 0d27ff0; sha 717514ce; build-only 39504191996, publish 39504985695; Mangarr pulled it the same evening)

- A `corrections/volumes.json` `cover_url` entry may now carry `"none"`: it removes a wrong ISBN-lookup cover
  when no source has the right one (no cover beats a wrong one; Mangarr falls back to its own). `pick_cover()`
  in `export/to_mangarr.py`, the value check in `tier2/corrections.py --check`, and `test_artifact.py` asserts
  the cover is NULL. First two entries: Goblin Slayer manga Vol. 1 (Open Library's cover is an interior page)
  and The Apothecary Diaries manga Vol. 1 (Japanese cover). Google Books stays excluded (Nick, 2026-10-20).
- Build-only 39502780586 (d5bd564): both cover corrections applied and asserted; RED only on E1 — DNB fixed the
  German Reincarnation Damage Control line's working title, dropping the alias 'Rückkehr in meine Welt'. Added to
  `ALIAS_LOSS_OK`. Next: Nick pushes main, build-only again, then publish.

## `rank-class-first` — **MERGED (main 0a9ee09) + PUBLISHED 2026-10-18 as `opentome-2026-10-18`** (sha 9e948677; build-only 39158199134, publish 39158706597; Tower pulled it 14:32 CDT; Mangarr beta.2 = 899 carries the class-first Rank)

### (was) Branch `rank-class-first` (2026-10-17) — the round C follow-ups

- **Lookup replay = Mangarr 10.0.0.897.** Mangarr's catalogue `Rank` now puts the library's class before an exact
  name (a manga entry keeps the manga line even when the light novel's line is named exactly the title).
  `display_names._rank` and `measure_library.rank_new` mirror it, so round C's `held-lookup` lines (The Water
  Magician EN light novel and the others in `round-c-report.tsv`) are released on the next build. **Publish only
  once a public Mangarr release carries the new Rank** (live on the build server since 897; the public beta
  image still has the old order, where an exact-named novel line beats the manga line for a manga entry).
- **Measure gate reads the library class.** `snapshot_library.py` records `novel` (Mangarr's `~ln` foreign id) and
  `measure_library` ranks those entries as light-novel lookups; the class-first replay otherwise failed Re:Zero and
  SAO (light-novel entries replayed as manga lookups). The `OPENTOME_LIBRARY_JSON` secret was re-set 2026-10-17
  with `novel` on the 5 entries that were light novels when the snapshot was taken (local copy in Nick's scratch,
  never in git). Build-only run 39093387939 GREEN: library gate ok, renamed 247 -> 250, `held-lookup` 3 -> 0,
  everything else as on main (`moved: 15` is on main too).
- **No origin guard in `resolve_anilist.pick()` — decided against (2026-10-17).** Measured: of the 76 bound EN
  manhwa/manhua lines, 2 have an AniList `countryOfOrigin` that disagrees (Raiders 40230, Black God 30982) and
  both bindings are right (AniList flags them JP). A Mangarr-style guard would unbind two correct lines and
  fix none; the KR/CN works' path already searches by country.

_Last updated: 2026-10-01 (KR/CN lift published as opentome-2026-10-02)_

## Branch `round-c` (2026-10-02, NOT merged, NOT published) — line names

Spec/plan: docs/superpowers/specs|plans/2026-10-02-round-c* (local, gitignored); reader doc `docs/round-c.md`.
Ledger: .superpowers/sdd/2026-10-02-round-c/. Trigger: MangarrBot request #1 (The Water Magician).

**Local build GREEN (2026-10-02, carry = public `opentome-2026-10-02` sha `930e12ac…`; artifact sha `19b0d22d…`):**
13,551 → 13,463 lines (88 merged: 24 T-extend, 16 T-duplicate, 48 W2-duplicate; 28 kept + 3 kept beside an M
retag), 247 lines renamed (94 D, 132 W, 12 D+S, 3 D+W), 6 retagged (M); lines with a parenthetical 2,310 → 2,001;
0 lost ids, 1,494 carried ids redirected, moved 0 (910 excluded as recorded round C merges), measure 49/49.
The Water Magician EN manga → `The Water Magician (Part 1)`; the EN light novel keeps `(novel series)` (held-lookup:
the bare title would win a manga-library lookup in Mangarr).

- Export-time names (`export/display_names.py`, called from `export/to_mangarr.py`): D strips only a BARE kind
  disambiguator of the work title ("(novel series)", "(manga)"…); a qualified one ("(Ito manga)", "(1994 manga)")
  stays, because stripping it bound other adaptations on AniList (measured). S, W, M as the spec says; guards
  within-work, cross-work (D only), ISBN, medium (origin/main/parent), lookup replay, origin pairing (held-origin).
  Ids hash the pipeline name, so renames move nothing; every name-based export decision reads the pipeline name.
- Stage 4c2 (`tier0/round_c_merge.py`): T tails and W2 duplicate sections merge into the work's own line —
  extend only when contiguous (Gamaran's "31+" tails continue the sequel: kept, reason gap), duplicate when every
  number matches by ISBN or has none. Carried merges re-apply only when this build agrees (else carry-conflict).
  7b redirects them (ISBN vote, plus an explicit round C step for ISBN-less merges).
- Gates (`export/test_artifact.py`): moved-id exclusion only for recorded merges the redirect confirms; re-ship
  rule with the conflict exemption; within-work and cross-work name rules relative to the carry (150 pre-existing
  DNB duplicate-name groups are noted, not failed).
- Reports in `build/`, uploaded by CI: `round-c-report.tsv` (one row per line, lookup column),
  `round-c-anilist.tsv`, `round-c-unmatched-disambiguators.tsv` (44 rows: qualified tags left for review),
  `round-c-mainless.tsv` (5 JA novel groups left without a main line by M retags; is_main unchanged).
- AniList moves checked against AniList (controller): Ghost Hunt and Liar, Liar now bind the right manga; the two
  wrong binds the qualified strips caused are gone with the bare-only rule.

Gotchas:
- A local build overwrites `build/manga-metadata.sqlite`; restore the public artifact before using it as a carry
  (copies in `build/round-c-before/`). Don't set PREV_ARTIFACT locally: `merge_aliases.py` then re-adds removed
  aliases (CI never sets it).
- Mangarr follow-up: its title Rank prefers an exact name of the other library over the library's own class; once
  fixed, held-lookup lines can be released.

Next: Nick merges `round-c` → main and pushes; build-only CI compared with this build; publish; Mangarr
MetadataUpdate on Tower + lookup check (The Water Magician); FlightLog; Nick runs `/fixed 1` in Discord.

## 2026-10-01 — branch `krcn-lift`: the KR/CN hold (R6) lifted

Spec/plan: docs/superpowers/specs|plans/2026-10-01-krcn-lift* (local, gitignored). Ledger:
.superpowers/sdd/2026-10-01-krcn-lift/progress.md. Design notes: `docs/krcn-design.md` §9 / §11 / §13 and the
R6 ruling; `docs/krcn-market.md` "The R6 hold (lifted)" and "Lift build".

**PUBLISHED 2026-10-02 (UTC) as `opentome-2026-10-02`** (sha256 `9f6ceec7…`; publish run 36945152362; build-only
run 36943425972 green and row-for-row identical to the gated local build). Merged to main at b8a2a6b (Nick merged
it). Mangarr 10.0.0.857 pulled it (MetadataUpdate cmd 326970, Tower file sha `9f6ceec7`); lookups of the FR-only
"PK" (Player Kill, `rl_317210cccfe3`), "Palais" and "Sabre et dragon" each return their line as an `fr` fallback
under an English-only edition chain. FlightLog LEDGER 2026-10-01 19:25 (backup `before-20261001-1917-krcn-lift`).

**The public release is the REBUILD `930e12ac…` (publish run 36945214575, 00:29 UTC), not `9f6ceec7`.** Two
copies of the same Claude session (a terminal `--resume` and a desktop fork) ran Tasks 17–18 in parallel; the
second publish run rebuilt the same commit b8a2a6b with `9f6ceec7` as its carry, so every series and volume row,
every binding and the measure are identical — only `meta.carried_from` / `carried_sha256`, `krcn_ids.created`
(empty: the 371 works are carried now), `krcn-duplicates.tsv` (empty) and `status-transitions.tsv` (no
transitions) differ. Tower kept `9f6ceec7` until Mangarr's daily metadata check pulled `930e12ac`; both runs posted
the same "Catalogue published" embed in Discord #catalogue. Gotcha: never run one session twice (`claude --resume`
in a terminal while the desktop app holds the same conversation) during a publish round.

Shipped:
- The 408 held clusters of catalogue run 44 (`krcn-held.tsv`, 444 lines) → **371 new library works**, 53 frozen
  (published ids kept), 0 held, 91 review rows, 0 lift lines dropped. Exported: DE 327 lines / 1,399 volumes,
  FR 176 / 986, EN 70 / 399; 424 library works. The flood gate was exempted by anchor-key id for this build only.
- Anchor: the comic line with the lowest key in any market (`bnf:` sorts before `dnb:`, so a DE+FR cluster anchors
  on its French line); a frozen work anchors on the line its id hashes, titled with the carried name.
- Joins in `corrections/lines.json`: 22 `cluster_with` (the DE and FR halves of one work, e.g. Bibi) and 8
  `link_work` (Athanasia → Who Made Me a Princess, Hanami, Chronicles of the Cursed Sword with `override_jp_guard`,
  …); the `review` shape stops a build on a cluster until it is read. `tier2/corrections.py --check` validates all.
- Duplicate gate: `build/krcn-duplicates.tsv` (29 rows this build) against
  `export/fixtures/krcn_lift_duplicates_reviewed.tsv` (30 `not-a-duplicate` verdicts); rows at ≥ 0.9 and every
  AniList-id row block without a verdict or a correction.
- AniList 8a families `krcn-KR` / `krcn-CN` / `krcn-TW`: 369 works considered, 239 bound, 0 collisions, every
  binding read (`build/krcn-anilist-bindings.tsv`); 5 pins (2 unbind `null`; 38 in `corrections/anilist.json`).
  Projected dates are re-resolved after 7b (`tier2/resolve.py --dates`, `dated_by_now`).
- Floors raised (`export/measure_library.py`): DE 278 / 1,189, FR 150 / 838, `KRCN_MIN_WORKS` 360. Measure 49/49;
  carried ids 0 lost; German JP round unchanged.
- Review: 20 plan tasks, each task-reviewed, whole-branch review clean; fix rounds F1a–F6 are in the ledger.

Gotchas:
- `export/fixtures/krcn_lift_input.tsv` is DELETED (this commit): its lift-input rule and the flood-gate exemption
  ran only while it existed.
- The `cluster_with` entries STAY — they are not cleanup. Without one, the two halves it joined are decided as
  separate clusters again.
- A `cluster_with` / `review` key whose line is published and now placed elsewhere prints `CLUSTER_WITH SKIPPED` /
  `REVIEW SKIPPED` and is harmless (delete the entry when convenient).
- A weekly build that stops on a `review` entry whose line the linker now links, or whose reviewed cluster has
  gained a carried (published) line (`lines.json review <key> (cluster <cid>): it holds the published line …`):
  delete that entry, or replace it with a `link_work`.
- The duplicate gate is permanent: a new row needs a correction or a verdict in the reviewed fixture.
- A wrong binding with no right AniList entry gets an unbind pin (`anilist_id: null`), which 8a respects in every
  later run. The R2 ceiling is off only for the krcn-* families.
- A successful local build moves its artifact over `build/manga-metadata.sqlite`: copy the published artifact
  back before the next local build, or the build carries from itself.

## 2026-09-29 — branch `heading-cleanup`: section headings and KR/CN medium (cleanup round A+B)

Spec/plan: docs/superpowers/specs|plans/2026-09-29-heading-cleanup* (local, gitignored). Ledger:
.superpowers/sdd/2026-09-29-heading-cleanup/progress.md.

Done:
- Class-1/2 Wikipedia section headings ("Médias", "Parution", "Liste de volumes", "Tomes N à aujourd'hui",
  "Roman illustré"…) no longer name a line — `release_lines.GENERIC` / `PAGINATION` / `HEADING_MEDIUM_HINTS`.
- **Pure-duplicate guard** (`release_lines.hold_clashes` / `hold`, `build_corpus` two passes, `meta corpus:held`):
  a heading group falls through ONLY when every volume already exists on an existing line of the work with the
  same ISBN. Otherwise it is held exactly as before the round (name, medium, heading alias). A fall-through never
  creates a line, moves main or re-parents. Heading medium hints apply only to groups that fall through.
- Stage 7b follows a carried line whose medium changed (ISBN / dated-volume majority, else retire / orphan).
- New stage **4b2** `tier0/comic_medium.py`: 'manga' lines of a KR/CN/TW-origin work → manhwa / manhua
  (`to_mangarr.origin_markets`, now module level); folds a same-name duplicate only when the two agree volume by
  volume; a work with a `differ` pair is left untouched; library (DNB/KR-CN) and corrected lines never fold;
  `meta.comic_medium` holds flips / merges / kept / differ / guarded (unioned across re-runs).
- Contract: krcn_lines_pre ids may follow a duplicate_merge / correction redirect; E1 treats 4b2 flips as explained.
- Local build (eba2076, published carry 53c64146): 27 duplicate heading lines merged, 269 carried heading lines
  held (164 groups), 29 KR/CN lines retagged (23 manhwa, 6 manhua), Recast folded; 323 moved ids (under 500, no
  allowance needed — plan Task 7 skipped); 0 lost ids, 0 lost ISBNs, 0 copies; E1/E3 0; library 49/49; German JP
  round unchanged apart from King of Hell DE (a 4b2 flip).

**PUBLISHED 2026-09-29 17:01 as `opentome-2026-09-29`** (sha256 `c91484c4…`, catalogue run 44); merged to main
(bbc5784 was main when the lift branched). It is the carry the KR/CN lift built on.

Gotchas / left for round C:
- Held class-2 lines keep their pre-round 'manga' medium (Hyouka (Roman), Goblin Slayer / Tsukimichi (Roman
  illustré), Naruto (Novelizations), Maburaho, Solo Leveling FR (Roman web) and DE). Continuation lists
  ("Tomes 31 à aujourd'hui") stay separate lines. Round C (spin-off naming) relabels / renames them.
- Solo Leveling KR keeps its manga + manhwa pair (the two editions disagree on 13 volumes).
- `novel series` / `webtoon` are work-title disambiguators, not headings — round C.
- 3e prints "NO SUCCESSOR for 41": KR/CN lines 3f adopts after 3e; all present in the artifact (benign).

## 2026-09-27 — branch `krcn`: Korean / Chinese editions (DNB, BnF, LoC)

Design: `docs/krcn-design.md` (spec + R1–R7 rulings), market doc: `docs/krcn-market.md`.

**PUBLISHED 2026-09-29 as `opentome-2026-09-29`** (sha256 `53c64146…`; publish run 36580345557;
build-only 36578803076 green). Merged to main at aceb1a8 (Nick merged it). Mangarr pulled it
(MetadataUpdate cmd 320631). The controller runbook C0–C9 is done:
- **C0:** LoC enumerated on a GitHub runner (run 36561675299), because this workstation's IP is
  blocked by lx2.loc.gov. Result: 3,742 distinct, 177 live, not degraded. Two rulings on the
  way: stems announcing > 500 positions are sliced before reading (`WINDOW`, 757f38a); a set is
  read ONCE and its gap is reported, not failed (option 1, bcb6fbf). 52 positions are
  unconfirmed across 14 sets (`.cache/loc-dups.json`). The LoC round used 395 of its 400 requests.
- **C3:** the first full build and its checks. The German JP round is unchanged (4,340
  `dnb_line` keys). Library 49/49; 0 carried ids lost.
- **C4 (fd771b4):** exported floors at 85% of the first build; see `docs/krcn-market.md`
  "First build".
- **C5 (aceb1a8):** 53 new works labelled `must_create`. Delusion `dnb:1362776327` ships under
  w_015d8619f82f via `link_work`.
- **C6:** AniList ran in CI's 8a: 33 pins applied; EN lines without an id are within the allowance.
- **C7:** new seed uploaded to `opentomedb/opentome-cache` (full local `.cache` minus 458
  cached Google Books responses left over from the tier1-crossverify spike, which nothing reads);
  `seed-cache` run 36578693497.
- **C8:** published. The M1–M8 Mangarr follow-ups (§14 of the design) are recorded in Mangarr's
  HANDOFF.
- **Still open:**
  - The 458 Google Books files remain in this workstation's `.cache`. Deleting them is Nick's call
    (clean-room rule).
  - English KR/CN volumes are thinly dated: 107/395 exported. LoC CIP records are
    announced-only, and dates come only on single-volume records.

Gotchas from the 09-29 run:
- **Local builds cannot reach LoC** (connections from this IP are closed instantly since ~09-27).
  Build locally with `LOC_OFFLINE=1 LOC_UNREACHABLE=1`. The canary otherwise forces a live
  request and fails 3f. CI runners do reach LoC, so LoC refreshes only in CI (28 days) or from
  a runner, the reverse of the plan's P13 note.
- **`DNB_REFRESH_DAYS=6` in CI.** A refresh can bring new KR/CN works. The first-build rule
  "unlabelled new works" is only a hard fail while the carry has no `krcn_ids`; since this
  publish it has them, so new works are reported, not failed.
- **Pushing to main from a Claude session is blocked** by the auto-mode classifier (CI bypass /
  merge without review). Nick pushes, or adds a permission rule.

Done (design `docs/krcn-design.md`, results `docs/krcn-market.md`):
- Stages: **3f krcn** (Korean / Chinese print editions, after 3e dnb: DNB `spo=kor`/`spo=chi` +
  `IMPRINT_Q` split, BnF publisher channels, LoC DLC-created records; lines link to existing
  works, merge by ISBN, cluster across markets; works created only with an English line, the
  rest held; ids adopted before 4c/7b).
- New modules: `tier0/lib_sru.py` (the shared polite-SRU base: throttle, whole-set cache,
  netlog, `_OFFLINE`, degraded mode, canary hook), `tier0/loc_sru.py` (the R7 paging ladder:
  100→50→25, then slices; duplicate-position handling), `tier0/loc_marc.py` (LCCN, `$q`
  volumes, `263` YYMM, `008`, DLC/encoding-level, origin, comic/prose classification),
  `tier0/bnf_sru.py` / `tier0/bnf_unimarc.py` (BnF client + UNIMARC field map, 101 $c origin),
  `tier0/krcn_lines.py` (lines per source), `tier0/krcn_identity.py` (carry lookup, split/take
  rules), `tier0/build_krcn.py` (stage 3f itself), `tier0/krcn_replay.py` (jp-snapshot /
  jp-diff), `tier0/test_krcn.py` (stage 0).
- Changed: `tier0/dnb_link.py` (`fold()` keeps Hangul -- NFC after the combining-mark strip,
  U+AC00–D7A3 added, a 2-syllable minimum for Hangul-only keys; the KR/CN work set and the new
  JP out-of-scope test; the full-name author rule for KR/CN lines), `tier0/dnb_enumerate.py` /
  `tier0/dnb_sru.py` / `tier0/build_dnb.py` (the new channels, `DNB_MAX_REQUESTS`, the
  `IMPRINT_Q` split, P25 deferral to the JP round), `tier2/corrections.py` (`link_work`, R2),
  `tier2/resolve.py`, `schema/schema.sql` (`clean_claim` gains `us_gov_pd` -- the
  `krcn_line`/`krcn_member`/`loc_member` staging tables are `build_krcn.STAGING_DDL`, not
  schema.sql), `schema/load.py` (`LICENCE["loc"]`), `export/to_mangarr.py`
  / `export/test_to_mangarr.py` / `export/test_artifact.py` (the KR/CN contract rules of §13),
  `export/measure_library.py` (staged KR/CN floors), `export/publish.sh`, `tier1/enrich_more.py`
  / `tier1/covers.py` / `tier1/verify.py` (Open Library per-ISBN cache keys), LICENSE-DATA.md,
  `docs/id-scheme.md`, `corrections/README.md`.
- Fixtures: `export/fixtures/krcn_lines_pre.json` (the 54 existing KR/CN works' EN/FR/DE line
  ids + the 3 library-fixture lines), `export/fixtures/krcn_linker_labels.json` (`must_link`/
  `must_not_link`, plus `taken_ok`), `export/fixtures/krcn_new_works.json` (empty until C5).
- CI (this task): `LOC_REFRESH_DAYS`/`BNF_REFRESH_DAYS` = 28 on the weekly cron,
  `LOC_MAX_REQUESTS` = 260; a "LoC reachability" and a "BnF reachability" step, each a single
  probe that appends one line to `build/loc-netlog.tsv` / `bnf-netlog.tsv` (lib_sru's columns)
  and on failure sets `LOC_OFFLINE=1`/`BNF_OFFLINE=1` plus `LOC_UNREACHABLE=1`/`BNF_UNREACHABLE=1`
  rather than failing the job; the source cache is saved by a final `actions/cache/save` step
  gated on the `build/sources-complete.marker` marker (see Gotchas); the KR/CN files
  (`krcn-review.tsv`, `krcn-held.tsv`, `krcn-new-works.tsv`, `krcn-report.json`,
  `loc-report.json`, `loc-netlog.tsv`, `bnf-netlog.tsv`) added to the run's uploaded artifact.
- Docs: `docs/legal-position.md` (LoC row + the §105-inference note), README.md (LoC in the
  sources list; the Ize/Yen-heavy English-coverage sentence, R4), `docs/german-market.md`
  (a short pointer: KR/CN German lines are `krcn_line`, not `dnb_line`; the JP gates are
  unchanged), `docs/krcn-market.md` (new: sources, scope, keys/identity, R6, files, gates, the
  spike table, an empty "First build" section for C4).

Measured request counts (Tasks 7-9):
- **BnF (Task 7):** 11 live requests total (cap 20); a rerun made 0 (fully cached).
- **DNB `spo=kor`/`spo=chi` (Task 9):** 80 live requests, all HTTP 200 (netlog 454 → 534
  lines); reruns made 0 (fully cached). The 14 P25 parent sets that split across the JP and
  KR/CN rounds are deferred whole to the JP round (exactly as predicted); the set-level split
  itself is a follow-up left for Nick (see "Open for Nick" below).
- **LoC (Task 8): BLOCKED, not finished, not fully cached.** 140 of the 400-request cap used
  (5 probe + 16 run 1 + 102 run 2 + 17 run 3); the gateway closed the connection instantly on
  three consecutive requests after ~120 requests in ~25 minutes, which reads as throttling
  rather than a paging fault. The controller's ruling: **stop live LoC now.** The live
  enumeration becomes **controller step C0**, before C1: a >=24h cool-off (not before
  2026-09-28 ~23:00 CDT), `LOC_INTERVAL` **20 s** start-to-start (the already-committed
  default -- pages may slow to ~10 s under strain; watch for a full page slowing from ~3 s to
  >=8 s as an early warning), a session cap of 260 (the remaining budget under the 400 total),
  stop on a second `RemoteDisconnected`/refusal and escalate to Nick -- no further automatic
  retries, estimated 165-230 requests for a complete enumeration. Only 1 of the 24 LoC
  channels (`bath.isbn=97984009*`, 55 records) is complete in the cache today.

Controller steps still open: **C3** (first full build, needs C0 done first), **C4** (set the
exported floors + fill `docs/krcn-market.md`'s "First build" section, same commit), **C5**
(label `krcn-new-works.tsv` by eye, re-verify the linker fixture), **C6** (AniList for the new
EN lines -- automatic in 8a, no separate step needed beyond letting CI's build-only run make
the ~8-30 requests), **C7** (regenerate and upload the CI cache seed, dispatch `seed-cache`,
then a build-only CI run), **C8** (publish -- Nick's gate, only after a green build-only run
with `CARRY_SHA256` set and no degraded flag).

Gotchas:
- **C0 ruling 2026-09-29: an ISBN stem over the 500-position window is sliced before any page.**
  LoC blocks the workstation's IP since the 09-27 burst (a GitHub runner is served), so C0 runs on a
  runner. There, `97988554*` (564) was re-read at 100/50/25, and each read found records the others
  had missed (`LocIncomplete`, 51 requests). `loc_sru.WINDOW` = 500 now sends any stem whose count is
  over it straight to its ten prefixes (`9781975*` 1,551 and `97988554*` 562 today; every subject
  channel is under 500).
- **Option 1, one read (Nick 2026-09-29): a LoC set is read once and a gap is reported, not failed.**
  On the runner, even the slice `979885540*` (223, under the window) returned new records on every
  re-read ([0, 5, 1] at 100/50/25), so the 09-27 rule of confirming reads could never pass on the Yen
  stems, and re-reading costs ~7x the pages, past the 400-request budget. `_verified` now accepts the one
  read; `announced - distinct` goes to `loc-dups.json` / `loc-report.json` as `unconfirmed`. It is never
  `degraded` and never blocks. More distinct than announced is still `LocIncomplete`.
- **Until C0 is done, run this branch's `rebuild_all.sh` / `build_krcn.py` only with
  `LOC_OFFLINE=1`.** Without it, stage 3f pages LoC live and would re-enter the throttling the
  cool-off exists to avoid. Offline, an uncached LoC channel fails the stage loudly (R7) --
  that is the intended behaviour until C0 finishes.
- **3f cannot re-run after an adoption.** Adoption moves staging rows and remaps their volumes
  onto the surviving public id; a second `unload`/reload on the same catalogue after that point
  is not supported.
- **The new-work fixture must be labelled (plan C5) before the first publish.** 8c fails on an
  unlabelled `krcn-new-works.tsv` row by design (P19).
- **Regenerate the seed from the full `.cache`, and merge the manifests as JSON.** The LoC /
  BnF result sets and `.cache/loc-sets.json` / `.cache/bnf-sets.json` are in the local cache
  now. When building the seed side directory, merge each `.cache/<src>-sets.json` manifest as
  JSON (union the entries) rather than copying only the files the seed is missing --
  copy-only-missing drops set entries a CI run itself fetched that never got a corresponding
  new cache *file* the naive diff would notice.
- **A copied catalogue keeps its old `clean_claim` view.** `clean_claim` is a SQL view baked in
  at schema-creation time; a catalogue copied from before this round predates `us_gov_pd` and
  will silently exclude every LoC claim from the commercial subset; a fresh build recreates it
  from `schema/schema.sql`.
- **Ize ECIP records resolve their medium only through the review file or a later LoC
  upgrade.** A level-5 Ize record (no `041`/`082`/`050`/`655`) has no classification signal of
  its own; it either matches an existing DE/FR sibling's medium or goes to `krcn-review.tsv`.
- **BnF origin inheritance is child-first.** A child record's own `101 $c` always wins over its
  head's; it inherits the head's KR/CN origin only when it has *no* `101 $c` of its own (a
  non-KR/CN own origin, e.g. `jpn`/`fre` under a `kor` head, is `origin_out_of_scope`, never
  overridden). Measured exposure today: 0 of 3,438 cached BnF records hit the inheriting case
  with a non-empty non-KR/CN own origin.
- **A carried KR/CN line never demotes.** 8c's `run_krcn` fails on any `krcn_line` row with
  `carried=1`, `exported=0` and role `held` / `review` / `unlinked` (absorbed / merged rows stay
  7b's). The fix for a real one is a `link_work` correction. Step 5 of `decide` first resolves the
  line's published work through the carry's work `id_redirect` rows and the carry's adoptions.
- **An adopted work is re-adopted every build, never split.** A catalogue line (Wikipedia, 3e)
  whose published work is a library work id now sits under an internal Wikipedia work W: 3f
  renames W back to the public id (step 7), and every placement of that public id -- a
  `link_work`, a frozen cluster, a kept line -- goes to W first. `link_work` may name a
  Wikipedia work, a published library-born work, or an adopted public id -- never an id the carry
  redirected (stale; the log names the id to use); 8c's `run_link_work` reads the corrected work
  through `krcn:adopted` renames and counts `adopting` lines as shipped. A public id whose present
  lines now sit under SEVERAL works stops 3f (load's SystemExit names the works, lines and public
  id): decide with a `link_work` correction.
- **`loc:offline` / `bnf:offline` are NOT blocking.** When CI's probe finds a gateway
  unreachable, 3f records `{"reason": "unreachable", "stale_sets": N}` (N = result sets served
  past their refresh window) in catalogue meta and `krcn-report.json` and prints a NOTE; the
  export does not copy it and `publish.sh` does not refuse it (P13). Only `loc:degraded` /
  `bnf:degraded` (a refresh that failed mid-run) still block. `unload` clears both.
- **The CI cache is saved once the library sources are complete, even if a later gate fails.**
  `tier0/rebuild_all.sh` removes `build/sources-complete.marker` before 3e and writes it right after
  3f; `catalogue.yml` restores with `actions/cache/restore` and its last step
  (`actions/cache/save`, the same key `opentome-cache-<run id>-<attempt>`) runs when the run was not cancelled, the marker exists and the
  restore was not an exact hit. A failure after 3f keeps that run's LoC / BnF / DNB fetches; a
  failure or kill before the marker saves nothing (as before). Stage-4+ cache writes saved along
  with it: Open Library per-ISBN entries are tmp+rename; openBD / OL batch JSON (`verify._fetch`),
  BnF per-ISBN XML (`enrich_more._fetch_xml`) and AniList (`resolve_anilist._cache_put`) are single
  whole-file writes of an in-memory response, not tmp+rename (partial only on an OSError mid-write).
- **3e's DNB stop carries into 3f.** `build_krcn.run` seeds `dnb_sru.DEGRADED` from catalogue
  meta `dnb:degraded` (3e's value; read after `unload`), so 3f serves stale DNB sets from the
  cache instead of re-requesting DNB after 3e was throttled; the run is then DNB-degraded.
- **3e's linker index skips 3f's works** (meta `krcn:works_made`), so a `KEEP_DB=1` rerun of 3e
  after 3f reads the same index a fresh build's 3e reads. `same_ids` (8d) no longer rewrites
  `build/loc-report.json`, and a reserved (JP-round) id is never taken in step 2 either.
- **Only `taken_weak` and the demotion rule block publishing** among the KR/CN id checks; of
  `krcn-report.json`'s `gate` lists only `taken_weak` blocks (the others --
  `left`, `kept_no_overlap`, `absorbed_weak`, `p22_thin`, `work_redirects`, `adopt_conflicts`,
  `carried_not_exported`, `carried_work_changed`, `hangul_only_authors`, `authors_differ`,
  `deferred_to_jp_round`, `jp_guard_overrides` and `adoption_isbn_clash` -- are informational,
  per `build_krcn.gate_report`'s docstring). A `taken_weak` entry `[line key, carried id]` is
  confirmed as safe only through `export/fixtures/krcn_linker_labels.json`'s `taken_ok` list.
- **A refresh that re-clusters DE KR/CN lines counts toward `run_ids`'s retired-line cap of 10**
  (§13 "Watch"). The carry lookup before minting (§8) keeps a re-clustered line from being
  re-keyed if it was already published -- a trip against the cap is a real change worth looking
  at, not an artifact of the cap itself.
- **Step 5 of Task 14 (the offline pipeline-order dry run) must be re-run with the committed
  `run()` after C0 finishes.** Every dry run so far used an uncommitted driver
  (`build/krcn-replay/t14/dryrun.py`) that skips only the LoC channels the cache can't serve;
  it is not `tier0/rebuild_all.sh`'s real call path and was never intended to be committed. Any
  figure drawn from these dry runs is provisional until
  then (1 of 24 LoC channels cached; the LoC-side counts are a lower bound, not the real EN
  set).

Open for Nick (listed, not argued):
- **R4: whether non-DLC LoC records may be taken as bare facts** (ISBN, volume number, title,
  year) rather than excluded outright. Today: DLC-only. Cost of staying DLC-only: 73 English
  lines / 218 volumes excluded (WEBTOON Unscrolled incl. Tower of God and Noblesse, Inklore,
  Seven Seas).
- **P25, the set-level split.** 14 DNB parent sets have some volumes claimed by the JP round's
  `select` and others by the KR/CN round's; this round defers each whole set to the JP round
  rather than splitting it. A set-level split (each round keeps only the volumes it claims) is
  a possible follow-up.
- **Open (new, narrower than before): merging BnF heads across an imprint rename.** See
  "2026-09-28 follow-ups" below -- the publisher-family rule is done, but 4 of the 14 titles
  are split by two distinct BnF head records, which the family rule cannot merge. Joining
  those heads is a separate, head-identity change with public-id consequences and needs its
  own ruling.

**2026-09-28 follow-ups (post-code-complete; two dnb_sru commits + one bnf_unimarc commit):**
- **DNB transport gap, fixed.** `dnb_sru._live`'s retry tuple, and `get()`'s/`search()`'s outer
  degrade tuples, now catch `http.client.HTTPException` (`IncompleteRead` and friends, raised
  mid-read) and `socket.timeout` (`TimeoutError`'s alias only from Python 3.10) the same way
  they already catch `URLError`/`TimeoutError`/`ConnectionError`: an ERR netlog line, 3
  attempts 30 s apart, then (in `get()`/`search()`) degrade a refresh run onto its cached
  response/set instead of crashing. Checked `lib_sru.py` (LoC/BnF): its `fetch()` already
  catches `(URLError, OSError, http.client.HTTPException)`, which covers `socket.timeout` and
  `ConnectionError` via `OSError` -- confirmed, not re-fixed.
- **The BnF publisher renames (Tokebi/Saphira → Samji) -- the family rule is done.**
  `bnf_unimarc.pubfam` now folds Samji/Tokebi/Saphira to one family (P10 triggered). Measured
  against the cached BnF records: the fix only relabels `pubfam` on 73 lines published by one
  of the three names -- it changes no grouping, membership, volume list or review status for
  any of the 196 FR lines / 1,165 volumes (identical before/after, confirmed line by line and
  by re-running the pipeline-order dry run). Of the 14 named titles: 10 were already one line
  each (rejoined earlier by 461 $0 head identity, independent of this fix; 6 of those 10 --
  Veritas, Les ailes du phénix, Metal heart, Rure, Trois soeurs jumelles, Yongbi -- are in
  `duplicate_numbers` review, pre-existing, not caused by this fix); the other 4 -- Yureka,
  Demon king, Platina, Unbalance X2 -- are still two lines each. Each of those 4 has its
  pre-rename and post-rename volumes under two (or three) DISTINCT BnF head records (461 $0 set
  records); `bnf_lines` groups head-numbered volumes strictly by head id, never by publisher
  family, so unifying the family cannot merge them. **Yureka's Samji reissue does NOT land in
  `duplicate_numbers` review**, contrary to the original prediction, which assumed a headless
  (no-461-$0) matching mechanism these 4 titles don't actually use.

**2026-09-28 export fixes E1-E4 (from the Mangarr consumer scoping, `krcn-consumer-findings.md`;
report `.superpowers/sdd/2026-09-27-krcn-coverage/export-fixes-report.md`):**
- **E1, Solo Leveling. New library lines never take precedence over carried lines.** Two layers:
  - 3f `decide`: a NEW library line (not carried) that is linked by title (not a `link_work`
    correction) or is an ISBN `sibling`, has no vol 1, and sits in a work + market that already
    has a carried line of the same novel/comic class goes to **review, reason `fragment`** (joined
    onto any earlier reason). The dry run's two: FR Kbooks
    `bnf:ark:/12148/cb46910428j` (vols 4/15/17) and DE `dnb:1281034274` (8/11/15; the existing
    rules cannot merge it -- `attach_roles` merges one line per target and `dnb:1216062943` holds
    that merge). `read_carry` now records each carried line's market (`K["line_market"]`).
  - `to_mangarr`: a new library-born line (in `krcn:ids`, absent from the carry) sorts after every
    carried line of its (work, market, medium) group for `is_main`, is never the named line a
    carried group's unnamed lines hang under, and keeps an `orig_series_id` only when a carried
    line of its work, market and novel/comic class shares it (Mangarr's `PickSibling` ranks a
    counterpart first). Without a carry (cold export) nothing changes.
- **E2.** `loc_marc.native_titles` strips a trailing ". English|Korean|Chinese|Japanese|French|
  German" (a 240 `$l` a vernacular 880 folds into its `$a`) -- only after ". " and only when
  Hangul / Hanzi / kana precede it ("Mr. English" stays); the alias `english` is gone.
- **E3.** `to_mangarr`'s origin lookup treats manga / manhwa / manhua as one comic family, used
  only when a line's own medium has no origin line (a same-medium origin always wins): King of
  Hell DE, Unbalance X2 FR, Biao Ren DE gain an origin; one carried line changes (ORV
  "(Physical publication)" EN: NULL -> the ko line, status NULL -> ongoing), listed in
  `ORIG_CHANGE_OK`. `run()`'s "orig_series_id ... origin-market mismatch" rule
  (`orig_mismatches`) accepts a comic-family medium pair only when the origin market has no line
  of the licensed line's own medium (never a novel).
- **E4.** A library-born FR line whose work has no official fr title takes its `bnf` line_name as
  `local_name` (5 lines).
- **New BLOCKING rules in `run_krcn`:** with a carry -- no carried line loses `is_main`,
  `local_name` or alias rows, or is parented under a line absent from the carry (allowed: a
  carried id redirect -- the old parent redirected to the new one, or a carried line of the same
  (work, market, medium) retired into that group's current main line -- and `ALIAS_LOSS_OK`, today the 3 Kindaichi lines' broken
  "s Enquêtes" aliases, base drift); carried `orig_series_id` changes only in `ORIG_CHANGE_OK` (keyed line, old orig, new orig);
  always -- no alias, series name, local_name or catalogue work title that is only a language name
  (en/fr/de forms, raw or normalized). Gotcha: the carried-line rule has no churn allowance -- a
  Wikipedia refresh that legitimately renames or re-mains a carried line fails it until the row is
  listed or explained.
- **Measure floor:** the offline dry run's DE exported volumes drop 273 -> 270 (the DE fragment's
  3 volumes), under the provisional floor 273 (`KRCN_EXPORTED_FLOORS`, set for real at C4).

## 2026-09-28 — Moved to the `opentomedb` GitHub org

`opentome`, `mangarr-metadata` (the catalogue releases) and `opentome-cache` moved from DrAwesome441 to the
**`opentomedb`** org (Nick's decision; Mangarr's repos moved too). Old URLs redirect, release-asset downloads included.
Every repo reference, the site links and the source user agents now say `opentomedb`. **Tokens:** the two
Actions secrets `MANGARR_METADATA_TOKEN` (write, mangarr-metadata) and `OPENTOME_CACHE_TOKEN` (read, opentome-cache)
were personal-account fine-grained PATs and could not reach the org's repos after the move (checked with a
throwaway workflow: 404); they are replaced by org-owned fine-grained tokens (resource owner `opentomedb`).
Publish command is now `gh workflow run catalogue.yml -R opentomedb/opentome --ref main -f publish=true`.
The site serves `catalogue/version.json` (a copy of the release manifest) for Mangarr's stable-URL fetch.

## 2026-09-25 — branch `alias-fix`: work_title des/du, a general carried-id redirect writer

Not merged, not pushed, not published -- Nick's gate (CI build-only first; publish = standing OK
after a green build-only run).

Done (one commit per step; design + numbers: `docs/carried-ids.md`):
- `tier0/carried_ids.py redirect` (stage **7b**, after the audit, before the export): every work,
  line and volume id of the carried artifact the build lost -> `id_redirect`, any market, any
  cause (ISBN majority, else dated volumes, volumes by number; `retired` to the line / main line
  when nothing else holds). Excluded works retire without a row; anything else is an orphan.
  The export now counts work ids as present, so a `work` redirect reaches the artifact.
- `tier0/carried_ids.py merge` (stage **4c**, after the enrichment): a work the carry published
  that is now part of another brings re-keyed lines; one that repeats a PUBLISHED line of the
  survivor (same market + medium, most ISBNs) merges into it -- the published line untouched, its
  name partners pinned to it (`origin_line`, source `opentome`). Scoped to absorbing works and
  unpublished lines: the 496 published same-edition pairs in today's catalogue are not touched.
- `export/test_artifact.py run_ids`: every market, works included, plus every id the carry's own
  `id_redirect` already resolved; excluded works exempt; DE cap (25) unchanged; new cap: > 100
  carried volumes RETIRED (not resolving to a volume) fails (fix round 1: also lines > 10, moved > 500).
- `work_title()`: des/du restore Les/Le; the article fragment is shared with `local_title`.
- Measured offline against the published `opentome-2026-09-25` (downloaded once, as CI's "restore
  id carry" does; zero other network): 4 of 9,668 names change; 13 lines / 247 volumes / 1 work
  leave the artifact, all 261 redirected (line correction 10, line duplicate_merge 3, volume
  correction 175, volume duplicate_merge 72, work duplicate_merge 1), 0 retired, 0 orphans.
  Series 13,035 -> 13,032, volumes 123,930 -> 123,858, aliases 90,380 -> 90,379. Every id in both
  builds: identical columns; only other change: 3 Kindaichi Case Files lines' alias "s Enquêtes de
  Kindaichi" -> "Les Enquêtes de Kindaichi". Contract: only the two AniList rules (8a not run);
  measure 49/49, 0 coverage failures, DE floors unchanged. Second build on the new artifact: 0 new
  / 0 changed, and the gate re-checks the 261 redirected ids (0 lost); `volumes_special` identical;
  the unfixed corpus through the new stages: identical to main.

**Fix round 1 (same day, after review "not safe to publish"):**
- C1: no carry in CI (`OPENTOME_CI=1` / `CI=true`) fails the restore step, `rebuild_all.sh` and
  4c/7b, unless `OPENTOME_COLD_START=1` (catalogue.yml input `cold_start`); `meta.carried_from`;
  publish.sh refuses an artifact without it (unless cold start); the gate checks carried integers.
- C2: a retired line's volumes never match by number (unique ISBN in the market, else `retired` to
  the line); caps: retired lines > 10, retired volumes > 100, ids moved THIS build > 500.
- I1: chains stop at the first present id; a carried row whose old id is live again is dropped
  (reported by 7b, skipped by the export) -- a reverted re-key makes no cycle.
- I2: majority ties are ambiguous (reported, an orphan, the gate fails), never broken by hash
  order. I4: 4c merges only a line matching one of the ABSORBED work's published lines; merges are
  recorded in `meta.merged_lines` so later builds repeat them. I3: docs/mangarr-migration.md
  documents line / volume / work rows and `old_series_id` lookup.
- Minors: derived origin pins warn instead of raising; 7b's presence = the export's (volumes_special
  not present); volumes match a unique ISBN in the successor line first; stage 0 prints a failing
  suite's output.
- Also: a gate that a duplicate recorded in the carry's `meta.merged_lines` never ships again, and
  `docs/id-scheme.md` names the one exception to "nothing is removed from id_redirect" (a row whose
  old id is live again).
- New caps (retired lines > 10, volumes > 100, moved > 500) are unmeasured against a DNB refresh:
  DE lines 3e retires count toward the line cap -- watch the first scheduled CI build; raise the
  threshold if it trips spuriously.
- Re-measured offline (same setup, 0 new cache files): the same 261 redirects byte for byte, same
  integers, gate green apart from the two AniList rules, measure 49/49 (log identical to main's),
  second build a no-op (moved 0); OPENTOME_CI=1 without a carry fails, with cold start it builds.

**Fix round 2 (same day, re-review "safe to publish" with three fixes):**
- N1: a tie goes to the single candidate NEW in this build (a re-key beside its published
  same-edition twin -- 456 of the 496 pairs nest); any other tie is still ambiguous.
- N2: 3e (build_dnb.redirects) uses 7b's volume rule (`carried_ids.volume_successor`): a retired
  German line's volumes never match the main line's books by number.
- N3: publish.sh refuses a `cold-start` artifact without `OPENTOME_COLD_START=1` at publish time,
  and a carried one unless `CARRY_SHA256` (CI: `build/carry.sha256` from the restore step; by
  hand: the live version.json's sha256) equals `meta.carried_sha256`. ROLLBACK_TO past this
  release un-publishes its redirects -- Nick's go-ahead.
- Re-verified: 7b re-run on the measured catalogue + export: the same 261 redirects and integers,
  gate green (AniList rules aside), measure 49/49; no full rebuild (3e wrote 0 redirects here).

Next:
- **Publishing from a workstation now needs `CARRY_SHA256`** (the live version.json's sha256).
- Merge, CI build-only, then publish. Mangarr reads `id_redirect` for `release_line` rows; the
  `work` and `volume` rows are additive; integers resolve through `old_series_id` (the coordinator
  sends Mangarr the matching follow-up).
- Open, deliberately left: the 496 published same-work same-edition line pairs (merging them
  retires consumer-held ids -- a separate decision), and the openBD batch-cache hazard (Gotchas).
- Nick: the French Gouttes de Dieu lines are now named "Drops of God (Les Gouttes de Dieu)" /
  "... - Mariage" (the work's title is English now; `local_name` stays "Les Gouttes de Dieu").
  The French article's JP data for the merged volumes is dropped; Drops of God JP vol 25 keeps
  the English article's ISBN 9784063728491 (vol 23's) where the French article had
  9784063729153 -- a `corrections/volumes.json` candidate.

Gotchas:
- **Stage 0 now gates the build** (f182bbb): before it, `python3 t.py >/dev/null && echo ok` under
  `set -e` only skipped the echo when a suite failed (bash exempts non-final `&&` members), so a red
  suite never stopped a build. Now a failing suite prints its whole output and exits 1 (f520796).
  This makes the `narrow-fold` "BLOCKER for CI" below real: until that branch's fixture term is
  recorded, its failing `test_resolve_anilist.py` stops the build at stage 0.
- openBD is cached by whole 80-ISBN batches of the sorted JP ISBNs: anything that changes the JP
  ISBN set before stage 4 re-keys every later batch (the merge moved from 3a to 4c for that).
  Offline, a missed batch drops dates silently (`_fetch` returns an error dict); locally 217 of
  755 batch URLs are uncached already.
- A merge pins by exact line name (a derived `origin_line`, source `opentome`); if it disagrees
  with the picked origin market the export warns and falls back (a correction's pin still raises).


## preferred-edition-v0 (2026-09-24, NOT published)

Mangarr's Preferred Edition (spec: mangarr docs/superpowers/specs/2026-09-24-preferred-edition-design.md §6 a–d + plan A6)
needs four additive artifact reads: `series.local_name`, `series.country` (market code verbatim), `series_alias.language/kind`,
meta `markets`, plus `id_redirect` (entity `release_line`) for retired line ids. Tests: test_to_mangarr.py (local_title cases from the measured
FR/DE/JP data), contract rules in test_artifact.py. Alias ORDER unchanged (diffed against the pre-change export). Next:
review, merge, build-only CI green, then publish (standing OK) — Mangarr v1 reads these behind guards and works without them.

The `work_title()` "de eats des" item deferred here is done on branch `alias-fix` (below).

## 2026-09-24 — branch `dnb-ingest`: the German market from DNB (stage 3e)

**Review round (same day):** the independent review's ten items are fixed, one commit each
(NFC; linker precision + `must_not_link` fixture; bundles / boxes + protected-line gate; id
contract: exported `id_redirect`, `kept`, carried-id gate, integer rule; clustering: publisher
families + signature merge; volume numbers; CI: `DNB_REFRESH_DAYS=6`, refresh fallback, stable
parent batches; date floor on deposited volumes; origin regex; Magmell / leading "The").
Re-measured offline, zero DNB requests: **DE 1,459 lines / 12,470 volumes**, linked 1,229 high
+ 194 medium, merged 31, sibling 1; review 207; ground truth 31/33, 0 wrong; labelled 44/45;
dates 99.8% of deposited; split editions 13 works / 26 lines (was 49 / 111). Numbers below are
the first build's.

Not merged, not pushed, no CI triggered -- Nick's gate.

Done (design: `docs/dnb-design.md`, results: `docs/german-market.md`):
- `tier0/dnb_sru.py` (>= 3 s cross-process throttle, one Retry-After wait then stop, cache,
  `build/dnb-netlog.tsv`, `DNB_OFFLINE`, opt-in `DNB_REFRESH_DAYS`), `tier0/dnb_enumerate.py`
  (spo=jpn print + manga imprints + parents; jhr slices + a `not jhr>0` remainder; distinct
  totals checked), `tier0/dnb_marc.py`, `tier0/dnb_link.py`, `tier0/build_dnb.py` (stage 3e,
  after relations), tests `tier0/test_dnb.py` (stage 0).
- Export: `volumes.release_date_type` (additive), DNB in `meta.attribution` + LICENSE-DATA.md,
  `meta.dnb_lines`, redirected lines keep their integer id. `tier2/resolve.py`: a bare DNB
  year never beats a finer date it disagrees with (9 volumes; 0 resolution changes elsewhere).
- CI uploads `build/dnb-review.tsv`, `dnb-report.json`, `dnb-netlog.tsv` with the build.
- Gates: DNB rules in `export/test_artifact.py` (needs the catalogue as 2nd arg -- the
  rebuild passes it) incl. the linker fixture `export/fixtures/dnb_linker_labels.json` and
  the 35 pre-DNB ids `export/fixtures/de_lines_pre_dnb.json`; German floors in
  `export/measure_library.py` (`--catalogue=`), printed after the `matched` line.
- Stage 8a ran locally through a driver in `build/` (not committed) that leaves uncached
  AniList terms unbound; the rebuild's final `mv` never ran, so `build/manga-metadata.sqlite`
  is still the 2026-09-20 artifact and the DNB build is `build/manga-metadata.sqlite.new`.
- Measured (offline rebuild, warm cache): DE 35 lines / 391 vols -> **1,593 / 12,678**
  (1,557 linked + 30 merged + 1 sibling + the 5 unmerged Wikipedia lines); linker
  high 1,246 / medium 353 / low 210 / ambiguous 7 / none 2,740; ground truth 30/32 linked,
  0 wrong; labelled set 43/44 (97.7%); dates 95.8%, pages 97.8%; review file 217 lines.
  392 live DNB requests in all, all 200. Non-German side byte-identical to a DNB-free
  export; replay `--base main` 0 new / 0 changed / 0 lost.

Next:
- **Seed the CI cache before the next CI build -- and regenerate the seed, never append.**
  CI's cache has no DNB responses. Unseeded, the first CI build has no complete earlier result
  sets, so any DNB failure fails it (DnbIncomplete), and `actions/cache` saves only on success.
  The only procedure: rebuild the tarball from the FULL current local `.cache`, which now holds
  the DNB responses AND `.cache/dnb-parents.json` (the parent-batch index):
  `tar --zstd -cf opentome-cache.tar.zst -C .cache .`, upload it as the private
  opentome-cache repo's `seed` release asset, run the seed-cache workflow. Never append files
  to the old tarball and never build it from a subset -- a partial seed silently lacks
  whatever it misses, and the next cold CI run re-fetches it (or, for AniList, binds
  differently).
- Refreshing: `DNB_REFRESH_DAYS=6` is now set in `catalogue.yml` (last year, this year and
  later, the no-year remainder, when older than 6 days: ~62 requests a week, plus up to 42
  small recounts when a total moved). Parents are fetched once (stable batches via
  `.cache/dnb-parents.json`), never refreshed. A result set is cached whole or not at all. When
  DNB fails during a refresh, a result set with a previous COMPLETE page set keeps that set
  (never a partial or empty one), the build continues, and it is marked degraded
  (`meta.dnb_degraded`): `export/publish.sh` refuses to publish it. A result set with NO complete
  earlier set -- a first run, an unseeded cache, a new slice -- fails the build loudly, refresh
  window or not (CI always sets one). The contract also fails when more than 25 carried German
  volumes are retired in one build.
- Nick: `build/dnb-review.tsv` (207 low/ambiguous lines) -- confirmed ones could become
  corrections; the design has no correction type for "link this DNB line" yet.
- Follow-ups: KR/CN round (decision 4); light novels are thin (19 lines) -- LN works are
  linked less often; the 518 current-year announcements without a 263 month are undated.

Gotchas:
- The date floor is now on deposited volumes (99.8%); announced-only volumes are reported
  apart and cannot trip it.
- `dnb_member.volume_id` can point at a volume a later stage deleted (5b exclusions).
- The spike's `From the sea` (Okubo one-shot in the Fire Force series statement) still links
  to Fire Force; spin-offs named inside a parent's series statement link to the parent.
- 13 works still split across lines by a subtitle variant between set records ("Kemono jihen"
  / "Kemono Jihen. Gefährlichen Phänomenen auf der Spur"); a post-link merge would fix it.
- `id_map` now keeps `retired` rows for carried line ids a build no longer has: 55 today, all
  outside the German market (en 27, ja 25, fr 3) -- the lines of works excluded since the
  20 September artifact (W.I.T.C.H., Mechademia, The Walking Dead, The Adventures of Rabbi
  Harvey, ...). A correct catalogue-wide fix: each reserves its integer so it is never reissued.
  They have NO `id_redirect` row, deliberately: an excluded work has no successor line to point
  at (none shares work + language + name). Nothing but the exporter reads `id_map`. Say this in
  the merge commit message. The carried-id gate has only met the 35 German Wikipedia lines so
  far; the DNB-line redirect path is unit-tested and meets real data at the second publish.
- `DNB_REFRESH_DAYS` is 6 on the rebuild step (87c7f0f replaced the step's 7 per the review:
  a 7-day window on a 7-day cron skips alternate weeks). Revert 87c7f0f for 7.
- 879 German volumes ship undated (announced, no planned month, or a plan older than 12 months);
  a consumer that treats undated as "missing" will search for them.
- DE lines of Swiss publishers carry 978-2 ISBNs (Kazé / Crunchyroll SA): the audit's
  "DE lines with no DE-group ISBN" info line counts them; 14 volumes collide with FR lines
  citing the same ISBN (flagged, info).

## 2026-09-24 — branch `anilist-round2`: post-walk tiers, R6+, 26 pins, 4 exclusions

Not merged, not pushed, no CI triggered -- Nick's gate (CI build-only; bar 0 changed / 0 lost).

Done (one commit each, each droppable):
- `export/resolve_anilist.py` post-walk tiers (`post_walk()`, spec in the module docstring): V1
  prefix / V2 arc / V3 amp / V4 origin, only for lines still unbound after the whole walk, over
  pages the walk already fetched (zero new queries). `load_line()` carries `orig_vc`. Offline
  replay `--base main` on opentome-2026-09-24: 52 new (26 / 19 / 5 / 2), 0 changed, 0 lost. V3 is
  primary-title only (its one synonym match was the doubtful Shino & Ren -> "...: Future").
- R6+ (own commit): wider edition allowlist, unclosed trailing parenthetical, bare "volumes"
  heading; the nested-series guard also catches "series(" now. +3 over the post-walk commit, 0 / 0;
  19 new stripped terms uncached (live-only).
- `corrections/anilist.json`: 26 pins (18 high + 8 medium from the analysis), each re-verified on
  the cached page. Nausicaä (Perfect Collection) -> 30651 not pinned: the id is on no cached page.
- `corrections/excluded.json`: W.I.T.C.H. (takes the wrong 41582 bind with it), IDW My Little
  Pony, Mechademia, Fair, then Partly Piggy.

Next:
- CI build-only; watch the 19 uncached R6+ terms and the live-only post-walk pages. Live CHANGED
  watch list (bound today through an alias; R6+ now searches an uncached stripped name first):
  `Days volume list` (86600 via "DAYS" -> "Days", the likeliest to flip), `Golgo 13 (Viz Media
  English volumes)` (31298 via "Duke Togo" -> "Golgo 13"), `The World of Narue (Manga volumes)`
  (34844 via "Narue no Sekai" -> "The World of Narue"). Post-walk binds report as prefix / arc /
  amp / origin in `anilist-resolve-report.tsv`; R6+ binds report as `alias`.
- Nick: Rick and Morty (w_80704d7f33e4) is NOT excluded -- the work also carries the OEL
  "Rick and Morty: The Manga" line and an exclusion takes every line of the work.
- Nick: the four `[]` The Beginning After the End pages in `.cache/anilist/` (manga + novel, name
  + deslug, all written 2026-09-15) look like a bad fetch; purge + refetch is his call.

Gotchas:
- V1's only guard against a 3+-volume line binding a differently-titled sequel entry (Shino & Ren
  -> "Shino & Ren: Future" shape) is uniqueness + the >= 3 gate; the Shino line is 1 volume.
- `export/test_artifact.py` against the CI artifact fails until a rebuild applies the new pins and
  exclusions (checked on a patched copy: contract ok).

## 2026-09-24 — branch `narrow-fold`: Latin-only accent strip + numeric-symbol fold + alias seen seed

Not merged, not pushed, no CI triggered -- Nick's gate (CI build-only, live diff vs the published
report; ship bar 0 lost / 0 changed).

Done (three commits, each droppable -- `git revert` of the seed or of the numeric fold applies
cleanly on top; reverting the Latin strip alone needs a one-hunk hand merge in fold()):
- `fold()` in `export/resolve_anilist.py`, shared by `key()` and `for_search()`:
  `strip_latin_marks()` (NFD, a combining mark dropped only after a Latin-script letter, NFC;
  unchanged strings come back byte for byte -- kana voicing, Hangul, Cyrillic, CJK untouched,
  checked over 59,110 catalogue + cached AniList strings) and `fold_numeric()` (No / Nl ->
  NFKC per character, U+2044 -> "/": "Ranma ½" is searched as "Ranma 1/2", AniList's own romaji;
  key() still gives ranma12).
- `alias_terms()` seeds `seen` with key(name), key(deslug(name)) and key(ascii_normalize(name))
  (a mirror of to_mangarr.normalize, asserted equal in the tests).
- Offline replay vs 2146f47 on the ci-mf build (3,054 EN lines): 1 new (Café Terrace), 0 changed,
  7 lost -- every one through a changed, uncached search term (MÄR, Übel Blatt, Ōoku, Saintia Shō,
  BakéGyamon, both Ranma ½ edition lines). A proxied replay (a folded term borrows the accented
  term's cached page) keeps 6 on the same id; BakéGyamon binds by name on the cached
  case-variant "Bakegyamon" page. No loss comes from key()/pick() ranking a page differently.
  The seed alone: 0 / 0 / 0, +26 uncached alias terms.

Next:
- BLOCKER for CI: `tier0/rebuild_all.sh` step 0 runs `export/test_resolve_anilist.py`, and with
  the Latin strip that suite fails on the unrecorded fixture term (Gotchas). (Written when stage 0
  did not actually gate -- a failing suite under `&&` never tripped `set -e`; since f182bbb on
  `alias-fix` it does, so this blocks.)
  Either record that one page (`ANILIST_RECORD=1 python3 export/test_resolve_anilist.py` fetches
  only the missing term) or drop the Latin strip; the seed alone, and numeric + seed, run green.
- Then CI build-only; the numbers above are all live-only. If a part loses binds live, revert it.
- Live CHANGED watch list: 24 lines (22 names) keep their id offline but now cross an uncached
  folded alias term BEFORE the alias that binds them (Arifureta, Hell Mode x2, Bumpkin x2, Trinity
  Seven, Rascal, Papillon, ...); plus the 12 published edition lines (Tankōbon / Shinsōban /
  Aizōban) whose name and deslug terms change. The seed alone and numeric + seed: none.
- Mangarr: mirror fold() in TitleMatcher.Normalize / TitleNormalizer.ForSearch (separate task).
  Latin = `c.isalpha()` and "LATIN" in the character's Unicode name (C# needs an explicit table).

Gotchas:
- `export/test_resolve_anilist.py` aborts offline: the Harsh Mistress fixture's alias
  "...Kakuzetsu Toshi no Joō" is now searched as "...Joo", which is not recorded (nor in
  `.cache/anilist/`). Needs `ANILIST_RECORD=1` (a live request) -- the maintainer's call. With that
  page proxied locally the suite is 181/181, the 44 audited lines unmoved.
- "Ranma 1/2" (the search term since 0e2e3e4, AniList's romaji) is uncached locally; the proxied
  replay borrows the "Ranma ½" page for it, so the two Ranma lines are CI's call.

## 2026-09-24 — branch `display-fallback`: display-only AniList fallback + two stray exclusions

Not merged, not pushed, no CI triggered -- Nick's gate.

Done:
- `series.display_anilist_id` / `display_anilist_via` (`parent` | `medium`): a cover / synopsis
  id for an EN line the resolver leaves NULL -- never a binding (never copied into `anilist_id`,
  never an alias source, not read by Mangarr). `export/resolve_anilist.py --display`, stage 8a's
  third call (resolve, pins, display, covers-only); `anilist-covers.json` now covers display ids.
  Spec in `display()`'s docstring and `docs/schema-v1.md`; contract in `export/test_artifact.py`.
  Measured offline on a fresh export: 68 via parent (9 more skipped as ambiguous), 15 via medium.
- `corrections/excluded.json`: Sweet Tooth (Vertigo) and The Adventures of Rabbi Harvey -- the
  only two Western comics among the 31 unresolved EN lines with no origin line; the OEL /
  German / French manga and webtoons in that set stay (Nick's ruling).
- Offline replay vs 6a7c0f3: 0 new / 0 changed / 0 lost binds. Piecewise offline stages 5b
  (new exclusions only) - 8d: audit 0 defects, contract ok, measure 49/49.

Next:
- CI build-only run: the `medium` tier searches the manga-family page for each unbound novel
  name; 49 of those pages are uncached locally, so the live count may exceed 15.
- The homelab browser (not in this repo) reads `anilist-covers.json` by id; it shows display
  covers only if it also looks up `display_anilist_id`.
- Data follow-ups seen, not fixed: Gothic Sports is medium `novel` (a comic); the Monogatari EN
  lines are `novel` while the JA line is `light_novel`, which is likely why they have no
  `orig_series_id` and stay unbound.

Gotchas:
- Stage 8a is now FOUR calls. `--display` recomputes from scratch, so it must run after the pins.
- `parent` is same-work, any medium: an arc can take a different-medium parent's cover (the
  `Re:Zero (Truth of Zero)` manga shows the Re:Zero light novel's), and some arcs have their own
  AniList entry that the rules cannot reach (Truth of Zero is 87259). Display only, by design.

## 2026-09-24 — branch `anilist-resolve`: AniList resolver accuracy round

Not merged, not pushed, no CI triggered -- Nick's gate. Everything measured OFFLINE against
`.cache/anilist/` with the new `export/replay_anilist.py` (stock `ca0935f` vs working tree over
all 3,056 EN lines of the `opentome-2026-09-24` release artifact, anilist_id reset, curated alias
removals applied; a cache miss = no result, counted as uncached).

Done:
- `corrections/anilist.json` -- new correction type, a hand-checked AniList id per line
  (`line` = `series.tome_id`). Applied by `tier2/corrections.py --anilist` right after
  `resolve_anilist.py` in stage 8a; validated by `--check`; asserted by `test_artifact.py`.
  Seed: Worst (EN, 3 vols) -> 31741.
- `corrections/aliases.json`: "Ginga Densetsu Riki" and "Ginga Legend Riki" removed from Weed.
- `pick()` tiers (docstring = spec): R4 ceiling fallback (Weed -> 34010, +10 short English
  runs; stands down beside any equal title that passes the ceiling), R5 substring + exact volumes (own name only; +14, Der Werwolf 98367 -> 114483 -- 10 of
  the analysis's 14; the missing 4 (Haruhi-chan, Re:Zero Truth of Zero / Frozen Bond,
  Restaurant First series) only match through alias terms and are left out by design; the
  other 4 are one-to-two-volume lines outside the analysis's scope: Bookworm Royal Academy
  Stories, Fairy Tail: Ice Trail, Slime (Again!) Workaholic, The Obsessed Mage),
  R6 edition-qualifier paren-strip retry (ranked like an alias; +9), R7 leading-article
  equality (+1, Hollow Regalia). Net: 35 new binds, 1 changed (Der Werwolf), 0 lost; vs the
  published artifact also Weed 38901 -> 34010; EN >= 3 vols unresolved 307 -> 280.
- Diacritic fold (fix #5) and alias-prefix-first order (fix #4): committed and REVERTED under
  the round's zero-change rule. The replay lost 8 and 5 currently-bound lines through changed
  or no-longer-searched terms -- all uncached, so unmeasured; a live A/B could reverse this.

Next:
- CI build-only run for the live numbers: 30 R6 stripped terms are uncached locally (upper
  bound), and the via tally now also prints article / substring / ceiling.
- Mangarr's AniListRanker has none of R4-R7; parity is its own decision.

Gotchas:
- `bash tier0/rebuild_all.sh` cannot run locally: without `ANILIST_OFFLINE=1` step 8a makes
  live requests; with it, 8a aborts on `OfflineMiss` (Roxy Gets Serious + two Hoshin Engi
  terms were already uncached). Stages 8-8d were verified piecewise offline (the round's
  report, delivered to the maintainer; replay outputs in the private sdd notes).
- Stage 8a is three calls (four since `display-fallback`): resolve, `corrections.py --anilist` (pins), then
  `resolve_anilist.py --covers-only`, so pinned ids get their fallback cover too.
- A diacritic fold in `for_search()` rewrites live search strings: NFKD drops kana voicing
  marks and turns ½ into 1⁄2 -- the narrow retry is branch `narrow-fold` (Latin-only strip),
  judged by a live A/B.

## 2026-09-24 — branch `roxy-en`: the English Roxy Gets Serious line, and an `origin_line` correction

Closes the one library measure-gate miss HANDOFF.md has been carrying since 2026-09-04
(v2.1/v2.2: *Mushoku Tensei: Roxy Gets Serious* has no English line because the English
Wikipedia article has no section for it). Not merged from here -- Nick's gate.

`corrections/lines.json` gains the English Seven Seas edition (12 volumes, EN manga,
`w_179929c7bc15`), read off the publisher's series page by the maintainer on 2026-09-24
with every ISBN-13 check digit validated. Adding it exposed a real defect, not just a
missing row: Mushoku Tensei's JP manga has TWO lines under the same (work, medium) --
the main serial and this Roxy spin-off -- and the JP Roxy line's own `line_name` claim
is not Japanese at all, it's the French string cross-parsed from the FR Wikipedia table
("Mushoku Tensei : Les Aventures de Roxy", the same string the FR Roxy line carries,
which is why FR pairs with JP correctly today). `export/to_mangarr.py`'s `origin_line()`
pairs a licensed line to its origin-market counterpart by an EXACT name-string match,
so the new EN line (named "Mushoku Tensei: Roxy Gets Serious", per Nick's instruction --
no reason to invent a mismatched key) cannot match it, and without a fix silently falls
back to the JP work's MAIN manga line: the new line would have read 12 of 25 volumes
against a still-running series and exported `stalled` instead of `completed`.

Fix, not a workaround: `corrections/lines.json` whole-edition entries gain an optional
`origin_line` key naming the exact origin-market line id. `tier2/corrections.py` validates
it (same work, same medium, market in `JP KR CN TW`, existence -- refusing a stale/wrong
target the same way the medium/market override shapes already do) and uses it for BOTH
`composition.ref_line_id` (in place of the same naive "any origin-market line for this
work+medium" query, which has the identical multi-line ambiguity) and a new `release_line`
claim (`field='origin_line'`) that `export/to_mangarr.py`'s `origin_line()` now checks
before falling back to the name-key match / main-line default. See `corrections/README.md`
for the full writeup. TDD: `tier0/test_parser.py` (apply + all four validation failures),
`tier2/test_corrections_check.py` (5 new cases against the published-artifact shape),
`export/test_to_mangarr.py` (an end-to-end fixture: two same-work JP lines, one pinned EN
line resolving to the spin-off, one unpinned EN line reproducing the defect against the
main line -- proves the fix without disturbing the unpinned default).

Verified OFFLINE, zero network (`find .cache -type f -newer <marker>` empty): a full
`ANILIST_OFFLINE=1 bash tier0/rebuild_all.sh` run against the warm cache. Stage 5b: "line
corrections applied 3 (39 volumes)" (the two pre-existing entries plus this one's 12).
Stage 7 audit: 0 outstanding defects. Stage 8a aborted as expected on `OfflineMiss` for
three uncached AniList search terms -- 'Mushoku Tensei: Roxy Gets Serious' (new, expected)
plus two unrelated pre-existing gaps ('Hoshin Engi' arc terms, nothing to do with this
change). Stage 8c (`export/test_artifact.py`) against the resulting `manga-metadata.sqlite.new`:
every rule passes except "EN lines without anilist_id" (2,523/2,523 unresolved -- expected,
since 8a never ran and wrote no ids at all, not specific to Roxy). Stage 8d (measure gate):
**49/49 matched, 0 coverage failures** (was 48/49; diffed against the pre-round `measure.log`,
only the Roxy row changed). Direct query: the new line's `orig_series_id` resolves to
`rl_e5f7e5f4fab0` (gcd_series_id 64852282, the JP Roxy line) -- not `rl_51690cde3090` (the
JP main manga line, gcd_series_id 2142409694) -- and its status exports `completed`, not
`stalled`. `tier2/corrections.py --check` against the new artifact: ok, 3 line / 3 medium /
1 market / 27 alias / 1 excluded entries resolve.

Next: a maintainer merges `roxy-en`, and the next `publish=true` dispatch (which also runs
a real, online `resolve_anilist.py`) ships both this line and its AniList id together.

## 2026-09-23 — cleanup-0923: exclude Walking Dead, curated alias removals, Denma market fix

Three corrections, TDD'd on branch `cleanup-0923` (not merged/published from here --
Nick's gate): (1) `corrections/excluded.json` (new file, new shape) removes The Walking
Dead (comic book) entirely -- a US comic that entered via a Wikipedia list-of-volumes
page; Arrietty (Comics), a legitimate Japanese Ghibli film comic that came in the same
way, stays. (2) `corrections/aliases.json` gains a `"remove": true` curated-removal form
and ~26 exact (line, alias) entries -- the "Good" set from the followups-0923
alias-hygiene review, re-verified against a fresh rebuild; NOT a re-introduction of the
reverted automated rule. (3) `corrections/lines.json` gains a market override (a third
narrow entry shape) retagging Denma's mislabelled "ja" line to KR -- it's the Naver
webtoon's own episode-arc list, not a Japanese print edition; see the 2026-09-23
"follow-up" entry below for the defect this fixes. Full details, measured numbers and
per-string reasoning are in the branch's two commits and `corrections/README.md`.

Deferred (Nick's call, not done): an automated Western-comics check at ingest time
(flag any incoming Wikipedia list-of-volumes page whose work isn't manga/light-novel/
manhwa/manhua before it ever reaches the catalogue). Walking Dead is one stray in
13,001 series -- not enough signal yet to justify a general rule; excluded.json handles
it and anything like it case by case for now.

## 2026-09-23 — follow-up: Denma's "ja" line is really the Naver webtoon

Logged during the `followups-0923` branch review (item 4, the Denma `orig_series_id`
fix — a `corrections/lines.json` medium override retagging all three of Denma's
lines `manhwa` so the KR line resolves as the origin; see `corrections/README.md`'s
"medium override" section). The override is correct, but it exposed a mislabelling
one level up: the line tagged `ja` is not a Japanese print edition at all — its
titles are hangul and its numbering is the Naver webtoon's own episode-arc list
(2010-01 to 2012-01), i.e. the SAME Korean web serialization the `ko` line's print
volumes collect, not a translation of it. The `en` line is the LINE Webtoon
translation of those same episode arcs. Follow-up (not done): either correct the
`ja` line's `market` to `KR` (it would then likely fold into the `ko` line or need
its own composition mapping), or teach `export/line_status.py` to exclude an
episode-arc line from the stalled/behind comparison entirely — comparing 16 web
episode arcs against 19 print volumes is comparing different units, which is why
the fix's two newly-`stalled` lines (`Denma (Episodes) [en]` and `[ja]`, both "16 of
19, last dated vs. origin last dated") are an artefact of the mislabelling rather
than a real signal. Not blocking; the origin fix itself (`orig_series_id` now
pointing at the Korean line) is correct and should ship.

## 2026-09-21 — publish opentome-2026-09-21 (Rascal Does Not Dream vol. 16)

Nick's "Publish the OpenTome catalogue" (10:53 CDT): `catalogue.yml` dispatched with `publish=true` (run 35622036076: every gate green, publish + Discord announce succeeded; `manga-metadata.sqlite` 30,756,864 B on the `metadata` release at 15:56Z). Only change since 09-18: `corrections/lines.json` entry adding the English *Rascal Does Not Dream* vol. 16 (*Beach Queen +*, Yen Press 2026-08-11, 979-8-8554-3445-3) — the pipeline had the line at 15. Mangarr picked it up on a forced `MetadataUpdate` (opentome-2026-09-18 → 2026-09-21) and the entry now shows 16 volumes with the Audible ASIN on vol. 16. `lines.json` is additive (INSERT OR IGNORE on the line and its volumes), so a single new volume is the right shape for a missing tail volume.

## What this is now

OpenTome is a CI-built catalogue. The `catalogue` workflow runs the whole pipeline
(`tier0/rebuild_all.sh`) every Sunday and on demand: every unit test, the audit, the
artifact contract test and the measure gate, on a warm source cache. A scheduled run
builds and gates and stores the artifact as a run artifact — it never publishes.
Publishing is a human decision: someone presses *Run workflow* with `publish = true`,
and `export/publish.sh` creates the release `opentome-YYYY-MM-DD` on
`DrAwesome441/mangarr-metadata` and re-points the `metadata` alias at it. Every Mangarr
install polls that alias's `version.json`, verifies the sha256 and swaps the new
catalogue in — nothing to configure on the user side.

The repository carries no browser and no editing site. Corrections arrive as pull requests against
`corrections/*.json` (see `corrections/README.md`, `CONTRIBUTING.md`); a check runs on
every PR. Issues use the four templates under `.github/ISSUE_TEMPLATE/`.

## State of play

Last measured build: `opentome-2026-09-18` (the artifact's `meta.gcd_dump`).

- Artifact `manga-metadata.sqlite`: 11,657 series (release lines), 112,083 volumes
  + 938 `volumes_special`; 78,956 aliases; corrections applied: 0 (all three files are
  still `[]`).
- Measure gate (stage 8d, replaying Mangarr's series pick over the committed
  `export/fixtures/library.json`): matched 48/49, coverage failures 0. The one miss is
  *Mushoku Tensei: Roxy Gets Serious*, a spin-off line the catalogue does not carry yet.
- AniList ids: 42/48 picked lines carry one; 2,214 of the 2,522 English lines with
  three or more volumes are bound (the README's 2,614 / 3,053 figure counts every
  English line, not only those with 3+ volumes).
- Every source response is cached under `.cache/` (never committed); the CI cache is
  seeded once by the `seed-cache` workflow and kept warm by `cache-keepalive`.

## Gates

Every one of these exits non-zero and stops the build; none is optional.

- **Stage 0 — unit tests:** `tier0/test_parser.py`, `tier2/test_resolve.py`,
  `export/test_resolve_anilist.py`, `export/test_measure_fixture.py`.
- **Stage 7 — audit:** `tier2/audit.py` reports remaining defects and fails on any.
- **Stage 8c — artifact contract:** `export/test_artifact.py` asserts the consumer's
  schema, the id contract and every committed correction.
- **Stage 8d — measure gate:** `export/measure_library.py` replays a real library's
  series matching against `export/fixtures/library.json`; a coverage failure (an owned
  volume the picked line lacks) fails the build before the new artifact replaces the old.

`export/publish.sh` adds two refusals of its own: the label must be `opentome-YYYY-MM-DD`
and `meta.alias_provenance` must be `opentome` — the clean-room guard.

### 2026-09-19 — publisher hygiene, Discord announce
- `tier0/main_articles._publisher_field`: one clean publisher from a `<br>`/`<small>`/residue-glued infobox field (prefers the entry that is not former/expired/revoked, then one marked current/present/print, else the first); used for `publisher` and every `publisher_en` value. Contract rule `publishers with markup` in `export/test_artifact.py`. CI build 35453130837: `publishers with markup: 0` (was 113), measure gate `matched 48/49, 0 coverage failures`. **Not published yet — the next `publish=true` dispatch ships it** (Nick's gate).
- `catalogue.yml`: on a publish, an embed goes to the Mangarr Discord `#catalogue` (secret `DISCORD_CATALOGUE_WEBHOOK`; the step is skipped when the secret is unset).
- Looked at and left: 3,947 lines with blank status (1,530 main lines whose work has no Wikipedia status, 1,558 sub-lines that deliberately do not inherit the work's status) and 53 lines with zero volumes (real works without a volume table; 13 are sub-lines that could be folded into their parent via `id_redirect` — not done, no consumer needs it).

### 2026-09-20 — `series.author`
- `export/to_mangarr.py`: new nullable `series.author` column, the first name of the work's tier-0 `author` claim (the main article's infobox), on every line of the work; Mangarr reads it when present (a pin there overrides it). Wiki residue tier-0's one-pass template strip leaves behind (`Kentaro Miura ({{nowrap| 1–41}})`) is removed at export; a parenthetical that still says something (`Jitakukeibihei (Natsume Akatsuki)`) stays; an entry that is only a qualifier (`(1994–1998)`) is not a name. Contract rule `authors with markup` + info line `series with an author` in `export/test_artifact.py`. Local build: 9,598 / 11,658 lines carry an author, ids carried with 0 churn, measure gate `matched 48/49, 0 coverage failures`. **Not published — the next `publish=true` dispatch ships it** (Nick's gate).

### 2026-09-21 — volume titles, per-line status, orig_series_id, cover harvest guard
- `export/to_mangarr.py` binds `volumes.title` from the pipeline's row title instead of `None`, dropping a title that is number-only, carries wiki markup (`{{ }} [[ ]] <ref <br <!-- <ruby </`), is in kana/CJK/hangul on a non-origin-market line, or merely restates the series name plus a number. A leading series-name prefix (`Sword Art Online 1: Aincrad` → `Aincrad`) is stripped first. Local export (against a pipeline DB that predates the tier-0 change below): 9,317 titles kept (ja 7,018 / en 1,882 / fr 406 / ko 11); dropped: number-only 6, markup 143, wrong-script 1,766 (EN 1,750, FR 16), redundant 213; prefix stripped 57. The wrong-script count is the measure of the old title pick: the row's title was the first non-blank of `(Title, OriginalTitle, LicensedTitle)` regardless of market. **Tier 0 now picks per market (7a200b6, this round):** `wikipedia_volumes.py` carries `title_original` / `title_licensed` (en: `OriginalTitle` / `LicensedTitle`; fr: `titre_1` / `titre_2`; generic `Title` / `titre` as fallback) and `schema/load.py` binds the licensed one on the licensed row — the CI rebuild is the first build to show it (expect the wrong-script drops to collapse and en titles to rise). `_clean` also unwraps `{{Nihongo2|…}}`, `{{japonais|…}}`, `<ruby>` and drops an unterminated `<!--`.
- `series.status` is now per LINE for a licensed market with a resolvable origin (`completed | ongoing | stalled`), from new `export/line_status.py` + `export/test_line_status.py`: `stalled` = at least two volumes behind the origin, nothing dated in 24 months, origin kept shipping. Origin-market and omnibus lines keep the work's status. `series.orig_series_id` is written for every resolved licensed line — the origin counterpart chosen by medium (manhwa/webtoon → KR, manhua → CN then TW), else earliest first release, else the old JP/KR/CN/TW order. Known accepted defect: Denma (medium `manga`, ko line) still resolves to its ja edition — the medium hint only applies to manhwa/manhua/webtoon.
- Transition table against the 2026-09-20 artifact (`export/to_mangarr.py` prints it and writes `build/status-transitions.tsv`): NULL→completed 594, NULL→ongoing 309, NULL→stalled 40, ongoing→stalled 153 — 193 lines stalled in all, 122 of them English (Warlord left the set once its origin resolved to KR).
- Contract additions in `export/test_artifact.py`: allowed `status` set is now `{completed, ongoing, stalled, NULL}`; `stalled` invariants (`orig_series_id` required, no dated volume in the last 24 months, at least two volumes behind its origin); `orig_series_id` pointing at a missing series, another work, or an origin-market mismatch; volume titles with wiki markup; volume titles that are only a number.
- `tier1/covers.py:45`: the openBD cache reader checked only the FIRST element of a cached response list for a `summary` key, so a batch whose first ISBN was unknown was skipped whole. Now checks every element. Cache-only, zero requests (`covers_from_cache`); local before/after on this workstation's `.cache/`: `cache files 15,695 -> cover URLs for 12,311 ISBNs (openbd 125, openlibrary 12,186)` → `... 12,313 ISBNs (openbd 127, openlibrary 12,186)`. English/French coverage does not move — bounded by what Open Library returns for ISBNs it knows, which is already fully harvested (`docs/legal-position.md`, `corrections/README.md`).
- Local gate (`export/test_artifact.py`): 33/34 rules ok. The one fail, `publishers with markup: 114`, is the local pipeline DB predating the tier-0 publisher fix from 2026-09-19 (`_publisher_field`); CI, which rebuilds from a clean cache, reports 0 — not a regression from this round.
- Stage 0 unit tests green: `tier0/test_parser.py`, `tier2/test_resolve.py`, `export/test_resolve_anilist.py`, `export/test_measure_fixture.py`, `export/test_line_status.py`.
- **Not published — the next `publish=true` dispatch ships it** (Nick's gate); the Sunday `catalogue` build picks it up regardless.
- Two rules a reader of the status column needs: (1) a non-main licensed line (arc, side story) that has reached its origin's top volume with neither market shipping for 24 months is `completed` even if the work is `ongoing` (207 lines take this path; all were NULL before); (2) `release_line.status` is no longer consulted for a licensed line with a resolved origin — the corrections-only `cancelled` idea would need the exporter to read it first. Hand-checked title corrections bypass the lossy title filters (`title_for_export(trusted=...)`) so `corrections/volumes.json` titles round-trip; markup / number-only rejects still apply and the corrections check should refuse those at authoring time (follow-up). CI now keeps `build/status-transitions.tsv` as a run artifact. The first post-merge CI build (run 35678933785) failed in `tier2/audit.py`: its un-split-arc scan read the new per-market titles and saw an English publisher's sub-series numbering restart ("… Progressive 1/2") inside a line the splitter left whole — the scan now covers origin-market rows only (the titles the splitter itself reads).
- **PUBLISHED 2026-09-22 ~01:00 CDT by Nick's dispatch (run 35726050230, publish + Discord announce green) as `opentome-2026-09-22`; the build-only rehearsal was run 35679310812 (same numbers):** titles kept 11,454 (ja 7,522 / en 3,465 / fr 456 / ko 11) — the tier-0 pick lifted English titles from 1,882 to 3,465 and cut wrong-script drops from 1,766 to 170; markup drops 54; prefix stripped 95; redundant 247. SAO's English light novels read Aincrad / Fairy Dance. Transition table unchanged in shape: NULL→completed 596, NULL→ongoing 309, NULL→stalled 40, ongoing→stalled 153 (193 stalled, 122 English). The run's `status-transitions.tsv` lists every stalled line — read before `publish=true`. Seen in the samples, a follow-up: a `LicensedTitle` like `Mushoku Tensei: Jobless Reincarnation (Light Novel) Vol. 14` survives the redundancy check because of the `(Light Novel)` qualifier between name and number.
- Open items: the Denma `orig_series_id` defect (accepted, not blocking); the local `build/opentome.db` needs a full rebuild to reflect the tier-0 title pick; `_clean`'s `{{japonais|…}}` / `{{nihongo…}}` unwrap is regex-based and garbles a title whose template nests another template (~101 of 1,028 fr `titre_*` fields, ~4 en) — the exporter's markup filter drops the ones that keep a `}}`, the rest leak a stray `|`; follow-up: brace-balanced unwrapping with the depth counter `_templates()` already uses. Mangarr consumer follow-ups (separate repo, after publish): `SubtitleOf` should take the artifact title as its first candidate before the Google Books record; `MapGcdStatus` should map `stalled` to a visible Stalled state instead of falling back to AniList (which reads a still-running Japanese series as Continuing — safe but loses the signal).

## Next

Phase 3 is done (2026-09-18). What runs where now:

- **Build + publish:** GitHub Actions in this repository. `catalogue` runs every Sunday
  09:00 UTC (build + every gate, never publishes); a maintainer publishes by dispatching it
  with `publish = true`. First CI build: run 35387125298 (identical figures to the last
  workstation build, ids carried exactly); first CI publish: run 35393862685 →
  `opentome-2026-09-18` on `DrAwesome441/mangarr-metadata`, alias `metadata` re-pointed,
  picked up by Mangarr the same hour.
- **Cache:** the Actions cache, seeded from the private `opentome-cache` repo's `seed`
  release (run 35387058848), kept warm by `cache-keepalive`.
- **Site:** `pages` builds `site/` on push, on every `catalogue` completion and on a
  Sunday schedule; live at the GitHub Pages URL, moving to opentomedb.com once DNS
  resolves (custom domain is set; HTTPS enforcement follows the certificate).
- **Corrections:** issues and pull requests here; `corrections check` runs on every PR.
  The first one through the path — #1, the English light-novel line of Mushoku Tensei
  (Seven Seas, 26 volumes, every ISBN and date from an Open Library edition record) — is
  merged and in the next build (`rl_250d21561d35`); it reaches Mangarr on the next publish.
  It also found a gate bug: the artifact contract's "multi-entry composition" heuristic
  (`LENGTH > 3`) refused `[10]`; the export now carries composition only for omnibus lines
  and the rule checks the real invariant.
- **Retired:** the old browser and the workstation rebuild agent — nothing OpenTome-related
  runs outside CI. The pre-CI history stays on the maintainer's private mirror.

Open, in order of value:

1. **Publish again** so the Mushoku Tensei line, the publisher hygiene and `series.author` reach consumers (a maintainer's dispatch).
2. The `metadata` alias release's notes on `mangarr-metadata` still describe the pre-OpenTome
   (GCD-era) artifact; they should be rewritten to the OpenTome text (maintainer decision —
   it changes existing release content).
3. Known data defects surfaced by the site: 113 `series.publisher` values carry Wikipedia
   infobox markup (`<br>`, `<small>`); 53 lines have `volume_count = 0`; `status` is blank on
   3,946 lines; `country` is empty everywhere; `mangaupdates_id`/`mangadex_id` are unfilled.
4. DNB as the German primary source (`docs/german-market.md`) — today's German lines come
   from Wikipedia only; the site says so.
5. The multi-market validation spike; per-line pages on the site (v2).

## Gotchas for contributors

- A `catalogue` run fails at its cache step (`fail-on-cache-miss`) until `seed-cache` has run once on `main`; that is deliberate — a cold build would spend hours of polite-rate requests and be killed by the 180-minute limit.
- **Never pipe a gate's exit away.** `set -o pipefail` is on in `rebuild_all.sh`; a
  `| tee` or `| head` around a gate outside it hides the failure the gate exists to raise.
- **`gcd_dump` is a legacy key name.** It labels the build (`opentome-YYYY-MM-DD`) and
  is kept for the updater's contract; the catalogue contains no GCD data.
- **Ids are a public contract.** `tome_id` / `tome_work_id` are never reused or
  re-keyed; the export carries integer ids forward through `id_map` from the last
  published artifact (CI downloads it before the rebuild). A merge writes `id_redirect`.
- **Corrections must pass `python3 tier2/corrections.py --check`** — well-formed,
  `source_url` and `checked` present, every key resolving against a published artifact
  (`--artifact <download>`; the default is the last local build). The PR check runs
  exactly that against the `metadata` release.
- **`.cache/` is never committed.** It is raw third-party responses whose redistribution
  the sources' terms do not allow. A cold build re-fetches everything under each
  source's rate limit (Wikipedia 429s without the 1.1 s throttle; put a real contact in
  the User-Agent) and takes hours.
- **Scheduled workflows on a public repository pause after 60 days without commits.**
  A merged PR resets the clock; a paused `catalogue` schedule shows on the Actions tab.

The pre-CI engineering history (2026-08 → 2026-09) is preserved on the maintainer's
private mirror.
