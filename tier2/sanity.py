"""Stage 6b: sanity after resolve (the corrections round, 2026-11-23). Holds a resolved value the catalogue's own
shape contradicts; never deletes a claim, never rewrites a value.

    python3 tier2/sanity.py build/opentome.db [build-dir]

A. An ISBN whose registration group belongs to another market than the line's (known groups only: 978-4 Japan,
   978-0 / 978-1 / 979-8 English, 978-2 / 979-10 the French-language area, 978-3 Germany) is held: the row's
   isbn13 is nulled and an `opentome` claim `isbn_held` = `market:<group's market>` records it. A French-area
   group on a GERMAN line is allowed: Kazé's German editions carry 978-2-88951 (the Swiss parent's numbers; 946
   DNB volumes, measured 2026-11-23). TypNull (2026-11-22): of 25 ISBNs on lines of two languages all 25
   belonged to one of them -- the group's.
B. One ISBN on several volumes of a line stays on the lowest-numbered volume and is held on the others
   (`duplicate-of:<number>`): 7 of TypNull's 7 examples and the copy-paste-down shape of the sources.
D. An ISBN a library record refuted is held (`library:<reason>`). The enrichment recorded it as an `isbn_refuted`
   claim, '<isbn>|<reason>', when it read the French national library's record for the volume's ISBN and found
   another book: another series' (`series:<its title>`), or the ISBN of another row of the line that carries it
   too (`number:<that row>`); tier1/bnf_witness.py has the rule and what was measured. A Japanese row is held the
   same way when Japan's book registry titles its ISBN as another catalogue work's book (2026-12-08;
   tier1/registry_witness.py). That evidence is the registry's own claim (source `openbd`, its licence) and the
   hold says `registry:series` without the title: the registry's words stay out of our own, open claims. Applied
   BEFORE A and B, so
   that of two rows sharing an ISBN the one the library named keeps it (B alone keeps the lower row; the library
   named the higher one six times out of 40, 2026-12-07). Only the refuted ISBN itself is held: a different one
   resolved since, or one a correction set (`override`), stands.
C. A day-precision date that is earlier than both its dated neighbours while its plus-one-year value falls back
   between them is a year typo and is held (`date_held` = `year-typo:<value>`; the row's date and precision are
   nulled). So is the newest NUMBERED volume's date (whole numbers; a special such as 'SS' or '10.5' sorts after
   the numbers and is never judged this way) when it is more than a month earlier than the numbered volume
   before it, that volume is already out, and a year on is still to come: a volume announced for next January
   and typed with this year. Measured 2026-12-07, three volumes, each checked: Blue Lock 42 (2026-01-15 an hour
   after the row was written; Kodansha's page says 2027-01-15), Touring After the Apocalypse 10 (2026-01-27;
   Kadokawa's page says 2027-01-27) and the French Beet the Vandel Buster 19 (2026-01-05 is the row's Japanese
   slot holding the French ISBN; its French slot says 5 February 2027). Only when nothing speaks against it:
   - no earlier pair of the line is out of order and no other volume of the line has a date this rule holds.
     A line numbered against its release order is no witness: the English Lycoris Recoil Official Comic
     Anthology is two sub-series (Repeat, Reload) in one line, and Reload 3 did come out before Repeat 3 (Yen
     Press: 2026-11-03 and 2027-04-27). Of all lines, 14 have their newest numbered volume dated more than a
     month before the one ahead of it (2026-12-07);
   - no library record or correction dates the volume in the typed year: such a volume is out. `wikipedia` and
     `publisher` claims do not count, both are an article's row (`publisher` names the page it cites).
   The volume ships without a date while all of that holds: until the source is right, a later volume gets a
   day (the first sentence then judges it), or the typed date is a year old -- past that a wrong date cannot be
   told from a real one. A date a correction set (`override`) is never held, here or between two neighbours.
   Every other pair where a later volume is dated before the earlier one is only REPORTED (`unresolved`): a
   reissue or an out-of-order release is real.

Reports: <build-dir>/isbn-held.tsv, <build-dir>/date-order.tsv. Idempotent: a held row is null and is not held
again; the claims carry the reason for the next build's reader.
"""
import datetime, os, re, sqlite3, sys

NOW = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
# registration group -> market, longest prefix first
GROUP_MARKET = [("97910", "FR"), ("9784", "JP"), ("9780", "EN"), ("9781", "EN"), ("9798", "EN"), ("9782", "FR"),
                ("9783", "DE")]
# the line markets a group's ISBN may sit on; a line of another market (KR, CN, IT, ...) is never judged
ALLOWED = {"JP": {"JP"}, "EN": {"EN"}, "DE": {"DE"}, "FR": {"FR", "DE"}}
JUDGED = {"JP", "EN", "FR", "DE"}
# C, the newest volume: a month or less before the volume ahead of it is two volumes out together, listed in either
# order -- not a year typed wrong
SLIP_MIN_DAYS = 31


def isbn_market(isbn13):
    """The market an ISBN-13's registration group belongs to, None for an unknown group or a malformed value."""
    s = re.sub(r"[- ]", "", isbn13 or "")
    if len(s) != 13 or not s.isdigit():
        return None
    for prefix, market in GROUP_MARKET:
        if s.startswith(prefix):
            return market
    return None


def _num(n):
    try:
        return (0, float(n))
    except (TypeError, ValueError):
        return (1, str(n))


def _claim(c, vid, field, value):
    c.execute("""INSERT OR REPLACE INTO claim(entity,entity_id,field,value,source,source_url,licence,retrieved_at,via)
                 VALUES('volume',?,?,?,'opentome',NULL,'open',?,'')""", (vid, field, value, NOW))


def _plus_year(d):
    y, rest = d[:4], d[4:]
    return str(int(y) + 1) + rest


def _whole(number):
    return str(number).isdigit()


def _held_elsewhere(c, rid, vid):
    """Another volume of the line has a date C holds, in this pass or an earlier one: two 'typos' in a line are a
    numbering that does not follow release order, and its order is no witness."""
    return c.execute("""SELECT 1 FROM claim k JOIN volume v ON v.id = k.entity_id
                        WHERE k.entity='volume' AND k.field='date_held' AND k.source='opentome'
                          AND v.release_line_id=? AND v.id<>? LIMIT 1""", (rid, vid)).fetchone() is not None


def _dated_elsewhere(c, vid, year):
    """A library record or a correction dates the volume in that year: it is out. `wikipedia` and `publisher`
    claims do not count -- both are an article's row (`publisher` names the page the row cites; schema/load.py)."""
    return c.execute("""SELECT 1 FROM claim WHERE entity='volume' AND entity_id=? AND field='release_date'
                        AND source NOT IN ('wikipedia', 'publisher') AND SUBSTR(value, 1, 4)=? LIMIT 1""",
                     (vid, year)).fetchone() is not None


def _days_before(d, later):
    """How many days d is before later; 0 when either is not a calendar day."""
    try:
        return (datetime.date.fromisoformat(later) - datetime.date.fromisoformat(d)).days
    except ValueError:
        return 0


def run(db, build_dir=None, verbose=True, today=None):
    """today: the build's day (ISO), for the newest-volume rule of C; the UTC day when not given."""
    today = today or NOW[:10]
    c = db.cursor()
    rep = {"isbn refuted by a library": 0, "isbn refuted by the registry": 0, "isbn market": 0,
           "isbn duplicate in line": 0, "date year typo": 0, "date out of order (reported)": 0}
    isbn_rows, date_rows = [], []

    # --- D. an ISBN the library's own record refuted (first: B must not keep it on the wrong row). A correction's
    # ISBN (override) is a person's: never held
    set_by_hand = {vid for (vid,) in c.execute("SELECT entity_id FROM override WHERE entity='volume' AND field='isbn13'")}
    # The evidence is a library's (filed under 'opentome', open: tier1/bnf_witness.py) or Japan's registry's (filed
    # under 'openbd' with its licence: tier1/registry_witness.py). The hold is our own claim either way; for the
    # registry it names the kind of refutation only, never the registry's words -- the report does, for the reader.
    for vid, rid, num, isbn, value, source in c.execute("""SELECT v.id, v.release_line_id, v.number, v.isbn13, k.value, k.source
            FROM claim k JOIN volume v ON v.id=k.entity_id WHERE k.entity='volume' AND k.field='isbn_refuted'
              AND k.source IN ('opentome', 'openbd') AND v.isbn13 IS NOT NULL""").fetchall():
        refuted, _, reason = value.partition("|")
        if isbn != refuted or vid in set_by_hand:
            continue
        c.execute("UPDATE volume SET isbn13=NULL WHERE id=?", (vid,))
        if source == "openbd":
            _claim(c, vid, "isbn_held", "registry:" + reason.partition(":")[0])
            isbn_rows.append((vid, rid, num, isbn, "registry:" + reason))
            rep["isbn refuted by the registry"] += 1
        else:
            _claim(c, vid, "isbn_held", "library:" + reason)
            isbn_rows.append((vid, rid, num, isbn, "library:" + reason))
            rep["isbn refuted by a library"] += 1

    # --- A. registration group vs the line's market
    for vid, rid, num, isbn, market in c.execute("""SELECT v.id, rl.id, v.number, v.isbn13, rl.market FROM volume v
            JOIN release_line rl ON rl.id=v.release_line_id WHERE v.isbn13 IS NOT NULL""").fetchall():
        if market not in JUDGED:
            continue
        group = isbn_market(isbn)
        if group and market not in ALLOWED[group]:
            c.execute("UPDATE volume SET isbn13=NULL WHERE id=?", (vid,))
            _claim(c, vid, "isbn_held", "market:" + group)
            isbn_rows.append((vid, rid, num, isbn, "market:" + group))
            rep["isbn market"] += 1

    # --- B. one ISBN on several volumes of a line: the lowest number keeps it
    for rid, isbn in c.execute("""SELECT release_line_id, isbn13 FROM volume WHERE isbn13 IS NOT NULL
                                  GROUP BY release_line_id, isbn13 HAVING COUNT(*) > 1""").fetchall():
        vols = c.execute("SELECT id, number FROM volume WHERE release_line_id=? AND isbn13=?", (rid, isbn)).fetchall()
        vols.sort(key=lambda r: _num(r[1]))
        keep = vols[0]
        for vid, num in vols[1:]:
            c.execute("UPDATE volume SET isbn13=NULL WHERE id=?", (vid,))
            _claim(c, vid, "isbn_held", "duplicate-of:" + str(keep[1]))
            isbn_rows.append((vid, rid, num, isbn, "duplicate-of:" + str(keep[1])))
            rep["isbn duplicate in line"] += 1

    # --- C. a year typo between its neighbours, or on the newest numbered volume; every other out-of-order pair
    # reported. A date a correction set (override) is a person's: never held
    corrected = {vid for (vid,) in c.execute("SELECT entity_id FROM override WHERE entity='volume' AND field='release_date'")}
    for (rid,) in c.execute("SELECT DISTINCT release_line_id FROM volume WHERE release_date_precision='day'").fetchall():
        vols = c.execute("""SELECT id, number, release_date FROM volume WHERE release_line_id=? AND release_date IS NOT NULL
                            AND release_date_precision='day' AND LENGTH(release_date)=10""", (rid,)).fetchall()
        vols.sort(key=lambda r: _num(r[1]))
        whole = [i for i, v in enumerate(vols) if _whole(v[1])]
        newest = whole[-1] if whole else None            # the newest NUMBERED volume: a special ('SS', '10.5') sorts after it
        prev, prev_num = (vols[0][2], vols[0][1]) if vols else (None, None)
        ordered = True                                   # no earlier pair of the line is out of order
        for i in range(1, len(vols)):
            vid, num, d = vols[i]
            if d >= prev:
                prev, prev_num = d, num
                continue
            nxt = vols[i + 1][2] if i + 1 < len(vols) else None
            fixed = _plus_year(d)
            typo = nxt is not None and prev <= nxt and prev <= fixed <= nxt
            slip = i == newest and _whole(prev_num) and ordered and prev <= today < fixed \
                and _days_before(d, prev) > SLIP_MIN_DAYS \
                and not _held_elsewhere(c, rid, vid) and not _dated_elsewhere(c, vid, d[:4])
            if (typo or slip) and vid not in corrected:
                c.execute("UPDATE volume SET release_date=NULL, release_date_precision=NULL WHERE id=?", (vid,))
                _claim(c, vid, "date_held", "year-typo:" + d)
                date_rows.append((vid, rid, num, d, prev, nxt or "", "year-typo"))
                rep["date year typo"] += 1
                continue                                 # a held row leaves the chain: the next row reads the last kept date
            date_rows.append((vid, rid, num, d, prev, nxt or "", "unresolved"))
            rep["date out of order (reported)"] += 1
            prev, prev_num, ordered = d, num, False
    db.commit()

    if build_dir:
        os.makedirs(build_dir, exist_ok=True)
        with open(os.path.join(build_dir, "isbn-held.tsv"), "w", encoding="utf-8") as f:
            f.write("volume\tline\tnumber\tisbn13\treason\n")
            for row in isbn_rows:
                f.write("\t".join(str(x) for x in row) + "\n")
        with open(os.path.join(build_dir, "date-order.tsv"), "w", encoding="utf-8") as f:
            f.write("volume\tline\tnumber\tdate\tprevious\tnext\tverdict\n")
            for row in date_rows:
                f.write("\t".join(str(x) for x in row) + "\n")
    if verbose:
        for k, v in rep.items():
            print("  %-36s %8s" % (k, format(v, ",")))
    return rep


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "build", "opentome.db")
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.dirname(os.path.abspath(path))
    run(sqlite3.connect(path, timeout=60), out)
