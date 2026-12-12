from __future__ import annotations

import functools
import http.server
import mimetypes
import os
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from deep_media_downloader.core.database import Database
from deep_media_downloader.core.ffmpeg_tools import FFmpegTools
from deep_media_downloader.core.models import FormatInfo, MediaInfo
from deep_media_downloader.core.paths import find_tool

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def _require_tools() -> tuple[Path, Path]:
    ffmpeg = find_tool("ffmpeg")
    ffprobe = find_tool("ffprobe")
    if not ffmpeg or not ffprobe or not ffmpeg.is_file() or not ffprobe.is_file():
        pytest.skip("FFmpeg/FFprobe no están disponibles en este entorno.")
    return ffmpeg, ffprobe


@pytest.fixture(scope="session")
def ffmpeg_binaries() -> tuple[Path, Path]:
    return _require_tools()


@pytest.fixture(scope="session")
def tools(ffmpeg_binaries: tuple[Path, Path]) -> FFmpegTools:
    return FFmpegTools(*ffmpeg_binaries)


def _run_ffmpeg(ffmpeg: Path, args: list[str], *, cwd: Path | None = None) -> None:
    completed = subprocess.run(
        [str(ffmpeg), "-hide_banner", "-loglevel", "error", "-y", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=180,
        cwd=cwd,
    )
    if completed.returncode != 0:
        raise RuntimeError(f"FFmpeg falló: {completed.stderr[-2000:]}")


@pytest.fixture(scope="session")
def sample_media(tmp_path_factory: pytest.TempPathFactory, ffmpeg_binaries: tuple[Path, Path]) -> dict[str, Path]:
    ffmpeg, _ = ffmpeg_binaries
    directory = tmp_path_factory.mktemp("media")
    video_audio = directory / "video_audio.mp4"
    _run_ffmpeg(
        ffmpeg,
        [
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=320x240:rate=25",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:sample_rate=48000",
            "-t",
            "2",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-shortest",
            str(video_audio),
        ],
    )
    video_only = directory / "video_only.mp4"
    _run_ffmpeg(
        ffmpeg,
        [
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=320x240:rate=25",
            "-t",
            "1",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-an",
            str(video_only),
        ],
    )
    audio_only = directory / "audio_only.m4a"
    _run_ffmpeg(
        ffmpeg,
        [
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=880:sample_rate=48000",
            "-t",
            "1",
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            str(audio_only),
        ],
    )
    unicode_dir = directory / "Ñandú 测试"
    unicode_dir.mkdir()
    unicode_file = unicode_dir / "vídeo_ñandú_测试.mp4"
    shutil.copy2(video_audio, unicode_file)
    hls_dir = directory / "hls"
    hls_dir.mkdir()
    _run_ffmpeg(
        ffmpeg,
        [
            "-i",
            str(video_audio),
            "-c",
            "copy",
            "-f",
            "hls",
            "-hls_time",
            "1",
            "-hls_list_size",
            "0",
            "-hls_segment_filename",
            str(hls_dir / "segment_%03d.ts"),
            str(hls_dir / "playlist.m3u8"),
        ],
    )
    dash_dir = directory / "dash"
    dash_dir.mkdir()
    # El muxer DASH escribe los segmentos en el directorio de trabajo, no
    # necesariamente junto al manifiesto. Ejecutarlo dentro de dash_dir evita
    # dejar init-stream*.m4s y chunk-stream*.m4s en la raíz del proyecto.
    _run_ffmpeg(
        ffmpeg,
        [
            "-i",
            str(video_audio),
            "-c",
            "copy",
            "-f",
            "dash",
            "-seg_duration",
            "1",
            "-use_template",
            "1",
            "-use_timeline",
            "1",
            "manifest.mpd",
        ],
        cwd=dash_dir,
    )
    large = directory / "large.mp4"
    _run_ffmpeg(
        ffmpeg,
        [
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=960x540:rate=30",
            "-t",
            "8",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-crf",
            "12",
            "-pix_fmt",
            "yuv420p",
            "-an",
            str(large),
        ],
    )
    large_av = directory / "large_av.mp4"
    _run_ffmpeg(
        ffmpeg,
        [
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=1280x720:rate=30",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=330:sample_rate=48000",
            "-t",
            "10",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-crf",
            "10",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-shortest",
            str(large_av),
        ],
    )
    return {
        "dir": directory,
        "video_audio": video_audio,
        "video_only": video_only,
        "audio_only": audio_only,
        "unicode": unicode_file,
        "hls": hls_dir / "playlist.m3u8",
        "dash": dash_dir / "manifest.mpd",
        "large": large,
        "large_av": large_av,
    }


class RangeRequestHandler(http.server.SimpleHTTPRequestHandler):
    """Servidor de pruebas con soporte Range y modo lento para cancelación."""

    def log_message(self, format: str, *args) -> None:  # noqa: A002 - firma de la stdlib
        return

    def end_headers(self) -> None:
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_HEAD(self) -> None:
        path = self.translate_path(urlsplit(self.path).path)
        if not os.path.isfile(path):
            self.send_error(404)
            return
        stat = os.stat(path)
        content_type = mimetypes.guess_type(path)[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(stat.st_size))
        self.end_headers()

    def do_GET(self) -> None:
        split = urlsplit(self.path)
        path = self.translate_path(split.path)
        if not os.path.isfile(path):
            self.send_error(404)
            return
        stat = os.stat(path)
        size = stat.st_size
        start = 0
        end = size - 1
        status = 200
        range_header = self.headers.get("Range", "")
        if range_header.startswith("bytes="):
            try:
                raw_start, _, raw_end = range_header[6:].partition("-")
                start = int(raw_start) if raw_start else 0
                end = int(raw_end) if raw_end else size - 1
                if start < 0 or end < start or start >= size:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.end_headers()
                    return
                end = min(end, size - 1)
                status = 206
            except ValueError:
                start = 0
                end = size - 1
                status = 200
        length = end - start + 1
        content_type = mimetypes.guess_type(path)[0] or "application/octet-stream"
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(length))
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        slow = "slow=1" in split.query
        chunk_size = 32 * 1024 if slow else 256 * 1024
        remaining = length
        try:
            with open(path, "rb") as handle:
                handle.seek(start)
                while remaining > 0:
                    chunk = handle.read(min(chunk_size, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    self.wfile.flush()
                    remaining -= len(chunk)
                    if slow:
                        time.sleep(0.03)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            return


@pytest.fixture()
def http_server(tmp_path: Path):
    handler = functools.partial(RangeRequestHandler, directory=str(tmp_path))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, name="test-http", daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


@pytest.fixture()
def media_server(sample_media: dict[str, Path]):
    directory = sample_media["dir"]
    handler = functools.partial(RangeRequestHandler, directory=str(directory))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, name="test-media-http", daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


@pytest.fixture()
def database(tmp_path: Path) -> Database:
    return Database(tmp_path / "history.sqlite3")


@pytest.fixture()
def direct_media_factory(tools: FFmpegTools):
    def make(url: str, path: Path, *, title: str | None = None) -> MediaInfo:
        probe = tools.probe(path)
        video = probe.video
        audio = probe.audio
        format_info = FormatInfo(
            format_id="direct",
            ext=path.suffix.lstrip(".").lower(),
            width=video.width if video else None,
            height=video.height if video else None,
            fps=video.fps if video else None,
            vcodec=video.codec_name if video else None,
            acodec=audio.codec_name if audio else None,
            filesize=path.stat().st_size,
            tbr=probe.bit_rate,
            abr=audio.bit_rate if audio else None,
            protocol="https",
            format_note="Enlace directo",
            audio_channels=audio.channels if audio else None,
            asr=audio.sample_rate if audio else None,
        )
        return MediaInfo(
            url=url,
            title=title or path.stem,
            platform="Enlace directo",
            duration=probe.duration,
            formats=[format_info],
            is_direct=True,
            direct_url=url,
            extractor="direct",
            media_id=path.stem,
            filename_hint=path.name,
            extra={"content_length": path.stat().st_size},
        )

    return make


@pytest.fixture()
def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])
