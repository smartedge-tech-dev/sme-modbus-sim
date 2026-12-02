# 配置

配置文件为 YAML，包含 `simulation`、`listeners` 和 `devices` 三个部分。演示配置是 `configs/demo-site.yaml`；
`sme-modbus-sim validate FILE` 可在不启动的情况下校验文件。

```yaml
simulation: {tick_seconds: 1, time_scale: 1, history_size: 600, running: true}

listeners:
  - {id: tcp1, type: tcp, host: 0.0.0.0, port: 5020, unit_id_mode: strict, unknown_unit: ignore}
  - {id: gw1, type: rtu_over_tcp, host: 0.0.0.0, port: 5021}

devices:
  - name: Meter-1
    unit_id: 3
    template: power_meter
    word_order: little
    points:
      - {name: serial_number, value: "MTR00001"}
```

## simulation

| 键 | 含义 |
|---|---|
| `tick_seconds` | 行为更新间隔（秒，大于 0.05 且不超过 60） |
| `time_scale` | 每个真实秒对应的模拟秒数 （大于 0 且不超过 3600）|
| `history_size` | 每个点为 UI 曲线保留的采样数 |
| `running` | 启动时是运行还是暂停 |
| `seed` | 随机行为与故障规则的整数种子（用于可复现运行，`--seed` 优先）。见[自动化与 CI](automation.md) |

## listeners

| 键 | 含义 |
|---|---|
| `id` | 供 `devices[].listeners` 引用的名称 |
| `type` | `tcp`（Modbus TCP，MBAP）、`udp`（UDP 数据报中的 Modbus TCP / MBAP 帧）、`tls`（Modbus/TCP Security：TLS 之上的 MBAP）、`rtu_over_tcp`（TCP 套接字上带 CRC-16 的 RTU 帧）`rtu`（串口，RTU）或 `ascii`（串口，Modbus ASCII） |
| `host`, `port` | `tcp` / `rtu_over_tcp`：绑定地址与 TCP 端口（默认 5020；1024 以下需要权限）。`udp`：绑定地址与 UDP 端口（1-65535，默认 5020）。`tls`：绑定地址与 TCP 端口（默认 8020；注册端口为 802）。`rtu` / `ascii`：`port` 为串口设备（`COM5`、`/dev/ttyUSB0`）、pyserial URL（`socket://host:port`、`rfc2217://...`）或 `pty`（见下文），`host` 被忽略 |
| `unit_id_mode` | `strict`：只响应已配置的站号。`any`：所有站号都路由到 `default_unit` |
| `unknown_unit` | `strict` 模式下：`ignore`（与真实总线一样不响应）或 `exception`（网关异常） |
| `default_unit` | `any` 模式以及 TCP / UDP / TLS 站号 0 / 255 使用的站号 |
| `baudrate`, `bytesize`, `parity`, `stopbits` | 仅 `rtu` / `ascii`。默认 19200（规格默认值）、8（`ascii` 为 7）、`E`、1。`rtu` 只能 8 位数据位，`ascii` 可为 7 或 8。`parity`：`E` / `O` / `N`；`N` 时默认 2 位停止位（Serial Line V1.02）。`N` + `stopbits: 1` 作为常见但不符合规格的设置也可接受 |
| `strict_timing` | 仅 `rtu`（默认 `false`）。`true`：帧内字符间隔超过 t1.5 即丢弃该帧，静默恰好 t3.5 即帧结束。`false`：不检查 t1.5，静默 max(t3.5, 20 ms) 视为帧结束（USB 转串口适配器会成批送出字节） |
| `char_timeout` | 仅 `ascii`（默认 1 s）。超过这么久没有新字符，就丢弃未完成的帧 |
| `link` | 仅 `port: pty`。指向 pty 对中被测设备那一端的符号链接路径（例如 `/tmp/ttyV0`） |

### Modbus UDP（`type: udp`）

```yaml
listeners:
  - {id: u1, type: udp, host: 0.0.0.0, port: 5020}
```

- 每个数据报恰好承载一个 Modbus TCP（MBAP）ADU；应答发往该数据报的源地址，transaction id 原样返回。模拟器不会重发。
- Modbus 规格没有定义 Modbus over UDP；ModbusSim 遵循通行做法（例如 `modpoll -m udp` 和 pymodbus 的 UDP 客户端）。
- 短于 8 字节、MBAP 长度字段与数据报长度不符、或 protocol id 不为 0 的数据报会被丢弃（trace 中显示为已丢弃及原因）；监听器继续服务。
- 单元路由（`unit_id_mode`、`unknown_unit`、`default_unit`、单元 ID 0 / 255）与 `tcp` 相同。串口专用的键与 `tcp` 一样会被拒绝。
- `udp` 与 `tcp` 监听器可以使用相同的 `host:port`；同一 `host:port` 上的两个 `udp` 监听器会被拒绝。
- UDP 没有连接：统计和 UI 中的客户端数是最近 60 s 内出现过的不同源地址数。

### Modbus/TCP Security（`type: tls`）

```yaml
listeners:
  - id: secure
    type: tls
    port: 8020
    certificate: pki/server.crt
    private_key: pki/server.key
    ca: pki/ca.crt
    roles:
      operator: all
      viewer: read
      tuner: [3, 6, 16]
```

- TLS 之上的 MBAP，遵循 "MB-TCP-Security v36 (2021-07-30)"。默认端口 8020（注册端口为 802；8020 无需权限，如同用 5020 代替 502）。
- 以下键仅对 `type: tls` 有效。相对路径相对于配置文件。

| 键 | 含义 |
|---|---|
| `certificate` | 服务器证书（PEM，可包含证书链）。必填 |
| `private_key` | 服务器证书的私钥（PEM） |
| `ca` | 用于验证客户端证书的 CA 证书（PEM） |
| `client_auth` | 默认 `true`：必须出示客户端证书（规格 R-07 / R-08），因此也必须配置 `ca`。`false`：客户端证书可选 |
| `crl` | 可选的 CRL（PEM），检查客户端证书本身（leaf）。需要 `ca` |
| `roles` | 角色 -> `all`、`read` 或功能码列表（1-127）的映射。需要 `ca` |

- 最低 TLS 1.2，允许 TLS 1.3。TLS 1.2 的密码套件限于 ECDHE 搭配 AES-GCM 或 ChaCha20（包含规格要求的 `TLS_ECDHE_RSA_WITH_AES_128_GCM_SHA256`）；不启用压缩。不检查主机名（规格没有定义检查）：监听器不把客户端证书与对端地址比对，scan / record 客户端也不把服务器证书与所连主机名比对。
- **角色。** 角色取自客户端证书中 OID 为 `1.3.6.1.4.1.50316.802.1` 的扩展（UTF8String）。该扩展必须是非 critical：OpenSSL 会拒绝带有未知 critical 扩展的证书，握手将失败（`CERTIFICATE_VERIFY_FAILED`）。
- **授权。** 没有 `roles` 就不做授权。配置了 `roles` 时，列出的角色获得相应权限；未列出的角色或不带角色的证书只能读（FC 01、02、03、04 和 2B/0E）。被拒绝的请求返回异常 01（Illegal Function，规格 R-31），并在 trace 中记为 rx 事件，错误为 `not authorized (role 'x')` 或 `not authorized (no role)`；连接保持打开。授权只按功能码判断（规格的授权输入是角色与功能码），不按地址范围；并且在故障注入之前检查。
- 握手失败会在 trace 中记为 rx 事件 "TLS handshake failed"（附原因），然后关闭连接。故障注入与 `tcp` 相同。
- 只读客户端：`sme-modbus-sim scan` / `record`，参数 `--transport tls --host H [--port 802] [--ca ca.crt] [--cert client.crt --key client.key]`。默认端口 802；不带 `--ca` 则不验证服务器证书。Web UI 与 API 的目标键为 `ca`、`certificate`、`private_key`（这三个输入框仅在类型为 `tls` 时显示）。

用 `openssl` 生成测试 PKI（测试 CA、服务器证书，以及带角色 `operator` 的客户端证书）：

```bash
# For testing only. Needs openssl; on Windows run it in Git Bash (add: export MSYS_NO_PATHCONV=1).
mkdir pki && cd pki
cat > ext.cnf <<'EOF'
[server]
basicConstraints = CA:FALSE
subjectAltName = DNS:localhost,IP:127.0.0.1
extendedKeyUsage = serverAuth
[client]
basicConstraints = CA:FALSE
extendedKeyUsage = clientAuth
1.3.6.1.4.1.50316.802.1 = ASN1:UTF8String:operator
EOF
# test CA
openssl req -x509 -newkey rsa:2048 -nodes -keyout ca.key -out ca.crt -days 365 -subj "/CN=Test CA" \
  -addext "basicConstraints=critical,CA:TRUE" -addext "keyUsage=critical,keyCertSign,cRLSign"
# server certificate
openssl req -newkey rsa:2048 -nodes -keyout server.key -out server.csr -subj "/CN=localhost"
openssl x509 -req -in server.csr -CA ca.crt -CAkey ca.key -CAcreateserial -out server.crt -days 365 \
  -extfile ext.cnf -extensions server
# client certificate carrying the role "operator"
openssl req -newkey rsa:2048 -nodes -keyout client.key -out client.csr -subj "/CN=operator1"
openssl x509 -req -in client.csr -CA ca.crt -CAkey ca.key -CAcreateserial -out client.crt -days 365 \
  -extfile ext.cnf -extensions client
```

### 串口 RTU（`type: rtu`）

```yaml
listeners:
  - {id: com1, type: rtu, port: COM5, baudrate: 19200, parity: E}
```

- 帧结束 = t3.5 静默（3.5 个 11 位字符时间；19200 baud 以上固定 1.75 ms）；长度可推定的请求无需等待静默即应答。
- 站号 1-247 按配置应答；0 为广播（写类功能码在该监听器的所有设备上执行，不应答）；248-255 忽略。
- 串口上 `unknown_unit: exception` 无效（未知站号一律不应答）。
- 串口无法打开时，该监听器在 `/api/state` 中为 `status: error`，其他监听器照常运行；重新加载配置时会重试。

### 串口 ASCII（`type: ascii`）

```yaml
listeners:
  - {id: com2, type: ascii, port: COM6}   # 19200 baud, 7E1
```

- 帧 = `:`，地址、PDU 和 LRC 的十六进制字符，再加 CR LF（Serial Line V1.02 第 2.5.2 节）。接受小写十六进制，应答用大写。
- `:` 之前的字符忽略；收到新的 `:`，或字符间隔超过 `char_timeout`，都会丢弃未完成的帧。LRC 不符、十六进制字符数为奇数、超过 513 个字符的帧不应答。
- `port: pty` 同样适用于 ASCII。寻址、广播、故障注入与 RTU 相同；`corrupt_crc` 改为把 LRC 取反。

### 伪终端对（`port: pty`）

在 Linux、macOS 和 WSL2 上，ModbusSim 可以自己创建虚拟串口对，不需要驱动，也不需要 root：

```yaml
listeners:
  - {id: vcom, type: rtu, port: pty, link: /tmp/ttyV0}
```

- 串口对的一端由 ModbusSim 持有；被测设备把 `link`（或日志、UI、`/api/state` 中 `device` 显示的 `/dev/pts/N`）当作串口打开。
- `link` 在启动时创建，退出时删除。路径已存在时，该监听器为 `status: error`，不动已有的文件。请放在有写权限的目录（`/dev` 需要 root）。
- 被测设备可以随时关闭并重新打开串口。
- 局限：pty 不传 RTS / CTS / DTR，波特率和校验位设置无效，也不按波特率送出字节，因此测不了 t1.5 / t3.5，请保持 `strict_timing: false`。
- 被测设备必须以 8N1 打开 pty：在 Linux 上（WSL2 5.15 内核实测），给 pty 设偶/奇校验或 7 位数据位会报 `EINVAL`。线路上的字节不受影响，所以 ASCII 或 8E1 的主站把串口参数改成 8N1 即可。
- Windows 上不可用：配置校验会报错，并提示可选方案：虚拟 COM 口对（例如 SerialLoom）、两个 USB-RS485 适配器互接，或 `rtu_over_tcp`；见 [Windows 串口联调](windows-serial.md)。

### 功能码

01、02、03、04、05、06、0F、10、16（Mask Write Register）、17（Read/Write Multiple registers，先写后读）以及 2B / 0E（Read Device Identification：读取码 01 basic、02 regular、03 extended 流式读取，04 单个对象；过长的应答用 More Follows 分段）。串口监听器另外支持 07、08、0B、0C、11（见下文）。经 16 / 17 的写入与 06 / 10 适用相同检查（只读点、多寄存器值部分写入、min / max）。其他功能码返回异常 01。

### 串口诊断（FC 07 / 08 / 0B / 0C / 11）

串口监听器（`rtu`、`ascii`）还支持规格中标为「Serial Line only」的功能码；TCP、UDP 和 RTU over TCP 对它们返回异常 01。

| FC | 应答 |
|---|---|
| 07 Read Exception Status | `00` |
| 08 Diagnostics | 子功能 00 回显（data 长度不限）、01 重启通信（data `0000` 保留事件日志，`FF00` 清空）、02 诊断寄存器（恒为 0）、03 更改 ASCII 输入分隔符、04 进入 Listen Only Mode（不应答）、0A 清零计数器、0B-12 各计数器、14 清零溢出计数器 |
| 0B Get Comm Event Counter | status `0000`（从不 busy）和事件计数 |
| 0C Get Comm Event Log | status、事件计数、总线消息数，以及最多 64 个事件字节（最新的在前） |
| 11 Report Server ID | 以设备的 `identification.product_code` 作为 Server ID，run indicator `FF`，无附加数据 |

计数器为 16 位，溢出后回绕，监听器启动时从 0 开始。

- 按监听器（即这条线路）：总线消息数（08/0B，所有正确的帧，不论地址）、总线通信错误数（08/0C，CRC 或 LRC 错误、帧过短、非法字符、超时）、字符溢出数（08/12，恒为 0：模拟器不会丢字符）。
- 按监听器上的每台设备：异常数（08/0D，也包括广播中检出的错误，广播从不应答）、从站消息数（08/0E，发给本站的和广播的请求）、无应答数（08/0F，广播，以及因 Listen Only Mode 或 `no_response` / `disconnect` 故障而未应答的请求）、NAK 数（08/10，异常 07）、Busy 数（08/11，异常 06，例如 `busy` 故障），以及 FC 0B 的事件计数和 FC 0C 的事件日志。

规格未写明或互相矛盾之处，ModbusSim 的处理如下：

- 子功能 05-09 返回异常 03；13 以及 15 及以上返回异常 01。
- 01 和 0A 同时清零该监听器的总线计数器；0A 不清事件日志。
- Listen Only Mode：请求照常计数、记入日志，但不执行、不应答；只执行 08/01，且仍不应答。进入该模式时记录的事件字节为 `04`。广播写入会跳过处于 Listen Only Mode 的设备。
- 广播只执行写功能码；广播中的其他功能码（包括诊断功能码）不执行，计为异常。
- 事件计数统计每个无异常完成的请求，包括广播，但不含 FC 0B 和 0C 本身。
- 03 只改变监听器在 ASCII 请求末尾期待的分隔符（每个监听器一个设置，其下设备共用）；应答仍以 CR LF 结尾。01 恢复为 LF。在 RTU 监听器上，03 照常回显但不起作用。
- 故障注入：`exception` 或 `busy` 故障按真实异常计数；`no_response` 计为未应答。

## devices

| 键 | 含义 |
|---|---|
| `name`, `description` | 设备名（唯一）和说明 |
| `unit_id` | 1-247 |
| `listeners` | 设备挂接的监听器 ID（默认：全部） |
| `template`, `params` | 由模板生成点表，见[行为与模板](behaviors-templates.md) |
| `byte_order`, `word_order` | 设备默认值：`big` 或 `little` |
| `undefined_address` | 读取未定义地址时：`exception`（非法数据地址，默认）或 `zero` |
| `identification` | `vendor_name`、`product_code`、`revision`、`vendor_url`、`product_name`、`model_name`, `user_application_name` （由 FC 2B / 0E 应答；默认 `SmartEdge`、`SME-MODBUS-SIM`、程序版本） |
| `points` | 本设备的点；与模板点同名的条目会覆盖模板定义 |
| `removed` | 用户删除的模板点 |

## points

| 键 | 含义 |
|---|---|
| `name`, `description`, `units` | 名称、说明、单位 |
| `table` | `coil`、`discrete`、`input` 或 `holding` |
| `address` | 从 0 开始的协议地址；省略时自动分配 |
| `datatype` | `bool`、`bit`、`uint16`、`int16`、`uint32`、`int32`、`float32`、`uint64`、`int64`、`float64`、`string`、`enum`、`sunspec_sf`（SunSpec 比例因子，int16） |
| `count` | `string` 占用的寄存器数（每个寄存器 2 个字符） |
| `bit` | `datatype: bit` 的位号 0-15（holding / input 寄存器中的一位） |
| `byte_order`, `word_order` | 覆盖设备默认值 |
| `scale`, `offset` | 寄存器值 = (工程值 − offset) / scale |
| `scale_ref` | `sunspec_sf` 点的名称；工程值 = 原始值 x 10^sf（[SunSpec](behaviors-templates.md#sunspec)） |
| `nullable` | `true` 时，该类型的“未实现”值（如 int16 的 0x8000、float32 的 NaN）显示为 `null` |
| `access` | `r` 或 `rw`；写入 `r` 点会返回异常 02 |
| `value` | 初始值 |
| `min`, `max` | 数值上下限 |
| `labels` | `enum` 映射（原始值到标签）；`"ON"` 之类的标签请加引号 |
| `behavior` | 见[行为与模板](behaviors-templates.md) |

### 字节序与字序

对于跨多个寄存器的值，`word_order` 决定先发送哪个寄存器，`byte_order` 决定寄存器内的字节顺序。
float32 的 1.0（0x3F800000）发送如下：

| byte / word order | 寄存器 | 名称 |
|---|---|---|
| big / big | `3F80 0000` | ABCD（Modbus 标准） |
| big / little | `0000 3F80` | CDAB（电能表常见） |
| little / big | `803F 0000` | BADC |
| little / little | `0000 803F` | DCBA |

## 错误信息

`validate` 和 `run` 每条错误输出一行：`文件:行号: 路径: 消息`。常见错误（未加引号的 `ON` / `OFF`、把 `datatype:`
写成 `type:`、键名拼错、地址重叠或越界、`unit_id` / 设备名 / listener 端口重复）会附带简短的 `(hint: ...)`。
路径中的列表元素用其 `name` / `id` 表示（`devices[PCS-1].points[p_setpoint].datatype`）；行号尽力而为，
无法确定时（例如仅来自模板的点）省略。错误一次报全：即使有字段错误，文件中其它位置的未知 `template:`、
地址重叠、名称 / `unit_id` 重复、引用不存在的 listener 也会同时报出（这些检查在能通过校验的部分上进行）。

错误按行号排序，`run` 的首行与 `validate` 相同，为 `PATH: invalid, N error(s)`。监听器冲突（相同 host:port、串口或 pty 链路）按每对冲突各报一条（`listener 't2' and 't1' share the same host:port ...`）。初始值 `value` 超出 `min` / `max`，或换算后的 raw 值超出 datatype 范围，也会报错。

```text
site.yaml: invalid, 2 error(s)
site.yaml:12: devices[PCS-1].points[st].type: Extra inputs are not permitted (hint: a point's data type is 'datatype:' ('type:' is for listeners and behaviors))
site.yaml:14: devices[PCS-2]: listener 'tcp1': unit_id 1 used by both 'PCS-1' and 'PCS-2' (hint: devices on the same listener need different unit_id values (1..247))
```

在 Web UI 保存配置（`PUT /api/config`）时返回同样的行（以 `line N:` 代替文件名）；响应中的 `detail` / `error`
仍是字符串，另外新增 `errors`（每条一个字符串）和 `error_details`（`{sheet: "config", message, path, line}`）。

## 从 Web UI 保存

**文件 > 保存**（`POST /api/config/save`）把运行中的配置写回文件，但不会重新排版：未修改部分的注释、键顺序、
引号以及 flow / block 风格都保持原样，只改写被编辑的值。省略的键不会被补写成默认值（模板点的覆盖也保持你写的样子）。
新增的设备 / 点只写设置过的字段，并沿用文件的缩进。用 `PUT /api/config` 发送的文本按原样保存。

## 耦合站点示例

`configs/demo-coupled-site.yaml` 只用通用模板和表达式，把 5 台设备耦合在同一个 TCP 监听器（端口 5020）上，
方便 EMS 对其做闭环测试：

| 设备（unit） | 点位 | 行为 |
|---|---|---|
| PV-1（1，`custom`） | `p_ac` | `40 * max(0, sin(pi * (hour - 6) / 12)) * cloud_factor`（06:00–18:00 发电；`cloud_factor` 为 0.7–1.0 的随机游走） |
| Load-1（2，`custom`） | `active_power` | `max(0, 20 + 15 * exp(-((hour - 8) ** 2) / 4) + 25 * exp(-((hour - 19) ** 2) / 6) + noise(0.5))` |
| PCS-1（3，`battery_pcs`） | `p_actual` | `run_command` 为开时以 10 kW/s 斜坡逼近 `p_setpoint`（受 BMS SOC 限制） |
| BMS-1（4，`bms`） | `soc` | 速率为 `-p_actual / capacity_kwh * 100 / 3600`（%/秒）的 counter，钳位在 0–100 |
| Meter-1（5，`power_meter`） | `active_power` | `pv('Load-1', 'active_power') - pv('PV-1', 'p_ac') - pv('PCS-1', 'p_actual')` |

符号：PCS 功率 + 放电 / - 充电；电表功率 + 购电 / - 上网，购电 / 上网电能计数器对其积分。
行为按文件顺序逐台设备执行，因此放在最后的电表使用的是同一 tick 的值。
试一试：向 unit 3 写 holding 0 = 200（20.0 kW）和 coil 0 = 1，电表购电功率会下降 20 kW，BMS-1 的 `soc` 随之下降。
