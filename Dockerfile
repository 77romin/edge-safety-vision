# 런타임 이미지. PyTorch·ultralytics 없이 ONNX Runtime으로만 추론한다.
# 같은 이미지를 탐지기(stream/run.py), gRPC 추론 서버, API 세 가지로 쓴다 (docker-compose.yml 참고).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

COPY requirements-service.txt .
RUN pip install -r requirements-service.txt

COPY proto proto
COPY service service
COPY stream stream
COPY tools/gen_proto.sh tools/gen_proto.sh
RUN bash tools/gen_proto.sh

COPY weights/best.onnx weights/best.onnx

# root가 아닌 계정으로 실행한다
RUN useradd --create-home app && mkdir -p /data && chown app /data
USER app
