"""Collection filtrable et édition des decks enregistrés en SQLite."""

from __future__ import annotations

import base64
import binascii
import json
import re
from collections import Counter, defaultdict
from functools import lru_cache

from PySide6.QtCore import QEvent, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QIcon, QKeySequence, QPainter, QPainterPath, QPen, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QComboBox, QDialog, QFrame, QGridLayout, QHBoxLayout,
    QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
    QPushButton, QScrollArea, QStackedWidget, QTabBar, QToolButton, QVBoxLayout, QWidget,
)

from hearthforge.core.database import DATA_DIR, Database, art_file, card_back_file
from hearthforge.core.card_effects import CLASS_POWERS
from hearthforge.core.catalog_duel import catalog_card
from hearthforge.core.models import (
    CLASSES, CLASS_NAMES, MAX_DECK, RARITIES, RARITY_NAMES, Card, Deck,
    card_group_id, card_group_limit, plain_text,
)
from hearthforge.ui.widgets.card_details import detail_tooltip
from hearthforge.ui.widgets.collection_visuals import (
    AlbumFrame, ClassPortrait, CollectionClassBanner, DeckBanner, HeroDisplay, class_tab_icon,
)
from hearthforge.ui.widgets.deck_card_preview import DeckCardPreview
from hearthforge.ui.widgets.deck_drag import (
    CARD_MIME, DECK_CARD_MIME, CardStackWidget, DeckCardListWidget, DeckDropPanel, DeckSourceCard,
)
from hearthforge.ui.widgets.deck_row import CARD_ROLE, QUANTITY_ROLE, DeckRowDelegate
from hearthforge.ui.widgets.mana_curve import ManaCurve

GROUP_ROLE = QUANTITY_ROLE + 1
CLASS_TAB_ORDER = (
    "DEATHKNIGHT", "DEMONHUNTER", "DRUID", "HUNTER", "MAGE", "PALADIN",
    "PRIEST", "ROGUE", "SHAMAN", "WARLOCK", "WARRIOR", "NEUTRAL",
)
BASE_HERO_IDS = {
    "WARRIOR": "HERO_01", "SHAMAN": "HERO_02", "ROGUE": "HERO_03", "PALADIN": "HERO_04",
    "HUNTER": "HERO_05", "DRUID": "HERO_06", "WARLOCK": "HERO_07", "MAGE": "HERO_08",
    "PRIEST": "HERO_09", "DEMONHUNTER": "HERO_10", "DEATHKNIGHT": "HERO_11",
}
@lru_cache(maxsize=16384)
def _card_has_art(card_id: str) -> bool:
    return art_file(card_id).is_file()


class PageTurnZone(QPushButton):
    def __init__(self, direction: int, parent: QWidget) -> None:
        super().__init__(parent)
        self.direction = direction
        self.setObjectName("pageTurnZone")
        self.setAccessibleName("Page précédente" if direction < 0 else "Page suivante")
        self.setToolTip(self.accessibleName())
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFlat(True)
        self.setStyleSheet(
            "QPushButton#pageTurnZone, QPushButton#pageTurnZone:hover, "
            "QPushButton#pageTurnZone:pressed, QPushButton#pageTurnZone:disabled {"
            "background: transparent; border: 0; padding: 0; min-width: 0; min-height: 0; }"
        )
        cursor = QPixmap(64, 64)
        cursor.fill(Qt.GlobalColor.transparent)
        painter = QPainter(cursor)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        points = [(55, 10), (28, 10), (28, 1), (2, 32), (28, 63), (28, 54), (55, 54)]
        if direction > 0:
            points = [(63 - x, y) for x, y in points]
        arrow = QPainterPath()
        arrow.moveTo(*points[0])
        for point in points[1:]:
            arrow.lineTo(*point)
        arrow.closeSubpath()
        painter.setBrush(QColor("#f5e5c4"))
        painter.setPen(QPen(QColor("#3d2918"), 4))
        painter.drawPath(arrow)
        painter.setPen(QPen(QColor("#bd935b"), 1.5))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(arrow)
        painter.end()
        self.page_cursor = QCursor(cursor, 3 if direction < 0 else 61, 32)
        self.unsetCursor()

    def set_page_available(self, available: bool) -> None:
        self.setEnabled(available)
        if available:
            self.setCursor(self.page_cursor)
        else:
            self.unsetCursor()

def _playable(card: Card) -> bool:
    return card.type in {"MINION", "SPELL", "WEAPON", "LOCATION"} or (card.type == "HERO" and card.cost > 0)


class DeckbuilderView(QWidget):
    def __init__(self, database: Database) -> None:
        super().__init__()
        self.setObjectName("collectionView")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.db = database
        self.cards: dict[str, Card] = {}
        self.card_groups: dict[str, list[Card]] = {}
        self.group_for_card: dict[str, str] = {}
        self.preferred_styles: dict[str, str] = {}
        self.card_ids: list[str] = []
        self.deck_id: int | None = None
        self.show_all_classes = False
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
        self.tabs = QTabBar()
        self.tabs.setObjectName("classTabs")
        self.tabs.setUsesScrollButtons(True)
        self.tabs.setExpanding(False)
        self.tabs.setIconSize(QSize(54, 48))
        self.tabs.setFixedHeight(64)
        for key in CLASS_TAB_ORDER:
            name = CLASS_NAMES[key]
            index = self.tabs.addTab(class_tab_icon(key), "")
            self.tabs.setTabData(index, key)
            self.tabs.setTabToolTip(index, name)
        self.tabs.setCurrentIndex(CLASS_TAB_ORDER.index("NEUTRAL"))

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
        self.preview.style_changed.connect(self._set_preferred_style)
        browsing.addWidget(self.preview)
        collection = QVBoxLayout()
        browsing.addLayout(collection, 1)
        library.addLayout(browsing, 1)

        book = AlbumFrame()
        self.book = book
        book.setObjectName("collectionBook")
        book_layout = QVBoxLayout(book)
        book_layout.setContentsMargins(18, 13, 18, 13)
        book_layout.setSpacing(5)
        self.shelf_title = CollectionClassBanner()
        book_layout.addWidget(self.shelf_title)
        self.scroll = QScrollArea()
        self.scroll.setObjectName("collectionScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.viewport().setAcceptDrops(True)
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
        self.results = QLabel()
        self.results.setObjectName("collectionPages")
        pagination.addWidget(self.results, 1, Qt.AlignmentFlag.AlignCenter)
        book_layout.addLayout(pagination)
        self.previous_zone = PageTurnZone(-1, book)
        self.next_zone = PageTurnZone(1, book)
        self.previous_zone.clicked.connect(lambda: self._change_page(-1))
        self.next_zone.clicked.connect(lambda: self._change_page(1))
        self._position_page_zones()
        book.installEventFilter(self)
        collection.addWidget(book, 1)
        library.addLayout(self.cost_layout)
        library.addLayout(self.filters)
        self.collection_pages = QStackedWidget()
        self.collection_pages.addWidget(self.library)
        self.collection_pages.addWidget(self._build_class_picker())
        self.collection_pages.addWidget(self._build_hero_skins_page())
        self.collection_pages.addWidget(self._build_hero_class_page())
        self.collection_pages.addWidget(self._build_card_backs_page())
        center = QWidget()
        center_layout = QVBoxLayout(center)
        center_layout.setContentsMargins(0, 0, 0, 0)
        nav = QHBoxLayout()
        nav.addWidget(self.tabs, 1)
        self.hero_skins_tab = QPushButton("Héros")
        self.card_backs_tab = QPushButton("Dos de cartes")
        for button in (self.hero_skins_tab, self.card_backs_tab):
            button.setCheckable(True)
            button.setMinimumHeight(44)
            nav.addWidget(button)
        self.hero_skins_tab.clicked.connect(lambda: self._show_cosmetic_page(2))
        self.card_backs_tab.clicked.connect(lambda: self._show_cosmetic_page(4))
        center_layout.addLayout(nav)
        center_layout.addWidget(self.collection_pages, 1)
        root.addWidget(center, 1)
        self.library.installEventFilter(self)
        self.scroll.viewport().installEventFilter(self)
        root.addWidget(self._build_panel())
        self.deck_pages.currentChanged.connect(self._sync_card_interactions)
        self._sync_card_interactions(self.deck_pages.currentIndex())

        self.tabs.currentChanged.connect(self._collection_tab_changed)
        self.tabs.tabBarClicked.connect(self._collection_tab_clicked)
        self.rarity.currentIndexChanged.connect(self.apply_filters)
        self.costs.idClicked.connect(self.apply_filters)
        self.search.textChanged.connect(self.apply_filters)
        self._arrange_filters()
        self._refresh_saved()
        self._update_deck()

    def _build_panel(self) -> QFrame:
        panel = DeckDropPanel()
        self.deck_panel = panel
        panel.setObjectName("deckPanel")
        panel.card_dropped.connect(self._receive_card)
        panel.deck_card_dropped.connect(self._remove_one_card_id)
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
        self.deck_list = DeckCardListWidget()
        self.deck_list.setItemDelegate(DeckRowDelegate(self.deck_list))
        self.deck_list.setUniformItemSizes(True)
        self.deck_list.setMouseTracking(True)
        self.deck_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.deck_list.itemClicked.connect(self._preview_deck_card)
        self.deck_list.itemActivated.connect(self._preview_deck_card)
        self.deck_list.right_clicked.connect(self._remove_card)
        self.deck_list.card_dropped.connect(self._receive_card)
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

    def _build_hero_skins_page(self) -> QFrame:
        page = AlbumFrame()
        page.setObjectName("collectionHeroSkins")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(20, 18, 20, 18)
        title = QLabel("Héros par classe")
        title.setObjectName("heading")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)
        self.hero_classes_grid = QGridLayout()
        self.hero_classes_grid.setSpacing(14)
        self.hero_classes_grid.setAlignment(Qt.AlignmentFlag.AlignCenter)
        classes = [key for key, _, _ in CLASSES if key != "NEUTRAL"]
        rows = (classes[:4], classes[4:7], classes[7:])
        self.hero_class_tiles: dict[str, ClassPortrait] = {}
        for row, keys in enumerate(rows):
            for index, key in enumerate(keys):
                tile = ClassPortrait(key)
                tile.setFixedSize(150, 190)
                tile.clicked.connect(lambda _checked=False, selected=key: self._open_skin_class(selected))
                self.hero_class_tiles[key] = tile
                self.hero_classes_grid.addWidget(tile, row, (4 - len(keys)) + index * 2, 1, 2)
        layout.addLayout(self.hero_classes_grid, 1)
        return page

    def _build_hero_class_page(self) -> QFrame:
        page = AlbumFrame()
        page.setObjectName("collectionHeroClass")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(20, 18, 20, 18)
        self.skin_class_title = QLabel()
        self.skin_class_title.setObjectName("heading")
        self.skin_class_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.skin_class_title)
        actions = QHBoxLayout()
        self.skin_class_back = QPushButton("‹ Classes")
        self.skin_class_back.clicked.connect(lambda: self._show_cosmetic_page(2))
        actions.addWidget(self.skin_class_back, 0, Qt.AlignmentFlag.AlignLeft)
        actions.addStretch(1)
        layout.addLayout(actions)
        self.skin_grid_host = QWidget()
        self.skin_grid = QGridLayout(self.skin_grid_host)
        self.skin_grid.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
        self.skin_grid.setSpacing(12)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.skin_grid_host)
        layout.addWidget(scroll, 1)
        self.skin_class_selected = "MAGE"
        self.skin_buttons = QButtonGroup(self)
        self.skin_buttons.setExclusive(True)
        return page

    def _build_card_backs_page(self) -> QFrame:
        page = AlbumFrame()
        page.setObjectName("collectionCardBacks")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(20, 18, 20, 18)
        title = QLabel("Dos de cartes")
        title.setObjectName("heading")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)
        self.card_backs_grid_host = QWidget()
        self.card_backs_grid = QGridLayout(self.card_backs_grid_host)
        self.card_backs_grid.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.card_backs_grid.setSpacing(12)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.card_backs_grid_host)
        self.card_backs_scroll = scroll
        layout.addWidget(scroll, 1)
        self._refresh_card_backs()
        return page

    def _show_cosmetic_page(self, index: int) -> None:
        self.collection_pages.setCurrentIndex(index)
        self.hero_skins_tab.setChecked(index == 2)
        self.card_backs_tab.setChecked(index == 4)
        if index == 2:
            self._refresh_hero_overview()
        elif index == 4:
            self._refresh_card_backs()

    def _refresh_hero_overview(self) -> None:
        for hero_class, tile in self.hero_class_tiles.items():
            skin = self.db.get_setting(f"hero_skin.{hero_class}", "")
            card = self.db.get_card(skin) if skin else None
            picked = card.name if card else ("Héros de base" if skin else "Héros par défaut")
            tile.set_art_id(skin or hero_class)
            tile.setText(f"{CLASS_NAMES[hero_class]}\n{picked}")
            tile.setToolTip(f"{CLASS_NAMES[hero_class]} · {picked}")

    def _open_skin_class(self, hero_class: str) -> None:
        self.skin_class_selected = hero_class
        self.skin_class_title.setText(f"Héros · {CLASS_NAMES[hero_class]}")
        self.collection_pages.setCurrentIndex(3)
        self.hero_skins_tab.setChecked(True)
        self.card_backs_tab.setChecked(False)
        self._refresh_hero_skins()

    def _refresh_hero_skins(self, *_args) -> None:
        while self.skin_grid.count():
            item = self.skin_grid.takeAt(0)
            if item.widget():
                self.skin_buttons.removeButton(item.widget())
                item.widget().deleteLater()
        hero_class = self.skin_class_selected
        rows = [card for card in self.db.all_cards().values()
                if card.type == "HERO" and card.card_class == hero_class and card.card_set == "HERO_SKINS"]
        selected = self.db.get_setting(f"hero_skin.{hero_class}", "")
        ids = list(dict.fromkeys(card.id for card in sorted(rows, key=lambda card: card.name.casefold())))
        # Always expose the class's base portrait, even when it is not tagged as a skin.
        base_id = BASE_HERO_IDS.get(hero_class, "")
        if base_id not in ids:
            ids.insert(0, base_id)
        if selected and selected not in ids:
            selected = ""
        ids = [base_id, *( [selected] if selected and selected != base_id else [] ),
               *(card_id for card_id in ids if card_id not in {base_id, selected})]
        for position, card_id in enumerate(ids):
            button = ClassPortrait(hero_class)
            button.setFixedSize(150, 190)
            button.set_art_id(card_id)
            button.setChecked(card_id == selected or (not selected and card_id == base_id))
            card = self.db.get_card(card_id)
            button.setText(card.name if card else "Héros de base")
            button.setToolTip(button.text())
            self.skin_buttons.addButton(button)
            button.clicked.connect(lambda _checked=False, key=hero_class, value=card_id:
                                   self._choose_hero_skin(key, value))
            self.skin_grid.addWidget(button, position // 6, position % 6)

    def _choose_hero_skin(self, hero_class: str, card_id: str) -> None:
        self.db.set_setting(f"hero_skin.{hero_class}", card_id)
        self._refresh_hero_overview()
        self._refresh_hero_skins()

    def _refresh_card_backs(self) -> None:
        while self.card_backs_grid.count():
            item = self.card_backs_grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        try:
            entries = json.loads((DATA_DIR / "card-backs.json").read_text(encoding="utf-8"))
            if not isinstance(entries, list):
                entries = []
        except (OSError, ValueError):
            entries = []
        # The classic back is the built-in default if the API cache is not present yet.
        if not any(item.get("id") == 0 for item in entries if isinstance(item, dict)):
            entries.insert(0, {"id": 0, "name": "Classique"})
        selected = self.db.get_setting("card_back", "0") or "0"
        # A card back without a downloaded image cannot be selected or shown;
        # omit it from the gallery instead of spending space on an empty tile.
        valid = [
            item for item in entries
            if isinstance(item, dict)
            and isinstance(item.get("id"), int)
            and card_back_file(item["id"]).is_file()
            and card_back_file(item["id"]).stat().st_size > 8
        ]
        if not any(str(item["id"]) == selected for item in valid):
            selected = "0"
            self.db.set_setting("card_back", selected)
        favorite_id = self.db.get_setting("favorite_card_back", "")
        favorite_entry = next((item for item in valid if str(item["id"]) == favorite_id), None)
        if favorite_id and favorite_entry is None:
            self.db.set_setting("favorite_card_back", "")
        available_width = self.card_backs_scroll.viewport().width() or self.width()
        columns = max(3, min(7, (available_width - 64) // 184))
        ordered = ([favorite_entry] if favorite_entry else [])
        ordered.extend(item for item in sorted(valid, key=lambda item: int(item["id"]), reverse=True)
                       if str(item["id"]) != favorite_id)
        for position, entry in enumerate(ordered):
            back_id = entry["id"]
            name = "Classique" if back_id == 0 else str(entry.get("name") or f"Dos {back_id}")
            is_favorite = str(back_id) == favorite_id
            button = QToolButton()
            button.setText("Favori" if is_favorite else name)
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            button.setProperty("activeCardBack", str(back_id) == selected)
            button.setFixedSize(174, 238)
            button.setIconSize(QSize(144, 190))
            button.setToolTip(f"{name}{' · Favori' if is_favorite else ''}\n{entry.get('text', '')}")
            button.setIcon(QIcon(QPixmap(str(card_back_file(back_id)))))
            button.clicked.connect(lambda _checked=False, value=entry: self._open_card_back_detail(value))
            self.card_backs_grid.addWidget(button, position // columns, position % columns)

    def _open_card_back_detail(self, entry: dict) -> None:
        back_id = int(entry["id"])
        name = "Classique" if back_id == 0 else str(entry.get("name") or f"Dos {back_id}")
        favorite = self.db.get_setting("favorite_card_back", "") == str(back_id)
        dialog = QDialog(self)
        dialog.setObjectName("cardBackDetail")
        dialog.setWindowTitle(name)
        dialog.setFixedSize(460, 700)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(12)

        title = QLabel(name)
        title.setObjectName("cardBackDetailTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        image = QLabel()
        image.setObjectName("cardBackDetailImage")
        image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        image.setMinimumHeight(390)
        pixmap = QPixmap(str(card_back_file(back_id)))
        image.setPixmap(pixmap.scaled(
            QSize(270, 380), Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        ))
        layout.addWidget(image, 1)

        description = QLabel(str(entry.get("text") or ""))
        description.setObjectName("cardBackDetailDescription")
        description.setAlignment(Qt.AlignmentFlag.AlignCenter)
        description.setWordWrap(True)
        description.setMaximumHeight(76)
        layout.addWidget(description)

        favorite_button = QPushButton(
            "Dos de carte favori ✓" if favorite else "Dos de carte favori"
        )
        favorite_button.setObjectName("cardBackFavorite")
        favorite_button.setMinimumHeight(44)
        favorite_button.setEnabled(not favorite)

        def set_favorite() -> None:
            self._set_favorite_card_back(back_id)
            dialog.accept()

        favorite_button.clicked.connect(set_favorite)
        layout.addWidget(favorite_button)
        close_button = QPushButton("Fermer")
        close_button.clicked.connect(dialog.reject)
        layout.addWidget(close_button)
        dialog.exec()

    def _set_favorite_card_back(self, back_id: int) -> None:
        value = str(back_id)
        self.db.set_setting("favorite_card_back", value)
        # This is the setting sent to the opponent and read by solo matches.
        self.db.set_setting("card_back", value)
        self._refresh_card_backs()

    def reload_collection(self) -> None:
        _card_has_art.cache_clear()
        self._refresh_saved()
        self.cards = {
            card.id: card for card in self.db.all_cards().values() if _playable(card)
        }
        grouped: dict[str, list[Card]] = defaultdict(list)
        self.group_for_card = {}
        for card in self.cards.values():
            group = card_group_id(card)
            grouped[group].append(card)
            self.group_for_card[card.id] = group
        self.card_groups = {
            group: sorted(variants, key=lambda card: (card.card_set.casefold(), card.id))
            for group, variants in grouped.items()
        }
        self.preferred_styles = {}
        for group, variants in self.card_groups.items():
            configured = self.db.get_setting(f"preferred_card_style.{group}")
            configured_card = next((card for card in variants if card.id == configured), None)
            available = next((card for card in variants if _card_has_art(card.id)), None)
            self.preferred_styles[group] = (
                configured_card.id if configured_card and _card_has_art(configured_card.id)
                else available.id if available else variants[0].id
            )
        self._set_class_tabs_restricted(None)
        self._refresh_hero_skins()
        self._refresh_card_backs()
        self.show_all_classes = True
        self.apply_filters()
        self._update_deck()

    def _collection_tab_changed(self, _index: int) -> None:
        self.collection_pages.setCurrentIndex(0)
        self.hero_skins_tab.setChecked(False)
        self.card_backs_tab.setChecked(False)
        self.show_all_classes = False
        self.apply_filters()

    def _collection_tab_clicked(self, _index: int) -> None:
        self.collection_pages.setCurrentIndex(0)
        self.hero_skins_tab.setChecked(False)
        self.card_backs_tab.setChecked(False)
        self.show_all_classes = False
        self.apply_filters()

    def apply_filters(self) -> None:
        tab = self.tabs.tabData(self.tabs.currentIndex())
        self.shelf_title.set_class("ALL" if self.show_all_classes else tab)
        rarity = self.rarity.currentData()
        mana = self.costs.checkedId() - 1
        query = self.search.text().strip().casefold()

        def matches(card: Card) -> bool:
            classes = card.classes or [card.card_class]
            return (
                (self.show_all_classes or tab is None or tab in classes)
                and (rarity is None or card.rarity == rarity)
                and (mana < 0 or min(card.cost, 7) == mana)
                and (not query or query in card.name.casefold() or query in plain_text(card.text).casefold())
            )

        self.filtered = sorted(
            (self._preferred_card(group) for group in self.card_groups if matches(self._preferred_card(group))),
            key=lambda card: (card.cost, card.name.casefold(), card.id),
        )
        self.page = 0
        self._render_page(reset_scroll=True)

    def eventFilter(self, watched, event) -> bool:
        if watched is self.scroll.viewport():
            mime = event.mimeData() if hasattr(event, "mimeData") else None
            if event.type() in (QEvent.Type.DragEnter, QEvent.Type.DragMove) and mime is not None:
                if mime.hasFormat(DECK_CARD_MIME):
                    event.setDropAction(Qt.DropAction.MoveAction)
                    event.accept()
                    return True
            elif event.type() == QEvent.Type.Drop and mime is not None and mime.hasFormat(DECK_CARD_MIME):
                raw = bytes(mime.data(DECK_CARD_MIME))
                try:
                    card_id = raw.decode("utf-8")
                except UnicodeDecodeError:
                    event.ignore()
                    return True
                self._remove_one_card_id(card_id)
                event.setDropAction(Qt.DropAction.MoveAction)
                event.accept()
                return True
        if event.type() == QEvent.Type.Resize:
            if watched is self.book:
                self._position_page_zones()
            elif watched in (self.library, self.scroll.viewport()):
                self.reflow_timer.start(0)
        return super().eventFilter(watched, event)

    def _position_page_zones(self) -> None:
        height = max(0, self.book.height() - 8)
        if height <= 0:
            return
        zone_width = 44
        self.previous_zone.setGeometry(4, 4, zone_width, height)
        self.next_zone.setGeometry(self.book.width() - zone_width - 4, 4, zone_width, height)
        self.previous_zone.raise_()
        self.next_zone.raise_()

    def _grid_capacity(self) -> tuple[int, int, QSize]:
        viewport = self.scroll.viewport()
        margins = self.grid.contentsMargins()
        tile = QSize(240, 336)
        horizontal = self.grid.horizontalSpacing()
        vertical = self.grid.verticalSpacing()
        width = viewport.width() - margins.left() - margins.right()
        height = viewport.height() - margins.top() - margins.bottom()
        min_card_width = 175
        min_stack_height = 238
        columns = min(6, max(1, (width + horizontal) // (min_card_width + horizontal)))
        rows = max(1, min(3, (height + vertical) // (min_stack_height + vertical)))
        cell = QSize(max(78, (width + horizontal) // columns - horizontal),
                     max(110, (height + vertical) // rows - vertical - 18))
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
        group = self.group_for_card.get(card.id, card_group_id(card))
        variants = self.card_groups.get(group, [card])
        selected = self._preferred_card(group)
        available_styles = [variant for variant in variants if _card_has_art(variant.id)]
        self.preview.show_card(selected, available_styles or variants, selected.id)

    def _preferred_card(self, group: str) -> Card:
        preferred = self.preferred_styles.get(group)
        variants = self.card_groups[group]
        selected = next((card for card in variants if card.id == preferred), None)
        if selected is not None and _card_has_art(selected.id):
            return selected
        return next((card for card in variants if _card_has_art(card.id)), selected or variants[0])

    def _set_preferred_style(self, card_id: str) -> None:
        group = self.group_for_card.get(card_id)
        if group is None:
            return
        self.preferred_styles[group] = card_id
        self.db.set_setting(f"preferred_card_style.{group}", card_id)
        self.card_ids = [card_id if self.group_for_card.get(existing) == group else existing
                         for existing in self.card_ids]
        card = self.cards[card_id]
        self.preview.show_card(card, self.card_groups[group], card_id)
        self._render_page()
        self._update_deck()

    def _preview_deck_card(self, item: QListWidgetItem) -> None:
        card = self.cards.get(item.data(Qt.ItemDataRole.UserRole))
        if card is not None:
            self._show_preview(card)

    def _receive_card(self, card_id: str) -> None:
        if self.deck_pages.currentIndex() != 1:
            return
        card = self.cards.get(card_id)
        if card is not None:
            self.add_card(card)

    def _sync_card_interactions(self, page: int) -> None:
        enabled = page == 1
        if hasattr(self, "deck_panel"):
            self.deck_panel.set_deck_interactions_enabled(enabled)
        for index in range(self.grid.count()):
            widget = self.grid.itemAt(index).widget()
            tile = getattr(widget, "card_tile", None)
            if tile is not None:
                tile.set_deck_interactions_enabled(enabled)

    def _change_page(self, delta: int) -> None:
        page_count = (len(self.filtered) + self.page_size - 1) // self.page_size if self.page_size else 0
        if not 0 <= self.page + delta < page_count:
            return
        self.page += delta
        self._render_page(reset_scroll=True)

    def _render_page(self, reset_scroll: bool = False) -> None:
        while self.grid.count():
            widget = self.grid.takeAt(0).widget()
            widget.hide()
            widget.deleteLater()
        start = self.page * self.page_size
        visible = self.filtered[start:start + self.page_size]
        entries = Counter(self.group_for_card.get(card_id, card_id) for card_id in self.card_ids)
        for row in range(self.grid.rowCount()):
            self.grid.setRowMinimumHeight(row, 0)
        for index, card in enumerate(visible):
            tile = DeckSourceCard(card, self.card_size)
            group = self.group_for_card[card.id]
            variants = self.card_groups[group]
            try:
                catalog_card(card)
            except ValueError as exc:
                tile.set_unsupported_effect(str(exc))
            tile.set_deck_quantity(entries[group], card_group_limit(variants))
            tile.set_deck_interactions_enabled(self.deck_pages.currentIndex() == 1)
            tooltip = tile.toolTip()
            if len(variants) > 1:
                tooltip = f"{tooltip}\n{card.name} · {len(variants)} impressions identiques, styles sélectionnables"
            tile.setToolTip(tooltip)
            tile.clicked.connect(lambda _checked=False, entry=card: self._show_preview(entry))
            tile.right_clicked.connect(self._receive_card)
            tile.deck_card_dropped.connect(self._remove_one_card_id)
            row, column = divmod(index, self.columns)
            stack = CardStackWidget(tile, len(variants))
            self.grid.addWidget(stack, row, column)
            self.grid.setRowMinimumHeight(row, stack.height())
        if visible:
            pages = (len(self.filtered) + self.page_size - 1) // self.page_size
            self.results.setText(f"Page {self.page + 1} / {pages} · {len(self.filtered)} cartes")
        else:
            self.results.setText("Aucune carte")
        self.previous_zone.set_page_available(self.page > 0)
        self.next_zone.set_page_available(start + self.page_size < len(self.filtered))
        if reset_scroll:
            self.scroll.verticalScrollBar().setValue(0)

    @staticmethod
    def _compatible(card: Card, hero_class: str) -> bool:
        return hero_class in card.classes if card.classes else card.allows_class(hero_class)

    def _validate(self, card_ids: list[str], full: bool = False) -> str:
        if len(card_ids) > MAX_DECK or (full and len(card_ids) != MAX_DECK):
            return f"Le deck doit contenir {MAX_DECK} cartes pour être enregistré."
        grouped_counts = Counter()
        for card_id in card_ids:
            card = self.cards.get(card_id)
            if card is None:
                return f"Carte indisponible dans la collection : {card_id}"
            if not self._compatible(card, self.hero_class):
                return f"{card.name} ne correspond pas à la classe du deck."
            grouped_counts[self.group_for_card.get(card_id, card_group_id(card))] += 1
        for group, count in grouped_counts.items():
            card = self._preferred_card(group) if group in self.card_groups else self.cards[card_ids[0]]
            if count > card_group_limit(self.card_groups.get(group, [card])):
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
        self._set_class_tabs_restricted(selected)
        for index in range(self.tabs.count()):
            if self.tabs.tabData(index) == selected:
                self.tabs.setCurrentIndex(index)
                break
        self.status.clear()
        self._update_deck()
        self.apply_filters()

    def _remove_selected_card(self) -> None:
        item = self.deck_list.currentItem()
        if item is not None:
            self._remove_card(item)

    def _remove_card(self, item: QListWidgetItem) -> None:
        group = item.data(GROUP_ROLE)
        if group is None:
            self.card_ids.remove(item.data(Qt.ItemDataRole.UserRole))
        else:
            index = next((index for index in range(len(self.card_ids) - 1, -1, -1)
                          if self.group_for_card.get(self.card_ids[index]) == group), None)
            if index is not None:
                self.card_ids.pop(index)
        self.status.clear()
        self._update_deck()

    def _remove_one_card_id(self, card_id: str) -> None:
        group = self.group_for_card.get(card_id, card_id)
        index = next((index for index in range(len(self.card_ids) - 1, -1, -1)
                      if self.group_for_card.get(self.card_ids[index], self.card_ids[index]) == group), None)
        if index is None:
            return
        self.card_ids.pop(index)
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
        entries = Counter(self.group_for_card.get(card_id, card_id) for card_id in self.card_ids)
        def sort_group(entry):
            group = entry[0]
            if group in self.card_groups:
                return self._deck_sort_key(self._preferred_card(group).id)
            return (99, group)

        for group, quantity in sorted(entries.items(), key=sort_group):
            card = self._preferred_card(group) if group in self.card_groups else self.cards.get(group)
            card_id = card.id if card else group
            name = card.name if card else card_id
            item = QListWidgetItem(f"{name}, {quantity} exemplaire(s)")
            item.setData(Qt.ItemDataRole.UserRole, card_id)
            item.setData(GROUP_ROLE, group)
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
            tile = self.grid.itemAt(index).widget().card_tile
            group = self.group_for_card[tile.card_id]
            tile.set_deck_quantity(entries[group], card_group_limit(self.card_groups[group]))
        duplicate_error = self._validate(self.card_ids)
        if duplicate_error.startswith("Limite d'exemplaires"):
            self.status.setText(duplicate_error)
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
        self.show_collection_overview()
        self._refresh_saved()
        self.deck_pages.setCurrentIndex(0)

    def show_collection_overview(self) -> None:
        """Leave a class-deck view and restore the complete collection browser."""
        self._set_class_tabs_restricted(None)
        self.collection_pages.setCurrentIndex(0)
        self.hero_skins_tab.setChecked(False)
        self.card_backs_tab.setChecked(False)
        self.show_all_classes = True
        self.apply_filters()

    def _set_class_tabs_restricted(self, hero_class: str | None) -> None:
        allowed = {hero_class, "NEUTRAL"} if hero_class else set(CLASS_TAB_ORDER)
        current = self.tabs.tabData(self.tabs.currentIndex())
        selected = current if current in allowed else (hero_class or next(iter(CLASS_TAB_ORDER)))
        blocked = self.tabs.blockSignals(True)
        while self.tabs.count():
            self.tabs.removeTab(0)
        for key in CLASS_TAB_ORDER:
            if key not in allowed:
                continue
            index = self.tabs.addTab(class_tab_icon(key), "")
            self.tabs.setTabData(index, key)
            self.tabs.setTabToolTip(index, CLASS_NAMES[key])
            if key == selected:
                self.tabs.setCurrentIndex(index)
        self.tabs.blockSignals(blocked)
        self.tabs.updateGeometry()
        self.tabs.update()

    def _choose_hero(self) -> None:
        if not self.confirm_discard():
            return
        self.pending_hero = None
        self.hero_skins_tab.setChecked(False)
        self.card_backs_tab.setChecked(False)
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
        self._load_editor(deck, deck.hero_class if deck else "MAGE", show_all_classes=deck is None)

    def _load_editor(self, deck: Deck | None, hero_class: str, *, show_all_classes: bool = False) -> None:
        self.deck_id = deck.id if deck else None
        self.card_ids = list(deck.card_ids) if deck else []
        self.hero_class = hero_class
        self.show_all_classes = show_all_classes
        self.hero.setCurrentIndex(self.hero.findData(self.hero_class))
        self.hero.setVisible(deck is None)
        self.name.setText(deck.name if deck else f"Deck {CLASS_NAMES.get(hero_class, hero_class)}")
        self.baseline = self._snapshot()
        self.status.clear()
        self._refresh_saved()
        self._update_deck()
        self.deck_pages.setCurrentIndex(1)
        self._set_class_tabs_restricted(None if show_all_classes else hero_class)
        for index in range(self.tabs.count()):
            if self.tabs.tabData(index) == hero_class:
                self.tabs.setCurrentIndex(index)
                break
        self.apply_filters()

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
