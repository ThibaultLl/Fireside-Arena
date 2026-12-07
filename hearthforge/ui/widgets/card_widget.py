"""Tuile de collection avec aperçu du rendu en cache."""

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QBitmap, QIcon, QPixmap, QRegion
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
    alpha_mask = image.toImage().createAlphaMask()
    if alpha_mask.isNull():
        return image
    region = QRegion(QBitmap.fromImage(alpha_mask))
    # Some catalog PNGs have stray opaque pixels along the canvas edge. A
    # plain bounding box includes those pixels (VAC_916, for example, expands
    # to the full right and bottom edges), shrinking the actual card when the
    # whole image is fitted into a tile. Find the bounds of substantial rows
    # and columns so isolated marks do not affect the card dimensions.
    row_coverage = [0] * image.height()
    column_coverage = [0] * image.width()
    for rect in region:
        for y in range(rect.y(), rect.y() + rect.height()):
            row_coverage[y] += rect.width()
        for x in range(rect.x(), rect.x() + rect.width()):
            column_coverage[x] += rect.height()
    row_threshold = max(24, image.width() // 12)
    column_threshold = max(24, image.height() // 12)
    rows = [index for index, coverage in enumerate(row_coverage) if coverage >= row_threshold]
    columns = [index for index, coverage in enumerate(column_coverage) if coverage >= column_threshold]
    if not rows or not columns:
        return image
    bounds = QRegion(
        columns[0], rows[0], columns[-1] - columns[0] + 1, rows[-1] - rows[0] + 1
    ).boundingRect()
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
