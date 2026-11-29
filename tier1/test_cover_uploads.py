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


if __name__ == "__main__":
    names = [n for n in dir() if n.startswith("test_")]
    for n in names:
        globals()[n]()
        print("  ok", n)
    print("OK (%d tests)" % len(names))
