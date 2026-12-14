"""Build the downloads:  py release/build.py

    pip install -r release/requirements.txt
    winget install JRSoftware.InnoSetup

Makes release/out/SocksSetup.exe (the installer) and release/out/Socks.zip (the
same programs, to unzip and run). GitHub runs this too, for every version tag.
"""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "release" / "out"
sys.path.insert(0, str(ROOT))

from src.constants.version import VERSION  # noqa: E402


def inno_setup() -> str:
    places = [
        Path(os.environ.get(base, ""), folder, "Inno Setup 6", "ISCC.exe")
        for base, folder in (("ProgramFiles(x86)", ""), ("ProgramFiles", ""), ("LOCALAPPDATA", "Programs"))
    ]
    found = shutil.which("ISCC") or next((str(path) for path in places if path.is_file()), None)
    if not found:
        sys.exit("Inno Setup 6 is missing. Get it with: winget install JRSoftware.InnoSetup")
    return found


def main() -> None:
    compiler = inno_setup()
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="socks-build-", ignore_cleanup_errors=True) as work:
        subprocess.run([
            sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--log-level", "WARN",
            "--distpath", f"{work}/dist", "--workpath", f"{work}/build",
            str(ROOT / "release" / "socks.spec"),
        ], check=True, cwd=ROOT)
        made = Path(work, "dist", "Socks")
        subprocess.run([
            compiler, "/Qp", f"/DVersion={VERSION}", f"/DFiles={made}", f"/DOutput={OUT}",
            str(ROOT / "release" / "installer.iss"),
        ], check=True)
        shutil.make_archive(str(OUT / "Socks"), "zip", made.parent, "Socks")
    for path in sorted(OUT.iterdir()):
        print(f"{path.name:<16} {path.stat().st_size / 1e6:6.1f} MB")


if __name__ == "__main__":
    main()
