"""Pruebas de las correcciones y funciones nuevas de la versión 1.1."""

from __future__ import annotations

import hashlib
import io
import json
import sqlite3
import subprocess
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from deep_media_downloader.core.config import Settings
from deep_media_downloader.core.database import Database, Job, pending_job
from deep_media_downloader.core.engine import EngineSettings, has_dedicated_extractor
from deep_media_downloader.core.engine_update import EngineUpdateError, EngineUpdater, version_key
from deep_media_downloader.core.errors import AnalysisError, friendly_error
from deep_media_downloader.core.format_selection import select_tracks
from deep_media_downloader.core.media_analyzer import MediaAnalyzer, _dedupe_entries, _playlist_entries
from deep_media_downloader.core.models import DownloadOptions, FormatInfo, MediaInfo
from deep_media_downloader.core.queue_manager import QueueManager
from deep_media_downloader.core.security import extract_urls


def _options(tmp_path: Path, **changes) -> DownloadOptions:
    data = dict(
        mode="video_audio",
        profile="original",
        quality="auto",
        container="mkv",
        output_dir=str(tmp_path / "salida"),
        download_subtitles=False,
        write_metadata_json=False,
        embed_metadata=False,
        embed_thumbnail=False,
        allow_conversion=False,
        filename_template="{title}",
    )
    data.update(changes)
    return DownloadOptions(**data)


# ------------------------------------------------------------------ SQLite
def test_database_closes_every_connection(tmp_path: Path, monkeypatch) -> None:
    opened: list[sqlite3.Connection] = []
    closed: list[int] = []

    class Tracked(sqlite3.Connection):
        def close(self) -> None:  # noqa: D401
            closed.append(id(self))
            super().close()

    real_connect = sqlite3.connect

    def connect(*args, **kwargs):
        kwargs["factory"] = Tracked
        connection = real_connect(*args, **kwargs)
        opened.append(connection)
        return connection

    monkeypatch.setattr(sqlite3, "connect", connect)
    database = Database(tmp_path / "db.sqlite3")
    options = _options(tmp_path)
    job = pending_job(url="https://example.com/v", options=options, title="x")
    database.add_job(job)
    database.update_job(job.id, status="failed")
    database.list_history()
    database.counts()
    assert opened and len(closed) == len(opened)


def test_history_orders_by_finished_date(database: Database, tmp_path: Path) -> None:
    options = _options(tmp_path)
    old = pending_job(url="https://example.com/a", options=options, title="viejo")
    new = pending_job(url="https://example.com/b", options=options, title="nuevo")
    database.add_job(old)
    database.add_job(new)
    database.update_job(old.id, status="completed", finished_at="2026-01-01T00:00:00+00:00")
    database.update_job(new.id, status="completed", finished_at="2026-06-01T00:00:00+00:00")
    titles = [job.title for job in database.list_history()]
    assert titles[:2] == ["nuevo", "viejo"]


def test_add_jobs_skips_duplicates(database: Database, tmp_path: Path) -> None:
    options = _options(tmp_path)
    jobs = [
        pending_job(url="https://example.com/1", options=options),
        pending_job(url="https://example.com/1", options=options),
        pending_job(url="https://example.com/2", options=options),
    ]
    added, duplicates = database.add_jobs(jobs)
    assert len(added) == 2 and len(duplicates) == 1
    assert all(job.needs_analysis for job in database.list_queue())


# ------------------------------------------------------------- analizador
def test_content_disposition_rfc5987_filename(tools, sample_media: dict[str, Path]) -> None:
    probe = tools.probe(sample_media["video_audio"])
    analyzer = MediaAnalyzer(tools)
    info = analyzer._direct_info(
        "https://example.com/get?id=1",
        "https://example.com/get?id=1",
        {"Content-Disposition": "attachment; filename*=UTF-8''Canci%C3%B3n%20%C3%91and%C3%BA.mp4"},
        "video/mp4",
        probe,
        "",
    )
    assert info.title == "Canción Ñandú"
    assert info.filename_hint == "Canción Ñandú.mp4"


def test_playlist_entries_are_flattened_and_deduplicated() -> None:
    info = {
        "_type": "playlist",
        "entries": [
            {"url": "https://www.youtube.com/watch?v=a", "title": "A", "id": "a", "duration": 10},
            {"_type": "playlist", "entries": [{"url": "https://www.youtube.com/watch?v=b", "title": "B"}]},
            {"url": "https://www.youtube.com/watch?v=a", "title": "A repetido"},
            {"url": "no-es-url"},
        ],
    }
    entries = _dedupe_entries(_playlist_entries(info))
    assert [entry.title for entry in entries] == ["A", "B"]
    assert [entry.index for entry in entries] == [1, 2]


def test_dedicated_extractor_detection() -> None:
    assert has_dedicated_extractor("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
    assert has_dedicated_extractor("https://vimeo.com/76979871")
    assert not has_dedicated_extractor("https://cdn.example.com/media/video.mp4")


def test_extract_urls_from_free_text() -> None:
    text = """Mira esto: https://example.com/a, y también
    https://example.com/b) (https://example.com/a) ftp://no.com javascript:alert(1)"""
    assert extract_urls(text) == ["https://example.com/a", "https://example.com/b"]


# ---------------------------------------------------------------- motor
def test_engine_options_include_deno_rate_and_fragments(tmp_path: Path) -> None:
    deno = tmp_path / "deno.exe"
    deno.write_bytes(b"")
    engine = EngineSettings(deno=deno, rate_limit_kbps=512, concurrent_fragments=8, retries=2)
    options = engine.download_options()
    assert options["js_runtimes"] == {"deno": {"path": str(deno)}}
    assert options["ratelimit"] == 512 * 1024
    assert options["concurrent_fragment_downloads"] == 8
    assert "http_headers" not in options  # se respeta el User-Agent de cada extractor
    assert "js_runtimes" not in EngineSettings(deno=tmp_path / "missing").base_options()


def test_version_key_compares_numerically() -> None:
    assert version_key("2026.09.26") == version_key("2026.9.26")
    assert version_key("2026.12.6") > version_key("2026.11.23")
    assert version_key("") == (0,)


def _fake_wheel(package: str, version: str, extra_meta: str = "") -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(f"{package}/__init__.py", "from .version import __version__\n")
        archive.writestr(f"{package}/version.py", f"__version__ = {version!r}\n")
        archive.writestr(
            f"{package}-{version}.dist-info/METADATA",
            f"Metadata-Version: 2.1\nName: {package}\nVersion: {version}\n{extra_meta}",
        )
    return buffer.getvalue()


def _install_fake(tmp_path: Path, monkeypatch, *, corrupt: bool = False) -> EngineUpdater:
    main = _fake_wheel("yt_dlp", "9999.1.1", "Requires-Dist: yt-dlp-ejs==0.9.9; extra == 'default'\n")
    ejs = _fake_wheel("yt_dlp_ejs", "0.9.9")
    wheels = {"yt-dlp": main, "yt-dlp-ejs": ejs}
    updater = EngineUpdater(tmp_path / "runtime")

    def fake_json(url: str) -> dict:
        name = url.split("/pypi/")[1].split("/")[0]
        payload = wheels[name]
        digest = hashlib.sha256(payload).hexdigest()
        if corrupt:
            digest = "0" * 64
        return {
            "info": {"version": "9999.1.1"},
            "urls": [
                {
                    "packagetype": "bdist_wheel",
                    "filename": f"{name}-x-py3-none-any.whl",
                    "url": f"https://files.example/{name}.whl",
                    "digests": {"sha256": digest},
                    "size": len(payload),
                }
            ],
        }

    class FakeResponse:
        def __init__(self, data: bytes):
            self.data = data

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def raise_for_status(self) -> None:
            pass

        def iter_content(self, size: int):
            yield self.data

    def fake_get(url, **kwargs):
        name = url.rsplit("/", 1)[1].removesuffix(".whl")
        return FakeResponse(wheels[name])

    monkeypatch.setattr(updater, "_get_json", fake_json)
    monkeypatch.setattr("deep_media_downloader.core.engine_update.requests.get", fake_get)
    return updater


def test_engine_updater_installs_and_activates(tmp_path: Path, monkeypatch) -> None:
    updater = _install_fake(tmp_path, monkeypatch)
    version = updater.install()
    assert version == "9999.1.1"
    assert updater.installed_version() == "9999.1.1"
    assert (tmp_path / "runtime" / "engine" / "9999.1.1" / "yt_dlp_ejs" / "__init__.py").is_file()
    # La activación se prueba en un proceso limpio (yt_dlp ya está importado aquí).
    src = Path(__file__).resolve().parents[1] / "src"
    code = (
        "import sys; sys.path.insert(0, sys.argv[1]);"
        "from pathlib import Path;"
        "from deep_media_downloader.core.engine_update import EngineUpdater;"
        "u = EngineUpdater(Path(sys.argv[2])); print(u.activate());"
        "import yt_dlp, yt_dlp_ejs; print(yt_dlp.__file__); print(yt_dlp_ejs.__version__)"
    )
    completed = subprocess.run(
        [sys.executable, "-c", code, str(src), str(tmp_path / "runtime")],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert completed.returncode == 0, completed.stderr
    lines = completed.stdout.strip().splitlines()
    assert lines[0] == "9999.1.1"
    assert "runtime" in lines[1]
    assert lines[2] == "0.9.9"
    updater.reset()
    assert updater.installed_version() == ""


def test_engine_updater_rejects_bad_checksum(tmp_path: Path, monkeypatch) -> None:
    updater = _install_fake(tmp_path, monkeypatch, corrupt=True)
    with pytest.raises(EngineUpdateError):
        updater.install()
    assert updater.installed_version() == ""


# --------------------------------------------------------- errores y reglas
def test_friendly_error_bot_check_and_drm_false_positive() -> None:
    bot = friendly_error(Exception("ERROR: [youtube] x: Sign in to confirm you're not a bot"))
    assert bot.title == "La plataforma bloqueó la descarga"
    assert "Actualiza el motor" in bot.hint
    licensed = friendly_error(Exception("Video licensed under Creative Commons; unable to download webpage"))
    assert licensed.title != "Contenido protegido"


def test_live_content_is_blocked(tmp_path: Path) -> None:
    media = MediaInfo(
        url="https://example.com/live",
        title="Directo",
        live_status="is_live",
        formats=[FormatInfo(format_id="1", ext="mp4", vcodec="avc1", acodec="mp4a", height=720)],
    )
    with pytest.raises(AnalysisError, match="directo"):
        select_tracks(media, _options(tmp_path, container="auto"))


def test_settings_clamp_new_fields() -> None:
    settings = Settings.from_dict(
        {"rate_limit_kbps": -5, "concurrent_fragments": 99, "playlist_limit": 0, "clipboard_monitor": "sí"}
    )
    assert settings.rate_limit_kbps == 0
    assert settings.concurrent_fragments == 16
    assert settings.playlist_limit == 1
    assert settings.clipboard_monitor is True


# ------------------------------------------------------------------ FFmpeg
def test_finalize_keeps_every_subtitle_language(tools, sample_media: dict[str, Path], tmp_path: Path) -> None:
    staging = tmp_path / "staging"
    staging.mkdir()
    source = staging / "job123.mp4"
    source.write_bytes(sample_media["video_audio"].read_bytes())
    subtitles = []
    for language in ("en", "es"):
        path = staging / f"job123.{language}.srt"
        path.write_text("1\n00:00:00,000 --> 00:00:01,000\nHola\n", encoding="utf-8")
        subtitles.append(path)
    result = tools.finalize(
        source,
        output_dir=tmp_path / "out",
        base_name="Mi vídeo",
        mode="video_audio",
        container="mkv",
        allow_conversion=False,
        embed_metadata=False,
        metadata={},
        thumbnail_path=None,
        subtitle_paths=subtitles,
        chapters=[],
        staging_dir=staging,
    )
    names = sorted(path.name for path in result.sidecars)
    assert names == ["Mi vídeo.en.srt", "Mi vídeo.es.srt"]


def test_finalize_embeds_cover_in_audio(tools, ffmpeg_binaries, sample_media: dict[str, Path], tmp_path: Path) -> None:
    ffmpeg, _ = ffmpeg_binaries
    cover = tmp_path / "cover.jpg"
    subprocess.run(
        [str(ffmpeg), "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=c=red:s=64x64", "-frames:v", "1", str(cover)],
        check=True,
        timeout=60,
    )
    staging = tmp_path / "staging"
    staging.mkdir()
    result = tools.finalize(
        sample_media["video_audio"],
        output_dir=tmp_path / "out",
        base_name="Pista",
        mode="audio",
        container="m4a",
        allow_conversion=False,
        embed_metadata=True,
        metadata={"title": "Pista"},
        thumbnail_path=cover,
        subtitle_paths=[],
        chapters=[],
        staging_dir=staging,
    )
    probe = tools.probe(result.output_path)
    assert probe.has_audio and not probe.has_video
    assert any(stream.attached_pic for stream in probe.streams)


# ------------------------------------------------------------------- cola
def _queue(database: Database, tools, tmp_path: Path) -> QueueManager:
    return QueueManager(
        database=database,
        paths=SimpleNamespace(data_dir=tmp_path / "data", deno=None, ffmpeg=tools.ffmpeg),
        settings=Settings(output_dir=str(tmp_path / "salida"), max_concurrent=1),
        tools=tools,
        analyzer=MediaAnalyzer(tools),
    )


def test_pending_job_is_analyzed_by_queue(qtbot, database: Database, tools, media_server: str, tmp_path: Path) -> None:
    job = pending_job(url=f"{media_server}/video_audio.mp4", options=_options(tmp_path), title="pendiente")
    queue = _queue(database, tools, tmp_path)
    try:
        added, _ = queue.enqueue_many([job])
        assert added
        qtbot.waitUntil(lambda: database.get_job(job.id).status in {"completed", "failed"}, timeout=60000)
        done = database.get_job(job.id)
        assert done.status == "completed", done.error
        assert not done.needs_analysis
        assert done.title != "pendiente"
        assert Path(done.file_path).is_file()
    finally:
        queue.shutdown()


def test_pause_resume_and_remove(qtbot, database: Database, tools, media_server: str, sample_media, direct_media_factory, tmp_path: Path) -> None:
    media = direct_media_factory(f"{media_server}/large_av.mp4?slow=1", sample_media["large_av"], title="Pausa")
    job = Job.new(url=media.url, media=media, options=_options(tmp_path))
    queue = _queue(database, tools, tmp_path)
    try:
        queue.enqueue(job)
        qtbot.waitUntil(lambda: database.get_job(job.id).status == "downloading", timeout=20000)
        qtbot.waitUntil(lambda: database.get_job(job.id).downloaded_bytes > 0, timeout=20000)
        queue.pause_job(job.id)
        qtbot.waitUntil(lambda: database.get_job(job.id).status == "paused", timeout=20000)
        paused = database.get_job(job.id)
        assert paused.error == ""
        staging = Path(paused.staging_dir)
        assert any(staging.glob("*.part"))
        queue.remove_job(job.id)
        assert database.get_job(job.id) is None
        assert not staging.exists()
    finally:
        queue.shutdown()


# --------------------------------------------------------------------- UI
def test_analyze_button_works_more_than_once(qtbot, tmp_path: Path, monkeypatch) -> None:
    from PySide6.QtCore import QCoreApplication, QEvent

    from deep_media_downloader.core.config import SettingsStore
    from deep_media_downloader.core.paths import AppPaths
    from deep_media_downloader.ui.context import AppContext
    from deep_media_downloader.ui.pages.new_download import NewDownloadPage

    monkeypatch.setenv("DMD_DATA_DIR", str(tmp_path / "data"))
    paths = AppPaths.create()
    context = AppContext(paths, SettingsStore(paths), Database(paths.database_file))
    calls: list[str] = []

    def fake_analyze(url, **kwargs):
        calls.append(url)
        raise AnalysisError("sin red en la prueba")

    monkeypatch.setattr(context.analyzer, "analyze", fake_analyze)
    page = NewDownloadPage(context)
    qtbot.addWidget(page)
    try:
        for attempt in range(2):
            page.url_edit.setText(f"https://example.com/v{attempt}")
            page.analyze()
            qtbot.waitUntil(lambda: not page.is_analyzing(), timeout=10000)
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        assert calls == ["https://example.com/v0", "https://example.com/v1"]
    finally:
        context.shutdown()
