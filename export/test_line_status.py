#!/usr/bin/env python3
"""Per-line status rule (spec 2026-09-21 D2): one case per rule plus the boundaries."""
import datetime, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from line_status import line_status, thick_books, has_holes, held_extent, months_before, KEPT_UP_MARKETS
from line_status import house, one_edition

TODAY = datetime.date(2026, 9, 21)
FAILS = []


def eq(label, got, want):
    ok = got == want
    print(("  ok   " if ok else "  FAIL ") + f"{label}: {got!r}" + ("" if ok else f" (want {want!r})"))
    if not ok:
        FAILS.append(label)


def run():
    # months_before: whole months, day ignored
    eq("24 months ago exactly is not 'before'", months_before("2024-09-21", TODAY, 24), False)
    eq("25 months ago is before", months_before("2024-08-01", TODAY, 24), True)
    eq("month precision works", months_before("2024-08", TODAY, 24), True)

    # rule 1 -- work ended and reached: completed (today's rule)
    eq("ended + reached", line_status("ended", True, 34, "2021-10-19", 34, "2021-04-09", TODAY), "completed")
    eq("ended + reached via omnibus reach", line_status("ended", True, 34, "2021-10-19", 34, None, TODAY), "completed")
    eq("ended + no origin known", line_status("ended", True, 5, "2015-01-01", None, None, TODAY), "completed")

    # rule 2 -- stalled: >= 2 behind, quiet 24 months, origin kept going
    eq("Gintama shape", line_status("ended", True, 23, "2011-08-02", 77, "2019-08-02", TODAY), "stalled")
    eq("ongoing work, licence dead", line_status("ongoing", True, 12, "2019-03-05", 30, "2026-05-01", TODAY), "stalled")
    eq("arc line can stall too", line_status("ongoing", False, 2, "2018-01-01", 6, "2020-01-01", TODAY), "stalled")
    eq("one behind is not stalled", line_status("ended", True, 12, "2019-03-05", 13, "2020-01-01", TODAY), "ongoing")
    eq("quiet but origin quieter is not stalled", line_status("ongoing", True, 12, "2020-03-05", 15, "2019-01-01", TODAY), "ongoing")
    eq("behind but shipped recently", line_status("ongoing", True, 12, "2026-03-05", 20, "2026-06-01", TODAY), "ongoing")
    eq("no dates cannot stall", line_status("ongoing", True, 12, None, 20, "2026-06-01", TODAY), "ongoing")
    eq("origin later by month, mixed precision, stalls", line_status("ongoing", True, 12, "2019-03-05", 30, "2019-04", TODAY), "stalled")
    eq("origin same month at day precision is not later", line_status("ongoing", True, 12, "2019-03", 30, "2019-03-28", TODAY), "ongoing")

    # rule 2, second way (2026-12-08) -- the work has ended and the licence stopped short of it: the line began
    # while the origin was still coming out, is two or more behind, and nothing has shipped in 36 months
    # first_dated / origin_run_end: the line's first and the origin's last dated volume among the NUMBERED ones
    ended = lambda **kw: line_status(*kw.pop("args", ("ended", True, 28, "2009-12-01", 33, "2008-06-01", TODAY)),
                                     **dict(dict(first_dated="2005-08-02", origin_run_end="2008-06-01", kept_up=True), **kw))
    eq("a licence that outlived the original and stopped short", ended(), "stalled")
    eq("a list that may be behind its edition is not read this way", ended(kept_up=False), "ongoing")
    eq("... which is what the rule assumes unless told otherwise",
       line_status("ended", True, 28, "2009-12-01", 33, "2008-06-01", TODAY, first_dated="2005-08-02",
                   origin_run_end="2008-06-01"), "ongoing")
    eq("the line's first volume is unknown: as before", ended(first_dated=None), "ongoing")
    eq("a year-only first volume is unknown", ended(first_dated="2005"), "ongoing")
    eq("a month-precision first volume will do", ended(first_dated="2005-08"), "stalled")
    eq("began after the original ended (a re-edition in another format): left alone", ended(first_dated="2008-07-01"), "ongoing")
    eq("began in the month the original ended: still alongside it", ended(first_dated="2008-06-30"), "stalled")
    # "the original ended" is its last NUMBERED volume. A fan book or a special years later is no part of the run:
    # counted, a complete re-edition that began after volume 17 reads as begun "while the original was coming out"
    eq("a special dated after the original's last numbered volume does not move its end: an edition that began "
       "between the two began after the original ended",
       ended(args=("ended", True, 9, "2016-06-01", 17, "2014-02-01", TODAY), first_dated="2012-03-01", origin_run_end="2009-08-01"),
       "ongoing")
    eq("... and with no special it is the same edition", 
       ended(args=("ended", True, 9, "2016-06-01", 17, "2009-08-01", TODAY), first_dated="2012-03-01", origin_run_end="2009-08-01"),
       "ongoing")
    eq("the end of the original's numbered run is unknown: left alone", ended(origin_run_end=None), "ongoing")
    eq("a year-only end is unknown", ended(origin_run_end="2008"), "ongoing")
    eq("36 months quiet exactly is not yet stalled",
       ended(args=("ended", True, 28, "2023-09-21", 33, "2008-06-01", TODAY)), "ongoing")
    eq("37 months quiet is",
       ended(args=("ended", True, 28, "2023-08-21", 33, "2008-06-01", TODAY)), "stalled")
    eq("30 months quiet is not, while a still-running original stalls it after 24",
       (ended(args=("ended", True, 28, "2024-03-01", 33, "2008-06-01", TODAY)),
        ended(args=("ended", True, 28, "2024-03-01", 33, "2025-06-01", TODAY))), ("ongoing", "stalled"))
    eq("one behind is not stalled this way either",
       ended(args=("ended", True, 32, "2009-12-01", 33, "2008-06-01", TODAY)), "ongoing")
    eq("a work not marked ended is not judged this way",
       ended(args=("ongoing", True, 28, "2009-12-01", 33, "2008-06-01", TODAY)), "ongoing")
    eq("... nor a work with no status", ended(args=(None, True, 28, "2009-12-01", 33, "2008-06-01", TODAY)), None)
    eq("a sibling line in the same language and medium may hold the rest: left alone", ended(sibling=True), "ongoing")
    eq("a list with a hole in its numbering is no measure of where the edition stands: left alone", ended(holes=True), "ongoing")
    eq("a line of thick books collects several volumes in one: left alone", ended(thick=True), "ongoing")
    eq("neither guard touches the first way (the original kept going)",
       (line_status("ended", True, 23, "2011-08-02", 77, "2019-08-02", TODAY, first_dated="2007-07-03", sibling=True),
        line_status("ended", True, 23, "2011-08-02", 77, "2019-08-02", TODAY, first_dated="2007-07-03", thick=True),
        line_status("ended", True, 23, "2011-08-02", 77, "2019-08-02", TODAY, first_dated="2007-07-03", kept_up=False),
        line_status("ended", True, 23, "2011-08-02", 77, "2019-08-02", TODAY, first_dated="2007-07-03", holes=True)),
       ("stalled", "stalled", "stalled", "stalled"))
    eq("the lists the second way reads: the English ones", KEPT_UP_MARKETS, ("EN",))
    eq("reached is completed, whenever it began", ended(args=("ended", True, 33, "2009-12-01", 33, "2008-06-01", TODAY)), "completed")

    # a whole run: the numbered volumes are 1 .. top, each once or more (the second way's guard against a hole)
    eq("1 to 5 is a whole run", has_holes([1, 2, 3, 4, 5]), False)
    eq("order and repeats do not matter", has_holes([3, 1, 2, 2]), False)
    eq("a combined book takes one number of its two: 9 then 11", has_holes([1, 2, 3, 4, 5, 6, 7, 8, 9, 11]), True)
    eq("a list that starts at 2 has a hole", has_holes([2, 3, 4]), True)
    eq("a volume 0 beside a whole run is no hole", has_holes([0, 1, 2, 3]), False)
    eq("... and does not fill the hole at 1", has_holes([0, 2, 3]), True)
    eq("a number listed twice does not fill a hole either", has_holes([1, 2, 2, 4]), True)
    eq("no numbered volume, no hole to speak of", has_holes([]), False)

    # thick books: three or more known page counts with a median of 320 or more (the second way's guard)
    eq("three thick books", thick_books([400, 400, 400]), True)
    eq("two known counts say nothing", thick_books([400, 400]), False)
    eq("unknown counts are not counted", thick_books([400, None, 400, None]), False)
    eq("... and do not pull the median down", thick_books([None, 0, 400, 400, 400]), True)
    eq("the median, not the mean: one double volume among thin books", thick_books([190, 190, 800]), False)
    eq("... and two thick books among three", thick_books([190, 400, 400]), True)
    eq("319 pages is not thick, 320 is", (thick_books([319] * 3), thick_books([320] * 3)), (False, True))
    eq("no volumes at all", thick_books([]), False)

    # rule 3 -- shipped within 24 months
    eq("recent = ongoing regardless of work status", line_status(None, True, 3, "2025-11-01", None, None, TODAY), "ongoing")

    # rule 4 -- caught up and quiet
    eq("finished arc, both quiet", line_status("ongoing", False, 6, "2015-06-01", 6, "2014-12-01", TODAY), "completed")
    eq("finished arc, origin undated", line_status("ongoing", False, 6, "2015-06-01", 6, None, TODAY), "completed")
    eq("main line on hiatus", line_status("ongoing", True, 28, "2023-06-01", 28, "2023-01-01", TODAY), "ongoing")
    eq("caught up, origin still shipping", line_status("ongoing", False, 6, "2023-06-01", 6, "2026-06-01", TODAY), "ongoing")

    # rule 5 -- nothing decides
    eq("no work status, no dates", line_status(None, True, 3, None, None, None, TODAY), None)
    eq("no work status, quiet, behind by one", line_status(None, True, 3, "2020-01-01", 4, "2021-01-01", TODAY), None)
    eq("no volumes at all", line_status("ongoing", True, None, None, 10, "2026-01-01", TODAY), "ongoing")
    eq("a year-only date is unknown, not a crash", line_status("ongoing", True, 3, "2019", 10, "2026", TODAY), "ongoing")
    eq("exactly two behind can stall", line_status("ongoing", True, 10, "2019-03-05", 12, "2026-01-01", TODAY), "stalled")

    # goes_on (2026-12-09) -- the edition is known to have gone on past the line's last listed volume: a sibling
    # line carries its numbering on, or the national library holds a later volume of its set. Then the line's
    # list is behind its edition, and neither way calls it stalled; nothing else changes
    eq("the first way: an edition that went on is not stalled",
       line_status("ongoing", True, 12, "2019-03-05", 30, "2026-05-01", TODAY, goes_on=True), "ongoing")
    eq("... of a work that has ended as well (never 'completed' on that word alone)",
       line_status("ended", True, 23, "2011-08-02", 77, "2019-08-02", TODAY, goes_on=True), "ongoing")
    eq("... and an arc line", line_status("ongoing", False, 2, "2018-01-01", 6, "2020-01-01", TODAY, goes_on=True), "ongoing")
    eq("the second way: an edition that went on is not stalled", ended(goes_on=True), "ongoing")
    eq("unless told, a line is judged as before",
       (line_status("ongoing", True, 12, "2019-03-05", 30, "2026-05-01", TODAY, goes_on=False), ended(goes_on=False)),
       ("stalled", "stalled"))
    eq("a work with no status and an edition that went on: nothing to say",
       line_status(None, True, 12, "2019-03-05", 30, "2026-05-01", TODAY, goes_on=True), None)
    eq("it takes nothing from a completed line",
       line_status("ended", True, 34, "2021-10-19", 34, "2021-04-09", TODAY, goes_on=True), "completed")
    eq("... nor from a finished arc",
       line_status("ongoing", False, 6, "2018-01-01", 6, "2018-06-01", TODAY, goes_on=True), "completed")
    eq("... nor from a line still shipping",
       line_status("ongoing", True, 12, "2026-03-05", 20, "2026-06-01", TODAY, goes_on=True), "ongoing")

    # held_extent: how far the edition goes by what the national library holds of the set the line's own volumes
    # belong to, as (number, year) pairs -> (its highest volume, the end of its latest year), or None when the
    # library holds nothing past the list. The stalled tests are then asked of the edition that far
    # ---- two lines as parts of one edition: not when they name different publishers (2026-12-09) ----
    for a, b in (("TOKYOPOP GmbH", "Tokyopop"), ("Carlsen Manga!", "Carlsen Verlag GmbH"), ("Egmont-Verl.-Ges.", "Egmont Manga"),
                 ("Heyne, W", "Heyne"), ("Kodansha USA", "Kodansha Comics"), ("Glénat (tomes 1 à 6)", "Glénat Manga"),
                 ("  Viz Media", "VIZ Media (Shojo Beat)")):
        eq("house: one publisher under two spellings (%s / %s)" % (a, b), (house(a) == house(b), bool(house(a))), (True, True))
    for a, b in (("HAYABUSA", "Carlsen"), ("Del Rey Manga", "Kodansha USA"), ("Kana", "Kazé")):
        eq("house: two publishers (%s / %s)" % (a, b), house(a) == house(b), False)
    eq("house: no name is no house", (house(None), house(""), house("  "), house("!")), (None, None, None, None))
    eq("one edition: the same house; a line whose publisher is not known could be either's (it is not told apart)",
       (one_edition("carlsen", "carlsen"), one_edition(None, "carlsen"), one_edition("carlsen", None), one_edition(None, None)),
       (True, True, True, True))
    eq("one edition: not two lines that name different houses", one_edition("hayabusa", "carlsen"), False)
    eq("held: a volume past the line's last listed one: the edition goes that far, to the end of that year",
       held_extent([(1, "2005"), (4, "2009")], 3, "2007-06-15"), (4, "2009-12"))
    eq("held: the highest volume and the latest year, whichever volume each is on",
       held_extent([(4, "2010"), (5, "2009")], 3, "2007-06-15"), (5, "2010-12"))
    eq("held: nothing past it", held_extent([(1, "2005"), (2, "2006"), (3, "2007")], 3, "2007-06-15"), None)
    eq("held: a later number from before the line's last listed year is another run of the set",
       held_extent([(4, "2001")], 3, "2007-06-15"), None)
    eq("held: ... from that very year counts", held_extent([(4, "2007")], 3, "2007-06"), (4, "2007-12"))
    eq("held: a later volume the library gives no year for is not read (a record made ahead of a book)",
       held_extent([(4, None)], 3, "2007-06-15"), None)
    eq("held: ... beside dated ones, only the dated ones are", held_extent([(4, "2009"), (6, None)], 3, "2007-06-15"), (4, "2009-12"))
    eq("held: no answer from the library", held_extent(None, 3, "2007-06-15"), None)
    eq("held: an empty set", held_extent([], 3, "2007-06-15"), None)
    eq("held: a line with no numbered volume has nothing to be past", held_extent([(4, "2009")], None, "2007-06-15"), None)
    eq("held: a line with no dated volume has no year to compare", held_extent([(4, "2009")], 3, None), None)
    # ... and what the rule makes of an edition read that far (extent): a line its list calls stalled stays so only
    # if the edition as held is stalled too. Both ways are asked of it, the second whatever the language: the
    # library has said how far the edition goes, which is all the kept-up lists stand for. The list's own numbers
    # decide everything else, so the library never makes a line `completed`, and never stalls one the list did not
    still = lambda vols, **kw: line_status("ongoing", True, 12, "2019-03-05", 30, "2026-05-01", TODAY,
                                           extent=held_extent(vols, 12, "2019-03-05"), **kw)
    eq("extent: nothing later held: stalled as the list says", still([(12, "2019")]), "stalled")
    eq("extent: a volume held from last year: not stalled", still([(13, "2025")]), "ongoing")
    eq("extent: two more volumes held, the last years ago, the original still going: stalled all the same",
       still([(13, "2019"), (14, "2020")]), "stalled")
    eq("extent: held up to one short of the original: not stalled", still([(29, "2020")]), "ongoing")
    eq("extent: a sibling line carrying the numbers on is enough, whatever the library holds",
       still([(13, "2019")], goes_on=True), "ongoing")
    eq("extent: never stalls a line its list does not (an undated list is not stalled; the extent alone would be)",
       line_status("ongoing", True, 12, None, 30, "2026-05-01", TODAY, extent=(13, "2015-12")), "ongoing")
    # an original that ended: 12 volumes, the last 2020-07. The list has 2 (the second 2020-06); a French line
    ended = lambda extent, **kw: line_status("ended", True, 2, "2020-06-04", 12, "2020-07-03", TODAY, first_dated="2020-03-05",
                                             origin_run_end="2020-07-03", extent=extent, **kw)
    eq("extent, ended work: by its list, stalled (the original went on after volume 2)", ended(None), "stalled")
    eq("extent, ended work: one more volume, from the original's last year, and nothing since: the year cannot say the "
       "original went on after it (the first way), the second way says the edition stopped short", ended((3, "2020-12")),
       "stalled")
    eq("extent, ended work: ... its last held volume past the second way's 36 months", ended((3, "2022-12")), "stalled")
    eq("extent, ended work: ... within them: not stalled", ended((3, "2023-12")), "ongoing")
    eq("extent, ended work: held to the original's last volume: not stalled, and not `completed` on the library's word",
       ended((12, "2020-12")), "ongoing")
    eq("extent, ended work: the second way keeps its guards there: a sibling line (the rest may be on it)",
       ended((3, "2020-12"), sibling=True), "ongoing")
    eq("extent, ended work: ... thick books (6 may be all 12)", ended((6, "2020-12"), thick=True), "ongoing")
    eq("extent, ended work: ... a hole in the list's numbers", ended((3, "2020-12"), holes=True), "ongoing")
    # ... an edition begun after the original's last numbered volume (2020-07; a fan book followed in 2022, which is
    # what the first way reads the original's last date from): stalled by its list, not judged as held
    late = lambda extent: line_status("ended", True, 2, "2021-06-04", 12, "2022-01-10", TODAY, first_dated="2021-03-05",
                                      origin_run_end="2020-07-03", extent=extent)
    eq("extent, ended work: ... an edition begun after the original's last numbered volume",
       (late(None), late((3, "2022-12"))), ("stalled", "ongoing"))

    if FAILS:
        print("FAILED: " + ", ".join(FAILS))
        sys.exit(1)
    print("line_status ok")


if __name__ == "__main__":
    run()
