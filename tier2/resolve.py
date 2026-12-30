"""Resolve competing claims into one value per field, with a confidence.

This is the feature that distinguishes the catalogue from a scrape. A consumer
(Mangarr, Kavita) must be able to auto-accept above a threshold and queue the
rest -- which is the direct fix for the silent-wrong-match class of bug.

The calibration rule is EMPIRICAL, from tier-1 cross-verification (docs/):
49 of 50 cross-source date disagreements were exact multiples of 7 days, 45 in
the same direction. Those are two sources answering different questions
(publication date vs retail on-sale date), not one being wrong. A magnitude
bound is required though: two different *editions* both shipping on a Tuesday
also differ by a multiple of 7, so large week-multiples mean wrong edition or
wrong release line, not date semantics.
"""
import re, sqlite3, sys
from datetime import date, timedelta

import os


def _build(name):
    """Default build-output path. Never /tmp: macOS cleaned it and destroyed a
    fully-built catalogue. Outputs belong beside the cache, inside the repo."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    d = os.path.join(root, "build")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, name)


# who to believe when sources genuinely conflict
# A release list (lnrelease: the publisher's own page as the list read it, tier0/release_lists.py) ranks below every
# article and library -- its day is never claimed against an article's or a correction's, so the rank only settles
# it against a source that comes later -- and above the sources nobody ranked (Open Library: rank 99).
PRECEDENCE = ["override", "publisher", "dnb", "bnf", "loc", "openbd", "wikipedia", "lnrelease", "mangarelease",
              "prh", "madb", "gbooks"]
# the libraries whose bare year never beats a finer date it disagrees with (the date branch below)
LIBRARY_YEAR_SOURCES = ("dnb", "loc", "bnf")
RANK = {s: i for i, s in enumerate(PRECEDENCE)}
DISTRIBUTOR = "prh"                 # Penguin Random House's title data service (stage 3g)
LIST_SOURCES = ("lnrelease", "mangarelease", DISTRIBUTOR)       # stage 3g: the publisher's day, by a list or the service

SEMANTIC_MAX_DAYS = 42          # 6 weeks; beyond this a week-multiple is an edition gap
MINOR_MAX_DAYS    = 7           # sub-week disagreement: near-agreement we cannot explain


def _d(s):
    try:
        y, m, dd = (int(x) for x in s.split("-")[:3])
        return date(y, m, dd)
    except Exception:
        return None


def _compatible(values):
    """Do these dates agree at the coarsest precision present?

    openBD returns year-month ('2010-03'); Wikipedia returns day
    ('2010-03-17'). Those AGREE -- one is simply less precise. Treating them
    as a conflict would manufacture disagreement out of precision.
    """
    prefixes = {len(v) for v in values}
    n = min(prefixes)
    return len({v[:n] for v in values}) == 1


def classify_dates(values):
    """-> (basis, confidence) for a set of differing date strings."""
    if _compatible(values):
        return "agreed_coarse", 0.90
    ds = [x for x in (_d(v) for v in values) if x]
    if len(ds) < 2:
        return "conflict", 0.50      # a day against a month or year that disagrees at the coarser precision
                                     # (labelled single_source until the corrections round: it never was one)
    offs = {abs((a - b).days) for a in ds for b in ds if a != b}
    if not offs:
        return "agreed", 0.97
    week = all(o % 7 == 0 for o in offs)
    big = max(offs)
    if week and big <= SEMANTIC_MAX_DAYS:
        # different milestone (publication vs on-sale) -- both are right
        return "semantic_variance", 0.88
    if week:
        # week-aligned but far apart: different edition / wrong release line
        return "escalated", 0.40
    if big <= MINOR_MAX_DAYS:
        # Sub-week gap that is NOT a week multiple. The week-multiple rule
        # encodes US Tuesday street dates; markets without that weekly grid
        # (France notably) produce 1-6 day gaps instead -- 46% of all French
        # conflicts. Calling those "conflict" blames the data for the rule not
        # fitting; calling them "semantic_variance" claims an explanation we do
        # not have. They are near-agreement of unknown cause, and get their own
        # honest label and a middling confidence.
        return "minor_variance", 0.65
    return "conflict", 0.30


DATE_VALUE = re.compile(r"\d{4}(-\d{2}(-\d{2})?)?")


def dated_by_now(val, projected, today=None):
    """Is a resolved release_date value a real date by now (F6, 2026-10-01)? A well-formed YYYY[-MM[-DD]] that is on or
    before today at its own precision; a bare year counts when it is before this year, or this year and the
    volume's projected month (`projected`, 'YYYY-MM') is already past -- a current-year bare year says nothing
    about a month still to come. export/test_artifact.py PROJECTED_OUTRANKED mirrors this in SQL."""
    today = today or date.today().isoformat()
    if not val or not DATE_VALUE.fullmatch(val):
        return False
    if len(val) == 4:
        return val < today[:4] or (val == today[:4] and (projected or "") <= today[:7])
    return val <= today[:len(val)]


def _reissue(day, others):
    """Is a distributor's day for a released book a reissue's, or the day it took the title over: a year or more after
    another source's date (A Certain Scientific Railgun vol 5: 2023-07-25, out since 2012)?"""
    d = _d(day)
    if not d or d > date.today():
        return False
    ends = [_d(v + {4: "-12-31", 7: "-28", 10: ""}.get(len(v), "")) for v in others]
    return any(e and (d - e).days >= 365 for e in ends)


def heard(claims):
    """The release-date claims the date rules weigh. Where a release list names the publisher's own day, a source that
    ranks below the list (Open Library: a store's pre-order month, an earlier plan) and disagrees with it is set
    aside: otherwise its month or its earlier day would win by a rule made for equals (pick_date coarse_outranks,
    first_printing). Where two sources of the stage disagree the higher-ranked one's day is the list's day. The
    distributor's own day is set aside where it is a reissue's (_reissue).
    docs/release-lists-design.md §4, §9."""
    claims = [cl for cl in claims if cl[1] != DISTRIBUTOR
              or not _reissue(cl[0], [v for v, s, _ in claims if s != DISTRIBUTOR])]
    floor = min((RANK[s] for _, s, _ in claims if s in LIST_SOURCES), default=None)
    if floor is None:
        return claims
    said = [v for v, s, _ in claims if RANK.get(s) == floor]
    return [cl for cl in claims if RANK.get(cl[1], 99) <= floor or any(_compatible([cl[0], v]) for v in said)]


def apply_resolved_dates(db):
    """A projected date never outranks a real one (the KR/CN lift, 2026-10-01): a volume born with a planned month
    (release_date_type 'projected': an announced LoC / BnF / DNB record) that has a resolved release_date takes it,
    with its own precision, as 'published' -- but only a PLAUSIBLE one: on or before today at its own precision and
    within one year of the projected month's year (Open Library imports retailer pre-order dates, and a wrong
    edition's date must not become a published date; such a volume stays projected and the audit rule
    "projected volumes that also have a release_date claim" flags a past one). Reads `resolution`, so it is
    idempotent and can run again after stage 7b moves claim / resolution rows between volume ids
    (tier2/resolve.py --dates).
    A planned month whose resolution is the day a release list read on the publisher's page takes that day at once,
    ahead of time as it is: it is the publisher's schedule, finer than the library's -- within a year of the
    planned one, beyond which it is another printing's. -> volumes converted."""
    today, n = date.today().isoformat(), 0
    n += db.execute("""UPDATE volume SET release_date_precision='day', release_date_type='on_sale', release_date=(
                           SELECT r.value FROM resolution r WHERE r.entity='volume' AND r.entity_id=volume.id AND r.field='release_date')
                       WHERE release_date_type='projected' AND EXISTS (
                           SELECT 1 FROM resolution r JOIN claim c ON c.entity='volume' AND c.entity_id=r.entity_id
                                AND c.field='release_date' AND c.value=r.value
                           WHERE r.entity='volume' AND r.entity_id=volume.id AND r.field='release_date'
                             AND length(r.value)=10 AND c.source IN (%s)
                             AND abs(CAST(substr(r.value,1,4) AS INTEGER) - CAST(substr(volume.release_date,1,4) AS INTEGER)) <= 1)""" % ",".join("?" * len(LIST_SOURCES)),
                    LIST_SOURCES).rowcount
    rows = db.execute("""SELECT r.entity_id, r.value, v.release_date FROM resolution r JOIN volume v ON v.id=r.entity_id
                         WHERE r.entity='volume' AND r.field='release_date' AND v.release_date_type='projected'
                           AND v.release_date IS NOT NULL""").fetchall()
    for vid, val, proj in rows:
        if not dated_by_now(val, proj, today) or abs(int(val[:4]) - int(proj[:4])) > 1:
            continue
        n += db.execute("""UPDATE volume SET release_date=?, release_date_precision=?, release_date_type='published'
                           WHERE id=? AND release_date_type='projected'""",
                        (val, {4: "year", 7: "month", 10: "day"}[len(val)], vid)).rowcount
    return n


# The corrections round (2026-11-23). Among claims of one source rank the value more claims carry wins (two
# articles against one), then the article the volume's own market reads best: measured on 1,702 Japanese volumes
# where the English and French articles disagreed and openBD held the month, the English article agreed with openBD
# 1,138 times, the French 563. A day date that no coarse month backs while a month claim of another source sits
# MONTH_GAP months or more away is the typo (Mr. Tonegawa vol 5: "June 6, 2016" against openBD's 2017-06), so the
# month wins; a day an adjacent month disagrees with keeps winning (a late-June release catalogued under July).
VIA_ORDER = {"en": 0, "ja": 1, "fr": 2, "de": 3, "": 4}
MONTH_GAP = 2


def _months(v):
    return int(v[:4]) * 12 + int(v[5:7])


def pick(claims):
    """The winning (value, source, via): source precedence, then the value more claims of that rank carry, then
    the article order, then the source name (deterministic)."""
    best_rank = min(RANK.get(s, 99) for _, s, _ in claims)
    top = [cl for cl in claims if RANK.get(cl[1], 99) == best_rank]
    count = {}
    for v, _, _ in top:
        count[v] = count.get(v, 0) + 1
    return min(top, key=lambda cl: (-count[cl[0]], VIA_ORDER.get(cl[2], 9), cl[1]))


def _days_months(claims):
    """(the day claims, the month claims of sources that gave no day)."""
    days = [cl for cl in claims if len(cl[0]) == 10]
    day_sources = {cl[1] for cl in days}
    return days, [cl for cl in claims if len(cl[0]) == 7 and cl[1] not in day_sources]


def _next_to(day, months):
    return min(abs(_months(day[0]) - _months(m[0])) for m in months) < MONTH_GAP


def line_order(c, vid, picked, claims, dated):
    """adjacent_month set a day aside because it is months from the library month. The line's own order can refute
    that: the day next to the month is earlier than the day-dated volume before it or later than the one after,
    and a set-aside day is not -> that claim, else None. Peace Maker Kurogane vol 4 (2026-12-07): openBD dates the
    ISBN 2003-03 and the French article says 2003-02-02, both a year early -- volume 3 is 2003-07-10, volume 5
    2005-03-10, the English article's 2004-02-10 sits between them and the national library's record says 2004.3.
    dated: {volume id: resolved release date}. Whole-numbered volumes from 1 up only; a month-dated neighbour is
    passed over and a January 1 beside a day is compared by its year (_line_days, _earlier)."""
    days, months = _days_months(claims)
    aside = [d for d in days if not _next_to(d, months)]
    refuted = _out_of_order(c, vid, dated)
    if not aside or not refuted:
        return None
    fits = [d for d in aside if not refuted(d[0])]
    return pick(fits) if refuted(picked) and fits else None


def _earlier(a, b):
    """Day a is before day b. A day ending in -01-01 is a bare year typed as a day (write_back publishes it as a
    year): beside one, only the years are compared."""
    if a.endswith("-01-01") or b.endswith("-01-01"):
        return a[:4] < b[:4]
    return a < b


def _line_days(c, vid, dated):
    """-> (the volume's number, [(number, day)] of the line's other whole-numbered volumes with a resolved day, by
    number), or None for a special and for volume 0. A volume 0 is a prequel as often as a first volume (26 lines
    date theirs after volume 1, 2026-12-07): it takes no part in the order, judged or as a neighbour. A
    month-dated volume is passed over. dated: {volume id: resolved release date}."""
    row = c.execute("SELECT release_line_id, number FROM volume WHERE id=?", (vid,)).fetchone()
    if not row or not str(row[1]).isdigit() or not int(row[1]):
        return None
    others = sorted((int(num), dated[oid])
                    for oid, num in c.execute("SELECT id, number FROM volume WHERE release_line_id=?", (row[0],)).fetchall()
                    if oid != vid and str(num).isdigit() and int(num) and len(dated.get(oid) or "") == 10)
    return int(row[1]), others


def _refuted_by(line):
    """-> a test of a day against the line: True when it is earlier than the day-dated volume before it or later
    than the one after (the same day fits: two volumes out together)."""
    n, others = line
    before = max((o for o in others if o[0] < n), default=None)
    after = min((o for o in others if o[0] > n), default=None)
    return lambda d: bool((before and _earlier(d, before[1])) or (after and _earlier(after[1], d)))


def _out_of_order(c, vid, dated):
    """-> _refuted_by for a whole-numbered volume of the line, None for a special or volume 0."""
    line = _line_days(c, vid, dated)
    return _refuted_by(line) if line else None


# Both are an article's row: `publisher` is the day an article typed with a citation to the publisher's page
# (schema/load.py) -- nobody fetched the publisher.
ARTICLE_SOURCES = ("wikipedia", "publisher")


def article_order(c, vid, picked, claims, dated):
    """Two articles give one volume different days and the pick is the one the line's own order refutes (earlier
    than the day-dated volume before it, or later than the one after) while another article's day is not ->
    that claim, else None. Touring After the Apocalypse vol 10 (2026-12-07): the English article says 2026-01-27,
    five months before volume 9, the French one 2027-01-27. Whatever rule made the pick: a 'first printing'
    years before its neighbours, a day a library month backs (the library's record is another book's). A
    library's own day is no candidate -- only another article's row. Only when nothing speaks against it:
    - the line's other volumes are in order. A line with another pair out of order is no witness: the English
      Finder and the 1993 English Ranma 1/2 carry a later edition's days on most volumes, and volume 3 / volume 5
      had the day of its own ISBN (Open Library) -- the only right one, and the one this rule took away;
    - the other article's day is carried by as many claims as the pick: the order settles a draw between two
      articles, it does not overrule two that agree.
    Measured that day: 12 volumes change; the branch review read each against its claims and its line."""
    line = _line_days(c, vid, dated) if len(picked) == 10 else None
    if not line or any(_earlier(b[1], a[1]) for a, b in zip(line[1], line[1][1:])):
        return None
    refuted = _refuted_by(line)
    if not refuted(picked):
        return None
    carried = lambda day: sum(1 for cl in claims if cl[0] == day)
    fits = [cl for cl in claims if len(cl[0]) == 10 and cl[1] in ARTICLE_SOURCES and cl[0] != picked
            and not refuted(cl[0]) and carried(cl[0]) >= carried(picked)]
    return pick(fits) if fits else None


def pick_date(claims):
    """-> (claim, rule): the day / month rules when both precisions are present from different sources --
    'month_backed' (the days disagree and a coarse month agrees with some: those win), 'coarse_outranks' (no day
    is backed and every coarse month is MONTH_GAP months or more away: the month wins), 'adjacent_month' (no day
    is backed but a month is next door to some: those days stand; resolve() then lets the line's order overrule it,
    line_order); rule None otherwise (the caller's rules)."""
    days, months = _days_months(claims)
    if days and months:
        backed = [d for d in days if any(d[0][:7] == m[0] for m in months)]
        if backed and len(backed) < len(days):
            return pick(backed), "month_backed"       # the days disagree; the month settles it
        if backed:
            return None, None                          # every day is backed: plain agreement (agreed_coarse)
        counts = {}
        for d in days:
            counts[d[0]] = counts.get(d[0], 0) + 1
        top = max(counts.values())
        if top >= 2:
            # two claims agree on the day: not a lone typo. The month is a reprint (Dragon Ball vol 1: three claims
            # on 1985-09-10 against openBD's 1992-11) or the colophon (Black Butler vol 1: two articles on
            # 2007-02-27 against 2007-03); falling through handed both to precedence, i.e. to openBD's month
            return pick([d for d in days if counts[d[0]] == top]), "day_majority"
        near = [d for d in days if _next_to(d, months)]
        if not near:
            return pick(months), "coarse_outranks"
        # a late-June release catalogued under July: the day stands. Only a day next to the month: a second day
        # months away is the typo the month refutes (Isekai Cheat Magician vol 3: the French article's 2014-09-29
        # beside openBD's 2014-10, the English article's 2014-04-29 used to win on article order; 12 volumes)
        return pick(near), "adjacent_month"
    if len(days) >= 2 and not months:
        # two day dates of different sources a year or more apart, week-aligned: an edition and its reissue
        # (Given vol 1: the list's 2026-11-10 against Open Library's 2020-02-11); the first printing is the date
        vals = sorted({d[0] for d in days})
        if len(vals) > 1 and len({d[1] for d in days}) > 1:
            first, last = _d(vals[0]), _d(vals[-1])
            if first and last and (last - first).days >= 365 and (last - first).days % 7 == 0:
                return pick([d for d in days if d[0] == vals[0]]), "first_printing"
    return None, None


def write_back(db):
    """Resolution -> the volume row, for release_date (with its precision) and isbn13: the export reads the row.
    Until the corrections round the row kept the FIRST article's value and the claim the last's (schema/load.py).
    A projected volume is apply_resolved_dates's (a planned month holds until a plausible real date resolves);
    clean's rules travel with the value (a Jan-1 day is a bare year; a date past two years out is no date; an
    ISBN is 13 digits or nothing). -> (dates written, ISBNs written)."""
    cutoff = (date.today() + timedelta(days=730)).isoformat()
    nd = ni = 0
    for vid, val, cur, prec, typ in db.execute("""SELECT r.entity_id, r.value, v.release_date, v.release_date_precision,
                                                        v.release_date_type FROM resolution r JOIN volume v ON v.id=r.entity_id
                                                 WHERE r.entity='volume' AND r.field='release_date'""").fetchall():
        if typ == "projected" or not DATE_VALUE.fullmatch(val):
            continue
        if cur and len(cur) > len(val) and cur.startswith(val):
            continue        # the row is finer and not contradicted (a LoC month converted to published): it stands
        new, p = val, {4: "year", 7: "month", 10: "day"}[len(val)]
        if len(val) == 10 and val.endswith("-01-01"):
            new, p = val[:4], "year"
        if new > cutoff:
            new, p = None, None
        if (new, p) != (cur, prec):
            db.execute("UPDATE volume SET release_date=?, release_date_precision=? WHERE id=?", (new, p, vid))
            nd += 1
    for vid, val, cur in db.execute("""SELECT r.entity_id, r.value, v.isbn13 FROM resolution r JOIN volume v ON v.id=r.entity_id
                                       WHERE r.entity='volume' AND r.field='isbn13'""").fetchall():
        digits = re.sub(r"[- ]", "", val or "")
        if len(digits) != 13 or not digits.isdigit() or digits == cur:
            continue
        db.execute("UPDATE volume SET isbn13=? WHERE id=?", (digits, vid))
        ni += 1
    return nd, ni


def resolve(db, verbose=False):
    c = db.cursor()
    c.execute("DELETE FROM resolution")
    rows = c.execute("""SELECT entity, entity_id, field, value, source, via
                        FROM claim ORDER BY entity, entity_id, field""").fetchall()
    groups = {}
    for e, eid, f, v, s, via in rows:
        groups.setdefault((e, eid, f), []).append((v, s, via))

    # manual overrides trump everything
    ov = {(e, eid, f): v for e, eid, f, v in
          c.execute("SELECT entity, entity_id, field, value FROM override")}
    # An ISBN a witness refuted for the row is another book's (`isbn_refuted`, '<isbn>|<reason>': the French
    # national library's record, tier1/bnf_witness.py; Japan's registry's, tier1/registry_witness.py). The registry
    # witness also says which OTHER ISBN the row's claims carry is the row's book by its record (`isbn_confirmed`,
    # '<isbn>[,<isbn>]'; its pass runs right before this one, every time: tier0/rebuild_all.sh stage 6a).
    # Where the value precedence picks is the refuted one and a confirmed one is on the row,
    # the confirmed one is resolved (basis `witness_confirmed`). In every other case nothing changes: the refuted
    # ISBN stays, and stage 6b holds it and says why (tier2/sanity.py rule D).
    # Measured on the first full build (2026-12-08): of 74 Japanese rows refuted, 12 carried another article's
    # ISBN and ended with none -- precedence took the refuted one and the hold emptied the row. The registry
    # confirms all 12. An ISBN nobody confirmed is not taken: another article disagreeing is not proof by itself.
    refuted, confirmed = {}, {}
    for vid, field, value in c.execute("""SELECT entity_id, field, value FROM claim WHERE entity='volume'
                                          AND field IN ('isbn_refuted', 'isbn_confirmed')"""):
        if field == "isbn_refuted":
            refuted.setdefault(vid, set()).add(value.partition("|")[0])
        else:
            confirmed.setdefault(vid, set()).update(i for i in value.split(",") if i)
    isbn_digits = lambda v: re.sub(r"[- ]", "", v or "")

    def label(cl):
        return cl[1] + ("@" + cl[2] if cl[2] else "")

    out, stats, adjacent, disputed = [], {}, [], []
    for (e, eid, f), claims in groups.items():
        if (e, eid, f) in ov:
            out.append((e, eid, f, ov[(e, eid, f)], 1.0, "manual_override", 1, 1, None))
            stats["manual_override"] = stats.get("manual_override", 0) + 1
            continue
        said = claims
        if e == "volume" and f == "release_date":
            claims = heard(claims)
        vals = {v for v, _, _ in claims}
        best = pick(claims)
        n_src = len({(s, via) for _, s, via in claims})
        if e == "volume" and f == "isbn13" and eid in refuted and isbn_digits(best[0]) in refuted[eid]:
            sure = [cl for cl in claims if isbn_digits(cl[0]) in confirmed.get(eid, ())]
            if sure:
                best = pick(sure)
                out.append((e, eid, f, best[0], 0.90, "witness_confirmed", sum(1 for v, _, _ in claims if v == best[0]),
                            n_src, " | ".join(f"{label(cl)}={cl[0]}" for cl in claims)))
                stats["witness_confirmed"] = stats.get("witness_confirmed", 0) + 1
                continue
        if len(vals) == 1:
            basis, conf = ("agreed", 0.97) if n_src > 1 else ("single_source", 0.70)
            n_agree = len(claims)
            note = None
        elif f.endswith("date") or f == "release_date":
            basis, conf = classify_dates(vals)
            ruled, rule = pick_date(claims)
            if rule:
                best = ruled
                basis, conf = rule, {"month_backed": 0.85, "coarse_outranks": 0.60, "adjacent_month": 0.55,
                                     "first_printing": 0.50, "day_majority": 0.80}[rule]
                if rule == "adjacent_month" and e == "volume" and f == "release_date":
                    adjacent.append((len(out), claims))
            elif basis == "agreed_coarse":
                # The sources AGREE; one is merely less precise. Publish the
                # most precise value, not the highest-ranked source's coarse
                # one: precedence used to hand out openBD's '2023-02' over a
                # corroborated '2023-02-25' on 42,985 fields.
                best = max(claims, key=lambda cl: (len(cl[0]), -RANK.get(cl[1], 99), -VIA_ORDER.get(cl[2], 9)))
            elif best[1] in LIBRARY_YEAR_SOURCES and len(best[0]) == 4 and any(len(v) > 4 for v, _, _ in claims):
                # DNB's bare 008 year disagrees with a finer date exactly where it is least
                # reliable: a late-December release catalogued under the next year. DNB ranks
                # high for what it is (the legal-deposit record), not for its precision -- the
                # finer claim wins (docs/dnb-design.md). DNB only: generalised to every
                # bare year it moved 6 Wikipedia years to Open Library dates two years off.
                # (krcn-design §12: LoC and BnF years follow the same rule; enrich_bnf writes no
                # dates, so no existing French resolution moves)
                best = pick([cl for cl in claims if len(cl[0]) > 4])
            if e == "volume" and f == "release_date":       # the line's order is its release days': no other field
                disputed.append((len(out), claims))
            n_agree = sum(1 for v, _, _ in claims if v == best[0])
            if rule is None and n_agree > 1 and basis in ("conflict", "escalated", "minor_variance") \
                    and n_agree > max(sum(1 for v, _, _ in claims if v == o) for o in vals if o != best[0]):
                basis, conf = "majority", 0.75      # two articles against one
            note = " | ".join(f"{label(cl)}={cl[0]}" for cl in
                              sorted(claims, key=lambda x: (RANK.get(x[1], 99), VIA_ORDER.get(x[2], 9))))
        else:
            n_agree = sum(1 for v, _, _ in claims if v == best[0])
            others = [sum(1 for v, _, _ in claims if v == o) for o in vals if o != best[0]]
            basis, conf = ("majority", 0.75) if n_agree > 1 and n_agree > max(others) else ("conflict", 0.50)
            note = " | ".join(f"{label(cl)}={cl[0]}" for cl in claims)
        if len(said) > len(claims):
            note = (note or " | ".join(f"{label(cl)}={cl[0]}" for cl in claims)) + " | set aside: " + ", ".join(
                f"{label(cl)}={cl[0]}" for cl in said if cl not in claims)
        out.append((e, eid, f, best[0], conf, basis, n_agree, n_src, note))
        stats[basis] = stats.get(basis, 0) + 1
    # the day next to a library month, against the line's own order (line_order)
    dated = {eid: v for e, eid, f, v, *_ in out if e == "volume" and f == "release_date"}
    for i, claims in adjacent:
        e, eid, f, v, conf, basis, _, n_src, note = out[i]
        alt = line_order(c, eid, v, claims, dated)
        if alt:
            out[i] = (e, eid, f, alt[0], conf, "line_order", sum(1 for cl in claims if cl[0] == alt[0]), n_src, note)
            stats["adjacent_month"] -= 1
            stats["line_order"] = stats.get("line_order", 0) + 1
    # ... and between two articles' days (article_order), against the line as the rule above left it. Every volume
    # is judged against that one state, never against a day this loop has just set: two volumes typed in each
    # other's place both move (Fujoshi Rumi ja 1 and 2). Two moves in a line cannot contradict each other -- a
    # volume moves only when every other volume of its line is in order, so two that both move are such a pair
    dated = {eid: v for e, eid, f, v, *_ in out if e == "volume" and f == "release_date"}
    for i, claims in disputed:
        e, eid, f, v, conf, basis, _, n_src, note = out[i]
        alt = article_order(c, eid, v, claims, dated)
        if alt:
            out[i] = (e, eid, f, alt[0], conf, "line_order", sum(1 for cl in claims if cl[0] == alt[0]), n_src, note)
            stats[basis] -= 1
            stats["line_order"] = stats.get("line_order", 0) + 1
    c.executemany("""INSERT OR REPLACE INTO resolution
        (entity,entity_id,field,value,confidence,basis,n_agree,n_sources,notes)
        VALUES(?,?,?,?,?,?,?,?,?)""", out)
    n = apply_resolved_dates(db)
    if n:
        print(f"  resolve: {n} projected volume date(s) replaced by a resolved real date")
    nd, ni = write_back(db)
    print(f"  resolve: {nd:,} volume date(s) and {ni:,} ISBN(s) written back from the resolution")
    db.commit()
    return stats


if __name__ == "__main__":
    p = next((a for a in sys.argv[1:] if not a.startswith("--")), _build("opentome.db"))
    db = sqlite3.connect(p)
    if "--dates" in sys.argv:       # after stage 7b's claim moves: convert again, resolve nothing
        print(f"  resolve --dates: {apply_resolved_dates(db)} projected volume date(s) replaced")
        print(f"  resolve --dates: {write_back(db)} (dates, ISBNs) written back")
        db.commit()
        sys.exit(0)
    st = resolve(db)
    tot = sum(st.values())
    print(f"resolved {tot:,} fields from claims\n")
    for basis, n in sorted(st.items(), key=lambda kv: -kv[1]):
        print(f"   {basis:<20} {n:>7,}  ({n/tot*100:5.1f}%)")
    hi = db.execute("SELECT COUNT(*) FROM resolution WHERE confidence>=0.85").fetchone()[0]
    lo = db.execute("SELECT COUNT(*) FROM resolution WHERE confidence<0.5").fetchone()[0]
    print(f"\n   auto-acceptable (>=0.85): {hi:,} ({hi/tot*100:.1f}%)")
    print(f"   needs review     (<0.50): {lo:,} ({lo/tot*100:.1f}%)")
