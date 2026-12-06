"""Collection filtrable et édition des decks enregistrés en SQLite."""

from __future__ import annotations

import base64
import binascii
from collections import Counter

from PySide6.QtCore import QEvent, QSize, Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QComboBox, QFrame, QGridLayout, QHBoxLayout,
    QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
    QPushButton, QScrollArea, QStackedWidget, QTabBar, QVBoxLayout, QWidget,
)

from hearthforge.core.database import Database
from hearthforge.core.card_effects import CLASS_POWERS
from hearthforge.core.models import CLASSES, CLASS_NAMES, MAX_DECK, RARITIES, RARITY_NAMES, Card, Deck, max_copies, plain_text
from hearthforge.ui.widgets.card_details import detail_tooltip
from hearthforge.ui.widgets.collection_visuals import AlbumFrame, ClassPortrait, DeckBanner, HeroDisplay
from hearthforge.ui.widgets.deck_card_preview import DeckCardPreview
from hearthforge.ui.widgets.deck_drag import DeckDropPanel, DeckSourceCard
from hearthforge.ui.widgets.deck_row import CARD_ROLE, QUANTITY_ROLE, DeckRowDelegate
from hearthforge.ui.widgets.mana_curve import ManaCurve

def _playable(card: Card) -> bool:
    return card.type in {"MINION", "SPELL", "WEAPON", "LOCATION"} or (card.type == "HERO" and card.cost > 0)


class DeckbuilderView(QWidget):
    def __init__(self, database: Database) -> None:
        super().__init__()
        self.setObjectName("collectionView")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.db = database
        self.cards: dict[str, Card] = {}
        self.card_ids: list[str] = []
        self.deck_id: int | None = None
        self.baseline = ("Nouveau deck", "MAGE", ())
        self.filtered: list[Card] = []
        self.page = 0
        self.columns = 1
        self.page_size = 1
        self.card_size = DeckSourceCard.tile_size
        self.cost_columns = 0
        self.compact_filters = None

        root = QHBoxLayout(self)
        root.setContentsMargins(22, 20, 20, 20)
        root.setSpacing(16)
        self.reflow_timer = QTimer(self)
        self.reflow_timer.setSingleShot(True)
        self.reflow_timer.timeout.connect(self._reflow)
        self.library = QWidget()
        library = QVBoxLayout(self.library)
        library.setContentsMargins(0, 0, 0, 0)
        heading = QLabel("Collection")
        heading.setObjectName("heading")
        heading.setWordWrap(True)
        library.addWidget(heading)
        self.tabs = QTabBar()
        self.tabs.setUsesScrollButtons(True)
        self.tabs.setExpanding(False)
        self.tabs.addTab("Toutes")
        for key, name, _ in CLASSES:
            self.tabs.setTabData(self.tabs.addTab(name), key)
        library.addWidget(self.tabs)

        self.filters = QGridLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Rechercher par nom ou texte")
        self.rarity = QComboBox()
        self.rarity.addItem("Toutes les raretés", None)
        for key, name, _ in RARITIES:
            self.rarity.addItem(name, key)

        self.cost_layout = QGridLayout()
        self.cost_layout.setSpacing(4)
        self.cost_layout.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.costs = QButtonGroup(self)
        for value in range(-1, 8):
            text = "Tous" if value == -1 else ("7+" if value == 7 else str(value))
            button = QPushButton(text)
            button.setProperty("manaFilter", True)
            button.setCheckable(True)
            self.costs.addButton(button, value + 1)
        self.costs.button(0).setChecked(True)

        browsing = QHBoxLayout()
        browsing.setSpacing(16)
        self.preview = DeckCardPreview()
        self.preview.add_requested.connect(self._receive_card)
        browsing.addWidget(self.preview)
        collection = QVBoxLayout()
        browsing.addLayout(collection, 1)
        library.addLayout(browsing, 1)

        book = AlbumFrame()
        book.setObjectName("collectionBook")
        book_layout = QVBoxLayout(book)
        book_layout.setContentsMargins(18, 13, 18, 13)
        book_layout.setSpacing(5)
        self.shelf_title = QLabel("Toutes les cartes")
        self.shelf_title.setObjectName("collectionShelf")
        self.shelf_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        book_layout.addWidget(self.shelf_title)
        self.scroll = QScrollArea()
        self.scroll.setObjectName("collectionScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.grid_host = QWidget()
        self.grid_host.setObjectName("collectionGrid")
        self.grid = QGridLayout(self.grid_host)
        self.grid.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.grid.setContentsMargins(6, 4, 6, 4)
        self.grid.setSpacing(6)
        self.grid.setSizeConstraint(QGridLayout.SizeConstraint.SetMinimumSize)
        self.scroll.setWidget(self.grid_host)
        book_layout.addWidget(self.scroll, 1)
        pagination = QHBoxLayout()
        self.previous = QPushButton("‹")
        self.previous.setAccessibleName("Page précédente")
        self.next = QPushButton("›")
        self.next.setAccessibleName("Page suivante")
        self.results = QLabel()
        self.results.setObjectName("collectionPages")
        pagination.addWidget(self.previous)
        pagination.addWidget(self.results, 1, Qt.AlignmentFlag.AlignCenter)
        pagination.addWidget(self.next)
        book_layout.addLayout(pagination)
        collection.addWidget(book, 1)
        library.addLayout(self.cost_layout)
        library.addLayout(self.filters)
        self.collection_pages = QStackedWidget()
        self.collection_pages.addWidget(self.library)
        self.collection_pages.addWidget(self._build_class_picker())
        root.addWidget(self.collection_pages, 1)
        self.library.installEventFilter(self)
        self.scroll.viewport().installEventFilter(self)
        root.addWidget(self._build_panel())

        self.tabs.currentChanged.connect(self.apply_filters)
        self.rarity.currentIndexChanged.connect(self.apply_filters)
        self.costs.idClicked.connect(self.apply_filters)
        self.search.textChanged.connect(self.apply_filters)
        self.previous.clicked.connect(lambda: self._change_page(-1))
        self.next.clicked.connect(lambda: self._change_page(1))
        self._arrange_filters()
        self._refresh_saved()
        self._update_deck()

    def _build_panel(self) -> QFrame:
        panel = DeckDropPanel()
        panel.setObjectName("deckPanel")
        panel.card_dropped.connect(self._receive_card)
        panel.setFixedWidth(285)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(13, 13, 13, 13)
        self.deck_pages = QStackedWidget()
        layout.addWidget(self.deck_pages)
        shelf = QWidget()
        shelf_layout = QVBoxLayout(shelf)
        shelf_layout.setContentsMargins(0, 0, 0, 0)
        title = QLabel("Mes decks")
        title.setObjectName("section")
        shelf_layout.addWidget(title)
        self.saved_list = QListWidget()
        self.saved_list.setObjectName("savedDecks")
        self.saved_list.setAccessibleName("Mes decks enregistrés")
        self.saved_list.setWordWrap(True)
        self.saved_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.saved_list.itemClicked.connect(self._open_saved)
        self.saved_list.itemActivated.connect(self._open_saved)
        shelf_layout.addWidget(self.saved_list, 1)
        new = QPushButton("Nouveau deck")
        new.setObjectName("primary")
        new.clicked.connect(self._choose_hero)
        shelf_layout.addWidget(new)
        self.deck_pages.addWidget(shelf)
        editor = QWidget()
        self.deck_pages.addWidget(editor)
        layout = QVBoxLayout(editor)
        layout.setContentsMargins(0, 0, 0, 0)
        deck_header = QHBoxLayout()
        back = QPushButton("‹ Mes decks")
        back.clicked.connect(self._show_saved)
        deck_header.addWidget(back)
        self.count = QLabel()
        self.count.setObjectName("deckCount")
        deck_header.addWidget(self.count, 1, Qt.AlignmentFlag.AlignRight)
        layout.addLayout(deck_header)
        self.editor_banner = DeckBanner("", "", "MAGE")
        layout.addWidget(self.editor_banner)
        saved = QHBoxLayout()
        self.saved = QComboBox()
        self.saved.setAccessibleName("Decks enregistrés")
        self.saved.activated.connect(self._select_deck)
        saved.addWidget(self.saved, 1)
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
        deck_class = QHBoxLayout()
        deck_class.addWidget(self.hero, 1)
        self.load_default = QPushButton("Défaut")
        self.load_default.setToolTip("Charger le deck par défaut de cette classe")
        self.load_default.clicked.connect(self._select_default)
        deck_class.addWidget(self.load_default)
        layout.addLayout(deck_class)
        details = QPushButton("Pouvoir héroïque et courbe de mana")
        details.setCheckable(True)
        layout.addWidget(details)
        self.deck_details = QWidget()
        detail_layout = QVBoxLayout(self.deck_details)
        detail_layout.setContentsMargins(5, 4, 5, 4)
        self.power_details = QLabel()
        self.power_details.setTextFormat(Qt.TextFormat.PlainText)
        self.power_details.setWordWrap(True)
        detail_layout.addWidget(self.power_details)
        self.curve = ManaCurve()
        detail_layout.addWidget(self.curve)
        details.toggled.connect(self.deck_details.setVisible)
        self.deck_details.hide()
        layout.addWidget(self.deck_details)
        self.deck_list = QListWidget()
        self.deck_list.setItemDelegate(DeckRowDelegate(self.deck_list))
        self.deck_list.setUniformItemSizes(True)
        self.deck_list.setMouseTracking(True)
        self.deck_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.deck_list.setAcceptDrops(False)
        self.deck_list.viewport().setAcceptDrops(False)
        self.deck_list.itemClicked.connect(self._preview_deck_card)
        self.deck_list.itemActivated.connect(self._preview_deck_card)
        remove = QShortcut(QKeySequence(Qt.Key.Key_Delete), self.deck_list)
        remove.setContext(Qt.ShortcutContext.WidgetShortcut)
        remove.activated.connect(self._remove_selected_card)
        layout.addWidget(self.deck_list, 1)
        self.remove_copy = QPushButton("Retirer une copie")
        self.remove_copy.setEnabled(False)
        self.remove_copy.clicked.connect(self._remove_selected_card)
        self.deck_list.currentItemChanged.connect(
            lambda current, _previous: self.remove_copy.setEnabled(current is not None)
        )
        layout.addWidget(self.remove_copy)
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
        hero_detail = QWidget()
        hero_detail.setObjectName("collectionClassSummary")
        choice_layout = QVBoxLayout(hero_detail)
        choice_layout.setContentsMargins(0, 0, 0, 0)
        choice_layout.addStretch()
        self.selected_portrait = HeroDisplay()
        choice_layout.addWidget(self.selected_portrait, 0, Qt.AlignmentFlag.AlignHCenter)
        self.class_banner = DeckBanner("Choisis un héros", "", "MAGE")
        choice_layout.addWidget(self.class_banner)
        self.class_power = QLabel()
        self.class_power.setWordWrap(True)
        self.class_power.setTextFormat(Qt.TextFormat.PlainText)
        choice_layout.addWidget(self.class_power)
        choice_layout.addStretch()
        self.create_deck = QPushButton("Créer le deck")
        self.create_deck.setObjectName("primary")
        self.create_deck.clicked.connect(self._finish_class_picker)
        choice_layout.addWidget(self.create_deck)
        cancel = QPushButton("Retour à la collection")
        cancel.clicked.connect(self._cancel_class_picker)
        choice_layout.addWidget(cancel)
        self.deck_pages.addWidget(hero_detail)
        return panel

    def _build_class_picker(self) -> QFrame:
        picker = AlbumFrame()
        picker.setObjectName("collectionClassPicker")
        layout = QVBoxLayout(picker)
        layout.setContentsMargins(20, 19, 20, 19)
        title = QLabel("Choisis un héros")
        title.setObjectName("heading")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)
        grid = QGridLayout()
        grid.setSpacing(9)
        grid.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.class_buttons = QButtonGroup(self)
        classes = [key for key, _, _ in CLASSES if key != "NEUTRAL"]
        rows = (classes[:4], classes[4:7], classes[7:])
        for row, keys in enumerate(rows):
            for index, key in enumerate(keys):
                button = ClassPortrait(key)
                self.class_buttons.addButton(button)
                button.clicked.connect(lambda _checked=False, selected=key: self._select_class_portrait(selected))
                grid.addWidget(button, row, (4 - len(keys)) + index * 2, 1, 2)
        layout.addLayout(grid, 1)
        return picker

    def reload_collection(self) -> None:
        self._refresh_saved()
        self.cards = {
            card.id: card for card in self.db.all_cards().values() if _playable(card)
        }
        self.apply_filters()
        self._update_deck()

    def apply_filters(self) -> None:
        tab = self.tabs.tabData(self.tabs.currentIndex())
        self.shelf_title.setText(CLASS_NAMES.get(tab, "Toutes les cartes"))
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

    def eventFilter(self, watched, event) -> bool:
        if event.type() == QEvent.Type.Resize and watched in (self.library, self.scroll.viewport()):
            self.reflow_timer.start(0)
        return super().eventFilter(watched, event)

    def _grid_capacity(self) -> tuple[int, int, QSize]:
        viewport = self.scroll.viewport()
        margins = self.grid.contentsMargins()
        tile = QSize(200, 280)
        horizontal = self.grid.horizontalSpacing()
        vertical = self.grid.verticalSpacing()
        width = viewport.width() - margins.left() - margins.right()
        height = viewport.height() - margins.top() - margins.bottom()
        columns = min(4, max(1, (width + horizontal) // (105 + horizontal)))
        rows = 2 if height >= 245 else 1
        cell = QSize(max(78, (width + horizontal) // columns - horizontal),
                     max(110, (height + vertical) // rows - vertical))
        size = tile.scaled(cell.boundedTo(tile), Qt.AspectRatioMode.KeepAspectRatio)
        return columns, columns * rows, size

    def _reflow(self) -> None:
        if self.preview.isVisible():
            self.preview.fit_to_builder(self.width())
        self._arrange_filters()
        columns, page_size, card_size = self._grid_capacity()
        if (columns, page_size, card_size) != (self.columns, self.page_size, self.card_size):
            first = self.page * self.page_size
            self.columns = columns
            self.page_size = page_size
            self.card_size = card_size
            self.page = first // page_size
            self._render_page(reset_scroll=True)

    def _arrange_filters(self) -> None:
        width = self.library.width()
        compact = width < 310
        if compact != self.compact_filters:
            self.compact_filters = compact
            self.filters.removeWidget(self.search)
            self.filters.removeWidget(self.rarity)
            self.filters.addWidget(self.search, 0, 0)
            self.filters.addWidget(self.rarity, 1 if compact else 0, 0 if compact else 1)
            self.filters.setColumnStretch(0, 1)
        columns = 9 if width >= 415 else 5 if width >= 232 else 4
        if columns != self.cost_columns:
            self.cost_columns = columns
            for index in range(9):
                button = self.costs.button(index)
                self.cost_layout.removeWidget(button)
                self.cost_layout.addWidget(button, index // columns, index % columns)

    def _show_preview(self, card: Card) -> None:
        self.preview.fit_to_builder(self.width())
        self.preview.show_card(card)

    def _preview_deck_card(self, item: QListWidgetItem) -> None:
        card = self.cards.get(item.data(Qt.ItemDataRole.UserRole))
        if card is not None:
            self._show_preview(card)

    def _receive_card(self, card_id: str) -> None:
        card = self.cards.get(card_id)
        if card is not None:
            self.deck_pages.setCurrentIndex(1)
            self.add_card(card)

    def _change_page(self, delta: int) -> None:
        self.page += delta
        self._render_page(reset_scroll=True)

    def _render_page(self, reset_scroll: bool = False) -> None:
        while self.grid.count():
            widget = self.grid.takeAt(0).widget()
            widget.hide()
            widget.deleteLater()
        start = self.page * self.page_size
        visible = self.filtered[start:start + self.page_size]
        entries = Counter(self.card_ids)
        for row in range(self.grid.rowCount()):
            self.grid.setRowMinimumHeight(row, 0)
        for index, card in enumerate(visible):
            tile = DeckSourceCard(card, self.card_size)
            tile.set_deck_quantity(entries[card.id], max_copies(card.rarity))
            tile.clicked.connect(lambda _checked=False, entry=card: self._show_preview(entry))
            row, column = divmod(index, self.columns)
            self.grid.addWidget(tile, row, column)
            self.grid.setRowMinimumHeight(row, tile.height())
        if visible:
            pages = (len(self.filtered) + self.page_size - 1) // self.page_size
            self.results.setText(f"Page {self.page + 1} / {pages} · {len(self.filtered)} cartes")
        else:
            self.results.setText("Aucune carte")
        self.previous.setEnabled(self.page > 0)
        self.next.setEnabled(start + self.page_size < len(self.filtered))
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
        self.load_default.setEnabled(selected in self.defaults)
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
        self.editor_banner.configure(self.name.text() or "Nouveau deck",
                                     CLASS_NAMES.get(self.hero_class, self.hero_class), self.hero_class)
        power = CLASS_POWERS.get(self.hero_class)
        self.power_details.setText(f"{power.name} · {power.cost} mana\n{power.description}" if power else "")
        self.deck_list.clear()
        costs = []
        entries = Counter(self.card_ids)
        for card_id in sorted(entries, key=self._deck_sort_key):
            card = self.cards.get(card_id)
            quantity = entries[card_id]
            name = card.name if card else card_id
            item = QListWidgetItem(f"{name}, {quantity} exemplaire(s)")
            item.setData(Qt.ItemDataRole.UserRole, card_id)
            item.setData(CARD_ROLE, card)
            item.setData(QUANTITY_ROLE, quantity)
            if card is not None:
                costs.extend([card.cost] * quantity)
                rarity = RARITY_NAMES.get(card.rarity, card.rarity)
                summary = f"{card.cost} mana / {rarity} / {quantity} exemplaire(s)"
                item.setToolTip(detail_tooltip(name, summary, plain_text(card.text)))
            else:
                item.setToolTip(detail_tooltip(name, f"{quantity} exemplaire(s)", "Carte absente du catalogue."))
            self.deck_list.addItem(item)
        self.curve.update_costs(costs)
        for index in range(self.grid.count()):
            tile = self.grid.itemAt(index).widget()
            tile.set_deck_quantity(entries[tile.card_id], max_copies(self.cards[tile.card_id].rarity))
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
        self.defaults = self.db.default_decks()
        self.load_default.setEnabled(self.hero_class in self.defaults)
        self.saved.clear()
        self.saved_list.clear()
        self.saved.addItem("Brouillon", None)
        if self.deck_id is None and (self.card_ids or self._snapshot() != self.baseline):
            item = QListWidgetItem(self.name.text() or "Brouillon")
            item.setData(Qt.ItemDataRole.UserRole, None)
            self.saved_list.addItem(item)
        decks = sorted(self.db.list_decks(), key=lambda deck: (self.defaults.get(deck.hero_class) != deck.id, deck.name.casefold()))
        for deck in decks:
            is_default = self.defaults.get(deck.hero_class) == deck.id
            name = f"★ {deck.name}" if is_default else deck.name
            self.saved.addItem(name, deck.id)
            subtitle = f"{CLASS_NAMES.get(deck.hero_class, deck.hero_class)} · {deck.size}/{MAX_DECK}"
            if is_default:
                subtitle += " · Par défaut"
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, deck.id)
            item.setData(Qt.ItemDataRole.AccessibleTextRole, f"{deck.name}, {subtitle}")
            item.setSizeHint(QSize(0, 65))
            self.saved_list.addItem(item)
            entry = DeckBanner(deck.name, subtitle, deck.hero_class)
            self.saved_list.setItemWidget(item, entry)
            source = self.db.get_setting(f"deck_source.{deck.id}")
            if source:
                self.saved.setItemData(self.saved.count() - 1, source, Qt.ItemDataRole.ToolTipRole)
            item.setToolTip(deck.name)
        self.saved.setCurrentIndex(max(0, self.saved.findData(self.deck_id)))

    def _open_saved(self, item: QListWidgetItem) -> None:
        deck_id = item.data(Qt.ItemDataRole.UserRole)
        if deck_id == self.deck_id:
            self.deck_pages.setCurrentIndex(1)
            return
        self._select_deck(self.saved.findData(deck_id))

    def _show_saved(self) -> None:
        self._refresh_saved()
        self.deck_pages.setCurrentIndex(0)

    def _choose_hero(self) -> None:
        if not self.confirm_discard():
            return
        self.pending_hero = None
        self.class_buttons.setExclusive(False)
        for button in self.class_buttons.buttons():
            button.setChecked(False)
        self.class_buttons.setExclusive(True)
        self.class_banner.configure("Nouveau deck", "Choisis une classe", "MAGE")
        self.selected_portrait.show_class(None)
        self.class_power.clear()
        self.create_deck.setEnabled(False)
        self.collection_pages.setCurrentIndex(1)
        self.deck_pages.setCurrentIndex(2)

    def _select_class_portrait(self, hero_class: str) -> None:
        self.pending_hero = hero_class
        power = CLASS_POWERS[hero_class]
        self.class_banner.configure(CLASS_NAMES[hero_class], power.name, hero_class)
        self.selected_portrait.show_class(hero_class)
        self.class_power.setText(f"{power.cost} mana · {power.description}")
        self.create_deck.setEnabled(True)

    def _finish_class_picker(self) -> None:
        if self.pending_hero is not None:
            self._load_editor(None, self.pending_hero)
            self.collection_pages.setCurrentIndex(0)

    def _cancel_class_picker(self) -> None:
        self.collection_pages.setCurrentIndex(0)
        self._show_saved()

    def _select_default(self) -> None:
        deck_id = self.defaults.get(self.hero_class)
        if deck_id is not None:
            self._select_deck(self.saved.findData(deck_id))

    def _select_deck(self, index: int) -> None:
        deck_id = self.saved.itemData(index)
        if not self.confirm_discard():
            self.saved.setCurrentIndex(max(0, self.saved.findData(self.deck_id)))
            return
        deck = self.db.get_deck(deck_id) if deck_id is not None else None
        self._load_editor(deck, deck.hero_class if deck else "MAGE")

    def _load_editor(self, deck: Deck | None, hero_class: str) -> None:
        self.deck_id = deck.id if deck else None
        self.card_ids = list(deck.card_ids) if deck else []
        self.hero_class = hero_class
        self.hero.setCurrentIndex(self.hero.findData(self.hero_class))
        self.name.setText(deck.name if deck else f"Deck {CLASS_NAMES.get(hero_class, hero_class)}")
        self.baseline = self._snapshot()
        self.status.clear()
        self._refresh_saved()
        self._update_deck()
        self.deck_pages.setCurrentIndex(1)
        for index in range(self.tabs.count()):
            if self.tabs.tabData(index) == hero_class:
                self.tabs.setCurrentIndex(index)
                break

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
