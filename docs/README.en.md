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

The pipeline analyzes camera video on the edge device itself, finds people who are not wearing a hard hat, and alerts once per person. It covers model training, inference optimization, a real-time pipeline, and container deployment, and each stage is checked with numbers. Problems that remain unsolved and attempts that did not work are written down as they are.

<p align="center">
  <img src="assets/hero.gif" width="860" alt="Live detection. Workers with hard hats get green boxes, a worker in a plain cap gets a red box, and the bar at the top turns red as the alert fires">
</p>

This is the actual output on a Mac mini with no GPU, processing 1080p video at 28 FPS. Green means hard hat, red means no hard hat. The worker in a cap on the left is caught as "no hard hat" and the alert fires. His label also flips to "hard hat" on some frames, which is the [unsolved problem](#known-limitations) described below.

## Highlights

- **Real time without a GPU.** 1080p RTSP at 28 FPS on a Mac mini CPU, 19 ms from frame received to decision.
- **2.6x faster inference, same accuracy.** PyTorch 10.6 ms → TensorRT FP16 4.0 ms on a Tesla T4. mAP50 goes from 0.923 to 0.922.
- **A threshold that misses less.** A separate threshold for the no-hard-hat class cuts misses from 67 to 56. The cost is false alarms going from 91 to 138.
- **One alert per person.** Tracking people across frames cuts alerts for one person from 6 to 1 in 60 seconds.
- **One command brings up everything.** `docker compose up` starts 5 containers and passes 11 automated checks. Tuning inference threads in the container took it from 19 to 30 FPS on a quarter of the CPU.
- **Unsolved.** Baseball caps and beanies are judged as hard hats (157 of 180). Re-checking with a VLM and retraining with extra data were both tried, and neither fixed it.

## Why this exists

- **Site accidents are not going down.** In South Korea, 605 workers died in accidents subject to investigation in 2025, more than the year before, and 286 of them were in construction. Falls are the leading cause. (Ministry of Employment and Labor, announced March 2026)
- **Cameras exist, but nobody can watch them all.** About 50 cameras per operator is the suggested load, yet one operator is sometimes responsible for hundreds. (Korean smart-city technology report)
- **A single-rule alarm loses trust (hypothesis).** If "no hard hat" alone raises an alarm, someone in the break area triggers it too. As false alarms pile up, operators stop reacting and miss the real one.

So the question here is not "detect better" but **"produce alerts an operator can trust."** These were the three success criteria set at the start, and where they stand.

| Criterion | So far |
|---|---|
| Don't miss | Catches 524 of 580 no-hard-hat heads in the test set (recall 0.90). But a person in a plain cap is missed |
| Fewer false alarms | Repeat alerts for the same person went from 6 to 1. Filtering false alarms with a VLM failed |
| Runs on site | 1080p at 28 FPS without a GPU, 19 ms to decision. Not measured on a real edge device such as a Jetson |

The original idea also had a stage where a VLM reads the place and the task to grade risk (near an opening: urgent, break area: ignore). The VLM did not help as a "second opinion on the detection," and its use for reading context has not been tested yet. What is in this repository is the part in front of it.

## Architecture

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/architecture-dark.png">
  <img src="assets/architecture.png" alt="Architecture: a CCTV camera sends RTSP video to the detector container on the edge device, which decodes it with OpenCV, runs YOLO11n on ONNX Runtime, applies tracking and the alert rule, and publishes events over MQTT with Protobuf to a Mosquitto broker. A FastAPI server stores them in SQLite and serves the operator's browser. The model was trained with Ultralytics YOLO, exported to ONNX, and TensorRT FP16 was benchmarked on a T4" width="100%">
</picture>

Blue solid lines are the path from a frame to the operator, gray solid lines are calls inside the server, and dashed lines are offline work (training, export, benchmarking).

- **The edge device** runs only the detector. Inference happens in the same process to keep latency low, and the runtime image contains no PyTorch (ONNX Runtime only, 614 MB).
- **The server** receives events over MQTT, stores them, and shows them. The message format between edge and server is defined once in `proto/esv.proto`.
- **The gRPC inference server** is for clients that have no compute of their own. The [measurement below](#moving-inference-to-a-server) shows why it is not on the real-time path.

## How it recognizes

### 1. From one frame to an alert

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/design_pipeline-dark.png">
  <img src="assets/design_pipeline.png" alt="Five steps: receive (RTSP, newest frame only), detect (letterbox to 640x640, YOLO11n), threshold (no-helmet at least 0.10, helmet at least 0.25), track (same person if IoU is at least 0.3, forgotten after 3 seconds unseen), alert (seen in 5 frames, once per person)" width="100%">
</picture>

Here is how one real frame changes at each step (generated by `tools/readme_steps.py`).

<table>
  <tr>
    <td width="50%" align="center"><img src="assets/steps/1_frame.jpg" width="100%" alt="Frame received from the camera"><br><b>① Frame received</b> · 1920×1080</td>
    <td width="50%" align="center"><img src="assets/steps/2_model_input.jpg" width="56%" alt="640x640 model input"><br><b>② Model input</b> · 640×640, aspect ratio kept, gray padding</td>
  </tr>
  <tr>
    <td align="center"><img src="assets/steps/3_model_output.jpg" width="100%" alt="Seven candidate boxes from the model"><br><b>③ Seven candidates from the model</b> · not judged yet</td>
    <td align="center"><img src="assets/steps/4_decision.jpg" width="100%" alt="Final decision after thresholds and tracking"><br><b>④ Decision</b> · 6 kept, 1 person alerted</td>
  </tr>
</table>

In ③ the `helmet 0.11` candidate on the right is below the hard-hat threshold (0.25) and is gone in ④. The person on the left stays as `head` (no hard hat) at 0.61, and the alert fires on this frame, the fifth in which he was seen. The no-hard-hat threshold is set low at 0.10 because a miss costs more than a false alarm.

### 2. When it alerts

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/design_lifecycle-dark.png">
  <img src="assets/design_lifecycle.png" alt="State machine: a new no-hard-hat box becomes a candidate, becomes alerted on the fifth frame and publishes an event, is alerted again if still there after 60 seconds, and expires after 3 seconds unseen" width="100%">
</picture>

Alerting on a single frame fires on momentary false detections, and alerting on every frame keeps firing for the same person. So each person has a state. A person must be seen in five frames before an alert, and is not alerted again for 60 seconds. Tracking is a simple IoU match that assumes a fixed camera and slow movement.

### 3. How the alert reaches the operator

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/design_delivery-dark.png">
  <img src="assets/design_delivery.png" alt="Sequence: the detector publishes an event to the broker with QoS 1 and gets an acknowledgement. The broker delivers it to the API server, which stores it once by event id and acknowledges. The dashboard asks the server every 2 seconds and receives the alert with its snapshot" width="100%">
</picture>

An alert must not be lost and must not show up twice. MQTT QoS 1 delivers "at least once," so duplicates can happen, and the server stores each event once by `event_id`. Below is the dashboard of the running system: an empty screen, the detector starts, and the first alert arrives.

<p align="center">
  <img src="assets/dashboard.gif" width="760" alt="Dashboard. The first no-hard-hat alert card appears with its snapshot on an empty screen and the camera status turns online">
</p>

With the system running, the behavior this design promises is checked automatically (`tools/smoke_test.py`, 11 checks pass).

| Situation | Result |
|---|---|
| The same event is delivered twice | Stored once |
| An event happens while the server is down | The server receives it after it comes back |
| The detector is killed | The broker announces it offline 0.1 s later (Last Will) |
| A corrupt message arrives | Ignored, keeps running |

## What got better

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/chart_improvements-dark.png">
  <img src="assets/chart_improvements.png" alt="Before and after: inference time 10.6 to 4.0 ms, missed heads 67 to 56, false alarms 91 to 138 (the cost), alerts for one person 6 to 1, container throughput 19.4 to 29.6 FPS, CPU cores 12.8 to 3.4" width="100%">
</picture>

Gray is before, blue is after. The third panel (false alarms) got worse. It is there so the cost of lowering the threshold is not hidden.

### Inference optimization: PyTorch → ONNX → TensorRT

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/chart_tensorrt-dark.png">
  <img src="assets/chart_tensorrt.png" alt="Time per frame on a Tesla T4: PyTorch 10.64, ONNX Runtime 6.55, TensorRT FP32 5.70, FP16 4.04, INT8 4.32 ms. mAP50 stays between 0.9232 and 0.9187" width="100%">
</picture>

- TensorRT FP16 is 2.6x faster end to end and 5x faster for the model alone. mAP50 drops by 0.002.
- INT8 was not faster than FP16 for this model and only lost a little accuracy, so it was not adopted.
- With inference down to 1.6 ms, pre- and post-processing (2.4 ms) is now more than half of the total. The next bottleneck is outside the model.

### The no-hard-hat threshold: misses against false alarms

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/chart_threshold-dark.png">
  <img src="assets/chart_threshold.png" alt="Misses and false alarms by threshold: 49 and 190 at 0.05, 56 and 138 at 0.10, 67 and 91 at 0.25, 96 and 48 at 0.50" width="100%">
</picture>

Counted on the 500-image test set (580 no-hard-hat heads) at each threshold. I chose 0.10 over the default 0.25: 11 fewer misses for 47 more false alarms. The plan to filter those extra false alarms with a VLM [did not work](#what-did-not-work).

### In a container, fewer inference threads were faster

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/chart_threads-dark.png">
  <img src="assets/chart_threads.png" alt="Container pipeline by thread setting: the default of 12 threads gives 19.4 FPS, 63.6 ms and 12.8 cores; 4 threads give 29.6 FPS, 33.4 ms and 3.4 cores" width="100%">
</picture>

- On the first container run the detector used more than 10 CPU cores and reached only 11 FPS. The inference engine by default creates one thread per core and keeps them spinning on the CPU while idle. Even after removing the load from the fake camera, which was re-encoding 4K video in the same VM, the default stayed at 19 FPS.
- I ran 1, 2, 4, 6 and 8 threads and chose 4 by a rule fixed before measuring (lowest CPU among settings within 97% of the best FPS).
- Run directly on the same Mac, one thread takes 17 ms, but inside the container (a Linux VM) it takes 72 ms. I have not found the cause. So this chart only describes the demo on Docker for Mac and says nothing about a real edge device.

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
| Asking a VLM (Qwen2.5-VL-3B on vLLM) "is this a hard hat?" again | Filters false alarms | Removed 64 false alarms at the cost of 89 correct alerts. Recall 0.902 → 0.748 |
| Retraining with auto-labeled cap videos | Stops seeing caps as hard hats | Fixed 1 of 3 unseen cap videos. Not adopted |
| TensorRT INT8 | Faster than FP16 | Slower (4.3 ms against 4.0 ms), and mAP50 dropped by 0.003 |

The VLM experiment taught one more thing. On the first try the VLM answered "hard hat" for 99% of cases. The cause was the prompt, not the model or the resolution. When the answer format listed the options, the small model copied the first one, and changing only the format took accuracy from 0.49 to 0.78 ([E07](experiments.md)).

## Known limitations

<p align="center">
  <img src="assets/cap_as_helmet.jpg" width="860" alt="Four scenes where people in a baseball cap, a beanie or a hair net get a green box (hard hat). Only a bare head gets a red box">
</p>

- **Plain caps are judged as hard hats.** In 6 work videos with no hard hats at all, 157 of 180 detected heads (87%) were called "hard hat" with confidence between 0.84 and 0.87. A "hard hat" verdict raises no alert, so a person in a cap is missed.
- The test score (mAP50 0.92) did not show this. The test set also has few people in caps, which is probably why.
- Container performance numbers are for Docker on a Mac. Nothing was measured on a real edge device such as a Jetson.
- This is a demo setup. The broker has no authentication or encryption, there is one camera, and storage is a single SQLite file.
- Kubernetes, DeepStream and GStreamer are not covered.

## Run it

Put one sample video at `samples/site1.mp4`. No training is needed: the repository ships `weights/best.onnx`.

```bash
docker compose up -d --build        # dashboard at http://localhost:8000
docker compose down -v
```

Checks and training:

```bash
pip install grpcio-tools "paho-mqtt>=2.0" && bash tools/gen_proto.sh
python tools/smoke_test.py --video samples/site1.mp4          # 11 checks against the running system

pip install -r requirements.txt                                 # training and evaluation
python data/voc2yolo.py --src <kaggle-hardhat> --dst datasets/hardhat
python train/train.py --data datasets/hardhat/hardhat.yaml
python train/evaluate.py --weights runs/y11n_hardhat/weights/best.pt --data datasets/hardhat/hardhat.yaml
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

- Data: [Hard Hat Detection](https://www.kaggle.com/datasets/andrewmvd/hard-hat-detection) (Kaggle, CC0), 5,000 images split 4,000 / 500 / 500 for train, validation and test
- Demo videos: Pexels, listed in [samples.md](samples.md)
- The architecture figure was drawn with [stack-diagram](https://github.com/caru-ini/stack-diagram) and the design figures with [diagram-design](https://github.com/cathrynlavery/diagram-design). Logos come from each project's official repository and the trademarks belong to their owners.
