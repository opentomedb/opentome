"""What changed between two catalogue files: every column of every table, read from the files themselves.

    python3 export/change_list.py NEW OLD --out PREFIX [--summary PATH]

Writes PREFIX.md (what to read: per table the rows gone and new, and per column how many cells changed and
how) and PREFIX.tsv (one line per difference: a changed cell, a row gone, a new row). It reports; it never
judges, and it changes neither file.

Why it exists: on 2026-12-08 a release was read from a hand-written comparison of eight columns of `volumes`,
and `release_date_type` (147 rows) and `volumes_special` (19 rows) went out unread. Nothing here is a list of
names: the tables and their columns come from the two files, so a column added tomorrow is compared tomorrow.

How rows are matched (the first that identifies every row in BOTH files): the public id (`tome_id`), the
table's declared key, the shortest run of its leading columns. A table nothing identifies is compared as whole
rows, counted one by one. Whatever the match, every row of both files is either compared in every column or
listed as gone or new, so a poor match can make the list longer but never shorter.

One kind of cell is counted and not listed: a table's own row number (its single whole-number key, `volumes.id`)
where the rows are matched by something else. One new row renumbers every row after it, which says nothing
about any of them; the summary says how many moved.
"""
import argparse
import hashlib
import json
import os
import sqlite3
import sys
from collections import Counter
from urllib.request import pathname2url

MD_VALUE = 40            # characters of a value shown in the summary (the list has it whole)
MD_LABEL = 60
MD_PAIRS = 6             # a column with at most this many different changes is tallied change by change
MD_CELLS = 12            # ... and one with at most this many changed cells is shown cell by cell
MD_EXAMPLES = 3
MD_ROWS = 12             # rows (or series) gone / new named per table
NAMED_BY_LABEL = ("gcd_series_id", "tome_id", "volume_number", "volume_label")   # key parts a label already says


def _q(name):
    return '"%s"' % name.replace('"', '""')


def _open(path):
    if not os.path.isfile(path):
        raise SystemExit("change_list: no such file: %s" % path)
    return sqlite3.connect("file:%s?mode=ro" % pathname2url(os.path.abspath(path)), uri=True)


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _tables(db):
    """{table: (columns in declared order, declared key columns in key order, its row-number column or None)}.
    The row number is SQLite's own: a key of exactly one column declared INTEGER."""
    out = {}
    for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"):
        info = db.execute("PRAGMA table_info(%s)" % _q(name)).fetchall()
        declared = [c[1] for c in sorted(info, key=lambda c: c[5]) if c[5]]
        whole = [c[1] for c in info if c[5] and (c[2] or "").upper() == "INTEGER"]
        out[name] = ([c[1] for c in info], declared, whole[0] if len(declared) == 1 and whole else None)
    return out


def _read(db, table, columns):
    if db is None or not columns:
        return []
    return db.execute("SELECT %s FROM %s" % (", ".join(_q(c) for c in columns), _q(table))).fetchall()


def _order(value):
    """A sort position for one value of any SQLite type (None first, then numbers, then text, then blobs)."""
    if value is None:
        return (0, 0)
    if isinstance(value, (int, float)):
        return (1, value)
    if isinstance(value, bytes):
        return (3, value.hex())
    return (2, str(value))


def _sorted(rows, key=lambda r: r):
    return sorted(rows, key=lambda r: tuple(_order(v) for v in key(r)))


def _same(a, b):
    return type(a) is type(b) and a == b


def _empty(v):
    return v is None or v == ""


def _pick_key(columns, declared, old_rows, new_rows):
    """The columns that match a row of one file to its row in the other, or None."""
    at = {c: i for i, c in enumerate(columns)}
    candidates = []
    if "tome_id" in at:
        candidates.append(["tome_id"])
    if declared and all(c in at for c in declared):
        candidates.append(list(declared))
    candidates += [columns[:n] for n in range(1, len(columns) + 1)]
    for cand in candidates:
        idx = [at[c] for c in cand]
        if all(len({tuple(r[i] for i in idx) for r in rows}) == len(rows) for rows in (old_rows, new_rows)):
            return cand
    return None


def _labeller(old_db, new_db, old_tables, new_tables):
    """row -> ("Series name [language]", "Series name [language] #number") for a row that names a series by
    `gcd_series_id`, else ("", "")."""
    names = {}
    for db, tables in ((old_db, old_tables), (new_db, new_tables)):         # the new file's name wins
        cols = tables.get("series", ([], []))[0]
        if db is not None and "gcd_series_id" in cols and "name" in cols:
            lang = _q("language") if "language" in cols else "NULL"
            for sid, name, language in db.execute("SELECT gcd_series_id, name, %s FROM series" % lang):
                names[sid] = "%s [%s]" % (name, language) if language else "%s" % name

    def label(row):
        if "gcd_series_id" not in row or row["gcd_series_id"] not in names:
            return "", ""
        number = row.get("volume_number", row.get("volume_label"))
        return names[row["gcd_series_id"]], names[row["gcd_series_id"]] + ("" if number is None else " #%s" % number)
    return label


def _compare_table(name, old, new, label):
    """old / new: (columns, declared key, rows) of each file, or None where the file has no such table."""
    old_cols, _, _, old_rows = old or ([], [], None, [])
    new_cols, declared, row_number, new_rows = new or old
    if new is None:
        new_rows = []
    shared = [c for c in new_cols if c in old_cols] if old and new else list(new_cols)
    t = {"name": name, "only_in": None if old and new else ("new" if new else "old"), "columns": shared,
         "columns_added": [], "columns_removed": [], "rows_old": len(old_rows), "rows_new": len(new_rows),
         "added": [], "removed": [], "changed": [], "renumbered": None}

    def project(cols, rows):
        idx = [cols.index(c) for c in shared]
        return [tuple(r[i] for i in idx) for r in rows]

    for target, cols, other, rows in (("columns_added", new_cols, old_cols, new_rows),
                                      ("columns_removed", old_cols, new_cols, old_rows)):
        if old and new:
            for c in cols:
                if c not in other:
                    i = cols.index(c)
                    t[target].append({"column": c, "filled": sum(1 for r in rows if not _empty(r[i]))})
    a = project(old_cols, old_rows) if old else []
    b = project(new_cols, new_rows) if new else []
    key = _pick_key(shared, declared, a, b)
    t["key"] = key

    def entry(row, k):
        d = dict(zip(shared, row))
        group, lab = label(d)
        return {"key": k, "group": group, "label": lab, "row": d}

    if key is None:                                          # whole rows, counted one by one
        ca, cb = Counter(a), Counter(b)
        t["removed"] = [entry(r, ()) for r in _sorted((ca - cb).elements())]
        t["added"] = [entry(r, ()) for r in _sorted((cb - ca).elements())]
    else:
        idx = [shared.index(c) for c in key]
        rest = [i for i in range(len(shared)) if i not in idx]
        numbered = shared.index(row_number) if row_number in shared and key != [row_number] else None
        moved = 0
        by_a = {tuple(r[i] for i in idx): r for r in a}
        by_b = {tuple(r[i] for i in idx): r for r in b}
        t["removed"] = [entry(by_a[k], k) for k in _sorted(set(by_a) - set(by_b))]
        t["added"] = [entry(by_b[k], k) for k in _sorted(set(by_b) - set(by_a))]
        for k in _sorted(set(by_a) & set(by_b)):
            ra, rb = by_a[k], by_b[k]
            if ra == rb and all(type(ra[i]) is type(rb[i]) for i in rest):
                continue
            group, lab = label(dict(zip(shared, rb)))
            for i in rest:
                if _same(ra[i], rb[i]):
                    continue
                if i == numbered:
                    moved += 1
                    continue
                t["changed"].append({"key": k, "group": group, "label": lab, "column": shared[i],
                                     "old": ra[i], "new": rb[i]})
        if moved:
            t["renumbered"] = {"column": row_number, "cells": moved}
    touched = {c["column"] for c in t["changed"]} | ({row_number} if t["renumbered"] else set())
    t["unchanged_columns"] = [c for c in shared if c not in touched]
    return t


def compare(new_path, old_path):
    """Every difference between two catalogue files -> {"new", "old", "tables": [one entry per table]}."""
    result = {}
    dbs = {}
    for side, path in (("new", new_path), ("old", old_path)):
        dbs[side] = _open(path)
        result[side] = {"file": os.path.basename(path), "sha256": _sha256(path), "bytes": os.path.getsize(path)}
    try:
        new_tables, old_tables = _tables(dbs["new"]), _tables(dbs["old"])
        label = _labeller(dbs["old"], dbs["new"], old_tables, new_tables)
        result["tables"] = []
        for name in sorted(set(new_tables) | set(old_tables)):
            sides = []
            for side, tables in (("old", old_tables), ("new", new_tables)):
                if name in tables:
                    cols, declared, row_number = tables[name]
                    sides.append((cols, declared, row_number, _read(dbs[side], name, cols)))
                else:
                    sides.append(None)
            result["tables"].append(_compare_table(name, sides[0], sides[1], label))
    finally:
        for db in dbs.values():
            db.close()
    return result


def _j(value):
    return json.dumps(value, ensure_ascii=False, default=lambda b: "blob:" + bytes(b).hex())


def _cut(text, limit):
    return text if len(text) <= limit else text[:limit - 1] + "…"


def _cell(text):
    return text.replace("|", "\\|")


def differences(result):
    return sum(len(t["added"]) + len(t["removed"]) + len(t["changed"]) + len(t["columns_added"])
               + len(t["columns_removed"]) + (1 if t["only_in"] or t["renumbered"] else 0) for t in result["tables"])


def render_tsv(result):
    """One line per difference: a changed cell, or a whole row gone (-row) or new (+row). Values are JSON, so
    NULL (null) and the empty string ("") differ and a tab or a line break never leaves its line."""
    lines = ["table\tkey\tlabel\tcolumn\told\tnew"]
    for t in result["tables"]:
        for c in t["changed"]:
            lines.append("\t".join((t["name"], _j(list(c["key"])), c["label"], c["column"], _j(c["old"]), _j(c["new"]))))
        for r in t["removed"]:
            lines.append("\t".join((t["name"], _j(list(r["key"])), r["label"], "-row", _j(r["row"]), "")))
        for r in t["added"]:
            lines.append("\t".join((t["name"], _j(list(r["key"])), r["label"], "+row", "", _j(r["row"]))))
    return "\n".join(x.replace("\n", " ") for x in lines) + "\n"


def _plain(value):
    return value if isinstance(value, str) else _j(value)


def _who(entry, key):
    """A row, for a reader: its label, and whatever else of its key the label does not already say."""
    named = dict(zip(key, entry["key"])) if key else entry.get("row", {})
    more = [_plain(v) for c, v in named.items() if not (entry["label"] and c in NAMED_BY_LABEL)]
    label = _cut(entry["group"], MD_LABEL) + entry["label"][len(entry["group"]):]       # the number is never cut
    return ": ".join(x for x in (label, _cut(", ".join(more), MD_LABEL)) if x)


def _column_line(column, cells, key):
    kinds = Counter()
    for c in cells:
        a, b = _empty(c["old"]), _empty(c["new"])
        kinds["filled" if a and not b else "emptied" if b and not a else
              "empty, spelled differently" if a and b else "replaced"] += 1
    kind = ", ".join("%d %s" % (n, k) for k, n in sorted(kinds.items()))
    pairs = Counter((_j(c["old"]), _j(c["new"])) for c in cells)
    if len(pairs) <= MD_PAIRS:
        whose = {}
        if len(cells) <= MD_CELLS:                           # few enough to say whose they are
            for c in cells:
                whose.setdefault((_j(c["old"]), _j(c["new"])), []).append(_who(c, key))
        what = "; ".join("%s → %s %d" % (_cut(a, MD_VALUE), _cut(b, MD_VALUE), n)
                         + (" (%s)" % ", ".join(whose[(a, b)]) if whose else "")
                         for (a, b), n in sorted(pairs.items(), key=lambda p: (-p[1], p[0])))
    else:
        listed = cells if len(cells) <= MD_CELLS else cells[:MD_EXAMPLES]
        what = ("" if len(cells) <= MD_CELLS else "%d different changes, e.g. " % len(pairs)) + "; ".join(
            "%s → %s (%s)" % (_cut(_j(c["old"]), MD_VALUE), _cut(_j(c["new"]), MD_VALUE), _who(c, key))
            for c in listed)
    return "| %s | %d | %s | %s |" % (column, len(cells), kind, _cell(what))


def _row_line(word, rows, key):
    """Rows gone or new: a series with several is named once with its count, the largest first."""
    groups = Counter(r["group"] for r in rows if r["group"])
    items, seen = [], set()
    for r in rows:
        if groups.get(r["group"], 0) > 1:
            if r["group"] not in seen:
                seen.add(r["group"])
                items.append((groups[r["group"]], "%s ×%d" % (_cut(r["group"], MD_LABEL), groups[r["group"]])))
        else:
            items.append((1, _who(r, key)))
    items.sort(key=lambda x: -x[0])
    left = sum(n for n, _ in items[MD_ROWS:])
    more = "" if not left else ", and %d more (in the list)" % left
    return "%s (%d): %s%s" % (word, len(rows), ", ".join(text for _, text in items[:MD_ROWS]), more)


def render_md(result):
    """What to read before a release: per table the rows gone and new, per column the cells that changed."""
    new, old = result["new"], result["old"]
    out = ["## What changed: `%s` against `%s`" % (new["file"], old["file"]), "",
           "| | sha256 | bytes |", "|---|---|---|",
           "| new | `%s` | %s |" % (new["sha256"], format(new["bytes"], ",")),
           "| old | `%s` | %s |" % (old["sha256"], format(old["bytes"], ",")), "",
           "Every column of every table in either file was compared. The tables and columns are read from the "
           "files, not from a list of names."]
    if not differences(result):
        out += ["", "No differences: the two files hold the same rows in every table (%s)."
                % ", ".join("%s %s" % (t["name"], format(t["rows_new"], ",")) for t in result["tables"])]
        return "\n".join(out) + "\n"
    out += ["", "%s differences in all; the list (`.tsv`) has one line for each." % format(
        sum(len(t["added"]) + len(t["removed"]) + len(t["changed"]) for t in result["tables"]), ",")]
    for t in result["tables"]:
        how = "matched by %s" % ", ".join(t["key"]) if t["key"] else "whole rows, counted one by one"
        rows = "%s → %s rows" % (format(t["rows_old"], ","), format(t["rows_new"], ","))
        if t["only_in"]:
            out += ["", "### %s: %s (%s)" % (t["name"], "a new table" if t["only_in"] == "new" else "the table is gone", rows)]
            continue
        quiet = not (t["added"] or t["removed"] or t["changed"] or t["columns_added"] or t["columns_removed"]
                     or t["renumbered"])
        if quiet:
            out += ["", "### %s: %s, %s: no differences in %s" % (t["name"], rows, how, ", ".join(t["columns"]))]
            continue
        by_column = {}
        for c in t["changed"]:
            by_column.setdefault(c["column"], []).append(c)
        out += ["", "### %s: %s, %s" % (t["name"], rows, how), "",
                "%s rows gone, %s new, %s cells changed in %d of %d columns." % (
                    format(len(t["removed"]), ","), format(len(t["added"]), ","), format(len(t["changed"]), ","),
                    len(by_column), len(t["columns"]))]
        for word, cols in (("New column", t["columns_added"]), ("Column gone", t["columns_removed"])):
            for c in cols:
                out += ["", "%s: `%s` (%s rows with a value)." % (word, c["column"], format(c["filled"], ","))]
        if by_column:
            out += ["", "| column | cells | how | what |", "|---|---|---|---|"]
            out += [_column_line(c, by_column[c], t["key"]) for c in t["columns"] if c in by_column]
        if t["renumbered"]:
            out += ["", "`%s` is the table's own row number: it differs on %s rows, which a row gone or new before "
                    "them explains; not listed one by one." % (t["renumbered"]["column"], format(t["renumbered"]["cells"], ","))]
        if t["unchanged_columns"]:
            out += ["", "Unchanged: %s" % ", ".join(t["unchanged_columns"])]
        for word, rows_ in (("Gone", t["removed"]), ("New", t["added"])):
            if rows_:
                out += ["", _row_line(word, rows_, t["key"])]
    return "\n".join(out) + "\n"


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("new")
    ap.add_argument("old")
    ap.add_argument("--out", required=True, help="PREFIX: writes PREFIX.md and PREFIX.tsv")
    ap.add_argument("--summary", help="a file the summary is appended to (the run's page)")
    args = ap.parse_args(argv)
    result = compare(args.new, args.old)
    md, tsv = render_md(result), render_tsv(result)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    for ext, text in ((".md", md), (".tsv", tsv)):
        with open(args.out + ext, "w", encoding="utf8") as f:
            f.write(text)
    if args.summary:
        with open(args.summary, "a", encoding="utf8") as f:
            f.write(md)
    print("change list: %s differences in %d of %d tables -> %s.md, %s.tsv" % (
        format(len(tsv.splitlines()) - 1, ","),
        sum(1 for t in result["tables"] if t["added"] or t["removed"] or t["changed"]), len(result["tables"]),
        args.out, args.out))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
