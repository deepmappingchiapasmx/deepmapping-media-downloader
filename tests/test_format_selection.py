from __future__ import annotations

import pytest

from deep_media_downloader.core.errors import AnalysisError, ConversionRequiredError
from deep_media_downloader.core.format_selection import (
    available_qualities,
    container_compatible,
    default_profile_options,
    ensure_downloadable,
    quality_label,
    recommended_container,
    select_tracks,
    valid_formats_for_mode,
)
from deep_media_downloader.core.models import DownloadOptions, FormatInfo, MediaInfo


def _formats() -> list[FormatInfo]:
    return [
        FormatInfo(
            format_id="137",
            ext="mp4",
            width=1920,
            height=1080,
            fps=30,
            vcodec="avc1.640028",
            acodec="none",
            filesize=100_000_000,
            tbr=5000,
        ),
        FormatInfo(
            format_id="136",
            ext="mp4",
            width=1280,
            height=720,
            fps=30,
            vcodec="avc1.4d401f",
            acodec="none",
            filesize=50_000_000,
            tbr=2500,
        ),
        FormatInfo(
            format_id="140",
            ext="m4a",
            acodec="mp4a.40.2",
            abr=128,
            filesize=4_000_000,
        ),
        FormatInfo(
            format_id="22",
            ext="mp4",
            width=1280,
            height=720,
            fps=30,
            vcodec="avc1.4d401f",
            acodec="mp4a.40.2",
            filesize=55_000_000,
            tbr=3000,
        ),
    ]


def _info(**overrides) -> MediaInfo:
    values = {
        "url": "https://example.com/video",
        "title": "Vídeo de prueba",
        "author": "Autor",
        "platform": "Ejemplo",
        "duration": 120,
        "formats": _formats(),
        "media_id": "abc123",
        "webpage_url": "https://example.com/video",
    }
    values.update(overrides)
    return MediaInfo(**values)


def test_codec_aliases_make_mp4_compatible() -> None:
    assert container_compatible("video_audio", "mp4", "avc1.640028", "mp4a.40.2")
    assert recommended_container("avc1", "mp4a", "video_audio") == "mp4"
    assert recommended_container("vp09", "opus", "video_audio") == "webm"
    assert recommended_container("av01", "opus", "video_audio") == "webm"


def test_select_video_audio_prefers_separate_streams() -> None:
    selection = select_tracks(_info(), DownloadOptions(mode="video_audio", container="auto"))
    assert selection.video and selection.video.format_id == "137"
    assert selection.audio and selection.audio.format_id == "140"
    assert selection.uses_separate_streams
    assert selection.resolved_container == "mp4"
    assert not selection.requires_conversion
    assert "137+140" in selection.selector
    assert selection.total_size == 104_000_000


def test_quality_limit_selects_lower_video() -> None:
    selection = select_tracks(_info(), DownloadOptions(mode="video_audio", quality="720", container="mkv"))
    assert selection.video and selection.video.height == 720
    assert selection.audio and selection.audio.format_id == "140"
    assert selection.resolved_container == "mkv"
    assert not selection.requires_conversion


def test_video_only_mode_removes_audio() -> None:
    selection = select_tracks(_info(), DownloadOptions(mode="video", container="auto"))
    assert selection.video and selection.video.format_id == "137"
    assert selection.audio is None
    assert selection.resolved_container == "mp4"
    assert not selection.requires_conversion


def test_audio_only_mode_selects_audio() -> None:
    selection = select_tracks(_info(), DownloadOptions(mode="audio", container="auto"))
    assert selection.audio and selection.audio.format_id == "140"
    assert selection.resolved_container == "m4a"
    assert not selection.requires_conversion


def test_incompatible_container_requires_conversion_and_permission() -> None:
    selection = select_tracks(_info(), DownloadOptions(mode="video_audio", container="webm"))
    assert selection.requires_conversion
    with pytest.raises(ConversionRequiredError):
        ensure_downloadable(selection)
    allowed = DownloadOptions(mode="video_audio", container="webm", allow_conversion=True)
    ensure_downloadable(select_tracks(_info(), allowed))


def test_drm_is_rejected() -> None:
    with pytest.raises(AnalysisError, match="DRM"):
        select_tracks(_info(has_drm=True), DownloadOptions())


def test_direct_media_selection() -> None:
    direct = _info(
        is_direct=True,
        direct_url="https://example.com/video.mp4",
        formats=[
            FormatInfo(
                format_id="direct",
                ext="mp4",
                width=640,
                height=360,
                vcodec="h264",
                acodec="aac",
                filesize=1_000_000,
            )
        ],
    )
    selection = select_tracks(direct, DownloadOptions(mode="video_audio", container="auto"))
    assert selection.combined is not None
    assert selection.native_ext == "mp4"
    assert selection.resolved_container == "mp4"
    assert not selection.requires_conversion


def test_direct_video_only_cannot_be_used_as_audio() -> None:
    direct = _info(
        is_direct=True,
        formats=[
            FormatInfo(format_id="direct", ext="mp4", width=640, height=360, vcodec="h264", acodec="none")
        ],
    )
    with pytest.raises(AnalysisError, match="audio"):
        select_tracks(direct, DownloadOptions(mode="audio", container="auto"))


def test_quality_options_and_labels() -> None:
    options = available_qualities(_info(), "video_audio")
    assert options[0] == ("auto", "AUTO / original")
    assert ("1080", "1080p") in options
    assert ("720", "720p") in options
    assert quality_label("1080") == "1080p"
    assert quality_label("audio:320") == "320 kbps"
    assert quality_label("auto") == "AUTO"


def test_valid_formats_and_profiles() -> None:
    assert "mkv" in valid_formats_for_mode("video_audio")
    assert "flac" in valid_formats_for_mode("audio")
    assert default_profile_options("universal")["container"] == "mp4"
    assert default_profile_options("vj")["mode"] == "video"
    assert default_profile_options("archive")["download_subtitles"] is True
