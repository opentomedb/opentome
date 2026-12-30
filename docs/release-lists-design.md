# Release lists (stage 3g)

Decided 2026-12-29. Code: `tier0/release_lists.py`; tests: `tier0/test_release_lists.py`; gate:
`export/test_artifact.py` `run_release_lists`.

## 1. Why

The English side of the catalogue is built from Wikipedia volume tables, the Library of Congress and
Open Library. All three lag the publishers: a volume announced for next season is on the publisher's
page months before an editor adds the row, and Open Library usually has a year at best. Measured on
2026-12-29 against the published catalogue: of the volumes the two release lists below know from the
publishers' own pages, the catalogue lacked 140 on lines it already has (106 of them still to come),
showed no date or a wrong or coarser one for 341 more, and lacked whole lines for several thousand (§8).

A **release list** is a public table of English-language volumes that its maintainers rebuild every
day from publisher and store pages. The two read here:

| List | Where | Licence | Files |
|---|---|---|---|
| LNRelease | <https://github.com/LNRelease/lnrelease.github.io> | MIT (the repository, data files included; `LICENSE` read 2026-12-29) | `books.csv` (one published row per book), `info.csv` (the raw rows each page gave) |
| mangarelease (LNRelease's engine for manga, manhwa and manhua) | <https://github.com/mangarelease/mangarelease.github.io> | MIT (the same `LICENSE`, read 2026-12-29) | the same two |

The stage reads those files, once a week, from each repository's raw file address. It never reads a
publisher's or a store's page: `docs/legal-position.md` keeps publisher pages "cited, never fetched",
and that does not change.

## 2. The row rule

A list mixes rows it read on a publisher's site with rows it filled from stores, distributors and
aggregators. Only the first kind is taken. A published row counts when **all** of these hold:

1. it is a print edition (`Physical`, `Paperback`, `Hardcover`, `Hardback`);
2. its volume number is a whole number or a `.5` (a part of a volume, "4.1", is not);
3. its ISBN is valid, check digit included, and of an English-language range (978-0, 978-1, 979-8);
4. its date is a real calendar day (the list's placeholder `0001-01-01` is not), at most two years ahead;
5. its link is on the **publisher's own site**, that site is in the table below, and a raw row of the
   scraper that reads that site carries the **same ISBN and the same day**. A day or an ISBN the list
   filled in from a store is therefore never taken, even on a row whose link is the publisher's.

The sites, and what was read about each on 2026-12-29:

| Publisher's own site | robots.txt | Terms on automated reading | In the table |
|---|---|---|---|
| yenpress.com | blocks only `/admin` | forbids republishing "material"; says nothing on robots | yes |
| sevenseasentertainment.com | blocks only `/wp-admin/` | no terms page; a general rights notice | yes |
| onepeacebooks.com | none | no terms page | yes (its own rows carry no day today: 0 rows) |
| crossinfworld.com | none | no terms page | yes (LNRelease only) |
| penguinrandomhouse.com | a distributor's site, not the publisher's | — | **no**: its books belong to its own data service |
| j-novel.club | the list reads its data service, whose robots.txt turns every robot away | terms restrict tools other than its own | **no** |
| viz.com, tokyopop.com, hanashi.media, Square Enix, denpa.pub, Udon | — | terms forbid robots or scraping | **no** |
| kodansha.us, Dark Horse, Titan, Ablaze | — | terms not readable when checked | **no** |

J-Novel Club's print volumes that Yen Press distributes are listed on yenpress.com and read there:
they count as Yen Press's page (72 rows on 2026-12-29).

The rule is deliberately narrower than the list's licence requires. A published id can never be taken
back (`docs/id-scheme.md`), so widening later is easy and narrowing is not. The gate (§6) holds its own
copy of the table: adding a site to the stage without the gate fails the build.

Measured on the files of 2026-12-29: 10,614 published rows; 2,805 kept, from Yen Press (its J-Novel Club
books included), Seven Seas and Cross Infinite World. Left out: 7,065 not print, 625 not on a site of
the table, 57 without a valid English ISBN, 25 without a usable number, 37 whose ISBN or day the
publisher's own raw row does not carry. mangarelease the same day: 22,180 published rows, 9,876 kept
(Seven Seas 4,800, Yen Press 4,667, Ize Press 378, J-Novel Club on yenpress.com 31), 479 of them still
to come.

## 3. What a row does

The list's lines (one per publisher and title) attach to an English line the catalogue already has by
**shared ISBNs**: the German round's majority rule (`tier0/build_dnb.py`), at least half of the smaller
side's ISBN-bearing volumes. A line is

- `attached`: it shares a majority and every shared book has the same number on both sides;
- `numbering`: a shared book is numbered otherwise there, so nothing is created;
- `sibling`: another list line shares more with the same catalogue line, so nothing is created;
- unattached: no English line shares a majority with it. This stage creates and fills nothing for it
  (§8); a single book of it that is a volume of some line is still met there (`elsewhere`).

Each book of the list has one fate (`list_member.fate`):

| Fate | When | What is written |
|---|---|---|
| `attached` | the ISBN is a volume of the line already, under the same number | an ISBN claim, a day claim (§4) |
| `elsewhere` | the ISBN is a volume of another English line, under the same number | the same, on that volume |
| `other_number` | a volume carries the ISBN under another number | nothing: usually side stories numbered on their own ("Ex 1"), or an ISBN copied down a column, where the day would land on the wrong volume |
| `claimed_elsewhere` | no volume carries the ISBN, but a source's claim gives it to another volume | nothing |
| `created` | the line lacks the number | a volume (`v_` id from the line and the number, as everywhere), with ISBN, day (type `on_sale`), and three claims |
| `filled` | the line has the number without an ISBN and no source gives it another | the ISBN in the row, an ISBN claim, a day claim (§4) |
| `number_clash` | the line has the number with another ISBN (in the row or in a claim) | nothing: usually the e-book's ISBN on the print line |
| `two_numbers`, `two_lines` | the list itself places the book twice | nothing |
| `two_editions` | the list has another ISBN under the number that is the volume: the one published first, of a hardcover and a paperback on one day the paperback (two left over: neither) | nothing: a later binding or printing never moves the id, ISBN or day of a volume the first one made |
| `not_added` | the list line is not attached | nothing |

Every book is recorded in `list_member` whatever its fate, and every line in `list_line`: the stage's
report and the next rounds read them. No line and no work is created.

## 4. Days

A created volume takes the list's day. On a volume the catalogue already has, the list's day becomes a
claim **unless an article, a publisher page an article cites, a correction or a hand-made override
gives a date that disagrees with it** (compared at the coarser of the two precisions). Then nothing is
claimed and the difference is recorded (`date_note = differs:<the catalogue's date>`).

That keeps every date an article shows today. On 2026-12-29 the two lists
differ from it on 1,099 books (Seven Seas 681, Yen Press 396). Many of the Seven Seas ones are article
dates that are the e-book's, weeks before the print day the list carries: which of the two the
catalogue should show is a decision this stage does not take.

Where the claim is made, the resolver (`tier2/resolve.py`) ranks a release list **below** every
article and library and **above** the sources nobody ranked (Open Library). In practice:

- the same day as the catalogue's: agreement;
- the catalogue has a month or a year, the list a day inside it: the day is published;
- the catalogue has only Open Library's date and the list another: the list's day is published. A date
  that ranks below the list and disagrees with it is set aside before the date rules run (`heard`), and
  stays readable in the resolution's notes;
- a library's bare year loses to the list's day (the existing library-year rule); a library's month two
  or more months away does not;
- a library's announced month (`projected`) and a list's day no more than a year from it (by calendar
  year): the day is published, ahead of time as it is. Further away it is another printing's;
- two sources of this stage disagree: the higher-ranked one's day counts, and the other's is set aside
  like any lower-ranked date.

A January 1st in a list is stored as a year, as everywhere in the catalogue. A row dated more than two
years ahead is not read at all: the existing cutoff (`tier2/clean.py`) would drop the date, and with it
the one another source gives.

The export names `lnrelease` as the source of a value only where no other source it read carries that
value (`export/value_sources.py`): no label of an earlier release moved.

## 5. Reading the files

Two requests per list a week (`LISTS_REFRESH_DAYS`, default 6) to the repository's raw file address, with the
project's User-Agent. A new pair replaces the one kept under `.cache/release-lists/` only when it is
usable: both files arrived, are text, and hold at least the list's floor (`min_rows`) and half of what
the kept pair holds. Otherwise (no connection, an error page, an emptied file, a changed layout) the
build reads the kept pair and warns, with the reason. The SHA-256 of both files and the time are
recorded in `meta` (`release_list:<name>`); a kept file that does not match its recorded SHA-256 counts
as not kept. `LISTS_OFFLINE=1` never asks. The first build needs the network.

## 6. The gate

`export/test_artifact.py` `run_release_lists`, run with the other contract rules (stage 8c). A list's
claim must be on a volume of an English line; in the field allowlist (`isbn13`, `release_date`,
`volume_number`, and `page_count` from the service of §9 only: no cover or description can come from any); licensed as
`schema/load.py` says; cited to a page of a site in the gate's own table; and never a link as a value.
A line whose every volume a list made fails. The artifact's `meta.attribution` must name every list
the catalogue carries; `LICENSE-DATA.md` carries the list's MIT notice.

## 7. What can go wrong

- **The list stops updating or disappears.** The kept pair is read; nothing vanishes. If the kept pair
  is lost too, the created volumes are gone from the next build: the carried-ids rule redirects each to
  its line (`docs/carried-ids.md`) and the moved-ids gate stops a large loss from publishing.
- **The list drops or renumbers a book.** The created volume of the old number is retired the same way.
  Kept small by the row rule: only books the publisher's own page dates.
- **The list is wrong about a day.** It never outranks an article or a correction, and a correction
  fixes it like any other value. A hand-entered volume (`corrections/lines.json`) is applied onto the
  volume a list made: what the entry says wins, what it leaves out stays the list's.
- **A tentative day.** A publisher's page can carry a far-off day for a volume it has not scheduled
  (two books on 2026-12-29 share the last Tuesday of 2027). It is shown as the page gives it and moves
  when the page does; beyond two years ahead the row is not read.
- **A publisher's e-book ISBN on a print row.** The number clash (162 books on 2026-12-29) is recorded,
  nothing is written.

## 8. Later rounds

- The lists' **unattached lines**: 1,410 lines, 3,750 books on 2026-12-29 (LNRelease 315 lines, by title
  279 of them series the catalogue has no work for; mangarelease 1,095). Creating lines and works needs the
  work-creation rules of `docs/krcn-design.md` §9 (evidence of origin, a reviewed fixture, a flood
  gate, ids frozen through the carry); a release list alone names no origin and no author. Judging them: §10.
- The recorded date differences and number clashes, as a list for review.

## 9. Penguin Random House's title data service

Approved by the maintainer 2026-12-29. Code: `tier0/prh_titles.py`; tests: `tier0/test_prh_titles.py`.
Source label `prh`.

Penguin Random House sells the English print volumes of Kodansha, Seven Seas, Square Enix, Tokyopop and
others, and offers their title data through an official interface to holders of a key. The stage asks it
once a week for the print titles of eight divisions (about 20 requests, 1.2 seconds apart) and treats
the answer as a third list: the same attaching, fates, day rule (§3, §4) and gate (§6).

**What is kept**: ISBN, title, the service's series number, on-sale day, page count, format, imprint,
language, kind, the names of the writers and artists, and the address of the title's public page. The names
(`makers`) come from the service's author line without its translators, letterers and cover artists; where
that line names only those, or only an artist, the writer is in the service's sort field. They are used to
recognise a series (§10): not in the catalogue, only in the listing a build keeps beside it. A copy kept before the names were read is asked for again. Everything else in the answer (descriptions,
prices, covers, links) is dropped as it is read and never reaches the cache. The key comes from the
environment (`PRH_API_KEY`, a repository secret in CI), is never written anywhere, and no error message
names the address it travels in; a redirect is refused, since the key would travel with it. Without a key
the kept copy is read; without either, the stage goes on without the source and says so. That is meant
for a contributor's own build: a build that carries published ids then misses the volumes only the
service made, and the retired-ids gate (`MAX_RETIRED_VOLUMES`) stops it rather than publish without them.
With a key, no kept copy and no usable answer the build stops.

**A complete answer** is one where every division returns as many different titles as it counts, and the
count does not move while it is read (titles are paged in on-sale order, and thousands share a day).
Anything less leaves the kept copy in place with a warning. A division that empties for good (an
imprint changes distributor) therefore needs its entry removed from the table.

**Series name and number** come from the title: "Ember Vale Vol. 3" says it is a volume; "Ember Vale 3"
counts only when the service's own series number is 3 as well; with a subtitle behind the number both
must agree. Special and limited editions, box sets and omnibus volumes named by range are left out.

**Days.** Of the numbered books a release list also has, the day is the same on 784 of 788 (LNRelease) and
3,884 of 4,142 (mangarelease), 2026-12-29.
Where they differ the lists rank first: they read the publisher's page, the service sometimes gives a
reissue's day or the day it took a title over (*A Certain Scientific Railgun* 5: 2023, out since 2012).
For a released book, a day a year or more after another source's date is set aside for that reason.

**Page counts** are the one field beyond the lists': a claim only for a book that was out on the day the
service was asked (before that the count is a plan), between 20 and 2,000. Before this source 11 of 26,580 English volumes had a count the
export trusts.

## 10. Series the catalogue does not have

Approved by the maintainer 2026-12-29: a new English series is added for good once two independent sources
have it, no check finds it in the catalogue, and it has passed two weekly builds. Code:
`tier0/new_series.py` (stage 3h); tests: `tier0/test_new_series.py`. **So far the stage only reports**
(`build/new-series.tsv`); creating the works and lines is the next step and needs the gates of
`docs/krcn-design.md` §9 first.

A series wrongly held costs a look; one wrongly passed becomes a second id for a work we have. So whatever
could not be compared is held.

**Two independent sources** are two of: the publisher's own page (LNRelease and mangarelease both read it,
so together they are one), Penguin Random House as the distributor, and a record the Library of Congress
made itself. A record it made before the book was out (CIP, ECIP) repeats what the publisher announced and
is no second source; its names and titles are still compared.

**Is it in the catalogue?** Every work is compared, the library works of stage 3f included (the German
round's matcher leaves those out).

- A book of it is on an English line, or a claim says so: `overlaps`.
- By title, and by the original title where the library record gives one: `known`. A catalogue title of
  eight letters or more that begins the new title holds it as well: `title_like` (a spin-off, the work's
  novel, a box, a shirt).
- By its makers: `author_known`. Most of these are another book by the same person, some are the same
  series under another title (*GTO: The Early Years* is *Young GTO*), so they wait for a look.
- A work without a recorded author (1,076 on 2026-12-29) gets its makers from its library records (stage 3f,
  `krcn:authors`) or from Japan's book registry, whose record gives the name in kana.
- A series without a maker's name or a title that can be compared is `uncheckable` ("KENT" is too short,
  "Various Artists" is nobody). In a build without the registry's answer or stage 3f's makers, nothing passes.

Spellings are compared loosely (long vowels, accents, name order, several people run together), because a
match only sets a series aside.

**The waiting list** (`waiting.json` in the source cache) counts the weekly builds in which a series passed.
A build counts by the day its oldest source was read, so a build from kept copies adds nothing, two counted
days are at least six apart, and only a build that passed every gate is counted. The list is kept by book: a
new spelling changes nothing, a book that was not there before or a failed check starts the count again. It is
not in the published file, since a published work id can never be taken back. If the cache is lost, the series
wait again.

Known limits: a person who signs differently in Japan and in English is not recognised, nor is a work whose
makers no source names; the comic and the novel of one story are two entries here and must become one work.
On 2026-12-29 a review found 169 of the first 499 passes wrong or unproven, 330 were left. The first list
is read entry by entry before anything is added.
