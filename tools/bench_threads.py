"""추론 스레드 수와 대기 방식(spin)에 따라 속도와 CPU 사용량이 어떻게 달라지는지 잰다.

ONNX Runtime은 기본으로 코어를 전부 쓰고, 일이 없을 때도 스레드가 CPU를 쥔 채 기다린다(spin).
코어를 다른 프로그램과 나눠 쓰는 환경에서는 이 기본값이 오히려 느릴 수 있어서 직접 재 본다.

두 가지 상황을 잰다.
  연속    쉬지 않고 계속 추론 (낼 수 있는 최대 속도)
  30fps   카메라처럼 33ms마다 한 장씩 추론 (실제 운영에 가까움. 사이사이 쉬는 동안의 CPU 낭비가 드러난다)

사용 (이 기계):   python tools/bench_threads.py --out docs/service/threads_native.json
사용 (컨테이너): docker run --rm -v "$PWD/tools:/app/tools:ro" edge-safety-vision:local \
                   python tools/bench_threads.py > docs/service/threads_docker.json
"""
import argparse
import json
import os
import platform
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "service"))
from detector import Detector  # noqa: E402


def pct(xs, q):
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, int(len(xs) * q))], 2)


def measure(det, frame, n, fps):
    for _ in range(10):
        det.detect(frame)
    times = []
    cpu0, wall0 = time.process_time(), time.perf_counter()
    next_tick = wall0
    for _ in range(n):
        if fps:  # 다음 프레임 시각까지 쉰다. 이미 늦었으면 바로 다음 장을 처리한다
            next_tick = max(next_tick + 1 / fps, time.perf_counter())
            time.sleep(max(0.0, next_tick - time.perf_counter()))
        t0 = time.perf_counter()
        det.detect(frame)
        times.append((time.perf_counter() - t0) * 1000)
    wall = time.perf_counter() - wall0
    return {"ms_p50": pct(times, 0.5), "ms_p95": pct(times, 0.95), "achieved_fps": round(n / wall, 1),
            "cpu_cores_used": round((time.process_time() - cpu0) / wall, 2)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", default="weights/best.onnx")
    ap.add_argument("--threads", type=int, nargs="+", default=[0, 1, 2, 4, 6, 8], help="0 = ONNX Runtime 기본값")
    ap.add_argument("--n", type=int, default=90)
    ap.add_argument("--out", default=None, help="안 주면 화면(stdout)에 JSON만 출력")
    a = ap.parse_args()

    import onnxruntime as ort
    frame = np.random.default_rng(0).integers(0, 255, (1080, 1920, 3), dtype=np.uint8)
    cores = os.cpu_count()
    rows = []
    for threads in a.threads:
        if threads > cores:
            continue
        for spin in (True, False):
            det = Detector(a.weights, threads=threads, spin=spin)
            row = {"threads": threads or f"default({cores})", "spin": spin,
                   "continuous": measure(det, frame, a.n, 0), "paced_30fps": measure(det, frame, a.n, 30)}
            rows.append(row)
            print(f"threads {str(row['threads']):>12s} spin {str(spin):5s} | 연속 {row['continuous']['ms_p50']:6.1f} ms "
                  f"{row['continuous']['cpu_cores_used']:5.2f}코어 | 30fps {row['paced_30fps']['ms_p50']:6.1f} ms "
                  f"{row['paced_30fps']['achieved_fps']:5.1f}fps {row['paced_30fps']['cpu_cores_used']:5.2f}코어",
                  file=sys.stderr, flush=True)
    result = {"meta": {"machine": f"{platform.system()} {platform.machine()}", "cpu_count": cores,
                       "onnxruntime": ort.__version__, "weights": Path(a.weights).name,
                       "frame": "1920x1080 (전처리·후처리 포함)", "iterations": a.n}, "rows": rows}
    text = json.dumps(result, indent=2, ensure_ascii=False)
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(text)
    else:
        print(text)


if __name__ == "__main__":
    main()
