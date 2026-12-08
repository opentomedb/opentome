#!/usr/bin/env python3
"""What a publish says about itself (export/notice.py): the published file's counts in the site's words --
a series is a work, an edition is a release line -- for the Discord notice and the release notes.
Invented data only."""
import json, os, sqlite3, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import notice as N


def artifact(path, lines, volumes, label="opentome-2026-12-08"):
    """lines: [(line id, work id)]; volumes: {line id: how many}."""
    db = sqlite3.connect(path)
    db.executescript("""CREATE TABLE series(gcd_series_id INTEGER PRIMARY KEY, name TEXT, tome_work_id TEXT);
                        CREATE TABLE volumes(gcd_series_id INTEGER, volume_number TEXT);
                        CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);""")
    db.execute("INSERT INTO meta VALUES('gcd_dump', ?)", (label,))
    for sid, wid in lines:
        db.execute("INSERT INTO series VALUES(?, ?, ?)", (sid, "Kuro Quest", wid))
        db.executemany("INSERT INTO volumes VALUES(?, ?)", [(sid, str(n + 1)) for n in range(volumes.get(sid, 0))])
    db.commit()
    db.close()
    return path


class NoticeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        # two works; the first has a Japanese, an English and a French edition
        self.art = artifact(os.path.join(self.tmp.name, "a.sqlite"),
                            [(1, "w_a"), (2, "w_a"), (3, "w_a"), (4, "w_b")], {1: 1200, 2: 30, 3: 4})

    def test_a_series_is_a_work_and_an_edition_is_a_line(self):
        self.assertEqual(N.counts(self.art), (2, 4, 1234))

    def test_words_name_series_editions_and_volumes_with_thousands_separators(self):
        self.assertEqual(N.words(self.art), "2 series, 4 editions, 1,234 volumes")

    def test_one_of_each_is_singular(self):
        one = artifact(os.path.join(self.tmp.name, "one.sqlite"), [(1, "w_a")], {1: 1})
        self.assertEqual(N.words(one), "1 series, 1 edition, 1 volume")

    def test_discord_body_names_the_label_and_the_counts(self):
        self.assertEqual(N.discord_body(self.art), {"username": "OpenTome", "embeds": [{
            "title": "Catalogue published: opentome-2026-12-08", "color": 0x7a43b6,
            "url": "https://github.com/opentomedb/mangarr-metadata/releases/tag/opentome-2026-12-08",
            "description": "2 series, 4 editions, 1,234 volumes.\nMangarr picks it up on its next daily check."}]})

    def test_command_line_prints_the_words_and_the_body(self):
        script = os.path.join(HERE, "notice.py")
        r = subprocess.run([sys.executable, script, "words", self.art], capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout), (0, "2 series, 4 editions, 1,234 volumes\n"), r.stderr)
        r = subprocess.run([sys.executable, script, "discord", self.art], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout), N.discord_body(self.art))

    def test_a_file_without_a_label_is_refused(self):
        db = sqlite3.connect(self.art)
        db.execute("DELETE FROM meta")
        db.commit()
        db.close()
        with self.assertRaises(ValueError):
            N.discord_body(self.art)


if __name__ == "__main__":
    unittest.main()
