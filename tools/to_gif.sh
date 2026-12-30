#!/bin/bash
# 영상을 README용 GIF로 변환한다 (가로 720px, 12fps, 팔레트 최적화).
# 사용: bash tools/to_gif.sh <입력.mp4> <출력.gif> [시작초=0] [길이초=8]
set -e
IN="${1:?입력 영상}"; OUT="${2:?출력 gif}"; SS="${3:-0}"; T="${4:-8}"
mkdir -p "$(dirname "$OUT")"
ffmpeg -y -hide_banner -loglevel error -ss "$SS" -t "$T" -i "$IN" \
  -vf "fps=12,scale=720:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=128[p];[b][p]paletteuse=dither=bayer" "$OUT"
ls -lh "$OUT"
