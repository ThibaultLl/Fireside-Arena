"""Fenêtre principale et navigation de la Taverne Arcane."""

from pathlib import Path

from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QFrame,
    QHBoxLayout, QLabel, QLineEdit, QMainWindow, QPushButton, QSpinBox,
    QStackedWidget, QVBoxLayout, QWidget,
)

from hearthforge.core.database import Database
from hearthforge.ui.duel_session import DuelSession
from hearthforge.ui.views.board_view import BoardView
from hearthforge.ui.views.deckbuilder_view import DeckbuilderView
from hearthforge.ui.views.lobby_view import LobbyView
from hearthforge.ui.views.sync_view import SyncView


class MainWindow(QMainWindow):
    def __init__(self, database: Database) -> None:
        super().__init__()
        self.db = database
        self.setWindowTitle("Taverne Arcane · HearthForge")
        self.resize(1320, 850)
        self.setMinimumSize(980, 600)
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
        self.session_page = BoardView(stylesheet)
        self.session_page.leave.connect(self.lobby.leave)
        self.duel = DuelSession(database, self.lobby.node, self.session_page)
        self.sync_view.sync.finished.connect(self._refresh_collection)
        layout.addWidget(self._sidebar())
        layout.addWidget(self.pages, 1)
        self._show_page(0)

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
            ("Constructeur", self.deckbuilder),
            ("Plateau", self.session_page),
            ("Synchro", self.sync_view),
        ):
            index = self.pages.addWidget(page)
            button = QPushButton(label)
            button.setProperty("nav", True)
            button.setCheckable(True)
            self.navigation.addButton(button, index)
            layout.addWidget(button)
        self.navigation.button(2).setEnabled(False)
        self.navigation.button(2).setToolTip("Disponible pendant une partie")

        layout.addStretch()
        network = self.network = QLabel("P2P · Hors ligne")
        network.setObjectName("hint")
        layout.addWidget(network)
        settings = QPushButton("Paramètres")
        settings.clicked.connect(self._settings)
        layout.addWidget(settings)
        return sidebar

    def _show_page(self, index: int) -> None:
        self.navigation.button(index).setChecked(True)
        self.pages.setCurrentIndex(index)
        if index == 0:
            self.lobby.refresh()
        if index == 1:
            self.deckbuilder.reload_collection()

    def _session_changed(self, phase: str, detail: str) -> None:
        labels = {"offline": "Hors ligne", "listening": "En écoute", "connected": "Connecté"}
        self.network.setText(f"P2P · {labels[phase]}")
        self.navigation.button(2).setEnabled(phase == "connected")
        self.duel.update_status(phase, detail)
        if phase == "connected":
            self._show_page(2)
        elif self.pages.currentIndex() == 2:
            self._show_page(0)

    def _refresh_collection(self) -> None:
        if self.pages.currentWidget() is self.deckbuilder:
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
