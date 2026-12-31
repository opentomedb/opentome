"""Export OpenTome -> a Mangarr-shaped artifact (drop-in for manga-metadata.sqlite).

Mangarr's `series` table is already one row per RELEASE LINE, which is the same
model OpenTome converged on independently, so the mapping is close to direct:

    opentome.release_line  ->  series
    opentome.volume        ->  volumes
    opentome.work_title    ->  series_alias      (localized-title matching)
    opentome.composition   ->  volumes.composition   (contains='volume' ONLY)

Two constraints come from the C# models, not from SQLite:

  * GcdSeries.GcdSeriesId is `int`  -> series ids must be stable INTEGERS.
    They are hash-derived and recorded in `id_map`, so a rebuild reuses existing
    ids and only new lines get new ones. Sequential numbering was rejected: it
    renumbers everything after an insertion, which the ID contract forbids.

  * GcdVolume.VolumeNumber is `int` -> fractional (7.5) and label volumes
    (SP, Ex3, Side Story) cannot be represented. They are NOT dropped silently:
    they go to `volumes_special`, which today's C# ignores and a later version
    can read, and the count is written to `meta`.

Three lessons from the first export, each measured against the live library
(docs/cleanup-v2.md):

  * `composition` means "the ORIGINAL volumes this volume contains" to the C#
    (an omnibus list). The first export wrote CHAPTER lists into it, which
    flagged every well-documented main line as an omnibus and made Mangarr
    prefer spin-offs over main lines (Attack on Titan -> "Before the Fall").
    Chapters now go to their own column; composition carries volumes only.
  * Work-level titles were attached as aliases to EVERY line of the work, so
    "Attack on Titan" answered 43 series. Only a work's MAIN line per market
    carries the work's titles; sub-lines carry their own name.
  * Year- and month-precision dates were emitted as bare '2019' / '2019-04',
    which .NET parses as 1 January / 1 April. Only day-precision dates are
    emitted as `release_date`; the coarse value and its precision travel in
    separate columns the C# can adopt later.
"""
import collections, hashlib, json, os, re, sqlite3, sys, datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tier0"))
sys.path.insert(0, os.path.join(ROOT, "tier2"))
from build_corpus import work_title, FR_LIST_ARTICLE, CONTRACTED_ARTICLE
from release_lines import GENERIC, HELD
from corrections import load_aliases, load_alias_removals, load_exclusions, removed_lines, NO_COVER
from line_status import line_status, thick_books, has_holes, held_extent, house, one_edition, KEPT_UP_MARKETS
sys.path.insert(0, os.path.join(ROOT, "export"))
from display_names import plan_names, lookup_holds, _family, DISAMBIG

# Round C (spec 2026-10-02 §2): write display names for lines (ids and every name-based decision keep the
# pipeline name). False reproduces an export without round C.
DISPLAY_NAMES = True


def _build(name):
    """Default build-output path. Never /tmp: macOS cleaned it and destroyed a
    fully-built catalogue. Outputs belong beside the cache, inside the repo."""
    d = os.path.join(ROOT, "build")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, name)


NOW = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
TODAY = datetime.date.fromisoformat(NOW[:10])
# A volume title that only repeats the number says nothing the number does not.
NUMBER_ONLY_TITLE = re.compile(r"^\s*(?:vol(?:ume)?\.?\s*|tome\s*|band\s*)?\d+\s*$", re.I)
# Unstripped wiki/HTML syntax that never belonged in a title in the first place. A
# lone '<' or '>' is left alone -- both Japanese titles ('新たな恋敵<ライバル>',
# '境界線上のホライゾンI<上>') and English ones ('1933 <First> The Slash') legitimately
# use them; only a real tag (an opener the pipeline knows, or ANY closer) is markup.
MARKUP_TITLE_RE = re.compile(r"\{\{|\}\}|\[\[|\]\]|<ref|<br|<!--|<ruby|</", re.I)
# Kana, CJK ideographs, hangul -- the scripts a non-origin-market reader cannot use.
NATIVE_SCRIPT_RE = re.compile(r"[぀-ヿ㐀-鿿가-힯]")
# series_name, optionally followed by a bracketed qualifier ("(Light Novel)" --
# 2026-09-23 follow-up: "Mushoku Tensei: Jobless Reincarnation (Light Novel) Vol.
# 14" survived this check because nothing sat between the name and the separator),
# a separator (punctuation or plain whitespace), an optional vol/tome/band word,
# and a volume number -- i.e. nothing the row's own volume_number column doesn't
# already say.
_REDUNDANT_SUFFIX = r"(?:\s*\([^)]*\))?(?:\s*[:\-–,])?\s*(?:(?:vol(?:ume)?\.?|tome|band)\s*)?\d+"
# The English wiki's LicensedTitle often carries the series name and volume number
# AHEAD OF the real subtitle ("Sword Art Online 1: Aincrad", "Sword Art Online, Vol.
# 1: Aincrad") -- Task 7's spot check. Strip that lead-in so what's left is just the
# subtitle; a final separator + whitespace + non-empty remainder is required, so a
# title that is ONLY the series name and number (no subtitle after it) is left alone
# here and falls through to the redundant-suffix check below instead.
_PREFIX_LEAD_IN = r"[\s:,\-–—]*(?:(?:vol(?:ume)?\.?|tome|band)\s*)?\d+\s*[:\-–—]\s+(.+)$"


def _collapse_ws(s):
    return re.sub(r"\s+", " ", (s or "").strip())


def title_for_export(title, series_name, native_script_ok, drops=None, trusted=False):
    """The title to bind to an exported volume, or None when it is noise: absent,
    unparsed wiki markup, a script this market's readers cannot use, or a restatement
    of the series name and volume number the row's own columns already carry. `drops`
    (a Counter), when given, is incremented with the reason a title was rejected.
    Per-market title selection is a tier-0 concern -- this only filters what tier-0
    already produced for THIS line's market.
    `trusted` marks a hand-checked correction (corrections/*.json -> override): it keeps
    the hygiene rejects (markup, number-only -- the gate enforces those on every row) but
    skips the lossy transforms (wrong-script, prefix strip, redundant), so a corrected
    title round-trips to the artifact exactly as written."""
    def drop(reason):
        if drops is not None:
            drops[reason] += 1
        return None
    if not title:
        return None
    if NUMBER_ONLY_TITLE.match(title):
        return drop("number_only")
    if MARKUP_TITLE_RE.search(title):
        return drop("markup")
    if trusted:
        return title
    if not native_script_ok and NATIVE_SCRIPT_RE.search(title):
        return drop("wrong_script")
    name = _collapse_ws(series_name)
    if name:
        m = re.match(r"^" + re.escape(name) + _PREFIX_LEAD_IN, _collapse_ws(title), re.I)
        if m:
            title = m.group(1)
            if drops is not None:
                drops["prefix-stripped"] += 1
            if NUMBER_ONLY_TITLE.match(title):
                return drop("number_only")      # "Series 5: 1" -> "1" says nothing either
    if name and re.match(r"^" + re.escape(name) + r"(?:" + _REDUNDANT_SUFFIX + r")?$",
                          _collapse_ws(title), re.I):
        return drop("redundant")
    return title


MARKET_LANG = {"JP": "ja", "EN": "en", "FR": "fr", "DE": "de", "KR": "ko",
               "IT": "it", "ES": "es", "BR": "pt-BR", "CN": "zh", "TW": "zh-TW",
               "HK": "zh-HK"}

# Module level (2026-09-23 follow-up) so pick_origin is independently testable and
# a corrections-driven medium override (tier2/corrections.py) can be exercised
# without a database: originally a closure inside export(), which meant the only
# way to test it was a full export run.
ORIGIN = ("JP", "KR", "CN", "TW")
# A medium hint decides the origin market before falling back to the fixed
# JP>KR>CN>TW order: that fixed order picked JP as the origin for a Korean manhwa
# that ALSO has a Japanese edition (Saver, Warlord) and for Denma (a manga) --
# their KO line then pointed at its own JA translation as "the origin" and
# inherited a licensed-line status backwards (Warlord read 'stalled'). See
# pick_origin() below.
MEDIUM_ORIGIN_HINT = {"manhwa": ("KR",), "webtoon": ("KR",), "manhua": ("CN", "TW")}
# One comic family for the ORIGIN lookup only (export fixes E3, 2026-09-28): a line whose own medium has no
# origin line looks for one among these mediums -- a German manhwa line finds its Korean line tagged 'manga'
# upstream (King of Hell, Unbalance X2, Biao Ren). A same-medium origin always wins; is_main, parents and
# aliases stay per medium.
COMIC_FAMILY = ("manga", "manhwa", "manhua")


_PREFIX_LABEL = re.compile(r"^([A-Za-z]+) ?(\d*)$")


def prefix_run(numbers):
    """-> {label: n} when a line's volume numbers are one labelled run and nothing else: "Ex, Ex2 ...
    Ex6" (Re:Zero Ex), "APPEND1..5" -- a bare prefix is 1, and the numbers are exactly 1..n. Such a
    line otherwise exports no readable volume at all (every label goes to volumes_special, which
    Mangarr does not read). Anything else -> {}: a line with a plain-numbered volume keeps its
    specials as specials, and a single label, a gap or two prefixes is not a run."""
    labels = [str(n).strip() for n in numbers]
    matches = [_PREFIX_LABEL.match(l) for l in labels]
    if len(labels) < 2 or not all(matches) or len({m.group(1).lower() for m in matches}) != 1:
        return {}
    run = {l: int(m.group(2) or 1) for l, m in zip(labels, matches)}
    return run if sorted(run.values()) == list(range(1, len(labels) + 1)) else {}


def pick_chapters(lists):
    """{volume number: its chapter lists, in the order they were stored} -> {volume number: one list}.

    A Japanese volume can have a list from the English article and one from the French article's original slot.
    Over a line's whole run, the choice that leaves the most lists without a hole and the most volumes going on
    where the volume before ends; on a tie a list that holds all of another, then the one stored first."""
    def whole(a):
        return all(float(y) - float(x) <= 1 for x, y in zip(a, a[1:]))

    def goes_on(a, b):
        return bool(a and b) and float(a[-1]) < float(b[0]) and int(float(b[0])) - int(float(a[-1])) <= 1

    best, before = {}, None         # best: {index of the list: (score, -rank, the lists chosen so far)}
    for n in sorted(lists):
        options = sorted(lists[n], key=lambda a: -sum(set(b) < set(a) for b in lists[n])) or [[]]   # stable: stored order
        here = {}
        for rank, a in enumerate(options):
            def after(prev):
                score, ranks, path = prev
                follows = bool(path) and before == n - 1 and goes_on(path[-1], a)
                return score + whole(a) + follows, ranks - rank, path + [a]
            here[rank] = max((after(p) for p in (best.values() or [(0, 0, [])])), key=lambda t: t[:2])
        best, before = here, n
    chosen = max(best.values(), key=lambda t: t[:2])[2] if best else []
    return dict(zip(sorted(lists), chosen))


def pick_cover(claims, market):
    """-> (cover_url, cover_source) from a volume's cover claims {source: url}. A picked cover
    (corrections/volumes.json) wins; NO_COVER there removes a wrong one -- no cover beats a
    wrong one, and the reader falls back to its own. Else openBD on a JP volume, else the one
    ISBN lookup."""
    src = ("correction" if "correction" in claims else
           "openbd" if market == "JP" and "openbd" in claims else
           next(iter(claims), None))
    if src is None or claims[src] == NO_COVER:
        return None, None
    return original_cover_url(claims[src]), src


def shared_cover_ids(rows):
    """rows: (tome_id, isbn13, cover_url, cover_source) of the exported volumes -> the tome_ids whose looked-up
    cover is not their own: a volume shipping no ISBN (the ISBN that found the picture was held as another
    volume's repeat), or a picture more than one ISBN is answered with (an Open Library mix-up; which one is
    right is unknown). No cover beats a wrong one. A picked cover (correction) always stays."""
    isbns = collections.defaultdict(set)
    for _t, isbn, url, src in rows:
        if url and src != "correction" and isbn:
            isbns[url].add(isbn)
    return {t for t, isbn, url, src in rows if url and src != "correction" and (not isbn or len(isbns[url]) > 1)}


OL_SIZED = re.compile(r"^(https?://covers\.openlibrary\.org/b/(?:id|isbn|olid)/[^/]+)-[SML]\.jpg$")


def original_cover_url(url):
    """An Open Library cover URL at its original upload size: the -S/-M/-L variants are scaled copies
    (-L caps at 500 px tall; a 300x450 poster shown at 250 CSS px is soft on any 2x display), and the
    unsuffixed id URL serves the upload itself -- never smaller than -L, and 849x1200 for one of three
    checked, >= 600 px wide for 20 of 40 covers of a real library (2026-11-28). Other hosts untouched."""
    m = OL_SIZED.match(url or "")
    return m.group(1) + ".jpg" if m else url


def pick_origin(medium, markets, first_dated_by_market):
    """The market a work's ORIGINAL edition is in, for one (work, medium):
    1. a medium hint (manhwa/webtoon -> KR; manhua -> CN, then TW) -- these two
       are unconditional: a Korean/Chinese label on the medium itself is a
       stronger signal than any recorded date;
    2. otherwise (medium has no hint, e.g. plain 'manga' -- 'prefer JP' falls out
       of this step on its own, since JP is what usually shipped first) the
       ORIGIN candidate whose main line's first dated volume is earliest;
    3. the old fixed JP>KR>CN>TW order, when no candidate has a usable date.
    Step 2, not a hard JP default, is why: Saver and Warlord (both manhwa) are
    caught by step 1, but Denma is tagged plain 'manga' upstream, so it depends on
    step 2 -- and even there its JP line's first PRINT date (2008/2010) predates
    its KR line's first PRINT date (2015, a late collected edition; the original
    web serialization has no volume-level date in this data), so Denma's ko line
    still resolves to a ja origin -- UNLESS a corrections/lines.json medium
    override (tier2/corrections.py) has retagged its lines 'manhwa', which routes
    it through step 1 instead. Flagged, not hidden: hard-coding one title's id
    here would be exactly the kind of un-generalizable special case this
    pipeline avoids -- see the fix-round-2 report."""
    for m in MEDIUM_ORIGIN_HINT.get(medium, ()):
        if m in markets:
            return m
    dated = [(d, m) for m in ORIGIN if m in markets
             for d in [first_dated_by_market.get(m)] if d]
    if dated:
        # A tie on date falls back to the documented JP>KR>CN>TW order, not an
        # alphabetical one ("CN" < "JP" would otherwise win the tie wrongly).
        return min(dated, key=lambda dm: (dm[0], ORIGIN.index(dm[1])))[1]
    return next((m for m in ORIGIN if m in markets), None)


def origin_markets(markets_of, main_of, first_dated_of):
    """-> (origin_of {(work, medium): market or None}, family_origin {(work, medium)}): pick_origin per
    (work, medium) over the markets its lines are in, each dated by that market's main line; a comic
    medium with no origin of its own looks across COMIC_FAMILY (E3) and is recorded in family_origin.
    markets_of {(work, medium): {market}}; main_of {(work, market, medium): line id}; first_dated_of
    {line id: earliest day/month-precision release date}. Module level (heading cleanup, 2026-09-29) so
    stage 4b2 (tier0/comic_medium.py) uses the same pick_origin over an approximation of the export's
    main lines (comic_medium's main_of lacks the export's held_back/new_lib rule and uses pre-5b names)."""
    origin_of, family_origin = {}, set()
    for (wid, medium), ms in markets_of.items():
        first_by_market = {m: first_dated_of.get(main_of.get((wid, m, medium))) for m in ms}
        origin_of[(wid, medium)] = pick_origin(medium, ms, first_by_market)
        if origin_of[(wid, medium)] is None and medium in COMIC_FAMILY:
            # no origin line in its own medium: the comic family's markets (E3). The family's main line per
            # market dates it: the same medium first, then COMIC_FAMILY order.
            fam = {m: next(main_of[(wid, m, g)] for g in (medium,) + COMIC_FAMILY if (wid, m, g) in main_of)
                   for f in COMIC_FAMILY for m in markets_of.get((wid, f), ())}
            om = pick_origin(medium, set(fam), {m: first_dated_of.get(r) for m, r in fam.items()})
            if om is not None:
                origin_of[(wid, medium)] = om
                family_origin.add((wid, medium))
    return origin_of, family_origin


# Alternative titles that are titles (2026-12-01). The version of the alias rules, written to meta so the
# carried-lines gate (test_artifact.carried_regressions) can explain, once, the rows a newer policy drops:
#   1  every title and its normalize() form, same kind; raw Wikipedia page names beside their cleaned form
#   2  normalize() forms are kind 'search'; a raw page name ships only as its cleaned form; redirects to a
#      section or with a non-medium qualifier are no aliases (tier0/main_titles.redirect_title)
#   3  a subtitle-cut head two works produce goes to neither ("Transformers"); a normalize() form of a single
#      character is no search key ("3" from ルパン3世)
ALIAS_POLICY = "3"


def normalize(value):
    """Byte-for-byte mirror of GcdMetadataService.Normalize() in the C#:
    lowercase, collapse every run of non-[a-z0-9] to a single space, trim.

    Mangarr queries `series_alias WHERE alias = @n` with the NORMALIZED form of
    a folder name. Storing only raw titles meant those queries never hit, which
    is why the first export matched fewer series than the hand-curated artifact
    it was meant to replace -- despite holding far more data."""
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


def heads(title):
    """Subtitle-stripped forms: 'Frieren: Beyond Journey's End' -> 'Frieren'."""
    t = (title or "").strip()
    out = []
    for sep in (":", " -", " –", ","):
        if sep in t:
            head = t.split(sep)[0].strip()
            if len(head) > 2:
                out.append(head)
    return out


def variants(title, with_heads=True):
    """Alias forms a real folder name might take. Deterministic order: the
    old set-based version flipped case forms between runs with the hash seed
    and produced thousands of spurious artifact diffs."""
    t = (title or "").strip()
    if not t:
        return []
    out = {t, normalize(t)}
    if with_heads:
        for head in heads(t):
            out.add(head)
            out.add(normalize(head))
    return sorted(x for x in out if x)


SCHEMA = """
PRAGMA user_version = 2;
CREATE TABLE IF NOT EXISTS series (
    gcd_series_id INTEGER PRIMARY KEY, name TEXT NOT NULL, year_began INTEGER,
    publisher TEXT, language TEXT, country TEXT,
    is_omnibus INTEGER NOT NULL DEFAULT 0, volume_count INTEGER NOT NULL DEFAULT 0,
    status TEXT, orig_series_id INTEGER,
    anilist_id INTEGER, mangaupdates_id INTEGER, mangadex_id TEXT,
    mal_id INTEGER,              -- AniList's idMal for anilist_id, every line that carries one (2026-11-28, resolve_anilist.py --mal-ids)
    -- OpenTome additions (ignored by a C# that names its columns explicitly)
    medium TEXT,                 -- manga | light_novel | manhwa | novel | ...
    dated_count INTEGER NOT NULL DEFAULT 0,   -- integer volumes with a day-precision date
    is_main INTEGER NOT NULL DEFAULT 0,       -- the work's main line for this market
    tome_id TEXT,                -- OpenTome release-line id  (public contract)
    tome_work_id TEXT,           -- OpenTome work id
    parent_series_id INTEGER,    -- the series this arc / spin-off line belongs to (collections)
    author TEXT,                 -- the work's author, first name of the tier-0 claim (2026-09-20)
    -- DISPLAY ONLY (2026-09-24): an AniList id for a cover/synopsis where anilist_id IS NULL,
    -- never a binding, never an alias source (export/resolve_anilist.py display())
    display_anilist_id INTEGER,
    display_anilist_via TEXT,    -- parent | medium
    -- Preferred Edition (2026-09-24): the line's title in its own language (to_mangarr.local_name_for)
    local_name TEXT);
CREATE TABLE IF NOT EXISTS volumes (
    id INTEGER PRIMARY KEY, gcd_series_id INTEGER NOT NULL REFERENCES series(gcd_series_id),
    volume_number INTEGER NOT NULL, title TEXT, release_date TEXT,
    isbn13 TEXT, isbn10 TEXT, page_count INTEGER, composition TEXT,
    release_date_precision TEXT, release_date_raw TEXT, volume_chapters TEXT,
    tome_id TEXT,
    cover_url TEXT, cover_source TEXT,      -- looked up by THIS edition's ISBN; never hosted
    -- 2026-09-24 (DNB): which milestone release_date_raw is -- published | on_sale | projected
    -- (a planned month from an announcement, never a publication) | unknown; NULL when undated
    release_date_type TEXT,
    -- 2026-12-06 (additive): the strongest source we READ that carries the shipped date / ISBN
    -- (export/value_sources.py): correction | dnb | bnf | loc | publisher | openbd | openlibrary | wikipedia |
    -- lnrelease / mangarelease / prh (2026-12-29, the release lists and Penguin Random House's title data service: only where no other source read carries the value) |
    -- madb (2026-12-30, the Media Arts Database, Japanese volumes) | derived (no single claim gave the value); NULL when the value is NULL
    release_date_source TEXT, isbn13_source TEXT,
    UNIQUE (gcd_series_id, volume_number));
CREATE TABLE IF NOT EXISTS series_alias (
    gcd_series_id INTEGER NOT NULL REFERENCES series(gcd_series_id),
    alias TEXT NOT NULL,
    -- Preferred Edition (2026-09-24): the title's language (work_title.language; NULL for the
    -- line's own name and corrections) and kind: line | official | alias | abbreviation | search (a
    -- normalize() form, 2026-12-01) |
    -- romanized | correction. First insertion wins (UNIQUE below), so the line's name is 'line'.
    language TEXT, kind TEXT,
    UNIQUE (gcd_series_id, alias));
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
-- Not read by the current C#. Preserves volumes whose number is not an int, so
-- nothing is lost silently; a later Mangarr can promote these.
CREATE TABLE IF NOT EXISTS volumes_special (
    gcd_series_id INTEGER NOT NULL, volume_label TEXT NOT NULL, title TEXT,
    release_date TEXT, isbn13 TEXT, page_count INTEGER, composition TEXT,
    UNIQUE (gcd_series_id, volume_label));
-- OpenTome text id <-> Mangarr integer id. Carried across rebuilds so ids never churn.
CREATE TABLE IF NOT EXISTS id_map (
    opentome_id TEXT PRIMARY KEY, int_id INTEGER UNIQUE NOT NULL, kind TEXT NOT NULL);
-- Retired ids (2026-09-24, additive): a line or volume id a consumer may hold that this build
-- no longer has resolves here to the id that replaced it -- never a 404 (docs/id-scheme.md).
-- A retired VOLUME with no successor volume resolves to its line (reason 'retired').
CREATE TABLE IF NOT EXISTS id_redirect (
    old_tome_id TEXT PRIMARY KEY, new_tome_id TEXT NOT NULL, entity TEXT NOT NULL, reason TEXT,
    old_series_id INTEGER,          -- the retired line's integer, when it had one
    new_series_id INTEGER);         -- the successor line's integer
CREATE INDEX IF NOT EXISTS idx_series_name    ON series (name);
CREATE INDEX IF NOT EXISTS idx_volumes_series ON volumes (gcd_series_id);
CREATE INDEX IF NOT EXISTS idx_alias_alias    ON series_alias (alias);
-- The C# compares COLLATE NOCASE, which a BINARY index cannot serve.
CREATE INDEX IF NOT EXISTS idx_series_name_nc ON series (name COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS idx_alias_alias_nc ON series_alias (alias COLLATE NOCASE);
"""


def stable_int(text_id, taken):
    """Deterministic positive int32 from an OpenTome id, probing on collision."""
    for salt in range(64):
        h = hashlib.sha256((text_id + ("#%d" % salt if salt else "")).encode()).digest()
        n = int.from_bytes(h[:4], "big") & 0x7FFFFFFF
        if n and n not in taken:
            return n
    raise RuntimeError("could not allocate id for " + text_id)


_TEMPLATE = re.compile(r"\{\{[^{}]*\}\}")
# A trailing note that is not a name: what the person did as a creator of the work, which volumes or years they
# did it for, which series -- the forms the author claims of 2026-12-07 carry, on a first or a later name. A
# second NAME in brackets is none of these and stays. So does a note that says the person is not the work's
# creator ("(collaboration)", "(cooperation)", "(supervision)", "(original concept)", "(concept works)"): four
# works list that one name only, the artist being in another field, and the note is all that says so.
_ROLE = r"author|story|original story|composition|storyboards"
_NOT_A_NAME = re.compile(r"(?:%s"                                               # (story)
                         r"|(?:vol\.)?\s*\d[\d\s,&\u2013-]*(?:present)?"         # ( 1-41), (vol. 5, 7-), (131-present)
                         r"|.*\bseries)" % _ROLE, re.I)                        # (File and Case series)
_LAST_NOTE = re.compile(r"\s*\(([^()]*)\)$")


def _first_author(value):
    """The first name of a work's author claim -- a JSON list of names
    (tier0/main_articles.py), else the raw string. tier-0's one-pass template
    strip leaves the OUTER of two nested templates behind ('Kentaro Miura
    ({{nowrap| 1-41}})'); it goes here, with the empty '()' it leaves. So does
    a trailing note that is not a name ('(story)', '( 1-41)', '(vol. 1-6)',
    '(1968-2021)', '(File and Case series)': _NOT_A_NAME) and a bracket that
    never closes ('Tadashi Agi (Shin Kibayashi' -- the list was cut inside
    it): opentome-2026-12-07 showed 13 works under such a value. A
    qualifier that still says something ('Jitakukeibihei (Natsume Akatsuki)',
    '... (as Semedain)': a second name, which tier0/dnb_link.py reads too;
    '... (collaboration)': not the creator) is kept as is, and an entry that
    is ONLY a qualifier ('(1994-1998)') is not a name."""
    try:
        names = json.loads(value)
    except (TypeError, ValueError):
        names = None
    if not isinstance(names, list):
        names = [value]
    for n in names:
        n = str(n or "")
        while _TEMPLATE.search(n):
            n = _TEMPLATE.sub("", n)
        n = re.sub(r"\s*\(\s*\)", "", n)
        n = re.sub(r"\s+", " ", n).strip()
        while n.count("(") > n.count(")"):
            n = n[:n.rindex("(")].strip()
        m = _LAST_NOTE.search(n)
        while m and _NOT_A_NAME.fullmatch(m.group(1).strip()):
            n = n[:m.start()].strip()
            m = _LAST_NOTE.search(n)
        if re.sub(r"\([^)]*\)", "", n).strip():
            return n
    return None


# A line whose own name says that each of its books holds several volumes of the original: an omnibus, an
# N-in-1, a VizBig, the French "volumes doubles" / "édition double" / "format double" / "intégrale", the German
# "Massiv" / "Sammelband" / "Mehrfachband" / "Doppelband". Other editions (deluxe, perfect, kanzenban, bunkoban,
# collector's ...) sometimes renumber and sometimes do not, a box set is a box, and "double issues" can be two
# stories in one issue: none of them is decided by a word (HANDOFF 2026-11-06 lists them).
OMNIBUS_NAME = re.compile(
    r"\bomnibus\b|\b[2-9]\s?-?\s?in\s?-?\s?(?:1|one)\b|\bviz\s?big\b"
    r"|\bvolumes?\s{1,3}doubles?\b|\b[ée]dition\s{1,3}double\b|\bformat\s{1,3}double\b|\bint[ée]grale\b"
    r"|\bsammelb[aä]nde?\b|\bmassiv\b|\bmehrfachband\b|\bdoppelband\b", re.I)


# An edition that MAY collect several volumes into one book, or may not -- the name does not say: deluxe,
# perfect, kanzenban, bunkoban, aizōban, shinsōban, wideban, collector's, "new edition", complete, master,
# anniversary, special, star ... For these the DATA decides (collects_by_count): fewer books than the main line of
# the work and thicker ones.
EDITION_NAME = re.compile(
    r"deluxe|perfect|kanzenban|collector|bunko|aiz[oō]ban|shins[oō]ban|wide-?ban|new edition|complete|"
    r"master\s?(?:piece|edition)|anniversary|remaster|ultimate|library edition|hardcover|luxe|star edition|"
    r"collected edition|special edition|re-?edition", re.I)


def edition_named(lname, wtitle):
    """True when the edition part of a line's name names an edition that may or may not collect (EDITION_NAME)."""
    if not lname or normalize(lname) == normalize(wtitle or ""):
        return False
    rest = re.sub(re.escape(wtitle), " ", lname, flags=re.I) if wtitle else lname
    return EDITION_NAME.search(rest) is not None


def collects_by_count(mine, theirs):
    """The data's own tell that an edition collects: mine / theirs = [(volume number, page count or None)] of the
    edition line and of the main line it is measured against. True when the edition has clearly fewer books
    (at most three quarters of a main line of at least 4) and thicker ones: at least 3 known page counts with
    a median 1.3 times the main line's (3+ counts), or at least 320 pages when the main line's are unknown.
    Measured on the published catalogue (2026-11-07): 10 of 123 edition lines, every one a collected edition
    (Parasyte kanzenban 8 for 12, Sailor Moon shinsōban 12 for 18, Ranma ½ Perfect Edition 20 for 38 ...);
    95 have fewer than 3 page counts and 10 no main line to compare, and stay as they are."""
    vc, mvc = len({n for n, _ in mine}), len({n for n, _ in theirs})
    pe = sorted(p for _, p in mine if p)
    pm = sorted(p for _, p in theirs if p)
    if mvc < 4 or vc > 0.75 * mvc or len(pe) < 3:
        return False
    med = pe[len(pe) // 2]
    return med >= 1.3 * pm[len(pm) // 2] if len(pm) >= 3 else med >= 320


def omnibus_named(lname, wtitle):
    """True when the EDITION part of a line's name says omnibus (OMNIBUS_NAME): the name without the work's own
    title, so a work called 'Omnibus Tales' flags none of its lines."""
    if not lname or normalize(lname) == normalize(wtitle or ""):
        return False
    rest = re.sub(re.escape(wtitle), " ", lname, flags=re.I) if wtitle else lname
    return OMNIBUS_NAME.search(rest) is not None


def _line_raw(lname, wtitle):
    """'Re:Zero (Truth of Zero)' -> 'Truth of Zero'; self-named lines unchanged."""
    if not lname:
        return None
    m = re.match(r"^(.*)\s\((.+)\)$", lname)
    if m and normalize(m.group(1)) == normalize(wtitle):
        return m.group(2).strip()
    return lname


# Preferred Edition (2026-09-24). A French Wikipedia list article's title is the raw "Liste des
# <kind> de <title>"; work_title() strips the common kinds but not every one ("Liste des volumes
# dérivés de One Piece", "Liste des light novel de L'Odyssée de Kino" -- measured 2026-09-24), and
# an article's disambiguator ("Radiant (bande dessinée)", "Shiki (roman)", "Wish (漫画)") is not
# part of the title a reader sees. 'des' is tried before 'de' and every article needs a following
# space, so 'de' never eats the start of 'des' ("... des Chevaliers du Zodiaque" -> "s Chevaliers").
# 'des' and 'du' are contractions of de + les / de + le, so the title's own article comes back
# ("Liste des chapitres des Gouttes de Dieu" -> "Les Gouttes de Dieu"); 'de' and "d'" carry none.
# The article fragment and the contraction map are build_corpus's (work_title uses them too).
_LIST_ARTICLE = re.compile(r"^(?:liste|chronologie)\s+des?\s+.+?\s+" + FR_LIST_ARTICLE + r"(?P<t>\S.*)$", re.I)
_CONTRACTED_ARTICLE = CONTRACTED_ARTICLE
# A disambiguator is an ASCII "(...)" after a space. A full-width "（...）" is part of the title
# itself -- every one measured was ("オトメン（乙男）", "神統記（テオゴニア）",
# "男女の友情は成立する?（いや、しないっ!!）"), so it is never stripped.
_TRAILING_QUALIFIER = re.compile(r"\s+\([^()]*\)\s*$")
# A Japanese list article: "<title>の漫画エピソード一覧" ("the list of <title>'s manga episodes"), "<title>の作品一覧".
# opentome-2026-12-07 named five Japanese lines after one (Doraemon, Case Closed, Golgo 13, The Idolmaster x2).
_JA_LIST_ARTICLE = re.compile(r"^(?P<t>.+)の(?:漫画)?(?:エピソード|作品|単行本)?一覧$")


def local_title(raw):
    """A work_title row cleaned to the title a reader of that language sees, or None."""
    if not raw:
        return None
    # The list prefix is matched on the RAW title: work_title() alone turns "Liste des volumes
    # dérivés de One Piece" into "dérivés de One Piece" (measured), which the prefix no longer matches.
    m = _LIST_ARTICLE.match(raw.strip())
    if m:
        raw = _CONTRACTED_ARTICLE.get((m.group("art") or "").lower(), "") + m.group("t")
    t = work_title(raw)
    t = _TRAILING_QUALIFIER.sub("", t).strip()
    m = _JA_LIST_ARTICLE.match(t)
    if m:
        t = m.group("t").strip()
    if not t or MARKUP_TITLE_RE.search(t):
        return None
    return t


# Hangul: a manhwa's main article sometimes carries its Korean title in the infobox's Japanese field.
_HANGUL = re.compile(r"[\u1100-\u11ff\u3130-\u318f\uac00-\ud7af]")


def local_name_for(market, is_main, dnb_line_name, official_titles, bnf_line_name=None, native_title=None):
    """The line's title in its own language (Mangarr names a new non-English series by it).
    Measured rules (2026-09-24, build/opentome.db): EN lines need none (the name is English);
    a DE line takes its DNB line_name -- the German publisher's series title (1,424 of 1,459 DE
    lines have one, 668 differ from the English work title) -- else the main line's official de
    title; FR/JP/other main lines take the work's official title in the line's language (1,491
    of 1,493 FR lines have one; JP titles are native script); arcs and side lines take none,
    because the FR line_name claims are English cross-parses ("Dream Eater Merry"), not French
    titles. bnf_line_name (export fixes E4, 2026-09-28): passed for a LIBRARY-BORN FR line only -- its BnF
    record's title IS the French title; used when the work has no official fr title.
    native_title (2026-12-07): the work's title in Japanese script from its main article's infobox
    (work.native_title). A JP main line takes it when no Japanese article names the work: 1,365 JP main lines
    had no Japanese name, 1,226 of their works have one there."""
    lang = MARKET_LANG.get(market, market.lower())
    if lang == "en":
        return None
    if market == "DE" and dnb_line_name:
        t = local_title(dnb_line_name)
        if t:
            return t
    if market == "FR" and bnf_line_name and not any(local_title(r) for r in official_titles or []):
        t = local_title(bnf_line_name)
        if t:
            return t
    if not is_main:
        return None
    for raw in official_titles or []:
        t = local_title(raw)
        if t:
            return t
    if market == "JP" and native_title and not _HANGUL.search(native_title):
        return local_title(native_title)
    return None


def write_value_sources(out, labels):
    """labels: value_sources.volume_sources() -> volumes.release_date_source / isbn13_source, keyed on the integer
    primary key (tome_id has no index: an UPDATE by it scans the table once per volume)."""
    rowid = dict(out.execute("SELECT tome_id, id FROM volumes WHERE tome_id IS NOT NULL"))
    out.executemany("UPDATE volumes SET release_date_source=?, isbn13_source=? WHERE id=?",
                    [(r["release_date"], r["isbn13"], rowid[t]) for t, r in labels.items() if t in rowid])


def export(src_path, out_path, carry_ids_from=None):
    src = sqlite3.connect(src_path, timeout=60)
    if os.path.exists(out_path):
        os.remove(out_path)
    out = sqlite3.connect(out_path)
    out.executescript(SCHEMA)

    # reuse existing id assignments if a prior artifact is supplied
    mapping, taken, prev_status = {}, set(), {}
    carry_main = {}         # the lines the carry shipped as main: tome_id -> (work, medium, volume_count)
    carry_names = {}        # round C report: the name a merged-away line shipped with (its claims are gone)
    carry_rc_names = {}     # ... or the name the carry's round_c_merges recorded for it (5th element)
    carry_pairs = set()     # round C: (market, family, lower(name)) that two works' lines share in the carry
    carry_roman = []        # (tome_id, alias, language) of the carry's romanised alias rows (continuity, below)
    # meta.carried_from: which published artifact this build's ids were carried from.
    # export/publish.sh refuses an artifact without it (unless OPENTOME_COLD_START=1).
    carried_from = "cold-start" if os.environ.get("OPENTOME_COLD_START") == "1" else None
    carried_sha256 = None
    if carry_ids_from and os.path.exists(carry_ids_from):
        old = sqlite3.connect(carry_ids_from)
        try:
            cm = dict(old.execute("SELECT key, value FROM meta WHERE key IN ('gcd_dump','generated_at')"))
        except sqlite3.OperationalError:
            cm = {}
        carried_from = "%s (%s)" % (cm.get("gcd_dump") or os.path.basename(carry_ids_from),
                                    cm.get("generated_at") or "no generated_at")
        # the carry's exact bytes: publish.sh compares this with the release it would replace
        with open(carry_ids_from, "rb") as fh:
            carried_sha256 = hashlib.sha256(fh.read()).hexdigest()
        try:
            for t, i, k in old.execute("SELECT opentome_id,int_id,kind FROM id_map"):
                mapping[t] = i
                taken.add(i)
        except sqlite3.OperationalError:
            pass
        try:
            prev_status = dict(old.execute("SELECT tome_id, status FROM series"))
            carry_names = dict(old.execute("SELECT tome_id, name FROM series"))
            carry_main = {t: tuple(r) for t, *r in old.execute(
                "SELECT tome_id, tome_work_id, medium, volume_count FROM series WHERE is_main=1")}
        except sqlite3.OperationalError:
            pass
        try:
            # the libraries' original-title rows: romanised, and (2026-11-23) the original's own-script
            # official title -- never a title in the line's own language (a DNB title fix stays E1's)
            carry_roman = old.execute("""SELECT s.tome_id, a.alias, a.language, a.kind FROM series_alias a
                                         JOIN series s ON s.gcd_series_id=a.gcd_series_id
                                         WHERE s.tome_id IS NOT NULL AND (a.kind='romanized' OR
                                               (a.kind='official' AND a.language IS NOT NULL AND a.language<>s.language))
                                         ORDER BY s.tome_id, a.alias""").fetchall()
        except sqlite3.OperationalError:        # a carry older than series_alias.kind (2026-09-24)
            pass
        try:
            row = old.execute("SELECT value FROM meta WHERE key='round_c_merges'").fetchone()
            carry_rc_names = {r[0]: r[4] for r in (json.loads(row[0]) if row else [])
                              if isinstance(r, list) and len(r) > 4 and r[4]}
        except (sqlite3.OperationalError, TypeError, ValueError):
            pass
        # round C cross-work guard: a carry predating series.country maps its language back to the market
        lang_market = {v: k for k, v in MARKET_LANG.items()}
        try:
            try:
                crows = old.execute("SELECT country, language, medium, name, tome_work_id FROM series").fetchall()
            except sqlite3.OperationalError:
                crows = [(None,) + r for r in old.execute(
                    "SELECT language, medium, name, tome_work_id FROM series")]
            works_of = {}
            for country, language, medium, name, cwid in crows:
                market = country or lang_market.get(language, (language or "").upper())
                works_of.setdefault((market, _family(medium), (name or "").lower()), set()).add(cwid)
            carry_pairs = {k for k, v in works_of.items() if len(v) > 1}
        except sqlite3.OperationalError:
            pass

    # Retired ids (id_redirect) resolve forever, and so do their integers. Chains collapse to
    # the id that exists now. The integer rule: a successor with no integer of its own takes
    # the retired line's; a successor that already has one keeps it, and the retired integer
    # resolves through the artifact's id_redirect table (old_series_id -> new_series_id) and
    # stays reserved in id_map, so it is never issued to another line.
    redirect = dict(src.execute("SELECT old_id, new_id FROM id_redirect"))
    redirect_meta = {o: (e, r) for o, e, r in src.execute("SELECT old_id, entity, reason FROM id_redirect")}

    # Chains stop at the first id present in THIS catalogue: a stale row (a re-key reverted, its
    # old id live again) must never carry a live id onward or close a cycle. Volumes the export
    # does not write (volumes_special: a non-integer number) are not present.
    cat_present = {r[0] for r in src.execute("SELECT id FROM release_line UNION SELECT work_id FROM release_line")}
    for vid, num in src.execute("SELECT id, number FROM volume"):
        try:
            if int(num) >= 0:
                cat_present.add(vid)
        except (TypeError, ValueError):
            pass

    def final(i, seen=()):
        while i in redirect and i not in cat_present and i not in seen:
            seen += (i,)
            i = redirect[i]
        return i
    for old_id in sorted(redirect):
        if redirect_meta[old_id][0] == "release_line":
            new_id = final(old_id)
            if new_id not in mapping and old_id in mapping:
                mapping[new_id] = mapping[old_id]

    # resolved page counts (BnF / DNB / LoC / Penguin Random House / the Media Arts Database at stage 7b2 / a
    # correction) -- tier0 never fills volume.page_count. The
    # corrections round (2026-11-23, the maintainer's call): a count Open Library ALONE gave is not exported.
    # TypNull checked 12 English volumes across VIZ, Ize Press and Seven Seas and all 12 were wrong (One Piece
    # vol 27: 147 for 192 -- the library pagination "147, [38] p."); against BnF on 762 French ISBNs Open
    # Library is exact 14% of the time. No count beats a wrong count; Mangarr's page check tolerates none.
    pages = {}
    for vid, val in src.execute("""SELECT r.entity_id, r.value FROM resolution r
                                   WHERE r.entity='volume' AND r.field='page_count'
                                     AND NOT (EXISTS (SELECT 1 FROM claim c WHERE c.entity='volume' AND c.entity_id=r.entity_id
                                                        AND c.field='page_count' AND c.source='openlibrary')
                                              AND NOT EXISTS (SELECT 1 FROM claim c WHERE c.entity='volume' AND c.entity_id=r.entity_id
                                                                AND c.field='page_count' AND c.source<>'openlibrary'))"""):
        try:
            n = int(float(val))
            if 20 <= n <= 2000:
                pages[vid] = n
        except (TypeError, ValueError):
            pass

    # Hand-checked title corrections (tier2/corrections.py writes an override row): the
    # export keeps them verbatim so the contract rule "volume corrections present in the
    # artifact" can hold -- see title_for_export(trusted=...).
    trusted_titles = {vid for (vid,) in src.execute(
        "SELECT entity_id FROM override WHERE entity='volume' AND field='title'")}

    # ISBN-keyed cover URLs (tier1/covers.py). One volume has one ISBN, so at most
    # one claim per source; prefer the source native to the volume's market.
    covers = {}
    for vid, url, source in src.execute("""SELECT entity_id, value, source FROM claim
                                           WHERE entity='volume' AND field='cover_url'"""):
        covers.setdefault(vid, {})[source] = url

    # Work-level facts from the main article (tier0/main_articles.py): status and
    # first year. Mangarr's MapGcdStatus reads completed|ongoing.
    work_facts = {wid: (status, year) for wid, status, year in src.execute(
        "SELECT id, status, year_started FROM work")}
    native_titles = dict(src.execute("SELECT id, native_title FROM work WHERE native_title IS NOT NULL"))
    # The work's author (the main article's infobox `author`, a JSON list of
    # names): every line of the work carries the first one. Mangarr reads it as
    # the series' author; a pin there overrides it.
    work_authors = {}
    for wid, val in src.execute("""SELECT entity_id, value FROM claim
                                   WHERE entity='work' AND field='author'"""):
        name = _first_author(val)
        if name:
            work_authors[wid] = name

    # Preferred Edition (2026-09-24): inputs to local_name_for -- the work's official title per
    # language, in stored order, and each line's DNB line_name (the German series title).
    official_titles = {}
    for wid, lang, title in src.execute("""SELECT work_id, language, title FROM work_title
                                          WHERE kind='official' ORDER BY rowid"""):
        official_titles.setdefault((wid, lang), []).append(title)
    dnb_line_name = dict(src.execute("""SELECT entity_id, value FROM claim WHERE entity='release_line'
                                        AND field='line_name' AND source='dnb' ORDER BY rowid"""))
    # A name set by hand (corrections/lines.json, a name override) replaces the library's series name as the
    # German title too: three lines named after a publisher's series kept it as their display name (2026-12-07).
    dnb_line_name.update(src.execute("""SELECT entity_id, value FROM claim WHERE entity='release_line'
                                        AND field='line_name' AND source='correction' ORDER BY rowid"""))
    bnf_line_name = dict(src.execute("""SELECT entity_id, value FROM claim WHERE entity='release_line'
                                        AND field='line_name' AND source='bnf' ORDER BY rowid"""))

    lines = src.execute("""
        SELECT rl.id, rl.work_id, rl.market, rl.medium, rl.publisher, rl.status, rl.parent_id,
               w.primary_title,
               (SELECT value FROM claim WHERE entity='release_line'
                  AND entity_id=rl.id AND field='line_name'
                  ORDER BY source<>'correction', rowid LIMIT 1) AS line_name
        FROM release_line rl JOIN work w ON w.id=rl.work_id
        ORDER BY rl.id""").fetchall()
    # KR/CN library lines (stage 3f, docs/krcn-design.md §8): the name and publisher the line builder
    # saw (krcn_line). The next build's carry lookup compares both with series.name / series.publisher
    # (krcn_identity._qualifies), so the series row carries them -- not whichever line_name claim an
    # adoption (adopt_line) left first (the claim subquery above has no order). Library-born lines only: the lines catalogue meta krcn:ids lists
    # (the set the carry lookup reads) -- never a merged row, whose volumes ship inside an existing
    # line. No krcn_line table: nothing changes.
    born = set(json.loads((src.execute("SELECT value FROM meta WHERE key='krcn:ids'").fetchone()
                           or ["{}"])[0]).get("lines", {}))
    # Round C (ruling 'born'): every line whose natural key is a library key is never renamed -- the KR/CN set
    # above and the DNB-born lines (tier0/build_dnb.py: 'dnb:' keys; the same set its made_lines reads).
    try:
        dnb_born = {r for (r,) in src.execute("SELECT rl_id FROM dnb_line WHERE exported=1 AND role<>'merged'")}
    except sqlite3.OperationalError:
        dnb_born = set()
    try:
        lib_line = {r: (n, p) for r, n, p in src.execute(
            """SELECT rl_id, name, publisher FROM krcn_line
               WHERE exported=1 AND rl_id IS NOT NULL AND role<>'merged'""") if r in born}
    except sqlite3.OperationalError:
        lib_line = {}
    # Controller ruling (Task 13 review): the builder's NAME only where the line has no Wikipedia
    # line_name claim -- a line Wikipedia names keeps that name (display quality; identity is continuity
    # first, and rule (b) folds). The publisher is always the builder's.
    wiki_name = dict(src.execute("""SELECT entity_id, value FROM claim WHERE entity='release_line'
                                    AND field='line_name' AND source='wikipedia' ORDER BY rowid DESC"""))
    # a name override (corrections/lines.json, 2026-12-04: a 'correction' line_name claim) is the line's name, on a
    # library line too: a person read the edition's own title
    corr_name = dict(src.execute("""SELECT entity_id, value FROM claim WHERE entity='release_line'
                                    AND field='line_name' AND source='correction' ORDER BY rowid"""))
    # ... and the name the line has without it (the sources' own): an override is a search name, so the origin
    # pairing keys on this one, and it stays a 'line' alias (a folder named after it still resolves)
    pre_corr = {}
    for rid in corr_name:
        first = src.execute("""SELECT value FROM claim WHERE entity='release_line' AND entity_id=? AND field='line_name'
                               AND source<>'correction' ORDER BY rowid LIMIT 1""", (rid,)).fetchone()
        pre_corr[rid] = ((wiki_name.get(rid) or lib_line[rid][0]) if rid in lib_line else None) or (first or [None])[0]
    lines = [row[:4] + ((lib_line[row[0]][1] or row[4]),) + row[5:8] +
             ((corr_name.get(row[0]) or wiki_name.get(row[0]) or lib_line[row[0]][0] or row[8]),)
             if row[0] in lib_line else row for row in lines]

    # Every work's normalized title, so a subtitle head that IS another work's
    # title ('Attack on Titan: Before the Fall' -> 'Attack on Titan') is never
    # attached as an alias to the wrong work.
    other_titles = {}
    for wid, t in src.execute("SELECT id, primary_title FROM work"):
        other_titles.setdefault(normalize(t), set()).add(wid)
    # Shared heads (alias policy 3, 2026-12-01): the subtitle-cut heads each work's own titles produce. A head two
    # works produce names what they share -- a franchise ("Transformers" from "Transformers: Beast Wars II" and
    # "Transformers: Infiltration"), or a comma fragment ("Goodbye", "Love") -- not either work, so neither gets it,
    # as main_titles drops a redirect two works share. Measured on opentome-2026-12-01: 59 heads, 193 (head, work) pairs.
    head_works = {}
    for wid, t in src.execute("SELECT work_id, title FROM work_title UNION ALL SELECT id, primary_title FROM work"):
        for h in heads(work_title(t) or t):
            head_works.setdefault(normalize(h), set()).add(wid)

    # main line per (work, market, medium): the line named after the work, else
    # the biggest, else the one whose first dated volume shipped earliest (2026-11-26:
    # the original run over its sequel or reissue -- Kei Toume's Kurogane had "Kurogane
    # Kai", 2018, as its Japanese main over the 1996 run because the ids sorted that
    # way; measured on the catalogue the date breaks 32 of 85 ties, every one toward the
    # earlier edition). Only main lines carry the work-level aliases.
    # Carried lines keep precedence (export fixes E1, 2026-09-28): a NEW library-born line -- in this build's
    # krcn:ids, absent from the carry -- is main, or the named line an unnamed line hangs under, only in a group
    # where no carried line competes. Named after the work, a Kbooks 4/15/17 line took is_main, the parent slot,
    # the work aliases and the FR local_name from the carried 19-volume "Solo Leveling (Médias)".
    carried = set(prev_status)
    new_lib = lambda r: r in born and r not in carried
    # Earliest dated volume per line (day/month precision, like last_dated_of below), for
    # pick_origin()'s step 2: whichever candidate market's main line shipped first.
    first_dated_of = dict(src.execute("""SELECT release_line_id, MIN(release_date) FROM volume
                                         WHERE release_date IS NOT NULL
                                           AND release_date_precision IN ('day','month')
                                         GROUP BY 1"""))
    # The same, counting only what has shipped: the main-line tie-break reads it. An announced
    # month (DNB's projected volumes, "2026-12") is not a shipping date -- a line that is only
    # announced must not take the slot from an undated one. By type, not by the clock (2026-12-01):
    # "2026-12" compared as at-or-before DATE('now') the moment December began, so the build-only
    # run passed at 23:28Z and the publish run failed E1 at 00:27Z on the same commit -- Chainsaw
    # Man's German slot went to a line whose only volume is announced for this month.
    shipped_first_of = dict(src.execute("""SELECT release_line_id, MIN(release_date) FROM volume
                                           WHERE release_date IS NOT NULL
                                             AND release_date_precision IN ('day','month')
                                             AND COALESCE(release_date_type, '') <> 'projected'
                                             AND release_date <= DATE('now')
                                           GROUP BY 1"""))
    # Round C's display plan (spec 2026-10-02 §3.1): the name and medium each line is WRITTEN with,
    # planned from pipeline values; its guards run further down, after the pick, and need the pick.
    # It is computed here because the pick needs one thing from it (2026-11-26): a line the plan
    # writes in ANOTHER medium (rule M: "(Roman)" names a novel) is no candidate for its pipeline
    # group's slot while that group has a line it keeps -- the slot would otherwise sit on a line
    # consumers see in a different library, and the group it is written in would have no main
    # (Kabaneri of the Iron Fortress: the "(Roman)" line, novel, took the manga slot from the
    # "(Littérature)" line once the date broke their tie).
    pipe = {rid: (lname or wtitle, medium) for rid, wid, market, medium, *_rest, wtitle, lname in lines}
    planned = {}
    if DISPLAY_NAMES:
        isbns = {}
        for vrid, i13 in src.execute("SELECT release_line_id, isbn13 FROM volume WHERE isbn13 IS NOT NULL"):
            i13 = re.sub(r"[^0-9X]", "", i13.upper())
            if i13:
                isbns.setdefault(vrid, set()).add(i13)
        planned = plan_names([{"tome_id": rid, "work_id": wid, "work_title": wtitle, "market": market,
                               "medium": medium, "family": _family(medium), "name": lname or wtitle,
                               "born": rid in born or rid in dnb_born}
                              for rid, wid, market, medium, *_rest, wtitle, lname in lines
                              ], carry_pairs, isbns)
    retagged_plan = {rid for rid, pl in planned.items() if pl["medium"] != pipe[rid][1]}
    by_group = {}
    for rid, wid, market, medium, *_rest, wtitle, lname in lines:
        n = src.execute("SELECT COUNT(*) FROM volume WHERE release_line_id=?", (rid,)).fetchone()[0]
        named = (not lname) or normalize(lname) == normalize(wtitle)
        first = shipped_first_of.get(rid)
        by_group.setdefault((wid, market, medium), []).append((rid in retagged_plan, not named, -n, first is None,
                                                              first or "", rid))
    held_back = {k for k, v in by_group.items() if any(r in carried for *_, r in v)}

    # What pick_main compares: the numbered volumes, and the first that has shipped, at whatever precision is known
    # (DNB gives a German volume its year only); None = only announced; a line without any date is not in it.
    numbered = dict(src.execute("""SELECT release_line_id, COUNT(*) FROM volume
                                   WHERE number GLOB '[0-9]*' AND number NOT GLOB '*[^0-9]*' GROUP BY 1"""))
    first_known = dict(src.execute("""SELECT release_line_id, MIN(CASE WHEN COALESCE(release_date_type, '') <> 'projected'
                                             AND release_date <= DATE('now') THEN release_date END)
                                      FROM volume WHERE release_date IS NOT NULL GROUP BY 1"""))

    def pick_main(group, ranked):
        """The first of the ranked lines -- unless the carry's main line of the group is among them and the first is a
        carried line that only outgrew it, not one that shipped before it: then the carried main stays (2026-12-31).
        An arc or a sequel gains volumes every season; the work's titles moving with each lead change is what E1
        refuses. The slot moves as ranked, and E1 sees it, when a line has the work's own name, shipped earlier or has
        no date at all, when the carried main lost volumes, or when the other has more than twice as many."""
        top = ranked[0][-1]
        if top not in carried or top in carry_main:
            return top
        for e in ranked[1:]:
            rid = e[-1]
            if e[:2] != ranked[0][:2] or carry_main.get(rid, ())[:2] != (group[0], group[2]):
                continue
            mine, theirs = first_known.get(rid), first_known.get(top, "")
            k = min(len(mine or ""), len(theirs or ""))
            if mine and (theirs is None or (theirs and theirs[:k] >= mine[:k])) \
                    and numbered.get(rid, 0) >= carry_main[rid][2] and 2 * numbered[rid] >= numbered.get(top, 0):
                print("  main line kept: %s (%d volumes) of %s, outgrown by %s (%d)"
                      % (rid, numbered[rid], group, top, numbered.get(top, 0)))
                return rid
        return top

    main_of = {k: pick_main(k, sorted(v, key=lambda e: (k in held_back and new_lib(e[-1]),) + e)) for k, v in by_group.items()}

    # For the status rule: a licensed line's counterpart in the work's original
    # market -- the same-named line there, else that market's main line -- and
    # every line's highest plain-integer volume number. Highest number, not
    # count: an arc line keeps Wikipedia's continuous numbering (34-36) and a
    # table with gaps still reaches its last volume.
    # ORIGIN, MEDIUM_ORIGIN_HINT and pick_origin() are module-level (above).
    markets_of, line_key, line_market = {}, {}, {}
    for rid, wid, market, medium, *_rest, wtitle, lname in lines:
        markets_of.setdefault((wid, medium), set()).add(market)
        # exact name, not normalize(): "Kageki Shojo!!" must not resolve to its
        # prequel "Kageki Shojo!", nor "Mechanical Marie" to "Mechanical Marie+"
        line_key[(wid, medium, market, (pre_corr.get(rid) or lname or wtitle).strip().lower())] = rid
        line_market[rid] = market
    # A corrections/lines.json `origin_line` pin (tier2/corrections.py), keyed on the
    # licensed line it was written for. Exists for the case the name-key match above
    # cannot work at all: Mushoku Tensei's JP and FR "Roxy Gets Serious" lines share a
    # `line_name` claim cross-parsed from the FR Wikipedia table ("Mushoku Tensei : Les
    # Aventures de Roxy"), which pairs FR with JP correctly but has no English form for
    # a hand-added EN line to match -- the fallback below would otherwise resolve to
    # the JP work's MAIN manga line instead of its JP Roxy spin-off.
    # A hand-checked pin (source 'correction') wins over a derived one (source 'opentome', written
    # by tier0/carried_ids.py when it merges a line): read the correction last.
    origin_line_override = {rid: (val, source) for rid, val, source in src.execute(
        """SELECT entity_id, value, source FROM claim WHERE entity='release_line' AND field='origin_line'
           ORDER BY source='correction', rowid""")}
    origin_of, family_origin = origin_markets(markets_of, main_of, first_dated_of)
    int_max = dict(src.execute("""SELECT release_line_id, MAX(CAST(number AS INTEGER)) FROM volume
                                  WHERE number GLOB '[0-9]*' AND number NOT GLOB '*[^0-9]*'
                                  GROUP BY 1"""))
    # Last dated volume per line, day or month precision (a year-only date says nothing
    # about a 24-month window). Stored as the ISO prefix so strings compare.
    last_dated_of = dict(src.execute("""SELECT release_line_id, MAX(release_date) FROM volume
                                        WHERE release_date IS NOT NULL
                                          AND release_date_precision IN ('day','month')
                                        GROUP BY 1"""))

    # The first and last dated volume of a line's own run: the numbered volumes, 1 and up. The second way to
    # stall asks whether an edition began while the original was still coming out, and a fan book dated years
    # after the last volume (or a preview before the first) is no part of either run (export/line_status.py).
    run_dated_of = {rid: (first, last) for rid, first, last in src.execute(
        """SELECT release_line_id, MIN(release_date), MAX(release_date) FROM volume
           WHERE release_date IS NOT NULL AND release_date_precision IN ('day','month')
             AND number GLOB '[0-9]*' AND number NOT GLOB '*[^0-9]*' AND CAST(number AS INTEGER) >= 1
           GROUP BY 1""")}

    def origin_line(rid, wid, medium, market, lname, wtitle):
        """This licensed line's counterpart in the work's original market: an origin_line
        correction pin if this line has one, else the same-named line there, else that
        market's main line. None for an origin-market line."""
        om = origin_of.get((wid, medium))
        if om is None or om == market:
            return None
        pinned, pin_source = origin_line_override.get(rid, (None, None))
        if pinned:
            pinned_market = line_market.get(pinned)
            if pinned_market == om:
                return pinned
            if pin_source != "opentome":
                raise ValueError("origin_line correction on %s points at %s (market %s), "
                                 "not the origin market %s" % (rid, pinned, pinned_market, om))
            # a DERIVED pin (a merge's) that disagrees with the picked origin market is advice,
            # not a hand-checked fact: warn and fall back to the name / main-line rule
            print("  WARN derived origin_line on %s points at %s (market %s), not the origin market %s "
                  "-- ignored" % (rid, pinned, pinned_market, om))
        key = (pre_corr.get(rid) or lname or wtitle).strip().lower()
        if (wid, medium) in family_origin:     # E3: the origin market has no line of this medium
            fam = (medium,) + tuple(f for f in COMIC_FAMILY if f != medium)
            return (next((line_key[(wid, f, om, key)] for f in fam if (wid, f, om, key) in line_key), None)
                    or next((main_of[(wid, om, f)] for f in fam if (wid, om, f) in main_of), None))
        return line_key.get((wid, medium, om, key)) or main_of.get((wid, om, medium))

    # each line's origin counterpart, once (origin_line may warn). A NEW library line does not take the
    # counterpart slot from the carried lines of its work and market (export fixes E1): Mangarr ranks a sibling
    # that shares the anchor's orig_series_id first, so a new line whose origin no carried line there shares
    # (the same novel / comic class, as Mangarr's PickSibling compares) exports without one. Sharing it (King of
    # Hell DE: the 12-volume line beside the carried vol-8 line) is fine.
    orid_of = {rid: origin_line(rid, wid, medium, market, lname, wtitle)
               for rid, wid, market, medium, *_rest, wtitle, lname in lines}
    _novel = lambda m: bool(m) and ("novel" in m.lower() or m.lower() == "artbook")
    carried_origs = {}
    for rid, wid, market, medium, *_rest in lines:
        if rid in carried:
            carried_origs.setdefault((wid, market, _novel(medium)), set()).add(orid_of[rid])
    for rid, wid, market, medium, *_rest in lines:
        slot = carried_origs.get((wid, market, _novel(medium)))
        if new_lib(rid) and slot is not None and orid_of[rid] not in slot:
            orid_of[rid] = None
    n_series = n_vol = n_special = n_alias = n_omni = 0
    # ids first, so a child line can point at its parent whichever comes first
    for rid, *_ in lines:
        if rid not in mapping:
            mapping[rid] = stable_int(rid, taken)
            taken.add(mapping[rid])
    # the line NAMED after the work per (work, market, medium): what an arc or
    # spin-off line belongs to when the splitter did not record a parent
    named_line = {}
    for rid, wid, market, medium, *_rest, wtitle, lname in lines:
        if (not lname) or normalize(lname) == normalize(wtitle):
            if (wid, market, medium) in held_back and new_lib(rid):
                continue        # E1: never the parent of a carried line's group
            named_line.setdefault((wid, market, medium), rid)

    # Round C (spec 2026-10-02 §3.1): the plan's guards. `pipe` and `planned` were computed above, before
    # the main-line pick; everything that reads lname / medium for a decision keeps the pipeline value.
    if DISPLAY_NAMES:
        line_of = {rid: (wid, market) for rid, wid, market, *_ in lines}

        def hold(t, label):
            planned[t] = {"name": pipe[t][0], "medium": pipe[t][1], "rules": [], "held": label}

        def clash_holds():
            """Within-work guard re-run on the written values (a revert can recreate a clash): every changed
            line of a (work, market, medium, name) group with two lines is held. -> the newly held ids."""
            groups = {}
            for t, pl in planned.items():
                groups.setdefault(line_of[t] + (pl["medium"], pl["name"].lower()), []).append(t)
            new = {t for g in groups.values() if len(g) > 1 for t in g
                   if (planned[t]["name"], planned[t]["medium"]) != pipe[t]}
            for t in new:
                hold(t, "held-clash")
            return new

        # Medium guard (controller ruling I2): an M retag moves the line between Mangarr libraries, so it is
        # held unless (a) its origin line is absent or of the target medium, (b) no other line of the target
        # (work, market, medium) is main, (c) no line hangs under it (parent), and (d) no line names it as
        # its origin (the orig_mismatches contract rule). To a fixpoint with the clash guard.
        parents, origins = set(), set()
        for rid, wid, market, medium, publisher, status, parent_rl, wtitle, lname in lines:
            is_named = (not lname) or normalize(lname) == normalize(wtitle)
            par = parent_rl or (None if is_named else named_line.get((wid, market, medium)))
            if par and par != rid:
                parents.add(par)
            if orid_of[rid]:
                origins.add(orid_of[rid])
        for _ in range(5):
            new = set()
            for rid, wid, market, *_ in lines:
                pl = planned[rid]
                if "M" not in pl["rules"]:
                    continue
                target, orid = pl["medium"], orid_of[rid]
                if ((orid and planned[orid]["medium"] != target)
                        or main_of.get((wid, market, target), rid) != rid
                        or rid in parents or rid in origins):
                    hold(rid, "held-medium")
                    new.add(rid)
            if not (new | clash_holds()):
                break
        else:
            raise AssertionError("round C medium guard did not converge in 5 passes")

    transitions, newly_stalled = collections.Counter(), []
    went_on = collections.Counter()         # lines kept from 'stalled' because the edition went on: by which way
    title_drops, n_title_kept = collections.Counter(), 0
    alias_rows = []
    line_format = dict(src.execute("SELECT id, format FROM release_line"))
    named_omni = []
    infobox_named = []
    # every line's integer volumes with their resolved page counts: an edition line that may or may not collect is
    # measured against its work's main line of the market, else the origin line (collects_by_count)
    line_vols = collections.defaultdict(list)
    for vid, rid_, num in src.execute("SELECT id, release_line_id, number FROM volume"):
        try:
            line_vols[rid_].append((int(num), pages.get(vid)))
        except (TypeError, ValueError):
            pass

    # how many lines a work has in one market and medium, as exported: the status rule's second way to stall does
    # not judge a line that has a sibling (the rest of the run may be on the other line)
    siblings = collections.Counter((wid, market, planned[rid]["medium"] if rid in planned else medium)
                                   for rid, wid, market, medium, *_rest in lines)
    # An edition known to have gone on past a line's last listed volume is not stalled (line_status, goes_on).
    # One way to know: a sibling line starts at the very next number -- the catalogue lists the edition in parts
    # (seasons, arcs, "volumes 31 to 37"), and a part stops where the next begins. Not when the two lines name
    # different publishers: that is another edition picking the title up where this one stopped. starts: for every
    # (work, market, medium), the lowest numbered volume, 1 and up, of each line and that line's house.
    starts = collections.defaultdict(lambda: collections.defaultdict(set))
    for rid, wid, market, medium, publisher, *_rest in lines:
        own = [n for n, _ in line_vols.get(rid, ()) if n >= 1]
        if own:
            starts[(wid, market, planned[rid]["medium"] if rid in planned else medium)][min(own)].add(house(publisher))
    # The other: the national library holds later volumes of the set the line's own volumes belong to
    # (tier1/bnf_held.py asks for the French lines this rule would call stalled, and writes what the set holds),
    # and the edition read as far as those go is not stalled either (line_status: held_extent, extent)
    # The years are read as what the claim says they are, and only as the library's publication years, to the year
    held_of = {}
    for rid, value in src.execute("SELECT entity_id, value FROM claim WHERE entity='release_line' AND field='held_volumes'"):
        held = json.loads(value)
        if (held.get("date_precision"), held.get("date_type")) == ("year", "published"):
            held_of[rid] = [(v[0], v[1]) for v in held["volumes"]]

    def collects(rid, wid, market, medium):
        main = main_of.get((wid, market, medium))
        if main in (None, rid):
            main = orid_of.get(rid)
        return bool(main) and main != rid and collects_by_count(line_vols.get(rid, []), line_vols.get(main, []))
    for rid, wid, market, medium, publisher, status, parent_rl, wtitle, lname in lines:
        sid = mapping[rid]
        is_main = 1 if main_of.get((wid, market, medium)) == rid else 0
        is_named = (not lname) or normalize(lname) == normalize(wtitle)
        parent_sid = mapping.get(parent_rl or (None if is_named else named_line.get((wid, market, medium))))
        if parent_sid == sid:
            parent_sid = None
        # Native-script titles are only legitimate on a line in its own origin market;
        # a licensed line's readers cannot use them (spec: fix round 1, controller finding).
        # An UNKNOWN origin is not the same as "this market IS the origin": a work with
        # only an EN line (no JP/KR/CN/TW counterpart at all) is never native for CJK
        # script (fix round 3 -- Jack Frost's en-only line was exporting raw Hangul).
        om = origin_of.get((wid, medium))
        native_script_ok = (om == market) if om is not None else (market in ORIGIN)

        vols = src.execute("""SELECT id, number, title, release_date, release_date_precision,
                                     isbn13, isbn10, format, release_date_type
                              FROM volume WHERE release_line_id=? ORDER BY rowid""", (rid,)).fetchall()
        comp_vol, comp_ch, ch_lists = {}, {}, {}
        for vid, contains, ref_list in src.execute(
                """SELECT volume_id, contains, ref_list FROM composition c
                   WHERE c.volume_id IN (SELECT id FROM volume WHERE release_line_id=?) ORDER BY c.rowid""", (rid,)):
            if contains == "volume":
                comp_vol[vid] = ref_list
            else:
                ch_lists.setdefault(vid, []).append(json.loads(ref_list))
        plain = {int(v[1]): v[0] for v in reversed(vols) if str(v[1]).strip().isdecimal() and v[0] in ch_lists}
        for n, picked in pick_chapters({n: ch_lists[vid] for n, vid in plain.items()}).items():
            comp_ch[plain[n]] = json.dumps(picked)
        for vid, ls in ch_lists.items():
            comp_ch.setdefault(vid, json.dumps(ls[0]))
        ints_written, dated, years, is_omni = set(), 0, [], 0
        run = prefix_run([v[1] for v in vols])
        for vid, num, title, rdate, prec, i13, i10, fmt, rtype in vols:
            num = run.get(str(num).strip(), num)
            c = comp_vol.get(vid)
            cover_url, cover_src = pick_cover(covers.get(vid) or {}, market)
            day = rdate if (rdate and prec == "day" and len(rdate) == 10) else None
            if rdate:
                years.append(int(rdate[:4]))
            try:
                iv = int(num)
                if iv < 0:
                    raise ValueError
            except (TypeError, ValueError):
                out.execute("""INSERT OR IGNORE INTO volumes_special
                    (gcd_series_id,volume_label,title,release_date,isbn13,page_count,composition)
                    VALUES(?,?,?,?,?,?,?)""", (sid, str(num), title, rdate, i13, pages.get(vid), c))
                n_special += 1
                continue
            title_out = title_for_export(title, lname or wtitle, native_script_ok, title_drops,
                                         trusted=vid in trusted_titles)
            if title_out:
                n_title_kept += 1
            cur = out.execute("""INSERT OR IGNORE INTO volumes
                (gcd_series_id,volume_number,title,release_date,isbn13,isbn10,page_count,
                 composition,release_date_precision,release_date_raw,volume_chapters,tome_id,
                 cover_url,cover_source,release_date_type)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (sid, iv, title_out, day, i13, i10, pages.get(vid), c, prec, rdate,
                 comp_ch.get(vid), vid, cover_url, cover_src, (rtype or "unknown") if rdate else None))
            if cur.rowcount:
                ints_written.add(iv)
                n_vol += 1
                if day:
                    dated += 1
                # omnibus iff a READABLE volume genuinely contains >1 original
                # volume; a range-labelled special ('17-18') does not count
                if c and len(json.loads(c)) > 1:
                    is_omni = 1
        # is_omni: a volume lists the original volumes it holds. A line can also SAY it is an omnibus and list
        # nothing -- its name (omnibus_named), or the catalogue's line format (DNB's edition statement, 'Massiv').
        # It ships flagged all the same (a consumer must not read its 6 books as volumes 1-6 of the original);
        # no composition is invented for it, and everything below that needs the list still asks is_omni.
        flagged = 1 if (is_omni or line_format.get(rid) == "omnibus" or omnibus_named(lname, wtitle)
                        or (edition_named(lname, wtitle) and collects(rid, wid, market, medium))) else 0
        if flagged and not is_omni:
            named_omni.append(rid)
        n_omni += flagged
        # A straight-translation line carries no composition in the published file
        # (the pipeline writes `contains` only for omnibus lines; a corrected line
        # writes `[N]` for every volume so the cross-market mapping can see it).
        # Nulling it here keeps `is_omnibus=0 ⇒ composition IS NULL` true for every
        # line -- the artifact contract's rule -- and touches no existing line.
        if not is_omni:
            out.execute("UPDATE volumes SET composition=NULL WHERE gcd_series_id=? AND composition IS NOT NULL", (sid,))

        # volume_count = rows a consumer can actually read. Counting every row
        # (specials, duplicates) made Mangarr create Books with nothing behind them.
        w_status, w_year = work_facts.get(wid, (None, None))
        reach = set(ints_written)
        for cj in comp_vol.values():
            reach.update(n for n in json.loads(cj) if isinstance(n, int))
        orid = orid_of[rid]
        orig_sid = mapping.get(orid) if orid else None
        if orid and not is_omni:
            # A licensed line with a counterpart: its own dates against the origin's
            # (export/line_status.py). Named or not no longer matters -- an arc has an
            # arc to compare with.
            group = (wid, market, planned[rid]["medium"] if rid in planned else medium)
            top = max(reach) if reach else None
            judge = lambda goes_on=False, extent=None: line_status(
                w_status, is_named, top, last_dated_of.get(rid), int_max.get(orid),
                last_dated_of.get(orid), TODAY, first_dated=run_dated_of.get(rid, (None, None))[0],
                origin_run_end=run_dated_of.get(orid, (None, None))[1],
                sibling=siblings[group] > 1, goes_on=goes_on, extent=extent,
                # thick books by their page counts, or by the line's own word: one flagged as an omnibus by its
                # name or format lists no contents (is_omni is 0, so it comes here), and its 6 books may be all 18
                thick=bool(flagged) or thick_books(p for _, p in line_vols.get(rid, ())),
                kept_up=market in KEPT_UP_MARKETS, holes=has_holes(n for n, _ in line_vols.get(rid, ())))
            # Stalled by its list alone? Not when the edition is known to have gone on past it: a sibling carries
            # its numbers on, or the library holds later volumes and the edition read that far is not stalled
            carried_on = top is not None and any(one_edition(house(publisher), h) for h in starts[group].get(top + 1, ()))
            extent = held_extent(held_of.get(rid), top, last_dated_of.get(rid))
            mangarr_status = judge(carried_on, extent)
            if judge() == "stalled":
                went_on["sibling" if carried_on else "library" if mangarr_status != "stalled" else
                        "stopped" if extent else "nothing later known"] += 1
        else:
            # Origin-market lines, omnibus lines and lines with no counterpart keep the
            # work's status, with the reach correction as before.
            st = status or (w_status if is_named else None)
            oc = int_max.get(orid, 0) if orid else None
            if st == "ended" and oc and (max(reach) if reach else 0) < oc:
                st = "ongoing"
            mangarr_status = {"ended": "completed", "ongoing": "ongoing"}.get(st or "", None)
        transitions[(prev_status.get(rid), mangarr_status)] += 1
        if mangarr_status == "stalled" and prev_status.get(rid) != "stalled":
            newly_stalled.append((lname or wtitle, MARKET_LANG.get(market, market.lower()),
                                  max(reach) if reach else None, int_max.get(orid),
                                  last_dated_of.get(rid), last_dated_of.get(orid)))
        lang = MARKET_LANG.get(market, market.lower())
        out_name, out_medium = ((planned[rid]["name"], planned[rid]["medium"]) if rid in planned
                                else (lname or wtitle, medium))
        named = (market, is_main, dnb_line_name.get(rid), official_titles.get((wid, lang)),
                 bnf_line_name.get(rid) if rid in born else None)
        local = local_name_for(*named, native_titles.get(wid))
        if local is not None and local_name_for(*named) is None:
            infobox_named.append(rid)               # the infobox's title: a name to show, never a search term (meta)
        out.execute("""INSERT OR REPLACE INTO series
            (gcd_series_id,name,year_began,publisher,language,is_omnibus,volume_count,status,
             orig_series_id,medium,dated_count,is_main,tome_id,tome_work_id,parent_series_id,author,
             country,local_name)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (sid, out_name, min(years) if years else w_year, publisher,
             lang, flagged, len(ints_written), mangarr_status,
             orig_sid, out_medium, dated, is_main, rid, wid, parent_sid, work_authors.get(wid),
             market, local))
        out.execute("INSERT OR REPLACE INTO id_map VALUES(?,?, 'release_line')", (rid, sid))
        n_series += 1
        alias_rows.append((sid, rid, wid, is_main, lname, wtitle))

    # Round C lookup guard (spec §3.1): replay Mangarr's title Rank over the EN lines as written; a rename that
    # moves a lookup to another work or across the comic/novel class is held. To a fixpoint: reverting a held
    # line changes the field for the others.
    if DISPLAY_NAMES:
        cols = "tome_id, tome_work_id, name, language, medium, is_omnibus, dated_count, volume_count, gcd_series_id"
        after0 = [dict(zip(("tome_id", "work_id", "name", "language", "medium", "is_omnibus", "dated_count",
                            "volume_count", "gcd_series_id"), r))
                  for r in out.execute("SELECT %s FROM series WHERE language='en' ORDER BY tome_id" % cols)]
        before = [dict(c, name=pipe[c["tome_id"]][0], medium=pipe[c["tome_id"]][1]) for c in after0]
        written = {t: (pl["name"], pl["medium"]) for t, pl in planned.items()}
        # Origin guard (controller ruling, round C build 1): a licensed line and an origin-market line pair by
        # written name (the contract's status rule, Mangarr). A licensed line renamed to the name of a same-work,
        # same-medium origin-market line that is NOT its orig_series_id line would pair falsely (the FR "A
        # Condition Called Love (Médias)" renamed onto the JA MAIN line, not its JA Médias origin) -> held.
        origin_langs = ("ja", "ko", "zh")
        lang_of = {rid: MARKET_LANG.get(market, market.lower()) for rid, wid, market, *_ in lines}

        def origin_holds():
            by_name = {}
            for o, pl in planned.items():
                if lang_of[o] in origin_langs:
                    by_name.setdefault((line_of[o][0], pl["medium"], pl["name"]), set()).add(o)
            new = set()
            for t, pl in planned.items():
                if lang_of[t] in origin_langs or (pl["name"], pl["medium"]) == pipe[t]:
                    continue
                if by_name.get((line_of[t][0], pl["medium"], pl["name"]), set()) - {orid_of[t]}:
                    hold(t, "held-origin")
                    new.add(t)
            return new

        for _ in range(5):
            after = [dict(c, name=planned[c["tome_id"]]["name"], medium=planned[c["tome_id"]]["medium"])
                     for c in after0]
            rc_picks = {}       # the last pass's replay (the written values): the report's lookup column
            new = {t for t in lookup_holds(before, after, rc_picks) if planned[t]["held"] != "held-lookup"}
            for t in new:
                hold(t, "held-lookup")
            # a revert can recreate a within-work clash (fix I3): re-run that guard on the written values
            if not (new | clash_holds() | origin_holds()):
                break
        else:
            raise AssertionError("round C lookup guard did not converge in 5 passes")
        for t in sorted(planned):
            if (planned[t]["name"], planned[t]["medium"]) != written[t]:
                out.execute("UPDATE series SET name=?, medium=? WHERE tome_id=?",
                            (planned[t]["name"], planned[t]["medium"], t))

    for sid, rid, wid, is_main, lname, wtitle in alias_rows:
        # ---- aliases -------------------------------------------------------
        # Main line: the work's titles in every language (raw article names AND
        # the cleaned work title -- raw names like "Liste des chapitres de X"
        # match no folder, cleaned ones do), plus subtitle-stripped heads unless
        # the head is some OTHER work's title.
        # Sub-line: only its own name and its bare sub-title when that is
        # specific enough (3+ tokens, not a generic heading) -- so a folder named
        # after the arc ("A Day in the Capital") can still resolve.
        # EVERY line carries its own name, and a sub-line also carries its bare
        # arc title ("Re:Zero (Truth of Zero)" -> "Truth of Zero"). The main
        # line ADDITIONALLY carries the work's titles in every language, plus
        # the official-English and redirect titles main_titles.py collected.
        #
        # These used to be either/or, so whichever arc happened to be the
        # market's main line lost its arc alias and became unreachable by the
        # only name a folder ever uses -- Re:Zero's "The Sanctuary and the Witch
        # of Greed" resolved to nothing at all.
        cands = [(lname or wtitle, False, None, "line")]
        names = (lname,)
        if pre_corr.get(rid) and pre_corr[rid] != lname:
            cands.append((pre_corr[rid], False, None, "line"))
            names += (pre_corr[rid],)
        for nm in names:
            raw = _line_raw(nm, wtitle)
            # GENERIC as before the heading cleanup (HELD = what the round added): a heading group the
            # collision guard holds keeps its heading-word alias, as it shipped before the round (fix F1)
            if raw and raw != nm and len(normalize(raw).split()) >= 3 and not (GENERIC.match(raw) and not HELD.match(raw)):
                cands.append((raw, False, None, "line"))
        if is_main:
            # Same query, same order as before (the PK index orders it); only the columns grew.
            # Alternative titles that are titles (2026-12-01): a raw Wikipedia page name ("List of X chapters",
            # "X (manga)") ships only as its cleaned form -- the raw never matched a folder, it only read as a
            # title in every consumer's list.
            for alias, alang, akind in src.execute(
                    "SELECT title, language, kind FROM work_title WHERE work_id=?", (wid,)):
                if alias:
                    cands.append((work_title(alias) or alias, True, alang, akind))
            cands.append((wtitle, True, None, "line"))
        # round C: the written display name LAST, so it only adds a row no existing candidate already owns
        # (series_alias keeps the first insert: prepending it took a work title's language/kind, fix I1)
        if rid in planned and planned[rid]["name"] != (lname or wtitle):
            cands.append((planned[rid]["name"], False, None, "line"))

        def owned_by_another_work(text):
            """True when this string is some OTHER work's own title -- the
            guard that keeps 'Attack on Titan' off 'Attack on Titan: Before the
            Fall', and now also keeps a shared redirect off the wrong work."""
            return bool(other_titles.get(normalize(text), set()) - {wid})

        seen = set()
        # Alternative titles that are titles (2026-12-01): the normalize() form Mangarr's folder lookup needs
        # is a row of kind 'search', never a title of the source's kind ("ii" from a katakana title ending
        # in II read as an official title). The lookup ignores kind; title lists can skip it.
        def kind_of(a, source):
            return "search" if a != source and a == normalize(source) else akind

        def keep_form(a, source):
            # a normalize() form of one character is no search key (alias policy 3): "3" from ルパン3世, "s" from
            # Sランク... -- a folder named "3" is no series. Two characters stay ("86", "h h" for H×H).
            return not (a != source and a == normalize(source) and len(a.replace(" ", "")) < 2)
        for alias, work_level, alang, akind in cands:
            # A work-level alias is only as trustworthy as its uniqueness; a
            # line's own name is always kept, since that IS what it is called.
            if work_level and owned_by_another_work(alias):
                continue
            for a in variants(alias, with_heads=False):
                if a.lower() not in seen and keep_form(a, alias):
                    seen.add(a.lower())
                    out.execute("""INSERT OR IGNORE INTO series_alias (gcd_series_id, alias, language, kind)
                                   VALUES(?,?,?,?)""", (sid, a, alang, kind_of(a, alias)))
                    n_alias += 1
            if not work_level:
                continue
            for head in heads(alias):
                if owned_by_another_work(head):
                    continue          # 'Attack on Titan' belongs to another work
                if len(head_works.get(normalize(head), ())) > 1:
                    continue          # 'Transformers': two works produce it (alias policy 3)
                for a in (head, normalize(head)):
                    if a and a.lower() not in seen and keep_form(a, head):
                        seen.add(a.lower())
                        out.execute("""INSERT OR IGNORE INTO series_alias (gcd_series_id, alias, language, kind)
                                       VALUES(?,?,?,?)""", (sid, a, alang, kind_of(a, head)))
                        n_alias += 1

    # id_redirect, chains collapsed to ids present in this artifact; retired integers reserved.
    # Work ids are present too (series.tome_work_id): a merged work's redirect
    # (tier0/carried_ids.py) must reach the artifact like a line's.
    present = {r[0] for r in out.execute("SELECT tome_id FROM series")} | \
              {r[0] for r in out.execute("SELECT tome_id FROM volumes")} | \
              {r[0] for r in out.execute("SELECT DISTINCT tome_work_id FROM series")}
    series_of_vol = dict(out.execute("SELECT v.tome_id, s.tome_id FROM volumes v JOIN series s USING(gcd_series_id)"))
    int_of = dict(out.execute("SELECT tome_id, gcd_series_id FROM series"))
    n_redirect = n_stale = 0
    for old_id in sorted(redirect):
        new_id = final(old_id)
        if old_id in present:
            n_stale += 1             # its id is live again: the row is stale, never exported
            continue
        if new_id not in present:
            continue
        entity, reason = redirect_meta[old_id]
        old_int = mapping.get(old_id) if entity == "release_line" else None
        new_int = int_of.get(new_id) or int_of.get(series_of_vol.get(new_id))
        out.execute("INSERT OR REPLACE INTO id_redirect VALUES(?,?,?,?,?,?)",
                    (old_id, new_id, entity, reason, old_int if old_int != new_int else None, new_int))
        n_redirect += 1
    print("  id_redirect: %d rows%s" % (n_redirect, "; %d stale (old id present again) not exported" % n_stale
                                        if n_stale else ""))
    used = {r[0] for r in out.execute("SELECT int_id FROM id_map")}
    for old_id, i in mapping.items():
        if i not in used and old_id not in int_of:
            out.execute("INSERT OR IGNORE INTO id_map VALUES(?,?, 'retired')", (old_id, i))
            used.add(i)

    # Hand-checked alias corrections (corrections/aliases.json). Applied last so
    # a correction always reaches the artifact, and asserted by test_artifact.py
    # so one that stops landing fails the build instead of vanishing quietly.
    n_corr = 0
    for line_id, alias in load_aliases():
        sid = mapping.get(line_id)
        if sid is None or not out.execute(
                "SELECT 1 FROM series WHERE gcd_series_id=?", (sid,)).fetchone():
            raise SystemExit(
                "corrections/aliases.json: release line %s is not in this catalogue --\n"
                "fix or remove the entry (see corrections/README.md)" % line_id)
        for a in variants(alias, with_heads=False):
            n_corr += out.execute(
                """INSERT OR IGNORE INTO series_alias (gcd_series_id, alias, language, kind)
                   VALUES(?,?,NULL,'correction')""", (sid, a)).rowcount

    # Romanised titles of library-born works stay (2026-11-06). A KR/CN work's romanised title comes from the
    # libraries' original-title fields, and DNB's sits on the publisher-supplied announcement record: once DNB
    # catalogues the volume the 240 is gone, the share of volumes carrying it falls under build_dnb's half, and
    # the title left work_title -- six works lost a published alias this way in one week (run 42139196651:
    # "Jigojisun", "Dwaejiuri", ...), which E1 rightly refuses, and listing each loss in ALIAS_LOSS_OK would be a
    # manual step every week. The title was read from a CC0 record and is still the work's title, so a romanised
    # alias row the carry ships stays on its line, as it shipped: only for a work in catalogue meta krcn:ids
    # `works` (a Wikipedia work's alias loss stays E1's to judge), never a string that is another work's own
    # title. Before the removals below, so a curated removal still wins. 2026-11-23: the original's own-script
    # official title the same way (Positively yours lost '아기가 생겼어요' when DNB catalogued vols 1-5 as parts
    # of their set, whose 240 is the romanised form only; the Korean 240 sits on the announcement records), never
    # a title in the line's own language -- a DNB title fix of the German name stays E1's to judge.
    lib_works = set(json.loads((src.execute("SELECT value FROM meta WHERE key='krcn:ids'").fetchone()
                                or ["{}"])[0]).get("works", []))
    line_now = {t: (i, w) for i, t, w in out.execute("SELECT gcd_series_id, tome_id, tome_work_id FROM series")}
    n_roman = n_orig = 0
    for tid, alias, alang, akind in carry_roman:
        sid, wid = line_now.get(tid, (None, None))
        if sid is None or wid not in lib_works or other_titles.get(normalize(alias), set()) - {wid}:
            continue
        n = out.execute("""INSERT OR IGNORE INTO series_alias (gcd_series_id, alias, language, kind)
                           VALUES(?,?,?,?)""", (sid, alias, alang, akind)).rowcount
        # ... with its normalize() form, the row Mangarr's lookup queries (2026-12-13). Since alias policy 2 that
        # form is a row of its own (kind 'search'), which the carry query does not read: the first title to
        # leave the catalogue under that policy kept its row and lost its lookup key, and E1 stopped the weekly
        # build (run 49184742069, 'sss class revival hunter 01'). Made as the loop above makes it: no form of one
        # character, none when the line already carries that text in any capitals.
        form = normalize(alias)
        if n and form != alias and len(form.replace(" ", "")) >= 2 and not out.execute(
                "SELECT 1 FROM series_alias WHERE gcd_series_id=? AND alias=? COLLATE NOCASE", (sid, form)).fetchone():
            out.execute("INSERT INTO series_alias (gcd_series_id, alias, language, kind) VALUES(?,?,?,'search')",
                        (sid, form, alang))
        if akind == "romanized":
            n_roman += n
        else:
            n_orig += n

    # Curated alias REMOVALS (2026-09-23 cleanup, item 2): an exact string on an
    # exact line, not a rule. The automated version of this -- drop any alias
    # whose normalized form equals a volume title -- was tried (followups-0923)
    # and reverted: it deleted 360 aliases when only ~30 were actually bad,
    # including every native-script series name whose ASCII normalize() is the
    # empty string. Applied last, after every other alias source, so it always
    # wins regardless of which stage produced the string; deletes BOTH the raw
    # string as written and its normalize() form (the two rows `variants()`
    # would have inserted for it), since Mangarr's own lookup queries the
    # normalized form. Raises when a removal deletes nothing: the export
    # regenerates every alias from scratch each run, so a removal that matches
    # 0 rows means the string or line is stale, the same "fails loudly" contract
    # every other correction has (asserted again in export/test_artifact.py).
    n_removed = 0
    for line_id, alias in load_alias_removals():
        sid = mapping.get(line_id)
        if sid is None or not out.execute(
                "SELECT 1 FROM series WHERE gcd_series_id=?", (sid,)).fetchone():
            raise SystemExit(
                "corrections/aliases.json (remove): release line %s is not in this catalogue --\n"
                "fix or remove the entry (see corrections/README.md)" % line_id)
        gone = out.execute("DELETE FROM series_alias WHERE gcd_series_id=? AND alias IN (?,?)",
                           (sid, alias, normalize(alias))).rowcount
        if not gone:
            raise SystemExit(
                "corrections/aliases.json (remove): %r is not an alias of release line %s --\n"
                "fix or remove the entry (see corrections/README.md)" % (alias, line_id))
        n_removed += gone

    # Preferred Edition (2026-09-24): lines per language, for Mangarr's edition picker.
    markets = dict(out.execute("""SELECT language, COUNT(*) FROM series
                                  WHERE language IS NOT NULL GROUP BY language ORDER BY language"""))

    # Round C report (spec §3.3): every line whose written name or medium differs from the pipeline's, or held.
    # lookup: for a renamed EN line, the lookup guard's replay of the written values ("unchanged" when every
    # pick stays put), per query: comic:<before pick>-><after pick>; novel:...
    def lookup_col(t):
        q_order, by_q = [], {}
        for q, cls, b, a in rc_picks.get(t, []):
            if q not in by_q:
                q_order.append(q)
            by_q.setdefault(q, []).append("%s:%s\u2192%s" % (cls, b or "-", a or "-"))
        if all(b == a for _, _, b, a in rc_picks.get(t, [])):
            return "unchanged"
        return " | ".join(("%s " % json.dumps(q, ensure_ascii=False) if len(q_order) > 1 else "")
                          + "; ".join(by_q[q]) for q in q_order)

    rc_rows = []
    if DISPLAY_NAMES:
        for rid in sorted(planned):
            p = planned[rid]
            if (p["name"], p["medium"]) != pipe[rid] or p["held"]:
                renamed_en = lang_of[rid] == "en" and p["name"] != pipe[rid][0]
                rc_rows.append([rid, line_of[rid][0], line_of[rid][1], pipe[rid][1], p["medium"], pipe[rid][0],
                                p["name"], ",".join(p["rules"]), p["held"] or "",
                                lookup_col(rid) if renamed_en else ""])
    round_c_names = json.dumps({
        "renamed": sum(1 for r in rc_rows if r[5] != r[6]),
        "retagged": sum(1 for r in rc_rows if r[3] != r[4]),
        "held": dict(sorted(collections.Counter(r[8] for r in rc_rows if r[8]).items()))}, sort_keys=True)
    # ... plus one row per stage-4c2 decision (tier0/round_c_merge.py roundc:merged). One row per tome_id: a
    # kept candidate that also has a name/medium row above folds into it (rules and held joined with ",").
    # A merged line is gone from the catalogue: its name comes from stage 4c2 (meta roundc:names), else the
    # carry (its series row, else its round_c_merges row); medium/work/market and the new name are the
    # target's. A kept / carry-conflict row is the candidate's own line, with its pipeline medium.
    rc_names = json.loads((src.execute("SELECT value FROM meta WHERE key='roundc:names'").fetchone() or ["{}"])[0])
    cand_name = lambda cand: (pipe[cand][0] if cand in pipe else rc_names.get(cand)
                              or carry_names.get(cand) or carry_rc_names.get(cand) or "")
    if DISPLAY_NAMES:
        row_of = {r[0]: r for r in rc_rows}
        for d in sorted(json.loads((src.execute("SELECT value FROM meta WHERE key='roundc:merged'").fetchone()
                                    or ["[]"])[0]), key=lambda d: (d[0], d[1])):
            cand, target, kind, verdict_ = d[0], d[1], d[2], d[3]
            rule = "carry-conflict" if verdict_ == "carry-conflict" else (
                "kept" if verdict_ == "kept" else "%s-%s" % (kind or "T", verdict_))
            merged_in = verdict_ in ("extend", "duplicate")
            reason = (d[7] if len(d) > 7 else "") or ""
            held = "verdict:" + verdict_ if reason == "verdict" else reason
            home = target if merged_in else cand
            if home not in pipe and target in pipe:
                home = target
            if home not in pipe:
                continue
            if cand in row_of:
                r = row_of[cand]
                r[7] = ",".join(x for x in (r[7], rule) if x)
                r[8] = ",".join(x for x in (r[8], held) if x)
                continue
            after = (planned.get(home) or {"name": pipe[home][0]})["name"]
            medium = pipe[home][1] if home == cand else (planned.get(home) or {"medium": pipe[home][1]})["medium"]
            row_of[cand] = [cand, line_of[home][0], line_of[home][1], medium, medium, cand_name(cand), after,
                            rule, held, ""]
            rc_rows.append(row_of[cand])
    # Unmatched disambiguators (spec §3.1 rule 1): a work's primary title ending in an ASCII " (...)" that
    # DISAMBIG does not strip -- the candidates for a new disambiguator word, with the work's line count
    rc_unmatched = []
    if DISPLAY_NAMES:
        nlines, wt = collections.Counter(), {}
        for rid, wid, *_rest, wtitle, lname in lines:
            nlines[wid] += 1
            wt[wid] = wtitle
        for wid in sorted(wt):
            m = re.search(r" \(([^()]*)\)$", wt[wid] or "")
            if m and not DISAMBIG.search(wt[wid]):
                rc_unmatched.append([wid, wt[wid], m.group(1), str(nlines[wid])])
    # Mainless groups (finding 5 of the round C final review): a medium retag (rule M) can leave a (work,
    # language, medium) group of the written series without its main line. is_main is not changed; the groups
    # are listed in build/round-c-mainless.tsv (a separate file keeps round-c-report.tsv one row per tome_id)
    rc_mainless = []
    if DISPLAY_NAMES:
        groups, had_main = {}, set()
        for t, wid, lang, medium, is_main in out.execute(
                "SELECT tome_id, tome_work_id, language, medium, is_main FROM series ORDER BY tome_id"):
            groups.setdefault((wid, lang, medium), []).append((t, is_main))
            if is_main and t in pipe:
                had_main.add((wid, lang, pipe[t][1]))
        for (wid, lang, medium), g in sorted(groups.items(), key=lambda kv: tuple(x or "" for x in kv[0])):
            retagged = any(t in planned and planned[t]["medium"] != pipe[t][1] for t, _ in g)
            lost = (wid, lang, medium) in had_main
            if not any(m for _, m in g) and (retagged or lost):
                rc_mainless.append([wid or "", lang or "", medium or "", ",".join(t for t, _ in g)])

    src_counts = dict(src.execute("SELECT source, COUNT(*) FROM claim GROUP BY source"))
    dnb_degraded = (src.execute("SELECT value FROM meta WHERE key='dnb:degraded'").fetchone() or [None])[0]
    # an offline build of the complete DNB cache (the CI probe found DNB unreachable; tier0/build_dnb.py
    # offline_note): publishable, and the manifest says the German data was not refreshed
    dnb_offline = (src.execute("SELECT value FROM meta WHERE key='dnb:offline'").fetchone() or [None])[0]
    # tier0/carried_ids.py merge (stage 4c): [duplicate line id, surviving line] pairs, carried so
    # the next build merges the same duplicate the same way (not a consumer field)
    merged_lines = json.dumps(sorted([d[2], d[3]] for d in json.loads(
        (src.execute("SELECT value FROM meta WHERE key='carried:merged'").fetchone() or ["[]"])[0])))
    # tier0/round_c_merge.py (stage 4c2): [candidate line, target line, verdict, kind, candidate name] for
    # the merges it applied (not kept / carry-conflict), carried so the next build re-applies them by id
    # (spec §3.2); the name only names the line in the next build's report (readers accept 3-5 elements)
    round_c_merges = json.dumps(sorted([d[0], d[1], d[3], d[2], cand_name(d[0])] for d in json.loads(
        (src.execute("SELECT value FROM meta WHERE key='roundc:merged'").fetchone() or ["[]"])[0])
        if d[3] in ("extend", "duplicate")))
    # tier0/round_c_merge.py kind X (an edition under two works): [line, the work it now belongs to] for each
    # line moved onto another work with its id kept, carried so the next build re-homes it by id even when the
    # titles stop naming the target (tier0/round_c_merge.read_carry_rehomed)
    round_c_rehomed = json.dumps(sorted([d[0], d[2]] for d in json.loads(
        (src.execute("SELECT value FROM meta WHERE key='roundc:rehomed'").fetchone() or ["[]"])[0])))
    # carried merges this build refused (verdict carry-conflict): the candidate ships again on purpose, so
    # export/test_artifact.py's re-ship gate exempts exactly these ids -- [candidate, target, reason]
    round_c_conflicts = json.dumps(sorted([d[0], d[1], d[7] if len(d) > 7 else ""] for d in json.loads(
        (src.execute("SELECT value FROM meta WHERE key='roundc:merged'").fetchone() or ["[]"])[0])
        if d[3] == "carry-conflict"))
    # KR/CN (stage 3f): a degraded LoC / BnF refresh (publish.sh refuses it, like dnb_degraded), and the
    # library-born works and lines, listed for the next build's carry lookup (krcn_identity.read_carry,
    # plan P3) -- only ids this artifact actually ships (R6: a held line's id never reaches it)
    loc_degraded = (src.execute("SELECT value FROM meta WHERE key='loc:degraded'").fetchone() or [None])[0]
    bnf_degraded = (src.execute("SELECT value FROM meta WHERE key='bnf:degraded'").fetchone() or [None])[0]
    krcn_ids = (src.execute("SELECT value FROM meta WHERE key='krcn:ids'").fetchone() or [None])[0]
    if krcn_ids:
        ids = json.loads(krcn_ids)
        ship_l = {r[0] for r in out.execute("SELECT tome_id FROM series")}
        ship_w = {r[0] for r in out.execute("SELECT DISTINCT tome_work_id FROM series")}
        kept = dict(ids, works=[w for w in ids.get("works", []) if w in ship_w],
                    created=[w for w in ids.get("created", []) if w in ship_w],
                    lines={t: s for t, s in ids.get("lines", {}).items() if t in ship_l})
        dropped = sorted(set(ids.get("works", []) + ids.get("created", [])) - ship_w) + \
            sorted(set(ids.get("lines", {})) - ship_l)
        if dropped:
            print("  krcn_ids: %d id(s) not in this artifact, not carried: %s" % (len(dropped), dropped[:10]))
        krcn_ids = json.dumps(kept, sort_keys=True)
    try:
        krcn_lines = {"roles": dict(src.execute("SELECT role, COUNT(*) FROM krcn_line GROUP BY 1")),
                      "by_market": {m: dict(src.execute("SELECT role, COUNT(*) FROM krcn_line WHERE market=? GROUP BY 1",
                                                        (m,)))
                                    for m in ("DE", "EN", "FR")}}
    except sqlite3.OperationalError:
        krcn_lines = {}
    try:
        dnb_lines = {"roles": dict(src.execute("SELECT role, COUNT(*) FROM dnb_line GROUP BY 1")),
                     "exported_tiers": dict(src.execute("""SELECT tier, COUNT(*) FROM dnb_line
                                                           WHERE role='linked' GROUP BY 1"""))}
    except sqlite3.OperationalError:
        dnb_lines = {}
    for k, v in [
        ("schema_version", "2"),
        ("generator", "opentome"),
        ("generated_at", NOW),
        ("source", "OpenTome — reconciled from Wikipedia, openBD, Open Library, BnF, DNB, Library of Congress, "
                   "LNRelease, mangarelease, Penguin Random House, Media Arts Database"),
        # BnF's Etalab licence and openBD's terms both REQUIRE retained attribution; DNB's
        # CC0 does not, but naming it is accurate. Names only the sources the pipeline
        # actually reads; LICENSE-DATA.md carries this string byte-for-byte -- change both
        # together.
        # The release lists' MIT licence asks for its copyright and permission notice with a copy: LICENSE-DATA.md
        # carries both, and export/test_artifact.py run_release_lists fails a build that carries the list uncredited.
        ("attribution", "Bibliographic data: Bibliotheque nationale de France (Licence Ouverte/Open Licence); "
                        "Deutsche Nationalbibliothek (CC0); Library of Congress (US government work; LoC-created "
                        "records only); LNRelease and mangarelease (MIT licence, Copyright (c) 2023 LNRelease; release "
                        "days and ISBNs they read on the publishers' own pages); Penguin Random House (title data service: "
                        "on-sale days, ISBNs and page counts); Media Arts Database, National Center for Art Research, "
                        "Japan (CC BY 4.0; edited: page counts, volumes and ISBNs of Japanese manga, some from National "
                        "Diet Library records, CC BY 4.0); openBD; Open Library / Internet Archive; "
                        "Wikipedia contributors (facts only). Cover art is not included."),
        ("licence", "Free/non-commercial use. openBD and Open Library terms are non-commercial; "
                    "see docs/legal-position.md before any paid use."),
        ("gcd_dump", "opentome-" + NOW[:10]),
        ("volumes_special_count", str(n_special)),
        ("omnibus_lines", str(n_omni)),
        # the flagged lines that list no original volumes (flagged by name / line format): the contract test
        # accepts is_omnibus=1 without a multi-entry composition for these ids only
        ("omnibus_lines_named", json.dumps(sorted(named_omni))),
        ("correction_aliases", str(len(load_aliases()))),
        ("correction_alias_removals", str(n_removed)),
        ("romanised_aliases_carried", str(n_roman)),
        ("original_aliases_carried", str(n_orig)),
        # Every excluded.json work id, so corrections.py --check can accept one
        # after a publish actually removes it from `series` (see corrections/
        # README.md, "excluded.json") instead of reporting it stale forever.
        ("excluded_works", json.dumps(load_exclusions())),
        # ... and the lines a keep_lines entry took out of its work in this build (stage 5b's record): the ids gate
        # exempts exactly these, so a kept line that left under a new name still needs its redirect
        ("excluded_removed_lines", json.dumps(sorted(removed_lines(src)))),
        # The Japanese main lines whose local_name is the work's infobox title (no Japanese article names them):
        # a name to show. export/resolve_anilist.py searches a line by its native title and leaves these out.
        ("local_name_from_infobox", json.dumps(sorted(infobox_named))),
        # Publishing is gated on this being exactly "opentome": merge_aliases.py
        # overwrites it with the name of any artifact it merged aliases from, so
        # a build that is not clean-room fails the check rather than passing it
        # by omission. Fail-closed, not fail-open.
        ("alias_provenance", "opentome"),
        ("claim_sources", json.dumps(src_counts)),
        # Preferred Edition (2026-09-24): lines per language, for Mangarr's edition picker
        ("markets", json.dumps(markets, sort_keys=True)),
        # DNB line tally (tier0/build_dnb.py): the measure gate's link-rate floor reads it
        ("dnb_lines", json.dumps(dnb_lines)),
        # KR/CN line tally (stage 3f, krcn_line: held and review included) -- the measure gate reads it
        ("krcn_lines", json.dumps(krcn_lines, sort_keys=True)),
        ("composition_semantics", "volumes.composition = original-market volume numbers this "
                                  "volume contains (omnibus). Chapters are in volume_chapters."),
        ("release_date_semantics", "release_date is day-precision only; coarser values are in "
                                   "release_date_raw with release_date_precision; release_date_type "
                                   "says which milestone (projected = a planned month, not a publication)."),
    ] + ([("dnb_degraded", dnb_degraded)] if dnb_degraded else []) \
      + ([("dnb_offline", dnb_offline)] if dnb_offline else []) \
      + ([("krcn_ids", krcn_ids)] if krcn_ids else []) \
      + ([("loc_degraded", loc_degraded)] if loc_degraded else []) \
      + ([("bnf_degraded", bnf_degraded)] if bnf_degraded else []) \
      + ([("carried_from", carried_from)] if carried_from else []) \
      + ([("carried_sha256", carried_sha256)] if carried_sha256 else []) \
      + ([("merged_lines", merged_lines)] if merged_lines != "[]" else []) \
      + ([("round_c_merges", round_c_merges)] if round_c_merges != "[]" else []) \
      + ([("round_c_conflicts", round_c_conflicts)] if round_c_conflicts != "[]" else []) \
      + ([("round_c_rehomed", round_c_rehomed)] if round_c_rehomed != "[]" else []) \
      + ([("round_c_names", round_c_names)] if DISPLAY_NAMES else []) \
      + [("alias_policy", ALIAS_POLICY)]:
        # dnb_degraded / loc_degraded / bnf_degraded: the source failed during this build's refresh --
        # export/publish.sh refuses it; dnb_offline: DNB was unreachable before the build started, the
        # complete cache served (publish.sh accepts it and says so)
        out.execute("INSERT OR REPLACE INTO meta VALUES(?,?)", (k, v))

    # Read before publishing: what title_for_export kept vs rejected, and why (fix
    # round 1 -- wrong-script and markup titles were reaching the artifact).
    print("  titles kept %d; dropped: number-only %d, markup %d, wrong-script %d, redundant %d"
          "; prefix stripped %d" % (
        n_title_kept, title_drops["number_only"], title_drops["markup"],
        title_drops["wrong_script"], title_drops["redundant"], title_drops["prefix-stripped"]))

    # Read before publishing: every status that moved since the carry artifact, and the
    # lines that became 'stalled' (spec §6 decision 4). Also written next to the artifact.
    print("  status transitions (previous -> new):")
    for (a, b), n in sorted(transitions.items(), key=lambda kv: -kv[1]):
        if a != b:
            print("    %-10s -> %-10s %s" % (a or "NULL", b or "NULL", format(n, ",")))
    print("  not stalled, the edition went on past the list: %d carried on by a sibling line, %d held later by the "
          "national library (%d more went on and stopped again: still stalled)"
          % (went_on["sibling"], went_on["library"], went_on["stopped"]))
    print("  newly stalled: %d" % len(newly_stalled))
    # None-safe: origin_last_dated (and a tie on name+lang, e.g. two "Aria the Scarlet
    # Ammo" lines) can put a None next to a str, which a bare sorted() can't compare
    # (fix round 3, the same class of bug as the transitions sort above).
    _stalled_key = lambda r: (r[0] or "", r[1] or "", r[2] if r[2] is not None else -1)
    for name, lang, mv, om, ld, old in sorted(newly_stalled, key=_stalled_key):
        print("    %s [%s] at %s of %s, last %s (origin last %s)" % (name, lang, mv, om, ld, old))
    with open(os.path.join(os.path.dirname(os.path.abspath(out_path)), "status-transitions.tsv"), "w", encoding="utf8") as fh:
        fh.write("previous\tnew\tlines\n")
        for (a, b), n in sorted(transitions.items(), key=lambda kv: (kv[0][0] or "", kv[0][1] or "")):
            fh.write("%s\t%s\t%d\n" % (a or "NULL", b or "NULL", n))
        fh.write("\nnewly_stalled\tlanguage\tmax_vol\torigin_max\tlast_dated\torigin_last_dated\n")
        for row in sorted(newly_stalled, key=_stalled_key):
            fh.write("\t".join("" if x is None else str(x) for x in row) + "\n")
    if DISPLAY_NAMES:
        print("  round C names: %s" % round_c_names)
        with open(os.path.join(os.path.dirname(os.path.abspath(out_path)), "round-c-report.tsv"), "w",
                  encoding="utf8") as fh:
            fh.write("tome_id\twork_id\tmarket\tmedium_before\tmedium_after\tname_before\tname_after\trules\theld"
                     "\tlookup\n")
            for row in rc_rows:
                fh.write("\t".join(row) + "\n")
        with open(os.path.join(os.path.dirname(os.path.abspath(out_path)), "round-c-unmatched-disambiguators.tsv"),
                  "w", encoding="utf8") as fh:
            fh.write("work_id\twork_title\tparenthetical\tlines\n")
            for row in rc_unmatched:
                fh.write("\t".join(row) + "\n")
        with open(os.path.join(os.path.dirname(os.path.abspath(out_path)), "round-c-mainless.tsv"), "w",
                  encoding="utf8") as fh:
            fh.write("work_id\tlanguage\tmedium\ttome_ids\n")
            for row in rc_mainless:
                fh.write("\t".join(row) + "\n")
    wrong = shared_cover_ids(out.execute("SELECT tome_id, isbn13, cover_url, cover_source FROM volumes").fetchall())
    out.executemany("UPDATE volumes SET cover_url=NULL, cover_source=NULL WHERE tome_id=?", [(t,) for t in wrong])
    print("  covers dropped as another volume's picture: %d" % len(wrong))
    out.commit()
    import value_sources
    labels = value_sources.volume_sources(src_path, out_path)
    write_value_sources(out, labels)
    out.commit()
    for field in value_sources.FIELDS:
        print("  value sources, %s: %s" % (field, ", ".join(
            "%s %s" % (k, format(n, ",")) for k, n in collections.Counter(r[field] for r in labels.values() if r[field]).most_common())))
    return dict(series=n_series, volumes=n_vol, specials=n_special, aliases=n_alias,
                omnibus_lines=n_omni)


if __name__ == "__main__":
    src = sys.argv[1] if len(sys.argv) > 1 else _build("opentome.db")
    out = sys.argv[2] if len(sys.argv) > 2 else _build("manga-metadata.sqlite")
    carry = sys.argv[3] if len(sys.argv) > 3 else None
    r = export(src, out, carry)
    print("exported -> %s" % out)
    for k, v in r.items():
        print("   %-14s %s" % (k, format(v, ",")))
    print("   size           %.0f MB" % (os.path.getsize(out) / 1e6))
