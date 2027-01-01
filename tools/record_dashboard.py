"""떠 있는 관제 화면을 일정 간격으로 찍어 프레임으로 저장한다 (README용 타임랩스).

실제 시스템 화면을 그대로 찍는다. 설치된 Chrome을 화면 없이(headless) 띄워 쓴다.
필요: pip install playwright   (브라우저를 따로 내려받지 않고 --channel chrome 으로 설치된 Chrome 사용)

사용: python tools/record_dashboard.py --url http://localhost:8000 --out /tmp/frames --seconds 30
"""
import argparse
import time
from pathlib import Path

from playwright.sync_api import sync_playwright


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:8000")
    ap.add_argument("--out", required=True)
    ap.add_argument("--seconds", type=float, default=30)
    ap.add_argument("--interval", type=float, default=0.5)
    ap.add_argument("--width", type=int, default=1280)
    ap.add_argument("--height", type=int, default=760)
    ap.add_argument("--channel", default="chrome", help="chrome = 설치된 Chrome. 빈 문자열이면 playwright 기본 브라우저")
    a = ap.parse_args()

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel=a.channel or None, headless=True)
        page = browser.new_page(viewport={"width": a.width, "height": a.height})
        page.goto(a.url, wait_until="load")
        t0, n = time.time(), 0
        while time.time() - t0 < a.seconds:
            page.screenshot(path=str(out / f"f_{n:03d}.jpg"), type="jpeg", quality=88)
            n += 1
            time.sleep(max(0.0, t0 + n * a.interval - time.time()))
        browser.close()
    print(f"{n}장 저장: {out}")


if __name__ == "__main__":
    main()
