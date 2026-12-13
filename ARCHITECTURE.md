# Arquitectura

## Visión general

Deep Media Downloader separa la lógica de negocio (Qt-free) de la interfaz Qt. La aplicación se organiza en cuatro capas:

```text
┌──────────────────────────────────────────────────────────────┐
│ main.py / MainWindow                                         │
│  - ciclo de vida, navegación, toasts, tema, CLI              │
└───────────────┬──────────────────────────────────────────────┘
                │ AppContext
┌───────────────▼──────────────────────────────────────────────┐
│ ui/                                                          │
│  - páginas: nueva descarga, cola, historial, biblioteca,     │
│    configuración, sistema                                    │
│  - widgets y tema QSS                                        │
└───────────────┬──────────────────────────────────────────────┘
                │ señales Qt / llamadas directas
┌───────────────▼──────────────────────────────────────────────┐
│ core/                                                        │
│  - analyzer, format_selection, downloader, ffmpeg_tools,     │
│    queue_manager, database, integrity, library, security     │
└───────────────┬──────────────────────────────────────────────┘
                │
┌───────────────▼──────────────────────────────────────────────┐
│ Sistema                                                      │
│  - yt-dlp, FFmpeg/FFprobe, SQLite, HTTP/HTTPS                │
└──────────────────────────────────────────────────────────────┘
```

## Módulos principales

| Módulo | Responsabilidad |
| --- | --- |
| `core/paths.py` | Resuelve datos, recursos, FFmpeg y modo portable. |
| `core/config.py` | Ajustes tipados, validación y persistencia JSON atómica. |
| `core/security.py` | Validación HTTP/HTTPS, bloqueo de hosts privados opcional, redacción de URLs. |
| `core/naming.py` | Nombres seguros para Windows, plantillas y rutas únicas. |
| `core/models.py` | `MediaInfo`, `FormatInfo`, `DownloadOptions`, serialización. |
| `core/format_selection.py` | Selección de pistas, perfiles, contenedores y reglas de conversión. |
| `core/ffmpeg_tools.py` | FFprobe, remux, extracción, transcode opcional, metadatos y capítulos. |
| `core/media_analyzer.py` | Análisis directo con FFprobe y análisis yt-dlp; caché de miniaturas. |
| `core/downloader.py` | Descarga directa con `Range`/reanudación y descarga yt-dlp. |
| `core/integrity.py` | Verificación de pistas, duración, resolución, hash y JSON técnico. |
| `core/database.py` | SQLite: trabajos, historial, cola, caché de biblioteca. |
| `core/queue_manager.py` | Hilos Qt, concurrencia, progreso, cancelación, reanudación y cierre. |
| `core/plugins.py`, `core/blender_export.py` | Complementos `post_download` y exportación de secuencia de imágenes para Blender (desactivado por defecto). |
| `core/library.py` | Escaneo local, FFprobe y caché por ruta/tamaño/mtime. |
| `core/dependencies.py` | Diagnóstico, versiones, espacio y comprobación de actualizaciones. |
| `core/i18n.py` | Traducciones de la interfaz (`es`, `en`). |
| `ui/context.py` | Servicios compartidos y aplicación de ajustes. |
| `ui/main_window.py` | Ventana, sidebar, cabecera, footer, toasts y navegación. |
| `ui/pages/*` | Seis páginas funcionales. |
| `ui/theme.py` | Paleta, QSS global, barra de título oscura. |
| `ui/icons.py` | Renderizado de SVG e icono de la aplicación. |

## Flujo de análisis

1. `NewDownloadPage` valida que la URL no esté vacía y llama a `MediaAnalyzer.analyze`.
2. `validate_url` normaliza la URL y rechaza esquemas no HTTP/HTTPS, credenciales embebidas, puertos inválidos y URLs demasiado largas.
3. `_try_direct` hace `HEAD` (con fallback `GET Range: bytes=0-0`). Si el contenido parece multimedia, FFprobe sondea la URL remota.
4. Si no es un enlace directo, `_analyze_ytdlp` usa la API de yt-dlp con `skip_download=True`, sin cookies y sin listas.
5. Se construye `MediaInfo` con formatos, subtítulos, capítulos, miniatura, HDR y estado DRM.
6. La UI muestra la ficha técnica y calcula opciones de calidad/perfil.

## Flujo de descarga y cola

```text
enqueue(job)
  └─ Database.ensure_not_duplicate
  └─ Database.add_job
  └─ QueueManager._schedule
       └─ JobThread (QThread)
            ├─ select_tracks + ensure_downloadable
            ├─ staging_dir = <salida>/.dmd_staging/<job_id>
            ├─ DirectDownloader | YtDlpDownloader
            ├─ FFmpegTools.finalize
            ├─ verify_file + assert_verified
            ├─ metadata JSON
            ├─ Database.update_job(completed)
            └─ finished_job
```

- `QueueManager` mantiene `_threads`, `_active` y `_progress`.
- `max_concurrent` se limita a 1–6.
- Cada `JobThread` usa una conexión SQLite propia.
- La cancelación usa `threading.Event`; la descarga directa conserva el `.part` para reanudar.
- Al cerrar la aplicación, `shutdown()` solicita cancelación, espera hasta 15 s y marca los trabajos activos como `paused`.
- Los hilos se eliminan de forma diferida (`QTimer.singleShot(0, deleteLater)`) para evitar abortos de PySide6 en Windows.

## Selección de formato y contenedor

`format_selection.select_tracks(media, options)`:

1. Rechaza DRM (`media.has_drm` o formatos DRM).
2. Filtra formatos válidos según el modo:
   - `video_audio`: vídeo con audio o pistas separadas.
   - `video`: solo vídeo.
   - `audio`: solo audio.
3. Aplica el límite de calidad (`auto`, `2160`, `1440`, `1080`, `720`, `480`, `360`, `audio:*`).
4. Prefiere pistas separadas de máxima calidad y audio de mayor bitrate.
5. Calcula el contenedor recomendado según códecs.
6. Si el contenedor solicitado no admite los códecs:
   - `allow_conversion=False`: lanza `ConversionRequiredError`.
   - `allow_conversion=True`: marca `requires_conversion`.
7. MKV se considera siempre compatible para copia; MP4/WebM tienen tablas conservadoras.

## FFmpeg

`FFmpegTools`:

- `probe`: ejecuta FFprobe en JSON, con soporte local/remoto, timeout y cancelación.
- `finalize`: remuxa o convierte, copia subtítulos, incrusta metadatos/capítulos/miniatura y verifica el resultado.
- `_run_ffmpeg`: lee `-progress pipe:2`, calcula fracción, permite cancelar y captura stderr.
- `quick_verify`: comprobación rápida de pistas para la biblioteca.
- La miniatura y los capítulos tienen fallback: si FFmpeg falla al incrustarlos, se reintenta sin ellos y se registra una advertencia.

Formatos de salida:

- Vídeo + audio: `mp4`, `mkv`, `webm`, `mov`, `ts`, `avi`.
- Solo vídeo: contenedores de vídeo.
- Solo audio: `m4a`, `aac`, `opus`, `ogg`, `mp3`, `flac`, `wav`.

## Persistencia

SQLite en `%LOCALAPPDATA%\DeepMediaDownloader\history.sqlite3`.

Tabla `jobs` (resumen):

- Identidad: `id`, `url`, `title`, `platform`, `media_id`.
- Estado: `status`, `progress`, `speed`, `eta`, `error`.
- Archivos: `file_path`, `staging_dir`, `downloaded_bytes`, `total_bytes`.
- Opciones y ficha: JSON serializado (`options_json`, `media_json`).
- Fechas: `created_at`, `started_at`, `finished_at`, `updated_at`.
- Duplicados: `duplicate_key`.

Estados: `queued`, `downloading`, `processing`, `completed`, `failed`, `cancelled`, `paused`.

Tabla `library_cache`: ruta, tamaño, mtime y metadatos FFprobe. Se invalida si cambia el archivo.

## Interfaz

- Qt Widgets con QSS global; sin dependencias de WebEngine.
- Sidebar fija de 258 px, contenido con scroll en páginas largas.
- Iconos SVG monocromos renderizados con `QSvgRenderer`.
- `Toast` no bloqueante en la esquina inferior derecha.
- Tema oscuro y barra de título nativa oscura en Windows 11.
- `AppContext` comparte `SettingsStore`, `Database`, `FFmpegTools`, `MediaAnalyzer`, `QueueManager`, `DependencyService` y `LibraryService`.

## Datos y staging

- Datos: `%LOCALAPPDATA%\DeepMediaDownloader`.
- Configuración: `config.json` (escritura atómica).
- Logs rotativos: `logs\deep-media-downloader.log` (2 MB × 5).
- Miniaturas: `cache\thumbnails`.
- Descargas por defecto: `Downloads\DeepMediaDownloader`.
- Staging: `<destino>\.dmd_staging\<job_id>`; se elimina al completar.
- Modo portable: `portable.flag` junto al ejecutable o `DMD_PORTABLE=1`.
- `DMD_DATA_DIR` permite aislar datos en pruebas.

## Seguridad

- Solo HTTP/HTTPS; se rechazan `file:`, `ftp:`, `javascript:`, `data:` y rutas relativas.
- Se rechazan credenciales embebidas (`user:pass@`).
- `allow_private` existe para pruebas locales; la UI usa el valor por defecto seguro para URLs de usuario.
- Se rechaza DRM y no se implementan cookies, tokens ni bypass.
- Los logs redactan query/fragment/credenciales.
- No hay telemetría ni conexiones a servicios propios.
- Las rutas finales se validan con `ensure_within_directory`.

## Empaquetado

- `DeepMediaDownloader.spec`: `Analysis` + `PYZ` + `EXE` + `COLLECT` (onedir).
- Recursos en `_internal/deep_media_downloader/resources`.
- FFmpeg/FFprobe en `_internal/tools/ffmpeg/bin` si están presentes.
- `yt_dlp` se recopila con `collect_all` por sus extractores dinámicos.
- `console=False`; `main._ensure_console()` adjunta la consola padre para la CLI.
- Icono multi-resolución generado desde `brand/logo.svg` por `scripts/make_icon.py`.
- Inno Setup instala en `{localappdata}\Programs\DeepMediaDownloader` con privilegios mínimos.

## Decisiones y compromisos

- **PySide6 + Qt Widgets** en lugar de QML/WebEngine: menor tamaño, arranque rápido y control total del tema.
- **yt-dlp API** en lugar de subprocess: progreso y hooks nativos, aunque requiere recopilar todos los extractores al empaquetar.
- **Descargador directo propio** para enlaces HTTP: reanudación fiable con `Range`, control de cancelación y verificación de tamaño.
- **Staging por job** para evitar colisiones y permitir reanudar.
- **SQLite** para persistencia sin servidor; una conexión por hilo.
- **Conversión conservadora**: el usuario debe autorizarla; MKV es el contenedor de escape sin pérdida.
- **Sin firma de código**: el binario puede ser bloqueado por Smart App Control; se documenta y se ofrece ejecución desde fuente.
