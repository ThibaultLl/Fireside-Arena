"""Rendu local des pièces du plateau et de leurs illustrations en cache."""

from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QCursor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QAbstractButton, QHBoxLayout, QLabel, QWidget

from hearthforge.core.card_effects import CARDS, CLASS_POWERS, POWERS
from hearthforge.core.database import art_file, card_back_file, hero_art_file
from hearthforge.ui.widgets.card_details import detail_tooltip
from hearthforge.ui.widgets.card_widget import trim_card_art

GOLD = "#e3b15b"
CREAM = "#f4e3bf"
MUTED = "#a9b5b8"
PLAYABLE = "#91ed83"
MINION_TYPE_LABELS = {
    "ALL": "Tous", "BEAST": "Bête", "DEMON": "Démon", "DRAENEI": "Draeneï", "DRAGON": "Dragon",
    "ELEMENTAL": "Élémentaire", "MECHANICAL": "Méca", "MURLOC": "Murloc", "NAGA": "Naga",
    "PIRATE": "Pirate", "QUILBOAR": "Huran", "TOTEM": "Totem", "UNDEAD": "Mort-vivant",
}

# Only the illustration area is displayed. The rules and values are those of
# Hearthstone cards are supplied by the synchronized catalogue and engine.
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
    "WARRIOR": ("HERO_01", "hero"),
    "SHAMAN": ("HERO_02", "hero"),
    "ROGUE": ("HERO_03", "hero"),
    "PALADIN": ("HERO_04", "hero"),
    "HUNTER": ("HERO_05", "hero"),
    "DRUID": ("HERO_06", "hero"),
    "WARLOCK": ("HERO_07", "hero"),
    "MAGE": ("HERO_08", "hero"),
    "PRIEST": ("HERO_09", "hero"),
    "DEMONHUNTER": ("HERO_10", "hero"),
    "DEATHKNIGHT": ("HERO_11", "hero"),
    # Generated cards use Hearthstone's source art where the token itself has
    # no standalone render in the local catalogue.
    "duel_coin": ("GAME_005", "spell"),
    "duel_rush_elemental": ("UNG_809t1", "unit"),
    "duel_rush_hyena": ("EX1_531", "unit"),
    "duel_squirrel": ("SW_439", "unit"),
    "duel_sandscale_dragon": ("CATA_210t", "unit"),
    "duel_risen_footman": ("FP1_012t", "unit"),
    "duel_recruit": ("CFM_905", "unit"),
    "duel_ghoul": ("FP1_024", "unit"),
    "duel_stone_totem": ("CORE_EX1_575", "unit"),
    "duel_searing_totem": ("CORE_CS2_042", "unit"),
    "duel_healing_totem": ("CORE_EX1_575", "unit"),
    "duel_strength_totem": ("CORE_EX1_575", "unit"),
    "duel_infernal": ("CS2_064", "unit"),
    "duel_sapling": ("TOY_802", "unit"),
    "duel_panther": ("EX1_017", "unit"),
    "duel_treant": ("CATA_131", "unit"),
    "duel_wolf": ("AV_211", "unit"),
    "duel_falcon": ("CS2_169", "unit"),
    "duel_ant": ("SW_439", "unit"),
    "duel_time_dragon": ("CATA_210t", "unit"),
    "duel_vanir_soldier": ("TLC_468t2", "unit"),
    "duel_sea_naga": ("TSC_017", "unit"),
    "duel_illidari": ("BT_814", "unit"),
    "duel_raging_felfiend": ("BT_202", "unit"),
    "duel_outcast_raptor": ("CS2_172", "unit"),
    "duel_relic_spirit": ("CFM_715", "unit"),
    "duel_rush_felclaw": ("BT_814", "unit"),
    "duel_murloc": ("EX1_506", "unit"),
    "duel_murloc_scout": ("EX1_506", "unit"),
    "duel_bonus_murloc": ("EX1_506", "unit"),
    "duel_rush_murloc": ("EX1_506", "unit"),
    "duel_crackling_ember": ("CORE_CS2_042", "unit"),
    # These three recent uncollectible renders are not bundled in the local
    # art cache yet; use related demon/beast artwork until they are available.
    "TLC_446t2": ("BT_202", "unit"),
    "TLC_446t3": ("CS2_172", "unit"),
    "TLC_446t4": ("BT_814", "unit"),
    "duel_barnabus": ("UNG_915", "unit"),
    "duel_carnassa": ("UNG_920", "unit"),
    "duel_amara": ("UNG_954t1", "unit"),
    "duel_time_warp": ("UNG_028t", "spell"),
    "duel_megafin": ("UNG_937", "unit"),
    "duel_nether_portal": ("UNG_829t1", "spell"),
    "duel_sulfuras": ("UNG_934t1", "unit"),
    "duel_galvadon": ("UNG_952", "unit"),
    "duel_crystal_core": ("UNG_067t1", "spell"),
}
for _hero_id in (f"HERO_{index:02d}" for index in range(1, 12)):
    ART[_hero_id] = (_hero_id, "hero")
CROPS = {
    "unit": (.26, .12, .48, .34),
    "spell": (.24, .20, .52, .26),
    "hero": (.30, .21, .43, .29),
}
HERO_POWER_ART = {
    hero_class: Path(__file__).parent.parent / "assets" / "hero_powers" / f"{hero_class}.png"
    for hero_class in (
        "DEATHKNIGHT", "DEMONHUNTER", "DRUID", "HUNTER", "MAGE", "PALADIN",
        "PRIEST", "ROGUE", "SHAMAN", "WARLOCK", "WARRIOR",
    )
}
HERO_POWER_PORTRAIT_CROP = (.29, .13, .42, .27)
HERO_POWER_ART["JAIL_800hp2"] = Path(__file__).parent.parent / "assets" / "hero_powers" / "JAIL_800hp2.png"
HERO_POWER_CROPS = {
    # Zee's Might uses its official full-card render; frame only the power art.
    "JAIL_800hp2": (.30, .16, .40, .25),
}


@lru_cache(maxsize=32)
def _load_art(path: str) -> QPixmap:
    return QPixmap(path)


def _art_path(card_id: str) -> str:
    """Resolve direct art and Core reprints whose original render is cached."""
    hero = hero_art_file(card_id)
    if hero.is_file():
        return str(hero)
    direct = art_file(card_id)
    if direct.is_file():
        return str(direct)
    if card_id.startswith("CORE_"):
        original = art_file(card_id.removeprefix("CORE_"))
        if original.is_file():
            return str(original)
    return str(direct)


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
    arch: bool = False, width: float = 2,
) -> None:
    power_class = key.removeprefix("hero_power:") if key.startswith("hero_power:") else ""
    if power_class in HERO_POWER_ART:
        painter.save()
        path = QPainterPath()
        if oval:
            path.addEllipse(rect)
        else:
            path.addRoundedRect(rect, 7, 7)
        painter.setClipPath(path)
        painter.fillRect(rect, QColor("#24383b"))
        art = _load_art(str(HERO_POWER_ART[power_class]))
        if not art.isNull():
            x, y, width, height = HERO_POWER_CROPS.get(power_class, HERO_POWER_PORTRAIT_CROP)
            source = QRectF(x * art.width(), y * art.height(), width * art.width(), height * art.height())
            ratio = rect.width() / rect.height()
            if source.width() / source.height() > ratio:
                crop_width = source.height() * ratio
                source.adjust((source.width() - crop_width) / 2, 0,
                              -(source.width() - crop_width) / 2, 0)
            else:
                crop_height = source.width() / ratio
                source.adjust(0, (source.height() - crop_height) / 2,
                              0, -(source.height() - crop_height) / 2)
            painter.drawPixmap(rect, art, source)
        painter.restore()
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(border), width))
        painter.drawPath(path)
        return

    card_id, category = ART.get(key, (key, "unit"))
    path = QPainterPath()
    if oval:
        path.addEllipse(rect)
    elif arch:
        path.moveTo(rect.left(), rect.bottom())
        path.lineTo(rect.left(), rect.top() + rect.height() * .42)
        path.cubicTo(rect.left(), rect.top() + rect.height() * .23,
                     rect.center().x() - rect.width() * .18, rect.top() + rect.height() * .08,
                     rect.center().x(), rect.top())
        path.cubicTo(rect.center().x() + rect.width() * .18, rect.top() + rect.height() * .08,
                     rect.right(), rect.top() + rect.height() * .23,
                     rect.right(), rect.top() + rect.height() * .42)
        path.lineTo(rect.right(), rect.bottom())
        path.closeSubpath()
    else:
        path.addRoundedRect(rect, 7, 7)
    painter.save()
    painter.setClipPath(path)
    painter.fillRect(rect, QColor("#24383b"))
    art_id = card_id if art_file(card_id).is_file() else ART.get(card_id, (card_id, "unit"))[0]
    art = _load_art(_art_path(art_id))
    if not art.isNull():
        if hero_art_file(art_id).is_file():
            source = QRectF(0, 0, art.width(), art.height())
            target_ratio = rect.width() / rect.height()
            source_ratio = source.width() / source.height()
            if source_ratio > target_ratio:
                crop_width = source.height() * target_ratio
                source.adjust((source.width() - crop_width) / 2, 0,
                              -(source.width() - crop_width) / 2, 0)
            else:
                crop_height = source.width() / target_ratio
                source.adjust(0, (source.height() - crop_height) / 2,
                              0, -(source.height() - crop_height) / 2)
            painter.drawPixmap(rect, art, source)
            painter.restore()
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(border), width))
            painter.drawPath(path)
            return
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
        # A consistent illustrated fallback for generated cards without catalogue art.
        painter.setBrush(QColor("#30485a"))
        painter.setPen(QPen(QColor("#c59652"), 2))
        painter.drawEllipse(rect.adjusted(rect.width() * .18, rect.height() * .14,
                                          -rect.width() * .18, -rect.height() * .14))
        lettering(painter, rect, CARDS[key].name[:1] if key in CARDS else key[:1],
                  max(20, int(rect.height() * .42)), GOLD, serif=True)
    painter.restore()
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor(border), width))
    painter.drawPath(path)


def card_back(painter: QPainter, rect: QRectF, back_id: int | str = "", *, border: bool = True) -> None:
    requested = str(back_id)
    candidates = [requested] if requested.isdigit() else []
    if "0" not in candidates:
        candidates.append("0")
    for candidate in candidates:
        image = _load_art(str(card_back_file(candidate)))
        if not image.isNull():
            path = QPainterPath()
            path.addRoundedRect(rect, 8, 8)
            painter.save()
            painter.setClipPath(path)
            painter.drawPixmap(rect, image, QRectF(0, 0, image.width(), image.height()))
            painter.restore()
            if border:
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(QPen(QColor("#b7884d"), 1.6))
                painter.drawPath(path)
            return
    gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
    gradient.setColorAt(0, QColor("#243741"))
    gradient.setColorAt(.55, QColor("#141e29"))
    gradient.setColorAt(1, QColor("#27201b"))
    if border:
        panel(painter, rect, gradient, "#b7884d", 8, 1.6)
    else:
        painter.setBrush(gradient)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(rect, 8, 8)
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
    hover_changed = Signal(bool)

    def __init__(self, card_id: str, cards=CARDS, *, cost: int | None = None, resource: str | None = None) -> None:
        super().__init__()
        self.card_id = card_id
        self.card = card = cards[card_id]
        source_card = cards.get(card.art_id) if card.art_id else None
        self.base_cost = source_card.cost if source_card is not None else card.cost
        self.cost = card.cost if cost is None else cost
        self.resource = resource or ("health" if card.pays_health else "mana")
        kind = {"weapon": f"Arme · {card.attack} ATQ / {card.health} DUR", "coin": "Sort",
                "catalog_spell": "Sort", "secret": "Secret", "hero": "Héros",
                "location": f"Lieu · {card.health} DUR"}.get(
                    card.effect, "Invocation"
                )
        self.kind = kind
        resource_label = {"health": "PV", "corpses": "cadavre(s)"}.get(self.resource, "mana")
        stats = f"{self.cost} {resource_label} / " + (f"{card.attack} ATQ / {card.health} PV" if not card.effect else kind)
        if card.minion_types:
            types = ", ".join(MINION_TYPE_LABELS.get(kind, kind) for kind in sorted(card.minion_types))
            stats = f"{stats} / {types}"
        self.setAccessibleName(f"{card.name}, {stats}")
        description = f"Temporaire · {card.description}" if card.temporary else card.description
        self.setToolTip(detail_tooltip(card.name, stats, description))
        direct_art = _art_path(card_id)
        self.art = trim_card_art(_load_art(direct_art))
        if self.art.isNull() and card.art_id:
            self.art = trim_card_art(_load_art(_art_path(card.art_id)))
        if self.art.isNull() and card_id in ART:
            self.art = trim_card_art(_load_art(_art_path(ART[card_id][0])))
        self.setFixedSize(114, 156)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

    def event(self, event):
        handled = super().event(event)
        proxy = self.graphicsProxyWidget()
        hover_events = (QEvent.Type.Enter, QEvent.Type.Leave,
                        QEvent.Type.HoverEnter, QEvent.Type.HoverLeave)
        if proxy is not None and self.property("handHoverEnabled") and event.type() in hover_events:
            expanded = event.type() in (QEvent.Type.Enter, QEvent.Type.HoverEnter)
            self.hover_changed.emit(expanded)
        return handled

    def paintEvent(self, event) -> None:
        card = self.card
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        if not self.art.isNull():
            painter.setOpacity(1 if self.isEnabled() else .92)
            card_rect = QRectF(0, 0, self.width(), self.height())
            painter.drawPixmap(card_rect, self.art, self.art.rect())
            painter.setOpacity(1)
            self._draw_reduced_cost(painter)
            if self.isChecked():
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(QPen(QColor("#ffd66f"), 4))
                painter.drawRoundedRect(card_rect.adjusted(2, 2, -2, -2), 13, 13)
            if self.property("playableInHand"):
                glow = QColor("#79d9ff")
                glow.setAlpha(175)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(QPen(glow, 1.8))
                painter.drawRoundedRect(card_rect.adjusted(2, 2, -2, -2), 13, 13)
            return
        frame = QRectF(3, 5, 120, 147)
        if not self.isEnabled():
            painter.setOpacity(.76)
        accent = GOLD if self.hasFocus() else PLAYABLE if self.isEnabled() else "#8c7960"
        if self.isChecked():
            accent = "#dc7463"
        panel(painter, frame, QColor("#14282e"), accent, 10, 2.4)
        portrait(painter, QRectF(11, 12, 104, 57), card.art_id or self.card_id, "#9d8053")
        panel(painter, QRectF(9, 69, 108, 34), QColor("#1b3035"), "#735a39", 6)
        lettering(painter, QRectF(13, 70, 100, 32), card.name, 12, serif=True, wrap=True)
        description = card.dark_gift_label or " ".join(card.description.split())
        if description not in {"Serviteur", "Unité", "Arme"}:
            excerpt = description if len(description) <= 38 else description[:35].rsplit(" ", 1)[0] + "…"
            lettering(painter, QRectF(13, 103, 100, 23), excerpt, 9, MUTED, wrap=True)
        discounted = self.resource == "mana" and self.cost < self.base_cost
        rim = "#c9f3ff" if discounted else "#85d0f9"
        color, rim = {"health": ("#742838", "#f2a0a9"), "corpses": ("#47432c", "#e7d489")}.get(
            self.resource, ("#3b9fce" if discounted else "#164e72", rim),
        )
        disc(painter, 18, 19, str(self.cost), color, rim, 27)
        if card.temporary:
            panel(painter, QRectF(40, 13, 74, 16), QColor("#703653"), "#e7a9c5", 4)
            lettering(painter, QRectF(40, 13, 74, 16), "Temporaire", 9, "#fff0f8")
        if card.effect:
            lettering(painter, QRectF(12, 125, 102, 23), self.kind, 12, MUTED, wrap=True)
        else:
            disc(painter, 22, 135, str(card.attack), "#735023", GOLD, 21)
            disc(painter, 103, 135, str(card.health), "#842b3c", "#e79a96", 21)
        if self.isChecked():
            panel(painter, QRectF(12, 47, 102, 27), QColor("#542b29"), accent, 5)
            lettering(painter, QRectF(12, 47, 102, 27), "Remplacer", 12)
        if self.property("playableInHand"):
            glow = QColor("#79d9ff")
            glow.setAlpha(175)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(glow, 1.8))
            painter.drawRoundedRect(frame.adjusted(1.5, 1.5, -1.5, -1.5), 10, 10)

    def _draw_reduced_cost(self, painter: QPainter) -> None:
        """Cover the printed mana gem with the current discounted hand cost."""
        if self.resource != "mana" or self.cost >= self.base_cost:
            return
        # Hand art is scaled to this 114x156 widget. Hearthstone's printed gem
        # sits in the upper-left corner; the cyan plate fully masks its value.
        center = QPointF(16, 17)
        glow = QColor(119, 220, 255, 105)
        painter.setBrush(glow)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QRectF(center.x() - 15, center.y() - 15, 30, 30))
        badge = QRectF(center.x() - 11.5, center.y() - 11.5, 23, 23)
        painter.setBrush(QColor("#238dc6"))
        painter.setPen(QPen(QColor("#d6f7ff"), 1.6))
        painter.drawEllipse(badge)
        lettering(painter, badge, str(self.cost), 15, "#f1fcff", serif=True)


class UnitToken(QAbstractButton):
    def __init__(self, unit: dict, playable: bool, cards=CARDS) -> None:
        super().__init__()
        self.unit = unit
        self.playable = playable
        self.card = cards[unit["card"]]
        name = self.card.name
        label = f"{name}, {unit['attack']} attaque, {unit['health']} points de vie"
        if playable:
            label += " · Glisser vers une cible"
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        else:
            self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.setEnabled(False)
        if unit.get("granted_taunt") or (self.card.guard and not (unit.get("silenced") or unit.get("stolen_taunt"))):
            label += " · Provocation"
        if unit.get("shield"):
            label += " · Bouclier divin"
        if unit.get("stealth"):
            label += " · Camouflage"
        for flag, text in (("silenced", "Réduit au silence"), ("frozen", "Gelé"),
                           ("elusive", "Insaisissable"), ("immune", "Insensible")):
            if unit.get(flag):
                label += f" · {text}"
        if unit.get("dormant"):
            label += f" · En sommeil ({unit['dormant']} tour(s))"
        self.setAccessibleName(label)
        card = self.card
        description = "Réduit au silence" if unit.get("silenced") else card.description
        if not unit.get("silenced"):
            keyword_details = {
                "TAUNT": "Provocation · les adversaires doivent attaquer ce serviteur avant les autres.",
                "DIVINE_SHIELD": "Bouclier divin · annule la prochaine source de dégâts.",
                "STEALTH": "Camouflage · ne peut pas être ciblé par les attaques tant qu’il n’a pas attaqué.",
                "REBORN": "Réincarnation · revient une fois avec 1 PV.",
                "RUSH": "Ruée · peut attaquer les serviteurs dès son arrivée.",
                "CHARGE": "Charge · peut attaquer dès son arrivée.",
                "WINDFURY": "Furie des vents · peut attaquer deux fois par tour.",
                "LIFESTEAL": "Vol de vie · rend autant de PV que les dégâts infligés.",
                "POISONOUS": "Toxicité · détruit tout serviteur blessé par cette carte.",
                "VENOMOUS": "Toxicité · détruit tout serviteur blessé par cette carte.",
                "DEATHRATTLE": "Râle d’agonie · effet déclenché quand ce serviteur meurt.",
                "BATTLECRY": "Cri de guerre · effet déclenché quand ce serviteur est joué depuis la main.",
            }
            lines = [description] if description else []
            if card.battlecry and "Cri de guerre" not in description:
                lines.append("Cri de guerre · se déclenche lorsque cette carte est jouée depuis la main.")
            if card.deathrattle and "Râle d’agonie" not in description:
                lines.append("Râle d’agonie · se déclenche lorsque ce serviteur meurt.")
            lines.extend(text for keyword, text in keyword_details.items()
                         if keyword in card.keywords and text not in lines)
            if card.rewinds:
                lines.append("Rembobinage · après l’action, tu peux revenir à l’état précédent et la rejouer.")
            description = "\n".join(lines)
        self.setToolTip(detail_tooltip(card.name, f"{unit['attack']} ATQ / {unit['health']} PV", description))
        self.setFixedSize(96, 116)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        border = GOLD if self.hasFocus() else PLAYABLE if self.playable else "#a17c4d"
        oval = QRectF(9, 4, 78, 91)
        dormant = self.unit.get("dormant")
        guard = not dormant and (self.unit.get("granted_taunt") or (
            self.card.guard and not (self.unit.get("silenced") or self.unit.get("stolen_taunt"))
        ))
        if guard:
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor("#b2b4b8"), 5))
            painter.drawRoundedRect(oval.adjusted(-2, -2, 2, 2), 25, 25)
        if self.unit.get("stealth") or dormant:
            painter.setOpacity(.60)
        portrait(painter, oval, self.card.art_id or self.unit["card"], border, oval=True, width=3)
        painter.setOpacity(1)
        if self.unit.get("shield"):
            painter.setPen(QPen(QColor("#f8ce70"), 2.5))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(oval.adjusted(-2, -2, 2, 2))
        if dormant:
            lettering(painter, QRectF(9, 44, 77, 29), f"Sommeil · {dormant}", 12, CREAM)
        elif self.unit.get("frozen"):
            painter.setBrush(QColor(132, 211, 255, 60))
            painter.setPen(QPen(QColor("#9ee7ff"), 3))
            painter.drawEllipse(oval)
        disc(painter, 17, 81, str(self.unit["attack"]), "#785024", GOLD)
        wounded = self.unit["health"] < self.unit.get("max_health", self.card.health)
        disc(painter, 79, 81, str(self.unit["health"]),
             "#a92e36" if wounded else "#423137", "#ff8b89" if wounded else "#e1c4b8")
        card = self.card
        text = card.name
        if guard:
            panel(painter, QRectF(12, 4, 72, 17), QColor("#4b5138"), "#c8bf76", 6)
            lettering(painter, QRectF(12, 4, 72, 17), "Provocation", 11)
        if self.unit.get("frozen"):
            lettering(painter, QRectF(29, 49, 40, 22), "Gelé", 12, "#d5f3ff")
        elif self.unit.get("summoned") and not self.unit["ready"]:
            lettering(painter, QRectF(55, 17 if guard else 4, 36, 24), "Zzz", 13, CREAM, serif=True)
        caption = QRectF(1, 93, 94, 23)
        if self.playable:
            panel(painter, caption.adjusted(8, 3, -8, -3), QColor("#285b53"), "#85c1ad", 6)
        lettering(painter, caption, "Attaquer" if self.playable else text, 12,
                  CREAM if self.playable else "#492e28", wrap=True)


class LocationToken(QAbstractButton):
    """Compact art-first token for locations on the battlefield."""

    def __init__(self, card_id: str, durability: int, ready: bool, cards=CARDS) -> None:
        super().__init__()
        self.card_id = card_id
        self.card = cards[card_id]
        self.durability = durability
        self.ready = ready
        self.setFixedSize(96, 112)
        self.setAccessibleName(f"{self.card.name}, {durability} durabilité")
        self.setToolTip(detail_tooltip(
            self.card.name, f"Lieu · {durability} DUR",
            self.card.description if ready else f"{self.card.description}\nRecharge en cours.",
        ))
        self.setEnabled(ready)
        self.setCursor(Qt.CursorShape.PointingHandCursor if ready else Qt.CursorShape.ArrowCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        frame = QRectF(3, 3, 90, 83)
        border = "#8fe0bc" if self.ready else "#806c55"
        panel(painter, frame, QColor("#2b292a"), border, 9, 2)
        art_id = self.card.art_id or self.card_id
        portrait(painter, QRectF(8, 8, 80, 72), art_id, border, width=1.6)
        disc(painter, 81, 76, str(self.durability), "#715024", GOLD, 23)
        caption = QRectF(1, 86, 94, 25)
        lettering(painter, caption, self.card.name, 10, "#492e28", wrap=True)

class PowerToken(QAbstractButton):
    def __init__(self, crest: str, used: bool, playable: bool, local: bool, *, cost: int | None = None,
                 damage: int | None = None) -> None:
        super().__init__()
        self.power = CLASS_POWERS.get(crest) or POWERS[crest]
        power_class = self.power.art if self.power.art in HERO_POWER_ART else ""
        self.portrait_art = f"hero_power:{power_class}" if power_class else self.power.art
        self.cost = self.power.cost if cost is None else cost
        self.used = used
        self.setFixedSize(84, 88)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setEnabled(local and playable)
        category = "Pouvoir passif" if self.power.passive else f"Pouvoir / {self.cost} énergie"
        detail = f"{self.power.name} · {category}\n{self.power.description}"
        if self.power.kind == "collapsing_star" and damage is not None:
            detail += f" Dégâts actuels · {damage}"
        if used:
            detail += "\nUtilisé ce tour."
        elif local and playable and (self.power.targets_unit or self.power.targets):
            detail += "\nGlisse le pouvoir sur une cible surlignée."
        description = detail_tooltip(self.power.name, category, detail.split("\n", 1)[1])
        self.setToolTip("" if power_class else description)
        self.setAccessibleName(detail)
        self._full_art_preview = None
        if power_class:
            image = _load_art(str(HERO_POWER_ART[power_class]))
            if not image.isNull():
                preview = QWidget(None, Qt.WindowType.ToolTip | Qt.WindowType.FramelessWindowHint)
                preview.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
                preview.setStyleSheet(
                    "QWidget { background: #211b1b; border: 2px solid #c49a5b; }"
                    "QLabel { color: #f4e3bf; border: 0; padding: 6px; }"
                )
                layout = QHBoxLayout(preview)
                layout.setContentsMargins(5, 5, 5, 5)
                layout.setSpacing(6)
                image_label = QLabel()
                if power_class == "JAIL_800hp2":
                    image_label.setPixmap(image.scaledToHeight(390, Qt.TransformationMode.SmoothTransformation))
                    info = QLabel(f"{self.power.name}\n{category}\n\n{self.power.description}")
                    info.setWordWrap(True)
                    info.setFixedWidth(220)
                    info.setStyleSheet("QLabel { font-size: 15px; font-weight: 500; }")
                    layout.addWidget(image_label)
                    layout.addWidget(info)
                else:
                    image_label.setPixmap(image)
                    layout.addWidget(image_label)
                preview.adjustSize()
                self._full_art_preview = preview
        if self.isEnabled():
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        else:
            self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        if self._full_art_preview is None:
            return
        pos = QCursor.pos()
        screen = QApplication.screenAt(pos) or QApplication.primaryScreen()
        geometry = screen.availableGeometry() if screen else None
        width, height = self._full_art_preview.sizeHint().width(), self._full_art_preview.sizeHint().height()
        x, y = pos.x() + 18, pos.y() - 24
        if geometry:
            if x + width > geometry.right():
                x = pos.x() - width - 18
            x = max(geometry.left(), min(x, geometry.right() - width + 1))
            y = max(geometry.top(), min(y, geometry.bottom() - height + 1))
        self._full_art_preview.move(x, y)
        self._full_art_preview.show()
        self._full_art_preview.raise_()

    def leaveEvent(self, event) -> None:
        if self._full_art_preview is not None:
            self._full_art_preview.hide()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        live = self.isEnabled()
        rim = "#b5f0d7" if live else "#ba8e59"
        if live:
            painter.setBrush(QColor(119, 239, 191, 55))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(QRectF(1, 5, 82, 75))
        disc(painter, 42, 43, "", "#403037", rim, 68)
        painter.setOpacity(.49 if self.used else 1)
        portrait(painter, QRectF(16, 17, 52, 52), self.portrait_art, rim, oval=True)
        painter.setOpacity(1)
        if not self.power.passive:
            disc(painter, 43, 13, str(self.cost), "#164e72", "#8dd4fb", 25)
        if self.used:
            disc(painter, 67, 66, "✓", "#602f32", "#bb8b63", 22)
