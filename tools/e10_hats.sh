#!/bin/bash
# E10 · 모자 오인 2차 시도. Open Images의 서로 다른 모자 착용자를 약한 라벨로 더해 다시 학습하고 전후를 비교한다.
# (E08은 모자 영상 6개, 모자 7~8종으로 해서 일반화하지 못했다. 방법은 data/oi_hats.py 맨 위에 적었다.)
#
#   bash tools/e10_hats.sh prep     이미지 받기 → 학습 라벨 만들기 → 학습 전 기준선   (15~30분, 약 1 GB 내려받음)
#   bash tools/e10_hats.sh train    학습(약 3시간) → 전후 비교 → 결과 커밋·푸시
#
# 판정 기준. 학습 전에 정했고, 넷을 모두 만족할 때만 '채택 후보'로 적는다.
#   1. Open Images 평가셋(학습에 없는 모자 착용자): 찾은 모자 중 helmet으로 오인한 비율이 v2의 절반 이하이고,
#      head로 맞게 찾은 수가 v2보다 줄지 않는다
#   2. 학습에 없는 영상 중 v3가 고치지 못한 둘(회색 모자 17171017, site2): helmet 판정 수가 각각 v2의 절반 이하
#   3. 기존 테스트셋 500장(head conf 0.10): TP가 524에서 6 넘게 줄지 않고, FP가 138에서 28 넘게 늘지 않고,
#      mAP50이 v2의 0.9226(train/evaluate.py 기준)에서 0.01 넘게 떨어지지 않는다
#   4. 진짜 안전모가 나오는 영상(site1, site3): helmet 판정 수가 v2보다 10% 넘게 줄지 않는다 (v3는 site1에서 93 → 72)
# 결과가 좋아도 이 스크립트는 배포 모델(weights/best.pt)을 바꾸지 않는다. 바꾸려면 README의 수치를 전부 다시 재야 한다.
cd "$(dirname "$0")/.." || exit 1
[ -f .venv/bin/activate ] && source .venv/bin/activate
set -e -o pipefail
shopt -s nullglob

DEV=${DEV:-mps}
export PYTHONUNBUFFERED=1
WORK=$HOME/datasets/oi_hats            # 받은 Open Images 파일
BASE=$HOME/datasets/hardhat2           # v2 학습 데이터. E08의 모자 영상 프레임은 넣지 않는다 (다양성의 효과만 보려고)
DST=$HOME/datasets/hardhat4
TEST=$HOME/datasets/hardhat2/hardhat.yaml
OUT=docs/eval/v4
OLD=weights/best.pt
RUN=runs/y11n_hardhat4
NEW=$RUN/weights/best.pt
V3=runs/y11n_hardhat3/weights/best.pt; [ -f "$V3" ] || V3=""
mkdir -p "$OUT"
exec > >(tee -a "$OUT/e10_log.txt") 2>&1
step() { echo; echo "== $(date '+%H:%M:%S') $*"; }

publish() {   # 결과 파일 중 있는 것만 커밋한다. 이미지 모음(sheets)과 로그는 올리지 않는다
  local files=()
  for f in "$@"; do [ -f "$f" ] && files+=("$f"); done
  [ ${#files[@]} -gt 0 ] || return 0
  git add -f "${files[@]}"
  git diff --cached --quiet && { echo "바뀐 결과 없음"; return 0; }
  git commit -q -m "$MSG" -- "${files[@]}"
  if git pull -q --rebase --autostash && git push -q; then echo "결과를 저장소에 올렸습니다."
  else echo "푸시 실패. 결과는 $OUT 에 있습니다. (git pull --rebase && git push 를 직접 실행해 주세요)"; fi
}

case "${1:-}" in
prep)
  [ -f "$OLD" ] || { echo "$OLD 가 없습니다"; exit 1; }
  [ -f "$TEST" ] || { echo "$TEST 가 없습니다 (기존 데이터셋)"; exit 1; }
  step "1/3 Open Images에서 '모자 있음 + 안전모 없음' 이미지를 고르고 받기"
  python data/oi_hats.py fetch --work "$WORK" --report "$OUT/oi_fetch_report.json"
  step "2/3 학습 라벨 만들기 (v2가 찾은 머리 박스 → head)"
  python data/oi_hats.py label --work "$WORK" --base "$BASE" --dst "$DST" --weights "$OLD" --device "$DEV" \
    --sheets "$OUT/sheets" --stats "$OUT/oi_label_stats.json"
  step "3/3 학습 전 기준선: 학습에 쓰지 않는 모자 이미지에서 지금 모델의 판정"
  python data/oi_hats.py eval --work "$WORK" --weights "$OLD" $V3 --device "$DEV" \
    --sheets "$OUT/sheets" --out "$OUT/oi_hats_eval_before.json"
  MSG="exp: E10 준비 - Open Images 모자 이미지 선별·라벨 집계와 학습 전 기준선"
  publish "$OUT/oi_fetch_report.json" "$OUT/oi_label_stats.json" "$OUT/oi_hats_eval_before.json"
  echo; echo "준비 끝. 확인용 이미지: $OUT/sheets  ·  다음: bash tools/e10_hats.sh train"
  ;;
train)
  [ -f "$DST/hardhat4.yaml" ] || { echo "먼저 bash tools/e10_hats.sh prep 을 실행하세요"; exit 1; }
  KEEP=""; command -v caffeinate > /dev/null && KEEP="caffeinate -i"   # 학습 중 잠들지 않게 (macOS)
  step "1/5 학습 (v2와 같은 설정, 80 epoch)"
  if [ -f "$RUN/.done" ]; then echo "끝난 학습이 있어 건너뜀: $RUN"
  elif [ -f "$RUN/weights/last.pt" ]; then $KEEP python train/train.py --data "$DST/hardhat4.yaml" --name y11n_hardhat4 --device "$DEV" --resume
  elif [ -d "$RUN" ]; then echo "$RUN 폴더가 이미 있는데 가중치가 없습니다. 폴더를 옮기거나 지운 뒤 다시 실행하세요."; exit 1
  else $KEEP python train/train.py --data "$DST/hardhat4.yaml" --name y11n_hardhat4 --device "$DEV"; fi
  [ -f "$NEW" ] || { echo "학습 결과($NEW)가 없습니다"; exit 1; }
  touch "$RUN/.done"
  cp "$RUN/results.csv" "$OUT/train_results.csv"

  step "2/5 영상별 helmet 판정 (v2, v3, v4)"
  VIDEOS=(caps_videos/*.mp4 caps_videos/*.mov caps_videos/*.m4v)
  for v in samples/site1.mp4 samples/site2.mp4 samples/site3.mp4; do [ -f "$v" ] && VIDEOS+=("$v"); done
  python tools/count_helmet.py --weights "$OLD" $V3 "$NEW" --device "$DEV" --videos "${VIDEOS[@]}" --out "$OUT/helmet_count.json"
  step "3/5 기존 테스트셋 성능 (v4)"
  python train/evaluate.py --weights "$NEW" --data "$TEST" --out "$OUT" --device "$DEV"
  step "4/5 head 임계값 sweep (v4)"
  python tools/threshold_sweep.py --weights "$NEW" --data "$TEST" --device "$DEV" \
    --out "$OUT/threshold_sweep.json" --plot "$OUT/head_threshold.png"
  step "5/5 Open Images 평가셋 (v2, v3, v4)"
  python data/oi_hats.py eval --work "$WORK" --weights "$OLD" $V3 "$NEW" --device "$DEV" \
    --sheets "$OUT/sheets" --out "$OUT/oi_hats_eval.json"
  MSG="exp: E10 - Open Images 모자 이미지 추가 학습(v4) 전후 비교 결과"
  publish "$OUT/train_results.csv" "$OUT/helmet_count.json" "$OUT/metrics.json" "$OUT/errors_by_class.json" \
    "$OUT/threshold_sweep.json" "$OUT/oi_hats_eval.json"
  echo; echo "끝. 결과: $OUT"
  ;;
*)
  sed -n '2,16p' "$0"; exit 1 ;;
esac
