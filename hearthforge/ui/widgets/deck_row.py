"""Bandes illustrées pour les cartes d’un deck."""

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QPixmapCache
from PySide6.QtWidgets import QStyle, QStyledItemDelegate

from hearthforge.core.database import art_file
from hearthforge.core.models import Card

CARD_ROLE = int(Qt.ItemDataRole.UserRole) + 1
QUANTITY_ROLE = CARD_ROLE + 1
COST_COLORS = {
    "FREE": "#505e6b", "COMMON": "#505e6b", "RARE": "#29547b",
    "EPIC": "#6d447d", "LEGENDARY": "#93612e",
}
ROW_HEIGHT = 34


def _banner(card: Card) -> QPixmap:
    key = f"deck-banner:{card.id}"
    cached = QPixmapCache.find(key)
    if cached is not None:
        return cached
    full = QPixmap(str(art_file(card.id)))
    if full.isNull():
        return full

    # Rendered PNGs also contain a frame, a name plaque and rules text.
    # Crop a horizontal band from their illustration before it is scaled.
    band = QPixmap(190, 46)
    band.fill(Qt.GlobalColor.transparent)
    width = full.width()
    height = full.height()
    span = width * (.43 if card.type in {"MINION", "HERO"} else .56)
    crop_height = span * band.height() / band.width()
    source = QRectF((width - span) / 2, height * .305 - crop_height / 2, span, crop_height)
    painter = QPainter(band)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.drawPixmap(QRectF(band.rect()), full, source)
    painter.end()
    QPixmapCache.insert(key, band)
    return band


def _text(painter: QPainter, rect: QRectF, label: str, size: int, color: str, align: Qt.AlignmentFlag) -> None:
    font = QFont("Segoe UI")
    font.setPixelSize(size)
    font.setWeight(QFont.Weight.DemiBold)
    painter.setFont(font)
    painter.setPen(QColor(color))
    label = painter.fontMetrics().elidedText(label, Qt.TextElideMode.ElideRight, int(rect.width()))
    painter.drawText(rect, int(align | Qt.AlignmentFlag.AlignVCenter), label)


class DeckRowDelegate(QStyledItemDelegate):
    def sizeHint(self, option, index) -> QSize:
        return QSize(190, ROW_HEIGHT)

    def paint(self, painter, option, index) -> None:
        card = index.data(CARD_ROLE)
        quantity = index.data(QUANTITY_ROLE)
        name = card.name if card else str(index.data(Qt.ItemDataRole.UserRole))
        rarity = card.rarity if card else ""
        cost = str(card.cost) if card else "—"
        starred = rarity == "LEGENDARY" and quantity == 1

        painter.save()
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        bounds = QRectF(option.rect).adjusted(2, 1, -3, -1)
        shape = QPainterPath()
        shape.addRoundedRect(bounds, 5, 5)
        painter.setClipPath(shape)
        painter.fillRect(bounds, QColor("#182431"))
        left = QRectF(bounds.left(), bounds.top(), 30, bounds.height())
        right = QRectF(bounds.right() - 34, bounds.top(), 34, bounds.height())
        center = bounds.adjusted(left.width(), 0, -right.width(), 0)

        if card is not None:
            art = _banner(card)
            if not art.isNull():
                art_width = min(center.width(), center.height() * art.width() / art.height())
                art_rect = QRectF(center.right() - art_width, center.top(), art_width, center.height())
                painter.drawPixmap(art_rect, art, QRectF(art.rect()))
                shade = QLinearGradient(art_rect.topLeft(), art_rect.topRight())
                shade.setColorAt(0, QColor(23, 35, 48, 255))
                shade.setColorAt(.48, QColor(19, 27, 38, 170))
                shade.setColorAt(1, QColor(15, 23, 34, 24))
                painter.fillRect(art_rect, shade)

        highlighted = option.state & (QStyle.StateFlag.State_MouseOver | QStyle.StateFlag.State_Selected)
        if highlighted:
            painter.fillRect(center, QColor(237, 191, 109, 35))
        painter.fillRect(left, QColor(COST_COLORS.get(rarity, "#405262")))
        painter.fillRect(right, QColor("#222e3b"))
        painter.setPen(QPen(QColor("#405264")))
        painter.drawLine(left.topRight(), left.bottomRight())
        painter.drawLine(right.topLeft(), right.bottomLeft())

        _text(painter, left, cost, 16, "#fcf4e3", Qt.AlignmentFlag.AlignHCenter)
        _text(painter, center.adjusted(8, 0, -5, 0), name, 13, "#fff5e3", Qt.AlignmentFlag.AlignLeft)
        qty = "★" if starred else str(quantity)
        _text(painter, right, qty, 15, "#f5c46f" if starred or quantity > 1 else "#d2dae4",
              Qt.AlignmentFlag.AlignHCenter)
        painter.setClipping(False)
        painter.setPen(QPen(QColor("#dbab60" if highlighted else "#344453"), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(shape)
        painter.restore()
