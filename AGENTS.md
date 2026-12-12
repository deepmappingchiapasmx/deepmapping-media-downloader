# AGENTS.md

Guía de trabajo para agentes de IA y colaboradores que modifiquen **Deep Media Downloader**.

## Objetivo del repositorio

Mantener una aplicación de escritorio Windows 11, en español, para analizar y descargar contenido multimedia autorizado. La aplicación debe conservar la calidad original, evitar recodificaciones innecesarias, funcionar sin permisos de administrador y no incluir telemetría ni mecanismos de elusión de DRM.

## Reglas de oro

1. **No descargues contenido protegido por DRM** ni implementes bypass de credenciales, tokens o cuentas. Desde la 1.2, por decisión del equipo, el usuario puede usar **su propia sesión del navegador** (o un `cookies.txt` que él exporte) para sitios que exigen iniciar sesión o verificar la edad: las cookies se leen localmente en cada análisis/descarga, nunca se guardan en la base de datos, los logs ni se envían a terceros.
2. **No añadas telemetría, publicidad ni servicios propietarios.** Todo el procesamiento es local.
3. **No modifiques otros proyectos** ni configuraciones globales de Windows. Los scripts trabajan en el directorio del proyecto y en `%LOCALAPPDATA%`.
4. **No sobrescribas archivos del usuario.** Usa `unique_path` y el área de staging.
5. **Conserva Unicode, HDR, FPS y códecs** siempre que sea posible. La conversión solo debe ocurrir con permiso explícito (`allow_conversion`).
6. **No incluyas secretos** en el repositorio: ni cookies, ni tokens, ni rutas personales, ni certificados.
7. **Mantén la compatibilidad con Python 3.12** y las versiones fijadas en `requirements.txt`.
8. **Toda funcionalidad nueva debe tener pruebas** y pasar la suite completa.

## Estructura

```text
src/deep_media_downloader/
├─ core/            Lógica sin Qt: análisis, descarga, FFmpeg, cola, SQLite, seguridad
├─ ui/              Qt Widgets: tema, widgets, páginas, ventana principal
├─ resources/       SVG, isotipo y app.ico
└─ main.py          Entrada, CLI y ciclo de vida de la aplicación

tests/              pytest + pytest-qt + FFmpeg real + HTTP local
scripts/            Utilidades de desarrollo
packaging/          Metadatos de versión de Windows
installer/          Inno Setup
```

### Capas

- `core/` no debe importar `ui/`.
- `ui/` puede depender de `core/` y de `ui/context.py`.
- Los workers de descarga no deben tocar widgets directamente: emiten señales Qt.
- La base de datos se usa desde el hilo principal y desde los workers con conexiones propias; no compartas una conexión SQLite entre hilos.

## Comandos habituales

```powershell
# Entorno
.\setup.ps1
.\run.ps1

# Pruebas
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m pytest tests\test_queue_manager.py -q

# Comprobaciones
.venv\Scripts\python.exe -m compileall -q src tests
.venv\Scripts\python.exe -m deep_media_downloader.main --self-test

# Icono
.venv\Scripts\python.exe scripts\make_icon.py

# Distribución
.\build.ps1
.\build.ps1 -SkipTests
```

## Convenciones de código

- Python 3.12, `from __future__ import annotations`.
- Nombres de clases en PascalCase; funciones y variables en snake_case.
- Comentarios y textos de interfaz en español; identificadores en inglés.
- Usa `dataclasses` para modelos y `pathlib.Path` para rutas.
- Los errores de usuario se envuelven con `friendly_error`; no muestres trazas en la UI.
- Los logs deben redactar URLs con `redact_url` y no incluir secretos.
- No uses emojis como iconos de interfaz. Los iconos son SVG en `resources/icons` renderizados con `QSvgRenderer`.
- Respeta la paleta: `#0B1017`, `#15232F`, `#00DEF5`, `#ED279B`, `#F1F5F9`, `#8495A7`.

## Flujo de descarga

1. `MediaAnalyzer` valida la URL, intenta un enlace directo y, si falla, usa yt-dlp.
2. `format_selection.select_tracks` elige pistas y contenedor; rechaza DRM y conversiones no autorizadas.
3. `QueueManager` crea un `JobThread` por trabajo, respetando `max_concurrent`.
4. `DirectDownloader` o `YtDlpDownloader` descargan a `.dmd_staging/<job_id>`.
5. `FFmpegTools.finalize` remultiplexa, extrae audio, conserva metadatos/capítulos/miniatura y verifica con FFprobe.
6. `integrity.verify_file` comprueba pistas, duración y resolución; se escribe el JSON de ficha técnica.
7. El trabajo pasa a `completed` y se elimina el staging.

## Pruebas

- Usa medios reales generados con FFmpeg, no mocks de FFmpeg.
- Usa el servidor HTTP local de `tests/conftest.py` para descargas directas, `Range`, HLS y DASH.
- Las pruebas de cola usan `qtbot.waitUntil` y deben cerrar la cola en `finally`.
- Las pruebas de UI usan `QT_QPA_PLATFORM=offscreen` por defecto.
- No añadas pruebas que descarguen contenido de terceros sin autorización.
- Si una prueba requiere red, márcala con `@pytest.mark.network` y hazla opcional.

## Motor de descargas

- `core/engine.py` centraliza las opciones de yt-dlp (Deno, FFmpeg, velocidad, fragmentos). No añadas `http_headers` globales: cada extractor usa su propio User-Agent.
- `core/engine_update.py` instala yt-dlp/yt-dlp-ejs desde PyPI verificando SHA-256 y los activa con un *finder* antes del primer `import yt_dlp` (ver `main.py`). No importes `yt_dlp` a nivel de módulo.
- YouTube requiere Deno + yt-dlp-ejs; `build.ps1` copia `deno.exe` a `tools\deno`.
- `MediaAnalyzer.analyze` prueba en cascada: enlace directo → yt-dlp → yt-dlp con `impersonate` (curl_cffi) → `page_sniffer` (HTML de la página). `AnalysisError.final` corta la cascada (DRM, listas no permitidas).
- Las cabeceras necesarias (Referer/Origin) viajan en `MediaInfo.http_headers` y, para trabajos pendientes, en `DownloadOptions.http_headers`.
- Códecs: `"none"` = no hay pista; `"unknown"` = el sitio no lo declaró (HLS sin CODECS). Nunca los confundas.

## Empaquetado

- `DeepMediaDownloader.spec` genera una carpeta portable con `_internal`.
- `build.ps1` copia FFmpeg/FFprobe a `tools\ffmpeg\bin` y los incluye en el paquete.
- El ejecutable usa el subsistema GUI; `main._ensure_console()` se adjunta a la consola padre para `--version`, `--self-test` y `--diagnostics`.
- Los equipos con **Smart App Control / Device Guard** pueden bloquear ejecutables sin firma. No desactives políticas globales; documenta la limitación o firma el binario con un certificado de la organización.
- `installer\installer.iss` instala en `{localappdata}\Programs\DeepMediaDownloader` con `PrivilegesRequired=lowest`.

## Datos y limpieza

- Datos: `%LOCALAPPDATA%\DeepMediaDownloader`.
- Descargas: `%USERPROFILE%\Downloads\DeepMediaDownloader`.
- Staging: `<destino>\.dmd_staging\<job_id>`.
- No borres archivos del usuario fuera de staging.
- `library.py` ignora `.dmd_staging`, `.venv`, `build`, `dist` y `.git`.

## Checklist antes de entregar

- [ ] `compileall` sin errores.
- [ ] Suite completa en verde.
- [ ] `--self-test` correcto en modo fuente.
- [ ] Capturas de UI actualizadas si cambió el diseño.
- [ ] Documentación y CHANGELOG actualizados.
- [ ] Sin secretos ni rutas personales en el repositorio.
- [ ] `build.ps1` genera la carpeta portable.
- [ ] Limitaciones del entorno (por ejemplo, Smart App Control) documentadas.
