"""모자(cap/hat) 데이터셋을 기존 안전모 데이터셋에 합친다. 모자 쓴 머리는 '미착용(head)'으로 넣는다.

입력: Roboflow에서 YOLO 형식으로 받은 폴더 (data.yaml + train/valid/test 아래 images, labels)
출력 (--dst):
    images/{train,val,test}, labels/{train,val,test}   기존 데이터 + 모자 데이터(train, val만 합침)
    hardhat3.yaml      학습용. test는 기존 테스트셋 그대로 (기존 성능이 떨어지지 않았는지 확인)
    caps_test.yaml     모자 데이터의 test만 (모자를 미착용으로 잡는지 확인). 학습에 쓰지 않는다

사용:
    python data/merge_caps.py --base ~/datasets/hardhat2 --caps ~/datasets/cap_hat --dst ~/datasets/hardhat3

클래스 대응: helmet -> helmet, head/hat/cap(오타 포함) -> head, 그 밖은 버린다.
Roboflow 분할이 train뿐이면 seed 42로 70/15/15로 나눈다.
"""
import argparse
import random
import shutil
from collections import Counter
from pathlib import Path

import yaml

OURS = ["helmet", "head"]
IMG = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def target(name):
    n = name.strip().lower()
    if "helmet" in n or "hardhat" in n or "hard hat" in n:
        return 0
    if n in {"head", "hat", "cap", "cpa", "caps", "hats"} or "cap" in n or "hat" in n:
        return 1
    return None


def convert(label_path, names):
    out, cnt = [], Counter()
    if not label_path.exists():
        return out, cnt
    for ln in label_path.read_text().split("\n"):
        v = ln.split()
        if len(v) < 5:
            continue
        src = names[int(v[0])]
        t = target(src)
        if t is None:
            continue
        nums = list(map(float, v[1:]))
        if len(nums) > 4:  # 폴리곤이면 감싸는 박스로
            xs, ys = nums[0::2], nums[1::2]
            cx, cy, w, h = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, max(xs) - min(xs), max(ys) - min(ys)
        else:
            cx, cy, w, h = nums
        out.append(f"{t} {cx:.6f} {cy:.6f} {w:.6f} {h:.6f}")
        cnt[f"{src}->{OURS[t]}"] += 1
    return out, cnt


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--caps", required=True)
    ap.add_argument("--dst", required=True)
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    base, caps, dst = (Path(x).expanduser() for x in (a.base, a.caps, a.dst))

    names = yaml.safe_load((caps / "data.yaml").read_text())["names"]
    names = [names[k] for k in sorted(names)] if isinstance(names, dict) else names
    print("모자 데이터 클래스:", names, "->", [OURS[target(n)] if target(n) is not None else "버림" for n in names])

    # 1) 기존 데이터 복사
    for sp in ("train", "val", "test"):
        for kind in ("images", "labels"):
            (dst / kind / sp).mkdir(parents=True, exist_ok=True)
            for f in (base / kind / sp).iterdir():
                if f.is_file() and f.suffix != ".cache":
                    shutil.copy(f, dst / kind / sp / f.name)

    # 2) 모자 데이터 분할
    found = {}
    for sp, alias in (("train", ["train"]), ("val", ["valid", "val"]), ("test", ["test"])):
        for al in alias:
            d = caps / al / "images"
            if d.exists():
                found[sp] = sorted(p for p in d.iterdir() if p.suffix.lower() in IMG)
    if set(found) == {"train"} or not found.get("test") or not found.get("val"):
        allimgs = sorted(p for ps in found.values() for p in ps)
        random.Random(a.seed).shuffle(allimgs)
        n = len(allimgs)
        found = {"train": allimgs[:int(n * 0.7)], "val": allimgs[int(n * 0.7):int(n * 0.85)], "test": allimgs[int(n * 0.85):]}
        print("모자 데이터에 분할이 없어 70/15/15로 나눔")

    (dst / "caps_test" / "images").mkdir(parents=True, exist_ok=True)
    (dst / "caps_test" / "labels").mkdir(parents=True, exist_ok=True)
    total = Counter()
    for sp, imgs in found.items():
        kept = 0
        for img in imgs:
            lines, cnt = convert(img.parent.parent / "labels" / f"{img.stem}.txt", names)
            if not lines:
                continue
            total.update({f"{sp}:{k}": v for k, v in cnt.items()})
            name = f"caps_{img.name}"
            if sp == "test":
                shutil.copy(img, dst / "caps_test" / "images" / name)
                (dst / "caps_test" / "labels" / f"caps_{img.stem}.txt").write_text("\n".join(lines))
            else:
                shutil.copy(img, dst / "images" / sp / name)
                (dst / "labels" / sp / f"caps_{img.stem}.txt").write_text("\n".join(lines))
            kept += 1
        print(f"모자 {sp}: {kept}장")
    for k in sorted(total):
        print("  ", k, total[k])

    names_yaml = "names:\n" + "".join(f"  {i}: {c}\n" for i, c in enumerate(OURS))
    (dst / "hardhat3.yaml").write_text(f"path: {dst}\ntrain: images/train\nval: images/val\ntest: images/test\n{names_yaml}")
    (dst / "caps_test.yaml").write_text(
        f"path: {dst}\ntrain: images/train\nval: caps_test/images\ntest: caps_test/images\n{names_yaml}")
    print("완료:", dst / "hardhat3.yaml", dst / "caps_test.yaml")


if __name__ == "__main__":
    main()
