# -*- mode: python ; coding: utf-8 -*-
"""Configuración de PyInstaller para la edición portable de Deep Media Downloader."""

from pathlib import Path

from PyInstaller.utils.hooks import collect_all, copy_metadata

ROOT = Path(SPECPATH).resolve()
SRC = ROOT / "src"
RESOURCES = SRC / "deep_media_downloader" / "resources"
FFMPEG_BIN = ROOT / "tools" / "ffmpeg" / "bin"
DENO_DIR = ROOT / "tools" / "deno"

datas = [(str(RESOURCES), "deep_media_downloader/resources")]
binaries = []
hiddenimports = [
    "PySide6.QtSvg",
    "PySide6.QtNetwork",
    "yt_dlp",
    "yt_dlp_ejs",
    "Cryptodome",
    "brotli",
    "websockets",
    "curl_cffi",
    "deep_media_downloader.core.page_sniffer",
]

# yt-dlp carga extractores de forma dinámica; recopilamos el paquete completo.
yt_datas, yt_binaries, yt_hidden = collect_all("yt_dlp")
datas += yt_datas
binaries += yt_binaries
hiddenimports += yt_hidden

# yt-dlp-ejs contiene los scripts JavaScript que resuelven los retos de YouTube.
ejs_datas, ejs_binaries, ejs_hidden = collect_all("yt_dlp_ejs")
datas += ejs_datas
binaries += ejs_binaries
hiddenimports += ejs_hidden

# curl_cffi (modo navegador) incluye bibliotecas nativas de libcurl-impersonate.
curl_datas, curl_binaries, curl_hidden = collect_all("curl_cffi")
datas += curl_datas
binaries += curl_binaries
hiddenimports += curl_hidden

# Metadatos para conocer la versión empaquetada sin importar el paquete
# (necesario para el actualizador del motor).
datas += copy_metadata("yt-dlp")
datas += copy_metadata("yt-dlp-ejs")

# Si build.ps1 preparó FFmpeg y Deno, se distribuyen dentro de la carpeta portable.
for name in ("ffmpeg.exe", "ffprobe.exe"):
    candidate = FFMPEG_BIN / name
    if candidate.is_file():
        binaries.append((str(candidate), "tools/ffmpeg/bin"))
deno_exe = DENO_DIR / "deno.exe"
if deno_exe.is_file():
    binaries.append((str(deno_exe), "tools/deno"))

a = Analysis(
    [str(SRC / "deep_media_downloader" / "main.py")],
    pathex=[str(SRC)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter",
        "pytest",
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets",
        "PySide6.QtQuick",
        "PySide6.QtQml",
        "PySide6.Qt3DCore",
        "PySide6.QtCharts",
        "PySide6.QtDataVisualization",
        "PySide6.QtMultimedia",
        "PySide6.QtPdf",
        "PySide6.QtWebChannel",
        "PySide6.QtWebSockets",
        "deno",
    ],
    noarchive=False,
    optimize=1,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="DeepMediaDownloader",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(RESOURCES / "brand" / "app.ico"),
    version=str(ROOT / "packaging" / "version_info.txt"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="DeepMediaDownloader",
)
