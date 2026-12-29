"""Kaggle 'Hard Hat Detection'(Pascal VOC) -> YOLO 형식 변환 + train/val/test 분할.

사용:
    python data/voc2yolo.py --src /content/hardhat --dst /content/datasets/hardhat

src 구조: src/images/*.png, src/annotations/*.xml
클래스: helmet(안전모 착용 머리), head(미착용 머리), person (--drop person 으로 제외 가능)
"""
import argparse
import random
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

ALL_CLASSES = ["helmet", "head", "person"]
CLASSES = list(ALL_CLASSES)


def convert(xml_path: Path) -> list[str]:
    root = ET.parse(xml_path).getroot()
    w = float(root.find("size/width").text)
    h = float(root.find("size/height").text)
    lines = []
    for obj in root.iter("object"):
        name = obj.find("name").text.strip().lower()
        if name not in CLASSES:
            continue
        b = obj.find("bndbox")
        x1, y1, x2, y2 = (float(b.find(k).text) for k in ("xmin", "ymin", "xmax", "ymax"))
        x1, x2 = max(0, x1), min(w, x2)
        y1, y2 = max(0, y1), min(h, y2)
        if x2 <= x1 or y2 <= y1:
            continue
        cx, cy = (x1 + x2) / 2 / w, (y1 + y2) / 2 / h
        bw, bh = (x2 - x1) / w, (y2 - y1) / h
        lines.append(f"{CLASSES.index(name)} {cx:.6f} {cy:.6f} {bw:.6f} {bh:.6f}")
    return lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--dst", required=True)
    ap.add_argument("--split", default="0.8,0.1,0.1")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--drop", nargs="*", default=[], help="제외할 클래스 (예: --drop person)")
    a = ap.parse_args()
    for d in a.drop:
        CLASSES.remove(d)

    src, dst = Path(a.src), Path(a.dst)
    xmls = sorted((src / "annotations").glob("*.xml"))
    random.Random(a.seed).shuffle(xmls)
    r = [float(x) for x in a.split.split(",")]
    n = len(xmls)
    cut1, cut2 = int(n * r[0]), int(n * (r[0] + r[1]))
    parts = {"train": xmls[:cut1], "val": xmls[cut1:cut2], "test": xmls[cut2:]}

    counts = {c: 0 for c in CLASSES}
    for split, files in parts.items():
        (dst / "images" / split).mkdir(parents=True, exist_ok=True)
        (dst / "labels" / split).mkdir(parents=True, exist_ok=True)
        for x in files:
            imgs = list((src / "images").glob(x.stem + ".*"))
            if not imgs:
                continue
            lines = convert(x)
            for ln in lines:
                counts[CLASSES[int(ln.split()[0])]] += 1
            shutil.copy(imgs[0], dst / "images" / split / imgs[0].name)
            (dst / "labels" / split / f"{x.stem}.txt").write_text("\n".join(lines))
        print(f"{split}: {len(files)} images")

    yaml = dst / "hardhat.yaml"
    yaml.write_text(
        f"path: {dst.resolve()}\ntrain: images/train\nval: images/val\ntest: images/test\n"
        f"names:\n" + "".join(f"  {i}: {c}\n" for i, c in enumerate(CLASSES))
    )
    print("boxes per class:", counts)
    print("dataset yaml:", yaml)


if __name__ == "__main__":
    main()
