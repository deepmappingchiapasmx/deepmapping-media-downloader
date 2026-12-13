from __future__ import annotations

import re
import shutil
import threading
import time
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, QThread, QTimer, Signal

from deep_media_downloader.core.config import Settings
from deep_media_downloader.core.database import Database, Job, utc_now
from deep_media_downloader.core.downloader import (
    DownloadProgress,
    choose_downloader,
)
from deep_media_downloader.core.errors import (
    DownloadCancelled,
    DuplicateDownloadError,
    friendly_error,
)
from deep_media_downloader.core.engine import EngineSettings, engine_from
from deep_media_downloader.core.ffmpeg_tools import FFmpegTools
from deep_media_downloader.core.format_selection import (
    ensure_downloadable,
    select_tracks,
)
from deep_media_downloader.core.integrity import (
    assert_verified,
    build_metadata_payload,
    verify_file,
    write_metadata_json,
)
from deep_media_downloader.core.logging_setup import get_logger
from deep_media_downloader.core.models import DownloadOptions, MediaInfo  # noqa: F401
from deep_media_downloader.core.naming import build_basename
from deep_media_downloader.core.plugins import PluginManager
from deep_media_downloader.core.security import redact_url

logger = get_logger("queue")


def _sanitize(text: str, limit: int = 1200) -> str:
    def replace(match: re.Match[str]) -> str:
        return redact_url(match.group(0))
    cleaned = re.sub(r"https?://[^\s\]\)\"']+", replace, str(text))
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if len(cleaned) > limit:
        cleaned = cleaned[: limit - 1] + "…"
    return cleaned


class JobThread(QThread):
    progress_changed = Signal(str, object)
    finished_job = Signal(str, str, str, str)
    started_job = Signal(str)
    job_updated = Signal(str)

    def __init__(
        self,
        job: Job,
        *,
        database: Database,
        paths,
        settings: Settings,
        tools: FFmpegTools,
        shutdown_event: threading.Event,
        analyzer=None,
        engine: EngineSettings | None = None,
        plugins: PluginManager | None = None,
        parent: QObject | None = None,
    ):
        super().__init__(parent)
        self.job = job
        self.analyzer = analyzer
        self.engine = engine
        self.database = database
        self.paths = paths
        self.settings = settings
        self.tools = tools
        self.shutdown_event = shutdown_event
        self.plugins = plugins
        self.cancel_event = threading.Event()
        self.pause_event = threading.Event()
        self._last_db_update = 0.0
        self._last_emit = 0.0

    def request_cancel(self) -> None:
        self.cancel_event.set()

    def request_pause(self) -> None:
        """Detiene el trabajo conservando los parciales para reanudarlo."""
        self.pause_event.set()
        self.cancel_event.set()

    def _analyze_pending(self, job: Job, options: DownloadOptions) -> MediaInfo:
        if self.analyzer is None:
            raise ValueError("La ficha técnica del trabajo no está disponible. Vuelve a analizar la URL.")
        self._emit_progress(
            {"phase": "analyzing", "fraction": None, "message": "Analizando contenido"}, force_db=False
        )
        media = self.analyzer.analyze_media(
            job.url,
            download_thumbnail=options.embed_thumbnail,
            headers=options.http_headers,
            progress=lambda text: self._emit_progress(
                {"phase": "analyzing", "fraction": None, "message": text}
            ),
        )
        if self.cancel_event.is_set():
            raise DownloadCancelled()
        # Los elementos detectados en una página conservan el título de esa página.
        keep_title = bool(options.http_headers) and job.title and not job.title.startswith("http")
        if keep_title:
            media.title = job.title.split(" — ")[0]
        job.media_json = media.to_json()
        job.title = media.display_title
        job.platform = media.platform
        self.database.update_job(
            job.id, media_json=job.media_json, title=job.title, platform=job.platform
        )
        self.job_updated.emit(job.id)
        return media

    def _emit_progress(self, payload: dict[str, Any], *, force_db: bool = False) -> None:
        now = time.monotonic()
        if now - self._last_emit >= 0.08 or payload.get("fraction") in {0.0, 1.0}:
            self._last_emit = now
            self.progress_changed.emit(self.job.id, payload)
        if force_db or now - self._last_db_update >= 1.0 or payload.get("fraction") in {0.0, 1.0}:
            self._last_db_update = now
            try:
                self.database.update_job(
                    self.job.id,
                    progress=float(payload.get("fraction") or 0.0) * 100,
                    speed=payload.get("speed"),
                    eta=payload.get("eta"),
                    downloaded_bytes=int(payload.get("downloaded_bytes") or 0),
                    total_bytes=payload.get("total_bytes"),
                )
            except Exception:
                logger.exception("No se pudo persistir el progreso del trabajo %s", self.job.id)

    def _on_download_progress(self, progress: DownloadProgress) -> None:
        self._emit_progress(
            {
                "phase": progress.phase,
                "fraction": progress.fraction,
                "downloaded_bytes": progress.downloaded_bytes,
                "total_bytes": progress.total_bytes,
                "speed": progress.speed,
                "eta": progress.eta,
                "filename": progress.filename,
                "message": progress.message,
            }
        )

    def _processing_progress(self, fraction: float) -> None:
        self._emit_progress(
            {
                "phase": "processing",
                "fraction": fraction,
                "message": "Remultiplexando y verificando",
            }
        )

    def _run_plugins(
        self,
        *,
        job_id: str,
        output_path: Path,
        media: MediaInfo,
        options: DownloadOptions,
        result: Any,
    ) -> None:
        """Ejecuta los complementos habilitados después de una descarga exitosa."""
        if self.plugins is None:
            return
        settings = self.settings.to_dict() if hasattr(self.settings, "to_dict") else {}
        self.plugins.run_post_download(
            output_path=output_path,
            job_id=job_id,
            title=media.title,
            platform=media.platform,
            mode=options.mode,
            container=options.container,
            metadata={
                "title": media.title,
                "author": media.author,
                "date": media.date_label,
                "description": media.description,
                "platform": media.platform,
                "url": media.webpage_url or media.url,
                "duration": media.duration,
                "formats": [f.to_dict() for f in media.formats],
            },
            settings=settings,
        )

    def run(self) -> None:  # noqa: C901 - orquestación explícita del trabajo
        job = self.job
        status = "failed"
        error = ""
        file_path = ""
        try:
            self.started_job.emit(job.id)
            self.database.update_job(
                job.id,
                status="downloading",
                started_at=job.started_at or utc_now(),
                attempts=job.attempts + 1,
                error="",
                progress=0.0,
            )
            options = job.options()
            media = None if job.needs_analysis else job.media()
            if media is None:
                media = self._analyze_pending(job, options)
            selection = select_tracks(media, options)
            ensure_downloadable(selection)
            output_dir = Path(options.output_dir).expanduser()
            try:
                output_dir.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                raise OSError(f"No se pudo crear o abrir la carpeta de destino: {output_dir}") from exc
            staging_dir = output_dir / ".dmd_staging" / job.id
            staging_dir.mkdir(parents=True, exist_ok=True)
            self.database.update_job(job.id, staging_dir=str(staging_dir))
            if self.cancel_event.is_set():
                raise DownloadCancelled()

            downloader = choose_downloader(media, self.tools, self.settings.retries, self.engine)
            download_kwargs: dict[str, Any] = {
                "media": media,
                "staging_dir": staging_dir,
                "staging_stem": job.id,
                "cancel_event": self.cancel_event,
                "progress_cb": self._on_download_progress,
                "log_cb": lambda message: self.progress_changed.emit(
                    job.id,
                    {
                        "phase": "log",
                        "fraction": None,
                        "message": message,
                    },
                ),
            }
            if not media.is_direct:
                download_kwargs["options"] = options
                download_kwargs["selection"] = selection
            result = downloader.download(**download_kwargs)
            source_path = result.primary
            if not source_path.is_file():
                raise FileNotFoundError("El archivo descargado no está disponible en el área temporal.")
            self._emit_progress(
                {
                    "phase": "processing",
                    "fraction": 0.0,
                    "message": "Verificando pistas descargadas",
                },
                force_db=True,
            )
            video_format = selection.video or selection.combined
            resolution = video_format.resolution if video_format else ""
            base_name = build_basename(
                title=media.title,
                template=options.filename_template,
                author=media.author,
                date=media.date_label,
                resolution=resolution if resolution != "—" else "",
                platform=media.platform,
                media_id=media.media_id,
            )
            # Solo se incrusta la miniatura si el usuario lo pidió.
            thumbnail = (
                Path(media.thumbnail_path)
                if options.embed_thumbnail and media.thumbnail_path
                else None
            )

            # --- Perfil Blender: exportar a secuencia de imágenes ---
            if getattr(options, "image_sequence", False):
                seq_result = self.tools.finalize_image_sequence(
                    source_path,
                    output_dir=output_dir,
                    base_name=base_name,
                    fps=int(getattr(options, "image_sequence_fps", 24) or 24),
                    fmt=str(getattr(options, "image_sequence_format", "png") or "png"),
                    cancel_event=self.cancel_event,
                    progress_cb=self._processing_progress,
                )
                self._emit_progress(
                    {
                        "phase": "completed",
                        "fraction": 1.0,
                        "downloaded_bytes": seq_result.get("frame_count", 0),
                        "total_bytes": seq_result.get("frame_count", 0),
                        "message": f"Secuencia para Blender: {seq_result.get('frame_count', 0)} frames",
                    },
                    force_db=True,
                )
                size = sum(f.stat().st_size for f in seq_result["sequence_dir"].iterdir() if f.is_file())
                file_path = str(seq_result["sequence_dir"])
                status = "completed"
                self.database.update_job(
                    job.id,
                    status="completed",
                    progress=100.0,
                    speed=None,
                    eta=0,
                    downloaded_bytes=size,
                    total_bytes=size,
                    file_path=file_path,
                    error="",
                    finished_at=utc_now(),
                )
                self.progress_changed.emit(
                    job.id,
                    {
                        "phase": "completed",
                        "fraction": 1.0,
                        "downloaded_bytes": size,
                        "total_bytes": size,
                        "message": "Completado y verificado",
                    },
                )
                # Ejecutar complementos post-descarga
                self._run_plugins(
                    job_id=job.id,
                    output_path=Path(file_path),
                    media=media,
                    options=options,
                    result=result,
                )
                return

            final = self.tools.finalize(
                source_path,
                output_dir=output_dir,
                base_name=base_name,
                mode=options.mode,
                container=options.container,
                allow_conversion=options.allow_conversion,
                embed_metadata=options.embed_metadata,
                metadata={
                    "title": media.title,
                    "author": media.author,
                    "date": media.date_label,
                    "description": media.description,
                    "platform": media.platform,
                    "url": redact_url(media.webpage_url or media.url),
                },
                thumbnail_path=thumbnail,
                subtitle_paths=result.sidecars,
                chapters=media.chapters,
                staging_dir=staging_dir,
                cancel_event=self.cancel_event,
                progress_cb=self._processing_progress,
            )
            self._emit_progress(
                {
                    "phase": "verifying",
                    "fraction": 0.99,
                    "message": "Verificando integridad con FFprobe",
                },
                force_db=True,
            )
            report = verify_file(
                self.tools,
                final.output_path,
                options.mode,
                expected_duration=media.duration,
                expected_width=video_format.width if video_format else None,
                expected_height=video_format.height if video_format else None,
            )
            assert_verified(report)
            if options.write_metadata_json:
                payload = build_metadata_payload(
                    media=media,
                    options=options,
                    job_id=job.id,
                    output_path=final.output_path,
                    report=report,
                    selection_summary=selection.summary(),
                    converted=final.converted,
                    remuxed=final.remuxed,
                    warnings=result.warnings + final.warnings,
                )
                try:
                    write_metadata_json(final.output_path, payload)
                except OSError:
                    logger.exception("No se pudo escribir el JSON de metadatos para %s", final.output_path.name)
            try:
                if staging_dir.exists():
                    shutil.rmtree(staging_dir, ignore_errors=False)
            except OSError:
                logger.warning("No se pudo limpiar el área temporal del trabajo %s", job.id)
            size = final.output_path.stat().st_size
            status = "completed"
            file_path = str(final.output_path)
            self.database.update_job(
                job.id,
                status="completed",
                progress=100.0,
                speed=None,
                eta=0,
                downloaded_bytes=size,
                total_bytes=size,
                file_path=file_path,
                error="",
                finished_at=utc_now(),
            )
            self.progress_changed.emit(
                job.id,
                {
                    "phase": "completed",
                    "fraction": 1.0,
                    "downloaded_bytes": size,
                    "total_bytes": size,
                    "message": "Completado y verificado",
                },
            )
            # Ejecutar complementos post-descarga (p. ej. exportación a Blender)
            self._run_plugins(
                job_id=job.id,
                output_path=final.output_path,
                media=media,
                options=options,
                result=result,
            )
        except DownloadCancelled as exc:
            if self.shutdown_event.is_set():
                status = "paused"
                error = "La aplicación se cerró durante la descarga. Puedes reanudarla."
            elif self.pause_event.is_set():
                status = "paused"
                error = ""
            else:
                status = "cancelled"
                error = str(exc) or "Descarga cancelada por el usuario."
            self.database.update_job(
                job.id,
                status=status,
                error=error,
                speed=None,
                eta=None,
                finished_at=utc_now(),
            )
        except Exception as exc:
            info = friendly_error(exc)
            error = _sanitize(f"{info.title}: {info.message}")
            logger.warning("Trabajo %s falló: %s", job.id, error)
            try:
                self.database.update_job(
                    job.id,
                    status="failed",
                    error=error,
                    speed=None,
                    eta=None,
                    finished_at=utc_now(),
                )
            except Exception:
                logger.exception("No se pudo actualizar el estado fallido del trabajo %s", job.id)
        finally:
            self.finished_job.emit(job.id, status, error, file_path)


class QueueManager(QObject):
    job_started = Signal(str)
    job_progress = Signal(str, object)
    job_finished = Signal(str, str, str, str)
    queue_changed = Signal()
    global_progress = Signal(float, int, int)
    log_message = Signal(str)

    def __init__(
        self,
        *,
        database: Database,
        paths,
        settings: Settings,
        tools: FFmpegTools,
        analyzer=None,
        plugins: PluginManager | None = None,
        parent: QObject | None = None,
    ):
        super().__init__(parent)
        self.database = database
        self.paths = paths
        self.settings = settings
        self.tools = tools
        self.analyzer = analyzer
        self.plugins = plugins
        self.max_concurrent = settings.max_concurrent
        self._threads: dict[str, JobThread] = {}
        self._active: set[str] = set()
        self._shutdown_event = threading.Event()
        self._stopping = False
        self._progress: dict[str, dict[str, Any]] = {}

    @property
    def active_count(self) -> int:
        return len(self._active)

    def set_max_concurrent(self, value: int) -> None:
        self.max_concurrent = max(1, min(6, int(value)))
        self._schedule()

    def enqueue(self, job: Job) -> Job:
        self.database.ensure_not_duplicate(job)
        self.database.add_job(job)
        self.queue_changed.emit()
        self._schedule()
        return job

    def enqueue_many(self, jobs: list[Job]) -> tuple[list[Job], list[Job]]:
        """Encola varios trabajos; devuelve ``(añadidos, duplicados)``."""
        added, duplicates = self.database.add_jobs(jobs)
        if added:
            self.queue_changed.emit()
            self._schedule()
        return added, duplicates

    def pause_job(self, job_id: str) -> None:
        job = self.database.get_job(job_id)
        if not job:
            return
        if job.status == "queued":
            self.database.update_job(job_id, status="paused", error="")
            self.queue_changed.emit()
            return
        thread = self._threads.get(job_id)
        if thread:
            thread.request_pause()
            self.log_message.emit(f"Pausa solicitada para «{job.title}».")

    def pause_all(self) -> None:
        for job in self.database.list_queue():
            if job.status in {"queued", "downloading"}:
                self.pause_job(job.id)
        self.queue_changed.emit()

    def remove_job(self, job_id: str) -> None:
        """Quita un trabajo de la cola y elimina sus archivos temporales."""
        job = self.database.get_job(job_id)
        if not job:
            return
        thread = self._threads.get(job_id)
        if thread:
            thread.request_cancel()
            thread.wait(10000)
        self.database.delete_job(job_id)
        staging = Path(job.staging_dir) if job.staging_dir else Path(job.output_dir) / ".dmd_staging" / job.id
        if staging.name == job.id and staging.parent.name == ".dmd_staging" and staging.is_dir():
            shutil.rmtree(staging, ignore_errors=True)
            try:
                staging.parent.rmdir()  # solo si quedó vacía
            except OSError:
                pass
        self.queue_changed.emit()

    def retry_job(self, job_id: str) -> None:
        job = self.database.get_job(job_id)
        if not job or job.status not in {"failed", "cancelled", "paused"}:
            return
        self.database.update_job(
            job_id,
            status="queued",
            error="",
            progress=0.0,
            speed=None,
            eta=None,
            downloaded_bytes=0,
            finished_at="",
        )
        self.queue_changed.emit()
        self._schedule()

    def resume_job(self, job_id: str) -> None:
        job = self.database.get_job(job_id)
        if not job or job.status not in {"queued", "paused"}:
            return
        self.database.update_job(job_id, status="queued", error="")
        self.queue_changed.emit()
        self._schedule()

    def resume_all(self) -> None:
        for job in self.database.list_queue():
            if job.status == "paused":
                self.database.update_job(job.id, status="queued", error="")
        self.queue_changed.emit()
        self._schedule()

    def cancel_job(self, job_id: str) -> None:
        job = self.database.get_job(job_id)
        if not job:
            return
        if job.status == "queued":
            self.database.update_job(
                job_id,
                status="cancelled",
                error="Cancelada antes de iniciar.",
                finished_at=utc_now(),
            )
            self.queue_changed.emit()
            return
        thread = self._threads.get(job_id)
        if thread:
            thread.request_cancel()
            self.log_message.emit(f"Cancelación solicitada para «{job.title}».")

    def _schedule(self) -> None:
        if self._stopping:
            return
        if self._shutdown_event.is_set():
            return
        for job in self.database.list_queue():
            if len(self._active) >= self.max_concurrent:
                break
            if job.status != "queued" or job.id in self._active:
                continue
            self._start(job)

    def _start(self, job: Job) -> None:
        if job.id in self._threads or job.id in self._active:
            return
        self._active.add(job.id)
        self._progress[job.id] = {"fraction": 0.0, "phase": "queued", "message": "Preparando"}
        thread = JobThread(
            job,
            database=self.database,
            paths=self.paths,
            settings=self.settings,
            tools=self.tools,
            shutdown_event=self._shutdown_event,
            analyzer=self.analyzer,
            engine=engine_from(self.paths, self.settings),
            plugins=self.plugins,
            parent=self,
        )
        thread.job_updated.connect(lambda _id: self.queue_changed.emit())
        self._threads[job.id] = thread
        thread.started_job.connect(self._on_started)
        thread.progress_changed.connect(self._on_progress)
        thread.finished_job.connect(self._on_finished)
        thread.finished.connect(lambda job_id=job.id: self._on_thread_finished(job_id))
        thread.start()
        self.queue_changed.emit()
        self._update_global()

    def _on_started(self, job_id: str) -> None:
        self.job_started.emit(job_id)
        self.queue_changed.emit()
        self._update_global()

    def _on_progress(self, job_id: str, payload: object) -> None:
        data = dict(payload) if isinstance(payload, dict) else {}
        self._progress[job_id] = data
        self.job_progress.emit(job_id, data)
        self._update_global()

    def _on_finished(self, job_id: str, status: str, error: str, file_path: str) -> None:
        self._active.discard(job_id)
        self._progress.pop(job_id, None)
        self.job_finished.emit(job_id, status, error, file_path)
        self.queue_changed.emit()
        self._update_global()
        self._schedule()

    def _on_thread_finished(self, job_id: str) -> None:
        thread = self._threads.pop(job_id, None)
        if thread is not None:
            thread.setParent(None)
            # Diferimos la destrucción para no borrar el QThread dentro de su
            # propia señal finished (provoca abortos con PySide6 en Windows).
            QTimer.singleShot(0, thread.deleteLater)

    def _update_global(self) -> None:
        fractions = [
            float(item.get("fraction") or 0.0)
            for item in self._progress.values()
            if item.get("fraction") is not None
        ]
        progress = (sum(fractions) / len(fractions)) if fractions else 0.0
        pending = self.database.counts().get("queued", 0)
        self.global_progress.emit(progress, len(self._active), pending)

    def shutdown(self, timeout: float = 15.0) -> None:
        self._stopping = True
        self._shutdown_event.set()
        for thread in list(self._threads.values()):
            thread.request_cancel()
        deadline = time.monotonic() + timeout
        for thread in list(self._threads.values()):
            remaining = max(0.0, deadline - time.monotonic())
            thread.wait(int(remaining * 1000))
        for job_id in list(self._active):
            try:
                self.database.update_job(
                    job_id,
                    status="paused",
                    error="La aplicación se cerró durante la descarga. Puedes reanudarla.",
                    speed=None,
                    eta=None,
                )
            except Exception:
                logger.exception("No se pudo pausar el trabajo %s al cerrar", job_id)
        self._active.clear()
