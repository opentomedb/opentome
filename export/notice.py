#!/usr/bin/env python3
"""What a publish says about itself (2026-12-08).

The published file's `series` table holds one row per release line, so the publish notice and the release notes
used to call the 13,235 editions "series" while the site and its pages say 5,031 series and 13,235 editions.
One place for the words: a series is a work (`tome_work_id`), an edition is a release line (a `series` row).

    python3 export/notice.py words <artifact>      5,031 series, 13,235 editions, 123,883 volumes
    python3 export/notice.py discord <artifact>    the Discord webhook body of the publish notice, as JSON
"""
import json, sqlite3, sys

RELEASES = "https://github.com/opentomedb/mangarr-metadata/releases/tag/"


def _db(path):
    return sqlite3.connect("file:%s?mode=ro" % path, uri=True)


def counts(path):
    """(series, editions, volumes) of a published file."""
    db = _db(path)
    try:
        return (db.execute("SELECT COUNT(DISTINCT tome_work_id) FROM series").fetchone()[0],
                db.execute("SELECT COUNT(*) FROM series").fetchone()[0],
                db.execute("SELECT COUNT(*) FROM volumes").fetchone()[0])
    finally:
        db.close()


def words(path):
    series, editions, volumes = counts(path)
    return "%s series, %s edition%s, %s volume%s" % (
        format(series, ","), format(editions, ","), "" if editions == 1 else "s",
        format(volumes, ","), "" if volumes == 1 else "s")


def label(path):
    db = _db(path)
    try:
        row = db.execute("SELECT value FROM meta WHERE key='gcd_dump'").fetchone()
    finally:
        db.close()
    if not row or not row[0]:
        raise ValueError("%s carries no meta.gcd_dump: not a built catalogue file" % path)
    return row[0]


def discord_body(path):
    """The publish notice for the Discord server's announcements channel."""
    version = label(path)
    return {"username": "OpenTome", "embeds": [{
        "title": "Catalogue published: " + version, "color": 0x7a43b6, "url": RELEASES + version,
        "description": words(path) + ".\nMangarr picks it up on its next daily check."}]}


def main(argv):
    if len(argv) != 2 or argv[0] not in ("words", "discord"):
        sys.stderr.write(__doc__)
        return 2
    print(words(argv[1]) if argv[0] == "words" else json.dumps(discord_body(argv[1])))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
