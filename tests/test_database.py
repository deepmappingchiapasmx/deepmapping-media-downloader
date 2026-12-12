from __future__ import annotations

from pathlib import Path

import pytest

from deep_media_downloader.core.database import Database, Job, make_duplicate_key
from deep_media_downloader.core.errors import DuplicateDownloadError
from deep_media_downloader.core.models import DownloadOptions, FormatInfo, MediaInfo


def _media(url: str = "https://example.com/video") -> MediaInfo:
    return MediaInfo(
        url=url,
        title="Vídeo de prueba",
        platform="Ejemplo",
        duration=10,
        formats=[FormatInfo(format_id="1", ext="mp4", width=320, height=240, vcodec="h264", acodec="aac")],
        media_id="id1",
    )


def _job(tmp_path: Path, **options) -> Job:
    values = {
        "mode": "video_audio",
        "profile": "original",
        "quality": "auto",
        "container": "auto",
        "output_dir": str(tmp_path / "out"),
        "filename_template": "{title}",
    }
    values.update(options)
    return Job.new(url="https://example.com/video", media=_media(), options=DownloadOptions(**values))


def test_job_roundtrip_and_persistence(tmp_path: Path) -> None:
    path = tmp_path / "db.sqlite3"
    database = Database(path)
    job = _job(tmp_path)
    database.add_job(job)
    loaded = database.get_job(job.id)
    assert loaded is not None
    assert loaded.title == "Vídeo de prueba"
    assert loaded.options().mode == "video_audio"
    assert loaded.media() is not None
    reopened = Database(path)
    assert reopened.get_job(job.id).id == job.id


def test_update_job_and_counts(tmp_path: Path) -> None:
    database = Database(tmp_path / "db.sqlite3")
    job = _job(tmp_path)
    database.add_job(job)
    database.update_job(job.id, status="downloading", progress=42.5, speed=1024.0, eta=12)
    loaded = database.get_job(job.id)
    assert loaded.status == "downloading"
    assert loaded.progress == pytest.approx(42.5)
    assert loaded.speed == pytest.approx(1024.0)
    assert database.counts()["downloading"] == 1
    database.update_job(job.id, status="completed", progress=100.0, file_path=str(tmp_path / "out.mp4"))
    assert database.counts()["completed"] == 1
    assert database.list_queue() == []
    history = database.list_history()
    assert len(history) == 1
    assert history[0].status == "completed"


def test_duplicate_detection_for_active_and_completed(tmp_path: Path) -> None:
    database = Database(tmp_path / "db.sqlite3")
    job = _job(tmp_path)
    database.add_job(job)
    with pytest.raises(DuplicateDownloadError):
        database.ensure_not_duplicate(_job(tmp_path))

    output = tmp_path / "out" / "archivo.mp4"
    output.parent.mkdir(parents=True)
    output.write_bytes(b"contenido")
    database.update_job(job.id, status="completed", file_path=str(output))
    with pytest.raises(DuplicateDownloadError):
        database.ensure_not_duplicate(_job(tmp_path))

    output.unlink()
    database.ensure_not_duplicate(_job(tmp_path))


def test_duplicate_key_depends_on_selection_and_folder(tmp_path: Path) -> None:
    first = DownloadOptions(mode="video_audio", container="auto", output_dir=str(tmp_path / "A"))
    second = DownloadOptions(mode="audio", container="auto", output_dir=str(tmp_path / "A"))
    third = DownloadOptions(mode="video_audio", container="auto", output_dir=str(tmp_path / "B"))
    assert make_duplicate_key("https://example.com/v", first) != make_duplicate_key("https://example.com/v", second)
    assert make_duplicate_key("https://example.com/v", first) != make_duplicate_key("https://example.com/v", third)
    assert make_duplicate_key("https://example.com/v", first) == make_duplicate_key(
        "https://example.com/v", DownloadOptions(mode="video_audio", container="auto", output_dir=str(tmp_path / "a"))
    )


def test_recover_interrupted_and_clear_history(tmp_path: Path) -> None:
    database = Database(tmp_path / "db.sqlite3")
    active = _job(tmp_path)
    done = _job(tmp_path, quality="720")
    failed = _job(tmp_path, quality="480")
    database.add_job(active)
    database.add_job(done)
    database.add_job(failed)
    database.update_job(active.id, status="downloading")
    database.update_job(done.id, status="completed")
    database.update_job(failed.id, status="failed", error="error")
    assert database.recover_interrupted() == 1
    assert database.get_job(active.id).status == "paused"
    assert database.clear_history() == 2
    assert database.get_job(active.id) is not None
    assert database.get_job(done.id) is None


def test_delete_job(tmp_path: Path) -> None:
    database = Database(tmp_path / "db.sqlite3")
    job = _job(tmp_path)
    database.add_job(job)
    database.delete_job(job.id)
    assert database.get_job(job.id) is None


def test_library_cache(tmp_path: Path) -> None:
    database = Database(tmp_path / "db.sqlite3")
    path = str(tmp_path / "archivo.mp4")
    payload = {"duration": 10.5, "width": 320, "height": 240, "has_video": True, "has_audio": True}
    assert database.library_get(path, 100, 1234.5) is None
    database.library_put(path, 100, 1234.5, payload)
    assert database.library_get(path, 100, 1234.5) == payload
    assert database.library_get(path, 101, 1234.5) is None
    database.library_prune(set())
    assert database.library_get(path, 100, 1234.5) is None
