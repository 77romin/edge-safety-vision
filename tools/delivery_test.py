"""브로커가 재시작되거나 꺼져 있을 때 이벤트를 잃는지 잰다.

tools/smoke_test.py 는 "API가 내려가 있는 동안"만 확인한다. 이 검사는 브로커 쪽 장애를 본다.
같은 시나리오를 브로커 설정 두 가지로 돌려 나란히 적는다.
    저장 끔   docker/mosquitto.conf           지금 쓰는 설정
    저장 켬   docker/mosquitto.persist.conf   persistence true + 데이터 볼륨

실행 중인 시스템은 건드리지 않는다. 별도 프로젝트(esv-delivery)로 broker와 api만 다른 포트에 띄우고,
끝나면 그 프로젝트의 컨테이너와 볼륨만 지운다.
발행은 탐지기가 쓰는 Publisher(stream/run.py)를 그대로 쓴다. 통과·실패를 가르는 검사가 아니라 측정이다.

사용: python tools/delivery_test.py
      (이미지 edge-safety-vision:local 이 없으면 처음 한 번 빌드하느라 몇 분 걸린다)
결과: docs/service/delivery.json
"""
import argparse
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "stream"))
sys.path.insert(0, str(ROOT / "service"))

PROJECT = "esv-delivery"
FILES = ["-f", "docker-compose.yml", "-f", "docker/compose.delivery.yml"]
CONFIGS = [("저장 끔 (지금 설정)", "docker/mosquitto.conf"), ("저장 켬", "docker/mosquitto.persist.conf")]
AUTOSAVE_S = 5  # docker/mosquitto.persist.conf 의 autosave_interval


def sh(cmd, env=None, timeout=300, check=True):
    r = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True, timeout=timeout)
    if check and r.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd[:6])} … 실패: {(r.stderr or r.stdout).strip()[-400:]}")
    return r


def wait_for(fn, timeout, every=0.5):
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


class Stack:
    """검사용으로 따로 띄운 broker + api."""

    def __init__(self, conf, mqtt_port, api_port):
        self.env = {**os.environ, "MOSQUITTO_CONF": str(ROOT / conf), "MQTT_PORT": str(mqtt_port),
                    "API_PORT": str(api_port)}
        self.mqtt, self.api = f"localhost:{mqtt_port}", f"http://localhost:{api_port}"
        self.ids = {}

    def compose(self, *args, **kw):
        return sh(["docker", "compose", "-p", PROJECT, *FILES, *args], env=self.env, **kw)

    def up(self):
        self.compose("down", "-v", "--remove-orphans", check=False)
        # --no-deps: api가 의존하는 inference(gRPC)는 이 검사에 필요 없다
        self.compose("up", "-d", "--no-deps", "broker", "api", timeout=1200)
        for s in ("broker", "api"):
            self.ids[s] = self.compose("ps", "-a", "-q", s).stdout.split()[0]
        self.ready()

    def down(self):
        self.compose("down", "-v", "--remove-orphans", check=False)

    def docker(self, action, service):
        """컨테이너 하나를 직접 다룬다: stop(정상 종료) / kill(강제 종료) / start / restart."""
        sh(["docker", action, self.ids[service]])

    def get(self, path):
        try:
            with urllib.request.urlopen(self.api + path, timeout=5) as r:
                return json.loads(r.read())
        except (OSError, urllib.error.HTTPError, ValueError):
            return None

    def ready(self, timeout=120):
        if not wait_for(lambda: (self.get("/health") or {}).get("mqtt_connected"), timeout):
            raise RuntimeError("API가 브로커에 붙지 않음")

    def delivered(self, cam, want, timeout):
        """API에 저장된 이 카메라의 이벤트 수. want에 닿으면 바로, 아니면 timeout까지 기다린 뒤의 값."""
        n = lambda: len(self.get(f"/api/events?camera_id={cam}&limit=200") or [])  # noqa: E731
        wait_for(lambda: n() >= want, timeout)
        return n()

    def mosquitto_version(self):
        out = sh(["docker", "exec", self.ids["broker"], "mosquitto", "-h"], check=False)
        first = ((out.stdout or "") + (out.stderr or "")).strip().split("\n")[0]
        return first.replace("mosquitto version", "").strip() or None


class Sender:
    """탐지기의 Publisher로 가짜 이벤트를 보낸다. 브로커가 받았다고 확인(PUBACK)한 수를 센다."""

    def __init__(self, stack, cam):
        from run import Publisher  # stream/run.py

        self.pub, self.cam, self.acks = Publisher(stack.mqtt, cam, "delivery-test"), cam, 0
        self.pub.c.on_publish = self._acked
        self.frame = np.full((180, 320, 3), 90, np.uint8)
        if not wait_for(self.pub.c.is_connected, 30, 0.2):
            raise RuntimeError("발행자가 브로커에 붙지 않음")

    def _acked(self, *args):
        self.acks += 1

    def send(self, n):
        for i in range(n):
            self.pub.event(i, time.time(), [1], [i], 1.0, [("head", [10, 10, 60, 60], 0.9)], self.frame)

    def wait_acked(self, n, timeout=15):
        return bool(wait_for(lambda: self.acks >= n, timeout, 0.1))

    def close(self):
        self.pub.close()

    def die(self):
        """프로세스가 죽은 것처럼: 네트워크 스레드를 멈추고, 보내지 못한 메시지는 메모리와 함께 버린다."""
        self.pub.c.loop_stop()


def after_restart(st, cam, n, wait):
    """브로커가 정상 재시작된 뒤에 발행. API가 다시 구독하는지 본다."""
    s = Sender(st, cam)
    st.docker("restart", "broker")
    time.sleep(15)  # 양쪽의 재접속 간격(최대 10초)보다 길게 기다린다
    st.ready()
    if not wait_for(s.pub.c.is_connected, 30, 0.2):
        raise RuntimeError("발행자가 다시 붙지 않음")
    s.send(n)
    got = st.delivered(cam, n, wait)
    s.close()
    return got, {}


def while_down(st, cam, n, wait, publisher_dies=False, rounds=1):
    """브로커가 꺼져 있는 동안 발행. 탐지기는 메시지를 메모리에 쌓아 둔다.

    브로커가 돌아온 뒤 탐지기와 API 중 누가 먼저 붙느냐에 따라 결과가 갈릴 수 있어, rounds번으로 나눠 돌린다.
    """
    per, got = n // rounds, []
    for r in range(rounds):
        c = f"{cam}r{r}"
        s = Sender(st, c)
        st.docker("stop", "broker")
        time.sleep(2)
        s.send(per)
        if publisher_dies:
            s.die()
        st.docker("start", "broker")
        got.append(st.delivered(c, per, wait if rounds == 1 else min(wait, 25)))
        if not publisher_dies:
            s.close()
        st.ready()
    return sum(got), {"per_round": got, "sent_per_round": per}


def api_down(st, cam, n, wait, how, hold):
    """API가 내려가 있는 동안 발행해 브로커가 보관하게 한 뒤, 브로커를 재시작(how)한다."""
    s = Sender(st, cam)
    st.docker("stop", "api")
    s.send(n)
    if not s.wait_acked(n):
        raise RuntimeError(f"브로커 확인 {s.acks}/{n}")
    time.sleep(hold)
    if how == "restart":
        st.docker("restart", "broker")
    else:
        st.docker("kill", "broker")
        st.docker("start", "broker")
    st.docker("start", "api")
    st.ready()
    got = st.delivered(cam, n, wait)
    s.close()
    return got, {}


SCENARIOS = [
    ("after_restart", "브로커 정상 재시작 → 그 뒤에 발행", after_restart, {}),
    ("while_down", "브로커가 꺼져 있는 동안 발행 (탐지기는 계속 실행, 5번으로 나눠서)", while_down, {"rounds": 5}),
    ("while_down_exit", "브로커가 꺼져 있는 동안 발행하고 탐지기가 종료", while_down, {"publisher_dies": True}),
    ("held_restart", "API 중지 중 발행(브로커가 보관) → 브로커 정상 재시작", api_down, {"how": "restart", "hold": 0}),
    ("held_kill_late", f"API 중지 중 발행 → {AUTOSAVE_S * 2}초 뒤 브로커 강제 종료", api_down,
     {"how": "kill", "hold": AUTOSAVE_S * 2}),
    ("held_kill_now", "API 중지 중 발행 → 곧바로 브로커 강제 종료", api_down, {"how": "kill", "hold": 0}),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=20, help="시나리오마다 보낼 이벤트 수")
    ap.add_argument("--wait", type=float, default=40, help="도착을 기다리는 최대 시간(초)")
    ap.add_argument("--mqtt-port", type=int, default=2883)
    ap.add_argument("--api-port", type=int, default=8800)
    ap.add_argument("--out", default="docs/service/delivery.json")
    a = ap.parse_args()

    run_id, rows, version = int(time.time()), [], None
    for ci, (label, conf) in enumerate(CONFIGS):
        st = Stack(conf, a.mqtt_port, a.api_port)
        print(f"\n== {label} · {conf}", flush=True)
        try:
            st.up()
            version = version or st.mosquitto_version()
            for key, title, fn, kw in SCENARIOS:
                cam, t = f"dt{run_id}c{ci}-{key}".replace("_", ""), time.time()
                row = {"config": label, "scenario": key, "title": title, "sent": a.n}
                try:
                    row["delivered"], extra = fn(st, cam, a.n, a.wait, **kw)
                    row.update(lost=a.n - row["delivered"], **extra)
                except Exception as e:  # noqa: BLE001
                    row["error"] = f"{type(e).__name__}: {e}"
                row["seconds"] = round(time.time() - t, 1)
                rows.append(row)
                print(f"  {title}: " + (row.get("error") or f"{row['delivered']}/{a.n} 도착"), flush=True)
                try:  # 다음 시나리오를 위해 둘 다 떠 있는 상태로 되돌린다
                    for s in ("broker", "api"):
                        st.docker("start", s)
                    st.ready()
                except RuntimeError as e:
                    print(f"  복구 실패, 이 설정의 남은 시나리오는 건너뜀: {e}", flush=True)
                    break
        finally:
            st.down()

    import paho.mqtt

    out = {"when": time.strftime("%Y-%m-%d %H:%M:%S"), "events_per_scenario": a.n, "wait_s": a.wait,
           "mosquitto": version, "paho_mqtt": paho.mqtt.__version__, "autosave_interval_s": AUTOSAVE_S,
           "configs": dict(CONFIGS), "rows": rows}
    Path(ROOT / a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(ROOT / a.out).write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")

    print(f"\n| 시나리오 | {' | '.join(c for c, _ in CONFIGS)} |\n|---|---|---|")
    for key, title, _, _ in SCENARIOS:
        cells = [next((r.get("error") or f"{r['delivered']}/{r['sent']}" for r in rows
                       if r["scenario"] == key and r["config"] == c), "실행 안 됨") for c, _ in CONFIGS]
        print(f"| {title} | {' | '.join(cells)} |")
    print("\n저장:", a.out)


if __name__ == "__main__":
    main()
