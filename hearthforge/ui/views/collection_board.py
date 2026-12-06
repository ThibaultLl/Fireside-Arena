"""Placement libre de cartes issues du catalogue synchronisé."""

from __future__ import annotations

from PySide6.QtCore import QRectF, QTimer, Signal
from PySide6.QtWidgets import (
    QComboBox, QGraphicsScene, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget,
)

from hearthforge.core.database import Database
from hearthforge.core.models import Card
from hearthforge.core.solo_decks import CATALOG_STARTER, CATALOG_STARTER_NAME
from hearthforge.ui.widgets.battle_view import DRAG_SOURCE, BattleView, DropZone
from hearthforge.ui.widgets.card_widget import CardWidget
from hearthforge.ui.widgets.table_backdrop import CENTER, HEIGHT, LOWER_FIELD, WIDTH, make_backdrop

UPPER_FIELD = QRectF(LOWER_FIELD.x(), 183, LOWER_FIELD.width(), 155)
BOARD_FIELDS = (UPPER_FIELD, LOWER_FIELD)
ROW_CAPACITY = 6
PAGE_SIZE = 8


class CollectionBoard(QWidget):
    solo_requested = Signal(object)

    def __init__(self, database: Database) -> None:
        super().__init__()
        self.db = database
        self.cards: dict[str, Card] = {}
        self.deck_ids: dict[int, list[str]] = {}
        self.rows: list[list[str]] = [[], []]
        self.results: list[str] = []
        self.page = 0
        self.tray = []
        self.placed = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        duel_toolbar = QHBoxLayout()
        duel_toolbar.setContentsMargins(12, 8, 12, 0)
        self.solo_deck = QComboBox()
        self.solo_deck.setAccessibleName("Ton deck pour jouer contre l’IA")
        duel_toolbar.addWidget(QLabel("Ton deck"))
        duel_toolbar.addWidget(self.solo_deck)
        self.solo_enabled = True
        self.play_solo = QPushButton("Jouer contre l’IA")
        self.play_solo.setObjectName("primary")
        self.play_solo.clicked.connect(lambda: self.solo_requested.emit(self.solo_deck.currentData()))
        duel_toolbar.addWidget(self.play_solo)
        duel_toolbar.addStretch()
        layout.addLayout(duel_toolbar)
        toolbar = QHBoxLayout()
        toolbar.setContentsMargins(12, 8, 12, 6)
        self.source = QComboBox()
        self.source.setAccessibleName("Source des cartes")
        self.source.currentIndexChanged.connect(self._filter)
        self.source.setMinimumWidth(178)
        toolbar.addWidget(self.source)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Nom ou ID d’une carte")
        self.search.textChanged.connect(self._filter)
        toolbar.addWidget(self.search, 1)
        self.previous = QPushButton("‹")
        self.previous.setAccessibleName("Page précédente")
        self.previous.clicked.connect(lambda: self._change_page(-1))
        self.next = QPushButton("›")
        self.next.setAccessibleName("Page suivante")
        self.next.clicked.connect(lambda: self._change_page(1))
        self.range = QLabel()
        toolbar.addWidget(self.previous)
        toolbar.addWidget(self.range)
        toolbar.addWidget(self.next)
        clear = QPushButton("Vider le plateau")
        clear.clicked.connect(self._empty)
        toolbar.addWidget(clear)
        layout.addLayout(toolbar)
        self.notice = QLabel("Glisse une carte sur une rangée. Clique sur une carte posée pour la retirer.")
        self.notice.setContentsMargins(15, 0, 12, 7)
        layout.addWidget(self.notice)

        self.scene = QGraphicsScene(self)
        self.scene.setSceneRect(0, 0, WIDTH, HEIGHT)
        self.scene.addPixmap(make_backdrop())
        self.view = BattleView(self.scene)
        self.view.setAccessibleName("Plateau de consultation des cartes")
        self.view.dropped.connect(self._drop)
        layout.addWidget(self.view, 1)

    def set_solo_available(self, available: bool) -> None:
        self.solo_enabled = available
        self.solo_deck.setEnabled(available)
        self.play_solo.setEnabled(available and self.solo_deck.count() > 0)

    def show_solo_error(self, message: str) -> None:
        self.notice.setText(message)

    def reload_collection(self) -> None:
        self.cards = self.db.all_cards()
        defaults = self.db.default_decks()
        decks = sorted(self.db.list_decks(), key=lambda deck: (defaults.get(deck.hero_class) != deck.id, deck.name.casefold()))
        self.deck_ids = {deck.id: deck.card_ids for deck in decks}
        solo_selected = self.solo_deck.currentData()
        self.solo_deck.clear()
        for deck in decks:
            self.solo_deck.addItem(deck.name, deck.id)
        if self.cards:
            self.solo_deck.addItem(CATALOG_STARTER_NAME, CATALOG_STARTER)
        self.solo_deck.setCurrentIndex(max(0, self.solo_deck.findData(solo_selected)))
        self.solo_deck.setPlaceholderText("Aucun deck enregistré")
        self.set_solo_available(self.solo_enabled)
        selected = self.source.currentData()
        self.source.blockSignals(True)
        self.source.clear()
        self.source.addItem("Catalogue synchronisé", None)
        for deck in decks:
            default = defaults.get(deck.hero_class) == deck.id
            self.source.addItem(f"★ {deck.name}" if default else deck.name, deck.id)
        self.source.setCurrentIndex(max(0, self.source.findData(selected)))
        self.source.blockSignals(False)
        for row in self.rows:
            row[:] = [key for key in row if key in self.cards]
        self._filter()
        self._render_rows()

    def _filter(self) -> None:
        query = self.search.text().strip().casefold()
        deck = self.source.currentData()
        if deck is None:
            cards = sorted(self.cards.values(), key=lambda card: (card.name.casefold(), card.id))
        else:
            cards = [self.cards[key] for key in self.deck_ids.get(deck, ()) if key in self.cards]
        self.results = [card.id for card in cards if query in card.name.casefold() or query in card.id.casefold()]
        self.page = 0
        self._render_tray()
        self.notice.setText(
            "Glisse une carte sur une rangée. Clique sur une carte posée pour la retirer."
            if self.cards else "Synchronise le catalogue pour afficher les cartes sur le plateau."
        )

    def _change_page(self, delta: int) -> None:
        self.page += delta
        self._render_tray()

    def _remove_items(self, items: list) -> None:
        self.view.cancel_drag()
        for item in items:
            self.scene.removeItem(item)
            item.deleteLater()
        items.clear()

    def _tile(self, key: str, x: float, y: float, scale: float):
        tile = CardWidget(self.cards[key])
        proxy = self.scene.addWidget(tile)
        proxy.setToolTip(tile.toolTip())
        proxy.setScale(scale)
        proxy.setPos(x, y)
        return proxy, tile

    def _render_tray(self) -> None:
        self._remove_items(self.tray)
        start = self.page * PAGE_SIZE
        visible = self.results[start:start + PAGE_SIZE]
        for index, key in enumerate(visible):
            x = CENTER - (len(visible) - 1) * 55 - 50 + index * 110
            proxy, _ = self._tile(key, x, 615, .76)
            proxy.setData(DRAG_SOURCE, ["play", index])
            self.tray.append(proxy)
        self.previous.setEnabled(self.page > 0)
        self.next.setEnabled(start + PAGE_SIZE < len(self.results))
        self.range.setText(f"{start + 1}–{start + len(visible)} / {len(self.results)}" if visible else "0 carte")

    def _render_rows(self) -> None:
        self._remove_items(self.placed)
        self.view.zones["play"] = []
        for field_index, (field, row) in enumerate(zip(BOARD_FIELDS, self.rows)):
            if len(row) < ROW_CAPACITY:
                self.view.zones["play"].append(DropZone(field_index, field))
            for index, key in enumerate(row):
                x = CENTER - (len(row) - 1) * 56 - 53 + index * 112
                proxy, tile = self._tile(key, x, field.y() + 5, .82)
                tile.clicked.connect(
                    lambda _checked=False, row_index=field_index, slot=index: self._remove(row_index, slot)
                )
                self.placed.append(proxy)

    def _drop(self, kind: str, index: int, target: object) -> None:
        if kind == "play" and target in (0, 1) and len(self.rows[target]) < ROW_CAPACITY:
            key = self.results[self.page * PAGE_SIZE + index]
            self.rows[target].append(key)
            self._render_rows()

    def _remove(self, row: int, index: int) -> None:
        self.rows[row].pop(index)
        # Rebuild after the proxy finishes delivering the click.
        QTimer.singleShot(0, self, self._render_rows)

    def _empty(self) -> None:
        for row in self.rows:
            row.clear()
        self._render_rows()
