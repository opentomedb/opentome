#!/usr/bin/env python3
"""tier1/bnf_witness.py -- the French national library as a witness against an article's ISBN (2026-12-07).
Run: python3 tier1/test_bnf_witness.py     (no network, invented series only)"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bnf_witness as W

FAILS = []
def eq(label, got, want):
    ok = got == want
    print(("  ok   " if ok else "  FAIL ") + label + ("" if ok else f"  got={got!r} want={want!r}"))
    if not ok: FAILS.append(label)


def xml(isbn="978-2-7234-0001-1", title="Lantern Harbor", h="Vol. 1", set_id="111", set_title="Lantern Harbor", v="1",
        authors=(("700", "Mori", "Aki"),), year="2014", ark="ark:/12148/cb000000001", record=True):
    if not record:
        return '<s:searchRetrieveResponse xmlns:s="http://www.loc.gov/zing/srw/"><s:numberOfRecords>0</s:numberOfRecords></s:searchRetrieveResponse>'
    f = lambda tag, subs: '<m:datafield tag="%s" ind1=" " ind2=" ">%s</m:datafield>' % (
        tag, "".join('<m:subfield code="%s">%s</m:subfield>' % (c, t) for c, t in subs if t is not None))
    fields = [f("010", [("a", isbn), ("b", "br.")]), f("100", [("a", "20140325d%s    m  y0frey50      ba" % year)] if year else []),
              f("200", [("a", title), ("b", "Texte imprimé"), ("h", h), ("f", "x")]), f("215", [("a", "1 vol. (196 p.)")])]
    if set_id or set_title:
        fields.append(f("461", [("0", set_id), ("t", set_title), ("v", v)]))
    fields += [f(tag, [("3", "1"), ("a", a), ("b", b), ("4", "070")]) for tag, a, b in authors]
    return ('<s:searchRetrieveResponse xmlns:s="http://www.loc.gov/zing/srw/"><s:records><s:record><s:recordData>'
            '<m:record xmlns:m="info:lc/xmlns/marcxchange-v2" id="%s">%s</m:record>'
            '</s:recordData></s:record></s:records></s:searchRetrieveResponse>' % (ark, "".join(fields)))


# ---- the record ------------------------------------------------------------------------------------------
r = W.parse_record(xml(), "9782723400011")
eq("record: the fields the witness reads",
   (r["ark"], r["own"], r["set_id"], r["set_title"], r["title"], r["number"], r["authors"], r["year"]),
   ("ark:/12148/cb000000001", True, "111", "Lantern Harbor", "Lantern Harbor", 1, ["mori aki"], "2014"))
eq("record: the raw fields the enrichment already used", (r["h"], r["extent"]), ("Vol. 1", "1 vol. (196 p.)"))
eq("record: no record", W.parse_record(xml(record=False), "9782723400011"), None)
eq("record: not XML", W.parse_record("<html>busy", "9782723400011"), None)
eq("record: nothing fetched", W.parse_record(None, "9782723400011"), None)
eq("record: the ISBN asked for is not the record's own", W.parse_record(xml(isbn="978-2-7234-0009-7"), "9782723400011")["own"], False)
eq("record: every author field, accents folded",
   W.parse_record(xml(authors=(("700", "Katō", "Kotono"), ("701", "Itō", "Sei"), ("702", "Lektor", "Lea"))), "9782723400011")["authors"],
   ["kato kotono", "ito sei", "lektor lea"])
eq("record: no set", W.parse_record(xml(set_id=None, set_title=None), "9782723400011")["set_id"], None)
eq("record: a set named but not numbered is keyed on its title",
   W.parse_record(xml(set_id=None, set_title="Lantern Harbor"), "9782723400011")["set_id"], "t:lantern harbor")
eq("record: no year", W.parse_record(xml(year=None), "9782723400011")["year"], None)

for h, v, want in (("Vol. 1", "1", 1), ("Tome 12", None, 12), ("12", "12", 12), ("T. 4", None, 4), ("Volume 7", "7", 7),
                   ("vol. 115", "15", None), ("Vol. 1-2", None, None), ("Saison 2, vol. 3", None, None), (None, "8", 8),
                   (None, None, None), ("Intégrale", None, None), ("Vol. 03", "3", 3)):
    eq("number: 200$h %r, 461$v %r" % (h, v), W.number_of(h, v), want)

eq("norm: accents, case, punctuation", W.norm("  L'Odyssée de  Kino !"), "l odyssee de kino")
eq("titles: equal after folding", W.match("Altaïr", {"altair"}), True)
eq("titles: a short title needs equality", W.match("Kingdom hearts", {"kingdom"}), False)
eq("titles: one continues the other from 8 characters, on a word boundary", W.match("Lantern Harbor II", {"lantern harbor"}), True)
eq("titles: ... either way round", W.match("Lantern Harbor", {"lantern harbor the lost years"}), True)
eq("titles: ... not inside a word", W.match("Lantern Harbors", {"lantern harbor"}), False)
eq("titles: nothing matches nothing", W.match(None, {"lantern harbor"}), False)


# ---- the judgement ---------------------------------------------------------------------------------------
def rec(set_id="111", set_title="Lantern Harbor", title="Lantern Harbor", number=None, authors=("mori aki",), year="2014",
        own=True, ark="ark:/1"):
    return {"ark": ark, "own": own, "set_id": set_id, "set_title": set_title, "title": title, "number": number,
            "authors": list(authors), "year": year, "h": None, "extent": None}

def line(n, special=None):
    """Volumes 1..n of one French line, each with its own record in the home set; special: {number: record or None}."""
    special = special or {}
    return [{"id": "v%d" % i, "number": str(i), "isbn": "97827234%05d" % i, "year": "2014",
             "rec": special[i] if i in special else rec(number=i)} for i in range(1, n + 1)]

TITLES = {"lantern harbor", "kantera minato"}
AUTHORS = {"mori", "aki"}
FOREIGN = rec(set_id="222", set_title="Copper Wren", title="Copper Wren", number=3, authors=("ito sei",))

eq("a clean line: nothing refuted", W.judge(line(6), TITLES, AUTHORS), {})
eq("another series' book among the line's volumes is refuted",
   W.judge(line(6, {3: FOREIGN}), TITLES, AUTHORS), {"v3": "series:Copper Wren"})
eq("... not when two of the line's volumes sit in that other set (a renamed or split series)",
   W.judge(line(6, {3: FOREIGN, 4: dict(FOREIGN, number=4)}), TITLES, AUTHORS), {})
eq("... not when its author is one of the home set's",
   W.judge(line(6, {3: dict(FOREIGN, authors=("mori aki",))}), TITLES, AUTHORS), {})
eq("... not when its authors are unknown", W.judge(line(6, {3: dict(FOREIGN, authors=())}), TITLES, AUTHORS), {})
eq("... not when the home set's authors are unknown",
   W.judge([dict(v, rec=dict(v["rec"], authors=[])) if v["id"] != "v3" else v for v in line(6, {3: FOREIGN})], TITLES, AUTHORS), {})
eq("... not when its set is titled like the work",
   W.judge(line(6, {3: dict(FOREIGN, set_title="Kantera Minato")}), TITLES, AUTHORS), {})
eq("... not when its own title continues the home set's title",
   W.judge(line(6, {3: dict(FOREIGN, title="Lantern Harbor : le guide")}), TITLES, AUTHORS), {})
eq("... not when the record does not carry the ISBN", W.judge(line(6, {3: dict(FOREIGN, own=False)}), TITLES, AUTHORS), {})
eq("a book outside any set is judged on its own title and author",
   W.judge(line(6, {3: dict(FOREIGN, set_id=None, set_title=None)}), TITLES, AUTHORS), {"v3": "series:Copper Wren"})

# the home: a set titled like the work, whatever its share; or three volumes and more than half of the recorded ones
UNTITLED = {"some other name"}
eq("home by title: one home volume is enough to refute the stranger",
   W.judge(line(2, {2: FOREIGN}), TITLES, AUTHORS), {"v2": "series:Copper Wren"})
eq("home by majority: three volumes of an unmatched set, more than half",
   W.judge(line(4, {3: FOREIGN}), UNTITLED, AUTHORS), {"v3": "series:Copper Wren"})
eq("no home: two volumes of an unmatched set are no majority", W.judge(line(3, {3: FOREIGN}), UNTITLED, AUTHORS), {})
eq("no home: a stranger that IS another catalogue work, with other authors, is refuted",
   W.judge(line(3, {3: FOREIGN}), UNTITLED, AUTHORS, foreign={"copper wren"}), {"v3": "series:Copper Wren"})
eq("no home: ... not when the work's own authors are unknown",
   W.judge(line(3, {3: FOREIGN}), UNTITLED, set(), foreign={"copper wren"}), {})
eq("no home: ... not when the work's author wrote it",
   W.judge(line(3, {3: FOREIGN}), UNTITLED, {"ito", "sei"}, foreign={"copper wren"}), {})
eq("no home: a single volume whose record is another catalogue work",
   W.judge([{"id": "v1", "number": "1", "isbn": "9782723400011", "year": "2014", "rec": FOREIGN}], TITLES, AUTHORS,
           foreign={"copper wren"}), {"v1": "series:Copper Wren"})
eq("no record at all: nothing to say",
   W.judge([dict(v, rec=None) for v in line(3)], TITLES, AUTHORS, foreign={"copper wren"}), {})

# the same series, another volume's ISBN: one ISBN on two rows, and the record says whose it is
def dup(n, a, b, owner, year="2014", **more):
    """A line of n volumes whose rows a and b both carry row a's ISBN; its record numbers it `owner`."""
    vols = line(n, dict({a: rec(number=owner, year=year), b: rec(number=owner, year=year)}, **more.get("special", {})))
    isbn = next(v["isbn"] for v in vols if v["id"] == "v%d" % a)
    return [dict(v, isbn=isbn) if v["id"] == "v%d" % b else v for v in vols]

eq("one ISBN on two rows: the row the record does not name is refuted", W.judge(dup(6, 4, 5, owner=5), TITLES, AUTHORS), {"v4": "number:5"})
eq("... whichever of the two it names", W.judge(dup(6, 4, 5, owner=4), TITLES, AUTHORS), {"v5": "number:4"})
eq("... two rows carrying each other's ISBN are both refuted",
   W.judge(line(6, {4: rec(number=5), 5: rec(number=4)}), TITLES, AUTHORS), {"v4": "number:5", "v5": "number:4"})
eq("a lone ISBN the record numbers differently is not refuted (a library typo and a wrong row look the same)",
   W.judge(line(6, {4: rec(number=5)}), TITLES, AUTHORS), {})
eq("... nor when the row it names carries no ISBN",
   W.judge([dict(v, isbn=None, rec=None) if v["id"] == "v5" else v for v in line(6, {4: rec(number=5)})], TITLES, AUTHORS), {})
eq("... nor when the number is outside the line (15 recorded as 115)", W.judge(dup(6, 4, 5, owner=115), TITLES, AUTHORS), {})
eq("one unexplained disagreement elsewhere in the line and nothing is refuted (the library numbers this edition its own way)",
   W.judge([dict(v, rec=rec(number=3)) if v["id"] == "v2" else v for v in dup(6, 4, 5, owner=5)], TITLES, AUTHORS), {})
eq("... not on a line with fewer than two records that agree with their rows", W.judge(dup(2, 1, 2, owner=2), TITLES, AUTHORS), {})
eq("... three volumes: the owner's row and one more agree", W.judge(dup(3, 1, 2, owner=2), TITLES, AUTHORS), {"v1": "number:2"})
eq("... not when the record's year is the refuted row's own and not the named row's (the record's number is the typo)",
   W.judge([dict(v, year="2016") if v["id"] == "v5" else v for v in dup(6, 4, 5, owner=5, year="2014")], TITLES, AUTHORS), {})
eq("... refuted when the years cannot tell the two rows apart", W.judge(dup(6, 4, 5, owner=5), TITLES, AUTHORS), {"v4": "number:5"})
eq("... refuted when the record's year is the named row's",
   W.judge([dict(v, year="2016") if v["id"] == "v5" else v for v in dup(6, 4, 5, owner=5, year="2016")], TITLES, AUTHORS), {"v4": "number:5"})
eq("... a record without a number says nothing", W.judge(dup(6, 4, 5, owner=None), TITLES, AUTHORS), {})
eq("... a volume numbered in words is never judged",
   W.judge(line(5) + [{"id": "vx", "number": "SS", "isbn": "9782723400002", "year": "2014", "rec": rec(number=2)}], TITLES, AUTHORS), {})
eq("... records outside the home say nothing about numbers",
   W.judge([dict(v, rec=dict(v["rec"], set_id="999", set_title="Copper Wren", title="Copper Wren")) if v["id"] in ("v4", "v5") else v
            for v in dup(6, 4, 5, owner=5)], TITLES, AUTHORS), {})

# ---- in the catalogue: refute() and the enrichment that calls it -----------------------------------------
import json, re, sqlite3, urllib.parse
import enrich_more as EM

def catalogue():
    db = sqlite3.connect(":memory:")
    db.executescript(open(os.path.join(os.path.dirname(HERE), "schema", "schema.sql"), encoding="utf8").read())
    for wid, title in (("w_lh", "Kantera Minato"), ("w_cw", "Copper Wren")):
        db.execute("INSERT INTO work(id,primary_title,created_at,updated_at) VALUES(?,?,'x','x')", (wid, title))
    db.execute("INSERT INTO work_title(work_id,language,title,kind) VALUES('w_lh','fr','Le Port','official')")
    db.execute("INSERT INTO claim(entity,entity_id,field,value,source,licence,retrieved_at) "
               "VALUES('work','w_lh','author','[\"Aki Mori\"]','wikipedia','facts_only','x')")
    for rid, wid, market in (("rl_fr", "w_lh", "FR"), ("rl_jp", "w_lh", "JP"), ("rl_lib", "w_cw", "FR")):
        db.execute("INSERT INTO release_line(id,work_id,medium,market,language,created_at,updated_at) VALUES(?,?,'manga',?,?,'x','x')",
                   (rid, wid, market, market.lower()))
    db.execute("INSERT INTO claim(entity,entity_id,field,value,source,licence,retrieved_at) "
               "VALUES('release_line','rl_fr','line_name','Lantern Harbor (Édition simple)','wikipedia','facts_only','x')")
    for rid, n, isbn in [("rl_fr", i, "97827234%05d" % i) for i in range(1, 5)] + [("rl_jp", 1, "9784000000017"), ("rl_lib", 1, "9782723400998")]:
        db.execute("INSERT INTO volume(id,release_line_id,number,isbn13,release_date,release_date_precision,release_date_type,created_at,updated_at)"
                   " VALUES(?,?,?,?,'2014-03-0%d','day','unknown','x','x')" % n, ("v_%s_%d" % (rid, n), rid, str(n), isbn))
    # a library-born French line: its volume already carries the library's own claims and is never looked up
    db.execute("INSERT INTO claim(entity,entity_id,field,value,source,licence,retrieved_at) "
               "VALUES('volume','v_rl_lib_1','isbn13','9782723400998','bnf','open','x')")
    return db

ANSWERS = {"97827234%05d" % i: xml(isbn="97827234%05d" % i, h="Vol. %d" % i, v=str(i), ark="ark:/12148/cb%d" % i) for i in (1, 2, 4)}
ANSWERS["9782723400003"] = xml(isbn="9782723400003", title="Copper Wren", h="Vol. 3", set_id="222", set_title="Copper Wren", v="3",
                               authors=(("700", "Itō", "Sei"),), ark="ark:/12148/cb3")
asked = []
def fake_fetch(url, interval=1.0):
    isbn = re.search(r"(97[89]\d{10})", urllib.parse.unquote(url)).group(1)
    asked.append(isbn)
    return ANSWERS.get(isbn)
EM._fetch_xml = fake_fetch

db = catalogue()
recs = {"v_rl_fr_%d" % i: W.parse_record(ANSWERS["97827234%05d" % i], "97827234%05d" % i) for i in range(1, 5)}
out = W.refute(db, recs, verbose=False)
eq("refute: the stranger, with its ISBN, the reason and the record",
   out, {"v_rl_fr_3": ("9782723400003", "series:Copper Wren", "ark:/12148/cb3")})
eq("refute: recorded as a claim of ours that points at the record",
   db.execute("SELECT value, source, source_url, licence FROM claim WHERE entity_id='v_rl_fr_3' AND field='isbn_refuted'").fetchall(),
   [("9782723400003|series:Copper Wren", "opentome", "https://catalogue.bnf.fr/ark:/12148/cb3", "open")])
eq("refute: the home is found through the line's own name, without its qualifier (the work's titles do not have it)",
   db.execute("SELECT title FROM work_title WHERE work_id='w_lh'").fetchall(), [("Le Port",)])

db = catalogue()
n, hit, ins = EM.enrich_bnf(db)
eq("enrich_bnf: every article-born French volume is looked up once, the library's own line is not",
   sorted(asked), ["97827234%05d" % i for i in range(1, 5)])
eq("enrich_bnf: the refuted ISBN is recorded",
   db.execute("SELECT entity_id, value FROM claim WHERE field='isbn_refuted'").fetchall(), [("v_rl_fr_3", "9782723400003|series:Copper Wren")])
eq("enrich_bnf: the record of another book gives the volume no page count and no number",
   db.execute("SELECT COUNT(*) FROM claim WHERE entity_id='v_rl_fr_3' AND source='bnf'").fetchone()[0], 0)
eq("enrich_bnf: the other volumes keep theirs",
   db.execute("SELECT entity_id, field, value FROM claim WHERE source='bnf' AND entity_id LIKE 'v_rl_fr_%' ORDER BY entity_id, field").fetchall(),
   [(v, f, x) for i in (1, 2, 4) for v, f, x in (("v_rl_fr_%d" % i, "page_count", "196"), ("v_rl_fr_%d" % i, "volume_number", "Vol. %d" % i))])
eq("enrich_bnf: its tally (volumes, records, claims)", (n, hit, ins), (4, 4, 6))

# Open Library's French pass: what it finds through a refuted ISBN is another book's
EM.ol_adopt = lambda *a, **k: None
EM.ol_needs_fetch = lambda isbn: False
EM.ol_entry = lambda isbn: {"publish_date": "2014", "number_of_pages": 200}
EM.enrich_openlibrary(db, market="FR")
eq("Open Library: nothing is claimed for the volume whose ISBN the library refuted",
   db.execute("SELECT COUNT(*) FROM claim WHERE entity_id='v_rl_fr_3' AND source='openlibrary'").fetchone()[0], 0)
eq("Open Library: the others are claimed as before",
   db.execute("SELECT COUNT(DISTINCT entity_id) FROM claim WHERE source='openlibrary' AND entity_id LIKE 'v_rl_fr_%'").fetchone()[0], 3)


print("\n%d FAILED: %s" % (len(FAILS), FAILS) if FAILS else "\nall bnf witness tests passed")
sys.exit(1 if FAILS else 0)
