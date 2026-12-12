from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from deep_media_downloader.core.errors import ConversionRequiredError, FFprobeError, IntegrityError
from deep_media_downloader.core.ffmpeg_tools import FFmpegTools
from deep_media_downloader.core.integrity import (
    build_metadata_payload,
    file_sha256,
    verify_file,
    write_metadata_json,
)
from deep_media_downloader.core.models import DownloadOptions, FormatInfo, MediaInfo


def _finalize(
    tools: FFmpegTools,
    source: Path,
    output_dir: Path,
    *,
    base_name: str = "Prueba Ñandú",
    mode: str = "video_audio",
    container: str = "mkv",
    allow_conversion: bool = False,
    subtitle_paths: list[Path] | None = None,
    chapters: list[dict] | None = None,
    thumbnail_path: Path | None = None,
):
    staging = output_dir / ".dmd_staging" / "test"
    staging.mkdir(parents=True, exist_ok=True)
    return tools.finalize(
        source,
        output_dir=output_dir,
        base_name=base_name,
        mode=mode,
        container=container,
        allow_conversion=allow_conversion,
        embed_metadata=True,
        metadata={
            "title": "Prueba Ñandú",
            "author": "Autor de prueba",
            "date": "2026-12-02",
            "description": "Descripción de prueba",
            "platform": "Pruebas",
            "url": "https://example.com/video",
        },
        thumbnail_path=thumbnail_path,
        subtitle_paths=subtitle_paths or [],
        chapters=chapters or [],
        staging_dir=staging,
    )


def test_probe_real_media(tools: FFmpegTools, sample_media: dict[str, Path]) -> None:
    probe = tools.probe(sample_media["video_audio"])
    assert probe.has_video and probe.has_audio
    assert probe.video.width == 320
    assert probe.video.height == 240
    assert probe.duration and probe.duration > 1.5
    assert probe.video_codec == "h264"
    assert probe.audio_codec == "aac"
    assert "mp4" in probe.format_name


def test_probe_missing_file_raises(tools: FFmpegTools, tmp_path: Path) -> None:
    with pytest.raises(FFprobeError, match="No existe"):
        tools.probe(tmp_path / "no-existe.mp4")


def test_version(tools: FFmpegTools) -> None:
    assert "ffmpeg version" in tools.version("ffmpeg").lower()
    assert "ffprobe version" in tools.version("ffprobe").lower()


def test_finalize_remux_to_mkv_without_reencoding(
    tools: FFmpegTools, sample_media: dict[str, Path], tmp_path: Path
) -> None:
    output_dir = tmp_path / "salida"
    result = _finalize(tools, sample_media["video_audio"], output_dir)
    assert result.output_path.is_file()
    assert result.output_path.suffix == ".mkv"
    assert result.remuxed and not result.converted
    assert result.probe.has_video and result.probe.has_audio
    assert result.probe.video_codec == "h264"
    assert result.probe.audio_codec == "aac"


def test_finalize_does_not_overwrite(
    tools: FFmpegTools, sample_media: dict[str, Path], tmp_path: Path
) -> None:
    output_dir = tmp_path / "salida"
    first = _finalize(tools, sample_media["video_audio"], output_dir)
    second = _finalize(tools, sample_media["video_audio"], output_dir)
    assert first.output_path != second.output_path
    assert second.output_path.name == f"{first.output_path.stem} (1).mkv"


def test_finalize_audio_extraction(
    tools: FFmpegTools, sample_media: dict[str, Path], tmp_path: Path
) -> None:
    output_dir = tmp_path / "audio"
    result = _finalize(
        tools,
        sample_media["video_audio"],
        output_dir,
        base_name="Solo audio",
        mode="audio",
        container="auto",
    )
    assert result.output_path.suffix == ".m4a"
    assert result.probe.has_audio
    assert not result.probe.has_video
    assert result.probe.audio_codec == "aac"


def test_finalize_video_only(
    tools: FFmpegTools, sample_media: dict[str, Path], tmp_path: Path
) -> None:
    output_dir = tmp_path / "video"
    result = _finalize(
        tools,
        sample_media["video_audio"],
        output_dir,
        base_name="Solo vídeo",
        mode="video",
        container="mkv",
    )
    assert result.probe.has_video
    assert not result.probe.has_audio


def test_finalize_requires_conversion_permission(
    tools: FFmpegTools, sample_media: dict[str, Path], tmp_path: Path
) -> None:
    output_dir = tmp_path / "webm"
    with pytest.raises(ConversionRequiredError):
        _finalize(
            tools,
            sample_media["video_audio"],
            output_dir,
            base_name="WebM",
            mode="video_audio",
            container="webm",
            allow_conversion=False,
        )
    result = _finalize(
        tools,
        sample_media["video_audio"],
        output_dir,
        base_name="WebM",
        mode="video_audio",
        container="webm",
        allow_conversion=True,
    )
    assert result.converted
    assert result.output_path.suffix == ".webm"
    assert result.probe.has_video and result.probe.has_audio


def test_finalize_unicode_output_directory(
    tools: FFmpegTools, sample_media: dict[str, Path], tmp_path: Path
) -> None:
    output_dir = tmp_path / "Ñandú 测试" / "salida"
    result = _finalize(
        tools,
        sample_media["video_audio"],
        output_dir,
        base_name="Película ñandú 测试",
        container="mp4",
    )
    assert result.output_path.is_file()
    assert result.output_path.parent == output_dir
    assert "ñandú" in result.output_path.name


def test_finalize_copies_subtitle_sidecars(
    tools: FFmpegTools, sample_media: dict[str, Path], tmp_path: Path
) -> None:
    output_dir = tmp_path / "subtitulos"
    staging = output_dir / ".dmd_staging" / "test"
    staging.mkdir(parents=True)
    subtitle = staging / "Prueba.srt"
    subtitle.write_text("1\n00:00:00,000 --> 00:00:01,000\nHola\n", encoding="utf-8")
    result = _finalize(
        tools,
        sample_media["video_audio"],
        output_dir,
        subtitle_paths=[subtitle],
    )
    assert (result.output_path.with_suffix(".srt")).is_file()
    assert len(result.sidecars) == 1


def test_finalize_embeds_chapters(
    tools: FFmpegTools, sample_media: dict[str, Path], tmp_path: Path
) -> None:
    output_dir = tmp_path / "capitulos"
    result = _finalize(
        tools,
        sample_media["video_audio"],
        output_dir,
        chapters=[
            {"start_time": 0.0, "end_time": 1.0, "title": "Introducción"},
            {"start_time": 1.0, "end_time": 2.0, "title": "Final"},
        ],
    )
    assert result.output_path.suffix == ".mkv"
    assert len(result.probe.chapters) == 2
    assert result.probe.chapters[0].title == "Introducción"


def test_finalize_embeds_thumbnail(
    tools: FFmpegTools, sample_media: dict[str, Path], tmp_path: Path, ffmpeg_binaries
) -> None:
    ffmpeg, _ = ffmpeg_binaries
    thumbnail = tmp_path / "miniatura.png"
    completed = subprocess.run(
        [
            str(ffmpeg),
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(sample_media["video_audio"]),
            "-frames:v",
            "1",
            str(thumbnail),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )
    assert completed.returncode == 0, completed.stderr
    output_dir = tmp_path / "miniaturas"
    result = _finalize(
        tools,
        sample_media["video_audio"],
        output_dir,
        container="mp4",
        thumbnail_path=thumbnail,
    )
    assert result.output_path.suffix == ".mp4"
    assert any(stream.attached_pic for stream in result.probe.streams) or result.warnings


def test_integrity_verification_and_metadata(
    tools: FFmpegTools, sample_media: dict[str, Path], tmp_path: Path
) -> None:
    output_dir = tmp_path / "integridad"
    result = _finalize(tools, sample_media["video_audio"], output_dir)
    report = verify_file(
        tools,
        result.output_path,
        "video_audio",
        expected_duration=2.0,
        expected_width=320,
        expected_height=240,
    )
    assert report.valid, report.issues
    assert report.video_codec == "h264"
    assert report.audio_codec == "aac"
    assert file_sha256(result.output_path)

    source_probe = tools.probe(sample_media["video_audio"])
    media = MediaInfo(
        url="https://example.com/video",
        title="Prueba Ñandú",
        platform="Pruebas",
        duration=source_probe.duration,
        formats=[
            FormatInfo(
                format_id="direct",
                ext="mp4",
                width=source_probe.video.width,
                height=source_probe.video.height,
                vcodec=source_probe.video_codec,
                acodec=source_probe.audio_codec,
                filesize=sample_media["video_audio"].stat().st_size,
            )
        ],
        is_direct=True,
        direct_url="https://example.com/video",
    )
    payload = build_metadata_payload(
        media=media,
        options=DownloadOptions(mode="video_audio", container="mkv"),
        job_id="job-1",
        output_path=result.output_path,
        report=report,
        selection_summary="prueba",
        converted=result.converted,
        remuxed=result.remuxed,
    )
    json_path = write_metadata_json(result.output_path, payload)
    assert json_path.is_file()
    data = json.loads(json_path.read_text(encoding="utf-8"))
    assert data["application"] == "Deep Media Downloader"
    assert data["job_id"] == "job-1"
    assert data["output"]["verification"]["valid"] is True
    assert len(data["output"]["sha256"]) == 64


def test_quick_verify_rejects_wrong_mode(tools: FFmpegTools, sample_media: dict[str, Path]) -> None:
    with pytest.raises(IntegrityError):
        tools.quick_verify(sample_media["audio_only"], "video")
