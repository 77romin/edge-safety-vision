"""docker compose 로 떠 있는 탐지기의 스레드 설정을 바꿔 가며 실제 파이프라인 성능을 잰다.

설정마다 탐지기 컨테이너만 다시 띄우고, 안정된 뒤 30초 동안의 처리 FPS·판정 지연·CPU 사용률을 기록한다.
마지막에는 'FPS가 최고치의 97% 이상인 설정 중 CPU를 가장 적게 쓰는 것'으로 다시 띄워 둔다.

사용: docker compose up -d  →  python tools/sweep_pipeline.py
"""
import argparse
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def compose(args, env=None):
    return subprocess.run(["docker", "compose", *args], cwd=ROOT, env={**os.environ, **(env or {})},
                          capture_output=True, text=True, timeout=180)


def stats(service):
    """컨테이너의 CPU 사용률(%)을 3번 재서 평균. 100% = 코어 1개."""
    cid = compose(["ps", "-q", service]).stdout.strip()
    cpu, mem = [], ""
    for _ in range(3):
        out = subprocess.run(["docker", "stats", "--no-stream", "--format", "{{.CPUPerc}}|{{.MemUsage}}", cid],
                             capture_output=True, text=True, timeout=60).stdout.strip()
        if "|" in out:
            c, mem = out.split("|")
            cpu.append(float(c.rstrip("%")))
    return (round(sum(cpu) / len(cpu), 1) if cpu else None), mem.split("/")[0].strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://localhost:8000")
    ap.add_argument("--camera", default="cam1")
    ap.add_argument("--settle", type=float, default=15, help="다시 띄운 뒤 측정 전에 기다릴 시간(초)")
    ap.add_argument("--window", type=float, default=30, help="측정 구간(초)")
    ap.add_argument("--out", default="docs/service/pipeline_sweep.json")
    a = ap.parse_args()

    def camera(after_ms):
        try:
            with urllib.request.urlopen(a.api + "/api/cameras", timeout=5) as r:
                cams = json.loads(r.read())
        except OSError:
            return None
        c = next((c for c in cams if c["camera_id"] == a.camera), None)
        return c if c and c.get("online") and c.get("ts_ms", 0) > after_ms else None

    def wait(after_ms, timeout=150):
        end = time.time() + timeout
        while time.time() < end:
            c = camera(after_ms)
            if c:
                return c
            time.sleep(1)
        return None

    ncpu = int(subprocess.run(["docker", "info", "--format", "{{.NCPU}}"], capture_output=True, text=True).stdout or 0)
    configs = [(0, 1)] + [(t, 0) for t in (1, 2, 4, 6, 8) if t <= ncpu] + [(4, 1)]
    rows = []
    for threads, spin in configs:
        env = {"ORT_THREADS": str(threads), "ORT_SPIN": str(spin)}
        t0 = time.time()
        compose(["up", "-d", "--force-recreate", "--no-deps", "detector"], env)
        s1 = wait((t0 + a.settle) * 1000)
        cpu, mem = stats("detector") if s1 else (None, "")
        s2 = wait(s1["ts_ms"] + a.window * 1000 - 1) if s1 else None
        row = {"threads": threads or f"default({ncpu})", "spin": bool(spin)}
        if s2:
            row.update(fps=round((s2["processed_frames"] - s1["processed_frames"]) / ((s2["ts_ms"] - s1["ts_ms"]) / 1000), 1),
                       latency_ms_p50=s2.get("latency_ms_p50"), detector_cpu_percent=cpu, detector_mem=mem,
                       reconnects=s2.get("reconnects"))
        else:
            row["error"] = "탐지기 상태를 받지 못함"
        rows.append(row)
        print(row, flush=True)

    ok = [r for r in rows if "fps" in r and r["detector_cpu_percent"] is not None]
    chosen = None
    if ok:
        top = max(r["fps"] for r in ok)
        chosen = min((r for r in ok if r["fps"] >= 0.97 * top), key=lambda r: r["detector_cpu_percent"])
        threads = 0 if isinstance(chosen["threads"], str) else chosen["threads"]
        compose(["up", "-d", "--force-recreate", "--no-deps", "detector"],
                {"ORT_THREADS": str(threads), "ORT_SPIN": str(int(chosen["spin"]))})
    camera_cpu, camera_mem = stats("camera")
    result = {"meta": {"docker_cpus": ncpu, "settle_s": a.settle, "window_s": a.window, "source_fps": 30,
                       "camera_cpu_percent": camera_cpu, "camera_mem": camera_mem,
                       "rule": "FPS가 최고치의 97% 이상인 설정 중 CPU 사용률이 가장 낮은 것"},
              "rows": rows, "chosen": chosen}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(result, indent=2, ensure_ascii=False))
    print("선택:", chosen)


if __name__ == "__main__":
    main()
