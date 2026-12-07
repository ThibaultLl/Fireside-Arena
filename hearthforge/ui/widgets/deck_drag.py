"""Source et zone de dépôt pour le constructeur de decks."""

from PySide6.QtCore import QMimeData, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QDrag, QIcon, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QApplication, QFrame, QWidget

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
