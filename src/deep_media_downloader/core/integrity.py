from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from deep_media_downloader import __version__
from deep_media_downloader.core.errors import IntegrityError
from deep_media_downloader.core.ffmpeg_tools import FFmpegTools, ProbeResult
from deep_media_downloader.core.models import DownloadOptions, MediaInfo
from deep_media_downloader.core.security import redact_url


@dataclass(slots=True)
class VerificationReport:
    path: str
    valid: bool
    container: str
    duration: float | None
    size: int | None
    video_codec: str
    audio_codec: str
    width: int | None
    height: int | None
    fps: float | None
    has_video: bool
    has_audio: bool
    issues: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "valid": self.valid,
            "container": self.container,
            "duration": self.duration,
            "size": self.size,
            "video_codec": self.video_codec,
            "audio_codec": self.audio_codec,
            "width": self.width,
            "height": self.height,
            "fps": self.fps,
            "has_video": self.has_video,
            "has_audio": self.has_audio,
            "issues": self.issues,
            "warnings": self.warnings,
        }


def verify_file(
    tools: FFmpegTools,
    path: Path,
    mode: str,
    *,
    expected_duration: float | None = None,
    expected_width: int | None = None,
    expected_height: int | None = None,
) -> VerificationReport:
    probe = tools.probe(path, timeout=180)
    issues: list[str] = []
    warnings: list[str] = []
    if not probe.format_name:
        issues.append("FFprobe no reconoce un contenedor válido.")
    if not path.is_file() or path.stat().st_size <= 0:
        issues.append("El archivo final está vacío.")
    if mode in {"video_audio", "video"} and not probe.has_video:
        issues.append("Falta la pista de vídeo requerida.")
    if mode in {"video_audio", "audio"} and not probe.has_audio:
        issues.append("Falta la pista de audio requerida.")
    if mode == "video" and probe.has_audio:
        issues.append("El archivo de solo vídeo contiene una pista de audio.")
    if mode == "audio" and probe.has_video:
        issues.append("El archivo de solo audio contiene una pista de vídeo.")
    if expected_duration and probe.duration:
        tolerance = max(2.0, expected_duration * 0.02)
        if abs(expected_duration - probe.duration) > tolerance:
            issues.append("La duración final no coincide con la esperada.")
    if expected_width and expected_height and probe.video:
        if (probe.video.width, probe.video.height) != (expected_width, expected_height):
            warnings.append("La resolución final difiere de la resolución original.")
    if probe.video and not probe.video.codec_name:
        issues.append("FFprobe no pudo identificar el códec de vídeo.")
    if probe.audio and not probe.audio.codec_name:
        issues.append("FFprobe no pudo identificar el códec de audio.")
    return VerificationReport(
        path=str(path),
        valid=not issues,
        container=probe.format_name,
        duration=probe.duration,
        size=probe.size if probe.size is not None else path.stat().st_size,
        video_codec=probe.video_codec,
        audio_codec=probe.audio_codec,
        width=probe.video.width if probe.video else None,
        height=probe.video.height if probe.video else None,
        fps=probe.video.fps if probe.video else None,
        has_video=probe.has_video,
        has_audio=probe.has_audio,
        issues=issues,
        warnings=warnings,
    )


def file_sha256(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def build_metadata_payload(
    *,
    media: MediaInfo,
    options: DownloadOptions,
    job_id: str,
    output_path: Path,
    report: VerificationReport,
    selection_summary: str = "",
    converted: bool = False,
    remuxed: bool = True,
    warnings: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "application": "Deep Media Downloader",
        "application_version": __version__,
        "exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "job_id": job_id,
        "source": {
            "title": media.title,
            "author": media.author,
            "platform": media.platform,
            "description": media.description,
            "duration": media.duration,
            "upload_date": media.date_label,
            "webpage_url": redact_url(media.webpage_url or media.url),
            "thumbnail_url": redact_url(media.thumbnail_url) if media.thumbnail_url else "",
            "subtitles": media.subtitles,
            "chapters": media.chapters,
            "extractor": media.extractor,
            "media_id": media.media_id,
        },
        "selection": {
            "mode": options.mode,
            "profile": options.profile,
            "quality": options.quality,
            "container": options.container,
            "summary": selection_summary,
        },
        "output": {
            "path": str(output_path),
            "filename": output_path.name,
            "size": output_path.stat().st_size if output_path.exists() else report.size,
            "sha256": file_sha256(output_path) if output_path.exists() else "",
            "converted": converted,
            "remuxed": remuxed,
            "verification": report.to_dict(),
            "warnings": warnings or [],
        },
        "formats": [item.to_dict() for item in media.formats],
    }


def write_metadata_json(output_path: Path, payload: dict[str, Any]) -> Path:
    target = output_path.with_name(output_path.stem + ".info.json")
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return target


def assert_verified(report: VerificationReport) -> None:
    if not report.valid:
        raise IntegrityError(" ".join(report.issues) or "La verificación de integridad falló.")
