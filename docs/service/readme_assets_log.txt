== 1/4 대표 영상
[EVENT 1] 미착용 1명 · 트랙 [1] · 지연 17 ms · event_0001.jpg
{
  "source": "samples/site1_1080p.mp4",
  "weights": "best.onnx",
  "device": "auto",
  "backend": "ort",
  "reconnects": 0,
  "head_conf": 0.1,
  "min_frames": 5,
  "cooldown_s": 10.0,
  "dedupe": "track",
  "realert_s": 60.0,
  "events_if_time_rule": 1,
  "head_tracks_seen": 1,
  "seconds": 8.4,
  "processed_frames": 235,
  "dropped_frames": 0,
  "processed_fps": 27.9,
  "latency_ms_p50": 19.7,
  "latency_ms_p95": 46.3,
  "infer_ms_p50": 17.7,
  "events": 1
}
-rw-r--r--@ 1 mink  staff  1973228 Jan  2 02:24 docs/assets/src/hero.mp4
== 2/4 인식 과정 4컷
{
  "video": "site1_1080p.mp4",
  "frame_index": 7,
  "frame_size": "1920x1080",
  "alert_fired": true,
  "candidates_over_0.05": 7,
  "kept_after_thresholds": {
    "helmet": 5,
    "head": 1
  },
  "dropped_by_thresholds": 1,
  "dropped": [
    {
      "label": "helmet",
      "conf": 0.114
    }
  ],
  "thresholds": {
    "head": 0.1,
    "helmet": 0.25
  },
  "nms_iou": 0.5
}
== 3/4 관제 화면 타임랩스
 Container edge-safety-vision-api-1 Stopping 
 Container edge-safety-vision-detector-1 Stopping 
 Container edge-safety-vision-api-1 Stopped 
 Container edge-safety-vision-api-1 Removing 
 Container edge-safety-vision-api-1 Removed 
 Container edge-safety-vision-inference-1 Stopping 
 Container edge-safety-vision-detector-1 Stopped 
 Container edge-safety-vision-detector-1 Removing 
 Container edge-safety-vision-detector-1 Removed 
 Container edge-safety-vision-camera-1 Stopping 
 Container edge-safety-vision-broker-1 Stopping 
 Container edge-safety-vision-broker-1 Stopped 
 Container edge-safety-vision-broker-1 Removing 
 Container edge-safety-vision-broker-1 Removed 
 Container edge-safety-vision-inference-1 Stopped 
 Container edge-safety-vision-inference-1 Removing 
 Container edge-safety-vision-inference-1 Removed 
 Container edge-safety-vision-camera-1 Stopped 
 Container edge-safety-vision-camera-1 Removing 
 Container edge-safety-vision-camera-1 Removed 
 Network edge-safety-vision_default Removing 
 Volume edge-safety-vision_esv-data Removing 
 Volume edge-safety-vision_esv-data Removed 
 Network edge-safety-vision_default Removed 
 Image edge-safety-vision:local Building 
 Image edge-safety-vision:local Building 
#1 [internal] load local bake definitions
#1 reading from stdin 1.04kB done
#1 DONE 0.0s

#2 [inference internal] load build definition from Dockerfile
#2 transferring dockerfile: 720B done
#2 DONE 0.0s

#3 [inference internal] load metadata for docker.io/library/python:3.12-slim
#3 ...

#4 [auth] library/python:pull token for registry-1.docker.io
#4 DONE 0.0s

#3 [inference internal] load metadata for docker.io/library/python:3.12-slim
#3 DONE 1.3s

#5 [api internal] load .dockerignore
#5 transferring context: 283B done
#5 DONE 0.0s

#6 [inference  1/11] FROM docker.io/library/python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76
#6 resolve docker.io/library/python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76 done
#6 DONE 0.0s

#7 [api internal] load build context
#7 transferring context: 16.42kB done
#7 DONE 0.0s

#8 [api  2/11] WORKDIR /app
#8 CACHED

#9 [api  3/11] COPY requirements-service.txt .
#9 DONE 0.0s

#10 [api  4/11] RUN pip install -r requirements-service.txt
#10 0.742 Collecting numpy==2.6.0 (from -r requirements-service.txt (line 3))
#10 0.773   Downloading numpy-2.6.0-cp312-cp312-manylinux_2_27_aarch64.manylinux_2_28_aarch64.whl.metadata (6.8 kB)
#10 0.812 Collecting onnxruntime==1.32.0 (from -r requirements-service.txt (line 4))
#10 0.821   Downloading onnxruntime-1.32.0-cp312-cp312-manylinux_2_28_aarch64.whl.metadata (5.8 kB)
#10 0.858 Collecting opencv-python-headless==5.1.0.95 (from -r requirements-service.txt (line 5))
#10 0.867   Downloading opencv_python_headless-5.1.0.95-cp37-abi3-manylinux_2_28_aarch64.whl.metadata (20 kB)
#10 1.122 Collecting grpcio==1.86.1 (from -r requirements-service.txt (line 6))
#10 1.129   Downloading grpcio-1.86.1-cp312-cp312-manylinux2014_aarch64.manylinux_2_17_aarch64.whl.metadata (3.8 kB)
#10 1.876 Collecting grpcio-tools==1.86.1 (from -r requirements-service.txt (line 7))
#10 1.886   Downloading grpcio_tools-1.86.1-cp312-cp312-manylinux2014_aarch64.manylinux_2_17_aarch64.whl.metadata (5.3 kB)
#10 1.898 Collecting paho-mqtt==2.2.0 (from -r requirements-service.txt (line 8))
#10 1.907   Downloading paho_mqtt-2.2.0-py3-none-any.whl.metadata (24 kB)
#10 1.940 Collecting fastapi==0.170.9 (from -r requirements-service.txt (line 9))
#10 1.948   Downloading fastapi-0.170.9-py3-none-any.whl.metadata (27 kB)
#10 1.971 Collecting uvicorn==0.58.0 (from -r requirements-service.txt (line 10))
#10 1.980   Downloading uvicorn-0.58.0-py3-none-any.whl.metadata (6.8 kB)
#10 1.991 Collecting flatbuffers (from onnxruntime==1.32.0->-r requirements-service.txt (line 4))
#10 1.999   Downloading flatbuffers-26.12.11-py3-none-any.whl.metadata (937 bytes)
#10 2.012 Collecting packaging (from onnxruntime==1.32.0->-r requirements-service.txt (line 4))
#10 2.020   Downloading packaging-26.4-py3-none-any.whl.metadata (3.5 kB)
#10 2.089 Collecting protobuf>=4.25.8 (from onnxruntime==1.32.0->-r requirements-service.txt (line 4))
#10 2.096   Downloading protobuf-7.37.1-cp310-abi3-manylinux2014_aarch64.whl.metadata (587 bytes)
#10 2.110 Collecting typing-extensions~=4.12 (from grpcio==1.86.1->-r requirements-service.txt (line 6))
#10 2.118   Downloading typing_extensions-4.16.0-py3-none-any.whl.metadata (3.3 kB)
#10 2.145 Collecting starlette>=1.6.0 (from fastapi==0.170.9->-r requirements-service.txt (line 9))
#10 2.155   Downloading starlette-1.11.2-py3-none-any.whl.metadata (6.8 kB)
#10 2.172 Collecting anyio>=4.1.0 (from fastapi==0.170.9->-r requirements-service.txt (line 9))
#10 2.181   Downloading anyio-4.17.0-py3-none-any.whl.metadata (4.2 kB)
#10 2.226 Collecting pydantic>=2.9.0 (from fastapi==0.170.9->-r requirements-service.txt (line 9))
#10 2.234   Downloading pydantic-2.14.4-py3-none-any.whl.metadata (143 kB)
#10 2.265 Collecting typing-inspection>=0.4.2 (from fastapi==0.170.9->-r requirements-service.txt (line 9))
#10 2.272   Downloading typing_inspection-0.4.5-py3-none-any.whl.metadata (2.6 kB)
#10 2.284 Collecting annotated-doc>=0.0.2 (from fastapi==0.170.9->-r requirements-service.txt (line 9))
#10 2.293   Downloading annotated_doc-0.0.7-py3-none-any.whl.metadata (6.4 kB)
#10 2.308 Collecting opentelemetry-api>=1.44.0 (from fastapi==0.170.9->-r requirements-service.txt (line 9))
#10 2.316   Downloading opentelemetry_api-1.46.2-py3-none-any.whl.metadata (1.5 kB)
#10 2.327 Collecting click>=7.0 (from uvicorn==0.58.0->-r requirements-service.txt (line 10))
#10 2.335   Downloading click-8.5.1-py3-none-any.whl.metadata (2.6 kB)
#10 2.345 Collecting h11>=0.8 (from uvicorn==0.58.0->-r requirements-service.txt (line 10))
#10 2.353   Downloading h11-0.16.0-py3-none-any.whl.metadata (8.3 kB)
#10 2.364 Collecting idna>=2.8 (from anyio>=4.1.0->fastapi==0.170.9->-r requirements-service.txt (line 9))
#10 2.373   Downloading idna-3.22-py3-none-any.whl.metadata (7.2 kB)
#10 2.385 Collecting annotated-types>=0.6.0 (from pydantic>=2.9.0->fastapi==0.170.9->-r requirements-service.txt (line 9))
#10 2.392   Downloading annotated_types-0.9.0-py3-none-any.whl.metadata (15 kB)
#10 2.673 Collecting pydantic-core==2.50.5 (from pydantic>=2.9.0->fastapi==0.170.9->-r requirements-service.txt (line 9))
#10 2.680   Downloading pydantic_core-2.50.5-cp312-cp312-manylinux2014_aarch64.manylinux_2_17_aarch64.whl.metadata (6.6 kB)
#10 2.696 Downloading numpy-2.6.0-cp312-cp312-manylinux_2_27_aarch64.manylinux_2_28_aarch64.whl (15.9 MB)
#10 3.737    ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ 15.9/15.9 MB 15.4 MB/s eta 0:00:00
#10 3.747 Downloading onnxruntime-1.32.0-cp312-cp312-manylinux_2_28_aarch64.whl (23.2 MB)
#10 5.155    ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ 23.2/23.2 MB 16.5 MB/s eta 0:00:00
#10 5.165 Downloading opencv_python_headless-5.1.0.95-cp37-abi3-manylinux_2_28_aarch64.whl (40.0 MB)
#10 7.321    ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ 40.0/40.0 MB 18.6 MB/s eta 0:00:00
#10 7.333 Downloading grpcio-1.86.1-cp312-cp312-manylinux2014_aarch64.manylinux_2_17_aarch64.whl (7.1 MB)
#10 7.647    ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ 7.1/7.1 MB 22.8 MB/s eta 0:00:00
#10 7.658 Downloading grpcio_tools-1.86.1-cp312-cp312-manylinux2014_aarch64.manylinux_2_17_aarch64.whl (2.7 MB)
#10 7.845    ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ 2.7/2.7 MB 14.1 MB/s eta 0:00:00
#10 7.856 Downloading paho_mqtt-2.2.0-py3-none-any.whl (77 kB)
#10 7.867 Downloading fastapi-0.170.9-py3-none-any.whl (171 kB)
#10 7.886 Downloading uvicorn-0.58.0-py3-none-any.whl (89 kB)
#10 7.898 Downloading annotated_doc-0.0.7-py3-none-any.whl (5.3 kB)
#10 7.911 Downloading anyio-4.17.0-py3-none-any.whl (134 kB)
#10 7.921 Downloading click-8.5.1-py3-none-any.whl (126 kB)
#10 7.937 Downloading h11-0.16.0-py3-none-any.whl (37 kB)
#10 7.946 Downloading opentelemetry_api-1.46.2-py3-none-any.whl (66 kB)
#10 7.959 Downloading protobuf-7.37.1-cp310-abi3-manylinux2014_aarch64.whl (359 kB)
#10 7.978 Downloading pydantic-2.14.4-py3-none-any.whl (494 kB)
#10 8.009 Downloading pydantic_core-2.50.5-cp312-cp312-manylinux2014_aarch64.manylinux_2_17_aarch64.whl (2.1 MB)
#10 8.122    ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ 2.1/2.1 MB 19.5 MB/s eta 0:00:00
#10 8.131 Downloading starlette-1.11.2-py3-none-any.whl (81 kB)
#10 8.145 Downloading typing_extensions-4.16.0-py3-none-any.whl (45 kB)
#10 8.154 Downloading typing_inspection-0.4.5-py3-none-any.whl (14 kB)
#10 8.165 Downloading flatbuffers-26.12.11-py3-none-any.whl (30 kB)
#10 8.176 Downloading packaging-26.4-py3-none-any.whl (140 kB)
#10 8.189 Downloading annotated_types-0.9.0-py3-none-any.whl (13 kB)
#10 8.198 Downloading idna-3.22-py3-none-any.whl (70 kB)
#10 8.257 Installing collected packages: flatbuffers, typing-extensions, protobuf, paho-mqtt, packaging, numpy, idna, h11, click, annotated-types, annotated-doc, uvicorn, typing-inspection, pydantic-core, opentelemetry-api, opencv-python-headless, onnxruntime, grpcio, anyio, starlette, pydantic, grpcio-tools, fastapi
#10 10.48 Successfully installed annotated-doc-0.0.7 annotated-types-0.9.0 anyio-4.17.0 click-8.5.1 fastapi-0.170.9 flatbuffers-26.12.11 grpcio-1.86.1 grpcio-tools-1.86.1 h11-0.16.0 idna-3.22 numpy-2.6.0 onnxruntime-1.32.0 opencv-python-headless-5.1.0.95 opentelemetry-api-1.46.2 packaging-26.4 paho-mqtt-2.2.0 protobuf-7.37.1 pydantic-2.14.4 pydantic-core-2.50.5 starlette-1.11.2 typing-extensions-4.16.0 typing-inspection-0.4.5 uvicorn-0.58.0
#10 10.48 WARNING: Running pip as the 'root' user can result in broken permissions and conflicting behaviour with the system package manager, possibly rendering your system unusable. It is recommended to use a virtual environment instead: https://pip.pypa.io/warnings/venv. Use the --root-user-action option if you know what you are doing and want to suppress this warning.
#10 10.53 
#10 10.53 [notice] A new release of pip is available: 25.0.1 -> 26.3.1
#10 10.53 [notice] To update, run: pip install --upgrade pip
#10 DONE 10.6s

#11 [api  5/11] COPY proto proto
#11 DONE 0.0s

#12 [inference  6/11] COPY service service
#12 DONE 0.0s

#13 [api  7/11] COPY stream stream
#13 DONE 0.0s

#14 [api  8/11] COPY tools/gen_proto.sh tools/gen_proto.sh
#14 DONE 0.0s

#15 [api  9/11] RUN bash tools/gen_proto.sh
#15 0.172 생성 완료: service/esv_pb2.py, service/esv_pb2_grpc.py
#15 DONE 0.2s

#16 [inference 10/11] COPY weights/best.onnx weights/best.onnx
#16 DONE 0.0s

#17 [inference 11/11] RUN useradd --create-home app && mkdir -p /data && chown app /data
#17 DONE 0.1s

#18 [api] exporting to image
#18 exporting layers
#18 exporting layers 3.9s done
#18 exporting manifest sha256:253169eeb218b5af5a067fb997efcc3220831c642e5248c59d10697e41239a97 done
#18 exporting config sha256:c9a2af18a29460b934ddd7ea5bb0aeb22f526a0b3f957ec4a973a900247daba2 done
#18 exporting attestation manifest sha256:c486164d9166d03ecfc0b3f90d2c3db55cc725ea738fbded87fd99217c8e6e1c done
#18 exporting manifest list sha256:5676e92b23ef004570e0abe5751a2de1bae8a27bb6622f535a5441ed4b0f69d8 done
#18 naming to docker.io/library/edge-safety-vision:local done
#18 unpacking to docker.io/library/edge-safety-vision:local
#18 unpacking to docker.io/library/edge-safety-vision:local 1.0s done
#18 DONE 5.0s

#19 [inference] exporting to image
#19 exporting layers 3.9s done
#19 exporting manifest sha256:06ff5586d32b6f8f8f59ac556c2a1ba09170420c58c9f2284eceb0d6fe83b3d3 done
#19 exporting config sha256:5ebf01b3b1ca9a1430ba1bcec4897c7ff1fa7f63a95df9d265baccf8900597f9 done
#19 exporting attestation manifest sha256:048c4c7272da689232e81c7cf54f464ae02faf29f1d6dff70310df19f8acb03f done
#19 exporting manifest list sha256:4fe1ef0af475b9b9f6f2fe7dd7d75389cbf31d1311b1fd2e72ab4b3c1e623a2d done
#19 naming to docker.io/library/edge-safety-vision:local done
#19 unpacking to docker.io/library/edge-safety-vision:local 1.0s done
#19 DONE 4.9s

#20 [api] resolving provenance for metadata file
#20 DONE 0.0s

#21 [inference] resolving provenance for metadata file
#21 DONE 0.0s
 Image edge-safety-vision:local Built 
 Image edge-safety-vision:local Built 
 Network edge-safety-vision_default Creating 
 Volume edge-safety-vision_esv-data Creating 
 Volume edge-safety-vision_esv-data Created 
 Network edge-safety-vision_default Created 
 Container edge-safety-vision-broker-1 Creating 
 Container edge-safety-vision-inference-1 Creating 
 Container edge-safety-vision-camera-1 Creating 
 Container edge-safety-vision-camera-1 Created 
 Container edge-safety-vision-inference-1 Created 
 Container edge-safety-vision-broker-1 Created 
 Container edge-safety-vision-api-1 Creating 
 Container edge-safety-vision-api-1 Created 
 Container edge-safety-vision-broker-1 Starting 
 Container edge-safety-vision-inference-1 Starting 
 Container edge-safety-vision-camera-1 Starting 
 Container edge-safety-vision-broker-1 Started 
 Container edge-safety-vision-camera-1 Started 
 Container edge-safety-vision-inference-1 Started 
 Container edge-safety-vision-api-1 Starting 
 Container edge-safety-vision-api-1 Started 
 Container edge-safety-vision-camera-1 Running 
 Container edge-safety-vision-broker-1 Running 
 Container edge-safety-vision-detector-1 Creating 
 Container edge-safety-vision-detector-1 Created 
 Container edge-safety-vision-detector-1 Starting 
 Container edge-safety-vision-detector-1 Started 
68장 저장: /var/folders/y5/8ts1w12n5ybbz0qfb3jbql8h0000gn/T/tmp.my4xZKPEMZ
-rw-r--r--@ 1 mink  staff  139663 Jan  2 02:25 docs/assets/src/dashboard.mp4
[{"online":true,"model":"best.onnx","ts_ms":1798824314639,"fps":29.6,"latency_ms_p50":33.6,"processed_frames":891,"events":1,"reconnects":0,"camera_id":"cam1","seconds_since_update":1.0}] Container edge-safety-vision-api-1 Stopping 
 Container edge-safety-vision-detector-1 Stopping 
 Container edge-safety-vision-detector-1 Stopped 
 Container edge-safety-vision-detector-1 Removing 
 Container edge-safety-vision-api-1 Stopped 
 Container edge-safety-vision-api-1 Removing 
 Container edge-safety-vision-detector-1 Removed 
 Container edge-safety-vision-camera-1 Stopping 
 Container edge-safety-vision-api-1 Removed 
 Container edge-safety-vision-inference-1 Stopping 
 Container edge-safety-vision-broker-1 Stopping 
 Container edge-safety-vision-broker-1 Stopped 
 Container edge-safety-vision-broker-1 Removing 
 Container edge-safety-vision-broker-1 Removed 
 Container edge-safety-vision-camera-1 Stopped 
 Container edge-safety-vision-camera-1 Removing 
 Container edge-safety-vision-camera-1 Removed 
 Container edge-safety-vision-inference-1 Stopped 
 Container edge-safety-vision-inference-1 Removing 
 Container edge-safety-vision-inference-1 Removed 
 Volume edge-safety-vision_esv-data Removing 
 Network edge-safety-vision_default Removing 
 Volume edge-safety-vision_esv-data Removed 
 Network edge-safety-vision_default Removed 
== 4/4 results_vlm.zip 수거
results_vlm (1).zip: 전체 19개 중 글자 파일 10개를 docs/vlm/raw 로 복사
== 커밋
