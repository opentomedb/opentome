"""Unit tests for the tier-0 parser. Run: python3 tier0/test_parser.py

Every case here is a shape that was measured in the corpus and mis-handled
before (docs/cleanup-v2.md). No network: everything is synthetic wikitext.
"""
import contextlib, io, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from wikipedia_volumes import parse_date, canon_number, parse_volumes, parse_chapters, _is_blank, FR_MONTHS, _clean
from isbn import isbn_market, normalise_isbn
from collapse import collapse_licensed
import release_lines as RL
import main_articles as MA

FAILS = []


def eq(label, got, want):
    ok = got == want
    print(("  ok   " if ok else "  FAIL ") + label + ("" if ok else f"  got={got!r} want={want!r}"))
    if not ok:
        FAILS.append(label)


# ---- dates -------------------------------------------------------------
eq("plain mdy", parse_date("October 13, 2013<ref>x</ref>"), ("2013-10-13", "day"))
eq("mdy no comma", parse_date("May 4 2020"), ("2020-05-04", "day"))
eq("3-letter month", parse_date("Nov 3, 2021"), ("2021-11-03", "day"))
eq("{{start date}}", parse_date("{{start date|2023|2|9}}"), ("2023-02-09", "day"))
eq("{{Start date|df}}", parse_date("{{Start date|2023|2|9|df=y}}"), ("2023-02-09", "day"))
eq("{{dts}} numeric", parse_date("{{dts|2020|4|21}}"), ("2020-04-21", "day"))
# 2026-12-07: {{end date}} was never expanded, so an infobox `last` written with it read as absent and the
# work as ongoing (53 works: a series that ended in 1994 among them).
eq("{{end date}}", parse_date("{{end date|2017|7|28}}"), ("2017-07-28", "day"))
eq("{{End date|y|m}} is a month", parse_date("{{End date|1994|4}}"), ("1994-04", "month"))
eq("{{end date|df=yes|...}}", parse_date("{{end date|df=yes|1997|02|28}}"), ("1997-02-28", "day"))
eq("{{end-date}} text", parse_date("{{end-date|April 21, 2020}}"), ("2020-04-21", "day"))
# ...and once it was, a range written as two templates around a dash template lost its day: the dash template
# was dropped and the two dates ran together ("2018-04-012018-07-06" reads as a month). A dash template separates.
eq("a range across {{snd}}: the first date, to the day",
   parse_date('{{start date|2018|04|01}}{{snd}}{{end date|2018|07|06}}<ref name="q"/>'), ("2018-04-01", "day"))
eq("a range across {{ndash}}", parse_date("{{start date|2018|04|01}}{{ndash}}{{end date|2018|07|06}}"), ("2018-04-01", "day"))
eq("a date, {{snd}} and a word", parse_date("{{start date|2025|07|29}}{{snd}}present"), ("2025-07-29", "day"))
eq("{{dts}} text", parse_date("{{dts|April 21, 2020}}"), ("2020-04-21", "day"))
eq("fr {{date|d|mois|y}}", parse_date("{{date|16|juillet|2010}}", FR_MONTHS), ("2010-07-16", "day"))
eq("fr {{Date|d mois y}}", parse_date("{{Date|16 septembre 2010}}", FR_MONTHS), ("2010-09-16", "day"))
eq("fr {{Date|dd|MM|yyyy}}", parse_date("{{Date|10|03|1998}}", FR_MONTHS), ("1998-03-10", "day"))
eq("fr 1er", parse_date("{{date|1er|janvier|2010}}", FR_MONTHS), ("2010-01-01", "day"))
eq("fr {{date rapide}}", parse_date("{{date rapide|2010|3|17}}", FR_MONTHS), ("2010-03-17", "day"))
eq("fr {{date-}}", parse_date("{{date-|2 octobre 1975}}", FR_MONTHS), ("1975-10-02", "day"))
eq("month only", parse_date("September 2003"), ("2003-09", "month"))
eq("year only", parse_date("2019"), ("2019", "year"))
eq("invalid day degrades", parse_date("February 30, 2020"), ("2020-02", "month"))
eq("dash is none", parse_date("—"), (None, "none"))
eq("TBA is none", parse_date("TBA"), (None, "none"))

# ---- placeholders ------------------------------------------------------
for v in ("", " ", "—", "-", "&mdash;", "N/A", "N/A (Part of omnibus volume 3)", "TBA", "{{nc}}", "?"):
    eq(f"blank {v!r}", _is_blank(v), True)
eq("not blank", _is_blank("978-1-61262-420-4"), False)

# ---- volume labels -----------------------------------------------------
eq("01 -> 1", canon_number("01")[:2], ("1", "int"))
eq("1.0 -> 1", canon_number("1.0")[:2], ("1", "int"))
eq("1 (18) dual", canon_number("1 (18)")[:2], ("1", "int"))
eq("Volume 3", canon_number("Volume 3")[:2], ("3", "int"))
eq("9 RE:", canon_number("9 RE:")[:2], ("9", "int"))
eq("7.5 decimal", canon_number("7.5")[:2], ("7.5", "decimal"))
eq("17-18 range", canon_number("17-18")[:2], ("17-18", "range"))
eq("SP special", canon_number("SP")[:2], ("SP", "special"))
eq("Ex3 special", canon_number("Ex3")[:2], ("Ex3", "special"))
eq("dash blank", canon_number("—")[1], "blank")
eq("katakana dash blank", canon_number("ー")[1], "blank")

# ---- isbn --------------------------------------------------------------
eq("978-4 JP", isbn_market("9784063842760"), "JP")
eq("978-1 EN", isbn_market("9781612624204"), "EN")
eq("979-8 EN", isbn_market("9798888779347"), "EN")
eq("979-11 KR", isbn_market("9791170336662"), "KR")
eq("979-10 FR", isbn_market("9791030000000"), "FR")
eq("978-89 KR", isbn_market("9788912345678"), "KR")
eq("978-2 FR", isbn_market("9782723456789"), "FR")
eq("JAN rejected", normalise_isbn("4573000000000"), (None, None))
eq("isbn10 -> 13", normalise_isbn("4088735048")[0], "9784088735047")

# ---- emission rule -----------------------------------------------------
W = """
{{Graphic novel list/header |Language = Japanese |SecondLanguage = English}}
{{Graphic novel list
 | VolumeNumber    = 1
 | OriginalRelDate = March 17, 2010
 | OriginalISBN    = 978-4-06-384276-0
 | LicensedRelDate = June 19, 2012
 | LicensedISBN    = 978-1-61262-024-4
}}
{{Graphic novel list
 | VolumeNumber    = 02
 | OriginalRelDate = {{start date|2010|7|16}}
 | OriginalISBN    = 978-4-06-384299-9
 | LicensedRelDate = —
 | LicensedISBN    =
}}
{{Graphic novel list
 | VolumeNumber    = 3
 | OriginalRelDate =
 | OriginalISBN    =
 | LicensedRelDate = N/A (Part of omnibus volume 1)
 | LicensedISBN    =
 | Title           = Announced Title
}}
{{Graphic novel list
 | VolumeNumber    = 4
 | RelDate         = January 5, 2020
 | ISBN            = 979-11-7033-666-2
 | LicensedRelDate = March 2, 2021
 | LicensedISBN    = 978-1-9753-1943-4
}}
{{Graphic novel list/footer}}
"""
recs = parse_volumes(W, "List of Test chapters", "en")
eq("4 rows parsed", len(recs), 4)
r1, r2, r3, r4 = recs
eq("row1 both markets", sorted(r1["markets"]), ["licensed", "original"])
eq("row1 JP market", r1["markets"]["original"]["market"], "JP")
eq("row2 number canon", r2["volume"], "2")
eq("row2 start-date parsed", r2["markets"]["original"].get("date"), "2010-07-16")
eq("row2 NO phantom EN entry", "licensed" in r2["markets"], False)
eq("row3 announced JP only", (r3.get("announced"), list(r3["markets"])), (True, ["original"]))
eq("row3 title kept", r3.get("title"), "Announced Title")
eq("row4 Korean original -> KR", r4["markets"]["original"]["market"], "KR")
eq("row4 EN licensed", r4["markets"]["licensed"]["market"], "EN")

FRW = """
{{TomeBD|volume=1|langage_unique=oui|sortie_1={{date|16|juillet|2010}}|isbn_1=978-4-06-384276-0|sortie_2=|isbn_2=}}
{{TomeBD|volume=2|langage_unique=non|sortie_1=2010|isbn_1=978-4-06-384299-9|sortie_2={{Date|10|03|1998}}|isbn_2=978-2-7234-5678-9}}
"""
fr = parse_volumes(FRW, "Liste des chapitres de Test", "fr")
eq("fr single-language skips licensed", list(fr[0]["markets"]), ["original"])
eq("fr licensed FR numeric date", fr[1]["markets"]["licensed"].get("date"), "1998-03-10")

# ---- per-market title (2026-09-21) -------------------------------------
# a separate small fixture: adding this row to W would break "4 rows parsed"
W_TITLE = """
{{Graphic novel list
 | VolumeNumber    = 1
 | OriginalTitle   = アインクラッド
 | LicensedTitle   = Aincrad
 | OriginalRelDate = April 10, 2009
 | OriginalISBN    = 978-4-06-384276-0
 | LicensedRelDate = April 15, 2014
 | LicensedISBN    = 978-1-61262-024-4
}}
"""
recs_title = parse_volumes(W_TITLE, "List of Test chapters", "en")
# per-market title (2026-09-21): the licensed row must not carry the Japanese title
r = next(x for x in recs_title if x["volume"] == "1")
eq("row title is still the first non-blank field", r["title"], "アインクラッド")
eq("original title", r.get("title_original"), "アインクラッド")
eq("licensed title", r.get("title_licensed"), "Aincrad")
eq("Nihongo2 template is unwrapped", _clean("{{Nihongo2|Boruto!!|ボルト}}"), "Boruto!!")
eq("nihongo is case-insensitive", _clean("{{Nihongo|Aincrad|アインクラッド|Ainkuraddo}}"), "Aincrad")
eq("japonais keeps the non-Japanese text", _clean("{{japonais|ノー・ガール・ノー・クライ<br />|Nō Gāru Nō Kurai / No Girl No Cry|| }}"), "No Girl No Cry")
eq("japonais with a leading French slot", _clean("{{Japonais|Asagao et Kase-san|あさがおと加瀬さん。|Asagao to Kase-san.}}"), "Asagao et Kase-san")
eq("japonais with an empty first slot falls back to the romaji", _clean("{{Japonais||あさがおと加瀬さん。|Asagao to Kase-san.}}"), "Asagao to Kase-san.")
eq("br is a space", _clean("Aincrad<br />Part 2"), "Aincrad Part 2")
eq("ruby keeps the base text", _clean("いとしき<ruby>歳月<rp>(</rp><rt>としつき</rt><rp>)</rp></ruby>(前編)"), "いとしき歳月(前編)")
eq("an unterminated comment is not a title", _clean("<!--"), "")
eq("angle brackets in plain text survive", _clean("境界線上のホライゾンI<上>"), "境界線上のホライゾンI<上>")

# ---- _clean nested-template unwrap (2026-09-23 follow-up) ---------------
# The old regex unwrap only matched up to the FIRST '}}' it found, so a
# template nesting another template leaked a stray '}}' (or, when the outer
# match failed to close at all, a stray '|'). _clean now walks every
# top-level {{...}} brace-balanced, the same depth counter _templates() uses.
eq("japonais survives a nested nowrap (no leaked '}}')",
   _clean("{{japonais|A|B|{{nowrap|C}}}}"), "A")
eq("japonais with a nested nowrap earlier in the slot list",
   _clean("{{japonais|A|{{nowrap|B}}|C}}"), "A")
eq("nihongo with a nested lang template (no leaked '}}')",
   _clean("{{Nihongo|Attack on Titan|{{lang|ja|進撃の巨人}}|Shingeki no Kyojin}}"), "Attack on Titan")
eq("an unterminated nested template stays literal (still markup, not garbled)",
   _clean("{{japonais|A|{{nowrap|B}}"), "{{japonais|A|{{nowrap|B}}")

# ---- pass-through templates + recursive unwrap on the returned slot -----
# (review round 1, finding 5): _unwrap_one used to return the chosen slot
# RAW, so a template nested inside it (not alongside it) still leaked. These
# are the real shapes found by re-measuring every cached title value:
# {{ruby-ja}}/{{lang}}/{{langue}}/{{nowrap}} are pure wrappers around real
# title text, not noise, and a bare roman-numeral template name ({{I}}..
# {{XII}}) is a volume/part number, not noise either.
eq("ruby-ja passes through its base (first) parameter",
   _clean("{{ruby-ja|恐ろしき恋人|おそろしきこいびと}}"), "恐ろしき恋人")
eq("fr langue passes through its LAST positional parameter (not the language code)",
   _clean("{{Langue|en|Kase-san and Morning Glories}}"), "Kase-san and Morning Glories")
eq("nowrap passes through its parameter", _clean("{{nowrap|Some Text}}"), "Some Text")
eq("a bare roman-numeral template name passes through as the numeral",
   _clean("{{XII}}"), "XII")
eq("a roman-numeral template nested inside plain text passes through in place",
   _clean('Dai-yon-bu "Kizoku-in no jisho tosho iin {{VIII}}"'),
   'Dai-yon-bu "Kizoku-in no jisho tosho iin VIII"')
eq("nihongo's returned slot is itself recursively unwrapped (a nested roman numeral)",
   _clean("{{Nihongo|Part {{VIII}} Title|パート8}}"), "Part VIII Title")
eq("japonais's returned slot is itself recursively unwrapped (a nested ruby-ja)",
   _clean("{{japonais|{{ruby-ja|恐ろしき恋人|おそろしきこいびと}}|オソロシキ}}"), "恐ろしき恋人")
# a real interlanguage-link template ({{ill}}) is not a roman numeral just because
# every one of its letters is also a roman-numeral letter -- caught by re-measuring
# the fix over .cache/ (review round 1's re-measure step)
eq("{{ill}} is not mistaken for a roman numeral", _clean("Denma S.E. {{ill|Rami Record|ko|라미레코드}}"), "Denma S.E.")
eq("a lowercase word made only of IVXLCDM letters is not a roman numeral", _clean("{{mix}}"), "")
eq("a real uppercase roman numeral still passes through", _clean("{{XII}}"), "XII")

# ---- omnibus collapse --------------------------------------------------
def rec(n, isbn, date, pos):
    return {"volume": str(n), "_offset": pos, "medium": "manga", "line": "X",
            "markets": {"original": {"market": "JP", "isbn13": f"978400000000{n}"},
                        "licensed": {"market": "EN", "isbn13": isbn, "date": date}}}
vin = [rec(1, "A", "2013-10-13", 10), rec(2, "A", "2013-10-13", 20),
       rec(3, "B", "2014-01-21", 30), rec(4, "B", "2014-01-21", 40),
       rec(5, "C", "2026-10-06", 50)]
out = collapse_licensed(vin)
lic = [(r["volume"], r["markets"].get("licensed")) for r in out]
eq("collapse keeps JP rows", len(out), 5)
eq("collapse: 3 EN volumes", sum(1 for _, m in lic if m), 3)
eq("collapse: EN renumbered", [m["number"] for _, m in lic if m], ["1", "2", "3"])
eq("collapse: composition (single row maps too)", [m.get("contains") for _, m in lic if m], [[1, 2], [3, 4], [5]])
eq("collapse: first-of-run keeps date", lic[0][1]["date"], "2013-10-13")
# a line with no runs is untouched
plain = [rec(1, "A", "2020", 1), rec(2, "B", "2021", 2)]
eq("no-run line untouched", [(r["markets"]["licensed"].get("number"), r["markets"]["licensed"].get("contains")) for r in collapse_licensed(plain)], [(None, None), (None, None)])
# JP-only duplicate ISBNs never collapse (different dates => attribution error, not omnibus)
jp = [rec(1, "A", "2020-01-01", 1), rec(2, "A", "2021-01-01", 2)]
eq("different dates: no collapse", [r["markets"]["licensed"].get("contains") for r in collapse_licensed(jp)], [None, None])
# a French line's only repeated pair is the article's copy-paste, not a double volume (2026-12-07: all 8 such
# lines, checked against BnF's volume numbers). The first row keeps the book, the repeated row keeps its number
# with no data, and the rows after it keep their own numbers.
def lic_of(recs):
    return [(r["volume"], dict(r["markets"]["licensed"]) if "licensed" in r["markets"] else None) for r in recs]
def pair_line(market, tail=("D", "E")):
    rows = [rec(1, "A", "2017-01-04", 10), rec(2, "B", "2017-03-01", 20), rec(3, "C", "2017-05-03", 30),
            rec(4, "C", "2017-05-03", 40)]
    rows += [rec(5 + i, isbn, "2018-0%d-07" % (ord(isbn) - 60), 50 + 10 * i) for i, isbn in enumerate(tail)]
    for r in rows:
        r["markets"]["licensed"]["market"] = market
    return rows
got = lic_of(collapse_licensed(pair_line("FR")))
eq("lone French pair: the repeated row keeps its number, no data, and says whose row it repeats",
   got[3], ("4", {"market": "FR", "held": "repeated-row:3"}))
eq("lone French pair: nothing is renumbered or composed",
   [(v, m.get("isbn13"), m.get("number"), m.get("contains")) for v, m in got if v != "4"],
   [("1", "A", None, None), ("2", "B", None, None), ("3", "C", None, None), ("5", "D", None, None), ("6", "E", None, None)])
got = lic_of(collapse_licensed(pair_line("EN")))
eq("a lone English pair is still one double volume (Haruhi Suzumiya 10-11)",
   [(v, m and m.get("number"), m and m.get("contains")) for v, m in got],
   [("1", "1", [1]), ("2", "2", [2]), ("3", "3", [3, 4]), ("4", None, None), ("5", "4", [5]), ("6", "5", [6])])
doubles = pair_line("FR", tail=("D", "D"))
eq("a French line of several doubles still collapses",
   [m and m.get("contains") for _, m in lic_of(collapse_licensed(doubles))], [[1], [2], [3, 4], None, [5, 6], None])
eq("a lone French pair in a short line still collapses (too few rows to tell)",
   [m and m.get("contains") for _, m in lic_of(collapse_licensed(pair_line("FR", tail=("D",))))],
   [[1], [2], [3, 4], None, [5]])
last = [rec(1, "A", "2017-01-04", 10), rec(2, "B", "2017-03-01", 20), rec(3, "C", "2017-05-03", 30),
        rec(4, "D", "2017-07-05", 40), rec(5, "E", "2018-02-07", 50), rec(6, "E", "2018-02-07", 60)]
for r in last:
    r["markets"]["licensed"]["market"] = "FR"
eq("a lone French pair on the last two rows still collapses (no later row to shift)",
   [m and m.get("contains") for _, m in lic_of(collapse_licensed(last))], [[1], [2], [3], [4], [5, 6], None])

# ---- arc split ------------------------------------------------------
def arc(n, title, pos):
    return {"volume": str(n), "_offset": pos, "medium": "manga", "line": "SAO: Progressive",
            "title": title, "markets": {"original": {"market": "JP", "isbn13": f"978400000{n:04d}"}}}
rows = [arc(i, f"SAO: Progressive {i}", i * 10) for i in range(1, 4)]
rows += [arc(4, "SAO: Progressive: Barcarolle of Froth 1", 40), arc(5, "SAO: Progressive: Barcarolle of Froth 2", 50)]
rows += [arc(6, "SAO: Progressive: Oddity 1", 60)]              # single row: NOT a run
rows += [arc(7, "SAO: Progressive 7", 70)]
sp = RL.split_arcs(rows, "SAO")
eq("arc: base keeps its rows", [r["volume"] for r in sp if r["line"] == "SAO: Progressive"], ["1", "2", "3", "6", "7"])
eq("arc: run becomes its own line", [r["volume"] for r in sp if "Barcarolle" in r["line"]], ["1", "2"])
eq("arc: named after the work", sp[3]["line"], "SAO: Progressive: Barcarolle of Froth")
eq("arc: raw name is the arc alone", sp[3]["line_raw"], "Barcarolle of Froth")
eq("arc: single odd row left alone", sp[5]["line"], "SAO: Progressive")
eq("arc: parent recorded", sp[3].get("arc_of"), "SAO: Progressive")
eq("arc: 'Livre'/'Book' is a number word", RL._stem("Nisemonogatari - Légendes Illusoires : Livre 2"), ("Nisemonogatari - Légendes Illusoires", 2))
eq("arc: 'Book' is a number word", RL._stem("Ascendance of a Bookworm Part 2 Book 3")[1], 3)
w = [arc(i, f"W.I.T.C.H. {i}", i * 10) for i in range(1, 3)]
w += [arc(3, "Part IX. 100% W.I.T.C.H. 1", 30), arc(4, "Part IX. 100% W.I.T.C.H. 2", 40)]
for r in w:
    r["line"] = "W.I.T.C.H."
eq("arc: stem containing (not starting with) the work is qualified",
   RL.split_arcs(w, "W.I.T.C.H.")[2]["line"], "W.I.T.C.H. (Part IX. 100% W.I.T.C.H.)")

# ---- heading classes (heading cleanup A+B, 2026-09-29; spec §3.1) ---------------------------------
# Class 1 names no line (falls through to the work title); class 2 names a medium (sets it, falls
# through); class 3 and anything not listed in the spec keep naming their line (round C).
HW = "A Sign of Affection"
for h in ("Médias", "Média", "MÉDIAS", "Parution", "Production", "Publications", "Publication history",
          "Publication and conception", "Books and publications", "Related media", "Works", "Personnages",
          "Synopsis", "Plot", "Plot summary", "Books", "Book", "Liste de volumes", "Listes des volumes",
          "Liste des tomes", "Détail des volumes", "List of chapters", "Chapter and volume list",
          "Manga volumes", "Tomes 21 à aujourd'hui", "Tome 31 à aujourd’hui", "Volumes 21 à aujourd'hui",
          "Volumes 11 to present"):
    eq("class 1: %r names no line" % h, RL.line_name([h], HW), (HW, HW))
for h, med in (("Roman", "novel"), ("Romans", "novel"), ("Roman illustré", "light_novel"), ("Roman web", "novel"),
               ("Liste des romans", "novel"), ("Novelizations", "novel"), ("Novel series", "novel"),
               ("Web novel", "novel"), ("Liste des light novel", "light_novel"),
               ("Liste des light novels", "light_novel"), ("Liste des volumes du light novel", "light_novel"),
               ("Bande dessinée", "manga"), ("Mangas", "manga"), ("Webtoon", "manhwa")):
    eq("class 2: %r sets the medium" % h, RL.detect_medium([h], HW, default=None), med)
    eq("class 2: %r names no line" % h, RL.line_name([h], HW), (HW, HW))
for h in ("Édition Deluxe", "Première édition", "New edition", "Part 1", "1re partie", "Second series",
          "Truth of Zero", "Jump Comics", "Shueisha Bunko", "English release", "Japanese volume list",
          "Tankōbon editions", "Spin-off manga", "Short stories", "TV series", "Listes des tomes",
          "Informations", "Novel list", "Liste des volumes de la série principale"):
    eq("class 3 / unlisted: %r still names its line" % h, RL.line_name([h], HW), ("%s (%s)" % (HW, h), h))
eq("a closed pagination range is still pagination", RL.line_name(["Tomes 1 à 20"], HW), (HW, HW))
# French ordinal templates ({{1re|partie}} renders "1re partie") are text, not markup to drop: dropping them
# left ": Arc name" and shipped "Work (: Arc name)" (2026-12-01, two French lines)
eq("a French ordinal template is its text", RL._clean_heading("{{1re|partie}} : Kaze-hen"), "1re partie : Kaze-hen")
eq("a bare French ordinal template too", RL._clean_heading("La {{2e}} brigade"), "La 2e brigade")
eq("a heading opening with an ordinal template names its line in full",
   RL.line_name(["{{2de|partie}} : Kaze-hen"], HW), ("%s (2de partie : Kaze-hen)" % HW, "2de partie : Kaze-hen"))
# a title's own closing parenthesis stays: the trim of wrapping " ()" cut it ("... (Film 3.0 (-90 min.)")
eq("a title's own closing parenthesis stays", RL._clean_heading("Film 3.0 (-90 min.)"), "Film 3.0 (-90 min.)")
eq("a wrapping parenthesis still goes", RL._clean_heading("(Kaze-hen)"), "Kaze-hen")
eq("nested closing parentheses all stay", RL._clean_heading("Original release (Kaze Comics (Kaze Press))"),
   "Original release (Kaze Comics (Kaze Press))")
eq("a title's own opening parenthesis stays", RL._clean_heading("(Kaze) Shunki-hen"), "(Kaze) Shunki-hen")
# what the trim took, never more (review 2026-12-01): text it never touched keeps its own (unbalanced) parentheses,
# and a heading cut at both ends gets both back
eq("an untrimmed stray ')' is left alone", RL._clean_heading("1) Arc name"), "1) Arc name")
eq("... inside the text too", RL._clean_heading("Arc (Iyashi-hen)) extra"), "Arc (Iyashi-hen)) extra")
eq("a heading trimmed at both ends gets both back", RL._clean_heading("(Kaze) Shunki-hen (Part 1)"), "(Kaze) Shunki-hen (Part 1)")
eq("an ordinal inside a lang template renders", RL._clean_heading("{{lang|fr|{{1re}} partie}}"), "1re partie")
# ... but a line id is minted from the heading as it was cleaned before the fix (docs/id-scheme.md Guarantee 2: a
# corrected fact never re-keys an id): key=True is that form, byte for byte
for h, k in (("Film 3.0 (-90 min.)", "Film 3.0 (-90 min."), ("{{1re|partie}} : Kaze-hen", ": Kaze-hen"),
             ("(Kaze) Shunki-hen", "Kaze) Shunki-hen"), ("Original release (Kaze Comics (Kaze Press))", "Original release (Kaze Comics (Kaze Press"),
             ("{{lang|fr|{{1re}} partie}}", "{{lang|fr| partie}}"), ("Kaze-hen ({{efn|note}})", "Kaze-hen")):
    eq("key form of %r is the pre-fix cleaning" % h, RL._clean_heading(h, key=True), k)
ksrc = "== Healing Arc (Iyashi-hen) ==\n{{a}}\n== {{2de|partie}} : Kaze-hen ==\n{{b}}\n== Volumes ==\n{{c}}\n"
kout = RL.split(ksrc, "List of A Sign of Affection chapters", HW,
                [{"volume": "1", "_offset": ksrc.index(t)} for t in ("{{a}}", "{{b}}", "{{c}}")])
eq("split: a line is keyed on the pre-fix name (its id never moves) ...",
   [r["line"] for r in kout], [HW + " (Healing Arc (Iyashi-hen)", HW + " (: Kaze-hen)", HW])
nsrc = "== Healing Arc (Iyashi-hen) {{x|{{y}}}} ==\n{{a}}\n"
nout = RL.split(nsrc, "List of A Sign of Affection chapters", HW, [{"volume": "1", "_offset": nsrc.index("{{a}}")}])
eq("split: line_name's own second cleaning is the key form too (a nested template left by the first pass)",
   (nout[0]["line"], nout[0].get("line_title")),
   (HW + " (Healing Arc (Iyashi-hen)", {HW + " (Healing Arc (Iyashi-hen)": HW + " (Healing Arc (Iyashi-hen))"}))
eq("split: ... and carries the name it is written with",
   [r.get("line_title") for r in kout],
   [{HW + " (Healing Arc (Iyashi-hen)": HW + " (Healing Arc (Iyashi-hen))"},
    {HW + " (: Kaze-hen)": HW + " (2de partie : Kaze-hen)"}, None])
eq("an emptied template still leaves no ()", RL._clean_heading("Kaze-hen ({{efn|note}})"), "Kaze-hen")
eq("the article title never reads a heading hint (Cestvs: The Roman Fighter)",
   RL.detect_medium(["Volumes"], "Cestvs: The Roman Fighter", default=None), None)
eq("a heading hint needs the whole heading: an arc 'Le Roman de Chiyo' is no novel section",
   RL.detect_medium(["Le Roman de Chiyo"], HW, default=None), None)
eq("a MEDIUM_HINTS word anywhere in the path still wins over a heading hint",
   RL.detect_medium(["Manga", "Roman"], HW, default=None), "manga")
eq("a heading hint wins over the article title", RL.detect_medium(["Roman"], "Hyouka (manga)", default=None), "novel")
eq("no hint anywhere: the default", RL.detect_medium(["Volumes"], HW), "manga")
# hold=True: the name the collision guard restores -- only for what the round changed
eq("hold: a round-A heading names its line as before the round", RL.line_name(["Médias"], HW, hold=True),
   (HW + " (Médias)", "Médias"))
eq("hold: an open-ended pagination heading too", RL.line_name(["Tomes 21 à aujourd'hui"], HW, hold=True),
   (HW + " (Tomes 21 à aujourd'hui)", "Tomes 21 à aujourd'hui"))
for h in ("Media", "Publications", "Liste des tomes", "Novel series", "Volumes", "Tomes 1 à 20", "Manga"):
    eq("hold: %r was generic before the round and stays generic" % h, RL.line_name([h], HW, hold=True), (HW, HW))
hsrc = ("== Liste des volumes ==\n{{a}}\n== Médias ==\n=== Manga ===\n{{b}}\n"
        "== Tomes 21 à aujourd'hui ==\n{{c}}\n== Édition Deluxe ==\n{{d}}\n== Roman ==\n{{e}}\n")
hrecs = [{"volume": n, "_offset": hsrc.index(tag)} for n, tag in
         (("1", "{{a}}"), ("2", "{{b}}"), ("21", "{{c}}"), ("1", "{{d}}"), ("1", "{{e}}"))]
hout = RL.split(hsrc, "Liste des volumes de Hyouka", "Hyouka", hrecs)
eq("split: 'Médias > Manga' and the open-ended pagination load into the work's own line; "
   "'Roman' is its novel line; 'Édition Deluxe' stays a line",
   [(r["medium"], r["line"]) for r in hout],
   [("manga", "Hyouka"), ("manga", "Hyouka"), ("manga", "Hyouka"), ("manga", "Hyouka (Édition Deluxe)"),
    ("novel", "Hyouka")])
eq("split: a record that fell through a round-A heading carries its held name; the others none",
   [r.get("line_held") for r in hout],
   [None, "Hyouka (Médias)", "Hyouka (Tomes 21 à aujourd'hui)", None, "Hyouka (Roman)"])
eq("split: ... and its pre-round medium (no heading hint: 'Roman' was manga before the round)",
   [r.get("medium_held") for r in hout], [None, "manga", "manga", None, "manga"])
eq("detect_medium(headings=False) is the pre-round rule", RL.detect_medium(["Roman"], "Hyouka", headings=False), "manga")
# Maburaho / Re:Creators (fix F1 ruling 2): a class-2 heading ABOVE a named heading ("Roman illustré >
# Nouvelle") sets no medium -- the line names itself, so no group falls through; it keeps its pre-round
# medium and line id. HEADING_MEDIUM_HINTS take effect only for a group that falls through.
msrc = "== Roman illustré ==\n=== Nouvelle ===\n{{a}}\n=== Histoire secondaire ===\n{{b}}\n"
mout = RL.split(msrc, "Maburaho", "Maburaho", [{"volume": "1", "_offset": msrc.index("{{a}}")},
                                               {"volume": "1", "_offset": msrc.index("{{b}}")}])
eq("split: Maburaho -- a medium heading above a named heading keeps the pre-round medium (and so its line id)",
   [(r["medium"], r["line"], r.get("line_held")) for r in mout],
   [("manga", "Maburaho (Nouvelle)", None), ("manga", "Maburaho (Histoire secondaire)", None)])

# ---- the collision guard (heading cleanup, 2026-09-29; review C1; fix F1 ruling) ------------------
# A round-A group falls through ONLY as a pure duplicate: every one of its volumes lands on a line of
# the same work that already exists (another row, any article, or the catalogue) under the same number
# with the SAME ISBN (a volume without an ISBN: under a number that line already has). Otherwise it
# keeps its pre-round heading name, medium and heading alias.
def grec(n, isbn, pos, market="JP"):
    return {"volume": str(n), "_offset": pos, "markets": {"original": {"market": market, "isbn13": isbn}}}
gmain = "== Manga ==\n{{a}}\n"
gpub = "== Publication and conception ==\n{{b}}\n"
ngnl_a = RL.split(gmain, "No Game No Life", "No Game No Life",
                  [grec(n, "97840406611%02d" % n, gmain.index("{{a}}")) for n in (1, 2)])
ngnl_b = RL.split(gpub, "No Game No Life: Publications", "No Game No Life",
                  [grec(n, "97840406643%02d" % n, gpub.index("{{b}}")) for n in (1, 2, 3)])
held = RL.hold_clashes([("w_ngnl", ngnl_a), ("w_ngnl", ngnl_b)])
eq("guard: the No Game No Life shape (another article's list, same numbers, other ISBNs) is held",
   sorted(held), [(1, "No Game No Life (Publication and conception)")])
eq("guard: ... listing its three volumes (none a duplicate; two clash, the third is not on the line)",
   len(held[(1, "No Game No Life (Publication and conception)")]), 3)
eq("guard: hold() gives the held group its heading name back (and its pre-round medium, manga here too)",
   [(r["medium"], r["line"]) for r in RL.hold(ngnl_b, {"No Game No Life (Publication and conception)"})],
   [("manga", "No Game No Life (Publication and conception)")] * 3)
eq("guard: hold() leaves the other records alone", RL.hold(ngnl_a, {"No Game No Life (Publication and conception)"}), ngnl_a)
gbooks = "== Books ==\n{{b}}\n"
rr = RL.split(gbooks, "Red River", "Red River", [grec(n, "97840945200%02d" % n, gbooks.index("{{b}}")) for n in (1, 2)])
eq("guard: the Red River shape (a line already in the catalogue holds other ISBNs) is held",
   sorted(RL.hold_clashes([("w_rr", rr)], existing=[("w_rr", "manga", "JP", "Red River", "1", "9784091365019"),
                                                    ("w_rr", "manga", "JP", "Red River", "2", "9784091365026")])),
   [(0, "Red River (Books)")])
eq("guard: keys fold case and whitespace like the loader's _id (an existing line named 'red river ' still clashes)",
   sorted(RL.hold_clashes([("w_rr", rr)], existing=[("w_rr", "Manga", "jp", " red river ", "1", "9784091365019"),
                                                    ("w_rr", "manga", "JP", "RED RIVER", " 2", "9784091365026")])),
   [(0, "Red River (Books)")])
gcont = "== Tomes 1 à 20 ==\n{{a}}\n== Tomes 21 à aujourd'hui ==\n{{b}}\n"
cont = RL.split(gcont, "Liste des tomes de Dandadan", "Dandadan",
                [grec(1, "9784088825001", gcont.index("{{a}}")), grec(21, "9784088825021", gcont.index("{{b}}"))])
main_dd = RL.split(gmain, "Dandadan", "Dandadan", [grec(21, "9784088825021", gmain.index("{{a}}"))])
eq("guard: an open-ended section whose books another article already lists under the same numbers "
   "(same ISBNs) falls through: a pure duplicate",
   RL.hold_clashes([("w_dd", main_dd), ("w_dd", cont)]), {})
eq("guard: ... into the work's own line", [r["line"] for r in cont], ["Dandadan", "Dandadan"])
eq("guard: a real continuation (numbers the work's line does not have) is held -- round C, not a merge",
   RL.hold_clashes([("w_dd", cont)]), {(0, "Dandadan (Tomes 21 à aujourd'hui)"): [RL._nk("w_dd", "manga", "JP", "Dandadan", "21")]})
noisbn = RL.split(gmain, "Dandadan", "Dandadan", [grec(21, None, gmain.index("{{a}}"))])
eq("guard: a volume WITH an ISBN onto a number the line has without one is held (not provably the same book)",
   sorted(RL.hold_clashes([("w_dd", noisbn), ("w_dd", cont)])), [(1, "Dandadan (Tomes 21 à aujourd'hui)")])
cont_noisbn = RL.split(gcont, "Liste des tomes de Dandadan", "Dandadan",
                       [grec(1, "9784088825001", gcont.index("{{a}}")), grec(21, None, gcont.index("{{b}}"))])
eq("guard: a volume without an ISBN falls through onto a number the line already has",
   RL.hold_clashes([("w_dd", main_dd), ("w_dd", cont_noisbn)]), {})
eq("guard: ... and is held on a number the line lacks",
   sorted(RL.hold_clashes([("w_dd", cont_noisbn)])), [(0, "Dandadan (Tomes 21 à aujourd'hui)")])
gsame = "== Liste des volumes ==\n{{a}}\n== Médias ==\n{{b}}\n"
same_ok = RL.split(gsame, "Gosick", "Gosick", [grec(5, "9784047126930", gsame.index("{{a}}")),
                                              grec(5, "9784047126930", gsame.index("{{b}}"))])
same_bad = RL.split(gsame, "Gosick", "Gosick", [grec(5, "9784047126930", gsame.index("{{a}}")),
                                               grec(5, "9784047125582", gsame.index("{{b}}"))])
eq("guard: a 'Médias' section repeating the main list's books falls through", RL.hold_clashes([("w_g", same_ok)]), {})
eq("guard: one listing another book under the same number is held (same article too)",
   sorted(RL.hold_clashes([("w_g", same_bad)])), [(0, "Gosick (Médias)")])

gww = "== Liste des volumes du light novel ==\n{{a}}\n== Médias ==\n{{b}}\n"
# the English article's JP light-novel line (the real shape: the French LN list repeats its ISBNs)
gln = "== Light novels ==\n{{a}}\n"
ww_main = RL.split(gln, "Wandering Witch", "Wandering Witch", [grec(1, "9784797384352", gln.index("{{a}}"))])
ww_fr = RL.split(gww, "Wandering Witch (fr)", "Wandering Witch", [grec(1, "9784797384352", gww.index("{{a}}")),
                                                                  grec(1, "9784757560932", gww.index("{{b}}"))])
eq("guard: a group repeating the main line's books falls through; its sibling listing another book is held",
   sorted(RL.hold_clashes([("w_ww", ww_main), ("w_ww", ww_fr)])), [(1, "Wandering Witch (Médias)")])

eq("guard: ... the light-novel list would have made a NEW line without the English one -> held too",
   sorted(RL.hold_clashes([("w_ww", ww_fr)])),
   [(0, "Wandering Witch (Liste des volumes du light novel)"), (0, "Wandering Witch (Médias)")])

# Seraph of the End / Gamaran (C3 finding A): "Volumes 31 à aujourd'hui" fell through onto the base line,
# whose volumes stop at 30; its ISBNs sit on a SIBLING line (another article's "Vampire Reign"). Two lines
# then held every ISBN and stage 7b could not pick a successor. The base line lacks #31 -> held.
gser = "== Tomes 1 à 30 ==\n{{a}}\n== Volumes 31 à aujourd'hui ==\n{{b}}\n"
ser = RL.split(gser, "Seraph of the End", "Seraph of the End",
               [grec(30, "9784088835730", gser.index("{{a}}")), grec(31, "9784088836942", gser.index("{{b}}"))])
gvr = "== Seraph of the End: Vampire Reign ==\n{{a}}\n"
vr = RL.split(gvr, "Seraph of the End (en)", "Seraph of the End", [grec(31, "9784088836942", gvr.index("{{a}}"))])
eq("guard: Seraph of the End -- the ISBNs are on a sibling line, not the fall-through target -> held",
   sorted(RL.hold_clashes([("w_ser", vr), ("w_ser", ser)])), [(1, "Seraph of the End (Volumes 31 à aujourd'hui)")])

# Naruto (C3 finding B iii): the class-2 heading "Novelizations" made a NEW novel line under the ancestor
# heading's name ("Naruto (Fiction books)") that took the novel group's main slot and aliases from
# "Naruto (Original novels)". No novel line of the work holds its volumes -> held: old name, old medium,
# and its heading word back as line_raw (the heading alias).
gnar = "== Fiction books ==\n=== Original novels ===\n{{a}}\n=== Novelizations ===\n{{b}}\n"
nar = RL.split(gnar, "List of Naruto media", "Naruto",
               [grec(1, "9784087032208", gnar.index("{{a}}")), grec(1, "9784087032017", gnar.index("{{b}}")),
                grec(2, "9784087032024", gnar.index("{{b}}"))])
eq("guard: Naruto -- after the round the novelizations are a novel line named after the ancestor heading",
   [(r["medium"], r["line"]) for r in nar][1:], [("novel", "Naruto (Fiction books)")] * 2)
eq("guard: ... no existing line holds them -> held", sorted(RL.hold_clashes([("w_nar", nar)])), [(0, "Naruto (Novelizations)")])
eq("guard: ... hold() restores the old name, the old medium and the heading word (line_raw)",
   [(r["medium"], r["line"], r["line_raw"]) for r in RL.hold(nar, {"Naruto (Novelizations)"})][1:],
   [("manga", "Naruto (Novelizations)", "Novelizations")] * 2)

# a group that would become a NEW line (Angel Beats! "Related media": the article's only list) is held,
# even with no other row to clash with: a fall-through never creates a line
grel = "== Related media ==\n{{b}}\n"
ab = RL.split(grel, "Angel Beats!", "Angel Beats!", [grec(n, "97840486617%02d" % n, grel.index("{{b}}")) for n in (1, 2)])
eq("guard: a group whose fall-through would be a NEW line is held", sorted(RL.hold_clashes([("w_ab", ab)])),
   [(0, "Angel Beats! (Related media)")])
eq("guard: ... so is one whose licensed market has no line yet (the JP books are duplicates, the FR line would be new)",
   sorted(RL.hold_clashes([("w_g", RL.split(gsame, "Gosick", "Gosick", [
       grec(5, "9784047126930", gsame.index("{{a}}")),
       dict(grec(5, "9784047126930", gsame.index("{{b}}")),
            markets={"original": {"market": "JP", "isbn13": "9784047126930"},
                     "licensed": {"market": "FR", "isbn13": "9782811612345"}})]))])),
   [(0, "Gosick (Médias)")])
eq("guard: ... and with the FR line in the catalogue already (same ISBN) it falls through",
   RL.hold_clashes([("w_g", RL.split(gsame, "Gosick", "Gosick", [
       grec(5, "9784047126930", gsame.index("{{a}}")),
       dict(grec(5, "9784047126930", gsame.index("{{b}}")),
            markets={"original": {"market": "JP", "isbn13": "9784047126930"},
                     "licensed": {"market": "FR", "isbn13": "9782811612345"}})]))],
       existing=[("w_g", "manga", "FR", "Gosick", "5", "9782811612345")]), {})

# a fall-through never changes which line is main: the export makes the line named after the work main,
# else the biggest -- a duplicate may only fall onto the work's OWN line, never onto a sibling it could
# overtake or tie ("Gamaran - Le Tournoi ultime", an ancestor heading's line)
ganc = "== Le Tournoi ultime ==\n{{a}}\n=== Médias ===\n{{b}}\n"
anc = RL.split(ganc, "Gamaran", "Gamaran", [grec(1, "9784063842951", ganc.index("{{a}}")),
                                            grec(1, "9784063842951", ganc.index("{{b}}"))])
eq("guard: a duplicate onto a line not named after the work (an ancestor heading's) is held",
   sorted(RL.hold_clashes([("w_gam", anc)])), [(0, "Gamaran (Médias)")])

# ... nor in the medium it leaves: a class-2 group ("Roman", manga before the round) that duplicates the
# work's novel line takes its old manga line away. Fine when the work's manga line named after the work
# stays main (No. 6) or when it was the only manga line (Babylon); held when it could have been main of
# the manga lines left (no line named after the work among them)
grom = "== Roman ==\n{{b}}\n"
no6 = RL.split(grom, "No. 6 (roman)", "No. 6", [grec(1, "9784062125901", grom.index("{{b}}"))])
no6_novel = [("w_no6", "novel", "JP", "No. 6", "1", "9784062125901")]
eq("guard: a class-2 duplicate falls through when the work's own manga line stays (No. 6)",
   RL.hold_clashes([("w_no6", no6)], existing=no6_novel + [("w_no6", "manga", "JP", "No. 6", "1", "9784063144000")]), {})
eq("guard: ... or when its old manga line was the work's only one (Babylon)",
   RL.hold_clashes([("w_no6", no6)], existing=no6_novel), {})
eq("guard: ... and is held when the manga lines left have none named after the work",
   sorted(RL.hold_clashes([("w_no6", no6)], existing=no6_novel + [("w_no6", "manga", "JP", "No. 6 (Collections)", "1", "9784063144000")])),
   [(0, "No. 6 (Roman)")])

# a fall-through never re-parents: an arc split out of a group's rows points at the group's line
# (arc_of); if the group fell through, the arc would hang under the work's line instead -> held, and
# hold() points the arc back at the heading line (its pre-round parent)
garc2 = "== Books ==\n" + "".join("{{r%d}}\n" % n for n in range(1, 5))
def arow2(n, title, isbn):
    r = grec(n, isbn, garc2.index("{{r%d}}" % n))
    r["title"] = title
    return r
gmain2 = RL.split(gmain, "Foo (en)", "Foo", [grec(1, "9784000000011", gmain.index("{{a}}")),
                                             grec(2, "9784000000028", gmain.index("{{a}}"))])
arcs2 = RL.split(garc2, "Foo", "Foo", [arow2(1, "Foo 1", "9784000000011"), arow2(2, "Foo 2", "9784000000028"),
                                       arow2(3, "Foo: Bar 1", "9784000000035"), arow2(4, "Foo: Bar 2", "9784000000042")])
eq("guard: a group hosting an arc is held, even when its plain rows are duplicates",
   sorted(RL.hold_clashes([("w_foo", gmain2), ("w_foo", arcs2)])), [(1, "Foo (Books)")])
eq("guard: ... and hold() gives the arc rows their pre-round parent (the heading line)",
   [r.get("arc_of") for r in RL.hold(arcs2, {"Foo (Books)"})], [None, None, "Foo (Books)", "Foo (Books)"])

# a held class-2 group keeps its OLD medium as well as its old name: Hyouka's "Roman" list (tagged manga
# before the round) would land on the English article's JP novel line under other ISBNs -> held, it reloads
# as the manga line "Hyouka (Roman)" under its pre-round line id
groman = "== Roman ==\n{{b}}\n"
hy = RL.split(groman, "Hyouka", "Hyouka", [grec(n, "97840487361%02d" % n, groman.index("{{b}}")) for n in (3, 4)])
hy_held = RL.hold_clashes([("w_hy", hy)], existing=[("w_hy", "novel", "JP", "Hyouka", "3", "9784044271039"),
                                                    ("w_hy", "novel", "JP", "Hyouka", "4", "9784044271046")])
eq("guard: the Hyouka 'Roman' group (novel after the round) is held", sorted(hy_held), [(0, "Hyouka (Roman)")])
GROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(GROOT, "schema"))
from load import load as gload, _id as gid
hy_path = os.path.join(__import__("tempfile").mkdtemp(prefix="opentome-hy-"), "h.db")
hy_db = __import__("sqlite3").connect(hy_path)
hy_db.executescript(open(os.path.join(GROOT, "schema", "schema.sql"), encoding="utf8").read())
gload(hy_db, "Hyouka", RL.hold(hy, {"Hyouka (Roman)"}), work_key="k:hyouka")
eq("guard: the held group reloads as manga 'Hyouka (Roman)' under its pre-round line id",
   hy_db.execute("SELECT id, medium FROM release_line").fetchall(),
   [(gid("rl_", gid("w_", "k:hyouka"), "manga", "JP", "Hyouka (Roman)"), "manga")])
hy_db.close()

# split_arcs runs inside split(), after line_held is computed: an arc record keeps line_held (copied) but
# carries arc_of, and the guard and hold() skip arc records, so the arc name (from the row titles, never a
# heading) is the same held or not. Only the non-arc rows of the group take their heading name back.
garc = "== Books ==\n" + "".join("{{r%d}}\n" % n for n in range(1, 6))
def arow(n, title, isbn):
    r = grec(n, isbn, garc.index("{{r%d}}" % n))
    r["title"] = title
    return r
arcs = RL.split(garc, "Foo", "Foo", [arow(1, "Foo 1", "9784000000011"), arow(2, "Foo 2", "9784000000028"),
                                     arow(3, "Foo: Bar 1", "9784000000035"), arow(4, "Foo: Bar 2", "9784000000042")])
eq("arc + guard: the arc rows carry arc_of and still carry line_held", [(bool(r.get("arc_of")), bool(r.get("line_held"))) for r in arcs],
   [(False, True), (False, True), (True, True), (True, True)])
arc_line = arcs[2]["line"]
eq("arc + guard: an arc group is never held (only the plain group)",
   sorted(RL.hold_clashes([("w_foo", arcs)], existing=[("w_foo", "manga", "JP", "Foo", "1", "9784999999991")])), [(0, "Foo (Books)")])
eq("arc + guard: hold() renames the plain rows and leaves the arc rows exactly as split_arcs named them",
   [(r["line"], r["medium"]) for r in RL.hold(arcs, {"Foo (Books)"})],
   [("Foo (Books)", "manga")] * 2 + [(arc_line, "manga")] * 2)

# build_corpus wires it: every article is split first, then loaded with the held groups renamed.
import sqlite3, tempfile
import build_corpus as BC
gpages = {"No Game No Life": (gmain, [grec(n, "97840406611%02d" % n, gmain.index("{{a}}")) for n in (1, 2)]),
          "No Game No Life: Publications": (gpub, [grec(n, "97840406643%02d" % n, gpub.index("{{b}}")) for n in (1, 2, 3)]),
          "Dandadan": (gmain, [grec(21, "9784088825021", gmain.index("{{a}}"))]),
          "Liste des tomes de Dandadan": (gcont, [grec(1, "9784088825001", gcont.index("{{a}}")),
                                                  grec(21, "9784088825021", gcont.index("{{b}}"))])}
gident = {"en:No Game No Life": {"canonical": "k:ngnl", "titles": {"en": "No Game No Life"}},
          "en:No Game No Life: Publications": {"canonical": "k:ngnl", "titles": {"en": "No Game No Life"}},
          "en:Dandadan": {"canonical": "k:dd", "titles": {"en": "Dandadan"}},
          "en:Liste des tomes de Dandadan": {"canonical": "k:dd", "titles": {"en": "Dandadan"}}}
saved_bc = (BC.corpus, BC.wikitext, BC.parse_volumes, BC.load_identity)
BC.corpus = lambda lang: list(gpages)
BC.wikitext = lambda article, lang: gpages[article][0]
BC.parse_volumes = lambda w, article, lang: [dict(r) for r in gpages[article][1]]
BC.load_identity = lambda path=None: gident
gdb_path = os.path.join(tempfile.mkdtemp(prefix="opentome-guard-"), "c.db")
try:
    BC.main(gdb_path, langs=("en",))
finally:
    BC.corpus, BC.wikitext, BC.parse_volumes, BC.load_identity = saved_bc
gdb = sqlite3.connect(gdb_path)
eq("build_corpus: the held list is kept in meta corpus:held",
   __import__("json").loads(gdb.execute("SELECT value FROM meta WHERE key='corpus:held'").fetchone()[0]),
   [["en", "No Game No Life: Publications", "No Game No Life (Publication and conception)", 3]])
eq("build_corpus: the held group loads as its own line, the continuation into the work's line",
   sorted(gdb.execute("""SELECT c.value, COUNT(v.id) FROM release_line rl JOIN claim c ON c.entity='release_line'
                         AND c.entity_id=rl.id AND c.field='line_name' JOIN volume v ON v.release_line_id=rl.id
                         GROUP BY rl.id""")),
   [("Dandadan", 2), ("No Game No Life", 2), ("No Game No Life (Publication and conception)", 3)])
eq("build_corpus: no ISBN of either No Game No Life line was replaced",
   sorted(i for (i,) in gdb.execute("SELECT isbn13 FROM volume WHERE isbn13 LIKE '97840406%'")),
   ["9784040661101", "9784040661102", "9784040664301", "9784040664302", "9784040664303"])
gdb.close()
# a resumed build (KEEP_DB=1) compares against the catalogue's rows -- numbers without an ISBN too, so a
# volume without an ISBN can fall onto a number the catalogue's line already has
edb = sqlite3.connect(os.path.join(tempfile.mkdtemp(prefix="opentome-existing-"), "e.db"))
edb.executescript(open(os.path.join(GROOT, "schema", "schema.sql"), encoding="utf8").read())
gload(edb, "Dandadan", RL.split(gmain, "Dandadan", "Dandadan", [grec(20, "9784088825020", gmain.index("{{a}}")),
                                                                 grec(21, None, gmain.index("{{a}}"))]), work_key="k:dd")
eq("build_corpus: existing_rows lists the catalogue's numbers, with or without an ISBN",
   sorted(BC.existing_rows(edb), key=lambda r: r[4]),
   [(gid("w_", "k:dd"), "manga", "JP", "Dandadan", "20", "9784088825020"), (gid("w_", "k:dd"), "manga", "JP", "Dandadan", "21", None)])
edb.close()

# ---- work_title: French list articles (2026-09-25, alias-fix) -----------
# 'de' ate the start of 'des' ("s Enquêtes de Kindaichi" shipped as an alias); des/du now restore
# the title's own article, as to_mangarr.local_title does (the fragment is shared).
from build_corpus import work_title
eq("work_title: des restores Les (Kindaichi)", work_title("Liste des tomes des Enquêtes de Kindaichi"),
   "Les Enquêtes de Kindaichi")
eq("work_title: des restores Les (the measured Gouttes article)",
   work_title("Liste des chapitres des Gouttes de Dieu"), "Les Gouttes de Dieu")
eq("work_title: du restores Le", work_title("Liste des chapitres du Prince du tennis"), "Le Prince du tennis")
eq("work_title: a split part keeps its qualifier",
   work_title("Liste des chapitres des Enquêtes de Kindaichi (1re partie)"), "Les Enquêtes de Kindaichi (1re partie)")
eq("work_title: de unchanged", work_title("Liste des chapitres de L'Attaque des Titans"), "L'Attaque des Titans")
eq("work_title: d' unchanged", work_title("Liste des chapitres d'Ushio et Tora"), "Ushio et Tora")
eq("work_title: d’ unchanged", work_title("Liste des chapitres d’Ushio et Tora"), "Ushio et Tora")
eq("work_title: 'de la' unchanged (the article stays, as before)",
   work_title("Liste des volumes de la Rose de Versailles"), "la Rose de Versailles")
eq("work_title: English lists unchanged", work_title("List of One Piece chapters (1–186)"), "One Piece")
# 2026-12-07: list titles the reduction left garbled -- "et épisodes d'Aria" and "et épisodes de Nodame
# Cantabile" shipped as work names, and an article that only differs by them stayed a work of its own.
eq("work_title: 'chapitres et épisodes d'X'", work_title("Liste des chapitres et épisodes d'Aria"), "Aria")
eq("work_title: 'chapitres et épisodes de X'", work_title("Liste des chapitres et épisodes de Nodame Cantabile"), "Nodame Cantabile")
eq("work_title: 'chapitres et épisodes des X' restores Les",
   work_title("Liste des chapitres et épisodes des Enquêtes de Kindaichi"), "Les Enquêtes de Kindaichi")
eq("work_title: 'volumes dérivés de X'", work_title("Liste des volumes dérivés de One Piece"), "One Piece")
eq("work_title: singular 'light novel de X'", work_title("Liste des light novel de L'Odyssée de Kino"), "L'Odyssée de Kino")
eq("work_title: a title that starts with 'et' is kept", work_title("Liste des chapitres d'Et Cetera"), "Et Cetera")
eq("work_title: a title with 'et épisodes' inside it is kept",
   work_title("Liste des chapitres de Lanterne et épisodes de mer"), "Lanterne et épisodes de mer")
eq("work_title: '(volumes 101–present)'", work_title("Cooking Papa (volumes 101–present)"), "Cooking Papa")
eq("work_title: '(volumes 1–100)' as before", work_title("Cooking Papa (volumes 1–100)"), "Cooking Papa")
eq("work_title: '(187–present)'", work_title("List of Sample Saga chapters (187–present)"), "Sample Saga")
eq("work_title: a parenthesis that only says present is not a range", work_title("Sample Saga (present)"), "Sample Saga (present)")

# ---- main-article detection -------------------------------------------
import main_titles as MT
eq("lead: first italic link when it names the work",
   MT.lead_link("''[[Attack on Titan]]'' is a manga", "Attack on Titan"), ("Attack on Titan", "Attack on Titan"))
eq("lead: magazine first, work later -> the work",
   MT.lead_link("''[[Weekly Shōnen Jump]]'' ran ''[[One Piece]]''", "One Piece"), ("One Piece", "One Piece"))
eq("lead: magazine only -> no main article",
   MT.lead_link("''[[Weekly Shōnen Jump]]'' only", "One Piece"), (None, None))
eq("lead: generic 'tankōbon' skipped",
   MT.lead_link("''[[tankōbon]]'' cover. ''[[Dragon Ball (manga)|Dragon Ball]]'' is", "Dragon Ball"),
   ("Dragon Ball (manga)", "Dragon Ball"))
eq("lead: italics inside the link display",
   MT.lead_link("[[Aria (manga)|''Aqua'' and ''Aria'']] is a manga", "Aria"), ("Aria (manga)", "Aqua and Aria"))
eq("lead: spin-off never takes its parent",
   MT.lead_link("''[[Dragon Ball (manga)|Dragon Ball]]'' sequel", "Dragon Ball Z"), (None, None))
eq("lead: no title -> first link (old behaviour)",
   MT.lead_link("''[[Weekly Shōnen Jump]]'' first", None), ("Weekly Shōnen Jump", "Weekly Shōnen Jump"))

# ---- redirect titles that are titles (2026-12-01) ---------------------
# A contributor's #corrections thread: character names, adaptations and other works arrived as kind=alias
# through Wikipedia redirects. A redirect to a SECTION (#Characters) names something inside the article;
# a trailing parenthetical that is not a medium word names a franchise or an adaptation; a medium word is
# stripped. Measured on one article: 32 of 46 redirects point at a section, 4 more carry "(Transformers)".
eq("redirect: a section redirect is no title", MT.redirect_title("Lio Convoy", "Characters"), None)
# ... unless the section is a print publication of the work: the manga adaptation's own title lives under the
# franchise article's "Manga" heading ("Library Wars: Love & War" -> Library War#Manga bound AniList 37630; the
# first cut dropped it with the characters). Another medium's section (Anime, Live-action film) is no title here.
eq("redirect: a manga-section redirect is the adaptation's title", MT.redirect_title("Library Wars: Love & War", "Manga"), "Library Wars: Love & War")
eq("redirect: a spin-offs section is a title", MT.redirect_title("Meine Liebe: Eien naru Traumerei", "Spin-offs"), "Meine Liebe: Eien naru Traumerei")
eq("redirect: a light novel section is a title", MT.redirect_title("Overlord: The Undead King", "Light novels"), "Overlord: The Undead King")
eq("redirect: an anime-section redirect is no title", MT.redirect_title("Oedo Fire Slayer: The Legend of Phoenix", "Anime"), None)
eq("redirect: a live-action section redirect is no title", MT.redirect_title("Brave: Gunjō Senki", "Live-action film"), None)
eq("redirect: a cast-section redirect is no title", MT.redirect_title("Insectrons", "Insectrons"), None)
eq("redirect: a franchise qualifier is no title", MT.redirect_title("Scuba (Transformers)", None), None)
eq("redirect: an adaptation qualifier is no title", MT.redirect_title("Lupin III (anime)", None), None)
eq("redirect: a film-series qualifier is no title", MT.redirect_title("Lupin the Third (film series)", None), None)
eq("redirect: a medium qualifier is stripped", MT.redirect_title("Dragon Ball (manga)", None), "Dragon Ball")
eq("redirect: 'light novel' is a medium word", MT.redirect_title("Overlord (light novel)", None), "Overlord")
eq("redirect: a plain title stays", MT.redirect_title("Beast Wars Second", None), "Beast Wars Second")
eq("redirect: an abbreviation stays", MT.redirect_title("TenSura", None), "TenSura")
eq("redirect: an empty fragment is no section", MT.redirect_title("Beast wars 2", ""), "Beast wars 2")
eq("redirect: a list page is no title (as before)", MT.redirect_title("List of Lupin the Third manga", None), None)
eq("redirect: a namespace page is no title (as before)", MT.redirect_title("Talk:Lupin", None), None)
eq("redirect: a parenthetical inside the title is not a qualifier", MT.redirect_title("Re:Zero (Truth of Zero) Chapter", None), "Re:Zero (Truth of Zero) Chapter")

# ---- main-article infobox --------------------------------------------
IB = """{{Infobox animanga/Header
| name = Test Work
| ja_kanji = テスト
| ja_romaji = Tesuto
| image = Test Work vol 1.jpg
| genre = {{ubl|[[Dark fantasy]]<ref>x</ref>|[[Adventure fiction|Adventure]]}}
}}
{{Infobox animanga/Print
| type = manga
| author = [[Kentaro Miura]]
| illustrator = [[Some Artist|Artist]]<br>[[Another]]
| imprint = [[Jets Comics]]
| publisher = {{ubl|[[Shueisha]]|[[Shueisha]] (bunko)}}
| publisher_en = {{English manga publisher|NA=[[Viz Media]]|UK=Viz Media}}
| demographic = [[Seinen manga|Seinen]]
| magazine = [[Weekly Young Jump]]
| first = September 8, 2011
| last = September 18, 2014
| volumes = 14
}}"""
mf = MA.parse_main(IB)
eq("infobox status ended", mf.get("status"), "ended")
# ---- the French infobox (2026-11-26): works whose only main article is French ----------------
IB_FR = """{{Infobox Animation et bande dessinée asiatiques/Entête
 | style entête  = œuvre
 | titre         = {{langue|en|Phantom Blood}}
 | image         =
 | titreKanji    = ファントムブラッド
 | titreJaponais =
 | type          = Shōnen
 | genre         = [[Nekketsu]], [[Aventure (genre)|aventure]]
 | thème         =
}}
{{Infobox Animation et bande dessinée asiatiques/Livre
 | format              = bd
 | origine             = Japon
 | auteur              = [[Hirohiko Araki]]
 | dessinateur         = [[Hirohiko Araki]]
 | éditeur_original    = [[Shūeisha]]
 | éditeur_francophone = [[J'ai lu]], [[Tonkam]]
 | prépublié           = [[Weekly Shōnen Jump]]
 | premier_volume      = {{date|2|décembre|1986}}
 | dernier_volume      = {{date|13|octobre|1987}}
 | nb_volumes          = 5
 | liste_volumes       = #Liste des chapitres
}}
{{Infobox Animation et bande dessinée asiatiques/Vidéo
 | type                = animation
 | format              = film
 | auteur              = Someone Else
}}
'''Phantom Blood''' est un manga."""
ff = MA.parse_main_fr(IB_FR)
eq("fr infobox: author and illustrator", (ff.get("author"), ff.get("illustrator")), (["Hirohiko Araki"], ["Hirohiko Araki"]))
eq("fr infobox: original publisher onto the Japanese side, the first French publisher onto the French side",
   (ff.get("publisher"), ff.get("publisher_fr")), ("Shūeisha", "J'ai lu"))
eq("fr infobox: magazine", ff.get("magazine"), "Weekly Shōnen Jump")
eq("fr infobox: first / last through the {{date}} template, status ended",
   (ff.get("first"), ff.get("last"), ff.get("status")), ("1986-12-02", "1987-10-13", "ended"))
eq("fr infobox: volumes, kanji, demographic from the header's type, genres, name",
   (ff.get("volumes"), ff.get("ja_kanji"), ff.get("demographic"), ff.get("genre"), ff.get("name")),
   (5, "ファントムブラッド", "Shōnen", ["Nekketsu", "aventure"], "Phantom Blood"))
eq("fr infobox: the video block's author is not the work's", "Someone Else" in (ff.get("author") or []), False)
IB_FR2 = """{{Infobox Animation et bande dessinée asiatiques/Livre
 | format        = bd
 | auteur        = [[Kei Tōme]]
 | éditeur       = [[Kōdansha]]
 | public_cible  = [[Seinen]]
 | premier_volume = 1996
}}"""
f2 = MA.parse_main_fr(IB_FR2)
eq("fr infobox: the older 'éditeur' field is the original publisher, public_cible the demographic, no last -> no status",
   (f2.get("publisher"), f2.get("publisher_fr"), f2.get("demographic"), f2.get("first"), f2.get("status")),
   ("Kōdansha", None, "Seinen", "1996", None))
eq("fr infobox: nothing on a page without one", MA.parse_main_fr("'''X''' est un manga."), {})

# A name with no article on that Wikipedia is linked to another language's by a template ({{ill}}, French {{Lien}});
# _clean drops templates, so 460 stored English articles gave no author (2026-12-30: a live series lost its own).
_ill = lambda rows: MA.parse_main("{{Infobox animanga/Print\n| type = manga\n" + rows + "\n}}")
eq("infobox: an author linked to another Wikipedia", _ill("| author = {{ill|Monsho Sakakibara|ja|榊原モンショー}}").get("author"), ["Monsho Sakakibara"])
eq("... its disambiguator goes, the text the template shows (lt=) wins",
   _ill("| author = {{Interlanguage link|Jun Ichikawa (writer)|ja|市川淳}}<br />{{ill|Haru Aki (artist)|ja|秋春|lt=Haru Aki}}").get("author"),
   ["Jun Ichikawa", "Haru Aki"])
eq("... beside a plain name, with its note, and in a list template",
   (_ill("| author = {{ill|Akio Tanaka|ja|たなか亜希夫}}, Izo Hashimoto").get("author"),
    _ill("| author = {{ubl|{{ill|Takaya Kagami|ja|鏡貴也}}|{{ill|Daisuke Furuya|ja|古屋大輔}} (storyboards)}}").get("author")),
   (["Akio Tanaka", "Izo Hashimoto"], ["Takaya Kagami", "Daisuke Furuya (storyboards)"]))
eq("... the same for the magazine and the imprint",
   (_ill("| magazine = {{ill|Young Animal Zero|ja|ヤングアニマルZERO}}\n| imprint = {{ill|Jets Comics|ja}}").get("magazine"),
    _ill("| magazine = {{ill|Young Animal Zero|ja|ヤングアニマルZERO}}\n| imprint = {{ill|Jets Comics|ja}}").get("imprint")),
   ("Young Animal Zero", "Jets Comics"))
eq("... a template without a name gives none", _ill("| author = {{ill|lang=ja}}").get("author"), None)
_piped = _ill("| author = {{ill|Jin Foo|ja|フー|lt=[[Jin Foo (artist)|Jin Foo]]}}\n| publisher = Shueisha\n| first = September 8, 2011")
eq("... a piped link inside the template does not swallow the fields after it",
   (_piped.get("author"), _piped.get("publisher"), _piped.get("first")), (["Jin Foo"],) + tuple(
       _ill("| author = Jin Foo\n| publisher = Shueisha\n| first = September 8, 2011").get(k) for k in ("publisher", "first")))
_lien = lambda v: MA.parse_main_fr("{{Infobox Animation et bande dessinée asiatiques/Livre\n| type = manga\n| auteur = " + v + "\n}}").get("author")
eq("fr infobox: {{Lien}} by fr=, by position, and by the text it shows",
   [_lien("{{Lien|langue=ja|trad=漆原侑来|fr=Yura Urushibara}}"), _lien("{{Lien|Souryu|lang=ja|trad=双龍}}"),
    _lien("{{lien|langue=ja|trad=肉丸|fr=Nikumaru (mangaka)|texte=Nikumaru}}")], [["Yura Urushibara"], ["Souryu"], ["Nikumaru"]])

eq("infobox first/last", (mf.get("first"), mf.get("last")), ("2011-09-08", "2014-09-18"))
eq("infobox volumes", mf.get("volumes"), 14)
eq("infobox publisher (first of list)", mf.get("publisher"), "Shueisha")
eq("infobox publisher_en (NA, unlinked)", mf.get("publisher_en"), "Viz Media")
for raw, want in [
    ("Tokyopop (former)<br />J-Novel Club", "J-Novel Club"),
    ("Tokyopop <small>(former)</small>", "Tokyopop"),
    ("Eclipse Comics (former)<br>Dark Horse (current)", "Dark Horse"),
    ("Kadokawa Shoten <small>(vol. 1-2)</small><br />Media Factory <small>(vol. 3-present)</small>", "Media Factory (vol. 3-present)"),
    ("Type-Moon <small>(original creator)</small><br>Kodansha <small>(commercial publisher)</small>", "Kodansha (commercial publisher)"),
    ("Coolmic (digital)<br>Seven Seas Entertainment (print)", "Seven Seas Entertainment (print)"),
    ("Moonlight Novels<br>(Shōsetsuka ni Narō)", "Moonlight Novels (Shōsetsuka ni Narō)"),
    ("Yen Press<br />Sol Press <small>(formerly)</small>", "Yen Press"),
    ("[[Viz Media]]}}<br>{{English manga publisher", "Viz Media"),
    ("Toyspress (former)}} [[Titan Publishing Group#Titan Manga", "Titan Manga"),
    ("[[Kodansha USA|Kodansha Comics]]<br>Tokyopop (former)", "Kodansha Comics"),
    ("Sun Magazine<br/>Ichijinsha<br>Futabasha", "Sun Magazine"),
    ("{{ubl|[[Shueisha]]|[[Shueisha]] (bunko)}}", "Shueisha"),
    ("", ""),
    # a link inside a note is part of the entry, not a seam between two (2026-12-06: "Juné (", "Home-sha/")
    ("Juné ([[Digital Manga]])", "Juné (Digital Manga)"),
    ("Home-sha/[[Shueisha]]", "Home-sha"),
    ("Kodansha ([[BookWalker]] Exclusive) (digital)", "Kodansha (BookWalker Exclusive) (digital)"),
    ("Nocturne Novels ([[Shōsetsuka ni Narō]])", "Nocturne Novels (Shōsetsuka ni Narō)"),
    ("[[Self-publishing|Self-published]] ([[webcomic]])", "Self-published (webcomic)"),
    ("Lyr ([[Vega (maison d'édition)|Vega]])", "Lyr (Vega)"),
    ("Akata/[[Delcourt (maison d'édition)|Delcourt]]", "Akata"),
    ("Square Enix<ref>{{Cite web|url=https://example.test/a|title=x [y|url-status=live}}</ref>", "Square Enix"),
]:
    eq(f"publisher field {raw[:40]!r}", MA._publisher_field(raw), want)
eq("infobox demographic", mf.get("demographic"), "Seinen")
eq("infobox header name", mf.get("name"), "Test Work")
eq("infobox kanji/romaji", (mf.get("ja_kanji"), mf.get("ja_romaji")), ("テスト", "Tesuto"))
eq("infobox genres (list template, refs stripped)", mf.get("genre"), ["Dark fantasy", "Adventure"])
eq("infobox genres (plain list with a cite ref)", MA.parse_main(IB.replace("| genre = {{ubl|[[Dark fantasy]]<ref>x</ref>|[[Adventure fiction|Adventure]]}}",
   "| genre = [[Action fiction|Action]], [[Adventure]]<ref>{{cite web|url=https://www.madman.com.au/catalogue/view/19467|title=x|access-date=2018}}</ref>")).get("genre"), ["Action", "Adventure"])
eq("infobox genres (editor comment dropped)", MA.parse_main(IB.replace("| genre = {{ubl|[[Dark fantasy]]<ref>x</ref>|[[Adventure fiction|Adventure]]}}",
   "| genre = <!-- Note: Use\ncite reliable sources to identify genre -->{{ubl|[[Adventure fiction|Adventure]]|[[Fantasy]]}}")).get("genre"), ["Adventure", "Fantasy"])
TWO = IB + """
{{Infobox animanga/Print
| type = light novel
| volume_list = List of Test Work light novels
| first = 2009-04-10
| volumes = 29
| publisher = ASCII Media Works
}}"""
eq("infobox: the block whose volume_list is our list article wins", MA.parse_main(TWO, list_article="List of Test Work light novels").get("status"), "ongoing")
eq("infobox: without a list article the first block is used", MA.parse_main(TWO).get("status"), "ended")
# ---- a list merged into its main article (2026-12-08) -----------------------------------------------------
# Wikipedia merged "List of Kuro Quest chapters" into "Kuro Quest" and the list's title redirects there, so the
# text under the list's own key is the article. Its header carries no `name`, and an editor emptied the
# `volume_list` that pointed at a page that no longer exists: nothing named the work back, the infobox was
# thrown away, and the work lost its status, its publisher and its Japanese title (Sōten Kōro).
MERGED = """{{Infobox animanga/Header
| ja_kanji = クロ クエスト
}}
{{Infobox animanga/Print
| type = manga
| publisher = [[Shueisha]]
| first = November 10, 1994
| last = November 10, 2005
| volumes = 36
| volume_list = 
}}
'''Kuro Quest''' is a Japanese manga series.
==Volumes==
{{Graphic novel list/header}}
"""
LIST_ONLY = "The chapters of ''Kuro Quest'' are collected in 36 volumes.\n{{Graphic novel list/header}}\n"
KQ = ("Kuro Quest", "List of Kuro Quest chapters")
tg = MA.title_guess_facts(MERGED, MERGED, *KQ)
eq("merged list: the article under the list's own key gives the facts, though nothing names the work back",
   (tg[0].get("status"), tg[0].get("first"), tg[0].get("publisher"), tg[0].get("ja_kanji")),
   ("ended", "1994-11-10", "Shueisha", "クロ クエスト"))
eq("merged list: the page named after the work tells the same start and Japanese title -> it is that article, its title the source",
   tg[1], False)
eq("merged list: no page is named after the work -> the list's own title is the source",
   MA.title_guess_facts(None, MERGED, *KQ)[1], True)
to = MA.title_guess_facts(MERGED.replace("November 10, 1994", "April 1, 2001"), MERGED, *KQ)
eq("merged list: the page named after the work tells another start -> the list's own text, the list's own title",
   (to[0].get("first"), to[1]), ("1994-11-10", True))
eq("a real list (no infobox of its own) and a page that names nothing back: no facts, as before",
   MA.title_guess_facts(MERGED, LIST_ONLY, *KQ), ({}, False))
tb = MA.title_guess_facts(MERGED.replace("| volume_list = ", "| volume_list = List of Kuro Quest chapters"), LIST_ONLY, *KQ)
eq("a guessed page whose infobox names the list back is used as before", (tb[0].get("status"), tb[1]), ("ended", False))
import sqlite3 as _sq, tempfile as _tf
_mdb_path = os.path.join(_tf.mkdtemp(prefix="opentome-merged-"), "m.db")
_mdb = _sq.connect(_mdb_path)
_mdb.executescript(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "schema", "schema.sql"), encoding="utf8").read())
for _w, _t in (("w_kq", "Kuro Quest"), ("w_kb", "Kuro Bound")):
    _mdb.execute("INSERT INTO work(id, primary_title, created_at, updated_at) VALUES(?, ?, 'x', 'x')", (_w, _t))
    _mdb.execute("INSERT INTO work_title(work_id, language, title, kind) VALUES(?, 'en', ?, 'official')", (_w, "List of %s chapters" % _t))
_mdb.commit(); _mdb.close()
_real = (MA.wikitext, MA.main_article)
# Kuro Quest: the page named after the work is the merged article. Kuro Bound: no page has the work's name.
MA.wikitext = lambda title, lang="en": {"List of Kuro Quest chapters": MERGED, "Kuro Quest": MERGED,
                                        "List of Kuro Bound chapters": MERGED}.get(title)
MA.main_article = lambda art, lang="en", work_title=None: (None, None)      # the merged article's lead links no other
try:
    MA.run(_mdb_path, verbose=False)
finally:
    MA.wikitext, MA.main_article = _real
_mdb = _sq.connect(_mdb_path)
_src = lambda w: sorted(set(r[0] for r in _mdb.execute("SELECT source_url FROM claim WHERE entity='work' AND entity_id=?", (w,))))
eq("merged list, the stage itself: the work has its status, first year and Japanese title",
   _mdb.execute("SELECT status, year_started, native_title FROM work WHERE id='w_kq'").fetchone(), ("ended", 1994, "クロ クエスト"))
eq("merged list, the stage itself: the claims name the article by its own title when a page has the work's name",
   _src("w_kq"), ["https://en.wikipedia.org/wiki/Kuro_Quest"])
eq("merged list, the stage itself: ... and by the list's title when none has",
   (_mdb.execute("SELECT status FROM work WHERE id='w_kb'").fetchone(), _src("w_kb")),
   (("ended",), ["https://en.wikipedia.org/wiki/List_of_Kuro_Bound_chapters"]))
_mdb.close()
eq("infobox author", mf.get("author"), ["Kentaro Miura"])
eq("infobox illustrators (<br> list)", mf.get("illustrator"), ["Artist", "Another"])
eq("infobox imprint", mf.get("imprint"), "Jets Comics")
eq("infobox image file", mf.get("image"), "Test Work vol 1.jpg")
import relations as REL
BN = {REL.norm(t): t for t in ("Attack on Titan", "Dragon Ball", "Bleach", "Blue", "Re:Zero")}
eq("relation: subtitle spin-off", REL.parent_of("Attack on Titan: Before the Fall", BN), ("Attack on Titan", "spin_off"))
eq("relation: Z sequel", REL.parent_of("Dragon Ball Z", BN), ("Dragon Ball", "sequel"))
eq("relation: Super sequel", REL.parent_of("Dragon Ball Super", BN), ("Dragon Ball", "sequel"))
eq("relation: same title is not its own parent", REL.parent_of("Bleach", BN), (None, None))
eq("relation: short parent ignored", REL.parent_of("Blue Lock", BN), (None, None))
eq("relation: plain word continuation is not a relation", REL.parent_of("Bleached Bones", BN), (None, None))
eq("publisher_en: lower-case, empty template -> none", MA._publisher_en("{{english manga publisher|NA=}}"), None)
eq("publisher_en: positional (One Piece shape)",
   MA._publisher_en("{{English manga publishers\n| AUS = [[Madman Entertainment]]\n| [[Northern America|NA]]/[[United Kingdom|UK]]|[[Viz Media]]\n}}"), "Viz Media")
# other names for the same template (2026-12-06: 69 English lines shipped "NA =" / "US =" / "AUS =")
eq("publisher_en: English anime licensee", MA._publisher_en("{{English anime licensee\n| NA = [[Viz Media]]\n}}"), "Viz Media")
eq("publisher_en: English anime licensee, US", MA._publisher_en("{{English anime licensee\n| US = [[ADV Manga]]\n}}"), "ADV Manga")
eq("publisher_en: English anime licensee, unspaced", MA._publisher_en("{{English anime licensee|NA=Futekiya}}"), "Futekiya")
eq("publisher_en: a cite ref inside the template",
   MA._publisher_en("{{English manga publisher|NA=Square Enix Manga & Books<ref>{{Cite web|url=https://example.test|title=A [B|url-status=live}}</ref>}}"),
   "Square Enix Manga & Books")
eq("publisher_en: a stray '}}' with a cited current publisher after it",
   MA._publisher_en("{{English manga publisher|NA=Toyspress (former)}} [[Titan Publishing Group#Titan Manga|Titan Publishing Group]] (current)<ref>{{cite web|title=x}}</ref>"),
   "Titan Manga")
eq("publisher_en: English anime network", MA._publisher_en("{{English anime network |US=[[Central Park Media|CPM Press]]}}"), "CPM Press")
eq("publisher_en: a bare region label is never a publisher", MA._publisher_en("{{English publisher|NA = }}"), None)
eq("infobox ongoing when no last", MA.parse_main(IB.replace("| last = September 18, 2014\n", "")).get("status"), "ongoing")
eq("infobox: a last written as {{end date}} ends the work",
   (lambda f: (f.get("status"), f.get("last")))(MA.parse_main(IB.replace("| last = September 18, 2014\n", "| last = {{end date|2014|9|18}}\n"))),
   ("ended", "2014-09-18"))

# ---- line corrections ------------------------------------------------
import importlib.util, sqlite3
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("corrections", os.path.join(ROOT, "tier2", "corrections.py"))
corr = importlib.util.module_from_spec(spec); spec.loader.exec_module(corr)
cdb = sqlite3.connect(":memory:")
cdb.executescript(open(os.path.join(ROOT, "schema", "schema.sql"), encoding="utf8").read())
cdb.execute("INSERT INTO work(id,primary_title,created_at,updated_at) VALUES('w_t','Test Work','x','x')")
cdb.execute("INSERT INTO release_line(id,work_id,medium,market,language,created_at,updated_at)"
            " VALUES('rl_jp','w_t','manga','JP','ja','x','x')")
LINE = {"work": "w_t", "market": "EN", "medium": "manga", "name": "Test Work", "publisher": "Seven Seas",
        "volumes": [{"number": "1", "isbn13": "978-1-64505-000-1", "release_date": "2020-10-06", "contains": [1]},
                    {"number": "2", "isbn13": "9798888779347", "release_date": "2021-02", "page_count": 180, "contains": [2, 3]}],
        "source_url": "https://example.test/series", "checked": "2026-09-04"}
corr.apply_line_corrections(cdb, entries=[LINE], verbose=False)
rid = corr._id("rl_", "w_t", "manga", "EN", "Test Work")
eq("line corr: line row", cdb.execute("SELECT market, language, publisher FROM release_line WHERE id=?", (rid,)).fetchone(),
   ("EN", "en", "Seven Seas"))
eq("line corr: name claim", cdb.execute("SELECT value, source FROM claim WHERE entity='release_line' AND entity_id=? AND field='line_name'", (rid,)).fetchone(),
   ("Test Work", "correction"))
eq("line corr: volumes", cdb.execute("SELECT number, isbn13, release_date, release_date_precision, page_count FROM volume WHERE release_line_id=? ORDER BY number", (rid,)).fetchall(),
   [("1", "9781645050001", "2020-10-06", "day", None), ("2", "9798888779347", "2021-02", "month", 180)])
eq("line corr: overrides + claims per value",
   (cdb.execute("SELECT COUNT(*) FROM override WHERE entity='volume'").fetchone()[0],
    cdb.execute("SELECT COUNT(*) FROM claim WHERE entity='volume' AND source='correction'").fetchone()[0]), (5, 5))
eq("line corr: composition points at the JP line",
   cdb.execute("SELECT ref_list, ref_line_id FROM composition c JOIN volume v ON v.id=c.volume_id WHERE v.release_line_id=? ORDER BY v.number", (rid,)).fetchall(),
   [("[1]", "rl_jp"), ("[2, 3]", "rl_jp")])
corr.apply_line_corrections(cdb, entries=[LINE], verbose=False)
eq("line corr: idempotent", cdb.execute("SELECT COUNT(*) FROM volume").fetchone()[0], 2)
try:
    corr.apply_line_corrections(cdb, entries=[dict(LINE, name="Other", volumes=[{"number": "1", "isbn13": "9784063842760"}])], verbose=False)
    eq("line corr: JP ISBN on an EN line rejected", "no error", "ValueError")
except ValueError:
    eq("line corr: JP ISBN on an EN line rejected", True, True)

# ---- origin_line pin (Mushoku Tensei "Roxy Gets Serious": two JP lines share
# (work, medium), so the naive "any JP line" query above is ambiguous -- an
# entry can name the exact one) ---------------------------------------------
cdb.execute("INSERT INTO release_line(id,work_id,medium,market,language,created_at,updated_at)"
            " VALUES('rl_jp2','w_t','manga','JP','ja','x','x')")
PINNED = dict(LINE, name="Pinned Work", origin_line="rl_jp2")
corr.apply_line_corrections(cdb, entries=[PINNED], verbose=False)
prid = corr._id("rl_", "w_t", "manga", "EN", "Pinned Work")
eq("origin_line pin: composition points at the PINNED line, not rl_jp",
   cdb.execute("SELECT ref_list, ref_line_id FROM composition c JOIN volume v ON v.id=c.volume_id "
              "WHERE v.release_line_id=? ORDER BY v.number", (prid,)).fetchall(),
   [("[1]", "rl_jp2"), ("[2, 3]", "rl_jp2")])
eq("origin_line pin: claim written",
   cdb.execute("SELECT value, source FROM claim WHERE entity='release_line' AND entity_id=? AND field='origin_line'",
              (prid,)).fetchone(),
   ("rl_jp2", "correction"))
try:
    corr.apply_line_corrections(cdb, entries=[dict(LINE, name="Bad Origin A", origin_line="rl_does_not_exist")], verbose=False)
    eq("origin_line pin: nonexistent line rejected", "no error", "SystemExit")
except SystemExit:
    eq("origin_line pin: nonexistent line rejected", True, True)
cdb.execute("INSERT INTO work(id,primary_title,created_at,updated_at) VALUES('w_other','Other Work','x','x')")
cdb.execute("INSERT INTO release_line(id,work_id,medium,market,language,created_at,updated_at)"
            " VALUES('rl_other_work','w_other','manga','JP','ja','x','x')")
try:
    corr.apply_line_corrections(cdb, entries=[dict(LINE, name="Bad Origin B", origin_line="rl_other_work")], verbose=False)
    eq("origin_line pin: line on a different work rejected", "no error", "ValueError")
except ValueError:
    eq("origin_line pin: line on a different work rejected", True, True)
cdb.execute("INSERT INTO release_line(id,work_id,medium,market,language,created_at,updated_at)"
            " VALUES('rl_jp_novel','w_t','light_novel','JP','ja','x','x')")
try:
    corr.apply_line_corrections(cdb, entries=[dict(LINE, name="Bad Origin C", origin_line="rl_jp_novel")], verbose=False)
    eq("origin_line pin: line with a different medium rejected", "no error", "ValueError")
except ValueError:
    eq("origin_line pin: line with a different medium rejected", True, True)
try:
    corr.apply_line_corrections(cdb, entries=[dict(LINE, name="Bad Origin D", origin_line=prid)], verbose=False)
    eq("origin_line pin: non-origin-market (EN) line rejected", "no error", "ValueError")
except ValueError:
    eq("origin_line pin: non-origin-market (EN) line rejected", True, True)

# ---- line volumes (2026-12-01): a sourced report adds volumes to a line that EXISTS, keyed by the line's own id --
# (a DNB / library line's id hashes its natural key, so the new-line shape above can never reach it)
LV = {"line": rid, "volumes": [{"number": "3", "isbn13": "978-1-64505-003-2", "release_date": "2021-06",
                               "release_date_type": "digital", "page_count": 192}],
      "source_url": "https://example.test/vol3", "checked": "2026-12-01"}
corr.apply_line_corrections(cdb, entries=[LV], verbose=False)
v3 = corr._id("v_", rid, "3")
eq("line volumes: the volume lands on the line under the id every loader gives volume 3",
   cdb.execute("SELECT id, isbn13, release_date, release_date_precision, release_date_type, page_count FROM volume "
               "WHERE release_line_id=? AND number='3'", (rid,)).fetchone(),
   (v3, "9781645050032", "2021-06", "month", "digital", 192))
eq("line volumes: one override + one claim per value",
   (cdb.execute("SELECT COUNT(*) FROM override WHERE entity='volume' AND entity_id=?", (v3,)).fetchone()[0],
    cdb.execute("SELECT COUNT(*) FROM claim WHERE entity='volume' AND entity_id=? AND source='correction'", (v3,)).fetchone()[0]),
   (3, 3))
eq("line volumes: the date is a correction claim the resolver ranks",
   cdb.execute("SELECT value FROM claim WHERE entity='volume' AND entity_id=? AND field='release_date'", (v3,)).fetchone(),
   ("2021-06",))
corr.apply_line_corrections(cdb, entries=[LV], verbose=False)
eq("line volumes: idempotent", cdb.execute("SELECT COUNT(*) FROM volume WHERE release_line_id=?", (rid,)).fetchone()[0], 3)
v1 = corr._id("v_", rid, "1")
before = cdb.execute("SELECT isbn13, release_date FROM volume WHERE id=?", (v1,)).fetchone()
n_over = cdb.execute("SELECT COUNT(*) FROM override").fetchone()[0]
corr.apply_line_corrections(cdb, entries=[dict(LV, volumes=[{"number": "1", "release_date": "1999-03-04"}])], verbose=False)
eq("line volumes: a number the line already has is superseded -- nothing written",
   (cdb.execute("SELECT isbn13, release_date FROM volume WHERE id=?", (v1,)).fetchone(),
    cdb.execute("SELECT COUNT(*) FROM override").fetchone()[0]), (before, n_over))
corr.apply_line_corrections(cdb, entries=[dict(LV, volumes=[{"number": "4", "isbn13": "9781645050001"}])], verbose=False)
eq("line volumes: an ISBN another volume of the market carries is a conflict -- nothing written",
   cdb.execute("SELECT COUNT(*) FROM volume WHERE release_line_id=? AND number='4'", (rid,)).fetchone()[0], 0)
for label, bad, exc in (
        ("a line not in the catalogue", dict(LV, line="rl_000000000000"), SystemExit),
        ("an ISBN of another market", dict(LV, volumes=[{"number": "5", "isbn13": "9784063842760"}]), ValueError),
        ("a date type outside on_sale / published / digital",
         dict(LV, volumes=[{"number": "5", "release_date": "2021", "release_date_type": "legal_deposit"}]), ValueError),
        ("a date that is not YYYY, YYYY-MM or YYYY-MM-DD", dict(LV, volumes=[{"number": "5", "release_date": "06/2021"}]), ValueError),
        ("a date type without a date", dict(LV, volumes=[{"number": "5", "release_date_type": "digital"}]), ValueError),
        ("a volume without a number", dict(LV, volumes=[{"isbn13": "9781645050049"}]), ValueError),
        ("an entry without a source", {k: v for k, v in LV.items() if k != "source_url"}, ValueError)):
    try:
        corr.apply_line_corrections(cdb, entries=[bad], verbose=False)
        eq("line volumes: %s rejected" % label, "no error", exc.__name__)
    except exc:
        eq("line volumes: %s rejected" % label, True, True)
eq("line volumes: a rejected entry leaves no volume 5",
   cdb.execute("SELECT COUNT(*) FROM volume WHERE release_line_id=? AND number='5'", (rid,)).fetchone()[0], 0)
eq("line volumes: the ids 3e must treat as present (load_line_volume_ids)",
   corr.load_line_volume_ids(entries=[LV, dict(LV, line="rl_x", volumes=[{"number": "7"}, {"number": " 8 "}])]),
   {v3, corr._id("v_", "rl_x", "7"), corr._id("v_", "rl_x", "8")})

# deferred minor closed 2026-12-02: a market override later in the file than a line-volumes entry for the same
# line is applied first (line-volumes entries run after every other lines.json entry), so the ISBN is checked
# against the line's corrected market
cdb.execute("INSERT INTO release_line(id,work_id,medium,market,language,created_at,updated_at)"
            " VALUES('rl_mkt_order','w_t','manga','JP','ja','x','x')")
try:
    corr.apply_line_corrections(cdb, entries=[
        dict(LV, line="rl_mkt_order", volumes=[{"number": "2", "isbn13": "9781645050100"}]),
        {"line": "rl_mkt_order", "market": "EN", "source_url": "https://example.test/m", "checked": "2026-12-02"}],
        verbose=False)
    got = cdb.execute("SELECT market, (SELECT isbn13 FROM volume WHERE release_line_id='rl_mkt_order' AND number='2') "
                      "FROM release_line WHERE id='rl_mkt_order'").fetchone()
except ValueError as err:
    got = ("ValueError", str(err)[:60])
eq("line volumes: a market override later in the file is applied first", got, ("EN", "9781645050100"))

# ---- join (2026-12-02): one edition a library split into two lines -> the fragment folds into the survivor ----
def _jline(rid, work="w_t", market="DE", medium="manga"):
    cdb.execute("INSERT INTO release_line(id,work_id,medium,market,language,created_at,updated_at)"
                " VALUES(?,?,?,?,?,'x','x')", (rid, work, medium, market, {"DE": "de", "EN": "en"}[market]))
def _jvol(rid, num, isbn):
    cdb.execute("INSERT INTO volume(id,release_line_id,number,isbn13,created_at,updated_at) VALUES(?,?,?,?,'x','x')",
                (corr._id("v_", rid, num), rid, num, isbn))
_jline("rl_j_surv"); _jvol("rl_j_surv", "1", "9783753900018"); _jvol("rl_j_surv", "2", "9783753900025")
_jline("rl_j_frag"); _jvol("rl_j_frag", "2", "9783753900025"); _jvol("rl_j_frag", "3", "9783753900032")
JOIN = {"line": "rl_j_frag", "join_into": "rl_j_surv", "source_url": "https://example.test/set", "checked": "2026-12-02"}
corr.apply_line_corrections(cdb, entries=[JOIN, dict(LV, line="rl_j_surv", volumes=[{"number": "4", "isbn13": "9783753900049"}])],
                            verbose=False)
eq("join: the fragment's volumes are the survivor's now (the same ISBN dropped, a new number moved under its id)",
   cdb.execute("SELECT id, number, isbn13 FROM volume WHERE release_line_id='rl_j_surv' ORDER BY number").fetchall(),
   [(corr._id("v_", "rl_j_surv", n), n, i) for n, i in
    (("1", "9783753900018"), ("2", "9783753900025"), ("3", "9783753900032"), ("4", "9783753900049"))])
eq("join: the fragment line is gone", cdb.execute("SELECT COUNT(*) FROM release_line WHERE id='rl_j_frag'").fetchone()[0], 0)
eq("join: idempotent (a second run finds the fragment gone and the survivor whole)",
   (corr.apply_line_corrections(cdb, entries=[JOIN], verbose=False) is not None,
    cdb.execute("SELECT COUNT(*) FROM volume WHERE release_line_id='rl_j_surv'").fetchone()[0]), (True, 4))
_jline("rl_j_s2"); _jvol("rl_j_s2", "1", "9783753900056")
_jline("rl_j_f2"); _jvol("rl_j_f2", "1", "9783753900018")
_jline("rl_j_f3"); _jvol("rl_j_f3", "1", None)
_jline("rl_j_en", market="EN")
_jline("rl_j_ln", medium="light_novel")
for label, bad in (("a number both lines hold under different ISBNs", dict(JOIN, line="rl_j_f2", join_into="rl_j_s2")),
                   ("a number both hold, one without an ISBN", dict(JOIN, line="rl_j_f3", join_into="rl_j_s2")),
                   ("another market", dict(JOIN, line="rl_j_en", join_into="rl_j_s2")),
                   ("another medium", dict(JOIN, line="rl_j_ln", join_into="rl_j_s2")),
                   ("a line joined into itself", dict(JOIN, line="rl_j_s2", join_into="rl_j_s2")),
                   ("a survivor not in the catalogue", dict(JOIN, line="rl_j_f2", join_into="rl_000000000000")),
                   ("an entry without a source", {k: v for k, v in JOIN.items() if k != "source_url"})):
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            corr.apply_line_corrections(cdb, entries=[bad], verbose=False)
        eq("join: %s refused" % label, "no error", "an error")
    except (ValueError, SystemExit):
        eq("join: %s refused" % label, True, True)
eq("join: a refused entry moves nothing",
   cdb.execute("SELECT COUNT(*) FROM volume WHERE release_line_id IN ('rl_j_f2','rl_j_f3')").fetchone()[0], 2)
for label, entries in (("a chain (the survivor is joined elsewhere)",
                        [dict(JOIN, line="rl_j_f2", join_into="rl_j_s2"), dict(JOIN, line="rl_j_s2", join_into="rl_j_surv")]),
                       ("one fragment joined twice",
                        [dict(JOIN, line="rl_j_f2", join_into="rl_j_s2"), dict(JOIN, line="rl_j_f2", join_into="rl_j_surv")])):
    eq("join: %s refused (join_problems)" % label, bool(corr.join_problems(entries)), True)
out = io.StringIO()
with contextlib.redirect_stdout(out):
    corr.apply_line_corrections(cdb, entries=[dict(JOIN, line="rl_gone_frag", join_into="rl_j_s2")], verbose=False)
eq("join: a fragment this build does not have is reported, not failed (DNB may have joined the set itself)",
   "STALE" in out.getvalue() and "rl_gone_frag" in out.getvalue(), True)
# a join may name its fragment by library line key (two-build review, 2026-12-02): a KR/CN line's id is not always its
# key's hash, and once a join retires it the next build mints another -- the key finds the line in every build
cdb.execute("CREATE TABLE IF NOT EXISTS krcn_line (key TEXT PRIMARY KEY, rl_id TEXT, role TEXT)")
_jline("rl_j_s5", work="w_other"); _jvol("rl_j_s5", "1", "9783753900018")
_jline("rl_j_minted", work="w_other"); _jvol("rl_j_minted", "2", "9783753900025")
cdb.execute("INSERT INTO krcn_line(key, rl_id, role) VALUES('dnb:555', 'rl_j_minted', 'new_work')")
corr.apply_line_corrections(cdb, entries=[{"line_key": "dnb:555", "join_into": "rl_j_s5", "source_url": "https://example.test/k",
                                           "checked": "2026-12-02"}], verbose=False)
eq("join by line_key: the fragment is found under whatever id this build gave it",
   (cdb.execute("SELECT number FROM volume WHERE release_line_id='rl_j_s5' ORDER BY number").fetchall(),
    cdb.execute("SELECT COUNT(*) FROM release_line WHERE id='rl_j_minted'").fetchone()[0]), ([("1",), ("2",)], 0))
eq("join_problems: an entry with both line and line_key, or neither, is refused",
   (bool(corr.join_problems([{"line": "rl_a", "line_key": "dnb:1", "join_into": "rl_b", "source_url": "x", "checked": "x"}])),
    bool(corr.join_problems([{"join_into": "rl_b", "source_url": "x", "checked": "x"}]))), (True, True))
# review I1: a medium override on the survivor runs first; the fragment of the same edition follows it into the join
_jline("rl_j_s4", work="w_other", medium="manga"); _jvol("rl_j_s4", "1", "9783753900018")
_jline("rl_j_f4", work="w_other", medium="manga"); _jvol("rl_j_f4", "2", "9783753900025")
try:
    corr.apply_line_corrections(cdb, entries=[
        {"line": "rl_j_s4", "medium": "manhwa", "source_url": "https://example.test/m", "checked": "2026-12-02"},
        dict(JOIN, line="rl_j_f4", join_into="rl_j_s4")], verbose=False)
    got = cdb.execute("SELECT number FROM volume WHERE release_line_id='rl_j_s4' ORDER BY number").fetchall()
except ValueError as err:
    got = str(err)[:60]
eq("join: an override on the survivor carries the fragment with it", got, [("1",), ("2",)])
cdb.execute("CREATE TABLE IF NOT EXISTS dnb_line (key TEXT PRIMARY KEY, rl_id TEXT, role TEXT, exported INTEGER)")
cdb.execute("INSERT INTO dnb_line(key, rl_id, role, exported) VALUES('dnb:9', 'rl_wait_frag', 'absorbed', 0)")
out = io.StringIO()
with contextlib.redirect_stdout(out):
    corr.apply_line_corrections(cdb, entries=[dict(JOIN, line="rl_wait_frag", join_into="rl_j_s2")], verbose=False)
eq("join: a fragment whose volumes are all announced (absorbed) waits -- no STALE, no 'remove'",
   ("waits" in out.getvalue(), "STALE" in out.getvalue(), "remove" in out.getvalue()), (True, False, False))

# review fixes (2026-12-01): the id every loader gives a number is case-blind and canonical ("01" is "1")
vex = corr._id("v_", rid, "Ex")
cdb.execute("INSERT INTO volume(id,release_line_id,number,release_date,release_date_precision,release_date_type,"
            "created_at,updated_at) VALUES(?,?,'Ex','2020-05-05','day','on_sale','x','x')", (vex, rid))
n_over = cdb.execute("SELECT COUNT(*) FROM override").fetchone()[0]
corr.apply_line_corrections(cdb, entries=[dict(LV, volumes=[{"number": "EX", "release_date": "1999"}])], verbose=False)
eq("line volumes: a case variant of a source's number is that volume -- superseded, its values untouched",
   (cdb.execute("SELECT release_date, release_date_precision FROM volume WHERE id=?", (vex,)).fetchone(),
    cdb.execute("SELECT COUNT(*) FROM override").fetchone()[0]), (("2020-05-05", "day"), n_over))
corr.apply_line_corrections(cdb, entries=[dict(LV, volumes=[{"number": "01", "release_date": "1999"}])], verbose=False)
eq("line volumes: '01' is volume 1 -- superseded, no second volume 1",
   cdb.execute("SELECT COUNT(*) FROM volume WHERE release_line_id=? AND number IN ('01','1')", (rid,)).fetchone()[0], 1)
eq("line volumes: load_line_volume_ids canonicalises '07' to volume 7",
   corr.load_line_volume_ids(entries=[dict(LV, line="rl_x", volumes=[{"number": "07"}])]), {corr._id("v_", "rl_x", "7")})
cdb.execute("INSERT INTO release_line(id,work_id,medium,market,language,created_at,updated_at)"
            " VALUES('rl_de_k','w_t','manga','DE','de','x','x')")
corr.apply_line_corrections(cdb, entries=[dict(LV, line="rl_de_k", volumes=[{"number": "1", "isbn13": "9782889510009"}])],
                            verbose=False)
eq("line volumes: a KAZE German ISBN (registration group 2) is accepted on a German line, as stage 6b accepts it",
   cdb.execute("SELECT isbn13 FROM volume WHERE release_line_id='rl_de_k' AND number='1'").fetchone(), ("9782889510009",))
for label, bad in (
        ("a licensed (non-JP) volume with neither a date nor an ISBN (stage 7 refuses it)", {"number": "6"}),
        ("a January 1 day date (resolve reads it as a bare year)", {"number": "6", "release_date": "2021-01-01"}),
        ("a date more than two years out (resolve drops it)", {"number": "6", "release_date": "2099"}),
        ("a date that is not a calendar date", {"number": "6", "release_date": "2021-02-31"}),
        ("a page count the export drops (outside 20-2000)", {"number": "6", "isbn13": "9781645050056", "page_count": 5})):
    try:
        corr.apply_line_corrections(cdb, entries=[dict(LV, volumes=[bad])], verbose=False)
        eq("line volumes: %s rejected" % label, "no error", "ValueError")
    except ValueError:
        eq("line volumes: %s rejected" % label, True, True)

# ---- medium override (2026-09-23 follow-up: the Denma orig_series_id defect) --
# Denma's shape: three already-cataloged lines (JP/EN/KR), all tagged plain
# 'manga' upstream (no medium hint), so pick_origin's step 2 (earliest date)
# picks JP even though the work is Korean in origin. The fix is a correction
# that retags the medium WITHOUT re-keying the line (medium is hashed into the
# id -- see _id() below -- so a fresh id computed from the new medium would not
# match the real line and would create a duplicate).
cdb.execute("INSERT INTO release_line(id,work_id,medium,market,language,created_at,updated_at)"
            " VALUES('rl_kr','w_t','manga','KR','ko','x','x')")
before_ids = {r[0] for r in cdb.execute("SELECT id FROM release_line WHERE work_id='w_t'")}
MEDIUM_OVERRIDE = [
    {"line": "rl_jp", "medium": "manhwa", "source_url": "https://example.test/medium", "checked": "2026-09-23"},
    {"line": rid, "medium": "manhwa", "source_url": "https://example.test/medium", "checked": "2026-09-23"},
    {"line": "rl_kr", "medium": "manhwa", "source_url": "https://example.test/medium", "checked": "2026-09-23"},
]
corr.apply_line_corrections(cdb, entries=MEDIUM_OVERRIDE, verbose=False)
after_ids = {r[0] for r in cdb.execute("SELECT id FROM release_line WHERE work_id='w_t'")}
eq("medium override: ids unchanged", after_ids, before_ids)
eq("medium override: medium updated on all three lines",
   sorted(v for (v,) in cdb.execute("SELECT medium FROM release_line WHERE id IN ('rl_jp', ?, 'rl_kr')", (rid,))),
   ["manhwa", "manhwa", "manhwa"])
corr.apply_line_corrections(cdb, entries=MEDIUM_OVERRIDE, verbose=False)
eq("medium override: idempotent (still 3 lines, still manhwa)",
   cdb.execute("SELECT COUNT(*) FROM release_line WHERE work_id='w_t' AND medium='manhwa'").fetchone()[0], 3)
try:
    corr.apply_line_corrections(cdb, entries=[{"line": "rl_does_not_exist", "medium": "manhwa",
                                               "source_url": "https://example.test/medium", "checked": "2026-09-23"}],
                                verbose=False)
    eq("medium override: stale line rejected", "no error", "SystemExit")
except SystemExit:
    eq("medium override: stale line rejected", True, True)
try:
    corr.apply_line_corrections(cdb, entries=[{"line": "rl_jp", "medium": "not_a_medium",
                                               "source_url": "https://example.test/medium", "checked": "2026-09-23"}],
                                verbose=False)
    eq("medium override: unknown medium rejected", "no error", "ValueError")
except ValueError:
    eq("medium override: unknown medium rejected", True, True)

# ---- market override (2026-09-23 cleanup, item 3: Denma's mislabelled "ja" line) --
MARKET_OVERRIDE = [{"line": "rl_jp", "market": "KR",
                    "source_url": "https://example.test/market", "checked": "2026-09-23"}]
corr.apply_line_corrections(cdb, entries=MARKET_OVERRIDE, verbose=False)
eq("market override: market + language updated",
   cdb.execute("SELECT market, language FROM release_line WHERE id='rl_jp'").fetchone(),
   ("KR", "ko"))
eq("market override: id unchanged", cdb.execute("SELECT 1 FROM release_line WHERE id='rl_jp'").fetchone(), (1,))
corr.apply_line_corrections(cdb, entries=MARKET_OVERRIDE, verbose=False)
eq("market override: idempotent",
   cdb.execute("SELECT market FROM release_line WHERE id='rl_jp'").fetchone(), ("KR",))
try:
    corr.apply_line_corrections(cdb, entries=[{"line": "rl_does_not_exist", "market": "KR",
                                               "source_url": "https://example.test/market", "checked": "2026-09-23"}],
                                verbose=False)
    eq("market override: stale line rejected", "no error", "SystemExit")
except SystemExit:
    eq("market override: stale line rejected", True, True)
try:
    corr.apply_line_corrections(cdb, entries=[{"line": "rl_jp", "market": "XX",
                                               "source_url": "https://example.test/market", "checked": "2026-09-23"}],
                                verbose=False)
    eq("market override: unknown market rejected", "no error", "ValueError")
except ValueError:
    eq("market override: unknown market rejected", True, True)
try:
    corr.apply_line_corrections(cdb, entries=[{"line": "rl_jp",
                                               "source_url": "https://example.test/x", "checked": "2026-09-23"}],
                                verbose=False)
    eq("neither medium nor market nor volumes rejected", "no error", "ValueError")
except ValueError:
    eq("neither medium nor market nor volumes rejected", True, True)

# ---- exclusion (2026-09-23 cleanup: The Walking Dead is not in scope) --------
cdb.execute("INSERT INTO work(id,primary_title,created_at,updated_at) VALUES('w_x','Excluded Work','x','x')")
cdb.execute("INSERT INTO release_line(id,work_id,medium,market,language,created_at,updated_at)"
            " VALUES('rl_x1','w_x','manga','EN','en','x','x')")
cdb.execute("INSERT INTO volume(id,release_line_id,number,created_at,updated_at)"
            " VALUES('v_x1','rl_x1','1','x','x')")
cdb.execute("INSERT INTO composition(volume_id,contains,ref_list) VALUES('v_x1','volume','[1]')")
cdb.execute("INSERT INTO claim(entity,entity_id,field,value,source,licence,retrieved_at)"
            " VALUES('volume','v_x1','release_date','2020-01-01','wikipedia','facts_only','x')")
cdb.execute("INSERT INTO claim(entity,entity_id,field,value,source,licence,retrieved_at)"
            " VALUES('release_line','rl_x1','line_name','Excluded Work','wikipedia','facts_only','x')")
cdb.execute("INSERT INTO work_title(work_id,language,title,kind) VALUES('w_x','en','Excluded Work','official')")
EXCLUSION = [{"work": "w_x", "source_url": "https://example.test/excluded", "checked": "2026-09-23"}]
corr.apply_exclusions(cdb, entries=EXCLUSION, verbose=False)
eq("exclusion: work row gone", cdb.execute("SELECT 1 FROM work WHERE id='w_x'").fetchone(), None)
eq("exclusion: release_line gone", cdb.execute("SELECT 1 FROM release_line WHERE id='rl_x1'").fetchone(), None)
eq("exclusion: volume gone", cdb.execute("SELECT 1 FROM volume WHERE id='v_x1'").fetchone(), None)
eq("exclusion: composition gone", cdb.execute("SELECT 1 FROM composition WHERE volume_id='v_x1'").fetchone(), None)
eq("exclusion: claims gone",
   cdb.execute("SELECT COUNT(*) FROM claim WHERE entity_id IN ('v_x1','rl_x1')").fetchone()[0], 0)
eq("exclusion: work_title gone", cdb.execute("SELECT 1 FROM work_title WHERE work_id='w_x'").fetchone(), None)
eq("exclusion: unrelated work untouched", cdb.execute("SELECT 1 FROM work WHERE id='w_t'").fetchone(), (1,))
# NOT idempotent within one already-built db, unlike the UPDATE-based medium
# override: a DELETE has nothing to re-apply. That's fine -- corrections run
# once per rebuild, against a freshly built db where the work always exists
# again (same as every other stage). Calling it twice on the same db state IS
# a stale correction: the work really is gone.
try:
    corr.apply_exclusions(cdb, entries=[{"work": "w_does_not_exist",
                                         "source_url": "https://example.test/excluded", "checked": "2026-09-23"}],
                          verbose=False)
    eq("exclusion: stale work rejected", "no error", "SystemExit")
except SystemExit:
    eq("exclusion: stale work rejected", True, True)

# ---- exclusion that keeps lines (2026-12-07: an American comic series whose article also lists one manga) ----
cdb.execute("INSERT INTO work(id,primary_title,created_at,updated_at) VALUES('w_k','Kuro Comics','x','x')")
for _rid, _vid in (("rl_k1", "v_k1"), ("rl_k2", "v_k2"), ("rl_k3", "v_k3")):
    cdb.execute("INSERT INTO release_line(id,work_id,medium,market,language,created_at,updated_at)"
                " VALUES(?,'w_k','manga','EN','en','x','x')", (_rid,))
    cdb.execute("INSERT INTO volume(id,release_line_id,number,created_at,updated_at) VALUES(?,?,'1','x','x')", (_vid, _rid))
    cdb.execute("INSERT INTO composition(volume_id,contains,ref_list) VALUES(?,'volume','[1]')", (_vid,))
    cdb.execute("INSERT INTO claim(entity,entity_id,field,value,source,licence,retrieved_at)"
                " VALUES('volume',?,'release_date','2020-01-01','wikipedia','facts_only','x')", (_vid,))
    cdb.execute("INSERT INTO claim(entity,entity_id,field,value,source,licence,retrieved_at)"
                " VALUES('release_line',?,'line_name','Kuro Comics','wikipedia','facts_only','x')", (_rid,))
cdb.execute("INSERT INTO work_title(work_id,language,title,kind) VALUES('w_k','en','Kuro Comics','official')")
KEEP = {"work": "w_k", "keep_lines": ["rl_k2"], "source_url": "https://example.test/comics", "checked": "2026-12-07"}
for _bad, _why in (([], "an empty list"), ("rl_k2", "not a list"), (["w_k"], "not a line id"), ([7], "not text")):
    try:
        corr.apply_exclusions(cdb, entries=[dict(KEEP, keep_lines=_bad)], verbose=False)
        eq("keep_lines %s rejected" % _why, "no error", "ValueError")
    except ValueError:
        eq("keep_lines %s rejected" % _why, True, True)
try:
    corr.apply_exclusions(cdb, entries=[dict(KEEP, keep_lines=["rl_x1b"])], verbose=False)
    eq("keep_lines: a kept line that is not a line of the work is stale", "no error", "SystemExit")
except SystemExit:
    eq("keep_lines: a kept line that is not a line of the work is stale", True, True)
eq("keep_lines: a refused entry removed nothing",
   cdb.execute("SELECT COUNT(*) FROM release_line WHERE work_id='w_k'").fetchone()[0], 3)
eq("keep_lines: one entry applied", corr.apply_exclusions(cdb, entries=[KEEP], verbose=False), 1)
eq("keep_lines: the work stays", cdb.execute("SELECT 1 FROM work WHERE id='w_k'").fetchone(), (1,))
eq("keep_lines: its titles stay", cdb.execute("SELECT COUNT(*) FROM work_title WHERE work_id='w_k'").fetchone()[0], 1)
eq("keep_lines: only the kept line is left",
   [r[0] for r in cdb.execute("SELECT id FROM release_line WHERE work_id='w_k'")], ["rl_k2"])
eq("keep_lines: the other lines' volumes, compositions and claims went with them",
   (cdb.execute("SELECT COUNT(*) FROM volume WHERE id IN ('v_k1','v_k3')").fetchone()[0],
    cdb.execute("SELECT COUNT(*) FROM composition WHERE volume_id IN ('v_k1','v_k3')").fetchone()[0],
    cdb.execute("SELECT COUNT(*) FROM claim WHERE entity_id IN ('v_k1','v_k3','rl_k1','rl_k3')").fetchone()[0]), (0, 0, 0))
eq("keep_lines: the kept line's volume, composition and claims are untouched",
   (cdb.execute("SELECT COUNT(*) FROM volume WHERE id='v_k2'").fetchone()[0],
    cdb.execute("SELECT COUNT(*) FROM composition WHERE volume_id='v_k2'").fetchone()[0],
    cdb.execute("SELECT COUNT(*) FROM claim WHERE entity_id IN ('v_k2','rl_k2')").fetchone()[0]), (1, 1, 2))
# what it removed is on record for the ids stage (tier0/carried_ids.py redirects): a published id of the work that is
# NOT on this list was not retired by the entry -- a kept line the article renamed is under a new id and needs its
# redirect (review 2026-12-08: "every line that is not kept" passed the old kept line's ids over without a row)
import json, tempfile as _tf
_removed = lambda: json.loads((cdb.execute("SELECT value FROM meta WHERE key='corrections:removed_lines'").fetchone() or ["null"])[0])
eq("keep_lines: the lines the entry removed are on record (a whole excluded work's are not: its id is the record)",
   _removed(), ["rl_k1", "rl_k3"])
eq("keep_lines: applied again (a rebuilt work with nothing else to lose) is no error",
   corr.apply_exclusions(cdb, entries=[KEEP], verbose=False), 1)
eq("keep_lines: ... and the record of what was removed stands", _removed(), ["rl_k1", "rl_k3"])
_xd = _tf.mkdtemp(prefix="opentome-excl-")
with open(os.path.join(_xd, "excluded.json"), "w", encoding="utf8") as _f:
    json.dump([EXCLUSION[0], KEEP], _f)
eq("load_exclusions: whole works only", corr.load_exclusions(_xd), ["w_x"])
eq("load_kept_lines: the works that keep lines", corr.load_kept_lines(_xd), {"w_k": ["rl_k2"]})

# split_arcs groups on the PRE-round identity (heading cleanup final review, I1): records that fell
# through a heading share no arc-stem group with the work's own records in the same article.
def _arc_shape(order):
    secs = {"M": "== Manga ==\n" + "x" * 50 + "\n", "P": "== Publication history ==\n" + "y" * 50 + "\n"}
    w = "".join(secs[k] for k in order)
    px, py = w.index("x") + 5, w.index("y") + 5
    mk = lambda o, t, n, i: {"_offset": o, "volume": n, "title": t,
                             "markets": {"ja": {"market": "JP", "number": n, "isbn13": i}}}
    recs = ([mk(px + k, f"Foo {k+1}", str(k + 1), f"A{k}") for k in range(3)]
            + [mk(py + k, f"Bar {k+1}", str(k + 1), f"B{k}") for k in range(2)])
    recs.sort(key=lambda r: r["_offset"])
    sp = RL.split(w, "Foo", "Foo", recs)
    held = RL.hold_clashes([("w_foo", sp)])
    sp = RL.hold(sp, {n for _, n in held})
    return [(r["line"], r.get("arc_of"), r["volume"]) for r in sp]
_main3 = [("Foo", None, "1"), ("Foo", None, "2"), ("Foo", None, "3")]
_pub2 = [("Foo (Publication history)", None, "1"), ("Foo (Publication history)", None, "2")]
eq("arc groups: held group after the main list keeps its heading name, no arc", _arc_shape("MP"), _main3 + _pub2)
eq("arc groups: held group first leaves the main list unparented and numbered", _arc_shape("PM"), _pub2 + _main3)

# ---- chapter lists: ranges, bare entries and half chapters (2026-11-05) ----------------
# Measured on the English corpus: 3,396 of 29,442 chapter lists parsed to ONE number, and 2,609 of
# those state a range in the source ("Chapters 12–21") that was read as its first number only; the
# same miss left holes in longer lists ("002–005." read as 2). A half chapter ("18.5") was floored
# to a whole number that belongs to another volume. Every string below is made up.
eq("ch: range at the start of an entry", parse_chapters("\n*Chapters 1–11\n*Bonus\n"), list(range(1, 12)))
eq("ch: range written with a hyphen", parse_chapters("* Episodes 1-8\n* Postscript"), list(range(1, 9)))
eq("ch: label repeated on the range end", parse_chapters("* File.27 – File.41\n* Extra: X"), list(range(27, 42)))
eq("ch: bare numbered range, then a single", parse_chapters('* 002–005. {{Nihongo|"Sample (1–4)"|x|y}}\n* 006. Z'), [2, 3, 4, 5, 6])
eq("ch: range after a chapter word inside a sentence", parse_chapters("* This book holds chapters 129-138."), list(range(129, 139)))
eq("ch: the same in French", parse_chapters("* Ce livre contient les chapitres 12-20."), list(range(12, 21)))
eq("ch: label with a colon", parse_chapters("* Chapters: 54–57"), [54, 55, 56, 57])
eq("ch: a series' own label word", parse_chapters("* Mission 12–19"), list(range(12, 20)))
eq("ch: a label of two words", parse_chapters("* Lesson Time 15–21"), list(range(15, 22)))
eq("ch: range followed by prose", parse_chapters("* Chapters 212–242 from ''Sample Magazine''"), list(range(212, 243)))
eq("ch: only a plural allows prose after the range", parse_chapters("* Chapter 5 - 10 years later"), [5])
eq("ch: issues collected, said in a sentence", parse_chapters("* This book gathers issues 71-79 plus an extra."), list(range(71, 80)))
eq("ch: zero-padded range", parse_chapters("* Take 001 – 007"), list(range(1, 8)))
eq("ch: a range from chapter 0", parse_chapters("* Chapters 0–21"), list(range(0, 22)))
eq("ch: an em dash between two numbers", parse_chapters("* Chapters 10—16"), list(range(10, 17)))
for _dash in ("&ndash;", "&mdash;", "&#8211;", "{{ndash}}", "{{snd}}", "{{spaced ndash}}", " &ndash; "):
    eq("ch: dash written as " + _dash.strip(), parse_chapters("* Chapters 3" + _dash + "5"), [3, 4, 5])
eq("ch: an em dash before a title is not read (as before)", parse_chapters("* Chapter 3 — A Title\n* Intermission 2 — Another"), [])
eq("ch: range followed by a bracket", parse_chapters("* Chapters 28–43 (see the note)"), list(range(28, 44)))
eq("ch: a range and a single entry", parse_chapters("* Episodes 9-15\n* Episode 16: Extra\n* Postscript"), list(range(9, 17)))
# a range in words, at the head of an entry and after a chapter word (about 320 French entries, 10 English)
eq("ch: a French range", parse_chapters("* Chapitres 1 à 12"), list(range(1, 13)))
eq("ch: a French range ending on a half, then markup", parse_chapters("Chapitres 15 à 28.5 {{Sample|x}}"), [*range(15, 29), 28.5])
eq("ch: an English range in words", parse_chapters("* Chapter 1 to 20\n* Chapters 21 to 27 and an extra"), list(range(1, 28)))
eq("ch: a singular needs the entry to end there", parse_chapters("* Chapter 3 to 5 years later"), [])
eq("ch: words for a range need a chapter word", parse_chapters("* From 3 to 5\n* 9 to 17"), [])
eq("ch: a main range beside extras that start alike", parse_chapters("* Chapters 1–4\n* Extras 1–2"), [1, 2, 3, 4])
_bare = parse_chapters("* Chapter 48\n* Chapter 49\n* Sample pages (from 24 - 54)")
eq("ch: bare entries beside a number that is not at the head of its entry", [n for n in (48, 49) if n in _bare], [48, 49])
eq("ch: bare entries beside an extra numbered apart", 5 in parse_chapters("* Chapter 5\n* Bonus 1: X"), True)
# shapes that are NOT a range
eq("ch: a title that begins with a number", parse_chapters("* 5 - 10 Things"), [5])
eq("ch: a descending pair", parse_chapters("* 12–3. Title"), [12])
eq("ch: an absurd span", parse_chapters("* Chapters 1–900"), [1])
eq("ch: a part number after a padded chapter", parse_chapters("* Chapter II. 01-2: Sample"), [1])
eq("ch: parts of one chapter, unpadded", parse_chapters("* Chapter 3-1: A\n* Chapter 3-2: B\n* Chapter 3-3: C\n* Chapter 3-4: D"), [3])
eq("ch: part numbering switches off every pair in the list", parse_chapters("* Block 1-2: A\n* Block 1-3: B\n* Block 2-11: C"), [1, 2])
eq("ch: a range that would end on a date", parse_chapters("* Chapter 1 – 24.12.2029"), [1])
eq("ch: a range that would end on a time", parse_chapters("* Chapter 7 - 11:59"), [7])
# these keep whatever their first number gives today (not a chapter; a known leftover) but must not grow
eq("ch: part numbers inside a title are not a range", 5 in parse_chapters('* {{Nihongo|"A Sample Title (4–6)"|x|y}}'), False)
eq("ch: special chapters are not expanded", 2 in parse_chapters("* Special chapters 1–2"), False)
eq("ch: bonus entries are not expanded", 2 in parse_chapters("* Bonus 1–3"), False)
eq("ch: parts of one round are not expanded", 2 in parse_chapters("* Round 5, part 1–3"), False)
eq("ch: French words for things numbered apart", 2 in parse_chapters("* Hors-série 1–3\n* Partie 1–2"), False)
eq("ch: a page range after the chapter's own number", 6 in parse_chapters("* Chapter 3 (pages 5–40)"), False)
eq("ch: one long word is not two short ones", 2 in parse_chapters("* Supercalifragilistic 1–3"), False)
eq("ch: explicit bullets unchanged", parse_chapters("* Chapter 1: A\n* Chapter 2: B\n* 3. C"), [1, 2, 3])
eq("ch: numbered-list template unchanged", parse_chapters("{{Numbered list|start=12|A|B|C}}"), [12, 13, 14])
eq("ch: French ordinal template unchanged", parse_chapters("* {{5e|épisode}} : X\n* {{6e|épisode}} : Y"), [5, 6])
# half chapters
eq("ch: a half chapter stays a half", parse_chapters('* Chapter 18.5: "Sample"\n* Bonus: "Other"'), [18.5])
eq("ch: halves beside wholes", parse_chapters("* 14. A\n* 14.5. B\n* 15. C"), [14, 14.5, 15])
eq("ch: range ending on a half", parse_chapters("*Chapters 1-10.5"), [*range(1, 11), 10.5])
eq("ch: range starting on a half", parse_chapters("* Chapters 27.5–30"), [27.5, 28, 29, 30])
eq("ch: a range of halves", parse_chapters("* Stage 1–3\n* Stage 1.5–3.5"), [1, 1.5, 2, 2.5, 3, 3.5])
eq("ch: a part number is not a half (floored as before)", parse_chapters("* 12.1: A\n* 12.2: B\n* 13. C"), [12, 13])
eq("ch: whole numbers stay integers", [type(x).__name__ for x in parse_chapters("* 14. A\n* 14.5. B")], ["int", "float"])
# an entry that is only a chapter word and its number (235 lists read nothing, or only their titled entry)
eq("ch: bare entries", parse_chapters("* Chapter 128\n* Chapter 129\n* Chapter 130"), [128, 129, 130])
eq("ch: bare entries after a titled one", parse_chapters('*File 40 – "Sample"\n*File 41\n*File 42'), [40, 41, 42])
eq("ch: a bare half chapter", parse_chapters("* Chapters 21–23\n* Chapter 23.5\n* Chapters 24–25\n* Bonus Comic"), [21, 22, 23, 23.5, 24, 25])
eq("ch: bare entries beside unlabelled numbers", parse_chapters("* 19. A\n* Chapter 20\n* 21. B"), [19, 20, 21])
eq("ch: a bare entry needs a chapter word", parse_chapters("* 2010\n* Volume 3\n* Part 2"), [])
eq("ch: a bare entry is the whole entry", parse_chapters("* Chapter 5 and other stories"), [])
eq("ch: bare parts under an entry numbered with another word", parse_chapters("Episode 7: A\n* Act1\n* Act2\n* Act3"), [7])
eq("ch: bare entries with the list's own word", parse_chapters("* Act 034.5\n* Act 035. A\n* Act 036. B"), [34.5, 35, 36])
# an entry that opens with its number and goes straight into a quoted or templated title
# (about 1,300 lists, most of them French; most read nothing before)
eq("ch: a number, then a quoted title", parse_chapters('* 001 "Sample"\n* 002 "Other"\n* 003 "Third"'), [1, 2, 3])
eq("ch: a word, a number, then a templated title", parse_chapters('*Fight 1 {{nihongo|"A"|x|y}}\n*Fight 2 {{nihongo|"B"|x|y}}'), [1, 2])
eq("ch: a word joined to its number by a dot", parse_chapters('*RIDE.670 {{nihongo|"A"|x|y}}\n*RIDE.670.5 {{nihongo|"B"|x|y}}'), [670, 670.5])
eq("ch: a bold number, then a templated title", parse_chapters("* '''059 ''' {{Sample|A (1)|x|y}}\n* '''060 ''' {{Sample|A (2)|x|y}}"), [59, 60])
eq("ch: a hash and a number, then a template", parse_chapters("* #359 {{sample||x|y}}\n* #360 {{sample||x|y}}"), [359, 360])
eq("ch: a titled entry's date is not read", parse_chapters('* 02 "Sample" 10.4.2029\n* 03 "Other" 27.7.2029'), [2, 3])
eq("ch: a titled half chapter", parse_chapters('* 070.5 "Sample"'), [70.5])
eq("ch: mixed with separated entries", parse_chapters('* Act 8: "A"\n* Act 9: "B"\n* Act 10 "C"\n* Act 11: "D"'), [8, 9, 10, 11])
eq("ch: not after a word for something numbered apart", parse_chapters('* Bonus 1 "Sample"\n* Volume 3 "Other"\n* Part 2 {{sample|x}}'), [])
eq("ch: not after two words", parse_chapters('* Sample Story act 50 "A"'), [])
# a number inside quotes or bold that opened before it: what follows is the closing mark, and the
# entry is read only when a separator, a template or a title comes after it
eq("ch: an italic title that ends in a number", parse_chapters("* ''Sample 009'' Part II: A"), [])
eq("ch: a quoted title that ends in a number", parse_chapters('* "After 7"\n* "Sample1"'), [])
eq("ch: a title ending in a number beside real entries", parse_chapters("* ''District 22''\n* 11. A\n* 12. B"), [11, 12])
eq("ch: a bold chapter word and number, then a separator", parse_chapters("* '''Chapitre 14''' : Sample 1 : A\n* '''Chapitre 15''' : Sample 2 : B"), [14, 15])
eq("ch: a quoted chapter word and number", parse_chapters('* "Chapter 3"\n* "Chapter 4" and extras'), [3, 4])
eq("ch: an italic chapter word and number", parse_chapters("* ''Chapitre 1''\n* ''Chapitre 2''"), [1, 2])
eq("ch: a bold number alone names nothing", parse_chapters("* '''EX01'''"), [])
eq("ch: extras numbered apart", parse_chapters('* EX 01 "Sample"\n* Ex 2 {{sample|x}}'), [])
eq("ch: a number inside the entry is not its number", parse_chapters('* Sample of 5 "Things"'), [])
# a decimal point is not the separator before a title: no whole number out of "103.5" or a date,
# and no later number of the entry is taken in its place
eq("ch: a decimal is not floored into a whole chapter", parse_chapters("* 103 The Sample\n** 103.5 Another"), [])
eq("ch: a date is not a chapter", parse_chapters("* Sample of 24.12.2029\n* Other, 2.5.2030"), [])
eq("ch: a date with a time is not a chapter", parse_chapters("* Sample 2035.03.06.AM05:05"), [])
eq("ch: a half entry is its half, not a number in its title", parse_chapters('* 31.5 {{Nihongo|"A"|x|Dai 1-wa}}'), [31.5])
eq("ch: a decimal entry does not hand over to a number in a note", parse_chapters("* 12.5 A Title (see Guide 2: B)"), [])
eq("ch: a decimal entry does not hand over to a year", parse_chapters("* Chapter 10.5 Title, out 2019-05-01"), [])
eq("ch: a dot before a title still separates", parse_chapters("* 3.Title\n* 4. Title\n* 5.\u2460 Title"), [3, 4, 5])
B3 = "'" * 3          # wiki bold
# ---- chapter lists: leftovers (2026-11-06) -----------------------------------------------------
# (b) an entry numbered apart from the chapters gives no number at all: its "1" is a chapter of another volume
eq("ch: a bonus beside real chapters gives no number", parse_chapters("* Chapter 5: A\n* Chapter 6: B\n* Bonus 1: X"), [5, 6])
eq("ch: the word may sit one word before the number", parse_chapters("* 12. A\n* Extra Scene 1. B\n* Special Chapter 2: C\n* Side Story 3 - D"), [12])
eq("ch: a list of extras only has no chapters", parse_chapters("* Side Story 1: A\n* Side Story 2: B\n* EX 03. C\n* Epilogue 4 - D"), [])
eq("ch: the same in French", parse_chapters("* Chapitre 3 : A\n* Chapitre bonus 1 : B\n* Épisode spécial 2 : C\n* Hors-série 4 : D\n* Omake 5 : E"), [3])
eq("ch: a year after such a word is no chapter either", parse_chapters("* 7. A\n* Summer Special 2029: B"), [7])
eq("ch: an apart word inside the TITLE of a numbered chapter changes nothing", parse_chapters("* 14. The Special 2: Return\n* Chapter 15: Bonus Stage 3"), [14, 15])
eq("ch: 'Vol' / 'Part' / 'Book' still give their number (some series number their chapters so)",
   parse_chapters('* Vol 2: "A"\n* Annex: "B"') + parse_chapters("* Part 3: A") + parse_chapters("* Book 4. A"), [2, 3, 4])
# (c) entries that are not '*' bullets: a line opening with ':' or '#', '<br>' between entries, a list template.
# Such an entry gives a number only at its head -- never one found deeper in it (a continuation line, a note).
eq("ch: lines opening with ':'", parse_chapters(":" + B3 + "Program 1:" + B3 + " ''A''\n:" + B3 + "Program 2:" + B3 + " ''B''\n:" + B3 + "Program 3:" + B3 + " ''C''"), [1, 2, 3])
eq("ch: a ':' line whose entry sits inside a template", parse_chapters(':{{Nihongo|Theme 1. "A"|x|y}}\n:{{Nihongo|Theme 2. "B"|x|y}}\n:{{Nihongo|EX 01. "C"|x|y}}'), [1, 2])
eq("ch: lines opening with '#'", parse_chapters('# Life.0\n# Life.1: "A"\n# Life.2: "B"\n#* A note'), [1, 2])
eq("ch: '#' entries that are a chapter word and number", parse_chapters(":Prologue\n#Chapter 1\n#Chapter 2\n#Chapter 3\n:Epilogue"), [1, 2, 3])
eq("ch: a ':' line under a bullet is no entry of its own number", parse_chapters("* Chapter 1: A\n: reprinted with pages 5: B\n* Chapter 2: C"), [1, 2])
eq("ch: a colon inside an entry is not a separator of entries", parse_chapters("* Chapter 4: Title: Subtitle 9: x"), [4])
eq("ch: '<br>' between entries of a cell without list markup", parse_chapters("Chapter 1: A<br />Chapter 2: B<br>Chapter 3: C<br/>Bonus: D"), [1, 2, 3])
eq("ch: '<br>' inside a bulleted entry stays inside it", parse_chapters("* 10. A<br/>(see page 2: x)\n* 11. B"), [10, 11])
eq("ch: a bare chapter word and number in a '<br>' cell", parse_chapters("Episode 1<br />Episode 2<br />Episode 3"), [1, 2, 3])
eq("ch: the text before a '#' list is its heading, not a chapter", parse_chapters("File 20\n#{{Nihongo|Prologue|x|y}}\n#{{Nihongo|Chapter 1 A|x|y}}"), [])
eq("ch: a heading before ':' entries", parse_chapters(";Volume 6\n:" + B3 + "Program 38:" + B3 + " ''A''\n:" + B3 + "Program 39:" + B3 + " ''B''"), [38, 39])
eq("ch: an entry under another word than the cell's first is numbered apart",
   parse_chapters("06. {{japonais|A|x|y}}<br />07. {{japonais|B|x|y}}<br />Parallel 1. {{japonais|C|x|y}}<br />Parallel 2. {{japonais|D|x|y}}"), [6, 7])
eq("ch: bullets keep their own rule for mixed words", parse_chapters("* 6. A\n* Sample 7. B"), [6, 7])
eq("ch: a bulleted-list template", parse_chapters("{{Bulleted list|\n| " + B3 + "quest 1:" + B3 + " {{Nihongo|A|x|y}}\n| " + B3 + "quest 2:" + B3 + " {{Nihongo|B|x|y}}\n| " + B3 + "quest 3:" + B3 + " C\n}}"), [1, 2, 3])
eq("ch: an unbulleted-list template with a range", parse_chapters("{{Unbulleted list|Chapters 12–15|Bonus}}"), [12, 13, 14, 15])
# implicit numbers: only where the source states where the count starts
eq("ch: 'Ordered list' is the numbered-list template", parse_chapters('{{Ordered list|start=4|{{Nihongo|"A"|x|y}}|{{Nihongo|"B"|x|y}}<br/>5.1. C|D}}'), [4, 5, 6])
eq("ch: the same inside a columns template", parse_chapters("{{columns-list|colwidth=30em|\n{{ordered list|start=0\n| A\n| B\n| C\n}}}}"), [0, 1, 2])
eq("ch: a list with its own marker is not counted", parse_chapters("{{Numbered list|start=118|A|B}}\n{{Ordered list|list_style_type='118.5. '|list_style_position=inside|C}}"), [118, 119])
eq("ch: an HTML ordered list with a start", parse_chapters('<ol start="8">\n<li>{{Nihongo|"A"|x|y}}\n<li>B\n<li>C\n</ol>'), [8, 9, 10])
eq("ch: an HTML list whose items name another chapter than their place is not counted",
   parse_chapters('File 22 <ol start="10">\n<li>{{Nihongo|Chapter 9 Truth 1 – A|x|y}}\n<li>{{Nihongo|Chapter 10 Truth 2 – B|x|y}}\n</ol>'), [])
eq("ch: HTML list items that state their numbers are entries", parse_chapters("<ol>\n<li>Chapter 4: A\n<li>Chapter 5: B\n</ol>"), [4, 5])
eq("ch: a '#' list whose first item sets its value", parse_chapters('#<li value="236">{{nihongo|"A"|x|y}}</li>\n#{{nihongo-s|"B"|x|y}}\n#C'), [236, 237, 238])
eq("ch: a '#' list with no stated start counts nothing", parse_chapters("# A\n# B\n# C"), [])
eq("ch: an HTML list with no start counts nothing", parse_chapters("<ol>\n<li>A\n<li>B\n</ol>"), [])
# small things between a number and its reading
eq("ch: a part of a chapter in brackets before the separator", parse_chapters('* Chapter 1: "A"\n* Chapter 2 (Part 1): "B"\n* 39 (Part 2). C\n* Omake: "D"'), [1, 2, 39])
eq("ch: other brackets after the number are not read past",
   [n for n in parse_chapters("* Chapter 3 (pages 5–40): A\n* Chapter 4 (2019): B") if n in (3, 4)], [])
eq("ch: a nowiki '#' before the number", parse_chapters('*<nowiki>#</nowiki>49 {{Nihongo|"A"|x|y}}\n*<nowiki>#</nowiki>50 {{Nihongo|"B"|x|y}}'), [49, 50])
eq("ch: a full-width colon", parse_chapters('*Round 1： "A"\n*Round 2："B"\n*Round 3: C'), [1, 2, 3])
eq("ch: a range written with two hyphens", parse_chapters("Chapters 93--99 and a bonus story, from the 2029-12-26 issue on"), list(range(93, 100)))
# the text is anyone's to edit: a cell made to stall the parser must not (2026-11-06; 800 x '<ol start=1 ' with
# no '>' took 0.65 s under an unbounded tag pattern, and the time grew with the cube of the repeat)
import time as _time
_hostile = {
    "an '<ol start' that never closes its tag, 20,000 times": "<ol start=1 " * 20000,
    "the same with the attribute far from the tag": ("<ol " + "x " * 150 + "start=1 ") * 2000,
    "an '<li' that never closes its tag, 20,000 times": "<li " * 20000,
    "a '#' list of '<li value' with no number, 20,000 times": "#<li value=\n" * 20000,
    "a long <ol start> list that is never closed": '<ol start="1">' + "<li>a " * 40000,
    "closing tags that never close, after an <ol start>": '<ol start="1">' + ("</ol" + " " * 50) * 4000,
    "nowiki and br tags that never close": ("<nowiki" + " " * 50) * 2000 + ("<br" + " " * 50) * 2000,
    "a '#' line of spaces only, 20,000 times": ("#" + " " * 30 + "\n") * 20000,
}
_t0 = _time.perf_counter()
_got = {k: len(parse_chapters(v)) for k, v in _hostile.items()}
_spent = _time.perf_counter() - _t0
eq("ch: hostile cells are read as nothing, and the one real list as its 40,000 items",
   _got, dict({k: 0 for k in _hostile}, **{"a long <ol start> list that is never closed": 40000}))
eq("ch: hostile cells parse in linear time (all eight under 5 s; they take milliseconds)", _spent < 5.0, True)
eq("ch: a start past four digits, or an attribute past 200 characters, is not a start",
   (parse_chapters('<ol start="12345"><li>A<li>B</ol>'), parse_chapters("<ol " + "x" * 201 + ' start="3"><li>A</ol>')), ([], []))
eq("ch: attributes around the start are still read", parse_chapters('<ol class="x" start="7" type="1">\n<li>A\n<li>B\n</ol>\n<ol start=9><li>C</ol>'), [7, 8, 9])
# ---- a number inside a title (2026-11-07): "X/1999", "365-Step", "Class 2-B", "(2–3)", a Japanese title ----
eq("ch: a number glued to a slash is a title's", parse_chapters('* {{nihongo|"Sample"|x|y}}\n* {{nihongo|"X/1999 - Sample"|x|y}}'), [])
eq("ch: a number hyphenated to a word is a title's", parse_chapters('* "365-Step March"\n* "Class 2-B, Sample"\n* {{nihongo|"1-Karat Gem"||1 Karatto}}\n* {{nihongo|"Sample"|x|6-toshi ni}}'), [])
eq("ch: deep inside an open quote", parse_chapters('* {{Nihongo|"The Sample of Desire (2–3)"|x|y}}\n* "Sample Story Part 4: A"'), [])
eq("ch: a later argument of a title template", parse_chapters('* {{Nihongo|"Act II: Sample (3)"|ACT. 2: サンプル (3)}} [Chapter 6]\n* {{japonais|Sample|サンプル 8歳|Sanpuru 8-sai}}'), [])
eq("ch: a label and its separator keep their number", parse_chapters("* 15-R : {{japonais||x|y}}\n* 16-R : A\n*MISSION-017: B\n* 18-A. C"), [15, 16, 17, 18])
eq("ch: a number at the head of a quote or a template is still the entry's",
   parse_chapters('* "Navigation 56: {{nihongo|Sample"|x|y}}\n* {{nihongo|57. A Bitter Gift|x|y}}\n* {{langue|en|Episode 58 : Sample}}\n* Sect.059 -The Sample-'), [56, 57, 58, 59])
# ---- shapes read only in a run (2026-11-07) ----------------------------------------------------
eq("ch: a quoted label and number, in a run", parse_chapters('* "Mission:14"\n* "Mission:15"\n* "Mission:16"\n* {{Nihongo|"Another"|x|y}}'), [14, 15, 16])
eq("ch: a label alone, two of them, or labels that do not follow, say nothing",
   parse_chapters('* "Mission:14"\n* "Access:3"\n* "Mission:20"') + parse_chapters("*Fragment 1 *Fragment 2 *Sect.001 -The Biter-"), [1])
eq("ch: a div around the cell is no part of its last entry", parse_chapters("<div> * Trick:1 * Trick:2 * Trick:3 </div>"), [1, 2, 3])
eq("ch: an ordinal and a word, in a run", parse_chapters('*24th day {{nihongo|"A"|x|y}}\n*25th day {{nihongo|"B"|x|y}}\n* 1st Edition: C'), [24, 25])
eq("ch: an ordinal before a chapter range is not the number", parse_chapters("* ''2nd Stage'': Chapters 9–11\n* ''3rd Stage'': Chapters 12–14"), [9, 10, 11, 12, 13, 14])
eq("ch: a zero-padded number and a title, in a run", parse_chapters("* 01 Sample and Other\n* 02 Junior High, Class 2-B\n* 03 King Time"), [1, 2, 3])
eq("ch: a bare number beside numbered entries, in a run", parse_chapters('* 24. {{nihongo|"A"|x|y}}\n* 25\n* 26\n* 27'), [24, 25, 26, 27])
eq("ch: years are no run; a lone bare number says nothing", parse_chapters("* 2012\n* 2013\n* 2014") + parse_chapters("* 25"), [])
eq("ch: a run under a word for things numbered apart says nothing", parse_chapters("* Vol 1\n* Vol 2\n* 1st Special: A\n* 2nd Special: B"), [])
_ch_rec = parse_volumes("{{Graphic novel list\n | VolumeNumber = 2\n | RelDate = January 5, 2020\n | ISBN = 978-4-06-384276-0\n | ChapterList =\n*Chapters 12–21\n*Bonus\n}}", "List of Test chapters", "en")[0]
eq("ch: a volume's list and range come from the whole range", (_ch_rec.get("chapters"), _ch_rec.get("chapter_range")), (list(range(12, 22)), [12, 21]))

# ---- one ISBN typed into both slots of a row (2026-12-07): the licensed edition's, and the first slot's day the
# ---- Japanese edition's -- in an article whose first slot is the Japanese edition's
_FR_ISBN, _JP_ISBN, _EN_ISBN = "9782505000013", "9784088800011", "9781421500010"
_JP_ROW = {"fr": "{{TomeBD|volume=98|langage_unique=non|sortie_1=4 juin 2018|isbn_1=%s|sortie_2=|isbn_2=}}" % _JP_ISBN,
           "en": "{{Graphic novel list\n | VolumeNumber = 98\n | OriginalRelDate = June 4, 2018\n | OriginalISBN = %s\n}}" % _JP_ISBN}

def _slots(row, lang="fr", japanese_rows=True):
    """The slots of one row. japanese_rows: another row of the article holds a Japanese ISBN in its first slot."""
    text = row + ("\n" + _JP_ROW[lang] if japanese_rows else "")
    m = parse_volumes(text, "Liste des chapitres de Test" if lang == "fr" else "List of Test chapters", lang)[0]["markets"]
    return {role: (e.get("market"), e.get("date"), e.get("isbn13")) for role, e in m.items()}

_FR_BOTH = "{{TomeBD|volume=19|langage_unique=non|sortie_1=5 janvier 2026|isbn_1=%s|sortie_2=5 février 2027|isbn_2=%s}}" % (_FR_ISBN, _FR_ISBN)
_EN_BOTH = ("{{Graphic novel list\n | VolumeNumber = 1\n | OriginalRelDate = March 4, 2019\n | OriginalISBN = %s\n"
            " | LicensedRelDate = March 2, 2021\n | LicensedISBN = %s\n}}" % (_EN_ISBN, _EN_ISBN))
eq("both slots hold the French ISBN, two days: the Japanese slot keeps its day, the French slot the ISBN",
   _slots(_FR_BOTH), {"original": ("JP", "2026-01-05", None), "licensed": ("FR", "2027-02-05", _FR_ISBN)})
eq("both slots hold the English ISBN, two days: the same in an English article",
   _slots(_EN_BOTH, "en"), {"original": ("JP", "2019-03-04", None), "licensed": ("EN", "2021-03-02", _EN_ISBN)})
eq("both slots hold the French ISBN, the first has no day: nothing is left of it",
   _slots("{{TomeBD|volume=15|langage_unique=non|sortie_1=|isbn_1=%s|sortie_2={{date|6|mars|2020}}|isbn_2=%s}}"
          % (_FR_ISBN, _FR_ISBN)),
   {"licensed": ("FR", "2020-03-06", _FR_ISBN)})
# review 2026-12-07: the chapters of one tankobon are typed one per row with the tankobon's ISBN and day in the
# licensed slot, and stage 4's omnibus collapse reads that repeated ISBN (below). Stage 6b holds the ISBN itself.
eq("both slots hold the Japanese ISBN, two days: left as it is",
   _slots("{{TomeBD|volume=2|langage_unique=non|sortie_1={{date|4|juin|2018}}|isbn_1=%s|sortie_2={{date|7|mars|2019}}|isbn_2=%s}}"
          % (_JP_ISBN, _JP_ISBN)),
   {"original": ("JP", "2018-06-04", _JP_ISBN), "licensed": ("FR", "2019-03-07", _JP_ISBN)})
eq("one edition typed twice (one day, one ISBN) is left as it is",
   _slots("{{Graphic novel list\n | VolumeNumber = 1\n | OriginalRelDate = May 4, 2020\n | OriginalISBN = %s\n"
          " | LicensedRelDate = May 4, 2020\n | LicensedISBN = %s\n}}" % (_EN_ISBN, _EN_ISBN), "en"),
   {"original": ("EN", "2020-05-04", _EN_ISBN), "licensed": ("EN", "2020-05-04", _EN_ISBN)})
eq("one day typed as a month and as a day is one edition typed twice: left as it is",
   _slots("{{TomeBD|volume=6|langage_unique=non|sortie_1=janvier 2020|isbn_1=%s|sortie_2=5 janvier 2020|isbn_2=%s}}"
          % (_FR_ISBN, _FR_ISBN)),
   {"original": ("FR", "2020-01", _FR_ISBN), "licensed": ("FR", "2020-01-05", _FR_ISBN)})
eq("... and so is a day beside its own month",
   _slots("{{TomeBD|volume=6|langage_unique=non|sortie_1=5 janvier 2020|isbn_1=%s|sortie_2=janvier 2020|isbn_2=%s}}"
          % (_FR_ISBN, _FR_ISBN)),
   {"original": ("FR", "2020-01-05", _FR_ISBN), "licensed": ("FR", "2020-01", _FR_ISBN)})
eq("the second slot has the ISBN and no day: whose day the first one is cannot be told, left as it is",
   _slots("{{TomeBD|volume=3|langage_unique=non|sortie_1=5 janvier 2026|isbn_1=%s|sortie_2=|isbn_2=%s}}"
          % (_FR_ISBN, _FR_ISBN)),
   {"original": ("FR", "2026-01-05", _FR_ISBN), "licensed": ("FR", None, _FR_ISBN)})
eq("a French original with its own ISBN in the first slot stays French",
   _slots("{{TomeBD|volume=4|langage_unique=non|sortie_1=5 janvier 2026|isbn_1=%s|sortie_2=|isbn_2=}}" % _FR_ISBN),
   {"original": ("FR", "2026-01-05", _FR_ISBN)})
eq("two different ISBNs of one market are two books: left as they are",
   _slots("{{TomeBD|volume=5|langage_unique=non|sortie_1=5 janvier 2026|isbn_1=%s|sortie_2=5 février 2027|isbn_2=9782505000020}}"
          % _FR_ISBN),
   {"original": ("FR", "2026-01-05", _FR_ISBN), "licensed": ("FR", "2027-02-05", "9782505000020")})
# review 2026-12-07: the first slot is the Japanese edition's by convention only. A French album, a Korean
# manhwa or an English original listed with the same template has its own first printing there -- no row of
# such an article holds a Japanese ISBN in the first slot
eq("no row of the article holds a Japanese ISBN first: a French album and its reprint are left as they are",
   _slots(_FR_BOTH, japanese_rows=False),
   {"original": ("FR", "2026-01-05", _FR_ISBN), "licensed": ("FR", "2027-02-05", _FR_ISBN)})
eq("no row of the article holds a Japanese ISBN first: an English original (a manhwa's English ISBN) is left as it is",
   _slots(_EN_BOTH, "en", japanese_rows=False),
   {"original": ("EN", "2019-03-04", _EN_ISBN), "licensed": ("EN", "2021-03-02", _EN_ISBN)})
eq("an ISBN of a third market in both slots is neither edition's: left as it is",
   _slots("{{Graphic novel list\n | VolumeNumber = 1\n | OriginalRelDate = March 4, 2019\n | OriginalISBN = %s\n"
          " | LicensedRelDate = March 2, 2021\n | LicensedISBN = %s\n}}" % (_FR_ISBN, _FR_ISBN), "en"),
   {"original": ("FR", "2019-03-04", _FR_ISBN), "licensed": ("EN", "2021-03-02", _FR_ISBN)})
_ten = parse_volumes("{{Graphic novel list\n | VolumeNumber = 1\n | OriginalRelDate = March 4, 2019\n | OriginalISBN = 1-4215-0001-9\n"
                     " | LicensedRelDate = March 2, 2021\n | LicensedISBN = 1-4215-0001-9\n}}\n" + _JP_ROW["en"],
                     "List of Test chapters", "en")[0]["markets"]
eq("a ten-digit ISBN goes with its thirteen-digit form: the Japanese slot keeps neither",
   (sorted(_ten["original"]), _ten["licensed"].get("isbn13"), _ten["licensed"].get("isbn10")),
   (["date", "date_precision", "market"], _EN_ISBN, "1421500019"))
# the chapters of one tankobon, one per row, each with the tankobon's Japanese ISBN in both slots and the licensed
# volume's day: one licensed volume (2026-12-07: dropping that ISBN from the licensed slot turned the three
# English volumes of such an article into fifteen)
_run = "\n".join("{{Graphic novel list\n | VolumeNumber = %d\n | OriginalRelDate = %s 8, 2016\n | OriginalISBN = %s\n"
                 " | LicensedRelDate = July 8, 2016\n | LicensedISBN = %s\n}}" % (n, month, _JP_ISBN, _JP_ISBN)
                 for n, month in ((1, "March"), (2, "April"), (3, "May")))
eq("chapter rows sharing the tankobon's Japanese ISBN and the licensed day still collapse into one licensed volume",
   [(r["markets"].get("licensed") or {}).get("contains")
    for r in collapse_licensed(parse_volumes(_run, "List of Test chapters", "en"))], [[1, 2, 3], None, None])

# ---- the French chapter lists reported 2026-12-16 (every title below is invented) ---------------
# the series name glued to the number: "Sample62. Lesson2-2"
eq("a name glued to the number is the list's label: the number after it is the chapter",
   parse_chapters("<div>\n* Sample62. Lesson2-2 : Bad End\n* Sample63. Lesson2-3 : Breakdown\n* Sample64. BACK\n"
                  "* Sample65. Les vacances<ref group=\"to\" name=\"ch65\"/>\n* Sample66. 25:00 gathering\n</div>"),
   [62, 63, 64, 65, 66])
eq("a glued label that is numbered apart still gives nothing",
   parse_chapters("* Bonus1. One\n* Bonus2. Two"), [])
eq("one glued entry alone is a title's word, as before",
   parse_chapters("* 7. One\n* Area51. Two\n* 8. Three"), [7, 8])
# numbers below zero and the fractions under chapter 1 are no chapters of the main count
eq("a minus before the number is no chapter (glued label)",
   parse_chapters("* Sample124. One\n* Sample125. Two\n* Sample-17. Prelude"), [124, 125])
eq("a minus before the number is no chapter (plain)",
   parse_chapters("* 124. \"One\"\n* 125. \"Two\"\n* -17. {{nihongo|\"Prelude\"|x|y}}"), [124, 125])
eq("a volume of minus chapters has no list", parse_chapters("* -108. \"Turn\"\n* -107. \"Turn 2\""), [])
eq("a list bullet typed as a dash and a space is no minus",
   parse_chapters("* - 12. One\n* - 13. Two"), [12, 13])
eq("0.8 is not chapter 0", parse_chapters("* 99. \"One\"\n* 100. \"Two\"\n* 0.8. \"a small error\""), [99, 100])
eq("chapter 0 and 0.5 stay", parse_chapters("* 0. \"One\"\n* 0.5. \"Two\"\n* 1. \"Three\""), [0, 0.5, 1])
# the French ordinal template
eq("an ordinal template with no text of its own, at the head of the entry",
   parse_chapters("<div>\n* '''{{17e}} Down.''' {{japonais|''Le combat''|x|Y}}\n"
                  "* '''{{18e}} Down.''' {{japonais|''Le receveur 80''|x 80|Y 80}}\n</div>"), [17, 18])
eq("an ordinal template inside a title does not replace the list",
   parse_chapters("* '''Chapitre 35''' : Promesse\n* '''Chapitre 36''' : La {{8e}} brigade ({{1re|partie}})\n"
                  "* '''Chapitre 37''' : La {{8e}} brigade ({{2e|partie}})"), [35, 36, 37])
# the review of 2026-12-17
eq("an ordinal that opens the title's own template is the head",
   parse_chapters("*{{japonais|''{{1er|r\u00e9cit}} : Un''|x|y}}<ref group=\"Note\">''Mag'', mai 1996.</ref>\n"
                  "*{{japonais|''{{2e|r\u00e9cit}} : Deux''|x|y}}<ref group=\"Note\">''Mag'', juin 1996.</ref>"), [1, 2])
eq("a year in a footnote is no chapter", parse_chapters("* Un<ref>''Mag'', mai 1996.</ref>\n* Deux<ref name=\"b\">juin 1997.</ref>"), [])
eq("a chapter cut in parts by its template",
   parse_chapters("* {{chap.|123}} : Un\n* {{chap.|124, partie 1}} : Deux\n* {{chap.|124, partie 2}} : Trois\n* {{chap.|125}} : Quatre"),
   [123, 124, 125])
eq("a part heading over plain chapters does not replace them",
   parse_chapters("{{1re}} partie : Wall\n* Chapitre 1 : a\n* Chapitre 2 : b\n* Chapitre 3 : c"), [1, 2, 3])
eq("a side story's few numbers far under the volume's own run are left out",
   parse_chapters("\n".join("* Le\u00e7on %d : Un" % n for n in range(87, 93)) + "\n* Sc\u00e8ne 1 : a\n* Sc\u00e8ne 2 : b\n* Sc\u00e8ne 3 : c"),
   [87, 88, 89, 90, 91, 92])
eq("... a volume that collects its chapters out of order keeps them",
   parse_chapters("\n".join("* %03d. \"One\"" % n for n in (55, 56, 58, 59, 61, 94, 95, 96, 97, 98, 99))),
   [55, 56, 58, 59, 61, 94, 95, 96, 97, 98, 99])
eq("... and a chapter 0 or a half chapter printed in a late volume stays",
   parse_chapters("\n".join("* %d. \"One\"" % n for n in range(198, 204)) + "\n* 0. \"side-A\"\n* 120.5. \"two\""),
   [0, 120.5, 198, 199, 200, 201, 202, 203])
eq("a glued SP whose title holds a number", parse_chapters("* SP1. Episode 17: x\n* 15. y\n* 16. z"), [15, 16])
eq("the ordinal that names the episode still does", parse_chapters("* {{5e|\u00e9pisode}} : Un\n* {{6e|\u00e9pisode}} : Deux"), [5, 6])
eq("a label, a hyphen and a number that counts up: the hyphen is a separator",
   parse_chapters("* Kill-1 : Un\n* Kill-2 : Deux 1\n* Kill-3 : Deux 2"), [1, 2, 3])
eq("... and one that counts down is a countdown below zero",
   parse_chapters("* Sample-108. Turn\n* Sample-107. Turn 2\n* Sample-106. Turn 3"), [])
eq("a glued SP is a special", parse_chapters("* SP1. One\n* 15. Two\n* 16. Three\n* SP2. Four"), [15, 16])
eq("ordinal parts that number the whole list are its chapters",
   parse_chapters("* {{1re|partie}} : {{japonais|Un|x|y}}\n* {{2e|partie}} : {{japonais|Deux|x|y}}"), [1, 2])
eq("... but not beside ordinal chapters",
   parse_chapters("{{2e}} partie : Wall\n* {{6e}} \u00e9pisode : Un\n* {{7e}} \u00e9pisode : Deux"), [6, 7])
eq("the French chapter template",
   parse_chapters("* {{chap.|46}} : {{Japonais|''Un''|x|y}}\n* {{chap.|47}} : {{Japonais|''Dragon {{5e|g\u00e9n\u00e9ration}}''|x|y}}"),
   [46, 47])
# notes and extras
eq("a note that names volumes gives no chapter",
   parse_chapters("Start of the arc {{nihongo|\"Dark\"|x|\"y\"}}. (volumes 4-7/chapters 15-26)\n* Act 14: {{nihongo|\"One\"|x|y}}\n"
                  "* Act 15: {{nihongo|\"Two\"|x|y}}"), [14, 15])
eq("an entry headed SPECIAL is numbered apart to its end",
   parse_chapters("* Chapitre 37 : Un\n* Chapitre 38 : Deux\n* SPECIAL : La course 1 : le spleen\n* SPECIAL : La course 2 : fin"),
   [37, 38])
eq("a number deep in an entry counts only when it goes on with the cell's own",
   parse_chapters("* Acte 22 : Un\n* Acte 23 : Deux\n* Le journal de Sample - Chapitre 1 : Attention"), [22, 23])
eq("... and stays when it does", parse_chapters("* Acte 22 : Un\n* Acte 23 : Deux\n* Le long retour, Acte 24 : Trois"),
   [22, 23, 24])

print()
if FAILS:
    print(f"{len(FAILS)} FAILED: {FAILS}")
    sys.exit(1)
print("all parser tests passed")
