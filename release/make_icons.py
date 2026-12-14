"""Draw the program icons:  py release/make_icons.py   (needs Pillow and Microsoft Edge)

The .ico files are kept in the repo, so this is only for changing the picture.
"""

import subprocess
import tempfile
from io import BytesIO
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
EDGE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
SIZES = [16, 20, 24, 32, 40, 48, 64, 128, 256]
# The sock from frontend/src/Sock.tsx, without its pattern so it reads at 16 pixels.
SOCK = "M17 6h22v24.5c0 3.4 1.6 5.6 4.6 7.1l7.6 3.9c8.6 4.4 6.2 17.5-4 17.5H37C25 59 17 51.5 17 40z"


def picture(tile: str, knit: str, trim: str, extra: str = "") -> str:
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="1024" height="1024">
      <rect width="64" height="64" rx="14" fill="{tile}"/>
      <g transform="translate(5.2 5.6) scale(.82)">
        <clipPath id="s"><path d="{SOCK}"/></clipPath>
        <path d="{SOCK}" fill="{knit}"/>
        <g clip-path="url(#s)" fill="{trim}"><path d="M0 19h64v6H0z"/>
          <circle cx="18" cy="52" r="12.5"/><circle cx="57" cy="52" r="11.5"/></g>
        <rect x="13.5" y="3" width="29" height="11" rx="4" fill="{trim}"/>
      </g>{extra}</svg>"""


def draw(svg: str) -> Image.Image:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        page, shot = Path(folder, "icon.html"), Path(folder, "icon.png")
        page.write_text(f"<style>body{{margin:0}}svg{{display:block}}</style>{svg}", encoding="utf-8")
        subprocess.run([
            str(EDGE), "--headless", f"--screenshot={shot}", "--window-size=1024,1024",
            "--default-background-color=00000000", "--hide-scrollbars",
            f"--user-data-dir={folder}/edge", page.as_uri(),
        ], check=True, capture_output=True)
        return Image.open(BytesIO(shot.read_bytes())).convert("RGBA")


def save(image: Image.Image, path: Path) -> None:
    image.resize((256, 256), Image.LANCZOS).save(
        path, sizes=[(size, size) for size in SIZES],
        append_images=[image.resize((size, size), Image.LANCZOS) for size in SIZES],
    )


if __name__ == "__main__":
    save(draw(picture("#8a2447", "#ffedc2", "#f2b233")), ROOT / "desktop" / "socks.ico")
    prompt = ('<path d="M44.5 11l6 5.5-6 5.5M53.5 23h5.5" fill="none" stroke="#f2b233" stroke-width="4" '
              'stroke-linecap="round" stroke-linejoin="round"/>')
    save(draw(picture("#191317", "#d95a84", "#ffedc2", prompt)), ROOT / "app" / "sockscmd.ico")
