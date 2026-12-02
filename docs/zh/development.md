# 开发

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest -q
```

`requirements-dev.txt` 会安装运行时依赖以及测试工具（pytest、httpx、pymodbus、pysunspec2、cryptography）。

## 文档

文档站点用 MkDocs（Material，三种语言）构建。安装所需工具后，按与 CI 相同的方式构建：

```powershell
.venv\Scripts\pip install -r requirements-docs.txt
.venv\Scripts\python -m mkdocs build --strict
```

用 `mkdocs serve` 可以在 http://127.0.0.1:8000 实时预览。

## 截图

README 和文档里的截图由脚本生成，不手工截取。修改 UI 之后，重新生成三种语言的全部截图（含动图 `live.gif`）到 `docs/assets/screenshots/`；只生成一种语言可加 `--lang en`。

```powershell
.venv\Scripts\pip install playwright pillow
.venv\Scripts\python -m playwright install chromium
.venv\Scripts\python scripts\screenshots.py
```

脚本会把所有监听器和 Web UI 绑定到 `127.0.0.1`，并使用 `configs/demo-site.yaml` 的临时副本运行，不会改动你自己的配置。
