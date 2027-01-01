"""README용 비교 그래프 생성.

사용:
    python tools/plot_results.py benchmark --json docs/benchmark.json --out docs/assets/benchmark.png
    python tools/plot_results.py vlm --json docs/vlm_eval.json --out docs/assets/cv_vs_vlm.png
    python tools/plot_results.py threads --json docs/service/pipeline_sweep.json --out docs/assets/container_threads.png

benchmark.json: optimize/benchmark.py 출력 그대로
vlm_eval.json 예시 (Day 5에 채움):
    {"cv_only": {"precision": 0.0, "recall": 0.0, "alerts": 0},
     "cv_vlm":  {"precision": 0.0, "recall": 0.0, "alerts": 0, "vlm_ms": 0}}
"""
import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

INK, MUTED, ACCENT = "#1f2a2e", "#9aa7ad", "#00a862"


def style(ax, title):
    ax.set_title(title, loc="left", fontsize=12, color=INK, pad=10)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.tick_params(colors=INK)
    ax.grid(axis="x", color="#e6eaec", linewidth=0.8)
    ax.set_axisbelow(True)


def benchmark(js, out):
    rows = json.loads(Path(js).read_text())["rows"]
    names = [r["model"] for r in rows]
    fig, axes = plt.subplots(1, 2, figsize=(10, 0.6 * len(rows) + 1.8))
    best = min(range(len(rows)), key=lambda i: rows[i]["p50_ms"])
    cols = [ACCENT if i == best else MUTED for i in range(len(rows))]
    axes[0].barh(names, [r["p50_ms"] for r in rows], color=cols)
    style(axes[0], "Latency p50 (ms, lower is better)")
    for i, r in enumerate(rows):
        axes[0].text(r["p50_ms"], i, f" {r['p50_ms']}", va="center", fontsize=9, color=INK)
    if all("map50" in r for r in rows):
        axes[1].barh(names, [r["map50"] for r in rows], color=cols)
        axes[1].set_xlim(0, 1)
        style(axes[1], "mAP50 (accuracy kept?)")
        for i, r in enumerate(rows):
            axes[1].text(r["map50"], i, f" {r['map50']:.3f}", va="center", fontsize=9, color=INK)
        axes[1].set_yticklabels([])
    for ax in axes:
        ax.invert_yaxis()
    fig.tight_layout()
    fig.savefig(out, dpi=160)


def threads(js, out):
    """컨테이너 파이프라인의 스레드 설정 비교 (tools/sweep_pipeline.py 출력)."""
    d = json.loads(Path(js).read_text())
    rows, chosen = d["rows"], d.get("chosen") or {}
    names = [(f"default ({str(r['threads'])[8:-1]} threads)" if isinstance(r["threads"], str)
              else f"{r['threads']} thread" + ("s" if r["threads"] > 1 else "")) + (", spin" if r["spin"] else "")
             for r in rows]
    cols = [ACCENT if (r["threads"], r["spin"]) == (chosen.get("threads"), chosen.get("spin")) else MUTED for r in rows]
    panels = [("fps", "FPS (input is 30, higher is better)", 1),
              ("latency_ms_p50", "Latency p50 (ms, lower is better)", 1),
              ("detector_cpu_percent", "CPU cores used (lower is better)", 100)]
    fig, axes = plt.subplots(1, 3, figsize=(12.5, 0.5 * len(rows) + 1.6), sharey=True)
    for ax, (key, title, div) in zip(axes, panels):
        vals = [r[key] / div for r in rows]
        ax.barh(names, vals, color=cols, height=0.62)
        style(ax, title)
        ax.set_xlim(0, max(vals) * 1.18)
        for i, v in enumerate(vals):
            ax.text(v, i, f" {v:.1f}", va="center", fontsize=9, color=INK)
    axes[0].invert_yaxis()
    fig.tight_layout()
    fig.savefig(out, dpi=160)


def vlm(js, out):
    d = json.loads(Path(js).read_text())
    metrics = ["precision", "recall"]
    fig, ax = plt.subplots(figsize=(7, 3))
    y = range(len(metrics))
    ax.barh([i - 0.18 for i in y], [d["cv_only"][m] for m in metrics], height=0.35, color=MUTED, label="CV only")
    ax.barh([i + 0.18 for i in y], [d["cv_vlm"][m] for m in metrics], height=0.35, color=ACCENT, label="CV + VLM")
    ax.set_yticks(list(y), metrics)
    ax.set_xlim(0, 1)
    ax.invert_yaxis()
    ax.legend(frameon=False, loc="lower right")
    a0, a1 = d["cv_only"].get("alerts"), d["cv_vlm"].get("alerts")
    sub = f" · alerts {a0} → {a1}" if a0 and a1 is not None else ""
    style(ax, f"False-alarm filtering{sub}")
    fig.tight_layout()
    fig.savefig(out, dpi=160)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", choices=["benchmark", "vlm", "threads"])
    ap.add_argument("--json", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    {"benchmark": benchmark, "vlm": vlm, "threads": threads}[a.kind](a.json, a.out)
    print("saved:", a.out)
