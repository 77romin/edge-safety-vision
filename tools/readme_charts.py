"""README에 넣는 그래프를 한 번에 만든다. 숫자는 전부 저장소의 측정 결과 파일에서 읽는다.

    docs/assets/chart_improvements(.dark).png   바꾸기 전과 후 요약 (6칸)
    docs/assets/chart_tensorrt(.dark).png       추론 최적화: PyTorch → ONNX → TensorRT (Tesla T4)
    docs/assets/chart_mac(.dark).png            GPU 없는 엣지 (Mac mini)
    docs/assets/chart_threshold(.dark).png      미착용 임계값: 놓침과 헛알람의 교환
    docs/assets/chart_threads(.dark).png        컨테이너 추론 스레드 설정

그림 글자는 영어로 통일한다 (README 4개 언어가 같은 그림을 쓴다).
색은 다이어그램과 같은 blueprint 팔레트: 강조색 하나, 나머지는 회색.

사용: python tools/readme_charts.py
"""
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "assets"
SKINS = {
    "light": dict(paper="#f4f7fb", ink="#1a2744", muted="#3d4f72", grid="#dfe6ef", bar="#aab6c6", accent="#1b4f9c"),
    "dark": dict(paper="#1b2436", ink="#f4f7fb", muted="#b7c3d4", grid="#2c3850", bar="#56657f", accent="#7eb3f0"),
}

for f in Path.home().glob(".fonts/Geist*.ttf"):  # 있으면 다이어그램과 같은 글꼴을 쓴다
    try:
        font_manager.fontManager.addfont(str(f))
    except Exception:  # noqa: BLE001
        pass
if any(f.name == "Geist" for f in font_manager.fontManager.ttflist):
    plt.rcParams["font.family"] = "Geist"


def load(rel):
    return json.loads((ROOT / rel).read_text())


def panel(ax, c, title, names, values, accent_index, fmt="{:.1f}", note=None):
    """가로 막대 한 칸. 강조할 막대 하나만 강조색, 값은 막대 끝에 직접 적는다."""
    cols = [c["accent"] if i == accent_index else c["bar"] for i in range(len(values))]
    ax.barh(names, values, color=cols, height=0.58)
    ax.set_xlim(0, max(values) * 1.2)
    if not ax.yaxis_inverted():  # 여러 칸이 y축을 같이 쓸 때 두 번 뒤집히지 않게
        ax.invert_yaxis()
    ax.set_title(title, loc="left", fontsize=10.5, color=c["ink"], pad=8, fontweight="medium")
    if note:
        ax.text(0, 1.0, note, transform=ax.transAxes, fontsize=8, color=c["muted"], va="bottom", ha="left")
        ax.set_title(title, loc="left", fontsize=10.5, color=c["ink"], pad=20, fontweight="medium")
    for i, v in enumerate(values):
        ax.text(v, i, " " + fmt.format(v), va="center", ha="left", fontsize=9, color=c["ink"])
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(c["grid"])
    ax.tick_params(axis="y", length=0, colors=c["ink"], labelsize=9)
    ax.tick_params(axis="x", colors=c["muted"], labelsize=8, length=0)
    ax.grid(axis="x", color=c["grid"], linewidth=0.8)
    ax.set_axisbelow(True)
    ax.set_facecolor(c["paper"])


def save(fig, c, name, skin):
    fig.patch.set_facecolor(c["paper"])
    fig.savefig(OUT / f"{name}{'-dark' if skin == 'dark' else ''}.png", dpi=170, facecolor=c["paper"])
    plt.close(fig)


def improvements(skin):
    c = SKINS[skin]
    t4 = {r["model"].split(" ")[0]: r for r in load("docs/benchmark_t4.json")["rows"]}
    sweep = {r["head_conf"]: r for r in load("docs/eval/threshold_sweep.json")["rows"]}
    track = load("docs/stream/site1_track/summary.json")
    rows = load("docs/service/pipeline_sweep.json")["rows"]
    default = next(r for r in rows if isinstance(r["threads"], str))
    chosen = load("docs/service/pipeline_sweep.json")["chosen"]
    panels = [
        ("Inference time per frame (ms)", "Tesla T4 · lower is better", ["PyTorch", "TensorRT FP16"],
         [t4["best.pt"]["p50_ms"], t4["best_fp16.engine"]["p50_ms"]], "{:.1f}"),
        ("Missed no-helmet heads", "500 test images, 580 heads · lower is better", ["threshold 0.25", "threshold 0.10"],
         [sweep[0.25]["fn"], sweep[0.1]["fn"]], "{:.0f}"),
        ("False alarms (the cost of that change)", "same test · lower is better", ["threshold 0.25", "threshold 0.10"],
         [sweep[0.25]["fp"], sweep[0.1]["fp"]], "{:.0f}"),
        ("Alerts for one person staying 60 s", "lower is better", ["10 s timer rule", "per-person tracking"],
         [track["events_if_time_rule"], track["events"]], "{:.0f}"),
        ("Container throughput (FPS)", "input is 30 FPS · higher is better", ["default threads", "4 threads"],
         [default["fps"], chosen["fps"]], "{:.1f}"),
        ("Container CPU cores used", "same run · lower is better", ["default threads", "4 threads"],
         [default["detector_cpu_percent"] / 100, chosen["detector_cpu_percent"] / 100], "{:.1f}"),
    ]
    fig, axes = plt.subplots(2, 3, figsize=(12.5, 4.6))
    for ax, (title, note, names, values, fmt) in zip(axes.flat, panels):
        panel(ax, c, title, names, values, 1, fmt, note)
    fig.tight_layout(h_pad=2.2, w_pad=2.0)
    save(fig, c, "chart_improvements", skin)


def tensorrt(skin):
    c = SKINS[skin]
    rows = load("docs/benchmark_t4.json")["rows"]
    names = ["PyTorch", "ONNX Runtime (CUDA)", "TensorRT FP32", "TensorRT FP16", "TensorRT INT8"]
    best = min(range(len(rows)), key=lambda i: rows[i]["p50_ms"])
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.2), sharey=True)
    panel(axes[0], c, "Time per frame, p50 (ms)", names, [r["p50_ms"] for r in rows], best, "{:.2f}",
          "Tesla T4, batch 1, 640x640, pre/post-processing included · lower is better")
    panel(axes[1], c, "Accuracy kept? mAP50 on the test set", names, [r["map50"] for r in rows], best, "{:.4f}",
          "500 test images · higher is better")
    fig.tight_layout(w_pad=2.0)
    save(fig, c, "chart_tensorrt", skin)


def mac(skin):
    c = SKINS[skin]
    rows = load("docs/benchmark_mac.json")["rows"]
    names = {"mps": "PyTorch (Apple GPU)", "cpu": "PyTorch (CPU)"}
    labels = ["ONNX Runtime (CPU)" if r["model"].startswith("best.onnx") else names.get(str(r.get("device")), r["model"]) for r in rows]
    pick = next(i for i, r in enumerate(rows) if r["model"].startswith("best.onnx"))
    fig, axes = plt.subplots(1, 2, figsize=(11, 2.5), sharey=True)
    panel(axes[0], c, "Time per frame, p50 (ms)", labels, [r["p50_ms"] for r in rows], pick, "{:.1f}",
          "Mac mini (Apple M6), batch 1, 640x640 · lower is better")
    panel(axes[1], c, "Frames per second", labels, [r["fps"] for r in rows], pick, "{:.0f}", "a camera sends 15 to 30 · higher is better")
    fig.tight_layout(w_pad=2.0)
    save(fig, c, "chart_mac", skin)


def threshold(skin):
    c = SKINS[skin]
    sweep = {r["head_conf"]: r for r in load("docs/eval/threshold_sweep.json")["rows"]}
    confs = [0.05, 0.1, 0.25, 0.5]
    names = [f"no-helmet ≥ {v:.2f}" for v in confs]
    fig, axes = plt.subplots(1, 2, figsize=(11, 2.9), sharey=True)
    panel(axes[0], c, "Missed no-helmet heads", names, [sweep[v]["fn"] for v in confs], 1, "{:.0f}",
          "out of 580 in 500 test images · lower is better")
    panel(axes[1], c, "False alarms", names, [sweep[v]["fp"] for v in confs], 1, "{:.0f}", "same test · lower is better")
    fig.tight_layout(w_pad=2.0)
    save(fig, c, "chart_threshold", skin)


def threads(skin):
    c = SKINS[skin]
    d = load("docs/service/pipeline_sweep.json")
    rows, chosen = d["rows"], d["chosen"]
    names = [(f"default ({str(r['threads'])[8:-1]} threads)" if isinstance(r["threads"], str)
              else f"{r['threads']} thread" + ("s" if r["threads"] > 1 else "")) + (", spin" if r["spin"] else "")
             for r in rows]
    pick = next(i for i, r in enumerate(rows) if (r["threads"], r["spin"]) == (chosen["threads"], chosen["spin"]))
    fig, axes = plt.subplots(1, 3, figsize=(12.5, 3.9), sharey=True)
    panel(axes[0], c, "Throughput (FPS)", names, [r["fps"] for r in rows], pick, "{:.1f}", "input is 30 FPS · higher is better")
    panel(axes[1], c, "Latency, p50 (ms)", names, [r["latency_ms_p50"] for r in rows], pick, "{:.1f}", "frame received to decision · lower is better")
    panel(axes[2], c, "CPU cores used", names, [r["detector_cpu_percent"] / 100 for r in rows], pick, "{:.1f}", "detector container · lower is better")
    fig.tight_layout(w_pad=2.0)
    save(fig, c, "chart_threads", skin)


if __name__ == "__main__":
    for skin in ("light", "dark"):
        for fn in (improvements, tensorrt, mac, threshold, threads):
            fn(skin)
    print("saved:", ", ".join(sorted(p.name for p in OUT.glob("chart_*.png"))))
