# Licencias de terceros

Deep Media Downloader 1.2.0 utiliza los siguientes componentes de terceros. Los textos completos de las licencias disponibles se incluyen en la carpeta [`licenses/`](licenses/).

| Componente | Versión | Licencia | Uso |
| --- | --- | --- | --- |
| Python | 3.12.10 | Python Software Foundation License 2.0 | Intérprete |
| PySide6 / shiboken6 | 6.12.1 | LGPL-3.0 (o GPL-3.0 / comercial) | Interfaz Qt |
| Qt 6 | 6.12.1 | LGPL-3.0 (o GPL-3.0 / comercial) | Bibliotecas de interfaz |
| yt-dlp | 2026.12.6 | Unlicense | Extracción y descarga |
| yt-dlp-ejs | 0.9.0 | Unlicense (incluye componentes MIT e ISC) | Retos JavaScript de YouTube |
| Deno | 2.9.8 | MIT | Motor JavaScript para yt-dlp-ejs |
| pycryptodomex | 3.24.2 | BSD-2-Clause / dominio público | HLS cifrado con AES-128 (no DRM) |
| Brotli | 1.2.1 | MIT | Descompresión HTTP |
| websockets | 17.4 | BSD-3-Clause | Extractores con WebSocket |
| idna | 3.20 | BSD-3-Clause | Dominios internacionales |
| curl_cffi | 0.17.0 (incluye curl-impersonate y BoringSSL) | MIT (curl: licencia curl; BoringSSL: ISC/OpenSSL) | Modo navegador para sitios con protección anti-bots |
| cffi / pycparser | 2.1.1 / 3.12 | MIT / BSD-3-Clause | Dependencias de curl_cffi |
| requests | 2.34.2 | Apache-2.0 | HTTP |
| urllib3 | 2.8.0 | MIT | HTTP |
| certifi | 2026.11.20 | MPL-2.0 | Certificados CA |
| charset-normalizer | 3.5.3 | MIT | Codificaciones |
| FFmpeg / FFprobe | 9.0.1 (build Gyan) | GPL-3.0 | Procesamiento multimedia |
| SQLite | 3.49.1 | Dominio público | Persistencia |
| PyInstaller | 6.22.3 | GPL-2.0-or-later con excepción del bootloader | Empaquetado |
| pytest | 9.2.0 | MIT | Pruebas (solo desarrollo) |
| pytest-qt | 4.5.0 | MIT | Pruebas de interfaz (solo desarrollo) |
| Inno Setup | 6.7.3 | Licencia de Inno Setup | Instalador (solo compilación) |

## Notas

### PySide6 y Qt

PySide6 y las bibliotecas Qt se distribuyen dinámicamente bajo **LGPL-3.0**. El texto de la licencia está en `licenses/LGPL-3.0.txt`. No se modifica ni se enlaza estáticamente Qt. Para cumplir con la LGPL, se permite reemplazar las bibliotecas Qt incluidas por versiones compatibles. El código fuente de Qt está disponible en <https://code.qt.io/>.

### FFmpeg

La edición portable incluye un build **GPL-3.0** de FFmpeg/FFprobe para Windows x64 (build "full" de Gyan). El texto de la GPL está en `licenses/GPL-3.0.txt` y la licencia incluida por el build en `licenses/FFmpeg-LICENSE.txt`.

Si redistribuyes esta aplicación con FFmpeg, debes cumplir la GPL-3.0: conservar los avisos, incluir la licencia y ofrecer el código fuente correspondiente. Fuentes:

- FFmpeg 9.0.1: <https://ffmpeg.org/releases/ffmpeg-9.0.1.tar.xz>
- Builds de Gyan: <https://www.gyan.dev/ffmpeg/builds/>
- Configuración de compilación: <https://github.com/GyanD/codexffmpeg>

Deep Media Downloader no es un producto oficial de FFmpeg ni de sus autores.

### yt-dlp

yt-dlp se distribuye bajo **Unlicense**. El texto está en `licenses/yt-dlp-LICENSE.txt`. yt-dlp es un proyecto independiente; esta aplicación no está afiliada a él ni a las plataformas que soporta.

### Deno y yt-dlp-ejs

Desde finales de 2025, yt-dlp necesita un motor JavaScript externo y el paquete yt-dlp-ejs para descargar correctamente de YouTube. La aplicación incluye `deno.exe` (licencia MIT, `licenses/Deno-LICENSE.txt`) en `tools\deno` y yt-dlp-ejs (`licenses/yt-dlp-ejs-LICENSE.txt`).

### Actualizaciones del motor

«Actualizar motor» descarga las ruedas oficiales de yt-dlp y yt-dlp-ejs desde PyPI, verifica su SHA-256 publicado y las guarda en `%LOCALAPPDATA%\DeepMediaDownloader\runtime\engine`. Siguen bajo sus licencias originales (Unlicense).

### PyInstaller

El bootloader de PyInstaller se distribuye bajo GPL-2.0-or-later con una excepción que permite distribuir programas empaquetados con cualquier licencia. El texto está en `licenses/PyInstaller-COPYING.txt`.

### Inno Setup

Inno Setup se usa únicamente para compilar el instalador. Su licencia permite el uso gratuito, incluida la distribución comercial de instaladores generados, con las condiciones indicadas en `licenses/InnoSetup-LICENSE.txt`.

### Componentes de desarrollo

pytest, pytest-qt y sus dependencias no forman parte de la distribución portable ni del instalador; se usan solo para la suite de pruebas.

## Marcas

Windows es una marca registrada de Microsoft Corporation. Los demás nombres y marcas pertenecen a sus respectivos propietarios. Deep Media Downloader no está afiliado a Microsoft, Qt Company, FFmpeg, yt-dlp ni a las plataformas de contenido compatibles.
