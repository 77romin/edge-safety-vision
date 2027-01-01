"""gRPC 추론 서버에 이미지 한 장을 보내 보는 예제.

사용: python service/grpc_client.py 사진.jpg [--target localhost:50051]
"""
import argparse
import time
from pathlib import Path

import grpc

import esv_pb2
import esv_pb2_grpc

MAX_MESSAGE = 16 * 1024 * 1024
CHANNEL_OPTIONS = [("grpc.max_receive_message_length", MAX_MESSAGE),
                   ("grpc.max_send_message_length", MAX_MESSAGE)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    ap.add_argument("--target", default="localhost:50051")
    a = ap.parse_args()

    with grpc.insecure_channel(a.target, options=CHANNEL_OPTIONS) as channel:
        stub = esv_pb2_grpc.InferenceStub(channel)
        t0 = time.perf_counter()
        resp = stub.Detect(esv_pb2.DetectRequest(image=Path(a.image).read_bytes()), timeout=10)
        total = (time.perf_counter() - t0) * 1000
    print(f"{resp.width}x{resp.height} · 모델 {resp.model} · 왕복 {total:.1f} ms "
          f"(디코딩 {resp.decode_ms:.1f} + 추론 {resp.infer_ms:.1f})")
    for d in resp.detections:
        print(f"  {d.label:7s} {d.confidence:.2f}  [{d.x1:.0f}, {d.y1:.0f}, {d.x2:.0f}, {d.y2:.0f}]")
    if not resp.detections:
        print("  (탐지 없음)")


if __name__ == "__main__":
    main()
