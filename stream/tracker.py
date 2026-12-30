"""미착용(head) 박스를 프레임 사이에서 이어 붙이는 간단한 IoU 트래커.

목적: 같은 사람에게 알람을 반복하지 않는다.
방식: 새 박스를 기존 트랙과 IoU로 탐욕 매칭. 일정 시간 안 보이면 트랙을 지운다.
      (사람이 천천히 움직이는 고정 CCTV 가정. 빠른 이동·교차에는 ByteTrack 같은 정식 트래커가 필요)
"""
from dataclasses import dataclass, field


def iou(a, b):
    x1, y1, x2, y2 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    inter = max(0, x2 - x1) * max(0, y2 - y1)
    u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / u if u > 0 else 0.0


@dataclass
class Track:
    id: int
    box: list
    last_seen: float
    hits: int = 1            # 이 트랙이 보인 프레임 수
    alerted_at: float = 0.0  # 마지막으로 알린 시각 (0이면 아직 안 알림)
    confs: list = field(default_factory=list)


class HeadTracker:
    def __init__(self, iou_thr=0.3, max_age=3.0, min_hits=5, realert=60.0):
        self.iou_thr, self.max_age, self.min_hits, self.realert = iou_thr, max_age, min_hits, realert
        self.tracks, self.next_id = [], 1

    def update(self, boxes, now, confs=None):
        """boxes: 이번 프레임의 head 박스들. 반환: 이번에 알려야 할 트랙 목록."""
        confs = confs or [None] * len(boxes)
        self.tracks = [t for t in self.tracks if now - t.last_seen <= self.max_age]
        pairs = sorted(((iou(t.box, b), ti, bi) for ti, t in enumerate(self.tracks) for bi, b in enumerate(boxes)),
                       reverse=True)
        used_t, used_b = set(), set()
        for v, ti, bi in pairs:
            if v < self.iou_thr:
                break
            if ti in used_t or bi in used_b:
                continue
            used_t.add(ti)
            used_b.add(bi)
            t = self.tracks[ti]
            t.box, t.last_seen, t.hits = boxes[bi], now, t.hits + 1
            t.confs.append(confs[bi])
        for bi, b in enumerate(boxes):
            if bi not in used_b:
                self.tracks.append(Track(self.next_id, b, now, confs=[confs[bi]]))
                self.next_id += 1
        fire = []
        for t in self.tracks:
            if t.last_seen == now and t.hits >= self.min_hits and \
                    (t.alerted_at == 0 or now - t.alerted_at >= self.realert):
                t.alerted_at = now
                fire.append(t)
        return fire
