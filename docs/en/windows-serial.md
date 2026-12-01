# Serial testing on Windows

Windows has no built-in virtual COM port pair. To test serial RTU / ASCII on one Windows PC, the simulator opens one
end of a COM port pair and your master opens the other end. This page compares the ways to get such a pair, walks
through a SerialLoom setup, and lists the known pitfalls.

## Options

| Option | Drivers / Secure Boot | DTR / RTS / BREAK | Timing |
|---|---|---|---|
| [SerialLoom](https://github.com/RahulP5/SerialLoom) (free, MIT) | Builds on the Microsoft-signed usbip-win2 host controller; the COM ports come from Windows' own usbser driver | Since SerialLoom 0.4.0, DTR reaches the other end as DSR and DCD ([SerialLoom#17](https://github.com/RahulP5/SerialLoom/issues/17)); RTS is not passed (CTS stays on), nor is BREAK | Bytes are not paced at the baud rate; usbser inter-byte timeout pitfall, see [Troubleshooting](#a-master-reads-0-bytes-or-times-out) |
| Signed commercial virtual serial port driver | Signed by the vendor | Virtual pairs may not pass RTS / DTR; check the product | Virtual pairs do not pace bytes at the baud rate |
| Two USB-RS485 adapters wired to each other (A-A, B-B) | The adapters' own drivers | Only the data lines are wired | Real line timing |
| com0com 3.0 | The 64-bit driver is not production-signed and does not load with Secure Boot on | Virtual pair (may not pass RTS / DTR) | Virtual pairs do not pace bytes at the baud rate |

Without a COM port pair:

- To test RTU framing without any driver, use an `rtu_over_tcp` listener; the master connects over TCP in
  RTU-over-TCP mode (e.g. `modpoll -m enc -p 5021 ...`).
- On Linux, macOS and WSL2, an `rtu` listener with `port: pty` (and optionally `link: /tmp/ttyV0`) creates the
  virtual pair itself, with no driver; `socat -d -d pty,raw,echo=0 pty,raw,echo=0` also works. See
  [Configuration](configuration.md#listeners). `port: pty` is rejected on Windows.

## Steps with SerialLoom

These steps use `serialloom-cli` from SerialLoom 0.4.0 (`serialloom-cli --help`). The same pair can be created in
the SerialLoom window instead.

1. Install SerialLoom from its [releases](https://github.com/RahulP5/SerialLoom/releases) and start it. For
   `serialloom-cli`, turn on *Settings > Automation > "Allow other programs to control SerialLoom"*.
   `serialloom-cli.exe` is in the SerialLoom install folder (for example `C:\Program Files\SerialLoom`).
2. Create a virtual null-modem pair. Without port names it takes the next free numbers:

    ```powershell
    serialloom-cli pair COM20 COM21 --name modbussim
    # COM20 COM21
    # Created COM20 ⇄ COM21 (connection 62ae636cdc93).
    serialloom-cli list
    ```

3. Write a serial starter configuration and set its port to one end of the pair (`port: COM20`):

    ```powershell
    sme-modbus-sim init serial.yaml --preset serial
    ```

4. Start the simulator. It prints the listener and a matching `modpoll` command:

    ```powershell
    sme-modbus-sim -c serial.yaml
    # rtu1  rtu  COM20 19200 8E1  units 1=Meter-1, 2=Sensor-1
    ```

5. Poll from the other end of the pair with the same serial settings (19200 baud, 8E1):

    ```powershell
    modpoll -m rtu -b 19200 -d 8 -p even -a 1 -0 -r 0 -c 4 -t 4 COM21
    ```

6. When you are done, delete the pair and its virtual ports (`--keep-ports` keeps the ports):

    ```powershell
    serialloom-cli delete modbussim
    ```

## Troubleshooting

### A master reads 0 bytes or times out

Symptom: a master that sets pyserial's `inter_byte_timeout` (modbus_tk does by default) reads 0 bytes, or times
out, although the simulator logs the request.

Cause: Windows' usbser driver starts the inter-byte timeout (`ReadIntervalTimeout`) before the first byte arrives,
so any reply that takes longer than about one system timer tick (~16 ms) ends the read with 0 bytes
([SerialLoom#16](https://github.com/RahulP5/SerialLoom/issues/16),
[known limitations](https://github.com/RahulP5/SerialLoom/blob/main/docs/USB_PORTS.md#limitations)).

Fix: set `inter_byte_timeout` to `None` on the master side when testing over SerialLoom.

### `serialloom-cli` exits with code 3

SerialLoom cannot be reached: start SerialLoom and turn on *Settings > Automation > "Allow other programs to control
SerialLoom"*. Exit code 1 means the command failed, 2 bad usage.

### `port: pty needs Linux, macOS or WSL2`

`port: pty` only works on Linux, macOS and WSL2. On Windows, use one of the [options](#options) above.
