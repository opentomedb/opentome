# Release lists (stage 3g)

Decided 2026-12-29. Code: `tier0/release_lists.py`; tests: `tier0/test_release_lists.py`; gate:
`export/test_artifact.py` `run_release_lists`.

## 1. Why

The English side of the catalogue is built from Wikipedia volume tables, the Library of Congress and
Open Library. All three lag the publishers: a volume announced for next season is on the publisher's
page months before an editor adds the row, and Open Library usually has a year at best. Measured on
2026-12-29 against the published catalogue: of the light-novel volumes one release list knows from the
publishers' own pages, the catalogue lacked 30 on lines it already has, and whole lines for several
hundred more (§8).

A **release list** is a public table of English-language volumes that its maintainers rebuild every
day from publisher and store pages. The one read here:

| List | Where | Licence | Files |
|---|---|---|---|
| LNRelease | <https://github.com/LNRelease/lnrelease.github.io> | MIT (the repository, data files included; `LICENSE` read 2026-12-29) | `books.csv` (one published row per book), `info.csv` (the raw rows each page gave) |

The stage reads those two files, once a week, from the repository's raw file address. It never reads a
publisher's or a store's page: `docs/legal-position.md` keeps publisher pages "cited, never fetched",
and that does not change.

## 2. The row rule

A list mixes rows it read on a publisher's site with rows it filled from stores, distributors and
aggregators. Only the first kind is taken. A published row counts when **all** of these hold:

1. it is a print edition (`Physical`, `Paperback`, `Hardcover`, `Hardback`);
2. its volume number is a whole number or a `.5`;
3. its ISBN is a valid ISBN-13 of an English-language range (978-0, 978-1, 979-8);
4. its date is a real calendar day (the list's placeholder `0001-01-01` is not);
5. its link is on the **publisher's own site**, that site is in the table below, and a raw row of the
   scraper that reads that site carries the **same ISBN and the same day**. A day or an ISBN the list
   filled in from a store is therefore never taken, even on a row whose link is the publisher's.

The sites, and what was read about each on 2026-12-29:

| Publisher's own site | robots.txt | Terms on automated reading | In the table |
|---|---|---|---|
| yenpress.com | blocks only `/admin` | forbids republishing "material"; says nothing on robots | yes |
| sevenseasentertainment.com | blocks only `/wp-admin/` | no terms page; a general rights notice | yes |
| onepeacebooks.com | none | no terms page | yes (its own rows carry no day today: 0 rows) |
| crossinfworld.com | none | no terms page | yes |
| j-novel.club | the list reads its data service, whose robots.txt turns every robot away | terms restrict tools other than its own | **no** |
| viz.com, tokyopop.com, hanashi.media, Square Enix, denpa.pub, Udon | — | terms forbid robots or scraping | **no** |
| kodansha.us, Dark Horse, Titan, Ablaze | — | terms not readable when checked | **no** |

J-Novel Club's print volumes that Yen Press distributes are listed on yenpress.com and read there:
they count as Yen Press's page (72 rows on 2026-12-29).

The rule is deliberately narrower than the list's licence requires. A published id can never be taken
back (`docs/id-scheme.md`), so widening later is easy and narrowing is not. The gate (§6) holds its own
copy of the table: adding a site to the stage without the gate fails the build.

Measured on the files of 2026-12-29: 10,614 published rows; 2,817 kept (Yen Press 1,816, Seven Seas
864, J-Novel Club on yenpress.com 72, Cross Infinite World 65). Left out: 7,065 not print, 625 not on a
site of the table, 57 without a valid English ISBN, 13 without a usable number, 37 whose ISBN or day
the publisher's own raw row does not carry.

## 3. What a row does

The list's lines (one per publisher and title) attach to an English line the catalogue already has by
**shared ISBNs**: the German round's majority rule (`tier0/build_dnb.py`), at least half of the smaller
side's ISBN-bearing volumes. A line is

- `attached`: it shares a majority and every shared book has the same number on both sides;
- `numbering`: a shared book is numbered otherwise there, so nothing is created;
- `sibling`: another list line shares more with the same catalogue line, so nothing is created;
- unattached: no English line shares a book with it. This stage does nothing with it (§8).

On an attached line each book of the list has one fate (`list_member.fate`):

| Fate | When | What is written |
|---|---|---|
| `attached` | the ISBN is a volume of the line already | an ISBN claim, a day claim (§4) |
| `elsewhere` | the ISBN is a volume of another English line | the same, on that volume |
| `created` | the line lacks the number | a volume (`v_` id from the line and the number, as everywhere), with ISBN, day (type `on_sale`), and three claims |
| `filled` | the line has the number without an ISBN and no source gives it another | the ISBN in the row, an ISBN claim, a day claim (§4) |
| `number_clash` | the line has the number with another ISBN (in the row or in a claim) | nothing: usually the e-book's ISBN on the print line |
| `two_numbers`, `two_editions`, `two_lines` | the list itself places the book twice | nothing |
| `not_added` | the list line is not attached | nothing |

Every book is recorded in `list_member` whatever its fate, and every line in `list_line`: the stage's
report and the next rounds read them. No line and no work is created.

## 4. Days

A created volume takes the list's day. On a volume the catalogue already has, the list's day becomes a
claim **unless an article, a publisher page an article cites, a correction or a hand-made override
gives a date that disagrees with it** (compared at the coarser of the two precisions). Then nothing is
claimed and the difference is recorded (`date_note = differs:<the catalogue's date>`).

That keeps every date an article shows today. The largest group of differences (421 of 552 on
2026-12-29) is one publisher's volumes whose article dates are the e-book's, weeks before the print
day the list carries: which of the two the catalogue should show is a decision this stage does not
take.

Where the claim is made, the resolver (`tier2/resolve.py`) ranks a release list **below** every
article and library and **above** the sources nobody ranked (Open Library). In practice:

- the same day as the catalogue's: agreement, nothing changes (1,466 volumes);
- the catalogue has a month or a year, the list a day inside it: the day is published;
- the catalogue has only Open Library's day and the list another: the list's day is published, marked
  as a conflict;
- a library's bare year loses to the list's day (the existing library-year rule).

A January 1st in a list is stored as a year, as everywhere in the catalogue. A date more than two years
ahead is dropped by the existing cutoff (`tier2/clean.py`).

The export names `lnrelease` as the source of a value only where no other source it read carries that
value (`export/value_sources.py`): no label of an earlier release moved.

## 5. Reading the files

Two requests a week (`LISTS_REFRESH_DAYS`, default 6) to the repository's raw file address, with the
project's User-Agent. The pair is kept under `.cache/release-lists/` only when both files arrived;
their SHA-256 and the time are recorded in `meta` (`release_list:<name>`). A site that cannot be
reached is not an error while a kept pair exists: the build reads it and warns. `LISTS_OFFLINE=1` never
asks. The first build needs the network.

## 6. The gate

`export/test_artifact.py` `run_release_lists`, run with the other contract rules (stage 8c). A list's
claim must be on a volume of an English line; in the field allowlist (`isbn13`, `release_date`,
`volume_number`: no cover, description or page count can come from a list); licensed as
`schema/load.py` says; cited to a page of a site in the gate's own table; and never a link as a value.
A line no source but a list stands behind fails. The artifact's `meta.attribution` must name every list
the catalogue carries; `LICENSE-DATA.md` carries the list's MIT notice.

## 7. What can go wrong

- **The list stops updating or disappears.** The kept pair is read; nothing vanishes. If the kept pair
  is lost too, the created volumes are gone from the next build: the carried-ids rule redirects each to
  its line (`docs/carried-ids.md`) and the moved-ids gate stops a large loss from publishing.
- **The list drops or renumbers a book.** The created volume of the old number is retired the same way.
  Kept small by the row rule: only books the publisher's own page dates.
- **The list is wrong about a day.** It never outranks an article, a library or a correction, and a
  correction fixes it like any other value.
- **A tentative day.** A publisher's page can carry a far-off day for a volume it has not scheduled
  (two books on 2026-12-29 share the last Tuesday of 2027). It is shown as the page gives it and moves
  when the page does; beyond two years ahead the existing cutoff drops it.
- **A publisher's e-book ISBN on a print row.** The number clash (44 books on 2026-12-29) is recorded,
  nothing is written.

## 8. Later rounds

- The list's **unattached lines**: 316 lines, 718 books on 2026-12-29. By title, 279 of them (574
  books, 48 upcoming) are series the catalogue has no work for. Creating lines and works needs the
  work-creation rules of `docs/krcn-design.md` §9 (evidence of origin, a reviewed fixture, a flood
  gate, ids frozen through the carry); a release list alone names no origin and no author.
- **mangarelease**, the same engine for manga, plugs in as a second entry of the stage's table once it
  is approved as a source.
- The recorded date differences and number clashes, as a list for review.
