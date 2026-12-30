"""RTSP(또는 영상 파일) 수신 → 탐지 → 이벤트 생성 실시간 파이프라인.

사용:
    python stream/run.py --source rtsp://localhost:8554/cam1 \
        --weights runs/y11n_hardhat2/weights/best.onnx --show

구조:
    [수신 스레드] 최신 프레임 1장만 보관 (추론이 밀리면 오래된 프레임은 버린다)
    [메인 루프]   추론 → 클래스별 임계값 → 이벤트 규칙 → 저장

이벤트 규칙 (--dedupe):
    track (기본)  미착용 머리를 프레임 사이에서 추적한다. 한 사람이 --min-frames 프레임 이상 보이면
                  그 사람에 대해 1번만 알린다. --realert 초가 지나도 계속 있으면 다시 알린다.
    time          미착용이 --min-frames 프레임 연속 보이면 이벤트, 이후 --cooldown 초 동안 억제.
                  (사람을 구분하지 않아 같은 사람에게 알람이 반복된다)
    어느 쪽을 쓰든 time 규칙이었다면 몇 건이었을지도 함께 세어 summary에 남긴다 (비교용).

출력 (--out 폴더):
    events.jsonl      이벤트마다 한 줄 (시각, 미착용 수, 박스, 지연)
    event_*.jpg       이벤트 순간의 원본 프레임 (VLM 입력용, 박스 없음)
    summary.json      처리 FPS, 수신→판정 지연 p50/p95, 버린 프레임 수
"""
import argparse
import json
import threading
import time
from pathlib import Path

import cv2
from ultralytics import YOLO

from tracker import HeadTracker

COLORS = {"helmet": (60, 200, 60), "head": (40, 40, 230)}


class LatestFrame:
    """수신 전용 스레드. 항상 가장 최근 프레임만 들고 있는다."""

    def __init__(self, source, realtime_file):
        self.cap = cv2.VideoCapture(source)
        if not self.cap.isOpened():
            raise SystemExit(f"소스를 열 수 없습니다: {source}")
        self.is_file = not str(source).startswith(("rtsp://", "rtmp://", "http://", "https://"))
        self.delay = 1.0 / (self.cap.get(cv2.CAP_PROP_FPS) or 30) if self.is_file and realtime_file else 0
        self.lock = threading.Lock()
        self.frame, self.ts, self.seq = None, 0.0, 0
        self.alive = True
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while self.alive:
            ok, f = self.cap.read()
            if not ok:
                self.alive = False
                break
            with self.lock:
                self.frame, self.ts, self.seq = f, time.time(), self.seq + 1
            if self.delay:
                time.sleep(self.delay)

    def get(self):
        with self.lock:
            return self.frame, self.ts, self.seq


def pct(xs, q):
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, int(len(xs) * q))], 1) if xs else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True, help="rtsp://... 또는 영상 파일 경로")
    ap.add_argument("--weights", required=True)
    ap.add_argument("--device", default=None)
    ap.add_argument("--head-conf", type=float, default=0.10, help="E03에서 정한 운영 임계값")
    ap.add_argument("--helmet-conf", type=float, default=0.25)
    ap.add_argument("--min-frames", type=int, default=5)
    ap.add_argument("--cooldown", type=float, default=10.0)
    ap.add_argument("--dedupe", choices=["track", "time"], default="track")
    ap.add_argument("--realert", type=float, default=60.0, help="같은 사람이 계속 있을 때 다시 알리는 간격(초)")
    ap.add_argument("--out", default="stream/out")
    ap.add_argument("--show", action="store_true", help="화면에 결과 표시 (q로 종료)")
    ap.add_argument("--save-video", default=None, help="결과 영상 저장 경로 (.mp4)")
    ap.add_argument("--max-seconds", type=float, default=0, help="0이면 소스가 끝날 때까지")
    a = ap.parse_args()

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    model = YOLO(a.weights, task="detect")
    names = model.names
    src = LatestFrame(a.source, realtime_file=True)
    while src.get()[0] is None and src.alive:
        time.sleep(0.01)

    writer = None
    events_f = open(out / "events.jsonl", "w")
    lat, infer_ms = [], []
    last_seq, processed, dropped = 0, 0, 0
    streak, last_event, n_events = 0, 0.0, 0
    last_time_rule, n_time_rule = 0.0, 0
    tracker = HeadTracker(min_hits=a.min_frames, realert=a.realert)
    t0 = time.time()

    while src.alive or src.get()[2] != last_seq:
        frame, ts, seq = src.get()
        if seq == last_seq:
            time.sleep(0.001)
            continue
        if last_seq:
            dropped += seq - last_seq - 1
        last_seq = seq

        r = model.predict(frame, conf=min(a.head_conf, a.helmet_conf), device=a.device, verbose=False)[0]
        dets = []
        for c, b, s in zip(r.boxes.cls.tolist(), r.boxes.xyxy.tolist(), r.boxes.conf.tolist()):
            name = names[int(c)]
            if s >= (a.head_conf if name == "head" else a.helmet_conf):
                dets.append((name, [round(v, 1) for v in b], round(s, 3)))
        heads = [d for d in dets if d[0] == "head"]
        now = time.time()
        latency = (now - ts) * 1000
        lat.append(latency)
        infer_ms.append(r.speed["inference"])
        processed += 1

        streak = streak + 1 if heads else 0
        time_fire = streak >= a.min_frames and now - last_time_rule >= a.cooldown
        if time_fire:
            last_time_rule, n_time_rule = now, n_time_rule + 1
        fired_tracks = tracker.update([d[1] for d in heads], now, [d[2] for d in heads])
        fire = bool(fired_tracks) if a.dedupe == "track" else time_fire
        if fire:
            n_events += 1
            last_event = now
            img = f"event_{n_events:04d}.jpg"
            cv2.imwrite(str(out / img), frame)
            events_f.write(json.dumps({
                "id": n_events, "time": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(now)),
                "frame_seq": seq, "no_helmet": len(heads), "image": img,
                "track_ids": [t.id for t in fired_tracks] if a.dedupe == "track" else None,
                "latency_ms": round(latency, 1),
                "detections": [{"cls": n, "box": b, "conf": s} for n, b, s in dets],
            }, ensure_ascii=False) + "\n")
            events_f.flush()
            who = f" · 트랙 {[t.id for t in fired_tracks]}" if a.dedupe == "track" else ""
            print(f"[EVENT {n_events}] 미착용 {len(heads)}명{who} · 지연 {latency:.0f} ms · {img}")

        if a.show or a.save_video:
            k = min(1.0, 1280 / frame.shape[1])  # 4K 원본에서도 선·글자가 보이도록 축소해 그린다
            vis = cv2.resize(frame, None, fx=k, fy=k) if k < 1 else frame.copy()
            for name, b, s in dets:
                x1, y1, x2, y2 = (int(v * k) for v in b)
                col = COLORS.get(name, (200, 200, 200))
                cv2.rectangle(vis, (x1, y1), (x2, y2), col, 2)
                cv2.putText(vis, f"{name} {s:.2f}", (x1, max(14, y1 - 5)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, col, 2)
            alert = now - last_event < 2.0 and n_events
            fps_now = processed / max(now - t0, 1e-6)
            cv2.rectangle(vis, (0, 0), (vis.shape[1], 30), (0, 0, 200) if alert else (0, 0, 0), -1)
            cv2.putText(vis, f"{'ALERT ' if alert else ''}no-helmet {len(heads)} | {fps_now:.0f} FPS | "
                             f"latency {latency:.0f} ms | events {n_events}",
                        (8, 21), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)
            if a.save_video:
                if writer is None:
                    h, w = vis.shape[:2]
                    writer = cv2.VideoWriter(a.save_video, cv2.VideoWriter_fourcc(*"mp4v"), 20, (w, h))
                writer.write(vis)
            if a.show:
                cv2.imshow("edge-safety-vision", vis)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
        if a.max_seconds and now - t0 >= a.max_seconds:
            break

    src.alive = False
    elapsed = time.time() - t0
    events_f.close()
    if writer:
        writer.release()
    cv2.destroyAllWindows()
    summary = {
        "source": a.source, "weights": Path(a.weights).name, "device": a.device or "auto",
        "head_conf": a.head_conf, "min_frames": a.min_frames, "cooldown_s": a.cooldown,
        "dedupe": a.dedupe, "realert_s": a.realert,
        "events_if_time_rule": n_time_rule, "head_tracks_seen": tracker.next_id - 1,
        "seconds": round(elapsed, 1), "processed_frames": processed, "dropped_frames": dropped,
        "processed_fps": round(processed / elapsed, 1) if elapsed else None,
        "latency_ms_p50": pct(lat, 0.5), "latency_ms_p95": pct(lat, 0.95),
        "infer_ms_p50": pct(infer_ms, 0.5), "events": n_events,
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False))
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
