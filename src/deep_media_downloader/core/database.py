from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Iterator

from deep_media_downloader.core.errors import DuplicateDownloadError
from deep_media_downloader.core.logging_setup import get_logger
from deep_media_downloader.core.models import DownloadOptions, MediaInfo

logger = get_logger("database")

SCHEMA_VERSION = 1
ACTIVE_STATUSES = ("queued", "downloading", "paused")
HISTORY_STATUSES = ("completed", "failed", "cancelled")
ALL_STATUSES = ACTIVE_STATUSES + HISTORY_STATUSES


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def make_duplicate_key(url: str, options: DownloadOptions) -> str:
    payload = "|".join(
        [
            url.strip(),
            options.mode,
            options.quality,
            options.container,
            options.output_dir.strip().casefold(),
        ]
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


@dataclass(slots=True)
class Job:
    id: str
    url: str
    title: str
    platform: str
    mode: str
    profile: str
    quality: str
    container: str
    output_dir: str
    options_json: str
    media_json: str
    status: str = "queued"
    progress: float = 0.0
    speed: float | None = None
    eta: int | None = None
    downloaded_bytes: int = 0
    total_bytes: int | None = None
    file_path: str = ""
    error: str = ""
    attempts: int = 0
    created_at: str = field(default_factory=utc_now)
    updated_at: str = field(default_factory=utc_now)
    started_at: str = ""
    finished_at: str = ""
    duplicate_key: str = ""
    staging_dir: str = ""

    def options(self) -> DownloadOptions:
        try:
            return DownloadOptions.from_dict(json.loads(self.options_json or "{}"))
        except (ValueError, TypeError):
            return DownloadOptions(
                mode=self.mode,
                profile=self.profile,
                quality=self.quality,
                container=self.container,
                output_dir=self.output_dir,
            )

    def media(self) -> MediaInfo | None:
        try:
            return MediaInfo.from_json(self.media_json) if self.media_json else None
        except (ValueError, TypeError):
            return None

    @property
    def needs_analysis(self) -> bool:
        """Trabajos añadidos en lote o desde listas: se analizan al empezar."""
        return not (self.media_json or "").strip() or self.media_json.strip() == "{}"

    @property
    def mode_label(self) -> str:
        return {
            "video_audio": "Vídeo + audio",
            "video": "Solo vídeo",
            "audio": "Solo audio",
        }.get(self.mode, self.mode)

    @property
    def status_label(self) -> str:
        return {
            "queued": "En cola",
            "downloading": "Descargando",
            "paused": "En pausa",
            "completed": "Completado",
            "failed": "Error",
            "cancelled": "Cancelado",
        }.get(self.status, self.status)

    @property
    def size_label(self) -> str:
        from deep_media_downloader.core.models import human_size

        return human_size(self.total_bytes or self.downloaded_bytes)

    @classmethod
    def new(
        cls,
        *,
        url: str,
        media: MediaInfo,
        options: DownloadOptions,
        title: str | None = None,
    ) -> "Job":
        job_id = uuid.uuid4().hex
        options_json = json.dumps(options.to_dict(), ensure_ascii=False)
        return cls(
            id=job_id,
            url=url,
            title=title or media.display_title,
            platform=media.platform,
            mode=options.mode,
            profile=options.profile,
            quality=options.quality,
            container=options.container,
            output_dir=options.output_dir,
            options_json=options_json,
            media_json=media.to_json(),
            duplicate_key=make_duplicate_key(url, options),
        )


def pending_job(*, url: str, options: DownloadOptions, title: str = "", platform: str = "") -> Job:
    """Crea un trabajo sin ficha técnica; el hilo de la cola lo analizará.

    Permite encolar cientos de elementos de una lista sin bloquear la interfaz.
    """
    options_json = json.dumps(options.to_dict(), ensure_ascii=False)
    return Job(
        id=uuid.uuid4().hex,
        url=url,
        title=title or url,
        platform=platform,
        mode=options.mode,
        profile=options.profile,
        quality=options.quality,
        container=options.container,
        output_dir=options.output_dir,
        options_json=options_json,
        media_json="",
        duplicate_key=make_duplicate_key(url, options),
    )


class Database:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self.initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA synchronous=NORMAL")
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA busy_timeout=30000")
        return connection

    @contextmanager
    def _session(self) -> Iterator[sqlite3.Connection]:
        """Abre una conexión, confirma o revierte y la cierra siempre.

        ``with sqlite3.connect(...)`` solo gestiona la transacción: no cierra la
        conexión. Sin cierre explícito se acumulaban manejadores abiertos sobre
        el archivo WAL en Windows.
        """
        with self._lock:
            connection = self._connect()
            try:
                yield connection
                connection.commit()
            except Exception:
                connection.rollback()
                raise
            finally:
                connection.close()

    def initialize(self) -> None:
        with self._session() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    url TEXT NOT NULL,
                    title TEXT NOT NULL DEFAULT '',
                    platform TEXT NOT NULL DEFAULT '',
                    mode TEXT NOT NULL,
                    profile TEXT NOT NULL,
                    quality TEXT NOT NULL,
                    container TEXT NOT NULL,
                    output_dir TEXT NOT NULL,
                    options_json TEXT NOT NULL DEFAULT '{}',
                    media_json TEXT NOT NULL DEFAULT '{}',
                    status TEXT NOT NULL DEFAULT 'queued',
                    progress REAL NOT NULL DEFAULT 0,
                    speed REAL,
                    eta INTEGER,
                    downloaded_bytes INTEGER NOT NULL DEFAULT 0,
                    total_bytes INTEGER,
                    file_path TEXT NOT NULL DEFAULT '',
                    error TEXT NOT NULL DEFAULT '',
                    attempts INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    started_at TEXT NOT NULL DEFAULT '',
                    finished_at TEXT NOT NULL DEFAULT '',
                    duplicate_key TEXT NOT NULL DEFAULT '',
                    staging_dir TEXT NOT NULL DEFAULT ''
                );
                CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status);
                CREATE INDEX IF NOT EXISTS idx_jobs_created ON jobs(created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_jobs_duplicate ON jobs(duplicate_key);
                CREATE TABLE IF NOT EXISTS library_cache (
                    path TEXT PRIMARY KEY,
                    size INTEGER NOT NULL,
                    mtime REAL NOT NULL,
                    probe_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )
            connection.execute(
                "INSERT INTO meta(key, value) VALUES('schema_version', ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (str(SCHEMA_VERSION),),
            )

    def add_job(self, job: Job) -> None:
        data = asdict(job)
        columns = ", ".join(data.keys())
        placeholders = ", ".join(f":{key}" for key in data)
        with self._session() as connection:
            connection.execute(f"INSERT INTO jobs ({columns}) VALUES ({placeholders})", data)

    def update_job(self, job_id: str, **fields: Any) -> None:
        allowed = {
            "status",
            "progress",
            "speed",
            "eta",
            "downloaded_bytes",
            "total_bytes",
            "file_path",
            "error",
            "attempts",
            "started_at",
            "finished_at",
            "staging_dir",
            "title",
            "platform",
            "media_json",
        }
        clean = {key: value for key, value in fields.items() if key in allowed}
        if not clean:
            return
        clean["updated_at"] = utc_now()
        assignments = ", ".join(f"{key}=:{key}" for key in clean)
        clean["job_id"] = job_id
        with self._session() as connection:
            connection.execute(f"UPDATE jobs SET {assignments} WHERE id=:job_id", clean)

    def get_job(self, job_id: str) -> Job | None:
        with self._session() as connection:
            row = connection.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        return self._row_to_job(row) if row else None

    def list_jobs(self, statuses: Iterable[str] | None = None, *, limit: int = 500) -> list[Job]:
        query = "SELECT * FROM jobs"
        params: list[Any] = []
        if statuses:
            values = tuple(statuses)
            query += f" WHERE status IN ({','.join('?' for _ in values)})"
            params.extend(values)
        query += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)
        with self._session() as connection:
            rows = connection.execute(query, params).fetchall()
        return [self._row_to_job(row) for row in rows]

    def list_queue(self) -> list[Job]:
        with self._session() as connection:
            rows = connection.execute(
                "SELECT * FROM jobs WHERE status IN ('queued','downloading','paused') "
                "ORDER BY CASE status WHEN 'downloading' THEN 0 WHEN 'queued' THEN 1 ELSE 2 END, created_at ASC"
            ).fetchall()
        return [self._row_to_job(row) for row in rows]

    def list_history(self, *, search: str = "", status: str = "", limit: int = 1000) -> list[Job]:
        query = "SELECT * FROM jobs WHERE status IN ('completed','failed','cancelled')"
        params: list[Any] = []
        if status in HISTORY_STATUSES:
            query += " AND status=?"
            params.append(status)
        if search.strip():
            query += " AND (title LIKE ? OR url LIKE ? OR file_path LIKE ?)"
            token = f"%{search.strip()}%"
            params.extend([token, token, token])
        query += " ORDER BY COALESCE(NULLIF(finished_at, ''), updated_at) DESC LIMIT ?"
        params.append(limit)
        with self._session() as connection:
            rows = connection.execute(query, params).fetchall()
        return [self._row_to_job(row) for row in rows]

    def find_duplicate(self, job: Job) -> Job | None:
        with self._session() as connection:
            rows = connection.execute(
                "SELECT * FROM jobs WHERE duplicate_key=? ORDER BY created_at DESC", (job.duplicate_key,)
            ).fetchall()
        for row in rows:
            candidate = self._row_to_job(row)
            if candidate.id == job.id:
                continue
            if candidate.status in {"queued", "downloading", "paused"}:
                return candidate
            if candidate.status == "completed":
                if candidate.file_path and Path(candidate.file_path).is_file():
                    return candidate
        return None

    def add_jobs(self, jobs: list[Job], *, skip_duplicates: bool = True) -> tuple[list[Job], list[Job]]:
        """Inserta varios trabajos en una única transacción.

        Devuelve ``(añadidos, duplicados)``.
        """
        added: list[Job] = []
        duplicates: list[Job] = []
        seen_keys: set[str] = set()
        for job in jobs:
            if skip_duplicates and (job.duplicate_key in seen_keys or self.find_duplicate(job)):
                duplicates.append(job)
                continue
            seen_keys.add(job.duplicate_key)
            added.append(job)
        if added:
            with self._session() as connection:
                for job in added:
                    data = asdict(job)
                    columns = ", ".join(data.keys())
                    placeholders = ", ".join(f":{key}" for key in data)
                    connection.execute(f"INSERT INTO jobs ({columns}) VALUES ({placeholders})", data)
        return added, duplicates

    def ensure_not_duplicate(self, job: Job) -> None:
        duplicate = self.find_duplicate(job)
        if duplicate:
            raise DuplicateDownloadError(
                f"Ya existe una descarga equivalente: «{duplicate.title}» ({duplicate.status_label})."
            )

    def recover_interrupted(self) -> int:
        now = utc_now()
        with self._session() as connection:
            cursor = connection.execute(
                "UPDATE jobs SET status='paused', error=?, updated_at=? WHERE status='downloading'",
                ("La aplicación se cerró durante la descarga. Puedes reanudarla.", now),
            )
            return cursor.rowcount

    def delete_job(self, job_id: str) -> None:
        with self._session() as connection:
            connection.execute("DELETE FROM jobs WHERE id=?", (job_id,))

    def clear_history(self) -> int:
        with self._session() as connection:
            cursor = connection.execute(
                "DELETE FROM jobs WHERE status IN ('completed','failed','cancelled')"
            )
            return cursor.rowcount

    def counts(self) -> dict[str, int]:
        with self._session() as connection:
            rows = connection.execute("SELECT status, COUNT(*) AS n FROM jobs GROUP BY status").fetchall()
        counts = {status: 0 for status in ALL_STATUSES}
        for row in rows:
            counts[str(row["status"])] = int(row["n"])
        return counts

    def library_get(self, path: str, size: int, mtime: float) -> dict[str, Any] | None:
        with self._session() as connection:
            row = connection.execute(
                "SELECT * FROM library_cache WHERE path=? AND size=? AND mtime=?",
                (path, size, mtime),
            ).fetchone()
        if not row:
            return None
        try:
            parsed = json.loads(row["probe_json"])
        except (TypeError, ValueError):
            return None
        return parsed if isinstance(parsed, dict) else None

    def library_put(self, path: str, size: int, mtime: float, probe: dict[str, Any]) -> None:
        with self._session() as connection:
            connection.execute(
                "INSERT INTO library_cache(path,size,mtime,probe_json,updated_at) VALUES(?,?,?,?,?) "
                "ON CONFLICT(path) DO UPDATE SET size=excluded.size, mtime=excluded.mtime, "
                "probe_json=excluded.probe_json, updated_at=excluded.updated_at",
                (path, size, mtime, json.dumps(probe, ensure_ascii=False), utc_now()),
            )

    def library_prune(self, existing_paths: set[str]) -> None:
        with self._session() as connection:
            rows = connection.execute("SELECT path FROM library_cache").fetchall()
            stale = [row["path"] for row in rows if row["path"] not in existing_paths]
            for path in stale:
                connection.execute("DELETE FROM library_cache WHERE path=?", (path,))

    @staticmethod
    def _row_to_job(row: sqlite3.Row) -> Job:
        data = dict(row)
        allowed = {item for item in Job.__dataclass_fields__}
        return Job(**{key: value for key, value in data.items() if key in allowed})
