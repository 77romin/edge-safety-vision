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

カメラ映像をエッジデバイス上でそのまま解析し、ヘルメットをかぶっていない人を見つけ、同じ人には一度だけ知らせる。モデルの学習、推論の最適化、リアルタイムパイプライン、コンテナでのデプロイまでを作り、段階ごとに数値で確認した。解決できなかった問題と効果がなかった試みもそのまま書いた。

<p align="center">
  <img src="assets/hero.gif" width="860" alt="リアルタイム検出の画面。ヘルメットをかぶった作業員は緑の枠、帽子だけの作業員は赤の枠で表示され、画面上部のバーが赤くなってアラートが鳴る">
</p>

1080pの映像をGPUのないMac miniで28 FPSで処理している実際の画面だ。緑はヘルメット着用、赤は未着用を表す。左側の帽子をかぶった作業員を未着用と判定し、アラートが鳴る。この人の判定はフレームによって着用に変わることもあり、これは[まだ解決できていない問題](#既知の限界)だ。

## 要点

- **GPUなしでリアルタイム。** Mac miniのCPUで1080pのRTSPを28 FPSで処理する。フレームを受け取ってから判定まで19 ms。
- **推論を2.6倍高速化、精度は維持。** Tesla T4でPyTorch 10.6 ms → TensorRT FP16 4.0 ms。mAP50は0.923 → 0.922。
- **見逃しを減らすしきい値。** 未着用専用のしきい値を別に設け、見逃した未着用を67 → 56件に減らした。代わりに誤報が91 → 138件に増えた。
- **同じ人には一度だけ。** 人をフレーム間で追跡し、60秒間に6回鳴っていたアラートを1回に減らした。
- **1行で全体を起動。** `docker compose up` でコンテナ5つが起動し、自動チェック11項目に合格する。コンテナの推論設定を調整して19 → 30 FPS、CPU使用量は4分の1になった。
- **解決できなかった問題。** 野球帽とニット帽をヘルメットと判定する（180個中157個）。VLMによる再確認と追加学習を試したが、どちらも解決できなかった。

## 作った理由

- **現場の事故は減っていない。** 韓国では、2025年の災害調査対象の事故死亡者が605人で前年より増え、そのうち建設業が286人と半数近くを占める。死亡原因の1位は墜落だ。（韓国雇用労働部、2026年3月発表）
- **監視カメラはあっても、人がすべてを見ることはできない。** 監視員1人あたりの適正なモニタリング台数は50台とされるが、実際には1人が数百台を担当する例がある。（韓国のスマートシティ優秀技術資料）
- **単一ルールのアラームは信頼を失う（仮説）。** 「ヘルメットなし」だけで警報を鳴らすと、休憩エリアの未着用者も同じようにアラームになる。誤報が積み重なると監視員はアラームに鈍くなり、本当の危険を見逃す。

だから、このプロジェクトの問いは「検出をより良くすること」ではなく、**「監視員が信頼して見られるアラームを作ること」** だ。最初に立てた3つの成功基準と、これまでの結果は次のとおり。

| 成功基準 | これまで |
|---|---|
| 見逃さない | テストセットの未着用580人のうち524人を検出する（recall 0.90）。ただし、帽子をかぶった未着用者は見逃す |
| 誤報を減らす | 同じ人への繰り返しアラートは6 → 1件。VLMで誤報をふるい落とすことには失敗した |
| 現場で動く | GPUなしで1080p 28 FPS、判定までの遅延19 ms。実際のエッジデバイス（Jetsonなど）では測定できていない |

当初の構想には、VLMが場所と作業の文脈を読み取って危険度を分ける段階（開口部の近くは緊急、休憩エリアは無視）があった。VLMは「検出を再確認する用途」では効果がなく、文脈を読む用途はまだ検証できていない。いまリポジトリにあるのは、その前段だ。

## アーキテクチャ

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/architecture-dark.png">
  <img src="assets/architecture.png" alt="アーキテクチャ：監視カメラがRTSPで送った映像を、エッジデバイスの検出器コンテナがOpenCVで受け取り、ONNX Runtime上のYOLO11nで推論し、追跡とアラートルールを通ったイベントをMQTTとProtobufでMosquittoブローカーに送る。FastAPIサーバーが受け取ってSQLiteに保存し、監視員のブラウザに表示する。モデルはUltralytics YOLOで学習してONNXにエクスポートし、TensorRT FP16はT4で測定した" width="100%">
</picture>

青い実線はフレームがアラートになって監視員に届くまでの経路、灰色の実線はサーバー内部の呼び出し、点線はオフライン作業（学習、エクスポート、測定）だ。

- **エッジデバイス**には検出器を1つだけ置く。推論を同じプロセス内で行って遅延を減らし、ランタイムイメージにはPyTorchを入れていない（ONNX Runtimeのみ、614MB）。
- **サーバー**はMQTTでイベントを受け取り、保存して表示する。エッジとサーバーの間のメッセージ形式は `proto/esv.proto` ひとつで定めた。
- **gRPC推論サーバー**は演算リソースを持たないクライアント向けだ。リアルタイム経路に入れなかった理由は[下の測定](#推論をサーバーに切り出すと)にある。

## どのように認識するか

### 1. 1枚のフレームがアラートになるまで

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/design_pipeline-dark.png">
  <img src="assets/design_pipeline.png" alt="5つの段階：受信（RTSP、最新のフレームのみ）、検出（640x640に縮小してYOLO11n）、しきい値（未着用0.10以上、着用0.25以上）、追跡（IoU 0.3以上なら同じ人、3秒映らなければ忘れる）、アラート（5フレームに映ったら1人につき1回）" width="100%">
</picture>

実際のフレーム1枚が段階ごとにどう変わるかを見ると次のようになる（`tools/readme_steps.py` が生成した図）。

<table>
  <tr>
    <td width="50%" align="center"><img src="assets/steps/1_frame.jpg" width="100%" alt="カメラから受信したフレーム"><br><b>① 受信したフレーム</b> · 1920×1080</td>
    <td width="50%" align="center"><img src="assets/steps/2_model_input.jpg" width="56%" alt="640x640のモデル入力"><br><b>② モデル入力</b> · 縦横比を保って640×640、余白は灰色</td>
  </tr>
  <tr>
    <td align="center"><img src="assets/steps/3_model_output.jpg" width="100%" alt="モデルが出した候補の枠7個"><br><b>③ モデルが出した候補7個</b> · まだ判定前</td>
    <td align="center"><img src="assets/steps/4_decision.jpg" width="100%" alt="しきい値と追跡を経た最終判定"><br><b>④ 判定</b> · 6個が通過、未着用1人でアラート</td>
  </tr>
</table>

③で右側の `helmet 0.11` の候補は着用のしきい値（0.25）に届かず、④で外れる。左の人は `head`（未着用）0.61として残り、5回目に映ったこのフレームでアラートが鳴る。未着用のしきい値を0.10と低くしたのは、見逃すほうが誤報より高くつくからだ。

### 2. いつ知らせるか

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/design_lifecycle-dark.png">
  <img src="assets/design_lifecycle.png" alt="状態遷移：新しい未着用の枠は候補になり、5フレーム目でアラート状態になってイベントを送る。60秒後もいれば再び知らせ、3秒間映らなければ期限切れになる" width="100%">
</picture>

1フレームだけを見て知らせると瞬間的な誤検出で鳴り、見るたびに知らせると同じ人に鳴り続ける。そこで人ごとに状態を持たせる。5つのフレームに映って初めて知らせ、知らせた後の60秒間は再び知らせない。追跡は固定カメラとゆっくりした移動を前提にした単純なIoU方式だ。

### 3. アラートが監視員に届くまで

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/design_delivery-dark.png">
  <img src="assets/design_delivery.png" alt="シーケンス図：検出器がイベントをQoS 1でブローカーに発行し、確認を受け取る。ブローカーがAPIサーバーに届けると、サーバーはevent_idで一度だけ保存して確認を返す。監視画面は2秒ごとにサーバーに問い合わせ、アラートと画面の画像を受け取る" width="100%">
</picture>

アラートは失われてはならず、二度表示されてもいけない。MQTT QoS 1は「少なくとも1回」の配信なので重複が起こりうるため、サーバーが `event_id` で一度だけ保存する。下は実際に起動したシステムの監視画面だ。空の画面で検出器が起動し、最初のアラートが入ってくる。

<p align="center">
  <img src="assets/dashboard.gif" width="760" alt="監視画面。アラートのなかった画面に最初の未着用アラートのカードが画像付きで現れ、カメラの状態がオンラインに変わる">
</p>

起動した状態で、この設計が約束する動作を自動でチェックする（`tools/smoke_test.py`、11項目合格）。

| 状況 | 結果 |
|---|---|
| 同じイベントが2回届く | 一度だけ保存 |
| サーバーが落ちている間にイベントが発生 | サーバーが再起動した後にそのイベントを受け取る |
| 検出器が強制終了される | 0.1秒後にブローカーがオフラインを通知（Last Will） |
| 壊れたメッセージを受信 | 無視して動作を続ける |

## 何を改善したか

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/chart_improvements-dark.png">
  <img src="assets/chart_improvements.png" alt="変更前と変更後：推論時間10.6から4.0 ms、見逃した未着用67から56件、誤報91から138件（代償）、1人へのアラート6から1件、コンテナ19.4から29.6 FPS、CPU 12.8から3.4コア" width="100%">
</picture>

灰色が変更前、青が変更後だ。3番目のグラフ（誤報）は悪くなった項目だ。しきい値を下げた代償を隠さないために一緒に載せた。

### 推論の最適化: PyTorch → ONNX → TensorRT

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/chart_tensorrt-dark.png">
  <img src="assets/chart_tensorrt.png" alt="Tesla T4でのフレームあたりの時間：PyTorch 10.64、ONNX Runtime 6.55、TensorRT FP32 5.70、FP16 4.04、INT8 4.32 ms。mAP50は0.9232から0.9187の間で維持" width="100%">
</picture>

- TensorRT FP16で全体は2.6倍、モデルの推論だけを見ると5倍速くなった。mAP50の低下は0.002だ。
- INT8はこのモデルではFP16より速くならず、精度だけが少し下がったので採用しなかった。
- 推論が1.6 msまで縮むと、前処理と後処理（2.4 ms）が全体の半分を超える。次のボトルネックはモデルの外にある。

### 未着用のしきい値: 見逃しと誤報のトレードオフ

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/chart_threshold-dark.png">
  <img src="assets/chart_threshold.png" alt="未着用のしきい値ごとの見逃しと誤報：0.05で49と190、0.10で56と138、0.25で67と91、0.50で96と48" width="100%">
</picture>

テストセット500枚（未着用580人）でしきい値を変えながら数えた。デフォルトの0.25の代わりに0.10を選んだ。見逃しが11件減り、誤報が47件増える。増えた誤報をVLMでふるい落とす計画は[効果がなかった](#効果がなかった試み)。

### コンテナでは推論スレッドを減らしたほうが速かった

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/chart_threads-dark.png">
  <img src="assets/chart_threads.png" alt="コンテナパイプラインのスレッド設定ごとのFPS、遅延、CPU：デフォルトの12スレッドは19.4 FPS、63.6 ms、12.8コア。4スレッドは29.6 FPS、33.4 ms、3.4コア" width="100%">
</picture>

- 最初にコンテナで起動すると、検出器がCPUを10コア以上使いながら11 FPSしか出なかった。推論エンジンのデフォルトがコア数と同じだけスレッドを作り、仕事がないときもCPUを握ったまま待つためだった。同じVM内で偽カメラが4K映像を再エンコードしていた負荷を取り除いた後も、デフォルトでは19 FPSにとどまった。
- スレッド1・2・4・6・8個でそれぞれ起動して測り、あらかじめ決めたルール（FPSが最高値の97%以上のもののうちCPUが最も低いもの）で4個を選んだ。
- 同じMacで直接実行するとスレッド1個でも17 msなのに、コンテナ（Linux VM）の中では72 msかかる。原因は確認できていない。そのため、このグラフはMacのDockerで動かすデモにだけ当てはまり、実際のエッジデバイスの性能を示すものではない。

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
| VLM（Qwen2.5-VL-3B、vLLM）に「ヘルメットか」を再度尋ねる | 誤報をふるい落とす | 誤報64件を消す代わりに、正しいアラート89件を消した。recall 0.902 → 0.748 |
| 帽子の映像を自動ラベリングして追加学習 | 帽子をヘルメットと見なさなくなる | 学習になかった帽子の映像3本のうち1本しか直らなかった。不採用 |
| TensorRT INT8 | FP16より速い | 4.3 ms対4.0 msでむしろ遅く、mAP50だけが0.003下がった |

VLMの実験ではもう一つ学んだ。最初の試みでVLMは99%を「着用」と答えたが、原因はモデルでも解像度でもなくプロンプトだった。回答形式を選択肢として並べると小さなモデルが最初の選択肢をそのまま写し、形式を変えるだけで精度が0.49 → 0.78になった（[E07](experiments.md)）。

## 既知の限界

<p align="center">
  <img src="assets/cap_as_helmet.jpg" width="860" alt="野球帽、ニット帽、衛生帽をかぶった人が緑の枠（着用）で表示された4つの場面。何もかぶっていない人だけが赤の枠で表示される">
</p>

- **普通の帽子をヘルメットと判定する。** ヘルメットが映っていない作業映像6本で見つけた頭部180個のうち157個（87%）を、0.84〜0.87の確信度で着用と判定した。着用と判定されるとアラートが鳴らないため、帽子をかぶった未着用者を見逃す。
- テストセットのスコア（mAP50 0.92）では見えなかった問題だ。テストセットにも帽子をかぶった人が少ないためと考えられる。
- コンテナの性能値はMacのDockerでのものだ。Jetsonのような実際のエッジデバイスでは測定できていない。
- デモ用の構成だ。ブローカーに認証と暗号化がなく、カメラは1台、ストレージはSQLiteファイル1つだ。
- Kubernetes、DeepStream、GStreamerは扱っていない。

## 実行

サンプル映像を1本 `samples/site1.mp4` に置いて実行する。学習は不要で、リポジトリの `weights/best.onnx` を使う。

```bash
docker compose up -d --build        # 監視画面 http://localhost:8000
docker compose down -v
```

動作チェックと学習の再現:

```bash
pip install grpcio-tools "paho-mqtt>=2.0" && bash tools/gen_proto.sh
python tools/smoke_test.py --video samples/site1.mp4          # 起動した状態でチェック11項目

pip install -r requirements.txt                                 # 学習・評価
python data/voc2yolo.py --src <kaggle-hardhat> --dst datasets/hardhat
python train/train.py --data datasets/hardhat/hardhat.yaml
python train/evaluate.py --weights runs/y11n_hardhat/weights/best.pt --data datasets/hardhat/hardhat.yaml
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

- データ: [Hard Hat Detection](https://www.kaggle.com/datasets/andrewmvd/hard-hat-detection)（Kaggle、CC0）5,000枚。学習4,000 / 検証500 / テスト500
- デモ映像: Pexels。一覧は[samples.md](samples.md)
- アーキテクチャ図は[stack-diagram](https://github.com/caru-ini/stack-diagram)、設計図は[diagram-design](https://github.com/cathrynlavery/diagram-design)で描いた。ロゴは各プロジェクトの公式リポジトリから取得しており、商標は各所有者に帰属する。
