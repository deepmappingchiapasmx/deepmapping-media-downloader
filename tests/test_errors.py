from __future__ import annotations

from deep_media_downloader.core.errors import (
    AnalysisError,
    ConversionRequiredError,
    DownloadCancelled,
    DownloadError,
    DuplicateDownloadError,
    FFmpegError,
    IntegrityError,
    friendly_error,
)
from deep_media_downloader.core.security import URLValidationError


def test_friendly_error_for_download_cancelled() -> None:
    info = friendly_error(DownloadCancelled())
    assert info.title == "Descarga cancelada"
    assert "parciales" in info.message


def test_friendly_error_for_conversion_required() -> None:
    info = friendly_error(ConversionRequiredError("El contenedor no admite los códecs."))
    assert info.title == "Se requiere recodificación"
    assert "MKV" in info.hint


def test_friendly_error_for_integrity() -> None:
    info = friendly_error(IntegrityError("Falta la pista de audio."))
    assert info.title == "Verificación de integridad fallida"
    assert "Falta la pista" in info.message


def test_friendly_error_detects_drm() -> None:
    info = friendly_error(AnalysisError("This video is protected by Widevine DRM"))
    assert info.title == "Contenido protegido"
    assert "DRM" in info.message


def test_friendly_error_detects_private_content() -> None:
    info = friendly_error(DownloadError("This video is private"))
    assert info.title == "Contenido privado o restringido"


def test_friendly_error_detects_network_and_formats() -> None:
    assert friendly_error(OSError("timed out")).title == "Error de red"
    assert friendly_error(DownloadError("requested format is not available")).title == "Formato no disponible"


def test_friendly_error_specific_types() -> None:
    assert friendly_error(FFmpegError("fallo")).title == "Error de procesamiento multimedia"
    assert friendly_error(DuplicateDownloadError("duplicado")).title == "Descarga duplicada"
    assert friendly_error(URLValidationError("mala")).title == "No se pudo completar la operación"
