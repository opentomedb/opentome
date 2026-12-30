"""Link a DNB German release line to an existing OpenTome work -- by title and author only.

ISBNs are deliberately NOT a linking feature: German ISBNs appear nowhere else in the
catalogue except the ~35 German Wikipedia lines, and those are the linker's ground truth
(tier0/build_dnb.py measures the linker against them without ISBNs).

Keys (fold()): case, diacritics, macrons, ou/oo/uu, the particle wo -> o, DNB's non-sort
markers, and -- on the DNB side only -- a trailing volume number; each DNB title is
keyed both stripped and unstripped.

    DNB side      original titles (240, 246, 245$b '= ...'), the German title proper
                  (245$a), series statements WITH a $v (490/830; a 490 without $v is an
                  imprint collection: "Action", "Romance")
    OpenTome side primary_title; work_title official/romanized (incl. the German official
                  title); ja_romaji / ja_kanji claims; Wikipedia line_name claims (a line of
                  a work -- "Goblin Slayer: Year One" -- links to that work); aliases only as
                  a low tier (the alias table holds character and place names)

Tiers -- only high and medium are exported (decision 1, docs/dnb-design.md):

    high       an official key matches, and exactly one of the matching works shares an author
    medium     an official key matches exactly one work and one side has no creator data at
               all (both sides naming creators, none shared, is a title collision -> low);
               or (prefix) an ORIGINAL title's key of 10+ characters is the START of exactly
               one work's official key and that work shares an author (a truncated romaji) --
               unless the original title is exactly a same-author work's alias: then it names that
               work (orig-alias+author; 'Meitantei Conan' is Case Closed, not a Conan spin-off).
               German and series titles never take the prefix path: "Detektiv Conan" is the
               start of every Conan spin-off's title
    low        alias-only matches, or an official key that is the start of the DNB key
               (the spin-off shape: "Goblin Slayer! Year one" -> Goblin Slayer) -- review.
               A spin-off whose series statement names the parent franchise ("Bungo Stray
               Dogs: dead apple") still links to the parent at high/medium: a German subtitle
               looks the same ("Hell Mode. Unterforderter Hardcore-Gamer ..."), and capping
               that shape sent three correct lines to review for none caught (2026-09-24)
    ambiguous  several works and nothing to choose between them -- review. When several
               works answer, the one whose title IS the line's own title proper is chosen
               (own-title): high with author evidence, else medium
    none       nothing matched
"""
import collections, json, re, sqlite3, unicodedata

MIN_KEY = 3
MIN_HANGUL_KEY = 2              # a key of Hangul syllables only (docs/krcn-design.md §10)
HANGUL_ONLY = re.compile("[가-힣]+")
MIN_PREFIX = 10
LIST_PREFIX = re.compile(r"^(List of|Liste des|Liste der) .*? (chapters|volumes|chapitres|tomes|light novels|"
                         r"Bände|Kapitel) (of|de|du|des|d'|von) ", re.I)
WD_BRACKET = re.compile(r"\s*\([^()]*\)\s*$")     # 'Der Hafen (Manga)': a German Wikipedia title's disambiguator
KRCN_MEDIA = ("manhwa", "manhua", "webtoon")
NOVEL_MEDIA = ("light_novel", "novel")
KRCN_MARKETS = ("KR", "CN", "TW")
# A release line that is not purely a library line: a Wikipedia claim (a DE Wikipedia line merged
# with DNB claims still counts), or no claim from a library source (a correction-created line)
NON_LIBRARY_LINE = ("(id IN (SELECT entity_id FROM claim WHERE entity='release_line' AND source='wikipedia') "
                    "OR id NOT IN (SELECT entity_id FROM claim WHERE entity='release_line' "
                    "AND source IN ('dnb','loc','bnf')))")


def medium_family(medium):
    """'novel' for a light novel / novel line, 'comic' for any other (manga, manhwa, manhua)."""
    return "novel" if medium in NOVEL_MEDIA else "comic"


def fold(s, strip_vol=True):
    s = (s or "").replace("\x98", "").replace("\x9c", "")
    s = unicodedata.normalize("NFKC", s)
    s = s.replace("×", "x").replace("&", " and ")
    # NFD splits kana voicing marks off (dropped, as always) and Hangul syllables into conjoining
    # jamo; NFC AFTER the strip puts the syllables back (docs/krcn-design.md §10). Once the marks
    # are gone nothing else in a string composes, so a string without Hangul folds byte for byte
    # as before -- tier0/krcn_replay.py fold-gate checks it over every catalogue and DNB string.
    s = unicodedata.normalize("NFC", "".join(c for c in unicodedata.normalize("NFD", s)
                                              if not unicodedata.combining(c)))
    s = s.lower().strip()
    s = re.sub(r"^the\s+", "", s)                  # 'The Dungeon of Black Company' = 'Dungeon of ...'
    if strip_vol:
        s = re.sub(r"\b(vol(ume)?|band|bd|tome|nr)\.?\s*\d+.*$", "", s)
        s = re.sub(r"[\s,.:;\-–]*\d{1,3}\.?\s*$", "", s)
    s = re.sub(r"\bwo\b", "o", s)
    s = s.replace("ou", "o").replace("oo", "o").replace("uu", "u")
    s = re.sub(r"\(.*?\)", " ", s)
    return re.sub("[^0-9a-z぀-ヿ一-鿿가-힣]+", "", s)


def key_ok(k):
    """Long enough to link on: MIN_KEY characters, or MIN_HANGUL_KEY for a key made only of Hangul
    syllables (two-syllable Korean titles are common). Exact-equality lookups only: the prefix
    paths need MIN_PREFIX, and the KR/CN containment guard (tier0/build_krcn.py) 5 characters.
    Kana/CJK and Latin keys keep MIN_KEY, so no Japanese key changes."""
    return len(k) >= MIN_KEY or (len(k) >= MIN_HANGUL_KEY and HANGUL_ONLY.fullmatch(k) is not None)


def keys(titles):
    """Every DNB-side key: stripped and unstripped."""
    return {k for t in titles for k in (fold(t), fold(t, False)) if key_ok(k)}


def name_key(n):
    """'Oda, Eiichirō' / 'Eiichiro Oda' -> ('oda', frozenset({'eiichiro', 'oda'})): the family
    name and every token. The family name is the part before a comma ('Last, First', DNB's
    100/700), else the last token ('First Last', 245$c and OpenTome's English names). A pen
    name of one token counts when it has 4+ letters ('Okayado'); shorter ones say too little."""
    n = (n or "").replace("\x98", "").replace("\x9c", "")
    n = re.sub(r"\(.*?\)", " ", n)
    n = re.sub(r"(?<=\w)['’ʼ`-](?=\w)", "", n)          # Shin'ichi = Shinichi, Jean-Luc = JeanLuc

    def toks(x):
        x = "".join(c for c in unicodedata.normalize("NFD", x) if not unicodedata.combining(c)).lower()
        x = x.replace("ou", "o").replace("uu", "u")
        return [t for t in re.split(r"[^a-z]+", x) if t]
    if "," in n:
        last, first_ = n.split(",", 1)
        fam, all_ = toks(last), toks(first_) + toks(last)
    else:
        all_ = toks(n)
        fam = all_[-1:]
    if len(all_) >= 2 or (len(all_) == 1 and len(all_[0]) >= 4):
        return ("".join(fam), frozenset(all_))
    return None


class Index:
    """The OpenTome side, read once from the catalogue being built (Wikipedia-sourced
    lines only: a DNB line never links through another DNB line's name)."""

    def __init__(self, db, every=False):
        """`every`: also the works stage 3f made (tier0/new_series.py)."""
        self.official = collections.defaultdict(set)
        self.alias = collections.defaultdict(set)
        self.authors = collections.defaultdict(set)
        self.author_raw = collections.defaultdict(set)
        self.name = {}
        # works stage 3f made (library works; meta krcn:works_made) are not linked to: a KEEP_DB rerun of 3e
        # after 3f must read the index a fresh build's 3e reads (3f unloads them before its own index)
        try:
            made = set(json.loads((db.execute("SELECT value FROM meta WHERE key='krcn:works_made'").fetchone()
                                   or ["[]"])[0]))
        except sqlite3.OperationalError:
            made = set()
        if every:
            made = set()
        for wid, t in db.execute("SELECT id, primary_title FROM work"):
            if wid in made:
                continue
            self.name[wid] = t
            self._add(self.official, t, wid)
        for wid, t, kind in db.execute("SELECT work_id, title, kind FROM work_title"):
            if wid in made:
                continue
            self._add(self.alias if kind == "alias" else self.official, LIST_PREFIX.sub("", t), wid)
        for wid, field, v in db.execute("""SELECT entity_id, field, value FROM claim WHERE entity='work'
                                           AND field IN ('ja_romaji','ja_kanji','author','illustrator')"""):
            if field in ("author", "illustrator"):
                try:
                    vals = json.loads(v)
                except ValueError:
                    vals = [v]
                for a in vals if isinstance(vals, list) else [vals]:
                    # "Jitakukeibihei (Natsume Akatsuki)": the pen name AND the bracketed name;
                    # "Kunihiko Ikuhara & Seinosuke Ito": two people
                    for n in [x for part in [re.sub(r"\([^()]*\)", " ", str(a))] + re.findall(r"\(([^()]*)\)", str(a))
                              for x in re.split(r"\s*(?:&|;|\band\b|\bund\b|,(?=\s*\S+\s+\S))\s*", part) if x.strip()]:
                        nk = name_key(n)
                        if nk:
                            self.authors[wid].add(nk)
                        # the KR/CN full-name rule reads raw names, short pen names too ('SIU',
                        # which name_key drops); only link(full_names=True) reads author_raw
                        if full_splits(n):
                            self.author_raw[wid].add(n)
            else:
                self._add(self.official, v, wid)
        for wid, v in db.execute("""SELECT rl.work_id, c.value FROM claim c JOIN release_line rl
                                    ON rl.id=c.entity_id WHERE c.entity='release_line'
                                    AND c.field='line_name' AND c.source='wikipedia'"""):
            self._add(self.official, LIST_PREFIX.sub("", v), wid)
        self.official_keys = sorted(self.official)
        # the second authority (tier0/wikidata_names.py): the German names of the work's Wikidata item (a German
        # Wikipedia title also without its bracketed '(Manga)'), and its creators' GND ids. Read only by link()'s
        # last step; never an official key (no answer the catalogue's own titles give moves)
        self.wikidata = collections.defaultdict(set)
        self.gnd = collections.defaultdict(set)
        # ... and not at all while the stage left a title or a person of this build unanswered (meta
        # wikidata_names:unfetched): with one work's answer missing, a name two works share would look like the
        # other's alone
        try:
            self.wikidata_partial = int((db.execute("SELECT value FROM meta WHERE key='wikidata_names:unfetched'")
                                         .fetchone() or ["0"])[0])
        except sqlite3.OperationalError:
            self.wikidata_partial = 0
        for wid, field, v in db.execute("""SELECT entity_id, field, value FROM claim WHERE entity='work'
                                           AND source='wikidata' AND field IN ('wikidata_names','creator_gnd')"""):
            if wid not in self.name or self.wikidata_partial:
                continue
            for x in json.loads(v):
                if field == "creator_gnd":
                    self.gnd[wid].add(x)
                else:
                    for t in {x, WD_BRACKET.sub("", x)}:
                        self._add(self.wikidata, t, wid)
        # the medium families (comic / novel) of each work's own lines, any market, library lines apart: what a
        # set only the second authority places is checked against (build_dnb.hold_wikidata_placed)
        self.media = collections.defaultdict(set)
        for wid, med in db.execute("SELECT work_id, medium FROM release_line WHERE " + NON_LIBRARY_LINE):
            self.media[wid].add(medium_family(med))
        self.created = collections.defaultdict(set)     # add_krcn_work's title and orig keys (3f only)
        self.created_orig = collections.defaultdict(set)    # ... its orig keys alone (equality, any library)
        self.created_titles = collections.defaultdict(set)  # key -> the unfolded titles (whole-word matching)
        # The KR/CN work set (docs/krcn-design.md §10): a manhwa / manhua / webtoon line, or a
        # KR / CN / TW market line (King of Hell, I Love Amy: Korean works tagged 'manga');
        # tier0/build_krcn.py adds the works it creates (add_krcn_work). A JAPANESE work has a
        # JP-market line of a Japanese medium: Ultramarine Magmell's only JP line is its Japanese
        # edition of a Chinese manhua, which does not make it Japanese (ruling P1 of the KR/CN plan).
        self.krcn_works = {w for (w,) in db.execute(
            "SELECT DISTINCT work_id FROM release_line WHERE (medium IN (?,?,?) OR market IN (?,?,?)) AND "
            + NON_LIBRARY_LINE, KRCN_MEDIA + KRCN_MARKETS)}
        self.jp_works = {w for (w,) in db.execute(
            "SELECT DISTINCT work_id FROM release_line WHERE market='JP' AND medium NOT IN (?,?,?) AND "
            + NON_LIBRARY_LINE, KRCN_MEDIA)}
        # The German JP round (build_dnb) sends a German line that links to a Korean / Chinese
        # work -- a manhwa / manhua / webtoon line and NO Japanese line -- to out_of_scope. German
        # editions relayed from the Japanese (041$h jpn: Ultramarine Magmell, Priest) stay out: the
        # KR/CN round does not read the spo=jpn channels either (krcn-design §10). Mixed works (Wind
        # Breaker: Kodansha manga + the Korean webtoon) keep their Japanese side in scope. The WIDER
        # KR/CN set (KR/CN/TW markets too) is NOT used here: it flips the published German King of
        # Hell line (dnb:997592818, a ko-market work tagged manga) to out_of_scope and orphans its id
        # (measured while validating the plan, 2026-09-27) -- plan ruling P1.
        # None of the three sets reads a library line (NON_LIBRARY_LINE: every claim from dnb / loc
        # / bnf): a DE manhwa line stage 3f loads onto King of Hell must not move its published
        # German JP-round line to out_of_scope on a rerun of 3e.
        krcn_media = {w for (w,) in db.execute(
            "SELECT DISTINCT work_id FROM release_line WHERE medium IN (?,?,?) AND " + NON_LIBRARY_LINE, KRCN_MEDIA)}
        self.out_of_scope = krcn_media - self.jp_works

    def add_krcn_work(self, w, titles=(), orig=()):
        """A work build_krcn creates joins the KR/CN work set (the KR/CN linker's guards). Its title
        and romanised original (`orig`) keys go to `created`, the orig keys also to `created_orig`, and
        each key's unfolded titles to `created_titles` -- read only by build_krcn's containment guard, so
        works created in one build guard each other; never linked to (official / alias are untouched)."""
        self.krcn_works.add(w)
        for t in list(titles) + list(orig):
            self._add(self.created, t, w)
            k = fold(t, False)
            if key_ok(k):
                self.created_titles[k].add(t)
        for t in orig:
            self._add(self.created_orig, t, w)

    def jp_guard(self, w):
        """A KR/CN line's best candidate is a Japanese work with no KR/CN line: review, never a
        link (DNB 'Ouroboros', papertoons, linked at medium to the Japanese Ouroboros in the spike)."""
        return w in self.jp_works and w not in self.krcn_works

    @staticmethod
    def _add(table, title, wid):
        k = fold(title, False)
        if key_ok(k):
            table[k].add(wid)


def _romaji(t):
    """One romanisation for a name token: ō/ou/oh/oo -> o, uu -> u, Hepburn vs Kunrei
    (tsu/tu, shi/si, chi/ti, ji/zi, fu/hu), doubled letters single ('Kohske' = 'Kōsuke'
    within one edit)."""
    for a, b in (("ou", "o"), ("oh", "o"), ("oo", "o"), ("uu", "u"), ("tsu", "tu"), ("shi", "si"),
                 ("chi", "ti"), ("ji", "zi"), ("fu", "hu")):
        t = t.replace(a, b)
    return re.sub(r"(.)\1", r"\1", t)


def _near(a, b, min_len=5):
    """Equal, or one edit apart when both have min_len+ letters."""
    if a == b:
        return True
    if min(len(a), len(b)) < min_len or abs(len(a) - len(b)) > 1:
        return False
    d = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        prev, d[0] = d[0], i
        for j, cb in enumerate(b, 1):
            prev, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, prev + (ca != cb))
    return d[-1] <= 1


def same_person(p, q):
    """Two names (family, tokens) plausibly name the same person: the joined names agree in
    either order ('Yayoisō' = 'Sō Yayoi', 'Oda Eiichiro' = 'Eiichiro Oda'), or one side's FAMILY
    name (4+ letters) agrees within one edit with a token of the other after romanisation folding
    ('Hayashida, Kyū' = 'Q Hayashida', 'Umino, Chika' = 'Chica Umino', 'Kōsuke' = 'Kohske').
    A shared GIVEN name is not enough: 'Sakamoto, Akira' is not Akira Toriyama."""
    (pf, pt), (qf, qt) = p, q
    P, Q = [_romaji(t) for t in sorted(pt)], [_romaji(t) for t in sorted(qt)]
    if "".join(sorted(P)) == "".join(sorted(Q)) or "".join(P) in ("".join(Q), "".join(reversed(Q))):
        return True

    def fam_in(f, toks):             # the length gates read the UNfolded spelling ('Umezz')
        return len(f) >= 4 and any(_romaji(f) == _romaji(t) or
                                   (min(len(f), len(t)) >= 5 and _near(_romaji(f), _romaji(t), 0))
                                   for t in toks)
    return fam_in(pf, qt) or fam_in(qf, pt)


def full_splits(n):
    """A KR/CN creator's name as its possible (family, given) splits: diacritics stripped,
    lowercased, a bracketed studio dropped, hyphens and spaces inside the given name removed.
    'Park, Jin-hwan' -> {('park', 'jinhwan')}; 'Park Jin Hwan' -> {('park', 'jinhwan'),
    ('hwan', 'parkjin'), ('parkjinhwan', '')} (family first or last, or one joined pen name);
    'Chu-Gong' -> {('chugong', '')}, so 'Chu Gong' = 'Chugong'."""
    n = re.sub(r"\(.*?\)", " ", (n or "").replace("\x98", "").replace("\x9c", ""))
    n = "".join(c for c in unicodedata.normalize("NFD", n) if not unicodedata.combining(c)).lower()
    n = re.sub(r"(?<=[a-z])[-‐'’](?=[a-z])", "", n)
    if "," in n:
        last, first_ = n.split(",", 1)
        fam, given = "".join(re.findall(r"[a-z]+", last)), "".join(re.findall(r"[a-z]+", first_))
        return {(fam, given)} if fam else set()
    toks = re.findall(r"[a-z]+", n)
    if not toks:
        return set()
    if len(toks) == 1:
        return {(toks[0], "")}
    return {(toks[0], "".join(toks[1:])), (toks[-1], "".join(toks[:-1])), ("".join(toks), "")}


def same_full(a, b):
    """The KR/CN author rule (krcn-design §10): the WHOLE name agrees. A shared family name is not a
    person -- Park, Zhang, Wang and Kim would otherwise pass same_person's family-name test."""
    return bool(full_splits(a) & full_splits(b))


def _shared(idx, w, auth, full=False):
    if full:
        return sum(1 for a in auth if any(same_full(a, b) for b in idx.author_raw.get(w, ())))
    return sum(1 for a in auth if any(same_person(a, b) for b in idx.authors.get(w, ())))


def _author_match(idx, works, auth, full=False):
    """The works sharing the MOST creators with the line (a spin-off novel credits the
    original author once and its own writers twice: One Piece: Heroines, not One Piece)."""
    score = {w: _shared(idx, w, auth, full) for w in works}
    best = max(score.values(), default=0)
    return {w for w, n in score.items() if n and n == best}


def _authors_disagree(idx, w, auth, full=False):
    """Both sides name creators and none of them is the same person -- a title collision
    (Uzumaki by Kishimoto is not Ito's Uzumaki), not a missing credit."""
    theirs = idx.author_raw.get(w) if full else idx.authors.get(w)
    return bool(auth) and bool(theirs) and not _shared(idx, w, auth, full)


def _prefixed(idx, k):
    """Works with an official key that STARTS with k (k itself excluded)."""
    import bisect
    out = set()
    i = bisect.bisect_left(idx.official_keys, k)
    while i < len(idx.official_keys) and idx.official_keys[i].startswith(k):
        if idx.official_keys[i] != k:
            out |= idx.official[idx.official_keys[i]]
        i += 1
    return out


def link(idx, titles, authors, orig=(), name=None, full_names=False, gnd=(), wikidata=False):
    """titles: every DNB-side title string of the line; orig: its original titles (240, 246,
    245$b '='), a subset of titles; name: the line's own title proper; authors: raw
    creator names; wikidata: also try the second authority as the last step (the German JP
    round asks; the Korean / Chinese round does not), with gnd the GND ids of the line's creators.
    -> (tier, work_id | None, candidates (sorted list), via)"""
    if full_names:
        auth = list(dict.fromkeys(a for a in authors if full_splits(a)))
    else:
        auth = {nk for nk in (name_key(a) for a in authors) if nk}
    ks = keys(titles)
    off = set().union(*[idx.official.get(k, set()) for k in ks]) if ks else set()
    ali = set().union(*[idx.alias.get(k, set()) for k in ks]) if ks else set()
    if off:
        wa = _author_match(idx, off, auth, full_names)
        # Several works answer: the one whose title IS the line's own title proper wins -- a
        # series statement or original title names the franchise ("Shaman King", credited
        # to the same creator) while the title proper names the spin-off ("Shaman king the
        # super star"). High when the author backs it too, else medium.
        if len(off) > 1 and name:
            for k in (fold(name, False), fold(name)):
                exact = off & idx.official.get(k, set())
                if len(exact) == 1:
                    w = next(iter(exact))
                    if w in wa:
                        return "high", w, sorted(off), "own-title"
                    if _authors_disagree(idx, w, auth, full_names):
                        return "low", w, sorted(off), "own-title, authors differ"
                    return "medium", w, sorted(off), "own-title"
                if exact:
                    break
        if len(wa) == 1:
            return "high", next(iter(wa)), sorted(off), "title+author"
        if len(off) == 1:
            w = next(iter(off))
            if _authors_disagree(idx, w, auth, full_names):
                return "low", w, sorted(off), "title, authors differ"
            return "medium", w, sorted(off), "title"
        pool = wa or off
        return "ambiguous", None, sorted(pool), "title+author" if wa else "title"
    # a truncated original title (a long romaji the DNB record cuts short), author required
    pre = set()
    for k in keys(orig):
        if len(k) >= MIN_PREFIX:
            pre |= _prefixed(idx, k)
    wa = _author_match(idx, pre, auth, full_names)
    if len(wa) == 1:
        # An original title that IS a same-author work's alias is that work's name, not a truncated
        # spin-off title: 'Meitantei Conan' begins the Police Academy and Zero's Tea Time romaji, while
        # Case Closed spells its romaji 'Meitantei Konan' and holds 'Meitantei Conan' as an alias
        named = set().union(*[idx.alias.get(k, set()) for k in keys(orig)])
        wn = _author_match(idx, named, auth, full_names)
        if len(wn) == 1 and wn != wa:
            return "medium", next(iter(wn)), sorted(pre | wn), "orig-alias+author"
        return "medium", next(iter(wa)), sorted(pre), "prefix+author"
    ali -= off
    if ali:
        wa = _author_match(idx, ali, auth, full_names)
        pick = wa if wa else ali
        if len(pick) == 1:
            return "low", next(iter(pick)), sorted(ali), "alias" + ("+author" if wa else "")
        return "ambiguous", None, sorted(pick), "alias"
    # an official title that is the start of the DNB title: a spin-off or a sub-series
    rev = set()
    for k in ks:
        for n in range(len(k) - 1, MIN_PREFIX - 1, -1):
            rev |= idx.official.get(k[:n], set())
    wa = _author_match(idx, rev, auth, full_names)
    if len(wa) == 1:
        return "low", next(iter(wa)), sorted(rev), "spinoff+author"
    # Nothing in the catalogue's own titles: the second authority. A name Wikidata's item for a work carries is
    # that work's name here only with a creator behind it -- the library's id for the person (GND), or the name --
    # and only when exactly one work is backed (2026-12-07: of the 968 lines placed by their ISBNs that such a name
    # reaches, 967 sit on the work it names; 37 held-back lines find their work, each read by hand: all right)
    wd = set().union(*[idx.wikidata.get(k, set()) for k in ks]) if wikidata and ks else set()
    if wd:
        by_id = {w for w in wd if idx.gnd.get(w, set()) & set(gnd)}
        backed = by_id | _author_match(idx, wd, auth, full_names)
        if len(backed) == 1:
            w = next(iter(backed))
            return "medium", w, sorted(wd), "wikidata+gnd" if w in by_id else "wikidata+author"
    return "none", None, [], None
