"""서버 쪽 API. 엣지가 MQTT로 보낸 이벤트를 받아 저장하고, 조회 API와 관제 화면을 제공한다.

    엣지(stream/run.py) --MQTT(Protobuf)--> 브로커 --> [이 서버] --> SQLite --> REST / 관제 화면
                                                        └-- POST /api/detect --gRPC--> 추론 서버

실행: uvicorn api:app --app-dir service --port 8000
환경 변수: MQTT_HOST, MQTT_PORT, DB_PATH, GRPC_TARGET
"""
import json
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

import grpc
import paho.mqtt.client as mqtt
from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse

import esv_pb2
import esv_pb2_grpc
from store import EventStore

MQTT_HOST = os.getenv("MQTT_HOST", "localhost")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
DB_PATH = os.getenv("DB_PATH", "events.db")
GRPC_TARGET = os.getenv("GRPC_TARGET", "localhost:50051")
MAX_MESSAGE = 16 * 1024 * 1024
KINDS = {esv_pb2.EVENT_KIND_NO_HELMET: "no_helmet"}
STALE_AFTER_S = 15  # 상태가 이 시간 넘게 안 오면 카메라를 '응답 없음'으로 본다


def event_to_dict(ev):
    return {
        "event_id": ev.event_id, "camera_id": ev.camera_id, "timestamp_ms": ev.timestamp_ms,
        "kind": KINDS.get(ev.kind, "unspecified"), "no_helmet_count": ev.no_helmet_count,
        "latency_ms": round(ev.latency_ms, 1), "track_ids": list(ev.track_ids),
        "detections": [{"label": d.label, "confidence": round(d.confidence, 3),
                        "box": [round(d.x1, 1), round(d.y1, 1), round(d.x2, 1), round(d.y2, 1)]}
                       for d in ev.detections],
        "frame_width": ev.frame_width, "frame_height": ev.frame_height, "model": ev.model,
    }


def start_mqtt(app):
    """MQTT 구독을 별도 스레드로 시작한다. 브로커가 아직 없어도 죽지 않고 계속 다시 붙는다."""
    # 고정 client_id + clean_session=False: 이 서버가 잠깐 내려가 있어도 브로커가 QoS 1 메시지를 보관했다가 준다
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="esv-api", clean_session=False)

    def on_connect(c, userdata, flags, reason_code, properties):
        app.state.mqtt_connected = not reason_code.is_failure
        c.subscribe([("esv/+/event", 1), ("esv/+/status", 1)])

    def on_disconnect(c, userdata, flags, reason_code, properties):
        app.state.mqtt_connected = False

    def on_message(c, userdata, msg):
        parts = msg.topic.split("/")
        if len(parts) != 3:
            return
        try:  # 잘못된 메시지 하나가 구독 스레드를 죽이지 않게 한다
            if parts[2] == "event":
                ev = esv_pb2.SafetyEvent.FromString(msg.payload)
                if ev.event_id and ev.camera_id:
                    app.state.store.add(event_to_dict(ev), ev.snapshot_jpeg or None)
            elif parts[2] == "status":
                status = json.loads(msg.payload)
                if isinstance(status, dict):
                    app.state.cameras[parts[1]] = {**status, "camera_id": parts[1], "received_s": time.time()}
        except Exception as e:  # noqa: BLE001
            print(f"[mqtt] 메시지 무시 ({msg.topic}): {type(e).__name__}: {e}", flush=True)

    client.on_connect, client.on_disconnect, client.on_message = on_connect, on_disconnect, on_message
    client.reconnect_delay_set(1, 10)
    client.connect_async(MQTT_HOST, MQTT_PORT, keepalive=30)
    client.loop_start()
    return client


@asynccontextmanager
async def lifespan(app):
    app.state.store = EventStore(DB_PATH)
    app.state.cameras = {}
    app.state.mqtt_connected = False
    client = start_mqtt(app)
    channel = grpc.aio.insecure_channel(GRPC_TARGET, options=[
        ("grpc.max_receive_message_length", MAX_MESSAGE), ("grpc.max_send_message_length", MAX_MESSAGE)])
    app.state.inference = esv_pb2_grpc.InferenceStub(channel)
    yield
    await channel.close()
    client.loop_stop()
    client.disconnect()


app = FastAPI(title="edge-safety-vision API", version="0.1.0", lifespan=lifespan)


@app.get("/health")
def health(request: Request):
    s = request.app.state
    return {"status": "ok", "mqtt_connected": s.mqtt_connected, "events": s.store.count()}


@app.get("/api/events")
def list_events(request: Request, limit: int = Query(20, ge=1, le=200), camera_id: str | None = None):
    """최근 이벤트 목록 (새것부터). 화면 이미지는 /api/events/{event_id}/snapshot 으로 따로 받는다."""
    return request.app.state.store.list(limit=limit, camera_id=camera_id)


@app.get("/api/events/{event_id}")
def get_event(request: Request, event_id: str):
    ev = request.app.state.store.get(event_id)
    if ev is None:
        raise HTTPException(404, "event not found")
    return ev


@app.get("/api/events/{event_id}/snapshot")
def get_snapshot(request: Request, event_id: str):
    jpg = request.app.state.store.snapshot(event_id)
    if jpg is None:
        raise HTTPException(404, "snapshot not found")
    return Response(content=jpg, media_type="image/jpeg")


@app.get("/api/cameras")
def list_cameras(request: Request):
    """카메라(엣지 장치)별 마지막 상태."""
    now = time.time()
    out = []
    for cam in sorted(request.app.state.cameras.values(), key=lambda c: c["camera_id"]):
        age = now - cam["received_s"]
        out.append({**{k: v for k, v in cam.items() if k != "received_s"},
                    "seconds_since_update": round(age, 1),
                    "online": bool(cam.get("online")) and age < STALE_AFTER_S})
    return out


@app.post("/api/detect")
async def detect(request: Request):
    """이미지(JPEG/PNG)를 본문에 그대로 담아 보내면 gRPC 추론 서버에 넘겨 결과를 JSON으로 돌려준다.

    예: curl -X POST --data-binary @사진.jpg -H 'Content-Type: image/jpeg' http://localhost:8000/api/detect
    """
    body = await request.body()
    if not body:
        raise HTTPException(400, "request body must be an image")
    try:
        resp = await request.app.state.inference.Detect(esv_pb2.DetectRequest(image=body), timeout=10)
    except grpc.aio.AioRpcError as e:
        if e.code() == grpc.StatusCode.INVALID_ARGUMENT:
            raise HTTPException(400, e.details())
        raise HTTPException(503, f"inference server unavailable: {e.code().name}")
    return {
        "width": resp.width, "height": resp.height, "model": resp.model,
        "decode_ms": round(resp.decode_ms, 2), "infer_ms": round(resp.infer_ms, 2),
        "detections": [{"label": d.label, "confidence": round(d.confidence, 3),
                        "box": [round(d.x1, 1), round(d.y1, 1), round(d.x2, 1), round(d.y2, 1)]}
                       for d in resp.detections],
    }


@app.get("/", include_in_schema=False)
def dashboard():
    return FileResponse(Path(__file__).with_name("dashboard.html"), media_type="text/html")
