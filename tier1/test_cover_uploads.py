"""tier1/cover_uploads.py -- the larger Open Library upload per edition (2026-11-29).

Plain asserts under a temporary cache root, run by `suite` in tier0/rebuild_all.sh."""
import os, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cover_uploads as U

U.CACHE_DIR = tempfile.mkdtemp(prefix="ol-covers-")


def test_covers_round_trip():
    assert U.read_covers("9781974714773") is None
    U.write_covers("9781974714773", [14848881, 14827114])
    assert U.read_covers("9781974714773") == [14848881, 14827114]
    assert not os.path.exists(os.path.join(U.CACHE_DIR, "isbn-9781974714773.json.part"))


def test_size_round_trip_and_staleness():
    assert U.size_needs_fetch(1) is True
    U.write_size(1, {"ok": True, "width": 250, "height": 375})
    assert U.read_size(1) == {"ok": True, "width": 250, "height": 375}
    assert U.size_needs_fetch(1) is False
    U.write_size(2, {"ok": False, "status": 404})
    assert U.size_needs_fetch(2) is False
    old = time.time() - (U.NEG_REFRESH_DAYS + 1) * 86400
    os.utime(U.id_path(2), (old, old))
    assert U.size_needs_fetch(2) is True


def test_best_cover_small_current_takes_largest_portrait():
    U.write_covers("A", [10, 11, 12, 13])
    U.write_size(10, {"ok": True, "width": 196, "height": 300})    # current, small
    U.write_size(11, {"ok": True, "width": 1280, "height": 1900})  # largest portrait
    U.write_size(12, {"ok": True, "width": 1500, "height": 900})   # landscape, never
    U.write_size(13, {"ok": True, "width": 600, "height": 900})
    assert U.best_cover("A", 10) == 11


def test_best_cover_keeps_a_good_current():
    U.write_covers("B", [20, 21])
    U.write_size(20, {"ok": True, "width": 450, "height": 675})
    U.write_size(21, {"ok": True, "width": 2000, "height": 3000})
    assert U.best_cover("B", 20) is None          # 450 is not small


def test_best_cover_needs_a_wider_candidate_and_breaks_ties_low():
    U.write_covers("C", [30, 31, 32, 33])
    U.write_size(30, {"ok": True, "width": 300, "height": 450})
    U.write_size(31, {"ok": True, "width": 300, "height": 500})    # not wider
    U.write_size(33, {"ok": True, "width": 800, "height": 1200})
    U.write_size(32, {"ok": True, "width": 800, "height": 1100})   # tie on width -> lowest id
    assert U.best_cover("C", 30) == 32


def test_best_cover_ignores_unusable_records():
    U.write_covers("D", [40, 41, 42, 43])
    U.write_size(40, {"ok": True, "width": 100, "height": 150})
    U.write_size(41, {"ok": True, "width": None, "height": 900})
    U.write_size(42, {"ok": False, "status": 404})
    assert U.best_cover("D", 40) is None          # 43 has no record, 41/42 unusable
    U.write_size(43, {"ok": True, "width": 700, "height": 1000})
    assert U.best_cover("D", 40) == 43


def test_best_cover_unknown_current_or_edition():
    assert U.best_cover("nope", 1) is None
    U.write_covers("E", [50, 51])
    U.write_size(51, {"ok": True, "width": 900, "height": 1300})
    assert U.best_cover("E", 50) is None          # current size unknown -> leave it
    U.write_size(50, {"ok": False, "status": 404})
    assert U.best_cover("E", 50) == 51            # a dead current is small


def test_best_cover_current_not_in_list():
    U.write_covers("F", [61])
    U.write_size(60, {"ok": True, "width": 200, "height": 300})
    U.write_size(61, {"ok": True, "width": 640, "height": 960})
    assert U.best_cover("F", 60) == 61


def test_parse_details_shapes():
    ans = {"ISBN:1": {"details": {"covers": [5, 5, -1, 0, 7]}},
           "ISBN:2": {"details": {}},
           "ISBN:3": {}}
    assert U.parse_details(["1", "2", "3", "4"], ans) == {"1": [5, 7], "2": [], "3": [], "4": []}


def test_plan_includes_current_id():
    U.CACHE_DIR = tempfile.mkdtemp(prefix="ol-plan-")
    U.write_covers("P", [71, 72])          # current 70 is not in the list
    U.write_covers("Q", [80])              # single upload: nothing to size
    U.write_size(72, {"ok": True, "width": 10, "height": 20})
    isbns, ids = U.plan({"P": 70, "Q": 80, "R": 90})
    assert isbns == ["R"] and ids == [70, 71]


def test_fetch_spends_budget_then_resumes():
    U.CACHE_DIR = tempfile.mkdtemp(prefix="ol-fetch-")
    calls = []

    def fake_get(url):
        calls.append(url)
        if "jscmd=details" in url:
            return 200, b'{"ISBN:X": {"details": {"covers": [1, 2]}}, "ISBN:Y": {"details": {"covers": [3]}}}'
        return 200, b'{"width": 500, "height": 750, "deleted": false, "failed": false}'
    U.get, U.sleep = fake_get, lambda s: None
    r = U.fetch({"X": 1, "Y": 3}, budget=2)
    assert r["details_batches"] == 1 and r["sizes"] == 1 and r["stopped"] == "budget"
    assert U.read_covers("X") == [1, 2] and U.read_covers("Y") == [3]
    assert r["left_ids"] == 1                     # one of X's two ids still unsized
    r = U.fetch({"X": 1, "Y": 3}, budget=10)
    assert r["requests"] == 1 and r["stopped"] is None and r["left_ids"] == 0
    assert len(calls) == 3 and "ISBN:X" in calls[0]


def test_fetch_stops_on_error_and_keeps_cache():
    U.CACHE_DIR = tempfile.mkdtemp(prefix="ol-err-")
    n = [0]

    def flaky(url):
        n[0] += 1
        if n[0] == 2:
            raise OSError("down")
        return 200, b'{"width": 300, "height": 450, "deleted": false, "failed": false}'
    U.get, U.sleep = flaky, lambda s: None
    U.write_covers("Z", [1, 2, 3])
    r = U.fetch({"Z": 1}, budget=10)
    assert r["sizes"] == 1 and r["stopped"] == "OSError" and U.read_size(1) is not None


def test_fetch_caches_404_and_backs_off_on_429():
    U.CACHE_DIR = tempfile.mkdtemp(prefix="ol-429-")
    answers = iter([(429, b""), (200, b'{"width": 1, "height": 2}'), (404, b"")])
    waits = []
    U.get, U.sleep = lambda url: next(answers), waits.append
    U.write_covers("W", [1, 2])
    r = U.fetch({"W": 1}, budget=10)
    assert r["sizes"] == 2 and U.read_size(1) == {"ok": True, "width": 1, "height": 2}
    assert U.read_size(2) == {"ok": False, "status": 404}
    assert max(waits) >= 2 * U.INTERVAL           # the 429 doubled the wait


def test_offline_and_zero_budget_make_no_requests():
    U.CACHE_DIR = tempfile.mkdtemp(prefix="ol-off-")
    U.get = lambda url: (_ for _ in ()).throw(AssertionError("no requests"))
    assert U.fetch({"V": 1}, budget=0)["stopped"] == "budget"
    os.environ["OL_COVER_OFFLINE"] = "1"
    try:
        assert U.fetch({"V": 1}, budget=5)["stopped"] == "offline"
    finally:
        del os.environ["OL_COVER_OFFLINE"]


def test_covers_run_swaps_the_claim_url():
    import json, sqlite3
    import covers as C, verify as V
    flat = tempfile.mkdtemp(prefix="ol-flat-")
    C.CACHE = V.CACHE = flat
    U.CACHE_DIR = os.path.join(flat, "ol-covers")
    with open(os.path.join(flat, "batch.json"), "w") as f:
        json.dump({"ISBN:9781974714773": {"cover": {"large": "https://covers.openlibrary.org/b/id/14848881-L.jpg"}}}, f)
    U.write_covers("9781974714773", [14848881, 14827114])
    U.write_size(14848881, {"ok": True, "width": 250, "height": 375})
    U.write_size(14827114, {"ok": True, "width": 1000, "height": 1500})
    assert C.swap_url("https://covers.openlibrary.org/b/id/14848881-L.jpg", "9781974714773") == \
        "https://covers.openlibrary.org/b/id/14827114-L.jpg"
    assert C.swap_url("https://example.com/x.jpg", "9781974714773") == "https://example.com/x.jpg"
    db = os.path.join(flat, "t.db")
    con = sqlite3.connect(db)
    con.executescript("""CREATE TABLE volume(id TEXT PRIMARY KEY, isbn13 TEXT);
        CREATE TABLE claim(entity TEXT NOT NULL, entity_id TEXT NOT NULL, field TEXT NOT NULL, value TEXT NOT NULL,
                           source TEXT NOT NULL, source_url TEXT, licence TEXT NOT NULL, retrieved_at TEXT NOT NULL,
                           via TEXT NOT NULL DEFAULT '', PRIMARY KEY(entity, entity_id, field, source, via));
        INSERT INTO volume VALUES ('v_1', '9781974714773');""")
    con.commit()
    con.close()
    assert C.run(db, verbose=False) == 1
    row = sqlite3.connect(db).execute("SELECT value, source FROM claim").fetchone()
    assert row == ("https://covers.openlibrary.org/b/id/14827114-L.jpg", "openlibrary")


if __name__ == "__main__":
    names = [n for n in dir() if n.startswith("test_")]
    for n in names:
        globals()[n]()
        print("  ok", n)
    print("OK (%d tests)" % len(names))
