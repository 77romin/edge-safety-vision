"""service/detector.py(ONNX Runtime 직접 호출)가 ultralytics와 같은 결과를 내는지 확인한다.

런타임 컨테이너는 ultralytics 없이 직접 짠 전처리·후처리를 쓴다. 그 결과가 지금까지
평가·측정에 쓴 ultralytics 경로와 같아야 앞의 실험 숫자를 그대로 믿을 수 있다.

사용: python tools/check_parity.py --weights weights/best.onnx --videos samples/site1.mp4 samples/site2.mp4
"""
import argparse
import json
import sys
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "service"))
sys.path.insert(0, str(ROOT / "stream"))
from detector import DEFAULT_CONF, Detector  # noqa: E402
from tracker import iou  # noqa: E402


def sample_frames(video, every_s):
    cap = cv2.VideoCapture(str(video))
    step = max(1, round((cap.get(cv2.CAP_PROP_FPS) or 30) * every_s))
    i = 0
    while True:
        ok, f = cap.read()
        if not ok:
            break
        if i % step == 0:
            yield i, f
        i += 1
    cap.release()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", default="weights/best.onnx")
    ap.add_argument("--videos", nargs="+", required=True)
    ap.add_argument("--every", type=float, default=1.0, help="몇 초마다 한 장씩 비교할지")
    ap.add_argument("--out", default="docs/service/parity.json")
    a = ap.parse_args()

    from ultralytics import YOLO
    ref_model = YOLO(a.weights, task="detect")
    det = Detector(a.weights, providers=["CPUExecutionProvider"])
    conf_min = min(DEFAULT_CONF.values())

    frames = ref_boxes = got_boxes = matched = 0
    max_conf_diff = max_coord_diff = 0.0
    mismatches = []
    for video in a.videos:
        for idx, frame in sample_frames(video, a.every):
            r = ref_model.predict(frame, conf=conf_min, device="cpu", verbose=False)[0]
            ref = [(ref_model.names[int(c)], b, s) for c, b, s in
                   zip(r.boxes.cls.tolist(), r.boxes.xyxy.tolist(), r.boxes.conf.tolist())
                   if s >= DEFAULT_CONF.get(ref_model.names[int(c)], conf_min)]
            got = det.detect(frame)
            frames, ref_boxes, got_boxes = frames + 1, ref_boxes + len(ref), got_boxes + len(got)
            left = list(got)
            for name, box, score in ref:
                best = max((g for g in left if g[0] == name), key=lambda g: iou(box, g[1]), default=None)
                if best is not None and iou(box, best[1]) >= 0.99:
                    left.remove(best)
                    matched += 1
                    max_conf_diff = max(max_conf_diff, abs(score - best[2]))
                    max_coord_diff = max(max_coord_diff, max(abs(x - y) for x, y in zip(box, best[1])))
                elif len(mismatches) < 10:
                    mismatches.append({"video": Path(video).name, "frame": idx, "only_in": "ultralytics",
                                       "label": name, "conf": round(score, 3)})
            for name, box, score in left:
                if len(mismatches) < 10:
                    mismatches.append({"video": Path(video).name, "frame": idx, "only_in": "detector.py",
                                       "label": name, "conf": score})

    result = {
        "weights": Path(a.weights).name, "videos": [Path(v).name for v in a.videos], "frames": frames,
        "ultralytics_boxes": ref_boxes, "detector_boxes": got_boxes, "matched_iou_0.99": matched,
        "identical_sets": matched == ref_boxes == got_boxes,
        "max_conf_diff": round(max_conf_diff, 4), "max_coord_diff_px": round(max_coord_diff, 2),
        "mismatch_examples": mismatches,
        "note": "점수가 임계값(head 0.10, helmet 0.25) 바로 근처인 박스는 소수점 차이로 한쪽에만 남을 수 있다",
    }
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(result, indent=2, ensure_ascii=False))
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
