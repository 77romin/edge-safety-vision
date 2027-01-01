"""같은 모델을 (1) 같은 프로세스에서 부를 때와 (2) gRPC 서버를 거칠 때의 시간을 비교한다.

알고 싶은 것: 추론을 별도 서버로 떼어 내면 프레임당 얼마를 더 내는가, 그 비용은 어디서 생기는가.
서버와 같은 기계에서 재므로 네트워크 시간은 거의 0이다. 즉 여기서 보이는 추가 비용은
이미지 압축(JPEG)·풀기와 메시지 포장 비용이다. 실제 네트워크에서는 전송 시간이 더 붙는다.

먼저 서버를 띄운다: python service/grpc_server.py --weights weights/best.onnx
사용: python tools/bench_rpc.py --video samples/site1.mp4 --weights weights/best.onnx
"""
import argparse
import base64
import json
import platform
import queue
import sys
import time
from pathlib import Path

import cv2
import grpc

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "service"))
sys.path.insert(0, str(ROOT / "stream"))
import esv_pb2 as pb  # noqa: E402
import esv_pb2_grpc  # noqa: E402
from detector import Detector  # noqa: E402
from tracker import iou  # noqa: E402

OPTIONS = [("grpc.max_receive_message_length", 16 << 20), ("grpc.max_send_message_length", 16 << 20)]
WARMUP = 5


def pct(xs, q):
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, int(len(xs) * q))], 2) if xs else None


def load_frames(video, n, max_width=1920):
    """영상 전체에서 고르게 n장. CCTV 해상도를 가정해 가로 1920 이하로 맞춘다."""
    cap = cv2.VideoCapture(str(video))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or n
    frames = []
    for k in range(n):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(k * total / n))
        ok, f = cap.read()
        if not ok:
            break
        if f.shape[1] > max_width:
            f = cv2.resize(f, (max_width, round(f.shape[0] * max_width / f.shape[1])), interpolation=cv2.INTER_AREA)
        frames.append(f)
    cap.release()
    return frames


def encode(frame, width):
    """보낼 이미지를 만든다. width가 있으면 그 가로 크기로 줄인 뒤 JPEG로 압축한다."""
    if width and frame.shape[1] > width:
        frame = cv2.resize(frame, (width, round(frame.shape[0] * width / frame.shape[1])), interpolation=cv2.INTER_AREA)
    return cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 90])[1].tobytes()


def agreement(ref, resp, orig_width):
    """같은 프로세스에서 얻은 결과(ref)와 서버 응답이 얼마나 같은지. (일치 수, 비교 대상 수)"""
    k = orig_width / resp.width
    got = [(d.label, [d.x1 * k, d.y1 * k, d.x2 * k, d.y2 * k]) for d in resp.detections]
    hit = 0
    for name, box, _ in ref:
        best = max((g for g in got if g[0] == name), key=lambda g: iou(box, g[1]), default=None)
        if best is not None and iou(box, best[1]) >= 0.5:
            got.remove(best)
            hit += 1
    return hit, max(len(ref), len(resp.detections))


def summarize(rows, refs, frames):
    rows, refs, frames = rows[WARMUP:], refs[WARMUP:], frames[WARMUP:]
    hit = total = 0
    for (_, _, _, resp), ref, f in zip(rows, refs, frames):
        h, t = agreement(ref, resp, f.shape[1])
        hit, total = hit + h, total + t
    enc = [r[0] * 1000 for r in rows]
    rpc = [r[1] * 1000 for r in rows]
    return {
        "total_ms_p50": pct([e + r for e, r in zip(enc, rpc)], 0.5),
        "total_ms_p95": pct([e + r for e, r in zip(enc, rpc)], 0.95),
        "client_encode_ms_p50": pct(enc, 0.5), "rpc_ms_p50": pct(rpc, 0.5),
        "server_decode_ms_p50": pct([r[3].decode_ms for r in rows], 0.5),
        "server_infer_ms_p50": pct([r[3].infer_ms for r in rows], 0.5),
        "transport_ms_p50": pct([r[1] * 1000 - r[3].decode_ms - r[3].infer_ms for r in rows], 0.5),
        "payload_kb_mean": round(sum(r[2] for r in rows) / len(rows) / 1024, 1),
        "agreement_with_inprocess": round(hit / total, 4) if total else None,
    }


def run_unary(stub, frames, width):
    rows = []
    for i, f in enumerate(frames):
        t0 = time.perf_counter()
        payload = encode(f, width)
        t1 = time.perf_counter()
        resp = stub.Detect(pb.DetectRequest(image=payload, frame_seq=i), timeout=30)
        rows.append((t1 - t0, time.perf_counter() - t1, len(payload), resp))
    return rows


def run_stream(stub, frames, width):
    """연결 하나를 열어 두고 한 장 보내고 한 장 받기를 반복한다."""
    q = queue.Queue()

    def requests():
        while True:
            item = q.get()
            if item is None:
                return
            yield item

    responses = stub.DetectStream(requests())
    rows = []
    for i, f in enumerate(frames):
        t0 = time.perf_counter()
        payload = encode(f, width)
        t1 = time.perf_counter()
        q.put(pb.DetectRequest(image=payload, frame_seq=i))
        resp = next(responses)
        rows.append((t1 - t0, time.perf_counter() - t1, len(payload), resp))
    q.put(None)
    return rows


def event_payload(frame, dets):
    """같은 이벤트를 Protobuf로 보낼 때와 JSON(이미지는 base64)으로 보낼 때의 크기."""
    k = min(1.0, 960 / frame.shape[1])
    small = cv2.resize(frame, None, fx=k, fy=k) if k < 1 else frame
    jpg = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 80])[1].tobytes()
    meta = dict(event_id="cam1-1767312000000-1", camera_id="cam1", timestamp_ms=1767312000000,
                no_helmet_count=1, track_ids=[3], latency_ms=18.9, frame_width=frame.shape[1],
                frame_height=frame.shape[0], model="best.onnx")
    ev = pb.SafetyEvent(kind=pb.EVENT_KIND_NO_HELMET, **meta)
    for name, b, s in dets:
        ev.detections.add(label=name, confidence=s, x1=b[0], y1=b[1], x2=b[2], y2=b[3])
    as_json = {**meta, "kind": "no_helmet",
               "detections": [{"label": n, "confidence": s, "box": b} for n, b, s in dets]}
    meta_pb, meta_json = len(ev.SerializeToString()), len(json.dumps(as_json).encode())
    ev.snapshot_jpeg = jpg
    as_json["snapshot_jpeg"] = base64.b64encode(jpg).decode()
    return {"detections": len(dets), "snapshot_jpeg_bytes": len(jpg),
            "without_snapshot": {"protobuf_bytes": meta_pb, "json_bytes": meta_json},
            "with_snapshot": {"protobuf_bytes": len(ev.SerializeToString()),
                              "json_base64_bytes": len(json.dumps(as_json).encode())}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--weights", default="weights/best.onnx")
    ap.add_argument("--target", default="localhost:50051")
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--out", default="docs/service/benchmark_rpc.json")
    a = ap.parse_args()

    frames = load_frames(a.video, a.n + WARMUP)
    det = Detector(a.weights)
    local, refs = [], []
    for f in frames:
        t0 = time.perf_counter()
        refs.append(det.detect(f))
        local.append((time.perf_counter() - t0) * 1000)
    modes = {"in_process": {"total_ms_p50": pct(local[WARMUP:], 0.5), "total_ms_p95": pct(local[WARMUP:], 0.95)}}

    with grpc.insecure_channel(a.target, options=OPTIONS) as channel:
        grpc.channel_ready_future(channel).result(timeout=15)
        stub = esv_pb2_grpc.InferenceStub(channel)
        modes["grpc_unary_full_frame"] = summarize(run_unary(stub, frames, None), refs, frames)
        modes["grpc_unary_640"] = summarize(run_unary(stub, frames, 640), refs, frames)
        modes["grpc_stream_640"] = summarize(run_stream(stub, frames, 640), refs, frames)

    busiest = max(range(len(frames)), key=lambda i: len(refs[i]))
    result = {
        "meta": {"video": Path(a.video).name, "frames": len(frames) - WARMUP,
                 "frame_size": f"{frames[0].shape[1]}x{frames[0].shape[0]}", "weights": Path(a.weights).name,
                 "target": a.target, "machine": f"{platform.system()} {platform.machine()}",
                 "note": "클라이언트와 서버가 같은 기계. 네트워크 전송 시간은 거의 포함되지 않는다"},
        "modes": modes,
        "event_payload": event_payload(frames[busiest], refs[busiest]),
    }
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(result, indent=2, ensure_ascii=False))
    print(f"{'방식':26s} {'p50':>8s} {'p95':>8s} {'압축':>7s} {'전송량':>9s} {'일치':>7s}")
    for name, m in modes.items():
        print(f"{name:26s} {m['total_ms_p50']:8.2f} {m['total_ms_p95']:8.2f} "
              f"{m.get('client_encode_ms_p50') or 0:7.2f} {m.get('payload_kb_mean') or 0:7.1f}KB "
              f"{m.get('agreement_with_inprocess') if m.get('agreement_with_inprocess') is not None else '-':>7}")
    print(json.dumps(result["event_payload"], ensure_ascii=False))


if __name__ == "__main__":
    main()
