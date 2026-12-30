"""Stage 4b2: the comic medium of a Korean / Chinese work (heading cleanup B, 2026-09-29; spec
docs/superpowers/specs/2026-09-29-heading-cleanup-design.md §3.2).

    python3 tier0/comic_medium.py build/opentome.db

Many Korean and Chinese works' comic lines load as 'manga' because no source said otherwise:
release_lines.detect_medium's default (a French article's Korean original slot, a German table), and
a KR/CN library line merged into such a line takes its medium (build_krcn.decide). Rule: a 'manga'
line of a work whose ORIGIN market is KR becomes 'manhwa'; CN or TW -> 'manhua'. The origin is the
export's own decision (export/to_mangarr.origin_markets: pick_origin per (work, medium), then the
comic family, E3), computed over this catalogue. pick_origin already makes JP the origin of a work
whose Japanese 'manga' line shipped first; the one case it cannot see is a work with no 'manga' line in
any origin market whose origin came from the comic FAMILY -- a Japanese light novel with a Korean manhwa
adaptation and a German 'manga' edition. Those are left alone when the work has a JP line, and listed
as `guarded` for review.

The medium changes IN PLACE: the line keeps its id (ids are a public contract; its id hashed 'manga'
once, and every build flips it again the same way). Then a line the flip made the SAME line as another
-- same work, market, new medium and name.strip().lower() (the export's line_key, not normalize()) --
is folded into it with carried_ids.merge_line (the Recast shape: the French article's ko 'manga' line and
the English article's ko 'manhwa' line, 6 volumes each). The survivor is the line that already had the
medium, else the one with more volumes, else the lower id; stage 7b redirects the folded id
(carried_ids.redirects follows its ISBNs into the new medium). Stage 4c cannot do this fold: it only
compares an absorbed work's re-keyed lines, never two lines the carry both has. Never folded, only
reported: a line a library owns (a dnb_line or krcn_line row points at it: the 8d reload gates compare
those ids) or a corrections/lines.json entry names (`kept`), and a pair whose volumes disagree -- a
number both lines have under different ISBNs, which merge_line would drop from the folded line
(`differ`: two editions). A work with a
`differ` pair is left exactly as before the round (controller ruling, fix F1): none of its lines is
retagged and no origin_line pin is written -- retagged, both lines would carry one name and one medium,
the retagged line took main and the work aliases, and every licensed line's origin moved. Round C.

First of all (2026-12-30, reported by typ.null) a 'manga' line that is the NOVEL listed again goes: the French and
German articles give the Korean original by ISBN with no medium, so Solo Leveling's ko web novel loaded a second time
as a comic, and the pair above took it for an edition of the comic (13 of 15 ISBNs different). A KR/CN/TW 'manga'
line with no book of its own -- every volume's ISBN is on another line of the same work and market, most of them on
one prose line -- folds into that prose line, each volume into the volume that has its ISBN (`listed`; 7b redirects
the ids the same way, `listed_prose` passes over a line where it would not). A library's or a corrected line, and a
line that is the work's only comic in its market, are left alone.

After 3f (a library line merged into a Wikipedia line flips with it) and the enrichment (4c's
reason: a line dropped earlier shifts openBD's batch cache); before 4c and 5b, so a
corrections/lines.json medium entry still has the last word."""
import collections, json, os, sqlite3, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "export"))
from to_mangarr import origin_markets, normalize          # noqa: E402
from carried_ids import drop_volume, merge_line, _table     # noqa: E402
import corrections as CORR                                  # noqa: E402  (tier2, on carried_ids' path)

TARGET = {"KR": "manhwa", "CN": "manhua", "TW": "manhua"}
PROSE = ("novel", "light_novel")


def _names(db):
    """{line: name}: its Wikipedia line_name claim, else another source's (the earliest row wins)."""
    out = {}
    for rid, v in db.execute("""SELECT entity_id, value FROM claim WHERE entity='release_line' AND field='line_name'
                                ORDER BY source='wikipedia', rowid DESC"""):
        out[rid] = v
    return out


def _corrected_lines():
    """Line ids a corrections/lines.json entry names: an override's `line`, an added line's hashed id,
    an `origin_line` pin's target."""
    out = set()
    for e in CORR._read("lines.json", CORR.DIR):
        if e.get("line"):
            out.add(e["line"])
        if "volumes" in e and "work" in e:      # a new line; a line-volumes entry is keyed by `line` above
            out.add(CORR._id("rl_", e["work"], e["medium"], e["market"].upper(), e["name"].strip()))
        if e.get("origin_line"):
            out.add(e["origin_line"])
        if e.get("join_into"):                  # a join's survivor (2026-12-02): 5b folds the fragment into it
            out.add(e["join_into"])
    return out


def _owned(db):
    """Line ids a library round or a hand correction decides: never folded here."""
    out = _corrected_lines()
    if _table(db, "dnb_line"):
        out |= {r for (r,) in db.execute("SELECT rl_id FROM dnb_line WHERE rl_id IS NOT NULL")}
    if _table(db, "krcn_line"):
        out |= {r for row in db.execute("SELECT rl_id, target FROM krcn_line") for r in row if r}
    return out


def listed_prose(db):
    """-> [(line, prose line, {volume: the volume of another line with its ISBN})] of the KR/CN/TW 'manga' lines that
    are the work's novel listed again: no book of their own, most of their books one prose line's. Only where the
    comic has a line that says manhwa / manhua itself (else the licensed comics' medium and origin come from this
    one), and only where 7b would send each volume id to that same twin: it looks in the prose line first, by ISBN
    and then by number, so a book that is not a numbered volume of the prose line must not carry a number that is."""
    owned, out = _owned(db), []
    at = collections.defaultdict(list)          # (work, market, isbn) -> [(line, medium, volume)]
    vols = collections.defaultdict(list)        # 'manga' line -> [(volume, isbn)]
    where, number, comics = {}, {}, set()
    for rid, wid, market, medium, vid, isbn, num in db.execute(
            """SELECT rl.id, rl.work_id, rl.market, rl.medium, v.id, v.isbn13, v.number FROM release_line rl
               JOIN volume v ON v.release_line_id=rl.id WHERE rl.market IN ('KR','CN','TW') ORDER BY rl.id, v.id"""):
        number[vid] = num
        if isbn:
            at[(wid, market, isbn)].append((rid, medium, vid))
        if medium == TARGET[market]:
            comics.add((wid, market))
        if medium == "manga":
            vols[rid].append((vid, isbn))
            where[rid] = (wid, market)
    for rid, books in sorted(vols.items()):
        others = [[t for t in at[where[rid] + (isbn,)] if t[0] != rid] if isbn else [] for _, isbn in books]
        if rid in owned or where[rid] not in comics or not all(others):
            continue
        votes = collections.Counter(p for ts in others for p in {t[0] for t in ts if t[1] in PROSE})
        if not votes:
            continue
        prose, n = min(votes.items(), key=lambda kv: (-kv[1], kv[0]))
        if n < 2 or 2 * n <= len(books):
            continue
        twin = {vid: min(ts, key=lambda t: (t[0] != prose, t[0], t[2])) for (vid, _), ts in zip(books, others)}
        taken = {num for (num,) in db.execute("SELECT number FROM volume WHERE release_line_id=?", (prose,))}
        if any(number[vid] in taken and not (t[0] == prose and number[t[2]].isdigit()) for vid, t in twin.items()):
            continue
        out.append((rid, prose, {vid: t[2] for vid, t in twin.items()}))
    return out


def plan(db):
    """-> (flips {line: new medium}, merges [(folded line, survivor)], kept [(owned line, survivor)],
    differ [(line, survivor, numbers that disagree)], guarded [(line, medium it would take)]) for the
    catalogue as it stands. Changes nothing."""
    works = dict(db.execute("SELECT id, primary_title FROM work"))
    names = _names(db)
    lines = db.execute("SELECT id, work_id, market, medium FROM release_line ORDER BY id").fetchall()
    size = dict(db.execute("SELECT release_line_id, COUNT(*) FROM volume GROUP BY 1"))
    first = dict(db.execute("""SELECT release_line_id, MIN(release_date) FROM volume WHERE release_date IS NOT NULL
                               AND release_date_precision IN ('day','month') GROUP BY 1"""))
    isbn_of = collections.defaultdict(dict)                 # line -> {number: isbn13}
    for rid, number, isbn in db.execute("SELECT release_line_id, number, isbn13 FROM volume"):
        isbn_of[rid][number] = isbn
    name_of = lambda rid, wid: names.get(rid) or works[wid]
    markets_of, groups = collections.defaultdict(set), collections.defaultdict(list)
    for rid, wid, market, medium in lines:
        markets_of[(wid, medium)].add(market)
        groups[(wid, market, medium)].append((normalize(name_of(rid, wid)) != normalize(works[wid]),
                                              -size.get(rid, 0), rid))
    # the export's main line per (work, market, medium): the line named after the work, else the biggest
    main_of = {k: sorted(v)[0][2] for k, v in groups.items()}
    origin_of, family = origin_markets(markets_of, main_of, first)
    jp_works = {wid for _, wid, market, _ in lines if market == "JP"}
    flips, guarded = {}, []
    for rid, wid, market, medium in lines:
        if medium != "manga" or origin_of.get((wid, "manga")) not in TARGET:
            continue
        if wid in jp_works and (wid, "manga") in family:
            guarded.append((rid, TARGET[origin_of[(wid, "manga")]]))
        else:
            flips[rid] = TARGET[origin_of[(wid, "manga")]]
    owned = _owned(db)
    work_of = {rid: wid for rid, wid, _, _ in lines}

    def pair(flips):
        same = collections.defaultdict(list)
        for rid, wid, market, medium in lines:
            same[(wid, market, flips.get(rid, medium), name_of(rid, wid).strip().lower())].append(rid)
        merges, kept, differ = [], [], []
        for key in sorted(same):
            rids = same[key]
            if len(rids) < 2 or not any(r in flips for r in rids):
                continue                    # only a duplicate THIS flip made; older twins are not ours
            keep = sorted(rids, key=lambda r: (r in flips, -size.get(r, 0), r))[0]
            for r in rids:
                if r == keep:
                    continue
                clash = sorted(n for n, i in isbn_of[r].items() if i and n in isbn_of[keep] and isbn_of[keep][n] != i)
                if r in owned:
                    kept.append((r, keep))
                elif clash:
                    differ.append((r, keep, len(clash)))
                else:
                    merges.append((r, keep))
        return merges, kept, differ
    merges, kept, differ = pair(flips)
    if differ:      # a work with a pair of editions is left exactly as before the round: none of its lines flips
        ws = {work_of[r] for r, _, _ in differ}
        flips = {r: m for r, m in flips.items() if work_of[r] not in ws}
        merges, kept, _ = pair(flips)
    return flips, merges, kept, differ, sorted(guarded)


def apply(db):
    """Stage 4b2. -> {"listed": [(folded line, prose line, volumes)], "flips": [(line, medium)], "merges": [(folded, survivor, moved, dropped)],
    "kept": [(owned line, survivor)], "differ": [(line, survivor, n)], "guarded": [(line, medium)]}, also
    written to meta 'comic_medium' (merged into a stored report: each list a de-duplicated union, so a re-run
    keeps what the first run did)."""
    c = db.cursor()
    listed = []
    while True:                 # one at a time: a fold can leave the next line the only home of a book
        found = listed_prose(db)
        if not found:
            break
        rid, prose, twin = found[0]
        for vid, keep_vid in sorted(twin.items()):
            drop_volume(c, vid, keep_vid)
        # it is the prose line: under its medium, or merge_line would pin the comic's licensed lines to the novel
        c.execute("UPDATE release_line SET medium=(SELECT medium FROM release_line WHERE id=?) WHERE id=?", (prose, rid))
        merge_line(c, rid, prose)
        listed.append((rid, prose, len(twin)))
    flips, merges, kept, differ, guarded = plan(db)
    for rid, medium in sorted(flips.items()):
        c.execute("UPDATE release_line SET medium=? WHERE id=?", (medium, rid))
    done = []
    for dup, keep in merges:
        moved, dropped = merge_line(c, dup, keep)
        done.append((dup, keep, moved, dropped))
    rep = {"listed": listed, "flips": sorted(flips.items()), "merges": done, "kept": kept, "differ": differ, "guarded": guarded}
    stored = {}                         # a re-run past 4b2 (KEEP_DB=1) finds nothing left to do: keep the earlier report
    row = c.execute("SELECT value FROM meta WHERE key='comic_medium'").fetchone()
    if row:
        try:
            stored = json.loads(row[0])
        except ValueError:
            stored = {}
    merged = {}
    for k, new_rows in rep.items():
        seen, out = set(), []
        for r in list(stored.get(k, [])) + [list(x) for x in new_rows]:
            if json.dumps(r) not in seen:
                seen.add(json.dumps(r))
                out.append(r)
        merged[k] = out
    c.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('comic_medium',?)", (json.dumps(merged),))
    db.commit()
    return rep


def main(argv):
    if len(argv) < 2:
        raise SystemExit(__doc__)
    rep = apply(sqlite3.connect(argv[1], timeout=60))
    for rid, prose, n in rep["listed"]:
        print("    folded %s into %s: the novel's books listed as a comic (%d volumes, none its own; 7b redirects it)" % (rid, prose, n))
    by = collections.Counter(m for _, m in rep["flips"])
    print("  'manga' lines of Korean / Chinese works retagged in place: %d (%s)" % (
        len(rep["flips"]), ", ".join("%s %d" % kv for kv in sorted(by.items())) or "none"))
    for dup, keep, moved, dropped in rep["merges"]:
        print("    folded %s into %s (%d volumes moved, %d dropped; 7b redirects it)" % (dup, keep, moved, dropped))
    for dup, keep in rep["kept"]:
        print("    NOT folded: %s is a library or corrected line -- the same line as %s; review" % (dup, keep))
    for dup, keep, n in rep["differ"]:
        print("    NOT retagged: %s and %s disagree on %d volume(s) -- two editions; the work is left as it was; review"
              % (dup, keep, n))
    for rid, medium in rep["guarded"]:
        print("    guarded (JP line, family-derived origin): %s stays manga (would be %s); review" % (rid, medium))


if __name__ == "__main__":
    main(sys.argv)
