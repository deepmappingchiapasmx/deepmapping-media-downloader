# Deep Media Downloader

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE) ![Python 3.12](https://img.shields.io/badge/python-3.12-blue) ![Platform: Windows](https://img.shields.io/badge/platform-Windows%2010%2F11-0078D6) [![CI](https://github.com/deepmappingchiapasmx/deepmapping-media-downloader/actions/workflows/ci.yml/badge.svg)](https://github.com/deepmappingchiapasmx/deepmapping-media-downloader/actions/workflows/ci.yml)

> Descargador multimedia de escritorio (PySide6 + yt-dlp + FFmpeg) pensado para producción audiovisual y videomapping: analiza, descarga, remultiplexa sin recodificar y verifica con FFprobe.
> *Desktop media downloader for video production and projection mapping workflows. English summary below.*

> [!IMPORTANT]
> **Uso responsable / Responsible use.** Esta herramienta es para descargar contenido **sobre el que tienes derechos** (material propio, con licencia libre o con permiso del titular). Cada usuario es responsable de cumplir los **términos de servicio** de los sitios que usa y las leyes de **derechos de autor** de su país. El proyecto no elude DRM ni ningún otro mecanismo de protección.
> *This tool is meant for downloading content you have the rights to. You are solely responsible for complying with each site's terms of service and with copyright law. It does not circumvent DRM.*

Aplicación de escritorio para Windows 11 que analiza, descarga, remultiplexa y verifica contenido multimedia autorizado. Interfaz oscura en español, cola persistente, historial, biblioteca local y diagnóstico de dependencias.

> *Capturas reales de la versión 1.2.0 (ver [guía paso a paso](#instalación-paso-a-paso)).*

![Deep Media Downloader — ficha técnica y opciones](docs/capturas/03-ficha-tecnica.png)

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
- *En el código, aún sin selector en la interfaz* (13 de diciembre de 2026): perfiles `blender` (secuencia de imágenes para el secuenciador de Blender) y `broadcast` (MXF), y un sistema de complementos con el complemento `blender_export` (desactivado por defecto). Detalle en el [CHANGELOG](CHANGELOG.md).
- Sin recodificación salvo que el contenedor elegido no admita los códecs originales y el usuario lo autorice.
- Conservación de códecs, HDR, FPS, metadatos, capítulos, miniaturas y nombres Unicode.
- Nombres seguros para Windows, sin sobrescritura y con sufijos `(1)`, `(2)`…
- Cola con concurrencia configurable, progreso, velocidad, ETA, cancelación, reintento y reanudación.
- Historial persistente, detección de duplicados y verificación de integridad con FFprobe.
- Exportación de ficha técnica JSON y descarga opcional de subtítulos.
- Biblioteca local con escaneo y caché de metadatos.
- Diagnóstico de FFmpeg, FFprobe, yt-dlp, SQLite y espacio de datos.
- Sin telemetría, publicidad, credenciales ni mecanismos de elusión de DRM.


## Instalación paso a paso

> **Resumen:** hoy no hay instalador publicado (aún no hay *Releases*), así que la forma más fácil es descargar el código y ejecutar dos scripts: `setup.ps1` (instala todo) y `run.ps1` (abre la app). No necesitas ser programador; tardas unos 10 minutos.

### Opción A · Windows 10/11 (la más fácil, recomendada)

**Paso 1. Instala Python 3.12.** Descárgalo de <https://www.python.org/downloads/windows/> (elige *Windows installer (64-bit)* de la serie **3.12.x**). Importante: **Python 3.13 o 3.11 no sirven**; el proyecto exige exactamente 3.12 (`requires-python = ">=3.12,<3.13"`). Durante la instalación marca **"Add python.exe to PATH"**.

**Paso 2. Descarga el proyecto.** Tienes dos maneras:

- *Sin Git:* abre <https://github.com/deepmappingchiapasmx/deepmapping-media-downloader/archive/refs/heads/main.zip>, descomprime el ZIP (por ejemplo en `C:\Programas\deepmapping-media-downloader`).
- *Con Git:* instala Git desde <https://git-scm.com/download/win> y ejecuta en PowerShell:

```powershell
git clone https://github.com/deepmappingchiapasmx/deepmapping-media-downloader.git
cd deepmapping-media-downloader
```

**Paso 3. Abre PowerShell en esa carpeta.** En el Explorador de archivos entra a la carpeta del proyecto, haz clic en la barra de direcciones, escribe `powershell` y pulsa Enter.

**Paso 4. Instala todo con un solo comando.** Este script crea un entorno aislado (`.venv`), instala las dependencias con versiones fijas (PySide6, yt-dlp, Deno, etc.) y, si falta, instala FFmpeg con `winget`:

```powershell
.\setup.ps1 -InstallFfmpeg
```

Tarda unos minutos (el entorno ocupa cerca de 850 MB). Si PowerShell dice que *la ejecución de scripts está deshabilitada*, usa esta variante:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1 -InstallFfmpeg
```

Al terminar verás `Setup complete.`. Si instalaste FFmpeg ahora, **cierra y vuelve a abrir PowerShell** para que Windows lo encuentre.

**Paso 5. Abre la aplicación.**

```powershell
.\run.ps1
```

(También puedes hacer doble clic en **`Abrir Deep Media Downloader.cmd`** una vez hecho el Paso 4.) Debe abrirse la ventana oscura de la captura de abajo.

**Paso 6. Verifica la instalación.** En la app entra a **Sistema y dependencias**: debe decir **OPERATIVO** y listar FFmpeg, FFprobe, yt-dlp y Deno. O bien, desde PowerShell:

```powershell
.\run.ps1 --version        # imprime 1.2.0
.\run.ps1 --self-test      # lista [OK] por cada componente
```

![Pantalla principal tras instalar](docs/capturas/01-pantalla-principal.png)

### Opción B · Ejecutable portable o instalador (compílalo tú)

Si prefieres un `.exe` sin abrir PowerShell cada vez, después de la Opción A ejecuta:

```powershell
.\build.ps1                 # pruebas + EXE portable + ZIP + instalador
.\build.ps1 -SkipInstaller  # solo EXE portable y ZIP
```

El resultado queda en `dist\DeepMediaDownloader\` (portable) e `installer\output\` (instalador, requiere [Inno Setup 6](https://jrsoftware.org/isinfo.php)). Si Windows bloquea el `.exe` sin firma, usa `run.ps1` (ver *Solución de problemas*).

### Opción C · Linux y macOS (desde el código fuente)

> Verificado en **Linux (Debian 13, Python 3.12.16)**: instalación, `--self-test`, 122 pruebas y las capturas de esta guía se hicieron así. **macOS no se ha probado**; los pasos son los equivalentes habituales. La app está pensada para Windows, así que algunas funciones (notificaciones, rutas) pueden variar.

1. Instala Python 3.12, Git y FFmpeg.
   - **Debian/Ubuntu:** `sudo apt install git ffmpeg python3.12 python3.12-venv libxcb-cursor0 libegl1` (si tu versión no trae Python 3.12 usa [uv](https://docs.astral.sh/uv/): `uv venv -p 3.12 .venv`).
   - **macOS (Homebrew):** `brew install python@3.12 ffmpeg git`.
2. Clona y prepara el entorno:

```bash
git clone https://github.com/deepmappingchiapasmx/deepmapping-media-downloader.git
cd deepmapping-media-downloader
python3.12 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
```

3. Ejecuta la app y verifica:

```bash
PYTHONPATH=src .venv/bin/python -m deep_media_downloader.main            # abre la ventana
PYTHONPATH=src .venv/bin/python -m deep_media_downloader.main --self-test # comprobación
```

### Ejecutar las pruebas (opcional)

```powershell
.venv\Scripts\python.exe -m pytest -m "not network and not slow"      # Windows
```
```bash
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -m "not network and not slow"   # Linux/macOS
```

Resultado esperado: **122 passed**.

### Actualizar a una versión nueva

```powershell
git pull
.\setup.ps1
```

## Primeros pasos: tu primera descarga

> Los ejemplos usan **Big Buck Bunny** (© Blender Foundation, licencia **CC BY 3.0**), un vídeo libre para pruebas. Usa siempre contenido sobre el que tengas derechos.

**1. Abre *Nueva descarga*.** Es la pantalla de inicio. Arriba hay el cuadro de URL; abajo a la izquierda la *ficha técnica* y a la derecha las *opciones de descarga*.

![1. Pantalla principal](docs/capturas/01-pantalla-principal.png)

**2. Pega la URL** del vídeo o audio (también puedes arrastrar un enlace a la ventana, o usar **Pegar** / **Pegar y descargar** / **Varias URLs**).

![2. Pegar una URL](docs/capturas/02-pegar-url.png)

**3. Pulsa *Analizar contenido*.** Tras unos segundos aparece la **ficha técnica**: título, miniatura, plataforma, resolución, contenedor, tamaño y formatos disponibles. Si algo falla verás el motivo en rojo bajo el cuadro de URL.

![3. Ficha técnica](docs/capturas/03-ficha-tecnica.png)

**4. Elige cómo guardarlo.** Selecciona el *Perfil de producción* (ORIGINAL MASTER, VIDEOMAPPING / VJ, AUDIO PRODUCTION, UNIVERSAL MP4 o ARCHIVO DIGITAL), el *Modo* (Vídeo + audio, Solo vídeo o Solo audio), la calidad, el formato y la **carpeta de destino**. Los perfiles solo son puntos de partida; puedes ajustar todo.

![4. Opciones de descarga](docs/capturas/04-opciones-de-descarga.png)

**5. Pulsa *Añadir a la cola y descargar*.** Se abre la **Cola de descargas** con progreso, velocidad y tiempo restante. Puedes **Pausar**, **Cancelar** o usar **Pausar todo / Reanudar todo**. Al terminar, la app verifica el archivo con FFprobe antes de marcarlo como completado.

![5. Cola de descargas](docs/capturas/05-cola-de-descargas.png)

**6. Encuentra tus archivos.** En **Historial** ves lo descargado (con búsqueda y filtro) y en **Biblioteca multimedia** puedes escanear una carpeta y ver duración, resolución y códecs.

| Historial | Biblioteca multimedia |
| --- | --- |
| ![Historial](docs/capturas/09-historial.png) | ![Biblioteca](docs/capturas/08-biblioteca.png) |

**7. Ajusta la aplicación (opcional).** En **Configuración** defines carpeta de descargas, descargas simultáneas, plantilla de nombre (`{title}`, `{author}`, `{date}`, `{resolution}`, `{platform}`, `{id}`), límite de velocidad y la sesión del navegador para sitios que piden iniciar sesión.

![Configuración](docs/capturas/06-configuracion.png)

**8. Comprueba el estado.** **Sistema y dependencias** muestra versiones y rutas de FFmpeg, FFprobe, yt-dlp y Deno, y permite **Actualizar motor** (yt-dlp) cuando un sitio deja de funcionar.

![Sistema y dependencias](docs/capturas/07-sistema-y-dependencias.png)

*Las capturas se tomaron en Linux con la versión 1.2.0; en Windows el aspecto es el mismo (cambian las rutas, p. ej. `C:\Users\tu-usuario\Downloads\DeepMediaDownloader`).*

## Solución de problemas

| Síntoma | Causa probable | Solución |
| --- | --- | --- |
| `Python 3.12 is required` al ejecutar `setup.ps1` | Tienes otra versión (3.11/3.13) o Python no está en el PATH | Instala **Python 3.12.x** desde python.org y marca *Add python.exe to PATH*. Comprueba con `py -3.12 --version`. |
| PowerShell: *"la ejecución de scripts está deshabilitada"* | Directiva de ejecución de Windows | `powershell -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1` (o `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`). |
| *"FFmpeg/FFprobe were not found on PATH"* | FFmpeg no está instalado o no reiniciaste la terminal | `winget install --id Gyan.FFmpeg -e --scope user`, cierra y abre PowerShell. Manualmente: descarga de <https://www.gyan.dev/ffmpeg/builds/> y copia `ffmpeg.exe` y `ffprobe.exe` a `tools\ffmpeg\bin`. |
| *Sistema y dependencias* muestra **PARCIAL** o **INCOMPLETO** / falta Deno | Deno no se instaló | `.venv\Scripts\pip install -r requirements.txt` (Deno viene como paquete `deno`). Sin Deno, **YouTube puede fallar**; el resto de sitios no lo necesita. |
| Error de pip al instalar (*timeout*, *No matching distribution*) | Sin Internet, proxy, o Python de 32 bits / versión incorrecta | Revisa la conexión; usa Python **64-bit 3.12**; reintenta `.\setup.ps1`. |
| Windows bloquea el `.exe` (*Smart App Control* / SmartScreen) | El ejecutable no está firmado digitalmente | Usa `run.ps1` o `Abrir Deep Media Downloader.cmd` (ejecutan el código con el Python del entorno), o firma el `.exe`. |
| *"Sign in to confirm you're not a bot"*, *PO token*, *challenge solving* | YouTube exige verificación | Comprueba que Deno está disponible, pulsa **Actualizar motor** y, si sigue, en *Configuración → Acceso a sitios* elige tu navegador (Firefox es lo más fiable) o un `cookies.txt`. |
| *"El navegador elegido tiene sus cookies bloqueadas o cifradas"* | Chrome/Edge/Brave bloquean su base de cookies mientras están abiertos | Cierra ese navegador por completo, o usa Firefox / un archivo `cookies.txt`. |
| Un sitio deja de funcionar de pronto | yt-dlp quedó desactualizado | **Sistema y dependencias → Actualizar motor**. |
| *"El contenido parece estar protegido con DRM…"* | El contenido está protegido | No es compatible a propósito; la app no elude DRM. |
| El archivo existe pero no aparece como completado | Falló la verificación FFprobe | Abre **Historial** para ver el detalle y revisa el registro (**Sistema → Abrir registro**). |
| Linux: *"Could not load the Qt platform plugin xcb"* | Falta una librería de Qt | `sudo apt install libxcb-cursor0 libegl1 libxkbcommon-x11-0`. |
| Otra duda | | Copia el diagnóstico con **Sistema → Copiar diagnóstico** y abre un [issue](https://github.com/deepmappingchiapasmx/deepmapping-media-downloader/issues) (sin datos personales). |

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
├─ docs/capturas/    # capturas reales de la interfaz (v1.2.0)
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
- `dist\DeepMediaDownloader-1.2.0-portable.zip` — archivo portable.
- `installer\output\DeepMediaDownloader-1.2.0-Setup.exe` — instalador, si Inno Setup 6 está disponible.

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

Python 3.12, PySide6 6.12, yt-dlp 2026.12.6, requests 2.34, FFmpeg 9.0, SQLite, pytest, pytest-qt, PyInstaller e Inno Setup.

## Dependencias externas que NO se incluyen en el repositorio

Para mantener el repositorio ligero y respetar las licencias de terceros, **no se versionan binarios**:

| Componente | Cómo obtenerlo | Licencia |
| --- | --- | --- |
| FFmpeg / FFprobe | [ffmpeg.org/download](https://ffmpeg.org/download.html) (p. ej. builds de gyan.dev o BtbN). Colócalos en `tools\ffmpeg\bin` o en el `PATH`. | LGPL/GPL según el build |
| Deno | Se instala con `pip install deno` (incluido en `requirements.txt`); `build.ps1` lo copia a `tools\deno`. | MIT |
| Inno Setup (solo instalador) | [jrsoftware.org](https://jrsoftware.org/isinfo.php) | Licencia de Inno Setup |

Si redistribuyes una build que incluya FFmpeg compilado con componentes GPL, la distribución completa debe cumplir la GPL (ofrecer el código fuente correspondiente). Los textos de licencia están en [`licenses/`](licenses/) y el resumen en [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## English quick start

**Deep Media Downloader** is a Windows desktop app (Python 3.12, PySide6/Qt) built on **yt-dlp** and **FFmpeg**: analyze a URL, pick a production profile, download through a persistent queue and verify the file with FFprobe. No telemetry, no DRM circumvention. Use it only for content you have the rights to.

**Windows (recommended)**

1. Install **Python 3.12.x (64-bit)** from <https://www.python.org/downloads/windows/> and tick *Add python.exe to PATH* (3.11 and 3.13 are *not* supported).
2. Get the code: `git clone https://github.com/deepmappingchiapasmx/deepmapping-media-downloader.git` (or download the ZIP) and open PowerShell in that folder.
3. Run `.\setup.ps1 -InstallFfmpeg` (creates `.venv`, installs pinned dependencies and FFmpeg via winget). If scripts are blocked: `powershell -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1 -InstallFfmpeg`. Reopen PowerShell afterwards.
4. Run `.\run.ps1` to open the app. Check **System and dependencies** says *OPERATIVO* (or run `.\run.ps1 --self-test`).
5. Optional: `.\build.ps1` builds a portable EXE and an installer (needs Inno Setup 6).

**Linux (verified) / macOS (untested)**

```bash
git clone https://github.com/deepmappingchiapasmx/deepmapping-media-downloader.git && cd deepmapping-media-downloader
python3.12 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt   # needs ffmpeg installed
PYTHONPATH=src .venv/bin/python -m deep_media_downloader.main
```

**First download:** *New download* → paste URL → *Analyze content* → choose profile / mode / quality / folder → *Add to queue and download* → follow progress in *Download queue* → find files in *History* / *Media library*. See the screenshots in the Spanish walkthrough above. The UI is currently Spanish only; translations are welcome (see the open issues).

**Troubleshooting (short):** wrong Python → install 3.12; scripts blocked → `-ExecutionPolicy Bypass`; FFmpeg missing → `winget install --id Gyan.FFmpeg -e --scope user` and reopen the terminal; YouTube errors → click *Update engine* and make sure Deno is listed; unsigned EXE blocked → use `run.ps1`.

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
