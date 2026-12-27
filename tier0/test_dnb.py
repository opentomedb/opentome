"""Unit tests for the DNB stage (tier0/dnb_*.py, tier0/build_dnb.py). Run: python3 tier0/test_dnb.py

No network: synthetic MARC records shaped like the ones the 2026-09-24 spike read, an
in-memory catalogue built from schema/schema.sql, and DNB_OFFLINE=1 as a backstop.
"""
import datetime, json, os, sqlite3, sys, tempfile

os.environ["DNB_OFFLINE"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import dnb_marc as M
import dnb_link as L
import build_dnb as B

FAILS = []
Y = datetime.date.today().year


def eq(label, got, want):
    ok = got == want
    print(("  ok   " if ok else "  FAIL ") + label + ("" if ok else f"  got={got!r} want={want!r}"))
    if not ok:
        FAILS.append(label)


def rec(idn, *fields, year="2019", ann=False, parent=False):
    """A record: fields are (tag, [(code, value), ...])."""
    leader = "00000nam a22000008" if ann else "00000pam a2200000 "
    leader += "c" + ("a" if parent else "c") + "4500"
    leader = leader[:17] + ("8" if ann else " ") + leader[18:19] + ("a" if parent else "c") + leader[20:]
    return {"leader": leader, "cf": {"001": idn, "008": "190101s%s    gw ||||| |||| 00||||ger  " % year},
            "df": [(t, " ", " ", list(s)) for t, s in fields]}


JPN = ("041", [("a", "ger"), ("h", "jpn")])
MANGA = ("082", [("a", "741.5")])

# ---- parsing an SRU response -----------------------------------------------------------
XML = """<searchRetrieveResponse xmlns="http://www.loc.gov/zing/srw/"><numberOfRecords>1</numberOfRecords>
<records><record><recordData><record xmlns="http://www.loc.gov/MARC21/slim" type="Bibliographic">
<leader>00000pam a2200000 cc4500</leader><controlfield tag="001">1355602858</controlfield>
<controlfield tag="008">250207s2025    gw ||||| |||| 00||||ger  </controlfield>
<datafield tag="245" ind1="1" ind2="0"><subfield code="a">\x98Die\x9c Snowball earth</subfield>
<subfield code="n">8</subfield></datafield>
<datafield tag="773" ind1="0" ind2="8"><subfield code="q">18</subfield><subfield code="w">(DE-101)1272267156</subfield></datafield>
</record></recordData></record></records></searchRetrieveResponse>"""
rs = M.records(XML)
eq("records parsed", len(rs), 1)
eq("idn", M.idn(rs[0]), "1355602858")
eq("non-sort markers stripped", M.clean(M.first(rs[0], "245", "a")), "Die Snowball earth")
eq("773$w parent idn", M.parent_idns(rs[0]), ["1272267156"])
eq("year from 008", M.year(rs[0]), "2025")
eq("deposited record is not an announcement", M.is_announcement(rs[0]), False)

# ---- volume numbers ----------------------------------------------------------------------
for raw, want in (("1.", ("1", "int")), ("01", ("1", "int")), ("Vol. 3", ("3", "int")),
                  ("Band 12", ("12", "int")), ("[...]", (None, "none")), ("1 - 3", ("1-3", "range")),
                  ("7.5", ("7.5", "decimal")), ("Teil 2", ("2", "int")), ("# 7", ("7", "int")),
                  ("2. / [Aus dem Japan. von X]", ("2", "int")), ("Bd. 3. / [Textbearb.: Y]", ("3", "int")),
                  ("Númer 5", ("5", "int")), ("Song 2.", ("2", "int")), ("23 : Rubin und Saphir", ("23", "int")),
                  # a serial's component parts count "year,number" (2026-12-01): volume 25 of 2021, not 2021.25
                  ("2021,25", ("25", "int")), ("2024, 40.", ("40", "int")), ("7,5", ("7.5", "decimal"))):
    eq("canon_number %r" % raw, M.canon_number(raw), want)
r = rec("1", ("245", [("a", "Naruto"), ("n", "5")]), ("490", [("a", "Naruto"), ("v", "6")]))
eq("245$n wins over 490$v", M.volume_number(r)[:2], ("5", "int"))
r = rec("1", ("245", [("a", "Die Monster Mädchen – Band 21")]), ("490", [("a", "Die Monster Mädchen"), ("v", "21")]))
eq("the 245$a number when no 245$n (agrees with 490$v)", M.volume_number(r)[:2], ("21", "int"))
r = rec("1", ("245", [("a", "Car Crush 02")]))
eq("trailing number in 245$a", M.volume_number(r), ("2", "int", "title"))
eq("bare title strips it", M.bare_title(r), "Car Crush")
r = rec("1", ("245", [("a", "Kaiju No. 8 – Band 16 (Finale)")]))
eq("'Band N' inside 245$a", (M.volume_number(r)[:2], M.bare_title(r)), (("16", "int"), "Kaiju No. 8"))
r = rec("1", ("245", [("a", "Record of Ragnarok 11")]), ("490", [("a", "Record of Ragnarok"), ("v", "23")]))
eq("245$a is '<series> N' and 490$v disagrees: the title wins", M.volume_number(r)[:2], ("11", "int"))
r = rec("1", ("245", [("a", "No. 6")]), ("490", [("a", "No. 6"), ("v", "3")]))
eq("a title that ends in a number ('No. 6', $v 3): the series count", M.volume_number(r)[:2], ("3", "int"))
r = rec("1", ("245", [("a", "Auf in die Zone 7")]), ("490", [("a", "Toriko"), ("v", "33")]))
eq("a chapter title with a number (Toriko $v 33): the series count", M.volume_number(r)[:2], ("33", "int"))
# 245$b "Band N" (2026-12-02): Chinabooks' Heaven Official's Blessing manhua puts the number in the subtitle and its
# 490 has no $v -- volumes 5 and 7 shipped as one-volume lines numbered 1
r = rec("1", ("245", [("a", "Heaven Official's Blessing"), ("b", "Band 5 (Manhua)"), ("c", "Mo Xiang Tong Xiu")]),
        ("490", [("a", "Heaven Official's Blessing. Manhua von STARember")]))
eq("'Band N' opening 245$b when nothing else numbers the record", M.volume_number(r)[:2], ("5", "int"))
r = rec("1", ("245", [("a", "Naruto"), ("n", "4"), ("b", "Band 9")]))
eq("... 245$n still wins over it", M.volume_number(r)[:2], ("4", "int"))
for b in ("Band 1-3", "Band 1 – 3", "Vol. 2.5"):     # review minor: a range or a decimal is not volume N
    r = rec("1", ("245", [("a", "Some Series"), ("b", b)]))
    eq("245$b %r is not read as a volume number" % b, M.volume_number(r)[:2], (None, "none"))
r = rec("1", ("245", [("a", "Ein Roman"), ("b", "Die Saga in 3 Bänden")]))
eq("... a subtitle that only mentions a number is not a volume number", M.volume_number(r)[:2], (None, "none"))
r = rec("1", ("245", [("a", "Traum und Realität")]), ("490", [("a", "Action")]))
eq("490 without $v is an imprint, not a series", (M.series_statements(r), M.volume_number(r)[1]), ([], "none"))
# 2026-12-04 gap round: three shapes that numbered nothing (30 records the gap scan found) and one guard.
# 245$n "N.YYYY": the number, then the record's year (Noragami 'Bd. 22.2021', SHY 'Volume 1.2021' ... 'Volume 14.2023',
# Kaikan phrase '1.2004' ... '10.2007': counts that run on across years, so a volume number, not a month)
for n, y, want in (("Bd. 22.2021", "2021", ("22", "int", "245nyear")), ("Volume 1.2021", "2021", ("1", "int", "245nyear")),
                   ("Nr.2.2021", "2021", ("2", "int", "245nyear")), ("3.2005", "2005", ("3", "int", "245nyear")),
                   ("3.2005", "2004", ("3", "int", "245nyear")),          # one year off: catalogued at the turn
                   ("3.2005", "2019", (None, "none", None)),               # not this record's year
                   ("4.2007 - 20.2010", "2010", (None, "none", None))):    # a range of two such tokens: no number
    r = rec("1", ("245", [("a", "Kaikan phrase"), ("n", n)]), year=y)
    eq("245$n %r (008 year %s)" % (n, y), M.volume_number(r), want)
# 2026-12-07: 245$n "N (YYYY)" -- Egmont's print records (Color of happiness '8 (2021)', Atelier of witch hat '8 (2021)',
# Ameiro paradox '5 (2021)', Detektiv Conan 'Bd.99 (2021)'). Unread, the print record recovered for a published volume was
# "unnumbered" and pushed out the e-book that numbered it: the volume flipped out and back on alternate publishes.
for n, y, want in (("8 (2021)", "2021", ("8", "int", "245nyear")), ("Bd.99 (2021)", "2021", ("99", "int", "245nyear")),
                   ("5 (2021)", "2022", ("5", "int", "245nyear")),            # one year off
                   ("8 (2021)", "2015", (None, "none", None))):               # not this record's year
    r = rec("1", ("245", [("a", "Color of happiness"), ("n", n)]), year=y)
    eq("245$n %r (008 year %s)" % (n, y), M.volume_number(r), want)
eq("245$n '1.2' stays a decimal", M.volume_number(rec("1", ("245", [("a", "X"), ("n", "1.2")]))), ("1.2", "decimal", "245n"))
# 245$n a placeholder, the number in 245$p, sometimes starred (Venus capriccio, Mysterious honey, Poison city, Marriage toxin)
for p, want in ((" *3.*", "3"), ("*Bd. 2.", "2"), ("1*", "1"), ("*Vol. 2", "2"), ("4", "4")):
    r = rec("1", ("245", [("a", "Marriage toxin"), ("n", "[...]"), ("p", p)]))
    eq("245$n '[...]' + $p %r" % p, M.volume_number(r), (want, "int", "245p"))
for p in ("Die Geisel : die graphic novel zum Millionen-Seller von Capcom!", "Sonderbd.", "Fanbook"):
    r = rec("1", ("245", [("a", "Resident evil"), ("n", "[...]"), ("p", p)]))
    eq("245$p %r is a part title, not a number" % p, M.volume_number(r), (None, "none", None))
eq("245$p without a 245$n is not read", M.volume_number(rec("1", ("245", [("a", "Short story collection"), ("p", "4")]))),
   (None, "none", None))
# a format word after the title number stays unread (ruled 2026-12-04, review): every cached '... Light Novel 09
# HARDCOVER' has a numbered paperback twin, and a numbered hardcover with the lower IDN took the twin's number
# (Overlord 12, Kaleidoscope of Death 1) -- the hardcover's ISBN on the regular volume
r = rec("1", ("245", [("a", "Overlord Light Novel 09 HARDCOVER")]))
eq("'... 09 HARDCOVER' is not read as volume 9 of the regular line", M.volume_number(r), (None, "none", None))
# 'Band 21-25' in 245$a is a box of five volumes, not volume 21 (ONE-PUNCH MAN – Band 21-25 im Sammelschuber)
r = rec("1", ("245", [("a", "ONE-PUNCH MAN – Band 21-25"), ("b", "im Sammelschuber")]))
eq("'Band 21-25' in 245$a is a range, not volume 21", M.volume_number(r), (None, "none", None))

eq("NFD from DNB is NFC after parsing", M.first(M.records(XML.replace("Snowball earth", "Ma\u0308dchen"))[0], "245", "a"),
   "\x98Die\x9c M\u00e4dchen")
eq("an NFD 300$a still counts the unnumbered pages",
   M.pages(M.records(XML.replace("</record></recordData>",
        '<datafield tag="300"><subfield code="a">128 Seiten, 39 ungeza\u0308hlte Seiten</subfield></datafield>'
        '</record></recordData>'))[0]), 167)

# ---- pages -----------------------------------------------------------------------------------
for raw, want in (("158 Seiten", 158), ("180 Seiten, 10 ungezählte Seiten", 190), ("circa 200 Seiten", 200),
                  ("[192] S.", 192), ("192 S.", 192), ("96 ungezählte Seiten", 96), ("1 Band", None),
                  ("192, [8] S.", 200)):
    eq("pages %r" % raw, M.pages(rec("1", ("300", [("a", raw)]))), want)

# ---- dates -----------------------------------------------------------------------------------
eq("263 planned month", M.planned_month(rec("1", ("263", [("a", "202702")]))), "2027-02")
eq("263 bad month ignored", M.planned_month(rec("1", ("263", [("a", "202713")]))), None)
eq("announcement = leader/17 '8'", M.is_announcement(rec("1", ann=True)), True)

# ---- origin, classification -----------------------------------------------------------------------
eq("041$h jpn", M.origin_in_scope(rec("1", JPN)), True)
eq("041$h kor is out (the KR/CN round)", M.origin_in_scope(rec("1", ("041", [("a", "ger"), ("h", "kor")]))), False)
eq("no 041, 'aus dem Japanischen'", M.origin_in_scope(
    rec("1", ("245", [("a", "X"), ("c", "Autor ; aus dem Japanischen von Y")]))), True)
eq("no 041, 'aus dem Koreanischen'", M.origin_in_scope(
    rec("1", ("245", [("a", "X"), ("c", "Text: A ; aus dem Koreanischen von Y")]))), False)
eq("no 041, abbreviated 'Aus dem Japan.' is Japanese", M.origin_in_scope(
    rec("1", ("245", [("a", "Beck"), ("c", "Harold Sakuishi. [Aus dem Japan. von Claudia Peter]")]))), True)
eq("no 041, keyword Manhwa", M.origin_in_scope(rec("1", ("653", [("a", "Manhwa")]))), False)
eq("no 041, nothing said: unknown origin stays in scope (the linker decides)",
   M.origin_in_scope(rec("1", ("245", [("a", "X")]))), True)
eq("old DNB subject group 08 -> manga", M.classify(rec("1", ("082", [("a", "08")]))), "manga")
eq("'Starter Pack' is a bundle", M.classify(rec("1", MANGA, ("245", [("a", "Hatsu Haru Starter Pack")]))), "bundle")
# a 'Komplettpaket' is the whole series in one box (Resident Evil – Heavenly Island (Komplettpaket), Black Torch –
# Komplettpaket; the KAZÉ / Crunchyroll channel, 2026-12-04): before, only 'Komplettpack' was a bundle word
eq("'Komplettpaket' is a bundle",
   M.classify(rec("1", MANGA, ("245", [("a", "Resident Evil – Heavenly Island (Komplettpaket)")]))), "bundle")
eq("741.5 -> manga", M.classify(rec("1", MANGA)), "manga")
# an artbook named in the subtitle (2026-12-01): "Mondscheinbote : artbook" shipped as a series' German main line
eq("an extra named only in 245$b is an extra", M.classify(rec("1", MANGA, ("245", [("a", "Mondscheinbote"), ("b", "artbook")]))), "extra")
eq("a 245$b without an extra word stays manga", M.classify(rec("1", MANGA, ("245", [("a", "Mondscheinbote"), ("b", "Roman")]))), "manga")
# a volume WITH a bonus is a volume: "Mit Poster als Extra in der Erstauflage!", "1. Aufl., Erstaufl. mit Stickerseite"
# (10 records, 2026-12-01, a German Conan volume among them)
eq("a 250 bonus clause ('mit Poster ...') does not make a volume an extra",
   M.classify(rec("1", MANGA, ("245", [("a", "Mondscheinbote"), ("n", "3")]), ("250", [("a", "Mit Poster als Extra in der Erstauflage!")]))),
   "manga")
eq("... an extra word before the clause still does",
   M.classify(rec("1", MANGA, ("245", [("a", "Mondscheinbote")]), ("250", [("a", "Artbook-Ausgabe mit Schutzumschlag")]))), "extra")
eq("GND content 'Comic' -> manga", M.classify(rec("1", ("655", [("a", "Comic")]))), "manga")
eq("Thema FYS -> light novel", M.classify(rec("1", ("926", [("a", "FYS")]), ("926", [("a", "XAM")]))), "light_novel")
eq("XAM + 'Light Novel' keyword -> light novel (XAM != manga)",
   M.classify(rec("1", ("926", [("a", "XAMG")]), ("653", [("a", "Light Novel")]))), "light_novel")
eq("741.5 + 'Light Novel' keyword stays manga (an adaptation)",
   M.classify(rec("1", MANGA, ("653", [("a", "Light Novel")]))), "manga")
eq("XAM alone -> manga", M.classify(rec("1", ("926", [("a", "XAMH")]))), "manga")
eq("VLB-WN 2182 -> manga", M.classify(rec("1", ("653", [("a", "(VLB-WN)2182: Taschenbuch / Manga")]))), "manga")
eq("Malbuch -> extra", M.classify(rec("1", MANGA, ("245", [("a", "Kleine Katze Chi – Das Malbuch")]))), "extra")
eq("Bundle -> bundle", M.classify(rec("1", MANGA, ("245", [("a", "Naruto Bundle 1-3")]))), "bundle")
for t in ("Colette beschließt zu sterben Double Pack 01 & 02", "Kakegurui Doppelpack", "Naruto 3er-Pack",
          "Sailor Moon Schmuckbox", "DuskMaiden of Amnesia - Einsteigerset", "Frieren mit Dekorama",
          "Spy x Family 10 mit Acryl-Aufsteller"):
    eq("bundle: %s" % t, M.classify(rec("1", MANGA, ("245", [("a", t)]))), "bundle")
eq("bundle: 'Schuber' inside a word (250 Schuberauflage)",
   M.classify(rec("1", MANGA, ("250", [("a", "1. Schuberauflage")]))), "bundle")
for t in ("Card captor Sakura Tarot-Buch", "One Piece Guidebook"):
    eq("extra: %s" % t, M.classify(rec("1", MANGA, ("245", [("a", t)]))), "extra")
BOXI, OWN = "9783755504245", "9783770498574"
boxchild = rec("1", MANGA, ("020", [("a", BOXI), ("c", "Broschur in Behältnis")]), ("020", [("a", "3755504243")]))
eq("a record whose only ISBN is the box's (13 and 10 digit) is a box, not a volume",
   (M.isbns(boxchild), M.boxed(boxchild), M.classify(boxchild)), ([], True, "bundle"))
sold_in_box = rec("1", MANGA, ("020", [("a", BOXI), ("q", "Kassette 1"), ("c", ", in Schuber, kart.")]),
                  ("020", [("a", OWN), ("c", "kart.")]))
eq("a volume with its own ISBN that was also sold in a box keeps its own ISBN and is a volume",
   (M.isbns(sold_in_box), M.classify(sold_in_box)), ([OWN], "manga"))
allinone = rec("1", MANGA, ("020", [("a", "9783842082809"), ("c", "Broschur in Behältnis : EUR 50.00 (DE)")]),
               ("020", [("a", "3842082800")]), ("245", [("a", "Death note")]),
               ("250", [("a", "All-in-One Edition, 1. Auflage")]), ("300", [("a", "2394 Seiten"), ("c", "20 cm")]))
eq("a cased single book (no 773, 'N Seiten', no bundle text): its cased ISBN is its own, a volume",
   (M.isbns(allinone), M.boxed(allinone), M.classify(allinone)), (["9783842082809"], False, "manga"))
eq("a set record with 'N Bände' alone is not a box", M.box_parent(rec("1", ("300", [("a", "9 Bände")]), parent=True)), False)
eq("a set record 'in Behältnis' is a box",
   M.box_parent(rec("1", ("300", [("a", "9 Bände"), ("c", "18 cm, Behältnis 19 x 14 x 13 cm")]), parent=True)), True)
eq("no signal -> other", M.classify(rec("1", ("245", [("a", "Naokos Lächeln")]))), "other")
eq("250 Massiv -> edition", M.edition_marker(rec("1", ("250", [("a", "Massiv")]))), "massiv")
eq("no edition marker", M.edition_marker(rec("1", ("250", [("a", "1. Auflage")]))), None)
# Ultra Edition (2026-11-30): Altraverse's Slime reissue -- a set record with 250 "Ultra Edition" and the same title as
# the regular set shared its signature, so the two sets' overlapping numbers kept every loose regular-edition record
# from folding into the regular line (the 11-30 publish shipped them as a second main line).
eq("250 Ultra Edition -> edition", M.edition_marker(rec("1", ("250", [("a", "Ultra Edition")]))), "ultra")
eq("Ultra Edition in a series statement -> edition", M.edition_marker(rec("1", ("490", [("a", "Meine Wiedergeburt als Schleim. Ultra Edition"), ("v", "6")]))), "ultra")
eq("ultra alone is no edition", M.edition_marker(rec("1", ("245", [("a", "Ultraman 11")]))), None)
r = rec("1", ("100", [("a", "Oda, Eiichirō"), ("4", "aut")]), ("700", [("a", "Bockel, Antje"), ("4", "trl")]),
        ("700", [("a", "Dokico"), ("4", "edt")]))
eq("creators: translator and editor excluded", M.creators(r), ["Oda, Eiichirō"])
eq("original titles: 240, 245$b '='", M.original_titles(rec("1", ("240", [("a", "Wan pīsu")]),
   ("245", [("a", "One Piece"), ("b", "= Wan pīsu 2")]), ("245", [("b", "sexy | Harem")]))),
   ["Wan pīsu", "Wan pīsu 2"])


# ---- twins, dates, lines ----------------------------------------------------------------------
def vol(idn, num, isbn, series=None, parent=None, ann=False, year="2019", extra=()):
    f = [JPN, MANGA, ("245", [("a", series or "Snowball earth")] + ([("n", num)] if num else [])),
         ("264", [("b", "Altraverse GmbH")])]
    if isbn:
        f.append(("020", [("a", isbn)]))
    if parent:
        f.append(("773", [("w", "(DE-101)" + parent)]))
    return rec(idn, *(f + list(extra)), ann=ann, year=year)


I1, I2, I3 = "9783753935874", "9783753935881", "9783753935898"
recs = {r["cf"]["001"]: r for r in (
    vol("1300000001", "1", I1, parent="1200000000", ann=True),          # pre-publication record ...
    vol("1300000002", "1", I1, parent="1200000000"),                    # ... and its deposit copy
    vol("1300000003", "2", I2, parent="1200000000"),
    vol("1300000004", "3", I2, parent="1200000000"),                    # box-set ISBN shared by 2 and 3
)}
kept, drop = B.select(recs)
groups, boxset = B.twins(kept)
eq("twins merged by ISBN", len(groups), 3)
eq("box-set ISBN detected", boxset, {I2})
col = {r["cf"]["001"]: r for r in (vol("1310000001", "1", I3, parent="1210000000", series="Alpha"),
                                   vol("1310000002", "1", I3, parent="1220000000", series="Beta"))}
k2, _ = B.select(col)
g2, drop2 = B.twins(k2)
eq("one ISBN on records of two different sets with different titles: not twins, ISBN dropped",
   (len(g2), I3 in drop2), (2, True))
g1 = next(g for g in groups if g["num"] == "1")
eq("deposit copy is the primary", g1["primary"], "1300000002")
eq("box-set ISBN dropped from its volumes", sorted(g["isbn"] or "-" for g in groups if g["num"] in ("2", "3")), ["-", "-"])
eq("published year from the deposited record", g1["date"], ("2019", "year", "published"))


def m(r):
    return {"r": r, "ann": M.is_announcement(r)}


eq("announcement-only, 263 this year -> projected month",
   B.group_date([m(rec("1", ("263", [("a", "%d03" % Y)]), ann=True, year=str(Y)))]), ("%d-03" % Y, "month", "projected"))
eq("announcement-only, future year -> held back",
   B.group_date([m(rec("1", ("263", [("a", "%d02" % (Y + 1))]), ann=True, year=str(Y + 1)))])[0], "HELD")
old = datetime.date.today().replace(day=1) - datetime.timedelta(days=500)
eq("announcement-only, 263 more than 12 months past -> the date is dropped",
   B.group_date([m(rec("1", ("263", [("a", old.strftime("%Y%m"))]), ann=True, year=str(old.year)))]), None)
eq("announcement-only, no 263 -> undated",
   B.group_date([m(rec("1", ann=True, year=str(Y - 1)))]), None)

# 2026-12-18: DNB takes the 263 off an announcement while it catalogues the book, days or weeks before
# the record is finished and dated. 24 volumes went out undated on 12-17 and 17 more would have on 12-18.
KI = "9783000000017"
kept = {KI: "%d-12" % Y}
eq("announcement-only, the 263 gone, the last release dated the volume with a planned month -> the month is kept",
   B.group_date([m(rec("1", ann=True, year=str(Y)))], isbns=[KI], months=kept), ("%d-12" % Y, "month", "projected"))
eq("the same record, a volume the last release did not date that way -> undated, as before",
   B.group_date([m(rec("1", ann=True, year=str(Y)))], isbns=["9783000000024"], months=kept), None)
eq("a record that names a month again: its own month, not the kept one",
   B.group_date([m(rec("1", ("263", [("a", "%d11" % Y)]), ann=True, year=str(Y)))], isbns=[KI], months=kept),
   ("%d-11" % Y, "month", "projected"))
eq("a finished record: its year, not the kept month",
   B.group_date([m(rec("1", year=str(Y)))], isbns=[KI], months=kept), (str(Y), "year", "published"))
eq("a kept month more than 12 months past is dropped like any other plan",
   B.group_date([m(rec("1", ann=True, year=str(old.year)))], isbns=[KI], months={KI: old.strftime("%Y-%m")}), None)
eq("a record and a kept month of a later year: held back like any other plan",
   B.group_date([m(rec("1", ann=True, year=str(Y + 1)))], isbns=[KI], months={KI: "%d-01" % (Y + 1)})[0], "HELD")
eq("no list of kept months given, none set by a run: undated", B.group_date([m(rec("1", ann=True, year=str(Y)))], isbns=[KI]), None)
# review 2026-12-18: a book planned for one year and moved to the next keeps no month of the old year
eq("a kept month of another year than the record now states is not kept (a postponed book)",
   B.group_date([m(rec("1", ann=True, year=str(Y)))], isbns=[KI], months={KI: "%d-12" % (Y - 1)}), None)
eq("a record that states no year keeps no month", B.group_date([m(rec("1", ann=True, year="uuuu"))], isbns=[KI], months=kept), None)

km = os.path.join(tempfile.mkdtemp(), "carry.sqlite")
KM = sqlite3.connect(km)
KM.executescript("CREATE TABLE series (gcd_series_id INTEGER PRIMARY KEY, tome_id TEXT, language TEXT);"
                 "CREATE TABLE volumes (id INTEGER PRIMARY KEY, gcd_series_id INTEGER, isbn13 TEXT, release_date_raw TEXT,"
                 " release_date_precision TEXT, release_date_type TEXT, release_date_source TEXT);"
                 "INSERT INTO series VALUES(1, 'rl_a', 'de'); INSERT INTO series VALUES(2, 'rl_b', 'en');")
KM.executemany("INSERT INTO volumes VALUES(?,?,?,?,?,?,?)", [
    (1, 1, KI, "%d-12" % Y, "month", "projected", "dnb"),
    (2, 1, "9783000000024", str(Y), "year", "published", "dnb"),             # finished: nothing to keep
    (3, 1, "9783000000031", "%d-11" % Y, "month", "published", "wikipedia"),    # another source's month
    (4, 1, None, "%d-12" % Y, "month", "projected", "dnb"),                   # no ISBN to know it by
    (5, 2, "9781000000045", "%d-12" % Y, "month", "projected", "loc"),         # not a German line
])
KM.commit()
KM.close()
eq("carried_months: the German volumes the last release dates with DNB's planned month, by ISBN", B.carried_months(km), kept)
eq("carried_months: no last release", B.carried_months(None), {})
plain = os.path.join(tempfile.mkdtemp(), "plain.sqlite")
sqlite3.connect(plain).executescript("CREATE TABLE series (gcd_series_id INTEGER PRIMARY KEY, language TEXT);"
                                     "CREATE TABLE volumes (id INTEGER PRIMARY KEY, gcd_series_id INTEGER, isbn13 TEXT);")
eq("carried_months: a file without the date columns", B.carried_months(plain), {})
B.set_carried_months(km)
tw, _ = B.twins([{"r": rec("1", ann=True, year=str(Y)), "idn": "1", "medium": "manga", "num": "3", "numsrc": "245n",
                  "isbns": [KI], "ann": True, "parent": None}])
eq("a run that read the last release: the volume keeps its month", tw[0]["date"], ("%d-12" % Y, "month", "projected"))
eq("and the run can say which volumes kept one", B.KEPT_MONTHS, [KI])
B.set_carried_months(None)
tw, _ = B.twins([{"r": rec("1", ann=True, year=str(Y)), "idn": "1", "medium": "manga", "num": "3", "numsrc": "245n",
                  "isbns": [KI], "ann": True, "parent": None}])
eq("no last release: undated", tw[0]["date"], None)
eq("and nothing is counted as kept", B.KEPT_MONTHS, [])

parent = rec("1200000000", JPN, ("245", [("a", "Snowball earth")]), ("264", [("b", "Altraverse GmbH")]), parent=True)
more = {r["cf"]["001"]: r for r in (
    vol("1400000001", "4", "9783753935904", series="Snowball earth",
        extra=[("490", [("a", "Snowball earth"), ("v", "4")])]),              # series-keyed, folds into the parent
    vol("1400000002", "1", "9783753935911", series="Snowball earth",
        extra=[("490", [("a", "Snowball earth"), ("v", "1")]), ("250", [("a", "Deluxe Edition")])]),
    vol("99286450X", "1", "9783753935928", series="Snowball earth",
        extra=[("490", [("a", "Snowball earth"), ("v", "1")]), ("926", [("a", "FYS")])]),
)}
kept, _ = B.select(dict(recs, **more))
groups, _ = B.twins(kept)
lines = B.cluster(groups, {"1200000000": parent})
keys = sorted(lines)
eq("series cluster folds into the parent line; edition and medium stay apart",
   sorted((k, sorted(g["num"] for g in gs)) for k, gs in lines.items()),
   sorted([("dnb:1200000000", ["1", "2", "3", "4"]), ("dnb:1400000002", ["1"]), ("dnb:99286450X", ["1"])]))
eq("lowest IDN compares as a number ('99286450X' < '1400000002')",
   min(["1400000002", "99286450X"], key=B.idn_key), "99286450X")
eq("publisher family: KAZÉ = Crunchyroll = Pegasus = VIZ Media Switzerland",
   {B.pubkey(p) for p in ("KAZÉ Manga", "Crunchyroll Manga", "Pegasus Manga GmbH", "VIZ Media Switzerland SA")}, {"kaze"})


def kvol(idn, num, isbn, parent, pub):
    return rec(idn, JPN, MANGA, ("245", [("a", "Ragna Crimson"), ("n", num)]), ("264", [("b", pub)]),
               ("020", [("a", isbn)]), ("773", [("w", "(DE-101)" + parent)]))


def kpar(idn, pub):
    return rec(idn, JPN, ("245", [("a", "Ragna Crimson")]), ("264", [("b", pub)]), parent=True)


ks = {r["cf"]["001"]: r for r in (kvol("1800000001", "7", "9782889216796", "1700000100", "KAZÉ Manga"),
                                  kvol("1800000002", "13", "9782889216802", "1700000200", "Crunchyroll Manga"),
                                  kvol("1800000003", "16", "9782889216819", "1700000300", "Pegasus Manga"),
                                  kvol("1800000004", "7", "9783753936000", "1700000400", "KAZÉ Manga"))}
kp = {"1700000100": kpar("1700000100", "KAZÉ Manga"), "1700000200": kpar("1700000200", "Crunchyroll Manga"),
      "1700000300": kpar("1700000300", "Pegasus Manga"), "1700000400": kpar("1700000400", "KAZÉ Manga")}
kk, _ = B.select(ks)
kg, _ = B.twins(kk)
kl = B.cluster(kg, kp)
eq("one series across publisher rebrands (disjoint numbers) is one line; a set repeating a number stays apart",
   sorted((k, sorted(g["num"] for g in gs)) for k, gs in kl.items()),
   [("dnb:1700000100", ["13", "16", "7"]), ("dnb:1700000400", ["7"])])

# Announcement records join the line they name (2026-11-30). Altraverse's Slime Ultra Edition: the set record is
# titled like the regular set ("... in einer anderen Welt", 250 "Ultra Edition"), and the catalogue published its line
# under the volumes' series statement "Meine Wiedergeburt als Schleim. Ultra Edition"; the vol 6 announcement carries
# that statement and no 773, so its signature matched nothing and it built as a one-volume twin named like the set
# line. A loose cluster whose signature IS a carried set line's published name (same publisher family, medium,
# edition; disjoint numbers) joins that line.
upar = rec("1600000000", JPN, ("245", [("a", "Ragna Crimson in einer anderen Welt")]), ("250", [("a", "Ultra Edition")]),
           ("264", [("b", "Altraverse GmbH")]), parent=True)
ur = {r["cf"]["001"]: r for r in (
    vol("1600000001", "1", "9783753936017", series="Ragna Crimson in einer anderen Welt", parent="1600000000",
        extra=[("250", [("a", "Ultra Edition")])]),
    vol("1600000002", "2", "9783753936024", series="Ragna Crimson in einer anderen Welt", parent="1600000000",
        extra=[("250", [("a", "Ultra Edition")])]),
    vol("1600000006", "6", "9783753936031", series="Ragna Crimson in einer anderen Welt Ultra 06", ann=True, year=str(Y),
        extra=[("490", [("a", "Ragna Crimson. Ultra Edition"), ("v", "6")]), ("263", [("a", "%d12" % Y)])]),
)}
uk, _ = B.select(ur, {"1600000000": upar})
ug, _ = B.twins(uk)
ucl = B.cluster(ug, {"1600000000": upar})
eq("without a published name the announcement is a cluster of its own",
   sorted((k, sorted(g["num"] for g in gs)) for k, gs in ucl.items()),
   [("dnb:1600000000", ["1", "2"]), ("dnb:1600000006", ["6"])])
joined, made = B.join_published_names(dict(ucl), {"1600000000": upar}, {B._id("rl_", "dnb:1600000000"): "Ragna Crimson. Ultra Edition"})
eq("the announcement joins the carried set line its series statement names",
   sorted((k, sorted(g["num"] for g in gs)) for k, gs in joined.items()), [("dnb:1600000000", ["1", "2", "6"])])
eq("the join is recorded for the measure gate's reload", made, [("dnb:1600000006", "dnb:1600000000")])
eq("replay_joins repeats it from the record alone",
   sorted((k, sorted(g["num"] for g in gs)) for k, gs in B.replay_joins(dict(ucl), made).items()), [("dnb:1600000000", ["1", "2", "6"])])
# the id the set continues under is decided later (adopt_published_ids): the published name is found through the
# carried line holding the set's ISBNs, as it was live (rl_1161ec38bbfc <- dnb:142569733X)
joined_by_isbn, _ = B.join_published_names(dict(ucl), {"1600000000": upar}, {"rl_carried_ultra": "Ragna Crimson. Ultra Edition"},
                                           {"rl_carried_ultra": {"9783753936017", "9783753936024"}})
eq("the published name is the carried line's that holds the set's ISBNs",
   sorted((k, sorted(g["num"] for g in gs)) for k, gs in joined_by_isbn.items()), [("dnb:1600000000", ["1", "2", "6"])])
eq("another published name joins nothing",
   sorted(B.join_published_names(dict(ucl), {"1600000000": upar}, {B._id("rl_", "dnb:1600000000"): "Ragna Crimson"})[0]), ["dnb:1600000000", "dnb:1600000006"])
ur2 = dict(ur)
ur2["1600000006"] = vol("1600000006", "2", "9783753936031", series="Ragna Crimson in einer anderen Welt Ultra 02", ann=True, year=str(Y),
                        extra=[("490", [("a", "Ragna Crimson. Ultra Edition"), ("v", "2")]), ("263", [("a", "%d12" % Y)])])
uk2, _ = B.select(ur2, {"1600000000": upar})
ug2, _ = B.twins(uk2)
ucl2 = B.cluster(ug2, {"1600000000": upar})
eq("a number the set already has joins nothing (another edition, as cluster() rules)",
   sorted(B.join_published_names(dict(ucl2), {"1600000000": upar}, {B._id("rl_", "dnb:1600000000"): "Ragna Crimson. Ultra Edition"})[0]),
   ["dnb:1600000000", "dnb:1600000006"])
# ... unless the set holds that number only as an ISBN-less record (2026-12-01: a series' "Bd.100" placeholder, the
# loose second printing of vol 100 with its ISBN beside the vol 109 announcement; the children channel brought the
# placeholder in, and the clash left the two as a second line named like the series)
ur3 = dict(ur2)
ur3["1600000002"] = vol("1600000002", "2", None, series="Ragna Crimson in einer anderen Welt", parent="1600000000",
                        extra=[("250", [("a", "Ultra Edition")])])
ur3["1600000012"] = vol("1600000012", "2", "9783753936048", series="Ragna Crimson in einer anderen Welt", parent="1600000000",
                        extra=[("250", [("a", "Ultra Edition")])])      # and a jubilee edition of vol 2 with its own ISBN
uk3, _ = B.select(ur3, {"1600000000": upar})
ug3, _ = B.twins(uk3)
ucl3 = B.cluster(ug3, {"1600000000": upar})
eq("... a number the set holds as an ISBN-less record (the set announces that volume) joins: another printing of it",
   sorted((k, sorted(g["num"] for g in gs)) for k, gs in
          B.join_published_names(dict(ucl3), {"1600000000": upar}, {B._id("rl_", "dnb:1600000000"): "Ragna Crimson. Ultra Edition"})[0].items()),
   [("dnb:1600000000", ["1", "2", "2", "2"])])
ln, lost = B.shape_line("dnb:1200000000", lines["dnb:1200000000"], {"1200000000": parent})
eq("line named from the parent record", ln["name"], "Snowball earth")
eq("one volume per number", sorted(g["number"] for g in ln["vols"]), ["1", "2", "3", "4"])
dup = [vol("1500000001", "1", "9783753935935"), vol("1500000002", "1", "9783753935942")]
kept, _ = B.select({r["cf"]["001"]: r for r in dup})
groups, _ = B.twins(kept)
ln2, lost2 = B.shape_line("dnb:x", groups, {})
eq("duplicate number: lowest IDN kept, the other dropped",
   ([g["primary"] for g in ln2["vols"]], [f for _, f in lost2]), (["1500000001"], ["dropped_duplicate_number"]))
one = [rec("1600000001", JPN, MANGA, ("245", [("a", "Gogo monster")]), ("020", [("a", "9783956401237")]))]
kept, _ = B.select({r["cf"]["001"]: r for r in one})
groups, _ = B.twins(kept)
eq("an unnumbered one-shot is volume 1", B.shape_line("dnb:1600000001", groups, {})[0]["vols"][0]["number"], "1")
# A SERIAL record (leader/07 's': DNB's record for a whole series, no ISBN, 300 "Bände") is a series head like a
# multipart set record (2026-12-01): kept as a volume it became a fake ISBN-less "volume 1" line, and where volumes
# point at it (773) their cluster's key "dnb:<serial idn>" was the key of its own one-record cluster -- the write
# overwrote the volumes (8 series, 192 volumes) -- when the serial record is read after them
ser = rec("1659999999", JPN, MANGA, ("245", [("a", "Mondscheinbote")]), ("264", [("b", "Altraverse GmbH")]),
          ("300", [("a", "Bände")]))
ser["leader"] = ser["leader"][:7] + "s" + ser["leader"][8:]
eq("a serial record (leader/07 's') is a series head", M.is_parent(ser), True)
srecs = {r["cf"]["001"]: r for r in [vol("165000000%d" % n, str(n), "97837539350%02d" % n, series="Mondscheinbote",
                                           parent="1659999999") for n in (1, 2, 3)] + [ser]}
sparents = {k: r for k, r in srecs.items() if M.is_parent(r)}
skept, _ = B.select(srecs, sparents)
sgroups, _ = B.twins(skept)
scl = B.cluster(sgroups, sparents)
eq("a serial record's volumes are one line under its id, the record itself no volume",
   sorted((k, sorted(B._numbers(gs))) for k, gs in scl.items()), [("dnb:1659999999", ["1", "2", "3"])])
# the overwrite itself fails loudly now: a record that is a 773 target AND a kept volume (a parent fetched as a
# plain monograph) keys two clusters "dnb:<its idn>"
mono = rec("1669999999", JPN, MANGA, ("245", [("a", "Mondscheinbote")]), ("264", [("b", "Altraverse GmbH")]))
mrecs = {r["cf"]["001"]: r for r in [vol("166000000%d" % n, str(n), "97837539351%02d" % n, series="Mondscheinbote",
                                           parent="1669999999") for n in (1, 2)] + [mono]}
mkept, _ = B.select(mrecs, {})
mgroups, _ = B.twins(mkept)
try:
    B.cluster(mgroups, {"1669999999": mono})
    clash = None
except AssertionError as e:
    clash = str(e)
eq("two clusters on one line key fail the build instead of one overwriting the other",
   bool(clash and "dnb:1669999999" in clash), True)

# ---- channel 5: the e-book bridge (2026-12-01) -------------------------------------------------
# DNB holds no print record for some German volumes (one publisher's 2016-2021 print volumes, measured 2026-12-01:
# ~470 in 60 series) but does hold their e-book, whose 776 names the print edition's ISBN. The bridge turns such an
# e-book into the print volume it reproduces: the print ISBN, the e-book's number and pages, the e-book's year as a
# 'digital' date (the print came out no later), no set link (an e-book set is not the print set).
import dnb_enumerate as E
P1, P2, P3 = "9783770487370", "9783770487387", "9783770487394"
EB1, EB2 = "9783770490356", "9783770490363"
REPRO = [("i", "Elektronische Reproduktion von")]


def ebook(idn, num, eisbn, prints, rel=REPRO, year="2016", title="Snowball earth", parent=None):
    f = [MANGA, ("245", [("a", "%s %s" % (title, num) if num else title)]), ("264", [("b", "Altraverse.digital")]),
         ("300", [("a", "Online-Ressourcen, 192 Seiten")]), ("338", [("a", "Online-Ressource")])]
    if eisbn:
        f.append(("020", [("a", eisbn)]))
    for p_ in prints:
        f.append(("776", list(rel) + [("z", p_)]))
    if parent:
        f.append(("773", [("w", "(DE-101)" + parent)]))
    return rec(idn, *f, year=year)


eq("776 'Elektronische Reproduktion von' names the print ISBN", M.print_isbns(ebook("1", "2", EB1, [P1])), [P1])
eq("776 'Erscheint auch als' + 'Druck-Ausgabe' names the print ISBN",
   M.print_isbns(ebook("1", "2", EB1, [P1], rel=[("i", "Erscheint auch als"), ("n", "Druck-Ausgabe")])), [P1])
eq("776 to another online form is not a print ISBN",
   M.print_isbns(ebook("1", "2", EB1, [P1], rel=[("i", "Erscheint auch als"), ("n", "Online-Ausgabe")])), [])
eq("no 776: no print ISBN", M.print_isbns(ebook("1", "2", EB1, [])), [])
eq("776 $n 'Elektronische Reproduktion von' (after $i 'In Beziehung stehende Ressource') names the print ISBN",
   M.print_isbns(ebook("1", "2", EB1, [P1], rel=[("i", "In Beziehung stehende Ressource"),
                                                ("n", "Elektronische Reproduktion von")])), [P1])

eb = {r["cf"]["001"]: r for r in (
    ebook("1142271650", "86", EB1, [P1], parent="1142000000"),        # the e-book of a missing print volume
    ebook("1142271714", "87", EB2, [P2]),                               # its print volume is held
    ebook("1142271800", "88", None, [P3]), ebook("1142271801", "88", None, [P3]),   # two e-books, one print
    ebook("1142271900", "89", None, ["9783770487400"]), ebook("1142271901", "90", None, ["9783770487400"]),
    ebook("1142272000", "91", None, ["9783770487417", "9783770487424"]),          # two print ISBNs
)}
held87 = vol("1500000087", "87", P2, series="Snowball earth")
bridged, bt = E.bridge_ebooks(eb, {"1500000087": held87}, today=datetime.date(2026, 12, 1))
eq("bridge: only the e-books whose single print ISBN no record holds, one per print ISBN (the lowest IDN)",
   sorted(bridged), ["1142271650", "1142271800"])
eq("bridge: a print record an e-book names learns the e-book's number (the line's evidence, shape_line)",
   held87.get("ebook_nums"), ["87"])
named = ebook("1142272200", "93", None, ["9783770487448"])
named["df"].append(("776", " ", " ", [("i", "Erscheint auch als"), ("n", "Druck-Ausgabe"), ("w", "(DE-101)1100000093")]))
eq("bridge: an e-book naming its print record's DNB IDN (776 $w) bridges nothing -- DNB holds that record",
   (E.bridge_ebooks({"1142272200": named}, {}, today=datetime.date(2026, 12, 1))[0],
    E.bridge_ebooks({"1142272200": named}, {}, today=datetime.date(2026, 12, 1))[1]["bridge_print_in_dnb"]), ({}, 1))
# 2026-12-04 gap round: 776 read field by field (causes 1 and 3). Egmont's later e-books name their print record by
# $w alone (Delicious in Dungeon 11-14); Ajin 15's e-book names its print ISBN in one 776 and, in another, volume 16's
# print record by $w (a stray link) -- that $w used to block the bridge.
DRUCK = [("i", "Erscheint auch als"), ("n", "Druck-Ausgabe")]
ONLINE = [("i", "Erscheint auch als"), ("n", "Online-Ausgabe")]


def w776(r, idn, rel=DRUCK):
    r["df"].append(("776", " ", " ", list(rel) + [("w", "(DE-101)" + idn)]))
    return r


eq("print_idns: the DNB IDNs a print-form 776 names; link_idns: every 776's",
   (M.print_idns(w776(w776(ebook("1", "2", EB1, []), "1100000001"), "1100000002", ONLINE)),
    M.link_idns(w776(w776(ebook("1", "2", EB1, []), "1100000001"), "1100000002", ONLINE))),
   (["1100000001"], ["1100000001", "1100000002"]))
D = datetime.date(2026, 12, 1)
p11 = vol("1245946161", "11", "9783770400011", series="Delicious in Dungeon")
e11 = w776(ebook("1265926360", "11", "9783864587276", [], title="Delicious in Dungeon"), "1245946161")
got, t_ = E.bridge_ebooks({"1265926360": e11}, {"1245946161": p11}, today=D)
eq("bridge: a print-form $w to a print record of the run with the e-book's number is evidence (teaches ebook_nums)",
   (got, p11.get("ebook_nums"), t_["bridge_print_w"]), ({}, ["11"], 1))
p16 = vol("120871967X", "16", "9783770426140", series="AJIN - Demi-Human")
e15 = w776(ebook("1217973214", "15", "9783864584053", ["9783770426133"], rel=DRUCK, title="AJIN - Demi-Human"),
           "120871967X")
got, t_ = E.bridge_ebooks({"1217973214": e15}, {"120871967X": p16}, today=D)
eq("bridge: a $w to a print record of ANOTHER number (stray) no longer blocks the $z bridge",
   (sorted(got), [M.isbns(x) for x in got.values()], t_["bridge_stray_w"], p16.get("ebook_nums")),
   (["1217973214"], [["9783770426133"]], 1, None))
p16z = vol("120871967X", "16", "9783770426133", series="AJIN - Demi-Human")
eq("... but not when that record holds the $z ISBN itself (the link is consistent; the numbers disagree)",
   E.bridge_ebooks({"1217973214": e15}, {"120871967X": p16z}, today=D)[0], {})
e15o = w776(ebook("1217973214", "15", "9783864584053", ["9783770426133"], rel=DRUCK, title="AJIN - Demi-Human"),
            "120871967X", ONLINE)
got, t_ = E.bridge_ebooks({"1217973214": e15o}, {"120871967X": p16}, today=D)
eq("... nor when the $w is in a 776 to another online form (only a print link can be stray)",
   (got, t_["bridge_print_in_dnb"]), ({}, 1))
e15n = w776(ebook("1217973214", None, "9783864584053", ["9783770426133"], rel=DRUCK, title="AJIN - Demi-Human"),
            "120871967X")
eq("... nor when the e-book has no number to compare",
   E.bridge_ebooks({"1217973214": e15n}, {"120871967X": p16}, today=D)[0], {})
# 2026-12-04 gap round (cause 6): Egmont ends series with a bundle ('Infection - Bundle 25-27', 'Abschlussbundle /
# Enthält die Bände 12 bis 14') and no single-volume print record; each volume's e-book names the bundle by $z or $w.
# A volume the bundle's title covers and an e-book numbers becomes a member: no ISBN (the bundle's names three volumes),
# no set link, no date of its own; bridged, so a print record of the same number wins and the line's evidence rule holds.
for a, b, want in (("Infection - Bundle 25-27", None, {"25", "26", "27"}),
                   ("Vampire Dormitory - Abschlussbundle", "Enthält die Bände 12 bis 14", {"12", "13", "14"}),
                   ("High Rise Invasion Abschluss-Bundle", "enthält die Bände 19, 20 und 21", {"19", "20", "21"}),
                   ("Kaiju No. 8 - Bundle 1-3", None, {"1", "2", "3"}),
                   ("X Bundle 1-12", None, None),                     # wider than an Abschlussbundle: not read
                   ("Ein Bundle", None, None), ("Infection 25", None, None)):
    eq("bundle_range %r %r" % (a, b), M.bundle_range(rec("1", ("245", [("a", a)] + ([("b", b)] if b else [])))), want)
BUN = "9783755502418"
bun = rec("1286122333", JPN, MANGA, ("245", [("a", "Infection - Bundle 25-27")]), ("020", [("a", BUN)]), ann=True,
          year="2024")
eq("the bundle record is a bundle", M.classify(bun), "bundle")
bundle_ebooks = {r["cf"]["001"]: r for r in (
    ebook("1318259215", "25", "9783987881312", [BUN], rel=DRUCK, title="Infection", year="2024"),        # $z
    ebook("1318259299", "25", "9783987881399", [BUN], rel=DRUCK, title="Infection", year="2024"),        # a second 25
    w776(ebook("1318259584", "27", "9783987881329", [], title="Infection", year="2024"), "1286122333"),  # $w
    ebook("1318259999", "31", "9783987881336", [BUN], rel=DRUCK, title="Infection", year="2024"),        # out of range
)}
got, t_ = E.bridge_ebooks(bundle_ebooks, {"1286122333": bun}, today=D)
eq("bundle: one member per covered number an e-book names (the lowest IDN), by $z or $w; not 31",
   sorted(got), ["1318259215", "1318259584"])
eq("bundle: a member has no ISBN, no set link, is bridged and names its bundle; the bundle learns no number",
   ([(M.isbns(x), M.parent_idns(x), x.get("ebook"), x.get("bundle"), M.volume_number(x)[0]) for _, x in sorted(got.items())],
    bun.get("ebook_nums"), t_["bundle_members"]),
   ([([], [], True, "1286122333", "25"), ([], [], True, "1286122333", "27")], None, 2))
mem = got["1318259215"]
eq("bundle: a member is dated like every bridged volume -- its e-book's year, typed 'digital' (never the bundle's)",
   B.group_date([dict(m(mem), r=mem)]), ("2024", "year", "digital"))
eq("bundle: select keeps a member (no ISBN, so no print record can be 'its')",
   [v["idn"] for v in B.select({"1318259215": mem})[0]], ["1318259215"])
late = ebook("1142272300", "94", None, ["9783770487455"])
late["cf"]["008"] = "251201" + late["cf"]["008"][6:]
eq("bridge: the age is reckoned from the newest record DNB returned (a rebuild of one cache is the same any day)",
   sorted(E.bridge_ebooks({"1142271650": ebook("1142271650", "86", EB1, [P1]), "1142272300": late}, {})[0]),
   ["1142271650"])
young = ebook("1142272100", "92", None, ["9783770487431"])
young["cf"]["008"] = "260415" + young["cf"]["008"][6:]
eq("bridge: an e-book catalogued less than BRIDGE_MIN_AGE_DAYS ago waits for legal deposit",
   (E.bridge_ebooks({"1142272100": young}, {}, today=datetime.date(2026, 12, 1))[0],
    E.bridge_ebooks({"1142272100": young}, {}, today=datetime.date(2027, 3, 1))[0] != {}), ({}, True))
b1 = bridged["1142271650"]
eq("bridge: the print ISBN replaces the e-book's; pages read; no set link; marked; source record untouched",
   (M.isbns(b1), M.pages(b1), M.parent_idns(b1), b1.get("ebook"), M.isbns(eb["1142271650"])),
   ([P1], 192, [], True, [EB1]))
eq("bridge: the e-book imprint's '.digital' is the print publisher's name", M.publisher(b1), "Altraverse")
eq("bridge tally", (bt["bridge_print_held"], bt["bridge_ambiguous"], bt["bridged"]), (1, 3, 2))

eq("recovery still asks DNB for a published ISBN that only a bridged record holds",
   E.recover_carried({"1142271650": b1}, {P1}, verbose=False)[1]["recover_missing"], 1)
# a print record of the same ISBN (a carried-ISBN recovery after the bridge ran) wins: the bridged one is dropped
pr = vol("1500000001", "86", P1, series="Snowball earth")
bk, bd = B.select({"1500000001": pr, "1142271650": b1})
eq("select: a bridged record whose print ISBN a print record holds is dropped",
   ([v["idn"] for v in bk], bd["ebook_print_held"]), (["1500000001"], 1))
eq("a bridged volume's date is the e-book's year, typed 'digital'",
   B.group_date([dict(m(b1), r=b1)]), ("2016", "year", "digital"))
# the line key never comes from a bridged record while a print record is in the cluster (ids are source data
# of the print line; an e-book IDN can be the lowest)
lk, _ = B.select({"1500000001": vol("1500000001", "85", "9783770487363", series="Snowball earth"),
                  "1142271650": b1})
lg, _ = B.twins(lk)
lcl = B.cluster(lg, {})
eq("cluster: a print and a bridged volume of one title are one line, keyed by the print record",
   sorted((k, sorted(B._numbers(gs))) for k, gs in lcl.items()), [("dnb:1500000001", ["85", "86"])])
# a number clash inside a line: the print record wins whatever the IDNs
ck, _ = B.select({"1500000001": vol("1500000001", "86", "9783770487363", series="Snowball earth"),
                  "1142271650": b1})
cg, _ = B.twins(ck)
cln, clost = B.shape_line("dnb:1500000001", cg, {})
eq("shape_line: a print record keeps its number; the bridged volume (no evidence here) never reaches numbering",
   ([v["primary"] for v in cln["vols"]], [(g["primary"], f) for g, f in clost]),
   (["1500000001"], [("1142271650", "dropped_bridge_unconfirmed")]))


# A bridged volume stays only in a line whose e-books are shown to mirror it: at least BRIDGE_MIN_AGREE of the
# line's print volumes have an e-book naming them under the SAME number, and none under another (measured
# 2026-12-01 over the pairs DNB holds both of: an e-book's own title can found a second line -- 'Kakegurui - Das
# Leben ist ein Spiel 01' -- and its own numbering can differ -- 'E-Manga 26' is print 13)
def proven(nums, extra=(), bridged_rec=None):
    pv = []
    for n, en in nums:
        r = vol("15000001%02d" % int(n), n, "97837704880%02d" % int(n), series="Snowball earth")
        if en:
            r["ebook_nums"] = [en]
        pv.append(r)
    rs = {r["cf"]["001"]: r for r in pv + [bridged_rec or b1] + list(extra)}
    k_, _ = B.select(rs)
    g_, _ = B.twins(k_)
    (key_, gs_), = B.cluster(g_, {}).items()
    return B.shape_line(key_, gs_, {})


ln_, lost_ = proven([("84", "84"), ("85", "85")])
eq("a bridged volume stays in a line where two print volumes' e-books carry their numbers",
   sorted(v["number"] for v in ln_["vols"]), ["84", "85", "86"])
# a bundle member (2026-12-04) goes through the same rule, keeps no ISBN, and is dated as a bridged volume
mem86 = E.bridge_ebooks({"1142271650": ebook("1142271650", "86", EB1, [BUN], rel=DRUCK)},
                        {"1286100000": rec("1286100000", JPN, MANGA, ("245", [("a", "Snowball earth - Bundle 86-88")]),
                                           ("020", [("a", BUN)]))}, today=D)[0]["1142271650"]
ln_, lost_ = proven([("84", "84"), ("85", "85")], bridged_rec=mem86)
eq("a bundle member stays in a line whose e-books are shown to mirror print, with no ISBN, dated 'digital'",
   [(v["number"], v.get("isbn"), v.get("date")) for v in ln_["vols"] if v["number"] == "86"],
   [("86", None, ("2016", "year", "digital"))])
ln_, lost_ = proven([("84", "84"), ("85", None)])
eq("one confirming pair is not enough: the bridged volume is dropped, unconfirmed",
   (sorted(v["number"] for v in ln_["vols"]), [f for _, f in lost_]), (["84", "85"], ["dropped_bridge_unconfirmed"]))
ln_, lost_ = proven([("83", "83"), ("84", "84"), ("85", "170")])
eq("an e-book numbered otherwise than its print twin disproves the line: dropped",
   [f for _, f in lost_], ["dropped_bridge_unconfirmed"])
eq("... and the dropped e-book's own title is no title of the line",
   any("86" in t for t in ln_["titles"]), False)
# a bridged volume adds a volume and nothing else: the line's name, titles and authors stay the print records'
# (2026-12-01: an e-book's series statement '<Title Cased>' renamed a print line read '<title lower-cased>')
b490 = dict(b1, df=b1["df"] + [("490", " ", " ", [("a", "Snowball Earth"), ("v", "86")])])
ln_, _ = proven([("84", "84"), ("85", "85")], bridged_rec=b490)
eq("a bridged volume's series statement neither names the line nor becomes a title of it",
   (ln_["name"], "Snowball Earth" in ln_["titles"], sorted(v["number"] for v in ln_["vols"])),
   ("Snowball earth", False, ["84", "85", "86"]))
# a print record keeps its number against a bridged volume even when it is a limited edition or an announcement,
# and keeps it when the line's evidence fails (the evidence is decided before numbers are)
lim = vol("1500000186", "86", "9783770488186", series="Snowball earth", ann=True, year=str(Y))
ln_, lost_ = proven([("84", "84"), ("85", "85")], extra=[lim])
eq("a print announcement keeps its number against a bridged volume",
   [(v["number"], v["primary"]) for v in ln_["vols"] if v["number"] == "86"], [("86", "1500000186")])
ln_, lost_ = proven([("84", "84"), ("85", None)], extra=[lim])
eq("... and still ships when the line's evidence fails (it was never deduplicated away)",
   ([(v["number"], v["primary"]) for v in ln_["vols"] if v["number"] == "86"], [f for _, f in lost_]),
   ([("86", "1500000186")], ["dropped_bridge_unconfirmed"]))
# a print volume confirms when an e-book names it under its own number, whatever else names it (DNB slips: print 1
# named by e-books 1 and 12); a line is proven at 4 agreeing per disagreeing pair or better
ln_, _ = proven([("82", "82"), ("83", "83"), ("84", "84"), ("85", "85")])
p84 = vol("1500000184", "81", "9783770488181", series="Snowball earth")
p84["ebook_nums"] = ["81", "18"]
ln2_, _ = proven([("84", "84"), ("85", "85")], extra=[p84])
eq("a print volume named by two e-books, one under its own number, confirms", "86" in [v["number"] for v in ln2_["vols"]], True)
bad = vol("1500000180", "80", "9783770488180", series="Snowball earth")
bad["ebook_nums"] = ["160"]
ln3_, _ = proven([("82", "82"), ("83", "83"), ("84", "84"), ("85", "85")], extra=[bad])
eq("one slip among four agreeing pairs keeps the line proven", "86" in [v["number"] for v in ln3_["vols"]], True)
bo_k, _ = B.select({"1142271650": b1})
bo_g, _ = B.twins(bo_k)
(bo_key, bo_gs), = B.cluster(bo_g, {}).items()
bo_ln, bo_lost = B.shape_line(bo_key, bo_gs, {})
eq("a line of bridged volumes only has no evidence: no volumes", (bo_ln["vols"], [f for _, f in bo_lost]),
   ([], ["dropped_bridge_unconfirmed"]))
cc = sqlite3.connect(":memory:")
cc.executescript(open(os.path.join(ROOT, "schema", "schema.sql"), encoding="utf8").read())
B._volume_claims(cc.cursor(), "v_x", dict(B.group_of([{"r": b1, "idn": "1142271650", "ann": False, "num": "86",
                                                          "numsrc": "title", "medium": "manga", "isbns": [P1],
                                                          "parent": None}], set()), number="86"))
eq("a bridged volume's year is a release_date claim from the e-book's DNB record",
   cc.execute("SELECT value, source_url FROM claim WHERE entity_id='v_x' AND field='release_date'").fetchone(),
   ("2016", "https://d-nb.info/1142271650"))

# ---- linker ----------------------------------------------------------------------------------
cat = sqlite3.connect(":memory:")
cat.executescript(open(os.path.join(ROOT, "schema", "schema.sql"), encoding="utf8").read())
T = "2026-01-01"
for wid, title in (("w_op", "One Piece"), ("w_opher", "One Piece: Heroines"), ("w_gs", "Goblin Slayer"),
                   ("w_sa1", "Shadow Star"), ("w_sa2", "Narutaru"), ("w_long", "Overpowered and Underpaid: An OP Swordmaster"),
                   ("w_se", "Snowball Earth")):
    cat.execute("INSERT INTO work(id,primary_title,created_at,updated_at) VALUES(?,?,?,?)", (wid, title, T, T))
cat.execute("INSERT INTO work_title VALUES('w_op','ja','Wan Pīsu','official')")
cat.execute("INSERT INTO work_title VALUES('w_sa1','en','Narutaru','official')")
cat.execute("INSERT INTO work_title VALUES('w_gs','en','Priestess','alias')")
for wid, who in (("w_op", "Eiichiro Oda"), ("w_gs", "Kumo Kagyu"), ("w_long", "Mikoto Takano"),
                 ("w_se", "Yuhiro Tsujitsugu")):
    cat.execute("INSERT INTO claim VALUES('work',?,'author',?,'wikipedia',NULL,'facts_only',?,'')", (wid, json.dumps([who]), T))
# Detective Conan (2026-12-01): the franchise's romaji claim spells 'Meitantei Konan' and holds the
# 'Conan' spelling only as an alias, while 'Meitantei Conan' begins two spin-offs' romaji -- one of them
# credits the same author, the other credits nobody
for wid, title, romaji in (("w_cc", "Case Closed", "Meitantei Konan"),
                           ("w_cpa", "Detective Conan: Police Academy Arc", "Meitantei Conan Keisatsu Gakkō-hen Wairudo Porisu Sutōrī"),
                           ("w_czt", "Case Closed: Zero's Tea Time", "Meitantei Conan Zero no Tī Taimu")):
    cat.execute("INSERT INTO work(id,primary_title,created_at,updated_at) VALUES(?,?,?,?)", (wid, title, T, T))
    cat.execute("INSERT INTO claim VALUES('work',?,'ja_romaji',?,'wikipedia',NULL,'facts_only',?,'')", (wid, romaji, T))
cat.execute("INSERT INTO work_title VALUES('w_cc','en','Meitantei Conan','alias')")
for wid in ("w_cc", "w_cpa"):
    cat.execute("INSERT INTO claim VALUES('work',?,'author',?,'wikipedia',NULL,'facts_only',?,'')", (wid, json.dumps(["Gosho Aoyama"]), T))
idx = L.Index(cat)
eq("high: official title + author", L.link(idx, ["One Piece 12"], ["Oda, Eiichirō"])[:2], ("high", "w_op"))
eq("high via the romaji (macron fold)", L.link(idx, ["Wan pīsu"], ["Oda, Eiichiro"])[:2], ("high", "w_op"))
eq("medium: official title, no author evidence", L.link(idx, ["Snowball earth"], [])[:2], ("medium", "w_se"))
eq("ambiguous: two works answer the title, no author", L.link(idx, ["Narutaru"], [])[0], "ambiguous")
eq("medium: truncated original title + author (prefix)",
   L.link(idx, ["Overpowered and Underpaid"], ["Takano, Mikoto"], orig=["Overpowered and Underpaid"])[:2],
   ("medium", "w_long"))
eq("a German / series title never takes the prefix path",
   L.link(idx, ["Overpowered and Underpaid"], ["Takano, Mikoto"])[0], "none")
eq("an original title that IS a same-author work's alias names that work, not the spin-offs it begins",
   L.link(idx, ["Meitantei Conan", "Detektiv Conan 99", "Detektiv Conan"], ["Aoyama, Gōshō", "Gosho Aoyama"],
          orig=["Meitantei Conan"], name="Detektiv Conan")[:2],
   ("medium", "w_cc"))
eq("a spin-off's own truncated romaji still takes the prefix path",
   L.link(idx, ["Meitantei Conan Keisatsu Gakkō-hen"], ["Aoyama, Gōshō"], orig=["Meitantei Conan Keisatsu Gakkō-hen"])[:2],
   ("medium", "w_cpa"))
eq("several works answer: the line's own title proper decides",
   L.link(idx, ["One Piece", "One Piece: Heroines"], ["Oda, Eiichirō"], name="One Piece: Heroines")[:3],
   ("medium", "w_opher", ["w_op", "w_opher"]))
for x, y, want in (("Kōsuke", "Kohske", True), ("Hayashida, Kyū", "Q Hayashida", True),
                   ("Sakuishi, Harorudo", "Harold Sakuishi", True), ("Yayoisō", "Sō Yayoi", True),
                   ("Shin'ichi Sakamoto", "Shinichi Sakamoto", True), ("Kishimoto, Masashi", "Junji Ito", False),
                   ("Sakamoto, Akira", "Akira Toriyama", False), ("Umino, Chika", "Chica Umino", True),
                   ("Oda Eiichiro", "Eiichiro Oda", True), ("Umezz, Kazuo", "Kazuo Umezu", True)):
    eq("same person: %s = %s" % (x, y), L.same_person(L.name_key(x), L.name_key(y)), want)
eq("title matches one work but the authors disagree -> low (a title collision, not a missing credit)",
   L.link(idx, ["Snowball earth"], ["Kishimoto, Masashi"])[:2], ("low", "w_se"))
eq("title matches one work, the line names no creator -> medium",
   L.link(idx, ["Snowball earth"], [])[:2], ("medium", "w_se"))
eq("a romanisation variant of the author still agrees -> high",
   L.link(idx, ["Snowball earth"], ["Tsujitsugu, Yuhiro"])[:2], ("high", "w_se"))
eq("creators: 100 with a translator $e and no $4 is out; 245$c names count",
   M.creators(rec("1", ("700", [("a", "Konparu, Tomoko"), ("e", "Übers.")]),
                  ("245", [("a", "Beck"), ("c", "Harold Sakuishi. [Aus dem Japan. von Claudia Peter]")]))),
   ["Harold Sakuishi"])
eq("a leading 'The' does not matter", L.fold("The Snowball Earth", False), L.fold("Snowball earth", False))
eq("creators: labels after an inner ':' are stripped",
   M.creators(rec("1", ("245", [("a", "Overlord"), ("c", "Zeichnung: Hugin Miyama. Original-Story: Kugane Maruyama ; "
                                                        "Mitarbeit: Yuki Morisaki ; presented by Yukito Kishiro")]))),
   ["Hugin Miyama", "Kugane Maruyama", "Yuki Morisaki", "Yukito Kishiro"])
eq("a photo book (246 'Fotostrecke') is an extra",
   M.classify(rec("1", MANGA, ("245", [("a", "Gravity angel")]), ("246", [("a", "Himikos erste Fotostrecke")]))), "extra")
eq("low: alias only", L.link(idx, ["Priestess"], [])[0], "low")
eq("low: official title is the START of the DNB title (spin-off shape)",
   L.link(idx, ["Goblin Slayer! Year one"], ["Kagyu, Kumo"])[:2], ("low", "w_gs"))
eq("the spin-off's own work wins when it exists", L.link(idx, ["One Piece - Heroines 1"], ["Oda, Eiichirō"])[:2],
   ("medium", "w_opher"))
eq("none", L.link(idx, ["Gogo monster"], ["Matsumoto, Taiyō"])[0], "none")

# ---- the second authority (2026-12-07): a name Wikidata gives the work's item, backed by a creator ----------
eq("creator ids: the GND id of each creator, translators excluded (by role code, or by the role word alone), a name "
   "without an id skipped",
   M.creator_ids(rec("1", ("100", [("a", "Mori, Aki"), ("0", "(DE-588)118999001"), ("0", "(DE-101)118999001"), ("4", "aut")]),
                     ("700", [("a", "Wren, Copper"), ("4", "art")]),
                     ("700", [("a", "Konparu, Tomoko"), ("0", "(DE-588)118999009"), ("4", "trl")]),
                     ("700", [("a", "Ito, Sei"), ("0", "(DE-588)11899900X")]),
                     ("700", [("a", "Lektor, Lea"), ("0", "(DE-588)118999008"), ("e", "Übersetzerin")]))),
   ["118999001", "11899900X"])
catw = sqlite3.connect(":memory:")
catw.executescript(open(os.path.join(ROOT, "schema", "schema.sql"), encoding="utf8").read())
for wid, title, who in (("w_lh", "Lantern Harbor", "Aki Mori"), ("w_lh2", "Lantern Harbor: Low Tide", "Aki Mori"),
                        ("w_cw", "Copper Wren", None), ("w_kq", "Kuro Quest Saga", "Sei Ito"),
                        ("w_nv", "Paper Lantern", None)):
    catw.execute("INSERT INTO work(id,primary_title,created_at,updated_at) VALUES(?,?,?,?)", (wid, title, T, T))
    if who:
        catw.execute("INSERT INTO claim VALUES('work',?,'author',?,'wikipedia',NULL,'facts_only',?,'')", (wid, json.dumps([who]), T))
# what the catalogue already holds of two of them: a Japanese line each -- a comic, and a work of novels only
for rid, wid, med in (("rl_cw_jp", "w_cw", "manga"), ("rl_nv_jp", "w_nv", "light_novel")):
    catw.execute("INSERT INTO release_line(id,work_id,medium,market,language,created_at,updated_at) "
                 "VALUES(?,?,?,'JP','ja',?,?)", (rid, wid, med, T, T))
WDQ = "https://www.wikidata.org/wiki/Q1"
for wid, names, gnd in (("w_lh", ["Der Hafen (Manga)", "Hafenlicht"], ["118999001"]), ("w_lh2", ["Ebbe im Hafen", "Hafenlicht"], ["118999001"]),
                        ("w_cw", ["Der Zaunkönig"], ["118999002"]), ("w_kq", ["Kuros Suche"], []),
                        ("w_nv", ["Die Papierlaterne", "Laternenlicht"], ["118999003"])):
    catw.execute("INSERT INTO claim VALUES('work',?,'wikidata_names',?,'wikidata',?,'cc0',?,'en')", (wid, json.dumps(names), WDQ, T))
    if gnd:
        catw.execute("INSERT INTO claim VALUES('work',?,'creator_gnd',?,'wikidata',?,'cc0',?,'en')", (wid, json.dumps(gnd), WDQ, T))
idw = L.Index(catw)
wd = lambda titles, authors, **kw: L.link(idw, titles, authors, wikidata=True, **kw)
eq("wikidata: the German name of one work, its creator by name -- the article's '(Manga)' is not part of the name",
   wd(["Der Hafen 3", "Der Hafen"], ["Mori, Aki"]), ("medium", "w_lh", ["w_lh"], "wikidata+author"))
eq("wikidata: the creator by the library's id, where the names say nothing (a work with no creator named)",
   wd(["Der Zaunkönig"], ["Wren, C."], gnd=["118999002"]), ("medium", "w_cw", ["w_cw"], "wikidata+gnd"))
eq("wikidata: a name with no creator behind it links nothing", wd(["Der Zaunkönig"], ["Wren, C."])[0], "none")
eq("wikidata: a name with another creator's id links nothing", wd(["Der Zaunkönig"], [], gnd=["118999001"])[0], "none")
eq("wikidata: two works carry the name and the creator backs both -- nothing to choose, nothing linked",
   wd(["Hafenlicht"], ["Mori, Aki"], gnd=["118999001"])[:2], ("none", None))
eq("wikidata: creators that differ link nothing", wd(["Kuros Suche"], ["Mori, Aki"])[0], "none")
eq("wikidata: a title of the catalogue's own answers first, as before",
   wd(["Lantern Harbor", "Der Hafen"], ["Mori, Aki"]), ("high", "w_lh", ["w_lh"], "title+author"))
eq("wikidata: the spin-off shape stays a review, whatever Wikidata calls the parent",
   wd(["Kuro Quest Saga! Side story", "Kuros Suche"], ["Ito, Sei"])[:2], ("low", "w_kq"))
eq("wikidata: only the round that asks reads it -- the Korean / Chinese linker's call is as it was",
   (L.link(idw, ["Der Hafen"], ["Mori, Aki"])[0], L.link(idw, ["Der Zaunkönig"], [], gnd=["118999002"], full_names=True)[0]),
   ("none", "none"))

# the stage hands the line's GND ids to the linker: a set's volumes credit the artist under the library's id
GND_ART = ("700", [("a", "Wren, C."), ("0", "(DE-588)118999002"), ("4", "art")])
wd_recs = {r["cf"]["001"]: r for r in (
    vol("1390000001", "1", "9783753900018", series="Der Zaunkönig", extra=[("490", [("a", "Der Zaunkönig"), ("v", "1")]), GND_ART]),
    vol("1390000002", "2", "9783753900025", series="Der Zaunkönig", extra=[("490", [("a", "Der Zaunkönig"), ("v", "2")])]))}
wd_lines, _, _ = B.build(wd_recs, {}, idw, {}, {})
eq("a held-back line links through the Wikidata name and the creator's GND id of one of its records",
   [(ln["name"], ln["role"], ln["work"], ln["via"], ln["gnd"]) for ln in wd_lines],
   [("Der Zaunkönig", "linked", "w_cw", "wikidata+gnd", ["118999002"])])



# a line the second authority places never becomes the second line of its work and medium under one name: review
def isbn13(n):
    d = "9783753%05d" % n
    return d + str((10 - sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(d))) % 10)


def wd_set(pidn, n, isbn0, edition=None, title="Der Zaunkönig", who=GND_ART):
    """A set record titled like the work's Wikidata name, and its n volumes (one creator's GND id on each)."""
    p = rec(pidn, JPN, MANGA, ("245", [("a", title)]), ("264", [("b", "Altraverse GmbH")]),
            *([("250", [("a", edition)])] if edition else []), parent=True)
    out = {pidn: p}
    for i in range(1, n + 1):
        v = vol("%s%d" % (pidn[:9], i), str(i), isbn13(isbn0 + i), series=title, parent=pidn, extra=[who])
        out[v["cf"]["001"]] = v
    return out


BIG, SMALL = "dnb:1391000000", "dnb:1392000000"
twins = dict(wd_set("1391000000", 3, 100), **wd_set("1392000000", 1, 200))
state = lambda ls: {ln["key"]: (ln["role"], ln["work"], ln["via"]) for ln in ls}
tw, _, _ = B.build(twins, {}, idw, {}, {})
eq("two sets under one name, both placed by Wikidata: the larger links, the other waits in review",
   state(tw), {BIG: ("linked", "w_cw", "wikidata+gnd"), SMALL: ("review", None, "wikidata+gnd, name taken")})
eq("the held twin is a review line for a person, its candidate kept",
   [(ln["tier"], ln["link_work"], ln["candidates"]) for ln in tw if ln["key"] == SMALL], [("low", "w_cw", ["w_cw"])])
small_rl = next(ln["rl_id"] for ln in tw if ln["key"] == SMALL)
tw2, _, _ = B.build(twins, {}, idw, {}, {}, carried={small_rl: "w_cw"})
eq("a published line keeps shipping; the new set of its name is the one that waits",
   state(tw2), {BIG: ("review", None, "wikidata+gnd, name taken"), SMALL: ("linked", "w_cw", "wikidata+gnd")})
tw3, _, _ = B.build(twins, {}, idw, {}, {}, link_work={SMALL: "w_cw"})
eq("a person's link is never held, and it holds the name: the set Wikidata would place beside it waits",
   state(tw3), {BIG: ("review", None, "wikidata+gnd, name taken"), SMALL: ("linked", "w_cw", "correction")})
tw3b, _, _ = B.build(twins, {}, idw, {}, {}, link_work={SMALL: "w_cw", BIG: "w_cw"})
eq("two sets a person linked both ship: the name is theirs to settle",
   state(tw3b), {BIG: ("linked", "w_cw", "correction"), SMALL: ("linked", "w_cw", "correction")})
ed, _, _ = B.build(dict(wd_set("1391000000", 3, 100), **wd_set("1393000000", 2, 300, edition="Perfect Edition")), {}, idw, {}, {})
eq("an edition of its own is named for it and links beside the regular set",
   {ln["key"]: (ln["role"], ln["name"]) for ln in ed},
   {BIG: ("linked", "Der Zaunkönig"), "dnb:1393000000": ("linked", "Der Zaunkönig – Perfect Edition")})
# a published line never moves on the second authority's word (Wikidata is anyone's to edit): where it shipped
# under another work it stays there, as if the step had said nothing
big_rl = next(ln["rl_id"] for ln in tw if ln["key"] == BIG)
moved = B.build(twins, {}, idw, {}, {}, carried={big_rl: "w_kq", small_rl: "w_kq"})[0]
eq("published under another work, a line Wikidata now names for this one stays where it shipped",
   state(moved), {BIG: ("kept", "w_kq", None), SMALL: ("kept", "w_kq", None)})
eq("... recorded as the linker's answer was before the step: none",
   {(ln["tier"], ln["link_work"], tuple(ln["candidates"])) for ln in moved}, {("none", None, ())})

# while stage 3d2 left a title unanswered this build, no Wikidata name is read at all: with one work's answer
# missing, a name two works share would look like the other's alone
catw.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('wikidata_names:unfetched','2')")
catw.commit()
idp = L.Index(catw)
eq("an incomplete read of Wikidata places nothing", L.link(idp, ["Der Zaunkönig"], ["Wren, C."], gnd=["118999002"], wikidata=True)[0],
   "none")
eq("... and a line published through such a name keeps shipping",
   state(B.build(wd_set("1391000000", 3, 100), {}, idp, {}, {}, carried={big_rl: "w_cw"})[0]), {BIG: ("kept", "w_cw", None)})
catw.execute("UPDATE meta SET value='0' WHERE key='wikidata_names:unfetched'")
catw.commit()
eq("... a complete read is read again",
   L.link(L.Index(catw), ["Der Zaunkönig"], ["Wren, C."], gnd=["118999002"], wikidata=True)[:2], ("medium", "w_cw"))

# ... nor the first line of a medium family (comic / novel) its work has no line of: DNB files some novel series under
# the comics class (DDC 741.5), and the record then reads manga
GND_NOV = ("700", [("a", "Lamp, P."), ("0", "(DE-588)118999003"), ("4", "art")])
NOV, NOV2 = "dnb:1394000000", "dnb:1395000000"
novset = wd_set("1394000000", 2, 400, title="Die Papierlaterne", who=GND_NOV)
eq("a set of a medium family its work has no line of -- a comic under a work of novels -- waits in review",
   state(B.build(novset, {}, idw, {}, {})[0]), {NOV: ("review", None, "wikidata+gnd, medium new to the work")})
eq("... where a person links it and says its medium",
   {ln["key"]: (ln["role"], ln["via"], ln["medium"])
    for ln in B.build(novset, {}, idw, {}, {}, link_work={NOV: "w_nv"}, link_medium={NOV: "light_novel"})[0]},
   {NOV: ("linked", "correction", "light_novel")})
nov_rl = next(ln["rl_id"] for ln in B.build(novset, {}, idw, {}, {})[0])
eq("... a published line of that kind keeps shipping",
   state(B.build(novset, {}, idw, {}, {}, carried={nov_rl: "w_nv"})[0]), {NOV: ("linked", "w_nv", "wikidata+gnd")})
eq("... and a line a person linked makes its medium the work's: the next set of that family links",
   state(B.build(dict(novset, **wd_set("1395000000", 3, 500, title="Laternenlicht", who=GND_NOV)), {}, idw, {}, {},
                 link_work={NOV: "w_nv"})[0]),
   {NOV: ("linked", "w_nv", "correction"), NOV2: ("linked", "w_nv", "wikidata+gnd")})

# a person's link may say the medium (corrections/lines.json link_work + medium): the library classed a novel as a comic
nov, _, _ = B.build(twins, {}, idw, {}, {}, link_work={SMALL: "w_cw"}, link_medium={SMALL: "light_novel", BIG: "light_novel"})
eq("a hand link's medium is the line's, so a novel and the comic of its name are two lines; a medium without a hand "
   "link changes nothing",
   {ln["key"]: (ln["role"], ln["via"], ln["medium"]) for ln in nov},
   {BIG: ("linked", "wikidata+gnd", "manga"), SMALL: ("linked", "correction", "light_novel")})

# ---- merge with Wikipedia, load, reload, redirect ----------------------------------------------
cat.execute("INSERT INTO release_line(id,work_id,medium,market,language,created_at,updated_at) "
            "VALUES('rl_wiki','w_se','manga','DE','de',?,?)", (T, T))
cat.execute("INSERT INTO claim VALUES('release_line','rl_wiki','line_name','Snowball Earth','wikipedia',NULL,'facts_only',?,'')", (T,))
cat.execute("INSERT INTO volume(id,release_line_id,number,isbn13,release_date,release_date_precision,release_date_type,"
            "created_at,updated_at) VALUES('v_w1','rl_wiki','1',?,'2019-12-20','day','unknown',?,?)", (I1, T, T))
cat.execute("INSERT INTO volume(id,release_line_id,number,created_at,updated_at) VALUES('v_w2','rl_wiki','2',?,?)", (T, T))
cat.commit()
allrecs = dict(recs, **more)
allrecs["1200000000"] = parent
W, w_isbn = B.wiki_lines(cat)
lines, stats, lost = B.build(allrecs, {}, L.Index(cat), W, w_isbn)
main = next(ln for ln in lines if ln["key"] == "dnb:1200000000")
eq("majority ISBN overlap merges into the Wikipedia line", (main["role"], main["wiki_line"]), ("merged", "rl_wiki"))
eq("ground truth: the Wikipedia line's work", main["truth_work"], "w_se")
B.load(cat, lines, lost, W, w_isbn)
snap = lambda: (sorted(r[0] for r in cat.execute("SELECT id FROM release_line")),
                sorted(r[0] for r in cat.execute("SELECT id FROM volume")),
                cat.execute("SELECT COUNT(*) FROM claim WHERE source='dnb'").fetchone()[0])
first_ids = snap()
eq("the Wikipedia line keeps its id", "rl_wiki" in first_ids[0], True)
eq("a Wikipedia day date is never replaced",
   cat.execute("SELECT release_date, release_date_precision FROM volume WHERE id='v_w1'").fetchone(), ("2019-12-20", "day"))
eq("the Wikipedia volume gains dnb claims",
   sorted(r[0] for r in cat.execute("SELECT field FROM claim WHERE entity_id='v_w1' AND source='dnb'")),
   ["isbn13", "page_count", "release_date", "volume_number"] if M.pages(allrecs["1300000002"]) else
   ["isbn13", "release_date", "volume_number"])
eq("an ISBN-less Wikipedia volume merges by number and gains the year",
   cat.execute("SELECT release_date, release_date_precision, release_date_type FROM volume WHERE id='v_w2'").fetchone(),
   ("2019", "year", "published"))
eq("new DNB volumes join the Wikipedia line with load.py's volume ids",
   cat.execute("SELECT id FROM volume WHERE release_line_id='rl_wiki' AND number='4'").fetchone()[0],
   B._id("v_", "rl_wiki", "4"))
eq("every dnb claim is cc0 with a d-nb.info url",
   cat.execute("SELECT COUNT(*) FROM claim WHERE source='dnb' AND (licence<>'cc0' OR source_url NOT LIKE 'https://d-nb.info/%')").fetchone()[0], 0)
eq("no dnb cover or blurb claim",
   cat.execute("SELECT COUNT(*) FROM claim WHERE source='dnb' AND field IN ('cover_url','description','blurb')").fetchone()[0], 0)
eq("no dnb line_name claim on the merged Wikipedia line",
   cat.execute("SELECT COUNT(*) FROM claim WHERE entity_id='rl_wiki' AND field='line_name' AND source='dnb'").fetchone()[0], 0)
B.load(cat, lines, lost, W, w_isbn)
eq("idempotent reload: same line ids, volume ids and claim count", snap(), first_ids)
lines2, _, lost2 = B.build(allrecs, {}, L.Index(cat), W, w_isbn)
eq("rebuild from the same records: same line keys and ids",
   sorted((ln["key"], ln["rl_id"]) for ln in lines2), sorted((ln["key"], ln["rl_id"]) for ln in lines))

# A parent-less series (keyed by its lowest member) that later gains a parent record:
# the key changes, so the carried artifact's id is redirected, never silently re-keyed.
cat2 = sqlite3.connect(":memory:")
cat2.executescript(open(os.path.join(ROOT, "schema", "schema.sql"), encoding="utf8").read())
cat2.execute("INSERT INTO work(id,primary_title,created_at,updated_at) VALUES('w_se','Snowball Earth',?,?)", (T, T))
cat2.execute("INSERT INTO claim VALUES('work','w_se','author',?,'wikipedia',NULL,'facts_only',?,'')",
             (json.dumps(["Yuhiro Tsujitsugu"]), T))
TS = ("100", [("a", "Tsujitsugu, Yuhiro"), ("4", "aut")])
before = {r["cf"]["001"]: r for r in (
    vol("1700000001", "1", "9783753936000", series="Snowball earth", extra=[TS, ("490", [("a", "Snowball earth"), ("v", "1")])]),
    vol("1700000002", "2", "9783753936017", series="Snowball earth", extra=[TS, ("490", [("a", "Snowball earth"), ("v", "2")])]))}
W2, wi2 = B.wiki_lines(cat2)
l_before, _, lost_b = B.build(before, {}, L.Index(cat2), W2, wi2)
eq("before: keyed by the lowest member IDN, linked high", [(ln["key"], ln["role"]) for ln in l_before],
   [("dnb:1700000001", "linked")])
B.load(cat2, l_before, lost_b, W2, wi2)
tmp = tempfile.mkdtemp()
art = os.path.join(tmp, "carry.sqlite")
A = sqlite3.connect(art)
A.executescript("CREATE TABLE series (gcd_series_id INTEGER PRIMARY KEY, tome_id TEXT, tome_work_id TEXT, language TEXT, name TEXT);"
                "CREATE TABLE volumes (id INTEGER PRIMARY KEY, gcd_series_id INTEGER, volume_number INTEGER,"
                " tome_id TEXT, isbn13 TEXT);")
old_rl = l_before[0]["rl_id"]
A.execute("INSERT INTO series VALUES(1, ?, 'w_se', 'de', 'Snowball Earth')", (old_rl,))
for n, (vid, isbn) in enumerate(cat2.execute("SELECT id, isbn13 FROM volume ORDER BY number"), 1):
    A.execute("INSERT INTO volumes VALUES(?, 1, ?, ?, ?)", (n, n, vid, isbn))
A.commit()
after = dict(before)
for k in after:
    after[k] = dict(after[k], df=after[k]["df"] + [("773", " ", " ", [("w", "(DE-101)1650000000")])])
after["1650000000"] = rec("1650000000", JPN, TS, ("245", [("a", "Snowball earth")]), ("264", [("b", "Altraverse GmbH")]),
                          parent=True)
l_after, _, lost_a = B.build(after, {}, L.Index(cat2), W2, wi2)
eq("after: keyed by the new parent", [ln["key"] for ln in l_after], ["dnb:1650000000"])
B.load(cat2, l_after, lost_a, W2, wi2)
moved, orphans = B.redirects(cat2, art)
eq("the old line id is redirected to the new one",
   cat2.execute("SELECT new_id, entity FROM id_redirect WHERE old_id=?", (old_rl,)).fetchone(),
   (l_after[0]["rl_id"], "release_line"))
eq("its volumes follow by number",
   cat2.execute("SELECT COUNT(*) FROM id_redirect WHERE entity='volume'").fetchone()[0], 2)
eq("no orphaned ids", orphans, [])

# Continuity (2026-11-07, docs/id-scheme.md "continuity first" for the JP round): built WITH the carried
# artifact, the same key change keeps the published id -- the line still holds a strict majority of
# the published line's ISBNs -- so nothing is redirected and the volume ids do not move either.
cat5 = sqlite3.connect(":memory:")
cat5.executescript(open(os.path.join(ROOT, "schema", "schema.sql"), encoding="utf8").read())
cat5.execute("INSERT INTO work(id,primary_title,created_at,updated_at) VALUES('w_se','Snowball Earth',?,?)", (T, T))
cat5.execute("INSERT INTO claim VALUES('work','w_se','author',?,'wikipedia',NULL,'facts_only',?,'')",
             (json.dumps(["Yuhiro Tsujitsugu"]), T))
W5, wi5 = B.wiki_lines(cat5)
carried_isbns = B.carried_isbns(art)
eq("carried_isbns: the published German line's ISBNs", carried_isbns, {old_rl: {"9783753936000", "9783753936017"}})
eq("carried_names: the published name", B.carried_names(art), {old_rl: "Snowball Earth"})
l_cont, st_cont, lost_c = B.build(after, {}, L.Index(cat5), W5, wi5, carried={old_rl: "w_se"}, carried_isbns=carried_isbns,
                                  carried_names=B.carried_names(art))
eq("the line is keyed by the new parent but keeps its published id",
   [(ln["key"], ln["rl_id"]) for ln in l_cont], [("dnb:1650000000", old_rl)])
eq("... and its published name; the set record's title is an alias",
   [(ln["name"], "Snowball earth" in ln["titles"]) for ln in l_cont], [("Snowball Earth", True)])
eq("the adoption is counted", st_cont["adopted"], 1)
B.load(cat5, l_cont, lost_c, W5, wi5)
eq("its volumes keep their published ids", sorted(r[0] for r in cat5.execute("SELECT id FROM volume")),
   sorted(r[0] for r in A.execute("SELECT tome_id FROM volumes WHERE gcd_series_id=1")))
moved_c, orphans_c = B.redirects(cat5, art)
eq("nothing moved, nothing orphaned", (cat5.execute("SELECT COUNT(*) FROM id_redirect").fetchone()[0], orphans_c), (0, []))
# A published one-volume stub keyed by a SERIAL record (its ISBN-less fake "volume 1", 2026-12-01) whose key now holds
# the real line: the line adopts the published German line holding its ISBNs, and the stub's id follows its key to
# that line -- even when the stub was filed under another work (the German Conan stub sat under a spin-off's work,
# whose Japanese main line the work fallback would have picked)
SER = "1650000777"
stub_id = B._id("rl_", "dnb:" + SER)
art6 = os.path.join(tmp, "carry6.sqlite")
A6 = sqlite3.connect(art6)
A6.executescript("CREATE TABLE series (gcd_series_id INTEGER PRIMARY KEY, tome_id TEXT, tome_work_id TEXT, language TEXT, name TEXT);"
                 "CREATE TABLE volumes (id INTEGER PRIMARY KEY, gcd_series_id INTEGER, volume_number INTEGER,"
                 " tome_id TEXT, isbn13 TEXT);")
A6.execute("INSERT INTO series VALUES(1, ?, 'w_se', 'de', 'Snowball Earth')", (old_rl,))
A6.execute("INSERT INTO series VALUES(2, ?, 'w_spin', 'de', 'Snowball earth')", (stub_id,))
A6.executemany("INSERT INTO volumes VALUES(?, 1, ?, ?, ?)", A.execute("SELECT id, volume_number, tome_id, isbn13 FROM volumes "
                                                                      "WHERE gcd_series_id=1").fetchall())
A6.execute("INSERT INTO volumes VALUES(9, 2, 1, 'v_stub1', NULL)")
A6.commit()
after6 = {k: dict(r, df=[f for f in r["df"] if f[0] != "773"] + [("773", " ", " ", [("w", "(DE-101)" + SER)])])
          for k, r in before.items()}
after6[SER] = rec(SER, JPN, TS, ("245", [("a", "Snowball earth")]), ("264", [("b", "Altraverse GmbH")]))
after6[SER]["leader"] = after6[SER]["leader"][:7] + "s" + after6[SER]["leader"][8:]
cat6 = sqlite3.connect(":memory:")
cat6.executescript(open(os.path.join(ROOT, "schema", "schema.sql"), encoding="utf8").read())
cat6.execute("INSERT INTO work(id,primary_title,created_at,updated_at) VALUES('w_se','Snowball Earth',?,?)", (T, T))
cat6.execute("INSERT INTO claim VALUES('work','w_se','author',?,'wikipedia',NULL,'facts_only',?,'')",
             (json.dumps(["Yuhiro Tsujitsugu"]), T))
W6, wi6 = B.wiki_lines(cat6)
l6, _, lost6 = B.build(after6, {}, L.Index(cat6), W6, wi6, carried={old_rl: "w_se", stub_id: "w_spin"},
                       carried_isbns=B.carried_isbns(art6), carried_names=B.carried_names(art6))
eq("the serial-keyed line adopts the published line holding its ISBNs", [(ln["key"], ln["rl_id"]) for ln in l6],
   [("dnb:" + SER, old_rl)])
B.load(cat6, l6, lost6, W6, wi6)
moved6, orphans6 = B.redirects(cat6, art6)
eq("the stub's id follows its key to that line (not retired, not orphaned)",
   (cat6.execute("SELECT new_id, reason FROM id_redirect WHERE old_id=?", (stub_id,)).fetchone(), orphans6),
   ((old_rl, "correction"), []))
# a line holding a MINORITY of the published line's ISBNs mints its own id (7b decides the published one)
A.execute("INSERT INTO volumes VALUES(3, 1, 3, 'v_old3', '9783753936024')")
A.execute("INSERT INTO volumes VALUES(4, 1, 4, 'v_old4', '9783753936031')")
A.commit()
l_min, _, _ = B.build(after, {}, L.Index(cat5), W5, wi5, carried={old_rl: "w_se"}, carried_isbns=B.carried_isbns(art))
eq("2 of 4 is no majority: the line mints its own id", [ln["rl_id"] == B._id("rl_", ln["key"]) for ln in l_min], [True])
A.execute("DELETE FROM volumes WHERE id IN (3, 4)")
# a published id the KR/CN round minted is never a candidate (its own continuity rule keeps it)
A.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT)")
A.execute("INSERT INTO meta VALUES('krcn_ids', ?)", (json.dumps({"lines": {old_rl: "dnb"}}),))
A.commit()
eq("a KR/CN-born line is left out of the candidates", B.carried_isbns(art), {})
A.execute("DROP TABLE meta")
A.commit()

# A NEW edition line whose set record is titled exactly like a published line of the same work (the 2026
# 'Perfect edition' hardcover of Mein Buchcafé in einer anderen Welt, 2026-11-07) is named with its
# edition, the section lines' shape; the published line keeps its name.
perfect = dict(after)
perfect["1660000000"] = rec("1660000000", JPN, TS, ("245", [("a", "Snowball earth")]), ("250", [("a", "Perfect edition")]),
                            ("264", [("b", "Altraverse GmbH")]), parent=True)
perfect["1660000001"] = vol("1660000001", "1", "9783753936100", parent="1660000000", extra=[TS, ("250", [("a", "1. Auflage")])])
perfect["1660000002"] = vol("1660000002", "2", "9783753936117", parent="1660000000", extra=[TS, ("250", [("a", "1. Auflage")])])
l_pe, st_pe, _ = B.build(perfect, {}, L.Index(cat5), W5, wi5, carried={old_rl: "w_se"}, carried_isbns=B.carried_isbns(art))
eq("the hardcover is its own line (edition marker) under the same work",
   sorted((ln["key"], ln["edition"], ln["work"]) for ln in l_pe),
   [("dnb:1650000000", None, "w_se"), ("dnb:1660000000", "perfect", "w_se")])
eq("the new edition line is named with its edition; the published line keeps its name",
   sorted((ln["key"], ln["name"]) for ln in l_pe),
   [("dnb:1650000000", "Snowball earth"), ("dnb:1660000000", "Snowball earth – Perfect Edition")])
eq("the renaming is counted", st_pe["edition_named"], [("dnb:1660000000", "Snowball earth – Perfect Edition")])
# the same hardcover already PUBLISHED under that name (the carry's series.name carries the edition, the set
# record still does not) keeps the published name on every later build (2026-11-08: the scheduled build after
# the first publish rebuilt it as 'Snowball earth' -- E1 alias rows lost, a same-name pair); it is not counted
# as a new naming
pe_rl = B._id("rl_", "dnb:1660000000")
l_pe2, st_pe2, _ = B.build(perfect, {}, L.Index(cat5), W5, wi5, carried={old_rl: "w_se", pe_rl: "w_se"},
                           carried_isbns=B.carried_isbns(art),
                           carried_names={old_rl: "Snowball earth", pe_rl: "Snowball earth – Perfect Edition"})
eq("a published edition line keeps its published name", sorted(ln["name"] for ln in l_pe2),
   ["Snowball earth", "Snowball earth – Perfect Edition"])
eq("keeping a published name is not a new naming", st_pe2["edition_named"], [])
# a published edition line whose name was changed upstream for another reason is not touched
l_pe3, _, _ = B.build(perfect, {}, L.Index(cat5), W5, wi5, carried={old_rl: "w_se", pe_rl: "w_se"},
                      carried_isbns=B.carried_isbns(art), carried_names={pe_rl: "Snowball earth (Hardcover)"})
eq("another published name is left to the build", sorted(ln["name"] for ln in l_pe3), ["Snowball earth", "Snowball earth"])
# a new edition line that already carries its marker in the title ('Dr. Slump Massiv') is left alone
massiv = dict(after)
massiv["1670000000"] = rec("1670000000", JPN, TS, ("245", [("a", "Snowball earth Massiv")]), ("264", [("b", "Altraverse GmbH")]), parent=True)
massiv["1670000001"] = vol("1670000001", "1", "9783753936200", series="Snowball earth Massiv", parent="1670000000", extra=[TS])
l_ma, st_ma, _ = B.build(massiv, {}, L.Index(cat5), W5, wi5, carried={old_rl: "w_se"}, carried_isbns=B.carried_isbns(art))
eq("a title that names its edition is not renamed (and does not clash)",
   (sorted(ln["name"] for ln in l_ma), st_ma["edition_named"]), (["Snowball earth", "Snowball earth Massiv"], []))

# the carried artifact's own redirects survive, and chain
A.execute("CREATE TABLE id_redirect (old_tome_id TEXT PRIMARY KEY, new_tome_id TEXT, entity TEXT, reason TEXT,"
          " old_series_id INTEGER, new_series_id INTEGER)")
A.execute("INSERT INTO id_redirect VALUES('rl_ancient', ?, 'release_line', 'correction', NULL, NULL)", (old_rl,))
A.commit()
B.redirects(cat2, art)
eq("a redirect carried in the artifact is re-read (and chains: ancient -> old -> new)",
   cat2.execute("SELECT new_id FROM id_redirect WHERE old_id='rl_ancient'").fetchone(), (old_rl,))

# review N2: a German line with no successor retires to its work's main German line -- and its
# volumes must NOT land on that line's same-numbered books (another series' vol 1)
cat4 = sqlite3.connect(":memory:")
cat4.executescript(open(os.path.join(ROOT, "schema", "schema.sql"), encoding="utf8").read())
cat4.execute("INSERT INTO work(id,primary_title,created_at,updated_at) VALUES('w_de','Main',?,?)", (T, T))
cat4.execute("""INSERT INTO release_line(id,work_id,medium,market,language,created_at,updated_at)
                VALUES('rl_de_main','w_de','manga','DE','de',?,?)""", (T, T))
for n in (1, 2, 3):
    cat4.execute("""INSERT INTO volume(id,release_line_id,number,isbn13,created_at,updated_at)
                    VALUES(?,'rl_de_main',?,?,?,?)""", ("v_main%d" % n, str(n), "978375390000%d" % n, T, T))
art4 = os.path.join(tmp, "carry-n2.sqlite")
A4 = sqlite3.connect(art4)
A4.executescript("CREATE TABLE series (gcd_series_id INTEGER PRIMARY KEY, tome_id TEXT, tome_work_id TEXT, language TEXT);"
                 "CREATE TABLE volumes (id INTEGER PRIMARY KEY, gcd_series_id INTEGER, volume_number INTEGER,"
                 " tome_id TEXT, isbn13 TEXT);")
A4.execute("INSERT INTO series VALUES(1, 'rl_de_main', 'w_de', 'de')")
A4.execute("INSERT INTO series VALUES(2, 'rl_de_arc', 'w_de', 'de')")
A4.executemany("INSERT INTO volumes VALUES(?, ?, ?, ?, ?)",
               [(n, 1, n, "v_main%d" % n, "978375390000%d" % n) for n in (1, 2, 3)]
               + [(10 + n, 2, n, "v_arc%d" % n, "978375391000%d" % n) for n in (1, 2)])
A4.commit()
moved, orphans = B.redirects(cat4, art4)
eq("N2: the German arc line with no successor retires to the work's main German line",
   cat4.execute("SELECT new_id, reason FROM id_redirect WHERE old_id='rl_de_arc'").fetchone(), ("rl_de_main", "retired"))
eq("N2: its volumes retire to that LINE (reason retired) -- never to the main line's vol 1 / vol 2 by number",
   cat4.execute("SELECT old_id, new_id, reason FROM id_redirect WHERE entity='volume' ORDER BY old_id").fetchall(),
   [("v_arc1", "rl_de_main", "retired"), ("v_arc2", "rl_de_main", "retired")])

# line volumes (2026-12-01): a published volume a corrections/lines.json line-volumes entry adds is created at 5b, AFTER
# this stage -- 3e must count it as present, or it retires an id 5b brings back (an id both present and redirected)
def _lv_case(keep):
    cat = sqlite3.connect(":memory:")
    cat.executescript(open(os.path.join(ROOT, "schema", "schema.sql"), encoding="utf8").read())
    cat.execute("INSERT INTO work(id,primary_title,created_at,updated_at) VALUES('w_lv','Lv',?,?)", (T, T))
    cat.execute("""INSERT INTO release_line(id,work_id,medium,market,language,created_at,updated_at)
                   VALUES('rl_lv','w_lv','manga','DE','de',?,?)""", (T, T))
    cat.execute("""INSERT INTO volume(id,release_line_id,number,isbn13,created_at,updated_at)
                   VALUES('v_lv1','rl_lv','1','9783753900011',?,?)""", (T, T))
    art_lv = os.path.join(tmp, "carry-lv-%d.sqlite" % len(keep))
    A_ = sqlite3.connect(art_lv)
    A_.executescript("CREATE TABLE series (gcd_series_id INTEGER PRIMARY KEY, tome_id TEXT, tome_work_id TEXT, language TEXT);"
                     "CREATE TABLE volumes (id INTEGER PRIMARY KEY, gcd_series_id INTEGER, volume_number INTEGER,"
                     " tome_id TEXT, isbn13 TEXT);")
    A_.execute("INSERT INTO series VALUES(1, 'rl_lv', 'w_lv', 'de')")
    A_.executemany("INSERT INTO volumes VALUES(?, 1, ?, ?, ?)",
                   [(1, 1, "v_lv1", "9783753900011"), (2, 2, "v_lv2", "9783753900028")])
    A_.commit(); A_.close()
    B.redirects(cat, art_lv, keep=keep)
    return cat.execute("SELECT old_id FROM id_redirect WHERE entity='volume'").fetchall()
eq("line volumes: without the entry, the carried volume 2 the build lacks is retired", _lv_case(set()), [("v_lv2",)])
eq("line volumes: a volume a line-volumes entry adds at 5b is not retired at 3e", _lv_case({"v_lv2"}), [])

# a join (2026-12-02): the survivor ids 5b gives the fragment's volumes are present at 3e too, never retired
_jc = sqlite3.connect(":memory:")
_jc.executescript(open(os.path.join(ROOT, "schema", "schema.sql"), encoding="utf8").read())
_jc.execute("INSERT INTO work(id,primary_title,created_at,updated_at) VALUES('w_j','J',?,?)", (T, T))
for _rid in ("rl_jfrag", "rl_jsurv"):
    _jc.execute("""INSERT INTO release_line(id,work_id,medium,market,language,created_at,updated_at)
                   VALUES(?,'w_j','manga','DE','de',?,?)""", (_rid, T, T))
_jc.execute("INSERT INTO volume(id,release_line_id,number,created_at,updated_at) VALUES('v_jf10','rl_jfrag','10',?,?)", (T, T))
eq("join: the ids 3e must treat as present (load_join_volume_ids)",
   B.CORR.load_join_volume_ids(_jc, entries=[{"line": "rl_jfrag", "join_into": "rl_jsurv", "source_url": "x", "checked": "x"},
                                           {"line": "rl_absent", "join_into": "rl_jsurv", "source_url": "x", "checked": "x"}]),
   {B.CORR._id("v_", "rl_jsurv", "10")})

# the reload identity gate (measure_library.same_ids): a line a join folded points at its survivor by design
_k1, _k2, _k3 = "dnb:900", "dnb:901", "dnb:902"
_ids = {_k1: B._id("rl_", _k1), _k2: "rl_survivor", _k3: "rl_elsewhere"}
eq("rekeyed: a joined fragment (dnb_line row pointing at its join survivor) is not a re-key; another target is",
   B.rekeyed(_ids, adopted={}, joined={B._id("rl_", _k2): "rl_survivor"}), [_k3])
eq("rekeyed: an adopted published id is not a re-key",
   B.rekeyed(_ids, adopted={_k2: "rl_survivor", _k3: "rl_elsewhere"}, joined={}), [])

# a published line the linker no longer links is kept, never silently dropped
cat3 = sqlite3.connect(":memory:")
cat3.executescript(open(os.path.join(ROOT, "schema", "schema.sql"), encoding="utf8").read())
cat3.execute("INSERT INTO work(id,primary_title,created_at,updated_at) VALUES('w_se','Renamed Work',?,?)", (T, T))
W3, wi3 = B.wiki_lines(cat3)
l3, _, _ = B.build(before, {}, L.Index(cat3), W3, wi3)
eq("without the carried artifact the line is unlinked", [ln["role"] for ln in l3], ["unlinked"])
l3, _, _ = B.build(before, {}, L.Index(cat3), W3, wi3, carried={old_rl: "w_se"})
eq("with it, the published line is kept under its published work",
   [(ln["role"], ln["work"]) for ln in l3], [("kept", "w_se")])
cat3.execute("INSERT INTO work(id,primary_title,created_at,updated_at) VALUES('w_other','Snowball Earth',?,?)", (T, T))
cat3.execute("INSERT INTO claim VALUES('work','w_other','author',?,'wikipedia',NULL,'facts_only',?,'')",
             (json.dumps(["Junji Ito"]), T))
l3, _, _ = B.build(before, {}, L.Index(cat3), W3, wi3, carried={old_rl: "w_other"})
eq("... but not against counter-evidence: the creators disagree with the published work -> not kept",
   [(ln["role"], ln["via"]) for ln in l3], [("review", "title, authors differ")])

# ---- the fetcher: politeness, cache, offline -- against a fake DNB (no network) ----------
import email.message, http.client, re as _re, socket, time as _time, urllib.error, urllib.parse
import dnb_sru as S
import dnb_enumerate as E

SERVER = {"years": {}, "refuse": 0, "diagnostic": False}
CALLS, SLEEPS = [], []


def _matches(y, cond):
    if not cond:
        return True
    if cond == "not jhr>0":
        return y is None
    if y is None:
        return False
    m = _re.fullmatch(r"and jhr(=|<|>)(\d+)", cond)
    if m:
        return {"=": y == int(m.group(2)), "<": y < int(m.group(2)), ">": y > int(m.group(2))}[m.group(1)]
    m = _re.fullmatch(r"and jhr>=(\d+) and jhr<=(\d+)", cond)
    return int(m.group(1)) <= y <= int(m.group(2))


class _Resp:
    def __init__(self, text):
        self.data = text.encode()

    def read(self):
        return self.data

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


CLOCK, AT = [1_000_000.0], []


def fake_urlopen(req, timeout=None):
    CALLS.append(req.full_url)
    AT.append(CLOCK[0])
    if SERVER.get("status"):
        code, SERVER["status"] = SERVER["status"], None
        raise urllib.error.HTTPError(req.full_url, code, "Server Error", email.message.Message(), None)
    if SERVER.get("fail_later_pages") and "startRecord=1&" not in req.full_url + "&":
        raise urllib.error.HTTPError(req.full_url, 502, "Bad Gateway", email.message.Message(), None)
    if SERVER["refuse"]:
        SERVER["refuse"] -= 1
        h = email.message.Message()
        h["Retry-After"] = "7"
        raise urllib.error.HTTPError(req.full_url, 429, "Too Many Requests", h, None)
    q = urllib.parse.parse_qs(urllib.parse.urlparse(req.full_url).query)
    if SERVER["diagnostic"]:
        return _Resp('<searchRetrieveResponse><diag:diagnostic xmlns:diag="x"><diag:message>bad</diag:message>'
                     '</diag:diagnostic></searchRetrieveResponse>')
    query = q["query"][0]
    if query.startswith("num="):
        idn = SERVER.get("isbn", {}).get(query[4:].split(" ")[0])
        ids = [idn] if idn else []
    elif "partof=" in query:
        want = set(_re.findall(r"partof=([^\s)]+)", query))
        ids = sorted(i for par, xs in SERVER.get("children", {}).items() if par in want for i in xs)
        if "bbg=A*" in query:                   # print records only: an e-book / audio disc is not one
            ids = [i for i in ids if i not in SERVER.get("online", ())]
    elif query.startswith("idn="):
        want = {x.strip()[4:] for x in query.split(" or ")}
        ids = sorted(i for xs in SERVER["years"].values() for i in xs if i in want)
    else:
        cond = query[len("BASE"):].strip()
        ids = sorted(i for y, xs in SERVER["years"].items() for i in xs if _matches(y, cond))
    start, maxr = int(q["startRecord"][0]), int(q["maximumRecords"][0])
    isbn_of = {v: k for k, v in SERVER.get("isbn", {}).items()}
    body = "".join('<record xmlns="http://www.loc.gov/MARC21/slim"><leader>%s</leader>'
                   '<controlfield tag="001">%s</controlfield>%s</record>'
                   % ("00000nam a22000008c 4500" if i in SERVER.get("announced", ()) else "00000pam a2200000 cc4500", i, '<datafield tag="020" ind1=" " ind2=" "><subfield code="a">%s</subfield></datafield>' % isbn_of[i]
                      if i in isbn_of else "") for i in ids[start - 1:start - 1 + maxr])
    return _Resp('<searchRetrieveResponse><numberOfRecords>%d</numberOfRecords><records>%s</records>'
                 '</searchRetrieveResponse>' % (len(ids), body))


saved = (S.CACHE, S.STAMP, S.NETLOG, S.OFFLINE, S.REFRESH_DAYS, S.urllib.request.urlopen, S.time.sleep,
         E.CURRENT_YEAR, S.time.time, E.PARENT_INDEX, E.CHILD_INDEX)
tmp = tempfile.mkdtemp(prefix="dnb-fetch-")
S.CACHE, S.STAMP, S.NETLOG = tmp, os.path.join(tmp, ".stamp"), os.path.join(tmp, "netlog.tsv")
S.OFFLINE, S.REFRESH_DAYS = False, 0
S.urllib.request.urlopen = fake_urlopen
def _sleep(secs):
    SLEEPS.append(secs)
    CLOCK[0] += secs


S.time.sleep = _sleep
S.time.time = lambda: CLOCK[0]
E.PARENT_INDEX = os.path.join(tmp, "dnb-parents.json")
E.CHILD_INDEX = os.path.join(tmp, "dnb-children.json")
try:
    SERVER["years"] = {2025: ["a1", "a2"], 2026: ["b1"], None: ["n1"]}
    E.CURRENT_YEAR = 2026
    got, gap, _ = E.run_channel("t", "BASE", 2025, (), verbose=False)
    eq("cold run: every record, no gap (incl. the no-year remainder)", (sorted(got), gap), (["a1", "a2", "b1", "n1"], 0))
    eq("throttle: consecutive requests are >= 3 s apart",
       min(b - a for a, b in zip(AT, AT[1:])) >= 3.0 and len(AT) > 3, True)
    n = len(CALLS)
    E.run_channel("t", "BASE", 2025, (), verbose=False)
    eq("rerun: zero requests", len(CALLS) - n, 0)

    # late records: one in a refreshed year, one in a frozen older year
    SERVER["years"][2026].append("b2")
    SERVER["years"].setdefault(2020, []).append("z1")
    for f in os.listdir(tmp):
        os.utime(os.path.join(tmp, f), (_time.time() - 3 * 86400,) * 2)
    got, gap, refreshed = E.run_channel("t", "BASE", 2025, (), verbose=False)
    eq("refresh run: plain rerun keeps the cache (no refresh window)", sorted(got), ["a1", "a2", "b1", "n1"])
    S.REFRESH_DAYS = 1
    got, gap, refreshed = E.run_channel("t", "BASE", 2025, (), verbose=False)
    eq("refresh run: the current year and the frozen slice's late record both arrive, no gap",
       (sorted(got), gap, refreshed), (["a1", "a2", "b1", "b2", "n1", "z1"], 0, True))
    S.REFRESH_DAYS = 0
    E.CURRENT_YEAR = 2027                       # year rollover: new slice urls, cached total
    got, gap, _ = E.run_channel("t", "BASE", 2025, (), verbose=False)
    eq("year rollover: no false gap", (len(got), gap), (6, 0))

    # politeness on refusal
    SLEEPS.clear()
    SERVER["refuse"] = 1
    txt = S.get(S.url_for("BASE and jhr=1999"))
    eq("one 429: waits out Retry-After (7 s), then succeeds", (7 in SLEEPS, "numberOfRecords" in txt), (True, True))
    SERVER["refuse"] = 1
    try:
        S.get(S.url_for("BASE and jhr=1998"))
        eq("a second 429 in the run stops it", "no exception", "DnbThrottled")
    except S.DnbThrottled:
        eq("a second 429 in the run stops it", True, True)
    SERVER["refuse"], S._refusals[0] = 0, 0
    SERVER["diagnostic"] = True
    u = S.url_for("BASE and bad query")
    try:
        S.get(u)
        eq("an SRU diagnostic raises", "no exception", "DnbDiagnostic")
    except S.DnbDiagnostic:
        eq("an SRU diagnostic raises and is not cached", os.path.exists(S.cache_path(u)), False)
    SERVER["diagnostic"] = False
    S.OFFLINE = True
    try:
        S.get(S.url_for("BASE and jhr=1900"))
        eq("offline: a cache miss raises", "no exception", "DnbOfflineMiss")
    except S.DnbOfflineMiss:
        eq("offline: a cache miss raises", True, True)
    S.REFRESH_DAYS = 1
    for f in os.listdir(tmp):
        os.utime(os.path.join(tmp, f), (_time.time() - 3 * 86400,) * 2)
    n = len(CALLS)
    E.run_channel("t", "BASE", 2025, (), verbose=False)
    eq("offline: a stale cached copy is served, not refetched", len(CALLS) - n, 0)
    eq("every live request is in the netlog", sum(1 for _ in open(S.NETLOG)), len(CALLS))

    # a refresh run that DNB fails: every result set keeps its previous COMPLETE page set, whole
    def age_all():
        for f in os.listdir(tmp):
            os.utime(os.path.join(tmp, f), (CLOCK[0] - 3 * 86400,) * 2)
    S.OFFLINE, S.REFRESH_DAYS = False, 1
    SERVER["years"][2026] = ["b%03d" % i for i in range(150)]      # a two-page slice
    S.REFRESH_DAYS = 0
    E.CURRENT_YEAR = 2027
    S.search("BASE and jhr=2026", force=True)                       # cache it complete: 150
    S.REFRESH_DAYS = 1
    age_all()
    SERVER["years"][2026] = ["b%03d" % i for i in range(160)]      # DNB has 10 more now ...
    SERVER["fail_later_pages"] = True                               # ... and fails on page 2
    k1 = S.cache_path(S.url_for("BASE and jhr=2026", 1))
    before = open(k1).read()
    n, pages = S.search("BASE and jhr=2026", refresh=True)
    eq("page 2 fails in a refresh: the slice keeps its previous complete set (150), not a partial "
       "or an empty one", (n, S._distinct(pages)), (150, 150))
    eq("... the fresh page 1 was staged, never written to the cache", open(k1).read() == before, True)
    eq("... the run is degraded and names the slice",
       (bool(S.DEGRADED[0]), "BASE and jhr=2026" in S.DEGRADED_QUERIES), (True, True))
    SERVER["fail_later_pages"] = False
    try:
        S.search("BASE and jhr=2035", refresh=True)                # never cached, run degraded
        eq("degraded + a result set with no complete earlier set: fails loudly", "no exception", "DnbIncomplete")
    except S.DnbIncomplete:
        eq("degraded + a result set with no complete earlier set: fails loudly", True, True)
    S.DEGRADED[0], S.DEGRADED_QUERIES[:] = None, []
    age_all()
    SERVER["refuse"], S._refusals[0] = 2, 0
    got, gap, _ = E.run_channel("t", "BASE", 2025, (), verbose=False)
    eq("refresh run + a second 429: every slice whole from the cache, no exception",
       (len(got) >= 150, bool(S.DEGRADED[0])), (True, True))
    S.OFFLINE, S.DEGRADED[0] = True, None      # the measure gate's offline reload of that cache
    got2, _, _ = E.run_channel("t", "BASE", 2025, (), verbose=False)
    eq("an offline re-read of a degraded run's cache sees the same records", sorted(got2) == sorted(got), True)
    S.OFFLINE, S.DEGRADED_QUERIES[:] = False, []
    SERVER["refuse"], S._refusals[0], S.DEGRADED[0] = 0, 0, None

    # first runs stay strict, refresh window or not (CI always sets one)
    fresh = tempfile.mkdtemp(prefix="dnb-cold-")
    S.CACHE = fresh
    for days in (0, 6):
        S.REFRESH_DAYS = days
        SERVER["status"] = 500
        try:
            S.search("BASE and jhr=2026", refresh=True)
            eq("cold cache + HTTP 500 (DNB_REFRESH_DAYS=%d): fails loudly" % days, "no exception", "DnbIncomplete")
        except S.DnbIncomplete:
            eq("cold cache + HTTP 500 (DNB_REFRESH_DAYS=%d): fails loudly" % days, True, True)
        S.DEGRADED[0] = None
    S.CACHE, S.REFRESH_DAYS, SERVER["status"] = tmp, 0, None

    # parents: one request per batch, stable batch urls through the cache index
    SERVER["years"] = {2025: ["p1", "p2", "p3"]}
    E.IDN_BATCH = 2
    n = len(CALLS)
    got = E.fetch_parents({}, {"p1", "p2"}, verbose=False)
    eq("parents fetched once", (sorted(got), len(CALLS) - n), (["p1", "p2"], 1))
    n = len(CALLS)
    got = E.fetch_parents({}, {"p0", "p1", "p2"}, verbose=False)
    eq("a new parent costs one request; the old batch url is kept", len(CALLS) - n, 1)

    # children of known series (channel 4, 2026-12-01): every record DNB files under a series record we hold
    # (`partof=`), batched like the parents and kept stable by an index in the cache; paged once, a refresh run
    # re-pages at most CHILD_REFRESH stale batches (the stalest first); an offline run skips an uncached batch
    SERVER["children"] = {"p1": ["c1", "c2"], "p2": ["c3"], "p0": ["c4"]}
    n = len(CALLS)
    got, t = E.fetch_children({"p1", "p2"}, {"c2": {}}, verbose=False)
    eq("children: one request per batch; a record already held is not returned",
       (sorted(got), len(CALLS) - n, t["children_new"]), (["c1", "c3"], 1, 2))
    n = len(CALLS)
    got, t = E.fetch_children({"p0", "p1", "p2"}, {}, verbose=False)
    eq("children: a new series costs one request, the old batch is served from the cache",
       (sorted(got), len(CALLS) - n), (["c1", "c2", "c3", "c4"], 1))
    S.OFFLINE = True
    got, t = E.fetch_children({"p0", "p1", "p2", "p9"}, {}, verbose=False)
    eq("children offline: an uncached batch is skipped and counted, never fatal",
       (sorted(got), t["children_uncached"]), (["c1", "c2", "c3", "c4"], 1))
    S.OFFLINE = False
    import json as _json
    index = _json.load(open(E.CHILD_INDEX))
    qa, qb = index["p1"], index["p0"]
    os.utime(S.cache_path(S.url_for(qa, 1)), (CLOCK[0] - 9 * 86400,) * 2)       # the stalest
    os.utime(S.cache_path(S.url_for(qb, 1)), (CLOCK[0] - 5 * 86400,) * 2)
    SERVER["children"]["p1"].append("c5")
    SERVER["children"]["p0"].append("c6")
    S.REFRESH_DAYS, E.CHILD_REFRESH, n = 2, 1, len(CALLS)
    got, t = E.fetch_children({"p0", "p1", "p2"}, {}, verbose=False)
    eq("children refresh: CHILD_REFRESH stale batches re-paged a run, the stalest first",
       (sorted(got), len(CALLS) - n, t["children_refreshed"]), (["c1", "c2", "c3", "c4", "c5"], 1, 1))
    S.REFRESH_DAYS, E.CHILD_REFRESH = 0, 10
    # a batch whose cache lost a later page is not cached: offline it is skipped and counted, never an exception
    SERVER["children"]["pz"] = ["z%03d" % i for i in range(101)]            # two pages
    got, t = E.fetch_children({"pz"}, {}, verbose=False)
    eq("children: a two-page batch is paged whole", len(got), 101)
    qz = _json.load(open(E.CHILD_INDEX))["pz"]
    os.remove(S.cache_path(S.url_for(qz, 101)))
    S.OFFLINE = True
    try:
        got, t = E.fetch_children({"pz", "p0"}, {}, verbose=False)
        eq("children offline: a batch missing a page is skipped and counted (no exception)",
           (sorted(got), t["children_uncached"]), (["c4"], 1))
    except Exception as ex:
        eq("children offline: a batch missing a page is skipped and counted (no exception)", type(ex).__name__, None)
    S.OFFLINE = False
    # channel 4 asks for print records only (bbg=A*), as channels 1 and 2 do: an e-book or an audio disc DNB files
    # under a set record is not a print volume (on 2026-12-01 a later stage dropped the 31 audio discs and 1 e-book
    # it brought, by luck: unnumbered, out of scope)
    SERVER["children"]["pe"], SERVER["online"] = ["c8", "e8"], {"e8"}
    got, t = E.fetch_children({"pe"}, {}, verbose=False)
    eq("children: the batch query asks for print records only", sorted(got), ["c8"])
    del SERVER["children"], SERVER["online"]

    # transport gap: a dropped mid-read (http.client.IncompleteRead / HTTPException) and
    # socket.timeout (TimeoutError's alias from 3.10 on, but a distinct class on 3.9) get the
    # same handling as urllib.error.URLError/TimeoutError/ConnectionError -- an ERR netlog line,
    # up to 3 attempts 30 s apart, then raise -- instead of crashing on the first occurrence.
    def err_lines(path):
        return [ln.split("\t")[1] for ln in open(path)]

    calls = [0]

    def flaky_incomplete(req, timeout=None):
        calls[0] += 1
        if calls[0] <= 2:
            raise http.client.IncompleteRead(b"")
        return _Resp('<searchRetrieveResponse><numberOfRecords>0</numberOfRecords></searchRetrieveResponse>')

    S.NETLOG = os.path.join(tmp, "netlog-incomplete.tsv")
    S.urllib.request.urlopen = flaky_incomplete
    SLEEPS.clear()
    txt = S._live(S.url_for("BASE and jhr=1997"))
    eq("IncompleteRead x2 then success: returns the text", "numberOfRecords" in txt, True)
    eq("... 2 ERR netlog lines then a 200", err_lines(S.NETLOG), ["ERR", "ERR", "200"])
    eq("... a 30s wait after each of the 2 failures", SLEEPS.count(30), 2)

    calls[0] = 0

    def always_incomplete(req, timeout=None):
        calls[0] += 1
        raise http.client.IncompleteRead(b"")

    S.NETLOG = os.path.join(tmp, "netlog-incomplete-3x.tsv")
    S.urllib.request.urlopen = always_incomplete
    SLEEPS.clear()
    try:
        S._live(S.url_for("BASE and jhr=1996"))
        eq("IncompleteRead x3 in a row: re-raises", "no exception", "IncompleteRead")
    except http.client.IncompleteRead:
        eq("IncompleteRead x3 in a row: re-raises", True, True)
    eq("... exactly 3 attempts, 3 ERR lines, no 4th wait", (calls[0], err_lines(S.NETLOG)), (3, ["ERR"] * 3))

    calls[0] = 0

    def flaky_timeout(req, timeout=None):
        calls[0] += 1
        if calls[0] <= 2:
            raise socket.timeout("timed out")
        return _Resp('<searchRetrieveResponse><numberOfRecords>0</numberOfRecords></searchRetrieveResponse>')

    S.NETLOG = os.path.join(tmp, "netlog-timeout.tsv")
    S.urllib.request.urlopen = flaky_timeout
    SLEEPS.clear()
    txt = S._live(S.url_for("BASE and jhr=1995"))
    eq("socket.timeout x2 then success (the pre-3.10 alias gap): returns the text",
       "numberOfRecords" in txt, True)
    eq("... 2 ERR netlog lines then a 200", err_lines(S.NETLOG), ["ERR", "ERR", "200"])

    # get()'s own except tuple must list the same two types: _live re-raises the original
    # IncompleteRead once its 3 attempts are spent, and get() must degrade onto the cached
    # response in a refresh run (today's transport errors already do), not crash the stage.
    SERVER["years"], SERVER["refuse"], SERVER["diagnostic"], SERVER["status"] = {1993: ["g1"]}, 0, False, None
    SERVER["fail_later_pages"] = False
    S.NETLOG = os.path.join(tmp, "netlog-get-degrade.tsv")
    u = S.url_for("BASE and jhr=1993", 1, 1)
    S.urllib.request.urlopen = fake_urlopen
    before = S.get(u, force=True)

    def always_incomplete_get(req, timeout=None):
        raise http.client.IncompleteRead(b"")

    for f in os.listdir(tmp):
        os.utime(os.path.join(tmp, f), (CLOCK[0] - 3 * 86400,) * 2)
    S.REFRESH_DAYS, S.urllib.request.urlopen = 1, always_incomplete_get
    txt = S.get(u, refresh=True)
    eq("get(): a refresh where every attempt raises IncompleteRead degrades onto the cached "
       "response (not a crash)", (txt == before, "IncompleteRead" in (S.DEGRADED[0] or "")), (True, True))
    S.DEGRADED[0], S.REFRESH_DAYS = None, 0

    # carried-ISBN recovery (2026-11-07): a carried German volume the channels no longer return is fetched
    # by ISBN once; a record DNB no longer has returns nothing; a cached answer costs no request
    S.urllib.request.urlopen = fake_urlopen
    SERVER["isbn"] = {"9783753936024": "r1", "9783753936031": "r2"}
    have = {"x1": {"leader": "", "cf": {"001": "x1"}, "df": [("020", " ", " ", [("a", "9783753936000")])]}}
    n0 = len(CALLS)
    got, tally = E.recover_carried(have, {"9783753936000", "9783753936024", "9783753936031", "9789999999990"}, verbose=False)
    eq("recover_carried: the ISBNs no record carries are fetched, one request each (the one present is not)",
       (sorted(got), tally["recover_missing"], tally["recover_found"], len(CALLS) - n0), (["r1", "r2"], 3, 2, 3))
    eq("... the record carries its ISBN", M.isbns(got["r1"]), ["9783753936024"])
    n1 = len(CALLS)
    got2, tally2 = E.recover_carried(have, {"9783753936024", "9789999999990"}, verbose=False)
    eq("... a second run is served from the cache", (sorted(got2), len(CALLS) - n1), (["r1"], 0))
    E.RECOVER_MAX, n2 = 1, len(CALLS)
    got3, tally3 = E.recover_carried({}, {"9783753936024", "9783753936031", "9783753936050", "9783753936067"}, verbose=False)
    eq("... at most RECOVER_MAX new lookups a run, lowest ISBNs first (cached answers are free); the rest are counted",
       (sorted(got3), tally3["recover_found"], tally3["recover_deferred"], len(CALLS) - n2), (["r1", "r2"], 2, 1, 1))
    E.RECOVER_MAX = 60
    # 2026-12-18: an answer is cached for good, so a volume found this way while its record was an announcement
    # kept that copy after the library finished the record: 3 of 34 such volumes were announcements with a
    # planned month. A refresh run re-reads the answers that hold an announcement, and no others.
    SERVER["isbn"]["9783753936081"], SERVER["announced"] = "r8", {"r8"}
    got5, _ = E.recover_carried({}, {"9783753936024", "9783753936081"}, verbose=False)
    eq("... an announcement found by its ISBN", (sorted(got5), M.is_announcement(got5["r8"])), (["r1", "r8"], True))
    SERVER["announced"] = set()                                # the library finishes the record
    for f in os.listdir(tmp):
        os.utime(os.path.join(tmp, f), (CLOCK[0] - 3 * 86400,) * 2)
    n5 = len(CALLS)
    got6, _ = E.recover_carried({}, {"9783753936024", "9783753936081"}, verbose=False)
    eq("... not a refresh run: the cached answers, however old", (M.is_announcement(got6["r8"]), len(CALLS) - n5), (True, 0))
    S.REFRESH_DAYS = 1
    got7, _ = E.recover_carried({}, {"9783753936024", "9783753936081"}, verbose=False)
    eq("... a refresh run re-reads the answer that held an announcement, and only that one",
       (M.is_announcement(got7["r8"]), sorted(got7), len(CALLS) - n5), (False, ["r1", "r8"], 1))
    n7 = len(CALLS)
    got8, _ = E.recover_carried({}, {"9783753936024", "9783753936081"}, verbose=False)
    eq("... and once it holds a finished record it is left alone again", len(CALLS) - n7, 0)
    S.REFRESH_DAYS = 0
    del SERVER["isbn"]["9783753936081"], SERVER["announced"]
    S.urllib.request.urlopen = always_incomplete_get           # DNB failing on every attempt
    got4, tally4 = E.recover_carried({}, {"9783753936074"}, verbose=False)
    eq("... a DNB failure skips the lookup (counted) and never fails the build", (got4, tally4["recover_failed"]), ({}, 1))
    S.urllib.request.urlopen = fake_urlopen
    S.DEGRADED[0], S.DEGRADED_QUERIES[:] = None, []
    del SERVER["isbn"]
finally:
    (S.CACHE, S.STAMP, S.NETLOG, S.OFFLINE, S.REFRESH_DAYS, S.urllib.request.urlopen, S.time.sleep,
     E.CURRENT_YEAR, S.time.time, E.PARENT_INDEX, E.CHILD_INDEX) = saved
    S.DEGRADED[0], S.DEGRADED_QUERIES[:], E.IDN_BATCH = None, [], 30

# ---- a degraded build never publishes; too many retired German volumes fail the contract ----
import subprocess
pub = tempfile.mkdtemp(prefix="dnb-publish-")
os.makedirs(os.path.join(pub, "build"))
os.makedirs(os.path.join(pub, "export"))
# publish.sh cd's to its own repo root and writes build/version.json there: run a copy, so the
# test never touches the real build/
import shutil
shutil.copy(os.path.join(ROOT, "export", "publish.sh"), os.path.join(pub, "export", "publish.sh"))
art = os.path.join(pub, "build", "a.sqlite")
A = sqlite3.connect(art)
A.executescript("""CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
    CREATE TABLE series (gcd_series_id INTEGER, tome_id TEXT, language TEXT);
    CREATE TABLE volumes (gcd_series_id INTEGER, tome_id TEXT);
    INSERT INTO meta VALUES('gcd_dump','opentome-2026-09-24'), ('alias_provenance','opentome'),
                           ('licence','x'), ('dnb_degraded','{"reason": "HTTP 502"}');""")
A.commit()
env = dict(os.environ, PUBLISH="1")
r = subprocess.run(["bash", os.path.join(pub, "export", "publish.sh"), art], cwd=pub, env=env,
                   capture_output=True, text=True)
eq("publish.sh refuses a build with meta.dnb_degraded", (r.returncode, "dnb_degraded" in r.stderr), (1, True))
env["PUBLISH"] = "0"
r = subprocess.run(["bash", os.path.join(pub, "export", "publish.sh"), art], cwd=pub, env=env,
                   capture_output=True, text=True)
eq("... but its dry run (the weekly build's manifest step) still passes and says so",
   (r.returncode, "DNB DEGRADED" in r.stderr), (0, True))

# ---- an unreachable DNB (the CI probe's DNB_UNREACHABLE=1 next to DNB_OFFLINE=1) is an offline build of the
# complete cache: recorded as meta dnb:offline, never degraded, and publish.sh accepts it, saying so ----
_nov15 = datetime.datetime(2026, 11, 15, 12, tzinfo=datetime.timezone.utc).timestamp()
eq("offline_note: DNB_UNREACHABLE=1 writes the note with the last live DNB request's day",
   (B.offline_note({"DNB_UNREACHABLE": "1"}, last_request=_nov15) or {}).get("last_dnb_request"), "2026-11-15")
eq("offline_note: without a stamp the day is unknown, the note still stands",
   (B.offline_note({"DNB_UNREACHABLE": "1"}, last_request=None) or {}).get("last_dnb_request"), None)
eq("offline_note: a reachable DNB writes nothing", B.offline_note({}, last_request=_nov15), None)
A.executescript("""DELETE FROM meta WHERE key='dnb_degraded';
    INSERT INTO meta VALUES('dnb_offline','{"reason": "unreachable", "last_dnb_request": "2026-11-15"}');""")
A.commit()
r = subprocess.run(["bash", os.path.join(pub, "export", "publish.sh"), art], cwd=pub, env=env,
                   capture_output=True, text=True)
eq("publish.sh accepts an offline build of the complete cache (meta.dnb_offline) and says so",
   (r.returncode, "DNB OFFLINE" in r.stderr, "refusing" in r.stderr), (0, True, False))

sys.path.insert(0, os.path.join(ROOT, "export"))
import importlib
TA = importlib.import_module("test_artifact")
carry = os.path.join(pub, "carry.sqlite")
C = sqlite3.connect(carry)
C.executescript("CREATE TABLE series (gcd_series_id INTEGER, tome_id TEXT, language TEXT);"
                "CREATE TABLE volumes (gcd_series_id INTEGER, tome_id TEXT);"
                "INSERT INTO series VALUES(1, 'rl_x', 'de');")
C.executemany("INSERT INTO volumes VALUES(1, ?)", [("v_%03d" % i,) for i in range(30)])
C.commit()
A.executescript("INSERT INTO series VALUES(1, 'rl_x', 'de');"
                "CREATE TABLE id_redirect (old_tome_id TEXT, new_tome_id TEXT);")
A.executemany("INSERT INTO id_redirect VALUES(?, 'rl_x')", [("v_%03d" % i,) for i in range(30)])
A.commit()
TA.FAILS[:] = []
TA.run_ids(art, carry)
eq("30 carried German volumes redirected away in one build: the contract fails",
   any("retired in one build" in f for f in TA.FAILS), True)
A.executemany("INSERT INTO volumes VALUES(1, ?)", [("v_%03d" % i,) for i in range(10)])
A.commit()
TA.FAILS[:] = []
TA.run_ids(art, carry)
eq("20 retired: within the allowance", TA.FAILS, [])
# Reviewed line retirements (2026-12-01, test_artifact.RETIRED_LINES_OK): the cap counts the unlisted ones only
carry7, art7 = os.path.join(pub, "carry7.sqlite"), os.path.join(pub, "art7.sqlite")
C7, A7 = sqlite3.connect(carry7), sqlite3.connect(art7)
for d in (C7, A7):
    d.executescript("CREATE TABLE series (gcd_series_id INTEGER, tome_id TEXT, language TEXT);"
                    "CREATE TABLE volumes (gcd_series_id INTEGER, tome_id TEXT);"
                    "INSERT INTO series VALUES(1, 'rl_keep', 'de');")
C7.executemany("INSERT INTO series VALUES(?, ?, 'de')", [(n + 2, "rl_r%02d" % n) for n in range(12)])
A7.execute("CREATE TABLE id_redirect (old_tome_id TEXT, new_tome_id TEXT, reason TEXT, old_series_id INTEGER)")
A7.executemany("INSERT INTO id_redirect VALUES(?, 'rl_keep', 'retired', ?)", [("rl_r%02d" % n, n + 2) for n in range(12)])
C7.commit(); A7.commit()
TA.FAILS[:] = []
TA.run_ids(art7, carry7)
eq("12 lines retired into their work's main line: over the cap",
   any("carried lines retired" in f for f in TA.FAILS), True)
TA.RETIRED_LINES_OK.update({"rl_r00": "test: reviewed", "rl_r01": "test: reviewed"})
try:
    TA.FAILS[:] = []
    TA.run_ids(art7, carry7)
    eq("... two of them reviewed: the other 10 are within the cap", TA.FAILS, [])
finally:
    del TA.RETIRED_LINES_OK["rl_r00"], TA.RETIRED_LINES_OK["rl_r01"]
    TA.FAILS[:] = []

# ---- a set filed in sections, German JP round (2026-11-07): the first-catalogued section stays the set ----
# Pokémon / Gorgeous Carat shape: 245 $n '[...]' $p '<arc>' $n '1' ... each arc counted from 1. The published line
# holds the first-seen volume per number, which is the arc catalogued first: that arc keeps 'dnb:<set IDN>', its
# name and every id; the later arc is a new line 'dnb:<set IDN>#<arc>'.
SP = "1800000000"
sparent = rec(SP, ("245", [("a", "Sample arcs")]), ("264", [("b", "Altraverse GmbH")]), parent=True)
def svol(idn, arc, num, isbn):
    return vol(idn, None, isbn, series="Sample arcs", parent=SP,
               extra=(("245", [("a", "Sample arcs"), ("n", "[...]"), ("p", arc), ("n", num)]),))
srecs = {r["cf"]["001"]: r for r in (svol("1800000011", "Rot und Blau", "1", "9783753900011"),
                                     svol("1800000012", "Rot und Blau", "2", "9783753900028"),
                                     svol("1800000013", "Rot und Blau", "3", "9783753900035"),
                                     svol("1800000021", "Gold", "1", "9783753900042"),
                                     svol("1800000022", "Gold", "2", "9783753900059"))}
for r in srecs.values():                                   # vol() wrote a plain 245 first: the sectioned one counts
    r["df"] = [f for f in r["df"] if not (f[0] == "245" and len(f[3]) == 1)]
sk, _ = B.select(srecs, {SP: sparent})
sg, _ = B.twins(sk)
sp_all = {SP: sparent}
sp_all.update(B.split_sections(sg, sp_all, home=True))
scl = B.cluster(sg, sp_all)
slines = {k: B.shape_line(k, gs, sp_all)[0] for k, gs in scl.items()}
eq("JP round: the first-catalogued arc stays the set, the other arc is a section line",
   {k: (ln["name"], sorted(v["number"] for v in ln["vols"])) for k, ln in slines.items()},
   {"dnb:1800000000": ("Sample arcs", ["1", "2", "3"]), "dnb:1800000000#gold": ("Sample arcs – Gold", ["1", "2"])})
eq("JP round: the set's own title is a title of the section line; its ids are its own key's",
   ("Sample arcs" in slines["dnb:1800000000#gold"]["titles"], slines["dnb:1800000000"]["rl_id"] == B._id("rl_", "dnb:1800000000")),
   (True, True))
sg2, _ = B.twins(sk)                                      # fresh groups: split_sections re-files them in place
sp_k = {SP: sparent}
sp_k.update(B.split_sections(sg2, sp_k, home=False))
eq("KR/CN round (home=False): every section moves, as published on 11-06",
   sorted(B.cluster(sg2, sp_k)), ["dnb:1800000000#gold", "dnb:1800000000#rotundblau"])
eq("a section key's url is the set record's", B.url("1800000000#gold"), "https://d-nb.info/1800000000")

# --- known sets (2026-12-27): a set no channel finds is seeded by its record; its children come with channel 4 ---
_saved = {n: getattr(E, n) for n in ("run_channel", "fetch_parents", "fetch_children", "bridge_ebooks")}
_asked = []
E.run_channel = lambda *a, **k: ({}, 0, False)
E.bridge_ebooks = lambda e, p: ({}, {})
E.fetch_parents = lambda have, want, verbose=True: _asked.append(set(want)) or {k: k for k in want}
E.fetch_children = lambda series, have, verbose=True: _asked.append(set(series)) or ({}, {})
try:
    _r, _p, _t = E.enumerate_all(verbose=False)
finally:
    for _n, _f in _saved.items():
        setattr(E, _n, _f)
eq("known sets: the first German Sailor Moon edition's set record is fetched as a parent",
      "955283434" in _asked[0] and "955283434" in _p, True)
eq("known sets: ... and its volumes are asked for as children", "955283434" in _asked[1], True)

print()
if FAILS:
    print("%d FAILED: %s" % (len(FAILS), FAILS))
    sys.exit(1)
print("all dnb tests passed")
