#!/bin/bash
# Day 6 일괄 실행: 설치 → 코드 생성 → 단위 테스트 → ultralytics와 일치 확인 → gRPC 측정
#                 → docker compose 기동·검사 → 결과 커밋
# 사용: bash tools/day6_up.sh [샘플 영상 경로]      (기본 samples/site1.mp4)
# 결과: docs/service/ 아래 (parity.json, benchmark_rpc.json, smoke.json, day6_log.txt ...)
cd "$(dirname "$0")/.." || exit 1
[ -f .venv/bin/activate ] && source .venv/bin/activate

SAMPLE="${1:-samples/site1.mp4}"
if [ ! -f "$SAMPLE" ]; then echo "샘플 영상이 없습니다: $SAMPLE"; exit 1; fi
SAMPLE="$(cd "$(dirname "$SAMPLE")" && pwd)/$(basename "$SAMPLE")"   # compose 볼륨에는 절대 경로가 필요하다
export SAMPLE
OUT=docs/service
mkdir -p "$OUT"
LOG="$OUT/day6_log.txt"
: > "$LOG"
step() { echo; echo "== $*"; echo "== $*" >> "$LOG"; }
HAS_DOCKER=0
docker info > /dev/null 2>&1 && HAS_DOCKER=1
# 이전에 띄운 것이 포트(50051, 8000, 1883)를 잡고 있으면 측정이 섞이므로 먼저 내린다
[ $HAS_DOCKER = 1 ] && docker compose down -v >> "$LOG" 2>&1
# 다른 프로그램이 쓰는 포트는 피한다 (비어 있는 다음 번호를 쓴다)
pick_port() { p=$1; while lsof -nP -iTCP:"$p" -sTCP:LISTEN > /dev/null 2>&1; do p=$((p + 1)); done; echo "$p"; }
export API_PORT=$(pick_port 8000) MQTT_PORT=$(pick_port 1883) GRPC_PORT=$(pick_port 50051)
BENCH_PORT=$(pick_port 50061)
echo "포트: API $API_PORT · MQTT $MQTT_PORT · gRPC $GRPC_PORT" | tee -a "$LOG"

step "1/7 ONNX 가중치 (weights/best.pt 에서 내보내기)"
if [ ! -f weights/best.onnx ]; then
  yolo export model=weights/best.pt format=onnx imgsz=640 >> "$LOG" 2>&1
fi
ls -l weights | tee -a "$LOG"
[ -f weights/best.onnx ] || { echo "weights/best.onnx 를 만들지 못했습니다. $LOG 를 확인하세요."; exit 1; }

step "2/7 패키지 설치"
pip install -q grpcio grpcio-tools "paho-mqtt>=2.0" fastapi uvicorn pytest 2>&1 | tail -3 | tee -a "$LOG"

step "3/7 Protobuf·gRPC 코드 생성"
bash tools/gen_proto.sh 2>&1 | tee -a "$LOG"

step "4/7 단위 테스트"
python -m pytest -q tests 2>&1 | tail -8 | tee -a "$LOG"

step "5/7 직접 짠 추론 코드가 ultralytics와 같은 결과를 내는지"
VIDEOS=""
for v in samples/site1.mp4 samples/site2.mp4 samples/site3.mp4; do [ -f "$v" ] && VIDEOS="$VIDEOS $v"; done
[ -z "$VIDEOS" ] && VIDEOS="$SAMPLE"
python tools/check_parity.py --weights weights/best.onnx --videos $VIDEOS --out "$OUT/parity.json" 2>&1 \
  | grep -v "^$" | tail -30 | tee -a "$LOG"

step "6/7 gRPC 추론 서버 측정 (이 기계에서 직접 실행)"
python service/grpc_server.py --weights weights/best.onnx --port "$BENCH_PORT" >> "$LOG" 2>&1 &
SERVER_PID=$!
python tools/bench_rpc.py --video "$SAMPLE" --weights weights/best.onnx --target "localhost:$BENCH_PORT" \
  --out "$OUT/benchmark_rpc.json" 2>&1 | tail -12 | tee -a "$LOG"
kill $SERVER_PID 2> /dev/null
wait $SERVER_PID 2> /dev/null

step "7/7 docker compose 로 전체 기동 후 검사"
if [ $HAS_DOCKER = 1 ]; then
  docker compose up -d --build 2>&1 | tail -20 | tee -a "$LOG"
  python tools/smoke_test.py --video "$SAMPLE" --api "http://localhost:$API_PORT" --mqtt "localhost:$MQTT_PORT" \
    --out "$OUT/smoke.json" 2>&1 | tee -a "$LOG"
  {
    echo "-- docker compose ps"; docker compose ps --format "table {{.Service}}\t{{.State}}\t{{.Status}}"
    echo "-- docker stats"; docker stats --no-stream --format "table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}"
    echo "-- image"; docker image ls edge-safety-vision --format "{{.Repository}}:{{.Tag}} {{.Size}}"
    echo "-- detector log"; docker compose logs --no-log-prefix --tail 25 detector
    echo "-- api log"; docker compose logs --no-log-prefix --tail 25 api
    echo "-- camera log"; docker compose logs --no-log-prefix --tail 10 camera
  } >> "$LOG" 2>&1
  docker stats --no-stream --format "table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}" > "$OUT/docker_stats.txt" 2>&1
  docker image ls edge-safety-vision --format "{{.Repository}}:{{.Tag}} {{.Size}}" >> "$OUT/docker_stats.txt" 2>&1
  docker compose exec -T api pip freeze > "$OUT/pip_freeze.txt" 2> /dev/null
  python tools/bench_rpc.py --video "$SAMPLE" --weights weights/best.onnx --target "localhost:$GRPC_PORT" --n 100 \
    --out "$OUT/benchmark_rpc_docker.json" 2>&1 | tail -8 | tee -a "$LOG"
  # 검사하면서 넣은 가짜 이벤트를 지우고 깨끗한 상태로 다시 띄워 둔다
  docker compose down -v >> "$LOG" 2>&1
  docker compose up -d >> "$LOG" 2>&1
  DOCKER_MSG="관제 화면: http://localhost:$API_PORT   (끄려면: docker compose down)"
  echo "$DOCKER_MSG" >> "$LOG"
else
  DOCKER_MSG="Docker가 실행 중이 아니어서 7단계는 건너뛰었습니다. Docker Desktop(또는 OrbStack)을 켠 뒤 다시 실행해 주세요."
  echo "$DOCKER_MSG" >> "$LOG"
fi

step "결과 커밋"
git add -f weights/best.onnx "$OUT"
git commit -q -m "exp: Day 6 서비스 검증 결과 (일치 확인, gRPC 측정, compose 검사)" && \
  git pull -q --rebase && git push -q && echo "푸시 완료"
echo
echo "완료. $DOCKER_MSG"
