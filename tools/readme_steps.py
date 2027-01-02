"""README용 '인식 과정' 4컷을 만든다. 실제 영상의 한 프레임이 단계마다 어떻게 바뀌는지 보여 준다.

    1_frame.jpg          카메라에서 받은 프레임
    2_model_input.jpg    모델에 넣는 640x640 입력 (비율 유지, 남는 곳은 회색)
    3_model_output.jpg   후보 박스 (점수 0.05 초과, NMS 적용 후. 클래스별 임계값은 아직 적용 전)
    4_decision.jpg       클래스별 임계값 + 추적을 거친 최종 판정 (초록 착용, 빨강 미착용)

첫 알림 이벤트가 발생하는 프레임(같은 미착용 트랙이 누적 5번째로 관측된 순간)을 쓴다.
이름표끼리 겹치면 이름표의 위치만 옮긴다. 박스 좌표와 점수는 모델 출력 그대로다.

사용: python tools/readme_steps.py --video samples/site1_1080p.mp4 --out docs/assets/steps
"""
import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "service"))
sys.path.insert(0, str(ROOT / "stream"))
from detector import DEFAULT_CONF, Detector, letterbox, postprocess, scale_boxes  # noqa: E402
from tracker import HeadTracker  # noqa: E402

FLOOR = 0.05  # 3번 그림에 보여 줄 후보의 최소 점수
GREEN, RED, AMBER, WHITE = (60, 200, 60), (40, 40, 230), (0, 190, 255), (255, 255, 255)


def candidates(det, frame):
    """모델 출력에서 점수 FLOOR 초과만 남기고 NMS로 겹친 박스를 정리한 후보. [(이름, 박스, 점수)]"""
    x = letterbox(frame, det.size)[:, :, ::-1].transpose(2, 0, 1)[None]
    x = np.ascontiguousarray(x, dtype=det.dtype) / det.dtype(255)
    out = det.sess.run(None, {det.input_name: x})[0].astype(np.float32)
    boxes, scores, cls = postprocess(out, FLOOR, det.iou)
    boxes = scale_boxes(boxes, det.size, frame.shape[:2])
    return [(det.names.get(int(c), str(int(c))), [float(v) for v in b], float(s)) for b, s, c in zip(boxes, scores, cls)]


def canvas(frame, width):
    k = width / frame.shape[1]
    return cv2.resize(frame, (width, round(frame.shape[0] * k)), interpolation=cv2.INTER_AREA), k


def label_size(text):
    (w, h), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
    return w + 6, h + 6


def place_labels(items, size, reserved=()):
    """상자마다 이름표 자리를 정한다. 먼저 자리 잡은 이름표와 겹치지 않는 첫 후보를 고른다.

    items: [(글자, x1, y1, x2, y2)] 자리를 먼저 줄 순서(점수 높은 것부터). 반환: 같은 순서의 [(왼쪽, 위)].
    후보는 상자 위 왼쪽(기본) → 위 오른쪽 → 아래 왼쪽 → 아래 오른쪽. 전부 겹치면 기본 자리를 쓴다.
    상자 좌표, 점수, 글자는 건드리지 않는다. 이름표의 위치만 옮긴다.
    """
    W, H = size
    placed, out = list(reserved), []
    for text, x1, y1, x2, y2 in items:
        w, h = label_size(text)
        cands = [(x1, y1 - h), (x2 - w, y1 - h), (x1, y2), (x2 - w, y2)]
        cands = [(min(max(0, x), W - w), min(max(0, y), H - h)) for x, y in cands]
        free = [c for c in cands if not any(c[0] < px + pw and px < c[0] + w and c[1] < py + ph and py < c[1] + h
                                            for px, py, pw, ph in placed)]
        pick = free[0] if free else cands[0]
        placed.append((*pick, w, h))
        out.append(pick)
    return out


def label(img, text, x, y, color):
    """(x, y) 를 왼쪽 위로 하는 이름표."""
    w, h = label_size(text)
    cv2.rectangle(img, (x, y), (x + w, y + h), color, -1)
    cv2.putText(img, text, (x + 3, y + h - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.5, WHITE if color != AMBER else (0, 0, 0), 1, cv2.LINE_AA)


def draw(img, k, dets, color_of, width_of, text_of, reserved=()):
    """상자를 점수 낮은 것부터 그리고, 이름표는 상자를 다 그린 뒤 겹치지 않는 자리에 얹는다."""
    dets = sorted(dets, key=lambda c: c[2])
    boxes = [tuple(int(v * k) for v in b) for _, b, _ in dets]
    for d, (x1, y1, x2, y2) in zip(dets, boxes):
        cv2.rectangle(img, (x1, y1), (x2, y2), color_of(d), width_of(d))
    order = sorted(range(len(dets)), key=lambda i: -dets[i][2])  # 점수 높은 것부터 자리를 잡는다
    spots = place_labels([(text_of(dets[i]), *boxes[i]) for i in order], (img.shape[1], img.shape[0]), reserved)
    for i, (x, y) in sorted(zip(order, spots), key=lambda s: dets[s[0]][2]):
        label(img, text_of(dets[i]), x, y, color_of(dets[i]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--weights", default="weights/best.onnx")
    ap.add_argument("--out", default="docs/assets/steps")
    ap.add_argument("--width", type=int, default=960)
    ap.add_argument("--min-frames", type=int, default=5)
    ap.add_argument("--max-frames", type=int, default=600, help="이 안에 알림이 없으면 탐지가 가장 많은 프레임을 쓴다")
    a = ap.parse_args()

    det = Detector(a.weights)
    tracker = HeadTracker(min_hits=a.min_frames)
    cap = cv2.VideoCapture(a.video)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    chosen = best = None
    i = 0
    while i < a.max_frames:
        ok, frame = cap.read()
        if not ok:
            break
        cands = candidates(det, frame)
        kept = [c for c in cands if c[2] >= DEFAULT_CONF.get(c[0], min(DEFAULT_CONF.values()))]
        heads = [c for c in kept if c[0] == "head"]
        fired = tracker.update([h[1] for h in heads], i / fps, [h[2] for h in heads])
        state = (i, frame, cands, kept, fired, {id(t.box): t.id for t in tracker.tracks})
        if best is None or len(kept) > len(best[3]):
            best = state
        if fired:
            chosen = state
            break
        i += 1
    cap.release()
    if chosen is None:
        chosen = best
    if chosen is None:
        raise SystemExit("영상을 읽지 못했습니다")
    idx, frame, cands, kept, fired, _ = chosen
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    img, k = canvas(frame, a.width)
    cv2.imwrite(str(out / "1_frame.jpg"), img, [cv2.IMWRITE_JPEG_QUALITY, 88])

    cv2.imwrite(str(out / "2_model_input.jpg"), letterbox(frame, det.size), [cv2.IMWRITE_JPEG_QUALITY, 90])

    img, k = canvas(frame, a.width)
    draw(img, k, cands, lambda d: AMBER, lambda d: 2, lambda d: f"{d[0]} {d[2]:.2f}")
    cv2.imwrite(str(out / "3_model_output.jpg"), img, [cv2.IMWRITE_JPEG_QUALITY, 88])

    img, k = canvas(frame, a.width)
    fired_boxes = {tuple(t.box): t.id for t in fired}

    def decided(d):
        tid = fired_boxes.get(tuple(d[1]))
        return f"{d[0]} {d[2]:.2f}" + (f"  track {tid}" if tid else "")

    banner = [(0, 0, img.shape[1], 32)] if fired else []  # 알림 띠가 이름표를 가리지 않게 그 자리는 비워 둔다
    draw(img, k, kept, lambda d: RED if d[0] == "head" else GREEN, lambda d: 3 if d[0] == "head" else 2, decided, banner)
    if fired:
        cv2.rectangle(img, (0, 0), (img.shape[1], 32), (0, 0, 200), -1)
        cv2.putText(img, f"ALERT  no helmet x{len(fired)}  (seen in {a.min_frames} frames)", (10, 22),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.62, WHITE, 2, cv2.LINE_AA)
    cv2.imwrite(str(out / "4_decision.jpg"), img, [cv2.IMWRITE_JPEG_QUALITY, 88])

    meta = {
        "video": Path(a.video).name, "frame_index": idx, "frame_size": f"{frame.shape[1]}x{frame.shape[0]}",
        "alert_fired": bool(fired), "candidates_over_0.05": len(cands),
        "kept_after_thresholds": {"helmet": sum(c[0] == "helmet" for c in kept), "head": sum(c[0] == "head" for c in kept)},
        "dropped_by_thresholds": len(cands) - len(kept),
        "dropped": [{"label": n, "conf": round(s, 3)} for n, _, s in cands
                    if s < DEFAULT_CONF.get(n, min(DEFAULT_CONF.values()))],
        "thresholds": DEFAULT_CONF, "nms_iou": det.iou,
    }
    (out / "steps.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    print(json.dumps(meta, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
