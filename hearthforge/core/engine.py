"""Règles du duel. Seul l’hôte instancie le moteur."""

from __future__ import annotations

import random
from collections.abc import Collection, Iterable
from copy import deepcopy
from dataclasses import dataclass, field, replace

from hearthforge.core.card_effects import CARDS, CLASS_POWERS, POWERS, TOTEMS, DuelCard
from hearthforge.core.catalog_duel import (
    BEAST_DISCOVERY_POOL, CLASS_SPELL_POOL, CTHUN_ABILITIES, DRAGON_POOL, HERALD_BY_CLASS, HOLY_SPELL_POOL,
    LEGENDARY_BEAST_POOL,
    LEGENDARY_MINION_POOL, NATURE_SPELL_POOL, RANDOM_MINION_POOL, RANDOM_WEAPON_POOL, REWIND_POOL,
    SHADOW_SPELL_POOL, TARGET_TRIBES, WATFIN_DISCOVERY_POOL, ZOMBEAST_KEYWORD_POOL, ZOMBEAST_TEXT_POOL, Spell, SummonPool,
)
from hearthforge.core.models import CLASS_NAMES, HERO_POWERS, MAX_BOARD, MAX_HAND, MAX_MANA

MAX_RESOLVE = 20
TURN_ENERGY = 3
HAND_LIMIT = 7
BOARD_CAPACITY = 6
HERO_TARGET = "hero"
OWN_HERO_TARGET = "own_hero"
AYA_COINS = ("JAIL_504t", "JAIL_504t2", "JAIL_504t3")
KABAL_POTION_EFFECTS = (
    ("Inflige 3 dégâts.", Spell("damage", 3, "any_character")),
    ("Inflige 2 dégâts à tous les serviteurs.", Spell("all_units", 2)),
    ("Invoque un serviteur allié mort pendant cette partie.", Spell("potion_resurrect", 1)),
    ("Invoque un Démon 2/2.", Spell("potion_summon_demon", 1)),
    ("Donne +2 PV à vos serviteurs.", Spell("potion_buff_health", 2)),
    ("Gèle un serviteur adverse aléatoire.", Spell("potion_freeze", 1)),
    ("Vous gagnez 4 points d’armure.", Spell("armor", 4)),
    ("Vous piochez une carte.", Spell("draw", 1)),
    ("Ajoute un Démon aléatoire à votre main.", Spell("potion_generate_demon", 1)),
)
COIN = "duel_coin"
BANANA = "duel_banana"
FINAL_RECKONING = "BE_153t"
ACORN = "SW_439t"
ARCANE_MISSILES = "EX1_277"
DARK_EMBRACE = "JAIL_941t"
ECTOPLASM = "CAP_805t"
EQUILIBRIUM_REWARDS = {"HOLY": "TLC_817t3", "SHADOW": "TLC_817t4"}
SOLETOS = "TLC_817t5"
DRAW = -1
BONUS_KEYWORDS = ("TAUNT", "WINDFURY", "DIVINE_SHIELD", "POISONOUS", "ELUSIVE", "RUSH", "LIFESTEAL", "REBORN")
RUNE_BONUSES = (("blood_runes", "LIFESTEAL"), ("frost_runes", "REBORN"), ("unholy_runes", "RUSH"))
BONUS_KEYWORD_LABELS = dict(zip(BONUS_KEYWORDS, (
    "Provocation", "Furie des vents", "Bouclier divin", "Toxicité", "Insaisissable", "Ruée", "Vol de vie", "Réincarnation",
)))
HERALD_SOLDIERS = {
    "herald_ragnaros": "CATA_580t",
    "herald_azshara": "CATA_525t",
    "herald_alakir": "CATA_565t",
    "herald_chogall": "CATA_725t",
    "herald_onyxia": "CATA_780t",
    "herald_sinestra": "CATA_158t",
}
DREADSEEDS = ("EDR_840t", "EDR_840t1", "EDR_840t2")
CATACLYSMS = {
    "CATA_190t10": ("Règne des dragons", "Invoque un Dragon 12/12.", Spell("summon", 1, token="CATA_190t14")),
    "CATA_190t11": ("Renverser", "Détruit le serviteur adverse qui a le plus de PV.", Spell("topple", 0)),
    "CATA_190t12": ("Raser", "Inflige 4 dégâts à tous les serviteurs adverses.", Spell("enemy_board", 4)),
    "CATA_190t13": ("Asservir", "Mélange cinq Dragons légendaires aléatoires à 1 mana dans votre deck.",
                   Spell("enthrall_dragons", 5)),
}
SUSPECT_MINION_TYPES = ("BEAST", "DEMON", "DRAENEI", "DRAGON", "ELEMENTAL", "MECHANICAL", "MURLOC",
                        "NAGA", "PIRATE", "QUILBOAR", "TOTEM", "UNDEAD")
SPELL_DAMAGE_EFFECTS = frozenset({
    "damage", "damage_undamaged", "damage_draw", "damage_draw_amount", "damage_lifesteal", "damage_survives_draw",
    "damage_kill_draw",
    "damage_unit_and_own_hero", "lifesteal_all_minions", "lifesteal_split_enemy_minions",
    "face", "enemy_board", "enemy_board_draw", "undamaged_enemies", "damage_if_large_minion_draw",
    "enemy_team", "all_characters", "all_units", "double_all_units", "damage_or_destroy_if_armor",
    "torch_overkill", "split_enemy_damage", "sun_reckoning", "final_reckoning", "damage_all_per_minion",
    "damage_and_summon_hyena", "damage_and_summon_leech", "damage_and_summon_jade",
    "damage_and_summon_token", "damage_and_armor", "ebb_and_flow",
    "damage_and_discount_next_beast", "damage_and_discover_spell", "damage_shuffle_class_spell",
    "damage_discover_class_spell", "damage_unit_and_neighbors",
    "shadowflame_suffusion",
    "dream_awakening",
    "honorable_kill_discount_spells", "overkill_arcane_remnant", "lightshow",
    "herald_sinestra_damage",
    "random_enemy_damage", "random_enemy_minion_damage", "random_daggers", "random_distinct_enemies",
    "relic_extinction", "broxigar_last_stand", "flash_flood", "void_blast", "fumigation", "lowest_health_enemy_damage",
})
DARK_GIFTS = (
    ("drain", "+3 ATQ et Vol de vie", 3, 0, "LIFESTEAL"),
    ("elusive", "+2/+2 et Insaisissable", 2, 2, "ELUSIVE"),
    ("discount", "Coûte 2 de moins et perd 2 ATQ", -2, 0),
    ("charge", "Charge", 0, 0, "CHARGE"),
    ("copy", "Invoque une copie 2/2 quand jouée", 0, 0),
    ("battlecry", "Double le Cri de guerre", 0, 0),
    ("guard", "+4 PV et Provocation", 0, 4, "TAUNT"),
    ("reborn", "Réincarnation avec tous les PV et améliorations", 0, 0, "REBORN"),
    ("top", "+4/+5 et retourne au sommet du deck", 4, 5),
    ("windfury", "Bouclier divin et Furie des vents", 0, 0, "DIVINE_SHIELD", "WINDFURY"),
)
ADAPTATIONS = (
    ("Flammes liquides", 3, 0, ""),
    ("Carapace massive", 0, 3, ""),
    ("Adaptation volcanique", 1, 1, ""),
    ("Bouclier divin", 0, 0, "DIVINE_SHIELD"),
    ("Provocation", 0, 0, "TAUNT"),
    ("Furie des vents", 0, 0, "WINDFURY"),
    ("Toxicité", 0, 0, "POISONOUS"),
    ("Camouflage jusqu’au prochain tour", 0, 0, "STEALTH"),
    ("Insaisissable", 0, 0, "ELUSIVE"),
    ("Spores vivantes · Râle d’agonie : invoque deux plantes 1/1", 0, 0, "SPORES"),
)
CTHUN_DESCRIPTIONS = (
    "Inflige 6 dégâts répartis entre les adversaires.",
    "Donne +2/+2 à deux autres serviteurs alliés aléatoires.",
    "Vol de vie. Inflige 5 dégâts à un serviteur adverse.",
    "Invoque deux Fanatiques 2/2 avec Provocation.",
)


def attack_targets(
    enemy_cards: Iterable[str], cards=CARDS, hidden: Collection[int] = (), silenced: Collection[int] = (),
    granted_taunt: Collection[int] = (),
    *, ignore_taunt: bool = False,
) -> tuple[int | str, ...]:
    visible = {index: key for index, key in enumerate(enemy_cards) if index not in hidden}
    if ignore_taunt:
        return (*visible, HERO_TARGET)
    guards = tuple(index for index, key in visible.items()
                   if index in granted_taunt or (index not in silenced and cards[key].guard))
    return guards or (*visible, HERO_TARGET)


@dataclass
class Unit:
    card_id: str
    attack: int
    health: int
    ready: bool = False
    attacks: int = 0
    summoned: bool = False
    shield: bool = False
    stealth: bool = False
    max_health: int | None = None
    order: int = 0
    played_at: tuple[int, int] | None = None
    egg_growth: int = 0
    return_control_to: int | None = None
    attack_locked_turn: int | None = None
    reborn: bool = False
    granted_deathrattles: tuple[Spell, ...] = ()
    granted_keywords: frozenset[str] = frozenset()
    stolen_keywords: frozenset[str] = frozenset()
    omen_damage_bonus: int = 0
    ursoc_kills: tuple[str, ...] = ()
    augur_marked_cards: tuple[str, ...] = ()
    taka_beasts: tuple[str, ...] = ()
    silenced: bool = False
    frozen_until: int = 0
    granted_taunt: bool = False
    dormant_remaining: int = 0
    linked_hand_card: str | None = None
    devoured_minions: list[str] = field(default_factory=list)
    used_abilities: set[int] = field(default_factory=set)
    abilities_this_turn: int = 0
    temporary_attack: int = 0
    immune_for_turn: bool = False
    immune_on_turn: int = -1
    nightmare_destroy_for: set[int] = field(default_factory=set)
    immune_when_attacking_turn: int | None = None
    sinful_brands: tuple[tuple[int, int], ...] = ()
    adapt_stealth: bool = False
    end_turn_copies: int = 0


@dataclass
class Location:
    card_id: str
    durability: int
    available_turn: int
    deathrattle: Spell | None = None


@dataclass(frozen=True)
class RewindEcho:
    key: str
    effect: Spell
    target: object
    source: Unit | None
    count: int


@dataclass(frozen=True)
class ScheduledEffect:
    source_card: str
    effect: Spell
    starts_remaining: int = 1


@dataclass(frozen=True)
class SpellComposition:
    remaining_effects: tuple[str, ...]
    spell_templates: tuple[str, ...]
    picks_remaining: int
    selected_effects: tuple[str, ...] = ()


@dataclass(frozen=True)
class DiscoverChoice:
    actor: int
    deck_slots: tuple[int, ...]
    temporary: bool = False
    discount: int = 0
    destroy_other_choices: bool = False
    offered_cards: tuple[str, ...] = ()
    gifts: tuple[str, ...] = ()
    repeats: int = 0
    cthun_options: tuple[int, ...] = ()
    source_unit: Unit | None = None
    summon_copy_stats: tuple[int, int] | None = None
    summon_only: bool = False
    put_on_top: bool = False
    qonzu_discovery: bool = False
    archaedas_discovery: bool = False
    qonzu_spell: str = ""
    refreshable_spells: bool = False
    aya_coin_count: int = 0
    scion_discovery: bool = False
    augur_enemy_slots: tuple[int, ...] = ()
    summon_count: int = 1
    imbue_taka: bool = False
    dragon_discovery: bool = False
    beast_gifts: bool = False
    suspect_slot: int | None = None
    building_zombeast: bool = False
    zombeast_first: str | None = None
    cataclysms: int = 0
    earth_roar_slots: tuple[int, ...] = ()
    steal_health_amount: int = 0
    hand_choice_slots: tuple[int, ...] = ()
    hand_choice_action: str = ""
    solitude_discount: int = 0
    next_discovery: Spell | None = None
    pocket_dimension_seen: frozenset[str] = frozenset()
    adapting: bool = False
    holmes_reward: int = 0
    shuffle_unselected_cards: tuple[str, ...] = ()
    followup_on_play: bool = False
    copy_selected_card: bool = False
    shokk_next_attack: int = 0
    composition: SpellComposition | None = None
    assembly: bool = False
    elise_stage: str = ""
    elise_cost: int = 0
    elise_effects: tuple[str, ...] = ()


@dataclass
class DuelPlayer:
    name: str
    deck: list[str]
    crest: str
    starting_deck: tuple[str, ...] = ()
    hero_card: str = ""
    hand: list[str] = field(default_factory=list)
    opening_hand: tuple[str, ...] = ()
    finley_saved_hands: list[list[str]] = field(default_factory=list)
    holmes_predictions: list[tuple[str, int]] = field(default_factory=list)
    discarded: list[str] = field(default_factory=list)
    void_cards: list[str] = field(default_factory=list)
    void_cards_per_turn: int = 0
    friendly_deaths_this_turn: int = 0
    relic_upgrades: int = 0
    void_soul_upgrades: int = 0
    hero_immune: bool = False
    demonic_blast_uses: int = 0
    collapsing_star_damage: int = 0
    permanent_power: str = ""
    time_warp_used: bool = False
    extra_turn_queued: bool = False
    crystal_core_stats: int = 0
    double_kindred_charges: int = 0
    performer_groups: list[tuple[set[int], int]] = field(default_factory=list)
    board: list[Unit] = field(default_factory=list)
    resolve: int = MAX_RESOLVE
    max_health: int = MAX_RESOLVE
    energy: int = 0
    power_used: bool = False
    powers_used: int = 0
    last_power_turn: int = -1
    passive_powers: tuple[str, ...] = ()
    minions_played: int = 0
    minions_played_this_turn: int = 0
    ward: int = 0
    armor: int = 0
    weapon_attack: int = 0
    weapon_card: str | None = None
    durability: int = 0
    bonus_attack: int = 0
    elise_spell_damage_next: int = 0
    hero_attacks: int = 0
    hero_lifesteal: bool = False
    locations: list[Location] = field(default_factory=list)
    secrets: list[str] = field(default_factory=list)
    secret_play_events: list[str | Unit] = field(default_factory=list)
    fatigue: int = 0
    max_mana: int = 0
    turns_finished: int = 0
    opening_mana_jump: tuple[int, int] | None = None
    overdraw_recovery_discount: int | None = None
    overdrawn_cards: list[str] = field(default_factory=list)
    overload_next: int = 0
    overload_total: int = 0
    overload_locked: int = 0
    frozen_until: int = 0
    corpses: int = 0
    can_say_sorry: bool = False
    blood_runes_played: int = 0
    resurrection_corpse_limit: int = 0
    cards_played: int = 0
    played_cards: list[str] = field(default_factory=list)
    last_finished_turn: int = 0
    combo_cards_played: int = 0
    hero_hits_this_turn: int = 0
    last_discover_turn: int = -1
    minion_types_played: set[str] = field(default_factory=set)
    previous_minion_types: set[str] = field(default_factory=set)
    spell_schools_played: set[str] = field(default_factory=set)
    equilibrium_remaining: dict[str, int] = field(default_factory=dict)
    lost_city_remaining: int = 0
    lost_city_reward_pending: bool = False
    forbidden_sequence_remaining: int = 0
    origin_stone_cards: list[str] = field(default_factory=list)
    food_chain_remaining: set[int] = field(default_factory=set)
    food_chain_played_beasts: list[Unit] = field(default_factory=list)
    nature_whelp_triggers: int = 0
    storm_gates_remaining: int = 0
    storm_gates_discount: int = 0
    storm_gates_reward_pending: bool = False
    previous_spell_schools: set[str] = field(default_factory=set)
    spells_played_this_turn: list[str] = field(default_factory=list)
    spells_played_previous_turn: list[str] = field(default_factory=list)
    spells_cast_while_held: dict[str, int] = field(default_factory=dict)
    school_spells_cast_while_held: dict[tuple[str, str], int] = field(default_factory=dict)
    spell_schools_cast: set[str] = field(default_factory=set)
    cast_spell_keys: dict[str, str] = field(default_factory=dict)
    lightshow_casts: int = 0
    next_spell_damage_minion_discount: int = 0
    pending_spell_recasts: list[tuple[str, object]] = field(default_factory=list)
    linked_draw_pairs: list[tuple[str, str]] = field(default_factory=list)
    deathrattle_copy_effects: int = 0
    friendly_deaths: int = 0
    fallen_deathrattles: list[Unit] = field(default_factory=list)
    fallen_demons: list[str] = field(default_factory=list)
    deathrattles_summoned: int = 0
    jade_golems_summoned: int = 0
    upgraded_coin: str = ""
    fallen_minion_keys: list[str] = field(default_factory=list)
    reborn_history: list[str] = field(default_factory=list)
    heralds: int = 0
    deathwing_discount: int = 0
    yogg_turn_used: bool = False
    double_next_spell: bool = False
    cthun_in_opening_deck: bool = False
    cthun_powers_used: set[int] = field(default_factory=set)
    cthun_discount: int = 0
    minions_only: bool = False
    cthun_rituals: list[int] = field(default_factory=list)
    pending_cthun_choices: int = 0
    pending_discoveries: list[tuple[tuple[str, ...], bool]] = field(default_factory=list)
    mana_spent_on_minions: int = 0
    next_card_discount: int = 0
    next_card_type_discounts: dict[str, tuple[str, int]] = field(default_factory=dict)
    next_beast_discount: int = 0
    next_murloc_discount: int = 0
    next_murloc_shield: bool = False
    next_murloc_health_cap: int = 0
    last_heal_turn: int = -1
    shadow_repeats: list[Spell] = field(default_factory=list)
    next_spell_discount: int = 0
    next_outcast_discount: int = 0
    last_armor_gain: int = -1
    spell_taxes: list[tuple[int, int]] = field(default_factory=list)
    next_turn_spell_tax: int = 0
    minion_tax: int = 0
    pending_minion_tax: int = 0
    acceleration_auras: list[int] = field(default_factory=list)
    chronological_auras: list[int] = field(default_factory=list)
    armor_golem_due: list[int] = field(default_factory=list)
    start_draw_discover_discount: int = 0
    oathbinder_auras: list[int] = field(default_factory=list)
    spell_auras: list[tuple[str, int]] = field(default_factory=list)
    next_turn_effects: list[ScheduledEffect] = field(default_factory=list)
    scheduled_hero_attack: list[tuple[int, int]] = field(default_factory=list)


class DuelEngine:
    def __init__(
        self, players: list[tuple[str, tuple[str, ...]]], rng: random.Random | None = None,
        *, crests: tuple[str, str] = ("MAGE", "HUNTER"), cards=CARDS,
        energy_limit: int = TURN_ENERGY, hearthstone: bool = False,
        summon_pools: dict[SummonPool, tuple[str, ...]] | None = None,
    ) -> None:
        rng = rng or random.Random()
        self.rng = rng
        self.cards = dict(cards)
        self.summon_pools = dict(summon_pools or {})
        if hearthstone:
            self.cards[COIN] = DuelCard("La Pièce", 0, "Donne 1 mana pour ce tour.", effect="coin",
                                        art_id="GAME_005")
            self.cards["JAIL_443t"] = DuelCard(
                "Plaie", 1, "Se lance quand piochée. Inflige 2 dégâts à votre héros.",
                effect="catalog_spell", spell=Spell("blight_damage", 2),
                cast_when_drawn=True, added_to_deck=True, collection_classes=frozenset({"DEATHKNIGHT"}),
            )
            self.cards["TLC_813"] = DuelCard(
                "Lianes purificatrices", 1, "Donne +2 PV à un serviteur allié ou -2 PV à un serviteur adverse.",
                effect="catalog_spell", spell=Spell("purifying_vines", 2, "any_unit"),
                spell_school="HOLY", collection_classes=frozenset({"PRIEST"}),
            )
            seed_types = frozenset({"BEAST", "UNDEAD"})
            seed_class = frozenset({"DEMONHUNTER"})
            self.cards["EDR_840t"] = DuelCard(
                "Graineffroi du molosse", 2, "En sommeil pendant 2 tours. À son réveil, donne +3 ATQ à votre héros ce tour.",
                4, 4, dormant_turns=2, awaken=Spell("hero_attack", 3),
                minion_types=seed_types, collection_classes=seed_class,
            )
            self.cards["EDR_840t1"] = DuelCard(
                "Graineffroi du corbeau", 1, "Insaisissable. En sommeil pendant 1 tour.",
                3, 3, dormant_turns=1, keywords=frozenset({"ELUSIVE"}),
                minion_types=seed_types, collection_classes=seed_class,
            )
            self.cards["EDR_840t2"] = DuelCard(
                "Graineffroi du serpent", 3, "Provocation. Vol de vie. En sommeil pendant 3 tours.",
                5, 5, dormant_turns=3, guard=True, keywords=frozenset({"TAUNT", "LIFESTEAL"}),
                minion_types=seed_types, collection_classes=seed_class,
            )
            self.cards.setdefault("CORE_EX1_129", DuelCard(
                "Éventail de couteaux", 2, "Inflige 1 dégât aux serviteurs adverses. Vous piochez une carte.",
                effect="catalog_spell", spell=Spell("enemy_board_draw", 1),
                collection_classes=frozenset({"ROGUE"}),
            ))
            self.cards["TLC_630t"] = DuelCard(
                "Dard gorishi", 1, "Inflige 2 points de dégâts. Invoque une larve 2/1 avec Ruée.",
                effect="catalog_spell", spell=Spell("damage_and_summon_token", 2, "any_character", token="TLC_903t"),
                collection_classes=frozenset({"DEMONHUNTER"}),
            )
            self.cards["TLC_903t"] = DuelCard(
                "Larve silithide", 1, "Ruée", 2, 1, keywords=frozenset({"RUSH"}),
                minion_types=frozenset({"BEAST"}), collection_classes=frozenset({"DEMONHUNTER"}),
            )
            self.cards["ICC_838t"] = DuelCard(
                "Champion gelé", 1, "Râle d’agonie : ajoute un serviteur légendaire aléatoire dans votre main.",
                0, 1, deathrattle=Spell("generate_legendary_minion", 0),
            )
            self.cards["TIME_713t"] = DuelCard(
                "Coffre intemporel", 3, "Râle d’agonie : remplit la main de votre adversaire de pièces.",
                0, 8, deathrattle=Spell("fill_enemy_hand_coins", 0),
            )
            self.cards[BANANA] = DuelCard(
                "Banane", 1, "Donne +1/+1 à un serviteur.",
                effect="catalog_spell", spell=Spell("buff_unit", 1, "any_unit", extra=1),
            )
            self.cards[FINAL_RECKONING] = DuelCard(
                "Rétorsion finale", 2, "Vol de vie. Inflige 3 dégâts à tous les serviteurs adverses.",
                effect="catalog_spell", spell=Spell("final_reckoning", 3), spell_school="HOLY",
                added_to_deck=True,
            )
            self.cards[ACORN] = DuelCard(
                "Gland", 1, "Joué quand pioché. Invoque un écureuil 2/1.", effect="catalog_spell",
                spell=Spell("summon", 1, token="duel_squirrel"), cast_when_drawn=True, added_to_deck=True,
            )
            self.cards["EDR_810t"] = DuelCard(
                "Sangsue", 1, "À la fin de votre tour, vole 1 PV à l’adversaire qui en a le moins.",
                0, 2, end_turn_spell=Spell("leech_health", 1), minion_types=frozenset({"BEAST"}),
            )
            self.cards.setdefault(ARCANE_MISSILES, DuelCard(
                "Projectiles des Arcanes", 1, "Inflige 3 dégâts répartis entre les adversaires.",
                effect="catalog_spell", spell=Spell("split_enemy_damage", 3), spell_school="ARCANE",
            ))
            self.cards[DARK_EMBRACE] = DuelCard(
                "Sombre étreinte", 2, "Inflige 4 points de dégâts.",
                effect="catalog_spell", spell=Spell("damage", 4, "any_character"), spell_school="SHADOW",
            )
            self.cards[ECTOPLASM] = DuelCard(
                "Ectoplasme", 3, "Réinvoque les serviteurs alliés englués.",
                effect="catalog_spell", spell=Spell("resummon_slimed", 0), spell_school="SHADOW",
            )
            elemental = frozenset({"ELEMENTAL"})
            life, death = EQUILIBRIUM_REWARDS.values()
            self.cards[life] = DuelCard(
                "Sol’etos, souffle de vie", 5, "Provocation. Cri de guerre : invoque une copie de ce serviteur.",
                4, 4, guard=True, keywords=frozenset({"TAUNT"}), legendary=True, minion_types=elemental,
                battlecry=Spell("summon_self_copy", 1),
            )
            self.cards[death] = DuelCard(
                "Sol’etos, toucher de la mort", 5, "Réincarnation. Râle d’agonie : inflige 5 dégâts à un adversaire aléatoire.",
                4, 4, keywords=frozenset({"REBORN"}), legendary=True, minion_types=elemental,
                deathrattle=Spell("random_enemy_damage", 5),
            )
            self.cards[SOLETOS] = replace(
                self.cards[life], name="Sol’etos, renaissance du cycle", attack=8, health=8,
                description="Provocation, Réincarnation. Cri de guerre : invoque une copie de ce serviteur. "
                            "Râle d’agonie : inflige 5 dégâts à un adversaire aléatoire.",
                keywords=frozenset({"TAUNT", "REBORN"}), deathrattle=self.cards[death].deathrattle,
            )
        self.energy_limit = energy_limit
        self.hearthstone = hearthstone
        self.max_health = 30 if hearthstone else MAX_RESOLVE
        self.hand_limit = MAX_HAND if hearthstone else HAND_LIMIT
        self.board_limit = MAX_BOARD if hearthstone else BOARD_CAPACITY
        self.players = [DuelPlayer(name, list(deck), crest) for (name, deck), crest in zip(players, crests)]
        for player in self.players:
            player.starting_deck = tuple(player.deck)
        self.pending_damage_effects: list[tuple[int, Unit | None, Spell | None]] = []
        self.mana_cap = MAX_MANA + sum(
            self.cards[key].starting_mana_cap_bonus for player in self.players for key in player.deck
        ) if hearthstone else MAX_MANA
        self.active = rng.randrange(2)
        if hearthstone:
            has_aya = ["JAIL_504" in player.deck for player in self.players]
            if has_aya[0] != has_aya[1]:
                self.active = 1 if has_aya[0] else 0
        self.turn = 0
        self.summon_order = 0
        self.revision = 0
        self.winner: int | None = None
        self.history: list[str] = []
        self.motion: dict | None = None
        self.choice: DiscoverChoice | None = None
        self.pending_rewind: tuple[dict, dict, dict[str, DuelCard], int] | None = None
        self.ysondre_deaths = 0
        self.rewind_echo: RewindEcho | None = None
        self.extra_turn_pending = False
        self.yogg_controls_turn = False
        self.generated_copies = 0
        self.mulligan_pending = {0, 1} if hearthstone else set()
        for seat, player in enumerate(self.players):
            player.resolve = player.max_health = self.max_health
            if hearthstone:
                self._apply_opening_deck_effects(player)
            rng.shuffle(player.deck)
            opening_size = 3 if hearthstone and seat == self.active else 4
            if hearthstone:
                for quest in ("TLC_817", "TLC_602", "TLC_460", "TLC_830"):
                    if quest in player.deck:
                        player.deck.remove(quest)
                        player.hand.append(quest)
            for _ in range(opening_size - len(player.hand)):
                player.hand.append(player.deck.pop())
        if not hearthstone:
            self._start_turn()

    def _apply_opening_deck_effects(self, player: DuelPlayer) -> None:
        original = tuple(player.deck)
        player.cthun_in_opening_deck = "BE_013" in original
        for source in original:
            card = self.cards[source]
            if card.starting_mana_jump:
                max_cost, turns, mana = card.starting_mana_jump
                if all(self.cards[key].cost <= max_cost for key in original):
                    player.opening_mana_jump = (turns, mana)
            if card.overdraw_recovery_discount is not None:
                player.overdraw_recovery_discount = card.overdraw_recovery_discount
            if card.grants_verr_minh_powers:
                powers = []
                if sum(not self.cards[key].effect for key in original) == 1:
                    powers.append("JAIL_800hp1")
                if not any(self.cards[key].is_spell for key in original):
                    powers.append("JAIL_800hp2")
                player.passive_powers = tuple(powers)
            if card.duplicate_legendaries:
                player.deck.extend(self._variant(key, added_to_deck=True) for key in original
                                   if self.cards[key].legendary and self.cards[key].name != self.cards[source].name)

    def apply(self, actor: int, intent: dict, *, automated: bool = False, rewinds_left: int | None = None) -> None:
        if self.winner is not None:
            raise ValueError("Le duel est terminé.")
        revision = intent.get("revision")
        if type(revision) is not int or revision != self.revision:
            raise ValueError("Le plateau a changé. Réessaie avec le nouvel état.")

        kind = intent.get("kind")
        if self.mulligan_pending:
            if kind != "mulligan" or actor not in self.mulligan_pending:
                raise ValueError("Le choix des cartes de départ est encore en cours.")
            self._mulligan(actor, intent.get("indices"))
            self.revision += 1
            return
        if kind == "say_sorry":
            player = self.players[actor]
            if not player.can_say_sorry:
                raise ValueError("L’émote Pardon n’est pas disponible.")
            self.history.append(f"{player.name} dit « Pardon ! »")
            self.motion = None
            self.revision += 1
            return
        if actor != self.active:
            raise ValueError("Ce n’est pas ton tour.")
        if self.yogg_controls_turn and not automated:
            raise ValueError("Yogg-Saron contrôle ce tour.")
        continuing_discovery = self.choice is not None and kind == "choose"
        if self.pending_rewind is not None and not continuing_discovery:
            if self.choice is not None:
                raise ValueError("Termine la Découverte avant de reprendre ton tour.")
            if kind not in {"keep_timeline", "rewind"}:
                raise ValueError("Choisis d’abord de conserver le résultat ou de rembobiner.")
            previous_intent, previous_state, previous_cards, remaining = self.pending_rewind
            self.pending_rewind = None
            if kind == "rewind":
                self.__dict__.update(previous_state)
                self.cards.clear()
                self.cards.update(previous_cards)
                self.revision = revision
                self.apply(actor, {**previous_intent, "revision": revision}, automated=automated,
                           rewinds_left=remaining - 1)
            else:
                self.motion = None
                self.revision += 1
            return
        if self.choice is not None and kind != "choose":
            raise ValueError("Termine la Découverte avant de reprendre ton tour.")
        self._visual_events = []
        motion = None
        rewind_snapshot = self.pending_rewind if continuing_discovery else None
        if kind == "play":
            hand = self.players[actor].hand
            slot = self._index(intent.get("index"), len(hand), "Carte absente de la main.")
            count = self.cards[hand[slot]].rewinds if rewinds_left is None else rewinds_left
            keeps_outcomes = bool(count and any(
                unit.health > 0 and not unit.silenced and not unit.dormant_remaining
                and self.cards[unit.card_id].keeps_rewind_outcomes for unit in self.players[actor].board
            ))
            if count and not keeps_outcomes:
                state = deepcopy({key: value for key, value in vars(self).items()
                                  if key not in {"rng", "cards", "pending_rewind"}})
                rewind_snapshot = (dict(intent), state, self.cards.copy(), count)
            played_key = hand[slot]
            self._visual_events.append({"kind": "play", "actor": actor, "card": played_key})
            motion = self._play(actor, intent.get("index"), intent.get("target"),
                                intent.get("position"), intent.get("option"), rewound=rewinds_left is not None,
                                rewind_echoes=count if keeps_outcomes else 0)
            self._discard_linked_draws(self.players[actor], played_key)
        elif kind == "power":
            motion = self._hero_power(actor, intent.get("target"))
        elif kind == "strike":
            motion = self._strike(actor, intent.get("index"), intent.get("target"))
        elif kind == "hero_strike":
            motion = self._strike(actor, HERO_TARGET, intent.get("target"))
        elif kind == "location":
            motion = self._activate_location(actor, intent.get("index"), intent.get("target"))
        elif kind == "trade":
            self._trade(actor, intent.get("index"))
        elif kind == "prepare":
            self._prepare(actor, intent.get("index"))
        elif kind == "choose":
            self._choose(actor, intent.get("index"), intent.get("target"))
        elif kind == "old_god_ability":
            motion = self._activate_old_god(actor, intent.get("index"), intent.get("option"), intent.get("target"))
        elif kind != "end":
            raise ValueError("Action inconnue.")
        if kind != "end":
            deaths = self._resolve_deaths()
            while self.rewind_echo and self.choice is None and all(side.resolve > 0 for side in self.players):
                echo = self.rewind_echo
                self.rewind_echo = replace(echo, count=echo.count - 1) if echo.count > 1 else None
                self._resolve_rewind_echo(actor, echo)
                echo_deaths = self._resolve_deaths()
                deaths = deaths or echo_deaths
            if deaths:
                if kind in {"strike", "hero_strike"}:
                    deaths.sort(key=lambda point: point[0] == actor)
                motion = {**(motion or {"actor": actor}), "deaths": deaths}
        self._resolve_after_play_secrets(actor)
        if kind == "end" or self.extra_turn_pending:
            self._end_turn(actor)
            deaths = self._resolve_deaths()
            self._return_overdrawn_cards()
            if deaths:
                motion = {**(motion or {"actor": actor}), "deaths": deaths}
            if all(player.resolve > 0 for player in self.players):
                player = self.players[actor]
                if player.lost_city_remaining:
                    player.lost_city_remaining -= 1
                    if not player.lost_city_remaining:
                        player.lost_city_reward_pending = True
                self.yogg_controls_turn = self.extra_turn_pending
                self.extra_turn_pending = False
                extra_turn = player.extra_turn_queued
                player.extra_turn_queued = False
                if not self.yogg_controls_turn and not extra_turn:
                    self.active = 1 - self.active
                self._start_turn()
        self._return_overdrawn_cards()
        for player in self.players:
            self._replace_aya_coins(player)
            if player.crystal_core_stats:
                self._refresh_crystal_core_zones(player)
            if player.lost_city_reward_pending and len(player.hand) < self.hand_limit and player.resolve > 0:
                self.cards.setdefault("TLC_602t", DuelCard(
                    "Latorvius, œil de la cité", 5,
                    "Cri de guerre · Vous obtenez 2 récompenses de quête aléatoires de Voyage au centre d’Un’Goro.",
                    8, 8, battlecry=Spell("latorvius_rewards", 2), legendary=True,
                ))
                player.hand.append("TLC_602t")
                player.lost_city_reward_pending = False
        player = self.players[actor]
        while self.choice is None and player.pending_spell_recasts and all(side.resolve > 0 for side in self.players):
            key, target = player.pending_spell_recasts.pop(0)
            self._cast_automatically(actor, key, target)
            self._resolve_deaths()
        if self.choice is None and player.food_chain_played_beasts:
            for beast in player.food_chain_played_beasts:
                attack = self._unit_attack(actor, beast)
                if attack in player.food_chain_remaining:
                    player.food_chain_remaining.remove(attack)
                    if not player.food_chain_remaining and len(player.hand) < self.hand_limit:
                        self.cards.setdefault("TLC_830t", DuelCard(
                            "Shokk, tyran de la jungle", 5,
                            "Ruée. Cri de guerre : découvre une Bête à 8, 6 et 4 ATQ. Elles coûtent (2).",
                            9, 9, keywords=frozenset({"RUSH"}), minion_types=frozenset({"BEAST"}),
                            battlecry=Spell("shokk_discover", 8), legendary=True,
                        ))
                        player.hand.append("TLC_830t")
            player.food_chain_played_beasts.clear()
        while self.choice is None and player.origin_stone_cards and all(side.resolve > 0 for side in self.players):
            self._resolve_origin_stone_card(actor, player.origin_stone_cards.pop(0))
            self._resolve_deaths()
        defeated = [index for index, player in enumerate(self.players) if player.resolve == 0]
        if len(defeated) == 2:
            self.winner = DRAW
            self.history.append("Égalité.")
        elif defeated:
            self.winner = 1 - defeated[0]
            self.history.append(f"{self.players[self.winner].name} remporte le duel.")
        if self.choice is None and self.winner is None and self.players[actor].storm_gates_reward_pending:
            player = self.players[actor]
            player.storm_gates_reward_pending = False
            self._offer_zombeast(actor, player.storm_gates_discount)
        player = self.players[actor]
        while self.choice is None and self.winner is None and player.pending_discoveries:
            options, from_deck = player.pending_discoveries.pop(0)
            if from_deck:
                by_marker = {self.cards[key].discovery_deck_marker: slot for slot, key in enumerate(player.deck)
                             if self.cards[key].discovery_deck_marker}
                slots = tuple(by_marker[marker] for marker in options if marker in by_marker)
                if slots:
                    self.choice = DiscoverChoice(actor, slots)
            else:
                self.choice = DiscoverChoice(actor, (), offered_cards=options)
        if self._visual_events:
            motion = {**(motion or {"actor": actor}), "visual_events": self._visual_events}
        self._visual_events = None
        self.motion = motion
        self.revision += 1
        self.pending_rewind = rewind_snapshot if self.winner is None else None

    def _choose(self, actor: int, index: object, target: object = None) -> None:
        choice = self.choice
        if not choice or choice.actor != actor:
            raise ValueError("Aucune Découverte en cours.")
        player = self.players[actor]
        if choice.elise_stage:
            self._choose_elise_craft(actor, choice, index)
            return
        if composition := choice.composition:
            option = self._index(index, len(choice.offered_cards), "Cette option n’est pas proposée.")
            chosen = choice.offered_cards[option]
            if composition.picks_remaining:
                self._offer_spell_composition(actor, replace(
                    composition,
                    remaining_effects=tuple(key for key in composition.remaining_effects if key != chosen),
                    picks_remaining=composition.picks_remaining - 1,
                    selected_effects=(*composition.selected_effects, chosen),
                ))
            else:
                self.choice = None
                if len(player.hand) < self.hand_limit:
                    template = self.cards[chosen]
                    components = tuple(self.cards[key] for key in composition.selected_effects)
                    effect = replace(template.spell, steps=tuple(component.spell for component in components))
                    description = "\n".join((template.description, *(component.description for component in components)))
                    player.hand.append(self._variant(chosen, spell=effect, description=description))
            return
        if choice.aya_coin_count:
            option = self._index(index, len(choice.offered_cards), "Cette contrefaçon n’est pas proposée.")
            player.upgraded_coin = choice.offered_cards[option]
            self._replace_aya_coins(player)
            player.hand.extend([player.upgraded_coin] * min(choice.aya_coin_count, self.hand_limit - len(player.hand)))
            self.choice = None
            return
        if choice.refreshable_spells and index == len(choice.offered_cards) - 1:
            self.choice = None
            if self.rng.randrange(5) == 0:
                self._damage_hero(player, 5)
            if player.resolve > 0:
                self._spell(actor, "skeleton_key", 0, "", None)
            return
        if choice.augur_enemy_slots:
            option = self._index(index, len(choice.augur_enemy_slots), "Cette carte n’est pas proposée.")
            enemy = self.players[1 - actor]
            slot = choice.augur_enemy_slots[option]
            key = self._variant(enemy.hand[slot])
            self._replace_hand_card(enemy, slot, key)
            choice.source_unit.augur_marked_cards += (key,)
            self.choice = None
            return
        if choice.qonzu_spell:
            option = self._index(index, 2, "Cette destination n’est pas proposée.")
            if option:
                self.players[1 - actor].deck.append(choice.qonzu_spell)
            elif len(player.hand) < self.hand_limit:
                player.hand.append(choice.qonzu_spell)
            self.choice = None
            return
        if choice.holmes_reward:
            option = self._index(index, len(choice.offered_cards), "Cette carte n’est pas proposée.")
            name = self.cards[choice.offered_cards[option]].name.casefold()
            self.players[1 - actor].holmes_predictions.append((name, choice.holmes_reward))
            self.choice = None
            return
        if choice.adapting:
            option = self._index(index, len(choice.offered_cards), "Cette adaptation n’est pas proposée.")
            adaptation = int(choice.offered_cards[option].split(":")[-1])
            _, attack, health, keyword = ADAPTATIONS[adaptation]
            unit = choice.source_unit
            self.choice = None
            if unit is not None and unit.health > 0:
                self._buff(unit, attack, health, taunt=keyword == "TAUNT")
                if keyword == "SPORES":
                    unit.granted_deathrattles += (Spell("summon", 2, token="duel_sapling"),)
                elif keyword:
                    unit.granted_keywords |= {keyword}
                    if keyword == "DIVINE_SHIELD":
                        unit.shield = True
                    elif keyword == "STEALTH" and not unit.stealth:
                        unit.stealth = unit.adapt_stealth = True
                if choice.repeats:
                    self._offer_adaptation(actor, unit, choice.repeats)
            return
        if choice.hand_choice_slots:
            option = self._index(index, len(choice.hand_choice_slots), "Cette carte n’est pas proposée.")
            if choice.hand_choice_action == "coin":
                self._replace_hand_card(player, choice.hand_choice_slots[option], COIN)
                self.choice = None
                return
            key = player.hand.pop(choice.hand_choice_slots[option])
            self.choice = None
            if choice.hand_choice_action == "give":
                enemy = self.players[1 - actor]
                if len(enemy.hand) < self.hand_limit:
                    enemy.hand.append(key)
                self.history.append(f"{player.name} donne {self.cards[key].name} à {enemy.name}.")
            else:
                player.deck.insert(self.rng.randrange(len(player.deck) + 1), key)
                self.history.append(f"{player.name} remet une carte dans son deck.")
            return
        if choice.earth_roar_slots:
            option = self._index(index, len(choice.earth_roar_slots), "Cette cible n’est pas proposée.")
            unit = self.players[1 - actor].board[choice.earth_roar_slots[option]]
            self.choice = None
            if choice.steal_health_amount:
                stolen = min(choice.steal_health_amount, unit.health)
                unit.max_health = self._max_health(unit) - stolen
                unit.health -= stolen
                source = choice.source_unit
                if source is not None and source.health > 0:
                    self._buff(source, 0, stolen)
                self._resolve_deaths()
                if choice.repeats:
                    self._offer_health_to_steal(actor, source, choice.steal_health_amount, choice.repeats)
            else:
                unit.health = unit.max_health = 1
            return
        if choice.cthun_options:
            option = choice.cthun_options[self._index(index, len(choice.cthun_options), "Cette option n’est pas proposée.")]
            self._cthun_power(actor, option, target, choice.source_unit)
            self.choice = None
            if choice.repeats:
                self._offer_cthun(actor, choice.source_unit, repeats=choice.repeats - 1)
            return
        if choice.imbue_taka:
            option = self._index(index, len(choice.offered_cards), "Cette option n’est pas proposée.")
            self._record_discovery(actor, choice.offered_cards, option)
            chosen = choice.offered_cards[option]
            unit = choice.source_unit
            card = self.cards[chosen]
            self._buff(unit, card.attack, card.health)
            unit.taka_beasts += (chosen,)
            self.choice = None
            if choice.repeats:
                self._offer_taka_beast(actor, unit)
            return
        if choice.building_zombeast:
            option = self._index(index, len(choice.offered_cards), "Cette option n’est pas proposée.")
            chosen = choice.offered_cards[option]
            self.choice = None
            if choice.zombeast_first is None:
                self._offer_zombeast(actor, choice.discount, first=chosen)
            elif len(player.hand) < self.hand_limit:
                key = choice.zombeast_first
                first, second = self.cards[key], self.cards[chosen]
                player.hand.append(self._variant(
                    key, name="Bête zombifiée", attack=first.attack + second.attack,
                    health=first.health + second.health, cost=max(0, first.cost + second.cost - choice.discount),
                    minion_types=frozenset({"BEAST", "UNDEAD"}), keywords=first.keywords | second.keywords,
                    guard=first.guard or second.guard, legendary=False, printed_stats=None,
                    dormant_turns=max(first.dormant_turns, second.dormant_turns), awaken=first.awaken or second.awaken,
                    description=f"{first.description}\n{second.description}",
                ))
            return
        if choice.offered_cards and not choice.deck_slots:
            option = self._index(index, len(choice.offered_cards), "Cette option n’est pas proposée.")
            chosen = choice.offered_cards[option]
            self.choice = None
            if choice.assembly:
                if len(player.hand) < self.hand_limit:
                    player.hand.append(chosen)
                self.history.append(f"{player.name} assemble {self.cards[chosen].name}.")
                return
            if choice.cataclysms:
                name, _, effect = CATACLYSMS[chosen]
                self.history.append(f"{player.name} déclenche {name}.")
                self._resolve_effect(actor, effect)
                if choice.cataclysms > 1:
                    others = tuple(key for key in choice.offered_cards if key != chosen)
                    self.choice = replace(choice, offered_cards=others, cataclysms=choice.cataclysms - 1)
                return
            if choice.suspect_slot == option:
                watfin = choice.source_unit
                if watfin is not None and watfin.health > 0 and not watfin.silenced:
                    self._buff(watfin, 1, 1)
            if choice.archaedas_discovery and len(player.hand) < self.hand_limit:
                spell = self.cards[chosen]
                key = f"duel_archaedas_weapon:{chosen}"
                self.cards.setdefault(key, DuelCard(
                    spell.name, spell.cost, f"Après chaque attaque, lance {spell.name}.",
                    3, 3, effect="weapon", art_id=spell.art_id or chosen,
                    after_hero_attack=Spell("cast_card", 0, token=chosen),
                ))
                player.hand.append(key)
            elif choice.qonzu_discovery:
                destinations = ("duel_qonzu_keep", "duel_qonzu_send")
                for key, label in zip(destinations, ("Garder le sort", "Placer le sort sur le deck adverse")):
                    self.cards.setdefault(key, DuelCard(label, 0, "", effect="catalog_spell"))
                self.choice = DiscoverChoice(actor, (), offered_cards=destinations, qonzu_spell=chosen)
            elif choice.put_on_top:
                card = self.cards[chosen]
                chosen = self._variant(chosen, cost=max(0, card.cost - choice.discount))
                player.deck.append(chosen)
            elif choice.gifts and choice.gifts[option] == "top":
                player.deck.append(chosen)
                self.history.append(f"{self.cards[chosen].name} rejoint le sommet du deck de {player.name}.")
            elif not choice.summon_only and len(player.hand) < self.hand_limit:
                if choice.temporary or (choice.discount and not choice.gifts):
                    cost = max(0, self.cards[chosen].cost - (choice.discount if not choice.gifts else 0))
                    chosen = self._variant(chosen, temporary=choice.temporary, cost=cost)
                if choice.followup_on_play:
                    others = tuple(key for slot, key in enumerate(choice.offered_cards) if slot != option)
                    chosen = self._variant(chosen, discovery_followup_cards=others, discovery_followup_turn=self.turn)
                player.hand.append(chosen)
                if choice.copy_selected_card and len(player.hand) < self.hand_limit:
                    player.hand.append(self._variant(chosen))
            if ((choice.summon_copy_stats is not None or choice.summon_only)
                    and len(player.board) + len(player.locations) < self.board_limit):
                summoned = chosen
                if choice.summon_copy_stats is not None:
                    attack, health = choice.summon_copy_stats
                    original = self.cards[chosen]
                    summoned = self._variant(chosen, attack=attack, health=health,
                                             printed_stats=original.printed_stats or (original.attack, original.health))
                for _ in range(min(choice.summon_count, self.board_limit - len(player.board) - len(player.locations))):
                    self._summon(player, summoned)
            self.history.append(f"{player.name} découvre {self.cards[chosen].name}.")
            if choice.scion_discovery and choice.source_unit is not None:
                unit = choice.source_unit
                if unit.health > 0 and not unit.silenced and not unit.dormant_remaining:
                    for rune, bonus in RUNE_BONUSES:
                        if getattr(self.cards[chosen], rune):
                            self._grant_bonus(unit, bonus)
            discovery_options = choice.offered_cards[:-1] if choice.refreshable_spells else choice.offered_cards
            self._record_discovery(actor, discovery_options, option)
            if choice.shuffle_unselected_cards:
                others = [key for slot, key in enumerate(choice.shuffle_unselected_cards) if slot != option]
                if others:
                    player.deck.extend(others)
                    self.rng.shuffle(player.deck)
            if choice.beast_gifts and choice.repeats:
                self._offer_dark_gift(actor, repeats=choice.repeats - 1, beast_discount=choice.discount)
            if choice.suspect_slot is not None and choice.repeats:
                self._offer_watfin_suspect(actor, choice.source_unit)
            if choice.dragon_discovery and choice.repeats:
                self._offer_dragon_discovery(actor)
            if choice.solitude_discount:
                self._resolve_effect(actor, Spell("solitude", choice.repeats, extra=choice.solitude_discount))
            if choice.next_discovery:
                self._resolve_effect(actor, choice.next_discovery)
            if choice.pocket_dimension_seen:
                self._offer_pocket_dimension(actor, choice.pocket_dimension_seen)
            if choice.shokk_next_attack >= 4:
                self._resolve_effect(actor, Spell("shokk_discover", choice.shokk_next_attack))
            return
        options = choice.deck_slots
        option = self._index(index, len(options), "Cette option n’est pas proposée.")
        discovered_options = tuple(player.deck[slot] for slot in options)
        selected_slot = options[option]
        chosen = player.deck[selected_slot]
        if choice.followup_on_play:
            others = []
            for slot in options:
                if slot != selected_slot:
                    key = player.deck[slot]
                    marker = self.cards[key].discovery_deck_marker
                    if not marker:
                        marker = f"cultist_map:{self.generated_copies + 1}"
                        player.deck[slot] = self._variant(key, discovery_deck_marker=marker)
                    others.append(marker)
            chosen = self._variant(chosen, discovery_followup_cards=tuple(others),
                                   discovery_followup_turn=self.turn, discovery_followup_from_deck=True)
        removed = options if choice.destroy_other_choices else (selected_slot,)
        destroyed = [player.deck[slot] for slot in removed if slot != selected_slot]
        for slot in sorted(removed, reverse=True):
            player.deck.pop(slot)
        if choice.offered_cards:
            chosen = choice.offered_cards[option]
        if choice.gifts and choice.gifts[option] == "top":
            player.deck.append(chosen)
            self.history.append(f"{self.cards[chosen].name} retourne au sommet du deck de {player.name}.")
        elif len(player.hand) < self.hand_limit:
            card = self.cards[chosen]
            if choice.temporary or choice.discount:
                chosen = self._variant(chosen, temporary=choice.temporary, cost=max(0, card.cost - choice.discount))
            player.hand.append(chosen)
            self.history.append(f"{player.name} découvre une carte de sa pioche.")
        else:
            self.history.append(f"{player.name} brûle {self.cards[chosen].name} (main pleine).")
        self._record_discovery(actor, discovered_options, option)
        self.choice = None
        for key in destroyed:
            self._trigger_off_board_deathrattle(key)
        if choice.repeats:
            self._offer_dark_gift(actor, repeats=choice.repeats - 1)
        if self.choice is None and player.pending_cthun_choices:
            repeats = player.pending_cthun_choices - 1
            player.pending_cthun_choices = 0
            self._offer_cthun(actor, repeats=repeats)

    @staticmethod
    def _assemble_part(card: DuelCard) -> tuple[str, Spell] | None:
        parts = [("battlecry", card.battlecry)] if card.battlecry and not card.deathrattle else (
            [("deathrattle", card.deathrattle)] if card.deathrattle and not card.battlecry else []
        )
        unsupported_extra = (
            card.board_triggers or card.end_turn_spell or card.board_growth or card.spell_damage
            or card.wounded_spell_damage or card.end_turn_damage
            or card.end_turn_attack_weakest or card.other_minions_attack_aura or card.murloc_attack_aura
            or card.finja_summons or card.kindred_effect or card.summon_effect
        )
        if len(parts) != 1 or unsupported_extra:
            return None
        trigger, effect = parts[0]
        if trigger not in {"battlecry", "deathrattle"}:
            return None
        if trigger == "deathrattle" and effect.targets:
            return None
        return trigger, effect

    def _offer_assemble(self, actor: int, cost: int, token: str = "") -> None:
        player = self.players[actor]
        pool = tuple(key for key in self.summon_pools.get(RANDOM_MINION_POOL, ())
                     if key in self.cards and not self.cards[key].effect
                     and self.cards[key].collection_classes & {player.crest, "NEUTRAL"}
                     and self._assemble_part(self.cards[key]) is not None)
        parsed_token = set(token.split())
        base_candidates = []
        for key in pool:
            card = self.cards[key]
            if cost and card.cost != cost:
                continue
            if any(rule.startswith("class:") and rule.partition(":")[2] not in card.collection_classes
                   for rule in parsed_token):
                continue
            if any(rule.startswith("tribe:") and rule.partition(":")[2] not in card.minion_types
                   for rule in parsed_token):
                continue
            if "taunt" in parsed_token and not card.guard and "TAUNT" not in card.keywords:
                continue
            if "deathrattle" in parsed_token and not card.deathrattle:
                continue
            if "end_turn" in parsed_token and not card.end_turn_spell and not any(
                event == "end_turn" for event, _ in card.board_triggers
            ):
                continue
            base_candidates.append(key)
        if not base_candidates:
            return
        base_key = self.rng.choice(base_candidates)
        base = self.cards[base_key]
        base_part = self._assemble_part(base)
        if base_part is None:
            return
        options = [key for key in pool if key != base_key and base.cost <= self.cards[key].cost <= base.cost + 2]
        if len(options) < 2:
            return
        side_keys = self.rng.sample(options, 2)
        assembled = []
        for side_key in side_keys:
            side = self.cards[side_key]
            side_part = self._assemble_part(side)
            if side_part is None:
                continue
            for trigger, effect in (side_part, base_part):
                if trigger != base_part[0] and (trigger == "battlecry" or not base_part[1].targets):
                    variant = self._assembled_variant(base_key, trigger, base_part[1], base, base_part[0])
                    if variant not in assembled:
                        assembled.append(variant)
            trigger, effect = base_part
            if not side_part[1].targets or trigger == "battlecry":
                variant = self._assembled_variant(base_key, trigger, side_part[1], side, side_part[0])
                if variant not in assembled:
                    assembled.append(variant)
        if assembled:
            self.choice = DiscoverChoice(actor, (), offered_cards=tuple(assembled), assembly=True)

    @staticmethod
    def _assemble_action_text(card: DuelCard, trigger: str) -> str:
        text = card.description
        keyword = "Cri de guerre :" if trigger == "battlecry" else "Râle d’agonie :"
        start = text.casefold().find(keyword.casefold())
        return text[start + len(keyword):].strip() if start >= 0 else text

    def _assembled_variant(
        self, base_key: str, trigger: str, effect: Spell, action_source: DuelCard, action_source_trigger: str,
    ) -> str:
        prefix = "Cri de guerre : " if trigger == "battlecry" else "Râle d’agonie : "
        description = prefix + self._assemble_action_text(action_source, action_source_trigger)
        changes = {
            "description": description,
            "battlecry": None,
            "deathrattle": None,
            "end_turn_spell": None,
            "board_triggers": (),
        }
        if trigger == "battlecry":
            changes["battlecry"] = effect
        elif trigger == "deathrattle":
            changes["deathrattle"] = effect
        elif trigger == "end_turn":
            changes["end_turn_spell"] = effect
        else:
            changes["board_triggers"] = ((trigger, effect),)
        return self._variant(base_key, **changes)

    def _offer_spell_composition(self, actor: int, composition: SpellComposition) -> None:
        if composition.picks_remaining:
            remaining = composition.remaining_effects
            options = tuple(self.rng.sample(remaining, min(len(remaining), 3)))
        else:
            options = composition.spell_templates
        self.choice = DiscoverChoice(actor, (), offered_cards=options, composition=composition)

    def _offer_elise_craft(self, actor: int) -> None:
        player = self.players[actor]
        costs = {self.cards[key].cost for key in player.starting_deck if key in self.cards}
        if len(costs) < 10:
            return
        options = []
        for cost in (1, 5, 10):
            key = f"duel_elise_cost:{cost}"
            self.cards.setdefault(key, DuelCard(f"Lieu à {cost} mana", cost, f"Choisir un lieu de {cost} mana.",
                                                art_id="TLC_100"))
            options.append(key)
        self.choice = DiscoverChoice(actor, (), offered_cards=tuple(options), elise_stage="cost")

    def _choose_elise_craft(self, actor: int, choice: DiscoverChoice, index: object) -> None:
        option = self._index(index, len(choice.offered_cards), "Cette option n’est pas proposée.")
        chosen = choice.offered_cards[option]
        if choice.elise_stage == "cost":
            cost = int(chosen.rsplit(":", 1)[1])
            effect_names = ("geyser", "armor", "raptors", "discover", "spellpower", "attack")
            if cost > 1:
                effect_names += ("copy",)
            offered = []
            for name in effect_names:
                key = f"duel_elise_effect:{name}"
                labels = {"geyser": "Geyser jaillissant", "armor": "Flot de lave",
                          "raptors": "Nids de rapaces", "discover": "Inscriptions runiques",
                          "spellpower": "Clair de lune radieux", "attack": "Plantes voraces",
                          "copy": "Cristaux radieux"}
                self.cards.setdefault(key, DuelCard(labels[name], 0, "Choisir cet effet.", art_id="TLC_100"))
                offered.append(key)
            self.choice = DiscoverChoice(actor, (), offered_cards=tuple(offered), elise_stage="effects",
                                         elise_cost=cost)
            return
        effects = (*choice.elise_effects, chosen.rsplit(":", 1)[1])
        remaining = tuple(key for key in choice.offered_cards if key != chosen)
        if len(effects) < 2:
            self.choice = replace(choice, offered_cards=remaining, elise_effects=effects)
            return
        cost = choice.elise_cost
        effect_values = {"geyser": ("Geyser jaillissant", (1, 3, 5)[(1, 5, 10).index(cost)]),
                         "armor": ("Flot de lave", {1: 3, 5: 6, 10: 12}[cost]),
                         "raptors": ("Nids de rapaces", {1: 1, 5: 2, 10: 4}[cost]),
                         "discover": ("Inscriptions runiques", {1: 1, 5: 4, 10: 7}[cost]),
                         "spellpower": ("Clair de lune radieux", {1: 1, 5: 2, 10: 4}[cost]),
                         "attack": ("Plantes voraces", {1: 1, 5: 2, 10: 4}[cost]),
                         "copy": ("Cristaux radieux", {1: 0, 5: 3, 10: 5}[cost])}
        descriptions = {"geyser": "Râle d’agonie : inflige {n} dégâts à tous les adversaires.",
                       "armor": "Vous gagnez {n} points d’armure.",
                       "raptors": "Invoque {n} rapace(s) 2/1 avec Ruée.",
                       "discover": "Découvre un sort. Il coûte {n} cristaux de moins.",
                       "spellpower": "Votre prochain sort bénéficie de Dégâts des sorts : +{n}.",
                       "attack": "Vos personnages ont +{n} ATQ pendant ce tour.",
                       "copy": "Invoque une copie {n}/{n} d’un serviteur allié."}
        name = {1: "Jungle d’Un’Goro", 5: "Course à la terreur", 10: "Crête des flammes"}[cost]
        steps = tuple(Spell(f"elise_{effect}", effect_values[effect][1]) for effect in effects if effect != "geyser")
        geyser = next((Spell("enemy_team", effect_values["geyser"][1]) for effect in effects
                       if effect == "geyser"), None)
        key = f"duel_elise_location:{self.turn}:{len(self.cards)}"
        description = "\n".join(descriptions[effect].format(n=effect_values[effect][1]) for effect in effects)
        if geyser:
            description = description.replace("Râle d’agonie : ", "Râle d’agonie : ", 1)
        self.cards[key] = DuelCard(name, cost, description, 0, 2, effect="location",
                                   art_id="TLC_100", spell=Spell("elise_location", cost,
                                                                  token=",".join(effects),
                                                                  targets="friendly_unit" if "copy" in effects else "",
                                                                  steps=steps), deathrattle=geyser)
        self.choice = None
        if len(self.players[actor].hand) < self.hand_limit:
            self.players[actor].hand.append(key)
        self.history.append(f"{self.players[actor].name} crée {name}.")

    def _variant(self, key: str, **changes) -> str:
        self.generated_copies += 1
        card = self.cards[key]
        generated = f"duel_variant:{self.generated_copies}"
        self.cards[generated] = replace(card, art_id=card.art_id or key, **changes)
        return generated

    def _record_discovery(self, actor: int, options: tuple[str, ...], chosen: int) -> None:
        player = self.players[actor]
        player.last_discover_turn = self.turn
        if player.forbidden_sequence_remaining:
            player.forbidden_sequence_remaining -= 1
            if not player.forbidden_sequence_remaining and len(player.hand) < self.hand_limit:
                self.cards.setdefault("TLC_460t", DuelCard(
                    "Pierre des Origines", 3, "Après une Découverte, joue les autres options et perd 1 durabilité.",
                    0, 8, effect="weapon", legendary=True,
                ))
                player.hand.append("TLC_460t")
        if player.weapon_card and (self.cards[player.weapon_card].art_id or player.weapon_card) == "TLC_460t":
            player.origin_stone_cards.extend(key for slot, key in enumerate(options) if slot != chosen)
            player.durability -= 1
            if player.durability == 0:
                self._break_weapon(actor)

    def _resolve_origin_stone_card(self, actor: int, key: str) -> None:
        player, card = self.players[actor], self.cards[key]
        if card.is_spell:
            self._cast_automatically(actor, key)
        elif card.effect == "weapon":
            self._equip_weapon(actor, key)
        elif card.effect == "hero":
            self._play_hero_card(actor, key)
        elif len(player.board) + len(player.locations) < self.board_limit:
            if card.effect == "location":
                self._place_location(player, key)
            elif not card.effect:
                self._summon(player, key)

    def _buff_card_stats(self, key: str, attack: int, health: int) -> str:
        card = self.cards[key]
        return self._variant(key, attack=card.attack + attack, health=card.health + health,
                             printed_stats=card.printed_stats or (card.attack, card.health))

    def _replace_hand_card(self, player: DuelPlayer, slot: int, replacement: str) -> None:
        original = player.hand[slot]
        player.hand[slot] = replacement
        player.linked_draw_pairs[:] = [
            (replacement if first == original else first, replacement if second == original else second)
            for first, second in player.linked_draw_pairs
        ]
        for unit in player.board:
            if unit.linked_hand_card == original:
                unit.linked_hand_card = replacement
        for side in self.players:
            for unit in side.board:
                if original in unit.augur_marked_cards:
                    unit.augur_marked_cards = tuple(replacement if key == original else key
                                                    for key in unit.augur_marked_cards)

    def _is_aya_coin(self, key: str) -> bool:
        original = self.cards[key].art_id or key
        return original in {COIN, "GAME_005", "CFM_630", "CORE_CFM_630", *AYA_COINS}

    def _replace_aya_coins(self, player: DuelPlayer) -> None:
        if not player.upgraded_coin:
            return
        for slot, key in enumerate(player.hand):
            if key != player.upgraded_coin and self._is_aya_coin(key):
                self._replace_hand_card(player, slot, player.upgraded_coin)
        player.deck[:] = [player.upgraded_coin if self._is_aya_coin(key) else key for key in player.deck]

    def _record_mana_spent(self, player: DuelPlayer, amount: int) -> dict[int, str]:
        previous = {}
        if not amount:
            return previous
        for slot, key in enumerate(player.hand):
            card = self.cards[key]
            effect = card.battlecry
            if effect and effect.kind == "merithra_fill_dragons" and effect.amount:
                previous[slot] = key
                remaining = max(0, effect.amount - amount)
                base = card.description.split("\nMana restant", 1)[0]
                description = f"{base}\nMana restant · {remaining}"
                self._replace_hand_card(player, slot, self._variant(
                    key, battlecry=replace(effect, amount=remaining), description=description,
                ))
        return previous

    def _transform_devourers(self, player: DuelPlayer, source: DuelCard) -> None:
        blood, frost, unholy = source.blood_runes, source.frost_runes, source.unholy_runes
        if not (blood or frost or unholy):
            return
        rules = []
        if blood:
            rules.append("Détruit un serviteur adverse." if blood == 1 else f"Détruit {blood} serviteurs adverses.")
        if frost:
            rules.append(f"Pioche {frost} carte(s) coûtant 3 mana de moins.")
        if unholy:
            rules.append(f"Invoque deux serviteurs aléatoires coûtant {3 * unholy} mana.")
        for slot, key in enumerate(player.hand):
            if self.cards[key].transforms_on_rune_play:
                form = self._variant(
                    key, blood_runes=blood, frost_runes=frost, unholy_runes=unholy,
                    battlecry=Spell("fetid_devourer", blood, "enemy_unit" if blood else ""),
                    description="Cri de guerre · " + " ".join(rules),
                )
                self._replace_hand_card(player, slot, form)

    def _mulligan(self, actor: int, choices: object) -> None:
        player = self.players[actor]
        if not isinstance(choices, list):
            raise ValueError("Choisis les cartes de départ à remplacer.")
        indices = {self._index(index, len(player.hand), "Carte de départ inconnue.") for index in choices}
        if len(indices) != len(choices) or len(indices) > len(player.deck):
            raise ValueError("Choix de cartes de départ invalide.")
        returned = []
        for index in sorted(indices):
            returned.append(player.hand[index])
            player.hand[index] = player.deck.pop()
        if returned:
            player.deck.extend(returned)
            self.rng.shuffle(player.deck)
        self.mulligan_pending.remove(actor)
        if not self.mulligan_pending:
            self.players[1 - self.active].hand.append(COIN)
            for side in self.players:
                side.opening_hand = tuple(side.hand)
            self._start_turn()

    def _end_turn(self, actor: int) -> None:
        player = self.players[actor]
        pool = self.summon_pools.get(("discover_spell_mage", 0), ())
        if pool:
            for slot, key in enumerate(player.hand):
                if self.cards[key].shifting_scroll:
                    replacement = self.rng.choice(pool)
                    self._replace_hand_card(player, slot, self._variant(replacement, shifting_scroll=True))
        player.holmes_predictions.clear()
        player.last_finished_turn = self.turn
        opposing_triggers = tuple(unit for unit in self.players[1 - actor].board
                                 if self.cards[unit.card_id].triggers_each_end_turn)
        spell_auras = player.spell_auras.copy()
        expired = [key for key in player.hand if self.cards[key].temporary]
        player.hand[:] = [key for key in player.hand if not self.cards[key].temporary]
        for key in expired:
            player.discarded.append(key)
            self.history.append(f"{player.name} se défausse de {self.cards[key].name} (temporaire).")
            self._trigger_off_board_deathrattle(key)
        for unit in tuple(player.board):
            if unit.card_id == "duel_nether_portal_permanent":
                for right in (False, True):
                    if len(player.board) + len(player.locations) < self.board_limit:
                        position = next(index for index, ally in enumerate(player.board) if ally is unit)
                        self._summon(player, "duel_nether_imp", position + int(right))
                continue
            if unit.dormant_remaining or unit.health <= 0:
                continue
            if unit.frozen_until == self.turn:
                unit.frozen_until = 0
            if not unit.silenced and unit.card_id == "duel_healing_totem":
                for ally in player.board:
                    self._heal_unit(ally, 1)
            elif not unit.silenced and unit.card_id == "duel_strength_totem":
                allies = [ally for ally in player.board if ally is not unit]
                if allies:
                    self.rng.choice(allies).attack += 1
            elif not unit.silenced and (damage := self.cards[unit.card_id].end_turn_damage):
                enemies = [rival for rival in self.players[1 - actor].board
                           if rival.health > 0 and not rival.dormant_remaining]
                if enemies:
                    self._damage_unit(self.rng.choice(enemies), damage)
            elif not unit.silenced and (effect := self.cards[unit.card_id].end_turn_spell):
                if effect.kind == "force_enemy_minions_to_attack_source":
                    self._force_enemy_minions_to_attack(actor, unit)
                else:
                    self._resolve_effect(actor, effect, source_unit=unit)
            elif not unit.silenced and (growth := self.cards[unit.card_id].end_turn_destroy_right_growth):
                position = next((slot for slot, ally in enumerate(player.board) if ally is unit), None)
                if position is not None and position + 1 < len(player.board):
                    neighbor = player.board[position + 1]
                    if not neighbor.dormant_remaining:
                        self._buff(unit, growth, growth)
                        neighbor.health = 0
            elif not unit.silenced and self.cards[unit.card_id].end_turn_attack_weakest:
                self._attack_weakest_enemy(actor, unit)
            elif (not unit.silenced and self.cards[unit.card_id].end_turn_attack_overflow
                  and self._unit_attack(actor, unit) > 0):
                source = next((slot for slot, ally in enumerate(player.board) if ally is unit), None)
                targets = [slot for slot, rival in enumerate(self.players[1 - actor].board)
                           if rival.health > 0 and not rival.dormant_remaining and "IMMUNE" not in self._keywords(rival)]
                if source is not None and targets:
                    self._strike(actor, source, self.rng.choice(targets), forced=True, overflow=True)
            elif not unit.silenced and self.cards[unit.card_id].devours_at_end_turn:
                slots = [slot for slot, key in enumerate(player.deck) if not self.cards[key].effect]
                if slots:
                    key = player.deck.pop(self.rng.choice(slots))
                    devoured = self.cards[key]
                    unit.devoured_minions.append(key)
                    self._buff(unit, devoured.attack, devoured.health)
            elif not unit.silenced and self.cards[unit.card_id].end_turn_deathrattles:
                for ally in sorted(player.board, key=lambda minion: minion.order):
                    if ally.health > 0 and not ally.dormant_remaining:
                        self._trigger_deathrattle(actor, ally)
            growth = self.cards[unit.card_id].board_growth
            if not unit.silenced and growth and growth[0] == "end_turn_other_minions":
                for ally in player.board:
                    if ally is not unit and ally.health > 0 and not ally.dormant_remaining:
                        self._buff(ally, growth[1], growth[2])
            copies, unit.end_turn_copies = unit.end_turn_copies, 0
            if not unit.silenced and unit.health > 0:
                for _ in range(copies):
                    self._summon_unit_copy(player, unit)
        for unit in opposing_triggers:
            if unit.health > 0 and not unit.silenced and not unit.dormant_remaining:
                self._resolve_effect(1 - actor, self.cards[unit.card_id].end_turn_spell)
        if player.finley_saved_hands:
            player.hand[:] = [key for key in player.hand if not self.cards[key].finley_borrowed_hand]
            for hand in reversed(player.finley_saved_hands):
                for key in hand:
                    if not self.cards[key].finley_borrowed_hand and len(player.hand) < self.hand_limit:
                        player.hand.append(key)
            player.finley_saved_hands.clear()
        for unit in player.board:
            if not unit.dormant_remaining and not unit.silenced and unit.card_id == "duel_ghoul":
                unit.health = 0
        if player.frozen_until == self.turn:
            player.frozen_until = 0
        player.bonus_attack = 0
        player.hero_lifesteal = False
        player.double_next_spell = False
        player.minions_only = False
        player.next_spell_discount = 0
        player.next_turn_spell_tax = 0
        player.minion_tax = 0
        player.spell_taxes[:] = [(amount, turns - 1) for amount, turns in player.spell_taxes if turns > 1]
        player.acceleration_auras[:] = [expiry for expiry in player.acceleration_auras if expiry > self.turn]
        oathbinder_count = len(player.oathbinder_auras)
        for _ in player.chronological_auras:
            if len(player.board) + len(player.locations) < self.board_limit:
                self._summon(player, "duel_time_dragon")
        player.chronological_auras[:] = [turns - 1 for turns in player.chronological_auras if turns > 1]
        for key, turns in spell_auras:
            if any(side.resolve == 0 for side in self.players):
                break
            self._cast_automatically(actor, key)
            player.spell_auras.remove((key, turns))
            if turns > 1:
                player.spell_auras.append((key, turns - 1))
        player.oathbinder_auras[:oathbinder_count] = [
            turns - 1 for turns in player.oathbinder_auras[:oathbinder_count] if turns > 1
        ]
        for side in self.players:
            for unit in side.board:
                unit.temporary_attack = 0
        self._return_borrowed_minions(actor)
        player.turns_finished += 1
        if player.opening_mana_jump and player.turns_finished == player.opening_mana_jump[0]:
            player.max_mana = min(self.mana_cap, player.opening_mana_jump[1])
            player.opening_mana_jump = None
            self.history.append(f"{player.name} passe à {player.max_mana} cristaux de mana.")

    def _start_turn(self) -> None:
        self.turn += 1
        for side in self.players:
            side.friendly_deaths_this_turn = 0
        doomed = [unit for side in self.players for unit in side.board if self.active in unit.nightmare_destroy_for]
        if doomed:
            for unit in doomed:
                unit.health = 0
            self._resolve_deaths()
        for side in self.players:
            side.hero_hits_this_turn = 0
            side.next_beast_discount = 0
            side.performer_groups.clear()
        player = self.players[self.active]
        player.minion_tax, player.pending_minion_tax = player.pending_minion_tax, 0
        player.hero_immune = False
        if self.hearthstone:
            player.max_mana = min(self.mana_cap, player.max_mana + 1)
            player.overload_locked = min(player.max_mana, player.overload_next)
            player.overload_next = 0
            player.energy = player.max_mana - player.overload_locked
            player.energy = min(self.mana_cap, player.energy + len(player.acceleration_auras))
        else:
            player.energy = min(self.energy_limit, TURN_ENERGY + (self.turn - 1) // 2)
        player.power_used = False
        player.cards_played = 0
        player.minions_played_this_turn = 0
        player.combo_cards_played = 0
        player.previous_minion_types, player.minion_types_played = player.minion_types_played, set()
        player.previous_spell_schools, player.spell_schools_played = player.spell_schools_played, set()
        player.spells_played_previous_turn, player.spells_played_this_turn = player.spells_played_this_turn, []
        self._rotate_hand_bonus_effects(player)
        for slot, key in enumerate(player.hand):
            card = self.cards[key]
            if card.battlecry and card.battlecry.kind == "informant_discover":
                previous = card.battlecry.token or player.crest
                crest = self.rng.choice([crest for crest in HERO_POWERS if crest != previous])
                self._replace_hand_card(player, slot, self._variant(
                    key, battlecry=replace(card.battlecry, token=crest),
                    description=f"Cri de guerre : découvre un sort de la classe {CLASS_NAMES[crest]}. "
                                "(La classe change à chaque tour !)",
                ))
        player.ward = 0
        player.hero_attacks = 0
        player.bonus_attack = sum(amount for amount, _ in player.scheduled_hero_attack)
        player.scheduled_hero_attack[:] = [(amount, turns - 1) for amount, turns in player.scheduled_hero_attack
                                          if turns > 1]
        player.hero_lifesteal = False
        awaken = []
        starting_units = sorted(
            (unit for unit in player.board if not unit.dormant_remaining), key=lambda unit: unit.order,
        )
        for unit in player.board:
            unit.attacks = 0
            if unit.adapt_stealth:
                unit.stealth = unit.adapt_stealth = False
                unit.granted_keywords -= {"STEALTH"}
            unit.immune_for_turn = False
            unit.abilities_this_turn = 0
            unit.summoned = False
            if not unit.dormant_remaining:
                unit.ready = True
                deathrattle = self.cards[unit.card_id].deathrattle
                if not unit.silenced and deathrattle and deathrattle.kind == "hatch_twilight_egg":
                    unit.egg_growth += 1
                continue
            if unit.dormant_remaining < 0:
                continue
            unit.dormant_remaining -= 1
            if not unit.dormant_remaining:
                unit.summoned = True
                unit.ready = bool({"CHARGE", "RUSH"} & self._keywords(unit))
                awaken.append(unit)
        self.history.append(f"Tour {self.turn} · {player.name}")
        for unit in tuple(self.players[1 - self.active].board):
            if not unit.silenced and self.cards[unit.card_id].attacks_at_enemy_turn_start:
                self._force_attacks_against_random_enemies(1 - self.active, unit, 1, include_hero=True)
            if any(side.resolve <= 0 for side in self.players):
                return
        if player.void_cards:
            count = min(player.void_cards_per_turn, len(player.void_cards))
            for _ in range(count):
                key = player.void_cards.pop(self.rng.randrange(len(player.void_cards)))
                if len(player.hand) < self.hand_limit:
                    player.hand.append(key)
                else:
                    self.history.append(f"{player.name} brûle {self.cards[key].name} (main pleine).")
            self.history.append(f"Le Vide rend {count} carte(s) à {player.name}.")
        for due in player.armor_golem_due:
            if due == self.turn:
                self._convert_armor_to_golem(player)
        player.armor_golem_due[:] = [due for due in player.armor_golem_due if due > self.turn]
        for unit in sorted(awaken, key=lambda awakened: awakened.order):
            card = self.cards[unit.card_id]
            self.history.append(f"{card.name} se réveille.")
            if card.awaken:
                self._resolve_effect(self.active, card.awaken)
        self._resolve_deaths()
        for unit in starting_units:
            if any(side.resolve <= 0 for side in self.players):
                return
            if any(ally is unit for ally in player.board):
                self._run_board_triggers(player, unit, "start_turn")
                self._resolve_deaths()
        scheduled = player.next_turn_effects
        player.next_turn_effects = [
            replace(entry, starts_remaining=entry.starts_remaining - 1)
            for entry in scheduled if entry.starts_remaining > 1
        ]
        for entry in scheduled:
            if entry.starts_remaining > 1:
                continue
            if any(side.resolve == 0 for side in self.players):
                break
            self.history.append(f"{self.cards[entry.source_card].name} se déclenche.")
            self._resolve_effect(self.active, entry.effect, spell_damage=self._spell_damage(player),
                                 source_card=entry.source_card)
            self._resolve_deaths()
        if all(side.resolve > 0 for side in self.players):
            if player.start_draw_discover_discount and player.deck:
                self._offer_deck_discovery(self.active, discount=player.start_draw_discover_discount)
            else:
                self._draw(player)
                self._resolve_deaths()
        if all(side.resolve > 0 for side in self.players):
            rituals = player.cthun_rituals
            ready = sum(turns == 1 for turns in rituals)
            player.cthun_rituals = [turns - 1 for turns in rituals if turns > 1]
            if ready:
                self._offer_cthun(self.active, repeats=ready - 1)

    def _convert_armor_to_golem(self, player: DuelPlayer) -> None:
        armor = player.armor
        player.armor = 0
        if armor and len(player.board) + len(player.locations) < self.board_limit:
            key = "duel_setesh_golem"
            self.cards.setdefault(key, DuelCard("Golem", 0, "Provocation", 0, 0, guard=True))
            self._summon(player, self._variant(key, attack=armor, health=armor))

    def _draw(self, player: DuelPlayer, *, link_to: Unit | None = None, minion_stats: int | None = None,
              discount: int = 0, temporary: bool = False) -> int | None:
        if self.hearthstone and player.resolve == 0:
            return None
        if not player.deck:
            if self.hearthstone:
                player.fatigue += 1
                self._damage_hero(player, player.fatigue)
                self.history.append(f"{player.name} subit {player.fatigue} dégâts de fatigue.")
            else:
                player.resolve = max(0, player.resolve - 2)
                self.history.append(f"{player.name} perd 2 points d’endurance (pioche vide).")
        else:
            drawn = player.deck.pop()
            if (discount or temporary) and len(player.hand) < self.hand_limit:
                drawn = self._variant(drawn, cost=max(0, self.cards[drawn].cost - discount),
                                      temporary=temporary or self.cards[drawn].temporary)
            if minion_stats is not None and not self.cards[drawn].effect and len(player.hand) < self.hand_limit:
                printed = self.cards[drawn]
                drawn = self._variant(drawn, attack=minion_stats, health=minion_stats,
                                      printed_stats=printed.printed_stats or (printed.attack, printed.health))
            if link_to is not None and len(player.hand) < self.hand_limit:
                drawn = self._variant(drawn)
                link_to.linked_hand_card = drawn
            return self._receive_drawn(player, drawn)
        return None

    def _receive_drawn(self, player: DuelPlayer, drawn: str) -> int | None:
        if player.upgraded_coin and self._is_aya_coin(drawn):
            drawn = player.upgraded_coin
        reduction = sum(
            self.cards[unit.card_id].drawn_card_cost_reduction
            for unit in player.board if unit.health > 0 and not unit.silenced and not unit.dormant_remaining
        )
        if reduction:
            drawn = self._variant(drawn, cost=max(0, self.cards[drawn].cost - reduction))
        self._emit_draw_event(player, drawn)
        if len(player.hand) >= self.hand_limit:
            if player.overdraw_recovery_discount is not None:
                player.overdrawn_cards.append(drawn)
                self.history.append(f"{self.cards[drawn].name} est mise de côté pour {player.name} (main pleine).")
                return None
            self.history.append(f"{player.name} brûle {self.cards[drawn].name} (main pleine).")
            self._trigger_off_board_deathrattle(drawn)
        elif self.cards[drawn].summoned_for_opponent_when_drawn:
            recipient = self.players[1 if self.players[0] is player else 0]
            if len(recipient.board) + len(recipient.locations) < self.board_limit:
                self._summon(recipient, drawn)
            return self._draw(player)
        elif self.cards[drawn].cast_when_drawn:
            actor = 0 if self.players[0] is player else 1
            self._cast_automatically(actor, drawn)
            if all(side.resolve > 0 for side in self.players):
                return self._draw(player)
        else:
            player.hand.append(drawn)
            events = getattr(self, "_visual_events", None)
            if events is not None:
                events.append({"kind": "draw", "actor": self.players.index(player), "card": drawn})
            return len(player.hand) - 1
        return None

    def _emit_draw_event(self, player: DuelPlayer, drawn: str) -> None:
        for unit in tuple(player.board):
            if unit.health <= 0 or unit.silenced or unit.dormant_remaining:
                continue
            for event, effect in self.cards[unit.card_id].board_triggers:
                if event == "draw_card":
                    if effect.kind == "summon_draw_demon":
                        token = "duel_drawn_demon"
                        self.cards.setdefault(token, DuelCard(
                            "Démon invoqué", 1, "Ruée", 1, 1, keywords=frozenset({"RUSH"}),
                            minion_types=frozenset({"DEMON"}),
                        ))
                        if len(player.board) + len(player.locations) < self.board_limit:
                            self._summon(player, token)
                    else:
                        self._run_board_triggers(player, unit, "draw_card")
        opponent = self.players[0 if self.players[0] is not player else 1]
        for watcher in tuple(opponent.board):
            if (watcher.health <= 0 or watcher.silenced or watcher.dormant_remaining
                    or (copy_cost := self.cards[watcher.card_id].opponent_draw_copy_cost) is None
                    or len(opponent.hand) >= self.hand_limit):
                continue
            opponent.hand.append(self._variant(drawn, cost=copy_cost))
            events = getattr(self, "_visual_events", None)
            if events is not None:
                events.append({"kind": "draw", "actor": self.players.index(opponent),
                               "card": opponent.hand[-1]})

    def _return_overdrawn_cards(self) -> None:
        for player in self.players:
            free_slots = self.hand_limit - len(player.hand)
            if not player.overdrawn_cards or free_slots <= 0:
                continue
            for key in player.overdrawn_cards[:free_slots]:
                cost = max(0, self.cards[key].cost - player.overdraw_recovery_discount)
                player.hand.append(self._variant(key, cost=cost))
                self.history.append(f"{self.cards[key].name} revient dans la main de {player.name}.")
            del player.overdrawn_cards[:free_slots]

    @staticmethod
    def _record_spell_cast_while_held(player: DuelPlayer, held_cards: Iterable[str], school: str | None) -> None:
        for key in set(held_cards):
            player.spells_cast_while_held[key] = player.spells_cast_while_held.get(key, 0) + 1
            if school:
                signature = (key, school)
                player.school_spells_cast_while_held[signature] = (
                    player.school_spells_cast_while_held.get(signature, 0) + 1
                )

    def _cast_automatically(
        self, actor: int, key: str, preferred_target: object = None, *, prefer_enemy: bool = False,
    ) -> None:
        player = self.players[actor]
        card = self.cards[key]
        if card.is_spell:
            held_cards = list(player.hand)
            if key in held_cards:
                held_cards.remove(key)
            self._record_spell_cast_while_held(player, held_cards, card.spell_school)
        oathbinder_count = len(player.oathbinder_auras)
        self.history.append(f"{player.name} lance automatiquement {card.name}.")
        if card.effect == "coin":
            player.energy = min(self.mana_cap, player.energy + 1)
        elif card.effect == "secret":
            if len(player.secrets) < 5 and all(self.cards[secret].spell.kind != card.spell.kind
                                                for secret in player.secrets):
                player.secrets.append(key)
        else:
            spell = self._hand_spell(card, combo=False)
            if card.options:
                spell = self.rng.choice(card.options)
            elif card.upgraded_spell and player.max_mana >= card.manathirst:
                spell = card.upgraded_spell
            if spell is None or spell.corpse_cost > player.corpses:
                return
            target = None
            if spell.targets:
                rival = self.players[1 - actor]
                candidates = [HERO_TARGET, OWN_HERO_TARGET, *range(len(rival.board)),
                              *(f"own:{index}" for index in range(len(player.board)))]
                legal = []
                for candidate in candidates:
                    try:
                        self._validate_spell_target(actor, spell.kind, spell.targets, candidate, respect_elusive=True)
                    except ValueError:
                        continue
                    legal.append(candidate)
                if not legal:
                    return
                if prefer_enemy:
                    opponents = [candidate for candidate in legal if isinstance(candidate, int) or candidate == HERO_TARGET]
                    legal = opponents or legal
                target = preferred_target if preferred_target in legal else self.rng.choice(legal)
            if spell.kind == "march_to_war":
                spell = replace(spell, amount=player.energy)
            player.corpses -= spell.corpse_cost
            self._resolve_effect(actor, spell, target, spell_damage=self._spell_damage(player), source_card=key)
            while self.choice is not None and self.choice.actor == actor:
                count = len(self.choice.offered_cards or self.choice.deck_slots) - int(self.choice.refreshable_spells)
                self._choose(actor, 0 if self.choice.cthun_options else self.rng.randrange(count))
        player.overload_next += card.overload
        player.overload_total += card.overload
        self._after_spell_cast(player, card, card.cost, oathbinder_count, key=key)
        if actor == self.active and card.is_spell and self.players[1 - actor].secrets:
            player.secret_play_events.append(key)

    def _trade(self, actor: int, index: object) -> None:
        player = self.players[actor]
        slot = self._index(index, len(player.hand), "Carte absente de la main.")
        card_id = player.hand[slot]
        card = self.cards[card_id]
        if not card.tradeable or player.energy < 1 or not player.deck:
            raise ValueError("Échanger demande une carte Échangeable, 1 mana et une pioche non vide.")
        player.hand.pop(slot)
        player.energy -= 1
        self._record_mana_spent(player, 1)
        if player.energy == 0:
            self._grow_for(player, "last_mana")
        self._draw(player)
        traded = card.art_id if card.temporary else card_id
        player.deck.insert(self.rng.randrange(len(player.deck) + 1), traded)
        self.history.append(f"{player.name} échange {card.name}.")

    def _prepare(self, actor: int, index: object) -> None:
        player = self.players[actor]
        slot = self._index(index, len(player.hand), "Carte absente de la main.")
        key = player.hand[slot]
        card = self.cards[key]
        cost = self._mana_cost(actor, card, slot=slot)
        if not card.preparable or card.prepared_turn is not None or not player.energy or cost < 2:
            raise ValueError("Cette carte ne peut pas être préparée.")
        spent = min(player.energy, cost - 1)
        player.hand[slot] = self._variant(key, prepared_turn=self.turn, prepare_discount=spent + 1)
        player.energy -= spent
        self._record_mana_spent(player, spent)
        if not player.energy:
            self._grow_for(player, "last_mana")
        self.history.append(f"{player.name} prépare {card.name}.")

    def _break_weapon(self, actor: int) -> None:
        player = self.players[actor]
        previous = player.weapon_card
        player.weapon_card = None
        player.weapon_attack = player.durability = 0
        if previous:
            effect = self.cards[previous].deathrattle
            if effect:
                self._resolve_effect(actor, effect)

    def _equip_weapon(self, actor: int, key: str) -> None:
        self._break_weapon(actor)
        player, weapon = self.players[actor], self.cards[key]
        player.weapon_card = key
        player.weapon_attack, player.durability = weapon.attack, weapon.health

    def _play_hero_card(self, actor: int, key: str) -> None:
        player, card = self.players[actor], self.cards[key]
        player.passive_powers = ()
        player.demonic_blast_uses = 0
        player.collapsing_star_damage = 0
        player.permanent_power = ""
        if card.battlecry and card.battlecry.kind == "deathwing_cataclysms":
            player.hero_card = key
            self._gain_armor(player, 12)
            self._resolve_effect(actor, card.battlecry)
        else:
            player.crest = key
            player.hero_card = ""
            self._break_weapon(actor)
            player.weapon_attack, player.durability = card.attack, card.health
            self._gain_armor(player, 5)
        player.power_used = False

    def _summon(self, player: DuelPlayer, card_id: str, position: int | None = None, *, rebirth: bool = False,
                dormant_turns: int | None = None) -> Unit:
        if player.crystal_core_stats and dormant_turns != -1:
            card_id = self._crystal_core_card(player, card_id)
        card = self.cards[card_id]
        keywords = card.keywords
        attack, health = card.printed_stats if rebirth and card.printed_stats else (card.attack, card.health)
        self.summon_order += 1
        unit = Unit(
            card_id, attack, 1 if rebirth else health, ready=bool({"CHARGE", "RUSH"} & keywords),
            max_health=health if rebirth and card.printed_stats else None,
            summoned=True, shield="DIVINE_SHIELD" in keywords, stealth="STEALTH" in keywords,
            order=self.summon_order, reborn="REBORN" in keywords and not rebirth,
            dormant_remaining=card.dormant_turns if dormant_turns is None else dormant_turns,
        )
        position = len(player.board) if position is None else position
        player.board.insert(position, unit)
        if self._power_key(player) == "JAIL_EVENT_101hp" and card.minion_types & {"DEMON", "ALL"}:
            player.power_used = False
        if card.deathrattle:
            player.deathrattles_summoned += 1
        player.bonus_attack += card.hero_attack_on_summon
        if not unit.dormant_remaining:
            if card.minion_types & {"MURLOC", "ALL"}:
                self._grow_for(player, "summon_murloc", exclude=unit)
            self._grow_for(player, "summoned_minion", recipient=unit)
            if card.summon_effect:
                self._resolve_effect(0 if player is self.players[0] else 1, card.summon_effect)
        for key, on_left in card.colossal_parts:
            if len(player.board) + len(player.locations) >= self.board_limit:
                break
            self._summon(player, self._herald_token(player, key), position if on_left else position + 1)
            position += on_left
        self._wake_minions_on_full_board(player)
        return unit

    def _place_location(self, player: DuelPlayer, key: str) -> None:
        player.locations.append(Location(key, self.cards[key].health, self.turn,
                                         self.cards[key].deathrattle))
        self._wake_minions_on_full_board(player)

    def _wake_minions_on_full_board(self, player: DuelPlayer) -> None:
        if len(player.board) + len(player.locations) < self.board_limit:
            return
        for unit in player.board:
            card = self.cards[unit.card_id]
            if unit.health > 0 and unit.dormant_remaining < 0 and card.awakens_on_full_board:
                unit.dormant_remaining = 0
                unit.summoned = True
                unit.ready = bool({"CHARGE", "RUSH"} & self._keywords(unit))
                self.history.append(f"{card.name} se réveille.")

    def _summon_jade(self, player: DuelPlayer, *, taunt: bool = False) -> None:
        if len(player.board) + len(player.locations) >= self.board_limit:
            return
        player.jade_golems_summoned = min(30, player.jade_golems_summoned + 1)
        size = player.jade_golems_summoned
        key = f"CFM_712_t{size:02d}"
        self.cards.setdefault(key, DuelCard("Golem de jade", min(10, size), "Serviteur", size, size))
        unit = self._summon(player, key)
        unit.granted_taunt = taunt

    def _summon_mana_budget(self, player: DuelPlayer, budget: int) -> None:
        pool = self.summon_pools.get(("minion_budget", budget), ())
        slots = self.board_limit - len(player.board) - len(player.locations)
        if not pool or slots <= 0:
            return
        by_cost: dict[int, list[str]] = {}
        for key in pool:
            by_cost.setdefault(self.cards[key].cost, []).append(key)
        # A roll must leave a remainder that fits in the remaining board slots.
        reachable = [{0}]
        for _ in range(slots):
            previous = reachable[-1]
            reachable.append(previous | {total + cost for total in previous for cost in by_cost
                                         if total + cost <= budget})
        remaining = max(reachable[slots])
        while remaining:
            choices = [cost for cost in by_cost if remaining - cost in reachable[slots - 1]]
            cost = self.rng.choice(choices)
            self._summon(player, self.rng.choice(by_cost[cost]))
            remaining -= cost
            slots -= 1

    def _take_control(self, player: DuelPlayer, enemy: DuelPlayer, unit: Unit) -> None:
        if len(player.board) + len(player.locations) >= self.board_limit:
            unit.health = 0
            return
        index = next(slot for slot, rival in enumerate(enemy.board) if rival is unit)
        player.board.append(enemy.board.pop(index))
        if player.crystal_core_stats and not self.cards[unit.card_id].crystal_core_base:
            unit.card_id = self._crystal_core_card(player, unit.card_id)
            unit.attack = unit.health = unit.max_health = player.crystal_core_stats
        unit.return_control_to = None
        unit.summoned = True
        unit.ready = bool(self._keywords(unit) & {"CHARGE", "RUSH"})
        self._wake_minions_on_full_board(player)

    def _return_borrowed_minions(self, actor: int) -> None:
        owner, controller = self.players[actor], self.players[1 - actor]
        for unit in tuple(controller.board):
            if unit.return_control_to == actor and unit.health > 0:
                unit.return_control_to = None
                self._take_control(owner, controller, unit)
        for unit in owner.board:
            if unit.return_control_to == actor:
                unit.return_control_to = None

    def _grow_for(self, player: DuelPlayer, event: str, *, exclude: Unit | None = None,
                  recipient: Unit | None = None, qualifier: str = "") -> None:
        units = sorted(player.board, key=lambda unit: unit.order) if event == "cast_spell" else tuple(player.board)
        for unit in units:
            if (unit is exclude or unit is recipient or unit.silenced or unit.dormant_remaining
                    or unit.health <= 0):
                continue
            growth = self.cards[unit.card_id].board_growth
            if growth and growth[0] == event:
                self._buff(recipient if event == "summoned_minion" and recipient is not None else unit,
                           growth[1], growth[2])
                if event == "enemy_death_bonus":
                    self._grant_random_bonus(unit, on_own_turn=True)
            self._run_board_triggers(player, unit, event, recipient, qualifier=qualifier)

    def _run_board_triggers(
        self, player: DuelPlayer, unit: Unit, event: str, recipient: Unit | None = None, *, qualifier: str = "",
    ) -> None:
        if unit.health <= 0 or unit.silenced or unit.dormant_remaining:
            return
        actor = 0 if self.players[0] is player else 1
        for trigger, effect in self.cards[unit.card_id].board_triggers:
            if trigger != event and not (qualifier and trigger == f"{event}:{qualifier}"):
                continue
            if event == "end_turn" and effect.kind == "buff_distinct_minion_types":
                seen = set()
                for ally in player.board:
                    types = self.cards[ally.card_id].minion_types
                    if ally is unit or ally.health <= 0 or ally.dormant_remaining or not types:
                        continue
                    if seen.isdisjoint(types):
                        self._buff(ally, effect.amount, effect.extra)
                        seen.update(types)
                continue
            if event == "end_turn" and effect.kind == "buff_random_other_minion_attack":
                candidates = [ally for ally in player.board if ally is not unit and ally.health > 0
                              and not ally.dormant_remaining]
                if candidates:
                    self._buff(self.rng.choice(candidates), effect.amount, 0)
                continue
            if not effect.targets:
                self._resolve_effect(actor, effect, source_unit=unit)
            elif recipient is not None and recipient.health > 0 and not recipient.dormant_remaining:
                self._spell(actor, effect.kind, effect.amount, effect.targets, None,
                            selected=recipient, extra=effect.extra, respect_elusive=False)

    def _grant_random_bonus(self, unit: Unit, *, on_own_turn: bool) -> None:
        if unit.health <= 0 or unit.silenced or unit.dormant_remaining:
            return
        existing = self._keywords(unit)
        options = [keyword for keyword in BONUS_KEYWORDS if keyword not in existing]
        if not on_own_turn or not unit.summoned or unit.ready or unit.attacks or "CHARGE" in existing:
            if "RUSH" in options:
                options.remove("RUSH")
        if not options:
            return
        self._grant_bonus(unit, self.rng.choice(options))

    def _grant_bonus(self, unit: Unit, keyword: str) -> None:
        unit.granted_keywords |= {keyword}
        if keyword == "TAUNT":
            unit.granted_taunt = True
        elif keyword == "DIVINE_SHIELD":
            unit.shield = True
        elif keyword == "REBORN":
            unit.reborn = True
        elif keyword == "RUSH" and unit.summoned and not unit.attacks:
            unit.ready = not unit.frozen_until

    def _herald_token(self, player: DuelPlayer, key: str, *, rush: bool = False) -> str:
        level = min(2, player.heralds // 2)
        factor = 2 ** level
        variant = f"{key}:{level}:{int(rush)}"
        if key in {"CATA_151t", "CATA_151t1", "CATA_525t"}:
            self.cards.setdefault(variant, DuelCard(
                "Soldat d’Azshara" if key == "CATA_525t" else "Tentacule d’Azshara",
                1, "À son invocation, donne de l’ATQ à votre héros pour ce tour.",
                factor, factor, art_id=key, hero_attack_on_summon=factor,
            ))
        elif key in {"CATA_565t", "CATA_153t", "CATA_153t1"}:
            self.cards.setdefault(variant, DuelCard(
                "Soldat d’Al’Akir" if key == "CATA_565t" else "Main chargée d’Al’Akir",
                1, f"Les serviteurs adjacents ont +{factor} ATQ.",
                factor, 2 * factor, art_id=key, adjacent_attack_bonus=factor,
                minion_types=frozenset({"ELEMENTAL"}), collection_classes=frozenset({"SHAMAN"}),
            ))
        elif key == "CATA_725t":
            growth = 2 * factor
            self.cards.setdefault(variant, DuelCard(
                "Soldat de Cho’gall", 1,
                f"À la fin de votre tour, détruit le serviteur à sa droite et gagne +{growth}/+{growth}.",
                factor, factor, art_id=key, end_turn_destroy_right_growth=growth,
                collection_classes=frozenset({"WARLOCK"}),
            ))
        elif key == "CATA_780t":
            cost = 2 * factor
            self.cards.setdefault(variant, DuelCard(
                "Soldat d’Onyxia", 1,
                f"À son invocation, obtient un serviteur aléatoire à {cost} mana. Il coûte des PV ce tour.",
                factor, factor, art_id=key, summon_effect=Spell("generate_minion_for_health", cost),
                minion_types=frozenset({"DRAGON", "UNDEAD"}), collection_classes=frozenset({"DEATHKNIGHT"}),
            ))
        elif key in {"CATA_158t", "CATA_154t", "CATA_154t1"}:
            self.cards.setdefault(variant, DuelCard(
                "Soldat de Sinestra" if key == "CATA_158t" else "Aile de Sinestra", 1,
                f"À son invocation, obtient un sort aléatoire d’une autre classe. Il coûte {factor} mana de moins.",
                factor, factor, art_id=key, summon_effect=Spell("generate_other_class_spell", factor),
                minion_types=frozenset({"DRAGON"}), collection_classes=frozenset({"ROGUE"}),
            ))
        else:
            self.cards.setdefault(variant, DuelCard(
                "Soldat de Ragnaros" if key == "CATA_580t" else "Main de Ragnaros",
                1, "Râle d’agonie. Inflige des dégâts à un adversaire aléatoire.",
                2 * factor, factor, art_id=key, keywords=frozenset({"RUSH"}) if rush else frozenset(),
                deathrattle=Spell("random_enemy_damage", 2 * factor),
            ))
        return variant

    def _herald(self, player: DuelPlayer, kind: str, amount: int, *, source: Unit | None = None,
                former_position: tuple[tuple[Unit, ...], int] | None = None) -> None:
        soldier_kind = HERALD_BY_CLASS.get(player.crest, kind)
        if soldier_kind == "herald_colossal":
            rival = self.players[1] if player is self.players[0] else self.players[0]
            soldier_kind = HERALD_BY_CLASS.get(rival.crest)
        if soldier_kind and len(player.board) + len(player.locations) < self.board_limit:
            position = next((slot + 1 for slot, ally in enumerate(player.board) if ally is source), None)
            if position is None and former_position is not None:
                previous_board, slot = former_position
                right_neighbors = {id(unit) for unit in previous_board[slot + 1:]}
                position = next((index for index, unit in enumerate(player.board)
                                 if id(unit) in right_neighbors), None)
            token = self._herald_token(player, HERALD_SOLDIERS[soldier_kind],
                                       rush=kind == "herald_ragnaros" and bool(amount))
            self._summon(player, token, position)
        player.heralds += 1
        if kind == "herald_azshara" and amount:
            player.hero_lifesteal = True
        if kind == "herald_colossal" and amount:
            player.deathwing_discount += amount * player.heralds

    def _resolve_deaths(self) -> list[list[int]]:
        first_wave = []
        while True:
            while self.pending_damage_effects:
                actor, target, effect = self.pending_damage_effects.pop(0)
                if effect is not None:
                    if effect.kind == "on_damage_gain_attack":
                        if target is not None and target.health > 0:
                            self._buff(target, effect.amount, 0)
                        self._gain_armor(self.players[actor], effect.extra)
                    elif effect.kind == "reflect_damage_to_hero":
                        self._damage_hero(self.players[actor], effect.amount)
                    else:
                        self._resolve_effect(actor, effect)
                    continue
                if target is None:
                    candidates = [rival for rival in self.players[1 - actor].board
                                  if rival.health > 0 and not rival.dormant_remaining]
                    target = self.rng.choice(candidates) if candidates else None
                if target is not None:
                    target.health = 0
            boards = [tuple(player.board) for player in self.players]
            dead = [(unit.order, seat, slot, unit) for seat, board in enumerate(boards)
                    for slot, unit in enumerate(board) if unit.health <= 0]
            if not dead:
                for player in self.players:
                    if player.resolve == 0 and player.resurrection_corpse_limit:
                        spent = min(player.corpses, player.resurrection_corpse_limit)
                        player.resurrection_corpse_limit = 0
                        player.corpses -= spent
                        if spent:
                            player.resolve = min(spent, player.max_health)
                            self.history.append(f"{player.name} ressuscite avec {player.resolve} PV.")
                return first_wave
            if not first_wave:
                first_wave = [[seat, slot] for _, seat, slot, _ in dead]
            if not self.hearthstone:
                for player in self.players:
                    player.board[:] = [unit for unit in player.board if unit.health > 0]
                return first_wave
            reborn_slots: list[set[int]] = [set(), set()]
            self.ysondre_deaths += sum(
                (self.cards[unit.card_id].art_id or unit.card_id).removeprefix("CORE_") == "EDR_465"
                for _, _, _, unit in dead
            )
            survivors = [{slot for slot, unit in enumerate(board) if unit.health > 0} for board in boards]
            for seat, player in enumerate(self.players):
                player.board[:] = [unit for unit in boards[seat] if unit.health > 0]
                player.friendly_deaths += len(boards[seat]) - len(player.board)
                player.friendly_deaths_this_turn += len(boards[seat]) - len(player.board)
                player.corpses += sum(self.cards[unit.card_id].leaves_corpse
                                      for unit in boards[seat] if unit.health <= 0)
            for _, seat, slot, unit in sorted(dead, key=lambda event: event[0]):
                player = self.players[seat]
                self._grow_for(player, "friendly_death")
                base_key = self.cards[unit.card_id].art_id
                player.fallen_minion_keys.append(base_key if base_key in self.cards else unit.card_id)
                if seat != self.active and len(player.hand) < self.hand_limit:
                    secret = self._find_secret(player, "secret_duplicate")
                    if secret:
                        self._reveal_secret(player, secret)
                        key = self.cards[unit.card_id].art_id
                        key = key if key in self.cards else unit.card_id
                        player.hand.extend([key] * min(2, self.hand_limit - len(player.hand)))
                if self.cards[unit.card_id].minion_types & {"DEMON", "ALL"}:
                    player.fallen_demons.append(unit.card_id)
                    for hand_slot, key in enumerate(player.hand):
                        spell = self.cards[key].spell
                        if spell and spell.kind == "resurrect_demons" and spell.extra:
                            remaining = spell.extra - 1
                            upgraded = replace(spell, amount=1 if remaining else 3, extra=remaining)
                            description = self.cards[key].description.split("\nImprégnation", 1)[0]
                            if remaining:
                                description += f"\nImprégnation restante · {remaining}"
                            else:
                                description = "Imprégnée · Invoque trois Démons alliés morts pendant cette partie."
                            self._replace_hand_card(player, hand_slot,
                                                    self._variant(key, spell=upgraded, description=description))
                if self._has_deathrattle(unit):
                    player.fallen_deathrattles.append(replace(
                        unit, used_abilities=unit.used_abilities.copy(),
                        devoured_minions=unit.devoured_minions.copy(),
                    ))
                self._trigger_deathrattle(seat, unit, former_position=(boards[seat], slot))
                if seat != self.active:
                    self._grow_for(self.players[self.active], "enemy_death_bonus")
                if unit.reborn and len(player.board) + len(player.locations) < self.board_limit:
                    position = sum(index < slot for index in survivors[seat] | reborn_slots[seat])
                    returned = self._summon(player, unit.card_id, position, rebirth=True)
                    player.reborn_history.append(unit.card_id)
                    if self.cards[unit.card_id].dark_gift_full_reborn:
                        returned.attack = unit.attack
                        returned.health = returned.max_health = self._max_health(unit)
                        returned.granted_taunt = unit.granted_taunt
                        returned.linked_hand_card = unit.linked_hand_card
                        returned.devoured_minions = unit.devoured_minions.copy()
                    reborn_slots[seat].add(slot)
                for owner in self.players:
                    for orders, count in owner.performer_groups[:]:
                        orders.discard(unit.order)
                        if not orders:
                            owner.performer_groups.remove((orders, count))
                            free = self.board_limit - len(owner.board) - len(owner.locations)
                            for _ in range(min(count, free)):
                                self._summon(owner, "duel_illidari")

    def _has_deathrattle(self, unit: Unit) -> bool:
        return not unit.silenced and bool(self.cards[unit.card_id].deathrattle or unit.granted_deathrattles)

    def _trigger_off_board_deathrattle(self, key: str) -> None:
        effect = self.cards[key].deathrattle
        if effect and effect.kind == "impfernal_burst":
            self._impfernal_burst(effect.amount)

    def _discard_random_cards(self, players: Iterable[DuelPlayer], count: int) -> None:
        discarded = []
        for player in players:
            slots = self.rng.sample(range(len(player.hand)), min(count, len(player.hand)))
            for slot in sorted(slots, reverse=True):
                key = player.hand.pop(slot)
                player.discarded.append(key)
                discarded.append(key)
                self.history.append(f"{player.name} se défausse de {self.cards[key].name}.")
                self._emit_discard_event(player)
        for key in discarded:
            self._trigger_off_board_deathrattle(key)

    def _discard_linked_draws(self, player: DuelPlayer, played: str) -> None:
        for pair in tuple(player.linked_draw_pairs):
            if played not in pair:
                continue
            player.linked_draw_pairs.remove(pair)
            other = pair[1] if played == pair[0] else pair[0]
            if other in player.hand:
                player.hand.remove(other)
                player.discarded.append(other)
                self.history.append(f"{player.name} se défausse de {self.cards[other].name}.")
                self._emit_discard_event(player)
                self._trigger_off_board_deathrattle(other)

    def _emit_discard_event(self, player: DuelPlayer) -> None:
        for unit in tuple(player.board):
            self._run_board_triggers(player, unit, "discard_card")

    def _impfernal_burst(self, amount: int, source: Unit | None = None) -> None:
        for player in self.players:
            self._damage_hero(player, amount)
            for unit in player.board:
                if unit is not source and unit.health > 0:
                    self._damage_unit(unit, amount)

    def _trigger_deathrattle(
        self, actor: int, unit: Unit, *, former_position: tuple[tuple[Unit, ...], int] | None = None,
    ) -> None:
        card = self.cards[unit.card_id]
        player = self.players[actor]
        if card.deathrattle and not unit.silenced:
            if card.deathrattle.kind == "impfernal_burst":
                self._impfernal_burst(card.deathrattle.amount, unit)
            elif card.deathrattle.kind == "omen_damage":
                self._resolve_effect(actor, Spell("enemy_team", card.deathrattle.amount + unit.omen_damage_bonus))
            elif card.deathrattle.kind == "ursoc_resurrect":
                self._resolve_effect(actor, Spell("summon_list", 0, summon_cards=unit.ursoc_kills))
            elif card.deathrattle.kind == "augur_discard":
                for key in unit.augur_marked_cards:
                    for side in self.players:
                        if key in side.hand:
                            side.hand.remove(key)
                            side.discarded.append(key)
                            self.history.append(f"{side.name} se défausse de {self.cards[key].name}.")
                            self._trigger_off_board_deathrattle(key)
                            break
            elif card.deathrattle.kind == "hatch_twilight_egg":
                if len(player.board) + len(player.locations) < self.board_limit:
                    token = card.deathrattle.token
                    if unit.egg_growth:
                        whelp = self.cards[token]
                        token = self._variant(token, attack=whelp.attack + unit.egg_growth,
                                              health=whelp.health + unit.egg_growth)
                    self._summon(player, token)
            elif card.deathrattle.kind in HERALD_SOLDIERS or card.deathrattle.kind == "herald_colossal":
                self._herald(player, card.deathrattle.kind, card.deathrattle.amount,
                             source=unit, former_position=former_position)
            elif card.deathrattle.kind == "buff_adjacent_two":
                if former_position is None:
                    slot = next((index for index, ally in enumerate(player.board) if ally is unit), None)
                    if slot is not None:
                        former_position = (tuple(player.board), slot)
                if former_position is not None:
                    original_board, slot = former_position
                    alive = {id(ally) for ally in player.board if ally.health > 0}
                    left = next((ally for ally in reversed(original_board[:slot]) if id(ally) in alive), None)
                    right = next((ally for ally in original_board[slot + 1:] if id(ally) in alive), None)
                    for ally in (left, right):
                        if ally is not None and not ally.dormant_remaining:
                            self._buff(ally, card.deathrattle.amount, 2)
            elif card.deathrattle.kind == "discard_linked_card":
                hand = player.hand
                if unit.linked_hand_card in hand:
                    hand.remove(unit.linked_hand_card)
                    player.discarded.append(unit.linked_hand_card)
                    self.history.append(f"{player.name} se défausse de "
                                        f"{self.cards[unit.linked_hand_card].name}.")
                    self._trigger_off_board_deathrattle(unit.linked_hand_card)
            elif card.deathrattle.kind == "shuffle_self_to_bottom":
                original = card.art_id or unit.card_id
                copy = self._variant(original, cost=1, added_to_deck=True)
                player.deck.insert(0, copy)
            elif card.deathrattle.kind == "return_devoured_minions":
                for key in unit.devoured_minions:
                    if len(player.hand) >= self.hand_limit:
                        break
                    player.hand.append(key)
            elif card.deathrattle.kind == "summon_linked_nerubian":
                original = card.art_id or unit.card_id
                key = f"duel_nerubian:{original}"
                self.cards.setdefault(key, DuelCard(
                    "Nérubien", 4, "Râle d’agonie. Invoque Anub’arak.", 4, 4,
                    deathrattle=Spell("summon", 1, token=original),
                ))
                self._resolve_effect(actor, Spell("summon", 1, token=key))
            elif card.deathrattle.kind == "random_enemy_minion_damage":
                self._hit_random_enemy_minion(actor, card.deathrattle.amount, self._keywords(unit))
            elif card.deathrattle.kind == "pass_attack_to_ally":
                allies = [ally for ally in player.board if ally is not unit and ally.health > 0
                          and not ally.dormant_remaining]
                if allies:
                    self.rng.choice(allies).attack += self._unit_attack(actor, unit)
            elif card.deathrattle.kind == "summon_taka_beasts":
                self._resolve_effect(actor, Spell("summon_list", 0, summon_cards=unit.taka_beasts))
            else:
                self._resolve_effect(actor, card.deathrattle)
        if not unit.silenced:
            for effect in unit.granted_deathrattles:
                if effect.kind == "summon_cost_matched_minion":
                    if len(player.board) + len(player.locations) >= self.board_limit:
                        continue
                    pool = [key for key in self.summon_pools.get(RANDOM_MINION_POOL, ())
                            if self.cards[key].cost == card.cost]
                    if pool:
                        position = None
                        if former_position is not None:
                            previous, slot = former_position
                            left_orders = {ally.order for ally in previous[:slot]}
                            position = max((index + 1 for index, ally in enumerate(player.board)
                                            if ally.order in left_orders), default=0)
                        self._summon(player, self.rng.choice(pool), position)
                else:
                    self._resolve_effect(actor, effect)

    def _activate_location(self, actor: int, index: object, target: object) -> dict | None:
        player = self.players[actor]
        locations = player.locations
        slot = self._index(index, len(locations), "Ce lieu est absent de ton plateau.")
        location = locations[slot]
        if self.turn < location.available_turn:
            raise ValueError("Ce lieu est en recharge.")
        card = self.cards[location.card_id]
        effect = card.spell
        final_use = location.durability == 1
        if (effect.kind == "summon_hand_size_demon_and_fight" and not final_use
                and len(player.board) + len(locations) >= self.board_limit):
            raise ValueError("Ton plateau est plein.")
        if final_use:
            locations.pop(slot)
        try:
            if effect.kind == "elise_location":
                motion = None
                for step in sorted(effect.steps, key=lambda item: item.kind == "elise_discover"):
                    result = self._resolve_effect(actor, step, target, respect_elusive=False)
                    motion = result or motion
            else:
                motion = self._resolve_effect(actor, effect, target, respect_elusive=False)
            if final_use and location.deathrattle:
                result = self._resolve_effect(actor, location.deathrattle, respect_elusive=False)
                motion = result or motion
        except ValueError:
            if final_use:
                locations.insert(slot, location)
            raise
        location.durability -= 1
        location.available_turn = self.turn + 4
        self.history.append(f"{self.players[actor].name} active {card.name}.")
        return motion

    def _available_old_god_abilities(self, unit: Unit) -> list[int]:
        if (unit.silenced or unit.dormant_remaining or unit.frozen_until or unit.abilities_this_turn >= 2
                or unit.attack_locked_turn == self.turn):
            return []
        return [slot for slot in range(len(self.cards[unit.card_id].old_god_abilities))
                if slot not in unit.used_abilities]

    def _activate_old_god(self, actor: int, index: object, option: object, target: object) -> dict | None:
        board = self.players[actor].board
        unit = board[self._index(index, len(board), "Ce serviteur est absent.")]
        if type(option) is not int or option not in self._available_old_god_abilities(unit):
            raise ValueError("Cette capacité est indisponible.")
        name, effect = self.cards[unit.card_id].old_god_abilities[option]
        if self.cards[unit.card_id].old_god_abilities == CTHUN_ABILITIES:
            motion = self._cthun_power(actor, option, target, unit, from_god=True)
        elif effect.kind == "yshaarj_might":
            slot = next(slot for slot, ally in enumerate(board) if ally is unit)
            for neighbor in board[max(0, slot - 1):slot + 2]:
                if neighbor is not unit and not neighbor.dormant_remaining:
                    self._buff(unit, self._unit_attack(actor, neighbor), neighbor.health)
            motion = None
        elif effect.kind == "yshaarj_gaze":
            enemy = self.players[1 - actor]
            for slot, attacker in enumerate(enemy.board):
                if unit.health <= 0 or any(side.resolve <= 0 for side in self.players):
                    break
                if attacker.health > 0 and not attacker.dormant_remaining and self._unit_attack(1 - actor, attacker):
                    current_target = next(slot for slot, ally in enumerate(board) if ally is unit)
                    self._strike(1 - actor, slot, current_target, forced=True)
            motion = None
        elif effect.kind in {"nzoth_mastery", "nzoth_domain"}:
            ally = self._target_unit(actor, "friendly_unit", target, respect_elusive=False)
            if ally is unit or (effect.kind == "nzoth_mastery" and not self._has_deathrattle(ally)):
                raise ValueError("Choisis un autre serviteur allié valide.")
            if effect.kind == "nzoth_mastery":
                for _ in range(effect.amount):
                    self._trigger_deathrattle(actor, ally)
            else:
                ally.granted_deathrattles += (Spell("enemy_board", effect.amount),)
            motion = None
        else:
            self._validate_spell_target(actor, effect.kind, effect.targets, target, respect_elusive=False)
            motion = self._resolve_effect(actor, effect, target, respect_elusive=False)
        unit.used_abilities.add(option)
        unit.abilities_this_turn += 1
        self.history.append(f"{self.cards[unit.card_id].name} utilise {name}.")
        return motion

    def _cthun_power(self, actor: int, option: int, target: object, source: Unit | None,
                     *, from_god: bool = False) -> dict | None:
        player = self.players[actor]
        name, effect = CTHUN_ABILITIES[option]
        factor = 4 if from_god and len(player.cthun_powers_used) == len(CTHUN_ABILITIES) else 1
        self._validate_spell_target(actor, effect.kind, effect.targets, target, respect_elusive=False)
        if effect.kind == "cthun_domain":
            allies = [unit for unit in player.board if unit is not source and unit.health > 0
                      and not unit.dormant_remaining]
            for unit in self.rng.sample(allies, min(2, len(allies))):
                self._buff(unit, effect.amount * factor, effect.amount * factor)
            motion = None
        elif effect.kind == "cthun_servants":
            token = f"duel_cthun_fanatic:{factor}"
            self.cards.setdefault(token, DuelCard(
                "Fanatique sans-visage", 2, "Provocation", 2 * factor, 2 * factor,
                guard=True, keywords=frozenset({"TAUNT"}),
            ))
            motion = self._resolve_effect(actor, Spell("summon", effect.amount, token=token))
        else:
            motion = self._resolve_effect(actor, replace(effect, amount=effect.amount * factor), target,
                                          respect_elusive=False)
        player.cthun_powers_used.add(option)
        self.history.append(f"{player.name} déclenche {name}.")
        return motion

    def _offer_cthun(self, actor: int, source: Unit | None = None, *, repeats: int = 0) -> None:
        if self.choice:
            if self.choice.cthun_options and self.choice.actor == actor:
                self.choice = replace(self.choice, repeats=self.choice.repeats + 1 + repeats)
            else:
                self.players[actor].pending_cthun_choices += repeats + 1
            return
        options = []
        cards = []
        for slot, (name, effect) in enumerate(CTHUN_ABILITIES):
            if effect.targets and not any(self._targetable(unit, False, False)
                                          for unit in self.players[1 - actor].board if unit.health > 0):
                continue
            key = f"duel_cthun_ability:{slot}"
            self.cards.setdefault(key, DuelCard(name, 0, CTHUN_DESCRIPTIONS[slot], effect="catalog_spell", spell=effect))
            options.append(slot)
            cards.append(key)
        self.choice = DiscoverChoice(actor, (), offered_cards=tuple(cards), repeats=repeats,
                                     cthun_options=tuple(options), source_unit=source)

    @staticmethod
    def _has_kindred(player: DuelPlayer, card: DuelCard) -> bool:
        prior_types = player.previous_minion_types
        same_type = card.minion_types and prior_types and (
            card.minion_types & prior_types or "ALL" in card.minion_types or "ALL" in prior_types
        )
        return bool(same_type or card.spell_school in player.previous_spell_schools)

    def _active_battlecry(self, player: DuelPlayer, card: DuelCard, hand_index: int | None = None) -> Spell | None:
        battlecry = card.battlecry
        if battlecry and battlecry.kind == "kindred_attack_damage" and not self._has_kindred(player, card):
            return None
        if battlecry is None and card.bonus:
            if card.condition == "combo" and player.cards_played > 0:
                return card.bonus
            if card.condition == "marginal" and hand_index is not None and hand_index in {0, len(player.hand) - 1}:
                return card.bonus
        return battlecry

    def _mana_cost(self, actor: int, card: DuelCard, *, slot: int | None = None) -> int:
        player, enemy = self.players[actor], self.players[1 - actor]
        discount_keys = self._next_card_discount_keys(card)
        set_cost = None
        enemy_minions = sum(not unit.dormant_remaining for unit in enemy.board)
        reduction = card.cost_per_card_in_hand * len(player.hand) + card.cost_per_enemy_minion * enemy_minions
        reduction += card.cost_per_combo_played * player.combo_cards_played
        reduction += card.cost_per_enemy_hero_hit * enemy.hero_hits_this_turn
        reduction += player.next_card_discount
        for key in discount_keys:
            discount = player.next_card_type_discounts.get(key)
            if discount is None:
                continue
            mode, amount = discount
            if mode == "set":
                set_cost = amount
            else:
                reduction += amount
        reduction += card.discount_per_hero_power * player.powers_used
        reduction += card.discount_per_overload * player.overload_total
        for counter, amount in card.cost_discounts:
            if counter == "cards_played":
                reduction += amount * player.cards_played
            elif counter == "minions_died":
                reduction += amount * (player.friendly_deaths_this_turn + enemy.friendly_deaths_this_turn)
            elif counter == "weapon_attack":
                reduction += amount * player.weapon_attack
            elif counter == "coins_in_hand":
                reduction += amount * sum(self._is_aya_coin(key) for key in player.hand)
        if card.condition == "marginal":
            reduction += player.next_outcast_discount
        if not card.effect:
            reduction -= player.minion_tax
        if (not card.effect and "JAIL_800hp1" in player.passive_powers
                and player.turns_finished >= 2 and not player.minions_played_this_turn):
            reduction += 2
        if card.is_deathwing:
            reduction += player.deathwing_discount
        if card.minion_types & {"BEAST", "ALL"}:
            reduction += player.next_beast_discount
        if card.minion_types & {"MURLOC", "ALL"}:
            reduction += player.next_murloc_discount
        reduction += card.prepare_discount
        reduction += card.cost_per_deathrattle_summoned * player.deathrattles_summoned
        if card.old_god_abilities == CTHUN_ABILITIES:
            reduction += player.cthun_discount
        if card.kindred_discount and self._has_kindred(player, card):
            reduction += card.kindred_discount
        if card.dormant_minion_discount and any(unit.dormant_remaining for side in self.players for unit in side.board):
            reduction += card.dormant_minion_discount
        if card.deck_discount and len(player.deck) >= card.deck_discount_at:
            reduction += card.deck_discount
        if card.is_spell:
            reduction += player.next_spell_discount
            reduction -= sum(amount for amount, _ in player.spell_taxes)
            reduction -= player.next_turn_spell_tax
        elif not card.effect and card.spell_damage:
            reduction += player.next_spell_damage_minion_discount
        cost = (player.energy if card.spell and card.spell.kind == "march_to_war"
                else set_cost if set_cost is not None else card.cost)
        if card.free_on_turn == self.turn:
            cost = 0
        if card.spell and card.spell.kind == "draw_for_each_school_discount":
            reduction += len(player.spell_schools_cast)
        if card.free_after_friendly_death and player.friendly_deaths_this_turn:
            cost = 0
        if card.marginal_cost is not None and slot in {0, len(player.hand) - 1}:
            cost = card.marginal_cost
        if card.cost_after_discover is not None and player.last_discover_turn == self.turn:
            cost = card.cost_after_discover
        if card.legendary_board_cost is not None:
            controlled = [unit.card_id for unit in player.board if unit.health > 0 and not unit.dormant_remaining]
            controlled.extend(location.card_id for location in player.locations)
            controlled.extend((player.weapon_card, player.hero_card or player.crest))
            if any(key in self.cards and self.cards[key].legendary for key in controlled):
                cost = card.legendary_board_cost
        return max(0, cost - reduction)

    @staticmethod
    def _next_card_discount_keys(card: DuelCard) -> tuple[str, ...]:
        keys = []
        if card.effect == "secret":
            keys.append("secret")
        if card.condition == "combo":
            keys.append("combo")
        if card.minion_types & {"ELEMENTAL", "ALL"}:
            keys.append("ELEMENTAL")
        return tuple(keys)

    def _consume_next_card_type_discounts(self, player: DuelPlayer, card: DuelCard) -> None:
        for key in self._next_card_discount_keys(card):
            player.next_card_type_discounts.pop(key, None)

    def _payment_resource(self, player: DuelPlayer, card: DuelCard, cost: int | None = None) -> str:
        if card.pays_corpses:
            return "corpses"
        if (card.pays_health or card.pays_health_on_turn == self.turn
                or (card.pays_health_if_healed and player.last_heal_turn == self.turn)
                or (player.next_murloc_health_cap and cost is not None and cost <= player.next_murloc_health_cap
                    and card.minion_types & {"MURLOC", "ALL"})):
            return "health"
        return "mana"

    @staticmethod
    def _hand_spell(card: DuelCard, *, combo: bool) -> Spell | None:
        if card.spell and card.spell.kind == "herald_sinestra_damage" and not combo:
            return Spell("herald_sinestra", 0)
        return card.spell

    def _play(
        self, actor: int, card_index: object, target: object, position: object = None, option: object = None,
        *, rewound: bool = False, rewind_echoes: int = 0,
    ) -> dict | None:
        player = self.players[actor]
        enemy = self.players[1 - actor]
        index = self._index(card_index, len(player.hand), "Carte absente de la main.")
        card_id = player.hand[index]
        if self.cards[card_id].prepared_turn == self.turn:
            raise ValueError("Cette carte préparée pourra être jouée à partir du prochain tour.")
        card = self.cards[card_id]
        if card.spell and card.spell.kind == "shifting_scroll":
            raise ValueError("Ce parchemin se transforme à la fin de ton tour.")
        if card.spell and card.spell.kind == "untransformed_shadow_of_demise":
            raise ValueError("L’Ombre du trépas doit d’abord copier un sort.")
        if player.minions_only and card.effect:
            raise ValueError("Tu ne peux jouer que des serviteurs jusqu’à la fin du tour.")
        cost = self._mana_cost(actor, card, slot=index)
        mana_before = player.energy
        oathbinder_count = len(player.oathbinder_auras)
        spell = self._hand_spell(card, combo=player.cards_played > 0)
        if rewound and spell and spell.kind == "discover_sands_spell":
            spell = replace(spell, amount=1)
        corpse_option = None
        if spell and spell.kind == "reach_equilibrium" and player.equilibrium_remaining:
            raise ValueError("En quête d’équilibre est déjà en cours.")
        if spell and spell.kind == "storm_the_gates" and player.storm_gates_remaining:
            raise ValueError("À l’assaut des portes est déjà en cours.")
        if spell and spell.kind == "enter_lost_city" and (player.lost_city_remaining or player.lost_city_reward_pending):
            raise ValueError("Entrer dans la cité perdue est déjà en cours.")
        if not card.effect and card.options:
            affordable = [branch for branch in card.options if branch.corpse_cost <= player.corpses]
            if option is not None:
                corpse_option = card.options[self._index(option, len(card.options), "Choisis une option de la carte.")]
                if corpse_option not in affordable:
                    raise ValueError(f"Cette option coûte {corpse_option.corpse_cost} cadavres.")
            elif len(affordable) > 1:
                raise ValueError("Choisis combien de cadavres dépenser.")
            elif affordable:
                corpse_option = affordable[0]
        elif card.options:
            spell = card.options[self._index(option, len(card.options), "Choisis une option de la carte.")]
        elif card.upgraded_spell and player.max_mana >= card.manathirst:
            spell = card.upgraded_spell
        bonus_active = ((card.condition == "combo" and player.cards_played > 0)
                        or (card.condition == "marginal" and index in {0, len(player.hand) - 1}))
        allies, rivals = player.board, enemy.board
        enemy_placement = not card.effect and isinstance(target, str) and target.startswith("enemy:")
        if enemy_placement and not card.playable_on_enemy_board:
            raise ValueError("Ce serviteur ne peut pas être placé sur le plateau adverse.")
        recipient = enemy if enemy_placement else player
        payment = self._payment_resource(player, card, cost)
        is_murloc = bool(card.minion_types & {"MURLOC", "ALL"})
        if payment == "health" and cost >= player.resolve:
            raise ValueError("Points de vie insuffisants.")
        if payment == "mana" and cost > player.energy:
            raise ValueError("Énergie insuffisante.")
        mana_cost = cost if payment == "mana" else 0
        health_cost = cost if payment == "health" else 0
        corpse_cost = cost if payment == "corpses" else 0
        if corpse_cost > player.corpses:
            raise ValueError("Cadavres insuffisants.")
        if spell and spell.corpse_cost > player.corpses - corpse_cost:
            raise ValueError(f"Cette option coûte {spell.corpse_cost} cadavres.")
        if spell and spell.kind in {"summon", "march_to_war"} and len(allies) + len(player.locations) >= self.board_limit:
            raise ValueError("Ton plateau est plein.")
        if card.effect in {"", "location"} and len(recipient.board) + len(recipient.locations) >= self.board_limit:
            raise ValueError("Ce plateau est plein.")
        if card.effect in {"mend", "rally"} and not allies:
            raise ValueError("Tu dois avoir une unité sur ton plateau.")
        if card.effect == "secret" and (
            len(player.secrets) >= 5 or any(self.cards[key].spell.kind == card.spell.kind for key in player.secrets)
        ):
            raise ValueError("Tu as déjà ce secret en jeu ou cinq secrets actifs.")

        battlecry_target = None
        devourer_targets = []
        if not card.effect:
            active_battlecry = self._active_battlecry(player, card, index)
            targeted = active_battlecry and active_battlecry.targets
            placement = position if targeted or position is not None else target
            if enemy_placement:
                marker = target.removeprefix("enemy:")
                placement = int(marker) if marker.isascii() and marker.isdecimal() and len(marker) == 1 else None
                if placement is None:
                    raise ValueError("Emplacement invalide sur le plateau adverse.")
            position = len(recipient.board) if placement is None else self._index(
                placement, len(recipient.board) + 1, "Emplacement invalide sur le plateau.",
            )
            if active_battlecry and active_battlecry.kind == "fetid_devourer" and targeted:
                legal = {slot for slot, rival in enumerate(rivals) if self._targetable(rival, False, False)}
                selected = target if isinstance(target, (list, tuple)) else [] if target is None else [target]
                count = min(active_battlecry.amount, len(legal))
                if (len(selected) != count or any(type(slot) is not int or slot not in legal for slot in selected)
                        or len(set(selected)) != count):
                    raise ValueError(f"Choisis {count} serviteur(s) adverse(s) différent(s).")
                devourer_targets = [rivals[slot] for slot in selected]
            elif targeted:
                # The arriving minion cannot target itself. Resolve the reference before insertion.
                if target is not None:
                    battlecry_target = self._validate_spell_target(
                        actor, active_battlecry.kind, active_battlecry.targets, target, respect_elusive=False,
                    )
                    if active_battlecry.kind == "steal_by_source_health" and battlecry_target.health > card.health:
                        raise ValueError("Ce serviteur adverse a trop de PV.")
                elif active_battlecry.targets.endswith("_character") or active_battlecry.targets == "any_hero" or any(
                    self._targetable(unit, friendly, False)
                    for friendly, board in ((True, allies), (False, rivals))
                    if not friendly or not active_battlecry.targets.startswith("enemy_")
                    if friendly or not active_battlecry.targets.startswith("friendly_")
                    for unit in board
                    if active_battlecry.kind != "steal_by_source_health" or unit.health <= card.health
                    if active_battlecry.targets not in TARGET_TRIBES
                    or self.cards[unit.card_id].minion_types & {TARGET_TRIBES[active_battlecry.targets], "ALL"}
                    if active_battlecry.targets != "friendly_deathrattle" or self._has_deathrattle(unit)
                ):
                    raise ValueError("Choisis une cible pour le Cri de guerre.")

        corrupt_slots = tuple(
            slot - int(slot > index) for slot, key in enumerate(player.hand)
            if slot != index and (held_spell := self.cards[key].spell) is not None
            and held_spell.kind == "shaladrassil" and held_spell.amount == 0
            and mana_cost > self._mana_cost(actor, self.cards[key], slot=slot)
        )
        counter_kind = "counter_spell" if card.is_spell else "counter_minion" if not card.effect else None
        counter = next((key for key in enemy.secrets if self.cards[key].spell.kind == counter_kind), None)
        if counter:
            if card.effect == "catalog_spell":
                self._validate_spell_target(actor, spell.kind, spell.targets, target, respect_elusive=True)
            player.hand.pop(index)
            player.energy -= mana_cost
            self._record_mana_spent(player, mana_cost)
            self._corrupt_shaladrassil(player, corrupt_slots)
            player.resolve -= health_cost
            player.corpses -= corpse_cost
            self._consume_next_card_type_discounts(player, card)
            player.next_card_discount = 0
            if card.condition == "marginal":
                player.next_outcast_discount = 0
            if not card.effect:
                if card.spell_damage:
                    player.next_spell_damage_minion_discount = 0
                if is_murloc:
                    player.next_murloc_discount = 0
                    player.next_murloc_shield = False
                    if cost <= player.next_murloc_health_cap:
                        player.next_murloc_health_cap = 0
                player.mana_spent_on_minions += mana_cost
                player.minions_played += 1
                player.minions_played_this_turn += 1
                if card.minion_types & {"BEAST", "ALL"}:
                    player.next_beast_discount = 0
            if card.is_spell:
                player.next_spell_discount = 0
                player.spells_played_this_turn.append(card.art_id if card.art_id in self.cards else card_id)
            player.cards_played += 1
            player.played_cards.append(card.name.casefold())
            player.combo_cards_played += card.condition == "combo"
            player.minion_types_played.update(card.minion_types)
            if card.spell_school:
                player.spell_schools_played.add(card.spell_school)
            enemy.secrets.remove(counter)
            if card.is_spell:
                self._record_spell_cast_while_held(
                    player, player.hand[:index] + player.hand[index + 1:], card.spell_school,
                )
            self.history.append(f"{self.cards[counter].name} contre {card.name}.")
            if mana_cost and not player.energy:
                self._grow_for(player, "last_mana")
            self._after_spell_cast(player, card, cost, oathbinder_count, countered=True)
            if card.is_spell and enemy.secrets:
                player.secret_play_events.append(card_id)
            return None

        motion = None
        # A spell leaves the hand before it resolves, including when it draws cards.
        player.hand.pop(index)
        if card.is_spell:
            self._record_spell_cast_while_held(player, player.hand, card.spell_school)
        player.energy -= mana_cost
        spent_mana_cards = self._record_mana_spent(player, mana_cost)
        for slot, key in self._corrupt_shaladrassil(player, corrupt_slots).items():
            spent_mana_cards.setdefault(slot, key)
        player.resolve -= health_cost
        player.corpses -= corpse_cost
        spent_last_mana = bool(mana_cost and not player.energy)
        previous_discount = player.next_spell_discount
        previous_card_discount = player.next_card_discount
        previous_outcast_discount = player.next_outcast_discount
        previous_type_discounts = player.next_card_type_discounts.copy()
        self._consume_next_card_type_discounts(player, card)
        player.next_card_discount = 0
        if card.condition == "marginal":
            player.next_outcast_discount = 0
        if card.is_spell:
            player.next_spell_discount = 0
        if spell and card.effect == "catalog_spell":
            try:
                if spell.kind == "march_to_war":
                    spell = replace(spell, amount=mana_before)
                elif spell.kind in {"damage_shuffle_class_spell", "flash_flood"} and bonus_active:
                    spell = replace(spell, extra=2)
                elif spell.kind == "overflowing_horn" and bonus_active:
                    spell = replace(spell, extra=1)
                elif spell.kind == "draw_spells_and_discover_if_final" and spent_last_mana:
                    spell = replace(spell, extra=1)
                motion = self._resolve_effect(actor, spell, target, spell_damage=self._spell_damage(player),
                                              source_card=card_id)
            except ValueError:
                for slot, key in spent_mana_cards.items():
                    self._replace_hand_card(player, slot, key)
                player.hand.insert(index, card_id)
                player.energy += mana_cost
                player.resolve += health_cost
                player.corpses += corpse_cost
                player.next_spell_discount = previous_discount
                player.next_card_discount = previous_card_discount
                player.next_outcast_discount = previous_outcast_discount
                player.next_card_type_discounts = previous_type_discounts
                raise
        player.overload_next += card.overload
        player.overload_total += card.overload
        if spell and spell.corpse_cost:
            player.corpses -= spell.corpse_cost
        player.cards_played += 1
        if player.holmes_predictions:
            name = card.name.casefold()
            reward = sum(count for predicted, count in player.holmes_predictions if predicted == name)
            if reward:
                player.holmes_predictions[:] = [(predicted, count) for predicted, count in player.holmes_predictions
                                                if predicted != name]
                enemy.hand.extend([COIN] * min(reward, self.hand_limit - len(enemy.hand)))
                self.history.append(f"{enemy.name} résout l’enquête de Holmes.")
        player.played_cards.append(card.name.casefold())
        if card.is_spell:
            player.spells_played_this_turn.append(card.art_id if card.art_id in self.cards else card_id)
        if card.effect:
            player.blood_runes_played += card.blood_runes
        player.combo_cards_played += card.condition == "combo"
        if card.condition == "combo":
            self._grow_for(player, "play_combo")
        player.minion_types_played.update(card.minion_types)
        if card.spell_school:
            player.spell_schools_played.add(card.spell_school)
        minion_combo = not card.effect and card.condition in {"combo", "marginal"}
        if spent_last_mana:
            self._grow_for(player, "last_mana")
        if card.bonus and bonus_active and not minion_combo:
            self._resolve_effect(actor, card.bonus)
        if not card.effect:
            if card.spell_damage:
                player.next_spell_damage_minion_discount = 0
            if card.minion_types & {"NAGA", "ALL"}:
                for slot, key in enumerate(player.hand):
                    held = self.cards[key]
                    if held.spell and held.spell.kind == "draw_if_held_with_naga" and not held.naga_played_while_held:
                        self._replace_hand_card(player, slot, self._variant(key, naga_played_while_held=True))
            player.minions_played += 1
            player.minions_played_this_turn += 1
            repeat_battlecry = card.dark_gift_double_battlecry or (
                "JAIL_800hp2" in player.passive_powers and player.minions_played % 5 == 0
            )
            for slot, key in enumerate(player.hand):
                held_spell = self.cards[key].spell
                if held_spell and held_spell.kind == "ebb_and_flow":
                    upgraded = self._variant(key, spell=replace(held_spell, kind="damage_and_armor"))
                    self._replace_hand_card(player, slot, upgraded)
            player.mana_spent_on_minions += mana_cost
            if card.minion_types & {"BEAST", "ALL"}:
                player.next_beast_discount = 0
            if player.storm_gates_remaining and card.minion_types & {"BEAST", "UNDEAD", "ALL"}:
                player.storm_gates_remaining -= 1
                player.storm_gates_reward_pending = not player.storm_gates_remaining
            wardens = [ally for ally in allies if not ally.silenced and not ally.dormant_remaining
                       and self.cards[ally.card_id].sleeps_played_minions]
            bonus_sources = [ally for ally in allies if self.cards[ally.card_id].bonus_to_played_minion]
            grants_rush = any(ally.health > 0 and not ally.silenced and not ally.dormant_remaining
                              and self.cards[ally.card_id].grants_rush_to_played_deathrattles for ally in allies)
            unit = self._summon(recipient, card_id, position)
            if is_murloc:
                if player.next_murloc_shield:
                    unit.shield = True
                    unit.granted_keywords |= {"DIVINE_SHIELD"}
                player.next_murloc_discount = 0
                player.next_murloc_shield = False
                if cost <= player.next_murloc_health_cap:
                    player.next_murloc_health_cap = 0
            unit.played_at = (actor, self.turn)
            if grants_rush and self._has_deathrattle(unit):
                unit.granted_keywords |= {"RUSH"}
                if recipient is player and not unit.dormant_remaining:
                    unit.ready = True
            motion = {"actor": actor, "cue": "provocation"} if card.guard else None
            if corpse_option:
                player.corpses -= corpse_option.corpse_cost
                self._buff(unit, corpse_option.amount, corpse_option.amount)
            if card.dark_gift_copy and len(recipient.board) + len(recipient.locations) < self.board_limit:
                copied = self._variant(card_id, attack=2, health=2, dark_gift_copy=False,
                                       printed_stats=card.printed_stats or (card.attack, card.health))
                self._summon(recipient, copied)
            if card.battlecry and card.battlecry.kind == "discover_dark_gift":
                self._offer_dark_gift(actor, repeats=int(repeat_battlecry))
            elif card.battlecry and card.battlecry.kind == "discover_beast_dark_gift":
                kindred = bool(player.previous_minion_types & {"BEAST", "ALL"})
                discount = card.battlecry.amount if kindred else 0
                self._offer_dark_gift(actor, repeats=int(repeat_battlecry), beast_discount=discount)
            elif card.battlecry and card.battlecry.kind == "discover_watfin_suspect":
                self._offer_watfin_suspect(actor, unit, repeats=int(repeat_battlecry))
            elif card.battlecry and card.battlecry.kind == "discover_taka_beast":
                self._offer_taka_beast(actor, unit, repeats=int(repeat_battlecry))
            elif card.battlecry and card.battlecry.kind == "discover_dragon_if_holding":
                self._offer_dragon_discovery(actor, repeats=int(repeat_battlecry))
            elif card.battlecry:
                for _ in range(2 if repeat_battlecry else 1):
                    if card.battlecry.kind == "fetid_devourer":
                        for victim in devourer_targets:
                            victim.health = 0
                        for _ in range(card.frost_runes):
                            self._draw(player, discount=3)
                        if card.unholy_runes:
                            self._resolve_effect(actor, Spell("summon_two_random_minions", 3 * card.unholy_runes))
                    elif card.battlecry.kind == "draw_linked_card":
                        self._draw(player, link_to=unit)
                    elif card.battlecry.kind == "give_own_attack_to_hero":
                        player.bonus_attack += self._unit_attack(actor, unit)
                    elif card.battlecry.kind in HERALD_SOLDIERS or card.battlecry.kind == "herald_colossal":
                        self._herald(player, card.battlecry.kind, card.battlecry.amount, source=unit)
                    elif card.battlecry.kind == "damage_other_units":
                        for side in self.players:
                            for other in side.board:
                                if other is not unit:
                                    self._damage_unit(other, card.battlecry.amount)
                    elif card.battlecry.kind == "split_own_attack":
                        self._spell(actor, "split_enemy_damage", self._unit_attack(actor, unit), "", None)
                    elif card.battlecry.kind == "force_attack_if_cost_at_most":
                        if cost <= card.battlecry.amount:
                            self._force_attacks_against_random_enemies(actor, unit, 2)
                    elif card.battlecry.kind == "force_enemy_minions_to_attack_source":
                        self._force_enemy_minions_to_attack(actor, unit)
                    elif card.battlecry.kind == "ursoc_attack_all":
                        self._ursoc_attack_all(actor, unit)
                    elif card.battlecry.kind == "choose_minion_health_to_steal":
                        self._offer_health_to_steal(actor, unit, card.battlecry.amount, card.battlecry.extra)
                    elif card.battlecry.kind == "madness_discover":
                        self._resolve_effect(actor, Spell("madness_discover", self._unit_attack(actor, unit)))
                    elif card.battlecry.kind == "scion_discover_rune":
                        pool = self.summon_pools.get(("discover_rune_card", 0), ())
                        options = []
                        for rune, _ in RUNE_BONUSES:
                            candidates = [key for key in pool if key not in options and getattr(self.cards[key], rune)]
                            if candidates:
                                options.append(self.rng.choice(candidates))
                        if options:
                            self.choice = DiscoverChoice(actor, (), offered_cards=tuple(options),
                                                         source_unit=unit, scion_discovery=True)
                    elif card.battlecry.kind == "alakir_attack_minions":
                        attack = self._unit_attack(actor, unit)
                        pool = [key for key in self.summon_pools.get(RANDOM_MINION_POOL, ())
                                if self.cards[key].cost == attack]
                        if pool:
                            for _ in range(min(card.battlecry.amount, self.hand_limit - len(player.hand))):
                                player.hand.append(self._variant(self.rng.choice(pool), cost=1))
                    elif card.battlecry.kind == "augur_mark_enemy_hand" and enemy.hand:
                        slots = tuple(self.rng.sample(range(len(enemy.hand)), min(card.battlecry.amount, len(enemy.hand))))
                        self.choice = DiscoverChoice(actor, (), offered_cards=tuple(enemy.hand[slot] for slot in slots),
                                                     augur_enemy_slots=slots, source_unit=unit)
                    elif card.battlecry.kind == "grant_cost_matched_deathrattles":
                        for ally in player.board:
                            if ally is not unit and ally.health > 0 and not ally.dormant_remaining:
                                ally.granted_deathrattles += (Spell("summon_cost_matched_minion", 0),)
                    elif card.battlecry.kind == "self_damage":
                        self._damage_unit(unit, card.battlecry.amount)
                    elif card.battlecry.kind == "buff_self_if_hero_power":
                        if player.last_power_turn == self.turn:
                            self._buff(unit, card.battlecry.amount, card.battlecry.extra)
                    elif card.battlecry.kind == "buff_self_if_armor":
                        if player.armor >= 10:
                            self._buff(unit, 4, 4)
                    elif card.battlecry.kind == "buff_self_if_shadow":
                        if any(self.cards[key].spell_school == "SHADOW" for key in player.hand):
                            self._buff(unit, 1, 1)
                    elif card.battlecry.kind == "buff_self_health_per_hand":
                        self._buff(unit, 0, card.battlecry.amount * len(player.hand))
                    elif card.battlecry.kind == "yshaarj_immunity":
                        unit.immune_for_turn = player.mana_spent_on_minions >= card.battlecry.amount
                    elif card.battlecry.kind == "corpse_group_damage":
                        spent = min(player.corpses, card.battlecry.amount)
                        player.corpses -= spent
                        for side in self.players:
                            for other in side.board:
                                if other is not unit:
                                    self._damage_unit(other, spent)
                    elif card.battlecry.kind in {"choose_cthun_ability", "choose_cthun_if_started"}:
                        if card.battlecry.kind == "choose_cthun_ability" or player.cthun_in_opening_deck:
                            self._offer_cthun(actor, unit)
                    elif card.battlecry.kind == "summon_low_attack_and_gain_stats":
                        for attack in range(3):
                            if len(player.board) + len(player.locations) >= self.board_limit:
                                break
                            slots = [slot for slot, key in enumerate(player.deck)
                                     if not self.cards[key].effect and self.cards[key].attack == attack]
                            if slots:
                                ally = self._summon(player, player.deck.pop(self.rng.choice(slots)))
                                self._buff(unit, self._unit_attack(actor, ally), ally.health)
                    elif card.battlecry.kind == "destroy_others_for_dragons":
                        repeats = 1 + sum(bool(self.cards[key].minion_types & {"DRAGON", "ALL"}) for key in player.hand)
                        for _ in range(repeats):
                            candidates = [other for side in self.players for other in side.board
                                          if other is not unit and other.health > 0 and not other.dormant_remaining]
                            if not candidates:
                                break
                            self.rng.choice(candidates).health = 0
                    elif card.battlecry.kind == "destroy_others_and_discard":
                        victims = [other for side in self.players for other in side.board
                                   if other is not unit and other.health > 0 and not other.dormant_remaining]
                        for victim in victims:
                            victim.health = 0
                        self._discard_random_cards((player,), len(victims))
                    elif card.battlecry.kind == "buff_adjacent_two":
                        slot = next(index for index, ally in enumerate(allies) if ally is unit)
                        for ally in allies[max(0, slot - 1):slot + 2]:
                            if ally is not unit and not ally.dormant_remaining:
                                self._buff(ally, card.battlecry.amount, 2)
                    elif card.battlecry.kind == "summon_self_copy":
                        if len(allies) + len(player.locations) < self.board_limit:
                            self._summon(player, card_id)
                    elif battlecry_target is not None:
                        if card.battlecry.kind == "conditional_effect":
                            self._resolve_effect(actor, card.battlecry, target, source_unit=unit, source_card=card_id)
                        elif card.battlecry.kind == "silence":
                            self._silence(battlecry_target)
                        elif card.battlecry.kind == "steal_by_source_health":
                            if battlecry_target.health <= unit.health and any(
                                rival is battlecry_target for rival in rivals
                            ):
                                self._take_control(player, enemy, battlecry_target)
                        elif card.battlecry.kind == "damage_and_armor":
                            if isinstance(battlecry_target, DuelPlayer):
                                self._damage_hero(battlecry_target, card.battlecry.amount)
                            else:
                                self._damage_unit(battlecry_target, card.battlecry.amount)
                            self._gain_armor(player, card.battlecry.extra)
                        elif card.battlecry.kind == "heal_by_source_health":
                            if isinstance(battlecry_target, DuelPlayer):
                                self._heal_hero(battlecry_target, max(0, unit.health))
                            else:
                                self._heal_unit(battlecry_target, max(0, unit.health))
                        elif card.battlecry.kind == "steal_bonus_effects":
                            self._steal_bonus_effects(unit, battlecry_target)
                        elif card.battlecry.kind == "trigger_friendly_deathrattle":
                            self._trigger_deathrattle(actor, battlecry_target)
                        elif card.battlecry.kind == "damage_target_survives_buff_self":
                            self._damage_unit(battlecry_target, card.battlecry.amount)
                            if battlecry_target.health > 0:
                                self._buff(unit, 0, 6, taunt=True)
                        elif card.battlecry.kind == "damage_hero_attack":
                            self._damage_unit(battlecry_target, self._hero_attack(player))
                        elif card.battlecry.kind == "kindred_attack_damage":
                            times = 2 if player.double_kindred_charges else 1
                            if player.double_kindred_charges:
                                player.double_kindred_charges -= 1
                            for _ in range(times):
                                if battlecry_target.health > 0:
                                    self._damage_unit(battlecry_target, self._unit_attack(actor, unit))
                        else:
                            effect = card.battlecry
                            self._spell(actor, effect.kind, effect.amount, effect.targets, target,
                                        selected=battlecry_target, token=effect.token, extra=effect.extra,
                                        summon_cards=effect.summon_cards, drawn_stat_bonus=effect.drawn_stat_bonus)
                    elif card.battlecry.kind == "adapt_self":
                        if self.choice and self.choice.adapting and self.choice.source_unit is unit:
                            self.choice = replace(self.choice, repeats=self.choice.repeats + card.battlecry.amount)
                        else:
                            self._offer_adaptation(actor, unit, card.battlecry.amount)
                    elif card.battlecry.kind == "choose_camouflage_elusive_windfury":
                        self._offer_adaptation(actor, unit, 1, options=(7, 8, 5))
                    elif card.battlecry.kind == "ooze_end_turn_copy":
                        unit.end_turn_copies += card.battlecry.amount
                    elif card.battlecry.kind == "goldgill_cast_from_deck":
                        slots = [slot for slot, key in enumerate(player.deck)
                                 if self.cards[key].is_spell
                                 and self._mana_cost(actor, self.cards[key]) <= card.battlecry.amount]
                        if slots:
                            key = player.deck.pop(self.rng.choice(slots))
                            source = next((index for index, ally in enumerate(player.board) if ally is unit), None)
                            target = f"own:{source}" if source is not None else None
                            self._cast_automatically(actor, key, preferred_target=target)
                    elif card.battlecry.kind == "buff_other_minions":
                        for ally in player.board:
                            if ally is not unit and ally.health > 0 and not ally.dormant_remaining:
                                self._buff(ally, card.battlecry.amount, card.battlecry.extra)
                    elif card.battlecry.kind == "coldlight_seer":
                        for ally in player.board:
                            if (ally is not unit and ally.health > 0 and not ally.dormant_remaining
                                    and self.cards[ally.card_id].minion_types & {"MURLOC", "ALL"}):
                                self._buff(ally, 0, card.battlecry.amount)
                    elif not card.battlecry.targets:
                        self._resolve_effect(actor, card.battlecry, None, source_unit=unit, source_card=card_id)
            if card.kindred_effect and self._has_kindred(player, card):
                times = 2 if player.double_kindred_charges else 1
                if player.double_kindred_charges:
                    player.double_kindred_charges -= 1
                for _ in range(times):
                    if card.kindred_effect.kind == "grant_other_minions_rush":
                        for ally in player.board:
                            if ally is not unit and ally.health > 0 and not ally.dormant_remaining:
                                ally.granted_keywords |= {"RUSH"}
                                if ally.summoned and not ally.attacks and not ally.frozen_until:
                                    ally.ready = True
                    elif card.kindred_effect.kind == "kindred_copy_self":
                        self._summon_unit_copy(player, unit)
                    else:
                        self._resolve_effect(actor, card.kindred_effect)
            if card.bonus and bonus_active and minion_combo:
                self._resolve_effect(actor, card.bonus, target if card.bonus.targets else None,
                                     source_unit=unit, source_card=card_id)
            player.blood_runes_played += card.blood_runes
            if wardens and unit.health > 0:
                self._buff(unit, 3 * len(wardens), 3 * len(wardens))
                unit.dormant_remaining = 1
            if recipient is player and card.deathrattle and not unit.silenced and unit.health > 0:
                copies = min(player.deathrattle_copy_effects, self.board_limit - len(allies) - len(player.locations))
                for _ in range(copies):
                    self.summon_order += 1
                    allies.append(replace(unit, order=self.summon_order, played_at=None,
                                          return_control_to=None,
                                          devoured_minions=unit.devoured_minions.copy()))
            self._grow_for(player, "play_minion", recipient=unit)
            if card.battlecry or card.options:
                self._grow_for(player, "play_battlecry", recipient=unit)
            for source in bonus_sources:
                if (any(ally is source for ally in allies) and source.health > 0
                        and not source.silenced and not source.dormant_remaining):
                    self._grant_random_bonus(unit, on_own_turn=recipient is player)
            if card.minion_types & {"ELEMENTAL", "ALL"}:
                self._grow_for(player, "play_elemental", exclude=unit)
        elif card.effect == "weapon":
            self._equip_weapon(actor, card_id)
            if card.battlecry:
                self._resolve_effect(actor, card.battlecry)
        elif card.effect == "coin":
            player.energy = min(self.mana_cap, player.energy + 1)
        elif card.effect == "secret":
            player.secrets.append(card_id)
            self.history.append(f"{player.name} joue un secret.")
            self._after_spell_cast(player, card, cost, oathbinder_count, played=True, key=card_id)
            if enemy.secrets:
                player.secret_play_events.append(card_id)
            self._transform_devourers(player, card)
            return None
        elif card.effect == "hero":
            self._play_hero_card(actor, card_id)
        elif card.effect == "location":
            self._place_location(player, card_id)
        elif card.effect == "flare":
            if rivals:
                self._damage_unit(rivals[0], 3)
            else:
                self._damage_hero(enemy, 1)
        elif card.effect == "rally":
            allies[0].attack += 2
        elif card.effect == "mend":
            allies[0].max_health = self._max_health(allies[0]) + 2
            allies[0].health += 2
        elif card.effect == "restore":
            self._heal_hero(player, 3)
        self._after_spell_cast(player, card, cost, oathbinder_count, played=True, key=card_id)
        if card.is_spell and card.recast_if_played_on_turn == self.turn:
            player.pending_spell_recasts.append((card_id, target))
        if (card.is_spell and card.collection_classes - {"NEUTRAL"}
                and player.crest not in card.collection_classes
                and any(ally.health > 0 and not ally.silenced and not ally.dormant_remaining
                        and self.cards[ally.card_id].doubles_other_class_spells for ally in player.board)):
            player.pending_spell_recasts.append((card_id, target))
        if card.is_spell and enemy.secrets:
            player.secret_play_events.append(card_id)
        elif not card.effect and recipient is player and enemy.secrets:
            player.secret_play_events.append(unit)
        if card.discovery_followup_cards and card.discovery_followup_turn == self.turn:
            player.pending_discoveries.append((card.discovery_followup_cards, card.discovery_followup_from_deck))
        if not card.effect and player.food_chain_remaining and card.minion_types & {"BEAST", "ALL"}:
            player.food_chain_played_beasts.append(unit)
        if card.is_spell and player.double_next_spell:
            player.double_next_spell = False
            if all(side.resolve > 0 for side in self.players):
                self._cast_automatically(actor, card_id, target)
        self.history.append(f"{player.name} joue {card.name}.")
        self._transform_devourers(player, card)
        repeated = spell if card.effect == "catalog_spell" else card.battlecry if not card.effect else None
        if rewind_echoes and repeated:
            self.rewind_echo = RewindEcho(card_id, repeated, target if spell else None,
                                          unit if not card.effect else None, rewind_echoes)
        return motion

    def _resolve_rewind_echo(self, actor: int, echo: RewindEcho) -> None:
        effect = echo.effect
        if effect.kind == "discover_beast_dark_gift":
            kindred = self.players[actor].previous_minion_types & {"BEAST", "ALL"}
            self._offer_dark_gift(actor, beast_discount=effect.amount if kindred else 0)
        else:
            if effect.kind == "discover_sands_spell":
                effect = replace(effect, amount=1)
            damage = self._spell_damage(self.players[actor]) if echo.source is None else 0
            self._resolve_effect(actor, effect, echo.target, spell_damage=damage, source_card=echo.key)

    def _after_spell_cast(
        self, player: DuelPlayer, card: DuelCard, cost: int, oathbinder_count: int, *,
        countered: bool = False, played: bool = False, key: str = "",
    ) -> None:
        if card.is_spell and not countered:
            if key:
                original_key = card.art_id if card.art_id in self.cards else key
                player.cast_spell_keys[card.name.casefold()] = original_key
                for slot, held in enumerate(player.hand):
                    if self.cards[held].shadows_last_spell:
                        self._replace_hand_card(player, slot, self._variant(original_key, shadows_last_spell=True))
            if card.twinspell_copy and len(player.hand) < self.hand_limit:
                token = card.twinspell_copy
                original = self.cards.get(card.art_id, card)
                self.cards.setdefault(token, replace(
                    original, art_id=token, description=original.description.removeprefix("Sort double\n"),
                    twinspell_copy="",
                ))
                player.hand.append(token)
            school = card.spell_school
            if school:
                player.spell_schools_cast.add(school)
            self._grow_for(player, "cast_spell", qualifier=school or "")
            self._grow_for(self.players[0 if self.players[0] is not player else 1], "opponent_cast_spell")
            if played and school == "NATURE":
                free_slots = self.board_limit - len(player.board) - len(player.locations)
                for _ in range(min(player.nature_whelp_triggers, free_slots)):
                    self._summon(player, "REV_314t")
            if school in player.equilibrium_remaining:
                player.equilibrium_remaining[school] -= 1
                if not player.equilibrium_remaining[school]:
                    del player.equilibrium_remaining[school]
                    reward = EQUILIBRIUM_REWARDS[school]
                    self.history.append(f"{player.name} termine une quête et reçoit {self.cards[reward].name}.")
                    if len(player.hand) < self.hand_limit:
                        player.hand.append(reward)
                        life, death = EQUILIBRIUM_REWARDS.values()
                        if life in player.hand and death in player.hand:
                            position = min(player.hand.index(life), player.hand.index(death))
                            player.hand.remove(life)
                            player.hand.remove(death)
                            player.hand.insert(position, SOLETOS)
            if played and card.spell_school == "SHADOW":
                pending, player.shadow_repeats = player.shadow_repeats, []
                actor = 0 if self.players[0] is player else 1
                for effect in pending:
                    if all(side.resolve > 0 for side in self.players):
                        self._resolve_effect(actor, effect, spell_damage=self._spell_damage(player))
            if card.repeats_on_shadow and card.spell:
                player.shadow_repeats.append(card.spell)
        if card.is_spell and card.spell_school == "HOLY":
            for _ in range(oathbinder_count):
                self._summon_soldier(player, cost)

    def _summon_soldier(self, player: DuelPlayer, stats: int) -> None:
        if len(player.board) + len(player.locations) < self.board_limit:
            key = "duel_vanir_soldier"
            self._summon(player, self._variant(key, attack=stats, health=stats))

    @staticmethod
    def _power_key(player: DuelPlayer) -> str:
        if player.demonic_blast_uses:
            return "BT_429p"
        if player.collapsing_star_damage:
            return "JAIL_EVENT_101hp"
        return player.permanent_power or player.hero_card or player.crest

    def _hero_power_cost(self, player: DuelPlayer) -> int | None:
        power = CLASS_POWERS.get(self._power_key(player)) or POWERS.get(player.crest)
        if power is None:
            return None
        for unit in player.board:
            threshold = self.cards[unit.card_id].free_hero_power_hand_size
            if (threshold is not None and len(player.hand) <= threshold
                    and unit.health > 0 and not unit.silenced and not unit.dormant_remaining):
                return 0
        return power.cost

    def _hero_power(self, actor: int, target: object) -> dict | None:
        player = self.players[actor]
        enemy = self.players[1 - actor]
        power_key = self._power_key(player)
        if player.passive_powers and power_key not in {"BT_429p", "JAIL_EVENT_101hp", "UNG_934t2"}:
            raise ValueError("Ton pouvoir héroïque est passif.")
        power = CLASS_POWERS.get(power_key) or POWERS.get(player.crest)
        if power is None:
            raise ValueError("Ce héros n’a pas de pouvoir dans ce duel.")
        if player.power_used:
            raise ValueError("Ton pouvoir a déjà servi ce tour.")
        cost = self._hero_power_cost(player)
        assert cost is not None
        if player.energy < cost:
            raise ValueError("Énergie insuffisante pour ce pouvoir.")

        motion = None
        if power.kind == "demonic_blast":
            motion = self._spell(actor, "damage", 5, power.targets, target)
            player.demonic_blast_uses -= 1
        elif power.kind in {"collapsing_star", "die_insect"}:
            if target is not None:
                raise ValueError("Ce pouvoir s’utilise sans cible.")
            damage = player.collapsing_star_damage if power.kind == "collapsing_star" else 8
            self._spell(actor, "random_enemy_damage", damage, "", None)
        elif power.kind:
            motion = self._class_power(actor, power.kind, power.targets, target)
        elif power.targets_unit:
            index = self._index(target, len(enemy.board), "Choisis une unité adverse.")
            unit = enemy.board[index]
            if not self._targetable(unit, False, True):
                raise ValueError("Cette unité ne peut pas être ciblée par ce pouvoir.")
            self._damage_unit(unit, 1)
            motion = {"actor": actor, "source": HERO_TARGET, "target": index, "deaths": []}
            if unit.health <= 0:
                self._heal_hero(player, 1)
        elif target is None:
            player.ward = 2
        else:
            raise ValueError("Ce pouvoir s'utilise sans cible.")

        player.power_used = True
        player.powers_used += 1
        player.last_power_turn = self.turn
        for unit in player.board:
            if unit.health > 0 and not unit.silenced and not unit.dormant_remaining:
                bonus = self.cards[unit.card_id].health_after_hero_power
                if bonus:
                    self._buff(unit, 0, bonus)
        player.energy -= cost
        self._record_mana_spent(player, cost)
        if cost and not player.energy:
            self._grow_for(player, "last_mana")
        self.history.append(f"{player.name} utilise {power.name}.")
        return motion

    def _class_power(self, actor: int, kind: str, targets: str, target: object) -> dict | None:
        player = self.players[actor]
        if kind in {"damage", "heal", "armor", "face"}:
            return self._spell(actor, kind, 1 if kind == "damage" else 2, targets, target)
        if target is not None:
            raise ValueError("Ce pouvoir s’utilise sans cible.")
        if kind == "ruthless":
            player.bonus_attack += 5
            return None
        if kind in {"recruit", "totem", "dk", "inferno"}:
            if len(player.board) + len(player.locations) >= self.board_limit:
                raise ValueError("Ton plateau est plein.")
            if kind == "totem":
                available = [key for key in TOTEMS if all(unit.card_id != key for unit in player.board)]
                if not available:
                    raise ValueError("Tous tes totems sont déjà en jeu.")
                token = self.rng.choice(available)
            else:
                token = {"recruit": "duel_recruit", "dk": "duel_ghoul", "inferno": "duel_infernal"}[kind]
            self._summon(player, token)
        elif kind == "weapon":
            self._break_weapon(actor)
            player.weapon_attack, player.durability = 1, 2
        elif kind == "lifetap":
            self._draw(player)
            self._damage_hero(player, 2)
        elif kind in {"shapeshift", "dh"}:
            player.bonus_attack += 1
            if kind == "shapeshift":
                self._gain_armor(player, 1)
        return None

    def _resolve_effect(
        self, actor: int, spell: Spell, target: object = None, *, spell_damage: int = 0, respect_elusive: bool = True,
        source_card: str = "", source_unit: Unit | None = None,
    ) -> dict | None:
        if spell.kind == "scheduled_sequence" and spell.amount > 0:
            self.players[actor].next_turn_effects.append(ScheduledEffect(
                source_card, replace(spell, kind="sequence", amount=0), starts_remaining=spell.amount,
            ))
            return None
        if spell.kind == "conditional_effect":
            player = self.players[actor]
            check, _, tribe = spell.token.partition(":")
            if check == "hand_tribe":
                passes = any(self.cards[key].minion_types & {tribe, "ALL"} for key in player.hand)
            elif check == "hand_school":
                passes = any(self.cards[key].is_spell and self.cards[key].spell_school == tribe for key in player.hand)
            elif check in {"board_tribe", "other_board_tribe", "only_source"}:
                present = [unit for unit in player.board if unit.health > 0 and not unit.dormant_remaining]
                if check == "only_source":
                    passes = all(unit is source_unit for unit in present)
                else:
                    passes = any(
                        (check != "other_board_tribe" or unit is not source_unit)
                        and self.cards[unit.card_id].minion_types & {tribe, "ALL"} for unit in present
                    )
            elif check in {"deck_odd_cost", "deck_even_cost"}:
                costs = [self.cards[key].cost for key in player.deck if key in self.cards]
                parity = 1 if check == "deck_odd_cost" else 0
                passes = bool(costs) and all(cost % 2 == parity for cost in costs)
            elif check == "deck_size_max":
                passes = len(player.deck) <= int(tribe)
            elif check == "max_mana_min":
                passes = player.max_mana >= int(tribe)
            elif check == "spells_this_turn":
                passes = len(player.spells_played_this_turn) >= int(tribe)
            elif check == "spell_school_this_turn":
                passes = tribe in player.spell_schools_played
            elif check == "cast_spell_previous_turn":
                passes = bool(player.spells_played_previous_turn)
            elif check == "spell_cast_while_held":
                passes = player.spells_cast_while_held.get(source_card, 0) >= int(tribe)
            elif check == "school_spell_cast_while_held":
                passes = player.school_spells_cast_while_held.get((source_card, tribe), 0) > 0
            elif check == "overload_locked":
                passes = bool(player.overload_locked or player.overload_next)
            elif check == "hero_power_this_turn":
                passes = player.power_used
            elif check == "hero_attacked_this_turn":
                passes = player.hero_attacks > 0
            elif check == "armor_positive":
                passes = player.armor > 0
            elif check == "board_spell_damage":
                passes = self._spell_damage(player) > 0
            elif check == "board_stealth":
                passes = any(unit.health > 0 and unit.stealth for unit in player.board)
            elif check == "board_frozen":
                passes = any(unit.health > 0 and unit.frozen_until > self.turn for unit in player.board)
            elif check == "board_attack_min":
                passes = any(unit.health > 0 and unit.attack >= int(tribe) for unit in player.board)
            elif check == "board_health_count":
                health, _, required = tribe.partition(":")
                passes = sum(unit.health == int(health) for unit in player.board if unit.health > 0) >= int(required)
            elif check == "source_cost":
                source = self.cards.get(source_card)
                passes = bool(source and source.cost == int(tribe))
            elif check in {"deck_no_duplicates", "starting_deck_no_duplicates"}:
                deck = player.starting_deck if check == "starting_deck_no_duplicates" else player.deck
                names = [self.cards[key].name.casefold() for key in deck if key in self.cards]
                passes = len(names) == len(set(names))
            elif check == "deck_no_neutral":
                passes = all(
                    "NEUTRAL" not in (self.cards[key].collection_classes or frozenset())
                    for key in player.deck if key in self.cards
                )
            elif check == "previous_turn_minion_type":
                passes = bool(player.previous_minion_types & {tribe, "ALL"})
            else:
                passes = {
                    "secret": bool(player.secrets),
                    "location": bool(player.locations),
                    "friendly_death": player.friendly_deaths_this_turn > 0,
                    "weapon": player.durability > 0,
                    "deck_minimum": len(player.deck) >= spell.amount,
                    "hero_health_maximum": player.resolve <= spell.amount,
                }.get(check, False)
            if not passes:
                return None
            if spell.steps:
                for step in spell.steps:
                    self._resolve_effect(actor, step, target, spell_damage=spell_damage, source_card=source_card,
                                         source_unit=source_unit)
                return None
        if spell.kind == "buff_source_minion":
            if source_unit is not None and source_unit.health > 0:
                self._buff(source_unit, spell.amount, spell.extra)
                for keyword in spell.token.split():
                    self._grant_bonus(source_unit, keyword)
            return None
        if spell.kind == "combo_stats_from_cards":
            if source_unit is not None and source_unit.health > 0:
                played_before = max(0, self.players[actor].cards_played - 1)
                self._buff(source_unit, spell.amount * played_before, spell.extra * played_before)
            return None
        if spell.kind == "set_source_attack":
            if source_unit is not None and source_unit.health > 0:
                source_unit.attack = spell.amount
            return None
        if spell.kind == "heal_and_shield_hero":
            self._heal_hero(self.players[actor], spell.amount)
            self.players[actor].hero_shield = True
            return None
        if source_unit is not None and spell.kind in {"freeze_source", "damage_source", "source_attack_from_weapon", "buff_adjacent"}:
            player = self.players[actor]
            if spell.kind == "freeze_source":
                self._freeze(source_unit, True, source_unit.ready)
            elif spell.kind == "damage_source":
                dealt = self._damage_unit(source_unit, spell.amount)
                if "LIFESTEAL" in self._keywords(source_unit):
                    self._heal_hero(player, dealt)
            elif spell.kind == "source_attack_from_weapon":
                self._buff(source_unit, player.weapon_attack, 0)
            else:
                board = next(side.board for side in self.players if any(unit is source_unit for unit in side.board))
                index = next(slot for slot, unit in enumerate(board) if unit is source_unit)
                for neighbor in board[max(0, index - 1):index] + board[index + 1:index + 2]:
                    if neighbor.health > 0 and not neighbor.dormant_remaining:
                        self._buff(neighbor, spell.amount, spell.extra, taunt=spell.token == "TAUNT")
            return None
        if spell.kind == "if_unspent_mana" and self.players[actor].energy <= 0:
            return None
        if spell.kind == "copy_source_minion":
            if source_unit is not None and source_unit.health > 0 and self._unit_attack(actor, source_unit) >= spell.extra:
                for _ in range(spell.amount):
                    self._summon_unit_copy(self.players[actor], source_unit)
            return None
        if spell.steps:
            self._validate_spell_target(actor, spell.steps[0].kind, spell.targets, target,
                                        respect_elusive=respect_elusive)
            motion = None
            for index, step in enumerate(spell.steps):
                result = self._resolve_effect(actor, step, target if index == 0 else None,
                                              spell_damage=spell_damage, respect_elusive=respect_elusive,
                                              source_card=source_card, source_unit=source_unit)
                motion = motion or result
            return motion
        if spell.kind == "buff_filtered_ally":
            filters = set(spell.token.split())
            tribe = next((value.removeprefix("tribe:") for value in filters if value.startswith("tribe:")), "")
            eligible = [
                unit for unit in self.players[actor].board if unit.health > 0 and not unit.dormant_remaining
                and ("other" not in filters or unit is not source_unit)
                and ("wounded" not in filters or unit.health < self._max_health(unit))
                and (not tribe or self.cards[unit.card_id].minion_types & {tribe, "ALL"})
            ]
            if eligible:
                self._buff(self.rng.choice(eligible), spell.amount, spell.extra)
            return None
        amount = spell.amount + spell_damage if spell.kind in SPELL_DAMAGE_EFFECTS else spell.amount
        if spell.kind == "damage_with_double_spell_power":
            spell = replace(spell, kind="damage")
            amount += 2 * spell_damage
        elif spell.kind in {"draw_with_spell_damage", "random_damage_missiles"}:
            amount += spell_damage
        elif spell.kind in {"star_power", "malfunction"}:
            spell = replace(spell, extra=spell_damage)
        return self._spell(actor, spell.kind, amount, spell.targets, target,
                           respect_elusive=respect_elusive, token=spell.token, extra=spell.extra,
                           source_card=source_card, summon_cards=spell.summon_cards, drawn_stat_bonus=spell.drawn_stat_bonus)

    def _spell_damage(self, player: DuelPlayer) -> int:
        return sum(self.cards[unit.card_id].spell_damage
                   + (self.cards[unit.card_id].wounded_spell_damage if unit.health < self._max_health(unit) else 0)
                   for unit in player.board
                   if not unit.silenced and not unit.dormant_remaining and unit.health > 0)

    def _spell(
        self, actor: int, kind: str, amount: int, targets: str, target: object, *, respect_elusive: bool = True,
        token: str = "", extra: int = 0, source_card: str = "", selected: Unit | DuelPlayer | None = None,
        summon_cards: tuple[str, ...] = (),
        drawn_stat_bonus: tuple[int, int] = (0, 0),
    ) -> dict | None:
        player, enemy = self.players[actor], self.players[1 - actor]
        source = self.cards.get(source_card)
        if source and source.is_spell and player.elise_spell_damage_next and kind not in {"elise_spellpower"}:
            amount += player.elise_spell_damage_next
            player.elise_spell_damage_next = 0
        nature_caster = player if source and source.is_spell and source.spell_school == "NATURE" else None
        if kind == "elise_craft":
            self._offer_elise_craft(actor)
            return None
        if kind == "elise_location":
            effects = [step for step in (source.spell.steps if source and source.spell else ())]
            effects.sort(key=lambda effect: effect.kind == "elise_discover")
            for effect in effects:
                self._resolve_effect(actor, effect, target)
            return None
        if kind == "elise_geyser":
            return self._spell(actor, "enemy_board", amount, "", None)
        if kind == "elise_armor":
            player.armor += amount
            return None
        if kind == "elise_raptors":
            key = "duel_elise_raptor"
            self.cards.setdefault(key, DuelCard("Rapace", 1, "Ruée", 2, 1,
                                                keywords=frozenset({"RUSH"})))
            for _ in range(amount):
                self._summon(player, key)
            return None
        if kind == "elise_discover":
            pool = tuple(key for key in self.summon_pools.get(("random_spell", 0), ())
                         if key in self.cards and self.cards[key].is_spell)
            if pool:
                offered = tuple(self.rng.sample(pool, min(3, len(pool))))
                self.choice = DiscoverChoice(actor, (), offered_cards=offered, discount=amount)
            return None
        if kind == "elise_spellpower":
            player.elise_spell_damage_next += amount
            return None
        if kind == "elise_attack":
            for unit in player.board:
                if unit.health > 0:
                    unit.temporary_attack += amount
                    unit.attack += amount
            player.bonus_attack += amount
            return None
        if kind == "elise_copy":
            original = self._target_unit(actor, "friendly_unit", target, respect_elusive=False)
            key = self._variant(original.card_id, attack=amount, health=amount,
                                printed_stats=(amount, amount), description=self.cards[original.card_id].description)
            self._summon(player, key)
            return None
        if kind == "assemble":
            self._offer_assemble(actor, amount, token)
            return None
        if kind == "draw_to_hand_size":
            for _ in range(max(0, amount - len(player.hand))):
                if player.resolve <= 0:
                    break
                self._draw(player)
            return None
        if kind == "summon_random_totem":
            pool = tuple(key for key in TOTEMS if not any(unit.card_id == key for unit in player.board))
            if pool:
                self._summon(player, self.rng.choice(pool))
            return None
        if kind == "reverse_deck":
            player.deck.reverse()
            return None
        if kind == "gain_empty_mana":
            gained = min(amount, self.mana_cap - player.max_mana)
            player.max_mana += gained
            player.energy = min(self.mana_cap, player.energy + gained)
            return None
        if kind == "both_empty_mana":
            for side in self.players:
                side.max_mana = min(self.mana_cap, side.max_mana + amount)
                side.energy = min(side.max_mana, side.energy + amount)
            return None
        if kind == "equalize_empty_mana":
            gained = min(max(0, enemy.max_mana - player.max_mana), self.mana_cap - player.max_mana)
            player.max_mana += gained
            player.energy = min(player.max_mana, player.energy + gained)
            return None
        if kind == "temporary_mana":
            player.energy = min(self.mana_cap, player.energy + amount)
            return None
        if kind == "random_damage_others":
            characters = [(side, unit) for side in self.players for unit in side.board
                          if unit.health > 0 and not unit.dormant_remaining]
            heroes = [side for side in self.players if not side.hero_immune]
            characters.extend((side, None) for side in heroes)
            for _ in range(amount):
                if not characters:
                    break
                side, unit = self.rng.choice(characters)
                if unit is None:
                    self._damage_hero(side, 1)
                else:
                    self._damage_unit(unit, 1)
                    characters = [(owner, minion) for owner, minion in characters
                                  if minion is None or minion.health > 0]
            return None
        if kind == "discover_classes":
            classes = token.split()
            candidates = tuple(key for key in self.summon_pools.get(("class_spell", 0), ())
                               if self.cards[key].card_class in classes)
            if candidates:
                self.choice = DiscoverChoice(actor, (), offered_cards=tuple(self.rng.sample(
                    candidates, min(3, len(candidates)))))
            return None
        if kind == "discover_tribe":
            candidates = tuple(key for key in self.summon_pools.get(("random_demon", 0), ())
                               if not self.cards[key].effect)
            if candidates:
                self.choice = DiscoverChoice(actor, (), offered_cards=tuple(self.rng.sample(
                    candidates, min(3, len(candidates)))))
            return None
        if kind == "discover_school":
            candidates = self.summon_pools.get(HOLY_SPELL_POOL, ())
            if candidates:
                self.choice = DiscoverChoice(actor, (), offered_cards=tuple(self.rng.sample(
                    candidates, min(3, len(candidates)))))
            return None
        if kind == "generate_enemy_class_card":
            candidates = tuple(key for key, card in self.cards.items()
                               if card.collection_classes and any(
                                   crest == enemy.crest for crest in card.collection_classes))
            if candidates and len(player.hand) < self.hand_limit:
                player.hand.append(self.rng.choice(candidates))
            return None
        if kind == "generate_deathrattle_minion":
            pool = tuple(key for key in self.summon_pools.get(RANDOM_MINION_POOL, ())
                         if self.cards[key].deathrattle and key != source_card)
            if pool and len(player.hand) < self.hand_limit:
                player.hand.append(self.rng.choice(pool))
            return None
        if kind == "generate_damage_spell_by_source_attack":
            if len(player.hand) < self.hand_limit:
                attack = self._unit_attack(actor, source_unit) if source_unit else 0
                key = f"duel_generated_damage:{self.generated_copies + 1}"
                self.cards[key] = DuelCard("Sort de dégâts", amount, f"Inflige {attack} dégâts.",
                                           effect="catalog_spell", spell=Spell("damage", attack, "any_character"),
                                           collection_classes=frozenset({"WARLOCK"}))
                self.generated_copies += 1
                player.hand.append(key)
            return None
        if kind == "draw_spell_damage_minion":
            slots = [slot for slot, key in enumerate(player.deck)
                     if not self.cards[key].effect and self.cards[key].spell_damage]
            if slots and len(player.hand) < self.hand_limit:
                drawn = self._receive_drawn(player, player.deck.pop(self.rng.choice(slots)))
                if drawn is not None:
                    self._replace_hand_card(player, drawn,
                                            self._variant(player.hand[drawn], spell_damage=amount))
            return None
        if kind == "shuffle_enemy_tokens":
            attack, health = divmod(extra, 100)
            for _ in range(amount):
                if len(enemy.deck) >= self.deck_limit:
                    break
                key = f"duel_enemy_token:{token}:{attack}:{health}"
                self.cards.setdefault(key, DuelCard(token, 0, "", attack, health))
                enemy.deck.insert(self.rng.randrange(len(enemy.deck) + 1), key)
            return None
        if kind == "remove_enemy_top_cards":
            for _ in range(min(amount, len(enemy.deck))):
                enemy.deck.pop()
            return None
        if kind == "buff_weapon_attack":
            if player.durability:
                player.weapon_attack += amount
            return None
        if kind == "compose_trial":
            effects = (
                ("Affrontement", "Chaque serviteur attaque un autre serviteur.", Spell("all_minions_fight", 1)),
                ("Prise de contrôle", "Prenez le contrôle d’un serviteur adverse aléatoire.", Spell("steal_random_enemy_minion", 1)),
                ("Contrebande", "Volez une carte de la main adverse.", Spell("steal_random_hand_card", 1)),
                ("Pioche", "Piochez trois cartes.", Spell("draw", 3)),
                ("Renfort", "Donnez +2/+2 à vos serviteurs en main et sur le plateau.", Spell("buff_hand_and_board", 2)),
                ("Contrat", "Invoquez trois serviteurs aléatoires à 2 mana.", Spell("summon_filtered_cost", 2, extra=3)),
                ("Réduction", "Vos serviteurs en main coûtent 2 mana de moins.", Spell("discount_hand_minions", 2)),
                ("Soins", "Rendez 12 PV à votre héros.", Spell("restore", 12)),
                ("Seigneur du Vide", "Invoquez un Seigneur du Vide.", Spell("summon", 1, token="duel_trial_voidlord")),
            )
            templates = (
                ("Procès immédiat", "Résolution immédiate.", 7, 0),
                ("Procès différé", "Résolution au début de votre prochain tour.", 4, 1),
                ("Procès prolongé", "Résolution après quatre débuts de votre tour.", 0, 4),
            )
            keys = tuple(f"duel_trial_effect:{index}" for index in range(len(effects)))
            spell_keys = tuple(f"duel_trial_spell:{index}" for index in range(len(templates)))
            for key, (name, description, effect) in zip(keys, effects):
                self.cards.setdefault(key, DuelCard(name, 0, description, spell=effect))
            for key, (name, description, cost, delay) in zip(spell_keys, templates):
                self.cards.setdefault(key, DuelCard(
                    name, cost, description, effect="catalog_spell", spell=Spell("scheduled_sequence", delay),
                    collection_classes=frozenset({"WARLOCK"}),
                ))
            taunt = frozenset({"TAUNT"})
            demon = frozenset({"DEMON"})
            self.cards.setdefault("duel_trial_voidwalker", DuelCard(
                "Marcheur du Vide", 1, "Provocation", 1, 3, guard=True, keywords=taunt, minion_types=demon,
            ))
            self.cards.setdefault("duel_trial_voidlord", DuelCard(
                "Seigneur du Vide", 9, "Provocation. Râle d’agonie : invoque trois Marcheurs du Vide.", 3, 9,
                guard=True, keywords=taunt, minion_types=demon,
                deathrattle=Spell("summon", 3, token="duel_trial_voidwalker"),
            ))
            self._offer_spell_composition(actor, SpellComposition(keys, spell_keys, amount))
            return None
        if kind == "all_minions_fight":
            combatants = sorted(
                ((seat, unit) for seat, side in enumerate(self.players) for unit in side.board),
                key=lambda pair: pair[1].order,
            )
            for seat, unit in combatants:
                allies = self.players[seat].board
                source_slot = next((slot for slot, ally in enumerate(allies) if ally is unit), None)
                if source_slot is None or unit.health <= 0 or unit.dormant_remaining or self._unit_attack(seat, unit) <= 0:
                    continue
                opponents = [
                    (other_seat, slot) for other_seat, side in enumerate(self.players)
                    for slot, other in enumerate(side.board)
                    if other is not unit and other.health > 0 and not other.dormant_remaining
                ]
                if opponents:
                    other_seat, slot = self.rng.choice(opponents)
                    self._strike(seat, source_slot, slot, forced=True, friendly_target=other_seat == seat)
                    self._resolve_deaths()
                    if any(side.resolve <= 0 for side in self.players):
                        break
            return None
        if kind == "steal_random_hand_card":
            if enemy.hand and len(player.hand) < self.hand_limit:
                player.hand.append(enemy.hand.pop(self.rng.randrange(len(enemy.hand))))
            return None
        if kind in {"buff_hand_and_board", "discount_hand_minions"}:
            for slot, key in enumerate(player.hand):
                card = self.cards[key]
                if not card.effect:
                    variant = (self._buff_card_stats(key, amount, amount) if kind == "buff_hand_and_board"
                               else self._variant(key, cost=max(0, card.cost - amount)))
                    self._replace_hand_card(player, slot, variant)
            if kind == "buff_hand_and_board":
                for unit in player.board:
                    if unit.health > 0 and not unit.dormant_remaining:
                        self._buff(unit, amount, amount)
            return None
        if kind == "discount_filtered_hand":
            category, _, value = token.partition(":")
            slots = [
                slot for slot, key in enumerate(player.hand)
                if ((category == "school" and self.cards[key].is_spell and self.cards[key].spell_school == value)
                    or (category == "tribe" and self.cards[key].minion_types & {value, "ALL"}))
            ]
            if slots:
                slot = self.rng.choice(slots)
                key = player.hand[slot]
                discount = max(0, self.cards[key].cost - amount)
                self._replace_hand_card(player, slot, self._variant(key, cost=discount))
            return None
        if kind == "generate_filtered_cards":
            pool = self.summon_pools.get((token, 0), ())
            if pool:
                for _ in range(min(amount, self.hand_limit - len(player.hand))):
                    key = self.rng.choice(pool)
                    if extra:
                        key = self._variant(key, cost=max(0, self.cards[key].cost - extra))
                    player.hand.append(key)
            return None
        if kind == "summon_filtered_cost":
            pool = self.summon_pools.get(Spell(kind, amount, token=token).summon_pool, ())
            if pool:
                free = self.board_limit - len(player.board) - len(player.locations)
                for _ in range(min(extra, free)):
                    unit = self._summon(player, self.rng.choice(pool))
                    if token == "grant_taunt":
                        self._grant_bonus(unit, "TAUNT")
            return None
        if kind == "discard_own_random":
            self._discard_random_cards((player,), amount)
            return None
        if kind == "draw_matching_cards":
            tribe = token.removeprefix("tribe:") if token.startswith("tribe:") else ""
            school = token.removeprefix("school:") if token.startswith("school:") else ""
            for _ in range(amount):
                slots = []
                for slot, key in enumerate(player.deck):
                    card = self.cards[key]
                    if tribe:
                        matched = not card.effect and bool(card.minion_types & {tribe, "ALL"})
                    elif school:
                        matched = card.is_spell and card.spell_school == school
                    elif token.startswith("mechanic:"):
                        matched = token.removeprefix("mechanic:") in card.keywords
                    elif token == "weapon":
                        matched = card.effect == "weapon"
                    else:
                        traits = card.keywords | ({"DEATHRATTLE"} if card.deathrattle else set())
                        matched = not card.effect and traits.issuperset(summon_cards)
                    if matched:
                        slots.append(slot)
                if not slots or player.resolve <= 0:
                    break
                drawn = self._receive_drawn(player, player.deck.pop(self.rng.choice(slots)))
                if drawn is not None:
                    key = player.hand[drawn]
                    if drawn_stat_bonus != (0, 0):
                        key = self._buff_card_stats(key, *drawn_stat_bonus)
                    if extra:
                        key = self._variant(key, cost=max(0, self.cards[key].cost - extra))
                    if key != player.hand[drawn]:
                        self._replace_hand_card(player, drawn, key)
            return None
        if kind == "aya_choose_coin":
            descriptions = (
                ("Pièce de jade", "Invoque un Golem de jade."),
                ("Pièce des Dessoudeurs", "Inflige 2 dégâts à un serviteur adverse aléatoire."),
                ("Pièce de la Kabale", "Vous obtenez une potion de Kazakus."),
            )
            for key, (name, description) in zip(AYA_COINS, descriptions):
                self.cards.setdefault(key, DuelCard(
                    name, 0, f"Donne 1 mana pour ce tour. {description}", effect="catalog_spell",
                    spell=Spell("aya_coin", 1, token=key), collection_classes=frozenset({"ROGUE"}),
                ))
            self.choice = DiscoverChoice(actor, (), offered_cards=AYA_COINS, aya_coin_count=amount)
            return None
        if kind == "aya_coin":
            player.energy = min(self.mana_cap, player.energy + amount)
            if token == AYA_COINS[0]:
                self._summon_jade(player)
            elif token == AYA_COINS[1]:
                self._spell(actor, "random_enemy_minion_damage", 2 + self._spell_damage(player), "", None)
            elif len(player.hand) < self.hand_limit:
                ingredients = sorted(self.rng.sample(range(len(KABAL_POTION_EFFECTS)), 2))
                recipe = tuple(str(index) for index in ingredients)
                key = "JAIL_504t3p:" + ":".join(recipe)
                rules = " ".join(KABAL_POTION_EFFECTS[index][0] for index in ingredients)
                target_kind = "any_character" if 0 in ingredients else ""
                self.cards.setdefault(key, DuelCard(
                    "Potion de Kazakus", 1, rules, effect="catalog_spell", art_id="JAIL_504t3p",
                    spell=Spell("kabal_potion", 0, target_kind, summon_cards=recipe),
                ))
                player.hand.append(key)
            return None
        if kind == "kabal_potion":
            self._validate_spell_target(actor, kind, targets, target, respect_elusive=respect_elusive)
            for ingredient in summon_cards:
                effect = KABAL_POTION_EFFECTS[int(ingredient)][1]
                self._resolve_effect(actor, effect, target if effect.targets else None,
                                     spell_damage=self._spell_damage(player), source_card=source_card)
            return None
        if kind == "potion_buff_health":
            for unit in player.board:
                if not unit.dormant_remaining:
                    self._buff(unit, 0, amount)
            return None
        if kind == "potion_freeze":
            pool = [unit for unit in enemy.board if unit.health > 0 and not unit.dormant_remaining]
            if pool:
                unit = self.rng.choice(pool)
                self._freeze(unit, False, unit.ready)
            return None
        if kind == "potion_generate_demon":
            pool = self.summon_pools.get(("random_demon", 0), ())
            if pool and len(player.hand) < self.hand_limit:
                player.hand.append(self.rng.choice(pool))
            return None
        if kind in {"potion_resurrect", "potion_summon_demon"}:
            if len(player.board) + len(player.locations) < self.board_limit:
                if kind == "potion_resurrect":
                    if player.fallen_minion_keys:
                        self._summon(player, self.rng.choice(player.fallen_minion_keys))
                else:
                    key = "duel_kabal_potion_demon"
                    self.cards.setdefault(key, DuelCard("Démon", 2, "", 2, 2, minion_types=frozenset({"DEMON"})))
                    self._summon(player, key)
            return None
        if kind == "shaladrassil":
            keys = self._dream_cards(corrupted=bool(amount))
            self.rng.shuffle(keys)
            player.hand.extend(keys[:self.hand_limit - len(player.hand)])
            return None
        if kind == "dream_awakening":
            for side in self.players:
                for unit in side.board:
                    if unit.dormant_remaining or unit.health <= 0:
                        continue
                    if "ysera" in self.cards[unit.card_id].name.casefold():
                        if extra:
                            unit.health = 0
                    elif not extra or side is enemy:
                        self._damage_unit(unit, amount, nature_caster=nature_caster)
                if not extra or side is enemy:
                    self._damage_hero(side, amount)
            return None
        if kind in {"dream_return_minion", "nightmare_buff"}:
            unit = self._target_unit(actor, targets, target, respect_elusive=respect_elusive)
            if kind == "nightmare_buff":
                self._buff(unit, amount, amount)
                if extra:
                    unit.immune_on_turn = self.turn
                else:
                    unit.nightmare_destroy_for.add(actor)
            else:
                controller = player if isinstance(target, str) else enemy
                owner = self.players[unit.return_control_to] if unit.return_control_to is not None else controller
                if not extra and len(owner.hand) >= self.hand_limit:
                    unit.health = 0
                    return None
                controller.board.remove(unit)
                key = self.cards[unit.card_id].art_id
                key = key if key in self.cards else unit.card_id
                if extra:
                    owner.deck.insert(self.rng.randrange(len(owner.deck) + 1), key)
                else:
                    owner.hand.append(key)
            return None
        if kind == "harsh_sentence":
            enemy.pending_minion_tax += amount
            key = "CAP_400t2t"
            self.cards.setdefault(key, DuelCard(
                "Diablotindic", 3, "Vol de vie. S’invoque pour votre adversaire quand vous la piochez.",
                3, 3, keywords=frozenset({"LIFESTEAL"}), minion_types=frozenset({"DEMON"}),
                collection_classes=frozenset({"WARLOCK"}), summoned_for_opponent_when_drawn=True,
                added_to_deck=True,
            ))
            for _ in range(extra):
                enemy.deck.insert(self.rng.randrange(len(enemy.deck) + 1), key)
            return None
        if kind == "wanted_poster":
            pool = [key for key in self.summon_pools.get(("discover_minimum_cost_minion", amount), ())
                    if not self.cards[key].collection_classes
                    or self.cards[key].collection_classes & {player.crest, "NEUTRAL"}]
            if pool:
                options = tuple(self._variant(key, preparable=True)
                                for key in self.rng.sample(pool, min(3, len(pool))))
                self.choice = DiscoverChoice(actor, (), offered_cards=options)
            return None
        if kind == "galactic_projection_orb":
            groups: dict[int, list[str]] = {}
            for key in player.cast_spell_keys.values():
                card = self.cards[key]
                if card.spell and card.spell.kind != kind:
                    groups.setdefault(card.cost, []).append(key)
            for cost in sorted(groups):
                if any(side.resolve <= 0 for side in self.players):
                    break
                self._cast_automatically(actor, self.rng.choice(groups[cost]), prefer_enemy=True)
                self._resolve_deaths()
            return None
        if kind in {"conjurers_calling", "devolving_missiles"}:
            pools: dict[int, list[str]] = {}
            for key in self.summon_pools.get(RANDOM_MINION_POOL, ()):
                pools.setdefault(self.cards[key].cost, []).append(key)
            if kind == "conjurers_calling":
                unit = self._target_unit(actor, targets, target, respect_elusive=respect_elusive)
                owner = player if isinstance(target, str) else enemy
                card = self.cards[unit.card_id]
                cost = self.cards.get(card.art_id, card).cost
                position = next(index for index, ally in enumerate(owner.board) if ally is unit)
                unit.health = 0
                self._resolve_deaths()
                pool = pools.get(cost, ())
                if pool:
                    for offset in range(min(amount, self.board_limit - len(owner.board) - len(owner.locations))):
                        self._summon(owner, self.rng.choice(pool), min(len(owner.board), position + offset))
            else:
                for _ in range(amount):
                    minions = [unit for unit in enemy.board if unit.health > 0 and not unit.dormant_remaining]
                    if not minions:
                        break
                    unit = self.rng.choice(minions)
                    card = self.cards[unit.card_id]
                    cost = self.cards.get(card.art_id, card).cost
                    pool = pools.get(cost if cost >= 11 else max(0, cost - 1), ())
                    if pool:
                        self._transform_board_minion(unit, self.rng.choice(pool))
            return None
        if kind == "pocket_dimension":
            self._offer_pocket_dimension(actor)
            return None
        if kind == "discover_spell_damage_minion":
            player.next_spell_damage_minion_discount += amount
            pool = self.summon_pools.get(("spell_damage_minion", 0), ())
            if pool:
                self.choice = DiscoverChoice(actor, (), offered_cards=tuple(self.rng.sample(pool, min(3, len(pool)))))
            return None
        if kind == "draw_if_held_with_naga":
            for _ in range(amount + int(bool(source and source.naga_played_while_held))):
                self._draw(player)
            return None
        if kind == "stargazing":
            slots = [slot for slot, key in enumerate(player.deck) if self.cards[key].spell_school == "ARCANE"
                     and (not source or self.cards[key].name != source.name)]
            if slots:
                key = player.deck.pop(self.rng.choice(slots))
                if len(player.hand) < self.hand_limit:
                    key = self._variant(key, recast_if_played_on_turn=self.turn)
                self._receive_drawn(player, key)
            return None
        if kind == "copy_board_to_hand":
            for unit in player.board:
                if len(player.hand) >= self.hand_limit:
                    break
                if unit.health <= 0 or unit.dormant_remaining:
                    continue
                card = self.cards[unit.card_id]
                key = card.art_id if card.art_id in self.cards else unit.card_id
                if amount:
                    key = self._variant(key, attack=amount, health=amount, cost=amount)
                player.hand.append(key)
            return None
        if kind == "discover_cast_spell":
            pool = [key for name, key in player.cast_spell_keys.items()
                    if not source or name != source.name.casefold()]
            if pool:
                self.choice = DiscoverChoice(actor, (), offered_cards=tuple(self.rng.sample(pool, min(3, len(pool)))))
            return None
        if kind == "shuffle_scrolls_of_wonder":
            key = "LOOT_106t"
            self.cards.setdefault(key, DuelCard(
                "Parchemin des merveilles", 5, "Se lance quand pioché. Lance un sort aléatoire.",
                effect="catalog_spell", spell=Spell("cast_random_spell", 0), cast_when_drawn=True,
                added_to_deck=True, collection_classes=frozenset({"MAGE"}),
            ))
            for _ in range(amount):
                player.deck.insert(self.rng.randrange(len(player.deck) + 1), key)
            return None
        if kind == "cast_random_spell":
            pool = self.summon_pools.get(("random_spell", 0), ())
            if pool:
                self._cast_automatically(actor, self.rng.choice(pool))
            return None
        if kind == "generate_past_mage_spells":
            pool = self.summon_pools.get(("past_mage_spell", 0), ())
            if pool:
                for _ in range(min(amount, self.hand_limit - len(player.hand))):
                    key = self.rng.choice(pool)
                    player.hand.append(self._variant(key, cost=max(0, self.cards[key].cost - extra)))
            return None
        if kind in {"font_of_power", "power_of_creation"}:
            group = Spell(kind, amount).summon_pool
            pool = self.summon_pools.get(group, ())
            if kind == "power_of_creation":
                pool = tuple(key for key in pool if not self.cards[key].collection_classes
                             or self.cards[key].collection_classes & {player.crest, "NEUTRAL"})
            if pool:
                options = tuple(self.rng.sample(pool, min(3, len(pool))))
                if kind == "font_of_power" and all(self.cards[key].effect for key in player.deck):
                    player.hand.extend(options[:self.hand_limit - len(player.hand)])
                else:
                    summon = kind == "power_of_creation"
                    self.choice = DiscoverChoice(actor, (), offered_cards=options,
                                                 summon_only=summon, summon_count=2 if summon else 1)
            return None
        if kind == "arcane_defenders":
            key = "RLK_544t"
            self.cards.setdefault(key, DuelCard(
                "Gardien golem", 5, "Provocation, Insaisissable", 5, 6, guard=True,
                keywords=frozenset({"TAUNT", "ELUSIVE"}),
            ))
            for _ in range(min(amount, self.board_limit - len(player.board) - len(player.locations))):
                self._summon(player, key)
            return None
        if kind == "lightshow":
            player.lightshow_casts += 1
            for _ in range(player.lightshow_casts + 1):
                if enemy.resolve <= 0 or player.resolve <= 0:
                    break
                self._spell(actor, "random_enemy_damage", amount, "", None)
            return None
        if kind in {"star_power", "malfunction"}:
            if kind == "star_power":
                hits = (max(0, damage + extra) for damage in range(amount, 0, -1))
            else:
                total = max(0, amount + extra)
                if all(self.cards[key].effect for key in player.deck):
                    total *= 2
                hits = (1 for _ in range(total))
            for damage in hits:
                if not damage or enemy.resolve <= 0 or player.resolve <= 0:
                    break
                self._hit_random_enemy_minion(actor, damage)
            return None
        if kind == "copy_spells_by_deck_cost":
            for cost in range(amount, extra + 1):
                if len(player.hand) >= self.hand_limit:
                    break
                pool = [key for key in player.deck if self.cards[key].is_spell and self.cards[key].cost == cost]
                if pool:
                    player.hand.append(self._variant(self.rng.choice(pool)))
            return None
        if kind == "draw_free_secret":
            slots = [slot for slot, key in enumerate(player.deck) if self.cards[key].effect == "secret"]
            if slots:
                key = player.deck.pop(self.rng.choice(slots))
                self._receive_drawn(player, self._variant(key, cost=0) if len(player.hand) < self.hand_limit else key)
            return None
        if kind == "draw_spells_and_discover_if_final":
            drawn = {}
            for _ in range(amount):
                slots = [slot for slot, key in enumerate(player.deck) if self.cards[key].is_spell]
                if not slots:
                    break
                key = player.deck.pop(self.rng.choice(slots))
                slot = self._receive_drawn(player, key)
                if slot is not None:
                    key = player.hand[slot]
                    drawn.setdefault(self.cards[key].name.casefold(), key)
            if extra and drawn and self.choice is None:
                self.choice = DiscoverChoice(actor, (), offered_cards=tuple(drawn.values()))
            return None
        if kind in {"polymorph", "polymorph_all"}:
            if kind == "polymorph":
                unit = self._target_unit(actor, targets, target, respect_elusive=respect_elusive)
                self._polymorph(unit, token)
            else:
                for side in self.players:
                    for unit in tuple(side.board):
                        if unit.health > 0 and not unit.dormant_remaining:
                            self._polymorph(unit, token)
            return None
        if kind in {"set_deck_minion_cost", "discount_deck_spells"}:
            for slot, key in enumerate(player.deck):
                card = self.cards[key]
                if kind == "set_deck_minion_cost" and not card.effect:
                    player.deck[slot] = self._variant(key, cost=amount)
                elif kind == "discount_deck_spells" and card.is_spell and card.cost:
                    player.deck[slot] = self._variant(key, cost=max(0, card.cost - amount))
            return None
        if kind == "conjure_mana_biscuit":
            key = "YOP_019t"
            self.cards.setdefault(key, DuelCard(
                "Biscuit de mana", 0, "Réinitialise 2 cristaux de mana.",
                effect="catalog_spell", spell=Spell("refresh_mana", amount), collection_classes=frozenset({"MAGE"}),
            ))
            if len(player.hand) < self.hand_limit:
                player.hand.append(key)
            return None
        if kind == "draw_with_spell_damage":
            for _ in range(amount):
                self._draw(player)
            return None
        if kind == "random_damage_missiles":
            for _ in range(extra):
                if enemy.resolve <= 0 or player.resolve <= 0:
                    break
                self._spell(actor, "random_enemy_damage", amount, "", None)
            return None
        if kind == "cast_card":
            self._cast_automatically(actor, token)
            return None
        if kind == "send_deck_to_void":
            player.void_cards.extend(player.deck[:-1])
            del player.deck[:-1]
            player.void_cards_per_turn += amount
            return None
        if kind == "generate_minion_for_health":
            pool = self.summon_pools.get(amount, ())
            if pool and len(player.hand) < self.hand_limit:
                player.hand.append(self._variant(self.rng.choice(pool), pays_health_on_turn=self.turn))
            return None
        if kind == "generate_other_class_spell":
            if len(player.hand) < self.hand_limit:
                pool = [key for key in self.summon_pools.get(CLASS_SPELL_POOL, ())
                        if self.cards[key].collection_classes - {"NEUTRAL"}
                        and player.crest not in self.cards[key].collection_classes]
                if pool:
                    key = self.rng.choice(pool)
                    player.hand.append(self._variant(key, cost=max(0, self.cards[key].cost - amount)))
            return None
        if kind in {"generate_spell_class", "fill_hand_with_temporary_class_spells"}:
            pool = self.summon_pools.get(Spell(kind, amount, token=token).summon_pool, ())
            if pool:
                free = self.hand_limit - len(player.hand)
                temporary = kind == "fill_hand_with_temporary_class_spells"
                for _ in range(free if temporary else min(amount, free)):
                    key = self.rng.choice(pool)
                    player.hand.append(self._variant(key, temporary=True) if temporary else key)
            return None
        if kind == "transform_hand_card_into_coin":
            if player.hand:
                self.choice = DiscoverChoice(actor, (), hand_choice_slots=tuple(range(len(player.hand))),
                                             hand_choice_action="coin", offered_cards=tuple(player.hand))
            return None
        if kind == "add_token_to_hand":
            player.hand.extend([token] * min(amount, self.hand_limit - len(player.hand)))
            return None
        if kind == "draw_linked_pair":
            drawn = []
            for _ in range(amount):
                slot = self._draw(player)
                if slot is not None:
                    key = self._variant(player.hand[slot])
                    self._replace_hand_card(player, slot, key)
                    drawn.append(key)
            if len(drawn) == 2:
                player.linked_draw_pairs.append((drawn[0], drawn[1]))
            return None
        if kind == "return_previous_turn_spells":
            player.hand.extend(player.spells_played_previous_turn[:self.hand_limit - len(player.hand)])
            return None
        if kind == "fill_hand_with_lynxes":
            key = "TRL_900t"
            self.cards.setdefault(key, DuelCard(
                "Lynx", 1, "Ruée", 1, 1, keywords=frozenset({"RUSH"}), minion_types=frozenset({"BEAST"}),
            ))
            player.hand.extend([key] * (self.hand_limit - len(player.hand)))
            return None
        if kind == "set_enemy_minion_stats":
            for rival in enemy.board:
                if rival.health > 0 and not rival.dormant_remaining:
                    rival.attack = rival.health = rival.max_health = amount
            return None
        if kind == "damage_enemy_edges":
            rivals = [rival for rival in enemy.board if rival.health > 0 and not rival.dormant_remaining]
            edges = (rivals[0], rivals[-1]) if len(rivals) > 1 else rivals
            for rival in edges:
                self._damage_unit(rival, amount)
            return None
        if kind == "set_bottom_deck_cost":
            player.deck[:amount] = [self._variant(key, cost=extra) for key in player.deck[:amount]]
            return None
        if kind == "finley_opening_hand":
            player.finley_saved_hands.append(player.hand.copy())
            player.hand[:] = [self._variant(key, finley_borrowed_hand=True) for key in player.opening_hand]
            return None
        if kind == "holmes_investigation":
            if enemy.hand:
                cards = tuple(self.rng.sample(enemy.hand, min(4, len(enemy.hand))))
                self.choice = DiscoverChoice(actor, (), offered_cards=cards, holmes_reward=amount)
            return None
        if kind == "add_rock":
            self.cards.setdefault("duel_rockskipper_rock", DuelCard(
                "Rocher", 1, "Inflige 3 points de dégâts.", effect="catalog_spell",
                spell=Spell("damage", 3, "any_character"),
            ))
            return self._spell(actor, "add_token_to_hand", amount, "", None, token="duel_rockskipper_rock")
        if kind == "double_next_kindred":
            player.double_kindred_charges += amount
            return None
        if kind == "next_murloc_discount":
            player.next_murloc_discount += amount
            return None
        if kind == "next_murloc_shield":
            player.next_murloc_shield = True
            return None
        if kind == "next_murloc_pays_health":
            player.next_murloc_health_cap = max(player.next_murloc_health_cap, amount)
            return None
        if kind == "illidans_gift":
            gifts = (
                ("SW_040", "Barrage gangrené", 2, "Inflige 2 dégâts à l’adversaire aux PV les plus bas, deux fois.",
                 Spell("lowest_health_enemy_damage", 2, extra=2), "FEL"),
                ("CORE_BT_035", "Frappe du chaos", 2, "Donne +2 ATQ à votre héros ce tour. Vous piochez une carte.",
                 Spell("hero_attack_draw", 2), "FEL"),
                ("CORE_BT_235", "Nova du chaos", 5, "Inflige 4 dégâts à tous les serviteurs.",
                 Spell("all_units", 4), "FEL"),
            )
            for key, name, cost, description, spell, school in gifts:
                self.cards.setdefault(key, DuelCard(name, cost, description, effect="catalog_spell", spell=spell,
                                                     spell_school=school, collection_classes=frozenset({"DEMONHUNTER"})))
            self.choice = DiscoverChoice(actor, (), temporary=True, offered_cards=tuple(gift[0] for gift in gifts))
            return None
        if kind in {"hive_map", "odd_beast_map"}:
            pool = self.summon_pools.get(Spell(kind, amount).summon_pool, ())
            name = self.cards[source_card].name
            available = [key for key in pool if self.cards[key].name != name]
            eligible = [key for key in available if self.cards[key].collection_classes & {player.crest, "NEUTRAL"}
                        or not self.cards[key].collection_classes]
            if not eligible and kind == "hive_map":
                eligible = [key for key in available if "DEMONHUNTER" in self.cards[key].collection_classes]
            if eligible:
                options = tuple(self.rng.sample(eligible, min(3, len(eligible))))
                self.choice = DiscoverChoice(actor, (), offered_cards=options, followup_on_play=True)
            return None
        if kind == "solitude":
            group = Spell(kind, amount).summon_pool
            pool = tuple(key for key in self.summon_pools.get(group, ())
                         if not self.cards[key].collection_classes
                         or self.cards[key].collection_classes & {player.crest, "NEUTRAL"})
            if amount and pool:
                options = tuple(self.rng.sample(pool, min(3, len(pool))))
                self.choice = DiscoverChoice(actor, (), offered_cards=options, repeats=amount - 1,
                                             solitude_discount=extra)
            elif not any(not self.cards[key].effect for key in player.deck):
                slots = [slot for slot, key in enumerate(player.hand) if not self.cards[key].effect]
                if slots:
                    slot = self.rng.choice(slots)
                    key = player.hand[slot]
                    self._replace_hand_card(player, slot, self._variant(key, cost=max(0, self.cards[key].cost - extra)))
            return None
        if kind in {"jumpscare", "discover_demon_with_gift_and_copy"}:
            pool = self.summon_pools.get(("discover_demon_min_cost", amount), ())
            eligible = [key for key in pool if self.cards[key].collection_classes & {player.crest, "NEUTRAL"}
                        or not self.cards[key].collection_classes]
            fallback = "DEMONHUNTER" if kind == "jumpscare" else "WARLOCK"
            eligible = eligible or [key for key in pool if fallback in self.cards[key].collection_classes]
            self._offer_dark_gift(actor, external_pool=eligible, copy_selected_card=kind != "jumpscare",
                                  shuffle_unselected=kind == "jumpscare")
            return None
        if kind in {"dark_bribe", "dispose_of_evidence"}:
            if kind == "dark_bribe":
                slots = tuple(slot for _ in range(amount) if (slot := self._draw(player)) is not None)
            else:
                player.bonus_attack += amount
                slots = tuple(self.rng.sample(range(len(player.hand)), min(extra, len(player.hand))))
            if slots and player.resolve > 0 and enemy.resolve > 0:
                action = "give" if kind == "dark_bribe" else "shuffle"
                self.choice = DiscoverChoice(actor, (), hand_choice_slots=slots, hand_choice_action=action,
                                             offered_cards=tuple(player.hand[slot] for slot in slots))
            return None
        if kind == "hero_immune_until_turn":
            player.hero_immune = True
            return None
        if kind == "enter_lost_city":
            player.lost_city_remaining = amount
            return None
        if kind == "forbidden_sequence":
            if not player.forbidden_sequence_remaining:
                player.forbidden_sequence_remaining = amount
            return None
        if kind == "food_chain":
            if not player.food_chain_remaining:
                player.food_chain_remaining.update((1, 3, 5, 7))
            return None
        if kind == "shokk_discover":
            for attack in range(amount, 3, -2):
                pool = self.summon_pools.get(("shokk_beast", attack), ())
                if pool:
                    options = tuple(self._variant(key, cost=2)
                                    for key in self.rng.sample(pool, min(3, len(pool))))
                    self.choice = DiscoverChoice(actor, (), offered_cards=options, shokk_next_attack=attack - 2)
                    break
            return None
        if kind == "latorvius_rewards":
            pool = self.summon_pools.get(("ungoro_quest_rewards", 0), ())
            for key in self.rng.sample(pool, min(amount, len(pool), self.hand_limit - len(player.hand))):
                player.hand.append(key)
            return None
        if kind == "barnabus_discount":
            player.deck[:] = [key if self.cards[key].effect else self._variant(key, cost=0) for key in player.deck]
            return None
        if kind == "crystal_core":
            player.crystal_core_stats = amount
            self._refresh_crystal_core_zones(player)
            for unit in player.board:
                if unit.health > 0 and not unit.dormant_remaining:
                    unit.card_id = self._crystal_core_card(player, unit.card_id)
                    unit.attack = unit.health = unit.max_health = amount
            return None
        if kind == "time_warp":
            if not player.time_warp_used:
                player.time_warp_used = True
                player.extra_turn_queued = True
            return None
        if kind == "nether_portal":
            if len(player.board) + len(player.locations) < self.board_limit:
                self.cards.setdefault("duel_nether_portal_permanent", DuelCard(
                    "Portail du Néant", 11, "Permanent · Invoque deux Diablotins à la fin de votre tour.", 0, 1,
                ))
                self.cards.setdefault("duel_nether_imp", DuelCard(
                    "Diablotin du Néant", 2, "Démon", 3, 2, minion_types=frozenset({"DEMON"}),
                ))
                self._summon(player, "duel_nether_portal_permanent", dormant_turns=-1)
            return None
        if kind == "megafin_fill":
            pool = self.summon_pools.get(("random_murloc", 0), ())
            if pool:
                player.hand.extend(self.rng.choice(pool) for _ in range(self.hand_limit - len(player.hand)))
            return None
        if kind == "sulfuras_power":
            player.demonic_blast_uses = 0
            player.collapsing_star_damage = 0
            player.permanent_power = "UNG_934t2"
            player.power_used = False
            return None
        if kind == "amara_health":
            player.resolve = player.max_health = amount
            return None
        if kind == "metamorphosis":
            player.demonic_blast_uses = amount
            player.power_used = False
            return None
        if kind == "soul_immolation":
            if self._power_key(player) == "JAIL_EVENT_101hp":
                player.collapsing_star_damage += 1
            else:
                player.demonic_blast_uses = 0
                player.collapsing_star_damage = amount
                player.power_used = False
            return None
        if kind == "deathwing_cataclysms":
            for key, (name, description, _) in CATACLYSMS.items():
                self.cards.setdefault(key, DuelCard(name, 0, description, effect="catalog_spell"))
            self.choice = DiscoverChoice(actor, (), offered_cards=tuple(CATACLYSMS),
                                         cataclysms=2 ** min(2, player.heralds // 2))
            return None
        if kind == "topple":
            rivals = [unit for unit in enemy.board if unit.health > 0 and not unit.dormant_remaining]
            if rivals:
                highest = max(unit.health for unit in rivals)
                self.rng.choice([unit for unit in rivals if unit.health == highest]).health = 0
            return None
        if kind == "enthrall_dragons":
            pool = self.summon_pools.get(("legendary_dragon", 0), ())
            if pool:
                for _ in range(amount):
                    key = self._variant(self.rng.choice(pool), cost=1, added_to_deck=True)
                    player.deck.insert(self.rng.randrange(len(player.deck) + 1), key)
            return None
        if kind == "reach_equilibrium":
            if not player.equilibrium_remaining:
                player.equilibrium_remaining = {"HOLY": amount, "SHADOW": extra}
            return None
        if kind == "storm_the_gates":
            if not player.storm_gates_remaining:
                player.storm_gates_remaining = amount
                player.storm_gates_discount = extra
            return None
        if kind in {"ritual_of_life", "nzoth_call"}:
            pool_kind = "discover_minion" if kind == "ritual_of_life" else "discover_deathrattle"
            pool = self.summon_pools.get((pool_kind, amount), ())
            hero = player.crest
            eligible = [key for key in pool if not self.cards[key].collection_classes
                        or self.cards[key].collection_classes & {"NEUTRAL", hero}]
            if eligible:
                options = tuple(self.rng.sample(eligible, min(3, len(eligible))))
                self.choice = DiscoverChoice(actor, (), offered_cards=options,
                                             summon_copy_stats=(2, 3) if kind == "ritual_of_life" else None,
                                             summon_only=kind == "nzoth_call")
            return None
        if kind == "nzoth_army":
            unique = {}
            for unit in player.fallen_deathrattles:
                card = self.cards[unit.card_id]
                key = card.art_id if card.art_id in self.cards else unit.card_id
                unique.setdefault(self.cards[key].name, key)
            for key in self.rng.sample(list(unique.values()), min(amount, len(unique))):
                if len(player.board) + len(player.locations) >= self.board_limit:
                    break
                self._summon(player, key)
            return None
        if kind == "replay_fallen_deathrattle":
            if player.fallen_deathrattles:
                self._trigger_deathrattle(actor, self.rng.choice(player.fallen_deathrattles))
            return None
        if kind == "generate_shadow_spells":
            pool = self.summon_pools.get(SHADOW_SPELL_POOL, ())
            if pool:
                for _ in range(amount):
                    key = self.rng.choice(pool)
                    if len(player.hand) < self.hand_limit:
                        player.hand.append(key)
            return None
        if kind == "generate_dragon":
            pool = self.summon_pools.get(DRAGON_POOL, ())
            if pool and len(player.hand) < self.hand_limit:
                player.hand.append(self.rng.choice(pool))
            return None
        if kind == "discover_taunt_minion":
            pool = tuple(key for key in self.summon_pools.get(("discover_taunt", 0), ())
                         if not self.cards[key].collection_classes
                         or self.cards[key].collection_classes & {player.crest, "NEUTRAL"})
            if pool:
                self.choice = DiscoverChoice(actor, (), offered_cards=tuple(self.rng.sample(pool, min(3, len(pool)))))
            return None
        if kind == "summon_chef_taunt":
            cost = extra if player.max_mana >= 10 else amount
            pool = self.summon_pools.get(("taunt_exact", cost), ())
            if pool and len(player.board) + len(player.locations) < self.board_limit:
                self._summon(player, self.rng.choice(pool))
            return None
        if kind == "merithra_fill_dragons":
            pool = self.summon_pools.get(DRAGON_POOL, ())
            if pool:
                for _ in range(self.hand_limit - len(player.hand)):
                    key = self.rng.choice(pool)
                    player.hand.append(key if amount else self._variant(key, cost=extra))
            return None
        if kind in {"generate_random_beast", "generate_random_pirate", "generate_random_murloc", "generate_small_dragon"}:
            group = ("random_dragon_max_cost", amount) if kind == "generate_small_dragon" else (
                kind.removeprefix("generate_"), 0
            )
            pool = self.summon_pools.get(group, ())
            if pool and len(player.hand) < self.hand_limit:
                player.hand.append(self.rng.choice(pool))
            return None
        if kind == "generate_rewind_card":
            pool = self.summon_pools.get(REWIND_POOL, ())
            if pool and len(player.hand) < self.hand_limit:
                player.hand.append(self.rng.choice(pool))
            return None
        if kind == "discover_rewind_card":
            pool = [key for key in self.summon_pools.get(REWIND_POOL, ())
                    if self.cards[key].collection_classes - {"NEUTRAL"}]
            if pool:
                options = tuple(self.rng.sample(pool, min(3, len(pool))))
                self.choice = DiscoverChoice(actor, (), offered_cards=options)
            return None
        if kind in {"generate_discounted_minion", "generate_random_minions"}:
            pool = self.summon_pools.get(RANDOM_MINION_POOL, ())
            if pool:
                count = amount if kind == "generate_random_minions" else 1
                for _ in range(min(count, self.hand_limit - len(player.hand))):
                    key = self.rng.choice(pool)
                    if kind == "generate_discounted_minion":
                        key = self._variant(key, cost=max(0, self.cards[key].cost - amount))
                    player.hand.append(key)
            return None
        if kind == "equip_random_weapons_buff":
            pool = self.summon_pools.get(RANDOM_WEAPON_POOL, ())
            if pool:
                for seat in (actor, 1 - actor):
                    self._equip_weapon(seat, self.rng.choice(pool))
                if player.weapon_card:
                    player.weapon_attack += amount
                    player.durability += amount
            return None
        if kind == "generate_class_spells":
            pool = [key for key in self.summon_pools.get(CLASS_SPELL_POOL, ())
                    if player.crest in self.cards[key].collection_classes]
            if pool:
                for _ in range(min(amount, self.hand_limit - len(player.hand))):
                    player.hand.append(self.rng.choice(pool))
            return None
        if kind == "illidari_studies":
            pool = self.summon_pools.get(("outcast", 0), ())
            if pool:
                options = tuple(self.rng.sample(pool, min(3, len(pool))))
                self.choice = DiscoverChoice(actor, (), offered_cards=options)
            player.next_outcast_discount += amount
            return None
        if kind in {"informant_discover", "discover_spell_to_top", "qonzu_discover", "madness_discover",
                    "skeleton_key", "archaedas_discover"}:
            crest = token or player.crest
            pool = [key for key in self.summon_pools.get(CLASS_SPELL_POOL, ())
                    if crest in self.cards[key].collection_classes
                    and (kind != "madness_discover" or self.cards[key].cost == amount)]
            if pool:
                options = tuple(self.rng.sample(pool, min(3, len(pool))))
                if kind == "madness_discover":
                    options = tuple(self._variant(key, free_on_turn=self.turn) for key in options)
                refreshable = kind == "skeleton_key"
                if refreshable:
                    key = "duel_skeleton_key_refresh"
                    self.cards.setdefault(key, DuelCard(
                        "Actualiser", 0, "20 % de chances de subir 5 dégâts.", effect="catalog_spell",
                    ))
                    options += (key,)
                top = kind == "discover_spell_to_top"
                self.choice = DiscoverChoice(actor, (), offered_cards=options, put_on_top=top,
                                             discount=amount if top else 0, qonzu_discovery=kind == "qonzu_discover",
                                             archaedas_discovery=kind == "archaedas_discover",
                                             refreshable_spells=refreshable)
            return None
        if kind == "discover_sands_spell":
            pool = [key for key in self.summon_pools.get(CLASS_SPELL_POOL, ())
                    if not amount or player.crest in self.cards[key].collection_classes]
            if pool:
                options = tuple(self.rng.sample(pool, min(3, len(pool))))
                self.choice = DiscoverChoice(actor, (), offered_cards=options)
            return None
        if kind in {"discover_spell_at_cost", "discover_spell_class", "discover_spell_max_cost", "discover_nature_spell"}:
            group = Spell(kind, amount, token=token).summon_pool
            pool = self.summon_pools.get(group, ())
            if kind == "discover_nature_spell":
                eligible = tuple(key for key in pool if self.cards[key].collection_classes & {player.crest, "NEUTRAL"})
                pool = eligible or tuple(key for key in pool if "DRUID" in self.cards[key].collection_classes)
            if pool:
                options = tuple(self.rng.sample(pool, min(3, len(pool))))
                self.choice = DiscoverChoice(actor, (), offered_cards=options, discount=extra)
            return None
        if kind == "discover_past_arcane":
            pool = self.summon_pools.get(("past_arcane_spell", 0), ())
            if amount and pool:
                options = tuple(self.rng.sample(pool, min(3, len(pool))))
                next_discovery = Spell(kind, amount - 1, extra=extra) if amount > 1 else None
                self.choice = DiscoverChoice(actor, (), offered_cards=options, discount=extra,
                                             next_discovery=next_discovery)
            return None
        if kind == "generate_holy_spells_heal":
            pool = self.summon_pools.get(HOLY_SPELL_POOL, ())
            if pool:
                for _ in range(min(amount, self.hand_limit - len(player.hand))):
                    key = self.rng.choice(pool)
                    player.hand.append(key)
                    self._heal_hero(player, self._mana_cost(actor, self.cards[key]))
            return None
        if kind == "cast_nature_spells":
            pool = self.summon_pools.get(NATURE_SPELL_POOL, ())
            if pool:
                for _ in range(amount):
                    if any(side.resolve <= 0 for side in self.players):
                        break
                    self._cast_automatically(actor, self.rng.choice(pool))
                    self._resolve_deaths()
            return None
        if kind == "generate_legendary_copies":
            pool = self.summon_pools.get(LEGENDARY_MINION_POOL, ())
            if pool:
                for _ in range(min(amount, self.hand_limit - len(player.hand))):
                    key = self.rng.choice(pool)
                    original = self.cards[key]
                    player.hand.append(self._variant(key, cost=1, attack=1, health=1,
                                                     printed_stats=original.printed_stats
                                                     or (original.attack, original.health)))
            return None
        if targets:
            if selected is None:
                selected = self._validate_spell_target(actor, kind, targets, target, respect_elusive=respect_elusive)
            if kind == "trigger_friendly_deathrattle":
                self._trigger_deathrattle(actor, selected)
                return None
            if kind == "set_hero_health":
                selected.resolve = min(amount, selected.max_health)
                return None
            if kind == "heal_ally_or_damage_enemy":
                if isinstance(selected, DuelPlayer):
                    if selected is player:
                        self._heal_hero(player, amount)
                    else:
                        self._damage_hero(enemy, amount)
                elif any(unit is selected for unit in player.board):
                    self._heal_unit(selected, amount)
                else:
                    self._damage_unit(selected, amount, nature_caster=nature_caster)
                return None
            if kind == "holy_embrace":
                self._spell(actor, "heal", amount, targets, target, selected=selected)
                if len(player.hand) < self.hand_limit:
                    player.hand.append(DARK_EMBRACE)
                return None
            if kind == "damage_and_discount_next_beast":
                self._damage_unit(selected, amount, nature_caster=nature_caster)
                player.next_beast_discount += extra
                return None
            if kind == "herald_sinestra_damage":
                self._herald(player, "herald_sinestra", 0)
                if isinstance(selected, DuelPlayer):
                    self._damage_hero(selected, amount)
                else:
                    self._damage_unit(selected, amount, nature_caster=nature_caster)
                return None
            if kind == "damage_shuffle_class_spell":
                group = Spell(kind, amount, token=token).summon_pool
                pool = tuple(key for key in self.summon_pools.get(group, ())
                             if self.cards[key].name != self.cards[source_card].name)
                for _ in range(extra):
                    if isinstance(selected, DuelPlayer):
                        if selected.resolve > 0:
                            self._damage_hero(selected, amount)
                    elif selected.health > 0:
                        self._damage_unit(selected, amount, nature_caster=nature_caster)
                    if pool:
                        player.deck.insert(self.rng.randrange(len(player.deck) + 1), self.rng.choice(pool))
                    if any(side.resolve <= 0 for side in self.players):
                        break
                return None
            if kind == "damage_unit_and_neighbors":
                board = player.board if isinstance(target, str) else enemy.board
                slot = next(index for index, unit in enumerate(board) if unit is selected)
                for unit in board[max(0, slot - 1):slot + 2]:
                    self._damage_unit(unit, amount, nature_caster=nature_caster)
                return None
            if kind == "shadowflame_suffusion":
                if isinstance(selected, DuelPlayer):
                    self._damage_hero(selected, amount)
                else:
                    self._damage_unit(selected, amount, nature_caster=nature_caster)
                if all(side.resolve > 0 for side in self.players):
                    self._offer_dark_gift(actor, external_pool=self.summon_pools.get(("warrior_dark_gift", 0), ()))
                return None
            if kind in {"honorable_kill_discount_spells", "overkill_arcane_remnant"}:
                if isinstance(selected, DuelPlayer):
                    self._damage_hero(selected, amount)
                    return None
                previous_health = selected.health
                dealt = self._damage_unit(selected, amount, nature_caster=nature_caster)
                if kind == "honorable_kill_discount_spells" and actor == self.active and dealt == previous_health:
                    for slot, key in enumerate(player.hand):
                        card = self.cards[key]
                        if card.is_spell and card.cost:
                            self._replace_hand_card(player, slot, self._variant(key, cost=max(0, card.cost - extra)))
                if (kind == "overkill_arcane_remnant" and dealt > previous_health
                        and len(player.board) + len(player.locations) < self.board_limit):
                    key = "DED_517t"
                    self.cards.setdefault(key, DuelCard(
                        "Vestige arcanique", 1, "", 1, 1, minion_types=frozenset({"ELEMENTAL"}),
                    ))
                    stats = dealt - previous_health
                    self._summon(player, self._variant(key, attack=stats, health=stats))
                return None
            if kind in {"ebb_and_flow", "damage_and_armor", "damage_and_discover_spell", "damage_discover_class_spell"}:
                if isinstance(selected, DuelPlayer):
                    self._damage_hero(selected, amount)
                else:
                    self._damage_unit(selected, amount, nature_caster=nature_caster)
                if kind == "damage_and_armor":
                    self._gain_armor(player, extra)
                elif kind == "damage_and_discover_spell" and all(side.resolve > 0 for side in self.players):
                    self._spell(actor, "discover_sands_spell", 1, "", None)
                elif kind == "damage_discover_class_spell" and all(side.resolve > 0 for side in self.players):
                    if not extra or any(self.cards[key].minion_types & {"DRAGON", "ALL"} for key in player.hand):
                        self._spell(actor, "discover_spell_class", 0, "", None, token=token)
                return None
            if kind in {"damage_and_summon_hyena", "damage_and_summon_leech", "damage_and_summon_jade",
                        "damage_and_summon_token"}:
                if isinstance(selected, DuelPlayer):
                    self._damage_hero(selected, amount)
                else:
                    self._damage_unit(selected, amount, nature_caster=nature_caster)
                if kind == "damage_and_summon_jade":
                    self._summon_jade(player)
                    return None
                if not token:
                    token = "duel_rush_hyena" if kind == "damage_and_summon_hyena" else "EDR_810t"
                return self._spell(actor, "summon", 1, "", None, token=token)
            if kind == "damage_if_large_minion_draw":
                if isinstance(selected, DuelPlayer):
                    self._damage_hero(selected, amount)
                else:
                    self._damage_unit(selected, amount, nature_caster=nature_caster)
                if any(not self.cards[key].effect and self._mana_cost(actor, self.cards[key]) >= extra
                       for key in player.hand):
                    candidates = [index for index, key in enumerate(player.deck) if not self.cards[key].effect]
                    if candidates:
                        self._receive_drawn(player, player.deck.pop(self.rng.choice(candidates)))
                return None
            if isinstance(selected, DuelPlayer):
                recipient = selected
                if kind in {"damage", "damage_lifesteal"}:
                    dealt = self._damage_hero(recipient, amount)
                    if kind == "damage_lifesteal":
                        self._heal_hero(player, dealt)
                elif kind == "freeze":
                    self._freeze(recipient, recipient is player,
                                 recipient.hero_attacks < self._hero_attack_limit(recipient))
                else:
                    self._heal_hero(recipient, amount)
                return None
            unit = selected
            if kind == "return_own_minion":
                slot = next((index for index, ally in enumerate(player.board) if ally is unit), None)
                if slot is not None and len(player.hand) < self.hand_limit:
                    returned = player.board.pop(slot)
                    player.hand.append(returned.linked_hand_card or returned.card_id)
                    self._wake_minions_on_full_board(player)
                return None
            if kind == "heal":
                self._heal_unit(unit, amount)
            elif kind == "sinful_brand":
                unit.sinful_brands += ((1 - actor, amount),)
            elif kind == "void_blast":
                self._damage_unit(unit, amount, nature_caster=nature_caster)
                if unit.health <= 0 and len(player.hand) < self.hand_limit:
                    self.cards.setdefault("JAIL_732", DuelCard(
                        "Âme du Vide", 1, "Invoque un Démon aléatoire. Améliore vos futures âmes du Vide.",
                        effect="catalog_spell", spell=Spell("void_soul", 1), spell_school="SHADOW",
                        collection_classes=frozenset({"DEMONHUNTER"}),
                    ))
                    player.hand.append("JAIL_732")
            elif kind == "fumigation":
                types = self.cards[unit.card_id].minion_types
                self._damage_unit(unit, amount, nature_caster=nature_caster)
                for other in (*player.board, *enemy.board):
                    other_types = self.cards[other.card_id].minion_types
                    if other is not unit and types and other_types and (
                        types & other_types or "ALL" in types or "ALL" in other_types
                    ):
                        self._damage_unit(other, amount, nature_caster=nature_caster)
            elif kind == "earth_roar":
                unit.health = unit.max_health = amount
                if any(self.cards[key].minion_types & {"DRAGON", "ALL"} for key in player.hand):
                    slots = tuple(index for index, rival in enumerate(enemy.board)
                                  if rival is not unit and rival.health > 0 and self._targetable(rival, False, True))
                    if slots:
                        self.choice = DiscoverChoice(actor, (), earth_roar_slots=slots,
                                                     offered_cards=tuple(enemy.board[i].card_id for i in slots))
            elif kind in {"freeze", "freeze_draw"}:
                self._freeze(unit, isinstance(target, str), unit.ready)
                if kind == "freeze_draw":
                    self._draw(player)
            elif kind == "silence":
                self._silence(unit)
            elif kind == "steal_enemy_minion":
                self._take_control(player, enemy, unit)
            elif kind == "borrow_enemy_minion":
                self._take_control(player, enemy, unit)
                if unit.health > 0:
                    unit.return_control_to = 1 - actor
                    unit.attack_locked_turn = self.turn
            elif kind == "destroy_heal_hero":
                unit.health = 0
                self._heal_hero(player, amount)
            elif kind == "destroy_heal_hero_target_health":
                health = max(0, unit.health)
                unit.health = 0
                self._heal_hero(player, health)
            elif kind == "destroy" or (kind == "damage_or_destroy_if_armor" and player.last_armor_gain == self.turn):
                unit.health = 0
            elif kind == "set_stats":
                unit.attack = unit.health = unit.max_health = amount
            elif kind == "swap_stats":
                previous_attack, previous_health = unit.attack, unit.health
                unit.attack = previous_health
                unit.max_health = unit.health = previous_attack
            elif kind == "buff_attack":
                unit.attack += amount
            elif kind == "temporary_attack":
                unit.temporary_attack += amount
            elif kind == "buff_health":
                self._buff(unit, 0, amount)
            elif kind == "purifying_vines":
                if any(ally is unit for ally in player.board):
                    self._buff(unit, 0, amount)
                else:
                    unit.max_health = self._max_health(unit) - amount
                    unit.health = min(unit.health, unit.max_health)
            elif kind == "buff_unit":
                self._buff(unit, amount, extra)
                if token:
                    self._grant_bonus(unit, token)
            elif kind == "copy_target_minion":
                self._summon_unit_copy(player, unit)
            elif kind == "buff_health_draw":
                self._buff(unit, 0, amount)
                self._draw(player)
            elif kind == "heal_full_draw":
                unit.health = self._max_health(unit)
                self._draw(player)
            elif kind == "buff_taunt":
                self._buff(unit, 0, amount, taunt=True)
            elif kind == "buff_and_grant_reborn":
                self._buff(unit, amount, extra, taunt=True)
                unit.reborn = True
            elif kind == "damage_then_buff":
                self._damage_unit(unit, amount, nature_caster=nature_caster)
                if unit.health > 0:
                    unit.attack += extra
            elif kind == "grant_or_copy_reborn":
                if not unit.reborn:
                    unit.reborn = True
                elif len(player.board) + len(player.locations) < self.board_limit:
                    self.summon_order += 1
                    keywords = self._keywords(unit)
                    copied = replace(unit, order=self.summon_order, played_at=None, summoned=True, attacks=0, frozen_until=0,
                                     return_control_to=None,
                                     ready=bool({"CHARGE", "RUSH"} & keywords),
                                     used_abilities=set(unit.used_abilities), abilities_this_turn=0,
                                     devoured_minions=unit.devoured_minions.copy())
                    player.board.append(copied)
                    if self.cards[copied.card_id].minion_types & {"MURLOC", "ALL"}:
                        self._grow_for(player, "summon_murloc", exclude=copied)
                    self._grow_for(player, "summoned_minion", recipient=copied)
            else:
                previous_health = unit.health
                dealt = self._damage_unit(unit, amount, nature_caster=nature_caster)
                if kind == "damage_buff" and unit.health > 0:
                    unit.attack += 2
                if kind in {"damage_draw", "damage_draw_amount"}:
                    for _ in range(dealt if kind == "damage_draw_amount" else 1):
                        self._draw(player)
                elif kind == "damage_survives_draw" and unit.health > 0:
                    self._draw(player)
                elif kind == "damage_kill_draw" and unit.health <= 0:
                    self._draw(player)
                elif kind == "damage_lifesteal":
                    self._heal_hero(player, dealt)
                elif kind == "damage_unit_and_own_hero":
                    self._damage_hero(player, amount)
                elif kind == "torch_overkill" and dealt > previous_health and len(player.hand) < self.hand_limit:
                    original = self.cards[source_card]
                    remainder = dealt - previous_health
                    player.hand.append(self._variant(source_card, spell=replace(original.spell, amount=remainder),
                                                     description=f"Inflige {remainder} dégâts à un serviteur blessé. "
                                                                 "Revient en main avec l’excédent de dégâts."))
        elif target is not None:
            raise ValueError("Cette carte s’utilise sans cible.")
        elif kind in {"draw", "draw_temporary", "draw_for_each_school_discount"}:
            for _ in range(amount):
                self._draw(player, temporary=kind == "draw_temporary")
        elif kind == "lifesteal_all_minions":
            dealt = sum(self._damage_unit(unit, amount, nature_caster=nature_caster) for unit in (*player.board, *enemy.board))
            self._heal_hero(player, dealt)
        elif kind == "lifesteal_split_enemy_minions":
            for _ in range(amount):
                self._hit_random_enemy_minion(actor, 1, frozenset({"LIFESTEAL"}))
        elif kind == "draw_small_minions":
            for _ in range(amount):
                self._draw(player, minion_stats=2)
        elif kind == "draw_starting_and_added_spells":
            for added in (False, True):
                candidates = [index for index, key in enumerate(player.deck)
                              if self.cards[key].is_spell and self.cards[key].added_to_deck == added]
                if candidates:
                    self._receive_drawn(player, player.deck.pop(self.rng.choice(candidates)))
        elif kind == "draw_spells_until_full":
            while len(player.hand) < self.hand_limit and player.resolve > 0 and enemy.resolve > 0:
                slots = [slot for slot, key in enumerate(player.deck) if self.cards[key].is_spell]
                if not slots:
                    break
                self._receive_drawn(player, player.deck.pop(self.rng.choice(slots)))
        elif kind in {"sun_reckoning", "final_reckoning"}:
            amount_dealt = sum(self._damage_unit(unit, amount, nature_caster=nature_caster) for unit in enemy.board)
            if kind == "sun_reckoning":
                player.deck.insert(self.rng.randrange(len(player.deck) + 1), FINAL_RECKONING)
            else:
                self._heal_hero(player, amount_dealt)
        elif kind == "march_to_war":
            self._summon_soldier(player, amount)
        elif kind == "oathbinder_aura":
            player.oathbinder_auras.append(3)
        elif kind == "draw_and_summon_leeches":
            for _ in range(amount):
                self._draw(player)
            self._spell(actor, "summon", 2, "", None, token="EDR_810t")
        elif kind == "leech_health":
            bonus = sum(self.cards[unit.card_id].leech_bonus for unit in player.board
                        if unit.health > 0 and not unit.silenced and not unit.dormant_remaining)
            self._steal_lowest_health(actor, amount + bonus)
        elif kind == "ghuun_health":
            remaining = amount + player.blood_runes_played
            while remaining > 0:
                stolen = self._steal_lowest_health(actor, remaining)
                if not stolen:
                    break
                remaining -= stolen
        elif kind == "damage_all_per_minion":
            units = [unit for side in self.players for unit in side.board if unit.health > 0
                     and not unit.dormant_remaining]
            for unit in units:
                self._damage_unit(unit, amount + len(units), nature_caster=nature_caster)
        elif kind == "discount_and_choose_cthun":
            player.cthun_discount += amount
            self._offer_cthun(actor)
        elif kind == "schedule_cthun":
            player.cthun_rituals.append(amount)
        elif kind == "next_card_discount":
            player.next_card_discount += amount
        elif kind == "next_card_type_discount":
            card_type, _, mode = token.partition(":")
            previous = player.next_card_type_discounts.get(card_type)
            if previous and previous[0] == mode == "reduce":
                amount += previous[1]
            player.next_card_type_discounts[card_type] = (mode, amount)
        elif kind == "yshaarj_spawn":
            if len(player.board) + len(player.locations) < self.board_limit:
                key = self.rng.choice(self.summon_pools[("min_cost", amount)])
                self._summon(player, key)
                if len(player.hand) < self.hand_limit:
                    player.hand.append(self._variant(key))
        elif kind == "shuffle_doubled_minions":
            pool = self.summon_pools.get(("min_cost", amount), ())
            if pool:
                for _ in range(extra):
                    key = self.rng.choice(pool)
                    card = self.cards[key]
                    doubled = self._buff_card_stats(key, card.attack, card.health)
                    player.deck.insert(self.rng.randrange(len(player.deck) + 1), doubled)
        elif kind == "damage_own_hero":
            self._damage_hero(player, amount)
        elif kind == "heal_own_hero":
            self._heal_hero(player, amount)
        elif kind in {"destroy_random_enemy_minion", "silence_destroy_random"}:
            units = [unit for unit in enemy.board if unit.health > 0 and not unit.dormant_remaining]
            if units:
                unit = self.rng.choice(units)
                if kind == "silence_destroy_random":
                    self._silence(unit)
                unit.health = 0
        elif kind == "discard_both_random":
            self._discard_random_cards((player, enemy), 1)
        elif kind == "destroy_random_and_discard":
            units = [unit for unit in enemy.board if unit.health > 0 and not unit.dormant_remaining]
            for unit in self.rng.sample(units, min(amount, len(units))):
                unit.health = 0
            self._discard_random_cards((player,), extra)
        elif kind == "random_enemy_minion_damage":
            for _ in range(max(1, extra)):
                self._hit_random_enemy_minion(actor, amount)
        elif kind == "void_soul":
            cost = min(10, amount + player.void_soul_upgrades)
            group = Spell(kind, amount).summon_pool
            pool = tuple(key for key in self.summon_pools.get(group, ()) if self.cards[key].cost == cost)
            if pool and len(player.board) + len(player.locations) < self.board_limit:
                self._summon(player, self.rng.choice(pool))
            player.void_soul_upgrades += 1
        elif kind in {"relic_dimensions", "relic_extinction", "relic_phantasms"}:
            value = amount + player.relic_upgrades
            for _ in range(2):
                if kind == "relic_dimensions":
                    self._draw(player, discount=value)
                elif kind == "relic_extinction":
                    self._hit_random_enemy_minion(actor, value)
                    self._resolve_deaths()
                elif len(player.board) + len(player.locations) < self.board_limit:
                    self._summon(player, self._variant("duel_relic_spirit", attack=value, health=value))
            player.relic_upgrades += 1
        elif kind == "steal_random_enemy_minion":
            units = [unit for unit in enemy.board if unit.health > 0 and not unit.dormant_remaining]
            if units:
                self._take_control(player, enemy, self.rng.choice(units))
        elif kind == "damage_all_units_if_dragon":
            if any(self.cards[key].minion_types & {"DRAGON", "ALL"} for key in player.hand):
                self._spell(actor, "all_units", amount, "", None, source_card=source_card)
        elif kind in {"heal_both_heroes", "damage_both_heroes"}:
            for side in self.players:
                if kind == "heal_both_heroes":
                    self._heal_hero(side, amount)
                else:
                    self._damage_hero(side, amount)
        elif kind == "copy_enemy_deck_card":
            if enemy.deck and len(player.hand) < self.hand_limit:
                player.hand.append(self._variant(self.rng.choice(enemy.deck)))
        elif kind in {"add_flame_elemental", "add_arcane_missiles"}:
            if len(player.hand) < self.hand_limit:
                player.hand.append("UNG_809t1" if kind == "add_flame_elemental" else ARCANE_MISSILES)
        elif kind == "shuffle_acorns":
            for _ in range(amount):
                player.deck.insert(self.rng.randrange(len(player.deck) + 1), ACORN)
        elif kind == "draw_expensive_minion":
            slots = [slot for slot, key in enumerate(player.deck)
                     if not self.cards[key].effect and self.cards[key].cost >= amount]
            if slots:
                self._receive_drawn(player, player.deck.pop(self.rng.choice(slots)))
        elif kind == "draw_holy_and_shadow":
            for school in ("HOLY", "SHADOW"):
                slots = [slot for slot, key in enumerate(player.deck) if self.cards[key].spell_school == school]
                if slots:
                    self._receive_drawn(player, player.deck.pop(self.rng.choice(slots)))
        elif kind == "draw_highest_cost_minion":
            slots = [slot for slot, key in enumerate(player.deck) if not self.cards[key].effect]
            if slots:
                highest = max(self.cards[player.deck[slot]].cost for slot in slots)
                highest_slots = [slot for slot in slots if self.cards[player.deck[slot]].cost == highest]
                self._receive_drawn(player, player.deck.pop(self.rng.choice(highest_slots)))
        elif kind == "draw_discounted_dragons":
            for _ in range(amount):
                slots = [slot for slot, key in enumerate(player.deck)
                         if self.cards[key].minion_types & {"DRAGON", "ALL"}]
                if not slots:
                    break
                key = player.deck.pop(self.rng.choice(slots))
                self._receive_drawn(player, self._variant(key, cost=max(0, self.cards[key].cost - 1)))
        elif kind == "draw_buffed_minion":
            slots = [slot for slot, key in enumerate(player.deck) if not self.cards[key].effect]
            if slots:
                key = player.deck.pop(self.rng.choice(slots))
                card = self.cards[key]
                self._receive_drawn(player, self._variant(
                    key, attack=card.attack + amount, health=card.health + extra,
                    printed_stats=card.printed_stats or (card.attack, card.health),
                ))
        elif kind == "draw_copies_of_played_cards":
            for name in tuple(player.played_cards):
                slots = [slot for slot, key in enumerate(player.deck) if self.cards[key].name.casefold() == name]
                if slots:
                    self._receive_drawn(player, player.deck.pop(self.rng.choice(slots)))
        elif kind == "draw_discounted":
            self._draw(player, discount=amount)
        elif kind in {"draw_minion_by_attack", "arrival_old_gods", "draw_minion_buff_beasts", "draw_minions_buff_at_ten"}:
            for _ in range(amount if kind in {"arrival_old_gods", "draw_minions_buff_at_ten"} else 1):
                slots = [slot for slot, key in enumerate(player.deck) if not self.cards[key].effect
                         and (kind != "draw_minion_by_attack" or self.cards[key].attack == amount)]
                if not slots:
                    break
                key = player.deck.pop(self.rng.choice(slots))
                if kind == "draw_minions_buff_at_ten" and player.max_mana >= 10:
                    key = self._buff_card_stats(key, 3, 3)
                self._receive_drawn(player, key)
            if kind == "arrival_old_gods":
                charged = player.max_mana - player.overload_locked
                player.energy += min(5, max(0, charged - player.energy))
                player.minions_only = True
            elif kind == "draw_minion_buff_beasts":
                for slot, key in enumerate(player.hand):
                    if self.cards[key].minion_types & {"BEAST", "ALL"}:
                        self._replace_hand_card(player, slot, self._buff_card_stats(key, 2, 2))
        elif kind == "summon_rush_elementals":
            self._spell(actor, "summon", 2, "", None, token="duel_rush_elemental")
        elif kind == "summon_draw_rat":
            key = "duel_draw_rat"
            self.cards.setdefault(key, DuelCard(
                "Rat", 1, "Râle d’agonie. Pioche une carte.", 2, 1,
                deathrattle=Spell("draw", 1), minion_types=frozenset({"BEAST"}),
            ))
            self._spell(actor, "summon", 1, "", None, token=key)
        elif kind == "gain_corpses":
            player.corpses += amount
        elif kind == "copy_played_deathrattles":
            player.deathrattle_copy_effects += 1
        elif kind == "yogg_extra_turn":
            if not player.yogg_turn_used:
                player.yogg_turn_used = True
                self.extra_turn_pending = True
        elif kind == "yogg_double_spell":
            player.double_next_spell = True
        elif kind == "yogg_draw_spells":
            for _ in range(amount):
                slots = [slot for slot, key in enumerate(player.deck) if self.cards[key].is_spell]
                if not slots:
                    break
                self._receive_drawn(player, player.deck.pop(self.rng.choice(slots)))
        elif kind == "yogg_upgrade_spells":
            for slot, key in enumerate(player.hand):
                card = self.cards[key]
                if card.is_spell:
                    pool = self.summon_pools.get(("spell", card.cost + amount))
                    if pool:
                        player.hand[slot] = self._variant(self.rng.choice(pool), cost=card.cost)
        elif kind == "return_discards_for_health":
            space = self.hand_limit - len(player.hand)
            for key in player.discarded[:space]:
                player.hand.append(self._variant(key, pays_health=True, temporary=False))
        elif kind == "shuffle_both_hands":
            own_size = len(player.hand)
            combined = player.hand + enemy.hand
            self.rng.shuffle(combined)
            player.hand[:] = combined[:own_size]
            enemy.hand[:] = combined[own_size:]
        elif kind == "summon_demons_from_hand_and_deck":
            for zone in (player.hand, player.deck):
                if len(player.board) + len(player.locations) >= self.board_limit:
                    break
                slots = [slot for slot, key in enumerate(zone)
                         if not self.cards[key].effect and self.cards[key].minion_types & {"DEMON", "ALL"}]
                if slots:
                    self._summon(player, zone.pop(self.rng.choice(slots)))
        elif kind == "jar_hand_minions":
            jar = "TLC_841t"
            self.cards.setdefault(jar, DuelCard("Bocal de spécimen", 1, "Bocal vide.", 0, 1))
            for slot, key in enumerate(player.hand):
                minion = self.cards[key]
                if not minion.effect:
                    original = minion.art_id if minion.art_id in self.cards else key
                    player.hand[slot] = self._variant(
                        jar, deathrattle=Spell("summon", 1, token=original),
                        description=f"Râle d’agonie. Libère {minion.name}.",
                    )
        elif kind == "buff_random_hand_minion":
            slots = [slot for slot, key in enumerate(player.hand) if not self.cards[key].effect]
            if slots:
                slot = self.rng.choice(slots)
                key = player.hand[slot]
                card = self.cards[key]
                buffed = self._variant(
                    key, attack=card.attack + amount, health=card.health + extra,
                    printed_stats=card.printed_stats or (card.attack, card.health),
                )
                player.hand[slot] = buffed
                for unit in player.board:
                    if unit.linked_hand_card == key:
                        unit.linked_hand_card = buffed
        elif kind in {"buff_hand_and_deck_minions", "buff_minion_hand_attack", "buff_minion_hand"}:
            zones = (player.hand, player.deck) if kind == "buff_hand_and_deck_minions" else (player.hand,)
            health_bonus = amount if kind == "buff_hand_and_deck_minions" else extra
            for zone in zones:
                for slot, key in enumerate(zone):
                    card = self.cards[key]
                    if not card.effect:
                        buffed = self._variant(
                            key, attack=card.attack + amount,
                            health=card.health + health_bonus,
                            printed_stats=card.printed_stats or (card.attack, card.health),
                        )
                        zone[slot] = buffed
                        if zone is player.hand:
                            for unit in player.board:
                                if unit.linked_hand_card == key:
                                    unit.linked_hand_card = buffed
        elif kind == "copy_holy_spells":
            for key in tuple(player.deck):
                card = self.cards[key]
                if card.is_spell and card.spell_school == "HOLY":
                    copy = self._variant(key, cast_when_drawn=True, added_to_deck=True)
                    player.deck.insert(self.rng.randrange(len(player.deck) + 1), copy)
        elif kind == "ursol_aura":
            slots = [slot for slot, key in enumerate(player.hand) if self.cards[key].is_spell]
            if slots:
                costs = {slot: self._mana_cost(actor, self.cards[player.hand[slot]]) for slot in slots}
                highest = max(costs.values())
                slot = self.rng.choice([slot for slot, cost in costs.items() if cost == highest])
                player.spell_auras.append((player.hand.pop(slot), amount))
        elif kind in {"draw_low", "draw_high", "split_cost_draw"}:
            if kind == "split_cost_draw":
                for receiver, count, highest in ((player, amount, True), (enemy, extra, False)):
                    for _ in range(count):
                        if not player.deck or not receiver.resolve:
                            break
                        self._draw_by_cost(player, receiver, highest=highest)
            elif player.deck:
                self._draw_by_cost(player, player, highest=kind == "draw_high")
            else:
                self._draw(player)
        elif kind == "discount_dragons_in_hand":
            for slot, key in enumerate(player.hand):
                card = self.cards[key]
                if card.minion_types & {"DRAGON", "ALL"}:
                    player.hand[slot] = self._variant(key, cost=max(0, card.cost - amount))
        elif kind == "enemy_draw":
            for _ in range(amount):
                self._draw(enemy)
        elif kind == "discover_dark_gift":
            self._offer_dark_gift(actor)
        elif kind in {"discover_deck", "discover_temporary", "discover_deck_with_followup"}:
            temporary = kind == "discover_temporary"
            excluded_name = self.cards[source_card].name.casefold() if temporary and source_card else None
            self._offer_deck_discovery(actor, temporary=temporary, excluded_name=excluded_name,
                                       followup_on_play=kind == "discover_deck_with_followup")
        elif kind == "discover_at_remaining_mana":
            pool = self.summon_pools.get(("discover_any_card", 0), ())
            options = [key for key in pool if self.cards[key].cost == player.energy
                       and self.cards[key].collection_classes & {player.crest, "NEUTRAL"}]
            if options:
                self.choice = DiscoverChoice(actor, (), offered_cards=tuple(self.rng.sample(options, min(3, len(options)))))
        elif kind == "discover_instead_of_draw":
            player.start_draw_discover_discount = amount
        elif kind == "armor_to_golem":
            self._gain_armor(player, amount)
            player.armor_golem_due.append(self.turn + 4)
        elif kind == "give_bananas":
            for _ in range(2):
                if len(enemy.hand) < self.hand_limit:
                    enemy.hand.append(BANANA)
        elif kind == "undamaged_enemies":
            if enemy.resolve == enemy.max_health:
                self._damage_hero(enemy, amount)
            for unit in enemy.board:
                if unit.health == self._max_health(unit):
                    self._damage_unit(unit, amount, nature_caster=nature_caster)
        elif kind in HERALD_SOLDIERS or kind == "herald_colossal":
            self._herald(player, kind, amount)
        elif kind in {"summon_dreadseeds", "draw_and_summon_dreadseed"}:
            if kind == "draw_and_summon_dreadseed":
                self._draw(player)
            free_slots = self.board_limit - len(player.board) - len(player.locations)
            for _ in range(min(amount, free_slots)):
                self._summon(player, self.rng.choice(DREADSEEDS))
        elif kind == "aessina":
            if player.friendly_deaths >= 20:
                self._spell(actor, "split_enemy_damage", amount, "", None, source_card=source_card)
        elif kind == "random_daggers":
            for _ in range(extra):
                self._spell(actor, "random_enemy_damage", amount, "", None, source_card=source_card)
        elif kind == "random_distinct_enemies":
            candidates = [unit for unit in enemy.board if unit.health > 0 and not unit.dormant_remaining]
            if enemy.resolve > 0:
                candidates.append(enemy)
            for chosen in self.rng.sample(candidates, min(extra, len(candidates))):
                if isinstance(chosen, DuelPlayer):
                    self._damage_hero(chosen, amount)
                else:
                    self._damage_unit(chosen, amount, nature_caster=nature_caster)
        elif kind == "lowest_health_enemy_damage":
            for _ in range(extra):
                if enemy.resolve <= 0 or player.resolve <= 0:
                    break
                candidates = [(unit.health, unit) for unit in enemy.board
                              if unit.health > 0 and not unit.dormant_remaining]
                candidates.append((enemy.resolve, enemy))
                lowest = min(health for health, _ in candidates)
                chosen = self.rng.choice([target for health, target in candidates if health == lowest])
                if isinstance(chosen, DuelPlayer):
                    self._damage_hero(chosen, amount)
                else:
                    self._damage_unit(chosen, amount, nature_caster=nature_caster)
                self._resolve_deaths()
        elif kind in {"split_enemy_damage", "split_lifesteal_summon", "random_enemy_damage"}:
            pool = self.summon_pools.get(extra, ())
            if kind == "split_lifesteal_summon" and not pool:
                raise ValueError(f"Le groupe de serviteurs à {extra} cristaux est indisponible.")
            hit = amount if kind == "random_enemy_damage" else 1
            for _ in range(1 if kind == "random_enemy_damage" else amount):
                candidates: list[Unit | DuelPlayer] = [
                    unit for unit in enemy.board if unit.health > 0 and not unit.dormant_remaining
                ]
                if enemy.resolve > 0:
                    candidates.append(enemy)
                if not candidates:
                    break
                chosen = self.rng.choice(candidates)
                if isinstance(chosen, DuelPlayer):
                    dealt = self._damage_hero(chosen, hit)
                else:
                    dealt = self._damage_unit(chosen, hit, nature_caster=nature_caster)
                if kind == "split_lifesteal_summon":
                    self._heal_hero(player, dealt)
            if kind == "split_lifesteal_summon" and len(player.board) + len(player.locations) < self.board_limit:
                self._summon(player, self.rng.choice(pool))
        elif kind == "schedule_split_damage":
            player.next_turn_effects.append(ScheduledEffect(source_card, Spell("split_enemy_damage", amount)))
        elif kind == "schedule_sea_naga":
            player.next_turn_effects.append(ScheduledEffect(source_card, Spell("summon", 1, token="duel_sea_naga")))
        elif kind == "schedule_summons":
            player.next_turn_effects.append(ScheduledEffect(source_card, Spell("summon", amount, token=token)))
        elif kind == "overflowing_horn":
            free_slots = self.board_limit - len(player.board) - len(player.locations)
            for _ in range(min(amount, free_slots)):
                unit = self._summon(player, token)
                if extra:
                    unit.immune_when_attacking_turn = self.turn
        elif kind == "summon_bonus_murlocs":
            free_slots = self.board_limit - len(player.board) - len(player.locations)
            for _ in range(min(amount, free_slots)):
                unit = self._summon(player, token)
                self._grant_random_bonus(unit, on_own_turn=actor == self.active)
        elif kind == "summon_random_fel_beast":
            free_slots = self.board_limit - len(player.board) - len(player.locations)
            for _ in range(min(amount, free_slots)):
                self._summon(player, self.rng.choice(("TLC_446t2", "TLC_446t3", "TLC_446t4")))
        elif kind == "expendable_performers":
            free_slots = self.board_limit - len(player.board) - len(player.locations)
            orders = {self._summon(player, "duel_illidari").order for _ in range(min(amount, free_slots))}
            if orders:
                player.performer_groups.append((orders, amount))
        elif kind == "raging_felfiends":
            free_slots = self.board_limit - len(player.board) - len(player.locations)
            summons = [self._summon(player, "duel_raging_felfiend") for _ in range(min(amount, free_slots))]
            if not any(not self.cards[key].effect for key in player.deck):
                for demon in summons:
                    if enemy.resolve <= 0 or player.resolve <= 0:
                        break
                    if self._attack_weakest_enemy(actor, demon):
                        self._resolve_deaths()
        elif kind == "discount_hand_edges" and player.hand:
            for slot in sorted({0, len(player.hand) - 1}):
                key = player.hand[slot]
                self._replace_hand_card(player, slot, self._variant(key, cost=max(0, self.cards[key].cost - amount)))
        elif kind == "encirclement":
            self._spell(actor, "summon", extra, "", None, token=token)
            pool = self.summon_pools.get(amount, ())
            if pool and len(enemy.board) + len(enemy.locations) < self.board_limit:
                self._summon(enemy, self.rng.choice(pool))
        elif kind == "draw_for_friendly_deaths":
            for _ in range(player.friendly_deaths_this_turn):
                self._draw(player)
        elif kind == "resurrect_demons":
            free_slots = self.board_limit - len(player.board) - len(player.locations)
            for key in self.rng.sample(player.fallen_demons, min(amount, free_slots, len(player.fallen_demons))):
                stats = self.cards[key].printed_stats
                if stats:
                    key = self._variant(key, attack=stats[0], health=stats[1])
                self._summon(player, key)
        elif kind in {"armor", "armor_draw"}:
            self._gain_armor(player, amount)
            if kind == "armor_draw":
                self._draw(player)
        elif kind == "face":
            self._damage_hero(enemy, amount)
        elif kind == "restore":
            self._heal_hero(player, amount)
        elif kind == "ramp":
            gained = min(amount, self.mana_cap - player.max_mana)
            player.max_mana += gained
            player.energy = min(self.mana_cap, player.energy + gained)
        elif kind == "set_both_mana":
            for side in self.players:
                side.max_mana = min(self.mana_cap, amount)
                side.energy = min(side.energy, side.max_mana)
                side.overload_locked = min(side.overload_locked, side.max_mana)
        elif kind in {"hero_attack", "hero_attack_draw"}:
            player.bonus_attack += amount
            if kind == "hero_attack_draw":
                self._draw(player)
        elif kind == "enduring_legacy":
            player.bonus_attack += amount
            if not any(not self.cards[key].effect for key in player.deck):
                slots = [slot for slot, key in enumerate(player.hand) if not self.cards[key].effect]
                if slots:
                    slot = self.rng.choice(slots)
                    key = player.hand[slot]
                    self._replace_hand_card(player, slot, self._buff_card_stats(key, extra, 0))
        elif kind == "hero_attack_three_turns":
            player.bonus_attack += amount
            player.scheduled_hero_attack.append((amount, 2))
        elif kind == "grant_nature_whelps":
            player.nature_whelp_triggers += 1
        elif kind == "grant_hero_resurrection":
            player.resurrection_corpse_limit = amount
        elif kind == "unlock_sorry":
            player.can_say_sorry = True
        elif kind == "refresh_mana":
            available_max = player.max_mana - player.overload_locked
            player.energy += min(amount, max(0, available_max - player.energy))
        elif kind == "next_spell_discount":
            player.next_spell_discount += amount
        elif kind == "resistance_aura":
            enemy.spell_taxes.append((amount, 2))
        elif kind == "next_enemy_spell_tax":
            enemy.next_turn_spell_tax += amount
        elif kind == "acceleration_aura":
            player.acceleration_auras.append(self.turn + 2 * amount)
        elif kind == "chronological_aura":
            player.chronological_auras.append(amount)
        elif kind in {"summon", "summon_on_enemy_turn"}:
            if kind == "summon_on_enemy_turn" and self.active == actor:
                return None
            if token == "duel_defias_bandit":
                self.cards.setdefault(token, DuelCard("Bandit défias", 1, "", 2, 1))
            for _ in range(min(amount, self.board_limit - len(player.board) - len(player.locations))):
                self._summon(player, token)
        elif kind == "fill_whelps":
            self._spell(actor, "summon", self.board_limit, "", None, token="EX1_116t")
        elif kind == "summon_timeless_chest":
            if len(enemy.board) + len(enemy.locations) < self.board_limit:
                self._summon(enemy, "TIME_713t")
        elif kind == "summon_dragons_for_ysondre_deaths":
            pool = self.summon_pools.get(DRAGON_POOL, ())
            if pool:
                free_slots = self.board_limit - len(player.board) - len(player.locations)
                for _ in range(min(self.ysondre_deaths, free_slots)):
                    self._summon(player, self.rng.choice(pool))
        elif kind == "fill_enemy_hand_coins":
            enemy.hand.extend([COIN] * (self.hand_limit - len(enemy.hand)))
        elif kind == "summon_list":
            free_slots = self.board_limit - len(player.board) - len(player.locations)
            for key in summon_cards[:max(0, free_slots)]:
                self._summon(player, key)
        elif kind == "summon_mana_budget":
            self._summon_mana_budget(player, amount)
        elif kind == "summon_bonus_shades":
            free_slots = self.board_limit - len(player.board) - len(player.locations)
            for _ in range(min(amount, free_slots)):
                unit = self._summon(player, token)
                for _ in range(extra):
                    self._grant_random_bonus(unit, on_own_turn=actor == self.active)
        elif kind in {"summon_jade", "summon_jade_taunt", "summon_jade_ramp"}:
            self._summon_jade(player, taunt=kind == "summon_jade_taunt")
            if kind == "summon_jade_ramp":
                player.max_mana = min(self.mana_cap, player.max_mana + 1)
        elif kind == "shuffle_jade_idols":
            key = source_card or token
            for _ in range(amount):
                copy = self._variant(key, added_to_deck=True)
                player.deck.insert(self.rng.randrange(len(player.deck) + 1), copy)
        elif kind == "heal_and_summon_random":
            self._heal_hero(player, amount)
            pool = self.summon_pools.get(extra, ())
            if pool and len(player.board) + len(player.locations) < self.board_limit:
                self._summon(player, self.rng.choice(pool))
        elif kind == "summon_random_legendary":
            pool = self.summon_pools.get(LEGENDARY_MINION_POOL, ())
            if pool:
                free_slots = self.board_limit - len(player.board) - len(player.locations)
                for _ in range(min(amount or 1, free_slots)):
                    self._summon(player, self.rng.choice(pool))
        elif kind == "generate_legendary_minion":
            pool = self.summon_pools.get(LEGENDARY_MINION_POOL, ())
            if pool and len(player.hand) < self.hand_limit:
                key = self.rng.choice(pool)
                player.hand.append(self._variant(key, cost=max(0, self.cards[key].cost - amount)) if amount else key)
        elif kind == "generate_random_weapon":
            pool = self.summon_pools.get(RANDOM_WEAPON_POOL, ())
            if pool and len(player.hand) < self.hand_limit:
                player.hand.append(self.rng.choice(pool))
        elif kind == "shuffle_token_into_deck":
            if token == "duel_carnassa_brood":
                self.cards.setdefault(token, DuelCard(
                    "Progéniture de Carnassa", 1, "Cri de guerre · Vous piochez une carte.", 3, 2,
                    battlecry=Spell("draw", 1), minion_types=frozenset({"BEAST"}),
                ))
            for _ in range(amount):
                player.deck.insert(self.rng.randrange(len(player.deck) + 1), token)
        elif kind == "blight_damage":
            self._damage_hero(player, amount)
        elif kind in {"generate_minion_at_cost", "generate_spell_at_cost"}:
            group = amount if kind == "generate_minion_at_cost" else ("random_spell_cost", amount)
            pool = self.summon_pools.get(group, ())
            if pool and len(player.hand) < self.hand_limit:
                player.hand.append(self.rng.choice(pool))
        elif kind == "generate_temporary_minions_at_cost":
            pool = self.summon_pools.get(amount, ())
            if pool:
                for _ in range(min(extra, self.hand_limit - len(player.hand))):
                    player.hand.append(self._variant(self.rng.choice(pool), temporary=True))
        elif kind in {"summon_past_minion", "generate_past_minion", "generate_past_legendary"}:
            category = "past_legendary" if kind == "generate_past_legendary" else "past_minion"
            pool = self.summon_pools.get((category, amount), ())
            if pool:
                if kind == "summon_past_minion":
                    if len(player.board) + len(player.locations) < self.board_limit:
                        self._summon(player, self.rng.choice(pool))
                elif len(player.hand) < self.hand_limit:
                    player.hand.append(self.rng.choice(pool))
        elif kind == "bygone_echoes":
            pool = self.summon_pools.get(amount, ())
            if pool and len(player.board) + len(player.locations) < self.board_limit:
                self._summon(player, self.rng.choice(pool))
            if extra and player.corpses >= extra:
                player.corpses -= extra
                if pool and len(player.board) + len(player.locations) < self.board_limit:
                    self._summon(player, self.rng.choice(pool))
        elif kind == "summon_two_random_minions":
            pool = self.summon_pools.get(amount, ())
            if pool:
                for _ in range(min(2, self.board_limit - len(player.board) - len(player.locations))):
                    self._summon(player, self.rng.choice(pool))
        elif kind == "summon_random_deathrattle":
            pool = self.summon_pools.get(("deathrattle_cost", amount), ())
            if pool and len(player.board) + len(player.locations) < self.board_limit:
                self._summon(player, self.rng.choice(pool))
        elif kind == "summon_random_dormant":
            pool = self.summon_pools.get(amount, ())
            if pool and len(player.board) + len(player.locations) < self.board_limit:
                self._summon(player, self.rng.choice(pool), dormant_turns=extra)
        elif kind == "summon_beast_forced_attack":
            pool = self.summon_pools.get(("beast_cost", amount), ())
            free_slots = self.board_limit - len(player.board) - len(player.locations)
            summoned = [self._summon(player, self.rng.choice(pool))
                        for _ in range(min(extra or 1, free_slots))] if pool else []
            motion = None
            for unit in summoned:
                if unit.health > 0 and not unit.dormant_remaining and self._unit_attack(actor, unit):
                    targets: list[int | str] = [slot for slot, rival in enumerate(enemy.board)
                                                if rival.health > 0 and self._targetable(rival, False, False)]
                    if enemy.resolve > 0 and not enemy.hero_immune:
                        targets.append(HERO_TARGET)
                    slot = next((slot for slot, ally in enumerate(player.board) if ally is unit), None)
                    if targets and slot is not None:
                        strike = self._strike(actor, slot, self.rng.choice(targets), forced=True)
                        motion = motion or strike
            return motion
        elif kind == "summon_hand_size_demon_and_fight":
            if len(player.board) + len(player.locations) < self.board_limit:
                size = len(player.hand)
                demon = self._variant(token, attack=size, health=size)
                unit = self._summon(player, demon)
                targets = [slot for slot, rival in enumerate(enemy.board)
                           if rival.health > 0 and not rival.dormant_remaining and "IMMUNE" not in self._keywords(rival)]
                if targets and unit.health > 0 and self._unit_attack(actor, unit) > 0:
                    slot = next(slot for slot, ally in enumerate(player.board) if ally is unit)
                    return self._strike(actor, slot, self.rng.choice(targets), forced=True)
        elif kind in {"summon_taunt_from_deck", "summon_minion_from_deck_copy", "summon_from_deck"}:
            if len(player.board) + len(player.locations) < self.board_limit:
                taunt = kind == "summon_taunt_from_deck"
                slots = [slot for slot, key in enumerate(player.deck) if not self.cards[key].effect
                         and (not taunt or self.cards[key].guard)
                         and (kind != "summon_from_deck" or self.cards[key].cost <= amount)]
                if slots:
                    slot = self.rng.choice(slots)
                    if kind != "summon_minion_from_deck_copy":
                        key = player.deck.pop(slot)
                    else:
                        original = player.deck[slot]
                        card = self.cards[original]
                        key = self._variant(original, attack=2, health=2,
                                            printed_stats=card.printed_stats or (card.attack, card.health))
                    self._summon(player, key)
        elif kind in {"summon_random_taunt", "fill_enemy_board_random"}:
            is_taunt = kind == "summon_random_taunt"
            recipient = player if is_taunt else enemy
            free_slots = self.board_limit - len(recipient.board) - len(recipient.locations)
            pool = self.summon_pools[("taunt", amount) if is_taunt else amount]
            for _ in range(min(1, free_slots) if is_taunt else free_slots):
                if len(recipient.board) + len(recipient.locations) >= self.board_limit:
                    break
                self._summon(recipient, self.rng.choice(pool))
        elif kind == "raise_footmen":
            raised = min(amount, player.corpses, self.board_limit - len(player.board) - len(player.locations))
            player.corpses -= raised
            for _ in range(raised):
                self._summon(player, "duel_risen_footman")
        elif kind == "summon_deathrattles_to_fight":
            fighters = []
            for _ in range(min(2, self.board_limit - len(player.board) - len(player.locations))):
                slots = [slot for slot, key in enumerate(player.deck)
                         if not self.cards[key].effect and self.cards[key].deathrattle]
                if slots:
                    fighters.append(self._summon(player, player.deck.pop(self.rng.choice(slots))))
            if len(fighters) == 2 and not any(unit.dormant_remaining for unit in fighters):
                left, right = fighters
                left.stealth = False
                left_attack, right_attack = self._unit_attack(actor, left), self._unit_attack(actor, right)
                for source, target, attack in ((left, right, left_attack), (right, left, right_attack)):
                    dealt = self._damage_unit(target, attack, nature_caster=nature_caster)
                    keywords = self._keywords(source)
                    if dealt and "POISONOUS" in keywords:
                        target.health = 0
                    if "LIFESTEAL" in keywords:
                        self._heal_hero(player, dealt)
                self._after_minion_attacks_minion(actor, left, right, left_attack, player.board)
        elif kind in {"buff_team", "buff_team_taunt"}:
            for unit in player.board:
                if not unit.dormant_remaining:
                    self._buff(unit, amount, extra, taunt=kind == "buff_team_taunt")
        elif kind == "heal_team":
            self._heal_hero(player, amount)
            for unit in player.board:
                if not unit.dormant_remaining:
                    self._heal_unit(unit, amount)
        elif kind in {"silence_enemy", "silence_enemy_draw"}:
            for unit in enemy.board:
                if not unit.dormant_remaining:
                    self._silence(unit)
            if kind == "silence_enemy_draw":
                self._draw(player)
        elif kind == "resurrect_reborn_attack":
            restored = []
            for key in player.reborn_history:
                if len(player.board) + len(player.locations) >= self.board_limit:
                    break
                restored.append(self._summon(player, key))
            for unit in restored:
                targets = [slot for slot, rival in enumerate(enemy.board)
                           if rival.health > 0 and not rival.dormant_remaining]
                if player.resolve <= 0 or enemy.resolve <= 0:
                    break
                if (targets and unit.health > 0 and not unit.dormant_remaining
                        and self._unit_attack(actor, unit)):
                    slot = next(slot for slot, ally in enumerate(player.board) if ally is unit)
                    self._strike(actor, slot, self.rng.choice(targets), forced=True)
                    self._resolve_deaths()
        elif kind == "slime_all_minions":
            for side in self.players:
                slimed = [unit for unit in side.board if unit.health > 0 and not unit.dormant_remaining]
                for unit in slimed:
                    unit.health = 0
                if len(side.hand) < self.hand_limit:
                    keys = tuple(unit.card_id for unit in slimed)
                    spell = Spell("resummon_slimed", 0, summon_cards=keys)
                    side.hand.append(self._variant(ECTOPLASM, spell=spell))
        elif kind == "resummon_slimed":
            for key in summon_cards:
                if len(player.board) + len(player.locations) >= self.board_limit:
                    break
                self._summon(player, key)
        elif kind in {"destroy_all", "destroy_minions_locations", "destroy_high_attack"}:
            for seat, side in enumerate(self.players):
                for unit in side.board:
                    if not unit.dormant_remaining and (
                        kind != "destroy_high_attack" or self._unit_attack(seat, unit) >= amount
                    ):
                        unit.health = 0
                if kind == "destroy_minions_locations":
                    side.locations.clear()
        elif kind == "broxigar_last_stand":
            kills = 0
            for unit in (*player.board, *enemy.board):
                if self._damage_unit(unit, amount, nature_caster=nature_caster) and unit.health <= 0:
                    kills += 1
            for _ in range(kills):
                self._draw(player)
        elif kind == "flash_flood":
            first_deaths = []
            for _ in range(extra):
                rivals = [unit for unit in enemy.board if unit.health > 0 and not unit.dormant_remaining]
                for unit in rivals[:1] + (rivals[-1:] if len(rivals) > 1 else []):
                    self._damage_unit(unit, amount, nature_caster=nature_caster)
                deaths = self._resolve_deaths()
                if not first_deaths:
                    first_deaths = deaths
            return {"actor": actor, "deaths": first_deaths}
        elif kind == "double_all_units":
            first_deaths = []
            for hit in range(2):
                for unit in (*player.board, *enemy.board):
                    self._damage_unit(unit, amount, nature_caster=nature_caster)
                deaths = self._resolve_deaths()
                if hit == 0:
                    first_deaths = deaths
            return {"actor": actor, "deaths": first_deaths}
        elif kind in {"descending_board_damage", "defile", "corpse_explosion"}:
            limit = {"descending_board_damage": amount, "defile": 14, "corpse_explosion": 50}[kind]
            first_deaths = []
            for wave in range(limit):
                if kind == "corpse_explosion":
                    if not player.corpses:
                        break
                    player.corpses -= 1
                base_damage = amount - wave if kind == "descending_board_damage" else amount
                damage = base_damage + self._spell_damage(player)
                for unit in (*player.board, *enemy.board):
                    self._damage_unit(unit, damage, nature_caster=nature_caster)
                deaths = self._resolve_deaths()
                if not first_deaths:
                    first_deaths = deaths
                if player.resolve <= 0 or enemy.resolve <= 0:
                    break
                if kind == "defile" and not deaths:
                    break
                if kind == "corpse_explosion" and not any(
                    unit.health > 0 and not unit.dormant_remaining for unit in (*player.board, *enemy.board)
                ):
                    break
            return {"actor": actor, "deaths": first_deaths}
        elif kind == "set_all_health":
            for unit in (*player.board, *enemy.board):
                if not unit.dormant_remaining:
                    unit.health = unit.max_health = amount
        elif kind == "set_enemy_minion_health":
            for unit in enemy.board:
                if unit.health > 0 and not unit.dormant_remaining:
                    unit.health = unit.max_health = amount
        elif kind == "destroy_enemy_weapon":
            if enemy.durability:
                self._break_weapon(1 - actor)
        elif kind == "destroy_previously_played_enemies":
            previous = (1 - actor, enemy.last_finished_turn)
            for unit in enemy.board:
                if unit.played_at == previous and not unit.dormant_remaining:
                    unit.health = 0
        elif kind == "equip_ashbringer":
            self._equip_weapon(actor, "EX1_383t")
        elif kind == "destroy_enemy_permanent_types":
            candidates = [unit for unit in enemy.board if unit.health > 0 and not unit.dormant_remaining]
            if candidates:
                self.rng.choice(candidates).health = 0
            if enemy.locations:
                enemy.locations.pop(self.rng.randrange(len(enemy.locations)))
            if enemy.durability:
                self._break_weapon(1 - actor)
        elif kind == "enemy_summon_from_hand":
            candidates = [index for index, key in enumerate(enemy.hand) if not self.cards[key].effect]
            if candidates and len(enemy.board) + len(enemy.locations) < self.board_limit:
                slot = self.rng.choice(candidates)
                self._summon(enemy, enemy.hand.pop(slot))
        elif kind in {"enemy_board", "enemy_board_draw", "enemy_team", "all_characters", "all_units",
                      "enemy_team_if_aura"}:
            if kind == "enemy_team_if_aura" and not (
                player.acceleration_auras or player.chronological_auras or player.oathbinder_auras
                or player.spell_auras or enemy.spell_taxes
            ):
                return None
            if kind in {"enemy_team", "all_characters", "enemy_team_if_aura"}:
                self._damage_hero(enemy, amount)
            affected = [1 - actor]
            if kind == "all_characters":
                self._damage_hero(player, amount)
            if kind in {"all_units", "all_characters"}:
                affected.append(actor)
            for seat in affected:
                for unit in self.players[seat].board:
                    self._damage_unit(unit, amount, nature_caster=nature_caster)
            if kind == "enemy_board_draw":
                self._draw(player)
        return None

    def _draw_by_cost(self, owner: DuelPlayer, receiver: DuelPlayer, *, highest: bool) -> None:
        costs = [self.cards[key].cost for key in owner.deck]
        bound = max(costs) if highest else min(costs)
        slot = self.rng.choice([index for index, cost in enumerate(costs) if cost == bound])
        self._receive_drawn(receiver, owner.deck.pop(slot))

    def _offer_zombeast(self, actor: int, discount: int, *, first: str | None = None) -> None:
        group = ZOMBEAST_KEYWORD_POOL if first else ZOMBEAST_TEXT_POOL
        pool = self.summon_pools.get(group, ())
        if pool:
            options = tuple(self.rng.sample(pool, min(3, len(pool))))
            self.choice = DiscoverChoice(actor, (), offered_cards=options, discount=discount,
                                         building_zombeast=True, zombeast_first=first)

    def _offer_watfin_suspect(self, actor: int, unit: Unit, *, repeats: int = 0) -> None:
        hero = self.players[actor].crest
        pool = [key for key in self.summon_pools.get(WATFIN_DISCOVERY_POOL, ())
                if not self.cards[key].collection_classes or self.cards[key].collection_classes & {"NEUTRAL", hero}]
        if not pool:
            return
        offered = self.rng.sample(pool, min(3, len(pool)))
        slot = self.rng.randrange(len(offered))
        key = offered[slot]
        card = self.cards[key]
        variants = [{"attack": card.attack + 1}, {"health": card.health + 1}]
        if card.cost:
            variants.append({"cost": card.cost - 1})
        missing_types = [kind for kind in SUSPECT_MINION_TYPES if kind not in card.minion_types]
        if missing_types and "ALL" not in card.minion_types:
            variants.append({"minion_types": card.minion_types | {self.rng.choice(missing_types)}})
        other_names = [self.cards[candidate].name for candidate in pool if self.cards[candidate].name != card.name]
        if other_names:
            variants.append({"name": self.rng.choice(other_names)})
        offered[slot] = self._variant(key, **self.rng.choice(variants))
        self.choice = DiscoverChoice(actor, (), offered_cards=tuple(offered), source_unit=unit,
                                     suspect_slot=slot, repeats=repeats)

    def _offer_dragon_discovery(self, actor: int, *, repeats: int = 0) -> None:
        player = self.players[actor]
        if not any(self.cards[key].minion_types & {"DRAGON", "ALL"} for key in player.hand):
            return
        pool = [key for key in self.summon_pools.get(("discover_dragon", 0), ())
                if not self.cards[key].collection_classes
                or self.cards[key].collection_classes & {"NEUTRAL", player.crest}]
        if pool:
            options = tuple(self.rng.sample(pool, min(3, len(pool))))
            self.choice = DiscoverChoice(actor, (), offered_cards=options, dragon_discovery=True, repeats=repeats)

    def _offer_taka_beast(self, actor: int, unit: Unit, *, repeats: int = 0) -> None:
        pool = self.summon_pools.get(LEGENDARY_BEAST_POOL, ())
        if pool:
            options = tuple(self.rng.sample(pool, min(3, len(pool))))
            self.choice = DiscoverChoice(actor, (), offered_cards=options, source_unit=unit,
                                         imbue_taka=True, repeats=repeats)

    def _offer_deck_discovery(
        self, actor: int, *, temporary: bool = False, excluded_name: str | None = None, discount: int = 0,
        followup_on_play: bool = False,
    ) -> None:
        player = self.players[actor]
        candidates = {}
        for index in self.rng.sample(range(len(player.deck)), len(player.deck)):
            name = self.cards[player.deck[index]].name.casefold()
            if name == excluded_name:
                continue
            candidates.setdefault(name, index)
            if len(candidates) == 3:
                break
        if candidates:
            self.choice = DiscoverChoice(actor, tuple(candidates.values()), temporary, discount, bool(discount),
                                         followup_on_play=followup_on_play)

    def _offer_adaptation(self, actor: int, unit: Unit, count: int, *, options: tuple[int, ...] = ()) -> None:
        offered = []
        for index in options or self.rng.sample(range(len(ADAPTATIONS)), 3):
            name, _, _, _ = ADAPTATIONS[index]
            key = f"duel_adaptation:{index}"
            self.cards.setdefault(key, DuelCard(name, 0, "Adaptation", effect="catalog_spell"))
            offered.append(key)
        self.choice = DiscoverChoice(actor, (), offered_cards=tuple(offered), source_unit=unit,
                                     repeats=count - 1, adapting=True)

    def _crystal_core_card(self, player: DuelPlayer, key: str) -> str:
        card = self.cards[key]
        if card.effect or card.crystal_core_base:
            return key
        stats = player.crystal_core_stats
        return self._variant(key, attack=stats, health=stats, printed_stats=(stats, stats), crystal_core_base=True)

    def _refresh_crystal_core_zones(self, player: DuelPlayer) -> None:
        for slot, key in enumerate(player.hand):
            replacement = self._crystal_core_card(player, key)
            if replacement != key:
                self._replace_hand_card(player, slot, replacement)
        player.deck[:] = [self._crystal_core_card(player, key) for key in player.deck]

    def _offer_pocket_dimension(self, actor: int, seen: frozenset[str] = frozenset()) -> None:
        pool = self.summon_pools.get(("discover_spell_mage", 0), ())
        if pool:
            offered = tuple(self.rng.sample(pool, min(3, len(pool))))
            names = frozenset(self.cards[key].name.casefold() for key in offered)
            self.choice = DiscoverChoice(actor, (), offered_cards=offered,
                                         pocket_dimension_seen=(seen | names) if seen.isdisjoint(names) else frozenset())

    def _offer_dark_gift(
        self, actor: int, *, repeats: int = 0, beast_discount: int | None = None,
        external_pool: Collection[str] | None = None, copy_selected_card: bool = False,
        shuffle_unselected: bool = False,
    ) -> None:
        player = self.players[actor]
        slots = {}
        if external_pool is not None:
            keys = self.rng.sample(tuple(external_pool), min(3, len(external_pool)))
        elif beast_discount is None:
            for index in self.rng.sample(range(len(player.deck)), len(player.deck)):
                card = self.cards[player.deck[index]]
                if not card.effect:
                    slots.setdefault(card.name.casefold(), index)
                    if len(slots) == 3:
                        break
            keys = [player.deck[slot] for slot in slots.values()]
        else:
            pool = [key for key in self.summon_pools.get(BEAST_DISCOVERY_POOL, ())
                    if not self.cards[key].collection_classes
                    or self.cards[key].collection_classes & {"NEUTRAL", player.crest}]
            keys = self.rng.sample(pool, min(3, len(pool)))
        if not keys:
            return
        used = []
        offered = []
        for key in keys:
            card = self.cards[key]
            options = [gift for gift in DARK_GIFTS
                       if gift[0] not in used
                       and (gift[0] != "discount" or card.attack >= 3)
                       and (gift[0] != "battlecry" or card.battlecry)]
            gift, label, attack, health, *keywords = self.rng.choice(options)
            used.append(gift)
            offered.append(self._variant(
                key, attack=card.attack + attack, health=card.health + health,
                cost=max(0, card.cost - (beast_discount or 0) - (2 if gift == "discount" else 0)),
                keywords=card.keywords.union(keywords), guard=card.guard or "TAUNT" in keywords,
                printed_stats=card.printed_stats or (card.attack, card.health),
                dark_gift_copy=card.dark_gift_copy or gift == "copy",
                dark_gift_double_battlecry=card.dark_gift_double_battlecry or gift == "battlecry",
                dark_gift_full_reborn=card.dark_gift_full_reborn or gift == "reborn",
                dark_gift_label=label,
                description=f"{card.description}\nSombre don · {label}",
            ))
        self.choice = DiscoverChoice(actor, tuple(slots.values()), offered_cards=tuple(offered),
                                     gifts=tuple(used), repeats=repeats, beast_gifts=beast_discount is not None,
                                     discount=beast_discount or 0, copy_selected_card=copy_selected_card,
                                     shuffle_unselected_cards=tuple(keys) if shuffle_unselected else ())

    def _rotate_hand_bonus_effects(self, player: DuelPlayer) -> None:
        for slot, key in enumerate(player.hand):
            card = self.cards[key]
            if card.rotating_bonus_effects:
                new_effects = self.rng.sample(BONUS_KEYWORDS, 2)
                keywords = (card.keywords - card.rotating_bonus_effects).union(new_effects)
                labels = ", ".join(BONUS_KEYWORD_LABELS[effect] for effect in new_effects)
                rules = card.description.partition("\n")[2]
                self._replace_hand_card(player, slot, self._variant(
                    key, keywords=keywords, guard="TAUNT" in keywords,
                    rotating_bonus_effects=frozenset(new_effects), description=f"{labels}\n{rules}",
                ))

    def _validate_spell_target(
        self, actor: int, kind: str, targets: str, target: object, *, respect_elusive: bool,
    ) -> Unit | DuelPlayer | None:
        if not targets:
            if target is not None:
                raise ValueError("Cette carte s’utilise sans cible.")
            return None
        if target == HERO_TARGET and targets in {"any_character", "enemy_character", "any_hero"}:
            if respect_elusive and self._hero_is_elusive(self.players[1 - actor]):
                raise ValueError("Le héros adverse est insaisissable.")
            if self.players[1 - actor].hero_immune:
                raise ValueError("Le héros adverse est insensible.")
            return self.players[1 - actor]
        if target == OWN_HERO_TARGET and targets in {"any_character", "any_hero"}:
            if respect_elusive and self._hero_is_elusive(self.players[actor]):
                raise ValueError("Ton héros est insaisissable.")
            return self.players[actor]
        if targets == "any_hero":
            raise ValueError("Choisis un héros.")
        unit = self._target_unit(actor, targets, target, respect_elusive=respect_elusive)
        if kind == "damage_undamaged" and unit.health < self._max_health(unit):
            raise ValueError("Choisis un serviteur indemne.")
        if targets == "wounded_unit" and unit.health >= self._max_health(unit):
            raise ValueError("Choisis un serviteur blessé.")
        return unit

    def _target_unit(self, actor: int, targets: str, target: object, *, respect_elusive: bool) -> Unit:
        friendly = isinstance(target, str) and target.startswith("own:") and target[4:].isdecimal()
        if friendly and targets.startswith("enemy_"):
            raise ValueError("Choisis un personnage adverse.")
        if not friendly and targets.startswith("friendly_"):
            raise ValueError("Choisis un serviteur allié.")
        board = self.players[actor if friendly else 1 - actor].board
        index = self._index(int(target[4:]) if friendly else target, len(board), "Choisis une cible valide.")
        unit = board[index]
        if (tribe := TARGET_TRIBES.get(targets)) and not self.cards[unit.card_id].minion_types & {tribe, "ALL"}:
            raise ValueError("Choisis un serviteur allié du type indiqué.")
        if targets == "friendly_deathrattle" and not self._has_deathrattle(unit):
            raise ValueError("Choisis un serviteur allié avec Râle d’agonie.")
        if not self._targetable(unit, friendly, respect_elusive):
            raise ValueError("Cette unité ne peut pas être ciblée par cet effet.")
        return unit

    def _targetable(self, unit: Unit, friendly: bool, respect_elusive: bool) -> bool:
        keywords = self._keywords(unit)
        if unit.dormant_remaining or (not friendly and (unit.stealth or "IMMUNE" in keywords)):
            return False
        return not respect_elusive or "ELUSIVE" not in keywords

    def _keywords(self, unit: Unit) -> frozenset[str]:
        if unit.silenced:
            return frozenset()
        keywords = (self.cards[unit.card_id].keywords - unit.stolen_keywords) | unit.granted_keywords
        return keywords | {"IMMUNE"} if unit.immune_for_turn or unit.immune_on_turn == self.turn else keywords

    def _corrupt_shaladrassil(self, player: DuelPlayer, slots: tuple[int, ...]) -> dict[int, str]:
        previous = {}
        for slot in slots:
            key = player.hand[slot]
            card = self.cards[key]
            previous[slot] = key
            self._replace_hand_card(player, slot, self._variant(
                key, spell=replace(card.spell, amount=1), description="Vous obtenez les 5 cartes de Rêve corrompues.",
            ))
        return previous

    def _dream_cards(self, *, corrupted: bool) -> list[str]:
        if corrupted:
            cards = {
                "EDR_846t1": DuelCard("Cauchemar corrompu", 0, "Donne +5/+5 et Insensible pendant ce tour.",
                                     effect="catalog_spell", spell=Spell("nightmare_buff", 5, "any_unit", extra=1),
                                     spell_school="SHADOW"),
                "EDR_846t2": DuelCard("Rêve corrompu", 0, "Mélange un serviteur dans le deck de son propriétaire.",
                                     effect="catalog_spell", spell=Spell("dream_return_minion", 0, "any_unit", extra=1),
                                     spell_school="SHADOW"),
                "EDR_846t3": DuelCard("Sœur rieuse corrompue", 2, "Insaisissable. Votre héros est Insaisissable.",
                                     6, 10, keywords=frozenset({"ELUSIVE"}), grants_hero_elusive=True),
                "EDR_846t4": DuelCard("Réveil corrompu", 2, "Détruit Ysera. Inflige 5 dégâts aux adversaires.",
                                     effect="catalog_spell", spell=Spell("dream_awakening", 5, extra=1),
                                     spell_school="SHADOW"),
                "EDR_846t5": DuelCard("Drake corrompu", 4, "", 14, 12, minion_types=frozenset({"DRAGON"})),
            }
        else:
            cards = {
                "DREAM_01": DuelCard("Sœur rieuse", 2, "Insaisissable", 3, 5, keywords=frozenset({"ELUSIVE"})),
                "DREAM_02": DuelCard("Ysera s’éveille", 2, "Inflige 5 dégâts à tous les personnages sauf Ysera.",
                                     effect="catalog_spell", spell=Spell("dream_awakening", 5), spell_school="NATURE"),
                "DREAM_03": DuelCard("Drake émeraude", 4, "", 7, 6, minion_types=frozenset({"DRAGON"})),
                "DREAM_04": DuelCard("Rêve", 0, "Renvoie un serviteur dans la main de son propriétaire.",
                                     effect="catalog_spell", spell=Spell("dream_return_minion", 0, "any_unit"),
                                     spell_school="NATURE"),
                "DREAM_05": DuelCard("Cauchemar", 0, "Donne +5/+5. Détruit le serviteur au début de votre prochain tour.",
                                     effect="catalog_spell", spell=Spell("nightmare_buff", 5, "any_unit"),
                                     spell_school="SHADOW"),
            }
        for key, card in cards.items():
            self.cards.setdefault(key, card)
        return list(cards)

    def _hero_is_elusive(self, player: DuelPlayer) -> bool:
        return any(unit.health > 0 and not unit.silenced and not unit.dormant_remaining
                   and self.cards[unit.card_id].grants_hero_elusive for unit in player.board)

    def _polymorph(self, unit: Unit, key: str) -> Unit:
        if key == "AT_005t":
            token = DuelCard("Sanglier", 3, "Charge", 4, 2, keywords=frozenset({"CHARGE"}),
                             minion_types=frozenset({"BEAST"}))
        elif key == "TID_708t":
            token = DuelCard("Méduse", 1, "Dégâts des sorts : +2", 4, 1, spell_damage=2,
                             minion_types=frozenset({"BEAST"}))
        else:
            token = DuelCard("Mouton", 1, "", 1, 1, minion_types=frozenset({"BEAST"}))
        self.cards.setdefault(key, token)
        return self._transform_board_minion(unit, key)

    def _transform_board_minion(self, unit: Unit, key: str) -> Unit:
        token = self.cards[key]
        keywords = token.keywords
        for side in self.players:
            for slot, current in enumerate(side.board):
                if current is unit:
                    self.summon_order += 1
                    transformed = Unit(key, token.attack, token.health, order=self.summon_order,
                                       ready=bool({"CHARGE", "RUSH"} & keywords), summoned=True,
                                       shield="DIVINE_SHIELD" in keywords, stealth="STEALTH" in keywords,
                                       reborn="REBORN" in keywords, dormant_remaining=token.dormant_turns)
                    side.board[slot] = transformed
                    self._wake_minions_on_full_board(side)
                    return transformed
        return unit

    def _find_secret(self, player: DuelPlayer, kind: str) -> str | None:
        return next((key for key in player.secrets if self.cards[key].spell.kind == kind), None)

    def _reveal_secret(self, player: DuelPlayer, key: str) -> None:
        player.secrets.remove(key)
        self.history.append(f"{player.name} révèle {self.cards[key].name}.")

    def _resolve_after_play_secrets(self, actor: int) -> None:
        player, enemy = self.players[actor], self.players[1 - actor]
        while player.secret_play_events and self.choice is None and all(side.resolve > 0 for side in self.players):
            event = player.secret_play_events.pop(0)
            for key in tuple(enemy.secrets):
                effect = self.cards[key].spell
                has_room = len(enemy.board) + len(enemy.locations) < self.board_limit
                if isinstance(event, str):
                    if effect.kind == "secret_mana_bind" and len(enemy.hand) < self.hand_limit:
                        self._reveal_secret(enemy, key)
                        enemy.hand.append(self._variant(event, cost=0))
                    elif effect.kind == "secret_netherwind" and has_room:
                        pool = self.summon_pools.get(effect.amount, ())
                        if pool:
                            self._reveal_secret(enemy, key)
                            self._summon(enemy, self.rng.choice(pool))
                elif any(ally is event for ally in player.board) and not event.dormant_remaining:
                    if effect.kind == "secret_polymorph":
                        self._reveal_secret(enemy, key)
                        event = self._polymorph(event, "CS2_tk1")
                    elif effect.kind == "secret_mirror_entity" and has_room:
                        self._reveal_secret(enemy, key)
                        self._summon_unit_copy(enemy, event)
            self._resolve_deaths()

    def _steal_bonus_effects(self, unit: Unit, target: Unit) -> None:
        effects = self._keywords(target).intersection(BONUS_KEYWORDS) - {"DIVINE_SHIELD", "REBORN", "TAUNT"}
        if target.shield:
            effects |= {"DIVINE_SHIELD"}
        if target.reborn:
            effects |= {"REBORN"}
        if target.granted_taunt or (
            self.cards[target.card_id].guard and not target.silenced and "TAUNT" not in target.stolen_keywords
        ):
            effects |= {"TAUNT"}
        target.stolen_keywords |= effects
        target.granted_keywords -= effects
        unit.granted_keywords |= effects
        if "DIVINE_SHIELD" in effects:
            if target.shield:
                self._on_divine_shield_lost(target)
            target.shield, unit.shield = False, True
        if "REBORN" in effects:
            target.reborn, unit.reborn = False, True
        if "TAUNT" in effects:
            target.granted_taunt, unit.granted_taunt = False, True
        if "RUSH" in effects:
            if target.summoned and "CHARGE" not in self._keywords(target):
                target.ready = False
            if unit.summoned and not unit.attacks:
                unit.ready = True
        self._buff(unit, len(effects), len(effects))

    def _gain_armor(self, player: DuelPlayer, amount: int) -> None:
        if amount > 0:
            player.armor += amount
            player.last_armor_gain = self.turn
            self._grow_for(player, "gain_armor")
            actor = 0 if self.players[0] is player else 1
            for unit in tuple(player.board):
                if (unit.health > 0 and not unit.dormant_remaining and not unit.silenced
                        and self.cards[unit.card_id].grows_and_attacks_on_armor):
                    self._buff(unit, 2, 2)
                    self._force_attacks_against_random_enemies(actor, unit, 1)

    def _ignores_taunt(self, player: DuelPlayer) -> bool:
        return any(self.cards[unit.card_id].ignore_taunt and not unit.silenced and not unit.dormant_remaining
                   for unit in player.board if unit.health > 0)

    def _hero_attack(self, actor: int) -> int:
        player = self.players[actor]
        aura = sum(self.cards[unit.card_id].own_turn_hero_attack for unit in player.board
                   if not unit.silenced and not unit.dormant_remaining and unit.health > 0) if actor == self.active else 0
        return player.weapon_attack + player.bonus_attack + aura

    def _hero_attack_limit(self, player: DuelPlayer) -> int:
        return 2 if any(self.cards[unit.card_id].grants_hero_windfury
                        and not unit.silenced and not unit.dormant_remaining and unit.health > 0
                        for unit in player.board) else 1

    def _freeze(self, character: Unit | DuelPlayer, friendly: bool, can_attack: bool) -> None:
        if not character.frozen_until:
            character.frozen_until = self.turn + (0 if friendly and can_attack else 2 if friendly else 1)

    def _silence(self, unit: Unit) -> None:
        unit.sinful_brands = ()
        card = self.cards[unit.card_id]
        damage = max(0, self._max_health(unit) - unit.health)
        attack, health = card.printed_stats or (card.attack, card.health)
        if unit.shield:
            self._on_divine_shield_lost(unit)
        unit.health = max(0, health - damage)
        unit.attack, unit.max_health = attack, health
        unit.silenced = True
        unit.omen_damage_bonus = 0
        unit.granted_keywords = frozenset()
        unit.shield = unit.stealth = unit.reborn = unit.granted_taunt = False
        unit.temporary_attack = 0
        unit.immune_for_turn = False
        unit.immune_on_turn = -1
        unit.nightmare_destroy_for = set()
        unit.frozen_until = 0
        unit.ready = not unit.summoned and unit.attacks == 0

    def _buff(self, unit: Unit, attack: int, health: int, *, taunt: bool = False) -> None:
        unit.attack += attack
        unit.max_health = self._max_health(unit) + health
        unit.health += health
        unit.granted_taunt |= taunt

    def _max_health(self, unit: Unit) -> int:
        return unit.max_health if unit.max_health is not None else self.cards[unit.card_id].health

    def _unit_attack(self, owner: int, unit: Unit) -> int:
        attack = unit.attack + unit.temporary_attack
        if unit.dormant_remaining:
            return attack
        card = self.cards[unit.card_id]
        board = self.players[owner].board
        if card.minion_types & {"MURLOC", "ALL"}:
            attack += sum(self.cards[ally.card_id].murloc_attack_aura for ally in board
                          if ally is not unit and ally.health > 0 and not ally.silenced and not ally.dormant_remaining)
        slot = next((index for index, ally in enumerate(board) if ally is unit), None)
        if slot is not None:
            neighbors = board[max(0, slot - 1):slot] + board[slot + 1:slot + 2]
            attack += sum(self.cards[ally.card_id].adjacent_attack_bonus for ally in neighbors
                          if ally.health > 0 and not ally.silenced and not ally.dormant_remaining)
        if unit.silenced:
            return max(0, attack)
        attack += sum(self.cards[ally.card_id].other_minions_attack_aura for ally in board
                      if ally is not unit and ally.health > 0 and not ally.silenced
                      and not ally.dormant_remaining)
        return max(0, attack
                + (card.wounded_attack_bonus if unit.health < self._max_health(unit) else 0)
                + (card.enemy_turn_attack_bonus if owner != self.active else 0)
                + (card.equipped_attack_bonus if self.players[owner].durability else 0))

    def _after_minion_attacks_minion(
        self, actor: int, unit: Unit, defender: Unit, attack: int, defending_board: list[Unit],
    ) -> None:
        if unit.silenced:
            return
        card = self.cards[unit.card_id]
        if card.attacks_again_on_kill and defender.health <= 0 and unit.health > 0:
            unit.attacks = max(0, unit.attacks - 1)
            unit.ready = not unit.frozen_until
        if card.splashes_after_attack and defending_board is self.players[1 - actor].board:
            for other in defending_board:
                if other is not defender:
                    self._damage_unit(other, attack)
        if card.cleaves_adjacent:
            slot = next(index for index, rival in enumerate(defending_board) if rival is defender)
            for other in defending_board[max(0, slot - 1):slot + 2]:
                if other is not defender:
                    self._damage_unit(other, attack)
        if card.splits_attack_after_surviving and unit.health > 0:
            self._spell(actor, "split_enemy_damage", self._unit_attack(actor, unit), "", None)

    def _summon_unit_copy(self, player: DuelPlayer, unit: Unit) -> None:
        if len(player.board) + len(player.locations) >= self.board_limit:
            return
        copy = self._summon(player, unit.card_id)
        copy.attack, copy.health, copy.max_health = unit.attack, unit.health, unit.max_health
        copy.granted_keywords = unit.granted_keywords
        copy.stolen_keywords = unit.stolen_keywords
        copy.omen_damage_bonus = unit.omen_damage_bonus
        copy.ursoc_kills = unit.ursoc_kills
        copy.augur_marked_cards = unit.augur_marked_cards
        copy.nightmare_destroy_for = unit.nightmare_destroy_for.copy()
        copy.immune_on_turn = unit.immune_on_turn
        copy.shield, copy.reborn, copy.stealth = unit.shield, unit.reborn, unit.stealth
        copy.granted_taunt, copy.silenced = unit.granted_taunt, unit.silenced
        copy.granted_deathrattles = unit.granted_deathrattles
        copy.ready = bool(self._keywords(copy) & {"CHARGE", "RUSH"})

    def _heal_unit(self, unit: Unit, amount: int) -> None:
        unit.health = min(self._max_health(unit), unit.health + amount)

    def _heal_hero(self, player: DuelPlayer, amount: int) -> None:
        restored = min(amount, player.max_health - player.resolve)
        if restored > 0:
            player.resolve += restored
            player.last_heal_turn = self.turn

    def _hit_random_enemy_minion(self, actor: int, amount: int, keywords: frozenset[str] = frozenset()) -> None:
        rivals = [unit for unit in self.players[1 - actor].board if unit.health > 0 and not unit.dormant_remaining]
        if rivals:
            target = self.rng.choice(rivals)
            dealt = self._damage_unit(target, amount)
            if dealt and "POISONOUS" in keywords:
                target.health = 0
            if dealt and "LIFESTEAL" in keywords:
                self._heal_hero(self.players[actor], dealt)

    def _damage_unit(self, unit: Unit, amount: int, *, nature_caster: DuelPlayer | None = None) -> int:
        if unit.dormant_remaining or "IMMUNE" in self._keywords(unit):
            return 0
        if (amount > 0 and unit.health > 0 and nature_caster is not None and not unit.silenced
                and self.cards[unit.card_id].grows_from_own_nature_damage
                and any(ally is unit for ally in nature_caster.board)):
            self._buff(unit, 2, 1)
            return 0
        if unit.shield and amount > 0:
            unit.shield = False
            self._on_divine_shield_lost(unit)
            return 0
        if amount > 0 and not unit.silenced:
            amount += self.cards[unit.card_id].extra_damage_taken
        unit.health -= amount
        if amount > 0:
            for seat, player in enumerate(self.players):
                if not any(ally is unit for ally in player.board):
                    continue
                if not unit.silenced and self.cards[unit.card_id].destroys_random_enemy_on_damage:
                    self.pending_damage_effects.append((seat, None, None))
                if not unit.silenced:
                    self.pending_damage_effects.extend(
                        (seat, unit,
                         Spell(effect.kind, amount, effect.targets, effect.extra, effect.token)
                         if effect.kind == "reflect_damage_to_hero" else effect)
                        for event, effect in self.cards[unit.card_id].board_triggers if event == "take_damage"
                    )
                if any(rival.health > 0 and not rival.silenced and not rival.dormant_remaining
                       and self.cards[rival.card_id].destroys_damaged_enemies for rival in self.players[1 - seat].board):
                    self.pending_damage_effects.append((1 - seat, unit, None))
                break
            for seat, player in enumerate(self.players):
                for watcher in tuple(player.board):
                    if watcher.health <= 0 or watcher.silenced or watcher.dormant_remaining:
                        continue
                    for event, effect in self.cards[watcher.card_id].board_triggers:
                        if event == "any_minion_damaged":
                            self.pending_damage_effects.append((seat, watcher, effect))
            for seat, damage in unit.sinful_brands:
                self._damage_hero(self.players[seat], damage)
        return amount

    def _on_divine_shield_lost(self, unit: Unit) -> None:
        for owner in self.players:
            if not any(ally is unit for ally in owner.board):
                continue
            for watcher in tuple(owner.board):
                self._run_board_triggers(owner, watcher, "friendly_shield_lost", unit)
            return

    @staticmethod
    def _damage_hero(player: DuelPlayer, amount: int) -> int:
        if player.hero_immune:
            return 0
        blocked = min(amount, player.ward)
        player.ward -= blocked
        amount -= blocked
        if amount > 0:
            player.hero_hits_this_turn += 1
        armored = min(amount, player.armor)
        player.armor -= armored
        player.resolve = max(0, player.resolve - amount + armored)
        return amount

    def _steal_lowest_health(self, actor: int, amount: int) -> int:
        player, enemy = self.players[actor], self.players[1 - actor]
        candidates = [(unit.health, unit) for unit in enemy.board if unit.health > 0 and not unit.dormant_remaining]
        if enemy.resolve > 0:
            candidates.append((enemy.resolve, enemy))
        if not candidates or player.resolve <= 0:
            return 0
        lowest = min(health for health, _ in candidates)
        victim = self.rng.choice([target for health, target in candidates if health == lowest])
        stolen = min(amount, lowest)
        if isinstance(victim, DuelPlayer):
            victim.max_health -= stolen
            victim.resolve -= stolen
        else:
            victim.max_health = self._max_health(victim) - stolen
            victim.health -= stolen
        player.max_health += stolen
        player.resolve += stolen
        return stolen

    def _offer_health_to_steal(self, actor: int, source: Unit | None, amount: int, choices: int) -> None:
        if any(side.resolve <= 0 for side in self.players) or self.choice is not None:
            return
        board = self.players[1 - actor].board
        slots = tuple(slot for slot, rival in enumerate(board)
                      if rival.health > 0 and self._targetable(rival, False, False))
        if slots:
            self.choice = DiscoverChoice(actor, (), earth_roar_slots=slots, steal_health_amount=amount,
                                         offered_cards=tuple(board[slot].card_id for slot in slots),
                                         repeats=choices - 1, source_unit=source)

    def _has_edge_combat_bonus(self, actor: int, unit: Unit, *, right: bool = False) -> bool:
        board = [ally for ally in self.players[actor].board if ally.health > 0 and not ally.dormant_remaining]
        return bool(board and unit is board[-1 if right else 0] and any(
            not ally.silenced and self.cards[ally.card_id].grants_edge_combat_bonuses for ally in board
        ))

    def _attack_weakest_enemy(self, actor: int, unit: Unit) -> bool:
        player, enemy = self.players[actor], self.players[1 - actor]
        slot = next((index for index, ally in enumerate(player.board) if ally is unit), None)
        if slot is None or unit.health <= 0 or unit.dormant_remaining or not self._unit_attack(actor, unit):
            return False
        candidates = [(rival.health, index) for index, rival in enumerate(enemy.board)
                      if rival.health > 0 and self._targetable(rival, False, False)]
        if enemy.resolve > 0 and not enemy.hero_immune:
            candidates.append((enemy.resolve, HERO_TARGET))
        if not candidates:
            return False
        lowest = min(health for health, _ in candidates)
        target = self.rng.choice([target for health, target in candidates if health == lowest])
        self._strike(actor, slot, target, forced=True)
        return True

    def _force_enemy_minions_to_attack(self, actor: int, target: Unit) -> None:
        board, attackers = self.players[actor].board, self.players[1 - actor].board
        for unit in tuple(attackers):
            target_slot = next((slot for slot, ally in enumerate(board) if ally is target), None)
            if target_slot is None or target.health <= 0 or any(side.resolve <= 0 for side in self.players):
                break
            slot = next((slot for slot, attacker in enumerate(attackers) if attacker is unit), None)
            if slot is not None and unit.health > 0 and not unit.dormant_remaining and self._unit_attack(1 - actor, unit):
                self._strike(1 - actor, slot, target_slot, forced=True)
                self._resolve_deaths()

    def _force_attacks_against_random_enemies(
        self, actor: int, unit: Unit, count: int, *, include_hero: bool = False,
    ) -> None:
        player, enemy = self.players[actor], self.players[1 - actor]
        attacked_orders = set()
        for _ in range(count):
            slot = next((slot for slot, ally in enumerate(player.board) if ally is unit), None)
            if (slot is None or unit.health <= 0 or unit.dormant_remaining or not self._unit_attack(actor, unit)
                    or any(side.resolve <= 0 for side in self.players)):
                break
            targets = [slot for slot, rival in enumerate(enemy.board)
                       if rival.health > 0 and rival.order not in attacked_orders and self._targetable(rival, False, False)]
            if include_hero and not enemy.hero_immune:
                targets.append(HERO_TARGET)
            if not targets:
                break
            target = self.rng.choice(targets)
            if target != HERO_TARGET:
                attacked_orders.add(enemy.board[target].order)
            self._strike(actor, slot, target, forced=True)
            self._resolve_deaths()

    def _ursoc_attack_all(self, actor: int, unit: Unit) -> None:
        board = self.players[actor].board
        for seat in (actor, 1 - actor):
            targets = self.players[seat].board
            for rival in tuple(targets):
                source = next((slot for slot, ally in enumerate(board) if ally is unit), None)
                if (source is None or unit.health <= 0 or unit.dormant_remaining or not self._unit_attack(actor, unit)
                        or any(side.resolve <= 0 for side in self.players)):
                    return
                if rival is unit or rival.health <= 0 or rival.dormant_remaining:
                    continue
                target = next((slot for slot, other in enumerate(targets) if rival is other), None)
                if target is not None:
                    self._strike(actor, source, target, forced=True, friendly_target=seat == actor)
                    self._resolve_deaths()

    def _strike(self, actor: int, unit_index: object, target: object, *, forced: bool = False,
                overflow: bool = False, friendly_target: bool = False) -> dict:
        player = self.players[actor]
        enemy = self.players[1 - actor]
        allies = player.board
        if unit_index == HERO_TARGET:
            index, unit = HERO_TARGET, None
            keywords = frozenset({"LIFESTEAL"}) if player.hero_lifesteal else frozenset()
            if player.weapon_card:
                keywords |= self.cards[player.weapon_card].keywords
            attack, name = self._hero_attack(actor), player.name
            if player.hero_attacks >= self._hero_attack_limit(player) or player.frozen_until or not attack:
                raise ValueError("Ton héros ne peut pas attaquer.")
        else:
            index = self._index(unit_index, len(allies), "Cette unité est absente de ton plateau.")
            unit = allies[index]
            card = self.cards[unit.card_id]
            if not forced and not unit.silenced and len(unit.used_abilities) < len(card.old_god_abilities):
                raise ValueError("Ce Dieu très ancien doit épuiser ses capacités avant d’attaquer.")
            keywords, attack, name = self._keywords(unit), self._unit_attack(actor, unit), card.name
            edge_rush = unit.summoned and self._has_edge_combat_bonus(actor, unit)
            if edge_rush:
                keywords |= {"RUSH"}
            ready = unit.ready or (edge_rush and not unit.attacks)
            if (unit.dormant_remaining or not attack
                    or (not forced and card.cannot_attack and not unit.silenced)
                    or (not forced and (not ready or unit.frozen_until or unit.attack_locked_turn == self.turn))):
                raise ValueError("Cette unité ne peut pas encore attaquer.")
            if not forced and target == HERO_TARGET and unit.summoned and "RUSH" in keywords and "CHARGE" not in keywords:
                raise ValueError("Une unité avec Ruée ne peut attaquer que des unités à son arrivée.")
        defending_actor = actor if friendly_target else 1 - actor
        rivals = self.players[defending_actor].board
        if target != HERO_TARGET:
            target = self._index(target, len(rivals), "Cible adverse invalide.")
        hidden = {slot for slot, rival in enumerate(rivals)
                  if rival.dormant_remaining or rival.stealth or "IMMUNE" in self._keywords(rival)}
        silenced = {slot for slot, rival in enumerate(rivals) if rival.silenced or "TAUNT" in rival.stolen_keywords}
        granted_taunt = {slot for slot, rival in enumerate(rivals) if rival.granted_taunt}
        legal = attack_targets((rival.card_id for rival in rivals), self.cards, hidden, silenced, granted_taunt,
                               ignore_taunt=self._ignores_taunt(player))
        if not forced and target not in legal:
            raise ValueError("Choisis une cible visible en respectant Provocation.")
        if not forced and target == HERO_TARGET and enemy.hero_immune:
            raise ValueError("Le héros adverse est insensible.")

        if unit is None:
            player.hero_attacks += 1
        else:
            if not forced:
                unit.attacks += 1
                limit = 4 if "MEGA_WINDFURY" in keywords else 2 if "WINDFURY" in keywords else 1
                unit.ready = unit.attacks < limit
            unit.stealth = False
            deathrattle = self.cards[unit.card_id].deathrattle
            if not unit.silenced and deathrattle and deathrattle.kind == "omen_damage":
                unit.omen_damage_bonus += 1
        motion = {"actor": actor, "source": index, "target": target, "deaths": []}
        defender = None
        if target == HERO_TARGET:
            dealt = self._damage_hero(enemy, attack)
            target_name = enemy.name
        else:
            defender = rivals[target]
            defending_player = self.players[defending_actor]
            if self.active != defending_actor and len(rivals) + len(defending_player.locations) < self.board_limit:
                secret = self._find_secret(defending_player, "secret_splitting_image")
                if secret:
                    self._reveal_secret(defending_player, secret)
                    self._summon_unit_copy(defending_player, defender)
            defender_card = self.cards[defender.card_id]
            defender_keywords = self._keywords(defender)
            target_name = defender_card.name
            retaliation_attack = self._unit_attack(defending_actor, defender)
            previous_health = defender.health
            dealt = self._damage_unit(defender, attack)
            if dealt and "POISONOUS" in keywords:
                defender.health = 0
            if unit is not None and dealt and defender.health <= 0 and not unit.silenced:
                deathrattle = self.cards[unit.card_id].deathrattle
                if deathrattle and deathrattle.kind == "ursoc_resurrect":
                    original = defender_card.art_id
                    unit.ursoc_kills += (original if original in self.cards else defender.card_id,)
            if unit is None:
                retaliated = self._damage_hero(player, retaliation_attack)
            elif ((unit.immune_when_attacking_turn == self.turn and not unit.silenced)
                  or self._has_edge_combat_bonus(actor, unit, right=True)):
                retaliated = 0
            else:
                retaliated = self._damage_unit(unit, retaliation_attack)
                if retaliated and "POISONOUS" in defender_keywords:
                    unit.health = 0
            if "LIFESTEAL" in defender_keywords:
                self._heal_hero(self.players[defending_actor], retaliated)
            if overflow and dealt > previous_health:
                self._damage_hero(enemy, dealt - previous_health)
            if unit is not None:
                if dealt and defender.health <= 0 and not unit.silenced:
                    for _ in range(self.cards[unit.card_id].finja_summons):
                        slots = [slot for slot, key in enumerate(player.deck) if not self.cards[key].effect
                                 and self.cards[key].minion_types & {"MURLOC", "ALL"}]
                        if not slots or len(player.board) + len(player.locations) >= self.board_limit:
                            break
                        self._summon(player, player.deck.pop(self.rng.choice(slots)))
                self._after_minion_attacks_minion(actor, unit, defender, attack, rivals)
        if "LIFESTEAL" in keywords:
            self._heal_hero(player, dealt)
        if unit is None and player.durability:
            weapon_key = player.weapon_card
            weapon = self.cards[weapon_key] if weapon_key else None
            if weapon and weapon.after_hero_attack:
                self._resolve_effect(actor, weapon.after_hero_attack)
            if player.weapon_card == weapon_key and player.durability:
                player.durability -= 1
                if not player.durability:
                    self._break_weapon(actor)
        self.history.append(f"{name} attaque {target_name}.")
        if unit is not None:
            self._run_board_triggers(player, unit, "self_attack")
        if unit is None:
            self._grow_for(player, "hero_attack")
            for follower in sorted(allies, key=lambda minion: minion.order):
                if player.resolve <= 0 or enemy.resolve <= 0:
                    break
                follow_target = HERO_TARGET
                if defender is not None:
                    follow_target = next((slot for slot, rival in enumerate(rivals) if rival is defender), None)
                    if follow_target is None or defender.health <= 0:
                        break
                if (follower.health > 0 and not follower.silenced and not follower.dormant_remaining
                        and self.cards[follower.card_id].follows_hero_attack and self._unit_attack(actor, follower)):
                    slot = next((slot for slot, ally in enumerate(allies) if ally is follower), None)
                    if slot is not None:
                        self._strike(actor, slot, follow_target, forced=True)
        return motion

    @staticmethod
    def _index(value: object, size: int, message: str) -> int:
        if type(value) is not int or not 0 <= value < size:
            raise ValueError(message)
        return value

    def visible_to(self, viewer: int) -> dict:
        motion = self.motion
        if motion and motion.get("visual_events"):
            events = [
                ({key: value for key, value in event.items() if key != "card"}
                 if (event["kind"] == "draw" and event["actor"] != viewer)
                 or (event["kind"] == "play" and event["actor"] != viewer and event.get("card")
                     and self.cards[event["card"]].effect == "secret") else event.copy())
                for event in motion["visual_events"]
            ]
            motion = {**motion, "visual_events": events}
        return {
            "viewer": viewer, "active": self.active, "turn": self.turn,
            "hearthstone": self.hearthstone,
            "revision": self.revision, "winner": self.winner,
            "yogg_controls_turn": self.yogg_controls_turn,
            "mulligan": viewer in self.mulligan_pending, "preparing": bool(self.mulligan_pending),
            "board_limit": self.board_limit, "max_health": self.max_health,
            "mana_cap": self.mana_cap if self.hearthstone else TURN_ENERGY,
            "choosing": self.choice is not None or self.pending_rewind is not None,
            "rewind_available": self.pending_rewind is not None and self.choice is None and viewer == self.active,
            "choices": (list(self.choice.offered_cards)
                        or [self.players[viewer].deck[index] for index in self.choice.deck_slots])
            if self.choice and self.choice.actor == viewer else [],
            "temporary_choice": bool(self.choice and self.choice.actor == viewer and self.choice.temporary),
            "choice_discount": self.choice.discount
            if self.choice and self.choice.actor == viewer and not (self.choice.beast_gifts or self.choice.building_zombeast) else 0,
            "earth_roar_slots": list(self.choice.earth_roar_slots)
            if self.choice and self.choice.actor == viewer else [],
            "steal_health_amount": self.choice.steal_health_amount
            if self.choice and self.choice.actor == viewer else 0,
            "hand_choice_action": self.choice.hand_choice_action
            if self.choice and self.choice.actor == viewer else "",
            "adapting": bool(self.choice and self.choice.actor == viewer and self.choice.adapting),
            "holmes_investigating": bool(self.choice and self.choice.actor == viewer and self.choice.holmes_reward),
            "augur_choosing": bool(self.choice and self.choice.actor == viewer and self.choice.augur_enemy_slots),
            "refreshable_spells": bool(self.choice and self.choice.actor == viewer and self.choice.refreshable_spells),
            "choice_targets": [CTHUN_ABILITIES[slot][1].targets for slot in self.choice.cthun_options]
            if self.choice and self.choice.actor == viewer else [],
            "history": self.history[-15:],
            "motion": motion,
            "players": [
                {
                    "name": player.name, "resolve": player.resolve, "energy": player.energy,
                    "crest": player.crest, "hero_card": player.hero_card, "power_used": player.power_used, "ward": player.ward,
                    "hero_skin": getattr(player, "hero_skin", ""),
                    "card_back": getattr(player, "card_back", ""),
                    "passive_powers": list(player.passive_powers)
                    if self._power_key(player) not in {"BT_429p", "JAIL_EVENT_101hp", "UNG_934t2"} else [],
                    "power_key": self._power_key(player),
                    "power_damage": player.collapsing_star_damage if not player.demonic_blast_uses else 5,
                    "power_cost": self._hero_power_cost(player),
                    "max_mana": player.max_mana,
                    "max_health": player.max_health,
                    "minions_only": player.minions_only,
                    "start_effects": [self.cards[entry.source_card].name for entry in player.next_turn_effects]
                    + [f"Rituel de C’Thun · {turns} tour(s)" for turns in player.cthun_rituals],
                    "auras": {"Résistance": [turns for _, turns in self.players[1 - index].spell_taxes],
                              "Accélération": [max(1, (expiry - self.turn + 1) // 2)
                                               for expiry in player.acceleration_auras],
                              "Chronologique": list(player.chronological_auras),
                              "Porte-Serment": list(player.oathbinder_auras),
                              **{f"Ursol · {self.cards[key].name} ({slot + 1})": [turns]
                                 for slot, (key, turns) in enumerate(player.spell_auras)}},
                    "overload_locked": player.overload_locked, "overload_next": player.overload_next,
                    "corpses": player.corpses, "hero_frozen": bool(player.frozen_until),
                    "friendly_deaths_this_turn": player.friendly_deaths_this_turn,
                    "relic_upgrades": player.relic_upgrades,
                    "fallen_demon_count": len(player.fallen_demons),
                    "hero_immune": player.hero_immune,
                    "hero_elusive": self._hero_is_elusive(player),
                    "show_corpses": player.crest == "DEATHKNIGHT" or (
                        index == viewer and any(
                            self.cards[key].pays_corpses or any(option.corpse_cost for option in self.cards[key].options)
                            for key in player.hand
                        )
                    ),
                    "armor": player.armor, "durability": player.durability,
                    "resurrection_corpse_limit": player.resurrection_corpse_limit,
                    "can_say_sorry": player.can_say_sorry,
                    "hero_attack": self._hero_attack(index),
                    "hero_attacked": player.hero_attacks >= self._hero_attack_limit(player),
                    "ignores_taunt": self._ignores_taunt(player),
                    "locations": [
                        {"card": location.card_id, "durability": location.durability,
                         "ready": self.turn >= location.available_turn}
                        for location in player.locations
                    ],
                    "secret_count": len(player.secrets),
                    "equilibrium_remaining": dict(player.equilibrium_remaining),
                    "lost_city_remaining": player.lost_city_remaining,
                    "forbidden_sequence_remaining": player.forbidden_sequence_remaining,
                    "food_chain_remaining": tuple(sorted(player.food_chain_remaining)),
                    "time_warp_used": player.time_warp_used,
                    "storm_gates_remaining": player.storm_gates_remaining,
                    "remaining": len(player.deck), "hand_count": len(player.hand),
                    "board": [
                        {"card": unit.card_id, "attack": self._unit_attack(index, unit),
                         "health": unit.health, "ready": (
                             unit.ready or (unit.summoned and not unit.attacks and self._has_edge_combat_bonus(index, unit))
                         ) and not unit.frozen_until and not unit.dormant_remaining
                         and (unit.silenced or not self.cards[unit.card_id].cannot_attack)
                         and unit.attack_locked_turn != self.turn
                         and (unit.silenced or len(unit.used_abilities) >= len(self.cards[unit.card_id].old_god_abilities)),
                         "abilities": self._available_old_god_abilities(unit),
                         "deathrattle": self._has_deathrattle(unit),
                         "shield": unit.shield, "stealth": unit.stealth,
                         "silenced": unit.silenced, "frozen": bool(unit.frozen_until),
                         "granted_taunt": unit.granted_taunt, "stolen_taunt": "TAUNT" in unit.stolen_keywords,
                         "dormant": unit.dormant_remaining,
                         "immune": "IMMUNE" in self._keywords(unit), "elusive": "ELUSIVE" in self._keywords(unit),
                         "summoned": unit.summoned, "max_health": self._max_health(unit),
                         "rush_only": unit.summoned and ("RUSH" in self._keywords(unit)
                                                        or self._has_edge_combat_bonus(index, unit))
                         and "CHARGE" not in self._keywords(unit)}
                        for unit in player.board
                    ],
                    **({"hand": list(player.hand), "secrets": list(player.secrets),
                        "hand_costs": [self._mana_cost(index, self.cards[key], slot=slot)
                                       for slot, key in enumerate(player.hand)],
                        "combo_active": player.cards_played > 0,
                        "hand_battlecry_targets": [
                            effect.targets if effect else ""
                            for effect in (self._active_battlecry(player, self.cards[key]) for key in player.hand)
                        ],
                        "hand_resources": [
                            self._payment_resource(player, self.cards[key], self._mana_cost(index, self.cards[key], slot=slot))
                            for slot, key in enumerate(player.hand)
                        ]}
                       if index == viewer else {}),
                }
                for index, player in enumerate(self.players)
            ],
        }

