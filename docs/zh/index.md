---
title: 免费 Modbus TCP / RTU 从站模拟器（仿真软件）
description: 免费开源的 Modbus 从站（Slave / Server）模拟器，带实时 Web UI，支持 Windows、Linux 和 Docker。支持 Modbus TCP、RTU、ASCII、UDP 和 TLS，无需真实设备即可测试 EMS、SCADA 或网关。
---

# SME ModbusSim

一个免费开源（MIT）、带实时 Web UI 的 Modbus TCP / RTU 从站（Slave / Server）模拟器（仿真软件），支持 Windows、Linux 和 Docker。可以模拟储能 PCS、BMS、电能表、环境传感器，或任何用 YAML 描述的
寄存器表，并在浏览器中观察数值变化，同时由真实的 Modbus 主站（你的 EMS、网关、modpoll、pymodbus……）读写这些设备。

![寄存器实时值、趋势与 Modbus 通信日志](../assets/screenshots/zh/live.gif)

SME ModbusSim 免费且采用 MIT 许可，由 [smart-edge（智届科技）](https://smartedge-tech.com) 开发，也可承接定制开发，
详见[商务支持与定制开发](commercial-support.md)。

## 功能特性

- **六种传输方式** — Modbus TCP、Modbus UDP、Modbus/TCP Security（TLS，支持客户端证书和 role）、RTU over TCP、串口 RTU、串口 ASCII，可同时使用（[监听器](configuration.md#listeners)）。
- **一个端口承载多台设备** — 一个监听器服务多个站号（unit ID），一台设备也可挂在多个监听器上。
- **自研协议核心** — 功能码 01–06、0F、10、16、17、2B/0E 及标准异常响应，另有串口诊断功能码 07 / 08 / 0B / 0C / 11。
- **数据类型齐全** — `bool` / `bit`、16 / 32 / 64 位整数、`float32` / `float64`、`string`、`enum`，可配置字节序 / 字序、比例系数和偏移（[点位](configuration.md#points)）。
- **行为逼真** — PCS 按斜率追随设定值，BMS 积分 SOC，电能表反映站内功率平衡；正弦、随机游走、表达式、计数器、脉冲、CSV 回放（[行为](behaviors-templates.md)）。
- **模板** — 储能 PCS、BMS、电能表、传感器，SunSpec 光伏逆变器 / 电能表 / DER / 电池，用户本地模板，以及“将设备另存为模板”。
- **故障注入** — 延迟、无响应、异常、错误 CRC、断连等，可通过 UI、REST 或预设注入（[故障注入](faults.md)）。
- **扫描与录制真实设备** — 只读扫描推测数据类型并生成模板，录制把设备数据存为回放 CSV（[扫描](quick-start.md)）。
- **实时 Web UI** — 通过 WebSocket 实时显示数值，支持写值、趋势、通信日志和统计；设备可在 UI、YAML 或 [Excel](excel.md) 中编辑；提供 REST / WebSocket [API](http-api.md)；界面支持英文、日文、简体中文。
- **放心编辑** — 带未保存标记的文件菜单、删除设备与导入可撤销、按点编辑行为、保存全部点值的命名场景与 JSON 快照、对选中点批量写入、Excel / CSV 点表（[HTTP API](http-api.md)）。
- **便于自动化** — `--seed` 可复现运行、`/healthz` 与 `/readyz` 探针、可选访问令牌、`validate` 输出 `file:line` 格式错误、Docker `HEALTHCHECK` 以及 pytest fixture（[自动化与 CI](automation.md)）。
- **随处运行** — Windows exe、多架构 Docker（amd64 / arm64 / arm/v7）及离线包，或 `pip install`。

> 与 SunSpec Alliance 无任何关联，未获其认可或认证。`sunspec_pv_inverter`（模型 1、103、120-123、160）、`sunspec_meter`（模型 1、203）、`sunspec_der`（模型 1、701-705）与 `sunspec_battery`（模型 1、802、803）模板由公开的 SunSpec 模型定义（Apache-2.0）生成，实现 SunSpec Modbus 模型。不内置任何厂商的寄存器表；自有厂商表可通过 Excel 或用户本地模板私下导入。

## 典型用途

- **无需硬件即可测试 Modbus 主站。** 把 EMS、SCADA、PLC 或网关的连接目标从真实从站换成模拟器即可。
- **在桌面上复现现场。** 导入 [Excel 点表](excel.md)，从[储能 PCS、BMS、电表和 SunSpec 模板](behaviors-templates.md)开始，或对真实设备做 scan / record（[快速开始](quick-start.md)）。
- **测试异常处理。** 用[故障注入](faults.md)复现超时、异常响应等故障。

## smart-edge 模拟器系列

SME ModbusSim 是 smart-edge 免费、MIT 许可的协议模拟器系列之一。各模拟器共用同一套 Web UI 和操作方式，学会一个即可上手其他几个。

| 模拟器 | 模拟对象 | 文档 |
|---|---|---|
| [SME BACnetSim](https://github.com/smartedge-tech-dev/sme-bacnet-sim) | BACnet/IP 设备模拟器 | [文档](https://smartedge-tech-dev.github.io/sme-bacnet-sim/zh/) |
| **SME ModbusSim**（本项目） | Modbus TCP / RTU / UDP / TLS 从站（Slave）模拟器 | [文档](https://smartedge-tech-dev.github.io/sme-modbus-sim/zh/) |
| [SME OCPPSim](https://github.com/smartedge-tech-dev/sme-ocpp-sim) | OCPP 1.6J / 2.0.1 充电桩模拟器 | [文档](https://smartedge-tech-dev.github.io/sme-ocpp-sim/zh/) |

smart-edge 全部开源工具：<https://smartedge-tech.com/zh/open-source/>
