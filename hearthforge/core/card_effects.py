"""Cartes et decks originaux du duel de la Taverne Arcane."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from hearthforge.core.models import HERO_POWERS

if TYPE_CHECKING:
    from hearthforge.core.catalog_duel import Spell


@dataclass(frozen=True)
class DuelCard:
    name: str
    cost: int
    description: str
    attack: int = 0
    health: int = 0
    effect: str = ""
    guard: bool = False
    keywords: frozenset[str] = frozenset()
    spell: "Spell | None" = None
    repeats_on_shadow: bool = False
    battlecry: "Spell | None" = None
    deathrattle: "Spell | None" = None
    spell_damage: int = 0
    wounded_spell_damage: int = 0
    overload: int = 0
    tradeable: bool = False
    preparable: bool = False
    prepared_turn: int | None = None
    prepare_discount: int = 0
    rewinds: int = 0
    keeps_rewind_outcomes: bool = False
    bonus: "Spell | None" = None
    condition: str = ""
    options: tuple["Spell", ...] = ()
    option_labels: tuple[str, ...] = ()
    manathirst: int = 0
    upgraded_spell: "Spell | None" = None
    dormant_turns: int = 0
    awakens_on_full_board: bool = False
    awaken: "Spell | None" = None
    ignore_taunt: bool = False
    after_hero_attack: "Spell | None" = None
    cost_per_card_in_hand: int = 0
    cost_per_enemy_minion: int = 0
    cost_per_combo_played: int = 0
    cost_per_enemy_hero_hit: int = 0
    cost_discounts: tuple[tuple[str, int], ...] = ()
    cost_after_discover: int | None = None
    cost_per_deathrattle_summoned: int = 0
    kindred_discount: int = 0
    legendary_board_cost: int | None = None
    dormant_minion_discount: int = 0
    wounded_attack_bonus: int = 0
    enemy_turn_attack_bonus: int = 0
    end_turn_damage: int = 0
    end_turn_attack_overflow: bool = False
    end_turn_attack_weakest: bool = False
    attacks_at_enemy_turn_start: bool = False
    end_turn_destroy_right_growth: int = 0
    end_turn_spell: "Spell | None" = None
    board_triggers: tuple[tuple[str, "Spell"], ...] = ()
    triggers_each_end_turn: bool = False
    devours_at_end_turn: bool = False
    colossal_parts: tuple[tuple[str, bool], ...] = ()
    doubles_other_class_spells: bool = False
    grants_hero_elusive: bool = False
    end_turn_deathrattles: bool = False
    art_id: str = ""
    temporary: bool = False
    starting_mana_cap_bonus: int = 0
    starting_mana_jump: tuple[int, int, int] | None = None
    grants_verr_minh_powers: bool = False
    overdraw_recovery_discount: int | None = None
    deck_discount_at: int = 0
    deck_discount: int = 0
    legendary: bool = False
    is_deathwing: bool = False
    blood_runes: int = 0
    frost_runes: int = 0
    unholy_runes: int = 0
    transforms_on_rune_play: bool = False
    duplicate_legendaries: bool = False
    splashes_after_attack: bool = False
    cleaves_adjacent: bool = False
    splits_attack_after_surviving: bool = False
    own_turn_hero_attack: int = 0
    adjacent_attack_bonus: int = 0
    other_minions_attack_aura: int = 0
    drawn_card_cost_reduction: int = 0
    opponent_draw_copy_cost: int | None = None
    playable_on_enemy_board: bool = False
    grants_hero_windfury: bool = False
    free_hero_power_hand_size: int | None = None
    free_after_friendly_death: bool = False
    marginal_cost: int | None = None
    discovery_followup_turn: int = -1
    discovery_followup_cards: tuple[str, ...] = ()
    discovery_followup_from_deck: bool = False
    discovery_deck_marker: str = ""
    crystal_core_base: bool = False
    murloc_attack_aura: int = 0
    kindred_effect: "Spell | None" = None
    finja_summons: int = 0
    cannot_attack: bool = False
    extra_damage_taken: int = 0
    destroys_random_enemy_on_damage: bool = False
    destroys_damaged_enemies: bool = False
    grows_and_attacks_on_armor: bool = False
    grants_edge_combat_bonuses: bool = False
    rotating_bonus_effects: frozenset[str] = frozenset()
    shifting_scroll: bool = False
    naga_played_while_held: bool = False
    recast_if_played_on_turn: int = -1
    twinspell_copy: str = ""
    summoned_for_opponent_when_drawn: bool = False
    shadows_last_spell: bool = False
    free_on_turn: int = -1
    grows_from_own_nature_damage: bool = False
    health_after_hero_power: int = 0
    discount_per_hero_power: int = 0
    discount_per_overload: int = 0
    finley_borrowed_hand: bool = False
    hero_attack_on_summon: int = 0
    summon_effect: "Spell | None" = None
    sleeps_played_minions: bool = False
    attacks_again_on_kill: bool = False
    spell_school: str | None = None
    minion_types: frozenset[str] = frozenset()
    added_to_deck: bool = False
    cast_when_drawn: bool = False
    pays_health: bool = False
    pays_health_on_turn: int | None = None
    pays_health_if_healed: bool = False
    pays_corpses: bool = False
    follows_hero_attack: bool = False
    leaves_corpse: bool = True
    dark_gift_copy: bool = False
    dark_gift_double_battlecry: bool = False
    dark_gift_full_reborn: bool = False
    dark_gift_label: str = ""
    old_god_abilities: tuple[tuple[str, "Spell"], ...] = ()
    board_growth: tuple[str, int, int] | None = None
    bonus_to_played_minion: bool = False
    grants_rush_to_played_deathrattles: bool = False
    equipped_attack_bonus: int = 0
    leech_bonus: int = 0
    printed_stats: tuple[int, int] | None = None
    collection_classes: frozenset[str] = frozenset()

    @property
    def is_spell(self) -> bool:
        return self.effect in {"catalog_spell", "coin", "secret", "flare", "rally", "mend", "restore"}


CARDS = {
    "runner": DuelCard("Coursière d’étincelles", 1, "Unité", 2, 1),
    "keeper": DuelCard("Gardien de la lanterne", 2, "Provocation : les attaques adverses doivent cibler une unité avec Provocation.", 2, 3, guard=True),
    "cinder": DuelCard("Cendrier ambulant", 3, "Unité", 4, 2),
    "bell": DuelCard("Cloche de fournaise", 2, "Inflige 3 dégâts à la première unité adverse. Si le plateau adverse est vide, inflige 1 dégât direct.", effect="flare"),
    "smith": DuelCard("Forgeronne du foyer", 2, "Unité", 3, 2),
    "ash": DuelCard("Pacte des cendres", 1, "La première unité de ton plateau gagne 2 points d’attaque.", effect="rally"),
    "watcher": DuelCard("Veilleuse des quais", 1, "Provocation : les attaques adverses doivent cibler une unité avec Provocation.", 1, 3, guard=True),
    "weaver": DuelCard("Tisseur de brouillard", 2, "Unité", 1, 5),
    "heron": DuelCard("Héron d’argent", 2, "Unité", 3, 2),
    "fog": DuelCard("Nappe mouvante", 1, "La première unité de ton plateau gagne 2 points de vie.", effect="mend"),
    "barge": DuelCard("Sentinelle de la barge", 3, "Unité", 3, 5),
    "spring": DuelCard("Source de minuit", 2, "Récupère 3 points d’endurance, jusqu’au maximum de 20.", effect="restore"),
}


def _deck(neutral: tuple[str, ...], signature: tuple[str, ...]) -> tuple[str, ...]:
    return neutral * 2 + signature * 2


PRESETS = {
    "BRAISE": ("Braise", _deck(("runner", "keeper"), ("cinder", "bell", "smith", "ash", "heron", "spring"))),
    "BRUME": ("Brume", _deck(("runner", "keeper"), ("watcher", "weaver", "heron", "fog", "barge", "spring"))),
}
DUEL_RULES = "taverne"

@dataclass(frozen=True)
class HeroPower:
    name: str
    cost: int
    description: str
    art: str
    targets_unit: bool
    targets: str = ""
    kind: str = ""
    passive: bool = False


POWERS = {
    "BRAISE": HeroPower(
        "Étincelle de forge", 1,
        "Inflige 1 dégât à une unité adverse. Si elle tombe, récupère 1 endurance.",
        "cinder", True,
    ),
    "BRUME": HeroPower(
        "Voile des quais", 2,
        "Absorbe jusqu’à 2 dégâts adverses avant ton prochain tour.",
        "fog", False,
    ),
}

_CLASS_POWER_DETAILS = {
    "MAGE": ("Inflige 1 dégât à un personnage.", "any_character"),
    "WARRIOR": ("Gagne 2 points d’armure.", ""),
    "HUNTER": ("Inflige 2 dégâts au héros adverse.", ""),
    "PALADIN": ("Invoque une recrue 1/1.", ""),
    "PRIEST": ("Rend 2 points de vie à un personnage.", "any_character"),
    "ROGUE": ("Équipe une dague 1/2.", ""),
    "SHAMAN": ("Invoque un totem aléatoire parmi ceux absents de ton plateau.", ""),
    "WARLOCK": ("Pioche une carte et subis 2 dégâts.", ""),
    "DRUID": ("Gagne 1 point d’armure et 1 d’attaque ce tour.", ""),
    "DEMONHUNTER": ("Gagne 1 d’attaque ce tour.", ""),
    "DEATHKNIGHT": ("Invoque une goule 1/1 avec Charge qui meurt en fin de tour.", ""),
}
CLASS_POWERS = {
    crest: HeroPower(data["name"], data["cost"], description, crest, False, targets, data["kind"])
    for crest, (description, targets) in _CLASS_POWER_DETAILS.items()
    for data in (HERO_POWERS[crest],)
}
CLASS_POWERS.update({
    crest: HeroPower("INFERNO !", 2, "Invoque un infernal 6/6.", crest, False, kind="inferno")
    for crest in ("EX1_323", "CORE_EX1_323")
})

CLASS_POWERS["CATA_190h"] = HeroPower("Implacable", 2, "+5 ATQ pendant ce tour.", "CATA_190p", False,
                                     kind="ruthless")
CLASS_POWERS["BT_429p"] = HeroPower("Explosion démoniaque", 1, "Inflige 5 dégâts.", "BT_429p", False,
                                  "any_character", "demonic_blast")
CLASS_POWERS["UNG_934t2"] = HeroPower("MEURS, INSECTE !", 2, "Inflige 8 dégâts à un adversaire aléatoire.",
                                     "UNG_934t2", False, kind="die_insect")
CLASS_POWERS["JAIL_EVENT_101hp"] = HeroPower(
    "Effondrement d’étoile", 1, "Inflige des dégâts à un adversaire aléatoire. Se recharge en invoquant un Démon.",
    "JAIL_EVENT_101hp", False, kind="collapsing_star",
)
CLASS_POWERS["JAIL_800hp1"] = HeroPower(
    "Magie de Verr", 0, "Le premier serviteur de chaque tour coûte 2 mana de moins à partir du tour 3.",
    "JAIL_800hp1", False, passive=True,
)
CLASS_POWERS["JAIL_800hp2"] = HeroPower(
    "Puissance de Minh", 0, "Chaque cinquième serviteur joué déclenche deux fois son Cri de guerre.",
    "JAIL_800hp2", False, passive=True,
)

CLASS_TOKENS = {
    "CATA_210t": DuelCard("Dragonnet accéléré", 2, "Dragon", 2, 1, minion_types=frozenset({"DRAGON"})),
    "JAIL_511t": DuelCard("Shivarra infiltratrice", 1, "Démon", 1, 1, minion_types=frozenset({"DEMON"}),
                          collection_classes=frozenset({"WARLOCK"})),
    "REV_314t": DuelCard("Dragonnet de Topior", 3, "Ruée", 3, 3,
                         keywords=frozenset({"RUSH"}), minion_types=frozenset({"DRAGON"})),
    "EX1_116t": DuelCard("Dragonnet", 1, "Dragon", 1, 1, minion_types=frozenset({"DRAGON"})),
    "CATA_190t14": DuelCard("Progéniture d’Aile de Mort", 10, "Dragon", 12, 12,
                           minion_types=frozenset({"DRAGON"})),
    "TIME_610t2": DuelCard("Ombre anormale", 2, "Mort-vivant", 3, 2, minion_types=frozenset({"UNDEAD"})),
    "REV_012t": DuelCard("Bourbeur", 3, "Provocation", 2, 4, guard=True, keywords=frozenset({"TAUNT"})),
    "FP1_012t": DuelCard("Gelée", 1, "Provocation", 1, 2, guard=True, keywords=frozenset({"TAUNT"})),
    "REV_375t": DuelCard("Tombaile", 8, "Ruée", 8, 8, keywords=frozenset({"RUSH"})),
    "ICC_019t": DuelCard("Squelette", 8, "Mort-vivant", 8, 8, minion_types=frozenset({"UNDEAD"})),
    "TLC_468t1": DuelCard("Amas élancé", 2, "Toxicité", 2, 2, keywords=frozenset({"POISONOUS"}),
                           minion_types=frozenset({"ELEMENTAL"})),
    "TLC_468t2": DuelCard("Amas robuste", 2, "Provocation", 2, 2, guard=True, keywords=frozenset({"TAUNT"}),
                           minion_types=frozenset({"ELEMENTAL"})),
    "EX1_110t": DuelCard("Baine Sabot-de-Sang", 5, "Serviteur", 5, 5, legendary=True),
    "duel_rush_elemental": DuelCard("Élémentaire", 2, "Ruée", 2, 2, keywords=frozenset({"RUSH"}),
                                   minion_types=frozenset({"ELEMENTAL"})),
    "duel_rush_hyena": DuelCard("Hyène", 1, "Ruée", 1, 1, keywords=frozenset({"RUSH"}),
                                minion_types=frozenset({"BEAST"})),
    "UNG_809t1": DuelCard("Élémentaire de flammes", 1, "Élémentaire", 1, 2,
                          minion_types=frozenset({"ELEMENTAL"})),
    "duel_squirrel": DuelCard("Écureuil", 1, "Bête", 2, 1, minion_types=frozenset({"BEAST"})),
    "duel_sandscale_dragon": DuelCard("Dragon des sables", 6, "Bouclier divin", 6, 6,
                                      keywords=frozenset({"DIVINE_SHIELD"})),
    "EX1_383t": DuelCard("Porte-Cendres", 5, "Arme", 5, 3, effect="weapon"),
    "duel_risen_footman": DuelCard("Fantassin ressuscité", 1, "Provocation. Ne laisse pas de cadavre.",
                                   1, 3, guard=True, keywords=frozenset({"TAUNT"}), leaves_corpse=False),
    "duel_recruit": DuelCard("Recrue de la Main d’argent", 1, "Serviteur", 1, 1),
    "duel_ghoul": DuelCard("Goule", 1, "Charge. Meurt en fin de tour.", 1, 1, keywords=frozenset({"CHARGE"})),
    "duel_stone_totem": DuelCard("Totem de griffes de pierre", 1, "Provocation", 0, 2, guard=True),
    "duel_searing_totem": DuelCard("Totem incendiaire", 1, "Serviteur", 1, 1),
    "duel_healing_totem": DuelCard("Totem guérisseur", 1, "Soigne les serviteurs alliés en fin de tour.", 0, 2),
    "duel_strength_totem": DuelCard("Totem de force", 1, "Renforce un autre serviteur allié en fin de tour.", 0, 2),
    "duel_infernal": DuelCard("Infernal", 1, "Serviteur", 6, 6),
    "duel_sapling": DuelCard("Arbrisseau", 1, "Serviteur", 1, 1),
    "duel_panther": DuelCard("Panthère", 2, "Serviteur", 3, 2),
    "duel_treant": DuelCard("Tréant", 2, "Serviteur", 2, 2),
    "duel_wolf": DuelCard("Loup", 2, "Provocation", 2, 3, guard=True),
    "duel_falcon": DuelCard("Faucon", 4, "Furie des vents", 4, 3, keywords=frozenset({"WINDFURY"})),
    "duel_ant": DuelCard("Fourmi", 1, "Serviteur", 1, 1),
    "duel_time_dragon": DuelCard("Dragon", 3, "Provocation", 3, 5, guard=True),
    "duel_vanir_soldier": DuelCard("Soldat vanir", 1, "Bouclier divin", 1, 1,
                                 keywords=frozenset({"DIVINE_SHIELD"})),
    "duel_sea_naga": DuelCard("Naga", 3, "Provocation", 3, 3, guard=True),
    "duel_illidari": DuelCard("Illidari", 1, "Ruée", 1, 1, keywords=frozenset({"RUSH"})),
    "duel_raging_felfiend": DuelCard("Gangrechien", 2, "Démon", 3, 2, minion_types=frozenset({"DEMON"})),
    "duel_outcast_raptor": DuelCard("Raptor", 1, "Ruée", 2, 1, keywords=frozenset({"RUSH"}),
                                   minion_types=frozenset({"BEAST"})),
    "duel_relic_spirit": DuelCard("Esprit", 1, "Serviteur", 1, 1),
    "duel_rush_felclaw": DuelCard("Griffentaille", 3, "Ruée", 3, 1, keywords=frozenset({"RUSH"})),
    "duel_murloc": DuelCard("Murloc", 1, "Serviteur", 1, 1, minion_types=frozenset({"MURLOC"})),
    "TLC_446t2": DuelCard("Felscreamer", 5, "Ruée, Vol de vie", 5, 3,
                          keywords=frozenset({"RUSH", "LIFESTEAL"}), minion_types=frozenset({"BEAST", "DEMON"})),
    "TLC_446t3": DuelCard("Felraptor", 5, "Charge, Insaisissable", 4, 4,
                          keywords=frozenset({"CHARGE", "ELUSIVE"}), minion_types=frozenset({"BEAST", "DEMON"})),
    "TLC_446t4": DuelCard("Felhorn", 5, "Provocation, Réincarnation", 3, 5, guard=True,
                          keywords=frozenset({"TAUNT", "REBORN"}), minion_types=frozenset({"BEAST", "DEMON"})),
    "duel_murloc_scout": DuelCard("Éclaireur murloc", 1, "Murloc", 1, 1, minion_types=frozenset({"MURLOC"})),
    "duel_bonus_murloc": DuelCard("Murloc", 1, "Murloc", 2, 1, minion_types=frozenset({"MURLOC"})),
    "duel_rush_murloc": DuelCard("Murloc", 1, "Ruée", 1, 1, keywords=frozenset({"RUSH"}),
                                minion_types=frozenset({"MURLOC"})),
    "duel_crackling_ember": DuelCard("Braise crépitante", 1, "Élémentaire", 2, 1,
                                    minion_types=frozenset({"ELEMENTAL"})),
}
TOTEMS = tuple(key for key in CLASS_TOKENS if key.endswith("_totem"))
