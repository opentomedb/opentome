"""Cross-work duplicates: one edition listed under two works (docs/superpowers/specs/2026-12-06-duplicate-works-design.md,
"Decided"; settled in the 2026-12-06 moderated Grok + Gemini debate).

Two shapes, each needing a title witness -- shared ISBNs alone never merge (one article's wrong ISBNs tie
unrelated works: 19 between two isekai light novels):

  fragment  a one-language work (a French "Liste des chapitres de X (2e partie)" article with no langlink)
            whose title, reduced like a list article and without its part qualifier, is a title of exactly
            one multi-language work. Its lines that are the same edition as one of that work's lines merge
            into it; the rest (its French edition, often the only one) re-home onto that work, keeping their
            ids. All or nothing: a line that is also another work's edition holds the whole fragment.
  section   a line of a parent's list that is not the parent's own line and whose name, qualifier or
            "<base> <qualifier>" is the title of another work, with exactly one same-edition line there: it
            merges into that line (the spin-off owns its edition; extra numbers move over).

plan() only decides; round_c_merge.run (kind X, stage 4c2) applies, records and replays the actions.
"""
import re
import unicodedata
from collections import defaultdict

from build_corpus import work_title
from carried_ids import ORIGIN_MARKETS
from round_c_merge import D_MIN_SHARED, partie_number

_QUAL = re.compile(r"^(?P<b>.*?)\s*\((?P<q>[^()]*)\)\s*$")


def base_title(s):
    """A title with list boilerplate reduced (build_corpus.work_title) and a trailing part qualifier dropped:
    "Liste des chapitres de Naruto (2e partie)" -> "Naruto"."""
    t = work_title(s or "")
    m = _QUAL.match(t)
    return m.group("b") if m and partie_number(m.group("q")) is not None else t


def norm_title(s):
    """A title as the witness compares it: base_title, accents folded, case folded, punctuation runs -> one space."""
    t = base_title(s)
    t = "".join(ch for ch in unicodedata.normalize("NFKD", t) if not unicodedata.combining(ch)).casefold()
    return re.sub(r"[\W_]+", " ", t).strip()


def same_edition(a, b):
    """a, b: {number: isbn or None}. "dup" when the numbers both carry with ISBNs agree on at least D_MIN_SHARED
    and differ on at most one (an ISBN found elsewhere on b is a swap, not a difference; numbers only on a are
    extras the merge moves over); "short" when a has 1-2 ISBN-bearing numbers and each matches b's at that
    number and b has no number a lacks (a 1-volume line is not a 7-book umbrella line's edition); else None."""
    own = [n for n in a if a[n]]
    if 0 < len(own) < D_MIN_SHARED:
        return "short" if all(b.get(n) == a[n] for n in own) and not set(b) - set(a) else None
    elsewhere = {i for i in b.values() if i}
    shared = [n for n in own if b.get(n)]
    same = sum(1 for n in shared if a[n] == b[n])
    differ = sum(1 for n in shared if a[n] != b[n] and a[n] not in elsewhere)
    return "dup" if same >= D_MIN_SHARED and differ <= 1 else None


def plan(lines, titles, langs, vols_of, pairs=()):
    """lines: round_c_merge._lines() dicts; titles: {work_id: [title, ...]} (primary included); langs:
    {work_id: {language}}; vols_of(line_id) -> {number: isbn}. -> (actions, held): actions
    ("merge", cand, target, "fragment"|"section") and ("rehome", line, work, "fragment"), sorted; held
    (id, reason), reason "ambiguous" | "no-duplicate-line" | "two-works" | "chain" | "twins" | "carried", sorted.
    A merged section's same-named other-market lines in the parent re-home with it ("rehome", ..., "section").
    pairs: (candidate, target) of each carried round C merge of another kind whose two lines share a work now.
    Kind X may not separate them -- the target merged away while the candidate stays, or the two ending in
    different works -- or that merge cannot replay and its candidate ships again: the fragment or section
    (with its twins) that would separate them is held "carried". A pair moving together is fine."""
    by_work = defaultdict(list)
    for l in lines:
        by_work[l["work_id"]].append(l)
    vols = {l["id"]: vols_of(l["id"]) for l in lines}
    norms = {w: {norm_title(t) for t in ts if t} for w, ts in titles.items()}
    works_of = defaultdict(set)
    for w, ns in norms.items():
        for n in ns:
            works_of[n].add(w)
    by_isbn = defaultdict(set)
    for rid, v in vols.items():
        for i in v.values():
            if i:
                by_isbn[i].add(rid)
    line = {l["id"]: l for l in lines}
    actions, held, done = [], [], set()
    grp = {}                        # an action's line -> its group: ("f", fragment work) | ("s", section line)

    def dups(l, among):
        """Lines in `among` (ids) of l's market and medium that are l's edition."""
        return [m for m in sorted(among) if m != l["id"] and line[m]["market"] == l["market"]
                and line[m]["medium"] == l["medium"] and same_edition(vols[l["id"]], vols[m])]

    # fragments
    for f in sorted(by_work):
        if len(langs.get(f, ())) != 1:
            continue
        primary = (titles.get(f) or [""])[0]
        targets = {t for t in works_of.get(norm_title(primary), ()) if t != f and len(langs.get(t, ())) > 1}
        if not targets:
            continue
        if len(targets) > 1:
            held.append((f, "ambiguous"))
            continue
        (t,) = targets
        mine = {l["id"] for l in by_work[f]}
        acts, why = [], None
        for l in sorted(by_work[f], key=lambda l: l["id"]):
            sharing = set().union(*(by_isbn[i] for i in vols[l["id"]].values() if i)) - mine
            found = dups(l, sharing)
            if any(line[m]["work_id"] != t for m in found):
                why = "two-works"
                break
            if len(found) > 1:
                why = "ambiguous"
                break
            acts.append(("merge", l["id"], found[0], "fragment") if found else ("rehome", l["id"], t, "fragment"))
        if why is None and not any(a[0] == "merge" for a in acts):
            why = "no-duplicate-line"
        done |= mine                                   # held or acted on, a fragment is all or nothing
        if why:
            held.append((f, why))
            continue
        actions += acts
        grp.update({a[1]: ("f", f) for a in acts})

    # sections
    for l in sorted(lines, key=lambda l: l["id"]):
        if l["id"] in done:
            continue
        w, name = l["work_id"], l["name"] or ""
        if norm_title(name) in norms.get(w, ()):
            continue                                   # the work's own line
        names = {norm_title(name)}
        m = _QUAL.match(name)
        if m:
            names |= {norm_title(m.group("q")), norm_title(m.group("b") + " " + m.group("q"))}
        targets = set().union(*(works_of.get(n, set()) for n in names if n)) - {w}
        found = dups(l, {x["id"] for t in targets for x in by_work[t]})
        if len(found) > 1:
            held.append((l["id"], "ambiguous"))
        elif found:
            actions.append(("merge", l["id"], found[0], "section"))
            grp[l["id"]] = ("s", l["id"])

    # no chains: a merge into a line that is itself merged away is held (with its whole fragment)
    gone = {a[1] for a in actions if a[0] == "merge"}
    chained = [a for a in actions if a[0] == "merge" and a[2] in gone]
    for a in chained:
        if a[3] == "fragment":
            f = line[a[1]]["work_id"]
            actions = [x for x in actions if not (x[3] == "fragment" and line[x[1]]["work_id"] == f)]
            held.append((f, "chain"))
        else:
            actions.remove(a)
            held.append((a[1], "chain"))

    # a merged section's other-market twins in the parent (the lines merge_line pins to the merged-into line by
    # name) move with it onto the spin-off's work, keeping their ids: a pin into another work breaks the
    # export's origin contract, and the spin-off owns its edition. When the spin-off already has that market
    # and medium (another edition), the section is held instead.
    merging = {a[1] for a in actions if a[0] == "merge"}
    for a in sorted(x for x in actions if x[0] == "merge" and x[3] == "section"):
        l, t = line[a[1]], line[a[2]]["work_id"]
        if l["market"] not in ORIGIN_MARKETS:
            continue
        key = (l["name"] or "").strip().casefold()
        twins = [x for x in by_work[l["work_id"]] if x["id"] not in merging and x["medium"] == l["medium"]
                 and x["market"] != l["market"] and (x["name"] or "").strip().casefold() == key]
        if any(y["market"] == x["market"] and y["medium"] == x["medium"] for x in twins for y in by_work[t]):
            actions.remove(a)
            held.append((a[1], "twins"))
            continue
        actions += [("rehome", x["id"], t, "section") for x in twins]
        grp.update({x["id"]: ("s", a[1]) for x in twins})

    # carried pairs: hold every group that would separate one (to a fixed point: a held group's lines stay)
    changed = True
    while changed:
        changed = False
        merged_to = {a[1] for a in actions if a[0] == "merge"}
        moved_to = {a[1]: a[2] for a in actions if a[0] == "rehome"}
        where = lambda x: moved_to.get(x, line[x]["work_id"])
        for cand, target in pairs:
            if cand not in line or target not in line or cand in merged_to:
                continue                    # a candidate X merges away redirects through X
            if target in merged_to or where(cand) != where(target):
                for g in {grp.get(cand), grp.get(target)} - {None}:
                    if any(grp.get(a[1]) == g for a in actions):
                        actions = [a for a in actions if grp.get(a[1]) != g]
                        held.append((g[1], "carried"))
                        changed = True
    return sorted(actions), sorted(set(held))
