"""Animations des actions de combat confirmées par le moteur."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QObject, QPointF, QRectF, QUrl, QVariantAnimation, Qt
from PySide6.QtGui import QColor, QPen, QPixmap
from PySide6.QtMultimedia import QSoundEffect


@dataclass(frozen=True)
class Sprite:
    image: QPixmap
    center: QPointF


class CombatEffects(QObject):
    def __init__(self, scene, parent: QObject) -> None:
        super().__init__(parent)
        self.scene = scene
        self.animation = None
        self.items = []
        self.after = None
        self.sounds = {}
        self.flights: dict[QVariantAnimation, object] = {}

    def _sound(self, cue: str) -> None:
        sound = self.sounds.get(cue)
        if sound is None:
            sound = QSoundEffect(self)
            self.sounds[cue] = sound
            sound.setVolume(.47)
            sound.statusChanged.connect(
                lambda: sound.play() if sound.status() == QSoundEffect.Status.Ready else None
            )
            path = Path(__file__).resolve().parents[1] / "assets" / f"{cue}.wav"
            sound.setSource(QUrl.fromLocalFile(str(path)))
        elif sound.status() == QSoundEffect.Status.Ready:
            sound.play()

    def clear(self) -> None:
        if self.animation is not None:
            animation, self.animation = self.animation, None
            animation.stop()
            animation.deleteLater()
        for item in self.items:
            self.scene.removeItem(item)
        self.items.clear()
        for animation, item in tuple(self.flights.items()):
            animation.stop()
            self.scene.removeItem(item)
            animation.deleteLater()
        self.flights.clear()
        if self.after is not None:
            after, self.after = self.after, None
            after()

    def fly_card(self, image: QPixmap, origin: QPointF, destination: QPointF) -> None:
        if image.isNull():
            return
        item = self.scene.addPixmap(image)
        item.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        item.setOffset(-image.width() / 2, -image.height() / 2)
        item.setPos(origin)
        item.setScale(.42)
        item.setZValue(120)
        animation = QVariantAnimation(self)
        animation.setStartValue(0.0)
        animation.setEndValue(1.0)
        animation.setDuration(470)

        def frame(progress: float) -> None:
            eased = progress * progress * (3 - 2 * progress)
            item.setPos(origin + (destination - origin) * eased)
            item.setScale(.42 + .48 * eased)

        animation.valueChanged.connect(frame)
        animation.finished.connect(lambda: self._finish_flight(animation))
        self.flights[animation] = item
        animation.start()

    def _finish_flight(self, animation: QVariantAnimation) -> None:
        item = self.flights.pop(animation, None)
        if item is not None:
            self.scene.removeItem(item)
        animation.deleteLater()

    def _pixmap(self, sprite: Sprite, z: int):
        item = self.scene.addPixmap(sprite.image)
        item.setZValue(z)
        item.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        item.setOffset(-sprite.image.width() / 2, -sprite.image.height() / 2)
        item.setPos(sprite.center)
        self.items.append(item)
        return item

    def play(
        self, source: Sprite | None, target: QPointF | None, dead: list[Sprite], attacker_died: bool,
        cue: str | None, after: Callable[[], None] | None = None,
    ) -> None:
        self.after = after
        if cue:
            self._sound(cue)
        if source is None and not dead:
            self.clear()
            return
        dash = self._pixmap(source, 72) if source is not None and target is not None else None
        impact = source.center + (target - source.center) * .86 if dash else None
        flash = None
        if dash:
            flash = self.scene.addEllipse(QRectF(-23, -23, 46, 46), QPen(QColor("#ffe6a4"), 3))
            flash.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
            flash.setPos(target)
            flash.setZValue(81)
            flash.hide()
            self.items.append(flash)

        fragments = []
        intact = []
        for sprite in dead:
            is_attacker = attacker_died and sprite is source and dash is not None
            center = impact if is_attacker else sprite.center
            if not is_attacker:
                intact.append(self._pixmap(sprite, 70))
            half_w = sprite.image.width() // 2
            half_h = sprite.image.height() // 2
            for sign_x, sign_y in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                sx = 0 if sign_x < 0 else half_w
                sy = 0 if sign_y < 0 else half_h
                origin = center + QPointF(sign_x * half_w / 2, sign_y * half_h / 2)
                shard = self._pixmap(Sprite(sprite.image.copy(sx, sy, half_w, half_h), origin), 83)
                shard.hide()
                fragments.append((shard, origin, QPointF(sign_x * 39, sign_y * 31), sign_x * 32))

        animation = self.animation = QVariantAnimation(self)
        animation.setStartValue(0.0)
        animation.setEndValue(1.0)
        animation.setDuration(510 if dash else 365)
        impact_time = .34 if dash else 0
        struck = False

        def frame(progress: float) -> None:
            nonlocal struck
            if dash:
                if progress < impact_time:
                    step = (progress / impact_time) ** 2
                    dash.setPos(source.center + (impact - source.center) * step)
                elif attacker_died:
                    dash.hide()
                else:
                    back = (progress - impact_time) / (1 - impact_time)
                    dash.setPos(impact + (source.center - impact) * (1 - (1 - back) ** 2))
            if progress < impact_time:
                return
            if not struck:
                struck = True
                if dash:
                    self._sound("hit")
                if fragments:
                    self._sound("shatter")
                for piece in intact:
                    piece.hide()
            fade = (progress - impact_time) / (1 - impact_time)
            if flash:
                flash.show()
                flash.setScale(1 + fade * 1.8)
                flash.setOpacity(1 - fade)
            for shard, origin, direction, spin in fragments:
                shard.show()
                shard.setPos(origin + direction * fade)
                shard.setRotation(spin * fade)
                shard.setOpacity(1 - fade)

        animation.valueChanged.connect(frame)
        animation.finished.connect(self.clear)
        frame(0.0)
        animation.start()
