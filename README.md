# Deep Media Downloader

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE) ![Python 3.12](https://img.shields.io/badge/python-3.12-blue) ![Platform: Windows](https://img.shields.io/badge/platform-Windows%2010%2F11-0078D6) [![CI](https://github.com/deepmappingchiapasmx/deepmapping-media-downloader/actions/workflows/ci.yml/badge.svg)](https://github.com/deepmappingchiapasmx/deepmapping-media-downloader/actions/workflows/ci.yml)

> Descargador multimedia de escritorio (PySide6 + yt-dlp + FFmpeg) pensado para producción audiovisual y videomapping: analiza, descarga, remultiplexa sin recodificar y verifica con FFprobe.
> *Desktop media downloader for video production and projection mapping workflows. English summary below.*

> [!IMPORTANT]
> **Uso responsable / Responsible use.** Esta herramienta es para descargar contenido **sobre el que tienes derechos** (material propio, con licencia libre o con permiso del titular). Cada usuario es responsable de cumplir los **términos de servicio** de los sitios que usa y las leyes de **derechos de autor** de su país. El proyecto no elude DRM ni ningún otro mecanismo de protección.
> *This tool is meant for downloading content you have the rights to. You are solely responsible for complying with each site's terms of service and with copyright law. It does not circumvent DRM.*

Aplicación de escritorio para Windows 11 que analiza, descarga, remultiplexa y verifica contenido multimedia autorizado. Interfaz oscura en español, cola persistente, historial, biblioteca local y diagnóstico de dependencias.

![Nueva descarga](assets/page-new.png)

## Estado de la versión

- Versión: **1.2.0**
- Plataforma objetivo: **Windows 11 x64** (compatible con Windows 10 x64)
- Interfaz: **PySide6 / Qt Widgets**
- Motor de extracción: **yt-dlp** + **yt-dlp-ejs** con **Deno** (YouTube), actualizable desde la app
- Procesamiento: **FFmpeg / FFprobe**
- Persistencia: **SQLite**
- Distribución: carpeta portable con **PyInstaller** e instalador con **Inno Setup**

## Funciones principales

- Análisis real de URLs con yt-dlp (miles de sitios) y enlaces directos HTTP/HTTPS.
- **Análisis en cascada**: si el motor no reconoce un sitio, reintenta en modo navegador y busca el vídeo dentro de la página (HLS, DASH, MP4, reproductores incrustados).
- **Pegar y descargar** en un clic y **sesión del navegador** opcional para sitios con inicio de sesión o verificación de edad.
- **Listas de reproducción y canales**: elige qué elementos descargar, con filtro y selección rápida.
- **Varias URLs a la vez**: pega un bloque de texto o arrastra enlaces a la ventana.
- **Pausa real** por descarga o de toda la cola, conservando lo descargado.
- **Actualizar motor** desde la propia aplicación (yt-dlp oficial de PyPI, verificado con SHA-256).
- Límite de velocidad y fragmentos HLS/DASH en paralelo para descargas más rápidas.
- Monitor opcional del portapapeles, notificaciones de Windows y atajos de teclado.
- Carátula incrustada en M4A, MP3 y FLAC.
- Instancia única: abrir un enlace con el ejecutable lo envía a la ventana ya abierta.
- Soporte de HLS y DASH sin DRM.
- Modos **Vídeo + audio**, **Solo vídeo** y **Solo audio**.
- Perfiles de producción: **ORIGINAL MASTER**, **VIDEOMAPPING/VJ**, **AUDIO PRODUCTION**, **UNIVERSAL MP4** y **ARCHIVO DIGITAL**.
- Sin recodificación salvo que el contenedor elegido no admita los códecs originales y el usuario lo autorice.
- Conservación de códecs, HDR, FPS, metadatos, capítulos, miniaturas y nombres Unicode.
- Nombres seguros para Windows, sin sobrescritura y con sufijos `(1)`, `(2)`…
- Cola con concurrencia configurable, progreso, velocidad, ETA, cancelación, reintento y reanudación.
- Historial persistente, detección de duplicados y verificación de integridad con FFprobe.
- Exportación de ficha técnica JSON y descarga opcional de subtítulos.
- Biblioteca local con escaneo y caché de metadatos.
- Diagnóstico de FFmpeg, FFprobe, yt-dlp, SQLite y espacio de datos.
- Sin telemetría, publicidad, credenciales ni mecanismos de elusión de DRM.

## Capturas

| Cola | Historial | Biblioteca |
| --- | --- | --- |
| ![Cola](assets/page-queue.png) | ![Historial](assets/page-history.png) | ![Biblioteca](assets/page-library.png) |

| Configuración | Sistema y dependencias |
| --- | --- |
| ![Configuración](assets/page-settings.png) | ![Sistema](assets/page-system.png) |

## Requisitos

### Ejecución desde el código fuente

- Windows 11 x64.
- Python **3.12.x** (probado con 3.12.10).
- FFmpeg y FFprobe accesibles en `PATH` o en `tools\ffmpeg\bin`.
- Conexión a Internet para instalar dependencias y para el contenido remoto.
- No se requieren permisos de administrador para el uso normal.

### Ejecución portable

La carpeta `dist\DeepMediaDownloader` incluye el ejecutable, las dependencias de Python y, cuando se compila con `build.ps1`, FFmpeg/FFprobe. No requiere instalación ni permisos de administrador.

> **Nota sobre Smart App Control / Device Guard:** los ejecutables sin firma de código pueden ser bloqueados por políticas de Control de aplicaciones del equipo. En ese caso, ejecuta la aplicación desde el código fuente con `run.ps1` o firma el ejecutable con un certificado de confianza de la organización. Este proyecto no modifica políticas globales de Windows.

## Inicio rápido

```powershell
# 1. Preparar el entorno local y dependencias
.\setup.ps1

# 2. Abrir la aplicación
.\run.ps1

# 3. Ejecutar las pruebas
.venv\Scripts\python.exe -m pytest -q

# 4. Compilar la edición portable y el instalador
.\build.ps1
```

Si FFmpeg no está instalado:

```powershell
winget install --id Gyan.FFmpeg -e --scope user
```

También puedes ejecutar `.\setup.ps1 -InstallFfmpeg` para que el script lo instale en el perfil del usuario.

## Uso básico

1. Abre **Nueva descarga**.
2. Pega una URL autorizada y pulsa **Analizar contenido**.
3. Revisa la ficha técnica: título, plataforma, duración, formatos, resolución, códecs, HDR y tamaño estimado.
4. Elige perfil, modo, calidad, contenedor y carpeta de destino.
5. Configura metadatos, subtítulos, miniatura y verificación.
6. Pulsa **Añadir a la cola**.
7. Sigue el progreso en **Cola de descargas**.
8. Consulta el resultado y abre la carpeta desde **Historial** o **Biblioteca multimedia**.

La guía detallada está en [USER_GUIDE.md](USER_GUIDE.md).

## Perfiles

| Perfil | Enfoque | Comportamiento |
| --- | --- | --- |
| ORIGINAL MASTER | Máxima fidelidad | Conserva códecs y metadatos; evita recodificar. |
| VIDEOMAPPING/VJ | Edición y VJ | Prioriza vídeo, contenedor compatible y archivos manejables. |
| AUDIO PRODUCTION | Producción musical | Extrae la mejor pista de audio sin recodificar cuando es posible. |
| UNIVERSAL MP4 | Compatibilidad | Contenedor MP4; permite conversión si el códec no es compatible. |
| ARCHIVO DIGITAL | Preservación | Metadatos, subtítulos y capítulos; contenedor de archivo. |

Los perfiles son puntos de partida: todos los parámetros se pueden ajustar antes de encolar.

## Estructura del proyecto

```text
DeepMediaDownloader/
├─ src/deep_media_downloader/
│  ├─ core/          # análisis, descarga, FFmpeg, cola, base de datos, seguridad
│  ├─ ui/            # ventana, páginas, widgets, tema e iconos SVG
│  ├─ resources/     # isotipo, iconos y app.ico
│  └─ main.py        # punto de entrada y CLI
├─ tests/            # pruebas unitarias y de integración reales
├─ scripts/          # utilidades de desarrollo (icono, smoke test)
├─ packaging/        # metadatos de versión para PyInstaller
├─ installer/        # script de Inno Setup
├─ assets/           # capturas de la interfaz
├─ setup.ps1
├─ run.ps1
├─ build.ps1
├─ DeepMediaDownloader.spec
└─ docs/
```

## Distribución

```powershell
.\build.ps1
```

Genera:

- `dist\DeepMediaDownloader\DeepMediaDownloader.exe` — edición portable.
- `dist\DeepMediaDownloader-1.0.0-portable.zip` — archivo portable.
- `installer\output\DeepMediaDownloader-1.0.0-Setup.exe` — instalador, si Inno Setup 6 está disponible.

El instalador usa `{localappdata}\Programs\DeepMediaDownloader` y no requiere administrador. Si Inno Setup no está instalado:

```powershell
winget install --id JRSoftware.InnoSetup -e --scope user
```

## Línea de comandos

```powershell
.\run.ps1 --version
.\run.ps1 --self-test
.\run.ps1 --diagnostics
.\run.ps1 --data-dir C:\ruta\de\datos
```

En la edición congelada, los comandos de consola se adjuntan a la consola del proceso padre cuando se lanzan desde PowerShell o `cmd`.

## Datos y privacidad

- Configuración, base de datos y registros: `%LOCALAPPDATA%\DeepMediaDownloader`.
- Descargas por defecto: `%USERPROFILE%\Downloads\DeepMediaDownloader`.
- Área temporal de cada trabajo: `<carpeta de destino>\.dmd_staging\<job_id>`.
- Modo portable: crea `portable.flag` junto al ejecutable para usar `.\data`.
- No se envían datos a servidores propios, no hay telemetría y no se almacenan credenciales.
- Los logs redactan credenciales y parámetros sensibles de las URLs.

## Seguridad y uso responsable

Descarga únicamente contenido que tengas derecho a descargar. La aplicación:

- Solo acepta URLs `http://` y `https://`.
- Rechaza esquemas locales, credenciales embebidas y URLs malformadas.
- Rechaza contenido protegido por DRM o que requiera elusión de credenciales.
- No incluye cookies, tokens ni cuentas de usuario.
- No modifica otros proyectos ni configuraciones globales de Windows.

Consulta [SECURITY.md](SECURITY.md) para el modelo de amenazas y el reporte de vulnerabilidades.

## Pruebas

La suite usa medios reales generados con FFmpeg, un servidor HTTP local con soporte `Range` y pruebas de interfaz con `pytest-qt`.

```powershell
.venv\Scripts\python.exe -m pytest -q
```

Resultado de la última ejecución: **122 pruebas superadas** (sin las marcadas `network`/`slow`). El detalle está en [docs/TEST_REPORT.md](docs/TEST_REPORT.md).

## Documentación

- [AGENTS.md](AGENTS.md) — guía para agentes y colaboradores.
- [ARCHITECTURE.md](ARCHITECTURE.md) — diseño técnico y flujos.
- [CHANGELOG.md](CHANGELOG.md) — cambios de la versión.
- [SECURITY.md](SECURITY.md) — seguridad y uso responsable.
- [USER_GUIDE.md](USER_GUIDE.md) — manual de usuario.
- [docs/TEST_REPORT.md](docs/TEST_REPORT.md) — informe de pruebas.
- [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) — licencias de terceros.

## Tecnologías

Python 3.12, PySide6 6.12, yt-dlp 2026.11.23, requests 2.34, FFmpeg 9.0, SQLite, pytest, pytest-qt, PyInstaller e Inno Setup.

## Dependencias externas que NO se incluyen en el repositorio

Para mantener el repositorio ligero y respetar las licencias de terceros, **no se versionan binarios**:

| Componente | Cómo obtenerlo | Licencia |
| --- | --- | --- |
| FFmpeg / FFprobe | [ffmpeg.org/download](https://ffmpeg.org/download.html) (p. ej. builds de gyan.dev o BtbN). Colócalos en `tools\ffmpeg\bin` o en el `PATH`. | LGPL/GPL según el build |
| Deno | Se instala con `pip install deno` (incluido en `requirements.txt`); `build.ps1` lo copia a `tools\deno`. | MIT |
| Inno Setup (solo instalador) | [jrsoftware.org](https://jrsoftware.org/isinfo.php) | Licencia de Inno Setup |

Si redistribuyes una build que incluya FFmpeg compilado con componentes GPL, la distribución completa debe cumplir la GPL (ofrecer el código fuente correspondiente). Los textos de licencia están en [`licenses/`](licenses/) y el resumen en [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## English summary

**Deep Media Downloader** is a Windows desktop app (Python 3.12, PySide6/Qt) built on top of **yt-dlp** and **FFmpeg**. It analyzes URLs from thousands of sites, lets you pick formats, downloads through a persistent queue (pause/resume, retries, speed limit, parallel HLS/DASH fragments), remuxes **without re-encoding** whenever possible, and verifies every file with FFprobe. It ships production profiles (Original master, Videomapping/VJ, Audio production, Universal MP4, Digital archive), history, a local library and a dependency diagnostics page. No telemetry, no ads, no DRM circumvention.

**Quick start (Windows, PowerShell):**

```powershell
.\setup.ps1      # creates .venv and installs dependencies
.\run.ps1        # launches the app
.venv\Scripts\python.exe -m pytest -m "not network and not slow"
```

The UI is currently in Spanish; i18n contributions (English and others) are very welcome — see the open issues.

## Roadmap

- [ ] Traducción completa de la interfaz al inglés (i18n) / Full English UI.
- [ ] Builds para macOS y Linux / macOS and Linux builds.
- [ ] Releases automáticos en GitHub con instalador / Automated GitHub releases.
- [ ] Integración continua en Windows además de Linux.
- [ ] Más perfiles de exportación para VJ y videomapping (HAP, ProRes vía FFmpeg).

## Contribuir · Contributing

¿Quieres ayudar? Revisa los issues marcados como [`good first issue`](https://github.com/deepmappingchiapasmx/deepmapping-media-downloader/issues?q=is%3Aopen+label%3A%22good+first+issue%22), lee [CONTRIBUTING.md](CONTRIBUTING.md) y abre un Pull Request. Las preguntas e ideas van en [Discussions](https://github.com/deepmappingchiapasmx/deepmapping-media-downloader/discussions). Este proyecto sigue el [Código de Conducta](CODE_OF_CONDUCT.md) (Contributor Covenant).

Want to help? Check the `good first issue` label, read CONTRIBUTING.md and open a Pull Request. Spanish and English are both welcome.

## Créditos · Credits

Creado por **Estanyol · Deep Mapping** — estudio de videomapping y arte audiovisual en San Cristóbal de las Casas, Chiapas, México.
🌐 [deepmapping-chiapas.mx](https://deepmapping-chiapas.mx) · ✉️ deepmapping.chiapas@gmail.com

## Licencia · License

Código bajo licencia **MIT** — ver [LICENSE](LICENSE). Las dependencias conservan sus propias licencias (ver [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)).
