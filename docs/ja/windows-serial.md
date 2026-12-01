# Windows でのシリアル試験

Windows には仮想 COM ポートのペアが標準で用意されていません。1 台の Windows PC でシリアル RTU / ASCII を試験するには、
COM ポートペアの一方をシミュレーターが開き、もう一方をマスターが開きます。このページでは、ペアを用意する方法の比較、
SerialLoom を使った手順、既知の注意点をまとめます。

## 選択肢

| 方法 | ドライバー / セキュアブート | DTR / RTS / BREAK | タイミング |
|---|---|---|---|
| [SerialLoom](https://github.com/RahulP5/SerialLoom)（無料、MIT） | Microsoft 署名済みの usbip-win2 ホストコントローラーを使い、COM ポートは Windows 標準の usbser ドライバーが作ります | SerialLoom 0.4.0 以降、一方の DTR は相手側の DSR と DCD として伝わります（[SerialLoom#17](https://github.com/RahulP5/SerialLoom/issues/17)）。RTS は伝わらず（CTS は常にオン）、BREAK も伝わりません | ボーレートどおりの速度にはなりません。usbser のバイト間タイムアウトの落とし穴は下の「トラブルシューティング」を参照 |
| 署名済みの市販仮想シリアルポートドライバー | 販売元が署名 | 仮想ペアは RTS / DTR を伝えないことがあります。製品ごとに確認してください | 仮想ペアはボーレートどおりの速度になりません |
| USB-RS485 アダプター 2 本の相互配線（A-A、B-B） | 各アダプターのドライバー | 配線するのはデータ線のみ | 実際の回線タイミング |
| com0com 3.0 | 64 ビットドライバーは正式署名されておらず、セキュアブート（Secure Boot）有効時には読み込まれません | 仮想ペア（RTS / DTR を伝えないことがあります） | 仮想ペアはボーレートどおりの速度になりません |

COM ポートペアを使わない方法:

- ドライバーなしで RTU フレームを試すなら `rtu_over_tcp` リスナーを使います。マスターは RTU over TCP モードで TCP 接続します
  （例: `modpoll -m enc -p 5021 ...`）。
- Linux、macOS、WSL2 では、`rtu` リスナーに `port: pty`（必要なら `link: /tmp/ttyV0` も）を指定すると、ModbusSim 自身が
  仮想ペアを作成します（ドライバー不要）。`socat -d -d pty,raw,echo=0 pty,raw,echo=0` も使えます。
  [設定](configuration.md#listeners) を参照。Windows では `port: pty` はエラーになります。

## SerialLoom を使った手順

以下は SerialLoom 0.4.0 の `serialloom-cli`（`serialloom-cli --help`）を使った手順です。同じペアは SerialLoom の画面からも作成できます。

1. SerialLoom を [リリースページ](https://github.com/RahulP5/SerialLoom/releases) からインストールして起動します。
   `serialloom-cli` を使うには *Settings > Automation > "Allow other programs to control SerialLoom"* をオンにします。
   `serialloom-cli.exe` は SerialLoom のインストール先フォルダー（例: `C:\Program Files\SerialLoom`）にあります。
2. 仮想ヌルモデムペアを作成します。ポート名を省略すると空いている次の番号を使います:

    ```powershell
    serialloom-cli pair COM20 COM21 --name modbussim
    # COM20 COM21
    # Created COM20 ⇄ COM21 (connection 62ae636cdc93).
    serialloom-cli list
    ```

3. シリアル用のスターター設定を書き出し、ポートをペアの一方（`port: COM20`）にします:

    ```powershell
    sme-modbus-sim init serial.yaml --preset serial
    ```

4. シミュレーターを起動します。リスナーと対応する `modpoll` コマンドが表示されます:

    ```powershell
    sme-modbus-sim -c serial.yaml
    # rtu1  rtu  COM20 19200 8E1  units 1=Meter-1, 2=Sensor-1
    ```

5. ペアのもう一方から、同じシリアル設定（19200 baud、8E1）でポーリングします:

    ```powershell
    modpoll -m rtu -b 19200 -d 8 -p even -a 1 -0 -r 0 -c 4 -t 4 COM21
    ```

6. 終わったらペアとその仮想ポートを削除します（`--keep-ports` を付けるとポートは残ります）:

    ```powershell
    serialloom-cli delete modbussim
    ```

## トラブルシューティング

### マスターが 0 バイトを読む / タイムアウトする

症状: pyserial の `inter_byte_timeout` を設定するマスター（modbus_tk は既定で設定）が、シミュレーターのログには要求が
出ているのに 0 バイトを読む、またはタイムアウトする。

原因: Windows 標準の usbser ドライバーは最初のバイトが届く前からバイト間タイムアウト（`ReadIntervalTimeout`）を数え始めるため、
応答がシステムタイマー約 1 周期（約 16 ms）より遅れると読み出しが 0 バイトで終わります
（[SerialLoom#16](https://github.com/RahulP5/SerialLoom/issues/16)、
[上流の既知の制限](https://github.com/RahulP5/SerialLoom/blob/main/docs/USB_PORTS.md#limitations)）。

対策: SerialLoom で試験するときは、マスター側で `inter_byte_timeout` を `None` にしてください。

### `serialloom-cli` が終了コード 3 で終わる

SerialLoom に接続できません。SerialLoom を起動し、*Settings > Automation > "Allow other programs to control SerialLoom"*
をオンにしてください。終了コード 1 はコマンドの失敗、2 は使い方の誤りです。

### `port: pty needs Linux, macOS or WSL2`

`port: pty` は Linux、macOS、WSL2 でのみ使えます。Windows では上の「選択肢」のいずれかを使ってください。
