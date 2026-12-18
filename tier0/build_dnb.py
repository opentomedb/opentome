"""Stage 3e: the German market from the Deutsche Nationalbibliothek (docs/dnb-design.md).

    python3 tier0/build_dnb.py build/opentome.db [carry-artifact]

German Wikipedia documents ~35 manga lines with volume tables (docs/german-market.md);
legal deposit puts every German print volume in DNB, CC0. This stage turns DNB's
Japanese-origin print manga and light novels into DE release lines:

  1. records     tier0/dnb_enumerate.py (five channels, cached; zero network on a rerun), plus
                 the carried-ISBN recovery: a published German volume the channels no longer
                 return is fetched by ISBN once (recover_carried, 2026-11-07)
  2. select      Japanese origin; manga or light novel (tier0/dnb_marc.classify); print
                 only (the queries say bbg=A*; an e-book only as the print volume it reproduces,
                 channel 5, dropped when a print record of that ISBN exists); bundles, box sets, artbooks, guides and
                 combined "1 - 3" records are not volumes in v1
  3. volumes     ISBN twins merged (a pre-publication record + the deposit copy, or a
                 special edition sharing the ISBN); an ISBN on records with DIFFERENT
                 volume numbers is a box-set ISBN and is dropped from all of them
  4. lines       parent IDN (773$w); else folded series + publisher (+ medium, edition);
                 else folded bare title + publisher; series/title clusters fold into the
                 parent line of the same folded name + publisher + edition. Line id =
                 hash of 'dnb:<parent IDN>' / 'dnb:<lowest member IDN>' -- source data
                 only, so relinking a line to another work never re-keys it. A line whose
                 key changed (DNB catalogued a set record for a series keyed by its lowest
                 member) keeps the published id of the carried line whose ISBNs it still
                 holds by a strict majority (adopt_published_ids; docs/id-scheme.md
                 "continuity first") -- the id stays, no redirect is needed
  5. merge       with the German Wikipedia lines: an ISBN shared with a Wikipedia volume
                 attaches to that volume (it gains dnb claims); a DNB line holding the
                 majority of a Wikipedia line's shared ISBNs merges into it and keeps its
                 rl_ id; a second such DNB line is a sibling (same work, own id); a DNB
                 line sharing ISBNs with several Wikipedia lines merges into the one it
                 shares most with, and the others are left as they are
  6. link        tier0/dnb_link.py, title + author only. Merged/sibling lines are the
                 ground truth: the linker runs on them too, and a wrong link there fails
                 export/test_artifact.py
  7. load        high/medium links and ISBN siblings become release lines; low and
                 ambiguous go to build/dnb-review.tsv; the rest stay in the staging tables
  8. redirects   a German line id in the carried artifact that this build no longer has
                 is redirected (id_redirect) to the line now holding most of its ISBNs

Dates (decision 2): 008 year -> 'published', precision 'year', from any deposited
record; an announcement-only volume (every record at leader/17 = '8') takes its 263
planned month as 'projected', precision 'month' -- and when its year is after the
current year it is held back altogether (2027-2030 placeholders, likely cancellations).
Every claim: source 'dnb', licence 'cc0', source_url https://d-nb.info/<IDN>. No
covers, no blurbs (856 is never read).
"""
import collections, datetime, json, os, re, sqlite3, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "schema"))
import dnb_enumerate as E
import dnb_link as L
import dnb_marc as M
import dnb_sru as S
import carried_ids as CI
from load import LICENCE, _id
sys.path.insert(0, os.path.join(ROOT, "tier2"))
import corrections as CORR                 # lines.json link_work (krcn-design R2)

NOW = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
# UTC, as SQLite's 'now' in the gates and the CI runner (2026-12-01): a local date a day behind UTC kept seven
# projected months the artifact gate then counted as 13 months past.
TODAY = datetime.datetime.now(datetime.timezone.utc).date()
CURRENT_YEAR = TODAY.year
SRC = "dnb"
BUILD = os.path.join(ROOT, "build")

STAGING_DDL = """
CREATE TABLE IF NOT EXISTS dnb_line (       -- one row per DNB line, exported or not
    key TEXT PRIMARY KEY,                   -- 'dnb:<parent IDN>' | 'dnb:<lowest member IDN>'
    rl_id TEXT NOT NULL,                    -- the release line it is (or would be)
    name TEXT, publisher TEXT, medium TEXT, edition TEXT,
    n_volumes INTEGER,
    tier TEXT, via TEXT,                    -- the linker's verdict, whatever the role
    link_work TEXT, candidates TEXT,
    role TEXT NOT NULL,                     -- merged | sibling | linked | kept | review | unlinked
                                            -- | out_of_scope (a Korean/Chinese work) | absorbed
    wiki_line TEXT, truth_work TEXT,        -- merged / sibling: the Wikipedia line and its work
    exported INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS dnb_member (     -- one row per DNB volume record kept
    idn TEXT PRIMARY KEY, line_key TEXT, number TEXT, isbn13 TEXT,
    volume_id TEXT,                         -- NULL when the volume did not reach `volume`
    fate TEXT NOT NULL,                     -- created | attached | held_future | dropped_* | line_*
    filled TEXT,                            -- attached: the empty Wikipedia columns it filled (JSON)
    announced_only INTEGER);                -- 1 when no record of its volume was deposited yet
"""


def url(idn):
    """A record's url; a section key's IDN ('136474614X#goldundsilber', split_sections) is the set record's."""
    return "https://d-nb.info/" + idn.split("#")[0]


def idn_key(i):
    """IDNs are digit strings with an optional X check character; compare as numbers."""
    return (len(i), i)


# A set filed in sections (2026-11-06). DNB keeps a series published in seasons under ONE set record and numbers
# each season from 1: 245 $n '[1st season]' $n '1' ... $n '2nd season' $n '1' (773 $q '11st 11', '12nd 11'), or
# 245 $n '[...]' $p 'Season II' $n '1' (773 $q 'se12 11'). Read as one line, every number after the first season's
# is a duplicate and the set sits in review for good; the publisher sells each season as its own series ('<Title> –
# 3rd Season', the announcement records' 490). So a section whose numbers repeat another's is its own line.
PLACEHOLDER = re.compile(r"^\[?\s*(?:\.\.\.|…)\s*\]?$")           # '[...]': DNB's "no designation at this level"


def _bare(s):
    """A designation without its statement of responsibility and the cataloguer's brackets ('[Season I]')."""
    return re.sub(r"^\[\s*|\s*\]$", "", M.clean(s).split(" / ")[0].strip()).strip()


def section(r):
    """The section of its set a DNB volume record is filed under, or None: what stands in 245 BEFORE the last $n
    (the volume number) -- the first leading $n that is a designation in words ('2nd season'), else, when every
    leading $n is the placeholder '[...]', the first leading $p ('Season II'). A leading $n that is a plain number
    is not a section: it groups a running count ('1' over volumes 1-5, '3' over 11-15) or IS the volume number above
    a part of an arc ('Teil 10.' $p ... $n 'Teil 1.'), and both stay as they were."""
    f = next(iter(M.fields(r, "245")), None)
    ns = [k for k, (c, _) in enumerate(f or ()) if c == "n"]
    if len(ns) < 2:
        return None
    lead = f[:ns[-1]]
    for n in (M.clean(v).split(" / ")[0].strip() for c, v in lead if c == "n"):
        if PLACEHOLDER.match(n):
            continue
        if M._NUM.match(n) or not re.search(r"[^\W\d_]", n):
            return None
        return _bare(n) or None
    return next((_bare(v) for c, v in lead if c == "p" and _bare(v)), None)


def split_sections(groups, parents, home=False):
    """Re-file the volumes of a set whose sections repeat the volume numbers: each section's groups move from
    'parent' <set IDN> to the pseudo-set '<set IDN>#<folded section>', and the pseudo-set records come back
    ({pseudo id: the set record with 245 $a '<set title> – <section>'}) for cluster / shape_line, which then
    treat a section like any set: its key is 'dnb:<set IDN>#<section>' (source data only, never a member's
    IDN -- a member's IDN can be the natural key that minted ANOTHER published line of the season, and continuity
    would hand that line's id over), and the publisher's own announcement line of the same name and publisher
    family folds into it. Nothing moves in a set whose numbers do not collide across sections (one designation for
    the whole set, seasons that keep counting). A volume with no section stays with the set.

    home=False (the KR/CN round, 2026-11-06): every section moves; a collision had always meant review
    'duplicate_numbers', so no exported line changes. home=True (the German JP round, 2026-11-07): the section
    that was catalogued first -- the one holding the set's lowest-IDN numbered volume -- stays the set itself,
    under 'dnb:<set IDN>' and the set's name, because that line is published with exactly that section's
    volumes (the first volume seen per number: Pokémon - die großen Abenteuer, Gorgeous Carat); only the other
    sections move. Ids are a public contract: this keeps every published line and volume id, with no redirect."""
    by_parent = collections.defaultdict(list)
    for g in groups:
        if g["parent"] in parents:
            sec = next((s for s in (section(v["r"]) for v in g["members"] if g["parent"] in M.parent_idns(v["r"])) if s), None)
            by_parent[g["parent"]].append((g, sec, L.fold(sec, False) if sec else ""))
    pseudo = {}
    for pidn, gs in sorted(by_parent.items()):
        holders = collections.defaultdict(set)
        for g, _, slug in gs:
            if g["num"]:
                holders[g["num"]].add(slug)
        if not any(len(h) > 1 for h in holders.values()):
            continue
        p = parents[pidn]
        title = M.clean(M.first(p, "245", "a"))
        ordered = sorted(gs, key=lambda x: idn_key(x[0]["primary"]))
        stay = next((slug for g, _, slug in ordered if slug and g["num"]), "") if home else ""
        for g, sec, slug in ordered:
            if not slug or slug == stay:
                continue
            sid = "%s#%s" % (pidn, slug)
            g["parent"] = sid
            if sid not in pseudo:
                pseudo[sid] = dict(p, df=[(t, i1, i2, [(c, "%s – %s" % (title, sec) if c == "a" else v) for c, v in sf]
                                           if t == "245" else sf) for t, i1, i2, sf in p["df"]])
    return pseudo


# One German manga publisher under successive names -- a series keeps its numbering across a
# rebrand, so its line must too. VIZ Media Switzerland SA published as KAZÉ Manga, which became
# Crunchyroll Manga, whose list moved to Pegasus Manga (2026-09-24 review: 49 works split into
# consecutive-number lines, 33 of them along this chain); Planet Manga is Panini's imprint.
PUBLISHER_FAMILY = {"vizmed": "kaze", "crunch": "kaze", "pegasu": "kaze", "planet": "panini"}


def pubkey(p):
    k = L.fold(re.sub(r"(?i)\b(gmbh|verlag\w*|verl\.?-?ges\.?|verlagsgesellschaften|mbh|manga!?|sa|ag)\b",
                      "", p or ""), False)[:6]
    return PUBLISHER_FAMILY.get(k, k)


# ---- 2. select --------------------------------------------------------------------

def select(recs, parents=None, in_scope=None):
    """-> (kept volume dicts, Counter of drop reasons). A volume of a boxed set (the parent
    is a box: 'Behältnis', 'Kassette', 'Schuber', a bundle title) with no ISBN of its own is
    part of the box, not a volume, in v1; one with its own ISBN is a book, but the box never
    becomes its line. in_scope: the origin predicate -- dnb_marc.origin_in_scope for the
    JP round (the default), dnb_marc.krcn_in_scope for the KR/CN round (tier0/krcn_lines.py)."""
    in_scope = in_scope or M.origin_in_scope
    boxes = {k for k, p in (parents or {}).items() if M.box_parent(p)}
    printed = {i for r in recs.values() if not r.get("ebook") for i in M.isbns(r)}
    kept, drop = [], collections.Counter()
    for r in recs.values():
        if M.is_parent(r):
            continue
        if r.get("ebook") and printed & set(M.isbns(r)):
            drop["ebook_print_held"] += 1      # a bridged e-book (channel 5) whose print record turned up
            continue
        in_box = bool(boxes & set(M.parent_idns(r)))
        if in_box and not M.isbns(r):
            drop["in_boxed_set"] += 1          # a volume of a box with no ISBN of its own
            continue
        if not in_scope(r):
            drop["origin_out_of_scope"] += 1
            continue
        cls = M.classify(r)
        if cls not in ("manga", "light_novel"):
            drop["class_" + cls] += 1
            continue
        num, kind, numsrc = M.volume_number(r)
        if kind == "range":
            drop["combined_range"] += 1
            continue
        kept.append({"r": r, "idn": M.idn(r), "medium": cls, "num": num, "numsrc": numsrc,
                     "isbns": M.isbns(r), "ann": M.is_announcement(r),
                     # a box never keys a line: a book that was also sold in a box (its own
                     # ISBN) clusters by its series / title instead
                     "parent": None if in_box else (M.parent_idns(r) or [None])[0]})
    return kept, drop


# ---- 3. volumes (ISBN twins) ----------------------------------------------------------

def _tkey(v):
    return L.fold(M.bare_title(v["r"]), False)


def twins(vols):
    """-> (groups, dropped ISBNs). A group is one physical volume: records joined by a
    shared ISBN that is not a box-set ISBN (on records with different volume numbers) and
    not a collision (on records sharing neither parent nor folded title)."""
    by_isbn = collections.defaultdict(list)
    for v in vols:
        for i in v["isbns"]:
            by_isbn[i].append(v)
    boxset = {i for i, vs in by_isbn.items() if len({v["num"] for v in vs if v["num"]}) > 1}
    # an ISBN on records of two DIFFERENT sets (both have a 773, not the same one) whose folded
    # titles differ too is a cataloguing collision, not one book -- it joins nothing and is
    # dropped from both. A set-less record twinning a set member stays a twin: DNB re-catalogues
    # One Piece volumes under their chapter title ("Gear") with no 773, same ISBN, same number.
    boxset |= {i for i, vs in by_isbn.items()
               if any(v["parent"] and vs[0]["parent"] and v["parent"] != vs[0]["parent"]
                      and _tkey(v) != _tkey(vs[0]) for v in vs[1:])}
    up = {v["idn"]: v["idn"] for v in vols}

    def find(x):
        while up[x] != x:
            up[x] = up[up[x]]
            x = up[x]
        return x
    for i, vs in by_isbn.items():
        if i in boxset:
            continue
        for v in vs[1:]:
            a, b = find(vs[0]["idn"]), find(v["idn"])
            if a != b:
                up[max(a, b, key=idn_key)] = min(a, b, key=idn_key)
    members = collections.defaultdict(list)
    for v in vols:
        members[find(v["idn"])].append(v)
    groups = []
    for ms in members.values():
        ms.sort(key=lambda v: (v["ann"], idn_key(v["idn"])))      # deposited records first
        groups.append(group_of(ms, boxset))
    return groups, boxset


def group_of(ms, boxset):
    p = ms[0]
    r = p["r"]
    isbns = [i for v in ms for i in v["isbns"] if i not in boxset]
    isbns = list(dict.fromkeys(isbns))
    series = next((s for v in ms for s in M.series_statements(v["r"])), None)
    return {
        "members": ms, "primary": p["idn"], "idns": [v["idn"] for v in ms],
        "num": next((v["num"] for v in ms if v["num"]), None),
        "numsrc": next((v["numsrc"] for v in ms if v["num"]), None),
        "medium": p["medium"], "edition": M.edition_marker(r),
        "parent": next((v["parent"] for v in ms if v["parent"]), None),
        "series": series[0] if series else None,
        "isbn": isbns[0] if isbns else None, "isbns": isbns,
        "pages": next((n for n in (M.pages(v["r"]) for v in ms) if n), None),
        "date": group_date(ms, isbns),
        "publisher": M.publisher(r), "bare": M.bare_title(r),
        # known only through its e-book (dnb_enumerate.bridge_ebooks): never keys a line or wins a number
        "bridged": all(v["r"].get("ebook") for v in ms),
    }


# {isbn13: 'YYYY-MM'}: the planned months of the last published artifact (set_carried_months, called by a
# run of either German round). Empty in a build with no carry and in the reload gates, which read ids only.
CARRIED_MONTHS = {}
KEPT_MONTHS = []        # the ISBNs group_date dated with a kept month since set_carried_months (a run reports them)


def group_date(ms, isbns=(), months=None):
    """-> (value, precision, type) | ('HELD', ...) for a future-year announcement | None.
    isbns: the group's own ISBNs; months: {isbn13: 'YYYY-MM'}, the planned months the last published
    artifact carries (default CARRIED_MONTHS)."""
    deposited = [v for v in ms if not v["ann"]]
    if deposited:
        ys = sorted(y for y in (M.year(v["r"]) for v in deposited) if y)
        # a bridged volume's year is its e-book's: the print came out no later -- a 'digital' date
        kind = "digital" if all(v["r"].get("ebook") for v in deposited) else "published"
        return (ys[0], "year", kind) if ys else None
    planned = next((m for m in (M.planned_month(v["r"]) for v in ms) if m), None)
    ys = [int(y) for y in (M.year(v["r"]) for v in ms) if y]
    kept = None
    if not planned:
        # DNB takes the 263 off an announcement when it starts cataloguing the book, days or weeks before
        # the record is finished and dated (leader/17 still '8', 264$c and 008 a bare year). The volume
        # keeps the month it was published with until the record is finished or names a month again:
        # 24 volumes went out undated on 2026-12-17, in the weeks their books reached the shops. Only
        # while the record still states the month's year: a book moved to another year keeps no month
        # of the old one. The rules below judge a kept month like any other plan (dropped after 12 months).
        months = CARRIED_MONTHS if months is None else months
        kept = next((i for i in isbns if i in months and int(months[i][:4]) in ys), None)
        planned = months[kept] if kept else None
    if planned:
        ys.append(int(planned[:4]))
    if ys and max(ys) > CURRENT_YEAR:
        return ("HELD", None, None)
    # A planned month more than PROJECTED_MAX_AGE months past on a record DNB never received
    # (legal deposit lags a median 120 days, p90 293) is no longer a plan -- most likely a
    # cancellation or a changed ISBN. The volume stays; its date is dropped, never shipped as
    # if it had happened.
    if planned and _months_ago(planned) > PROJECTED_MAX_AGE:
        return None
    if kept:
        KEPT_MONTHS.append(kept)
    return (planned, "month", "projected") if planned else None


PROJECTED_MAX_AGE = 12          # months


def _months_ago(ym):
    t = TODAY
    return (t.year - int(ym[:4])) * 12 + t.month - int(ym[5:7])


# ---- 4. lines ----------------------------------------------------------------------

def raw_key(g):
    ed = g["edition"] or ""
    if g["parent"]:
        return "parent:" + g["parent"]
    if g["series"]:
        return "series:%s|%s|%s|%s" % (L.fold(g["series"], False), pubkey(g["publisher"]), g["medium"], ed)
    if g["num"]:
        return "title:%s|%s|%s|%s" % (L.fold(g["bare"], False), pubkey(g["publisher"]), g["medium"], ed)
    return "single:" + g["primary"]


def _numbers(gs):
    return {g["num"] for g in gs if g["num"]}


def cluster(groups, parents):
    """-> {line key: [groups]}. Raw clusters (parent set / series statement / bare title) that
    share a signature -- folded name, publisher family, medium, edition marker -- are one line:
      * series- and title-keyed clusters of one signature merge ("Black Clover 37" announced
        with no series statement joins "Black Clover" with one);
      * parent sets of one signature merge while their volume numbers stay disjoint (a new
        set record per publisher name: KAZÉ 1-26, Crunchyroll 27-30, Pegasus 31-32); a set
        that repeats the numbers is another edition and stays apart;
      * the series/title cluster then folds into the parent line when exactly one is left.
    A light novel and its manga adaptation often share a title and a publisher -- medium is
    part of the signature."""
    raw = collections.defaultdict(list)
    for g in groups:
        raw[raw_key(g)].append(g)
    by_sig = collections.defaultdict(lambda: {"parents": [], "loose": []})
    for k, gs in raw.items():
        media = collections.Counter(g["medium"] for g in gs)
        medium = "light_novel" if media["light_novel"] > media["manga"] else "manga"
        if k.startswith("parent:"):
            p = parents.get(k[7:])
            if p is None:
                by_sig[k]["parents"].append((k, gs))          # an unknown set: on its own
                continue
            pubs = collections.Counter(g["publisher"] for g in gs if g["publisher"])
            pub = M.publisher(p) or (pubs.most_common(1)[0][0] if pubs else None)
            sig = (L.fold(M.clean(M.first(p, "245", "a")), False), pubkey(pub), medium, M.edition_marker(p) or "")
            by_sig[sig]["parents"].append((k, gs))
        elif k.startswith(("series:", "title:")):
            by_sig[tuple(k.split(":", 1)[1].split("|"))]["loose"].append((k, gs))
        else:
            by_sig[k]["loose"].append((k, gs))
    out = {}

    def emit(gs, parent_ids):
        # a bridged volume's IDN is an e-book's: it keys a line only when the line has no print record
        own = [i for g in gs if not g.get("bridged") for i in g["idns"]] or [i for g in gs for i in g["idns"]]
        key = "dnb:" + (min(parent_ids, key=idn_key) if parent_ids else min(own, key=idn_key))
        if key in out:
            # a record that is a set's id AND a kept volume: writing on would drop the first cluster's volumes
            # (serial records did this until 2026-12-01, dnb_marc.is_parent)
            raise AssertionError("build_dnb.cluster: two clusters share the line key %s (%d and %d volumes; %s / %s)" % (
                key, len(out[key]), len(gs), sorted(i for g in out[key] for i in g["idns"])[:4],
                sorted(i for g in gs for i in g["idns"])[:4]))
        out[key] = gs
    for sig, d in by_sig.items():
        merged = []                      # [(parent ids, groups)], sets merged while disjoint
        for k, gs in sorted(d["parents"], key=lambda kg: idn_key(kg[0][7:])):
            for m in merged:
                a, b = _numbers(m[1]), _numbers(gs)
                # disjoint, or one shared number (a transitional volume both catalogued) between
                # sets of 3+ volumes; a small set repeating a number is another edition
                if not a & b or (len(a & b) == 1 and min(len(a), len(b)) >= 3):
                    m[0].append(k[7:])
                    m[1].extend(gs)
                    break
            else:
                merged.append(([k[7:]], list(gs)))
        loose = [g for _, gs in d["loose"] for g in gs]
        if loose and len(merged) == 1:
            merged[0][1].extend(loose)
            loose = []
        for pids, gs in merged:
            emit(gs, pids)
        if loose:
            emit(loose, [])
    return out


def join_published_names(clusters, parents, carried_names, carried_isbns=None):
    """Announcement records join the line they name (2026-11-30). A loose cluster (series- or title-keyed, no
    set record) whose signature -- folded name, publisher family, medium, edition marker -- is a carried SET
    line's published name joins that line instead of founding a one-volume twin: Altraverse's Slime Ultra
    Edition set record is titled like the regular set ("... in einer anderen Welt", 250 "Ultra Edition"), the
    catalogue published its line under the volumes' series statement "Meine Wiedergeburt als Schleim. Ultra
    Edition", and the vol 6 announcement carries that statement and no 773, so cluster() matched it to
    nothing. The set line's published name is the carried line's that holds most of its ISBNs (the id the
    set continues under is only decided later, adopt_published_ids), else the one of its key-derived id.
    The numbers must stay disjoint, as cluster() rules for sets -- a number the set holds as an ISBN-less record
    (a placeholder) aside; one candidate line only.
    -> (clusters, [(loose key, set line key)] joined): the joins go to meta dnb:stats, and the measure
    gate's reload (export/measure_library.same_ids) replays them with replay_joins -- the carry is an
    input of the build the reload does not have."""
    if not carried_names:
        return clusters, []
    owner = {}                       # isbn -> carried line id
    for tid, isbns in (carried_isbns or {}).items():
        for i in isbns:
            owner.setdefault(i, tid)

    def published_name(key, gs):
        votes = collections.Counter(owner[i] for g in gs for i in g["isbns"] if i in owner)
        if votes:
            top = votes.most_common(2)
            if len(top) == 1 or top[0][1] > top[1][1]:
                return carried_names.get(top[0][0])
        return carried_names.get(_id("rl_", key))
    by_sig = collections.defaultdict(list)
    for key, gs in clusters.items():
        pidn = key[4:]
        if pidn not in parents:
            continue
        name = published_name(key, gs)
        if not name:
            continue
        p = parents[pidn]
        media = collections.Counter(g["medium"] for g in gs)
        medium = "light_novel" if media["light_novel"] > media["manga"] else "manga"
        pubs = collections.Counter(g["publisher"] for g in gs if g["publisher"])
        pub = M.publisher(p) or (pubs.most_common(1)[0][0] if pubs else None)
        by_sig[(L.fold(name, False), pubkey(pub), medium, M.edition_marker(p) or "")].append(key)
    if not by_sig:
        return clusters, []
    out, joined = dict(clusters), []
    for key, gs in clusters.items():
        if key[4:] in parents:
            continue
        rk = raw_key(gs[0])
        if not rk.startswith(("series:", "title:")):
            continue
        sig = tuple(rk.split(":", 1)[1].split("|"))
        targets = by_sig.get(sig, [])
        if len(targets) != 1 or targets[0] not in out:
            continue
        target = targets[0]
        # disjoint, except where the set holds a number as an ISBN-less record (an announcement placeholder,
        # "Bd.100"): the set itself announces that volume, so the loose record is another printing of it -- it joins,
        # and shape_line keeps one record per number (dropped_duplicate_number). 2026-12-01: the one such clash in the
        # catalogue (a second printing of a vol 100 beside the series' placeholder and jubilee edition, with the vol 109
        # announcement); refused, the two shipped as a second line named like the series
        if (_numbers(out[target]) & _numbers(gs)) - {g["num"] for g in out[target] if not g["isbns"]}:
            continue
        out[target] = out[target] + gs
        del out[key]
        joined.append((key, target))
    return out, joined


def replay_joins(clusters, joined):
    """The reload's half of join_published_names: apply the recorded (loose key, set line key) joins."""
    out = dict(clusters)
    for key, target in joined or []:
        if key in out and target in out:
            out[target] = out[target] + out[key]
            del out[key]
    return out


def shape_line(key, gs, parents):
    """Number the line's volumes: one group per number (the deposited, lowest-IDN record
    wins), an unnumbered group is volume 1 of a one-volume line and dropped otherwise.
    -> (line dict, [(group, fate)] for the groups that did not make it)"""
    out, lost, seen = [], [], set()
    if any(g.get("bridged") for g in gs):
        # A bridged volume (dnb_enumerate.bridge_ebooks) stays only where the line's e-books are shown to mirror
        # it -- decided BEFORE numbers are, so a print record never loses its number to a volume that then goes.
        # Measured 2026-12-01 on the pairs DNB holds both of (one print volume per line removed, its e-book
        # bridged): 82% land on the print line and number; the rest found a line of their own from an e-book
        # title ('<title> - <German subtitle> 01') or carry e-book numbering ('E-Manga 26' is print 13). A print
        # volume confirms when an e-book names it under its own number (DNB slips: print 1 named by e-books 1 and
        # 12), disagrees when e-books name it only otherwise; the line needs BRIDGE_MIN_AGREE confirmations and
        # BRIDGE_AGREE_RATIO of them per disagreement.
        agree = disagree = 0
        for g in gs:
            en = {n for v in g["members"] for n in v["r"].get("ebook_nums", ())}
            if en and not g.get("bridged"):
                agree += g["num"] in en
                disagree += g["num"] not in en
        if agree < BRIDGE_MIN_AGREE or agree < BRIDGE_AGREE_RATIO * disagree:
            lost += [(g, "dropped_bridge_unconfirmed") for g in gs if g.get("bridged")]
            gs = [g for g in gs if not g.get("bridged")]
    # a print record beats a bridged volume (known only through its e-book); the regular edition beats a limited /
    # special one; a deposited volume an announcement; a volume with its own ISBN one without; then the first
    # catalogued (a later record of the same number is usually a reprint)
    gs = sorted(gs, key=lambda g: (bool(g.get("bridged")), g["date"] is not None and g["date"][0] == "HELD",
                                   all(v["ann"] for v in g["members"]), g["edition"] is not None,
                                   not g["isbns"], idn_key(g["primary"])))
    for g in gs:
        num = g["num"]
        if num is None:
            # only a real one-shot is volume 1: no set, no series, no digit in its title (a
            # digit there is a number the parser could not place, or a bundle)
            r = g["members"][0]["r"]
            if len(gs) == 1 and not g["parent"] and not g["series"] and \
                    not re.search(r"\d", M.clean(M.first(r, "245", "a"))):
                num = "1"
            else:
                lost.append((g, "dropped_unnumbered"))
                continue
        if num in seen:
            lost.append((g, "dropped_duplicate_number"))
            continue
        seen.add(num)
        out.append(dict(g, number=num))
    # a bridged volume adds a volume and nothing else: the line's name, titles, authors, publisher, medium and
    # edition are its print records' (an e-book's series statement renamed a print line, 2026-12-01)
    basis = [g for g in out if not g.get("bridged")] or out
    pidn = key[4:] if key[4:] in parents else None
    p = parents.get(pidn) if pidn else None
    name = (M.clean(M.first(p, "245", "a")) if p is not None else None) \
        or next((g["series"] for g in basis if g["series"]), None) \
        or (basis[0]["bare"] if basis else None)
    pubs = collections.Counter(g["publisher"] for g in basis if g["publisher"])
    media = collections.Counter(g["medium"] for g in basis)
    recs = ([p] if p is not None else []) + [v["r"] for g in basis for v in g["members"]]
    titles, orig = [], []
    # a volume's original title (240) names the SERIES in a normal set ("Kawaii Koi wa
    # Kikazaranai 1", "... 2") but the PART in an anthology set (Toriyama short stories: one
    # volume 240 'Kajika', the next 'Cowa!'): a volume's original title counts only when at
    # least half the line's volumes carry the same folded title
    vol_orig = collections.Counter()
    for g in basis:
        vol_orig.update({L.fold(t) for v in g["members"] for t in M.original_titles(v["r"])})
    for r in recs:
        o = M.original_titles(r)
        if r is not p:
            o = [t for t in o if 2 * vol_orig[L.fold(t)] >= len(basis)]
        orig += o
        titles += o
        # the title proper is a line title only on the parent or on a volume that belongs to
        # no set and no numbered series; otherwise it can be a PART title ("Ocarina of time"
        # inside The Legend of Zelda, "From the sea" inside Fire Force)
        a = M.clean(M.first(r, "245", "a"))
        if a and (r is p or not (M.parent_idns(r) or M.series_statements(r))):
            titles.append(a)
        titles += [s for s, _ in M.series_statements(r)]
    # a section line of a set (split_sections): the set's own title proper is a title of the line too --
    # it is what links the sections to one work
    if "#" in key[4:] and key[4:].split("#")[0] in parents:
        a = M.clean(M.first(parents[key[4:].split("#")[0]], "245", "a"))
        if a and a not in titles:
            titles.append(a)
    authors, gnd = [], []
    for r in recs:
        authors += [a for a in M.creators(r) if a not in authors]
        gnd += [i for i in M.creator_ids(r) if i not in gnd]
    line = {"key": key, "rl_id": _id("rl_", key), "name": name,
            "publisher": pubs.most_common(1)[0][0] if pubs else (M.publisher(p) if p is not None else None),
            "medium": "light_novel" if media.get("light_novel", 0) > media.get("manga", 0) else "manga",
            "edition": next((g["edition"] for g in basis if g["edition"]), None) or
                       (M.edition_marker(p) if p is not None else None),
            "vols": out, "titles": list(dict.fromkeys(titles)), "orig": list(dict.fromkeys(orig)),
            "authors": authors, "gnd": gnd}
    return line, lost


BRIDGE_MIN_AGREE = 2           # print volumes whose e-book carries their number: a line's evidence for bridging
BRIDGE_AGREE_RATIO = 4         # ... and at least this many of them per print volume its e-books name otherwise


FORMAT = {"massiv": "omnibus", "mehrfachband": "omnibus", "deluxe": "deluxe", "perfect": "deluxe",
          "collector": "deluxe", "kanzenban": "deluxe", "ultra": "deluxe"}


# ---- 5. Wikipedia DE lines ---------------------------------------------------------------

def wiki_lines(db):
    """The German lines already in the catalogue (Wikipedia): {rl_id: {work, vols}} and
    {isbn: (rl_id, volume_id)}."""
    W, by_isbn = {}, {}
    for rid, wid, med, name in db.execute("""SELECT rl.id, rl.work_id, rl.medium,
            (SELECT value FROM claim WHERE entity='release_line' AND entity_id=rl.id AND field='line_name'
             ORDER BY retrieved_at DESC LIMIT 1) FROM release_line rl WHERE rl.market='DE'"""):
        W[rid] = {"work": wid, "vols": {}, "medium": med, "name": name}
    for vid, rid, num, isbn in db.execute("""SELECT v.id, v.release_line_id, v.number, v.isbn13 FROM volume v
                                             JOIN release_line rl ON rl.id=v.release_line_id
                                             WHERE rl.market='DE'"""):
        W[rid]["vols"][num] = (vid, isbn)
        if isbn:
            by_isbn[isbn] = (rid, vid)
    return W, by_isbn


def assign_roles(lines, W, w_isbn):
    """Set line['role'] / ['wiki_line'] from ISBN overlap with the Wikipedia lines."""
    best_for_w = collections.defaultdict(list)
    for ln in lines:
        shared = collections.Counter(w_isbn[i][0] for g in ln["vols"] for i in g["isbns"] if i in w_isbn)
        ln["role"], ln["wiki_line"] = None, None
        if not shared:
            continue
        rid, n = max(shared.items(), key=lambda kv: (kv[1], len(W[kv[0]]["vols"]), kv[0]))
        mine = sum(1 for g in ln["vols"] if g["isbns"])
        theirs = sum(1 for _, isbn in W[rid]["vols"].values() if isbn)
        if 2 * n >= min(mine, theirs):          # the majority of the smaller side
            best_for_w[rid].append((n, ln))
    for rid, cands in best_for_w.items():
        cands.sort(key=lambda t: (-t[0], idn_key(t[1]["key"][4:])))
        for i, (_, ln) in enumerate(cands):
            ln["role"], ln["wiki_line"] = ("merged" if i == 0 else "sibling"), rid


def adopt_published_ids(lines, carried_isbns, W, carried_names=None):
    """Continuity for the JP round (2026-11-07; docs/id-scheme.md "continuity first", the rule the
    KR/CN round runs in krcn_identity.line_ids). A line's natural key moves when DNB catalogues a
    set record for a series that was keyed by its lowest member, or re-files its members: the 11-07
    refresh re-keyed nine published lines (Mission: Yozakura Family, Heart Gear, ...) and their 37
    volumes that way, each with a redirect, which tripped the German retired-volume cap. The line
    is the same line, so it keeps the published id instead:
      1. continuity -- a line whose own-key id is in the carry keeps it (nothing to do here);
      2. lookup -- a line whose own-key id was never published takes the published German line
         (not a Wikipedia line: assign_roles merges into those; not a KR/CN-born one: carried_isbns
         leaves them out) that no built line keeps by its own key, when it holds a STRICT majority
         of that line's published ISBNs. Several lines for one id: the most ISBNs held, then the
         lowest own key; one line for several ids: the most held, then the lowest id. The rest is
         7b's (carried_ids.redirects: a redirect by majority, a retirement, or a loud orphan).
    A merged line ships under the Wikipedia id and never adopts. An adopted line keeps its PUBLISHED
    name (carried_names; a consumer's, and the carry's alias rows must survive -- E1); the set record's
    own title joins its titles, so it is an alias and a linker title. -> [(published id, key)]."""
    if not carried_isbns:
        return []
    minted = {ln["rl_id"] for ln in lines}
    free = {t: s for t, s in carried_isbns.items() if s and t not in minted and t not in W}
    if not free:
        return []
    by_isbn = collections.defaultdict(set)
    for t, s in free.items():
        for i in s:
            by_isbn[i].add(t)
    pairs = []
    for ln in lines:
        if ln["rl_id"] in carried_isbns or ln["role"] == "merged":
            continue
        shared = collections.Counter(t for g in ln["vols"] for i in set(g["isbns"]) for t in by_isbn.get(i, ()))
        pairs += [(-n, idn_key(ln["key"][4:]), t, ln) for t, n in shared.items() if 2 * n > len(free[t])]
    taken, adopted = set(), []
    for _, _, t, ln in sorted(pairs, key=lambda p: (p[0], p[1], p[2])):
        if t in taken or ln["rl_id"] in carried_isbns:      # the id is taken, or the line already adopted one
            continue
        ln["rl_id"], ln["own_id"] = t, ln["rl_id"]
        published = (carried_names or {}).get(t)
        if published and published != ln["name"]:
            if ln["name"] and ln["name"] not in ln["titles"]:
                ln["titles"].append(ln["name"])
            ln["name"] = published
        taken.add(t)
        adopted.append((t, ln["key"]))
    return adopted


EDITION_LABEL = {"deluxe": "Deluxe Edition", "massiv": "Massiv", "mehrfachband": "Mehrfachband",
                 "perfect": "Perfect Edition", "collector": "Collector's Edition",
                 "limited": "Limitierte Ausgabe", "kanzenban": "Kanzenban"}


def name_new_editions(lines, W, carried, carried_names=None):
    """A NEW edition line (its id never published) whose set record is titled exactly like another
    exported line of its work and medium is named '<title> – <edition>', the section lines' shape
    (split_sections): the 2026 'Perfect edition' hardcover of Mein Buchcafé in einer anderen Welt
    (2026-11-07) is its own line by its 250 marker, and DNB titles its set like the paperback's. One
    work never has two lines of one language and medium with the same name (docs/round-c.md;
    export/test_artifact.py name_collisions). A published line keeps its name: 144 such pairs
    shipped before that rule, and a published name is a consumer's. A title that already names its
    edition ('Dr. Slump Massiv') is left alone. -> [(key, new name)].

    Once such a line has shipped, its PUBLISHED name carries the edition (carried_names, the
    carry's series.name) while the set record still does not: the line keeps the published name
    (2026-11-08: the scheduled build after the first publish rebuilt the hardcover as 'Mein
    Buchcafé in einer anderen Welt' again -- E1 alias rows lost, a same-name pair). Only a name
    that is the built name plus the edition label is restored; a name changed upstream for another
    reason stays the build's business."""
    for ln in lines:
        label = EDITION_LABEL.get(ln["edition"])
        published = (carried_names or {}).get(ln["rl_id"])
        if label and published and ln["rl_id"] in (carried or {}) and \
                L.fold(published, False) == L.fold("%s – %s" % (ln["name"], label), False):
            ln["name"] = published
    taken = collections.defaultdict(set)
    for rid, w in W.items():
        if w.get("name"):
            taken[(w["work"], w.get("medium"), L.fold(w["name"], False))].add(rid)
    for ln in lines:
        if ln["work"] and ln["role"] in ("merged", "sibling", "linked", "kept"):
            taken[(ln["work"], ln["medium"], L.fold(ln["name"], False))].add(ln["rl_id"])
    named = []
    for ln in lines:
        label = EDITION_LABEL.get(ln["edition"])
        if not label or not ln["work"] or ln["role"] not in ("sibling", "linked", "kept") or ln["rl_id"] in (carried or {}):
            continue
        if not (taken[(ln["work"], ln["medium"], L.fold(ln["name"], False))] - {ln["rl_id"]}):
            continue
        if L.fold(label, False) in L.fold(ln["name"], False):
            continue
        ln["name"] = "%s – %s" % (ln["name"], label)
        named.append((ln["key"], ln["name"]))
    return named


def hold_wikidata_placed(lines, idx, carried=None):
    """A line only the second authority placed (dnb_link.link's Wikidata step) waits in review, where a person
    links it (lines.json link_work), in the two cases a title cannot settle. Both measured 2026-12-07 on the 37
    lines the step placed, every one under the right work:
    - its work has no line of its medium family (comic / novel) in any market: 2 lines, both novel series DNB
      files under DDC 741.5, the comics class, so the record reads manga (none of the 27 that were right);
    - its name is already a line of its work and medium: 8 lines, a second set under a name the work already
      had -- a short-story spin-off and anime film comics catalogued under the series' title with the difference
      in 245$b, a one-volume special printing, a later edition, a one-book omnibus -- which the name alone cannot
      tell apart (export/test_artifact.py name_collisions).
    After name_new_editions: an edition with a marker has its own name by then. Of two new sets under one name the
    larger links; a published line (carried) is never sent back; a person's link (via 'correction') is theirs to
    name, and its medium counts as the work's. -> [keys held]"""
    known = collections.defaultdict(set, {w: set(fams) for w, fams in idx.media.items()})
    taken, new = set(), []          # the library lines' names: a Wikipedia line's name is a title of the catalogue,
    for ln in lines:                # so a set of that name was answered by title and never reached the step
        if not ln["work"] or ln["role"] not in ("merged", "sibling", "linked", "kept"):
            continue
        if ln["role"] == "linked" and (ln["via"] or "").startswith("wikidata+") and ln["rl_id"] not in (carried or {}):
            new.append(ln)
            continue
        taken.add((ln["work"], ln["medium"], L.fold(ln["name"], False)))
        if ln["role"] in ("linked", "kept"):        # it ships as a line of its own, with its own medium
            known[ln["work"]].add(L.medium_family(ln["medium"]))
    held = []
    for ln in sorted(new, key=lambda ln: (-len(ln["vols"]), ln["key"])):
        k = (ln["work"], ln["medium"], L.fold(ln["name"], False))
        why = ("medium new to the work" if L.medium_family(ln["medium"]) not in known[ln["work"]]
               else "name taken" if k in taken else None)
        if why:
            ln.update(role="review", work=None, tier="low", via="%s, %s" % (ln["via"], why))
            held.append(ln["key"])
        else:
            taken.add(k)
    return held


# ---- the build (pure: records in, lines out) -----------------------------------------------

def build(recs, parents, idx, W, w_isbn, carried=None, link_work=None, carried_isbns=None, carried_names=None,
          link_medium=None):
    """-> (lines, stats, lost [(group, fate, line key)]). link_medium: {line key: medium} of the hand links that
    say one (lines.json link_work + medium): the library's class is wrong (a novel under DDC 741.5), and a
    person's medium beats the record's. carried: {tome_id: work_id} of the
    German lines in the last published artifact -- a line that shipped there keeps shipping
    (role 'kept', under its published work) when only the linker's answer changed: ids are a
    public contract, and a consumer may already store it. carried_isbns: {tome_id: {isbn13}} of
    those lines (carried_isbns()) and carried_names: {tome_id: name} (carried_names()), for
    adopt_published_ids."""
    allparents = dict(parents)
    allparents.update({k: r for k, r in recs.items() if M.is_parent(r)})
    vols, drop = select(recs, allparents)
    groups, boxset = twins(vols)
    allparents.update(split_sections(groups, allparents, home=True))
    clusters, joined = join_published_names(cluster(groups, allparents), allparents, carried_names, carried_isbns)
    lines, lost = [], []
    for key in sorted(clusters):
        ln, l2 = shape_line(key, clusters[key], allparents)
        lost += [(g, f, key) for g, f in l2]
        if not ln["vols"]:
            continue
        tier, work, cands, via = L.link(idx, ln["titles"], ln["authors"], ln["orig"], ln["name"], gnd=ln["gnd"],
                                        wikidata=True)
        ln.update(tier=tier, link_work=work, candidates=cands, via=via)
        lines.append(ln)
    assign_roles(lines, W, w_isbn)
    adopted = adopt_published_ids(lines, carried_isbns, W, carried_names)
    for ln in lines:
        if ln["role"] in ("merged", "sibling"):
            ln["truth_work"] = W[ln["wiki_line"]]["work"]
            ln["work"] = ln["truth_work"]
            lw = (link_work or {}).get(ln["key"])
            if lw:                      # the ISBNs decide; logged so a conflict is triageable
                print("  link_work %s: line is %s by ISBN under %s (link_work %s%s)"
                      % (ln["key"], ln["role"], ln["work"], lw, "" if lw == ln["work"] else ", CONFLICT"),
                      flush=True)
        else:
            ln["truth_work"] = None
            # the second authority never moves a published line: Wikidata is anyone's to edit, and an id a
            # consumer stores must not change works on one edit there. For a line that shipped under another
            # work the step has said nothing -- the answer is the one the titles gave, none, and the 'kept' rule
            # below keeps the line where it is; said out loud, for a person to look at
            shipped = (carried or {}).get(ln["rl_id"])
            if (ln["via"] or "").startswith("wikidata+") and shipped in idx.name and shipped != ln["link_work"]:
                print("  Wikidata names %s for the published line %s (%s); it stays under %s"
                      % (ln["link_work"], ln["key"], ln["name"], shipped), flush=True)
                ln.update(tier="none", link_work=None, candidates=[], via=None)
            ln["role"] = {"high": "linked", "medium": "linked", "low": "review",
                          "ambiguous": "review"}.get(ln["tier"], "unlinked")
            ln["work"] = ln["link_work"] if ln["role"] == "linked" else None
            # a reviewed line a person linked (corrections/lines.json link_work): before the
            # out-of-scope rule below, which still applies
            lw = (link_work or {}).get(ln["key"])
            if lw:
                if lw in idx.name:
                    ln["role"], ln["work"], ln["via"] = "linked", lw, "correction"
                    ln["medium"] = (link_medium or {}).get(ln["key"]) or ln["medium"]
                else:
                    print("  STALE CORRECTION -- lines.json link_work %s -> %s: not a work in the catalogue"
                          % (ln["key"], lw), flush=True)
            if ln["role"] == "linked" and ln["work"] in idx.out_of_scope:
                ln["role"], ln["work"] = "out_of_scope", None      # a Korean / Chinese work (dnb_link.Index)
            # keep a published line only when the linker has simply lost its answer -- never
            # against counter-evidence (the creators now disagree with the work it shipped under)
            # or a scope rule; those lines go, and redirects() retires their ids to a successor
            counter = "authors differ" in (ln["via"] or "") and ln["link_work"] == (carried or {}).get(ln["rl_id"])
            if ln["role"] in ("review", "unlinked") and not counter and \
                    (carried or {}).get(ln["rl_id"]) in idx.name:
                ln["role"], ln["work"] = "kept", carried[ln["rl_id"]]
    edition_named = name_new_editions(lines, W, carried, carried_names)
    wikidata_held = hold_wikidata_placed(lines, idx, carried)
    stats = {"records": len(recs), "parents_known": len(allparents), "kept_records": len(vols),
             "dropped": dict(sorted(drop.items())), "volume_groups": len(groups),
             "twin_records_merged": len(vols) - len(groups), "boxset_isbns": len(boxset),
             "lines": len(lines), "adopted": len(adopted), "adopted_ids": adopted, "edition_named": edition_named,
             "joined": joined, "wikidata_held": wikidata_held}
    return lines, stats, lost


# ---- 7. load ----------------------------------------------------------------------------

def _claim(c, entity, eid, field, value, idn):
    c.execute("""INSERT OR REPLACE INTO claim
        (entity,entity_id,field,value,source,source_url,licence,retrieved_at)
        VALUES(?,?,?,?,?,?,?,?)""", (entity, eid, field, str(value), SRC, url(idn), LICENCE[SRC], NOW))


def _volume_claims(c, vid, g):
    p = g["primary"]
    if g["isbn"]:
        _claim(c, "volume", vid, "isbn13", g["isbn"], p)
    d = g["date"]
    if d and d[0] != "HELD":
        _claim(c, "volume", vid, "projected_date" if d[2] == "projected" else "release_date", d[0], p)
    if g["pages"]:
        _claim(c, "volume", vid, "page_count", g["pages"], p)
    _claim(c, "volume", vid, "volume_number", g["number"], p)


def unload(c):
    """Remove what a previous run of this stage wrote, so a rerun is a clean reload."""
    try:
        made_lines = [r[0] for r in c.execute("SELECT rl_id FROM dnb_line WHERE exported=1 AND role<>'merged'")]
        made_vols = [r[0] for r in c.execute("SELECT volume_id FROM dnb_member WHERE fate='created'")]
    except sqlite3.OperationalError:
        return
    for vid, filled in c.execute("SELECT DISTINCT volume_id, filled FROM dnb_member WHERE fate='attached' "
                                 "AND filled IS NOT NULL").fetchall():
        for col in json.loads(filled):
            if col == "release_date":
                c.execute("""UPDATE volume SET release_date=NULL, release_date_precision=NULL,
                             release_date_type='unknown' WHERE id=?""", (vid,))
            else:
                c.execute("UPDATE volume SET %s=NULL WHERE id=?" % col, (vid,))
    c.executemany("DELETE FROM volume WHERE id=?", [(v,) for v in made_vols])
    c.executemany("DELETE FROM release_line WHERE id=?", [(r,) for r in made_lines])
    # only 3e's own claims: the KR/CN stage (3f) writes source 'dnb' claims too (docs/krcn-design.md).
    # A merged row's rl_id is the Wikipedia line, which 3e never writes a line claim on.
    c.execute("""DELETE FROM claim WHERE source=? AND (
                     (entity='volume' AND entity_id IN (SELECT volume_id FROM dnb_member WHERE volume_id IS NOT NULL))
                  OR (entity='release_line' AND entity_id IN (SELECT rl_id FROM dnb_line WHERE role<>'merged')))""",
              (SRC,))
    c.execute("DELETE FROM dnb_line")
    c.execute("DELETE FROM dnb_member")


def load(db, lines, lost, W, w_isbn):
    """Write the exported lines, their volumes and claims, and the staging tables."""
    c = db.cursor()
    c.executescript(STAGING_DDL)
    unload(c)
    c.executescript("DROP TABLE dnb_line; DROP TABLE dnb_member;" + STAGING_DDL)
    st = collections.Counter()
    for ln in lines:
        exported = ln["role"] in ("merged", "sibling", "linked", "kept")
        rid = ln["wiki_line"] if ln["role"] == "merged" else ln["rl_id"]
        wvols = W[rid]["vols"] if ln["role"] == "merged" else {}
        if exported and ln["role"] != "merged":
            c.execute("""INSERT OR IGNORE INTO release_line
                (id,work_id,parent_id,medium,market,language,publisher,format,created_at,updated_at)
                VALUES(?,?,NULL,?,'DE','de',?,?,?,?)""",
                (rid, ln["work"], ln["medium"], ln["publisher"], FORMAT.get(ln["edition"]), NOW, NOW))
            _claim(c, "release_line", rid, "line_name", ln["name"], ln["key"][4:])
            if ln["publisher"]:
                _claim(c, "release_line", rid, "publisher", ln["publisher"], ln["key"][4:])
        n_out = 0
        for g in ln["vols"]:
            fate, vid = "line_" + ln["role"], None
            wiki = next((w_isbn[i] for i in g["isbns"] if i in w_isbn), None)
            if wiki:
                # the same book is already a Wikipedia volume: it gains dnb claims
                vid, fate = wiki[1], "attached"
            elif exported:
                if g["date"] and g["date"][0] == "HELD":
                    fate = "held_future"
                elif not g["isbn"] and not g["date"]:
                    fate = "dropped_no_date_no_isbn"
                elif g["number"] in wvols:
                    wvid, wisbn = wvols[g["number"]]
                    if wisbn and wisbn not in g["isbns"]:
                        fate = "dropped_number_clash"
                    else:
                        vid, fate = wvid, "attached"
                else:
                    vid, fate = _id("v_", rid, g["number"]), "created"
                    d = g["date"] if g["date"] else (None, None, None)
                    fmt = FORMAT.get(g["edition"] or ln["edition"])
                    c.execute("""INSERT OR IGNORE INTO volume
                        (id,release_line_id,number,title,isbn13,page_count,format,release_date,
                         release_date_precision,release_date_type,created_at,updated_at)
                        VALUES(?,?,?,NULL,?,?,?,?,?,?,?,?)""",
                        (vid, rid, g["number"], g["isbn"], g["pages"], fmt, d[0], d[1],
                         d[2] or "unknown", NOW, NOW))
            filled = None
            if vid:
                _volume_claims(c, vid, g)
                if fate == "attached":
                    done = fill_attached(c, vid, g)
                    filled = json.dumps(done) if done else None
                n_out += fate == "created"
            st[fate] += 1
            ann = int(all(v["ann"] for v in g["members"]))
            for m in g["members"]:
                c.execute("INSERT OR REPLACE INTO dnb_member VALUES(?,?,?,?,?,?,?,?)",
                          (m["idn"], ln["key"], g["number"], g["isbn"], vid, fate, filled, ann))
        if exported and ln["role"] != "merged" and not n_out and not c.execute(
                "SELECT 1 FROM volume WHERE release_line_id=?", (rid,)).fetchone():
            # every volume was attached elsewhere or held back: no empty line
            c.execute("DELETE FROM release_line WHERE id=?", (rid,))
            c.execute("DELETE FROM claim WHERE entity='release_line' AND entity_id=?", (rid,))
            ln["role"], exported = "absorbed", False
        ln["exported"] = exported
        c.execute("INSERT OR REPLACE INTO dnb_line VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (ln["key"], rid, ln["name"], ln["publisher"], ln["medium"], ln["edition"],
                   len(ln["vols"]), ln["tier"], ln["via"], ln["link_work"],
                   json.dumps(ln["candidates"][:8]), ln["role"], ln["wiki_line"], ln["truth_work"],
                   int(exported)))
    for g, fate, key in lost:
        for m in g["members"]:
            c.execute("INSERT OR REPLACE INTO dnb_member VALUES(?,?,?,?,NULL,?,NULL,?)",
                      (m["idn"], key, g["num"], g["isbn"], fate, int(all(v["ann"] for v in g["members"]))))
            st[fate] += 1
    db.commit()
    return st


def fill_attached(c, vid, g):
    """A Wikipedia volume that gained a DNB twin: fill what Wikipedia left empty. A
    Wikipedia date is never replaced (its day dates win); a projected date never fills a
    volume that has any date. -> the columns it filled, so unload() can put them back."""
    isbn, date, pc = c.execute("SELECT isbn13, release_date, page_count FROM volume WHERE id=?", (vid,)).fetchone()
    filled = []
    if not isbn and g["isbn"]:
        c.execute("UPDATE volume SET isbn13=? WHERE id=?", (g["isbn"], vid))
        filled.append("isbn13")
    d = g["date"]
    if not date and d and d[0] != "HELD":
        c.execute("""UPDATE volume SET release_date=?, release_date_precision=?, release_date_type=?
                     WHERE id=?""", (d[0], d[1], d[2], vid))
        filled.append("release_date")
    if pc is None and g["pages"]:
        c.execute("UPDATE volume SET page_count=? WHERE id=?", (g["pages"], vid))
        filled.append("page_count")
    return filled


# ---- 8. redirects ----------------------------------------------------------------------------

def carried_lines(carry):
    """{tome_id: work_id} of the German lines in the carried (last published) artifact."""
    if not carry or not os.path.exists(carry):
        return {}
    try:
        return dict(sqlite3.connect(carry).execute(
            "SELECT tome_id, tome_work_id FROM series WHERE language='de' AND tome_id IS NOT NULL"))
    except sqlite3.OperationalError:
        return {}


def carried_isbns(carry):
    """{tome_id: {isbn13}} of the German lines in the carried artifact that the JP round may adopt
    (adopt_published_ids): KR/CN-born lines (meta krcn_ids) are left out -- their own continuity
    rule keeps them (krcn_identity.line_ids), and the two rounds' ids must stay disjoint."""
    if not carry or not os.path.exists(carry):
        return {}
    C = sqlite3.connect(carry)
    try:
        rows = C.execute("SELECT s.tome_id, v.isbn13 FROM series s JOIN volumes v USING(gcd_series_id) "
                         "WHERE s.language='de' AND s.tome_id IS NOT NULL").fetchall()
    except sqlite3.OperationalError:
        return {}
    try:
        krcn = set(json.loads(C.execute("SELECT value FROM meta WHERE key='krcn_ids'").fetchone()[0]).get("lines", {}))
    except (sqlite3.OperationalError, TypeError, ValueError, AttributeError):
        krcn = set()
    out = collections.defaultdict(set)
    for t, i in rows:
        if t not in krcn and i:
            out[t].add(i)
    return dict(out)


def carried_months(carry):
    """{isbn13: 'YYYY-MM'} of the German volumes (both rounds) the carried artifact dates with a DNB planned
    month -- what group_date keeps for a volume whose announcement lost its 263."""
    if not carry or not os.path.exists(carry):
        return {}
    try:
        return {i: d for i, d in sqlite3.connect(carry).execute(
            "SELECT v.isbn13, v.release_date_raw FROM series s JOIN volumes v USING(gcd_series_id) "
            "WHERE s.language='de' AND v.isbn13 IS NOT NULL AND v.release_date_type='projected' "
            "AND v.release_date_precision='month' AND v.release_date_source='dnb'")
            if re.fullmatch(r"(19|20)\d\d-(0[1-9]|1[0-2])", d or "")}
    except sqlite3.DatabaseError:
        return {}


def set_carried_months(carry):
    """Read the carried artifact's planned months into CARRIED_MONTHS (run() of both German rounds)."""
    CARRIED_MONTHS.clear()
    CARRIED_MONTHS.update(carried_months(carry))
    del KEPT_MONTHS[:]


def kept_months_note():
    """One line for a run's log: how many volumes kept a planned month, and which."""
    kept = sorted(set(KEPT_MONTHS))
    return ("  planned months kept for announcements that lost their 263: %d of %d the last release carries %s"
            % (len(kept), len(CARRIED_MONTHS), kept[:8]))


def carried_names(carry):
    """{tome_id: name} of the German lines in the carried artifact (adopt_published_ids keeps a
    published name)."""
    if not carry or not os.path.exists(carry):
        return {}
    try:
        return {t: n for t, n in sqlite3.connect(carry).execute(
            "SELECT tome_id, name FROM series WHERE language='de' AND tome_id IS NOT NULL") if n}
    except sqlite3.OperationalError:
        return {}


def rekeyed(ids, adopted, joined):
    """-> sorted DNB line keys whose dnb_line.rl_id is not the hash of the key (the reload identity gate,
    measure_library.same_ids). Allowed: a line that adopted a published id ({key: rl id}), and a line a
    corrections/lines.json join folded into its survivor ({fragment rl id: survivor rl id}, load_joins)."""
    return sorted(k for k, rid in ids.items()
                  if _id("rl_", k) != rid and adopted.get(k) != rid and joined.get(_id("rl_", k)) != rid)


def redirects(db, carry, keep=()):
    """Retired ids resolve forever (docs/id-scheme.md). From the carried artifact:
      1. its own id_redirect rows are re-read, so a redirect survives every later build;
      2. a German line id it has that this build does not is redirected to the German line
         now holding most of its ISBNs, else to the same work's main German line ('retired');
      3. each of its volumes that is gone follows carried_ids.volume_successor (7b's rule): a
         unique ISBN in the successor line, else its number there, else a unique ISBN in the
         market, else the successor LINE itself ('retired': the volume is no longer in the
         catalogue, the id still resolves to where it belonged). When the LINE was retired to
         its work's main line, numbers are never used: the main line's vol N is another book.
    keep: volume ids corrections/lines.json line-volumes entries add at stage 5b, after this stage (corrections.
    load_line_volume_ids), and the survivor ids its join entries give a fragment's volumes there (load_join_volume_ids):
    present, never retired -- retiring one would leave an id both present and redirected.
    -> (lines redirected, lines with no successor)."""
    if not carry or not os.path.exists(carry):
        return 0, []
    A = sqlite3.connect(carry)
    try:
        for row in A.execute("SELECT old_tome_id, new_tome_id, entity, reason FROM id_redirect"):
            db.execute("INSERT OR IGNORE INTO id_redirect VALUES(?,?,?,?,?)", row + (NOW,))
    except sqlite3.OperationalError:
        pass                                  # an artifact from before id_redirect was exported
    try:
        old = A.execute("""SELECT s.tome_id, s.tome_work_id, v.volume_number, v.tome_id, v.isbn13 FROM series s
                           LEFT JOIN volumes v USING(gcd_series_id) WHERE s.language='de'""").fetchall()
    except sqlite3.OperationalError:
        return 0, []
    now = {r[0] for r in db.execute("SELECT id FROM release_line WHERE market='DE'")}
    vol_now = {r[0] for r in db.execute("""SELECT v.id FROM volume v JOIN release_line rl
                                           ON rl.id=v.release_line_id WHERE rl.market='DE'""")}
    vol_now |= set(keep)
    isbn_to, isbn_vols, line_of = {}, collections.defaultdict(list), {}
    for vid, rid, i in db.execute("""SELECT v.id, v.release_line_id, v.isbn13 FROM volume v JOIN release_line rl
                                     ON rl.id=v.release_line_id WHERE rl.market='DE' AND v.isbn13 IS NOT NULL"""):
        isbn_to[i] = (rid, vid)
        isbn_vols[i].append(vid)
        line_of[vid] = rid
    main_de = {}
    for rid, wid in db.execute("""SELECT rl.id, rl.work_id FROM release_line rl WHERE rl.market='DE'
                                  ORDER BY (SELECT COUNT(*) FROM volume v WHERE v.release_line_id=rl.id) DESC, rl.id"""):
        main_de.setdefault(wid, rid)
    redirected = {r[0] for r in db.execute("SELECT old_id FROM id_redirect")}
    by_old, work_of = collections.defaultdict(list), {}
    for tid, wid, num, vtid, isbn in old:
        work_of[tid] = wid
        if vtid:
            by_old[tid].append((num, vtid, isbn))
    moved, orphans = 0, []

    def put(old_id, new_id, entity, reason):
        if old_id != new_id and old_id not in redirected:
            db.execute("INSERT OR IGNORE INTO id_redirect VALUES(?,?,?,?,?)", (old_id, new_id, entity, reason, NOW))
            redirected.add(old_id)
    # a line whose natural key would mint a published id but that ships under another (adopt_published_ids: a
    # serial-keyed stub with no ISBNs, 2026-12-01): that id follows its key to the line, before any work fallback --
    # the stub may have been filed under another work
    try:
        by_key = {_id("rl_", k): rid for k, rid in db.execute("SELECT key, rl_id FROM dnb_line WHERE rl_id IS NOT NULL")
                  if rid in now}
    except sqlite3.OperationalError:          # a catalogue without the staging table
        by_key = {}
    retired_line = set()
    for tid in work_of:
        line = tid
        if tid not in now and tid not in redirected:
            votes = collections.Counter(isbn_to[i][0] for _, _, i in by_old[tid] if i in isbn_to)
            if votes:
                line = votes.most_common(1)[0][0]
                put(tid, line, "release_line", "correction")
            elif by_key.get(tid, tid) != tid:
                line = by_key[tid]
                put(tid, line, "release_line", "correction")
            elif work_of[tid] in main_de:
                line = main_de[work_of[tid]]
                put(tid, line, "release_line", "retired")
                retired_line.add(tid)
            else:
                orphans.append(tid)
                continue
            moved += 1
        elif tid in redirected:
            line, why = next(db.execute("SELECT new_id, reason FROM id_redirect WHERE old_id=?", (tid,)))
            if why == "retired":
                retired_line.add(tid)
        for num, vtid, isbn in by_old[tid]:
            if vtid in vol_now or vtid in redirected:
                continue
            # the rule 7b uses (tier0/carried_ids.volume_successor): a RETIRED line's volumes never
            # match the main line's books by number -- a unique ISBN in the market, else the line
            in_market = isbn_vols.get(isbn, []) if isbn else []
            by_number = next((r[0] for r in db.execute("SELECT id FROM volume WHERE release_line_id=? AND number=?",
                                                       (line, str(num)))), None)
            target, kind = CI.volume_successor(tid in retired_line, line, in_market,
                                               [v for v in in_market if line_of[v] == line], by_number)
            put(vtid, target, "volume", "retired" if kind == "retired" else "correction")
    db.commit()
    return moved, orphans


# ---- report ------------------------------------------------------------------------------

def review_file(lines, idx, path):
    rows = [ln for ln in lines if ln["role"] == "review"]
    rows.sort(key=lambda ln: (ln["tier"], -len(ln["vols"]), ln["key"]))
    with open(path, "w", encoding="utf8") as f:
        f.write("tier\tvia\tdnb_key\trl_id\tname\tpublisher\tmedium\tvolumes\tcandidates\t"
                "original_titles\tauthors\tdnb_url\n")
        for ln in rows:
            cands = "; ".join("%s %s" % (w, idx.name.get(w, "?")) for w in ln["candidates"][:6])
            f.write("\t".join(str(x).replace("\t", " ") for x in (
                ln["tier"], ln["via"], ln["key"], ln["rl_id"], ln["name"], ln["publisher"] or "",
                ln["medium"], len(ln["vols"]), cands,
                " | ".join(ln["titles"][:4]), " | ".join(ln["authors"][:3]), url(ln["key"][4:]))) + "\n")
    return len(rows)



def offline_note(env=os.environ, last_request=None):
    """meta 'dnb:offline' for a build whose reachability probe found DNB down (DNB_UNREACHABLE=1 next to
    DNB_OFFLINE=1, .github/workflows/catalogue.yml): every result set was served from the cache, none
    refreshed. Not degraded -- the cache only ever holds complete sets, so this is the offline rebuild
    of a complete cache export/publish.sh accepts -- but said out loud, with the day of the last live
    DNB request (the .dnb-last-request stamp's mtime) so a reader knows how old the German data is.
    None when the probe reached DNB (or did not run)."""
    if env.get("DNB_UNREACHABLE") != "1":
        return None
    day = (datetime.datetime.fromtimestamp(last_request, datetime.timezone.utc).strftime("%Y-%m-%d")
           if last_request else None)
    return {"reason": "services.dnb.de unreachable from the runner (reachability probe): every DNB result set "
                      "served from the cache, none refreshed", "last_dnb_request": day}

def run(dbpath, carry=None):
    db = sqlite3.connect(dbpath, timeout=60)
    print("  enumerating (cached; live requests are logged to build/dnb-netlog.tsv)", flush=True)
    recs, parents, tally = E.enumerate_all(verbose=False)
    if tally.get("children_uncached"):
        print("  WARNING DNB channel 4: %d children batch(es) not in the cache and not fetched (offline): the volumes "
              "only they hold are absent from this build" % tally["children_uncached"], flush=True)
    print("  channel 5: %d of %d e-books bridged to a print volume no DNB record holds (%d print records held, %d "
          "named by 776 $w, %d past a stray $w, %d ambiguous)"
          % (tally.get("bridged", 0), tally.get("bridge_ebooks", 0), tally.get("bridge_print_held", 0),
             tally.get("bridge_print_w", 0), tally.get("bridge_stray_w", 0), tally.get("bridge_ambiguous", 0)),
          flush=True)
    # carried-ISBN recovery (dnb_enumerate.recover_carried): a published German volume the channels no
    # longer return is fetched by ISBN once; its set record too, when it is new
    c_isbns = carried_isbns(carry)
    set_carried_months(carry)
    recovered, rtally = E.recover_carried(recs, {i for s_ in c_isbns.values() for i in s_}, verbose=True)
    if recovered:
        recs.update(recovered)
        want = {p for r in recovered.values() if not M.is_parent(r) for p in M.parent_idns(r)} - set(recs) - set(parents)
        if want:
            parents.update(E.fetch_parents(recs, want, verbose=False))
    tally.update(rtally)
    gaps = {k: v for k, v in tally.items() if k.endswith("_slice_gap") and v}
    degraded = tally.get("degraded")
    if gaps and not degraded:
        raise SystemExit("DNB enumeration incomplete -- year slices miss records: %s" % gaps)
    # A degraded refresh (DNB failed; every affected slice kept its previous COMPLETE page set)
    # is built and gated like any other, and recorded: meta 'dnb:degraded' reaches the artifact
    # as meta.dnb_degraded, and export/publish.sh refuses to publish it.
    db.execute("DELETE FROM meta WHERE key='dnb:degraded'")
    if degraded:
        db.execute("INSERT INTO meta(key,value) VALUES('dnb:degraded',?)", (json.dumps(
            {"reason": degraded, "kept_previous": tally.get("degraded_queries", []), "gaps": gaps}),))
        print("  WARNING DNB refresh degraded (%s): %d result set(s) kept their previous complete page "
              "set; gaps %s -- this build will not publish" % (degraded, len(tally.get("degraded_queries", [])), gaps),
              flush=True)
    # An unreachable DNB (the CI probe sets DNB_UNREACHABLE=1 with DNB_OFFLINE=1) is not a failed refresh:
    # nothing was asked, every set is the cache's complete copy -- an offline build of a complete cache,
    # which publish.sh accepts. Recorded as meta 'dnb:offline' (artifact meta.dnb_offline) so the manifest
    # says the German data was not refreshed, and from when it dates.
    db.execute("DELETE FROM meta WHERE key='dnb:offline'")
    note = offline_note(last_request=os.path.getmtime(S.STAMP) if os.path.exists(S.STAMP) else None)
    if note:
        db.execute("INSERT INTO meta(key,value) VALUES('dnb:offline',?)", (json.dumps(note),))
        print("  DNB OFFLINE (unreachable from this runner): every result set served from the cache, none "
              "refreshed; last live DNB request %s -- an offline build of the complete cache, publishable"
              % (note["last_dnb_request"] or "unknown"), flush=True)
    db.commit()
    # a rerun on a populated catalogue first takes back what the last run wrote, so the
    # Wikipedia side and the linker's index are read exactly as the first run read them
    db.executescript(STAGING_DDL)
    unload(db.cursor())
    db.commit()
    idx = L.Index(db)
    W, w_isbn = wiki_lines(db)
    lines, stats, lost = build(recs, parents, idx, W, w_isbn, carried_lines(carry),
                               link_work=CORR.load_link_work(), carried_isbns=c_isbns,
                               carried_names=carried_names(carry), link_medium=CORR.load_link_medium())
    print(kept_months_note(), flush=True)
    if stats["adopted"]:
        print("  continuity: %d line(s) keep their published id under a new key: %s"
              % (stats["adopted"], ["%s <- %s" % (t, k) for t, k in stats["adopted_ids"][:6]]), flush=True)
    if stats["edition_named"]:
        print("  new edition lines named with their edition: %s" % stats["edition_named"][:6], flush=True)
    if idx.wikidata_partial:
        print("  ::warning::Wikidata left %d title(s) or person(s) unanswered in stage 3d2: no Wikidata name is read "
              "this build, the second authority places nothing new (published lines keep shipping)"
              % idx.wikidata_partial, flush=True)
    if stats["wikidata_held"]:
        print("  Wikidata-placed sets held for review (a name the work already has, or a medium it has no line of): %s"
              % stats["wikidata_held"][:12], flush=True)
    fates = load(db, lines, lost, W, w_isbn)
    moved, orphans = redirects(db, carry, keep=CORR.load_line_volume_ids() | CORR.load_join_volume_ids(db))
    os.makedirs(BUILD, exist_ok=True)
    n_review = review_file(lines, idx, os.path.join(BUILD, "dnb-review.tsv"))

    roles = collections.Counter(ln["role"] for ln in lines)
    tiers = collections.Counter(ln["tier"] for ln in lines)
    exp_tiers = collections.Counter(ln["tier"] for ln in lines if ln["role"] == "linked")
    gt = [ln for ln in lines if ln["truth_work"]]
    gt_linked = [ln for ln in gt if ln["tier"] in ("high", "medium")]
    gt_wrong = [ln for ln in gt_linked if ln["link_work"] != ln["truth_work"]]
    stats.update(tally=tally, roles=dict(roles), tiers=dict(tiers), exported_tiers=dict(exp_tiers),
                 volume_fates=dict(fates), review_lines=n_review, redirects=moved,
                 orphaned_ids=orphans,
                 ground_truth={"lines": len(gt), "linked": len(gt_linked), "wrong": len(gt_wrong),
                               "wrong_lines": [ln["name"] for ln in gt_wrong]})
    db.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('dnb:stats',?)", (json.dumps(stats),))
    db.commit()
    with open(os.path.join(BUILD, "dnb-report.json"), "w", encoding="utf8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=1)

    print("  records %s (+%d parents fetched), kept %d -> %d volumes (%d twin records merged, "
          "%d box-set ISBNs)" % (format(len(recs), ","), tally.get("parents_fetched", 0),
                                 stats["kept_records"], stats["volume_groups"],
                                 stats["twin_records_merged"], stats["boxset_isbns"]))
    print("  dropped: %s" % ", ".join("%s %d" % kv for kv in stats["dropped"].items()))
    print("  lines %d: %s" % (len(lines), ", ".join("%s %d" % kv for kv in sorted(roles.items()))))
    print("  linker tiers (all lines): %s" % ", ".join("%s %d" % kv for kv in sorted(tiers.items())))
    print("  volume fates: %s" % ", ".join("%s %d" % kv for kv in sorted(fates.items())))
    print("  ground truth (Wikipedia lines, no ISBNs used): %d lines, %d linked, %d wrong %s" % (
        len(gt), len(gt_linked), len(gt_wrong), [ln["name"] for ln in gt_wrong]))
    print("  review file: %d lines -> build/dnb-review.tsv" % n_review)
    print("  id redirects from the carried artifact: %d%s" % (
        moved, ("; NO SUCCESSOR for %d: %s" % (len(orphans), orphans[:5])) if orphans else ""))
    print("  live DNB requests this run: %d" % S.live_requests[0])
    return stats


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else os.path.join(BUILD, "opentome.db"),
        sys.argv[2] if len(sys.argv) > 2 else None)
