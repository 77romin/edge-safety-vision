"""Open Images에서 '모자를 쓴 사람이 있고 안전모는 없는' 이미지를 골라, 미착용(head) 학습 데이터와 평가셋을 만든다.

E08(data/pseudo_label.py)은 모자 영상 6개, 모자 7~8종뿐이라 일반화하지 못했다.
같은 약한 라벨 방법을 서로 다른 착용자 수백 명 이상으로 넓힌다 (docs/experiments.md E10).

    fetch   박스 라벨 CSV를 받아 이미지를 고르고 내려받는다
    label   현재 모델로 머리 박스를 찾아 학습용 라벨을 만든다     Open Images test 분할 → 학습 추가분
    eval    사람이 그린 모자 박스마다 모델이 무엇이라 했는지 센다   Open Images validation 분할 (학습에 쓰지 않음)

이미지를 고르는 규칙 (사람이 그린 Open Images 박스만 본다):
    - 모자 박스(Hat, Sun hat, Cowboy hat, Fedora, Sombrero)가 있다. 그림이거나 여러 개를 묶은 박스는 뺀다
    - 그 모자가 사람 머리·얼굴 박스와 겹치거나, 모자 중심이 사람 박스 안에 있다 (걸어 둔 모자 제외)
    - 같은 이미지에 Helmet, Bicycle helmet, Football helmet 박스가 없다
학습 라벨 규칙 (label):
    - 모델이 찾은 박스가 모자 박스와 겹치면, 모델이 helmet이라 했든 head라 했든 head가 정답이다
    - 모자와 겹치지 않는 박스는 E08처럼 conf 0.5 이상만 본다. 그중 모델이 head라고 한 것은 head로 두고,
      helmet이라고 한 것이 있으면 그 이미지는 버린다 (라벨이 빠진 진짜 안전모일 수 있고, 박스만 지우면 배경으로 학습된다)
    - 머리를 못 찾은 모자가 하나라도 있는 이미지는 버린다 (그 머리가 라벨 없이 배경으로 들어가지 않게)
평가 규칙 (eval):
    - 운영 임계값(helmet 0.25, head 0.10)을 넘긴 박스 중 모자 박스와 겹치는 것을 찾고, 점수가 가장 높은 것의 클래스를 센다
    - 겹치는 박스가 없으면 '못 찾음'. 모자 박스는 사람이 그린 것이라 모델이 바뀌어도 기준이 같다

사용:
    python data/oi_hats.py fetch --work ~/datasets/oi_hats
    python data/oi_hats.py label --work ~/datasets/oi_hats --base ~/datasets/hardhat2 --dst ~/datasets/hardhat4 \
        --weights weights/best.pt --device mps
    python data/oi_hats.py eval  --work ~/datasets/oi_hats --weights weights/best.pt runs/y11n_hardhat4/weights/best.pt

Open Images: 라벨 CC BY 4.0, 이미지는 CC BY 2.0으로 표시돼 있다 (https://storage.googleapis.com/openimages/web/index.html).
이미지는 이 저장소에 넣지 않는다.
"""
import argparse
import csv
import json
import shutil
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

CSV_BASE = "https://storage.googleapis.com/openimages"
CSVS = {
    "classes": "v7/oidv7-class-descriptions-boxable.csv",
    "test": "v5/test-annotations-bbox.csv",
    "validation": "v5/validation-annotations-bbox.csv",
}
IMG_BASE = "https://open-images-dataset.s3.amazonaws.com"  # {split}/{image_id}.jpg (공식 downloader.py와 같은 버킷)

HAT = {"hat", "sun hat", "cowboy hat", "fedora", "sombrero"}
HELMET = {"helmet", "bicycle helmet", "football helmet"}
PERSON = {"person", "man", "woman", "boy", "girl"}
HEADFACE = {"human head", "human face"}
ROLE = {"test": "train", "validation": "eval"}  # Open Images 분할 → 이 실험에서의 쓰임


# ── 박스 계산 ────────────────────────────────────────────────────────────────
def area(a):
    return max(0.0, a[2] - a[0]) * max(0.0, a[3] - a[1])


def inter(a, b):
    return area([max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])])


def iou(a, b):
    i = inter(a, b)
    u = area(a) + area(b) - i
    return i / u if u > 0 else 0.0


def contained(a, b):
    """a가 b 안에 얼마나 들어가 있는가 (a 면적 대비 겹친 비율)."""
    return inter(a, b) / area(a) if area(a) > 0 else 0.0


def on_hat(hat, det):
    """모자 박스와 머리 박스가 같은 사람의 것인가.

    모자는 머리 위쪽에 얹히고 챙이 머리보다 넓을 수 있어 IoU만으로는 놓친다. 한쪽이 다른 쪽에 절반 이상 들어가도 같은 사람으로 본다.
    """
    return iou(hat, det) >= 0.2 or contained(hat, det) >= 0.5 or contained(det, hat) >= 0.5


def worn(hat, headface, persons):
    """걸어 두거나 손에 든 모자가 아니라 사람이 쓰고 있는 모자인가."""
    cx, cy = (hat[0] + hat[2]) / 2, (hat[1] + hat[3]) / 2
    return any(inter(hat, h) > 0 for h in headface) or any(p[0] <= cx <= p[2] and p[1] <= cy <= p[3] for p in persons)


# ── fetch ────────────────────────────────────────────────────────────────────
def download(url, path, quiet=False):
    """url → path. 이미 있으면 건너뛴다. 받다가 끊기면 반쪽 파일이 남지 않게 .part로 받은 뒤 이름을 바꾼다."""
    path = Path(path)
    if path.exists() and path.stat().st_size > 0:
        return True
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".part")
    try:
        if url.startswith("http"):
            import requests  # ultralytics와 함께 설치돼 있다. 인증서 묶음(certifi)을 같이 쓴다

            with requests.get(url, stream=True, timeout=60) as r:
                r.raise_for_status()
                with open(tmp, "wb") as f:
                    for chunk in r.iter_content(1 << 20):
                        f.write(chunk)
        else:  # file:// (검사용)
            with urllib.request.urlopen(url, timeout=60) as r, open(tmp, "wb") as f:
                shutil.copyfileobj(r, f)
        tmp.replace(path)
        return True
    except Exception as e:  # noqa: BLE001
        tmp.unlink(missing_ok=True)
        if not quiet:
            print(f"  받기 실패: {url} ({type(e).__name__}: {e})")
        return False


def read_classes(path):
    """MID → 표시 이름(소문자). 머리글 줄이 있든 없든 읽는다."""
    out = {}
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.reader(f):
            if len(row) >= 2 and row[0].startswith("/m/"):
                out[row[0]] = row[1].strip().lower()
    return out


def select(bbox_csv, names, min_hat):
    """박스 CSV 한 개 → {image_id: [모자 박스(0~1 좌표), ...]} 와 걸러진 수."""
    want = {mid: n for mid, n in names.items() if n in HAT | HELMET | PERSON | HEADFACE}
    per = {}
    with open(bbox_csv, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            n = want.get(r["LabelName"])
            if n is None:
                continue
            box = [float(r["XMin"]), float(r["YMin"]), float(r["XMax"]), float(r["YMax"])]
            d = per.setdefault(r["ImageID"], {"hat": [], "helmet": 0, "person": [], "headface": []})
            if n in HELMET:
                d["helmet"] += 1
            elif n in HAT:
                if r.get("IsDepiction") == "1" or r.get("IsGroupOf") == "1":
                    continue
                if min(box[2] - box[0], box[3] - box[1]) >= min_hat:
                    d["hat"].append(box)
            elif n in PERSON:
                d["person"].append(box)
            else:
                d["headface"].append(box)
    picked, stat = {}, {"모자 박스가 있는 이미지": 0, "안전모 박스가 있어 제외": 0, "쓰고 있는 모자가 없어 제외": 0}
    for iid, d in per.items():
        if not d["hat"]:
            continue
        stat["모자 박스가 있는 이미지"] += 1
        if d["helmet"]:
            stat["안전모 박스가 있어 제외"] += 1
            continue
        hats = [h for h in d["hat"] if worn(h, d["headface"], d["person"])]
        if not hats:
            stat["쓰고 있는 모자가 없어 제외"] += 1
            continue
        picked[iid] = hats
    return picked, stat


def cmd_fetch(a):
    work = Path(a.work).expanduser()
    meta = work / "meta"
    for key, rel in CSVS.items():
        print("받는 중:", rel)
        if not download(f"{a.csv_base}/{rel}", meta / Path(rel).name):
            sys.exit("라벨 파일을 받지 못했습니다. 네트워크를 확인한 뒤 다시 실행하세요 (이어서 받습니다).")
    names = read_classes(meta / Path(CSVS["classes"]).name)
    found = {g: sorted(n for n in names.values() if n in grp) for g, grp in
             (("모자", HAT), ("안전모", HELMET), ("사람", PERSON), ("머리·얼굴", HEADFACE))}
    print("클래스 확인:", found)
    if not found["모자"] or not found["안전모"]:
        sys.exit("클래스 이름 파일에서 모자·안전모 클래스를 찾지 못했습니다.")

    index, limits, report = {}, {"test": a.max_train, "validation": a.max_eval}, {"classes": found}
    for split in ("test", "validation"):
        picked, stat = select(meta / Path(CSVS[split]).name, names, a.min_hat)
        ids = sorted(picked)[:limits[split]]  # 이미지 ID는 해시라서 정렬 순서가 사실상 무작위다
        stat["고른 이미지"], stat["그중 내려받을 수"] = len(picked), len(ids)
        report[split] = stat
        print(f"{split} ({ROLE[split]}용): {stat}")
        jobs = [(f"{a.img_base}/{split}/{i}.jpg", work / "images" / split / f"{i}.jpg") for i in ids]
        if jobs and not download(*jobs[0]):
            sys.exit(f"이미지를 받지 못했습니다: {jobs[0][0]}")
        with ThreadPoolExecutor(a.threads) as ex:
            ok = list(ex.map(lambda j: download(*j, quiet=True), jobs))
        stat["받은 이미지"] = sum(ok)
        print(f"  받은 이미지 {sum(ok)}/{len(jobs)}")
        index.update({f"{split}/{i}": picked[i] for i, good in zip(ids, ok) if good})
    (work / "hats.json").write_text(json.dumps({"report": report, "hats": index}))
    print("저장:", work / "hats.json")
    if a.report:
        Path(a.report).parent.mkdir(parents=True, exist_ok=True)
        Path(a.report).write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")


# ── 모델 ─────────────────────────────────────────────────────────────────────
def predictor(weights, conf, device=None):
    """이미지(BGR) → [(이름, [x1, y1, x2, y2], 점수), ...] 를 돌려주는 함수. .onnx는 서비스용 탐지기, 그 밖은 ultralytics."""
    if str(weights).endswith(".onnx"):
        sys.path.insert(0, str(ROOT / "service"))
        from detector import Detector

        det = Detector(str(weights), conf={"head": conf, "helmet": conf})
        return det.detect
    from ultralytics import YOLO

    m = YOLO(str(weights))

    def run(img):
        r = m.predict(img, conf=conf, device=device, verbose=False)[0]
        return [(m.names[int(c)], b, s) for c, b, s in
                zip(r.boxes.cls.tolist(), r.boxes.xyxy.tolist(), r.boxes.conf.tolist())]
    return run


def load_index(work, split):
    """hats.json → [(image_id, 이미지 경로, [모자 박스(0~1)]), ...] (ID 순)."""
    hats = json.loads((work / "hats.json").read_text())["hats"]
    out = []
    for key in sorted(hats):
        sp, iid = key.split("/")
        if sp == split:
            out.append((iid, work / "images" / sp / f"{iid}.jpg", hats[key]))
    return out


def to_px(box, w, h):
    return [box[0] * w, box[1] * h, box[2] * w, box[3] * h]


def draw(img, hats, dets, colors):
    import cv2

    vis = img.copy()
    for h in hats:
        cv2.rectangle(vis, (int(h[0]), int(h[1])), (int(h[2]), int(h[3])), (0, 215, 255), 1)  # 사람이 그린 모자 박스
    for (name, b, s), col in zip(dets, colors):
        cv2.rectangle(vis, (int(b[0]), int(b[1])), (int(b[2]), int(b[3])), col, 2)
        cv2.putText(vis, f"{name} {s:.2f}", (int(b[0]), max(14, int(b[1]) - 5)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, col, 2)
    return vis


def sheets(images, out_dir, prefix, cols=5, rows=4, cell=320):
    """확인용 이미지를 한 장에 cols×rows개씩 붙인다."""
    import cv2
    import numpy as np

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    per = cols * rows
    for n in range(0, len(images), per):
        chunk = images[n:n + per]
        sheet = np.full((-(-len(chunk) // cols) * cell, cols * cell, 3), 30, np.uint8)
        for k, img in enumerate(chunk):
            s = cell / max(img.shape[:2])
            t = cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
            y, x = (k // cols) * cell, (k % cols) * cell
            sheet[y:y + t.shape[0], x:x + t.shape[1]] = t
        cv2.imwrite(str(out_dir / f"{prefix}_{n // per + 1:02d}.jpg"), sheet, [cv2.IMWRITE_JPEG_QUALITY, 85])


# ── label ────────────────────────────────────────────────────────────────────
def cmd_label(a):
    import cv2

    sys.path.insert(0, str(ROOT / "data"))
    from pseudo_label import merge_boxes  # E08과 같은 잡음 규칙

    work, base, dst = (Path(x).expanduser() for x in (a.work, a.base, a.dst))
    for sp in ("train", "val", "test"):
        for kind in ("images", "labels"):
            (dst / kind / sp).mkdir(parents=True, exist_ok=True)
            for f in (base / kind / sp).iterdir():
                if f.is_file() and f.suffix != ".cache" and not (dst / kind / sp / f.name).exists():
                    shutil.copy(f, dst / kind / sp / f.name)
    for old in list((dst / "images" / "train").glob("oi_*")) + list((dst / "labels" / "train").glob("oi_*")):
        old.unlink()  # 다시 돌릴 때 지난 결과가 섞이지 않게

    predict = predictor(a.weights, a.conf, a.device)
    st = {"후보 이미지": 0, "읽지 못함": 0, "머리를 못 찾은 모자가 있어 제외": 0, "모자와 무관한 helmet 판정이 있어 제외": 0,
          "학습에 추가한 이미지": 0, "head 박스": 0, "모자 쓴 머리": 0, "그중 모델이 helmet이라 했던 것": 0}
    previews = []
    for iid, path, hats in load_index(work, "test"):
        if st["학습에 추가한 이미지"] >= a.max_images:
            break
        st["후보 이미지"] += 1
        img = cv2.imread(str(path))
        if img is None:
            st["읽지 못함"] += 1
            continue
        h, w = img.shape[:2]
        hats_px = [to_px(b, w, h) for b in hats]
        # strong=0: 겹침·포함 정리만 한다. 모자 박스라는 근거가 있는 머리는 conf가 낮아도 남기기 위해서다
        dets = [d for d in merge_boxes(predict(img), strong=0.0) if min(d[1][2] - d[1][0], d[1][3] - d[1][1]) >= a.min_box]
        hit = [any(on_hat(hb, d[1]) for hb in hats_px) for d in dets]
        dets, hit = [d for d, k in zip(dets, hit) if k or d[2] >= 0.5], [k for d, k in zip(dets, hit) if k or d[2] >= 0.5]
        if not all(any(on_hat(hb, d[1]) for d in dets) for hb in hats_px):
            st["머리를 못 찾은 모자가 있어 제외"] += 1
            continue
        if any(d[0] == "helmet" and not k for d, k in zip(dets, hit)):
            st["모자와 무관한 helmet 판정이 있어 제외"] += 1
            continue
        lines = [f"1 {(b[0] + b[2]) / 2 / w:.6f} {(b[1] + b[3]) / 2 / h:.6f} {(b[2] - b[0]) / w:.6f} {(b[3] - b[1]) / h:.6f}"
                 for _, b, _ in dets]
        shutil.copy(path, dst / "images" / "train" / f"oi_{iid}.jpg")
        (dst / "labels" / "train" / f"oi_{iid}.txt").write_text("\n".join(lines))
        st["학습에 추가한 이미지"] += 1
        st["head 박스"] += len(dets)
        st["모자 쓴 머리"] += sum(hit)
        st["그중 모델이 helmet이라 했던 것"] += sum(d[0] == "helmet" and k for d, k in zip(dets, hit))
        if len(previews) < a.preview:  # 초록 = 모델이 helmet이라 했던 박스(head로 고침), 빨강 = 원래 head
            previews.append(draw(img, hats_px, dets, [(60, 200, 60) if d[0] == "helmet" else (40, 40, 230) for d in dets]))

    n_base = sum(1 for f in (dst / "images" / "train").iterdir() if not f.name.startswith("oi_"))
    st.update({"기존 학습 이미지": n_base, "base": base.name, "weights": str(a.weights), "conf": a.conf})
    (dst / "hardhat4.yaml").write_text(
        f"path: {dst}\ntrain: images/train\nval: images/val\ntest: images/test\nnames:\n  0: helmet\n  1: head\n")
    if a.sheets:
        sheets(previews, a.sheets, "label")
    if a.stats:
        Path(a.stats).parent.mkdir(parents=True, exist_ok=True)
        Path(a.stats).write_text(json.dumps(st, indent=2, ensure_ascii=False) + "\n")
    for k, v in st.items():
        print(f"  {k}: {v}")
    print("학습 yaml:", dst / "hardhat4.yaml")


# ── eval ─────────────────────────────────────────────────────────────────────
def cmd_eval(a):
    import cv2

    items = load_index(Path(a.work).expanduser(), "validation")
    rows, first = [], {}
    print("| 모델 | 모자 박스 | helmet (오인) | head (정답) | 못 찾음 | 찾은 것 중 오인 비율 |\n|---|---|---|---|---|---|")
    for wi, wpath in enumerate(a.weights):
        predict = predictor(wpath, min(a.helmet_conf, a.head_conf), a.device)
        c, n_img, previews = {"helmet": 0, "head": 0, "none": 0}, 0, []
        for iid, path, hats in items:
            img = cv2.imread(str(path))
            if img is None:
                continue
            n_img += 1
            h, w = img.shape[:2]
            dets = [d for d in predict(img) if d[2] >= (a.helmet_conf if d[0] == "helmet" else a.head_conf)]
            hats_px, res = [to_px(b, w, h) for b in hats], []
            for hb in hats_px:
                m = max((d for d in dets if on_hat(hb, d[1])), key=lambda d: d[2], default=None)
                res.append(m[0] if m else "none")
                c[res[-1]] += 1
            if wi == 0:
                first[iid] = res
            changed = wi > 0 and res != first.get(iid)
            if a.sheets and len(previews) < a.preview and (wi == 0 or changed):
                previews.append(draw(img, hats_px, dets, [(60, 200, 60) if d[0] == "helmet" else (40, 40, 230) for d in dets]))
        found = c["helmet"] + c["head"]
        row = {"weights": str(wpath), "images": n_img, "hats": sum(c.values()), **c,
               "helmet_ratio_of_found": round(c["helmet"] / found, 4) if found else None,
               "helmet_conf": a.helmet_conf, "head_conf": a.head_conf}
        rows.append(row)
        print(f"| {wpath} | {row['hats']} | {c['helmet']} | {c['head']} | {c['none']} | {row['helmet_ratio_of_found']} |")
        if a.sheets:  # 첫 모델은 앞에서부터, 그다음 모델은 첫 모델과 판정이 달라진 이미지만
            sheets(previews, a.sheets, f"eval_{wi}_{Path(wpath).parts[-3] if 'runs' in str(wpath) else Path(wpath).stem}")
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n")
    print("저장:", a.out)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch")
    f.add_argument("--work", required=True, help="받은 파일을 둘 폴더")
    f.add_argument("--max-train", type=int, default=3000, help="학습 후보로 받을 이미지 수 (test 분할)")
    f.add_argument("--max-eval", type=int, default=600, help="평가용으로 받을 이미지 수 (validation 분할)")
    f.add_argument("--min-hat", type=float, default=0.04, help="이보다 작은 모자 박스(이미지 대비 비율)는 세지 않는다")
    f.add_argument("--threads", type=int, default=16)
    f.add_argument("--csv-base", default=CSV_BASE)
    f.add_argument("--img-base", default=IMG_BASE)
    f.add_argument("--report", help="고른 수·걸러진 수를 저장할 JSON")
    f.set_defaults(fn=cmd_fetch)

    lb = sub.add_parser("label")
    lb.add_argument("--work", required=True)
    lb.add_argument("--base", required=True, help="기존 학습 데이터 (그대로 복사한다)")
    lb.add_argument("--dst", required=True)
    lb.add_argument("--weights", required=True)
    lb.add_argument("--device", default=None)
    lb.add_argument("--conf", type=float, default=0.15)
    lb.add_argument("--min-box", type=int, default=12, help="이보다 작은 박스(px)는 버린다")
    lb.add_argument("--max-images", type=int, default=1500, help="학습에 추가할 이미지 수의 상한")
    lb.add_argument("--preview", type=int, default=120, help="확인용 이미지에 담을 장수")
    lb.add_argument("--sheets", help="확인용 이미지 모음을 둘 폴더")
    lb.add_argument("--stats", help="집계를 저장할 JSON")
    lb.set_defaults(fn=cmd_label)

    ev = sub.add_parser("eval")
    ev.add_argument("--work", required=True)
    ev.add_argument("--weights", nargs="+", required=True)
    ev.add_argument("--device", default=None)
    ev.add_argument("--helmet-conf", type=float, default=0.25)
    ev.add_argument("--head-conf", type=float, default=0.10)
    ev.add_argument("--preview", type=int, default=60)
    ev.add_argument("--sheets", help="확인용 이미지 모음을 둘 폴더")
    ev.add_argument("--out", default="docs/eval/v4/oi_hats_eval.json")
    ev.set_defaults(fn=cmd_eval)

    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
