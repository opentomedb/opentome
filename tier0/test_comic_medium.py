"""Unit tests for tier0/comic_medium.py (stage 4b2: the comic medium of a Korean / Chinese work).
Run: python3 tier0/test_comic_medium.py

No network, no build/: every catalogue is built from schema/schema.sql with schema/load.py (ids hash
exactly as in a real build), exported with export/to_mangarr.py into a carried artifact where a test
needs one, retagged, redirected (stage 7b) and checked with export/test_artifact.py's run_ids.
"""
import os, sqlite3, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for d in (HERE, os.path.join(ROOT, "schema"), os.path.join(ROOT, "export"), os.path.join(ROOT, "tier2")):
    sys.path.insert(0, d)
import comic_medium as CM
import carried_ids as K
import corrections as corr
from load import load, _id
from to_mangarr import export
import test_artifact as TA

FAILS = []
os.environ.pop("OPENTOME_COLD_START", None)      # the export reads it; a CI cold-start run must not skew these
TMP = tempfile.mkdtemp(prefix="opentome-comic-")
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
    for key, title, lines in works:
        recs = [{"volume": n, "line": line, "medium": med,
                 "markets": {"original": {"market": market, "isbn13": isbn, "date": date,
                                          "date_precision": "day" if date else None}}}
                for market, med, line, vols in lines for n, isbn, date in vols]
        load(db, title, recs, work_key=key)
    db.commit()
    db.close()
    return path


def artifact(db_path, carry=None):
    out = db_path.replace(".db", ".sqlite")
    export(db_path, out, carry)
    return out


def rl(key, market, line, medium="manga"):
    return _id("rl_", _id("w_", key), medium, market, line)


def vols(prefix, n, first=1):
    return [(str(i), "97840%08d" % (prefix * 1000 + i), "2010-01-%02d" % i) for i in range(first, first + n)]


def medium_of(db, rid):
    row = db.execute("SELECT medium FROM release_line WHERE id=?", (rid,)).fetchone()
    return row[0] if row else None


# ---- which lines flip: the origin market decides (spec §3.2) ------------------------------------
cat = catalogue("origins", [
    ("en:Baptist", "Baptist", [("KR", "manga", "Baptist", vols(1, 3)), ("FR", "manga", "Baptist", vols(2, 3))]),
    ("en:Biao", "Biao Ren", [("CN", "manga", "Biao Ren", vols(3, 2))]),
    ("en:Pili", "Pili", [("TW", "manga", "Pili", vols(4, 2))]),
    ("en:Hinted", "Hinted", [("KR", "manhwa", "Hinted", vols(5, 2)), ("EN", "manhwa", "Hinted", vols(6, 2))]),
    ("en:Isekai", "Isekai", [("JP", "light_novel", "Isekai", vols(7, 2)), ("KR", "manhwa", "Isekai", vols(8, 2)),
                             ("DE", "manga", "Isekai", vols(9, 2))]),
    ("en:Naruto", "Naruto", [("JP", "manga", "Naruto", vols(10, 2)), ("KR", "manga", "Naruto", vols(11, 2))]),
    ("en:Omniscient", "Omniscient", [("KR", "novel", "Omniscient", vols(12, 2)),
                                     ("KR", "manga", "Omniscient (Webtoon)", vols(13, 2))]),
    ("en:Radiant", "Radiant", [("FR", "manga", "Radiant", vols(14, 2))])])
db = sqlite3.connect(cat)
rep = CM.apply(db)
eq("origins: exactly the 'manga' lines of KR / CN / TW works flip (KR -> manhwa, CN / TW -> manhua)",
   rep["flips"], sorted([(rl("en:Baptist", "KR", "Baptist"), "manhwa"), (rl("en:Baptist", "FR", "Baptist"), "manhwa"),
                         (rl("en:Biao", "CN", "Biao Ren"), "manhua"), (rl("en:Pili", "TW", "Pili"), "manhua"),
                         (rl("en:Omniscient", "KR", "Omniscient (Webtoon)"), "manhwa")]))
eq("origins: the line keeps its id (retagged in place)", medium_of(db, rl("en:Baptist", "FR", "Baptist")), "manhwa")
eq("origins: a line that already carries its medium hint keeps it", medium_of(db, rl("en:Hinted", "EN", "Hinted", "manhwa")), "manhwa")
eq("origins: a JP-origin work (Japanese light novel, Korean manhwa adaptation) is unchanged",
   medium_of(db, rl("en:Isekai", "DE", "Isekai")), "manga")
eq("origins: a work whose JP manga line is its origin keeps its ko 'manga' line (pick_origin: JP, not guarded)",
   medium_of(db, rl("en:Naruto", "KR", "Naruto")), "manga")
eq("origins: a novel line is never touched", medium_of(db, rl("en:Omniscient", "KR", "Omniscient", "novel")), "novel")
eq("origins: no origin market at all (a French-only comic): unchanged", medium_of(db, rl("en:Radiant", "FR", "Radiant")), "manga")
eq("origins: nothing folded here", (rep["merges"], rep["kept"], rep["differ"]), ([], [], []))
eq("origins: the JP-origin work's line is listed as guarded, for review",
   rep["guarded"], [(rl("en:Isekai", "DE", "Isekai"), "manhwa")])
eq("a second run changes nothing (idempotent)", CM.apply(db),
   {"listed": [], "flips": [], "merges": [], "kept": [], "differ": [], "guarded": [(rl("en:Isekai", "DE", "Isekai"), "manhwa")]})
db.close()

# ---- the Recast shape: the flip makes two ko lines one; the duplicate folds and 7b redirects it ----
RC = "en:Recast (manhwa)"
rv = vols(20, 6)
works = [(RC, "Recast", [("KR", "manhwa", "Recast", rv), ("EN", "manhwa", "Recast", vols(21, 6)),
                         ("KR", "manga", "Recast", rv), ("FR", "manga", "Recast", vols(22, 6))])]
carry = artifact(catalogue("recast1", works))
after = catalogue("recast2", works)
db = sqlite3.connect(after)
rep = CM.apply(db)
eq("Recast: the ko 'manga' line folds into the ko 'manhwa' line (every number there: 0 moved, 6 dropped)",
   rep["merges"], [(rl(RC, "KR", "Recast"), rl(RC, "KR", "Recast", "manhwa"), 0, 6)])
eq("Recast: one KR line left", db.execute("SELECT COUNT(*) FROM release_line WHERE market='KR'").fetchone()[0], 1)
eq("Recast: the FR line is manhwa, same id", medium_of(db, rl(RC, "FR", "Recast")), "manhwa")
red = K.redirects(db, carry, excluded=set())
eq("Recast: 7b redirects the folded id to the published survivor (duplicate_merge)",
   db.execute("SELECT new_id, reason FROM id_redirect WHERE old_id=?", (rl(RC, "KR", "Recast"),)).fetchone(),
   (rl(RC, "KR", "Recast", "manhwa"), "duplicate_merge"))
eq("Recast: the folded line's volumes follow by ISBN; no orphan",
   (db.execute("SELECT new_id FROM id_redirect WHERE old_id=?", (_id("v_", rl(RC, "KR", "Recast"), "3"),)).fetchone(),
    red["orphans"]), ((_id("v_", rl(RC, "KR", "Recast", "manhwa"), "3"),), []))
db.close()
art = artifact(after, carry)
TA.FAILS[:] = []
TA.run_ids(art, carry)
eq("Recast: the carried-id gate passes", list(TA.FAILS), [])
A = sqlite3.connect(art)
eq("Recast: the FR series exports as manhwa, the ko manhwa line its origin",
   A.execute("""SELECT s.medium, o.tome_id FROM series s JOIN series o ON o.gcd_series_id=s.orig_series_id
                WHERE s.tome_id=?""", (rl(RC, "FR", "Recast"),)).fetchone(), ("manhwa", rl(RC, "KR", "Recast", "manhwa")))
C = sqlite3.connect(carry)
eq("Recast: the FR line's carried origin was the folded ko line",
   C.execute("""SELECT o.tome_id FROM series s JOIN series o ON o.gcd_series_id=s.orig_series_id
                WHERE s.tome_id=?""", (rl(RC, "FR", "Recast"),)).fetchone(), (rl(RC, "KR", "Recast"),))
eq("Recast: E3 explains that origin change by the folded id's duplicate_merge redirect",
   TA.carried_orig_changes(A, C), [])
C.close()
A.close()

# ---- a library line is never folded away (the 8d reload gates compare its id): King of Hell DE ----
KH = "en:King of Hell"
cat = catalogue("koh", [(KH, "King of Hell", [("KR", "manga", "King of Hell", vols(30, 3)),
                                              ("DE", "manga", "King of Hell", vols(31, 1, first=8)),
                                              ("DE", "manhwa", "King of Hell", vols(32, 3))])])
db = sqlite3.connect(cat)
db.execute("CREATE TABLE dnb_line (key TEXT PRIMARY KEY, rl_id TEXT NOT NULL, role TEXT NOT NULL)")
db.execute("INSERT INTO dnb_line VALUES('dnb:997592818', ?, 'linked')", (rl(KH, "DE", "King of Hell"),))
rep = CM.apply(db)
eq("a DNB line the flip made a duplicate is reported, not folded",
   (rep["merges"], rep["kept"]), ([], [(rl(KH, "DE", "King of Hell"), rl(KH, "DE", "King of Hell", "manhwa"))]))
eq("... it is still retagged in place", medium_of(db, rl(KH, "DE", "King of Hell")), "manhwa")
db.close()
LM = "en:La Mosca"
cat = catalogue("mosca", [(LM, "La Mosca", [("KR", "manga", "La Mosca", vols(40, 2)), ("KR", "manhwa", "La Mosca", vols(40, 2))])])
db = sqlite3.connect(cat)
db.execute("CREATE TABLE krcn_line (key TEXT PRIMARY KEY, rl_id TEXT, target TEXT)")
db.execute("INSERT INTO krcn_line VALUES('bnf:ark:/12148/x', NULL, ?)", (rl(LM, "KR", "La Mosca"),))
rep = CM.apply(db)
eq("a line a KR/CN library row targets is reported, not folded",
   (rep["merges"], rep["kept"]), ([], [(rl(LM, "KR", "La Mosca"), rl(LM, "KR", "La Mosca", "manhwa"))]))
db.close()

# ---- two editions under one name are left exactly as before the round: Solo Leveling's ko lines ------------
# (13 of 15 ISBNs differ). Controller ruling (fix F1): a `differ` pair is only reported -- its 'manga' line is
# NOT retagged (the retag made both "manhwa Solo Leveling": the manga line took main and the work aliases, and
# its ISBNs moved) and no origin_line pin is written; every licensed line keeps its pre-round origin.
SL = "en:Solo Leveling"
sl_works = [(SL, "Solo Leveling", [("KR", "manhwa", "Solo Leveling", vols(50, 3)), ("KR", "manga", "Solo Leveling", vols(51, 3)),
                                   ("DE", "manga", "Solo Leveling", vols(52, 3)), ("EN", "manhwa", "Solo Leveling", vols(53, 3))])]
sl_carry = artifact(catalogue("solo1", sl_works))
cat = catalogue("solo2", sl_works)
db = sqlite3.connect(cat)
rep = CM.apply(db)
eq("a pair that disagrees on its numbers' ISBNs is reported (differ), not folded",
   (rep["merges"], rep["differ"]), ([], [(rl(SL, "KR", "Solo Leveling"), rl(SL, "KR", "Solo Leveling", "manhwa"), 3)]))
eq("... its 'manga' line is not retagged: the ko lines stay manga + manhwa",
   sorted(db.execute("SELECT market, medium FROM release_line WHERE market='KR'")), [("KR", "manga"), ("KR", "manhwa")])
eq("... nor is the DE 'manga' line (the work's other 'manga' lines keep pairing with the unretagged ko line)",
   medium_of(db, rl(SL, "DE", "Solo Leveling")), "manga")
eq("... no flip and no origin_line pin written",
   (rep["flips"], db.execute("SELECT COUNT(*) FROM claim WHERE field='origin_line'").fetchone()[0]), ([], 0))
db.close()
sl_art = sqlite3.connect(artifact(cat, sl_carry))
sl_c = sqlite3.connect(sl_carry)
orig = lambda A, t: A.execute("""SELECT o.tome_id FROM series s JOIN series o ON o.gcd_series_id=s.orig_series_id
                                 WHERE s.tome_id=?""", (t,)).fetchone()
eq("... after export each licensed line keeps its pre-round origin",
   [orig(sl_art, t) for t in (rl(SL, "DE", "Solo Leveling"), rl(SL, "EN", "Solo Leveling", "manhwa"))],
   [orig(sl_c, t) for t in (rl(SL, "DE", "Solo Leveling"), rl(SL, "EN", "Solo Leveling", "manhwa"))])
eq("... E3 sees no origin change", TA.carried_orig_changes(sl_art, sl_c), [])
eq("... E1: no ko line loses is_main or its aliases", TA.carried_regressions(sl_art, sl_c), [])
sl_art.close()
sl_c.close()

# ---- the novel's books listed again as a comic (typ.null, 2026-12-28): Solo Leveling's ko 'manga' line ------
# The French and German articles list the Korean original by ISBN with no medium, so it loaded as 'manga': 14 of its
# 16 books are the ko novel's and two (from the German table) the ko comic's. It has no book of its own.
NV = "en:Listed Novel"
comic, prose = vols(90, 4), vols(91, 3)
nv_lines = [("KR", "manhwa", "Listed Novel", comic), ("KR", "novel", "Listed Novel (Web novel)", prose),
            ("KR", "manga", "Listed Novel", prose + comic[3:]), ("DE", "manga", "Listed Novel", vols(92, 3)),
            ("FR", "novel", "Listed Novel", vols(93, 2))]
nv_works = [(NV, "Listed Novel", nv_lines)]
nv_carry = artifact(catalogue("novel1", nv_works))
nv_after = catalogue("novel2", nv_works)
nv_dup, nv_prose, nv_comic = rl(NV, "KR", "Listed Novel"), rl(NV, "KR", "Listed Novel (Web novel)", "novel"), rl(NV, "KR", "Listed Novel", "manhwa")
db = sqlite3.connect(nv_after)
rep = CM.apply(db)
eq("a 'manga' line whose every book is the novel's or the comic's folds into the novel line",
   rep.get("listed"), [(nv_dup, nv_prose, 4)])
eq("... the ko lines left are the comic and the novel, each with its own books",
   sorted(db.execute("""SELECT rl.id, COUNT(*) FROM release_line rl JOIN volume v ON v.release_line_id=rl.id
                        WHERE rl.market='KR' GROUP BY 1""")), sorted([(nv_comic, 4), (nv_prose, 3)]))
eq("... no pair of editions is left to hold the work back: the DE line is manhwa",
   (rep["differ"], medium_of(db, rl(NV, "DE", "Listed Novel"))), ([], "manhwa"))
eq("... and the comic's DE line is not pinned to the novel",
   db.execute("SELECT COUNT(*) FROM claim WHERE field='origin_line' AND entity_id=?", (rl(NV, "DE", "Listed Novel"),)).fetchone()[0], 0)
red = K.redirects(db, nv_carry, excluded=set())
to = lambda old: (db.execute("SELECT new_id FROM id_redirect WHERE old_id=?", (old,)).fetchone() or [None])[0]
eq("... 7b sends the line's id to the novel, its volume 1 to the novel's and its volume 4 to the comic's",
   (to(nv_dup), to(_id("v_", nv_dup, "1")), to(_id("v_", nv_dup, "4")), red["orphans"]),
   (nv_prose, _id("v_", nv_prose, "1"), _id("v_", nv_comic, "4"), []))
db.close()
nv_art = artifact(nv_after, nv_carry)
TA.FAILS[:] = []
TA.run_ids(nv_art, nv_carry)
eq("... the carried-id gate passes", list(TA.FAILS), [])
A = sqlite3.connect(nv_art)
eq("... the DE comic's origin is the ko comic and the FR novel's the ko novel",
   [orig(A, t) for t in (rl(NV, "DE", "Listed Novel"), rl(NV, "FR", "Listed Novel", "novel"))], [(nv_comic,), (nv_prose,)])
A.close()


def listed(name, lines, setup=None):
    """The `listed` rows of one work's 4b2, and whether its KR 'manga' line is still there."""
    db = sqlite3.connect(catalogue(name, [("en:" + name, name, lines)]))
    if setup:
        setup(db)
    rep = CM.apply(db)
    left = db.execute("SELECT COUNT(*) FROM release_line WHERE id=?", (rl("en:" + name, "KR", name),)).fetchone()[0]
    db.close()
    return rep.get("listed"), left


own = ("KR", "manhwa")      # the comic's own line: without one the 'manga' line may be all the work has of its comic
eq("a line with one book of its own is an edition: left alone",
   listed("own book", [own + ("own book C", comic), ("KR", "novel", "own book N", prose), ("KR", "manga", "own book", prose + vols(94, 1, first=9))]), ([], 1))
eq("... so is a line with a volume that has no ISBN",
   listed("no isbn", [own + ("no isbn C", comic), ("KR", "novel", "no isbn N", prose), ("KR", "manga", "no isbn", prose + [("9", None, "2011-02-03")])]), ([], 1))
eq("a line most of whose books are the comic's is not the novel",
   listed("mostly comic", [("KR", "novel", "mostly comic N", prose[:1]), ("KR", "manhwa", "mostly comic C", comic),
                           ("KR", "manga", "mostly comic", prose[:1] + comic[1:])]), ([], 1))
eq("half the novel's books and half the comic's: not the novel",
   listed("half", [own + ("half C", comic), ("KR", "novel", "half N", prose[:2]), ("KR", "manga", "half", prose[:2] + comic[2:])]), ([], 1))
eq("one shared book is not enough",
   listed("one book", [own + ("one book C", comic), ("KR", "novel", "one book N", prose), ("KR", "manga", "one book", prose[:1])]), ([], 1))
eq("the novel's books under another market's line prove nothing",
   listed("other market", [own + ("other market C", comic), ("JP", "novel", "other market N", prose), ("KR", "manga", "other market", prose)]), ([], 1))
eq("a line a KR/CN library row targets is left to the library round",
   listed("library", [own + ("library C", comic), ("KR", "novel", "library N", prose), ("KR", "manga", "library", prose)],
          lambda db: (db.execute("CREATE TABLE krcn_line (key TEXT PRIMARY KEY, rl_id TEXT, target TEXT)"),
                      db.execute("INSERT INTO krcn_line VALUES('bnf:x', NULL, ?)", (rl("en:library", "KR", "library"),)))), ([], 1))
eq("a line that is the work's only comic there is left alone: its licensed comics take their medium and origin from it",
   listed("only comic", [("KR", "novel", "only comic N", prose), ("KR", "manga", "only comic", prose),
                         ("EN", "manga", "only comic", vols(95, 3))]), ([], 1))
# 7b looks for a lost volume in the novel first, by ISBN and then by number (review of 61efc8e, I1)
eq("a comic's volume 4 in a novel that has its own volume 4 would redirect to the novel's: left alone",
   listed("same number", [own + ("same number C", comic), ("KR", "novel", "same number N", vols(91, 5)),
                          ("KR", "manga", "same number", prose + comic[3:])]), ([], 1))
eq("... and so would the novel's side story listed as volume 4",
   listed("side story", [own + ("side story C", comic), ("KR", "novel", "side story N", vols(91, 4) + [("Side Story", "9784000096001", "2010-02-01")]),
                         ("KR", "manga", "side story", prose + [("4", "9784000096001", "2010-02-01")])]), ([], 1))
# one fold at a time (I2): two wrong lines that hold a book nothing else has must not both go
z = [("4", "9784000097004", "2010-03-04")]
db = sqlite3.connect(catalogue("twice", [("en:twice", "twice", [own + ("twice C", comic), ("KR", "novel", "twice N", prose),
                                                               ("KR", "manga", "twice A", prose + z), ("KR", "manga", "twice B", prose + z)])]))
rep = CM.apply(db)
eq("two lines that share a book no other line has: one folds, the other keeps the book",
   (len(rep["listed"]), db.execute("SELECT COUNT(*) FROM volume WHERE isbn13='9784000097004'").fetchone()[0]), (1, 1))
db.close()

# ---- a line a corrections/lines.json entry names is never folded away ----------------------------------
CR = "en:Corrected"
cat = catalogue("corr", [(CR, "Corrected", [("KR", "manhwa", "Corrected", vols(60, 2)), ("KR", "manga", "Corrected", vols(60, 2))])])
with open(os.path.join(corr.DIR, "lines.json"), "w", encoding="utf8") as f:
    __import__("json").dump([{"line": rl(CR, "KR", "Corrected"), "medium": "manhwa", "source_url": "https://example.test/c",
                              "checked": "2026-09-29"}], f)
db = sqlite3.connect(cat)
rep = CM.apply(db)
os.remove(os.path.join(corr.DIR, "lines.json"))
eq("a corrected line is reported, not folded",
   (rep["merges"], rep["kept"]), ([], [(rl(CR, "KR", "Corrected"), rl(CR, "KR", "Corrected", "manhwa"))]))
db.close()

# ---- meta.comic_medium survives a re-run (KEEP_DB=1 past 4b2): the report is merged, not replaced ----------
cat = catalogue("meta", [("en:Baptist2", "Baptist2", [("KR", "manga", "Baptist2", vols(70, 3)), ("FR", "manga", "Baptist2", vols(71, 3))]),
                         ("en:Isekai2", "Isekai2", [("JP", "light_novel", "Isekai2", vols(72, 2)), ("KR", "manhwa", "Isekai2", vols(73, 2)),
                                                    ("DE", "manga", "Isekai2", vols(74, 2))])])
db = sqlite3.connect(cat)
first = CM.apply(db)
stored1 = __import__("json").loads(db.execute("SELECT value FROM meta WHERE key='comic_medium'").fetchone()[0])
second = CM.apply(db)
stored2 = __import__("json").loads(db.execute("SELECT value FROM meta WHERE key='comic_medium'").fetchone()[0])
eq("re-run: the first run flipped something", len(first["flips"]) > 0, True)
eq("re-run: the second run itself finds nothing to flip", second["flips"], [])
eq("re-run: the stored report still holds the first run's flips", stored2["flips"], stored1["flips"])
eq("re-run: ... and every other list of the first run", {k: stored2[k] for k in stored1}, stored1)
db.close()

# ---- E1 (export/test_artifact.py carried_regressions): a line 4b2 retagged into a group with a larger main
# line loses is_main and the work aliases there with no redirect to explain it -- King of Hell DE, ORV EN.
# meta.comic_medium's flips explain it; any other carried line still fails the rule.
KE = "en:King of Hell E1"
e1_works = [(KE, "King of Hell", [("KR", "manga", "King of Hell", vols(70, 3)),
                                  ("DE", "manga", "King of Hell", vols(71, 1, first=8)),
                                  ("DE", "manhwa", "King of Hell", vols(72, 3))])]
e1_carry = artifact(catalogue("e1a", e1_works))
e1_after = catalogue("e1b", e1_works)
db = sqlite3.connect(e1_after)
db.execute("CREATE TABLE dnb_line (key TEXT PRIMARY KEY, rl_id TEXT NOT NULL, role TEXT NOT NULL)")
db.execute("INSERT INTO dnb_line VALUES('dnb:997592818', ?, 'linked')", (rl(KE, "DE", "King of Hell"),))
rep = CM.apply(db)
db.close()
e1_art = artifact(e1_after, e1_carry)
A, C = sqlite3.connect(e1_art), sqlite3.connect(e1_carry)
lost = TA.carried_regressions(A, C)
eq("E1: without the retag list, the retagged DE line's lost is_main is a regression",
   (rl(KE, "DE", "King of Hell"), "is_main lost", "") in lost, True)
eq("E1: meta.comic_medium's flips explain it", TA.carried_regressions(A, C, retagged=TA.retagged_lines(sqlite3.connect(e1_after))), [])
eq("E1: retagged_lines reads exactly the flips", TA.retagged_lines(sqlite3.connect(e1_after)), {r for r, _ in rep["flips"]})
A.close()
C.close()

# ORV's physical EN line (rl_273f63e59345): tagged 'manga', the only EN manga line (main there); retagged
# manhwa, it joins the EN manhwa group whose 13-volume line is main
OR = "en:Omniscient Reader's Viewpoint E1"
orv_works = [(OR, "Omniscient Reader's Viewpoint", [
    ("KR", "manhwa", "Omniscient Reader's Viewpoint", vols(80, 13)),
    ("EN", "manhwa", "Omniscient Reader's Viewpoint", vols(81, 13)),
    ("EN", "manga", "Omniscient Reader's Viewpoint (Physical publication)", vols(82, 5))])]
orv_carry = artifact(catalogue("orv1", orv_works))
orv_after = catalogue("orv2", orv_works)
db = sqlite3.connect(orv_after)
CM.apply(db)
db.close()
A, C = sqlite3.connect(artifact(orv_after, orv_carry)), sqlite3.connect(orv_carry)
orv_line = rl(OR, "EN", "Omniscient Reader's Viewpoint (Physical publication)")
eq("E1: ORV's physical EN line, retagged, loses is_main -- a regression without the retag list",
   (orv_line, "is_main lost", "") in TA.carried_regressions(A, C), True)
eq("E1: ... explained by meta.comic_medium's flips",
   TA.carried_regressions(A, C, retagged=TA.retagged_lines(sqlite3.connect(orv_after))), [])
A.close()
C.close()

# a lines.json line-volumes entry (2026-12-01: `line` + `volumes`, no work) names a line the corrections own, like a
# medium override -- reading it as a new-line entry (work / medium / market / name) is a KeyError
_lv_dir = tempfile.mkdtemp(prefix="cm-lv-")
with open(os.path.join(_lv_dir, "lines.json"), "w", encoding="utf8") as f:
    f.write('[{"line": "rl_lv0000000001", "volumes": [{"number": "3"}], "source_url": "https://example.test/lv",'
            ' "checked": "2026-12-01"}]')
_saved_dir, corr.DIR = corr.DIR, _lv_dir
try:
    eq("a line-volumes entry's line is a corrected line", CM._corrected_lines(), {"rl_lv0000000001"})
except KeyError as err:
    eq("a line-volumes entry's line is a corrected line", "KeyError %s" % err, {"rl_lv0000000001"})
finally:
    corr.DIR = _saved_dir

# a join entry (2026-12-02) names two lines the corrections own: 4b2 must fold neither before 5b joins them
_j_dir = tempfile.mkdtemp(prefix="cm-join-")
with open(os.path.join(_j_dir, "lines.json"), "w", encoding="utf8") as f:
    f.write('[{"line": "rl_jf0000000001", "join_into": "rl_js0000000001", "source_url": "https://example.test/j",'
            ' "checked": "2026-12-02"}]')
_saved_dir, corr.DIR = corr.DIR, _j_dir
try:
    eq("a join entry's fragment and survivor are corrected lines", CM._corrected_lines(),
       {"rl_jf0000000001", "rl_js0000000001"})
finally:
    corr.DIR = _saved_dir

print()
if FAILS:
    print("%d FAILED: %s" % (len(FAILS), FAILS))
    sys.exit(1)
print("all comic medium tests passed")
