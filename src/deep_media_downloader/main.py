from __future__ import annotations

import argparse
import ctypes
import os
import sys
import traceback
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtNetwork import QLocalServer
from PySide6.QtWidgets import QApplication, QMessageBox

from deep_media_downloader import APP_DISPLAY_NAME, APP_ID, __version__
from deep_media_downloader.core.config import SettingsStore
from deep_media_downloader.core.database import Database
from deep_media_downloader.core.engine_update import EngineUpdater
from deep_media_downloader.core.logging_setup import configure_logging, get_logger
from deep_media_downloader.core.paths import AppPaths
from deep_media_downloader.ui import theme
from deep_media_downloader.ui.context import AppContext
from deep_media_downloader.ui.icons import app_icon
from deep_media_downloader.ui.main_window import MainWindow

logger = get_logger("app")


def _ensure_console() -> bool:
    """En modo ventana (PyInstaller) recupera la consola del proceso padre.

    Permite que --version, --self-test y --diagnostics impriman en PowerShell/cmd
    aunque el ejecutable use el subsistema GUI de Windows.
    """
    if sys.stdout is not None and sys.stderr is not None:
        return True
    if os.name != "nt":
        return False
    windll = getattr(ctypes, "windll", None)
    if windll is None:
        return False
    attached = False
    try:
        attached = bool(windll.kernel32.AttachConsole(-1))
    except Exception:
        attached = False
    if attached:
        encoding = "utf-8"
        try:
            codepage = int(windll.kernel32.GetConsoleOutputCP())
            if codepage:
                encoding = f"cp{codepage}"
        except Exception:
            pass
        try:
            sys.stdout = open("CONOUT$", "w", encoding=encoding, errors="replace", buffering=1)
            sys.stderr = open("CONOUT$", "w", encoding=encoding, errors="replace", buffering=1)
            return True
        except (OSError, LookupError):
            pass
    try:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
    except OSError:
        pass
    return False


def _set_app_id() -> None:
    if os.name != "nt":
        return
    windll = getattr(ctypes, "windll", None)
    if windll is None:
        return
    try:
        windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    except Exception:
        pass


def _instance_key(paths: AppPaths) -> str:
    import hashlib

    digest = hashlib.sha1(str(paths.data_dir).casefold().encode("utf-8")).hexdigest()[:12]
    return f"DeepMediaDownloader-{digest}"


def _forward_to_running_instance(key: str, urls: list[str]) -> bool:
    """Si ya hay una ventana abierta, le envía los enlaces y devuelve ``True``.

    Dos instancias sobre la misma base de datos ejecutarían los mismos
    trabajos de la cola a la vez; por eso solo se permite una.
    """
    from PySide6.QtNetwork import QLocalSocket

    socket = QLocalSocket()
    socket.connectToServer(key)
    if not socket.waitForConnected(400):
        return False
    payload = ("\n".join(urls) or "\u0000show").encode("utf-8")
    socket.write(payload)
    socket.flush()
    socket.waitForBytesWritten(1000)
    socket.disconnectFromServer()
    return True


def _listen_for_instances(key: str, window: MainWindow) -> QLocalServer | None:
    QLocalServer.removeServer(key)
    server = QLocalServer(window)
    if not server.listen(key):
        logger.warning("No se pudo iniciar el canal de instancia única: %s", server.errorString())
        return None

    def on_connection() -> None:
        connection = server.nextPendingConnection()
        if connection is None:
            return

        def read() -> None:
            data = bytes(connection.readAll().data()).decode("utf-8", errors="replace")
            text = "" if data == "\u0000show" else data
            window.receive_urls(text)

        connection.readyRead.connect(read)
        connection.disconnected.connect(connection.deleteLater)

    server.newConnection.connect(on_connection)
    return server


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="DeepMediaDownloader", description=APP_DISPLAY_NAME)
    parser.add_argument("--version", action="store_true", help="Muestra la versión y sale.")
    parser.add_argument("--self-test", action="store_true", help="Comprueba dependencias y sale.")
    parser.add_argument("--diagnostics", action="store_true", help="Imprime el diagnóstico y sale.")
    parser.add_argument("--data-dir", help="Sustituye la carpeta de datos (útil para pruebas).")
    parser.add_argument("urls", nargs="*", help="Enlaces para analizar o añadir al abrir la aplicación.")
    return parser.parse_args(argv)


def _print_diagnostics(context: AppContext) -> None:
    print(context.dependencies.diagnostics())
    print("\nÚltimos eventos del registro:")
    log_path = context.paths.logs_dir / "deep-media-downloader.log"
    if log_path.is_file():
        try:
            lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
            print("\n".join(lines[-40:]))
        except OSError as exc:
            print(f"No se pudo leer el registro: {exc}")
    else:
        print("(sin registro)")


def _self_test(context: AppContext) -> int:
    checks: list[tuple[str, bool, str]] = []
    try:
        from PySide6 import __version__ as pyside_version
        from PySide6.QtCore import qVersion

        checks.append(("PySide6", True, f"{pyside_version} / Qt {qVersion()}"))
    except Exception as exc:
        checks.append(("PySide6", False, str(exc)))
    try:
        import yt_dlp.version

        checks.append(("yt-dlp", True, str(yt_dlp.version.__version__)))
    except Exception as exc:
        checks.append(("yt-dlp", False, str(exc)))
    checks.append(("FFmpeg", bool(context.paths.ffmpeg), str(context.paths.ffmpeg or "no encontrado")))
    checks.append(("FFprobe", bool(context.paths.ffprobe), str(context.paths.ffprobe or "no encontrado")))
    try:
        import yt_dlp_ejs  # noqa: F401

        checks.append(("yt-dlp-ejs", True, "disponible"))
    except Exception as exc:
        checks.append(("yt-dlp-ejs", False, str(exc)))
    # Deno es muy recomendable (YouTube) pero no imprescindible para otros sitios.
    deno_detail = str(context.paths.deno) if context.paths.deno else "no encontrado (YouTube puede fallar)"
    lines_extra = [f"[{'OK' if context.paths.deno else 'AVISO'}] Deno: {deno_detail}"]
    try:
        database = context.database.counts()
        checks.append(("SQLite", True, f"{sum(database.values())} trabajos"))
    except Exception as exc:
        checks.append(("SQLite", False, str(exc)))
    try:
        from deep_media_downloader.ui.main_window import MainWindow as _Window

        checks.append(("Interfaz Qt", True, "importable"))
    except Exception as exc:
        checks.append(("Interfaz Qt", False, str(exc)))
    try:
        from deep_media_downloader.ui import icons

        icon = icons.app_icon()
        checks.append(("Recursos e iconos", not icon.isNull(), "isotipo cargado"))
    except Exception as exc:
        checks.append(("Recursos e iconos", False, str(exc)))
    lines = [
        f"{APP_DISPLAY_NAME} {__version__} - autocomprobación",
        f"Python {sys.version.split()[0]} | {sys.platform}",
        f"Datos: {context.paths.data_dir}",
    ]
    ok = True
    for name, passed, detail in checks:
        ok = ok and passed
        lines.append(f"[{'OK' if passed else 'FALLO'}] {name}: {detail}")
    lines.extend(lines_extra)
    lines.append("Resultado: " + ("correcto" if ok else "con errores"))
    report = "\n".join(lines)
    print(report)
    try:
        (context.paths.data_dir / "self-test.txt").write_text(report + "\n", encoding="utf-8-sig")
    except OSError:
        pass
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    _ensure_console()
    args = _parse_args(list(sys.argv[1:] if argv is None else argv))
    if args.data_dir:
        os.environ["DMD_DATA_DIR"] = args.data_dir
    _set_app_id()
    paths = AppPaths.create()
    configure_logging(paths.logs_dir)
    logger.info("Inicio de %s %s", APP_DISPLAY_NAME, __version__)
    # Debe ejecutarse antes del primer «import yt_dlp».
    engine_updater = EngineUpdater(paths.runtime_dir)
    try:
        engine_updater.activate()
    except Exception:
        logger.exception("No se pudo activar el motor actualizado; se usa el empaquetado")
    app = QApplication([sys.argv[0]])
    app.setApplicationName(APP_DISPLAY_NAME)
    app.setApplicationDisplayName(APP_DISPLAY_NAME)
    app.setApplicationVersion(__version__)
    app.setOrganizationName("Deep Media")
    app.setWindowIcon(app_icon())
    theme.apply_theme(app)

    key = _instance_key(paths)
    gui_mode = not (args.version or args.self_test or args.diagnostics)
    if gui_mode and _forward_to_running_instance(key, list(args.urls)):
        # Debe comprobarse antes de recover_interrupted(): si no, la segunda
        # instancia pausaría las descargas activas de la primera.
        logger.info("Ya había una instancia abierta; se le enviaron los enlaces.")
        return 0

    settings_store = SettingsStore(paths)
    database = Database(paths.database_file)
    if gui_mode:
        database.recover_interrupted()
    context = AppContext(paths, settings_store, database, engine_updater=engine_updater)

    if args.version:
        print(__version__)
        return 0
    if args.self_test:
        return _self_test(context)
    if args.diagnostics:
        _print_diagnostics(context)
        return 0

    try:
        window = MainWindow(context)
        window.show()
        theme.set_dark_title_bar(window)
        window._instance_server = _listen_for_instances(key, window)
        if args.urls:
            QTimer.singleShot(400, lambda: window.receive_urls("\n".join(args.urls)))
        return app.exec()
    except Exception as exc:
        logger.exception("Error fatal al iniciar la aplicación")
        QMessageBox.critical(
            None,
            APP_DISPLAY_NAME,
            "No se pudo iniciar la aplicación.\n\n"
            f"{exc.__class__.__name__}: {exc}\n\n"
            f"Registro: {paths.logs_dir}",
        )
        traceback.print_exc()
        return 1
    finally:
        try:
            context.shutdown()
        except Exception:
            logger.exception("Error durante el cierre")


if __name__ == "__main__":
    raise SystemExit(main())
