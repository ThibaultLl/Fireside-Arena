"""Glisser-déposer des pièces dans la scène du duel."""

from __future__ import annotations

from dataclasses import dataclass
from math import hypot

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QApplication, QGraphicsProxyWidget, QGraphicsScene, QGraphicsView, QToolTip

DRAG_SOURCE = 1
TRADE_SOURCE = 2
TRADE_TARGET = "trade"


@dataclass(frozen=True)
class DropZone:
    target: int | str | None
    rect: QRectF


class BattleView(QGraphicsView):
    dropped = Signal(str, int, object)
    drag_started = Signal(str)

    def __init__(self, scene: QGraphicsScene) -> None:
        super().__init__(scene)
        self.setFrameShape(QGraphicsView.Shape.NoFrame)
        self.setBackgroundBrush(QColor("#281c24"))
        self.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.zones: dict[str, list[DropZone]] = {}
        self.source: QGraphicsProxyWidget | None = None
        self.origin = QPointF()
        self.destination = QPointF()
        self.moving = False
        self.ghost = None
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self.preview = QTimer(self)
        self.preview.setSingleShot(True)
        self.preview.setInterval(260)
        self.preview.timeout.connect(self._show_preview)
        self.pointer = QPoint()
        self.preview_item = None

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.fitInView(self.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)

    def viewportEvent(self, event) -> bool:
        if event.type() == QEvent.Type.ToolTip:
            self.pointer = event.pos()
            self._show_preview()
            return True
        if event.type() == QEvent.Type.Leave and hasattr(self, "preview"):
            self._hide_preview()
        return super().viewportEvent(event)

    def _hide_preview(self) -> None:
        self.preview_item = None
        self.preview.stop()
        QToolTip.hideText()

    def _show_preview(self) -> None:
        item = self.itemAt(self.pointer)
        if self.source is None and isinstance(item, QGraphicsProxyWidget) and item.toolTip():
            bounds = self.mapFromScene(item.sceneBoundingRect()).boundingRect()
            QToolTip.showText(self.viewport().mapToGlobal(self.pointer), item.toolTip(),
                              self.viewport(), bounds, 20_000)
        else:
            QToolTip.hideText()

    def mousePressEvent(self, event) -> None:
        self._hide_preview()
        point = event.position().toPoint()
        item = self.itemAt(point)
        if event.button() == Qt.MouseButton.LeftButton and isinstance(item, QGraphicsProxyWidget):
            drag = item.data(DRAG_SOURCE)
            if drag is not None and item.isEnabled() and (self.zones.get(drag[0]) or item.data(TRADE_SOURCE)):
                self.cancel_drag()
                self.source = item
                self.origin = event.position()
                self.destination = self.mapToScene(point)
                self.setFocus(Qt.FocusReason.MouseFocusReason)
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self.source is None:
            self.pointer = event.position().toPoint()
            item = self.itemAt(self.pointer)
            if item is not self.preview_item:
                self._hide_preview()
                self.preview_item = item
                if isinstance(item, QGraphicsProxyWidget) and item.toolTip():
                    self.preview.start()
            super().mouseMoveEvent(event)
            return
        point = self.mapToScene(event.position().toPoint())
        if not self.moving and (event.position() - self.origin).manhattanLength() >= QApplication.startDragDistance():
            self.moving = True
            kind, _ = self.source.data(DRAG_SOURCE)
            if kind in {"play", "place_unit", "any_unit", "any_character", "enemy_unit", "enemy_character",
                        "wounded_unit", "trade_only"}:
                self.ghost = self.scene().addPixmap(self.source.widget().grab())
                self.ghost.setZValue(120)
                self.ghost.setOpacity(.88)
            self.drag_started.emit(kind)
        self.destination = point
        if self.moving:
            if self.ghost is not None:
                size = self.ghost.boundingRect()
                self.ghost.setPos(point.x() - size.width() / 2, point.y() - size.height() / 2)
            self.viewport().update()
        event.accept()

    def mouseReleaseEvent(self, event) -> None:
        if self.source is None or event.button() != Qt.MouseButton.LeftButton:
            super().mouseReleaseEvent(event)
            return
        kind, index = self.source.data(DRAG_SOURCE)
        point = self.mapToScene(event.position().toPoint())
        zone = self._zone_at(kind, point) if self.moving else None
        was_dragging = self.moving
        self.cancel_drag()
        event.accept()
        if zone is not None:
            self.dropped.emit(TRADE_TARGET if zone.target == TRADE_TARGET else kind, index, zone.target)
        elif was_dragging:
            self.dropped.emit("", index, None)

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape and self.source is not None:
            self.cancel_drag()
            self.dropped.emit("", 0, None)
            event.accept()
            return
        super().keyPressEvent(event)

    def cancel_drag(self) -> None:
        self._hide_preview()
        self.source = None
        self.moving = False
        if self.ghost is not None:
            self.scene().removeItem(self.ghost)
            self.ghost = None
        self.viewport().update()

    def _zone_at(self, kind: str, point: QPointF) -> DropZone | None:
        return next((zone for zone in self._drag_zones(kind) if zone.rect.contains(point)), None)

    def _drag_zones(self, kind: str) -> list[DropZone]:
        zones = self.zones.get(kind, [])
        if self.source and self.source.data(TRADE_SOURCE):
            return [*zones, *self.zones.get(TRADE_TARGET, ())]
        return zones

    def drawForeground(self, painter, rect) -> None:
        super().drawForeground(painter, rect)
        if not self.moving or self.source is None:
            return
        kind, _ = self.source.data(DRAG_SOURCE)
        current = self._zone_at(kind, self.destination)
        for zone in self._drag_zones(kind):
            focused = zone == current
            painter.setBrush(QColor(48, 113, 112, 80 if focused else 36))
            painter.setPen(QPen(QColor("#ffffce" if focused else "#447472"), 3 if focused else 1.8))
            painter.drawRoundedRect(zone.rect, 12, 12)
        if kind in {"strike", "rush", "hero_strike", "power", "any_unit", "any_character",
                    "enemy_unit", "enemy_character", "wounded_unit", "location_target"}:
            self._draw_arrow(painter, current is not None)

    def _draw_arrow(self, painter: QPainter, valid: bool) -> None:
        start = self.source.sceneBoundingRect().center()
        end = self.destination
        delta = end - start
        length = hypot(delta.x(), delta.y())
        if length < 20:
            return
        direction = delta / length
        base = end - direction * 18
        wing = QPointF(-direction.y(), direction.x()) * 8
        color = QColor("#dd544a" if valid else "#943e3a")
        painter.setPen(QPen(color, 4))
        painter.drawLine(start, base)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawPolygon(QPolygonF([end, base + wing, base - wing]))
