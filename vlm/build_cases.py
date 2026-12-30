"""VLM 재확인 실험용 케이스 만들기 (CV 탐지 → 크롭 이미지 + 정답 라벨).

테스트셋에 CV 모델을 돌려, VLM에게 다시 물어볼 탐지를 골라 크롭으로 저장한다.

    kind = "head"    CV가 미착용이라고 한 것 (conf >= --head-conf). VLM이 헛알람을 걸러내는지 본다
    kind = "helmet"  CV가 착용이라고 했지만 확신이 낮은 것 (conf < --helmet-review).
                     VLM이 '사실은 미착용'을 찾아내는지 본다 (모자를 안전모로 오인한 경우)

정답(gt)은 탐지 박스와 IoU 0.5 이상으로 겹치는 라벨의 클래스. 없으면 "background".

사용:
    python vlm/build_cases.py --weights best.pt --data hardhat.yaml --out /content/cases --device 0
출력: <out>/crops/*.jpg, <out>/cases.jsonl, <out>/meta.json
"""
import argparse
import json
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


def crop(img, box, pad, min_side):
    """머리 박스 주변을 넉넉히 잘라 어깨·주변 맥락이 보이게 하고, 너무 작으면 키운다."""
    h, w = img.shape[:2]
    bw, bh = box[2] - box[0], box[3] - box[1]
    x1, y1 = int(max(0, box[0] - bw * pad)), int(max(0, box[1] - bh * pad))
    x2, y2 = int(min(w, box[2] + bw * pad)), int(min(h, box[3] + bh * (pad + 0.5)))
    c = img[y1:y2, x1:x2]
    s = min_side / min(c.shape[:2])
    return cv2.resize(c, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC) if s > 1 else c


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", required=True)
    ap.add_argument("--data", required=True)
    ap.add_argument("--split", default="test")
    ap.add_argument("--out", required=True)
    ap.add_argument("--device", default=None)
    ap.add_argument("--head-conf", type=float, default=0.10)
    ap.add_argument("--helmet-conf", type=float, default=0.25)
    ap.add_argument("--helmet-review", type=float, default=0.80, help="이 값 미만의 helmet 탐지를 재확인 후보로 저장")
    ap.add_argument("--pad", type=float, default=1.0)
    ap.add_argument("--min-side", type=int, default=224)
    a = ap.parse_args()

    out = Path(a.out)
    (out / "crops").mkdir(parents=True, exist_ok=True)
    model = YOLO(a.weights)
    inv = {v: k for k, v in model.names.items()}
    head_id, helmet_id = inv["head"], inv["helmet"]
    cfg = yaml.safe_load(Path(a.data).expanduser().read_text())
    root = Path(cfg["path"])
    img_dir = root / cfg[a.split]
    lbl_dir = root / cfg[a.split].replace("images", "labels")

    n_gt_head, n_helmet_auto, cases = 0, 0, []
    with open(out / "cases.jsonl", "w") as f:
        for p in sorted(img_dir.iterdir()):
            img = cv2.imread(str(p))
            if img is None:
                continue
            h, w = img.shape[:2]
            gt = load_gt(lbl_dir / f"{p.stem}.txt", w, h)
            n_gt_head += sum(c == head_id for c, _ in gt)
            r = model.predict(img, conf=0.05, device=a.device, verbose=False)[0]
            dets = [(int(c), b, s) for c, b, s in zip(r.boxes.cls.tolist(), r.boxes.xyxy.tolist(), r.boxes.conf.tolist())]
            for di, (c, b, s) in enumerate(dets):
                if c == head_id and s >= a.head_conf:
                    kind = "head"
                elif c == helmet_id and s >= a.helmet_conf:
                    if s >= a.helmet_review:
                        n_helmet_auto += 1  # 확신이 높아 재확인하지 않는 착용 판정
                        continue
                    kind = "helmet"
                else:
                    continue
                best, gi = 0.0, -1
                for j, (_, gb) in enumerate(gt):
                    v = iou(b, gb)
                    if v > best:
                        best, gi = v, j
                gt_cls = model.names[gt[gi][0]] if best >= 0.5 else "background"
                # 같은 위치에 반대 클래스 탐지가 겹쳐 있는가 (모델이 망설이는 신호)
                rival = max((s2 for c2, b2, s2 in dets if c2 != c and iou(b, b2) >= 0.5), default=0.0)
                name = f"{p.stem}_{di}.jpg"
                cv2.imwrite(str(out / "crops" / name), crop(img, b, a.pad, a.min_side))
                case = {"id": f"{p.stem}_{di}", "image": p.name, "crop": name, "kind": kind, "conf": round(s, 3),
                        "rival_conf": round(rival, 3), "box_h": round(b[3] - b[1], 1), "img_h": h,
                        "gt": gt_cls, "gt_key": f"{p.stem}:{gi}" if best >= 0.5 else None}
                f.write(json.dumps(case) + "\n")
                cases.append(case)

    meta = {"split": a.split, "gt_head_total": n_gt_head, "head_conf": a.head_conf, "helmet_conf": a.helmet_conf,
            "helmet_review": a.helmet_review, "helmet_not_reviewed": n_helmet_auto, "cases": len(cases)}
    (out / "meta.json").write_text(json.dumps(meta, indent=2))
    print(json.dumps(meta, indent=2))
    for kind in ("head", "helmet"):
        ks = [c for c in cases if c["kind"] == kind]
        dist = {g: sum(c["gt"] == g for c in ks) for g in ("head", "helmet", "background")}
        print(f"{kind} 케이스 {len(ks)}개 · 정답 분포 {dist}")


if __name__ == "__main__":
    main()
