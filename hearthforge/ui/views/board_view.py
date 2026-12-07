"""Plateau standard pour les duels solo et multijoueur."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QElapsedTimer, QPointF, QRectF, QTimer, Qt, Signal, QVariantAnimation, QUrl
from PySide6.QtGui import (
    QColor, QCursor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QShortcut,
    QPolygonF, QRadialGradient,
)
from PySide6.QtMultimedia import QSoundEffect
from PySide6.QtWidgets import (
    QDialog, QFrame, QGraphicsItem, QGraphicsItemGroup, QGraphicsScene, QHBoxLayout, QLabel,
    QListWidget, QMenu, QPushButton, QVBoxLayout, QWidget,
)

from hearthforge.core.card_effects import CARDS, CLASS_POWERS, POWERS
from hearthforge.core.catalog_duel import TARGET_TRIBES
from hearthforge.core.database import art_file
from hearthforge.core.engine import BOARD_CAPACITY, DRAW, HERO_TARGET, OWN_HERO_TARGET, TURN_ENERGY, attack_targets
from hearthforge.ui.widgets.card_widget import trim_card_art
from hearthforge.ui.widgets.battle_view import (
    DRAG_SOURCE, PREVIEW_ART, TRADE_SOURCE, TRADE_TARGET, BattleView, DropZone,
)
from hearthforge.ui.widgets.combat_effects import CombatEffects, Sprite
from hearthforge.ui.widgets.duel_pieces import (
    GOLD, MUTED, HandCard, LocationToken, PowerToken, UnitToken, card_back, disc, lettering, panel, portrait,
)

from hearthforge.ui.widgets.table_backdrop import (
    CENTER, HEIGHT, LOWER_FIELD, STANDARD_HEIGHT, STANDARD_WIDTH, WIDTH, make_standard_backdrop,
)

OWN_BOARD = LOWER_FIELD
ENEMY_BOARD = LOWER_FIELD.translated(0, -161)
ENEMY_Y, PLAYER_Y = 78, 512
HERO_PORTRAIT = QRectF(CENTER - 55, 0, 106, 125)
ENEMY_HERO = HERO_PORTRAIT.translated(0, ENEMY_Y)
OWN_HERO = HERO_PORTRAIT.translated(0, PLAYER_Y)
OWN_DECK = QRectF(964, 387, 79, 123)
TURN_SECONDS = 75
FUSE_SECONDS = 15
BOARD_SCALE = STANDARD_HEIGHT / HEIGHT
BOARD_OFFSET_X = (STANDARD_WIDTH - WIDTH * BOARD_SCALE) / 2


def _scene_rect(rect: QRectF) -> QRectF:
    return QRectF(
        BOARD_OFFSET_X + rect.x() * BOARD_SCALE, rect.y() * BOARD_SCALE,
        rect.width() * BOARD_SCALE, rect.height() * BOARD_SCALE,
    )


def _scene_point(point: QPointF) -> QPointF:
    return QPointF(BOARD_OFFSET_X + point.x() * BOARD_SCALE, point.y() * BOARD_SCALE)


def _draw_deck_pack(painter: QPainter, rect: QRectF, back_id: int | str) -> None:
    """Draw the selected card back flat, at its normal portrait proportions."""
    front_height = rect.height() - 4
    front_width = front_height * (307 / 465)
    front = QRectF(rect.left(), rect.top() + 2, front_width, front_height)
    card_back(painter, front, back_id, border=False)


class EndTurnButton(QPushButton):
    """Elliptical control painted to fit the yellow button on the board art."""

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        painter.setPen(QPen(QColor("#62451e"), 2))
        colors = (("#9c8b60", "#756342") if not self.isEnabled() else
                  (("#fff28b", "#f4b812") if self.underMouse() else ("#ffe979", "#edaa08")))
        gradient = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        gradient.setColorAt(0, QColor(colors[0]))
        gradient.setColorAt(1, QColor(colors[1]))
        painter.setBrush(gradient)
        painter.drawRoundedRect(rect, 14, 14)
        inner = rect.adjusted(4, 3, -4, -3)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor("#fff0ad" if self.isEnabled() else "#b3a57d"), 1.2))
        painter.drawRoundedRect(inner, 11, 11)
        font = self.font()
        font.setFamily("Georgia")
        font.setBold(True)
        font.setPixelSize(10)
        painter.setFont(font)
        painter.setPen(QColor("#24180d" if self.isEnabled() else "#554c39"))
        painter.drawText(rect.adjusted(5, 0, -5, 0), int(Qt.AlignmentFlag.AlignCenter), self.text())
        painter.end()


class BoardSurface(QGraphicsItem):
    def __init__(self) -> None:
        super().__init__()
        self.state: dict | None = None
        self.hero_in_motion: bool | None = None
        self.fuse_progress = 0.0

    def boundingRect(self) -> QRectF:
        return QRectF(0, 0, WIDTH, HEIGHT)

    def paint(self, painter, option, widget=None) -> None:
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        painter.setClipRect(self.boundingRect())
        if self.state is None:
            return

        viewer = self.state["viewer"]
        own, remote = self.state["players"][viewer], self.state["players"][1 - viewer]
        self._opponent_hand(painter, remote["hand_count"], remote.get("card_back", ""))
        self._player(painter, remote, ENEMY_Y, opponent=True)
        self._player(painter, own, PLAYER_Y, opponent=False)
        lettering(painter, QRectF(967, 296, 120, 24), f"Tour {self.state['turn']}", 15, MUTED)
        if not own["hand"]:
            lettering(painter, QRectF(CENTER - 120, 671, 240, 33), "Main vide", 16, MUTED)
        if self.fuse_progress > 0:
            self._draw_fuse(painter)

    def _draw_fuse(self, painter: QPainter) -> None:
        left, right, y = 177.0, 927.0, 343.0
        flame_x = left + (right - left) * min(1.0, max(0.0, self.fuse_progress))
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor("#3a2925"), 5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawLine(QPointF(left, y), QPointF(right, y))
        painter.setPen(QPen(QColor("#c49a68"), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawLine(QPointF(left, y - 2), QPointF(right, y - 2))
        painter.setPen(QPen(QColor("#292428"), 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawLine(QPointF(left, y), QPointF(max(left, flame_x - 8), y))
        glow = QRadialGradient(QPointF(flame_x, y), 19)
        glow.setColorAt(0, QColor(255, 239, 167, 225))
        glow.setColorAt(.28, QColor(255, 149, 43, 175))
        glow.setColorAt(1, QColor(255, 77, 20, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(QRectF(flame_x - 19, y - 19, 38, 38))
        painter.setBrush(QColor("#ffb43e"))
        painter.drawEllipse(QRectF(flame_x - 4, y - 4, 8, 8))
        painter.setBrush(QColor("#fff1c1"))
        painter.drawEllipse(QRectF(flame_x - 1.5, y - 2.5, 3, 5))
        painter.restore()

    @staticmethod
    def _opponent_hand(painter: QPainter, count: int, back_id: int | str = "") -> None:
        for index in range(count):
            offset = index - (count - 1) / 2
            painter.save()
            painter.translate(CENTER + offset * 30, -20 + abs(offset) * 3)
            painter.rotate(-offset * 4.5)
            card_back(painter, QRectF(-31, -13, 62, 86), back_id, border=False)
            painter.restore()
        lettering(painter, QRectF(CENTER + 153, 10, 95, 22), f"{count} en main", 13, MUTED)

    def _player(self, painter: QPainter, player: dict, y: int, *, opponent: bool) -> None:
        border = "#bc6771" if opponent else GOLD
        if self.hero_in_motion is not opponent:
            portrait(painter, HERO_PORTRAIT.translated(0, y),
                     player.get("hero_card") or player.get("hero_skin") or player["crest"], border, arch=True, width=3)
        lettering(painter, QRectF(CENTER - 56, y + 108, 112, 20), player["name"], 13, serif=True)
        disc(painter, CENTER + 48, y + 99, str(player["resolve"]), "#812f42", "#ec9a9d", 34)

        if player["ward"]:
            disc(painter, CENTER - 48, y + 99, str(player["ward"]), "#285867", "#a9e3dc", 30)
        if player.get("armor"):
            disc(painter, CENTER - 48, y + 99, str(player["armor"]), "#364953", "#b3d2e0", 30)
        if player.get("hero_frozen"):
            lettering(painter, QRectF(CENTER - 40, y - 10, 80, 24), "Gelé", 14, "#b0e8ff")
        if player.get("show_corpses", bool(player.get("corpses"))):
            lettering(painter, QRectF(CENTER - 245, y + 65, 155, 23), f"{player['corpses']} cadavre(s)", 13, MUTED)
        if player.get("resurrection_corpse_limit"):
            lettering(painter, QRectF(CENTER + 90, y + 79, 159, 22), "Résurrection prête", 12, MUTED)
        if player.get("hero_attack") or player.get("durability"):
            weapon = QRectF(CENTER - 157, y + 23, 72, 43)
            panel(painter, weapon, QColor("#302837"), "#bc8a59", 8)
            disc(painter, weapon.left() + 19, weapon.center().y(), str(player["hero_attack"]), "#735023", GOLD, 26)
            if player.get("durability"):
                disc(painter, weapon.right() - 19, weapon.center().y(), str(player["durability"]), "#842b3c", "#e79a96", 26)

        deck_x = 964
        deck_y = 181 if opponent else 387
        back_id = player.get("card_back", "")
        if player["remaining"]:
            _draw_deck_pack(painter, QRectF(deck_x, deck_y, 79, 123), back_id)
        plaque = QRectF(deck_x + 87, deck_y + 48, 43, 26)
        panel(painter, plaque, QColor("#18242b"), "#866645", 8)
        lettering(painter, plaque, str(player["remaining"]), 17, GOLD, serif=True)
        crystal_count = min(self.state.get("mana_cap", TURN_ENERGY),
                            max(player.get("max_mana", 0), player["energy"]))
        mana = f"{player['energy']}/{player.get('max_mana', 0)}"
        if opponent:
            lettering(painter, QRectF(703, 43, 53, 22), mana, 13, "#e9f7ff", serif=True)
        else:
            mana_x, mana_y = 790, 695
            lettering(painter, QRectF(mana_x - 64, mana_y - 13, 54, 26), mana, 13,
                      "#e9f7ff", serif=True)
            for index in range(crystal_count):
                center = QPointF(mana_x + index * 22, mana_y)
                active = index < player["energy"]
                locked = player.get("overload_locked", 0)
                fill = QColor("#26a9f4" if active else "#253b50")
                edge = QColor("#a8e8ff" if active else "#627f93")
                if locked and player.get("max_mana", 0) - locked <= index < player.get("max_mana", 0):
                    fill, edge = QColor("#963b8c"), QColor("#f0a3e6")
                hexagon = QPolygonF([
                    QPointF(center.x() - 8, center.y() - 5), QPointF(center.x(), center.y() - 10),
                    QPointF(center.x() + 8, center.y() - 5), QPointF(center.x() + 8, center.y() + 5),
                    QPointF(center.x(), center.y() + 10), QPointF(center.x() - 8, center.y() + 5),
                ])
                painter.setBrush(fill)
                painter.setPen(QPen(edge, 1.8))
                painter.drawPolygon(hexagon)


class BoardView(QWidget):
    action = Signal(dict)
    leave = Signal()
    restart = Signal()
    return_home = Signal()
    abandon = Signal()
    rematch_requested = Signal()
    rematch_response = Signal(bool)

    def __init__(self, stylesheet: str) -> None:
        super().__init__()
        self.style = stylesheet
        self.cards = CARDS
        self.mulligan_choices: set[int] = set()
        self.turn_clock = QElapsedTimer()
        self.turn_timer = QTimer(self)
        self.turn_timer.setInterval(250)
        self.turn_timer.timeout.connect(self._tick_turn)
        self.hand_hover_timer = QTimer(self)
        self.hand_hover_timer.setSingleShot(True)
        self.hand_hover_timer.setInterval(140)
        self.hand_hover_timer.timeout.connect(self._finish_hand_hover)
        self.hand_expanded = False
        self.hand_hovered_card: HandCard | None = None
        self.state: dict | None = None
        self.pending = False
        self.abandoned = False
        self.pieces = []
        self.card_buttons: list[HandCard] = []
        self.unit_buttons: dict[int, UnitToken] = {}
        self.opponent_units = {}
        self.unit_sprites = {}
        self.effects = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.notice = QLabel("En attente de l’état du duel…", self)
        self.notice.setTextFormat(Qt.TextFormat.PlainText)
        self.notice.setObjectName("duelNotice")
        self.notice.hide()
        self.abandon_button = QPushButton("Abandonner la partie", self)
        self.abandon_button.setObjectName("duelAbandon")
        self.abandon_button.setStyleSheet(self.style)
        self.abandon_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.abandon_button.clicked.connect(self.abandon.emit)
        self.abandon_button.hide()
        self.result_overlay = QFrame(self)
        self.result_overlay.setObjectName("duelResultOverlay")
        result_layout = QVBoxLayout(self.result_overlay)
        result_layout.setContentsMargins(26, 22, 26, 22)
        result_layout.setSpacing(14)
        self.result_title = QLabel("", self.result_overlay)
        self.result_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.result_title.setStyleSheet("font: bold 28px Georgia; color: #ffe0a2;")
        result_layout.addWidget(self.result_title)
        self.rematch_button = QPushButton("Proposer une revanche", self.result_overlay)
        self.rematch_button.setStyleSheet(self.style)
        self.rematch_button.clicked.connect(self.rematch_requested.emit)
        self.rematch_button.hide()
        result_layout.addWidget(self.rematch_button)
        self.decline_button = QPushButton("Refuser la revanche", self.result_overlay)
        self.decline_button.setStyleSheet(self.style)
        self.decline_button.clicked.connect(lambda: self.rematch_response.emit(False))
        self.decline_button.hide()
        result_layout.addWidget(self.decline_button)
        self.restart_button = QPushButton("Rejouer · choisir un deck", self.result_overlay)
        self.restart_button.setStyleSheet(self.style)
        self.restart_button.clicked.connect(self.restart.emit)
        result_layout.addWidget(self.restart_button)
        self.home_button = QPushButton("Quitter la session · Accueil", self.result_overlay)
        self.home_button.setStyleSheet(self.style)
        self.home_button.clicked.connect(self.return_home.emit)
        result_layout.addWidget(self.home_button)
        self.result_overlay.setStyleSheet(
            "QFrame#duelResultOverlay { background: rgba(25, 28, 37, 238); "
            "border: 3px solid #d6a65b; border-radius: 16px; }"
        )
        self.result_overlay.setFixedWidth(390)
        self.result_overlay.hide()
        self.abandoned = False
        self.leave_shortcut = QShortcut(Qt.Key.Key_Escape, self)
        self.leave_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.leave_shortcut.activated.connect(self.leave.emit)

        self.scene = QGraphicsScene(self)
        self.scene.setSceneRect(0, 0, STANDARD_WIDTH, STANDARD_HEIGHT)
        self.combat = CombatEffects(self.scene, self)
        self.fuse_sound = QSoundEffect(self)
        fuse_path = Path(__file__).resolve().parents[1] / "assets" / "fuse.wav"
        self.fuse_sound.setSource(QUrl.fromLocalFile(str(fuse_path)))
        self.fuse_sound.setVolume(.24)
        self.fuse_sound.setLoopCount(QSoundEffect.Loop.Infinite.value)
        self.fuse_sound_requested = False
        self.fuse_sound.statusChanged.connect(self._sync_fuse_sound)
        self.background = self.scene.addPixmap(make_standard_backdrop())
        self.background.setZValue(-100)
        self.layer = QGraphicsItemGroup()
        # Groups consume child input by default; keep the scene's controls live.
        self.layer.setHandlesChildEvents(False)
        self.scene.addItem(self.layer)
        self.layer.setPos(BOARD_OFFSET_X, 0)
        self.layer.setScale(BOARD_SCALE)
        self.surface = BoardSurface()
        self.surface.setParentItem(self.layer)
        self.end = EndTurnButton("Fin du tour")
        self.end.setStyleSheet("background: transparent; border: none; padding: 0;")
        self.end.setObjectName("endTurn")
        self.end.setFixedSize(112, 48)
        self.end.clicked.connect(self._confirm_turn)
        self.end_proxy = self.scene.addWidget(self.end)
        self.end_proxy.setParentItem(self.layer)
        self.end_proxy.setPos(900, 322)
        self.end_proxy.setZValue(5)
        self.end_proxy.hide()
        self.view = BattleView(self.scene)
        self.view.dropped.connect(self._drop)
        self.view.drag_started.connect(self._drag_started)
        self.view.setAccessibleName("Plateau Hearthstone")
        layout.addWidget(self.view, 1)

    def reset(self, message: str = "En attente de l’état du duel…") -> None:
        self.state = None
        self.abandoned = False
        self.abandon_button.hide()
        self.result_overlay.hide()
        self.rematch_button.clicked.disconnect()
        self.rematch_button.clicked.connect(self.rematch_requested.emit)
        self.rematch_button.hide()
        self.decline_button.hide()
        self.restart_button.show()
        self.home_button.setText("Quitter la session · Accueil")
        self.surface.state = None
        self.pending = False
        self.notice.setText(message)
        self.turn_timer.stop()
        self._clear_fuse()
        self.mulligan_choices.clear()
        self.end_proxy.hide()
        self.combat.clear()
        self._clear_effects()
        self._clear_pieces()
        self.surface.update()

    def show_state(self, state: dict, error: str = "") -> None:
        previous = self.state
        advance = previous is not None and previous["revision"] < state["revision"]
        consecutive = advance and state["revision"] == previous["revision"] + 1
        visual_events = (state.get("motion") or {}).get("visual_events", ()) if consecutive else ()
        self.combat.clear()
        cue = self._capture_combat(state.get("motion")) if consecutive else None
        self.state = state
        self.surface.state = state
        self.pending = False
        if self._local_turn() and state.get("max_health") == 30:
            if previous is None or previous["turn"] != state["turn"]:
                self.turn_clock.start()
                self.turn_timer.start()
        else:
            self.turn_timer.stop()
            self._clear_fuse()
        self.notice.setText(error or self._turn_text())
        self._render()
        self.abandon_button.setVisible(state.get("winner") is None and not self.abandoned)
        self._position_abandon_button()
        if state.get("winner") is not None:
            self.turn_timer.stop()
            self._clear_fuse()
            winner = state["winner"]
            self.result_title.setText(
                "Égalité !" if winner == DRAW else
                "Victoire !" if winner == state["viewer"] else "Défaite"
            )
            self.end_proxy.hide()
            self.result_overlay.adjustSize()
            self._position_result_overlay()
            self.result_overlay.show()
            self.result_overlay.raise_()
        elif not self.abandoned:
            self.result_overlay.hide()
        if cue is not None:
            self._play_combat(*cue)
        if visual_events:
            self._play_visual_events(visual_events)
        if advance:
            for index, player in enumerate(state["players"]):
                damage = previous["players"][index]["resolve"] - player["resolve"]
                if damage > 0:
                    y = PLAYER_Y if index == state["viewer"] else ENEMY_Y
                    self._float_damage(damage, y)

    def _play_visual_events(self, events: list[dict] | tuple[dict, ...]) -> None:
        viewer = self.state["viewer"]
        for index, event in enumerate(events):
            actor = event["actor"]
            local = actor == viewer
            key = event.get("card")
            face_up = event["kind"] == "play" or local
            if face_up and key:
                card = self.cards.get(key)
                path = art_file(key)
                if not path.is_file() and card and card.art_id:
                    path = art_file(card.art_id)
                image = trim_card_art(QPixmap(str(path))) if path.is_file() else QPixmap()
            else:
                image = QPixmap()
            if image.isNull():
                image = QPixmap(130, 190)
                image.fill(Qt.GlobalColor.transparent)
                painter = QPainter(image)
                card_back(painter, QRectF(2, 2, 126, 186))
                painter.end()
            image = image.scaled(130, 190, Qt.AspectRatioMode.KeepAspectRatio,
                                 Qt.TransformationMode.SmoothTransformation)

            if event["kind"] == "play":
                hero_y = PLAYER_Y + 45 if local else ENEMY_Y + 45
                board_y = LOWER_FIELD.center().y() if local else ENEMY_BOARD.center().y()
                origin = _scene_point(QPointF(CENTER, hero_y))
                destination = _scene_point(QPointF(CENTER, board_y + index * 6))
            elif local:
                origin = _scene_point(OWN_DECK.center())
                destination = _scene_point(QPointF(CENTER + index * 10, 666))
            else:
                origin = _scene_point(QPointF(1032, 261))
                destination = _scene_point(QPointF(CENTER + index * 10, 20))
            self.combat.fly_card(image, origin, destination)

    def show_error(self, message: str) -> None:
        self.pending = False
        self.notice.setText(message)
        if self.state is not None:
            self.combat.clear()
            self._render()

    def _clear_pieces(self) -> None:
        self.hand_hover_timer.stop()
        self.hand_expanded = False
        self.hand_hovered_card = None
        self.view.cancel_drag()
        self.view.zones.clear()
        self.opponent_units.clear()
        self.unit_sprites.clear()
        for proxy in self.pieces:
            proxy.hide()
            self.scene.removeItem(proxy)
            proxy.deleteLater()
        self.pieces.clear()
        self.card_buttons.clear()
        self.unit_buttons.clear()

    def _place(self, widget: QWidget, x: float, y: float, z: int = 1):
        proxy = self.scene.addWidget(widget)
        proxy.setParentItem(self.layer)
        proxy.setPos(x, y)
        proxy.setToolTip(widget.toolTip())
        proxy.setData(0, z)
        proxy.setZValue(z)
        self.pieces.append(proxy)
        return proxy

    def _local_turn(self) -> bool:
        state = self.state
        return bool(
            state and not state.get("preparing")
            and not state.get("yogg_controls_turn")
            and state["winner"] is None and state["active"] == state["viewer"]
        )

    def _active(self) -> bool:
        return self._local_turn() and not self.abandoned and not self.pending and not self.state.get("choosing")

    def show_abandon_screen(self, *, human_opponent: bool) -> None:
        if self.state is None:
            return
        self.abandoned = True
        self.abandon_button.hide()
        self.turn_timer.stop()
        self._clear_fuse()
        self.end_proxy.hide()
        self.result_title.setText("Partie abandonnée")
        self.rematch_button.setText("Proposer une revanche" if human_opponent else "Relancer contre l’IA")
        self.rematch_button.clicked.disconnect()
        self.rematch_button.clicked.connect(
            self.rematch_requested.emit if human_opponent else self.restart.emit
        )
        self.rematch_button.show()
        self.decline_button.hide()
        self.restart_button.hide()
        self.home_button.show()
        self.home_button.setText("Revenir à l’accueil")
        self.result_overlay.adjustSize()
        self._position_result_overlay()
        self.result_overlay.show()
        self.result_overlay.raise_()

    def show_rematch_offer(self) -> None:
        self.abandoned = True
        self.abandon_button.hide()
        self.turn_timer.stop()
        self._clear_fuse()
        self.end_proxy.hide()
        self.result_title.setText("L’adversaire propose une revanche")
        self.rematch_button.setText("Accepter la revanche")
        self.rematch_button.clicked.disconnect()
        self.rematch_button.clicked.connect(lambda: self.rematch_response.emit(True))
        self.rematch_button.show()
        self.decline_button.show()
        self.restart_button.hide()
        self.home_button.setText("Revenir à l’accueil")
        self.result_overlay.adjustSize()
        self._position_result_overlay()
        self.result_overlay.show()
        self.result_overlay.raise_()

    def show_rematch_declined(self) -> None:
        self.result_title.setText("La revanche a été refusée")
        self.rematch_button.setText("Proposer une revanche")
        self.rematch_button.clicked.disconnect()
        self.rematch_button.clicked.connect(self.rematch_requested.emit)
        self.rematch_button.show()
        self.decline_button.hide()
        self.rematch_button.setEnabled(True)
        self.restart_button.hide()
        self.home_button.setText("Revenir à l’accueil")
        self.home_button.clicked.disconnect()
        self.home_button.clicked.connect(self.return_home.emit)
        self.result_overlay.adjustSize()
        self._position_result_overlay()
        self.result_overlay.show()
        self.result_overlay.raise_()

    def show_local_rematch_declined(self) -> None:
        self.result_title.setText("Tu as refusé la revanche")
        self.rematch_button.hide()
        self.decline_button.hide()
        self.restart_button.hide()
        self.home_button.setText("Revenir à l’accueil")
        self.result_overlay.adjustSize()
        self._position_result_overlay()
        self.result_overlay.show()
        self.result_overlay.raise_()

    def _turn_text(self) -> str:
        state = self.state
        if state.get("mulligan"):
            return "Sélectionne les cartes à remplacer, puis valide ta main."
        if state.get("preparing"):
            return "En attente du choix des cartes de départ."
        if state.get("yogg_controls_turn") and state["winner"] is None:
            return "Yogg-Saron joue le tour supplémentaire."
        if self._local_turn() and state["players"][state["viewer"]].get("minions_only"):
            return "Seuls les serviteurs peuvent être joués ce tour."
        if state.get("choices"):
            if state.get("holmes_investigating"):
                return "Choisis secrètement une carte que l’adversaire pourrait jouer au prochain tour."
            if state.get("augur_choosing"):
                return "Choisis secrètement la carte que l’adversaire défaussera à la mort de l’Augure."
            if state.get("adapting"):
                return "Choisis une adaptation pour ton serviteur."
            if state.get("hand_choice_action") == "give":
                return "Choisis une des cartes piochées à donner à ton adversaire."
            if state.get("hand_choice_action") == "shuffle":
                return "Choisis une carte à remettre dans ton deck."
            if state.get("hand_choice_action") == "coin":
                return "Choisis une carte de ta main à transformer en La pièce."
            if state.get("earth_roar_slots"):
                if amount := state.get("steal_health_amount"):
                    return f"Choisis un serviteur adverse à qui voler jusqu’à {amount} PV."
                return "Rugissement terrestre · Choisis un autre serviteur adverse."
            if state.get("choice_targets"):
                return "Choisis une capacité de C’Thun."
            if state.get("temporary_choice"):
                return "Découverte · La carte choisie est temporaire."
            if state.get("choice_discount"):
                return f"Découverte · La carte choisie coûte {state['choice_discount']} mana de moins."
            return "Découverte · Choisis une carte."
        winner = state["winner"]
        if winner == DRAW:
            return "Égalité."
        if winner is not None:
            return "Victoire !" if winner == state["viewer"] else "Défaite."
        turn = "À toi de jouer" if state["active"] == state["viewer"] else "Tour de l’adversaire"
        return f"Standard  ·  {turn}"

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
        self._render_units(remote, 208, friendly=False)
        self._render_units(own, 369, friendly=True)
        self.power_button = None
        if not self.state.get("preparing"):
            self._render_power(remote, ENEMY_Y, local=False)
            self.power_button = self._render_power(own, PLAYER_Y, local=True, enemy_count=len(remote["board"]))
            self._render_hero_effects(remote, ENEMY_Y)
            self._render_hero_effects(own, PLAYER_Y)
            self._render_auras(remote, ENEMY_Y)
            self._render_auras(own, PLAYER_Y)

        if self._active():
            hidden = {index for index, unit in enumerate(remote["board"])
                      if unit.get("stealth") or unit.get("immune") or unit.get("dormant")}
            silenced = {index for index, unit in enumerate(remote["board"])
                        if unit.get("silenced") or unit.get("stolen_taunt")}
            granted_taunt = {index for index, unit in enumerate(remote["board"]) if unit.get("granted_taunt")}
            strike_zones = [
                DropZone(target, _scene_rect(ENEMY_HERO) if target == HERO_TARGET
                         else self.opponent_units[target].sceneBoundingRect())
                for target in attack_targets((unit["card"] for unit in remote["board"]), self.cards,
                                             hidden, silenced, granted_taunt, ignore_taunt=own.get("ignores_taunt", False))
                if target != HERO_TARGET or not remote.get("hero_immune")
            ]
            self.view.zones["strike"] = strike_zones
            self.view.zones["rush"] = [zone for zone in strike_zones if zone.target != HERO_TARGET]
            self.view.zones["hero_strike"] = strike_zones
            self.view.zones["play"] = [DropZone(None, _scene_rect(OWN_BOARD))]
            self.view.zones["place_unit"] = self._placement_zones(len(own["board"]))
            board_limit = self.state.get("board_limit", BOARD_CAPACITY)
            either_side = []
            if len(own["board"]) + len(own.get("locations", ())) < board_limit:
                either_side.extend(self.view.zones["place_unit"])
            if len(remote["board"]) + len(remote.get("locations", ())) < board_limit:
                either_side.extend(self._placement_zones(len(remote["board"]), friendly=False))
            self.view.zones["place_on_either_board"] = either_side
            for kind in ("any_unit", "any_character", "enemy_unit", "enemy_character", "wounded_unit"):
                self.view.zones[kind] = self._spell_zones(kind)
            self.view.zones["location_target"] = self._spell_zones("any_unit", respect_elusive=False)
            if own["energy"]:
                self.view.zones[TRADE_TARGET] = [
                    DropZone(TRADE_TARGET, _scene_rect(OWN_DECK.adjusted(-8, -8, 8, 8)))
                ]

        if self._active() and own.get("hero_attack") and not own["hero_attacked"] and not own.get("hero_frozen"):
            text = f"Glisse ton héros vers une cible · {own['hero_attack']} ATQ"
            if own.get("durability"):
                text += f" · {own['durability']} DUR"
            attack = QPushButton()
            attack.setFixedSize(88, 85)
            attack.setAccessibleName(text)
            attack.setToolTip(text)
            attack.setCursor(Qt.CursorShape.PointingHandCursor)
            attack.setStyleSheet("background: transparent; border: 2px solid #91ed83; border-radius: 40px;")
            proxy = self._place(attack, CENTER - 44, PLAYER_Y, 3)
            proxy.setData(DRAG_SOURCE, ["hero_strike", 0])

        self.end_proxy.show()
        choosing = self.state.get("mulligan", False)
        self.end.setText("Valider la main" if choosing else "Fin du tour")
        self.end.setEnabled(self._active() or (choosing and not self.pending))

        self._render_history()
        if own.get("can_say_sorry") and state.get("winner") is None:
            sorry = QPushButton("Pardon !")
            sorry.setFixedSize(84, 28)
            sorry.setEnabled(not self.pending)
            sorry.clicked.connect(lambda: self._submit("say_sorry"))
            self._place(sorry, CENTER - 245, PLAYER_Y + 18, 3)
        hand = own["hand"]
        costs = own.get("hand_costs", [self.cards[key].cost for key in hand])
        resources = own.get("hand_resources", ["health" if self.cards[key].pays_health else "mana" for key in hand])
        for index, key in enumerate(hand):
            card = self.cards[key]
            offset = index - (len(hand) - 1) / 2
            button = HandCard(key, self.cards, cost=costs[index], resource=resources[index])
            button.setToolTip("")
            button.setProperty("handHoverEnabled", not choosing)
            space = (card.effect not in {"", "location"} or len(own["board"]) + len(own.get("locations", ()))
                     < self.state.get("board_limit", BOARD_CAPACITY))
            if card.playable_on_enemy_board:
                space = bool(self.view.zones.get("place_on_either_board"))
            target = card.effect not in {"mend", "rally"} or bool(own["board"])
            spell = card.upgraded_spell if card.upgraded_spell and own.get("max_mana", 0) >= card.manathirst else card.spell
            drag_kind = (spell.targets if spell and card.effect == "catalog_spell" else "") or "play"
            if spell and spell.kind == "herald_sinestra_damage" and not own.get("combo_active"):
                drag_kind = "play"
            if not card.effect:
                drag_kind = "place_on_either_board" if card.playable_on_enemy_board else "place_unit"
            available = {"health": own["resolve"] - 1, "corpses": own.get("corpses", 0), "mana": own["energy"]}
            affordable = costs[index] <= available[resources[index]]
            allowed = (self._active() and affordable and space and target and not (own.get("minions_only") and card.effect)
                       and card.prepared_turn != self.state["turn"]
                       and not (spell and spell.kind in {"shifting_scroll", "untransformed_shadow_of_demise"})
                       and bool(self.view.zones.get(drag_kind)))
            if card.effect == "secret":
                active_secrets = own.get("secrets", ())
                allowed = allowed and len(active_secrets) < 5 and all(
                    self.cards[key].spell.kind != card.spell.kind for key in active_secrets
                )
            button.setProperty("playableInHand", allowed and not choosing)
            deck_action = ((card.tradeable and own["remaining"])
                           or (card.preparable and card.prepared_turn is None and costs[index] > 1))
            trade = bool(deck_action and self.view.zones.get(TRADE_TARGET))
            button.setEnabled(allowed or trade or choosing)
            if choosing:
                button.setCheckable(True)
                button.setChecked(index in self.mulligan_choices)
                button.toggled.connect(lambda checked, slot=index: self._select_mulligan(slot, checked))
            if choosing:
                base_scale = 1.15
                x = CENTER - button.width() / 2 + offset * 132
                y, z = 300, 50 + index
            else:
                base_scale = .76
                base_width = button.width() * base_scale
                spacing = min(86, (300 - base_width) / max(1, len(hand) - 1))
                x = CENTER - button.width() / 2 + offset * spacing
                y, z = 592, 10 + index
            proxy = self._place(button, x, y, z)
            if allowed or trade:
                proxy.setData(DRAG_SOURCE, [drag_kind if allowed else "trade_only", index])
            if trade:
                proxy.setData(TRADE_SOURCE, True)
            proxy.setTransformOriginPoint(button.width() / 2, button.height() - 5)
            proxy.setData(4, 0 if choosing else offset * 5)
            proxy.setRotation(0 if choosing else offset * 5)
            proxy.setScale(base_scale)
            proxy.setData(5, base_scale)
            proxy.setData(7, index)
            proxy.setData(8, QPointF(x, y))
            if not choosing:
                button.hover_changed.connect(
                    lambda entered, hand_card=button: self._hand_card_hover(hand_card, entered)
                )
            self.card_buttons.append(button)
        choices = self.state.get("choices", ())
        if self.state.get("rewind_available") and self._local_turn():
            for offset, label, action in (
                (-158, "Garder le résultat", "keep_timeline"), (8, "Rembobiner", "rewind"),
            ):
                button = QPushButton(label)
                button.clicked.connect(lambda _checked=False, kind=action: self._submit(kind))
                self._place(button, CENTER + offset, 275, 110)
        elif choices:
            earth_roar_slots = self.state.get("earth_roar_slots", ())
            for index, key in enumerate(choices):
                if earth_roar_slots:
                    slot = earth_roar_slots[index]
                    unit = remote["board"][slot]
                    button = QPushButton(f"{slot + 1} · {self.cards[key].name}\n{unit['health']} PV")
                    button.setFixedWidth(134)
                else:
                    discount = self.state.get("choice_discount", 0)
                    button = HandCard(key, self.cards, cost=max(0, self.cards[key].cost - discount))
                button.clicked.connect(lambda _checked=False, slot=index: self._select_board_choice(slot))
                offset = index - (len(choices) - 1) / 2
                self._place(button, CENTER - 63 + offset * 145, 275, 110)

    def _hand_card_hover(self, card: HandCard, entered: bool) -> None:
        if entered:
            self.hand_hover_timer.stop()
            self.hand_expanded = True
            self.hand_hovered_card = card
            self._layout_hand(expanded=True)
        elif self.hand_hovered_card is card:
            self.hand_hovered_card = None
            self.hand_hover_timer.start()

    def _finish_hand_hover(self) -> None:
        if not self.hand_expanded:
            return
        viewport_pos = self.view.viewport().mapFromGlobal(QCursor.pos())
        scene_pos = self.view.mapToScene(viewport_pos)
        hand_pos = self.layer.mapFromScene(scene_pos)
        proxies = [card.graphicsProxyWidget() for card in self.card_buttons]
        proxies = [proxy for proxy in proxies if proxy is not None]
        hand_bounds = QRectF()
        for proxy in proxies:
            bounds = proxy.mapRectToItem(self.layer, proxy.boundingRect())
            hand_bounds = bounds if hand_bounds.isNull() else hand_bounds.united(bounds)
        if hand_bounds.adjusted(-16, -14, 16, 14).contains(hand_pos):
            hovered = None
            for proxy in sorted(proxies, key=lambda item: item.zValue(), reverse=True):
                if proxy.contains(proxy.mapFromScene(scene_pos)):
                    hovered = proxy.widget()
                    break
            self.hand_hovered_card = hovered if isinstance(hovered, HandCard) else None
            self._layout_hand(expanded=True)
            return
        self.hand_expanded = False
        self.hand_hovered_card = None
        self._layout_hand(expanded=False)

    def _layout_hand(self, *, expanded: bool) -> None:
        count = len(self.card_buttons)
        if not count:
            return
        if expanded:
            group_scale = 1.28
            spacing = min(110, (940 - self.card_buttons[0].width() * group_scale) / max(1, count - 1))
        for index, card in enumerate(self.card_buttons):
            proxy = card.graphicsProxyWidget()
            if proxy is None:
                continue
            if expanded:
                offset = index - (count - 1) / 2
                x = CENTER - card.width() / 2 + offset * spacing
                proxy.setPos(x, 592)
                proxy.setRotation(0)
                if card is self.hand_hovered_card:
                    proxy.setScale(1.62)
                    proxy.setZValue(120)
                else:
                    proxy.setScale(group_scale)
                    proxy.setZValue(40 + index)
            else:
                base_pos = proxy.data(8)
                proxy.setPos(base_pos if isinstance(base_pos, QPointF) else QPointF(proxy.pos()))
                proxy.setScale(proxy.data(5) or .76)
                proxy.setRotation(proxy.data(4) or 0)
                proxy.setZValue(proxy.data(0))

    def _render_hero_effects(self, player: dict, y: int) -> None:
        progress = player.get("equilibrium_remaining", {})
        storm = player.get("storm_gates_remaining", 0)
        lost_city = player.get("lost_city_remaining", 0)
        sequence = player.get("forbidden_sequence_remaining", 0)
        food_chain = player.get("food_chain_remaining", ())
        if progress or storm or lost_city or sequence or food_chain:
            labels = {"HOLY": "Sacré", "SHADOW": "Ombre"}
            entries = [f"{labels[school]} {count}" for school, count in progress.items()]
            if storm:
                entries.append(f"Assaut {storm}")
            if lost_city:
                entries.append(f"Cité perdue · {lost_city} tour(s)")
            if sequence:
                entries.append(f"Séquence interdite · {sequence} Découverte(s)")
            if food_chain:
                entries.append("Chaîne alimentaire · " + ", ".join(map(str, food_chain)) + " ATQ")
            remaining = " · ".join(entries)
            quest = QLabel(remaining)
            quest.setStyleSheet("color: #ffe6a3; background: #503a24; border-radius: 6px; padding: 3px 8px;")
            quest.setToolTip("Quêtes en cours — cartes restant à jouer")
            self._place(quest, CENTER - 171, y + 48, 4)
        count = player.get("secret_count", 0)
        if not count:
            return
        badge = QLabel(f"Secrets · {count}")
        badge.setStyleSheet("color: #f2caff; background: #482953; border-radius: 6px; padding: 3px 8px;")
        badge.setToolTip("\n".join(self.cards[key].name for key in player.get("secrets", ()))
                         or "Secrets adverses face cachée")
        self._place(badge, CENTER - 171, y + 73, 4)

    def _render_auras(self, player: dict, y: int) -> None:
        active = [(name, turns) for name, durations in player.get("auras", {}).items() for turns in durations]
        scheduled = player.get("start_effects", ())
        if not active and not scheduled:
            return
        counts = [f"Auras · {len(active)}"] if active else []
        if scheduled:
            counts.append(f"À venir · {len(scheduled)}")
        badge = QLabel("   ".join(counts))
        badge.setStyleSheet("color: #f9e3b2; background: #624823; border-radius: 6px; padding: 3px 8px;")
        badge.setToolTip("\n".join([*(f"{name} · {turns} tour(s)" for name, turns in active),
                                   *(f"{name} · prochain tour" for name in scheduled)]))
        self._place(badge, CENTER + 165, y + 73, 4)

    def _placement_zones(self, count: int, *, friendly: bool = True) -> list[DropZone]:
        board = _scene_rect(OWN_BOARD if friendly else ENEMY_BOARD)
        centers = [self.unit_sprites[(friendly, index)].sceneBoundingRect().center().x() for index in range(count)]
        edges = [board.left(), *centers, board.right()]
        return [
            DropZone(index if friendly else f"enemy:{index}", QRectF(left, board.top(), right - left, board.height()))
            for index, (left, right) in enumerate(zip(edges, edges[1:]))
        ]

    def _spell_zones(self, targets: str, *, respect_elusive: bool = True) -> list[DropZone]:
        viewer = self.state["viewer"]
        zones = []
        for (friendly, index), proxy in self.unit_sprites.items():
            if targets == "any_hero":
                break
            unit = self.state["players"][viewer if friendly else 1 - viewer]["board"][index]
            if unit.get("dormant"):
                continue
            if targets == "wounded_unit" and unit["health"] >= unit.get("max_health", self.cards[unit["card"]].health):
                continue
            if (friendly and targets.startswith("enemy_")) or (not friendly and (unit.get("stealth") or unit.get("immune"))):
                continue
            if not friendly and targets.startswith("friendly_"):
                continue
            if (tribe := TARGET_TRIBES.get(targets)) and not self.cards[unit["card"]].minion_types & {tribe, "ALL"}:
                continue
            if targets == "friendly_deathrattle" and not unit.get("deathrattle"):
                continue
            if respect_elusive and unit.get("elusive"):
                continue
            zones.append(DropZone(f"own:{index}" if friendly else index, proxy.sceneBoundingRect()))
        if targets in {"any_character", "any_hero"} and not (
            respect_elusive and self.state["players"][viewer].get("hero_elusive")
        ):
            zones.append(DropZone(OWN_HERO_TARGET, _scene_rect(OWN_HERO)))
        if ((targets.endswith("_character") or targets == "any_hero")
                and not self.state["players"][1 - viewer].get("hero_immune")
                and not (respect_elusive and self.state["players"][1 - viewer].get("hero_elusive"))):
            zones.append(DropZone(HERO_TARGET, _scene_rect(ENEMY_HERO)))
        return zones

    def _render_power(self, player: dict, y: int, *, local: bool, enemy_count: int = 0) -> PowerToken | None:
        if passive_powers := player.get("passive_powers"):
            primary = None
            for index, key in enumerate(passive_powers):
                token = PowerToken(key, False, False, local)
                power_x = 610
                power_y = 554 if local else 88
                proxy = self._place(token, power_x + 84 * index, power_y, 20 if local else 3)
                proxy.setToolTip(token.toolTip())
                if index == 0:
                    primary = token
            return primary
        power_key = player.get("power_key") or player.get("hero_card") or player["crest"]
        power = CLASS_POWERS.get(power_key) or POWERS.get(power_key)
        if power is None:
            return None
        allowed = (
            local and self._active() and not player["power_used"] and player["energy"] >= (
                power.cost if player.get("power_cost") is None else player["power_cost"]
            )
            and (not power.targets_unit or enemy_count > 0)
            and (power.kind not in {"recruit", "dk", "totem", "inferno"}
                 or len(player["board"]) + len(player.get("locations", ()))
                 < self.state.get("board_limit", BOARD_CAPACITY))
        )
        token = PowerToken(power_key, player["power_used"], allowed, local, cost=player.get("power_cost"),
                           damage=player.get("power_damage"))
        proxy = self._place(token, 610, 554 if local else 88, 20 if local else 3)
        proxy.setToolTip(token.toolTip())
        if allowed:
            if power.targets:
                proxy.setData(DRAG_SOURCE, ["power", 0])
                self.view.zones["power"] = self._spell_zones(power.targets)
            elif power.targets_unit:
                proxy.setData(DRAG_SOURCE, ["power", 0])
                remote = self.state["players"][1 - self.state["viewer"]]
                self.view.zones["power"] = [
                    DropZone(index, target.sceneBoundingRect()) for index, target in self.opponent_units.items()
                    if not any(remote["board"][index].get(flag) for flag in ("stealth", "elusive", "immune", "dormant"))
                ]
            else:
                token.clicked.connect(lambda: self._submit("power"))
        return token

    def _float_damage(self, damage: int, y: int) -> None:
        item = self.scene.addSimpleText(f"−{damage}", QFont("Georgia", 21, QFont.Weight.Bold))
        item.setBrush(QColor("#ffe5a1"))
        item.setPen(QPen(QColor("#7e3425"), 1.1))
        item.setZValue(95)
        item.setParentItem(self.layer)
        item.setPos(CENTER - 27, y + 22)
        animation = QVariantAnimation(self)
        animation.setStartValue(0.0)
        animation.setEndValue(1.0)
        animation.setDuration(640)
        animation.valueChanged.connect(
            lambda step: (item.setY(y + 22 - step * 29), item.setOpacity(1 - step ** 2))
        )
        self.effects[animation] = item
        animation.finished.connect(lambda: self._remove_effect(animation))
        animation.start()

    def _remove_effect(self, animation: QVariantAnimation) -> None:
        self.scene.removeItem(self.effects.pop(animation))
        animation.deleteLater()

    def _clear_effects(self) -> None:
        for animation in tuple(self.effects):
            animation.stop()
            self._remove_effect(animation)

    def _render_units(self, player: dict, y: int, *, friendly: bool) -> None:
        units, locations = player["board"], player.get("locations", ())
        center = (len(units) + len(locations) - 1) / 2
        for index, unit in enumerate(units):
            offset = index - center
            ready = friendly and unit["ready"] and unit["attack"] > 0 and self._active()
            token = UnitToken(unit, ready, self.cards)
            proxy = self._place(token, CENTER - 48 + offset * 106, y, 2)
            art_path = art_file(unit["card"])
            if not art_path.is_file() and self.cards[unit["card"]].art_id:
                art_path = art_file(self.cards[unit["card"]].art_id)
            if art_path.is_file():
                proxy.setData(PREVIEW_ART, str(art_path))
            self.unit_sprites[(friendly, index)] = proxy
            if ready:
                proxy.setData(DRAG_SOURCE, ["rush" if unit.get("rush_only") else "strike", index])
                self.unit_buttons[index] = token
            if friendly and self._active() and unit.get("abilities"):
                token.setEnabled(True)
                token.clicked.connect(lambda _checked=False, slot=index: self._choose_old_god_ability(slot))
            if not friendly:
                self.opponent_units[index] = proxy
        for index, location in enumerate(locations):
            card = self.cards[location["card"]]
            ready = friendly and self._active() and location["ready"]
            button = LocationToken(location["card"], location["durability"], ready, self.cards)
            proxy = self._place(button, CENTER - 48 + (len(units) + index - center) * 106, y, 2)
            proxy.setToolTip(button.toolTip())
            art_path = art_file(card.art_id or location["card"])
            if art_path.is_file():
                proxy.setData(PREVIEW_ART, str(art_path))
            if card.spell.targets:
                proxy.setData(DRAG_SOURCE, ["location_target", index])
            else:
                button.clicked.connect(lambda _checked=False, slot=index: self._submit("location", slot))

    def _capture_combat(self, motion: dict | None):
        if motion is None:
            return None
        actor = motion["actor"]
        friendly = self.state["viewer"] == actor
        deaths = motion.get("deaths", [])
        glyphs = {}

        def unit_snapshot(side: bool, slot: int) -> Sprite | None:
            key = side, slot
            proxy = self.unit_sprites.get(key)
            if proxy is not None and key not in glyphs:
                glyphs[key] = Sprite(proxy.widget().grab(), proxy.sceneBoundingRect().center())
            return glyphs.get(key)

        source = target = None
        origin, destination = motion.get("source"), motion.get("target")
        if origin == HERO_TARGET:
            y = PLAYER_Y if friendly else ENEMY_Y
            art = QPixmap(90, 88)
            art.fill(Qt.GlobalColor.transparent)
            painter = QPainter(art)
            painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
            portrait(painter, QRectF(2, 2, 86, 84), self.state["players"][actor]["crest"],
                     GOLD, oval=True, width=3)
            painter.end()
            source = Sprite(art, _scene_point(QPointF(CENTER, y + 42)))
        elif origin is not None:
            source = unit_snapshot(friendly, origin)

        if destination == HERO_TARGET:
            target = _scene_point(QPointF(CENTER, (ENEMY_Y if friendly else PLAYER_Y) + 42))
        elif destination is not None:
            proxy = self.unit_sprites.get((not friendly, destination))
            if proxy is not None:
                target = proxy.sceneBoundingRect().center()

        dead = [
            sprite for seat, slot in deaths
            if (sprite := unit_snapshot(seat == self.state["viewer"], slot)) is not None
        ]
        attacker_died = [actor, origin] in deaths
        return source, target, dead, attacker_died, motion.get("cue"), friendly, origin

    def _play_combat(self, source, target, dead, attacker_died, cue, friendly, origin) -> None:
        hidden = None
        hero_moves = source is not None and target is not None and origin == HERO_TARGET
        if hero_moves:
            self.surface.hero_in_motion = not friendly
            self.surface.update()
        elif source is not None and target is not None and not attacker_died:
            hidden = self.unit_sprites.get((friendly, origin))
            if hidden is not None:
                hidden.hide()

        def restore() -> None:
            if hidden is not None:
                hidden.show()
            if hero_moves:
                self.surface.hero_in_motion = None
                self.surface.update()

        self.combat.play(source, target, dead, attacker_died, cue, restore)

    def _render_history(self) -> None:
        title = QPushButton("Journal")
        title.setStyleSheet(self.style)
        title.setFixedSize(59, 29)
        title.clicked.connect(self._open_history)
        self._place(title, 76, 177)
        for index, event in enumerate(reversed(self.state["history"][-6:])):
            key = next((key for key, card in self.cards.items() if card.name in event), None)
            button = HistoryTile(key, event)
            button.clicked.connect(self._open_history)
            self._place(button, 85, 220 + index * 38)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._position_result_overlay()
        self._position_abandon_button()

    def _position_abandon_button(self) -> None:
        if hasattr(self, "abandon_button"):
            self.abandon_button.adjustSize()
            self.abandon_button.setFixedSize(max(126, self.abandon_button.sizeHint().width()), 34)
            self.abandon_button.move(self.width() - self.abandon_button.width() - 18, 14)
            self.abandon_button.raise_()

    def _position_result_overlay(self) -> None:
        if hasattr(self, "result_overlay"):
            self.result_overlay.move(
                (self.width() - self.result_overlay.width()) // 2,
                (self.height() - self.result_overlay.height()) // 2,
            )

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
        elif kind == "place_unit":
            self.notice.setText("Dépose le serviteur à l’emplacement voulu.")
        elif kind == "place_on_either_board":
            self.notice.setText("Dépose le serviteur sur l’un des deux plateaux.")
        elif kind == "power":
            self.notice.setText("Dépose le pouvoir sur une cible surlignée.")
        elif kind in {"any_unit", "any_character", "enemy_unit", "enemy_character", "wounded_unit"}:
            self.notice.setText("Lance le sort sur une cible surlignée.")
        elif kind == "location_target":
            self.notice.setText("Glisse le lieu sur une cible surlignée.")
        elif kind == "trade_only":
            self.notice.setText("Glisse la carte sur ta pioche pour l’échanger contre 1 mana.")
        else:
            self.notice.setText("Dépose l’attaquant sur une cible surlignée.")

    def _drop(self, kind: str, index: int, target: object) -> None:
        if not kind:
            self.notice.setText(self._turn_text())
            return
        if kind == "place_on_either_board":
            kind = "play"
        elif kind == "place_unit":
            state = self.state
            own = state["players"][state["viewer"]]
            card = self.cards[own["hand"][index]]
            if card.options:
                options = [slot for slot, branch in enumerate(card.options) if branch.corpse_cost <= own["corpses"]]
                if len(options) > 1:
                    self._choose_spell_option(index, card.options, card.option_labels, placement=target,
                                              available_options=options)
                    return
            hand_targets = own.get("hand_battlecry_targets")
            targets = hand_targets[index] if hand_targets is not None else card.battlecry and card.battlecry.targets
            if targets:
                self._choose_battlecry_target(index, target, targets)
                return
            kind = "play"
        elif kind in {"any_unit", "any_character", "enemy_unit", "enemy_character", "wounded_unit"}:
            kind = "play"
        elif kind == "rush":
            kind = "strike"
        elif kind == "location_target":
            kind = "location"
        elif kind == TRADE_TARGET:
            own = self.state["players"][self.state["viewer"]]
            if self.cards[own["hand"][index]].preparable:
                kind = "prepare"
            target = None
        elif kind == "play":
            state = self.state
            card = self.cards[state["players"][state["viewer"]]["hand"][index]]
            if card.options:
                self._choose_spell_option(index, card.options, card.option_labels)
                return
        self._submit(kind, index, target)

    def _choose_spell_option(
        self, index: int, options: tuple, labels: tuple[str, ...], *,
        placement: int | None = None, available_options: list[int] | None = None,
    ) -> None:
        state = self.state
        title = "Dépense de cadavres" if available_options is not None else "Choix des armes"
        menu = QMenu(title, self)
        menu.addSection(title)

        def select(option: int) -> None:
            if self.state is not state or not self._active():
                return
            spell = options[option]
            if not spell.targets:
                self._submit("play", index, placement, option=option)
                return
            zones = self._spell_zones(spell.targets)
            self._choose_target("Cible du sort", zones,
                                lambda target: self._submit("play", index, target, option=option))

        for option, (spell, label) in enumerate(zip(options, labels)):
            if available_options is not None and option not in available_options:
                continue
            action = menu.addAction(label[0].upper() + label[1:])
            own = state["players"][state["viewer"]]
            available = spell.corpse_cost <= own.get("corpses", 0)
            if spell.kind == "summon":
                available &= (len(own["board"]) + len(own.get("locations", ()))
                              < state.get("board_limit", BOARD_CAPACITY))
            action.setEnabled(available and (not spell.targets or bool(self._spell_zones(spell.targets))))
            action.triggered.connect(lambda _checked=False, slot=option: select(slot))
        menu.aboutToHide.connect(menu.deleteLater)
        menu.popup(QCursor.pos())

    def _choose_battlecry_target(self, index: int, position: int, targets: str) -> None:
        zones = self._spell_zones(targets, respect_elusive=False)
        viewer = self.state["viewer"]
        players = self.state["players"]
        card = self.cards[players[viewer]["hand"][index]]
        if card.battlecry and card.battlecry.kind == "steal_by_source_health":
            rivals = players[1 - viewer]["board"]
            zones = [zone for zone in zones if rivals[zone.target]["health"] <= card.health]
        if not zones:
            self._submit("play", index, position=position)
            return
        if card.battlecry and card.battlecry.kind == "fetid_devourer":
            count = min(card.battlecry.amount, len(zones))

            def pick(selected: list[int]) -> None:
                if len(selected) == count:
                    self._submit("play", index, selected, position=position)
                    return
                available = [zone for zone in zones if zone.target not in selected]
                self._choose_target(f"Cible {len(selected) + 1}/{count}", available,
                                    lambda target: pick([*selected, target]))

            pick([])
            return
        self._choose_target("Cible du Cri de guerre", zones,
                            lambda target: self._submit("play", index, target, position=position))

    def _choose_old_god_ability(self, index: int) -> None:
        state = self.state
        own = state["players"][state["viewer"]]
        unit = own["board"][index]
        abilities = self.cards[unit["card"]].old_god_abilities
        menu = QMenu("Capacités du Dieu très ancien", self)

        def select(slot: int) -> None:
            if self.state is not state or not self._active():
                return
            name, effect = abilities[slot]
            if effect.targets:
                zones = self._spell_zones(effect.targets, respect_elusive=False)
                if effect.kind in {"nzoth_mastery", "nzoth_domain"}:
                    valid = {f"own:{i}" for i, ally in enumerate(own["board"]) if i != index
                             and (effect.kind == "nzoth_domain" or ally.get("deathrattle"))}
                    zones = [zone for zone in zones if zone.target in valid]
                self._choose_target(name, zones,
                                    lambda target: self._submit("old_god_ability", index, target, option=slot))
            else:
                self._submit("old_god_ability", index, option=slot)

        for slot in unit["abilities"]:
            action = menu.addAction(abilities[slot][0])
            action.triggered.connect(lambda _checked=False, option=slot: select(option))
        menu.aboutToHide.connect(menu.deleteLater)
        menu.popup(QCursor.pos())

    def _select_board_choice(self, index: int) -> None:
        targets = self.state.get("choice_targets", ())
        if targets and targets[index]:
            zones = self._spell_zones(targets[index], respect_elusive=False)
            self._choose_target("Cible de la capacité", zones,
                                lambda target: self._submit("choose", index, target))
        else:
            self._submit("choose", index)

    def _choose_target(self, title: str, zones: list[DropZone], on_selected) -> None:
        state = self.state
        menu = QMenu(title, self)
        menu.addSection(title)
        for zone in zones:
            target = zone.target
            if target in (HERO_TARGET, OWN_HERO_TARGET):
                label = "Ton héros" if target == OWN_HERO_TARGET else "Héros adverse"
            else:
                friendly = isinstance(target, str)
                slot = int(target[4:]) if friendly else target
                player = state["players"][state["viewer"] if friendly else 1 - state["viewer"]]
                unit = player["board"][slot]
                side = "Allié" if friendly else "Adverse"
                label = f"{side} {slot + 1} · {self.cards[unit['card']].name}"
            action = menu.addAction(label)
            action.triggered.connect(
                lambda _checked=False, target=zone.target:
                on_selected(target) if self.state is state else None
            )
        menu.aboutToHide.connect(menu.deleteLater)
        menu.popup(QCursor.pos())

    def _submit(
        self, kind: str, index: int = 0, target: object = None, *,
        position: int | None = None, option: int | None = None,
    ) -> None:
        resolving = ((kind == "choose" and self.state.get("choices"))
                     or (kind in {"keep_timeline", "rewind"} and self.state.get("rewind_available")))
        emote = kind == "say_sorry" and not self.pending
        if not self._active() and not (resolving and self._local_turn() and not self.pending) and not emote:
            return
        state = self.state
        self._clear_fuse()
        self.pending = True
        self.end.setEnabled(False)
        if self.power_button is not None:
            self.power_button.setEnabled(False)
        self.view.zones.clear()
        intent = {"kind": kind, "revision": state["revision"], "index": index, "target": target}
        if position is not None:
            intent["position"] = position
        if option is not None:
            intent["option"] = option

        # Let Qt finish processing the input event before a new state updates
        # the scene and disposes of the old card widgets.
        QTimer.singleShot(0, self, lambda: self._dispatch(state, intent))

    def _select_mulligan(self, index: int, selected: bool) -> None:
        if selected:
            self.mulligan_choices.add(index)
        else:
            self.mulligan_choices.discard(index)

    def _confirm_turn(self) -> None:
        state = self.state
        if state and state.get("mulligan") and not self.pending:
            self.pending = True
            self.end.setEnabled(False)
            intent = {"kind": "mulligan", "indices": sorted(self.mulligan_choices), "revision": state["revision"]}
            QTimer.singleShot(0, self, lambda: self._dispatch(state, intent))
        else:
            self._submit("end")

    def _sync_fuse_sound(self) -> None:
        if (self.fuse_sound_requested and not self.fuse_sound.isPlaying()
                and self.fuse_sound.status() == QSoundEffect.Status.Ready):
            self.fuse_sound.play()

    def _start_fuse_sound(self) -> None:
        self.fuse_sound_requested = True
        self._sync_fuse_sound()

    def _clear_fuse(self) -> None:
        self.fuse_sound_requested = False
        if self.fuse_sound.isPlaying():
            self.fuse_sound.stop()
        if hasattr(self, "surface"):
            self.surface.fuse_progress = 0.0
            self.surface.update()

    def _tick_turn(self) -> None:
        if not self._local_turn() or self.pending:
            if not self._local_turn():
                self._clear_fuse()
            return
        remaining = max(0, TURN_SECONDS * 1000 - self.turn_clock.elapsed())
        fuse_remaining = FUSE_SECONDS * 1000
        if remaining <= fuse_remaining:
            self.surface.fuse_progress = 1 - remaining / fuse_remaining
            self.surface.update()
            self._start_fuse_sound()
        else:
            self._clear_fuse()
        if not remaining:
            kind = "keep_timeline" if self.state.get("rewind_available") else "choose" if self.state.get("choices") else "end"
            self._submit(kind)

    def _dispatch(self, state: dict, intent: dict) -> None:
        if self.state is state and self.pending:
            self.action.emit(intent)


class HistoryTile(QPushButton):
    def __init__(self, key: str | None, event: str) -> None:
        super().__init__()
        self.key = key
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(38, 38)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(event)
        self.setAccessibleName(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        rect = QRectF(2, 2, 34, 34)
        if self.key:
            portrait(painter, rect, self.key, GOLD if self.underMouse() else "#8f7350")
        else:
            panel(painter, rect, QColor("#233138"), "#7f6746")
            lettering(painter, rect, "↻", 20, GOLD)
