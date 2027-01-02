<div align="center">

<h1>edge-safety-vision</h1>

An edge vision pipeline that finds workers without a hard hat on industrial CCTV in real time and alerts the operator.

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

**English** | [한국어](../README.md) | [日本語](README.ja.md) | [简体中文](README.zh-CN.md)

</div>

The pipeline analyzes CCTV video on the edge and tracks uncovered heads to reduce repeated alerts. It documents measurements from training through deployment and unresolved failures.

<p align="center">
  <img src="assets/hero.gif" width="860" alt="Demo on a local MP4 file. Workers with hard hats get green boxes, a worker in a plain cap gets a red box, and the bar at the top turns red when an alert event is raised">
</p>

The demo uses a local 1080p MP4 on the Mac mini CPU (27.9 FPS). Green means hard hat, red means no hard hat. The worker’s cap on the left is sometimes mistaken for a hard hat. RTSP was benchmarked separately. [MP4](assets/src/hero_summary.json) · [RTSP](stream/site1_track/summary.json)

## Highlights

Latency runs from receipt of a decoded frame to detection. It excludes camera encoding, network transit, decoder buffering, tracking, MQTT delivery and dashboard refresh.

- **Real-time CPU processing.** Three 1080p RTSP clips ran at 22.9–28.3 FPS on a Mac mini. Median time from frame receipt to detection was 18.9 ms on site1.
- **2.6× faster inference pipeline.** On a Tesla T4, switching from PyTorch to TensorRT FP16 cut latency by 62% (10.64 → 4.04 ms). mAP50 fell by 0.0017 (0.9232 → 0.9215).
- **16.4% fewer misses.** Lowering the no-hard-hat threshold from 0.25 to 0.10 reduced false negatives from 67 to 56 and increased false positives from 91 to 138.
- **Fewer repeat alerts.** Over the same 60 seconds of site1, a 10-second cooldown produced 6 alerts and tracking produced 1.
- **52.6% higher container throughput.** With re-encoding disabled, tuning ONNX Runtime threads and spinning raised throughput from 19.4 to 29.6 FPS and cut detector CPU usage by 73.8%.
- **Service checks.** Docker Compose starts five services. Separate runs passed 16 unit tests and 11 integration checks. [smoke.json](service/smoke.json)
- **Open problem.** VLM review and additional training did not resolve confusion between caps and hard hats.

## Why this exists

- In South Korea, fatalities in work accidents subject to investigation rose from 589 in 2024 to 605 in 2025, including 286 in construction. [Preliminary statistics · 2026-03](https://eiec.kdi.re.kr/policy/materialView.do?num=278730)
- **Cameras exist, but nobody can watch them all.** About 50 cameras per operator is the suggested load, yet one operator is sometimes responsible for hundreds. (Korean smart-city technology report) [Smart City Korea](https://smartcity.go.kr/2024/12/13/지능형선별관제시스템/)
- **A single-rule alarm loses trust (hypothesis).** If "no hard hat" alone raises an alarm, someone in the break area triggers it too. As false alarms pile up, operators stop reacting and miss the real one.

So the question here is not "detect better" but **"produce alerts an operator can trust."** These were the three success criteria set at the start, and where they stand.

| Criterion | So far |
|---|---|
| Detect missing hard hats | 524 of 580 ground-truth boxes detected (recall 0.903) |
| Reduce repeats | 6 → 1 on site1. Operator false alert rate unmeasured |
| Real-time processing | Mac mini CPU 22.9–28.3 FPS. Jetson untested |

The original idea also had a stage where a VLM reads the place and the task to grade risk (near an opening: urgent, break area: ignore). The VLM did not help as a "second opinion on the detection," and its use for reading context has not been tested yet. What is in this repository is the part in front of it.

## Architecture

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/architecture-dark.png">
  <img src="assets/architecture.png" alt="Architecture: a CCTV camera sends RTSP video to the detector container on the edge device, which decodes it with OpenCV, runs YOLO11n on ONNX Runtime, applies IoU tracking and the alert rules (60 s cooldown per track), and publishes events over MQTT to a Mosquitto broker. Events are Protobuf at QoS 1; status reports are JSON at QoS 0. A FastAPI server stores events in SQLite and serves the operator's browser. The gRPC inference server handles separate requests. The model was trained with Ultralytics YOLO, exported to ONNX (opset 18), and TensorRT FP16 was benchmarked on a T4" width="100%">
</picture>

Blue solid lines are the path from a frame to the operator, gray solid lines are calls inside the server, and dashed lines are offline work (training, export, benchmarking).

- **The edge device** runs only the detector. Inference happens in the same process to keep latency low, and the runtime image contains no PyTorch (ONNX Runtime only, 614 MB).
- **The server** stores and displays MQTT events. Detection events and the gRPC API use Protobuf. Status reports use JSON at QoS 0 and the Last Will uses JSON at QoS 1.
- **The gRPC inference server** is for clients that have no compute of their own. The [measurement below](#moving-inference-to-a-server) shows why it is not on the real-time path.

## How it recognizes

### 1. From one frame to an alert

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/design_pipeline-dark.png">
  <img src="assets/design_pipeline.png" alt="Five steps: receive (RTSP, keep only the newest frame and drop late ones) → detect (letterbox to 640×640, YOLO11n on ONNX Runtime) → threshold (no hard hat 0.10, hard hat 0.25) → track (match boxes at IoU ≥ 0.3, expire after more than 3 s unseen) → alert (5 cumulative hits per track, 60 s cooldown per track)" width="100%">
</picture>

Here is how one real frame changes at each step (generated by `tools/readme_steps.py` from frame index 7 of `site1_1080p.mp4`).

<table>
  <tr>
    <td width="50%" align="center"><img src="assets/steps/1_frame.jpg" width="100%" alt="Frame received from the camera"><br><b>① Frame received</b> · 1920×1080</td>
    <td width="50%" align="center"><img src="assets/steps/2_model_input.jpg" width="56%" alt="640x640 model input"><br><b>② Model input</b> · 640×640, aspect ratio kept, gray padding</td>
  </tr>
  <tr>
    <td align="center"><img src="assets/steps/3_model_output.jpg" width="100%" alt="Seven candidate boxes after the confidence floor of 0.05 and NMS"><br><b>③ Seven candidate boxes</b> · confidence above 0.05, after NMS</td>
    <td align="center"><img src="assets/steps/4_decision.jpg" width="100%" alt="Final decision after thresholds and tracking"><br><b>④ Decision</b> · 6 kept (5 helmet, 1 head), one alert event for the no-hard-hat track</td>
  </tr>
</table>

In ③ the `helmet 0.11` candidate on the right is below the hard-hat threshold (0.25) and is gone in ④. The person on the left stays as `head` (no hard hat) at 0.61, and the first alert event is raised on this frame, the fifth hit of that track. The no-hard-hat threshold is set low at 0.10 because a miss costs more than a false positive.

### 2. When it alerts

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/design_lifecycle-dark.png">
  <img src="assets/design_lifecycle.png" alt="State machine: a new no-hard-hat box starts a track as a candidate (1 to 4 cumulative hits). The fifth hit moves it to alerted and publishes an event. A hit at least 60 seconds after the last alert sends another. After more than 3 seconds unseen the track is removed" width="100%">
</picture>

The tracker assumes a fixed camera and slow movement. It matches no-hard-hat boxes at IoU ≥ 0.3 and alerts on the fifth cumulative hit of a track. Hits need not be consecutive, and a missed frame does not reset the count while the track is alive. A track alerts again when it is matched at least 60 seconds after its last alert. After more than 3 seconds unseen it expires. There is no re-identification, so the same person can come back as a new track and trigger a new alert.

### 3. How the alert reaches the operator

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/design_delivery-dark.png">
  <img src="assets/design_delivery.png" alt="Sequence: the detector publishes an event as Protobuf to the broker with QoS 1 and gets a PUBACK. The broker delivers it to the API server, which stores it once by event_id and then acknowledges. Every 2 seconds the dashboard requests /health, /api/cameras and /api/events?limit=30 in parallel and receives JSON; for an event that has a snapshot it requests /api/events/{event_id}/snapshot separately and receives a JPEG" width="100%">
</picture>

SQLite deduplicates MQTT QoS 1 events by `event_id`. Recovery was tested with the API offline while the broker and subscription session stayed active. Lossless delivery across broker restarts or publish failures is unverified. Every 2 seconds the dashboard requests `/health`, `/api/cameras` and `/api/events?limit=30` in parallel, and it fetches each snapshot separately from `/api/events/{event_id}/snapshot`.

<p align="center">
  <img src="assets/dashboard.gif" width="760" alt="Dashboard. The first no-hard-hat alert card appears with its snapshot on an empty screen and the camera status turns online">
</p>

With the system running, the behavior this design promises is checked automatically (`tools/smoke_test.py`, 11 checks pass).

| Situation | Result |
|---|---|
| The same event is delivered twice | Stored once |
| API stopped while broker remained online | Event received on API restart |
| The detector is killed | The broker announces it offline 0.1 s later (Last Will) |
| A corrupt message arrives | Ignored, keeps running |

## What got better

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/chart_improvements-dark.png">
  <img src="assets/chart_improvements.png" alt="Six before-and-after panels: T4 prediction pipeline latency p50 10.64 → 4.04 ms · false negatives 67 → 56 · false positives 91 → 138 (orange, the cost of the lower threshold) · alerts during 60 s of site1 6 → 1 · container throughput 19.4 → 29.6 FPS · detector container CPU 12.8 → 3.4 cores" width="100%">
</picture>

Gray shows the baseline and blue the new setting. The orange bar in the third panel is a result that got worse: false positive boxes before tracking, the cost of the lower threshold. The fourth counts alerts during the same 60 seconds of site1.

### Inference optimization: PyTorch → ONNX → TensorRT

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/chart_tensorrt-dark.png">
  <img src="assets/chart_tensorrt.png" alt="Time per frame on a Tesla T4: PyTorch 10.64, ONNX Runtime 6.55, TensorRT FP32 5.70, FP16 4.04, INT8 4.32 ms. mAP50 stays between 0.9232 and 0.9187" width="100%">
</picture>

- TensorRT FP16 sped up the full prediction pipeline by 2.6× and model inference alone by about 5×.
- INT8 was not faster than FP16 for this model and only lost a little accuracy, so it was not adopted.
- Inference took 1.61 ms. Median preprocessing and postprocessing took 1.11 and 0.96 ms. Work outside the model, including other overhead, accounted for more than half the latency.

### The no-hard-hat threshold: misses against false positives

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/chart_threshold-dark.png">
  <img src="assets/chart_threshold.png" alt="False negatives and false positives by no-hard-hat threshold, an exploratory sweep on 500 test images, counted in boxes before tracking: 49 and 190 at 0.05, 56 and 138 at 0.10, 67 and 91 at 0.25, 96 and 48 at 0.50" width="100%">
</picture>

The sweep used 580 labeled no-hard-hat boxes in 500 test images. Moving from 0.25 to 0.10 avoided 11 misses and added 47 false positive boxes before tracking and deduplication. Selecting the threshold on this test set limits its independence as a measure of generalization. Future runs should tune on validation data and evaluate on a fresh holdout.

### In a container, fewer inference threads were faster

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/chart_threads-dark.png">
  <img src="assets/chart_threads.png" alt="Throughput, latency and CPU of the container pipeline by thread setting, on Docker for macOS (Linux VM, 12 vCPUs) with pre-encoded 1080p 30 FPS H.264: the default of 12 threads with spin on gives 19.4 FPS, 63.6 ms, 12.8 cores; 4 threads with spin off gives 29.6 FPS, 33.4 ms, 3.4 cores; 1 thread gives 13.4 FPS, 90.9 ms" width="100%">
</picture>

- On the first container run the detector used more than 10 CPU cores and reached only 11 FPS. The inference engine by default creates one thread per core and keeps them spinning on the CPU while idle. Even after removing the load from the fake camera, which was re-encoding 4K video in the same VM, the default stayed at 19 FPS.
- I ran 1, 2, 4, 6 and 8 threads and chose 4 by a rule fixed before measuring (lowest CPU among settings within 97% of the best FPS).
- Conditions for the chart above: Docker for macOS (Linux VM, 12 vCPUs), with pre-encoded 1080p 30 FPS H.264 served over RTSP. For each setting the detector was restarted and measured for 30 seconds starting 15 seconds later. Throughput is frames processed in that window. Latency is the p50 from frame receipt to detection completion, computed over the most recent frames (up to 300) at the end of the window. CPU is the mean of three `docker stats` samples of the detector container.
- In a separate single-frame benchmark that times only the detector call, including preprocessing, inference and postprocessing (`tools/bench_threads.py`), the p50 of one detector call with one thread was 17.45 ms run directly on the Mac and 72.20 ms inside the container (a Linux VM). That is a different experiment from the 90.9 ms one-thread value in the chart above, which is measured from RTSP frame receipt to detection completion. I have not found the cause of the gap between the two environments. So this chart only describes the demo on Docker for Mac and says nothing about a real edge device.

The default Compose camera re-encodes video. To match the benchmark input, use this instead of the default startup command (requires ffmpeg).

```bash
bash tools/prep_sample.sh samples/site1.mp4
CAMERA_CONFIG=./docker/mediamtx.copy.yml SAMPLE="$PWD/samples/site1_1080p.mp4" docker compose up -d --build
```

### Moving inference to a server

| Method (200 frames at 1080p, same machine) | p50 per frame | Payload | Agreement with in-process results |
|---|---|---|---|
| Inference in the same process | 15.2 ms | - | baseline |
| gRPC, 1080p sent as is | 23.8 ms | 649 KB | 98.3% |
| gRPC, resized to 640 wide | 17.3 ms | 99 KB | 93.8% |

Most of the extra cost is JPEG encoding and decoding (about 10 ms). Message packing and transport took 0.6 ms. Sending smaller frames is faster but changes 6% of the detections. That is why the real-time path runs inference in the same process.

Full tables and interpretation are in [results](results.md), and the process and conditions are in the [experiment log E01 to E09](experiments.md) (both in Korean).

## What did not work

| Attempt | Expectation | Result |
|---|---|---|
| Qwen2.5-VL-3B (vLLM) review | Reduce false positives | Removed 64 false positives and 89 true positives. Recall 0.902 → 0.748 |
| Retraining with auto-labeled cap videos | Stops seeing caps as hard hats | Fixed 1 of 3 unseen cap videos. Not adopted |
| TensorRT INT8 | Faster than FP16 | Slower (4.3 ms against 4.0 ms), and mAP50 dropped by 0.003 |

The initial JSON prompt returned `hard_hat` in 1,587 of 1,608 cases (98.7%). On the same 200 crops with the same model, accuracy was 0.49 for JSON and 0.78 for yes/no. Both wording and output format changed, so the effect of option order remains unproven.

## Known limitations

<p align="center">
  <img src="assets/cap_as_helmet.jpg" width="860" alt="Four scenes where people in a baseball cap, a beanie or a hair net get a green box (hard hat). Only a bare head gets a red box">
</p>

- **Caps mistaken for hard hats.** In 139 frames sampled every 0.5 seconds from six clips without hard hats, 157 of 180 head boxes (87.2%) were classified as hard hats. The count includes repeated observations and bare heads.
- The test score (mAP50 0.92) did not show this. The test set also has few people in caps, which is probably why.
- Container performance numbers are for Docker on a Mac. Nothing was measured on a real edge device such as a Jetson.
- This is a demo setup. The broker has no authentication or encryption, there is one camera, and storage is a single SQLite file.
- Kubernetes, DeepStream and GStreamer are not covered.

## Run it

Sample video [site1](samples.md) → `samples/site1.mp4` · [ONNX](../weights/best.onnx) · [Dashboard](http://localhost:8000)

```bash
docker compose up -d --build
docker compose ps
```

Run checks separately with services running. Use a local demo environment because the integration checks stop and restart the API and detector.

```bash
python -m pip install grpcio-tools "paho-mqtt>=2.0" opencv-python numpy onnxruntime pytest
bash tools/gen_proto.sh
python -m pytest -q tests
python tools/smoke_test.py --video samples/site1.mp4
```

Shutdown

```bash
docker compose down
```

> `docker compose down -v` also deletes saved events.

For training and evaluation, use a separate Python 3.12 environment. Replace the example path with the extracted dataset directory.

```bash
python -m pip install -r requirements.txt
python data/voc2yolo.py --src /path/to/kaggle-hardhat --dst datasets/hardhat --drop person --seed 42   # train 4,000 / val 500 / test 500
```

**A. Reproduce the numbers in this README.** Uses the `weights/best.pt` in this repository and the test split. Results go to `runs/recheck/`, so the originals in `docs/eval/` are not overwritten.

```bash
python train/evaluate.py --weights weights/best.pt --data datasets/hardhat/hardhat.yaml --out runs/recheck/test
python tools/threshold_sweep.py --weights weights/best.pt --data datasets/hardhat/hardhat.yaml --split test \
  --out runs/recheck/test_threshold.json --plot runs/recheck/test_threshold.png
```

**B. Search for the next operating threshold.** Choose it on the validation split. This is a different experiment from the numbers in this README, and the final performance of the chosen threshold needs a new evaluation set that has not been used yet.

```bash
python tools/threshold_sweep.py --weights weights/best.pt --data datasets/hardhat/hardhat.yaml --split val \
  --out runs/recheck/val_threshold.json --plot runs/recheck/val_threshold.png
```

**Retrain from scratch.** The settings are the same, but training is not deterministic, so the results are not guaranteed to match the weights in this repository exactly.

```bash
python train/train.py --data datasets/hardhat/hardhat.yaml --epochs 80 --batch 16 --imgsz 640 \
  --project "$PWD/runs" --name y11n_hardhat
```

```
data/       dataset conversion and split, video-level weak labels
train/      training, evaluation, error extraction
optimize/   ONNX and TensorRT export, benchmarks
stream/     RTSP in → inference → tracking → events
proto/      gRPC API and MQTT event schema (Protobuf)
service/    ONNX Runtime detector, gRPC inference server, API and dashboard
vlm/        VLM re-check experiment
docker/     MQTT broker and fake camera configuration
tests/      unit tests (a fake ONNX model stands in for real weights)
tools/      measurement, checks, figure generation
docs/       results, experiment log, diagram sources
```

## Documents

- [Results](results.md): tables and interpretation behind the numbers above (Korean)
- [Experiment log](experiments.md): E01 to E09, with conditions, failed attempts and my own mistakes (Korean)
- [Diagram sources](diagrams): how to redraw them and where the icons come from (Korean)
- [Sample video sources](samples.md) (Korean)

## Credits

- Data: [Hard Hat Detection](https://www.kaggle.com/datasets/andrewmvd/hard-hat-detection) (Kaggle), 5,000 images split 4,000 / 500 / 500 for train, validation and test
- Demo videos: Pexels, listed in [samples.md](samples.md)
- The architecture figure was drawn with [stack-diagram](https://github.com/caru-ini/stack-diagram) and the design figures with [diagram-design](https://github.com/cathrynlavery/diagram-design). Logos come from each project's official repository and the trademarks belong to their owners.
