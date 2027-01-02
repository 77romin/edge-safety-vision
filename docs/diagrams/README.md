# 다이어그램 원본

README의 그림은 모두 이 폴더의 원본에서 만든다. 그림 속 글자는 영어로 통일했다 (여러 언어의 README가 같은 그림을 쓴다).

| 그림 | 원본 | 도구 |
|---|---|---|
| 아키텍처 | `architecture.draft.html` + `icons/` | [stack-diagram](https://github.com/caru-ini/stack-diagram) |
| 인식 파이프라인 · 알림 상태 변화 · 이벤트 전달 순서 | `make_design_diagrams.py` | [diagram-design](https://github.com/cathrynlavery/diagram-design), blueprint 스타일 |
| 그래프 | `tools/readme_charts.py` | matplotlib. 숫자는 `docs/` 의 측정 결과 파일에서 읽는다 |
| 인식 과정 4컷 (`docs/assets/steps/`) | `tools/readme_steps.py` | OpenCV. `samples/site1_1080p.mp4` 와 `weights/best.onnx` 가 필요하다 |

그림을 고칠 때는 보이는 글자뿐 아니라 SVG의 `title`·`desc`, README 4개 언어판의 `alt` 도 같이 고친다.
PNG 위에 글자를 덧그리지 않고, 항상 원본을 고친 뒤 다시 찍는다.

## 다시 만들기

두 도구의 저장소를 받아 둔 뒤 (`<stack-diagram>`, `<diagram-design>` 는 받은 경로):

```bash
# 아키텍처: 아이콘과 글꼴을 HTML 하나에 넣고, 밝은/어두운 PNG로 찍는다
S=<stack-diagram>/skills/stack-diagram
python $S/scripts/build.py docs/diagrams/architecture.draft.html docs/diagrams/icons docs/diagrams/architecture.html --fonts $S/assets/fonts
python $S/scripts/render_png.py docs/diagrams/architecture.html docs/assets/architecture.png --selector .canvas --scale 2

# 설계 그림 3개: HTML 생성 → 검사 → PNG
python docs/diagrams/make_design_diagrams.py
D=<diagram-design>/skills/diagram-design
for f in pipeline delivery lifecycle; do for v in "" "-dark"; do
  python $D/scripts/self_check.py docs/diagrams/$f$v.html && python $D/scripts/verify_geometry.py docs/diagrams/$f$v.html
  python $D/scripts/export_png.py docs/diagrams/$f$v.html docs/assets/design_$f$v.png 2
done; done

# 그래프
python tools/readme_charts.py

# 인식 과정 4컷 (샘플 영상이 있어야 한다)
python tools/readme_steps.py --video samples/site1_1080p.mp4 --out docs/assets/steps
```

- 그래프에서 주황은 나빠진 결과(임계값을 낮춘 대가로 늘어난 오탐)에만 쓴다. 나머지는 회색(바꾸기 전)과 파랑(바꾼 뒤)이다.
- 4컷의 박스와 점수는 모델 출력 그대로다. 이름표끼리 겹치면 이름표의 위치만 옮긴다.
- 저장된 4컷과 `steps.json` 은 OpenCV 5.1.0에서 만든 것이다. OpenCV 5.0.0에서는 같은 프레임의 `helmet` 후보 점수가 0.114가 아니라 0.116으로 나왔다. 영상 디코딩의 차이로 보인다. 다시 만들 때는 `steps.json` 이 바뀌지 않는지 확인한다.

PNG를 찍으려면 Playwright와 Chromium이 필요하다. 글꼴은 Geist와 Geist Mono(SIL OFL)를 쓴다.

## 아이콘 출처

`icons/` 의 로고는 각 프로젝트가 공개한 원본이며 색을 바꾸지 않았다. 상표는 각 소유자의 것이다.

| 파일 | 출처 |
|---|---|
| docker, fastapi, nvidia | [svgl](https://github.com/pheralb/svgl) |
| opencv, sqlite | [devicon](https://github.com/devicons/devicon) |
| grpc | [gilbarbara/logos](https://github.com/gilbarbara/logos) |
| mosquitto | [eclipse-mosquitto/mosquitto](https://github.com/eclipse-mosquitto/mosquitto) `logo/` |
| onnx | [onnx/onnx](https://github.com/onnx/onnx) 문서 파비콘 |
| onnxruntime | [microsoft/onnxruntime](https://github.com/microsoft/onnxruntime) `ORT_icon_for_light_bg.png` |
| ultralytics | [ultralytics/assets](https://github.com/ultralytics/assets) `logo/` |
| camera, rule | [Lucide](https://github.com/lucide-icons/lucide) (ISC). 브랜드가 아닌 그림 기호 |
| user | stack-diagram 에 포함된 기본 기호 |
