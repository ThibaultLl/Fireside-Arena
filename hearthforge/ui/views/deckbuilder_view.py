"""Collection filtrable et édition des decks enregistrés en SQLite."""

from __future__ import annotations

import base64
import binascii
from collections import Counter

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QComboBox, QFrame, QGridLayout, QHBoxLayout,
    QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
    QPushButton, QScrollArea, QTabBar, QVBoxLayout, QWidget,
)

from hearthforge.core.database import Database
from hearthforge.core.models import CLASSES, MAX_DECK, RARITIES, Card, max_copies, plain_text
from hearthforge.ui.widgets.card_widget import CardWidget
from hearthforge.ui.widgets.mana_curve import ManaCurve

PAGE_SIZE = 24


def _playable(card: Card) -> bool:
    return card.type in {"MINION", "SPELL", "WEAPON"} or (card.type == "HERO" and card.cost > 0)


class DeckbuilderView(QWidget):
    def __init__(self, database: Database) -> None:
        super().__init__()
        self.db = database
        self.cards: dict[str, Card] = {}
        self.card_ids: list[str] = []
        self.deck_id: int | None = None
        self.baseline = ("Nouveau deck", "MAGE", ())
        self.filtered: list[Card] = []
        self.page = 0
        self.columns = 0

        root = QHBoxLayout(self)
        root.setContentsMargins(22, 20, 20, 20)
        root.setSpacing(16)
        library = QVBoxLayout()
        heading = QLabel("Constructeur de decks")
        heading.setObjectName("heading")
        library.addWidget(heading)
        self.tabs = QTabBar()
        self.tabs.setUsesScrollButtons(True)
        self.tabs.setExpanding(False)
        self.tabs.addTab("Toutes")
        for key, name, _ in CLASSES:
            self.tabs.setTabData(self.tabs.addTab(name), key)
        library.addWidget(self.tabs)

        filters = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Rechercher par nom ou texte")
        filters.addWidget(self.search, 1)
        self.rarity = QComboBox()
        self.rarity.addItem("Toutes les raretés", None)
        for key, name, _ in RARITIES:
            self.rarity.addItem(name, key)
        filters.addWidget(self.rarity)
        library.addLayout(filters)

        costs = QHBoxLayout()
        costs.setSpacing(4)
        self.costs = QButtonGroup(self)
        for value in range(-1, 8):
            text = "Tous" if value == -1 else ("◆ 7+" if value == 7 else f"◆ {value}")
            button = QPushButton(text)
            button.setCheckable(True)
            self.costs.addButton(button, value + 1)
            costs.addWidget(button)
        self.costs.button(0).setChecked(True)
        costs.addStretch()
        library.addLayout(costs)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.grid_host = QWidget()
        self.grid = QGridLayout(self.grid_host)
        self.grid.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.grid.setContentsMargins(8, 8, 8, 8)
        self.grid.setSpacing(8)
        self.grid.setSizeConstraint(QGridLayout.SizeConstraint.SetMinimumSize)
        self.scroll.setWidget(self.grid_host)
        library.addWidget(self.scroll, 1)
        pagination = QHBoxLayout()
        self.previous = QPushButton("Précédent")
        self.next = QPushButton("Suivant")
        self.results = QLabel()
        pagination.addWidget(self.previous)
        pagination.addWidget(self.results, 1, Qt.AlignmentFlag.AlignCenter)
        pagination.addWidget(self.next)
        library.addLayout(pagination)
        root.addLayout(library, 1)
        root.addWidget(self._build_panel())

        self.tabs.currentChanged.connect(self.apply_filters)
        self.rarity.currentIndexChanged.connect(self.apply_filters)
        self.costs.idClicked.connect(self.apply_filters)
        self.search.textChanged.connect(self.apply_filters)
        self.previous.clicked.connect(lambda: self._change_page(-1))
        self.next.clicked.connect(lambda: self._change_page(1))
        self._refresh_saved()
        self._update_deck()

    def _build_panel(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("deckPanel")
        panel.setFixedWidth(320)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(14, 14, 14, 14)
        title = QLabel("Mon deck")
        title.setObjectName("section")
        layout.addWidget(title)
        saved = QHBoxLayout()
        self.saved = QComboBox()
        self.saved.setAccessibleName("Decks enregistrés")
        self.saved.activated.connect(self._select_deck)
        saved.addWidget(self.saved, 1)
        new = QPushButton("Nouveau")
        new.clicked.connect(lambda: self._select_deck(0))
        saved.addWidget(new)
        layout.addLayout(saved)
        self.name = QLineEdit("Nouveau deck")
        self.name.setAccessibleName("Nom du deck")
        self.name.textChanged.connect(self._update_deck)
        layout.addWidget(self.name)
        self.hero = QComboBox()
        self.hero.setAccessibleName("Classe du deck")
        for key, name, _ in CLASSES:
            if key != "NEUTRAL":
                self.hero.addItem(name, key)
        self.hero.activated.connect(self._change_class)
        self.hero_class = "MAGE"
        layout.addWidget(self.hero)
        self.count = QLabel()
        self.count.setObjectName("deckCount")
        layout.addWidget(self.count)
        layout.addWidget(QLabel("Courbe de mana"))
        self.curve = ManaCurve()
        layout.addWidget(self.curve)
        hint = QLabel("Cliquer sur une ligne retire une copie.")
        hint.setObjectName("hint")
        layout.addWidget(hint)
        self.deck_list = QListWidget()
        self.deck_list.itemClicked.connect(self._remove_card)
        remove = QShortcut(QKeySequence(Qt.Key.Key_Delete), self.deck_list)
        remove.setContext(Qt.ShortcutContext.WidgetShortcut)
        remove.activated.connect(self._remove_selected_card)
        layout.addWidget(self.deck_list, 1)
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        exchange = QHBoxLayout()
        for caption, handler in (("Importer", self._import), ("Copier le code", self._export)):
            button = QPushButton(caption)
            button.clicked.connect(handler)
            exchange.addWidget(button)
        layout.addLayout(exchange)
        self.save = QPushButton("Enregistrer")
        self.save.setObjectName("primary")
        self.save.clicked.connect(self._save)
        layout.addWidget(self.save)
        return panel

    def reload_collection(self) -> None:
        self.cards = {
            card.id: card for card in self.db.all_cards().values() if _playable(card)
        }
        self.apply_filters()
        self._update_deck()

    def apply_filters(self) -> None:
        tab = self.tabs.tabData(self.tabs.currentIndex())
        rarity = self.rarity.currentData()
        mana = self.costs.checkedId() - 1
        query = self.search.text().strip().casefold()

        def matches(card: Card) -> bool:
            classes = card.classes or [card.card_class]
            return (
                (tab is None or tab in classes)
                and (rarity is None or card.rarity == rarity)
                and (mana < 0 or min(card.cost, 7) == mana)
                and (not query or query in card.name.casefold() or query in plain_text(card.text).casefold())
            )

        self.filtered = sorted(
            (card for card in self.cards.values() if matches(card)),
            key=lambda card: (card.cost, card.name.casefold(), card.id),
        )
        self.page = 0
        self._render_page(reset_scroll=True)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        QTimer.singleShot(0, self._reflow)

    def _column_count(self) -> int:
        return max(1, (self.scroll.width() - 28) // 138)

    def _reflow(self) -> None:
        if self._column_count() != self.columns:
            self._render_page()

    def _change_page(self, delta: int) -> None:
        self.page += delta
        self._render_page(reset_scroll=True)

    def _render_page(self, reset_scroll: bool = False) -> None:
        self.columns = self._column_count()
        while self.grid.count():
            widget = self.grid.takeAt(0).widget()
            widget.hide()
            widget.deleteLater()
        start = self.page * PAGE_SIZE
        visible = self.filtered[start:start + PAGE_SIZE]
        for row in range(self.grid.rowCount()):
            self.grid.setRowMinimumHeight(row, 0)
        for index, card in enumerate(visible):
            tile = CardWidget(card)
            tile.clicked.connect(lambda _checked=False, entry=card: self.add_card(entry))
            row, column = divmod(index, self.columns)
            self.grid.addWidget(tile, row, column)
            self.grid.setRowMinimumHeight(row, tile.height())
        if visible:
            self.results.setText(f"{start + 1}–{start + len(visible)} / {len(self.filtered)}")
        else:
            self.results.setText("Aucune carte")
        self.previous.setEnabled(self.page > 0)
        self.next.setEnabled(start + PAGE_SIZE < len(self.filtered))
        if reset_scroll:
            self.scroll.verticalScrollBar().setValue(0)

    @staticmethod
    def _compatible(card: Card, hero_class: str) -> bool:
        return hero_class in card.classes if card.classes else card.allows_class(hero_class)

    def _validate(self, card_ids: list[str], full: bool = False) -> str:
        if len(card_ids) > MAX_DECK or (full and len(card_ids) != MAX_DECK):
            return f"Le deck doit contenir {MAX_DECK} cartes pour être enregistré."
        for card_id, count in Counter(card_ids).items():
            card = self.cards.get(card_id)
            if card is None:
                return f"Carte indisponible dans la collection : {card_id}"
            if not self._compatible(card, self.hero_class):
                return f"{card.name} ne correspond pas à la classe du deck."
            if count > max_copies(card.rarity):
                return f"Limite d'exemplaires atteinte pour {card.name}."
        return ""

    def add_card(self, card: Card) -> None:
        candidate = [*self.card_ids, card.id]
        message = self._validate(candidate)
        self.status.setText(message)
        if not message:
            self.card_ids = candidate
            self._update_deck()

    def _change_class(self) -> None:
        selected = self.hero.currentData()
        incompatible = any(
            card_id in self.cards and not self._compatible(self.cards[card_id], selected)
            for card_id in self.card_ids
        )
        if incompatible:
            self.hero.setCurrentIndex(self.hero.findData(self.hero_class))
            self.status.setText("Retire les cartes incompatibles avant de changer de classe.")
            return
        self.hero_class = selected
        self.status.clear()
        self._update_deck()

    def _remove_selected_card(self) -> None:
        item = self.deck_list.currentItem()
        if item is not None:
            self._remove_card(item)

    def _remove_card(self, item: QListWidgetItem) -> None:
        self.card_ids.remove(item.data(Qt.ItemDataRole.UserRole))
        self.status.clear()
        self._update_deck()

    def _update_deck(self) -> None:
        self.count.setText(f"{len(self.card_ids)} / {MAX_DECK} cartes")
        self.deck_list.clear()
        costs = []
        entries = Counter(self.card_ids)
        for card_id in sorted(entries, key=self._deck_sort_key):
            card = self.cards.get(card_id)
            quantity = entries[card_id]
            if card is None:
                text = f"—   {card_id}  ×{quantity}"
            else:
                costs.extend([card.cost] * quantity)
                text = f"{card.cost}   {card.name}  ×{quantity}"
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, card_id)
            self.deck_list.addItem(item)
        self.curve.update_costs(costs)
        self.save.setEnabled(bool(self.name.text().strip()) and not self._validate(self.card_ids, full=True))

    def _deck_sort_key(self, card_id: str) -> tuple[int, str]:
        card = self.cards.get(card_id)
        return (card.cost, card.name.casefold()) if card else (99, card_id)

    def _snapshot(self) -> tuple:
        return self.name.text(), self.hero_class, tuple(self.card_ids)

    def confirm_discard(self) -> bool:
        if self._snapshot() == self.baseline:
            return True
        return QMessageBox.question(
            self, "Modifications en cours", "Abandonner les modifications de ce deck ?",
            QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        ) == QMessageBox.StandardButton.Discard

    def _refresh_saved(self) -> None:
        self.saved.clear()
        self.saved.addItem("Brouillon", None)
        for deck in self.db.list_decks():
            self.saved.addItem(deck.name, deck.id)
        self.saved.setCurrentIndex(max(0, self.saved.findData(self.deck_id)))

    def _select_deck(self, index: int) -> None:
        deck_id = self.saved.itemData(index)
        if not self.confirm_discard():
            self.saved.setCurrentIndex(max(0, self.saved.findData(self.deck_id)))
            return
        deck = self.db.get_deck(deck_id) if deck_id is not None else None
        self.deck_id = deck.id if deck else None
        self.card_ids = list(deck.card_ids) if deck else []
        self.hero_class = deck.hero_class if deck else "MAGE"
        self.hero.setCurrentIndex(self.hero.findData(self.hero_class))
        self.name.setText(deck.name if deck else "Nouveau deck")
        self.baseline = self._snapshot()
        self.status.clear()
        self._refresh_saved()
        self._update_deck()

    def _save(self) -> None:
        name = self.name.text().strip()
        message = self._validate(self.card_ids, full=True)
        if message or not name:
            self.status.setText(message or "Donne un nom au deck.")
            return
        self.deck_id = self.db.save_deck(name, self.hero_class, self.card_ids, self.deck_id)
        self.name.setText(name)
        self.baseline = self._snapshot()
        self._refresh_saved()
        self.status.setText("Deck enregistré.")

    def _export(self) -> None:
        if not self.card_ids:
            self.status.setText("Ajoute une carte pour copier le code.")
            return
        payload = ",".join(f"{key}:{value}" for key, value in Counter(self.card_ids).items())
        QApplication.clipboard().setText(base64.b64encode(payload.encode("ascii")).decode("ascii"))
        self.status.setText("Code du deck copié.")

    def _import(self) -> None:
        code, accepted = QInputDialog.getText(self, "Importer un deck", "Code du deck")
        if accepted:
            self._import_code(code)

    def _import_code(self, code: str) -> None:
        try:
            if not code.strip() or len(code) > 8192:
                raise ValueError
            payload = base64.b64decode(code.strip(), validate=True).decode("ascii")
            candidate = []
            for entry in payload.split(","):
                card_id, amount = entry.split(":")
                count = int(amount)
                if not 1 <= count <= MAX_DECK or len(candidate) + count > MAX_DECK:
                    raise ValueError
                candidate.extend([card_id] * count)
        except (ValueError, binascii.Error):
            self.status.setText("Le code du deck est invalide.")
            return
        message = self._validate(candidate)
        self.status.setText(message or "Deck importé dans l’éditeur.")
        if not message:
            self.card_ids = candidate
            self._update_deck()
