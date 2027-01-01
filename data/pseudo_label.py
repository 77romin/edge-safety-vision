"""'안전모가 한 번도 나오지 않는 영상'에서 미착용(head) 학습 데이터를 자동으로 만든다.

아이디어 (영상 단위 약한 라벨):
    사람이 영상을 보고 "이 영상에는 안전모가 없다"만 확인한다.
    그러면 현재 모델이 찾은 머리 박스는 helmet이라고 했든 head라고 했든 전부 head가 정답이다.
    모델이 모자를 helmet으로 잘못 본 바로 그 박스가 '정답은 head'인 학습 샘플이 된다.

사용:
    python data/pseudo_label.py --videos caps_videos --weights weights/best.pt --device mps \
        --base ~/datasets/hardhat2 --dst ~/datasets/hardhat3

출력 (--dst):
    기존 데이터(--base) 전체 + images/train/pl_*.jpg, labels/train/pl_*.txt
    hardhat3.yaml
    pseudo_preview/*.jpg   박스를 그린 확인용 이미지 (초록 테두리 = 모델이 원래 helmet이라고 했던 박스)
주의: 모델이 놓친 머리는 라벨 없이 배경으로 들어간다. 확인용 이미지를 보고 심한 프레임은 지운다.
"""
import argparse
import shutil
from pathlib import Path

import cv2
from ultralytics import YOLO

VID = {".mp4", ".mov", ".m4v", ".avi", ".mkv"}


def iou(a, b):
    x1, y1, x2, y2 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    inter = max(0, x2 - x1) * max(0, y2 - y1)
    u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / u if u > 0 else 0.0


def contained(a, b):
    """a가 b 안에 얼마나 들어가 있는가 (a 면적 대비 겹친 비율)."""
    x1, y1, x2, y2 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    inter = max(0, x2 - x1) * max(0, y2 - y1)
    area = (a[2] - a[0]) * (a[3] - a[1])
    return inter / area if area > 0 else 0.0


def merge_boxes(dets, thr=0.5, strong=0.5):
    """자동 라벨의 잡음을 줄이는 규칙.

    1) helmet·head가 같은 머리에 겹쳐 나오면 conf 높은 쪽 하나만 남긴다
    2) 프레임에서 conf가 가장 높은 박스는 항상 남기고, 나머지는 conf >= strong일 때만 남긴다
       (바퀴의 빛 반사, 기계 버튼 같은 낮은 conf 오탐을 머리로 라벨링하지 않기 위해)
    3) 한 박스가 다른 박스 안에 70% 이상 들어가면 큰 쪽만 남긴다 (얼굴 안의 귀 같은 부분 탐지 제거)
    """
    keep = []
    for i, d in enumerate(sorted(dets, key=lambda x: -x[2])):
        if any(iou(d[1], k[1]) >= thr or contained(d[1], k[1]) >= 0.7 for k in keep):
            continue
        inner = [k for k in keep if contained(k[1], d[1]) >= 0.7]
        if inner:  # 더 큰 박스가 작은 박스를 감싸면 큰 쪽(머리 전체)을 남긴다
            keep = [k for k in keep if k not in inner]
        elif i > 0 and d[2] < strong:
            continue
        keep.append(d)
    return keep


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--videos", required=True, help="안전모가 없는 영상들이 든 폴더")
    ap.add_argument("--weights", required=True)
    ap.add_argument("--base", required=True)
    ap.add_argument("--dst", required=True)
    ap.add_argument("--device", default=None)
    ap.add_argument("--every", type=float, default=0.5, help="몇 초마다 한 프레임을 뽑을지")
    ap.add_argument("--conf", type=float, default=0.15)
    ap.add_argument("--width", type=int, default=1280, help="저장할 프레임 폭")
    ap.add_argument("--holdout", default="", help="학습에 넣지 않을 영상 (파일명 일부, 쉼표로 구분). 전후 비교용으로 남긴다")
    ap.add_argument("--min-box", type=int, default=12, help="이보다 작은 박스(px)는 버린다")
    a = ap.parse_args()

    base, dst = Path(a.base).expanduser(), Path(a.dst).expanduser()
    for sp in ("train", "val", "test"):
        for kind in ("images", "labels"):
            (dst / kind / sp).mkdir(parents=True, exist_ok=True)
            for f in (base / kind / sp).iterdir():
                if f.is_file() and f.suffix != ".cache":
                    shutil.copy(f, dst / kind / sp / f.name)
    prev = dst / "pseudo_preview"
    prev.mkdir(exist_ok=True)

    model = YOLO(a.weights)
    names = model.names
    total_f = total_b = total_flip = 0
    hold = [h for h in a.holdout.split(",") if h]
    for v in sorted(p for p in Path(a.videos).expanduser().iterdir() if p.suffix.lower() in VID):
        if any(h in v.name for h in hold):
            print(f"{v.name}: 학습 제외 (비교용)")
            continue
        cap = cv2.VideoCapture(str(v))
        fps = cap.get(cv2.CAP_PROP_FPS) or 30
        step, i, nf, nb, nflip = max(1, int(fps * a.every)), 0, 0, 0, 0
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if i % step == 0:
                k = min(1.0, a.width / frame.shape[1])
                if k < 1:
                    frame = cv2.resize(frame, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
                h, w = frame.shape[:2]
                r = model.predict(frame, conf=a.conf, device=a.device, verbose=False)[0]
                dets = merge_boxes([(names[int(c)], b, s) for c, b, s in
                                    zip(r.boxes.cls.tolist(), r.boxes.xyxy.tolist(), r.boxes.conf.tolist())])
                dets = [d for d in dets if min(d[1][2] - d[1][0], d[1][3] - d[1][1]) >= a.min_box]
                if dets:
                    stem = f"pl_{v.stem}_{i:06d}"
                    cv2.imwrite(str(dst / "images" / "train" / f"{stem}.jpg"), frame, [cv2.IMWRITE_JPEG_QUALITY, 92])
                    lines, vis = [], frame.copy()
                    for cls, b, s in dets:
                        cx, cy = (b[0] + b[2]) / 2 / w, (b[1] + b[3]) / 2 / h
                        lines.append(f"1 {cx:.6f} {cy:.6f} {(b[2] - b[0]) / w:.6f} {(b[3] - b[1]) / h:.6f}")
                        flipped = cls == "helmet"
                        nflip += flipped
                        cv2.rectangle(vis, (int(b[0]), int(b[1])), (int(b[2]), int(b[3])),
                                      (60, 200, 60) if flipped else (40, 40, 230), 2)
                        cv2.putText(vis, f"{cls} {s:.2f}", (int(b[0]), max(14, int(b[1]) - 5)),
                                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
                    (dst / "labels" / "train" / f"{stem}.txt").write_text("\n".join(lines))
                    cv2.imwrite(str(prev / f"{stem}.jpg"), vis)
                    nf += 1
                    nb += len(dets)
            i += 1
        cap.release()
        print(f"{v.name}: 프레임 {nf}장, 박스 {nb}개 (그중 모델이 helmet이라고 했던 것 {nflip}개)")
        total_f, total_b, total_flip = total_f + nf, total_b + nb, total_flip + nflip

    (dst / "hardhat3.yaml").write_text(
        f"path: {dst}\ntrain: images/train\nval: images/val\ntest: images/test\nnames:\n  0: helmet\n  1: head\n")
    print(f"합계: 프레임 {total_f}장, head 박스 {total_b}개, 그중 helmet → head로 고친 것 {total_flip}개")
    print("확인용 이미지:", prev)
    print("학습 yaml:", dst / "hardhat3.yaml")


if __name__ == "__main__":
    main()
