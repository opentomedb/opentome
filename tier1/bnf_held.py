#!/usr/bin/env python3
"""Stage 7c -- what the French national library holds of a stalled French line's set (2026-12-09).

A licensed line reads `stalled` when its list stops well short of the original and nothing on it is dated in two
years (export/line_status.py). For a French line that is often the LIST stopping, not the edition: nobody kept
the article's table up. The national library receives every book published in France (legal deposit) and hangs
the volumes of one edition under one set record (UNIMARC 461 $0). This stage asks, for each French line the
export would call stalled, which volumes that set holds, and writes the answer down as the library's claim
(`release_line.held_volumes`: {"sets": [the set numbers], "volumes": [[number, year or null, the volume's
record], ...], "date_precision": "year", "date_type": "published"} -- the years are the library's coded
publication years, and the claim says so -- its source the set's own record). The export reads it
(line_status.held_extent): volumes held past the line's last listed one, dated no earlier than that one, say
how far the edition went, and the line is called stalled only if the edition read that far still is. Nothing
else comes of it -- no volume, no date, no `completed`.

  candidates   the French lines a dry run of the exporter calls stalled (the exporter itself, into a temp
               folder, after this stage's earlier claims are taken out: a line it cleared is asked about again)
  the set      461 $0 of the library's records of the line's own ISBNs -- the answers stage 4a cached, one per
               ISBN (tier1/enrich_more.py), read from the cache only; an ISBN the witness refuted is another
               book's record and is not read (tier1/bnf_witness.py). A set is asked about when two of the
               line's records name it, or when it is the only set named. No title is compared anywhere.
  its volumes  bib.ens2bib any "<set number>", the interface's own key for the records of a set, through
               tier0/lib_sru.py (>= 3 s apart, a set cached whole or not at all, refreshed when older than
               BNF_REFRESH_DAYS): the records that name the set themselves, numbered by 200 $h and 461 $v
               (volume_of), each with the year the library codes as its publication year (year_of), a boxed
               set, an extra or a record of several volumes left out. An answer that
               lists none of the line's own records is no answer about the set (the interface does not
               list every set), and nothing is written from it
  no answer    the line keeps the label it has, and the stage says how many. Offline (the CI probe found the
               library unreachable) the cache answers and the build is publishable. A library that FAILS
               during the stage: one set it does not answer (a server error after the client's retries, a
               timeout) may be a slow minute or that one query, so the next set is still asked; after a
               refusal, or two sets in a row, it is not asked again in that run. A set it could not refresh
               keeps its earlier answer, which is a whole answer, and that marks nothing (every fourth week
               all the sets are asked again, and the library timed out on the 24th of a run in CI on
               2026-12-09). A line it left without ANY answer marks the build (meta bnf:degraded: built and
               gated, never published -- export/publish.sh): with a lost cache that line would otherwise
               lose the label an earlier build gave it. The sets fetched are kept, so the next build asks
               for the rest. A failure that is one set's own (own_failure: the library rejects the query,
               miscounts its answer, or has stopped listing a set the cache holds) is no failure of the
               library: the set's earlier answer stands, or its line goes unanswered, the next set is
               asked, and the build is not marked -- the sets come from records cached for good, so a set
               the library drops is asked about in every build from then on. More than OWN_MAX such sets in
               one run, with no earlier answer, is the library failing after all.

Run: python3 tier1/bnf_held.py DB [CARRY]
"""
import collections, contextlib, datetime, io, json, os, re, shutil, sqlite3, sys, tempfile
import urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
for _d in ("tier0", "schema"):
    sys.path.insert(0, os.path.join(ROOT, _d))
import lib_sru as SRU
import bnf_unimarc as U
import dnb_marc as M
import bnf_witness as W
import enrich_more as E
from load import LICENCE

FIELD = "held_volumes"
QUERY = 'bib.ens2bib any "%s"'
BUDGET = 200                 # live requests a run: a cold one asks about every candidate's set once (~80)
OWN_MAX = 3                  # sets that may fail on their own account in one run before it is the library failing
YEAR = re.compile(r"^(19|20)[0-9]{2}$")
# What the years of a claim are, said in the claim itself (never a bare date): the library's coded publication
# year of each volume's record, known to the year. The exporter reads the years only under this label.
DATES = {"date_precision": "year", "date_type": "published"}


def cap(bnf, environ):
    """The client's default cap is 60 live requests a process, fewer than a cold run of this stage needs.
    <NAME>_MAX_REQUESTS in the environment still rules."""
    if not environ.get(bnf.name.upper() + "_MAX_REQUESTS"):
        bnf.budget = BUDGET


def own_failure(e):
    """A failure that is one set's and not the library's: an SRU diagnostic for the query, an answer that comes
    back empty where the cache holds records or announces more records than it returns, a request the library
    rejects or does not know (HTTP 400, 404). Anything else -- a refusal (401, 403, 429: it is turning the
    client away, and is not asked again), a 5xx after the client's retries, a transport error, the request cap
    -- is the library, or this run, failing (tier0/lib_sru.py search(own=))."""
    return isinstance(e, SRU.SourceDiagnostic) or (isinstance(e, urllib.error.HTTPError) and e.code in (400, 404))


def refusal(e):
    """The library turning this client away, or this run at its cap: nothing more is asked. A timeout or a
    server error says less -- it may be one slow minute, or that one query."""
    return isinstance(e, (SRU.SourceThrottled, SRU.SourceBudget)) or (
        isinstance(e, urllib.error.HTTPError) and e.code in (401, 403, 429))


def home_sets(records):
    """The sets to ask about, from the parsed records of a line's own ISBNs (bnf_witness.parse_record): every
    set two or more of them name, else the only set named. A set link is 461 $0, the set's record number: a set
    known by its title only is no link, and a record that is not the ISBN's own says nothing."""
    named = collections.Counter(r["set_id"] for r in records
                                if r.get("own") and re.fullmatch(r"\d{8}", r.get("set_id") or ""))
    twice = sorted(s for s, k in named.items() if k >= 2)
    return twice or (sorted(named) if len(named) == 1 else [])


def year_of(r):
    """The year a record's book was published: the library's coded date (100 $a, positions 9-12) when its type
    (position 8) is `d`, a book published within one year, and the year is a year. Nothing else is read: the
    publication statement (214 / 210 $d) also carries legal-deposit and printing years ('DL 2006', 'impr. 2011'),
    an uncertain date codes its earliest year and a span its first, and those are other kinds of date. Measured
    2026-12-09: all 642 records of the 64 sets are of type `d` with a year; in 3 the statement's year differs."""
    a = M.first(r, "100", "a") or ""
    return a[9:13] if a[8:9] == "d" and YEAR.match(a[9:13]) else None


def volume_of(h, v):
    """The number the library gives a volume within its set. 461 $v is its place in the set, 200 $h what the book
    says. One number in $h is the volume's ('Vol. 12', 'Livre 1') and must agree with the place when both are
    there ('vol. 110' in place 10, part 2 of an arc in place 4: no number); an $h with no digit at all ('Volume
    un', 'IV') leaves it to the place; an $h with several numbers ('Vol. 9-10', 'Saison 2, vol. 3') gives none.
    Measured on the 64 sets of 2026-12-09: 638 of 642 records get a number (the witness's stricter reader, made
    to compare a record with one row, leaves out the nine whose $h is in words, roman or 'Livre N')."""
    said = re.findall(r"\d+", h or "")
    m = W._NUMBER.match((v or "").strip())
    place = int(m.group(1)) if m else None
    if len(said) > 1 or (v and v.strip() and place is None):
        return None
    if said:
        return int(said[0]) if place in (None, int(said[0])) else None
    return place


def _set_records(pages, set_id):
    """The records of a set's answer that name the set themselves (461 $0)."""
    return [r for text in pages for r in U.records(text) if U.head_number(r) == int(set_id)]


def set_arks(pages, set_id):
    """Every record of the set in its answer, numbered or not: what the answer is checked against the line by."""
    return {U.ark(r) or r["cf"]["001"] for r in _set_records(pages, set_id)}


def set_volumes(pages, set_id):
    """The numbered volumes in a set's answer -> [[number, year or None, ark], ...] in order. Only a record that
    names the set itself (461 $0) is the set's; a boxed set, an extra and a record of several volumes are no
    volume (bnf_unimarc.excluded_kind); the number is volume_of's."""
    out = {}
    for r in _set_records(pages, set_id):
        n = None if U.excluded_kind(r) else volume_of(M.first(r, "200", "h"), M.first(r, "461", "v"))
        if n is not None:
            key = U.ark(r) or r["cf"]["001"]
            out[(n, key)] = [n, year_of(r), key]
    return in_order(out.values())


def in_order(volumes):
    """[number, year or None, record] entries by number, an undated one before a dated one of its number, then
    by record: two records can share a number, and None does not compare with a year."""
    return sorted(volumes, key=lambda v: (v[0], v[1] or "", v[2]))


def line_records(db, rid):
    """The library's record of each of a line's ISBNs, from the answers stage 4a cached. Nothing is asked."""
    out = []
    for (isbn,) in db.execute("""SELECT v.isbn13 FROM volume v WHERE v.release_line_id=? AND v.isbn13 IS NOT NULL
            AND NOT EXISTS (SELECT 1 FROM claim c WHERE c.entity='volume' AND c.entity_id=v.id AND c.field='isbn_refuted')
            ORDER BY v.id""", (rid,)).fetchall():
        rec = W.parse_record(E.cached_xml(E.bnf_isbn_url(isbn)), isbn)
        if rec:
            out.append(rec)
    return out


def candidates(db_path, carry=None):
    """The French lines the export would call stalled: a dry run of the exporter into a temp folder, with the
    carried file the real export gets, so that the two agree on every line."""
    sys.path.insert(0, os.path.join(ROOT, "export"))
    import to_mangarr
    tmp = tempfile.mkdtemp(prefix="opentome-held-dry-")
    try:
        out = os.path.join(tmp, "dry.sqlite")
        with contextlib.redirect_stdout(io.StringIO()):
            to_mangarr.export(db_path, out, carry or None)
        art = sqlite3.connect(out)
        rids = [r for (r,) in art.execute(
            "SELECT tome_id FROM series WHERE country='FR' AND status='stalled' ORDER BY tome_id")]
        art.close()
        return rids
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def record_degraded(db, bnf, failed, reason):
    """meta bnf:degraded, this stage's part. Stage 3f owns the key and has written or cleared it earlier in the
    build (tier0/build_krcn.py record_meta); this stage adds its own part under `held` (or writes the key, marked
    round 'held', when 3f left none) and takes away what an earlier run of itself left. -> the reason, or None.
    reason: why a line was left without an answer by the library's failure. A set that could not be refreshed
    and kept its earlier answer is no reason: that answer is whole, as the one an offline build reads."""
    old = db.execute("SELECT value FROM meta WHERE key='bnf:degraded'").fetchone()
    cur = json.loads(old[0]) if old else None
    if cur is not None:
        cur = None if cur.get("round") == "held" else {k: v for k, v in cur.items() if k != "held"}
    why = reason
    if why:
        val = {"reason": why, "kept_previous": list(bnf.degraded_queries), "unanswered": list(failed)}
        cur = dict(cur, held=val) if cur else dict(val, round="held")
    db.execute("DELETE FROM meta WHERE key='bnf:degraded'")
    if cur:
        db.execute("INSERT INTO meta(key,value) VALUES('bnf:degraded',?)", (json.dumps(cur),))
    return why or None


def run(db_path, carry=None, bnf=None, candidates_of=None):
    if bnf is None:
        import bnf_sru
        bnf = bnf_sru.BNF
    db = sqlite3.connect(db_path)
    db.execute("DELETE FROM claim WHERE entity='release_line' AND field=?", (FIELD,))
    db.commit()                                      # the dry run reads the file: without this stage's claims
    cands = (candidates_of or candidates)(db_path, carry)
    rep = {"candidates": len(cands), "asked": 0, "written": 0, "unread": [], "no_set": [], "unlisted": [],
           "unanswered": []}
    answers, failed, alone, missed = {}, [], [], []
    down, broke, streak = [None], [None], [0]        # why it is not asked any more; why a line has no answer;
                                                     # how many sets in a row it has failed on

    def volumes(set_id):
        """(the set's volumes, when the library was asked, every record it lists) or None when it gave no answer."""
        q = QUERY % set_id
        if q in answers:
            return answers[q]
        answers[q] = None
        live = bnf.live
        try:
            if down[0]:                              # it is failing in this run and is not asked again;
                if not bnf.cached_set(q):            # a set the cache holds whole still answers
                    raise SRU.SourceIncomplete(down[0])
            else:
                bnf.search(q, refresh=True, own=own_failure)
        except SRU.SourceOfflineMiss:
            missed.append(q)
            return None
        except SRU.SourceNoAnswer as e:              # the set's own failure: the next set is still asked ...
            alone.append(q)
            if len(alone) > OWN_MAX:                 # ... unless set after set fails so: that is the library
                down[0] = broke[0] = "%d sets failed on their own account in one run, the last: %s" % (
                    len(alone), str(e)[:160])
            return None
        except SRU.SourceIncomplete as e:            # the library's failure: this line has no answer. One set
            failed.append(q)                         # it does not answer may be a slow minute or that one
            broke[0] = broke[0] or str(e)[:200]      # query, so the next set is still asked; a refusal, or
            streak[0] += 1                           # two sets in a row, and it is not asked again
            if not down[0] and (streak[0] > 1 or refusal(e.__cause__)):
                down[0] = str(e)[:200]
            return None
        if bnf.live > live:
            streak[0] = 0
        _, pages, at = bnf.cached_set(q)
        answers[q] = (set_volumes(pages, set_id),
                      datetime.datetime.fromtimestamp(at, datetime.timezone.utc).isoformat(timespec="seconds"),
                      set_arks(pages, set_id))
        rep["asked"] += 1
        return answers[q]

    for rid in cands:
        recs = line_records(db, rid)
        if not recs:
            rep["unread"].append(rid)
            continue
        sets = home_sets(recs)
        if not sets:
            rep["no_set"].append(rid)
            continue
        got = [volumes(s) for s in sets]
        if any(g is None for g in got):
            rep["unanswered"].append(rid)
            continue
        # An answer that lists none of the line's own records naming the set says nothing about the set: the
        # interface does not list it (one set of 64 on 2026-12-09, not even its own record). Every other answer
        # listed all of them.
        if any(not ({r["ark"] for r in recs if r["set_id"] == s} & g[2]) for s, g in zip(sets, got)):
            rep["unlisted"].append(rid)
            continue
        db.execute("""INSERT OR REPLACE INTO claim(entity,entity_id,field,value,source,source_url,licence,retrieved_at,via)
                      VALUES('release_line',?,?,?,'bnf',?,?,?,'')""",
                   (rid, FIELD, json.dumps({"sets": sets, "volumes": in_order(v for g in got for v in g[0]), **DATES},
                                           ensure_ascii=False),
                    U.url(U.ark_for(sets[0])), LICENCE["bnf"], min(g[1] for g in got)))
        rep["written"] += 1
    rep["alone"] = list(alone)
    rep["not_refreshed"] = list(dict.fromkeys(list(bnf.unrefreshed) + list(bnf.degraded_queries)))
    rep["degraded"] = record_degraded(db, bnf, failed + (alone if len(alone) > OWN_MAX else []), broke[0])
    rep["live"] = bnf.live
    db.commit()
    db.close()
    print("  held volumes: %d stalled French line(s); %d set(s) read (%d live request(s)), %d answer(s) written; "
          "%d line(s) with no library record of their own, %d whose records name no set, %d whose set the "
          "library's interface does not list"
          % (rep["candidates"], rep["asked"], rep["live"], rep["written"], len(rep["unread"]), len(rep["no_set"]),
             len(rep["unlisted"])), flush=True)
    if rep["not_refreshed"]:
        print("  held volumes: %d set(s) could not be refreshed (%s): their earlier answer stands"
              % (len(rep["not_refreshed"]), "the library failed: %s" % bnf.degraded if bnf.degraded else
                 "on their own account, the library answers for others"), flush=True)
    if rep["unanswered"] or rep["degraded"]:
        why = ((["the library failed: %s" % rep["degraded"]] if rep["degraded"] else [])
               + (["%d set(s) it gave no usable answer for" % len(alone)] if alone else [])
               + (["%d set(s) not in the cache while offline" % len(missed)] if missed else []))
        print("::warning::the French national library left %d line(s) unanswered (%s): they keep the label they "
              "have%s" % (len(rep["unanswered"]), "; ".join(why),
                          " -- this build will not publish" if rep["degraded"] else ""), flush=True)
    return rep


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    import bnf_sru
    cap(bnf_sru.BNF, os.environ)
    run(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None, bnf=bnf_sru.BNF)
