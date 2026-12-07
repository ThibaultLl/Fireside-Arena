"""Modèles de cartes, decks et métadonnées de classes."""

from __future__ import annotations

import json
import re
import hashlib
from dataclasses import dataclass, field

_TAG = re.compile(r"<[^>]+>")

# Extensions sorties du format Standard (rotation). Une extension inconnue
# reste Standard : les nouvelles sorties restent jouables sans mise à jour.
LEGACY_SETS = frozenset(
    {
        "EXPERT1",
        "LEGACY",
        "VANILLA",
        "HOF",
        "NAXX",
        "GVG",
        "BRM",
        "TGT",
        "LOE",
        "OG",
        "KARA",
        "GANGS",
        "UNGORO",
        "ICECROWN",
        "LOOTAPALOOZA",
        "GILNEAS",
        "BOOMSDAY",
        "TROLL",
        "DALARAN",
        "ULDUM",
        "DRAGONS",
        "YEAR_OF_THE_DRAGON",
        "BLACK_TEMPLE",
        "DEMON_HUNTER_INITIATE",
        "SCHOLOMANCE",
        "DARKMOON_FAIRE",
        "THE_BARRENS",
        "STORMWIND",
        "ALTERAC_VALLEY",
        "THE_SUNKEN_CITY",
        "REVENDRETH",
        "RETURN_OF_THE_LICH_KING",
        "PATH_OF_ARTHAS",
        "BATTLE_OF_THE_BANDS",
        "TITANS",
        "WILD_WEST",
        "WHIZBANG",
        "WHIZBANGS_WORKSHOP",
        "ISLAND_VACATION",
        "PERILS_IN_PARADISE",
        "SPACE",
        "THE_GREAT_DARK_BEYOND",
    }
)

CLASSES: list[tuple[str, str, str]] = [
    ("MAGE", "Mage", "#3b82f6"),
    ("WARRIOR", "Guerrier", "#b91c1c"),
    ("HUNTER", "Chasseur", "#16a34a"),
    ("PALADIN", "Paladin", "#eab308"),
    ("PRIEST", "Prêtre", "#e2e8f0"),
    ("ROGUE", "Voleur", "#64748b"),
    ("SHAMAN", "Chaman", "#2563eb"),
    ("WARLOCK", "Démoniste", "#7c3aed"),
    ("DRUID", "Druide", "#a16207"),
    ("DEMONHUNTER", "Chasseur de démons", "#15803d"),
    ("DEATHKNIGHT", "Chevalier de la mort", "#0891b2"),
    ("NEUTRAL", "Neutre", "#94a3b8"),
]

CLASS_NAMES = {key: label for key, label, _color in CLASSES}
CLASS_COLORS = {key: color for key, _label, color in CLASSES}

RARITIES: list[tuple[str, str, str]] = [
    ("FREE", "Gratuit", "#cbd5e1"),
    ("COMMON", "Commune", "#cbd5e1"),
    ("RARE", "Rare", "#0ea5e9"),
    ("EPIC", "Épique", "#a855f7"),
    ("LEGENDARY", "Légendaire", "#f59e0b"),
]
RARITY_NAMES = {key: label for key, label, _color in RARITIES}
RARITY_COLORS = {key: color for key, _label, color in RARITIES}

HERO_POWERS: dict[str, dict] = {
    "MAGE": {"name": "Explosion de feu", "cost": 2, "target": "any_character", "kind": "damage", "amount": 1},
    "WARRIOR": {"name": "Gain d'armure", "cost": 2, "target": "none", "kind": "armor", "amount": 2},
    "HUNTER": {"name": "Tir assuré", "cost": 2, "target": "none", "kind": "face", "amount": 2},
    "PALADIN": {"name": "Renfort", "cost": 2, "target": "none", "kind": "recruit"},
    "PRIEST": {"name": "Soins inférieurs", "cost": 2, "target": "any_character", "kind": "heal", "amount": 2},
    "ROGUE": {"name": "Dague perfide", "cost": 2, "target": "none", "kind": "weapon", "attack": 1, "durability": 2},
    "SHAMAN": {"name": "Invocation totémique", "cost": 2, "target": "none", "kind": "totem"},
    "WARLOCK": {"name": "Robevie", "cost": 2, "target": "none", "kind": "lifetap"},
    "DRUID": {"name": "Changement de forme", "cost": 2, "target": "none", "kind": "shapeshift"},
    "DEMONHUNTER": {"name": "Renfort démoniaque", "cost": 1, "target": "none", "kind": "dh"},
    "DEATHKNIGHT": {"name": "Frappe runique", "cost": 2, "target": "none", "kind": "dk"},
}

MAX_DECK = 30
MAX_BOARD = 7
MAX_HAND = 10
MAX_MANA = 10


def plain_text(value: str | None) -> str:
    if not value:
        return ""
    text = re.sub(r"<br\s*/?>", "\n", value, flags=re.IGNORECASE)
    text = _TAG.sub("", text)
    return (
        text.replace("&nbsp;", " ")
        .replace("&#10;", "\n")
        .replace("&amp;", "&")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .strip()
    )


def is_standard_set(card_set: str | None) -> bool:
    if not card_set:
        return False
    if card_set in {"CORE", "EVENT", "BASIC"}:
        return True
    return card_set not in LEGACY_SETS


def max_copies(rarity: str, rules: str = "libre") -> int:
    if rules == "illimite":
        return 30
    if rarity == "LEGENDARY":
        return 1
    return 2


@dataclass
class Card:
    id: str
    name: str
    card_class: str
    cost: int
    attack: int | None
    health: int | None
    type: str
    rarity: str
    text: str
    mechanics: list[str] = field(default_factory=list)
    card_set: str = ""
    classes: list[str] = field(default_factory=list)
    spell_school: str | None = None
    minion_types: tuple[str, ...] | None = None
    rune_cost: dict[str, int] | None = None

    def snapshot(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "card_class": self.card_class,
            "cost": self.cost,
            "attack": self.attack,
            "health": self.health,
            "type": self.type,
            "rarity": self.rarity,
            "text": self.text,
            "mechanics": list(self.mechanics),
            "card_set": self.card_set,
            "classes": list(self.classes),
            "spell_school": self.spell_school,
            "minion_types": self.minion_types,
            "rune_cost": self.rune_cost,
        }

    def allows_class(self, hero_class: str) -> bool:
        if self.card_class in (hero_class, "NEUTRAL"):
            return True
        return hero_class in self.classes


def card_group_id(card: Card) -> str:
    """Stable identity for prints with the same gameplay and different art/sets."""
    signature = (
        card.name.strip().casefold(), card.card_class, card.cost, card.attack, card.health,
        card.type, " ".join(plain_text(card.text).casefold().split()),
        tuple(sorted(card.mechanics)), tuple(sorted(card.classes)), card.spell_school,
        tuple(sorted(card.minion_types or ())), tuple(sorted((card.rune_cost or {}).items())),
    )
    payload = json.dumps(signature, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def card_group_limit(cards: list[Card]) -> int:
    return min((max_copies(card.rarity) for card in cards), default=2)


@dataclass
class Deck:
    id: int
    name: str
    hero_class: str
    card_ids: list[str]

    @property
    def size(self) -> int:
        return len(self.card_ids)


@dataclass
class WeaponState:
    card_id: str
    name: str
    attack: int
    durability: int


@dataclass
class MinionInstance:
    instance_id: str
    card_id: str
    name: str
    attack: int
    health: int
    max_health: int
    taunt: bool = False
    divine_shield: bool = False
    charge: bool = False
    rush: bool = False
    windfury: bool = False
    stealth: bool = False
    poisonous: bool = False
    frozen: bool = False
    frozen_this_turn: bool = False
    summoned_this_turn: bool = True
    attacks_this_turn: int = 0
    cant_face_this_turn: bool = False


@dataclass
class PlayerState:
    index: int
    name: str
    hero_class: str
    deck: list[str] = field(default_factory=list)
    hand: list[str] = field(default_factory=list)
    board: list[MinionInstance] = field(default_factory=list)
    hero_health: int = 30
    hero_max: int = 30
    armor: int = 0
    mana: int = 0
    mana_max: int = 0
    bonus_attack: int = 0
    hero_power_used: bool = False
    weapon: WeaponState | None = None
    fatigue: int = 0
    attacks_this_turn: int = 0
    frozen: bool = False
    frozen_this_turn: bool = False


@dataclass
class GameState:
    phase: str
    active: int
    turn: int
    winner: int | None
    rules: str
    players: list[PlayerState]
    history: list[dict] = field(default_factory=list)
    mulligan_done: list[bool] = field(default_factory=lambda: [False, False])


def loads_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return []
    if not isinstance(data, list):
        return []
    return [str(item) for item in data]
