# PyInstaller spec (onefile). Build from the repo root:
#   pyinstaller packaging/sme-modbus-sim.spec --noconfirm
# SPECPATH is the directory of this spec file (packaging/).
# The shared web shell (sme_sim_common/static) and the uvicorn / multipart / yaml / websockets hidden imports
# come from the sme-sim-common PyInstaller hook (pyinstaller40 entry point); only product files are listed here.
import os
import subprocess
import sys

root = os.path.abspath(os.path.join(SPECPATH, ".."))

# License texts of everything the exe bundles (#67): the dependency set of this build environment, the
# PyInstaller bootloader and CPython. Regenerated on every build so it never lags behind the dependencies.
third_party_licenses = os.path.join(root, "build", "third-party", "THIRD-PARTY-LICENSES.txt")
subprocess.run(
    [sys.executable, "-m", "sme_sim_common.third_party_licenses",
     "-r", "requirements.txt",
     "--include", "SME ModbusSim (MIT)=LICENSE",
     "--include", "SunSpec model definitions (Apache-2.0)=sme_modbus_sim/data/sunspec/LICENSE",
     "--fallback-dir", "scripts/licenses", "--name", "SME ModbusSim",
     "--extra-dist", "pyinstaller", "-o", third_party_licenses],
    check=True,
    cwd=root,  # the --include / --fallback-dir paths are relative and appear as such in the output
)

datas = [
    # MIT license, third-party notices and full license texts, at the root of the bundle
    (os.path.join(root, "LICENSE"), "."),
    (os.path.join(root, "THIRD-PARTY-NOTICES"), "."),
    (third_party_licenses, "."),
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
