"""Unit tests for tier0/carried_ids.py (stage 7b redirects). Run: python3 tier0/test_carried_ids.py

No network, no build/: every catalogue is built from schema/schema.sql with schema/load.py (the
loader the corpus stage uses, so ids hash exactly as in a real build), exported with
export/to_mangarr.py into a carried artifact, rebuilt with the change under test, redirected,
exported again against the carry, and checked with export/test_artifact.py's run_ids.
"""
import os, sqlite3, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for d in (HERE, os.path.join(ROOT, "schema"), os.path.join(ROOT, "export"), os.path.join(ROOT, "tier2")):
    sys.path.insert(0, d)
import carried_ids as K
import corrections as corr
from load import load, _id
from to_mangarr import export
import test_artifact as TA

FAILS = []
os.environ.pop("OPENTOME_COLD_START", None)      # the export reads it; a CI cold-start run must not skew these
TMP = tempfile.mkdtemp(prefix="opentome-carried-")
corr.DIR = tempfile.mkdtemp(prefix="opentome-nocorr-")          # no corrections in play


def eq(label, got, want):
    ok = got == want
    print(("  ok   " if ok else "  FAIL ") + label + ("" if ok else f"  got={got!r} want={want!r}"))
    if not ok:
        FAILS.append(label)


def catalogue(name, works):
    """works: [(work_key, title, [(market, medium, line, [(number, isbn, date)])])] -> db path."""
    path = os.path.join(TMP, name + ".db")
    db = sqlite3.connect(path)
    db.executescript(open(os.path.join(ROOT, "schema", "schema.sql"), encoding="utf8").read())
    for key, title, lines, *more in works:
        recs = [{"volume": n, "line": line, "medium": med,
                 "markets": {"original": {"market": market, "isbn13": isbn, "date": date,
                                          "date_precision": "day" if date else None}}}
                for market, med, line, vols in lines for n, isbn, date in vols]
        load(db, title, recs, work_key=key, titles=more[0] if more else None)
    db.commit()
    db.close()
    return path


def artifact(db_path, carry=None):
    out = db_path.replace(".db", ".sqlite")
    export(db_path, out, carry)
    return out


def rl(key, market, line, medium="manga"):
    return _id("rl_", _id("w_", key), medium, market, line)


def vols(prefix, n, first=1, date=True):
    return [(str(i), "97840%08d" % (prefix * 1000 + i), "2010-01-%02d" % i if date else None)
            for i in range(first, first + n)]


def ids_ok(art, carry):
    TA.FAILS[:] = []
    TA.run_ids(art, carry)
    return list(TA.FAILS)


# ---- a re-key: the line name that feeds the id changed (the Kindaichi shape) ---------------------
K1 = "fr:Liste des chapitres des Enquêtes (1re partie)"
before = catalogue("rekey1", [(K1, "s Enquêtes (1re partie)", [
    ("JP", "manga", "s Enquêtes (1re partie) (FILE)", vols(1, 3)),
    ("FR", "manga", "s Enquêtes (1re partie) (FILE)", vols(2, 2))])])
carry = artifact(before)
after = catalogue("rekey2", [(K1, "Les Enquêtes (1re partie)", [
    ("JP", "manga", "Les Enquêtes (1re partie) (FILE)", vols(1, 3)),
    ("FR", "manga", "Les Enquêtes (1re partie) (FILE)", vols(2, 2))])])
db = sqlite3.connect(after)
rep = K.redirects(db, carry, excluded=set())
old_jp, new_jp = rl(K1, "JP", "s Enquêtes (1re partie) (FILE)"), rl(K1, "JP", "Les Enquêtes (1re partie) (FILE)")
eq("re-key: the old JP line redirects to the re-keyed one (correction)",
   db.execute("SELECT new_id, entity, reason FROM id_redirect WHERE old_id=?", (old_jp,)).fetchone(),
   (new_jp, "release_line", "correction"))
eq("re-key: every volume follows by number",
   db.execute("SELECT new_id FROM id_redirect WHERE old_id=?", (_id("v_", old_jp, "2"),)).fetchone(),
   (_id("v_", new_jp, "2"),))
eq("re-key: 2 lines + 5 volumes, no orphan, the work untouched",
   (dict(rep["rows"]), rep["orphans"]),
   ({("release_line", "correction"): 2, ("volume", "correction"): 5}, []))
art = artifact(after, carry)
A, C = sqlite3.connect(art), sqlite3.connect(carry)
old_int = C.execute("SELECT gcd_series_id FROM series WHERE tome_id=?", (old_jp,)).fetchone()[0]
eq("re-key: the re-keyed line keeps the integer a consumer stored",
   A.execute("SELECT gcd_series_id FROM series WHERE tome_id=?", (new_jp,)).fetchone()[0], old_int)
eq("re-key: the artifact's id_redirect carries the old line id",
   A.execute("SELECT new_tome_id, new_series_id FROM id_redirect WHERE old_tome_id=?", (old_jp,)).fetchone(),
   (new_jp, old_int))
eq("re-key: the carried-id gate passes", ids_ok(art, carry), [])
db.close()

# ---- a rerun redirects nothing new; the carried rows are re-read (chains collapse) -----------------
carry2 = art
again = catalogue("rekey3", [(K1, "Les Enquêtes (1re partie)", [
    ("JP", "manga", "Les Enquêtes (1re partie) (FILE)", vols(1, 3)),
    ("FR", "manga", "Les Enquêtes (1re partie) (FILE)", vols(2, 2))])])
db = sqlite3.connect(again)
rep = K.redirects(db, carry2, excluded=set())
eq("next build: nothing lost, nothing written, the 7 carried rows re-read",
   (sum(rep["rows"].values()), rep["carried_rows"], rep["orphans"]), (0, 7, []))
art3 = artifact(again, carry2)
eq("next build: the redirects are still in the artifact",
   sqlite3.connect(art3).execute("SELECT COUNT(*) FROM id_redirect").fetchone()[0], 7)
eq("next build: the gate passes against the re-keyed carry", ids_ok(art3, carry2), [])
TA.FAILS[:] = []
buf = __import__("io").StringIO()
with __import__("contextlib").redirect_stdout(buf):
    TA.run_ids(art3, carry2)
eq("next build: the carry's own redirects are not counted as moved again (the cap is per build)",
   "moved 0 of" in buf.getvalue(), True)
lost_rows = os.path.join(TMP, "rekey3-lost.sqlite")
__import__("shutil").copy(art3, lost_rows)
L = sqlite3.connect(lost_rows)
L.execute("DELETE FROM id_redirect WHERE entity='volume'")
L.commit()
L.close()
eq("next build: an artifact that drops the carry's redirect rows fails the gate",
   ids_ok(lost_rows, carry2), ["carried ids (every market: works, lines, volumes) neither present nor redirected"])
db.close()

# chain: a line of the re-keyed carry is re-keyed again -> the oldest id reaches the newest line
chain = catalogue("rekey4", [(K1, "Les Enquêtes (1re partie)", [
    ("JP", "manga", "Les Enquêtes (1re partie) - FILE", vols(1, 3)),
    ("FR", "manga", "Les Enquêtes (1re partie) (FILE)", vols(2, 2))])])
db = sqlite3.connect(chain)
K.redirects(db, carry2, excluded=set())
art4 = artifact(chain, carry2)
eq("chain: the first id resolves to the newest line in the artifact",
   sqlite3.connect(art4).execute("SELECT new_tome_id FROM id_redirect WHERE old_tome_id=?", (old_jp,)).fetchone(),
   (rl(K1, "JP", "Les Enquêtes (1re partie) - FILE"),))
eq("chain: the gate passes", ids_ok(art4, carry2), [])
db.close()

# ---- review I1 (repro2): a re-key reverted -- "s X" -> "Les X" -> "s X" -- makes no cycle -------
def cycles(pairs):
    d, n = dict(pairs), 0
    for start in d:
        seen, i = set(), start
        while i in d and i not in seen:
            seen.add(i)
            i = d[i]
        n += i in seen
    return n


KR = "fr:X"
c1 = artifact(catalogue("rev1", [(KR, "s X", [("JP", "manga", "s X (FILE)", vols(13, 3))])]))
p2 = catalogue("rev2", [(KR, "Les X", [("JP", "manga", "Les X (FILE)", vols(13, 3))])])
db = sqlite3.connect(p2); K.redirects(db, c1, excluded=set()); db.close()
c2 = artifact(p2, c1)
p3 = catalogue("rev3", [(KR, "s X", [("JP", "manga", "s X (FILE)", vols(13, 3))])])
db = sqlite3.connect(p3)
rep = K.redirects(db, c2, excluded=set())
X, Y = rl(KR, "JP", "s X (FILE)"), rl(KR, "JP", "Les X (FILE)")
eq("revert: the stale carried rows (their old ids are live again) are dropped and reported",
   (sorted(rep["stale"]), rep["orphans"]), (sorted([X] + [_id("v_", X, str(n)) for n in (1, 2, 3)]), []))
eq("revert: the catalogue's redirects are Les X -> s X only, no cycle",
   (db.execute("SELECT new_id FROM id_redirect WHERE old_id=?", (Y,)).fetchone(),
    cycles(db.execute("SELECT old_id, new_id FROM id_redirect"))), ((X,), 0))
db.close()
a3 = artifact(p3, c2)
A3 = sqlite3.connect(a3)
eq("revert: the artifact has 0 cycles and the reverted line is back on its first integer",
   (cycles(A3.execute("SELECT old_tome_id, new_tome_id FROM id_redirect")),
    A3.execute("SELECT gcd_series_id FROM series WHERE tome_id=?", (X,)).fetchone()[0]),
   (0, sqlite3.connect(c1).execute("SELECT gcd_series_id FROM series WHERE tome_id=?", (X,)).fetchone()[0]))
eq("revert: the gate passes", ids_ok(a3, c2), [])

# stale X -> Y next to Z -> X: X is live again, so Z stops at X (not X's stale successor)
Z = rl(KR, "JP", "X (FILE) old")
c4 = os.path.join(TMP, "stale-carry.sqlite")
__import__("shutil").copy(c2, c4)
S4 = sqlite3.connect(c4)
S4.execute("DELETE FROM id_redirect")
S4.execute("INSERT INTO id_redirect VALUES(?,?,'release_line','correction',NULL,NULL)", (X, Y))
S4.execute("INSERT INTO id_redirect VALUES(?,?,'release_line','correction',NULL,NULL)", (Z, X))
S4.commit(); S4.close()
p5 = catalogue("rev5", [(KR, "s X", [("JP", "manga", "s X (FILE)", vols(13, 3)), ("JP", "manga", "Les X (FILE)", vols(14, 2))])])
db = sqlite3.connect(p5)
rep = K.redirects(db, c4, excluded=set())
eq("stale X -> Y dropped; Z -> X kept", (rep["stale"], db.execute("SELECT new_id FROM id_redirect WHERE old_id=?", (Z,)).fetchone()),
   ([X], (X,)))
db.close()
a5 = artifact(p5, c4)
eq("... and the artifact sends Z to X", sqlite3.connect(a5).execute(
    "SELECT new_tome_id FROM id_redirect WHERE old_tome_id=?", (Z,)).fetchone(), (X,))
# the exporter alone (a catalogue that still holds the stale row): Z stops at the live X
db = sqlite3.connect(p5)
db.execute("INSERT OR REPLACE INTO id_redirect VALUES(?,?,'release_line','correction','x')", (X, Y))
db.commit(); db.close()
a6 = artifact(p5, c4)
eq("exporter: a stale row is never exported and Z stops at the live X",
   sqlite3.connect(a6).execute("""SELECT old_tome_id, new_tome_id FROM id_redirect WHERE entity='release_line'
                                   ORDER BY 1""").fetchall(), [(Z, X)])

# ---- a merged work: its lines re-key under the survivor; the work id is redirected ---------------
WA, WB = "en:Drops of God", "fr:Liste des chapitres des Gouttes de Dieu"
jp = vols(3, 4)
before = catalogue("merge1", [
    (WA, "Drops of God", [("JP", "manga", "Drops of God", jp), ("EN", "manga", "Drops of God", vols(4, 4))]),
    (WB, "s Gouttes de Dieu", [("JP", "manga", "Les Gouttes de Dieu", jp),
                               ("FR", "manga", "Les Gouttes de Dieu", vols(5, 4))])])
carry = artifact(before)
after = catalogue("merge2", [
    (WA, "Drops of God", [("JP", "manga", "Drops of God", jp), ("EN", "manga", "Drops of God", vols(4, 4))]),
    (WA, "Drops of God", [("JP", "manga", "Drops of God (Les Gouttes de Dieu)", jp),
                          ("FR", "manga", "Drops of God (Les Gouttes de Dieu)", vols(5, 4))])])
db = sqlite3.connect(after)
rep = K.redirects(db, carry, excluded=set())
eq("merged work: the absorbed work redirects to the survivor (duplicate_merge)",
   db.execute("SELECT new_id, reason FROM id_redirect WHERE old_id=?", (_id("w_", WB),)).fetchone(),
   (_id("w_", WA), "duplicate_merge"))
# review I2 + N1: the absorbed JP line's ISBNs sit in two lines now -- the survivor's published
# JP line and the re-keyed copy. Without 4c that is a tie; exactly one of the two is new in this
# build, so the copy wins (N1) -- deterministic, never by dict order.
JP_OLD = rl(WB, "JP", "Les Gouttes de Dieu")
eq("merged work, no 4c: the tie goes to the one NEW candidate (the re-keyed copy), nothing ambiguous",
   (db.execute("SELECT new_id, reason FROM id_redirect WHERE old_id=?", (JP_OLD,)).fetchone(), rep["ambiguous"]),
   ((rl(WA, "JP", "Drops of God (Les Gouttes de Dieu)"), "correction"), []))
db.close()
# with 4c first -- the pipeline's order -- the copy merges into the published line and 7b resolves
after = catalogue("merge3", [
    (WA, "Drops of God", [("JP", "manga", "Drops of God", jp), ("EN", "manga", "Drops of God", vols(4, 4))]),
    (WA, "Drops of God", [("JP", "manga", "Drops of God (Les Gouttes de Dieu)", jp),
                          ("FR", "manga", "Drops of God (Les Gouttes de Dieu)", vols(5, 4))])])
db = sqlite3.connect(after)
K.merge_absorbed(db, carry)
rep = K.redirects(db, carry, excluded=set())
eq("merged work, 4c then 7b: the JP line goes to the survivor's published line, nothing ambiguous",
   (db.execute("SELECT new_id, reason FROM id_redirect WHERE old_id=?", (JP_OLD,)).fetchone(), rep["ambiguous"]),
   ((rl(WA, "JP", "Drops of God"), "duplicate_merge"), []))
db.close()
art = artifact(after, carry)
eq("merged work: the work redirect reaches the artifact (works count as present)",
   sqlite3.connect(art).execute("SELECT new_tome_id, entity FROM id_redirect WHERE old_tome_id=?",
                                (_id("w_", WB),)).fetchone(), (_id("w_", WA), "work"))
eq("merged work: the gate passes", ids_ok(art, carry), [])
db.close()

# ---- review I4: in an absorbing work, a plain re-key of the survivor's own line stays a re-key ----
# WA absorbs WB (WB's JP line merges as before). WA also publishes two EN editions sharing 2 of 3
# ISBNs ("DoG" and "DoG (Paperback)"); this build renames the paperback. The renamed line matches
# the published "DoG" -- but no line of WB, so it is not a duplicate the merge brought in.
def i4(name, paper):
    en_a = [("1", "9781970000011", "2019-01-01"), ("2", "9781970000028", "2019-02-01"), ("3", "9781970000097", "2019-03-01")]
    en_b = [("1", "9781970000011", "2019-01-01"), ("2", "9781970000028", "2019-02-01"), ("3", "9781970000035", "2019-03-01")]
    merged = paper != "DoG (Paperback)"
    return catalogue(name, [
        (WA, "Drops of God", [("JP", "manga", "Drops of God", jp), ("EN", "manga", "DoG", en_a), ("EN", "manga", paper, en_b)]),
        (WA if merged else WB, "Drops of God" if merged else "s Gouttes de Dieu",
         [("JP", "manga", "Drops of God (Les Gouttes de Dieu)" if merged else "Les Gouttes de Dieu", jp)])])


carry_i4 = artifact(i4("i4a", "DoG (Paperback)"))
db = sqlite3.connect(i4("i4b", "DoG (Softcover)"))
done = K.merge_absorbed(db, carry_i4)
eq("I4: only the absorbed work's JP line merges; the renamed paperback is not merged into its twin",
   [(d[2], d[3]) for d in done], [(rl(WA, "JP", "Drops of God (Les Gouttes de Dieu)"), rl(WA, "JP", "Drops of God"))])
rep = K.redirects(db, carry_i4, excluded=set())
eq("I4: the paperback is a re-key -- redirected to its renamed line (correction), not merged",
   db.execute("SELECT new_id, reason FROM id_redirect WHERE old_id=?", (rl(WA, "EN", "DoG (Paperback)"),)).fetchone(),
   (rl(WA, "EN", "DoG (Softcover)"), "correction"))
eq("I4: both EN lines are still there", db.execute("SELECT COUNT(*) FROM release_line WHERE market='EN'").fetchone()[0], 2)
db.close()

# ---- 7b sees what the export writes: a volumes_special row (non-integer number) is not present ----
WS = "en:Special"
sp1 = artifact(catalogue("sp1", [(WS, "Special", [("JP", "manga", "Special (Old)",
                                                  [("1", "9784000000501", None), ("2", "9784000000502", None),
                                                   ("3", "9784000000503", None)])])]))
sp2 = catalogue("sp2", [(WS, "Special", [("JP", "manga", "Special (New)",
                                          [("1", "9784000000501", None), ("2", "9784000000502", None),
                                           ("2.5", "9784000000503", None)])])])
db = sqlite3.connect(sp2)
K.redirects(db, sp1, excluded=set())
eq("a volume whose ISBN now sits only on a special ('2.5') retires to the line, never to the special",
   db.execute("SELECT new_id, reason FROM id_redirect WHERE old_id=?", (_id("v_", rl(WS, "JP", "Special (Old)"), "3"),)).fetchone(),
   (rl(WS, "JP", "Special (New)"), "retired"))
db.close()
eq("... and the gate passes (a special target would have been dropped at export)", ids_ok(artifact(sp2, sp1), sp1), [])

# ---- a DERIVED origin pin that disagrees with the origin market warns; a correction's raises ------
WP = "en:Pinned"
pin_db = catalogue("pin", [(WP, "Pinned", [("JP", "manga", "Pinned", vols(18, 2)), ("EN", "manga", "Pinned", vols(19, 2)),
                                           ("FR", "manga", "Pinned (fr)", vols(20, 2))])])
db = sqlite3.connect(pin_db)
db.execute("""INSERT INTO claim VALUES('release_line',?,'origin_line',?,'opentome',NULL,'open','x','')""",
           (rl(WP, "FR", "Pinned (fr)"), rl(WP, "EN", "Pinned")))
db.commit(); db.close()
pin_art = artifact(pin_db)
P_ = sqlite3.connect(pin_art)
eq("derived pin at a non-origin line: ignored (warned), the FR line's origin is the JP main line",
   P_.execute("SELECT orig_series_id FROM series WHERE tome_id=?", (rl(WP, "FR", "Pinned (fr)"),)).fetchone()[0],
   P_.execute("SELECT gcd_series_id FROM series WHERE tome_id=?", (rl(WP, "JP", "Pinned"),)).fetchone()[0])
P_.close()
db = sqlite3.connect(pin_db)
db.execute("UPDATE claim SET source='correction' WHERE field='origin_line'")
db.commit(); db.close()
try:
    artifact(pin_db)
    raised = False
except ValueError:
    raised = True
eq("... the same pin from a correction still raises", raised, True)

# ---- review N1 (repro4): a re-key beside a published same-edition twin is a re-key, not a tie ----
# 456 of the catalogue's 496 same-edition pairs nest ("Jo" holds every ISBN of "Jo (Bunko)"), so a
# renamed Bunko line ties with "Jo" on every vote; the renamed line is the one new candidate.
WJ = "en:Jo"
jo = vols(21, 3)
jo4 = jo + [("4", "9784099999999", "2010-02-01")]
cj = artifact(catalogue("jo1", [(WJ, "Jo", [("JP", "manga", "Jo", jo4), ("JP", "manga", "Jo (Bunko)", jo)])]))
db = sqlite3.connect(catalogue("jo2", [(WJ, "Jo", [("JP", "manga", "Jo", jo4), ("JP", "manga", "Jo (Bunkoban)", jo)])]))
rep = K.redirects(db, cj, excluded=set())
eq("N1: renaming the Bunko line redirects it to 'Jo (Bunkoban)' (correction), no orphans, nothing ambiguous",
   (db.execute("SELECT new_id, reason FROM id_redirect WHERE old_id=?", (rl(WJ, "JP", "Jo (Bunko)"),)).fetchone(),
    rep["orphans"], rep["ambiguous"]), ((rl(WJ, "JP", "Jo (Bunkoban)"), "correction"), [], []))
eq("N1: its volumes follow by ISBN to the renamed line",
   db.execute("SELECT new_id FROM id_redirect WHERE old_id=?", (_id("v_", rl(WJ, "JP", "Jo (Bunko)"), "2"),)).fetchone(),
   (_id("v_", rl(WJ, "JP", "Jo (Bunkoban)"), "2"),))
db.close()
# a genuine tie: the lost line's ISBNs sit in two PUBLISHED lines, neither new -> still ambiguous
cj3 = artifact(catalogue("jo3", [(WJ, "Jo", [("JP", "manga", "Jo", jo4), ("JP", "manga", "Jo (Bunko)", jo),
                                             ("JP", "manga", "Jo (Aizoban)", jo)])]))
db = sqlite3.connect(catalogue("jo4", [(WJ, "Jo", [("JP", "manga", "Jo", jo4), ("JP", "manga", "Jo (Bunko)", jo)])]))
rep = K.redirects(db, cj3, excluded=set())
eq("N1: two carried candidates tied -> still reported ambiguous (an orphan)",
   (rl(WJ, "JP", "Jo (Aizoban)") in rep["ambiguous"], rl(WJ, "JP", "Jo (Aizoban)") in rep["orphans"]), (True, True))
db.close()

# ---- review I2 (repro3): a tie between two works / lines is reported, whatever the hash seed ------
TIE = """
import os, sys, sqlite3
sys.path[:0] = [%r, %r, %r, %r]
import carried_ids as K
db = sqlite3.connect(%r)
print(sorted(K.absorbing_works(db, K.read_carry(%r)).items()))
rep = K.redirects(db, %r, excluded=set())
print(rep["ambiguous"], rep["orphans"], sorted(rep["written"]))
"""
t1 = artifact(catalogue("tie1", [("en:Old", "Old", [("JP", "manga", "Old", vols(15, 3))]),
                                 ("en:B", "B", [("JP", "manga", "B", vols(16, 2))]),
                                 ("en:C", "C", [("JP", "manga", "C", vols(17, 2))])]))
t2 = catalogue("tie2", [("en:B", "B", [("JP", "manga", "B", vols(16, 2)), ("JP", "manga", "B2", vols(15, 3))]),
                        ("en:C", "C", [("JP", "manga", "C", vols(17, 2)), ("JP", "manga", "C2", vols(15, 3))])])
outs = []
for seed in ("1", "2", "3"):
    work = os.path.join(TMP, "tie2-%s.db" % seed)
    __import__("shutil").copy(t2, work)
    code = TIE % (HERE, os.path.join(ROOT, "schema"), os.path.join(ROOT, "tier2"), os.path.join(ROOT, "export"),
                  work, t1, t1)
    outs.append(subprocess.run([sys.executable, "-c", code], env=dict(os.environ, PYTHONHASHSEED=seed),
                               capture_output=True, text=True).stdout)
eq("tie: identical output under PYTHONHASHSEED 1, 2 and 3", len(set(outs)) == 1 and bool(outs[0]), True)
eq("tie: no absorbing work, the old work and its line reported ambiguous, nothing written",
   outs[0].splitlines()[:1] + [str(("w_" in outs[0].splitlines()[1], rl("en:Old", "JP", "Old") in outs[0].splitlines()[1]))],
   ["[]", "(True, True)"])
eq("tie: no redirect row was guessed", outs[0].splitlines()[1].endswith("[]"), True)

# ---- shared ISBNs: the successor is looked for in the line's own work first ----------------------
WK, WO = "en:Kindaichi", "fr:Liste des chapitres des Enquêtes (2e partie)"
shared = vols(6, 3)
before = catalogue("shared1", [(WK, "Kindaichi", [("JP", "manga", "Kindaichi R", shared)]),
                               (WO, "s Enquêtes (2e partie)", [("JP", "manga", "s Enquêtes (2e partie) (R)", shared)])])
carry = artifact(before)
after = catalogue("shared2", [(WK, "Kindaichi", [("JP", "manga", "Kindaichi R", shared)]),
                              (WO, "Les Enquêtes (2e partie)", [("JP", "manga", "Les Enquêtes (2e partie) (R)", shared)])])
db = sqlite3.connect(after)
K.redirects(db, carry, excluded=set())
eq("shared ISBNs: the re-keyed line of the same work wins over another work's line",
   db.execute("SELECT new_id FROM id_redirect WHERE old_id=?", (rl(WO, "JP", "s Enquêtes (2e partie) (R)"),)).fetchone(),
   (rl(WO, "JP", "Les Enquêtes (2e partie) (R)"),))
db.close()

# ---- no ISBNs: a line follows its dated volumes; a vanished volume retires to its line --------------
WN = "en:Undated"
before = catalogue("sig1", [(WN, "Undated", [("JP", "manga", "Undated (Old name)",
                                               [("1", None, "2001-01-01"), ("2", None, "2001-02-01"), ("3", None, "2001-03-01")])])])
carry = artifact(before)
after = catalogue("sig2", [(WN, "Undated", [("JP", "manga", "Undated (New name)",
                                              [("1", None, "2001-01-01"), ("2", None, "2001-02-01")])])])
db = sqlite3.connect(after)
rep = K.redirects(db, carry, excluded=set())
new_line = rl(WN, "JP", "Undated (New name)")
eq("no ISBNs: the line follows its dated volumes",
   db.execute("SELECT new_id, reason FROM id_redirect WHERE old_id=?", (rl(WN, "JP", "Undated (Old name)"),)).fetchone(),
   (new_line, "correction"))
eq("a volume number that is gone retires to the successor line",
   db.execute("SELECT new_id, reason FROM id_redirect WHERE old_id=?",
              (_id("v_", rl(WN, "JP", "Undated (Old name)"), "3"),)).fetchone(), (new_line, "retired"))
art = artifact(after, carry)
eq("no ISBNs: the gate passes (one retirement is within the cap)", ids_ok(art, carry), [])
db.close()

# a line with no evidence at all retires to its work's main line of the market
before = catalogue("ret1", [(WN, "Undated", [("JP", "manga", "Undated", vols(7, 3)),
                                             ("JP", "manga", "Undated (Arc)", [("1", None, None), ("2", None, None)])])])
carry = artifact(before)
after = catalogue("ret2", [(WN, "Undated", [("JP", "manga", "Undated", vols(7, 3))])])
db = sqlite3.connect(after)
K.redirects(db, carry, excluded=set())
eq("no successor line: retired to the work's main line of that market",
   db.execute("SELECT new_id, reason FROM id_redirect WHERE old_id=?", (rl(WN, "JP", "Undated (Arc)"),)).fetchone(),
   (rl(WN, "JP", "Undated"), "retired"))
# 2026-11-26: a line whose MARKET has no line left in the work (a German DNB line whose link the work's
# new author fact withdrew: "Rin!" by Kannagi / Honami was never Harold Sakuishi's "Rin") retires to the
# work's main line of another market -- the origin's -- rather than vanishing without a redirect
before = catalogue("ret5", [(WN, "Undated", [("JP", "manga", "Undated", vols(7, 3)),
                                             ("DE", "manga", "Undated!", [("1", "9783551000019", "2015-01-01"), ("2", "9783551000026", "2015-06-01")])])])
carry = artifact(before)
after3 = catalogue("ret6", [(WN, "Undated", [("JP", "manga", "Undated", vols(7, 3))])])
db3 = sqlite3.connect(after3)
K.redirects(db3, carry, excluded=set())
eq("no line left in its market: retired to the work's origin-market main line",
   db3.execute("SELECT new_id, reason FROM id_redirect WHERE old_id=?", (rl(WN, "DE", "Undated!"),)).fetchone(),
   (rl(WN, "JP", "Undated"), "retired"))
eq("... and its volumes retire to that line too",
   db3.execute("SELECT COUNT(*) FROM id_redirect WHERE new_id=? AND reason='retired' AND entity='volume'",
              (rl(WN, "JP", "Undated"),)).fetchone()[0], 2)
eq("... the gate passes", ids_ok(artifact(after3, carry), carry), [])
db3.close()
# the earlier case's catalogue and carry continue below
before = catalogue("ret1b", [(WN, "Undated", [("JP", "manga", "Undated", vols(7, 3)),
                                              ("JP", "manga", "Undated (Arc)", [("1", None, None), ("2", None, None)])])])
carry = artifact(before)
after = catalogue("ret2b", [(WN, "Undated", [("JP", "manga", "Undated", vols(7, 3))])])
db = sqlite3.connect(after)
K.redirects(db, carry, excluded=set())

# review C2 (repro1): the retired arc's vol 1 is NOT the main line's vol 1 -- another book
arc_vols = [db.execute("SELECT new_id, entity, reason FROM id_redirect WHERE old_id=?",
                       (_id("v_", rl(WN, "JP", "Undated (Arc)"), n),)).fetchone() for n in ("1", "2")]
eq("a retired line's volumes retire to the line, never to the main line's same-numbered books",
   arc_vols, [(rl(WN, "JP", "Undated"), "volume", "retired")] * 2)
db.close()
art_r = artifact(after, carry)
eq("... and the artifact carries them that way (reason retired, a line as target)",
   sqlite3.connect(art_r).execute("""SELECT new_tome_id, reason FROM id_redirect WHERE entity='volume'
                                     ORDER BY old_tome_id""").fetchall(), [(rl(WN, "JP", "Undated"), "retired")] * 2)
# a retired line (1 of 3 ISBNs elsewhere: no majority) -- its volume whose ISBN is found once in
# the market follows that ISBN
before = catalogue("ret3", [(WN, "Undated", [("JP", "manga", "Undated", vols(7, 3)),
                                             ("JP", "manga", "Undated (Arc)", [("1", "9784000000013", None), ("2", "9784000000020", None),
                                                                               ("3", "9784000000037", None)])]),
                            ("en:Other", "Other", [("JP", "manga", "Other", vols(12, 2))])])
carry = artifact(before)
after = catalogue("ret4", [(WN, "Undated", [("JP", "manga", "Undated", vols(7, 3))]),
                           ("en:Other", "Other", [("JP", "manga", "Other", vols(12, 2) + [("3", "9784000000013", None)])])])
db = sqlite3.connect(after)
K.redirects(db, carry, excluded=set())
eq("a retired line's volume with a unique ISBN in the market follows the ISBN",
   db.execute("SELECT new_id, reason FROM id_redirect WHERE old_id=?", (_id("v_", rl(WN, "JP", "Undated (Arc)"), "1"),)).fetchone(),
   (_id("v_", rl("en:Other", "JP", "Other"), "3"), "correction"))
eq("... a sibling whose ISBN is nowhere retires to the line",
   db.execute("SELECT new_id, reason FROM id_redirect WHERE old_id=?", (_id("v_", rl(WN, "JP", "Undated (Arc)"), "2"),)).fetchone(),
   (rl(WN, "JP", "Undated"), "retired"))
db.close()

# ---- 1c (2026-11-07): a retired volume id comes back on a same-named twin line -------------------
# One edition under two publisher names: "Sample Saga – 3rd Season" (vols 1, 4) and "Sample Saga - 3rd season"
# (vols 2, 3, 5). Vol 1 vanishes (retired to its line); a build later it is filed under the other name.
WT = "en:Twin"
L1, L2 = "Sample Saga – 3rd Season", "Sample Saga - 3rd season"
c0 = artifact(catalogue("twin0", [(WT, "Sample Saga", [("JP", "manga", L1, [("1", "9784000000013", None), ("4", "9784000000044", None)]),
                                                        ("JP", "manga", L2, [("2", "9784000000020", None), ("3", "9784000000037", None), ("5", "9784000000051", None)])])]))
mid = catalogue("twin1", [(WT, "Sample Saga", [("JP", "manga", L1, [("4", "9784000000044", None)]),
                                               ("JP", "manga", L2, [("2", "9784000000020", None), ("3", "9784000000037", None), ("5", "9784000000051", None)])])])
db = sqlite3.connect(mid)
K.redirects(db, c0, excluded=set())
old_v1 = _id("v_", rl(WT, "JP", L1), "1")
eq("the vanished volume retires to its line", db.execute("SELECT new_id, reason FROM id_redirect WHERE old_id=?", (old_v1,)).fetchone(),
   (rl(WT, "JP", L1), "retired"))
db.close()
c1 = artifact(mid, c0)
after = catalogue("twin2", [(WT, "Sample Saga", [("JP", "manga", L1, [("4", "9784000000044", None)]),
                                                 ("JP", "manga", L2, [("1", "9784000000013", None), ("2", "9784000000020", None), ("3", "9784000000037", None), ("5", "9784000000051", None)])])])
db = sqlite3.connect(after)
rep = K.redirects(db, c1, excluded=set())
eq("1c: the retired id is re-pointed to the twin's volume of its number (reason correction)",
   (db.execute("SELECT new_id, entity, reason FROM id_redirect WHERE old_id=?", (old_v1,)).fetchone(), rep["repointed"]),
   ((_id("v_", rl(WT, "JP", L2), "1"), "volume", "correction"), [old_v1]))
db.close()
art_t = artifact(after, c1)
eq("1c: the artifact resolves the old id to the present volume, and the gate passes",
   (sqlite3.connect(art_t).execute("SELECT new_tome_id, reason FROM id_redirect WHERE old_tome_id=?", (old_v1,)).fetchone(), ids_ok(art_t, c1)),
   ((_id("v_", rl(WT, "JP", L2), "1"), "correction"), []))
# not when the line holds the number again (the row is stale and dropped), not for another name, not for two twins
back = catalogue("twin3", [(WT, "Sample Saga", [("JP", "manga", L1, [("1", "9784000000013", None), ("4", "9784000000044", None)]),
                                                ("JP", "manga", L2, [("2", "9784000000020", None)])])])
db = sqlite3.connect(back)
rep = K.redirects(db, c1, excluded=set())
eq("1c: a volume back on its own line is the stale case, not a re-point", (db.execute("SELECT COUNT(*) FROM id_redirect WHERE old_id=?", (old_v1,)).fetchone()[0], rep["repointed"], old_v1 in rep["stale"]), (0, [], True))
db.close()
other = catalogue("twin4", [(WT, "Sample Saga", [("JP", "manga", L1, [("4", "9784000000044", None)]),
                                                 ("JP", "manga", "Sample Saga (Deluxe)", [("1", "9784000000013", None)]),
                                                 ("JP", "manga", L2, [("2", "9784000000020", None)])])])
db = sqlite3.connect(other)
rep = K.redirects(db, c1, excluded=set())
eq("1c: a line of another name is no twin: the row stays retired",
   (db.execute("SELECT new_id, reason FROM id_redirect WHERE old_id=?", (old_v1,)).fetchone(), rep["repointed"]), ((rl(WT, "JP", L1), "retired"), []))
db.close()
two = catalogue("twin5", [(WT, "Sample Saga", [("JP", "manga", L1, [("4", "9784000000044", None)]),
                                               ("JP", "manga", L2, [("1", "9784000000013", None), ("2", "9784000000020", None)]),
                                               ("JP", "manga", "Sample Saga: 3rd Season", [("1", "9784000000068", None)])])])
mid_b = catalogue("twin1b", [(WT, "Sample Saga", [("JP", "manga", L1, [("4", "9784000000044", None)]),
                                                  ("JP", "manga", L2, [("2", "9784000000020", None)]),
                                                  ("JP", "manga", "Sample Saga: 3rd Season", [("6", "9784000000068", None)])])])
db = sqlite3.connect(mid_b)
K.redirects(db, c0, excluded=set())
db.commit(); db.close()
c1b = artifact(mid_b, c0)
db = sqlite3.connect(two)
rep = K.redirects(db, c1b, excluded=set())
eq("1c: two twins holding the number: the row stays retired",
   (db.execute("SELECT new_id, reason FROM id_redirect WHERE old_id=?", (old_v1,)).fetchone(), rep["repointed"]), ((rl(WT, "JP", L1), "retired"), []))
db.close()

# ---- an excluded work is retired on purpose; any other vanished work is an orphan ----------------
WX, WG = "en:Excluded", "en:Gone"
before = catalogue("gone1", [(WN, "Undated", [("JP", "manga", "Undated", vols(8, 2))]),
                             (WX, "Excluded", [("EN", "manga", "Excluded", vols(9, 2))]),
                             (WG, "Gone", [("EN", "manga", "Gone", vols(10, 2))])])
carry = artifact(before)
after = catalogue("gone2", [(WN, "Undated", [("JP", "manga", "Undated", vols(8, 2))])])
db = sqlite3.connect(after)
rep = K.redirects(db, carry, excluded={_id("w_", WX)})
eq("excluded work: no rows, counted as retired on purpose", (rep["excluded"], sum(rep["rows"].values())), (3, 0))
eq("a work gone for no known reason: its work, line and volumes are orphans",
   sorted(rep["orphans"]), sorted([_id("w_", WG), rl(WG, "EN", "Gone"),
                                   _id("v_", rl(WG, "EN", "Gone"), "1"), _id("v_", rl(WG, "EN", "Gone"), "2")]))
db.close()

# ---- 4c: an absorbed work's duplicate lines merge into the survivor's published line --------------
def gouttes(name, merged):
    """WA 'Drops of God' (JP + EN, plus a pre-existing same-edition JP pair sharing 3 of 4 ISBNs with
    the main line, 2 of 4 with the French article's); WB the French
    article (JP + FR, FR volume 1 an omnibus pointing at its JP line, a JP arc under it). JP vol 3
    carries a different ISBN on each side (the English article's error); WB's JP line has a vol 5
    WA's lacks. merged: the French article loads into WA, as a fixed work_title makes it."""
    path = os.path.join(TMP, name + ".db")
    db = sqlite3.connect(path)
    db.executescript(open(os.path.join(ROOT, "schema", "schema.sql"), encoding="utf8").read())
    jp = [(str(i), "9784063724%03d" % i, "2005-0%d-2%d" % (i, i)) for i in range(1, 5)]
    wa = [{"volume": n, "line": "Drops of God", "medium": "manga",
           "markets": {"original": {"market": "JP", "isbn13": i if n != "3" else "9784063724002",
                                    "date": d, "date_precision": "day"}}} for n, i, d in jp]
    wa += [{"volume": n, "line": "Drops of God (Tankōbon)", "medium": "manga",
            "markets": {"original": {"market": "JP", "isbn13": {"3": "9784063724002", "4": "9784063724104"}.get(n, i),
                                     "date": d, "date_precision": "day"}}} for n, i, d in jp]
    wa += [{"volume": str(n), "line": "Drops of God", "medium": "manga",
            "markets": {"original": {"market": "EN", "isbn13": "978197%07d" % n, "date": "2019-01-0%d" % n,
                                     "date_precision": "day"}}} for n in (1, 2)]
    load(db, "Drops of God", wa, work_key=WA)
    line = "Drops of God (Les Gouttes de Dieu)" if merged else "Les Gouttes de Dieu"
    wb = [{"volume": n, "line": line, "medium": "manga",
           "markets": {"original": {"market": "JP", "isbn13": i, "date": d, "date_precision": "day"}}}
          for n, i, d in jp + [("5", "9784063724005", "2005-09-25")]]
    wb[0]["markets"]["licensed"] = {"market": "FR", "number": "1", "isbn13": "9782352940001",
                                    "date": "2008-01-01", "date_precision": "day", "contains": [1, 2]}
    wb += [{"volume": "1", "line": line + " (Arc)", "arc_of": line, "medium": "manga",
            "markets": {"original": {"market": "JP", "isbn13": "9784063729999", "date": "2012-01-01",
                                     "date_precision": "day"}}}]
    load(db, "Drops of God" if merged else "s Gouttes de Dieu", wb, work_key=WA if merged else WB)
    db.commit()
    db.close()
    return path


def dangling(db):
    rl = "(SELECT id FROM release_line)"
    v = "(SELECT id FROM volume)"
    return db.execute(f"""SELECT
        (SELECT COUNT(*) FROM volume WHERE release_line_id NOT IN {rl}) +
        (SELECT COUNT(*) FROM composition WHERE volume_id NOT IN {v}) +
        (SELECT COUNT(*) FROM composition WHERE ref_line_id IS NOT NULL AND ref_line_id NOT IN {rl}) +
        (SELECT COUNT(*) FROM release_line WHERE parent_id IS NOT NULL AND parent_id NOT IN {rl}) +
        (SELECT COUNT(*) FROM claim WHERE entity='release_line' AND entity_id NOT IN {rl}) +
        (SELECT COUNT(*) FROM claim WHERE entity='volume' AND entity_id NOT IN {v})""").fetchone()[0]


S_JP, S_TK = rl(WA, "JP", "Drops of God"), rl(WA, "JP", "Drops of God (Tankōbon)")
N_JP, OLD_JP = rl(WA, "JP", "Drops of God (Les Gouttes de Dieu)"), rl(WB, "JP", "Les Gouttes de Dieu")
carry = artifact(gouttes("g1", merged=False))
path = gouttes("g2", merged=True)
db = sqlite3.connect(path)
keep_rows = db.execute("SELECT * FROM volume WHERE release_line_id=? ORDER BY id", (S_JP,)).fetchall()
keep_claims = db.execute("""SELECT * FROM claim WHERE entity_id IN (SELECT id FROM volume WHERE release_line_id=?)
                            ORDER BY entity_id, field""", (S_JP,)).fetchall()
done = K.merge_absorbed(db, carry)
eq("merge: the re-keyed JP line folds into the survivor's published JP line (4 dropped, vol 5 moved)",
   done, [(_id("w_", WB), _id("w_", WA), N_JP, S_JP, 1, 4)])
eq("merge: the published line's own volumes are untouched",
   db.execute("SELECT * FROM volume WHERE release_line_id=? AND number<>'5' ORDER BY id", (S_JP,)).fetchall(), keep_rows)
eq("merge: ... and so are their claims",
   db.execute("""SELECT * FROM claim WHERE entity_id IN (SELECT id FROM volume WHERE release_line_id=? AND number<>'5')
                 ORDER BY entity_id, field""", (S_JP,)).fetchall(), keep_claims)
eq("merge: the volume it lacked moves over, re-keyed by number, with its claims",
   db.execute("SELECT COUNT(*) FROM claim WHERE entity_id=?", (_id("v_", S_JP, "5"),)).fetchone()[0], 2)
eq("merge: the omnibus composition and the arc's parent now point at the survivor",
   (db.execute("SELECT DISTINCT ref_line_id FROM composition WHERE ref_line_id IS NOT NULL").fetchall(),
    db.execute("SELECT parent_id FROM release_line WHERE parent_id IS NOT NULL").fetchall()), ([(S_JP,)], [(S_JP,)]))
eq("merge: no reference to the merged line or its volumes is left", dangling(db), 0)
N_FR = rl(WA, "FR", "Drops of God (Les Gouttes de Dieu)")
eq("merge: the FR line that paired with the merged JP line by name is pinned to the survivor",
   db.execute("SELECT value, source FROM claim WHERE entity_id=? AND field='origin_line'", (N_FR,)).fetchone(),
   (S_JP, "opentome"))
eq("merge: the pre-existing same-edition pair (both published) is left alone",
   db.execute("SELECT COUNT(*) FROM release_line WHERE id=?", (S_TK,)).fetchone()[0], 1)
rep = K.redirects(db, carry, excluded=set())
eq("merge: the old JP line redirects to the survivor (duplicate_merge)",
   db.execute("SELECT new_id, reason FROM id_redirect WHERE old_id=?", (OLD_JP,)).fetchone(), (S_JP, "duplicate_merge"))
eq("merge: its vol 3 follows by NUMBER (its ISBN is on the survivor's vol 3 only on one side)",
   db.execute("SELECT new_id FROM id_redirect WHERE old_id=?", (_id("v_", OLD_JP, "3"),)).fetchone(),
   (_id("v_", S_JP, "3"),))
eq("merge: its vol 5 follows to the moved volume",
   db.execute("SELECT new_id FROM id_redirect WHERE old_id=?", (_id("v_", OLD_JP, "5"),)).fetchone(),
   (_id("v_", S_JP, "5"),))
eq("merge: no orphan", rep["orphans"], [])
db.close()
art = artifact(path, carry)
A, C = sqlite3.connect(art), sqlite3.connect(carry)
s_int = C.execute("SELECT gcd_series_id FROM series WHERE tome_id=?", (S_JP,)).fetchone()[0]
o_int = C.execute("SELECT gcd_series_id FROM series WHERE tome_id=?", (OLD_JP,)).fetchone()[0]
eq("merge: the survivor keeps its integer; the merged line's integer resolves to it",
   (A.execute("SELECT gcd_series_id FROM series WHERE tome_id=?", (S_JP,)).fetchone()[0],
    A.execute("SELECT old_series_id, new_series_id FROM id_redirect WHERE old_tome_id=?", (OLD_JP,)).fetchone()),
   (s_int, (o_int, s_int)))
eq("merge: ... so the FR line's origin is the survivor, not whatever the name fallback finds",
   A.execute("SELECT orig_series_id FROM series WHERE tome_id=?", (N_FR,)).fetchone()[0], s_int)
eq("merge: the gate passes", ids_ok(art, carry), [])

# the next build: the French article comes back as a duplicate every time; the carried work
# redirect is what says the merge was made, so it merges again and no new id ships
path3 = gouttes("g3", merged=True)
db = sqlite3.connect(path3)
eq("next build: the artifact records the merge (meta.merged_lines)",
   sqlite3.connect(art).execute("SELECT value FROM meta WHERE key='merged_lines'").fetchone(),
   (__import__("json").dumps([[N_JP, S_JP]]),))
eq("next build: merged again by the recorded decision (the absorbed lines are gone from the carry)",
   [(d[2], d[3]) for d in K.merge_absorbed(db, art)], [(N_JP, S_JP)])
K.redirects(db, art, excluded=set())
db.close()
art3 = artifact(path3, art)
eq("next build: the same line ids as the build before",
   sorted(r[0] for r in sqlite3.connect(art3).execute("SELECT tome_id FROM series")),
   sorted(r[0] for r in A.execute("SELECT tome_id FROM series")))
eq("next build: the gate passes", ids_ok(art3, art), [])
# ... and if a later build stopped re-applying the recorded merge, the duplicate would ship
# again with nothing carried lost -- the gate names it
path_dup = gouttes("g5", merged=True)
dup_art = artifact(path_dup, art)        # no 4c, no 7b: the duplicate JP line is back
eq("gate: a recorded merged duplicate shipping again fails",
   "duplicate lines merged in an earlier build (carry meta.merged_lines) shipping again" in ids_ok(dup_art, art), True)

# scope: a new line that repeats a published line of a work that absorbed nothing stays a line
path4 = gouttes("g4", merged=False)
db = sqlite3.connect(path4)
load(db, "Drops of God", [{"volume": "1", "line": "Drops of God (Reprint)", "medium": "manga",
                           "markets": {"original": {"market": "JP", "isbn13": "9784063724001",
                                                    "date": "2005-01-21", "date_precision": "day"}}}], work_key=WA)
eq("scope: no absorbed work, no merge", K.merge_absorbed(db, carry), [])
db.close()

# ---- a work excluded.json reduces to its kept lines: what it loses is retired on purpose --------
WP = "en:Partly"
KEPT_LINE, LOST_LINE = "Partly: The Manga", "Partly (Volume 1)"
def partly(kept_name=KEPT_LINE):
    return [(WN, "Undated", [("JP", "manga", "Undated", vols(8, 2))]),
            (WP, "Partly", [("EN", "manga", kept_name, vols(11, 2)), ("EN", "manga", LOST_LINE, vols(12, 2))])]
def reduced(name, kept_name=KEPT_LINE):
    """This build after stage 5b: the article lists both lines as ever, the entry took the other one out."""
    path = catalogue(name, partly(kept_name))
    db = sqlite3.connect(path)
    corr.apply_exclusions(db, entries=[{"work": _id("w_", WP), "keep_lines": [rl(WP, "EN", kept_name)],
                                        "source_url": "https://example.test/comics", "checked": "2026-12-07"}], verbose=False)
    db.close()
    return path
p_carry = artifact(catalogue("part1", partly()))
kept = {_id("w_", WP): [rl(WP, "EN", KEPT_LINE)]}
p_after = reduced("part2")
db = sqlite3.connect(p_after)
rep = K.redirects(db, p_carry, excluded=set())
eq("kept lines: the line the entry removed and its volumes get no row and are no orphans",
   (rep["excluded"], sum(rep["rows"].values()), rep["orphans"]), (3, 0, []))
db.close()
db = sqlite3.connect(reduced("part3"))
rep = K.redirects(db, p_carry, excluded=set(), removed=set())
eq("... without the record of it the lost line is not passed over (retired to the work's main line)",
   (rep["excluded"], sorted(set(e for _, _, e, _ in rep["written"]))), (0, ["release_line", "volume"]))
db.close()
# the export hands the record on, and the gate reads it from the artifact
with open(os.path.join(corr.DIR, "excluded.json"), "w", encoding="utf8") as f:
    __import__("json").dump([{"work": _id("w_", WP), "keep_lines": kept[_id("w_", WP)],
                              "source_url": "https://example.test/comics", "checked": "2026-12-07"}], f)
try:
    art_part = artifact(p_after, p_carry)
    A = sqlite3.connect(art_part)
    eq("the export records the lines the entry removed (meta.excluded_removed_lines)",
       __import__("json").loads(A.execute("SELECT value FROM meta WHERE key='excluded_removed_lines'").fetchone()[0]),
       [rl(WP, "EN", LOST_LINE)])
    eq("contract: no line of the reduced work beyond its kept lines", TA.kept_line_strays(A, kept), [])
    eq("contract: a line that is not kept and still ships is named",
       TA.kept_line_strays(A, {_id("w_", WP): ["rl_other"]}), [rl(WP, "EN", KEPT_LINE)])
    A.close()
    eq("gate: the ids a reduced work lost are retired on purpose", ids_ok(art_part, p_carry), [])
finally:
    os.remove(os.path.join(corr.DIR, "excluded.json"))

# The article renames the kept heading: the line is under a new id and the entry has to follow it (corrections/
# README.md). The PUBLISHED line and its volumes are then no line the entry removed -- they are redirected like any
# renamed line's. (Review 2026-12-08: "every carried line of the work that is not kept" passed them over without a
# row, and the gate, reading the same rule, did not notice: the ids a consumer stored were gone.)
RENAMED = "Partly: The Manga (New Edition)"
old_kept, new_kept = rl(WP, "EN", KEPT_LINE), rl(WP, "EN", RENAMED)
p_ren = reduced("part4", kept_name=RENAMED)
db = sqlite3.connect(p_ren)
rep = K.redirects(db, p_carry, excluded=set())
eq("kept line renamed: its published id is redirected to the line under its new name, and its volumes with it",
   (sorted((o, n) for o, n, e, _ in rep["written"] if e == "release_line"),
    sum(1 for _, n, e, _ in rep["written"] if e == "volume" and n.startswith("v_")), rep["excluded"], rep["orphans"]),
   ([(old_kept, new_kept)], 2, 3, []))
db.close()
with open(os.path.join(corr.DIR, "excluded.json"), "w", encoding="utf8") as f:
    __import__("json").dump([{"work": _id("w_", WP), "keep_lines": [new_kept],
                              "source_url": "https://example.test/comics", "checked": "2026-12-08"}], f)
try:
    art_ren = artifact(p_ren, p_carry)
    eq("kept line renamed: the gate passes, on the redirects", ids_ok(art_ren, p_carry), [])
    A = sqlite3.connect(art_ren)
    eq("kept line renamed: the old line id resolves to the new line in the artifact",
       A.execute("SELECT new_tome_id FROM id_redirect WHERE old_tome_id=?", (old_kept,)).fetchone(), (new_kept,))
    A.close()
finally:
    os.remove(os.path.join(corr.DIR, "excluded.json"))

# ---- the gate (export/test_artifact.py run_ids), every market ------------------------------------
def tiny(name, series, volumes, redirects=(), excluded=(), removed=None):
    path = os.path.join(TMP, "gate-" + name + ".sqlite")
    A = sqlite3.connect(path)
    A.executescript("""CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE series (gcd_series_id INTEGER, tome_id TEXT, tome_work_id TEXT, language TEXT);
        CREATE TABLE volumes (gcd_series_id INTEGER, tome_id TEXT);
        CREATE TABLE id_redirect (old_tome_id TEXT, new_tome_id TEXT, reason TEXT);""")
    A.executemany("INSERT INTO series VALUES(?,?,?,?)", series)
    A.executemany("INSERT INTO volumes VALUES(?,?)", volumes)
    A.executemany("INSERT INTO id_redirect VALUES(?,?,?)", [tuple(r) + (None,) * (3 - len(r)) for r in redirects])
    A.execute("INSERT INTO meta VALUES('excluded_works', ?)", (__import__("json").dumps(list(excluded)),))
    if removed is not None:
        A.execute("INSERT INTO meta VALUES('excluded_removed_lines', ?)", (__import__("json").dumps(removed),))
    A.commit()
    return path


gate_carry = tiny("gc", [(1, "rl_fr", "w_a", "fr"), (2, "rl_ja", "w_a", "ja"), (3, "rl_x", "w_x", "en")],
                  [(1, "v_fr%03d" % i) for i in range(150)] + [(2, "v_ja1",), (3, "v_x1")])
keep = [(1, "rl_fr", "w_a", "fr"), (2, "rl_ja", "w_a", "ja")]
eq("gate: a French line id gone without a redirect fails (not only German ids count now)",
   ids_ok(tiny("g1", keep[1:], [(2, "v_ja1")]), gate_carry)[:1],
   ["carried ids (every market: works, lines, volumes) neither present nor redirected"])
eq("gate: a work id gone without a redirect fails",
   "carried ids (every market: works, lines, volumes) neither present nor redirected" in ids_ok(
       tiny("g2", [(1, "rl_fr", "w_b", "fr"), (2, "rl_ja", "w_b", "ja")], [(1, "v_fr%03d" % i) for i in range(150)]
            + [(2, "v_ja1")], redirects=[("rl_x", "rl_ja"), ("v_x1", "rl_ja")]), gate_carry), True)
eq("gate: an excluded work takes its line and volumes with it",
   ids_ok(tiny("g3", keep, [(1, "v_fr%03d" % i) for i in range(150)] + [(2, "v_ja1")], excluded=["w_x"]),
          gate_carry), [])
gate_part = tiny("gp", [(1, "rl_fr", "w_a", "fr"), (2, "rl_ja", "w_a", "ja"), (3, "rl_x", "w_x", "en"), (4, "rl_xm", "w_x", "en")],
                 [(1, "v_fr001"), (2, "v_ja1"), (3, "v_x1"), (4, "v_xm1")], redirects=[("rl_xold", "rl_x")])
keep_m = [(1, "rl_fr", "w_a", "fr"), (2, "rl_ja", "w_a", "ja"), (4, "rl_xm", "w_x", "en")]
eq("gate: a line a keep_lines entry removed, its volume and an id redirected to it go with it",
   ids_ok(tiny("gp1", keep_m, [(1, "v_fr001"), (2, "v_ja1"), (4, "v_xm1")], removed=["rl_x"]), gate_part), [])
eq("gate: ... not without the record",
   ids_ok(tiny("gp2", keep_m, [(1, "v_fr001"), (2, "v_ja1"), (4, "v_xm1")]), gate_part)[:1],
   ["carried ids (every market: works, lines, volumes) neither present nor redirected"])
eq("gate: ... and the kept line itself may not vanish",
   ids_ok(tiny("gp3", keep_m[:2], [(1, "v_fr001"), (2, "v_ja1")], removed=["rl_x"]), gate_part)[:1],
   ["carried ids (every market: works, lines, volumes) neither present nor redirected"])
eq("gate: ... nor come back under a new id without a redirect (the heading renamed, the entry moved to it)",
   ids_ok(tiny("gp4", keep_m[:2] + [(4, "rl_xm2", "w_x", "en")], [(1, "v_fr001"), (2, "v_ja1"), (4, "v_xm2")],
               removed=["rl_x"]), gate_part)[:1],
   ["carried ids (every market: works, lines, volumes) neither present nor redirected"])
eq("gate: ... with its redirects it passes",
   ids_ok(tiny("gp5", keep_m[:2] + [(4, "rl_xm2", "w_x", "en")], [(1, "v_fr001"), (2, "v_ja1"), (4, "v_xm2")],
               redirects=[("rl_xm", "rl_xm2"), ("v_xm1", "v_xm2")], removed=["rl_x"]), gate_part), [])
eq("gate: 150 French volumes retired to their line in one build fails the every-market cap",
   ids_ok(tiny("g4", keep, [(2, "v_ja1")], redirects=[("v_fr%03d" % i, "rl_fr") for i in range(150)],
               excluded=["w_x"]), gate_carry),
   ["more than %d carried volumes retired in one build (every market)" % TA.MAX_RETIRED_VOLUMES])
eq("gate: ... while 150 volumes redirected to volumes (a re-key) do not count as retired",
   ids_ok(tiny("g5", [(1, "rl_fr2", "w_a", "fr"), (2, "rl_ja", "w_a", "ja")],
               [(1, "v_fr2%03d" % i) for i in range(150)] + [(2, "v_ja1")],
               redirects=[("rl_fr", "rl_fr2")] + [("v_fr%03d" % i, "v_fr2%03d" % i) for i in range(150)],
               excluded=["w_x"]), gate_carry), [])

many = tiny("gm", [(i, "rl_m%03d" % i, "w_m", "ja") for i in range(1, 13)], [(i, "v_m%03d" % i) for i in range(1, 13)])
eq("gate: 11 of 12 carried lines retired to a main line (reason retired) fail the line cap",
   ids_ok(tiny("gm1", [(1, "rl_m001", "w_m", "ja")], [(1, "v_m001")],
               redirects=[("rl_m%03d" % i, "rl_m001", "retired") for i in range(2, 13)]
                         + [("v_m%03d" % i, "rl_m001", "retired") for i in range(2, 13)]), many),
   ["more than %d carried lines retired in one build (every market)" % TA.MAX_RETIRED_LINES,
    "carried series integers neither a series nor an id_redirect.old_series_id"])
big = tiny("gb", [(1, "rl_b", "w_b", "ja")], [(1, "v_b%04d" % i) for i in range(600)])
eq("gate: 600 volumes re-keyed in one build (all found a successor) fail the moved-ids cap",
   ids_ok(tiny("gb1", [(1, "rl_b", "w_b", "ja")], [(1, "v_c%04d" % i) for i in range(600)],
               redirects=[("v_b%04d" % i, "v_c%04d" % i, "correction") for i in range(600)]), big),
   ["more than %d carried ids moved (re-keyed or merged) in one build" % TA.MAX_MOVED_IDS])
eq("gate: a carried integer that is neither a series nor an old_series_id fails",
   "carried series integers neither a series nor an id_redirect.old_series_id" in ids_ok(
       tiny("g6", [(7, "rl_fr", "w_a", "fr"), (2, "rl_ja", "w_a", "ja")],
            [(7, "v_fr%03d" % i) for i in range(150)] + [(2, "v_ja1")], excluded=["w_x"]), gate_carry), True)

# ---- round C gates: merges excluded from the moved cap, re-ship, name collisions ------------------
import json as _json
def rcart(name, series, volumes=(), redirects=(), meta=None):
    """series: (int, tome_id, work, language, medium, name)"""
    path = os.path.join(TMP, "rc-" + name + ".sqlite")
    A = sqlite3.connect(path)
    A.executescript("""CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE series (gcd_series_id INTEGER, tome_id TEXT, tome_work_id TEXT, language TEXT, medium TEXT, name TEXT);
        CREATE TABLE volumes (gcd_series_id INTEGER, tome_id TEXT);
        CREATE TABLE id_redirect (old_tome_id TEXT, new_tome_id TEXT, reason TEXT, old_series_id INTEGER);""")
    A.executemany("INSERT INTO series VALUES(?,?,?,?,?,?)", series)
    A.executemany("INSERT INTO volumes VALUES(?,?)", volumes)
    A.executemany("INSERT INTO id_redirect VALUES(?,?,?,?)", redirects)
    for k, v in (meta or {}).items():
        A.execute("INSERT INTO meta VALUES(?,?)", (k, _json.dumps(v)))
    A.commit()
    return path

MAIN, TAILL = (1, "rl_main", "w_bb", "fr", "manga", "Black Butler"), (2, "rl_tail", "w_bb", "fr", "manga", "Black Butler 31+")
MV = "more than %d carried ids moved (re-keyed or merged) in one build" % TA.MAX_MOVED_IDS
rc_merge = {"round_c_merges": [["rl_tail", "rl_main", "extend", "T"]]}
# a small carry (the merge was recorded) and a big one (600 tail volumes) for the moved cap
small = [(1, "v_m%d" % i) for i in range(3)] + [(2, "v_t%d" % i) for i in range(3)]
big = [(1, "v_m%03d" % i) for i in range(30)] + [(2, "v_t%03d" % i) for i in range(600)]
sc_merged, sc_plain = rcart("sc1", [MAIN, TAILL], small, meta=rc_merge), rcart("sc0", [MAIN, TAILL], small)
bc_plain = rcart("bc0", [MAIN, TAILL], big)
rc_redir = [("rl_tail", "rl_main", "duplicate_merge", 2)] + [
    ("v_t%03d" % i, "v_m%03d" % (i % 30), "duplicate_merge", None) for i in range(600)]
eq("round C: 600 volumes merged away, recorded in meta.round_c_merges, pass the moved cap",
   ids_ok(rcart("a1", [MAIN], big[:30], rc_redir, rc_merge), bc_plain), [])
eq("round C: the same merge without the meta fails the moved cap",
   ids_ok(rcart("a2", [MAIN], big[:30], rc_redir), bc_plain), [MV])
eq("round C: a candidate the carry's meta merged and this artifact ships again fails",
   ids_ok(rcart("a3", [MAIN, TAILL], small), sc_merged), ["round C merged line shipped again (carry meta.round_c_merges)"])
eq("round C: ... unless this artifact lists it in round_c_conflicts",
   ids_ok(rcart("a4", [MAIN, TAILL], small, meta={"round_c_conflicts": [["rl_tail", "rl_main", "arc"]]}),
          sc_merged), [])
eq("round C: two lines of one work, language and medium with the same name fail",
   ids_ok(rcart("a5", [MAIN, TAILL, (3, "rl_x", "w_bb", "fr", "manga", "BLACK butler")], small), sc_plain),
   ["lines of one work, language and medium sharing a name (new or grown)"])
dupx = (3, "rl_x", "w_bb", "fr", "manga", "BLACK butler")
eq("round C: a within-work duplicate name the carry already had passes",
   ids_ok(rcart("a5b", [MAIN, TAILL, dupx], small + [(3, "v_x0")]), rcart("a5c", [MAIN, TAILL, dupx], small + [(3, "v_x0")])), [])
eq("round C: ... but one whose count grew fails",
   ids_ok(rcart("a5d", [MAIN, TAILL, dupx, (4, "rl_y", "w_bb", "fr", "manga", "black Butler")], small + [(3, "v_x0")]),
          rcart("a5e", [MAIN, TAILL, dupx], small + [(3, "v_x0")])),
   ["lines of one work, language and medium sharing a name (new or grown)"])
eq("round C: a recorded merge whose id_redirect does not map to the target is not excluded",
   ids_ok(rcart("a2b", [MAIN], big[:30], rc_redir, {"round_c_merges": [["rl_tail", "rl_zzz", "extend", "T"]]}), bc_plain), [MV])
other = (9, "rl_o", "w_other", "fr", "manhwa", "black butler")
eq("round C: a name newly shared by two works in one language and comic family fails",
   ids_ok(rcart("a6", [MAIN, TAILL, other], small), sc_plain),
   ["a name newly shared by two works (language, comic/medium family)"])
eq("round C: ... a novel with that name is another family",
   ids_ok(rcart("a7", [MAIN, TAILL, other[:4] + ("light_novel", "Black Butler")], small), sc_plain), [])
eq("round C: a pair the carry already shared passes",
   ids_ok(rcart("a8", [MAIN, TAILL, other], small), rcart("pc", [MAIN, TAILL, other], small)), [])
nc = tiny("nc", [(1, "rl_main", "w_bb", "fr"), (2, "rl_tail", "w_bb", "fr")], [(1, "v_m0")])
eq("round C: a carry without the name columns skips the cross-work rule (and a clean artifact passes)",
   ids_ok(rcart("a9", [MAIN, TAILL, other], [(1, "v_m0")]), nc), [])

# ---- heading cleanup (2026-09-29): a fixture line id may resolve through a merge / correction redirect ----
# Five krcn_lines_pre.json ids were heading lines ("Wind Breaker (Médias)", "Solo Leveling (Roman web)", ...)
# that this round folds into the real line; a retirement, or no redirect at all, still counts as missing.
pre_art = tiny("pre", [(1, "rl_a", "w_p", "fr"), (2, "rl_b", "w_p", "fr")], [],
               redirects=[("rl_old", "rl_a", "duplicate_merge"), ("rl_c1", "rl_c2", "correction"),
                          ("rl_c2", "rl_b", "correction"), ("rl_ret", "rl_a", "retired")])
eq("fixture lines: present, merged or corrected (a chain too) count as there; retired or gone do not",
   TA.missing_pre_lines(sqlite3.connect(pre_art), ["rl_a", "rl_old", "rl_c1", "rl_ret", "rl_gone"]), ["rl_ret", "rl_gone"])

# ---- C1: a missing carry fails CI unless the cold start is deliberate -----------------------------
import subprocess
nocarry = catalogue("nocarry", [(WN, "Undated", [("JP", "manga", "Undated", vols(11, 2))])])
env0 = {k: v for k, v in os.environ.items() if k not in ("CI", "OPENTOME_CI", "OPENTOME_COLD_START")}
run = lambda stage, **env: subprocess.run(
    [sys.executable, os.path.join(HERE, "carried_ids.py"), stage, nocarry, os.path.join(TMP, "missing.sqlite")],
    env=dict(env0, **env), capture_output=True, text=True).returncode
for stage in ("merge", "redirect"):
    eq("no carry, OPENTOME_CI=1: %s fails" % stage, run(stage, OPENTOME_CI="1") != 0, True)
    eq("no carry, CI=true: %s fails" % stage, run(stage, CI="true") != 0, True)
    eq("no carry, OPENTOME_CI=1 + OPENTOME_COLD_START=1: %s passes" % stage,
       run(stage, OPENTOME_CI="1", OPENTOME_COLD_START="1"), 0)
    eq("no carry outside CI: %s warns and passes" % stage, run(stage), 0)
# rebuild_all.sh: the same check, before stage 0 (a copy in a scratch tree, so no real build/ is touched)
scratch = tempfile.mkdtemp(prefix="opentome-rebuild-")
os.makedirs(os.path.join(scratch, "tier0"))
__import__("shutil").copy(os.path.join(HERE, "rebuild_all.sh"), os.path.join(scratch, "tier0", "rebuild_all.sh"))
for d in ("tier2", "export"):
    os.makedirs(os.path.join(scratch, d))
rb = lambda **env: subprocess.run(["bash", os.path.join(scratch, "tier0", "rebuild_all.sh")], env=dict(env0, **env),
                                  capture_output=True, text=True)
r = rb(OPENTOME_CI="1")
eq("rebuild_all.sh in CI without a carry stops before stage 0", (r.returncode, "no carried artifact" in r.stderr,
                                                                  "== 0." in r.stdout), (1, True, False))
r = rb(OPENTOME_CI="1", OPENTOME_COLD_START="1")
eq("... with OPENTOME_COLD_START=1 it goes on (and stage 0 then fails here: no suites in the scratch copy)",
   ("cold id assignment" in r.stdout, "== 0." in r.stdout), (True, True))

# meta.carried_from: the export names its carry; publish.sh refuses an artifact without one
eq("the export records the carry it took ids from",
   sqlite3.connect(art).execute("SELECT value FROM meta WHERE key='carried_from'").fetchone()[0].startswith("opentome-"),
   True)
cold = os.path.join(TMP, "cold.sqlite")
export(nocarry, cold, None)
eq("an export without a carry has no carried_from",
   sqlite3.connect(cold).execute("SELECT value FROM meta WHERE key='carried_from'").fetchone(), None)
pub = tempfile.mkdtemp(prefix="opentome-pub-")
os.makedirs(os.path.join(pub, "export")); os.makedirs(os.path.join(pub, "build"))
__import__("shutil").copy(os.path.join(ROOT, "export", "publish.sh"), os.path.join(pub, "export", "publish.sh"))
P = lambda a, **env: subprocess.run(["bash", os.path.join(pub, "export", "publish.sh"), a], cwd=pub,
                                    env=dict(env0, **env), capture_output=True, text=True)
r = P(cold, PUBLISH="1")
eq("publish.sh refuses an artifact without carried_from", (r.returncode, "carried_from" in r.stderr), (1, True))
r = P(cold)
eq("... its dry run passes and says so", (r.returncode, "ID CARRY:" in r.stderr), (0, True))
# a stub gh that refuses everything: the test can never reach a real release
fake = tempfile.mkdtemp(prefix="opentome-fakegh-")
with open(os.path.join(fake, "gh"), "w") as f:
    f.write("#!/bin/sh\necho FAKE-GH >&2\nexit 1\n")
os.chmod(os.path.join(fake, "gh"), 0o755)
r = P(cold, PUBLISH="1", OPENTOME_COLD_START="1", GH_TOKEN="x", PATH=fake + ":/usr/bin:/bin")
eq("... a deliberate cold start gets past the refusal (and stops at the stub gh)",
   ("refusing: this build did not carry ids" in r.stderr, "FAKE-GH" in r.stderr, r.returncode), (False, True, 1))

# review N3: a cold-start ARTIFACT publishes only with the flag at publish time too; a carried
# artifact publishes only against the release it carried from (CARRY_SHA256 = its meta.carried_sha256)
stub = dict(GH_TOKEN="x", PATH=fake + ":/usr/bin:/bin")
os.environ["OPENTOME_COLD_START"] = "1"
cold_stamped = os.path.join(TMP, "cold-stamped.sqlite")
export(nocarry, cold_stamped, None)
os.environ.pop("OPENTOME_COLD_START")
eq("N3a: a cold-start build is stamped carried_from=cold-start",
   sqlite3.connect(cold_stamped).execute("SELECT value FROM meta WHERE key='carried_from'").fetchone(), ("cold-start",))
r = P(cold_stamped, PUBLISH="1", **stub)
eq("N3a: ... and refused at publish without OPENTOME_COLD_START=1", (r.returncode, "cold-start build" in r.stderr, "FAKE-GH" in r.stderr),
   (1, True, False))
r = P(cold_stamped, PUBLISH="1", OPENTOME_COLD_START="1", **stub)
eq("N3a: ... published with it (reaches the stub gh)", "FAKE-GH" in r.stderr, True)
carried_art = art                       # the merged-work artifact, carried from `carry`
live_sha = __import__("hashlib").sha256(open(carry, "rb").read()).hexdigest()
eq("N3b: the export records the carry's sha256",
   sqlite3.connect(carried_art).execute("SELECT value FROM meta WHERE key='carried_sha256'").fetchone(), (live_sha,))
r = P(carried_art, PUBLISH="1", **stub)
eq("N3b: a carried build without CARRY_SHA256 is refused", (r.returncode, "CARRY_SHA256 is unset" in r.stderr,
                                                            "FAKE-GH" in r.stderr), (1, True, False))
r = P(carried_art, PUBLISH="1", CARRY_SHA256="0" * 64, **stub)
eq("N3b: a build carried from another (stale) release is refused", (r.returncode, "not from the release it would replace" in r.stderr,
                                                                    "FAKE-GH" in r.stderr), (1, True, False))
# ... and only with the list of what it changes beside it, made from this file against that release
# (export/change_list.py; the build job stores it with the file, export/test_publish.py has the cases)
r = P(carried_art, PUBLISH="1", CARRY_SHA256=live_sha, **stub)
eq("N3b: carried from the live release, with nothing that lists what it changes: refused",
   (r.returncode, "no list of what this build changes" in r.stderr, "FAKE-GH" in r.stderr), (1, True, False))
sys.path.insert(0, os.path.join(ROOT, "export"))
import change_list
with __import__("contextlib").redirect_stdout(__import__("io").StringIO()):
    change_list.main([carried_art, carry, "--out", os.path.join(os.path.dirname(carried_art), "change-list")])
r = P(carried_art, PUBLISH="1", CARRY_SHA256=live_sha, **stub)
eq("N3b: carried from the live release, with its list: allowed (reaches the stub gh)", "FAKE-GH" in r.stderr, True)
r = P(carried_art, CARRY_SHA256="0" * 64)
eq("N3b: the dry run only says so", (r.returncode, "ID CARRY:" in r.stderr), (0, True))

# ---- heading cleanup A+B (2026-09-29): a line whose MEDIUM changed follows its ISBNs --------------
# A "Roman" heading now sets the medium (release_lines.HEADING_MEDIUM_HINTS): "Hyouka (Roman)", tagged
# 'manga' by the old default, reloads as the novel line "Hyouka". Without the any-medium step, 7b
# found no manga line holding its ISBNs and retired it into the MANGA main line.
WH = "fr:Hyouka"
med_before = catalogue("med1", [(WH, "Hyouka", [("JP", "manga", "Hyouka", vols(20, 4, date=False)),
                                                ("JP", "manga", "Hyouka (Roman)", vols(21, 3))])])
med_carry = artifact(med_before)
med_after = catalogue("med2", [(WH, "Hyouka", [("JP", "manga", "Hyouka", vols(20, 4, date=False)),
                                               ("JP", "novel", "Hyouka", vols(21, 3))])])
db = sqlite3.connect(med_after)
rep = K.redirects(db, med_carry, excluded=set())
eq("medium changed: the line follows its ISBNs to the novel line, not retired into the manga main line",
   db.execute("SELECT new_id, reason FROM id_redirect WHERE old_id=?", (rl(WH, "JP", "Hyouka (Roman)"),)).fetchone(),
   (rl(WH, "JP", "Hyouka", "novel"), "correction"))
eq("medium changed: its volumes follow by ISBN",
   db.execute("SELECT new_id FROM id_redirect WHERE old_id=?", (_id("v_", rl(WH, "JP", "Hyouka (Roman)"), "2"),)).fetchone(),
   (_id("v_", rl(WH, "JP", "Hyouka", "novel"), "2"),))
eq("medium changed: nothing retired, no orphan",
   (rep["rows"].get(("release_line", "retired"), 0), rep["rows"].get(("volume", "retired"), 0), rep["orphans"]), (0, 0, []))
db.close()
eq("medium changed: the carried-id gate passes", ids_ok(artifact(med_after, med_carry), med_carry), [])

# no ISBNs (Dagashi Kashi (Média) has none, only dates): the dated volumes decide in the new medium too
WD = "fr:Kino"
dated = [("1", None, "2001-01-01"), ("2", None, "2001-02-01")]
med_before = catalogue("med3", [(WD, "Kino", [("JP", "manga", "Kino", vols(26, 2, date=False)),
                                              ("JP", "manga", "Kino (Roman)", dated)])])
med_carry = artifact(med_before)
med_after = catalogue("med4", [(WD, "Kino", [("JP", "manga", "Kino", vols(26, 2, date=False)),
                                             ("JP", "novel", "Kino", dated)])])
db = sqlite3.connect(med_after)
K.redirects(db, med_carry, excluded=set())
eq("medium changed, no ISBNs: the dated volumes lead to the novel line",
   db.execute("SELECT new_id, reason FROM id_redirect WHERE old_id=?", (rl(WD, "JP", "Kino (Roman)"),)).fetchone(),
   (rl(WD, "JP", "Kino", "novel"), "correction"))
eq("... and each volume follows by number",
   db.execute("SELECT new_id FROM id_redirect WHERE old_id=?", (_id("v_", rl(WD, "JP", "Kino (Roman)"), "2"),)).fetchone(),
   (_id("v_", rl(WD, "JP", "Kino", "novel"), "2"),))
db.close()

# the Recast shape (stage 4b2 folds a ko 'manga' line into the ko 'manhwa' one): the folded id follows
WR = "en:Recast (manhwa)"
rv = vols(22, 6)
med_before = catalogue("med5", [(WR, "Recast", [("KR", "manhwa", "Recast", rv), ("KR", "manga", "Recast", rv)])])
med_carry = artifact(med_before)
med_after = catalogue("med6", [(WR, "Recast", [("KR", "manhwa", "Recast", rv)])])
db = sqlite3.connect(med_after)
rep = K.redirects(db, med_carry, excluded=set())
eq("a folded 'manga' duplicate redirects to the published 'manhwa' line (duplicate_merge)",
   db.execute("SELECT new_id, reason FROM id_redirect WHERE old_id=?", (rl(WR, "KR", "Recast"),)).fetchone(),
   (rl(WR, "KR", "Recast", "manhwa"), "duplicate_merge"))
eq("... its volumes follow by ISBN, no orphan",
   (db.execute("SELECT new_id FROM id_redirect WHERE old_id=?", (_id("v_", rl(WR, "KR", "Recast"), "4"),)).fetchone(),
    rep["orphans"]), ((_id("v_", rl(WR, "KR", "Recast", "manhwa"), "4"),), []))
db.close()

# ---- spec §5: a "Médias" section and the main list -> one line; the heading line's id redirects -----
# Built with release_lines.split (the corpus stage's own splitter) and schema/load.py, so the fold is
# the loader's natural key, not a hand-written line name. The build's main list carries the FR column too
# (the carry had it only under "Médias"): the collision guard releases a group only as a pure duplicate of
# lines that already exist (fix F1), so a Médias section that would be the work's only FR line is held.
import release_lines as RL
WS = "fr:A Sign"
sv, fv = vols(23, 3), vols(24, 3)
med_before = catalogue("medias1", [(WS, "A Sign", [("JP", "manga", "A Sign", sv), ("JP", "manga", "A Sign (Médias)", sv),
                                                   ("FR", "manga", "A Sign (Médias)", fv)])])
med_carry = artifact(med_before)
src = "== Liste des volumes ==\n{{a}}\n== Médias ==\n=== Manga ===\n{{b}}\n"
recs = [{"volume": n, "_offset": src.index("{{a}}"),
         "markets": {"original": {"market": "JP", "isbn13": i, "date": d, "date_precision": "day"},
                     "licensed": {"market": "FR", "isbn13": fv[k][1], "date": fv[k][2], "date_precision": "day"}}}
        for k, (n, i, d) in enumerate(sv)]
recs += [{"volume": n, "_offset": src.index("{{b}}"),
          "markets": {"original": {"market": "JP", "isbn13": i, "date": d, "date_precision": "day"},
                      "licensed": {"market": "FR", "isbn13": fv[k][1], "date": fv[k][2], "date_precision": "day"}}}
         for k, (n, i, d) in enumerate(sv)]
med_after = os.path.join(TMP, "medias2.db")
db = sqlite3.connect(med_after)
db.executescript(open(os.path.join(ROOT, "schema", "schema.sql"), encoding="utf8").read())
med_split = RL.split(src, "Liste des volumes de A Sign", "A Sign", recs)
eq("Médias: the collision guard releases the section (a pure duplicate of both main lines)",
   RL.hold_clashes([(_id("w_", WS), med_split)]), {})
load(db, "A Sign", med_split, work_key=WS)
db.commit()
eq("Médias: the heading section loads into the work's own lines (one JP, one FR)",
   sorted(db.execute("SELECT market, medium FROM release_line")), [("FR", "manga"), ("JP", "manga")])
rep = K.redirects(db, med_carry, excluded=set())
eq("Médias: the carried JP heading line redirects to the published JP line (duplicate_merge)",
   db.execute("SELECT new_id, reason FROM id_redirect WHERE old_id=?", (rl(WS, "JP", "A Sign (Médias)"),)).fetchone(),
   (rl(WS, "JP", "A Sign"), "duplicate_merge"))
eq("Médias: the carried FR heading line redirects to the FR line that absorbed its volumes",
   db.execute("SELECT new_id, reason FROM id_redirect WHERE old_id=?", (rl(WS, "FR", "A Sign (Médias)"),)).fetchone(),
   (rl(WS, "FR", "A Sign"), "correction"))
eq("Médias: its volumes follow, nothing retired, no orphan",
   (db.execute("SELECT new_id FROM id_redirect WHERE old_id=?", (_id("v_", rl(WS, "FR", "A Sign (Médias)"), "2"),)).fetchone(),
    rep["rows"].get(("release_line", "retired"), 0), rep["orphans"]),
   ((_id("v_", rl(WS, "FR", "A Sign"), "2"),), 0, []))
db.close()
eq("Médias: the carried-id gate passes", ids_ok(artifact(med_after, med_carry), med_carry), [])

# ---- a round C merge (stage 4c2) without ISBNs: the merge record names the successor -------------
# The Seraph of the End / Gamaran shape: a JP "(Tomes 31 à aujourd'hui)" tail extends the work's own
# line; neither has ISBNs, so no vote can find the target (the build measured a tie -> 13 orphans).
import round_c_merge as RC
WG, GT = "fr:Gamaran", "Gamaran (Tomes 31 à aujourd'hui)"
g_main, g_tail = rl(WG, "JP", "Gamaran"), rl(WG, "JP", GT)
undated = lambda a, b: [(str(i), None, None) for i in range(a, b)]
g_lines = [("JP", "manga", "Gamaran", undated(1, 31)), ("JP", "manga", GT, undated(31, 36))]
g_carry = artifact(catalogue("rcm1", [(WG, "Gamaran", g_lines)]))
g_after = catalogue("rcm2", [(WG, "Gamaran", g_lines)])
RC.run(g_after)
db = sqlite3.connect(g_after)
rep = K.redirects(db, g_carry, excluded=set())
red = lambda o: db.execute("SELECT new_id, entity, reason FROM id_redirect WHERE old_id=?", (o,)).fetchone()
eq("round C extend, no ISBNs: the tail line redirects to its target (duplicate_merge)",
   red(g_tail), (g_main, "release_line", "duplicate_merge"))
eq("round C extend, no ISBNs: each tail volume -> the target's volume of that number",
   [red(_id("v_", g_tail, str(n))) for n in (31, 35)],
   [(_id("v_", g_main, str(n)), "volume", "duplicate_merge") for n in (31, 35)])
eq("round C extend, no ISBNs: no orphans, nothing ambiguous", (rep["orphans"], rep["ambiguous"]), ([], []))
db.close()
g_art = artifact(g_after, g_carry)
C_ = sqlite3.connect(g_carry); A_ = sqlite3.connect(g_art)
tail_int = C_.execute("SELECT gcd_series_id FROM series WHERE tome_id=?", (g_tail,)).fetchone()[0]
eq("round C extend, no ISBNs: the tail's integer resolves through old_series_id",
   A_.execute("SELECT old_series_id, new_series_id FROM id_redirect WHERE old_tome_id=?", (g_tail,)).fetchone(),
   (tail_int, A_.execute("SELECT gcd_series_id FROM series WHERE tome_id=?", (g_main,)).fetchone()[0]))
C_.close(); A_.close()
eq("round C extend, no ISBNs: the carried-id gate passes", ids_ok(g_art, g_carry), [])

# ---- kind X (tier0/cross_work.py): a French part article's work folds into the work it is a part of -----
# its Japanese line duplicates the target's and merges; its French line re-homes (same id, no redirect); the
# fragment work, now without lines, redirects to the work holding its volumes' ISBNs (strict majority)
FK, TK, PART = "fr:Liste des chapitres de Kuro Sample (1re partie)", "en:List of Kuro Files chapters", "Kuro Sample (1re partie)"
x_works = [(FK, PART, [("JP", "manga", PART, vols(70, 40)), ("FR", "manga", PART, vols(71, 40))],
            {"fr": "Liste des chapitres de " + PART}),
           (TK, "Kuro Files", [("JP", "manga", "Kuro Files", vols(70, 41)), ("FR", "manga", "Kuro Files", vols(72, 60))],
            {"en": "Kuro Files", "fr": "Kuro Sample", "ja": "クロ"})]
x_carry = artifact(catalogue("xk1", x_works))
x_after = catalogue("xk2", x_works)
RC.run(x_after)
db = sqlite3.connect(x_after)
xrep = K.redirects(db, x_carry, excluded=set())
red = lambda o: db.execute("SELECT new_id, entity, reason FROM id_redirect WHERE old_id=?", (o,)).fetchone()
x_jf, x_ff, x_jt = rl(FK, "JP", PART), rl(FK, "FR", PART), rl(TK, "JP", "Kuro Files")
eq("kind X: the fragment's Japanese line -> the target's (duplicate_merge)", red(x_jf), (x_jt, "release_line", "duplicate_merge"))
eq("kind X: the re-homed French line keeps its id (no redirect)", red(x_ff), None)
eq("kind X: the fragment work -> the target work", red(_id("w_", FK))[:2], (_id("w_", TK), "work"))
eq("kind X: no orphans, nothing ambiguous", (xrep["orphans"], xrep["ambiguous"]), ([], []))
db.close()
x_art = artifact(x_after, x_carry)
eq("kind X: the carried-id gate passes", ids_ok(x_art, x_carry), [])
import test_artifact as TA
A_, C_ = sqlite3.connect(x_art), sqlite3.connect(x_carry)
eq("kind X, E1: without the re-home list the moved French line's changes are regressions",
   any(r[0] == x_ff for r in TA.carried_regressions(A_, C_)), True)
eq("kind X, E1: the artifact's round_c_rehomed explains them", [r for r in TA.carried_regressions(A_, C_, rehomed=TA.rehomed_lines(A_)) if r[0] == x_ff], [])
A_.close(); C_.close()

# ---- no carry: nothing to do ---------------------------------------------------------------------
db = sqlite3.connect(after)
eq("no carried artifact: an empty report", K.redirects(db, None, excluded=set())["orphans"], [])
db.close()

print()
if FAILS:
    print("%d FAILED: %s" % (len(FAILS), FAILS))
    sys.exit(1)
print("all carried-id tests passed")
