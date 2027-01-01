"""VLM 응답 진단: 정답별 응답 분포, 머리 크기별 정확도, 열린 질문으로 VLM이 실제로 무엇을 보는지 확인.

사용: python vlm/diagnose.py --cases /content/cases --answers /content/results_vlm/answers.jsonl
"""
import argparse
import base64
import json
import urllib.request
from collections import Counter
from pathlib import Path


def ask(url, model, img, prompt):
    b64 = base64.b64encode(Path(img).read_bytes()).decode()
    body = {"model": model, "temperature": 0, "max_tokens": 50, "messages": [{"role": "user", "content": [
        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}}, {"type": "text", "text": prompt}]}]}
    req = urllib.request.Request(f"{url}/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())["choices"][0]["message"]["content"].strip().replace("\n", " ")


ap = argparse.ArgumentParser()
ap.add_argument("--cases", default="/content/cases")
ap.add_argument("--answers", default="/content/results_vlm/answers.jsonl")
ap.add_argument("--url", default="http://localhost:8000/v1")
ap.add_argument("--model", default="Qwen/Qwen2.5-VL-3B-Instruct")
ap.add_argument("--probe", type=int, default=5)
a = ap.parse_args()
A = [json.loads(x) for x in open(a.answers) if x.strip()]

print("== 정답 x VLM 응답")
ct = Counter((r["gt"], r["vlm"]) for r in A)
for g in ("head", "helmet", "background"):
    print(f"  gt={g:10s}", {v: ct[(g, v)] for v in ("hard_hat", "cap_or_hat", "bare_head", "unclear")})

print("== 머리 높이(px)별 VLM 정확도 (정답이 head/helmet인 것)")
for lo, hi in ((0, 20), (20, 30), (30, 45), (45, 70), (70, 9999)):
    for g in ("head", "helmet"):
        rs = [r for r in A if r["gt"] == g and lo <= r["box_h"] < hi]
        ok = sum((r["vlm"] == "hard_hat") == (g == "helmet") for r in rs)
        print(f"  {lo:>3}~{hi:<4} gt={g:6s} n={len(rs):4d} 정확 {ok / len(rs):.2f}" if rs else f"  {lo:>3}~{hi:<4} gt={g:6s} n=0")

print("== 열린 질문 (가장 큰 미착용 머리 / 가장 큰 안전모)")
Q1 = "What is on this person's head? Answer in one short sentence."
Q2 = "Is the person's hair visible? Is there a helmet? Answer in one short sentence."
for g in ("head", "helmet"):
    big = sorted([r for r in A if r["gt"] == g], key=lambda r: -r["box_h"])[:a.probe]
    for r in big:
        p = Path(a.cases) / "crops" / r["crop"]
        print(f"  gt={g} h={r['box_h']} cv={r['kind']}:{r['conf']} vlm={r['vlm']} crop={r['crop']}")
        print("     Q1:", ask(a.url, a.model, p, Q1))
        print("     Q2:", ask(a.url, a.model, p, Q2))
