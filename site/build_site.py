#!/usr/bin/env python3
"""Generate the opentomedb.com site from the published catalogue.

    python3 site/build_site.py <manga-metadata.sqlite> <version.json> <out-dir> [--sources <pipeline db>]

Every number on the site is read from the artifact at build time; every document
is rendered from the repository's own Markdown (docs/, corrections/). Nothing is
hard-coded that the artifact or the docs can answer. Standard library only.

The changelog is the list of per-build releases on the mangarr-metadata repository
(tags `opentome-YYYY-MM-DD`). If the GitHub API cannot be reached the page is still
written, with a one-line notice -- a deploy never fails over the changelog.
"""
import csv
import datetime
import functools
import hashlib
import html
import io
import json
import os
import re
import sqlite3
import sys
import urllib.parse
import unicodedata
import urllib.request
from collections import Counter, defaultdict
from xml.sax.saxutils import escape as xml_escape
from pathlib import Path

SITE_DIR = Path(__file__).resolve().parent
REPO_DIR = SITE_DIR.parent
TEMPLATES = SITE_DIR / "templates"

DATA_REPO = "opentomedb/mangarr-metadata"
CODE_REPO = "opentomedb/opentome"
ARTIFACT_URL = f"https://github.com/{DATA_REPO}/releases/download/metadata/manga-metadata.sqlite"
MANIFEST_URL = f"https://github.com/{DATA_REPO}/releases/download/metadata/version.json"
RELEASES_URL = f"https://github.com/{DATA_REPO}/releases"
RELEASES_API = f"https://api.github.com/repos/{DATA_REPO}/releases"
CODE_URL = f"https://github.com/{CODE_REPO}"
ISSUES_URL = f"{CODE_URL}/issues/new/choose"
ISSUE_FORM = f"{CODE_URL}/issues/new?template={{}}"
BLOB_URL = f"{CODE_URL}/blob/main/{{}}"
TREE_URL = f"{CODE_URL}/tree/main/{{}}"
DISCORD_URL = "https://discord.gg/bQVwv54KdP"   # permanent invite; #corrections (forum) and #announcements

BUILD_TAG = re.compile(r"^opentome-\d{4}-\d{2}-\d{2}$")
NOTES_LINE = re.compile(r"OpenTome (opentome-\d{4}-\d{2}-\d{2}): (\d+) series, (\d+) volumes")

# Markets and media with fewer lines than this are grouped as "other" -- on the
# home counts table and as one browse page. The four markets the pitch names always
# get their own row and page, however few lines they have today (German: 35).
GROUP_MIN = 50
PITCHED_MARKETS = ("ja", "en", "fr", "de")

LANGUAGE_NAMES = {
    "ja": "Japanese", "en": "English", "fr": "French", "de": "German", "ko": "Korean",
    "zh": "Chinese", "zh-TW": "Chinese (Taiwan)", "zh-HK": "Chinese (Hong Kong)",
    "it": "Italian", "es": "Spanish", "pt": "Portuguese", "pt-BR": "Portuguese (Brazil)",
}

# The four issue forms under .github/ISSUE_TEMPLATE/, in CONTRIBUTING.md's order.
ISSUE_FORMS = [
    ("Wrong fact", "wrong-fact.yml", "a date, ISBN, page count, title or name in the catalogue is wrong"),
    ("Missing volume", "missing-volume.yml", "a volume exists in a market and the catalogue does not have it"),
    ("New release line", "new-line.yml", "a whole edition is missing — a market, publisher or edition with no line at all"),
    ("Merge lines", "merge-lines.yml", "two entries are one release line, or two works are one work"),
]

# Work pages (2026-12-05): the issue forms' market dropdown values, by line language.
MARKET_FORM = {"en": "EN", "ja": "JP", "fr": "FR", "de": "DE", "ko": "KR", "it": "IT", "es": "ES", "pt-BR": "BR",
               "zh": "CN", "zh-TW": "TW", "zh-HK": "HK"}
LANG_ORDER = {"ja": 0, "en": 1, "fr": 2, "de": 3}
SOURCE_LEGEND = (
    "Sources name what OpenTome read, strongest first: <strong>correction</strong> is a reviewed correction in the "
    "repository; <strong>dnb</strong>, <strong>bnf</strong> and <strong>loc</strong> are the German, French and US "
    "national library records; <strong>publisher</strong> is the publisher's own page; <strong>openbd</strong> and "
    "<strong>openlibrary</strong> are those open databases; <strong>wikipedia</strong> is a Wikipedia article, "
    "including its citations of publisher pages; <strong>lnrelease</strong> and "
    "<strong>mangarelease</strong> are release lists, where they read the publisher's own page; <strong>prh</strong> is Penguin Random House's title data service; <strong>madb</strong> is Japan's Media Arts Database; <strong>derived</strong> means no source we read gives the value "
    "exactly as shown, such as a day where the source we read gives only the month. Where several sources agree, "
    "the strongest is named.")

# The Data page's provenance sentence, for a file with and without volumes.release_date_source / isbn13_source.
PROVENANCE = {
    True: "The published file names the source of each volume's release date and ISBN "
          "(<code>volumes.release_date_source</code>, <code>volumes.isbn13_source</code>: the strongest source we "
          "read that carries the value, or <code>derived</code>), but not of its other fields, so the whole file is "
          "still treated as non-commercial, CC BY-NC 4.0 plus the strictest terms of any source in it.",
    False: "The published file does not carry that provenance per field: a downloader cannot tell which source a "
           "given date or ISBN came from, so the whole file is treated as non-commercial, CC BY-NC 4.0 plus the "
           "strictest terms of any source in it."}

e = html.escape


def fmt(n):
    return f"{n:,}"


def market_name(code):
    return LANGUAGE_NAMES.get(code, code)


def medium_name(m):
    return (m or "").replace("_", " ") or "—"


MEDIUM_ORDER = ("manga", "light_novel", "novel", "manhwa", "manhua", "artbook")
MEDIUM_PLURAL = {"manga": "Manga", "light_novel": "Light novels", "novel": "Novels", "manhwa": "Manhwa",
                 "manhua": "Manhua", "artbook": "Artbooks"}


def medium_slug(m):
    return re.sub(r"[^a-z0-9]+", "-", (m or "").lower()).strip("-")


def medium_plural(m):
    return MEDIUM_PLURAL.get(m) or medium_name(m).capitalize()


def media_of(media):
    """The distinct media (empty ones dropped) in the site's fixed order, unknown ones last by name."""
    return sorted({m for m in media if m},
                  key=lambda m: (MEDIUM_ORDER.index(m) if m in MEDIUM_ORDER else len(MEDIUM_ORDER), m))


def medium_links(counts, current, href, with_all=True, label="Medium"):
    """A row of plain links -- All n · Manga n · Light novels n ... -- with the current one marked (listed even
    when it has nothing); href(medium) (None = all) gives each target; label names the row for screen readers.
    Empty when there are fewer than two media to choose between."""
    media = media_of([m for m in counts if counts[m]] + [current])
    if len(media) < 2:
        return ""
    entries = ([(None, "All", sum(counts.values()))] if with_all else []) + [
        (m, medium_plural(m), counts.get(m, 0)) for m in media]
    cur = ' aria-current="page"'
    links = [f'<a href="{e(href(m))}"{cur if m == current else ""}>{e(text)} {fmt(n)}</a>' for m, text, n in entries]
    return f'<nav class="media" aria-label="{e(label)}">{" · ".join(links)}</nav>'


def human_size(n):
    return f"{n / 1_000_000:.1f} MB"


# --------------------------------------------------------------------------- templates

_PLACEHOLDER = re.compile(r"\{\{\s*(\w+)\s*\}\}")


def render(name, **ctx):
    """Fill {{name}} placeholders in a template. Values are HTML already; the
    template is the only thing scanned, so braces inside values are inert."""
    text = (TEMPLATES / name).read_text(encoding="utf-8")

    def sub(m):
        key = m.group(1)
        if key not in ctx:
            raise KeyError(f"{name}: no value for {{{{{key}}}}}")
        return str(ctx[key])

    return _PLACEHOLDER.sub(sub, text)


SITE_NAME = "OpenTomeDB"
SITE_DESCRIPTION = ("OpenTome — a multi-market volume catalogue for manga, light novels, manhwa and webtoons: "
                    "per-volume release dates, ISBNs and stable ids, as one SQLite file.")
_LISTED = []      # this build's pages that are their own canonical address, in the order written (sitemap.xml)
# Google Search Console's proof of who owns https://opentomedb.com/ (the maintainer's HTML-tag token, 2026-12-08).
# It goes in the home page's head only. Dropping or changing it un-verifies the property.
GOOGLE_SITE_VERIFICATION = "Bc1Qnz_J4IjIVUCTFG-NToaYhQ_AE21dWPlZHzPd5F0"


@functools.lru_cache(maxsize=None)
def site_base():
    return "https://" + (SITE_DIR / "CNAME").read_text(encoding="utf-8").split()[0]


def page_url(rel_path):
    """The address a page is served at: a directory's index.html is the directory."""
    if rel_path == "index.html" or rel_path.endswith("/index.html"):
        rel_path = rel_path[:-len("index.html")]
    return f"{site_base()}/{rel_path}"


def page_meta(title, description, url, image=None):
    """What a search result and a link preview read: the page's own description and address, and the card."""
    return "\n".join(x for x in (
        f'<meta name="description" content="{e(description)}">',
        f'<link rel="canonical" href="{e(url)}">',
        f'<meta property="og:site_name" content="{e(SITE_NAME)}">',
        '<meta property="og:type" content="website">',
        f'<meta property="og:title" content="{e(title)}">',
        f'<meta property="og:description" content="{e(description)}">',
        f'<meta property="og:url" content="{e(url)}">',
        f'<meta property="og:image" content="{e(image)}">' if image else "",
        '<meta name="twitter:card" content="summary">') if x)


def page(out_dir, rel_path, template, title, nav, build_label, wide=False, head="", description=None,
         image=None, canonical=None, **ctx):
    """Render one page inside the base layout and write it. Links are relative to
    the page, so `root` is the prefix back to the site root ("" or "../"). A page that names another
    address as `canonical` is a redirect and stays out of the sitemap."""
    depth = rel_path.count("/")
    root = "../" * depth
    body = render(template, root=root, build_label=e(build_label), **ctx)
    if canonical is None:
        canonical = page_url(rel_path)
        _LISTED.append(canonical)
    doc = render("base.html", root=root, home=root or "./", title=e(title), body=body, head=head,
                 meta=page_meta(title, description or SITE_DESCRIPTION, canonical, image),
                 main_class=' class="wide"' if wide else "",
                 build_label=e(build_label), code_url=CODE_URL, discord_url=DISCORD_URL,
                 **{f"cur_{n}": (' aria-current="page"' if n == nav else "")
                    for n in ("home", "data", "contribute", "changelog", "browse", "search", "upcoming")})
    path = out_dir / rel_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(doc, encoding="utf-8")
    return rel_path, path.stat().st_size


# --------------------------------------------------------------------------- markdown

_CODE_SPAN = re.compile(r"`([^`]+)`")
_BOLD = re.compile(r"\*\*(.+?)\*\*")
_ITALIC = re.compile(r"(?<![\w*])\*([^*\n]+?)\*(?![\w*])")
_LINK = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
_TABLE_SEP = re.compile(r"^\|?[\s:\-|]+\|?$")
_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
_ITEM = re.compile(r"^(\s*)([-*]|\d+\.)\s+(.*)$")


def inline(text, link_base=""):
    """Escape, then inline code, bold, italic, links -- in that order, with code
    spans protected so their content is never restyled."""
    spans = []

    def stash(m):
        spans.append(f"<code>{e(m.group(1))}</code>")
        return f"\x00{len(spans) - 1}\x00"

    text = _CODE_SPAN.sub(stash, text)
    text = e(text, quote=False)
    text = _BOLD.sub(r"<strong>\1</strong>", text)
    text = _ITALIC.sub(r"<em>\1</em>", text)

    def link(m):
        href = html.unescape(m.group(2))
        if link_base and not re.match(r"^(https?:)?//|^#", href):
            href = link_base + href
        return f'<a href="{e(href)}">{m.group(1)}</a>'

    text = _LINK.sub(link, text)
    return re.sub(r"\x00(\d+)\x00", lambda m: spans[int(m.group(1))], text)


def markdown(text, heading_shift=1, link_base=""):
    """A small converter for the repository's own docs: headings, paragraphs,
    fenced code, bullet and numbered lists (with wrapped continuation lines),
    pipe tables, and the inline forms above. Nothing else is needed by them."""
    out = []
    para, items, table, code = [], [], [], None
    list_tag = None

    def flush_para():
        if para:
            out.append(f"<p>{inline(' '.join(para), link_base)}</p>")
            para.clear()

    def flush_list():
        nonlocal list_tag
        if items:
            out.append(f"<{list_tag}>" + "".join(f"<li>{inline(i, link_base)}</li>" for i in items) + f"</{list_tag}>")
            items.clear()
        list_tag = None

    def flush_table():
        if table:
            head, *rows = table
            out.append("<div class=\"table-wrap\"><table><thead><tr>"
                       + "".join(f"<th>{inline(c, link_base)}</th>" for c in head)
                       + "</tr></thead><tbody>"
                       + "".join("<tr>" + "".join(f"<td>{inline(c, link_base)}</td>" for c in r) + "</tr>" for r in rows)
                       + "</tbody></table></div>")
            table.clear()

    def flush():
        flush_para(); flush_list(); flush_table()

    for line in text.splitlines():
        if code is not None:
            if line.startswith("```"):
                out.append(f"<pre><code>{e(chr(10).join(code))}</code></pre>")
                code = None
            else:
                code.append(line)
            continue
        if line.startswith("```"):
            flush()
            code = []
            continue
        if not line.strip():
            flush()
            continue
        m = _HEADING.match(line)
        if m:
            flush()
            level = min(len(m.group(1)) + heading_shift, 6)
            out.append(f"<h{level}>{inline(m.group(2), link_base)}</h{level}>")
            continue
        if line.startswith("|"):
            flush_para(); flush_list()
            if _TABLE_SEP.match(line):
                continue
            table.append([c.strip() for c in line.strip().strip("|").split("|")])
            continue
        flush_table()
        m = _ITEM.match(line)
        if m and m.group(1) == "":
            flush_para()
            tag = "ol" if m.group(2)[0].isdigit() else "ul"
            if list_tag and list_tag != tag:
                flush_list()
            list_tag = tag
            items.append(m.group(3))
            continue
        if items and line[0] == " ":      # a wrapped continuation of the item above
            items[-1] += " " + line.strip()
            continue
        flush_list()
        para.append(line.strip())
    flush()
    return "\n".join(out)


def doc_html(rel, heading_shift=1, start_at=None, end_at=None):
    """Render a repository Markdown file. Relative links inside it point at the
    file on GitHub. `start_at` drops everything before that heading line and
    `end_at` everything from that one on; without `start_at` the document's own
    title line is dropped (the page names the section)."""
    text = (REPO_DIR / rel).read_text(encoding="utf-8")
    if start_at:
        text = text[text.index(start_at):]
    elif text.startswith("# "):
        text = text.split("\n", 1)[1]
    if end_at:
        text = text[:text.index(end_at)]
    base = BLOB_URL.format(str(Path(rel).parent) + "/") if "/" in rel else BLOB_URL.format("")
    return markdown(text, heading_shift=heading_shift, link_base=base)


# --------------------------------------------------------------------------- data

def load(db_path, manifest_path):
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    meta = {k: v for k, v in con.execute("SELECT key, value FROM meta")}
    manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    missing = [k for k in ("gcd_dump", "sha256", "size") if not manifest.get(k)]
    if missing:
        sys.exit(f"{manifest_path}: missing {', '.join(missing)} -- a broken manifest, not a site to build")
    manifest["size"] = int(manifest["size"])
    lines = con.execute(
        "SELECT name, language, medium, publisher, status, volume_count, dated_count,"
        " anilist_id, tome_id, tome_work_id FROM series ORDER BY name COLLATE NOCASE, tome_id"
    ).fetchall()
    volumes, dated = con.execute(
        "SELECT count(*), count(release_date) FROM volumes").fetchone()
    tables = []
    for (name,) in con.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"):
        cols = [r["name"] for r in con.execute(f"PRAGMA table_info({name})")]
        rows = con.execute(f"SELECT count(*) FROM {name}").fetchone()[0]
        filled = con.execute(
            "SELECT " + ", ".join(f"count({c})" for c in cols) + f" FROM {name}").fetchone()
        empty = {c for c, n in zip(cols, filled) if rows and n == 0}
        tables.append((name, rows, cols, empty))
    con.close()
    return meta, manifest, lines, volumes, dated, tables


def group_markets(lines):
    """Market code -> its lines, with markets under GROUP_MIN (and not pitched)
    folded into 'other'. Ordered by size; 'other' last."""
    by_market = defaultdict(list)
    for r in lines:
        by_market[r["language"] or ""].append(r)
    big = sorted((m for m in by_market if len(by_market[m]) >= GROUP_MIN or m in PITCHED_MARKETS),
                 key=lambda m: -len(by_market[m]))
    small = [m for m in by_market if m not in big]
    groups = [(m, by_market[m]) for m in big]
    if small:   # keep the artifact's name order across the grouped markets
        groups.append(("other", [r for r in lines if r["language"] in small]))
    return groups, small


def releases(build_label):
    """Per-build releases, newest first, from the GitHub API; None if unreachable."""
    entries = []
    try:
        page_no = 1
        while True:
            req = urllib.request.Request(f"{RELEASES_API}?per_page=100&page={page_no}",
                                         headers={"Accept": "application/vnd.github+json",
                                                  "User-Agent": "opentomedb.com site build"})
            token = os.environ.get("GH_TOKEN")
            if token:
                req.add_header("Authorization", f"Bearer {token}")
            with urllib.request.urlopen(req, timeout=20) as resp:
                batch = json.loads(resp.read().decode("utf-8"))
            for rel in batch:
                tag = rel.get("tag_name", "")
                if not BUILD_TAG.match(tag):
                    continue
                m = NOTES_LINE.search(rel.get("body") or "")
                entries.append({
                    "tag": tag,
                    "published_at": rel.get("published_at") or "",
                    "series": int(m.group(2)) if m else None,
                    "volumes": int(m.group(3)) if m else None,
                    "url": rel.get("html_url") or f"{RELEASES_URL}/tag/{tag}",
                    "current": tag == build_label,
                })
            if len(batch) < 100:
                break
            page_no += 1
    except Exception as exc:  # network, rate limit, bad JSON -- the page still renders
        print(f"changelog: releases unavailable ({exc.__class__.__name__}: {exc})", file=sys.stderr)
        return None
    entries.sort(key=lambda r: r["tag"], reverse=True)
    return entries


# --------------------------------------------------------------------------- pages

def counts_table(lines, groups):
    """Release lines by market (rows) and medium (columns), small ones as 'other'."""
    media_total = Counter(r["medium"] or "" for r in lines)
    big_media = [m for m, _ in media_total.most_common() if media_total[m] >= GROUP_MIN]
    has_other = any(m not in big_media for m in media_total)
    cols = big_media + (["other"] if has_other else [])
    head = "<tr><th>market</th>" + "".join(f"<th>{e(medium_name(c))}</th>" for c in cols) + "<th>total</th></tr>"
    body, col_totals = [], Counter()
    for code, rows in groups:
        c = Counter((r["medium"] if r["medium"] in big_media else "other") for r in rows)
        col_totals.update(c)
        label = market_name(code) if code != "other" else "other markets"
        body.append(f"<tr><th>{e(label)}</th>"
                    + "".join(f"<td>{fmt(c[k]) if c[k] else '·'}</td>" for k in cols)
                    + f"<td>{fmt(len(rows))}</td></tr>")
    foot = ("<tr><th>total</th>" + "".join(f"<td>{fmt(col_totals[k])}</td>" for k in cols)
            + f"<td>{fmt(len(lines))}</td></tr>")
    return (f'<div class="table-wrap"><table class="counts"><thead>{head}</thead>'
            f'<tbody>{"".join(body)}</tbody><tfoot>{foot}</tfoot></table></div>')


def browse_rows(rows, show_market, listed=None):
    """listed: {line id: edition_name} -- the name a row shows; the row's own name without it."""
    out, listed = [], listed or {}
    for r in rows:
        anilist = (f'<a href="https://anilist.co/manga/{r["anilist_id"]}">{r["anilist_id"]}</a>'
                   if r["anilist_id"] else "")
        market = f"<td>{e(market_name(r['language']))}</td>" if show_market else ""
        shown = listed.get(r["tome_id"]) or r["name"]
        name = (f'<a href="../w/{e(r["tome_work_id"])}/">{e(shown)}</a>' if r["tome_work_id"]
                else e(shown))
        out.append(
            f"<tr><td>{name}</td>{market}<td>{e(medium_name(r['medium']))}</td>"
            f"<td>{r['volume_count']}</td><td>{r['dated_count']}</td>"
            f"<td>{e(r['publisher'] or '')}</td><td>{e(r['status'] or '')}</td>"
            f"<td>{e(r['tome_id'] or '')}</td><td>{anilist}</td></tr>")
    return "\n".join(out)


def changelog_html(entries):
    if entries is None:
        return (f'<p class="notice">The release list could not be fetched when this page was built. '
                f'Every build is listed on <a href="{RELEASES_URL}">GitHub</a>.</p>')
    if not entries:
        return f'<p class="notice">No build has been published yet. Builds appear on <a href="{RELEASES_URL}">GitHub</a> first.</p>'
    items = []
    for i, r in enumerate(entries):
        date = r["published_at"][:10]
        counts = ("" if r["series"] is None else
                  f"{fmt(r['series'])} series lines · {fmt(r['volumes'])} volumes")
        prev = entries[i + 1] if i + 1 < len(entries) else None
        delta = ""
        if prev and r["series"] is not None and prev["series"] is not None:
            ds, dv = r["series"] - prev["series"], r["volumes"] - prev["volumes"]
            delta = f'<span class="delta">{ds:+,} lines · {dv:+,} volumes since {e(prev["tag"])}</span>'
        badge = '<span class="badge">current</span>' if r["current"] else ""
        items.append(
            f'<article class="release"><h2><a href="{e(r["url"])}">{e(r["tag"])}</a>{badge}</h2>'
            f'<p class="meta"><time datetime="{e(r["published_at"])}">{e(date)}</time>'
            f'{" · " + counts if counts else ""}</p>{delta}</article>')
    return "\n".join(items)


def tables_html(tables):
    def col(c, empty):
        return f"<code>{e(c)}</code>" + (' <span class="empty">(empty in this build)</span>' if c in empty else "")
    rows = "".join(
        f"<tr><td><code>{e(name)}</code></td><td>{fmt(n)}</td>"
        f"<td>{', '.join(col(c, empty) for c in cols)}</td></tr>"
        for name, n, cols, empty in tables)
    return (f'<div class="table-wrap"><table class="schema"><thead><tr><th>table</th><th>rows</th>'
            f'<th>columns</th></tr></thead><tbody>{rows}</tbody></table></div>')


def meta_html(meta):
    rows = "".join(f"<tr><td><code>{e(k)}</code></td><td>{e(v or '')}</td></tr>"
                   for k, v in sorted(meta.items()))
    return (f'<div class="table-wrap"><table class="kv"><thead><tr><th>key</th><th>value</th>'
            f'</tr></thead><tbody>{rows}</tbody></table></div>')


def compact_ranges(numbers):
    """Sorted unique ints -> "4–6, 9" (en dash)."""
    nums = sorted(set(numbers))
    runs, i = [], 0
    while i < len(nums):
        j = i
        while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
            j += 1
        runs.append(str(nums[i]) if i == j else f"{nums[i]}–{nums[j]}")
        i = j + 1
    return ", ".join(runs)


def report_url(form, tome_id, language, title, volume=None):
    """An issue-form URL with the id, market, volume and title filled in through the form's query parameters."""
    url = ISSUE_FORM.format(form) + "&tome_id=" + urllib.parse.quote(tome_id or "", safe="")
    if language in MARKET_FORM:
        url += "&market=" + MARKET_FORM[language]
    if volume is not None:     # a number, or a run of missing volumes as "3–4"
        url += "&volume_number=" + urllib.parse.quote(str(volume), safe="")
    return url + "&title=" + urllib.parse.quote(title, safe="")


def load_works(db_path):
    """tome_work_id -> its lines, each with its volumes (date = release_date_raw, else release_date)."""
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        lines, by_gcd = defaultdict(list), {}
        for r in con.execute(
                "SELECT gcd_series_id, tome_id, tome_work_id, name, language, medium, publisher, status, is_main,"
                " anilist_id, is_omnibus, author, year_began, local_name, mal_id FROM series"):
            if not r["tome_work_id"]:
                continue
            ln = {"tome_id": r["tome_id"], "name": r["name"] or "", "language": r["language"],
                  "medium": r["medium"], "publisher": r["publisher"], "status": r["status"],
                  "is_main": r["is_main"], "anilist_id": r["anilist_id"], "gcd_series_id": r["gcd_series_id"],
                  "is_omnibus": r["is_omnibus"], "author": r["author"], "year_began": r["year_began"],
                  "local_name": r["local_name"], "mal_id": r["mal_id"], "volumes": []}
            lines[r["tome_work_id"]].append(ln)
            by_gcd[r["gcd_series_id"]] = ln
        for r in con.execute(
                "SELECT gcd_series_id, volume_number, release_date, release_date_raw, isbn13, tome_id, title,"
                " page_count, cover_url FROM volumes ORDER BY gcd_series_id, volume_number"):
            if r["gcd_series_id"] in by_gcd:
                by_gcd[r["gcd_series_id"]]["volumes"].append(
                    {"number": r["volume_number"], "date": r["release_date_raw"] or r["release_date"],
                     "isbn": r["isbn13"], "tome_id": r["tome_id"], "title": r["title"], "pages": r["page_count"],
                     "cover": r["cover_url"]})
        # the work's official titles, which the artifact carries as aliases of each line (work_name reads them)
        if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='series_alias'").fetchone():
            for gcd, alias in con.execute("SELECT gcd_series_id, alias FROM series_alias WHERE kind='official'"):
                if gcd in by_gcd:
                    by_gcd[gcd].setdefault("titles", []).append(alias)
    finally:
        con.close()
    # a cover link on more than one volume is another volume's or another work's picture (the artifact
    # carries some: 23 posters and 77 strips in the 12-04 build) -- no cover beats a wrong one
    uses = Counter(v["cover"] for lns in lines.values() for ln in lns for v in ln["volumes"] if v["cover"])
    for lns in lines.values():
        for ln in lns:
            for v in ln["volumes"]:
                if v["cover"] and uses[v["cover"]] > 1:
                    v["cover"] = None
    return name_works(lines)


def retired_works(db_path, present):
    """{old work id: successor work id} for each work the artifact's id_redirect retired into a work this build
    has (work pages are keyed by work id, so a merged work's address would otherwise 404). An artifact without
    the table gives {}; a row whose old id is a live work again is stale and ignored."""
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='id_redirect'").fetchone():
            return {}
        rows = con.execute("SELECT old_tome_id, new_tome_id FROM id_redirect WHERE entity='work'").fetchall()
    finally:
        con.close()
    return {old: new for old, new in rows if old not in present and new in present}


def _line_order(ln):
    lang = ln["language"] or ""
    return (LANG_ORDER.get(lang, 4), lang, 0 if ln["is_main"] else 1, ln["name"].lower())


def csv_cell(v):
    """A text cell a spreadsheet would read as a formula ("+Anima", "=HYPERLINK(...)") gets a leading "'"; the
    SQLite file keeps the exact name."""
    return "'" + v if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r") else v


def missing_anilist(works):
    """[(work_id, name, [market], editions)] for the works none of whose lines carries an AniList id, by name."""
    out = []
    for w, lines in works.items():
        if not any(ln["anilist_id"] for ln in lines):
            ms = sorted({ln["language"] or "?" for ln in lines}, key=lambda m: (LANG_ORDER.get(m, 4), m))
            out.append((w, work_name(lines), ms, len(lines)))
    return sorted(out, key=lambda r: (r[1].casefold(), r[0]))


def split_label(name):
    """("Shadow Star", "English-language volume list") for "Shadow Star (English-language volume list)": what
    stands before a name's last parenthesis and what is in it (a parenthesis inside it included). (name, "")
    when the name does not end in one, nothing stands before it, or no space does ("Harbor(s)"). A full-width
    "（...）" is the title's own and is never split."""
    name = name or ""
    if not name.endswith(")"):
        return name, ""
    depth = 0
    for i in range(len(name) - 1, -1, -1):
        if name[i] == ")":
            depth += 1
        elif name[i] == "(":
            depth -= 1
            if depth == 0:
                base, label = name[:i].rstrip(), name[i + 1:-1].strip()
                return (base, label) if base and label and name[i - 1] == " " else (name, "")
    return name, ""


# A label that captions a table of volumes: "List of volumes and chapters", "Liste des tomes", "volumes
# 101–present", "Omnibus edition", "English release". An article's own qualifier ("2012 manga", "Japanese TV
# series") tells two works apart and is not one.
_CAPTION = re.compile(r"\b(?:lists?|listes?|volumes?|tomes?|chapters?|chapitres?|[eé]ditions?|re-?releases?|"
                      r"releases?)\b", re.I)
# ... and one that heads a person's books in that person's article: what is left is a name, not a title.
_BIBLIOGRAPHY = re.compile(r"\bart ?books?\b|\banthologies\b|\bpublished works\b", re.I)


def _lead_name(lines):
    """The English main line's name, else the Japanese main line's, else the first line's."""
    for lang in ("en", "ja"):
        for ln in sorted(lines, key=_line_order):
            if ln["language"] == lang and ln["is_main"]:
                return ln["name"]
    return sorted(lines, key=_line_order)[0]["name"]


def _title_alone(lines, not_titles=frozenset()):
    """The lead name without its label when the catalogue says what is left is the work's title: another line is
    named just that, two lines differ only by their label, it is an official title of the work, or the label
    captions a list. None when the name carries no label, nothing says so, the label heads a person's books, or
    what is left is a name in not_titles (the authors and publishers the catalogue knows)."""
    base, label = split_label(_lead_name(lines))
    if not label or _BIBLIOGRAPHY.search(label) or base.casefold() in not_titles:
        return None
    key, labels = base.casefold(), set()
    for ln in lines:
        b, lab = split_label(ln["name"])
        if ln["name"].casefold() == key or any(t.casefold() == key for t in ln.get("titles") or ()):
            return base
        if lab and b.casefold() == key:
            labels.add(lab.casefold())
    return base if len(labels) > 1 or _CAPTION.search(label) else None


def name_works(works):
    """Give every work its display name with the whole catalogue in view (each line carries it as "work"): the
    title alone where _title_alone finds one -- unless it is an author's or a publisher's name, or the name
    another work shows, where the label is what tells the two apart."""
    known = {x.casefold() for lines in works.values() for ln in lines for x in (ln.get("author"), ln.get("publisher"))
             if x}
    alone = {w: _title_alone(lines, known) for w, lines in works.items()}
    names = {w: alone[w] or _lead_name(lines) for w, lines in works.items()}
    shown = Counter(n.casefold() for n in names.values())
    for w, lines in works.items():
        if alone[w] and shown[alone[w].casefold()] > 1:
            names[w] = _lead_name(lines)
        # ... and each line the name a list of editions shows it under (edition_name): without a label that is
        # only the list's caption, unless two editions of one market and medium would then read alike
        short = {}
        for ln in lines:
            base, label = split_label(ln["name"])
            if label and base.casefold() == names[w].casefold() and _says_nothing(label):
                short[ln["tome_id"]] = base
        taken = Counter((ln["language"], ln["medium"], short.get(ln["tome_id"], ln["name"]).casefold()) for ln in lines)
        for ln in lines:
            ln["work"] = names[w]
            name = short.get(ln["tome_id"], ln["name"])
            ln["listed"] = name if taken[(ln["language"], ln["medium"], name.casefold())] == 1 else ln["name"]
    return works


_ONLY_CAPTION = re.compile(r"\b(?:lists?|listes?|of|des|de|and|et|the|volumes?|tomes?|chapters?|chapitres?|releases?"
                           r"|english|japanese|french|german|language)\b", re.I)


def _says_nothing(label):
    """A label that is only a list's caption or its market ("English-language volume list", "Liste des tomes et
    des chapitres", "English release"): it tells an edition from another no better than the market column beside
    it. "New edition", "Omnibus edition" or "Black chapter" name an edition and are not this."""
    return not re.sub(r"[\W_]+", "", _ONLY_CAPTION.sub("", label))


def edition_name(ln):
    """A line's name in a list of editions (the browse tables, a publisher's page, the feed): name_works' `listed`,
    the line's own name before the works were named."""
    return ln.get("listed") or ln["name"]


def work_name(lines):
    """The work's display name: the one name_works gave it, else (lines built by hand) its title alone, else the
    name of its lead line."""
    return (lines[0].get("work") if lines else None) or _title_alone(lines) or _lead_name(lines)


def is_upcoming(date, as_of):
    """True when the date lies after as_of, or is the month that covers it. A year-only date in the current
    year is not upcoming: on real data most such volumes are already out (842 in the 12-04 build)."""
    if not date:
        return False
    today = as_of[:len(date)]
    return date > today or (date == today and len(date) == 7)


_OL_ID = re.compile(r"^(https?://covers\.openlibrary\.org/b/id/\d+)(?:-[SML])?\.jpg$")


def cover_size(url, size):
    """An Open Library id cover at a scaled size (S / M / L); any other host unchanged."""
    m = _OL_ID.match(url or "")
    return f"{m.group(1)}-{size}.jpg" if m else url


def _numbers(ln):
    return {v["number"] for v in ln["volumes"] if v["number"] and v["number"] > 0}


def original_line(lines):
    """The Japanese main line that began first (ties in display order), or None."""
    ja = [ln for ln in lines if ln["language"] == "ja" and ln["is_main"]]
    return min(ja, key=lambda ln: (ln.get("year_began") or 9999, _line_order(ln))) if ja else None


def gap_reference(ln, ja_main):
    """The Japanese main line this line is compared with, or None. Only a market's main, non-omnibus line,
    numbered as a subset of the Japanese main line of its medium: a sequel, an omnibus or a line numbered its
    own way would list volumes it was never meant to have. Volume 0 is a special and never counts."""
    if ln["language"] == "ja" or not ln["is_main"] or ln.get("is_omnibus"):
        return None
    ref = next((r for r in ja_main if r["medium"] == ln["medium"]), None)
    return ref if ref and _numbers(ln) <= _numbers(ref) else None


def line_summary(ln, ref, as_of):
    """Recorded numbers, count, of (the span of the Japanese numbers when comparable: holes count, a line
    numbered from 101 counts from 101), latest and next dated volume
    (numbered 1 and up)."""
    nums = _numbers(ln)
    dated = [v for v in ln["volumes"] if v["date"] and v["number"] and v["number"] > 0]   # volume 0 is a special
    past = [v for v in dated if not is_upcoming(v["date"], as_of)]
    future = [v for v in dated if is_upcoming(v["date"], as_of)]
    latest = max(past, key=lambda v: (v["date"], v["number"])) if past else None   # the most recent date
    nxt = min(future, key=lambda v: (v["date"], v["number"])) if future else None
    return {"recorded": compact_ranges(nums), "count": len(nums), "of": max(_numbers(ref)) - min(_numbers(ref)) + 1 if ref and _numbers(ref) else None,
            "latest": (latest["number"], latest["date"]) if latest else None,
            "next": (nxt["number"], nxt["date"]) if nxt else None}


def _editions_of_original(lines):
    """The original line, then the main non-omnibus lines of its medium in display order (its translations);
    without a Japanese main line, the main lines of the first main line's medium."""
    ordered = sorted(lines, key=_line_order)
    orig = original_line(lines)
    head = orig or next((ln for ln in ordered if ln["is_main"]), None)
    if head is None:
        return []
    return [head] + [ln for ln in ordered if ln is not head and ln["is_main"] and not ln.get("is_omnibus")
                     and ln["medium"] == head["medium"]]


def pick_poster(lines):
    """At the poster size: volume 1 of the original edition or one of its translations (in that order),
    else the lowest-numbered covered volume of any line, those editions first. None when nothing has a cover.
    A special edition, an omnibus or the other medium never wins over a regular volume 1."""
    editions = _editions_of_original(lines)
    for ln in editions:
        one = next((v for v in ln["volumes"] if v["number"] == 1 and v.get("cover")), None)
        if one:
            return cover_size(one["cover"], "L")
    rest = [ln for ln in sorted(lines, key=_line_order) if ln not in editions]
    for ln in editions + rest:
        covered = [v for v in ln["volumes"] if v.get("cover")]
        if covered:
            first = min(covered, key=lambda v: ((v["number"] or 0) < 1, v["number"] or 0))
            return cover_size(first["cover"], "L")
    return None


_COVER_HOSTS = (("covers.openlibrary.org", "Open Library", "https://openlibrary.org/"),
                ("cover.openbd.jp", "openBD", "https://openbd.jp/"))


def _sources_text(src):
    d, i = src.get("release_date"), src.get("isbn13")
    if d and i and d == i:
        return f"source: {e(d)}"
    return " · ".join(x for x in (f"date: {e(d)}" if d else "", f"ISBN: {e(i)}" if i else "") if x)


def _line_heading(ln, publisher_slugs):
    pub = ln["publisher"] or ""
    slug = (publisher_slugs or {}).get(pub)
    pub_html = f'<a href="../../publishers/{e(slug)}/">{e(pub)}</a>' if slug else e(pub)
    return " · ".join(x for x in (e(market_name(ln["language"] or "?")), e(medium_name(ln["medium"])), pub_html)
                      if x)


def _cover_strip(ln):
    covered = [v for v in ln["volumes"] if v.get("cover")]
    if not covered:
        return ""
    items = "".join(
        f'<li><img src="{e(cover_size(v["cover"], "M"))}" alt="Volume {e(str(v["number"]))} cover" '
        f'loading="lazy" decoding="async" referrerpolicy="no-referrer" width="96" height="144"><span>{e(str(v["number"]))}</span></li>'
        for v in covered)
    credits = [f'<a href="{url}">{name}</a>' for host, name, url in _COVER_HOSTS
               if any(host in (v["cover"] or "") for v in covered)]
    total = len(ln["volumes"])
    note = (f'{len(covered)} of {total} volume{"s" if total != 1 else ""} {"has" if len(covered) == 1 else "have"} a cover'
            + (f" (from {' and '.join(credits)})" if credits else "") + ".")
    return f'<div class="covers"><ul>{items}</ul></div><p class="source-note">{note}</p>'


def _edition_label(ln):
    return " · ".join(x for x in (market_name(ln["language"] or "?"), medium_name(ln["medium"]),
                                  ln["publisher"] or "") if x)


def _own_part(name, work):
    """A line's name as the work's page shows it: the label alone when the rest is the work's title."""
    base, label = split_label(name)
    return label if label and base.casefold() == work.casefold() else name


def _edition_labels(lines, work):
    """One distinct label per line: market · medium · publisher, then the line's name when labels repeat or
    it differs from the work's, then the start year, then the line id while two still read alike."""
    labels = [_edition_label(ln) for ln in lines]
    seen = Counter(labels)
    labels = [f'{lab} — {_own_part(ln["name"], work)}' if seen[lab] > 1 or ln["name"] != work else lab
              for ln, lab in zip(lines, labels)]
    for extra in (lambda ln: ln.get("year_began"), lambda ln: ln["tome_id"]):
        seen = Counter(labels)
        labels = [f"{lab} ({extra(ln)})" if seen[lab] > 1 and extra(ln) else lab for ln, lab in zip(lines, labels)]
    return labels


def _edition_entry(ln, ref, as_of, label):
    s = line_summary(ln, ref, as_of)
    if s["count"]:
        noun = "volume" if (s["of"] or s["count"]) == 1 else "volumes"
        facts = [f'{s["count"]} of {s["of"]} {noun}: {s["recorded"]}' if s["of"]
                 else f'{s["count"]} {noun}: {s["recorded"]}']
    else:
        facts = ["no numbered volumes recorded"]
    if s["latest"]:
        facts.append(f'latest dated {s["latest"][0]}, {s["latest"][1]}')
    if s["next"]:
        facts.append(f'next {s["next"][0]}, {s["next"][1]}')
    elif (ln["status"] or "") == "ongoing":
        facts.append("next: none dated")
    return (f'<li><a href="#{e(ln["tome_id"] or "")}">{e(label)}</a>'
            f'<span class="ed-facts">{e(" · ".join(facts))}</span></li>')


def work_author(lines):
    editions = _editions_of_original(lines)
    return next((ln["author"] for ln in editions + sorted(lines, key=_line_order) if ln.get("author")), "")


def _work_head(work_id, lines, name):
    # facts and ids come from the original edition (or its translations, which share them) -- never from a
    # sequel, spin-off or the other medium
    orig = original_line(lines)
    editions = _editions_of_original(lines) or sorted(lines, key=_line_order)[:1]

    def first(key):
        return next((ln[key] for ln in editions if ln.get(key)), None)
    local = (orig or {}).get("local_name") or ""
    facts = [x for x in (work_author(lines), str(editions[0].get("year_began") or ""),
                         editions[0].get("status") or "") if x]
    anilist, mal = first("anilist_id"), first("mal_id")
    also = [x for x in (f'<a href="https://anilist.co/manga/{int(anilist)}">AniList</a>' if anilist else "",
                        f'<a href="https://myanimelist.net/manga/{int(mal)}">MyAnimeList</a>' if mal else "") if x]
    return "".join((
        f"<h1>{e(name)}</h1>",
        f'<p class="alt-title" lang="ja">{e(local)}</p>' if local and local != name else "",
        f'<p class="facts-line">{e(" · ".join(facts))}</p>' if facts else "",
        f'<p class="also">Also on {" · ".join(also)}</p>' if also else "",
        f'<p class="work-id">Work <code>{e(work_id)}</code></p>'))


def work_body(work_id, lines, sources, as_of="", publisher_slugs=None):
    """The work page's template values (HTML). sources: {volume tome_id: {release_date, isbn13}} or {};
    as_of: the build's date (YYYY-MM-DD), what "latest" and "next" are measured from."""
    as_of = as_of or datetime.date.today().isoformat()
    lines = sorted(lines, key=_line_order)
    ja_main = [ln for ln in lines if ln["language"] == "ja" and ln["is_main"]]
    name = work_name(lines)
    poster_url = pick_poster(lines)
    author = work_author(lines)
    poster = (f'<img class="poster" src="{e(poster_url)}" alt="Cover of {e(name)}" width="300" height="450" '
              f'decoding="async" referrerpolicy="no-referrer">' if poster_url else
              f'<div class="title-card" aria-hidden="true"><span class="tc-title">{e(name)}</span>'
              + (f'<span class="tc-author">{e(author)}</span>' if author else "") + "</div>")
    editions, sections, labelled = [], [], False
    for ln, label in zip(lines, _edition_labels(lines, name)):
        ref = gap_reference(ln, ja_main)
        editions.append(_edition_entry(ln, ref, as_of, label))
        own = _numbers(ln)
        missing = (_numbers(ref) - own) if ref else set()
        low, top = (min(own), max(own)) if own else (0, 0)
        # a hole between recorded volumes is a row of its own (one per run); before the first or after the
        # last recorded volume it is the sentence under the table
        internal = sorted(n for n in missing if low < n < top)
        outside = missing - set(internal)
        runs = []
        for n in internal:
            if runs and n == runs[-1][-1] + 1:
                runs[-1].append(n)
            else:
                runs.append([n])
        market = market_name(ln["language"] or "")
        items = [((v["number"] if v["number"] is not None else -1), 0, v) for v in ln["volumes"]]
        items += [(run[0], 1, run) for run in runs]
        texts = Counter(t for t in (_sources_text(sources.get(v["tome_id"]) or {}) for v in ln["volumes"]) if t)
        labelled = labelled or bool(texts)
        common, n_common = texts.most_common(1)[0] if texts else ("", 0)
        if n_common < 2 or n_common * 2 <= sum(texts.values()):
            common = ""          # named once under the table only when most rows share it
        rows = []
        for number, is_gap, v in sorted(items, key=lambda t: (t[0], t[1])):
            if is_gap:
                run = compact_ranges(v)
                url = report_url("missing-volume.yml", ln["tome_id"], ln["language"],
                                 f"[missing volume] {ln['name']} {run}", volume=run)
                rows.append(f'<tr class="gap"><td>{compact_ranges(v)}</td><td colspan="2">No {e(market)} edition '
                            f'recorded · <a href="{e(url)}">Report a missing volume</a></td></tr>')
                continue
            src_text = _sources_text(sources.get(v["tome_id"]) or {})
            sub = [x for x in (e(v.get("title") or ""),
                               f'{v["pages"]} pages' if v.get("pages") else "",
                               f'<span class="src">{src_text}</span>' if src_text and src_text != common else "")
                   if x]
            cls = ' class="has-sub"' if sub else ""
            num = "" if v["number"] is None else v["number"]
            rows.append(f"<tr{cls}><td>{num}</td><td>{e(v['date'] or '—')}</td><td>{e(v['isbn'] or '—')}</td></tr>")
            if sub:
                rows.append(f'<tr class="sub"><td></td><td colspan="2">{" · ".join(sub)}</td></tr>')
        gap = (f'<p class="gaps">No {e(market)} edition recorded for Japanese volume'
               f"{'s' if len(outside) > 1 else ''} {compact_ranges(outside)}.</p>" if outside else "")
        if common:
            gap = f'<p class="source-note">Unless a row names another, {common}.</p>' + gap
        anilist = (f'<a href="https://anilist.co/manga/{int(ln["anilist_id"])}">AniList {int(ln["anilist_id"])}</a>'
                   if ln["anilist_id"] else "")
        meta = " · ".join(x for x in (e(ln["name"]), e(ln["status"] or ""),
                                      f"<code>{e(ln['tome_id'] or '')}</code>",
                                      "main line" if ln["is_main"] else "", anilist) if x)
        wrong = report_url("wrong-fact.yml", ln["tome_id"], ln["language"], f"[wrong fact] {ln['name']}")
        missing_url = report_url("missing-volume.yml", ln["tome_id"], ln["language"],
                                 f"[missing volume] {ln['name']}")
        table = (f'<div class="table-wrap"><table class="volumes"><thead><tr><th>Vol</th><th>Date</th>'
                 f"<th>ISBN</th></tr></thead>"
                 f"<tbody>{''.join(rows)}</tbody></table></div>" if ln["volumes"] else
                 '<p class="notice">No numbered volumes recorded.</p>')
        sections.append(
            f'<section class="line" id="{e(ln["tome_id"] or "")}"><h2>{_line_heading(ln, publisher_slugs)}</h2>'
            f'<p class="meta">{meta}</p>{_cover_strip(ln)}{table}{gap}'
            f'<p class="report"><a href="{e(wrong)}">Report a wrong fact</a> · '
            f'<a href="{e(missing_url)}">Report a missing volume</a></p></section>')
    return {"work_name": e(name), "poster": poster, "work_head": _work_head(work_id, lines, name),
            "editions": f'<section class="editions"><h2>Editions</h2><ul>{"".join(editions)}</ul></section>',
            "sections": "\n".join(sections),
            # the legend only where a row, or the note under a table, shows a label
            "legend": f'<p class="source-note">{SOURCE_LEGEND}</p>' if labelled else ""}


# --------------------------------------------------------------------------- site-wide pages (2026-12-05)

_TRAILING_NOTE = re.compile(r"\s*\([^()]*\)?\s*$")     # "(1998–2000)", "(digital)", an unclosed "("


def publisher_base(name):
    """The name without trailing notes in parentheses or trailing " /=,;:-" -- the artifact carries Wikipedia
    residue such as "Kodansha (" and "Enix (1997–2002)"; the name itself when nothing would be left."""
    s = name.strip()
    while True:
        t = re.sub(r"[\s/=,;:-]+$", "", _TRAILING_NOTE.sub("", s))
        if t == s:
            break
        s = t
    return s or name.strip()


def publisher_slugs(names):
    """Publisher name -> a URL slug of its base name: ASCII-folded, lowercase, non-alphanumeric runs as '-';
    p-<sha1 prefix of the base> when that is empty or folding would drop letters (NTTソルマーレ is not "ntt").
    Names with one slug are one publisher (one page), so a slug never depends on which other names exist. Empty
    names are skipped."""
    out = {}
    for name in {n for n in names if n}:
        base = publisher_base(name)
        folded = unicodedata.normalize("NFKD", base)
        ascii_ = folded.encode("ascii", "ignore").decode()
        slug = re.sub(r"[^a-z0-9]+", "-", ascii_.lower()).strip("-")
        if any(ord(c) > 127 and unicodedata.category(c).startswith("L") for c in folded):
            slug = ""
        out[name] = slug or "p-" + hashlib.sha1(base.encode("utf-8")).hexdigest()[:8]
    return out


def other_names(lines, name):
    """Every line's name and its title in its own language, in display order, without `name` or repeats."""
    others = []
    for ln in sorted(lines, key=_line_order):
        for n in (ln["name"], ln.get("local_name")):
            if n and n != name and n not in others:
                others.append(n)
    return others


def work_description(lines, name):
    """One sentence of catalogue facts for a search result or a link preview: the original edition and its
    translations with their volume counts (one per language), how many editions the page lists that the
    sentence gave no count, and the English gap."""
    editions = _editions_of_original(lines) or sorted(lines, key=_line_order)[:1]
    author = work_author(lines)
    counts, seen = [], set()
    for ln in editions:
        if ln["language"] and ln["language"] not in seen and _numbers(ln):
            seen.add(ln["language"])
            counts.append(f"{market_name(ln['language'])} {fmt(len(_numbers(ln)))}")
    medium = (editions[0]["medium"] or "").replace("_", " ")
    text = (f"{name}{' by ' + author if author else ''}: {medium + ' ' if medium else ''}volume release "
            f"dates and ISBNs{' — ' + ', '.join(counts) if counts else ''}.")
    rest = len(lines) - len(counts)          # every edition on the page that the sentence gave no count
    if rest:
        text += (f" Plus {fmt(rest)} other edition{'s' if rest != 1 else ''}." if counts else
                 f" {fmt(rest)} edition{'s' if rest != 1 else ''}.")
    if not any(ln["language"] == "en" for ln in lines):
        text += " No English edition recorded."
    return text


def work_json_ld(work_id, lines, name, url):
    """The work's facts as schema.org structured data. Names and the ids it is known by elsewhere are the
    header's facts, from the original edition and its translations (a spin-off's name or a line label is not
    another name of the work); the author is the work's; the languages are those of every edition listed."""
    editions = _editions_of_original(lines) or sorted(lines, key=_line_order)[:1]

    def first(key):
        return next((ln[key] for ln in editions if ln.get(key)), None)
    data = {"@context": "https://schema.org", "@type": "BookSeries", "name": name, "url": url,
            "identifier": work_id}
    others = [n for n in other_names(editions, name) if _own_part(n, name) == n]
    author = work_author(lines)
    if others:
        data["alternateName"] = others
    if author:
        data["author"] = {"@type": "Person", "name": author}
    langs = sorted({ln["language"] for ln in lines if ln["language"]}, key=lambda m: (LANG_ORDER.get(m, 4), m))
    if langs:
        data["inLanguage"] = langs
    anilist, mal = first("anilist_id"), first("mal_id")
    same = [x for x in (f"https://anilist.co/manga/{int(anilist)}" if anilist else "",
                        f"https://myanimelist.net/manga/{int(mal)}" if mal else "") if x]
    if same:
        data["sameAs"] = same
    # a "<" inside a name could end the script element ("</script>") or keep it open past its end tag
    # ("<!--" then "<script"); "\u003c" is the same JSON string
    return ('<script type="application/ld+json">'
            + json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c") + "</script>")


def search_index(works):
    """[[work_id, display name, other names " / ", author, media ", ", search-only names " / "]] sorted by display
    name: every line's name and the Japanese title are searchable; the media are shown, not searched. A line
    named "<the work's title> (label)" is searched and not shown: under the title it reads as the title again."""
    rows = []
    for work_id, lines in works.items():
        name = work_name(lines)
        others = other_names(lines, name)
        shown = [n for n in others if _own_part(n, name) == n]
        rows.append([work_id, name, " / ".join(shown), work_author(lines),
                     ", ".join(medium_name(m) for m in media_of(ln["medium"] for ln in lines)),
                     " / ".join(n for n in others if n not in shown)])
    return sorted(rows, key=lambda r: (r[1].casefold(), r[0]))


def upcoming_items(works, as_of):
    """Every volume whose date is upcoming as of the build, sorted by (date, work, number)."""
    items = []
    for work_id, lines in works.items():
        name = work_name(lines)
        for ln in lines:
            for v in ln["volumes"]:
                if v["number"] is not None and is_upcoming(v["date"], as_of):
                    items.append({"date": v["date"], "work_id": work_id, "work": name, "line": ln["tome_id"],
                                  "volume": v["tome_id"] or f"{ln['tome_id']}-{v['number']}",
                                  "number": v["number"], "language": ln["language"], "medium": ln["medium"],
                                  "publisher": ln["publisher"] or "", "line_name": edition_name(ln)})
    return sorted(items, key=lambda i: (i["date"], i["work"].casefold(), i["number"]))


def _item_where(i):
    return " · ".join(x for x in (market_name(i["language"] or "?"), medium_name(i["medium"]), i["publisher"]) if x)


def upcoming_feed(medium=None):
    """(feed file, page path under upcoming/) for all media or one."""
    return ("upcoming.xml", "") if not medium else (f"upcoming-{medium_slug(medium)}.xml",
                                                    f"{medium_slug(medium)}.html")


def upcoming_rss(items, site_url, build_label, medium=None):
    """RSS 2.0: one item per upcoming volume, linked to its edition on the work page; one medium's feed when
    medium is given (the items are the caller's to filter)."""
    feed, page_path = upcoming_feed(medium)
    what = f"{medium_name(medium)} volumes" if medium else "volumes"
    out = ['<?xml version="1.0" encoding="utf-8"?>',
           '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>',
           f"<title>OpenTome — upcoming {xml_escape(what)}</title>",
           f"<link>{xml_escape(site_url)}/upcoming/{xml_escape(page_path)}</link>",
           f'<atom:link href="{xml_escape(site_url)}/{xml_escape(feed)}" rel="self" type="application/rss+xml"/>',
           f"<description>{xml_escape(what.capitalize())} dated after the {xml_escape(build_label)} build of the "
           "OpenTome catalogue.</description>"]
    for i in items:
        title = f"{i['work']} {i['number']} — {_item_where(i)} — {i['date']}"
        link = f"{site_url}/w/{i['work_id']}/#{i['line']}"
        out.append(f"<item><title>{xml_escape(title)}</title><link>{xml_escape(link)}</link>"
                   f'<guid isPermaLink="false">{xml_escape(i["volume"])}</guid>'
                   f"<description>{xml_escape(i['line_name'])} volume {i['number']}, {xml_escape(i['date'])}"
                   "</description></item>")
    out.append("</channel></rss>")
    return "\n".join(out) + "\n"


_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
           "November", "December")


def upcoming_html(items):
    """Month headings in date order; a year-only date under '<year>, month not announced' after that year's
    months."""
    groups = defaultdict(list)
    for i in items:
        d = i["date"]
        key = (d[:4], int(d[5:7])) if len(d) >= 7 else (d[:4], 13)
        groups[key].append(i)
    out = []
    for (year, month) in sorted(groups):
        head = f"{_MONTHS[month - 1]} {year}" if month <= 12 else f"{year}, month not announced"
        rows = "".join(
            f'<li><a href="../w/{e(i["work_id"])}/#{e(i["line"] or "")}">{e(i["work"])} {i["number"]}</a>'
            f'<span class="ed-facts">{e(i["date"])} · {e(_item_where(i))}</span></li>'
            for i in groups[(year, month)])
        out.append(f'<section class="editions"><h2>{e(head)}</h2><ul>{rows}</ul></section>')
    return "\n".join(out) or '<p class="notice">No upcoming volumes are dated in this build.</p>'


def publisher_groups(works):
    """Publisher slug -> {name: the most-used base spelling (ties alphabetical), spellings: the other names
    recorded, editions: [(work_id, work name, line)] sorted by line name}."""
    raw = defaultdict(list)
    for work_id, lines in works.items():
        name = work_name(lines)
        for ln in lines:
            if ln["publisher"]:
                raw[ln["publisher"]].append((work_id, name, ln))
    slugs = publisher_slugs(raw)
    groups = {}
    for slug in sorted(set(slugs.values())):
        names = [n for n in raw if slugs[n] == slug]
        bases = Counter()
        for n in names:
            bases[publisher_base(n)] += len(raw[n])
        display = min(bases, key=lambda b: (-bases[b], b))
        eds = sorted((t for n in names for t in raw[n]), key=lambda t: (t[2]["name"].casefold(), t[2]["tome_id"] or ""))
        groups[slug] = {"name": display, "spellings": sorted(n for n in names if n != display), "editions": eds}
    return groups


def publisher_page_html(editions, as_of):
    """The publisher's editions; under a heading per medium (anchors = medium slugs) when it has several."""
    by = defaultdict(list)
    for t in editions:
        by[t[2]["medium"] or ""].append(t)
    media = media_of(by)
    if len(media) < 2:
        return _publisher_list(editions, as_of)
    nav = medium_links(Counter({m: len(by[m]) for m in media}), None, lambda m: "#" + medium_slug(m), with_all=False)
    parts = [f'<section class="editions" id="{e(medium_slug(m))}"><h2>{e(medium_plural(m))}</h2>'
             f'{_publisher_list(by[m], as_of, wrap=False, show_medium=False)}</section>' for m in media]
    if by[""]:
        parts.append(f'<section class="editions" id="other"><h2>Other</h2>{_publisher_list(by[""], as_of, wrap=False)}'
                     "</section>")
    return nav + "".join(parts)


def _publisher_list(editions, as_of, wrap=True, show_medium=True):
    rows = []
    for work_id, _name, ln in editions:
        s = line_summary(ln, None, as_of)
        facts = [x for x in (market_name(ln["language"] or "?"), medium_name(ln["medium"]) if show_medium else "",
                             f'{s["count"]} volume{"s" if s["count"] != 1 else ""}' if s["count"] else
                             "no numbered volumes",
                             f'latest dated {s["latest"][0]}, {s["latest"][1]}' if s["latest"] else "",
                             f'next {s["next"][0]}, {s["next"][1]}' if s["next"] else "",
                             ln["status"] or "") if x]
        rows.append(f'<li><a href="../../w/{e(work_id)}/#{e(ln["tome_id"] or "")}">{e(edition_name(ln))}</a>'
                    f'<span class="ed-facts">{e(" · ".join(facts))}</span></li>')
    ul = f'<ul>{"".join(rows)}</ul>'
    return f'<section class="editions">{ul}</section>' if wrap else ul


def has_source_columns(db_path):
    """Whether the artifact carries volumes.release_date_source / isbn13_source (2026-12-06)."""
    db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        return {"release_date_source", "isbn13_source"} <= {r[1] for r in db.execute("PRAGMA table_info(volumes)")}
    finally:
        db.close()


def artifact_sources(db_path):
    """{volume tome_id: {"release_date": label, "isbn13": label}} from the artifact's volumes.release_date_source /
    isbn13_source (2026-12-06, export/value_sources.py); {} for an artifact without them (the pages then show no
    labels and no legend)."""
    if not has_source_columns(db_path):
        return {}
    db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        return {t: {"release_date": d, "isbn13": i} for t, d, i in db.execute(
            "SELECT tome_id, release_date_source, isbn13_source FROM volumes WHERE tome_id IS NOT NULL")}
    finally:
        db.close()


def build(db_path, manifest_path, out_dir, sources=None):
    if sources is None:
        sources = artifact_sources(db_path)
    meta, manifest, lines, volumes, dated, tables = load(db_path, manifest_path)
    build_label = meta.get("gcd_dump", "")
    if build_label != manifest.get("gcd_dump"):
        sys.exit(f"artifact label {build_label!r} != manifest label {manifest.get('gcd_dump')!r}")
    groups, small_markets = group_markets(lines)
    generated = meta.get("generated_at", "")
    as_of = generated[:10] or datetime.date.today().isoformat()   # "latest" / "next" measured here

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "static").mkdir(exist_ok=True)
    written = []
    del _LISTED[:]

    for asset in ("style.css",):
        data = (SITE_DIR / "static" / asset).read_bytes()
        (out_dir / "static" / asset).write_bytes(data)
        written.append((f"static/{asset}", len(data)))
    cname = (SITE_DIR / "CNAME").read_bytes()
    (out_dir / "CNAME").write_bytes(cname)
    written.append(("CNAME", len(cname)))

    common = dict(build_label=build_label, artifact_url=ARTIFACT_URL, manifest_url=MANIFEST_URL,
                  releases_url=RELEASES_URL, code_url=CODE_URL)

    # home
    written.append(page(
        out_dir, "index.html", "home.html", "OpenTomeDB — the open manga and light-novel volume database",
        "home", head=f'<meta name="google-site-verification" content="{e(GOOGLE_SITE_VERIFICATION)}">',
        sha256=e(manifest["sha256"]), size=e(human_size(manifest["size"])),
        size_bytes=fmt(manifest["size"]), generated=e(generated[:10]),
        counts_table=counts_table(lines, groups), n_lines=fmt(len(lines)),
        n_works=fmt(len({r["tome_work_id"] for r in lines})),
        n_volumes=fmt(volumes), n_dated=fmt(dated),
        pct_dated=f"{100 * dated / volumes:.1f}" if volumes else "0",
        n_markets=str(len({r["language"] for r in lines})),
        **common))

    # data
    written.append(page(
        out_dir, "data/index.html", "data.html", "OpenTomeDB — Data", "data",
        description="The OpenTome catalogue file: its tables and columns, the id scheme, sources and licence.",
        tables=tables_html(tables), meta_table=meta_html(meta), provenance=PROVENANCE[has_source_columns(db_path)],
        attribution=e(meta.get("attribution", "")), licence_text=e(meta.get("licence", "")),
        id_scheme=doc_html("docs/id-scheme.md"), schema_notes=doc_html("docs/schema-v1.md"),
        licence_data_url=BLOB_URL.format("LICENSE-DATA.md"),
        legal_url=BLOB_URL.format("docs/legal-position.md"),
        license_url=BLOB_URL.format("LICENSE"),
        **common))

    # contribute
    forms = "".join(
        f'<tr><td><a href="{e(ISSUE_FORM.format(f))}">{e(name)}</a></td><td>{e(when)}</td></tr>'
        for name, f, when in ISSUE_FORMS)
    written.append(page(
        out_dir, "contribute/index.html", "contribute.html", "OpenTomeDB — Contribute", "contribute",
        description="How to report a wrong or missing fact in the OpenTome catalogue: the issue forms, the "
                    "corrections files, and the one rule: name the source you checked.",
        issue_forms=forms, issues_url=ISSUES_URL, discord_url=DISCORD_URL, wrong_fact_url=ISSUE_FORM.format("wrong-fact.yml"),
        pr_template_url=BLOB_URL.format(".github/PULL_REQUEST_TEMPLATE.md"),
        contributing_url=BLOB_URL.format("CONTRIBUTING.md"),
        corrections_url=TREE_URL.format("corrections"),
        corrections_readme_url=BLOB_URL.format("corrections/README.md"),
        legal_url=BLOB_URL.format("docs/legal-position.md"),
        licence_data_url=BLOB_URL.format("LICENSE-DATA.md"),
        correction_files=doc_html("corrections/README.md", heading_shift=1, start_at="## Files"),
        how_built=doc_html("README.md", heading_shift=0, start_at="## How the catalogue is built", end_at="## Docs"),
        readme_url=BLOB_URL.format("README.md"),
        **common))

    # changelog
    entries = releases(build_label)
    written.append(page(
        out_dir, "changelog/index.html", "changelog.html", "OpenTomeDB — Changelog", "changelog",
        description="Every published build of the OpenTome catalogue, newest first.",
        entries=changelog_html(entries), **common))

    # browse: one row per edition, under the name a list of editions shows it (edition_name)
    works = load_works(db_path)
    listed = {ln["tome_id"]: edition_name(ln) for wlines in works.values() for ln in wlines}
    index_rows = []
    for code, rows in groups:
        fname = f"{code}.html"
        label = market_name(code) if code != "other" else "Other markets"
        n_vol = sum(r["volume_count"] for r in rows)
        n_dated = sum(r["dated_count"] for r in rows)
        sub = ""
        if code == "other":
            sub = " (" + ", ".join(f"{market_name(m)} {fmt(sum(1 for r in rows if r['language'] == m))}"
                                   for m in sorted(small_markets, key=lambda m: -sum(1 for r in rows if r["language"] == m))) + ")"
        media = Counter(r["medium"] or "" for r in rows)
        media_line = ", ".join(f"{fmt(n)} {medium_name(m)}" for m, n in media.most_common())

        def href(m, code=code):
            return f"{code}.html" if m is None else f"{code}-{medium_slug(m)}.html"
        slices = [(None, rows)]
        if len(media_of(media)) > 1:     # a page per medium beside the market's page
            slices += [(m, [r for r in rows if r["medium"] == m]) for m in media_of(media)]
        for m, srows in slices:
            heading = label if m is None else f"{label} · {medium_plural(m)}"
            lede = (f"{fmt(len(rows))} release lines: {media_line}." if m is None else
                    f"{fmt(len(srows))} release line{'s' if len(srows) != 1 else ''}.")
            written.append(page(
                out_dir, f"browse/{href(m)}", "browse.html", f"OpenTomeDB — Browse {heading}", "browse",
                description=f"{heading} in the OpenTome catalogue: {lede[0].lower()}{lede[1:]}",
                wide=True, market=e(heading), lede=e(lede), media_nav=medium_links(media, m, href),
                market_head="<th><button type=\"button\">Market</button></th>" if code == "other" else "",
                rows=browse_rows(srows, show_market=(code == "other"), listed=listed),
                **common))
        index_rows.append(
            f'<tr><td><a href="{e(fname)}">{e(label)}</a>{e(sub)}'
            f'{medium_links(media, None, href, with_all=False, label=f"{label} by medium")}'
            f'</td><td>{fmt(len(rows))}</td><td>{fmt(n_vol)}</td><td>{fmt(n_dated)}</td></tr>')
    written.append(page(
        out_dir, "browse/index.html", "browse_index.html", "OpenTomeDB — Browse", "browse",
        description=f"Browse the OpenTome catalogue by market and medium: {fmt(len(lines))} release lines.",
        market_rows="".join(index_rows), n_lines=fmt(len(lines)), n_markets=str(len(groups)),
        **common))

    # one page per work; listed as a count, not file by file
    pubs = publisher_groups(works)
    slugs = publisher_slugs(n for g in pubs.values() for n in [g["name"]] + g["spellings"])
    n_work_pages = 0
    for work_id, wlines in works.items():
        rel, name = f"w/{work_id}/index.html", work_name(wlines)
        page(out_dir, rel, "work.html", f"{name} — volume release dates and ISBNs | {SITE_NAME}", "browse",
             wide=True, description=work_description(wlines, name), image=pick_poster(wlines),
             head=work_json_ld(work_id, wlines, name, page_url(rel)),
             **work_body(work_id, wlines, sources or {}, as_of=as_of, publisher_slugs=slugs), **common)
        n_work_pages += 1
    site_url = site_base()
    missing = missing_anilist(works)
    written.append(page(
        out_dir, "missing-anilist/index.html", "missing_anilist.html", "OpenTomeDB — Works without an AniList id",
        "data", n_missing=fmt(len(missing)), n_works=fmt(len(works)),
        description=f"{fmt(len(missing))} of the {fmt(len(works))} works in the OpenTome catalogue have no AniList "
                    "id on any edition: the list, and a CSV of it.",
        rows="".join(f'<tr><td><a href="../w/{e(w)}/">{e(n)}</a></td><td>{e(", ".join(market_name(m) for m in ms))}'
                     f'</td><td>{fmt(k)}</td></tr>' for w, n, ms, k in missing), **common))
    buf = io.StringIO()
    out_csv = csv.writer(buf, lineterminator="\n")
    out_csv.writerow(["work_id", "name", "markets", "editions", "url"])
    out_csv.writerows([csv_cell(w), csv_cell(n), csv_cell("; ".join(market_name(m) for m in ms)), k,
                       f"{site_url}/w/{w}/"] for w, n, ms, k in missing)
    (out_dir / "missing-anilist" / "works.csv").write_text(buf.getvalue(), encoding="utf-8")
    moved = retired_works(db_path, works)
    for old, new in sorted(moved.items()):
        name = work_name(works[new])
        page(out_dir, f"w/{old}/index.html", "moved.html", f"OpenTomeDB — {name} (moved)", "browse",
             head=f'<meta http-equiv="refresh" content="0; url=../{e(new)}/">',
             canonical=f"{site_url}/w/{new}/", description=f"{name}: this work id was merged; its page has moved.",
             href=f"../{e(new)}/", work=e(name), old_id=e(old), **common)

    # search: one page and one JSON index of every work
    (out_dir / "search").mkdir(exist_ok=True)
    index_json = json.dumps(search_index(works), ensure_ascii=False, separators=(",", ":"))
    (out_dir / "search" / "works.json").write_text(index_json, encoding="utf-8")
    written.append(("search/works.json", len(index_json.encode("utf-8"))))
    written.append(page(out_dir, "search/index.html", "search.html", "OpenTomeDB — Search", "search",
                        description=f"Search the {fmt(len(works))} works of the OpenTome catalogue by title, "
                                    "original title or author.",
                        n_works=fmt(len(works)), **common))

    # upcoming: a page by month and an RSS file
    items = upcoming_items(works, as_of)
    up_counts = Counter(i["medium"] for i in items)

    def up_href(m):
        return "./" if m is None else upcoming_feed(m)[1]
    # every medium in the catalogue gets a page and a feed, so a feed's address stays put in a week with
    # nothing dated ahead; the link row lists the media that have upcoming volumes
    for m in [None] + media_of(ln["medium"] for lns in works.values() for ln in lns):
        sel = items if m is None else [i for i in items if i["medium"] == m]
        feed, page_path = upcoming_feed(m)
        rss = upcoming_rss(sel, site_url, build_label, medium=m)
        (out_dir / feed).write_text(rss, encoding="utf-8")
        written.append((feed, len(rss.encode("utf-8"))))
        heading = "Upcoming" if m is None else f"Upcoming · {medium_plural(m)}"
        feed_title = f"OpenTome — upcoming {medium_name(m) + ' ' if m else ''}volumes"
        written.append(page(
            out_dir, f"upcoming/{page_path or 'index.html'}", "upcoming.html", f"OpenTomeDB — {heading}", "upcoming",
            description=f"{fmt(len(sel))} upcoming {medium_name(m) + ' ' if m else ''}volumes with a release date "
                        f"in the OpenTome catalogue, by month, as of {as_of}; also as an RSS feed.",
            head=f'<link rel="alternate" type="application/rss+xml" title="{e(feed_title)}" href="../{e(feed)}">',
            heading=e(heading), n_items=fmt(len(sel)), what=e(f"{medium_name(m)} volumes" if m else "volumes"),
            as_of=e(as_of), feed=e(feed), media_nav=medium_links(up_counts, m, up_href), groups=upcoming_html(sel),
            **common))

    # publishers: an index and a page each
    pub_rows = []
    for slug, g in sorted(pubs.items(), key=lambda kv: (kv[1]["name"].casefold(), kv[0])):
        name, eds = g["name"], g["editions"]
        if g["spellings"]:     # the merge is visible in the build log, to catch two publishers that read alike
            print(f"publisher {slug}: {name} <- {' | '.join(g['spellings'])}")
        markets = sorted({ln["language"] or "?" for _w, _n, ln in eds}, key=lambda m: (LANG_ORDER.get(m, 4), m))
        n_vol = sum(len(_numbers(ln)) for _w, _n, ln in eds)
        pub_rows.append(f'<tr><td><a href="{e(slug)}/">{e(name)}</a></td><td>{fmt(len(eds))}</td>'
                        f'<td>{fmt(n_vol)}</td><td>{e(", ".join(market_name(m) for m in markets))}</td></tr>')
        spellings = (f'<p class="source-note">Also recorded as: {e(", ".join(g["spellings"]))}.</p>'
                     if g["spellings"] else "")
        page(out_dir, f"publishers/{slug}/index.html", "publisher.html", f"OpenTomeDB — {name}", "browse",
             description=f"{name}: {fmt(len(eds))} edition{'s' if len(eds) != 1 else ''} and {fmt(n_vol)} "
                         f"volume{'s' if n_vol != 1 else ''} in the OpenTome catalogue "
                         f"({', '.join(market_name(m) for m in markets)}).",
             publisher=e(name), n_editions=fmt(len(eds)), spellings=spellings,
             editions=publisher_page_html(eds, as_of), **common)
    written.append(page(out_dir, "publishers/index.html", "publishers.html", "OpenTomeDB — Publishers", "browse",
                        description=f"The {fmt(len(pubs))} publishers in the OpenTome catalogue, with their "
                                    "editions, volumes and markets.",
                        n_publishers=fmt(len(pubs)), rows="".join(pub_rows), **common))

    # for search engines: every page that is its own address, and where the list is
    sitemap = ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
               + "".join(f"<url><loc>{e(u)}</loc></url>\n" for u in _LISTED) + "</urlset>\n")
    robots = f"User-agent: *\nAllow: /\n\nSitemap: {site_url}/sitemap.xml\n"
    for rel, text in (("sitemap.xml", sitemap), ("robots.txt", robots)):
        (out_dir / rel).write_text(text, encoding="utf-8")
        written.append((rel, len(text.encode("utf-8"))))

    for rel, size in written:
        print(f"{size:>10,}  {rel}")
    print(f"{n_work_pages:,} work pages under w/ (+{len(moved):,} moved), {len(pubs):,} publisher pages under publishers/")
    print(f"{len(written) + n_work_pages + len(pubs)} files → {out_dir}  ({build_label})")


if __name__ == "__main__":
    args = sys.argv[1:]
    src = None
    if len(args) == 5 and args[3] == "--sources":
        sys.path.insert(0, str(REPO_DIR / "export"))
        import value_sources
        src = value_sources.volume_sources(args[4], args[0])
        args = args[:3]
    if len(args) != 3:
        sys.exit(__doc__.strip().splitlines()[2].strip())
    build(*args, sources=src)
