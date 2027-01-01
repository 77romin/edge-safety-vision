#!/bin/bash
# Day 6 두 번째 실행. 첫 실행(docs/service/run1)에서 드러난 문제를 고친 뒤 다시 확인하고,
# 컨테이너에서 추론 스레드를 몇 개 쓰는 게 맞는지 잰다.
# 사용: bash tools/day6_tune.sh [샘플 영상 경로]      (기본 samples/site1.mp4)
cd "$(dirname "$0")/.." || exit 1
[ -f .venv/bin/activate ] && source .venv/bin/activate

SRC="${1:-samples/site1.mp4}"
if [ ! -f "$SRC" ]; then echo "샘플 영상이 없습니다: $SRC"; exit 1; fi
if ! docker info > /dev/null 2>&1; then echo "Docker가 실행 중이 아닙니다. 켠 뒤 다시 실행해 주세요."; exit 1; fi
OUT=docs/service
mkdir -p "$OUT"
LOG="$OUT/day6_tune_log.txt"
: > "$LOG"
step() { echo; echo "== $*"; echo "== $*" >> "$LOG"; }
docker compose down -v >> "$LOG" 2>&1
pick_port() { p=$1; while lsof -nP -iTCP:"$p" -sTCP:LISTEN > /dev/null 2>&1; do p=$((p + 1)); done; echo "$p"; }
export API_PORT=$(pick_port 8000) MQTT_PORT=$(pick_port 1883) GRPC_PORT=$(pick_port 50051)
BENCH_PORT=$(pick_port 50061)
echo "포트: API $API_PORT · MQTT $MQTT_PORT · gRPC $GRPC_PORT · Docker CPU $(docker info --format '{{.NCPU}}')개" | tee -a "$LOG"

step "1/8 샘플을 1080p 스트림용으로 변환 (처음 한 번만)"
PREP="$(bash tools/prep_sample.sh "$SRC" 2>> "$LOG" | tail -1)"
[ -f "$PREP" ] || { echo "변환 실패. $LOG 를 확인하세요."; exit 1; }
export SAMPLE="$(cd "$(dirname "$PREP")" && pwd)/$(basename "$PREP")"
export CAMERA_CONFIG=./docker/mediamtx.copy.yml   # 재인코딩 없이 송출
echo "$SAMPLE" | tee -a "$LOG"

step "2/8 코드 생성 · 단위 테스트"
bash tools/gen_proto.sh >> "$LOG" 2>&1
python -m pytest -q tests 2>&1 | tail -3 | tee -a "$LOG"

step "3/8 ultralytics 결과와 일치하는지 (NMS 기준 수정 후)"
VIDEOS=""
for v in samples/site1.mp4 samples/site2.mp4 samples/site3.mp4; do [ -f "$v" ] && VIDEOS="$VIDEOS $v"; done
[ -z "$VIDEOS" ] && VIDEOS="$SRC"
python tools/check_parity.py --weights weights/best.onnx --videos $VIDEOS --out "$OUT/parity.json" 2>&1 \
  | grep -v "^$" | tail -16 | tee -a "$LOG"

step "4/8 gRPC 추론 서버 측정 (이 기계에서 직접 실행)"
python service/grpc_server.py --weights weights/best.onnx --port "$BENCH_PORT" >> "$LOG" 2>&1 &
SERVER_PID=$!
python tools/bench_rpc.py --video "$SAMPLE" --weights weights/best.onnx --target "localhost:$BENCH_PORT" \
  --out "$OUT/benchmark_rpc.json" 2>&1 | tail -7 | tee -a "$LOG"
kill $SERVER_PID 2> /dev/null
wait $SERVER_PID 2> /dev/null

step "5/8 스레드 수에 따른 추론 속도 · CPU 사용량 (이 기계 / 컨테이너, 다른 부하 없이)"
echo "-- 이 기계" | tee -a "$LOG"
python tools/bench_threads.py --out "$OUT/threads_native.json" 2>&1 | tee -a "$LOG"
docker compose build 2>&1 | tail -3 >> "$LOG"
echo "-- 컨테이너" | tee -a "$LOG"
docker run --rm -v "$PWD/tools:/app/tools:ro" edge-safety-vision:local \
  python tools/bench_threads.py 2>&1 > "$OUT/threads_docker.json" | tee -a "$LOG"

step "6/8 docker compose 로 전체 기동 후 검사"
docker compose up -d 2>&1 | tail -6 >> "$LOG"
python tools/smoke_test.py --video "$SAMPLE" --api "http://localhost:$API_PORT" --mqtt "localhost:$MQTT_PORT" \
  --out "$OUT/smoke.json" 2>&1 | tee -a "$LOG"

step "7/8 파이프라인에서 스레드 설정 비교 (설정마다 약 1분)"
python tools/sweep_pipeline.py --api "http://localhost:$API_PORT" --out "$OUT/pipeline_sweep.json" 2>&1 | tee -a "$LOG"

step "8/8 상태 기록 · 커밋"
sleep 20
{
  echo "-- docker compose ps"; docker compose ps --format "table {{.Service}}\t{{.State}}\t{{.Status}}"
  echo "-- docker stats (선택된 설정으로 실행 중)"
  docker stats --no-stream --format "table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}" | grep -E "NAME|edge-safety-vision"
  echo "-- image"; docker image ls edge-safety-vision --format "{{.Repository}}:{{.Tag}} {{.Size}}"
  echo "-- detector log"; docker compose logs --no-log-prefix --tail 12 detector
  echo "-- camera log"; docker compose logs --no-log-prefix --tail 8 camera
} >> "$LOG" 2>&1
docker stats --no-stream --format "table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}" | grep -E "NAME|edge-safety-vision" > "$OUT/docker_stats.txt" 2>&1
docker image ls edge-safety-vision --format "{{.Repository}}:{{.Tag}} {{.Size}}" >> "$OUT/docker_stats.txt" 2>&1
echo "관제 화면: http://localhost:$API_PORT" >> "$LOG"
git add "$OUT"
git commit -q -m "exp: Day 6 조정 후 재검증 (일치 확인, 스레드 설정 비교, compose 검사)" && \
  git pull -q --rebase && git push -q && echo "푸시 완료"
echo
echo "완료. 관제 화면: http://localhost:$API_PORT   (끄려면: docker compose down)"
