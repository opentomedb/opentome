"""Per-line status for a LICENSED release line (spec 2026-09-21, D2).

A work's status (ended | ongoing, from its Wikipedia infobox) says nothing about an
English or French edition: a licence can stop at 23 of 77 while the original finished.
This rule reads the line's own dates against its original-market counterpart's.

    completed  work ended and the line reached the origin's top volume (today's rule),
               or a finished arc: caught up, and neither market shipped in 24 months
    stalled    at least two volumes behind, nothing shipped in 24 months, origin kept going;
               or (2026-12-08) the work has ended, the line began while the origin was still coming
               out, and nothing has shipped in 36 months -- a licence that outlived the original
               and stopped short of it. Only for a line whose volume list is kept up (kept_up:
               KEPT_UP_MARKETS, the English lists). Known false positive, no signal tells it apart:
               an edition complete in fewer books than the original with no gap in its numbers and
               no word for it in its name (36 books for 38 volumes) reads like one dropped two short
               Neither way when the edition is known to have gone on past the line's last listed volume
               (goes_on, 2026-12-09): then the list is behind its edition, which is not the edition stopping.
               Two things say so. A sibling line of the same work, market and medium starts at the very
               next number: the catalogue lists the edition in parts (seasons, arcs, "volumes 31 to 37"),
               and a part is "behind" the original's whole run by construction -- unless the two lines
               name different publishers (house, one_edition): then another edition picked the title up
               where this one stopped, and this one did stop. Or the national library
               holds later volumes of the set the line's own volumes belong to (French lines,
               tier1/bnf_held.py), and the edition read as far as those go (extent, from held_extent) is
               not stalled either: both ways are asked of it, the second whatever the language, because
               the library has said how far the edition goes -- which is all a kept-up list stands for.
               One that went on and stopped again stays stalled. A line not stalled reads as the steps
               below say, on the list's own numbers: nothing is called `completed` on the library's
               word, and nothing is stalled that the list does not stall
    ongoing    shipped within 24 months, or a main line on hiatus / one volume behind
    None       nothing to decide from

`cancelled` is deliberately not derived: it needs a fact (a publisher statement), which
is the corrections path. Origin-market lines never come here -- they keep the work's status.
"""
import datetime, re

STALLED_MONTHS = 24     # spec §6 decision 1
STALLED_BEHIND = 2      # volumes
# The second way to stall waits longer: once the original has ended nothing new arrives to show the licence is
# behind, and a list that is merely not kept up looks the same for a while (seven French editions last dated in
# 2024 sat between 24 and 36 months on 2026-12-08). "A wrong 'stalled' is worse than a late one" (spec §6).
ENDED_MONTHS = 36
THICK_PAGES = 320       # median page count from which a line's books are taken to collect several volumes
THICK_KNOWN = 3         # known page counts needed to say so
# The second way reads "the list has no later volume" as "the edition stopped", which is only as true as the list is
# kept up. Measured 2026-12-08 on the 33 editions it would have marked, each one checked. Of the 17 English ones,
# 15 are licences that were dropped; one was a defect of the Japanese line (a German table's light-novel rows
# filed as manga, fixed in tier0/de_tables.py) and one is complete in combined books (has_holes below). Of the 16
# French ones, the French national library holds later volumes for 12: the edition went on to its end and the
# article's list is behind (Shine: 17 of 22 listed, 22 published; Coq de combat: 32 of 34 listed, 34 published).
# German lines had no candidate. So only an English list is read this way, until a library can say whether a
# later volume exists.
KEPT_UP_MARKETS = ("EN",)


def has_holes(numbers):
    """True when a line's whole-numbered volumes are not every number from 1 to its top. The second way to stall
    measures an edition by its top NUMBER, which says where the edition stands only when its books are the
    original's volumes one for one. A hole says they are not: a combined book takes one number of the two or three
    it holds (Maga-Tsuki in English is listed 1-9 and 11, and that 11 is the book '11-13': the edition is whole,
    2026-12-08), or a row is missing from the list."""
    ints = {n for n in numbers if n >= 1}
    return bool(ints) and len(ints) < max(ints)


def thick_books(page_counts):
    """True when a line's books are thick enough to hold several volumes each: at least three known page counts
    with a median of 320 or more (the figure collects_by_count uses when it has nothing to compare with). Measured
    on the candidates of the second way to stall (2026-12-08, when only French volumes carried counts, the national
    library's): editions that ran beside their original have medians of 120 to 279, the collected editions that
    began after it ended 275 to 432."""
    known = sorted(p for p in page_counts if p)
    return len(known) >= THICK_KNOWN and known[len(known) // 2] >= THICK_PAGES


def house(publisher):
    """A publisher's house: the first word of its name, folded -- one publisher under the several spellings the
    sources give it ('TOKYOPOP GmbH' / 'Tokyopop', 'Carlsen Manga!' / 'Carlsen Verlag GmbH', 'Egmont-Verl.-Ges.' /
    'Egmont Manga', 'Heyne, W' / 'Heyne'). Measured 2026-12-09 on 11,883 lines with a publisher: 108 first words
    stand for more than one spelling, and a handful of them for more than one publisher, because the first word
    is no name ('Éditions Mahô' / 'Éditions IMHO', 'Manga Cult' / 'Manga JAM Session'). A publisher renamed
    mid-series ('KAZÉ' / 'Crunchyroll') is two houses here. None: no name."""
    words = re.findall(r"\w+", (publisher or "").casefold())
    return words[0] if words else None


def one_edition(a, b):
    """Can two lines of one work, market and medium be parts of one edition, by their houses? Not when they name
    different ones. A line that names no publisher is not told apart from either (most French lines name none)."""
    return not a or not b or a == b


def held_extent(held, max_vol, last_dated):
    """How far an edition goes by what the national library holds of it -> (its highest volume, the end of its
    latest year as 'YYYY-12'), or None when the library holds nothing past the line's last listed volume (or was
    not asked, or did not answer). held: the numbered volumes of the set the line's own volumes belong to, as
    (number, year) pairs (tier1/bnf_held.py). A volume counts when it is numbered past the line's last listed
    one and carries a year no earlier than the year of the line's last dated volume: a set can hold an older run
    under the same numbers, and a record with no year may have been made ahead of a book that never came. The
    set is the library's own link between its records, so a later volume of it is a later volume of this
    edition whatever its number -- no title is compared. The library dates by the year only; the end of the
    year is the latest the volume can be, which makes the edition as recent as it can be.

    line_status asks the stalled tests again of the edition read this far (its `extent`): one still two or more
    behind with nothing in two years even so -- while the original kept going, or three years after it ended --
    stays stalled: it went on and stopped again. Any other is not stalled, and reads as the list alone says
    otherwise: the library never makes a line `completed`, and never stalls one the list did not."""
    if not held or max_vol is None or not last_dated:
        return None
    later = [(n, str(year)) for n, year in held if n > max_vol and year and str(year) >= last_dated[:4]]
    if not later:
        return None
    return max(n for n, _ in later), max(y for _, y in later) + "-12"


def months_before(date_str, today, months):
    """True when date_str (YYYY-MM-DD or YYYY-MM) is more than `months` whole months before today."""
    y, m = int(date_str[:4]), int(date_str[5:7])
    return (today.year - y) * 12 + (today.month - m) > months


def line_status(work_status, is_named, max_vol, last_dated, origin_max, origin_last_dated, today,
                months=STALLED_MONTHS, behind=STALLED_BEHIND, first_dated=None, sibling=False, thick=False,
                kept_up=False, holes=False, origin_run_end=None, goes_on=False, extent=None):
    # extent: how far the edition goes past its list by what the national library holds, as (highest volume,
    # 'YYYY-12') from held_extent. A line its list calls stalled stays so only if the edition read that far is
    # stalled too, by either way (kept_up: the library has said where the edition stands). Nothing else is read
    # from it: below, goes_on only takes `stalled` away.
    if extent and not goes_on:
        goes_on = line_status(work_status, is_named, extent[0], extent[1], origin_max, origin_last_dated, today,
                              months=months, behind=behind, first_dated=first_dated, sibling=sibling, thick=thick,
                              kept_up=True, holes=holes, origin_run_end=origin_run_end) != "stalled"
    # Only YYYY-MM or YYYY-MM-DD strings reach here (the exporter filters precision); a
    # shorter value is treated as unknown rather than crashing the export on one bad row.
    last_dated = last_dated if last_dated and len(last_dated) >= 7 else None
    origin_last_dated = origin_last_dated if origin_last_dated and len(origin_last_dated) >= 7 else None
    quiet = last_dated is None or months_before(last_dated, today, months)
    origin_quiet = origin_last_dated is None or months_before(origin_last_dated, today, months)
    known = origin_max is not None and max_vol is not None
    reached = known and max_vol >= origin_max
    gap = (origin_max - max_vol) if known else None

    # 1. today's rule: the work is over and the licence covered it (or no origin to compare)
    if work_status == "ended" and (reached or origin_max is None):
        return "completed"
    # 2. stalled: well behind, dead for 24 months, while the origin kept publishing -- unless the edition is
    #    known to have gone on past the list (goes_on, above)
    if (not goes_on and gap is not None and gap >= behind and last_dated and quiet
            and (origin_last_dated is None or origin_last_dated[:7] > last_dated[:7])):
        return "stalled"
    # 2b. stalled: well behind a work that has ended, dead for 36 months, and the line had begun while the origin
    #     was still coming out. A line that began AFTER the origin ended is left alone: that group holds every
    #     complete edition in another format whose books list no contents (2-in-1 hardcovers at 9 of 17, a deluxe
    #     edition at 15 of 23) next to the licences dropped early, and no count tells them apart. So is a line with
    #     a sibling in the same language and medium (the rest of the run may be there), a line of thick books
    #     (by its page counts, or flagged an omnibus by its name or format: the caller's `thick`), a line whose
    #     numbering has a hole (has_holes), and a line whose list may be behind the edition (KEPT_UP_MARKETS above).
    #     "Began" and "ended" are read on the NUMBERED volumes (first_dated: the line's first; origin_run_end: the
    #     origin's last). A fan book years after the last volume, or a preview before the first, is no part of
    #     the run: counted, a complete re-edition that began after volume 17 reads as begun while the original
    #     was still coming out (the origin's any-volume last date, origin_last_dated, stays the first way's).
    first_dated = first_dated if first_dated and len(first_dated) >= 7 else None
    origin_run_end = origin_run_end if origin_run_end and len(origin_run_end) >= 7 else None
    if (work_status == "ended" and gap is not None and gap >= behind and last_dated
            and months_before(last_dated, today, ENDED_MONTHS)
            and first_dated and origin_run_end and first_dated[:7] <= origin_run_end[:7]
            and kept_up and not sibling and not thick and not holes and not goes_on):
        return "stalled"
    # 3. still shipping
    if not quiet:
        return "ongoing"
    # 4. caught up and quiet on both sides: a finished arc / spin-off. A main line is the
    #    work's own run, so its status (hiatus is still ongoing) decides below.
    if reached and last_dated and origin_quiet and not is_named:
        return "completed"
    # 5. behind by less than `behind`, or on hiatus: the work's word, mapped to a line
    if work_status in ("ongoing", "ended"):
        return "ongoing"
    return None
