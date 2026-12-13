# Informe de pruebas — Deep Media Downloader 1.0.0

- Fecha: **2026-12-02**
- Plataforma: **Windows 11 x64**
- Comando: `.venv\Scripts\python.exe -m pytest -q`
- Resultado: **96 pruebas superadas, 0 fallos, 0 errores, 0 omitidas**
- Duración: **52,48 s**
- Código de salida: **0**

## Entorno

| Elemento | Versión / detalle |
| --- | --- |
| Python | 3.12.10 (64 bits) |
| PySide6 / Qt | 6.12.1 |
| yt-dlp | 2026.11.23 |
| requests | 2.34.2 |
| FFmpeg / FFprobe | 9.0.1 (build Gyan full) |
| SQLite | 3.49.1 |
| pytest / pytest-qt | 9.2.0 / 4.5.0 |
| PyInstaller | 6.22.3 |
| Interfaz | `QT_QPA_PLATFORM=offscreen` en las pruebas de UI |

## Metodología

- Medios reales generados con FFmpeg: vídeo con audio, vídeo sin audio, audio solo, HLS, DASH y archivos de mayor tamaño (hasta 1280×720, 10 s).
- Servidor HTTP local con soporte `Range`, modo lento y errores controlados; no se usan mocks de FFmpeg.
- Pruebas de cola con hilos Qt reales, cancelación, concurrencia y cierre ordenado.
- Pruebas de interfaz con `pytest-qt` y renderizado offscreen.
- Pruebas de persistencia con SQLite real en directorios temporales.
- No se descargó contenido de terceros durante la suite.

## Distribución de casos

| Área | Archivo | Casos |
| --- | --- | --- |
| Seguridad de URLs y rutas | `tests/test_security.py` | 21 |
| Nombres y rutas Windows | `tests/test_naming.py` | 16 |
| Selección de formatos y perfiles | `tests/test_format_selection.py` | 11 |
| FFmpeg, FFprobe, integridad y metadatos | `tests/test_ffmpeg_tools.py` | 14 |
| Descarga directa, reanudación y cancelación | `tests/test_downloader.py` | 6 |
| Análisis directo, HLS y DASH | `tests/test_media_analyzer.py` | 4 |
| Cola, concurrencia y apagado | `tests/test_queue_manager.py` | 5 |
| SQLite, historial y duplicados | `tests/test_database.py` | 7 |
| Biblioteca local y caché | `tests/test_library.py` | 3 |
| Errores amigables | `tests/test_errors.py` | 7 |
| Tema, iconos y ventana principal | `tests/test_ui.py` | 2 |
| **Total** | | **96** |

## Cobertura funcional verificada

### Seguridad

- Aceptación de HTTP/HTTPS, Unicode, puertos válidos y fragmentos.
- Rechazo de esquemas locales (`file:`, `ftp:`, `javascript:`, `data:`), URLs relativas, credenciales embebidas, espacios, hosts vacíos, puertos inválidos, caracteres nulos y URLs demasiado largas.
- Bloqueo opcional de hosts privados.
- Redacción de credenciales, query y fragmento en registros.
- Validación de carpetas de salida.

### Nombres y rutas

- Conservación de Unicode y espacios.
- Sustitución de caracteres prohibidos de Windows.
- Nombres reservados (`CON`, `NUL`, `COM1`…), puntos finales y límites de longitud.
- Plantillas con tokens, plantillas vacías y tokens inválidos.
- Rutas únicas sin sobrescritura.
- Protección contra salida del directorio de destino.

### Formatos y perfiles

- Preferencia por pistas separadas de vídeo y audio de máxima calidad.
- Límites de calidad y etiquetas.
- Modos vídeo + audio, solo vídeo y solo audio.
- Detección de contenedores incompatibles y exigencia de permiso de conversión.
- Rechazo de DRM.
- Selección para enlaces directos y perfiles de producción.

### FFmpeg y FFprobe

- Sondeo de medios reales y error con archivo inexistente.
- Remultiplexado a MKV sin recodificar.
- Extracción de audio y salida solo vídeo.
- Negativa a convertir sin autorización.
- Rutas Unicode.
- Copia de subtítulos, incrustación de capítulos y miniatura.
- Verificación de integridad y ficha técnica.
- Comprobación rápida de pistas para la biblioteca.

### Descarga y cola

- Descarga directa completa y archivo ya existente.
- Reanudación con `Range` desde un `.part`.
- Cancelación que conserva el archivo parcial.
- Error HTTP controlado.
- Archivo de mayor tamaño.
- Cola con concurrencia limitada, cancelación en espera y en curso.
- Cierre que pausa trabajos activos.
- Finalización con metadatos y verificación.

### Persistencia y biblioteca

- Alta, actualización, consulta y eliminación de trabajos.
- Detección de duplicados por URL, selección y carpeta.
- Recuperación de trabajos interrumpidos y limpieza de historial.
- Caché de biblioteca invalidada por ruta, tamaño y fecha.
- Escaneo, carpeta inexistente y cancelación.

### Interfaz

- Carga del tema QSS, isotipo e iconos SVG.
- Construcción de la ventana principal, navegación por las seis páginas y validación de configuración.

## Comprobaciones adicionales

| Comprobación | Resultado |
| --- | --- |
| `compileall` de `src` y `tests` | Correcto |
| `--version` en modo fuente | `1.0.0` |
| `--self-test` en modo fuente | Correcto: PySide6/Qt, yt-dlp, FFmpeg, FFprobe, SQLite, interfaz y recursos |
| Renderizado de las seis páginas a 1440×900 | Correcto; capturas en `docs/capturas/` |
| Icono `.ico` multi-resolución | Generado con 10 resoluciones |
| Build de PyInstaller | Carpeta portable generada |
| Ejecución del EXE congelado | Correcto: `--self-test` con FFmpeg/FFprobe incluidos y código de salida 0 |
| Instalador de Inno Setup | Compilado correctamente con Inno Setup 6.7.3 |
| Instalación silenciosa | Correcta con la compilación final en una carpeta temporal; el EXE instalado superó `--self-test` |
| Desinstalación | No verificable en este equipo: Smart App Control bloqueó `unins000.exe` |

## Limitaciones de la verificación

- **Smart App Control / Device Guard** bloqueó inicialmente el ejecutable sin firma recién generado y también el desinstalador `unins000.exe` de Inno Setup. El EXE principal se ejecutó correctamente en intentos posteriores y la compilación final del instalador se instaló en una carpeta temporal; el EXE instalado superó `--self-test`. El desinstalador siguió bloqueado, por lo que la desinstalación se limpió manualmente. No se desactivaron políticas globales. Para despliegues reales, firma los binarios o usa un equipo sin esa política.
- No se ejecutaron descargas contra servicios públicos de terceros. Las pruebas de red usan un servidor HTTP local autorizado; una prueba remota autorizada queda pendiente y no es necesaria para validar el motor.
- La comprobación de actualizaciones consulta la API de GitHub solo si el usuario la activa; no se probó contra una versión futura.

## Reproducción

```powershell
.\setup.ps1
.venv\Scripts\python.exe -m pytest -q
$env:PYTHONPATH='src'
.venv\Scripts\python.exe -m deep_media_downloader.main --self-test
```
