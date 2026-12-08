#!/usr/bin/env python3
"""Round C merges (spec §3.2). Run: python3 tier0/test_round_c_merge.py"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import round_c_merge as m
FAILS = []
def eq(label, got, want):
    ok = got == want
    print(("  ok   " if ok else "  FAIL ") + label + ("" if ok else f"  got={got!r} want={want!r}"))
    if not ok: FAILS.append(label)

def V(rng, isbn=True): return {n: ("978%010d" % n if isbn else None) for n in rng}
eq("extend: 31-35 after 1-30", m.verdict(V(range(31, 36)), V(range(1, 31))), "extend")
eq("duplicate: same numbers, same ISBNs", m.verdict(V(range(31, 36)), V(range(1, 36))), "duplicate")
eq("duplicate: candidate without ISBNs", m.verdict(V(range(1, 4), False), V(range(1, 10))), "duplicate")
eq("kept: same number, different ISBN", m.verdict({1: "9780000000099"}, V(range(1, 10))), "kept")
eq("kept: a gap below the target's top", m.verdict(V(range(5, 8)), {1: None, 2: None, 10: None}), "kept")
eq("kept: empty candidate", m.verdict({}, V(range(1, 4))), "kept")
eq("kept: non-int candidate number", m.verdict({"A": None}, V(range(1, 4))), "kept")
eq("duplicate: string numbers", m.verdict({"1": None}, {"1": "x"}), "duplicate")
eq("kept/gap: Gamaran 31-35 after 1-22 (the tail continues the sequel)",
   m.verdict_why(V(range(31, 36)), V(range(1, 23))), ("kept", "gap"))
eq("extend/no reason: 31-35 after 1-30", m.verdict_why(V(range(31, 36)), V(range(1, 31))), ("extend", None))
eq("kept/verdict: same number, different ISBN", m.verdict_why({1: "9780000000099"}, V(range(1, 10))), ("kept", "verdict"))
def L(i, name, wt="Black Butler", arc=False, medium="manga", market="FR"):
    return {"id": i, "work_id": "w", "work_title": wt, "market": market, "medium": medium, "name": name, "arc_split": arc}
eq("T candidate", m.candidates([L("t", "Black Butler (Tomes 31 à aujourd'hui)"), L("b", "Black Butler")]), [("t", "b", "T")])
eq("W2 candidate", m.candidates([L("t", "Black Butler (Mangas)"), L("b", "Black Butler")]), [("t", "b", "W2")])
NOL = [L("t", "Kuro (Tomes 31 à aujourd'hui)"), L("b", "Kuro")]
ARCL = [L("t", "Black Butler (Tomes 31 à aujourd'hui)", arc=True), L("b", "Black Butler")]
eq("not the work's own line -> none", m.candidates(NOL), [])
eq("not the work's own line -> candidates_all lists it held", m.candidates_all(NOL), [("t", "b", "T", "not-own-line")])
eq("arc split out of the group -> none", m.candidates(ARCL), [])
eq("arc split out of the group -> candidates_all lists it held", m.candidates_all(ARCL), [("t", "b", "T", "arc")])
eq("candidates_all: a mergeable one has no reason",
   m.candidates_all([L("t", "Black Butler (Mangas)"), L("b", "Black Butler")]), [("t", "b", "W2", None)])
eq("other market -> none", m.candidates([L("t", "Black Butler (Tomes 31 à aujourd'hui)"), L("b", "Black Butler", market="JP")]), [])
eq("partie_number", [m.partie_number(q) for q in ("1re partie", "2e partie", "3ème partie", "partie 4", "1er partie",
                                                   "Saison 1", "Tomes 1 à 10", "")], [1, 2, 3, 4, 1, None, None, None])
eq("partie with a base line -> T",
   m.candidates([L("p", "Black Butler (2e partie)"), L("b", "Black Butler")]), [("p", "b", "T")])
eq("partie chunks with no base line chain into the lowest part",
   m.chunk_chains([L("a", "Kuro (2e partie)"), L("b", "Kuro (1re partie)"), L("c", "Kuro (3e partie)")]),
   [("a", "b"), ("c", "b")])
eq("nested parens: last ' (' splits", m.candidates([L("t", "X (Y) (Mangas)", wt="X (Y)"), L("b", "X (Y)", wt="X (Y)")]), [("t", "b", "W2")])


# ---- the stage on a tiny catalogue (run(db, carry)) -------------------------------------------------
# helpers copied from tier0/test_carried_ids.py (never import a test file)
import json, sqlite3, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for d in (os.path.join(ROOT, "schema"), os.path.join(ROOT, "export"), os.path.join(ROOT, "tier2")):
    sys.path.insert(0, d)
import corrections as corr
from load import load, _id
os.environ.pop("OPENTOME_COLD_START", None)
TMP = tempfile.mkdtemp(prefix="opentome-roundc-")
corr.DIR = tempfile.mkdtemp(prefix="opentome-nocorr-")          # no corrections in play


def catalogue(name, works):
    """works: [(work_key, title, [(market, medium, line, [(number, isbn, date)])])] -> db path.
    A line tuple may carry a 5th item: the line it is an arc of (arc_of)."""
    path = os.path.join(TMP, name + ".db")
    db = sqlite3.connect(path)
    db.executescript(open(os.path.join(ROOT, "schema", "schema.sql"), encoding="utf8").read())
    for key, title, lines, *more in works:
        recs = [dict({"volume": n, "line": ln[2], "medium": ln[1],
                      "markets": {"original": {"market": ln[0], "isbn13": isbn, "date": date,
                                               "date_precision": "day" if date else None}}},
                     **({"arc_of": ln[4]} if len(ln) > 4 and ln[4] else {}),
                     **({"wiki": ln[5], "article": ("List of %s chapters" if ln[5] == "en" else "Liste des chapitres de %s") % title}
                        if len(ln) > 5 else {}))
                for ln in lines for n, isbn, date in ln[3]]
        load(db, title, recs, work_key=key, titles=more[0] if more else None)
    db.commit()
    db.close()
    return path


def rl(key, market, line, medium="manga"):
    return _id("rl_", _id("w_", key), medium, market, line)


def vols(prefix, n, first=1, date=True):
    return [(str(i), "97840%08d" % (prefix * 1000 + i), "2010-01-%02d" % (i % 28 + 1) if date else None)
            for i in range(first, first + n)]


def carry_with(merges, rehomed=None):
    path = tempfile.mktemp(suffix=".sqlite", dir=TMP)
    A = sqlite3.connect(path)
    A.execute("CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT)")
    A.execute("INSERT INTO meta VALUES('round_c_merges', ?)", (json.dumps(merges),))
    if rehomed is not None:
        A.execute("INSERT INTO meta VALUES('round_c_rehomed', ?)", (json.dumps(rehomed),))
    A.commit()
    A.close()
    return path


def state(path, line):
    db = sqlite3.connect(path)
    have = db.execute("SELECT 1 FROM release_line WHERE id=?", (line,)).fetchone() is not None
    nums = sorted(int(n) for (n,) in db.execute("SELECT number FROM volume WHERE release_line_id=?", (line,)))
    meta = json.loads((db.execute("SELECT value FROM meta WHERE key='roundc:merged'").fetchone() or ["null"])[0])
    db.close()
    return have, nums, meta


BB = "fr:Black Butler"
TAIL = "Black Butler (Tomes 31 à aujourd'hui)"
main, tail = rl(BB, "FR", "Black Butler"), rl(BB, "FR", TAIL)

# extend: 1-30 + a tail 31-35
p = catalogue("extend", [(BB, "Black Butler", [("FR", "manga", "Black Butler", vols(1, 30)),
                                                ("FR", "manga", TAIL, vols(1, 5, 31))])])
m.run(p)
have, nums, meta = state(p, tail)
eq("extend: the tail line is gone", have, False)
eq("extend: the main line holds 35 numbers", state(p, main)[1], list(range(1, 36)))
eq("extend: meta lists the merge", meta, [[tail, main, "T", "extend", 5, 0, "rule"]])
D = sqlite3.connect(p)
eq("extend: meta roundc:names records the candidate's pipeline name",
   json.loads(D.execute("SELECT value FROM meta WHERE key='roundc:names'").fetchone()[0]), {tail: TAIL})
D.close()

# gap: Gamaran 1-22 + a "(Tomes 31 à aujourd'hui)" tail 31-35 that continues the sequel -> kept/gap
GA = "fr:Gamaran"
GTAIL = "Gamaran (Tomes 31 à aujourd'hui)"
gmain, gtail = rl(GA, "FR", "Gamaran"), rl(GA, "FR", GTAIL)
p = catalogue("gap", [(GA, "Gamaran", [("FR", "manga", "Gamaran", vols(1, 22)),
                                       ("FR", "manga", GTAIL, vols(1, 5, 31))])])
m.run(p)
eq("gap: the tail stays with 31-35, main keeps 1-22, meta lists kept/gap",
   (state(p, gtail), state(p, gmain)[1]),
   ((True, list(range(31, 36)), [[gtail, gmain, "T", "kept", 0, 0, "rule", "gap"]]), list(range(1, 23))))
# ... and a carried merge of that pair (an older build's extend) is refused: carry-conflict/gap
p = catalogue("gap-carry", [(GA, "Gamaran", [("FR", "manga", "Gamaran", vols(1, 22)),
                                             ("FR", "manga", GTAIL, vols(1, 5, 31))])])
m.run(p, carry_with([[gtail, gmain, "extend", "T"]]))
eq("gap: a carried extend of a gap pair is carry-conflict/gap",
   state(p, gtail), (True, list(range(31, 36)), [[gtail, gmain, "T", "carry-conflict", 0, 0, "carry", "gap"]]))

# duplicate: the tail repeats 31-35 with the main line's ISBNs
p = catalogue("dup", [(BB, "Black Butler", [("FR", "manga", "Black Butler", vols(1, 35)),
                                             ("FR", "manga", TAIL, vols(1, 5, 31))])])
m.run(p)
eq("duplicate: tail gone, main keeps 35, meta records 0 moved 5 dropped",
   (state(p, tail)[0], state(p, main)[1], state(p, tail)[2]),
   (False, list(range(1, 36)), [[tail, main, "T", "duplicate", 0, 5, "rule"]]))

# kept: a W2 line whose vol 1 has another ISBN
W2 = "Black Butler (Mangas)"
w2 = rl(BB, "FR", W2)
p = catalogue("kept", [(BB, "Black Butler", [("FR", "manga", "Black Butler", vols(1, 10)),
                                              ("FR", "manga", W2, vols(2, 3))])])
m.run(p)
eq("kept: the W2 line stays with its volumes, meta lists it 0/0",
   state(p, w2), (True, [1, 2, 3], [[w2, main, "W2", "kept", 0, 0, "rule", "verdict"]]))

# arc: an arc was split out of the tail's rows (release_line.parent_id = the tail) -> not a candidate
ARC = "Black Butler (Arc du cirque)"
p = catalogue("arc", [(BB, "Black Butler", [("FR", "manga", "Black Butler", vols(1, 30)),
                                             ("FR", "manga", TAIL, vols(1, 5, 31)),
                                             ("FR", "manga", ARC, vols(3, 2), TAIL)])])
m.run(p)
eq("arc: the tail stays (an arc came out of it), listed kept/arc", state(p, tail),
   (True, list(range(31, 36)), [[tail, main, "T", "kept", 0, 0, "rule", "arc"]]))

# re-apply 1: the carry recorded the merge; this build's tail is renamed and still a candidate
TAIL2 = "Black Butler (Volumes 31 à aujourd'hui)"
tail2 = rl(BB, "FR", TAIL2)
c1 = carry_with([[tail, main, "extend"]])
p = catalogue("renamed", [(BB, "Black Butler", [("FR", "manga", "Black Butler", vols(1, 30)),
                                                 ("FR", "manga", TAIL2, vols(1, 5, 31))])])
m.run(p, c1)
eq("re-apply: a renamed tail is still a candidate and merges by rule",
   (state(p, tail2)[0], state(p, main)[1], state(p, tail2)[2]),
   (False, list(range(1, 36)), [[tail2, main, "T", "extend", 5, 0, "rule"]]))

# re-apply 2: no rule matches any more (the work's title changed: the target is not the work's own
# line), but both ids exist -> the carry's record merges it
p = catalogue("carry", [(BB, "Kuroshitsuji", [("FR", "manga", "Black Butler", vols(1, 30)),
                                               ("FR", "manga", TAIL, vols(1, 5, 31))])])
m.run(p, c1)
eq("re-apply: no rule matches, the carry record merges by id",
   (state(p, tail)[0], state(p, main)[1], state(p, tail)[2]),
   (False, list(range(1, 36)), [[tail, main, "T", "extend", 5, 0, "carry"]]))

# carry-conflict (a): the carry recorded tail -> main, but this build splits an arc out of the tail
p = catalogue("conflict-arc", [(BB, "Black Butler", [("FR", "manga", "Black Butler", vols(1, 30)),
                                                      ("FR", "manga", TAIL, vols(1, 5, 31)),
                                                      ("FR", "manga", ARC, vols(3, 2), TAIL)])])
m.run(p, c1)
D = sqlite3.connect(p)
eq("carry-conflict (arc): the tail stays, the arc still hangs under it, listed carry-conflict/arc",
   (state(p, tail), D.execute("SELECT parent_id FROM release_line WHERE id=?", (rl(BB, "FR", ARC),)).fetchone()[0]),
   ((True, list(range(31, 36)), [[tail, main, "T", "carry-conflict", 0, 0, "carry", "arc"]]), tail))
D.close()

# carry-conflict (b): main grew to 1-32; the tail's 31-32 carry other ISBNs -> no merge, nothing dropped
p = catalogue("conflict-isbn", [(BB, "Kuroshitsuji", [("FR", "manga", "Black Butler", vols(1, 32)),
                                                       ("FR", "manga", TAIL, vols(5, 5, 31))])])
m.run(p, c1)
D = sqlite3.connect(p)
eq("carry-conflict (verdict): the tail keeps 31-35, main 1-32, 37 volumes in all, listed carry-conflict",
   (state(p, tail), state(p, main)[1], D.execute("SELECT COUNT(*) FROM volume").fetchone()[0]),
   ((True, list(range(31, 36)), [[tail, main, "T", "carry-conflict", 0, 0, "carry", "verdict:kept"]]),
    list(range(1, 33)), 37))
D.close()

# re-apply 3: a carry record whose target is gone does nothing
p = catalogue("gone", [(BB, "Kuroshitsuji", [("FR", "manga", TAIL, vols(1, 5, 31))])])
m.run(p, carry_with([[tail, main, "extend"]]))
eq("re-apply: a record whose target is absent is skipped", state(p, tail), (True, list(range(31, 36)), []))

# zero-padded numbers: counted and printed, never fatal
import contextlib, io
p = catalogue("padded", [(BB, "Black Butler", [("FR", "manga", "Black Butler", [("01", None, None), ("2", None, None)])])])
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    m.run(p)
eq("padded: a zero-padded number is reported", "1 line(s) with zero-padded volume numbers" in buf.getvalue(), True)

# the export writes the applied merges (not the kept ones) as artifact meta round_c_merges
from to_mangarr import export
p = catalogue("export", [(BB, "Black Butler", [("FR", "manga", "Black Butler", vols(1, 30)),
                                                ("FR", "manga", TAIL, vols(1, 5, 31)),
                                                ("FR", "manga", W2, [("1", "9784099999999", None)])])])
m.run(p)
art = p.replace(".db", ".sqlite")
export(p, art, None)
A = sqlite3.connect(art)
eq("export: meta round_c_merges lists applied merges only",
   json.loads((A.execute("SELECT value FROM meta WHERE key='round_c_merges'").fetchone() or ["null"])[0]),
   [[tail, main, "extend", "T", TAIL]])
A.close()

# a carry-conflict ships the candidate again on purpose: the export lists it in meta round_c_conflicts
p = catalogue("export-conflict", [(BB, "Kuroshitsuji", [("FR", "manga", "Black Butler", vols(1, 32)),
                                                         ("FR", "manga", TAIL, vols(5, 5, 31))])])
m.run(p, c1)
art = p.replace(".db", ".sqlite")
export(p, art, None)
A = sqlite3.connect(art)
meta = dict(A.execute("SELECT key, value FROM meta"))
eq("export: meta round_c_conflicts lists the refused carried merge, round_c_merges stays absent",
   (json.loads(meta.get("round_c_conflicts", "null")), "round_c_merges" in meta),
   ([[tail, main, "verdict:kept"]], False))
A.close()
# ---- the corrections round (2026-11-23): kinds P, D, C -------------------------------------------------
# P: "<own line> (any qualifier)" whose volumes DUPLICATE the own line merges; an extend never does
eq("P candidate: any other qualifier on the own line",
   m.candidates_all([L("s", "Black Butler (Saison 1 : La rage)"), L("b", "Black Butler")]), [("s", "b", "P", None)])
eq("P: not the own line -> held as before", m.candidates_all([L("s", "Kuro (Saison 1)"), L("b", "Kuro")]), [("s", "b", "P", "not-own-line")])
HS = "fr:Hajime no Sample"
hmain, hs1, hs2, hsuite = (rl(HS, "JP", n) for n in ("Hajime no Sample", "Hajime no Sample (Saison 1 : La rage)",
                                                       "Hajime no Sample (Saison 2 : Destins)", "Hajime no Sample (Suite)"))
p = catalogue("kind-p", [(HS, "Hajime no Sample", [("JP", "manga", "Hajime no Sample", vols(7, 10)),
                                                    ("JP", "manga", "Hajime no Sample (Saison 1 : La rage)", vols(7, 5)),
                                                    ("JP", "manga", "Hajime no Sample (Saison 2 : Destins)", vols(8, 5)),
                                                    ("JP", "manga", "Hajime no Sample (Suite)", vols(7, 5, 11))])])
done = m.run(p)
eq("P: the duplicate section line is gone", state(p, hs1)[0], False)
eq("P: a section line with other ISBNs stays", state(p, hs2)[0], True)
eq("P: a contiguous tail with a plain qualifier stays (P never extends)", state(p, hsuite)[0], True)
eq("P: meta records the merge only (a kept P line is an ordinary sub-line)",
   sorted((d[0], d[2], d[3]) for d in done), [(hs1, "P", "duplicate")])

# D: two lines of one work, market and medium whose volumes duplicate each other (shared numbers carry the same
# ISBNs, at least 3 of them) merge; the own line survives, else the unqualified name, else the English article's,
# else the smaller id; the survivor takes the other's extra numbers
SW = "en:Sword Sample"
prog, arc1 = rl(SW, "JP", "Sword Sample: Progressive"), rl(SW, "JP", "Arc 1 - Sword Sample: Progressive")
p = catalogue("kind-d", [(SW, "Sword Sample", [("JP", "manga", "Sword Sample: Progressive", vols(3, 7), None, "en"),
                                               ("JP", "manga", "Arc 1 - Sword Sample: Progressive", vols(3, 7), None, "fr")])])
done = m.run(p)
eq("D: the French-article twin is gone, the English-article line survives", (state(p, arc1)[0], state(p, prog)[0]), (False, True))
eq("D: meta row", [(d[0], d[1], d[2], d[3]) for d in done], [(arc1, prog, "D", "duplicate")])
# D, a carried decision stands (2026-12-01): the carry merged "<w> 4koma" into "<w> (4-koma" (the heading trim had
# cut its ")", so it read unqualified); the build now writes "<w> (4-koma)" -- qualified -- under the same id, and
# the rule alone would keep "<w> 4koma", shipping the line the carry merged away
KS = "en:Kaze Sample"
k4, k4k = rl(KS, "JP", "Kaze Sample 4koma"), rl(KS, "JP", "Kaze Sample (4-koma)")
KL = [(KS, "Kaze Sample", [("JP", "manga", "Kaze Sample 4koma", vols(6, 3)), ("JP", "manga", "Kaze Sample (4-koma)", vols(6, 3))])]
p0 = catalogue("kind-d-carry0", KL)
done = m.run(p0)
eq("D: with no carry the rule keeps the unqualified name", [(d[0], d[1]) for d in done], [(k4k, k4)])
p = catalogue("kind-d-carry", KL)
done = m.run(p, carry_with([[k4, k4k, "duplicate", "D", "Kaze Sample 4koma"]]))
eq("D: a carried decision stands -- the line the carry merged away merges again, the carried target survives",
   ((state(p, k4)[0], state(p, k4k)[0]), [(d[0], d[1], d[2], d[3]) for d in done]),
   ((False, True), [(k4, k4k, "D", "duplicate")]))
# ... every candidate the carry merged into one target (two articles' copies of one edition)
k4b = rl(KS, "JP", "Kaze Sample (Version B)")
p = catalogue("kind-d-carry2", [(KS, "Kaze Sample", [("JP", "manga", "Kaze Sample 4koma", vols(6, 3)),
                                                     ("JP", "manga", "Kaze Sample (Version B)", vols(6, 3)),
                                                     ("JP", "manga", "Kaze Sample (4-koma)", vols(6, 3))])])
done = m.run(p, carry_with([[k4, k4k, "duplicate", "D", "Kaze Sample 4koma"],
                            [k4b, k4k, "duplicate", "D", "Kaze Sample (Version B)"]]))
eq("D: ... and every candidate the carry merged into that target",
   ((state(p, k4)[0], state(p, k4b)[0], state(p, k4k)[0]), sorted((d[0], d[1]) for d in done)),
   ((False, False, True), sorted([(k4, k4k), (k4b, k4k)])))
# ... but never onto a merge that would fold a line an arc was split out of (the carry replay's 'arc' refusal), and a
# carried row naming a line into itself changes nothing (review 2026-12-01)
KA = [(KS, "Kaze Sample", [("JP", "manga", "Kaze Sample 4koma", vols(6, 3)), ("JP", "manga", "Kaze Sample (4-koma)", vols(6, 3)),
                           ("JP", "manga", "Kaze Sample 4koma Arc", vols(6, 1, 9), "Kaze Sample 4koma")])]
p0 = catalogue("kind-d-arc0", KA)
m.run(p0)
p = catalogue("kind-d-arc", KA)
m.run(p, carry_with([[k4, k4k, "duplicate", "D", "Kaze Sample 4koma"]]))
eq("D: the carried decision does not fold a line an arc was split out of (the rule decides as with no carry)",
   (state(p, k4)[0], state(p, k4k)[0]), (state(p0, k4)[0], state(p0, k4k)[0]))
p = catalogue("kind-d-self", KL)
done = m.run(p, carry_with([[k4k, k4k, "duplicate", "D", "Kaze Sample (4-koma)"]]))
eq("D: a carried row naming a line into itself changes nothing", [(d[0], d[1]) for d in done], [(k4k, k4)])
YS = "en:Yowamushi Sample"
ymain, yvols = rl(YS, "JP", "Yowamushi Sample"), rl(YS, "JP", "Yowamushi Sample volumes")
p = catalogue("kind-d-prefix", [(YS, "Yowamushi Sample", [("JP", "manga", "Yowamushi Sample", vols(4, 95)),
                                                          ("JP", "manga", "Yowamushi Sample volumes", vols(4, 101))])])
done = m.run(p)
eq("D: the own line survives and takes the longer twin's extra numbers", (state(p, yvols)[0], state(p, ymain)[1][-1]), (False, 101))
eq("D: meta row counts the moved numbers", [(d[0], d[1], d[2], d[3], d[4]) for d in done], [(yvols, ymain, "D", "duplicate", 6)])
p = catalogue("kind-d-two", [(YS, "Yowamushi Sample", [("JP", "manga", "Yowamushi Sample", vols(4, 95)),
                                                       ("JP", "manga", "Yowamushi Sample volumes", vols(5, 2))])])
done = m.run(p)
eq("D: fewer than three shared ISBNs is no evidence", (state(p, yvols)[0], done), (True, []))
p = catalogue("kind-d-diff", [(YS, "Yowamushi Sample", [("JP", "manga", "Yowamushi Sample", vols(4, 10)),
                                                        ("JP", "manga", "Yowamushi Sample (Perfect)", vols(5, 10))])])
done = m.run(p)
eq("D/P: other ISBNs on every number: nothing merges, nothing recorded", (state(p, rl(YS, "JP", "Yowamushi Sample (Perfect)"))[0], done), (True, []))

# C: "(= Volumes N à M =)" chunks with continuous numbering and no own line fold into the lowest chunk
AO = "fr:Aoashi Sample"
c1, c2, c3 = (rl(AO, "FR", n) for n in ("Aoashi Sample (= Volumes 1 à 10 =)", "Aoashi Sample (= Volumes 11 à 20 =)", "Aoashi Sample (= Volumes 21 à 30 =)"))
p = catalogue("kind-c", [(AO, "Aoashi Sample", [("FR", "manga", "Aoashi Sample (= Volumes 1 à 10 =)", vols(9, 10)),
                                                ("FR", "manga", "Aoashi Sample (= Volumes 11 à 20 =)", vols(9, 10, 11)),
                                                ("FR", "manga", "Aoashi Sample (= Volumes 21 à 30 =)", vols(9, 10, 21))])])
done = m.run(p)
eq("C: the later chunks are gone, the first holds 1-30", (state(p, c2)[0], state(p, c3)[0], state(p, c1)[1]), (False, False, list(range(1, 31))))
eq("C: meta rows", [(d[0], d[1], d[2], d[3]) for d in done], [(c2, c1, "C", "extend"), (c3, c1, "C", "extend")])
p = catalogue("kind-c-gap", [(AO, "Aoashi Sample", [("FR", "manga", "Aoashi Sample (= Volumes 1 à 10 =)", vols(9, 10)),
                                                    ("FR", "manga", "Aoashi Sample (Tomes 21 à 30)", vols(9, 10, 21))])])
done = m.run(p)
eq("C: a gap keeps the chunks apart", (state(p, rl(AO, "FR", "Aoashi Sample (Tomes 21 à 30)"))[0], [d[3] for d in done]), (True, ["kept"]))
# C: chunks fold in RANGE order whatever their ids sort like (the French Aoashi, rebuild 11: ids sorted 21-30 before
# 11-20, so 21-30 met a one-chunk target and was kept as a "gap")
names = ["%s (= Volumes %d à %d =)" % ("{b}", a, a + 9) for a in (1, 11, 21, 31)]
for base in ("Chunk Sample %s" % ch for ch in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"):
    key = "fr:" + base
    ids = [rl(key, "FR", n.format(b=base)) for n in names]
    if sorted(ids) != ids:
        break
else:
    raise SystemExit("no base name whose chunk ids sort out of range order -- the C-order case needs one")
p = catalogue("kind-c-order", [(key, base, [("FR", "manga", n.format(b=base), vols(9, 10, a)) for n, a in zip(names, (1, 11, 21, 31))])])
done = m.run(p)
eq("C: every chunk folds into the first in range order, whatever the ids sort like",
   (state(p, ids[0])[1], [state(p, i)[0] for i in ids[1:]], sorted(d[3] for d in done)),
   (list(range(1, 41)), [False, False, False], ["extend", "extend", "extend"]))
eq("article_lang: shapes and the work's own titles",
   [m.article_lang(t, [("ja", "ソード"), ("de", "Schwert")]) for t in ("List of Sword chapters", "Liste des chapitres de Sword", "ソード", "schwert", "Sword")],
   ["en", "fr", "ja", "de", ""])
eq("C: chunk pattern", [m.chunk_range(n) for n in ("= Volumes 1 à 10 =", "Tomes 21 à 30", "Volumes 11-20", "Tomes 31 à aujourd'hui", "Saison 1")],
   [(1, 10), (21, 30), (11, 20), None, None])

# a licensed line named like the retired twin is pinned to the survivor -- with a non-ASCII capital in the name
# (SQLite's LOWER() leaves "Édition" as it is; the match is made in Python)
CE = "fr:Cat Sample"
cmain, ctwin, cfr = rl(CE, "JP", "Cat Sample"), rl(CE, "JP", "Cat Sample (Édition deluxe)"), rl(CE, "FR", "Cat Sample (Édition deluxe)")
p = catalogue("accent-pin", [(CE, "Cat Sample", [("JP", "manga", "Cat Sample", vols(6, 10)),
                                                 ("JP", "manga", "Cat Sample (Édition deluxe)", vols(6, 10)),
                                                 ("FR", "manga", "Cat Sample (Édition deluxe)", vols(7, 10))])])
m.run(p)
D = sqlite3.connect(p)
eq("a licensed line named like the retired twin (É) is pinned to the survivor",
   D.execute("SELECT value, source FROM claim WHERE entity='release_line' AND entity_id=? AND field='origin_line'", (cfr,)).fetchone(), (cmain, "opentome"))
D.close()

# a derived origin pin (an earlier merge's) that names the twin a P merge retires follows it to the survivor
DQ = "fr:Dragon Sample"
jmain, jtwin, fr = rl(DQ, "JP", "Dragon Sample"), rl(DQ, "JP", "Dragon Sample (Édition 2020)"), rl(DQ, "FR", "Dragon Sample (Édition 2020)")
p = catalogue("stale-pin", [(DQ, "Dragon Sample", [("JP", "manga", "Dragon Sample", vols(2, 10)),
                                                   ("JP", "manga", "Dragon Sample (Édition 2020)", vols(2, 10)),
                                                   ("FR", "manga", "Dragon Sample (Édition 2020)", vols(3, 10))])])
D = sqlite3.connect(p)
D.execute("INSERT INTO claim VALUES('release_line',?,'origin_line',?,'opentome',NULL,'open','x','')", (fr, jtwin))
D.commit(); D.close()
m.run(p)
D = sqlite3.connect(p)
eq("stale derived pin: follows the retired twin to the survivor",
   D.execute("SELECT value FROM claim WHERE entity='release_line' AND entity_id=? AND field='origin_line'", (fr,)).fetchone(), (jmain,))
D.close()

# P / D tolerate one differing ISBN on an otherwise identical twin; a number one side lacks an ISBN for is neutral
eq("near_duplicate: identical", m.near_duplicate(V(range(1, 11)), V(range(1, 11))), True)
one_off = V(range(1, 11)); one_off[11 - 1] = "9780000000099"
eq("near_duplicate: one typo in 10", m.near_duplicate(one_off, V(range(1, 11))), True)
two_off = dict(one_off); two_off[9] = "9780000000098"
eq("near_duplicate: two differ -> no", m.near_duplicate(two_off, V(range(1, 11))), False)
eq("near_duplicate: target lacks ISBNs on some numbers", m.near_duplicate(V(range(1, 11)), {**V(range(1, 11)), 4: None, 7: None}), True)
eq("near_duplicate: too few shared", m.near_duplicate(V(range(1, 3)), V(range(1, 11))), False)
# P: the target may be the line the candidate hangs under, not only the work's own line
eq("P candidate: the candidate's parent is a valid target",
   m.candidates_all([dict(L("s", "Kuro (Saison 1)"), parent="b"), L("b", "Kuro")]), [("s", "b", "P", None)])
# a dropped twin's claims move to the kept volume
KZ = "fr:Kekkai Sample"
kmain, ktwin = rl(KZ, "JP", "Kekkai Sample"), rl(KZ, "JP", "Kekkai Sample (Chapter and volume list)")
p = catalogue("moved-claims", [(KZ, "Kekkai Sample", [("JP", "manga", "Kekkai Sample", [(str(i), "97840%08d" % (12000 + i), None) for i in range(1, 6)]),
                                                     ("JP", "manga", "Kekkai Sample (Chapter and volume list)", [(str(i), "97840%08d" % (12000 + i), "2011-02-%02d" % i) for i in range(1, 6)])])])
m.run(p)
D = sqlite3.connect(p)
kept_v = D.execute("SELECT id FROM volume WHERE release_line_id=? AND number='3'", (kmain,)).fetchone()[0]
eq("moved claims: the kept volume now carries the twin's date claim",
   D.execute("SELECT value FROM claim WHERE entity='volume' AND entity_id=? AND field='release_date'", (kept_v,)).fetchone(), ("2011-02-03",))
eq("moved claims: the twin is gone", state(p, ktwin)[0], False)
D.close()

# French part articles of one edition, no base line: the parts chain into the 1re partie (kind C, extend)
KS = "fr:Kuro Sample"
k1, k2, k3 = (rl(KS, "FR", "Kuro Sample (%s partie)" % o) for o in ("1re", "2e", "3e"))
p = catalogue("partie-chain", [(KS, "Kuro Sample", [("FR", "manga", "Kuro Sample (1re partie)", vols(30, 40)),
                                                    ("FR", "manga", "Kuro Sample (2e partie)", vols(31, 40, 41)),
                                                    ("FR", "manga", "Kuro Sample (3e partie)", vols(32, 27, 81))])])
m.run(p)
eq("partie chain: the 1re partie holds 1-107", state(p, k1)[1], list(range(1, 108)))
eq("partie chain: the other parts are gone", (state(p, k2)[0], state(p, k3)[0]), (False, False))

# ---- kind X: an edition listed under two works (tier0/cross_work.py) --------------------------------------
FK, TK = "fr:Liste des chapitres de Kuro Sample (1re partie)", "en:List of Kuro Files chapters"
FRAG_TITLES = {"fr": "Liste des chapitres de Kuro Sample (1re partie)"}
TARGET_TITLES = {"en": "Kuro Files", "fr": "Kuro Sample", "ja": "クロ"}
PART = "Kuro Sample (1re partie)"
jp_f, fr_f, jp_t = rl(FK, "JP", PART), rl(FK, "FR", PART), rl(TK, "JP", "Kuro Files")
w_f, w_t = _id("w_", FK), _id("w_", TK)
def fragment_catalogue(name, jp_frag_vols, jp_target_vols, part=PART):
    return catalogue(name, [(FK, part, [("JP", "manga", part, jp_frag_vols), ("FR", "manga", part, vols(41, 40))],
                             {"fr": "Liste des chapitres de " + part}),
                            (TK, "Kuro Files", [("JP", "manga", "Kuro Files", jp_target_vols)], TARGET_TITLES)])
def work_of(path, line):
    db = sqlite3.connect(path)
    try:
        return (db.execute("SELECT work_id FROM release_line WHERE id=?", (line,)).fetchone() or [None])[0]
    finally:
        db.close()
def meta_of(path, key):
    db = sqlite3.connect(path)
    try:
        return json.loads((db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone() or ["null"])[0])
    finally:
        db.close()

p = fragment_catalogue("x-fragment", vols(40, 40), vols(40, 41))
m.run(p)
eq("X fragment: its Japanese duplicate merged into the target's line, which holds 1-41",
   (state(p, jp_f)[0], state(p, jp_t)[1]), (False, list(range(1, 42))))
eq("X fragment: one X record", [d[:4] + d[6:7] for d in state(p, jp_t)[2] if d[2] == "X"], [[jp_f, jp_t, "X", "duplicate", "rule"]])
eq("X fragment: its French line re-homed onto the target work, same id", work_of(p, fr_f), w_t)
D = sqlite3.connect(p)
eq("X fragment: the re-homed French line pairs with the target's Japanese line (origin_line)",
   D.execute("SELECT value FROM claim WHERE entity='release_line' AND entity_id=? AND field='origin_line'", (fr_f,)).fetchone(), (jp_t,))
eq("X fragment: the fragment work has no lines left", D.execute("SELECT COUNT(*) FROM release_line WHERE work_id=?", (w_f,)).fetchone(), (0,))
eq("X fragment: the emptied fragment work is removed with its titles (the audit fails a work with no lines)",
   [D.execute("SELECT COUNT(*) FROM %s WHERE %s=?" % t, (w_f,)).fetchone()[0] for t in (("work", "id"), ("work_title", "work_id"))],
   [0, 0])
eq("X fragment: the target work stays", D.execute("SELECT COUNT(*) FROM work WHERE id=?", (w_t,)).fetchone(), (1,))
D.close()
eq("X fragment: the re-home is recorded", meta_of(p, "roundc:rehomed"), [[fr_f, w_f, w_t, "rule"]])

p = fragment_catalogue("x-newer", vols(40, 17), vols(40, 16))
m.run(p)
eq("X fragment: a number the target lacks moves over (17)", state(p, jp_t)[1], list(range(1, 18)))

# the same fragment once its article was renamed: nothing names the target any more
OTHER = "Autre Nom (1re partie)"
jp_o, fr_o = rl(FK, "JP", OTHER), rl(FK, "FR", OTHER)
p = fragment_catalogue("x-carry", vols(40, 40), vols(40, 41), part=OTHER)
m.run(p, carry_with([[jp_o, jp_t, "duplicate", "X", OTHER]], rehomed=[[fr_o, w_t]]))
eq("X carry: the carried merge applies by id though the title no longer names the target",
   [d[:4] + d[6:7] for d in state(p, jp_t)[2] if d[2] == "X"], [[jp_o, jp_t, "X", "duplicate", "carry"]])
eq("X carry: the carried re-home applies by id", (work_of(p, fr_o), meta_of(p, "roundc:rehomed")), (w_t, [[fr_o, w_f, w_t, "carry"]]))
p = fragment_catalogue("x-nocarry", vols(40, 40), vols(40, 41), part=OTHER)
m.run(p)
eq("X: without a witness or a carry nothing moves", (state(p, jp_o)[0], work_of(p, fr_o)), (True, w_f))
p = fragment_catalogue("x-carry-conflict", vols(40, 40), vols(42, 41), part=OTHER)
m.run(p, carry_with([[jp_o, jp_t, "duplicate", "X", OTHER]]))
eq("X carry: a carried merge the volumes no longer allow is refused (carry-conflict), both lines stay",
   ([d[3] for d in meta_of(p, "roundc:merged") if d[2] == "X"], state(p, jp_o)[0], state(p, jp_t)[0]),
   (["carry-conflict"], True, True))

# a section's French twin moves with it, so its origin pin stays inside one work (the export's contract rule)
PK, SK = "en:Kuro Files", "en:Kuro Files: Side Story"
p_jp, p_fr, s_jp = rl(PK, "JP", "Kuro Files (Side Story)"), rl(PK, "FR", "Kuro Files (Side Story)"), rl(SK, "JP", "Kuro Files: Side Story")
p = catalogue("x-twin", [(PK, "Kuro Files", [("JP", "manga", "Kuro Files", vols(50, 30)),
                                             ("JP", "manga", "Kuro Files (Side Story)", vols(51, 6)),
                                             ("FR", "manga", "Kuro Files (Side Story)", vols(52, 6))], {"en": "Kuro Files", "ja": "クロ"}),
                         (SK, "Kuro Files: Side Story", [("JP", "manga", "Kuro Files: Side Story", vols(51, 6))],
                          {"en": "Kuro Files: Side Story", "ja": "クロ外伝"})])
m.run(p)
D = sqlite3.connect(p)
eq("X twin: the section merged; its French twin is on the spin-off's work and pinned to the spin-off's line",
   (state(p, p_jp)[0], work_of(p, p_fr),
    D.execute("SELECT value FROM claim WHERE entity='release_line' AND entity_id=? AND field='origin_line'", (p_fr,)).fetchone()),
   (False, _id("w_", SK), (s_jp,)))
D.close()
eq("X twin: recorded as a re-home", meta_of(p, "roundc:rehomed"), [[p_fr, _id("w_", PK), _id("w_", SK), "rule"]])

# the registry shape: the parent's list carries the spin-off's edition under a name that is no title of the spin-off;
# the Japanese registry's record of the shared ISBNs (registry_title, stage 4) names the owner by its Japanese title
QK = "en:Kuro Quest"
YEARS = "Kuro Files (The Quest Years)"
y_jp, y_fr, q_jp = rl(PK, "JP", YEARS), rl(PK, "FR", YEARS), rl(QK, "JP", "Kuro Quest")
def registry_catalogue(name, section_vols=None, native="クロ クエスト 外伝", registry=True, registry_dates=False):
    path = catalogue(name, [(PK, "Kuro Files", [("JP", "manga", "Kuro Files", vols(50, 30)),
                                                ("JP", "manga", YEARS, section_vols or vols(55, 6)),
                                                ("FR", "manga", YEARS, vols(56, 6))], {"en": "Kuro Files", "ja": "クロ"}),
                            (QK, "Kuro Quest", [("JP", "manga", "Kuro Quest", vols(55, 6))], {"en": "Kuro Quest"})])
    db = sqlite3.connect(path)
    if native:
        db.execute("UPDATE work SET native_title=? WHERE id=?", (native, _id("w_", QK)))
    for vid, isbn, num in db.execute("""SELECT v.id, v.isbn13, v.number FROM volume v JOIN release_line rl ON rl.id=v.release_line_id
                                        WHERE rl.market='JP' AND v.isbn13 LIKE '9784000055%'""").fetchall():
        if registry:
            db.execute("INSERT INTO claim(entity,entity_id,field,value,source,source_url,licence,retrieved_at,via) "
                       "VALUES('volume',?,'registry_title',?,'openbd',?,'noncommercial','x','')",
                       (vid, json.dumps(["外伝 クロ・クエスト %s" % num, "クロ文庫"], ensure_ascii=False), "https://api.openbd.jp/v1/get?isbn=" + isbn))
        if registry_dates:                                   # the registry's date of the ISBN: the same on both lines
            db.execute("INSERT INTO claim(entity,entity_id,field,value,source,source_url,licence,retrieved_at,via) "
                       "VALUES('volume',?,'release_date','2010-01','openbd',NULL,'noncommercial','x','')", (vid,))
    db.commit(); db.close()
    return path

p = registry_catalogue("x-registry")
m.run(p)
eq("X registry: the section merged into the line of the work the registry names; its French twin moved with it",
   (state(p, y_jp)[0], state(p, q_jp)[1], work_of(p, y_fr)), (False, [1, 2, 3, 4, 5, 6], _id("w_", QK)))
eq("X registry: recorded like every kind X merge", [d[:4] + d[6:7] for d in meta_of(p, "roundc:merged") if d[2] == "X"],
   [[y_jp, q_jp, "X", "duplicate", "rule"]])
p = registry_catalogue("x-registry-none", registry=False)
m.run(p)
eq("X registry: without the registry's titles nothing moves", (state(p, y_jp)[0], work_of(p, y_fr)), (True, _id("w_", PK)))
p = registry_catalogue("x-registry-untitled", native=None)
m.run(p)
eq("X registry: the spin-off's work has no Japanese title: nothing moves", state(p, y_jp)[0], True)
later = [(n, i, "2015-06-%02d" % (int(n) + 1)) for n, i, _ in vols(55, 6)]
p = registry_catalogue("x-registry-dates", section_vols=later, registry_dates=True)
m.run(p)
eq("X registry: the two articles date the volumes to different months: held (the registry's own date of the ISBN is no witness)",
   state(p, y_jp)[0], True)
p = registry_catalogue("x-registry-carry", registry=False)
m.run(p, carry_with([[y_jp, q_jp, "duplicate", "X", YEARS]], rehomed=[[y_fr, _id("w_", QK)]]))
eq("X registry: a carried merge stands without the registry",
   (state(p, y_jp)[0], work_of(p, y_fr), [d[:4] + d[6:7] for d in meta_of(p, "roundc:merged") if d[2] == "X"]),
   (False, _id("w_", QK), [[y_jp, q_jp, "X", "duplicate", "carry"]]))

# one work under two ids (an English and a French article no link joins, the same Japanese title): the French work's
# own line retires into the English work's, its French edition follows, and its French title goes with them -- the
# French main line is named by its work's official French title (export local_name)
TWK, JUK = "en:Kuro Twin", "fr:Kuro Jumeau"
def twin_works(name, french_lines=None, french_title="Kuro Jumeau", native="クロ ツイン"):
    path = catalogue(name, [(TWK, "Kuro Twin", [("JP", "manga", "Kuro Twin", vols(57, 6))], {"en": "Kuro Twin"}),
                            (JUK, french_title, french_lines or [("JP", "manga", french_title, vols(57, 6)),
                                                                 ("FR", "manga", french_title, vols(58, 6))],
                             {"fr": french_title})])
    db = sqlite3.connect(path)
    for key in (TWK, JUK):
        db.execute("UPDATE work SET native_title=? WHERE id=?", (native, _id("w_", key)))
    for vid, isbn, num in db.execute("""SELECT v.id, v.isbn13, v.number FROM volume v JOIN release_line rl ON rl.id=v.release_line_id
                                        WHERE rl.market='JP'""").fetchall():
        db.execute("INSERT INTO claim(entity,entity_id,field,value,source,source_url,licence,retrieved_at,via) "
                   "VALUES('volume',?,'registry_title',?,'openbd',?,'noncommercial','x','')",
                   (vid, json.dumps(["クロ・ツイン %s" % num, "クロ文庫"], ensure_ascii=False), "https://api.openbd.jp/v1/get?isbn=" + isbn))
    db.commit(); db.close()
    return path

def titles_of(path, key):
    db = sqlite3.connect(path)
    try:
        return sorted(db.execute("SELECT language, title, kind FROM work_title WHERE work_id=?", (_id("w_", key),)))
    finally:
        db.close()

p = twin_works("x-registry-twins")
m.run(p)
eq("X registry, one work under two ids: the French work's line merged, its French edition moved, the work is gone",
   (state(p, rl(JUK, "JP", "Kuro Jumeau"))[0], work_of(p, rl(JUK, "FR", "Kuro Jumeau")), titles_of(p, JUK)),
   (False, _id("w_", TWK), []))
eq("X registry, one work under two ids: the retired work's French title is the survivor's, official as it was",
   titles_of(p, TWK), [("en", "Kuro Twin", "official"), ("fr", "Kuro Jumeau", "official")])
# a bibliography's lines are sections ("Sei Ito (Works)"): its name is no title of the work its lines joined
p = twin_works("x-registry-bibliography", french_title="Sei Ito",
               french_lines=[("JP", "manga", "Sei Ito (Works)", vols(57, 6)), ("FR", "manga", "Sei Ito (Works)", vols(58, 6))])
m.run(p)
eq("X registry, a bibliography emptied into the work: gone, and its name is not a title of that work",
   (state(p, rl(JUK, "JP", "Sei Ito (Works)"))[0], work_of(p, rl(JUK, "FR", "Sei Ito (Works)")), titles_of(p, JUK), titles_of(p, TWK)),
   (False, _id("w_", TWK), [], [("en", "Kuro Twin", "official")]))


def claims_of(path, key):
    db = sqlite3.connect(path)
    try:
        return sorted(db.execute("SELECT field, value, source_url FROM claim WHERE entity='work' AND entity_id=?", (_id("w_", key),)))
    finally:
        db.close()
def with_work_claims(path, rows):
    db = sqlite3.connect(path)
    for key, field, value, url in rows:
        db.execute("INSERT INTO claim(entity,entity_id,field,value,source,source_url,licence,retrieved_at,via) "
                   "VALUES('work',?,?,?,'wikipedia',?,'facts_only','x','')", (_id("w_", key), field, value, url))
    db.commit(); db.close()
    return path

# ...and what its article knew and the survivor's did not goes with them, source as it was: the French article named
# the author, the English one did not (Père et Fils / Chichi Kogusa, 2026-12-07: the French edition lost its author).
# A field both articles give stays the survivor's.
FR_URL, EN_URL = "https://fr.wikipedia.org/wiki/Kuro_Jumeau", "https://en.wikipedia.org/wiki/Kuro_Twin"
p = with_work_claims(twin_works("x-registry-claims"), [(JUK, "author", '["Lamp, P."]', FR_URL), (JUK, "magazine", "Mensuel Kuro", FR_URL),
                                                       (TWK, "magazine", "Monthly Kuro", EN_URL)])
m.run(p)
eq("X registry, one work under two ids: a fact only the retired work's article gave is the survivor's, with its source",
   (claims_of(p, JUK), claims_of(p, TWK)), ([], [("author", '["Lamp, P."]', FR_URL), ("magazine", "Monthly Kuro", EN_URL)]))
p = with_work_claims(twin_works("x-registry-bibliography-claims", french_title="Sei Ito",
                                french_lines=[("JP", "manga", "Sei Ito (Works)", vols(57, 6)), ("FR", "manga", "Sei Ito (Works)", vols(58, 6))]),
                     [(JUK, "author", '["Sei Ito"]', FR_URL)])
m.run(p)
eq("X registry, a bibliography emptied into the work: what its article says is no fact of that work",
   (state(p, rl(JUK, "JP", "Sei Ito (Works)"))[0], claims_of(p, TWK)), (False, []))

# a renamed fragment whose merge the carry replays is still a part of the work: its article's title ("Liste des
# chapitres de Autre Nom (1re partie)") is no title of the work its lines joined (review 2026-12-08: the own-line
# hand-over above took it for a second id of the work and made it an official French title)
p = fragment_catalogue("x-carry-titles", vols(40, 40), vols(40, 41), part=OTHER)
_before = titles_of(p, TK)
m.run(p, carry_with([[jp_o, jp_t, "duplicate", "X", OTHER]], rehomed=[[fr_o, w_t]]))
eq("X carry: a part's title is never handed over as the work's own",
   (state(p, jp_o)[0], work_of(p, fr_o), titles_of(p, FK), titles_of(p, TK)), (False, w_t, [], _before))

# a fragment's titles follow its lines (a one-language English article: the omnibus line keeps its English title)
GK, KK = "en:Kuro Gamble: Files", "en:Kuro Gamble"
p = catalogue("x-titles", [(GK, "Kuro Gamble: Files", [("JP", "manga", "Kuro Gamble: Files", vols(53, 5)),
                                                         ("EN", "manga", "Kuro Gamble: Files (Omnibus)", vols(54, 2))],
                            {"en": "Kuro Gamble: Files"}),
                           (KK, "Kuro Gamble", [("JP", "manga", "Kuro Gamble", vols(53, 5))],
                            {"en": "Kuro Gamble Files", "ja": "クロギャンブル"})])
m.run(p)
D = sqlite3.connect(p)
eq("X titles: the emptied fragment's title is an alias title of the work its lines joined",
   D.execute("SELECT language, kind FROM work_title WHERE work_id=? AND title='Kuro Gamble: Files'", (_id("w_", KK),)).fetchall(),
   [("en", "alias")])
D.close()

# next build: the carry already merged and re-homed the fragment, and its article gained a line -- that line
# follows (the rule plans on the state before the carry is applied)
p = catalogue("x-newline", [(FK, PART, [("JP", "manga", PART, vols(40, 40)), ("FR", "manga", PART, vols(41, 40)),
                                         ("FR", "manga", PART + " (Hors-série)", vols(43, 2))], {"fr": "Liste des chapitres de " + PART}),
                            (TK, "Kuro Files", [("JP", "manga", "Kuro Files", vols(40, 41))], TARGET_TITLES)])
m.run(p, carry_with([[jp_f, jp_t, "duplicate", "X", PART]], rehomed=[[fr_f, w_t]]))
eq("X carry + a new line in the fragment: the new line re-homes too, the fragment work is gone",
   (work_of(p, rl(FK, "FR", PART + " (Hors-série)")), work_of(p, fr_f), meta_of(p, "roundc:rehomed") and len(meta_of(p, "roundc:rehomed"))),
   (w_t, w_t, 2))
# a carried X merge the volumes now refuse: the fragment's carried re-home does not apply either (no split)
p = fragment_catalogue("x-split", vols(44, 40), vols(40, 41))
m.run(p, carry_with([[jp_f, jp_t, "duplicate", "X", PART]], rehomed=[[fr_f, w_t]]))
eq("X carry-conflict: the fragment stays whole (its re-home is not applied)",
   (state(p, jp_f)[0], work_of(p, fr_f), [d[3] for d in meta_of(p, "roundc:merged") if d[2] == "X"]),
   (True, w_f, ["carry-conflict"]))

# a work's own "(Partie 2)" line renumbered from 1, no ISBNs, beside its base line: kind T extends only
QK = "fr:Kuro Quest"
undated = lambda a, b: [(str(i), None, None) for i in range(a, b)]
p = catalogue("partie-dup", [(QK, "Kuro Quest", [("JP", "manga", "Kuro Quest", undated(1, 11)),
                                                 ("JP", "manga", "Kuro Quest (Partie 2)", undated(1, 4))])])
m.run(p)
eq("partie: a renumbered part is not a duplicate of its base (kind T extends only), it stays",
   (state(p, rl(QK, "JP", "Kuro Quest (Partie 2)"))[0], [d[3] for d in meta_of(p, "roundc:merged")]), (True, ["kept"]))

# the 12-06 release folded JP "Kuro Files (Side Story Remix)" into the JP section "Kuro Files (Side Story)" (kind
# D); kind X must not take that section to the spin-off's work first, or the carried merge cannot replay
remix = rl(PK, "JP", "Kuro Files (Side Story Remix)")
p = catalogue("x-carried-pair", [(PK, "Kuro Files", [("JP", "manga", "Kuro Files", vols(50, 30)),
                                                     ("JP", "manga", "Kuro Files (Side Story)", vols(51, 6)),
                                                     ("JP", "manga", "Kuro Files (Side Story Remix)", vols(51, 6))],
                                  {"en": "Kuro Files", "ja": "クロ"}),
                                 (SK, "Kuro Files: Side Story", [("JP", "manga", "Kuro Files: Side Story", vols(51, 6))],
                                  {"en": "Kuro Files: Side Story", "ja": "クロ外伝"})])
m.run(p, carry_with([[remix, p_jp, "duplicate", "D", "Kuro Files (Side Story Remix)"]]))
eq("X keep: the carried D merge still applies, the section stays in its work",
   ([d[:4] for d in meta_of(p, "roundc:merged") if d[0] == remix], work_of(p, p_jp)),
   ([[remix, p_jp, "D", "duplicate"]], _id("w_", PK)))

print("FAILED: %d" % len(FAILS) if FAILS else "all passed"); sys.exit(1 if FAILS else 0)
