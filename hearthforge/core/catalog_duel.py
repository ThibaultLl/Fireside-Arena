"""Adaptation des cartes du catalogue aux règles du duel local."""

import re
from dataclasses import dataclass, replace

from hearthforge.core.card_effects import DuelCard
from hearthforge.core.models import CLASS_NAMES, Card, plain_text

SummonPool = int | tuple[str, int]
TARGET_TRIBES = {"friendly_undead": "UNDEAD", "friendly_beast": "BEAST", "friendly_mech": "MECHANICAL",
                 "friendly_dragon": "DRAGON", "friendly_demon": "DEMON", "friendly_murloc": "MURLOC"}
UNGORO_QUEST_REWARDS = ("duel_barnabus", "duel_carnassa", "duel_time_warp", "duel_galvadon", "duel_amara",
                       "duel_crystal_core", "duel_megafin", "duel_nether_portal", "duel_sulfuras")
SHADOW_SPELL_POOL: SummonPool = ("shadow_spell", 0)
DRAGON_POOL: SummonPool = ("dragon", 0)
LEGENDARY_MINION_POOL: SummonPool = ("legendary_minion", 0)
LEGENDARY_BEAST_POOL: SummonPool = ("legendary_beast", 0)
REWIND_POOL: SummonPool = ("rewind", 0)
HOLY_SPELL_POOL: SummonPool = ("holy_spell", 0)
NATURE_SPELL_POOL: SummonPool = ("nature_spell", 0)
CLASS_SPELL_POOL: SummonPool = ("class_spell", 0)
RANDOM_MINION_POOL: SummonPool = ("random_minion", 0)
RANDOM_WEAPON_POOL: SummonPool = ("random_weapon", 0)
VOID_DEMON_POOL: SummonPool = ("void_demons", 0)
BEAST_DISCOVERY_POOL: SummonPool = ("discover_beast", 0)
WATFIN_DISCOVERY_POOL: SummonPool = ("discover_minion_any_cost", 0)
ZOMBEAST_TEXT_POOL: SummonPool = ("zombeast_text", 0)
ZOMBEAST_KEYWORD_POOL: SummonPool = ("zombeast_keywords", 0)

HERALD_BY_CLASS = {
    "WARRIOR": "herald_ragnaros",
    "DEMONHUNTER": "herald_azshara",
    "SHAMAN": "herald_alakir",
    "WARLOCK": "herald_chogall",
    "DEATHKNIGHT": "herald_onyxia",
    "ROGUE": "herald_sinestra",
}
_DEATHWING_CARD_IDS = {"CATA_190h", "CS3_036", "DRG_026", "NEW1_030", "OG_317"}

_BOARD_GROWTH = {
    "une fois que votre héros ou héroïne a attaqué, gagne +1 atq": ("hero_attack", 1, 0),
    "gagne +1 atq chaque fois que vous invoquez un murloc": ("summon_murloc", 1, 0),
    "une fois que vous avez joué un élémentaire, gagne +1 atq": ("play_elemental", 1, 0),
    "une fois que vous avez joué un serviteur, gagne +1 pv": ("play_minion", 0, 1),
    "chaque fois que vous dépensez votre dernier cristal de mana, gagne +1/+1": ("last_mana", 1, 1),
    "à la fin de votre tour, donne +1 atq à vos autres serviteurs": ("end_turn_other_minions", 1, 0),
    "à la fin de votre tour, donne +1 pv à vos autres serviteurs": ("end_turn_other_minions", 0, 1),
    "chaque fois que vous lancez un sort, gagne +1 atq": ("cast_spell", 1, 0),
    "après que vous avez invoqué un serviteur, lui donne +1 pv": ("summoned_minion", 0, 1),
}
@dataclass(frozen=True)
class Spell:
    kind: str
    amount: int
    targets: str = ""
    token: str = ""
    extra: int = 0
    corpse_cost: int = 0
    summon_cards: tuple[str, ...] = ()
    steps: tuple["Spell", ...] = ()
    drawn_stat_bonus: tuple[int, int] = (0, 0)

    @property
    def summon_pool(self) -> SummonPool | None:
        if self.kind == "compose_trial":
            return 2
        if self.kind == "generate_filtered_cards":
            return (self.token, 0)
        if self.kind == "summon_filtered_cost":
            return ("taunt_exact", self.amount) if self.token == "taunt_pool" else self.amount
        if self.kind == "aya_choose_coin":
            return ("random_demon", 0)
        if self.kind == "scion_discover_rune":
            return ("discover_rune_card", 0)
        if self.kind == "shadowflame_suffusion":
            return ("warrior_dark_gift", 0)
        if self.kind == "wanted_poster":
            return ("discover_minimum_cost_minion", self.amount)
        if self.kind == "discover_spell_damage_minion":
            return ("spell_damage_minion", 0)
        if self.kind == "font_of_power":
            return ("mage_minion", 0)
        if self.kind == "power_of_creation":
            return ("discover_minion", self.amount)
        if self.kind == "shuffle_scrolls_of_wonder":
            return ("random_spell", 0)
        if self.kind == "generate_past_mage_spells":
            return ("past_mage_spell", 0)
        if self.kind in {"generate_random_minions", "conjurers_calling", "devolving_missiles", "alakir_attack_minions"}:
            return RANDOM_MINION_POOL
        if self.kind == "assemble":
            return RANDOM_MINION_POOL
        if self.kind == "elise_discover":
            return ("random_spell", 0)
        if self.kind == "discover_past_arcane":
            return ("past_arcane_spell", 0)
        if self.kind == "discover_at_remaining_mana":
            return ("discover_any_card", 0)
        if self.kind == "discover_taunt_minion":
            return ("discover_taunt", 0)
        if self.kind == "summon_chef_taunt":
            return ("taunt_exact", self.amount)
        if self.kind in {"enter_lost_city", "latorvius_rewards"}:
            return ("ungoro_quest_rewards", 0)
        if self.kind == "hive_map":
            return ("fel_spell", 0)
        if self.kind == "odd_beast_map":
            return ("discover_odd_beast", 0)
        if self.kind in {"jumpscare", "discover_demon_with_gift_and_copy"}:
            return ("discover_demon_min_cost", self.amount)
        if self.kind == "illidari_studies":
            return ("outcast", 0)
        if self.kind in {"void_soul", "void_blast"}:
            return VOID_DEMON_POOL
        if self.kind in {"discover_spell_class", "damage_shuffle_class_spell", "generate_spell_class",
                         "pocket_dimension", "shifting_scroll",
                         "fill_hand_with_temporary_class_spells",
                         "damage_discover_class_spell"}:
            return (f"discover_spell_{self.token.lower()}", 0)
        if self.kind == "discover_spell_max_cost":
            return (f"discover_spell_{self.token.lower()}", self.amount)
        if self.kind == "discover_nature_spell":
            return NATURE_SPELL_POOL
        if self.kind == "ritual_of_life":
            return ("discover_minion", self.amount)
        if self.kind == "nzoth_call":
            return ("discover_deathrattle", self.amount)
        if self.kind == "generate_shadow_spells":
            return SHADOW_SPELL_POOL
        if self.kind == "deathwing_cataclysms":
            return ("legendary_dragon", 0)
        if self.kind == "discover_dragon_if_holding":
            return ("discover_dragon", 0)
        if self.kind in {"generate_dragon", "summon_dragons_for_ysondre_deaths", "merithra_fill_dragons"}:
            return DRAGON_POOL
        if self.kind == "summon" and self.token == "ICC_838t":
            return LEGENDARY_MINION_POOL
        if self.kind in {"summon_random_legendary", "generate_legendary_copies", "generate_legendary_minion"}:
            return LEGENDARY_MINION_POOL
        if self.kind == "discover_taka_beast":
            return LEGENDARY_BEAST_POOL
        if self.kind == "discover_beast_dark_gift":
            return BEAST_DISCOVERY_POOL
        if self.kind in {"discover_watfin_suspect", "solitude"}:
            return WATFIN_DISCOVERY_POOL
        if self.kind in {"generate_rewind_card", "discover_rewind_card"}:
            return REWIND_POOL
        if self.kind == "generate_holy_spells_heal":
            return HOLY_SPELL_POOL
        if self.kind == "cast_nature_spells":
            return NATURE_SPELL_POOL
        if self.kind in {"generate_class_spells", "discover_sands_spell", "generate_other_class_spell",
                         "informant_discover", "discover_spell_to_top", "qonzu_discover", "madness_discover", "skeleton_key",
                         "archaedas_discover",
                         "damage_and_discover_spell"}:
            return CLASS_SPELL_POOL
        if self.kind in {"generate_discounted_minion", "grant_cost_matched_deathrattles"}:
            return RANDOM_MINION_POOL
        if self.kind == "summon_mana_budget":
            return ("minion_budget", self.amount)
        if self.kind in {"equip_random_weapons_buff", "generate_random_weapon"}:
            return RANDOM_WEAPON_POOL
        if self.kind == "summon_beast_forced_attack":
            return ("beast_cost", self.amount)
        if self.kind == "summon_random_deathrattle":
            return ("deathrattle_cost", self.amount)
        if self.kind == "megafin_fill":
            return ("random_murloc", 0)
        if self.kind in {"generate_random_beast", "generate_random_pirate", "generate_random_murloc"}:
            return (self.kind.removeprefix("generate_"), 0)
        if self.kind == "generate_small_dragon":
            return ("random_dragon_max_cost", self.amount)
        if self.kind in {"generate_minion_at_cost", "generate_temporary_minions_at_cost"}:
            return self.amount
        if self.kind == "summon_random_dormant":
            return self.amount
        if self.kind in {"generate_spell_at_cost", "discover_spell_at_cost"}:
            return ("random_spell_cost", self.amount)
        if self.kind == "summon_past_minion":
            return ("past_minion", self.amount)
        if self.kind == "generate_past_minion":
            return ("past_minion", self.amount)
        if self.kind == "generate_past_legendary":
            return ("past_legendary", 0)
        if self.kind == "heal_and_summon_random":
            return self.extra
        if self.kind in {"summon_two_random_minions", "bygone_echoes", "secret_netherwind"}:
            return self.amount
        if self.kind == "split_lifesteal_summon":
            return self.extra
        if self.kind == "summon_random_taunt":
            return ("taunt", self.amount)
        if self.kind in {"fill_enemy_board_random", "encirclement"}:
            return self.amount
        if self.kind in {"yshaarj_spawn", "shuffle_doubled_minions"}:
            return ("min_cost", self.amount)
        return None


_OLD_ARCANE_EFFECTS = {
    "AT_004": Spell("damage_with_double_spell_power", 2, "any_unit"),
    "AT_005": Spell("polymorph", 0, "any_unit", token="AT_005t"),
    "AV_116": Spell("copy_spells_by_deck_cost", 7, extra=10),
    "AV_212": Spell("honorable_kill_discount_spells", 2, "any_character", extra=1),
    "AV_218": Spell("polymorph_all", 0, token="CS2_tk1"),
    "BOT_101": Spell("generate_random_minions", 2),
    "BOT_257": Spell("set_deck_minion_cost", 1),
    "BOT_453": Spell("damage_unit_and_neighbors", 1, "any_unit"),
    "BT_002": Spell("discount_deck_spells", 1),
    "BT_006": Spell("fill_hand_with_temporary_class_spells", 0, token="MAGE"),
    "BT_021": Spell("font_of_power", 0),
    "CFM_623": Spell("random_damage_missiles", 3, extra=3),
    "CS2_022": Spell("polymorph", 0, "any_unit", token="CS2_tk1"),
    "DAL_608": Spell("discover_spell_max_cost", 3, token="MAGE"),
    "DAL_578": Spell("power_of_creation", 6),
    "DAL_177": Spell("conjurers_calling", 2, "any_unit"),
    "DED_517": Spell("overkill_arcane_remnant", 8, "enemy_unit"),
    "DRG_106": Spell("damage_discover_class_spell", 2, "any_unit", token="MAGE", extra=1),
    "ETC_205": Spell("draw_spells_and_discover_if_final", 3),
    "ETC_528": Spell("lightshow", 2),
    "ETC_532": Spell("discover_cast_spell", 0),
    "EX1_180": Spell("generate_spell_class", 1, token="MAGE"),
    "EX1_277": Spell("split_enemy_damage", 3),
    "GDB_133": Spell("pocket_dimension", 0, token="MAGE"),
    "GVG_003": Spell("generate_discounted_minion", 3),
    "GVG_005": Spell("copy_board_to_hand", 0),
    "JAM_002": Spell("star_power", 5),
    "LOOT_104": Spell("shifting_scroll", 0, token="MAGE"),
    "LOOT_106": Spell("shuffle_scrolls_of_wonder", 5),
    "MIS_107": Spell("malfunction", 3),
    "NX2_001": Spell("generate_past_mage_spells", 2, extra=2),
    "OG_090": Spell("generate_spell_class", 3, token="MAGE"),
    "RLK_544": Spell("arcane_defenders", 2),
    "SCH_270": Spell("discover_spell_damage_minion", 1),
    "SCH_235": Spell("devolving_missiles", 3),
    "SCH_352": Spell("copy_board_to_hand", 1),
    "SCH_353": Spell("draw_with_spell_damage", 1),
    "TID_708": Spell("polymorph", 0, "any_unit", token="TID_708t"),
    "TSC_948": Spell("draw_if_held_with_naga", 1),
    "TTN_085": Spell("draw_for_each_school_discount", 2),
    "TOY_378": Spell("galactic_projection_orb", 0),
    "ULD_726": Spell("draw_free_secret", 1),
    "UNG_941": Spell("discover_spell_class", 0, token="MAGE", extra=2),
    "WW_425": Spell("stargazing", 0),
    "YOP_019": Spell("conjure_mana_biscuit", 2),
}
_ARCANE_SECRETS = {
    "BT_003": Spell("secret_netherwind", 4),
    "CFM_620": Spell("secret_polymorph", 0),
    "EX1_294": Spell("secret_mirror_entity", 0),
    "FP1_018": Spell("secret_duplicate", 2),
    "TRL_400": Spell("secret_splitting_image", 0),
    "UNG_024": Spell("secret_mana_bind", 0),
}


UNGORO_REWARD_CARDS = {
    "duel_barnabus": DuelCard("Barnabus le piétineur", 5, "Cri de guerre · Les serviteurs de votre deck coûtent 0.",
                               8, 8, battlecry=Spell("barnabus_discount", 0), minion_types=frozenset({"BEAST"}),
                               legendary=True),
    "duel_carnassa": DuelCard("Reine Carnassa", 5, "Cri de guerre · Mélange 15 Raptors dans votre deck.",
                               8, 8, battlecry=Spell("shuffle_token_into_deck", 15, token="duel_carnassa_brood"),
                               minion_types=frozenset({"BEAST"}), legendary=True),
    "duel_amara": DuelCard("Amara, gardienne de l’espoir", 5, "Provocation. Cri de guerre · Fixe les PV du héros à 40.",
                             8, 8, guard=True, keywords=frozenset({"TAUNT"}), battlecry=Spell("amara_health", 40),
                             legendary=True),
    "duel_time_warp": DuelCard("Distorsion temporelle", 5, "Jouez un tour supplémentaire. Une fois par partie.",
                               effect="catalog_spell", spell=Spell("time_warp", 0), spell_school="ARCANE"),
    "duel_megafin": DuelCard("Mégaileron", 5, "Cri de guerre · Remplit votre main de Murlocs aléatoires.",
                             8, 8, battlecry=Spell("megafin_fill", 0), minion_types=frozenset({"MURLOC"})),
    "duel_nether_portal": DuelCard("Portail du Néant", 5, "Ouvre un portail permanent qui invoque deux Diablotins 3/2.",
                                   effect="catalog_spell", spell=Spell("nether_portal", 2), spell_school="SHADOW"),
    "duel_sulfuras": DuelCard("Sulfuras", 3, "Cri de guerre · Votre pouvoir héroïque inflige 8 dégâts à un adversaire aléatoire.",
                              4, 2, effect="weapon", battlecry=Spell("sulfuras_power", 0)),
    "duel_galvadon": DuelCard("Galvadon", 5, "Cri de guerre · S’adapte cinq fois.", 5, 5,
                              battlecry=Spell("adapt_self", 5), minion_types=frozenset({"BEAST"}), legendary=True),
    "duel_crystal_core": DuelCard("Noyau de cristal", 5, "Pour le reste de la partie, vos serviteurs sont 5/5.",
                                  effect="catalog_spell", spell=Spell("crystal_core", 5)),
}


CTHUN_ABILITIES = (
    ("Courroux de C’Thun", Spell("split_enemy_damage", 6)),
    ("Domaine de C’Thun", Spell("cthun_domain", 2)),
    ("Regard de C’Thun", Spell("damage_lifesteal", 5, "enemy_unit")),
    ("Serviteurs de C’Thun", Spell("cthun_servants", 2)),
)


_SPELL_PATTERNS = (
    (r"(pendant) le reste de la partie, invoque un dragonnet 3/3 avec ruée chaque fois que vous lancez un sort de nature",
     "grant_nature_whelps", ""),
    (r"(invoque) un dragon aléatoire pour chaque fois qu'ysondre est morte pendant cette partie",
     "summon_dragons_for_ysondre_deaths", ""),
    (r"(détruit) tous les autres serviteurs\. vous vous défaussez d'une carte pour chaque serviteur détruit",
     "destroy_others_and_discard", ""),
    (r"(invoque) un coffre 0/8 pour votre adversaire\. il est rempli de cartes la pièce\s*!",
     "summon_timeless_chest", ""),
    (r"(détruit) chaque serviteur que votre adversaire a joué au tour précédent", "destroy_previously_played_enemies", ""),
    (r"(prend) le contrôle d'un serviteur adverse ayant un montant de pv égal ou inférieur aux pv de ce serviteur",
     "steal_by_source_health", "enemy_unit"),
    (r"donne \+(\d+) atq à votre héros ou héroïne pendant ce tour, au prochain tour et au tour d'après",
     "hero_attack_three_turns", ""),
    (r"vous piochez vos (\d+) cartes au coût le plus élevé\. votre adversaire pioche vos (\d+) cartes au coût le plus bas",
     "split_cost_draw", ""),
    (r"réduit de \((\d+)\) crist(?:al|aux) le coût de tous les dragons de votre main", "discount_dragons_in_hand", ""),
    (r"(invoque) des dragonnets 1/1 jusqu'à ce que votre plateau soit plein", "fill_whelps", ""),
    (r"fixe à (\d+) les points de vie restants d'un héros ou d'une héroïne", "set_hero_health", "any_hero"),
    (r"vous choisissez un personnage\. si c'est un personnage allié, lui rend (\d+) pv\. "
     r"si c'est un personnage adverse, lui inflige 8 points de dégâts", "heal_ally_or_damage_enemy", "any_character"),
    (r"fait passer les pv de tous les serviteurs adverses à (\d+)", "set_enemy_minion_health", ""),
    (r"(ajoute) un serviteur légendaire aléatoire dans votre main", "generate_legendary_minion", ""),
    (r"vous obtenez un serviteur légendaire aléatoire\. réduit son coût de \((\d+)\) (?:cristal|cristaux)",
     "generate_legendary_minion", ""),
    (r"(vous) obtenez une arme aléatoire", "generate_random_weapon", ""),
    (r"vous obtenez un serviteur aléatoire coûtant (\d+) (?:cristal|cristaux)", "generate_minion_at_cost", ""),
    (r"vous obtenez un sort aléatoire coûtant (\d+) (?:cristal|cristaux)", "generate_spell_at_cost", ""),
    (r"invoque un serviteur aléatoire coûtant (\d+) (?:cristal|cristaux)\. il est en sommeil pendant (\d+) tours?",
     "summon_random_dormant", ""),
    (r"(donne) l'équivalent des points d'atq de ce serviteur à un serviteur allié aléatoire",
     "pass_attack_to_ally", ""),
    (r"(vous) piochez des sorts jusqu'à ce que votre main soit pleine", "draw_spells_until_full", ""),
    (r"inflige (\d+) points? de dégâts à chaque serviteur\. recommence avec 1 point de dégâts en moins",
     "descending_board_damage", ""),
    (r"inflige (\d+) points? de dégâts à tous les serviteurs\. si l'un d'eux meurt, relance ce sort",
     "defile", ""),
    (r"fait exploser un cadavre en infligeant (\d+) points? de dégâts à tous les serviteurs\. "
     r"si l'un d'eux est toujours en vie, relance ce sort", "corpse_explosion", ""),
    (r"vous piochez (\d+) cartes?\. elles sont temporaires", "draw_temporary", ""),
    (r"inflige (\d+) points? de dégâts à un serviteur et à votre héros ou héroïne",
     "damage_unit_and_own_hero", "any_unit"),
    (r"vol de vie[.,]? inflige (\d+) points? de dégâts", "damage_lifesteal", "any_character"),
    (r"vol de vie[.,]? inflige (\d+) points? de dégâts à tous les serviteurs", "lifesteal_all_minions", ""),
    (r"vol de vie[.,]? inflige (\d+) points? de dégâts répartis de façon aléatoire entre tous les serviteurs adverses",
     "lifesteal_split_enemy_minions", ""),
    (r"invoque des serviteurs aléatoires valant un total de (\d+) cristaux de mana", "summon_mana_budget", ""),
    (r"invoque une bête aléatoire coûtant (\d+) crist(?:al|aux)\. elle attaque un personnage adverse aléatoire",
     "summon_beast_forced_attack", ""),
    (r"ajoute un serviteur aléatoire dans votre main\. il coûte \((\d+)\) crist(?:al|aux) de moins",
     "generate_discounted_minion", ""),
    (r"les deux adversaires s'équipent d'une arme aléatoire\. donne \+(1)/\+1 à la vôtre",
     "equip_random_weapons_buff", ""),
    (r"vous obtenez (\d+) sorts aléatoires de votre classe", "generate_class_spells", ""),
    (r"vous obtenez (\d+) sorts aléatoires du sacré\. rend un montant de pv équivalent à leur coût "
     r"à votre héros ou héroïne", "generate_holy_spells_heal", ""),
    (r"lance (\d+) sorts de nature aléatoires", "cast_nature_spells", ""),
    (r"(les) deux adversaires se défaussent d'une carte aléatoire", "discard_both_random", ""),
    (r"détruit (\d+) serviteurs adverses aléatoires\. vous vous défaussez de (\d+) cartes aléatoires",
     "destroy_random_and_discard", ""),
    (r"lance (\d+) couteaux infligeant chacun (\d+) points? de dégâts à des adversaires aléatoires",
     "random_daggers", ""),
    (r"inflige (\d+) points? de dégâts à (\d+) adversaires aléatoires", "random_distinct_enemies", ""),
    (r"vous piochez un serviteur aléatoire\. lui donne \+(\d+)/\+(\d+)", "draw_buffed_minion", ""),
    (r"invoque (\d+) serviteurs légendaires aléatoires", "summon_random_legendary", ""),
    (r"(vous) obtenez une carte aléatoire avec rembobinage", "generate_rewind_card", ""),
    (r"inflige (\d+) points? de dégâts à un adversaire aléatoire", "random_enemy_damage", ""),
    (r"(réduit) au silence un serviteur adverse aléatoire et le détruit", "silence_destroy_random", ""),
    (r"(invoque) un serviteur aléatoire du passé", "summon_past_minion", ""),
    (r"invoque un serviteur aléatoire du passé coûtant (\d+) crist(?:al|aux)", "summon_past_minion", ""),
    (r"vous obtenez un serviteur aléatoire du passé coûtant (\d+) crist(?:al|aux)", "generate_past_minion", ""),
    (r"(ajoute) un serviteur légendaire aléatoire du passé dans votre main", "generate_past_legendary", ""),
    (r"(vous) piochez une autre copie des cartes que vous avez jouées pendant cette partie"
     r"(?:\.@\s*\(@ cartes\))?", "draw_copies_of_played_cards", ""),
    (r"(invoque) un golem de jade(?: \{0\})?\. lui confère provocation", "summon_jade_taunt", ""),
    (r"(invoque) un golem de jade(?: \{0\})?\. gagne un cristal de mana vide", "summon_jade_ramp", ""),
    (r"(invoque) un golem de jade(?: \{0\})?", "summon_jade", ""),
    (r"inflige (\d+) points? de dégâts\. invoque un golem de jade(?: \{0\})?",
     "damage_and_summon_jade", "any_character"),
    (r"(ajoute) une carte dragon aléatoire dans votre main", "generate_dragon", ""),
    (r"(ajoute) une bête aléatoire dans votre main", "generate_random_beast", ""),
    (r"(ajoute) un pirate aléatoire dans votre main", "generate_random_pirate", ""),
    (r"(vous) obtenez un murloc aléatoire", "generate_random_murloc", ""),
    (r"vous obtenez un dragon aléatoire coûtant \((\d+)\) (?:cristal|cristaux) ou moins", "generate_small_dragon", ""),
    (r"invoque un serviteur aléatoire avec râle d'agonie coûtant (\d+) (?:cristal|cristaux)",
     "summon_random_deathrattle", ""),
    (r"(invoque) un serviteur légendaire aléatoire", "summon_random_legendary", ""),
    (r"invoque un totem de base aléatoire", "summon_random_totem", ""),
    (r"ajoute un sort boule de feu dans votre main", "add_token_to_hand", ""),
    (r"donne \+(2)/\+2 aux serviteurs adjacents", "buff_adjacent_two", ""),
    (r"vous piochez (\d+) dragons\. réduit leur coût de \(1\) crist(?:al|aux)", "draw_discounted_dragons", ""),
    (r"inflige (\d+) points? de dégâts à un serviteur adverse aléatoire", "random_enemy_minion_damage", ""),
    (r"inflige (\d+) points? de dégâts à (deux|\d+) serviteurs adverses aléatoires", "random_enemy_minion_damage", ""),
    (r"renvoie un serviteur allié du champ de bataille et le place dans votre main", "return_own_minion", "friendly_unit"),
    (r"(prend) le contrôle d'un serviteur adverse aléatoire", "steal_random_enemy_minion", ""),
    (r"vous prenez le contrôle d'un serviteur adverse", "steal_enemy_minion", "enemy_unit"),
    (r"(vous) prenez le contrôle d'un serviteur adverse jusqu'à la fin de son tour\. "
     r"il ne peut pas attaquer pendant ce tour", "borrow_enemy_minion", "enemy_unit"),
    (r"invoque deux serviteurs aléatoires coûtant (\d+) cristaux", "summon_two_random_minions", ""),
    (r"(invoque) un serviteur avec provocation de votre deck", "summon_taunt_from_deck", ""),
    (r"(invoque) une copie 2/2 d'un autre serviteur de votre deck", "summon_minion_from_deck_copy", ""),
    (r"rend (\d+) pv à votre héros(?: ou héroïne)?", "heal_own_hero", ""),
    (r"rend (\d+) pv à l'ensemble des personnages alliés", "heal_team", ""),
    (r"(détruit) un serviteur adverse aléatoire", "destroy_random_enemy_minion", ""),
    (r"(vous) piochez un sort du sacré et un sort d'ombre", "draw_holy_and_shadow", ""),
    (r"(vous) piochez votre serviteur au coût le plus élevé", "draw_highest_cost_minion", ""),
    (r"inflige (\d+) points? de dégâts à tous les serviteurs si vous avez un dragon en main",
     "damage_all_units_if_dragon", ""),
    (r"inflige (\d+) points? de dégâts à chaque adversaire", "face", ""),
    (r"inflige (\d+) points? de dégâts à un serviteur\. s'il meurt, vous piochez une carte",
     "damage_kill_draw", "any_unit"),
    (r"détruit un serviteur\. rend (\d+) pv à votre héros", "destroy_heal_hero", "any_unit"),
    (r"détruit tous les serviteurs avec (\d+) atq ou plus", "destroy_high_attack", ""),
    (r"(détruit) l'ensemble des serviteurs et des lieux", "destroy_minions_locations", ""),
    (r"découvre un serviteur coûtant (\d+) cristaux et en invoque une copie 2/3", "ritual_of_life", ""),
    (r"(ressuscite) les serviteurs qui ont été réincarnés pendant cette partie\. "
     r"ils attaquent des serviteurs adverses aléatoires", "resurrect_reborn_attack", ""),
    (r"(détruit) chaque serviteur\. chaque (?:adversaire|joueur) obtient un sort coûtant 3 cristaux "
     r"qui réinvoque ses serviteurs", "slime_all_minions", ""),
    (r"rend (\d+) pv\. vous obtenez une carte sombre étreinte qui inflige 4 points de dégâts",
     "holy_embrace", "any_character"),
    (r"(déclenche) le râle d'agonie d'un serviteur allié aléatoire mort pendant cette partie",
     "replay_fallen_deathrattle", ""),
    (r"inflige (\d+) points? de dégâts à un personnage adverse aléatoire", "random_enemy_damage", ""),
    (r"vous piochez une carte\. son coût est réduit de \((\d+)\) cristaux", "draw_discounted", ""),
    (r"(confère) réincarnation à un serviteur allié\. s'il a déjà réincarnation, en invoque une copie",
     "grant_or_copy_reborn", "friendly_unit"),
    (r"(invoque) deux élémentaires 2/2 avec ruée", "summon_rush_elementals", ""),
    (r"(vous) piochez un serviteur\. donne \+2/\+2 aux bêtes dans votre main", "draw_minion_buff_beasts", ""),
    (r"vous piochez (\d+) serviteurs\. si vous avez 10 cristaux de mana ou plus, leur donne \+3/\+3",
     "draw_minions_buff_at_ten", ""),
    (r"dépensez jusqu'à (\d+) cadavres\. inflige 1 point de dégâts à chaque autre serviteur par cadavre dépensé",
     "corpse_group_damage", ""),
    (r"vous piochez (\d+) cartes?\. invoque deux sangsues 0/2", "draw_and_summon_leeches", ""),
    (r"inflige (\d+) points? de dégâts\. invoque une sangsue 0/2", "damage_and_summon_leech", "any_character"),
    (r"vous piochez (\d+) serviteurs et réinitialisez 5 cristaux de mana\. vous ne pouvez jouer que des serviteurs "
     r"jusqu'à la fin de votre tour", "arrival_old_gods", ""),
    (r"vous piochez un serviteur avec (\d+) atq", "draw_minion_by_attack", ""),
    (r"inflige (\d+) points? de dégâts\. invoque une hyène 1/1 avec ruée", "damage_and_summon_hyena", "any_character"),
    (r"gagne \+(\d+) pv pour chaque carte dans votre main", "buff_self_health_per_hand", ""),
    (r"dans (\d+) tours?, choisissez une capacité de c'thun à déclencher", "schedule_cthun", ""),
    (r"réduit le coût de c'thun de \((\d+)\) crist(?:al|aux)\. choisissez une capacité de c'thun à déclencher",
     "discount_and_choose_cthun", ""),
    (r"(choisissez) une capacité de c'thun à déclencher", "choose_cthun_ability", ""),
    (r"(si) c'thun était dans votre deck en début de partie, choisissez l'une de ses capacités à déclencher",
     "choose_cthun_if_started", ""),
    (r"(ajoute) un élémentaire 1/2 dans votre main", "add_flame_elemental", ""),
    (r"(ajoute) un sort projectiles? des arcanes dans votre main", "add_arcane_missiles", ""),
    (r"place (\d+) glands dans votre deck\. chaque fois que vous en piochez un, invoque un écureuil 2/1",
     "shuffle_acorns", ""),
    (r"vous piochez un serviteur coûtant \((\d+)\) cristaux ou plus", "draw_expensive_minion", ""),
    (r"donne \+(\d+) atq à tous les serviteurs de votre main", "buff_minion_hand_attack", ""),
    (r"(si) vous avez un sort d'ombre en main, gagne \+1/\+1", "buff_self_if_shadow", ""),
    (r"donne \+(\d+) atq à un serviteur pendant ce tour", "temporary_attack", "any_unit"),
    (r"donne \+(\d+) pv à un serviteur allié", "buff_health", "friendly_unit"),
    (r"inflige (\d+) points? de dégâts à votre héros(?: ou héroïne)?", "damage_own_hero", ""),
    (r"inflige (\d+) points? de dégâts à chaque héros ou héroïne", "damage_both_heroes", ""),
    (r"(copie) une carte du deck de votre adversaire et l'ajoute dans votre main", "copy_enemy_deck_card", ""),
    (r"(découvre) un serviteur de votre deck\. lui confère un sombre don", "discover_dark_gift", ""),
    (r"invoque un serviteur aléatoire avec provocation coûtant \((\d+)\) cristaux ou plus",
     "summon_random_taunt", ""),
    (r"remplit le plateau de votre adversaire de serviteurs aléatoires coûtant (\d+) cristal",
     "fill_enemy_board_random", ""),
    (r"(renvoie) dans votre main toutes les cartes dont votre héroïne ou héros s'est défaussé pendant cette partie\. "
     r"elles coûtent des pv au lieu de cristaux de mana", "return_discards_for_health", ""),
    (r"(invoque) un démon aléatoire de votre main et de votre deck", "summon_demons_from_hand_and_deck", ""),
    (r"(mélange) ensemble les mains des deux adversaires", "shuffle_both_hands", ""),
    (r"(place) chaque serviteur de votre main dans des bocaux 0/1 coûtant \(1\) (?:cristal|cristaux)\. "
     r"les bocaux doivent être brisés pour libérer les serviteurs\s*!", "jar_hand_minions", ""),
    (r"(détruit) un autre serviteur aléatoire\. recommence pour chaque dragon que vous avez en main",
     "destroy_others_for_dragons", ""),
    (r"(pendant) le reste de la partie, une fois que vous avez joué un serviteur avec râle d'agonie, en invoque une copie",
     "copy_played_deathrattles", ""),
    (r"(ajoute) les serviteurs engloutis dans votre main", "return_devoured_minions", ""),
    (r"(invoque) deux serviteurs avec râle d'agonie de votre deck\. ils s'affrontent\s*!",
     "summon_deathrattles_to_fight", ""),
    (r"(invoque) trois serviteurs ayant respectivement 0, 1 et 2 atq de votre deck\. gagne leurs caractéristiques",
     "summon_low_attack_and_gain_stats", ""),
    (r"vous équipe de porte-cendres (5)/3", "equip_ashbringer", ""),
    (r"jusqu'à (\d+) cadavres reprennent vie et deviennent des fantassins ressuscités 1/3 avec provocation",
     "raise_footmen", ""),
    (r"(détruit) un serviteur adverse aléatoire, un lieu et une arme", "destroy_enemy_permanent_types", ""),
    (r"donne \+(\d+)/\+\1 à chaque serviteur dans votre main et votre deck", "buff_hand_and_deck_minions", ""),
    (r"gagne (\d+) points? d'armure", "armor", ""),
    (r"inflige (\d+) points? de dégâts à tous les autres serviteurs", "damage_other_units", ""),
    (r"inflige (des) dégâts égaux à l'attaque de ce serviteur répartis aléatoirement entre tous les adversaires",
     "split_own_attack", ""),
    (r"(gagne) \+4/\+4 si vous avez 10 points d'armure ou plus", "buff_self_if_armor", ""),
    (r"(place) un arpenteur des prairies au fond de votre deck\. il coûte \(1\) crist(?:al|aux)",
     "shuffle_self_to_bottom", ""),
    (r"(pour) chaque sort du sacré dans votre deck, y place une copie avec jouée quand piochée",
     "copy_holy_spells", ""),
    (r"lance le sort au coût le plus élevé de votre main sous forme d'(?:une )?aura qui dure pendant (\d+) tours?",
     "ursol_aura", ""),
    (r"inflige (\d+) points? de dégâts", "damage", "any_character"),
    (r"inflige (\d+) points? de dégâts à un serviteur", "damage", "any_unit"),
    (r"inflige (\d+) points? de dégâts à un serviteur et vous piochez une carte", "damage_draw", "any_unit"),
    (r"inflige (\d+) points? de dégâts au héros adverse", "face", ""),
    (r"inflige (\d+) points? de dégâts à tous les serviteurs adverses", "enemy_board", ""),
    (r"inflige (\d+) points? de dégâts à (?:tous les|l'ensemble des) adversaires", "enemy_team", ""),
    (r"inflige (\d+) points? de dégâts à tous les personnages", "all_characters", ""),
    (r"inflige (\d+) points? de dégâts à (?:tous les|chaque|l'ensemble des) serviteurs?", "all_units", ""),
    (r"inflige (\d+) points? de dégâts à un serviteur indemne", "damage_undamaged", "any_unit"),
    (r"vous gagnez (\d+) points? d'armure\. vous piochez une carte", "armor_draw", ""),
    (r"vous gagnez (\d+) points? d'armure et piochez une carte", "armor_draw", ""),
    (r"inflige (\d+) points? de dégâts au héros ou à l'héroïne adverse", "face", ""),
    (r"inflige (\d+) points? de dégâts à tous les serviteurs adverses\. vous piochez une carte", "enemy_board_draw", ""),
    (r"rend (\d+) pv", "heal", "any_character"),
    (r"rend (\d+) pv à votre héros", "restore", ""),
    (r"rend (\d+) pv à tous les personnages alliés", "heal_team", ""),
    (r"vous piochez (\d+) cartes?", "draw", ""),
    (r"vous gagnez (\d+) points? d'armure", "armor", ""),
    (r"gagne (\d+) points? d'armure", "armor", ""),
    (r"vous gagnez (\d+) crist(?:al|aux) de mana", "ramp", ""),
    (r"donne \+(\d+) atq à votre héros pendant ce tour", "hero_attack", ""),
    (r"donne \+(\d+) atq à votre héros pendant ce tour\. vous piochez une carte", "hero_attack_draw", ""),
    (r"réinitialise (\d+) crist(?:al|aux) de mana", "refresh_mana", ""),
    (r"donne \+(\d+) atq à un serviteur", "buff_attack", "any_unit"),
    (r"(?:donne )?\+(\d+) pv et provocation(?: à un serviteur)?", "buff_taunt", "any_unit"),
    (r"(détruit) un serviteur adverse", "destroy", "enemy_unit"),
    (r"(gèle) un serviteur", "freeze", "any_unit"),
    (r"(gèle) un personnage", "freeze", "any_character"),
    (r"(gèle) un (?:personnage adverse|adversaire)", "freeze", "enemy_character"),
    (r"(gèle) un serviteur\. vous piochez une carte", "freeze_draw", "any_unit"),
    (r"(réduit) au silence un serviteur", "silence", "any_unit"),
    (r"(réduit) au silence un serviteur adverse", "silence", "enemy_unit"),
    (r"(réduit) au silence tous les serviteurs adverses", "silence_enemy", ""),
    (r"(réduit) au silence tous les serviteurs adverses\. vous piochez une carte", "silence_enemy_draw", ""),
    (r"(détruit) chaque serviteur", "destroy_all", ""),
    (r"(découvre) une carte de votre deck", "discover_deck", ""),
    (r"(découvre) une autre carte de votre deck et la rend temporaire", "discover_temporary", ""),
    (r"(donne) 2 bananes à votre adversaire", "give_bananas", ""),
    (r"vous piochez (\d+) cartes?\. si des serviteurs sont piochés, porte leur atq et leurs pv à 2",
     "draw_small_minions", ""),
    (r"(vous) piochez un sort qui se trouvait dans votre deck en début de partie et un sort qui ne s'y trouvait pas",
     "draw_starting_and_added_spells", ""),
    (r"(les) nombres sur cette carte sont égaux au montant de cristaux de mana qu'il vous reste\. invoque un soldat 1/1 avec bouclier divin",
     "march_to_war", ""),
    (r"(une) fois que vous avez lancé un sort du sacré, invoque un soldat aux caractéristiques équivalentes à son coût et avec bouclier divin\. dure 3 tours",
     "oathbinder_aura", ""),
    (r"inflige (\d+) points? de dégâts à chaque serviteur adverse\. place la carte rétorsion finale dans votre deck",
     "sun_reckoning", ""),
    (r"les sorts de votre adversaire coûtent \((\d+)\) crist(?:al|aux) de plus au prochain tour",
     "next_enemy_spell_tax", ""),
    (r"(donne) l'atq de ce serviteur à votre héros ou héroïne pendant ce tour",
     "give_own_attack_to_hero", ""),
    (r"inflige (\d+) points? de dégâts répartis de façon aléatoire entre (?:chaque adversaire|les adversaires|tous les adversaires)",
     "split_enemy_damage", ""),
    (r"au début de votre prochain tour, inflige (\d+) points? de dégâts répartis de façon aléatoire entre chaque adversaire",
     "schedule_split_damage", ""),
    (r"(au) début de votre prochain tour, invoque un naga 3/3 avec provocation",
     "schedule_sea_naga", ""),
    (r"inflige (\d+) points? de dégâts à un serviteur\. si vous avez gagné de l'armure pendant ce tour, le détruit à la place",
     "damage_or_destroy_if_armor", "any_unit"),
    (r"les sorts de votre adversaire coûtent \((\d+)\) crist(?:al|aux) de plus\. dure 2 tours adverses",
     "resistance_aura", ""),
    (r"vous gagnez un cristal de mana temporaire au début de votre tour\. dure (\d+) tours",
     "acceleration_aura", ""),
    (r"à la fin de votre tour, invoque un dragon 3/5 avec provocation\. dure (\d+) tours",
     "chronological_aura", ""),
    (r"si vous contrôlez une aura, inflige (\d+) points? de dégâts à chaque adversaire",
     "enemy_team_if_aura", ""),
    (r"inflige (\d+) points? de dégâts à un serviteur blessé\. ce sort revient dans votre main avec l'excédent de dégâts",
     "torch_overkill", "wounded_unit"),
    (r"vous gagnez (\d+) points? d'armure\. dans 2 tours, convertit votre total d'armure en un golem avec provocation et aux caractéristiques équivalentes",
     "armor_to_golem", ""),
    (r"à chaque tour, au lieu de piocher, vous découvrez une carte de votre deck\. elle coûte \((\d+)\) crist(?:al|aux) de moins\. détruit les deux autres choix",
     "discover_instead_of_draw", ""),
    (r"inflige (\d+) points? de dégâts à chaque adversaire indemne", "undamaged_enemies", ""),
    (r"(?:les points de vie de tous les serviteurs passent à) (\d+)", "set_all_health", ""),
    (r"donne \+(\d+) pv à un serviteur\. vous piochez une carte", "buff_health_draw", "any_unit"),
    (r"(rend) tous ses pv à un serviteur\. vous piochez une carte", "heal_full_draw", "any_unit"),
    (r"inflige (\d+) points? de dégâts à un serviteur\. vous piochez une carte s'il survit",
     "damage_survives_draw", "any_unit"),
    (r"(détruit) l'arme de votre adversaire", "destroy_enemy_weapon", ""),
    (r"(votre) adversaire invoque un serviteur aléatoire de sa main", "enemy_summon_from_hand", ""),
    (r"le prochain sort que vous lancez pendant ce tour coûte \((\d+)\) crist(?:al|aux) de moins",
     "next_spell_discount", ""),
)

KEYWORDS = frozenset({
    "TAUNT", "CHARGE", "RUSH", "DIVINE_SHIELD", "WINDFURY", "MEGA_WINDFURY",
    "POISONOUS", "LIFESTEAL", "STEALTH", "REBORN", "ELUSIVE", "IMMUNE",
})
_KEYWORD_TEXT = {
    "provocation", "charge", "ruée", "bouclier divin", "furie des vents",
    "toxicité", "vol de vie", "camouflage", "réincarnation", "insaisissable",
    "insensible", "méga-furie des vents",
}
_MINION_TEXT_LABELS = (
    "cri de guerre", "râle d'agonie", "combo", "marginal", "exaltation", "corruption",
    "colossal", "début de partie", "choix des armes", "surcharge",
)


def _wrapped_minion_lines(text: str) -> list[str]:
    result: list[str] = []
    for raw in text.splitlines():
        line = " ".join(raw.split())
        if not line:
            continue
        previous = result[-1].casefold() if result else ""
        is_new_section = any(line.casefold().startswith(label) for label in _MINION_TEXT_LABELS)
        previous_is_keyword = (
            all(part.strip(" .") in _KEYWORD_TEXT for part in previous.split(","))
            or bool(re.fullmatch(r"colossal\s*:?\s*\+\d+", previous))
        )
        previous_ends_clause = bool(previous and re.search(r"[.!?;]$", previous))
        if result and not is_new_section and not previous_is_keyword and not previous_ends_clause:
            result[-1] = f"{result[-1]} {line}"
        else:
            result.append(line)
    return result


_CHOICE_OPTIONS = {
    "invoque deux graineffrois en sommeil": Spell("summon_dreadseeds", 2),
    "invoque deux champions gelés 0/1": Spell("summon", 2, token="ICC_838t"),
    "invoque quatre ombres 3/2. chacune gagne deux effets bonus aléatoires":
        Spell("summon_bonus_shades", 4, token="TIME_610t2", extra=2),
    "place 3 copies de cette carte dans votre deck": Spell("shuffle_jade_idols", 3, token="CFM_602"),
    "invoque un bourbeur 2/4 avec provocation": Spell("summon", 1, token="REV_012t"),
    "invoque une gelée 1/2 avec provocation": Spell("summon", 1, token="FP1_012t"),
    "invoque une tombaile 8/8 avec ruée": Spell("summon", 1, token="REV_375t"),
    "invoque un squelette 8/8 si c'est le tour de votre adversaire":
        Spell("summon_on_enemy_turn", 1, token="ICC_019t"),
    "invoque un amas 2/2 avec toxicité et un amas 2/2 avec provocation":
        Spell("summon_list", 0, summon_cards=("TLC_468t1", "TLC_468t2")),
    "invoque baine sabot-de-sang avec 5/5": Spell("summon", 1, token="EX1_110t"),
    "invoque deux arbrisseaux 1/1": Spell("summon", 2, token="duel_sapling"),
    "invoque une panthère 3/2": Spell("summon", 1, token="duel_panther"),
    "invoque un tréant 2/2": Spell("summon", 1, token="duel_treant"),
    "invoque cinq tréants 2/2": Spell("summon", 5, token="duel_treant"),
    "invoque trois loups 2/3 avec provocation": Spell("summon", 3, token="duel_wolf"),
    "invoque deux faucons 4/3 avec furie des vents": Spell("summon", 2, token="duel_falcon"),
    "invoque deux fourmis 1/1": Spell("summon", 2, token="duel_ant"),
    "invoque deux murlocs 1/1": Spell("summon", 2, token="duel_murloc"),
    "vous piochez votre carte au coût le plus bas": Spell("draw_low", 1),
    "votre carte au coût le plus élevé": Spell("draw_high", 1),
}
_LOCATIONS = {
    "JAIL_511": Spell("summon_hand_size_demon_and_fight", 0, token="JAIL_511t"),
    "JAIL_877": Spell("summon_draw_rat", 1),
    "ETC_449": Spell("heal_team", 3),
    "REV_983": Spell("set_stats", 3, "any_unit"),
    "REV_990": Spell("damage_buff", 1, "any_unit"),
}


_DRAW_TRIBES = {
    "bête": "BEAST", "dragon": "DRAGON", "murloc": "MURLOC", "méca": "MECHANICAL",
    "pirate": "PIRATE", "démon": "DEMON", "mort-vivant": "UNDEAD", "naga": "NAGA",
    "élémentaire": "ELEMENTAL", "totem": "TOTEM", "huron": "QUILBOAR", "draeneï": "DRAENEI",
}
_SPELL_SCHOOLS = {
    "des arcanes": "ARCANE", "de feu": "FIRE", "de givre": "FROST", "du sacré": "HOLY",
    "de nature": "NATURE", "d'ombre": "SHADOW", "de fiel": "FEL",
}
_SPELL_CLASSES = {f"de {name.casefold()}": key for key, name in CLASS_NAMES.items() if key != "NEUTRAL"}
_DRAW_KEYWORDS = {
    "râle d'agonie": "DEATHRATTLE", "ruée": "RUSH", "bouclier divin": "DIVINE_SHIELD",
    "provocation": "TAUNT", "charge": "CHARGE", "furie des vents": "WINDFURY",
    "vol de vie": "LIFESTEAL", "réincarnation": "REBORN", "camouflage": "STEALTH",
}


def _parse_spell(text: str, *, minion_timing: str = "") -> Spell | None:
    assemble = re.fullmatch(
        r"vous assemblez (?:un |une )?(serviteur|serviteur mage|bête|méca)"
        r"(?: coûtant \((\d+)\) crist(?:al|aux)| coûtant (\d+) crist(?:al|aux))?"
        r"(?: avec provocation| avec râle d'agonie| avec un effet à la fin de votre tour)?\.?",
        text,
    )
    if assemble:
        kind, parenthesized_cost, cost = assemble.groups()
        amount = int(parenthesized_cost or cost or 0)
        token = {"serviteur mage": "class:MAGE", "bête": "tribe:BEAST", "méca": "tribe:MECHANICAL"}.get(kind, "")
        if "avec provocation" in text:
            token = f"{token} taunt".strip()
        elif "avec râle d'agonie" in text:
            token = f"{token} deathrattle".strip()
        elif "avec un effet à la fin de votre tour" in text:
            token = f"{token} end_turn".strip()
        return Spell("assemble", amount, token=token)
    if text.rstrip(".") == "invoque un totem de base aléatoire":
        return Spell("summon_random_totem", 1)
    if text.rstrip(".") == "ajoute un sort boule de feu dans votre main":
        return Spell("add_token_to_hand", 1, token="CS2_029")
    if match := re.fullmatch(
        r"gagne \+(\d+)/\+(\d+) pour chaque autre carte que vous avez jouée pendant ce tour\.?", text
    ):
        return Spell("combo_stats_from_cards", int(match[1]), extra=int(match[2]))
    if text.rstrip(".") == "invoque un bandit défias 2/1":
        return Spell("summon", 1, token="duel_defias_bandit")
    if text.rstrip(".") in {"vous vous défaussez de deux cartes aléatoires",
                            "vous vous défaussez de 2 cartes aléatoires"}:
        return Spell("discard_own_random", 2)
    if match := re.fullmatch(
        r"le prochain secret que vous jouez pendant ce tour coûte \((\d+)\) crist(?:al|aux)\.?", text
    ):
        return Spell("next_card_type_discount", int(match[1]), token="secret:set")
    if match := re.fullmatch(
        r"la prochaine carte avec combo que vous jouez pendant ce tour coûte \((\d+)\) crist(?:al|aux) de moins\.?",
        text,
    ):
        return Spell("next_card_type_discount", int(match[1]), token="combo:reduce")
    if match := re.fullmatch(
        r"le prochain élémentaire que vous jouez coûte \((\d+)\) crist(?:al|aux) de moins\.?", text
    ):
        return Spell("next_card_type_discount", int(match[1]), token="ELEMENTAL:reduce")
    if match := re.fullmatch(r"(?:vous )?découvre une carte de (.+)", text.rstrip(".")):
        class_names = {
            "chasseur": "HUNTER", "paladin": "PALADIN", "guerrier": "WARRIOR",
            "druide": "DRUID", "voleur": "ROGUE", "chaman": "SHAMAN",
            "mage": "MAGE", "prêtre": "PRIEST", "démoniste": "WARLOCK",
        }
        names = re.split(r"\s*,\s*|\s+ou\s+", match[1])
        classes = tuple(class_names[name] for name in names if name in class_names)
        if len(classes) in {2, 3} and len(classes) == len(names):
            return Spell("discover_classes", 3, token=" ".join(classes))
    if text.rstrip(".") == "confère un cristal de mana vide aux deux adversaires":
        return Spell("both_empty_mana", 1)
    if text.rstrip(".") == "vous gagnez des cristaux de mana vide jusqu'à ce que vous et votre adversaire ayez le même nombre de cristaux de mana":
        return Spell("equalize_empty_mana", 0)
    if match := re.fullmatch(r"vous gagnez un cristal de mana temporaire\.?", text):
        return Spell("temporary_mana", 1)
    if match := re.fullmatch(r"vous gagnez (\d+) cristal(?:s)? de mana vide\.?", text):
        return Spell("gain_empty_mana", int(match[1]))
    if match := re.fullmatch(r"inflige (\d+) points? de dégâts répartis de façon aléatoire entre tous les autres personnages\.?", text):
        return Spell("random_damage_others", int(match[1]))
    if match := re.fullmatch(r"vous piochez un serviteur aléatoire\. il gagne \+(\d+) aux dégâts des sorts\.?", text):
        return Spell("draw_spell_damage_minion", int(match[1]))
    if minion_timing == "râle d'agonie":
        if match := re.fullmatch(r"place (\d+) ([\w’'-]+) (\d+)/(\d+) dans le deck de l'adversaire\.?", text):
            return Spell("shuffle_enemy_tokens", int(match[1]), token=match[2], extra=int(match[3]) * 100 + int(match[4]))
        if match := re.fullmatch(r"vous obtenez une carte aléatoire \(de la classe de votre adversaire\)\.?", text):
            return Spell("generate_enemy_class_card", 1)
        if match := re.fullmatch(r"vous obtenez une copie d'un serviteur aléatoire différent avec râle d'agonie dans votre main\.?", text):
            return Spell("generate_deathrattle_minion", 1)
        if match := re.fullmatch(r"vous obtenez un sort coûtant (\d+) crist(?:al|aux) qui inflige un montant de dégâts égal à l'atq de ce serviteur\.?", text):
            return Spell("generate_damage_spell_by_source_attack", int(match[1]))
    if match := re.fullmatch(r"vous piochez (un|\d+) sorts? (.+)\.?", text.rstrip(".")):
        if school := _SPELL_SCHOOLS.get(match[2]):
            return Spell("draw_matching_cards", 1 if match[1] == "un" else int(match[1]), token=f"school:{school}")
    if match := re.fullmatch(r"vous piochez jusqu'à avoir (\d+) cartes en main\.?", text):
        return Spell("draw_to_hand_size", int(match[1]))
    if match := re.fullmatch(r"donne ([+-]\d+) atq à un serviteur pendant ce tour\.?", text):
        return Spell("temporary_attack", int(match[1]), "any_unit")
    if text.rstrip(".") == "inverse l'ordre de votre deck":
        return Spell("reverse_deck", 0)
    if text.rstrip(".") == "retire la carte du dessus du deck de votre adversaire":
        return Spell("remove_enemy_top_cards", 1)
    if match := re.fullmatch(r"donne \+(\d+) atq à votre arme\.?", text):
        return Spell("buff_weapon_attack", int(match[1]))
    if match := re.fullmatch(r"donne \+(\d+)/\+(\d+) à un serviteur\.?", text):
        return Spell("buff_unit", int(match[1]), "any_unit", extra=int(match[2]))
    if match := re.fullmatch(
        r"confère provocation et \+(\d+)/\+(\d+) à un serviteur\.?", text
    ):
        return Spell("buff_unit", int(match[1]), "any_unit", token="TAUNT", extra=int(match[2]))
    if minion_timing == "cri de guerre":
        if match := re.fullmatch(r"vous gagnez (\d+) points? d'armure\.?", text):
            return Spell("armor", int(match[1]))
        if match := re.fullmatch(r"rend (\d+) pv à votre héros ou héroïne et lui confère bouclier divin\.?", text):
            return Spell("heal_and_shield_hero", int(match[1]))
        if text.rstrip(".") == "invoque un totem de base aléatoire":
            return Spell("summon_random_totem", 1)
        if text.rstrip(".") == "inflige des dégâts d'un montant égal à l'atq de votre héros ou héroïne à un serviteur adverse":
            return Spell("damage_hero_attack", 0, "enemy_unit")
        if match := re.fullmatch(r"si vous êtes équipé d'une arme, inflige (\d+) points? de dégâts\.?", text):
            return Spell("conditional_effect", 0, token="weapon", steps=(Spell("damage", int(match[1]), "enemy_character"),))
        if match := re.fullmatch(r"vous piochez une carte avec surcharge\.?", text):
            return Spell("draw_matching_cards", 1, token="mechanic:OVERLOAD")
        if match := re.fullmatch(r"vous découvrez une carte de mage, prêtre ou démoniste\.?", text):
            return Spell("discover_classes", 3, token="MAGE PRIEST WARLOCK")
        if text.rstrip(".") == "vous découvrez un démon":
            return Spell("discover_tribe", 3, token="DEMON")
        if text.rstrip(".") == "vous découvrez un sort du sacré":
            return Spell("discover_school", 3, token="HOLY")
        if text.rstrip(".") == "échange l'atq et les pv d'un serviteur":
            return Spell("swap_stats", 0, "any_unit")
        if text.rstrip(".") == "gèle ce serviteur":
            return Spell("freeze_source", 0)
        if match := re.fullmatch(r"(?:s'inflige|inflige) (\d+) points? de dégâts( à ce serviteur)?\.?", text):
            if text.startswith("s'inflige") or match[2]:
                return Spell("damage_source", int(match[1]))
        if text.rstrip(".") == "gagne des points d'attaque d'un montant équivalent à ceux de votre arme":
            return Spell("source_attack_from_weapon", 0)
        if text.rstrip(".") == "confère provocation aux serviteurs adjacents":
            return Spell("buff_adjacent", 0, token="TAUNT")
        if match := re.fullmatch(
            r"donne \+(\d+)(?:/\+(\d+))?((?: et provocation)| pv)? aux serviteurs adjacents\.?", text
        ):
            stats = (0, int(match[1])) if match[3] == " pv" else (int(match[1]), int(match[2] or 0))
            if match[2] or match[3] == " pv":
                return Spell("buff_adjacent", stats[0], extra=stats[1], token="TAUNT" if match[3] == " et provocation" else "")
        if match := re.fullmatch(
            r"donne \+(\d+)(?:/\+(\d+)| atq)(?: et (provocation|ruée))? à (?:un|une) ([a-zéèêû-]+) alli(?:é|ée)\.?",
            text,
        ):
            attack, health, keyword, tribe_name = match.groups()
            tribe = _DRAW_TRIBES.get(tribe_name)
            target = {"BEAST": "friendly_beast", "MECHANICAL": "friendly_mech", "DRAGON": "friendly_dragon",
                      "DEMON": "friendly_demon", "MURLOC": "friendly_murloc"}.get(tribe, "friendly_unit")
            return Spell("buff_unit", int(attack), target,
                         token={"provocation": "TAUNT", "ruée": "RUSH"}.get(keyword, ""), extra=int(health or 0))
        if match := re.fullmatch(r"donne \+(\d+) atq à un serviteur allié\.?", text):
            return Spell("buff_attack", int(match[1]), "friendly_unit")
        if text.rstrip(".") == "confère bouclier divin à un serviteur allié":
            return Spell("buff_unit", 0, "friendly_unit", token="DIVINE_SHIELD")
        if text.rstrip(".") == "choisit une bête alliée et en invoque une copie":
            return Spell("copy_target_minion", 0, "friendly_beast")
        if match := re.fullmatch(r"si ([^,]+), (.+)", text):
            condition, body = match.groups()
            check = {
                "vous avez un dragon en main": "hand_tribe:DRAGON",
                "vous contrôlez un secret": "secret",
                "vous contrôlez un lieu": "location",
                "vous contrôlez un méca": "board_tribe:MECHANICAL",
                "vous contrôlez un autre méca": "other_board_tribe:MECHANICAL",
                "vous ne contrôlez pas d'autres serviteurs": "only_source",
                "un serviteur allié est mort pendant ce tour": "friendly_death",
                "vous avez équipé votre héros ou héroïne d'une arme": "weapon",
                "vous avez joué un élémentaire au tour précédent": "previous_turn_minion_type:ELEMENTAL",
                "votre deck ne contient pas de cartes en double": "deck_no_duplicates",
                "votre deck de départ ne contenait pas de cartes en double": "starting_deck_no_duplicates",
                "votre deck ne contient aucune carte neutre": "deck_no_neutral",
                "votre deck ne contient que des cartes de coût impair": "deck_odd_cost",
                "votre deck ne contient que des cartes de coût pair": "deck_even_cost",
                "vous avez lancé un sort au tour précédent": "cast_spell_previous_turn",
                "vous avez lancé un sort avec cette carte en main": "spell_cast_while_held:1",
                "vous avez lancé un sort du sacré avec cette carte en main": "school_spell_cast_while_held:HOLY",
                "vous avez des cristaux de mana en surcharge": "overload_locked",
                "vous avez un pirate": "hand_tribe:PIRATE",
                "vous avez un sort du sacré en main": "hand_school:HOLY",
                "vous avez utilisé votre pouvoir héroïque pendant ce tour": "hero_power_this_turn",
                "votre héros a des points d'armure": "armor_positive",
                "votre héros a attaqué pendant ce tour": "hero_attacked_this_turn",
                "vous contrôlez un serviteur camouflé": "board_stealth",
                "vous contrôlez un serviteur gelé": "board_frozen",
                "vous contrôlez un murloc": "board_tribe:MURLOC",
                "vous contrôlez un autre murloc": "other_board_tribe:MURLOC",
                "vous contrôlez un autre méca": "other_board_tribe:MECHANICAL",
                "vous contrôlez un méca": "board_tribe:MECHANICAL",
                "vous contrôlez un serviteur avec dégâts des sorts": "board_spell_damage",
                "ce serviteur est seul sur le champ de bataille": "only_source",
                "vous êtes équipé d'une arme": "weapon",
            }.get(condition, "")
            if match := re.fullmatch(r"vous avez lancé (un|deux|trois|\d+) sorts? avec cette carte en main", condition):
                count = {"un": 1, "deux": 2, "trois": 3}.get(match[1], int(match[1]) if match[1].isdigit() else 1)
                check = f"spell_cast_while_held:{count}"
            if match := re.fullmatch(r"vous avez (\d+) crist(?:al|aux) de mana", condition):
                check = f"max_mana_min:{match[1]}"
            elif match := re.fullmatch(r"votre deck contient (\d+) cartes? ou moins", condition):
                check = f"deck_size_max:{match[1]}"
            elif match := re.fullmatch(r"vous avez lancé (\d+) sorts? pendant ce tour", condition):
                check = f"spells_this_turn:{match[1]}"
            elif re.fullmatch(r"vous avez lancé un sort de (sacré|fiel|nature|givre|ombre|arcanes) pendant ce tour", condition):
                school_name = re.fullmatch(
                    r"vous avez lancé un sort de (sacré|fiel|nature|givre|ombre|arcanes) pendant ce tour", condition
                )[1]
                school_code = {"sacré": "HOLY", "fiel": "FEL", "nature": "NATURE", "givre": "FROST",
                               "ombre": "SHADOW", "arcanes": "ARCANE"}[school_name]
                check = f"spell_school_this_turn:{school_code}"
            elif match := re.fullmatch(r"vous contrôlez un serviteur avec (\d+) atq ou plus", condition):
                check = f"board_attack_min:{match[1]}"
            elif re.fullmatch(r"vous contrôlez (\d+) serviteurs avec (\d+) pv", condition):
                match_count = re.fullmatch(r"vous contrôlez (\d+) serviteurs avec (\d+) pv", condition)
                check = f"board_health_count:{match_count[2]}:{match_count[1]}"
            elif match := re.fullmatch(r"ce serviteur a un coût de \((\d+)\)", condition):
                check = f"source_cost:{match[1]}"
            if check.startswith("previous_turn_minion_type:"):
                check, tribe = check.split(":", 1)
                check = "previous_turn_minion_type"
            else:
                tribe = ""
            threshold = 0
            if limit := re.fullmatch(r"votre deck contient (\d+) cartes ou plus", condition):
                check, threshold = "deck_minimum", int(limit[1])
            elif limit := re.fullmatch(r"vous avez (\d+) pv ou moins", condition):
                check, threshold = "hero_health_maximum", int(limit[1])
            action = _parse_spell(body, minion_timing=minion_timing) if check else None
            if action and not action.corpse_cost:
                return Spell("conditional_effect", threshold, action.targets,
                             token=f"{check}:{tribe}" if tribe else check, steps=(action,))
        if match := re.fullmatch(r"(.+?)\s+si (vous avez un dragon en main)\.?", text):
            return _parse_spell(f"si {match[2]}, {match[1]}", minion_timing=minion_timing)
        if match := re.fullmatch(r"gagne \+(\d+) atq et provocation\.?", text):
            return Spell("buff_source_minion", int(match[1]), token="TAUNT")
        if match := re.fullmatch(
            r"gagne \+(\d+)/\+(\d+)(?: et (invoque une copie de ce serviteur|ruée))?\.?", text
        ):
            attack, health, bonus = match.groups()
            action = Spell("buff_source_minion", int(attack), extra=int(health), token="RUSH" if bonus == "ruée" else "")
            if bonus == "invoque une copie de ce serviteur":
                return Spell("sequence", 0, steps=(action, Spell("copy_source_minion", 1)))
            return action
        if text.rstrip(".") in {"gagne provocation et bouclier divin", "confère provocation et bouclier divin"}:
            return Spell("buff_source_minion", 0, token="TAUNT DIVINE_SHIELD")
        if text.rstrip(".") == "en invoque une copie":
            return Spell("copy_source_minion", 1)
    if match := re.fullmatch(
        r"réduit de \((\d+)\) crist(?:al|aux) le coût d'un(?:e)? (.+?) aléatoire de votre main\.?", text
    ):
        amount, category = match.groups()
        if category.startswith("sort ") and (school := _SPELL_SCHOOLS.get(category.removeprefix("sort "))):
            return Spell("discount_filtered_hand", int(amount), token=f"school:{school}")
        if tribe := _DRAW_TRIBES.get(category):
            return Spell("discount_filtered_hand", int(amount), token=f"tribe:{tribe}")
    if match := re.fullmatch(
        r"(?:vous obtenez|ajoute) (un|une|deux|trois|\d+) (.+?) aléatoires?"
        r"(?: dans votre main)?(?:\. (?:(?:réduit (?:son|leur) coût de|son coût est réduit de) \((\d+)\) crist(?:al|aux)"
        r"|ils? coûte(?:nt)? \((\d+)\) crist(?:al|aux) de moins))?\.?", text
    ):
        quantity, category, discount, cheaper = match.groups()
        spell_filter = re.fullmatch(r"sorts? (.+)", category)
        pool = ""
        if spell_filter:
            qualifier = spell_filter[1]
            if qualifier in _SPELL_SCHOOLS:
                pool = {
                    "HOLY": "holy_spell", "NATURE": "nature_spell", "SHADOW": "shadow_spell", "FEL": "fel_spell",
                }.get(_SPELL_SCHOOLS[qualifier], f"random_school:{_SPELL_SCHOOLS[qualifier]}")
            elif qualifier in _SPELL_CLASSES:
                pool = f"random_class_spell:{_SPELL_CLASSES[qualifier]}"
        elif tribe := _DRAW_TRIBES.get(category.rstrip("s")):
            pool = {"DRAGON": "dragon", "DEMON": "random_demon", "BEAST": "random_beast",
                    "PIRATE": "random_pirate", "MURLOC": "random_murloc"}.get(tribe, f"random_tribe:{tribe}")
        if pool:
            count = int(quantity) if quantity.isdigit() else {"un": 1, "une": 1, "deux": 2, "trois": 3}[quantity]
            return Spell("generate_filtered_cards", count, token=pool, extra=int(discount or cheaper or 0))
    if match := re.fullmatch(
        r"invoque un serviteur (?:coûtant \((\d+)\) crist(?:al|aux) ou moins de votre deck|"
        r"de votre deck coûtant \((\d+)\) crist(?:al|aux) ou moins)\.?", text
    ):
        return Spell("summon_from_deck", int(match[1] or match[2]))
    if minion_timing == "cri de guerre":
        if text.rstrip(".") == "invoque une copie de ce serviteur":
            return Spell("copy_source_minion", 1)
        if text.rstrip(".") == "invoque une copie de ce serviteur à la fin de votre tour":
            return Spell("ooze_end_turn_copy", 1)
        if match := re.fullmatch(r"si ce serviteur a (\d+) atq ou plus, en invoque une copie\.?", text):
            return Spell("copy_source_minion", 1, extra=int(match[1]))
        if match := re.fullmatch(r"gagne \+(\d+) atq\.?", text):
            return Spell("buff_source_minion", int(match[1]))
    if match := re.fullmatch(
        r"donne \+(\d+)/\+(\d+) à un (autre )?(serviteur|[a-zéèêû-]+) allié (blessé )?aléatoire\.?", text
    ):
        attack, health, other, category, wounded = match.groups()
        tribe = _DRAW_TRIBES.get(category)
        if (category == "serviteur" or tribe) and (not other or minion_timing == "end_turn"):
            filters = (f"tribe:{tribe}" if tribe else "", "other" if other else "", "wounded" if wounded else "")
            return Spell("buff_filtered_ally", int(attack), extra=int(health), token=" ".join(filter(None, filters)))
    if text.rstrip(".") == "détruit tous les serviteurs":
        return Spell("destroy_all", 0)
    if match := re.fullmatch(r"vous piochez une carte\. elle coûte \((\d+)\) crist(?:al|aux) de moins\.?", text):
        return Spell("draw_discounted", int(match[1]))
    if match := re.fullmatch(
        r"donne \+(\d+)/\+(\d+) à (?:chaque serviteur|tous les serviteurs) (?:dans|de) votre main\.?", text
    ):
        return Spell("buff_minion_hand", int(match[1]), extra=int(match[2]))
    if match := re.fullmatch(
        r"donne \+(\d+)/\+(\d+) à un serviteur aléatoire (?:dans|de) votre main\.?", text
    ):
        return Spell("buff_random_hand_minion", int(match[1]), extra=int(match[2]))
    if match := re.fullmatch(r"vous obtenez (une|\d+) cartes? la pièce\.?", text):
        return Spell("add_token_to_hand", 1 if match[1] == "une" else int(match[1]), token="duel_coin")
    if re.fullmatch(r"déclenche le râle d'agonie d'un serviteur allié\.?", text):
        return Spell("trigger_friendly_deathrattle", 0, "friendly_deathrattle")
    if match := re.fullmatch(r"donne \+(\d+)/\+(\d+), réincarnation et provocation à un serviteur\.?", text):
        return Spell("buff_and_grant_reborn", int(match[1]), "any_unit", extra=int(match[2]))
    text = re.sub(r"\|4\(([^,]+),[^)]+\)", r"\1", text)
    if match := re.fullmatch(
        r"invoque (un|deux|trois|\d+) serviteurs? aléatoires? coûtant (\d+) crist(?:al|aux)"
        r"(?: de mana)?( et lui confère provocation)?\.?", text
    ):
        count, cost, grant = match.groups()
        amount = int(count) if count.isdigit() else {"un": 1, "deux": 2, "trois": 3}[count]
        return Spell("summon_filtered_cost", int(cost), token="grant_taunt" if grant else "", extra=amount)
    if match := re.fullmatch(
        r"invoque (?:(un|deux|trois|\d+|des) )?serviteurs aléatoires( avec provocation)? "
        r"coûtant respectivement (.+?)\.?", text
    ):
        count, taunt, costs = match.groups()
        parts = re.split(r", | et ", costs)
        amounts = [re.fullmatch(r"(\d+)(?: crist(?:al|aux)(?: de mana)?)?", part) for part in parts]
        if len(amounts) > 1 and all(amounts):
            expected = int(count) if count and count.isdigit() else {"un": 1, "deux": 2, "trois": 3}.get(count)
            if expected is None or expected == len(amounts):
                return Spell("sequence", 0, steps=tuple(
                    Spell("summon_filtered_cost", int(cost[1]), token="taunt_pool" if taunt else "", extra=1)
                    for cost in amounts
                ))
    if match := re.fullmatch(
        r"(vous piochez .+?)\. (?:lui donne \+(\d+)/\+(\d+)|il coûte \((\d+)\) crist(?:al|aux) de moins)\.?", text
    ):
        draw = _parse_spell(match[1], minion_timing=minion_timing)
        if draw and draw.kind == "draw_matching_cards" and draw.amount == 1:
            return replace(draw, extra=int(match[4] or 0),
                           drawn_stat_bonus=(int(match[2] or 0), int(match[3] or 0)))
    if text.startswith("vous piochez ") and " et " in text:
        clauses = re.split(r", | et ", text.removeprefix("vous piochez ").rstrip("."))
        tribes = [re.fullmatch(r"(?:un|une) (.+)", clause) for clause in clauses]
        if all(tribe and tribe[1] in _DRAW_TRIBES for tribe in tribes):
            return Spell("sequence", 0, steps=tuple(
                Spell("draw_matching_cards", 1, token=f"tribe:{_DRAW_TRIBES[tribe[1]]}") for tribe in tribes
            ))
    if match := re.fullmatch(
        r"vous piochez (un|une|deux|\d+) (.+?)(?: (?:de votre|dans votre) deck)?\.?", text
    ):
        number, criterion = match.groups()
        amount = int(number) if number.isdigit() else 2 if number == "deux" else 1
        tribe = _DRAW_TRIBES.get(criterion) or _DRAW_TRIBES.get(criterion.removesuffix("s"))
        if tribe:
            return Spell("draw_matching_cards", amount, token=f"tribe:{tribe}")
        if criterion.startswith("serviteur avec "):
            traits = re.split(r", | et ", criterion.removeprefix("serviteur avec "))
            if all(trait in _DRAW_KEYWORDS for trait in traits):
                return Spell("draw_matching_cards", amount, token="keywords",
                             summon_cards=tuple(_DRAW_KEYWORDS[trait] for trait in traits))
    if text.rstrip(".") == "et une arme":
        return Spell("draw_matching_cards", 1, token="weapon")
    if token := _CHOICE_OPTIONS.get(text.rstrip(".")):
        return token
    if match := re.fullmatch(r"donne \+(\d+)/\+(\d+)( et provocation)? à vos serviteurs\.?", text):
        return Spell("buff_team_taunt" if match[3] else "buff_team", int(match[1]), extra=int(match[2]))
    if match := re.fullmatch(r"(\d+) points? d'armure\.?", text):
        return Spell("armor", int(match[1]))
    if match := re.fullmatch(
        r"dépensez (\d+) cadavres? pour infliger (\d+) points? de dégâts à un serviteur\.?", text
    ):
        return Spell("damage", int(match[2]), "any_unit", corpse_cost=int(match[1]))
    if text.rstrip(".") in {"vous piochez une carte", "vous en piochez une autre"}:
        return Spell("draw", 1)
    if text.rstrip(".") == "chaque adversaire pioche une carte":
        return Spell("enemy_draw", 1)
    if text.rstrip(".") == "vous obtenez deux sorts d'ombre aléatoires":
        return Spell("generate_shadow_spells", 2)
    if text.rstrip(".") in {
        "vous obtenez trois copies 1/1 de serviteurs légendaires aléatoires. ils coûtent (1) cristal",
        "vous obtenez trois copies 1/1 de serviteurs légendaires aléatoires. ils coûtent (1) cristaux",
    }:
        return Spell("generate_legendary_copies", 3)
    if text.rstrip(".") == "vous gagnez un cadavre":
        return Spell("gain_corpses", 1)
    # Generic two-part Battlecry shared by several sets: damage a minion, then
    # grant it attack if it survives. The selected target is resolved once.
    if minion_timing == "cri de guerre" and (match := re.fullmatch(
        r"inflige (\d+) points? de dégâts à un serviteur et lui donne \+(\d+) atq\.?", text
    )):
        return Spell("damage_then_buff", int(match[1]), "any_unit", extra=int(match[2]))
    if match := re.fullmatch(
        r"fait passer les cristaux de mana de chaque joueur à (\d+)\.?", text
    ):
        return Spell("set_both_mana", int(match[1]))
    if match := re.fullmatch(r"fait passer l'atq et les pv d'un serviteur à (\d+)\.?", text):
        return Spell("set_stats", int(match[1]), "any_unit")
    if text.rstrip(".") == "détruit un serviteur et gagne ses points de vie":
        return Spell("destroy_heal_hero_target_health", 0, "any_unit")
    for pattern, kind, targets in _SPELL_PATTERNS:
        if kind in {"damage_other_units", "split_own_attack", "buff_self_if_armor",
                    "summon_low_attack_and_gain_stats", "destroy_others_for_dragons", "destroy_others_and_discard",
                    "buff_self_if_shadow", "buff_self_health_per_hand", "corpse_group_damage"
                    } and minion_timing != "cri de guerre":
            continue
        if kind == "shuffle_self_to_bottom" and minion_timing != "râle d'agonie":
            continue
        match = re.fullmatch(pattern + r"\.?", text)
        if match:
            value = match[1] if match.lastindex else ""
            if kind == "random_daggers":
                return Spell(kind, int(match[2]), extra=int(match[1]))
            if kind == "random_enemy_minion_damage" and match.lastindex and match.lastindex > 1:
                count = {"deux": 2}.get(match[2], int(match[2]) if match[2].isdigit() else 1)
                return Spell(kind, int(value), extra=count)
            if kind in {"random_distinct_enemies", "draw_buffed_minion", "destroy_random_and_discard", "split_cost_draw",
                        "summon_random_dormant"}:
                return Spell(kind, int(value), extra=int(match[2]))
            return Spell(kind, int(value) if value.isdigit() else 0, targets)
    if match := re.fullmatch(r"rend (\d+) points? de vie\.?", text):
        return Spell("restore", int(match[1]))
    return None


def _parse_minion_text(text: str) -> tuple[Spell | None, Spell | None] | None:
    if re.fullmatch(r"râle d'agonie\s*:\s*invoque un nérubien 4/4 avec « râle d'agonie\s*:\s*invoque anub'arak\. »\.?", text):
        return None, Spell("summon_linked_nerubian", 1)
    battlecry = deathrattle = None
    for part in re.split(r"(?<! et)\s+(?=(?:cri de guerre(?: et râle d'agonie)?|râle d'agonie)\s*:)", text):
        keywords, separator, body = part.partition(":")
        # A combined Battlecry and Deathrattle uses the same effect at both timings.
        if separator and keywords.strip() in {"cri de guerre", "râle d'agonie", "cri de guerre et râle d'agonie"}:
            effect = _parse_spell(body.strip(), minion_timing=keywords.strip())
            if keywords.strip() == "cri de guerre" and (match := re.fullmatch(
                r"inflige (\d+) points? de dégâts à un serviteur\. s'il survit, gagne \+6 pv et provocation\.?",
                body.strip(),
            )):
                effect = Spell("damage_target_survives_buff_self", int(match[1]), "any_unit")
            if keywords.strip() == "cri de guerre" and (match := re.fullmatch(
                r"inflige (\d+) points? de dégâts et vous gagnez (\d+) points? d'armure\.?", body.strip()
            )):
                effect = Spell("damage_and_armor", int(match[1]), "any_character", extra=int(match[2]))
            if (not effect or effect.kind in {"discover_deck", "discover_temporary"}
                    or (effect.targets and "râle d'agonie" in keywords)):
                return None
            if "cri de guerre" in keywords:
                battlecry = effect
            if "râle d'agonie" in keywords:
                deathrattle = effect
        elif any(word.strip() and word.strip() not in _KEYWORD_TEXT for word in re.split(r"[.,]", part)):
            return None
    return battlecry, deathrattle


_COST_COUNTERS = {
    "pour chaque carte que vous avez jouée pendant ce tour": "cards_played",
    "pour chaque serviteur mort pendant ce tour": "minions_died",
    "par point d'atq de votre arme": "weapon_attack",
    "pour chaque carte la pièce que vous avez en main": "coins_in_hand",
}
_COST_COUNTER_CLAUSE = re.compile(
    r"(?:^|(?<=\.))[^\S\n]*coûte\s*\((\d+)\)\s*crist(?:al|aux) de moins\s+("
    + "|".join(re.escape(phrase).replace("'", "['’]") for phrase in _COST_COUNTERS)
    + r")[^\S\n]*(?:\.|(?=\n|$))", re.IGNORECASE | re.MULTILINE,
)


def catalog_card(card: Card) -> DuelCard:
    rules = plain_text(card.text)
    prefix = re.match(r"(?:rembobinage\s*\n)+", rules, re.IGNORECASE)
    rewinds = len(re.findall(r"rembobinage", prefix[0], re.IGNORECASE)) if prefix else 0
    body = rules[prefix.end():] if prefix else rules
    body = body.replace("\u00a0", " ").replace("\u202f", " ").replace("&", "")
    discounts = tuple(
        (_COST_COUNTERS[match[2].casefold().replace("’", "'")], int(match[1]))
        for match in _COST_COUNTER_CLAUSE.finditer(body)
    )
    if discounts:
        body = _COST_COUNTER_CLAUSE.sub("", body).strip()
    parsed = _catalog_card(replace(card, text=body)) if prefix or discounts else _catalog_card(card)
    original_id = card.id.removeprefix("CORE_").removeprefix("VAN_").removeprefix("LEG_")
    runes = card.rune_cost or {}
    return replace(parsed, description=rules if prefix or discounts else parsed.description, rewinds=rewinds,
                   cost_discounts=discounts,
                   legendary=card.rarity == "LEGENDARY", is_deathwing=original_id in _DEATHWING_CARD_IDS,
                   blood_runes=runes.get("blood", 0), frost_runes=runes.get("frost", 0),
                   unholy_runes=runes.get("unholy", 0),
                   spell_school=card.spell_school,
                   minion_types=frozenset(card.minion_types or ()) | parsed.minion_types,
                   collection_classes=frozenset(card.classes or [card.card_class]))


def _catalog_card(card: Card) -> DuelCard:
    raw_text = plain_text(card.text)
    normalized = raw_text.casefold().replace("’", "'").replace("$", "").replace("#", "").replace("&", "")
    if card.id.removeprefix("CORE_") == "TLC_100":
        return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                        keywords=frozenset(card.mechanics) & KEYWORDS,
                        battlecry=Spell("elise_craft", 10))
    tradeable = bool(re.match(r"^échangeable(?:\s|[.,]|$)", normalized))
    if tradeable:
        normalized = re.sub(r"^échangeable[\s.,]*", "", normalized)
    text = " ".join(normalized.split())
    overload_match = re.search(r"(?:^|\s)surcharge\s*:\s*\((\d+)\)\.?$", text)
    overload = int(overload_match[1]) if overload_match else 0
    if overload_match:
        normalized = re.sub(r"(?:^|\s)surcharge\s*:\s*\(\d+\)\.?\s*$", "", normalized)
        text = " ".join(normalized.split())
    if card.type == "MINION" and card.health:
        keywords = frozenset(card.mechanics) & KEYWORDS
        all_minion_types = bool(re.search(r"(?:^|[\n.])\s*ce serviteur est de tous les types\s*(?:\.|$)", normalized))
        if all_minion_types:
            normalized = re.sub(r"(?:^|[\n.])\s*ce serviteur est de tous les types\s*(?:\.|$)", " ", normalized)
            text = " ".join(normalized.split())
        cannot_attack = bool(re.search(r"(?:^|[\n.])\s*ne peut pas attaquer\s*(?:\.|$)", normalized))
        if cannot_attack:
            normalized = re.sub(r"(?:^|[\n.])\s*ne peut pas attaquer\s*(?:\.|$)", " ", normalized)
            text = " ".join(normalized.split())
        if match := re.fullmatch(r"les serviteurs adjacents ont \+(\d+) atq\.?", text):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            guard="TAUNT" in keywords, keywords=keywords, adjacent_attack_bonus=int(match[1]))
        if match := re.fullmatch(r"vos autres serviteurs ont \+(\d+) atq\.?", text):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            guard="TAUNT" in keywords, keywords=keywords,
                            other_minions_attack_aura=int(match[1]))
        if card.id == "CAP_405" and text == "cri de guerre : vous organisez un simulacre de procès, puis choisissez sa durée !":
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            battlecry=Spell("compose_trial", 2))
        if card.id == "JAIL_504" and text == (
            "vous jouez toujours en deuxième. cri de guerre : choisissez une contrefaçon améliorée pour remplacer "
            "vos cartes la pièce pendant cette partie. vous en obtenez 3."
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            battlecry=Spell("aya_choose_coin", 3))
        if card.id == "BE_055" and text == (
            "cri de guerre : découvre un sort. le transforme en une arme 3/3 de même coût, "
            "qui lance ce sort à chaque attaque."
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            battlecry=Spell("archaedas_discover", 0))
        if card.id == "BE_298" and text == (
            "cri de guerre : découvre une carte avec une rune de sang, de givre ou impie. "
            "selon votre choix, gagne vol de vie, réincarnation ou ruée."
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            battlecry=Spell("scion_discover_rune", 0))
        if card.id == "CATA_153" and text.startswith(
            "colossal : +2, ruée, furie des vents cri de guerre : vous obtenez 2 serviteurs au coût égal "
            "à l'atq de ce serviteur. passe leur coût à (1) cristal"
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            keywords=keywords | {"RUSH", "WINDFURY"}, battlecry=Spell("alakir_attack_minions", 2),
                            colossal_parts=(("CATA_153t", True), ("CATA_153t1", False)))
        if card.id == "CATA_154" and text == (
            "colossal : +2 vos sorts provenant d'autres classes sont lancés deux fois."
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            doubles_other_class_spells=True,
                            colossal_parts=(("CATA_154t", True), ("CATA_154t1", False)))
        if card.id == "JAIL_303" and text == (
            "cri de guerre : vous regardez 3 cartes de la main de votre adversaire et en choisissez secrètement une. "
            "râle d'agonie : vous vous défaussez de la carte."
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            battlecry=Spell("augur_mark_enemy_hand", 3), deathrattle=Spell("augur_discard", 0))
        if card.id == "EDR_517" and text == (
            "cri de guerre : découvre un sort. choisissez de le garder ou de le placer sur le dessus du deck de votre adversaire."
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            battlecry=Spell("qonzu_discover", 0))
        if card.id == "BE_870" and re.fullmatch(
            r"cri de guerre : découvre un sort au coût égal à l'atq de ce serviteur\. "
            r"le sort coûte \(0\) crist(?:al|aux) pendant ce tour\.", text
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            battlecry=Spell("madness_discover", 0))
        if card.id == "CATA_614" and text == (
            "cri de guerre : découvre un sort de votre classe. (la classe change à chaque tour !)"
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            battlecry=Spell("informant_discover", 0))
        if card.id == "BE_150" and text == (
            "cri de guerre : découvre un sort et le place en haut de votre deck. réduit son coût de (2) cristaux."
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            battlecry=Spell("discover_spell_to_top", 2))
        if card.id == "BE_EVENT_103" and text == (
            "cri de guerre : vous piochez deux cartes. une fois que vous en avez joué une, vous vous défaussez de l'autre."
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            battlecry=Spell("draw_linked_pair", 2))
        if card.id == "EDR_819" and text == (
            "cri de guerre : attaque tous les autres serviteurs. "
            "râle d'agonie : ressuscite tous les serviteurs tués par celui-ci."
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            battlecry=Spell("ursoc_attack_all", 0), deathrattle=Spell("ursoc_resurrect", 0))
        if card.id == "CATA_206" and text == (
            "{0}, {1} chaque tour où cette carte est dans votre main, elle passe d'un effet bonus aléatoire à un autre."
        ):
            initial_effects = frozenset({"TAUNT", "ELUSIVE"})
            return DuelCard(card.name, card.cost, raw_text.replace("{0}, {1}", "Provocation, Insaisissable"),
                            card.attack or 0, card.health, guard=True, keywords=initial_effects,
                            rotating_bonus_effects=initial_effects)
        if card.id == "FIR_924" and text == (
            "cri de guerre : découvre un démon avec un sombre don. vous en obtenez une copie."
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            battlecry=Spell("discover_demon_with_gift_and_copy", 0))
        if card.id == "BE_230" and text == (
            "votre serviteur le plus à gauche a ruée. votre serviteur le plus à droite est insensible en attaquant."
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            grants_edge_combat_bonuses=True)
        if card.id == "CATA_699" and text == (
            "provocation cri de guerre : choisissez un serviteur adverse à qui voler 3 pv, trois fois."
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, guard=True,
                            keywords=keywords | {"TAUNT"}, battlecry=Spell("choose_minion_health_to_steal", 3, extra=3))
        if card.id == "MEND_040" and text == "en sommeil. se réveille quand votre plateau est plein.":
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            dormant_turns=-1, awakens_on_full_board=True)
        if card.id == "TLC_246" and text == (
            "cri de guerre : vous choisissez de gagner camouflage jusqu'à votre prochain tour, "
            "insaisissable ou furie des vents."
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            battlecry=Spell("choose_camouflage_elusive_windfury", 0))
        if card.id in {"CORE_TRL_345", "TRL_345"} and text == (
            "cri de guerre : renvoie tous les sorts que vous avez joués au tour précédent dans votre main."
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            battlecry=Spell("return_previous_turn_spells", 0))
        if card.id in {"CORE_CATA_006", "CATA_006"} and text == (
            "cri de guerre : confère à vos autres serviteurs « râle d'agonie : "
            "invoque un serviteur avec le coût de ce serviteur-ci. »"
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            battlecry=Spell("grant_cost_matched_deathrattles", 0))
        if card.id == "JAIL_395" and text == (
            "préparation cri de guerre : déclenche le râle d'agonie d'un serviteur allié."
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, preparable=True,
                            battlecry=Spell("trigger_friendly_deathrattle", 0, "friendly_deathrattle"))
        if card.id == "JAIL_435" and text == (
            "préparation cri de guerre : force chaque serviteur adverse à attaquer ce serviteur."
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, preparable=True,
                            battlecry=Spell("force_enemy_minions_to_attack_source", 0))
        if card.id == "BE_998" and text == (
            "insaisissable une fois que ce serviteur a subi des dégâts, détruit un serviteur adverse aléatoire."
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            keywords=keywords | {"ELUSIVE"}, destroys_random_enemy_on_damage=True)
        if card.id == "WON_024" and text == "chaque fois qu'un serviteur adverse subit des dégâts, le détruit.":
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            destroys_damaged_enemies=True)
        if card.id == "DINO_400" and text == (
            "chaque fois que vous gagnez des points d'armure, gagne +2/+2 et attaque un serviteur adverse aléatoire."
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            grows_and_attacks_on_armor=True)
        if card.id == "DINO_138" and text == (
            "parenté : inflige 6 points de dégâts aux serviteurs adverses les plus à gauche et à droite."
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            kindred_effect=Spell("damage_enemy_edges", 6))
        if card.id == "EDR_421" and text == (
            "ruée, furie des vents râle d'agonie : inflige 1 point de dégâts à l'ensemble des adversaires. "
            "(s'améliore une fois que ce serviteur a attaqué !)"
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            keywords=keywords | {"RUSH", "WINDFURY"}, deathrattle=Spell("omen_damage", 1))
        if card.id == "BE_999" and text == (
            "au début du tour de chaque adversaire, attaque un personnage adverse aléatoire."
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            attacks_at_enemy_turn_start=True)
        if card.id in {"CORE_TTN_866", "TTN_866"} and text == (
            "vol de vie à la fin de votre tour, force tous les serviteurs adverses à attaquer ce serviteur."
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, keywords=keywords,
                            end_turn_spell=Spell("force_enemy_minions_to_attack_source", 0))
        if card.id == "EDR_014" and (match := re.fullmatch(
            r"cri de guerre : si ce serviteur coûte \((\d+)\) cristaux ou moins, "
            r"attaque deux serviteurs adverses aléatoires\.", text
        )):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            battlecry=Spell("force_attack_if_cost_at_most", int(match[1])))
        if card.id in {"CORE_TRL_900", "TRL_900"} and text in {
            "ruée cri de guerre : remplit votre main de lynx 1/1 avec ruée.",
            "cri de guerre : remplit votre main de lynx 1/1 avec ruée.",
        }:
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, keywords=keywords,
                            battlecry=Spell("fill_hand_with_lynxes", 0))
        if card.id == "WON_025" and text == "inflige 1 point de dégâts à chaque adversaire à la fin de votre tour.":
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            end_turn_spell=Spell("enemy_team", 1))
        if card.id == "TLC_480" and text == "à la fin de votre tour, fait passer l'atq et les pv de chaque serviteur adverse à 1.":
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            end_turn_spell=Spell("set_enemy_minion_stats", 1))
        if card.id == "TLC_401" and text == "râle d'agonie : inflige 6 points de dégâts à trois adversaires aléatoires.":
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            deathrattle=Spell("random_distinct_enemies", 6, extra=3))
        if card.id == "TLC_469" and text == (
            "râle d'agonie : vous obtenez deux serviteurs temporaires aléatoires coûtant 2 cristaux."
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            deathrattle=Spell("generate_temporary_minions_at_cost", 2, extra=2))
        if card.id == "TLC_461" and text == (
            "cri de guerre : découvre une carte avec un coût équivalent à vos cristaux de mana restants."
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            battlecry=Spell("discover_at_remaining_mana", 0))
        if card.id in {"CORE_GIL_531", "GIL_531"} and text == (
            "provocation cri de guerre : ajoute un sort de chaman aléatoire dans votre main."
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, guard=True,
                            keywords=keywords | {"TAUNT"}, battlecry=Spell("generate_spell_class", 1, token="SHAMAN"))
        if card.id == "CATA_200" and text == (
            "cri de guerre : choisissez une carte dans votre main pour la transformer en carte la pièce."
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            battlecry=Spell("transform_hand_card_into_coin", 0))
        if card.id == "JAIL_101" and text == (
            "cri de guerre : choisissez un serviteur adverse. lui vole ses effets bonus et gagne +1/+1 "
            "pour chaque effet volé."
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            battlecry=Spell("steal_bonus_effects", 0, "enemy_unit"))
        if card.id == "TIME_214" and text == (
            "provocation chaque fois où vous auriez dû infliger des dégâts à ce serviteur avec un sort de nature, "
            "il gagne +2/+1 à la place."
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, guard=True,
                            keywords=keywords | {"TAUNT"}, grows_from_own_nature_damage=True)
        if card.id == "TLC_479" and text == "provocation râle d'agonie : invoque une bête de fiel aléatoire.":
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, guard=True,
                            keywords=keywords | {"TAUNT"}, deathrattle=Spell("summon_random_fel_beast", 1))
        if card.id == "END_030" and (match := re.fullmatch(
            r"insaisissable provocation coûte \((\d+)\) cristaux de moins pour chaque cristal de mana en "
            r"surcharge pendant cette partie\.", text
        )):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, guard=True,
                            keywords=keywords | {"TAUNT", "ELUSIVE"}, discount_per_overload=int(match[1]))
        if card.id == "DINO_422" and (match := re.fullmatch(
            r"provocation râle d'agonie\s*:\s*invoque (\d+) bêtes aléatoires coûtant (\d+) cristaux\. "
            r"elles attaquent des adversaires aléatoires\.", text
        )):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, guard=True,
                            keywords=keywords | {"TAUNT"},
                            deathrattle=Spell("summon_beast_forced_attack", int(match[2]), extra=int(match[1])))
        if card.id == "RLK_720" and text == (
            "provocation, vol de vie à la fin de votre tour, attaque l'adversaire aux pv les plus bas."
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, guard=True,
                            keywords=keywords | {"LIFESTEAL", "TAUNT"}, end_turn_attack_weakest=True)
        if card.id == "TIME_431" and text == (
            "provocation cri de guerre : rend à un personnage un montant de pv égal aux pv de ce serviteur."
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, guard=True,
                            keywords=keywords | {"TAUNT"}, battlecry=Spell("heal_by_source_health", 0, "any_character"))
        if card.id == "TIME_705" and (match := re.fullmatch(
            r"provocation cri de guerre\s*:\s*fait passer le coût des (\d+) cartes au fond de votre deck "
            r"à \((\d+)\) cristaux\.", text
        )):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, guard=True,
                            keywords=keywords | {"TAUNT"}, battlecry=Spell("set_bottom_deck_cost", int(match[1]),
                                                                          extra=int(match[2])))
        if text == "provocation ne peut pas attaquer.":
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            guard="TAUNT" in keywords, keywords=keywords, cannot_attack=True)
        if text == "provocation ce serviteur subit un point de dégâts supplémentaire de toutes les sources.":
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, guard=True,
                            keywords=keywords, extra_damage_taken=1)
        if match := re.fullmatch(r"provocation cri de guerre\s*:\s*inflige (\d+) points? de dégâts à ce serviteur\.", text):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, guard=True,
                            keywords=keywords, battlecry=Spell("self_damage", int(match[1])))
        if match := re.fullmatch(r"provocation une fois que vous avez utilisé votre pouvoir héroïque, gagne \+(\d+) pv\.", text):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, guard=True,
                            keywords=keywords, health_after_hero_power=int(match[1]))
        if match := re.fullmatch(
            r"provocation coûte \((\d+)\) cristaux de moins pour chaque fois que vous avez utilisé "
            r"votre pouvoir héroïque pendant cette partie\.", text
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, guard=True,
                            keywords=keywords, discount_per_hero_power=int(match[1]))
        if match := re.fullmatch(
            r"provocation, vol de vie cri de guerre\s*:\s*gagne \+(\d+)/\+(\d+) "
            r"si vous avez utilisé votre pouvoir héroïque pendant ce tour\.", text
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, guard=True,
                            keywords=keywords | {"LIFESTEAL"},
                            battlecry=Spell("buff_self_if_hero_power", int(match[1]), extra=int(match[2])))
        if card.id.casefold() in {"core_ung_072", "ung_072"} and text == (
            "provocation cri de guerre : découvre un serviteur avec provocation."
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, guard=True,
                            keywords=keywords | {"TAUNT"}, battlecry=Spell("discover_taunt_minion", 0))
        if card.id == "JAIL_507" and (match := re.fullmatch(
            r"cri de guerre : invoque un serviteur avec provocation coûtant (\d+) cristaux\. "
            r"si vous avez 10 cristaux de mana ou plus, en invoque un qui coûte (\d+) cristaux à la place\.", text
        )):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            keywords=keywords, battlecry=Spell("summon_chef_taunt", int(match[1]), extra=int(match[2])))
        if card.id == "CATA_140" and (match := re.match(
            r"cri de guerre : remplit votre main de dragons aléatoires\. si vous avez dépensé (\d+) cristaux "
            r"avec cette carte en main, ils en coûtent \((\d+)\)\.", text
        )):
            description = raw_text.split("@", 1)[0].split("(Encore", 1)[0].strip()
            return DuelCard(card.name, card.cost, description, card.attack or 0, card.health, keywords=keywords,
                            battlecry=Spell("merithra_fill_dragons", int(match[1]), extra=int(match[2])))
        if card.id == "TIME_706" and text == (
            "cri de guerre : remplace votre main avec votre main de départ. vous récupérez votre main initiale à la fin de votre tour."
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, keywords=keywords,
                            battlecry=Spell("finley_opening_hand", 0))
        if card.id == "JAIL_851" and (match := re.fullmatch(
            r"cri de guerre : examine une carte de la main de l'adversaire\. si l'adversaire joue une carte avec ce nom "
            r"au prochain tour, vous obtenez (\d+) cartes la pièce\.", text
        )):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, keywords=keywords,
                            battlecry=Spell("holmes_investigation", int(match[1])))
        if card.id == "CATA_180" and (match := re.fullmatch(
            r"cri de guerre : votre prochain murloc coûtant \((\d+)\) cristaux ou moins coûte des pv à la place\.", text
        )):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, keywords=keywords,
                            battlecry=Spell("next_murloc_pays_health", int(match[1])))
        if card.id == "TLC_428" and (match := re.fullmatch(
            r"cri de guerre : votre prochain murloc coûte \((\d+)\) cristaux de moins\. "
            r"parenté\s*:\s*et il gagne bouclier divin\.", text
        )):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, keywords=keywords,
                            battlecry=Spell("next_murloc_discount", int(match[1])),
                            kindred_effect=Spell("next_murloc_shield", 0))
        if card.id == "BE_734" and text == "cri de guerre : à la fin de votre tour, invoque une copie de ce serviteur.":
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, keywords=keywords,
                            battlecry=Spell("ooze_end_turn_copy", 1))
        if card.id == "CORE_CFM_344" and (match := re.fullmatch(
            r"camouflage invoque (\d+) murlocs de votre deck chaque fois qu'il attaque et tue un serviteur\.", text
        )):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            keywords=keywords | {"STEALTH"}, finja_summons=int(match[1]))
        if card.id == "TLC_438" and (match := re.fullmatch(
            r"cri de guerre : lance un sort aléatoire de votre deck coûtant \((\d+)\) cristaux ou moins\. "
            r"\(il cible ce serviteur si possible\)\.?", text
        )):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, keywords=keywords,
                            battlecry=Spell("goldgill_cast_from_deck", int(match[1])))
        if card.id == "DINO_404" and text == "parenté : confère ruée à vos autres serviteurs.":
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, keywords=keywords,
                            kindred_effect=Spell("grant_other_minions_rush", 0))
        if card.id == "DINO_435" and text == "parenté : invoque une copie de ce serviteur.":
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, keywords=keywords,
                            kindred_effect=Spell("kindred_copy_self", 0))
        if card.id == "TLC_429" and text == "parenté : invoque deux murlocs 1/1 avec ruée.":
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, keywords=keywords,
                            kindred_effect=Spell("summon", 2, token="duel_rush_murloc"))
        if card.id == "TLC_251" and text == "cri de guerre : votre prochain effet parenté se déclenche deux fois.":
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, keywords=keywords,
                            battlecry=Spell("double_next_kindred", 1))
        if card.id == "TLC_427" and text == "cri de guerre : vous obtenez un rocher coûtant 1 cristal qui inflige 3 points de dégâts.":
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, keywords=keywords,
                            battlecry=Spell("add_rock", 1))
        if match := re.fullmatch(r"cri de guerre\s*:\s*donne \+(\d+) pv à vos autres murlocs\.", text):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, keywords=keywords,
                            battlecry=Spell("coldlight_seer", int(match[1])))
        if match := re.fullmatch(r"vos autres murlocs ont \+(\d+) atq\.", text):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, keywords=keywords,
                            murloc_attack_aura=int(match[1]))
        if card.id == "CORE_EX1_506" and text == "cri de guerre : invoque un éclaireur murloc 1/1.":
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, keywords=keywords,
                            battlecry=Spell("summon", 1, token="duel_murloc_scout"))
        if card.id == "TLC_225" and text == "râle d'agonie : invoque une braise crépitante 2/1.":
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, keywords=keywords,
                            deathrattle=Spell("summon", 1, token="duel_crackling_ember"))
        if card.id == "TLC_240" and text == (
            "ruée râle d'agonie : invoque trois murlocs 2/1. confère à chacun un effet bonus aléatoire."
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, keywords=keywords | {"RUSH"},
                            deathrattle=Spell("summon_bonus_murlocs", 3, token="duel_bonus_murloc"))
        if card.id == "TIME_021" and text == (
            "marginal : votre héros ou héroïne est insensible jusqu'à votre prochain tour."
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, keywords=keywords,
                            condition="marginal", bonus=Spell("hero_immune_until_turn", 0))
        if card.id == "CORE_TSC_217" and (match := re.fullmatch(
            r"marginal\s*:\s*réduit de \((\d+)\) cristaux le coût des cartes les plus à gauche et à droite de votre main\.",
            text,
        )):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, keywords=keywords,
                            condition="marginal", bonus=Spell("discount_hand_edges", int(match[1])))
        if card.id == "CS3_017" and (match := re.fullmatch(
            r"marginal\s*:\s*donne \+(\d+) atq à votre héros pendant ce tour\.", text
        )):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, keywords=keywords,
                            condition="marginal", bonus=Spell("hero_attack", int(match[1])))
        if card.id == "JAIL_719" and text == (
            "vol de vie cri de guerre : envoie votre deck dans le vide, sauf pour une carte. "
            "au début de vos tours, vous obtenez deux cartes du vide."
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            keywords=keywords | {"LIFESTEAL"}, battlecry=Spell("send_deck_to_void", 2))
        if card.id == "CATA_484" and text == (
            "cri de guerre : découvre un sort coûtant 1 cristal de n'importe quelle classe."
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            keywords=keywords, battlecry=Spell("discover_spell_at_cost", 1))
        if match := re.fullmatch(r"préparation dégâts des sorts\s*:\s*\+(\d+)\.?", text):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            keywords=keywords, preparable=True, spell_damage=int(match[1]))
        if match := re.fullmatch(
            r"préparation cri de guerre\s*:\s*donne \+(\d+)/\+(\d+) à vos autres serviteurs\.", text
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            keywords=keywords, preparable=True,
                            battlecry=Spell("buff_other_minions", int(match[1]), extra=int(match[2])))
        if match := re.fullmatch(
            r"votre pouvoir héroïque coûte \(0\) cristaux tant qu'il y a (\d+) cartes ou moins dans votre main\.", text
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            keywords=keywords, free_hero_power_hand_size=int(match[1]))
        if match := re.fullmatch(r"cri de guerre : donne \+(\d+) atq à un mort-vivant allié\.", text):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            keywords=keywords, battlecry=Spell("buff_attack", int(match[1]), "friendly_undead"))
        if text.rstrip(".") == "chaque fois que vous jouez un serviteur avec râle d'agonie, lui confère ruée":
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            keywords=keywords, grants_rush_to_played_deathrattles=True)
        if card.id == "JAIL_703" and text == "râle d'agonie : vous pouvez dire pardon pendant cette partie.":
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            keywords=keywords, deathrattle=Spell("unlock_sorry", 0))
        if card.id == "JAIL_442" and (wounds := re.fullmatch(
            r"peut être jouée des deux côtés\. râle d'agonie : place (\d+) plaies dans votre deck\. "
            r"elles infligent 2 points de dégâts quand elles sont piochées\.", text
        )):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            keywords=keywords, playable_on_enemy_board=True,
                            deathrattle=Spell("shuffle_token_into_deck", int(wounds[1]), token="JAIL_443t"))
        if card.id == "TLC_820" and text == (
            "râle d'agonie : vous obtenez un sort du sacré coûtant 1 cristal qui donne +2 pv ou -2 pv à un serviteur."
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            keywords=keywords, deathrattle=Spell("add_token_to_hand", 1, token="TLC_813"))
        if card.id == "CATA_210" and text == (
            "râle d'agonie : invoque un dragonnet {0}/{1}. (gagne +1/+1 au début de vos tours !)"
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            keywords=keywords, deathrattle=Spell("hatch_twilight_egg", 0, token="CATA_210t"))
        if card.id == "BE_781" and text.rstrip(".") == (
            "ce serviteur se transforme lorsque vous jouez une carte avec une rune tant qu'il est dans votre main"
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            keywords=keywords, transforms_on_rune_play=True)
        if card.id == "BE_287" and (steal := re.fullmatch(
            r"cri de guerre : vole (\d+) pv répartis entre les adversaires aux pv les plus bas\. "
            r"s'améliore pour chaque rune de sang que vous avez jouée\.", text
        )):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            keywords=keywords, battlecry=Spell("ghuun_health", int(steal[1])))
        if card.id == "TIME_618" and (life := re.fullmatch(
            r"cri de guerre : confère à votre héros ou héroïne « râle d'agonie : dépensez jusqu'à (\d+) "
            r"cadavres pour ressusciter avec autant de pv\. »", text
        )):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            keywords=keywords, battlecry=Spell("grant_hero_resurrection", int(life[1])))
        if card.id == "CAP_004" and (draw := re.fullmatch(
            r"peut être jouée des deux côtés\. ruée râle d'agonie : votre adversaire pioche (\d+) cartes?\.", text
        )):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            keywords=keywords | {"RUSH"}, playable_on_enemy_board=True,
                            deathrattle=Spell("enemy_draw", int(draw[1])))
        if card.id == "JAIL_800" and text == (
            "début de partie : si votre deck ne contient aucun autre serviteur, vous obtenez le pouvoir héroïque "
            "de verr. s'il ne contient aucun sort, vous obtenez celui de minh !"
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            keywords=keywords, grants_verr_minh_powers=True)
        if card.id == "JAIL_860" and (mana := re.fullmatch(
            r"début de partie : si votre deck ne contient que des cartes coûtant \((\d+)\) cristaux ou moins, "
            r"fait passer vos cristaux de mana à (\d+) après cinq tours\s*!", text
        )):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            keywords=keywords, starting_mana_jump=(int(mana[1]), 5, int(mana[2])))
        if card.id == "JAIL_509" and (discount := re.fullmatch(
            r"début de partie : les cartes excédentaires retournent dans votre main quand vous avez de la place\. "
            r"elles coûtent \((\d+)\) crist(?:al|aux) de moins\.", text
        )):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            keywords=keywords, overdraw_recovery_discount=int(discount[1]))
        if text.rstrip(".") == "cri de guerre et râle d'agonie : invoque une graineffroi en sommeil aléatoire":
            seed = Spell("summon_dreadseeds", 1)
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            keywords=keywords, battlecry=seed, deathrattle=seed)
        if text.rstrip(".") == "camouflage cri de guerre, combo et râle d'agonie : lance éventail de couteaux":
            fan = Spell("cast_card", 0, token="CORE_EX1_129")
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            keywords=keywords | {"STEALTH"}, battlecry=fan, bonus=fan, condition="combo",
                            deathrattle=fan)
        if text.rstrip(".") == (
            "à la fin de votre tour, attaque un serviteur adverse aléatoire "
            "(tout surplus de dégâts frappe le héros ou l'héroïne adverse)"
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, keywords=keywords,
                            end_turn_attack_overflow=True)
        if text.rstrip(".") == (
            "parenté : inflige des dégâts à un serviteur adverse d'un montant égal à l'atq de ce serviteur"
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            keywords=keywords, battlecry=Spell("kindred_attack_damage", 0, "enemy_unit"))
        if text.rstrip(".") == "une fois que vous avez joué un serviteur, lui confère un effet bonus aléatoire":
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            keywords=keywords, bonus_to_played_minion=True)
        if match := re.fullmatch(
            r"une fois qu'un serviteur adverse meurt pendant votre tour, gagne \+(\d+)/\+(\d+) "
            r"et un effet bonus aléatoire\.", text
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, keywords=keywords,
                            board_growth=("enemy_death_bonus", int(match[1]), int(match[2])))
        if text.rstrip(".") == "cri de guerre : découvre un dragon si vous en avez déjà un en main":
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            keywords=keywords, battlecry=Spell("discover_dragon_if_holding", 0))
        if match := re.fullmatch(
            r"camouflage coûte \((\d+)\) crist(?:al|aux) de moins pour chaque fois où le héros ou l'héroïne adverse "
            r"a subi des dégâts pendant ce tour\.", text
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            keywords=keywords | {"STEALTH"}, cost_per_enemy_hero_hit=int(match[1]))
        if text.rstrip(".") == "à la fin de chaque tour, remplit votre plateau de dragonnets 1/1":
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, keywords=keywords,
                            end_turn_spell=Spell("fill_whelps", 0), triggers_each_end_turn=True)
        if card.id == "END_036" and text == (
            "vos rembobinages conservent les deux résultats possibles. "
            "cri de guerre : découvre une carte avec rembobinage de n'importe quelle classe."
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, keywords=keywords,
                            keeps_rewind_outcomes=True, battlecry=Spell("discover_rewind_card", 0))
        if card.id == "JAIL_EVENT_100" and text == (
            "cri de guerre : découvre un serviteur. choisissez le bon suspect pour obtenir +1/+1."
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, keywords=keywords,
                            battlecry=Spell("discover_watfin_suspect", 1))
        if card.id in {"CORE_EDR_004", "CORE_EDR_004_2026"} and (raptor := re.fullmatch(
            r"cri de guerre\s*:\s*découvre une bête avec un sombre don\. "
            r"parenté\s*:\s*elle coûte \((\d+)\) crist(?:al|aux) de moins\.", text
        )):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, keywords=keywords,
                            battlecry=Spell("discover_beast_dark_gift", int(raptor[1])))
        if card.id == "JAIL_398" and (match := re.fullmatch(
            r"râle d'agonie\s*:\s*inflige (\d+) points? de dégâts à chaque autre personnage\. "
            r"\(se déclenche aussi dans votre main ou votre deck\.\)", text
        )):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, keywords=keywords,
                            deathrattle=Spell("impfernal_burst", int(match[1])))
        if card.id == "DINO_430" and text == (
            "cri de guerre : découvre une bête légendaire de n'importe quelle classe afin de gagner "
            "ses caractéristiques. râle d'agonie : l'invoque."
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, keywords=keywords,
                            battlecry=Spell("discover_taka_beast", 0), deathrattle=Spell("summon_taka_beasts", 0))
        if card.id == "BE_017" and "pour chaque serviteur avec râle d'agonie que vous avez invoqué" in text:
            return DuelCard(
                card.name, card.cost, raw_text, card.attack or 0, card.health,
                cost_per_deathrattle_summoned=1,
                old_god_abilities=(
                    ("Appel de N’Zoth", Spell("nzoth_call", 5)),
                    ("Maîtrise de N’Zoth", Spell("nzoth_mastery", 2, "friendly_unit")),
                    ("Armée de N’Zoth", Spell("nzoth_army", 4)),
                    ("Domaine de N’Zoth", Spell("nzoth_domain", 2, "friendly_unit")),
                ),
            )
        if card.id == "JAIL_912" and (match := re.fullmatch(
            r"préparation, provocation râle d'agonie\s*:\s*rend (\d+) pv à votre héros ou héroïne\. "
            r"invoque un serviteur aléatoire coûtant (\d+) cristaux\.", text
        )):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            guard=True, keywords=keywords, preparable=True,
                            deathrattle=Spell("heal_and_summon_random", int(match[1]), extra=int(match[2])))
        if card.id == "BE_784" and text.startswith(
            "dieu très ancien cri de guerre : si vous avez dépensé 30 cristaux de mana pour des serviteurs"
        ):
            return DuelCard(
                card.name, card.cost, raw_text, card.attack or 0, card.health,
                battlecry=Spell("yshaarj_immunity", 30),
                old_god_abilities=(
                    ("Engeance d’Y’Shaarj", Spell("yshaarj_spawn", 8)),
                    ("Regard d’Y’Shaarj", Spell("yshaarj_gaze", 0)),
                    ("Domaine d’Y’Shaarj", Spell("next_card_discount", 5)),
                    ("Puissance d’Y’Shaarj", Spell("yshaarj_might", 0)),
                ),
            )
        if card.id == "BE_013" and "capacités de ce serviteur sont quadruplées" in text:
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            old_god_abilities=CTHUN_ABILITIES)
        if card.id == "BE_009" and text.startswith(
            "dieu très ancien cri de guerre : met fin à votre tour. yogg-saron joue un tour supplémentaire pour vous."
        ):
            return DuelCard(
                card.name, card.cost, raw_text, card.attack or 0, card.health,
                battlecry=Spell("yogg_extra_turn", 0),
                old_god_abilities=(
                    ("Cerveau de Yogg-Saron", Spell("yogg_double_spell", 0)),
                    ("Folie de Yogg-Saron", Spell("damage", 10, "any_character")),
                    ("Ascension de Yogg-Saron", Spell("yogg_upgrade_spells", 3)),
                    ("Domaine de Yogg-Saron", Spell("yogg_draw_spells", 5)),
                ),
            )
        if card.id == "FIR_951" and text == (
            "ruée, provocation cri de guerre : vous choisissez de dépenser 10, 20 ou 30 cadavres "
            "pour gagner un montant équivalent en caractéristiques."
        ):
            return DuelCard(
                card.name, card.cost, raw_text, card.attack or 0, card.health, guard="TAUNT" in keywords,
                keywords=keywords,
                options=tuple(Spell("corpse_stats", amount, corpse_cost=amount) for amount in (10, 20, 30)),
                option_labels=tuple(f"Dépenser {amount} cadavres et gagner +{amount}/+{amount}"
                                    for amount in (10, 20, 30)),
            )
        ignoring = "les attaques alliées ignorent provocation."
        ignore_taunt = normalized.endswith(ignoring)
        if ignore_taunt:
            normalized = normalized.removesuffix(ignoring).rstrip()
        duplication = r"(?:^|\n)\s*début de partie\s*:\s*duplique toutes les autres cartes légendaires de votre deck\.?"
        duplicate_legendaries = bool(re.search(duplication + r"\s*$", normalized))
        if duplicate_legendaries:
            normalized = re.sub(duplication + r"\s*$", "", normalized)
        splash = "une fois que ce serviteur a attaqué un serviteur adverse, il inflige des dégâts à tous les autres serviteurs adverses."
        splashes_after_attack = normalized.endswith(splash)
        if splashes_after_attack:
            normalized = normalized.removesuffix(splash).rstrip()
        split_after_attack = (
            r"(?:^|\n)\s*une fois que ce serviteur en a attaqué un autre sans mourir,\s*"
            r"inflige un montant de dégâts égal à l'atq de ce serviteur réparti entre les adversaires\.?\s*$"
        )
        splits_attack_after_surviving = bool(re.search(split_after_attack, normalized))
        if splits_attack_after_surviving:
            normalized = re.sub(split_after_attack, "", normalized).rstrip()
        combo_discount = 0
        if discount := re.match(
            r"coûte \((\d+)\)\s+crist(?:al|aux) de moins pour chaque carte avec combo jouée pendant ce tour\.\s*",
            normalized,
        ):
            combo_discount = int(discount[1])
            normalized = normalized[discount.end():]
        own_turn_hero_attack = 0
        sleeps_played_minions = False
        if aura := re.fullmatch(r"votre héros ou héroïne a \+(\d+) atq pendant votre tour\.?", text):
            own_turn_hero_attack = int(aura[1])
            normalized = ""
        if re.fullmatch(
            r"une fois que vous avez joué un serviteur, lui donne \+3/\+3 et le fait entrer en sommeil pendant 1 tour\.?",
            text,
        ):
            sleeps_played_minions = True
            normalized = ""
        start_bonus = 0
        if start := re.match(
            r"^début de partie\s*:\s*augmente le maximum de mana des deux (?:adversaires|joueurs) de (\d+)\.",
            normalized.replace("\xa0", " "),
        ):
            start_bonus = int(start[1])
            normalized = normalized[start.end():].lstrip()
        dormant_turns = 0
        awaken = None
        if dormant := re.match(r"^en sommeil pendant\s+(\d+)\s+tours?\.?\s*", " ".join(normalized.split())):
            dormant_turns = int(dormant[1])
            normalized = re.sub(r"^en sommeil pendant\s+\d+\s+tours?\.?[ \t\xa0]*", "", normalized)
            remaining = " ".join(normalized.split())
            if wake := re.fullmatch(r"à son réveil,\s*(.+)", remaining):
                awaken = _parse_spell(wake[1])
                if not awaken or awaken.targets or awaken.kind.startswith("discover_"):
                    raise ValueError(f"{card.name} ({card.id}) utilise un effet de réveil encore indisponible.")
                normalized = ""
        spell_damage_match = re.search(r"(?:^|\n)\s*dégâts des sorts\s*:\s*\+(\d+)\.?[ \t\xa0]*(?=\n|$)", normalized)
        spell_damage = int(spell_damage_match[1]) if spell_damage_match else 0
        if spell_damage_match:
            normalized = normalized[:spell_damage_match.start()] + normalized[spell_damage_match.end():]
        attacks_again_on_kill = bool(re.search(
            r"(?:^|[\n.])\s*(?:ruée[\s.]+)?une fois qu'il a attaqué et tué un serviteur, "
            r"il peut attaquer de nouveau\.?", normalized,
        ))
        if attacks_again_on_kill:
            normalized = re.sub(
                r"(?:^|[\n.])\s*(?:ruée[\s.]+)?une fois qu'il a attaqué et tué un serviteur, "
                r"il peut attaquer de nouveau\.?", " ", normalized,
            )
        lines = _wrapped_minion_lines(normalized)
        combo_bonus = None
        if lines and (combo := re.fullmatch(r"combo\s*:\s*(.+)", lines[-1])):
            action = _parse_spell(combo[1], minion_timing="cri de guerre")
            if action and not action.corpse_cost:
                combo_bonus = action
                lines.pop()
        adjacent_cleaves = {
            "inflige également des dégâts aux serviteurs adjacents à la cible de cette attaque.",
            "inflige également des dégâts aux serviteurs adjacents à celui qu'elle attaque.",
        }
        cleaves_adjacent = any(line in adjacent_cleaves for line in lines)
        if cleaves_adjacent:
            lines = [line for line in lines if line not in adjacent_cleaves]
        friendly_death_growth = None
        if lines and (growth_match := re.fullmatch(
            r"gagne \+(\d+)(?:/\+(\d+)| atq) chaque fois qu'un serviteur allié meurt\.?", lines[-1],
        )):
            friendly_death_growth = (int(growth_match[1]), int(growth_match[2] or 0))
            lines.pop()
        pays_health_if_healed = bool(lines and re.fullmatch(
            r"coûte des pv au lieu de cristaux de mana si votre héros ou héroïne a récupéré des pv pendant ce tour\.?",
            lines[-1],
        ))
        pays_corpses = bool(lines and re.fullmatch(r"coûte des cadavres au lieu de cristaux\.?", lines[-1]))
        if pays_health_if_healed or pays_corpses:
            lines.pop()
        if lines == [
            "vos sangsues volent 1 pv supplémentaire à leurs victimes.",
            "cri de guerre : invoque deux sangsues 0/2.",
        ]:
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            battlecry=Spell("summon", 2, token="EDR_810t"), leech_bonus=1)
        wounded_spell_damage = 0
        if lines and (bonus := re.fullmatch(r"a \+(\d+) aux dégâts des sorts tant qu'elle est blessée\.?", lines[-1])):
            wounded_spell_damage = int(bonus[1])
            lines.pop()
        growth = (("friendly_death", *friendly_death_growth) if friendly_death_growth else
                  _BOARD_GROWTH.get(lines[-1].rstrip(".")) if lines else None)
        if lines and (buff := re.fullmatch(
            r"à la fin de votre tour, donne \+(\d+)/\+(\d+) à vos autres serviteurs\.?", lines[-1]
        )):
            growth = ("end_turn_other_minions", int(buff[1]), int(buff[2]))
        if growth and not friendly_death_growth:
            lines.pop()
        equipped_attack_bonus = 0
        if lines and (bonus := re.fullmatch(
            r"a \+(\d+) atq tant que vous avez (?:une arme équipée|équipé votre héros ou héroïne d'une arme)\.?",
            lines[-1],
        )):
            equipped_attack_bonus = int(bonus[1])
            lines.pop()
        marginal = None
        if lines and (match := re.fullmatch(r"marginal\s*:\s*(.+)", lines[-1])):
            effect = _parse_spell(match[1])
            if effect and not effect.corpse_cost:
                marginal = effect
                lines.pop()
        follows_hero_attack = bool(lines and re.fullmatch(
            r"une fois que votre héros a attaqué un adversaire, ce serviteur l'attaque également\.?", lines[-1]
        ))
        if follows_hero_attack:
            lines.pop()
        kindred_discount = 0
        if lines and (kindred := re.fullmatch(
            r"parenté\s*:\s*coûte \((\d+)\) (?:cristal|cristaux) de moins\.?", lines[-1]
        )):
            kindred_discount = int(kindred[1])
            lines.pop()
        if card.id == "CATA_150" and lines == [
            "colossal +2", "à la fin de votre tour, déclenche les râles d'agonie de vos serviteurs."
        ]:
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            colossal_parts=(("CATA_150t", True), ("CATA_150t1", False)),
                            end_turn_deathrattles=True)
        if card.id == "CATA_151" and lines == [
            "colossal : +2", "votre héros ou héroïne a furie des vents."
        ]:
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            colossal_parts=(("CATA_151t", True), ("CATA_151t1", False)),
                            grants_hero_windfury=True)
        if card.id == "CATA_525" and text == "ruée cri de guerre : convoque {0}.":
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health, keywords=keywords,
                            battlecry=Spell("herald_azshara", 0))
        if card.id == "CATA_160" and text == "cri de guerre : convoque {0}. confère ruée au soldat.":
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            battlecry=Spell("herald_ragnaros", 1))
        if card.id in {"CATA_565", "CATA_722"} and text == "provocation cri de guerre : convoque {0}.":
            herald = "herald_alakir" if card.id == "CATA_565" else "herald_colossal"
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            guard=True, keywords=keywords | {"TAUNT"}, battlecry=Spell(herald, 0))
        if card.id == "CATA_497" and text == (
            "cri de guerre : convoque {0}. réduit le coût d'aile de mort de ({1}) cristal. "
            "(effectuez une convocation pour l'améliorer !)"
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            keywords=keywords, battlecry=Spell("herald_colossal", 1))
        if card.id == "CATA_780" and text == "vol de vie cri de guerre : convoque {0}.":
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            keywords=keywords | {"LIFESTEAL"}, battlecry=Spell("herald_onyxia", 0))
        if card.id == "CATA_158" and text == "camouflage râle d'agonie : convoque {0}.":
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            keywords=keywords | {"STEALTH"}, deathrattle=Spell("herald_sinestra", 0))
        if card.id == "CATA_725" and (heal := re.fullmatch(
            r"cri de guerre : convoque \{0\}\. râle d'agonie : rend (\d+) pv à votre héros ou héroïne\.", text
        )):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            keywords=keywords, battlecry=Spell("herald_chogall", 0),
                            deathrattle=Spell("heal_own_hero", int(heal[1])))
        if card.id == "EDR_430" and text.startswith(
            "cri de guerre : si 20 serviteurs alliés sont morts pendant cette partie, "
            "inflige 20 points de dégâts répartis entre l'ensemble des adversaires."
        ):
            return DuelCard(card.name, card.cost, raw_text, card.attack or 0, card.health,
                            battlecry=Spell("aessina", 20))
        end_turn_spell = None
        if lines and re.fullmatch(r"vous piochez (?:une|1) carte à la fin de votre tour\.?", lines[-1]):
            end_turn_spell = Spell("draw", 1)
            lines.pop()
        if lines and (heal := re.fullmatch(
            r"à la fin de votre tour, rend (\d+) pv aux deux héros ou héroïnes\.?", lines[-1]
        )):
            end_turn_spell = Spell("heal_both_heroes", int(heal[1]))
            lines.pop()
        bronze_trigger = r"à la fin de votre tour, invoque un dragon élémentaire 6/6 avec bouclier divin\.?"
        if lines and re.fullmatch(bronze_trigger, lines[-1]):
            lines.pop()
            end_turn_spell = Spell("summon", 1, token="duel_sandscale_dragon")
        if lines and not end_turn_spell and (trigger := re.fullmatch(r"à la fin de votre tour, (.+)", lines[-1])):
            action = _parse_spell(trigger[1], minion_timing="end_turn")
            if action and not action.targets and not action.corpse_cost:
                end_turn_spell = action
                lines.pop()
        if lines and not end_turn_spell and (trigger := re.fullmatch(
            r"si vous avez des cristaux de mana inutilisés à la fin de votre tour, (.+)", lines[-1]
        )):
            action = _parse_spell(trigger[1])
            if action and action.kind in {"draw", "armor"}:
                end_turn_spell = Spell("if_unspent_mana", 0, steps=(action,))
                lines.pop()
        devours_at_end_turn = bool(lines and re.fullmatch(
            r"à la fin de votre tour, engloutit un serviteur dans votre deck et gagne ses caractéristiques\.?",
            lines[0],
        ))
        if devours_at_end_turn:
            lines.pop(0)
        enemy_minion_discount = 0
        dormant_minion_discount = wounded_attack_bonus = enemy_turn_attack_bonus = end_turn_damage = 0
        if lines and (discount := re.fullmatch(
            r"coûte \((\d+)\) crist(?:al|aux) de moins pour chaque serviteur adverse\.?", lines[-1]
        )):
            enemy_minion_discount = int(discount[1])
            lines.pop()
        if lines and (discount := re.fullmatch(
            r"coûte \((\d+)\) crist(?:al|aux) de moins si un serviteur est en sommeil\.?", lines[-1]
        )):
            dormant_minion_discount = int(discount[1])
            lines.pop()
        if lines and (buff := re.fullmatch(r"a \+(\d+) atq s'il est blessé\.?", lines[-1])):
            wounded_attack_bonus = int(buff[1])
            lines.pop()
        if lines and (buff := re.fullmatch(r"a \+(\d+) atq pendant le tour de votre adversaire\.?", lines[-1])):
            enemy_turn_attack_bonus = int(buff[1])
            lines.pop()
        if lines and (trigger := re.fullmatch(
            r"à la fin de votre tour, inflige (\d+) points? de dégâts à un serviteur adverse aléatoire\.?", lines[-1]
        )):
            end_turn_damage = int(trigger[1])
            lines.pop()
        effect_lines = [line for line in lines
                        if any(word.strip() and word.strip() not in _KEYWORD_TEXT for word in re.split(r"[.,]", line))]
        minion_text = " ".join(effect_lines)
        board_triggers = ()
        drawn_card_cost_reduction = 0
        opponent_draw_copy_cost = None
        event_phrases = {
            "vous avez joué un serviteur": "play_minion",
            "vous avez joué un serviteur avec cri de guerre": "play_battlecry",
            "vous avez joué une carte avec combo": "play_combo",
            "votre héros ou héroïne a attaqué": "hero_attack",
            "ce serviteur a attaqué": "self_attack",
        }
        trigger = re.fullmatch(r"(camouflage )?une fois que ([^,]+),\s*(.+)", minion_text)
        if trigger and (event := event_phrases.get(trigger[2])):
            body = trigger[3]
            action = _parse_spell(body)
            if event in {"play_minion", "play_battlecry"}:
                if match := re.fullmatch(r"lui donne \+(\d+)/\+(\d+)\.?", body):
                    action = Spell("buff_unit", int(match[1]), "any_unit", extra=int(match[2]))
                elif match := re.fullmatch(r"lui inflige (\d+) points? de dégâts\.?", body):
                    action = Spell("damage", int(match[1]), "any_unit")
            if action and (not action.targets or body.startswith("lui ")):
                board_triggers = ((event, action),)
        if not board_triggers and (attack_trigger := re.fullmatch(
            r"chaque fois que ce serviteur attaque,\s*(.+)", minion_text
        )):
            action = _parse_spell(attack_trigger[1])
            if action and not action.targets and not action.corpse_cost:
                board_triggers = (("self_attack", action),)
        if not board_triggers and (shield_trigger := re.fullmatch(
            r"une fois qu'un serviteur allié a perdu bouclier divin,\s*(.+)", minion_text
        )):
            action = _parse_spell(shield_trigger[1])
            if action and not action.targets and not action.corpse_cost:
                board_triggers = (("friendly_shield_lost", action),)
        elif minion_text.rstrip(".") == "vous piochez une carte une fois que vous avez gagné de l'armure":
            board_triggers = (("gain_armor", Spell("draw", 1)),)
        if not board_triggers and (end_trigger := re.fullmatch(
            r"à la fin de votre tour, donne \+(\d+)/\+(\d+) à chaque serviteur allié de type différent\.?",
            minion_text,
        )):
            board_triggers = (("end_turn", Spell("buff_distinct_minion_types", int(end_trigger[1]),
                                                 extra=int(end_trigger[2]))),)
        if not board_triggers and (end_trigger := re.fullmatch(
            r"à la fin de votre tour, donne \+(\d+) atq à un autre serviteur allié aléatoire\.?",
            minion_text,
        )):
            board_triggers = (("end_turn", Spell("buff_random_other_minion_attack", int(end_trigger[1]))),)
        if not board_triggers and (discard_trigger := re.fullmatch(
            r"chaque fois que vous vous défaussez d'une carte, gagne \+(\d+)(?:/\+(\d+))?\.?",
            minion_text,
        )):
            board_triggers = (("discard_card", Spell("buff_source_minion", int(discard_trigger[1]),
                                                     extra=int(discard_trigger[2] or 0))),)
        if not board_triggers and (draw_trigger := re.fullmatch(
            r"chaque fois que vous piochez une carte, réduit son coût de \((\d+)\) crist(?:al|aux)\.?",
            minion_text,
        )):
            drawn_card_cost_reduction = int(draw_trigger[1])
            minion_text = ""
        if not board_triggers and (draw_trigger := re.fullmatch(
            r"chaque fois que vous piochez une carte, gagne \+(\d+)/\+(\d+)\.?",
            minion_text,
        )):
            board_triggers = (("draw_card", Spell("buff_source_minion", int(draw_trigger[1]),
                                                  extra=int(draw_trigger[2]))),)
        if not board_triggers and re.fullmatch(
            r"chaque fois que vous piochez une carte,&? invoque un démon 1/1 avec ruée\.?",
            minion_text,
        ):
            board_triggers = (("draw_card", Spell("summon_draw_demon", 1)),)
        if not board_triggers and (draw_trigger := re.fullmatch(
            r"chaque fois que votre adversaire pioche une carte, en ajoute une copie coûtant \((\d+)\) crist(?:al|aux) dans votre main\.?",
            minion_text,
        )):
            opponent_draw_copy_cost = int(draw_trigger[1])
            minion_text = ""
        if not board_triggers:
            cast_trigger = re.fullmatch(
                r"(?:une fois que vous avez lancé|chaque fois que vous lancez) un sort(?: ([^,]+))?,\s*(.+)",
                minion_text,
            )
            if cast_trigger:
                qualifier, body = cast_trigger.groups()
                school = _SPELL_SCHOOLS.get(qualifier)
                action = _parse_spell(body)
                if (qualifier is None or school) and action and not action.targets and not action.corpse_cost:
                    event = f"cast_spell:{school}" if school else "cast_spell"
                    board_triggers = ((event, action),)
        if not board_triggers:
            start_trigger = re.fullmatch(r"au début de votre tour, (.+)", minion_text)
            action = _parse_spell(start_trigger[1]) if start_trigger else None
            if action and action.kind in {"destroy_all", "armor", "draw", "face", "enemy_team", "buff_team",
                                          "buff_minion_hand", "add_token_to_hand"}:
                board_triggers = (("start_turn", action),)
        if not board_triggers:
            damage_trigger = re.fullmatch(
                r"(?:(?:provocation|insaisissable|ruée)(?:, | ))*"
                r"(?:chaque fois que ce serviteur subit des dégâts|une fois que ce serviteur a subi des dégâts),\s*(.+)",
                minion_text,
            )
            damage_suffix = " chaque fois que ce serviteur subit des dégâts"
            body = (damage_trigger[1] if damage_trigger else minion_text.rstrip(".").removesuffix(damage_suffix)
                    if minion_text.rstrip(".").endswith(damage_suffix) else "")
            action = _parse_spell(body) if body else None
            if match := re.fullmatch(r"il gagne \+(\d+) atq(?: et vous gagnez (\d+) points? d'armure)?\.?", body):
                action = Spell("on_damage_gain_attack", int(match[1]), extra=int(match[2] or 0))
            elif body.rstrip(".") == "vous vous défaussez d'une carte aléatoire":
                action = Spell("discard_own_random", 1)
            if action and not action.targets and not action.corpse_cost:
                board_triggers = (("take_damage", action),)
        if not board_triggers:
            any_damage = re.fullmatch(
                r"chaque fois qu'un serviteur subit des dégâts, gagne \+(\d+) atq\.?",
                minion_text,
            )
            if any_damage:
                board_triggers = (("any_minion_damaged", Spell("on_damage_gain_attack", int(any_damage[1]))),)
        if not board_triggers:
            reflected_damage = re.fullmatch(
                r"chaque fois que ce serviteur subit des dégâts, inflige le même montant de dégâts à votre héros\.?",
                minion_text,
            )
            if reflected_damage:
                board_triggers = (("take_damage", Spell("reflect_damage_to_hero", 0)),)
        if not board_triggers:
            opponent_spell_attack = re.fullmatch(
                r"chaque fois que votre adversaire lance un sort, gagne \+(\d+) atq\.?",
                minion_text,
            )
            if opponent_spell_attack:
                board_triggers = (("opponent_cast_spell",
                                   Spell("buff_source_minion", int(opponent_spell_attack[1]))),)
        if not board_triggers:
            start_attack = re.fullmatch(
                r"au début de votre tour, porte l'attaque de ce serviteur à (\d+)\.?",
                minion_text,
            )
            if start_attack:
                board_triggers = (("start_turn", Spell("set_source_attack", int(start_attack[1]))),)
        if board_triggers:
            minion_text = ""
        linked_draw = re.fullmatch(
            r"cri de guerre\s*:\s*vous piochez une carte\. râle d'agonie\s*:\s*vous vous en défaussez\.?",
            minion_text,
        )
        parsed = ((Spell("draw_linked_card", 1), Spell("discard_linked_card", 0)) if linked_draw
                  else _parse_minion_text(minion_text))
        if parsed is not None:
            battlecry, deathrattle = parsed
            return DuelCard(card.name, card.cost, raw_text or "Serviteur", card.attack or 0,
                            card.health, guard="TAUNT" in keywords, keywords=keywords,
                            minion_types=frozenset({"ALL"}) if all_minion_types else frozenset(),
                            battlecry=battlecry, deathrattle=deathrattle,
                            cost_per_enemy_minion=enemy_minion_discount,
                            cost_per_combo_played=combo_discount,
                            kindred_discount=kindred_discount,
                            dormant_minion_discount=dormant_minion_discount,
                            wounded_attack_bonus=wounded_attack_bonus, enemy_turn_attack_bonus=enemy_turn_attack_bonus,
                            end_turn_damage=end_turn_damage,
                            end_turn_spell=end_turn_spell, devours_at_end_turn=devours_at_end_turn,
                            cannot_attack=cannot_attack,
                            board_triggers=board_triggers,
                            drawn_card_cost_reduction=drawn_card_cost_reduction,
                            opponent_draw_copy_cost=opponent_draw_copy_cost,
                            follows_hero_attack=follows_hero_attack,
                            attacks_again_on_kill=attacks_again_on_kill,
                            board_growth=growth, equipped_attack_bonus=equipped_attack_bonus,
                            bonus=combo_bonus or marginal,
                            condition="combo" if combo_bonus else "marginal" if marginal else "",
                            pays_health_if_healed=pays_health_if_healed, pays_corpses=pays_corpses,
                            spell_damage=spell_damage, overload=overload, tradeable=tradeable,
                            wounded_spell_damage=wounded_spell_damage,
                            dormant_turns=dormant_turns, awaken=awaken, ignore_taunt=ignore_taunt,
                            starting_mana_cap_bonus=start_bonus, duplicate_legendaries=duplicate_legendaries,
                            splashes_after_attack=splashes_after_attack, cleaves_adjacent=cleaves_adjacent,
                            own_turn_hero_attack=own_turn_hero_attack,
                            splits_attack_after_surviving=splits_attack_after_surviving,
                            sleeps_played_minions=sleeps_played_minions)
    elif card.type == "WEAPON" and card.attack is not None and card.health:
        weapon_keywords = frozenset(card.mechanics) & KEYWORDS
        if text == "vol de vie":
            weapon_keywords |= {"LIFESTEAL"}
        if card.id == "CATA_580" and text == "cri de guerre : convoque {0}.":
            return DuelCard(card.name, card.cost, raw_text, card.attack, card.health,
                            effect="weapon", battlecry=Spell("herald_ragnaros", 0))
        deathrattle = None
        after_attack = None
        if match := re.fullmatch(r"râle d'agonie\s*:\s*(.+)", text):
            deathrattle = _parse_spell(match[1])
        if match := re.fullmatch(r"une fois que votre héros ou héroïne a attaqué,\s*(.+)", text):
            effect = _parse_spell(match[1])
            if effect and effect.kind in {"draw", "discount_and_choose_cthun", "summon_rush_elementals"}:
                after_attack = effect
        if not text or text == "vol de vie" or after_attack or (deathrattle and not deathrattle.targets):
            return DuelCard(card.name, card.cost, raw_text or "Arme", card.attack, card.health,
                            effect="weapon", keywords=weapon_keywords, tradeable=tradeable, deathrattle=deathrattle,
                            after_hero_attack=after_attack)
    elif card.type == "HERO" and card.id in {"EX1_323", "CORE_EX1_323"}:
        return DuelCard(card.name, card.cost, raw_text, 3, 8, effect="hero")
    elif card.type == "HERO" and card.id == "CATA_190h":
        return DuelCard(card.name, card.cost, raw_text, effect="hero", battlecry=Spell("deathwing_cataclysms", 0))
    elif card.type == "LOCATION" and card.health:
        effect = _LOCATIONS.get(card.id.removeprefix("CORE_"))
        if effect:
            return DuelCard(card.name, card.cost, raw_text, health=card.health, effect="location", spell=effect)
    elif card.type == "SPELL":
        if card.id == "EDR_846" and text == (
            "vous obtenez les 5 cartes de rêve. elles sont corrompues si vous avez joué une carte de coût supérieur "
            "avec cette carte en main !"
        ):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell", spell=Spell("shaladrassil", 0))
        if card.id == "JAIL_319" and text == (
            "découvre un sort ou actualise vos choix. (20 % de chances de subir 5 points de dégâts à chaque actualisation !)"
        ):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell", spell=Spell("skeleton_key", 0))
        if card.id == "FIR_939" and text == (
            "inflige 2 points de dégâts. découvre un serviteur de guerrier avec un sombre don."
        ):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("shadowflame_suffusion", 2, "any_character"))
        if card.id == "CAP_404" and (match := re.fullmatch(
            r"les serviteurs adverses coûtent \((\d+)\) cristaux de plus au prochain tour\. "
            r"place deux diablotindics 3/3 dans le deck de l'adversaire\.", text
        )):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("harsh_sentence", int(match[1]), extra=2))
        if card.id == "CAP_407" and (match := re.fullmatch(
            r"découvre un serviteur coûtant \((\d+)\) cristaux ou plus\. lui confère préparation\.", text
        )):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("wanted_poster", int(match[1])))
        if card.id in {"CORE_RLK_567", "RLK_567"} and text == (
            "chaque fois que vous lancez un sort, se transforme en copie de celui-ci."
        ):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("untransformed_shadow_of_demise", 0), shadows_last_spell=True)
        if effect := _ARCANE_SECRETS.get(card.id.removeprefix("CORE_")):
            return DuelCard(card.name, card.cost, raw_text, effect="secret", spell=effect)
        if effect := _OLD_ARCANE_EFFECTS.get(card.id.removeprefix("CORE_")):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell", spell=effect,
                            shifting_scroll=effect.kind == "shifting_scroll",
                            twinspell_copy="DAL_177ts" if effect.kind == "conjurers_calling" else "")
        if card.id == "TIME_857" and (match := re.fullmatch(
            r"découvre deux sorts des arcanes du passé\. ils coûtent \((\d+)\) cristaux de moins\.", text
        )):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("discover_past_arcane", 2, extra=int(match[1])))
        if card.id == "TLC_830" and text == (
            "quête : jouer une bête avec 1, 3, 5 et 7 atq. récompense : shokk."
        ):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell", spell=Spell("food_chain", 0))
        if card.id == "TLC_460" and (match := re.fullmatch(
            r"quête\s*:\s*découvrir (\d+) cartes\. récompense\s*:\s*pierre des origines\.", text
        )):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("forbidden_sequence", int(match[1])))
        if card.id == "TLC_515" and text == (
            "découvre une carte de votre deck. si vous la jouez pendant ce tour, "
            "vous choisissez également une des autres cartes."
        ):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("discover_deck_with_followup", 0))
        if card.id == "CATA_136" and (match := re.fullmatch(
            r"place (\d+) serviteurs aléatoires coûtant \((\d+)\) cristaux ou plus dans votre deck\. "
            r"double leurs caractéristiques\.", text
        )):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("shuffle_doubled_minions", int(match[2]), extra=int(match[1])))
        if card.id == "TLC_602" and (match := re.fullmatch(
            r"quête\s*:\s*survivre (\d+) tours\. récompense\s*:\s*latorvius, œil de la cité\.", text
        )):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("enter_lost_city", int(match[1])))
        if card.id == "TLC_900" and text == (
            "découvre un sort de fiel. si vous le jouez pendant ce tour, prenez aussi l'une des deux autres cartes."
        ):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell", spell=Spell("hive_map", 0))
        if card.id == "TLC_824" and text == (
            "découvre une bête avec une valeur d'atq impaire. si vous la jouez pendant ce tour, "
            "prenez aussi l'une des deux autres cartes."
        ):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell", spell=Spell("odd_beast_map", 0))
        if card.id == "EDR_882" and (match := re.fullmatch(
            r"découvre un démon coûtant \((\d+)\) cristaux ou plus avec un sombre don\. "
            r"place les deux autres cartes dans votre deck\.", text
        )):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("jumpscare", int(match[1])))
        if card.id in {"CORE_MAW_012", "MAW_012"} and text == (
            "invoque un démon allié mort pendant cette partie. imprégnation (3 démons) : en invoque trois à la place."
        ):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("resurrect_demons", 1, extra=3))
        if card.id == "CORE_GIFT_08" and text == (
            "découvre une copie temporaire de barrage gangrené, frappe du chaos ou nova du chaos."
        ):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell", spell=Spell("illidans_gift", 0))
        if card.id == "TIME_448" and (match := re.fullmatch(
            r"découvre (\d+) serviteurs\. si votre deck ne contient pas de serviteur, réduit le coût d'un "
            r"serviteur dans votre main de \((\d+)\) cristaux\.", text
        )):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("solitude", int(match[1]), extra=int(match[2])))
        if card.id == "SW_040" and (match := re.fullmatch(
            r"inflige (\d+) points? de dégâts à l'adversaire aux pv les plus bas, deux fois\.", text
        )):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("lowest_health_enemy_damage", int(match[1]), extra=2))
        if card.id == "CORE_DMF_224" and text == (
            "invoque sept illidari 1/1 avec ruée. s'ils meurent tous pendant ce tour, en invoque sept de plus."
        ):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("expendable_performers", 7))
        if card.id == "CORE_REV_506" and (match := re.fullmatch(
            r"marque un serviteur adverse\. inflige (\d+) points? de dégâts au héros ou à l'héroïne adverse "
            r"chaque fois que ce serviteur subit des dégâts\.", text
        )):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("sinful_brand", int(match[1]), "enemy_unit"))
        if card.id == "TIME_443" and text == (
            "invoque deux démons 3/2. ils attaquent l'adversaire aux pv les plus bas si votre deck ne contient pas de serviteur."
        ):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("raging_felfiends", 2))
        if card.id == "JAIL_206" and (match := re.fullmatch(
            r"vous piochez (\d+) cartes\. choisissez-en une à donner à votre adversaire\.", text
        )):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("dark_bribe", int(match[1])))
        if card.id == "CORE_REV_507" and (match := re.fullmatch(
            r"donne \+(\d+) atq à votre héros ou héroïne pendant ce tour\. choisissez (\d+) cartes de votre main "
            r"à placer dans votre deck\.", text
        )):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("dispose_of_evidence", int(match[1]), extra=int(match[2])))
        if card.id == "CORE_BT_429" and text == (
            "change votre pouvoir héroïque en « inflige 5 points de dégâts. » après 2 utilisations, vous retrouvez le pouvoir précédent."
        ):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("metamorphosis", 2))
        if card.id == "JAIL_EVENT_101" and text == (
            "votre pouvoir héroïque devient « effondrement d'étoile ». augmente ses dégâts de 1 "
            "s'il s'agit déjà de votre pouvoir héroïque."
        ):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("soul_immolation", 2))
        if card.id == "END_005" and (match := re.fullmatch(
            r"invoque un serviteur aléatoire coûtant (\d+) cristaux\. dépensez (\d+) cadavres pour en invoquer "
            r"un autre\. marginal\s*:\s*et un autre\.", text
        )):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell", condition="marginal",
                            spell=Spell("bygone_echoes", int(match[1]), extra=int(match[2])),
                            bonus=Spell("bygone_echoes", int(match[1])))
        if card.id == "DINO_136" and text == (
            "invoque trois raptors 2/1 avec ruée. marginal : ils sont insensibles quand ils attaquent pendant ce tour."
        ):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell", condition="marginal",
                            spell=Spell("overflowing_horn", 3, token="duel_outcast_raptor"))
        if card.id == "CORE_YOP_001" and (match := re.fullmatch(
            r"découvre une carte avec marginal\. votre prochaine carte avec marginal coûte \((\d+)\) crist(?:al|aux) de moins\.",
            text,
        )):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("illidari_studies", int(match[1])))
        if card.id == "CORE_BT_801" and (match := re.fullmatch(
            r"vol de vie inflige (\d+) points? de dégâts à un serviteur\. marginal\s*:\s*coûte "
            r"\((\d+)\) \|4\(cristal,cristaux\)\.", text
        )):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell", condition="marginal",
                            marginal_cost=int(match[2]), spell=Spell("damage_lifesteal", int(match[1]), "any_unit"))
        if card.id == "JAIL_732" and text == (
            "invoque un démon aléatoire coûtant 1 cristal. améliore vos futures âmes du vide."
        ):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell", spell=Spell("void_soul", 1))
        if card.id == "JAIL_891" and (match := re.fullmatch(
            r"inflige (\d+) points? de dégâts à un serviteur\. s'il meurt, vous obtenez une âme du vide\.", text
        )):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("void_blast", int(match[1]), "any_unit"))
        if card.id == "TLC_901" and (match := re.fullmatch(
            r"inflige (\d+) points? de dégâts à un serviteur et à chaque autre serviteur de même type\.", text
        )):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("fumigation", int(match[1]), "any_unit"))
        if card.id == "CATA_526" and (match := re.fullmatch(
            r"inflige (\d+) points? de dégâts à chaque serviteur\. vous piochez une carte pour chaque serviteur tué par ce sort\.",
            text,
        )):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("broxigar_last_stand", int(match[1])))
        if card.id == "CATA_533" and (match := re.fullmatch(
            r"inflige (\d+) points? de dégâts aux serviteurs adverses les plus à gauche et à droite\. "
            r"marginal\s*:\s*recommence\.", text
        )):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell", condition="marginal",
                            spell=Spell("flash_flood", int(match[1]), extra=1))
        if card.id == "TIME_449" and (match := re.fullmatch(
            r"donne \+(\d+) atq à votre héros ou héroïne pendant ce tour\. donne \+(\d+) atq à un serviteur "
            r"de votre main si votre deck ne contient pas de serviteur\.", text
        )):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("enduring_legacy", int(match[1]), extra=int(match[2])))
        if card.id == "CORE_REV_508" and text == (
            "vous piochez deux cartes. réduit leur coût de (1) cristal. améliore vos futures reliques."
        ):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("relic_dimensions", 1))
        if card.id == "CORE_REV_834" and text == (
            "inflige 1 point de dégâts à un serviteur adverse aléatoire deux fois. améliore vos futures reliques."
        ):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("relic_extinction", 1))
        if card.id == "CORE_REV_943" and text == "invoque deux esprits 1/1. améliore vos futures reliques.":
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("relic_phantasms", 1))
        if card.id == "BE_877" and (match := re.fullmatch(
            r"vol de vie inflige (\d+) points? de dégâts\. si un serviteur allié est mort pendant ce tour, "
            r"ce sort coûte \(0\) \|4\(cristal,cristaux\)\.", text
        )):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell", free_after_friendly_death=True,
                            spell=Spell("damage_lifesteal", int(match[1]), "any_character"))
        if card.id == "CORE_BT_036" and text == "invoque trois illidari 1/1 avec ruée.":
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("summon", 3, token="duel_illidari"))
        if card.id == "BE_873" and text == (
            "au début de votre prochain tour, invoque trois griffentailles 3/1 avec ruée."
        ):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("schedule_summons", 3, token="duel_rush_felclaw"))
        if card.id == "BE_265" and text == (
            "invoque cinq griffentailles 3/1 avec ruée. invoque un serviteur aléatoire coûtant 1 cristal pour votre adversaire."
        ):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("encirclement", 1, token="duel_rush_felclaw", extra=5))
        if card.id == "CORE_BT_514" and (match := re.fullmatch(
            r"inflige (\d+) points? de dégâts à tous les serviteurs deux fois\.", text
        )):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("double_all_units", int(match[1])))
        if card.id == "CORE_BT_427" and text == "vous piochez une carte pour chaque serviteur allié mort pendant ce tour.@ (@)":
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("draw_for_friendly_deaths", 0))
        if card.id == "JAIL_892" and (match := re.fullmatch(
            r"inflige (\d+) points? de dégâts\. place un sort aléatoire de chasseur de démons dans votre deck\. "
            r"marginal\s*:\s*recommence\.", text
        )):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell", condition="marginal",
                            spell=Spell("damage_shuffle_class_spell", int(match[1]), "any_character",
                                        token="DEMONHUNTER", extra=1))
        if card.id == "CATA_554" and text == (
            "fait passer les pv d'un serviteur adverse à 1. si vous avez un dragon en main, vous en choisissez un autre."
        ):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("earth_roar", 1, "enemy_unit"))
        if card.id == "EDR_270" and (match := re.fullmatch(
            r"découvre un sort de nature\. il coûte \((\d+)\) cristaux de moins\.", text
        )):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("discover_nature_spell", 0, extra=int(match[1])))
        if card.id == "EDR_872" and text == (
            "choix des armes : découvre un sort de mage ou découvre un sort de druide."
        ):
            options = tuple(Spell("discover_spell_class", 0, token=crest) for crest in ("MAGE", "DRUID"))
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell", spell=options[0],
                            options=options, option_labels=("Découvrir un sort de mage", "Découvrir un sort de druide"))
        if card.id in {"CORE_BAR_541", "BAR_541"} and (match := re.fullmatch(
            r"inflige (\d+) points? de dégâts\. découvre un sort\.", text
        )):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("damage_and_discover_spell", int(match[1]), "any_character"))
        if text.rstrip(".") == "vous piochez une carte. invoque une graineffroi en sommeil aléatoire":
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("draw_and_summon_dreadseed", 1))
        if card.id == "CATA_785" and (combo := re.fullmatch(
            r"convoque \{0\}\. combo\s*:\s*inflige (\d+) points? de dégâts\.", text
        )):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell", condition="combo",
                            spell=Spell("herald_sinestra_damage", int(combo[1]), "any_character"))
        if match := re.fullmatch(
            r"inflige (\d+) points? de dégâts à un serviteur\. la prochaine bête que vous jouez pendant ce tour "
            r"coûte \((\d+)\) (?:crist(?:al|aux)|\|4\(cristal,cristaux\)) de moins\.", text
        ):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("damage_and_discount_next_beast", int(match[1]), "any_unit",
                                        extra=int(match[2])))
        if match := re.fullmatch(
            r"inflige (\d+) points? de dégâts\. si vous avez joué un serviteur avec cette carte en main, "
            r"vous gagnez (\d+) points? d'armure\.", text
        ):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("ebb_and_flow", int(match[1]), "any_character", extra=int(match[2])))
        if card.id == "TLC_902" and text == (
            "vous obtenez deux dards gorishi coûtant 1 cristal. chacun inflige 2 points de dégâts "
            "et invoque une larve 2/1 avec ruée."
        ):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("add_token_to_hand", 2, token="TLC_630t"))
        if match := re.fullmatch(
            r"inflige (\d+) points? de dégâts à un serviteur\. coûte \((\d+)\) "
            r"(?:crist(?:al|aux)|\|4\(cristal,cristaux\)) si vous avez découvert une carte pendant ce tour\.", text
        ):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("damage", int(match[1]), "any_unit"), cost_after_discover=int(match[2]))
        if card.id == "TLC_EVENT_400" and text == (
            "quête annexe : jouer 3 morts-vivants ou bêtes. récompense : crée une bête zombifiée "
            "personnalisée. elle coûte (3) cristaux de moins."
        ):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("storm_the_gates", 3, extra=3))
        if card.id == "TIME_EVENT_999" and text.startswith("découvre un sort de n'importe quelle classe."):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("discover_sands_spell", 0))
        if card.id == "TLC_817" and (match := re.fullmatch(
            r"quête\s*:\s*lancer (\d+) sorts du sacré\. récompense\s*:\s*souffle de vie\. "
            r"quête\s*:\s*lancer (\d+) sorts d'ombre\. récompense\s*:\s*toucher de la mort\.", text
        )):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("reach_equilibrium", int(match[1]), extra=int(match[2])))
        repeat_shadow = " (le prochain sort d'ombre que vous jouez répète cet effet !)"
        if text.endswith(repeat_shadow):
            spell = _parse_spell(text.removesuffix(repeat_shadow))
            if spell and spell.kind in {"random_enemy_damage", "draw_discounted"}:
                return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                                spell=spell, repeats_on_shadow=True)
        if match := re.fullmatch(
            r"(.+?)\s+parenté\s*:\s*coûte \((\d+)\) (?:cristal|cristaux) de moins\.?", text
        ):
            if spell := _parse_spell(match[1]):
                return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                                spell=spell, kindred_discount=int(match[2]))
        if match := re.fullmatch(
            r"inflige (\d+) points? de dégâts à chaque serviteur\. coûte \((\d+)\) "
            r"(?:cristal|cristaux|\|4\(cristal,cristaux\)) si vous contrôlez une carte légendaire\.?", text
        ):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("all_units", int(match[1])), legendary_board_cost=int(match[2]))
        if match := re.fullmatch(
            r"inflige (\d+) points? de dégâts à chaque serviteur\. \(s'améliore pour chaque serviteur sur le plateau\.\)",
            text,
        ):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("damage_all_per_minion", int(match[1])))
        if card.id == "CATA_530" and text == (
            "convoque {0}. votre héros ou héroïne a vol de vie pendant ce tour."
        ):
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("herald_azshara", 1))
        if match := re.fullmatch(
            r"vol de vie[.,]? inflige (\d+) points? de dégâts répartis de façon aléatoire entre les adversaires\. "
            r"invoque un serviteur à (\d+) crist(?:al|aux)\.?", text
        ):
            damage, cost = map(int, match.groups())
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("split_lifesteal_summon", damage, extra=cost))
        if match := re.fullmatch(
            r"inflige (\d+) points? de dégâts à chaque serviteur deux fois\. si votre deck contient (\d+) cartes ou plus, "
            r"coûte \((\d+)\) (?:crist(?:al|aux)|\|4\(cristal,cristaux\)) de moins\.?", text
        ):
            damage, minimum, discount = map(int, match.groups())
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                            spell=Spell("double_all_units", damage), deck_discount_at=minimum, deck_discount=discount)
        if match := re.fullmatch(
            r"inflige (\d+) points? de dégâts\. si vous avez en main un serviteur coûtant \((\d+)\) "
            r"(?:crist(?:al|aux)|\|4\(cristal,cristaux\)) ou plus, vous piochez un serviteur\.?", text
        ):
            spell = Spell("damage_if_large_minion_draw", int(match[1]), "any_character", extra=int(match[2]))
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell", spell=spell)
        if match := re.fullmatch(
            r"(.+?)\s+coûte \((\d+)\) (?:crist(?:al|aux)|\|4\(cristal,cristaux\)) de moins pour chaque "
            r"(carte dans votre main|serviteur que votre adversaire contrôle)\.?", text
        ):
            base, reduction, factor = match.groups()
            if spell := _parse_spell(base):
                amount = int(reduction)
                return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell", spell=spell,
                                cost_per_card_in_hand=amount if factor.startswith("carte") else 0,
                                cost_per_enemy_minion=amount if factor.startswith("serviteur") else 0)
        if match := re.fullmatch(r"vol de vie[.,]?\s+inflige (\d+) points? de dégâts à un serviteur\.?", text):
            spell = Spell("damage_lifesteal", int(match[1]), "any_unit")
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell", spell=spell)
        if match := re.fullmatch(r"choix des armes\s*:\s*(.+)", text):
            body = re.sub(r"\|4\(([^,]+),[^)]+\)", r"\1", match[1])
            for separator in re.finditer(r"\s*;?\s+ou\s+", body):
                labels = (body[:separator.start()].rstrip(" ;"), body[separator.end():].rstrip("."))
                first, second = (_parse_spell(label) for label in labels)
                if first and second:
                    return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell",
                                    options=(first, second), option_labels=labels, tradeable=tradeable, overload=overload)
        if match := re.fullmatch(r"(.+?)\s+soif de mana\s*\((\d+)\)\s*:\s*(.+)", text):
            base, threshold, improved = match.groups()
            spell = _parse_spell(base)
            if spell and spell.kind == "damage" and improved == "vous piochez autant de cartes.":
                return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell", spell=spell,
                                manathirst=int(threshold), upgraded_spell=Spell("damage_draw_amount", spell.amount, spell.targets))
            if improved.rstrip(".").endswith(" à la place"):
                replacement = _parse_spell(improved.rstrip(".").removesuffix(" à la place"))
                if spell and replacement and replacement.targets == spell.targets:
                    return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell", spell=spell,
                                    manathirst=int(threshold), upgraded_spell=replacement)
        counter = {
            "secret : quand votre adversaire lance un sort, le contre.": "counter_spell",
            "secret : quand votre adversaire joue un serviteur, le contre.": "counter_minion",
        }.get(re.sub(r"\s*:\s*", " : ", text))
        if counter:
            return DuelCard(card.name, card.cost, raw_text, effect="secret", spell=Spell(counter, 0))
        pieces = re.split(r"\s*(combo|marginal)\s*:\s*", text, maxsplit=1)
        if len(pieces) == 3:
            base, condition, extra = pieces
            spell, bonus = _parse_spell(base.strip()), _parse_spell(extra)
            if spell and bonus and not bonus.targets and not any(
                effect.kind.startswith("discover_") for effect in (spell, bonus)
            ):
                return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell", spell=spell,
                                bonus=bonus, condition=condition, overload=overload, tradeable=tradeable)
        spell = _parse_spell(text)
        if spell is None:
            clauses = text.rstrip(".").split(". ")
            if len(clauses) > 1:
                steps = tuple(_parse_spell(clause) for clause in clauses)
                if all(step and not step.corpse_cost and not step.kind.startswith("discover_") for step in steps):
                    if not any(step.targets for step in steps[1:]):
                        spell = Spell("sequence", 0, steps[0].targets, steps=steps)
        if spell:
            return DuelCard(card.name, card.cost, raw_text, effect="catalog_spell", spell=spell,
                            overload=overload, tradeable=tradeable)
    raise ValueError(f"{card.name} ({card.id}) utilise un effet encore indisponible dans le duel local.")


class UnsupportedDeck(ValueError):
    def __init__(self, names: list[str]) -> None:
        super().__init__("Ce deck ne peut pas encore être joué avec tous ses effets.")
        self.names = names
