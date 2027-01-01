#!/bin/bash
# proto/esv.proto 에서 파이썬 코드를 만든다 → service/esv_pb2.py, service/esv_pb2_grpc.py
# 필요: pip install grpcio-tools
set -e
cd "$(dirname "$0")/.."
python -m grpc_tools.protoc -I proto --python_out=service --grpc_python_out=service proto/esv.proto
echo "생성 완료: service/esv_pb2.py, service/esv_pb2_grpc.py"
