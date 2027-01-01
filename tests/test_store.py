import pytest

from store import EventStore


def ev(i, cam="cam1", ts=None):
    return {"event_id": f"{cam}-{i}", "camera_id": cam, "timestamp_ms": ts if ts is not None else 1000 + i,
            "no_helmet_count": 1, "latency_ms": 18.5, "track_ids": [i],
            "detections": [{"label": "head", "confidence": 0.6, "box": [1, 2, 3, 4]}]}


@pytest.fixture
def store(tmp_path):
    return EventStore(tmp_path / "events.db")


def test_duplicate_delivery_is_ignored(store):
    assert store.add(ev(1), b"jpeg") is True
    assert store.add(ev(1), b"other") is False   # QoS 1 재전송
    assert store.count() == 1
    assert store.snapshot("cam1-1") == b"jpeg"


def test_list_newest_first_and_filter(store):
    for i in range(5):
        store.add(ev(i))
    store.add(ev(9, cam="cam2"))
    assert [e["event_id"] for e in store.list(limit=3)] == ["cam2-9", "cam1-4", "cam1-3"]
    assert [e["event_id"] for e in store.list(camera_id="cam2")] == ["cam2-9"]


def test_fields_roundtrip(store):
    store.add(ev(1))
    e = store.get("cam1-1")
    assert e["track_ids"] == [1] and e["detections"][0]["label"] == "head"
    assert e["has_snapshot"] is False and store.snapshot("cam1-1") is None
    assert store.get("nope") is None


def test_survives_reopen(tmp_path):
    EventStore(tmp_path / "e.db").add(ev(1), b"x")
    assert EventStore(tmp_path / "e.db").count() == 1
