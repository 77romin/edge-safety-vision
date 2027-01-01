from tracker import HeadTracker

BOX = [100, 100, 150, 150]


def test_alerts_once_per_person():
    t = HeadTracker(min_hits=5, realert=60)
    fired = [len(t.update([BOX], now=i * 0.1)) for i in range(50)]
    assert sum(fired) == 1 and fired[4] == 1   # 5번째 프레임에서 한 번만


def test_realert_after_interval():
    t = HeadTracker(min_hits=2, realert=10)
    fired = sum(len(t.update([BOX], now=float(i))) for i in range(25))
    assert fired == 3   # 1초, 11초, 21초


def test_two_people_two_alerts():
    t = HeadTracker(min_hits=3)
    other = [400, 100, 450, 150]
    fired = sum(len(t.update([BOX, other], now=i * 0.1)) for i in range(10))
    assert fired == 2


def test_short_blip_does_not_alert():
    t = HeadTracker(min_hits=5)
    fired = sum(len(t.update([BOX] if i < 3 else [], now=i * 0.1)) for i in range(20))
    assert fired == 0


def test_track_expires_then_new_id():
    t = HeadTracker(min_hits=1, max_age=3)
    assert t.update([BOX], now=0.0)[0].id == 1
    assert t.update([BOX], now=10.0)[0].id == 2   # 3초 넘게 안 보였으면 다른 사람으로 본다
