"""Fenêtre principale de Fireside Arena."""

from pathlib import Path

from PySide6.QtCore import Qt, QRect
from PySide6.QtGui import QColor, QIcon, QKeySequence, QPainter, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QFrame,
    QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QLineEdit, QMainWindow,
    QMessageBox, QPushButton, QSpinBox,
    QStackedWidget, QVBoxLayout, QWidget,
)

from hearthforge.core.catalog_duel import UnsupportedDeck
from hearthforge.core.database import Database
from hearthforge.ui.duel_session import DuelSession
from hearthforge.ui.views.board_view import BoardView
from hearthforge.ui.views.deckbuilder_view import DeckbuilderView
from hearthforge.ui.views.lobby_view import LobbyView
from hearthforge.ui.views.sync_view import SyncView

PAGE_HOME = 0
PAGE_PLAY = 1
PAGE_COLLECTION = 2
PAGE_DUEL = 3
PAGE_SYNC = 4


class HomeHub(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.background = QPixmap(str(Path(__file__).with_name("assets") / "tavern-home.jpg"))

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self.background.isNull():
            return
        width, height = self.width(), self.height()
        if width <= 0 or height <= 0:
            return

        # Crop the source image to the widget's aspect ratio before drawing.
        # Using the scaled dimensions as source coordinates crops the wrong
        # region when the window is wider or taller than the original image.
        image_width, image_height = self.background.width(), self.background.height()
        target_ratio = width / height
        image_ratio = image_width / image_height
        if image_ratio > target_ratio:
            source_width = round(image_height * target_ratio)
            source = QRect((image_width - source_width) // 2, 0, source_width, image_height)
        else:
            source_height = round(image_width / target_ratio)
            source = QRect(0, (image_height - source_height) // 2, image_width, source_height)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawPixmap(QRect(0, 0, width, height), self.background, source)


class MainWindow(QMainWindow):
    def __init__(self, database: Database) -> None:
        super().__init__()
        self.db = database
        self.setWindowTitle("Fireside Arena")
        self.resize(1320, 850)
        self.setMinimumSize(980, 600)
        self._fullscreen_shortcut = QShortcut(QKeySequence(Qt.Key.Key_F11), self)
        self._fullscreen_shortcut.setContext(Qt.ShortcutContext.ApplicationShortcut)
        self._fullscreen_shortcut.activated.connect(self._toggle_fullscreen)
        stylesheet = Path(__file__).with_name("styles.qss").read_text(encoding="utf-8-sig")
        self.setStyleSheet(stylesheet)
        self.pages = QStackedWidget()
        self.setCentralWidget(self.pages)
        self.deckbuilder = DeckbuilderView(database)
        self.sync_view = SyncView(database)
        self.lobby = LobbyView(database)
        self.lobby.session_changed.connect(self._session_changed)
        self.lobby.solo_requested.connect(self._show_solo)
        self.session_page = BoardView(stylesheet)
        self.peer_phase = "offline"
        self.session_page.leave.connect(self._leave_board)
        self.session_page.rematch_requested.connect(self._request_rematch)
        self.session_page.restart.connect(lambda: self._finish_duel_to(PAGE_PLAY))
        self.session_page.return_home.connect(lambda: self._finish_duel_to(PAGE_HOME))
        self.duel = DuelSession(database, self.lobby.node, self.session_page)
        self.sync_view.sync.finished.connect(self._refresh_collection)
        self.network = QLabel("P2P · Hors ligne")
        self.network.setObjectName("homeNetwork")
        self.current_page = PAGE_HOME
        self.page_shells = {
            PAGE_HOME: self._home_page(),
            PAGE_PLAY: self._page_shell("Jouer", self.lobby),
            PAGE_COLLECTION: self._page_shell("Collection", self.deckbuilder),
            PAGE_DUEL: self._page_shell("Duel", self.session_page, self._leave_board),
            PAGE_SYNC: self._page_shell("Synchronisation", self.sync_view),
        }
        for page in self.page_shells.values():
            self.pages.addWidget(page)
        self._show_page(PAGE_HOME)

    def _toggle_fullscreen(self) -> None:
        if self.isFullScreen():
            self.showMaximized()
        else:
            self.showFullScreen()

    def _home_page(self) -> QWidget:
        home = HomeHub()
        home.setObjectName("homeHub")
        layout = QVBoxLayout(home)
        layout.setContentsMargins(28, 24, 28, 22)
        layout.addStretch(1)

        menu = QFrame()
        menu.setObjectName("homeMenu")
        menu.setMaximumWidth(760)
        menu_layout = QVBoxLayout(menu)
        menu_layout.setContentsMargins(34, 24, 34, 24)
        menu_layout.setSpacing(12)
        menu_layout.setAlignment(Qt.AlignmentFlag.AlignHCenter)

        branding = QHBoxLayout()
        branding.setSpacing(14)
        logo = QLabel()
        logo.setObjectName("homeLogo")
        logo.setAccessibleName("Logo Fireside Arena")
        logo.setFixedSize(70, 70)
        logo.setPixmap(QIcon(str(Path(__file__).with_name("assets") / "fireside-arena.ico"))
                       .pixmap(70, 70))
        branding.addWidget(logo)
        title = QLabel("Fireside Arena")
        title.setObjectName("homeTitle")
        glow = QGraphicsDropShadowEffect(title)
        glow.setBlurRadius(14)
        glow.setOffset(0, 2)
        glow.setColor(QColor("#c37a20"))
        title.setGraphicsEffect(glow)
        branding.addWidget(title)
        branding.setAlignment(Qt.AlignmentFlag.AlignCenter)
        menu_layout.addLayout(branding)

        subtitle = QLabel("Entre dans l’auberge et choisis ta prochaine aventure")
        subtitle.setObjectName("homeSubtitle")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle_shadow = QGraphicsDropShadowEffect(subtitle)
        subtitle_shadow.setBlurRadius(10)
        subtitle_shadow.setOffset(0, 1)
        subtitle_shadow.setColor(QColor("#120a06"))
        subtitle.setGraphicsEffect(subtitle_shadow)
        menu_layout.addWidget(subtitle)
        menu_layout.addSpacing(8)

        actions = (
            ("Jouer", "Solo contre l’IA · héberger · rejoindre", PAGE_PLAY),
            ("Collection", "Construire tes decks et parcourir tes cartes", PAGE_COLLECTION),
            ("Synchronisation", "Mettre à jour le catalogue de cartes", PAGE_SYNC),
        )
        for label, detail, page in actions:
            button = QPushButton()
            button.setObjectName("homeAction")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setAccessibleName(label)
            button.clicked.connect(lambda _checked=False, target=page: self._show_page(target))
            action_layout = QVBoxLayout(button)
            action_layout.setContentsMargins(14, 6, 14, 6)
            action_layout.setSpacing(1)
            action_title = QLabel(label)
            action_title.setObjectName("homeActionTitle")
            action_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
            action_detail = QLabel(detail)
            action_detail.setObjectName("homeActionDetail")
            action_detail.setAlignment(Qt.AlignmentFlag.AlignCenter)
            action_layout.addWidget(action_title)
            action_layout.addWidget(action_detail)
            menu_layout.addWidget(button)

        layout.addWidget(menu, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addStretch(1)
        footer = QHBoxLayout()
        self.network.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        footer.addWidget(self.network, 1)
        settings = QPushButton("Paramètres")
        settings.setObjectName("homeSettings")
        settings.clicked.connect(self._settings)
        footer.addWidget(settings)
        layout.addLayout(footer)
        return home

    def _page_shell(self, title: str, content: QWidget, back_handler=None) -> QWidget:
        shell = QWidget()
        shell.setObjectName("viewShell")
        layout = QVBoxLayout(shell)
        if content is self.session_page:
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(0)
            layout.addWidget(content, 1)
            return shell
        layout.setContentsMargins(18, 12, 18, 16)
        layout.setSpacing(10)
        header = QFrame()
        header.setObjectName("viewHeader")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(10, 4, 14, 4)
        back = QPushButton("‹ Accueil")
        back.setObjectName("viewBack")
        back.clicked.connect(back_handler or self._return_home)
        header_layout.addWidget(back)
        heading = QLabel(title)
        heading.setObjectName("viewTitle")
        heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
        header_layout.addWidget(heading, 1)
        header_layout.addSpacing(back.sizeHint().width())
        layout.addWidget(header)
        layout.addWidget(content, 1)
        return shell

    def _show_page(self, index: int) -> None:
        if self.current_page == PAGE_COLLECTION and index != PAGE_COLLECTION:
            if not self.deckbuilder.confirm_discard():
                return
            self.deckbuilder.show_collection_overview()
        self.current_page = index
        self.pages.setCurrentWidget(self.page_shells[index])
        if index == PAGE_PLAY:
            self.lobby.refresh()
        if index == PAGE_COLLECTION:
            self.deckbuilder.reload_collection()

    def _return_home(self) -> None:
        self._show_page(PAGE_HOME)

    def _show_solo(self, deck: int | str | None) -> None:
        if not self.duel.solo:
            if not isinstance(deck, int):
                return
            try:
                self.duel.start_solo(deck)
            except UnsupportedDeck as exc:
                dialog = QMessageBox(self)
                dialog.setWindowTitle("Effets à intégrer")
                dialog.setText(str(exc))
                dialog.setInformativeText(f"{len(exc.names)} cartes distinctes bloquent ce deck. "
                                          "Retire-les ou attends que leurs effets soient pris en charge par le moteur.")
                dialog.setDetailedText("\n".join(exc.names))
                dialog.addButton("Fermer", QMessageBox.ButtonRole.RejectRole)
                dialog.finished.connect(dialog.deleteLater)
                dialog.open()
                return
            except ValueError as exc:
                self.lobby.status.setText(str(exc))
                return
            self.lobby.set_solo_active(True)
            self.network.setText("Solo · Contre l’IA")
        self._show_page(PAGE_DUEL)

    def _leave_board(self) -> None:
        if not self.duel.solo:
            self.lobby.leave()
            return
        self.duel.leave_solo()
        self.lobby.set_solo_active(False)
        self.network.setText("P2P · Hors ligne")
        self._show_page(PAGE_PLAY)

    def _request_rematch(self) -> None:
        if self.duel.solo:
            self.duel.propose_rematch()
            return
        confirmation = QMessageBox.question(
            self, "Proposer une revanche",
            "Envoyer une proposition de revanche à l’adversaire ?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if confirmation == QMessageBox.StandardButton.Yes:
            self.duel.propose_rematch()

    def _finish_duel_to(self, page: int) -> None:
        if self.duel.solo:
            self.duel.leave_solo()
            self.lobby.set_solo_active(False)
            self.network.setText("P2P · Hors ligne")
        else:
            self.lobby.leave()
        self._show_page(page)

    def _session_changed(self, phase: str, detail: str) -> None:
        labels = {"offline": "Hors ligne", "listening": "En écoute", "connected": "Connecté"}
        self.network.setText(f"P2P · {labels[phase]}")
        self.peer_phase = phase
        self.duel.update_status(phase, detail)
        if phase == "connected":
            self._show_page(PAGE_DUEL)
        elif self.current_page == PAGE_DUEL:
            self._show_page(PAGE_PLAY)

    def _refresh_collection(self) -> None:
        if self.current_page == PAGE_COLLECTION:
            self.deckbuilder.reload_collection()
    def _settings(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("Paramètres")
        layout = QFormLayout(dialog)
        nickname = QLineEdit(self.db.get_setting("nickname", ""))
        nickname.setMaxLength(40)
        port = QSpinBox()
        port.setRange(1, 65535)
        try:
            port.setValue(int(self.db.get_setting("listen_port", "55432")))
        except ValueError:
            port.setValue(55432)
        auto = QCheckBox()
        auto.setChecked(self.sync_view.auto.isChecked())
        layout.addRow("Pseudo", nickname)
        layout.addRow("Port d’écoute", port)
        layout.addRow("Auto-sync au démarrage", auto)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("Enregistrer")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Annuler")
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addRow(buttons)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.db.set_setting("nickname", nickname.text().strip())
            self.db.set_setting("listen_port", str(port.value()))
            self.sync_view.auto.setChecked(auto.isChecked())
            self.lobby.refresh()

    def closeEvent(self, event) -> None:
        if self.deckbuilder.confirm_discard():
            super().closeEvent(event)
        else:
            event.ignore()
