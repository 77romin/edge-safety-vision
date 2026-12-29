"""포맷별(PyTorch / ONNX / TensorRT) 정확도·지연시간 벤치마크. Day 2~3용.

사용:
    python optimize/benchmark.py --data hardhat.yaml \
        --models best.pt best.onnx best_fp16.engine best_int8.engine --device 0
    기기를 모델마다 다르게: --models best.pt@mps best.pt@cpu best.onnx@cpu
출력: 콘솔에 마크다운 결과표 + docs/benchmark.json

측정 원칙: 같은 기기, 입력 640, 워밍업 후 반복 측정, 전처리~후처리 포함 wall-clock.
"""
import argparse
import json
import os
import statistics
import time
from pathlib import Path

import cv2
import yaml
from ultralytics import YOLO


def load_images(data_yaml: str, n: int):
    cfg = yaml.safe_load(Path(data_yaml).expanduser().read_text())
    img_dir = Path(cfg["path"]) / cfg["test"]
    paths = sorted(p for p in img_dir.iterdir() if p.suffix.lower() in {".jpg", ".jpeg", ".png"})[:n]
    return [cv2.imread(str(p)) for p in paths]


def bench(model_path, imgs, device, imgsz, warmup, iters, half):
    m = YOLO(model_path, task="detect")
    kw = dict(imgsz=imgsz, device=device, verbose=False, half=half)
    for i in range(warmup):
        m.predict(imgs[i % len(imgs)], **kw)
    wall, infer, pre, post = [], [], [], []
    for i in range(iters):
        t0 = time.perf_counter()
        r = m.predict(imgs[i % len(imgs)], **kw)[0]
        wall.append((time.perf_counter() - t0) * 1000)
        infer.append(r.speed["inference"])
        pre.append(r.speed["preprocess"])
        post.append(r.speed["postprocess"])
    wall.sort()
    p = lambda q: wall[min(len(wall) - 1, int(len(wall) * q))]
    return {"p50_ms": round(p(0.5), 2), "p95_ms": round(p(0.95), 2),
            "pre_ms": round(statistics.median(pre), 2), "infer_ms": round(statistics.median(infer), 2),
            "post_ms": round(statistics.median(post), 2), "fps": round(1000 / statistics.mean(wall), 1)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--models", nargs="+", required=True)
    ap.add_argument("--device", default="0", help="GPU 번호 또는 cpu / mps")
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--warmup", type=int, default=30)
    ap.add_argument("--iters", type=int, default=300)
    ap.add_argument("--n-images", type=int, default=100)
    ap.add_argument("--skip-acc", action="store_true", help="정확도 측정 생략(속도만)")
    ap.add_argument("--out", default="docs/benchmark.json")
    a = ap.parse_args()

    imgs = load_images(a.data, a.n_images)
    rows = []
    for spec in a.models:
        mp, _, dev = spec.partition("@")
        dev = dev or a.device
        half = "fp16" in Path(mp).stem.lower()
        row = {"model": f"{Path(mp).name} ({dev})", "device": dev, "size_mb": round(os.path.getsize(mp) / 2**20, 1)}
        if not a.skip_acc:
            v = YOLO(mp, task="detect").val(data=a.data, split="test", imgsz=a.imgsz, device=dev,
                                             batch=1, half=half, plots=False, verbose=False)
            row.update(map50=round(v.box.map50, 4), map50_95=round(v.box.map, 4))
        row.update(bench(mp, imgs, dev, a.imgsz, a.warmup, a.iters, half))
        rows.append(row)
        print(row)

    print("\n| Format | mAP50 | mAP50-95 | p50 / p95 (ms) | pre / infer / post (ms) | FPS | Size (MB) |")
    print("|---|---|---|---|---|---|---|")
    for r in rows:
        print(f"| {r['model']} | {r.get('map50', '-')} | {r.get('map50_95', '-')} | {r['p50_ms']} / {r['p95_ms']} "
              f"| {r['pre_ms']} / {r['infer_ms']} / {r['post_ms']} | {r['fps']} | {r['size_mb']} |")
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps({"device": a.device, "imgsz": a.imgsz, "rows": rows}, indent=2))


if __name__ == "__main__":
    main()
