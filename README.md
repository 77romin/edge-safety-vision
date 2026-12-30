# edge-safety-vision

산업현장 CCTV의 위험 신호를 실시간으로 걸러내고, 그중 **진짜 위험한 상황만 맥락과 함께** 관리자에게 알리는 시스템.

엣지에서 돌아가는 경량 CV 모델이 모든 프레임을 빠르게 검사하고, 이벤트가 생긴 프레임만 VLM이 "어디서, 왜 위험한지" 해석해 위험도를 나눈다. 목표는 관제자 한 명이 더 많은 카메라를 보면서도 진짜 위험은 놓치지 않게 하는 것이다.

> 진행 중 (2026-12-29 ~ 2027-01-10). 결과 수치는 측정 후 채운다.

## 왜 만드는가

- **현장 사고는 줄지 않고 있다.** 2025년 재해조사 대상 사고사망자는 605명으로 전년보다 늘었고, 그중 건설업이 286명으로 절반에 가깝다. 사망 원인 1위는 추락이다. (고용노동부, 2026-03 발표)
- **CCTV는 있어도 사람이 다 보지 못한다.** 관제 인력 1인당 적정 모니터링 수는 50대로 제시되지만, 실제로는 한 명이 수백 대를 맡는 사례가 있다. (스마트시티 우수기술 자료)
- **단일 규칙 알람은 신뢰를 잃는다 (가설).** "안전모 없음"만으로 경보를 울리면 휴게 구역의 미착용자도 똑같이 알람이 된다. 헛알람이 쌓이면 관제자는 알람에 무뎌지고 진짜 위험을 놓친다.

그래서 이 프로젝트의 질문은 "탐지를 더 잘하는 것"이 아니라 **"어떤 알람이 진짜 위험한지 구분하는 것"**이다.

| 같은 "미착용" 탐지 | 맥락 | 위험도 |
|---|---|---|
| 개구부·비계 근처 | 추락 위험 | 긴급 |
| 중장비 작업 반경 | 충돌 위험 | 경고 |
| 휴게 구역 | 위험 없음 | 무시 |

## 구조: 인지 → 해석 → 결정 → 조치

```
RTSP 카메라 ─▶ [인지] 경량 CV (YOLO, TensorRT) ─ 모든 프레임
                    │ 이벤트 프레임만
                    ▼
              [해석] VLM (Qwen2.5-VL, vLLM) ─ 장소·작업·위험 이유를 JSON으로
                    ▼
              [결정] 위험도 규칙 (긴급 / 경고 / 무시)
                    ▼
              [조치] MQTT 알림 → 관제 화면, 경광등, 설비 정지 신호
```

VLM은 해석만 맡는다. 조치는 모델이 직접 내리지 않고, 검증 가능한 규칙이 결정한다.

## 성공 기준

1. **놓치지 않는다:** 미착용(`head`) 클래스 recall
2. **헛알람을 줄인다:** CV 단독 대비 CV+VLM 오탐 감소율
3. **현장에서 돈다:** 실시간 처리 FPS, 이벤트 발생부터 알림까지의 지연

## 데모 (작성 예정)

| 자료 | 파일 | 만드는 날 | 생성 방법 |
|---|---|---|---|
| 현장 영상 탐지 GIF (잘 된 장면 + 놓친 장면) | `docs/assets/demo_*.gif` | Day 1~2 | `tools/demo_gif.py` |
| 학습 곡선, PR 곡선, Confusion matrix | `docs/assets/train_*.png` | Day 1~2 | ultralytics 학습 산출물 |
| 포맷별 지연·정확도 비교 | `docs/assets/benchmark.png` | Day 3 | `tools/plot_results.py benchmark` |
| 실시간 RTSP 파이프라인 동작 GIF | `docs/assets/stream.gif` | Day 4 | 화면 녹화 |
| CV 단독 vs CV+VLM 헛알람 비교 | `docs/assets/cv_vs_vlm.png` | Day 5 | `tools/plot_results.py vlm` |
| VLM 판단 예시 (프레임 + JSON 출력) | `docs/assets/vlm_*.png` | Day 5 | 수동 캡처 |

## 결과 (진행 중)

### 탐지 성능 (테스트셋 500장, YOLO11n)

| 클래스 | Precision | Recall | mAP50 | mAP50-95 |
|---|---|---|---|---|
| helmet | 0.943 | 0.893 | 0.950 | 0.641 |
| head (미착용) | 0.917 | 0.833 | 0.895 | 0.606 |

ultralytics 기본 평가 기준. 운영 임계값에서의 수치는 아래 표를 본다.

### 미착용(head) 임계값: 놓침과 헛알람의 교환

![head threshold](docs/assets/head_threshold.png)

| head conf | Recall | 헛알람 | 놓침 |
|---|---|---|---|
| 0.25 (기본) | 0.884 | 91 | 67 |
| **0.10 (채택)** | **0.903** | 138 | 56 |

임계값을 낮춰 놓침을 줄이고, 늘어난 헛알람은 VLM 단계에서 거른다. 단, 미착용을 착용으로 오인하는 16~19건은 임계값과 무관해 별도 대책이 필요하다 ([실험 기록](docs/experiments.md)).

### 추론 최적화: PyTorch → ONNX → TensorRT (Tesla T4)

![benchmark t4](docs/assets/benchmark_t4.png)

| Format | mAP50 | Latency p50 (ms) | 추론만 (ms) | FPS |
|---|---|---|---|---|
| PyTorch FP32 | 0.923 | 10.6 | 8.0 | 91 |
| ONNX Runtime (GPU) | 0.922 | 6.6 | 4.1 | 150 |
| TensorRT FP32 | 0.922 | 5.7 | 3.2 | 170 |
| **TensorRT FP16 (채택)** | 0.922 | **4.0** | **1.6** | **236** |
| TensorRT INT8 | 0.919 | 4.3 | 1.8 | 224 |

- TensorRT FP16으로 추론 5.0배, 전체 지연 2.6배 단축. mAP50 손실 0.002
- INT8은 이 모델에서 FP16보다 빠르지 않고 정확도만 조금 내려가 채택하지 않았다
- 추론이 1.6 ms까지 줄자 전·후처리(약 2.1 ms)가 전체의 절반을 넘는다. 다음 병목은 모델 밖에 있다

### GPU 없는 엣지 (Mac mini, Apple M6)

![benchmark mac](docs/assets/benchmark_mac.png)

| Format (device) | mAP50 | Latency p50 (ms) | FPS |
|---|---|---|---|
| PyTorch (MPS) | 0.923 | 7.6 | 133 |
| PyTorch (CPU) | 0.923 | 21.7 | 46 |
| **ONNX Runtime (CPU)** | 0.922 | 16.1 | 61 |

CPU만으로 61 FPS. 카메라 1대(15~30 FPS)는 GPU 없이도 실시간 처리된다.

## 폴더

```
data/       데이터셋 변환·분할 (VOC → YOLO)
train/      학습, 평가, FP/FN 추출
optimize/   ONNX·TensorRT 변환과 벤치마크
stream/     RTSP 수신 → 추론 → 이벤트
vlm/        VLM 해석과 2차 검증
serve/      FastAPI·gRPC·MQTT, docker compose
docs/       실험 기록, 평가 결과, README용 그림(docs/assets)
tools/      데모 GIF, 비교 그래프 생성
notebooks/  Colab 실행 노트북
```

## 재현

```bash
pip install -r requirements.txt
python data/voc2yolo.py --src <kaggle-hardhat> --dst datasets/hardhat
python train/train.py --data datasets/hardhat/hardhat.yaml
python train/evaluate.py --weights runs/y11n_hardhat/weights/best.pt --data datasets/hardhat/hardhat.yaml
```

## 다음 단계 (이번 범위 밖)

- Jetson 등 엣지 디바이스 실측
- 추락 위험 구역(개구부·단부) 직접 인식
- 다중 카메라 동시 처리
