"""Unit tests for tier0/work_identity.py's union passes. Run: python3 tier0/test_work_identity.py

No network: the langlink maps are given to classify() directly, in the shape langlinks() returns
({article: {lang: title}} per corpus language).
"""
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import work_identity as W

FAILS = []


def eq(label, got, want):
    ok = got == want
    print(("  ok   " if ok else "  FAIL ") + label + ("" if ok else f"  got={got!r} want={want!r}"))
    if not ok:
        FAILS.append(label)


def canon(result, key):
    return result[key]["canonical"]


# 1. The Kurogane shape (2026-11-24, TypNull's AniList thread): the English "Kurogane (manga)" is
#    Kei Toume's 1996 Kodansha series, the French "Kurogane (manga)" is Haruto Ikezawa's 2011
#    Shueisha series. Their langlinks already name two different Japanese articles (黒鉄, クロガネ),
#    so the cross-language title union must not join them.
corpus = {"en": ["Kurogane (manga)"], "fr": ["Kuro Gane", "Kurogane (manga)"]}
links = {"en": {"Kurogane (manga)": {"fr": "Kuro Gane", "ja": "黒鉄"}},
         "fr": {"Kurogane (manga)": {"ja": "クロガネ"}}}
r = W.classify(corpus, links)
eq("Toume's English article and French edition are one work",
   canon(r, "en:Kurogane (manga)"), canon(r, "fr:Kuro Gane"))
eq("Ikezawa's French article stays its own work",
   canon(r, "fr:Kurogane (manga)") != canon(r, "en:Kurogane (manga)"), True)
eq("Ikezawa's Japanese article follows its French one",
   canon(r, "ja:クロガネ"), canon(r, "fr:Kurogane (manga)"))
eq("Toume's work keeps its Japanese title", r["en:Kurogane (manga)"]["titles"].get("ja"), "黒鉄")
eq("Ikezawa's work carries its own Japanese title", r["fr:Kurogane (manga)"]["titles"].get("ja"), "クロガネ")

# 2. The case the title pass exists for: an English list article links to the French list
#    article only, the French main article links to the English main article; no shared Japanese
#    article disagrees, so the title pass joins the two classes.
corpus = {"en": ["List of We Never Learn chapters", "We Never Learn"], "fr": ["We Never Learn"]}
links = {"en": {"List of We Never Learn chapters": {"fr": "Liste des chapitres de We Never Learn"},
                "We Never Learn": {"ja": "ぼくたちは勉強ができない"}},
         "fr": {"We Never Learn": {"en": "We Never Learn", "ja": "ぼくたちは勉強ができない"}}}
r = W.classify(corpus, links)
eq("list article and main article are one work",
   canon(r, "en:List of We Never Learn chapters"), canon(r, "fr:We Never Learn"))

# 3. Same title, no langlinks at all on one side: still joined (no evidence against it).
corpus = {"en": ["Blue Giant"], "fr": ["Blue Giant"]}
links = {"en": {"Blue Giant": {"ja": "BLUE GIANT"}}, "fr": {}}
r = W.classify(corpus, links)
eq("a title match with no contrary langlink joins", canon(r, "en:Blue Giant"), canon(r, "fr:Blue Giant"))

# 4. The disagreement that counts is between Japanese articles. A different German or French
#    article on each side is not evidence of two works: list articles, section links and
#    franchise articles differ by title all the time (16 pairs on the 2026-11-24 corpus, 15 of
#    them one work), so the pair is joined as before.
corpus = {"en": ["Doubt (manga)"], "fr": ["Doubt (manga)"]}
links = {"en": {"Doubt (manga)": {"de": "Doubt (Tonogai)"}}, "fr": {"Doubt (manga)": {"de": "Doubt (Izumi)"}}}
r = W.classify(corpus, links)
eq("a disagreement in a language other than Japanese does not keep the works apart",
   canon(r, "en:Doubt (manga)"), canon(r, "fr:Doubt (manga)"))

# 5. A section link into a Japanese article is not that article: the English manga article
#    links to the manga section of the Monogatari series article, the French edition links to
#    the novel's own article 化物語. Two Japanese articles, one work (the real corpus, 2026-11-24).
corpus = {"en": ["Bakemonogatari (manga)"], "fr": ["Bakemonogatari"]}
links = {"en": {"Bakemonogatari (manga)": {"ja": "〈物語〉シリーズ#漫画"}}, "fr": {"Bakemonogatari": {"ja": "化物語"}}}
r = W.classify(corpus, links)
eq("a Japanese section link is no evidence against the title match",
   canon(r, "en:Bakemonogatari (manga)"), canon(r, "fr:Bakemonogatari"))

# 6. One side has no Japanese article at all: the title match stands (the English list article
#    reaches the German main article by title; only the German side knows the Japanese one).
corpus = {"en": ["List of Radiant volumes"], "fr": ["Radiant (bande dessinée)"]}
links = {"en": {}, "fr": {"Radiant (bande dessinée)": {"ja": "ラディアン", "de": "Radiant (Comic)"}}}
r = W.classify(corpus, links)
eq("no Japanese article on one side: joined", canon(r, "en:List of Radiant volumes"), canon(r, "de:Radiant (Comic)"))

# ensure_corpus reads the current discovery list, not a stale build/corpus.json (2026-12-04: the
# refreshed discovery found 150 new list articles; stage 1 read the 08-27 snapshot, stage 2 the
# fresh list, and every new article became a work of its own -- 8 duplicate titles in the audit).
import json, tempfile
import build_corpus as BC
with tempfile.TemporaryDirectory() as d:
    path = os.path.join(d, "corpus.json")
    json.dump({"en": ["Old"], "fr": ["Vieux"]}, open(path, "w"))
    real = BC.corpus
    BC.corpus = lambda lang, force=False: {"en": ["Old", "New"], "fr": ["Vieux", "Nouveau"]}[lang]
    try:
        got = W.ensure_corpus(path)
    finally:
        BC.corpus = real
    eq("ensure_corpus returns the current discovery, not the stale file", got, {"en": ["Old", "New"], "fr": ["Vieux", "Nouveau"]})
    eq("and rewrites corpus.json for the later stages", json.load(open(path)), got)


# 7. langlinks() follows the API's continuation (2026-12-07). One answer holds at most 500 links for its
#    whole batch of 50 articles; unfollowed, the articles past the cut had none, and 84 French and 19 English
#    articles of the 12-04 corpus became works of their own (a French title beside its English series).
calls = []


def paged_get(lang, params):
    calls.append((lang, params["titles"], params.get("llcontinue"), params.get("continue")))
    if "llcontinue" not in params:
        return {"continue": {"llcontinue": "7|fr", "continue": "||"},
                "query": {"pages": [{"title": "Kuro Twin", "langlinks": [{"lang": "de", "title": "Kuro Zwilling"}]},
                                    {"title": "Kuro Single"}]}}
    return {"query": {"pages": [{"title": "Kuro Twin", "langlinks": [{"lang": "ja", "title": "クロ"}]},
                                {"title": "Kuro Single", "langlinks": [{"lang": "en", "title": "Kuro One"},
                                                                       {"lang": "it", "title": "Kuro Uno"}]}]}}


real_get = W._get
W._get = paged_get
try:
    got = W.langlinks("fr", ["Kuro Twin", "Kuro Single"], verbose=False)
finally:
    W._get = real_get
eq("links past the first answer are read",
   got, {"Kuro Twin": {"de": "Kuro Zwilling", "ja": "クロ"}, "Kuro Single": {"en": "Kuro One"}})
eq("the continuation is asked for the same batch",
   calls, [("fr", "Kuro Twin|Kuro Single", None, None), ("fr", "Kuro Twin|Kuro Single", "7|fr", "||")])

# 8. A batch that cannot be read stops the build. It used to be skipped: 50 articles with no links, each a
#    work of its own, and nothing said so.


def failing_get(lang, params):
    raise RuntimeError("exhausted retries")


W._get = failing_get
try:
    try:
        W.langlinks("en", ["Kuro Twin"], verbose=False)
        raised = False
    except RuntimeError:
        raised = True
finally:
    W._get = real_get
eq("an unreadable batch raises", raised, True)

# 9. A work keeps the id it was published under (2026-12-07). The class key was its smallest member, and the
#    work id hashes it: a class that gained a member -- a new German article, a link the last build never
#    read -- re-keyed its work and every line under it.
corpus = {"en": ["Kuro Renamed"], "fr": []}
links = {"en": {"Kuro Renamed": {"de": "Kuro Umbenannt", "ja": "クロ改"}}, "fr": {}}
pub = {W.work_id("en:Kuro Renamed"): 2}
eq("with nothing published the smallest member is the key",
   canon(W.classify(corpus, links), "en:Kuro Renamed"), "de:Kuro Umbenannt")
r = W.classify(corpus, links, published=pub)
eq("a published member keeps the key", canon(r, "en:Kuro Renamed"), "en:Kuro Renamed")
eq("every member of the class names it", canon(r, "de:Kuro Umbenannt"), "en:Kuro Renamed")
eq("the work id is the loader's hash of the key", W.work_id("en:Kuro Renamed"), BC._id("w_", "en:Kuro Renamed"))

# 10. Two published works that turn out to be one: the one with more lines keeps its id and the other
#     redirects (stages 4c / 7b), whichever key sorts first; a tie goes to the smaller key.
corpus = {"en": ["List of Kuro Twin chapters"], "fr": ["Kuro Jumeau"]}
links = {"en": {"List of Kuro Twin chapters": {"fr": "Kuro Jumeau"}}, "fr": {"Kuro Jumeau": {"en": "Kuro Twin"}}}
a, b = W.work_id("en:List of Kuro Twin chapters"), W.work_id("fr:Kuro Jumeau")
eq("the larger published work survives",
   canon(W.classify(corpus, links, published={a: 2, b: 5}), "en:List of Kuro Twin chapters"), "fr:Kuro Jumeau")
eq("a tie goes to the smaller key",
   canon(W.classify(corpus, links, published={a: 2, b: 2}), "fr:Kuro Jumeau"), "en:List of Kuro Twin chapters")

# 11. published_works reads the carried artifact: each work id with its number of lines; no carry, nothing.
import sqlite3
with tempfile.TemporaryDirectory() as d:
    art = os.path.join(d, "carry.sqlite")
    db = sqlite3.connect(art)
    db.execute("CREATE TABLE series (tome_id TEXT, tome_work_id TEXT)")
    db.executemany("INSERT INTO series VALUES (?,?)", [("rl_1", "w_a"), ("rl_2", "w_a"), ("rl_3", "w_b"), ("rl_4", None)])
    db.commit()
    db.close()
    eq("published works and their line counts", W.published_works(art), {"w_a": 2, "w_b": 1})
    eq("no carry: nothing published", (W.published_works(None), W.published_works(os.path.join(d, "absent"))), ({}, {}))

# 12. A work an exclusion removed keeps the id its exclusion names (2026-12-07). Once the exclusion is published
#     the work has no line in the carried artifact, so nothing pinned its key: the class fell back to its smallest
#     member, the work came back under another id and the exclusion went stale -- the build after the one that
#     excluded "The Life and Times of Scrooge McDuck" stopped on it.
corpus = {"en": ["Kuro Renamed"], "fr": []}
links = {"en": {"Kuro Renamed": {"de": "Kuro Umbenannt", "ja": "クロ改"}}, "fr": {}}
gone = W.work_id("en:Kuro Renamed")
eq("pinned works: the published ones, and each excluded work at no lines",
   W.pinned_works(None, excluded=[gone, "w_other"]), {gone: 0, "w_other": 0})
eq("an excluded work keeps the key its id was made from",
   canon(W.classify(corpus, links, published=W.pinned_works(None, excluded=[gone])), "de:Kuro Umbenannt"), "en:Kuro Renamed")
with tempfile.TemporaryDirectory() as d:
    art = os.path.join(d, "carry.sqlite")
    db = sqlite3.connect(art)
    db.execute("CREATE TABLE series (tome_id TEXT, tome_work_id TEXT)")
    db.executemany("INSERT INTO series VALUES (?,?)", [("rl_1", "w_a"), ("rl_2", "w_a"), ("rl_3", "w_b")])
    db.commit()
    db.close()
    eq("pinned works: a work the carry still has keeps its line count (an exclusion that keeps a line)",
       W.pinned_works(art, excluded=["w_b", "w_x"]), {"w_a": 2, "w_b": 1, "w_x": 0})
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tier2"))
    import corrections as corr
    was = corr.DIR
    corr.DIR = d
    json.dump([{"work": "w_x", "source_url": "https://example.org/x", "checked": "2026-12-07"},
               {"work": "w_k", "keep_lines": ["rl_k"], "source_url": "https://example.org/k", "checked": "2026-12-07"}],
              open(os.path.join(d, "excluded.json"), "w"))
    eq("pinned works: read from corrections/excluded.json, whole works and works reduced to kept lines alike",
       W.pinned_works(art), {"w_a": 2, "w_b": 1, "w_x": 0, "w_k": 0})
    corr.DIR = was
# a class that holds an excluded id AND a work that still ships: the shipping work keeps the class (the exclusion
# then names a work that is gone, and stage 5b says so -- a person looks)
corpus = {"en": ["List of Kuro Twin chapters"], "fr": ["Kuro Jumeau"]}
links = {"en": {"List of Kuro Twin chapters": {"fr": "Kuro Jumeau"}}, "fr": {"Kuro Jumeau": {"en": "Kuro Twin"}}}
a, b = W.work_id("en:List of Kuro Twin chapters"), W.work_id("fr:Kuro Jumeau")
eq("a work that ships outranks an excluded id of the same class",
   canon(W.classify(corpus, links, published={a: 0, b: 1}), "en:List of Kuro Twin chapters"), "fr:Kuro Jumeau")

if FAILS:
    print("FAILED:", FAILS)
    sys.exit(1)
print("all work identity checks passed")
