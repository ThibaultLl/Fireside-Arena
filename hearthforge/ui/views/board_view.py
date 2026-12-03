"""Plateau illustré du duel original de la Taverne Arcane."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import (
    QDialog, QGraphicsItem, QGraphicsScene, QHBoxLayout, QLabel,
    QListWidget, QPushButton, QVBoxLayout, QWidget,
)

from hearthforge.core.card_effects import CARDS
from hearthforge.core.engine import BOARD_CAPACITY, HERO_TARGET, TURN_ENERGY, attack_targets
from hearthforge.ui.widgets.battle_view import DRAG_SOURCE, BattleView, DropZone
from hearthforge.ui.widgets.duel_pieces import (
    GOLD, MUTED, TEAL, HandCard, UnitToken, card_back, disc, lettering, panel, portrait,
)

WIDTH, HEIGHT = 1100, 760
CENTER = 552
OWN_BOARD = QRectF(CENTER - 385, 379, 770, 124)
ENEMY_HERO = QRectF(CENTER - 75, 58, 150, 100)


class BoardSurface(QGraphicsItem):
    def __init__(self) -> None:
        super().__init__()
        self.state: dict | None = None
        self.crests = ("BRAISE", "BRUME")

    def boundingRect(self) -> QRectF:
        return QRectF(0, 0, WIDTH, HEIGHT)

    def paint(self, painter, option, widget=None) -> None:
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        painter.setClipRect(self.boundingRect())
        felt = QRadialGradient(QPointF(CENTER, 340), 670)
        felt.setColorAt(0, QColor("#294243"))
        felt.setColorAt(.55, QColor("#172e35"))
        felt.setColorAt(1, QColor("#101a28"))
        painter.fillRect(self.boundingRect(), felt)
        painter.fillRect(QRectF(0, 0, 75, HEIGHT), QColor("#111c26"))
        painter.setPen(QPen(QColor("#544633"), 1))
        painter.drawLine(75, 0, 75, HEIGHT)

        table = QRectF(111, 168, 880, 351)
        panel(painter, table, QColor("#192c33"), "#7b6140", 44, 2)
        panel(painter, table.adjusted(9, 9, -9, -9), QColor("#243638"), "#534735", 37)
        row_width = 770
        for y in (190, 379):
            panel(painter, QRectF(CENTER - row_width / 2, y, row_width, 124),
                  QColor("#263a3a"), "#44514a", 26)
        line = QLinearGradient(149, 342, 939, 342)
        line.setColorAt(0, QColor("#3b3f37"))
        line.setColorAt(.5, QColor("#dc9c52"))
        line.setColorAt(1, QColor("#3b3f37"))
        panel(painter, QRectF(149, 342, 790, 4), line, "#685237", 2)
        disc(painter, CENTER, 344, "◆", "#4d3c24", GOLD, 23)
        if self.state is None:
            return

        viewer = self.state["viewer"]
        own, remote = self.state["players"][viewer], self.state["players"][1 - viewer]
        self._opponent_hand(painter, remote["hand_count"])
        self._player(painter, remote, self.crests[1], 60, opponent=True)
        self._player(painter, own, self.crests[0], 512, opponent=False)
        if not remote["board"]:
            lettering(painter, QRectF(CENTER - 100, 229, 200, 38), "Plateau adverse", 14, MUTED)
        if not own["board"]:
            lettering(painter, QRectF(CENTER - 100, 426, 200, 38), "Ton plateau", 14, MUTED)
        lettering(painter, QRectF(967, 296, 120, 24), f"Tour {self.state['turn']}", 15, MUTED)
        if not own["hand"]:
            lettering(painter, QRectF(CENTER - 120, 671, 240, 33), "Main vide", 16, MUTED)

    @staticmethod
    def _opponent_hand(painter: QPainter, count: int) -> None:
        for index in range(count):
            offset = index - (count - 1) / 2
            painter.save()
            painter.translate(CENTER + offset * 40, -20 + abs(offset) * 4)
            painter.rotate(-offset * 6)
            card_back(painter, QRectF(-31, -13, 62, 86))
            painter.restore()
        lettering(painter, QRectF(CENTER + 153, 10, 95, 22), f"{count} en main", 13, MUTED)

    @staticmethod
    def _player(painter: QPainter, player: dict, crest: str, y: int, *, opponent: bool) -> None:
        border = "#bc6771" if opponent else GOLD
        portrait(painter, QRectF(CENTER - 44, y, 88, 85), crest, border, oval=True, width=3)
        panel(painter, QRectF(CENTER - 75, y + 71, 150, 25), QColor("#122029"), border, 9)
        lettering(painter, QRectF(CENTER - 70, y + 71, 140, 25), player["name"], 14, serif=True)
        disc(painter, CENTER + 48, y + 63, str(player["resolve"]), "#812f42", "#ec9a9d", 34)

        deck = QRectF(1001, y + 4, 58, 76)
        for offset in (6, 3, 0):
            card_back(painter, deck.translated(offset, -offset))
        panel(painter, QRectF(1009, y + 27, 42, 30), QColor("#18242b"), "#866645", 8)
        lettering(painter, QRectF(1009, y + 27, 42, 30), str(player["remaining"]), 20, GOLD, serif=True)
        lettering(painter, QRectF(993, y + 81, 77, 20), "Pioche", 12, MUTED)
        for index in range(TURN_ENERGY):
            painter.save()
            painter.translate(917 + index * 24, y + 41)
            painter.rotate(45)
            fill = "#288cc0" if index < player["energy"] else "#223842"
            panel(painter, QRectF(-7, -7, 14, 14), QColor(fill), "#77b7d3", 3)
            painter.restore()
        lettering(painter, QRectF(900, y + 52, 83, 24), f"{player['energy']}/{TURN_ENERGY} énergie", 13, "#a9dcf5")


class BoardView(QWidget):
    action = Signal(dict)
    leave = Signal()

    def __init__(self, stylesheet: str) -> None:
        super().__init__()
        self.style = stylesheet
        self.state: dict | None = None
        self.pending = False
        self.pieces = []
        self.card_buttons: list[HandCard] = []
        self.unit_buttons: dict[int, UnitToken] = {}
        self.opponent_units = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        top = QWidget()
        top.setObjectName("duelHeader")
        header = QHBoxLayout(top)
        header.setContentsMargins(18, 8, 15, 8)
        self.notice = QLabel("En attente de l’état du duel…")
        self.notice.setTextFormat(Qt.TextFormat.PlainText)
        self.notice.setObjectName("duelNotice")
        header.addWidget(self.notice, 1)
        leave_button = QPushButton("Quitter la session")
        leave_button.clicked.connect(self.leave.emit)
        header.addWidget(leave_button)
        layout.addWidget(top)

        self.scene = QGraphicsScene(self)
        self.scene.setSceneRect(0, 0, WIDTH, HEIGHT)
        self.surface = BoardSurface()
        self.scene.addItem(self.surface)
        self.end = QPushButton("Fin du tour")
        self.end.setStyleSheet(self.style)
        self.end.setObjectName("endTurn")
        self.end.setFixedSize(130, 48)
        self.end.clicked.connect(lambda: self._submit("end"))
        self.end_proxy = self.scene.addWidget(self.end)
        self.end_proxy.setPos(962, 325)
        self.end_proxy.setZValue(5)
        self.end_proxy.hide()
        self.view = BattleView(self.scene)
        self.view.dropped.connect(self._drop)
        self.view.drag_started.connect(self._drag_started)
        self.view.setAccessibleName("Plateau du duel de la Taverne")
        layout.addWidget(self.view, 1)

    def set_crests(self, own: str, remote: str) -> None:
        self.surface.crests = (own, remote)

    def reset(self, message: str = "En attente de l’état du duel…") -> None:
        self.state = None
        self.surface.state = None
        self.pending = False
        self.notice.setText(message)
        self.end_proxy.hide()
        self._clear_pieces()
        self.surface.update()

    def show_state(self, state: dict, error: str = "") -> None:
        self.state = state
        self.surface.state = state
        self.pending = False
        self.notice.setText(error or self._turn_text())
        self._render()

    def show_error(self, message: str) -> None:
        self.pending = False
        self.notice.setText(message)
        if self.state is not None:
            self._render()

    def _clear_pieces(self) -> None:
        self.view.cancel_drag()
        self.view.zones.clear()
        self.opponent_units.clear()
        for proxy in self.pieces:
            proxy.hide()
            self.scene.removeItem(proxy)
            proxy.deleteLater()
        self.pieces.clear()
        self.card_buttons.clear()
        self.unit_buttons.clear()

    def _place(self, widget: QWidget, x: float, y: float, z: int = 1):
        proxy = self.scene.addWidget(widget)
        proxy.setPos(x, y)
        proxy.setData(0, z)
        proxy.setZValue(z)
        self.pieces.append(proxy)
        return proxy

    def _active(self) -> bool:
        state = self.state
        return bool(
            state and not self.pending and state["winner"] is None and state["active"] == state["viewer"]
        )

    def _turn_text(self) -> str:
        state = self.state
        winner = state["winner"]
        if winner is not None:
            return "Victoire !" if winner == state["viewer"] else "Défaite."
        turn = "À toi de jouer" if state["active"] == state["viewer"] else "Tour de l’adversaire"
        return f"Duel de la Taverne  ·  {turn}"

    def _render(self) -> None:
        self._clear_pieces()
        self.surface.update()
        viewer = self.state["viewer"]
        own, remote = self.state["players"][viewer], self.state["players"][1 - viewer]
        self.view.setAccessibleDescription(
            f"{own['resolve']} endurance, {own['energy']} énergie, {own['remaining']} en pioche. "
            f"Adversaire : {remote['resolve']} endurance, {remote['energy']} énergie, "
            f"{remote['remaining']} en pioche, {remote['hand_count']} en main."
        )
        self._render_units(remote["board"], 193, friendly=False)
        self._render_units(own["board"], 386, friendly=True)

        self.end_proxy.show()
        self.end.setEnabled(self._active())

        self._render_history()
        hand = own["hand"]
        for index, key in enumerate(hand):
            card = CARDS[key]
            offset = index - (len(hand) - 1) / 2
            button = HandCard(key)
            space = card.effect or len(own["board"]) < BOARD_CAPACITY
            target = card.effect not in {"mend", "rally"} or bool(own["board"])
            allowed = self._active() and card.cost <= own["energy"] and space and target
            button.setEnabled(allowed)
            proxy = self._place(button, CENTER - 63 + offset * 93, 605 + abs(offset) * 4, 10 + index)
            if allowed:
                proxy.setData(DRAG_SOURCE, ["play", index])
            proxy.setTransformOriginPoint(63, 135)
            proxy.setRotation(offset * 5)
            proxy.setScale(.95)
            self.card_buttons.append(button)

        if self._active():
            self.view.zones["play"] = [DropZone(None, OWN_BOARD)]
            self.view.zones["strike"] = [
                DropZone(target, ENEMY_HERO if target == HERO_TARGET
                         else self.opponent_units[target].sceneBoundingRect())
                for target in attack_targets(unit["card"] for unit in remote["board"])
            ]

    def _render_units(self, units: list[dict], y: int, *, friendly: bool) -> None:
        for index, unit in enumerate(units):
            offset = index - (len(units) - 1) / 2
            ready = friendly and unit["ready"] and self._active()
            token = UnitToken(unit, ready)
            proxy = self._place(token, CENTER - 48 + offset * 106, y, 2)
            if ready:
                proxy.setData(DRAG_SOURCE, ["strike", index])
                self.unit_buttons[index] = token
            if not friendly:
                self.opponent_units[index] = proxy

    def _render_history(self) -> None:
        title = QPushButton("Journal")
        title.setStyleSheet(self.style)
        title.setFixedSize(59, 29)
        title.clicked.connect(self._open_history)
        self._place(title, 8, 23)
        for index, event in enumerate(reversed(self.state["history"][-9:])):
            key = next((key for key, card in CARDS.items() if card.name in event), None)
            button = HistoryTile(key, event)
            button.clicked.connect(self._open_history)
            self._place(button, 13, 68 + index * 59)

    def _open_history(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("Journal du duel")
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.resize(455, 345)
        layout = QVBoxLayout(dialog)
        history = QListWidget()
        history.setWordWrap(True)
        history.addItems(self.state["history"])
        history.scrollToBottom()
        layout.addWidget(history)
        dialog.open()

    def _drag_started(self, kind: str) -> None:
        if kind == "play":
            self.notice.setText("Dépose la carte sur ton plateau.")
        else:
            self.notice.setText("Dépose ton unité sur une cible surlignée.")

    def _drop(self, kind: str, index: int, target: object) -> None:
        if not kind:
            self.notice.setText(self._turn_text())
            return
        self._submit(kind, index, target)

    def _submit(self, kind: str, index: int = 0, target: object = None) -> None:
        if not self._active():
            return
        state = self.state
        self.pending = True
        self.end.setEnabled(False)
        self.view.zones.clear()
        intent = {"kind": kind, "revision": state["revision"], "index": index, "target": target}

        # Let Qt finish processing the input event before a new state updates
        # the scene and disposes of the old card widgets.
        QTimer.singleShot(0, self, lambda: self._dispatch(state, intent))

    def _dispatch(self, state: dict, intent: dict) -> None:
        if self.state is state and self.pending:
            self.action.emit(intent)


class HistoryTile(QPushButton):
    def __init__(self, key: str | None, event: str) -> None:
        super().__init__()
        self.key = key
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(49, 49)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(event)
        self.setAccessibleName(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        rect = QRectF(2, 2, 45, 45)
        if self.key:
            portrait(painter, rect, self.key, GOLD if self.underMouse() else "#8f7350")
        else:
            panel(painter, rect, QColor("#233138"), "#7f6746")
            lettering(painter, rect, "↻", 26, GOLD)
