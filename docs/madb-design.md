# The Media Arts Database (stages 3i and 7b2)

Approved by the maintainer 2026-12-30. Code: `tier0/madb.py`; tests: `tier0/test_madb.py`; gate:
`export/test_artifact.py` `run_madb`. Source label `madb`.

## 1. What it is

Japan's Media Arts Database (National Center for Art Research, <https://mediaarts-db.artmuseums.go.jp/>)
publishes its records of printed manga as files on GitHub about once a month
(<https://github.com/mediaarts-db/dataset>). The stage reads one of them, `metadata101_json.zip` (52 MB,
407,141 books on 2026-12-18, 361,096 with an ISBN).

**Terms.** Use under CC BY 4.0, with credit and a note that the data was edited (read 2026-12-29). Since 2025
new records come from the National Diet Library. Those from its own catalogue (address `R100000002-...`) are
CC BY by that library's own table of providers (<https://ndlsearch.ndl.go.jp/help/api/provider>, read
2026-12-30); records it holds for anybody else are never read.

## 2. Why

Of 62,562 Japanese volumes none had a page count on 2026-12-30: openBD, the Japanese registry, has almost
none, and Wikipedia's tables never do.

## 3. What it writes

- **A page count** for a Japanese volume whose ISBN has exactly one count there. It is the last printed page,
  as the German and French libraries count, so a few pages below the publisher's figure. Counts in parts,
  booklets and unpaginated books are not read. A count 1.6 times off the median of its line (four counts or
  more) is left out as a slip, and so is one whose record numbers the book otherwise than the line does. Counts are
  written at the end of stage 7b (7b2), by the ISBN the volume ships: earlier, a row whose ISBN is later withheld,
  refuted or corrected would keep another book's count (255 volumes on the 8 December catalogue). The gate fails a
  count on a volume that ships another ISBN.
- **A volume** that carries a comic line on: the line and one of the database's series share their books (the
  majority rule of `docs/release-lists-design.md` §3), every shared book has the same number on both sides,
  the volume before it exists, and the record has a month that fits between its neighbours' (an older book is
  an earlier edition's: Black Jack's volume 18 of 1979 after a volume 17 of 2004). Of two books under one number the first published
  is the volume. One of the shared books must have come out within two months of the day the line gives it: a
  single pasted ISBN would otherwise hang another series on a one-volume line.
- **An ISBN** for a volume of such a line that has none.

**What is out stays.** A volume the last artifact carries under the same id and ISBN is made again as long as the
file has the book on that line, whatever became of the volume before it, the dates or a second edition: an id is
for good, and each volume rests on the one before it (one record without its month took 96 volumes along).

No line and no work is made. The database holds thousands of series the catalogue lacks, most of them never
published outside Japan; adding any is a separate decision, since an id can never be taken back.

**No day.** On the library's records the day is the day of the import (30,888 of 31,206), on the database's
own it is the imprint page's, usually later than the day of sale. A volume the catalogue has gets no date
from here; an added one gets the month, as `published`. The gate fails a finer date.

## 4. How good the counts are

Measured 2026-12-30 against the same volume's other editions: within 10% of the French library's count on
95.5% of 5,846 volumes, of the German library's on 83.7% of 6,725. Those two are within 10% of each other on
74.7% of 4,974.

## 5. Reading the file

Asked for every second week (`REFRESH_DAYS`), kept as a small text under `.cache/release-lists/` by the rules
of `docs/release-lists-design.md` §5: an unusable answer leaves the kept copy in place with a warning (usable:
at least 150,000 books with pages, with a month, and with a series and a number, so a renamed field counts), the
first build needs the network, `LISTS_OFFLINE=1` never asks.
