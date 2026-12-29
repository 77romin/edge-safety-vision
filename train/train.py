"""YOLO11n 파인튜닝.

사용:
    python train/train.py --data /content/datasets/hardhat/hardhat.yaml --epochs 80 \
        --project /content/drive/MyDrive/edge-safety-vision/runs
"""
import argparse

from ultralytics import YOLO


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--model", default="yolo11n.pt")
    ap.add_argument("--epochs", type=int, default=80)
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--batch", type=int, default=32)
    ap.add_argument("--project", default="runs")
    ap.add_argument("--name", default="y11n_hardhat")
    ap.add_argument("--device", default=None, help="mps / cpu / 0 (미지정 시 자동)")
    ap.add_argument("--resume", action="store_true", help="세션이 끊겼을 때 last.pt에서 이어서 학습")
    a = ap.parse_args()

    if a.resume:
        YOLO(f"{a.project}/{a.name}/weights/last.pt").train(resume=True)
        return

    YOLO(a.model).train(
        data=a.data,
        epochs=a.epochs,
        imgsz=a.imgsz,
        batch=a.batch,
        project=a.project,
        name=a.name,
        patience=20,
        seed=42,
        save_period=5,  # Colab 세션 끊김 대비
        plots=True,
        device=a.device,
    )


if __name__ == "__main__":
    main()
