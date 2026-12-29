"""미탐(FN)·오탐(FP)을 유형별로 자동 분류해 숫자로 만든다.

사용:
    python tools/analyze_errors.py --weights runs/y11n_hardhat2/weights/best.pt \
        --data ~/datasets/hardhat2/hardhat.yaml --device mps --out docs/eval/error_types.json

FN 유형 (위에서부터 먼저 맞는 것 하나로 분류):
    duplicate_gt  같은 클래스 정답 박스와 IoU 0.6 이상 겹치는 중복 라벨
    edge          박스가 이미지 가장자리(4px 이내)에 닿음 (잘린 물체, 반사 패딩 영역)
    tiny          짧은 변이 12px 미만인 아주 작은 물체
    class_confused 같은 위치(IoU 0.5 이상)에 다른 클래스로 예측함 (helmet <-> head 혼동)
    low_conf      conf 0.05~기준값 사이로는 잡았음 (임계값만 낮추면 찾는 경우)
    other         그 밖 (가림, 역광, 군중 등 → 이미지를 직접 보고 분류)
FP 유형:
    class_confused, duplicate_pred(같은 정답에 겹친 두 번째 예측), edge, background
"""
import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import yaml
from ultralytics import YOLO


def iou(a, b):
    x1, y1, x2, y2 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    inter = max(0, x2 - x1) * max(0, y2 - y1)
    u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / u if u > 0 else 0.0


def load_gt(p, w, h):
    out = []
    if p.exists():
        for ln in p.read_text().split("\n"):
            if ln.strip():
                c, cx, cy, bw, bh = map(float, ln.split())
                out.append((int(c), [(cx - bw / 2) * w, (cy - bh / 2) * h, (cx + bw / 2) * w, (cy + bh / 2) * h]))
    return out


def at_edge(b, w, h, m=4):
    return b[0] <= m or b[1] <= m or b[2] >= w - m or b[3] >= h - m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", required=True)
    ap.add_argument("--data", required=True)
    ap.add_argument("--split", default="test")
    ap.add_argument("--conf", type=float, default=0.25)
    ap.add_argument("--iou", type=float, default=0.5)
    ap.add_argument("--device", default=None)
    ap.add_argument("--out", default="docs/eval/error_types.json")
    ap.add_argument("--save-other", default="docs/eval/fn_other", help="other로 분류된 FN 이미지 저장 폴더")
    a = ap.parse_args()

    model = YOLO(a.weights)
    names = model.names
    cfg = yaml.safe_load(Path(a.data).expanduser().read_text())
    root = Path(cfg["path"])
    img_dir = root / cfg[a.split]
    lbl_dir = root / cfg[a.split].replace("images", "labels")
    save_other = Path(a.save_other)
    save_other.mkdir(parents=True, exist_ok=True)

    fn_types = defaultdict(Counter)
    fp_types = defaultdict(Counter)
    gt_count = Counter()
    for img_path in sorted(img_dir.iterdir()):
        img = cv2.imread(str(img_path))
        if img is None:
            continue
        h, w = img.shape[:2]
        gt = load_gt(lbl_dir / f"{img_path.stem}.txt", w, h)
        for c, _ in gt:
            gt_count[names[c]] += 1
        r = model.predict(img, conf=0.05, device=a.device, verbose=False)[0]
        allp = [(int(c), b, s) for c, b, s in zip(r.boxes.cls.tolist(), r.boxes.xyxy.tolist(), r.boxes.conf.tolist())]
        preds = [p for p in allp if p[2] >= a.conf]
        lows = [p for p in allp if p[2] < a.conf]

        # 예측-정답 매칭 (높은 conf부터, 같은 클래스)
        matched, fps = set(), []
        for pc, pb, ps in sorted(preds, key=lambda x: -x[2]):
            best, bi = 0.0, -1
            for gi, (gc, gb) in enumerate(gt):
                if gc == pc and gi not in matched:
                    v = iou(pb, gb)
                    if v > best:
                        best, bi = v, gi
            if best >= a.iou:
                matched.add(bi)
            else:
                fps.append((pc, pb))

        # FN 분류
        other_boxes = []
        for gi, (gc, gb) in enumerate(gt):
            if gi in matched:
                continue
            cname = names[gc]
            if any(j != gi and gt[j][0] == gc and iou(gb, gt[j][1]) >= 0.6 for j in range(len(gt))):
                t = "duplicate_gt"
            elif at_edge(gb, w, h):
                t = "edge"
            elif min(gb[2] - gb[0], gb[3] - gb[1]) < 12:
                t = "tiny"
            elif any(pc != gc and iou(pb, gb) >= a.iou for pc, pb, _ in preds):
                t = "class_confused"
            elif any(pc == gc and iou(pb, gb) >= a.iou for pc, pb, _ in lows):
                t = "low_conf"
            else:
                t = "other"
                other_boxes.append(gb)
            fn_types[cname][t] += 1

        # FP 분류
        for pc, pb in fps:
            cname = names[pc]
            if any(gc != pc and iou(pb, gb) >= a.iou for gc, gb in gt):
                t = "class_confused"
            elif any(gc == pc and iou(pb, gb) >= a.iou for gc, gb in gt):
                t = "duplicate_pred"
            elif at_edge(pb, w, h):
                t = "edge"
            else:
                t = "background"
            fp_types[cname][t] += 1

        if other_boxes:
            vis = img.copy()
            for b in other_boxes:
                x1, y1, x2, y2 = map(int, b)
                cv2.rectangle(vis, (x1, y1), (x2, y2), (255, 0, 0), 2)
            cv2.imwrite(str(save_other / img_path.name), vis)

    res = {"conf": a.conf, "gt_count": dict(gt_count),
           "fn": {k: dict(v) for k, v in fn_types.items()},
           "fp": {k: dict(v) for k, v in fp_types.items()}}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(res, indent=2, ensure_ascii=False))
    for kind in ("fn", "fp"):
        print(f"\n[{kind.upper()}]")
        for cname, cnt in res[kind].items():
            total = sum(cnt.values())
            parts = ", ".join(f"{t} {n} ({n / total:.0%})" for t, n in sorted(cnt.items(), key=lambda x: -x[1]))
            print(f"  {cname} (총 {total}): {parts}")
    print(f"\nother로 분류된 FN 이미지: {save_other}")


if __name__ == "__main__":
    main()
