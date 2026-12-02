---
title: 無料の Modbus TCP / RTU スレーブシミュレーター（Web UI 付き）
description: 無料・オープンソースの Modbus スレーブ（サーバー）シミュレーター。Windows / Linux / Docker で動作し、Modbus TCP・RTU・ASCII・UDP・TLS に対応。実機なしで EMS・SCADA・ゲートウェイを試験できます。
---

# SME ModbusSim

ライブ Web UI 付きの、無料・オープンソース（MIT）の Modbus TCP / RTU スレーブ（サーバー）シミュレーターです。
Windows / Linux / Docker で動作します。蓄電池 PCS、BMS、電力量計、環境センサー、
あるいは YAML で記述した任意のレジスタマップを模擬し、実際の Modbus マスター（EMS、ゲートウェイ、modpoll、
pymodbus など）が読み書きする様子を、値の変化とともにブラウザで確認できます。

![レジスタのライブ値、トレンド、Modbus 通信ログ](../assets/screenshots/ja/live.gif)

SME ModbusSim は無料の MIT ライセンスで、[smart-edge（智届科技）](https://smartedge-tech.com) が開発しています。
カスタム開発も承ります。[商用サポート・カスタム開発](commercial-support.md) をご覧ください。

## 主な機能

- **6 種類のトランスポート** — Modbus TCP、Modbus UDP、Modbus/TCP Security（TLS、クライアント証明書とロール）、RTU over TCP、シリアル RTU、シリアル ASCII を同時に利用可能（[リスナー](configuration.md#listeners)）。
- **1 ポートで複数デバイス** — 1 つのリスナーが複数のユニット ID を受け持ち、1 台のデバイスを複数のリスナーに接続可能。
- **独自のプロトコルコア** — ファンクションコード 01〜06、0F、10、16、17、2B/0E と標準の例外レスポンス、シリアル診断 07 / 08 / 0B / 0C / 11。
- **豊富なデータ型** — `bool` / `bit`、16 / 32 / 64 ビット整数、`float32` / `float64`、`string`、`enum`、バイト / ワードオーダー、スケール、オフセット（[ポイント](configuration.md#points)）。
- **リアルな挙動** — PCS は出力指令値へランプ追従、BMS は SOC を積算、電力量計はサイトの収支を表示。正弦波、ランダムウォーク、式、カウンター、パルス、CSV リプレイ（[挙動](behaviors-templates.md)）。
- **テンプレート** — 蓄電池 PCS、BMS、電力量計、センサー、SunSpec PV インバーター / 電力量計 / DER / 蓄電池、ユーザーローカルテンプレート、「デバイスをテンプレートとして保存」。
- **障害注入** — 遅延、無応答、例外、CRC 不正、切断などを UI・REST・プリセットから（[障害注入](faults.md)）。
- **実機のスキャンと記録** — 読み取り専用スキャンでデータ型を推定してテンプレート化、記録でリプレイ用 CSV を作成（[スキャン](quick-start.md)）。
- **ライブ Web UI** — WebSocket によるライブ値、書き込み、トレンド、通信ログ、統計。デバイスは UI・YAML・[Excel](excel.md) で編集。REST / WebSocket [API](http-api.md)。英語・日本語・簡体字中国語。
- **安全に編集** — 未保存マーク付きのファイルメニュー、デバイス削除とインポートの元に戻す、点ごとの挙動エディタ、全点の値を保存する名前付きシナリオと JSON スナップショット、選択した点への一括書き込み、Excel / CSV 点表（[HTTP API](http-api.md)）。
- **自動化に対応** — `--seed` による再現可能な実行、`/healthz` と `/readyz` のプローブ、任意のアクセストークン、`file:line` 形式のエラーを出す `validate`、Docker の `HEALTHCHECK`、pytest フィクスチャ（[自動化と CI](automation.md)）。
- **どこでも動作** — Windows exe、マルチアーキテクチャ Docker（amd64 / arm64 / arm/v7）とオフラインアーカイブ、`pip install`。

> SunSpec Alliance とは提携・推奨・認証の関係にありません。`sunspec_pv_inverter`（モデル 1, 103, 120-123, 160）、`sunspec_meter`（モデル 1, 203）、`sunspec_der`（モデル 1, 701-705）、`sunspec_battery`（モデル 1, 802, 803）テンプレートは、公開されている SunSpec モデル定義（Apache-2.0）から生成した、SunSpec Modbus モデルを実装するものです。特定メーカーのレジスタマップは内蔵していません。お手元のマップは Excel またはユーザーローカルテンプレートで非公開のまま取り込めます。

## 主な用途

- **実機なしで Modbus マスターを試験。** EMS、SCADA、PLC、ゲートウェイの接続先を、実機のスレーブから
  シミュレーターに切り替えるだけです。
- **現場を手元で再現。** [Excel ポイントリスト](excel.md) を取り込むか、
  [蓄電池 PCS・BMS・電力量計・SunSpec のテンプレート](behaviors-templates.md) から始めるか、実機を scan / record
  します（[クイックスタート](quick-start.md)）。
- **異常系の試験。** タイムアウト、例外応答などを [障害注入](faults.md) で再現できます。

## smart-edge のシミュレータシリーズ

SME ModbusSim は、smart-edge が公開している無料・MIT ライセンスのプロトコルシミュレータシリーズの 1 つです。
Web UI と操作体系は共通なので、1 つ覚えれば他のシミュレータも同じ感覚で使えます。

| シミュレータ | 対象 | ドキュメント |
|---|---|---|
| [SME BACnetSim](https://github.com/smartedge-tech-dev/sme-bacnet-sim) | BACnet/IP デバイスシミュレータ | [ドキュメント](https://smartedge-tech-dev.github.io/sme-bacnet-sim/ja/) |
| **SME ModbusSim**（本プロジェクト） | Modbus TCP / RTU / UDP / TLS スレーブ（サーバー）シミュレーター | [ドキュメント](https://smartedge-tech-dev.github.io/sme-modbus-sim/ja/) |
| [SME OCPPSim](https://github.com/smartedge-tech-dev/sme-ocpp-sim) | OCPP 1.6J / 2.0.1 充電器シミュレーター | [ドキュメント](https://smartedge-tech-dev.github.io/sme-ocpp-sim/ja/) |

smart-edge のオープンソースツール一覧: <https://smartedge-tech.com/open-source/>
