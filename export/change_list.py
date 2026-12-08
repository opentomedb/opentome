"""What changed between two catalogue files: every column of every table, read from the files themselves.

    python3 export/change_list.py NEW OLD --out PREFIX [--summary PATH]

Writes PREFIX.md (what to read: per table the rows gone and new, and per column how many cells changed and
how) and PREFIX.tsv (one line per difference). It reports; it never judges, and it changes neither file.

Why it exists: on 2026-12-08 a release was read from a hand-written comparison of eight columns of `volumes`,
and `release_date_type` (147 rows) and `volumes_special` (19 rows) went out unread. Nothing here is a list of
names: the tables and their columns come from the two files, so a column added tomorrow is compared tomorrow.

"Every table" is every table the file holds, SQLite's own included, and `sqlite_master` with them: what the
file defines (tables, indexes, views, triggers) is compared like rows, so an index dropped or a constraint
changed is a difference although no row moved.

How rows are matched (the first that identifies every row in BOTH files): the public id (`tome_id`), the
table's declared key, the shortest run of its leading columns. A table nothing identifies is compared as whole
rows, counted one by one. Whatever the match, every row of both files is either compared in every column or
listed as gone or new, so a poor match can make the list longer but never shorter.

The lines of the list, by their `column` field (one count everywhere: the page's headline, the log line and
differences() all say how many lines the list has):

    a column's name   one cell. A column only one file has is listed value by value, with nothing on the
                      side of the file that has no such column (a renamed column hides no value)
    -row / +row       a row gone / new, whole, in every column of its own file
    -column / +column a column only the old / new file has
    -table / +table   a table only the old / new file has (its rows follow as -row / +row)
    ~row-number       the one thing counted and not listed, below

A table's own row number is counted, not listed: one new row renumbers every row after it, which says nothing
about any of them. A column is taken for a row number only when all of this holds: it is SQLite's row number
under another name (the table's single key, declared INTEGER, in a table that has row numbers); the rows are
matched by something else; its values are 1 to N in both files; no table declares a reference to it; and no
other table has a column of its name. `volumes.id` is one. `series.gcd_series_id` is not: it is the public
whole-number id that volumes, aliases and specials carry, and two series trading ids was counted as "row
numbers" by the first version of this rule (review, 2026-12-08). The line says how many rows it differs on and
whether the rows both files have are still in the same order.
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
DEFINITIONS = "sqlite_master"
DEFINITION_COLUMNS = ["type", "name", "tbl_name", "sql"]     # not rootpage: where a thing sits in the file, not what it is


class _Absent:
    """The side of a difference where the file has no such column."""

    def __repr__(self):
        return "(no column)"


ABSENT = _Absent()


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
    """({table: (columns in declared order, declared key columns in key order, a row-number candidate or None)},
    {(table, column) some table declares a reference to, in lower case}).
    The candidate is SQLite's own row number under another name: a key of exactly one column declared INTEGER
    that has no index of its own (the key of a WITHOUT ROWID table has one: that is a key, not a row number).
    Every table the file holds is here, SQLite's own included, and the definitions themselves."""
    out, referred = {}, set()
    names = [name for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    for name in names:
        info = db.execute("PRAGMA table_info(%s)" % _q(name)).fetchall()
        declared = [c[1] for c in sorted(info, key=lambda c: c[5]) if c[5]]
        whole = [c[1] for c in info if c[5] and (c[2] or "").upper() == "INTEGER"]
        own_index = any(i[3] == "pk" for i in db.execute("PRAGMA index_list(%s)" % _q(name)))
        out[name] = ([c[1] for c in info], declared,
                     whole[0] if len(declared) == 1 and whole and not own_index else None)
    lower = {name.lower(): name for name in out}
    for name in names:
        for fk in db.execute("PRAGMA foreign_key_list(%s)" % _q(name)):
            target = lower.get((fk[2] or "").lower())
            # REFERENCES t with no column named means t's key
            for column in ([fk[4]] if fk[4] else out[target][1] if target else []):
                referred.add(((fk[2] or "").lower(), column.lower()))
    out[DEFINITIONS] = (list(DEFINITION_COLUMNS), ["type", "name"], None)
    return out, referred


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
        cols = tables.get("series", ([],))[0]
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


def _compare_table(name, old, new, label, row_number=None):
    """old / new: (columns, declared key, rows) of each file, or None where the file has no such table.
    row_number: the column that may be the table's own row number (compare() has ruled out one another table
    names or refers to), or None."""
    old_cols, _, old_rows = old or (new[0], [], [])          # a table one file lacks: the same columns, no rows
    new_cols, declared, new_rows = new or (old[0], old[1], [])
    both = bool(old and new)
    shared = [c for c in new_cols if c in old_cols]
    only_new = [c for c in new_cols if c not in old_cols] if both else []
    only_old = [c for c in old_cols if c not in new_cols] if both else []
    t = {"name": name, "only_in": None if both else ("new" if new else "old"), "columns": shared,
         "columns_added": [], "columns_removed": [], "rows_old": len(old_rows), "rows_new": len(new_rows),
         "added": [], "removed": [], "changed": [], "renumbered": None}
    for target, cols, mine, rows in (("columns_added", new_cols, only_new, new_rows),
                                     ("columns_removed", old_cols, only_old, old_rows)):
        for c in mine:
            i = cols.index(c)
            t[target].append({"column": c, "filled": sum(1 for r in rows if not _empty(r[i]))})

    def project(cols, rows):
        if cols == shared:
            return rows
        idx = [cols.index(c) for c in shared]
        return [tuple(r[i] for i in idx) for r in rows]

    a = project(old_cols, old_rows) if old else []
    b = project(new_cols, new_rows) if new else []
    key = _pick_key(shared, declared, a, b)
    t["key"] = key

    def entry(cols, row, k):
        d = dict(zip(cols, row))
        group, lab = label(d)
        return {"key": k, "group": group, "label": lab, "row": d}

    def one_file(cols, mine, row, k, group, lab, side, d=None):
        """The values of the columns only this file has: a difference each, nothing on the other side."""
        for c in mine:
            value = row[cols.index(c)]
            if value is None:
                continue
            cell = {"key": k, "group": group, "label": lab, "column": c, "old": ABSENT, "new": ABSENT, side: value}
            if d is not None:
                cell["row"] = d
            t["changed"].append(cell)

    if key is None:                                          # whole rows, counted one by one
        ca, cb = Counter(a), Counter(b)
        t["removed"] = [entry(shared, r, ()) for r in _sorted((ca - cb).elements())]
        t["added"] = [entry(shared, r, ()) for r in _sorted((cb - ca).elements())]
        # no row of one file can be told to be a row of the other: a column only one file has is listed for
        # every row of that file, each named by the row itself
        for cols, mine, rows, projected, side in ((old_cols, only_old, old_rows, a, "old"),
                                                  (new_cols, only_new, new_rows, b, "new")):
            if mine:
                for row, p in zip(rows, projected):
                    d = dict(zip(shared, p))
                    group, lab = label(d)
                    one_file(cols, mine, row, tuple(p), group, lab, side, d)
    else:
        ka, kb = [old_cols.index(c) for c in key], [new_cols.index(c) for c in key]
        rest = [(c, old_cols.index(c), new_cols.index(c)) for c in shared if c not in key]
        same_shape = old_cols == new_cols
        by_a = {tuple(r[i] for i in ka): r for r in old_rows}
        by_b = {tuple(r[i] for i in kb): r for r in new_rows}
        t["removed"] = [entry(old_cols, by_a[k], k) for k in _sorted(set(by_a) - set(by_b))]
        t["added"] = [entry(new_cols, by_b[k], k) for k in _sorted(set(by_b) - set(by_a))]
        numbered = None
        if row_number in shared and key != [row_number]:
            ja, jb = old_cols.index(row_number), new_cols.index(row_number)
            # 1 to N in both files: a place in the table, and nothing else
            if all(sorted(r[j] for r in rows) == list(range(1, len(rows) + 1))
                   for rows, j in ((old_rows, ja), (new_rows, jb))):
                numbered = row_number
        moved, places = 0, []
        for k in _sorted(set(by_a) & set(by_b)):
            ra, rb = by_a[k], by_b[k]
            if numbered:
                places.append((ra[ja], rb[jb]))
            if same_shape and ra == rb and all(type(x) is type(y) for x, y in zip(ra, rb)):
                continue
            group, lab = label(dict(zip(new_cols, rb)))
            for c, i, j in rest:
                if _same(ra[i], rb[j]):
                    continue
                if c == numbered:
                    moved += 1
                    continue
                t["changed"].append({"key": k, "group": group, "label": lab, "column": c, "old": ra[i], "new": rb[j]})
            one_file(old_cols, only_old, ra, k, group, lab, "old")
            one_file(new_cols, only_new, rb, k, group, lab, "new")
        if moved:
            places.sort()
            t["renumbered"] = {"column": numbered, "cells": moved,
                               "same_order": all(places[i][1] < places[i + 1][1] for i in range(len(places) - 1))}
    touched = {c["column"] for c in t["changed"]} | ({t["renumbered"]["column"]} if t["renumbered"] else set())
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
        (new_tables, new_referred), (old_tables, old_referred) = _tables(dbs["new"]), _tables(dbs["old"])
        label = _labeller(dbs["old"], dbs["new"], old_tables, new_tables)
        referred, named = new_referred | old_referred, {}
        for tables in (new_tables, old_tables):
            for name, (cols, _, _) in tables.items():
                for c in cols:
                    named.setdefault(c.lower(), set()).add(name.lower())
        result["tables"] = []
        for name in sorted(set(new_tables) | set(old_tables)):
            sides = []
            for side, tables in (("old", old_tables), ("new", new_tables)):
                if name in tables:
                    cols, declared, _ = tables[name]
                    sides.append((cols, declared, _read(dbs[side], name, cols)))
                else:
                    sides.append(None)
            # a row number is the same column in both files, which no table refers to and no other table names
            row_number = new_tables[name][2] if name in new_tables and name in old_tables else None
            if row_number and (row_number != old_tables[name][2] or (name.lower(), row_number.lower()) in referred
                               or named[row_number.lower()] != {name.lower()}):
                row_number = None
            result["tables"].append(_compare_table(name, sides[0], sides[1], label, row_number))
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


def _count(t):
    return (len(t["added"]) + len(t["removed"]) + len(t["changed"]) + len(t["columns_added"])
            + len(t["columns_removed"]) + (1 if t["only_in"] else 0) + (1 if t["renumbered"] else 0))


def differences(result):
    """How many lines the list has: the one count the page, the log line and the list share."""
    return sum(_count(t) for t in result["tables"])


def _n(count, word="difference"):
    return "%s %s%s" % (format(count, ","), word, "" if count == 1 else "s")


def _side(value):
    return "" if value is ABSENT else _j(value)


def render_tsv(result):
    """One line per difference (the module's docstring lists the kinds). Values are JSON, so NULL (null) and the
    empty string ("") differ and a tab or a line break never leaves its line; an empty field is a side that has
    nothing: no such row, column or table."""
    lines = ["table\tkey\tlabel\tcolumn\told\tnew"]
    for t in result["tables"]:
        if t["only_in"]:
            columns = _j(t["columns"])
            lines.append("\t".join((t["name"], "", "", "+table", "", columns) if t["only_in"] == "new"
                                   else (t["name"], "", "", "-table", columns, "")))
        for c in t["columns_removed"]:
            lines.append("\t".join((t["name"], "", "", "-column", _j(c["column"]), "")))
        for c in t["columns_added"]:
            lines.append("\t".join((t["name"], "", "", "+column", "", _j(c["column"]))))
        if t["renumbered"]:
            r = t["renumbered"]
            lines.append("\t".join((t["name"], "", "", "~row-number", "",
                                    _j({"column": r["column"], "rows": r["cells"], "same_order": r["same_order"]}))))
        for c in t["changed"]:
            lines.append("\t".join((t["name"], _j(list(c["key"])), c["label"], c["column"], _side(c["old"]), _side(c["new"]))))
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
        kinds["in the new column" if c["old"] is ABSENT else "in the column that is gone" if c["new"] is ABSENT else
              "filled" if a and not b else "emptied" if b and not a else
              "empty, spelled differently" if a and b else "replaced"] += 1
    kind = ", ".join("%d %s" % (n, k) for k, n in sorted(kinds.items()))
    show = lambda v: repr(v) if v is ABSENT else _j(v)
    pairs = Counter((show(c["old"]), show(c["new"])) for c in cells)
    if len(pairs) <= MD_PAIRS:
        whose = {}
        if len(cells) <= MD_CELLS:                           # few enough to say whose they are
            for c in cells:
                whose.setdefault((show(c["old"]), show(c["new"])), []).append(_who(c, key))
        what = "; ".join("%s → %s %d" % (_cut(a, MD_VALUE), _cut(b, MD_VALUE), n)
                         + (" (%s)" % ", ".join(whose[(a, b)]) if whose else "")
                         for (a, b), n in sorted(pairs.items(), key=lambda p: (-p[1], p[0])))
    else:
        listed = cells if len(cells) <= MD_CELLS else cells[:MD_EXAMPLES]
        what = ("" if len(cells) <= MD_CELLS else "%d different changes, e.g. " % len(pairs)) + "; ".join(
            "%s → %s (%s)" % (_cut(show(c["old"]), MD_VALUE), _cut(show(c["new"]), MD_VALUE), _who(c, key))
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
    out += ["", "%s in all; the list (`.tsv`) has one line for each." % _n(differences(result))]
    for t in result["tables"]:
        how = "matched by %s" % ", ".join(t["key"]) if t["key"] else "whole rows, counted one by one"
        rows = "%s → %s rows" % (format(t["rows_old"], ","), format(t["rows_new"], ","))
        title = t["name"] + (" (what the file defines: tables, indexes, views, triggers)" if t["name"] == DEFINITIONS else "")
        if t["only_in"]:
            out += ["", "### %s: %s (%s)" % (title, "a new table" if t["only_in"] == "new" else "the table is gone", rows)]
            continue
        if not _count(t):
            out += ["", "### %s: %s, %s: no differences in %s" % (title, rows, how, ", ".join(t["columns"]))]
            continue
        by_column = {}
        for c in t["changed"]:
            by_column.setdefault(c["column"], []).append(c)
        one_file = [c["column"] for c in t["columns_removed"] + t["columns_added"]]
        out += ["", "### %s: %s, %s" % (title, rows, how), "",
                "%s rows gone, %s new, %s cells changed in %d of %d columns." % (
                    format(len(t["removed"]), ","), format(len(t["added"]), ","), format(len(t["changed"]), ","),
                    len(by_column), len(t["columns"]) + len(one_file))]
        for word, cols in (("New column", t["columns_added"]), ("Column gone", t["columns_removed"])):
            for c in cols:
                out += ["", "%s: `%s` (%s rows with a value)." % (word, c["column"], format(c["filled"], ","))]
        if by_column:
            out += ["", "| column | cells | how | what |", "|---|---|---|---|"]
            out += [_column_line(c, by_column[c], t["key"]) for c in t["columns"] + one_file if c in by_column]
        if t["renumbered"]:
            r = t["renumbered"]
            out += ["", "`%s` is the table's own row number (1 to N in both files, and no other table has a column of "
                    "that name or refers to it): it differs on %s rows, counted and not listed one by one. The rows "
                    "found in both files are %s in both files." % (
                        r["column"], format(r["cells"], ","),
                        "in the same order" if r["same_order"] else "not in the same order")]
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
    print("change list: %s in %d of %d tables -> %s.md, %s.tsv" % (
        _n(differences(result)), sum(1 for t in result["tables"] if _count(t)), len(result["tables"]),
        args.out, args.out))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
