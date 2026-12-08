"""Test the calibration rule's branches with synthetic claims.

The rule is the product's differentiator and, on real data so far, only its
'agree' paths have executed. Untested branches in the code that decides what
to trust is exactly the wrong place to have them.
"""
import os, sqlite3, sys, tempfile
from datetime import date
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from resolve import resolve, classify_dates, _compatible, apply_resolved_dates

CASES = [
    # (name, claim values by source, expected basis)
    ("identical",        {"wikipedia": "2020-04-21", "openbd": "2020-04-21"}, "agreed"),
    ("coarser openBD",   {"wikipedia": "2020-04-21", "openbd": "2020-04"},    "agreed_coarse"),
    ("7-day offset",     {"wikipedia": "2020-04-21", "publisher": "2020-04-14"}, "semantic_variance"),
    ("28-day offset",    {"wikipedia": "2020-04-21", "publisher": "2020-03-24"}, "semantic_variance"),
    ("42-day offset",    {"wikipedia": "2023-10-03", "publisher": "2023-08-22"}, "semantic_variance"),
    ("161-day (23wk)",   {"wikipedia": "2021-12-28", "publisher": "2021-07-20"}, "escalated"),
    # the corrections round: two sources' day dates a year or more apart, week-aligned, are an edition and its
    # reissue -- the earlier is the first printing (the value publisher precedence gave here anyway)
    ("826-day (118wk)",  {"wikipedia": "2018-01-30", "publisher": "2015-10-27"}, "first_printing"),
    # sub-week, non-week-multiple: near-agreement of unexplained cause.
    # 46% of French conflicts looked like this -- the week-multiple rule encodes
    # US Tuesday street dates and France has no equivalent weekly grid.
    ("4-day (sub-week)",  {"wikipedia": "2018-08-18", "publisher": "2018-08-14"}, "minor_variance"),
    ("10-day non-week",   {"wikipedia": "2020-04-21", "publisher": "2020-04-11"}, "conflict"),
    ("100-day non-week",  {"wikipedia": "2020-04-21", "publisher": "2020-01-12"}, "conflict"),
    ("single source",    {"wikipedia": "2020-04-21"},                          "single_source"),
]

VALUE_CASES = [
    # DNB ranks above Wikipedia, but its 008 year is the coarsest date there is: a
    # late-December release catalogued under the next year must not beat the day date.
    ("dnb year vs wikipedia day, years differ", {"dnb": "2020", "wikipedia": "2019-12-20"}, "2019-12-20"),
    ("dnb year agrees with wikipedia day",      {"dnb": "2019", "wikipedia": "2019-12-20"}, "2019-12-20"),
    ("dnb year alone",                          {"dnb": "2019"},                            "2019"),
    # the rule is DNB's alone: a Wikipedia year keeps precedence over Open Library
    ("wikipedia year vs openlibrary day",       {"wikipedia": "2005", "openlibrary": "2003-11-14"}, "2005"),
    # krcn-design §12: a bare LoC / BnF year never beats a finer date it disagrees with (DNB's rule)
    ("loc year vs openlibrary day, years differ", {"loc": "2021", "openlibrary": "2020-12-29"}, "2020-12-29"),
    ("bnf year vs openlibrary day, years differ", {"bnf": "2021", "openlibrary": "2020-12-29"}, "2020-12-29"),
]


def run():
    fails = 0
    db = sqlite3.connect(":memory:")
    db.executescript(open(os.path.join(os.path.dirname(HERE), "schema", "schema.sql")).read())
    for i, (name, claims, expect) in enumerate(CASES):
        vid = f"v_test{i:08d}"
        for src, val in claims.items():
            db.execute("""INSERT INTO claim(entity,entity_id,field,value,source,licence,retrieved_at)
                          VALUES('volume',?,'release_date',?,?,'open','2026-01-01')""",
                       (vid, val, src))
    db.commit()
    resolve(db)
    print(f"{'case':<20}{'expected':<20}{'got':<20}{'conf':>6}")
    print("-"*68)
    for i, (name, claims, expect) in enumerate(CASES):
        vid = f"v_test{i:08d}"
        r = db.execute("SELECT basis, confidence FROM resolution WHERE entity_id=?",
                       (vid,)).fetchone()
        got, conf = r if r else ("<none>", 0)
        ok = got == expect
        fails += not ok
        print(f"{name:<20}{expect:<20}{got:<20}{conf:>6.2f}  {'' if ok else '<-- FAIL'}")
    print("-"*68)
    # the VALUE that wins, where precedence and precision disagree
    for name, claims, want in VALUE_CASES:
        vid = "v_val" + name[:20]
        for src, val in claims.items():
            db.execute("""INSERT INTO claim(entity,entity_id,field,value,source,licence,retrieved_at)
                          VALUES('volume',?,'release_date',?,?,'open','2026-01-01')""", (vid, val, src))
    db.commit()
    resolve(db)
    for name, claims, want in VALUE_CASES:
        got = db.execute("SELECT value FROM resolution WHERE entity_id=?", ("v_val" + name[:20],)).fetchone()[0]
        ok = got == want
        fails += not ok
        print(f"{name:<40}{want:<14}{got:<14}  {'' if ok else '<-- FAIL'}")
    # a projected date never outranks a real one (the KR/CN lift, 2026-10-01): a volume created with a projected
    # month takes the resolved real date, even a bare year, with its precision and type 'published'
    PROJ = [("v_projyear", "2025-12", "month", "projected", {"openlibrary": "2025"}, ("2025", "year", "published")),
            ("v_projday", "2025-12", "month", "projected", {"openlibrary": "2025-11-04", "loc": "2025-11-04"},
             ("2025-11-04", "day", "published")),
            ("v_projalone", "2025-12", "month", "projected", {}, ("2025-12", "month", "projected")),
            ("v_pubkeeps", "2024-05", "month", "published", {"openlibrary": "2024"}, ("2024-05", "month", "published"))]
    db.execute("INSERT INTO work(id,primary_title,created_at,updated_at) VALUES('w_p','P','x','x')")
    db.execute("INSERT INTO release_line(id,work_id,medium,market,language,created_at,updated_at) "
               "VALUES('rl_p','w_p','novel','EN','en','x','x')")
    FUT = str(date.today().year + 1)
    PROJ += [("v_projfuture", FUT + "-03", "month", "projected", {"openlibrary": FUT}, (FUT + "-03", "month", "projected")),
             ("v_projwrongyr", "2025-12", "month", "projected", {"openlibrary": "2019"}, ("2025-12", "month", "projected")),
             ("v_projprev", "2025-12", "month", "projected", {"openlibrary": "2024-11"}, ("2024-11", "month", "published")),
             ("v_projtwo", "2025-12", "month", "projected", {"openlibrary": "2023-11"}, ("2025-12", "month", "projected"))]
    Y = date.today().year
    PROJ += [("v_yrlater", f"{Y + 1}-01", "month", "projected", {"openlibrary": str(Y)}, (f"{Y + 1}-01", "month", "projected")),
             ("v_yrpast", f"{Y}-01", "month", "projected", {"openlibrary": str(Y)}, (str(Y), "year", "published")),
             ("v_junkval", "2025-12", "month", "projected", {"openlibrary": "c.20"}, ("2025-12", "month", "projected")),
             ("v_junk199x", "2025-12", "month", "projected", {"openlibrary": "199x"}, ("2025-12", "month", "projected"))]
    for num, (vid, d, p, t, claims, _) in enumerate(PROJ, 1):
        db.execute("INSERT INTO volume(id,release_line_id,number,release_date,release_date_precision,release_date_type,"
                   "created_at,updated_at) VALUES(?,?,?,?,?,?,'x','x')", (vid, "rl_p", str(num), d, p, t))
        db.execute("""INSERT INTO claim(entity,entity_id,field,value,source,licence,retrieved_at)
                      VALUES('volume',?,'projected_date',?,'loc','open','2026-01-01')""", (vid, d))
        for src, val in claims.items():
            db.execute("""INSERT INTO claim(entity,entity_id,field,value,source,licence,retrieved_at)
                          VALUES('volume',?,'release_date',?,?,'open','2026-01-01')""", (vid, val, src))
    db.commit()
    resolve(db)
    for vid, _, _, _, _, want in PROJ:
        got = db.execute("SELECT release_date, release_date_precision, release_date_type FROM volume WHERE id=?",
                         (vid,)).fetchone()
        ok = got == want
        fails += not ok
        print(f"{'projected ' + vid:<40}{str(want):<40}{str(got):<40}  {'' if ok else '<-- FAIL'}")
    # 7b moves claim / resolution rows between volume ids after resolve ran: apply_resolved_dates converts again
    db.execute("INSERT INTO volume(id,release_line_id,number,release_date,release_date_precision,release_date_type,"
               "created_at,updated_at) VALUES('v_moved','rl_p','99','2025-12','month','projected','x','x')")
    db.execute("""INSERT INTO resolution(entity,entity_id,field,value,confidence,basis,n_agree,n_sources)
                  VALUES('volume','v_moved','release_date','2025-10',0.7,'single_source',1,1)""")
    got1 = apply_resolved_dates(db)
    got2 = apply_resolved_dates(db)
    row = db.execute("SELECT release_date, release_date_precision, release_date_type FROM volume WHERE id='v_moved'").fetchone()
    ok = (got1, got2, row) == (1, 0, ("2025-10", "month", "published"))
    fails += not ok
    print(f"{'moved resolution converts, idempotent':<40}{str((1, 0)):<40}{str((got1, got2, row)):<40}  {'' if ok else '<-- FAIL'}")
    n = len(CASES) + len(VALUE_CASES) + len(PROJ) + 1
    print(f"{n-fails}/{n} passed")
    return fails

# ---- the corrections round (2026-11-23): one claim per article, coarse months, write-back -------------------
ARTICLE_CASES = [
    # (name, field, [(source, via, value)], winning value)
    ("two articles agree, a third differs", "isbn13",
     [("wikipedia", "en", "9784065100912"), ("wikipedia", "fr", "9784065100912"), ("wikipedia", "de", "9784065104255")],
     "9784065100912"),
    ("1:1 between articles: the English article first", "isbn13",
     [("wikipedia", "fr", "9784065104255"), ("wikipedia", "en", "9784065100912")], "9784065100912"),
    ("1:1 between articles: the Japanese article before the French", "isbn13",
     [("wikipedia", "fr", "9784065104255"), ("wikipedia", "ja", "9784065100912")], "9784065100912"),
    ("the publisher page's ISBN beats the cell of the same row", "isbn13",
     [("wikipedia", "en", "9780316346122"), ("publisher", "en", "9780316346153")], "9780316346153"),
    ("two cells agreeing do not outvote a publisher page", "isbn13",
     [("wikipedia", "en", "9784065104255"), ("wikipedia", "fr", "9784065104255"), ("publisher", "en", "9784065100912")],
     "9784065100912"),
    ("a coarse month a year away outranks a lone day", "release_date",
     [("publisher", "en", "2016-06-06"), ("openbd", "", "2017-06")], "2017-06"),
    ("a coarse month four years away outranks a lone day", "release_date",
     [("wikipedia", "en", "2011-11-16"), ("openbd", "", "2007-11")], "2007-11"),
    ("an adjacent month: the day keeps winning", "release_date",
     [("wikipedia", "en", "2017-06-30"), ("openbd", "", "2017-07")], "2017-06-30"),
    ("the month agrees: the day wins as before", "release_date",
     [("wikipedia", "en", "2017-06-06"), ("openbd", "", "2017-06")], "2017-06-06"),
    ("two articles agree on a day against a third", "release_date",
     [("wikipedia", "en", "2010-11-18"), ("wikipedia", "fr", "2010-11-18"), ("wikipedia", "de", "2011-11-18")],
     "2010-11-18"),
    ("two days disagree, the month backs one", "release_date",
     [("wikipedia", "en", "2010-01-18"), ("wikipedia", "fr", "2011-01-18"), ("openbd", "", "2011-01")], "2011-01-18"),
    ("three claims agree on a day: a far reprint month does not outrank them", "release_date",
     [("wikipedia", "en", "1985-09-10"), ("wikipedia", "fr", "1985-09-10"), ("publisher", "en", "1985-09-10"), ("openbd", "", "1992-11")],
     "1985-09-10"),
    ("two articles agree on a day against openBD's adjacent month: the day stands (Black Butler vol 1)", "release_date",
     [("wikipedia", "en", "2007-02-27"), ("wikipedia", "fr", "2007-02-27"), ("openbd", "", "2007-03")], "2007-02-27"),
    ("two days each backed twice against a far month: precedence among the agreeing days", "release_date",
     [("wikipedia", "en", "2007-02-27"), ("wikipedia", "fr", "2007-02-27"), ("publisher", "en", "2007-05-01"), ("wikipedia", "de", "2007-05-01"), ("openbd", "", "2007-09")],
     "2007-05-01"),
    ("two days a reissue apart, week-aligned: the first printing", "release_date",
     [("wikipedia", "en", "2026-11-10"), ("openlibrary", "", "2020-02-11")], "2020-02-11"),
    ("a year typo is not week-aligned: precedence as before (Togari)", "release_date",
     [("wikipedia", "en", "2001-08-09"), ("publisher", "en", "2008-01-08"), ("openlibrary", "", "2007-11-13")], "2008-01-08"),
    ("the same source's two articles a reissue apart: not a first-printing call", "release_date",
     [("wikipedia", "en", "2026-11-10"), ("wikipedia", "fr", "2020-02-11")], "2026-11-10"),
    ("two days disagree, the month is next to one and far from the other: the near day", "release_date",
     [("wikipedia", "en", "2014-04-29"), ("wikipedia", "fr", "2014-09-29"), ("openbd", "", "2014-10")], "2014-09-29"),
    ("two days both next to the month: the article order as before", "release_date",
     [("wikipedia", "en", "2014-09-27"), ("wikipedia", "fr", "2014-09-29"), ("openbd", "", "2014-10")], "2014-09-27"),
]


def run_round():
    fails = 0
    db = sqlite3.connect(":memory:")
    db.executescript(open(os.path.join(os.path.dirname(HERE), "schema", "schema.sql")).read())
    db.execute("INSERT INTO work(id,primary_title,created_at,updated_at) VALUES('w_r','R','x','x')")
    db.execute("INSERT INTO release_line(id,work_id,medium,market,language,created_at,updated_at) "
               "VALUES('rl_r','w_r','manga','JP','ja','x','x')")
    for i, (name, field, claims, want) in enumerate(ARTICLE_CASES):
        vid = f"v_round{i:04d}"
        db.execute("INSERT INTO volume(id,release_line_id,number,created_at,updated_at) VALUES(?,?,?,'x','x')", (vid, "rl_r", str(i)))
        for src, via, val in claims:
            db.execute("""INSERT INTO claim(entity,entity_id,field,value,source,licence,retrieved_at,via)
                          VALUES('volume',?,?,?,?,'open','2026-01-01',?)""", (vid, field, val, src, via))
    # write-back: the row carries the first article's value until resolve writes the resolved one
    WB = [("v_wb_date", {"release_date": "2010-01-18", "release_date_precision": "day"},
           [("release_date", "wikipedia", "en", "2011-01-18"), ("release_date", "openbd", "", "2011-01")],
           ("2011-01-18", "day", None)),
          ("v_wb_isbn", {"isbn13": "9784065104255"},
           [("isbn13", "wikipedia", "en", "9784065104255"), ("isbn13", "publisher", "en", "9784065100912")],
           (None, None, "9784065100912")),
          ("v_wb_jan1", {}, [("release_date", "wikipedia", "en", "2015-01-01")], ("2015", "year", None)),
          ("v_wb_month", {}, [("release_date", "openbd", "", "2015-03")], ("2015-03", "month", None)),
          ("v_wb_badisbn", {"isbn13": "9784065104255"}, [("isbn13", "wikipedia", "en", "97812345")], (None, None, "9784065104255"))]
    for num, (vid, row, claims, _) in enumerate(WB, 100):
        cols = ",".join(["id", "release_line_id", "number", "created_at", "updated_at"] + list(row))
        db.execute(f"INSERT INTO volume({cols}) VALUES({','.join('?' * (5 + len(row)))})",
                   [vid, "rl_r", str(num), "x", "x"] + list(row.values()))
        for field, src, via, val in claims:
            db.execute("""INSERT INTO claim(entity,entity_id,field,value,source,licence,retrieved_at,via)
                          VALUES('volume',?,?,?,?,'open','2026-01-01',?)""", (vid, field, val, src, via))
    db.commit()
    resolve(db)
    for i, (name, field, claims, want) in enumerate(ARTICLE_CASES):
        got = db.execute("SELECT value FROM resolution WHERE entity_id=? AND field=?", (f"v_round{i:04d}", field)).fetchone()
        got = got[0] if got else "<none>"
        ok = got == want
        fails += not ok
        print(f"{name:<58}{want:<16}{got:<16}  {'' if ok else '<-- FAIL'}")
    got = db.execute("SELECT basis FROM resolution WHERE entity_id='v_round0005'").fetchone()[0]
    ok = got == "coarse_outranks"
    fails += not ok
    print(f"{'basis of the coarse-month rule':<58}{'coarse_outranks':<16}{got:<16}  {'' if ok else '<-- FAIL'}")
    for vid, _, _, want in WB:
        got = db.execute("SELECT release_date, release_date_precision, isbn13 FROM volume WHERE id=?", (vid,)).fetchone()
        ok = got == want
        fails += not ok
        print(f"{'write-back ' + vid:<58}{str(want):<30}{str(got):<30}  {'' if ok else '<-- FAIL'}")
    n = len(ARTICLE_CASES) + 1 + len(WB)
    print(f"{n-fails}/{n} passed (round)")
    return fails


# ---- a day next to the library month, against the line's own order (2026-12-07) ----------------------------
# line -> [(number, [(source, via, value)])]; the wanted (value, basis) of the volume under test
ORDER_CASES = [
    ("the near day precedes the volume before it, the set-aside day fits: the line's order decides",
     [("3", [("wikipedia", "en", "2003-07-10"), ("openbd", "", "2003-08")]),
      ("4", [("wikipedia", "en", "2004-02-10"), ("wikipedia", "fr", "2003-02-02"), ("openbd", "", "2003-03")]),
      ("5", [("wikipedia", "en", "2005-03-10"), ("openbd", "", "2005-04")])], "4", ("2004-02-10", "line_order")),
    ("the near day fits between its neighbours: it stands",
     [("11", [("wikipedia", "en", "2001-08-27"), ("openbd", "", "2001-09")]),
      ("12", [("wikipedia", "en", "2001-01-26"), ("wikipedia", "fr", "2002-01-26"), ("openbd", "", "2002-02")]),
      ("13", [("wikipedia", "en", "2002-06-27"), ("openbd", "", "2002-07")])], "12", ("2002-01-26", "adjacent_month")),
    ("both days are out of order: the day next to the month stands",
     [("3", [("wikipedia", "en", "2003-07-10")]),
      ("4", [("wikipedia", "en", "2001-02-10"), ("wikipedia", "fr", "2003-02-02"), ("openbd", "", "2003-03")]),
      ("5", [("wikipedia", "en", "2005-03-10")])], "4", ("2003-02-02", "adjacent_month")),
    ("no dated neighbour: nothing refutes the near day",
     [("4", [("wikipedia", "en", "2004-02-10"), ("wikipedia", "fr", "2003-02-02"), ("openbd", "", "2003-03")])],
     "4", ("2003-02-02", "adjacent_month")),
    ("a neighbour dated to the month only is passed over for the next day-dated one",
     [("2", [("wikipedia", "en", "2003-07-10")]),
      ("3", [("openbd", "", "2003-01")]),
      ("4", [("wikipedia", "en", "2004-02-10"), ("wikipedia", "fr", "2003-02-02"), ("openbd", "", "2003-03")]),
      ("5", [("wikipedia", "en", "2005-03-10")])], "4", ("2004-02-10", "line_order")),
    ("the set-aside day is later than the volume after it: the near day stands",
     [("3", [("wikipedia", "en", "2002-07-10")]),
      ("4", [("wikipedia", "en", "2004-02-10"), ("wikipedia", "fr", "2002-02-02"), ("openbd", "", "2002-03")]),
      ("5", [("wikipedia", "en", "2003-03-10")])], "4", ("2002-02-02", "adjacent_month")),
    ("a special between the numbered volumes is no neighbour",
     [("3", [("wikipedia", "en", "2003-07-10")]),
      ("3.5", [("wikipedia", "en", "2001-01-01")]),
      ("4", [("wikipedia", "en", "2004-02-10"), ("wikipedia", "fr", "2003-02-02"), ("openbd", "", "2003-03")])],
     "4", ("2004-02-10", "line_order")),
]


# ---- two articles give one volume different days: the line's own order between them (2026-12-07) -----------
# On the pipeline db that day 12 volumes had a pick the line refuted while another article's day fitted and nothing
# spoke against it, each read against the article it comes from (Touring After the Apocalypse ja 10, Yu-Gi-Oh! GX
# en 9, Ace of Diamond ja 11 ...); two more had the day of their own ISBN in a line that carries a later edition's
# days (Finder en 3, Ranma 1/2 en 5) and keep it -- the review's cases below.
_SWAPPED = [("1", [("wikipedia", "en", "2006-12-12"), ("wikipedia", "fr", "2006-04-12")]),
            ("2", [("wikipedia", "en", "2006-04-12"), ("wikipedia", "fr", "2006-12-12")]),
            ("3", [("wikipedia", "en", "2007-08-11")])]
_CROSSED = [("1", [("wikipedia", "en", "2020-08-01")]),
            ("2", [("wikipedia", "en", "2020-05-01"), ("wikipedia", "fr", "2020-09-15")]),
            ("3", [("wikipedia", "en", "2020-10-01"), ("wikipedia", "fr", "2020-08-20")]),
            ("4", [("wikipedia", "en", "2020-09-01")])]
ORDER_CASES += [
    ("the first article's day precedes the volume before it, the other article's fits: the line decides",
     [("9", [("wikipedia", "en", "2026-06-26")]),
      ("10", [("wikipedia", "en", "2026-01-27"), ("wikipedia", "fr", "2027-01-27")])], "10", ("2027-01-27", "line_order")),
    ("the first article's day fits: it stands",
     [("9", [("wikipedia", "en", "2026-06-26")]),
      ("10", [("wikipedia", "en", "2026-08-27"), ("wikipedia", "fr", "2027-01-27")])], "10", ("2026-08-27", "conflict")),
    ("both articles' days are out of order: precedence stands",
     [("9", [("wikipedia", "en", "2026-06-26")]),
      ("10", [("wikipedia", "en", "2026-01-27"), ("wikipedia", "fr", "2025-01-27")])], "10", ("2026-01-27", "conflict")),
    ("no dated neighbour: nothing refutes the first article",
     [("10", [("wikipedia", "en", "2026-01-27"), ("wikipedia", "fr", "2027-01-27")])], "10", ("2026-01-27", "conflict")),
    ("one article swapped two volumes' days: the first takes the other article's",
     _SWAPPED, "1", ("2006-04-12", "line_order")),
    ("one article swapped two volumes' days: so does the second",
     _SWAPPED, "2", ("2006-12-12", "line_order")),
    ("a day cited to the publisher is an article's row too: out of order, the article's own day fits",
     [("8", [("wikipedia", "en", "2012-01-03")]),
      ("9", [("publisher", "en", "2011-06-03"), ("wikipedia", "en", "2012-08-07")])], "9", ("2012-08-07", "line_order")),
    ("a day a library month backs is out of order and the other article's fits: the line decides",
     [("10", [("wikipedia", "en", "2008-04-17")]),
      ("11", [("publisher", "en", "2008-07-17"), ("wikipedia", "fr", "2017-05-03"), ("openbd", "", "2017-05")]),
      ("12", [("wikipedia", "en", "2008-09-17")])], "11", ("2008-07-17", "line_order")),
    ("an earlier 'first printing' is decades before the volume ahead of it: the day both others give fits",
     [("9", [("wikipedia", "en", "2018-05-09")]),
      ("10", [("wikipedia", "en", "1995-07-28"), ("publisher", "en", "2018-11-09"), ("wikipedia", "fr", "2018-11-09")]),
      ("11", [("wikipedia", "en", "2019-05-09")])], "10", ("2018-11-09", "line_order")),
    ("a library's day is not an article's: it does not replace the pick",
     [("9", [("wikipedia", "en", "2026-06-26")]),
      ("10", [("wikipedia", "en", "2026-01-27"), ("openlibrary", "", "2027-01-27")])], "10", ("2026-01-27", "conflict")),
    ("the same day as the volume after it fits (two volumes out together)",
     [("1", [("wikipedia", "en", "2009-07-29"), ("wikipedia", "fr", "2009-05-29")]),
      ("2", [("wikipedia", "en", "2009-05-29")])], "1", ("2009-05-29", "line_order")),
    ("a special is not put in order",
     [("9", [("wikipedia", "en", "2026-06-26")]),
      ("9.5", [("wikipedia", "en", "2026-01-27"), ("wikipedia", "fr", "2027-01-27")])], "9.5", ("2026-01-27", "conflict")),
    # 2 fits between 1 and the day 3 had, 3 between the day 2 had and 4 -- but not next to each other. Neither
    # moves: beside each of them the line has another pair out of order (3 and 4, 1 and 2), and is no witness
    ("two neighbours whose new days would be out of order with each other: the first keeps its pick",
     _CROSSED, "2", ("2020-05-01", "conflict")),
    ("two neighbours whose new days would be out of order with each other: so does the second",
     _CROSSED, "3", ("2020-10-01", "semantic_variance")),
]


# ---- review 2026-12-07: when the line's order is no witness, and what the rule may not overrule ---------------
_SWAPPED = [("1", [("wikipedia", "en", "2006-12-12"), ("wikipedia", "fr", "2006-04-12")]),
            ("2", [("wikipedia", "en", "2006-04-12"), ("wikipedia", "fr", "2006-12-12")]),
            ("3", [("wikipedia", "en", "2007-08-11")])]
_ASIDE = [("wikipedia", "fr", "2006-02-02"), ("openbd", "", "2006-03")]         # the day next to the library month
ORDER_CASES += [
    # Finder en 3, Ranma 1/2 (1993 English release) en 5: the neighbours carry a later edition's days, the pick is
    # the day of the volume's own ISBN -- and both lines have another pair out of order
    ("another pair of the line is out of order: its order is no witness, the pick stands",
     [("2", [("wikipedia", "en", "2017-08-08")]),
      ("3", [("wikipedia", "en", "2017-10-10"), ("openlibrary", "", "2007-04-03")]),
      ("4", [("wikipedia", "en", "2017-12-12")]),
      ("7", [("wikipedia", "en", "2019-04-09")]),
      ("8", [("wikipedia", "en", "2012-05-08")])], "3", ("2007-04-03", "first_printing")),
    ("a library's 'first printing' years before its neighbours, the line otherwise in order: the article's day fits",
     [("25", [("wikipedia", "en", "2011-06-07")]),
      ("26", [("wikipedia", "en", "2011-09-20"), ("openlibrary", "", "2005-07-05")]),
      ("27", [("wikipedia", "en", "2011-12-20")])], "26", ("2011-09-20", "line_order")),
    ("volume 0 came out after volume 1 (a prequel): it is not put in order",
     [("0", [("wikipedia", "en", "2018-03-02"), ("wikipedia", "fr", "2016-03-02")]),
      ("1", [("wikipedia", "en", "2017-01-10")]),
      ("2", [("wikipedia", "en", "2017-06-10")])], "0", ("2018-03-02", "conflict")),
    ("volume 0 is no neighbour: volume 1 is not put in order against it",
     [("0", [("wikipedia", "en", "2018-03-02")]),
      ("1", [("wikipedia", "en", "2017-01-10"), ("wikipedia", "fr", "2018-06-10")]),
      ("2", [("wikipedia", "en", "2018-09-10")])], "1", ("2017-01-10", "conflict")),
    ("the volume after it is dated January 1, a bare year typed as a day: a day later in that year is not after it",
     [("3", [("wikipedia", "en", "2011-06-07")]),
      ("4", [("wikipedia", "en", "2012-09-04"), ("wikipedia", "fr", "2011-12-21")]),
      ("5", [("wikipedia", "en", "2012-01-01")])], "4", ("2012-09-04", "conflict")),
    ("a day in the year before a January 1 neighbour is still before it",
     [("4", [("wikipedia", "en", "2013-01-01")]),
      ("5", [("wikipedia", "en", "2012-03-02"), ("wikipedia", "fr", "2013-03-05")]),
      ("6", [("wikipedia", "en", "2013-11-05")])], "5", ("2013-03-05", "line_order")),
    ("a January 1 elsewhere in the line, in the year of the volume before it, is not a pair out of order",
     [("1", [("wikipedia", "en", "2012-08-07")]),
      ("2", [("wikipedia", "en", "2012-01-01")]),
      ("5", [("wikipedia", "en", "2014-06-26")]),
      ("6", [("wikipedia", "en", "2014-01-27"), ("wikipedia", "fr", "2015-01-27")])], "6", ("2015-01-27", "line_order")),
    # Fujoshi Rumi ja 1 and 2: the English article has the two days in each other's place. Each is judged against
    # the line as it stood, so both move -- judged one after the other, the second would find the first already
    # on its own day and stay
    ("two volumes typed in each other's place: the first takes the other article's day",
     _SWAPPED, "1", ("2006-04-12", "line_order")),
    ("two volumes typed in each other's place: so does the second",
     _SWAPPED, "2", ("2006-12-12", "line_order")),
    ("two articles agree on the picked day: one other article's day does not overrule them",
     [("9", [("wikipedia", "en", "2010-03-10")]),
      ("10", [("wikipedia", "en", "2010-01-10"), ("wikipedia", "fr", "2010-01-10"), ("publisher", "en", "2010-08-10"),
              ("openbd", "", "2010-05")]),
      ("11", [("wikipedia", "en", "2010-12-10")])], "10", ("2010-01-10", "day_majority")),
    ("a draw, two claims on each day: the line's order settles it",
     [("9", [("wikipedia", "en", "2010-03-10")]),
      ("10", [("publisher", "en", "2010-01-10"), ("wikipedia", "en", "2010-01-10"), ("wikipedia", "fr", "2010-08-10"),
              ("wikipedia", "de", "2010-08-10"), ("openbd", "", "2010-05")]),
      ("11", [("wikipedia", "en", "2010-12-10")])], "10", ("2010-08-10", "line_order")),
    # what the review's mutants showed untested
    ("the pick and the first other article's day are both out of order, a third article's fits: that one",
     [("9", [("wikipedia", "en", "2018-05-09")]),
      ("10", [("publisher", "en", "2017-11-09"), ("wikipedia", "en", "2020-11-09"), ("wikipedia", "fr", "2018-11-09")]),
      ("11", [("wikipedia", "en", "2019-05-09")])], "10", ("2018-11-09", "line_order")),
    ("two other articles' days fit: the article order decides between them",
     [("10", [("wikipedia", "en", "2008-04-17")]),
      ("11", [("wikipedia", "en", "2017-05-03"), ("openbd", "", "2017-05"), ("wikipedia", "de", "2008-07-25"),
              ("wikipedia", "fr", "2008-07-20")]),
      ("12", [("wikipedia", "en", "2008-09-17")])], "11", ("2008-07-20", "line_order")),
    ("two other articles' days fit: a day cited to the publisher comes before an uncited one",
     [("10", [("wikipedia", "en", "2008-04-17")]),
      ("11", [("wikipedia", "en", "2017-05-03"), ("openbd", "", "2017-05"), ("publisher", "en", "2008-07-17"),
              ("wikipedia", "fr", "2008-07-20")]),
      ("12", [("wikipedia", "en", "2008-09-17")])], "11", ("2008-07-17", "line_order")),
    ("openBD's own day is a library's, not an article's: it does not replace the pick",
     [("9", [("wikipedia", "en", "2026-06-26")]),
      ("10", [("publisher", "en", "2026-01-27"), ("openbd", "", "2027-01-27")])], "10", ("2026-01-27", "conflict")),
    ("a pick that is a month is not put in order",
     [("3", [("wikipedia", "en", "2013-01-10")]),
      ("4", [("wikipedia", "en", "2013-06-10"), ("openbd", "", "2012-09")])], "4", ("2012-09", "coarse_outranks")),
    ("another article's month is no day: it does not replace the pick",
     [("9", [("wikipedia", "en", "2026-06-26")]),
      ("10", [("wikipedia", "en", "2026-01-27"), ("wikipedia", "fr", "2027-01")])], "10", ("2026-01-27", "conflict")),
    # the two rules run one after the other: the article rule reads the line as the library-month rule left it
    ("the volume before it was moved by the library-month rule: the other article's day fits the line as it is now",
     [("3", [("wikipedia", "en", "2003-07-10")]),
      ("4", [("wikipedia", "en", "2004-02-10")] + _ASIDE),
      ("5", [("wikipedia", "en", "2005-09-10"), ("wikipedia", "fr", "2004-11-10")]),
      ("6", [("wikipedia", "en", "2005-03-10")])], "5", ("2004-11-10", "line_order")),
]
# the library-month rule judges every volume against the line as it stood before the rule ran, whichever volume is
# read first: volumes 4 and 5 are read in that order, 9 and 10 the other way round (ids sort as text), and the two
# lines are the same shape
_TWO_ASIDE = lambda a, b: [(str(a - 1), [("wikipedia", "en", "2003-07-10")]),
                           (str(a), [("wikipedia", "en", "2004-02-10")] + _ASIDE),
                           (str(b), [("wikipedia", "en", "2006-08-10"), ("wikipedia", "fr", "2005-06-10"), ("openbd", "", "2005-07")]),
                           (str(b + 1), [("wikipedia", "en", "2007-03-10")])]
ORDER_CASES += [
    ("two neighbours both next to a library month, read low number first: the lower one", _TWO_ASIDE(4, 5), "4", ("2004-02-10", "line_order")),
    ("two neighbours both next to a library month, read low number first: the higher one", _TWO_ASIDE(4, 5), "5", ("2006-08-10", "line_order")),
    ("two neighbours both next to a library month, read high number first: the lower one", _TWO_ASIDE(9, 10), "9", ("2004-02-10", "line_order")),
    ("two neighbours both next to a library month, read high number first: the higher one", _TWO_ASIDE(9, 10), "10", ("2006-08-10", "line_order")),
]


def _order_db(vols):
    db = sqlite3.connect(":memory:")
    db.executescript(open(os.path.join(os.path.dirname(HERE), "schema", "schema.sql")).read())
    db.execute("INSERT INTO work(id,primary_title,created_at,updated_at) VALUES('w_o','O','x','x')")
    db.execute("INSERT INTO release_line(id,work_id,medium,market,language,created_at,updated_at) "
               "VALUES('rl_o','w_o','manga','JP','ja','x','x')")
    for num, claims in vols:
        db.execute("INSERT INTO volume(id,release_line_id,number,created_at,updated_at) VALUES(?,?,?,'x','x')",
                   ("v_o" + num, "rl_o", num))
        for src, via, val, *field in claims:
            db.execute("""INSERT INTO claim(entity,entity_id,field,value,source,licence,retrieved_at,via)
                          VALUES('volume',?,?,?,?,'open','2026-01-01',?)""",
                       ("v_o" + num, field[0] if field else "release_date", val, src, via))
    db.commit()
    return db


def run_order_bookkeeping():
    """What a move leaves behind: how many claims carry the new day, and the counts by rule."""
    db = _order_db([("9", [("wikipedia", "en", "2018-05-09")]),
                    ("10", [("wikipedia", "en", "1995-07-28"), ("publisher", "en", "2018-11-09"), ("wikipedia", "fr", "2018-11-09")]),
                    ("11", [("wikipedia", "en", "2019-05-09")])])
    stats = resolve(db)
    got = (db.execute("SELECT value, basis, n_agree FROM resolution WHERE entity_id='v_o10'").fetchone(),
           {k: v for k, v in stats.items() if v})
    want = (("2018-11-09", "line_order", 2), {"single_source": 2, "line_order": 1})
    print(f"{'a moved day: the claims that carry it are counted, and the rule it overruled no longer is':<90}"
          f"{'' if got == want else '<-- FAIL ' + str(got)}")
    return int(got != want)


def run_order_fields():
    """The line's order is the order of its release dates, and judges release dates only: another date field of a
    volume (an announced date) keeps the pick its own rule made, whatever the neighbours' release days are."""
    fails = 0
    P = "projected_date"
    for name, num, claims, before, after in (
            ("a day next to a library month in another date field: the line's release days do not move it", "4",
             [("wikipedia", "en", "2004-02-10", P), ("wikipedia", "fr", "2003-02-02", P), ("openbd", "", "2003-03", P)],
             ("3", "2003-07-10"), ("5", "2005-03-10")),
            ("two articles' days in another date field: the line's release days do not move the pick", "10",
             [("wikipedia", "en", "1995-07-28", P), ("publisher", "en", "2018-11-09", P), ("wikipedia", "fr", "2018-11-09", P)],
             ("9", "2018-05-09"), ("11", "2019-05-09"))):
        got = []
        for neighbours in ([], [before, after]):
            db = _order_db([(n, [("wikipedia", "en", d)]) for n, d in neighbours] + [(num, claims)])
            stats = resolve(db)
            got.append((db.execute("SELECT value, basis FROM resolution WHERE entity_id=? AND field=?", ("v_o" + num, P)).fetchone(),
                        stats.get("line_order", 0)))
        ok = got[0] == got[1] and got[1][1] == 0 and got[1][0] is not None
        fails += not ok
        print(f"{name:<110}{'' if ok else '<-- FAIL alone ' + str(got[0]) + ', among neighbours ' + str(got[1])}")
    return fails


def run_line_order():
    fails = 0
    for i, (name, vols, target, want) in enumerate(ORDER_CASES):
        db = sqlite3.connect(":memory:")
        db.executescript(open(os.path.join(os.path.dirname(HERE), "schema", "schema.sql")).read())
        db.execute("INSERT INTO work(id,primary_title,created_at,updated_at) VALUES('w_o','O','x','x')")
        db.execute("INSERT INTO release_line(id,work_id,medium,market,language,created_at,updated_at) "
                   "VALUES('rl_o','w_o','manga','JP','ja','x','x')")
        for num, claims in vols:
            db.execute("INSERT INTO volume(id,release_line_id,number,created_at,updated_at) VALUES(?,?,?,'x','x')",
                       ("v_o" + num, "rl_o", num))
            for src, via, val in claims:
                db.execute("""INSERT INTO claim(entity,entity_id,field,value,source,licence,retrieved_at,via)
                              VALUES('volume',?,'release_date',?,?,'open','2026-01-01',?)""", ("v_o" + num, val, src, via))
        db.commit()
        resolve(db)
        got = db.execute("SELECT value, basis FROM resolution WHERE entity_id=? AND field='release_date'", ("v_o" + target,)).fetchone()
        row = db.execute("SELECT release_date FROM volume WHERE id=?", ("v_o" + target,)).fetchone()[0]
        ok = got == want and row == want[0]
        fails += not ok
        print(f"{name:<90}{str(want):<34}{str(got):<34}  {'' if ok else '<-- FAIL (row ' + str(row) + ')'}")
    print(f"{len(ORDER_CASES)-fails}/{len(ORDER_CASES)} passed (line order)")
    return fails


# ---- an ISBN a witness refuted for the row (2026-12-08) ------------------------------------------------------
# tier1/bnf_witness.py and tier1/registry_witness.py record `isbn_refuted` ('<isbn>|<reason>') when a library's or
# the registry's record shows the ISBN to be another book's. The registry witness also records which OTHER ISBN the
# row's claims carry is the row's book by the registry (`isbn_confirmed`, '<isbn>[,<isbn>]'). Where the value
# precedence picks is the refuted one and a confirmed one is on the row, the confirmed one is resolved. In every
# other case nothing changes: the refuted ISBN stays and stage 6b holds it and says why.
# Measured on the first full build (2026-12-08): of 74 Japanese rows refuted, 12 carried another article's ISBN
# and ended with none (precedence took the refuted one, the hold emptied the row); the registry confirms all 12.
A, B, C = "9784000000019", "9784000000026", "9784000000033"
REFUTED_CASES = [
    # (name, [(source, via, value)], [(the refutation's source, the refuted ISBN)], [confirmed], resolved value,
    #  basis, the row's ISBN after the write-back)
    ("precedence picks the refuted ISBN and the witness confirmed another the row carries: that one is resolved",
     [("publisher", "en", A), ("wikipedia", "fr", B)], [("openbd", A)], [B], B, "witness_confirmed", B),
    ("... another is on the row but nothing is confirmed: the refuted ISBN stays, as it always did (6b holds it)",
     [("publisher", "en", A), ("wikipedia", "fr", B)], [("openbd", A)], [], A, "conflict", A),
    ("the refuted ISBN is all the row has: it stays",
     [("wikipedia", "en", A)], [("openbd", A)], [], A, "single_source", A),
    ("two articles carry the refuted ISBN and none another: it stays",
     [("wikipedia", "en", A), ("wikipedia", "fr", A)], [("openbd", A)], [], A, "agreed", A),
    ("cells typed with hyphens are the same ISBNs",
     [("wikipedia", "en", "978-4-00-000001-9"), ("wikipedia", "fr", "978-4-00-000002-6")], [("openbd", A)], [B],
     "978-4-00-000002-6", "witness_confirmed", B),
    ("of two other ISBNs only the confirmed one is taken, not the one article order would take next",
     [("publisher", "en", A), ("wikipedia", "en", C), ("wikipedia", "fr", B)], [("openbd", A)], [B], B, "witness_confirmed", B),
    ("two confirmed (two editions in one month): precedence among them as always, the English article first",
     [("publisher", "en", A), ("wikipedia", "fr", B), ("wikipedia", "en", C)], [("openbd", A)], [B, C], C, "witness_confirmed", C),
    ("the ISBN precedence picks is not the refuted one: nothing changes, the basis included",
     [("publisher", "en", B), ("wikipedia", "en", A)], [("openbd", A)], [B], B, "conflict", B),
    ("two articles outvote the refuted one: nothing changes (a majority, as on any row)",
     [("wikipedia", "en", A), ("wikipedia", "fr", B), ("wikipedia", "de", B)], [("openbd", A)], [B], B, "majority", B),
    ("a library's refutation, nothing confirmed (the French witness confirms nothing): the refuted ISBN stays",
     [("publisher", "fr", A), ("wikipedia", "en", B)], [("opentome", A)], [], A, "conflict", A),
    ("a confirmation on a row with no refutation decides nothing",
     [("publisher", "en", A), ("wikipedia", "fr", B)], [], [B], A, "conflict", A),
    ("a confirmed ISBN none of the row's claims carries decides nothing",
     [("publisher", "en", A), ("wikipedia", "fr", B)], [("openbd", A)], [C], A, "conflict", A),
]


def run_refuted():
    fails = 0
    db = sqlite3.connect(":memory:")
    db.executescript(open(os.path.join(os.path.dirname(HERE), "schema", "schema.sql")).read())
    db.execute("INSERT INTO work(id,primary_title,created_at,updated_at) VALUES('w_r','R','x','x')")
    db.execute("INSERT INTO release_line(id,work_id,medium,market,language,created_at,updated_at) "
               "VALUES('rl_r','w_r','manga','JP','ja','x','x')")
    def volume(vid, num, claims, refuted, confirmed):
        db.execute("INSERT INTO volume(id,release_line_id,number,isbn13,created_at,updated_at) VALUES(?,?,?,?,'x','x')",
                   (vid, "rl_r", str(num), A))
        for src, via, val in claims:
            db.execute("""INSERT INTO claim(entity,entity_id,field,value,source,licence,retrieved_at,via)
                          VALUES('volume',?,'isbn13',?,?,'open','2026-01-01',?)""", (vid, val, src, via))
        for src, isbn in refuted:
            db.execute("""INSERT INTO claim(entity,entity_id,field,value,source,licence,retrieved_at,via)
                          VALUES('volume',?,'isbn_refuted',?,?,'open','2026-01-01','')""", (vid, isbn + "|series:Other Thing", src))
        if confirmed:
            db.execute("""INSERT INTO claim(entity,entity_id,field,value,source,licence,retrieved_at,via)
                          VALUES('volume',?,'isbn_confirmed',?,'openbd','noncommercial','2026-01-01','')""", (vid, ",".join(confirmed)))
    for i, (name, claims, refuted, confirmed, want, basis, row) in enumerate(REFUTED_CASES):
        volume("v_ref%04d" % i, i, claims, refuted, confirmed)
    # a correction's ISBN is a person's: it stands even when it is the refuted one (sanity never holds it either)
    volume("v_ref_override", 100, [("publisher", "en", A), ("wikipedia", "fr", B)], [("openbd", A)], [B])
    db.execute("INSERT INTO override(entity,entity_id,field,value,reason,author,created_at) VALUES('volume','v_ref_override','isbn13',?,'x','x','x')", (A,))
    db.commit()
    resolve(db)
    for i, (name, claims, refuted, confirmed, want, basis, row) in enumerate(REFUTED_CASES):
        vid = "v_ref%04d" % i
        got = db.execute("SELECT value, basis FROM resolution WHERE entity_id=? AND field='isbn13'", (vid,)).fetchone()
        now = db.execute("SELECT isbn13 FROM volume WHERE id=?", (vid,)).fetchone()[0]
        ok = got == (want, basis) and now == row
        fails += not ok
        print(f"{name:<108}{want:<19}{str(got):<42}{now}  {'' if ok else '<-- FAIL'}")
    got = db.execute("SELECT value, basis FROM resolution WHERE entity_id='v_ref_override' AND field='isbn13'").fetchone()
    ok = got == (A, "manual_override")
    fails += not ok
    print(f"{'a correction stands, refuted or not':<108}{A:<19}{str(got):<42}  {'' if ok else '<-- FAIL'}")
    # what the confirmed resolution says about itself: how sure, how many claims carry it, and every claim it weighed
    got = db.execute("SELECT confidence, n_agree, n_sources, notes FROM resolution WHERE entity_id='v_ref0005' AND field='isbn13'").fetchone()
    want = (0.9, 1, 3, f"publisher@en={A} | wikipedia@en={C} | wikipedia@fr={B}")
    ok = got == want
    fails += not ok
    print(f"{'a confirmed resolution: confidence, claims carrying it, sources, and the claims it weighed':<108}{'':<19}{str(got):<42}  {'' if ok else '<-- FAIL want ' + str(want)}")
    # the refutation and the confirmation are claims themselves: resolving them must not disturb anything
    got = db.execute("SELECT COUNT(*) FROM resolution WHERE field IN ('isbn_refuted', 'isbn_confirmed')").fetchone()[0]
    ok = got == sum(bool(r) for _, _, r, _, _, _, _ in REFUTED_CASES) + sum(bool(c) for _, _, _, c, _, _, _ in REFUTED_CASES) + 2
    fails += not ok
    print(f"{'the two witness claims are resolved as plain single claims':<108}{'':<19}{str(got):<42}  {'' if ok else '<-- FAIL'}")
    n = len(REFUTED_CASES) + 3
    print(f"{n-fails}/{n} passed (refuted ISBNs)")
    return fails


if __name__ == "__main__":
    sys.exit(1 if (run() + run_round() + run_line_order() + run_order_bookkeeping() + run_order_fields() + run_refuted()) else 0)
