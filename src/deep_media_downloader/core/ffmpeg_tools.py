from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable

from deep_media_downloader import __version__
from deep_media_downloader.core.errors import (
    ConversionRequiredError,
    DownloadCancelled,
    FFmpegError,
    FFprobeError,
    IntegrityError,
)
from deep_media_downloader.core.engine import BROWSER_USER_AGENT
from deep_media_downloader.core.format_selection import container_compatible, recommended_container
from deep_media_downloader.core.logging_setup import get_logger
from deep_media_downloader.core.models import human_duration, human_size
from deep_media_downloader.core.naming import unique_path

logger = get_logger("ffmpeg")

CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0
# Contenedores de audio que admiten carátula incrustada.
AUDIO_COVER_CONTAINERS = {"m4a", "mp3", "flac"}
ProgressCallback = Callable[[float], None]


def _fps(value: str | None) -> float | None:
    if not value or value in {"0/0", "N/A"}:
        return None
    try:
        if "/" in value:
            numerator, denominator = value.split("/", 1)
            denominator_value = float(denominator)
            return float(numerator) / denominator_value if denominator_value else None
        return float(value)
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def _safe_int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _safe_float(value: Any) -> float | None:
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError):
        return None


def _clean_text(value: str | None, limit: int = 4000) -> str:
    if not value:
        return ""
    text = value.replace("\x00", "").strip()
    if len(text) > limit:
        text = text[: limit - 1] + "…"
    return text


@dataclass(slots=True)
class FFprobeStream:
    index: int
    codec_type: str
    codec_name: str = ""
    codec_long_name: str = ""
    width: int | None = None
    height: int | None = None
    fps: float | None = None
    bit_rate: int | None = None
    channels: int | None = None
    sample_rate: int | None = None
    pix_fmt: str = ""
    color_primaries: str = ""
    color_transfer: str = ""
    color_space: str = ""
    attached_pic: bool = False
    tags: dict[str, str] = field(default_factory=dict)

    @property
    def is_video(self) -> bool:
        return self.codec_type == "video" and not self.attached_pic

    @property
    def is_audio(self) -> bool:
        return self.codec_type == "audio"

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "FFprobeStream":
        disposition = data.get("disposition") or {}
        return cls(
            index=_safe_int(data.get("index")) or 0,
            codec_type=str(data.get("codec_type", "")),
            codec_name=str(data.get("codec_name", "")),
            codec_long_name=str(data.get("codec_long_name", "")),
            width=_safe_int(data.get("width")),
            height=_safe_int(data.get("height")),
            fps=_fps(data.get("avg_frame_rate") or data.get("r_frame_rate")),
            bit_rate=_safe_int(data.get("bit_rate")),
            channels=_safe_int(data.get("channels")),
            sample_rate=_safe_int(data.get("sample_rate")),
            pix_fmt=str(data.get("pix_fmt", "")),
            color_primaries=str(data.get("color_primaries", "")),
            color_transfer=str(data.get("color_transfer", "")),
            color_space=str(data.get("color_space", "")),
            attached_pic=bool(disposition.get("attached_pic")),
            tags={str(k): str(v) for k, v in (data.get("tags") or {}).items()},
        )


@dataclass(slots=True)
class FFprobeChapter:
    start: float
    end: float
    title: str


@dataclass(slots=True)
class ProbeResult:
    path: str
    format_name: str = ""
    format_long_name: str = ""
    duration: float | None = None
    size: int | None = None
    bit_rate: int | None = None
    tags: dict[str, str] = field(default_factory=dict)
    streams: list[FFprobeStream] = field(default_factory=list)
    chapters: list[FFprobeChapter] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def video_streams(self) -> list[FFprobeStream]:
        return [stream for stream in self.streams if stream.is_video]

    @property
    def audio_streams(self) -> list[FFprobeStream]:
        return [stream for stream in self.streams if stream.is_audio]

    @property
    def has_video(self) -> bool:
        return bool(self.video_streams)

    @property
    def has_audio(self) -> bool:
        return bool(self.audio_streams)

    @property
    def video(self) -> FFprobeStream | None:
        return self.video_streams[0] if self.video_streams else None

    @property
    def audio(self) -> FFprobeStream | None:
        return self.audio_streams[0] if self.audio_streams else None

    @property
    def video_codec(self) -> str:
        return self.video.codec_name if self.video else ""

    @property
    def audio_codec(self) -> str:
        return self.audio.codec_name if self.audio else ""

    @property
    def resolution(self) -> str:
        video = self.video
        if video and video.width and video.height:
            return f"{video.width}×{video.height}"
        return "—"

    @property
    def fps_label(self) -> str:
        video = self.video
        if not video or not video.fps:
            return "—"
        return f"{video.fps:.2f}".rstrip("0").rstrip(".") + " fps"

    def summary(self) -> str:
        parts = [self.resolution]
        if self.video and self.video.fps:
            parts.append(self.fps_label)
        if self.video_codec:
            parts.append(self.video_codec.upper())
        if self.audio_codec:
            parts.append(self.audio_codec.upper())
        if self.duration:
            parts.append(human_duration(self.duration))
        return " · ".join(parts)


@dataclass(slots=True)
class FFmpegRunResult:
    returncode: int
    stderr: str
    elapsed: float


@dataclass(slots=True)
class FinalizeResult:
    output_path: Path
    probe: ProbeResult
    converted: bool
    remuxed: bool
    warnings: list[str] = field(default_factory=list)
    sidecars: list[Path] = field(default_factory=list)


class FFmpegTools:
    def __init__(self, ffmpeg: Path | str | None, ffprobe: Path | str | None):
        self.ffmpeg = Path(ffmpeg) if ffmpeg else None
        self.ffprobe = Path(ffprobe) if ffprobe else None

    @property
    def available(self) -> bool:
        return bool(self.ffmpeg and self.ffmpeg.is_file() and self.ffprobe and self.ffprobe.is_file())

    def require(self) -> None:
        if not self.ffmpeg or not self.ffmpeg.is_file():
            raise FFmpegError("FFmpeg no está disponible. Revisa Sistema y dependencias.")
        if not self.ffprobe or not self.ffprobe.is_file():
            raise FFmpegError("FFprobe no está disponible. Revisa Sistema y dependencias.")

    def _command(self, tool: Path, args: Iterable[str]) -> list[str]:
        # FFprobe no admite -nostdin; FFmpeg se construye aparte en _run_ffmpeg.
        return [str(tool), "-hide_banner", *[str(item) for item in args]]

    def version(self, tool: str = "ffmpeg") -> str:
        executable = self.ffmpeg if tool == "ffmpeg" else self.ffprobe
        if not executable or not executable.is_file():
            return "No disponible"
        try:
            completed = subprocess.run(
                [str(executable), "-version"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=15,
                creationflags=CREATE_NO_WINDOW,
            )
            first = (completed.stdout or completed.stderr or "").splitlines()
            return first[0].strip() if first else "No disponible"
        except (OSError, subprocess.SubprocessError):
            return "No disponible"

    def _capture(
        self,
        command: list[str],
        *,
        timeout: float | None,
        cancel_event: threading.Event | None = None,
    ) -> tuple[str, str, int]:
        process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=CREATE_NO_WINDOW,
        )
        started = time.monotonic()
        while True:
            try:
                stdout, stderr = process.communicate(timeout=0.2)
                return stdout or "", stderr or "", process.returncode
            except subprocess.TimeoutExpired:
                if cancel_event is not None and cancel_event.is_set():
                    process.kill()
                    process.communicate()
                    raise DownloadCancelled("Procesamiento cancelado por el usuario.")
                if timeout is not None and time.monotonic() - started > timeout:
                    process.kill()
                    process.communicate()
                    raise FFmpegError(f"El proceso superó el tiempo máximo de {timeout:.0f} s.")
            except Exception:
                process.kill()
                process.communicate()
                raise

    def probe(
        self,
        path: Path | str,
        *,
        timeout: float = 90,
        cancel_event: threading.Event | None = None,
        remote: bool | None = None,
        headers: dict[str, str] | None = None,
    ) -> ProbeResult:
        self.require()
        target = str(path)
        is_remote = remote if remote is not None else target.lower().startswith(("http://", "https://"))
        args: list[str] = [
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            "-show_chapters",
        ]
        if is_remote:
            extra = dict(headers or {})
            user_agent = extra.pop("User-Agent", None) or BROWSER_USER_AGENT
            args += ["-user_agent", user_agent, "-rw_timeout", "15000000"]
            if extra:
                args += ["-headers", "".join(f"{key}: {value}\r\n" for key, value in extra.items())]
        else:
            local = Path(target)
            if not local.exists():
                raise FFprobeError(f"No existe el archivo que se quiere analizar: {local.name}")
        args.append(target)
        command = self._command(self.ffprobe or Path("ffprobe"), args)
        try:
            stdout, stderr, returncode = self._capture(command, timeout=timeout, cancel_event=cancel_event)
        except subprocess.SubprocessError as exc:
            raise FFprobeError(f"No se pudo ejecutar FFprobe: {exc}") from exc
        if returncode != 0:
            detail = _clean_text(stderr or stdout, 1200)
            raise FFprobeError(f"FFprobe no pudo leer el contenido. {detail}")
        try:
            data = json.loads(stdout)
        except json.JSONDecodeError as exc:
            raise FFprobeError("FFprobe devolvió una respuesta no válida.") from exc
        fmt = data.get("format") or {}
        streams = [FFprobeStream.from_dict(item) for item in (data.get("streams") or [])]
        chapters: list[FFprobeChapter] = []
        for item in data.get("chapters") or []:
            start = _safe_float(item.get("start_time")) or 0.0
            end = _safe_float(item.get("end_time")) or start
            tags = item.get("tags") or {}
            chapters.append(FFprobeChapter(start=start, end=end, title=str(tags.get("title", ""))))
        duration = _safe_float(fmt.get("duration"))
        if duration is None:
            durations = [_safe_float(stream.get("duration")) for stream in (data.get("streams") or [])]
            valid = [value for value in durations if value and value > 0]
            duration = max(valid) if valid else None
        size = _safe_int(fmt.get("size"))
        if size is None and not is_remote:
            try:
                size = Path(target).stat().st_size
            except OSError:
                size = None
        return ProbeResult(
            path=target,
            format_name=str(fmt.get("format_name", "")),
            format_long_name=str(fmt.get("format_long_name", "")),
            duration=duration,
            size=size,
            bit_rate=_safe_int(fmt.get("bit_rate")),
            tags={str(k): str(v) for k, v in (fmt.get("tags") or {}).items()},
            streams=streams,
            chapters=chapters,
            raw=data,
        )

    def _run_ffmpeg(
        self,
        args: list[str],
        *,
        cancel_event: threading.Event | None = None,
        progress_cb: ProgressCallback | None = None,
        total_duration: float | None = None,
        timeout: float | None = None,
    ) -> FFmpegRunResult:
        self.require()
        command = [str(self.ffmpeg), "-hide_banner", "-nostdin", "-y", *args]
        logger.info("FFmpeg: %s", " ".join(command[:12]) + ("…" if len(command) > 12 else ""))
        process = subprocess.Popen(
            command,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=CREATE_NO_WINDOW,
        )
        lines: list[str] = []
        lock = threading.Lock()
        started = time.monotonic()

        def reader() -> None:
            assert process.stderr is not None
            for line in process.stderr:
                with lock:
                    lines.append(line)
                    if len(lines) > 500:
                        del lines[:250]
                match = re.search(r"out_time_us=(\d+)", line)
                if match and progress_cb and total_duration and total_duration > 0:
                    seconds = int(match.group(1)) / 1_000_000
                    progress_cb(max(0.0, min(0.99, seconds / total_duration)))
                elif "progress=end" in line and progress_cb:
                    progress_cb(1.0)

        thread = threading.Thread(target=reader, name="ffmpeg-stderr", daemon=True)
        thread.start()
        try:
            while process.poll() is None:
                if cancel_event is not None and cancel_event.is_set():
                    process.terminate()
                    try:
                        process.wait(timeout=4)
                    except subprocess.TimeoutExpired:
                        process.kill()
                    raise DownloadCancelled("Procesamiento cancelado por el usuario.")
                if timeout is not None and time.monotonic() - started > timeout:
                    process.kill()
                    raise FFmpegError(f"FFmpeg superó el tiempo máximo de {timeout:.0f} s.")
                time.sleep(0.12)
        finally:
            thread.join(timeout=3)
            if process.poll() is None:
                process.kill()
                process.wait()
        stderr = "".join(lines)
        elapsed = time.monotonic() - started
        if process.returncode != 0:
            detail = _clean_text(stderr, 1800)
            raise FFmpegError(f"FFmpeg terminó con código {process.returncode}. {detail}")
        if progress_cb:
            progress_cb(1.0)
        return FFmpegRunResult(process.returncode, stderr, elapsed)

    def _audio_extension(self, codec: str, source_ext: str, container: str) -> str:
        if container != "auto":
            return container
        codec = (codec or "").lower()
        if codec in {"aac", "mp4a", "alac"}:
            return "m4a"
        if codec in {"opus"}:
            return "opus"
        if codec in {"vorbis"}:
            return "ogg"
        if codec in {"mp3"}:
            return "mp3"
        if codec in {"flac"}:
            return "flac"
        if codec.startswith("pcm") or codec in {"adpcm_ms", "adpcm_ima_wav"}:
            return "wav"
        ext = (source_ext or "").lower().lstrip(".")
        if ext in {"m4a", "aac", "opus", "ogg", "oga", "mp3", "flac", "wav"}:
            return ext
        return "m4a"

    def _target_extension(self, mode: str, container: str, probe: ProbeResult, source: Path) -> str:
        if mode == "audio":
            return self._audio_extension(probe.audio_codec, source.suffix, container)
        if container != "auto":
            return container
        return recommended_container(probe.video_codec, probe.audio_codec, mode)

    def _video_codec_args(self, container: str) -> list[str]:
        if container == "webm":
            return ["-c:v:0", "libvpx-vp9", "-crf", "30", "-b:v", "0", "-row-mt", "1"]
        if container == "avi":
            return ["-c:v:0", "mpeg4", "-q:v", "3", "-pix_fmt", "yuv420p"]
        if container == "mxf":
            return ["-c:v:0", "dnxhd", "-b:v", "185M", "-pix_fmt", "yuv422p"]
        return ["-c:v:0", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p"]

    def _audio_codec_args(self, container: str) -> list[str]:
        if container in {"m4a", "aac", "mp4", "mov", "ts", "avi"}:
            return ["-c:a:0", "aac", "-b:a", "256k"]
        if container in {"opus", "ogg", "webm"}:
            return ["-c:a:0", "libopus", "-b:a", "160k"]
        if container == "mp3":
            return ["-c:a:0", "libmp3lame", "-b:a", "320k"]
        if container == "flac":
            return ["-c:a:0", "flac", "-compression_level", "5"]
        if container == "wav":
            return ["-c:a:0", "pcm_s24le"]
        if container == "mxf":
            return ["-c:a:0", "pcm_s24le"]
        return ["-c:a:0", "aac", "-b:a", "256k"]

    def _chapter_file(self, chapters: list[dict[str, Any]], directory: Path) -> Path | None:
        entries: list[str] = []
        for index, chapter in enumerate(chapters):
            try:
                start = float(chapter.get("start_time", 0))
                end = float(chapter.get("end_time", start))
            except (TypeError, ValueError):
                continue
            title = _clean_text(str(chapter.get("title", "")), 500)
            if end <= start:
                continue
            entries.append(f"[CHAPTER]\nTIMEBASE=1/1000\nSTART={int(start * 1000)}\nEND={int(end * 1000)}\ntitle={title}\n")
        if not entries:
            return None
        path = directory / "chapters.txt"
        path.write_text(";FFMETADATA1\n" + "\n".join(entries), encoding="utf-8")
        return path

    def _metadata_args(self, metadata: dict[str, str]) -> list[str]:
        args: list[str] = []
        mapping = {
            "title": "title",
            "author": "artist",
            "date": "date",
            "description": "description",
            "platform": "comment",
            "url": "comment",
        }
        grouped: dict[str, list[str]] = {}
        for source, target in mapping.items():
            value = _clean_text(metadata.get(source, ""), 3500)
            if value:
                grouped.setdefault(target, []).append(value)
        for target, values in grouped.items():
            args += ["-metadata", f"{target}={' · '.join(dict.fromkeys(values))}"]
        return args

    def finalize(
        self,
        input_path: Path,
        *,
        output_dir: Path,
        base_name: str,
        mode: str,
        container: str,
        allow_conversion: bool,
        embed_metadata: bool,
        metadata: dict[str, str],
        thumbnail_path: Path | None,
        subtitle_paths: list[Path],
        chapters: list[dict[str, Any]],
        staging_dir: Path,
        cancel_event: threading.Event | None = None,
        progress_cb: ProgressCallback | None = None,
    ) -> FinalizeResult:
        self.require()
        source_probe = self.probe(input_path, timeout=120, cancel_event=cancel_event)
        if mode in {"video_audio", "video"} and not source_probe.has_video:
            raise IntegrityError("El archivo descargado no contiene una pista de vídeo.")
        if mode in {"video_audio", "audio"} and not source_probe.has_audio:
            raise IntegrityError("El archivo descargado no contiene una pista de audio.")
        target_ext = self._target_extension(mode, container, source_probe, input_path)
        target_container = target_ext.lower()
        copy_video = mode != "audio" and container_compatible(
            "video", target_container, source_probe.video_codec, None
        )
        copy_audio = mode != "video" and container_compatible(
            "audio", target_container, None, source_probe.audio_codec
        )
        if mode == "video_audio":
            copy_video = container_compatible(
                "video_audio", target_container, source_probe.video_codec, source_probe.audio_codec
            )
            copy_audio = copy_video
        if target_container == "mkv":
            copy_video = mode != "audio"
            copy_audio = mode != "video"
        if target_container in {"auto", ""}:
            copy_video = mode != "audio"
            copy_audio = mode != "video"
        if (not copy_video and mode != "audio") or (not copy_audio and mode != "video"):
            if not allow_conversion:
                raise ConversionRequiredError(
                    f"El contenedor {target_ext.upper()} no admite los códecs originales "
                    f"({source_probe.video_codec or 'sin vídeo'} / {source_probe.audio_codec or 'sin audio'})."
                )
        converted = (not copy_video and mode != "audio") or (not copy_audio and mode != "video")
        warnings: list[str] = []
        if converted:
            warnings.append("El archivo final se ha recodificado para cumplir el contenedor elegido.")
        if source_probe.duration is None:
            warnings.append("FFprobe no informó de la duración del archivo.")

        staging_dir.mkdir(parents=True, exist_ok=True)
        temp_output = staging_dir / f"final-{os.getpid()}-{int(time.time() * 1000)}.{target_ext}"
        chapters_file = self._chapter_file(chapters, staging_dir) if chapters and target_container in {"mkv", "mp4", "mov"} else None
        cover_containers = {"mp4", "mov", "mkv"} if mode != "audio" else AUDIO_COVER_CONTAINERS
        thumbnail_used = bool(
            thumbnail_path and thumbnail_path.is_file() and target_container in cover_containers
        )
        if thumbnail_path and thumbnail_path.is_file() and not thumbnail_used:
            warnings.append("La miniatura no se incrustó porque el contenedor elegido no lo admite.")

        def build_args(use_thumbnail: bool, use_chapters: bool) -> list[str]:
            args: list[str] = ["-i", str(input_path)]
            thumb_index: int | None = None
            chapter_index: int | None = None
            if use_thumbnail and thumbnail_path and thumbnail_path.is_file():
                thumb_index = 1
                args += ["-i", str(thumbnail_path)]
            if use_chapters and chapters_file and chapters_file.is_file():
                chapter_index = (2 if thumb_index else 1)
                args += ["-i", str(chapters_file)]
            if mode != "audio":
                args += ["-map", "0:v:0"]
            if mode != "video":
                args += ["-map", "0:a:0"]
            if thumb_index is not None:
                # En vídeo la portada es la segunda pista de vídeo; en audio, la única.
                cover = "v:1" if mode != "audio" else "v:0"
                args += ["-map", f"{thumb_index}:v:0", f"-c:{cover}", "mjpeg", f"-disposition:{cover}", "attached_pic"]
                if mode == "audio" and target_container == "mp3":
                    args += ["-id3v2_version", "3"]
            if mode != "audio":
                if copy_video:
                    args += ["-c:v:0", "copy"]
                else:
                    args += self._video_codec_args(target_container)
            if mode != "video":
                if copy_audio:
                    args += ["-c:a:0", "copy"]
                else:
                    args += self._audio_codec_args(target_container)
            if mode == "video":
                args += ["-an"]
            if mode == "audio" and thumb_index is None:
                args += ["-vn"]
            args += ["-map_metadata", "0"]
            if chapter_index is not None:
                args += ["-map_chapters", str(chapter_index)]
            if embed_metadata:
                args += self._metadata_args(metadata)
            if target_container in {"mp4", "mov"}:
                args += ["-movflags", "+faststart"]
            if target_container == "aac":
                args += ["-f", "adts"]
            elif target_container == "opus":
                args += ["-f", "ogg"]
            args += ["-progress", "pipe:2", "-nostats", str(temp_output)]
            return args

        def run_with_fallback() -> None:
            try:
                self._run_ffmpeg(
                    build_args(thumbnail_used, chapters_file is not None),
                    cancel_event=cancel_event,
                    progress_cb=progress_cb,
                    total_duration=source_probe.duration,
                )
            except FFmpegError:
                if not thumbnail_used and chapters_file is None:
                    raise
                fallback_warnings: list[str] = []
                if thumbnail_used:
                    fallback_warnings.append("No se pudo incrustar la miniatura; se conservó el resto del archivo.")
                if chapters_file is not None:
                    fallback_warnings.append("No se pudieron incrustar los capítulos; se conservó el resto del archivo.")
                temp_output.unlink(missing_ok=True)
                self._run_ffmpeg(
                    build_args(False, False),
                    cancel_event=cancel_event,
                    progress_cb=progress_cb,
                    total_duration=source_probe.duration,
                )
                warnings.extend(fallback_warnings)

        try:
            run_with_fallback()
            if not temp_output.exists() or temp_output.stat().st_size == 0:
                raise IntegrityError("FFmpeg no generó un archivo de salida válido.")
            output_probe = self.probe(temp_output, timeout=120, cancel_event=cancel_event)
            self._verify_probe(source_probe, output_probe, mode)
            output_dir.mkdir(parents=True, exist_ok=True)
            final_path = unique_path(output_dir, base_name, target_ext)
            shutil.move(str(temp_output), str(final_path))
            sidecars = self._copy_sidecars(subtitle_paths, final_path, input_path.stem)
            return FinalizeResult(
                output_path=final_path,
                probe=output_probe,
                converted=converted,
                remuxed=not converted,
                warnings=warnings,
                sidecars=sidecars,
            )
        except Exception:
            temp_output.unlink(missing_ok=True)
            raise

    def _copy_sidecars(self, subtitle_paths: list[Path], final_path: Path, source_stem: str) -> list[Path]:
        """Copia subtítulos junto al archivo final conservando el idioma.

        En staging se llaman ``<job>.<idioma>.<ext>``; el resultado es
        ``<nombre final>.<idioma>.<ext>``. Antes se descartaba el idioma y solo
        sobrevivía el primer subtítulo.
        """
        copied: list[Path] = []
        for source in subtitle_paths:
            if not source.is_file():
                continue
            name = source.name
            if source_stem and name.startswith(source_stem + "."):
                suffix = name[len(source_stem):]
            elif "." in name:
                suffix = name[name.index("."):]
            else:
                suffix = source.suffix
            target = final_path.with_name(final_path.stem + suffix)
            if target.exists():
                continue
            shutil.copy2(source, target)
            copied.append(target)
        return copied

    def _verify_probe(self, source: ProbeResult, output: ProbeResult, mode: str) -> None:
        if output.size is not None and output.size <= 0:
            raise IntegrityError("El archivo final está vacío.")
        if not output.format_name:
            raise IntegrityError("FFprobe no reconoce un contenedor válido en el archivo final.")
        if mode in {"video_audio", "video"} and not output.has_video:
            raise IntegrityError("El archivo final no contiene la pista de vídeo requerida.")
        if mode in {"video_audio", "audio"} and not output.has_audio:
            raise IntegrityError("El archivo final no contiene la pista de audio requerida.")
        if mode == "video" and output.has_audio:
            raise IntegrityError("El archivo final de solo vídeo contiene una pista de audio.")
        if mode == "audio" and output.has_video:
            raise IntegrityError("El archivo final de solo audio contiene una pista de vídeo.")
        if source.duration and output.duration:
            tolerance = max(2.0, source.duration * 0.02)
            if abs(source.duration - output.duration) > tolerance:
                raise IntegrityError(
                    f"La duración final ({human_duration(output.duration)}) no coincide con la original "
                    f"({human_duration(source.duration)})."
                )
        if output.video and output.video.width and source.video and source.video.width:
            if (output.video.width, output.video.height) != (source.video.width, source.video.height):
                logger.warning(
                    "La resolución final %sx%s difiere de la original %sx%s",
                    output.video.width,
                    output.video.height,
                    source.video.width,
                    source.video.height,
                )
        if output.size and source.size:
            logger.info(
                "Verificado: %s (%s) a partir de %s (%s)",
                Path(output.path).name,
                human_size(output.size),
                Path(source.path).name,
                human_size(source.size),
            )

    def quick_verify(self, path: Path, mode: str) -> ProbeResult:
        probe = self.probe(path)
        if mode in {"video_audio", "video"} and not probe.has_video:
            raise IntegrityError("Falta la pista de vídeo.")
        if mode in {"video_audio", "audio"} and not probe.has_audio:
            raise IntegrityError("Falta la pista de audio.")
        if mode == "video" and probe.has_audio:
            raise IntegrityError("El archivo de solo vídeo contiene audio.")
        if mode == "audio" and probe.has_video:
            raise IntegrityError("El archivo de solo audio contiene vídeo.")
        return probe

    def finalize_image_sequence(
        self,
        input_path: Path,
        *,
        output_dir: Path,
        base_name: str,
        fps: int = 24,
        fmt: str = "png",
        cancel_event: threading.Event | None = None,
        progress_cb: ProgressCallback | None = None,
    ) -> dict[str, Any]:
        """Extrae una secuencia de imágenes desde un video para Blender VSE.

        Devuelve un dict con la carpeta de la secuencia, el patrón de nombres,
        el número de frames y el FPS.
        """
        self.require()
        if fmt not in {"png", "jpg", "exr", "tiff", "dpx"}:
            fmt = "png"

        seq_dir = output_dir / f"{base_name}_sequence"
        seq_dir.mkdir(parents=True, exist_ok=True)
        pattern = str(seq_dir / f"frame_%06d.{fmt}")

        source_probe = self.probe(input_path, timeout=120, cancel_event=cancel_event)
        total_duration = source_probe.duration or 0

        command = [
            str(self.ffmpeg),
            "-hide_banner",
            "-nostdin",
            "-y",
            "-i", str(input_path),
            "-vf", f"fps={fps}",
            "-start_number", "0",
            pattern,
        ]

        self._run_ffmpeg(
            command,
            cancel_event=cancel_event,
            progress_cb=progress_cb,
            total_duration=total_duration,
            timeout=300,
        )

        frames = sorted(seq_dir.iterdir())
        if not frames:
            raise IntegrityError("FFmpeg no generó frames de imagen.")

        return {
            "sequence_dir": seq_dir,
            "pattern": f"frame_%06d.{fmt}",
            "fps": fps,
            "frame_count": len(frames),
            "source": input_path,
            "duration": source_probe.duration,
            "resolution": source_probe.resolution,
        }
