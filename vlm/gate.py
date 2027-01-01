"""머리가 일정 크기 이상일 때만 VLM 필터를 적용하면 어떻게 되는지 사후 계산 (재추론 없음).

사용: python vlm/gate.py --answers /content/results_vlm/v2_yesno/answers.jsonl --gt-head-total 580
"""
import argparse
import json

ap = argparse.ArgumentParser()
ap.add_argument("--answers", required=True)
ap.add_argument("--gt-head-total", type=int, default=580)
a = ap.parse_args()
H = [r for r in (json.loads(x) for x in open(a.answers) if x.strip()) if r["kind"] == "head"]
print("| VLM 적용 조건 (머리 높이) | VLM 호출 | 알람 | TP | FP | Precision | Recall |")
print("|---|---|---|---|---|---|---|")
for t in (None, 0, 20, 30, 45, 70):
    if t is None:
        keep, calls, name = H, 0, "적용 안 함 (CV 단독)"
    else:
        keep = [r for r in H if r["box_h"] < t or r["vlm"] != "hard_hat"]
        calls, name = sum(r["box_h"] >= t for r in H), f"{t}px 이상"
    tp = len({r["gt_key"] for r in keep if r["gt"] == "head"})
    fp = sum(r["gt"] != "head" for r in keep)
    print(f"| {name} | {calls} | {len(keep)} | {tp} | {fp} | {tp / (tp + fp):.3f} | {tp / a.gt_head_total:.3f} |")
