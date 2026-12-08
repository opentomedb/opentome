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

  registry  one edition under two works and no title to say so (2026-12-07; settled in that day's moderated
            Grok + Gemini debate): the spin-off's own article beside a section of the parent's list named
            otherwise, or a second article for one work. The Japanese registry's record of the shared ISBNs
            (openBD, kept at the enrichment as `registry_title`) is the witness: the work whose Japanese title
            the records carry (three characters or more, every part of it in whatever order) on three or more
            shared ISBNs keeps the edition on its OWN line. The other line retires into it when it is a section
            of its work, or an
            own line whose work has no Japanese title or the same one (one work under two ids: the id other
            languages know survives -- the multi-language work, else the one with an English title; no such
            difference, held). Japanese lines only, the same medium,
            the same edition read from both sides, and each the other's only such line. Held: both own lines
            named by different titles; an own line whose work has another Japanese title (its ISBNs may be the
            wrong ones); three or more shared volumes the two articles date to different months (the same rows
            pasted under another book keep that book's dates; dates the registry filled in do not count).

A work every line of which leaves needs a successor for its id: stage 7b names the work that holds more than
half of its ISBNs. Short of that nothing of the work moves ("no-majority").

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


def _jkey(s):
    """A Japanese title as the registry witness compares it: width and case folded, letters and digits only."""
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", s or "")).casefold()


MIN_TITLE = 3                   # a Japanese title shorter than this is inside too many others to name anything


def registry_names(title, text):
    """The registry's record (its title and series, `text`) names the work titled `title` in Japanese: every
    space-separated part of the title is in the record, whatever the order -- the infobox writes
    "<series>外伝 ソード・オラトリア", the registry "ソード・オラトリア : <series>外伝". A title of one or two
    characters names nothing: "クロ" is in "クロスロード", a one-letter title in an imprint's name, and a line carrying
    another series' pasted ISBNs would take that series' edition (no merge of 2026-12-07 rests on a title under 5)."""
    parts = [k for k in (_jkey(p) for p in (title or "").split()) if k]
    text = _jkey(text)
    return sum(map(len, parts)) >= MIN_TITLE and all(k in text for k in parts)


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


def plan(lines, titles, langs, vols_of, pairs=(), native=None, registry=None, raw_months=None):
    """lines: round_c_merge._lines() dicts; titles: {work_id: [title, ...]} (primary included); langs:
    {work_id: {language}}; vols_of(line_id) -> {number: isbn}. For the registry shape, native: {work_id: its
    Japanese (infobox) title}; registry: {isbn: the Japanese registry's title and series for it}; raw_months(line_id)
    -> {number: {'YYYY-MM', ...}}, the months the line's own articles typed. -> (actions, held): actions
    ("merge", cand, target, "fragment"|"section"|"registry") and ("rehome", line, work, kind), sorted; held
    (id, reason), reason "ambiguous" | "no-duplicate-line" | "two-works" | "chain" | "twins" | "carried" |
    "two-owners" | "other-title" | "dates" | "no-majority", sorted.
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

    # registry: the Japanese registry's record of the shared ISBNs names the owner
    if registry and native:
        away = {a[1] for a in actions if a[0] == "merge"}          # a title already sends these on
        ids = {l["id"] for l in lines if l["market"] == "JP" and l["id"] not in done and l["id"] not in away}
        own = lambda l: norm_title(l["name"] or "") in norms.get(l["work_id"], ())
        months = raw_months or (lambda rid: {})

        def editions(l):
            """The Japanese lines of other works that are l's edition, read from both sides."""
            sharing = set().union(*(by_isbn[i] for i in vols[l["id"]].values() if i)) & ids
            return [m for m in sorted(sharing) if line[m]["work_id"] != l["work_id"] and line[m]["medium"] == l["medium"]
                    and same_edition(vols[l["id"]], vols[m]) == "dup" and same_edition(vols[m], vols[l["id"]]) == "dup"]

        paired = set()
        for lid in sorted(ids):
            l = line[lid]
            others = editions(l)
            if not others or lid in paired:
                continue
            if len(others) != 1 or editions(line[others[0]]) != [lid]:
                held.append((lid, "ambiguous"))
                continue
            m = line[others[0]]
            paired |= {lid, m["id"]}
            shared = [n for n, i in vols[lid].items() if i and vols[m["id"]].get(n) == i]
            title = lambda x: native.get(x["work_id"]) or ""
            named = [x for x in (l, m) if own(x) and sum(
                1 for n in shared if registry_names(title(x), registry.get(vols[lid][n], ""))) >= D_MIN_SHARED]
            if not named:
                continue                                           # the registry names no work that owns a line here
            one_title = bool(_jkey(title(l))) and _jkey(title(l)) == _jkey(title(m))
            if len(named) == 2:
                # one work under two ids keeps the id other languages know -- the multi-language work, else of two
                # one-language works the one with an English title; two different titles are two owners
                first = [x for x in named if len(langs.get(x["work_id"], ())) > 1] or \
                        [x for x in named if "en" in langs.get(x["work_id"], ())]
                if not one_title or len(first) != 1:
                    held.append((lid, "two-owners"))
                    continue
                keep = first[0]
            else:
                keep = named[0]
            gone = m if keep is l else l
            if own(gone) and _jkey(title(gone)) and not one_title:
                held.append((gone["id"], "other-title"))
                continue
            theirs, ours = months(gone["id"]), months(keep["id"])
            if sum(1 for n in shared if theirs.get(n) and ours.get(n) and not set(theirs[n]) & set(ours[n])) >= D_MIN_SHARED:
                held.append((gone["id"], "dates"))
                continue
            actions.append(("merge", gone["id"], keep["id"], "registry"))
            grp[gone["id"]] = ("s", gone["id"])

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
    for a in sorted(x for x in actions if x[0] == "merge" and x[3] in ("section", "registry")):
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
        actions += [("rehome", x["id"], t, a[3]) for x in twins]
        grp.update({x["id"]: ("s", a[1]) for x in twins})

    # carried pairs: hold every group that would separate one (to a fixed point: a held group's lines stay).
    # And a work every line of which leaves: stage 7b names its successor by where its ISBNs went and needs more
    # than half of them in one work (carried_ids._winner); short of that nothing of the work moves.
    changed = True
    while changed:
        changed = False
        to = {a[1]: (line[a[2]]["work_id"] if a[0] == "merge" else a[2]) for a in actions}
        for w in sorted(by_work):
            if not by_work[w] or any(l["id"] not in to for l in by_work[w]):
                continue
            went = defaultdict(int)
            for l in by_work[w]:
                went[to[l["id"]]] += sum(1 for i in vols[l["id"]].values() if i)
            if sum(went.values()) and max(went.values()) * 2 <= sum(went.values()):
                gs = {grp.get(l["id"]) for l in by_work[w]}
                actions = [a for a in actions if grp.get(a[1]) not in gs]
                held.append((w, "no-majority"))
                changed = True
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
