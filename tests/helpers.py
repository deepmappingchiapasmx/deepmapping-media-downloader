from __future__ import annotations

from pathlib import Path

from deep_media_downloader.core.database import Job
from deep_media_downloader.core.ffmpeg_tools import ProbeResult
from deep_media_downloader.core.models import DownloadOptions, FormatInfo, MediaInfo


def direct_media_from_probe(
    url: str,
    path: Path,
    probe: ProbeResult,
    *,
    title: str | None = None,
) -> MediaInfo:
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


def make_job(
    media: MediaInfo,
    options: DownloadOptions,
    *,
    title: str | None = None,
) -> Job:
    return Job.new(url=media.url, media=media, options=options, title=title)
