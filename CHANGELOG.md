# Changelog

Todas las fechas usan el formato `AAAA-MM-DD`.

## [Sin publicar] — 2026-12-13

Cambios del núcleo (`core/`) hechos después de la 1.2.0. **Todavía no tienen selector en la interfaz**; se usan desde el código y las opciones de descarga (`DownloadOptions`).

### Añadido

- **Perfil `blender`**: descarga en MOV y exporta una **secuencia de imágenes** (PNG por defecto; también JPG, EXR, TIFF o DPX) a los FPS indicados (24 por defecto) para el secuenciador de vídeo (VSE) de Blender.
- **Perfil `broadcast`**: contenedor **MXF** (vídeo DNxHD, audio PCM de 24 bits) para entrega profesional.
- **Sistema de complementos** (`core/plugins.py`): ganchos `post_download` que se ejecutan al terminar una descarga correcta. Incluye el complemento `blender_export` (`core/blender_export.py`), que prepara la secuencia de imágenes, el `metadata.json` y un script de Blender `import_to_blender.py` que las importa. Viene **desactivado por defecto**.
- Reconocimiento de códecs profesionales en MOV y MXF: ProRes, DNxHD/DNxHR, Motion JPEG y PCM de 32/64 bits flotantes.
- `FFmpegTools.finalize_image_sequence` para extraer la secuencia de imágenes con FFmpeg.
- `installer/installer.iss` (script de Inno Setup) incluido en el repositorio.

### Verificación

- 122 pruebas superadas en Linux (Python 3.12) con estos cambios (sin las marcadas `network`/`slow`).

## [1.2.0] — 2026-12-08

### Añadido

- **Análisis en cascada**: si un método falla se prueba el siguiente automáticamente — enlace directo → motor yt-dlp → **modo navegador** (imita la huella TLS de Chrome con curl_cffi, útil ante Cloudflare) → **detector de vídeos en la página** (HLS, DASH, MP4/WebM/MP3, `<video>`, `og:video`, JSON y reproductores incrustados). La interfaz muestra cada intento.
- Páginas con varios vídeos detectados: se abre el selector para elegir cuáles descargar.
- **Usar sesión del navegador** (Firefox, Chrome, Edge, Brave, Opera, Vivaldi, Chromium) o un `cookies.txt` para sitios que exigen sesión o verificación de edad. Si la lectura falla, se reintenta sin sesión.
- **Pegar y descargar**: un clic pega el enlace, lo analiza y lo encola con la mejor calidad sin pérdida.
- Cabeceras Referer/Origin por descarga para CDN que las exigen.
- 8 pruebas nuevas (123 en total), incluida la descarga real de HLS sin códecs declarados.

### Corregido

- Los errores HTTP (404, 410, 403, 429, 5xx) se mostraban como «No se pudo completar la conexión». Ahora se indica el código real, su significado y el detalle técnico.
- Los flujos HLS/DASH que no declaran sus códecs se trataban como «sin vídeo ni audio» y fallaban con «No hay una combinación de vídeo y audio disponible». Ahora se descargan y los códecs se comprueban con FFprobe.
- Las peticiones a enlaces directos usaban un agente HTTP propio que muchos CDN rechazan; ahora se presentan como un navegador.

## [1.1.0] — 2026-12-07

### Añadido

- **Listas de reproducción y canales**: ventana de selección con filtro, Todo/Nada, modo, calidad máxima y formato comunes. Los elementos se analizan al empezar su descarga (encolar cientos es instantáneo).
- **Varias URLs a la vez**: botón «Varias URLs», detección de varios enlaces al pegar y arrastrar y soltar en toda la ventana.
- **Pausa real** por descarga y «Pausar todo», conservando lo descargado.
- **Actualizar motor**: descarga yt-dlp y yt-dlp-ejs oficiales de PyPI, verifica SHA-256 y los activa al reiniciar, con vuelta automática a la copia empaquetada si fallan.
- Soporte completo de YouTube con **Deno** + **yt-dlp-ejs** (requisito de yt-dlp desde 2025.11), incluidos en el paquete.
- Límite de velocidad, fragmentos HLS/DASH en paralelo (por defecto 4) y límite de elementos por lista.
- Monitor opcional del portapapeles, notificaciones de Windows al terminar, icono en la bandeja y atajos de teclado.
- Carátula incrustada en M4A, MP3 y FLAC (modo audio).
- Instancia única: un segundo arranque envía sus enlaces a la ventana abierta; admite URLs como argumentos.
- Edición portable real: el ZIP incluye `portable.flag` y guarda los datos junto al ejecutable.
- Autocomprobación del ejecutable empaquetado durante `build.ps1`.
- 19 pruebas nuevas (115 en total).

### Corregido

- El botón **Analizar** dejaba de funcionar tras el primer análisis (se consultaba un hilo Qt ya destruido).
- Las conexiones SQLite nunca se cerraban (`with sqlite3.connect()` solo confirma la transacción).
- Se enviaba un User-Agent propio a yt-dlp para todos los sitios, lo que provocaba bloqueos y formatos reducidos en plataformas que exigen el de un navegador.
- La miniatura se incrustaba aunque la opción estuviera desactivada.
- Con varios idiomas de subtítulos solo se conservaba el primero.
- Los nombres de archivo `filename*=UTF-8''…` (RFC 5987) de enlaces directos se ignoraban.
- La comprobación de actualizaciones comparaba versiones como texto (`2026.09.26` ≠ `2026.9.26`) y anunciaba actualizaciones falsas.
- Quitar un trabajo de la cola dejaba sus temporales huérfanos en disco.
- Los directos podían encolarse y quedarse descargando indefinidamente; ahora se avisa y se bloquean.
- «Sign in to confirm you're not a bot» se mostraba como verificación de edad; textos con «license» o «encrypted» se clasificaban como DRM.
- Abrir la aplicación dos veces ejecutaba los mismos trabajos en paralelo y pausaba los de la primera ventana.
- El historial no se ordenaba por fecha de finalización.
- Cambiar de perfil no actualizaba la descripción del modo.
- Los análisis de sitios conocidos (YouTube, Vimeo…) ya no hacen una sonda HTTP previa innecesaria.

## [1.0.0] — 2026-12-02

### Añadido

- Aplicación de escritorio Windows 11 en Python 3.12 + PySide6.
- Interfaz oscura en español con isotipo SVG, iconos monocromos y paleta corporativa.
- Seis módulos funcionales: Nueva descarga, Cola, Historial, Biblioteca multimedia, Configuración y Sistema/dependencias.
- Análisis real con yt-dlp y enlaces directos HTTP/HTTPS.
- Soporte de HLS y DASH sin DRM.
- Modos Vídeo + audio, Solo vídeo y Solo audio.
- Perfiles ORIGINAL MASTER, VIDEOMAPPING/VJ, AUDIO PRODUCTION, UNIVERSAL MP4 y ARCHIVO DIGITAL.
- Selección de calidad, contenedor, plantilla de nombre y carpeta de destino.
- Descarga directa con reanudación mediante `Range` y verificación de tamaño.
- Cola concurrente con progreso, velocidad, ETA, cancelación, reintento y reanudación.
- Historial persistente en SQLite y detección de duplicados.
- Remultiplexado con FFmpeg sin recodificación cuando es posible.
- Extracción de audio y conversión opcional autorizada.
- Conservación/incrustación de metadatos, capítulos, miniaturas y subtítulos.
- Verificación de integridad con FFprobe y exportación de ficha técnica JSON.
- Biblioteca local con escaneo, filtros y caché de metadatos.
- Diagnóstico de dependencias, versiones, espacio y comprobación de actualizaciones.
- Persistencia de ajustes y geometría de ventana.
- Modo portable y directorio de datos configurable.
- Suite de 96 pruebas con FFmpeg real, servidor HTTP local, HLS/DASH, cola, cancelación, persistencia y UI.
- Scripts `setup.ps1`, `run.ps1` y `build.ps1`.
- Configuración de PyInstaller, icono `.ico` multi-resolución e instalador de Inno Setup.
- Documentación: README, arquitectura, guía de usuario, seguridad, agentes y licencias de terceros.

### Limitaciones conocidas

- El ejecutable de PyInstaller no está firmado. Equipos con Smart App Control o Device Guard pueden bloquearlo; no se modifican políticas globales.
- El instalador requiere Inno Setup 6 instalado para compilarse.
- La comprobación de actualizaciones consulta la API pública de GitHub; no se ejecuta automáticamente por defecto.
- No se admiten listas de reproducción, cookies, cuentas privadas ni contenido DRM.
