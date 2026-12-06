"""Tests for export/wikidata_anilist.py. Run: python3 export/test_wikidata_anilist.py (no network; invented data)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("ANILIST_OFFLINE", "1")
os.environ.setdefault("WIKIDATA_OFFLINE", "1")
import wikidata_anilist as W  # noqa: E402

WORK = {"id": "w_k", "titles": ["Kuro Files", "クロファイル"], "year": 2015}


def line(tid, name="Kuro Files", medium="manga", vols=10, main=1, pinned=False):
    return {"tome_id": tid, "name": name, "medium": medium, "volume_count": vols, "is_main": main,
            "anilist_id": None, "pinned": pinned}


def media(**kw):
    m = {"id": 900, "type": "MANGA", "format": "MANGA", "title": {"romaji": "Kuro Files", "english": None,
         "native": "クロファイル"}, "synonyms": [], "startDate": {"year": 2014}, "volumes": None}
    m.update(kw)
    return m


class Judge(unittest.TestCase):
    def j(self, lines, ids=(900,), m="default", taken=(), work=WORK):
        return W.judge(work, lines, list(ids), media() if m == "default" else m, set(taken))

    def test_all_rules_pass_binds_each_null_main_line(self):
        self.assertEqual(self.j([line("rl_ja"), line("rl_fr", "Kuro Files (fr)", vols=8)]),
                         [("rl_fr", 900, "bound"), ("rl_ja", 900, "bound")])

    def test_a_non_main_line_is_never_offered(self):
        self.assertEqual(self.j([line("rl_ja"), line("rl_side", "Kuro Files Side", main=0)]), [("rl_ja", 900, "bound")])

    def test_no_id_and_several_ids(self):
        self.assertEqual(self.j([line("rl_ja")], ids=()), [("rl_ja", None, "no-id")])
        self.assertEqual(self.j([line("rl_ja")], ids=(900, 901)), [("rl_ja", None, "several-ids")])

    def test_no_manga_entry_for_the_id(self):
        self.assertEqual(self.j([line("rl_ja")], m=None), [("rl_ja", None, "not-manga")])

    def test_format_one_shot_and_medium_mismatch(self):
        self.assertEqual(self.j([line("rl_ja")], m=media(format="ONE_SHOT")), [("rl_ja", None, "format")])
        self.assertEqual(self.j([line("rl_ja"), line("rl_ln", "Kuro Files", medium="light_novel", vols=3)]),
                         [("rl_ja", 900, "bound"), ("rl_ln", None, "format")])
        self.assertEqual(self.j([line("rl_ln", medium="light_novel")], m=media(format="NOVEL")), [("rl_ln", 900, "bound")])
        self.assertEqual(self.j([line("rl_art", medium="artbook")]), [("rl_art", None, "format")])

    def test_title_exact_after_normalizing_synonyms_count(self):
        other = {"id": "w_k", "titles": ["Kuro Quest"], "year": 2015}
        self.assertEqual(self.j([line("rl_ja", "Kuro Quest")], work=other), [("rl_ja", None, "title")])
        self.assertEqual(self.j([line("rl_ja", "Kuro Quest")], work=other, m=media(synonyms=["KURO-QUEST!"])),
                         [("rl_ja", 900, "bound")])
        self.assertEqual(self.j([line("rl_ja", "Kuro Quest")], work=other,
                                m=media(title={"romaji": "Kuro Quest 2", "english": None, "native": None})),
                         [("rl_ja", None, "title")])

    def test_the_lines_own_name_is_a_witness(self):
        other = {"id": "w_k", "titles": ["Kuro Gamble"], "year": 2015}
        self.assertEqual(self.j([line("rl_ja", "Kuro Files")], work=other), [("rl_ja", 900, "bound")])

    def test_year_within_one(self):
        self.assertEqual(self.j([line("rl_ja")], m=media(startDate={"year": 2016})), [("rl_ja", 900, "bound")])
        self.assertEqual(self.j([line("rl_ja")], m=media(startDate={"year": 2012})), [("rl_ja", None, "year")])
        self.assertEqual(self.j([line("rl_ja")], m=media(startDate={"year": None})), [("rl_ja", None, "year")])
        self.assertEqual(self.j([line("rl_ja")], work=dict(WORK, year=None)), [("rl_ja", None, "year")])

    def test_volumes_equal_the_largest_main_line_of_the_format(self):
        lines = [line("rl_ja", vols=9), line("rl_fr", "Kuro Files (fr)", vols=7)]
        self.assertEqual(self.j(lines, m=media(volumes=10)), [("rl_fr", None, "volumes"), ("rl_ja", None, "volumes")])
        self.assertEqual(self.j(lines, m=media(volumes=9)), [("rl_fr", 900, "bound"), ("rl_ja", 900, "bound")])
        # a light-novel line's count does not decide a MANGA entry
        self.assertEqual(self.j(lines + [line("rl_ln", medium="light_novel", vols=12)], m=media(volumes=9)),
                         [("rl_fr", 900, "bound"), ("rl_ja", 900, "bound"), ("rl_ln", None, "format")])

    def test_taken_and_pinned(self):
        self.assertEqual(self.j([line("rl_ja")], taken={900}), [("rl_ja", None, "taken")])
        self.assertEqual(self.j([line("rl_ja", pinned=True), line("rl_fr", "Kuro Files (fr)", vols=8)]),
                         [("rl_fr", 900, "bound"), ("rl_ja", None, "pinned")])


if __name__ == "__main__":
    unittest.main()
