"""Enumerate the DNB records OpenTome ingests, through five channels (docs/dnb-design.md):

  1. `spo=jpn and bbg=A*`   print books whose 041$h original language is Japanese
                            (22,101 of them carry DDC 741.5 in the spike's count)
  2. manga imprints         `(vlg=TOKYOPOP or ...) and bbg=A* not spo=jpn` -- records the
                            spo index misses; build_dnb.py keeps only Japanese-origin ones
  3. parents                every 773$w set record not already seen, by `idn=` OR-batches
  4. children               every print record filed under a known set record (`partof=`), the
                            volumes channels 1 and 2 miss (fetch_children, 2026-12-01)
  5. e-book bridge          `spo=jpn and bbg=O*` + the imprints' e-books, read for 776 $z only: the
                            print volume an e-book reproduces where DNB holds no print record of it
                            (bridge_ebooks, 2026-12-01)

Channels 1, 2 and 5 are sliced by publication year (`jhr`), so a result set is stable while
it is paged. Slices that can still change take part in the opt-in freshness window
(DNB_REFRESH_DAYS, tier0/dnb_sru.py): last year (legal deposit lags a median 120 days,
p90 293), the current year and later, the no-year remainder, and the parent batches.

Completeness is checked, not assumed, and the first full run (2026-09-24) showed why:
`jhr` is MULTI-valued (a record can carry several years: 25,933 slice hits for 25,270
records) and some records have none at all (7 in channel 1, 304 in channel 2). So each
channel also pages a `not jhr>0` remainder, and the DISTINCT records paged must equal the
unsliced numberOfRecords; every slice must yield as many distinct records as it announced.
On a refresh run the total is refetched too; a gap there means an older, frozen slice gained
a late record, and only the frozen slices whose count changed are re-paged.

    python3 tier0/dnb_enumerate.py            # fetch (cached) and print the tally
"""
import datetime, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import dnb_sru as S
import dnb_marc as M

CURRENT_YEAR = datetime.date.today().year
PRINT_JPN = "spo=jpn and bbg=A*"
IMPRINTS = ("TOKYOPOP", "altraverse", '"Egmont Manga"', '"Carlsen Manga"', '"Panini Manga"',
            '"Planet Manga"')
IMPRINT_Q = "(%s) and bbg=A* not spo=jpn" % " or ".join("vlg=" + v for v in IMPRINTS)
IDN_BATCH = 30

# Known sets (2026-12-27): editions no channel can find, by the idn of their set record. An early German edition
# translated by way of the American or French one carries no 041 $h, and its publisher's general imprint (Egmont
# Ehapa: Disney, Asterix) is no manga imprint. The set is fetched as a parent; channel 4 brings its volumes, and
# build_dnb judges them like every record.
KNOWN_SETS = {
    "955283434",        # Sailor Moon, Feest / Egmont Ehapa 1998-2000, 18 volumes (reported by a reader)
}


def year_slices(fine_from, coarse):
    """(cql suffix, refresh) covering every year. Years before `fine_from` come in the
    given coarse buckets; from `fine_from` to CURRENT_YEAR+4 one slice per year; everything
    later in one open slice; then the records with no year. Last year and later refresh."""
    out = []
    lo = None
    for hi in coarse:                       # coarse: ascending bucket starts, last < fine_from
        if lo is None:
            out.append(("jhr<%d" % hi, False))
        else:
            out.append(("jhr>=%d and jhr<=%d" % (lo, hi - 1), False))
        lo = hi
    if lo is not None and lo < fine_from:
        out.append(("jhr>=%d and jhr<=%d" % (lo, fine_from - 1), False))
    elif lo is None:
        out.append(("jhr<%d" % fine_from, False))
    for y in range(fine_from, CURRENT_YEAR + 5):
        out.append(("jhr=%d" % y, y >= CURRENT_YEAR - 1))
    out.append(("jhr>%d" % (CURRENT_YEAR + 4), True))
    return [("and " + q, r) for q, r in out] + [("not jhr>0", True)]   # + records with no year


CHANNELS = [
    # name, base query, fine-grained from, coarse bucket starts before that
    ("print_jpn", PRINT_JPN, 1995, (1990,)),
    ("imprints", IMPRINT_Q, 2020, (2000, 2005, 2010, 2015)),
    # 2026-12-04 (gap scan cause 8): KAZÉ's German volumes name their publisher 'Pegasus Manga GmbH', 'KAZÉ Manga' or
    # 'Crunchyroll Manga' and many carry 041 $a ger with no $h, so neither channel above returned them (Jujutsu Kaisen
    # 8-12, Blue Lock 1-2, Ragna Crimson 6, Meisterdetektiv Ron Kamonohashi 1). 284 / 75 / 469 print records on
    # 2026-12-04. Its own channel, so channel 2's cached slices stay valid; origin_in_scope judges every record.
    ("imprints_kaze", '(vlg="Pegasus Manga" or vlg="KAZÉ Manga" or vlg="Crunchyroll Manga") and bbg=A* not spo=jpn',
     2020, (2010,)),
]

# The KR/CN round (docs/krcn-design.md §4): Korean / Chinese original-language print books. 2,273 /
# 2,646 records in the 2026-09-27 source research. jhr slices exactly as the JP channels; years
# before 2015 in three coarse buckets (plan ruling P20).
KRCN_CHANNELS = [
    ("print_kor", "spo=kor and bbg=A*", 2015, (2000, 2005, 2010)),
    ("print_chi", "spo=chi and bbg=A*", 2015, (2000, 2005, 2010)),
]


def _page(q, refresh=False, force=False):
    """A slice, whole: S.search() returns a complete page set (fresh, or the previous complete
    one when a refresh run degraded) or raises -- a slice is never partly there."""
    n, pages = S.search(q, refresh=refresh, force=force)
    seen = {}
    for text in pages:
        for r in M.records(text):
            seen[M.idn(r)] = r
    if len(seen) != n:
        raise RuntimeError("DNB slice %r announced %d records but paged %d distinct" % (q, n, len(seen)))
    return n, seen


def run_channel(name, base, fine_from, coarse, verbose=True):
    """-> ({idn: record}, gap, refreshed): gap = unsliced total - distinct records paged."""
    whole = S.total(base)
    live0 = S.live_requests[0]
    slices = [("%s %s" % (base, suffix), suffix, refresh) for suffix, refresh in year_slices(fine_from, coarse)]
    by_slice = {}
    for q, suffix, refresh in slices:
        n, by_slice[q] = _page(q, refresh=refresh)
        if verbose and n:
            print("    %-10s %-26s %6d  (live requests so far %d)" % (name, suffix, n, S.live_requests[0]), flush=True)
    # A refresh run re-reads the total too -- the cached one belongs to the older slices. If
    # it then disagrees, a FROZEN (older) slice gained a late record: re-count each frozen
    # slice (one small request each) and re-page only the ones that changed, so the cache is
    # consistent again for every later run. (A year rollover adds new slice URLs but moves no
    # record out of the union, so a plain run keeps the cached total and stays consistent.)
    refreshed = bool(S.REFRESH_DAYS) and S.live_requests[0] > live0
    got = {k: r for seen in by_slice.values() for k, r in seen.items()}
    if refreshed and not S.DEGRADED[0]:     # a degraded run recounts nothing: DNB is failing
        whole = S.total(base, force=True)
        if len(got) != whole:
            for q, suffix, refresh in slices:
                if not refresh and S.total(q, force=True) != len(by_slice[q]):
                    _, by_slice[q] = _page(q, force=True)
                    print("    %-10s %-26s re-paged (late records)" % (name, suffix), flush=True)
            got = {k: r for seen in by_slice.values() for k, r in seen.items()}
    if len(got) != whole:
        # Reported, not raised here, so one run still fetches every channel; build_dnb.py
        # fails the stage on a non-zero gap.
        print("    WARNING DNB channel %s: %d distinct records paged, the unsliced query has %d"
              % (name, len(got), whole), flush=True)
    return got, whole - len(got), refreshed


PARENT_INDEX = os.path.join(S.CACHE, "dnb-parents.json")


def fetch_parents(have, want, verbose=True):
    """The set records in `want` that are not in `have`. A parent is fetched ONCE: an index in
    the cache (.cache/dnb-parents.json, idn -> the batch query that returned it) keeps each
    batch's url stable, so a new parent costs one request for itself instead of shifting every
    later batch of a sorted list. Parents are not refreshed -- a set record's title and
    publisher do not change. The first run with the index adopts the batches already cached."""
    import json
    todo = sorted(set(want) - set(have))
    try:
        with open(PARENT_INDEX, encoding="utf8") as f:
            index = json.load(f)
    except (OSError, ValueError):
        index = {}
    cached = lambda q: os.path.exists(S.cache_path(S.url_for(q, 1)))
    # adopt the legacy sorted-chunk batches that are already in the cache
    for i in range(0, len(todo), IDN_BATCH):
        q = " or ".join("idn=" + x for x in todo[i:i + IDN_BATCH])
        if cached(q):
            for x in todo[i:i + IDN_BATCH]:
                index.setdefault(x, q)
    missing = [x for x in todo if x not in index or not cached(index[x])]
    for i in range(0, len(missing), IDN_BATCH):
        q = " or ".join("idn=" + x for x in missing[i:i + IDN_BATCH])
        try:
            S.search(q)
        except S.DnbIncomplete if S.REFRESH_DAYS else ():
            # a NEW parent batch in a refresh run DNB is failing: the parent's volumes still
            # cluster under its IDN, only its title is missing. The run is marked degraded, so
            # it is built and gated but never published.
            S.DEGRADED[0] = S.DEGRADED[0] or "parent batch unavailable"
            S.DEGRADED_QUERIES.append("parents: " + q[:60])
            continue
        for x in missing[i:i + IDN_BATCH]:
            index[x] = q
    got = {}
    for q in sorted({index[x] for x in todo if x in index}):
        try:
            n, pages = S.search(q)
        except (S.DnbIncomplete, S.DnbOfflineMiss) if S.REFRESH_DAYS else ():
            continue                     # the degraded parent batch above (or its offline re-read)
        for text in pages:
            for r in M.records(text):
                if M.idn(r) in want:
                    got[M.idn(r)] = r
    old = None
    try:
        with open(PARENT_INDEX, encoding="utf8") as f:
            old = json.load(f)
    except (OSError, ValueError):
        pass
    if index != old:                      # written only when it changed (not a network response)
        os.makedirs(S.CACHE, exist_ok=True)
        tmp = PARENT_INDEX + ".part"
        with open(tmp, "w", encoding="utf8") as f:
            json.dump(index, f, sort_keys=True)
        os.replace(tmp, PARENT_INDEX)
    if verbose:
        print("    parents    %d wanted, %d found (%d not returned)" % (
            len(todo), len(got), len(set(todo) - set(got))), flush=True)
    return got


CHILD_INDEX = os.path.join(S.CACHE, "dnb-children.json")
CHILD_REFRESH = 10      # stale children batches re-paged per refresh run, the stalest first


def fetch_children(series, have, verbose=True):
    """Channel 4 (2026-12-01): every print record DNB files under a series record we hold (`(partof=<idn> or ...)
    and bbg=A*`, OR-batches of IDN_BATCH) that `have` lacks -- print only, as channels 1 and 2 (unfiltered, it
    brought 31 audio discs and 1 e-book). Channels 1 and 2 miss a volume whose record has no 041$h AND names a
    publisher outside IMPRINTS -- Carlsen, 'Egmont Verlagsgesellschaften mbH', Alpha-Comic, Manga Cult, Panini,
    Crunchyroll, ... (or one a frozen year slice gained late): measured 2026-12-01 over 2,959 series records,
    20,878 children, 135 volumes of 64 series the artifact did not ship (a 1991 edition's 17 volumes, one
    series' volume 58 of 108). build_dnb judges them like every record (select, origin_in_scope).
    An index in the cache (CHILD_INDEX, idn -> its batch query) keeps each batch stable, as fetch_parents does:
    a new series costs one request. A batch is paged once; a refresh run (DNB_REFRESH_DAYS) re-pages at most
    CHILD_REFRESH batches older than the window, the stalest first (a series' later volumes). A new batch DNB
    fails in a refresh run degrades the run (as a new parent batch does); offline, an uncached batch is skipped
    and counted. -> ({idn: record}, tally)."""
    import json
    todo = sorted(series)
    try:
        with open(CHILD_INDEX, encoding="utf8") as f:
            index = json.load(f)
    except (OSError, ValueError):
        index = {}
    old = dict(index)
    cached = lambda q: S._cached_set(q) is not None          # the whole page set, not page 1 alone
    tally = {"children_batches": 0, "children_new": 0, "children_uncached": 0, "children_refreshed": 0}
    missing = [x for x in todo if x not in index or not cached(index[x])]
    for i in range(0, len(missing), IDN_BATCH):
        q = "(%s) and bbg=A*" % " or ".join("partof=" + x for x in missing[i:i + IDN_BATCH])
        try:
            S.search(q)
        except S.DnbOfflineMiss:
            tally["children_uncached"] += 1
            continue
        except S.DnbIncomplete if S.REFRESH_DAYS else ():
            S.DEGRADED[0] = S.DEGRADED[0] or "children batch unavailable"
            S.DEGRADED_QUERIES.append("children: " + q[:60])
            continue
        for x in missing[i:i + IDN_BATCH]:
            index[x] = q
    batches = sorted({index[x] for x in todo if x in index and cached(index[x])})
    if S.REFRESH_DAYS and not S.OFFLINE and not S.DEGRADED[0]:
        age = {q: S.time.time() - os.path.getmtime(S.cache_path(S.url_for(q, 1))) for q in batches}
        for q in sorted((q for q in batches if age[q] > S.REFRESH_DAYS * 86400), key=lambda q: (-age[q], q))[:CHILD_REFRESH]:
            S.search(q, force=True)          # a failure keeps the previous complete set (the run degrades)
            if S.DEGRADED[0]:
                break                        # DNB is failing: the rest stay as they are
            tally["children_refreshed"] += 1
    got = {}
    for q in batches:
        n, pages = S.search(q)
        for text in pages:
            for r in M.records(text):
                if M.idn(r) not in have:
                    got[M.idn(r)] = r
    tally["children_batches"], tally["children_new"] = len(batches), len(got)
    if index != old:
        os.makedirs(os.path.dirname(CHILD_INDEX), exist_ok=True)
        tmp = CHILD_INDEX + ".part"
        with open(tmp, "w", encoding="utf8") as f:
            json.dump(index, f, sort_keys=True)
        os.replace(tmp, CHILD_INDEX)
    if verbose:
        print("    children   %d series in %d batches: %d record(s) the channels lack (%d uncached, %d refreshed)"
              % (len(todo), len(batches), len(got), tally["children_uncached"], tally["children_refreshed"]), flush=True)
    return got, tally


def enumerate_all(verbose=True):
    """-> ({idn: record} for channels 1+2, {idn: record} for fetched parents, tally)."""
    recs, tally = {}, {}
    for name, base, fine_from, coarse in CHANNELS:
        got, gap, refreshed = run_channel(name, base, fine_from, coarse, verbose)
        tally[name] = len(got)
        tally[name + "_slice_gap"] = gap
        for k, r in got.items():
            recs.setdefault(k, r)
    want = {p for r in recs.values() if not M.is_parent(r) for p in M.parent_idns(r)} | (KNOWN_SETS - set(recs))
    parents = fetch_parents(recs, want, verbose)
    # channel 4: the records DNB files under the series records now known (fetch_children)
    children, ctally = fetch_children(set(parents) | {k for k, r in recs.items() if M.is_parent(r)},
                                      set(recs) | set(parents), verbose)
    tally.update(ctally)
    tally["children"] = len(children)
    recs.update(children)
    want = {p for r in children.values() if not M.is_parent(r) for p in M.parent_idns(r)} - set(recs) - set(parents)
    if want:
        parents.update(fetch_parents(recs, want, verbose))
    tally["parents_fetched"] = len(parents)
    # channel 5: the print volumes DNB knows only through their e-book (bridge_ebooks)
    ebooks = {}
    for name, base, fine_from, coarse in EBOOK_CHANNELS:
        got, gap, refreshed = run_channel(name, base, fine_from, coarse, verbose)
        tally[name] = len(got)
        tally[name + "_slice_gap"] = gap
        ebooks.update(got)
    bridged, btally = bridge_ebooks(ebooks, recs)
    tally.update(btally)
    for k, r in bridged.items():
        recs.setdefault(k, r)
    tally["live_requests"] = S.live_requests[0]
    tally["degraded"] = S.DEGRADED[0]
    tally["degraded_queries"] = list(S.DEGRADED_QUERIES)
    return recs, parents, tally


# Channel 5 (2026-12-01): e-books, read only for the print volume each reproduces (bridge_ebooks). Sliced like
# channels 1 and 2; DNB's Japanese-origin e-books start in 2010 (26 records before 2015).
EBOOK_CHANNELS = [
    ("ebook_jpn", "spo=jpn and bbg=O*", 2015, (2010,)),
    ("ebook_imprints", "(%s) and bbg=O* not spo=jpn" % " or ".join("vlg=" + v for v in IMPRINTS), 2015, (2010,)),
]
DIGITAL_IMPRINT = re.compile(r"\s*[.\s]digital$", re.I)          # 'Egmont Manga.digital' -> 'Egmont Manga'
ONLINE_EXTENT = re.compile(r"^\s*Online-Ressourcen?\s*,?\s*", re.I)


BRIDGE_MIN_AGE_DAYS = 300      # legal deposit lags a median 120 days, p90 293: a younger e-book's print may yet come


def _entered(r):
    """008/00-05, the day DNB catalogued the record (yymmdd) -> date | None."""
    v = (r["cf"].get("008") or "")[:6]
    try:
        return datetime.date(int(v[:2]) + (1900 if int(v[:2]) >= 70 else 2000), int(v[2:4]), int(v[4:6]))
    except ValueError:
        return None


def bridge_ebooks(ebooks, prints, today=None):
    """Channel 5 (2026-12-01): the print volume an e-book reproduces, where no record of this run holds its ISBN.
    Legal deposit does not put every German print volume in DNB: measured 2026-12-01, one publisher's e-books
    name ~470 print ISBNs (60 series, mostly 2016-2021) that no DNB record carries, while their e-book records are
    there -- 776 'Elektronische Reproduktion von' / 'Erscheint auch als Druck-Ausgabe' $z <print ISBN>.
    `prints`: {idn: record} of the run's print records. An e-book whose ONE print ISBN a print record holds
    teaches that record the e-book's number (r['ebook_nums']): build_dnb.shape_line keeps a bridged volume only
    in a line whose e-books are shown to mirror it. An e-book whose ONE print ISBN no print record holds, and that
    DNB catalogued BRIDGE_MIN_AGE_DAYS or more before the newest record of `ebooks` (a younger one's print may still
    be on its way), and that names
    no print record by its DNB IDN (776 $w: then DNB holds the print record and it is no deposit hole -- unless every
    $w names a print record of this run with another number, a stray link, 2026-12-04), becomes a
    record of that print volume: the print ISBN as its only 020, its own title, number and extent (pages), its
    publisher without the e-book imprint's '.digital', no set link (773: an e-book set is not the print set; the
    volume clusters by title / series like a loose print record), r['ebook'] = True. build_dnb dates it by the
    e-book's year, typed 'digital' -- the print came out no later (810 of 811 pairs where DNB holds both) --
    drops it when a print record of the same ISBN turns up (recovery), and never lets it key a line or win a
    number over a print record. Two e-books of one print ISBN with different numbers, or an e-book naming two
    print ISBNs, bridge nothing. The e-book records themselves are never volumes (print only, v1).
    -> ({e-book idn: print record}, tally)."""
    import collections
    if today is None:
        # the newest catalogue date DNB returned, not the clock: one cache bridges the same e-books on any day
        # (the measure gate re-enumerates; a build and its gate may straddle midnight)
        newest = max((d for d in map(_entered, ebooks.values()) if d), default=None)
        today = min(newest, datetime.date.today()) if newest else datetime.date.today()
    held = collections.defaultdict(list)
    for r in prints.values():
        for i in M.isbns(r):
            held[i].append(r)
    tally = {"bridge_ebooks": len(ebooks), "bridge_print_held": 0, "bridge_ambiguous": 0, "bridge_print_in_dnb": 0,
             "bridge_recent": 0, "bridged": 0, "bridge_print_w": 0, "bridge_stray_w": 0, "bundle_members": 0}
    by_print = collections.defaultdict(list)
    in_bundle = collections.defaultdict(list)       # bundle print record idn -> the e-books that name it
    is_bundle = lambda p: M.classify(p) == "bundle"

    def teach(p, num):
        if num and num not in p.setdefault("ebook_nums", []):
            p["ebook_nums"].append(num)

    for r in ebooks.values():
        if M.is_parent(r):
            continue
        ps = M.print_isbns(r)
        if len(ps) > 1:
            tally["bridge_ambiguous"] += 1
            continue
        num, kind, _ = M.volume_number(r)
        if ps and ps[0] in held:
            tally["bridge_print_held"] += 1
            for p in held[ps[0]]:
                if is_bundle(p):
                    in_bundle[M.idn(p)].append(r)
                else:
                    teach(p, num)
            continue
        links = M.link_idns(r)
        if links:
            # 776 $w '(DE-101)<IDN>' (2026-12-04, read field by field): a print record of this run with the e-book's
            # number is the same evidence a $z to it is (Egmont's later e-books name their print volume by $w alone);
            # a print record of this run with ANOTHER number is a stray link (Ajin 15's e-book names volume 16's
            # record) and no longer blocks the $z bridge. Any other $w -- a record the run lacks, an online form, a
            # number either side cannot read -- still means DNB holds the print record: no hole.
            targets = [prints[w] for w in M.print_idns(r) if w in prints]
            if any(is_bundle(t) for t in targets):
                for t in targets:
                    if is_bundle(t):
                        in_bundle[M.idn(t)].append(r)
                continue
            nums = {M.idn(t): M.volume_number(t)[:2] for t in targets}
            same = [t for t in targets if kind == "int" and nums[M.idn(t)] == (num, "int")]
            if same:
                tally["bridge_print_w"] += 1
                for t in same:
                    teach(t, num)
                continue
            if not ps:
                continue
            stray = {i for i, (n, k) in nums.items() if kind == "int" and k == "int" and n != num}
            if not set(links) <= stray:
                tally["bridge_print_in_dnb"] += 1
                continue
            tally["bridge_stray_w"] += 1
        if ps:
            by_print[ps[0]].append(r)
    out = {}
    for isbn, rs in sorted(by_print.items()):
        if len({M.volume_number(r)[0] for r in rs}) > 1:
            tally["bridge_ambiguous"] += len(rs)
            continue
        r = min(rs, key=lambda x: (len(M.idn(x)), M.idn(x)))
        entered = _entered(r)
        if entered is None or (today - entered).days < BRIDGE_MIN_AGE_DAYS:
            tally["bridge_recent"] += 1
            continue
        r = _print_copy(r, isbn)
        out[M.idn(r)] = r
    tally["bridged"] = len(out)
    # A volume sold in print only inside a bundle (2026-12-04, gap scan cause 6: Infection 25-30, Vampire Dormitory
    # 12-14, High Rise Invasion 19-21): each e-book that names the bundle and whose number the bundle's title covers
    # (M.bundle_range) becomes a member -- the print copy with NO ISBN (the bundle's ISBN names the bundle, one ISBN
    # per volume) and r['bundle'] = the bundle's idn; build_dnb gives it no date. One per number, the lowest IDN. No
    # age wait: no single print volume is on its way. A bundle whose title states no range adds nothing.
    for bidn, rs in sorted(in_bundle.items()):
        rng = M.bundle_range(prints[bidn])
        if not rng:
            continue
        by_num = {}
        for r in sorted(rs, key=lambda x: (len(M.idn(x)), M.idn(x))):
            n, k, _ = M.volume_number(r)
            if k == "int" and n in rng:
                by_num.setdefault(n, r)
        for n, r in sorted(by_num.items()):
            c = _print_copy(r, None)
            c["bundle"] = bidn
            out[M.idn(c)] = c
            tally["bundle_members"] += 1
    return out, tally


def _print_copy(r, isbn):
    """An e-book record as the print volume it reproduces: the print ISBN as its only 020 (none for a bundle member),
    no set link, the e-book imprint's '.digital' and 'Online-Ressource' extent dropped, r['ebook'] = True."""
    import copy
    r = copy.deepcopy(r)
    df = []
    for t, i1, i2, sf in r["df"]:
        if t in ("020", "773"):
            continue
        if t in ("260", "264"):
            sf = [(c, DIGITAL_IMPRINT.sub("", v) if c == "b" else v) for c, v in sf]
        elif t == "300":
            sf = [(c, ONLINE_EXTENT.sub("", v) if c == "a" else v) for c, v in sf]
        df.append((t, i1, i2, sf))
    r["df"] = ([("020", " ", " ", [("a", isbn)])] if isbn else []) + df
    r["ebook"] = True
    return r


RECOVER_MAX = 60


def recover_carried(recs, isbns, verbose=True):
    """Carried-ISBN recovery (2026-11-07). A German volume the published artifact carries whose ISBN no
    record of this run holds is fetched by `num=<isbn> and bbg=A*`, once: DNB re-catalogues records and
    the channels lose them (Das Biest des Königs Bd. 2-16, 18 on 2026-11-07: the Pegasus Manga records
    lost their 041$h, so `spo=jpn` no longer returns them, while `num=` still does). The answer is a
    cached result set like any other, so a rerun costs nothing, and it is not refreshed -- except one that
    holds an announcement (2026-12-18: 3 of 34; the library finishes such a record later, and the copy kept
    its planned month), which a refresh run re-reads like a year slice: a failure there keeps the previous
    answer and degrades the run, as every refresh does. At most RECOVER_MAX new
    lookups a run (lowest ISBNs first; the rest are counted and come next run); a DNB failure on a new
    lookup skips it and never fails or degrades the build (the volume is then absent, as it was). build_dnb judges
    a recovered record like every other (select, origin_in_scope): a record DNB deleted returns nothing
    and the volume retires as before. -> ({idn: record}, tally)."""
    # a bridged record (channel 5) holds a print ISBN without being the print record: recovery still asks for it
    have = {i for r in recs.values() if not r.get("ebook") for i in M.isbns(r)}
    missing = sorted(i for i in isbns if i and i not in have)
    out, tally = {}, {"recover_missing": len(missing), "recover_found": 0, "recover_failed": 0, "recover_deferred": 0,
                      "recover_asked": missing}
    looked = 0
    for isbn in missing:
        q = "num=%s and bbg=A*" % isbn
        cached = S._cached_set(q) is not None
        if not cached and looked >= RECOVER_MAX:
            tally["recover_deferred"] += 1
            continue
        try:
            _, seen = _page(q)
            if cached and any(M.is_announcement(r) for r in seen.values()):
                _, seen = _page(q, refresh=True)      # in a refresh run, once the copy is older than the window
        except Exception as ex:               # a 5xx, a throttle, offline without a cache: skip, say so
            tally["recover_failed"] += 1
            if verbose:
                print("    recovery %s skipped: %s" % (isbn, ex.__class__.__name__), flush=True)
            continue
        if not cached:
            looked += 1
        for k, r in seen.items():
            if k not in recs:
                out.setdefault(k, r)
        tally["recover_found"] += bool(seen)
    if verbose and missing:
        print("    recovery   %d carried ISBN(s) absent from the channels: %d found, %d failed, %d deferred"
              % (len(missing), tally["recover_found"], tally["recover_failed"], tally["recover_deferred"]), flush=True)
    return out, tally


def enumerate_krcn(verbose=True):
    """-> (recs, parents, tally) for the KR/CN round: the two KR/CN channels, plus the imprint
    channel's records with no 041$h that dnb_marc.krcn_in_scope admits (§4.3 -- the JP round's
    origin_in_scope leaves exactly those out). The imprint channel is the JP round's own cached
    slices (refreshed by 3e first in a CI build), so it costs nothing extra."""
    recs, tally = {}, {}
    for name, base, fine_from, coarse in KRCN_CHANNELS:
        got, gap, _ = run_channel(name, base, fine_from, coarse, verbose)
        tally[name], tally[name + "_slice_gap"] = len(got), gap
        for k, r in got.items():
            recs.setdefault(k, r)
    name, base, fine_from, coarse = CHANNELS[1]
    got, gap, _ = run_channel(name, base, fine_from, coarse, verbose)
    extra = {k: r for k, r in got.items() if not M.origin_languages(r) and M.krcn_in_scope(r)}
    tally["imprints_krcn"], tally["imprints_slice_gap"] = len(extra), gap
    for k, r in extra.items():
        recs.setdefault(k, r)
    want = {p for r in recs.values() if not M.is_parent(r) for p in M.parent_idns(r)}
    parents = fetch_parents(recs, want, verbose)
    tally.update(parents_fetched=len(parents), live_requests=S.live_requests[0],
                 degraded=S.DEGRADED[0], degraded_queries=list(S.DEGRADED_QUERIES))
    return recs, parents, tally


if __name__ == "__main__":
    if "--krcn" in sys.argv:
        recs, parents, tally = enumerate_krcn()
        print("DNB KR/CN enumeration:", tally)
    else:
        recs, parents, tally = enumerate_all()
        print("DNB enumeration:", tally)
