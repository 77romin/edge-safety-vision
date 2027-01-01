#!/bin/bash
# README용 자료를 만든다. 원본 샘플 영상이 이 기계에만 있어서 여기서 돌린다.
#   1) 대표 영상 (실시간 탐지 화면)         → docs/assets/src/hero.mp4
#   2) 인식 과정 4컷                         → docs/assets/steps/
#   3) 관제 화면 타임랩스 (실제 시스템 화면) → docs/assets/src/dashboard.mp4
#   4) Downloads 의 results_vlm*.zip 에서 결과 파일(글자 파일만) 수거 → docs/vlm/raw/
# 사용: bash tools/readme_assets.sh [샘플 영상 경로]      (기본 samples/site1.mp4)
cd "$(dirname "$0")/.." || exit 1
[ -f .venv/bin/activate ] && source .venv/bin/activate

SRC="${1:-samples/site1.mp4}"
if [ ! -f "$SRC" ]; then echo "샘플 영상이 없습니다: $SRC"; exit 1; fi
OUT=docs/assets
mkdir -p "$OUT/src" "$OUT/steps" docs/service
LOG=docs/service/readme_assets_log.txt
: > "$LOG"
step() { echo; echo "== $*"; echo "== $*" >> "$LOG"; }
PREP="$(bash tools/prep_sample.sh "$SRC" 2>> "$LOG" | tail -1)"
[ -f "$PREP" ] || { echo "샘플 변환 실패. $LOG 를 확인하세요."; exit 1; }
PREP_ABS="$(cd "$(dirname "$PREP")" && pwd)/$(basename "$PREP")"

step "1/4 대표 영상"
rm -rf /tmp/esv-hero /tmp/esv_hero_raw.mp4
python stream/run.py --source "$PREP" --weights weights/best.onnx --backend ort \
  --save-video /tmp/esv_hero_raw.mp4 --save-fps 30 --max-seconds 14 --out /tmp/esv-hero 2>&1 | tail -30 >> "$LOG"
ffmpeg -hide_banner -loglevel error -y -i /tmp/esv_hero_raw.mp4 -vf "scale=960:-2" \
  -c:v libx264 -preset slow -crf 24 -pix_fmt yuv420p -an "$OUT/src/hero.mp4" 2>> "$LOG"
cp /tmp/esv-hero/summary.json "$OUT/src/hero_summary.json" 2>> "$LOG"
ls -l "$OUT/src/hero.mp4" | tee -a "$LOG"

step "2/4 인식 과정 4컷"
python tools/readme_steps.py --video "$PREP" --weights weights/best.onnx --out "$OUT/steps" 2>&1 | tee -a "$LOG" | head -12

step "3/4 관제 화면 타임랩스"
if docker info > /dev/null 2>&1; then
  pip install -q playwright 2>&1 | tail -2 >> "$LOG"
  docker compose down -v >> "$LOG" 2>&1
  pick_port() { p=$1; while lsof -nP -iTCP:"$p" -sTCP:LISTEN > /dev/null 2>&1; do p=$((p + 1)); done; echo "$p"; }
  export API_PORT=$(pick_port 8000) MQTT_PORT=$(pick_port 1883) GRPC_PORT=$(pick_port 50051)
  export SAMPLE="$PREP_ABS" CAMERA_CONFIG=./docker/mediamtx.copy.yml
  # 탐지기 없이 먼저 띄워 빈 화면부터 찍고, 녹화 중에 탐지기를 켠다
  docker compose up -d --build broker camera inference api >> "$LOG" 2>&1
  for i in $(seq 1 60); do curl -sf "http://localhost:$API_PORT/health" > /dev/null && break; sleep 1; done
  FRAMES="$(mktemp -d)"
  python tools/record_dashboard.py --url "http://localhost:$API_PORT" --out "$FRAMES" --seconds 34 >> "$LOG" 2>&1 &
  REC_PID=$!
  sleep 5
  docker compose up -d detector >> "$LOG" 2>&1
  wait $REC_PID
  if ls "$FRAMES"/f_000.jpg > /dev/null 2>&1; then
    ffmpeg -hide_banner -loglevel error -y -framerate 2 -i "$FRAMES/f_%03d.jpg" \
      -c:v libx264 -preset slow -crf 22 -pix_fmt yuv420p "$OUT/src/dashboard.mp4" 2>> "$LOG"
    ls -l "$OUT/src/dashboard.mp4" | tee -a "$LOG"
  else
    echo "화면 녹화 실패 (Chrome 또는 playwright 문제). $LOG 확인" | tee -a "$LOG"
  fi
  curl -s "http://localhost:$API_PORT/api/cameras" >> "$LOG" 2>&1
  docker compose down -v >> "$LOG" 2>&1
else
  echo "Docker가 실행 중이 아니어서 건너뜁니다." | tee -a "$LOG"
fi

step "4/4 results_vlm.zip 수거"
ZIP="$(ls -t "$HOME"/Downloads/results_vlm*.zip 2> /dev/null | head -1)"
if [ -n "$ZIP" ]; then
  python - "$ZIP" docs/vlm/raw <<'PY' 2>&1 | tee -a "$LOG"
import sys, zipfile
from pathlib import Path
src, dst = sys.argv[1], Path(sys.argv[2])
keep = (".json", ".jsonl", ".csv", ".txt", ".md")
with zipfile.ZipFile(src) as z:
    infos = [i for i in z.infolist() if not i.is_dir()]
    picked = [i for i in infos if i.filename.lower().endswith(keep) and i.file_size < 5_000_000 and ".." not in i.filename]
    for i in picked:
        out = dst / i.filename.lstrip("/")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(z.read(i))
    dst.mkdir(parents=True, exist_ok=True)
    (dst / "_zip_listing.txt").write_text("\n".join(f"{i.file_size:>10}  {i.filename}" for i in infos) + "\n")
    print(f"{Path(src).name}: 전체 {len(infos)}개 중 글자 파일 {len(picked)}개를 {dst} 로 복사")
PY
else
  echo "Downloads 에 results_vlm*.zip 이 없습니다." | tee -a "$LOG"
fi

step "커밋"
git add "$OUT/src" "$OUT/steps" "$LOG"
[ -d docs/vlm/raw ] && git add docs/vlm/raw
git commit -q -m "docs: README용 자료 (대표 영상, 인식 과정 4컷, 관제 화면 타임랩스)" && \
  git pull -q --rebase && git push -q && echo "푸시 완료"
echo
echo "완료."
