"""테스트셋 정량 평가 + 오탐(FP)·미탐(FN) 샘플 추출.

사용:
    python train/evaluate.py --weights runs/y11n_hardhat/weights/best.pt \
        --data /content/datasets/hardhat/hardhat.yaml --out docs/eval
출력:
    out/metrics.json          mAP50, mAP50-95, 클래스별 P/R/AP
    out/fp/*.jpg, out/fn/*.jpg 오탐·미탐 시각화 (정성 분석용)
    out/errors.csv            이미지별 FP/FN 개수
"""
import argparse
import csv
import json
from pathlib import Path

import cv2
import numpy as np
import yaml
from ultralytics import YOLO


def iou(a, b):
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0, x2 - x1) * max(0, y2 - y1)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def load_gt(label_path: Path, w: int, h: int):
    if not label_path.exists():
        return []
    out = []
    for ln in label_path.read_text().split("\n"):
        if not ln.strip():
            continue
        c, cx, cy, bw, bh = map(float, ln.split())
        out.append((int(c), [(cx - bw / 2) * w, (cy - bh / 2) * h, (cx + bw / 2) * w, (cy + bh / 2) * h]))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", required=True)
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", default="docs/eval")
    ap.add_argument("--conf", type=float, default=0.25)
    ap.add_argument("--iou", type=float, default=0.5)
    ap.add_argument("--max-save", type=int, default=60)
    ap.add_argument("--device", default=None, help="mps / cpu / 0")
    a = ap.parse_args()

    out = Path(a.out)
    (out / "fp").mkdir(parents=True, exist_ok=True)
    (out / "fn").mkdir(parents=True, exist_ok=True)
    model = YOLO(a.weights)

    # 1) 정량 평가
    m = model.val(data=a.data, split="test", plots=True, conf=0.001, device=a.device,
                project=str(out.resolve()), name="val", exist_ok=True)
    names = model.names
    per_class = {}
    for i, c in enumerate(m.box.ap_class_index):
        p, r, ap50, ap = m.box.class_result(i)
        per_class[names[int(c)]] = {"precision": round(p, 4), "recall": round(r, 4), "ap50": round(ap50, 4), "ap50_95": round(ap, 4)}
    metrics = {"mAP50": round(m.box.map50, 4), "mAP50_95": round(m.box.map, 4),
               "precision": round(m.box.mp, 4), "recall": round(m.box.mr, 4), "per_class": per_class}
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False))
    print(json.dumps(metrics, indent=2, ensure_ascii=False))

    # 2) FP/FN 추출
    cfg = yaml.safe_load(Path(a.data).read_text())
    root = Path(cfg["path"])
    img_dir = root / cfg["test"]
    lbl_dir = root / cfg["test"].replace("images", "labels")
    rows, saved_fp, saved_fn = [], 0, 0
    by_cls = {n: {"fp": 0, "fn": 0} for n in names.values()}
    for img_path in sorted(img_dir.iterdir()):
        img = cv2.imread(str(img_path))
        if img is None:
            continue
        h, w = img.shape[:2]
        gt = load_gt(lbl_dir / f"{img_path.stem}.txt", w, h)
        r = model.predict(img, conf=a.conf, device=a.device, verbose=False)[0]
        preds = [(int(c), b.tolist()) for c, b in zip(r.boxes.cls.cpu().numpy(), r.boxes.xyxy.cpu().numpy())]

        matched_gt = set()
        fps = []
        for pc, pb in preds:
            best, bi = 0.0, -1
            for gi, (gc, gb) in enumerate(gt):
                if gi in matched_gt or gc != pc:
                    continue
                v = iou(pb, gb)
                if v > best:
                    best, bi = v, gi
            if best >= a.iou:
                matched_gt.add(bi)
            else:
                fps.append((pc, pb))
        fns = [g for gi, g in enumerate(gt) if gi not in matched_gt]
        rows.append({"image": img_path.name, "gt": len(gt), "pred": len(preds), "fp": len(fps), "fn": len(fns)})
        for c, _ in fps:
            by_cls[names[c]]["fp"] += 1
        for c, _ in fns:
            by_cls[names[c]]["fn"] += 1

        def draw(items, color, tag):
            vis = img.copy()
            for c, b in items:
                x1, y1, x2, y2 = map(int, b)
                cv2.rectangle(vis, (x1, y1), (x2, y2), color, 2)
                cv2.putText(vis, f"{tag}:{names[c]}", (x1, max(12, y1 - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1)
            return vis

        if fps and saved_fp < a.max_save:
            cv2.imwrite(str(out / "fp" / img_path.name), draw(fps, (0, 0, 255), "FP"))
            saved_fp += 1
        if fns and saved_fn < a.max_save:
            cv2.imwrite(str(out / "fn" / img_path.name), draw(fns, (255, 0, 0), "FN"))
            saved_fn += 1

    with open(out / "errors.csv", "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=["image", "gt", "pred", "fp", "fn"])
        wr.writeheader()
        wr.writerows(rows)
    print(f"FP total={sum(r['fp'] for r in rows)}, FN total={sum(r['fn'] for r in rows)}, images={len(rows)}, conf={a.conf}")
    print("per class:", by_cls)
    (out / "errors_by_class.json").write_text(json.dumps({"conf": a.conf, "by_class": by_cls}, indent=2))


if __name__ == "__main__":
    main()
