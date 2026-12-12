from __future__ import annotations

"""Genera el icono .ico multi-resolución a partir del isotipo SVG.

Uso:
    .venv\\Scripts\\python.exe scripts\\make_icon.py
"""

import os
import struct
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QBuffer, QIODevice, Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication, QImage, QPainter  # noqa: E402
from PySide6.QtSvg import QSvgRenderer  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SVG = ROOT / "src" / "deep_media_downloader" / "resources" / "brand" / "logo.svg"
OUTPUT = ROOT / "src" / "deep_media_downloader" / "resources" / "brand" / "app.ico"
SIZES = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)


def render_png(size: int) -> bytes:
    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    renderer = QSvgRenderer(str(SVG))
    if not renderer.isValid():
        raise RuntimeError(f"No se pudo leer el SVG: {SVG}")
    renderer.render(painter)
    painter.end()
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(buffer, "PNG"):
        raise RuntimeError(f"No se pudo codificar el PNG de {size}px")
    return bytes(buffer.data())


def build_ico(frames: list[tuple[int, bytes]]) -> bytes:
    header = struct.pack("<HHH", 0, 1, len(frames))
    offset = 6 + 16 * len(frames)
    entries: list[bytes] = []
    payload = bytearray()
    for size, data in frames:
        dimension = 0 if size >= 256 else size
        entries.append(
            struct.pack(
                "<BBBBHHII",
                dimension,
                dimension,
                0,
                0,
                1,
                32,
                len(data),
                offset,
            )
        )
        payload.extend(data)
        offset += len(data)
    return header + b"".join(entries) + bytes(payload)


def main() -> int:
    app = QGuiApplication([sys.argv[0]])
    frames = [(size, render_png(size)) for size in SIZES]
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_bytes(build_ico(frames))
    print(f"Icono generado: {OUTPUT} ({OUTPUT.stat().st_size} bytes, {len(frames)} resoluciones)")
    app.quit()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
