# Seguridad

## Versiones soportadas

| Versión | Soporte |
| --- | --- |
| 1.0.x | Sí |

## Reporte de vulnerabilidades

Si encuentras un problema de seguridad, no publiques detalles explotables en un issue público. Envía un informe privado al mantenedor del repositorio con:

- Versión afectada y sistema operativo.
- Pasos de reproducción.
- Impacto esperado.
- Evidencia mínima (sin datos personales ni contenido de terceros).
- Propuesta de mitigación, si la tienes.

Se acusará recibo y se coordinará la divulgación responsable.

## Modelo de amenazas

Deep Media Downloader es una aplicación local. Sus principales superficies son:

1. **URLs introducidas por el usuario** — validación de esquema, host, puerto, credenciales y longitud.
2. **Contenido remoto** — yt-dlp, HTTP/HTTPS, HLS/DASH y FFprobe/FFmpeg.
3. **Archivos descargados** — nombres, rutas, tamaño, integridad y staging.
4. **Base de datos y configuración** — SQLite y JSON locales.
5. **Dependencias y binarios** — yt-dlp, PySide6, requests, FFmpeg/FFprobe y PyInstaller.
6. **Registros** — posible filtración de URLs o rutas.

### Fuera de alcance

- DRM, cifrado de contenido, bypass de cuentas o credenciales.
- Contenido privado, de pago o que requiera autenticación.
- Modificación de políticas globales de Windows, firewalls o antivirus.
- Garantizar la legalidad del contenido descargado por el usuario.

## Controles implementados

### Validación de URLs

- Solo `http://` y `https://`.
- Se rechazan esquemas locales (`file:`, `ftp:`, `javascript:`, `data:`), URLs relativas y hosts vacíos.
- Se rechazan credenciales embebidas (`https://user:pass@host/...`).
- Se rechazan puertos fuera de rango y caracteres de control.
- Límite de longitud.
- `is_private_host` permite bloquear hosts locales en contextos no confiables; las pruebas locales usan `allow_private=True`.

### Contenido y DRM

- `select_tracks` rechaza `MediaInfo.has_drm` y formatos con DRM.
- No se implementan cookies, tokens, cuentas ni elusión de protecciones.
- Las listas de reproducción se rechazan para evitar descargas masivas accidentales.

### Archivos y rutas

- Nombres seguros para Windows: caracteres prohibidos, nombres reservados, puntos finales y longitud.
- `unique_path` evita sobrescrituras.
- `ensure_within_directory` impide salir de la carpeta de destino.
- Staging aislado por `job_id`; se elimina al completar.
- Verificación de tamaño, pistas, duración y resolución con FFprobe.

### Red

- Timeouts en análisis, descarga y FFprobe.
- Reintentos limitados y cancelación por evento.
- Redirecciones solo HTTP/HTTPS.
- User-Agent identificable y sin cookies.
- No hay telemetría ni endpoints propios.

### Datos locales

- Configuración y base de datos en `%LOCALAPPDATA%\DeepMediaDownloader`.
- Logs rotativos con redacción de URLs (`redact_url`).
- No se almacenan credenciales, cookies ni tokens.
- El modo portable usa `.\data` junto al ejecutable.

### Dependencias

- Versiones fijadas en `requirements.txt` y `requirements-dev.txt`.
- `pip` instala desde PyPI; revisa el origen y usa un índice de confianza en entornos corporativos.
- FFmpeg/FFprobe se toman de `PATH` o de `tools\ffmpeg\bin`.
- Verifica la procedencia de los binarios de FFmpeg antes de distribuirlos.

## Recomendaciones para despliegues corporativos

- Firma `DeepMediaDownloader.exe` con un certificado de código de la organización.
- Distribuye el instalador firmado y valida su hash.
- Mantén Smart App Control/Device Guard con las políticas de la organización; no las desactives globalmente.
- Usa un proxy o filtrado de red si necesitas restringir dominios.
- Revisa las licencias de FFmpeg y de las dependencias antes de redistribuir.
- Ejecuta la aplicación con una cuenta de usuario estándar; no requiere administrador.

## Limitaciones de seguridad conocidas

- El ejecutable de PyInstaller no está firmado. En equipos con Smart App Control o Device Guard puede ser bloqueado; la solución es firmarlo o ejecutar desde fuente.
- FFmpeg es un binario de terceros con una superficie de análisis amplia. Manténlo actualizado.
- yt-dlp evoluciona con los sitios; una URL puede dejar de funcionar sin que sea una vulnerabilidad de la aplicación.
- La aplicación no valida la legalidad del contenido; el usuario es responsable de tener derechos sobre lo que descarga.
- Los logs pueden contener títulos o rutas locales; no los compartas sin revisarlos.

## Licencias y cumplimiento

Consulta [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). La compilación de FFmpeg incluida en la distribución portable es un build GPL; si redistribuyes el binario, cumple con la GPL y ofrece el código fuente correspondiente.
