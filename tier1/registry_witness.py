"""Japan's book registry as a witness against an article's ISBN (2026-12-08).

A Japanese volume takes its ISBN from a Wikipedia row. Some tables were started from another series' table and
kept its ISBNs: thirteen rows of one light novel carried the ISBNs of another's volumes 1-13, Assassination
Classroom's rows 1 and 3 Terra Formars' 1 and 3, World Trigger 5 Assassination Classroom 5's. The registry's
record for an ISBN (openBD, which the enrichment already reads for its date: tier1/enrich.py) says whose book it
is, in its title and series. This module names the rows whose record is another catalogue work's book. It only
ever REFUTES: the ISBN is held (tier2/sanity.py rule D) and nothing is written in its place; the registry's date
for that ISBN is the other book's and is not claimed for the row either.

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
more. What (a) and (b) guarantee bounds the cost of a wrong hold: the registry's own title says the book is
another work's, and that work's line keeps the ISBN -- the worst case is the second listing of a book listed
twice losing its ISBN.

Measured on the catalogue of 2026-12-08 (62,193 Japanese volumes with an ISBN, 57,590 with a record): 123 rows
meet (a) and (b). 41 of them are dated within a month of the registry's month -- the double listings (Attack on
Titan: Junior High, KonoSuba: An Explosion on This Wonderful World!, Umamusume: Cinderella Gray). 72 are more
than a month away (46 by more than a year); with (c), 67 ISBNs on 36 lines are refuted, 63 of 66 checked at the
very row number the other work lists the ISBN under. Tightenings the review proposed and withdrew once measured:
the other work's own row dated like the registry (drops one plain paste because that article is two months off);
a five-character floor for (c) (drops ten pastes; the seven short titles involved name 86 records on their own
lines and one elsewhere, itself a paste); a neighbour that also names the other work not counting (changes
nothing, and would spare a spin-off's line copied from its parent's table); withholding a whole line no row of
which is registered under its work (its only matches were four legitimate double listings). Left uncaught, by
design: a paste between books published in the same or the next month, a table copied with its dates, and lines
of one or two volumes.
"""
import collections, datetime, os, sys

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


def refute(db, records, verbose=True):
    """records: {isbn: the registry's summary (title, series, pubdate)} of the Japanese ISBNs the enrichment read.
    Judges every Japanese line and records each refuted ISBN as an `isbn_refuted` claim, '<isbn>|series:<the
    record's title>', its source_url the record. -> {volume id: (isbn, the work whose book it is)}."""
    titles = collections.defaultdict(set)                    # work -> its Japanese titles
    for wid, t in db.execute("""SELECT id, native_title FROM work WHERE TRIM(COALESCE(native_title, ''))<>''
                                UNION SELECT work_id, title FROM work_title WHERE language='ja'"""):
        titles[wid].add(t)
    names = lambda wid, text: any(registry_names(t, text) for t in titles.get(wid, ()))
    lines, work_of, carriers = collections.defaultdict(list), {}, collections.defaultdict(set)
    for rid, wid, vid, isbn in db.execute("""SELECT rl.id, rl.work_id, v.id, v.isbn13 FROM volume v
            JOIN release_line rl ON rl.id=v.release_line_id WHERE rl.market='JP' AND v.isbn13 IS NOT NULL
            ORDER BY rl.id, v.id"""):
        work_of[rid] = wid
        carriers[isbn].add(wid)
        if isbn in records:
            lines[rid].append((vid, isbn))
    own = collections.defaultdict(set)                       # volume -> the months the articles give it
    for vid, val in db.execute("""SELECT entity_id, value FROM claim WHERE entity='volume' AND field='release_date'
                                  AND source IN (%s)""" % ",".join("?" * len(ARTICLE)), ARTICLE):
        if month(val):
            own[vid].add(month(val))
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
    for vid, (isbn, _) in out.items():
        db.execute("""INSERT OR REPLACE INTO claim(entity,entity_id,field,value,source,source_url,licence,retrieved_at,via)
                      VALUES('volume',?,'isbn_refuted',?,'opentome',?,?,?,'')""",
                   (vid, "%s|series:%s" % (isbn, (records[isbn].get("title") or "").strip()),
                    "https://api.openbd.jp/v1/get?isbn=" + isbn, LICENCE["openbd"], NOW))
    if verbose:
        print("  registry witness: %d Japanese ISBNs refuted as another work's book, on %d lines"
              % (len(out), len({rid for rid in lines for vid, _ in lines[rid] if vid in out})), flush=True)
    return out
