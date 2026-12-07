"""Point d'entrée de l'application PySide6."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication
from qasync import QEventLoop

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hearthforge.core.database import Database
from hearthforge.ui.main_window import MainWindow


async def run_app(app: QApplication) -> None:
    closed = asyncio.Event()
    app.setQuitOnLastWindowClosed(False)
    app.lastWindowClosed.connect(closed.set)
    database = Database()
    try:
        window = MainWindow(database)
        window.setWindowIcon(app.windowIcon())
        window.showFullScreen()
        window.sync_view.start_automatically()
        try:
            await closed.wait()
        finally:
            await asyncio.gather(window.sync_view.sync.stop(), window.lobby.shutdown(), window.duel.close())
    finally:
        database.close()


def main() -> None:
    if sys.platform == "win32":
        from ctypes import windll

        windll.shell32.SetCurrentProcessExplicitAppUserModelID("TaverneArcane.HearthForge")
    app = QApplication(sys.argv)
    app.setApplicationName("HearthForge")
    app.setWindowIcon(QIcon(str(Path(__file__).with_name("ui") / "assets" / "hearthforge.ico")))
    with QEventLoop(app) as loop:
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(run_app(app))
        finally:
            asyncio.set_event_loop(None)


if __name__ == "__main__":
    main()
