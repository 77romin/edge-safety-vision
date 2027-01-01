#!/bin/bash
# 샘플 영상을 CCTV 스트림처럼 다듬는다: 1080p · 30fps · H.264 · B프레임 없음 · 1초마다 키프레임 · 소리 없음.
# 이렇게 해 두면 송출할 때 다시 인코딩할 필요가 없다 (docker/mediamtx.copy.yml).
# 사용: bash tools/prep_sample.sh samples/site1.mp4   → samples/site1_1080p.mp4
set -e
IN="${1:?영상 파일 경로를 주세요}"
OUT="${IN%.*}_1080p.mp4"
if [ -f "$OUT" ]; then echo "$OUT"; exit 0; fi
ffmpeg -hide_banner -loglevel error -y -i "$IN" -an -vf "scale=1920:-2,fps=30" \
  -c:v libx264 -preset fast -crf 20 -bf 0 -g 30 -pix_fmt yuv420p "$OUT"
echo "$OUT"
