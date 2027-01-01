"""CV 탐지를 VLM에 다시 물어보고, CV 단독 대비 무엇이 달라지는지 측정한다.

사용:
    python vlm/verify.py --cases /content/cases --out docs/vlm
    python vlm/verify.py --cases /content/cases --out /tmp/x --mock 0.9   # 서버 없이 로직 점검

VLM 서버는 OpenAI 호환 API (vLLM). 크롭 1장을 보내 JSON 한 줄을 받는다.

알람 규칙:
    CV 단독   head 탐지 전부가 알람
    CV+VLM    head 탐지 중 VLM이 '안전모 아님'이라고 한 것
              + helmet 재확인 후보 중 VLM이 '안전모 아님'이라고 한 것 (--helmet-review 조건)
    VLM이 unclear라고 하면 CV 판정을 그대로 따른다.

출력: answers.jsonl (케이스별 VLM 응답·지연), vlm_eval.json (지표), 콘솔 표
"""
import argparse
import base64
import json
import random
import re
import statistics
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

PROMPTS = {
    # v1: JSON 선택지 형식. 3B 모델이 첫 선택지(hard_hat)를 그대로 베끼는 문제가 확인됨 (E07)
    "json_enum": (
        "Look at the person at the center of this image. Is this person wearing a hard hat "
        "(a rigid plastic safety helmet)? A baseball cap, cloth hat, turban, hood, or bare head is NOT a hard hat. "
        'Answer with JSON only: {"headwear": "hard_hat" | "cap_or_hat" | "bare_head" | "unclear", "reason": "<max 12 words>"}'),
    "yesno": (
        "Is the person at the center of this image wearing a hard hat (a rigid safety helmet)? "
        "A cap, a cloth hat or a bare head does not count. Answer with one word: yes or no."),
    "oneword": (
        "What is on the head of the person at the center of this image? "
        "Answer with exactly one word from this list: hair, cap, helmet, other."),
    "open": "What is on this person's head? Answer in one short sentence.",
}
NOT_HELMET = {"cap_or_hat", "bare_head"}


def parse_any(pid, text):
    """프롬프트별 응답을 공통 라벨(hard_hat / cap_or_hat / bare_head / unclear)로 바꾼다."""
    if pid == "json_enum":
        return parse(text)
    t = text.strip().lower()
    if pid == "yesno":
        return ("hard_hat" if t.startswith("yes") else "bare_head" if t.startswith("no") else "unclear"), text[:120]
    if pid == "oneword":
        w = re.sub(r"[^a-z]", "", t.split()[0]) if t.split() else ""
        return {"helmet": "hard_hat", "cap": "cap_or_hat", "hair": "bare_head"}.get(w, "unclear"), text[:120]
    if "hard hat" in t or "helmet" in t or "hardhat" in t:
        return "hard_hat", text[:120]
    if re.search(r"\b(cap|hat|beanie|turban|hood|scarf)\b", t):
        return "cap_or_hat", text[:120]
    return "bare_head", text[:120]


def ask(url, model, img_path, prompt, timeout=120):
    b64 = base64.b64encode(Path(img_path).read_bytes()).decode()
    body = {"model": model, "temperature": 0, "max_tokens": 60, "messages": [{"role": "user", "content": [
        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
        {"type": "text", "text": prompt}]}]}
    req = urllib.request.Request(f"{url}/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        text = json.loads(r.read())["choices"][0]["message"]["content"]
    return text, (time.perf_counter() - t0) * 1000


def parse(text):
    m = re.search(r"\{.*\}", text, re.S)
    try:
        d = json.loads(m.group(0))
        hw = str(d.get("headwear", "unclear")).strip().lower()
        return (hw if hw in {"hard_hat", "cap_or_hat", "bare_head", "unclear"} else "unclear"), str(d.get("reason", ""))[:120]
    except Exception:
        return "unclear", f"(parse fail) {text[:80]}"


def mock_answer(case, acc, rng):
    truth = "hard_hat" if case["gt"] == "helmet" else "bare_head" if case["gt"] == "head" else "unclear"
    if rng.random() > acc:
        truth = rng.choice(["hard_hat", "bare_head"])
    return json.dumps({"headwear": truth, "reason": "mock"}), 0.0


def score(cases, gt_head_total, alert_fn):
    """alert_fn(case) -> 이 탐지를 알람으로 올리는가. 같은 정답 머리는 한 번만 센다."""
    hit, fp, alerts = set(), 0, 0
    for c in cases:
        if not alert_fn(c):
            continue
        alerts += 1
        if c["gt"] == "head":
            hit.add(c["gt_key"])
        else:
            fp += 1
    tp = len(hit)
    return {"alerts": alerts, "tp": tp, "fp": fp, "fn": gt_head_total - tp,
            "recall": round(tp / gt_head_total, 4) if gt_head_total else 0,
            "precision": round(tp / (tp + fp), 4) if tp + fp else 0}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--url", default="http://localhost:8000/v1")
    ap.add_argument("--model", default="Qwen/Qwen2.5-VL-3B-Instruct")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--helmet-review", type=float, default=0.80, help="CV+VLM 규칙에서 재확인할 helmet conf 상한")
    ap.add_argument("--prompt-id", default="json_enum", choices=list(PROMPTS))
    ap.add_argument("--mock", type=float, default=None, help="VLM 대신 정답을 이 확률로 맞히는 가짜 응답 (로직 점검용)")
    a = ap.parse_args()

    cdir, out = Path(a.cases), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    meta = json.loads((cdir / "meta.json").read_text())
    cases = [json.loads(ln) for ln in (cdir / "cases.jsonl").read_text().split("\n") if ln.strip()]
    if a.limit:
        cases = cases[:a.limit]
    rng = random.Random(0)

    def work(c):
        try:
            text, ms = mock_answer(c, a.mock, rng) if a.mock is not None else ask(a.url, a.model, cdir / "crops" / c["crop"], PROMPTS[a.prompt_id])
        except Exception as e:  # 서버 오류는 unclear로 두고 계속
            text, ms = json.dumps({"headwear": "unclear", "reason": f"error {type(e).__name__}"}), 0.0
        hw, why = parse(text) if a.mock is not None else parse_any(a.prompt_id, text)
        return {**c, "vlm": hw, "reason": why, "vlm_ms": round(ms, 1)}

    t0 = time.time()
    with ThreadPoolExecutor(a.workers) as ex:
        res = list(ex.map(work, cases))
    wall = time.time() - t0
    with open(out / "answers.jsonl", "w") as f:
        for r in res:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    total = meta["gt_head_total"]
    cv_only = score(res, total, lambda c: c["kind"] == "head")
    filt = score(res, total, lambda c: c["kind"] == "head" and c["vlm"] != "hard_hat")
    full = score(res, total, lambda c: (c["kind"] == "head" and c["vlm"] != "hard_hat") or
                 (c["kind"] == "helmet" and c["conf"] < a.helmet_review and c["vlm"] in NOT_HELMET))

    # VLM 자체의 정확도 (정답이 head/helmet인 케이스, unclear 제외)
    judged = [r for r in res if r["gt"] in ("head", "helmet") and r["vlm"] != "unclear"]
    ok = sum((r["vlm"] == "hard_hat") == (r["gt"] == "helmet") for r in judged)
    lat = sorted(r["vlm_ms"] for r in res if r["vlm_ms"] > 0)
    helmet_cases = [r for r in res if r["kind"] == "helmet" and r["conf"] < a.helmet_review]
    summary = {
        "model": a.model if a.mock is None else f"mock({a.mock})", "prompt_id": a.prompt_id, "cases": len(res), "gt_head_total": total,
        "cv_only": cv_only, "cv_vlm_filter_only": filt, "cv_vlm": full,
        "vlm_accuracy": round(ok / len(judged), 4) if judged else None,
        "vlm_unclear": sum(r["vlm"] == "unclear" for r in res),
        "helmet_reviewed": len(helmet_cases),
        "helmet_actually_head": sum(r["gt"] == "head" for r in helmet_cases),
        "helmet_flipped_correct": sum(r["gt"] == "head" and r["vlm"] in NOT_HELMET for r in helmet_cases),
        "helmet_flipped_wrong": sum(r["gt"] != "head" and r["vlm"] in NOT_HELMET for r in helmet_cases),
        "vlm_ms_p50": round(statistics.median(lat), 1) if lat else None,
        "vlm_ms_p95": round(lat[int(len(lat) * 0.95)], 1) if lat else None,
        "throughput_per_s": round(len(res) / wall, 1) if wall else None,
    }
    summary["cv_vlm"]["vlm_ms"] = summary["vlm_ms_p50"]
    (out / "vlm_eval.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False))

    print("\n| 방식 | 알람 | 맞음(TP) | 헛알람(FP) | 놓침(FN) | Precision | Recall |")
    print("|---|---|---|---|---|---|---|")
    for name, s in (("CV 단독", cv_only), ("CV + VLM 필터", filt), ("CV + VLM 필터 + 착용 재확인", full)):
        print(f"| {name} | {s['alerts']} | {s['tp']} | {s['fp']} | {s['fn']} | {s['precision']:.3f} | {s['recall']:.3f} |")
    print(f"\nVLM 판정 정확도 {summary['vlm_accuracy']} · unclear {summary['vlm_unclear']}건 · "
          f"지연 p50 {summary['vlm_ms_p50']} ms · 처리량 {summary['throughput_per_s']}/s")
    print(f"착용 재확인 {summary['helmet_reviewed']}건 중 실제 미착용 {summary['helmet_actually_head']}건 → "
          f"찾아냄 {summary['helmet_flipped_correct']}건, 잘못 뒤집음 {summary['helmet_flipped_wrong']}건")


if __name__ == "__main__":
    main()
