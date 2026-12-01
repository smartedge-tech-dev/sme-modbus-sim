# PyInstaller spec (onefile). Build from the repo root:
#   pyinstaller packaging/sme-modbus-sim.spec --noconfirm
# SPECPATH is the directory of this spec file (packaging/).
# The shared web shell (sme_sim_common/static) and the uvicorn / multipart / yaml / websockets hidden imports
# come from the sme-sim-common PyInstaller hook (pyinstaller40 entry point); only product files are listed here.
import os

root = os.path.abspath(os.path.join(SPECPATH, ".."))

datas = [
    (os.path.join(root, "sme_modbus_sim", "static"), "sme_modbus_sim/static"),
    (os.path.join(root, "sme_modbus_sim", "data", "sunspec"), "sme_modbus_sim/data/sunspec"),
    (os.path.join(root, "sme_modbus_sim", "init_templates"), "sme_modbus_sim/init_templates"),  # init presets
    # __main__ resolves configs/ relative to the package parent directory
    (os.path.join(root, "configs", "demo-site.yaml"), "configs"),
    (os.path.join(root, "configs", "demo-coupled-site.yaml"), "configs"),
]

hiddenimports = ["serial"]  # pyserial (RTU listeners), imported lazily

a = Analysis(
    [os.path.join(root, "packaging", "entry.py")],
    pathex=[root],
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["tkinter"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="sme-modbus-sim",
    console=True,
    upx=False,
)
