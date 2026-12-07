"""Décor peint par Qt pour le plateau de Fireside Arena."""

from pathlib import Path
from random import Random

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QPolygonF, QRadialGradient,
)

from hearthforge.ui.widgets.duel_pieces import panel

WIDTH, HEIGHT = 1100, 760
STANDARD_WIDTH, STANDARD_HEIGHT = 1920, 1080
CENTER = 552
LOWER_FIELD = QRectF(CENTER - 385, 349, 770, 158)


def _gradient(rect: QRectF, *colors: str) -> QLinearGradient:
    gradient = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    for i, color in enumerate(colors):
        gradient.setColorAt(i / (len(colors) - 1), QColor(color))
    return gradient


def _polygon(painter: QPainter, points, fill, border: str, width: float = 1) -> None:
    painter.setBrush(fill)
    painter.setPen(QPen(QColor(border), width))
    painter.drawPolygon(QPolygonF([QPointF(x, y) for x, y in points]))


def _bevel(painter: QPainter, rect: QRectF, cut: int, fill, border: str, width: float) -> None:
    x, y, w, h = rect.getRect()
    _polygon(painter, (
        (x + cut, y), (x + w - cut, y), (x + w, y + cut), (x + w, y + h - cut),
        (x + w - cut, y + h), (x + cut, y + h), (x, y + h - cut), (x, y + cut),
    ), fill, border, width)


def _wood(painter: QPainter) -> None:
    rect = QRectF(0, 0, WIDTH, HEIGHT)
    painter.fillRect(rect, _gradient(rect, "#4e3026", "#281e27", "#412823", "#23161b"))
    rng = Random(87)
    for y in (86, 233, 382, 519, 664):
        painter.setPen(QPen(QColor("#211519"), 3))
        painter.drawLine(0, y, WIDTH, y)
        painter.setPen(QPen(QColor("#70422c"), 1))
        painter.drawLine(0, y + 3, WIDTH, y + 3)
    for _ in range(165):
        x, y = rng.randrange(WIDTH), rng.randrange(HEIGHT)
        span = rng.randrange(26, 270)
        curve = QPainterPath(QPointF(x, y))
        curve.cubicTo(x + span * .24, y - 11, x + span * .65, y + 9, x + span, y)
        painter.setPen(QPen(QColor(192, 117, 70, rng.randrange(10, 43)), rng.uniform(.7, 2.4)))
        painter.drawPath(curve)


def _runner(painter: QPainter) -> None:
    painter.save()
    painter.translate(546, 364)
    painter.rotate(-9)
    cloth = QRectF(-616, -258, 1232, 516)
    panel(painter, cloth.translated(0, 9), QColor(26, 17, 26, 160), "#251d28", 15)
    panel(painter, cloth, _gradient(cloth, "#4a5776", "#273756", "#1a283e", "#304363"),
          "#97704d", 14, 3)
    for y in (-235, 231):
        painter.setPen(QPen(QColor("#ad8052"), 2))
        painter.drawLine(-609, y, 609, y)
        painter.setPen(QPen(QColor("#62687a"), 1))
        painter.drawLine(-609, y + 6, 609, y + 6)
    painter.restore()


def _corner_inlays(painter: QPainter) -> None:
    for x, y, mirror_x, mirror_y in (
        (178, 191, 1, 1), (926, 191, -1, 1), (178, 498, 1, -1), (926, 498, -1, -1),
    ):
        painter.save()
        painter.translate(x, y)
        painter.scale(mirror_x, mirror_y)
        for offset in (0, 6):
            curve = QPainterPath(QPointF(5 + offset, 72))
            curve.cubicTo(5 + offset, 19, 34, 7 + offset, 85, 7 + offset)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(144, 84, 55, 75 if offset else 125), 1.0))
            painter.drawPath(curve)
        _polygon(painter, ((10, 25), (16, 20), (22, 25), (16, 31)), QColor("#b78357"), "#efcb8b")
        painter.restore()


def _table(painter: QPainter) -> None:
    frame = QRectF(119, 89, 869, 535)
    _bevel(painter, frame.translated(0, 10), 55, QColor("#24191c"), "#24191c", 7)
    _bevel(painter, frame, 55, _gradient(frame, "#ac794b", "#67432c", "#d09b5f", "#573528"),
           "#30221f", 4)
    rail = frame.adjusted(11, 11, -11, -11)
    _bevel(painter, rail, 49, _gradient(rail, "#525774", "#292e46", "#333d59"), "#e0af70", 2.5)
    inset = QRectF(148, 157, 808, 374)
    _bevel(painter, inset.adjusted(-9, -9, 9, 9), 38, QColor("#80563a"), "#332a29", 5)
    light = QRadialGradient(QPointF(556, 317), 445)
    light.setColorAt(0, QColor("#f2d9a1"))
    light.setColorAt(.65, QColor("#d9af75"))
    light.setColorAt(1, QColor("#b68155"))
    _bevel(painter, inset, 35, light, "#ffe0a2", 2.5)

    rng = Random(36)
    for _ in range(3200):
        x, y = rng.uniform(159, 946), rng.uniform(164, 524)
        if min(x - 148, 956 - x) + min(y - 157, 531 - y) < 39:
            continue
        lightness = rng.choice((QColor(255, 242, 207, 32), QColor(100, 54, 35, 29)))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(lightness)
        painter.drawEllipse(QPointF(x, y), rng.uniform(.5, 2.3), rng.uniform(.5, 1.5))

    divider = QLinearGradient(177, 0, 927, 0)
    for position, color in ((0, "#a2714b"), (.20, "#b48658"), (.5, "#a07450"),
                            (.80, "#b48658"), (1, "#a2714b")):
        divider.setColorAt(position, QColor(color))
    painter.fillRect(QRectF(177, 342, 750, 2), divider)
    painter.setPen(QPen(QColor("#f8dea0"), 1))
    painter.drawLine(178, 345, 926, 345)
    _polygon(painter, ((552, 336), (563, 344), (552, 352), (541, 344)), QColor("#b28455"), "#f4d197")

    for y in (105, 605):
        for x in (185, 301, 805, 928):
            painter.setBrush(QColor("#cc985a"))
            painter.setPen(QPen(QColor("#382820"), 1.5))
            painter.drawEllipse(QPointF(x, y), 4, 4)


def _lantern(painter: QPainter) -> None:
    glow = QRadialGradient(QPointF(0, -6), 91)
    glow.setColorAt(0, QColor(255, 173, 64, 130))
    glow.setColorAt(1, QColor(255, 173, 64, 0))
    painter.fillRect(QRectF(-91, -97, 182, 182), glow)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor("#aa7542"), 5))
    painter.drawEllipse(QRectF(-11, -62, 22, 23))
    glass = QRectF(-30, -36, 60, 75)
    _bevel(painter, glass, 11, _gradient(glass, "#a04a29", "#efaa51", "#ffe4a3", "#9d4929"), "#422b27", 5)
    _polygon(painter, ((-21, 21), (0, -17), (8, 8), (17, -2), (21, 25)),
             QColor("#fff2b6"), "#ffcc67", 2)
    for x in (-17, 17):
        painter.setPen(QPen(QColor("#74432c"), 4))
        painter.drawLine(x, -31, x, 34)
    for y in (-40, 35):
        metal = QRectF(-35, y, 70, 13)
        panel(painter, metal, _gradient(metal, "#e4b675", "#805232", "#ca925a"), "#493126", 4, 2)


def _ledger(painter: QPainter) -> None:
    pages = QRectF(-43, -30, 86, 64)
    panel(painter, pages.translated(4, 8), QColor(21, 14, 26, 145), "#392522", 7)
    panel(painter, pages, QColor("#d9ae75"), "#422d3a", 6, 3)
    cover = pages.adjusted(-4, -6, -2, -8)
    panel(painter, cover, _gradient(cover, "#526075", "#283247"), "#daa973", 6, 2)
    panel(painter, cover.adjusted(7, 6, -7, -6), QColor("#39445c"), "#a47650", 3)
    _polygon(painter, ((0, -24), (16, -6), (0, 12), (-16, -6)), QColor("#684c43"), "#e4ae68", 2)
    _polygon(painter, ((0, -19), (7, -6), (0, 6), (-7, -6)), QColor("#d1a069"), "#ae6b43")
    strip = QRectF(-20, 25, 16, 23)
    _polygon(painter, ((strip.left(), 24), (strip.right(), 24), (-4, 48), (-13, 43), (-20, 48)),
             QColor("#8e3c4e"), "#4a263d")


def _mug(painter: QPainter) -> None:
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor("#37272c"), 10))
    painter.drawEllipse(QRectF(17, -18, 38, 43))
    painter.setPen(QPen(QColor("#bc875b"), 5))
    painter.drawEllipse(QRectF(17, -18, 38, 43))
    body = QRectF(-35, -29, 65, 63)
    panel(painter, body, _gradient(body, "#c98f59", "#98603b", "#594037"), "#442b26", 10, 3)
    for x in (-21, -6, 10):
        painter.setPen(QPen(QColor("#72503b"), 1.5))
        painter.drawLine(x, -17, x + 3, 27)
    for y in (-19, 20):
        panel(painter, QRectF(-36, y, 66, 8), QColor("#664b45"), "#ca9c64", 4)
    painter.setBrush(QColor("#e9bf88"))
    painter.setPen(QPen(QColor("#5f3b2f"), 3))
    painter.drawEllipse(QRectF(-35, -37, 65, 24))
    painter.setBrush(QColor("#48292b"))
    painter.drawEllipse(QRectF(-28, -32, 51, 15))


def _compass(painter: QPainter) -> None:
    for size, color, edge in ((88, "#855b43", "#3b282a"), (72, "#d5b279", "#513c38"),
                              (58, "#353c56", "#f0ca88")):
        r = size / 2
        painter.setBrush(QColor(color))
        painter.setPen(QPen(QColor(edge), 3))
        painter.drawEllipse(QRectF(-r, -r, size, size))
    painter.rotate(27)
    _polygon(painter, ((0, -26), (7, 0), (0, 24), (-7, 0)), QColor("#aa4d4a"), "#f0c27b")
    _polygon(painter, ((-23, 0), (0, -5), (23, 0), (0, 5)), QColor("#d7a45e"), "#80523c")
    painter.setBrush(QColor("#fff0b5"))
    painter.drawEllipse(QPointF(), 3, 3)


def make_backdrop() -> QPixmap:
    backdrop = QPixmap(WIDTH, HEIGHT)
    backdrop.fill(Qt.GlobalColor.transparent)
    painter = QPainter(backdrop)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    _wood(painter)
    _runner(painter)
    _table(painter)
    _corner_inlays(painter)
    holder = QRectF(991, 205, 87, 289)
    panel(painter, holder.translated(3, 5), QColor(23, 16, 24, 155), "#37282c", 26)
    panel(painter, holder, _gradient(holder, "#604554", "#322a39", "#5a4250"), "#c2986c", 25, 2)
    for top in (220, 404):
        recess = QRectF(999, top, 66, 82)
        panel(painter, recess, QColor("#2e2836"), "#93765e", 13, 1.6)
    for x, y, angle, decorate in (
        (227, 117, -14, _lantern), (845, 116, 13, _ledger),
        (219, 569, -18, _mug), (851, 569, 6, _compass),
    ):
        painter.save()
        painter.translate(x, y)
        painter.rotate(angle)
        painter.scale(1.13, 1.13)
        painter.setBrush(QColor(29, 19, 24, 110))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QRectF(-51, -29, 113, 79))
        decorate(painter)
        painter.restore()
    strip = QRectF(8, 15, 60, HEIGHT - 30)
    panel(painter, strip, _gradient(strip, "#432c33", "#2c2533", "#3d2932"), "#a67653", 13, 2)
    painter.end()
    return backdrop


def make_standard_backdrop() -> QPixmap:
    image_path = Path(__file__).resolve().parents[1] / "assets" / "standard-board.jpg"
    source = QPixmap(str(image_path))
    if source.isNull():
        source = QPixmap(STANDARD_WIDTH, STANDARD_HEIGHT)
        source.fill(QColor("#281c24"))
        return source
    return source.scaled(
        STANDARD_WIDTH, STANDARD_HEIGHT, Qt.AspectRatioMode.IgnoreAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )
