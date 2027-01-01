"""docker compose 로 띄운 전체 시스템이 실제로 동작하는지 하나씩 검사한다.

가짜 이벤트를 MQTT에 직접 넣어 보고(camera_id "selftest"), 컨테이너를 내렸다 올려 보면서
설계에서 약속한 동작(중복 무시, 서버가 내려가 있어도 유실 없음, 장치가 죽으면 오프라인 통보)을 확인한다.

사용: docker compose up -d --build  →  python tools/smoke_test.py --video samples/site1.mp4
"""
import argparse
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import cv2
import numpy as np
import paho.mqtt.client as mqtt

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "service"))
import esv_pb2 as pb  # noqa: E402

results = []


def http(method, url, data=None, headers=None):
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except OSError as e:  # 연결 거부 등
        return 0, str(e).encode()


def wait_for(fn, timeout, every=1.0):
    end = time.time() + timeout
    while time.time() < end:
        try:
            v = fn()
        except Exception:  # noqa: BLE001
            v = None
        if v:
            return v
        time.sleep(every)
    return None


def check(name, fn):
    t = time.time()
    try:
        ok, detail = fn()
    except Exception as e:  # noqa: BLE001
        ok, detail = False, f"{type(e).__name__}: {e}"
    results.append({"check": name, "ok": bool(ok), "detail": detail, "seconds": round(time.time() - t, 1)})
    print(f"[{'통과' if ok else '실패'}] {name} · {detail}", flush=True)
    return bool(ok)


def compose(*args):
    return subprocess.run(["docker", "compose", *args], cwd=ROOT, capture_output=True, text=True, timeout=180)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://localhost:8000")
    ap.add_argument("--mqtt", default="localhost:1883")
    ap.add_argument("--video", default=None, help="POST /api/detect 에 보낼 프레임을 뽑을 영상")
    ap.add_argument("--camera", default="cam1")
    ap.add_argument("--no-restart-tests", action="store_true", help="컨테이너를 내렸다 올리는 검사를 건너뛴다")
    ap.add_argument("--out", default="docs/service/smoke.json")
    a = ap.parse_args()

    def get(path):
        code, body = http("GET", a.api + path)
        return json.loads(body) if code == 200 else None

    host, _, port = a.mqtt.partition(":")
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="esv-selftest")
    statuses = []
    client.on_message = lambda c, u, m: statuses.append((time.time(), m.payload))
    client.connect(host, int(port or 1883), keepalive=30)
    client.loop_start()

    def publish(topic, payload):
        client.publish(topic, payload, qos=1).wait_for_publish(5)

    run_id = int(time.time())
    jpg = cv2.imencode(".jpg", np.full((90, 160, 3), 90, np.uint8))[1].tobytes()

    def fake(n):
        eid = f"selftest-{run_id}-{n}"
        ev = pb.SafetyEvent(event_id=eid, camera_id="selftest", timestamp_ms=int(time.time() * 1000),
                            kind=pb.EVENT_KIND_NO_HELMET, no_helmet_count=1, track_ids=[n], latency_ms=1.0,
                            snapshot_jpeg=jpg, model="selftest")
        return eid, ev.SerializeToString()

    check("API가 뜨고 브로커에 연결된다", lambda: (
        wait_for(lambda: (get("/health") or {}).get("mqtt_connected"), 120), "GET /health mqtt_connected"))

    eid1, payload1 = fake(1)

    def delivered():
        publish("esv/selftest/event", payload1)
        ev = wait_for(lambda: get(f"/api/events/{eid1}"), 10, 0.5)
        return ev is not None, f"MQTT 발행 → GET /api/events/{eid1}"
    check("MQTT로 보낸 이벤트(Protobuf)가 API에서 조회된다", delivered)

    def dedupe():
        # 검사용 카메라(selftest)의 이벤트만 센다. 전체 건수로 세면 그 사이 도착한 실제 이벤트가 섞인다
        def count():
            return len(get("/api/events?camera_id=selftest&limit=200"))
        before = count()
        publish("esv/selftest/event", payload1)
        publish("esv/selftest/event", payload1)
        time.sleep(2)
        after = count()
        return after == before, f"같은 이벤트 2번 더 발행: selftest 저장 건수 {before} → {after}"
    check("같은 이벤트를 다시 받아도 한 번만 저장한다", dedupe)

    def snapshot():
        code, body = http("GET", f"{a.api}/api/events/{eid1}/snapshot")
        return code == 200 and body == jpg, f"HTTP {code}, {len(body)}바이트 (보낸 것 {len(jpg)}바이트)"
    check("화면 이미지가 바이트 그대로 보존된다", snapshot)

    def garbage():
        publish("esv/selftest/event", b"\xff\xfe this is not protobuf")
        publish("esv/selftest/status", b"{not json")
        eid, payload = fake(2)
        publish("esv/selftest/event", payload)
        return wait_for(lambda: get(f"/api/events/{eid}"), 10, 0.5) is not None, "깨진 메시지 2개 뒤에 보낸 정상 이벤트가 저장됨"
    check("깨진 메시지를 받아도 구독이 죽지 않는다", garbage)

    if not a.no_restart_tests:
        def persistent():
            compose("stop", "api")
            eid, payload = fake(3)
            publish("esv/selftest/event", payload)
            compose("start", "api")
            up = wait_for(lambda: (get("/health") or {}).get("mqtt_connected"), 60)
            ev = wait_for(lambda: get(f"/api/events/{eid}"), 15, 0.5)
            return bool(up and ev), "API 중지 → 이벤트 발행 → API 시작 → 그 이벤트가 조회됨"
        check("API가 내려가 있는 동안 온 이벤트를 잃지 않는다", persistent)

    def detect():
        frame = None
        if a.video:
            cap = cv2.VideoCapture(a.video)
            cap.set(cv2.CAP_PROP_POS_FRAMES, 60)
            ok, frame = cap.read()
            cap.release()
            if ok and frame.shape[1] > 1920:
                frame = cv2.resize(frame, (1920, round(frame.shape[0] * 1920 / frame.shape[1])))
        if frame is None:
            frame = np.zeros((720, 1280, 3), np.uint8)
        body = cv2.imencode(".jpg", frame)[1].tobytes()
        code, out = http("POST", a.api + "/api/detect", body, {"Content-Type": "image/jpeg"})
        if code != 200:
            return False, f"HTTP {code}: {out[:120]!r}"
        out = json.loads(out)
        return isinstance(out.get("detections"), list), (
            f"{out['width']}x{out['height']} → 탐지 {len(out['detections'])}개, 추론 {out['infer_ms']} ms")
    check("REST로 보낸 이미지가 gRPC 추론 서버를 거쳐 결과로 돌아온다", detect)

    def bad_image():
        code, _ = http("POST", a.api + "/api/detect", b"not an image", {"Content-Type": "image/jpeg"})
        return code == 400, f"HTTP {code}"
    check("이미지가 아닌 요청은 400으로 거절한다", bad_image)

    def camera_online():
        cam = wait_for(lambda: next((c for c in get("/api/cameras") or []
                                     if c["camera_id"] == a.camera and c["online"] and c.get("fps")), None), 120)
        return cam is not None, (f"{cam['fps']} FPS, 지연 p50 {cam.get('latency_ms_p50')} ms" if cam else "상태 없음")
    check("카메라(탐지기)가 상태를 보고한다", camera_online)

    def real_event():
        evs = wait_for(lambda: get(f"/api/events?camera_id={a.camera}&limit=5"), 150)
        if not evs:
            return False, "150초 동안 이벤트 없음 (영상에 미착용자가 없으면 정상일 수 있음)"
        e = evs[-1]
        return True, f"{e['event_id']}: 미착용 {e['no_helmet_count']}명, 판정 지연 {e['latency_ms']} ms, 이미지 {e['has_snapshot']}"
    check("RTSP 영상에서 실제 이벤트가 만들어져 저장된다", real_event)

    if not a.no_restart_tests:
        def last_will():
            client.subscribe(f"esv/{a.camera}/status", qos=1)
            time.sleep(1)
            statuses.clear()
            t_kill = time.time()
            compose("kill", "detector")
            off = wait_for(lambda: next((t for t, p in statuses if b'"online": false' in p), None), 90, 0.2)
            compose("start", "detector")
            if not off:
                return False, "90초 안에 오프라인 통보가 오지 않음"
            back = wait_for(lambda: next((t for t, p in statuses if t > off and b'"online": true' in p), None), 120, 0.5)
            return bool(back), (f"강제 종료 {off - t_kill:.1f}초 뒤 오프라인 통보"
                                + (f", 다시 시작 후 {back - off:.1f}초 뒤 온라인" if back else ", 다시 온라인이 되지 않음"))
        check("탐지기가 강제 종료되면 브로커가 오프라인을 알린다 (Last Will)", last_will)

    client.loop_stop()
    client.disconnect()
    passed = sum(r["ok"] for r in results)
    out = {"passed": passed, "failed": len(results) - passed, "checks": results}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, indent=2, ensure_ascii=False))
    print(f"\n{passed}/{len(results)} 통과")
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
