"""영상에 탐지 결과를 그려 README용 GIF/MP4로 저장.

사용:
    python tools/demo_gif.py --weights runs/y11n_hardhat2/weights/best.pt \
        --video samples/site1.mp4 --out docs/assets/demo_site1 --start 3 --seconds 8

출력: <out>.mp4, <out>.gif (README용, 가로 480px·8fps·64색. 8초에 3~4MB)
색상: helmet = 초록, head(미착용) = 빨강. 좌상단에 프레임별 추론 시간(ms) 표시.
GIF 변환에는 ffmpeg가 필요하다 (brew install ffmpeg).
"""
import argparse
import subprocess
from pathlib import Path

import cv2
from ultralytics import YOLO

COLORS = {"helmet": (60, 200, 60), "head": (40, 40, 230)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", required=True)
    ap.add_argument("--video", required=True)
    ap.add_argument("--out", required=True, help="확장자 없이 경로")
    ap.add_argument("--start", type=float, default=0, help="시작 초")
    ap.add_argument("--seconds", type=float, default=8, help="길이(초)")
    ap.add_argument("--conf", type=float, default=0.35)
    ap.add_argument("--device", default=None)
    ap.add_argument("--gif-width", type=int, default=480)
    ap.add_argument("--gif-fps", type=int, default=8)
    ap.add_argument("--draw-width", type=int, default=1280, help="이 폭으로 줄인 뒤 박스를 그린다 (4K 원본에서 선이 안 보이는 문제 방지)")
    a = ap.parse_args()

    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    model = YOLO(a.weights)
    cap = cv2.VideoCapture(a.video)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cap.set(cv2.CAP_PROP_POS_MSEC, a.start * 1000)
    mp4 = out.with_suffix(".mp4")
    tmp = out.with_name(out.name + "_raw.mp4")
    k = min(1.0, a.draw_width / w)  # 추론은 원본으로, 그리기는 축소본에
    ow, oh = int(w * k) // 2 * 2, int(h * k) // 2 * 2
    writer = cv2.VideoWriter(str(tmp), cv2.VideoWriter_fourcc(*"mp4v"), fps, (ow, oh))

    n_max, n = int(a.seconds * fps), 0
    while n < n_max:
        ok, frame = cap.read()
        if not ok:
            break
        r = model.predict(frame, conf=a.conf, device=a.device, verbose=False)[0]
        frame = cv2.resize(frame, (ow, oh)) if k < 1 else frame
        heads = 0
        for c, b, s in zip(r.boxes.cls.tolist(), r.boxes.xyxy.tolist(), r.boxes.conf.tolist()):
            name = model.names[int(c)]
            col = COLORS.get(name, (200, 200, 200))
            heads += name == "head"
            x1, y1, x2, y2 = (int(v * k) for v in b)
            cv2.rectangle(frame, (x1, y1), (x2, y2), col, 2)
            cv2.putText(frame, f"{name} {s:.2f}", (x1, max(14, y1 - 5)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, col, 2)
        label = f"infer {r.speed['inference']:.1f} ms | no-helmet {heads}"
        cv2.rectangle(frame, (0, 0), (330, 28), (0, 0, 0), -1)
        cv2.putText(frame, label, (8, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1)
        writer.write(frame)
        n += 1
    writer.release()
    cap.release()

    # 브라우저 재생 가능한 H.264로 재인코딩 + GIF 생성
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(tmp), "-c:v", "libx264",
                    "-preset", "veryfast", "-pix_fmt", "yuv420p", str(mp4)], check=True)
    vf = f"fps={a.gif_fps},scale={a.gif_width}:-1:flags=lanczos,split[s0][s1];[s0]palettegen=max_colors=64[p];[s1][p]paletteuse=dither=bayer:bayer_scale=5"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(mp4), "-vf", vf, str(out.with_suffix(".gif"))],
                   check=True)
    tmp.unlink()
    print("saved:", mp4, out.with_suffix(".gif"), f"({n} frames)")


if __name__ == "__main__":
    main()
