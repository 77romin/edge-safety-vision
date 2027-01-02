<div align="center">

<h1>edge-safety-vision</h1>

産業現場の監視カメラ（CCTV）からヘルメット未着用をリアルタイムで見つけ、監視員に知らせるエッジビジョンパイプライン

[![test](https://github.com/77romin/edge-safety-vision/actions/workflows/test.yml/badge.svg)](https://github.com/77romin/edge-safety-vision/actions/workflows/test.yml)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white)
![PyTorch](https://img.shields.io/badge/PyTorch-EE4C2C?style=flat-square&logo=pytorch&logoColor=white)
![YOLO11](https://img.shields.io/badge/Ultralytics-YOLO11n-111F68?style=flat-square)
![ONNX Runtime](https://img.shields.io/badge/ONNX_Runtime-005CED?style=flat-square&logo=onnx&logoColor=white)
![TensorRT](https://img.shields.io/badge/TensorRT-76B900?style=flat-square&logo=nvidia&logoColor=white)
![vLLM](https://img.shields.io/badge/vLLM-Qwen2.5--VL-30A2FF?style=flat-square)
![OpenCV](https://img.shields.io/badge/OpenCV-5C3EE8?style=flat-square&logo=opencv&logoColor=white)
![gRPC](https://img.shields.io/badge/gRPC-Protobuf-244C5A?style=flat-square)
![MQTT](https://img.shields.io/badge/MQTT-Mosquitto-660066?style=flat-square&logo=mqtt&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)
![Docker](https://img.shields.io/badge/Docker_Compose-2496ED?style=flat-square&logo=docker&logoColor=white)

[English](README.en.md) | [한국어](../README.md) | **日本語** | [简体中文](README.zh-CN.md)

</div>

エッジで監視映像を解析し、ヘルメット未着用者を追跡して重複通知を減らす。学習から配備までの測定結果と未解決の課題をまとめた。

<p align="center">
  <img src="assets/hero.gif" width="860" alt="ローカルのMP4を処理したデモ画面。ヘルメットをかぶった作業員は緑の枠、帽子だけの作業員は赤の枠で表示され、アラートイベントが発生すると画面上部のバーが赤くなる">
</p>

デモはMac miniのCPUでローカルの1080p MP4を処理したもの（27.9 FPS）。緑は着用、赤は未着用。左の作業員の帽子をヘルメットと誤認するフレームもある。RTSPは別途測定した。 [MP4](assets/src/hero_summary.json) · [RTSP](stream/site1_track/summary.json)

## 要点

遅延はデコード済みフレームの受信から検出完了まで。カメラの符号化、通信、デコードバッファ、追跡、MQTT配信、画面更新は含まない。

- **CPUでリアルタイム処理。** Mac miniで1080p RTSP映像3本を22.9～28.3 FPSで処理。site1のフレーム受信から検出完了までの中央値は18.9 ms。
- **推論パイプラインを2.6倍に高速化。** Tesla T4でPyTorchからTensorRT FP16に移行し、遅延を62%削減（10.64 → 4.04 ms）。mAP50は0.0017低下（0.9232 → 0.9215）。
- **見逃しを16.4%削減。** 未着用のしきい値を0.25から0.10に下げ、見逃しは67 → 56件、誤検出は91 → 138件となった。
- **重複通知を抑制。** site1の同じ60秒間で、10秒間隔のルールでは6件、追跡方式では1件を通知した。
- **コンテナの処理量が52.6%向上。** 再エンコードを無効にし、ONNX Runtimeのスレッド数と待機方式を調整。19.4 → 29.6 FPSとなり、検出器のCPU使用率は73.8%低下した。
- **サービス検証。** Docker Composeで5サービスを起動。別途実行した単体テスト16件と統合チェック11件がすべて通過した。 [smoke.json](service/smoke.json)
- **未解決の課題。** VLMによる再確認と追加学習でも、帽子をヘルメットと誤認する問題が残った。

## 作った理由

- 韓国の調査対象労災事故の死亡者は2024年の589人から2025年に605人に増え、うち建設業は286人だった。 [暫定統計 · 2026-03](https://eiec.kdi.re.kr/policy/materialView.do?num=278730)
- **監視カメラはあっても、人がすべてを見ることはできない。** 監視員1人あたりの適正なモニタリング台数は50台とされるが、実際には1人が数百台を担当する例がある。（韓国のスマートシティ優秀技術資料） [Smart City Korea](https://smartcity.go.kr/2024/12/13/지능형선별관제시스템/)
- **単一ルールのアラームは信頼を失う（仮説）。** 「ヘルメットなし」だけでアラートを出すと、休憩エリアの未着用者も同じようにアラームになる。誤報が積み重なると監視員はアラームに鈍くなり、本当の危険を見逃す。

だから、このプロジェクトの問いは「検出をより良くすること」ではなく、**「監視員が信頼して見られるアラームを作ること」** だ。最初に立てた3つの成功基準と、これまでの結果は次のとおり。

| 成功基準 | これまで |
|---|---|
| 未着用の検出 | 正解ボックス580個中524個を検出（再現率0.903） |
| 重複通知の削減 | site1で6 → 1件。実運用の誤報率は未測定 |
| リアルタイム処理 | Mac mini CPUで22.9～28.3 FPS。Jetsonは未測定 |

当初の構想には、VLMが場所と作業の文脈を読み取って危険度を分ける段階（開口部の近くは緊急、休憩エリアは無視）があった。VLMは「検出を再確認する用途」では効果がなく、文脈を読む用途はまだ検証できていない。いまリポジトリにあるのは、その前段だ。

## アーキテクチャ

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/architecture-dark.png">
  <img src="assets/architecture.png" alt="アーキテクチャ：監視カメラがRTSPで送った映像を、エッジデバイスの検出器コンテナがOpenCVで受け取り、ONNX Runtime上のYOLO11nで推論し、IoU追跡とアラートルール（トラックごとに60秒の再通知間隔）を通ったイベントをMQTTでMosquittoブローカーに送る。イベントはProtobuf・QoS 1、状態報告はJSON・QoS 0。FastAPIサーバーが受け取ってSQLiteに保存し、監視員のブラウザに表示する。gRPC推論サーバーは別のリクエスト用。モデルはUltralytics YOLOで学習してONNX（opset 18）にエクスポートし、TensorRT FP16はT4で測定した" width="100%">
</picture>

青い実線はフレームがアラートになって監視員に届くまでの経路、灰色の実線はサーバー内部の呼び出し、点線はオフライン作業（学習、エクスポート、測定）だ。

- **エッジデバイス**には検出器を1つだけ置く。推論を同じプロセス内で行って遅延を減らし、ランタイムイメージにはPyTorchを入れていない（ONNX Runtimeのみ、614MB）。
- **サーバー**はMQTTイベントを保存・表示する。検出イベントとgRPC APIにはProtobufを使用。状態報告はJSON（QoS 0）、Last WillはJSON（QoS 1）。
- **gRPC推論サーバー**は演算リソースを持たないクライアント向けだ。リアルタイム経路に入れなかった理由は[下の測定](#推論をサーバーに切り出すと)にある。

## どのように認識するか

### 1. 1枚のフレームがアラートになるまで

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/design_pipeline-dark.png">
  <img src="assets/design_pipeline.png" alt="5つの段階：受信（RTSP、最新フレームだけを残し遅れたフレームは捨てる）→ 検出（640×640に合わせてYOLO11n、ONNX Runtime）→ しきい値（未着用0.10、着用0.25）→ 追跡（IoU 0.3以上で対応付け、3秒を超えて見失うと終了）→ 通知（トラックごとに累計5回、同じトラックは60秒間隔）" width="100%">
</picture>

実際のフレーム1枚が段階ごとにどう変わるかを見ると次のようになる（`tools/readme_steps.py` が `site1_1080p.mp4` の frame index 7 から生成した図）。

<table>
  <tr>
    <td width="50%" align="center"><img src="assets/steps/1_frame.jpg" width="100%" alt="カメラから受信したフレーム"><br><b>① 受信したフレーム</b> · 1920×1080</td>
    <td width="50%" align="center"><img src="assets/steps/2_model_input.jpg" width="56%" alt="640x640のモデル入力"><br><b>② モデル入力</b> · 縦横比を保って640×640、余白は灰色</td>
  </tr>
  <tr>
    <td align="center"><img src="assets/steps/3_model_output.jpg" width="100%" alt="confidence 0.05超とNMSを通った候補の枠7個"><br><b>③ 候補の枠7個</b> · confidence 0.05超、NMS適用後</td>
    <td align="center"><img src="assets/steps/4_decision.jpg" width="100%" alt="しきい値と追跡を経た最終判定"><br><b>④ 判定</b> · 6個が通過（helmet 5、head 1）、未着用トラック1本でアラートイベント</td>
  </tr>
</table>

③で右側の `helmet 0.11` の候補は着用のしきい値（0.25）に届かず、④で外れる。左の人は `head`（未着用）0.61として残り、このトラックが5回目に検出されたこのフレームで最初のアラートイベントが発生する。未着用のしきい値を0.10と低くしたのは、見逃すほうが誤検出より高くつくからだ。

### 2. いつ知らせるか

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/design_lifecycle-dark.png">
  <img src="assets/design_lifecycle.png" alt="状態遷移：新しい未着用の枠がトラックの候補になる（累計1〜4回）。5回目の検出で通知済みになり、イベントを送る。最後の通知から60秒以上たって再び検出されると再通知する。3秒を超えて見失うとトラックを削除する" width="100%">
</picture>

固定カメラと緩やかな動きを想定。IoU 0.3以上で未着用の検出枠を対応付け、同一トラックで累計5回検出すると通知する。連続である必要はなく、途中で検出が抜けてもトラックが続いている間は累計回数はリセットされない。同じトラックは、最後の通知から60秒以上たって再び検出されると再通知する。3秒を超えて見失うとトラックは終了する。人物の再識別（Re-ID）はないため、終了後に再び現れた同じ人は新しいトラックとして新規通知が発生し得る。

### 3. アラートが監視員に届くまで

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/design_delivery-dark.png">
  <img src="assets/design_delivery.png" alt="シーケンス図：検出器がイベントをProtobuf・QoS 1でブローカーに発行し、PUBACKを受け取る。ブローカーがAPIサーバーに届けると、サーバーはevent_idで一度だけ保存してからPUBACKを返す。監視画面は2秒ごとに /health、/api/cameras、/api/events?limit=30 を並行して取得しJSONを受け取る。画面の画像があるイベントは /api/events/{event_id}/snapshot を別途リクエストしてJPEGを受け取る" width="100%">
</picture>

MQTT QoS 1のイベントはSQLiteで `event_id` により重複排除する。ブローカーと購読セッションを維持した状態でAPIの停止・復旧を検証した。ブローカー再起動や送信失敗時の無損失配信は未検証。画面は2秒ごとに `/health`、`/api/cameras`、`/api/events?limit=30` を並行して取得し、画面の画像はイベントごとに `/api/events/{event_id}/snapshot` から別途取得する。

<p align="center">
  <img src="assets/dashboard.gif" width="760" alt="監視画面。アラートのなかった画面に最初の未着用アラートのカードが画像付きで現れ、カメラの状態がオンラインに変わる">
</p>

起動した状態で、この設計が約束する動作を自動でチェックする（`tools/smoke_test.py`、11項目合格）。

| 状況 | 結果 |
|---|---|
| 同じイベントが2回届く | 一度だけ保存 |
| ブローカー稼働中にAPIを停止 | API再起動後に受信 |
| 検出器が強制終了される | 0.1秒後にブローカーがオフラインを通知（Last Will） |
| 壊れたメッセージを受信 | 無視して動作を続ける |

## 何を改善したか

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/chart_improvements-dark.png">
  <img src="assets/chart_improvements.png" alt="変更前後の6パネル：T4の予測パイプライン遅延 p50 10.64 → 4.04 ms · 見逃し（FN）67 → 56 · 誤検出（FP）91 → 138（オレンジ、しきい値を下げた代償）· site1の60秒区間の通知 6 → 1 · コンテナ処理量 19.4 → 29.6 FPS · 検出器コンテナのCPU 12.8 → 3.4コア" width="100%">
</picture>

灰色は変更前、青は変更後。3番目のオレンジは悪化した結果で、しきい値を下げた代償として増えた追跡前の誤検出枠数。4番目はsite1の同じ60秒区間で出た通知数。

### 推論の最適化: PyTorch → ONNX → TensorRT

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/chart_tensorrt-dark.png">
  <img src="assets/chart_tensorrt.png" alt="Tesla T4でのフレームあたりの時間：PyTorch 10.64、ONNX Runtime 6.55、TensorRT FP32 5.70、FP16 4.04、INT8 4.32 ms。mAP50は0.9232から0.9187の間で維持" width="100%">
</picture>

- TensorRT FP16で予測処理全体は2.6倍、推論単体は約5倍に高速化した。
- INT8はこのモデルではFP16より速くならず、精度だけが少し下がったので採用しなかった。
- 推論は1.61 ms、前処理と後処理の中央値はそれぞれ1.11 msと0.96 ms。その他のオーバーヘッドを含むモデル外の処理が遅延の半分以上を占めた。

### 未着用のしきい値: 見逃しと誤検出のトレードオフ

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/chart_threshold-dark.png">
  <img src="assets/chart_threshold.png" alt="未着用のしきい値ごとの見逃し（FN）と誤検出（FP）。テスト500枚での探索、追跡前の枠単位：0.05で49と190、0.10で56と138、0.25で67と91、0.50で96と48" width="100%">
</picture>

テスト画像500枚の未着用正解枠580個で比較した。0.25から0.10に下げると見逃しが11件減り、誤検出が47件増えた。追跡・重複抑制前の枠単位の集計である。同じテストセットでしきい値を選んだため、汎化性能の独立評価には限界がある。次回は検証セットで選び、新たな未使用データで評価する。

### コンテナでは推論スレッドを減らしたほうが速かった

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/chart_threads-dark.png">
  <img src="assets/chart_threads.png" alt="コンテナパイプラインのスレッド設定ごとの処理量、遅延、CPU。MacのDocker（Linux VM、12 vCPU）、あらかじめエンコードした1080p・30 FPSのH.264：デフォルトの12スレッド・spin onは19.4 FPS、63.6 ms、12.8コア。4スレッド・spin offは29.6 FPS、33.4 ms、3.4コア。1スレッドは13.4 FPS、90.9 ms" width="100%">
</picture>

- 最初にコンテナで起動すると、検出器がCPUを10コア以上使いながら11 FPSしか出なかった。推論エンジンのデフォルトがコア数と同じだけスレッドを作り、仕事がないときもCPUを握ったまま待つためだった。同じVM内で偽カメラが4K映像を再エンコードしていた負荷を取り除いた後も、デフォルトでは19 FPSにとどまった。
- スレッド1・2・4・6・8個でそれぞれ起動して測り、あらかじめ決めたルール（FPSが最高値の97%以上のもののうちCPUが最も低いもの）で4個を選んだ。
- 上のグラフの条件：MacのDocker（Linux VM、12 vCPU）で、あらかじめ1080p・30 FPSにエンコードしたH.264をRTSPで配信した。設定ごとに検出器を再起動し、15秒後から30秒間測定した。処理量はその区間に処理したフレーム数。遅延はフレーム受信から検出完了までのp50で、区間の終了時点での直近最大300フレームから求めた。CPUは検出器コンテナの `docker stats` 3回の平均。
- 検出器の呼び出し1回（前処理・推論・後処理を含む）だけを別に測った単一フレームのベンチマーク（`tools/bench_threads.py`）では、スレッド1個での検出器呼び出しのp50は、Macで直接実行すると17.45 ms、コンテナ（Linux VM）の中では72.20 msだった。RTSPのフレーム受信から検出完了までを測った上のグラフの1スレッドの値90.9 msとは別の実験である。環境間の差の原因は確認できていない。そのため、このグラフはMacのDockerで動かすデモにだけ当てはまり、実際のエッジデバイスの性能を示すものではない。

標準のCompose構成では再エンコードする。測定時と同じ配信条件にするには、通常の起動コマンドの代わりに以下を実行する（ffmpegが必要）。

```bash
bash tools/prep_sample.sh samples/site1.mp4
CAMERA_CONFIG=./docker/mediamtx.copy.yml SAMPLE="$PWD/samples/site1_1080p.mp4" docker compose up -d --build
```

### 推論をサーバーに切り出すと

| 方式（1080p 200枚、同じマシン） | フレームあたりp50 | 転送量 | 同じプロセスの結果との一致 |
|---|---|---|---|
| 同じプロセスで推論 | 15.2 ms | - | 基準 |
| gRPC、1080pのまま送信 | 23.8 ms | 649 KB | 98.3% |
| gRPC、幅640に縮小して送信 | 17.3 ms | 99 KB | 93.8% |

追加コストの大半はJPEGの圧縮と展開だ（約10 ms）。メッセージのシリアライズと転送は0.6 msだった。縮小して送れば速くなるが、検出結果の6%が変わる。そのため、リアルタイム経路では同じプロセスで推論する。

表と解釈の全体は[結果の詳細](results.md)、実験の過程と条件は[実験記録 E01〜E09](experiments.md)にある（どちらも韓国語）。

## 効果がなかった試み

| 試み | 期待 | 結果 |
|---|---|---|
| Qwen2.5-VL-3B（vLLM）で再確認 | 誤検出の削減 | 誤検出64件と正検出89件を除外。再現率0.902 → 0.748 |
| 帽子の映像を自動ラベリングして追加学習 | 帽子をヘルメットと見なさなくなる | 学習になかった帽子の映像3本のうち1本しか直らなかった。不採用 |
| TensorRT INT8 | FP16より速い | 4.3 ms対4.0 msでむしろ遅く、mAP50だけが0.003下がった |

初回のJSON形式では1,608件中1,587件（98.7%）が `hard_hat` だった。同じモデルと同じ切り出し画像200枚で比較した正解率はJSONで0.49、Yes/Noで0.78。質問文と出力形式の両方を変えたため、選択肢の順序だけの影響は判定できない。

## 既知の限界

<p align="center">
  <img src="assets/cap_as_helmet.jpg" width="860" alt="野球帽、ニット帽、衛生帽をかぶった人が緑の枠（着用）で表示された4つの場面。何もかぶっていない人だけが赤の枠で表示される">
</p>

- **帽子の誤認。** ヘルメットのない映像6本から0.5秒間隔で抽出した139フレームで、頭部枠180個中157個（87.2%）を着用と判定した。同一人物の複数回の観測と無帽の頭部も含む。
- テストセットのスコア（mAP50 0.92）では見えなかった問題だ。テストセットにも帽子をかぶった人が少ないためと考えられる。
- コンテナの性能値はMacのDockerでのものだ。Jetsonのような実際のエッジデバイスでは測定できていない。
- デモ用の構成だ。ブローカーに認証と暗号化がなく、カメラは1台、ストレージはSQLiteファイル1つだ。
- Kubernetes、DeepStream、GStreamerは扱っていない。

## 実行

サンプル映像 [site1](samples.md) → `samples/site1.mp4` · [ONNX](../weights/best.onnx) · [Dashboard](http://localhost:8000)

```bash
docker compose up -d --build
docker compose ps
```

起動後に別途検査する。統合チェックはAPIと検出器を停止・再起動するため、ローカルのデモ環境で実行する。

```bash
python -m pip install grpcio-tools "paho-mqtt>=2.0" opencv-python numpy onnxruntime pytest
bash tools/gen_proto.sh
python -m pytest -q tests
python tools/smoke_test.py --video samples/site1.mp4
```

終了

```bash
docker compose down
```

> `docker compose down -v` は保存したイベントも削除する。

学習と評価には別のPython 3.12環境を使い、例のパスを展開済みデータの場所に変更する。

```bash
python -m pip install -r requirements.txt
python data/voc2yolo.py --src /path/to/kaggle-hardhat --dst datasets/hardhat --drop person --seed 42   # 学習 4,000 / 検証 500 / テスト 500
```

**A. このREADMEの数値を再現する。** リポジトリの `weights/best.pt` とテストセットを使う。結果は `runs/recheck/` に保存するので、`docs/eval/` の元データは上書きされない。

```bash
python train/evaluate.py --weights weights/best.pt --data datasets/hardhat/hardhat.yaml --out runs/recheck/test
python tools/threshold_sweep.py --weights weights/best.pt --data datasets/hardhat/hardhat.yaml --split test \
  --out runs/recheck/test_threshold.json --plot runs/recheck/test_threshold.png
```

**B. 次の運用しきい値を探す。** 検証セットで選ぶ。このREADMEの数値とは別の実験であり、選んだしきい値の最終性能は、まだ使っていない新しい評価セットで確認する必要がある。

```bash
python tools/threshold_sweep.py --weights weights/best.pt --data datasets/hardhat/hardhat.yaml --split val \
  --out runs/recheck/val_threshold.json --plot runs/recheck/val_threshold.png
```

**最初から再学習する。** 設定は同じだが、学習には乱数が入るため、リポジトリの重みと完全に同じ数値になる保証はない。

```bash
python train/train.py --data datasets/hardhat/hardhat.yaml --epochs 80 --batch 16 --imgsz 640 \
  --project "$PWD/runs" --name y11n_hardhat
```

```
data/       データセットの変換・分割、映像単位の弱ラベル生成
train/      学習、評価、エラー抽出
optimize/   ONNX・TensorRTへの変換とベンチマーク
stream/     RTSP受信 → 推論 → 追跡 → イベント
proto/      gRPC APIとMQTTイベントの仕様（Protobuf）
service/    ONNX Runtime検出器、gRPC推論サーバー、API・監視画面
vlm/        VLM再確認の実験
docker/     MQTTブローカー・偽カメラの設定
tests/      単体テスト（実際の重みの代わりに偽のONNXモデルを使用）
tools/      測定、チェック、図の生成スクリプト
docs/       結果の詳細、実験記録、ダイアグラムの原本
```

## ドキュメント

- [結果の詳細](results.md): 上の数値の表と解釈（韓国語）
- [実験記録](experiments.md): E01〜E09。条件、失敗した試み、自分が間違えたことまで（韓国語）
- [ダイアグラムの原本](diagrams): 描き直す方法とアイコンの出典（韓国語）
- [サンプル映像の出典](samples.md)（韓国語）

## 出典

- データ: [Hard Hat Detection](https://www.kaggle.com/datasets/andrewmvd/hard-hat-detection)（Kaggle）5,000枚。学習4,000 / 検証500 / テスト500
- デモ映像: Pexels。一覧は[samples.md](samples.md)
- アーキテクチャ図は[stack-diagram](https://github.com/caru-ini/stack-diagram)、設計図は[diagram-design](https://github.com/cathrynlavery/diagram-design)で描いた。ロゴは各プロジェクトの公式リポジトリから取得しており、商標は各所有者に帰属する。
