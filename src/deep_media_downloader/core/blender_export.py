"""Complemento para exportar descargas a formato listo para Blender.

Prepara el archivo de video para el **Video Sequencer (VSE)** de Blender:

1. Extrae una **secuencia de imágenes** (PNG por defecto) a los FPS indicados,
   ideal para editar en Blender sin códecs intermedios.
2. Genera un archivo ``metadata.json`` con título, plataforma, duración,
   resolución, FPS y metadatos originales.
3. Genera un script Python de Blender (``import_to_blender.py``) que importa
   automáticamente la secuencia y los metadatos en el secuenciador.

Está desactivado por defecto. Actívalo desde el gestor de complementos o
desde Configuración si trabajas con Blender.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from deep_media_downloader.core.ffmpeg_tools import FFmpegTools
from deep_media_downloader.core.logging_setup import get_logger
from deep_media_downloader.core.plugins import Plugin, PluginResult
from deep_media_downloader.core.models import human_size, human_duration

logger = get_logger("plugin.blender")


class BlenderExportPlugin(Plugin):
    name = "blender_export"

    def __init__(self, ffmpeg: FFmpegTools | None = None):
        self.ffmpeg = ffmpeg

    def post_download(self, context) -> PluginResult:
        output_path = context.output_path
        if not output_path or not output_path.is_file():
            return PluginResult(ok=False, message="No hay archivo de salida para exportar a Blender.")

        # Obtener configuración del contexto
        settings = context.settings or {}
        fps = int(settings.get("image_sequence_fps", 24) or 24)
        fmt = str(settings.get("image_sequence_format", "png") or "png")
        if fmt not in {"png", "jpg", "exr", "tiff", "dpx"}:
            fmt = "png"

        staging = output_path.parent / f".dmd_blender_{context.job_id}"
        staging.mkdir(parents=True, exist_ok=True)

        created: list[Path] = []

        try:
            # 1. Secuencia de imágenes para Blender VSE
            seq_dir = staging / "sequence"
            seq_dir.mkdir(parents=True, exist_ok=True)
            pattern = str(seq_dir / f"frame_%06d.{fmt}")

            ffmpeg_cmd = [
                "-i", str(output_path),
                "-vf", f"fps={fps}",
                "-start_number", "0",
                pattern,
            ]

            if self.ffmpeg and self.ffmpeg.ffmpeg:
                completed = subprocess.run(
                    [str(self.ffmpeg.ffmpeg), "-hide_banner", "-nostdin", "-y", *ffmpeg_cmd],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                )
                if completed.returncode != 0:
                    logger.warning("FFmpeg no pudo generar la secuencia de imagen: %s", completed.stderr[:500])
                    return PluginResult(
                        ok=False,
                        message=f"FFmpeg falló al extraer frames: {completed.stderr[:200]}",
                    )
            else:
                return PluginResult(ok=False, message="FFmpeg no está disponible para el complemento de Blender.")

            frames = sorted(seq_dir.iterdir())
            created.extend(frames)

            # 2. Metadatos para Blender
            probe = None
            if self.ffmpeg:
                try:
                    probe = self.ffmpeg.probe(output_path)
                except Exception:
                    probe = None

            metadata = {
                "source": str(output_path),
                "title": context.title,
                "platform": context.platform,
                "mode": context.mode,
                "container": context.container,
                "fps": fps,
                "frame_count": len(frames),
                "sequence_dir": str(seq_dir),
                "sequence_pattern": f"frame_%06d.{fmt}",
                "duration": probe.duration if probe else None,
                "resolution": probe.resolution if probe else "",
                "video_codec": probe.video_codec if probe else "",
                "audio_codec": probe.audio_codec if probe else "",
                "file_size": output_path.stat().st_size if output_path.exists() else 0,
                "file_size_human": human_size(output_path.stat().st_size) if output_path.exists() else "—",
                "duration_human": human_duration(probe.duration) if probe and probe.duration else "—",
                "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            }

            meta_path = staging / "metadata.json"
            meta_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
            created.append(meta_path)

            # 3. Script de importación para Blender
            blender_script = self._generate_blender_script(seq_dir, fmt, fps, metadata, output_path.stem)
            script_path = staging / "import_to_blender.py"
            script_path.write_text(blender_script, encoding="utf-8")
            created.append(script_path)

            return PluginResult(
                ok=True,
                message=f"Exportación a Blender lista: {len(frames)} frames en {seq_dir.name}.",
                files=created,
            )

        except Exception as exc:  # pragma: no cover - defensivo
            logger.exception("Error en complemento Blender para %s", context.job_id)
            return PluginResult(ok=False, message=str(exc))

    @staticmethod
    def _generate_blender_script(
        seq_dir: Path,
        fmt: str,
        fps: int,
        metadata: dict[str, Any],
        stem: str,
    ) -> str:
        return f'''# -*- coding: utf-8 -*-
# Script generado por Deep Media Downloader (complemento blender_export)
# Ejecutar dentro de Blender (Editor de Texto o consola de Python)

import bpy
import os
import json

SEQ_DIR = r"{str(seq_dir)}"
FPS = {fps}
FMT = "{fmt}"
STEM = r"{stem}"
META_PATH = os.path.join(SEQ_DIR, "..", "metadata.json")

def clear_sequencer():
    scene = bpy.context.scene
    if not scene.sequence_editor:
        scene.sequence_editor_create()
    for seq in list(scene.sequence_editor.sequences_all):
        scene.sequence_editor.sequences.remove(seq)

def import_sequence():
    scene = bpy.context.scene
    scene.render.fps = FPS
    scene.render.fps_base = 1.0

    if not scene.sequence_editor:
        scene.sequence_editor_create()

    # Buscar frames
    import glob
    pattern = os.path.join(SEQ_DIR, f"frame_*." + FMT)
    files = sorted(glob.glob(pattern))
    if not files:
        print("No se encontraron frames en:", SEQ_DIR)
        return

    print(f"Importando {{len(files)}} frames a Blender VSE...")
    strip = scene.sequence_editor.sequences.new_image(
        name=STEM,
        filepath=files[0],
        channel=1,
        frame_start=1,
    )
    # Blender detecta la secuencia automáticamente por el patrón de nombres
    strip.frame_final_duration = len(files)
    print("Secuencia importada:", strip.name)

def load_metadata():
    if os.path.exists(META_PATH):
        with open(META_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        print("Metadatos de Deep Media Downloader:")
        for key, value in data.items():
            print(f"  {{key}}: {{value}}")
    else:
        print("No se encontró metadata.json")

if __name__ == "__main__":
    clear_sequencer()
    import_sequence()
    load_metadata()
    print("Listo para editar en Blender Video Sequencer.")
'''
