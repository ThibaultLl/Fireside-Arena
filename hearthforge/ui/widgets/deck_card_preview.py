"""Aperçu de carte fixé à gauche de la collection."""

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

from hearthforge.core.database import art_file
from hearthforge.core.models import RARITY_NAMES, Card, plain_text
from hearthforge.ui.widgets.card_widget import CARD_TYPES, trim_card_art


class DeckCardPreview(QFrame):
    add_requested = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("deckPreview")
        self.setFixedWidth(208)
        self.card_art = QPixmap()
        self.card_id = ""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        header = QHBoxLayout()
        title = QLabel("Aperçu")
        title.setObjectName("section")
        header.addWidget(title, 1)
        self.close_button = QPushButton("×")
        self.close_button.setAccessibleName("Fermer l’aperçu")
        self.close_button.setToolTip("Fermer l’aperçu")
        self.close_button.setFixedSize(30, 30)
        self.close_button.clicked.connect(self.hide)
        header.addWidget(self.close_button)
        layout.addLayout(header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        detail = QWidget()
        content = QVBoxLayout(detail)
        content.setContentsMargins(0, 0, 0, 0)
        self.name = self._label()
        self.name.setObjectName("previewName")
        content.addWidget(self.name)
        self.image = self._label()
        self.image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        content.addWidget(self.image)
        self.stats = self._label()
        self.stats.setObjectName("hint")
        content.addWidget(self.stats)
        self.rules = self._label()
        self.rules.setObjectName("previewRules")
        self.rules.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        content.addWidget(self.rules)
        content.addStretch()
        scroll.setWidget(detail)
        layout.addWidget(scroll, 1)
        add = QPushButton("Ajouter au deck")
        add.clicked.connect(lambda: self.add_requested.emit(self.card_id))
        layout.addWidget(add)
        self.hide()

    @staticmethod
    def _label() -> QLabel:
        label = QLabel()
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setWordWrap(True)
        return label

    def fit_to_builder(self, width: int) -> None:
        # Keep the one-column catalogue usable at the application's minimum size.
        preview_width = min(390, max(208, 208 + (width - 810) // 3))
        if self.width() != preview_width:
            self.setFixedWidth(preview_width)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._scale_art()

    def _scale_art(self) -> None:
        if self.card_art.isNull():
            return
        max_height = min(560, max(230, int(self.height() * .70)))
        image = self.card_art.scaled(
            QSize(self.width() - 34, max_height), Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.image.setPixmap(image)
        self.image.setFixedHeight(image.height() + 8)

    def show_card(self, card: Card) -> None:
        self.card_id = card.id
        self.name.setText(card.name)
        self.image.setAccessibleName(card.name)
        self.card_art = trim_card_art(QPixmap(str(art_file(card.id))))
        if self.card_art.isNull():
            self.image.clear()
            self.image.setText("Illustration indisponible")
            self.image.setFixedHeight(125)
        else:
            self._scale_art()
        traits = [CARD_TYPES.get(card.type, card.type), f"{card.cost} mana",
                  RARITY_NAMES.get(card.rarity, card.rarity)]
        if card.attack is not None:
            traits.append(f"{card.attack} ATQ")
        if card.health is not None:
            stat = "durabilité" if card.type in {"WEAPON", "LOCATION"} else "PV"
            traits.append(f"{card.health} {stat}")
        self.stats.setText(" · ".join(traits))
        self.rules.setText(plain_text(card.text))
        self.show()
