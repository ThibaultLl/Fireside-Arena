"""Tuile de collection avec aperçu du rendu en cache."""

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QPixmap, QRegion
from PySide6.QtWidgets import QPushButton

from hearthforge.core.database import art_file
from hearthforge.core.models import Card, RARITY_COLORS, RARITY_NAMES, plain_text
from hearthforge.ui.widgets.card_details import detail_tooltip


CARD_TYPES = {
    "MINION": "Serviteur", "SPELL": "Sort", "WEAPON": "Arme", "HERO": "Héros",
    "LOCATION": "Lieu", "HERO_POWER": "Pouvoir héroïque",
}


def trim_card_art(image: QPixmap) -> QPixmap:
    if image.isNull():
        return image
    mask = image.mask()
    if mask.isNull():
        return image
    bounds = QRegion(mask).boundingRect()
    if bounds.isEmpty():
        return image
    return image.copy(bounds.adjusted(-4, -4, 4, 4).intersected(image.rect()))


class CardWidget(QPushButton):
    tile_size = QSize(130, 182)
    icon_size = QSize(110, 156)
    hover_icon_size = QSize(122, 176)

    def __init__(self, card: Card) -> None:
        super().__init__()
        self.setFixedSize(self.tile_size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        rarity = RARITY_NAMES.get(card.rarity, card.rarity)
        stats = ""
        if card.attack is not None:
            stats = f" · {card.attack} ATQ"
        if card.health is not None:
            stats += f" · {card.health} PV" if card.type not in {"WEAPON", "LOCATION"} else f" · {card.health} DUR"
        description = plain_text(card.text)
        self.setAccessibleName(f"{card.name}, {card.cost} mana, {rarity}{stats}")
        category = CARD_TYPES.get(card.type, card.type)
        self.setToolTip(detail_tooltip(card.name, f"{category} / {card.cost} mana / {rarity}{stats}", description))
        border = RARITY_COLORS.get(card.rarity, "#334155")
        if card.rarity not in {"EPIC", "LEGENDARY"}:
            border = "#334155"
        self.setStyleSheet(
            f"QPushButton {{ border: 1px solid {border}; padding: 0; }}"
            "QPushButton:hover { border: 2px solid #fbbf24; }"
        )
        self.art = QPixmap(str(art_file(card.id)))
        if self.art.isNull():
            name = self.fontMetrics().elidedText(card.name, Qt.TextElideMode.ElideRight, 116)
            self.setText(f"◆ {card.cost}\n\n{name}\n{rarity}\n{stats.removeprefix(' · ')}")
        else:
            self.setIcon(QIcon(self.art))
            self.setIconSize(self.icon_size)

    def enterEvent(self, event) -> None:
        self.setIconSize(self.hover_icon_size)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self.setIconSize(self.icon_size)
        super().leaveEvent(event)
