"""Vérification des cartes d’un deck avec le moteur du solo."""

from collections import Counter
from functools import cache
import re

from hearthforge.core.card_effects import DuelCard
from hearthforge.core.catalog_duel import (
    CLASS_SPELL_POOL, HERALD_BY_CLASS, KEYWORDS, RANDOM_MINION_POOL, UNGORO_QUEST_REWARDS, UNGORO_REWARD_CARDS,
    ZOMBEAST_KEYWORD_POOL, ZOMBEAST_TEXT_POOL,
    SummonPool, TARGET_TRIBES, catalog_card,
)
from hearthforge.core.models import (
    Card, Deck, HERO_POWERS, MAX_DECK, card_group_id, card_group_limit, is_standard_set,
    plain_text,
)

_TYPE_DEPENDENT_BATTLECRIES = {"summon_demons_from_hand_and_deck", "destroy_others_for_dragons", "coldlight_seer",
                              "next_murloc_pays_health", "next_murloc_discount",
                              "discover_dragon_if_holding", "kindred_attack_damage"}
_OLD_GODS = {"BE_009", "BE_013", "BE_017", "BE_784"}
_CLASSIC_CTHUN_CARDS = {
    "OG_096", "OG_131", "OG_162", "OG_188", "OG_255", "OG_280", "OG_281", "OG_282",
    "OG_283", "OG_284", "OG_286", "OG_293", "OG_301", "OG_302", "OG_303", "OG_321",
    "OG_334", "OG_339", "WON_010", "WON_075", "WON_111", "WON_124", "WON_125", "WON_127",
    "WON_131", "WON_134", "WON_135", "WON_144", "WON_304", "WON_313", "WON_322",
}


def _imbue_related(card: Card) -> bool:
    return "IMBUE" in card.mechanics or bool(re.search(
        r"\bemprein\w*\b.*\bpouvoir héroïque\b", plain_text(card.text), re.IGNORECASE | re.DOTALL,
    ))


def _can_generate_from_catalog(
    card: Card, *, classic_cthun_in_deck: bool = False, imbue_in_deck: bool = False,
) -> bool:
    return (card.type in {"MINION", "SPELL", "WEAPON", "LOCATION", "HERO"} and card.card_set != "CORE_HIDDEN"
            and not (card.type == "HERO" and card.cost == 0 and card.attack is None
                     and card.health == 30 and not plain_text(card.text).strip())
            and not {"COLOSSAL", "FABLED", "QUEST", "QUESTLINE"}.intersection(card.mechanics)
            and card.id not in _OLD_GODS
            and card.id not in {"JAIL_831", "TOY_378"}
            and sum((card.rune_cost or {}).values()) < 3
            and (classic_cthun_in_deck or card.id not in _CLASSIC_CTHUN_CARDS)
            and (imbue_in_deck or not _imbue_related(card))
            and not re.match(r"^\s*(?:(?:quête|suite de quêtes)\s*:|icône(?:\s|$))",
                             plain_text(card.text), re.IGNORECASE))


def _zombeast_component(card: Card, *, simple: bool) -> bool:
    if (card.id == "CATA_206" or card.cost > 5 or not card.allows_class("HUNTER")
            or not set(card.minion_types or ()) & {"BEAST", "ALL"}
            or set(card.mechanics) & {"CORRUPT", "INFUSE", "FORGE", "ECHO"}
            or card.id.removeprefix("CORE_") in {"RLK_817", "SW_072", "TTN_754"}):
        return False
    text = plain_text(card.text).casefold()
    text = re.sub(r"en sommeil pendant \d+ tours?\.?", "", text)
    text = text.replace("possède tous les types de serviteurs.", "")
    keywords = {"provocation", "furie des vents", "bouclier divin", "ruée", "charge", "toxicité",
                "camouflage", "vol de vie", "insaisissable", "réincarnation", "insensible"}
    keyword_only = all(not part.strip() or part.strip() in keywords for part in re.split(r"[,\.\n]", text))
    return keyword_only if simple else not keyword_only and not set(card.mechanics) & KEYWORDS


def _needs_minion_types(card: DuelCard) -> bool:
    if any(effect.kind in {"draw_matching_cards", "buff_filtered_ally", "discount_filtered_hand"}
           and "tribe:" in effect.token
           or effect.kind == "conditional_effect" and "_tribe:" in effect.token
           for effect in _card_effects(card)):
        return True
    return bool(card.murloc_attack_aura or card.finja_summons or card.kindred_effect
                or (card.kindred_discount and not card.is_spell)
                or (card.spell and card.spell.kind in {"damage_and_discount_next_beast", "earth_roar", "fumigation",
                                                       "resurrect_demons", "odd_beast_map", "food_chain"})
                or (card.board_growth and card.board_growth[0] in {"summon_murloc", "play_elemental"})
                or (card.battlecry and (card.battlecry.targets in TARGET_TRIBES
                                        or card.battlecry.kind in _TYPE_DEPENDENT_BATTLECRIES | {"discover_beast_dark_gift"}))
                or (card.deathrattle and card.deathrattle.kind in {"damage_all_units_if_dragon",
                                                               "draw_discounted_dragons"}))


def _needs_spell_school(card: DuelCard) -> bool:
    return bool((card.is_spell and card.kindred_discount)
                or (card.spell and card.spell.kind == "oathbinder_aura")
                or (card.battlecry and card.battlecry.kind == "copy_holy_spells")
                or (card.deathrattle and card.deathrattle.kind == "draw_holy_and_shadow"))


def _pool_metadata_complete(source: Card, card: DuelCard) -> bool:
    if source.type == "MINION" and source.minion_types is None and _needs_minion_types(card):
        return False
    if source.type == "SPELL" and source.spell_school is None and _needs_spell_school(card):
        return False
    if source.card_class == "DEATHKNIGHT" and source.rune_cost is None and (
        card.transforms_on_rune_play
        or (card.battlecry and card.battlecry.kind in {"ghuun_health", "scion_discover_rune"})
    ):
        return False
    return True


def _card_effects(card: DuelCard):
    effects = [effect for effect in (
        card.spell, card.battlecry, card.deathrattle, card.summon_effect, card.bonus, card.end_turn_spell,
        *card.options, *(power for _, power in card.old_god_abilities),
        *(effect for _, effect in card.board_triggers),
    ) if effect]
    index = 0
    while index < len(effects):
        effects.extend(effects[index].steps)
        index += 1
    return effects


def _summon_dependencies(card: DuelCard, hero_class: str) -> set[SummonPool]:
    if card.spell and card.spell.kind == "storm_the_gates":
        return {ZOMBEAST_TEXT_POOL, ZOMBEAST_KEYWORD_POOL}
    if card.spell and card.spell.kind == "food_chain":
        return {("shokk_beast", attack) for attack in (8, 6, 4)}
    effects = _card_effects(card)
    pools = {effect.summon_pool for effect in effects if effect and effect.summon_pool is not None}
    if any(effect and effect.kind == "elise_craft" for effect in effects):
        pools.add(("random_spell", 0))
    for effect in effects:
        if effect and effect.kind == "generate_deathrattle_minion":
            pools.add(RANDOM_MINION_POOL)
    if any(key in {"CATA_154t", "CATA_154t1"} for key, _ in card.colossal_parts):
        pools.add(CLASS_SPELL_POOL)
    pools.update(("taunt_exact", effect.extra) for effect in effects if effect and effect.kind == "summon_chef_taunt")
    herald_kinds = (*HERALD_BY_CLASS.values(), "herald_colossal", "herald_sinestra_damage")
    heralds = {HERALD_BY_CLASS.get(hero_class, effect.kind.removesuffix("_damage"))
               for effect in effects if effect and effect.kind in herald_kinds}
    if heralds & {"herald_onyxia", "herald_colossal"}:
        pools.update({2, 4, 8})
    if heralds & {"herald_sinestra", "herald_colossal"}:
        pools.add(CLASS_SPELL_POOL)
    if card.transforms_on_rune_play:
        pools.update({3, 6, 9})
    return pools


def inspect_deck(
    deck: Deck, catalog: dict[str, Card], *, missing_effects: set[str] | None = None,
    compiled: dict[str, DuelCard | None] | None = None,
    pool_blockers: dict[SummonPool, set[str]] | None = None,
) -> tuple[dict[str, DuelCard], dict[str, str], dict[SummonPool, tuple[str, ...]]]:
    cards = {}
    issues = {}
    compiled = {} if compiled is None else compiled

    def compile_candidate(key: str) -> DuelCard | None:
        if key not in compiled:
            try:
                compiled[key] = catalog_card(catalog[key])
            except ValueError:
                compiled[key] = None
        parsed = compiled[key]
        if parsed is None and missing_effects is not None:
            missing_effects.add(key)
        return parsed
    if len(deck.card_ids) != MAX_DECK or deck.hero_class not in HERO_POWERS:
        issues["deck"] = "Choisis un deck de classe contenant exactement 30 cartes."
    elif sum(key in _OLD_GODS for key in deck.card_ids) > 1:
        issues["deck"] = "Un deck ne peut contenir qu’un seul Dieu très ancien."
    group_cards = {}
    for key in deck.card_ids:
        card = catalog.get(key)
        if card is not None:
            group_cards.setdefault(card_group_id(card), []).append(card)
    copies = Counter(card_group_id(catalog[key]) for key in deck.card_ids if key in catalog)
    for key in dict.fromkeys(deck.card_ids):
        card = catalog.get(key)
        if card is None:
            issues[key] = "Carte introuvable. Synchronise la collection."
        elif not card.allows_class(deck.hero_class):
            issues[key] = "Carte incompatible avec la classe du deck."
        elif copies[card_group_id(card)] > card_group_limit(group_cards[card_group_id(card)]):
            issues[key] = "Limite d’exemplaires dépassée."
        else:
            parsed = compile_candidate(key)
            if parsed is None:
                issues[key] = "Effet à intégrer."
            else:
                cards[key] = parsed
    missing_spell_schools = any(
        catalog[key].type == "SPELL" and catalog[key].spell_school is None
        for key in deck.card_ids if key in catalog
    )
    if missing_spell_schools:
        for key, card in cards.items():
            if ((card.is_spell and card.kindred_discount)
                    or (card.spell and card.spell.kind == "oathbinder_aura")
                    or (card.battlecry and card.battlecry.kind == "copy_holy_spells")
                    or (card.deathrattle and card.deathrattle.kind == "draw_holy_and_shadow")):
                issues[key] = "Synchronise la collection pour identifier les sorts du Sacré."
    missing_minion_types = any(
        catalog[key].type == "MINION" and catalog[key].minion_types is None
        for key in deck.card_ids if key in catalog
    )
    if missing_minion_types:
        for key, card in cards.items():
            if _needs_minion_types(card) or (card.spell and card.spell.kind == "storm_the_gates"):
                issues[key] = "Synchronise la collection pour identifier les types de serviteurs."
    missing_runes = any(catalog[key].card_class == "DEATHKNIGHT" and catalog[key].rune_cost is None
                        for key in deck.card_ids if key in catalog)
    if missing_runes:
        for key, card in cards.items():
            if card.transforms_on_rune_play or (card.battlecry and card.battlecry.kind in {"ghuun_health", "scion_discover_rune"}):
                issues[key] = "Synchronise la collection pour identifier les coûts en runes."
    summon_sources = {key: dependencies for key, card in cards.items()
                      if (dependencies := _summon_dependencies(card, deck.hero_class))}
    standard = all(is_standard_set(catalog[key].card_set) for key in deck.card_ids if key in catalog)
    for key, card in cards.items():
        if any(effect.kind == "yogg_upgrade_spells" for _, effect in card.old_god_abilities):
            summon_sources[key] = {("spell", candidate.cost) for candidate in catalog.values()
                                   if candidate.type == "SPELL" and candidate.cost >= 3
                                   and _can_generate_from_catalog(candidate)
                                   and (not standard or is_standard_set(candidate.card_set))}
    pools = {}
    if summon_sources:
        classic_cthun_in_deck = not _CLASSIC_CTHUN_CARDS.isdisjoint(deck.card_ids)
        imbue_in_deck = any(_imbue_related(catalog[key]) for key in deck.card_ids if key in catalog)
        eligible = sorted(
            (card for card in catalog.values()
             if _can_generate_from_catalog(card, classic_cthun_in_deck=classic_cthun_in_deck,
                                           imbue_in_deck=imbue_in_deck)),
            key=lambda entry: (entry.card_set != "CORE", entry.id),
        )

        @cache
        def inspect_pool(group: SummonPool) -> tuple[dict[str, DuelCard], str]:
            kind, cost = group if isinstance(group, tuple) else ("minion", group)
            if kind == "ungoro_quest_rewards":
                rewards = {key: UNGORO_REWARD_CARDS[key] for key in UNGORO_QUEST_REWARDS if key in UNGORO_REWARD_CARDS}
                missing = len(UNGORO_QUEST_REWARDS) - len(rewards)
                return rewards, f"Récompenses de Latorvius : {missing}/9 indisponibles." if missing else ""
            schools = {"shadow_spell": "SHADOW", "holy_spell": "HOLY", "nature_spell": "NATURE", "fel_spell": "FEL",
                       "past_arcane_spell": "ARCANE"}
            discovery_class = kind.removeprefix("discover_spell_").upper() if kind.startswith("discover_spell_") else ""
            prefix, _, filter_value = kind.partition(":")
            random_class = filter_value if prefix == "random_class_spell" else ""
            random_school = filter_value if prefix == "random_school" else ""
            random_tribe = filter_value if prefix == "random_tribe" else ""
            spell_pool = (kind in {"spell", "class_spell", "random_spell_cost", "random_spell", "past_mage_spell"}
                          or kind in schools or bool(discovery_class or random_class or random_school))
            card_type = "SPELL" if spell_pool else "WEAPON" if kind == "random_weapon" else "MINION"
            taunt = kind in {"taunt", "discover_taunt", "taunt_exact"}
            past = kind in {"past_minion", "past_legendary", "past_arcane_spell", "past_mage_spell"}
            minimum = kind in {"taunt", "min_cost", "discover_deathrattle", "discover_minimum_cost_minion"}
            label = (f"Provocation à {cost}{'+' if minimum else ''} mana" if taunt else
                     f"Invocation à {cost}{'+' if minimum else ''} mana")
            if kind == "discover_minion":
                label = f"Découverte d’un serviteur à {cost} mana"
            elif kind == "discover_minimum_cost_minion":
                label = f"Découverte d’un serviteur à {cost}+ mana"
            elif kind == "discover_any_card":
                label = "Découverte d’une carte selon le mana restant"
            elif kind == "discover_rune_card":
                label = "Découverte d’une carte avec des runes"
            elif kind == "discover_taunt":
                label = "Découverte d’un serviteur avec Provocation"
            elif kind == "discover_deathrattle":
                label = f"Découverte d’un Râle d’agonie à {cost}+ mana"
            elif kind == "shadow_spell":
                label = "Génération de sorts d’ombre"
            elif kind == "holy_spell":
                label = "Génération de sorts du Sacré"
            elif kind == "nature_spell":
                label = "Lancement de sorts de Nature"
            elif kind == "fel_spell":
                label = "Découverte de sorts de Fiel"
            elif kind == "past_arcane_spell":
                label = "Découverte de sorts des Arcanes du passé"
            elif kind == "past_mage_spell":
                label = "Génération de sorts de mage du passé"
            elif kind == "random_spell":
                label = "Lancement de sorts aléatoires"
            elif kind == "mage_minion":
                label = "Découverte d’un serviteur de mage"
            elif kind == "warrior_dark_gift":
                label = "Découverte d’un serviteur de guerrier avec un Sombre don"
            elif kind == "random_demon":
                label = "Génération d’un Démon aléatoire"
            elif kind == "spell_damage_minion":
                label = "Découverte d’un serviteur avec Dégâts des sorts"
            elif kind == "class_spell":
                label = "Génération de sorts de classe"
            elif discovery_class:
                label = f"Sorts de classe · {discovery_class}"
            elif filter_value:
                label = f"Génération aléatoire · {filter_value}"
            elif kind == "dragon":
                label = "Génération de Dragons"
            elif kind == "discover_dragon":
                label = "Découverte d’un Dragon de votre classe ou neutre"
            elif kind == "legendary_dragon":
                label = "Génération de Dragons légendaires"
            elif kind == "legendary_minion":
                label = "Génération de serviteurs légendaires"
            elif kind == "legendary_beast":
                label = "Découverte de Bêtes légendaires"
            elif kind == "past_minion":
                label = f"Serviteurs du passé à {cost} mana" if cost else "Serviteurs du passé"
            elif kind == "past_legendary":
                label = "Serviteurs légendaires du passé"
            elif kind == "rewind":
                label = "Génération de cartes avec Rembobinage"
            elif kind == "outcast":
                label = "Découverte de cartes avec Marginal"
            elif kind == "random_minion":
                label = "Génération de serviteurs aléatoires"
            elif kind == "minion_budget":
                label = f"Invocation avec un budget de {cost} mana"
            elif kind == "random_weapon":
                label = "Équipement d’armes aléatoires"
            elif kind == "void_demons":
                label = "Invocation de Démons par l’Âme du Vide"
            elif kind == "discover_demon_min_cost":
                label = f"Découverte d’un Démon à {cost}+ mana avec un Sombre don"
            elif kind == "beast_cost":
                label = f"Invocation d’une Bête à {cost} mana"
            elif kind == "deathrattle_cost":
                label = f"Invocation d’un serviteur avec Râle d’agonie à {cost} mana"
            elif kind in {"random_beast", "random_pirate", "random_murloc"}:
                tribe = {"random_beast": "Bête", "random_pirate": "Pirate", "random_murloc": "Murloc"}[kind]
                label = f"Génération aléatoire · {tribe}"
            elif kind == "random_dragon_max_cost":
                label = f"Génération d’un Dragon à {cost} mana ou moins"
            elif kind == "random_spell_cost":
                label = f"Génération d’un sort à {cost} mana"
            elif kind == "discover_beast":
                label = "Découverte d’une Bête avec un Sombre don"
            elif kind == "discover_odd_beast":
                label = "Découverte d’une Bête à ATQ impaire"
            elif kind == "shokk_beast":
                label = f"Découverte d’une Bête à {cost} ATQ"
            elif kind == "discover_minion_any_cost":
                label = "Découverte d’un serviteur de votre classe ou neutre"
            elif kind in {"zombeast_keywords", "zombeast_text"}:
                label = "Composition d’une bête zombifiée"
            candidates = {}
            for card in eligible:
                card_in_standard = is_standard_set(card.card_set)
                if (past and card_in_standard) or (
                    not past and standard and not card_in_standard and kind != "zombeast_keywords"
                ):
                    continue
                if kind not in {"rewind", "outcast", "discover_any_card", "discover_rune_card"} and card.type != card_type:
                    continue
                if kind in {"rewind", "outcast"} and card.type in {"LOCATION", "HERO"}:
                    continue
                if (kind in {"discover_minion", "discover_deathrattle", "discover_beast", "discover_minion_any_cost",
                             "discover_dragon", "discover_taunt", "discover_odd_beast", "discover_any_card",
                             "past_arcane_spell", "spell_damage_minion", "discover_minimum_cost_minion"}
                        and not card.allows_class(deck.hero_class)):
                    continue
                if kind in {"discover_deathrattle", "deathrattle_cost"} and "DEATHRATTLE" not in card.mechanics:
                    continue
                if random_class:
                    matches = card.allows_class(random_class) and card.card_class != "NEUTRAL"
                elif random_school:
                    matches = card.spell_school == random_school
                elif random_tribe:
                    matches = bool(set(card.minion_types or ()) & {random_tribe, "ALL"})
                elif kind in {"dragon", "legendary_dragon", "discover_dragon"}:
                    matches = bool(set(card.minion_types or ()) & {"DRAGON", "ALL"}) and (
                        kind != "legendary_dragon" or card.rarity == "LEGENDARY"
                    )
                elif kind == "legendary_minion":
                    matches = card.rarity == "LEGENDARY"
                elif kind == "legendary_beast":
                    matches = card.rarity == "LEGENDARY" and bool(set(card.minion_types or ()) & {"BEAST", "ALL"})
                elif kind == "beast_cost":
                    matches = card.cost == cost and bool(set(card.minion_types or ()) & {"BEAST", "ALL"})
                elif kind == "shokk_beast":
                    matches = card.attack == cost and bool(set(card.minion_types or ()) & {"BEAST", "ALL"})
                elif kind == "void_demons":
                    matches = 1 <= card.cost <= 10 and bool(set(card.minion_types or ()) & {"DEMON", "ALL"})
                elif kind == "discover_demon_min_cost":
                    matches = card.cost >= cost and bool(set(card.minion_types or ()) & {"DEMON", "ALL"})
                elif kind in {"discover_beast", "random_beast", "discover_odd_beast"}:
                    matches = bool(set(card.minion_types or ()) & {"BEAST", "ALL"}) and (
                        kind != "discover_odd_beast" or (card.attack or 0) % 2 == 1
                    )
                elif kind in {"random_pirate", "random_murloc"}:
                    matches = bool(set(card.minion_types or ()) & {kind.removeprefix("random_").upper(), "ALL"})
                elif kind == "random_dragon_max_cost":
                    matches = card.cost <= cost and bool(set(card.minion_types or ()) & {"DRAGON", "ALL"})
                elif kind in {"zombeast_keywords", "zombeast_text"}:
                    matches = _zombeast_component(card, simple=kind == "zombeast_keywords")
                elif kind in schools:
                    matches = card.spell_school == schools[kind]
                elif kind == "class_spell":
                    matches = card.card_class != "NEUTRAL"
                elif kind == "discover_rune_card":
                    matches = card.allows_class("DEATHKNIGHT") and bool(sum((card.rune_cost or {}).values()))
                elif kind in {"past_mage_spell", "mage_minion"}:
                    matches = card.card_class != "NEUTRAL" and card.allows_class("MAGE")
                elif kind == "warrior_dark_gift":
                    matches = card.card_class != "NEUTRAL" and card.allows_class("WARRIOR")
                elif kind == "random_demon":
                    matches = bool(set(card.minion_types or ()) & {"DEMON", "ALL"})
                elif kind == "random_spell":
                    matches = True
                elif kind == "spell_damage_minion":
                    matches = "SPELLPOWER" in card.mechanics
                elif discovery_class:
                    matches = (card.card_class != "NEUTRAL" and card.allows_class(discovery_class)
                               and (not cost or card.cost <= cost))
                elif kind == "past_legendary":
                    matches = card.rarity == "LEGENDARY"
                elif kind == "past_minion":
                    matches = not cost or card.cost == cost
                elif kind == "rewind":
                    matches = "REWIND" in card.mechanics or plain_text(card.text).startswith("Rembobinage")
                elif kind == "outcast":
                    matches = bool(re.search(r"\bmarginal\s*:", plain_text(card.text), re.IGNORECASE))
                elif kind in {"random_minion", "random_weapon", "discover_minion_any_cost", "discover_taunt",
                              "discover_any_card"}:
                    matches = True
                elif kind == "minion_budget":
                    matches = 0 < card.cost <= cost
                else:
                    matches = card.cost >= cost if minimum else card.cost == cost
                if matches and (not taunt or "TAUNT" in card.mechanics):
                    candidates.setdefault((card.name.casefold(), card.card_class), card)
            pool = {}
            supported = 0
            for card in candidates.values():
                parsed = compile_candidate(card.id)
                if parsed is None or not _pool_metadata_complete(card, parsed):
                    if pool_blockers is not None:
                        pool_blockers.setdefault(group, set()).add(card.id)
                    continue
                if kind == "random_demon" and parsed.deathrattle:
                    dependencies.add(RANDOM_MINION_POOL)
                pool[card.id] = parsed
                supported += 1
            if kind == "spell":
                return pool, f"Sorts à {cost} mana : aucun effet géré dans le catalogue." if candidates and not supported else ""
            if not candidates:
                return pool, f"{label} : groupe absent du catalogue."
            if not supported:
                return pool, f"{label} : aucun candidat dont les effets et métadonnées sont gérés."
            return pool, ""

        for key, dependencies in summon_sources.items():
            resolved = {}
            failures = []
            pending = list(dependencies)
            while pending:
                group = pending.pop(0)
                if group in resolved:
                    continue
                pool, issue = inspect_pool(group)
                resolved[group] = pool
                if issue:
                    failures.append(issue)
                for candidate in pool.values():
                    pending.extend(_summon_dependencies(candidate, deck.hero_class))
            if failures:
                spell_failures = sum(issue.startswith("Sorts à ") for issue in failures)
                if spell_failures:
                    summary = f"Ascension de Yogg-Saron : {spell_failures} groupes de sorts incomplets."
                    failures = [summary, *(issue for issue in failures if not issue.startswith("Sorts à "))]
                issues[key] = " ".join(failures)
            else:
                for group, pool in resolved.items():
                    cards.update(pool)
                    pools[group] = tuple(pool)
    return cards, issues, pools
