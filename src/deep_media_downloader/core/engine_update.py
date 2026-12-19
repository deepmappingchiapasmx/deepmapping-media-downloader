"""Actualización en caliente del motor de descargas (yt-dlp + yt-dlp-ejs).

Las plataformas cambian a menudo y yt-dlp publica correcciones casi cada
semana. Un ejecutable empaquetado no puede usar ``pip``, así que este módulo
descarga las ruedas oficiales de PyPI (paquetes puros de Python), verifica su
SHA-256, las extrae en ``<datos>/runtime/engine/<versión>`` y, en el siguiente
arranque, las antepone a la copia empaquetada mediante un *finder* de
importación. Si la versión instalada falla al importarse se descarta y se
vuelve a la copia empaquetada.

No ejecuta código de terceros fuera de esos paquetes ni toca el sistema.
"""

from __future__ import annotations

import hashlib
import importlib.abc
import importlib.machinery
import io
import json
import re
import shutil
import sys
import threading
import zipfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any, Callable

import requests

from deep_media_downloader.core.engine import USER_AGENT, reset_extractor_cache
from deep_media_downloader.core.logging_setup import get_logger

logger = get_logger("engine-update")

PACKAGES = ("yt_dlp", "yt_dlp_ejs")
PYPI_JSON = "https://pypi.org/pypi/{name}/json"
PYPI_VERSION_JSON = "https://pypi.org/pypi/{name}/{version}/json"
MAX_WHEEL_BYTES = 60 * 1024 * 1024
_EJS_PIN = re.compile(r"^Requires-Dist:\s*yt-dlp-ejs\s*==\s*([0-9][0-9A-Za-z.\-+]*)", re.MULTILINE)

ProgressCallback = Callable[[str], None]


class EngineUpdateError(RuntimeError):
    pass


def version_key(value: str | None) -> tuple[int, ...]:
    """Convierte ``2026.12.6`` en ``(2026, 12, 6)`` para comparar versiones."""
    numbers = re.findall(r"\d+", value or "")
    return tuple(int(item) for item in numbers[:4]) or (0,)


def bundled_version() -> str:
    """Versión de yt-dlp incluida en la aplicación (sin importarla)."""
    try:
        from importlib.metadata import version

        return version("yt-dlp")
    except Exception:
        return ""


@dataclass(slots=True)
class EngineState:
    bundled: str
    active: str
    installed: str
    source: str  # "bundled" | "updated"
    error: str = ""


class _OverrideFinder(importlib.abc.MetaPathFinder):
    """Resuelve ``yt_dlp`` y ``yt_dlp_ejs`` desde la carpeta actualizada.

    Se coloca al principio de ``sys.meta_path`` para adelantarse al importador
    congelado de PyInstaller, que de otro modo siempre serviría la copia
    empaquetada.
    """

    def __init__(self, root: Path):
        self.root = root

    def find_spec(  # noqa: D401 - API de importlib
        self,
        fullname: str,
        path: Sequence[str] | None = None,
        target: ModuleType | None = None,
    ) -> importlib.machinery.ModuleSpec | None:
        top = fullname.partition(".")[0]
        if top not in PACKAGES:
            return None
        if "." not in fullname:
            if not (self.root / top).is_dir():
                return None
            search = [str(self.root)]
        else:
            search = list(path or [])
            if not search or not any(str(item).startswith(str(self.root)) for item in search):
                return None
        return importlib.machinery.PathFinder.find_spec(fullname, search)


class EngineUpdater:
    def __init__(self, runtime_dir: Path, *, timeout: tuple[float, float] = (10, 60)):
        self.base = Path(runtime_dir) / "engine"
        self.timeout = timeout
        self._finder: _OverrideFinder | None = None
        self.active_version = ""
        self.activation_error = ""

    # ----------------------------------------------------------- estado local
    @property
    def current_file(self) -> Path:
        return self.base / "current.json"

    def installed_version(self) -> str:
        try:
            data = json.loads(self.current_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return ""
        version = str(data.get("version") or "")
        if version and (self.base / version / "yt_dlp" / "__init__.py").is_file():
            return version
        return ""

    def state(self) -> EngineState:
        bundled = bundled_version()
        installed = self.installed_version()
        active = self.active_version or bundled
        return EngineState(
            bundled=bundled or "desconocida",
            active=active or "desconocida",
            installed=installed,
            source="updated" if self.active_version else "bundled",
            error=self.activation_error,
        )

    # -------------------------------------------------------------- activación
    def activate(self) -> str:
        """Antepone la versión actualizada si es más reciente que la empaquetada.

        Debe llamarse antes del primer ``import yt_dlp``. Devuelve la versión
        activada o ``""`` si se usa la copia empaquetada.
        """
        installed = self.installed_version()
        if not installed:
            return ""
        if "yt_dlp" in sys.modules:
            logger.warning("yt-dlp ya estaba importado; la actualización se aplicará al reiniciar.")
            return ""
        bundled = bundled_version()
        if bundled and version_key(installed) <= version_key(bundled):
            logger.info("La copia empaquetada de yt-dlp (%s) es igual o más reciente que %s.", bundled, installed)
            return ""
        root = self.base / installed
        finder = _OverrideFinder(root)
        sys.meta_path.insert(0, finder)
        try:
            import yt_dlp.version  # noqa: F401  (validación de la instalación)

            loaded = str(yt_dlp.version.__version__)
        except Exception as exc:  # instalación dañada o incompatible
            self._deactivate(finder)
            self.activation_error = f"La actualización {installed} no se pudo cargar: {exc}"
            logger.warning(self.activation_error)
            return ""
        self._finder = finder
        self.active_version = loaded
        logger.info("Motor de descargas actualizado activo: yt-dlp %s", loaded)
        return loaded

    @staticmethod
    def _deactivate(finder: _OverrideFinder) -> None:
        try:
            sys.meta_path.remove(finder)
        except ValueError:
            pass
        for name in list(sys.modules):
            if name.partition(".")[0] in PACKAGES:
                sys.modules.pop(name, None)

    def reset(self) -> None:
        """Vuelve a la copia empaquetada en el próximo arranque."""
        try:
            self.current_file.unlink(missing_ok=True)
        except OSError:
            pass
        if self.base.is_dir():
            for child in self.base.iterdir():
                if child.is_dir():
                    shutil.rmtree(child, ignore_errors=True)

    # --------------------------------------------------------------- descarga
    def _get_json(self, url: str) -> dict[str, Any]:
        response = requests.get(url, timeout=self.timeout, headers={"User-Agent": USER_AGENT})
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, dict):
            raise EngineUpdateError("PyPI devolvió una respuesta inesperada.")
        return data

    def latest_version(self) -> str:
        data = self._get_json(PYPI_JSON.format(name="yt-dlp"))
        return str((data.get("info") or {}).get("version") or "")

    @staticmethod
    def _wheel_entry(data: dict[str, Any]) -> tuple[str, str, int]:
        for item in data.get("urls") or []:
            if not isinstance(item, dict):
                continue
            filename = str(item.get("filename") or "")
            if item.get("packagetype") == "bdist_wheel" and filename.endswith("py3-none-any.whl"):
                digest = str((item.get("digests") or {}).get("sha256") or "")
                url = str(item.get("url") or "")
                size = int(item.get("size") or 0)
                if url.startswith("https://") and len(digest) == 64:
                    return url, digest, size
        raise EngineUpdateError("No se encontró una rueda universal en PyPI.")

    def _download_wheel(self, name: str, version: str, cancel: threading.Event | None) -> bytes:
        data = self._get_json(PYPI_VERSION_JSON.format(name=name, version=version))
        url, digest, size = self._wheel_entry(data)
        if size and size > MAX_WHEEL_BYTES:
            raise EngineUpdateError(f"El paquete {name} es demasiado grande ({size} bytes).")
        buffer = io.BytesIO()
        hasher = hashlib.sha256()
        with requests.get(url, stream=True, timeout=self.timeout, headers={"User-Agent": USER_AGENT}) as response:
            response.raise_for_status()
            for chunk in response.iter_content(256 * 1024):
                if cancel is not None and cancel.is_set():
                    raise EngineUpdateError("Actualización cancelada.")
                if not chunk:
                    continue
                buffer.write(chunk)
                hasher.update(chunk)
                if buffer.tell() > MAX_WHEEL_BYTES:
                    raise EngineUpdateError(f"El paquete {name} supera el tamaño máximo permitido.")
        if hasher.hexdigest() != digest:
            raise EngineUpdateError(f"La firma SHA-256 de {name} {version} no coincide. Se descartó la descarga.")
        return buffer.getvalue()

    @staticmethod
    def _extract(wheel: bytes, package: str, target: Path) -> str:
        """Extrae solo el paquete indicado y devuelve el METADATA de la rueda."""
        metadata = ""
        with zipfile.ZipFile(io.BytesIO(wheel)) as archive:
            for info in archive.infolist():
                name = info.filename
                if name.endswith(".dist-info/METADATA"):
                    metadata = archive.read(info).decode("utf-8", errors="replace")
                    continue
                if not name.startswith(package + "/") or info.is_dir():
                    continue
                destination = (target / name).resolve()
                if not str(destination).startswith(str(target.resolve())):
                    raise EngineUpdateError("La rueda contiene rutas no válidas.")
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(archive.read(info))
        if not (target / package / "__init__.py").is_file():
            raise EngineUpdateError(f"La rueda no contiene el paquete {package}.")
        return metadata

    def install(
        self,
        version: str | None = None,
        *,
        progress: ProgressCallback | None = None,
        cancel: threading.Event | None = None,
    ) -> str:
        """Descarga e instala yt-dlp (y su yt-dlp-ejs fijado). Devuelve la versión."""

        def say(message: str) -> None:
            logger.info(message)
            if progress:
                progress(message)

        say("Consultando la última versión en PyPI…")
        version = version or self.latest_version()
        if not version:
            raise EngineUpdateError("No se pudo determinar la última versión de yt-dlp.")
        self.base.mkdir(parents=True, exist_ok=True)
        final_dir = self.base / version
        temp_dir = self.base / f".tmp-{version}"
        shutil.rmtree(temp_dir, ignore_errors=True)
        temp_dir.mkdir(parents=True)
        try:
            say(f"Descargando yt-dlp {version}…")
            wheel = self._download_wheel("yt-dlp", version, cancel)
            metadata = self._extract(wheel, "yt_dlp", temp_dir)
            match = _EJS_PIN.search(metadata)
            if match:
                ejs_version = match.group(1)
                say(f"Descargando yt-dlp-ejs {ejs_version}…")
                ejs_wheel = self._download_wheel("yt-dlp-ejs", ejs_version, cancel)
                self._extract(ejs_wheel, "yt_dlp_ejs", temp_dir)
            shutil.rmtree(final_dir, ignore_errors=True)
            temp_dir.replace(final_dir)
        except Exception:
            shutil.rmtree(temp_dir, ignore_errors=True)
            raise
        self.current_file.write_text(json.dumps({"version": version}), encoding="utf-8")
        # Conserva solo la versión activa y la nueva.
        for child in self.base.iterdir():
            if child.is_dir() and child.name not in {version, self.active_version} and not child.name.startswith("."):
                shutil.rmtree(child, ignore_errors=True)
        # La lista de extractores dedicados está en caché (lru_cache); invalídala
        # para que la nueva versión de yt-dlp sea reconocida sin reiniciar.
        reset_extractor_cache()
        say(f"yt-dlp {version} instalado. Reinicia la aplicación para usarlo.")
        return version
