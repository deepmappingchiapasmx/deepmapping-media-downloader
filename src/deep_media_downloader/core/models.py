from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any

from deep_media_downloader.core.naming import sanitize_component

MODES = ("video_audio", "video", "audio")
PROFILES = ("original", "vj", "audio", "universal", "archive", "blender", "broadcast")
VIDEO_CONTAINERS = ("auto", "mp4", "mkv", "webm", "mov", "avi", "ts", "mxf")
AUDIO_FORMATS = ("auto", "m4a", "aac", "opus", "wav", "flac", "mp3", "ogg", "pcm")
IMAGE_SEQUENCE_FORMATS = ("png", "jpg", "exr", "tiff", "dpx")

QUALITY_LADDER: tuple[tuple[int, str], ...] = (
    (4320, "8K"),
    (2160, "4K"),
    (1440, "1440p"),
    (1080, "1080p"),
    (720, "720p"),
    (480, "480p"),
    (360, "360p"),
    (240, "240p"),
    (144, "144p"),
)

VIDEO_CODEC_LABELS = {
    "avc1": "H.264",
    "h264": "H.264",
    "hev1": "HEVC",
    "hvc1": "HEVC",
    "hevc": "HEVC",
    "av01": "AV1",
    "vp09": "VP9",
    "vp9": "VP9",
    "vp08": "VP8",
    "vp8": "VP8",
    "mpeg4": "MPEG-4",
    "mpeg2video": "MPEG-2",
    "prores": "Apple ProRes",
    "prores_aw": "Apple ProRes",
    "prores_ks": "Apple ProRes",
    "dnxhd": "Avid DNxHD",
    "dnxhr": "Avid DNxHR",
    "mjpeg": "Motion JPEG",
    "mjpeg2000": "Motion JPEG 2000",
}
AUDIO_CODEC_LABELS = {
    "mp4a": "AAC",
    "aac": "AAC",
    "opus": "Opus",
    "vorbis": "Vorbis",
    "mp3": "MP3",
    "flac": "FLAC",
    "alac": "ALAC",
    "ac-3": "AC-3",
    "eac3": "E-AC-3",
    "pcm_s16le": "PCM 16-bit",
    "pcm_s24le": "PCM 24-bit",
    "pcm_s32le": "PCM 32-bit",
    "pcm_f32le": "PCM 32-bit float",
    "pcm_f64le": "PCM 64-bit float",
    "adpcm_ms": "MS ADPCM",
    "adpcm_ima_wav": "IMA ADPCM",
}


def human_size(value: int | float | None) -> str:
    if value is None:
        return "—"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "—"
    if number <= 0:
        return "—"
    units = ("B", "KB", "MB", "GB", "TB")
    index = 0
    while number >= 1024 and index < len(units) - 1:
        number /= 1024
        index += 1
    if index == 0:
        return f"{int(number)} B"
    return f"{number:.1f} {units[index]}".replace(".", ",")


def human_duration(seconds: float | int | None) -> str:
    if seconds is None:
        return "—"
    try:
        total = int(round(float(seconds)))
    except (TypeError, ValueError):
        return "—"
    if total < 0:
        return "—"
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def human_bitrate(value: float | int | None) -> str:
    if not value:
        return "—"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "—"
    if number >= 1_000_000:
        return f"{number / 1_000_000:.1f} Mbps".replace(".", ",")
    if number >= 1000:
        return f"{number / 1000:.0f} kbps"
    return f"{number:.0f} bps"


UNKNOWN_CODEC = "unknown"


def codec_label(value: str | None, kind: str = "video") -> str:
    if not value or value == "none":
        return "—"
    if value == UNKNOWN_CODEC:
        return "Sin declarar"
    key = value.lower().split(".")[0]
    mapping = VIDEO_CODEC_LABELS if kind == "video" else AUDIO_CODEC_LABELS
    return mapping.get(key, value.upper())


@dataclass(slots=True)
class FormatInfo:
    format_id: str
    ext: str = ""
    width: int | None = None
    height: int | None = None
    fps: float | None = None
    vcodec: str | None = None
    acodec: str | None = None
    filesize: int | None = None
    filesize_approx: int | None = None
    tbr: float | None = None
    vbr: float | None = None
    abr: float | None = None
    format_note: str = ""
    protocol: str = ""
    dynamic_range: str = ""
    color_primaries: str = ""
    color_transfer: str = ""
    color_space: str = ""
    audio_channels: int | None = None
    asr: int | None = None
    language: str = ""
    container: str = ""
    has_drm: bool = False

    # Convención: "none" o vacío = no hay pista; "unknown" = el sitio no
    # declaró el códec (habitual en HLS sin atributo CODECS) y puede haberla.
    @property
    def has_video(self) -> bool:
        return bool(self.vcodec and self.vcodec != "none")

    @property
    def has_audio(self) -> bool:
        return bool(self.acodec and self.acodec != "none")

    @property
    def codecs_unknown(self) -> bool:
        return self.vcodec == UNKNOWN_CODEC or self.acodec == UNKNOWN_CODEC

    @property
    def is_video_only(self) -> bool:
        return self.has_video and not self.has_audio

    @property
    def is_audio_only(self) -> bool:
        return self.has_audio and not self.has_video

    @property
    def size(self) -> int | None:
        if self.filesize:
            return int(self.filesize)
        if self.filesize_approx:
            return int(self.filesize_approx)
        return None

    @property
    def size_kind(self) -> str:
        if self.filesize:
            return "exact"
        if self.filesize_approx:
            return "estimated"
        return "unknown"

    @property
    def resolution(self) -> str:
        if self.width and self.height:
            return f"{self.width}×{self.height}"
        if self.height:
            return f"{self.height}p"
        return "—"

    @property
    def fps_label(self) -> str:
        if not self.fps:
            return "—"
        return f"{self.fps:.2f}".rstrip("0").rstrip(".") + " fps"

    @property
    def hdr_label(self) -> str:
        transfer = (self.color_transfer or "").lower()
        dynamic = (self.dynamic_range or "").upper()
        if transfer in {"smpte2084", "smpte-st-2084"} or "HDR10" in dynamic:
            return "HDR10"
        if transfer in {"arib-std-b67", "arib_std_b67"} or "HLG" in dynamic:
            return "HLG"
        if dynamic and dynamic not in {"SDR", "NONE"}:
            return self.dynamic_range
        return "SDR"

    @property
    def display_name(self) -> str:
        parts: list[str] = []
        if self.height:
            parts.append(f"{self.height}p")
        if self.fps and self.fps >= 50:
            parts.append(f"{self.fps:.0f}fps")
        if self.has_video:
            parts.append(codec_label(self.vcodec, "video"))
        if self.has_audio:
            parts.append(codec_label(self.acodec, "audio"))
        if self.ext:
            parts.append(self.ext.upper())
        if self.size:
            parts.append(human_size(self.size))
        return " · ".join(parts) if parts else self.format_id

    @classmethod
    def from_ytdlp(cls, data: dict[str, Any]) -> "FormatInfo":
        def integer(key: str) -> int | None:
            value = data.get(key)
            try:
                return int(value) if value is not None else None
            except (TypeError, ValueError):
                return None

        def number(key: str) -> float | None:
            value = data.get(key)
            try:
                return float(value) if value is not None else None
            except (TypeError, ValueError):
                return None

        has_drm = bool(data.get("has_drm"))
        ext = str(data.get("ext", "") or "").lower()
        audio_ext = ext in {"mp3", "m4a", "aac", "opus", "ogg", "oga", "flac", "wav", "weba"}
        raw_v = data.get("vcodec")
        raw_a = data.get("acodec")
        # yt-dlp usa None para «desconocido» y "none" para «sin pista».
        vcodec = str(raw_v) if raw_v else ("none" if audio_ext else UNKNOWN_CODEC)
        acodec = str(raw_a) if raw_a else UNKNOWN_CODEC
        return cls(
            format_id=str(data.get("format_id", "")),
            ext=str(data.get("ext", "") or ""),
            width=integer("width"),
            height=integer("height"),
            fps=number("fps"),
            vcodec=vcodec,
            acodec=acodec,
            filesize=integer("filesize"),
            filesize_approx=integer("filesize_approx"),
            tbr=number("tbr"),
            vbr=number("vbr"),
            abr=number("abr"),
            format_note=str(data.get("format_note", "") or ""),
            protocol=str(data.get("protocol", "") or ""),
            dynamic_range=str(data.get("dynamic_range", "") or ""),
            color_primaries=str(data.get("color_primaries", "") or ""),
            color_transfer=str(data.get("color_transfer", "") or ""),
            color_space=str(data.get("color_space", "") or ""),
            audio_channels=integer("audio_channels"),
            asr=integer("asr"),
            language=str(data.get("language", "") or ""),
            container=str(data.get("container", "") or ""),
            has_drm=has_drm,
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "FormatInfo":
        allowed = {key: value for key, value in data.items() if key in cls.__dataclass_fields__}
        return cls(**allowed)


@dataclass(slots=True)
class MediaInfo:
    url: str
    title: str = ""
    author: str = ""
    platform: str = ""
    description: str = ""
    duration: float | None = None
    thumbnail_url: str = ""
    thumbnail_path: str = ""
    webpage_url: str = ""
    upload_date: str = ""
    timestamp: int | None = None
    formats: list[FormatInfo] = field(default_factory=list)
    subtitles: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    chapters: list[dict[str, Any]] = field(default_factory=list)
    is_direct: bool = False
    direct_url: str = ""
    content_type: str = ""
    extractor: str = ""
    media_id: str = ""
    live_status: str = ""
    age_limit: int | None = None
    availability: str = ""
    has_drm: bool = False
    filename_hint: str = ""
    extra: dict[str, Any] = field(default_factory=dict)
    # Cabeceras necesarias para descargar (p. ej. Referer de la página de origen).
    http_headers: dict[str, str] = field(default_factory=dict)
    # Método con el que se obtuvo: "ytdlp", "impersonate", "direct", "sniffer".
    method: str = ""

    @property
    def needs_impersonation(self) -> bool:
        return self.method == "impersonate" or bool(self.extra.get("impersonate"))

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["formats"] = [item.to_dict() for item in self.formats]
        return data

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "MediaInfo":
        clean = {key: value for key, value in data.items() if key in cls.__dataclass_fields__}
        clean["formats"] = [FormatInfo.from_dict(item) for item in data.get("formats", []) if isinstance(item, dict)]
        return cls(**clean)

    @classmethod
    def from_json(cls, value: str) -> "MediaInfo":
        return cls.from_dict(json.loads(value))

    @property
    def video_formats(self) -> list[FormatInfo]:
        return [item for item in self.formats if item.has_video and not item.has_drm]

    @property
    def video_only_formats(self) -> list[FormatInfo]:
        return [item for item in self.formats if item.is_video_only and not item.has_drm]

    @property
    def audio_formats(self) -> list[FormatInfo]:
        return [item for item in self.formats if item.has_audio and not item.has_drm]

    @property
    def audio_only_formats(self) -> list[FormatInfo]:
        return [item for item in self.formats if item.is_audio_only and not item.has_drm]

    @property
    def combined_formats(self) -> list[FormatInfo]:
        return [item for item in self.formats if item.has_video and item.has_audio and not item.has_drm]

    @property
    def subtitle_count(self) -> int:
        return sum(len(items) for items in self.subtitles.values() if isinstance(items, list))

    @property
    def best_video(self) -> FormatInfo | None:
        return self.best_video_format(None)

    @property
    def best_audio(self) -> FormatInfo | None:
        return self.best_audio_format()

    @property
    def best_overall(self) -> FormatInfo | None:
        candidates = self.video_formats or self.audio_formats
        if not candidates:
            return None
        return max(candidates, key=_video_sort_key)

    def best_video_format(self, max_height: int | None = None, *, video_only: bool = False) -> FormatInfo | None:
        candidates = self.video_only_formats if video_only else self.video_formats
        if max_height is not None:
            filtered = [item for item in candidates if item.height and item.height <= max_height]
            if not filtered:
                filtered = [item for item in candidates if item.height is None]
            candidates = filtered
        if not candidates:
            return None
        return max(candidates, key=_video_sort_key)

    def best_audio_format(self, max_bitrate: int | None = None) -> FormatInfo | None:
        candidates = self.audio_only_formats or self.audio_formats
        if max_bitrate is not None:
            filtered = [item for item in candidates if item.abr and item.abr <= max_bitrate]
            if filtered:
                candidates = filtered
        if not candidates:
            return None
        return max(candidates, key=_audio_sort_key)

    def available_qualities(self) -> list[tuple[str, str]]:
        heights = sorted({item.height for item in self.video_formats if item.height}, reverse=True)
        options: list[tuple[str, str]] = [("auto", "AUTO / original")]
        standard = {height: label for height, label in QUALITY_LADDER}
        for height in heights:
            options.append((str(height), standard.get(height, f"{height}p")))
        return options

    def available_audio_qualities(self) -> list[tuple[str, str]]:
        bitrates = sorted({int(item.abr) for item in self.audio_formats if item.abr and item.abr > 0}, reverse=True)
        options: list[tuple[str, str]] = [("auto", "AUTO / original")]
        for bitrate in bitrates:
            options.append((f"audio:{bitrate}", f"{bitrate} kbps"))
        return options

    @property
    def primary_video(self) -> FormatInfo | None:
        return self.best_video

    @property
    def primary_audio(self) -> FormatInfo | None:
        return self.best_audio

    @property
    def display_size(self) -> tuple[str, str]:
        candidates = [item for item in self.formats if item.size]
        if not candidates:
            return "—", "unknown"
        best = max(candidates, key=lambda item: item.size or 0)
        return human_size(best.size), best.size_kind

    @property
    def size_estimate(self) -> int | None:
        if self.is_direct and self.extra.get("content_length"):
            try:
                return int(self.extra["content_length"])
            except (TypeError, ValueError):
                return None
        candidates = [item for item in self.formats if item.size]
        if not candidates:
            return None
        return max(item.size or 0 for item in candidates)

    @property
    def display_title(self) -> str:
        return self.title or self.filename_hint or "Sin título"

    def safe_title(self) -> str:
        return sanitize_component(self.display_title, fallback="Sin titulo")

    @property
    def date_label(self) -> str:
        value = (self.upload_date or "").strip()
        if len(value) == 8 and value.isdigit():
            return f"{value[:4]}-{value[4:6]}-{value[6:8]}"
        if self.timestamp:
            from datetime import datetime

            try:
                return datetime.fromtimestamp(self.timestamp).strftime("%Y-%m-%d")
            except (OverflowError, OSError, ValueError):
                pass
        return ""

    @property
    def is_live(self) -> bool:
        return is_live_status(self.live_status)

    @property
    def hdr_label(self) -> str:
        labels = sorted({item.hdr_label for item in self.video_formats if item.hdr_label != "SDR"})
        return ", ".join(labels) if labels else "SDR"

    def summary(self) -> str:
        video = self.primary_video
        audio = self.primary_audio
        parts: list[str] = []
        if video:
            parts.append(video.resolution)
            if video.fps:
                parts.append(video.fps_label)
            parts.append(codec_label(video.vcodec, "video"))
        if audio:
            parts.append(codec_label(audio.acodec, "audio"))
            if audio.abr:
                parts.append(f"{audio.abr:.0f} kbps")
        return " · ".join(parts)


def _video_sort_key(item: FormatInfo) -> tuple[int, float, float, int]:
    return (
        int(item.height or 0),
        float(item.fps or 0),
        float(item.tbr or item.vbr or 0),
        int(item.size or 0),
    )


def _audio_sort_key(item: FormatInfo) -> tuple[float, float, int, int]:
    return (
        float(item.abr or item.tbr or 0),
        float(item.asr or 0),
        int(item.audio_channels or 0),
        int(item.size or 0),
    )


@dataclass(slots=True)
class DownloadOptions:
    mode: str = "video_audio"
    profile: str = "original"
    quality: str = "auto"
    container: str = "auto"
    output_dir: str = ""
    download_subtitles: bool = False
    write_metadata_json: bool = True
    embed_metadata: bool = True
    embed_thumbnail: bool = False
    allow_conversion: bool = False
    filename_template: str = "{title}"
    http_headers: dict[str, str] = field(default_factory=dict)
    image_sequence: bool = False
    image_sequence_fps: int = 24
    image_sequence_format: str = "png"
    blender_ready: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.http_headers, dict):
            self.http_headers = {}
        if self.mode not in MODES:
            self.mode = "video_audio"
        if self.profile not in PROFILES:
            self.profile = "original"
        if self.mode == "audio" and self.container not in AUDIO_FORMATS:
            self.container = "auto"
        elif self.mode != "audio" and self.container not in VIDEO_CONTAINERS:
            self.container = "auto"
        if self.image_sequence and self.mode == "audio":
            self.image_sequence = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "DownloadOptions":
        clean = {key: value for key, value in data.items() if key in cls.__dataclass_fields__}
        return cls(**clean)

    @property
    def quality_height(self) -> int | None:
        if self.quality == "auto" or not self.quality:
            return None
        if self.quality.startswith("audio:"):
            return None
        try:
            return int(self.quality)
        except ValueError:
            return None

    @property
    def audio_bitrate(self) -> int | None:
        if self.quality.startswith("audio:"):
            try:
                return int(self.quality.split(":", 1)[1])
            except ValueError:
                return None
        return None


LIVE_STATUSES = {"is_live", "is_upcoming", "post_live"}


def is_live_status(value: str | None) -> bool:
    """``True`` si el contenido es una emisión en curso o programada."""
    return (value or "").strip().lower() in {"is_live", "is_upcoming"}


@dataclass(slots=True)
class PlaylistEntry:
    """Elemento de una lista, canal o colección (extracción plana)."""

    url: str
    title: str = ""
    media_id: str = ""
    duration: float | None = None
    uploader: str = ""
    index: int = 0
    live_status: str = ""
    http_headers: dict[str, str] = field(default_factory=dict)

    @property
    def display_title(self) -> str:
        return self.title or self.media_id or self.url

    @property
    def duration_label(self) -> str:
        return human_duration(self.duration)

    @property
    def is_live(self) -> bool:
        return is_live_status(self.live_status)


@dataclass(slots=True)
class PlaylistInfo:
    """Resultado del análisis cuando la URL es una lista o un canal."""

    url: str
    title: str = ""
    uploader: str = ""
    platform: str = ""
    entries: list[PlaylistEntry] = field(default_factory=list)

    @property
    def display_title(self) -> str:
        return self.title or "Lista sin título"

    @property
    def count(self) -> int:
        return len(self.entries)

    @property
    def total_duration(self) -> float | None:
        values = [item.duration for item in self.entries if item.duration]
        return float(sum(values)) if values else None
