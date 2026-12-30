#!/bin/bash
# 샘플 영상을 가짜 CCTV처럼 RTSP로 반복 송출한다.
# 먼저 다른 터미널에서 `mediamtx stream/mediamtx.yml` 을 실행해 둔다 (기본 포트 8554).
#
# 사용: bash stream/publish.sh samples/site1.mp4 [cam1]
set -e
VIDEO="${1:?영상 파일 경로를 주세요}"
NAME="${2:-cam1}"
# -re: 실제 재생 속도로 송출 / B프레임 제거·짧은 GOP: 수신 지연을 줄인다
ffmpeg -hide_banner -loglevel warning -re -stream_loop -1 -i "$VIDEO" \
  -an -vf scale=1920:-2 -c:v libx264 -preset veryfast -tune zerolatency -bf 0 -g 30 -pix_fmt yuv420p \
  -f rtsp -rtsp_transport tcp "rtsp://localhost:8554/$NAME"
