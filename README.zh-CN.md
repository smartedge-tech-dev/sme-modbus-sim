<p align="center"><img src="https://raw.githubusercontent.com/smartedge-tech-dev/sme-modbus-sim/main/docs/assets/logo.svg" width="112" alt="SME ModbusSim logo"></p>

<h1 align="center">SME ModbusSim</h1>

<p align="center"><strong>一台电脑，模拟 Modbus 设备。</strong><br>PCS、BMS、电表、传感器可走 TCP、UDP、TLS 与串口，附带实时 Web UI。</p>

<p align="center"><a href="https://smartedge-tech.com/zh/open-source/#modbus-sim"><b>官网</b></a> · <a href="https://smartedge-tech-dev.github.io/sme-modbus-sim/zh/"><b>文档</b></a> · <a href="https://github.com/smartedge-tech-dev/sme-modbus-sim/releases/latest"><b>下载</b></a></p>

<p align="center"><a href="https://github.com/smartedge-tech-dev/sme-modbus-sim/actions/workflows/ci.yml"><img src="https://github.com/smartedge-tech-dev/sme-modbus-sim/actions/workflows/ci.yml/badge.svg" alt="CI"></a> <a href="https://github.com/smartedge-tech-dev/sme-modbus-sim/releases/latest"><img src="https://img.shields.io/github/v/release/smartedge-tech-dev/sme-modbus-sim" alt="release"></a> <a href="https://github.com/smartedge-tech-dev/sme-modbus-sim/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-MIT-5b5bd6" alt="license MIT"></a> <img src="https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20Docker-0a7bbb" alt="platform"> <img src="https://img.shields.io/badge/python-3.11%2B-3776ab" alt="python 3.11+"></p>

<p align="center"><a href="README.md">English</a> | <a href="README.ja.md">日本語</a> | <strong>简体中文</strong></p>

<p align="center"><img src="https://raw.githubusercontent.com/smartedge-tech-dev/sme-modbus-sim/main/docs/assets/screenshots/zh/live.gif" alt="寄存器实时值、趋势与 Modbus 通信日志" width="100%"></p>

一个免费开源（MIT）、带实时 Web UI 的 Modbus TCP / RTU 从站（Slave / Server）模拟器（仿真软件），支持 Windows、Linux 和 Docker。可以模拟储能 PCS、BMS、电能表、环境传感器，或任何用 YAML 描述的寄存器表，并在浏览器中观察数值变化，同时由真实的 Modbus 主站（你的 EMS、网关、modpoll、pymodbus……）读写这些设备。

基于为本项目编写的 asyncio 协议核心、FastAPI 和 pyserial 构建，无需前端构建步骤。

SME ModbusSim 免费且采用 MIT 许可，由 [smart-edge（智届科技）](https://smartedge-tech.com) 开发，也可承接定制开发，详见[商务支持与定制开发](#商务支持与定制开发)。

## 功能特性

- **六种传输方式** — Modbus TCP、Modbus UDP、Modbus/TCP Security（TLS，支持客户端证书和 role）、RTU over TCP、串口 RTU、串口 ASCII，可同时使用（[监听器](https://smartedge-tech-dev.github.io/sme-modbus-sim/zh/configuration/#listeners)）。
- **一个端口承载多台设备** — 一个监听器服务多个站号（unit ID），一台设备也可挂在多个监听器上。
- **自研协议核心** — 功能码 01–06、0F、10、16、17、2B/0E 及标准异常响应，另有串口诊断功能码 07 / 08 / 0B / 0C / 11。
- **数据类型齐全** — `bool` / `bit`、16 / 32 / 64 位整数、`float32` / `float64`、`string`、`enum`，可配置字节序 / 字序、比例系数和偏移（[点位](https://smartedge-tech-dev.github.io/sme-modbus-sim/zh/configuration/#points)）。
- **行为逼真** — PCS 按斜率追随设定值，BMS 积分 SOC，电能表反映站内功率平衡；正弦、随机游走、表达式、计数器、脉冲、CSV 回放（[行为](https://smartedge-tech-dev.github.io/sme-modbus-sim/zh/behaviors-templates/)）。
- **模板** — 储能 PCS、BMS、电能表、传感器，SunSpec 光伏逆变器 / 电能表 / DER / 电池，用户本地模板，以及“将设备另存为模板”。
- **故障注入** — 延迟、无响应、异常、错误 CRC、断连等，可通过 UI、REST 或预设注入（[故障注入](https://smartedge-tech-dev.github.io/sme-modbus-sim/zh/faults/)）。
- **扫描与录制真实设备** — 只读扫描推测数据类型并生成模板，录制把设备数据存为回放 CSV（[扫描](https://smartedge-tech-dev.github.io/sme-modbus-sim/zh/quick-start/)）。
- **实时 Web UI** — 通过 WebSocket 实时显示数值，支持写值、趋势、通信日志和统计；设备可在 UI、YAML 或 [Excel](https://smartedge-tech-dev.github.io/sme-modbus-sim/zh/excel/) 中编辑；提供 REST / WebSocket [API](https://smartedge-tech-dev.github.io/sme-modbus-sim/zh/http-api/)；界面支持英文、日文、简体中文。
- **放心编辑** — 带未保存标记的文件菜单、删除设备与导入可撤销、按点编辑行为、保存全部点值的命名场景与 JSON 快照、对选中点批量写入、Excel / CSV 点表（[HTTP API](https://smartedge-tech-dev.github.io/sme-modbus-sim/zh/http-api/)）。
- **便于自动化** — `--seed` 可复现运行、`/healthz` 与 `/readyz` 探针、可选访问令牌、`validate` 输出 `file:line` 格式错误、Docker `HEALTHCHECK` 以及 pytest fixture（[自动化与 CI](https://smartedge-tech-dev.github.io/sme-modbus-sim/zh/automation/)）。
- **随处运行** — Windows exe、多架构 Docker（amd64 / arm64 / arm/v7）及离线包，或 `pip install`。

> 与 SunSpec Alliance 无任何关联，未获其认可或认证。`sunspec_pv_inverter`（模型 1、103、120-123、160）、`sunspec_meter`（模型 1、203）、`sunspec_der`（模型 1、701-705）与 `sunspec_battery`（模型 1、802、803）模板由公开的 SunSpec 模型定义（Apache-2.0）生成，实现 SunSpec Modbus 模型。不内置任何厂商的寄存器表；自有厂商表可通过 Excel 或用户本地模板私下导入。

## 截图

<table>
  <tr>
    <td width="50%"><a href="https://raw.githubusercontent.com/smartedge-tech-dev/sme-modbus-sim/main/docs/assets/screenshots/zh/overview.png"><img src="https://raw.githubusercontent.com/smartedge-tech-dev/sme-modbus-sim/main/docs/assets/screenshots/zh/overview.png" alt="设备列表、寄存器实时值、SOC 趋势，以及注入了异常的 Modbus 通信日志"></a><br><sub>设备列表、寄存器实时值、SOC 趋势，以及注入了异常的 Modbus 通信日志</sub></td>
    <td width="50%"><a href="https://raw.githubusercontent.com/smartedge-tech-dev/sme-modbus-sim/main/docs/assets/screenshots/zh/faults.png"><img src="https://raw.githubusercontent.com/smartedge-tech-dev/sme-modbus-sim/main/docs/assets/screenshots/zh/faults.png" alt="故障注入：生效中的规则与新建规则表单"></a><br><sub>故障注入：生效中的规则与新建规则表单</sub></td>
  </tr>
  <tr>
    <td width="50%"><a href="https://raw.githubusercontent.com/smartedge-tech-dev/sme-modbus-sim/main/docs/assets/screenshots/zh/stats.png"><img src="https://raw.githubusercontent.com/smartedge-tech-dev/sme-modbus-sim/main/docs/assets/screenshots/zh/stats.png" alt="按监听器统计与寄存器趋势"></a><br><sub>按监听器统计与寄存器趋势</sub></td>
    <td width="50%"><a href="https://raw.githubusercontent.com/smartedge-tech-dev/sme-modbus-sim/main/docs/assets/screenshots/zh/add-device.png"><img src="https://raw.githubusercontent.com/smartedge-tech-dev/sme-modbus-sim/main/docs/assets/screenshots/zh/add-device.png" alt="添加设备：内置模板"></a><br><sub>添加设备：内置模板</sub></td>
  </tr>
  <tr>
    <td width="50%"><a href="https://raw.githubusercontent.com/smartedge-tech-dev/sme-modbus-sim/main/docs/assets/screenshots/zh/scan.png"><img src="https://raw.githubusercontent.com/smartedge-tech-dev/sme-modbus-sim/main/docs/assets/screenshots/zh/scan.png" alt="扫描真实设备（只读）"></a><br><sub>扫描真实设备（只读）</sub></td>
  </tr>
</table>

## 快速开始

### Windows exe

从 [Releases](https://github.com/smartedge-tech-dev/sme-modbus-sim/releases/latest) 下载 `sme-modbus-sim-v<version>-windows.exe` 并运行，浏览器会打开 http://127.0.0.1:8081/ 。
不带 `-c` 启动时，exe 使用 `%USERPROFILE%\.sme-modbus-sim\config.yaml`（首次运行时由内置演示配置复制生成），
因此用 **文件 > 保存** 保存的修改在重启后仍然保留。

### Docker

```bash
docker run --rm -p 8081:8081 -p 5020:5020 -p 5021:5021 ghcr.io/smartedge-tech-dev/sme-modbus-sim
```

镜像提供 `linux/amd64`、`linux/arm64` 和 `linux/arm/v7`。每个发布版本都附带离线镜像包（`docker load -i`）。使用本地时间请加 `-e TZ=Asia/Tokyo`（默认 UTC）。使用自己的配置：`-v ./my.yaml:/app/configs/my.yaml ... -c configs/my.yaml`。
命名场景（**文件 > 场景…**）保存在配置文件所在目录的 `scenarios/` 下，因此请挂载一个可写目录，让场景随配置一起持久化：
`-v ./site:/app/site ... -c site/my.yaml` 会保存到 `./site/scenarios/`。使用内置 demo 配置时保存在容器内的
`~/.sme-modbus-sim/scenarios/`，`--rm` 后会丢失。

不带 `-c` 启动时（pip、源码、Docker、Windows exe 一致）使用 `~/.sme-modbus-sim/config.yaml`，首次运行时由内置演示配置
复制生成；**文件 > 保存**、用户模板和命名场景都保存在该目录，不会写入安装的包。镜像内该目录为
`/home/sim/.sme-modbus-sim`，可用 `-v sme-modbus-sim:/home/sim/.sme-modbus-sim` 持久化。Web UI / HTTP API 的可选访问令牌：
`-e SME_SIM_TOKEN=...`（浏览器先打开一次 `http://HOST:8081/?token=...`；脚本带 `Authorization: Bearer ...`；
见 [HTTP API](https://smartedge-tech-dev.github.io/sme-modbus-sim/zh/http-api/#authentication)）。镜像带有
`GET /healthz`（端口 8081）的 `HEALTHCHECK`。

### 串口 RTU 与 RTU over TCP

串口 RTU 默认 19200 波特率、8E1（`type: rtu`，`port: COM5` 或 `/dev/ttyUSB0`）。RTU over TCP 在 TCP 端口上提供 RTU 帧，适用于串口网关和 RTU over TCP 模式的主站。串口 ASCII（`type: ascii`）默认 19200 波特率、7E1，1 s 内没有新字符就丢弃未完成的帧（`char_timeout`）。

```yaml
listeners:
  - {id: com1, type: rtu, port: COM5, baudrate: 19200, parity: E}   # serial RTU, 8E1
  - {id: gw1, type: rtu_over_tcp, host: 0.0.0.0, port: 5021}        # RTU over TCP
```

Docker 中用 `--device` 把串口适配器传入容器（Linux 主机；容器以非 root 用户运行，需加入设备所属组）：

```bash
docker run --rm --device /dev/ttyUSB0 --group-add dialout -p 8081:8081 \
  -v ./serial.yaml:/app/configs/serial.yaml ghcr.io/smartedge-tech-dev/sme-modbus-sim \
  python -m sme_modbus_sim run -c configs/serial.yaml --host 0.0.0.0 --no-browser
```

主站示例：`modpoll -m rtu -b 19200 -d 8 -p even -a 1 -0 -r 0 -c 4 -t 4 COM6`（串口线另一端），RTU over TCP 用 `modpoll -m enc -p 5021 -a 4 -0 -r 0 -c 2 -t 3 127.0.0.1`。

在一台 Windows 电脑上联调：Windows 没有自带的虚拟 COM 口对。可以用 [SerialLoom](https://github.com/RahulP5/SerialLoom)（免费，MIT）创建一对，或把两个 USB-RS485 转换器互接，或用 `rtu_over_tcp` 监听器走 TCP 测 RTU 帧；方案比较、步骤和坑见 [Windows 串口联调](https://smartedge-tech-dev.github.io/sme-modbus-sim/zh/windows-serial/)。在 Linux、macOS 和 WSL2 上，`port: pty` 会由 ModbusSim 自己创建口对。

### 源码 / pip

正式版本发布在 [PyPI](https://pypi.org/project/sme-modbus-sim/)。可用 [pipx](https://pipx.pypa.io/)（独立的隔离环境）安装命令，或在虚拟环境中用 `pip` 安装：

```bash
pipx install sme-modbus-sim      # or, inside a venv: pip install sme-modbus-sim
sme-modbus-sim                   # = sme-modbus-sim run
```

首次运行会从内置演示配置创建 `~/.sme-modbus-sim/config.yaml`；用 `pipx upgrade sme-modbus-sim`（或 `pip install -U sme-modbus-sim`）升级。

从源码检出运行：

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt        # Windows: .venv\Scripts\pip
.venv/bin/python -m sme_modbus_sim run -c configs/demo-site.yaml
```

打开 http://127.0.0.1:8081/ 。需要 Python 3.11 或更高版本。

| 命令 / 选项 | 含义 |
|---|---|
| `sme-modbus-sim [run]` | 启动模拟器（`run` 可省略） |
| `-c, --config FILE` | YAML 配置文件（默认 `~/.sme-modbus-sim/config.yaml`，首次运行时由内置演示 `configs/demo-site.yaml` 复制生成） |
| `--host 0.0.0.0` | Web UI 绑定地址（默认仅本机） |
| `--http-port 8081` | Web UI 端口 |
| `--no-browser` | 不自动打开浏览器 |
| `--browser` | 打开浏览器（默认） |
| `--templates-dir DIR` | 用户模板目录（默认 `$SME_MODBUS_SIM_TEMPLATES` 或 `~/.sme-modbus-sim/templates`）；指定的路径不是目录时输出警告，不加载用户模板 |
| `--token TOKEN` | Web UI / HTTP API 需要此令牌（默认 `$SME_SIM_TOKEN`；未设置则关闭） |
| `--seed N` | 固定随机行为与故障规则的种子，使运行可复现（优先于 `simulation.seed`） |
| `-v, --verbose` / `--version` | 调试日志 / 显示版本 |
| `validate [-c] CONFIG` | 校验配置文件（含行为表达式）后退出（0 = 有效，2 = 错误） |
| `templates` | 列出设备模板 |
| `scan ...` | 以只读方式扫描实机并生成用户模板（见[扫描与录制实机](https://smartedge-tech-dev.github.io/sme-modbus-sim/zh/quick-start/)） |
| `record ...` | 以只读方式轮询实机并录制为回放 CSV |
| `init [PATH] [--preset minimal\|serial\|demo] [--force]` | 生成带注释的起步配置文件（默认 `./sme-modbus-sim.yaml`；已有文件只在 `--force` 时覆盖） |

各子命令的选项可用 `sme-modbus-sim SUBCOMMAND --help` 查看。

启动时会打印 Modbus 监听器一览（地址或串口设备、站号 = 设备），并为每个监听器给出一条可直接复制运行的 `modpoll`
命令（`0.0.0.0` 显示为 `127.0.0.1`）。监听器端口或 Web UI 端口已被占用时，只输出一行 `error:`，指明端口和改法
（配置里的 `listeners[].port`，或 `--http-port`），退出码 2。`--host` / `--http-port` 只针对 Web UI，Modbus 端口在
配置文件的 `listeners:` 中设置。

```bash
sme-modbus-sim init my-site.yaml          # 预设：minimal（默认）、serial、demo
sme-modbus-sim validate my-site.yaml
sme-modbus-sim -c my-site.yaml
```

演示配置包含 4 台设备：Modbus TCP 端口 **5020** 上的储能 PCS（站号 1）、BMS（站号 2）、并网点电能表（站号 3），以及仅能通过 RTU over TCP 监听器（端口 **5021**）访问的机房传感器（站号 4）。

## 使用 Modbus 主站测试

```bash
# modpoll（地址默认从 1 开始；加 -0 使用协议地址）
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

## smart-edge 模拟器系列

SME ModbusSim 是 smart-edge 免费、MIT 许可的协议模拟器系列之一。各模拟器共用同一套 Web UI 和操作方式，学会一个即可上手其他几个。

| 模拟器 | 模拟对象 | 文档 |
|---|---|---|
| [SME BACnetSim](https://github.com/smartedge-tech-dev/sme-bacnet-sim) | BACnet/IP 设备模拟器 | [文档](https://smartedge-tech-dev.github.io/sme-bacnet-sim/zh/) |
| **SME ModbusSim**（本项目） | Modbus TCP / RTU / UDP / TLS 从站（Slave）模拟器 | [文档](https://smartedge-tech-dev.github.io/sme-modbus-sim/zh/) |
| [SME OCPPSim](https://github.com/smartedge-tech-dev/sme-ocpp-sim) | OCPP 1.6J / 2.0.1 充电桩模拟器 | [文档](https://smartedge-tech-dev.github.io/sme-ocpp-sim/zh/) |

smart-edge 全部开源工具：<https://smartedge-tech.com/zh/open-source/>

## 商务支持与定制开发

SME ModbusSim 由 **smart-edge** —— 南京智届科技有限公司（智届科技）开发。公司成立于 2023 年，面向光伏、储能、EV 等分布式能源，开发从设备控制到云端和电力市场的端到端软件。产品包括 AERIS RA 平台（リソースアグリゲーター向け）和面向日本电力市场的 AC 系统（アグリゲーションコーディネーター）。团队可使用日语开展项目，覆盖需求定义、设计、实现、运维全过程。

服务内容：

- 能源管理系统（EMS），云端与现场
- 面向电力市场的 RA / AC 系统（JEPX、EPRX、OCCTO）
- 边缘 IoT 与设备控制软件
- 设备集成：Modbus、MQTT、BACnet、ECHONET Lite、OpenADR 2.0b
- 能源预测与数据分析
- 云基础设施的设计、搭建与运维

需要为 SME ModbusSim 增加功能，或需要对接你的设备或 EMS？欢迎联系：

- 网站：<https://smartedge-tech.com>
- 联系页面：<https://smartedge-tech.com/contact/>
- 邮箱：[business@smartedge-tech.com](mailto:business@smartedge-tech.com)

## 许可证

[MIT](https://github.com/smartedge-tech-dev/sme-modbus-sim/blob/main/LICENSE)，Copyright (c) 2026 smartedge-tech.com。

第三方组件（Python 依赖；Windows exe 和 Docker 镜像中还包括 CPython、PyInstaller bootloader 和 Debian 基础镜像）列在 [THIRD-PARTY-NOTICES](https://github.com/smartedge-tech-dev/sme-modbus-sim/blob/main/THIRD-PARTY-NOTICES) 中。`sme_modbus_sim/data/sunspec/` 中的 SunSpec 模型定义采用 [Apache-2.0](https://github.com/smartedge-tech-dev/sme-modbus-sim/blob/main/sme_modbus_sim/data/sunspec/LICENSE) 许可。exe、Docker 镜像和每个 GitHub Release 都附带许可证全文（`THIRD-PARTY-LICENSES.txt`）。
