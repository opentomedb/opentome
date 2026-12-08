"""The French national library as a witness against an article's ISBN (2026-12-07).

A French volume takes its ISBN from a Wikipedia row. Some rows carry another book's ISBN: King of Thorn 3 had a
"Venus versus Virus" volume's, Toriko 17 had "Moonlight Act" 10's, and a row copied down carries its neighbour's.
The BnF record the enrichment already fetches for each ISBN (tier1/enrich_more.py enrich_bnf, one cached SRU
answer per ISBN) says which book the ISBN is: its set (461 $0 / $t), title (200 $a), number (200 $h), authors
(700-702) and year (100). This module reads those and names the volumes whose record is another book's. It only
ever REFUTES: the ISBN is held (tier2/sanity.py rule D), nothing is written in its place.

The rule is the outcome of a two-round review (2026-12-07). A line's HOME is a set titled like the work; failing
that, a set holding three or more of its recorded volumes and more than half of them. A volume is refuted as
another series' book when
  - the line has a home, the record is outside it, and its own set holds fewer than two volumes of the line;
  - neither its set title nor its own title matches a title of the work or continues the home set's title; and
  - its authors are known and share no name with the authors of the home set's records.
Without a home it is refuted only when its set or title IS a title of another catalogue work, matches no title
of this work, and its authors are known and share no name with the work's.
A volume is refuted as another VOLUME's ISBN when its record sits in the home (or, set-less, is titled like the
work) and numbers it as a different row of the line that carries the same ISBN: one ISBN on two rows, and the
record says whose it is (rule B alone keeps it on the lower row; six of the first six the library decided were
the higher row's). Two rows carrying each other's ISBN are both refuted. Only when at least two records agree
with their rows and every disagreement in the line is of those two shapes, and not when the record's year is the
row's own and not the other row's: then the record's number is the likelier typo. A lone ISBN the record numbers
differently is left alone -- a library typo and a wrong row look the same (Cage of Eden 3 is recorded as
"Vol. 2" beside the real volume 2; the two other typos seen, 15 as 115 and 9 as 49, name no row at all).
"""
import collections, datetime, json, re, unicodedata
import xml.etree.ElementTree as ET

NS = {"x": "info:lc/xmlns/marcxchange-v2"}
NOW = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
STEM = 8                    # one title continues another only from this many characters
HOME_MAJORITY = 3           # a set not titled like the work is the home from this many volumes (and more than half)
MIN_AGREEING = 2            # records that agree with their row, before one that does not is believed
_NUMBER = re.compile(r"^(?:vol(?:ume)?\.?|tome|t\.|n[o°]\.?)?\s*0*(\d+)$", re.I)


def norm(s):
    """Accents folded, lower case, runs of anything else as one space."""
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(ch for ch in s if not unicodedata.combining(ch)).lower().replace("œ", "oe").replace("&", " and ")
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def number_of(h, v=None):
    """The volume number a record gives: 200 $h ('Vol. 12'), else 461 $v. None when $h is not one plain number
    ('Vol. 1-2', 'Saison 2, vol. 3') or the two disagree ('vol. 115' in set position 15)."""
    def one(x):
        m = _NUMBER.match((x or "").strip())
        return int(m.group(1)) if m else None
    nh, nv = one(h), one(v)
    if h and h.strip():
        return nh if nh is not None and nv in (None, nh) else None
    return nv


def parse_record(xml_text, isbn):
    """One cached SRU answer -> the record's fields, None when there is no record in it."""
    if not xml_text:
        return None
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return None
    rec = root.find(".//x:record", NS)
    if rec is None:
        return None
    f = collections.defaultdict(list)
    for df in rec.findall(".//x:datafield", NS):
        tag = df.get("tag")
        subs = {}
        for s in df.findall("x:subfield", NS):
            if s.text and s.get("code") not in subs:
                subs[s.get("code")] = s.text.strip()
        f[tag].append(subs)
    first = lambda tag, code: next((d[code] for d in f[tag] if d.get(code)), None)
    digits = lambda x: re.sub(r"[^0-9Xx]", "", x or "")
    set_id, set_title = first("461", "0"), first("461", "t")
    if not set_id and norm(set_title):
        set_id = "t:" + norm(set_title)
    year = (first("100", "a") or "")[9:13]
    if not (len(year) == 4 and year.isdigit()):
        m = re.search(r"(?<!\d)(1[89]\d\d|20\d\d)(?!\d)", " ".join(filter(None, (first("210", "d"), first("214", "d")))))
        year = m.group(1) if m else None
    authors = [norm("%s %s" % (d.get("a", ""), d.get("b", ""))) for tag in ("700", "701", "702") for d in f[tag]]
    h = first("200", "h")
    return {"ark": rec.get("id") or "", "own": digits(isbn) in {digits(d.get("a")) for d in f["010"]},
            "set_id": set_id, "set_title": set_title, "title": first("200", "a"), "number": number_of(h, first("461", "v")),
            "authors": [a for a in authors if a], "year": year, "h": h, "extent": first("215", "a")}


def _continues(a, b):
    a, b = sorted((a, b), key=len)
    return len(a) >= STEM and (" " + a + " ") in (" " + b + " ")


def match(title, titles):
    """A record's title against normalized titles: equal, or one continues the other on a word boundary."""
    t = norm(title)
    return bool(t) and any(t == k or _continues(t, k) for k in titles)


def _names(authors):
    return {t for a in authors for t in a.split() if len(t) >= 3}


def judge(vols, titles, authors, foreign=(), majority=HOME_MAJORITY):
    """vols: every volume of ONE French line, {"id", "number", "isbn", "year" (of the row's date), "rec" (its
    ISBN's parsed record, None without one)}. titles: normalized titles of the work. authors: name words of the
    work's authors (empty: unknown). foreign: normalized titles of OTHER catalogue works, a set or a predicate.
    -> {volume id: 'series:<that series>' | 'number:<the volume it is>'}."""
    is_foreign = foreign if callable(foreign) else (lambda t: t in foreign)
    recs = [v for v in vols if v.get("rec") and v["rec"]["own"]]
    fam = collections.Counter(v["rec"]["set_id"] for v in recs if v["rec"]["set_id"])
    fam_title = {v["rec"]["set_id"]: v["rec"]["set_title"] for v in recs if v["rec"]["set_id"]}
    home = {s for s in fam if match(fam_title[s], titles)}
    if not home and majority:
        home = {s for s, n in fam.items() if n >= majority and 2 * n > len(recs)}
    known = set(titles) | {norm(fam_title[s]) for s in home} - {""}
    home_authors = _names(a for v in recs if v["rec"]["set_id"] in home for a in v["rec"]["authors"])
    out = {}
    for v in recs:
        r, s = v["rec"], v["rec"]["set_id"]
        if s in home or match(r["set_title"], known) or match(r["title"], known):
            continue
        theirs = _names(r["authors"])
        if home:
            if (s and fam[s] >= 2) or not theirs or not home_authors or theirs & home_authors:
                continue
        elif not any(is_foreign(t) for t in {norm(r["set_title"]), norm(r["title"])} - {""}) \
                or not theirs or not authors or theirs & set(authors):
            continue
        out[v["id"]] = "series:" + (r["set_title"] or r["title"] or "")

    # the same series, another volume's ISBN: one ISBN on two rows (the record says whose it is), or two rows
    # carrying each other's. A lone ISBN the record numbers differently is left alone: a library typo and a wrong
    # row look the same (Cage of Eden 3, recorded as "Vol. 2" beside the real volume 2).
    rows = {int(v["number"]): v for v in vols if str(v["number"]).isdigit()}
    same = [v for v in recs if v["id"] not in out and str(v["number"]).isdigit() and v["rec"]["number"] is not None
            and (v["rec"]["set_id"] in home or (not v["rec"]["set_id"] and match(v["rec"]["title"], known)))]
    off = {v["id"]: v for v in same if v["rec"]["number"] != int(v["number"])}
    named = {}
    for v in off.values():
        other = rows.get(v["rec"]["number"])
        if other is not None and (other["isbn"] == v["isbn"]
                                  or (other["id"] in off and other["rec"]["number"] == int(v["number"]))):
            named[v["id"]] = other
    if off and len(named) == len(off) and len(same) - len(off) >= MIN_AGREEING:
        for v in off.values():
            year = v["rec"]["year"]
            if year and year == v.get("year") and named[v["id"]].get("year") != year:
                continue                                     # the record's year is this row's own: its number is the typo
            out[v["id"]] = "number:%d" % v["rec"]["number"]
    return out


def refute(db, records, verbose=True):
    """records: {volume id: parse_record's answer} for the French volumes the enrichment looked up (article-born:
    a library-born line's ISBN is the library's own). Judges every French line and records each refuted ISBN as an
    `isbn_refuted` claim, '<isbn>|<reason>', its source_url the record. -> {volume id: (isbn, reason, ark)}."""
    title_works = collections.defaultdict(set)
    for wid, t in db.execute("SELECT id, primary_title FROM work UNION SELECT work_id, title FROM work_title"):
        if norm(t):
            title_works[norm(t)].add(wid)
    line_names = collections.defaultdict(set)                # work -> its lines' names, with and without a qualifier
    for wid, name in db.execute("""SELECT rl.work_id, c.value FROM claim c JOIN release_line rl ON rl.id=c.entity_id
                                   WHERE c.entity='release_line' AND c.field='line_name'"""):
        line_names[wid] |= {norm(name), norm(re.sub(r"\s*\([^()]*\)\s*$", "", name or ""))} - {""}
    work_authors = collections.defaultdict(set)
    for wid, val in db.execute("SELECT entity_id, value FROM claim WHERE entity='work' AND field IN ('author','illustrator')"):
        try:
            names = json.loads(val)
        except ValueError:
            names = [val]
        work_authors[wid] |= _names(norm(str(n)) for n in (names if isinstance(names, list) else [names]))
    titles_of = collections.defaultdict(set)
    for t, ws in title_works.items():
        for w in ws:
            titles_of[w].add(t)
    lines = collections.defaultdict(list)
    work_of = {}
    for rid, wid, vid, num, isbn, date in db.execute("""SELECT rl.id, rl.work_id, v.id, v.number, v.isbn13, v.release_date
            FROM volume v JOIN release_line rl ON rl.id=v.release_line_id WHERE rl.market='FR'"""):
        work_of[rid] = wid
        lines[rid].append({"id": vid, "number": num, "isbn": isbn, "year": (date or "")[:4] or None,
                           "rec": records.get(vid) if isbn else None})
    out = {}
    for rid in sorted(lines):
        if not any(v["rec"] for v in lines[rid]):
            continue
        wid = work_of[rid]
        res = judge(lines[rid], titles_of[wid] | line_names[wid], work_authors[wid],
                    foreign=lambda t, wid=wid: bool(title_works.get(t, set()) - {wid}))
        for v in lines[rid]:
            if v["id"] in res:
                out[v["id"]] = (v["isbn"], res[v["id"]], v["rec"]["ark"])
    for vid, (isbn, reason, ark) in out.items():
        db.execute("""INSERT OR REPLACE INTO claim(entity,entity_id,field,value,source,source_url,licence,retrieved_at,via)
                      VALUES('volume',?,'isbn_refuted',?,'opentome',?,'open',?,'')""",
                   (vid, "%s|%s" % (isbn, reason), "https://catalogue.bnf.fr/" + ark if ark else None, NOW))
    if verbose:
        kinds = collections.Counter(r.split(":")[0] for _, r, _ in out.values())
        print("  BnF witness: %d ISBNs refuted (another series' book %d, another volume's %d)"
              % (len(out), kinds["series"], kinds["number"]), flush=True)
    return out
