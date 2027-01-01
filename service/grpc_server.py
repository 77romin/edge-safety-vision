"""gRPC 추론 서버. 이미지를 받아 탐지 결과를 돌려준다 (proto/esv.proto 의 Inference 서비스).

쓰임: 카메라가 붙은 장치에 연산 자원이 없거나, 여러 프로그램이 모델 하나를 같이 쓸 때.
실시간 파이프라인(stream/run.py)은 지연을 줄이려고 이 서버를 거치지 않고 같은 프로세스에서 추론한다.
둘의 차이는 tools/bench_rpc.py 로 잰다.

실행: python service/grpc_server.py --weights weights/best.onnx --port 50051
"""
import argparse
import signal
import threading
import time
from concurrent import futures

import cv2
import grpc
import numpy as np

import esv_pb2
import esv_pb2_grpc
from detector import Detector

MAX_MESSAGE = 16 * 1024 * 1024  # 기본 한도 4MB는 4K 화면 JPEG에 모자랄 수 있다
CHANNEL_OPTIONS = [("grpc.max_receive_message_length", MAX_MESSAGE),
                   ("grpc.max_send_message_length", MAX_MESSAGE)]


class InferenceService(esv_pb2_grpc.InferenceServicer):
    def __init__(self, detector):
        self.det = detector

    def _run(self, req):
        t0 = time.perf_counter()
        img = None
        if req.image:
            try:
                img = cv2.imdecode(np.frombuffer(req.image, np.uint8), cv2.IMREAD_COLOR)
            except cv2.error:
                img = None
        if img is None:
            raise ValueError("image must be a JPEG or PNG encoded picture")
        t1 = time.perf_counter()
        dets = self.det.detect(img)
        t2 = time.perf_counter()
        return esv_pb2.DetectResponse(
            detections=[esv_pb2.Detection(label=n, confidence=s, x1=b[0], y1=b[1], x2=b[2], y2=b[3])
                        for n, b, s in dets],
            width=img.shape[1], height=img.shape[0],
            decode_ms=(t1 - t0) * 1000, infer_ms=(t2 - t1) * 1000,
            frame_seq=req.frame_seq, model=self.det.model)

    def Detect(self, request, context):
        try:
            return self._run(request)
        except ValueError as e:
            context.abort(grpc.StatusCode.INVALID_ARGUMENT, str(e))

    def DetectStream(self, request_iterator, context):
        for req in request_iterator:
            try:
                yield self._run(req)
            except ValueError as e:
                context.abort(grpc.StatusCode.INVALID_ARGUMENT, str(e))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", default="weights/best.onnx")
    ap.add_argument("--port", type=int, default=50051)
    ap.add_argument("--workers", type=int, default=4, help="동시에 처리할 요청 수")
    a = ap.parse_args()

    det = Detector(a.weights)
    det.detect(np.zeros((640, 640, 3), np.uint8))  # 첫 요청이 느리지 않게 한 번 돌려 둔다
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=a.workers), options=CHANNEL_OPTIONS)
    esv_pb2_grpc.add_InferenceServicer_to_server(InferenceService(det), server)
    server.add_insecure_port(f"0.0.0.0:{a.port}")
    server.start()
    print(f"gRPC 추론 서버 시작: 포트 {a.port} · 모델 {det.model} · {det.providers[0]}", flush=True)

    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    stop.wait()
    server.stop(grace=3).wait()  # 처리 중인 요청은 3초까지 기다려 준다


if __name__ == "__main__":
    main()
