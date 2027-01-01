"""README용 '인식 과정' 4컷을 만든다. 실제 영상의 한 프레임이 단계마다 어떻게 바뀌는지 보여 준다.

    1_frame.jpg          카메라에서 받은 프레임
    2_model_input.jpg    모델에 넣는 640x640 입력 (비율 유지, 남는 곳은 회색)
    3_model_output.jpg   모델이 낸 후보 박스 전부 (점수 0.05 이상, 아직 판정 전)
    4_decision.jpg       클래스별 임계값 + 추적을 거친 최종 판정 (초록 착용, 빨강 미착용)

처음으로 알림이 울리는 프레임(미착용자가 5프레임 연속 보인 순간)을 쓴다.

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
    """모델 출력에서 겹친 박스만 정리한 후보 전부. [(이름, 박스, 점수)]"""
    x = letterbox(frame, det.size)[:, :, ::-1].transpose(2, 0, 1)[None]
    x = np.ascontiguousarray(x, dtype=det.dtype) / det.dtype(255)
    out = det.sess.run(None, {det.input_name: x})[0].astype(np.float32)
    boxes, scores, cls = postprocess(out, FLOOR, det.iou)
    boxes = scale_boxes(boxes, det.size, frame.shape[:2])
    return [(det.names.get(int(c), str(int(c))), [float(v) for v in b], float(s)) for b, s, c in zip(boxes, scores, cls)]


def canvas(frame, width):
    k = width / frame.shape[1]
    return cv2.resize(frame, (width, round(frame.shape[0] * k)), interpolation=cv2.INTER_AREA), k


def label(img, text, x, y, color):
    (w, h), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
    y = max(h + 6, y)
    cv2.rectangle(img, (x, y - h - 6), (x + w + 6, y), color, -1)
    cv2.putText(img, text, (x + 3, y - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.5, WHITE if color != AMBER else (0, 0, 0), 1, cv2.LINE_AA)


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
    for name, b, s in sorted(cands, key=lambda c: c[2]):
        x1, y1, x2, y2 = (int(v * k) for v in b)
        cv2.rectangle(img, (x1, y1), (x2, y2), AMBER, 2)
        label(img, f"{name} {s:.2f}", x1, y1, AMBER)
    cv2.imwrite(str(out / "3_model_output.jpg"), img, [cv2.IMWRITE_JPEG_QUALITY, 88])

    img, k = canvas(frame, a.width)
    fired_boxes = {tuple(t.box): t.id for t in fired}
    for name, b, s in sorted(kept, key=lambda c: c[2]):
        x1, y1, x2, y2 = (int(v * k) for v in b)
        color = RED if name == "head" else GREEN
        cv2.rectangle(img, (x1, y1), (x2, y2), color, 3 if name == "head" else 2)
        tid = fired_boxes.get(tuple(b))
        label(img, f"{name} {s:.2f}" + (f"  track {tid}" if tid else ""), x1, y1, color)
    if fired:
        cv2.rectangle(img, (0, 0), (img.shape[1], 32), (0, 0, 200), -1)
        cv2.putText(img, f"ALERT  no helmet x{len(fired)}  (seen {a.min_frames} frames in a row)", (10, 22),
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
