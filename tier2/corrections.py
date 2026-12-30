"""Apply hand-checked corrections. See `corrections/README.md`.

Two things make this different from editing the database by hand, which is what
it replaces:

  * **It survives a rebuild.** The catalogue is rebuilt from scratch into a new
    file, so any value typed into the old one is gone. A correction is applied
    as a pipeline stage, every time.
  * **It is checked.** A correction whose target no longer exists fails the
    build instead of silently doing nothing -- this project's recurring bug is
    an operation that reports success and changes nothing.

Volume corrections are written TWICE, on purpose: to `override` (where
`tier2/resolve.py` ranks them above every source, so the confidence layer
reports `manual_override` and the provenance is honest) and onto the `volume`
row (which is what the exporter actually reads). Writing only one of the two
produces a correction that is either invisible to consumers or invisible to the
audit trail.

`--check [DIR] [--artifact PATH]` is the pull-request check: the same
validation, resolved against a PUBLISHED artifact (manga-metadata.sqlite) instead
of the pipeline database, so a contributor and CI can run it with nothing but
the repository and one download. It writes nothing.

`--anilist ARTIFACT` is stage 8a's second half: it writes corrections/anilist.json's
hand-checked AniList ids onto the exported artifact, after export/resolve_anilist.py.
"""
import argparse, datetime, json, os, re, sqlite3, sys
from urllib.request import pathname2url

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = os.path.join(ROOT, "corrections")
NOW = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")

VOLUME_FIELDS = {"release_date", "isbn13", "page_count", "title", "cover_url"}
# a cover_url correction's value: an http(s) URL picks a cover, NO_COVER removes a wrong one
NO_COVER = "none"
ORIGIN_MARKETS = ("JP", "KR", "CN", "TW")
VOLUME_KEYS = ("volume", "field", "value", "source_url", "checked")
LINE_KEYS = ("work", "market", "medium", "name", "volumes", "source_url", "checked")
# lines.json `link_work` (krcn-design R2): a library line the linker sent to review ships under
# a work a person checked. Keyed by the line's NATURAL key -- 'dnb:<IDN>', 'loc:<LCCN>',
# 'bnf:<ark>' -- because a library line's id is not known before it links. Read by the linking
# stages (tier0/build_dnb.py 3e, tier0/build_krcn.py 3f); apply_line_corrections (5b) skips it.
LINK_WORK_KEYS = ("line_key", "link_work", "source_url", "checked")
LIBRARY_KEY = re.compile(r"^(dnb|loc|bnf):\S+\Z")
WORK_ID = re.compile(r"^w_[0-9a-f]{12}\Z")
# keys of the other lines.json shapes: a link_work entry carrying one would be read by the
# medium/market/new-line consumers too (export/test_artifact.py), so it is refused
LINK_WORK_FORBIDDEN = ("volumes", "medium", "market", "line", "origin_line")
# A link_work entry may lift the KR/CN JP guard (controller ruling, 2026-09-27): "override_jp_guard":
# true with a non-empty "why" lets stage 3f attach a KR/CN library line to a work the guard protects
# (a Japanese work with no KR/CN line -- Black God / Kurokami: Korean creators, first published in
# Japan). Read by 3f only (load_jp_guard_overrides); the German JP round's out_of_scope rule is not
# a JP guard and is never lifted.
JP_GUARD_OVERRIDE = "override_jp_guard"
# lines.json `cluster_with` / `review` (the KR/CN lift, 2026-10-01): two shapes that act BEFORE stage 3f
# creates a library work. `cluster_with` unions two pooled library lines' clusters (a DE and an FR cluster
# of one series: they cluster per library by design); `review` sends a pooled line's cluster to review
# with the entry's text as the reason (a suspected duplicate a person cannot settle). Keyed by natural
# keys, like link_work; read by 3f (load_cluster_with / load_review_lines); apply_line_corrections (5b)
# skips both, as it skips link_work. A cluster_with entry STAYS after the publish, it is not cleanup:
# without it the two halves it joined are decided as separate clusters again (each frozen to the one work id).
CLUSTER_WITH_KEYS = ("line_key", "cluster_with", "source_url", "checked", "why")
REVIEW_KEYS = ("line_key", "review", "source_url", "checked")
PRE_CREATION = ("link_work", "cluster_with", "review", "new_work", "out_of_scope")
# the review queue (2026-12-02): a library line that becomes a work of its own, or that never ships
NEW_WORK_KEYS = ("line_key", "new_work", "medium", "source_url", "checked")
OUT_OF_SCOPE_KEYS = ("line_key", "out_of_scope", "source_url", "checked")
ALIAS_KEYS = ("line", "alias", "source_url", "checked")
# lines.json `line` + `volumes` (2026-12-01, docs/superpowers/specs/2026-12-01-line-volumes-correction-design.md):
# hand-checked volumes a line that EXISTS lacks, keyed by the line's own id -- the only key every line kind shares
# (a DNB / library line's id hashes its natural key, so the new-line shape, keyed by work/medium/market/name, can
# never reach it). Volume N gets _id("v_", line, N), the id every loader gives that volume, so a source that later
# carries it lands on the same id; a number the line already has writes nothing (SUPERSEDED). Applied at 5b; 3e reads
# load_line_volume_ids() so a published corrected volume is not retired before 5b brings it back.
LINE_VOLUMES_KEYS = ("line", "volumes", "source_url", "checked")
LINE_VOLUMES_ALLOWED = LINE_VOLUMES_KEYS + ("reason", "author")
# join (2026-12-02): one edition a library split into two lines -- the fragment folds into the survivor
JOIN_KEYS = ("join_into", "source_url", "checked")       # + exactly one of line (rl id) / line_key (library key)
JOIN_ALLOWED = ("line", "line_key") + JOIN_KEYS + ("reason", "author")
LINE_VOLUME_FIELDS = ("number", "release_date", "release_date_type", "isbn13", "page_count", "title")
DATE_TYPES = ("on_sale", "published", "digital")
DATE_FORM = re.compile(r"^\d{4}(?:-\d{2}(?:-\d{2})?)?\Z")
DIGITS = re.compile(r"[0-9]+\Z")
# what the later stages would silently discard (review, 2026-12-01): resolve reads a January 1 day as a bare year and
# drops a date more than two years out (tier2/resolve.write_back); the export drops a page count outside 20-2000
FUTURE_DAYS = 730
PAGES = (20, 2000)


def canon_number(n):
    """A volume number as every loader stores it: an all-digit number without leading zeros ('01' -> '1')."""
    n = str(n).strip()
    return str(int(n)) if DIGITS.match(n) else n
# A whole WORK the catalogue should not carry at all (2026-09-23 cleanup): a work
# that entered through a Wikipedia list-of-volumes page but is not in scope (The
# Walking Dead, a US comic -- Arrietty (Comics), a legitimate Japanese Ghibli
# film comic, is NOT this). Keyed on the work id tier 0 computes (`w_...`),
# stable across rebuilds the same way the medium override's line id is.
EXCLUDED_KEYS = ("work", "source_url", "checked")
# A hand-checked AniList id for a line (2026-09-24, the Worst wrong bind): the
# resolver's rules pick a valid in-tolerance match that is the wrong work, and no
# safe rule can tell -- so a person pins it. Keyed on the line's own id
# (`series.tome_id`), applied to the ARTIFACT after export/resolve_anilist.py, so
# it overrides the resolver's pick.
ANILIST_KEYS = ("line", "anilist_id", "source_url", "checked")
# An UNBIND pin (the KR/CN lift, 2026-10-01): anilist_id null (or the string "none") -- the line has no AniList
# entry and the resolver's pick was wrong. --anilist writes NULL; export/resolve_anilist.py never binds the line.
ANILIST_REQUIRED = ("line", "source_url", "checked")


def _pin_problem(e, i):
    """-> why an anilist.json entry's anilist_id is invalid, or None: a positive JSON integer (not a string, not
    a bool -- a bool is an int in Python, and `true` would pin every line to id 1), or null / "none"."""
    if "anilist_id" not in e:
        return "anilist.json[%d] is missing anilist_id -- a correction without a source is a guess (see corrections/README.md)" % i
    aid = e["anilist_id"]
    if aid is None or aid == "none":
        return None
    if isinstance(aid, bool) or not isinstance(aid, int) or aid <= 0:
        return "anilist.json[%d]: anilist_id %r is not a positive integer (or null / \"none\" to unbind)" % (i, aid)
    return None
ARTIFACT_URL = "https://github.com/opentomedb/mangarr-metadata/releases/download/metadata/manga-metadata.sqlite"

sys.path.insert(0, os.path.join(ROOT, "schema"))
sys.path.insert(0, os.path.join(ROOT, "tier0"))
sys.path.insert(0, os.path.join(ROOT, "tier2"))     # sanity, loaded by path from the tier0 / export tests
from load import _id, LICENCE, MARKET_LANG        # noqa: E402  (ids must match the loader's)
from isbn import isbn_market, normalise_isbn      # noqa: E402
from release_lines import MEDIUM_HINTS            # noqa: E402  (canonical medium names)
from sanity import ALLOWED as ISBN_ALLOWED         # noqa: E402  (6b's ISBN group -> line markets rule)

ORIGIN_LANGS = {MARKET_LANG[m] for m in ORIGIN_MARKETS}

# A medium OVERRIDE entry (2026-09-23 follow-up, the Denma orig_series_id defect):
# unlike a normal lines.json entry, which ADDS a release line the sources don't
# carry, this retags the `medium` of a line that already exists -- keyed on the
# line's own id (never on work/medium/market/name, which is what a normal entry's
# id is HASHED from: computing a fresh id from an overridden medium would not
# match the real line and would create a duplicate, id-contract-breaking row).
# Recognised by the absence of "volumes" (a normal entry always has a non-empty
# one -- see LINE_KEYS/_require). Applied as a plain UPDATE, so the line's id
# never changes.
MEDIUM_KEYS = ("line", "medium", "source_url", "checked")
# The canonical medium names tier0/release_lines.py's detect_medium() ever
# assigns. 'webtoon' is deliberately NOT included even though to_mangarr.py's
# MEDIUM_ORIGIN_HINT recognises it as a hint key: tier0 always canonicalises a
# webtoon heading to 'manhwa' (MEDIUM_HINTS maps both to the same name), so no
# release_line ever carries medium='webtoon' -- an override to it would put that
# one line in a (work, medium) group of its own instead of joining its manhwa
# counterparts (review round 1, finding 8).
KNOWN_MEDIA = {name for name, _ in MEDIUM_HINTS}

# A MARKET override entry (2026-09-23 cleanup, item 3: Denma's "ja" line is
# really the Naver webtoon, not a Japanese print edition -- hangul titles,
# 2010-01..2012-01 episode-arc numbering, the same Korean web serialization
# the ko line's print volumes collect). Same shape as a medium override --
# recognised by the absence of "volumes" -- but distinguished from one by
# which of "medium" / "market" is present: an entry needs exactly one of the
# three override/add discriminators (volumes, medium, market) so the three
# shapes never collide. Applied as a plain UPDATE (market + the language
# MARKET_LANG derives from it), so the line's id never changes.
MARKET_KEYS = ("line", "market", "source_url", "checked")
# A NAME override entry (2026-12-04): a line's name, when its source's name is no name a reader or an indexer uses
# (Re:Zero's English short-story line carried a Wikipedia heading, 'Short story collections', and Mangarr's series
# search sends the name alone). Same family as the medium / market overrides; applied in stage 5b as a 'correction'
# line_name claim (a line's name is a claim, not a column), which the export prefers over the sources' claims. The
# line's id never changes. The export's display rules still apply to the new name.
NAME_KEYS = ("line", "name", "source_url", "checked")
OVERRIDES = ("medium", "market", "name")      # an override entry carries exactly one of these


def _override_problem_kinds(e, i):
    kinds = [k for k in OVERRIDES if k in e]
    if len(kinds) > 1:
        return "lines.json[%d]: one override per entry -- this one carries %s" % (i, " and ".join(kinds))
    if kinds == ["name"] and not str(e.get("name") or "").strip():
        return "lines.json[%d]: an empty name" % i
    return None


def _read(name, directory=DIR):
    path = os.path.join(directory, name)
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf8") as f:
        data = json.load(f)
    if not isinstance(data, list):
        raise ValueError("%s must be a JSON array" % path)
    return data


def _require(entry, keys, name, i):
    missing = [k for k in keys if not entry.get(k)]
    if missing:
        raise ValueError("%s[%d] is missing %s -- a correction without a source "
                         "is a guess (see corrections/README.md)"
                         % (name, i, ", ".join(missing)))


def load_link_work(directory=None):
    """-> {library line key: work id} from lines.json's link_work entries (validated)."""
    out = {}
    for i, e in enumerate(_read("lines.json", directory or DIR)):
        if "link_work" not in e:
            continue
        _require(e, LINK_WORK_KEYS, "lines.json", i)
        if not LIBRARY_KEY.match(str(e["line_key"])):
            raise ValueError("lines.json[%d]: line_key %r is not a library line key (dnb:/loc:/bnf:)"
                             % (i, e["line_key"]))
        if not WORK_ID.match(str(e["link_work"])):
            raise ValueError("lines.json[%d]: link_work %r is not a work id" % (i, e["link_work"]))
        if e["line_key"] in out:
            raise ValueError("lines.json[%d]: line_key %s corrected twice" % (i, e["line_key"]))
        out[e["line_key"]] = e["link_work"]
    return out


def load_link_medium(directory=None):
    """-> {library line key: medium} of the link_work entries that carry one (a line whose record has no class
    signal ships with it; 3f)."""
    out = {}
    for i, e in enumerate(_read("lines.json", directory or DIR)):
        if "link_work" in e and "medium" in e:
            if e["medium"] not in KNOWN_MEDIA:
                raise ValueError("lines.json[%d]: medium %r is not one of %s" % (i, e["medium"], ", ".join(sorted(KNOWN_MEDIA))))
            out[e["line_key"]] = e["medium"]
    return out


def _hand_problem(e, i):
    """-> why a new_work / out_of_scope entry is invalid, or None (the loaders and check() share it)."""
    shape = "new_work" if "new_work" in e else "out_of_scope"
    try:
        _require(e, NEW_WORK_KEYS if shape == "new_work" else OUT_OF_SCOPE_KEYS, "lines.json", i)
    except ValueError as err:
        return str(err)
    extra = [k for k in ("volumes", "market", "line", "origin_line", "work", "name") + PRE_CREATION
             if k in e and k != shape] + (["medium"] if shape == "out_of_scope" and "medium" in e else [])
    if extra:
        return ("lines.json[%d]: a %s entry also carries %s -- one entry, one correction shape (see "
                "corrections/README.md)" % (i, shape, ", ".join(extra)))
    if not LIBRARY_KEY.match(str(e["line_key"])):
        return "lines.json[%d]: line_key %r is not a library line key (dnb:/loc:/bnf:)" % (i, e["line_key"])
    if shape == "new_work":
        if not isinstance(e["new_work"], str) or not e["new_work"].strip():
            return "lines.json[%d]: new_work must be the work's title, a non-empty string (got %r)" % (i, e["new_work"])
        if e["medium"] not in KNOWN_MEDIA:
            return "lines.json[%d]: medium %r is not one of %s" % (i, e["medium"], ", ".join(sorted(KNOWN_MEDIA)))
    elif e["out_of_scope"] is not True:
        return "lines.json[%d]: out_of_scope must be true (got %r); say why in reason" % (i, e["out_of_scope"])
    return None


def load_new_works(directory=None):
    """-> {library line key: (title, medium)} from lines.json's new_work entries (validated)."""
    out = {}
    for i, e in enumerate(_read("lines.json", directory or DIR)):
        if "new_work" in e:
            why = _hand_problem(e, i)
            if why:
                raise ValueError(why)
            out[e["line_key"]] = (e["new_work"].strip(), e["medium"])
    return out


def load_out_of_scope(directory=None):
    """-> {library line key: why} from lines.json's out_of_scope entries (validated)."""
    out = {}
    for i, e in enumerate(_read("lines.json", directory or DIR)):
        if "out_of_scope" in e:
            why = _hand_problem(e, i)
            if why:
                raise ValueError(why)
            out[e["line_key"]] = (e.get("reason") or "out of scope").strip()
    return out


def _pre_creation_problem(e, i):
    """-> why a lines.json cluster_with / review entry is invalid, or None (the loaders and check() share it)."""
    shape = "cluster_with" if "cluster_with" in e else "review"
    try:
        _require(e, CLUSTER_WITH_KEYS if shape == "cluster_with" else REVIEW_KEYS, "lines.json", i)
    except ValueError as err:
        return str(err)
    extra = [k for k in LINK_WORK_FORBIDDEN + PRE_CREATION if k in e and k != shape]
    if extra:
        return ("lines.json[%d]: a %s entry also carries %s -- one entry, one correction shape "
                "(see corrections/README.md)" % (i, shape, ", ".join(extra)))
    for k in ("line_key", "cluster_with") if shape == "cluster_with" else ("line_key",):
        if not LIBRARY_KEY.match(str(e[k])):
            return "lines.json[%d]: %s %r is not a library line key (dnb:/loc:/bnf:)" % (i, k, e[k])
    if shape == "cluster_with" and e["cluster_with"] == e["line_key"]:
        return "lines.json[%d]: cluster_with names the line itself (%s)" % (i, e["line_key"])
    if shape == "review" and (not isinstance(e["review"], str) or not e["review"].strip()):
        return "lines.json[%d]: review must be the reason, a non-empty string (got %r)" % (i, e["review"])
    return None


def _corrected_twice(entries):
    """-> [(index, key)] for the lines.json keys corrected twice (F2, 2026-10-01). A link_work or review line_key
    is exclusive: no second link_work / review entry and no cluster_with entry (either side) may name it. A key
    may appear in several cluster_with entries (a three-way union is two entries sharing a line)."""
    exclusive, joined, seeds, out = set(), set(), set(), []
    for i, e in entries:
        if not isinstance(e, dict):
            continue
        if "cluster_with" in e:
            ks = [str(e.get("line_key")), str(e["cluster_with"])]
            out += [(i, k) for k in ks if k in exclusive]
            joined |= set(ks)
        elif "link_work" in e or "review" in e or "out_of_scope" in e:
            k = e.get("line_key")
            if k:
                if str(k) in exclusive or str(k) in joined or str(k) in seeds:
                    out.append((i, str(k)))
                exclusive.add(str(k))
        elif "new_work" in e:
            # a new_work line may be joined by cluster_with (two lines of one new work), never corrected twice
            k = e.get("line_key")
            if k:
                if str(k) in exclusive or str(k) in seeds:
                    out.append((i, str(k)))
                seeds.add(str(k))
    return out


def _pre_creation(directory=None):
    """lines.json's cluster_with / review entries, validated; a key that link_work, cluster_with or
    review entries name twice is refused, a cluster_with TARGET included, except that cluster_with entries may
    share a key (_corrected_twice; load_link_work refuses a link_work key twice the same way)."""
    data, out = _read("lines.json", directory or DIR), []
    for i, e in enumerate(data):
        if not isinstance(e, dict) or not any(k in e for k in PRE_CREATION):
            continue
        if "cluster_with" in e or "review" in e:
            problem = _pre_creation_problem(e, i)
            if problem:
                raise ValueError(problem)
            out.append(e)
    for i, k in _corrected_twice(enumerate(data)):
        raise ValueError("lines.json[%d]: line_key %s corrected twice" % (i, k))
    return out


def load_cluster_with(directory=None):
    """-> [(library line key, library line key)] from lines.json's cluster_with entries (validated)."""
    return [(e["line_key"], e["cluster_with"]) for e in _pre_creation(directory) if "cluster_with" in e]


def load_review_lines(directory=None):
    """-> {library line key: reason} from lines.json's review entries (validated)."""
    return {e["line_key"]: e["review"].strip() for e in _pre_creation(directory) if "review" in e}


def _override_problem(e, i):
    """-> why a lines.json entry's override_jp_guard is invalid, or None."""
    if "link_work" not in e:
        return "lines.json[%d]: override_jp_guard is only valid on a link_work entry" % i
    if e[JP_GUARD_OVERRIDE] is not True:
        return "lines.json[%d]: override_jp_guard must be true (got %r)" % (i, e[JP_GUARD_OVERRIDE])
    if not isinstance(e.get("why"), str) or not e["why"].strip():
        return "lines.json[%d]: override_jp_guard requires a non-empty \"why\" (why the work is Korean / Chinese)" % i
    return None


def load_jp_guard_overrides(directory=None):
    """-> {library line key: why} from the link_work entries that lift the KR/CN JP guard (validated)."""
    out = {}
    for i, e in enumerate(_read("lines.json", directory or DIR)):
        if not isinstance(e, dict) or JP_GUARD_OVERRIDE not in e:
            continue
        problem = _override_problem(e, i)
        if problem:
            raise ValueError(problem)
        out[e["line_key"]] = e["why"].strip()
    return out


def load_aliases(directory=None):
    """-> [(release_line_id, alias)] after validation. Add-only: an entry with
    `"remove": true` is a curated removal (see load_alias_removals) and is
    skipped here, so it is never re-inserted as if it were a normal addition.
    `directory` is test-only (mirrors check()'s parameter); every real caller
    reads the repo's own corrections/."""
    out = []
    for i, e in enumerate(_read("aliases.json", directory or DIR)):
        _require(e, ALIAS_KEYS, "aliases.json", i)
        if e.get("remove"):
            continue
        out.append((e["line"], e["alias"]))
    return out


def load_alias_removals(directory=None):
    """-> [(release_line_id, alias)] for aliases.json entries marked
    `"remove": true` (2026-09-23 cleanup, item 2): a curated, exact-string
    removal of a specific bad alias the export's own fan-out generated --
    NOT a rule (the automated 'drop anything that collides with a volume
    title' pass was tried and reverted; see HANDOFF and the followups-0923
    review). Keyed on the exact line + alias string, same required keys as
    a normal aliases.json entry (a removal needs a source and a checked date
    just as much as an addition does)."""
    out = []
    for i, e in enumerate(_read("aliases.json", directory or DIR)):
        _require(e, ALIAS_KEYS, "aliases.json", i)
        if e.get("remove"):
            out.append((e["line"], e["alias"]))
    return out


def _kept_lines(e, i):
    """An excluded.json entry's `keep_lines` (the work goes EXCEPT these lines) -> [line id]; None for an entry
    that removes the whole work. ValueError unless it is a non-empty list of line ids."""
    if "keep_lines" not in e:
        return None
    keep = e["keep_lines"]
    if not isinstance(keep, list) or not keep or not all(isinstance(k, str) and k.startswith("rl_") for k in keep):
        raise ValueError("excluded.json[%d]: keep_lines must be a non-empty list of line ids (rl_...)" % i)
    return keep


def load_exclusions(directory=None):
    """-> [work_id] of the works removed WHOLE, after validation (corrections/excluded.json). An entry with
    `keep_lines` leaves its work in the catalogue: load_kept_lines."""
    out = []
    for i, e in enumerate(_read("excluded.json", directory or DIR)):
        _require(e, EXCLUDED_KEYS, "excluded.json", i)
        if _kept_lines(e, i) is None:
            out.append(e["work"])
    return out


def load_kept_lines(directory=None):
    """-> {work_id: [line id]} for the excluded.json entries with `keep_lines`: every other line of the work is
    removed (an American comic series whose article also lists one manga, 2026-12-07)."""
    out = {}
    for i, e in enumerate(_read("excluded.json", directory or DIR)):
        _require(e, EXCLUDED_KEYS, "excluded.json", i)
        keep = _kept_lines(e, i)
        if keep is not None:
            out[e["work"]] = keep
    return out


def load_anilist_pins(directory=None):
    """-> [(release_line_id, anilist_id or None)] after validation (corrections/anilist.json). None is an
    unbind pin (anilist_id null or "none", _pin_problem)."""
    out, seen = [], {}
    for i, e in enumerate(_read("anilist.json", directory or DIR)):
        _require(e, ANILIST_REQUIRED, "anilist.json", i)
        problem = _pin_problem(e, i)
        if problem:
            raise ValueError(problem)
        aid = None if e["anilist_id"] in (None, "none") else e["anilist_id"]
        line = str(e["line"]).strip()
        if line in seen:   # two pins on one line: the later would silently win
            raise ValueError("anilist.json[%d]: line %s is already pinned by anilist.json[%d]" % (i, line, seen[line]))
        seen[line] = i
        out.append((line, aid))
    return out


def apply_anilist_pins(db, entries=None, verbose=True):
    """Write every corrections/anilist.json pin onto the EXPORTED artifact's
    series.anilist_id (stage 8a, after export/resolve_anilist.py -- the resolver
    only fills NULL ids, so this has to run after it to override its pick). An unbind
    pin (None) writes NULL. A pin whose line is not in the artifact fails the build
    (STALE CORRECTION) rather than silently pinning nothing."""
    pins = load_anilist_pins() if entries is None else entries
    for i, (line, aid) in enumerate(pins):
        target = line
        # the corrections round (2026-11-23): a pinned line a merge retired is still a pin -- it names the
        # survivor through id_redirect (one hop per retired id; the export collapses chains)
        has_redirects = db.execute("SELECT 1 FROM sqlite_master WHERE name='id_redirect'").fetchone()
        for _ in range(8 if has_redirects else 0):
            if db.execute("SELECT 1 FROM series WHERE tome_id=?", (target,)).fetchone():
                break
            nxt = db.execute("SELECT new_tome_id FROM id_redirect WHERE old_tome_id=?", (target,)).fetchone()
            if not nxt:
                break
            target = nxt[0]
        if not db.execute("UPDATE series SET anilist_id=? WHERE tome_id=?", (aid, target)).rowcount:
            print("\n  STALE CORRECTION -- anilist.json[%d]: line %s is not in the artifact"
                  % (i, line), flush=True)
            raise SystemExit(1)
        if target != line and verbose:
            print("  anilist pin on %s followed its redirect to %s" % (line, target))
    db.commit()
    if verbose:
        print("  anilist id pins applied            %8s" % format(len(pins), ","))
    return len(pins)


def _precision(value):
    return "day" if len(value) == 10 else "month" if len(value) == 7 else "year"


REMOVED_LINES_KEY = "corrections:removed_lines"      # catalogue meta: the lines keep_lines entries removed this build


def removed_lines(db):
    """-> {line id} the excluded.json entries with `keep_lines` removed from this build's catalogue (stage 5b)."""
    try:
        row = db.execute("SELECT value FROM meta WHERE key=?", (REMOVED_LINES_KEY,)).fetchone()
    except sqlite3.OperationalError:
        return set()
    return set(json.loads(row[0])) if row else set()


def apply_exclusions(db, entries=None, verbose=True):
    """Remove a whole work the catalogue should not carry at all (corrections/
    excluded.json). The case: 'The Walking Dead (comic book)' entered through a
    Wikipedia list-of-volumes page even though it is a US comic, out of scope
    for a manga/light-novel/manhwa/manhua catalogue.

    Keyed on the work id (`w_...`) tier 0 computes -- stable across a rebuild
    the same way a medium override's line id is: reprocessing the SAME Wikipedia
    article recomputes the same id, so the exclusion keeps applying; if the work
    is ever merged or reclassified upstream, the id changes and this fails
    loudly (STALE CORRECTION) instead of silently doing nothing.

    Deletes every row the work owns -- its release lines, their volumes and
    compositions, and every claim/override/external_id attached to any of
    those entities plus the work itself. Aliases and volumes "go with the
    line": once the release_line row is gone, nothing later in the pipeline
    (export's own alias fan-out included) has anything left to read.

    An entry with `keep_lines` removes every line of the work EXCEPT the listed
    ones and leaves the work itself (its titles, claims and relations) in place:
    'Rick and Morty (comics)' is an American comic series whose article also
    lists one manga (2026-12-07). Keyed on what stays, so a heading the article
    gains later ("Volume 13") goes without a new entry. A kept line that is not
    a line of the work is a STALE CORRECTION. The lines such an entry removes
    are recorded in meta `corrections:removed_lines`: stage 7b retires exactly
    those ids without a redirect, and no other id of the work."""
    c = db.cursor()
    entries = _read("excluded.json") if entries is None else entries
    n = reduced = lines_removed = 0
    removed = []
    for i, e in enumerate(entries):
        _require(e, EXCLUDED_KEYS, "excluded.json", i)
        wid, keep = e["work"], _kept_lines(e, i)
        if not c.execute("SELECT 1 FROM work WHERE id=?", (wid,)).fetchone():
            print("\n  STALE CORRECTION -- excluded.json[%d]: work %s is not in the catalogue"
                  % (i, wid), flush=True)
            raise SystemExit(1)
        line_ids = [r[0] for r in c.execute("SELECT id FROM release_line WHERE work_id=?", (wid,))]
        if keep is not None:
            stray = [k for k in keep if k not in line_ids]
            if stray:
                print("\n  STALE CORRECTION -- excluded.json[%d]: kept line %s is not a line of work %s"
                      % (i, stray[0], wid), flush=True)
                raise SystemExit(1)
            line_ids = [r for r in line_ids if r not in keep]
            reduced += 1
            lines_removed += len(line_ids)
            removed += line_ids
        vol_ids = []
        if line_ids:
            qs = ",".join("?" * len(line_ids))
            vol_ids = [r[0] for r in c.execute(
                "SELECT id FROM volume WHERE release_line_id IN (%s)" % qs, line_ids)]
        if vol_ids:
            qs = ",".join("?" * len(vol_ids))
            c.execute("DELETE FROM composition WHERE volume_id IN (%s)" % qs, vol_ids)
            c.execute("DELETE FROM claim WHERE entity='volume' AND entity_id IN (%s)" % qs, vol_ids)
            c.execute("DELETE FROM override WHERE entity='volume' AND entity_id IN (%s)" % qs, vol_ids)
            c.execute("DELETE FROM external_id WHERE entity='volume' AND entity_id IN (%s)" % qs, vol_ids)
            c.execute("DELETE FROM volume WHERE id IN (%s)" % qs, vol_ids)
        if line_ids:
            qs = ",".join("?" * len(line_ids))
            c.execute("DELETE FROM composition WHERE ref_line_id IN (%s)" % qs, line_ids)
            c.execute("DELETE FROM claim WHERE entity='release_line' AND entity_id IN (%s)" % qs, line_ids)
            c.execute("DELETE FROM override WHERE entity='release_line' AND entity_id IN (%s)" % qs, line_ids)
            c.execute("DELETE FROM external_id WHERE entity='release_line' AND entity_id IN (%s)" % qs, line_ids)
            c.execute("DELETE FROM release_line WHERE id IN (%s)" % qs, line_ids)
        n += 1
        if keep is not None:
            continue
        c.execute("DELETE FROM claim WHERE entity='work' AND entity_id=?", (wid,))
        c.execute("DELETE FROM override WHERE entity='work' AND entity_id=?", (wid,))
        c.execute("DELETE FROM external_id WHERE entity='work' AND entity_id=?", (wid,))
        c.execute("DELETE FROM work_title WHERE work_id=?", (wid,))
        c.execute("DELETE FROM chapter WHERE work_id=?", (wid,))
        c.execute("DELETE FROM work_relation WHERE from_work_id=? OR to_work_id=?", (wid, wid))
        c.execute("DELETE FROM work WHERE id=?", (wid,))
    if reduced:
        before = c.execute("SELECT value FROM meta WHERE key=?", (REMOVED_LINES_KEY,)).fetchone()
        c.execute("INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)",
                  (REMOVED_LINES_KEY, json.dumps(sorted(set(json.loads(before[0]) if before else []) | set(removed)))))
    db.commit()
    if verbose:
        print("  excluded works removed             %8s" % format(n - reduced, ","))
        if reduced:
            print("  works reduced to their kept lines  %8s  (%s lines removed)"
                  % (format(reduced, ","), format(lines_removed, ",")))
    return n


def is_line_volumes(e):
    """A lines.json entry of the line-volumes shape: the line's own id and a volume list, no work."""
    return isinstance(e, dict) and "line" in e and "volumes" in e and "work" not in e


def load_line_volume_ids(directory=None, entries=None):
    """-> {volume id} every line-volumes entry will add (stage 3e treats them as present)."""
    entries = _read("lines.json", directory or DIR) if entries is None else entries
    out = set()
    for e in entries:
        if is_line_volumes(e) and isinstance(e["volumes"], list):
            for v in e["volumes"]:
                num = canon_number(v.get("number", "")) if isinstance(v, dict) else ""
                if num:
                    out.add(_id("v_", str(e["line"]).strip(), num))
    return out


def load_joins(directory=None, entries=None):
    """-> {fragment line id: survivor line id} of lines.json's join entries."""
    entries = _read("lines.json", directory or DIR) if entries is None else entries
    out = {str(e["line"]).strip(): str(e["join_into"]).strip() for e in entries if is_join(e) and "line" in e}
    # a key-named join: a DNB line's id is its key's hash (the reload gate's convention)
    out.update({_id("rl_", str(e["line_key"]).strip()): str(e["join_into"]).strip()
                for e in entries if is_join(e) and "line_key" in e and "line" not in e})
    return out


def load_join_volume_ids(db, directory=None, entries=None):
    """-> {volume id} the join entries will give the fragments' volumes at 5b (the survivor's id for each number the
    fragment holds in `db` now): stage 3e treats them as present, as it does load_line_volume_ids."""
    entries = _read("lines.json", directory or DIR) if entries is None else entries
    out = set()
    for e in entries:
        frag = join_fragment(db, e) if is_join(e) else None
        if frag:
            surv = str(e["join_into"]).strip()
            for (num,) in db.execute("SELECT number FROM volume WHERE release_line_id=?", (frag,)):
                out.add(_id("v_", surv, num))
    return out


def line_volume_problem(v, i, market):
    """-> why one volume of a line-volumes entry is invalid, or None (apply and --check share it)."""
    if not isinstance(v, dict):
        return "lines.json[%d]: a volume that is not an object" % i
    if isinstance(v.get("number"), bool) or not isinstance(v.get("number", ""), (str, int)):
        return "lines.json[%d]: volume number %r must be a string or an integer" % (i, v.get("number"))
    num = str(v.get("number", "")).strip()
    if not num:
        return "lines.json[%d]: a volume without a number" % i
    unknown = sorted(k for k in v if k not in LINE_VOLUME_FIELDS)
    if unknown:
        return "lines.json[%d] v%s: unknown field(s) %s -- a volume takes %s" % (
            i, num, ", ".join(unknown), ", ".join(LINE_VOLUME_FIELDS))
    if v.get("page_count") not in (None, ""):
        if not DIGITS.match(str(v["page_count"]).strip()):
            return "lines.json[%d] v%s: page_count %r is not a number" % (i, num, v["page_count"])
        if not PAGES[0] <= int(str(v["page_count"]).strip()) <= PAGES[1]:
            return "lines.json[%d] v%s: page_count %s is outside %d-%d -- the export drops it" % (
                i, num, v["page_count"], PAGES[0], PAGES[1])
    if v.get("isbn13") not in (None, ""):
        isbn, _ = normalise_isbn(str(v["isbn13"]))
        if not isbn:
            return "lines.json[%d] v%s: %r is not an ISBN" % (i, num, v["isbn13"])
        group = isbn_market(isbn)
        if market and group and market not in ISBN_ALLOWED.get(group, {group}):
            return "lines.json[%d] v%s: ISBN %s belongs to the %s market, not %s" % (i, num, isbn, group, market)
    date = v.get("release_date")
    if date not in (None, ""):
        d = str(date).strip()
        if not DATE_FORM.match(d):
            return "lines.json[%d] v%s: release_date %r is not YYYY, YYYY-MM or YYYY-MM-DD" % (i, num, date)
        try:
            datetime.date(int(d[:4]), int(d[5:7] or 1), int(d[8:10] or 1))
        except ValueError:
            return "lines.json[%d] v%s: release_date %r is not a calendar date" % (i, num, date)
        if len(d) == 10 and d.endswith("-01-01"):
            return ("lines.json[%d] v%s: release_date %s -- a January 1 day is read as a bare year; write %s"
                    % (i, num, d, d[:4]))
        if d > (datetime.date.today() + datetime.timedelta(days=FUTURE_DAYS)).isoformat():
            return "lines.json[%d] v%s: release_date %s is more than two years out -- resolve drops it" % (i, num, d)
    elif market != "JP" and v.get("isbn13") in (None, ""):
        return ("lines.json[%d] v%s: a licensed (non-JP) volume needs an isbn13 or a release_date -- stage 7 refuses "
                "one with neither" % (i, num))
    kind = v.get("release_date_type")
    if kind not in (None, ""):
        if date in (None, ""):
            return "lines.json[%d] v%s: release_date_type without a release_date" % (i, num)
        if kind not in DATE_TYPES:
            return "lines.json[%d] v%s: release_date_type %r is not one of %s" % (i, num, kind, ", ".join(DATE_TYPES))
    return None


def is_join(e):
    """A lines.json entry of the join shape: a fragment line folds into the survivor line it names."""
    return isinstance(e, dict) and "join_into" in e


def join_problems(entries):
    """-> [why] for the join entries of lines.json taken together (apply and --check share it): a key another shape
    uses, a line joined into itself, a fragment joined twice, and a chain (a survivor that is itself a fragment):
    each join is one published redirect, so it must be final."""
    out, frag_at = [], {}
    joins = [(i, e) for i, e in enumerate(entries) if is_join(e)]
    for i, e in joins:
        extra = sorted(k for k in e if k not in JOIN_ALLOWED)
        if extra:
            out.append("lines.json[%d]: key(s) %s do not belong to a join entry (it takes %s)"
                       % (i, ", ".join(extra), ", ".join(JOIN_ALLOWED)))
        if ("line" in e) == ("line_key" in e):
            out.append("lines.json[%d]: a join names its fragment by exactly one of line (its rl id) or line_key (its "
                       "library key)" % i)
        frag = str(e.get("line") or "key:" + str(e.get("line_key", ""))).strip()
        surv = str(e.get("join_into", "")).strip()
        if frag and frag == surv:
            out.append("lines.json[%d]: line %s is joined into itself" % (i, frag))
        if frag in frag_at:
            out.append("lines.json[%d]: line %s is joined twice (also lines.json[%d])" % (i, frag, frag_at[frag]))
        frag_at.setdefault(frag, i)
    for i, e in joins:
        surv = str(e.get("join_into", "")).strip()
        if surv in frag_at and frag_at[surv] != i:
            out.append("lines.json[%d]: survivor %s is itself joined into another line (lines.json[%d]) -- name the "
                       "final line" % (i, surv, frag_at[surv]))
    return out


def join_fragment(c, e):
    """-> the fragment's release-line id in this catalogue: `line` as written, or the id the build gave the library line
    `line_key` (krcn_line / dnb_line) -- a KR/CN line whose published id a join retired gets another in the next build,
    so a key-named join keeps finding it. None when the build has no such line."""
    if "line" in e:
        return str(e["line"]).strip()
    for table in ("krcn_line", "dnb_line"):
        try:
            row = c.execute("SELECT rl_id FROM %s WHERE key=?" % table, (str(e.get("line_key", "")).strip(),)).fetchone()
        except sqlite3.OperationalError:
            row = None
        if row and row[0]:
            return row[0]
    return None


def _waiting_fragment(c, e, frag):
    """True when the fragment's library line is absorbed (every volume an announcement)."""
    for table in ("dnb_line", "krcn_line"):
        try:
            if "line_key" in e:
                row = c.execute("SELECT 1 FROM %s WHERE key=? AND role='absorbed'" % table,
                                (str(e["line_key"]).strip(),)).fetchone()
            else:
                row = c.execute("SELECT 1 FROM %s WHERE rl_id=? AND role='absorbed'" % table, (frag,)).fetchone()
        except sqlite3.OperationalError:
            row = None
        if row:
            return True
    return False


def _apply_join(c, e, i, overridden=()):
    """One join entry -> volumes moved into the survivor (0 when the fragment is not in this build). overridden: the
    lines a medium / market override in lines.json retagged before this stage -- a survivor among them carries its
    fragment (one edition) with it, so only the work must agree (review I1)."""
    _require(e, JOIN_KEYS, "lines.json", i)
    surv = str(e["join_into"]).strip()
    frag = join_fragment(c, e) or "key:%s" % str(e.get("line_key", "")).strip()
    if frag == surv:
        raise ValueError("lines.json[%d]: line %s is joined into itself" % (i, frag))
    s_row = c.execute("SELECT work_id, market, medium FROM release_line WHERE id=?", (surv,)).fetchone()
    if not s_row:
        print("\n  STALE CORRECTION -- lines.json[%d]: join survivor %s is not in the catalogue" % (i, surv), flush=True)
        raise SystemExit(1)
    f_row = c.execute("SELECT work_id, market, medium FROM release_line WHERE id=?", (frag,)).fetchone()
    waiting = not f_row and _waiting_fragment(c, e, frag)
    if waiting:
        # every volume of the DNB line is an announcement (held for the future): it joins once DNB publishes one
        print("  note  lines.json[%d]: join fragment %s waits for DNB to publish a volume (every volume announced)"
              % (i, frag), flush=True)
        return 0
    if not f_row:
        # DNB may have joined the set itself (the fragment's key is gone; 7b redirects its published ids by ISBN),
        # or an earlier run of this stage did: reported, not failed, as a stale link_work key is
        print("  STALE CORRECTION -- lines.json[%d]: join fragment %s is not in this build (already joined, or DNB "
              "re-keyed it); remove the entry once the survivor %s holds its volumes" % (i, frag, surv), flush=True)
        return 0
    if f_row != s_row and not (surv in overridden and f_row[0] == s_row[0]):
        raise ValueError("lines.json[%d]: line %s (%s) and survivor %s (%s) differ in work, market or medium -- not "
                         "one edition" % (i, frag, "/".join(map(str, f_row)), surv, "/".join(map(str, s_row))))
    have = dict(c.execute("SELECT number, isbn13 FROM volume WHERE release_line_id=?", (surv,)))
    for num, isbn in c.execute("SELECT number, isbn13 FROM volume WHERE release_line_id=?", (frag,)).fetchall():
        if num in have and not (isbn and isbn == have[num]):
            raise ValueError("lines.json[%d]: volume %s is on both %s (%s) and %s (%s) -- not one edition, or one "
                             "record lacks its ISBN; nothing joined" % (i, num, frag, isbn, surv, have[num]))
    sys.path.insert(0, os.path.join(ROOT, "tier0"))
    import carried_ids
    moved, _dropped = carried_ids.merge_line(c, frag, surv)
    return moved


def line_volumes_problems(entries):
    """-> [why] for the line-volumes entries of lines.json taken together (apply and --check share it): a key
    another shape uses (it would be ignored), and the same (line, number) or the same ISBN twice."""
    out, seen_num, seen_isbn = [], {}, {}
    for i, e in enumerate(entries):
        if not is_line_volumes(e):
            continue
        extra = sorted(k for k in e if k not in LINE_VOLUMES_ALLOWED)
        if extra:
            out.append("lines.json[%d]: key(s) %s do not belong to a line-volumes entry (it takes %s)"
                       % (i, ", ".join(extra), ", ".join(LINE_VOLUMES_ALLOWED)))
        if not isinstance(e["volumes"], list):
            continue
        line = str(e["line"]).strip()
        for v in e["volumes"]:
            if not isinstance(v, dict) or isinstance(v.get("number"), bool) or not isinstance(v.get("number", ""), (str, int)):
                continue
            num = canon_number(v.get("number", ""))
            if num:
                if (line, num) in seen_num:
                    out.append("lines.json[%d]: line %s volume %s is listed twice (also lines.json[%d])"
                               % (i, line, num, seen_num[(line, num)]))
                seen_num.setdefault((line, num), i)
            if v.get("isbn13") not in (None, ""):
                isbn = normalise_isbn(str(v["isbn13"]))[0]
                if isbn and isbn in seen_isbn:
                    out.append("lines.json[%d]: ISBN %s is listed twice (also lines.json[%d])" % (i, isbn, seen_isbn[isbn]))
                if isbn:
                    seen_isbn.setdefault(isbn, i)
    return out


def listed_volumes(c):
    """The volumes stage 3g (list_member) or 3i (madb_volume) made in this build."""
    have = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    return {r[0] for t in ("list_member", "madb_volume") if t in have
            for r in c.execute("SELECT volume_id FROM %s WHERE fate='created'" % t)}


def _apply_line_volumes(c, e, i):
    """One line-volumes entry -> (volumes written, volumes superseded or in conflict)."""
    _require(e, LINE_VOLUMES_KEYS, "lines.json", i)
    line = str(e["line"]).strip()
    row = c.execute("SELECT market FROM release_line WHERE id=?", (line,)).fetchone()
    if not row:
        print("\n  STALE CORRECTION -- lines.json[%d]: line %s is not in the catalogue" % (i, line), flush=True)
        raise SystemExit(1)
    market = row[0]
    if not isinstance(e["volumes"], list) or not e["volumes"]:
        raise ValueError("lines.json[%d]: volumes must be a non-empty array" % i)
    for v in e["volumes"]:                   # every volume is valid, or the entry writes nothing
        problem = line_volume_problem(v, i, market)
        if problem:
            raise ValueError(problem)
    reason = "%s | %s" % (e.get("reason", "hand-checked"), e["source_url"])
    author = e.get("author", "corrections/lines.json")
    # a volume a release list made in this build (stages 3g and 3i run first) does not supersede a hand correction: the entry's
    # values go onto it as overrides, and what the entry does not say stays the list's
    listed = listed_volumes(c)
    written = skipped = 0
    for v in e["volumes"]:
        num = canon_number(v["number"])
        vid = _id("v_", line, num)
        # the id probe catches a case variant ('EX' vs a source's 'Ex': _id is case-blind), which would otherwise
        # write the override onto the source's own volume
        if vid not in listed and c.execute("SELECT 1 FROM volume WHERE (release_line_id=? AND number=?) OR id=?",
                                           (line, num, vid)).fetchone():
            print("  SUPERSEDED -- lines.json[%d]: line %s already has volume %s from a source; remove it from the entry"
                  % (i, line, num), flush=True)
            skipped += 1
            continue
        isbn = normalise_isbn(str(v["isbn13"]))[0] if v.get("isbn13") not in (None, "") else None
        if isbn:
            other = c.execute("""SELECT v.id FROM volume v JOIN release_line rl ON rl.id=v.release_line_id
                                 WHERE v.isbn13=? AND rl.market=? AND v.id<>?""", (isbn, market, vid)).fetchone()
            if other:
                print("  CONFLICT -- lines.json[%d]: ISBN %s of line %s volume %s is already on volume %s; nothing written"
                      % (i, isbn, line, num, other[0]), flush=True)
                skipped += 1
                continue
        c.execute("""INSERT OR IGNORE INTO volume(id,release_line_id,number,created_at,updated_at)
                     VALUES(?,?,?,?,?)""", (vid, line, num, NOW, NOW))
        for field in sorted(VOLUME_FIELDS):
            if v.get(field) in (None, ""):
                continue
            val = isbn if field == "isbn13" else str(v[field]).strip()
            c.execute("""INSERT OR REPLACE INTO override (entity,entity_id,field,value,reason,author,created_at)
                         VALUES('volume',?,?,?,?,?,?)""", (vid, field, val, reason, author, NOW))
            c.execute("""INSERT OR REPLACE INTO claim
                         (entity,entity_id,field,value,source,source_url,licence,retrieved_at)
                         VALUES('volume',?,?,?,'correction',?,?,?)""",
                      (vid, field, val, e["source_url"], LICENCE["correction"], NOW))
            if field == "release_date":
                c.execute("""UPDATE volume SET release_date=?, release_date_precision=?, release_date_type=?,
                             updated_at=? WHERE id=?""",
                          (val, _precision(val), v.get("release_date_type") or "published", NOW, vid))
            elif field == "page_count":
                c.execute("UPDATE volume SET page_count=?, updated_at=? WHERE id=?", (int(val), NOW, vid))
            else:
                c.execute("UPDATE volume SET %s=?, updated_at=? WHERE id=?" % field, (val, NOW, vid))
        written += 1
    return written, skipped


def apply_line_corrections(db, entries=None, verbose=True):
    """Add a release line the sources do not carry, from a hand-checked volume list.

    The case: an English edition that is on no Wikipedia article (Mushoku
    Tensei: Roxy Gets Serious -- Seven Seas, 12 volumes, absent from the en
    list article, and the publisher's site refuses robots). The pipeline cannot
    invent it; a person can read it off the publisher's page.

    The line gets the SAME id the loader would have given it (`_id` over work,
    medium, market, name), so if a source later carries the edition the two
    meet instead of duplicating, and Mangarr's series id never changes. Each
    value is written as a claim (so the resolver has something to resolve), an
    override (so the confidence layer reports `manual_override`) and onto the
    row (so the export sees it). Volumes may say which original-market volumes
    they contain, which is the cross-market mapping everything else uses.
    """
    c = db.cursor()
    entries = _read("lines.json") if entries is None else entries
    problems = join_problems(entries) + line_volumes_problems(entries)
    if problems:
        raise ValueError(problems[0])
    n_lines = n_vols = n_medium = n_market = n_name = n_added = n_superseded = n_joined = n_moved = 0
    for i, e in enumerate(entries):
        if any(k in e for k in PRE_CREATION):
            continue                    # consumed by 3e / 3f (load_link_work, load_cluster_with, load_review_lines)
        if is_line_volumes(e) or is_join(e):
            continue                    # after every other entry, below: they see the medium / market overrides
        if "volumes" not in e:
            problem = _override_problem_kinds(e, i)
            if problem:
                raise ValueError(problem)
            if "medium" in e:
                _require(e, MEDIUM_KEYS, "lines.json", i)
                line, medium = e["line"], e["medium"]
                if medium not in KNOWN_MEDIA:
                    raise ValueError("lines.json[%d]: unknown medium %r (%s)"
                                     % (i, medium, ", ".join(sorted(KNOWN_MEDIA))))
                if not c.execute("SELECT 1 FROM release_line WHERE id=?", (line,)).fetchone():
                    print("\n  STALE CORRECTION -- lines.json[%d]: line %s is not in the catalogue"
                          % (i, line), flush=True)
                    raise SystemExit(1)
                c.execute("UPDATE release_line SET medium=?, updated_at=? WHERE id=?", (medium, NOW, line))
                n_medium += 1
                continue
            if "market" in e:
                _require(e, MARKET_KEYS, "lines.json", i)
                line, market = e["line"], e["market"].upper()
                if market not in MARKET_LANG:
                    raise ValueError("lines.json[%d]: unknown market %r" % (i, market))
                if not c.execute("SELECT 1 FROM release_line WHERE id=?", (line,)).fetchone():
                    print("\n  STALE CORRECTION -- lines.json[%d]: line %s is not in the catalogue"
                          % (i, line), flush=True)
                    raise SystemExit(1)
                c.execute("UPDATE release_line SET market=?, language=?, updated_at=? WHERE id=?",
                          (market, MARKET_LANG[market], NOW, line))
                n_market += 1
                continue
            if "name" in e:
                _require(e, NAME_KEYS, "lines.json", i)
                line = e["line"]
                if not c.execute("SELECT 1 FROM release_line WHERE id=?", (line,)).fetchone():
                    print("\n  STALE CORRECTION -- lines.json[%d]: line %s is not in the catalogue"
                          % (i, line), flush=True)
                    raise SystemExit(1)
                # a line's name is its line_name claim (release_line has no name column): the override is a claim of
                # its own beside the source's, which stays for provenance; the export prefers a 'correction' claim
                c.execute("""INSERT OR REPLACE INTO claim
                             (entity,entity_id,field,value,source,source_url,licence,retrieved_at)
                             VALUES('release_line',?,'line_name',?,'correction',?,?,?)""",
                          (line, e["name"].strip(), e["source_url"], LICENCE["correction"], NOW))
                n_name += 1
                continue
            raise ValueError(
                "lines.json[%d]: has none of 'volumes' (a new line), 'medium' (a medium "
                "override), 'market' (a market override) or 'name' (a name override) -- not a "
                "recognised correction shape (see corrections/README.md)" % i)
        _require(e, LINE_KEYS, "lines.json", i)
        wid, market, medium = e["work"], e["market"].upper(), e["medium"]
        name = e["name"].strip()
        if market not in MARKET_LANG:
            raise ValueError("lines.json[%d]: unknown market %r" % (i, market))
        if not c.execute("SELECT 1 FROM work WHERE id=?", (wid,)).fetchone():
            print("\n  STALE CORRECTION -- lines.json[%d]: work %s is not in the catalogue"
                  % (i, wid), flush=True)
            raise SystemExit(1)
        origin = c.execute("""SELECT id FROM release_line WHERE work_id=? AND medium=?
                              AND market IN (?,?,?,?) ORDER BY CASE market
                              WHEN 'JP' THEN 0 WHEN 'KR' THEN 1 ELSE 2 END LIMIT 1""",
                           (wid, medium) + ORIGIN_MARKETS).fetchone()
        origin = origin[0] if origin else None
        # origin_line (optional): the naive query above has no way to choose between
        # two lines that share (work, medium, market) -- e.g. Mushoku Tensei's JP main
        # manga and its JP "Roxy Gets Serious" spin-off manga both sit under the same
        # work/medium, and the export's own name-key matching cannot pair this new
        # English line with the right one either (see corrections/README.md and
        # export/to_mangarr.py's origin_line()). When an entry names the exact origin
        # line, it overrides the naive pick for BOTH the composition mapping below and
        # (via the claim written after the INSERT) the exporter's orig_series_id.
        origin_line_id = e.get("origin_line")
        if origin_line_id:
            row = c.execute("SELECT work_id, medium, market FROM release_line WHERE id=?",
                            (origin_line_id,)).fetchone()
            if not row:
                print("\n  STALE CORRECTION -- lines.json[%d]: origin_line %s is not in the catalogue"
                      % (i, origin_line_id), flush=True)
                raise SystemExit(1)
            o_wid, o_medium, o_market = row
            if o_wid != wid:
                raise ValueError("lines.json[%d]: origin_line %s belongs to work %s, not %s"
                                 % (i, origin_line_id, o_wid, wid))
            if o_medium != medium:
                raise ValueError("lines.json[%d]: origin_line %s is medium %r, not %r"
                                 % (i, origin_line_id, o_medium, medium))
            if o_market not in ORIGIN_MARKETS:
                raise ValueError("lines.json[%d]: origin_line %s market %r is not an origin "
                                 "market (%s)" % (i, origin_line_id, o_market, ", ".join(ORIGIN_MARKETS)))
            origin = origin_line_id
        reason = "%s | %s" % (e.get("reason", "hand-checked"), e["source_url"])
        author = e.get("author", "corrections/lines.json")

        rid = _id("rl_", wid, medium, market, name)
        c.execute("""INSERT OR IGNORE INTO release_line
                     (id,work_id,medium,market,language,publisher,created_at,updated_at)
                     VALUES(?,?,?,?,?,?,?,?)""",
                  (rid, wid, medium, market, MARKET_LANG[market], e.get("publisher"), NOW, NOW))
        c.execute("UPDATE release_line SET publisher=COALESCE(?, publisher), updated_at=? WHERE id=?",
                  (e.get("publisher"), NOW, rid))
        c.execute("""INSERT OR REPLACE INTO claim
                     (entity,entity_id,field,value,source,source_url,licence,retrieved_at)
                     VALUES('release_line',?,'line_name',?,'correction',?,?,?)""",
                  (rid, name, e["source_url"], LICENCE["correction"], NOW))
        if origin_line_id:
            c.execute("""INSERT OR REPLACE INTO claim
                         (entity,entity_id,field,value,source,source_url,licence,retrieved_at)
                         VALUES('release_line',?,'origin_line',?,'correction',?,?,?)""",
                      (rid, origin_line_id, e["source_url"], LICENCE["correction"], NOW))

        for v in e["volumes"]:
            num = str(v.get("number", "")).strip()
            if not num:
                raise ValueError("lines.json[%d]: a volume without a number" % i)
            vid = _id("v_", rid, num)
            c.execute("""INSERT OR IGNORE INTO volume(id,release_line_id,number,created_at,updated_at)
                         VALUES(?,?,?,?,?)""", (vid, rid, num, NOW, NOW))
            for field in sorted(VOLUME_FIELDS):
                if v.get(field) in (None, ""):
                    continue
                val = str(v[field]).strip()
                if field == "isbn13":
                    val, _ = normalise_isbn(val)
                    if not val:
                        raise ValueError("lines.json[%d] v%s: %r is not an ISBN" % (i, num, v[field]))
                    if isbn_market(val) not in (market, None):
                        raise ValueError("lines.json[%d] v%s: ISBN %s belongs to the %s market, "
                                         "not %s" % (i, num, val, isbn_market(val), market))
                c.execute("""INSERT OR REPLACE INTO override
                             (entity,entity_id,field,value,reason,author,created_at)
                             VALUES('volume',?,?,?,?,?,?)""", (vid, field, val, reason, author, NOW))
                c.execute("""INSERT OR REPLACE INTO claim
                             (entity,entity_id,field,value,source,source_url,licence,retrieved_at)
                             VALUES('volume',?,?,?,'correction',?,?,?)""",
                          (vid, field, val, e["source_url"], LICENCE["correction"], NOW))
                if field == "release_date":
                    c.execute("""UPDATE volume SET release_date=?, release_date_precision=?,
                                 release_date_type=COALESCE(release_date_type,'published'),
                                 updated_at=? WHERE id=?""", (val, _precision(val), NOW, vid))
                elif field == "page_count":
                    c.execute("UPDATE volume SET page_count=?, updated_at=? WHERE id=?",
                              (int(val), NOW, vid))
                else:
                    c.execute("UPDATE volume SET %s=?, updated_at=? WHERE id=?" % field,
                              (val, NOW, vid))
            if v.get("contains") and origin:
                c.execute("""INSERT OR IGNORE INTO composition(volume_id,contains,ref_list,ref_line_id)
                             VALUES(?,'volume',?,?)""",
                          (vid, json.dumps([int(x) if str(x).isdigit() else x
                                            for x in v["contains"]]), origin))
            n_vols += 1
        n_lines += 1
    for i, e in enumerate(entries):             # joins next: overrides first, then one edition becomes one line
        if is_join(e):
            moved = _apply_join(c, e, i, overridden={str(x["line"]).strip() for x in entries if isinstance(x, dict)
                                                     and "line" in x and "volumes" not in x and "join_into" not in x
                                                     and ("medium" in x or "market" in x)})
            n_joined += 1
            n_moved += moved
    for i, e in enumerate(entries):             # line volumes last: a line's medium / market overrides and a line
        if is_line_volumes(e) and not any(k in e for k in PRE_CREATION):    # an entry creates are in place
            w, sk = _apply_line_volumes(c, e, i)
            n_added += w
            n_superseded += sk
    db.commit()
    if verbose:
        print("  line corrections applied          %8s  (%s volumes)"
              % (format(n_lines, ","), format(n_vols, ",")))
        print("  medium overrides applied          %8s" % format(n_medium, ","))
        print("  market overrides applied          %8s" % format(n_market, ","))
        print("  name overrides applied            %8s" % format(n_name, ","))
        print("  lines joined                      %8s  (%s volumes moved)" % (format(n_joined, ","), format(n_moved, ",")))
        print("  line volumes added                %8s  (%s superseded or in conflict)"
              % (format(n_added, ","), format(n_superseded, ",")))
    return n_lines


def apply_volume_corrections(db, verbose=True):
    c = db.cursor()
    entries = _read("volumes.json")
    applied, stale, unchanged = 0, [], 0

    for i, e in enumerate(entries):
        _require(e, VOLUME_KEYS, "volumes.json", i)
        field = e["field"]
        if field not in VOLUME_FIELDS:
            raise ValueError("volumes.json[%d]: field %r is not correctable (%s)"
                             % (i, field, ", ".join(sorted(VOLUME_FIELDS))))

        key = str(e["volume"]).strip()
        if key.startswith("v_"):
            row = c.execute("SELECT id FROM volume WHERE id=?", (key,)).fetchone()
        else:
            isbn = re.sub(r"[^0-9Xx]", "", key)
            rows = c.execute("SELECT id FROM volume WHERE isbn13=?", (isbn,)).fetchall()
            if len(rows) > 1:
                raise ValueError("volumes.json[%d]: ISBN %s is on %d volumes -- key the "
                                 "correction on a v_ id instead" % (i, isbn, len(rows)))
            row = rows[0] if rows else None
        if not row:
            stale.append((i, key))
            continue
        vid = row[0]
        value = str(e["value"])

        c.execute("""INSERT OR REPLACE INTO override
            (entity,entity_id,field,value,reason,author,created_at)
            VALUES('volume',?,?,?,?,?,?)""",
            (vid, field, value,
             "%s | %s" % (e.get("reason", "hand-checked"), e["source_url"]),
             e.get("author", "corrections/volumes.json"), NOW))

        if field == "release_date":
            prec = e.get("precision") or ("day" if len(value) == 10 else
                                          "month" if len(value) == 7 else "year")
            n = c.execute("""UPDATE volume SET release_date=?, release_date_precision=?
                             WHERE id=? AND (release_date IS NOT ? OR
                                             release_date_precision IS NOT ?)""",
                          (value, prec, vid, value, prec)).rowcount
        elif field == "page_count":
            n = c.execute("UPDATE volume SET page_count=? WHERE id=? AND page_count IS NOT ?",
                          (int(value), vid, int(value))).rowcount
        elif field == "cover_url":
            # no volume column: a cover is a claim, and the exporter prefers the
            # 'correction' source over every ISBN lookup (a picked cover wins)
            n = c.execute("""INSERT OR REPLACE INTO claim
                             (entity,entity_id,field,value,source,source_url,licence,retrieved_at)
                             VALUES('volume',?,'cover_url',?,'correction',?,?,?)""",
                          (vid, value, e["source_url"], LICENCE["correction"], NOW)).rowcount
        else:
            n = c.execute("UPDATE volume SET %s=? WHERE id=? AND %s IS NOT ?"
                          % (field, field), (value, vid, value)).rowcount
        applied += 1
        unchanged += (n == 0)

    db.commit()
    if verbose:
        print("  volume corrections applied        %8s" % format(applied, ","))
        print("  ...already matched the pipeline   %8s" % format(unchanged, ","))
        print("  alias corrections                 %8s" % format(len(load_aliases()), ","))
    if stale:
        print("\n  STALE CORRECTIONS -- target not in the catalogue:", flush=True)
        for i, key in stale:
            print("    volumes.json[%d]: %s" % (i, key))
        print("  An id or ISBN that no longer resolves means the row moved or the\n"
              "  key is wrong. Fix or remove the entry; do not leave it dangling.")
        raise SystemExit(1)
    return applied


def check(directory=DIR, artifact=None):
    """Validate the three corrections files against a PUBLISHED artifact. Returns
    the exit code: 0 when every entry is well-formed and every key resolves, 1
    otherwise -- and never a traceback, because the reader is a contributor.

    Keys resolve against the artifact's own columns, which are not the pipeline
    database's: a `volume` is `volumes.tome_id` (v_...) or `volumes.isbn13`
    (digits/X, stripped exactly as the apply path strips it -- `volumes_special`
    is searched too, since a special volume has no id to key on); a line's `work`
    is `series.tome_work_id`; an alias's `line` is `series.tome_id`. Everything
    the apply path would reject without a database -- a missing key, a field
    that is not correctable, an unknown market, a volume without a number, a
    page count that is not a number, an ISBN from another market -- is rejected
    here too, so a pull request that passes cannot then fail the build on the
    same entry. Nothing is written.
    """
    artifact = artifact or os.path.join(ROOT, "build", "manga-metadata.sqlite")
    if not os.path.exists(artifact):
        print("no artifact at %s -- pass --artifact PATH, or download the published one:\n  %s"
              % (artifact, ARTIFACT_URL))
        return 1
    try:
        db = sqlite3.connect("file:%s?mode=ro" % pathname2url(artifact), uri=True)
        db.execute("SELECT tome_id FROM volumes LIMIT 1")
        db.execute("SELECT tome_id, tome_work_id FROM series LIMIT 1")
    except sqlite3.Error:
        print("not a published artifact: %s (expected manga-metadata.sqlite with series and volumes)"
              % artifact)
        return 1
    problems, stale = [], []          # (reason) / (file, index, what)

    # Reused from the exporter (function-local: export/to_mangarr.py imports this
    # module at its own top level -- `from corrections import load_aliases` -- so a
    # module-level import here would be circular; by the time check() runs this
    # module has already finished initializing, so importing to_mangarr now is safe).
    # _REDUNDANT_SUFFIX is the SAME regex title_for_export uses for the non-trusted
    # export path (one source of truth, review round 1 finding 7 -- this used to be
    # a separate copy here, which could drift from the exporter's and, wrapped in
    # an extra layer of its own optionality, refused a title that was just the bare
    # line/series name with no number at all).
    sys.path.insert(0, os.path.join(ROOT, "export"))
    from to_mangarr import MARKUP_TITLE_RE, NUMBER_ONLY_TITLE, _REDUNDANT_SUFFIX  # noqa: E402

    def bad_title(title, name):
        """None, or the reason a hand-typed title is not a correction (markup,
        number-only, or a restatement of the line/series name and its volume
        number) -- refused at authoring time instead of round-tripping to the
        artifact verbatim, which is what trusted=True corrections otherwise do.
        The redundancy check REQUIRES a volume number (_REDUNDANT_SUFFIX ends in
        a mandatory \\d+): a title that is just the bare name, or the name plus a
        bracketed qualifier ("Name (Light Novel)") with nothing else, is not
        redundant on its own -- it says nothing the row's number doesn't, but it
        also isn't obviously the wrong shape, so this rule leaves it alone."""
        title = str(title)
        if MARKUP_TITLE_RE.search(title):
            return "markup"
        if NUMBER_ONLY_TITLE.match(title):
            return "number-only"
        name = re.sub(r"\s+", " ", (name or "")).strip()
        if name and re.match(r"^" + re.escape(name) + _REDUNDANT_SUFFIX + r"$",
                             re.sub(r"\s+", " ", title).strip(), re.I):
            return "redundant"
        return None

    def series_name_for(key):
        """The artifact's series.name for a volumes.json `volume` key (v_... id or
        ISBN), so a redundant title can be recognised without the entry itself
        carrying a series name."""
        if key.startswith("v_"):
            row = db.execute("""SELECT s.name FROM volumes v JOIN series s
                                ON s.gcd_series_id=v.gcd_series_id WHERE v.tome_id=?""",
                             (key,)).fetchone()
        else:
            isbn = re.sub(r"[^0-9Xx]", "", key)
            row = db.execute("""SELECT s.name FROM volumes v JOIN series s
                                ON s.gcd_series_id=v.gcd_series_id WHERE v.isbn13=?
                                UNION
                                SELECT s.name FROM volumes_special v JOIN series s
                                ON s.gcd_series_id=v.gcd_series_id WHERE v.isbn13=?""",
                             (isbn, isbn)).fetchone()
        return row[0] if row else None

    def entries(name, keys):
        try:
            data = _read(name, directory)
        except ValueError as e:        # json.JSONDecodeError is a ValueError
            problems.append("%s: %s" % (name, e))
            return
        for i, e in enumerate(data):
            if not isinstance(e, dict):
                problems.append("%s[%d]: not an object" % (name, i))
                continue
            try:
                _require(e, keys, name, i)
            except ValueError as err:
                problems.append(str(err))
                continue
            yield i, e

    def exists(sql, value):
        return db.execute(sql, (value,)).fetchone() is not None

    n_vol = n_line = n_medium = n_market = n_name = n_alias = n_link = n_cluster = n_review = n_line_vols = n_join = 0
    for i, e in entries("volumes.json", VOLUME_KEYS):
        field = str(e["field"])
        if field not in VOLUME_FIELDS:
            problems.append("volumes.json[%d]: field %r is not correctable (%s)"
                            % (i, e["field"], ", ".join(sorted(VOLUME_FIELDS))))
            continue
        if field == "page_count" and not str(e["value"]).strip().isdigit():
            problems.append("volumes.json[%d]: page_count %r is not a number" % (i, e["value"]))
            continue
        if field == "cover_url" and not (str(e["value"]) == NO_COVER or
                                         re.match(r"https?://", str(e["value"]))):
            problems.append("volumes.json[%d]: cover_url %r is neither an http(s) URL nor %r"
                            % (i, e["value"], NO_COVER))
            continue
        key = str(e["volume"]).strip()
        if key.startswith("v_"):
            if not exists("SELECT 1 FROM volumes WHERE tome_id=?", key):
                stale.append(("volumes.json", i, "volume %s" % key))
        else:
            # volumes_special (non-integer volume numbers) has no tome_id, so an
            # ISBN is the only key a correction on one of those can carry
            isbn = re.sub(r"[^0-9Xx]", "", key)
            n = db.execute("""SELECT (SELECT COUNT(*) FROM volumes WHERE isbn13=?)
                                   + (SELECT COUNT(*) FROM volumes_special WHERE isbn13=?)""",
                           (isbn, isbn)).fetchone()[0]
            if not isbn or n == 0:
                stale.append(("volumes.json", i, "ISBN %s" % (isbn or repr(key))))
            elif n > 1:
                problems.append("volumes.json[%d]: ISBN %s is on %d volumes -- key the "
                                "correction on a v_ id instead" % (i, isbn, n))
        if field == "title":
            reason = bad_title(e["value"], series_name_for(key))
            if reason:
                problems.append("volumes.json[%d]: title %r looks %s -- not a correctable "
                                "title (see corrections/README.md)" % (i, e["value"], reason))
        n_vol += 1
    try:
        line_data = _read("lines.json", directory)
    except ValueError as err:            # json.JSONDecodeError is a ValueError
        problems.append("lines.json: %s" % err)
        line_data = []
    # the build refuses a key corrected twice too: a PR that passes must not fail the build
    problems += ["lines.json[%d]: line_key %s corrected twice" % (i, k) for i, k in _corrected_twice(enumerate(line_data))]
    problems += join_problems([e for e in line_data if isinstance(e, dict)])
    frags = {str(e["line"]).strip() for e in line_data if isinstance(e, dict) and "join_into" in e and "line" in e}
    for i, e in enumerate(line_data):         # review I1: the fragment is gone at 5b, so an entry on it never applies
        if isinstance(e, dict) and "join_into" not in e and str(e.get("line", "")).strip() in frags:
            problems.append("lines.json[%d]: line %s is a join fragment (another entry folds it into its survivor) -- "
                            "key this entry on the survivor" % (i, str(e["line"]).strip()))
    nw = {e["line_key"]: e["new_work"] for e in line_data if isinstance(e, dict) and "new_work" in e and "line_key" in e}
    for i, e in enumerate(line_data):
        if isinstance(e, dict) and "cluster_with" in e and e.get("line_key") in nw and e["cluster_with"] in nw \
                and str(nw[e["line_key"]]).strip() != str(nw[e["cluster_with"]]).strip():
            problems.append("lines.json[%d]: cluster_with joins two new_work lines with different titles (%r, %r) -- one "
                            "work, the same title" % (i, nw[e["line_key"]], nw[e["cluster_with"]]))
    problems += line_volumes_problems([e for e in line_data if isinstance(e, dict)])
    for i, e in enumerate(line_data):
        if not isinstance(e, dict):
            problems.append("lines.json[%d]: not an object" % i)
            continue
        if JP_GUARD_OVERRIDE in e:
            problem = _override_problem(e, i)
            if problem:
                problems.append(problem)
        if "cluster_with" in e or "review" in e:
            # nothing to resolve against the artifact: both keys are library natural keys (stage 3f checks them)
            problem = _pre_creation_problem(e, i)
            if problem:
                problems.append(problem)
                continue
            if "cluster_with" in e:
                n_cluster += 1
            else:
                n_review += 1
            continue
        if "new_work" in e or "out_of_scope" in e:
            why = _hand_problem(e, i)
            if why:
                problems.append(why)
                continue
            if "new_work" in e:
                # a title that is already a series name or alias is a link_work decision (Grok / Gemini review) -- but
                # not the entry's own work once it has published (review C1): the works this file's new_work lines
                # make or ship under are skipped
                nw_keys = [str(x["line_key"]).strip() for x in line_data if isinstance(x, dict) and "new_work" in x
                           and "line_key" in x]
                own = {_id("w_", "krcn", k) for k in nw_keys}
                rls = [_id("rl_", k) for k in nw_keys]
                rls += [str(x["join_into"]).strip() for x in line_data if isinstance(x, dict) and "join_into" in x
                        and str(x.get("line", "")).strip() in rls]
                own |= {w for (w,) in db.execute("SELECT tome_work_id FROM series WHERE tome_id IN (%s)"
                                                 % ",".join("?" * len(rls)), rls)} if rls else set()
                t = e["new_work"].strip().casefold()
                hits = [w for (w,) in db.execute("SELECT tome_work_id FROM series WHERE lower(name)=?", (t,))]
                try:
                    hits += [w for (w,) in db.execute("""SELECT s.tome_work_id FROM series_alias a JOIN series s
                                                          USING(gcd_series_id) WHERE lower(a.alias)=?""", (t,))]
                except sqlite3.OperationalError:
                    pass
                hit = next(((w,) for w in hits if w not in own), None)
                if hit:
                    problems.append("lines.json[%d]: new_work %r is already the name of %s -- that is a link_work "
                                    "entry, not a new work" % (i, e["new_work"], hit[0]))
                    continue
            n_link += 1
            continue
        if "link_work" in e:
            try:
                _require(e, LINK_WORK_KEYS, "lines.json", i)
            except ValueError as err:
                problems.append(str(err))
                continue
            n_link += 1
            extra = [k for k in LINK_WORK_FORBIDDEN + ("new_work", "out_of_scope") if k in e and k != "medium"]
            if "medium" in e and e["medium"] not in KNOWN_MEDIA:
                problems.append("lines.json[%d]: medium %r is not one of %s" % (i, e["medium"], ", ".join(sorted(KNOWN_MEDIA))))
            if extra:
                problems.append("lines.json[%d]: a link_work entry also carries %s -- one entry, one "
                                "correction shape (see corrections/README.md)" % (i, ", ".join(extra)))
            if not LIBRARY_KEY.match(str(e["line_key"])):
                problems.append("lines.json[%d]: line_key %r is not a library line key" % (i, e["line_key"]))
            elif not WORK_ID.match(str(e["link_work"])):
                problems.append("lines.json[%d]: link_work %r is not a work id" % (i, e["link_work"]))
            elif not exists("SELECT 1 FROM series WHERE tome_work_id=?", e["link_work"]) and e["link_work"] not in {
                    _id("w_", "krcn", str(x["line_key"]).strip()) for x in line_data
                    if isinstance(x, dict) and "new_work" in x and "line_key" in x}:
                stale.append(("lines.json", i, "work %s" % e["link_work"]))
            continue
        if is_join(e):
            try:
                _require(e, JOIN_KEYS, "lines.json", i)
            except ValueError as err:
                problems.append(str(err))
                continue
            if ("line" in e) == ("line_key" in e):
                continue                                        # join_problems reported it
            surv = str(e["join_into"]).strip()
            frag = str(e["line"]).strip() if "line" in e else None
            made_here = {_id("rl_", str(x["line_key"]).strip()) for x in line_data
                         if isinstance(x, dict) and ("link_work" in x or "new_work" in x) and "line_key" in x}
            if frag is None:
                if not LIBRARY_KEY.match(str(e["line_key"])):
                    problems.append("lines.json[%d]: line_key %r is not a library line key (dnb:/loc:/bnf:)" % (i, e["line_key"]))
                elif not db.execute("SELECT 1 FROM series WHERE tome_id=?", (surv,)).fetchone() and surv not in made_here:
                    stale.append(("lines.json", i, "join survivor %s" % surv))
                else:
                    print("  note  lines.json[%d]: join fragment %s is named by its library key; the build finds its "
                          "line and checks the join" % (i, e["line_key"]))
                    n_join += 1
                continue
            s_row = db.execute("SELECT tome_work_id, language, medium FROM series WHERE tome_id=?", (surv,)).fetchone()
            linked_here = {_id("rl_", str(x["line_key"]).strip()) for x in line_data
                           if isinstance(x, dict) and ("link_work" in x or "new_work" in x) and "line_key" in x}
            if not s_row and surv in linked_here:
                if db.execute("SELECT 1 FROM series WHERE tome_id=?", (frag,)).fetchone():
                    # review I2: a join retires the fragment's ids -- a published line is never the one retired
                    problems.append("lines.json[%d]: fragment %s is published and survivor %s is not -- the published "
                                    "line must survive: swap them" % (i, frag, surv))
                    continue
                print("  note  lines.json[%d]: join survivor %s is a line linked by a link_work entry in this file (or "
                      "a new_work's), not published yet; the build checks the join" % (i, surv))
                n_join += 1
                continue
            if not s_row:
                stale.append(("lines.json", i, "join survivor %s" % surv))
                continue
            f_row = db.execute("SELECT tome_work_id, language, medium FROM series WHERE tome_id=?", (frag,)).fetchone()
            if not f_row:
                print("  note  lines.json[%d]: join fragment %s is not in the published artifact (a line this pull "
                      "request links, or one already joined); the build checks it" % (i, frag))
            elif f_row != s_row:
                problems.append("lines.json[%d]: %s (%s) and %s (%s) differ in work, language or medium -- not one "
                                "edition" % (i, frag, "/".join(map(str, f_row)), surv, "/".join(map(str, s_row))))
                continue
            else:
                clash = db.execute("""SELECT f.volume_number FROM volumes f JOIN series fs ON fs.gcd_series_id=f.gcd_series_id
                                      JOIN volumes v ON v.volume_number=f.volume_number
                                      JOIN series ss ON ss.gcd_series_id=v.gcd_series_id
                                      WHERE fs.tome_id=? AND ss.tome_id=? AND coalesce(f.isbn13,'') <> coalesce(v.isbn13,'x')
                                      LIMIT 1""", (frag, surv)).fetchone()
                if clash:
                    # review I1: the build refuses a clash that remains (_apply_join). Only a note here: the published
                    # numbers can be the very thing the build corrects (a parser fix renumbering the fragment)
                    print("  note  lines.json[%d]: volume %s is on both %s and %s under a different ISBN in the published "
                          "artifact -- the build stops unless its numbering differs" % (i, clash[0], frag, surv))
            n_join += 1
            continue
        if is_line_volumes(e):
            try:
                _require(e, LINE_VOLUMES_KEYS, "lines.json", i)
            except ValueError as err:
                problems.append(str(err))
                continue
            line = str(e["line"]).strip()
            row = db.execute("SELECT gcd_series_id, language, name FROM series WHERE tome_id=?", (line,)).fetchone()
            if not row:
                stale.append(("lines.json", i, "line %s" % line))
                continue
            if not isinstance(e["volumes"], list) or not e["volumes"]:
                problems.append("lines.json[%d]: volumes must be a non-empty array" % i)
                continue
            market = {lang: m for m, lang in MARKET_LANG.items()}.get(row[1])
            for v in e["volumes"]:
                problem = line_volume_problem(v, i, market)
                if problem:
                    problems.append(problem)
                    continue
                num = canon_number(v["number"])
                if v.get("title"):
                    reason = bad_title(v["title"], row[2])
                    if reason:
                        problems.append("lines.json[%d] v%s: title %r looks %s -- not a correctable title (see "
                                        "corrections/README.md)" % (i, num, v["title"], reason))
                        continue
                if DIGITS.match(num) and db.execute("SELECT 1 FROM volumes WHERE gcd_series_id=? AND volume_number=?",
                                                    (row[0], int(num))).fetchone():
                    # the artifact cannot say whose volume it is -- this correction's own, published last time, or a
                    # source's; only the build (5b) can tell, and prints SUPERSEDED there
                    print("  note  lines.json[%d]: line %s volume %s is already published (this correction's own or a "
                          "source's)" % (i, line, num))
                    continue
                if v.get("isbn13") not in (None, ""):
                    isbn = normalise_isbn(str(v["isbn13"]))[0]
                    if exists("SELECT 1 FROM volumes WHERE isbn13=?", isbn):
                        problems.append("lines.json[%d] v%s: ISBN %s is already on a published volume" % (i, num, isbn))
            n_line_vols += 1
            continue
        if "volumes" not in e:
            # a medium or market override (2026-09-23): narrower shapes than a
            # normal entry -- see MEDIUM_KEYS / MARKET_KEYS -- so each gets its
            # own validation instead of LINE_KEYS's required work/market/name/
            # volumes. Distinguished from each other by which of "medium" /
            # "market" is present (and since 2026-12-04 a name override, "name").
            problem = _override_problem_kinds(e, i)
            if problem:
                problems.append(problem)
                continue
            if "medium" in e:
                try:
                    _require(e, MEDIUM_KEYS, "lines.json", i)
                except ValueError as err:
                    problems.append(str(err))
                    continue
                if e["medium"] not in KNOWN_MEDIA:
                    problems.append("lines.json[%d]: unknown medium %r (%s)"
                                    % (i, e["medium"], ", ".join(sorted(KNOWN_MEDIA))))
                line = str(e["line"]).strip()
                if not exists("SELECT 1 FROM series WHERE tome_id=?", line):
                    stale.append(("lines.json", i, "line %s" % line))
                n_medium += 1
                continue
            if "market" in e:
                try:
                    _require(e, MARKET_KEYS, "lines.json", i)
                except ValueError as err:
                    problems.append(str(err))
                    continue
                if str(e["market"]).upper() not in MARKET_LANG:
                    problems.append("lines.json[%d]: unknown market %r" % (i, e["market"]))
                line = str(e["line"]).strip()
                if not exists("SELECT 1 FROM series WHERE tome_id=?", line):
                    stale.append(("lines.json", i, "line %s" % line))
                n_market += 1
                continue
            if "name" in e:
                try:
                    _require(e, NAME_KEYS, "lines.json", i)
                except ValueError as err:
                    problems.append(str(err))
                    continue
                line = str(e["line"]).strip()
                if not exists("SELECT 1 FROM series WHERE tome_id=?", line):
                    stale.append(("lines.json", i, "line %s" % line))
                n_name += 1
                continue
            problems.append(
                "lines.json[%d]: has none of 'volumes' (a new line), 'medium' (a medium "
                "override), 'market' (a market override) or 'name' (a name override) -- not a "
                "recognised correction shape (see corrections/README.md)" % i)
            continue
        try:
            _require(e, LINE_KEYS, "lines.json", i)
        except ValueError as err:
            problems.append(str(err))
            continue
        market = str(e["market"]).upper()
        if market not in MARKET_LANG:
            problems.append("lines.json[%d]: unknown market %r" % (i, e["market"]))
        if not isinstance(e["volumes"], list):
            problems.append("lines.json[%d]: volumes must be an array" % i)
        else:
            for v in e["volumes"]:
                num = str(v.get("number", "")).strip() if isinstance(v, dict) else ""
                if not num:
                    problems.append("lines.json[%d]: a volume without a number" % i)
                    continue
                if v.get("page_count") not in (None, "") and not str(v["page_count"]).strip().isdigit():
                    problems.append("lines.json[%d] v%s: page_count %r is not a number" % (i, num, v["page_count"]))
                if v.get("isbn13") not in (None, ""):
                    isbn, _ = normalise_isbn(str(v["isbn13"]))
                    if not isbn:
                        problems.append("lines.json[%d] v%s: %r is not an ISBN" % (i, num, v["isbn13"]))
                    elif isbn_market(isbn) not in (market, None):
                        problems.append("lines.json[%d] v%s: ISBN %s belongs to the %s market, not %s"
                                        % (i, num, isbn, isbn_market(isbn), market))
                if v.get("title"):
                    reason = bad_title(v["title"], e.get("name"))
                    if reason:
                        problems.append("lines.json[%d] v%s: title %r looks %s -- not a "
                                        "correctable title (see corrections/README.md)"
                                        % (i, num, v["title"], reason))
        work = str(e["work"]).strip()
        if not exists("SELECT 1 FROM series WHERE tome_work_id=?", work):
            stale.append(("lines.json", i, "work %s" % work))
        if e.get("origin_line"):
            oline = str(e["origin_line"]).strip()
            orow = db.execute("SELECT tome_work_id, medium, language FROM series WHERE tome_id=?",
                              (oline,)).fetchone()
            if not orow:
                stale.append(("lines.json", i, "origin_line %s" % oline))
            else:
                o_work, o_medium, o_lang = orow
                if o_work != work:
                    problems.append("lines.json[%d]: origin_line %s belongs to work %s, not %s"
                                    % (i, oline, o_work, work))
                if o_medium != e.get("medium"):
                    problems.append("lines.json[%d]: origin_line %s is medium %r, not %r"
                                    % (i, oline, o_medium, e.get("medium")))
                if o_lang not in ORIGIN_LANGS:
                    problems.append("lines.json[%d]: origin_line %s language %r is not an "
                                    "origin market (%s)" % (i, oline, o_lang, ", ".join(ORIGIN_MARKETS)))
        n_line += 1
    for i, e in entries("aliases.json", ALIAS_KEYS):
        line = str(e["line"]).strip()
        if not exists("SELECT 1 FROM series WHERE tome_id=?", line):
            stale.append(("aliases.json", i, "line %s" % line))
        n_alias += 1

    # A work an exclusion already removed from `series` is not stale: the
    # exporter records every applied exclusion in meta.excluded_works, and this
    # accepts either a work still present (a PR opened before the next publish)
    # or one recorded there (the publish that actually excluded it already
    # happened) -- otherwise every future corrections PR would fail STALE for
    # an exclusion that did exactly what it was supposed to.
    try:
        excluded_recorded = set(json.loads(
            db.execute("SELECT value FROM meta WHERE key='excluded_works'").fetchone()[0]))
    except (TypeError, sqlite3.OperationalError, ValueError):
        excluded_recorded = set()
    n_anilist, pinned = 0, {}
    for i, e in entries("anilist.json", ANILIST_REQUIRED):
        problem = _pin_problem(e, i)
        if problem:
            problems.append(problem)
            continue
        line = str(e["line"]).strip()
        if line in pinned:
            problems.append("anilist.json[%d]: line %s is already pinned by anilist.json[%d]" % (i, line, pinned[line]))
            continue
        pinned[line] = i
        if not exists("SELECT 1 FROM series WHERE tome_id=?", line):
            stale.append(("anilist.json", i, "line %s" % line))
        n_anilist += 1

    n_excluded = 0
    reduced = {}                                         # work -> its kept lines (an entry with keep_lines)
    for i, e in entries("excluded.json", EXCLUDED_KEYS):
        work = str(e["work"]).strip()
        try:
            keep = _kept_lines(e, i)
        except ValueError as err:
            problems.append(str(err))
            continue
        if keep is not None:
            # a reduced work stays published, so meta.excluded_works never vouches for it; each kept line is one of its lines
            if not exists("SELECT 1 FROM series WHERE tome_work_id=?", work):
                stale.append(("excluded.json", i, "work %s" % work))
            for line in keep:
                at = db.execute("SELECT tome_work_id FROM series WHERE tome_id=?", (line,)).fetchone()
                if at is None:
                    # a kept line is keyed on its heading: renamed, it has a new id that cannot be published before
                    # the entry names it (stage 5b stops on the old one). A wrong id stops the build there, loudly.
                    print("  note  excluded.json[%d]: kept line %s is not in the published artifact (a renamed heading "
                          "has a new id until the next publish); the build stops at stage 5b if work %s has no such line"
                          % (i, line, work))
                elif at[0] != work:
                    stale.append(("excluded.json", i, "kept line %s of work %s" % (line, work)))
            reduced[work] = keep
        elif work not in excluded_recorded and not exists("SELECT 1 FROM series WHERE tome_work_id=?", work):
            stale.append(("excluded.json", i, "work %s" % work))
        n_excluded += 1

    # review I1: an aliases.json line or a volumes.json volume of a join fragment is gone by the time they apply
    frag_ids = {str(e["line"]).strip() for e in line_data if isinstance(e, dict) and "join_into" in e and "line" in e}
    if frag_ids:
        frag_vols = {v for (v,) in db.execute("""SELECT v.tome_id FROM volumes v JOIN series s USING(gcd_series_id)
                                                 WHERE s.tome_id IN (%s)""" % ",".join("?" * len(frag_ids)), sorted(frag_ids))}
        for name, key in (("aliases.json", "line"), ("volumes.json", "volume")):
            try:
                data = _read(name, directory)
            except ValueError:
                continue
            for i, e in enumerate(data):
                k = str(e.get(key, "")).strip() if isinstance(e, dict) else ""
                if k and (k in frag_ids or k in frag_vols):
                    problems.append("%s[%d]: %s belongs to a join fragment (lines.json folds it into its survivor) -- key "
                                    "the entry on the survivor's line or volume" % (name, i, k))
    # An entry keyed on the work, a line or a volume of a work excluded.json removes never applies: exclusions run
    # first at 5b, and the build stops on a correction whose target is gone. 2026-12-07: an alias removal named a
    # line of a work excluded in the same change; this check passed (the published artifact still carries the line)
    # and the build stopped at the export, 13 minutes in.
    try:
        gone_works = {str(e.get("work", "")).strip() for e in _read("excluded.json", directory) if isinstance(e, dict)}
    except ValueError:
        gone_works = set()
    gone = {}                                            # key an entry may carry -> the excluded work it belongs to
    for wid in sorted(gone_works - {""}):
        keep = reduced.get(wid, ())                      # a reduced work: its kept lines and their volumes stay
        gone[wid] = wid                                  # (a line ADDED to it would not be one of them)
        for line, in db.execute("SELECT tome_id FROM series WHERE tome_work_id=?", (wid,)).fetchall():
            if line not in keep:
                gone[line] = wid
        for table in ("volumes", "volumes_special"):
            cols = "v.isbn13" if table == "volumes_special" else "v.tome_id, v.isbn13"
            for row in db.execute("SELECT s.tome_id, %s FROM %s v JOIN series s USING(gcd_series_id) WHERE s.tome_work_id=?"
                                  % (cols, table), (wid,)).fetchall():
                if row[0] not in keep:
                    gone.update((k, wid) for k in row[1:] if k)
    if gone:
        for name, keys in (("aliases.json", ("line",)), ("anilist.json", ("line",)), ("volumes.json", ("volume",)),
                           ("lines.json", ("line", "work"))):
            try:
                data = _read(name, directory)
            except ValueError:
                continue
            for i, e in enumerate(data):
                for key in keys:
                    k = str(e.get(key, "")).strip() if isinstance(e, dict) else ""
                    if k and not k.startswith(("w_", "rl_", "v_")):
                        k = re.sub(r"[^0-9Xx]", "", k)             # a volume keyed on its ISBN, as the apply path strips it
                    if k in gone and gone[k] in reduced:
                        problems.append("%s[%d]: %s belongs to what excluded.json removes from work %s (everything but "
                                        "its keep_lines) -- the entry can never apply and the build stops on it: remove it"
                                        % (name, i, k, gone[k]))
                    elif k in gone:
                        problems.append("%s[%d]: %s belongs to a work excluded.json removes (%s) -- the entry can never "
                                        "apply and the build stops on it: remove it" % (name, i, k, gone[k]))
    for reason in problems:
        print("  %s" % reason)
    for name, i, what in stale:
        print("  STALE CORRECTION -- %s[%d]: %s is not in the published artifact" % (name, i, what))
    if stale:
        print("  An id or ISBN that does not resolve means the key is wrong or the row is\n"
              "  not published yet. Fix or remove the entry; do not leave it dangling.")
    if problems or stale:
        return 1
    try:
        label = db.execute("SELECT value FROM meta WHERE key='gcd_dump'").fetchone()
    except sqlite3.OperationalError:
        label = None
    print("  corrections check ok: %d volume, %d line, %d line-volume, %d join, %d medium, %d market, %d name, "
          "%d link_work, %d cluster_with, %d review, %d alias, %d anilist, %d excluded entries resolve against %s%s"
          % (n_vol, n_line, n_line_vols, n_join, n_medium, n_market, n_name, n_link, n_cluster, n_review, n_alias,
             n_anilist, n_excluded,
             os.path.basename(artifact),
             " (%s)" % label[0] if label else ""))
    return 0


def _check_main(argv):
    ap = argparse.ArgumentParser(prog="corrections.py --check",
                                 description="validate corrections/ against a published artifact")
    ap.add_argument("--check", nargs="?", const=DIR, default=DIR, metavar="DIR",
                    help="corrections directory (default: corrections/)")
    ap.add_argument("--artifact", metavar="PATH",
                    help="published artifact to resolve keys against (default: build/manga-metadata.sqlite, "
                         "the LAST LOCAL BUILD -- CI checks against the published one, so pass the "
                         "download for a result that matches)")
    a = ap.parse_args(argv)
    return check(a.check, a.artifact)


if __name__ == "__main__":
    if "--check" in sys.argv:            # before any connect: never a database named "--check"
        sys.exit(_check_main(sys.argv[1:]))
    if sys.argv[1:2] == ["--anilist"]:   # stage 8a: the pins go onto the exported artifact
        _art = sqlite3.connect(sys.argv[2] if len(sys.argv) > 2
                               else os.path.join(ROOT, "build", "manga-metadata.sqlite"))
        apply_anilist_pins(_art)
        _art.close()
        sys.exit(0)
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "build", "opentome.db")
    _db = sqlite3.connect(path, timeout=60)
    apply_exclusions(_db)                # excluded works first: nothing later should touch their rows
    apply_line_corrections(_db)          # lines first: a volume correction may target one
    apply_volume_corrections(_db)
