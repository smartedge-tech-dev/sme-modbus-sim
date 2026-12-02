# HTTP API

Web UI 使用的就是这套 API，你也可以用脚本调用。所有路由都在 UI 端口（默认 8081）上提供。

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/state` | 模拟状态、监听器、设备及点值的快照 |
| GET | `/api/templates` | 可用的设备模板及其参数 |
| GET | `/api/history/{device}/{point}` | 某个点最近的采样 |
| POST | `/api/devices/{device}/points/{point}/write` | 写点，请求体 `{"value": 12.5}` |
| POST | `/api/simulation` | 暂停 / 继续并设置时间倍率：`{"running": true, "time_scale": 10}` |
| GET | `/api/config` | 以 YAML 获取当前配置 |
| PUT | `/api/config` | 替换配置（请求体为 YAML）；无效配置会连同原因一起被拒绝 |
| POST | `/api/config/save` | 把当前配置写回配置文件 |
| GET | `/api/trace` | 最近的 Modbus 请求 / 响应；查询参数 `limit`、`unit`、`fc`、`listener`、`point` |
| GET | `/api/stats` | 请求计数 |
| GET | `/readyz` | 就绪：所有监听器 running 时 200，否则 503（见[自动化与 CI](automation.md)） |
| GET | `/healthz` | 存活检查：Web 服务器能应答即 200；不需要令牌 |
| GET | `/api/version` | 模拟器版本 |
| WS | `/ws` | 数值变化、通信记录和事件的实时推送 |

```bash
curl -X POST http://127.0.0.1:8081/api/devices/PCS-1/points/p_setpoint/write \
     -H "Content-Type: application/json" -d '{"value": 20}'
```

请求体必须是带 `value` 的 JSON 对象。格式错误的请求体（非法 JSON、不是对象、缺少 `value`）返回
`400` 和 `{"detail", "error"}`。值按严格规则检查：`bit` / `bool` 只接受 `true` / `false`、`0` / `1` 以及字符串
`1` / `true` / `on` / `yes` 与 `0` / `false` / `off` / `no`；`string` 接受字符串或数字（按文本保存），不接受对象、数组或 `null`；
`enum` 接受 datatype 范围内的整数或其标签，不接受小数。超出 `min` / `max` 或 datatype 范围的值同样返回 `400`。
`POST /api/write` 对每一项做相同检查（见下文「批量写入与场景」）；`writes` 不是对象列表或 `atomic` 不是布尔值时也返回 `400`。


## 流量记录

`/api/trace` 的每条记录（WebSocket `{"type": "trace"}` 消息中的记录相同）保留原有字段
（`ts`、`listener_id`、`peer`、`direction`、`raw`、`unit_id`、`function_code`、`summary`、`exception_code`、
`error`、`fault`），并新增：

| 字段 | 说明 |
|---|---|
| `table`、`address`、`count` | 请求的数据范围（`coil` / `discrete` / `input` / `holding`）。rx 记录在写请求时给出写范围（FC17 取写部分），tx 记录在读请求时给出读范围。没有数据范围的请求为 `null` |
| `hits` | 该范围内的点位，按事件发生时解码；`[]` = 范围内没有点位，`null` = 无法解码（无数据范围、异常响应、未知 unit、广播、错误） |
| `hits_more` | 仅当命中超过 32 个点位时出现：未放入 `hits` 的数量 |

`hits` 的每一项：`point`、`device`、`table`、`address`、`registers`、`coverage`（`full` / `partial`），
以及 `bit`（bit 点位）、`units`、`words`（请求 / 响应中落在该点位上的寄存器值或位）、
`value`（按 `scale`、`offset`、`scale_ref` 换算后的值，仅 `full` 时给出）、`label`（enum 标签）、
`first_word_index`（仅 `partial`：第一个被覆盖的寄存器在点位内的序号）。

- 读：rx 记录只列点位，tx 记录带响应中的值。
- 写：rx 记录带写入的值（FC16 掩码写只列点位）。
- 请求只覆盖多寄存器点位的一部分（例如 `float32` 的一个字）时标为 `partial`，不解码数值。部分写入会被设备以异常 02 拒绝。

`GET /api/trace?point=p_ac` 只返回命中点位名包含该文本（不区分大小写）的记录。
WebSocket 推送流量记录每秒最多一次、每条消息最多 100 条；突发流量中较早的记录不进入实时推送（`"dropped": n`），
但仍保留在 `/api/trace` 中。

## Excel 与用户模板

| 方法 | 路径 | 说明 |
|---|---|---|
| `GET` | `/api/config/xlsx` | 以 `.xlsx` 获取运行中的配置 |
| `GET` | `/api/config/xlsx-template` | 空白工作簿 |
| `POST` | `/api/config/import` | 导入工作簿（multipart `file`）；出错时返回 `400` 与错误列表 |
| `GET` | `/api/config/csv` | 以 CSV 导出当前配置的点（UTF-8 带 BOM）。`/api/config/import` 也接受 `.csv` |
| `POST` | `/api/templates/reload` | 重新加载用户模板目录；返回 `loaded` 与按文件的 `errors` |
| `POST` | `/api/templates/from-device/{device}` | 将设备展开后的点另存为用户模板（`{"name", "overwrite"}`）；已存在时返回 `409` |

## 批量写入与场景

| Method | Path | 说明 |
|---|---|---|
| `POST` | `/api/write` | 一次写入多个点：`{"writes": [{"device", "point", "value"}, ...], "atomic": false}` |
| `GET` | `/api/snapshot` | 所有点的当前值（`?download=true`：作为 `.json` 附件下载） |
| `POST` | `/api/snapshot` | 恢复快照（`GET /api/snapshot` 返回的 JSON） |
| `GET` | `/api/scenarios` | 命名场景列表：`{"dir", "fingerprint", "scenarios": [{"name", "created", "points", "fingerprint", "matches"}]}` |
| `POST` | `/api/scenarios` | 把当前值保存为 `{"name"}`（`"overwrite": true` 覆盖；`"snapshot": {...}` 则保存上传的快照）；已存在时 `409` |
| `GET` | `/api/scenarios/{name}` | 已保存的快照（`?download=true`：下载为 `{name}.json`） |
| `POST` | `/api/scenarios/{name}/restore` | 恢复命名场景 |
| `DELETE` | `/api/scenarios/{name}` | 删除命名场景 |

**批量写入**对每个值做与单点写入相同的检查（min / max 与数据类型范围；不检查 `access`），并一次性写入所有通过的点
（日志里一条事件，UI 刷新一次）。不存在的点或值被拒绝的点不写入，列在 `skipped` 中
（`{"applied": [{"device", "point", "value"}], "skipped": [{"device", "point", "reason"}]}`）。
`"atomic": true` 时只要有一项会被跳过就一个都不写，返回 `400` 和 `{"detail": {"message", "errors": [...]}}`。
只会修改请求中列出的点；Web UI 只发送“已选中**且**当前显示”的点（被筛选隐藏或属于其他设备的已选点不会被写入）。

**快照 / 场景**是运行时状态，不写入配置文件：

```json
{"version": 1, "name": "full-load", "created": "2026-12-02T10:00:00+00:00", "fingerprint": "3f9c0a1b2c3d4e5f",
 "values": {"PCS-1": {"p_setpoint": 12.5, "mode": 2}}, "behaviors": {"PCS-1": {"soc": "random_walk"}}}
```

值与 `GET /api/state` 的表示一致（`enum` 为数值，NaN / 未实现为 `null`）。恢复按点写入（同一寄存器的 bit 互不影响，
先写 `sunspec_sf` 点），返回 `{"applied": N, "skipped": [{"device", "point", "reason"}], "warnings": [...]}`：

- 当前配置中不存在的点、或值被拒绝的点会被跳过并列出；
- `fingerprint` 是所有 `device/point` 名的哈希：不一致时警告快照来自其他配置（能对上的点照常恢复）；
- 由行为（behavior）驱动的点也会恢复，但会警告下一个 tick 将被行为覆盖（不会冻结；需要保持值请用 `freeze` 故障规则）。

命名场景保存为 `-c` 指定的配置文件所在目录下 `scenarios/` 中的 `<name>.json`（名称为 `A-Z a-z 0-9 . _ -` 的
1〜64 个字符）。使用内置 demo 配置时保存到 `~/.sme-modbus-sim/scenarios/`，绝不写入安装目录；Windows exe 默认的
`~/.sme-modbus-sim/config.yaml` 也使用该目录。Web UI 的 **文件 > 场景…** 可以选择场景一键恢复、保存当前值、
下载 / 上传 JSON。

## 故障注入

| 方法 | 路径 | 说明 |
|---|---|---|
| `GET` | `/api/faults` | 规则列表 `{"rules": [...]}`（含 `triggers`、`matches`、`active`） |
| `POST` | `/api/faults` | 创建规则（JSON），返回带 `id` 的规则 |
| `PUT` | `/api/faults/{id}` | 更新规则；省略的字段保持原值 |
| `DELETE` | `/api/faults/{id}` | 删除规则 |
| `POST` | `/api/faults/clear` | 删除全部规则 |
| `POST` | `/api/faults/preset` | 加载 YAML / JSON 预设（请求体），替换全部规则，`?replace=false` 为追加 |
| `GET` | `/api/faults/export` | 以 `faults.json` 返回规则 |

变更通过 `/ws` 推送 `{"type": "faults", "rules": [...]}`。参见 [故障注入](faults.md)。

## 设备管理

| 方法 | 路径 | 说明 |
|---|---|---|
| `POST` | `/api/devices` | 添加设备（JSON：`name`、`unit_id`，可选 `listeners`、`template`、`params`、`points` 等） |
| `POST` | `/api/devices/{name}/duplicate` | 复制设备；可选 JSON `{"name", "unit_id"}`，默认为 `{name}_copy` 和同一监听器上下一个空闲单元 ID |
| `DELETE` | `/api/devices/{name}` | 删除设备 |
| `GET` | `/api/devices/{name}/config` | 该设备的配置（YAML） |
| `PUT` | `/api/devices/{name}/config` | 用请求体中的 YAML 替换该设备（允许改名） |

所有更改都会先校验，再以与 `PUT /api/config` 相同的方式重载生效；运行中的配置就地更新
（只写显式设置的键，未修改部分的注释和排版保持不变），用 `POST /api/config/save` 写回文件。
错误：`404` 设备不存在，`409` 名称已被使用，`400` 校验错误（附原因；`PUT /api/devices/{name}/config` 与 `PUT /api/config` 一样按 `line N: path: message` 定位每条错误，并返回 `errors` 和带 `path` / `line` 的 `error_details`）。
参见 [设备管理](device-management.md)。

## 统计推送

只要有客户端连接，`/ws` 每 2 秒推送一次各监听器的计数：

![按监听器统计与寄存器趋势](../assets/screenshots/zh/stats.png)

```json
{"type": "stats", "t": 1764052800.0, "stats": {"tcp1": {"type": "tcp", "requests": {"3": 120}, "exceptions": {}, "clients": 1}}}
```

`stats` 的结构与 `GET /api/stats` 相同。

## Authentication

不设置令牌时行为不变。用 `--token TOKEN` 或环境变量 `SME_SIM_TOKEN`（参数优先）设置后，除 `GET /healthz`
外的所有路由和 `/ws` 都需要令牌：

- 脚本：`Authorization: Bearer TOKEN`（`curl -H "Authorization: Bearer $SME_SIM_TOKEN" http://HOST:8081/api/state`）
- 浏览器：先打开一次 `http://HOST:8081/?token=TOKEN`，服务器设置 HttpOnly Cookie（`sme_sim_token_<port>`）并
  重定向到不带令牌的 URL。没有 Cookie 的浏览器会看到一个简单的令牌输入页。
- 令牌错误或缺失：HTTP 401；WebSocket 以 1008 关闭（设置令牌时 `/ws` 还要求同源的 `Origin`）。

令牌只保护 Web UI / HTTP API 端口，不保护 Modbus 监听器。Docker：`-e SME_SIM_TOKEN=...`。

## 未保存的修改、撤销、导入错误

- `GET /api/state` 和 `/ws` 首帧带有 `dirty`（运行中的配置与文件不同）和 `has_file`；变化时 `/ws` 推送
  `{"type": "dirty", "dirty": bool}`。配置改动（设备增删改、Excel / CSV 导入、YAML 应用、扫描 / 回放应用）会变为
  dirty，点值和场景不会；`POST /api/config/save` 后清除。
- `DELETE /api/devices/{name}` 和成功的 `POST /api/config/import` 返回 `{"ok": true, ..., "undo": TOKEN}`。
  `POST /api/undo/{TOKEN}`（120 秒内、仅一次）把设备恢复到原列表位置，或恢复导入前的配置（含注释）；点值不恢复
  （`"runtime_restored": false`）。404 = 未知或已过期，409 = 导入后配置已被修改。
- 导入失败返回 400，带 `errors: [str]` 和 `error_details: [{sheet, row?, column?, message, path?}]`
  （CSV 错误的 sheet 为 `CSV`，`row` 为该记录起始的文件物理行号；引号内跨多行的单元格不会使后续行号错位）；警告带 `warning_details`。

## 行为编辑器

| Method | Path | 说明 |
|---|---|---|
| `GET` | `/api/behaviors` | 行为 type 及其参数（`{"types": [...], "editable": true}`） |
| `GET` | `/api/devices/{device}/behavior-targets` | 设备中可设置行为的点，以及每个点接受的行为 type（形状见下文） |
| `PUT` | `/api/devices/{device}/points/{point}/behavior` | 设置点的行为：`{"behavior": {...}}`、`{"behavior": null}`（移除）或 `{"yaml": "type: sine
..."}` |

spec 先按参数 schema 校验，再按点的 datatype 校验（数值型：全部 type；`bool` / `bit`：`pulse`、`expr`、`follow`；`string` / `enum` / `sunspec_sf`：拒绝）。点不接受的 type 返回 400 并列出允许的 type；`string` / `enum` / `sunspec_sf` 点返回 409，原因在 `detail`；未知设备或点返回 404。`GET /api/devices/{device}/behavior-targets` 返回可设置行为的点（`points`）以及逐点的 `targets`，每项为以下三种形状之一：纯点名字符串（`"p_setpoint"`）表示数值点，接受全部行为 type；`{point, behavior_kinds}` 表示 `bit` / `bool` 点，只接受所列 type；`{point, editable: false, reason}` 表示 `string` / `enum` / `sunspec_sf` 点，不能设置行为（`PUT .../behavior` 以该原因返回 409）。修改与设备编辑相同：写入运行中配置并重载（未保存标记亮起，写文件用 **文件 > 保存**）；模板设备上作为该设备的点覆盖保存（响应中 `"override": true`）。快照中每个点带 `behavior_spec`（完整 spec）和 `behavior_edit`（`"all"`、`"bit"` 或 `null`）。
