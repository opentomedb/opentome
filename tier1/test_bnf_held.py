#!/usr/bin/env python3
"""tier1/bnf_held.py -- what the French national library holds of a stalled French line's set (2026-12-09).
Run: python3 tier1/test_bnf_held.py     (no network, invented series only)"""
import contextlib, datetime, email.message, glob, hashlib, io, itertools, json, os, re, shutil, sqlite3, sys, tempfile
import urllib.error, urllib.parse
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
for d in ("tier0", "tier2", "schema", "export"):
    sys.path.insert(0, os.path.join(ROOT, d))
import verify as V
import enrich_more as E
import lib_sru as SRU
import bnf_unimarc as U
import corrections as corr
import to_mangarr
import test_artifact as TA             # the contract gate (stage 8c): its own rules for a library's claim
import bnf_held as H

FAILS = []
def eq(label, got, want):
    ok = got == want
    print(("  ok   " if ok else "  FAIL ") + label + ("" if ok else f"  got={got!r} want={want!r}"))
    if not ok: FAILS.append(label)


TMP = tempfile.mkdtemp(prefix="opentome-held-test-")
REAL_CACHE, V.CACHE = V.CACHE, os.path.join(TMP, "cache")          # the per-ISBN answers stage 4a cached
REAL_CORR, corr.DIR = corr.DIR, tempfile.mkdtemp(prefix="nocorr-", dir=TMP)   # no corrections in play
os.makedirs(V.CACHE)


def isbn(k):
    body = "97827234%04d" % k
    return body + str((10 - sum(int(c) * (3 if i % 2 else 1) for i, c in enumerate(body)) % 10) % 10)


def record(k, number, set_id="40000001", year="2009", title="Le Port", h=True, v=True, date=None, b="br."):
    """One library record: ISBN isbn(k), record number 4100<k>, volume `number` of the set `set_id`."""
    f = lambda tag, subs, ind2=" ": '<m:datafield tag="%s" ind1=" " ind2="%s">%s</m:datafield>' % (
        tag, ind2, "".join('<m:subfield code="%s">%s</m:subfield>' % (c, t) for c, t in subs if t is not None))
    fields = [f("010", [("a", isbn(k)), ("b", b)]),
              f("100", [("a", "20090325d%s    m  y0frey50      ba" % (year or "    "))]),
              f("200", [("a", title), ("b", "Texte imprimé"), ("h", ("Vol. %s" % number) if h is True else h)]),
              f("214", [("c", "Éditions du Port"), ("d", date)], ind2="0") if date else "",
              f("215", [("a", "1 vol. (196 p.)")])]
    if set_id:
        fields.append(f("461", [("0", set_id), ("t", "Le Port"), ("v", str(number) if v is True else v)]))
    return ('<m:record xmlns:m="info:lc/xmlns/marcxchange-v2" id="ark:/12148/cb4100%04dx">'
            '<m:leader>     cam  22        450 </m:leader><m:controlfield tag="001">FRBNF4100%04d</m:controlfield>'
            '<m:controlfield tag="003">http://catalogue.bnf.fr/ark:/12148/cb4100%04dx</m:controlfield>%s</m:record>'
            % (k, k, k, "".join(fields)))


def answer(records):
    return ('<srw:searchRetrieveResponse xmlns:srw="http://www.loc.gov/zing/srw/"><srw:numberOfRecords>%d'
            '</srw:numberOfRecords><srw:records>%s</srw:records></srw:searchRetrieveResponse>'
            % (len(records), "".join("<srw:record><srw:recordData>%s</srw:recordData></srw:record>" % r for r in records)))


def cache_isbn(k, rec):
    """What stage 4a left in the cache for one ISBN: the library's record, or an answer with none."""
    url = E.bnf_isbn_url(isbn(k))
    with open(os.path.join(V.CACHE, hashlib.sha256(url.encode()).hexdigest()[:32] + ".xml"), "w", encoding="utf8") as fh:
        fh.write(answer([rec] if rec else []))


ark = lambda k: "ark:/12148/cb4100%04dx" % k

# ---- the request an ISBN was answered by: the cache key must never move ---------------------------------
eq("the per-ISBN request is the one stage 4a has always made (its answers are cached under it)",
   E.bnf_isbn_url("9782723400011"),
   "https://catalogue.bnf.fr/api/SRU?version=1.2&operation=searchRetrieve&recordSchema=unimarcxchange"
   "&maximumRecords=1&query=bib.isbn%20all%20%229782723400011%22")
cache_isbn(1, record(1, 1))
eq("a cached answer is read back; one never asked for is None, and nothing is asked",
   ("FRBNF41000001" in (E.cached_xml(E.bnf_isbn_url(isbn(1))) or ""), E.cached_xml(E.bnf_isbn_url(isbn(999)))), (True, None))


class _Resp:
    def __init__(self, b):
        self.b = b

    def read(self):
        return self.b

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


_real_urlopen, E.urllib.request.urlopen = E.urllib.request.urlopen, lambda req, timeout=None: _Resp(answer([record(2, 2)]).encode())
try:
    fetched = E._fetch_xml(E.bnf_isbn_url(isbn(2)), interval=0)
finally:
    E.urllib.request.urlopen = _real_urlopen
eq("what stage 4a's own fetch stores is what the cache-only reader finds", E.cached_xml(E.bnf_isbn_url(isbn(2))), fetched)

# ---- a record's ark from its number: the library's check character -----------------------------------------
eq("ark: a record number's ark, with the check character the library itself gives it (cb47253773p)",
   (U.ark_for("47253773"), U.ark_for(47253773), U.ark_number(U.ark_for("00000042"))),
   ("ark:/12148/cb47253773p", "ark:/12148/cb47253773p", 42))

# ---- which sets a line's own records name ---------------------------------------------------------------
R = lambda set_id, own=True: {"own": own, "set_id": set_id}
eq("sets: the one set a line's records name", H.home_sets([R("40000001"), R("40000001"), R("40000001")]), ["40000001"])
eq("sets: a single record naming a set is enough when it is the only set named", H.home_sets([R("40000001")]), ["40000001"])
eq("sets: beside a set two records name, one a single record names is not asked about",
   H.home_sets([R("40000001"), R("40000001"), R("40000002")]), ["40000001"])
eq("sets: two sets with two records each are both asked about",
   H.home_sets([R("40000002"), R("40000001"), R("40000002"), R("40000001")]), ["40000001", "40000002"])
eq("sets: two sets named once each: neither", H.home_sets([R("40000001"), R("40000002")]), [])
eq("sets: a record that is not the ISBN's own says nothing", H.home_sets([R("40000001", own=False)]), [])
eq("sets: a set known by its title only is no set link; nor is no set at all, nor a number that is no record number",
   (H.home_sets([R("t:le port")]), H.home_sets([R(None)]), H.home_sets([R("4000001")]), H.home_sets([R("FRBNF40000001")])),
   ([], [], [], []))
eq("sets: no records", H.home_sets([]), [])

# ---- the number the library gives a volume within its set -----------------------------------------------
for label, h, v, want in (
        ("the book's own number, agreeing with its place in the set", "Vol. 12", "12", 12),
        ("the book's number alone", "Tome 3", None, 3),
        ("the place in the set alone", None, "12", 12),
        ("leading zeros", "03", "3", 3),
        ("'Livre 1' is one number", "Livre 1", "1", 1),
        ("a number in words leaves it to the place in the set", "Volume un", "1", 1),
        ("a roman numeral leaves it to the place in the set", "IV", "4", 4),
        ("... and with no place in the set there is no number", "IV", None, None),
        ("the two disagree: part 2 of an arc in place 4", "2", "4", None),
        ("the two disagree: 'vol. 110' in place 10", "Vol. 110", "10", None),
        ("two volumes in one record", "Vol. 9-10", None, None),
        ("a season and a volume are two numbers, whatever the place", "Saison 2, vol. 3", "13", None),
        ("a place that is no plain number", "Vol. 3", "3 bis", None),
        ("nothing at all", None, None, None)):
    eq("number: " + label, H.volume_of(h, v), want)

# ---- the volumes a set holds ------------------------------------------------------------------------------
page = answer([record(3, 3, year="2007"), record(1, 1, year="2005"), record(2, 2, year="2006"),
               record(4, 4, year=None, date="DL 2009"),                     # no year in 100: the publication statement's
               record(5, 5, year=None),                                    # no year anywhere
               record(6, 6, set_id="40000002"),                            # another set's record
               record(7, 7, title="Le Port : coffret"),                    # a boxed set
               record(8, 8, title="Le Port : guide officiel"),             # an extra
               record(9, 9, h="Vol. 9-10", v=None),                        # two volumes in one record
               record(10, 10, h="Vol. 110"),                               # 'vol. 110' in set position 10
               record(11, 11, h=None, v=None),                             # no number
               record(12, 12, h=None),                                     # numbered by its place in the set only
               record(13, 13, h="Volume treize")])                         # its number in words: the place in the set
eq("volumes: the numbered records that name the set themselves, in order, each with its year and its record",
   H.set_volumes([page], "40000001"),
   [[1, "2005", ark(1)], [2, "2006", ark(2)], [3, "2007", ark(3)], [4, "2009", ark(4)], [5, None, ark(5)],
    [12, "2009", ark(12)], [13, "2009", ark(13)]])
eq("volumes: every record that names the set is listed, numbered or not (a set's answer is checked against the "
   "line's own records)", sorted(H.set_arks([page], "40000001")), sorted(ark(k) for k in (1, 2, 3, 4, 5, 7, 8, 9, 10, 11, 12, 13)))
eq("volumes: every page of the answer is read", H.set_volumes([answer([record(1, 1)]), answer([record(2, 2)])], "40000001"),
   [[1, "2009", ark(1)], [2, "2009", ark(2)]])
eq("volumes: an empty answer", H.set_volumes([answer([])], "40000001"), [])

# ---- the stage, on a catalogue of French lines (the candidates named by the test) ------------------------
SETS, DOWN, ASKED, CLOCK = {}, set(), [], [2_000_000.0]


class _R:
    def __init__(self, t):
        self.t = t.encode()

    def read(self):
        return self.t

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def fake_sru(req, timeout=None):
    q = urllib.parse.parse_qs(urllib.parse.urlparse(req.full_url).query)["query"][0]
    ASKED.append(q)
    set_id = re.search(r'"(\d+)"', q).group(1)
    if set_id in DOWN:
        raise urllib.error.HTTPError(req.full_url, 500, "down", email.message.Message(), None)
    return _R(answer(SETS.get(set_id, [])))


_n = itertools.count(1)


def source(offline=False, refresh_days=0, d=None):
    """A library client on the fake library; d: the cache folder of an earlier one (a later run of the build)."""
    s = SRU.Source("tst", "http://x.invalid/sru", "1.2", "unimarcxchange", 500, "test data", budget=0)
    d = d or os.path.join(TMP, "sru-%d" % next(_n))
    s.relocate(d, d)
    s.offline, s.refresh_days, s.urlopen, s.now = offline, refresh_days, fake_sru, lambda: CLOCK[0]
    s.sleep = lambda t: CLOCK.__setitem__(0, CLOCK[0] + t)
    return s


NAMES = ["Kuro Quest", "Kuro Bound", "Kuro Files", "Kuro Gamble", "Kuro Twin", "Kuro Single", "Kuro Renamed"]


def make_db(lines):
    """lines: {release line id: the ISBN numbers of its volumes 1..n (None: a volume with no ISBN)}."""
    path = os.path.join(TMP, "db-%d.sqlite" % next(_n))
    db = sqlite3.connect(path)
    db.executescript(open(os.path.join(ROOT, "schema", "schema.sql"), encoding="utf8").read())
    for i, (rid, ks) in enumerate(lines.items()):
        db.execute("INSERT INTO work(id,primary_title,status,created_at,updated_at) VALUES(?,?,'ended','x','x')",
                   ("w_" + rid, NAMES[i]))
        db.execute("""INSERT INTO release_line(id,work_id,medium,market,language,created_at,updated_at)
                      VALUES(?,?,'manga','FR','fr','x','x')""", (rid, "w_" + rid))
        for n, k in enumerate(ks, 1):
            db.execute("""INSERT INTO volume(id,release_line_id,number,isbn13,release_date,release_date_precision,
                                            created_at,updated_at) VALUES(?,?,?,?,?,'day','x','x')""",
                       ("v_%s_%d" % (rid, n), rid, str(n), isbn(k) if k else None, "%d-06-15" % (2004 + n)))
    db.commit()
    db.close()
    return path


def claims(path, col="licence"):
    db = sqlite3.connect(path)
    out = {rid: (json.loads(v), src, url, last) for rid, v, src, url, last in db.execute(
        "SELECT entity_id, value, source, source_url, %s FROM claim WHERE entity='release_line' AND field='held_volumes'" % col)}
    db.close()
    return out


def meta(path, key="bnf:degraded"):
    db = sqlite3.connect(path)
    row = db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    db.close()
    return json.loads(row[0]) if row else None


def run(path, src, cands):
    with contextlib.redirect_stdout(io.StringIO()) as out:
        rep = H.run(path, bnf=src, candidates_of=lambda db_path, carry: list(cands))
    return rep, out.getvalue()


# rl_a: three volumes, set 40000001, which holds five. rl_b: three volumes of set 40000002, which holds those three.
# rl_c: its ISBNs were never answered. rl_d: its records name no set. rl_e: not a candidate.
for k in (101, 102, 103):
    cache_isbn(k, record(k, k - 100))
for k in (201, 202, 203):
    cache_isbn(k, record(k, k - 200, set_id="40000002"))
for k in (401, 402):
    cache_isbn(k, record(k, k - 400, set_id=None))
for k in (501, 502):
    cache_isbn(k, record(k, k - 500, set_id="40000005"))
SETS["40000001"] = [record(k, k - 100, year=str(1904 + k)) for k in (101, 102, 103, 104, 105)]
SETS["40000002"] = [record(k, k - 200, set_id="40000002", year=str(1804 + k)) for k in (201, 202, 203)]
SETS["40000005"] = [record(k, k - 500, set_id="40000005") for k in (501, 502, 503)]
path = make_db({"rl_a": [101, 102, 103], "rl_b": [201, 202, 203], "rl_c": [301, 302], "rl_d": [401, 402],
                "rl_e": [501, 502]})
src = source()
asked_at = datetime.datetime.fromtimestamp(CLOCK[0] + 3, datetime.timezone.utc).isoformat(timespec="seconds")
rep, out = run(path, src, ["rl_a", "rl_b", "rl_c", "rl_d"])
got = claims(path)
eq("stage: the claim is dated when the library was asked, not when the build ran", claims(path, "retrieved_at")["rl_a"][3], asked_at)
eq("stage: one claim for each line whose set the library answered for", sorted(got), ["rl_a", "rl_b"])
eq("stage: the claim is the set and its numbered volumes with their years, as the library has them",
   got["rl_a"][0], {"sets": ["40000001"], "volumes": [[1, "2005", ark(101)], [2, "2006", ark(102)], [3, "2007", ark(103)],
                                                      [4, "2008", ark(104)], [5, "2009", ark(105)]]})
eq("stage: it is the library's claim, under the library's licence, and cites the set's own record",
   got["rl_a"][1:], ("bnf", "https://catalogue.bnf.fr/" + U.ark_for("40000001"), "open"))
db = sqlite3.connect(path)
raw = db.execute("SELECT field, value, source_url FROM claim WHERE entity='release_line' AND entity_id='rl_a'").fetchone()
db.close()
eq("stage: the claim passes the contract gate's rules for a library's claim (its field is on the library's list, "
   "its source is a record's ark, its value is no link)",
   (raw[0] in TA.LIB_FIELDS["bnf"], bool(TA.ARK_URL.match(raw[2])), TA.is_link(raw[1])), (True, True, False))
eq("stage: a set that holds nothing past the line is written all the same (the export decides, not this stage)",
   [v[0] for v in got["rl_b"][0]["volumes"]], [1, 2, 3])
eq("stage: one request per set, for the candidates only", sorted(ASKED), ['bib.ens2bib any "40000001"', 'bib.ens2bib any "40000002"'])
eq("stage: what it reports", {k: rep[k] for k in ("candidates", "asked", "written", "unread", "no_set", "unlisted", "unanswered")},
   {"candidates": 4, "asked": 2, "written": 2, "unread": ["rl_c"], "no_set": ["rl_d"], "unlisted": [], "unanswered": []})
eq("stage: a clean run leaves no mark on the build", (rep["degraded"], meta(path)), (None, None))
eq("stage: its printed line", "4 stalled French line(s)" in out and "2 answer(s) written" in out, True)

del ASKED[:]
rep, out = run(path, src, ["rl_a", "rl_e"])
got = claims(path)
eq("stage: a second run starts from nothing: a line that is no candidate any more loses its claim, a new one gets one",
   sorted(got), ["rl_a", "rl_e"])
eq("stage: ... and a set already answered is read from the cache, not asked again", ASKED, ['bib.ens2bib any "40000005"'])

# a record of another book says nothing about the line: the witness refuted that ISBN (tier1/bnf_witness.py)
for k in (601, 602):
    cache_isbn(k, record(k, k - 600, set_id="40000006"))
cache_isbn(603, record(603, 3, set_id="40000007"))
cache_isbn(604, record(604, 4, set_id="40000007"))
SETS["40000006"] = [record(k, k - 600, set_id="40000006") for k in (601, 602)]
SETS["40000007"] = [record(k, k - 600, set_id="40000007") for k in (603, 604, 605)]
path = make_db({"rl_f": [601, 602, 603, 604]})
db = sqlite3.connect(path)
for n in (3, 4):
    db.execute("""INSERT INTO claim(entity,entity_id,field,value,source,licence,retrieved_at)
                  VALUES('volume',?,'isbn_refuted',?,'opentome','open','x')""", ("v_rl_f_%d" % n, isbn(600 + n) + "|series:x"))
db.commit()
db.close()
del ASKED[:]
rep, out = run(path, source(), ["rl_f"])
eq("stage: an ISBN the library's own record refuted is not read for the line's set",
   (ASKED, claims(path)["rl_f"][0]["sets"]), (['bib.ens2bib any "40000006"'], ["40000006"]))

# a set the library's interface does not list: its answer holds none of the line's own records that name it
# (measured 2026-12-09: 1 set of 64 -- eleven records name it, the interface returns none, not even the set's
# own record). That is no answer about the set, and nothing is written from it
for k in (1001, 1002):
    cache_isbn(k, record(k, k - 1000, set_id="40000010"))
for k in (1101, 1102):
    cache_isbn(k, record(k, k - 1100, set_id="40000011"))
SETS["40000010"] = []
SETS["40000011"] = [record(k, k - 1100, set_id="40000011") for k in (1103, 1104)]        # volumes 3 and 4, not the line's 1 and 2
path = make_db({"rl_g": [1001, 1002], "rl_h": [1101, 1102], "rl_a": [101, 102, 103]})
rep, out = run(path, source(), ["rl_g", "rl_h", "rl_a"])
eq("a set whose answer lists none of the line's own records: no claim, counted, and the build is not marked",
   (sorted(claims(path)), rep["unlisted"], rep["unanswered"], rep["degraded"]), (["rl_a"], ["rl_g", "rl_h"], [], None))
eq("... and the stage says so", "2 whose set the library's interface does not list" in out, True)
# ... but the line's own records need not be NUMBERED there to be listed: a record of two volumes, and one whose
# number disagrees with its place, are the set's records all the same
cache_isbn(1201, record(1201, 1, set_id="40000012", h="Vol. 1-2", v=None))
cache_isbn(1202, record(1202, 4, set_id="40000012", h="2"))
SETS["40000012"] = [record(1201, 1, set_id="40000012", h="Vol. 1-2", v=None), record(1202, 4, set_id="40000012", h="2"),
                    record(1203, 3, set_id="40000012")]
path = make_db({"rl_i": [1201, 1202]})
rep, out = run(path, source(), ["rl_i"])
eq("a set that lists the line's own records, though it numbers none of them, is answered",
   (rep["unlisted"], [v[0] for v in claims(path)["rl_i"][0]["volumes"]]), ([], [3]))

# ---- no answer: the line keeps the label it has ------------------------------------------------------------
path = make_db({"rl_a": [101, 102, 103], "rl_b": [201, 202, 203]})
off = source(offline=True)
rep, out = run(path, off, ["rl_a", "rl_b"])
eq("offline, nothing cached: no claim, the lines are counted, and the build is not marked (it is not a failed refresh)",
   (claims(path), rep["unanswered"], rep["degraded"], meta(path)), ({}, ["rl_a", "rl_b"], None, None))
eq("offline: it says so", "::warning::" in out and "2 line(s)" in out, True)

DOWN.add("40000002")
src = source()
rep, out = run(path, src, ["rl_a", "rl_b"])
eq("a library that fails on a set never answered before: that line gets no claim, the others do",
   (sorted(claims(path)), rep["unanswered"]), (["rl_a"], ["rl_b"]))
eq("... and the build is marked: it is built and gated, never published (export/publish.sh)",
   (bool(rep["degraded"]), meta(path).get("round"), meta(path).get("unanswered")), (True, "held", ['bib.ens2bib any "40000002"']))
del ASKED[:]
rep, out = run(path, source(), ["rl_b", "rl_a"])
eq("a library that has failed is not asked again in that run: three tries at the one set, none at the next",
   (ASKED, claims(path), rep["unanswered"], meta(path).get("unanswered")),
   (['bib.ens2bib any "40000002"'] * 3, {}, ["rl_b", "rl_a"], ['bib.ens2bib any "40000002"', 'bib.ens2bib any "40000001"']))
del ASKED[:]
rep, out = run(path, source(d=src.cache), ["rl_b", "rl_a"])
eq("... but a set the cache holds whole still answers", (len(ASKED), sorted(claims(path)), rep["unanswered"]), (3, ["rl_a"], ["rl_b"]))
DOWN.clear()
rep, out = run(path, source(d=src.cache), ["rl_a", "rl_b"])
eq("the next run, with the library answering, clears its own mark", (sorted(claims(path)), rep["degraded"], meta(path)),
   (["rl_a", "rl_b"], None, None))

# a refresh that fails keeps the previous complete answer (tier0/lib_sru.py) -- and marks the build
src = source(refresh_days=28)
rep, out = run(path, src, ["rl_a"])
CLOCK[0] += 29 * 86400
SETS["40000001"].append(record(106, 6, year="2011"))
DOWN.add("40000001")
db = sqlite3.connect(path)
db.execute("INSERT INTO meta(key,value) VALUES('bnf:degraded',?)", (json.dumps({"reason": "x", "kept_previous": ["q"]}),))
db.commit()
db.close()
rep, out = run(path, src, ["rl_a"])
eq("a failed refresh: the claim is written from the answer kept",
   [v[0] for v in claims(path)["rl_a"][0]["volumes"]], [1, 2, 3, 4, 5])
m = meta(path)
eq("... the build is marked, beside what stage 3f had already recorded",
   (m.get("reason"), m.get("kept_previous"), m["held"]["kept_previous"], bool(m["held"]["reason"])),
   ("x", ["q"], ['bib.ens2bib any "40000001"'], True))
DOWN.clear()
rep, out = run(path, source(refresh_days=28, d=src.cache), ["rl_a"])
eq("a clean run takes its own part of the mark away and leaves stage 3f's", meta(path), {"reason": "x", "kept_previous": ["q"]})
eq("... and reads the refreshed set", [v[0] for v in claims(path)["rl_a"][0]["volumes"]], [1, 2, 3, 4, 5, 6])

# ---- the request cap: a full cold run needs more than the client's default -------------------------------
s = source()
H.cap(s, {})
eq("the stage's own cap when the environment names none", s.budget, H.BUDGET)
s.budget = 7
H.cap(s, {"TST_MAX_REQUESTS": "7"})
eq("the environment's cap stands", s.budget, 7)

# ---- the candidates: the French lines the exporter itself would call stalled ---------------------------
def make_catalogue():
    path = os.path.join(TMP, "db-%d.sqlite" % next(_n))
    db = sqlite3.connect(path)
    db.executescript(open(os.path.join(ROOT, "schema", "schema.sql"), encoding="utf8").read())
    # line: (work, market, language, volumes, first year, years between volumes, first ISBN number)
    rows = {"rl_q_jp": ("w_q", "JP", "ja", 8, 2001, 2, None), "rl_q_fr": ("w_q", "FR", "fr", 3, 2005, 1, 701),
            "rl_q_en": ("w_q", "EN", "en", 3, 2005, 1, None),
            "rl_r_jp": ("w_r", "JP", "ja", 8, 2001, 2, None), "rl_r_fr": ("w_r", "FR", "fr", 3, 2005, 1, 801),
            "rl_s_jp": ("w_s", "JP", "ja", 3, 2001, 1, None), "rl_s_fr": ("w_s", "FR", "fr", 3, 2005, 1, 901)}
    for wid, title in (("w_q", "Kuro Quest"), ("w_r", "Kuro Bound"), ("w_s", "Kuro Files")):
        db.execute("INSERT INTO work(id,primary_title,status,created_at,updated_at) VALUES(?,?,'ended','x','x')", (wid, title))
    for rid, (wid, market, lang, n_vols, year, step, k0) in rows.items():
        db.execute("""INSERT INTO release_line(id,work_id,medium,market,language,created_at,updated_at)
                      VALUES(?,?,'manga',?,?,'x','x')""", (rid, wid, market, lang))
        for n in range(1, n_vols + 1):
            db.execute("""INSERT INTO volume(id,release_line_id,number,isbn13,release_date,release_date_precision,
                                            created_at,updated_at) VALUES(?,?,?,?,?,'day','x','x')""",
                       ("v_%s_%d" % (rid, n), rid, str(n), isbn(k0 + n - 1) if k0 else None, "%d-06-15" % (year + (n - 1) * step)))
    db.commit()
    db.close()
    return path


def statuses(path):
    out = os.path.join(TMP, "art-%d.sqlite" % next(_n))
    with contextlib.redirect_stdout(io.StringIO()):
        to_mangarr.export(path, out)
    a = sqlite3.connect(out)
    got = dict(a.execute("SELECT tome_id, status FROM series"))
    a.close()
    return got


path = make_catalogue()
for k in (701, 702, 703):
    cache_isbn(k, record(k, k - 700, set_id="40000008"))
for k in (801, 802, 803):
    cache_isbn(k, record(k, k - 800, set_id="40000009"))
SETS["40000008"] = ([record(k, k - 700, set_id="40000008", year=str(1304 + k)) for k in (701, 702, 703)]       # 2005 ... 2007
                    + [record(704, 4, set_id="40000008", year=str(datetime.date.today().year - 1))])            # and last year
SETS["40000009"] = [record(k, k - 800, set_id="40000009", year=str(1204 + k)) for k in (801, 802, 803)]
before = statuses(path)
eq("the fixture: two French editions and an English one stalled beside an original that ran on, one French edition whole",
   (before["rl_q_fr"], before["rl_r_fr"], before["rl_q_en"], before["rl_s_fr"]), ("stalled", "stalled", "stalled", "completed"))
left = lambda: sorted(glob.glob(os.path.join(tempfile.gettempdir(), "opentome-held-dry-*")))
before_dry = left()
eq("candidates: the French lines the exporter calls stalled, by a dry run of the exporter", H.candidates(path), ["rl_q_fr", "rl_r_fr"])
eq("candidates: the dry run's folder is gone afterwards", left(), before_dry)
del ASKED[:]
with contextlib.redirect_stdout(io.StringIO()):
    rep = H.run(path, bnf=source())
after = statuses(path)
eq("the whole way: the line the library holds a fourth volume of, from last year, is not stalled any more; the one "
   "it holds no more of, and the English one, are", (after["rl_q_fr"], after["rl_r_fr"], after["rl_q_en"]),
   ("ongoing", "stalled", "stalled"))
del ASKED[:]
with contextlib.redirect_stdout(io.StringIO()):
    rep2 = H.run(path, bnf=source())
eq("a line this stage cleared is asked about again in the next run (its own claims do not hide its candidates)",
   (rep2["candidates"], sorted(claims(path)), statuses(path)["rl_q_fr"]), (2, ["rl_q_fr", "rl_r_fr"], "ongoing"))

V.CACHE, corr.DIR = REAL_CACHE, REAL_CORR
shutil.rmtree(TMP, ignore_errors=True)
if FAILS:
    print("FAILED: " + ", ".join(FAILS))
    sys.exit(1)
print("bnf held ok")
