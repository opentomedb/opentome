#!/usr/bin/env python3
"""tier2/sanity.py (stage 6b, the corrections round 2026-11-23). Run: python3 tier2/test_sanity.py"""
import os, sqlite3, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sanity as S

FAILS = []
def eq(label, got, want):
    ok = got == want
    print(("  ok   " if ok else "  FAIL ") + label + ("" if ok else f"  got={got!r} want={want!r}"))
    if not ok: FAILS.append(label)

def fresh():
    db = sqlite3.connect(":memory:")
    db.executescript(open(os.path.join(os.path.dirname(HERE), "schema", "schema.sql")).read())
    db.execute("INSERT INTO work(id,primary_title,created_at,updated_at) VALUES('w','Sample Saga','x','x')")
    return db

def line(db, rid, market, lang):
    db.execute("INSERT INTO release_line(id,work_id,medium,market,language,created_at,updated_at) VALUES(?,?,'manga',?,?,'x','x')",
               (rid, "w", market, lang))

def vol(db, rid, num, isbn=None, date=None):
    db.execute("INSERT INTO volume(id,release_line_id,number,isbn13,release_date,release_date_precision,release_date_type,created_at,updated_at)"
               " VALUES(?,?,?,?,?,?,?,'x','x')", (f"v_{rid}_{num}", rid, str(num), isbn, date, "day" if date else None, "unknown"))

def held(db, vid, field):
    return [v for (v,) in db.execute("SELECT value FROM claim WHERE entity='volume' AND entity_id=? AND field=?", (vid, field))]

eq("isbn_market: 978-4 is Japan", S.isbn_market("9784065100912"), "JP")
eq("isbn_market: 979-10 is France", S.isbn_market("9791032704073"), "FR")
eq("isbn_market: 979-8 is the United States", S.isbn_market("9798765432109"), "EN")
eq("isbn_market: an unknown group is None", S.isbn_market("9789812345678"), None)
eq("isbn_market: Korea is not judged", S.isbn_market("9791161234567"), None)
eq("isbn_market: garbage is None", S.isbn_market("12"), None)

# --- A: a foreign registration group on a line --------------------------------------------------------------
db = fresh(); line(db, "rl_fr", "FR", "fr"); line(db, "rl_en", "EN", "en"); line(db, "rl_de", "DE", "de")
vol(db, "rl_fr", 1, "9781421506159"); vol(db, "rl_fr", 2, "9782723449618"); vol(db, "rl_en", 1, "9789812345678"); vol(db, "rl_en", 2, "9781421506159")
vol(db, "rl_de", 1, "9782889519873"); vol(db, "rl_de", 2, "9784065100912")
out = tempfile.mkdtemp()
rep = S.run(db, out)
eq("A: an English ISBN on a French line is held", db.execute("SELECT isbn13 FROM volume WHERE id='v_rl_fr_1'").fetchone(), (None,))
eq("A: the hold is a claim", held(db, "v_rl_fr_1", "isbn_held"), ["market:EN"])
eq("A: a French ISBN on the French line stays", db.execute("SELECT isbn13 FROM volume WHERE id='v_rl_fr_2'").fetchone(), ("9782723449618",))
eq("A: an unknown group stays", db.execute("SELECT isbn13 FROM volume WHERE id='v_rl_en_1'").fetchone(), ("9789812345678",))
eq("A: the English line keeps its English ISBN", db.execute("SELECT isbn13 FROM volume WHERE id='v_rl_en_2'").fetchone(), ("9781421506159",))
eq("A: a French-area ISBN on a German line stays (Kazé)", db.execute("SELECT isbn13 FROM volume WHERE id='v_rl_de_1'").fetchone(), ("9782889519873",))
eq("A: a Japanese ISBN on a German line is held", db.execute("SELECT isbn13 FROM volume WHERE id='v_rl_de_2'").fetchone(), (None,))
eq("A: counted", rep["isbn market"], 2)
eq("A: reported", any("v_rl_fr_1" in l and "market:EN" in l for l in open(os.path.join(out, "isbn-held.tsv"))), True)

# --- B: one ISBN on two volumes of a line: the lower number keeps it ----------------------------------------
db = fresh(); line(db, "rl", "EN", "en")
vol(db, "rl", 1, "9780316346115"); vol(db, "rl", 2, "9780316346122"); vol(db, "rl", 3, "9780316346139"); vol(db, "rl", 4, "9780316346122")
vol(db, "rl", 10, "9780316346184"); vol(db, "rl", "7.5", "9780316346184")
out = tempfile.mkdtemp(); rep = S.run(db, out)
eq("B: vol 4 loses the ISBN vol 2 carries", db.execute("SELECT isbn13 FROM volume WHERE id='v_rl_4'").fetchone(), (None,))
eq("B: vol 2 keeps it", db.execute("SELECT isbn13 FROM volume WHERE id='v_rl_2'").fetchone(), ("9780316346122",))
eq("B: the hold names the keeper", held(db, "v_rl_4", "isbn_held"), ["duplicate-of:2"])
eq("B: a fractional number sorts by value (7.5 keeps, 10 loses)",
   (db.execute("SELECT isbn13 FROM volume WHERE id='v_rl_7.5'").fetchone(), db.execute("SELECT isbn13 FROM volume WHERE id='v_rl_10'").fetchone()),
   (("9780316346184",), (None,)))
eq("B: counted", rep["isbn duplicate in line"], 2)

# --- D: an ISBN a library record refuted (tier1/bnf_witness.py wrote `isbn_refuted` at the enrichment) ------------
def refuted(db, vid, isbn, reason, ark="ark:/12148/cb1"):
    db.execute("INSERT INTO claim(entity,entity_id,field,value,source,source_url,licence,retrieved_at,via) "
               "VALUES('volume',?,'isbn_refuted',?,'opentome',?,'open','x','')", (vid, "%s|%s" % (isbn, reason), "https://catalogue.bnf.fr/" + ark))

isbn_of = lambda vid: db.execute("SELECT isbn13 FROM volume WHERE id=?", (vid,)).fetchone()[0]
db = fresh(); line(db, "rl", "FR", "fr")
vol(db, "rl", 1, "9782723400011"); vol(db, "rl", 2, "9782723400028"); vol(db, "rl", 3, "9782302002395"); vol(db, "rl", 4, "9782723400042")
vol(db, "rl", 5, "9782723400059"); vol(db, "rl", 6, "9782723400066")
refuted(db, "v_rl_3", "9782302002395", "series:Copper Wren")
refuted(db, "v_rl_4", "9782723400998", "series:Copper Wren")            # refuted at the enrichment, a different ISBN resolved since
refuted(db, "v_rl_5", "9782723400059", "series:Copper Wren")            # ... and one a correction set by hand
db.execute("INSERT INTO override(entity,entity_id,field,value,reason,author,created_at) VALUES('volume','v_rl_5','isbn13','9782723400059','x','x','x')")
out = tempfile.mkdtemp(); rep = S.run(db, out)
eq("D: the refuted ISBN is held", isbn_of("v_rl_3"), None)
eq("D: the hold is a claim that names the library's reason", held(db, "v_rl_3", "isbn_held"), ["library:series:Copper Wren"])
eq("D: the record that refuted it is still on file", held(db, "v_rl_3", "isbn_refuted"), ["9782302002395|series:Copper Wren"])
eq("D: another ISBN than the refuted one is not held", (isbn_of("v_rl_4"), held(db, "v_rl_4", "isbn_held")), ("9782723400042", []))
eq("D: an ISBN a correction set is never held", (isbn_of("v_rl_5"), held(db, "v_rl_5", "isbn_held")), ("9782723400059", []))
eq("D: counted", rep["isbn refuted by a library"], 1)
eq("D: reported", any("v_rl_3" in l and "9782302002395" in l and "library:series:Copper Wren" in l for l in open(os.path.join(out, "isbn-held.tsv"))), True)
rep2 = S.run(db, tempfile.mkdtemp())
eq("D: a second pass holds nothing more", (rep2["isbn refuted by a library"], isbn_of("v_rl_1")), (0, "9782723400011"))
db.execute("UPDATE volume SET isbn13='9782302002395' WHERE id='v_rl_3'")     # resolve wrote the claim back between two passes
eq("D: ... and holds it again once resolve has written it back", (S.run(db, tempfile.mkdtemp())["isbn refuted by a library"], isbn_of("v_rl_3")), (1, None))

# one ISBN on two rows: the library says it is the HIGHER row's, so B's "the lower row keeps it" must not run first
db = fresh(); line(db, "rl", "FR", "fr")
for n in range(1, 7):
    vol(db, "rl", n, "97827234000%02d" % n)
vol(db, "rl", 7, "9782302083349"); vol(db, "rl", 8, "9782302083349")
refuted(db, "v_rl_7", "9782302083349", "number:8")
rep = S.run(db, tempfile.mkdtemp())
eq("D before B: the row the library refuted loses the ISBN, the row it named keeps it",
   (isbn_of("v_rl_7"), isbn_of("v_rl_8")), (None, "9782302083349"))
eq("D before B: one hold, the library's", (held(db, "v_rl_7", "isbn_held"), held(db, "v_rl_8", "isbn_held"), rep["isbn duplicate in line"]),
   (["library:number:8"], [], 0))

# --- D, Japan: the registry refuted the ISBN (tier1/registry_witness.py wrote `isbn_refuted` under its source, openbd)
def registry_refuted(db, vid, isbn, title):
    db.execute("INSERT INTO claim(entity,entity_id,field,value,source,source_url,licence,retrieved_at,via) "
               "VALUES('volume',?,'isbn_refuted',?,'openbd',?,'noncommercial','x','')",
               (vid, "%s|series:%s" % (isbn, title), "https://api.openbd.jp/v1/get?isbn=" + isbn))

db = fresh(); line(db, "rl", "JP", "ja")
for n in range(1, 7):
    vol(db, "rl", n, "97840000001%02d" % n)
registry_refuted(db, "v_rl_3", "9784000000103", "カンテラ港 3")
registry_refuted(db, "v_rl_4", "9784000000999", "カンテラ港 4")          # refuted at the enrichment, a different ISBN resolved since
registry_refuted(db, "v_rl_5", "9784000000105", "カンテラ港 5")          # ... and one a correction set by hand
db.execute("INSERT INTO override(entity,entity_id,field,value,reason,author,created_at) VALUES('volume','v_rl_5','isbn13','9784000000105','x','x','x')")
out = tempfile.mkdtemp(); rep = S.run(db, out)
eq("D, registry: the refuted ISBN is held", isbn_of("v_rl_3"), None)
eq("D, registry: the hold is our own claim and does not repeat the registry's title (the evidence claim has it, "
   "under the registry's licence)",
   db.execute("SELECT value, source, licence FROM claim WHERE entity_id='v_rl_3' AND field='isbn_held'").fetchall(),
   [("registry:series", "opentome", "open")])
eq("D, registry: the registry's record is still on file, as the registry's",
   db.execute("SELECT value, source, licence FROM claim WHERE entity_id='v_rl_3' AND field='isbn_refuted'").fetchall(),
   [("9784000000103|series:カンテラ港 3", "openbd", "noncommercial")])
eq("D, registry: another ISBN than the refuted one is not held", (isbn_of("v_rl_4"), held(db, "v_rl_4", "isbn_held")), ("9784000000104", []))
eq("D, registry: an ISBN a correction set is never held", (isbn_of("v_rl_5"), held(db, "v_rl_5", "isbn_held")), ("9784000000105", []))
eq("D, registry: counted apart from the libraries'", (rep["isbn refuted by the registry"], rep["isbn refuted by a library"]), (1, 0))
eq("D, registry: the report names whose book it is",
   any("v_rl_3" in l and "9784000000103" in l and "registry:series:カンテラ港 3" in l for l in open(os.path.join(out, "isbn-held.tsv"), encoding="utf8")), True)
eq("D, registry: no claim in the commercially clean view quotes the registry",
   db.execute("SELECT COUNT(*) FROM clean_claim WHERE value LIKE '%カンテラ港%'").fetchone()[0], 0)
eq("D, registry: a second pass holds nothing more", S.run(db, tempfile.mkdtemp())["isbn refuted by the registry"], 0)
# a library's refutation is counted and worded as before
db = fresh(); line(db, "rl", "FR", "fr"); vol(db, "rl", 1, "9782723400011"); vol(db, "rl", 3, "9782302002395")
refuted(db, "v_rl_3", "9782302002395", "series:Copper Wren")
rep = S.run(db, tempfile.mkdtemp())
eq("D: a library's refutation beside it: counted and worded as before",
   (rep["isbn refuted by a library"], rep["isbn refuted by the registry"], held(db, "v_rl_3", "isbn_held")), (1, 0, ["library:series:Copper Wren"]))

# --- C: a year typo between its neighbours ------------------------------------------------------------------
db = fresh(); line(db, "rl", "JP", "ja")
vol(db, "rl", 4, date="2016-12-06"); vol(db, "rl", 5, date="2016-06-06"); vol(db, "rl", 6, date="2017-12-06")
vol(db, "rl", 10, date="2018-06-01"); vol(db, "rl", 11, date="2018-03-01"); vol(db, "rl", 12, date="2018-09-01")   # out of order, not a typo
vol(db, "rl", 20, date="2020-05-01"); vol(db, "rl", 21, date="2020-07-01")                                          # in order
out = tempfile.mkdtemp(); rep = S.run(db, out)
eq("C: the year typo is held", db.execute("SELECT release_date, release_date_precision FROM volume WHERE id='v_rl_5'").fetchone(), (None, None))
eq("C: the hold is a claim", held(db, "v_rl_5", "date_held"), ["year-typo:2016-06-06"])
eq("C: a genuine out-of-order date stays", db.execute("SELECT release_date FROM volume WHERE id='v_rl_11'").fetchone(), ("2018-03-01",))
eq("C: counted", (rep["date year typo"], rep["date out of order (reported)"]), (1, 1))
lines = open(os.path.join(out, "date-order.tsv")).read()
eq("C: both pairs are in the report", ("v_rl_5" in lines and "year-typo" in lines, "v_rl_11" in lines and "unresolved" in lines), (True, True))
eq("C: running again holds nothing more", S.run(db, out)["date year typo"], 0)

# --- C, the newest volume: announced for next January and typed with this year (the new-year slip) -----------
TODAY = "2026-12-07"
db = fresh()
for rid in ("rn", "ro", "rs", "rb", "rc", "rf"):
    line(db, rid, "JP", "ja")
vol(db, "rn", 40, date="2026-08-17"); vol(db, "rn", 41, date="2026-11-17"); vol(db, "rn", 42, date="2026-01-15")   # the slip
vol(db, "ro", 2, date="1996-06-22"); vol(db, "ro", 3, date="1996-02-22")                # long past: real, or not ours to judge
vol(db, "rs", 5, date="2026-04-28"); vol(db, "rs", 6, date="2027-04-27"); vol(db, "rs", 7, date="2026-10-27")     # the one before is the future one
vol(db, "rb", 18, date="2026-11-27"); vol(db, "rb", 19, date="2025-01-05")              # a year on is still in the past
vol(db, "rc", 7, date="2026-09-01"); vol(db, "rc", 8, date="2026-03-01"); vol(db, "rc", 9, date="2026-01-10")     # the one before is out of order itself
vol(db, "rf", 3, date="2026-11-17"); vol(db, "rf", 4, date="2027-01-15")                # typed right
out = tempfile.mkdtemp(); rep = S.run(db, out, today=TODAY)
date = lambda vid: db.execute("SELECT release_date, release_date_precision FROM volume WHERE id=?", (vid,)).fetchone()
eq("C: the newest volume dated before the one before it, a year on still to come: held", date("v_rn_42"), (None, None))
eq("C: ... the hold is a claim", held(db, "v_rn_42", "date_held"), ["year-typo:2026-01-15"])
eq("C: ... the volume before it keeps its date", date("v_rn_41"), ("2026-11-17", "day"))
eq("C: a newest volume out of order long ago stays", date("v_ro_3"), ("1996-02-22", "day"))
eq("C: a newest volume after a future-dated one stays (that one may be the slip)", date("v_rs_7"), ("2026-10-27", "day"))
eq("C: a newest volume a year would not bring past today stays", date("v_rb_19"), ("2025-01-05", "day"))
eq("C: a newest volume after one that is out of order itself stays", date("v_rc_9"), ("2026-01-10", "day"))
eq("C: a newest volume typed right stays", date("v_rf_4"), ("2027-01-15", "day"))
eq("C: the newest-volume slip is counted with the year typos, the rest reported",
   (rep["date year typo"], rep["date out of order (reported)"]), (1, 5))
lines = open(os.path.join(out, "date-order.tsv")).read()
eq("C: ... and in the report", [l.split("\t")[-1].strip() for l in lines.splitlines() if l.startswith("v_rn_42")], ["year-typo"])
eq("C: running again holds nothing more (newest volume)", S.run(db, out, today=TODAY)["date year typo"], 0)

# ... its bounds: numbered volumes only, more than a month apart, the window's edges, never a corrected date
db = fresh()
for rid in ("ss", "fr", "sp", "gp", "g0", "g1", "g2", "wf", "wp", "oc", "ob"):
    line(db, rid, "JP", "ja")
vol(db, "ss", 9, date="2026-02-01"); vol(db, "ss", 10, date="2026-09-17"); vol(db, "ss", "SS", date="2026-05-09")     # a special sorts last
vol(db, "fr", 9, date="2026-02-01"); vol(db, "fr", 10, date="2026-09-17"); vol(db, "fr", "10.5", date="2026-05-09")  # so does a half volume
vol(db, "sp", 41, date="2026-11-17"); vol(db, "sp", 42, date="2026-01-15"); vol(db, "sp", "SS", date="2025-05-01")   # the slip, a special after it
vol(db, "gp", 41, date="2026-03-01"); vol(db, "gp", "41.5", date="2026-11-17"); vol(db, "gp", 42, date="2026-01-15") # the one before is a half volume
vol(db, "g0", 1, date="2026-04-25"); vol(db, "g0", 2, date="2026-04-22")                # three days apart: out together
vol(db, "g1", 1, date="2026-04-25"); vol(db, "g1", 2, date="2026-03-25")                # 31 days: still a month
vol(db, "g2", 1, date="2026-04-25"); vol(db, "g2", 2, date="2026-03-24")                # 32 days
vol(db, "wf", 1, date="2026-06-01"); vol(db, "wf", 2, date="2025-12-07")                # a year on is today, not still to come
vol(db, "wp", 1, date="2026-12-07"); vol(db, "wp", 2, date="2026-02-01")                # the one before came out today
vol(db, "oc", 41, date="2026-11-17"); vol(db, "oc", 42, date="2026-01-15")              # the slip's shape, set by a correction
vol(db, "ob", 4, date="2016-12-06"); vol(db, "ob", 5, date="2016-06-06"); vol(db, "ob", 6, date="2017-12-06")   # the typo's shape, set by a correction
for vid, value in (("v_oc_42", "2026-01-15"), ("v_ob_5", "2016-06-06")):
    db.execute("INSERT INTO override(entity,entity_id,field,value,reason,author,created_at) VALUES('volume',?,'release_date',?,'checked','t','x')",
               (vid, value))
out = tempfile.mkdtemp(); rep = S.run(db, out, today=TODAY)
eq("C: a special after the numbered volumes is not the newest volume", date("v_ss_SS"), ("2026-05-09", "day"))
eq("C: a half volume is not judged as the newest", date("v_fr_10.5"), ("2026-05-09", "day"))
eq("C: the newest numbered volume is judged though a special sorts after it", date("v_sp_42"), (None, None))
eq("C: ... and the special after it is only reported", date("v_sp_SS"), ("2025-05-01", "day"))
eq("C: the newest volume is not judged against a half volume before it", date("v_gp_42"), ("2026-01-15", "day"))
eq("C: a newest volume days before the one before it stays (out together)", date("v_g0_2"), ("2026-04-22", "day"))
eq("C: 31 days before stays", date("v_g1_2"), ("2026-03-25", "day"))
eq("C: 32 days before is held", date("v_g2_2"), (None, None))
eq("C: a year on that is today, not still to come, stays", date("v_wf_2"), ("2025-12-07", "day"))
eq("C: the volume before out today counts as out", date("v_wp_2"), (None, None))
eq("C: a newest volume's date a correction set is never held", date("v_oc_42"), ("2026-01-15", "day"))
eq("C: nor is a corrected date between two neighbours", date("v_ob_5"), ("2016-06-06", "day"))
eq("C: the bounds, counted", (rep["date year typo"], rep["date out of order (reported)"]), (3, 9))

# ... and only when nothing else speaks against the year: a line already out of order elsewhere is no witness of a
# typo (two sub-series numbered as one line), and a volume a library dates in the typed year is out
db = fresh()
def says(vid, source, value, via="", field="release_date"):
    db.execute("INSERT INTO claim(entity,entity_id,field,value,source,source_url,licence,retrieved_at,via)"
               " VALUES('volume',?,?,?,?,'u','open','x',?)", (vid, field, value, source, via))
for rid in ("er", "ei", "eh", "lm", "ly", "ln", "lp", "lw", "lo"):
    line(db, rid, "JP", "ja")
vol(db, "er", 1, date="2024-05-01"); vol(db, "er", 2, date="2024-03-01"); vol(db, "er", 3, date="2024-08-01")     # an earlier pair, reported
vol(db, "er", 4, date="2026-11-17"); vol(db, "er", 5, date="2026-01-15")
vol(db, "ei", 1, date="2023-05-01"); vol(db, "ei", 2, date="2023-03-01")                                          # an earlier row, held in this pass
vol(db, "ei", 3, date="2026-11-17"); vol(db, "ei", 4, date="2026-01-15")
vol(db, "eh", 1, date="2023-05-01"); vol(db, "eh", 2); says("v_eh_2", "opentome", "year-typo:2023-03-01", field="date_held")   # ... in an earlier pass
vol(db, "eh", 3, date="2026-11-17"); vol(db, "eh", 4, date="2026-01-15")
for rid in ("lm", "ly", "ln", "lp", "lw", "lo"):
    vol(db, rid, 41, date="2026-11-17"); vol(db, rid, 42, date="2026-01-15")
says("v_lo_42", "opentome", "year-typo:2026-01-15", field="date_held")                      # its own hold, the date resolved again since
says("v_lm_42", "wikipedia", "2026-01-15", "en"); says("v_lm_42", "openbd", "2026-02")      # a library month in the typed year
says("v_ly_42", "wikipedia", "2026-01-15", "en"); says("v_ly_42", "openlibrary", "2026")    # a library year
says("v_ln_42", "wikipedia", "2026-01-15", "en"); says("v_ln_42", "openbd", "2027-01")      # the library says next year: the slip
says("v_lp_42", "publisher", "2026-01-15", "en")                                            # the article's row, citing the publisher's page
says("v_lw_42", "wikipedia", "2026-01-15", "en")
rep = S.run(db, tempfile.mkdtemp(), today=TODAY)
eq("C: a newest volume on a line with an earlier pair out of order stays", date("v_er_5"), ("2026-01-15", "day"))
eq("C: ... on a line with an earlier date held in this pass: stays", (date("v_ei_2"), date("v_ei_4")), ((None, None), ("2026-01-15", "day")))
eq("C: ... held in an earlier pass: stays", date("v_eh_4"), ("2026-01-15", "day"))
eq("C: a newest volume a library dates in the typed year (a month) stays", date("v_lm_42"), ("2026-01-15", "day"))
eq("C: ... a library year: stays", date("v_ly_42"), ("2026-01-15", "day"))
eq("C: a library dating it next year does not keep it", date("v_ln_42"), (None, None))
eq("C: the publisher's page an article's row cites is the article's word: held", date("v_lp_42"), (None, None))
eq("C: a date only the article gives is held", date("v_lw_42"), (None, None))
eq("C: a volume's own hold from an earlier pass does not keep its date (resolve runs between the passes)", date("v_lo_42"), (None, None))
rep2 = S.run(db, tempfile.mkdtemp(), today=TODAY)
eq("C: a second pass over those lines holds nothing more", (rep2["date year typo"], date("v_ei_4"), date("v_eh_4"), date("v_er_5")),
   (0, ("2026-01-15", "day"), ("2026-01-15", "day"), ("2026-01-15", "day")))

import datetime
T = datetime.datetime.now(datetime.timezone.utc).date()
ago = lambda n: (T - datetime.timedelta(days=n)).isoformat()
db = fresh(); line(db, "rn", "JP", "ja")
vol(db, "rn", 1, date=ago(20)); vol(db, "rn", 2, date=ago(220))
eq("C: without a given day the build's own day is read",
   (S.run(db, tempfile.mkdtemp())["date year typo"], date("v_rn_2")), (1, (None, None)))

print("\n%d failure(s)" % len(FAILS)); sys.exit(1 if FAILS else 0)
