"""Sistema de complementos para post-procesamiento de descargas.

Los complementos permiten extender la aplicación sin modificar el núcleo.
Cada complemento expone un gancho ``post_download`` que se ejecuta después de
que un trabajo finaliza correctamente, recibiendo la ruta del archivo de
salida, el contexto del trabajo y los metadatos.

Ejemplo de complemento incorporado: ``blender_export``, que prepara el archivo
para el secuenciador de video de Blender (secuencia de imagen + metadatos).
"""

from __future__ import annotations

import importlib
import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Protocol

logger = logging.getLogger("plugins")


class PluginContext(Protocol):
    """Contexto mínimo que recibe cada complemento."""

    output_path: Path
    job_id: str
    title: str
    platform: str
    mode: str
    container: str
    metadata: dict[str, Any]
    settings: dict[str, Any]


@dataclass(slots=True)
class PluginResult:
    ok: bool
    message: str = ""
    files: list[Path] = field(default_factory=list)


class Plugin(Protocol):
    """Interfaz de un complemento."""

    name: str

    def post_download(self, context: PluginContext) -> PluginResult:
        ...


class PluginManager:
    """Gestiona el registro y ejecución de complementos."""

    def __init__(self) -> None:
        self._plugins: dict[str, Plugin] = {}
        self._enabled: set[str] = set()

    def register(self, plugin: Plugin, *, enabled: bool = True) -> None:
        self._plugins[plugin.name] = plugin
        if enabled:
            self._enabled.add(plugin.name)

    def unregister(self, name: str) -> None:
        self._plugins.pop(name, None)
        self._enabled.discard(name)

    def enable(self, name: str) -> None:
        if name in self._plugins:
            self._enabled.add(name)

    def disable(self, name: str) -> None:
        self._enabled.discard(name)

    def is_enabled(self, name: str) -> bool:
        return name in self._enabled

    def list_plugins(self) -> list[str]:
        return sorted(self._plugins.keys())

    def run_post_download(
        self,
        *,
        output_path: Path,
        job_id: str,
        title: str,
        platform: str,
        mode: str,
        container: str,
        metadata: dict[str, Any],
        settings: dict[str, Any],
    ) -> list[PluginResult]:
        """Ejecuta todos los complementos habilitados para el evento post_download."""
        results: list[PluginResult] = []
        context = _SimpleContext(
            output_path=output_path,
            job_id=job_id,
            title=title,
            platform=platform,
            mode=mode,
            container=container,
            metadata=metadata,
            settings=settings,
        )
        for name in sorted(self._enabled):
            plugin = self._plugins.get(name)
            if plugin is None:
                continue
            try:
                result = plugin.post_download(context)
                results.append(result)
                if result.ok:
                    logger.info("Complemento %s completado para %s", name, job_id)
                else:
                    logger.warning("Complemento %s falló para %s: %s", name, job_id, result.message)
            except Exception as exc:  # un complemento nunca debe detener la cola
                logger.exception("Complemento %s lanzó excepción para %s", name, job_id)
                results.append(PluginResult(ok=False, message=str(exc)))
        return results

    def load_builtin(self) -> None:
        """Carga los complementos incorporados de la aplicación."""
        try:
            from deep_media_downloader.core.blender_export import BlenderExportPlugin

            self.register(BlenderExportPlugin(), enabled=False)
        except Exception as exc:  # pragma: no cover - opcional
            logger.info("No se pudo cargar el complemento de Blender: %s", exc)


@dataclass(slots=True)
class _SimpleContext:
    output_path: Path
    job_id: str
    title: str
    platform: str
    mode: str
    container: str
    metadata: dict[str, Any]
    settings: dict[str, Any]
