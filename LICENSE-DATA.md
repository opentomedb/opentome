# Data licence

The code in this repository is MIT-licensed (`LICENSE`). This file is about the
**catalogue** — the published `manga-metadata.sqlite` and any other dataset built
from this repository.

## The compilation

As far as the compilation is ours — the selection, reconciliation, ids, confidence
scoring and structure — the catalogue is released under
**[CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/)**: free to use,
copy and redistribute, with attribution, for non-commercial purposes.

The artifact says the same in its `meta` table: *Free/non-commercial use. openBD and
Open Library terms are non-commercial; see docs/legal-position.md before any paid use.*

## The sources control their own fields

Provenance is recorded per claim in the pipeline (the `claim` table in
[`schema/`](schema/): source, source URL and licence for every value). The published
file does **not** carry it per field — a downloader cannot tell which source a given
date or ISBN came from — so the whole published file is treated as non-commercial:
CC BY-NC 4.0 plus the strictest terms of any source in it. Those terms, per source:

| Source | Terms | What that means here |
|---|---|---|
| Bibliothèque nationale de France (BnF) | Etalab Open Licence (Licence Ouverte) | any use, attribution required |
| Deutsche Nationalbibliothek (DNB) | CC0 | any use, no conditions — the German primary source: German volumes, ISBNs, year dates and page counts. Bibliographic data only: DNB's cover images (VG Bild-Kunst / VLB agreement) and publisher blurbs are not CC0 and are never read |
| Library of Congress (LoC) | US government work (17 USC §105), public domain in the US — records created by LoC only (`040 $a DLC`) | English volumes, ISBNs, year dates and page counts of licensed Korean/Chinese comics. Records LoC copied from other libraries are excluded; publisher summaries (`520`) and links (`856`) are never read |
| Wikipedia | facts only | we extract facts (dates, ISBNs, counts), never prose; CC BY-SA does not attach to facts |
| LNRelease (github.com/LNRelease/lnrelease.github.io) and mangarelease (github.com/mangarelease/mangarelease.github.io) | MIT (the repository, its data files included) | English print volumes: ISBN, release day and volume number — only the rows a list read on the publisher's own page, and only for publishers whose site terms were read (`docs/release-lists-design.md`). Rows it took from a store, a distributor or an aggregator are never read. The notice its licence asks for is below |
| Penguin Random House title data service (developer.penguinrandomhouse.com) | The service's terms (effective 2026-11-09), read 2026-12-29: no right to pass on descriptions, covers or promotional material; nothing said of facts | English print volumes it distributes (Kodansha, Seven Seas, Square Enix, Tokyopop and others): ISBN, on-sale day, volume number, page count. Plain facts only; never a description, cover, price or link to one (`docs/release-lists-design.md` §9). Kept out of the commercially clean subset. |
| Media Arts Database, National Center for Art Research, Japan (mediaarts-db.artmuseums.go.jp) | CC BY 4.0, by its terms (read 2026-12-29); its records from the National Diet Library's own catalogue: CC BY 4.0 as well (read 2026-12-30) | Japanese manga: page counts, volumes and ISBNs. Edited: selected, matched by ISBN, counts far from their line's left out (`docs/madb-design.md`). Its dates are used to the month, and only for volumes it adds. |
| openBD | purpose-limited | granted for "book promotion and introduction"; the data must not be altered |
| Open Library / Internet Archive | non-commercial, research | access is for scholarship and research; use certified non-commercial |

The LoC row is an inference, not a stated licence: LoC's MDSConnect says only "research and
development usage", and treating LoC-created records as public domain rests on 17 USC §105 (a
US government work) — Nick's decision (2026-09-27, `docs/krcn-design.md` §2). Outside the US
that status is an assumption, and the EU database-right caveat below applies.

**Google Books, MangaDex and Rakuten Books are not used.** All three forbid
database-building and/or commercial use.

Because openBD and Open Library values are in the full build and the file does not
say which values they are, the full build is non-commercial. A commercial-clean
subset (BnF, DNB, LoC and Wikipedia-fact values only, selected from the pipeline's
provenance) is possible and is a separate, later decision.

## Attribution

Ship this with any copy of the data (it is `meta.attribution` in the artifact):

> Bibliographic data: Bibliotheque nationale de France (Licence Ouverte/Open Licence); Deutsche Nationalbibliothek (CC0); Library of Congress (US government work; LoC-created records only); LNRelease and mangarelease (MIT licence, Copyright (c) 2023 LNRelease; release days and ISBNs they read on the publishers' own pages); Penguin Random House (title data service: on-sale days, ISBNs and page counts); Media Arts Database, National Center for Art Research, Japan (CC BY 4.0; edited: page counts, volumes and ISBNs of Japanese manga, some from National Diet Library records, CC BY 4.0); openBD; Open Library / Internet Archive; Wikipedia contributors (facts only). Cover art is not included.

### Notice for LNRelease and mangarelease data

The catalogue carries release days, ISBNs and volume numbers read from the LNRelease
release list (<https://github.com/LNRelease/lnrelease.github.io>) and from its fork for manga,
mangarelease (<https://github.com/mangarelease/mangarelease.github.io>). Both are distributed
under the MIT licence with the same notice, reproduced here as that licence asks:

```
MIT License

Copyright (c) 2023 LNRelease

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## What we do not know

We are not lawyers. Facts are not copyrightable in the United States (*Feist*); the
EU *sui generis* database right is an open question we have not had answered, and
Europe is a target market. The full record of what each source's terms say, checked
rather than assumed, is in [`docs/legal-position.md`](docs/legal-position.md). Read
it before any paid use.
