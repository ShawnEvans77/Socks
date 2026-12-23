# PyInstaller recipe for both programs. Run it through release/build.py.
# One folder holds Socks.exe, SocksCmd.exe and the files they share. A single
# all-in-one .exe would have to unpack itself on every start, which is slow.
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules
from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo,
)

ROOT = Path(SPECPATH).parent
sys.path.insert(0, str(ROOT))
from src.constants.version import VERSION

SHIPPED = [
    (str(ROOT / "resources/database/starter.db"), "resources/database"),
    (str(ROOT / "resources/pdf input/init.pdf"), "resources/pdf input"),
]
WEB = [(str(ROOT / "web/dist"), "web/dist")]
WINDOW = [(str(ROOT / "desktop" / name), "desktop") for name in ("shell.js", "socks.ico")]
# Parts of the libraries that Socks never uses, and packages those would pick up
# from this computer. The release workflow never has the second line's packages.
UNUSED = ["tkinter", "PIL._avif", "setuptools", "pytest", "webview.platforms.cef", "webview.platforms.qt",
          "numpy", "yaml", "fontTools", "brotli"]

# Textual finds its widgets by name while it runs, which PyInstaller can't see.
WIDGETS = collect_submodules("textual.widgets")


def about(name, description):
    numbers = tuple(int(part) for part in VERSION.split(".")) + (0,)
    texts = {
        "ProductName": "Socks", "FileDescription": description, "OriginalFilename": f"{name}.exe",
        "ProductVersion": VERSION, "FileVersion": VERSION, "CompanyName": "Shawn Evans",
    }
    return VSVersionInfo(
        ffi=FixedFileInfo(filevers=numbers, prodvers=numbers),
        kids=[
            StringFileInfo([StringTable("040904B0", [StringStruct(*item) for item in texts.items()])]),
            VarFileInfo([VarStruct("Translation", [0x409, 1200])]),
        ],
    )


def program(name, script, description, icon, data, console, hidden=()):
    parts = Analysis([str(ROOT / script)], pathex=[str(ROOT)], datas=data, hiddenimports=list(hidden), excludes=UNUSED)
    parts.datas = [item for item in parts.datas if not item[0].endswith(".jar")]
    exe = EXE(
        PYZ(parts.pure), parts.scripts, [("X utf8_mode=1", None, "OPTION")],
        exclude_binaries=True, name=name, icon=str(ROOT / icon), console=console,
        version=about(name, description), upx=False,
    )
    return exe, parts.binaries, parts.datas


COLLECT(
    *program("Socks", "desktop/__main__.py", "Socks", "desktop/socks.ico",
             SHIPPED + WEB + WINDOW, console=False),
    *program("SocksCmd", "app/menu.py", "Socks command line", "app/sockscmd.ico",
             SHIPPED, console=True, hidden=WIDGETS),
    name="Socks", upx=False,
)
