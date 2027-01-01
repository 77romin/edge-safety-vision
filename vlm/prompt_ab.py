"""프롬프트 형식 비교: 같은 크롭(미착용 N개 + 착용 N개)에 여러 프롬프트를 던져 정확도를 잰다.

사용: python vlm/prompt_ab.py --cases /content/cases --n 100
"""
import argparse
import json
import random
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from verify import PROMPTS, ask, parse_any

ap = argparse.ArgumentParser()
ap.add_argument("--cases", default="/content/cases")
ap.add_argument("--url", default="http://localhost:8000/v1")
ap.add_argument("--model", default="Qwen/Qwen2.5-VL-3B-Instruct")
ap.add_argument("--n", type=int, default=100)
ap.add_argument("--out", default="/content/results_vlm/prompt_ab.json")
a = ap.parse_args()
cd = Path(a.cases)
C = [json.loads(x) for x in (cd / "cases.jsonl").read_text().split("\n") if x.strip()]
rng = random.Random(0)
S = rng.sample([c for c in C if c["gt"] == "head"], a.n) + rng.sample([c for c in C if c["gt"] == "helmet"], a.n)
res = {}
print("| prompt | 미착용 정답률 | 착용 정답률 | 전체 | unclear |")
print("|---|---|---|---|---|")
for pid, prompt in PROMPTS.items():
    def work(c):
        try:
            return parse_any(pid, ask(a.url, a.model, cd / "crops" / c["crop"], prompt)[0])[0]
        except Exception:
            return "unclear"
    with ThreadPoolExecutor(8) as ex:
        out = list(ex.map(work, S))
    hd = [o for c, o in zip(S, out) if c["gt"] == "head"]
    hm = [o for c, o in zip(S, out) if c["gt"] == "helmet"]
    r = {"head_acc": sum(o in ("bare_head", "cap_or_hat") for o in hd) / len(hd),
         "helmet_acc": sum(o == "hard_hat" for o in hm) / len(hm), "unclear": sum(o == "unclear" for o in out)}
    r["acc"] = (r["head_acc"] + r["helmet_acc"]) / 2
    res[pid] = r
    print(f"| {pid} | {r['head_acc']:.2f} | {r['helmet_acc']:.2f} | {r['acc']:.2f} | {r['unclear']} |")
Path(a.out).parent.mkdir(parents=True, exist_ok=True)
Path(a.out).write_text(json.dumps({"n_per_class": a.n, "prompts": res}, indent=2))
