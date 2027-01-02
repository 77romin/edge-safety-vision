"""설계 다이어그램 3개의 HTML(인라인 SVG)을 만든다.

diagram-design 스킬(https://github.com/cathrynlavery/diagram-design)의 규칙과 blueprint 스타일을 따른다.
좌표를 손으로 고치기 쉽도록 그림마다 숫자를 그대로 적었다. 다시 만들려면:

    python docs/diagrams/make_design_diagrams.py            # → docs/diagrams/*.html
    (스킬의 scripts/self_check.py, verify_geometry.py 로 검사한 뒤 export_png.py 로 PNG를 뽑는다)
"""
from pathlib import Path

OUT = Path(__file__).resolve().parent

# blueprint 스타일의 색 (밝은 바탕 / 어두운 바탕)
SKINS = {
    "light": dict(paper="#f4f7fb", ink="#1a2744", muted="#3d4f72", soft="#4a6285", rule_solid="#b7c3d4",
                  accent="#1b4f9c", white="#ffffff", rgb="26,39,68", accent_rgb="27,79,156"),
    "dark": dict(paper="#1b2436", ink="#f4f7fb", muted="#b7c3d4", soft="#8fa0b8", rule_solid="rgba(183,195,212,0.25)",
                 accent="#7eb3f0", white="#243044", rgb="244,247,251", accent_rgb="126,179,240"),
}
SANS = "'Geist', system-ui, sans-serif"
MONO = "'Geist Mono', ui-monospace, monospace"
FONT_LINK = ("https://fonts.googleapis.com/css2?family=Geist:wght@400;500;600"
             "&family=Geist+Mono:wght@400;500;600&display=swap")


class Svg:
    def __init__(self, skin, slug, title, desc, w, h, markers=True):
        self.c = SKINS[skin]
        self.slug, self.w, self.h = slug, w, h
        c = self.c
        self.parts = [
            f'<svg viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" role="img" '
            f'aria-labelledby="{slug}-title {slug}-desc">',
            f'<title id="{slug}-title">{title}</title>',
            f'<desc id="{slug}-desc">{desc}</desc>',
            '<defs>' if markers else '',
            f'<marker id="arrow" markerWidth="8" markerHeight="6" refX="7" refY="3" orient="auto"><polygon points="0 0, 8 3, 0 6" fill="{c["muted"]}"/></marker>'
            f'<marker id="arrow-accent" markerWidth="8" markerHeight="6" refX="7" refY="3" orient="auto"><polygon points="0 0, 8 3, 0 6" fill="{c["accent"]}"/></marker>'
            f'<marker id="arrow-link" markerWidth="8" markerHeight="6" refX="7" refY="3" orient="auto"><polygon points="0 0, 8 3, 0 6" fill="{c["accent"]}"/></marker>'
            '</defs>' if markers else '',
            f'<rect width="100%" height="100%" fill="{c["paper"]}"/>',
        ]

    def ink(self, a):
        return f'rgba({self.c["rgb"]},{a})'

    def acc(self, a):
        return f'rgba({self.c["accent_rgb"]},{a})'

    def add(self, s):
        self.parts.append(s)

    def line(self, x1, y1, x2, y2, kind="muted", dashed=False):
        col, mk, sw = {"muted": (self.c["muted"], "arrow", 1.2), "accent": (self.c["accent"], "arrow-accent", 1.4),
                       "link": (self.c["accent"], "arrow-link", 1.2)}[kind]
        dash = ' stroke-dasharray="5,4"' if dashed else ""
        self.add(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{col}" stroke-width="{sw}"{dash} marker-end="url(#{mk})"/>')

    def path(self, d, kind="muted", dashed=False):
        col, mk, sw = {"muted": (self.c["muted"], "arrow", 1.2), "accent": (self.c["accent"], "arrow-accent", 1.4)}[kind]
        dash = ' stroke-dasharray="5,4"' if dashed else ""
        self.add(f'<path d="{d}" fill="none" stroke="{col}" stroke-width="{sw}"{dash} marker-end="url(#{mk})"/>')

    def label(self, cx, y, text, kind="muted", width=None):
        """화살표 글자. y는 가림 사각형의 위쪽. 폭은 글자 수로 계산해 4의 배수로 올린다."""
        w = width or 4 * -(-(len(text) * 5.6 + 12) // 4)
        col = {"muted": self.c["soft"], "accent": self.c["accent"]}[kind]
        self.add(f'<rect x="{cx - w / 2:g}" y="{y}" width="{w:g}" height="12" rx="2" fill="{self.c["paper"]}"/>')
        self.add(f'<text x="{cx}" y="{y + 9}" fill="{col}" font-size="8" font-family="{MONO}" text-anchor="middle" letter-spacing="0.08em">{text}</text>')

    def box(self, x, y, w, h, name, sub=None, tag=None, style="backend", rx=6, name_size=12):
        c = self.c
        fill, stroke, dash = {
            "backend": (c["white"], c["ink"], ""),
            "focal": (self.acc(0.08 if c is SKINS["light"] else 0.10), c["accent"], ""),
            "store": (self.ink(0.05), c["muted"], ""),
            "input": (self.ink(0.03), self.ink(0.30), ""),
        }[style]
        tag_col = c["accent"] if style == "focal" else (c["muted"] if style == "store" else c["ink"])
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{c["paper"]}"/>')
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="1"{dash}/>')
        cx = x + w / 2
        if tag:
            tw = 4 * -(-(len(tag) * 4.9 + 10) // 4)
            self.add(f'<rect x="{x + 8}" y="{y + 8}" width="{tw:g}" height="12" rx="2" fill="transparent" stroke="{tag_col}" stroke-opacity="0.45" stroke-width="0.8"/>')
            self.add(f'<text x="{x + 8 + tw / 2:g}" y="{y + 17}" fill="{tag_col}" font-size="7" font-family="{MONO}" text-anchor="middle" letter-spacing="0.08em">{tag}</text>')
        ny = y + h / 2 + (8 if tag else (0 if sub else 4))
        self.add(f'<text x="{cx:g}" y="{ny:g}" fill="{c["ink"]}" font-size="{name_size}" font-weight="600" font-family="{SANS}" text-anchor="middle">{name}</text>')
        if sub:
            self.add(f'<text x="{cx:g}" y="{ny + 16:g}" fill="{c["muted"]}" font-size="9" font-family="{MONO}" text-anchor="middle">{sub}</text>')

    def legend(self, y, items, title="LEGEND"):
        c = self.c
        self.add(f'<line x1="40" y1="{y}" x2="{self.w - 40}" y2="{y}" stroke="{self.ink(0.10)}" stroke-width="0.8"/>')
        self.add(f'<text x="40" y="{y + 20}" fill="{c["muted"]}" font-size="8" font-family="{MONO}" letter-spacing="0.18em">{title}</text>')
        x = 40
        for kind, text in items:
            ly = y + 40
            if kind == "call":
                self.add(f'<line x1="{x}" y1="{ly}" x2="{x + 28}" y2="{ly}" stroke="{c["muted"]}" stroke-width="1.2" marker-end="url(#arrow)"/>')
            elif kind == "return":
                self.add(f'<line x1="{x}" y1="{ly}" x2="{x + 28}" y2="{ly}" stroke="{c["muted"]}" stroke-width="1.2" stroke-dasharray="5,4" marker-end="url(#arrow)"/>')
            elif kind == "accent":
                self.add(f'<line x1="{x}" y1="{ly}" x2="{x + 28}" y2="{ly}" stroke="{c["accent"]}" stroke-width="1.4" marker-end="url(#arrow-accent)"/>')
            elif kind == "focal":
                self.add(f'<rect x="{x}" y="{ly - 6}" width="24" height="12" rx="3" fill="{self.acc(0.08)}" stroke="{c["accent"]}" stroke-width="1"/>')
            elif kind == "state":
                self.add(f'<rect x="{x}" y="{ly - 6}" width="24" height="12" rx="3" fill="{c["white"]}" stroke="{c["ink"]}" stroke-width="1"/>')
            self.add(f'<text x="{x + 36}" y="{ly + 3}" fill="{c["muted"]}" font-size="8.5" font-family="{SANS}">{text}</text>')
            x += 44 + 4 * -(-(len(text) * 4.6 + 28) // 4)

    def html(self, eyebrow, h1):
        c = self.c
        svg = "\n        ".join(self.parts) + "\n      </svg>"
        return f'''<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{h1}</title>
  <link href="{FONT_LINK}" rel="stylesheet">
  <style>
    *, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}
    :root {{
      --color-paper: {c["paper"]};
      --color-ink: {c["ink"]};
      --color-muted: {c["muted"]};
      --color-accent: {c["accent"]};
      --font-sans: {SANS};
      --font-mono: {MONO};
    }}
    body {{ font-family: var(--font-sans); background: var(--color-paper); color: var(--color-ink);
      min-height: 100vh; display: flex; align-items: center; justify-content: center; padding: 3rem 2rem; }}
    .frame {{ max-width: 1200px; width: 100%; }}
    .diagram-container {{ width: 100%; overflow-x: auto; }}
    .eyebrow {{ font-family: var(--font-mono); font-size: 0.66rem; font-weight: 500; letter-spacing: 0.18em;
      text-transform: uppercase; color: var(--color-muted); margin-bottom: 0.5rem; }}
    h1 {{ font-family: var(--font-sans); font-size: 1.75rem; font-weight: 400; letter-spacing: -0.02em;
      line-height: 1.15; color: var(--color-ink); margin-bottom: 1.5rem; }}
    svg {{ width: 100%; min-width: {self.w}px; display: block; }}
    @media print {{ .diagram-container {{ overflow-x: visible; }} svg {{ min-width: 0; }} }}
  </style>
</head>
<body>
  <div class="frame">
    <p class="eyebrow">{eyebrow}</p>
    <h1>{h1}</h1>
    <div class="diagram-container">
      {svg}
    </div>
  </div>
</body>
</html>
'''


ICONS = {  # diagram-design 의 primitive-icons (Tabler Icons, MIT)
    "request": '<path d="M5 12l14 0"/><path d="M13 18l6 -6"/><path d="M13 6l6 6"/>',
    "search": '<path d="M3 10a7 7 0 1 0 14 0a7 7 0 1 0 -14 0"/><path d="M21 21l-6 -6"/>',
    "test": '<path d="M20 8.04l-12.122 12.124a2.857 2.857 0 1 1 -4.041 -4.04l12.122 -12.124"/><path d="M7 13h8"/><path d="M19 15l1.5 1.6a2 2 0 1 1 -3 0l1.5 -1.6"/><path d="M15 3l6 6"/>',
    "sync": '<path d="M20 11a8.1 8.1 0 0 0 -15.5 -2m-.5 -4v4h4"/><path d="M4 13a8.1 8.1 0 0 0 15.5 2m.5 4v-4h-4"/>',
    "alert": '<path d="M12 9v4"/><path d="M10.363 3.591l-8.106 13.534a1.914 1.914 0 0 0 1.636 2.871h16.214a1.914 1.914 0 0 0 1.636 -2.87l-8.106 -13.536a1.914 1.914 0 0 0 -3.274 0"/><path d="M12 16h.01"/>',
}


def pipeline(skin):
    """인식 파이프라인: 프레임 한 장이 알림이 되기까지 (Steps)."""
    slug = "pipeline" + ("-dark" if skin == "dark" else "")
    s = Svg(skin, slug, "One frame, five steps",
            "Five ordered stages turn a camera frame into an alert: receive, detect, apply per-class thresholds, "
            "link no-helmet boxes into tracks by IoU, and alert on a track's fifth cumulative hit with a "
            "60-second cooldown per track.", 960, 320, markers=False)
    c = s.c
    steps = [
        ("receive", "Receive", ["RTSP in, newest frame", "only, late ones dropped"], "request"),
        ("detect", "Detect", ["letterbox to 640x640", "YOLO11n on ONNX Runtime"], "search"),
        ("threshold", "Threshold", ["no-helmet threshold 0.10", "helmet threshold 0.25"], "test"),
        ("track", "Track", ["match boxes, IoU &#8805; 0.3", "expire after &gt;3 s unseen"], "sync"),
        ("alert", "Alert", ["5 cumulative hits,", "60 s cooldown per track"], "alert"),
    ]
    focal, n, sw, rail_y = "threshold", len(steps), 176, 112
    x0 = (960 - n * sw) // 2
    s.add('<g aria-hidden="true">')
    for i, (key, *_r) in enumerate(steps):
        x = x0 + i * sw
        if key == focal:
            s.add(f'<rect x="{x}" y="{rail_y}" width="{sw}" height="48" fill="{s.acc(0.08)}" data-role="rail" data-step="{key}" data-index="{i + 1}" data-focal="true"/>')
            s.add(f'<line x1="{x}" y1="{rail_y}" x2="{x + sw}" y2="{rail_y}" stroke="{c["accent"]}" stroke-width="1"/>')
            s.add(f'<line x1="{x}" y1="{rail_y + 48}" x2="{x + sw}" y2="{rail_y + 48}" stroke="{c["accent"]}" stroke-width="1"/>')
        else:
            s.add(f'<rect x="{x}" y="{rail_y}" width="{sw}" height="48" fill="{s.ink(0.05 if i % 2 == 0 else 0.09)}" data-role="rail" data-step="{key}" data-index="{i + 1}"/>')
    s.add('</g>')
    s.add(f'<g font-family="{MONO}" font-size="8" font-weight="600" letter-spacing="0.14em" text-anchor="middle">')
    for i, (key, *_r) in enumerate(steps):
        cx = x0 + i * sw + sw // 2
        col = c["accent"] if key == focal else c["muted"]
        s.add(f'<text x="{cx}" y="{rail_y - 76}" fill="{col}" data-role="number" data-step="{key}">{i + 1:02d}</text>'
              f'<line x1="{cx}" y1="{rail_y - 56}" x2="{cx}" y2="{rail_y - 20}" stroke="{c["accent"] if key == focal else c["rule_solid"]}"/>')
    s.add('</g>')
    s.add('<g aria-hidden="true" stroke-width="1">')
    for i, (key, *_r) in enumerate(steps):
        cx = x0 + i * sw + sw // 2
        f = key == focal
        s.add(f'<circle cx="{cx}" cy="{rail_y + 24}" r="36" fill="{c["paper"]}" stroke="{c["accent"] if f else c["ink"]}" data-role="medallion" data-step="{key}"' + (' data-focal="true"' if f else '') + '/>')
    s.add('</g>')
    s.add(f'<g aria-hidden="true" fill="none" stroke="{c["ink"]}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">')
    for i, (key, _t, _d, icon) in enumerate(steps):
        cx = x0 + i * sw + sw // 2
        stroke = f' stroke="{c["accent"]}"' if key == focal else ""
        s.add(f'<g transform="translate({cx - 12} {rail_y + 12})"{stroke}>{ICONS[icon]}</g>')
    s.add('</g>')
    s.add(f'<g font-family="{SANS}" text-anchor="middle">')
    for i, (key, title, desc, _icon) in enumerate(steps):
        cx = x0 + i * sw + sw // 2
        s.add(f'<text x="{cx}" y="{rail_y + 120}" fill="{c["accent"] if key == focal else c["ink"]}" font-size="12" font-weight="600">{title}</text>')
        for j, line in enumerate(desc):
            s.add(f'<text x="{cx}" y="{rail_y + 148 + 20 * j}" fill="{c["muted"]}" font-size="9" font-family="{MONO}">{line}</text>')
    s.add('</g>')
    return slug, s.html("Steps · edge-safety-vision", "One frame, five steps")


def delivery(skin):
    """이벤트 전달 순서: 탐지기에서 관제 화면까지 (Sequence).

    service/api.py 와 service/dashboard.html 의 실제 호출을 따른다. 관제 화면은 2초마다 세 주소를 한꺼번에 부르고,
    화면 이미지는 이벤트마다 따로 받는다. QoS 1은 '적어도 한 번'이라 중복이 올 수 있어 서버가 event_id로 한 번만 저장한다.
    """
    slug = "delivery" + ("-dark" if skin == "dark" else "")
    s = Svg(skin, slug, "How an alert reaches the operator",
            "Sequence diagram: the detector publishes an event as Protobuf to the MQTT broker with QoS 1 and gets a "
            "PUBACK. The broker delivers it to the API server, which stores it once by event_id in SQLite and then "
            "acknowledges. Every two seconds the dashboard requests /health, /api/cameras and /api/events?limit=30 in "
            "parallel and receives JSON. For each listed event that has a snapshot it requests "
            "/api/events/{event_id}/snapshot separately and receives a JPEG. QoS 1 is at-least-once delivery: "
            "duplicates are possible, and loss-free delivery across a broker restart was not verified.", 960, 776)
    c = s.c
    xs = {"det": 128, "broker": 368, "api": 608, "dash": 848}
    for x in xs.values():  # 생명선
        s.add(f'<line x1="{x}" y1="96" x2="{x}" y2="688" stroke="{s.ink(0.22)}" stroke-width="1" stroke-dasharray="3,3"/>')
    frame = s.ink(0.02 if skin == "light" else 0.04)
    # 반복 구간: 관제 화면이 2초마다 세 주소를 한꺼번에 부른다
    s.add(f'<rect x="572" y="392" width="312" height="288" rx="4" fill="{frame}" stroke="{s.ink(0.22)}" stroke-width="1"/>')
    s.add(f'<rect x="572" y="392" width="40" height="16" rx="2" fill="{c["paper"]}" stroke="{s.ink(0.22)}" stroke-width="1"/>')
    s.add(f'<text x="592" y="404" fill="{c["muted"]}" font-size="8" font-family="{MONO}" text-anchor="middle" letter-spacing="0.12em">LOOP</text>')
    s.add(f'<text x="624" y="404" fill="{c["muted"]}" font-size="8" font-family="{MONO}" letter-spacing="0.04em">[every 2 s · 3 requests in parallel]</text>')
    # 선택 구간: 화면 이미지가 있는 이벤트만, 목록과 별개의 요청으로 받는다
    s.add(f'<rect x="588" y="576" width="280" height="92" rx="4" fill="{frame}" stroke="{s.ink(0.22)}" stroke-width="1"/>')
    s.add(f'<rect x="588" y="576" width="36" height="16" rx="2" fill="{c["paper"]}" stroke="{s.ink(0.22)}" stroke-width="1"/>')
    s.add(f'<text x="606" y="588" fill="{c["muted"]}" font-size="8" font-family="{MONO}" text-anchor="middle" letter-spacing="0.12em">OPT</text>')
    s.add(f'<text x="636" y="588" fill="{c["muted"]}" font-size="8" font-family="{MONO}" letter-spacing="0.04em">[event has a snapshot · lazy image]</text>')
    # 활성 막대
    for x, y, h in ((364, 156, 96), (604, 252, 120), (604, 448, 100), (604, 628, 32)):
        s.add(f'<rect x="{x}" y="{y}" width="8" height="{h}" fill="{s.ink(0.06)}" stroke="{c["muted"]}" stroke-width="0.8"/>')
    # 메시지: MQTT
    s.line(128, 152, 364, 152)                       # 탐지기 → 브로커
    s.line(364, 192, 128, 192, dashed=True)          # 브로커 → 탐지기 (확인)
    s.line(372, 248, 604, 248)                       # 브로커 → 서버
    s.path("M 612 288 L 648 288 L 648 320 L 612 320")  # 서버 안에서 저장
    s.line(604, 368, 368, 368, dashed=True)          # 서버 → 브로커 (확인)
    # 메시지: HTTP (목록 조회 세 개는 동시에 나간다)
    for y in (444, 472, 500):
        s.line(848, y, 612, y, kind="link")          # 화면 → 서버
    s.line(612, 544, 848, 544, kind="accent")        # 서버 → 화면 (JSON)
    s.line(848, 624, 612, 624, kind="link")          # 화면 → 서버 (화면 이미지, 별도 요청)
    s.line(612, 656, 848, 656, kind="accent")        # 서버 → 화면 (JPEG)
    s.label(246, 132, "PUBLISH EVENT · PROTOBUF · QOS 1")
    s.label(246, 172, "PUBACK")
    s.label(488, 228, "DELIVER · QOS 1")
    s.label(728, 298, "STORE ONCE BY event_id")
    s.label(488, 348, "PUBACK")
    s.label(730, 424, "GET /health", kind="accent")
    s.label(730, 452, "GET /api/cameras", kind="accent")
    s.label(730, 480, "GET /api/events?limit=30", kind="accent")
    s.label(730, 524, "JSON", kind="accent")
    s.label(730, 604, "GET /api/events/{event_id}/snapshot", kind="accent")
    s.label(730, 636, "JPEG", kind="accent")
    # 참여자
    s.box(56, 40, 144, 56, "Detector", "edge · stream/run.py", style="input")
    s.box(296, 40, 144, 56, "MQTT broker", "mosquitto", style="store")
    s.box(536, 40, 144, 56, "API server", "fastapi + sqlite", style="backend")
    s.box(776, 40, 144, 56, "Dashboard", "operator's browser", style="focal")
    s.legend(708, [("call", "Message"), ("return", "Acknowledgement"), ("accent", "HTTP between dashboard and API")])
    return slug, s.html("Sequence · edge-safety-vision", "How an alert reaches the operator")


def lifecycle(skin):
    """알림 상태 변화: 트랙 하나가 거치는 상태 (State machine).

    stream/tracker.py 의 규칙 그대로다. 관측 횟수는 트랙마다 누적하고 중간에 탐지가 빠져도 지워지지 않는다.
    같은 사람이라도 3초 넘게 안 보이면 트랙이 지워지고, 다시 보이면 새 트랙이 된다.
    """
    slug = "lifecycle" + ("-dark" if skin == "dark" else "")
    s = Svg(skin, slug, "Alert lifecycle of one track",
            "State machine: a new no-helmet box starts a track as a candidate. The track's fifth cumulative hit "
            "sends the first alert; hits need not be in consecutive frames. While the track stays alive, a hit at "
            "least sixty seconds after its last alert sends another. A track unseen for more than three seconds "
            "is removed, so the same person can later start a new track.", 960, 384)
    c = s.c
    s.line(62, 176, 136, 176)                                     # 시작 → 후보
    s.line(296, 176, 400, 176, kind="accent")                     # 후보 → 알림
    s.path("M 456 136 C 456 84, 504 84, 504 136")                 # 알림 상태에서 60초마다 다시
    s.line(560, 176, 664, 176)                                    # 알림 → 만료
    s.path("M 216 216 L 216 272 Q 216 280 224 280 L 736 280 Q 744 280 744 272 L 744 222")  # 후보 → 만료
    s.line(824, 176, 886, 176)                                    # 만료 → 끝
    s.label(99, 156, "NEW TRACK", width=64)
    s.label(348, 156, "5TH HIT", kind="accent")
    s.label(480, 68, "HIT &#8805;60 S AFTER LAST ALERT", width=160)
    s.label(612, 156, "UNSEEN &gt;3 S", width=76)
    s.label(480, 260, "UNSEEN &gt;3 S", width=76)
    s.label(855, 156, "REMOVE", width=48)
    s.add(f'<circle cx="56" cy="176" r="6" fill="{c["ink"]}"/>')
    s.box(136, 136, 160, 80, "Candidate", "1&#8211;4 cumulative hits", tag="STATE", rx=8, name_size=14)
    s.box(400, 136, 160, 80, "Alerted", "event published", tag="STATE", style="focal", rx=8, name_size=14)
    s.box(664, 136, 160, 80, "Expired", "track removed", tag="STATE", style="store", rx=8, name_size=14)
    s.add(f'<circle cx="896" cy="176" r="8" fill="none" stroke="{c["ink"]}" stroke-width="1"/>')
    s.add(f'<circle cx="896" cy="176" r="5" fill="{c["ink"]}"/>')
    s.legend(316, [("state", "State"), ("focal", "Alert is sent here"), ("accent", "Transition that sends the first alert"),
                   ("call", "Other transition")])
    return slug, s.html("State machine · edge-safety-vision", "Alert lifecycle of one track")


if __name__ == "__main__":
    for fn in (pipeline, delivery, lifecycle):
        for skin in ("light", "dark"):
            slug, html = fn(skin)
            (OUT / f"{slug}.html").write_text(html, encoding="utf-8")
            print("wrote", OUT / f"{slug}.html")
