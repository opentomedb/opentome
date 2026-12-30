"""Print titles from Penguin Random House's title data service, for stage 3g (docs/release-lists-design.md §9).

Penguin Random House sells the English print volumes of Kodansha, Seven Seas, Square Enix, Tokyopop and others, and
offers their title data through an official interface to holders of a key (https://developer.penguinrandomhouse.com).
This module asks it for the print titles of the divisions in the stage's table, once a week, and turns each numbered
title into the row tier0/release_lists.py reads: series name, volume number, ISBN, on-sale day, page count.

Kept: plain facts (`facts`). Never kept, not even in the cache: descriptions, prices, covers, links to them, and the
key. The key comes from the environment (PRH_API_KEY). Without one the kept copy is read; without a kept copy the
stage simply has no such source, so a contributor can build without a key.
"""
import collections
import datetime
import http.client
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

import isbn as I
import release_lists as R

SERVICE = "https://api.penguinrandomhouse.com/resources/v2/title/domains/PRH.US/titles"
PAGE_OF = "https://www.penguinrandomhouse.com"
FILES = ("titles.json",)
PAUSE = 1.2                     # seconds between two requests: about 20 a week
PAGES = (20, 2000)              # export/to_mangarr.py exports a page count in this range only

MEDIUM = r"(?P<medium>\s\((?:manga|light novel|novel|manhwa|manhua)\))?"
MARKED = re.compile(r"(?P<name>.+?)[,:]?\s+vol(?:ume|\.)?\s*(?P<n>\d{1,3}(?:\.\d)?)" + MEDIUM + r"(?P<sub>:\s.+)?", re.I)
BARE = re.compile(r"(?P<name>.+?)[,:]?\s+(?P<n>\d{1,3})" + MEDIUM, re.I)
# another edition of a volume, or several volumes in one: never the line's volume of that number
NOT_A_VOLUME = re.compile(r"\b(?:special|limited|exclusive|variant) edition\b|\bexclusive\b|\bvariant\b|\bbox(?:ed)? set\b|"
                          r"\bslipcase\b|\(vol", re.I)

# the author line: "Written by A; Illustrated by B", "Written and illustrated by A. Translated by C.", "A; Art by B"
_ROLE = (r"(?:written|writer|illustrat|stor(?:y|ies)|art\b|drawn|creat|supervis|manga\b|script|compos|adapt|based\b|original|"
         r"concept|character|cover|colou?r|letter|translat|edit|foreword|introduction|preface|afterword|photograph|graffiti|"
         r"publish|contribut|organi[sz]|research|additional|produc)[^;.,]*?\bby")
ROLE = re.compile(r"(?P<role>%s)\s+(?P<names>.+)" % _ROLE, re.I)
ROLE_AHEAD = re.compile(r"\s*;\s*|(?:^|[.,]\s*|\s+(?:and|with)\s+)(?=%s\s)" % _ROLE, re.I)
ROLE_WORDS = re.compile(r"(?:(?:cover|lettered|original|story|stories|art|script|concepts?|characters?|designs?|illustrations?|manga|written|"
                        r"illustrated|created|drawn|translated|edited|colou?red|and|with|by|&)\s*)+", re.I)
# who did not make the work
OTHER_ROLE = re.compile(r"cover|colou?r|letter|translat|edit|foreword|introduction|preface|afterword|photograph|graffiti|"
                        r"publish|contribut|organi[sz]|research|additional|produc", re.I)
# "Written and illustrated: A. Translated: B" is "... by A. ... by B"; "A: creator, writer" is A, "C: translator" nobody
ROLE_COLON = re.compile(r"\b((?:written|illustrated|created|drawn|translated|lettered|edited|colou?red|story|art|cover)"
                        r"(?: (?:and|&) [a-z]+)?):\s+", re.I)
_NOUN = r"(?:creator|writer|illustrator|artist|author|translator|editor|letterer|colou?rist|designer)"
NAME_COLON = re.compile(r"([^:;]+):\s*(%s(?:(?:,\s*|\s+(?:and|&)\s+)%s)*)(?=[;.]|$)" % (_NOUN, _NOUN), re.I)


def makers(line, sort=None):
    """The people who made the work, from the service's author line and its sort field: writers and artists, never a
    translator, a letterer or a cover artist. A line that names only such or only an artist leaves the writer to the
    sort field ("Cover art by C; Illustrated by B", sorted by "A"), which often holds a surname alone."""
    out, writer, before = [], False, ""
    line = ROLE_COLON.sub(r"\1 by ", " ".join((line or "").split()))
    line = NAME_COLON.sub(lambda m: m.group(1) if re.search(r"(?i)creator|writer|illustrator|artist|author", m.group(2)) else "", line)
    for part in ROLE_AHEAD.split(line):
        m = ROLE.fullmatch(part.strip(" .,"))
        if not m and ROLE_WORDS.fullmatch(part.strip()):
            before = part               # "Story and Art by A" comes apart at "Art by A"
            continue
        role, names = (before + " " + m.group("role"), m.group("names")) if m else ("", re.sub(r"(?i)^by\s+", "", part))
        before = ""
        if m and OTHER_ROLE.search(m.group("role")):
            continue
        for n in re.split(r"\s*,\s*(?:and\s+)?|\s+(?:and|&|x)\s+", names):
            n = n.strip(" .,")
            if n and n not in out and not re.match(r"(?i)(?:and )?(?:written|drawn|lettered|created|illustrated)\b", n):
                out.append(n)
                writer = writer or not re.match(r"(?i)\s*(?:illustrat|art\b|drawn|character)", role)
    sort = " ".join((sort or "").split())
    if sort and not writer and not any(sort.casefold() in n.casefold() for n in out):
        out.append(sort)
    return out


def facts(t):
    """What is kept of a title: plain facts, by name. Everything else the service answers is dropped here."""
    page = t.get("seoFriendlyUrl") or ""
    return {"isbn": str(t.get("isbn") or ""), "title": t.get("title"), "number": t.get("seriesNumber"),
            "onsale": t.get("onsale"), "pages": t.get("pages"), "format": (t.get("format") or {}).get("description"),
            "imprint": (t.get("imprint") or {}).get("description"), "language": t.get("language"),
            "kind": t.get("graphicCategory"), "authors": makers(t.get("author"), t.get("sortByAuthor")),
            "url": PAGE_OF + page if re.fullmatch(r"/books/[^?#\s]+", page) else None}


def split(title, number):
    """A title -> (series name, volume number) or None. `number`: the service's own series number.

    'Ember Vale Vol. 3' says it is a volume. 'Ember Vale 3' counts only when the service gives the same number (a
    title can end in a number of its own). A spelled-out number wins over the service's, which counts through a
    franchise ('Year 2 Vol. 3' as 9); with a subtitle behind it both must agree."""
    s = " ".join((title or "").split())
    if NOT_A_VOLUME.search(s):
        return None
    m = MARKED.fullmatch(s)
    if m:
        n, sub = R.number(m.group("n")), m.group("sub")
        if n is None or (sub and (number is None or float(number) != float(n) or re.match(r":\s*part\s+\d", sub, re.I))):
            return None
    else:
        m = BARE.fullmatch(s)
        n = R.number(m.group("n")) if m else None
        if n is None or number is None or float(number) != float(n):
            return None
    return m.group("name") + (m.group("medium") or ""), n


def read_rows(titles, read_on=None):
    """-> (rows as release_lists.read_rows returns them, plus `pages`; {reason: titles left out}). `read_on`: the day
    the service was asked (default today). A page count announced before the book is printed is a plan, often a round
    one, and stays one however old the kept copy gets: only a book out by that day has a count."""
    today = datetime.date.today()
    read_on = read_on or today.isoformat()
    horizon = (today + datetime.timedelta(days=R.MAX_AHEAD)).isoformat()
    rows, skipped = [], collections.Counter()
    for t in titles:
        name = split(t["title"], t["number"])
        isbn, day = R._isbn(t["isbn"]), R._day(t["onsale"])
        reason = ("language" if t["language"] != "E" else "no_number" if name is None else "bad_isbn" if isbn is None
                  else "foreign_isbn" if I.isbn_market(isbn) != "EN" else "no_date" if day is None
                  else "too_far" if day > horizon else "no_page" if not t["url"] else None)
        if reason:
            skipped[reason] += 1
            continue
        pages = t["pages"] if t["pages"] and PAGES[0] <= t["pages"] <= PAGES[1] and day <= read_on else None
        rows.append({"series": "", "url": t["url"], "publisher": t["imprint"] or "", "title": name[0], "number": name[1],
                     "format": t["format"], "isbn": isbn, "date": day, "pages": pages})
    return rows, skipped


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """The key is part of the address: it goes to the service and nowhere the service points."""
    def redirect_request(self, *a):
        return None


OPENER = urllib.request.build_opener(_NoRedirect)


def _get(params, key):
    """One request -> the decoded answer. No error of it names the address: the key is part of it (the service takes
    the key only there)."""
    url = SERVICE + "?" + urllib.parse.urlencode(list(params) + [("api_key", key)], doseq=True)
    try:
        with OPENER.open(urllib.request.Request(url, headers={"User-Agent": R.UA}), timeout=90) as r:
            return json.loads(r.read().decode("utf8"))
    except urllib.error.HTTPError as e:
        raise RuntimeError("HTTP %d" % e.code) from None
    except (OSError, ValueError, http.client.HTTPException) as e:
        raise RuntimeError(type(e).__name__) from None


def fetch(name, cfg, cache=None, get=None, now=None, key=None, offline=None, refresh_days=None, pause=PAUSE):
    """The divisions' print titles -> {"titles": [facts], "sha256", "fetched", "stale", "why"} under the rules of
    release_lists.keep(): a kept copy is replaced only by a complete, plausible answer. None without a key and
    without a kept copy."""
    key = os.environ.get("PRH_API_KEY", "").strip() if key is None else key
    get = get or _get

    def ask():
        if not key:
            raise RuntimeError("no key in PRH_API_KEY")
        out = {}
        try:
            for division in sorted(cfg["divisions"]):
                read, start, total = {}, 0, None
                while total is None or start < total:
                    if out or read:
                        time.sleep(pause)
                    d = get([("divisionCode", division), ("formatFamily", ("Paperback", "Hardcover")), ("rows", cfg["page"]),
                             ("start", start), ("sort", "onsale"), ("dir", "asc"), ("suppressLinks", "true")], key)
                    got, before, total = d["data"]["titles"], total, int(d["recordCount"])
                    read.update((f["isbn"], f) for f in map(facts, got))
                    start += len(got)
                    if not got or before not in (None, total) or (len(got) < cfg["page"] and start < total):
                        raise RuntimeError("division %s: %d of %d titles" % (division, start, total))
                # thousands of titles share an on-sale day, the only order there is: books that changed places
                # between two pages are read twice, and others never
                if len(read) != total:
                    raise RuntimeError("division %s: %d different titles of %d" % (division, len(read), total))
                out.update(read)
        except Exception as e:
            raise RuntimeError(("%s" % e or type(e).__name__).replace(key, "[key]")) from None
        return {FILES[0]: json.dumps([out[i] for i in sorted(out)], ensure_ascii=False).encode("utf8")}

    usable = lambda text: len(read_rows(json.loads(text[FILES[0]]))[0])
    have = R.kept(name, FILES, cache)
    if not key and have is None:
        return None
    if key and have and any("authors" not in t for t in json.loads(have["text"][FILES[0]])):
        refresh_days = 0                # kept before the authors were read: ask now, whatever its age
    got = R.keep(name, FILES, ask, usable, cfg.get("min_rows", 1), cache, now, offline, refresh_days)
    return dict(got, titles=json.loads(got.pop("text")[FILES[0]]))
