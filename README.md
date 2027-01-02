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

CCTV 영상을 엣지에서 분석하고 미착용자를 추적해 반복 알림을 줄인다. 모델 학습부터 배포까지 측정한 결과와 해결하지 못한 문제를 정리했다.

<p align="center">
  <img src="docs/assets/hero.gif" width="860" alt="로컬 MP4를 처리한 시연 화면. 안전모를 쓴 작업자는 초록 상자, 모자만 쓴 작업자는 빨간 상자로 표시되고, 알림 이벤트가 발생하면 화면 위 막대가 빨갛게 바뀐다">
</p>

로컬 1080p MP4를 Mac mini CPU에서 처리한 화면이다(27.9 FPS). 초록은 착용, 빨강은 미착용이다. 왼쪽 작업자의 일반 모자를 안전모로 오인하는 프레임도 있다. RTSP 성능은 별도로 측정했다. [MP4](docs/assets/src/hero_summary.json) · [RTSP](docs/stream/site1_track/summary.json)

## 핵심

지연은 디코딩된 프레임 수신부터 탐지 완료까지 측정했다. 카메라 인코딩, 네트워크, 디코딩 버퍼, 추적, MQTT 전송과 화면 갱신은 제외했다.

- **CPU 실시간 처리.** Mac mini에서 1080p RTSP 영상 3개를 22.9~28.3 FPS로 처리했다. site1의 프레임 수신 후 탐지 완료까지 중앙값은 18.9ms였다.
- **추론 파이프라인 2.6배 가속.** Tesla T4에서 PyTorch → TensorRT FP16 전환으로 지연이 62% 줄었다(10.64 → 4.04ms). mAP50은 0.9232 → 0.9215로 0.0017 하락했다.
- **미탐 16.4% 감소.** 미착용 임계값을 0.25에서 0.10으로 낮추자 미탐은 67 → 56건, 오탐은 91 → 138건이 됐다.
- **중복 알림 억제.** site1의 같은 60초 구간에서 10초 간격 규칙은 6건, 추적 규칙은 1건의 알림을 만들었다.
- **컨테이너 처리량 52.6% 향상.** 재인코딩을 제외한 비교에서 ONNX Runtime 스레드 수와 대기 방식을 조정해 19.4 → 29.6 FPS, 탐지기 CPU 사용량은 73.8% 감소했다.
- **서비스 검증.** Docker Compose로 서비스 5개를 기동한다. 별도로 실행한 단위 테스트 16개와 통합 검사 11개가 통과했다. [smoke.json](docs/service/smoke.json)
- **남은 한계.** VLM 재확인과 추가 학습으로도 일반 모자를 안전모로 오인하는 문제를 해결하지 못했다.

## 만든 이유

- 2025년 국내 재해조사 대상 사고사망자는 전년 589명에서 605명으로 늘었다. 건설업은 286명이었다. [고용노동부 잠정 통계 · 2026-03](https://eiec.kdi.re.kr/policy/materialView.do?num=278730)
- **CCTV는 있어도 사람이 다 보지 못한다.** 관제 인력 1인당 적정 모니터링 수는 50대로 제시되지만, 실제로는 한 명이 수백 대를 맡는 사례가 있다. (스마트시티 우수기술 자료) [Smart City Korea](https://smartcity.go.kr/2024/12/13/지능형선별관제시스템/)
- **단일 규칙 알람은 신뢰를 잃는다 (가설).** "안전모 없음"만으로 알림을 내면 휴게 구역의 미착용자도 똑같이 알람이 된다. 헛알람이 쌓이면 관제자는 알람에 무뎌지고 진짜 위험을 놓친다.

그래서 이 프로젝트의 질문은 "탐지를 더 잘하는 것"이 아니라 **"관제자가 믿고 볼 수 있는 알람을 만드는 것"** 이다. 처음에 세운 성공 기준 세 가지와 지금까지의 결과는 이렇다.

| 성공 기준 | 지금까지 |
|---|---|
| 미착용 탐지 | 테스트셋 정답 박스 580개 중 524개 탐지(recall 0.903) |
| 반복 알림 감소 | site1에서 6 → 1건. 관제 오경보율은 미측정 |
| 실시간 처리 | Mac mini CPU 22.9~28.3 FPS. Jetson 미측정 |

처음 구상에는 VLM이 장소와 작업 맥락을 읽어 위험도를 나누는 단계(개구부 근처는 긴급, 휴게 구역은 무시)가 있었다. VLM은 "탐지를 다시 확인하는 용도"로는 효과가 없었고, 맥락을 읽는 용도는 아직 검증하지 못했다. 지금 저장소에 있는 것은 그 앞단이다.

## 아키텍처

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/architecture-dark.png">
  <img src="docs/assets/architecture.png" alt="아키텍처: CCTV 카메라가 RTSP로 보낸 영상을 엣지 장치의 탐지기 컨테이너가 OpenCV로 받아 ONNX Runtime의 YOLO11n으로 추론하고, IoU 추적과 알림 규칙(트랙별 60초 재알림 간격)을 거친 이벤트를 MQTT로 Mosquitto 브로커에 보낸다. 이벤트는 Protobuf·QoS 1, 상태 보고는 JSON·QoS 0이다. FastAPI 서버가 받아 SQLite에 저장하고 관제자의 브라우저에 보여 준다. gRPC 추론 서버는 별도 요청용이다. 모델은 Ultralytics YOLO로 학습해 ONNX(opset 18)로 내보냈고 TensorRT FP16은 T4에서 측정했다" width="100%">
</picture>

파란 실선은 프레임이 알림이 되어 관제자에게 가는 길, 회색 실선은 서버 내부 호출, 점선은 오프라인 작업(학습, 내보내기, 측정)이다.

- **엣지 장치**에는 탐지기 하나만 둔다. 추론을 같은 프로세스에서 해서 지연을 줄였고, 런타임 이미지에 PyTorch를 넣지 않았다(ONNX Runtime만 사용, 614MB).
- **서버**는 MQTT 이벤트를 저장하고 보여 준다. 탐지 이벤트와 gRPC API는 Protobuf로 정의했다. 상태 보고는 JSON(QoS 0), Last Will은 JSON(QoS 1)이다.
- **gRPC 추론 서버**는 연산 자원이 없는 클라이언트용이다. 실시간 경로에 넣지 않은 이유는 [아래 측정](#추론을-서버로-떼어-내면)에 있다.

## 어떻게 인식하는가

### 1. 프레임 한 장이 알림이 되기까지

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/design_pipeline-dark.png">
  <img src="docs/assets/design_pipeline.png" alt="다섯 단계: 받기(RTSP, 최신 프레임만 두고 밀린 프레임은 버림) → 탐지(640×640으로 맞춰 YOLO11n, ONNX Runtime) → 임계값(미착용 0.10, 착용 0.25) → 추적(IoU 0.3 이상으로 연결, 3초 넘게 안 보이면 만료) → 알림(트랙별 누적 5회, 같은 트랙은 60초 간격)" width="100%">
</picture>

실제 프레임 하나가 단계마다 어떻게 바뀌는지 보면 다음과 같다 (`tools/readme_steps.py` 가 `site1_1080p.mp4` 의 frame index 7로 만든 그림).

<table>
  <tr>
    <td width="50%" align="center"><img src="docs/assets/steps/1_frame.jpg" width="100%" alt="카메라에서 받은 프레임"><br><b>① 받은 프레임</b> · 1920×1080</td>
    <td width="50%" align="center"><img src="docs/assets/steps/2_model_input.jpg" width="56%" alt="640x640 모델 입력"><br><b>② 모델 입력</b> · 비율을 유지해 640×640, 남는 곳은 회색</td>
  </tr>
  <tr>
    <td align="center"><img src="docs/assets/steps/3_model_output.jpg" width="100%" alt="confidence 0.05 초과와 NMS를 거친 후보 박스 7개"><br><b>③ 후보 박스 7개</b> · confidence 0.05 초과, NMS 적용 후</td>
    <td align="center"><img src="docs/assets/steps/4_decision.jpg" width="100%" alt="임계값과 추적을 거친 최종 판정"><br><b>④ 판정</b> · 6개 통과(helmet 5, head 1), 미착용 트랙 1개에서 알림 이벤트</td>
  </tr>
</table>

③에서 오른쪽의 `helmet 0.11` 후보는 착용 임계값(0.25)에 못 미쳐 ④에서 빠진다. 왼쪽 사람은 `head`(미착용) 0.61로 남고, 이 트랙이 다섯 번째로 관측된 이 프레임에서 첫 알림 이벤트가 발생한다. 미착용 임계값을 0.10으로 낮게 둔 이유는 놓치는 쪽이 오탐보다 비싸기 때문이다.

### 2. 언제 알리는가

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/design_lifecycle-dark.png">
  <img src="docs/assets/design_lifecycle.png" alt="상태 변화: 새 미착용 박스가 트랙의 후보가 된다(누적 1~4회). 다섯 번째 관측에서 알림 상태가 되어 이벤트를 보낸다. 마지막 알림 뒤 60초 이상 지나 다시 관측되면 다시 알린다. 3초 넘게 보이지 않으면 트랙을 지운다" width="100%">
</picture>

고정 카메라에서 천천히 움직이는 대상을 가정한다. IoU 0.3 이상으로 연결한 미착용 트랙이 누적 5회 관측되면 알린다. 연속일 필요는 없고, 중간에 탐지가 빠져도 트랙이 유지되는 동안 누적 횟수는 지워지지 않는다. 같은 트랙은 마지막 알림 뒤 60초 이상 지나 다시 관측되면 재알림한다. 3초 넘게 보이지 않으면 트랙이 만료된다. 사람을 다시 알아보는 기능(Re-ID)은 없어서, 만료된 뒤 다시 나타난 같은 사람은 새 트랙으로 새 알림을 받을 수 있다.

### 3. 알림이 관제자에게 가는 길

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/design_delivery-dark.png">
  <img src="docs/assets/design_delivery.png" alt="순서도: 탐지기가 이벤트를 Protobuf, QoS 1로 브로커에 발행하고 PUBACK을 받는다. 브로커가 API 서버에 전달하면 서버는 event_id로 한 번만 저장한 뒤 PUBACK을 보낸다. 관제 화면은 2초마다 /health, /api/cameras, /api/events?limit=30 을 동시에 조회해 JSON을 받고, 화면 이미지가 있는 이벤트는 /api/events/{event_id}/snapshot 으로 따로 요청해 JPEG를 받는다" width="100%">
</picture>

MQTT QoS 1로 전달한 이벤트는 SQLite에서 `event_id`로 중복 저장을 막는다. 브로커와 구독 세션이 유지되는 동안 API를 중단했다가 복구하는 상황을 검증했다. 브로커 재시작이나 발행 실패 시 무손실 전달은 검증하지 않았다. 관제 화면은 2초마다 `/health`, `/api/cameras`, `/api/events?limit=30` 을 동시에 조회하고, 화면 이미지는 이벤트마다 `/api/events/{event_id}/snapshot` 으로 따로 받는다.

<p align="center">
  <img src="docs/assets/dashboard.gif" width="760" alt="관제 화면. 알림이 없던 화면에 첫 미착용 알림 카드가 화면 이미지와 함께 나타나고 카메라 상태가 온라인으로 바뀐다">
</p>

띄운 상태에서 이 설계가 약속한 동작을 자동으로 검사한다 (`tools/smoke_test.py`, 11개 통과).

| 상황 | 결과 |
|---|---|
| 같은 이벤트가 두 번 전달됨 | 한 번만 저장 |
| 브로커가 동작 중일 때 API 중단 | API 재시작 후 이벤트 수신 |
| 탐지기가 강제 종료됨 | 0.1초 뒤 브로커가 오프라인 통보 (Last Will) |
| 깨진 메시지 수신 | 무시하고 계속 동작 |

## 무엇을 개선했나

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/chart_improvements-dark.png">
  <img src="docs/assets/chart_improvements.png" alt="바꾸기 전과 후 여섯 칸: T4 예측 파이프라인 지연 p50 10.64 → 4.04 ms · 미탐(FN) 67 → 56 · 오탐(FP) 91 → 138(주황, 임계값을 낮춘 대가) · site1 60초 구간 알림 6 → 1 · 컨테이너 처리량 19.4 → 29.6 FPS · 탐지기 컨테이너 CPU 12.8 → 3.4코어" width="100%">
</picture>

회색은 변경 전, 파랑은 변경 후다. 세 번째 칸의 주황은 나빠진 결과로, 임계값을 낮춘 대가로 늘어난 추적 전 오탐 박스 수다. 네 번째는 site1의 같은 60초 구간에서 나온 알림 수다.

### 추론 최적화: PyTorch → ONNX → TensorRT

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/chart_tensorrt-dark.png">
  <img src="docs/assets/chart_tensorrt.png" alt="Tesla T4에서 프레임당 시간: PyTorch 10.64, ONNX Runtime 6.55, TensorRT FP32 5.70, FP16 4.04, INT8 4.32 ms. mAP50은 0.9232에서 0.9187 사이로 유지" width="100%">
</picture>

- TensorRT FP16에서 전체 처리 속도는 2.6배, 순수 추론은 약 5배 빨라졌다.
- INT8은 이 모델에서 FP16보다 빠르지 않고 정확도만 조금 내려가 채택하지 않았다.
- 순수 추론은 1.61ms, 전처리와 후처리 중앙값은 각각 1.11ms와 0.96ms다. 기타 오버헤드를 포함한 모델 외부 작업이 전체 지연의 절반 이상을 차지했다.

### 미착용 임계값: 놓침과 오탐의 교환

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/chart_threshold-dark.png">
  <img src="docs/assets/chart_threshold.png" alt="미착용 임계값별 미탐(FN)과 오탐(FP), 테스트 500장 탐색, 추적 전 박스 단위: 0.05에서 49와 190, 0.10에서 56과 138, 0.25에서 67과 91, 0.50에서 96과 48" width="100%">
</picture>

테스트 이미지 500장의 미착용 정답 박스 580개를 기준으로 임계값을 비교했다. 0.25 → 0.10에서 미탐은 11건 줄고 오탐은 47건 늘었다. 추적과 중복 억제 전의 박스 단위 수치다. 같은 테스트셋에서 임계값을 골랐으므로 독립적인 일반화 성능 추정에는 한계가 있다. 다음 평가에서는 검증셋으로 임계값을 정하고 새 평가셋에서 확인해야 한다.

### 컨테이너에서는 추론 스레드를 줄여야 빨랐다

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/chart_threads-dark.png">
  <img src="docs/assets/chart_threads.png" alt="컨테이너 파이프라인의 스레드 설정별 처리량, 지연, CPU. Mac의 Docker(리눅스 VM, 12 vCPU), 미리 인코딩한 1080p 30 FPS H.264: 기본값 12스레드·spin on은 19.4 FPS, 63.6 ms, 12.8코어. 4스레드·spin off는 29.6 FPS, 33.4 ms, 3.4코어. 1스레드는 13.4 FPS, 90.9 ms" width="100%">
</picture>

- 처음 컨테이너로 띄우자 탐지기가 CPU를 10코어 넘게 쓰면서 11 FPS밖에 내지 못했다. 추론 엔진의 기본값이 코어 수만큼 스레드를 만들고, 일이 없을 때도 CPU를 쥔 채 기다리기 때문이었다. 같은 VM에서 가짜 카메라가 4K 영상을 재인코딩하던 부하를 없앤 뒤에도 기본값은 19 FPS에 그쳤다.
- 스레드 1·2·4·6·8개를 각각 띄워 재고, 미리 정한 규칙(FPS가 최고치의 97% 이상인 것 중 CPU가 가장 낮은 것)으로 4개를 골랐다.
- 위 그래프의 조건: Mac의 Docker(리눅스 VM, 12 vCPU)에서 1080p·30 FPS로 미리 인코딩한 H.264를 RTSP로 송출했다. 설정마다 탐지기를 다시 띄우고 15초 뒤부터 30초 동안 쟀다. 처리량은 그 구간에 처리한 프레임 수다. 지연은 프레임 수신부터 탐지 완료까지의 p50이고, 구간이 끝난 시점의 최근 최대 300프레임으로 계산한다. CPU는 탐지기 컨테이너의 `docker stats` 3회 평균이다.
- 탐지기 호출 한 번(전처리·추론·후처리 포함)만 따로 잰 단일 프레임 벤치마크(`tools/bench_threads.py`)에서 스레드 1개의 탐지기 호출 p50은 Mac에서 직접 실행할 때 17.45 ms, 컨테이너(리눅스 VM) 안에서 72.20 ms였다. RTSP 프레임 수신부터 탐지 완료까지 잰 위 그래프의 1스레드 값 90.9 ms와는 다른 실험이다. 환경 사이에 차이가 나는 원인은 확인하지 못했다. 그래서 이 그래프는 Mac의 Docker에서 돌리는 시연에만 해당하고, 실제 엣지 장치의 성능을 말해 주지 않는다.

기본 Compose 구성은 영상을 다시 인코딩한다. 위 비교와 같은 송출 조건을 사용하려면 기본 기동 명령 대신 다음을 실행한다(ffmpeg 필요).

```bash
bash tools/prep_sample.sh samples/site1.mp4
CAMERA_CONFIG=./docker/mediamtx.copy.yml SAMPLE="$PWD/samples/site1_1080p.mp4" docker compose up -d --build
```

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
| Qwen2.5-VL-3B (vLLM) 재확인 | 오탐 감소 | 오탐 64개와 정탐 89개를 제거했다. recall 0.902 → 0.748 |
| 모자 영상을 자동 라벨링해 추가 학습 | 모자를 안전모로 보지 않는다 | 학습에 없던 모자 영상 3개 중 1개만 고쳐졌다. 채택하지 않음 |
| TensorRT INT8 | FP16보다 빠르다 | 4.3 ms 대 4.0 ms로 더 느렸고 mAP50만 0.003 내려갔다 |

초기 JSON 프롬프트에서 1,608건 중 1,587건(98.7%)이 `hard_hat`이었다. 같은 모델과 동일한 크롭 200개로 비교하니 JSON 방식의 정확도는 0.49, Yes/No 방식은 0.78이었다. 질문 문구와 출력 형식이 함께 바뀌어 첫 선택지의 영향만 따로 확인할 수는 없다.

## 알려진 한계

<p align="center">
  <img src="docs/assets/cap_as_helmet.jpg" width="860" alt="야구모자, 비니, 위생모를 쓴 사람이 초록 상자(착용)로 표시된 네 장면. 맨머리인 사람만 빨간 상자로 표시된다">
</p>

- **일반 모자 오인.** 안전모가 없는 영상 6개에서 0.5초 간격으로 추출한 139프레임의 머리 박스 180개 중 157개(87.2%)를 착용으로 판정했다. 같은 사람의 반복 관측과 맨머리도 포함된다.
- 테스트셋 점수(mAP50 0.92)로는 보이지 않던 문제다. 테스트셋에도 모자 쓴 사람이 드물기 때문으로 보인다.
- 컨테이너 성능 수치는 Mac의 Docker 기준이다. Jetson 같은 실제 엣지 장치에서는 재지 못했다.
- 시연용 구성이다. 브로커에 인증과 암호화가 없고, 카메라는 1대, 저장소는 SQLite 파일 하나다.
- Kubernetes, DeepStream, GStreamer는 다루지 않았다.

## 실행

샘플 영상 [site1](docs/samples.md) → `samples/site1.mp4` · [ONNX](weights/best.onnx) · [Dashboard](http://localhost:8000)

```bash
docker compose up -d --build
docker compose ps
```

서비스가 실행 중일 때 별도로 검사한다. 통합 검사는 API와 탐지기를 중단하고 재시작하므로 로컬 시연 환경에서만 실행한다.

```bash
python -m pip install grpcio-tools "paho-mqtt>=2.0" opencv-python numpy onnxruntime pytest
bash tools/gen_proto.sh
python -m pytest -q tests
python tools/smoke_test.py --video samples/site1.mp4
```

종료

```bash
docker compose down
```

> `docker compose down -v`는 저장된 이벤트까지 삭제한다.

학습과 평가 재현은 별도 Python 3.12 환경에서 진행한다. 예시 경로를 압축 해제한 데이터 경로로 바꾼다.

```bash
python -m pip install -r requirements.txt
python data/voc2yolo.py --src /path/to/kaggle-hardhat --dst datasets/hardhat --drop person --seed 42   # 학습 4,000 / 검증 500 / 테스트 500
```

**A. 이 README의 수치 재현.** 저장소의 `weights/best.pt` 와 테스트셋을 쓴다. 결과는 `runs/recheck/` 에 따로 저장하므로 `docs/eval/` 의 원본을 덮어쓰지 않는다.

```bash
python train/evaluate.py --weights weights/best.pt --data datasets/hardhat/hardhat.yaml --out runs/recheck/test
python tools/threshold_sweep.py --weights weights/best.pt --data datasets/hardhat/hardhat.yaml --split test \
  --out runs/recheck/test_threshold.json --plot runs/recheck/test_threshold.png
```

**B. 다음 운영 임계값 탐색.** 검증셋에서 고른다. 이 README의 수치와는 다른 실험이고, 고른 임계값의 최종 성능은 아직 쓰지 않은 새 평가셋에서 확인해야 한다.

```bash
python tools/threshold_sweep.py --weights weights/best.pt --data datasets/hardhat/hardhat.yaml --split val \
  --out runs/recheck/val_threshold.json --plot runs/recheck/val_threshold.png
```

**처음부터 다시 학습.** 설정은 같지만 학습에는 무작위성이 있어, 저장소의 가중치와 똑같은 숫자가 나온다고 보장할 수 없다.

```bash
python train/train.py --data datasets/hardhat/hardhat.yaml --epochs 80 --batch 16 --imgsz 640 \
  --project "$PWD/runs" --name y11n_hardhat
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

- 데이터: [Hard Hat Detection](https://www.kaggle.com/datasets/andrewmvd/hard-hat-detection) (Kaggle) 5,000장. 학습 4,000 / 검증 500 / 테스트 500
- 시연 영상: Pexels. 목록은 [docs/samples.md](docs/samples.md)
- 아키텍처 그림은 [stack-diagram](https://github.com/caru-ini/stack-diagram), 설계 그림은 [diagram-design](https://github.com/cathrynlavery/diagram-design)으로 그렸다. 로고는 각 프로젝트의 공식 저장소에서 가져왔고 상표는 각 소유자의 것이다.
