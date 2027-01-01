<div align="center">

<h1>edge-safety-vision</h1>

산업현장 CCTV에서 안전모 미착용을 실시간으로 찾아 관제자에게 알리는 엣지 비전 파이프라인

[![test](https://github.com/77romin/edge-safety-vision/actions/workflows/test.yml/badge.svg)](https://github.com/77romin/edge-safety-vision/actions/workflows/test.yml)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white)
![PyTorch](https://img.shields.io/badge/PyTorch-EE4C2C?style=flat-square&logo=pytorch&logoColor=white)
![YOLO11](https://img.shields.io/badge/Ultralytics-YOLO11n-111F68?style=flat-square)
![ONNX Runtime](https://img.shields.io/badge/ONNX_Runtime-005CED?style=flat-square&logo=onnx&logoColor=white)
![TensorRT](https://img.shields.io/badge/TensorRT-76B900?style=flat-square&logo=nvidia&logoColor=white)
![vLLM](https://img.shields.io/badge/vLLM-Qwen2.5--VL-30A2FF?style=flat-square)
![OpenCV](https://img.shields.io/badge/OpenCV-5C3EE8?style=flat-square&logo=opencv&logoColor=white)
![gRPC](https://img.shields.io/badge/gRPC-Protobuf-244C5A?style=flat-square)
![MQTT](https://img.shields.io/badge/MQTT-Mosquitto-660066?style=flat-square&logo=mqtt&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)
![Docker](https://img.shields.io/badge/Docker_Compose-2496ED?style=flat-square&logo=docker&logoColor=white)

[English](docs/README.en.md) | **한국어** | [日本語](docs/README.ja.md) | [简体中文](docs/README.zh-CN.md)

</div>

카메라 영상을 엣지 장치에서 바로 분석해 안전모를 쓰지 않은 사람을 찾고, 같은 사람에게는 한 번만 알린다. 모델 학습, 추론 최적화, 실시간 파이프라인, 컨테이너 배포까지 만들고 단계마다 숫자로 확인했다. 해결하지 못한 문제와 효과가 없었던 시도도 그대로 적었다.

<p align="center">
  <img src="docs/assets/hero.gif" width="860" alt="실시간 탐지 화면. 안전모를 쓴 작업자는 초록 상자, 모자만 쓴 작업자는 빨간 상자로 표시되고 화면 위 막대가 빨갛게 바뀌며 알림이 울린다">
</p>

1080p 영상을 GPU 없는 Mac mini에서 28 FPS로 처리하는 실제 화면이다. 초록은 안전모 착용, 빨강은 미착용이다. 왼쪽의 모자 쓴 작업자를 미착용으로 잡아 알림이 울린다. 이 사람의 판정이 프레임에 따라 착용으로 바뀌기도 하는데, [아직 풀지 못한 문제](#알려진-한계)다.

## 핵심

- **GPU 없이 실시간.** Mac mini CPU에서 1080p RTSP를 28 FPS로 처리한다. 프레임을 받은 뒤 판정까지 19 ms.
- **추론 2.6배 단축, 정확도 유지.** Tesla T4에서 PyTorch 10.6 ms → TensorRT FP16 4.0 ms. mAP50은 0.923 → 0.922.
- **놓침을 줄이는 임계값.** 미착용 전용 임계값을 따로 두어 놓친 미착용을 67 → 56건으로 줄였다. 대가로 헛알람이 91 → 138건 늘었다.
- **같은 사람에게는 한 번만.** 사람을 프레임 사이에서 추적해 60초 동안 6번 울리던 알림을 1번으로 줄였다.
- **한 줄로 전체 기동.** `docker compose up` 으로 컨테이너 5개가 뜨고 자동 검사 11개를 통과한다. 컨테이너의 추론 설정을 조정해 19 → 30 FPS, CPU 사용은 4분의 1.
- **풀지 못한 문제.** 야구모자와 비니를 안전모로 판정한다(180개 중 157개). VLM 재확인과 추가 학습을 시도했고 둘 다 해결하지 못했다.

## 만든 이유

- **현장 사고는 줄지 않고 있다.** 2025년 재해조사 대상 사고사망자는 605명으로 전년보다 늘었고, 그중 건설업이 286명으로 절반에 가깝다. 사망 원인 1위는 추락이다. (고용노동부, 2026-03 발표)
- **CCTV는 있어도 사람이 다 보지 못한다.** 관제 인력 1인당 적정 모니터링 수는 50대로 제시되지만, 실제로는 한 명이 수백 대를 맡는 사례가 있다. (스마트시티 우수기술 자료)
- **단일 규칙 알람은 신뢰를 잃는다 (가설).** "안전모 없음"만으로 경보를 울리면 휴게 구역의 미착용자도 똑같이 알람이 된다. 헛알람이 쌓이면 관제자는 알람에 무뎌지고 진짜 위험을 놓친다.

그래서 이 프로젝트의 질문은 "탐지를 더 잘하는 것"이 아니라 **"관제자가 믿고 볼 수 있는 알람을 만드는 것"** 이다. 처음에 세운 성공 기준 세 가지와 지금까지의 결과는 이렇다.

| 성공 기준 | 지금까지 |
|---|---|
| 놓치지 않는다 | 테스트셋의 미착용 580명 중 524명을 잡는다(recall 0.90). 단, 모자를 쓴 미착용자는 놓친다 |
| 헛알람을 줄인다 | 같은 사람 반복 알림은 6 → 1건. VLM으로 헛알람을 거르는 것은 실패했다 |
| 현장에서 돈다 | GPU 없이 1080p 28 FPS, 판정 지연 19 ms. 실제 엣지 장치(Jetson 등)에서는 재지 못했다 |

처음 구상에는 VLM이 장소와 작업 맥락을 읽어 위험도를 나누는 단계(개구부 근처는 긴급, 휴게 구역은 무시)가 있었다. VLM은 "탐지를 다시 확인하는 용도"로는 효과가 없었고, 맥락을 읽는 용도는 아직 검증하지 못했다. 지금 저장소에 있는 것은 그 앞단이다.

## 아키텍처

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/architecture-dark.png">
  <img src="docs/assets/architecture.png" alt="아키텍처: CCTV 카메라가 RTSP로 보낸 영상을 엣지 장치의 탐지기 컨테이너가 OpenCV로 받아 ONNX Runtime의 YOLO11n으로 추론하고, 추적과 알림 규칙을 거친 이벤트를 MQTT와 Protobuf로 Mosquitto 브로커에 보낸다. FastAPI 서버가 받아 SQLite에 저장하고 관제자의 브라우저에 보여 준다. 모델은 Ultralytics YOLO로 학습해 ONNX로 내보냈고 TensorRT FP16은 T4에서 측정했다" width="100%">
</picture>

파란 실선은 프레임이 알림이 되어 관제자에게 가는 길, 회색 실선은 서버 내부 호출, 점선은 오프라인 작업(학습, 내보내기, 측정)이다.

- **엣지 장치**에는 탐지기 하나만 둔다. 추론을 같은 프로세스에서 해서 지연을 줄였고, 런타임 이미지에 PyTorch를 넣지 않았다(ONNX Runtime만 사용, 614MB).
- **서버**는 MQTT로 이벤트를 받아 저장하고 보여 준다. 엣지와 서버 사이 메시지 형식은 `proto/esv.proto` 하나로 정했다.
- **gRPC 추론 서버**는 연산 자원이 없는 클라이언트용이다. 실시간 경로에 넣지 않은 이유는 [아래 측정](#추론을-서버로-떼어-내면)에 있다.

## 어떻게 인식하는가

### 1. 프레임 한 장이 알림이 되기까지

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/design_pipeline-dark.png">
  <img src="docs/assets/design_pipeline.png" alt="다섯 단계: 받기(RTSP, 가장 최근 프레임만), 탐지(640x640으로 줄여 YOLO11n), 임계값(미착용 0.10 이상, 착용 0.25 이상), 추적(IoU 0.3 이상이면 같은 사람, 3초 안 보이면 잊음), 알림(5프레임에서 보이면 사람당 한 번)" width="100%">
</picture>

실제 프레임 하나가 단계마다 어떻게 바뀌는지 보면 다음과 같다 (`tools/readme_steps.py` 가 만든 그림).

<table>
  <tr>
    <td width="50%" align="center"><img src="docs/assets/steps/1_frame.jpg" width="100%" alt="카메라에서 받은 프레임"><br><b>① 받은 프레임</b> · 1920×1080</td>
    <td width="50%" align="center"><img src="docs/assets/steps/2_model_input.jpg" width="56%" alt="640x640 모델 입력"><br><b>② 모델 입력</b> · 비율을 유지해 640×640, 남는 곳은 회색</td>
  </tr>
  <tr>
    <td align="center"><img src="docs/assets/steps/3_model_output.jpg" width="100%" alt="모델이 낸 후보 상자 7개"><br><b>③ 모델이 낸 후보 7개</b> · 아직 판정 전</td>
    <td align="center"><img src="docs/assets/steps/4_decision.jpg" width="100%" alt="임계값과 추적을 거친 최종 판정"><br><b>④ 판정</b> · 6개 통과, 미착용 1명 알림</td>
  </tr>
</table>

③에서 오른쪽의 `helmet 0.11` 후보는 착용 임계값(0.25)에 못 미쳐 ④에서 빠진다. 왼쪽 사람은 `head`(미착용) 0.61로 남고, 다섯 번째로 보인 이 프레임에서 알림이 울린다. 미착용 임계값을 0.10으로 낮게 둔 이유는 놓치는 쪽이 헛알람보다 비싸기 때문이다.

### 2. 언제 알리는가

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/design_lifecycle-dark.png">
  <img src="docs/assets/design_lifecycle.png" alt="상태 변화: 새 미착용 상자는 후보가 되고, 다섯 번째 프레임에서 알림 상태가 되어 이벤트를 보낸다. 60초 뒤에도 있으면 다시 알리고, 3초 동안 안 보이면 만료된다" width="100%">
</picture>

한 프레임만 보고 알리면 순간적인 오탐에 울리고, 볼 때마다 알리면 같은 사람에게 계속 울린다. 그래서 사람마다 상태를 둔다. 다섯 프레임에서 보여야 알리고, 알린 뒤에는 60초 동안 다시 알리지 않는다. 추적은 고정 카메라와 느린 이동을 가정한 단순한 IoU 방식이다.

### 3. 알림이 관제자에게 가는 길

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/design_delivery-dark.png">
  <img src="docs/assets/design_delivery.png" alt="순서도: 탐지기가 이벤트를 QoS 1로 브로커에 발행하고 확인을 받는다. 브로커가 API 서버에 전달하면 서버는 event_id로 한 번만 저장하고 확인을 보낸다. 관제 화면은 2초마다 서버에 물어 알림과 화면 이미지를 받는다" width="100%">
</picture>

알림은 잃어버리면 안 되고 두 번 보여도 안 된다. MQTT QoS 1은 "적어도 한 번" 전달이라 중복이 생길 수 있어서, 서버가 `event_id` 로 한 번만 저장한다. 아래는 실제로 띄운 시스템의 관제 화면이다. 빈 화면에서 탐지기가 켜지고 첫 알림이 들어온다.

<p align="center">
  <img src="docs/assets/dashboard.gif" width="760" alt="관제 화면. 알림이 없던 화면에 첫 미착용 알림 카드가 화면 이미지와 함께 나타나고 카메라 상태가 온라인으로 바뀐다">
</p>

띄운 상태에서 이 설계가 약속한 동작을 자동으로 검사한다 (`tools/smoke_test.py`, 11개 통과).

| 상황 | 결과 |
|---|---|
| 같은 이벤트가 두 번 전달됨 | 한 번만 저장 |
| 서버가 내려가 있는 동안 이벤트 발생 | 서버가 다시 뜬 뒤 그 이벤트를 받음 |
| 탐지기가 강제 종료됨 | 0.1초 뒤 브로커가 오프라인 통보 (Last Will) |
| 깨진 메시지 수신 | 무시하고 계속 동작 |

## 무엇을 개선했나

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/chart_improvements-dark.png">
  <img src="docs/assets/chart_improvements.png" alt="바꾸기 전과 후: 추론 시간 10.6에서 4.0 ms, 놓친 미착용 67에서 56건, 헛알람 91에서 138건(대가), 한 사람 알림 6에서 1건, 컨테이너 19.4에서 29.6 FPS, CPU 12.8에서 3.4코어" width="100%">
</picture>

회색이 바꾸기 전, 파랑이 바꾼 뒤다. 세 번째 칸(헛알람)은 나빠진 쪽이다. 임계값을 낮춘 대가를 숨기지 않으려고 같이 넣었다.

### 추론 최적화: PyTorch → ONNX → TensorRT

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/chart_tensorrt-dark.png">
  <img src="docs/assets/chart_tensorrt.png" alt="Tesla T4에서 프레임당 시간: PyTorch 10.64, ONNX Runtime 6.55, TensorRT FP32 5.70, FP16 4.04, INT8 4.32 ms. mAP50은 0.9232에서 0.9187 사이로 유지" width="100%">
</picture>

- TensorRT FP16으로 전체 2.6배, 모델 추론만 보면 5배 빨라졌다. mAP50 손실은 0.002다.
- INT8은 이 모델에서 FP16보다 빠르지 않고 정확도만 조금 내려가 채택하지 않았다.
- 추론이 1.6 ms까지 줄자 전처리와 후처리(2.4 ms)가 전체의 절반을 넘는다. 다음 병목은 모델 밖에 있다.

### 미착용 임계값: 놓침과 헛알람의 교환

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/chart_threshold-dark.png">
  <img src="docs/assets/chart_threshold.png" alt="미착용 임계값별 놓침과 헛알람: 0.05에서 49와 190, 0.10에서 56과 138, 0.25에서 67과 91, 0.50에서 96과 48" width="100%">
</picture>

테스트셋 500장(미착용 580명)에서 임계값을 바꿔 가며 셌다. 기본값 0.25 대신 0.10을 골랐다. 놓침이 11건 줄고 헛알람이 47건 는다. 늘어난 헛알람을 VLM으로 거르려던 계획은 [효과가 없었다](#효과가-없었던-시도).

### 컨테이너에서는 추론 스레드를 줄여야 빨랐다

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/chart_threads-dark.png">
  <img src="docs/assets/chart_threads.png" alt="컨테이너 파이프라인의 스레드 설정별 FPS, 지연, CPU: 기본값 12스레드는 19.4 FPS, 63.6 ms, 12.8코어. 4스레드는 29.6 FPS, 33.4 ms, 3.4코어" width="100%">
</picture>

- 처음 컨테이너로 띄우자 탐지기가 CPU를 10코어 넘게 쓰면서 11 FPS밖에 내지 못했다. 추론 엔진의 기본값이 코어 수만큼 스레드를 만들고, 일이 없을 때도 CPU를 쥔 채 기다리기 때문이었다. 같은 VM에서 가짜 카메라가 4K 영상을 재인코딩하던 부하를 없앤 뒤에도 기본값은 19 FPS에 그쳤다.
- 스레드 1·2·4·6·8개를 각각 띄워 재고, 미리 정한 규칙(FPS가 최고치의 97% 이상인 것 중 CPU가 가장 낮은 것)으로 4개를 골랐다.
- 같은 Mac에서 직접 실행하면 스레드 1개로도 17 ms인데 컨테이너(리눅스 VM) 안에서는 72 ms가 걸린다. 원인은 확인하지 못했다. 그래서 이 그래프는 Mac의 Docker에서 돌리는 시연에만 해당하고, 실제 엣지 장치의 성능을 말해 주지 않는다.

### 추론을 서버로 떼어 내면

| 방식 (1080p 200장, 같은 기계) | 프레임당 p50 | 전송량 | 같은 프로세스 결과와 일치 |
|---|---|---|---|
| 같은 프로세스에서 추론 | 15.2 ms | - | 기준 |
| gRPC, 1080p 그대로 전송 | 23.8 ms | 649 KB | 98.3% |
| gRPC, 가로 640으로 줄여 전송 | 17.3 ms | 99 KB | 93.8% |

추가 비용의 대부분은 JPEG 압축과 해제다(약 10 ms). 메시지 포장과 전송은 0.6 ms였다. 줄여서 보내면 빨라지지만 탐지 결과의 6%가 달라진다. 그래서 실시간 경로는 같은 프로세스에서 추론한다.

표와 해석 전체는 [결과 상세](docs/results.md), 실험 과정과 조건은 [실험 기록 E01~E09](docs/experiments.md)에 있다.

## 효과가 없었던 시도

| 시도 | 기대 | 결과 |
|---|---|---|
| VLM(Qwen2.5-VL-3B, vLLM)에 "안전모인가"를 다시 묻기 | 헛알람을 거른다 | 헛알람 64건을 지우는 대가로 맞는 알림 89건을 지웠다. recall 0.902 → 0.748 |
| 모자 영상을 자동 라벨링해 추가 학습 | 모자를 안전모로 보지 않는다 | 학습에 없던 모자 영상 3개 중 1개만 고쳐졌다. 채택하지 않음 |
| TensorRT INT8 | FP16보다 빠르다 | 4.3 ms 대 4.0 ms로 더 느렸고 mAP50만 0.003 내려갔다 |

VLM 실험에서는 하나를 더 배웠다. 첫 시도에서 VLM이 99%를 "착용"이라고 답했는데, 원인은 모델이나 해상도가 아니라 프롬프트였다. 답 형식을 선택지로 나열하자 작은 모델이 첫 선택지를 베꼈고, 형식만 바꿔도 정확도가 0.49 → 0.78이 됐다 ([E07](docs/experiments.md)).

## 알려진 한계

<p align="center">
  <img src="docs/assets/cap_as_helmet.jpg" width="860" alt="야구모자, 비니, 위생모를 쓴 사람이 초록 상자(착용)로 표시된 네 장면. 맨머리인 사람만 빨간 상자로 표시된다">
</p>

- **일반 모자를 안전모로 판정한다.** 안전모가 나오지 않는 작업 영상 6개에서 찾은 머리 180개 중 157개(87%)를 0.84~0.87의 확신으로 착용이라고 했다. 착용으로 판정되면 알림이 울리지 않으므로 모자를 쓴 미착용자를 놓친다.
- 테스트셋 점수(mAP50 0.92)로는 보이지 않던 문제다. 테스트셋에도 모자 쓴 사람이 드물기 때문으로 보인다.
- 컨테이너 성능 수치는 Mac의 Docker 기준이다. Jetson 같은 실제 엣지 장치에서는 재지 못했다.
- 시연용 구성이다. 브로커에 인증과 암호화가 없고, 카메라는 1대, 저장소는 SQLite 파일 하나다.
- Kubernetes, DeepStream, GStreamer는 다루지 않았다.

## 실행

샘플 영상 하나를 `samples/site1.mp4` 로 두고 실행한다. 학습 없이 저장소의 `weights/best.onnx` 를 쓴다.

```bash
docker compose up -d --build        # 관제 화면 http://localhost:8000
docker compose down -v
```

동작 검사와 학습 재현:

```bash
pip install grpcio-tools "paho-mqtt>=2.0" && bash tools/gen_proto.sh
python tools/smoke_test.py --video samples/site1.mp4          # 띄운 상태에서 검사 11개

pip install -r requirements.txt                                 # 학습·평가
python data/voc2yolo.py --src <kaggle-hardhat> --dst datasets/hardhat
python train/train.py --data datasets/hardhat/hardhat.yaml
python train/evaluate.py --weights runs/y11n_hardhat/weights/best.pt --data datasets/hardhat/hardhat.yaml
```

```
data/       데이터셋 변환·분할, 영상 단위 약한 라벨 생성
train/      학습, 평가, 오류 추출
optimize/   ONNX·TensorRT 변환과 벤치마크
stream/     RTSP 수신 → 추론 → 추적 → 이벤트
proto/      gRPC API와 MQTT 이벤트 규격 (Protobuf)
service/    ONNX Runtime 탐지기, gRPC 추론 서버, API·관제 화면
vlm/        VLM 재확인 실험
docker/     MQTT 브로커·가짜 카메라 설정
tests/      단위 테스트 (실제 가중치 대신 가짜 ONNX 모델 사용)
tools/      측정, 검사, 그림 생성 스크립트
docs/       결과 상세, 실험 기록, 다이어그램 원본
```

## 문서

- [결과 상세](docs/results.md): 위 수치의 표와 해석
- [실험 기록](docs/experiments.md): E01~E09. 조건, 실패한 시도, 내가 틀렸던 것까지
- [다이어그램 원본](docs/diagrams): 다시 그리는 방법과 아이콘 출처
- [샘플 영상 출처](docs/samples.md)

## 출처

- 데이터: [Hard Hat Detection](https://www.kaggle.com/datasets/andrewmvd/hard-hat-detection) (Kaggle, CC0) 5,000장. 학습 4,000 / 검증 500 / 테스트 500
- 시연 영상: Pexels. 목록은 [docs/samples.md](docs/samples.md)
- 아키텍처 그림은 [stack-diagram](https://github.com/caru-ini/stack-diagram), 설계 그림은 [diagram-design](https://github.com/cathrynlavery/diagram-design)으로 그렸다. 로고는 각 프로젝트의 공식 저장소에서 가져왔고 상표는 각 소유자의 것이다.
