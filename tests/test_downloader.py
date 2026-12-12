from __future__ import annotations

import hashlib
import threading
import time
from pathlib import Path

import pytest

from deep_media_downloader.core.downloader import DirectDownloader, DownloadProgress
from deep_media_downloader.core.errors import DownloadCancelled, DownloadError


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def test_direct_download_complete(
    media_server: str,
    sample_media: dict[str, Path],
    direct_media_factory,
    tmp_path: Path,
) -> None:
    source = sample_media["video_audio"]
    url = f"{media_server}/video_audio.mp4"
    media = direct_media_factory(url, source, title="Descarga directa")
    staging = tmp_path / "staging"
    progress: list[DownloadProgress] = []
    downloader = DirectDownloader(retries=0)
    result = downloader.download(
        media,
        staging_dir=staging,
        staging_stem="job-1",
        cancel_event=threading.Event(),
        progress_cb=progress.append,
    )
    assert result.primary.is_file()
    assert result.primary.stat().st_size == source.stat().st_size
    assert _sha256(result.primary) == _sha256(source)
    assert progress
    assert progress[-1].fraction == pytest.approx(1.0)


def test_direct_download_resumes_partial_file(
    media_server: str,
    sample_media: dict[str, Path],
    direct_media_factory,
    tmp_path: Path,
) -> None:
    source = sample_media["video_audio"]
    url = f"{media_server}/video_audio.mp4"
    media = direct_media_factory(url, source)
    staging = tmp_path / "staging"
    staging.mkdir()
    part = staging / "job-2.mp4.part"
    part.write_bytes(source.read_bytes()[: max(100, source.stat().st_size // 3)])
    downloader = DirectDownloader(retries=0)
    result = downloader.download(
        media,
        staging_dir=staging,
        staging_stem="job-2",
        cancel_event=threading.Event(),
        progress_cb=None,
    )
    assert result.primary.stat().st_size == source.stat().st_size
    assert _sha256(result.primary) == _sha256(source)
    assert not part.exists()


def test_direct_download_cancellation_keeps_partial_file(
    media_server: str,
    sample_media: dict[str, Path],
    direct_media_factory,
    tmp_path: Path,
) -> None:
    source = sample_media["large"]
    url = f"{media_server}/large.mp4?slow=1"
    media = direct_media_factory(url, source)
    staging = tmp_path / "staging"
    progress_seen = threading.Event()
    cancel_event = threading.Event()
    errors: list[BaseException] = []

    def run() -> None:
        try:
            DirectDownloader(retries=0).download(
                media,
                staging_dir=staging,
                staging_stem="job-3",
                cancel_event=cancel_event,
                progress_cb=lambda progress: progress_seen.set()
                if progress.downloaded_bytes > 0
                else None,
            )
        except BaseException as exc:  # noqa: BLE001 - captura deliberada para el hilo
            errors.append(exc)

    thread = threading.Thread(target=run, name="direct-cancel")
    thread.start()
    assert progress_seen.wait(10)
    cancel_event.set()
    thread.join(timeout=15)
    assert not thread.is_alive()
    assert errors and isinstance(errors[0], DownloadCancelled)
    part = staging / "job-3.mp4.part"
    assert part.is_file()
    assert part.stat().st_size > 0
    assert part.stat().st_size < source.stat().st_size


def test_direct_download_http_error(
    media_server: str,
    sample_media: dict[str, Path],
    direct_media_factory,
    tmp_path: Path,
) -> None:
    media = direct_media_factory(f"{media_server}/no-existe.mp4", sample_media["video_audio"])
    with pytest.raises(DownloadError):
        DirectDownloader(retries=0).download(
            media,
            staging_dir=tmp_path / "staging",
            staging_stem="job-4",
            cancel_event=threading.Event(),
            progress_cb=None,
        )


def test_direct_download_uses_existing_complete_target(
    sample_media: dict[str, Path],
    direct_media_factory,
    tmp_path: Path,
) -> None:
    source = sample_media["video_audio"]
    media = direct_media_factory("http://127.0.0.1:1/no-usado.mp4", source)
    staging = tmp_path / "staging"
    staging.mkdir()
    target = staging / "job-5.mp4"
    target.write_bytes(source.read_bytes())
    result = DirectDownloader(retries=0).download(
        media,
        staging_dir=staging,
        staging_stem="job-5",
        cancel_event=threading.Event(),
        progress_cb=None,
    )
    assert result.primary == target


@pytest.mark.slow
def test_direct_download_large_file(
    media_server: str,
    sample_media: dict[str, Path],
    direct_media_factory,
    tmp_path: Path,
) -> None:
    source = sample_media["large"]
    assert source.stat().st_size > 1_000_000
    url = f"{media_server}/large.mp4"
    media = direct_media_factory(url, source)
    result = DirectDownloader(retries=0).download(
        media,
        staging_dir=tmp_path / "staging",
        staging_stem="job-large",
        cancel_event=threading.Event(),
        progress_cb=None,
    )
    assert result.primary.stat().st_size == source.stat().st_size
