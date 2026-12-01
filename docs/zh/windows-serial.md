# Windows 串口联调

Windows 没有自带的虚拟 COM 口对。要在一台 Windows 电脑上测试串口 RTU / ASCII，模拟器打开 COM 口对的一端，主站打开另一端。
本页比较获得这种口对的几种方案，给出 SerialLoom 的操作步骤，并列出已知的坑。

## 方案

| 方案 | 驱动 / Secure Boot | DTR / RTS / BREAK | 时序 |
|---|---|---|---|
| [SerialLoom](https://github.com/RahulP5/SerialLoom)（免费，MIT） | 基于微软签名的 usbip-win2 主控制器，COM 口由 Windows 自带的 usbser 驱动生成 | SerialLoom 0.4.0 起，一端的 DTR 会作为对端的 DSR 和 DCD 传过去（[SerialLoom#17](https://github.com/RahulP5/SerialLoom/issues/17)）；RTS 不传（CTS 恒为 on），BREAK 也不传 | 不按波特率限速；usbser 字节间超时的坑见下方「排错」 |
| 已签名的商用虚拟串口驱动 | 由厂商签名 | 虚拟串口对不一定传 RTS / DTR，请按产品确认 | 虚拟串口对不按波特率限速 |
| 两个 USB-RS485 转换器互接（A-A、B-B） | 转换器自身的驱动 | 只接数据线 | 真实线路时序 |
| com0com 3.0 | 64 位驱动未经正式签名，开启 Secure Boot 时无法加载 | 虚拟串口对（不一定传 RTS / DTR） | 虚拟串口对不按波特率限速 |

不用 COM 口对的办法：

- 只想测 RTU 帧、不装驱动，可以用 `rtu_over_tcp` 监听器；主站以 RTU over TCP 模式走 TCP 连接
  （例：`modpoll -m enc -p 5021 ...`）。
- 在 Linux、macOS 和 WSL2 上，给 `rtu` 监听器指定 `port: pty`（可再加 `link: /tmp/ttyV0`），ModbusSim 会自己创建虚拟串口对，
  不需要驱动；也可以用 `socat -d -d pty,raw,echo=0 pty,raw,echo=0`。见 [配置](configuration.md#listeners)。
  在 Windows 上 `port: pty` 会校验报错。

## 用 SerialLoom 的步骤

以下步骤使用 SerialLoom 0.4.0 的 `serialloom-cli`（`serialloom-cli --help`）。同样的口对也可以在 SerialLoom 窗口里创建。

1. 从 SerialLoom 的 [Releases](https://github.com/RahulP5/SerialLoom/releases) 安装并启动 SerialLoom。
   要用 `serialloom-cli`，需打开 *Settings > Automation > "Allow other programs to control SerialLoom"*。
   `serialloom-cli.exe` 位于 SerialLoom 的安装目录（例如 `C:\Program Files\SerialLoom`）。
2. 创建一对虚拟 null-modem 口。不写口名时使用下一个空闲编号：

    ```powershell
    serialloom-cli pair COM20 COM21 --name modbussim
    # COM20 COM21
    # Created COM20 ⇄ COM21 (connection 62ae636cdc93).
    serialloom-cli list
    ```

3. 生成串口版起步配置，把端口改成口对的一端（`port: COM20`）：

    ```powershell
    sme-modbus-sim init serial.yaml --preset serial
    ```

4. 启动模拟器。它会打印监听器和对应的 `modpoll` 命令：

    ```powershell
    sme-modbus-sim -c serial.yaml
    # rtu1  rtu  COM20 19200 8E1  units 1=Meter-1, 2=Sensor-1
    ```

5. 在口对的另一端用相同串口参数（19200 baud，8E1）轮询：

    ```powershell
    modpoll -m rtu -b 19200 -d 8 -p even -a 1 -0 -r 0 -c 4 -t 4 COM21
    ```

6. 用完后删除口对及其虚拟口（加 `--keep-ports` 则保留口）：

    ```powershell
    serialloom-cli delete modbussim
    ```

## 排错

### 主站读到 0 字节或超时

症状：设置了 pyserial `inter_byte_timeout` 的主站（modbus_tk 默认会设）读到 0 字节或超时，而模拟器日志里能看到请求。

原因：Windows 自带的 usbser 驱动在第一个字节到达之前就开始计字节间超时（`ReadIntervalTimeout`），所以只要应答晚于约一个
系统定时器周期（约 16 ms），读操作就以 0 字节结束（[SerialLoom#16](https://github.com/RahulP5/SerialLoom/issues/16)，
[上游已知限制](https://github.com/RahulP5/SerialLoom/blob/main/docs/USB_PORTS.md#limitations)）。

对策：用 SerialLoom 测试时，在主站端把 `inter_byte_timeout` 设为 `None`。

### `serialloom-cli` 以退出码 3 结束

连不上 SerialLoom：启动 SerialLoom，并打开 *Settings > Automation > "Allow other programs to control SerialLoom"*。
退出码 1 表示命令失败，2 表示用法错误。

### `port: pty needs Linux, macOS or WSL2`

`port: pty` 只能在 Linux、macOS 和 WSL2 上使用。Windows 上请用上方「方案」中的任一种。
