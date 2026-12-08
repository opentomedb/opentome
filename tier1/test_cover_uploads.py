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
    U.CACHE_DIR = tempfile.mkdtemp(prefix="ol-size-")       # its own root: id 1 is used by other tests
    assert U.size_needs_fetch(1) is True
    U.write_size(1, {"ok": True, "width": 250, "height": 375, "source_url": None})
    assert U.read_size(1) == {"ok": True, "width": 250, "height": 375, "source_url": None}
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
    U.write_size(72, {"ok": True, "width": 10, "height": 20, "source_url": None})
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
    assert r["sizes"] == 2 and U.read_size(1) == {"ok": True, "width": 1, "height": 2, "source_url": None}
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


def test_the_registrys_cover_is_its_own_answer_for_the_isbn():
    """A request block cached months ago does not decide a cover once the registry was asked about the ISBN
    itself (tier1/verify.py keeps its answers by ISBN since 2026-12-08)."""
    import json
    import covers as C, verify as V
    flat = tempfile.mkdtemp(prefix="registry-covers-")
    C.CACHE = V.CACHE = flat
    block = [{"summary": {"isbn": "9784000000017", "cover": "https://cover.openbd.jp/old.jpg"}},
             {"summary": {"isbn": "9784000000024", "cover": "https://cover.openbd.jp/cover-gone.jpg"}},
             {"summary": {"isbn": "9784000000031", "cover": "https://cover.openbd.jp/never-asked.jpg"}},
             {"summary": {"isbn": "9784000000048", "cover": "https://cover.openbd.jp/record-gone.jpg"}}]
    with open(os.path.join(flat, "block.json"), "w") as f:
        json.dump(block, f)
    months_ago = time.time() - 90 * 86400          # its records are taken over as answers of that day, and
    os.utime(os.path.join(flat, "block.json"), (months_ago, months_ago))    # none has a date: all are asked again
    with open(os.path.join(flat, "ol.json"), "w") as f:
        json.dump({"ISBN:9781974714773": {"cover": {"large": "https://covers.openlibrary.org/b/id/7-L.jpg"}}}, f)
    now = {"9784000000017": {"cover": "https://cover.openbd.jp/new.jpg"}, "9784000000024": {"cover": ""},
           "9784000000048": None, "9784000000055": {"cover": "https://cover.openbd.jp/only-new.jpg"},
           "9781974714773": {"cover": "https://cover.openbd.jp/not-over-open-library.jpg"}}
    saved = V._fetch
    V._fetch = lambda url, interval=0.35, retries=3, fresh=False, cache=True: [
        ({"summary": dict(now[i], isbn=i)} if now[i] else None) for i in url.split("isbn=")[1].split(",")]
    try:
        V.openbd_records(sorted(now))
    finally:
        V._fetch = saved
    assert C.covers_from_cache(verbose=False) == {
        "9784000000017": ("https://cover.openbd.jp/new.jpg", "openbd"),            # not the old block's
        "9784000000031": ("https://cover.openbd.jp/never-asked.jpg", "openbd"),    # not asked this time: the block's answer serves
        "9784000000055": ("https://cover.openbd.jp/only-new.jpg", "openbd"),
        "9781974714773": ("https://covers.openlibrary.org/b/id/7-L.jpg", "openlibrary")}
    # 9784000000024: the record has no cover now; 9784000000048: the registry holds no record now


# ── the review's fix pass (2026-11-29) ───────────────────────────────────────────────────────────

def test_fetch_stops_after_consecutive_throttles():
    U.CACHE_DIR = tempfile.mkdtemp(prefix="ol-throttle-")
    U.get, U.sleep = lambda url: (429, b""), lambda s: None
    U.write_covers("T", [1, 2])
    r = U.fetch({"T": 1}, budget=100)
    assert r["stopped"] == "throttled" and r["requests"] == U.MAX_THROTTLED
    assert U.read_size(1) is None


def test_fetch_skips_a_bad_details_batch_and_goes_on():
    U.CACHE_DIR = tempfile.mkdtemp(prefix="ol-bad-")
    saved = U.BATCH
    U.BATCH = 1

    def answer(url):
        if "ISBN:A" in url:
            return 400, b""                                   # a bad batch: re-asked next run
        if "ISBN:B" in url:
            return 200, b"<html>not json</html>"             # unparsable: likewise
        if "ISBN:C" in url:
            return 200, b'{"ISBN:C": {"details": {"covers": [1, 2]}}}'
        return 200, b'{"width": 600, "height": 900}'
    U.get, U.sleep = answer, lambda s: None
    try:
        r = U.fetch({"A": 9, "B": 9, "C": 1}, budget=50)
    finally:
        U.BATCH = saved
    assert r["stopped"] is None and r["details_batches"] == 1 and r["left_isbns"] == 2
    assert U.read_covers("A") is None and U.read_covers("B") is None and U.read_covers("C") == [1, 2]
    assert r["sizes"] == 2                                   # C's two ids were sized after the bad batches


def test_size_answer_that_is_not_json_is_a_not_ok_record():
    U.CACHE_DIR = tempfile.mkdtemp(prefix="ol-sizejunk-")
    U.get, U.sleep = lambda url: (200, b"<html>"), lambda s: None
    U.write_covers("J", [1, 2])
    r = U.fetch({"J": 1}, budget=10)
    assert r["stopped"] is None and U.read_size(1) == {"ok": False, "status": 200}


def test_parse_details_tolerates_a_non_list_covers_value():
    ans = {"ISBN:1": {"details": {"covers": 5}}, "ISBN:2": {"details": {"covers": "x"}}, "ISBN:3": {"details": {"covers": None}}}
    assert U.parse_details(["1", "2", "3"], ans) == {"1": [], "2": [], "3": []}


def test_fetch_retries_a_url_error_once():
    import urllib.error
    U.CACHE_DIR = tempfile.mkdtemp(prefix="ol-urlerr-")
    n = [0]

    def once_down(url):
        n[0] += 1
        if n[0] == 1:
            raise urllib.error.URLError("timed out")
        return 200, b'{"width": 600, "height": 900}'
    U.get, U.sleep = once_down, lambda s: None
    U.write_covers("R", [1, 2])
    r = U.fetch({"R": 1}, budget=10)
    assert r["stopped"] is None and r["sizes"] == 2 and r["requests"] == 3


def test_swap_url_never_raises():
    import json
    import covers as C
    U.CACHE_DIR = tempfile.mkdtemp(prefix="ol-corrupt-")
    os.makedirs(U.CACHE_DIR, exist_ok=True)
    with open(U.isbn_path("K"), "w") as f:
        json.dump([1, 2, 3], f)                               # valid JSON, wrong shape
    url = "https://covers.openlibrary.org/b/id/7-L.jpg"
    assert C.swap_url(url, "K") == url


def test_warning_line_only_in_ci_and_only_for_an_error():
    os.environ.pop("OPENTOME_CI", None)
    assert U.warning_line({"stopped": "URLError"}) is None
    os.environ["OPENTOME_CI"] = "1"
    try:
        assert U.warning_line({"stopped": None}) is None
        assert U.warning_line({"stopped": "budget"}) is None
        assert U.warning_line({"stopped": "throttled"}) is None
        assert U.warning_line({"stopped": "URLError"}).startswith("::warning::")
    finally:
        del os.environ["OPENTOME_CI"]


# ── the spot check's finding (2026-11-29): same-edition uploads include back covers and title
# pages. An archive.org scan page is any leaf (and "cover" is the BACK of an unflipped manga as
# often as not); a Barnes & Noble image names its side (_p0_ front, _p2_ back). ────────────────

def test_excluded_source_names_the_unsafe_uploads():
    assert U.excluded_source("https://archive.org/download/zombiepowdervol400tite/zombiepowdervol400tite/page/title.jpg")
    assert U.excluded_source("https://archive.org/download/zodiacpi03ando/page/cover")
    assert U.excluded_source("https://archive.org/download/tokyoghoul70000ishi/page/cover.jpg")
    assert U.excluded_source("https://prodimage.images-bn.com/pimages/9780316039017_p2_v1_s600x595.jpg")
    assert not U.excluded_source("https://prodimage.images-bn.com/pimages/9780316039017_p0_v1_s600x595.jpg")
    assert not U.excluded_source("https://blackwells.co.uk/jacket/l/9781974702626.jpg")
    assert not U.excluded_source("https://m.media-amazon.com/images/P/B01DVAQSDI.01._SCLZZZZZZZ_SX500_.jpg")
    assert not U.excluded_source("")
    assert not U.excluded_source(None)


def test_best_cover_skips_an_excluded_source():
    U.CACHE_DIR = tempfile.mkdtemp(prefix="ol-excl-")
    U.write_covers("G", [1, 2, 3])
    U.write_size(1, {"ok": True, "width": 300, "height": 450, "source_url": ""})
    U.write_size(2, {"ok": True, "width": 2300, "height": 3630, "source_url": "https://archive.org/download/x/page/cover.jpg"})
    U.write_size(3, {"ok": True, "width": 600, "height": 930, "source_url": "https://blackwells.co.uk/jacket/l/9781974702626.jpg"})
    assert U.best_cover("G", 1) == 3


def test_a_size_record_without_a_source_is_fetched_again():
    U.CACHE_DIR = tempfile.mkdtemp(prefix="ol-migrate-")
    U.write_size(1, {"ok": True, "width": 300, "height": 450})          # the first warm-up's shape
    assert U.size_needs_fetch(1) is True
    U.write_size(1, {"ok": True, "width": 300, "height": 450, "source_url": None})
    assert U.size_needs_fetch(1) is False


def test_fetch_records_the_source_url():
    U.CACHE_DIR = tempfile.mkdtemp(prefix="ol-src-")
    U.get, U.sleep = lambda url: (200, b'{"width": 600, "height": 900, "source_url": "https://blackwells.co.uk/jacket/l/x.jpg"}'), lambda s: None
    U.write_covers("S", [1, 2])
    U.fetch({"S": 1}, budget=10)
    assert U.read_size(2) == {"ok": True, "width": 600, "height": 900, "source_url": "https://blackwells.co.uk/jacket/l/x.jpg"}


def test_best_cover_wants_a_real_gain():
    U.CACHE_DIR = tempfile.mkdtemp(prefix="ol-gain-")
    U.write_covers("H", [1, 2, 3])
    U.write_size(1, {"ok": True, "width": 333, "height": 500, "source_url": ""})
    U.write_size(2, {"ok": True, "width": 334, "height": 500, "source_url": ""})   # one pixel: not worth a re-download
    assert U.best_cover("H", 1) is None
    U.write_size(3, {"ok": True, "width": 500, "height": 750, "source_url": ""})   # 1.5x: worth it
    assert U.best_cover("H", 1) == 3
    U.write_size(1, {"ok": False, "status": 404})                                  # a dead current takes any gain
    U.write_covers("H", [1, 2])
    assert U.best_cover("H", 1) == 2


if __name__ == "__main__":
    names = [n for n in dir() if n.startswith("test_")]
    for n in names:
        globals()[n]()
        print("  ok", n)
    print("OK (%d tests)" % len(names))
