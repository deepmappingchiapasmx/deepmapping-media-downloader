from __future__ import annotations

import shutil
import threading
from pathlib import Path

import pytest

from deep_media_downloader.core.ffmpeg_tools import FFmpegTools
from deep_media_downloader.core.library import LibraryService


def test_library_scan_and_cache(
    tools: FFmpegTools,
    database,
    sample_media: dict[str, Path],
    tmp_path: Path,
    monkeypatch,
) -> None:
    library_dir = tmp_path / "biblioteca"
    library_dir.mkdir()
    shutil.copy2(sample_media["video_audio"], library_dir / "vídeo.mp4")
    shutil.copy2(sample_media["audio_only"], library_dir / "audio.m4a")
    shutil.copy2(sample_media["unicode"], library_dir / "Ñandú 测试.mp4")
    service = LibraryService(database, tools)
    progress: list[tuple[int, int, str]] = []
    items, errors = service.scan(library_dir, progress_cb=lambda a, b, c: progress.append((a, b, c)))
    assert not errors
    assert len(items) == 3
    assert progress
    names = {item.name for item in items}
    assert "vídeo.mp4" in names
    assert "audio.m4a" in names
    assert "Ñandú 测试.mp4" in names
    video = next(item for item in items if item.name == "vídeo.mp4")
    assert video.has_video and video.has_audio
    assert video.width == 320 and video.height == 240
    assert video.duration and video.duration > 1
    assert "Vídeo + audio" == video.type_label
    audio = next(item for item in items if item.name == "audio.m4a")
    assert audio.has_audio and not audio.has_video

    def fail_probe(*args, **kwargs):
        raise AssertionError("La segunda exploración debe usar la caché de la biblioteca.")

    monkeypatch.setattr(tools, "probe", fail_probe)
    cached_items, cached_errors = service.scan(library_dir)
    assert not cached_errors
    assert len(cached_items) == 3


def test_library_scan_missing_folder(tools: FFmpegTools, database, tmp_path: Path) -> None:
    service = LibraryService(database, tools)
    with pytest.raises(FileNotFoundError):
        service.scan(tmp_path / "no-existe")


def test_library_scan_cancellation(tools: FFmpegTools, database, sample_media: dict[str, Path], tmp_path: Path) -> None:
    library_dir = tmp_path / "biblioteca"
    library_dir.mkdir()
    shutil.copy2(sample_media["video_audio"], library_dir / "vídeo.mp4")
    event = threading.Event()
    event.set()
    items, errors = LibraryService(database, tools).scan(library_dir, cancel_event=event)
    assert items == []
    assert errors == []
