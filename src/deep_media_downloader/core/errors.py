from __future__ import annotations

import re
from dataclasses import dataclass


class AppError(Exception):
    """Error esperado con mensaje apto para la interfaz."""


class URLValidationError(AppError):
    pass


class AnalysisError(AppError):
    """Error de análisis. ``detail`` guarda el mensaje técnico original y
    ``final`` indica que no tiene sentido probar métodos alternativos
    (DRM, listas no permitidas, directos)."""

    def __init__(self, message: str = "", *, detail: str = "", final: bool = False):
        super().__init__(message)
        self.detail = detail
        self.final = final


class DownloadError(AppError):
    pass


class DownloadCancelled(AppError):
    def __init__(self, message: str = "Descarga cancelada por el usuario."):
        super().__init__(message)


class DependencyError(AppError):
    pass


class FFmpegError(AppError):
    pass


class FFprobeError(AppError):
    pass


class ConversionRequiredError(AppError):
    pass


class IntegrityError(AppError):
    pass


class DuplicateDownloadError(AppError):
    pass


@dataclass(slots=True)
class ErrorInfo:
    title: str
    message: str
    hint: str = ""


_DRM_PATTERNS = (
    "drm protected",
    "drm-protected",
    "this video is drm",
    "protected by drm",
    "widevine",
    "playready",
    "fairplay",
    "encrypted media",
)
_DRM_WORD = re.compile(r"\bdrm\b", re.IGNORECASE)
_BOT_PATTERNS = (
    "not a bot",
    "confirm you're not a bot",
    "confirm you’re not a bot",
    "po token",
    "signature solving failed",
    "n challenge solving failed",
    "no supported javascript runtime",
    "http error 403",
)
_AGE_PATTERNS = ("age-restricted", "age restricted", "confirm your age", "inappropriate for some users")
_LIVE_PATTERNS = ("this live event will begin", "premieres in", "is live", "live stream recording is not available")
_UNSUPPORTED_PATTERNS = ("unsupported url", "no video could be found", "unable to extract")
_PRIVATE_PATTERNS = ("private video", "this video is private", "login required", "sign in")
_GEO_PATTERNS = ("not available in your country", "geo-restricted", "blocked in your country")
_NETWORK_PATTERNS = (
    "timed out",
    "timeout",
    "name resolution",
    "temporary failure",
    "failed to establish a new connection",
    "getaddrinfo failed",
    "no route to host",
    "network is unreachable",
    "connection refused",
    "connection reset",
    "ssl:",
)
_FORMAT_PATTERNS = ("requested format", "no video formats", "no formats", "format is not available")


_HTTP_STATUS = re.compile(r"HTTP Error (\d{3})|\bHTTP (\d{3})\b|status(?: code)?[ :=]+(\d{3})", re.IGNORECASE)
_CLOUDFLARE = ("cloudflare", "cf-ray", "just a moment", "attention required", "captcha")


_COOKIE_PATTERNS = (
    "cookie database",
    "could not copy chrome cookie",
    "failed to decrypt",
    "dpapi",
    "could not find firefox cookies",
    "could not find chrome cookies",
    "app-bound",
    "cookies from browser",
    "unsupported browser",
)


def is_cookie_error(text: str) -> bool:
    lowered = (text or "").lower()
    return any(pattern in lowered for pattern in _COOKIE_PATTERNS)


def http_status(text: str) -> int | None:
    match = _HTTP_STATUS.search(text or "")
    if not match:
        return None
    value = next(group for group in match.groups() if group)
    return int(value)


def technical_detail(exc: BaseException, limit: int = 220) -> str:
    """Última línea útil del error original (para mostrarla al usuario)."""
    text = re.sub(r"\s+", " ", str(exc)).strip()
    text = re.sub(r"^ERROR:\s*", "", text)
    text = re.sub(r"\s*\(caused by .*$", "", text)
    if len(text) > limit:
        text = text[: limit - 1] + "…"
    return text


def _http_error_info(status: int, prefix: str) -> ErrorInfo | None:
    if status in {404, 410}:
        return ErrorInfo(
            f"El sitio respondió «no disponible» (HTTP {status})",
            prefix + "La página indica que el contenido no existe, fue retirado o no se sirve "
            "a tu región o sin sesión iniciada.",
            "Ábrelo en el navegador para confirmar que se reproduce. Si necesitas iniciar sesión, "
            "activa «Usar sesión del navegador» en Configuración.",
        )
    if status in {401, 403, 451}:
        return ErrorInfo(
            f"Acceso denegado por el sitio (HTTP {status})",
            prefix + "El servidor rechazó la petición: puede exigir sesión, verificación de edad o bloquear descargadores.",
            "Activa «Usar sesión del navegador» en Configuración y actualiza el motor en Sistema y dependencias.",
        )
    if status == 429:
        return ErrorInfo(
            "Demasiadas peticiones (HTTP 429)",
            prefix + "El sitio limitó temporalmente las solicitudes desde tu conexión.",
            "Espera unos minutos, reduce las descargas simultáneas y reintenta.",
        )
    if 500 <= status <= 599:
        return ErrorInfo(
            f"Error del servidor del sitio (HTTP {status})",
            prefix + "El sitio tuvo un fallo interno. No es un problema de tu conexión.",
            "Reintenta más tarde.",
        )
    return None


def friendly_error(exc: BaseException, *, context: str = "") -> ErrorInfo:
    text = str(exc).strip()
    lowered = text.lower()
    prefix = f"{context}: " if context else ""
    if isinstance(exc, DownloadCancelled):
        return ErrorInfo("Descarga cancelada", prefix + "El trabajo se detuvo y se conservaron los archivos parciales cuando fue posible.")
    if isinstance(exc, ConversionRequiredError):
        return ErrorInfo(
            "Se requiere recodificación",
            prefix + text,
            "Activa «Permitir recodificación» o elige un contenedor compatible (MKV conserva casi cualquier códec).",
        )
    if isinstance(exc, IntegrityError):
        return ErrorInfo(
            "Verificación de integridad fallida",
            prefix + text,
            "El archivo final no se marcó como completado. Revisa el registro y vuelve a intentarlo.",
        )
    if isinstance(exc, DependencyError):
        return ErrorInfo("Dependencia no disponible", prefix + text, "Ejecuta setup.ps1 o revisa Sistema y dependencias.")
    if isinstance(exc, FFmpegError | FFprobeError):
        return ErrorInfo("Error de procesamiento multimedia", prefix + text, "Comprueba el archivo de registro para ver el comando y la salida de FFmpeg.")
    if isinstance(exc, DuplicateDownloadError):
        return ErrorInfo("Descarga duplicada", prefix + text)
    if is_cookie_error(text):
        return ErrorInfo(
            "No se pudo leer la sesión del navegador",
            prefix + "El navegador elegido tiene sus cookies bloqueadas o cifradas.",
            "Cierra ese navegador por completo y reintenta, elige Firefox o usa un archivo cookies.txt en Configuración.",
        )
    if any(pattern in lowered for pattern in _CLOUDFLARE):
        return ErrorInfo(
            "Protección anti-bots del sitio",
            prefix + "El sitio muestra una comprobación de navegador (Cloudflare o similar).",
            "Activa «Usar sesión del navegador» en Configuración después de abrir el sitio en ese navegador.",
        )
    if "not a bot" in lowered or "po token" in lowered or "javascript runtime" in lowered or "challenge solving" in lowered:
        return ErrorInfo(
            "La plataforma bloqueó la descarga",
            prefix + "El sitio rechazó la petición (verificación anti-bots o cambio reciente en la plataforma).",
            "Actualiza el motor de descargas en Sistema y dependencias y vuelve a intentarlo en unos minutos.",
        )
    status = http_status(text)
    if status is not None and not isinstance(exc, (DownloadCancelled, ConversionRequiredError, IntegrityError)):
        info = _http_error_info(status, prefix)
        if info is not None:
            return info
    if any(pattern in lowered for pattern in _BOT_PATTERNS):
        return ErrorInfo(
            "La plataforma bloqueó la descarga",
            prefix + "El sitio rechazó la petición (verificación anti-bots o cambio reciente en la plataforma).",
            "Actualiza el motor de descargas en Sistema y dependencias y vuelve a intentarlo en unos minutos.",
        )
    if any(pattern in lowered for pattern in _DRM_PATTERNS) or _DRM_WORD.search(text):
        return ErrorInfo(
            "Contenido protegido",
            prefix + "El contenido parece estar protegido con DRM o cifrado. Deep Media Downloader no elude DRM ni controles de acceso.",
            "Utiliza una fuente autorizada que permita la descarga directa.",
        )
    if any(pattern in lowered for pattern in _AGE_PATTERNS):
        return ErrorInfo(
            "Verificación de edad o acceso",
            prefix + "La plataforma exige iniciar sesión o verificar la edad. La aplicación no recopila credenciales.",
            "Usa una fuente que permita el acceso y la descarga sin credenciales.",
        )
    if any(pattern in lowered for pattern in _PRIVATE_PATTERNS):
        return ErrorInfo(
            "Contenido privado o restringido",
            prefix + "El contenido no es público. No se admiten credenciales ni elusión de accesos.",
            "Comprueba que la URL es pública y que tienes autorización para descargarla.",
        )
    if any(pattern in lowered for pattern in _LIVE_PATTERNS):
        return ErrorInfo(
            "Emisión en directo",
            prefix + "El contenido es una emisión en directo o todavía no ha comenzado.",
            "Vuelve a intentarlo cuando la emisión haya terminado y esté disponible la grabación.",
        )
    if any(pattern in lowered for pattern in _GEO_PATTERNS):
        return ErrorInfo(
            "Contenido no disponible en esta región",
            prefix + "La plataforma ha bloqueado el acceso desde tu ubicación.",
        )
    if any(pattern in lowered for pattern in _FORMAT_PATTERNS):
        return ErrorInfo(
            "Formato no disponible",
            prefix + "La combinación solicitada ya no está disponible. Vuelve a analizar la URL y elige otra calidad.",
        )
    if any(pattern in lowered for pattern in _UNSUPPORTED_PATTERNS):
        return ErrorInfo(
            "No se encontró contenido descargable",
            prefix + "La página no contiene un vídeo o audio que el motor sepa extraer.",
            "Comprueba que la URL apunta al contenido (no a una página de inicio) o actualiza el motor de descargas.",
        )
    if any(pattern in lowered for pattern in _NETWORK_PATTERNS):
        return ErrorInfo(
            "Error de red",
            prefix + "No se pudo completar la conexión. Comprueba Internet, el servidor y vuelve a intentarlo.",
            "La cola permite reintentar y conserva los archivos parciales para reanudar.",
        )
    if isinstance(exc, PermissionError):
        return ErrorInfo("Permiso denegado", prefix + "Windows denegó el acceso a la carpeta o al archivo.", "Elige una carpeta escribible.")
    if isinstance(exc, FileNotFoundError):
        return ErrorInfo("Archivo no encontrado", prefix + "No se encontró el archivo o la herramienta necesaria.", "Comprueba las rutas en Sistema y dependencias.")
    if isinstance(exc, OSError):
        return ErrorInfo("Error del sistema de archivos", prefix + text)
    return ErrorInfo("No se pudo completar la operación", prefix + (text or exc.__class__.__name__))


def compact_error_text(exc: BaseException, limit: int = 1200) -> str:
    text = re.sub(r"\s+", " ", str(exc)).strip()
    if len(text) > limit:
        return text[: limit - 1] + "…"
    return text
