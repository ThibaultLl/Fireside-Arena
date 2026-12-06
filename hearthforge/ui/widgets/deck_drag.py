"""Source et zone de dépôt pour le constructeur de decks."""

from PySide6.QtCore import QMimeData, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QDrag, QIcon, QPainter, QPen
from PySide6.QtWidgets import QApplication, QFrame

from hearthforge.core.models import Card
from hearthforge.ui.widgets.card_widget import CardWidget, trim_card_art

CARD_MIME = "application/x-hearthforge-card-id"


class DeckSourceCard(CardWidget):
    icon_size = QSize(125, 174)
    hover_icon_size = QSize(130, 182)

    def __init__(self, card: Card, size: QSize | None = None) -> None:
        if size is not None:
            self.tile_size = size
            self.icon_size = size - QSize(5, 8)
            self.hover_icon_size = size
        super().__init__(card)
        self.setStyleSheet(
            "QPushButton, QPushButton:hover, QPushButton:pressed {"
            "background: transparent; border: 0; padding: 0; }"
        )
        self.art = trim_card_art(self.art)
        if not self.art.isNull():
            self.setIcon(QIcon(self.art))
        else:
            self.setStyleSheet(
                "QPushButton { background: #29383a; color: #f4e3c6; border: 1px solid #9c835c;"
                "border-radius: 9px; padding: 3px; }"
                "QPushButton:hover { border: 2px solid #e6c891; }"
            )
        self.card_id = card.id
        self.press_position = None
        self.deck_quantity = ""

    def set_deck_quantity(self, quantity: int, limit: int) -> None:
        self.deck_quantity = f"{quantity}/{limit}" if quantity else ""
        self.update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self.deck_quantity:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            badge = QRectF(self.width() - 46, self.height() - 22, 43, 19)
            painter.setBrush(QColor("#243736"))
            painter.setPen(QPen(QColor("#d2b680")))
            painter.drawRoundedRect(badge, 5, 5)
            painter.setPen(QColor("#fff0d2"))
            painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, self.deck_quantity)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.press_position = event.position().toPoint()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        position = self.press_position
        if (
            position is None or not event.buttons() & Qt.MouseButton.LeftButton
            or (position - event.position().toPoint()).manhattanLength() < QApplication.startDragDistance()
        ):
            super().mouseMoveEvent(event)
            return
        self.press_position = None
        self.setDown(False)
        drag = QDrag(self)
        payload = QMimeData()
        payload.setData(CARD_MIME, self.card_id.encode("utf-8"))
        drag.setMimeData(payload)
        if not self.art.isNull():
            image = self.art.scaled(QSize(85, 123), Qt.AspectRatioMode.KeepAspectRatio,
                                    Qt.TransformationMode.SmoothTransformation)
            drag.setPixmap(image)
            drag.setHotSpot(image.rect().center())
        drag.exec(Qt.DropAction.CopyAction)

    def mouseReleaseEvent(self, event) -> None:
        self.press_position = None
        super().mouseReleaseEvent(event)

class DeckDropPanel(QFrame):
    card_dropped = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setAcceptDrops(True)

    def _highlight(self, active: bool) -> None:
        if self.property("dropActive") != active:
            self.setProperty("dropActive", active)
            self.style().unpolish(self)
            self.style().polish(self)
            self.update()

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasFormat(CARD_MIME):
            self._highlight(True)
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
        else:
            event.ignore()

    def dragLeaveEvent(self, event) -> None:
        self._highlight(False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event) -> None:
        self._highlight(False)
        raw = bytes(event.mimeData().data(CARD_MIME))
        if not 1 <= len(raw) <= 128:
            event.ignore()
            return
        try:
            card_id = raw.decode("utf-8")
        except UnicodeDecodeError:
            event.ignore()
            return
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()
        self.card_dropped.emit(card_id)
