#!/bin/bash
# 모자 데이터 추가 학습(v3) 전후 비교를 한 번에 실행하고 결과를 커밋한다.
# 사용: bash tools/compare_v3.sh   (가상환경을 켠 상태에서, 프로젝트 폴더에서)
set -e
OLD=weights/best.pt
NEW=runs/y11n_hardhat3/weights/best.pt
DATA=$HOME/datasets/hardhat2/hardhat.yaml     # 기존 테스트셋 (v3 학습에 쓰지 않음)
DEV=${DEV:-mps}
CAP=$(ls caps_videos/*17171017* | head -1)    # 학습에서 뺀 모자 영상
CAP2=$(ls caps_videos/*5043690* | head -1)

echo "== 1/4 영상별 helmet 판정 (전/후)"
python tools/count_helmet.py --weights $OLD $NEW --device $DEV \
  --videos "$CAP" "$CAP2" samples/site1.mp4 samples/site2.mp4 samples/site3.mp4 \
  --out docs/eval/helmet_count_v3.json

echo "== 2/4 기존 테스트셋 성능 (v3)"
python train/evaluate.py --weights $NEW --data $DATA --out docs/eval/v3 --device $DEV

echo "== 3/4 head 임계값 sweep (v3)"
python tools/threshold_sweep.py --weights $NEW --data $DATA --device $DEV \
  --out docs/eval/v3/threshold_sweep.json --plot docs/assets/head_threshold_v3.png

echo "== 4/4 전후 GIF"
python tools/demo_gif.py --weights $OLD --video "$CAP" --out docs/assets/cap_before --seconds 5 --device $DEV
python tools/demo_gif.py --weights $NEW --video "$CAP" --out docs/assets/cap_after --seconds 5 --device $DEV
python tools/demo_gif.py --weights $OLD --video samples/site2.mp4 --out docs/assets/site2_before --seconds 5 --device $DEV
python tools/demo_gif.py --weights $NEW --video samples/site2.mp4 --out docs/assets/site2_after --seconds 5 --device $DEV
python tools/demo_gif.py --weights $NEW --video samples/site1.mp4 --out docs/assets/site1_after --seconds 8 --device $DEV

echo "== 결과 커밋"
git add -f docs/eval/helmet_count_before.json docs/eval/helmet_count_v3.json \
  docs/eval/v3/metrics.json docs/eval/v3/errors_by_class.json docs/eval/v3/threshold_sweep.json \
  docs/assets/head_threshold_v3.png docs/assets/cap_before.gif docs/assets/cap_after.gif \
  docs/assets/site2_before.gif docs/assets/site2_after.gif docs/assets/site1_after.gif
git commit -q -m "exp: 모자 데이터 추가 학습(v3) 전후 비교 결과"
git pull -q --rebase && git push -q
echo "완료. 결과가 레포에 올라갔습니다."
