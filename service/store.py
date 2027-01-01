"""이벤트 저장소 (SQLite 파일 하나).

MQTT QoS 1은 '적어도 한 번' 전달이라 같은 이벤트가 두 번 올 수 있다.
event_id를 기본 키로 두고 이미 있으면 무시해서, 몇 번 받아도 결과가 같게 한다.
"""
import json
import sqlite3
import time
from contextlib import closing

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
  event_id        TEXT PRIMARY KEY,
  camera_id       TEXT NOT NULL,
  timestamp_ms    INTEGER NOT NULL,
  kind            TEXT NOT NULL,
  no_helmet_count INTEGER NOT NULL,
  latency_ms      REAL,
  track_ids       TEXT,
  detections      TEXT,
  frame_width     INTEGER,
  frame_height    INTEGER,
  model           TEXT,
  received_ms     INTEGER NOT NULL,
  snapshot        BLOB
);
CREATE INDEX IF NOT EXISTS idx_events_time ON events (timestamp_ms DESC);
"""
COLUMNS = ("event_id, camera_id, timestamp_ms, kind, no_helmet_count, latency_ms, track_ids, detections, "
           "frame_width, frame_height, model, received_ms, snapshot IS NOT NULL AS has_snapshot")


class EventStore:
    def __init__(self, path):
        self.path = str(path)
        with closing(self._conn()) as c:
            c.execute("PRAGMA journal_mode=WAL")  # 쓰는 중에도 읽기가 막히지 않게
            c.executescript(SCHEMA)

    def _conn(self):
        c = sqlite3.connect(self.path, timeout=5)
        c.row_factory = sqlite3.Row
        return c

    def add(self, ev, snapshot=None):
        """이벤트를 저장한다. 이미 있던 event_id면 아무것도 하지 않고 False를 돌려준다."""
        with closing(self._conn()) as c, c:
            cur = c.execute(
                "INSERT OR IGNORE INTO events VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (ev["event_id"], ev["camera_id"], ev["timestamp_ms"], ev.get("kind", "no_helmet"),
                 ev.get("no_helmet_count", 0), ev.get("latency_ms"), json.dumps(ev.get("track_ids", [])),
                 json.dumps(ev.get("detections", [])), ev.get("frame_width"), ev.get("frame_height"),
                 ev.get("model"), int(time.time() * 1000), snapshot))
            return cur.rowcount == 1

    @staticmethod
    def _row(r):
        d = dict(r)
        d["track_ids"] = json.loads(d["track_ids"] or "[]")
        d["detections"] = json.loads(d["detections"] or "[]")
        d["has_snapshot"] = bool(d["has_snapshot"])
        return d

    def list(self, limit=20, camera_id=None):
        """최근 이벤트부터 limit개."""
        q, args = f"SELECT {COLUMNS} FROM events", []
        if camera_id:
            q, args = q + " WHERE camera_id = ?", [camera_id]
        with closing(self._conn()) as c:
            rows = c.execute(q + " ORDER BY timestamp_ms DESC, event_id DESC LIMIT ?", args + [limit]).fetchall()
        return [self._row(r) for r in rows]

    def get(self, event_id):
        with closing(self._conn()) as c:
            r = c.execute(f"SELECT {COLUMNS} FROM events WHERE event_id = ?", (event_id,)).fetchone()
        return self._row(r) if r else None

    def snapshot(self, event_id):
        with closing(self._conn()) as c:
            r = c.execute("SELECT snapshot FROM events WHERE event_id = ?", (event_id,)).fetchone()
        return bytes(r[0]) if r and r[0] is not None else None

    def count(self):
        with closing(self._conn()) as c:
            return c.execute("SELECT COUNT(*) FROM events").fetchone()[0]
