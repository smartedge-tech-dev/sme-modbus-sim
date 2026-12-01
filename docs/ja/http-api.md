# HTTP API

Web UI はこの API を利用しており、スクリプトからも呼び出せます。すべてのルートは UI のポート（既定 8081）で提供されます。

| メソッド | パス | 内容 |
|---|---|---|
| GET | `/api/state` | シミュレーション、リスナー、デバイス、ポイント値のスナップショット |
| GET | `/api/templates` | 利用可能なデバイステンプレートとパラメーター |
| GET | `/api/history/{device}/{point}` | ポイントの直近のサンプル |
| POST | `/api/devices/{device}/points/{point}/write` | ポイントへ書き込み。ボディは `{"value": 12.5}` |
| POST | `/api/simulation` | 一時停止 / 再開と時間倍率: `{"running": true, "time_scale": 10}` |
| GET | `/api/config` | 現在の設定を YAML で取得 |
| PUT | `/api/config` | 設定を置き換え（ボディは YAML）。不正な場合は理由付きで拒否されます |
| POST | `/api/config/save` | 現在の設定を設定ファイルへ書き戻し |
| GET | `/api/trace` | 直近の Modbus 要求 / 応答。クエリ: `limit`, `unit`, `fc`, `listener`, `point` |
| GET | `/api/stats` | 要求カウンター |
| GET | `/api/version` | シミュレーターのバージョン |
| WS | `/ws` | 値の変化、通信ログ、イベントのライブストリーム |

```bash
curl -X POST http://127.0.0.1:8081/api/devices/PCS-1/points/p_setpoint/write \
     -H "Content-Type: application/json" -d '{"value": 20}'
```


## トレースレコード

`/api/trace` の各エントリ（WebSocket の `{"type": "trace"}` メッセージ内も同じ）は従来のフィールド
（`ts`, `listener_id`, `peer`, `direction`, `raw`, `unit_id`, `function_code`, `summary`, `exception_code`,
`error`, `fault`）に加えて、次のフィールドを持ちます。

| フィールド | 説明 |
|---|---|
| `table`, `address`, `count` | 要求のデータ範囲（`coil` / `discrete` / `input` / `holding`）。rx は書込み要求なら書込み範囲（FC17 は書込み側）、tx は読出し要求なら読出し範囲。データ範囲のない要求では `null` |
| `hits` | その範囲にあるポイントを、イベント時点でデコードしたもの。`[]` = 範囲にポイントなし、`null` = デコード不可（データ範囲なし・例外応答・未知の unit・ブロードキャスト・エラー） |
| `hits_more` | 32 を超えるポイントに当たった場合のみ。`hits` から省いた数 |

`hits` の各要素: `point`, `device`, `table`, `address`, `registers`, `coverage`（`full` / `partial`）、
および `bit`（bit ポイント）、`units`、`words`（そのポイントに掛かる要求 / 応答のレジスタ値・ビット）、
`value`（`scale`, `offset`, `scale_ref` を適用した値。`full` のときのみ）、`label`（enum のラベル）、
`first_word_index`（`partial` のみ。最初に含まれるレジスタのポイント内インデックス）。

- 読出し: rx はポイント名のみ、tx が応答の値を持ちます。
- 書込み: rx が書き込まれた値を持ちます（FC16 マスク書込みはポイントのみ）。
- 複数レジスタのポイントの一部だけを含む要求（`float32` の 1 ワードなど）は `partial` とし、値はデコードしません。
  部分書込みはデバイスが例外 02 で拒否します。

`GET /api/trace?point=p_ac` は、ポイント名にその文字列を含む（大文字小文字を区別しない）ヒットを持つエントリだけを返します。
WebSocket はトレースを最大 1 秒に 1 回、1 メッセージ最大 100 件で送ります。バーストの古い分はライブ配信から省かれます
（`"dropped": n`）が、`/api/trace` には残ります。

## Excel とユーザーテンプレート

| メソッド | パス | 説明 |
|---|---|---|
| `GET` | `/api/config/xlsx` | 実行中の設定を `.xlsx` で取得 |
| `GET` | `/api/config/xlsx-template` | 空のブック |
| `POST` | `/api/config/import` | ブックをインポート（マルチパート `file`）。エラー時 `400` とエラー一覧 |
| `POST` | `/api/templates/reload` | ユーザーテンプレートディレクトリを再読込。`loaded` とファイルごとの `errors` を返す |
| `POST` | `/api/templates/from-device/{device}` | デバイスの展開済みポイントをユーザーテンプレートとして保存（`{"name", "overwrite"}`）。既存なら `409` |

## 故障注入

| メソッド | パス | 説明 |
|---|---|---|
| `GET` | `/api/faults` | ルール一覧 `{"rules": [...]}`（`triggers`・`matches`・`active` 付き） |
| `POST` | `/api/faults` | ルールを作成（JSON）。`id` 付きで返す |
| `PUT` | `/api/faults/{id}` | ルールを更新。省略した項目は元の値のまま |
| `DELETE` | `/api/faults/{id}` | ルールを削除 |
| `POST` | `/api/faults/clear` | 全ルールを削除 |
| `POST` | `/api/faults/preset` | YAML / JSON プリセット（本文）を読み込み、全ルールを置換。`?replace=false` で追加 |
| `GET` | `/api/faults/export` | ルールを `faults.json` で返す |

変更は `/ws` に `{"type": "faults", "rules": [...]}` として配信されます。[故障注入](faults.md) を参照。

## デバイス管理

| メソッド | パス | 説明 |
|---|---|---|
| `POST` | `/api/devices` | デバイスを追加（JSON：`name`、`unit_id`、任意で `listeners`、`template`、`params`、`points` など） |
| `POST` | `/api/devices/{name}/duplicate` | デバイスを複製。任意の JSON `{"name", "unit_id"}`。省略時は `{name}_copy` と、同じリスナー上の次の空きユニット ID |
| `DELETE` | `/api/devices/{name}` | デバイスを削除 |
| `GET` | `/api/devices/{name}/config` | そのデバイスの設定（YAML） |
| `PUT` | `/api/devices/{name}/config` | 本文の YAML でそのデバイスを置き換え（名前の変更も可） |

変更はすべて検証のうえ、`PUT /api/config` と同じ再読込で反映されます。実行中の設定はモデルから書き直されます
（指定したキーのみ残り、YAML のコメントは失われます）。ファイルへの保存は `POST /api/config/save` です。
エラー：`404` 不明なデバイス、`409` 名前の重複、`400` 検証エラー（pydantic のエラーを `field: message` で列挙）。
[デバイス管理](device-management.md) を参照してください。

## 統計のプッシュ

クライアントが 1 つ以上接続している間、`/ws` はリスナーごとのカウンタを 2 秒ごとに送信します。

![リスナー別の統計とレジスタのトレンド](../assets/screenshots/ja/stats.png)

```json
{"type": "stats", "t": 1764052800.0, "stats": {"tcp1": {"type": "tcp", "requests": {"3": 120}, "exceptions": {}, "clients": 1}}}
```

`stats` の形式は `GET /api/stats` と同じです。
