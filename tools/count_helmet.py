"""영상에서 모델이 '착용(helmet)'이라고 판정한 비율을 센다. 추가 학습 전후 비교용.

안전모가 없는 영상에서는 helmet 판정이 전부 오류이고, 전원 착용 영상에서는 helmet 판정이 유지돼야 한다.

사용:
    python tools/count_helmet.py --weights weights/best.pt runs/y11n_hardhat3/weights/best.pt \
        --videos caps_videos/a.mp4 samples/site2.mp4 samples/site3.mp4 --device mps
"""
import argparse
import json
from pathlib import Path

import cv2
from ultralytics import YOLO

ap = argparse.ArgumentParser()
ap.add_argument("--weights", nargs="+", required=True)
ap.add_argument("--videos", nargs="+", required=True)
ap.add_argument("--device", default=None)
ap.add_argument("--every", type=float, default=0.5)
ap.add_argument("--helmet-conf", type=float, default=0.25)
ap.add_argument("--head-conf", type=float, default=0.10)
ap.add_argument("--width", type=int, default=1280)
ap.add_argument("--out", default="docs/eval/helmet_count.json")
a = ap.parse_args()

rows = []
print("| 영상 | 모델 | 프레임 | helmet 판정 | head 판정 | helmet이 나온 프레임 비율 |")
print("|---|---|---|---|---|---|")
for wpath in a.weights:
    m = YOLO(wpath)
    tag = Path(wpath).parts[-3] if "runs" in wpath else Path(wpath).parent.name or wpath
    for v in a.videos:
        cap = cv2.VideoCapture(v)
        fps = cap.get(cv2.CAP_PROP_FPS) or 30
        step, i, n, nh, nd, fh = max(1, int(fps * a.every)), 0, 0, 0, 0, 0
        while True:
            ok, f = cap.read()
            if not ok:
                break
            if i % step == 0:
                k = min(1.0, a.width / f.shape[1])
                if k < 1:
                    f = cv2.resize(f, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
                r = m.predict(f, conf=min(a.helmet_conf, a.head_conf), device=a.device, verbose=False)[0]
                hs = sum(m.names[int(c)] == "helmet" and s >= a.helmet_conf for c, s in zip(r.boxes.cls.tolist(), r.boxes.conf.tolist()))
                ds = sum(m.names[int(c)] == "head" and s >= a.head_conf for c, s in zip(r.boxes.cls.tolist(), r.boxes.conf.tolist()))
                n, nh, nd, fh = n + 1, nh + hs, nd + ds, fh + (hs > 0)
            i += 1
        cap.release()
        row = {"video": Path(v).name, "weights": wpath, "frames": n, "helmet": nh, "head": nd,
               "helmet_frame_ratio": round(fh / n, 3) if n else None}
        rows.append(row)
        print(f"| {row['video'][:28]} | {tag} | {n} | {nh} | {nd} | {row['helmet_frame_ratio']} |")
Path(a.out).parent.mkdir(parents=True, exist_ok=True)
Path(a.out).write_text(json.dumps(rows, indent=2, ensure_ascii=False))
