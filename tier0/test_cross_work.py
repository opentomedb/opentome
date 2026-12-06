#!/usr/bin/env python3
"""Cross-work duplicates (docs/superpowers/specs/2026-12-06-duplicate-works-design.md). Run:
python3 tier0/test_cross_work.py. Invented series names only."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cross_work as cw
FAILS = []
def eq(label, got, want):
    ok = got == want
    print(("  ok   " if ok else "  FAIL ") + label + ("" if ok else f"  got={got!r} want={want!r}"))
    if not ok: FAILS.append(label)

def V(first, last, base=0): return {n: "978%010d" % (base + n) for n in range(first, last + 1)}
def swapped(v, a, b):
    out = dict(v); out[a], out[b] = v[b], v[a]; return out

eq("norm_title folds list boilerplate, part and accents",
   [cw.norm_title(t) for t in ("Liste des chapitres de Détective Kuro (2e partie)", "Détective Kuro",
                               "List of Kuro Files chapters", "Kuro: Files ~Side~")],
   ["detective kuro", "detective kuro", "kuro files", "kuro files side"])
eq("same_edition: 3+ shared, one stray ISBN", cw.same_edition(V(1, 30), {**V(1, 29), 30: "x"}), "dup")
eq("same_edition: a swap of two ISBNs is agreement", cw.same_edition(V(1, 30), swapped(V(1, 30), 3, 4)), "dup")
eq("same_edition: two ISBNs absent from the other line", cw.same_edition({**V(1, 28), 29: "x", 30: "y"}, V(1, 30)), None)
eq("same_edition: a newer number than the target is fine", cw.same_edition(V(101, 117), V(1, 116)), "dup")
eq("same_edition: a longer section is fine (extras move over)", cw.same_edition(V(1, 17), V(1, 14)), "dup")
eq("same_edition: fewer than 3 shared", cw.same_edition(V(1, 30), V(29, 40)), None)
eq("same_edition: short line, slack 0, and the other line no longer",
   [cw.same_edition(V(1, 2), V(1, 2)), cw.same_edition({1: "x", 2: V(1, 2)[2]}, V(1, 2)), cw.same_edition(V(1, 2), V(1, 5))],
   ["short", None, None])
eq("same_edition: numbers without ISBNs do not count", cw.same_edition({1: None, 2: None}, V(1, 5)), None)


def line(i, work, name, market="JP", medium="manga", wt=""):
    return {"id": i, "work_id": work, "market": market, "medium": medium, "name": name, "work_title": wt or name,
            "arc_split": False, "via": "", "parent": None}

# a fragment: a one-language French part article duplicating the Japanese line of a multi-language work
FRAG_T = {"w_frag": ["Détective Kuro (1re partie)", "Liste des chapitres de Détective Kuro (1re partie)"],
          "w_target": ["Kuro Files", "Détective Kuro", "クロ"]}
FRAG_L = {"w_frag": {"fr"}, "w_target": {"en", "fr", "ja"}}
FRAG = [line("jp_frag", "w_frag", "Détective Kuro (1re partie)"), line("fr_frag", "w_frag", "Détective Kuro (1re partie)", "FR"),
        line("jp_target", "w_target", "Kuro Files"), line("en_target", "w_target", "Kuro Files", "EN")]
FRAG_V = {"jp_frag": V(1, 40), "fr_frag": V(1, 40, 500000), "jp_target": V(1, 100), "en_target": V(1, 50, 900000)}
def run(lines, titles, langs, vols):
    return cw.plan(lines, titles, langs, lambda rid: vols.get(rid, {}))

eq("fragment: its duplicate line merges, its other line re-homes",
   run(FRAG, FRAG_T, FRAG_L, FRAG_V),
   ([("merge", "jp_frag", "jp_target", "fragment"), ("rehome", "fr_frag", "w_target", "fragment")], []))
eq("fragment: a line duplicating a third work holds the whole fragment",
   run(FRAG + [line("fr_other", "w_other", "Other Thing", "FR")], dict(FRAG_T, w_other=["Other Thing"]),
       dict(FRAG_L, w_other={"en", "ja"}), dict(FRAG_V, fr_other=V(1, 40, 500000))),
   ([], [("w_frag", "two-works")]))
eq("fragment: a residue naming two multi-language works is held",
   run(FRAG + [line("jp_twin", "w_twin", "Kuro Twin")], dict(FRAG_T, w_twin=["Kuro Twin", "Détective Kuro"]),
       dict(FRAG_L, w_twin={"en", "ja"}), FRAG_V),
   ([], [("w_frag", "ambiguous")]))
eq("fragment: no duplicate line is held",
   run(FRAG, FRAG_T, FRAG_L, dict(FRAG_V, jp_frag=V(1, 40, 700000))), ([], [("w_frag", "no-duplicate-line")]))
eq("fragment: a one-language target is not a target (two parts never pair)",
   run(FRAG[:2] + [line("jp_p2", "w_p2", "Détective Kuro (2e partie)")],
       {"w_frag": FRAG_T["w_frag"], "w_p2": ["Détective Kuro (2e partie)"]}, {"w_frag": {"fr"}, "w_p2": {"fr"}},
       {"jp_frag": V(1, 40), "fr_frag": V(1, 40, 500000), "jp_p2": V(1, 40)}),
   ([], []))

# a section: the parent's list carries the spin-off's edition beside the spin-off's own work
SEC_T = {"w_p": ["Kuro Files"], "w_s": ["Kuro Files: Side Story"], "w_l": ["Kuro Files: Lost Ones"]}
SEC_L = {"w_p": {"en", "ja"}, "w_s": {"en", "ja"}, "w_l": {"en", "ja"}}
SEC = [line("p_own", "w_p", "Kuro Files", "EN"), line("p_sec", "w_p", "Kuro Files (Side Story)", "EN", wt="Kuro Files"),
       line("s_own", "w_s", "Kuro Files: Side Story", "EN"),
       line("p_lost", "w_p", "Kuro Files (Lost Ones)", "EN", wt="Kuro Files"), line("l_own", "w_l", "Kuro Files: Lost Ones", "EN")]
SEC_V = {"p_own": V(1, 30), "p_sec": V(1, 17, 300000), "s_own": V(1, 14, 300000), "p_lost": V(1, 2, 400000), "l_own": V(1, 2, 400000)}
eq("section: merges into the spin-off's line; a short one at slack 0 too",
   run(SEC, SEC_T, SEC_L, SEC_V),
   ([("merge", "p_lost", "l_own", "section"), ("merge", "p_sec", "s_own", "section")], []))
eq("section: a short line with one disagreeing ISBN stays",
   run(SEC, SEC_T, SEC_L, dict(SEC_V, p_lost={1: "x", 2: V(1, 2, 400000)[2]})),
   ([("merge", "p_sec", "s_own", "section")], []))
eq("section: two works' own lines duplicating each other never move",
   run([line("a", "w_a", "Kashi ~Meets~"), line("b", "w_b", "Kashi: Meets")],
       {"w_a": ["Kashi ~Meets~"], "w_b": ["Kashi: Meets"]}, {"w_a": {"en", "ja"}, "w_b": {"en", "ja"}},
       {"a": V(1, 5), "b": V(1, 5)}),
   ([], []))
CH = [line("p_sec", "w_p", "Kuro Files (Side Story)", "EN", wt="Kuro Files"),
      line("s_own", "w_s", "Kuro Files: Side Story", "EN"),
      line("s_sec", "w_s", "Kuro Files: Side Story (Extra Days)", "EN", wt="Kuro Files: Side Story"),
      line("x_own", "w_x", "Extra Days", "EN")]
eq("section: a target line that is itself merged away is held (no chains)",
   run(CH, {"w_p": ["Kuro Files"], "w_s": ["Kuro Files: Side Story"], "w_x": ["Extra Days"]},
       {"w_p": {"en", "ja"}, "w_s": {"en", "ja"}, "w_x": {"en", "ja"}},
       {"p_sec": V(1, 6, 600000), "s_own": V(1, 9, 610000), "s_sec": V(1, 6, 600000), "x_own": V(1, 6, 600000)}),
   ([("merge", "s_sec", "x_own", "section")], [("p_sec", "chain")]))

eq("short: a 1-2 volume section against a longer line is not that edition (it stays)",
   run(SEC, SEC_T, SEC_L, dict(SEC_V, l_own=V(1, 3, 400000))), ([("merge", "p_sec", "s_own", "section")], []))
GAI = FRAG + [line("jp_gaiden", "w_frag", "Détective Kuro (1re partie) (Kuro Gaiden)"),
              line("jp_spin", "w_target", "Kuro Files (Spin-offs)")]
eq("short: a fragment's 1-volume line against a longer umbrella line re-homes instead of merging",
   run(GAI, FRAG_T, FRAG_L, dict(FRAG_V, jp_gaiden=V(1, 1, 950000), jp_spin={**V(1, 1, 950000), **{n: None for n in range(2, 8)}})),
   ([("merge", "jp_frag", "jp_target", "fragment"), ("rehome", "fr_frag", "w_target", "fragment"),
     ("rehome", "jp_gaiden", "w_target", "fragment")], []))

# a section's other-market twin in the parent (same name; merge_line pins it to the merged-into line): it moves
# with the section onto the spin-off's work, or the section is held when that work already has the market
TW_T = {"w_p": ["Kuro Files"], "w_s": ["Kuro Files: Side Story"]}
TW_L = {"w_p": {"en", "ja"}, "w_s": {"en", "ja"}}
TW = [line("p_own", "w_p", "Kuro Files"), line("p_jp", "w_p", "Kuro Files (Side Story)", wt="Kuro Files"),
      line("p_fr", "w_p", "Kuro Files (Side Story)", "FR", wt="Kuro Files"), line("s_jp", "w_s", "Kuro Files: Side Story")]
TW_V = {"p_own": V(1, 30), "p_jp": V(1, 6, 300000), "p_fr": V(1, 6, 800000), "s_jp": V(1, 6, 300000)}
eq("twin: the parent's French twin of a merged section moves to the spin-off's work",
   run(TW, TW_T, TW_L, TW_V), ([("merge", "p_jp", "s_jp", "section"), ("rehome", "p_fr", "w_s", "section")], []))
eq("twin: the spin-off already has a French line (another edition): the section is held",
   run(TW + [line("s_fr", "w_s", "Kuro Files: Side Story", "FR")], TW_T, TW_L, dict(TW_V, s_fr=V(1, 6, 810000))),
   ([], [("p_jp", "twins")]))
eq("twin: a twin that is itself the spin-off's French edition merges, nothing re-homes",
   run(TW + [line("s_fr", "w_s", "Kuro Files: Side Story", "FR")], TW_T, TW_L, dict(TW_V, s_fr=V(1, 6, 800000))),
   ([("merge", "p_fr", "s_fr", "section"), ("merge", "p_jp", "s_jp", "section")], []))

# a held fragment moves nothing, not even a line the section pass would take (all or nothing)
H = FRAG + [line("fr_other", "w_other", "Other Thing", "FR"), line("jp_side", "w_frag", "Détective Kuro (1re partie) (Kuro Side)"),
            line("side_own", "w_side", "Kuro Side")]
eq("held fragment: its lines stay out of the section pass",
   run(H, dict(FRAG_T, w_other=["Other Thing"], w_side=["Kuro Side"]), dict(FRAG_L, w_other={"en", "ja"}, w_side={"en", "ja"}),
       dict(FRAG_V, fr_other=V(1, 40, 500000), jp_side=V(1, 5, 990000), side_own=V(1, 5, 990000))),
   ([], [("w_frag", "two-works")]))

# a carried round C merge of another kind between two lines of one work (pairs): kind X may move both together,
# never apart -- the target merged away while the candidate stays, or the two in different works
REM = TW + [line("p_remix", "w_p", "Kuro Files (Side Story Remix)"), line("p_fr2", "w_p", "Kuro Files (Side Story 2)", "FR")]
REM_V = dict(TW_V, p_remix=V(1, 6, 300000), p_fr2=V(1, 6, 820000))
eq("pairs: a section the carry folds another line into is held, with its twins",
   cw.plan(REM, TW_T, TW_L, lambda r: REM_V.get(r, {}), pairs=[("p_remix", "p_jp")]), ([], [("p_jp", "carried")]))
eq("pairs: a twin the carry joins to a line that stays holds its section",
   cw.plan(REM, TW_T, TW_L, lambda r: REM_V.get(r, {}), pairs=[("p_fr2", "p_fr")]), ([], [("p_jp", "carried")]))
TAIL = FRAG + [line("jp_tail", "w_frag", "Détective Kuro (1re partie) (Tomes 41 à aujourd'hui)"),
               line("fr_tail", "w_frag", "Détective Kuro (1re partie) (Tomes 41 à aujourd'hui)", "FR")]
TAIL_V = dict(FRAG_V, jp_tail=V(41, 45, 960000), fr_tail=V(41, 45, 970000))
eq("pairs: a fragment whose carried tail would stay behind its merged-away line is held whole",
   cw.plan(TAIL, FRAG_T, FRAG_L, lambda r: TAIL_V.get(r, {}), pairs=[("jp_tail", "jp_frag")]), ([], [("w_frag", "carried")]))
eq("pairs: a carried tail merged into the same line as its part line (Conan 3e partie) is fine",
   cw.plan(TAIL, FRAG_T, FRAG_L, lambda r: dict(TAIL_V, jp_tail=V(41, 45)).get(r, {}), pairs=[("jp_tail", "jp_frag")]),
   ([("merge", "jp_frag", "jp_target", "fragment"), ("merge", "jp_tail", "jp_target", "fragment"),
     ("rehome", "fr_frag", "w_target", "fragment"), ("rehome", "fr_tail", "w_target", "fragment")], []))
eq("pairs: a pair moving together (both re-homed, or the candidate merged away) is fine",
   cw.plan(TAIL, FRAG_T, FRAG_L, lambda r: TAIL_V.get(r, {}), pairs=[("fr_tail", "fr_frag")])[1], [])

print("FAILED: %d" % len(FAILS) if FAILS else "all passed"); sys.exit(1 if FAILS else 0)
