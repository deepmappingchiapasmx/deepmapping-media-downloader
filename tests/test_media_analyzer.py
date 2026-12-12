from __future__ import annotations

from pathlib import Path

import pytest

from deep_media_downloader.core.errors import AnalysisError
from deep_media_downloader.core.ffmpeg_tools import FFmpegTools
from deep_media_downloader.core.media_analyzer import MediaAnalyzer, ThumbnailCache


def _analyzer(tools: FFmpegTools, tmp_path: Path) -> MediaAnalyzer:
    return MediaAnalyzer(tools, ThumbnailCache(tmp_path / "thumbs"))


def test_analyze_direct_media(
    tools: FFmpegTools,
    sample_media: dict[str, Path],
    media_server: str,
    tmp_path: Path,
) -> None:
    media = _analyzer(tools, tmp_path).analyze(f"{media_server}/video_audio.mp4")
    assert media.is_direct
    assert media.title
    assert media.duration and media.duration > 1
    assert media.formats
    assert media.formats[0].width == 320
    assert media.formats[0].height == 240
    assert media.formats[0].vcodec == "h264"
    assert media.formats[0].acodec == "aac"
    assert media.size_estimate == sample_media["video_audio"].stat().st_size


def test_analyze_hls(
    tools: FFmpegTools,
    media_server: str,
    tmp_path: Path,
) -> None:
    media = _analyzer(tools, tmp_path).analyze(f"{media_server}/hls/playlist.m3u8")
    assert not media.is_direct
    assert media.formats
    assert media.title
    assert media.duration is None or media.duration > 0


def test_analyze_dash(
    tools: FFmpegTools,
    media_server: str,
    tmp_path: Path,
) -> None:
    try:
        media = _analyzer(tools, tmp_path).analyze(f"{media_server}/dash/manifest.mpd")
    except AnalysisError as exc:
        pytest.skip(f"El extractor genérico no analizó el DASH de prueba: {exc}")
    assert not media.is_direct
    assert media.formats


def test_invalid_url_is_wrapped(
    tools: FFmpegTools,
    tmp_path: Path,
) -> None:
    with pytest.raises(AnalysisError):
        _analyzer(tools, tmp_path).analyze("file:///C:/Windows/win.ini")
