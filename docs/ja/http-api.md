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
| GET | `/readyz` | 準備完了：全リスナーが running なら 200、そうでなければ 503（[自動化と CI](automation.md) 参照） |
| GET | `/healthz` | 死活確認：Web サーバーが応答すれば 200。トークン不要 |
| GET | `/api/version` | シミュレーターのバージョン |
| WS | `/ws` | 値の変化、通信ログ、イベントのライブストリーム |

```bash
curl -X POST http://127.0.0.1:8081/api/devices/PCS-1/points/p_setpoint/write \
     -H "Content-Type: application/json" -d '{"value": 20}'
```

ボディは `value` を持つ JSON オブジェクトです。不正なボディ（JSON として不正、オブジェクトでない、`value` がない）は
`400` と `{"detail", "error"}` を返します。値は厳密に検査されます：`bit` / `bool` は `true` / `false`、`0` / `1`、
文字列 `1` / `true` / `on` / `yes` と `0` / `false` / `off` / `no` のみ、`string` は文字列または数値（文字列として保存）で、
オブジェクト・配列・`null` は不可、`enum` は datatype の範囲内の整数またはラベルで、小数は不可です。`min` / `max` や
datatype の範囲外の値も `400` です。`POST /api/write` も各エントリに同じ検査を行います（下記「一括書き込みとシナリオ」参照）。
`writes` がオブジェクトのリストでない場合や `atomic` が真偽値でない場合も `400` です。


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
| `GET` | `/api/config/csv` | 実行中の設定のポイントを CSV で出力（UTF-8 BOM 付き）。`/api/config/import` は `.csv` も受け付けます |
| `POST` | `/api/templates/reload` | ユーザーテンプレートディレクトリを再読込。`loaded` とファイルごとの `errors` を返す |
| `POST` | `/api/templates/from-device/{device}` | デバイスの展開済みポイントをユーザーテンプレートとして保存（`{"name", "overwrite"}`）。既存なら `409` |

## 一括書き込みとシナリオ

| Method | Path | 説明 |
|---|---|---|
| `POST` | `/api/write` | 複数ポイントを書き込む: `{"writes": [{"device", "point", "value"}, ...], "atomic": false}` |
| `GET` | `/api/snapshot` | 全ポイントの現在値（`?download=true` で `.json` 添付ファイル） |
| `POST` | `/api/snapshot` | スナップショット（`GET /api/snapshot` の JSON）を復元 |
| `GET` | `/api/scenarios` | 名前付きシナリオ一覧: `{"dir", "fingerprint", "scenarios": [{"name", "created", "points", "fingerprint", "matches"}]}` |
| `POST` | `/api/scenarios` | 現在値を `{"name"}` で保存（置き換えは `"overwrite": true`、`"snapshot": {...}` でアップロードしたスナップショットを保存）。既存なら `409` |
| `GET` | `/api/scenarios/{name}` | 保存済みスナップショット（`?download=true` で `{name}.json`） |
| `POST` | `/api/scenarios/{name}/restore` | 名前付きシナリオを復元 |
| `DELETE` | `/api/scenarios/{name}` | 名前付きシナリオを削除 |

**一括書き込み**は各値を単点書き込みと同じく検査し（min / max とデータ型の範囲。`access` は検査しない）、受け付けた
ポイントを 1 回でまとめて書き込みます（ログのイベント 1 件、UI 更新 1 回）。存在しないポイントや値を受け付けない
ポイントは書き込まず `skipped` に列挙します（`{"applied": [{"device", "point", "value"}], "skipped": [{"device", "point", "reason"}]}`）。
`"atomic": true` では 1 件でもスキップがあれば何も書き込まず、`400` と `{"detail": {"message", "errors": [...]}}` を返します。
変更されるのは列挙したポイントだけです。Web UI は「選択中**かつ**表示中」のポイントだけを送ります（フィルターで
隠れた選択や別デバイスの選択は書き込みません）。

**スナップショット / シナリオ**は実行時の状態で、設定ファイルには書き込みません:

```json
{"version": 1, "name": "full-load", "created": "2026-12-02T10:00:00+00:00", "fingerprint": "3f9c0a1b2c3d4e5f",
 "values": {"PCS-1": {"p_setpoint": 12.5, "mode": 2}}, "behaviors": {"PCS-1": {"soc": "random_walk"}}}
```

値は `GET /api/state` と同じ表現です（`enum` は数値、NaN / 未実装は `null`）。復元はポイント単位で書き込み（同じ
レジスタの bit は互いに独立、`sunspec_sf` を先に書く）、`{"applied": N, "skipped": [{"device", "point", "reason"}], "warnings": [...]}` を返します:

- 実行中の設定に存在しないポイントや値を受け付けないポイントはスキップして列挙します。
- `fingerprint` は全 `device/point` 名のハッシュです。異なる場合は別の設定のスナップショットである旨を警告します
  （一致するポイントは復元します）。
- 挙動（behavior）で動くポイントも復元しますが、次の tick で挙動に上書きされる旨を警告します（凍結はしません。
  値を保持したい場合は `freeze` 故障ルールを使います）。

名前付きシナリオは `-c` で指定した設定ファイルと同じフォルダーの `scenarios/` に `<name>.json`
（名前は `A-Z a-z 0-9 . _ -` の 1〜64 文字）として保存します。同梱のデモ設定を使っている場合は
`~/.sme-modbus-sim/scenarios/` に保存し、インストール先には書き込みません。Windows exe 既定の
`~/.sme-modbus-sim/config.yaml` も同じフォルダーを使います。Web UI では **ファイル > シナリオ…** から、選択して
ワンクリックで復元、現在値の保存、JSON のダウンロード / アップロードができます。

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

変更はすべて検証のうえ、`PUT /api/config` と同じ再読込で反映されます。実行中の設定はその場で更新されます
（指定したキーのみ書かれ、変更のない部分のコメントとレイアウトは残ります）。ファイルへの保存は `POST /api/config/save` です。
エラー：`404` 不明なデバイス、`409` 名前の重複、`400` 検証エラー（理由付き。`PUT /api/devices/{name}/config` は `PUT /api/config` と同様に各エラーの位置を `line N: path: message` で示し、`errors` と `error_details`（`path` / `line`）も返します）。
[デバイス管理](device-management.md) を参照してください。

## 統計のプッシュ

クライアントが 1 つ以上接続している間、`/ws` はリスナーごとのカウンタを 2 秒ごとに送信します。

![リスナー別の統計とレジスタのトレンド](../assets/screenshots/ja/stats.png)

```json
{"type": "stats", "t": 1764052800.0, "stats": {"tcp1": {"type": "tcp", "requests": {"3": 120}, "exceptions": {}, "clients": 1}}}
```

`stats` の形式は `GET /api/stats` と同じです。

## Authentication

トークンを設定しなければ動作は変わりません。`--token TOKEN` または環境変数 `SME_SIM_TOKEN`（オプションが優先）を
設定すると、`GET /healthz` を除くすべてのルートと `/ws` でトークンが必要になります。

- スクリプト: `Authorization: Bearer TOKEN`（`curl -H "Authorization: Bearer $SME_SIM_TOKEN" http://HOST:8081/api/state`）
- ブラウザー: 一度 `http://HOST:8081/?token=TOKEN` を開くと HttpOnly Cookie（`sme_sim_token_<port>`）が設定され、
  トークンなしの URL へリダイレクトされます。Cookie がないブラウザーには簡単なトークン入力ページが表示されます。
- トークンが誤り / なし: HTTP 401、WebSocket は close 1008（トークン設定時は `/ws` に同一オリジンの `Origin` も必要）。

保護されるのは Web UI / HTTP API のポートだけで、Modbus リスナーは対象外です。Docker: `-e SME_SIM_TOKEN=...`。

## 未保存の変更・元に戻す・インポートエラー

- `GET /api/state` と `/ws` の最初のフレームに `dirty`（実行中の設定がファイルと異なる）と `has_file` が含まれ、
  変化すると `/ws` が `{"type": "dirty", "dirty": bool}` を送ります。設定の変更（デバイスの追加・編集・削除、
  Excel / CSV インポート、YAML 適用、スキャン / リプレイの適用）で dirty になり、ポイント値やシナリオでは
  変わりません。`POST /api/config/save` で解除されます。
- `DELETE /api/devices/{name}` と成功した `POST /api/config/import` は `{"ok": true, ..., "undo": TOKEN}` を返します。
  `POST /api/undo/{TOKEN}`（120 秒以内・1 回限り）でデバイスを元の位置に、またはインポート前の設定（コメント付き）に
  戻します。ポイント値は戻りません（`"runtime_restored": false`）。404 = 不明・期限切れ、409 = インポート後に設定が変更済み。
- インポート失敗は 400 で `errors: [str]` と `error_details: [{sheet, row?, column?, message, path?}]` を返します
  （CSV のエラーは sheet が `CSV`、`row` はそのレコードが始まるファイルの物理行番号。複数行にわたる引用符付きセルがあっても後続の行番号はずれません）。警告には `warning_details` が付きます。

## 挙動エディタ

| Method | Path | 説明 |
|---|---|---|
| `GET` | `/api/behaviors` | 挙動の type とパラメータ（`{"types": [...], "editable": true}`） |
| `GET` | `/api/devices/{device}/behavior-targets` | デバイスの挙動を設定できる点と、点ごとに受け付ける挙動 type（形は下記） |
| `PUT` | `/api/devices/{device}/points/{point}/behavior` | 点の挙動を設定：`{"behavior": {...}}`、`{"behavior": null}`（削除）、`{"yaml": "type: sine
..."}` |

spec はパラメータスキーマ、次に点の datatype で検査されます（数値型：全 type、`bool` / `bit`：`pulse`・`expr`・`follow`、`string` / `enum` / `sunspec_sf`：拒否）。その点が受け付けない type は 400（許可される type を列挙）、`string` / `enum` / `sunspec_sf` の点は 409 で `detail` に理由、未知のデバイス・点は 404。`GET /api/devices/{device}/behavior-targets` は挙動を設定できる点（`points`）と、点ごとの `targets` を返します。各項目は 3 つの形のいずれかです：点名だけの文字列（`"p_setpoint"`）は数値型の点で、すべての挙動 type を受け付けます。`{point, behavior_kinds}` は `bit` / `bool` の点で、列挙された type のみ受け付けます。`{point, editable: false, reason}` は `string` / `enum` / `sunspec_sf` の点で、挙動を設定できません（`PUT .../behavior` はその理由で 409）。変更はデバイス編集と同じく実行中の構成に反映されてリロードされ（未保存マーク点灯、ファイルへは **ファイル > 保存**）、テンプレートのデバイスではそのデバイスの点オーバーライドとして保存されます（応答の `"override": true`）。スナップショットの各点には `behavior_spec`（spec 全体）と `behavior_edit`（`"all"`・`"bit"`・`null`）が付きます。
