"""Source et zone de dépôt pour le constructeur de decks."""

from PySide6.QtCore import QMimeData, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QDrag, QIcon, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QApplication, QFrame, QListWidget, QWidget

from hearthforge.core.models import Card
from hearthforge.ui.widgets.card_widget import CardWidget, trim_card_art

CARD_MIME = "application/x-hearthforge-card-id"
DECK_CARD_MIME = "application/x-hearthforge-deck-card-id"


class DeckSourceCard(CardWidget):
    right_clicked = Signal(str)
    deck_card_dropped = Signal(str)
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
            display_art = self.art.scaled(
                self.icon_size,
                Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self.setIcon(QIcon(display_art))
        else:
            self.setStyleSheet(
                "QPushButton { background: #29383a; color: #f4e3c6; border: 1px solid #9c835c;"
                "border-radius: 9px; padding: 3px; }"
                "QPushButton:hover { border: 2px solid #e6c891; }"
            )
        self.card_id = card.id
        self.deck_interactions_enabled = False
        self.setAcceptDrops(False)
        self.press_position = None
        self.drag_started = False
        self.deck_quantity = ""
        self.unsupported_effect = ""

    def set_unsupported_effect(self, reason: str) -> None:
        self.unsupported_effect = reason
        if reason:
            self.setToolTip(
                f"<b style='color:#ef4444'>Effet non pris en charge par le moteur</b><br>"
                f"{reason}"
            )
        self.update()

    def set_deck_quantity(self, quantity: int, limit: int) -> None:
        self.deck_quantity = f"{quantity}/{limit}" if quantity else ""
        self.update()

    def set_deck_interactions_enabled(self, enabled: bool) -> None:
        self.deck_interactions_enabled = enabled
        self.setAcceptDrops(enabled)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self.unsupported_effect:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            # Red sticker pinned to the card's right edge.
            diameter = max(17, min(22, self.width() // 6))
            badge = QRectF(self.width() - diameter - 2, self.height() // 2 - diameter / 2,
                           diameter, diameter)
            painter.setPen(QPen(QColor("#ffe0d8"), 1.5))
            painter.setBrush(QColor("#cf2838"))
            painter.drawEllipse(badge)
            painter.setPen(QColor("#fff7f2"))
            font = painter.font()
            font.setBold(True)
            font.setPixelSize(max(11, diameter - 8))
            painter.setFont(font)
            painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, "!")
            painter.end()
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
        if event.button() == Qt.MouseButton.RightButton:
            if self.deck_interactions_enabled:
                self.right_clicked.emit(self.card_id)
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self.press_position = event.position().toPoint()
            self.drag_started = False
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        origin = self.press_position
        if (
            not self.deck_interactions_enabled or origin is None
            or not event.buttons() & Qt.MouseButton.LeftButton
            or (origin - event.position().toPoint()).manhattanLength() < QApplication.startDragDistance()
        ):
            super().mouseMoveEvent(event)
            return
        self.press_position = None
        self.drag_started = True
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
        if self.drag_started:
            self.drag_started = False
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasFormat(DECK_CARD_MIME):
            event.setDropAction(Qt.DropAction.MoveAction)
            event.accept()
        else:
            event.ignore()

    def dropEvent(self, event) -> None:
        if not event.mimeData().hasFormat(DECK_CARD_MIME):
            event.ignore()
            return
        raw = bytes(event.mimeData().data(DECK_CARD_MIME))
        try:
            card_id = raw.decode("utf-8")
        except UnicodeDecodeError:
            event.ignore()
            return
        event.setDropAction(Qt.DropAction.MoveAction)
        event.accept()
        self.deck_card_dropped.emit(card_id)


class CardStackWidget(QWidget):
    """One card face with its print count directly underneath."""

    def __init__(self, card_tile: DeckSourceCard, print_count: int) -> None:
        super().__init__()
        self.card_tile = card_tile
        card_tile.setParent(self)
        card_tile.move(0, 0)
        self.count = StackCountBadge(print_count)
        self.count.setObjectName("stackCount")
        self.count.setParent(self)
        self.count.move((card_tile.width() - self.count.width()) // 2, card_tile.height() - 8)
        self.setFixedSize(card_tile.width(), card_tile.height() + 18)


class StackCountBadge(QWidget):
    def __init__(self, count: int) -> None:
        super().__init__()
        self.count = count
        self.setAccessibleName(f"{count} cartes dans la pile")
        self.setFixedSize(78, 26)
        self.setVisible(count > 1)

    def paintEvent(self, event) -> None:
        if self.count < 2:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        outer = QPainterPath()
        outer.moveTo(5, 1)
        outer.lineTo(self.width() - 5, 1)
        outer.lineTo(self.width() - 2, 6)
        outer.lineTo(self.width() - 8, self.height() - 5)
        outer.lineTo(self.width() / 2, self.height() - 1)
        outer.lineTo(8, self.height() - 5)
        outer.lineTo(2, 6)
        outer.closeSubpath()
        painter.setBrush(QColor("#795a35"))
        painter.setPen(QPen(QColor("#d2b37c"), 1.4))
        painter.drawPath(outer)
        inner = outer.toFillPolygon().boundingRect().adjusted(3, 2, -3, -4)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor("#ad8b59"), .8))
        painter.drawRoundedRect(inner, 3, 3)
        painter.setPen(QColor("#f1dfb8"))
        font = painter.font()
        font.setFamily("Georgia")
        font.setBold(True)
        font.setPixelSize(16)
        painter.setFont(font)
        painter.drawText(self.rect().adjusted(0, -1, 0, -2), int(Qt.AlignmentFlag.AlignCenter), f"x{self.count}")
        painter.end()


class DeckCardListWidget(QListWidget):
    """Deck list that exports one selected card as a move drag."""

    right_clicked = Signal(object)
    card_dropped = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.viewport().setAcceptDrops(True)

    def startDrag(self, supported_actions) -> None:
        item = self.currentItem()
        if item is None:
            return
        card_id = item.data(Qt.ItemDataRole.UserRole)
        if not card_id:
            return
        drag = QDrag(self)
        payload = QMimeData()
        payload.setData(DECK_CARD_MIME, str(card_id).encode("utf-8"))
        drag.setMimeData(payload)
        drag.exec(Qt.DropAction.MoveAction)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.RightButton:
            item = self.itemAt(event.position().toPoint())
            if item is not None:
                self.setCurrentItem(item)
                self.right_clicked.emit(item)
                event.accept()
                return
        super().mousePressEvent(event)

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasFormat(CARD_MIME):
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:
        self.dragEnterEvent(event)

    def dropEvent(self, event) -> None:
        if not event.mimeData().hasFormat(CARD_MIME):
            event.ignore()
            return
        raw = bytes(event.mimeData().data(CARD_MIME))
        try:
            card_id = raw.decode("utf-8")
        except UnicodeDecodeError:
            event.ignore()
            return
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()
        self.card_dropped.emit(card_id)

class DeckDropPanel(QFrame):
    card_dropped = Signal(str)
    deck_card_dropped = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.deck_interactions_enabled = False
        self.setAcceptDrops(False)

    def set_deck_interactions_enabled(self, enabled: bool) -> None:
        self.deck_interactions_enabled = enabled
        self.setAcceptDrops(enabled)

    def _highlight(self, active: bool) -> None:
        if self.property("dropActive") != active:
            self.setProperty("dropActive", active)
            self.style().unpolish(self)
            self.style().polish(self)
            self.update()

    def dragEnterEvent(self, event) -> None:
        if not self.deck_interactions_enabled:
            event.ignore()
            return
        if event.mimeData().hasFormat(DECK_CARD_MIME):
            self._highlight(True)
            event.setDropAction(Qt.DropAction.MoveAction)
            event.accept()
        elif event.mimeData().hasFormat(CARD_MIME):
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
        from_deck = event.mimeData().hasFormat(DECK_CARD_MIME)
        mime_type = DECK_CARD_MIME if from_deck else CARD_MIME
        raw = bytes(event.mimeData().data(mime_type))
        if not 1 <= len(raw) <= 128:
            event.ignore()
            return
        try:
            card_id = raw.decode("utf-8")
        except UnicodeDecodeError:
            event.ignore()
            return
        event.setDropAction(Qt.DropAction.MoveAction if from_deck else Qt.DropAction.CopyAction)
        event.accept()
        if from_deck:
            self.deck_card_dropped.emit(card_id)
        else:
            self.card_dropped.emit(card_id)
