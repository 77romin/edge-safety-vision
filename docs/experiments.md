# 실험 기록

각 실험은 한 블록씩. 숫자는 측정한 그대로, 해석은 한두 줄.

## E01 · YOLO11n 베이스라인, 2클래스 (Day 1)

- 날짜: 2026-12-29
- 환경: Mac mini, Apple M6 (MPS), Python 3.12.16, torch 2.16.0, ultralytics 8.4.265
- 데이터: Kaggle andrewmvd/hard-hat-detection 5,000장, 분할 4000/500/500 (seed 42)
- 클래스 결정: `person` 제외 → helmet / head 2클래스
  - 근거: 박스 수 helmet 18,966 · head 5,785 · person 751. 1 epoch 시험에서 person은 검증 이미지 14장, mAP50 0
  - 문제 정의상 착용/미착용 구분이면 충분하고, 사람 전체 맥락은 VLM 단계에서 다룬다
- 설정: yolo11n.pt 사전학습, imgsz 640, epochs 80, batch 16, optimizer auto(AdamW)
- 학습 시간: 2.0시간 (epoch당 약 1분 30초)
- 결과 (검증셋, best.pt):

| Class | P | R | mAP50 | mAP50-95 |
|---|---|---|---|---|
| all | 0.927 | 0.922 | 0.952 | 0.632 |
| helmet | 0.938 | 0.920 | 0.956 | 0.628 |
| head (미착용) | 0.917 | 0.923 | 0.947 | 0.635 |

- 속도 (MPS, 검증 시 측정): 전처리 0.1 ms, 추론 0.5 ms, 후처리 3.8 ms / 이미지
- 관찰:
  - 77~80 epoch에서 mAP50 0.952~0.953으로 수렴. 더 돌려도 이득이 작다
  - head recall 0.923 → 미착용자 약 8%를 놓친다. 안전 관점에서 가장 중요한 숫자
  - 지연은 추론보다 후처리(NMS)가 7배 이상 크다. 최적화는 모델만이 아니라 end-to-end로 봐야 한다
  - 위 수치는 검증셋 기준(best.pt 선택에 사용). 최종 보고는 테스트셋으로 한다 (E02)
- 다음: 테스트셋 평가와 FP/FN 추출, conf 임계값을 낮췄을 때 head recall 변화 확인

## E02 · 테스트셋 평가와 FP/FN (Day 2)

- FP 총계 / FN 총계:
- 눈에 띄는 오류 유형:

## E03 · ONNX / TensorRT (Day 2~3)

| Format | mAP50 | p50 / p95 (ms) | FPS | Size |
|---|---|---|---|---|
