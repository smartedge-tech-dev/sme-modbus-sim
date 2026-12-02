# 開発

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest -q
```

`requirements-dev.txt` は実行時の依存関係とテスト用ツール（pytest、httpx、pymodbus、pysunspec2、cryptography）をインストールします。

## ドキュメント

ドキュメントサイトは MkDocs（Material、3 言語）でビルドします。ツールをインストールし、CI と同じ方法でビルドします。

```powershell
.venv\Scripts\pip install -r requirements-docs.txt
.venv\Scripts\python -m mkdocs build --strict
```

`mkdocs serve` を使うと http://127.0.0.1:8000 でライブプレビューできます。

## スクリーンショット

README とドキュメントのスクリーンショットは手作業ではなくスクリプトで生成しています。UI を変更したら、
3 言語分（アニメーション `live.gif` を含む）を `docs/assets/screenshots/` に再生成してください。1 言語だけなら `--lang en` を付けます。

```powershell
.venv\Scripts\pip install playwright pillow
.venv\Scripts\python -m playwright install chromium
.venv\Scripts\python scripts\screenshots.py
```

スクリプトはすべてのリスナーと Web UI を `127.0.0.1` にバインドし、`configs/demo-site.yaml` の一時コピーで動作するため、
手元の設定には影響しません。
