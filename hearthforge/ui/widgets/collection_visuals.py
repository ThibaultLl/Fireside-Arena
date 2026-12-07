"""Cadres et bannières de la Collection."""

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen, QPixmap, QIcon
from PySide6.QtWidgets import QFrame, QPushButton, QWidget

from hearthforge.core.models import CLASS_COLORS, CLASS_NAMES
from hearthforge.ui.widgets.duel_pieces import lettering, panel, portrait

_CLASS_MOTIFS = {
    "DEATHKNIGHT": "✥", "DEMONHUNTER": "∞", "DRUID": "❧", "HUNTER": "♧",
    "MAGE": "✦", "PALADIN": "⚜", "PRIEST": "✧", "ROGUE": "⚔",
    "SHAMAN": "⬟", "WARLOCK": "☠", "WARRIOR": "⚒", "NEUTRAL": "✹",
}


def class_tab_icon(hero_class: str) -> QIcon:
    image = QPixmap(58, 52)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    bounds = QRectF(2, 2, 54, 48)
    panel(painter, bounds, QColor("#44372d"), "#d8bd87", 7, 2)
    art_key = "CORE_CS2_122" if hero_class == "NEUTRAL" else hero_class
    portrait(painter, bounds.adjusted(4, 4, -4, -4), art_key, CLASS_COLORS.get(hero_class, "#d8bd87"), width=1)
    painter.end()
    return QIcon(image)


class CollectionClassBanner(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.hero_class = "NEUTRAL"
        self.setObjectName("collectionShelf")
        self.setMinimumHeight(66)
        self.setMaximumHeight(74)

    def set_class(self, hero_class: str) -> None:
        self.hero_class = hero_class
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHints(
            QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform
        )
        color = QColor(CLASS_COLORS.get(self.hero_class, "#c5a36d"))
        title = "Toutes les cartes" if self.hero_class == "ALL" else CLASS_NAMES.get(self.hero_class, self.hero_class)
        font = painter.font()
        font.setFamily("Georgia")
        font.setPixelSize(28)
        font.setBold(True)
        painter.setFont(font)
        text_width = painter.fontMetrics().horizontalAdvance(title)
        plate_width = min(self.width() - 150, max(250, text_width + 72))
        plate = QRectF((self.width() - plate_width) / 2, 13, plate_width, 44)
        gradient = QLinearGradient(plate.topLeft(), plate.bottomRight())
        gradient.setColorAt(0, QColor("#f0dfbd"))
        gradient.setColorAt(.5, QColor("#d8c094"))
        gradient.setColorAt(1, QColor("#f1dfb8"))
        panel(painter, plate, gradient, "#8c6b41", 9, 2)
        inner = plate.adjusted(5, 4, -5, -4)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor("#b18c58"), 1))
        painter.drawRoundedRect(inner, 6, 6)
        lettering(painter, plate.adjusted(8, 0, -8, 0), title, 26, "#3b2b18", serif=True)

        motif = _CLASS_MOTIFS.get(self.hero_class, "✹")
        painter.setPen(QColor("#a88a5b"))
        motif_font = painter.font()
        motif_font.setFamily("Segoe UI Symbol")
        motif_font.setPixelSize(30)
        painter.setFont(motif_font)
        left = QRectF(plate.left() - 58, 14, 42, 42)
        right = QRectF(plate.right() + 16, 14, 42, 42)
        painter.drawText(left, int(Qt.AlignmentFlag.AlignCenter), motif)
        painter.drawText(right, int(Qt.AlignmentFlag.AlignCenter), motif)
        painter.setPen(QPen(color, 2))
        left_line_end = max(18, left.left() - 8)
        right_line_start = min(self.width() - 18, right.right() + 8)
        painter.drawLine(QPointF(18, 35), QPointF(left_line_end, 35))
        painter.drawLine(QPointF(right_line_start, 35), QPointF(self.width() - 18, 35))


class AlbumFrame(QFrame):
    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        bounds = QRectF(self.rect()).adjusted(7, 7, -7, -7)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for inset, color in ((0, "#886845"), (3, "#f5e1b5")):
            painter.setPen(QPen(QColor(color), 1.2))
            painter.drawRoundedRect(bounds.adjusted(inset, inset, -inset, -inset), 12, 12)
        painter.setBrush(QColor("#ad8857"))
        painter.setPen(Qt.PenStyle.NoPen)
        for x in (bounds.left() + 10, bounds.right() - 10):
            for y in (bounds.top() + 10, bounds.bottom() - 10):
                painter.drawEllipse(QRectF(x - 2, y - 2, 4, 4))


class DeckBanner(QWidget):
    def __init__(self, title: str, subtitle: str, hero_class: str) -> None:
        super().__init__()
        self.configure(title, subtitle, hero_class)
        self.setMinimumHeight(61)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def configure(self, title: str, subtitle: str, hero_class: str) -> None:
        self.title, self.subtitle, self.hero_class = title, subtitle, hero_class
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHints(
            QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform
        )
        rect = QRectF(self.rect()).adjusted(3, 3, -3, -3)
        panel(painter, rect, QColor("#243335"), "#8e7754", 8)
        art = QRectF(rect.right() - 98, rect.top() + 3, 95, rect.height() - 6)
        portrait(painter, art, self.hero_class, "#8e7754", width=1)
        shade = QLinearGradient(art.topLeft(), art.topRight())
        shade.setColorAt(0, QColor("#243335"))
        shade.setColorAt(.65, QColor(36, 51, 53, 65))
        shade.setColorAt(1, QColor(36, 51, 53, 15))
        painter.fillRect(art, shade)
        strip = QRectF(rect.left() + 5, rect.top() + 7, 3, rect.height() - 14)
        painter.fillRect(strip, QColor(CLASS_COLORS.get(self.hero_class, "#ac9064")))
        text = rect.adjusted(14, 0, -27, 0)
        align = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        for value, size, color, y, bold in (
            (self.title, 15, "#fff0d6", 6, True),
            (self.subtitle, 11, "#d4dfca", 28, False),
        ):
            font = painter.font()
            font.setPixelSize(size)
            font.setBold(bold)
            painter.setFont(font)
            painter.setPen(QColor(color))
            label = painter.fontMetrics().elidedText(value, Qt.TextElideMode.ElideRight, int(text.width()))
            painter.drawText(QRectF(text.left(), rect.top() + y, text.width(), 19), int(align), label)


class ClassPortrait(QPushButton):
    def __init__(self, hero_class: str) -> None:
        super().__init__(CLASS_NAMES[hero_class])
        self.hero_class = hero_class
        self.art_id = hero_class
        self.setCheckable(True)
        self.setMinimumSize(86, 100)
        self.setMaximumSize(170, 192)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def sizeHint(self) -> QSize:
        return QSize(150, 164)

    def set_art_id(self, art_id: str) -> None:
        self.art_id = art_id or self.hero_class
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHints(
            QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform
        )
        bounds = QRectF(self.rect()).adjusted(3, 3, -3, -3)
        accent = "#f3d09a" if self.isChecked() or self.hasFocus() else CLASS_COLORS[self.hero_class]
        panel(painter, bounds, QColor("#2c2a2a"), accent, 10, 2)
        portrait(painter, bounds.adjusted(6, 6, -6, -29), self.art_id, accent, arch=True, width=1.5)
        lettering(painter, QRectF(bounds.left() + 3, bounds.bottom() - 27, bounds.width() - 6, 26),
                  self.text(), 13, "#fff0d6", wrap=True)


class HeroDisplay(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.hero_class = None
        self.setMinimumSize(140, 155)
        self.setMaximumSize(218, 250)

    def sizeHint(self) -> QSize:
        return QSize(190, 225)

    def show_class(self, hero_class: str | None) -> None:
        self.hero_class = hero_class
        self.setAccessibleName(CLASS_NAMES.get(hero_class, "Portrait du héros"))
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHints(
            QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform
        )
        bounds = QRectF(self.rect()).adjusted(3, 3, -3, -3)
        if self.hero_class:
            portrait(painter, bounds, self.hero_class, "#c8ac75", width=2)
        else:
            panel(painter, bounds, QColor("#243031"), "#8e7754", 10)
            lettering(painter, bounds, "Choisis une classe", 14, "#d4c099")
