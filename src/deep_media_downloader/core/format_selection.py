from __future__ import annotations

from dataclasses import dataclass, field

from deep_media_downloader.core.errors import AnalysisError, ConversionRequiredError
from deep_media_downloader.core.models import (
    AUDIO_FORMATS,
    QUALITY_LADDER,
    VIDEO_CONTAINERS,
    UNKNOWN_CODEC,
    DownloadOptions,
    FormatInfo,
    MediaInfo,
    codec_label,
)

# Contenedores conservadores para copia directa de flujos.
MP4_VIDEO = {"h264", "hevc", "av1", "mpeg4"}
MP4_AUDIO = {"aac", "mp3", "ac3", "eac3", "alac"}
MOV_VIDEO = {"h264", "hevc", "mpeg4", "prores", "dnxhd", "dnxhr", "mjpeg"}
MOV_AUDIO = {"aac", "mp3", "ac3", "eac3", "alac", "pcm_s16le", "pcm_s24le", "pcm_s32le", "pcm_f32le"}
WEBM_VIDEO = {"vp8", "vp9", "av1"}
WEBM_AUDIO = {"opus", "vorbis"}
TS_VIDEO = {"h264", "hevc", "mpeg2video"}
TS_AUDIO = {"aac", "mp2", "ac3", "eac3"}
AVI_VIDEO = {"mpeg4"}
AVI_AUDIO = {"mp3", "pcm_s16le"}
MXF_VIDEO = {"mpeg2video", "dnxhd", "dnxhr", "prores", "mjpeg"}
MXF_AUDIO = {"pcm_s16le", "pcm_s24le", "aac", "mp3", "ac3"}
AAC_FAMILY = {"aac", "mp4a"}
OPUS_FAMILY = {"opus"}
VORBIS_FAMILY = {"vorbis"}


_CODEC_ALIASES = {
    "avc1": "h264",
    "avc3": "h264",
    "hev1": "hevc",
    "hvc1": "hevc",
    "av01": "av1",
    "vp09": "vp9",
    "vp08": "vp8",
    "mp4a": "aac",
    "ac-3": "ac3",
}


def _codec(value: str | None) -> str:
    key = (value or "").lower().split(".")[0]
    return _CODEC_ALIASES.get(key, key)


def recommended_container(video_codec: str | None, audio_codec: str | None, mode: str) -> str:
    video = _codec(video_codec)
    audio = _codec(audio_codec)
    if "unknown" in {video, audio}:
        # Sin códecs declarados, MKV acepta cualquier combinación sin recodificar.
        return "m4a" if mode == "audio" and video == "unknown" and audio == "unknown" else ("mkv" if mode != "audio" else "m4a")
    if mode == "audio":
        if audio in AAC_FAMILY:
            return "m4a"
        if audio in OPUS_FAMILY:
            return "opus"
        if audio in VORBIS_FAMILY:
            return "ogg"
        if audio == "mp3":
            return "mp3"
        if audio == "flac":
            return "flac"
        if audio.startswith("pcm"):
            return "wav"
        return "m4a"
    if mode == "video":
        if video in {"vp8", "vp9"}:
            return "webm"
        if video in {"h264", "hevc", "av1", "mpeg4"}:
            return "mp4"
        if video in {"prores", "dnxhd", "dnxhr"}:
            return "mov"
        if video in {"mjpeg"}:
            return "mov"
        return "mkv"
    if video in {"vp8", "vp9"} and audio in WEBM_AUDIO:
        return "webm"
    if video in {"h264", "hevc", "av1"} and audio in MP4_AUDIO:
        return "mp4"
    if video in {"av1"} and audio in WEBM_AUDIO:
        return "webm"
    if video in {"prores", "dnxhd", "dnxhr"} and audio in {"pcm_s16le", "pcm_s24le", "aac"}:
        return "mov"
    if video in MXF_VIDEO and audio in MXF_AUDIO:
        return "mxf"
    return "mkv"


def container_compatible(mode: str, container: str, video_codec: str | None, audio_codec: str | None) -> bool:
    container = container.lower()
    video = _codec(video_codec)
    audio = _codec(audio_codec)
    if container in {"auto", ""}:
        return True
    if mode == "audio":
        if container == "m4a":
            return audio in AAC_FAMILY | {"alac", "mp3"}
        if container == "aac":
            return audio in AAC_FAMILY
        if container == "opus":
            return audio in OPUS_FAMILY
        if container == "ogg":
            return audio in VORBIS_FAMILY | OPUS_FAMILY
        if container == "mp3":
            return audio == "mp3"
        if container == "wav":
            return audio.startswith("pcm") or audio in {"adpcm_ms", "adpcm_ima_wav"}
        if container == "flac":
            return audio == "flac"
        return False
    if container == "mkv":
        return True
    if container in {"mp4", "mov"}:
        if mode == "video":
            return video in (MP4_VIDEO if container == "mp4" else MOV_VIDEO)
        return video in (MP4_VIDEO if container == "mp4" else MOV_VIDEO) and audio in (
            MP4_AUDIO if container == "mp4" else MOV_AUDIO
        )
    if container == "mxf":
        if mode == "video":
            return video in MXF_VIDEO
        return video in MXF_VIDEO and audio in MXF_AUDIO
    if container == "webm":
        if mode == "video":
            return video in WEBM_VIDEO
        return video in WEBM_VIDEO and audio in WEBM_AUDIO
    if container == "ts":
        if mode == "video":
            return video in TS_VIDEO
        return video in TS_VIDEO and audio in TS_AUDIO
    if container == "avi":
        if mode == "video":
            return video in AVI_VIDEO
        return video in AVI_VIDEO and audio in AVI_AUDIO
    return False


def quality_label(value: str) -> str:
    for height, label in QUALITY_LADDER:
        if str(height) == str(value):
            return label
    if value == "auto":
        return "AUTO"
    if value.startswith("audio:"):
        return f"{value.split(':', 1)[1]} kbps"
    return f"{value}p"


def available_qualities(info: MediaInfo, mode: str) -> list[tuple[str, str]]:
    if mode == "audio":
        return info.available_audio_qualities()
    if not info.video_formats:
        return [("auto", "AUTO / original")]
    heights = sorted({item.height for item in info.video_formats if item.height}, reverse=True)
    options: list[tuple[str, str]] = [("auto", "AUTO / original")]
    standard = {height: label for height, label in QUALITY_LADDER}
    seen: set[int] = set()
    for height in heights:
        if height in seen:
            continue
        seen.add(height)
        label = standard.get(height)
        if label is None:
            label = f"{height}p"
        options.append((str(height), label))
    return options


@dataclass(slots=True)
class TrackSelection:
    info: MediaInfo
    options: DownloadOptions
    video: FormatInfo | None = None
    audio: FormatInfo | None = None
    combined: FormatInfo | None = None
    selector: str = ""
    uses_separate_streams: bool = False
    native_ext: str = ""
    resolved_container: str = "auto"
    requires_conversion: bool = False
    warnings: list[str] = field(default_factory=list)

    @property
    def video_codec(self) -> str | None:
        if self.combined:
            return self.combined.vcodec
        return self.video.vcodec if self.video else None

    @property
    def audio_codec(self) -> str | None:
        if self.combined:
            return self.combined.acodec
        return self.audio.acodec if self.audio else None

    @property
    def total_size(self) -> int | None:
        if self.combined:
            return self.combined.size
        sizes = [item.size for item in (self.video, self.audio) if item and item.size]
        return sum(sizes) if sizes else None

    @property
    def size_kind(self) -> str:
        if self.combined:
            return self.combined.size_kind
        kinds = [item.size_kind for item in (self.video, self.audio) if item]
        if kinds and all(kind == "exact" for kind in kinds):
            return "exact"
        if kinds and any(kind != "unknown" for kind in kinds):
            return "estimated"
        return "unknown"

    @property
    def output_ext(self) -> str:
        return self.resolved_container if self.resolved_container != "auto" else (self.native_ext or "mkv")

    def summary(self) -> str:
        parts: list[str] = []
        if self.video:
            parts.append(f"Vídeo: {self.video.display_name}")
        if self.audio:
            parts.append(f"Audio: {self.audio.display_name}")
        if self.combined:
            parts.append(f"Pista combinada: {self.combined.display_name}")
        if not parts:
            return "Selección no disponible"
        return " · ".join(parts)


def _selector_fallback(mode: str, height: int | None) -> str:
    height_filter = f"[height<={height}]" if height else ""
    if mode == "video_audio":
        return f"bestvideo{height_filter}+bestaudio/best{height_filter}/best"
    if mode == "video":
        return f"bestvideo{height_filter}/best{height_filter}/best"
    return "bestaudio/best"


def select_tracks(info: MediaInfo, options: DownloadOptions) -> TrackSelection:
    mode = options.mode
    height = options.quality_height
    selection = TrackSelection(info=info, options=options)

    if info.has_drm:
        raise AnalysisError("El contenido indica protección DRM y no se puede descargar.")
    if info.is_live:
        raise AnalysisError(
            "El contenido es una emisión en directo o programada. Podrás descargarlo cuando termine "
            "y la plataforma publique la grabación."
        )

    if info.is_direct:
        formats = info.formats
        if not formats:
            raise AnalysisError("El enlace directo no contiene pistas multimedia detectables.")
        combined = formats[0]
        selection.combined = combined
        selection.native_ext = combined.ext or "bin"
        selection.resolved_container = (
            recommended_container(combined.vcodec, combined.acodec, mode)
            if options.container == "auto"
            else options.container
        )
        selection.requires_conversion = not container_compatible(
            mode, selection.resolved_container, combined.vcodec, combined.acodec
        )
        if mode == "video_audio" and not (combined.has_video and combined.has_audio):
            raise AnalysisError(
                "El archivo directo no contiene vídeo y audio en la misma pista. Usa «Solo vídeo» o «Solo audio»."
            )
        if mode == "video" and not combined.has_video:
            raise AnalysisError("El enlace directo no contiene una pista de vídeo.")
        if mode == "audio" and not combined.has_audio:
            raise AnalysisError("El enlace directo no contiene una pista de audio.")
        if selection.requires_conversion:
            selection.warnings.append(
                "El contenedor elegido no admite los códecs originales; se requiere recodificación."
            )
        return selection

    if mode == "video_audio":
        video_only = info.best_video_format(height, video_only=True)
        audio_only = info.best_audio_format(options.audio_bitrate)
        if video_only and audio_only:
            selection.video = video_only
            selection.audio = audio_only
            selection.uses_separate_streams = True
            selection.native_ext = "mkv"
            selection.selector = f"{video_only.format_id}+{audio_only.format_id}/{_selector_fallback(mode, height)}"
        else:
            combined = _best_combined(info, height)
            if combined is None:
                raise AnalysisError("No hay una combinación de vídeo y audio disponible para este contenido.")
            if not combined.has_audio:
                raise AnalysisError("La mejor pista de vídeo no incluye audio y no se encontró una pista de audio compatible.")
            selection.combined = combined
            selection.native_ext = combined.ext or "mp4"
            selection.selector = f"{combined.format_id}/{_selector_fallback(mode, height)}"
    elif mode == "video":
        video_only = info.best_video_format(height, video_only=True)
        if video_only:
            selection.video = video_only
            selection.native_ext = video_only.ext or "mp4"
            selection.selector = f"{video_only.format_id}/{_selector_fallback(mode, height)}"
        else:
            combined = _best_combined(info, height)
            if combined is None:
                raise AnalysisError("No hay una pista de vídeo disponible para este contenido.")
            selection.combined = combined
            selection.native_ext = combined.ext or "mp4"
            selection.selector = f"{combined.format_id}/{_selector_fallback(mode, height)}"
            selection.warnings.append("Solo existe una pista combinada; el audio se eliminará sin recodificar el vídeo.")
    else:
        audio_only = info.best_audio_format(options.audio_bitrate)
        if audio_only:
            selection.audio = audio_only
            selection.native_ext = audio_only.ext or "m4a"
            selection.selector = f"{audio_only.format_id}/bestaudio/best"
        else:
            combined = _best_combined(info, None)
            if combined is None or not combined.has_audio:
                raise AnalysisError("No hay una pista de audio disponible para este contenido.")
            selection.combined = combined
            selection.native_ext = combined.ext or "mp4"
            selection.selector = f"{combined.format_id}/best"
            selection.warnings.append("El audio se extraerá de la pista combinada sin recodificar cuando sea posible.")

    if options.container == "auto":
        selection.resolved_container = recommended_container(
            selection.video_codec, selection.audio_codec, mode
        )
    else:
        selection.resolved_container = options.container

    unknown = UNKNOWN_CODEC in {selection.video_codec, selection.audio_codec}
    selection.requires_conversion = not unknown and not container_compatible(
        mode, selection.resolved_container, selection.video_codec, selection.audio_codec
    )
    if unknown:
        selection.warnings.append(
            "El sitio no declara los códecs: se comprobarán con FFprobe al terminar la descarga."
        )
    if selection.requires_conversion:
        selection.warnings.append(
            "El contenedor elegido no admite los códecs originales; se requiere recodificación."
        )
    if selection.total_size is None:
        selection.warnings.append("El tamaño total no está disponible en los metadatos.")
    return selection


def _best_combined(info: MediaInfo, height: int | None) -> FormatInfo | None:
    candidates = info.combined_formats
    if height is not None:
        filtered = [item for item in candidates if item.height and item.height <= height]
        candidates = filtered or [item for item in candidates if item.height is None]
    if not candidates:
        return None
    return max(candidates, key=lambda item: (item.height or 0, item.fps or 0, item.tbr or 0, item.size or 0))


def ensure_downloadable(selection: TrackSelection) -> None:
    if selection.requires_conversion and not selection.options.allow_conversion:
        raise ConversionRequiredError(
            f"El contenedor {selection.resolved_container.upper()} no admite los códecs originales "
            f"({codec_label(selection.video_codec, 'video')} / {codec_label(selection.audio_codec, 'audio')})."
        )


def default_profile_options(profile: str) -> dict[str, object]:
    if profile == "vj":
        return {
            "mode": "video",
            "container": "mkv",
            "download_subtitles": False,
            "embed_metadata": False,
            "embed_thumbnail": False,
            "allow_conversion": False,
        }
    if profile == "audio":
        return {
            "mode": "audio",
            "container": "auto",
            "download_subtitles": False,
            "embed_metadata": True,
            "embed_thumbnail": False,
            "allow_conversion": False,
        }
    if profile == "universal":
        return {
            "mode": "video_audio",
            "container": "mp4",
            "download_subtitles": False,
            "embed_metadata": True,
            "embed_thumbnail": True,
            "allow_conversion": True,
        }
    if profile == "archive":
        return {
            "mode": "video_audio",
            "container": "mkv",
            "download_subtitles": True,
            "write_metadata_json": True,
            "embed_metadata": True,
            "embed_thumbnail": True,
            "allow_conversion": False,
        }
    if profile == "blender":
        return {
            "mode": "video_audio",
            "container": "mov",
            "download_subtitles": False,
            "write_metadata_json": True,
            "embed_metadata": True,
            "embed_thumbnail": False,
            "allow_conversion": True,
            "image_sequence": True,
            "image_sequence_fps": 24,
            "image_sequence_format": "png",
            "blender_ready": True,
        }
    if profile == "broadcast":
        return {
            "mode": "video_audio",
            "container": "mxf",
            "download_subtitles": False,
            "write_metadata_json": True,
            "embed_metadata": True,
            "embed_thumbnail": False,
            "allow_conversion": True,
            "blender_ready": False,
        }
    return {
        "mode": "video_audio",
        "container": "auto",
        "download_subtitles": False,
        "embed_metadata": True,
        "embed_thumbnail": False,
        "allow_conversion": False,
    }


def valid_formats_for_mode(mode: str) -> tuple[str, ...]:
    if mode == "audio":
        return AUDIO_FORMATS
    return VIDEO_CONTAINERS
