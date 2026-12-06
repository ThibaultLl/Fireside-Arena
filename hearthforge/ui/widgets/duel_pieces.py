"""Rendu local des pièces du plateau et de leurs illustrations en cache."""

from functools import lru_cache

from PySide6.QtCore import QEvent, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QAbstractButton

from hearthforge.core.card_effects import CARDS, CLASS_POWERS, POWERS
from hearthforge.core.database import art_file
from hearthforge.ui.widgets.card_details import detail_tooltip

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
    card_id, category = ART.get(key, (key, "unit"))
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
    def __init__(self, card_id: str, cards=CARDS, *, cost: int | None = None, resource: str | None = None) -> None:
        super().__init__()
        self.card_id = card_id
        self.card = card = cards[card_id]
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
        card = self.card
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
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
        rim = "#b8eb99" if self.cost < card.cost else "#85d0f9"
        color, rim = {"health": ("#742838", "#f2a0a9"), "corpses": ("#47432c", "#e7d489")}.get(
            self.resource, ("#164e72", rim),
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

class PowerToken(QAbstractButton):
    def __init__(self, crest: str, used: bool, playable: bool, local: bool, *, cost: int | None = None,
                 damage: int | None = None) -> None:
        super().__init__()
        self.power = CLASS_POWERS.get(crest) or POWERS[crest]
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
        self.setToolTip(detail_tooltip(self.power.name, category, detail.split("\n", 1)[1]))
        self.setAccessibleName(detail)
        if self.isEnabled():
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        else:
            self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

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
        portrait(painter, QRectF(16, 17, 52, 52), self.power.art, rim, oval=True)
        painter.setOpacity(1)
        if not self.power.passive:
            disc(painter, 43, 13, str(self.cost), "#164e72", "#8dd4fb", 25)
        if self.used:
            disc(painter, 67, 66, "✓", "#602f32", "#bb8b63", 22)
