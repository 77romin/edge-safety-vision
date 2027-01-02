<div align="center">

<h1>edge-safety-vision</h1>

实时发现工业现场监控摄像头（CCTV）画面中未戴安全帽的人员，并通知监控人员的边缘视觉流水线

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

[English](README.en.md) | [한국어](../README.md) | [日本語](README.ja.md) | **简体中文**

</div>

在边缘设备上分析监控视频，跟踪未戴安全帽的人员以减少重复告警。下文记录了从训练到部署的实测结果和未解决的问题。

<p align="center">
  <img src="assets/hero.gif" width="860" alt="处理本地 MP4 的演示画面。戴安全帽的工人显示为绿色框，只戴普通帽子的工人显示为红色框，产生告警事件时画面顶部的横条变红">
</p>

演示使用 Mac mini CPU 处理本地 1080p MP4（27.9 FPS）。绿色表示佩戴，红色表示未佩戴。左侧工人的普通帽子有时会被误判为安全帽。RTSP 性能另行测量。 [MP4](assets/src/hero_summary.json) · [RTSP](stream/site1_track/summary.json)

## 要点

延迟从接收已解码帧算到检测完成，不包括相机编码、网络、解码缓冲、跟踪、MQTT 传输和看板刷新。

- **CPU 实时处理。** Mac mini 处理三段 1080p RTSP 视频的速度为 22.9–28.3 FPS。site1 从接收帧到完成检测的中位耗时为 18.9 ms。
- **推理流水线提速 2.6 倍。** 在 Tesla T4 上从 PyTorch 切换到 TensorRT FP16，延迟降低 62%（10.64 → 4.04 ms），mAP50 下降 0.0017（0.9232 → 0.9215）。
- **漏检减少 16.4%。** 未佩戴阈值从 0.25 降至 0.10，漏检从 67 次降至 56 次，误检从 91 次增至 138 次。
- **减少重复告警。** 在 site1 的同一段 60 秒视频中，10 秒冷却规则触发 6 次告警，跟踪规则触发 1 次。
- **容器吞吐量提升 52.6%。** 在关闭重新编码的条件下，调整 ONNX Runtime 线程数和等待策略，吞吐量从 19.4 增至 29.6 FPS，检测器 CPU 用量降低 73.8%。
- **服务验证。** Docker Compose 启动 5 个服务。单独运行的 16 项单元测试和 11 项集成检查均通过。 [smoke.json](service/smoke.json)
- **尚存局限。** VLM 复核和追加训练仍未解决普通帽子被误判为安全帽的问题。

## 为什么做这个

- 韩国纳入调查的工伤事故死亡人数从 2024 年的 589 人增至 2025 年的 605 人，其中建筑业 286 人。 [初步统计 · 2026-03](https://eiec.kdi.re.kr/policy/materialView.do?num=278730)
- **有监控摄像头，但人看不过来。** 每名监控人员适宜的监看数量被认为是 50 路，但实际上存在一人负责数百路的情况。（韩国智慧城市优秀技术资料） [Smart City Korea](https://smartcity.go.kr/2024/12/13/지능형선별관제시스템/)
- **单一规则的告警会失去信任（假设）。** 如果只凭“没有安全帽”就报警，休息区里没戴安全帽的人也会同样触发告警。误报越积越多，监控人员就会对告警麻木，从而错过真正的危险。

因此，这个项目要回答的问题不是“把检测做得更好”，而是 **“做出监控人员可以信任的告警”**。最初定下的三条成功标准和目前的结果如下。

| 成功标准 | 目前为止 |
|---|---|
| 检测未佩戴 | 检出 580 个标注框中的 524 个（召回率 0.903） |
| 减少重复告警 | site1 从 6 次降至 1 次，未测量实际告警误报率 |
| 实时处理 | Mac mini CPU 为 22.9–28.3 FPS，未测试 Jetson |

最初的构想里，还有一个由 VLM 读取场所和作业情境来划分风险等级的阶段（靠近洞口为紧急，休息区则忽略）。VLM 用于“复核检测结果”没有效果，而读取情境的用途还没有验证。现在仓库里的是它前面的那一段。

## 架构

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/architecture-dark.png">
  <img src="assets/architecture.png" alt="架构：监控摄像头通过 RTSP 发送视频，边缘设备上的检测器容器用 OpenCV 接收，用 ONNX Runtime 上的 YOLO11n 推理，经过 IoU 跟踪和告警规则（每条轨迹 60 秒的再告警间隔）后的事件通过 MQTT 发送到 Mosquitto 代理。事件为 Protobuf、QoS 1，状态上报为 JSON、QoS 0。FastAPI 服务器接收后存入 SQLite，并显示在监控人员的浏览器上。gRPC 推理服务器用于单独的请求。模型用 Ultralytics YOLO 训练并导出为 ONNX（opset 18），TensorRT FP16 在 T4 上测量" width="100%">
</picture>

蓝色实线是帧变成告警并到达监控人员的路径，灰色实线是服务器内部调用，虚线是离线工作（训练、导出、测量）。

- **边缘设备**上只放一个检测器。推理在同一进程内完成以降低延迟，运行时镜像中不包含 PyTorch（只用 ONNX Runtime，614MB）。
- **服务器**存储并展示 MQTT 事件。检测事件与 gRPC API 使用 Protobuf。状态上报使用 JSON（QoS 0），遗嘱消息使用 JSON（QoS 1）。
- **gRPC 推理服务器**面向没有计算资源的客户端。没有把它放进实时路径的原因见[下面的测量](#把推理拆到服务器上会怎样)。

## 如何识别

### 1. 一帧画面如何变成告警

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/design_pipeline-dark.png">
  <img src="assets/design_pipeline.png" alt="五个步骤：接收（RTSP，只保留最新帧，丢弃积压帧）→ 检测（缩放到 640×640，YOLO11n，ONNX Runtime）→ 阈值（未戴 0.10，已戴 0.25）→ 跟踪（以 IoU ≥ 0.3 匹配，超过 3 秒未检测到则失效）→ 告警（每条轨迹累计 5 次，同一轨迹间隔 60 秒）" width="100%">
</picture>

下面是一帧真实画面在每个步骤中的变化（由 `tools/readme_steps.py` 用 `site1_1080p.mp4` 的 frame index 7 生成的图）。

<table>
  <tr>
    <td width="50%" align="center"><img src="assets/steps/1_frame.jpg" width="100%" alt="从摄像头收到的帧"><br><b>① 收到的帧</b> · 1920×1080</td>
    <td width="50%" align="center"><img src="assets/steps/2_model_input.jpg" width="56%" alt="640x640 的模型输入"><br><b>② 模型输入</b> · 保持比例缩放到 640×640，空余部分填灰色</td>
  </tr>
  <tr>
    <td align="center"><img src="assets/steps/3_model_output.jpg" width="100%" alt="经过 confidence 0.05 下限和 NMS 后的 7 个候选框"><br><b>③ 7 个候选框</b> · confidence 大于 0.05，NMS 之后</td>
    <td align="center"><img src="assets/steps/4_decision.jpg" width="100%" alt="经过阈值和跟踪后的最终判定"><br><b>④ 判定</b> · 6 个通过（helmet 5，head 1），1 条未戴轨迹产生告警事件</td>
  </tr>
</table>

在 ③ 中，右侧的 `helmet 0.11` 候选没有达到已戴阈值（0.25），所以在 ④ 中被去掉。左侧的人以 `head`（未戴）0.61 保留下来，在这条轨迹第五次被检测到的这一帧产生第一个告警事件。把未戴阈值设得较低（0.10），是因为漏检的代价比误检更高。

### 2. 什么时候告警

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/design_lifecycle-dark.png">
  <img src="assets/design_lifecycle.png" alt="状态变化：新的未戴检测框成为轨迹的候选（累计 1 到 4 次）。第 5 次检测时进入已告警状态并发送事件。距上次告警 60 秒以上后再次检测到时再次告警。超过 3 秒未检测到则删除轨迹" width="100%">
</picture>

假设相机固定、人员移动缓慢。以 IoU ≥ 0.3 匹配未佩戴检测框，同一轨迹累计检测到 5 次即告警。无需连续，只要轨迹还在，中间漏掉的帧不会清零累计次数。同一轨迹在距上次告警 60 秒以上后再次被检测到时再次告警。超过 3 秒未检测到时轨迹失效。没有人员重识别（Re-ID），所以轨迹失效后再次出现的同一人会成为新轨迹，可能触发新告警。

### 3. 告警如何到达监控人员

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/design_delivery-dark.png">
  <img src="assets/design_delivery.png" alt="时序图：检测器以 Protobuf、QoS 1 向代理发布事件并收到 PUBACK。代理转发给 API 服务器后，服务器按 event_id 只保存一次，然后返回 PUBACK。监控面板每 2 秒并行请求 /health、/api/cameras 和 /api/events?limit=30 并收到 JSON；有画面截图的事件再单独请求 /api/events/{event_id}/snapshot 并收到 JPEG" width="100%">
</picture>

SQLite 按 `event_id` 对 MQTT QoS 1 事件去重。已验证代理和订阅会话保持有效时 API 暂停后的恢复。未验证代理重启或发布失败时能否无损传递。看板每 2 秒并行请求 `/health`、`/api/cameras` 和 `/api/events?limit=30`，画面截图则按事件从 `/api/events/{event_id}/snapshot` 单独获取。

<p align="center">
  <img src="assets/dashboard.gif" width="760" alt="监控面板。在没有告警的画面上，第一张未戴告警卡片连同画面截图出现，摄像头状态变为在线">
</p>

在系统运行的状态下，自动检查这个设计所承诺的行为（`tools/smoke_test.py`，11 项通过）。

| 情况 | 结果 |
|---|---|
| 同一事件被投递两次 | 只保存一次 |
| 代理运行时暂停 API | API 重启后收到事件 |
| 检测器被强制终止 | 0.1 秒后代理通知离线（Last Will） |
| 收到损坏的消息 | 忽略并继续运行 |

## 改进了什么

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/chart_improvements-dark.png">
  <img src="assets/chart_improvements.png" alt="调整前后六格：T4 预测流水线延迟 p50 10.64 → 4.04 ms · 漏检（FN）67 → 56 · 误检（FP）91 → 138（橙色，降低阈值的代价）· site1 60 秒区间的告警 6 → 1 · 容器处理量 19.4 → 29.6 FPS · 检测器容器 CPU 12.8 → 3.4 核" width="100%">
</picture>

灰色为调整前，蓝色为调整后。第三项的橙色是变差的结果：降低阈值的代价，即跟踪前的误检框数量增加。第四项统计 site1 同一 60 秒区间内的告警次数。

### 推理优化: PyTorch → ONNX → TensorRT

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/chart_tensorrt-dark.png">
  <img src="assets/chart_tensorrt.png" alt="Tesla T4 上每帧耗时：PyTorch 10.64、ONNX Runtime 6.55、TensorRT FP32 5.70、FP16 4.04、INT8 4.32 ms。mAP50 保持在 0.9232 到 0.9187 之间" width="100%">
</picture>

- TensorRT FP16 使整个预测流程加速至 2.6 倍，纯推理速度约为原来的 5 倍。
- INT8 在这个模型上并不比 FP16 快，只是精度略有下降，因此没有采用。
- 纯推理耗时 1.61 ms，预处理和后处理的中位耗时分别为 1.11 和 0.96 ms。包括其他开销在内的模型外操作占总延迟的一半以上。

### 未戴阈值: 漏检与误检的取舍

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/chart_threshold-dark.png">
  <img src="assets/chart_threshold.png" alt="不同未戴阈值下的漏检（FN）和误检（FP），在 500 张测试图上的探索，按跟踪前的检测框统计：0.05 时为 49 和 190，0.10 时为 56 和 138，0.25 时为 67 和 91，0.50 时为 96 和 48" width="100%">
</picture>

用 500 张测试图片中的 580 个未佩戴标注框比较阈值。从 0.25 降到 0.10 后少漏检 11 个框，多误检 47 个框。统计发生在跟踪和去重之前。由于在同一测试集上选择阈值，结果无法独立评估泛化能力。后续应在验证集选定阈值，再用全新的留出集评估。

### 在容器里，减少推理线程反而更快

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/chart_threads-dark.png">
  <img src="assets/chart_threads.png" alt="容器流水线在不同线程设置下的处理量、延迟和 CPU。Mac 上的 Docker（Linux VM，12 vCPU），预先编码的 1080p 30 FPS H.264：默认 12 线程、spin on 为 19.4 FPS、63.6 ms、12.8 核；4 线程、spin off 为 29.6 FPS、33.4 ms、3.4 核；1 线程为 13.4 FPS、90.9 ms" width="100%">
</picture>

- 第一次用容器启动时，检测器占用了 10 个以上的 CPU 核，却只有 11 FPS。原因是推理引擎默认按核心数创建线程，并且在没有任务时也占着 CPU 等待。去掉同一 VM 中模拟摄像头对 4K 视频重新编码的负载之后，默认设置也只有 19 FPS。
- 分别用 1、2、4、6、8 个线程启动并测量，按事先定好的规则（在 FPS 不低于最高值 97% 的设置中选 CPU 最低的）选了 4 个。
- 上图的条件：Mac 上的 Docker（Linux VM，12 vCPU），通过 RTSP 推送预先编码为 1080p、30 FPS 的 H.264。每种设置都重启检测器，从 15 秒后开始测量 30 秒。处理量是该区间内处理的帧数。延迟是从收到帧到检测完成的 p50，按区间结束时最近的最多 300 帧计算。CPU 是检测器容器 `docker stats` 三次采样的平均值。
- 在只测检测器单次调用（含预处理、推理和后处理）的单帧基准（`tools/bench_threads.py`）中，1 个线程时检测器单次调用的 p50，在 Mac 上直接运行为 17.45 ms，在容器（Linux VM）里为 72.20 ms。这与上图中 1 线程的 90.9 ms 不是同一个实验，后者测的是从收到 RTSP 帧到检测完成。两个环境之间差距的原因尚未确认。因此这张图只适用于在 Mac 的 Docker 上运行的演示，并不能说明真实边缘设备的性能。

默认 Compose 会重新编码视频。要复现基准测试的推流条件，请用以下命令替代默认启动命令（需要 ffmpeg）。

```bash
bash tools/prep_sample.sh samples/site1.mp4
CAMERA_CONFIG=./docker/mediamtx.copy.yml SAMPLE="$PWD/samples/site1_1080p.mp4" docker compose up -d --build
```

### 把推理拆到服务器上会怎样

| 方式（1080p 200 帧，同一台机器） | 每帧 p50 | 传输量 | 与同进程结果的一致率 |
|---|---|---|---|
| 在同一进程内推理 | 15.2 ms | - | 基准 |
| gRPC，按 1080p 原样发送 | 23.8 ms | 649 KB | 98.3% |
| gRPC，缩小到宽 640 后发送 | 17.3 ms | 99 KB | 93.8% |

额外开销大部分来自 JPEG 的压缩和解压（约 10 ms）。消息封装和传输为 0.6 ms。缩小后发送会更快，但检测结果有 6% 会不同。因此实时路径在同一进程内推理。

完整的表格和解读见[结果详情](results.md)，实验过程和条件见[实验记录 E01~E09](experiments.md)（均为韩语）。

## 没有效果的尝试

| 尝试 | 预期 | 结果 |
|---|---|---|
| Qwen2.5-VL-3B（vLLM）复核 | 减少误检 | 滤除 64 个误检框和 89 个正确检测框。召回率 0.902 → 0.748 |
| 对帽子视频自动标注后追加训练 | 不再把帽子当成安全帽 | 训练中没见过的 3 个帽子视频里只修正了 1 个。未采用 |
| TensorRT INT8 | 比 FP16 快 | 4.3 ms 对 4.0 ms，反而更慢，只有 mAP50 下降了 0.003 |

初始 JSON 提示下，1,608 个回答中有 1,587 个（98.7%）为 `hard_hat`。用同一模型和相同的 200 张裁剪图比较，JSON 准确率为 0.49，Yes/No 为 0.78。问题措辞和输出格式同时变化，无法单独确定选项顺序的影响。

## 已知局限

<p align="center">
  <img src="assets/cap_as_helmet.jpg" width="860" alt="戴棒球帽、毛线帽、卫生帽的人被显示为绿色框（已戴）的四个场景。只有光着头的人显示为红色框">
</p>

- **普通帽子误判。** 从 6 段没有安全帽的视频中每 0.5 秒取一帧，共 139 帧。180 个头部框中有 157 个（87.2%）被判为佩戴安全帽，包含同一人的重复观测和未戴任何帽子的头部。
- 这个问题从测试集分数（mAP50 0.92）上看不出来。推测是因为测试集中戴帽子的人也很少。
- 容器性能数据是在 Mac 的 Docker 上测得的。没有在 Jetson 这类真实边缘设备上测量。
- 这是演示用的配置。代理没有认证和加密，摄像头只有 1 路，存储是一个 SQLite 文件。
- 没有涉及 Kubernetes、DeepStream、GStreamer。

## 运行

示例视频 [site1](samples.md) → `samples/site1.mp4` · [ONNX](../weights/best.onnx) · [Dashboard](http://localhost:8000)

```bash
docker compose up -d --build
docker compose ps
```

服务启动后单独检查。集成检查会停止并重启 API 和检测器，请在本地演示环境中运行。

```bash
python -m pip install grpcio-tools "paho-mqtt>=2.0" opencv-python numpy onnxruntime pytest
bash tools/gen_proto.sh
python -m pytest -q tests
python tools/smoke_test.py --video samples/site1.mp4
```

停止

```bash
docker compose down
```

> `docker compose down -v` 还会删除已保存的事件。

训练和评估请使用独立的 Python 3.12 环境，并将示例路径替换为解压后的数据目录。

```bash
python -m pip install -r requirements.txt
python data/voc2yolo.py --src /path/to/kaggle-hardhat --dst datasets/hardhat --drop person --seed 42   # 训练 4,000 / 验证 500 / 测试 500
```

**A. 复现本 README 中的数值。** 使用仓库里的 `weights/best.pt` 和测试集。结果保存到 `runs/recheck/`，不会覆盖 `docs/eval/` 中的原始数据。

```bash
python train/evaluate.py --weights weights/best.pt --data datasets/hardhat/hardhat.yaml --out runs/recheck/test
python tools/threshold_sweep.py --weights weights/best.pt --data datasets/hardhat/hardhat.yaml --split test \
  --out runs/recheck/test_threshold.json --plot runs/recheck/test_threshold.png
```

**B. 搜索下一个运行阈值。** 在验证集上选择。这与本 README 中的数值不是同一个实验，所选阈值的最终性能需要用尚未使用过的新评估集确认。

```bash
python tools/threshold_sweep.py --weights weights/best.pt --data datasets/hardhat/hardhat.yaml --split val \
  --out runs/recheck/val_threshold.json --plot runs/recheck/val_threshold.png
```

**从头重新训练。** 设置相同，但训练带有随机性，不能保证得到与仓库中权重完全相同的数值。

```bash
python train/train.py --data datasets/hardhat/hardhat.yaml --epochs 80 --batch 16 --imgsz 640 \
  --project "$PWD/runs" --name y11n_hardhat
```

```
data/       数据集转换与划分，按视频生成弱标签
train/      训练、评估、错误样本提取
optimize/   ONNX、TensorRT 转换与基准测试
stream/     RTSP 接收 → 推理 → 跟踪 → 事件
proto/      gRPC API 与 MQTT 事件规范（Protobuf）
service/    ONNX Runtime 检测器、gRPC 推理服务器、API 与监控面板
vlm/        VLM 复核实验
docker/     MQTT 代理与模拟摄像头的配置
tests/      单元测试（用假的 ONNX 模型代替真实权重）
tools/      测量、检查、图片生成脚本
docs/       结果详情、实验记录、图表源文件
```

## 文档

- [结果详情](results.md): 上述数字对应的表格和解读（韩语）
- [实验记录](experiments.md): E01~E09。包括条件、失败的尝试以及我自己弄错的地方（韩语）
- [图表源文件](diagrams): 重新绘制的方法和图标来源（韩语）
- [示例视频来源](samples.md)（韩语）

## 来源

- 数据: [Hard Hat Detection](https://www.kaggle.com/datasets/andrewmvd/hard-hat-detection)（Kaggle）5,000 张。训练 4,000 / 验证 500 / 测试 500
- 演示视频: Pexels。列表见 [samples.md](samples.md)
- 架构图使用 [stack-diagram](https://github.com/caru-ini/stack-diagram) 绘制，设计图使用 [diagram-design](https://github.com/cathrynlavery/diagram-design) 绘制。Logo 取自各项目的官方仓库，商标归各自所有者所有。
