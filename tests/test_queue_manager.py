from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from deep_media_downloader.core.config import Settings
from deep_media_downloader.core.database import Database, Job
from deep_media_downloader.core.models import DownloadOptions
from deep_media_downloader.core.queue_manager import QueueManager


def _options(tmp_path: Path) -> DownloadOptions:
    return DownloadOptions(
        mode="video_audio",
        profile="original",
        quality="auto",
        container="mkv",
        output_dir=str(tmp_path / "salida"),
        download_subtitles=False,
        write_metadata_json=True,
        embed_metadata=False,
        embed_thumbnail=False,
        allow_conversion=False,
        filename_template="{title}",
    )


def _queue(database: Database, tools, tmp_path: Path, concurrency: int = 1) -> QueueManager:
    return QueueManager(
        database=database,
        paths=SimpleNamespace(data_dir=tmp_path / "data"),
        settings=Settings(output_dir=str(tmp_path / "salida"), max_concurrent=concurrency),
        tools=tools,
    )


def test_queue_completes_direct_download_and_writes_metadata(
    qtbot,
    database: Database,
    tools,
    media_server: str,
    sample_media: dict[str, Path],
    direct_media_factory,
    tmp_path: Path,
) -> None:
    media = direct_media_factory(
        f"{media_server}/video_audio.mp4",
        sample_media["video_audio"],
        title="Cola Ñandú",
    )
    job = Job.new(url=media.url, media=media, options=_options(tmp_path))
    queue = _queue(database, tools, tmp_path)
    try:
        queue.enqueue(job)
        qtbot.waitUntil(lambda: database.get_job(job.id).status == "completed", timeout=60000)
        completed = database.get_job(job.id)
        assert completed.file_path
        output = Path(completed.file_path)
        assert output.is_file()
        assert output.suffix == ".mkv"
        assert output.with_name(output.stem + ".info.json").is_file()
        assert completed.progress == 100.0
    finally:
        queue.shutdown()


def test_queue_cancel_active_download(
    qtbot,
    database: Database,
    tools,
    media_server: str,
    sample_media: dict[str, Path],
    direct_media_factory,
    tmp_path: Path,
) -> None:
    media = direct_media_factory(
        f"{media_server}/large_av.mp4?slow=1",
        sample_media["large_av"],
        title="Cancelar",
    )
    job = Job.new(url=media.url, media=media, options=_options(tmp_path))
    queue = _queue(database, tools, tmp_path)
    try:
        queue.enqueue(job)
        qtbot.waitUntil(lambda: database.get_job(job.id).status == "downloading", timeout=20000)
        # Espera a que el archivo .part exista para probar la conservación real
        # del progreso; cancelar antes de la primera escritura no deja parciales.
        qtbot.waitUntil(
            lambda: (database.get_job(job.id).downloaded_bytes or 0) > 0,
            timeout=20000,
        )
        queue.cancel_job(job.id)
        qtbot.waitUntil(
            lambda: database.get_job(job.id).status in {"cancelled", "paused"},
            timeout=30000,
        )
        cancelled = database.get_job(job.id)
        assert cancelled.status == "cancelled"
        staging = Path(cancelled.staging_dir)
        assert staging.is_dir()
        assert any(staging.glob("*.part"))
    finally:
        queue.shutdown()


def test_queue_respects_concurrency_limit(
    qtbot,
    database: Database,
    tools,
    media_server: str,
    sample_media: dict[str, Path],
    direct_media_factory,
    tmp_path: Path,
) -> None:
    jobs = []
    for index in range(2):
        media = direct_media_factory(
            f"{media_server}/large_av.mp4?slow=1&i={index}",
            sample_media["large_av"],
            title=f"Concurrente {index}",
        )
        jobs.append(Job.new(url=media.url, media=media, options=_options(tmp_path)))
    queue = _queue(database, tools, tmp_path, concurrency=1)
    active = 0
    maximum = 0

    def started(job_id: str) -> None:
        nonlocal active, maximum
        active += 1
        maximum = max(maximum, active)

    def finished(job_id: str, status: str, error: str, file_path: str) -> None:
        nonlocal active
        active = max(0, active - 1)

    queue.job_started.connect(started)
    queue.job_finished.connect(finished)
    try:
        for job in jobs:
            queue.enqueue(job)
        qtbot.waitUntil(
            lambda: all(database.get_job(job.id).status == "completed" for job in jobs),
            timeout=90000,
        )
        assert maximum == 1
    finally:
        queue.shutdown()


def test_queue_cancel_queued_job(
    qtbot,
    database: Database,
    tools,
    media_server: str,
    sample_media: dict[str, Path],
    direct_media_factory,
    tmp_path: Path,
) -> None:
    first_media = direct_media_factory(
        f"{media_server}/large_av.mp4?slow=1",
        sample_media["large_av"],
        title="Primero",
    )
    second_media = direct_media_factory(
        f"{media_server}/video_audio.mp4",
        sample_media["video_audio"],
        title="Segundo",
    )
    first = Job.new(url=first_media.url, media=first_media, options=_options(tmp_path))
    second = Job.new(url=second_media.url, media=second_media, options=_options(tmp_path))
    queue = _queue(database, tools, tmp_path, concurrency=1)
    try:
        queue.enqueue(first)
        queue.enqueue(second)
        qtbot.waitUntil(lambda: database.get_job(first.id).status == "downloading", timeout=20000)
        queue.cancel_job(second.id)
        assert database.get_job(second.id).status == "cancelled"
    finally:
        queue.shutdown()


def test_queue_shutdown_pauses_active_job(
    qtbot,
    database: Database,
    tools,
    media_server: str,
    sample_media: dict[str, Path],
    direct_media_factory,
    tmp_path: Path,
) -> None:
    media = direct_media_factory(
        f"{media_server}/large_av.mp4?slow=1",
        sample_media["large_av"],
        title="Cierre",
    )
    job = Job.new(url=media.url, media=media, options=_options(tmp_path))
    queue = _queue(database, tools, tmp_path)
    queue.enqueue(job)
    qtbot.waitUntil(lambda: database.get_job(job.id).status == "downloading", timeout=20000)
    queue.shutdown(timeout=10)
    paused = database.get_job(job.id)
    assert paused.status == "paused"
    assert "cerró" in paused.error.lower()
