# 실험 기록

각 실험은 한 블록씩. 숫자는 측정한 그대로, 해석은 한두 줄.

## E01 · YOLO11n 베이스라인 (Day 1)

- 날짜: 2026-12-29
- 환경: Colab T4 / ultralytics 버전:
- 데이터: Kaggle Hard Hat Detection, 분할 80/10/10 (seed 42), 클래스 helmet / head / person
- 설정: imgsz 640, epochs 80, batch 32, patience 20
- 결과: mAP50 = , mAP50-95 = , head(미착용) recall =
- 학습 시간:
- 관찰:
- 다음:

## E02 · 테스트셋 평가와 FP/FN (Day 2)

- FP 총계 / FN 총계:
- 눈에 띄는 오류 유형:

## E03 · ONNX / TensorRT (Day 2~3)

| Format | mAP50 | p50 / p95 (ms) | FPS | Size |
|---|---|---|---|---|
