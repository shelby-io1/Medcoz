"""Generate multi-resolution Windows assets/medcoz.ico from the native Shooting Plus logo."""

import struct
import sys
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import QApplication

# Ensure repo root is on sys.path when invoked as a script
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from medcoz.ui.logo import paint_shooting_plus  # noqa: E402


def build_ico(output_path: Path, sizes: tuple[int, ...] = (16, 24, 32, 48, 64, 128, 256)) -> None:
    app = QApplication.instance() or QApplication([])
    _ = app  # keep reference alive during QPixmap rendering

    png_frames: list[tuple[int, bytes]] = []
    for sz in sizes:
        pm = QPixmap(sz, sz)
        pm.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pm)
        paint_shooting_plus(painter, float(sz))
        painter.end()

        buf = QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        pm.save(buf, "PNG")
        png_frames.append((sz, bytes(buf.data().data())))

    # Write standard Windows ICO container with embedded PNG frames
    header = struct.pack("<HHH", 0, 1, len(png_frames))
    directory = bytearray()
    payload = bytearray()
    offset = 6 + 16 * len(png_frames)

    for sz, png_bytes in png_frames:
        dim = 0 if sz >= 256 else sz
        directory += struct.pack(
            "<BBBBHHII",
            dim,
            dim,
            0,
            0,
            1,
            32,
            len(png_bytes),
            offset,
        )
        payload += png_bytes
        offset += len(png_bytes)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(header + bytes(directory) + bytes(payload))
    print(f"Generated {output_path} ({output_path.stat().st_size:,} bytes)")


if __name__ == "__main__":
    build_ico(ROOT / "assets" / "medcoz.ico")
