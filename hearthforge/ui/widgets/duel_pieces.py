"""Rendu local des pièces du plateau et de leurs illustrations en cache."""

from functools import lru_cache

from PySide6.QtCore import QEvent, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QAbstractButton

from hearthforge.core.card_effects import CARDS
from hearthforge.core.database import art_file

GOLD = "#e3b15b"
CREAM = "#f4e3bf"
MUTED = "#a9b5b8"
TEAL = "#78d8c6"

# Only the illustration area is displayed. The rules and values are those of
# the Taverne duel, supplied separately by its own card catalogue and engine.
ART = {
    "runner": ("SW_109", "unit"),
    "keeper": ("CATA_132", "unit"),
    "cinder": ("REV_960", "unit"),
    "bell": ("REV_948", "spell"),
    "smith": ("BAR_073", "unit"),
    "ash": ("GIL_147", "spell"),
    "watcher": ("GDB_468", "unit"),
    "weaver": ("AT_054", "unit"),
    "heron": ("ETC_336", "unit"),
    "fog": ("BOT_084", "spell"),
    "barge": ("CATA_565", "unit"),
    "spring": ("BAR_542", "spell"),
    "BRAISE": ("HERO_01", "hero"),
    "BRUME": ("HERO_08", "hero"),
}
CROPS = {
    "unit": (.26, .12, .48, .34),
    "spell": (.24, .20, .52, .26),
    "hero": (.30, .21, .43, .29),
}


@lru_cache(maxsize=32)
def _load_art(path: str) -> QPixmap:
    return QPixmap(path)


def panel(painter: QPainter, rect: QRectF, fill, border: str, radius: float = 8, width: float = 1) -> None:
    painter.setBrush(fill)
    painter.setPen(QPen(QColor(border), width))
    painter.drawRoundedRect(rect, radius, radius)


def lettering(
    painter: QPainter, rect: QRectF, text: str, size: int, color: str = CREAM,
    *, serif: bool = False, wrap: bool = False,
) -> None:
    font = QFont("Georgia" if serif else "Segoe UI")
    font.setPixelSize(size)
    font.setBold(serif)
    painter.setFont(font)
    painter.setPen(QColor(color))
    align = Qt.AlignmentFlag.AlignCenter
    if wrap:
        align |= Qt.TextFlag.TextWordWrap
    painter.drawText(rect, int(align), text)


def disc(painter: QPainter, x: float, y: float, value: str, fill: str, border: str, size: float = 25) -> None:
    rect = QRectF(x - size / 2, y - size / 2, size, size)
    painter.setBrush(QColor(fill))
    painter.setPen(QPen(QColor(border), 1.6))
    painter.drawEllipse(rect)
    lettering(painter, rect, value, int(size * .58), serif=True)


def portrait(
    painter: QPainter, rect: QRectF, key: str, border: str, *, oval: bool = False,
    width: float = 2,
) -> None:
    card_id, category = ART[key]
    path = QPainterPath()
    if oval:
        path.addEllipse(rect)
    else:
        path.addRoundedRect(rect, 7, 7)
    painter.save()
    painter.setClipPath(path)
    painter.fillRect(rect, QColor("#24383b"))
    file = art_file(card_id)
    art = _load_art(str(file)) if file.is_file() else QPixmap()
    if not art.isNull():
        x, y, w, h = CROPS[category]
        source = QRectF(x * art.width(), y * art.height(), w * art.width(), h * art.height())
        # Preserve the source aspect ratio when filling oval or wide frames.
        ratio = rect.width() / rect.height()
        if source.width() / source.height() > ratio:
            crop = source.height() * ratio
            source.adjust((source.width() - crop) / 2, 0, -(source.width() - crop) / 2, 0)
        else:
            crop = source.width() / ratio
            source.adjust(0, (source.height() - crop) / 2, 0, -(source.height() - crop) / 2)
        painter.drawPixmap(rect, art, source)
    else:
        lettering(painter, rect, CARDS[key].name[:1] if key in CARDS else key[:1], 29, GOLD, serif=True)
    painter.restore()
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor(border), width))
    painter.drawPath(path)


def card_back(painter: QPainter, rect: QRectF) -> None:
    gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
    gradient.setColorAt(0, QColor("#243741"))
    gradient.setColorAt(.55, QColor("#141e29"))
    gradient.setColorAt(1, QColor("#27201b"))
    panel(painter, rect, gradient, "#b7884d", 8, 1.6)
    inside = rect.adjusted(6, 6, -6, -6)
    panel(painter, inside, QColor("#1e2730"), "#685138", 5)
    center = inside.center()
    painter.save()
    painter.translate(center)
    painter.rotate(45)
    panel(painter, QRectF(-12, -12, 24, 24), QColor("#293b3f"), "#b7884d", 4)
    panel(painter, QRectF(-6, -6, 12, 12), QColor("#806034"), "#d3a462", 2)
    painter.restore()


class HandCard(QAbstractButton):
    def __init__(self, card_id: str) -> None:
        super().__init__()
        self.card_id = card_id
        card = CARDS[card_id]
        stats = f"{card.attack} attaque, {card.health} points de vie" if not card.effect else card.description
        self.setAccessibleName(f"{card.name}, {card.cost} énergie, {stats}")
        description = f" / {card.description}" if card.guard else ""
        self.setToolTip(self.accessibleName() + description)
        self.setFixedSize(126, 158)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

    def event(self, event):
        handled = super().event(event)
        proxy = self.graphicsProxyWidget()
        if proxy is not None and event.type() in (QEvent.Type.Enter, QEvent.Type.Leave,
                                                   QEvent.Type.FocusIn, QEvent.Type.FocusOut):
            expanded = self.isEnabled() and (self.underMouse() or self.hasFocus())
            proxy.setZValue(100 if expanded else proxy.data(0))
            proxy.setScale(1.13 if expanded else .95)
            self.update()
        return handled

    def paintEvent(self, event) -> None:
        card = CARDS[self.card_id]
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        frame = QRectF(3, 5, 120, 147)
        if not self.isEnabled():
            painter.setOpacity(.76)
        accent = GOLD if self.hasFocus() else TEAL if self.isEnabled() else "#8c7960"
        panel(painter, frame, QColor("#14282e"), accent, 10, 2.4)
        portrait(painter, QRectF(11, 12, 104, 76), self.card_id, "#9d8053")
        panel(painter, QRectF(9, 87, 108, 38), QColor("#1b3035"), "#735a39", 6)
        lettering(painter, QRectF(13, 89, 100, 34), card.name, 13, serif=True, wrap=True)
        disc(painter, 18, 19, str(card.cost), "#164e72", "#85d0f9", 27)
        if card.effect:
            lettering(painter, QRectF(12, 125, 102, 23), "Invocation", 12, MUTED)
        else:
            disc(painter, 22, 135, str(card.attack), "#735023", GOLD, 21)
            disc(painter, 103, 135, str(card.health), "#842b3c", "#e79a96", 21)


class UnitToken(QAbstractButton):
    def __init__(self, unit: dict, playable: bool) -> None:
        super().__init__()
        self.unit = unit
        self.playable = playable
        name = CARDS[unit["card"]].name
        label = f"{name}, {unit['attack']} attaque, {unit['health']} points de vie"
        if playable:
            label += " · Glisser vers une cible"
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        else:
            self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.setEnabled(False)
        if CARDS[unit["card"]].guard:
            label += " · Garde"
        self.setAccessibleName(label)
        self.setToolTip(label)
        self.setFixedSize(96, 116)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        border = GOLD if self.hasFocus() or self.underMouse() and self.playable else TEAL if self.playable else "#a17c4d"
        oval = QRectF(9, 4, 78, 91)
        portrait(painter, oval, self.unit["card"], border, oval=True, width=3)
        disc(painter, 17, 81, str(self.unit["attack"]), "#785024", GOLD)
        disc(painter, 79, 81, str(self.unit["health"]), "#842b3c", "#e79a96")
        card = CARDS[self.unit["card"]]
        text = "Garde" if card.guard else card.name
        if card.guard:
            panel(painter, QRectF(25, 4, 46, 17), QColor("#4b5138"), "#c8bf76", 6)
            lettering(painter, QRectF(25, 4, 46, 17), "Garde", 11)
        lettering(painter, QRectF(1, 94, 94, 22), "Attaquer" if self.playable else text, 12, CREAM, wrap=True)
