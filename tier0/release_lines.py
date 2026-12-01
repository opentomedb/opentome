"""Split a flattened Wikipedia volume article into distinct release lines.

Franchise articles stack every sub-series into one list, so "v2" means
different works in different rows. Cross-verification caught this: SAO "v6"
was actually *Progressive 3 (light novel)*.

The fix needs NO external source. Section headings already identify the
lines exactly, and the hierarchy carries the medium:

    Light novels > Volumes                              -> light_novel, main line
    Manga > Main arcs > Truth of Zero                   -> manga, "Truth of Zero"
    Volumes > Sword Art Online: Unital Ring             -> manga, "Unital Ring"

Independently corroborated: Google Books returned "Unital Ring, Vol. 2
(manga)" and "Chapter 4: the Sanctuary and the Witch of Greed" for the same
ISBNs -- matching these headings. Google Books is disqualified as a stored
source (ToS forbids database-building); headings give the same answer free.
"""
import collections, re

HEADING_RE = re.compile(r"^(={2,5})\s*(.+?)\s*\1\s*$", re.M)

# ordered: first match wins, so "light novel" beats bare "novel"
MEDIUM_HINTS = [
    ("light_novel", r"light\s*novel|\bln\b"),
    ("manhwa",      r"manhwa|webtoon"),
    ("manhua",      r"manhua"),
    ("manga",       r"manga|4-?koma|comic"),
    ("novel",       r"\bnovels?\b"),
    ("artbook",     r"art\s*book|databook|guide\s*book"),
]

# Headings that NAME a medium in words MEDIUM_HINTS lacks (heading cleanup A, 2026-09-29, spec §3.1
# class 2). Each matches ONE WHOLE heading of the path, never a substring and never the article
# title: r"\broman\b" over the title would make "Cestvs: The Roman Fighter" a novel, and an arc
# heading "Le Roman de Chiyo" is not a novel section. Read after MEDIUM_HINTS, before the title.
# "Roman illustré" is French Wikipedia's [[Light novel|Roman illustré]] (_clean_heading keeps the
# label): light_novel, or its volumes would copy the JP light-novel line as a 'novel' line.
HEADING_MEDIUM_HINTS = [
    ("light_novel", re.compile(r"^roman illustr[ée]$", re.I)),
    ("manga", re.compile(r"^bande dessin[ée]e$", re.I)),
    ("novel", re.compile(r"^(?:romans?|roman web|liste des romans|novelizations?)$", re.I)),
]

# Round-A headings (heading cleanup A, 2026-09-29, spec §3.1 classes 1 and 2): words that name no
# line, or name only a medium. None of them was in GENERIC before the round ("media", "publications",
# "liste des tomes", "novel series" already were), so HELD below is exactly what the round changed.
_ROUND_A = (
    r"médias?|medias|parution|production|publication history|publication and conception|"
    r"books and publications|related media|works|personnages|synopsis|plot(?: summary)?|books?|"
    r"liste de volumes|listes des volumes|d[ée]tail des volumes|list of chapters|"
    r"chapter and volume list|manga volumes|"
    r"romans?|roman illustr[ée]|roman web|liste des romans|novelizations?|"
    r"liste des light novels?|liste des volumes du light novel|bande dessin[ée]e|mangas|web novels?")
# pagination with an open end: "Tomes 21 à aujourd'hui", "Volumes 11 to present"
_OPEN_END = r"^(?:tomes?|volumes?)\s*\d+\s*(?:à|a|to)\s*(?:aujourd['’]hui|today|present)$"

# leaf headings that name no line -- fall through to the work title
GENERIC = re.compile(
    r"^(volumes?|volume list|tomes?|chapitres?|chapters?|list|main|"
    r"main arcs?|side stories|spin-?offs?|other|others|media|publications?|"
    r"volumes? reli[\u00e9e]s?|tomes? reli[\u00e9e]s?|s[\u00e9e]rie principale|"
    r"liste des (?:volumes|tomes|chapitres)(?: et chapitres)?|list of volumes|"
    r"chapter list|volumes? listing|volumes? list|novel series|main series|"
    r"tank[\u014do]bon|production et supports|productions et supports|"
    r"production and release|other media|autres m[\u00e9e]dias|"
    r"(?:19|20)\d{2}(?:\s*[-\u2013]\s*(?:19|20)\d{2})?|"
    r"story arcs?|tomes? classiques?|arcs? narratifs?|"
    r"light novels?|manga|manhwa|manhua|novels?|webtoons?|"
    r"adaptations?|manga adaptations?|adaptations? en manga|"
    + _ROUND_A + r"|"
    r"releases?)$", re.I)

# Pagination headings chunk a long list for readability -- "Tomes 1 à 10",
# "Volumes 11-20", "Bände 1 bis 10". They are NOT release lines. Splitting on
# them shatters one line into arbitrary decades.
PAGINATION = re.compile(
    r"^(tomes?|volumes?|b[\u00e4a]nde?|chapters?|chapitres?|vols?\.?)\s*"
    r"\d+\s*(?:\u00e0|a|to|bis|[-\u2013\u2014])\s*\d+$|" + _OPEN_END, re.I)

# What the round made fall through. line_name(hold=True) names a line after these again -- the name the
# collision guard (hold_clashes) restores for every group whose fall-through is not a pure duplicate.
HELD = re.compile(r"^(?:" + _ROUND_A + r")$|" + _OPEN_END, re.I)


def _headings(w):
    return [(m.start(), len(m.group(1)), m.group(2).strip())
            for m in HEADING_RE.finditer(w)]


def _stack_at(heads, pos):
    stack = []
    for hpos, lvl, txt in heads:
        if hpos > pos:
            break
        stack = [x for x in stack if x[0] < lvl]
        stack.append((lvl, txt))
    return [t for _, t in stack]


def _clean_heading(t, key=False):
    """A heading's text. key=True: the form it was cleaned to before 2026-12-01, byte for byte -- the form a
    Wikipedia line's id is minted from (schema/load.py hashes the line name). The fix below corrected the TEXT
    of ~140 line names; docs/id-scheme.md Guarantee 2: a corrected fact never re-keys an id, so the id keeps
    hashing this form while the line is written with the corrected one (split(): rec["line_title"])."""
    t = re.sub(r"\[\[[^\]|]*\|([^\]]*)\]\]", r"\1", t)
    t = re.sub(r"\[\[([^\]]*)\]\]", r"\1", t)
    t = re.sub(r"<ref.*?</ref>", "", t, flags=re.S)
    t = re.sub(r"<ref[^>]*/>", "", t)
    # French ordinals {{1re|partie}} / {{2e}} render as text ("1re partie", "2e"): dropping them left
    # ": <arc>" and named two lines "<work> (: <arc>)" (2026-12-01). Before the lang templates, which may hold one
    if not key:
        t = re.sub(r"\{\{\s*(\d+|[IVX]+)(er|re|e|de|d|nd|ème)\s*(?:\|\s*([^|{}]*?)\s*)?\}\}",
                   lambda m: m.group(1) + m.group(2) + (" " + m.group(3) if m.group(3) else ""), t)
    # {{lang|en|Light novel}} / {{langue|ja-latn|Tankōbon}} / {{nihongo|X|...}}
    # -> the text. 59 line names shipped with raw template syntax before this.
    t = re.sub(r"\{\{\s*(?:lang|langue|lang-\w+|nihongo|transl)\s*\|(?:[^|{}]*\|)?([^|{}]*)[^{}]*\}\}",
               r"\1", t, flags=re.I)
    t = re.sub(r"\{\{[^{}]*\}\}", "", t)
    t = re.sub(r"<[^>]+>", "", t)
    t = t.replace("'''", "").replace("''", "")
    core = re.sub(r"\s+", " ", t).strip()
    t = core.strip(" ()")
    if key:
        return t
    # The trim of wrapping " ()" takes a title's own parentheses too ("<film> 3.0 (-120 min.)", "<release> (<label>
    # (<publisher>))", "(<series>) <arc>"): 140 shipped line names were unbalanced (2026-12-01). Give back what it
    # took and the title needs, never more: a "(" for a ")" with none before it, a ")" for each "(" left open.
    lead, trail = core[:len(core) - len(core.lstrip(" ()"))], core[len(core.rstrip(" ()")):]
    depth = low = 0
    for ch in t:
        depth += (ch == "(") - (ch == ")")
        low = min(low, depth)
    t = "(" * min(lead.count("("), -low) + t
    return t + ")" * min(trail.count(")"), max(0, t.count("(") - t.count(")")))


def detect_medium(path, article_title, default="manga", headings=True):
    """Medium from the heading path, else a whole heading that names one (HEADING_MEDIUM_HINTS,
    deepest first), else the article title, else default. headings=False skips HEADING_MEDIUM_HINTS:
    the pre-round rule, the medium a group the collision guard holds keeps."""
    joined = " > ".join(path)
    for medium, pat in MEDIUM_HINTS:
        if re.search(pat, joined, re.I):
            return medium
    for txt in (reversed(path) if headings else ()):
        for medium, pat in HEADING_MEDIUM_HINTS:
            if pat.match(txt.strip()):
                return medium
    for medium, pat in MEDIUM_HINTS:
        if re.search(pat, article_title or "", re.I):
            return medium
    return default


def _tokens(s):
    return {w for w in re.sub(r"[^\w\s]", " ", s.lower()).split() if len(w) > 3}


def line_name(path, work_title, hold=False, key=False):
    """Return (qualified, raw).

    `raw` is the deepest non-generic heading as written -- how readers refer
    to it ("Unital Ring"). `qualified` is unambiguous across works, which a
    catalogue needs: a bare "Second edition" or "Truth of Zero" means nothing
    without its parent work. hold=True names the line after a round-A heading
    (HELD) as before the round: the name the collision guard restores.
    """
    raw = None
    for txt in reversed(path):
        c = _clean_heading(txt, key=key)       # key=True: split()'s key path, cleaned the pre-fix way twice as before
        if c and ((not GENERIC.match(c) and not PAGINATION.match(c)) or (hold and HELD.match(c))):
            raw = c
            break
    if not raw:
        return work_title, work_title
    # already names its own work? leave it alone. Substring, not token overlap:
    # "Truth of Zero" shares the token "zero" with "Re:Zero" but is NOT self-naming.
    norm = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())
    if norm(work_title) and norm(work_title) in norm(raw):
        return raw, raw
    return f"{work_title} ({raw})", raw


# A row title of the form "<stem> <n>" -- "Sword Art Online: Progressive: Barcarolle
# of Froth 1". The stem is everything before the trailing number.
TITLE_NUM = re.compile(r"^(.*?)[\s,:\-\u2013]*(?:vol(?:ume)?\.?|tome|band|livre|book|#)?\s*(\d{1,3})\s*$", re.I)


def _stem(title):
    m = TITLE_NUM.match(title or "")
    if not m or not m.group(1).strip():
        return None, None
    return m.group(1).strip(" :,-\u2013"), int(m.group(2))


def _norm(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def split_arcs(records, work_title):
    """Split follow-up arcs that Wikipedia numbers continuously inside ONE heading.

    The English *Sword Art Online: Progressive* table numbers its rows 1-14, but
    rows 8-14 are titled "Progressive: Barcarolle of Froth 1", "... 2",
    "Scherzo of Deep Night 1" ... -- separate series that Yen Press numbers
    from 1. Left alone, a consumer sees a 14-volume line, seven volumes it can
    never find, and a series that looks permanently unfinished.

    The signal is in the row TITLE, not the heading: a run of two or more
    consecutive rows whose title stem differs from the line's own stem and
    whose title numbering restarts at 1 is its own release line, numbered by
    its titles. A single odd row is left alone -- one row is not a run.
    """
    groups = {}
    for i, r in enumerate(records):
        # the PRE-round identity: a record that fell through a heading is grouped under the heading it
        # fell through, not the work's own line it was renamed to, so it never shares an arc-stem group
        # with the work's own records
        groups.setdefault((r.get("medium_held", r.get("medium")), r.get("line_held", r.get("line"))), []).append(i)
    out = [dict(r) for r in records]
    for (_, line), idxs in groups.items():
        idxs.sort(key=lambda i: records[i].get("_offset", i))
        stems = [_stem(records[i].get("title")) for i in idxs]
        base = next((s for s, n in stems if s), None)
        if not base:
            continue
        j = 0
        while j < len(idxs):
            s, n = stems[j]
            if s and _norm(s) != _norm(base) and n == 1 and not GENERIC.match(s):
                k = j + 1
                while (k < len(idxs) and stems[k][0] and _norm(stems[k][0]) == _norm(s)
                       and stems[k][1] == stems[k - 1][1] + 1):
                    k += 1
                if k - j >= 2:
                    # name it the way line_name() would: self-named if it carries
                    # the work title, else qualified; the arc alone is the raw name
                    raw = s
                    for prefix in (base, work_title):
                        if _norm(prefix) and _norm(raw).startswith(_norm(prefix)) and len(raw) > len(prefix):
                            raw = re.sub(r"^" + re.escape(prefix) + r"[\s:,\-\u2013]*", "", raw, flags=re.I).strip() or raw
                    # a stem that BEGINS with the work title is already a full name
                    # ("Sword Art Online: Progressive: Barcarolle of Froth"); one that
                    # merely contains it ("Part IX. 100% W.I.T.C.H.") is not
                    qualified = s if _norm(s).startswith(_norm(work_title)) else f"{work_title} ({s})"
                    for idx in idxs[j:k]:
                        rec = out[idx]
                        rec["line"], rec["line_raw"] = qualified, raw
                        rec["volume"] = str(_stem(rec.get("title"))[1])
                        rec["arc_of"] = line
                    j = k
                    continue
            j += 1
    return out


def split(wikitext_src, article_title, work_title, records):
    """Annotate parsed volume records with medium / line / heading path.

    Each record carries its own `_offset` from the parser, so attribution
    can never drift out of alignment -- pairing two parallel lists by index
    was a real bug that silently reassigned volumes between lines.
    """
    heads = _headings(wikitext_src)
    out = []
    for rec in records:
        pos = rec.get("_offset", 0)
        stack = _stack_at(heads, pos)
        # every decision reads the KEY form of the headings (_clean_heading(key=True)), as before 2026-12-01, so a
        # line's id never moves; `fixed` maps the chosen heading to its corrected text, the name it is written with
        path = [_clean_heading(t, key=True) for t in stack]
        # line_name cleans its path once more: the chosen raw heading is the key cleaning applied twice, its text the
        # corrected cleaning applied twice
        fixed = {k: f for k, f in ((_clean_heading(p, key=True), _clean_heading(_clean_heading(t)))
                                   for p, t in zip(path, stack)) if k != f}

        def titled(qualified, raw):
            if raw not in fixed:
                return qualified
            return fixed[raw] if qualified == raw else qualified[:len(qualified) - len(raw) - 1] + fixed[raw] + ")"
        rec = dict(rec)
        rec["line"], rec["line_raw"] = line_name(path, work_title, key=True)
        titles = {rec["line"]: titled(rec["line"], rec["line_raw"])}
        # the pre-round medium; HEADING_MEDIUM_HINTS only for a record that falls through (fix F1 ruling 2: a
        # medium heading above a named heading, "Roman illustré > Nouvelle", leaves that line as it was)
        rec["medium"] = detect_medium(path, article_title, headings=False)
        held = line_name(path, work_title, hold=True, key=True)
        if held[0] != rec["line"]:              # it fell through a round-A heading: hold_clashes may restore it
            rec["line_held"], rec["line_held_raw"] = held
            titles[held[0]] = titled(*held)
            rec["medium_held"] = rec["medium"]                  # and its pre-round medium
            rec["medium"] = detect_medium(path, article_title)
            rec["line_is_work"] = rec["line"] == work_title     # onto the work's own line (never main-changing)
        rec["line_path"] = path
        titles = {k: v for k, v in titles.items() if k != v}
        if titles:
            rec["line_title"] = titles          # key name -> written name (schema/load.py's line_name claim)
        out.append(rec)
    return split_arcs(out, work_title)


# ---- the collision guard (heading cleanup, 2026-09-29; review C1) ----------------------------------
# A record that falls through a round-A heading takes the work's own line name, so it shares the
# loader's natural key (schema/load.py: line id = work + medium + market + name, volume id = line + number)
# with that line. The loader keeps the FIRST volume row per key (INSERT OR IGNORE) and lets a later
# isbn13 claim replace the earlier one, so a fall-through onto a line that holds another edition under the
# same numbers mixes the two silently -- measured on the pre-round corpus: No Game No Life's light-novel
# list (tagged manga) onto the JP manga line, Red River's bunko ISBNs lost, Goblin Slayer's and Arifureta's
# spin-offs piled onto the main line; 86 of 90 such clashes were across two articles.

def _nk(*parts):
    """A loader key part-wise as schema/load.py:_id folds it (str, strip, lower): keys the loader merges compare equal."""
    return tuple(str(p).strip().lower() for p in parts)


def _vol_keys(wid, rec):
    """(loader volume key, isbn13) for each market of one record: (work, medium, market, line, number)."""
    for m in (rec.get("markets") or {}).values():
        if m.get("market"):
            yield (_nk(wid, rec.get("medium", "manga"), m["market"], rec.get("line"),
                       m.get("number", rec.get("volume"))), m.get("isbn13"))


def hold_clashes(batches, existing=()):
    """batches: [(work id, records)], one per article, records from split() then collapse_licensed().
    existing: (work id, medium, market, line name, number, isbn13) rows already in the catalogue.

    A round-A group -- one article's records that fell through the same heading (their `line_held`) --
    falls through ONLY as a pure duplicate (controller ruling F1, after the C3 build): every volume key
    of every market lands on a line that already exists -- another record outside any group (any
    article) or `existing` -- where that number is already held with the SAME ISBN and no other; a
    volume without an ISBN must land on a number that line already has. The target must be the work's
    own line (`line_is_work`: the export makes it main by name, so losing the duplicate never moves
    main); a class-2 group, whose old line leaves another medium's lines, only when that medium keeps a
    line named after the work or has no other line; and no arc may have been split out of the group's
    rows (its parent would move). So a fall-through never creates a line, changes which line is main or
    re-parents anything; every other group is held (continuations, medium splits and new main lines are
    round C). Released groups add no volume key, so the order of the groups does not matter.
    -> {(batch index, held line name): [volume keys that are not duplicates]}"""
    have = collections.defaultdict(set)                 # volume key -> {isbn13 or None}
    for wid, medium, market, line, number, isbn in existing:
        have[_nk(wid, medium, market, line, number)].add(isbn or None)
    lines = collections.defaultdict(set)                # (work, medium, market) -> line names (a group's: held)
    groups = collections.defaultdict(list)              # (batch, held name) -> [(key, isbn13, duplicable)]
    left = collections.defaultdict(set)                 # (batch, held name) -> (old line key) a class-2 group leaves
    for b, (wid, recs) in enumerate(batches):
        for r in recs:
            if r.get("line_held") and not r.get("arc_of"):
                g = (b, r["line_held"])
                groups[g] += [(k, i, r.get("line_is_work", False)) for k, i in _vol_keys(wid, r)]
                held_r = dict(r, line=r["line_held"], medium=r.get("medium_held", r.get("medium", "manga")))
                for (k, _), (hk, _) in zip(_vol_keys(wid, r), _vol_keys(wid, held_r)):
                    lines[hk[:3]].add(hk[3])
                    if hk[1] != k[1]:
                        left[g].add((hk, k[3]))
            else:
                if r.get("line_held") and r.get("arc_of"):      # an arc out of a group: that group stays
                    groups[(b, r["line_held"])] += [(k, i, False) for k, i in _vol_keys(wid, r)]
                for key, isbn in _vol_keys(wid, r):
                    have[key].add(isbn or None)

    for k in have:
        lines[k[:3]].add(k[3])

    def duplicate(key, isbn):
        there = have.get(key)
        return bool(there) and ({i for i in there if i} == {isbn} if isbn else True)

    def keeps_main(hk, work_line):          # the old medium's lines, less this one: none, or one named after the work
        rest = lines[hk[:3]] - {hk[3]}
        return not rest or work_line in rest
    out = {}
    for g in sorted(groups):
        bad = {k for k, isbn, ok in groups[g] if not (ok and duplicate(k, isbn))}
        bad |= {hk for hk, work_line in left[g] if not keeps_main(hk, work_line)}
        bad = sorted(bad)
        if bad:
            out[g] = bad
    return out


def hold(records, names):
    """Copies of `records` where every non-arc record whose line_held is in `names` is named after its
    heading again (the pre-round name and line_raw, the heading alias) AND its pre-round medium
    (medium_held; controller ruling N1); an arc split out of such a group hangs under the heading line
    again (arc_of, the pre-round parent)."""
    out = []
    for r in records:
        if r.get("line_held") in names:
            r = (dict(r, arc_of=r["line_held"], medium=r.get("medium_held", r["medium"])) if r.get("arc_of") else
                 dict(r, line=r["line_held"], line_raw=r["line_held_raw"], medium=r.get("medium_held", r["medium"])))
        out.append(r)
    return out


def summarise(records):
    from collections import Counter
    c = Counter((r["medium"], r["line"]) for r in records)
    return sorted(c.items(), key=lambda kv: -kv[1])
