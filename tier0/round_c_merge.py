"""Round C merges (spec §3.2): stage 4c2, after 4c, before 7b.

    python3 tier0/round_c_merge.py build/opentome.db [carry-artifact]

A continuation tail ("Black Butler (Tomes 31 à aujourd'hui)", kind T) or a duplicate section line
("X (Mangas)" beside "X", kind W2) of the work's own line folds into it with carried_ids.merge_line
when its volumes say so (verdict: extend / duplicate; anything else is kept and listed). Meta
`roundc:merged` records [cand, target, kind, verdict, moved, dropped, source, reason?] for every merge
and every kept candidate (source 'rule' or 'carry'; reason only on kept / carry-conflict rows: 'verdict',
'gap', 'arc', 'not-own-line', or 'verdict:<v>' / 'gap' / 'arc' for a carry-conflict); `roundc:names`
maps each candidate to its pipeline name. extend needs contiguity (the candidate starts at the target's
last number + 1); a candidate wholly above the target with a gap is kept ('gap'). The export writes
the applied ones as artifact meta `round_c_merges` ([cand, target, verdict, kind, name]), and the next
build re-applies those by id (source 'carry') when both ids exist -- a rename can stop the rule
matching, the decision stays. No redirect rows here: 7b redirects every retired line and volume.
"""
import json, os, re, sqlite3, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from release_lines import _OPEN_END, _ROUND_A
from carried_ids import merge_line, _table

_W2 = "^(?:" + _ROUND_A + ")$"
# the corrections round (2026-11-23): a pagination chunk, "= Volumes 1 à 10 =", "Tomes 21 à 30", "Volumes 11-20"
_CHUNK = re.compile(r"^=?\s*(?:tomes?|volumes?)\s*(\d+)\s*(?:à|a|to|-|–)\s*(\d+)\s*=?$", re.I)
D_MIN_SHARED = 3        # shared numbers carrying the same ISBN before two lines are one edition


# a French part article's qualifier: "Liste des chapitres de X (1re partie)", "(2e partie)", "(3ème partie)",
# "(partie 4)" -- one edition cut into articles (the duplicate-works round, 2026-12-06)
_PARTIE = re.compile(r"^(?:(\d+)\s*(?:re|er|e|ème|eme)\s+partie|partie\s+(\d+))$", re.I)


def partie_number(q):
    """N of a French part qualifier ("2e partie" -> 2), None for anything else."""
    m = _PARTIE.match((q or "").strip())
    return int(m.group(1) or m.group(2)) if m else None


def _is_part(name):
    """True for a line named "<base> (<N>e partie)"."""
    m = re.search(r"\(([^()]*)\)\s*$", name or "")
    return bool(m) and partie_number(m.group(1)) is not None


def chunk_range(q):
    """(first, last) of a pagination-chunk qualifier, None for anything else (an open end is kind T's). A part
    qualifier gives (N, N): it orders the parts; contiguity is read from the volumes."""
    m = _CHUNK.match((q or "").strip())
    if m:
        return int(m.group(1)), int(m.group(2))
    n = partie_number(q)
    return (n, n) if n is not None else None


def _num(n):
    try:
        return int(n)
    except (TypeError, ValueError):
        return str(n)


def _norm(vols):
    return {_num(n): isbn for n, isbn in vols.items()}


def verdict(cand_vols, target_vols):
    """'extend' | 'duplicate' | 'kept' for a candidate line against its target line."""
    return verdict_why(cand_vols, target_vols)[0]


def near_duplicate(cand_vols, target_vols, slack=1):
    """The corrections round's P / D test: every candidate number is in the target, at least D_MIN_SHARED shared
    numbers carry the same ISBN, and at most `slack` shared numbers carry different ones (one article's typo:
    Ace of Diamond vol 11 holds a Shueisha ISBN on a Kodansha series). A number one side has no ISBN for is
    neither for nor against."""
    c, t = _norm(cand_vols), _norm(target_vols)
    if not c or any(n not in t for n in c):
        return False
    same = sum(1 for n in c if c[n] and t[n] and c[n] == t[n])
    differ = sum(1 for n in c if c[n] and t[n] and c[n] != t[n])
    return same >= D_MIN_SHARED and differ <= slack


def verdict_why(cand_vols, target_vols):
    """(verdict, reason): reason None when it merges; 'gap' when the candidate's numbers all lie above
    the target's but do not continue them (Gamaran 1-22 and a "(Tomes 31 à aujourd'hui)" tail that
    continues the sequel); 'verdict' for any other kept. extend needs contiguity: the candidate's
    first number is the target's last + 1."""
    if not cand_vols:
        return "kept", "verdict"
    c, t = _norm(cand_vols), _norm(target_vols)
    common = set(c) & set(t)
    if not common and t:
        cn, tn = list(c), list(t)
        if all(isinstance(x, int) for x in cn + tn) and min(cn) > max(tn):
            return ("extend", None) if min(cn) == max(tn) + 1 else ("kept", "gap")
    if not common:
        return "kept", "verdict"
    if all(n in t and (c[n] is None or c[n] == t[n]) for n in c):
        return "duplicate", None
    return "kept", "verdict"


def candidates(lines):
    """[(cand_id, target_id, kind)] sorted; kind 'T' (open-end tail) or 'W2' (round-A word). Only the
    mergeable ones: candidates_all() without the held (reason) rows."""
    return [(c, t, k) for c, t, k, why in candidates_all(lines) if why is None]


def candidates_all(lines):
    """[(cand_id, target_id, kind, reason)] sorted: every line named "<a sibling line's name> (<qualifier>)" in
    the same work, market and medium -- kind T (open-end tail), W2 (round-A word) or, since the corrections
    round, P (any other qualifier: a French section name on the Japanese market, "Hajime no Ippo (Saison 1 :
    …)", "City Hunter (Première édition)"; P merges a duplicate only, never an extend). reason None =
    mergeable; 'arc' = an arc was split out of the candidate's rows; 'not-own-line' = the target is not
    named after the work (spec §3.2: both are kept, and listed)."""
    by_name = {}
    for l in lines:
        by_name.setdefault((l["work_id"], l["market"], l["medium"], l["name"]), l["id"])
    out = []
    for l in lines:
        name = l["name"]
        if not name.endswith(")") or " (" not in name:
            continue
        target, q = name[:-1].rsplit(" (", 1)
        if re.match(_OPEN_END, q, re.I) or partie_number(q) is not None:
            kind = "T"                  # an open end, or a later part continuing its base line
        elif re.match(_W2, q, re.I):
            kind = "W2"
        else:
            kind = "P"
        tid = by_name.get((l["work_id"], l["market"], l["medium"], target))
        if tid is None or tid == l["id"]:
            continue
        own = target == l["work_title"] or (kind == "P" and l.get("parent") == tid)   # P: the line it hangs under
        why = "arc" if l.get("arc_split") else "not-own-line" if not own else None
        out.append((l["id"], tid, kind, why))
    return sorted(out)


# ---- stage 4c2 ------------------------------------------------------------------------------------

def _vnum(n):
    """The catalogue's number as verdict() wants it: an int when all digits, else the string as is
    (never a float -- int() of 11.5 would be 11)."""
    return int(n) if str(n).isdigit() else n


def _vols(c, rid):
    return {_vnum(n): i for n, i in c.execute("SELECT number, isbn13 FROM volume WHERE release_line_id=?", (rid,))}


def _qualified(name):
    return name.endswith(")") and " (" in name


def duplicate_pairs(lines, vols_of):
    """Kind D (the corrections round): [(cand, target)] for two lines of one work, market and medium whose
    shared numbers carry the same ISBN on at least D_MIN_SHARED of them and differ on none (the same books
    under two names: "Sword Art Online (Arc 1)" / "Sword Art Online: Progressive"). The survivor is the work's
    own line, else the one without a "( … )" qualifier, else the one the English article named, else the
    smaller id; the other is the candidate and its extra numbers move over."""
    by_key = {}
    for l in lines:
        by_key.setdefault((l["work_id"], l["market"], l["medium"]), []).append(l)
    out = []
    for group in by_key.values():
        for i, a in enumerate(group):
            for b in group[i + 1:]:
                va, vb = vols_of(a["id"]), vols_of(b["id"])
                shared = [n for n in va if n in vb and va[n] and vb[n]]
                if len(shared) < D_MIN_SHARED or sum(1 for n in shared if va[n] != vb[n]) > 1:
                    continue
                rank = lambda l: (l["name"] != l["work_title"], _qualified(l["name"]), l.get("via", "") != "en", l["id"])
                keep, cand = sorted((a, b), key=rank)
                out.append((cand["id"], keep["id"]))
    return sorted(out)


def chunk_chains(lines):
    """Kind C (the corrections round): [(cand, target)] -- pagination chunks "<base> (= Volumes 1 à 10 =)",
    "<base> (Tomes 11 à 20)" of one work, market and medium with no line named <base> fold into the lowest
    chunk, in range order (each must extend the running line; a gap keeps it)."""
    by_key, names = {}, {}
    for l in lines:
        names[(l["work_id"], l["market"], l["medium"], l["name"])] = l["id"]
    for l in lines:
        if not _qualified(l["name"]):
            continue
        base, q = l["name"][:-1].rsplit(" (", 1)
        rng = chunk_range(q)
        if rng is None or (l["work_id"], l["market"], l["medium"], base) in names:
            continue
        by_key.setdefault((l["work_id"], l["market"], l["medium"], base), []).append((rng, l["id"]))
    out = []
    for chunks in by_key.values():
        if len(chunks) < 2:
            continue
        chunks.sort()
        first = chunks[0][1]
        out += [(rng, cid, first) for rng, cid in chunks[1:]]
    # range order within a target (each chunk must extend the running line, so 11-20 before 21-30), targets
    # in id order -- sorting by candidate id put the French Aoashi's 21-30 before its 11-20 and kept it as a gap
    return [(cid, first) for _, cid, first in sorted(out, key=lambda t: (t[2], t[0]))]


def article_lang(title, work_titles=()):
    """The wiki an article title belongs to, for the D survivor rule: 'List of …' / 'Liste de(s) …' by shape, else
    the language of the work's own title it equals (tier0/main_titles' work_title rows), else ''."""
    t = (title or "").strip()
    if not t:
        return ""
    if t.startswith("List of "):
        return "en"
    if t.startswith("Liste de") or t.startswith("Liste d'"):
        return "fr"
    for lang, wt in work_titles:
        if wt and wt.strip().casefold() == t.casefold():
            return lang
    return ""


def _lines(c):
    """The catalogue's lines as candidates() reads them. work_title: the work's primary_title (the
    export's wtitle); name: the first line_name claim by rowid (merge_line's read), else the work
    title (the export's `lname or wtitle`); arc_split: another line has this one as parent_id --
    schema/load.py writes a record's arc_of there, i.e. an arc was split out of this line's rows."""
    titles = {}
    if _table(c, "work_title"):
        for wid, lang, t in c.execute("SELECT work_id, language, title FROM work_title"):
            titles.setdefault(wid, []).append((lang, t))
    return [{"id": rid, "work_id": wid, "market": market, "medium": medium, "work_title": wtitle,
             "name": name or wtitle, "arc_split": bool(arc), "via": article_lang(article, titles.get(wid, ())),
             "parent": parent}
            for rid, wid, market, medium, wtitle, name, article, arc, parent in c.execute("""
        SELECT rl.id, rl.work_id, rl.market, rl.medium, w.primary_title,
               (SELECT value FROM claim WHERE entity='release_line' AND entity_id=rl.id
                  AND field='line_name' ORDER BY rowid LIMIT 1),
               (SELECT source_url FROM claim WHERE entity='release_line' AND entity_id=rl.id
                  AND field='line_name' ORDER BY rowid LIMIT 1),
               EXISTS (SELECT 1 FROM release_line a WHERE a.parent_id=rl.id AND a.id<>rl.id), rl.parent_id
        FROM release_line rl JOIN work w ON w.id=rl.work_id ORDER BY rl.id""")]


def read_carry(carry):
    """The carried artifact's meta round_c_merges: [(cand, target, verdict, kind or None)] -- an
    older 3-element row has no kind; a 5th element (the candidate's name) is ignored here -- [] when none."""
    if not carry or not os.path.exists(carry):
        return []
    A = sqlite3.connect(carry)
    try:
        row = A.execute("SELECT value FROM meta WHERE key='round_c_merges'").fetchone()
        return [(r[0], r[1], r[2], r[3] if len(r) > 3 else None) for r in json.loads(row[0])] if row else []
    except (sqlite3.OperationalError, TypeError, ValueError, IndexError):
        return []
    finally:
        A.close()


def read_carry_rehomed(carry):
    """The carried artifact's meta round_c_rehomed: [(line, work)] -- the lines kind X moved onto another
    work, [] when none."""
    if not carry or not os.path.exists(carry):
        return []
    A = sqlite3.connect(carry)
    try:
        row = A.execute("SELECT value FROM meta WHERE key='round_c_rehomed'").fetchone()
    except sqlite3.OperationalError:
        row = None
    finally:
        A.close()
    return [(r[0], r[1]) for r in json.loads(row[0])] if row else []


def cross_work_step(c, carried, carry_rehomed):
    """Kind X (tier0/cross_work.py; the duplicate-works round, 2026-12-06; the registry shape, 2026-12-07): an
    edition listed under two works.
    The rule plans on the rows as they come in, before the carry is applied, so a decision the carry already
    made still brings along what the article gained since. Then: the carry's merges by id (a title change
    can stop the rule matching; the decision stands when the data still allows it), the rule's merges, the
    carry's re-homes, the rule's re-homes (merge_line pins a merged line's other-market twins by name first).
    A carried merge the volumes refuse blocks its group: every line of a one-language work (a fragment is all
    or nothing), else the refused line's same-named twins. -> (roundc:merged records, roundc:rehomed rows
    [line, from work, to work, source], held [(id, reason)])."""
    import cross_work
    recs, rows, gone = [], [], set()
    line_of = lambda rid: c.execute("SELECT work_id, market, medium FROM release_line WHERE id=?", (rid,)).fetchone()
    work_exists = lambda w: c.execute("SELECT 1 FROM work WHERE id=?", (w,)).fetchone() is not None
    lines = _lines(c)
    titles, langs = {}, {}
    for wid, t in c.execute("SELECT id, primary_title FROM work"):
        titles[wid] = [t]
    if _table(c, "work_title"):
        for wid, lang, t in c.execute("SELECT work_id, language, title FROM work_title"):
            titles.setdefault(wid, []).append(t)
            langs.setdefault(wid, set()).add(lang)
    # a carried merge of another kind between two lines of one work replays by id at its own stage only while
    # both stay in that work: kind X never separates them (the 12-06 D merge of AoT "(Junior High-School)")
    pairs = []
    for cand, target, _, kind in carried:
        a, b = line_of(cand), line_of(target)
        if kind != "X" and a and b and a == b:
            pairs.append((cand, target))
    # the registry shape's witnesses: each work's Japanese (infobox) title, the Japanese registry's title and series
    # for the ISBNs two lines share (stage 4, tier1/enrich.py), and the months the articles themselves typed
    native = dict(c.execute("SELECT id, native_title FROM work WHERE TRIM(COALESCE(native_title, ''))<>''"))
    registry = {isbn: " ".join(json.loads(val)) for isbn, val in c.execute(
        """SELECT v.isbn13, k.value FROM claim k JOIN volume v ON v.id=k.entity_id
           WHERE k.entity='volume' AND k.field='registry_title' AND v.isbn13 IS NOT NULL""")}
    months = {}
    if registry:
        for rid, num, val in c.execute("""SELECT v.release_line_id, v.number, k.value FROM claim k JOIN volume v ON v.id=k.entity_id
                                          WHERE k.entity='volume' AND k.field='release_date'
                                            AND k.source IN ('wikipedia', 'publisher') AND LENGTH(k.value)>=7"""):
            months.setdefault(rid, {}).setdefault(_vnum(num), set()).add(val[:7])
    actions, held = cross_work.plan(lines, titles, langs, lambda rid: _vols(c, rid), pairs=pairs, native=native,
                                    registry=registry, raw_months=lambda rid: months.get(rid, {}))
    names = {l["id"]: (l["name"] or "").strip().casefold() for l in lines}
    one_language = lambda w: len(langs.get(w, ())) == 1
    dest, refused = {}, []          # from work -> {work its lines went to}; (work, name) of refused carried merges
    own = {l["id"] for l in lines if cross_work.norm_title(l["name"] or "") in
           {cross_work.norm_title(t) for t in titles.get(l["work_id"], ()) if t}}       # lines named like their work
    as_itself = set()               # works an own line of which merged into another work's line: one work, two ids

    def blocked(rid):
        w = line_of(rid)[0]
        return any(w == fw and (one_language(w) or names.get(rid) == fn) for fw, fn in refused)

    def merge(cand, target, source):
        dest.setdefault(line_of(cand)[0], set()).add(line_of(target)[0])
        if cand in own:
            as_itself.add(line_of(cand)[0])
        moved, dropped = merge_line(c, cand, target)
        gone.add(cand)
        recs.append([cand, target, "X", "duplicate", moved, dropped, source])

    def rehome(rid, work, source):
        frm = line_of(rid)[0]
        dest.setdefault(frm, set()).add(work)
        c.execute("UPDATE release_line SET work_id=? WHERE id=?", (work, rid))
        rows.append([rid, frm, work, source])

    for cand, target, _, kind in carried:
        if kind != "X" or cand in gone:
            continue
        a, b = line_of(cand), line_of(target)
        if not a or not b:
            continue
        if a[1:] != b[1:] or not cross_work.same_edition(_vols(c, cand), _vols(c, target)):
            recs.append([cand, target, "X", "carry-conflict", 0, 0, "carry", "verdict"])
            refused.append((a[0], names.get(cand)))
            continue
        merge(cand, target, "carry")
    for act in actions:
        if act[0] == "merge" and act[1] not in gone and act[2] not in gone and line_of(act[1]) and line_of(act[2]) \
                and not blocked(act[1]):
            merge(act[1], act[2], "rule")
    for rid, work, source in [(r, w, "carry") for r, w in carry_rehomed] + \
            [(a[1], a[2], "rule") for a in actions if a[0] == "rehome"]:
        here = line_of(rid)
        if here and here[0] != work and work_exists(work) and not blocked(rid):
            rehome(rid, work, source)
    # a work this step emptied is gone (tier2/audit.py fails a work with no lines; stage 7b's work vote
    # redirects its id to the work now holding its volumes); fragments carry no chapters, ids or claims. A
    # one-language work whose lines all joined one work that its title names (a fragment) hands that work its
    # titles as alias titles: the English omnibus line keeps "Gambling Apocalypse: Kaiji" as an alias. One whose
    # OWN line merged into that work's line was the same work under a second id (the registry shape: "Félin pour
    # l'autre !" and "Cat + Crazy", 2026-12-07): its titles are that work's, of the kind they were -- the French
    # main line is named by the work's official French title -- and so is what its article knew and the other did
    # not, source and licence as they were ("Père et Fils" named the author, "Chichi Kogusa" did not; a field both
    # give stays the survivor's). A bibliography's lines are sections, so an author's name never becomes a title of
    # the series its lines joined; and a part ("... (1re partie)") whose renamed article no longer names the work is
    # still a part when the carry replays its merge, never a second id of the work.
    left = {w for (w,) in c.execute("SELECT DISTINCT work_id FROM release_line")}
    for w in sorted(set(dest) - left):
        to = dest[w]
        if len(to) == 1 and one_language(w):
            (t,) = to
            if cross_work.norm_title(titles[w][0]) in {cross_work.norm_title(x) for x in titles.get(t, ())}:
                for lang, title in c.execute("SELECT language, title FROM work_title WHERE work_id=?", (w,)).fetchall():
                    c.execute("INSERT OR IGNORE INTO work_title(work_id, language, title, kind) VALUES(?,?,?,'alias')",
                              (t, lang, cross_work.base_title(title)))
            elif w in as_itself and cross_work.base_title(titles[w][0]) == titles[w][0]:
                c.execute("""INSERT OR IGNORE INTO work_title(work_id, language, title, kind)
                             SELECT ?, language, title, kind FROM work_title WHERE work_id=?""", (t, w))
                fields = lambda wid: {f for (f,) in c.execute(
                    "SELECT DISTINCT field FROM claim WHERE entity='work' AND entity_id=?", (wid,))}
                c.executemany("UPDATE claim SET entity_id=? WHERE entity='work' AND entity_id=? AND field=?",
                              [(t, w, f) for f in sorted(fields(w) - fields(t))])
        for t, col in (("claim", "entity_id"), ("override", "entity_id"), ("external_id", "entity_id")):
            if _table(c, t):
                c.execute("DELETE FROM %s WHERE entity='work' AND %s=?" % (t, col), (w,))
        for t, where in (("work_title", "work_id=?"), ("chapter", "work_id=?"),
                         ("work_relation", "from_work_id=? OR to_work_id=?")):
            if _table(c, t):
                c.execute("DELETE FROM %s WHERE %s" % (t, where), (w,) * where.count("?"))
        c.execute("DELETE FROM work WHERE id=?", (w,))
    return recs, rows, held


NAME_KINDS = ("X", "T", "W2")       # stage 4c2: before resolve, on the raw rows (names decide); X first
RESOLVED_KINDS = ("P", "D", "C")    # stage 6c: after resolve wrote the rows (ISBNs decide)


def run(db_path, carry_path=None, kinds=NAME_KINDS + RESOLVED_KINDS):
    """Stage 4c2. -> the meta list [[cand, target, kind, verdict, moved, dropped, source(, reason)]]:
    source 'rule' or 'carry'; verdict extend / duplicate (merged), kept, or carry-conflict (a carried
    merge this build's data refuses); reason for kept / carry-conflict."""
    db = sqlite3.connect(db_path, timeout=60)
    c = db.cursor()
    exists = lambda rid: c.execute("SELECT 1 FROM release_line WHERE id=?", (rid,)).fetchone() is not None
    # verdict() compares numbers by value after _vnum ("01" == "1") while merge_line compares the raw
    # strings: this assumes the catalogue's volume numbers are canonical (no zero padding) -- counted
    padded = sorted({l for l, n in c.execute("SELECT release_line_id, number FROM volume")
                     if re.match(r"0\d", str(n))})
    carried = read_carry(carry_path)
    name_before = {l["id"]: l["name"] for l in _lines(c)}      # a merged-away line's name, for the report
    x_recs, x_rows, x_held = cross_work_step(c, carried, read_carry_rehomed(carry_path)) if "X" in kinds else ([], [], [])
    lines = _lines(c)
    name_of = dict(name_before, **{l["id"]: l["name"] for l in lines})
    arc = {l["id"] for l in lines if l["arc_split"]}
    # A carried decision stands: kind D must not reverse a merge the carry made. A name the build now writes
    # otherwise can turn the ranking (2026-12-01: the heading-cleaner fix restored the ")" the trim had cut from
    # "<w> (4-koma", which then read qualified, so the rule alone would keep the "<w> 4koma" the carry merged away).
    # `undo`: a carried target -> the candidates the carry merged into it; `into`: a carried candidate -> its target
    key = lambda rid: c.execute("SELECT work_id, market, medium FROM release_line WHERE id=?", (rid,)).fetchone()
    undo, into = {}, {}
    for cand, target, _, _ in carried:
        undo.setdefault(target, set()).add(cand)
        into[cand] = target
    prior = c.execute("SELECT value FROM meta WHERE key='roundc:merged'").fetchone()
    done = json.loads(prior[0]) if prior and kinds != NAME_KINDS + RESOLVED_KINDS and "T" not in kinds else []
    done += x_recs
    merged = {d[0] for d in done if d[3] in ("extend", "duplicate")}
    kind_of = {}
    for cand, target, kind, why in candidates_all(lines):
        if kind not in kinds:
            continue
        kind_of[(cand, target)] = kind
        if cand in merged or not exists(cand) or not exists(target):
            continue
        if why:
            if kind != "P":                 # a kept P line is an ordinary sub-line: not a record
                done.append([cand, target, kind, "kept", 0, 0, "rule", why])
            continue
        # volumes read now, not up front: an earlier merge into the same target changed them
        v, why = verdict_why(_vols(c, cand), _vols(c, target))
        if kind == "P":
            # P folds a duplicate only (a plain qualifier may name a sequel), with one differing ISBN allowed
            v, why = ("duplicate", None) if near_duplicate(_vols(c, cand), _vols(c, target)) else ("kept", "extend" if v == "extend" else "verdict")
        if kind == "T" and v == "duplicate" and _is_part(name_of.get(cand)):
            v, why = "kept", "verdict"      # a "(2e partie)" continues its base line, never repeats it (spec (d))
        if v in ("extend", "duplicate"):
            moved, dropped = merge_line(c, cand, target)
            merged.add(cand)
            done.append([cand, target, kind, v, moved, dropped, "rule"])
        elif kind != "P":
            done.append([cand, target, kind, v, 0, 0, "rule", why])
    # kind D: the same books under two names (read after the P merges; volumes live)
    live = lambda rid: _vols(c, rid) if exists(rid) else {}
    for cand, target in (duplicate_pairs([l for l in lines if l["id"] not in merged], live) if "D" in kinds else []):
        # (never folding a line an arc was split out of: the carry replay's 'arc' refusal)
        if target in undo.get(cand, ()) and target not in arc:     # the carry merged `target` into `cand`: it stands
            cand, target = target, cand
        if (into.get(cand, target) not in (target, cand) and exists(into[cand]) and into[cand] not in merged
                and key(into[cand]) == key(cand) and near_duplicate(_vols(c, cand), _vols(c, into[cand]))):
            target = into[cand]                  # straight into the target the carry merged it into
        if cand in merged or target in merged or not exists(cand) or not exists(target):
            continue
        kind_of[(cand, target)] = "D"
        moved, dropped = merge_line(c, cand, target)
        merged.add(cand)
        done.append([cand, target, "D", "duplicate", moved, dropped, "rule"])
    # kind C: pagination chunks with no own line fold into the lowest chunk, in range order
    for cand, target in (chunk_chains([l for l in lines if l["id"] not in merged]) if "C" in kinds else []):
        if cand in merged or target in merged or not exists(cand) or not exists(target):
            continue
        kind_of[(cand, target)] = "C"
        v, why = verdict_why(_vols(c, cand), _vols(c, target))
        if v == "extend":
            moved, dropped = merge_line(c, cand, target)
            merged.add(cand)
            done.append([cand, target, "C", v, moved, dropped, "rule"])
        else:
            done.append([cand, target, "C", "kept", 0, 0, "rule", why])
    for cand, target, cv, ckind in carried:
        if ckind == "X":
            continue                                # applied by cross_work_step (it spans two works)
        # an earlier build's decision, by id: both ids are here (the ids hash work, medium, market and
        # name, so they are still the same pair) and the rule has not merged it this run. The own-line
        # test is waived (the work's title may have changed); this build's data must still allow it:
        # no arc split out of the candidate, and the verdict on today's volumes merges.
        if cand in merged or cand == target or not exists(cand) or not exists(target) or key(cand) != key(target):
            continue
        kind = kind_of.get((cand, target)) or ckind
        if (kind or "T") not in kinds:              # the other stage re-applies the other kinds
            continue
        done = [d for d in done if d[0] != cand]           # this record replaces the rule's row
        if cand in arc:
            done.append([cand, target, kind, "carry-conflict", 0, 0, "carry", "arc"])
            continue
        v, why = verdict_why(_vols(c, cand), _vols(c, target))
        if kind in ("P", "D") and near_duplicate(_vols(c, cand), _vols(c, target)):
            v, why = "duplicate", None
        if kind == "T" and v == "duplicate" and _is_part(name_of.get(cand)):
            v = "kept"
        if v not in ("extend", "duplicate"):
            done.append([cand, target, kind, "carry-conflict", 0, 0, "carry", "gap" if why == "gap" else "verdict:" + v])
            continue
        moved, dropped = merge_line(c, cand, target)
        merged.add(cand)
        done.append([cand, target, kind, v, moved, dropped, "carry"])
    c.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('roundc:merged',?)", (json.dumps(done),))
    if "X" in kinds:
        c.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('roundc:rehomed',?)", (json.dumps(x_rows),))
    # each candidate's pipeline name (read before any merge): the export's report and its
    # round_c_merges rows name a merged-away line by it
    prior_names = c.execute("SELECT value FROM meta WHERE key='roundc:names'").fetchone()
    names = json.loads(prior_names[0]) if prior_names and "T" not in kinds else {}
    names.update({d[0]: name_of[d[0]] for d in done if d[0] in name_of})
    c.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('roundc:names',?)", (json.dumps(names, sort_keys=True),))
    db.commit()
    db.close()
    n = lambda f: sum(1 for d in done if f(d))
    print("round C merge: %d extend, %d duplicate, %d kept, %d re-applied" % (
        n(lambda d: d[6] == "rule" and d[3] == "extend"), n(lambda d: d[6] == "rule" and d[3] == "duplicate"),
        n(lambda d: d[3] == "kept"), n(lambda d: d[6] == "carry" and d[3] in ("extend", "duplicate"))))
    if "X" in kinds:
        print("  kind X (an edition under two works): %d merged, %d lines re-homed, %d held%s" % (
            sum(1 for d in x_recs if d[3] == "duplicate"), len(x_rows), len(x_held),
            (": " + ", ".join("%s %s" % h for h in x_held[:10])) if x_held else ""))
    conflicts = [d for d in done if d[3] == "carry-conflict"]
    if conflicts:
        print("  carried merges this build refuses (carry-conflict): %d: %s" % (
            len(conflicts), [(d[0], d[1], d[7]) for d in conflicts[:10]]))
    if padded:
        print("  WARNING: %d line(s) with zero-padded volume numbers (verdict assumes canonical numbers): %s"
              % (len(padded), padded[:10]))
    return done


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        raise SystemExit(__doc__)
    kinds = RESOLVED_KINDS if "--resolved" in sys.argv else NAME_KINDS if "--names" in sys.argv else NAME_KINDS + RESOLVED_KINDS
    run(args[0], args[1] if len(args) > 1 and args[1] else None, kinds)
