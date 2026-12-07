"""Tableau de bord du catalogue et du cache local."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QMessageBox,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from hearthforge.core.api_sync import CardSync
from hearthforge.core.database import Database

_STYLE = """
QScrollArea, QWidget#dashboard { background: #0f172a; }
QScrollArea { border: none; }
QLabel, QCheckBox { color: #e2e8f0; }
QLabel#title { font: bold 26px Georgia; }
QLabel#sectionTitle { font: bold 19px Georgia; }
QLabel#muted { color: #a7b5ca; }
QLabel#metric { font: bold 18px Georgia; color: #fbbf24; }
QLabel#phase { color: #7dd3fc; }
QFrame#panel { background: #1e293b; border: 1px solid #334155; border-radius: 12px; }
QPlainTextEdit {
    background: #090f1d; color: #cbd5e1; border: 1px solid #334155;
    border-radius: 8px; padding: 8px; font: 12px Consolas;
}
QPushButton { background: #f59e0b; color: #15100a; border-radius: 7px; padding: 9px 14px; }
QPushButton:hover { background: #fbbf24; }
QPushButton:disabled { background: #475569; color: #e2e8f0; }
QProgressBar { background: #0f172a; border: none; border-radius: 4px; max-height: 8px; }
QProgressBar::chunk { background: #0ea5e9; border-radius: 4px; }
"""


def _label(text: str, role: str = "") -> QLabel:
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setObjectName(role)
    return label


def _panel() -> tuple[QFrame, QVBoxLayout]:
    panel = QFrame()
    panel.setObjectName("panel")
    layout = QVBoxLayout(panel)
    layout.setContentsMargins(18, 14, 18, 14)
    layout.setSpacing(9)
    return panel, layout


class SyncView(QScrollArea):
    def __init__(self, database: Database) -> None:
        super().__init__()
        self.db = database
        self.sync = CardSync(database)
        self.setWidgetResizable(True)
        self.setStyleSheet(_STYLE)

        dashboard = QWidget()
        dashboard.setObjectName("dashboard")
        self.setWidget(dashboard)
        layout = QVBoxLayout(dashboard)
        layout.setContentsMargins(30, 26, 30, 26)
        layout.setSpacing(18)
        title = _label("Synchronisation de la base de cartes", "title")
        title.setWordWrap(True)
        layout.addWidget(title)
        subtitle = _label("Catalogue français et cache local des rendus de cartes.", "muted")
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)

        metrics = self.metric_grid = QGridLayout()
        metrics.setSpacing(12)
        self.metrics = []
        self.metric_panels = []
        self.metric_columns = 0
        for title in (
            "Cartes en cache", "Stockage local", "Version du patch", "Catalogue mis à jour"
        ):
            panel, content = _panel()
            content.addWidget(_label(title, "muted"))
            value = _label("—", "metric")
            value.setWordWrap(True)
            content.addWidget(value)
            self.metrics.append(value)
            self.metric_panels.append(panel)
        layout.addLayout(metrics)
        self._arrange_metrics(2)

        controls, content = _panel()
        header = QGridLayout()
        header.setColumnStretch(0, 1)
        heading = QVBoxLayout()
        heading.addWidget(_label("Polling API", "sectionTitle"))
        heading.addWidget(_label("HearthstoneJSON · frFR", "muted"))
        header.addLayout(heading, 0, 0, 1, 2)
        self.auto = QCheckBox("Auto-sync au démarrage")
        self.auto.setChecked(database.get_setting("auto_sync", "0") == "1")
        self.auto.toggled.connect(self._set_auto_sync)
        header.addWidget(self.auto, 1, 0)
        self.start_button = QPushButton("Lancer la synchronisation")
        self.start_button.clicked.connect(self.start)
        header.addWidget(self.start_button, 1, 1)
        self.clean_button = QPushButton("Nettoyer les données importées")
        self.clean_button.setToolTip(
            "Efface le catalogue et les images synchronisées. Vos decks, réglages et parties restent conservés."
        )
        self.clean_button.clicked.connect(self.clean_imported_data)
        header.addWidget(self.clean_button, 2, 1)
        content.addLayout(header)

        self.phase = _label("Inactif", "phase")
        self.detail = _label("En attente", "muted")
        self.detail.setWordWrap(True)
        content.addWidget(self.phase)
        content.addWidget(self.detail)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setValue(0)
        content.addWidget(self.bar)
        stages = QHBoxLayout()
        self.json_count = _label("cards.json · 0/1")
        self.render_count = _label("Rendus 512x · 0/0")
        stages.addWidget(self.json_count, 1)
        stages.addWidget(self.render_count, 1)
        content.addLayout(stages)
        layout.addWidget(controls)

        console, console_layout = _panel()
        console_layout.addWidget(_label("sync.log", "muted"))
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(400)
        self.log.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.log.setMinimumHeight(190)
        console_layout.addWidget(self.log)
        layout.addWidget(console, 1)

        self.sync.log_line.connect(self.log.appendPlainText)
        self.sync.progress.connect(self._progress)
        self.sync.counts.connect(self._counts)
        self.sync.stats.connect(self._stats)
        self.sync.finished.connect(self._finished)
        self.sync.failed.connect(self._failed)
        self.sync.emit_stats()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._arrange_metrics(4 if self.viewport().width() >= 880 else 2)

    def _arrange_metrics(self, columns: int) -> None:
        if columns == self.metric_columns:
            return
        self.metric_columns = columns
        for index, panel in enumerate(self.metric_panels):
            self.metric_grid.removeWidget(panel)
            self.metric_grid.addWidget(panel, index // columns, index % columns)
            self.metric_grid.setColumnStretch(index, int(index < columns))

    def start_automatically(self) -> None:
        if self.auto.isChecked():
            self.start()

    def start(self) -> None:
        if self.sync.running:
            return
        self.start_button.setEnabled(False)
        self.clean_button.setEnabled(False)
        self.sync.start()

    def clean_imported_data(self) -> None:
        if self.sync.running:
            return
        answer = QMessageBox.question(
            self,
            "Nettoyer les données synchronisées",
            "Le catalogue, les illustrations téléchargées, les dos de cartes en cache et le journal de synchro "
            "seront effacés. Vos decks, réglages et historique de parties seront conservés. "
            "Lancez une nouvelle synchronisation ensuite. Continuer ?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            count = self.sync.clear_imported_data()
        except (OSError, RuntimeError) as exc:
            QMessageBox.critical(self, "Nettoyage impossible", str(exc))
            return
        self.log.clear()
        self.bar.setValue(0)
        self.phase.setText("Données synchronisées nettoyées")
        self.detail.setText(f"{count:,} entrée(s) de carte supprimée(s). Lancez une synchronisation.".replace(",", " "))
        self.json_count.setText("cards.json · 0/1")
        self.render_count.setText("Rendus 512x · 0/0")
        self.sync.emit_stats()

    def _set_auto_sync(self, enabled: bool) -> None:
        self.db.set_setting("auto_sync", "1" if enabled else "0")

    def _progress(self, percent: int, phase: str, detail: str) -> None:
        self.bar.setValue(percent)
        self.phase.setText(f"{phase} · {percent} %")
        self.detail.setText(detail)

    def _counts(self, json_name: str, json_done: int, json_total: int,
                render_name: str, render_done: int, render_total: int) -> None:
        self.json_count.setText(f"{json_name} · {json_done}/{json_total}")
        self.render_count.setText(f"{render_name} · {render_done}/{render_total}")

    def _stats(self, cards: int, storage: str, version: str, last: str) -> None:
        for label, value in zip(self.metrics, (f"{cards:,}".replace(",", " "), storage, version, last)):
            label.setText(value)

    def _finished(self) -> None:
        self.start_button.setEnabled(True)
        self.clean_button.setEnabled(True)

    def _failed(self, message: str) -> None:
        self.phase.setText("Échec de la synchronisation")
        self.detail.setText(message)
        self._finished()
