<p align="center"><img src="https://raw.githubusercontent.com/smartedge-tech-dev/sme-modbus-sim/main/docs/assets/logo.svg" width="112" alt="SME ModbusSim logo"></p>

<h1 align="center">SME ModbusSim</h1>

<p align="center"><strong>ノート PC 1 台で、Modbus デバイスをまるごと再現。</strong><br>PCS・BMS・メータ・センサを TCP / UDP / TLS / シリアルで、ライブ Web UI 付き。</p>

<p align="center"><a href="https://smartedge-tech.com/open-source/#modbus-sim"><b>Web サイト</b></a> · <a href="https://smartedge-tech-dev.github.io/sme-modbus-sim/ja/"><b>ドキュメント</b></a> · <a href="https://github.com/smartedge-tech-dev/sme-modbus-sim/releases/latest"><b>ダウンロード</b></a></p>

<p align="center"><a href="https://github.com/smartedge-tech-dev/sme-modbus-sim/actions/workflows/ci.yml"><img src="https://github.com/smartedge-tech-dev/sme-modbus-sim/actions/workflows/ci.yml/badge.svg" alt="CI"></a> <a href="https://github.com/smartedge-tech-dev/sme-modbus-sim/releases/latest"><img src="https://img.shields.io/github/v/release/smartedge-tech-dev/sme-modbus-sim" alt="release"></a> <a href="https://github.com/smartedge-tech-dev/sme-modbus-sim/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-MIT-5b5bd6" alt="license MIT"></a> <img src="https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20Docker-0a7bbb" alt="platform"> <img src="https://img.shields.io/badge/python-3.11%2B-3776ab" alt="python 3.11+"></p>

<p align="center"><a href="README.md">English</a> | <strong>日本語</strong> | <a href="README.zh-CN.md">简体中文</a></p>

<p align="center"><img src="https://raw.githubusercontent.com/smartedge-tech-dev/sme-modbus-sim/main/docs/assets/screenshots/ja/live.gif" alt="レジスタのライブ値、トレンド、Modbus 通信ログ" width="100%"></p>

ライブ Web UI 付きの、無料・オープンソース（MIT）の Modbus TCP / RTU スレーブ（サーバー）シミュレーターです。
Windows / Linux / Docker で動作します。蓄電池 PCS、BMS、電力量計、環境センサー、
あるいは YAML で記述した任意のレジスタマップを模擬し、実際の Modbus マスター（EMS、ゲートウェイ、modpoll、
pymodbus など）が読み書きする様子を、値の変化とともにブラウザで確認できます。

本プロジェクト向けに書かれた asyncio ベースのプロトコルコア、FastAPI、pyserial で構成されています。フロントエンドの
ビルド工程はありません。

SME ModbusSim は無料の MIT ライセンスで、[smart-edge（智届科技）](https://smartedge-tech.com) が開発しています。
カスタム開発も承ります。[商用サポート・カスタム開発](#商用サポートカスタム開発) をご覧ください。

## 主な機能

- **6 種類のトランスポート** — Modbus TCP、Modbus UDP、Modbus/TCP Security（TLS、クライアント証明書とロール）、RTU over TCP、シリアル RTU、シリアル ASCII を同時に利用可能（[リスナー](https://smartedge-tech-dev.github.io/sme-modbus-sim/ja/configuration/#listeners)）。
- **1 ポートで複数デバイス** — 1 つのリスナーが複数のユニット ID を受け持ち、1 台のデバイスを複数のリスナーに接続可能。
- **独自のプロトコルコア** — ファンクションコード 01〜06、0F、10、16、17、2B/0E と標準の例外レスポンス、シリアル診断 07 / 08 / 0B / 0C / 11。
- **豊富なデータ型** — `bool` / `bit`、16 / 32 / 64 ビット整数、`float32` / `float64`、`string`、`enum`、バイト / ワードオーダー、スケール、オフセット（[ポイント](https://smartedge-tech-dev.github.io/sme-modbus-sim/ja/configuration/#points)）。
- **リアルな挙動** — PCS は出力指令値へランプ追従、BMS は SOC を積算、電力量計はサイトの収支を表示。正弦波、ランダムウォーク、式、カウンター、パルス、CSV リプレイ（[挙動](https://smartedge-tech-dev.github.io/sme-modbus-sim/ja/behaviors-templates/)）。
- **テンプレート** — 蓄電池 PCS、BMS、電力量計、センサー、SunSpec PV インバーター / 電力量計 / DER / 蓄電池、ユーザーローカルテンプレート、「デバイスをテンプレートとして保存」。
- **障害注入** — 遅延、無応答、例外、CRC 不正、切断などを UI・REST・プリセットから（[障害注入](https://smartedge-tech-dev.github.io/sme-modbus-sim/ja/faults/)）。
- **実機のスキャンと記録** — 読み取り専用スキャンでデータ型を推定してテンプレート化、記録でリプレイ用 CSV を作成（[スキャン](https://smartedge-tech-dev.github.io/sme-modbus-sim/ja/quick-start/)）。
- **ライブ Web UI** — WebSocket によるライブ値、書き込み、トレンド、通信ログ、統計。デバイスは UI・YAML・[Excel](https://smartedge-tech-dev.github.io/sme-modbus-sim/ja/excel/) で編集。REST / WebSocket [API](https://smartedge-tech-dev.github.io/sme-modbus-sim/ja/http-api/)。英語・日本語・簡体字中国語。
- **安全に編集** — 未保存マーク付きのファイルメニュー、デバイス削除とインポートの元に戻す、点ごとの挙動エディタ、全点の値を保存する名前付きシナリオと JSON スナップショット、選択した点への一括書き込み、Excel / CSV 点表（[HTTP API](https://smartedge-tech-dev.github.io/sme-modbus-sim/ja/http-api/)）。
- **自動化に対応** — `--seed` による再現可能な実行、`/healthz` と `/readyz` のプローブ、任意のアクセストークン、`file:line` 形式のエラーを出す `validate`、Docker の `HEALTHCHECK`、pytest フィクスチャ（[自動化と CI](https://smartedge-tech-dev.github.io/sme-modbus-sim/ja/automation/)）。
- **どこでも動作** — Windows exe、マルチアーキテクチャ Docker（amd64 / arm64 / arm/v7）とオフラインアーカイブ、`pip install`。

> SunSpec Alliance とは提携・推奨・認証の関係にありません。`sunspec_pv_inverter`（モデル 1, 103, 120-123, 160）、`sunspec_meter`（モデル 1, 203）、`sunspec_der`（モデル 1, 701-705）、`sunspec_battery`（モデル 1, 802, 803）テンプレートは、公開されている SunSpec モデル定義（Apache-2.0）から生成した、SunSpec Modbus モデルを実装するものです。特定メーカーのレジスタマップは内蔵していません。お手元のマップは Excel またはユーザーローカルテンプレートで非公開のまま取り込めます。

## スクリーンショット

<table>
  <tr>
    <td width="50%"><a href="https://raw.githubusercontent.com/smartedge-tech-dev/sme-modbus-sim/main/docs/assets/screenshots/ja/overview.png"><img src="https://raw.githubusercontent.com/smartedge-tech-dev/sme-modbus-sim/main/docs/assets/screenshots/ja/overview.png" alt="デバイス一覧、レジスタのライブ値、SOC トレンド、例外を注入した Modbus 通信ログ"></a><br><sub>デバイス一覧、レジスタのライブ値、SOC トレンド、例外を注入した Modbus 通信ログ</sub></td>
    <td width="50%"><a href="https://raw.githubusercontent.com/smartedge-tech-dev/sme-modbus-sim/main/docs/assets/screenshots/ja/faults.png"><img src="https://raw.githubusercontent.com/smartedge-tech-dev/sme-modbus-sim/main/docs/assets/screenshots/ja/faults.png" alt="障害注入：有効なルールと新規ルールフォーム"></a><br><sub>障害注入：有効なルールと新規ルールフォーム</sub></td>
  </tr>
  <tr>
    <td width="50%"><a href="https://raw.githubusercontent.com/smartedge-tech-dev/sme-modbus-sim/main/docs/assets/screenshots/ja/stats.png"><img src="https://raw.githubusercontent.com/smartedge-tech-dev/sme-modbus-sim/main/docs/assets/screenshots/ja/stats.png" alt="リスナー別の統計とレジスタのトレンド"></a><br><sub>リスナー別の統計とレジスタのトレンド</sub></td>
    <td width="50%"><a href="https://raw.githubusercontent.com/smartedge-tech-dev/sme-modbus-sim/main/docs/assets/screenshots/ja/add-device.png"><img src="https://raw.githubusercontent.com/smartedge-tech-dev/sme-modbus-sim/main/docs/assets/screenshots/ja/add-device.png" alt="デバイスの追加：組み込みテンプレート"></a><br><sub>デバイスの追加：組み込みテンプレート</sub></td>
  </tr>
  <tr>
    <td width="50%"><a href="https://raw.githubusercontent.com/smartedge-tech-dev/sme-modbus-sim/main/docs/assets/screenshots/ja/scan.png"><img src="https://raw.githubusercontent.com/smartedge-tech-dev/sme-modbus-sim/main/docs/assets/screenshots/ja/scan.png" alt="実機のスキャン（読み取り専用）"></a><br><sub>実機のスキャン（読み取り専用）</sub></td>
  </tr>
</table>

## クイックスタート

### Windows exe

[Releases](https://github.com/smartedge-tech-dev/sme-modbus-sim/releases/latest) から `sme-modbus-sim-v<version>-windows.exe`
をダウンロードして実行します。ブラウザで http://127.0.0.1:8081/ が開きます。
`-c` を付けずに起動すると `%USERPROFILE%\.sme-modbus-sim\config.yaml` を使います（初回起動時に同梱のデモ構成から
作成）。**ファイル > 保存** した変更は再起動後も残ります。

### Docker

```bash
docker run --rm -p 8081:8081 -p 5020:5020 -p 5021:5021 ghcr.io/smartedge-tech-dev/sme-modbus-sim
```

イメージは `linux/amd64`、`linux/arm64`、`linux/arm/v7` 向けに公開されます。オフライン用アーカイブ
（`docker load -i`）は各リリースに添付されます。ローカル時刻を使うには `-e TZ=Asia/Tokyo` を指定します（既定は UTC）。
独自の設定を使う場合: `-v ./my.yaml:/app/configs/my.yaml ... -c configs/my.yaml`。
名前付きシナリオ（**ファイル > シナリオ…**）は設定ファイルと同じフォルダーの `scenarios/` に保存されるため、
書き込み可能なフォルダーごとマウントすると設定と一緒に残ります: `-v ./site:/app/site ... -c site/my.yaml` なら
`./site/scenarios/` に保存されます。同梱のデモ設定ではコンテナー内の `~/.sme-modbus-sim/scenarios/` に保存され、
`--rm` で消えます。

`-c` なしで起動すると（pip・ソース・Docker・Windows exe 共通）`~/.sme-modbus-sim/config.yaml` を使います。初回起動時に
同梱デモから作成され、**ファイル > 保存**・ユーザーテンプレート・名前付きシナリオはこのフォルダーに保存されます
（インストール先のパッケージには書き込みません）。イメージ内では `/home/sim/.sme-modbus-sim` なので、
`-v sme-modbus-sim:/home/sim/.sme-modbus-sim` で永続化できます。Web UI / HTTP API のアクセストークン（任意）:
`-e SME_SIM_TOKEN=...`（ブラウザーでは一度 `http://HOST:8081/?token=...` を開く。スクリプトは
`Authorization: Bearer ...`。[HTTP API](https://smartedge-tech-dev.github.io/sme-modbus-sim/ja/http-api/#authentication) 参照）。
イメージには `GET /healthz`（ポート 8081）の `HEALTHCHECK` があります。

### シリアル RTU と RTU over TCP

シリアル RTU は既定で 19200 baud、8E1 です（`type: rtu`、`port: COM5` または `/dev/ttyUSB0`）。RTU over TCP は RTU フレームを TCP ポートで提供し、シリアルゲートウェイや RTU over TCP モードのマスター向けです。シリアル ASCII（`type: ascii`）は既定で 19200 baud、7E1 で、1 s 文字が届かなければ未完のフレームを破棄します（`char_timeout`）。

```yaml
listeners:
  - {id: com1, type: rtu, port: COM5, baudrate: 19200, parity: E}   # serial RTU, 8E1
  - {id: gw1, type: rtu_over_tcp, host: 0.0.0.0, port: 5021}        # RTU over TCP
```

Docker ではシリアルアダプターを `--device` でコンテナーに渡します（Linux ホスト。コンテナーは root 以外で動作するため、デバイスのグループを追加します）:

```bash
docker run --rm --device /dev/ttyUSB0 --group-add dialout -p 8081:8081 \
  -v ./serial.yaml:/app/configs/serial.yaml ghcr.io/smartedge-tech-dev/sme-modbus-sim \
  python -m sme_modbus_sim run -c configs/serial.yaml --host 0.0.0.0 --no-browser
```

マスター側: `modpoll -m rtu -b 19200 -d 8 -p even -a 1 -0 -r 0 -c 4 -t 4 COM6`（シリアル接続の相手側）、RTU over TCP は `modpoll -m enc -p 5021 -a 4 -0 -r 0 -c 2 -t 3 127.0.0.1`。

1 台の Windows PC で試す場合: Windows には仮想 COM ポートのペアが標準で用意されていません。[SerialLoom](https://github.com/RahulP5/SerialLoom)（無料、MIT）でペアを作るか、USB-RS485 アダプター 2 本を相互配線するか、`rtu_over_tcp` リスナーで RTU フレームを TCP 越しに試験します。比較・手順・注意点は [Windows でのシリアル試験](https://smartedge-tech-dev.github.io/sme-modbus-sim/ja/windows-serial/) を参照。Linux、macOS、WSL2 では `port: pty` で ModbusSim 自身がペアを作成します。

### ソースから実行 / pip

リリース版は [PyPI](https://pypi.org/project/sme-modbus-sim/) で公開しています。[pipx](https://pipx.pypa.io/)（専用の隔離環境）または仮想環境への `pip` でコマンドをインストールできます。

```bash
pipx install sme-modbus-sim      # or, inside a venv: pip install sme-modbus-sim
sme-modbus-sim                   # = sme-modbus-sim run
```

初回起動時に同梱デモから `~/.sme-modbus-sim/config.yaml` を作成します。更新は `pipx upgrade sme-modbus-sim`（または `pip install -U sme-modbus-sim`）。

ソースのチェックアウトから実行する場合：

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt        # Windows: .venv\Scripts\pip
.venv/bin/python -m sme_modbus_sim run -c configs/demo-site.yaml
```

http://127.0.0.1:8081/ を開きます。Python 3.11 以上が必要です。

| コマンド / オプション | 内容 |
|---|---|
| `sme-modbus-sim [run]` | シミュレーターを起動します（`run` は省略可） |
| `-c, --config FILE` | YAML 設定ファイル（既定: `~/.sme-modbus-sim/config.yaml`。初回起動時に同梱デモ `configs/demo-site.yaml` から作成） |
| `--host 0.0.0.0` | Web UI のバインドアドレス（既定はローカルホストのみ） |
| `--http-port 8081` | Web UI のポート |
| `--no-browser` | ブラウザを開きません |
| `--browser` | ブラウザを開きます（既定） |
| `--templates-dir DIR` | ユーザーテンプレートのディレクトリ（既定: `$SME_MODBUS_SIM_TEMPLATES` または `~/.sme-modbus-sim/templates`）。ディレクトリでないパスを指定すると警告を出し、ユーザーテンプレートは読み込みません |
| `--token TOKEN` | Web UI / HTTP API にこのトークンを要求します（既定: `$SME_SIM_TOKEN`。未設定なら無効） |
| `--seed N` | 乱数系の挙動と故障ルールのシードを固定し、実行を再現可能にします（`simulation.seed` より優先） |
| `-v, --verbose` / `--version` | デバッグログ / バージョン表示 |
| `validate [-c] CONFIG` | 設定ファイル（ビヘイビア式を含む）を検証して終了します（0 = 正常、2 = エラー） |
| `templates` | デバイステンプレートを一覧表示します |
| `scan ...` | 実機を読み取り専用でスキャンし、ユーザーテンプレートを作成します（[実機のスキャンと記録](https://smartedge-tech-dev.github.io/sme-modbus-sim/ja/quick-start/) 参照） |
| `record ...` | 実機を読み取り専用でポーリングし、リプレイ用 CSV に記録します |
| `init [PATH] [--preset minimal\|serial\|demo] [--force]` | コメント付きのひな形設定ファイルを書き出します（既定 `./sme-modbus-sim.yaml`。既存ファイルは `--force` のときだけ上書き） |

各サブコマンドのオプションは `sme-modbus-sim SUBCOMMAND --help` で確認できます。

起動時に Modbus リスナーの一覧（アドレスまたはシリアルデバイス、ユニット ID = デバイス）と、リスナーごとに
そのままコピーして使える `modpoll` コマンドを表示します（`0.0.0.0` は `127.0.0.1` と表示）。リスナーのポートや
Web UI のポートが使用中の場合は、ポートと変更箇所（設定の `listeners[].port`、または `--http-port`）を示す
`error:` 1 行を出して終了します（終了コード 2）。`--host` / `--http-port` は Web UI 用で、Modbus のポートは
設定ファイルの `listeners:` で指定します。

```bash
sme-modbus-sim init my-site.yaml          # プリセット: minimal（既定）、serial、demo
sme-modbus-sim validate my-site.yaml
sme-modbus-sim -c my-site.yaml
```

デモ設定には 4 台のデバイスがあります。Modbus TCP ポート **5020** に蓄電池 PCS（ユニット 1）、BMS（ユニット 2）、
系統連系点の電力量計（ユニット 3）、そして RTU over TCP リスナー（ポート **5021**）経由でのみ接続できる
室内センサー（ユニット 4）です。

## Modbus マスターでのテスト

```bash
# modpoll（アドレスは既定で 1 始まり。-0 でプロトコルアドレス）
modpoll -m tcp -p 5020 -a 1 -0 -r 0 -c 4 -t 4 127.0.0.1
modpoll -m enc -p 5021 -a 4 -0 -r 0 -c 2 -t 3 127.0.0.1      # RTU over TCP
```

```python
from pymodbus.client import ModbusTcpClient

client = ModbusTcpClient("127.0.0.1", port=5020)
client.connect()
print(client.read_holding_registers(0, count=2, device_id=1).registers)
client.write_register(0, 200, device_id=1)   # PCS-1 p_setpoint = 20.0 kW（int16 x0.1）
client.close()
```

## smart-edge のシミュレータシリーズ

SME ModbusSim は、smart-edge が公開している無料・MIT ライセンスのプロトコルシミュレータシリーズの 1 つです。
Web UI と操作体系は共通なので、1 つ覚えれば他のシミュレータも同じ感覚で使えます。

| シミュレータ | 対象 | ドキュメント |
|---|---|---|
| [SME BACnetSim](https://github.com/smartedge-tech-dev/sme-bacnet-sim) | BACnet/IP デバイスシミュレータ | [ドキュメント](https://smartedge-tech-dev.github.io/sme-bacnet-sim/ja/) |
| **SME ModbusSim**（本プロジェクト） | Modbus TCP / RTU / UDP / TLS スレーブ（サーバー）シミュレーター | [ドキュメント](https://smartedge-tech-dev.github.io/sme-modbus-sim/ja/) |
| [SME OCPPSim](https://github.com/smartedge-tech-dev/sme-ocpp-sim) | OCPP 1.6J / 2.0.1 充電器シミュレーター | [ドキュメント](https://smartedge-tech-dev.github.io/sme-ocpp-sim/ja/) |

smart-edge のオープンソースツール一覧: <https://smartedge-tech.com/open-source/>

## 商用サポート・カスタム開発

SME ModbusSim は **smart-edge** — 南京智届科技有限公司（智届科技）が開発しています。2023 年の創業以来、太陽光、
蓄電池、EV などの分散型エネルギーリソース向けに、機器制御からクラウド、電力市場まで一気通貫のソフトウェアを開発してきました。
製品には AERIS RA プラットフォーム（リソースアグリゲーター向け）と、日本の電力市場向けの AC システム
（アグリゲーションコーディネーター）があります。日本語で、要件定義から設計、実装、運用・保守まで対応します。

サービス:

- エネルギーマネジメントシステム（EMS）: クラウド / オンサイト
- 電力市場向け RA / AC システム（JEPX、EPRX、OCCTO）
- エッジ IoT・機器制御ソフトウェア
- 機器連携: Modbus、MQTT、BACnet、ECHONET Lite、OpenADR 2.0b
- エネルギー予測とデータ分析
- クラウドインフラの設計・構築・運用

SME ModbusSim への機能追加や、お使いのデバイスまたは EMS との連携支援が必要ですか？ お気軽にお問い合わせください:

- Web サイト: <https://smartedge-tech.com>
- お問い合わせページ: <https://smartedge-tech.com/contact/>
- E-mail: [business@smartedge-tech.com](mailto:business@smartedge-tech.com)

## ライセンス

[MIT](https://github.com/smartedge-tech-dev/sme-modbus-sim/blob/main/LICENSE)、Copyright (c) 2026 smartedge-tech.com。

サードパーティ製コンポーネント（Python の依存パッケージ。Windows exe と Docker イメージでは、さらに CPython、PyInstaller ブートローダー、Debian ベースイメージ）は [THIRD-PARTY-NOTICES](https://github.com/smartedge-tech-dev/sme-modbus-sim/blob/main/THIRD-PARTY-NOTICES) に記載しています。`sme_modbus_sim/data/sunspec/` の SunSpec モデル定義は [Apache-2.0](https://github.com/smartedge-tech-dev/sme-modbus-sim/blob/main/sme_modbus_sim/data/sunspec/LICENSE) でライセンスされています。exe、Docker イメージ、各 GitHub Release にはライセンス全文（`THIRD-PARTY-LICENSES.txt`）を同梱しています。
