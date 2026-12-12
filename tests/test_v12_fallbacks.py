"""Pruebas de la versión 1.2: detector de páginas, cascada de análisis y errores HTTP."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from deep_media_downloader.core.config import Settings
from deep_media_downloader.core.database import Database, pending_job
from deep_media_downloader.core.engine import EngineSettings
from deep_media_downloader.core.errors import AnalysisError, friendly_error, is_cookie_error
from deep_media_downloader.core.media_analyzer import MediaAnalyzer
from deep_media_downloader.core.models import DownloadOptions, MediaInfo, PlaylistInfo
from deep_media_downloader.core.page_sniffer import extract_media
from deep_media_downloader.core.queue_manager import QueueManager


def test_extract_media_finds_escaped_meta_iframe_and_skips_ads() -> None:
    page = r"""
    <html><head><title>Mi página &amp; vídeo</title>
    <meta property="og:video" content="https://cdn.example.com/clip_720p.mp4">
    </head><body>
    <script>var cfg = {"src":"https:\/\/cdn.example.com\/live\/master.m3u8?token=abc"};</script>
    <video><source src="/media/movie_1080p.webm" type="video/webm"></video>
    <script>loadAd("https://ads.doubleclick.net/vast/preroll.mp4")</script>
    <iframe src="//player.example.org/embed/123"></iframe>
    </body></html>
    """
    items, title = extract_media(page, "https://www.example.com/watch/1")
    urls = [item.url for item in items]
    assert title == "Mi página & vídeo"
    assert urls[0] == "https://cdn.example.com/live/master.m3u8?token=abc"  # flujos primero
    assert "https://www.example.com/media/movie_1080p.webm" in urls
    assert "https://cdn.example.com/clip_720p.mp4" in urls
    assert "https://player.example.org/embed/123" in urls
    assert not any("doubleclick" in url for url in urls)
    webm = next(item for item in items if item.ext == "webm")
    assert webm.quality == 1080 and webm.label == "WEBM · 1080p"


def _write_page(sample_media: dict[str, Path], name: str, body: str) -> None:
    (sample_media["dir"] / name).write_text(f"<html><head><title>Página de prueba</title></head><body>{body}</body></html>", encoding="utf-8")


def _block_page_ytdlp(analyzer: MediaAnalyzer, monkeypatch, page_suffix: str) -> None:
    """Simula un sitio que yt-dlp no reconoce: falla solo para la página HTML."""
    original = analyzer._analyze_ytdlp

    def fake(url, **kwargs):
        if url.endswith(page_suffix):
            raise AnalysisError("No se encontró contenido descargable.", detail="Unsupported URL")
        return original(url, **kwargs)

    monkeypatch.setattr(analyzer, "_analyze_ytdlp", fake)


def test_cascade_uses_page_sniffer_when_engine_fails(tools, media_server, sample_media, monkeypatch) -> None:
    port_url = media_server.replace("/", "\\/")
    _write_page(sample_media, "oculto.html", f'<script>window.cfg={{"stream_src":"{port_url}\\/hls\\/playlist.m3u8"}}</script>')
    analyzer = MediaAnalyzer(tools)
    _block_page_ytdlp(analyzer, monkeypatch, "oculto.html")
    steps: list[str] = []
    media = analyzer.analyze(f"{media_server}/oculto.html", download_thumbnail=False, progress=steps.append)
    assert isinstance(media, MediaInfo)
    assert media.method == "sniffer"
    assert media.title == "Página de prueba"
    assert media.http_headers["Referer"].endswith("/oculto.html")
    assert media.video_formats
    assert any("página" in step for step in steps)


def test_page_with_several_videos_returns_selectable_list(tools, media_server, sample_media, monkeypatch) -> None:
    _write_page(
        sample_media,
        "varios.html",
        '<video src="/video_audio.mp4"></video><a data-x="/hls/playlist.m3u8"></a>'
        '<script>var a="/hls/playlist.m3u8";</script>',
    )
    # La URL relativa del script no la detecta el patrón absoluto; se añade una absoluta.
    page = sample_media["dir"] / "varios.html"
    page.write_text(page.read_text(encoding="utf-8").replace("</body>", f'<script>var b="{media_server}/hls/playlist.m3u8";</script></body>'), encoding="utf-8")
    analyzer = MediaAnalyzer(tools)
    _block_page_ytdlp(analyzer, monkeypatch, "varios.html")
    result = analyzer.analyze(f"{media_server}/varios.html", download_thumbnail=False, allow_playlist=True)
    assert isinstance(result, PlaylistInfo)
    assert result.count == 2
    assert all(entry.http_headers.get("Referer") for entry in result.entries)


def test_cascade_reports_technical_detail_when_everything_fails(tools, media_server, sample_media, monkeypatch) -> None:
    _write_page(sample_media, "vacio.html", "<p>sin vídeos</p>")
    analyzer = MediaAnalyzer(tools)
    _block_page_ytdlp(analyzer, monkeypatch, "vacio.html")
    with pytest.raises(AnalysisError) as info:
        analyzer.analyze(f"{media_server}/vacio.html", download_thumbnail=False)
    assert "Detalle técnico: Unsupported URL" in str(info.value)
    assert "búsqueda de vídeos en la página" in str(info.value)


def test_cookie_failure_falls_back_to_anonymous(tools, media_server, tmp_path) -> None:
    engine = EngineSettings(ffmpeg=tools.ffmpeg, cookies_file=str(tmp_path / "missing.txt"), cookies_browser="firefox")
    analyzer = MediaAnalyzer(tools, engine=engine)
    media = analyzer.analyze(f"{media_server}/hls/playlist.m3u8", download_thumbnail=False)
    assert isinstance(media, MediaInfo) and media.video_formats


def test_http_errors_are_not_reported_as_network_failures() -> None:
    gone = friendly_error(Exception("ERROR: [PornHub] x: Unable to download webpage: HTTP Error 410: Gone"))
    assert "410" in gone.title and "red" not in gone.title.lower()
    assert "sesión del navegador" in gone.hint
    assert "403" in friendly_error(Exception("HTTP Error 403: Forbidden")).title
    assert "429" in friendly_error(Exception("HTTP Error 429: Too Many Requests")).title
    assert friendly_error(OSError("Connection refused")).title == "Error de red"
    assert is_cookie_error("ERROR: could not find firefox cookies database in /x")


def test_pending_job_keeps_headers_and_page_title(qtbot, database: Database, tools, media_server, tmp_path) -> None:
    options = DownloadOptions(
        mode="video_audio",
        container="mkv",
        output_dir=str(tmp_path / "salida"),
        write_metadata_json=False,
        embed_metadata=False,
        http_headers={"Referer": f"{media_server}/pagina.html"},
    )
    job = pending_job(url=f"{media_server}/video_audio.mp4", options=options, title="Título de la página — MP4")
    queue = QueueManager(
        database=database,
        paths=SimpleNamespace(data_dir=tmp_path / "data", deno=None, ffmpeg=tools.ffmpeg),
        settings=Settings(output_dir=str(tmp_path / "salida"), max_concurrent=1),
        tools=tools,
        analyzer=MediaAnalyzer(tools),
    )
    try:
        queue.enqueue_many([job])
        qtbot.waitUntil(lambda: database.get_job(job.id).status in {"completed", "failed"}, timeout=60000)
        done = database.get_job(job.id)
        assert done.status == "completed", done.error
        assert done.title == "Título de la página"
        assert done.media().http_headers["Referer"].endswith("/pagina.html")
        assert Path(done.file_path).name.startswith("Título de la página")
    finally:
        queue.shutdown()


def test_hls_without_declared_codecs_downloads_end_to_end(qtbot, database: Database, tools, media_server, tmp_path) -> None:
    from deep_media_downloader.core.database import Job
    from deep_media_downloader.core.format_selection import select_tracks

    analyzer = MediaAnalyzer(tools)
    media = analyzer.analyze(f"{media_server}/hls/playlist.m3u8", download_thumbnail=False)
    assert isinstance(media, MediaInfo)
    assert media.video_formats, "un HLS sin CODECS debe considerarse con vídeo posible"
    options = DownloadOptions(mode="video_audio", container="auto", output_dir=str(tmp_path / "salida"),
                              write_metadata_json=False, embed_metadata=False)
    selection = select_tracks(media, options)
    assert not selection.requires_conversion
    job = Job.new(url=media.url, media=media, options=options)
    queue = QueueManager(
        database=database,
        paths=SimpleNamespace(data_dir=tmp_path / "data", deno=None, ffmpeg=tools.ffmpeg),
        settings=Settings(output_dir=str(tmp_path / "salida"), max_concurrent=1),
        tools=tools,
        analyzer=analyzer,
    )
    try:
        queue.enqueue(job)
        qtbot.waitUntil(lambda: database.get_job(job.id).status in {"completed", "failed"}, timeout=90000)
        done = database.get_job(job.id)
        assert done.status == "completed", done.error
        probe = tools.probe(Path(done.file_path))
        assert probe.has_video and probe.has_audio
    finally:
        queue.shutdown()
