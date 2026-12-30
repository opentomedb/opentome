"""Contract tests for the exported Mangarr artifact.

Run automatically by tier0/rebuild_all.sh. Each rule encodes something the C#
consumer assumes and the first export violated silently while every unit test
on both sides stayed green (docs/cleanup-v2.md):

  * composition = ORIGINAL volume numbers this volume contains; a series is
    omnibus when some volume contains >1 of them -- or, since 2026-11-06, when
    the line says so itself and lists nothing (its name, or DNB's edition
    statement): those ids are listed in meta `omnibus_lines_named`
  * volume_count = rows a consumer can read (Mangarr creates Books 1..N)
  * release_date is day precision or NULL (never '2019' -> 1 January)
  * no wiki markup in names, aliases or publishers
  * no English/French series with zero data
"""
import collections, json, os, re, sqlite3, sys

FAILS = []


def rule(label, n, detail=""):
    ok = n == 0
    print(("  ok   " if ok else "  FAIL ") + f"{label}: {n:,}" + (f"  {detail}" if not ok else ""))
    if not ok:
        FAILS.append(label)


def line_volume_misses(db, entries):
    """corrections/lines.json line-volumes entries (`line` + `volumes`, no work; 2026-12-01): -> [(line, number)] of
    their volumes the artifact lacks under that line -- the correction's own or a source's volume of that number. An
    integer number is read from `volumes`, any other label from `volumes_special`."""
    out = []
    for e in entries:
        if not (isinstance(e, dict) and "line" in e and "volumes" in e and "work" not in e):
            continue
        line = str(e["line"]).strip()
        sid = db.execute("SELECT gcd_series_id FROM series WHERE tome_id=?", (line,)).fetchone()
        for v in e["volumes"]:
            num = str(v.get("number", "")).strip()
            num = str(int(num)) if re.fullmatch(r"[0-9]+", num) else num        # corrections.canon_number
            if sid is None:
                hit = None
            elif re.fullmatch(r"[0-9]+", num):
                hit = db.execute("SELECT 1 FROM volumes WHERE gcd_series_id=? AND volume_number=?",
                                 (sid[0], int(num))).fetchone()
            else:
                hit = db.execute("SELECT 1 FROM volumes_special WHERE gcd_series_id=? AND volume_label=?",
                                 (sid[0], num)).fetchone()
            if not hit:
                out.append((line, num))
    return out


def line_volume_value_misses(art, cat, vids):
    """The values a line-volumes entry wrote (its override rows in the catalogue -- a superseded volume has none) must
    ship: resolve, 6b and the export can each drop one silently. -> [(volume id, field, wanted, shipped)]."""
    col = {"isbn13": "isbn13", "page_count": "page_count", "title": "title", "release_date": "release_date_raw"}
    out = []
    for vid in sorted(vids):
        for field, want in cat.execute("SELECT field, value FROM override WHERE entity='volume' AND entity_id=? "
                                       "ORDER BY field", (vid,)).fetchall():
            if field not in col:
                continue
            row = art.execute("SELECT %s FROM volumes WHERE tome_id=?" % col[field], (vid,)).fetchone()
            got = None if row is None or row[0] in (None, "") else str(row[0])
            if got != str(want):
                out.append((vid, field, want, got))
    return out


def run_line_volume_values(artifact, catalogue):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tier2"))
    import corrections as CORR
    misses = line_volume_value_misses(sqlite3.connect(artifact), sqlite3.connect(catalogue), CORR.load_line_volume_ids())
    rule("line-volume correction values not shipped as written", len(misses), str(misses[:5]))


def orig_mismatches(db):
    """gcd_series_id of every line whose orig_series_id is a missing series, another work, a non-origin language
    or its own language, or another medium. A different medium passes only as a comic-family pair
    (to_mangarr.COMIC_FAMILY, export fixes E3: a manhwa line's Korean origin may be tagged 'manga') AND only when
    the origin market has no line of the licensed line's own medium; a novel never points at a comic line or back."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from to_mangarr import COMIC_FAMILY
    fam = ",".join("'%s'" % m for m in COMIC_FAMILY)
    return [r[0] for r in db.execute("""SELECT l.gcd_series_id FROM series l
        LEFT JOIN series o ON o.gcd_series_id=l.orig_series_id
        WHERE l.orig_series_id IS NOT NULL
        AND (o.gcd_series_id IS NULL OR o.tome_work_id<>l.tome_work_id
             OR (o.medium<>l.medium AND NOT (o.medium IN (%s) AND l.medium IN (%s)
                 AND NOT EXISTS (SELECT 1 FROM series x WHERE x.tome_work_id=l.tome_work_id
                                 AND x.country=o.country AND x.medium=l.medium)))
             OR o.language NOT IN ('ja','ko','zh','zh-TW','zh-HK') OR o.language=l.language)
        ORDER BY 1""" % (fam, fam))]


VALUE_SOURCE_LABELS = ("correction", "dnb", "bnf", "loc", "publisher", "openbd", "openlibrary", "wikipedia", "lnrelease", "mangarelease", "prh", "madb",
                       "derived")


def value_source_misses(db):
    """[(tome_id, column)] for every volume whose release_date_source / isbn13_source disagrees with its shipped
    value: a label exactly when the value is shipped, and only a named one (export/value_sources.py).
    (None, column) when the artifact lacks the column."""
    have = {r[1] for r in db.execute("PRAGMA table_info(volumes)")}
    cols = (("release_date_source", "COALESCE(NULLIF(TRIM(release_date_raw), ''), release_date, '')"),
            ("isbn13_source", "COALESCE(isbn13, '')"))
    out = [(None, c) for c, _ in cols if c not in have]
    if out:
        return out
    for col, val in cols:
        for tid, v, lab in db.execute("SELECT tome_id, TRIM(%s), %s FROM volumes" % (val, col)):
            if (lab is None) != (v == "") or (lab is not None and lab not in VALUE_SOURCE_LABELS):
                out.append((tid, col))
    return out


def kept_line_strays(db, kept):
    """Lines of a work corrections/excluded.json reduces to its kept lines ({work: [line]}) that still ship."""
    return sorted(t for w, keep in kept.items()
                  for (t,) in db.execute("SELECT tome_id FROM series WHERE tome_work_id=?", (w,)) if t not in keep)


def run(path):
    db = sqlite3.connect(path)
    g = lambda q: db.execute(q).fetchone()[0]

    misses = value_source_misses(db)
    rule("volumes whose date / ISBN source label disagrees with the shipped value (export/value_sources.py)",
         len(misses), str(misses[:5]))

    rule("meta.gcd_dump missing or not opentome-YYYY-MM-DD",
         0 if re.fullmatch(r"opentome-\d{4}-\d{2}-\d{2}",
                           g("SELECT COALESCE((SELECT value FROM meta WHERE key='gcd_dump'),'')")) else 1)

    # composition semantics
    rule("is_omnibus=0 series with a composition",
         g("""SELECT COUNT(DISTINCT s.gcd_series_id) FROM series s JOIN volumes v USING(gcd_series_id)
              WHERE s.is_omnibus=0 AND v.composition IS NOT NULL"""))
    # a flag without a list is allowed only for the lines the export names in meta omnibus_lines_named (flagged
    # by their own name / the catalogue's line format); the list holds exactly those lines and nothing else
    named = set(json.loads(g("SELECT COALESCE((SELECT value FROM meta WHERE key='omnibus_lines_named'),'[]')")))
    listless = {t for (t,) in db.execute("""SELECT s.tome_id FROM series s WHERE s.is_omnibus=1 AND NOT EXISTS
              (SELECT 1 FROM volumes v WHERE v.gcd_series_id=s.gcd_series_id
               AND v.composition IS NOT NULL AND LENGTH(v.composition)>3)""")}
    rule("is_omnibus=1 series with no multi-entry composition and no place in omnibus_lines_named", len(listless - named),
         sorted(listless - named)[:5])
    rule("omnibus_lines_named names a line that is absent, not flagged, or lists its volumes", len(named - listless),
         sorted(named - listless)[:5])
    bad_comp = 0
    for (c,) in db.execute("SELECT composition FROM volumes WHERE composition IS NOT NULL"):
        try:
            lst = __import__("json").loads(c)
            if not (isinstance(lst, list) and all(isinstance(x, int) for x in lst) and 1 <= len(lst) <= 12):
                bad_comp += 1
        except Exception:
            bad_comp += 1
    rule("composition not a short list of ints", bad_comp)
    rule("chapter lists leaked into composition (len > 12)",
         g("""SELECT COUNT(*) FROM volumes WHERE composition IS NOT NULL
              AND LENGTH(composition) - LENGTH(REPLACE(composition, ',', '')) >= 12"""))

    # counts
    rule("series.volume_count != rows in volumes",
         g("""SELECT COUNT(*) FROM series s WHERE s.volume_count <>
              (SELECT COUNT(*) FROM volumes v WHERE v.gcd_series_id=s.gcd_series_id)"""))
    rule("volumes with volume_number < 0", g("SELECT COUNT(*) FROM volumes WHERE volume_number < 0"))

    # dates
    rule("release_date not day precision (must be NULL or YYYY-MM-DD)",
         g("""SELECT COUNT(*) FROM volumes WHERE release_date IS NOT NULL
              AND (LENGTH(release_date)<>10 OR release_date_precision<>'day')"""))
    rule("Jan-1 release dates (year-only tell)",
         g("SELECT COUNT(*) FROM volumes WHERE release_date LIKE '%-01-01'"))

    # names / aliases
    rule("series names with wiki markup",
         g("""SELECT COUNT(*) FROM series WHERE name LIKE '%{{%' OR name LIKE '%[[%'
              OR name LIKE '%<%' OR name LIKE '%}}%'"""))
    rule("aliases with wiki markup",
         g("""SELECT COUNT(*) FROM series_alias WHERE alias LIKE '%{{%' OR alias LIKE '%[[%'
              OR alias LIKE '%<%'"""))
    rule("series_alias rows without a known kind",
         g("""SELECT COUNT(*) FROM series_alias WHERE kind IS NULL OR kind NOT IN
              ('line','official','alias','abbreviation','romanized','correction','search')"""))
    rule("empty series names", g("SELECT COUNT(*) FROM series WHERE TRIM(name)=''"))
    # Preferred Edition (2026-09-24): every line says its market; a local name is a clean title.
    rule("series without a country (the market code)",
         g("SELECT COUNT(*) FROM series WHERE country IS NULL OR TRIM(country)=''"))
    rule("local_name with markup or a list-article prefix",
         g("""SELECT COUNT(*) FROM series WHERE local_name LIKE '%{{%' OR local_name LIKE '%[[%'
              OR local_name LIKE 'Liste %' OR local_name LIKE 'Chronologie %' OR TRIM(local_name)=''"""))
    print("  info  local_name by language: %s" % ", ".join(
        "%s %s/%s" % (l, format(n, ","), format(t, ",")) for l, n, t in db.execute(
            "SELECT language, SUM(local_name IS NOT NULL), COUNT(*) FROM series GROUP BY 1 ORDER BY 3 DESC")))
    # a lone "<上>" / "<First>" is text, not markup -- flag exactly the exporter's drop
    # set (MARKUP_TITLE_RE in to_mangarr.py), never a bare '<'.
    rule("volume titles with wiki markup",
         g("""SELECT COUNT(*) FROM volumes WHERE title LIKE '%{{%' OR title LIKE '%}}%'
              OR title LIKE '%[[%' OR title LIKE '%]]%' OR title LIKE '%<ref%'
              OR title LIKE '%<br%' OR title LIKE '%<!--%' OR title LIKE '%<ruby%'
              OR title LIKE '%</%'"""))
    number_only = 0
    for (t,) in db.execute("SELECT title FROM volumes WHERE title IS NOT NULL"):
        if re.fullmatch(r"\s*(?:vol(?:ume)?\.?\s*|tome\s*|band\s*)?\d+\s*", t, re.I):
            number_only += 1
    rule("volume titles that only repeat the number", number_only)
    rule("publishers with markup",
         g("""SELECT COUNT(*) FROM series WHERE publisher LIKE '%<%' OR publisher LIKE '%{{%'
              OR publisher LIKE '%}}%' OR publisher LIKE '%[[%'"""))
    rule("authors with markup",
         g("""SELECT COUNT(*) FROM series WHERE author LIKE '%<%' OR author LIKE '%{{%'
              OR author LIKE '%}}%' OR author LIKE '%[[%'"""))

    # phantom lines: no date of ANY precision and no ISBN (release_date is
    # day-only; a month/year value lives in release_date_raw and is data)
    rule("en/fr/de series with no date (any precision) and no ISBN",
         g("""SELECT COUNT(*) FROM series s WHERE s.language IN ('en','fr','de')
              AND s.volume_count>0 AND NOT EXISTS (SELECT 1 FROM volumes v
              WHERE v.gcd_series_id=s.gcd_series_id
              AND (v.release_date_raw IS NOT NULL OR v.isbn13 IS NOT NULL))"""))
    rule("un-collapsed omnibus rows (consecutive, same ISBN, same date) in a non-ja series",
         g("""SELECT COUNT(*) FROM volumes a JOIN volumes b ON b.gcd_series_id=a.gcd_series_id
              AND b.isbn13=a.isbn13
              AND COALESCE(b.release_date_raw,'')=COALESCE(a.release_date_raw,'')
              AND b.volume_number=a.volume_number+1
              JOIN series s ON s.gcd_series_id=a.gcd_series_id
              WHERE s.language<>'ja' AND a.isbn13 IS NOT NULL"""))
    print("  info  same ISBN on rows with different dates / gaps (upstream, not merged): %s" % format(
        g("""SELECT COUNT(*) FROM (SELECT v.gcd_series_id, v.isbn13 FROM volumes v
             JOIN series s USING(gcd_series_id) WHERE s.language<>'ja' AND v.isbn13 IS NOT NULL
             GROUP BY 1,2 HAVING COUNT(*)>1)"""), ","))

    # corrections must actually land -- the whole point of keeping them as data
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "corrections", os.path.join(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__))), "tier2", "corrections.py"))
    corr = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(corr)

    missing_alias = 0
    for line_id, alias in corr.load_aliases():
        hit = db.execute("""SELECT 1 FROM series_alias a JOIN series s USING(gcd_series_id)
                            WHERE s.tome_id=? AND a.alias=? COLLATE NOCASE""",
                         (line_id, alias)).fetchone()
        missing_alias += not hit
    rule("alias corrections missing from the artifact", missing_alias)

    missing_value, checked_value = 0, 0
    for e in corr._read("volumes.json"):
        key, field, want = str(e["volume"]).strip(), e["field"], str(e["value"])
        if field not in ("release_date", "isbn13", "page_count", "title", "cover_url"):
            continue
        col = "release_date" if field == "release_date" else field
        row = db.execute(
            "SELECT %s FROM volumes WHERE tome_id=? OR isbn13=?" % col,
            (key, re.sub(r"[^0-9Xx]", "", key))).fetchone()
        if row is None:
            continue        # non-integer volume label -> volumes_special, not read here
        checked_value += 1
        if field == "cover_url" and want == corr.NO_COVER:
            missing_value += row[0] is not None
            continue
        missing_value += str(row[0]) != want
    rule("volume corrections not present in the artifact", missing_value,
         f"({checked_value} checked)")

    missing_line = 0
    for e in corr._read("lines.json"):
        if "volumes" not in e or "work" not in e:
            continue        # a medium / market override or a line-volumes entry -- checked below
        rid = corr._id("rl_", e["work"], e["medium"], e["market"].upper(), e["name"].strip())
        want = sum(1 for v in e["volumes"] if str(v.get("number", "")).strip().isdigit())
        row = db.execute("SELECT volume_count FROM series WHERE tome_id=?", (rid,)).fetchone()
        missing_line += (row is None or row[0] < want)
    rule("line corrections missing from the artifact", missing_line)
    lv_misses = line_volume_misses(db, corr._read("lines.json"))
    rule("line-volume corrections missing from the artifact", len(lv_misses), str(lv_misses[:5]))
    j_misses = join_misses(db, corr._read("lines.json"))
    rule("join corrections not applied (the joined line still ships)", len(j_misses), str(j_misses[:5]))

    missing_medium = 0
    for e in corr._read("lines.json"):
        if "volumes" in e or "medium" not in e or "line" not in e:     # not a link_work / new_work medium
            continue
        row = db.execute("SELECT medium FROM series WHERE tome_id=?", (e["line"],)).fetchone()
        missing_medium += (row is None or row[0] != e["medium"])
    rule("medium corrections not present in the artifact", missing_medium)

    missing_market = 0
    for e in corr._read("lines.json"):
        if "volumes" in e or "market" not in e or "line" not in e:
            continue
        row = db.execute("SELECT language FROM series WHERE tome_id=?", (e["line"],)).fetchone()
        want_lang = corr.MARKET_LANG.get(str(e["market"]).upper())
        missing_market += (row is None or row[0] != want_lang)
    rule("market corrections not present in the artifact", missing_market)

    missing_name = []           # a name override (2026-12-04) must reach the artifact as written: the export's
    for e in corr._read("lines.json"):     # display rules and rename guards run after it and could undo it unseen
        if "volumes" in e or "name" not in e or "line" not in e:
            continue
        row = db.execute("SELECT name FROM series WHERE tome_id=?", (e["line"],)).fetchone()
        if row is None or row[0] != e["name"].strip():
            missing_name.append((e["line"], row[0] if row else None))
    rule("name corrections not present in the artifact", len(missing_name), str(missing_name[:5]))

    missing_removal = 0
    for line_id, alias in corr.load_alias_removals():
        hit = db.execute("""SELECT 1 FROM series_alias a JOIN series s USING(gcd_series_id)
                            WHERE s.tome_id=? AND a.alias=?""", (line_id, alias)).fetchone()
        missing_removal += bool(hit)
    rule("removed aliases still present in the artifact", missing_removal)

    # the corrections round (2026-11-23): a pin on a line a merge retired names the survivor through id_redirect
    def pin_target(line_id):
        t = line_id
        for _ in range(8):
            if db.execute("SELECT 1 FROM series WHERE tome_id=?", (t,)).fetchone():
                return t
            nxt = db.execute("SELECT new_tome_id FROM id_redirect WHERE old_tome_id=?", (t,)).fetchone()
            if not nxt:
                return t
            t = nxt[0]
        return t

    wrong_pin = 0
    for line_id, aid in corr.load_anilist_pins():
        row = db.execute("SELECT anilist_id FROM series WHERE tome_id=?", (pin_target(line_id),)).fetchone()
        wrong_pin += (row is None or row[0] != aid)
    rule("anilist id pins not present in the artifact", wrong_pin)

    missing_excluded = 0
    for wid in corr.load_exclusions():
        hit = db.execute("SELECT 1 FROM series WHERE tome_work_id=?", (wid,)).fetchone()
        missing_excluded += bool(hit)
    rule("excluded works still present in the artifact", missing_excluded)
    strays = kept_line_strays(db, corr.load_kept_lines())
    rule("lines of a work excluded.json reduces to its kept lines still present in the artifact", len(strays),
         str(strays[:5]))

    # Open Library's "no cover" placeholder (id -1, a 404 on archive.org) must never ship as a
    # cover: tier1/covers.py drops it at the source (2026-09-24, 15 volumes).
    placeholder = db.execute("""SELECT COUNT(*) FROM volumes
                                WHERE cover_url LIKE '%covers.openlibrary.org/b/id/-%'
                                   OR cover_url LIKE '%covers.openlibrary.org/b/id/0-%'
                                   OR cover_url LIKE '%covers.openlibrary.org/b/id/0.%'""").fetchone()[0]
    rule("Open Library placeholder covers (id <= 0) in the artifact", placeholder)
    rule("Open Library covers still at a scaled -S/-M/-L size (the artifact carries the original upload, 2026-11-28)",
         g("SELECT COUNT(*) FROM volumes WHERE cover_url LIKE '%covers.openlibrary.org/b/%' AND cover_url GLOB '*-[SML].jpg'"))

    # status / covers (schema_version 2 additions)
    rule("licensed line 'completed' while behind its same-named original-market line",
         g("""SELECT COUNT(*) FROM series l JOIN series o
              ON o.tome_work_id=l.tome_work_id AND o.medium=l.medium AND o.name=l.name
              AND o.language IN ('ja','ko','zh') AND l.language NOT IN ('ja','ko','zh')
              WHERE l.status='completed' AND l.is_omnibus=0
              AND (SELECT MAX(volume_number) FROM volumes WHERE gcd_series_id=l.gcd_series_id)
                < (SELECT MAX(volume_number) FROM volumes WHERE gcd_series_id=o.gcd_series_id)"""))
    rule("parent_series_id pointing at a missing series",
         g("SELECT COUNT(*) FROM series c WHERE parent_series_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM series p WHERE p.gcd_series_id=c.parent_series_id)"))
    rule("parent_series_id pointing at a series of another work or market",
         g("""SELECT COUNT(*) FROM series c JOIN series p ON p.gcd_series_id=c.parent_series_id
              WHERE p.tome_work_id<>c.tome_work_id OR p.language<>c.language"""))
    print("  info  series with a parent (collection members): %s" % format(g("SELECT COUNT(*) FROM series WHERE parent_series_id IS NOT NULL"), ","))
    rule("series.status outside {completed, ongoing, stalled, NULL}",
         g("SELECT COUNT(*) FROM series WHERE status IS NOT NULL AND status NOT IN ('completed','ongoing','stalled')"))
    # stalled (export/line_status.py): >= 2 volumes behind its origin line and nothing dated in
    # the last 24 months. Both halves are re-checked here so the rule cannot drift from the gate.
    rule("stalled line without orig_series_id",
         g("SELECT COUNT(*) FROM series WHERE status='stalled' AND orig_series_id IS NULL"))
    rule("stalled line with a dated volume in the last 24 months",
         g("""SELECT COUNT(*) FROM series s WHERE s.status='stalled' AND EXISTS
              (SELECT 1 FROM volumes v WHERE v.gcd_series_id=s.gcd_series_id
               AND v.release_date_precision IN ('day','month')
               AND v.release_date_raw >= strftime('%Y-%m', 'now', '-24 months'))"""))
    rule("stalled line not at least two volumes behind its origin",
         g("""SELECT COUNT(*) FROM series l JOIN series o ON o.gcd_series_id=l.orig_series_id
              WHERE l.status='stalled'
              AND (SELECT COALESCE(MAX(volume_number),0) FROM volumes WHERE gcd_series_id=o.gcd_series_id)
                - (SELECT COALESCE(MAX(volume_number),0) FROM volumes WHERE gcd_series_id=l.gcd_series_id) < 2"""))
    bad = orig_mismatches(db)
    rule("orig_series_id pointing at a missing series, another work, or an origin-market mismatch", len(bad),
         str(bad[:5]))
    rule("cover_url without cover_source (or vice versa)",
         g("""SELECT COUNT(*) FROM volumes WHERE (cover_url IS NULL) <> (cover_source IS NULL)"""))
    rule("cover_url that is not http(s)",
         g("SELECT COUNT(*) FROM volumes WHERE cover_url IS NOT NULL AND cover_url NOT LIKE 'http%'"))
    # AniList ids (export/resolve_anilist.py, 2026-09-15): Mangarr binds by this id BEFORE any
    # title search, so the lines people actually add must carry one, and one AniList entry
    # can only be one work -- an id on two works is a wrong bind on at least one of them.
    # The allowance is 15 % (measured 13.1 % on opentome-2026-09-04; the residue is catalogue
    # naming -- Wikipedia list-article names, franchises AniList lists per part -- that no
    # exact-equality rule can reach, and a guess would be pinned by every future add).
    en3 = g("SELECT COUNT(*) FROM series WHERE language='en' AND volume_count>=3")
    en3_missing = g("SELECT COUNT(*) FROM series WHERE language='en' AND volume_count>=3 AND anilist_id IS NULL")
    rule("EN lines (volume_count >= 3) without anilist_id beyond the 15 % allowance",
         max(0, en3_missing - en3 * 15 // 100), f"({en3_missing:,} of {en3:,} unresolved)")
    # Report-only (ruled 2026-09-15): on opentome-2026-09-04 every shared id but one is the same
    # spin-off modelled twice in the catalogue (a parent-nested "(Before the Fall)" line AND the
    # article's own work) and the other is Dragon Ball / Dragon Ball Z -- two works, one AniList
    # entry. Both are catalogue shape, not a resolver fault; a genuinely wrong bind shows up here
    # too, so the pairs are printed for reading, never gated.
    shared = db.execute("""SELECT s.anilist_id, group_concat(s.name, ' | ') FROM series s
              WHERE s.language='en' AND s.anilist_id IN (SELECT anilist_id FROM series WHERE language='en'
              AND anilist_id IS NOT NULL GROUP BY anilist_id HAVING COUNT(DISTINCT tome_work_id)>1)
              GROUP BY 1 ORDER BY 1""").fetchall()
    print("  info  anilist_id shared by EN lines of different works: %d" % len(shared))
    for aid, names in shared:
        print("        %s: %s" % (aid, names))
    # Display-only fallback (export/resolve_anilist.py display(), 2026-09-24): a cover / synopsis
    # id for a line the rules left NULL. It must never look like a binding -- Mangarr pins
    # anilist_id, and a display id there would be a guess pinned by every future add.
    rule("display_anilist_id on a line that has an anilist_id, or on a non-EN line",
         g("""SELECT COUNT(*) FROM series WHERE display_anilist_id IS NOT NULL
              AND (anilist_id IS NOT NULL OR language<>'en')"""))
    rule("display_anilist_id and display_anilist_via not set together",
         g("SELECT COUNT(*) FROM series WHERE (display_anilist_id IS NULL) <> (display_anilist_via IS NULL)"))
    rule("display_anilist_via outside {parent, medium}",
         g("SELECT COUNT(*) FROM series WHERE display_anilist_via NOT IN ('parent','medium')"))
    rule("display_anilist_via 'medium' on a line that is not a novel / light_novel",
         g("""SELECT COUNT(*) FROM series WHERE display_anilist_via='medium'
              AND COALESCE(medium,'') NOT IN ('novel','light_novel')"""))
    # 'parent': the id is the anilist_id of a bound EN line of the SAME work whose name is the
    # line's name cut at its first ' (' / ': ' / ' - ' / ' / ' (key = letters and digits only)
    k = lambda s: "".join(c for c in (s or "").lower() if c.isalnum())
    bound = {}
    for wid, name, aid in db.execute("""SELECT tome_work_id, name, anilist_id FROM series
                                        WHERE language='en' AND anilist_id IS NOT NULL"""):
        bound.setdefault((wid, k(name)), set()).add(aid)
    bad_parent = 0
    for wid, name, did in db.execute("""SELECT tome_work_id, name, display_anilist_id FROM series
                                        WHERE display_anilist_via='parent'"""):
        s = " ".join(name.replace("–", "-").replace("—", "-").replace(" ", " ").split())
        m = re.search(r" \(|: | - | / ", s)
        bad_parent += not (m and bound.get((wid, k(s[:m.start()]))) == {did})   # unambiguous, too
    rule("'parent' display id that is not its same-work parent line's anilist_id", bad_parent)
    # The spread (export/resolve_anilist.py spread(), 2026-11-13): a non-English line's anilist_id is
    # its work's -- carried from an English line of the same work and family (by name or main line),
    # or, for a work with no English line of that family, the KR/CN lift's one id over the work's
    # bound main lines, or a pin. Anything else is a copy across works or families, which no rule
    # makes, so it is a wrong bind on that line.
    fam = lambda m: "novel" if m in ("novel", "light_novel") else "comic" if m in ("manga", "manhwa", "manhua", None) else m
    en_ids, main_ids, has_en = {}, {}, set()
    for wid, lang, med, main, aid in db.execute("SELECT tome_work_id, language, medium, is_main, anilist_id FROM series"):
        f = (wid, fam(med))
        if lang == "en":
            has_en.add(f)
            if aid is not None:
                en_ids.setdefault(f, set()).add(aid)
        if main and aid is not None:
            main_ids.setdefault(f, set()).add(aid)
    pinned = {pin_target(line): aid for line, aid in corr.load_anilist_pins() if aid is not None}
    not_works = []
    for tid, wid, lang, med, aid in db.execute("""SELECT tome_id, tome_work_id, language, medium, anilist_id FROM series
                                                 WHERE language<>'en' AND anilist_id IS NOT NULL"""):
        f = (wid, fam(med))
        if aid in en_ids.get(f, ()) or pinned.get(tid) == aid:
            continue
        if f not in has_en and main_ids.get(f) == {aid}:
            continue
        not_works.append(tid)
    rule("non-EN line whose anilist_id is not its work's", len(not_works), " ".join(not_works[:5]))
    print("  info  lines with anilist_id by language: " + (", ".join(
        "%s %s" % (lang or "?", format(n, ",")) for lang, n in db.execute(
            "SELECT language, COUNT(*) FROM series WHERE anilist_id IS NOT NULL GROUP BY 1 ORDER BY 2 DESC, 1")) or "none"))
    # The MyAnimeList id (export/resolve_anilist.py mal_ids(), 2026-11-28): AniList's idMal beside anilist_id --
    # never on a line without one, one value per AniList id, and present at all (the stage ran).
    if "mal_id" in _cols(db, "series"):
        with_al = g("SELECT COUNT(*) FROM series WHERE anilist_id IS NOT NULL")
        with_mal = g("SELECT COUNT(*) FROM series WHERE mal_id IS NOT NULL")
        rule("mal_id on a line without an anilist_id", g("SELECT COUNT(*) FROM series WHERE mal_id IS NOT NULL AND anilist_id IS NULL"))
        rule("anilist_id carrying two different mal_ids", g("""SELECT COUNT(*) FROM (SELECT anilist_id FROM series
                 WHERE anilist_id IS NOT NULL GROUP BY anilist_id HAVING COUNT(DISTINCT COALESCE(mal_id, -1)) > 1)"""))
        rule("mal_id empty on every line although anilist_id is set (the --mal-ids stage did not run)",
             1 if with_al and not with_mal else 0)
        print("  info  lines with mal_id: %s / %s with anilist_id (AniList ids with a MyAnimeList id: %s / %s)" % (
            format(with_mal, ","), format(with_al, ","),
            format(g("SELECT COUNT(DISTINCT anilist_id) FROM series WHERE mal_id IS NOT NULL"), ","),
            format(g("SELECT COUNT(DISTINCT anilist_id) FROM series WHERE anilist_id IS NOT NULL"), ",")))
    # The JP binding (export/resolve_anilist.py resolve_jp(), 2026-11-13): a Japanese main line of a family
    # with no English line, bound by native title -- the resolver's own binding, counted so the number is
    # read every build (a measure-gate floor can follow once it is known).
    jp_bound = {"comic": 0, "novel": 0}
    for wid, med in db.execute("""SELECT tome_work_id, medium FROM series
                                  WHERE language='ja' AND is_main=1 AND anilist_id IS NOT NULL"""):
        f = fam(med)
        if (wid, f) not in has_en and f in jp_bound:
            jp_bound[f] += 1
    print("  info  JP main lines bound with no English line in their family: %s (comic %s, novel %s)"
          % (format(sum(jp_bound.values()), ","), format(jp_bound["comic"], ","), format(jp_bound["novel"], ",")))
    print("  info  display-only AniList ids (not bindings): %s" % (", ".join(
        "%s via %s" % (format(n, ","), v) for v, n in db.execute(
            """SELECT display_anilist_via, COUNT(*) FROM series WHERE display_anilist_via IS NOT NULL
               GROUP BY 1 ORDER BY 1""")) or "none"))
    print("  info  EN lines with anilist_id: %s / %s (volume_count >= 3: %s / %s)" % (
        format(g("SELECT COUNT(*) FROM series WHERE language='en' AND anilist_id IS NOT NULL"), ","),
        format(g("SELECT COUNT(*) FROM series WHERE language='en'"), ","),
        format(en3 - en3_missing, ","), format(en3, ",")))
    print("  info  series with status: %s | volumes with an ISBN-keyed cover: %s | publishers set: %s" % (
        format(g("SELECT COUNT(*) FROM series WHERE status IS NOT NULL"), ","),
        format(g("SELECT COUNT(*) FROM volumes WHERE cover_url IS NOT NULL"), ","),
        format(g("SELECT COUNT(*) FROM series WHERE publisher IS NOT NULL"), ",")))
    # Nested-template residue from tier-0's regex unwrap can leave a bare '|' in a title;
    # counted, not gated, so the number is read before a publish (HANDOFF follow-up).
    print("  info  volume titles carrying a '|': %s" % format(g("SELECT COUNT(*) FROM volumes WHERE title LIKE '%|%'"), ","))
    print("  info  status by value (en): %s" % ", ".join(
        "%s %s" % (s or "NULL", format(n, ",")) for s, n in db.execute(
            "SELECT status, COUNT(*) FROM series WHERE language='en' GROUP BY 1 ORDER BY 2 DESC")))
    print("  info  volumes with a title: %s / %s | licensed lines with orig_series_id: %s / %s" % (
        format(g("SELECT COUNT(*) FROM volumes WHERE title IS NOT NULL"), ","),
        format(g("SELECT COUNT(*) FROM volumes"), ","),
        format(g("SELECT COUNT(*) FROM series WHERE orig_series_id IS NOT NULL"), ","),
        format(g("SELECT COUNT(*) FROM series WHERE language NOT IN ('ja','ko','zh','zh-TW','zh-HK')"), ",")))
    print("  info  series with an author: %s / %s" % (
        format(g("SELECT COUNT(*) FROM series WHERE author IS NOT NULL"), ","),
        format(g("SELECT COUNT(*) FROM series"), ",")))

    # ids
    rule("series without an id_map row",
         g("""SELECT COUNT(*) FROM series s WHERE NOT EXISTS
              (SELECT 1 FROM id_map m WHERE m.int_id=s.gcd_series_id)"""))
    rule("more than one main line per (work, language, medium)",
         g("""SELECT COUNT(*) FROM (SELECT tome_work_id, language, medium FROM series
              WHERE is_main=1 GROUP BY 1,2,3 HAVING COUNT(*)>1)"""))

    # Preferred Edition (2026-09-24): meta.markets must agree with a straight count of series.language
    mk = json.loads(g("SELECT COALESCE((SELECT value FROM meta WHERE key='markets'),'{}')"))
    rule("meta.markets disagrees with series.language counts",
         sum(1 for l, n in db.execute("SELECT language, COUNT(*) FROM series WHERE language IS NOT NULL GROUP BY 1")
             if mk.get(l) != n))

    # informational
    print("  info  series %s / volumes %s / aliases %s / omnibus lines %s / specials %s" % (
        format(g("SELECT COUNT(*) FROM series"), ","),
        format(g("SELECT COUNT(*) FROM volumes"), ","),
        format(g("SELECT COUNT(*) FROM series_alias"), ","),
        format(g("SELECT COUNT(*) FROM series WHERE is_omnibus=1"), ","),
        format(g("SELECT COUNT(*) FROM volumes_special"), ",")))
    amb = g("""SELECT COUNT(*) FROM (SELECT LOWER(alias) a FROM series_alias sa
               JOIN series s USING(gcd_series_id) WHERE s.language='en'
               GROUP BY a HAVING COUNT(DISTINCT gcd_series_id)>1)""")
    print(f"  info  en aliases shared by >1 en series: {amb:,}")
    return FAILS


DNB_FIELDS = ("isbn13", "release_date", "projected_date", "page_count", "volume_number", "line_name", "publisher")


MAX_RETIRED_DE_VOLUMES = 25
# Every market (2026-09-25, alias-fix). RETIRED = a carried id that no longer resolves to an id of
# its own kind: a volume redirected to a line, a line redirected with reason 'retired' (to its
# work's main line), anything with reason 'retired', or not resolving at all. A re-key or a merge
# moves ids without retiring them (alias-fix: 261 moved, 0 retired). A mass retirement is a lost
# source or a parser change -- stop and look. The lines and volumes of a work listed in THIS
# build's corrections/excluded.json (meta.excluded_works) are retired on purpose and do not
# count; a work that vanishes without being listed there counts (and fails the lost-ids rule).
MAX_RETIRED_VOLUMES = 100
MAX_RETIRED_LINES = 10
# Reviewed line retirements, {tome_id: reason}: not counted against MAX_RETIRED_LINES (each still has to resolve).
# 2026-12-01 (reviewed one by one on the German-stage trial against the 15:56Z artifact; each retires into its work's
# German main line): ten one-volume stubs a SERIAL record made (dnb_marc.is_parent: the series record shipped as an
# ISBN-less "volume 1"), and seven artbook / illustration-book lines named so only in 245$b (dnb_marc._extra_text),
# plus the KR/CN round's one (stage 3f).
RETIRED_LINES_OK = {
    **{t: "serial-record stub: an ISBN-less fake volume 1 of the series record (dnb_marc.is_parent, 2026-12-01)"
       for t in ("rl_a7dc82a07017", "rl_8cfe82a677f8", "rl_692e37f14025", "rl_bbf614809c5d", "rl_e2f1d68f5150",
                 "rl_5698b6adf9a7", "rl_2356e4501539", "rl_5ed3ebf7feef", "rl_713b4050e436", "rl_8c47e035c984")},
    **{t: "an artbook / illustration book named in 245$b, not a volume (dnb_marc._extra_text, 2026-12-01)"
       for t in ("rl_04b1375feabd", "rl_26a7c2e9e0ab", "rl_2d3d831b81ab", "rl_4ba58b39b3a8", "rl_8992d721af06",
                 "rl_b868f7983257", "rl_e78b00d859af")},
    "rl_78d988a4a143": "KR/CN round: an artbook named in 245$b, not a volume (dnb_marc._extra_text, 2026-12-01)",
}
# Moved (re-keyed or merged) carried ids of any kind. Generous -- this round moved 261 -- but a
# mass re-key (a title rule touching thousands of names) must not ship green because every id
# found a successor; the count is always printed.
MAX_MOVED_IDS = 500

NAME_FAMILY = {"manga": "comic", "manhwa": "comic", "manhua": "comic", "webtoon": "comic"}


def name_collisions(db, C):
    """Round C name rules (spec §5), on the exported names: one work never has two lines of one
    (language, medium) with the same lower(name); and two different works never share a
    (language, comic-or-medium family, lower(name)) unless the carry already shared it."""
    need = {"tome_work_id", "language", "medium", "name"}
    def pairs(d):
        have = {r[1] for r in d.execute("PRAGMA table_info(series)")}
        if not need <= have:
            return None
        return d.execute("SELECT tome_work_id, language, medium, lower(name) FROM series "
                         "WHERE name IS NOT NULL AND tome_work_id IS NOT NULL").fetchall()
    now, before = pairs(db), pairs(C)
    if now is None:
        print("  note  round C name rules skipped: this artifact's series lacks " + ", ".join(sorted(need)))
        return
    if before is None:
        print("  note  round C name rules skipped: the carry's series lacks " + ", ".join(sorted(need)))
        return
    # duplicates the carry already had (DNB German library lines, ...) are pre-existing: a note, not a failure;
    # a group fails only when it is new or its count grew above the carry's
    was = {k: n for k, n in collections.Counter(before).items() if n > 1}
    dup = [k for k, n in collections.Counter(now).items() if n > 1 and n > was.get(k, 1) and k not in NAME_DUP_OK]
    print("  note  within-work duplicate names the carry already had: %s groups" % format(len(was), ","))
    rule("lines of one work, language and medium sharing a name (new or grown)", len(dup), str(dup[:3]))
    def shared(rows):
        by = collections.defaultdict(set)
        for w, lang, med, nm in rows:
            by[(lang, NAME_FAMILY.get(med, med), nm)].add(w)
        return {k: v for k, v in by.items() if len(v) > 1}
    had = shared(before)
    new = [k for k, ws in shared(now).items() if not ws <= had.get(k, set())]
    rule("a name newly shared by two works (language, comic/medium family)", len(new), str(new[:3]))


def run_ids(path, carry):
    """IDs are a public contract: every work, line and volume id of the carried (last published)
    artifact, in every market -- and every id its own id_redirect already resolved -- is still
    present here or resolves through this artifact's id_redirect to one that is
    (tier0/carried_ids.py). A work in meta.excluded_works takes its lines and volumes with it,
    on purpose."""
    db = sqlite3.connect(path)
    C = sqlite3.connect(carry)
    cols = {r[1] for r in C.execute("PRAGMA table_info(series)")}
    work_col = "tome_work_id" if "tome_work_id" in cols else "NULL"
    try:
        lines = {t: (w, l) for t, w, l in C.execute("SELECT tome_id, %s, language FROM series" % work_col) if t}
        vols = {t: (s, lines.get(s, (None, None))[1]) for t, s in C.execute(
            "SELECT v.tome_id, s.tome_id FROM volumes v JOIN series s USING(gcd_series_id)") if t}
    except sqlite3.OperationalError:
        lines, vols = {}, {}
    works = {w for w, _ in lines.values() if w}
    old = list(lines) + list(vols) + sorted(works)
    # ids the carry already resolved through ITS id_redirect must keep resolving here: a
    # retired id resolves forever, not only in the build that retired it
    try:
        carried_red = dict(C.execute("SELECT old_tome_id, new_tome_id FROM id_redirect"))
    except sqlite3.OperationalError:
        carried_red = {}
    old += sorted(set(carried_red) - set(old))
    present = {r[0] for r in db.execute("SELECT tome_id FROM series UNION SELECT tome_id FROM volumes")}
    vol_now = {r[0] for r in db.execute("SELECT tome_id FROM volumes")}
    try:    # a merged work's redirect targets a work id (tier0/carried_ids.py)
        present |= {r[0] for r in db.execute("SELECT DISTINCT tome_work_id FROM series")}
    except sqlite3.OperationalError:
        pass
    try:
        red = dict(db.execute("SELECT old_tome_id, new_tome_id FROM id_redirect"))
    except sqlite3.OperationalError:
        red = {}
    try:
        excluded = set(json.loads(db.execute("SELECT value FROM meta WHERE key='excluded_works'").fetchone()[0]))
    except (sqlite3.OperationalError, TypeError, ValueError):
        excluded = set()
    work_of = {t: w for t, (w, _) in lines.items()}
    work_of.update({t: work_of.get(s) for t, (s, _) in vols.items()})
    work_of.update({t: work_of.get(n, n) for t, n in carried_red.items() if t not in work_of})
    exempt = {t for t in old if (work_of.get(t) or t) in excluded}
    # the lines a keep_lines entry of excluded.json took out of its work in this build (meta.excluded_removed_lines,
    # stage 5b's record): they, their volumes and the ids the carry redirected to them are retired on purpose.
    # Exactly those -- the work's kept line gone under a new name is lost like any other id without a redirect.
    try:
        removed = set(json.loads(db.execute("SELECT value FROM meta WHERE key='excluded_removed_lines'").fetchone()[0]))
    except (sqlite3.OperationalError, TypeError, ValueError):
        removed = set()
    line_of = {t: t for t in lines}
    line_of.update({t: s for t, (s, _) in vols.items()})
    line_of.update({t: line_of.get(n) for t, n in carried_red.items() if t not in line_of})
    exempt |= {t for t in old if line_of.get(t) in removed}
    lost = [t for t in old if t and t not in present and red.get(t) not in present and t not in exempt]
    rule("carried ids (every market: works, lines, volumes) neither present nor redirected", len(lost), str(lost[:5]))
    # A redirect keeps an id resolvable; it does not make losing the volume right. More than a
    # handful of carried German volumes gone in one build is a DNB outage, a clustering change or
    # a linker change -- stop and look before it ships (N1, 2026-09-24 re-review).
    # Gate semantics (2026-11-30): a carried volume whose ISBN this artifact exports under the volume id its
    # redirect names is the same book re-keyed -- moved, not lost (DNB's set re-cataloguing of 11-23..29 re-keyed
    # 33 in a week, each reviewed by hand before this rule replaced the reviewed list). A volume whose ISBN is
    # gone, or whose redirect lands on a line or on a volume of another ISBN, still counts; a mass re-key that
    # keeps every ISBN is MAX_MOVED_IDS' business.
    try:
        isbn_carried = dict(C.execute("SELECT tome_id, isbn13 FROM volumes WHERE tome_id IS NOT NULL"))
        isbn_now = dict(db.execute("SELECT tome_id, isbn13 FROM volumes WHERE tome_id IS NOT NULL"))
    except sqlite3.OperationalError:          # a fixture or artifact from before volumes.isbn13: no re-key exemption
        isbn_carried, isbn_now = {}, {}
    de = [t for t, (_, lang) in vols.items() if lang == "de"]
    gone = [t for t in de if t not in present
            and not (isbn_carried.get(t) and red.get(t) in isbn_now and isbn_now[red[t]] == isbn_carried[t])]
    rule("more than %d carried German volumes retired in one build" % MAX_RETIRED_DE_VOLUMES,
         0 if len(gone) <= MAX_RETIRED_DE_VOLUMES else len(gone), str(gone[:5]))
    try:
        reason = dict(db.execute("SELECT old_tome_id, reason FROM id_redirect"))
    except sqlite3.OperationalError:
        reason = {}
    retired = [t for t in vols if t not in present and t not in exempt
               and (red.get(t) not in vol_now or reason.get(t) == "retired")]
    rule("more than %d carried volumes retired in one build (every market)" % MAX_RETIRED_VOLUMES,
         0 if len(retired) <= MAX_RETIRED_VOLUMES else len(retired), str(retired[:5]))
    line_now = {r[0] for r in db.execute("SELECT tome_id FROM series")}
    retired_lines = [t for t in lines if t not in present and t not in exempt and t not in RETIRED_LINES_OK
                     and (red.get(t) not in line_now or reason.get(t) == "retired")]
    rule("more than %d carried lines retired in one build (every market)" % MAX_RETIRED_LINES,
         0 if len(retired_lines) <= MAX_RETIRED_LINES else len(retired_lines), str(retired_lines[:5]))
    # moved in THIS build: an id the carry had already redirected is not a new move (else the
    # cap would count every redirect ever written, and trip once history passed 500)
    moved_all = [t for t in old if t not in present and t not in exempt and t not in carried_red
                 and red.get(t) in present]
    # Round C (spec §5): a candidate line THIS artifact records as merged (meta.round_c_merges), and every
    # volume the carry held on it, moved on purpose and does not count toward the cap
    def meta_json(d, key):
        try:
            return json.loads(d.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()[0])
        except (sqlite3.OperationalError, TypeError, ValueError):
            return []
    rc_cands = {r[0] for r in meta_json(db, "round_c_merges") if r and red.get(r[0]) == r[1]}
    # the heading-cleaner fix (2026-12-01) ships corrected names under unchanged ids; no unbalanced name should ship
    def names(d):
        try:
            return [n for (n,) in d.execute("SELECT name FROM series WHERE name IS NOT NULL")]
        except sqlite3.OperationalError:
            return []
    odd = lambda ns: sum(1 for n in ns if n.count("(") != n.count(")"))
    print("  note  line names with unbalanced parentheses: %d (the carry: %d)" % (odd(names(db)), odd(names(C))))
    merged_ok = rc_cands | {v for v, (s, _) in vols.items() if s in rc_cands}
    moved_ids = [t for t in moved_all if t not in merged_ok]
    print("  moved: %s (round C merges: %s excluded)" % (format(len(moved_ids), ","),
                                                         format(len(moved_all) - len(moved_ids), ",")))
    rule("more than %d carried ids moved (re-keyed or merged) in one build" % MAX_MOVED_IDS,
         0 if len(moved_ids) <= MAX_MOVED_IDS else len(moved_ids), str(moved_ids[:5]))
    # A candidate the carry's round C record merged must not ship again under its own id, unless this
    # build's export listed it as a carry-conflict (a merge it refused, on purpose).
    conflicts = {r[0] for r in meta_json(db, "round_c_conflicts") if r}
    reshipped = [r[0] for r in meta_json(C, "round_c_merges") if r and r[0] in line_now
                 and r[0] not in conflicts]
    rule("round C merged line shipped again (carry meta.round_c_merges)", len(reshipped), str(reshipped[:5]))
    name_collisions(db, C)
    rule("id_redirect rows whose target is not in the artifact",
         sum(1 for t in red.values() if t not in present))
    # Integers are a contract too (Mangarr stores gcd_series_id): every carried integer is still a
    # series here, or an id_redirect.old_series_id that resolves it -- and one the carry already
    # resolved keeps resolving.
    def ints(d, q):
        try:
            return {r[0]: r[1] for r in d.execute(q) if r[0] is not None}
        except sqlite3.OperationalError:
            return {}
    carried_ints = ints(C, "SELECT gcd_series_id, tome_id FROM series")
    carried_ints.update({i: t for i, t in ints(C, "SELECT old_series_id, old_tome_id FROM id_redirect").items()
                         if i not in carried_ints})
    have_ints = set(ints(db, "SELECT gcd_series_id, tome_id FROM series")) | \
        set(ints(db, "SELECT old_series_id, old_tome_id FROM id_redirect"))
    lost_ints = [i for i, t in carried_ints.items() if i not in have_ints and t not in exempt]
    rule("carried series integers neither a series nor an id_redirect.old_series_id", len(lost_ints),
         str(lost_ints[:5]))
    # A duplicate line 4c merged (the carry's meta.merged_lines) must stay merged: if a later
    # build stops re-applying the record, the duplicate ships again under its own id and no
    # carried id is lost -- nothing else would notice.
    try:
        merged_dups = [d for d, _ in json.loads(C.execute(
            "SELECT value FROM meta WHERE key='merged_lines'").fetchone()[0])]
    except (sqlite3.OperationalError, TypeError, ValueError):
        merged_dups = []
    back = [d for d in merged_dups if d in present]
    rule("duplicate lines merged in an earlier build (carry meta.merged_lines) shipping again", len(back), str(back[:5]))
    moved = [t for t in old if t not in present and t not in exempt]
    print("  info  carried ids: %s works / %s lines / %s volumes / %s already redirected; not present here: %s "
          "(redirected %s, moved %s of %s allowed, retired lines %s / volumes %s, excluded works' ids %s)" % (
              format(len(works), ","), format(len(lines), ","), format(len(vols), ","), format(len(carried_red), ","),
              format(len(moved) + len([t for t in exempt if t not in present]), ","),
              format(sum(1 for t in moved if red.get(t) in present), ","), format(len(moved_ids), ","),
              format(MAX_MOVED_IDS, ","), format(len(retired_lines), ","), format(len(retired), ","),
              format(sum(1 for t in exempt if t not in present), ",")))
    de_ids = [t for t, (_, lang) in lines.items() if lang == "de"] + de
    print("  info  carried German ids: %s, redirected: %s" % (
        format(len(de_ids), ","), format(sum(1 for t in de_ids if t in red), ",")))


# a projected volume that also has a release_date claim: projected outranked a real date. A claim dated after today
# (at its own precision) is a plan too -- Open Library imports retailer pre-order dates -- and does not count; a bare
# year of THIS year counts only once the volume's planned month is past (F5 / F6, 2026-10-01; tier2/resolve.py dated_by_now)
PROJECTED_OUTRANKED = """SELECT COUNT(*) FROM volume v WHERE v.release_date_type='projected' AND EXISTS
    (SELECT 1 FROM claim x WHERE x.entity='volume' AND x.entity_id=v.id AND x.field='release_date'
     AND CASE WHEN LENGTH(x.value) = 4
              THEN x.value < STRFTIME('%Y', 'now') OR (x.value = STRFTIME('%Y', 'now') AND v.release_date <= STRFTIME('%Y-%m', 'now'))
              ELSE x.value <= SUBSTR(DATE('now'), 1, LENGTH(x.value)) END)"""


def run_dnb(path, catalogue):
    """The German (DNB) rules, docs/dnb-design.md "Gates". Most need the pipeline catalogue:
    the artifact carries no per-claim provenance."""
    db = sqlite3.connect(path)
    cat = sqlite3.connect(catalogue)
    g = lambda q, *a: db.execute(q, a).fetchone()[0]
    c = lambda q, *a: cat.execute(q, a).fetchone()[0]
    fx = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")

    # ids are a public contract: the German Wikipedia lines that predate DNB stay present
    pre = [l["tome_id"] for l in json.load(open(os.path.join(fx, "de_lines_pre_dnb.json"), encoding="utf8"))["lines"]]
    have = {r[0] for r in db.execute("SELECT tome_id FROM series WHERE language='de'")}
    rule("pre-DNB German line ids missing from the artifact", sum(1 for t in pre if t not in have),
         str([t for t in pre if t not in have][:5]))
    lost = []
    for l in json.load(open(os.path.join(fx, "de_lines_pre_dnb.json"), encoding="utf8"))["lines"]:
        row = db.execute("SELECT gcd_series_id, is_main FROM series WHERE tome_id=?", (l["tome_id"],)).fetchone()
        if row is None:
            continue
        isbns = {r[0] for r in db.execute("SELECT isbn13 FROM volumes WHERE gcd_series_id=?", (row[0],))}
        if row[1] != l.get("is_main", row[1]) or set(l.get("isbns", [])) - isbns:
            lost.append(l["name"])
    rule("pre-DNB German lines that lost is_main or one of their ISBNs (a DNB line took over)", len(lost), str(lost))

    # DNB delivers NFD; everything German that ships must be NFC (review 2026-09-24)
    import unicodedata
    non_nfc = sum(1 for (t,) in db.execute("""SELECT name FROM series WHERE language='de' UNION ALL
                      SELECT publisher FROM series WHERE language='de' AND publisher IS NOT NULL UNION ALL
                      SELECT a.alias FROM series_alias a JOIN series s USING(gcd_series_id) WHERE s.language='de'""")
                  if t != unicodedata.normalize("NFC", t))
    rule("non-NFC strings in German series names, publishers or aliases", non_nfc)

    # provenance: CC0, a d-nb.info record url, bibliographic fields only (no cover, no blurb)
    rule("dnb claims not licensed cc0", c("SELECT COUNT(*) FROM claim WHERE source='dnb' AND licence<>'cc0'"))
    rule("dnb claims without a https://d-nb.info/ source_url",
         c("SELECT COUNT(*) FROM claim WHERE source='dnb' AND COALESCE(source_url,'') NOT LIKE 'https://d-nb.info/%'"))
    rule("dnb claims outside the bibliographic fields (covers / blurbs are not CC0)",
         c("SELECT COUNT(*) FROM claim WHERE source='dnb' AND field NOT IN (%s)" % ",".join("?" * len(DNB_FIELDS)),
           *DNB_FIELDS))

    # dates: published = the 008 year; projected = a 263 month that never outranks a real date
    rule("dnb release_date claims that are not year precision",
         c("SELECT COUNT(*) FROM claim WHERE source='dnb' AND field='release_date' AND value NOT GLOB '[12][0-9][0-9][0-9]'"))
    rule("dnb projected_date claims that are not month precision",
         c("SELECT COUNT(*) FROM claim WHERE source='dnb' AND field='projected_date' "
           "AND value NOT GLOB '[12][0-9][0-9][0-9]-[01][0-9]'"))
    rule("projected volumes that also have a release_date claim (projected outranked a real date)",
         c(PROJECTED_OUTRANKED))
    rule("projected dates more than 12 months past (a plan that never arrived is dropped)",
         c("""SELECT COUNT(*) FROM volume WHERE release_date_type='projected'
              AND release_date < strftime('%Y-%m', 'now', '-12 months')"""))
    rule("projected volumes not month precision (catalogue)",
         c("""SELECT COUNT(*) FROM volume WHERE release_date_type='projected'
              AND (release_date_precision<>'month' OR LENGTH(release_date)<>7)"""))
    rule("projected volumes not month precision (artifact)",
         g("""SELECT COUNT(*) FROM volumes WHERE release_date_type='projected'
              AND (release_date_precision<>'month' OR LENGTH(release_date_raw)<>7 OR release_date IS NOT NULL)"""))
    rule("release_date_type set on an undated volume, or missing on a dated one",
         g("SELECT COUNT(*) FROM volumes WHERE (release_date_type IS NULL) <> (release_date_raw IS NULL)"))
    year = __import__("datetime").date.today().year
    rule("a volume from a future-year announcement-only record (held back by design)",
         c("SELECT COUNT(*) FROM dnb_member WHERE fate='held_future' AND volume_id IS NOT NULL")
         + c("""SELECT COUNT(*) FROM claim WHERE source='dnb' AND field='projected_date'
                AND CAST(SUBSTR(value,1,4) AS INTEGER) > ?""", year))
    # A German Wikipedia table that lists one ISBN on two rows (Gothic Sports 1 and 2) is an
    # upstream error the audit already reports; what this pins is that DNB never adds one.
    rule("the same ISBN twice within one German line (not both from the Wikipedia table)",
         c("""SELECT COUNT(*) FROM (SELECT v.release_line_id, v.isbn13 FROM volume v
              JOIN release_line rl ON rl.id=v.release_line_id WHERE rl.market='DE' AND v.isbn13 IS NOT NULL
              GROUP BY 1,2 HAVING COUNT(*)>1 AND SUM(NOT EXISTS (SELECT 1 FROM claim w WHERE w.entity='volume'
                AND w.entity_id=v.id AND w.field='isbn13' AND w.source='wikipedia' AND w.value=v.isbn13)) > 0)"""))

    # export policy (decision 1): only high/medium links (and ISBN-proven lines) ship -- and a
    # line a person linked by a corrections/lines.json link_work entry (krcn-design R2)
    rule("exported DNB lines that are not merged / sibling / kept / high-or-medium linked",
         c("""SELECT COUNT(*) FROM dnb_line WHERE exported=1 AND NOT (role IN ('merged','sibling','kept')
              OR (role='linked' AND (tier IN ('high','medium') OR via='correction')))"""))
    held = {r[0] for r in cat.execute("SELECT rl_id FROM dnb_line WHERE exported=0")}
    rule("held-back DNB lines (review / unlinked) present in the artifact",
         sum(1 for t in have if t in held))

    # the linker, measured two ways (no ISBNs used by the linker in either)
    wrong = cat.execute("""SELECT name, link_work, truth_work FROM dnb_line WHERE truth_work IS NOT NULL
                           AND tier IN ('high','medium') AND link_work<>truth_work""").fetchall()
    n_gt, n_gt_linked = cat.execute("""SELECT COUNT(*), SUM(tier IN ('high','medium')) FROM dnb_line
                                       WHERE truth_work IS NOT NULL""").fetchone()
    rule("linker wrong on the ground-truth set (DNB lines that share ISBNs with a Wikipedia line)",
         len(wrong), str(wrong[:5]))
    print("  info  linker ground truth: %s lines, %s linked high/medium, %d wrong" % (n_gt, n_gt_linked or 0, len(wrong)))
    labels = json.load(open(os.path.join(fx, "dnb_linker_labels.json"), encoding="utf8"))["lines"]
    line_of = dict(cat.execute("SELECT idn, line_key FROM dnb_member"))
    verdict = {k: (t, w) for k, t, w in cat.execute("SELECT key, tier, link_work FROM dnb_line")}
    linked = correct = found = recall_hit = 0
    misses = []
    for lab in labels:
        keys = [line_of[i] for i in lab["member_idns"] if i in line_of]
        if lab["parent_idn"] and "dnb:" + lab["parent_idn"] in verdict:
            keys.append("dnb:" + lab["parent_idn"])
        if not keys:
            continue                    # the records are not volumes here (extras, bundles, dropped)
        found += 1
        key = max(set(keys), key=keys.count)
        tier, work = verdict.get(key, (None, None))
        if tier in ("high", "medium"):
            linked += 1
            correct += work == lab["expected_work"]
            if work != lab["expected_work"]:
                misses.append((lab["de"], work, lab["expected_work"]))
        recall_hit += bool(lab["expected_work"]) and tier in ("high", "medium") and work == lab["expected_work"]
    bad = []
    fixture = json.load(open(os.path.join(fx, "dnb_linker_labels.json"), encoding="utf8"))
    shipped = {k: w for k, w in cat.execute("""SELECT d.key, rl.work_id FROM dnb_line d
                   JOIN release_line rl ON rl.id=d.rl_id WHERE d.exported=1""")}
    for m in fixture.get("must_not_link", []):
        t, w = verdict.get(m["key"], (None, None))
        if (t in ("high", "medium") and w == m["wrong_work"]) or shipped.get(m["key"]) == m["wrong_work"]:
            bad.append(m["de"])
    rule("confirmed-wrong links linked or exported (any role, any tier; fixture must_not_link)",
         len(bad), str(bad))
    prec = correct / linked if linked else 0.0
    rule("linker precision on the spike's hand-labelled lines below 95%", 0 if prec >= 0.95 else 1,
         "(%d/%d; wrong: %s)" % (correct, linked, misses))
    print("  info  linker on the labelled set: %d of %d lines found, %d linked, %d correct (%.1f%%), "
          "recall %d/%d" % (found, len(labels), linked, correct, 100 * prec, recall_hit,
                            sum(1 for l in labels if l["expected_work"])))
    for m in misses:
        print("        labelled wrong: %s -> %s (expected %s)" % m)


def correction_work_ids(new_works):
    """-> the work ids lines.json new_work entries create ({line key: (title, medium)} -> {krcn|<key>}): a person
    checked their origin and comic signal, so the origin and flood gates count only the works the linker makes."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "schema"))
    from load import _id
    return {_id("w_", "krcn", k) for k in new_works}


def join_misses(db, entries):
    """-> [fragment line id] of the lines.json join entries whose fragment still ships as a line of its own (its
    volumes belong to the survivor; 7b redirects its published ids there)."""
    return [str(e["line"]).strip() for e in entries
            if isinstance(e, dict) and "join_into" in e and "line" in e
            and db.execute("SELECT 1 FROM series WHERE tome_id=?", (str(e["line"]).strip(),)).fetchone()]


def announced_only(cat):
    """-> {library line key} whose every member is an announcement held for the future (dnb_member / krcn_member
    fate held_future): an absorbed line with nothing to ship yet, which links by itself once a volume is published."""
    fates = collections.defaultdict(set)
    for table in ("dnb_member", "krcn_member"):
        try:
            for k, fate in cat.execute("SELECT line_key, fate FROM %s" % table):
                fates[k].add(fate)
        except sqlite3.OperationalError:
            pass
    return {k for k, f in fates.items() if f == {"held_future"}}


def run_krcn_hand(catalogue):
    """corrections/lines.json review-queue entries (2026-12-02), against the catalogue's library line tables: a new_work
    line ships under a work titled as the entry says, an out_of_scope line does not ship, and a link_work entry's medium
    is the shipped line's medium. A key the build does not have is reported (stale), not failed."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tier2"))
    import corrections as CORR
    cat = sqlite3.connect(catalogue)
    rows, rl_of = {}, {}
    joins = CORR.load_joins()       # a line a join folded ships as its survivor (the fragment's own id is gone)
    entries = CORR._read("lines.json", CORR.DIR)
    by_key = {str(e["line_key"]).strip(): str(e["join_into"]).strip() for e in entries
              if isinstance(e, dict) and "join_into" in e and "line_key" in e}
    for table in ("dnb_line", "krcn_line"):
        try:
            for key, role, rid in cat.execute("SELECT key, role, rl_id FROM %s" % table).fetchall():
                rl_of[key] = rid
                hit = cat.execute("""SELECT w.primary_title, rl.medium FROM release_line rl LEFT JOIN work w
                                     ON w.id=rl.work_id WHERE rl.id=?""", (by_key.get(key) or joins.get(rid, rid),)).fetchone()
                rows[key] = (role,) + (hit or (None, None))
        except sqlite3.OperationalError:
            pass
    # a key-named join (2026-12-02): the fragment's line must be gone (folded into the survivor) in this catalogue
    unjoined = [k for k, surv in by_key.items() if rl_of.get(k) and rl_of[k] != surv and
                cat.execute("SELECT 1 FROM release_line WHERE id=?", (rl_of[k],)).fetchone()]
    rule("join corrections by line_key not applied (the fragment's line still ships)", len(unjoined), str(unjoined[:5]))
    new, oos, med = CORR.load_new_works(), CORR.load_out_of_scope(), CORR.load_link_medium()
    ann = announced_only(cat)
    waiting = sorted(k for k in list(new) + list(med) if k in rows and rows[k][0] == "absorbed" and k in ann)
    if waiting:
        print("  info  review-queue corrections waiting for a published volume (every volume announced): %s" % waiting[:10])
    rows = {k: v for k, v in rows.items() if k not in waiting}
    bad_new = [k for k, (title, _) in new.items() if k in rows and (rows[k][0] != "new_work" or rows[k][1] != title)]
    rule("new_work corrections not applied (line not shipped under a work with that title)", len(bad_new), str(bad_new[:5]))
    bad_oos = [k for k in oos if k in rows and rows[k][0] != "out_of_scope"]
    rule("out_of_scope corrections not applied (the line ships or is still in review)", len(bad_oos), str(bad_oos[:5]))
    bad_med = [k for k, m in med.items() if k in rows and rows[k][2] != m]
    rule("link_work medium not shipped as written", len(bad_med), str(bad_med[:5]))
    stale = sorted(k for k in list(new) + list(oos) + list(med) if k not in rows)
    if stale:
        print("  info  review-queue correction keys this build does not have (stale): %s" % stale[:10])


def run_link_work(catalogue):
    """corrections/lines.json link_work entries (R2): each names a library line this build has, and
    that line ships under the corrected work -- linked or kept, adopting, or merged / sibling by ISBN
    when the ISBNs agree (the join resolves merged to the Wikipedia line's work); a different work
    fails. The corrected work is read through stage 3f's adoption renames (meta krcn:adopted: a
    published work 3f renamed ships under the public id), and a KR/CN line with no release line of
    its own falls back to krcn_line.work. A key the build does not have is reported (stale), not
    failed: DNB can renumber a set."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tier2"))
    import corrections as CORR
    cat = sqlite3.connect(catalogue)
    try:
        renamed = {i: p for kind, i, p in json.loads(
            (cat.execute("SELECT value FROM meta WHERE key='krcn:adopted'").fetchone() or ["[]"])[0]) if kind == "work"}
    except sqlite3.OperationalError:
        renamed = {}
    want = {k: renamed.get(w, w) for k, w in CORR.load_link_work().items()}
    rows = {}
    for table, work in (("dnb_line", "rl.work_id"), ("krcn_line", "COALESCE(rl.work_id, d.work)")):
        try:                                        # both carry key, role and rl_id
            rows.update({k: (r, w) for k, r, w in cat.execute(
                "SELECT d.key, d.role, %s FROM %s d LEFT JOIN release_line rl ON rl.id=d.rl_id" % (work, table))})
        except sqlite3.OperationalError:
            pass
    ships = ("linked", "kept", "merged", "sibling", "adopting")
    # a DNB line absorbed only because every volume is an announcement held for the future has nothing
    # to ship yet: it waits (info) and links by itself once DNB publishes a volume (2026-12-02)
    ann = announced_only(cat)
    waiting = sorted(k for k in want if k in rows and rows[k][0] == "absorbed" and k in ann)
    if waiting:
        print("  info  link_work lines waiting for DNB to publish a volume (every volume announced): %s" % waiting)
    wrong = [k for k, w in want.items() if k in rows and k not in waiting and (rows[k][0] not in ships or rows[k][1] != w)]
    rule("link_work corrections not applied (line not linked under the corrected work)", len(wrong), str(wrong[:5]))
    stale = [k for k in want if k not in rows]
    if stale:
        print("  info  link_work keys this build does not have (stale): %s" % stale[:10])


LCCN_URL = re.compile(r"^https://lccn\.loc\.gov/[a-z]{0,3}[0-9]+$")
ARK_URL = re.compile(r"^https://catalogue\.bnf\.fr/ark:/12148/cb[0-9]{8}[0-9a-z]$")
DNB_URL = re.compile(r"^https://d-nb\.info/[0-9]{8,9}[0-9Xx]$")
# tier1/enrich_more.enrich_bnf's per-ISBN lookup: the only other shape a bnf claim's source_url has
BNF_ISBN_URL = re.compile(r"^https://catalogue\.bnf\.fr/api/SRU\?query=bib\.isbn\+all\+%22[0-9Xx-]+%22$")
BNF_ENRICH_FIELDS = {"volume_number", "page_count"}      # what enrich_bnf writes
# The fields each library may write -- an ALLOWLIST: any other field from these sources fails.
# dnb: measured on build/opentome.db (2026-09-27, exactly these 7); loc / bnf line sources: what stage 3f's
# load writes (plan Task 14 _claim / _volume_claims: line_name, publisher on the line; isbn13,
# release_date | projected_date, page_count, volume_number on a volume); bnf enrichment: a subset.
DNB_FIELDS = {"isbn13", "line_name", "page_count", "projected_date", "publisher", "release_date", "volume_number"}
LOC_FIELDS = {"isbn13", "line_name", "page_count", "projected_date", "publisher", "release_date", "volume_number"}
# bnf, since 2026-12-09: held_volumes on a French line -- the numbered volumes the library holds of the line's
# set, written by stage 7c (tier1/bnf_held.py) and read by the status rule only; its source is the set's record
BNF_FIELDS = {"held_volumes", "isbn13", "line_name", "page_count", "projected_date", "publisher", "release_date",
              "volume_number"}
LIB_FIELDS = {"dnb": DNB_FIELDS, "loc": LOC_FIELDS, "bnf": BNF_FIELDS}
# library cover hosts: DNB serves covers from portal.dnb.de/opac/mvb/cover and services.dnb.de
# (docs/dnb-design.md), BnF from catalogue.bnf.fr, LoC from *.loc.gov
LIB_HOSTS = ("d-nb.info", "dnb.de", "bnf.fr", "loc.gov")


HELD_YEAR = re.compile(r"^(19|20)[0-9]{2}$")


def held_ok(value):
    """A release_line.held_volumes claim (tier1/bnf_held.py) in its documented shape and nothing else
    (docs/schema-v1.md): the 8-digit record numbers of the sets asked about; each numbered volume as
    [whole number, year or null, its record]; and what kind of date the years are -- the library's
    publication years, to the year. A year that does not say what it is is a bare date (CLAUDE.md)."""
    try:
        v = json.loads(value)
    except (TypeError, ValueError):
        return False
    return (isinstance(v, dict) and set(v) == {"sets", "volumes", "date_precision", "date_type"}
            and v["date_precision"] == "year" and v["date_type"] == "published"
            and isinstance(v["sets"], list) and bool(v["sets"])
            and all(isinstance(x, str) and re.fullmatch(r"[0-9]{8}", x) for x in v["sets"])
            and isinstance(v["volumes"], list)
            and all(isinstance(x, list) and len(x) == 3 and type(x[0]) is int and x[0] >= 0
                    and (x[1] is None or (isinstance(x[1], str) and bool(HELD_YEAR.match(x[1]))))
                    and isinstance(x[2], str) and bool(x[2].strip()) for x in v["volumes"]))


def is_link(v):
    """A claim value that is (or embeds) a link: '://' or 'www.' anywhere, or a leading '//'."""
    v = (v or "").strip().lower()
    return "://" in v or v.startswith("//") or "www." in v


def run_krcn_licence(path, catalogue):
    """THE KR/CN licence gate (docs/krcn-design.md §2, §13; controller rulings 4 and 5) and the R6 id
    rule -- the single one: Task 15's run_krcn must call this, not duplicate it. Catalogue-side: the
    artifact carries no per-claim provenance.
      - dnb / loc / bnf claims only in their field allowlist (LIB_FIELDS): no cover, no 856 link, no
        summary or blurb can slip in under a new field name;
      - licence: loc us_gov_pd; the url: loc https://lccn.loc.gov/<LCCN>, dnb https://d-nb.info/<IDN>
        (anchored: no /04 cover or TOC path), bnf an ark URL -- enrich_bnf's per-ISBN SRU URL only on
        an enrichment entity (its bnf claims all volume_number / page_count, none an ark, and not a
        krcn_member volume of a bnf line);
      - a bnf held_volumes claim only on a release line, in its documented shape (held_ok): its years say
        what kind of date they are;
      - no claim value that is or embeds a link ('://' or 'www.' anywhere, a leading '//'); no artifact
        cover_url on a library host (LIB_HOSTS); sources and cover_source compared case-insensitively;
      - no isbn13_alt column; meta.attribution names the Library of Congress;
      - R6: a held / review / unlinked KR/CN line holds no id anywhere."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "schema"))
    from load import _id
    db = sqlite3.connect(path)
    cat = sqlite3.connect(catalogue)
    # source compared lowered throughout: a 'DNB' claim must not escape the gate
    rows = cat.execute("""SELECT entity, entity_id, field, value, lower(source), source_url, licence FROM claim
                          WHERE lower(source) IN ('dnb','loc','bnf')""").fetchall()
    bad = sorted({(s, f) for _, _, f, _, s, _, _ in rows if f not in LIB_FIELDS[s]})
    rule("dnb / loc / bnf claims outside the source's field allowlist", len(bad), str(bad[:5]))
    bad = [v for _, _, _, v, _, _, _ in rows if is_link(v)]
    rule("dnb / loc / bnf claims whose value is a link", len(bad), str(bad[:3]))
    bad = [i for e, i, f, v, _, _, _ in rows if f == "held_volumes" and not (e == "release_line" and held_ok(v))]
    rule("bnf held_volumes claims not in the documented shape (docs/schema-v1.md)", len(bad), str(bad[:3]))
    rule("loc claims not licensed us_gov_pd (DLC-created records only)",
         sum(1 for *_, s, _, l in rows if s == "loc" and l != "us_gov_pd"))
    bad = [u for *_, s, u, _ in rows if s == "loc" and not LCCN_URL.match(u or "")]
    rule("loc claims whose source_url is not https://lccn.loc.gov/<LCCN>", len(bad), str(bad[:3]))
    bad = [u for *_, s, u, _ in rows if s == "dnb" and not DNB_URL.match(u or "")]
    rule("dnb claims whose source_url is not https://d-nb.info/<IDN>", len(bad), str(bad[:3]))
    line_src = {(e, i) for e, i, f, _, s, u, _ in rows
                if s == "bnf" and (e != "volume" or f not in BNF_ENRICH_FIELDS or ARK_URL.match(u or ""))}
    # a volume staged by a BnF KR/CN line (krcn_member) IS line-source, even when its only bnf claims
    # look like enrichment (volume_number / page_count on the per-ISBN SRU url): ark urls only
    try:
        line_src |= {("volume", v) for (v,) in cat.execute(
            """SELECT m.volume_id FROM krcn_member m JOIN krcn_line k ON k.key=m.line_key
               WHERE m.volume_id IS NOT NULL AND lower(k.source)='bnf'""")}
    except sqlite3.OperationalError:
        pass                            # no stage 3f staging in this catalogue
    bad = [u for e, i, f, _, s, u, _ in rows if s == "bnf" and not (
        ARK_URL.match(u or "") or ((e, i) not in line_src and BNF_ISBN_URL.match(u or "")))]
    rule("bnf claims whose source_url is not an ark URL (the per-ISBN lookup: enrichment only)", len(bad),
         str(bad[:3]))
    rule("artifact covers from dnb / loc / bnf (source or host)", db.execute(
        "SELECT COUNT(*) FROM volumes WHERE lower(cover_source) IN ('dnb','loc','bnf') OR " +
        " OR ".join("cover_url LIKE '%%%s%%'" % h for h in LIB_HOSTS)).fetchone()[0])
    cols = [(t, c[1]) for (t,) in db.execute("SELECT name FROM sqlite_master WHERE type='table'")
            for c in db.execute("PRAGMA table_info(%s)" % t) if c[1] == "isbn13_alt"]
    rule("artifact columns named isbn13_alt (alternative ISBNs are not exported)", len(cols), str(cols))
    attr = (db.execute("SELECT value FROM meta WHERE key='attribution'").fetchone() or [""])[0]
    rule("meta.attribution does not name the Library of Congress", 0 if "Library of Congress" in attr else 1)
    # R6 (§13): a held / review / unlinked line holds no id anywhere. krcn_line.rl_id is NULL for it
    # (build_krcn.staged_rl_id), so its own-key id is re-derived and looked for; a carried line that
    # does not export is 7b's (redirect / retirement), not this rule's
    try:
        rows = cat.execute("SELECT key, rl_id, work, carried FROM krcn_line WHERE exported=0").fetchall()
    except sqlite3.OperationalError:
        return
    rule("non-exported krcn_line rows holding a tome_id or a work", sum(1 for _, r, w, _ in rows if r or w))
    mint = {_id("rl_", k) for k, _, _, carried in rows if not carried}
    ids = json.loads((db.execute("SELECT value FROM meta WHERE key='krcn_ids'").fetchone() or ["{}"])[0])
    held = sorted(mint & ({r[0] for r in cat.execute("SELECT id FROM release_line")}
                          | {r[0] for r in db.execute("SELECT tome_id FROM series")}
                          | {r[0] for r in db.execute("SELECT opentome_id FROM id_map WHERE kind<>'retired'")}
                          | set(ids.get("lines", {}))))
    rule("held / review / unlinked KR/CN line ids in release_line, series, id_map or meta.krcn_ids", len(held),
         str(held[:5]))


MAX_NEW_LIBRARY_WORKS = 20       # a refresh build (docs/krcn-design.md §9 flood gate; the MAX_MOVED_IDS pattern)
KRCN_FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
COMIC = ("manga", "manhwa", "manhua", "webtoon")
SHIPS = ("linked", "merged", "sibling", "adopting", "kept")
# The KR/CN lift (2026-10-01): the published hold file of opentome-2026-09-29 plus a dropped section. Its rules
# run only while the file exists; the commit after the lift's publish deletes it (the lifted works are carried
# from then on, and the carried-id gates protect them).
LIFT_INPUT = "krcn_lift_input.tsv"
LIFT_OK = ("merged", "sibling", "adopting", "linked", "kept", "new_work", "review", "absorbed")
# Verdicts on build/krcn-duplicates.tsv (permanent: every library work a build creates)
DUP_VERDICTS = "krcn_lift_duplicates_reviewed.tsv"
DUP_GATE = 0.9


# The release lists (stage 3g, tier0/release_lists.py): what a list's claim may be, and whose page it may cite -- the
# publishers' own sites whose terms were read (docs/release-lists-design.md §2). Written out here, NOT imported from
# the stage: a site added to the stage's table without this one fails the build.
LIST_HOSTS = {"lnrelease": ("yenpress.com", "sevenseasentertainment.com", "onepeacebooks.com", "crossinfworld.com"),
              "mangarelease": ("yenpress.com", "sevenseasentertainment.com", "onepeacebooks.com"),
              "prh": ("penguinrandomhouse.com",)}
LIST_LICENCE = {"lnrelease": "mit", "mangarelease": "mit", "prh": "noncommercial"}
LIST_CREDIT = {"lnrelease": "LNRelease", "mangarelease": "mangarelease", "prh": "Penguin Random House"}
LIST_FIELDS = ("isbn13", "release_date", "volume_number")
LIST_MORE_FIELDS = {"prh": ("page_count",)}


def _host(url):
    m = re.match(r"^https://(?:www\.)?([a-z0-9.-]+)/", url or "")
    return m.group(1) if m else None


def run_release_lists(path, catalogue):
    """The release lists' rule (docs/release-lists-design.md §6). Catalogue-side: the artifact carries no per-claim
    provenance.
      - a list's claim is on a volume of an English line, in the field allowlist (LIST_FIELDS: no cover, no
        description; a page count from the title data service only), licensed as schema/load.py says, and cited to a page of a
        publisher's own site the list may read (LIST_HOSTS): no store's, distributor's or aggregator's row, and no
        publisher outside the table, reaches the catalogue; its value is never a link;
      - a list makes volumes, never a line: every line a list wrote to has a volume no list made (a list names the
        number of the volumes it makes, and only of those);
      - meta.attribution names each list the catalogue carries."""
    db = sqlite3.connect(path)
    cat = sqlite3.connect(catalogue)
    rows = cat.execute("""SELECT c.entity, c.entity_id, c.field, c.value, lower(c.source), c.source_url, c.licence,
                                 (SELECT rl.market FROM volume v JOIN release_line rl ON rl.id=v.release_line_id
                                  WHERE c.entity='volume' AND v.id=c.entity_id)
                          FROM claim c WHERE lower(c.source) IN (%s)""" % ",".join("?" * len(LIST_HOSTS)),
                       tuple(LIST_HOSTS)).fetchall()
    bad = sorted({(e, i) for e, i, *_, market in rows if market != "EN"})
    rule("release list claims on an entity that is not a volume of an English line", len(bad), str(bad[:3]))
    bad = sorted({(s, f) for _, _, f, _, s, _, _, _ in rows if f not in LIST_FIELDS + LIST_MORE_FIELDS.get(s, ())})
    rule("release list claims outside the field allowlist", len(bad), str(bad[:5]))
    bad = sorted({(s, l) for _, _, _, _, s, _, l, _ in rows if l != LIST_LICENCE[s]})
    rule("release list claims not licensed as schema/load.py says", len(bad), str(bad[:5]))
    bad = [u for _, _, _, _, s, u, _, _ in rows if _host(u) not in LIST_HOSTS[s]]
    rule("release list claims not cited to a publisher's own site the list may read", len(bad), str(bad[:3]))
    bad = sorted({s for *_, s, u, _, _ in rows if "?" in (u or "")})       # the service takes its key in the address
    rule("release list claims whose address carries a query", len(bad), str(bad))
    bad = [v for _, _, _, v, *_ in rows if is_link(v)]
    rule("release list claims whose value is a link", len(bad), str(bad[:3]))
    marks = ",".join("?" * len(LIST_HOSTS))
    bad = [r[0] for r in cat.execute("""
        WITH made(id) AS (SELECT DISTINCT entity_id FROM claim WHERE entity='volume' AND field='volume_number'
                                                                 AND lower(source) IN (%s))
        SELECT v.release_line_id FROM volume v LEFT JOIN made m ON m.id=v.id
        GROUP BY v.release_line_id HAVING COUNT(*)=COUNT(m.id)""" % marks, tuple(LIST_HOSTS))]
    rule("release lines no source but a release list stands behind", len(bad), str(sorted(bad)[:5]))
    attr = (db.execute("SELECT value FROM meta WHERE key='attribution'").fetchone() or [""])[0]
    bad = sorted({s for *_, s, _, _, _ in rows if LIST_CREDIT[s] not in attr})
    rule("meta.attribution does not name a release list the catalogue carries", len(bad), str(bad))


MADB_FIELDS = ("page_count", "isbn13", "release_date", "volume_number")


def run_madb(path, catalogue):
    """The Media Arts Database's rule (docs/madb-design.md; stage 3i, tier0/madb.py), catalogue-side like the release
    lists': its claims are on volumes of Japanese lines, in the fields above, under its licence, cited to its own
    record, a date to the month at most; it stands behind no line alone; the artifact credits it."""
    db, cat = sqlite3.connect(path), sqlite3.connect(catalogue)
    rows = cat.execute("""SELECT c.entity_id, c.field, c.value, c.source_url, c.licence,
                                 (SELECT rl.market FROM volume v JOIN release_line rl ON rl.id=v.release_line_id
                                  WHERE c.entity='volume' AND v.id=c.entity_id) FROM claim c WHERE lower(c.source)='madb'""").fetchall()
    bad = sorted({i for i, *_, market in rows if market != "JP"})
    rule("Media Arts Database claims on an entity that is not a volume of a Japanese line", len(bad), str(bad[:3]))
    bad = sorted({f for _, f, *_ in rows if f not in MADB_FIELDS})
    rule("Media Arts Database claims outside the field allowlist", len(bad), str(bad[:5]))
    bad = sorted({l for *_, l, _ in rows if l != "open"})
    rule("Media Arts Database claims not licensed as schema/load.py says", len(bad), str(bad[:5]))
    bad = [u for *_, u, _, _ in rows if not re.fullmatch(r"https://mediaarts-db\.artmuseums\.go\.jp/id/M\d+", u or "")]
    rule("Media Arts Database claims not cited to a record of the database", len(bad), str(bad[:3]))
    ships = dict(db.execute("SELECT tome_id, isbn13 FROM volumes")) if rows else {}
    counted = dict(cat.execute("SELECT volume_id, isbn13 FROM madb_pages")) if rows else {}
    bad = sorted(i for i, f, *_ in rows if f == "page_count" and i in ships and ships[i] != counted.get(i))
    rule("Media Arts Database page counts on a volume that does not ship the counted book's ISBN", len(bad), str(bad[:3]))
    bad = sorted({v for _, f, v, *_ in rows if f == "release_date" and not re.fullmatch(r"\d{4}-\d\d", v)})
    rule("Media Arts Database dates finer than a month", len(bad), str(bad[:3]))
    bad = [r[0] for r in cat.execute("""
        SELECT v.release_line_id FROM volume v LEFT JOIN claim c ON c.entity='volume' AND c.entity_id=v.id
               AND c.field='volume_number' AND lower(c.source)='madb'
        GROUP BY v.release_line_id HAVING COUNT(*)=COUNT(c.entity_id) ORDER BY 1""")]
    rule("Japanese lines no source but the Media Arts Database stands behind", len(bad), str(bad[:5]))
    attr = (db.execute("SELECT value FROM meta WHERE key='attribution'").fetchone() or [""])[0]
    rule("meta.attribution does not name the Media Arts Database", int(bool(rows) and "Media Arts Database" not in attr))


def read_lift_input(path):
    """export/fixtures/krcn_lift_input.tsv -> (every line key of the held clusters, {dropped key: reason}).
    '#' lines are comments, except '# dropped', which starts the dropped section; each section is a header
    row, then tab-separated rows. The held section is the published krcn-held.tsv (its `lines` column)."""
    keys, dropped, section, header = set(), {}, "held", None
    with open(path, encoding="utf8") as f:
        for row in f:
            row = row.rstrip("\n")
            if row.strip() == "# dropped":
                section, header = "dropped", None
                continue
            if not row.strip() or row.startswith("#"):
                continue
            cols = row.split("\t")
            if header is None:
                header = cols
                continue
            rec = dict(zip(header, cols))
            if section == "held":
                keys |= set(rec["lines"].split())
            else:
                dropped[rec["key"]] = rec["reason"]
    return keys, dropped


def read_dup_verdicts(path):
    """export/fixtures/krcn_lift_duplicates_reviewed.tsv -> ({frozenset({work, other}): why}, [bad rows]). '#'
    lines are comments, then a 'work other verdict why' header; a row counts only with verdict
    'not-a-duplicate', both ids and a why -- any other row is bad. No file: no verdicts."""
    good, bad, header = {}, [], None
    if not os.path.exists(path):
        return good, bad
    with open(path, encoding="utf8") as f:
        for row in f:
            row = row.rstrip("\n")
            if not row.strip() or row.startswith("#"):
                continue
            cols = row.split("\t")
            if header is None:
                header = cols
                continue
            rec = dict(zip(header, cols))
            if rec.get("verdict") == "not-a-duplicate" and rec.get("work") and rec.get("other") and (rec.get("why") or "").strip():
                good[frozenset((rec["work"], rec["other"]))] = rec["why"]
            else:
                bad.append(row)
    return good, bad


def unsettled_duplicates(path, verdicts):
    """build/krcn-duplicates.tsv rows that need a verdict and have none: a title row at ratio >= DUP_GATE and
    every AniList-id row. -> [[kind, work, other, ratio or AniList id]]"""
    out = []
    with open(path, encoding="utf8") as f:
        header = f.readline().rstrip("\n").split("\t")
        for row in f:
            r = dict(zip(header, row.rstrip("\n").split("\t")))
            need = r["kind"] == "anilist" or (r["kind"] == "title" and float(r["ratio"]) >= DUP_GATE)
            if need and frozenset((r["work"], r["other"])) not in verdicts:
                out.append([r["kind"], r["work"], r["other"], r["ratio"] or r["anilist_id"]])
    return out


def carried_title_changes(cat, C, carried_ids):
    """Every carried library work keeps its title (the lift, 2026-10-01). The artifact carries no work
    title, so the carry's is read off the work's anchor line: the krcn_line whose natural key the work id
    hashes (_id('w_', 'krcn', key) IS the id), under the id it shipped as (krcn_line.rl_id, carried=1),
    named in the carry's series. -> (changed, frozen): [[work, title in the carry, title now]] each. `changed`
    (blocking): the work still has an English comic line in this build. `frozen` (info): it has none any
    more, so decide's frozen rule titles it from cl[0] -- the frozen rule of the first KR/CN round, not this
    round's."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "schema"))
    from load import _id
    works, changed, frozen = set(carried_ids.get("works", [])), [], []
    for key, rid in cat.execute("SELECT key, rl_id FROM krcn_line WHERE carried=1 AND rl_id IS NOT NULL ORDER BY key"):
        w = _id("w_", "krcn", key)
        if w not in works:
            continue
        was = C.execute("SELECT name FROM series WHERE tome_id=?", (rid,)).fetchone()
        now = cat.execute("SELECT primary_title FROM work WHERE id=?", (w,)).fetchone()
        if was and now and was[0] != now[0]:
            en = cat.execute("SELECT COUNT(*) FROM release_line WHERE work_id=? AND market='EN' AND medium IN (%s)"
                             % ",".join("?" * len(COMIC)), (w,) + COMIC).fetchone()[0]
            (changed if en else frozen).append([w, was[0], now[0]])
    return changed, frozen


def carried_works_without_anchor(cat, carried_ids):
    """Carried library works (carried_ids['works']) with no krcn_line whose natural key hashes to the work id: the
    title check above cannot read their anchor (Wikipedia works a line adopted, ids of the first round's frozen
    rule). -> sorted work ids, reported as info (F2, 2026-10-01)."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "schema"))
    from load import _id
    hashed = {_id("w_", "krcn", k) for (k,) in cat.execute("SELECT key FROM krcn_line")}
    return sorted(set(carried_ids.get("works", [])) - hashed)


def _meta(d, k):
    try:
        return (d.execute("SELECT value FROM meta WHERE key=?", (k,)).fetchone() or [None])[0]
    except sqlite3.OperationalError:
        return None


def run_krcn(path, catalogue, carry=None):
    """The KR/CN contract (docs/krcn-design.md §13). Calls run_krcn_licence -- THE licence and R6 id
    gate (per-source field allowlists = no loc 520 / 856 / 955 and no cover / summary field; loc
    us_gov_pd; anchored lccn / d-nb / ark urls with bnf line sources ark-only; no links in values; no
    library covers; no isbn13_alt; the LoC attribution; a held / review / unlinked line holds no id
    anywhere) -- and adds only what it does not cover: DLC provenance through loc_member, clean_claim,
    the library dates, the works a build creates, never-demoted carried lines, the flood gate, carried library work titles, novels,
    disjoint keys, taken_weak, carried volumes' ISBNs, the fixtures (P19 / P21) and the duplicate verdicts (build/krcn-duplicates.tsv against krcn_lift_duplicates_reviewed.tsv; the lift-input rule ran only while its fixture existed). Provenance is read
    from the catalogue (claims, krcn_line / krcn_member / loc_member, meta krcn:stats); the artifact
    carries meta.krcn_ids; the carry is opened read-only."""
    db, cat = sqlite3.connect(path), sqlite3.connect(catalogue)
    g = lambda q, *a: db.execute(q, a).fetchone()[0]
    c = lambda q, *a: cat.execute(q, a).fetchone()[0]
    try:
        c("SELECT COUNT(*) FROM krcn_line")
    except sqlite3.OperationalError:
        rule("KR/CN staging missing from the catalogue (stage 3f did not run)", 1)
        return
    run_krcn_licence(path, catalogue)
    ids = json.loads(_meta(db, "krcn_ids") or "{}")
    created = ids.get("created", [])
    C = sqlite3.connect("file:%s?mode=ro" % carry, uri=True) if carry and os.path.exists(carry) else None
    carried_ids = json.loads(_meta(C, "krcn_ids") or "null") if C else None
    url = "'https://lccn.loc.gov/' || m.lccn = x.source_url"
    # provenance: LoC-created records only (the 040 $a of the record each loc claim cites)
    rule("loc_member rows whose 040 $a is not DLC", c("SELECT COUNT(*) FROM loc_member WHERE COALESCE(f040a,'')<>'DLC'"))
    rule("loc claims whose record is not a DLC loc_member", c(
        """SELECT COUNT(*) FROM claim x WHERE lower(x.source)='loc'
           AND NOT EXISTS (SELECT 1 FROM loc_member m WHERE %s AND m.f040a='DLC')""" % url))
    rule("clean_claim misses loc claims (us_gov_pd must be in the commercial subset)",
         c("SELECT COUNT(*) FROM claim WHERE lower(source)='loc'")
         - c("SELECT COUNT(*) FROM clean_claim WHERE lower(source)='loc'"))
    # dates (dnb's precision rules are run_dnb's)
    rule("loc date claims from a set record", c("""SELECT COUNT(*) FROM claim x JOIN loc_member m ON %s
         WHERE lower(x.source)='loc' AND x.field IN ('release_date','projected_date') AND m.set_record=1""" % url))
    rule("loc published dates from a record at encoding level 5 / 8", c("""SELECT COUNT(*) FROM claim x
         JOIN loc_member m ON %s WHERE lower(x.source)='loc' AND x.field='release_date'
         AND m.encoding_level IN ('5','8')""" % url))
    rule("loc / bnf published dates not year precision", c("""SELECT COUNT(*) FROM claim WHERE
         lower(source) IN ('loc','bnf') AND field='release_date' AND value NOT GLOB '[12][0-9][0-9][0-9]'"""))
    rule("loc / bnf projected dates not month precision", c("""SELECT COUNT(*) FROM claim WHERE
         lower(source) IN ('loc','bnf') AND field='projected_date' AND value NOT GLOB '[12][0-9][0-9][0-9]-[01][0-9]'"""))
    rule("volumes dated from a 263 1111", c("""SELECT COUNT(*) FROM claim x JOIN loc_member m ON %s
         WHERE lower(x.source)='loc' AND x.field='projected_date' AND m.f263='1111'""" % url))
    # works created in this build (§9; R6)
    # §9 criterion 2 is about the CLUSTER ("contains at least one record with explicit origin"), and stage 3f's
    # planner applies it there (build_krcn.decide: c2). So the evidence may sit on a line of the work's cluster
    # that does not export yet: Ize's "Seven Sundays" (LoC, origin by imprint) was created on its announced German
    # edition's 041 $h kor (dnb:1422827569), every volume of which is still held back (2026-11-05, run 42139196651).
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tier2"))
    import corrections as _corr
    hand_made = correction_work_ids(_corr.load_new_works())     # lines.json new_work: a person checked the origin
    rule("library-created works without a line of explicit KR/CN origin", sum(
        1 for w in created if w not in hand_made and not c("""SELECT COUNT(*) FROM krcn_line WHERE explicit=1 AND (
            (work=? AND exported=1) OR cluster IN (SELECT cluster FROM krcn_line WHERE work=? AND exported=1))""", w, w)))
    rule("library-created works without a comic line", sum(1 for w in created if not c(
        "SELECT COUNT(*) FROM release_line WHERE work_id=? AND medium IN (%s)" % ",".join("?" * len(COMIC)), w, *COMIC)))
    rule("library-created works with a Japanese line", sum(1 for w in created if c(
        "SELECT COUNT(*) FROM release_line WHERE work_id=? AND market='JP' AND medium NOT IN ('manhwa','manhua','webtoon')", w)))
    art_ids = {r[0] for r in db.execute("SELECT tome_id FROM series")}
    lift_path = os.path.join(KRCN_FIXTURES, LIFT_INPUT)
    lift = read_lift_input(lift_path) if os.path.exists(lift_path) else None
    if carried_ids is not None:
        try:
            red = {r[0] for r in db.execute("SELECT old_tome_id FROM id_redirect")}
        except sqlite3.OperationalError:
            red = set()
        # a work corrections/excluded.json removes takes its lines with it, on purpose (run_ids' rule; the three
        # German library records of 2026-12-07 that are not comics were the first excluded works of this stage)
        try:
            excluded = set(json.loads(_meta(db, "excluded_works") or "[]"))
            removed = set(json.loads(_meta(db, "excluded_removed_lines") or "[]"))   # what a keep_lines entry took out
            retired = {t for t, w in C.execute("SELECT tome_id, tome_work_id FROM series")
                       if w in excluded or t in removed}
        except (sqlite3.OperationalError, TypeError, ValueError):
            retired = set()
        gone = sorted(t for t in carried_ids.get("lines", {}) if t not in art_ids and t not in red and t not in retired)
        rule("published KR/CN lines absent from the artifact (never demoted to held)", len(gone), str(gone[:5]))
        new = sorted(set(created) - set(carried_ids.get("works", [])) - hand_made)     # a new_work entry is no flood
        if lift is not None:            # the lift build: a work keyed on a held line is not a flood (its anchor is one)
            sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "schema"))
            from load import _id
            lifted = {_id("w_", "krcn", k) for k in lift[0]}
            new = [w for w in new if w not in lifted]
        rule("more than %d new library works in a refresh build (flood gate)" % MAX_NEW_LIBRARY_WORKS,
             0 if len(new) <= MAX_NEW_LIBRARY_WORKS else len(new), str(new[:5]))
        bad, frozen_titles = carried_title_changes(cat, C, carried_ids)
        bad = [b for b in bad if b[0] not in hand_made]     # a new_work's title is the entry's, by design (two-build review)
        rule("carried library works with an English comic line whose title changed against the carry", len(bad),
             str(bad[:4]))
        no_anchor = carried_works_without_anchor(cat, carried_ids)
        if no_anchor:
            print("  info  carried library works with no krcn_line that hashes to their id (title not checked): %d %s"
                  % (len(no_anchor), no_anchor[:10]))
        if frozen_titles:
            print("  info  carried library works without an English comic line any more, retitled by the frozen rule "
                  "(cl[0]; the first KR/CN round's rule, not this round's): %d %s" % (len(frozen_titles), frozen_titles))
    # never demoted (final review I2): a line whose id came from the carry does not export as held / review /
    # unlinked -- 7b would only retire it to its work's main line. Absorbed and merged lines stay 7b's. The fix
    # for a real demotion is a link_work correction.
    demoted = cat.execute("""SELECT key, role FROM krcn_line WHERE carried=1 AND exported=0
                             AND role IN ('held','review','unlinked') ORDER BY key""").fetchall()
    rule("carried KR/CN lines demoted to held / review / unlinked (a published line never is; fix: link_work)",
         len(demoted), str(demoted[:5]))
    novel_bad = 0
    for t in ids.get("lines", {}):
        row = db.execute("SELECT tome_work_id, medium FROM series WHERE tome_id=?", (t,)).fetchone()
        if row and row[1] == "novel" and not g("SELECT COUNT(*) FROM series WHERE tome_work_id=? AND medium IN (%s)"
                                               % ",".join("?" * len(COMIC)), row[0], *COMIC):
            novel_bad += 1
    rule("KR/CN novel lines in a work without a comic line", novel_bad)
    try:
        rule("dnb_line and krcn_line keys overlap", c("SELECT COUNT(*) FROM krcn_line k JOIN dnb_line d ON d.key=k.key"))
    except sqlite3.OperationalError:
        pass
    # ids: step-2 takes without a strict ISBN majority (krcn_identity.line_ids; build_krcn.gate_report
    # drops 0-of-0 takes) block until a person confirms them in the linker fixture's "taken_ok"
    fx = lambda n: json.load(open(os.path.join(KRCN_FIXTURES, n), encoding="utf8"))
    labels = fx("krcn_linker_labels.json")
    try:
        gate = json.loads(_meta(cat, "krcn:stats"))["gate"]
        gate["taken_weak"]                  # a missing list fails closed too, never reads as empty
    except (TypeError, ValueError, KeyError):
        gate = None
    if gate is None:
        rule("catalogue meta krcn:stats (the gate lists) missing: taken_weak unreadable", 1)
    else:
        ok = {tuple(p) for p in labels.get("taken_ok", [])}
        weak = [t for t in gate["taken_weak"] if (t[1], t[0]) not in ok]
        rule("step-2 takes of a carried id without a strict ISBN majority (taken_weak), not confirmed in "
             "krcn_linker_labels.json taken_ok", len(weak), str(weak[:5]))
        if lift is not None:            # F4 (2026-10-01): an entry 3f could not act on blocks the lift build only
            rule("lines.json cluster_with / review entries stage 3f skipped (gate list corrections_skipped)",
                 len(gate.get("corrections_skipped", [])), str(gate.get("corrections_skipped", [])[:5]))
        for k in sorted(gate):
            if gate[k] and k != "taken_weak" and not (k == "corrections_skipped" and lift is not None):
                print("  info  gate list %s (review, not failed): %d %s" % (k, len(gate[k]), json.dumps(gate[k][:3])))
    if lift is not None:
        keys, dropped = lift
        role = dict(cat.execute("SELECT key, role FROM krcn_line"))
        deferred = set((gate or {}).get("deferred_to_jp_round", []))
        lost = sorted((k, role.get(k)) for k in keys if role.get(k) not in LIFT_OK and k not in deferred and k not in dropped)
        rule("lift input: held lines not exported, in review, absorbed, deferred to the JP round or dropped (named)",
             len(lost), str(lost[:5]))
        work_of = dict(cat.execute("SELECT key, work FROM krcn_line WHERE exported=1"))
        made = {work_of[k] for k in keys if k in work_of} & set(created)
        print("  info  lift input: %d held lines, %d dropped; %d works created from them" % (len(keys), len(dropped), len(made)))
    dup_path = os.path.join(os.path.dirname(os.path.abspath(catalogue)), "krcn-duplicates.tsv")
    if not os.path.exists(dup_path):
        rule("build/krcn-duplicates.tsv missing (stage 3f writes it, 8a adds the AniList rows)", 1)
    else:
        verdicts, bad = read_dup_verdicts(os.path.join(KRCN_FIXTURES, DUP_VERDICTS))
        rule("rows of %s that are not a not-a-duplicate verdict with a why" % DUP_VERDICTS, len(bad), str(bad[:3]))
        open_ = unsettled_duplicates(dup_path, verdicts)
        if lift is not None:            # F2 (2026-10-01): blocking in the lift build only; a weekly build reports
            rule("KR/CN duplicate candidates (title ratio >= %.1f, every AniList-id collision) without a verdict in %s"
                 % (DUP_GATE, DUP_VERDICTS), len(open_), str(open_[:5]))
        elif open_:
            print("  info  KR/CN duplicate candidates without a verdict in %s (blocking only while %s exists): %d %s"
                  % (DUP_VERDICTS, LIFT_INPUT, len(open_), open_))
    if C is not None:
        bad = carried_isbn_moved(db, cat, C, ids, carried_ids)
        rule("carried KR/CN-scope volumes whose carried ISBN now sits on another present volume", len(bad), str(bad[:3]))
        # export fixes E1 / E3 (2026-09-28): every carried line, not only KR/CN ones
        bad = carried_regressions(db, C, retagged=retagged_lines(cat), rehomed=rehomed_lines(db))
        rule("carried lines that lost is_main / local_name / alias rows or are parented under a line absent from "
             "the carry (E1; allowances: a carried id redirect, ALIAS_LOSS_OK)", len(bad), str(bad[:4]))
        bad = carried_orig_changes(db, C)
        rule("carried lines whose orig_series_id changed outside ORIG_CHANGE_OK (E3)", len(bad), str(bad[:4]))
    bad = language_name_rows(db, cat)
    rule("aliases / names / work titles that are only a language name (E2)", len(bad), str(bad[:5]))
    # fixtures
    pre = [l["tome_id"] for l in fx("krcn_lines_pre.json")["lines"]]
    gone = missing_pre_lines(db, pre)
    rule("pre-round KR/CN line ids (and the library-fixture lines) missing", len(gone), str(gone[:5]))
    verdict = {k: (r, w) for k, r, w in cat.execute("SELECT key, role, work FROM krcn_line")}
    wrong = [m["key"] for m in labels.get("must_link", []) if m["key"] in verdict and
             (verdict[m["key"]][0] not in SHIPS or verdict[m["key"]][1] != m["expected_work"])]
    rule("KR/CN linker fixture: must_link lines not linked to the expected work", len(wrong),
         str([(k, verdict[k]) for k in wrong[:5]]))
    bad = [m["key"] for m in labels.get("must_not_link", []) if verdict.get(m["key"], (None, None))[1] == m["wrong_work"]]
    rule("KR/CN linker fixture: must_not_link lines linked to the wrong work", len(bad), str(bad[:5]))
    missing = [m["key"] for m in labels.get("must_link", []) + labels.get("must_not_link", []) if m["key"] not in verdict]
    if missing:
        print("  info  linker fixture keys this build does not have: %s" % missing[:10])
    nw = fx("krcn_new_works.json")["works"]
    works_out = set(ids.get("works", []))
    rule("new-work fixture: must_not_create works exported",
         sum(1 for w, e in nw.items() if e["verdict"] == "must_not_create" and w in works_out))
    rule("new-work fixture: must_create works missing",
         sum(1 for w, e in nw.items() if e["verdict"] == "must_create" and w not in works_out))
    unlabelled = [w for w in created if w not in nw]
    if carried_ids is None:
        rule("new-work fixture: new works of the first KR/CN build not labelled (build/krcn-new-works.tsv)",
             len(unlabelled), str(unlabelled[:5]))
    elif unlabelled:
        print("  info  new library works not in the fixture (reported, not failed after the first build): %s" % unlabelled)
    roles = dict(cat.execute("SELECT market || ' ' || role, COUNT(*) FROM krcn_line GROUP BY 1"))
    print("  info  KR/CN lines: %s; works created %d, exported %d" % (json.dumps(roles, sort_keys=True), len(created), len(works_out)))


def carried_isbn_moved(db, cat, C, ids, carried_ids):
    """A present carried volume id whose carried ISBN now sits on ANOTHER present volume -- one that
    did not already hold it in the carry (controller ruling, Task 11: an ISBN moving off a published
    volume id is an id-contract break 7b cannot see). Scope: carried volumes of KR/CN lines (the
    carry's and this build's meta krcn_ids, the catalogue's exported krcn_line rows) and of the lines
    of every work a KR/CN line touches. -> [(volume id, isbn, [other volume ids])]."""
    lines = set(ids.get("lines", {})) | set((carried_ids or {}).get("lines", {}))
    works = set(ids.get("works", [])) | set((carried_ids or {}).get("works", []))
    for rid, w in cat.execute("SELECT rl_id, work FROM krcn_line WHERE exported=1"):
        lines.add(rid)
        works.add(w)
    cols = {r[1] for r in C.execute("PRAGMA table_info(series)")}
    wcol = "s.tome_work_id" if "tome_work_id" in cols else "NULL"
    held_then = {}
    scope = []
    for vid, isbn, tid, w in C.execute("""SELECT v.tome_id, v.isbn13, s.tome_id, %s FROM volumes v
                                          JOIN series s USING(gcd_series_id) WHERE v.isbn13 IS NOT NULL""" % wcol):
        held_then.setdefault(isbn, set()).add(vid)
        if tid in lines or w in works:
            scope.append((vid, isbn))
    now = {}
    for vid, isbn in db.execute("SELECT tome_id, isbn13 FROM volumes WHERE isbn13 IS NOT NULL"):
        now.setdefault(isbn, set()).add(vid)
    present = {r[0] for r in db.execute("SELECT tome_id FROM volumes")}
    # the corrections round (2026-11-23): stage 6b held this volume's ISBN (a second copy of a sibling's, or
    # another market's group; build/isbn-held.tsv) -- the ISBN did not move, the duplicate was dropped
    held_now = {v for (v,) in cat.execute("SELECT entity_id FROM claim WHERE entity='volume' AND field='isbn_held'")}
    out = []
    for vid, isbn in scope:
        if vid in held_now:
            continue
        # the carry's duplicate holders are exempt only while THIS volume still holds the ISBN: a carry
        # duplicate whose ISBN left vid for the other holder is a move
        others = now.get(isbn, set()) - {vid}
        if vid in now.get(isbn, ()):
            others -= held_then.get(isbn, set())
        if vid in present and others:
            out.append((vid, isbn, sorted(others)))
    return sorted(out)


# ---- export fixes (2026-09-28; krcn-consumer-findings §3, §7, §8 "Solo Leveling") --------------------------
# E1: a carried line keeps is_main, its parent, its local_name and its aliases. The only allowances: a change a
# carried id redirect explains (the line's parent was retired into its new parent; a carried line of the same
# work, market and medium was retired into the group's current main line), and the alias losses listed here,
# one row per (line, alias) with its reason.
ALIAS_LOSS_OK = {
    # base drift, not KR/CN: the FR list-article article fix (tier0/build_corpus FR_LIST_ARTICLE, alias-fix
    # round) reads "Liste des tomes des Enquêtes de Kindaichi" as "Les Enquêtes de Kindaichi"; the carry
    # (opentome-2026-09-25) still has the broken "s Enquêtes..." form it replaces
    (t, a): "FR list-article fix (base drift): the broken 's Enquêtes' alias is replaced by 'Les Enquêtes'"
    for t in ("rl_5a9a8a726f29", "rl_f0e22cf59265", "rl_8c5a57d499cc")
    for a in ("s Enquêtes de Kindaichi", "s enqu tes de kindaichi")}
# base drift (2026-10-20): DNB corrected the German Reincarnation Damage Control line's pre-publication working
# title "Rückkehr in meine Welt" to the printed "Rückkehr in meinen Körper" (vols 1-2, ISBN 978-3-98950-266-6/-267-3)
ALIAS_LOSS_OK.update({
    ("rl_31140414f992", a): "DNB title fix (base drift): the working title 'Rückkehr in meine Welt' was never printed"
    for a in ("Reincarnation Damage Control - Rückkehr in meine Welt",
              "reincarnation damage control r ckkehr in meine welt")})
# base drift (2026-11-13): DNB's late-2022 re-page let the linker absorb Carlsen's one-volume "The Pawn's
# Revenge – 3rd Season" record into HAYABUSA's five-volume 3rd-season line (rl_9e8ed759862f), whose records
# spell the title in DNB's lower case; the line name and the work's German titles follow ("The pawn's revenge
# – 3rd season", like the 1st and 2nd season lines already did). Case only: the normalized forms consumers
# match on ("the pawn s revenge 3rd season") stay on both lines.
ALIAS_LOSS_OK.update({
    (t, a): "DNB re-page (base drift): the 3rd-season title's case follows the surviving HAYABUSA records; "
            "the normalized alias stays"
    for t, a in (("rl_0f652148e6d2", "The Pawn's Revenge"),
                 ("rl_0f652148e6d2", "The Pawn's Revenge – 3rd Season"),
                 ("rl_9e8ed759862f", "The Pawn's Revenge – 3rd Season"))})
# base drift (2026-11-24): the Kurogane split (tier0/work_identity.py's Japanese-article guard) gives Haruto
# Ikezawa's 2011 series its own work, so "Kurogane" now names two works and the export's ambiguity rule keeps the
# bare title off Kei Toume's English line (rl_1b66d4b8b80f); "Kurogane (manga)" and the normalized "kurogane manga"
# stay, and the line's own name still matches a "Kurogane" folder.
ALIAS_LOSS_OK.update({
    ("rl_44742178048c", "Sherlock Holmes"): "the review queue (2026-12-02): a second Korean Sherlock Holmes comic (Gim "
                                            "Eon-jeong / Choe U-bin) is its own work now; the bare title names two works"})
ALIAS_LOSS_OK.update({
    ("rl_1b66d4b8b80f", "Kurogane"): "Kurogane split (base drift): the bare title names two works now; the line's "
                                     "own name and its '(manga)' aliases stay"})
# the German Detektiv Conan fix (2026-12-01, tier0/dnb_link.py orig-alias+author): the German main line leaves the
# Police Academy Arc work (w_f93be21078ba) for Case Closed (w_7aeb11df130f) under its published id, and its titles
# with it; it takes Case Closed's ("Detective Conan", "Case Closed", ...)
ALIAS_LOSS_OK.update({
    ("rl_1396fa018ef9", a): "German Detektiv Conan fix: a Police Academy Arc title, not this line's work"
    for a in ("Detective Conan: Police Academy Arc", "Detective Conan: Police Academy Arc - Wild Police Story",
              "Detective Conan: Police Academy Arc Wild Police Story",
              "Detective Conan: Police Academy Arc – Wild Police Story", "Wild Police Story",
              "detective conan police academy arc", "detective conan police academy arc wild police story",
              "名探偵コナン 警察学校編 Wild Police Story")})
# Reviewed allowances for E1 (main / local_name / alias loss) and for same-name lines, keyed by the rule that consults
# them; each entry says why. Both emptied 2026-11-30 night: the Slime DE entries of that midday (the Ultra Edition
# reissue holding the main slot; its vol 6 announcement as a one-volume twin) resolved the same day -- the Ultra
# Edition marker (dnb_marc.EDITION), build_dnb.join_published_names and the lines.json link_work for the regular set
# record give the work one 31-volume regular main line under its published id and the reissue its vol 6.
MAIN_LOSS_OK = {
    # Solo Leveling (2026-12-30, reported by typ.null; tier0/comic_medium.py `listed`): the German comic reads manhwa now
    # that its work's second Korean "comic" is known to be the web novel, so the sequel stops being the main German manhwa
    # line -- it had been the only one of that medium -- and the work's bare titles go to the series itself
    "rl_0d5369548353": "Solo Leveling. Ragnarok (DE): the sequel; the main German manhwa line is Solo Leveling (rl_a6fdb4d1904a)",
    # DNB channel 4 (dnb_enumerate.fetch_children, 2026-12-01) completes an older German edition the two search channels
    # missed most of; it becomes the larger line and takes the main slot (the work aliases follow it)
    "rl_86b9ecb13592": "an older German edition of the work completed by DNB channel 4 (2 -> 19 volumes) takes main",
    "rl_eefd32c20868": "an older German edition of the work completed by DNB channel 4 (5 -> 7 volumes) takes main",
    # DNB channel 5 (dnb_enumerate.bridge_ebooks, 2026-12-01) fills the first German edition's volumes 3 and 4, which
    # DNB holds only as e-books; that edition (3 -> 5 volumes) outgrows the later 3-volume printing and takes main
    "rl_7b27e45fd77b": "a later German printing (3 volumes) yields main to the first edition completed by DNB channel 5",
    # the German review queue linked by hand (corrections/lines.json link_work, 2026-12-01): the work's main series
    # reaches the catalogue and takes the slot a sequel or a one-volume fragment held
    "rl_2a8fc21d2077": "the sequel Boruto: Two Blue Vortex (6 volumes) yields main to Boruto: Naruto Next Generations (20)",
    "rl_2d0c3320450b": "a one-volume fragment (vol. 9) of the 2020s Eden edition yields main to the complete first edition (18)",
    # the DNB parser round (2026-12-04, 245$n 'N.YYYY'): Egmont's regular 2004-07 Kaikan phrase edition (10 volumes)
    # reaches the catalogue and takes main from the one-volume 2010 special (renamed 'Kaikan phrase: special' in
    # corrections/lines.json); the work aliases follow main
    "rl_ad01e01038fd": "a one-volume special (2010) yields main to the regular German edition (10 volumes)",
}
NAME_DUP_OK = {
    # the complete first German edition of Eden (Egmont 2001-, 18 volumes, linked 2026-12-01) and the carried one-volume
    # fragment of the 2020s Egmont Manga edition both print the plain title; publisher and year tell them apart
    ("w_f5e21b85b182", "de", "manga", "eden"): "first edition (18 volumes) beside a one-volume fragment of the reissue",
    # three Carlsen editions of Akira all print the plain title: the 1991 colour edition (19 volumes), the 2000 six-volume
    # edition and the 2016 six-volume slipcase edition (linked 2026-12-02); publisher year and ISBNs tell them apart
    ("w_928d36906d17", "de", "manga", "akira"): "three Carlsen editions (1991, 2000, 2016) under one title",
    # Egmont's GTO (25 volumes) and Manga Cult's 2024 edition (joined 2026-12-02) both print the plain title
    ("w_17293e564bb1", "de", "manga", "gto"): "Egmont's edition and Manga Cult's 2024 edition under one title",
    # High School (Baljak, Jeon Sang-young / Kim Young-oh; a new_work of 2026-12-02): Tokebi's 2003-05 edition and the
    # 2007-08 nouvelle edition both print the plain title
    ("w_1fabf9386d08", "fr", "manhwa", "high school"): "Tokebi's first edition and the 2007-08 nouvelle edition",
    # Unbalance X2 (Lim Dall-young / Lee Soo-hyon): Tokebi's 2007-08 edition (linked 2026-12-02) beside the Samji run
    ("w_4b5546c2cf48", "fr", "manhwa", "unbalance x2"): "Tokebi's 2007-08 edition and the Samji 2009-10 edition",
}

# E3: carried lines whose orig_series_id may change, with the reason. Measured 2026-09-28 on the pipeline-order
# dry run (build/krcn-replay/exportfix): the comic-family origin rule only fills a line whose own medium has no
# origin line; one carried line gains one, 0 in a work with a Japanese line, 0 sibling-pick changes.
# Wikipedia refresh (2026-12-04): headings re-cased upstream; aliases compare case-insensitively
ALIAS_LOSS_OK.update({
    (t, a): "Wikipedia refresh: the heading was re-cased upstream (BEAST -> Beast, STORM BRINGER -> Storm Bringer); "
            "the re-cased name and its normalized form are the line's aliases now"
    for t, a in (("rl_05fb5e5c9921", "Bungo Stray Dogs: BEAST"), ("rl_a71a99cedc43", "Bungo Stray Dogs: BEAST"),
                 ("rl_6ec8b5ca6b65", "Bungo Stray Dogs: STORM BRINGER"))})
# the complete language links (2026-12-07, tier0/work_identity.py follows the API's continuation): two works gained
# an article they were always linked to, and a title with it.
#  * Mint na Bokura (w_47e65383ef44) was built from the French article alone; the English article names its lines
#    now. Case only ("Mint na bokura" -> "Mint na Bokura"): aliases compare case-insensitively, and the French
#    line keeps the French spelling as its local_name.
#  * Mermaid Melody Pichi Pichi Pitch (w_c3952fe7edf8) gained the German article's title "Mermaid Melody – Pichi
#    Pichi Pitch!", whose normalize() form "mermaid melody pichi pichi pitch" is a row now; the English title is
#    that row in another case, and the export keeps one row per case-insensitive form (the first inserted). The
#    lines' own names still carry the English title.
ALIAS_LOSS_OK.update({
    (t, a): "complete language links: " + why
    for t, a, why in (
        ("rl_89f6d008163f", "Mint na bokura", "the English article's spelling names the line now; case only"),
        ("rl_c869cc4a7301", "Mint na bokura", "the English article's spelling names the line now; case only"),
        ("rl_2de3c3f44bd2", "Mermaid Melody Pichi Pichi Pitch",
         "the German title's normalize() form is the row for this spelling now; case only"),
        ("rl_5608a4b1ffdd", "Mermaid Melody Pichi Pichi Pitch",
         "the German title's normalize() form is the row for this spelling now; case only"))})
# 4 Cut Hero (2026-12-07, corrections/aliases.json): the work was built from the English article about its publisher,
# the webtoon portal Lezhin Comics, and the portal's names were the line's aliases. Removed by hand; the line's
# former name "Lezhin Comics (4 Cut Hero)" stays an alias.
ALIAS_LOSS_OK.update({
    ("rl_2d5afbe36c9c", a): "4 Cut Hero: a name of the publisher's article, not of the series (corrections/aliases.json)"
    for a in ("Lezhin", "Lezhin Comics", "レジンコミックス")})
# List-article titles (2026-12-08, tier0/build_corpus.py work_title): three French list titles were cut in the wrong
# place and the stump shipped as an official title of the work on every one of its lines -- "Liste des volumes
# dérivés de One Piece" as "dérivés de One Piece", "Liste des chapitres et épisodes de Love Hina" / "... de Zero
# no tsukaima" as "et épisodes de ...", and "Liste des light novel de L'Odyssée de Kino" whole. They reduce to the
# work's title now ("One Piece", "Love Hina", "Zero no tsukaima", "L'Odyssée de Kino", each a row these lines
# carry), so the stump and its normalize() form are gone from the 17 lines that had them. None was a title of
# anything; each pair read on the build.
ALIAS_LOSS_OK.update({
    (t, a): "list-article titles: a wrongly cut French list title, never a title of the work; the work's title is the row now"
    for lines_, aliases_ in (
        (("rl_17f8f8585974", "rl_2a68c7e026fc", "rl_2d16d2001a3a", "rl_748142438bbf", "rl_aeb04cabdb54", "rl_b214dac3621c",
          "rl_d2eaf7c4f501"), ("dérivés de One Piece", "d riv s de one piece")),
        (("rl_3badfc0126ef", "rl_632780fb34e3", "rl_81568331cae2", "rl_9c4d7fd4c2a7"),
         ("et épisodes de Love Hina", "et pisodes de love hina")),
        (("rl_30d332fe89a9", "rl_bcb87405ec6a"), ("et épisodes de Zero no tsukaima", "et pisodes de zero no tsukaima")),
        (("rl_737f1af2119a", "rl_b465f62e4a82", "rl_e4118fdd7d29", "rl_f59b3ab2dab4"),
         ("Liste des light novel de L'Odyssée de Kino", "liste des light novel de l odyss e de kino")))
    for t in lines_ for a in aliases_})
# ... and Aria (w_8c959e9ce4ef): "Liste des chapitres et épisodes d'Aria" names the same work now, so the French
# article's headings name its Japanese lines too -- "ARIA" and "AQUA", as the books are styled. Case only (the line
# ids are unchanged): aliases compare case-insensitively.
ALIAS_LOSS_OK.update({
    (t, a): "list-article titles: the French article's heading names the line now (ARIA / AQUA); case only"
    for t, a in (("rl_2de9f0f99fc4", "Aria"), ("rl_e235fd2717f3", "Aria (Aqua)"))})
# (tome_id, old parent, new parent): a carried line newly parented under a line absent from the carry
PARENT_CHANGE_OK = {
    ("rl_4227d785071a", None, "rl_cd0da80837c7"): "Wikipedia refresh (2026-12-04): the OniAi main line was renamed "
        "'OniAi (Onii-chan dakedo ...)' -> 'OniAi' (rl_29e04dfae173 redirects to rl_cd0da80837c7); the Sakigake!! "
        "side story is now parented under it",
    ("rl_f5f489435ff2", "rl_a7008996bb59", "rl_38bcb5b19496"): "Pretty guardian Sailor Moon (DE): parented under the "
        "first German manga edition (DNB set 955283434, new 2026-12-27) instead of a set of art booklets",
}
ORIG_CHANGE_OK = {       # (tome_id, old orig tome_id, new orig tome_id): a later, different change still fails
    ("rl_273f63e59345", None, "rl_f120819d48a3"): "Omniscient Reader's Viewpoint (Physical publication), EN: tagged 'manga' upstream, its "
                       "Korean line 'manhwa' -- NULL -> the ko main line rl_f120819d48a3 (the EN manhwa line's "
                       "origin too); status NULL -> ongoing (line_status now has an origin)",
}
ORIG_CHANGE_OK.update({
    (t, "rl_fa46f2d45ddb", "rl_fd9c3f048e1f"): "German Detektiv Conan fix (2026-12-01): the line moves from the Police "
                                               "Academy Arc work to Case Closed, whose Japanese main line is its origin"
    for t in ("rl_1396fa018ef9",)})
ORIG_CHANGE_OK[("rl_5c9e69cddb21", "rl_f18bb234a143", "rl_76e138410b79")] = (
    "Princess princess + (DE): the Wikipedia refresh (2026-12-04) gives 'Princess Princess +' its own Japanese line "
    "rl_76e138410b79; the German edition of that volume now takes it as its origin instead of the main series")
ORIG_CHANGE_OK[("rl_d5f72482aae2", "rl_9ac62e07c593", "rl_e2f7bea8eb43")] = (
    "Solo Leveling (Roman web), FR Kbooks: the web novel, retagged manga -> novel (corrections/lines.json, 2026-12-02); "
    "its origin moves from the Korean comic line to the Korean novel line")
ORIG_CHANGE_OK[("rl_0d5369548353", None, "rl_9d87de331336")] = (
    "Solo Leveling: Ragnarok DE (linked 2026-12-02 under Solo Leveling as its sequel): new in its first build, the export "
    "leaves a new library line without the origin its carried siblings do not share; carried from the next build on, it "
    "takes the work's Korean manhwa line")
ORIG_CHANGE_OK[("rl_448068d556ce", "rl_eb1cf7fd3286", None)] = (
    "a German spin-off novel retagged light_novel (corrections/lines.json, 2026-12-01): it leaves its work's manga "
    "group, whose Japanese main line was its origin; the work has no Japanese light-novel line")
ORIG_CHANGE_OK[("rl_88a03f2f29e3", "rl_6f2da9c443f4", "rl_f1220f732dee")] = (
    "Peace maker (DE), the German edition of the original Peace Maker: its origin was the JP 'Peacemaker Kurogane' "
    "section of the Peace Maker work, which round C kind X (2026-12-06) merges into the Peacemaker Kurogane work; it "
    "now takes its own work's 'Peace Maker (Enix edition)', the original series corrections/lines.json #166 links it to")
ORIG_CHANGE_OK[("rl_fb1b8363081d", "rl_113a3b8d3e03", None)] = (
    "Rick and Morty: The Manga (EN): its 'origin' was the American comic's heading 'Uncollected issue' (one issue, "
    "#13, 2021), loaded as a Japanese line. corrections/excluded.json (2026-12-07, keep_lines) reduces the work to "
    "the manga, so that line leaves with the comic's collections and nothing Japanese is left to be an origin (the "
    "manga is an American original); status ongoing -> NULL with it")
ORIG_CHANGE_OK.update({
    (t, "rl_3a37ac5a7ba4", None): "a German Sailor Moon artbook set retagged artbook (corrections/lines.json, 2026-12-27): "
                                  "it leaves the manga group, whose Japanese main line was its origin"
    for t in ("rl_a7008996bb59", "rl_efd757dd72e9")})
ORIG_CHANGE_OK[("rl_a6fdb4d1904a", "rl_9ac62e07c593", "rl_9d87de331336")] = (
    "Solo Leveling (DE), the comic (typ.null, 2026-12-28): its origin was the Korean web novel's book list, loaded a second "
    "time as a comic; that line folds into the novel (tier0/comic_medium.py `listed`) and the German edition takes the "
    "Korean manhwa line, as the English and French ones do")
# E2: a bare language name is never an alias or a title (a LoC 880 kept its 240 $l: "멸망 이후의 세계. English",
# whose normalize() is 'english'). English, French and German forms.
LANG_NAMES = ("english", "korean", "chinese", "japanese", "french", "german",
              "anglais", "coréen", "chinois", "japonais", "français", "allemand",
              "englisch", "koreanisch", "chinesisch", "japanisch", "französisch", "deutsch")


def _norm(v):
    """to_mangarr.normalize (the C# Normalize mirror): lowercase, runs of non-[a-z0-9] -> one space."""
    return re.sub(r"[^a-z0-9]+", " ", (v or "").lower()).strip()


LANG_KEYS = set(LANG_NAMES) | {_norm(n) for n in LANG_NAMES}


def _cols(d, table):
    return {r[1] for r in d.execute("PRAGMA table_info(%s)" % table)}


def _lines(d):
    """{tome_id: row} of an artifact's series (a column the file lacks reads NULL) + {alias rows by tome_id}."""
    have = _cols(d, "series")
    pick = ["gcd_series_id", "tome_id"] + [c if c in have else "NULL" for c in
                                           ("tome_work_id", "country", "is_main", "parent_series_id", "local_name",
                                            "orig_series_id", "medium")]
    rows = d.execute("SELECT %s FROM series" % ", ".join(pick)).fetchall()
    tome = {r[0]: r[1] for r in rows}
    out = {r[1]: {"work": r[2], "market": r[3], "is_main": r[4], "parent": tome.get(r[5]), "local_name": r[6],
                  "orig": tome.get(r[7]), "medium": r[8]} for r in rows if r[1]}
    aliases = {}
    if _cols(d, "series_alias"):
        for t, a in d.execute("SELECT s.tome_id, a.alias FROM series_alias a JOIN series s USING(gcd_series_id)"):
            aliases.setdefault(t, set()).add(a)
    return out, aliases


def _redirect(d):
    try:
        red = dict(d.execute("SELECT old_tome_id, new_tome_id FROM id_redirect"))
    except sqlite3.OperationalError:
        return {}, lambda t: t

    def final(t):
        seen = set()
        while t in red and t not in seen:
            seen.add(t)
            t = red[t]
        return t
    return red, final


def missing_pre_lines(db, pre):
    """Fixture line ids neither a series of this artifact nor resolving, through its id_redirect, by a merge or
    a correction (never a retirement) to one. Heading cleanup (2026-09-29): five krcn_lines_pre.json ids were
    heading lines ("Wind Breaker (Médias)", "Solo Leveling (Roman web)", ...) folded into the real line."""
    have = {r[0] for r in db.execute("SELECT tome_id FROM series")}
    try:
        red = {o: (n, r) for o, n, r in db.execute("SELECT old_tome_id, new_tome_id, reason FROM id_redirect")}
    except sqlite3.OperationalError:
        red = {}
    out = []
    for t in pre:
        cur, seen = t, set()
        while cur not in have and cur in red and red[cur][1] in ("duplicate_merge", "correction") and cur not in seen:
            seen.add(cur)
            cur = red[cur][0]
        if cur not in have:
            out.append(t)
    return out


def retagged_lines(cat):
    """Lines stage 4b2 (tier0/comic_medium.py) retagged in place: the catalogue's meta.comic_medium flips."""
    try:
        return {r for r, _ in json.loads(cat.execute("SELECT value FROM meta WHERE key='comic_medium'").fetchone()[0])["flips"]}
    except (sqlite3.OperationalError, TypeError, ValueError, KeyError):
        return set()


def rehomed_lines(db):
    """Lines round C kind X moved onto another work, ids kept (tier0/round_c_merge.py; artifact meta round_c_rehomed)."""
    try:
        return {r[0] for r in json.loads(db.execute("SELECT value FROM meta WHERE key='round_c_rehomed'").fetchone()[0])}
    except (sqlite3.OperationalError, TypeError, ValueError, IndexError):
        return set()


def carried_regressions(db, C, retagged=(), rehomed=()):
    """E1: carried lines (present in the carry C and in this artifact) that lost is_main, lost local_name or
    alias rows, or whose parent is now a line absent from the carry. -> [(tome_id, what, detail)].
    `retagged`: lines stage 4b2 moved into another medium's group (retagged_lines), where a larger line can be
    main -- their lost is_main and work aliases are explained (King of Hell DE, ORV's physical EN line).
    `rehomed`: lines round C kind X moved onto another work (rehomed_lines): another work's group, main line,
    titles and local name -- their lost is_main, local_name and work aliases are explained."""
    A, a_al = _lines(db)
    K, c_al = _lines(C)
    red, final = _redirect(db)
    # Alternative titles that are titles (2026-12-01): a newer alias policy (meta alias_policy; absent = 1)
    # explains, once, the rows it drops -- a row the carry held as kind alias or official (redirect junk,
    # raw page names), or the normalize() form of a row the line still carries. A lost kind-line row is a
    # line's own name and never explained. The next build carries this policy and is strict again.
    bump = _alias_policy(db) > _alias_policy(C)
    c_kind = {}
    if bump and _cols(C, "series_alias") and "kind" in _cols(C, "series_alias"):
        c_kind = {(t_, x_): k_ for t_, x_, k_ in C.execute(
            "SELECT s.tome_id, a.alias, a.kind FROM series_alias a JOIN series s USING(gcd_series_id)")}

    def policy_explains(t_, x_):
        if not bump:
            return False
        if c_kind.get((t_, x_)) in ("alias", "official"):
            return True
        # a derived row of a row the line still carries: its normalize() form, or a subtitle-cut head (policy 3 drops
        # heads two works share; a head inherits its source's kind, line included) or that head's normalize() form
        for y in a_al.get(t_, set()):
            if y == x_:
                continue
            if _ascii_normalize(y) == x_:
                return True
            for h in _heads(y):
                if h == x_ or _ascii_normalize(h) == x_:
                    return True
        return False
    # explained (review fix): a carried line of the SAME (work, market, medium) group was retired and its redirect
    # resolves to the group's current main line -- the successor took the group's main slot. A redirect pointing
    # anywhere else explains nothing.
    group = lambda x: (x["work"], x["market"], x["medium"])
    successors = collections.defaultdict(set)
    for o in red:
        if o in K:
            successors[group(K[o])].add(final(o))
    main_now = collections.defaultdict(set)
    for t_, a_ in A.items():
        if a_["is_main"] == 1:
            main_now[group(a_)].add(t_)
    # explained (2026-11-26, the main-line tie-break): the slot went to a CARRIED sibling of the same group whose
    # first dated volume shipped earlier -- the original run over the sequel or reissue the id order had picked.
    # A slot lost to a later-shipped or undated line is still a regression.
    vcols = _cols(db, "volumes")
    first = dict(db.execute("""SELECT s.tome_id, MIN(v.release_date) FROM volumes v JOIN series s USING(gcd_series_id)
                               WHERE v.release_date IS NOT NULL AND v.release_date_precision IN ('day','month')
                               GROUP BY s.tome_id""")) \
        if {"release_date", "release_date_precision", "gcd_series_id"} <= set(vcols) else {}

    def earlier_sibling(t, c):
        mine = first.get(t)
        return any(m in K and first.get(m) and (mine is None or first[m] < mine)
                   for m in main_now[group(c)] if m != t)

    out = []
    for t, c in sorted(K.items()):
        a = A.get(t)
        if a is None:
            continue                # retired / redirected: run_ids' rules own it
        explained = bool(successors[group(c)] & main_now[group(c)]) or \
            (c["is_main"] == 1 and a["is_main"] != 1 and earlier_sibling(t, c)) or t in MAIN_LOSS_OK
        regrouped = t in retagged or t in rehomed
        if c["is_main"] == 1 and a["is_main"] != 1 and not (explained or regrouped):
            out.append((t, "is_main lost", ""))
        if a["parent"] and a["parent"] != c["parent"] and a["parent"] not in K and \
                not (c["parent"] and final(c["parent"]) == a["parent"]) and \
                (t, c["parent"], a["parent"]) not in PARENT_CHANGE_OK:
            out.append((t, "parent is a line absent from the carry", "%s -> %s" % (c["parent"], a["parent"])))
        if c["local_name"] and not a["local_name"] and not (explained or t in rehomed):
            out.append((t, "local_name lost", c["local_name"]))
        # a name the heading-cleaner fix corrected, and the rows derived from it (its normalize() form)
        fixed = {x for x in c_al.get(t, set()) if any(_corrected_heading(x, y) for y in a_al.get(t, set()))}
        fixed |= {_ascii_normalize(x) for x in fixed}
        # the same text in other capitals (2026-12-13): the export keeps one row per lower-cased text (to_mangarr's
        # `seen`) and lookups ignore case, so the capitals that ship follow the order of the line's candidates -- a
        # new title without the hyphen takes the row a hyphenated title's normalize() form held. Not a lost row.
        still = {y.lower() for y in a_al.get(t, set())}
        lost = sorted(x for x in c_al.get(t, set()) - a_al.get(t, set())
                      if (t, x) not in ALIAS_LOSS_OK and not policy_explains(t, x) and x not in fixed
                      and x.lower() not in still)
        if lost and not (explained or regrouped):
            out.append((t, "alias rows lost", "%d %s" % (len(lost), lost[:4])))
    return out


_ORDINAL = re.compile(r"(^|\()(?:\d+|[IVX]+)(?:er|re|e|de|d|nd|ème)(?: [^():]*)? : ")


def _corrected_heading(was, now):
    """`now` is the name `was` became through the heading-cleaner fix (2026-12-01, tier0/release_lines._clean_heading):
    the trim's cut parentheses restored ("<w> (<arc> (<romaji>)" -> "...))"), or the French ordinal it deleted put
    back ("<w> (: <arc>)" -> "<w> (1re partie : <arc>)", the bare heading ": <arc>" -> "1re partie : <arc>").
    Self-limiting: no carried name is cut once this ships."""
    if was.count("(") != was.count(")") and now.count("(") == now.count(")"):
        return re.sub(r"[()]", "", was) == re.sub(r"[()]", "", now)
    return ("(: " in was or was.startswith(": ")) and _ORDINAL.sub(r"\1: ", now) == was


def _alias_policy(d):
    """meta alias_policy of an artifact (to_mangarr.ALIAS_POLICY); 1 for an artifact without one."""
    try:
        row = d.execute("SELECT value FROM meta WHERE key='alias_policy'").fetchone()
        return int(row[0]) if row else 1
    except (sqlite3.OperationalError, TypeError, ValueError):
        return 1


def _heads(title):
    """to_mangarr.heads(), byte for byte: the subtitle-stripped forms ('Frieren: Beyond ...' -> 'Frieren')."""
    t = (title or "").strip()
    out = []
    for sep in (":", " -", " –", ","):
        if sep in t:
            head = t.split(sep)[0].strip()
            if len(head) > 2:
                out.append(head)
    return out


def _ascii_normalize(value):
    """to_mangarr.normalize(), byte for byte: lowercase, non-[a-z0-9] runs to one space, trimmed."""
    out, pending = [], False
    for ch in (value or "").lower():
        if ch.isalnum() and ord(ch) < 128:
            if pending and out:
                out.append(" ")
            pending = False
            out.append(ch)
        else:
            pending = True
    return "".join(out).strip()


def carried_orig_changes(db, C, listed=None):
    """E3: carried lines whose orig_series_id (compared by tome_id) changed, outside `listed` (default
    ORIG_CHANGE_OK, keyed (tome_id, old orig, new orig)) and not explained by a redirect of the old origin.
    -> [(tome_id, old, new, work)]."""
    listed = ORIG_CHANGE_OK if listed is None else listed
    A, _ = _lines(db)
    K, _ = _lines(C)
    _, final = _redirect(db)
    # explained (2026-11-26, the main-line tie-break): the origin moved from one carried line to another of
    # the same (work, market, medium) group that is main now and shipped earlier -- the licensed line
    # follows its origin market's main line, and that slot went to the original run.
    first = dict(db.execute("""SELECT s.tome_id, MIN(v.release_date) FROM volumes v JOIN series s USING(gcd_series_id)
                               WHERE v.release_date IS NOT NULL AND v.release_date_precision IN ('day','month')
                               GROUP BY s.tome_id""")) \
        if {"release_date", "release_date_precision", "gcd_series_id"} <= _cols(db, "volumes") else {}
    group = lambda x: (x["work"], x["market"], x["medium"])

    def followed_main(old, new):
        return old in K and new in K and new in A and A[new]["is_main"] == 1 and group(K[old]) == group(K[new]) \
            and first.get(new) and (first.get(old) is None or first[new] < first[old])

    return [(t, c["orig"], A[t]["orig"], c["work"]) for t, c in sorted(K.items())
            if t in A and A[t]["orig"] != c["orig"] and (t, c["orig"], A[t]["orig"]) not in listed
            and not (c["orig"] and final(c["orig"]) == A[t]["orig"])
            and not followed_main(c["orig"], A[t]["orig"])]


def language_name_rows(db, cat=None):
    """E2: aliases, series names, local names (and the catalogue's work titles) that are only a language
    name, raw or normalized. -> [(where, tome_id | work id, value)]."""
    bad = lambda v: (v or "").strip().lower() in LANG_KEYS or _norm(v) in LANG_KEYS
    out = []
    if _cols(db, "series_alias"):
        out += [("series_alias", t, a) for t, a in db.execute(
            "SELECT s.tome_id, a.alias FROM series_alias a JOIN series s USING(gcd_series_id)") if bad(a)]
    have = _cols(db, "series")
    for col in ("name", "local_name"):
        if col in have:
            out += [(col, t, v) for t, v in db.execute("SELECT tome_id, %s FROM series" % col) if bad(v)]
    if cat is not None:
        out += [("work_title", w, v) for w, v in cat.execute("SELECT work_id, title FROM work_title") if bad(v)]
    return sorted(out)


if __name__ == "__main__":
    fails = run(sys.argv[1])
    if len(sys.argv) > 2:
        print("\n  -- German (DNB) rules, catalogue %s --" % sys.argv[2])
        run_dnb(sys.argv[1], sys.argv[2])
        run_link_work(sys.argv[2])
        run_krcn_hand(sys.argv[2])
        run_line_volume_values(sys.argv[1], sys.argv[2])
        print("\n  -- KR/CN rules (licence, R6, provenance, dates, works, ids, fixtures) --")
        run_krcn(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 and sys.argv[3] else None)
        print("\n  -- release lists (whose page, which fields, which licence) --")
        run_release_lists(sys.argv[1], sys.argv[2])
        print("\n  -- Media Arts Database (which volumes, which fields, months only) --")
        run_madb(sys.argv[1], sys.argv[2])
    if len(sys.argv) > 3 and sys.argv[3] and os.path.exists(sys.argv[3]):
        print("\n  -- ids, carried artifact %s --" % sys.argv[3])
        run_ids(sys.argv[1], sys.argv[3])
    print()
    if fails:
        print(f"{len(fails)} contract rule(s) FAILED: {fails}")
        sys.exit(1)
    print("artifact contract ok")
