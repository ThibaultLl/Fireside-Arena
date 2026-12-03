"""Tuile de collection avec aperçu du rendu en cache."""

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import QPushButton

from hearthforge.core.database import art_file
from hearthforge.core.models import Card, RARITY_COLORS, RARITY_NAMES, plain_text


class CardWidget(QPushButton):
    def __init__(self, card: Card) -> None:
        super().__init__()
        self.setFixedSize(130, 182)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        rarity = RARITY_NAMES.get(card.rarity, card.rarity)
        stats = ""
        if card.attack is not None:
            stats = f" · {card.attack} ATQ"
        if card.health is not None:
            stats += f" · {card.health} PV" if card.type != "WEAPON" else f" · {card.health} DUR"
        description = plain_text(card.text)
        self.setAccessibleName(f"{card.name}, {card.cost} mana, {rarity}{stats}")
        self.setToolTip(f"{self.accessibleName()}\n{description}")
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
            self.setIconSize(QSize(110, 156))

    def enterEvent(self, event) -> None:
        self.setIconSize(QSize(122, 176))
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self.setIconSize(QSize(110, 156))
        super().leaveEvent(event)
