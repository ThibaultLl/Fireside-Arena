"""Cadres et bannières de la Collection."""

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QFrame, QPushButton, QWidget

from hearthforge.core.models import CLASS_COLORS, CLASS_NAMES
from hearthforge.ui.widgets.duel_pieces import lettering, panel, portrait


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
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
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
        self.setCheckable(True)
        self.setMinimumSize(86, 100)
        self.setMaximumSize(170, 192)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def sizeHint(self) -> QSize:
        return QSize(150, 164)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        bounds = QRectF(self.rect()).adjusted(3, 3, -3, -3)
        accent = "#f3d09a" if self.isChecked() or self.hasFocus() else CLASS_COLORS[self.hero_class]
        panel(painter, bounds, QColor("#2c2a2a"), accent, 10, 2)
        portrait(painter, bounds.adjusted(6, 6, -6, -29), self.hero_class, accent, width=1.5)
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
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        bounds = QRectF(self.rect()).adjusted(3, 3, -3, -3)
        if self.hero_class:
            portrait(painter, bounds, self.hero_class, "#c8ac75", width=2)
        else:
            panel(painter, bounds, QColor("#243031"), "#8e7754", 10)
            lettering(painter, bounds, "Choisis une classe", 14, "#d4c099")
