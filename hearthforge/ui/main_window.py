"""Fenêtre principale de Fireside Arena."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QFrame,
    QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMessageBox, QPushButton, QSpinBox,
    QStackedWidget, QVBoxLayout, QWidget,
)

from hearthforge.core.catalog_duel import UnsupportedDeck
from hearthforge.core.database import Database
from hearthforge.ui.duel_session import DuelSession
from hearthforge.ui.views.board_view import BoardView
from hearthforge.ui.views.collection_board import CollectionBoard
from hearthforge.ui.views.deckbuilder_view import DeckbuilderView
from hearthforge.ui.views.lobby_view import LobbyView
from hearthforge.ui.views.sync_view import SyncView


class MainWindow(QMainWindow):
    def __init__(self, database: Database) -> None:
        super().__init__()
        self.db = database
        self.setWindowTitle("Fireside Arena · HearthForge")
        self.resize(1320, 850)
        self.setMinimumSize(980, 600)
        self._fullscreen_shortcut = QShortcut(QKeySequence(Qt.Key.Key_F11), self)
        self._fullscreen_shortcut.setContext(Qt.ShortcutContext.ApplicationShortcut)
        self._fullscreen_shortcut.activated.connect(self._toggle_fullscreen)
        stylesheet = Path(__file__).with_name("styles.qss").read_text(encoding="utf-8-sig")
        self.setStyleSheet(stylesheet)
        container = QWidget()
        layout = QHBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.setCentralWidget(container)

        self.pages = QStackedWidget()
        self.deckbuilder = DeckbuilderView(database)
        self.sync_view = SyncView(database)
        self.lobby = LobbyView(database)
        self.lobby.session_changed.connect(self._session_changed)
        self.lobby.solo_requested.connect(self._show_solo)
        self.session_page = BoardView(stylesheet)
        self.card_board = CollectionBoard(database)
        self.card_board.solo_requested.connect(lambda _unused: self.lobby.request_solo_selected())
        self.lobby.solo_available.connect(self.card_board.set_solo_available)
        self.peer_phase = "offline"
        self.session_page.leave.connect(self._leave_board)
        self.duel = DuelSession(database, self.lobby.node, self.session_page)
        self.sync_view.sync.finished.connect(self._refresh_collection)
        layout.addWidget(self._sidebar())
        layout.addWidget(self.pages, 1)
        self._show_page(0)

    def _toggle_fullscreen(self) -> None:
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def _sidebar(self) -> QFrame:
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(174)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(12, 20, 12, 18)
        brand = QLabel("TAVERNE\nARCANE")
        brand.setObjectName("brand")
        layout.addWidget(brand)
        layout.addSpacing(14)

        self.navigation = QButtonGroup(self)
        self.navigation.idClicked.connect(self._show_page)
        for label, page in (
            ("Accueil", self.lobby),
            ("Collection", self.deckbuilder),
            ("Plateau", self.session_page),
            ("Synchro", self.sync_view),
        ):
            index = self.pages.addWidget(page)
            button = QPushButton(label)
            button.setProperty("nav", True)
            button.setCheckable(True)
            self.navigation.addButton(button, index)
            layout.addWidget(button)
        self.pages.addWidget(self.card_board)
        self.navigation.button(2).setToolTip("Jouer un duel ou consulter les cartes du catalogue")

        layout.addStretch()
        network = self.network = QLabel("P2P · Hors ligne")
        network.setObjectName("hint")
        layout.addWidget(network)
        settings = QPushButton("Paramètres")
        settings.clicked.connect(self._settings)
        layout.addWidget(settings)
        return sidebar

    def _show_page(self, index: int) -> None:
        if self.pages.currentWidget() is self.deckbuilder and index != 1:
            self.deckbuilder.show_collection_overview()
        self.navigation.button(index).setChecked(True)
        if index == 2 and not self.duel.solo and self.peer_phase != "connected":
            self.pages.setCurrentWidget(self.card_board)
            self.card_board.reload_collection()
            return
        self.pages.setCurrentIndex(index)
        if index == 0:
            self.lobby.refresh()
        if index == 1:
            self.deckbuilder.reload_collection()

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
                self.card_board.show_solo_error(str(exc))
                return
            self.lobby.set_solo_active(True)
            self.network.setText("Solo · Contre l’IA")
        self._show_page(2)

    def _leave_board(self) -> None:
        if not self.duel.solo:
            self.lobby.leave()
            return
        self.duel.leave_solo()
        self.lobby.set_solo_active(False)
        self.network.setText("P2P · Hors ligne")
        self._show_page(0)

    def _session_changed(self, phase: str, detail: str) -> None:
        labels = {"offline": "Hors ligne", "listening": "En écoute", "connected": "Connecté"}
        self.network.setText(f"P2P · {labels[phase]}")
        self.peer_phase = phase
        self.duel.update_status(phase, detail)
        if phase == "connected":
            self._show_page(2)
        elif self.pages.currentWidget() is self.session_page:
            self._show_page(0)

    def _refresh_collection(self) -> None:
        if self.pages.currentWidget() is self.deckbuilder:
            self.deckbuilder.reload_collection()
        elif self.pages.currentWidget() is self.card_board:
            self.card_board.reload_collection()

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
