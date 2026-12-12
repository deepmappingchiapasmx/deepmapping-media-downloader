from __future__ import annotations

import re
import unicodedata
from pathlib import Path

WINDOWS_FORBIDDEN = '<>:"/\\|?*'
WINDOWS_RESERVED = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
_WHITESPACE = re.compile(r"\s+")
_TEMPLATE_TOKEN = re.compile(r"\{([a-zA-Z_]+)\}")


class FilenameError(ValueError):
    pass


def sanitize_component(value: str, *, fallback: str = "Sin titulo", max_length: int = 180) -> str:
    """Sanea un componente de nombre conservando Unicode, acentos y espacios."""
    text = unicodedata.normalize("NFC", str(value or ""))
    text = _CONTROL.sub("", text)
    for char in WINDOWS_FORBIDDEN:
        text = text.replace(char, "_")
    text = text.replace("\t", " ")
    text = _WHITESPACE.sub(" ", text).strip()
    text = text.rstrip(" .")
    if not text or text in {".", ".."}:
        text = fallback
    if text.upper().split(".")[0] in WINDOWS_RESERVED:
        text = f"_{text}"
    if len(text) > max_length:
        text = text[:max_length].rstrip(" .")
    if not text:
        text = fallback
    return text


def sanitize_filename(value: str, *, extension: str | None = None, fallback: str = "Sin titulo") -> str:
    text = unicodedata.normalize("NFC", str(value or ""))
    if extension is not None:
        ext = extension.strip().lstrip(".")
        if ext:
            text = f"{Path(text).stem if text else fallback}.{ext}"
    text = sanitize_component(text, fallback=fallback, max_length=220)
    return text


def validate_template(template: str) -> str:
    template = (template or "").strip()
    if not template:
        raise FilenameError("La plantilla de nombre no puede estar vacía.")
    if any(char in template for char in '<>:"/\\|?*'):
        raise FilenameError("La plantilla de nombre contiene caracteres no permitidos.")
    if template.startswith(".") or template in {".", ".."}:
        raise FilenameError("La plantilla de nombre no puede empezar por punto.")
    if len(template) > 200:
        raise FilenameError("La plantilla de nombre es demasiado larga.")
    return template


def build_basename(
    *,
    title: str,
    template: str = "{title}",
    author: str = "",
    date: str = "",
    resolution: str = "",
    platform: str = "",
    media_id: str = "",
    fallback: str = "Sin titulo",
) -> str:
    template = validate_template(template)
    values = {
        "title": title or fallback,
        "author": author or "",
        "date": date or "",
        "resolution": resolution or "",
        "platform": platform or "",
        "id": media_id or "",
    }
    def replace(match: re.Match[str]) -> str:
        key = match.group(1)
        return str(values.get(key, ""))
    rendered = _TEMPLATE_TOKEN.sub(replace, template)
    rendered = sanitize_component(rendered, fallback="", max_length=180)
    if not rendered.strip(" ._"):
        rendered = sanitize_component(title or fallback)
    return rendered


def unique_path(directory: Path, stem: str, extension: str, *, reserved: set[Path] | None = None) -> Path:
    directory = Path(directory)
    extension = extension.strip().lstrip(".")
    stem = sanitize_component(stem, max_length=180)
    reserved = reserved or set()
    def candidate(index: int) -> Path:
        suffix = "" if index == 0 else f" ({index})"
        base = f"{stem}{suffix}"
        if extension:
            return directory / f"{base}.{extension}"
        return directory / base
    index = 0
    while True:
        path = candidate(index)
        key = str(path).casefold()
        if not path.exists() and all(str(item).casefold() != key for item in reserved):
            return path
        index += 1
        if index > 9999:
            raise FilenameError("No se pudo generar un nombre de archivo único.")


def ensure_within_directory(path: Path, directory: Path) -> Path:
    root = directory.resolve()
    candidate = path.resolve()
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise FilenameError("La ruta de salida queda fuera de la carpeta de destino.") from exc
    return candidate


def extension_from_mime(content_type: str) -> str:
    mime = (content_type or "").split(";")[0].strip().lower()
    return {
        "video/mp4": "mp4",
        "video/webm": "webm",
        "video/x-matroska": "mkv",
        "video/quicktime": "mov",
        "video/mp2t": "ts",
        "video/x-msvideo": "avi",
        "audio/mp4": "m4a",
        "audio/aac": "aac",
        "audio/mpeg": "mp3",
        "audio/ogg": "ogg",
        "audio/opus": "opus",
        "audio/flac": "flac",
        "audio/wav": "wav",
        "audio/x-wav": "wav",
    }.get(mime, "")
