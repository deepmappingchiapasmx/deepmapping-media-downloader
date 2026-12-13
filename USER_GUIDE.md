# Guía de usuario

## 1. Instalación y arranque

### Desde el código fuente

1. Instala **Python 3.12** para Windows.
2. Instala FFmpeg/FFprobe (por ejemplo, `winget install --id Gyan.FFmpeg -e --scope user`).
3. Abre PowerShell en la carpeta del proyecto.
4. Ejecuta:

```powershell
.\setup.ps1
.\run.ps1
```

`setup.ps1` crea `.venv`, instala las dependencias fijadas y comprueba FFmpeg. No requiere administrador.

### Edición portable

1. Descomprime `DeepMediaDownloader-1.2.0-portable.zip` o abre la carpeta `dist\DeepMediaDownloader`.
2. Ejecuta `DeepMediaDownloader.exe`.
3. No requiere instalación. Si Smart App Control bloquea el ejecutable sin firma, usa `run.ps1` desde el código fuente o solicita a tu organización un binario firmado.

### Instalador

Ejecuta `DeepMediaDownloader-1.2.0-Setup.exe`. Se instala en `%LOCALAPPDATA%\Programs\DeepMediaDownloader` y crea accesos directos en el menú Inicio. No requiere administrador.

## 2. Nueva descarga

![Nueva descarga](capturas/03-ficha-tecnica.png)

### 2.1 Analizar una URL

1. Pega una URL `http://` o `https://` en **URL del contenido**.
2. Pulsa **Analizar contenido** o Enter.
3. Espera a que aparezca la **Ficha técnica**.

La aplicación acepta:

- Enlaces directos a archivos multimedia (MP4, MKV, WebM, MOV, M4A, MP3, FLAC, etc.).
- HLS (`.m3u8`).
- DASH (`.mpd`).
- Páginas compatibles con yt-dlp.

No acepta `file:`, `ftp:`, `javascript:`, `data:`, credenciales embebidas, listas de reproducción ni contenido DRM.

### 2.2 Ficha técnica

Muestra, cuando el origen lo permite:

- Miniatura, título, autor/canal y plataforma.
- Duración, resolución, FPS, códecs de vídeo y audio, HDR y tamaño estimado.
- Número de formatos disponibles.
- Estado de protección DRM.
- Capítulos y subtítulos detectados.

### 2.3 Perfil de producción

| Perfil | Cuándo usarlo | Efecto |
| --- | --- | --- |
| **ORIGINAL MASTER** | Conservar la mejor calidad | Elige las mejores pistas y evita recodificar. |
| **VIDEOMAPPING / VJ** | Producción visual | Solo vídeo, contenedor compatible, sin audio. |
| **AUDIO PRODUCTION** | Música y podcast | Solo audio, mejor pista disponible. |
| **UNIVERSAL MP4** | Compartir o editar | MP4; permite conversión si el códec no es compatible. |
| **ARCHIVO DIGITAL** | Preservación | Metadatos, subtítulos y capítulos; contenedor de archivo. |

> **Novedad en el código (13 de diciembre de 2026):** el núcleo ya admite los perfiles `blender` (exporta una secuencia de imágenes para el secuenciador de Blender) y `broadcast` (MXF) y un sistema de complementos. Todavía no aparecen en el selector de perfiles de la interfaz; consulta el [CHANGELOG](CHANGELOG.md).

### 2.4 Modo

- **Vídeo + audio**: mejor vídeo y mejor audio, unidos sin pérdida cuando sea posible.
- **Solo vídeo**: elimina el audio.
- **Solo audio**: extrae la mejor pista de audio.

### 2.5 Calidad y formato

- **Calidad**: `AUTO / original` o un límite (2160p, 1440p, 1080p, 720p, 480p, 360p…). En audio, la calidad se expresa en kbps cuando el origen la ofrece.
- **Formato de salida**: `AUTO — recomendado` o un contenedor concreto.
  - Vídeo: MP4, MKV, WEBM, MOV, TS, AVI.
  - Audio: M4A, AAC, OPUS, OGG, MP3, FLAC, WAV.

Si el contenedor no admite los códecs originales, la aplicación avisa. Activa **Permitir recodificación cuando sea necesario** solo si aceptas perder la copia directa.

### 2.6 Carpeta de destino

Pulsa **Cambiar…** para elegir otra carpeta. La carpeta se crea si no existe. Los archivos existentes nunca se sobrescriben: se añade `(1)`, `(2)`, etc.

### 2.7 Metadatos y archivos

- **Descargar subtítulos disponibles**: descarga los subtítulos que ofrece el origen y los conserva como archivos `.srt` junto al vídeo.
- **Exportar ficha técnica a JSON**: crea `<archivo>.info.json` con información del origen, opciones, verificación y hash SHA-256.
- **Incrustar título, autor y descripción**: añade metadatos al contenedor cuando es compatible.
- **Incrustar miniatura**: añade la miniatura como imagen adjunta (MP4/MKV/MOV).
- **Permitir recodificación cuando sea necesario**: autoriza la conversión de códecs.

### 2.8 Añadir a la cola

Pulsa **Añadir a la cola**. Si ya existe una descarga activa o completada con la misma URL, modo, contenedor y carpeta, se avisa y no se duplica.

### 2.9 Listas, canales y varias URLs

- Si la URL es una **lista de reproducción o un canal**, se abre una ventana con todos los elementos. Marca los que quieras (botones **Todo**/**Nada** y filtro por título), elige modo, calidad máxima y formato, y pulsa **Añadir a la cola**. Cada elemento se analiza cuando le llega el turno, así que añadir cientos de vídeos es instantáneo.
- **Varias URLs**: pulsa el botón del mismo nombre, pega enlaces separados por líneas o espacios, o simplemente pega/arrastra un texto con varios enlaces: la aplicación los detecta.
- **Arrastrar y soltar**: suelta enlaces desde el navegador en cualquier parte de la ventana.
- Con **Formato = AUTO** se conservan los códecs originales sin pérdida. Elegir un formato concreto en estas ventanas autoriza la recodificación cuando sea necesaria.

### 2.10 Sitios difíciles: métodos alternativos y sesión

- **Pegar y descargar**: copia el enlace en el navegador y pulsa ese botón; la aplicación lo analiza y lo añade a la cola con la mejor calidad sin pérdida.
- Si un sitio no se reconoce, la aplicación prueba sola, en este orden: enlace directo, motor yt-dlp, **modo navegador** y **búsqueda del vídeo dentro de la página**. Verás cada paso bajo el campo de URL.
- Si el sitio exige iniciar sesión o confirmar la edad, ve a **Configuración → Acceso a sitios** y elige tu navegador en **Usar sesión del navegador** (Firefox es el más fiable; con Chrome, Edge o Brave cierra el navegador antes) o selecciona un `cookies.txt` exportado.
- Los mensajes de error indican el código real del sitio (por ejemplo **HTTP 410**: el sitio dice que el contenido no está disponible) y un **detalle técnico**.
- No es posible descargar contenido con DRM (Netflix, Disney+, Prime Video, HBO Max, Spotify…).

### 2.11 Atajos de teclado

| Atajo | Acción |
| --- | --- |
| `Ctrl+L` / `Ctrl+N` | Ir al campo de URL |
| `Ctrl+Shift+V` | Descargar el enlace del portapapeles |
| `Ctrl+1` … `Ctrl+6` | Cambiar de página |

## 3. Cola de descargas

![Cola](capturas/05-cola-de-descargas.png)

La cola muestra:

- Estado: en espera, descargando, procesando, verificando, completado, pausado, cancelado o fallido.
- Progreso, velocidad, ETA, tamaño descargado y fase.
- Botones para cancelar, reintentar, pausar/reanudar y abrir la carpeta.

### Concurrencia

Puedes configurar entre 1 y 6 descargas simultáneas en **Configuración**. Los trabajos se ejecutan en hilos separados y la interfaz permanece fluida.

### Pausar, cancelar y reanudar

- **Pausar** detiene la descarga conservando lo descargado; **Reanudar** la continúa. **Pausar todo** detiene la cola completa.
- **Cancelar** detiene la descarga y conserva el archivo `.part` en el staging.
- **Quitar** (icono de papelera) elimina el trabajo y sus archivos temporales.
- **Reanudar** continúa desde el byte descargado si el servidor admite `Range`.
- Al cerrar la aplicación, los trabajos activos se pausan y pueden reanudarse al volver a abrirla.

### Reintentar

Un trabajo fallido se puede reintentar desde la cola. Se conservan las opciones originales.

## 4. Historial

![Historial](capturas/09-historial.png)

- Busca por título, plataforma o URL.
- Filtra por estado.
- Abre la carpeta del archivo.
- Copia la ruta.
- Limpia el historial (no elimina los archivos descargados).
- Los registros se guardan en SQLite y sobreviven al reinicio.

## 5. Biblioteca multimedia

![Biblioteca](capturas/08-biblioteca.png)

1. Elige la carpeta de biblioteca con **Cambiar carpeta**.
2. Pulsa **Escanear carpeta**.
3. Filtra por nombre o tipo.
4. Consulta duración, resolución, códecs, tamaño y fecha de modificación.
5. Abre el archivo o su carpeta.

La biblioteca usa FFprobe y una caché por ruta, tamaño y fecha de modificación. Los archivos no se mueven ni se modifican. Se ignoran `.dmd_staging`, `.venv`, `build`, `dist` y `.git`.

## 6. Configuración

![Configuración](capturas/06-configuracion.png)

- **Carpeta de descargas** y **Carpeta de biblioteca**.
- **Descargas simultáneas** (1–6).
- **Reintentos** (0–10).
- **Plantilla de nombre**: tokens `{title}`, `{author}`, `{date}`, `{resolution}`, `{platform}`, `{id}`.
- Opciones iniciales de subtítulos, JSON, metadatos, miniatura y conversión.
- Idioma de la interfaz (español/inglés; el cambio completo se aplica al reiniciar).
- **Reanudar automáticamente la cola pendiente al iniciar**.
- **Comprobar actualizaciones al iniciar** (desactivado por defecto).
- Acceso a la carpeta de datos y al registro.

Pulsa **Guardar configuración**. Los ajustes se escriben de forma atómica en `config.json`.

### Plantillas de nombre

Ejemplos:

```text
{title}
{date} - {title} [{resolution}]
{author} - {title}
```

Los caracteres no válidos para Windows se sustituyen por `_`. Los nombres reservados (`CON`, `NUL`, `COM1`…) se prefijan con `_`. La extensión final la decide el contenedor.

## 7. Sistema y dependencias

![Sistema](capturas/07-sistema-y-dependencias.png)

Muestra:

- Versiones de la aplicación, Python, Qt, PySide6 y yt-dlp.
- Rutas y versiones de FFmpeg/FFprobe.
- Estado de SQLite y espacio libre.
- Botones para actualizar la comprobación, abrir el registro y copiar el diagnóstico.
- Comprobación de actualizaciones de la aplicación.

Si FFmpeg/FFprobe no aparecen:

1. Instálalos con `winget install --id Gyan.FFmpeg -e --scope user`.
2. Reinicia la aplicación para que se actualice `PATH`.
3. O coloca `ffmpeg.exe` y `ffprobe.exe` en `tools\ffmpeg\bin` (la edición portable los incluye).

## 8. Línea de comandos

```powershell
.\run.ps1 --version
.\run.ps1 --self-test
.\run.ps1 --diagnostics
.\run.ps1 --data-dir C:\ruta\de\datos
```

- `--self-test`: comprueba PySide6, yt-dlp, FFmpeg, FFprobe, SQLite, interfaz e iconos. Devuelve código 0 si todo está bien.
- `--diagnostics`: imprime el diagnóstico y las últimas líneas del registro.
- `--data-dir`: usa una carpeta de datos alternativa (útil para pruebas o perfiles separados).

## 9. Archivos y carpetas

| Contenido | Ubicación |
| --- | --- |
| Configuración | `%LOCALAPPDATA%\DeepMediaDownloader\config.json` |
| Base de datos | `%LOCALAPPDATA%\DeepMediaDownloader\history.sqlite3` |
| Registros | `%LOCALAPPDATA%\DeepMediaDownloader\logs` |
| Miniaturas | `%LOCALAPPDATA%\DeepMediaDownloader\cache\thumbnails` |
| Descargas | `%USERPROFILE%\Downloads\DeepMediaDownloader` (configurable) |
| Staging | `<carpeta de destino>\.dmd_staging\<job_id>` |

En modo portable (`portable.flag` junto al ejecutable), los datos van a `.\data`.

## 10. Solución de problemas

### «No se pudo analizar la URL»

- Comprueba que la URL empieza por `http://` o `https://`.
- Abre la URL en el navegador; puede haber caducado o requerir autorización.
- Algunos sitios cambian y yt-dlp necesita una versión más reciente: ve a **Sistema y dependencias → Actualizar motor** y reinicia la aplicación.

### «La plataforma bloqueó la descarga»

YouTube y otros servicios cambian sus protecciones a menudo. Actualiza el motor y comprueba en **Sistema y dependencias** que **Deno** aparece como disponible (es necesario para YouTube). Si el problema continúa, espera unos minutos y reintenta.

### «Emisión en directo»

Los directos y estrenos programados no se descargan mientras están en emisión. Vuelve a analizar la URL cuando termine y se publique la grabación.

### «Contenido protegido»

La aplicación no admite DRM ni elusión de credenciales. Usa una fuente autorizada sin DRM.

### «Se requiere recodificación»

El contenedor elegido no admite los códecs originales. Elige MKV o activa la conversión.

### La descarga se queda en 0 %

- Comprueba la conexión y el espacio libre.
- El servidor puede limitar peticiones; espera y reintenta.
- Revisa **Sistema y dependencias** y el registro.

### FFmpeg no encontrado

Instálalo o colócalo en `tools\ffmpeg\bin`. La edición portable compilada con `build.ps1` lo incluye.

### Smart App Control bloquea el EXE

El ejecutable no está firmado. Opciones:

1. Ejecutar desde el código fuente con `run.ps1`.
2. Firmar el EXE con un certificado de tu organización.
3. Usar un equipo sin esa política.

No desactives políticas globales de seguridad.

## 11. Uso responsable

Descarga solo contenido sobre el que tengas derechos. Respeta los términos de servicio de cada plataforma, los derechos de autor y la privacidad de terceros. La aplicación no incluye cuentas, cookies ni mecanismos para saltar restricciones.
