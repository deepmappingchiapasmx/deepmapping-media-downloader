from __future__ import annotations

import ipaddress
import re
from urllib.parse import urlsplit, urlunsplit

from deep_media_downloader.core.errors import URLValidationError

MAX_URL_LENGTH = 8192
SUPPORTED_SCHEMES = {"http", "https"}
BLOCKED_SCHEMES = {
    "file",
    "ftp",
    "ftps",
    "sftp",
    "smb",
    "data",
    "javascript",
    "vbscript",
    "mailto",
    "blob",
    "about",
    "chrome",
    "ms-msdt",
}
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")
_VALID_HOST = re.compile(r"^[^\s/\\?#@]+$")
_LOCAL_NAMES = {"localhost", "localhost.localdomain"}


def _looks_like_ip(host: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        return ipaddress.ip_address(host)
    except ValueError:
        return None


def is_private_host(host: str) -> bool:
    host = host.strip("[]").lower()
    if host in _LOCAL_NAMES or host.endswith(".local"):
        return True
    address = _looks_like_ip(host)
    if address is not None:
        return not address.is_global
    return False


def validate_url(url: str, *, allow_private: bool = True) -> str:
    """Valida una URL remota. No descarga, no resuelve DNS.

    Solo se aceptan HTTP/HTTPS. Se rechazan credenciales embebidas, esquemas
    peligrosos y caracteres de control. Las URLs con token de consulta son
    válidas y nunca se registran completas.
    """
    if not isinstance(url, str):
        raise URLValidationError("La URL debe ser texto.")
    value = url.strip()
    if not value:
        raise URLValidationError("Introduce una URL para analizar.")
    if len(value) > MAX_URL_LENGTH:
        raise URLValidationError("La URL es demasiado larga (máximo 8192 caracteres).")
    if _CONTROL_CHARS.search(value):
        raise URLValidationError("La URL contiene caracteres de control no permitidos.")
    if any(char.isspace() for char in value):
        raise URLValidationError("La URL no puede contener espacios; codifícalos como %20.")
    if value.startswith("//"):
        raise URLValidationError("La URL debe incluir el esquema http:// o https://.")
    try:
        parts = urlsplit(value)
    except ValueError as exc:
        raise URLValidationError("La URL no tiene un formato válido.") from exc

    scheme = parts.scheme.lower()
    if scheme in BLOCKED_SCHEMES:
        raise URLValidationError(
            f"El esquema «{scheme}» no está permitido. Solo se admiten HTTP y HTTPS."
        )
    if scheme not in SUPPORTED_SCHEMES:
        raise URLValidationError(
            "Solo se admiten enlaces HTTP o HTTPS. Pega una URL completa que comience por https://."
        )
    if not parts.hostname:
        raise URLValidationError("La URL no incluye un nombre de host válido.")
    host = parts.hostname.strip().lower()
    if not _VALID_HOST.match(host):
        raise URLValidationError("El nombre de host de la URL no es válido.")
    if parts.username is not None or parts.password is not None:
        raise URLValidationError(
            "No se admiten credenciales embebidas en la URL. Usa una fuente que no requiera contraseña."
        )
    try:
        port = parts.port
    except ValueError as exc:
        raise URLValidationError("El puerto de la URL no es válido.") from exc
    if port is not None and not (1 <= port <= 65535):
        raise URLValidationError("El puerto de la URL está fuera de rango.")
    if not allow_private and is_private_host(host):
        raise URLValidationError("Las direcciones locales o privadas están deshabilitadas.")
    normalized = urlunsplit(
        (
            scheme,
            parts.netloc,
            parts.path or "/",
            parts.query,
            parts.fragment,
        )
    )
    return normalized


def redact_url(url: str, max_length: int = 160) -> str:
    """Elimina credenciales, consulta y fragmento para registros seguros."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return "[URL no válida]"
    host = parts.hostname or ""
    if parts.port:
        host = f"{host}:{parts.port}"
    path = parts.path or "/"
    if len(path) > 100:
        path = path[:97] + "..."
    safe = urlunsplit((parts.scheme, host, path, "", ""))
    if len(safe) > max_length:
        safe = safe[: max_length - 3] + "..."
    return safe


def validate_output_dir(path: str) -> str:
    from pathlib import Path

    if not path or not path.strip():
        raise ValueError("Selecciona una carpeta de destino.")
    candidate = Path(path).expanduser()
    if not candidate.is_absolute():
        raise ValueError("La carpeta de destino debe ser una ruta absoluta.")
    if not candidate.exists():
        raise ValueError("La carpeta de destino no existe.")
    if not candidate.is_dir():
        raise ValueError("La ruta de destino no es una carpeta.")
    return str(candidate.resolve())


_URL_IN_TEXT = re.compile(r"https?://[^\s<>\"'`]+", re.IGNORECASE)


def extract_urls(text: str, *, limit: int = 1000) -> list[str]:
    """Extrae URLs HTTP/HTTPS válidas de un texto libre, sin duplicados.

    Útil para pegar o arrastrar varios enlaces a la vez (uno por línea,
    separados por espacios o dentro de un párrafo).
    """
    found: list[str] = []
    seen: set[str] = set()
    for match in _URL_IN_TEXT.finditer(text or ""):
        candidate = match.group(0).rstrip(".,;:!?)]}»”")
        try:
            normalized = validate_url(candidate)
        except Exception:
            continue
        if normalized in seen:
            continue
        seen.add(normalized)
        found.append(normalized)
        if len(found) >= limit:
            break
    return found
