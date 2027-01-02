"""head(미착용) 전용 conf 임계값을 바꿔 가며 recall과 오탐(FP) 박스 수를 측정한다.

사용:
    python tools/threshold_sweep.py --weights runs/y11n_hardhat2/weights/best.pt \
        --data ~/datasets/hardhat2/hardhat.yaml --device mps

    # 추론 없이, 저장해 둔 결과로 표와 그래프만 다시 만든다 (ultralytics 없이 동작)
    python tools/threshold_sweep.py --from-json docs/eval/threshold_sweep.json --plot /tmp/head_threshold.png

출력:
    docs/eval/threshold_sweep.json   (--out. 저장소의 실험 원본이 기본값이므로, 다시 잴 때는 다른 경로를 준다)
    docs/assets/head_threshold.png   (--plot)

helmet 임계값은 고정(--helmet-conf)하고 head 임계값만 바꾼다.
수치는 추적과 알림 규칙을 거치기 전의 박스 단위다. FP는 오탐 박스 수이지 관제자가 받는 헛알람(오경보) 수가 아니다.
'missed_as_helmet'은 미착용자를 착용으로 잘못 본 수 (알림 자체가 만들어지지 않는 경우).
"""
import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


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


def evaluate(cache, head_id, helmet_id, head_conf, helmet_conf, thr_iou):
    tp = fp = fn = as_helmet = 0
    for gt, preds in cache:
        keep = [p for p in preds if p[2] >= (head_conf if p[0] == head_id else helmet_conf)]
        heads = sorted([p for p in keep if p[0] == head_id], key=lambda x: -x[2])
        gt_heads = [g for g in gt if g[0] == head_id]
        matched = set()
        for _, pb, _ in heads:
            best, bi = 0.0, -1
            for gi, (_, gb) in enumerate(gt_heads):
                if gi not in matched:
                    v = iou(pb, gb)
                    if v > best:
                        best, bi = v, gi
            if best >= thr_iou:
                matched.add(bi)
                tp += 1
            else:
                fp += 1
        for gi, (_, gb) in enumerate(gt_heads):
            if gi in matched:
                continue
            fn += 1
            if any(p[0] == helmet_id and iou(p[1], gb) >= thr_iou for p in keep):
                as_helmet += 1
    rec = tp / (tp + fn) if tp + fn else 0
    prec = tp / (tp + fp) if tp + fp else 0
    return {"head_conf": head_conf, "tp": tp, "fp": fp, "fn": fn, "missed_as_helmet": as_helmet,
            "recall": round(rec, 4), "precision": round(prec, 4)}


def print_table(rows):
    print("| head conf | recall | precision | TP | FP(오탐) | FN(놓침) | 착용으로 오인 |")
    print("|---|---|---|---|---|---|---|")
    for r in rows:
        print(f"| {r['head_conf']:.2f} | {r['recall']:.3f} | {r['precision']:.3f} | {r['tp']} | {r['fp']} | {r['fn']} | {r['missed_as_helmet']} |")


def plot(rows, path):
    xs = [r["head_conf"] for r in rows]
    fig, ax1 = plt.subplots(figsize=(8, 4))
    ax1.plot(xs, [r["recall"] for r in rows], marker="o", color="#00a862", label="head recall")
    ax1.plot(xs, [r["precision"] for r in rows], marker="o", color="#9aa7ad", label="head precision")
    ax1.set_xlabel("head confidence threshold")
    ax1.set_ylim(0.5, 1.0)
    ax1.axvline(0.25, color="#cccccc", linestyle="--", linewidth=1)
    ax1.text(0.252, 0.52, "default 0.25", color="#888888", fontsize=8)
    ax2 = ax1.twinx()
    ax2.bar(xs, [r["fp"] for r in rows], width=0.012, color="#ff6f59", alpha=0.35, label="false positives (FP)")
    ax2.set_ylabel("false positives (FP boxes, before tracking)")
    ax1.set_zorder(ax2.get_zorder() + 1)  # 선이 막대 위에 보이도록
    ax1.patch.set_visible(False)
    for ax in (ax1, ax2):
        ax.spines["top"].set_visible(False)
    h1, l1 = ax1.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax1.legend(h1 + h2, l1 + l2, frameon=False, loc="lower left", fontsize=9)
    ax1.set_title("Lower head threshold: fewer misses, more false positives", loc="left", fontsize=11)
    fig.tight_layout()
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=160)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights")
    ap.add_argument("--data")
    ap.add_argument("--split", default="test")
    ap.add_argument("--device", default=None)
    ap.add_argument("--helmet-conf", type=float, default=0.25)
    ap.add_argument("--iou", type=float, default=0.5)
    ap.add_argument("--out", default="docs/eval/threshold_sweep.json")
    ap.add_argument("--plot", default="docs/assets/head_threshold.png")
    ap.add_argument("--from-json", help="저장해 둔 결과(JSON)로 표와 그래프만 다시 만든다. 추론도, --out 쓰기도 하지 않는다")
    a = ap.parse_args()

    if a.from_json:
        rows = json.loads(Path(a.from_json).read_text())["rows"]
        print_table(rows)
        plot(rows, a.plot)
        print("saved:", a.plot, "(from", a.from_json + ")")
        return
    if not a.weights or not a.data:
        ap.error("--weights 와 --data 가 필요합니다 (저장된 결과로 그래프만 만들려면 --from-json)")

    import cv2
    import yaml
    from ultralytics import YOLO

    model = YOLO(a.weights)
    inv = {v: k for k, v in model.names.items()}
    head_id, helmet_id = inv["head"], inv["helmet"]
    cfg = yaml.safe_load(Path(a.data).expanduser().read_text())
    root = Path(cfg["path"])
    img_dir = root / cfg[a.split]
    lbl_dir = root / cfg[a.split].replace("images", "labels")

    cache = []  # 추론은 한 번만 (conf 0.01), 임계값은 사후 적용
    for p in sorted(img_dir.iterdir()):
        img = cv2.imread(str(p))
        if img is None:
            continue
        h, w = img.shape[:2]
        r = model.predict(img, conf=0.01, device=a.device, verbose=False)[0]
        preds = [(int(c), b, s) for c, b, s in zip(r.boxes.cls.tolist(), r.boxes.xyxy.tolist(), r.boxes.conf.tolist())]
        cache.append((load_gt(lbl_dir / f"{p.stem}.txt", w, h), preds))

    grid = [0.05, 0.08, 0.10, 0.12, 0.15, 0.18, 0.20, 0.25, 0.30, 0.35, 0.40, 0.50]
    rows = [evaluate(cache, head_id, helmet_id, t, a.helmet_conf, a.iou) for t in grid]
    print_table(rows)

    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps({"helmet_conf": a.helmet_conf, "rows": rows}, indent=2))
    plot(rows, a.plot)
    print("saved:", a.out, a.plot)


if __name__ == "__main__":
    main()
