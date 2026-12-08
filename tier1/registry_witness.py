"""Japan's book registry as a witness against an article's ISBN (2026-12-08).

A Japanese volume takes its ISBN from a Wikipedia row. Some tables were started from another series' table and
kept its ISBNs. The registry's record for an ISBN (openBD, which the enrichment already reads for its date:
tier1/enrich.py) says whose book it is, in its title and series. This module names the rows whose record is
another catalogue work's book. It never supplies a value: it REFUTES the row's ISBN, and the registry's date for
that ISBN -- the other book's -- is not claimed for the row either (resolve had ranked that month above the
article's own day). For a refuted row a pass of its own, before each resolve, says which OTHER ISBN the row's
claims carry is the row's book by the registry (`isbn_confirmed`, confirm() below): resolve takes a confirmed
ISBN in place of the refuted one (tier2/resolve.py), and no other. A refuted ISBN with nothing confirmed beside
it is held (tier2/sanity.py rule D).

The rule is the outcome of a two-round review (2026-12-08). A row's ISBN is another work's book when ALL hold:
  (a) the registry has a record for it, and the record names none of the Japanese titles of the row's work;
  (b) the record names another catalogue work, and that work carries the same ISBN on one of its own
      Japanese lines;
  (c) the records of at least two OTHER ISBNs of the line name the row's work: the line is that work's own
      line. The section of a spin-off listed under its parent has none (its books are registered under the
      spin-off's title), and so does a line whose work the infobox titles differently from the registry;
  (d) the articles give the row a date of its own (a month or a day), the record has a publication month, and
      every one of the row's dates is more than a month from it. A row dated like the registry's book is that
      book, listed twice on purpose: a spin-off's volume under its parent and under its own article.
A row the rule cannot judge stays as it is. "Names" is the comparison the twin check uses
(tier0/cross_work.registry_names): every part of the title in the record's title and series, three characters or
more. What (a) and (b) guarantee bounds the cost of a wrong refutation: the registry's own title says the book is
another work's, and that work's line keeps the ISBN -- the worst case is the second listing of a book listed
twice losing its ISBN.

The claims. `isbn_refuted` = '<isbn>|series:<the record's title>', its source_url the record. Its source is
`openbd`, not `opentome`: it quotes the registry and is derived from it, so it carries the registry's licence and
stays out of the commercially clean view (the audit fails a build on a claim whose licence is not its source's).
`isbn_confirmed` = '<isbn>[,<isbn>]' is filed the same way.

The other ISBN (confirm()). The first full build refuted 74 rows; 12 of them carried a different ISBN from
another article and ended with none, because precedence took the refuted one and the hold emptied the row -- two
had shipped the right ISBN until a duplicate line merged into theirs. An article that disagrees is not proof by
itself, so the other ISBN is used only when the registry's record for it names the row's work, in the row's own
month, and no other Japanese row lists it (another work's, or another volume of this work: a cell pasted up one
row). No record, no confirmation (the registry lacks about 7% of ISBNs): the row then ships without an ISBN, as
the first design had every such row. The pass runs before EACH resolve, on the claims as they stand, because
the stage 6c merges move a folded row's claims onto the kept row: those two rows met their other ISBN only
there. Of the 18 refuted rows that carry another ISBN the registry confirms 17 -- all 12 that need it, and 5 of
the 6 where precedence picks the other ISBN anyway.

What is judged is the ISBN the row has when the registry is asked (stage 4: the first article's), because that
is the ISBN whose record was read. Resolve (stage 6) may write another one later -- the ISBN in the address of a
cited publisher page outranks the typed cell. Two consequences: a refuted row can end with a different ISBN
anyway (it then only loses the other book's date), and a row whose TYPED ISBN is right while the cited page's is
another work's is not caught (two rows on 2026-12-08: the registry was never asked about the page's ISBN).
On a resumed build (KEEP_DB=1) only the rows not yet dated are read, so fewer rows are judged, and a row
resolve already rewrote is judged on the ISBN it has now, not the first article's.

Measured. A prototype on the catalogue's resolved ISBNs (2026-12-08: 62,193 Japanese volumes with an ISBN,
57,590 with a record) found 123 rows meeting (a) and (b); 41 of them dated within a month of the registry's month
-- the double listings (Attack on Titan: Junior High, KonoSuba: An Explosion on This Wonderful World!, Umamusume:
Cinderella Gray) -- and 72 more than a month away (46 by more than a year). In the pipeline, the first full build
(2026-12-08) refuted 75 rows on 40 lines, each read: fourteen rows of one light novel carried another's volumes
1-13, Assassination Classroom's rows 1-3 Terra Formars' 1-3, World Trigger 5 and 6 Assassination Classroom 5's.
After two pairs of duplicate lines merged that is 74 rows: 56 are left without an ISBN, 12 take the confirmed
ISBN another article gives the row, 6 the ISBN precedence picks anyway (a cited publisher page's on five, the
English article's over a refuted French one on one). Tightenings the review proposed and withdrew once
measured (on the prototype): the other work's own row dated like the registry (drops one plain paste because that
article is two months off); a five-character floor for (c) (drops ten pastes; the seven short titles involved
name 86 records on their own lines and one elsewhere, itself a paste); a neighbour that also names the other work
not counting (changes nothing, and would spare a spin-off's line copied from its parent's table); withholding a
whole line no row of which is registered under its work (its only matches were four legitimate double listings).
Left uncaught, by design: a paste between books published in the same or the next month, a table copied with its
dates, and lines of one or two volumes.
"""
import collections, datetime, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
for _d in (os.path.join(os.path.dirname(HERE), "tier0"), os.path.join(os.path.dirname(HERE), "schema"), HERE):
    if _d not in sys.path:
        sys.path.insert(0, _d)
from cross_work import registry_names
from load import LICENCE
from verify import parse_openbd_pubdate

NOW = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
MIN_HOME = 2        # other ISBNs of the line registered under its work, before a row that is not is believed
SAME_BOOK = 1       # months: a row dated this close to the registry's month is the registry's book, listed twice
ARTICLE = ("wikipedia", "publisher")        # a row's own date: both are an article's row (`publisher` cites a page)


def month(date):
    """'YYYY-MM' or 'YYYY-MM-DD' -> 'YYYY-MM'. None for a bare year, for nothing and for what is no date."""
    d = (date or "")[:7]
    if len(d) == 7 and d[4] == "-" and d[:4].isdigit() and d[5:].isdigit() and 1 <= int(d[5:]) <= 12:
        return d
    return None


def apart(a, b):
    """Whole months between two 'YYYY-MM' values."""
    return abs((int(a[:4]) - int(b[:4])) * 12 + int(a[5:7]) - int(b[5:7]))


def digits(isbn):
    """An ISBN as its claim types it -> its digits (hyphens and spaces dropped)."""
    return re.sub(r"[- ]", "", isbn or "")


def judge(rows, named, owner):
    """rows: the rows of ONE Japanese line whose ISBN has a registry record -- {"id", "isbn", "text" (the record's
    title and series), "month" (the record's publication month, None without one), "own" (the months the articles
    give the row)}. named(text): the record names the line's work. owner(isbn, text): the other catalogue work the
    record names that carries this ISBN on one of its Japanese lines, None without one.
    -> {row id: that other work}."""
    home = {r["isbn"] for r in rows if named(r["text"])}
    out = {}
    if len(home) < MIN_HOME:
        return out
    for r in rows:
        if r["isbn"] in home or not r["month"] or not r["own"]:
            continue
        if any(apart(m, r["month"]) <= SAME_BOOK for m in r["own"]):
            continue
        other = owner(r["isbn"], r["text"])
        if other:
            out[r["id"]] = other
    return out


def _names(db):
    """-> names(work, text): the registry text names one of the work's Japanese titles."""
    titles = collections.defaultdict(set)                    # work -> its Japanese titles
    for wid, t in db.execute("""SELECT id, native_title FROM work WHERE TRIM(COALESCE(native_title, ''))<>''
                                UNION SELECT work_id, title FROM work_title WHERE language='ja'"""):
        titles[wid].add(t)
    return lambda wid, text: any(registry_names(t, text) for t in titles.get(wid, ()))


def _own(db):
    """-> {volume: the months the articles give it}."""
    own = collections.defaultdict(set)
    for vid, val in db.execute("""SELECT entity_id, value FROM claim WHERE entity='volume' AND field='release_date'
                                  AND source IN (%s)""" % ",".join("?" * len(ARTICLE)), ARTICLE):
        if month(val):
            own[vid].add(month(val))
    return own


def refute(db, records, verbose=True):
    """records: {isbn: the registry's summary (title, series, pubdate)} of the Japanese ISBNs the enrichment read.
    Judges every Japanese line and records each refuted ISBN as an `isbn_refuted` claim, '<isbn>|series:<the
    record's title>', its source_url the record. -> {volume id: (isbn, the work whose book it is)}."""
    names = _names(db)
    lines, work_of, carriers = collections.defaultdict(list), {}, collections.defaultdict(set)
    for rid, wid, vid, isbn in db.execute("""SELECT rl.id, rl.work_id, v.id, v.isbn13 FROM volume v
            JOIN release_line rl ON rl.id=v.release_line_id WHERE rl.market='JP' AND v.isbn13 IS NOT NULL
            ORDER BY rl.id, v.id"""):
        work_of[rid] = wid
        carriers[isbn].add(wid)
        if isbn in records:
            lines[rid].append((vid, isbn))
    own = _own(db)
    text = lambda isbn: "%s %s" % (records[isbn].get("title") or "", records[isbn].get("series") or "")
    out = {}
    for rid in sorted(lines):
        wid = work_of[rid]
        rows = [{"id": vid, "isbn": isbn, "text": text(isbn), "own": own.get(vid, set()),
                 "month": month(parse_openbd_pubdate(records[isbn].get("pubdate")))} for vid, isbn in lines[rid]]
        # a work whose record names it is never the row's own: judge() asks for an owner only when (a) holds
        found = judge(rows, lambda t, wid=wid: names(wid, t),
                      lambda isbn, t: next((w for w in sorted(carriers[isbn]) if names(w, t)), None))
        for vid, isbn in lines[rid]:
            if vid in found:
                out[vid] = (isbn, found[vid])
    # The claim is the registry's: it quotes the registry's title and is derived from its record, so its source is
    # 'openbd' and it carries that source's licence (the audit fails a build on a claim whose licence is not its
    # source's; a claim of ours, 'opentome', would put the registry's words into the commercially clean view).
    for vid, (isbn, _) in out.items():
        db.execute("""INSERT OR REPLACE INTO claim(entity,entity_id,field,value,source,source_url,licence,retrieved_at,via)
                      VALUES('volume',?,'isbn_refuted',?,'openbd',?,?,?,'')""",
                   (vid, "%s|series:%s" % (isbn, (records[isbn].get("title") or "").strip()),
                    "https://api.openbd.jp/v1/get?isbn=" + isbn, LICENCE["openbd"], NOW))
    if verbose:
        print("  registry witness: %d Japanese ISBNs refuted as another work's book, on %d lines"
              % (len(out), len({rid for rid in lines for vid, _ in lines[rid] if vid in out})), flush=True)
    return out


def confirm(db, fetch=None, verbose=True):
    """The other ISBNs the registry-refuted rows carry, judged by the registry: a pass of its own, over the claims
    as they stand, run before each resolve (tier0/rebuild_all.sh) -- a duplicate line folded in at stage 6c brings
    its row's claims with it. fetch(isbns) -> {isbn: the registry's summary}; without one nothing is confirmed.
    An ISBN one of the row's `isbn13` claims carries is the row's book when ALL hold:
      - the registry has a record for it and the record names the row's work;
      - the record's publication month is within SAME_BOOK of a date the articles give the row (the work's name
        alone would also fit another volume, a reprint, a box set);
      - no other Japanese row carries or claims it, except the same volume number of the same work (the twin row
        of a duplicate line). Another work's row: it is that work's book. Another volume of this work: a cell
        pasted up one row, and taking it would empty that volume (tier2/sanity.py rule B keeps the lower number).
    Rewrites the `isbn_confirmed` claims from nothing each time: one per row that has any, '<isbn>[,<isbn>...]'
    in order, under the registry's name and licence like the refutation, its source_url the first one's record.
    Nothing is supplied: the ISBN is an article's claim, and the registry only says which claim is the registered
    book. The registry's date for a confirmed ISBN is not claimed for the row.
    -> {row: [confirmed ISBNs]}."""
    db.execute("DELETE FROM claim WHERE entity='volume' AND field='isbn_confirmed' AND source='openbd'")
    rows = {}                                                # refuted row -> (its work, its number, the refuted ISBN)
    for vid, value, wid, num in db.execute("""SELECT k.entity_id, k.value, rl.work_id, v.number FROM claim k
            JOIN volume v ON v.id=k.entity_id JOIN release_line rl ON rl.id=v.release_line_id
            WHERE k.entity='volume' AND k.field='isbn_refuted' AND k.source='openbd' AND rl.market='JP'"""):
        rows[vid] = (wid, num, value.partition("|")[0])
    others = {}
    for vid, (_, _, refuted) in rows.items():
        typed = {digits(v) for (v,) in db.execute(
            "SELECT value FROM claim WHERE entity='volume' AND entity_id=? AND field='isbn13'", (vid,))}
        alts = sorted(i for i in typed if len(i) == 13 and i.isdigit() and i != refuted)
        if alts:
            others[vid] = alts
    recs = (fetch(sorted({i for alts in others.values() for i in alts})) or {}) if others and fetch else {}
    sure = {}
    if recs:
        names, own = _names(db), _own(db)
        where = collections.defaultdict(set)                 # ISBN -> (work, number) of each Japanese row with it
        for wid, num, isbn in db.execute("""
                SELECT rl.work_id, v.number, v.isbn13 FROM volume v JOIN release_line rl ON rl.id=v.release_line_id
                WHERE rl.market='JP' AND v.isbn13 IS NOT NULL
                UNION SELECT rl.work_id, v.number, k.value FROM claim k JOIN volume v ON v.id=k.entity_id
                JOIN release_line rl ON rl.id=v.release_line_id
                WHERE k.entity='volume' AND k.field='isbn13' AND rl.market='JP'"""):
            where[digits(isbn)].add((wid, num))
        for vid, alts in sorted(others.items()):
            wid, num, _ = rows[vid]
            ok = []
            for isbn in alts:
                r = recs.get(isbn)
                if not r:
                    continue
                m = month(parse_openbd_pubdate(r.get("pubdate")))
                if (names(wid, "%s %s" % (r.get("title") or "", r.get("series") or "")) and m
                        and any(apart(m, o) <= SAME_BOOK for o in own.get(vid, ()))
                        and not where.get(isbn, set()) - {(wid, num)}):
                    ok.append(isbn)
            if ok:
                sure[vid] = ok
                db.execute("""INSERT OR REPLACE INTO claim(entity,entity_id,field,value,source,source_url,licence,retrieved_at,via)
                              VALUES('volume',?,'isbn_confirmed',?,'openbd',?,?,?,'')""",
                           (vid, ",".join(ok), "https://api.openbd.jp/v1/get?isbn=" + ok[0], LICENCE["openbd"], NOW))
    if verbose:
        print("  registry witness: %d refuted row(s) carry another ISBN; the registry confirms it as the row's own book on %d"
              % (len(others), len(sure)), flush=True)
    return sure


def main(argv):
    """python3 tier1/registry_witness.py DB -- the confirmation pass, asking through the project's cached client.
    Exit 1 when the registry did not answer: carrying on would ship those rows without the ISBN an article gives
    them and say nothing (an answer is kept by ISBN once given, so this can only happen for an ISBN never answered)."""
    import sqlite3
    import verify
    if len(argv) != 1:
        print("usage: registry_witness.py DB", file=sys.stderr)
        return 2
    failed = []
    db = sqlite3.connect(argv[0])
    confirm(db, lambda isbns: verify.openbd_records(isbns, failed=failed))
    db.commit()
    db.close()
    if failed:
        print("registry witness: the registry did not answer about %d ISBN(s) of refuted rows; they would ship "
              "without the ISBN another article gives them. Stopping: run the build again." % len(failed), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
