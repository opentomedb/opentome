"""The Library of Congress SRU client (docs/krcn-design.md §3, §4; R7). http://lx2.loc.gov:210/lcdb,
SRU 1.1, marcxml; no key, no documented limit -- serial, 20 s apart by default (LOC_INTERVAL
overrides, never below lib_sru's 3 s floor): the 2026-09-27 run was cut off by dropped connections
after ~120 requests at 3 s. A dropped connection counts as a refusal (LOC.transport_stops): the
second transport error or 429/503 anywhere in a run stops LoC for the rest of the run.

Diagnostic 61, "First record position out of range", arrives as HTTP 200. It is a FAILED PAGE,
never cached. The spike (137 requests) found it page-size dependent and partly transient -- at
startRecord=1 on sets of 63-137 records, three pages that failed 3 times at 100 worked at 50, two
failed pages later worked unchanged -- so every page goes through a ladder:

  1. the same page again: at most RETRIES attempts, RETRY_WAIT s apart;
  2. the same record range at the next smaller size (100 -> 50 -> 25), each sub-page laddered;
  3. slices of the query, each paged by this same ladder: an ISBN stem into its ten next-digit
     prefixes (97988554* -> 979885540* ... 979885549*); a subject channel by year plus a no-year
     remainder -- ONLY once the Task 8 probe confirmed the year index (YEAR_INDEX, NO_YEAR; plan
     ruling P11). At most MAX_DEPTH levels of slices.
Completeness -- controller ruling 2026-09-27 (duplicate positions; amends §3 / R7 for LoC): a set
or slice is complete when every position 1..n was delivered (full pages, no failed page, every
page announcing the same n -- a set that changes during paging is incomplete, never laddered) and,
when distinct < n, repeated full reads at 50 (then 25) add no record the earlier reads lacked.
A sliced stem (sliced only for a failed page) is complete when every slice is, their union is at
most the stem's count (a set record matches every prefix its volume ISBNs fall under; the count
also holds the duplicate positions) and a re-probe shows the count unchanged. Cached whole or not
at all (lib_sru's manifest). Exhausted or incomplete with a previous complete set: that set,
meta 'loc:degraded', no publish. With none: the stage fails.

Each run first sends the canary (bath.isbn=9781975319434, the Solo Leveling set record): exactly
one record, 040 $a DLC -- else the stage fails. LOC_OFFLINE=1 reads it from the cache (P12).

    python3 tier0/loc_sru.py            # fetch every channel (cached), write build/loc-report.json
    python3 tier0/loc_sru.py --probe    # the one-off year-index probe (<= 10 live requests)
"""
import datetime, json, os, re, sys, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lib_sru as SRU
import dnb_marc as M
import loc_marc as LM

LOC = SRU.Source("loc", "http://lx2.loc.gov:210/lcdb", "1.1", "marcxml", 100,
                 "US government work, LoC-created records only", budget=400)
LOC.interval = max(3.0, float(os.environ.get("LOC_INTERVAL", "20") or 20))
LOC.transport_stops = True
SIZES = (100, 50, 25)
RETRIES = 3
RETRY_WAIT = 10
# diagnostics 61 and 48 ("Query feature unsupported", drawn on 2026-12-30 by queries whose twins had just been
# answered; the same requests worked later), a short, a crossed (foreign) and a malformed page go down the ladder
LADDERED = ("61", "48", "short", "crossed", "malformed")
MAX_DEPTH = 2
WINDOW = 500                       # reachable positions per result set (R7, diag 61 past ~500); a larger
                                   # ISBN stem is sliced before any page (C0 ruling 2026-09-29)
CANARY = "bath.isbn=9781975319434"
# Set by the Task 8 probe (Step 5); None = subject channels cannot be sliced (rung 3 unavailable).
YEAR_INDEX = None
NO_YEAR = None                     # probed 2026-09-27: LoC takes dc.date= only (dc.date>0 is
                                   # diagnostic 19; bath.date / date diagnostic 16) -- no remainder

# §4: registrant stems of the ISBNs already on the carry's EN KR/CN lines (counts measured 2026-09-27)
STEMS = ("97984009", "97988554", "9781975", "97807595", "978159816", "978159182", "978159532",
         "978199025", "978168579", "978163858", "979888843", "979889160", "9781998854", "9781990778")
SUBJECTS = ('dc.subject="Comic books, strips, etc.--Korea"', 'dc.subject="Comic books, strips, etc.--China"',
            'dc.subject="Comic books, strips, etc.--Taiwan"', 'dc.subject="webcomics"', 'dc.subject="manhwa"',
            'dc.subject="Graphic novels" and dc.subject="Korea"', 'dc.subject="Graphic novels" and dc.subject="China"',
            'dc.subject="Comics (Graphic works)" and dc.subject="Korea"', 'dc.subject="manhua"',
            'cql.anywhere="translated from the Korean"')
CHANNELS = [("isbn %s" % s, "bath.isbn=%s*" % s) for s in STEMS] + \
           [("subject %d" % i, q) for i, q in enumerate(SUBJECTS, 1)]
REPORT = os.path.join(SRU.ROOT, "build", "loc-report.json")


class LadderExhausted(RuntimeError):
    """Diagnostic 61 / a short page at every page size. .n carries the set's count (set by _ladder)
    so the pager slices without probing the count again."""
    n = None


class LocCanaryFailed(RuntimeError):
    pass


class LocIncomplete(RuntimeError):
    """Duplicate positions that repeated reads could not confirm: an incomplete set (degraded rule).
    Not a failed page, so never sliced."""


def _where(url):
    """'query' start N size M -- the ladder log (the netlog shows a diagnostic page as a plain 200)."""
    q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    return "%r start %s size %s" % (q["query"][0], q["startRecord"][0], q["maximumRecords"][0])


def _retry61(fn):
    for attempt in range(RETRIES):
        try:
            return fn()
        except SRU.SourceDiagnostic as e:
            if e.code not in LADDERED:
                raise
            print("    loc diagnostic %s (attempt %d/%d): %s" % (e.code, attempt + 1, RETRIES, _where(e.url)), flush=True)
            if attempt == RETRIES - 1:
                raise
            LOC.sleep(RETRY_WAIT)


def _count(query):
    """numberOfRecords from a fresh maximumRecords=1 probe (the spike's 40 probes never drew 61)."""
    return SRU.count(_retry61(lambda: LOC.get(LOC.url_for(query, 1, 1), force=True)))


_ISBN_QUERY = re.compile(r"bath\.isbn=(\d+)(\*?)")
_NUMBER = re.compile(r"[0-9][0-9\- ]*[0-9Xx]")


def foreign(query, text):
    """The 001s of the records on a page that cannot answer an ISBN search: a crossed result set.

    The gateway sometimes answers a search with the right numberOfRecords and ANOTHER search's
    records (live 2026-11-06: bath.isbn=9789811286315 came back as two hymn records, and as the right
    two a minute later; the 97807595* page 101-200 cached on 2026-09-29 holds 50 records without any
    ISBN of the stem). Every record is distinct and the page is full, so the completeness rules pass
    and the search's own records are silently missing. An ISBN search can be checked: a record
    answers it when a 020 / 024 $a or $z starts with the stem (equals the ISBN, for an exact search)
    -- as written (LoC indexes a bad check digit and a malformed cancelled number as they stand), as
    an ISBN-10 under 978, or normalised. Measured on the cached sets: 4,476 records, the 50 crossed
    ones are the only misses. A subject search has no such test ([] always)."""
    m = _ISBN_QUERY.fullmatch(query)
    if not m:
        return []
    stem, wild = m.group(1), bool(m.group(2))
    out = []
    for r in M.records(text):
        forms = set()
        for tag in ("020", "024"):
            for f in M.fields(r, tag):
                for c, v in f:
                    if c in ("a", "z") and v:
                        n = _NUMBER.match(v.strip())
                        raw = re.sub(r"[- ]", "", n.group(0)) if n else ""
                        forms |= {raw, "978" + raw[:9] if len(raw) == 10 else "", M._isbn13(v) or ""}
        forms.discard("")
        if not any(x.startswith(stem) if wild else (x == stem or (len(x) == 12 and stem.startswith(x))) for x in forms):
            out.append(r["cf"]["001"])
    return out


def _fetch_page(query, u, start, size, last):
    """One live page; a page holding fewer records than its range is a failed page ('short'),
    laddered like diagnostic 61. A page announcing another count than the set's means the set
    changed during paging: LocIncomplete, not laddered (re-paging cannot repair it) -- a
    diagnostic-61 page included, when its body carries a numberOfRecords (a set that shrank below
    startRecord answers 61; laddering it would cost ~20 requests for nothing)."""
    try:
        text = LOC.fetch(u)
    except SRU.SourceDiagnostic as e:
        if e.n is not None and e.n != last:
            raise LocIncomplete("%r changed during paging: %d announced, page says %d" % (query, last, e.n))
        raise
    got, want = len(SRU.ID_001.findall(text)), min(size, last - start + 1)
    print("    loc page %s: %d records (numberOfRecords %d)" % (_where(u), got, SRU.count(text)), flush=True)
    if SRU.count(text) != last:
        raise LocIncomplete("%r changed during paging: %d announced, page says %d" % (query, last, SRU.count(text)))
    if got < want:
        raise SRU.SourceDiagnostic("short", "%d records, the range holds %d" % (got, want), u)
    try:
        bad = foreign(query, text)
    except M.ET.ParseError as e:       # a cut-off answer: a failed page as well, never stored
        raise SRU.SourceDiagnostic("malformed", "the page is not well-formed XML (%s)" % e, u) from e
    if bad:                            # a crossed result set: a failed page, never stored (see foreign)
        raise SRU.SourceDiagnostic("crossed", "%d of %d records carry no ISBN the search asks for (001 %s)"
                                   % (len(bad), got, ", ".join(bad[:5])), u)
    return text


def _page(query, start, size, last):
    """Records start .. min(start + size - 1, last), through rungs 1 and 2 -> [(url, text)]."""
    u = LOC.url_for(query, start, size)
    try:
        return [(u, _retry61(lambda: _fetch_page(query, u, start, size, last)))]
    except SRU.SourceDiagnostic as e:
        if e.code not in LADDERED:
            raise
    smaller = [s for s in SIZES if s < size]
    if not smaller:
        raise LadderExhausted("%r records %d-%d: diagnostic 61 / short page at every page size"
                              % (query, start, min(start + size - 1, last)))
    print("    loc ladder: %r records %d-%d re-paged at %d" % (query, start, min(start + size - 1, last), smaller[0]),
          flush=True)
    out = []
    for s in range(start, min(start + size, last + 1), smaller[0]):
        out += _page(query, s, smaller[0], last)
    return out


# Duplicate positions -- controller ruling 2026-09-27 (amends spec §3 / R7 for LoC). The gateway
# can return one record at two positions of a result set (live: a single 36-record response of
# bath.isbn=9798855419* held one 001 twice), so "distinct == numberOfRecords" cannot hold. A LoC
# set or slice is COMPLETE when (a) every position 1..n was delivered (full pages, no failed page;
# a failed page goes down the ladder, and only a failed page -- or, since the C0 ruling of 2026-09-29, a
# stem announcing more than WINDOW positions -- ever leads to ISBN-prefix slices) and
# (b) when distinct < n, the gap is accepted and reported as unconfirmed (option 1, one read -- Nick
# 2026-09-29; this replaced the 09-27 rule of confirming reads at 50 and 25, which never agree on LoC's
# Yen stems). Verified sets are accepted through lib_sru's per-source hook (LOC.accept);
# the generic distinct == n rule stays for BnF / DNB.
VERIFIED = {}                      # query -> distinct records of a verified set with duplicates
PENDING = {}                       # query -> duplicate info (or None) of this read, not yet stored


def _dups_path():
    return os.path.join(LOC.cache, "loc-dups.json")


def _dups():
    try:
        with open(_dups_path(), encoding="utf8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _family(query, k):
    """k is the set itself or one of its ISBN slices."""
    return k == query or (query.startswith("bath.isbn=") and k.startswith(query[:-1]) and k.endswith("*"))


def _note_dups(query, entry):
    """Stage (entry) or clear (None) a set's or slice's duplicate positions for this read."""
    PENDING[query] = entry


def _commit_dups(query):
    """The set was just stored whole: its read's duplicate info replaces the family's old entries
    in .cache/loc-dups.json, so the report never shows a stale slice."""
    d = {k: v for k, v in _dups().items() if not _family(query, k)}
    d.update({k: v for k, v in PENDING.items() if v is not None and _family(query, k)})
    os.makedirs(LOC.cache, exist_ok=True)
    SRU._store(_dups_path(), json.dumps(d, sort_keys=True, indent=0))


def _read(query, n, size):
    """One full read of the set at this page size (each page through rungs 1 and 2)."""
    staged = []
    for start in range(1, n + 1, size):
        staged += _page(query, start, size, n)
    return staged


def _ids(staged):
    return [i for _, t in staged for i in SRU.ID_001.findall(t)]


def _twice(ids):
    seen, out = set(), set()
    for i in ids:
        (out if i in seen else seen).add(i)
    return out


def _ladder(query, n=None):
    if n is None:
        n = _count(query)
    try:
        if n > WINDOW and slices(query):
            raise LadderExhausted("%r announces %d, past the %d-position window" % (query, n, WINDOW))
        return _verified(query, n)
    except LadderExhausted as e:
        e.n = n
        raise


def _verified(query, n):
    VERIFIED.pop(query, None)
    if n == 0:
        _note_dups(query, None)
        return 0, []
    staged = _read(query, n, SIZES[0])
    first = _ids(staged)
    seen, twice = set(first), _twice(first)
    if len(seen) == n:
        _note_dups(query, None)
        return n, staged
    if len(seen) > n:
        raise LocIncomplete("%r: %d distinct records, more than the %d announced" % (query, len(seen), n))
    # Option 1, one read (Nick 2026-09-29): LoC hands out a set's records differently on each read (live
    # C0: 979885540* 223, re-reads found [0, 5, 1] new), so agreeing reads cannot be had, and the 7x cost
    # of re-reading at 50 and 25 does not fit the 400-request budget. The one read is accepted; the gap
    # (announced - distinct: duplicate positions and/or records this read did not deliver) is reported.
    reads = [(SIZES[0], len(seen), 0)]
    print("    loc unconfirmed: %r announced %d; one read holds %d distinct (%d positions not confirmed)" % (
        query, n, len(seen), n - len(seen)), flush=True)
    VERIFIED[query] = len(seen)
    _note_dups(query, {"n": n, "distinct": len(seen), "positions": n - len(seen),
                       "dup_ids": sorted(twice), "reads": reads, "unconfirmed": True})
    return n, staged


LOC.accept = lambda query, n, got: VERIFIED.get(query) == got


def slices(query):
    """Rung 3's narrower queries covering the same records ([] = cannot be sliced)."""
    m = re.fullmatch(r"bath\.isbn=(\d+)\*", query)
    if m:
        return ["bath.isbn=%s%d*" % (m.group(1), d) for d in range(10)]
    if not (YEAR_INDEX and NO_YEAR):
        return []
    y = datetime.date.today().year
    out = ["%s and %s<2000" % (query, YEAR_INDEX),
           "%s and %s>=2000 and %s<=2009" % (query, YEAR_INDEX, YEAR_INDEX)]
    out += ["%s and %s=%d" % (query, YEAR_INDEX, yr) for yr in range(2010, y + 2)]
    return out + ["%s and %s>%d" % (query, YEAR_INDEX, y + 1), NO_YEAR % query]


def pager(query, depth=0):
    """R7 for one result set -> (n, staged pages); raises LadderExhausted when even slicing fails."""
    try:
        return _ladder(query)
    except LadderExhausted as e:
        subs = slices(query) if depth < MAX_DEPTH else []
        if not subs:
            raise
        n = e.n
        print("    loc ladder: %s -- slicing %r into %d queries (depth %d)" % (e, query, len(subs), depth + 1), flush=True)
    staged, ids = [], set()
    for q in subs:
        sn, sp = pager(q, depth + 1)
        if sn == 0:
            continue
        got = {i for _, t in sp for i in SRU.ID_001.findall(t)}
        if len(got) != VERIFIED.get(q, sn):
            raise LadderExhausted("slice %r announced %d, paged %d distinct" % (q, sn, len(got)))
        ids |= got
        staged += sp
    # The ten prefixes cover the stem by construction. With duplicate positions (ruling 2026-09-27)
    # the stem's count exceeds its distinct records, and the stem itself had a failed page, so it
    # cannot be re-read: fewer distinct than announced is accepted and reported; more is not.
    if len(ids) > n:
        raise LocIncomplete("%r: its slices hold %d distinct records, the set announces %d" % (query, len(ids), n))
    n2 = _count(query)                 # one re-probe: the stem must not have moved while sliced
    if n2 != n:
        raise LocIncomplete("%r changed during slicing: %d announced, now %d" % (query, n, n2))
    VERIFIED.pop(query, None)
    if len(ids) < n:
        VERIFIED[query] = len(ids)
        _note_dups(query, {"n": n, "distinct": len(ids), "positions": n - len(ids), "dup_ids": [],
                           "reads": "sliced: shortfall inferred from the complete slices"})
    else:
        _note_dups(query, None)
    return n, staged


def search_set(query, force=False):
    """A whole result set (refreshed when older than LOC_REFRESH_DAYS) -> (n, page texts)."""
    before = (LOC._sets().get(query) or {}).get("fetched_at")
    PENDING.clear()
    n, pages = LOC.search(query, refresh=True, force=force, pager=pager)
    e = LOC._sets().get(query)
    if e and e.get("fetched_at") != before:       # stored whole just now
        _commit_dups(query)
    return n, pages


def canary():
    u = LOC.url_for(CANARY, 1, 1)
    try:
        text = _retry61(lambda: LOC.get(u, force=not LOC.offline))
    except SRU.FAIL as e:              # a diagnostic, the gateway down or refusing, an offline miss
        raise LocCanaryFailed("canary %s: %s: %s" % (CANARY, type(e).__name__, e)) from e
    try:
        recs = M.records(text)
    except M.ET.ParseError as e:
        raise LocCanaryFailed("canary %s: malformed response: %s" % (CANARY, e)) from e
    if SRU.count(text) != 1 or len(recs) != 1 or not LM.is_dlc(recs[0]):
        raise LocCanaryFailed("canary %s: expected exactly 1 DLC record, got numberOfRecords=%d, %d record(s)%s"
                              % (CANARY, SRU.count(text), len(recs),
                                 "" if not recs else ", 040 $a %r" % LM.f040a(recs[0])))


def enumerate_loc(verbose=True):
    """-> ({001: record}, report). Canary first, then every channel whole; build/loc-report.json holds
    the per-channel counts (§18: a new registrant stem shows up as a channel that stops growing)."""
    canary()
    recs, report = {}, {"channels": {}}
    for name, q in CHANNELS:
        n, pages = search_set(q)
        got = {}
        for t in pages:
            for r in M.records(t):
                got[r["cf"]["001"]] = r
        dlc = sum(1 for r in got.values() if LM.is_dlc(r))
        # a set cached before pages were checked (foreign): counted here, replaced at its next refresh
        strangers = sorted({i for t in pages for i in foreign(q, t)})
        if strangers:
            print("    WARNING loc %s: %d record(s) of the cached set answer another search (a crossed result set, "
                  "001 %s) -- its own records at those positions are missing until the set is refreshed"
                  % (name, len(strangers), ", ".join(strangers[:5])), flush=True)
        # duplicate positions (ruling 2026-09-27) of the channel's set and of its ISBN slices
        dups = {k: v for k, v in _dups().items() if _family(q, k)}
        report["channels"][name] = {"query": q, "records": n, "distinct": len(got), "dlc": dlc,
                                    "dlc_share": round(dlc / len(got), 3) if got else None,
                                    "duplicates": dups, "degraded": q in LOC.degraded_queries,
                                    "foreign": len(strangers)}
        if verbose:
            print("    loc %-14s %5d  distinct %5d  dlc %5d  (live requests so far %d)" % (
                name, n, len(got), dlc, LOC.live), flush=True)
        for k, r in got.items():
            recs.setdefault(k, r)
    report.update(distinct=len(recs), live_requests=LOC.live, degraded=LOC.degraded,
                  degraded_queries=list(LOC.degraded_queries),
                  foreign=sum(c["foreign"] for c in report["channels"].values()))
    if REPORT:                         # None: build_krcn.same_ids (8d) reads the channels, it does not report
        os.makedirs(os.path.dirname(REPORT), exist_ok=True)
        with open(REPORT, "w", encoding="utf8") as f:
            json.dump(report, f, indent=1, sort_keys=True)
    return recs, report


MAX_FOLLOW = 25                    # carried ISBNs asked for in one run (a count and a page each). More than
                                   # this is an enumeration problem, not drift: the rest is reported


def follow_up(recs, isbns, report=None):
    """Carried volumes the channels did not deliver, asked for by ISBN (2026-11-06).

    A published LoC volume is found again only while its record still matches a channel. LoC
    re-catalogued "Science battles!" v. 8 (lccn 2025398065, 005 of 2026-10-06): new subject headings,
    no "Comic books, strips, etc.--Korea", an ISBN under no §4 stem. No channel returned the record
    any more and the published line vanished from the build (run 42139196651). A one-read set that
    did not deliver a record (ruling 2026-09-29) loses a volume the same way.

    isbns: the ISBNs of the carry's LoC lines (krcn_identity.carried_isbns). Each one that no DLC
    record of this run carries is asked for by itself, `bath.isbn=<isbn>`: a result set like any
    other (cached whole, refreshed with LOC_REFRESH_DAYS, the ladder). The answer's records join
    `recs` (the first copy of a record wins); R4 stays krcn_lines.loc_lines' -- a copied record is
    dropped there, and here it neither answers for an ISBN nor spares the request. A record found
    for one ISBN answers for the others it carries (a set record). At most MAX_FOLLOW ISBNs a run.

    Never raises for the source: an ISBN that cannot be asked (an offline miss, LoC degraded or
    failing, the request cap) is listed under `unanswered` and the run goes on -- degraded in the
    report (no publish: the volume was not checked). A refresh that fails on a follow-up set cached
    earlier keeps that set and degrades the run as well, like a channel's.
    -> {"asked": [isbn], "found": {isbn: [lccn]}, "gone": [isbn], "unanswered": {isbn: why}}; `gone`:
    answered, and no DLC record carries the ISBN any more. Also stored as report["follow_up"]."""
    def dlc_isbns(rs):
        return {i for r in rs if LM.is_dlc(r) for _, i, _ in LM.qualified_isbns(r)}

    have = dlc_isbns(recs.values())
    out = {"asked": [], "found": {}, "gone": [], "unanswered": {}}
    for isbn in sorted({i for i in isbns if i}):
        if isbn in have:
            continue
        if len(out["asked"]) >= MAX_FOLLOW:
            out["unanswered"][isbn] = "not asked: over the %d follow-ups of a run" % MAX_FOLLOW
            continue
        out["asked"].append(isbn)
        try:
            got = [r for t in search_set("bath.isbn=%s" % isbn)[1] for r in M.records(t)]
        except SRU.FAIL as e:
            out["unanswered"][isbn] = "%s: %s" % (type(e).__name__, str(e)[:160])
            continue
        for r in got:
            recs.setdefault(r["cf"]["001"], r)
        mine = sorted({LM.lccn(r) for r in got if LM.lccn(r) and isbn in dlc_isbns([r])})
        if mine:
            out["found"][isbn] = mine
            have |= dlc_isbns(got)
        else:
            out["gone"].append(isbn)
    if out["asked"] or out["unanswered"]:
        print("    loc follow-up: %d carried ISBN(s) no channel delivered -- found %d %s, gone %d %s, unanswered %d %s" % (
            len(out["asked"]) + len(out["unanswered"]) - sum(1 for i in out["unanswered"] if i in out["asked"]),
            len(out["found"]), sorted(out["found"].items())[:5], len(out["gone"]), out["gone"][:5],
            len(out["unanswered"]), sorted(out["unanswered"].items())[:3]), flush=True)
    if report is not None:
        # a follow-up set's refresh can fail like a channel's (the previous set is kept, LOC.degraded is set):
        # the report was filled before this ran, and record_meta reads the degraded state from it
        # (merged, never cleared: what the enumeration reported stays). An ISBN that could not be asked for is
        # a published volume nobody checked: the run is degraded too, so the build that would retire the volume
        # unasked does not publish.
        unasked = "follow-up: %d carried ISBN(s) could not be asked for" % len(out["unanswered"]) if out["unanswered"] else None
        report.update(follow_up=out, live_requests=LOC.live,
                      degraded=report.get("degraded") or LOC.degraded or unasked,
                      degraded_queries=list(dict.fromkeys(
                          list(report.get("degraded_queries") or []) + list(LOC.degraded_queries)
                          + ["bath.isbn=%s" % i for i in sorted(out["unanswered"])])))
    return out


def probe(candidates=(("dc.date", "%s not dc.date>0"), ("bath.date", "%s not bath.date>0"), ("date", "%s not date>0"))):
    """Which year index slices a subject channel (<= 10 live requests): the channel's count, then
    per candidate the 2021 slice and the no-year remainder. A candidate that answers both without a
    diagnostic and gives 0 < count(2021) < total and count(2021) + remainder <= total is usable. The
    first usable one also gets the other relations slices() sends (<, >=, <=) -- a non-61 diagnostic
    there is not laddered, so an index that answers '=' but refuses '<' must not be set."""
    base = 'dc.subject="webcomics"'
    total = _count(base)
    print("  %s: %d" % (base, total))
    usable = []
    for idx, rest in candidates:
        try:
            y = _count("%s and %s=2021" % (base, idx))
            r = _count(rest % base)
        except SRU.SourceDiagnostic as e:
            print("  %-10s diagnostic %s (%s)" % (idx, e.code, e.message))
            continue
        ok = 0 < y < total and y + r <= total
        print("  %-10s 2021 slice %4d, no-year remainder %4d -> %s" % (idx, y, r, "usable" if ok else "NOT usable"))
        if ok:
            usable.append(idx)
    if usable:
        idx = usable[0]
        try:
            a = _count("%s and %s<2000" % (base, idx))
            b = _count("%s and %s>=2000 and %s<=2009" % (base, idx, idx))
            print("  %-10s <2000 slice %4d, 2000-2009 slice %4d -> range relations accepted" % (idx, a, b))
        except SRU.SourceDiagnostic as e:
            print("  %-10s range relations: diagnostic %s (%s) -> NOT usable" % (idx, e.code, e.message))


if __name__ == "__main__":
    if "--probe" in sys.argv:
        probe()
    else:
        recs, report = enumerate_loc()
        print("LoC enumeration: %d distinct, %d live requests, degraded=%s"
              % (report["distinct"], report["live_requests"], report["degraded"]))
