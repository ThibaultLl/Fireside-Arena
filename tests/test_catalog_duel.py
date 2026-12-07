import random
import unittest
from unittest.mock import patch

from hearthforge.core.card_effects import CARDS, CLASS_TOKENS, DuelCard
from hearthforge.core.catalog_duel import (
    BEAST_DISCOVERY_POOL, CLASS_SPELL_POOL, HOLY_SPELL_POOL, LEGENDARY_BEAST_POOL, LEGENDARY_MINION_POOL,
    NATURE_SPELL_POOL, RANDOM_MINION_POOL, RANDOM_WEAPON_POOL, VOID_DEMON_POOL,
    REWIND_POOL, SHADOW_SPELL_POOL, UNGORO_REWARD_CARDS, WATFIN_DISCOVERY_POOL,
    ZOMBEAST_KEYWORD_POOL, ZOMBEAST_TEXT_POOL, catalog_card,
)
from hearthforge.core.duel_ai import choose_action
from hearthforge.core.engine import (
    ACORN, BANANA, COIN, DARK_EMBRACE, DRAW, FINAL_RECKONING, HERO_TARGET, OWN_HERO_TARGET,
    DuelEngine, Location, ScheduledEffect, Spell, SpellComposition, Unit,
)
from hearthforge.core.models import Card, Deck
from hearthforge.core.solo_readiness import _can_generate_from_catalog, inspect_deck


def card(key, kind, text="", attack=None, health=None):
    return Card(key, key, "MAGE", 1, attack, health, kind, "COMMON", text)


class CatalogDuelTest(unittest.TestCase):
    def test_cannot_attack_text_compiles_independently_of_taunt(self):
        unit = catalog_card(card("sleeping_guard", "MINION", "Ne peut pas attaquer.", 2, 4))
        self.assertTrue(unit.cannot_attack)
        self.assertFalse(unit.guard)

    def test_cannot_attack_clause_composes_with_an_end_turn_effect(self):
        unit = catalog_card(card("sleeping_aegis", "MINION",
                                  "Ne peut pas attaquer.\nÀ la fin de votre tour, gagne 1 point d’armure.", 2, 4))
        self.assertTrue(unit.cannot_attack)
        self.assertEqual(unit.end_turn_spell, Spell("armor", 1))

    def test_rush_minion_gets_another_attack_after_killing_a_minion(self):
        hunter = card("kill_runner", "MINION",
                      "Ruée. Une fois qu’il a attaqué et tué un serviteur, il peut attaquer de nouveau.", 2, 2)
        hunter.mechanics = ["RUSH"]
        prey = card("small_prey", "MINION", "", 0, 1)
        self.solo_engine([hunter, prey])
        runner = self.engine._summon(self.player, hunter.id)
        self.engine._summon(self.enemy, prey.id)
        self.engine._summon(self.enemy, prey.id)
        self.act("strike", index=0, target=0)
        self.assertEqual((runner.attacks, runner.ready, len(self.enemy.board)), (0, True, 1))
        self.act("strike", index=0, target=0)
        self.assertEqual((runner.attacks, len(self.enemy.board)), (0, 0))

    def test_minion_grows_for_each_friendly_death(self):
        grower = card("death_grower", "MINION",
                      "Gagne +1 ATQ chaque fois qu’un serviteur allié meurt.", 2, 2)
        ally = card("death_ally", "MINION", "", 1, 1)
        self.solo_engine([grower, ally])
        source = self.engine._summon(self.player, grower.id)
        victim = self.engine._summon(self.player, ally.id)
        victim.health = 0
        self.engine._resolve_deaths()
        self.assertEqual((source.attack, source.health), (3, 2))

    def test_battlecry_buffs_one_random_minion_in_hand(self):
        caller = card("handcaller", "MINION",
                      "Cri de guerre : donne +2/+3 à un serviteur aléatoire de votre main.", 2, 2)
        ally = card("hand_ally", "MINION", "", 1, 1)
        self.solo_engine([caller, ally])
        self.player.hand = [caller.id, ally.id]
        self.act("play", index=0)
        buffed = self.engine.cards[self.player.hand[0]]
        self.assertEqual((buffed.attack, buffed.health), (3, 4))

    def test_combo_minion_bonus_uses_the_shared_effect_parser(self):
        unit = catalog_card(card("combo_unit", "MINION", "Combo : gagne +3 ATQ.", 2, 2))
        self.assertEqual(unit.condition, "combo")
        self.assertEqual(unit.bonus, Spell("buff_source_minion", 3))

    def test_targeted_combo_minion_resolves_the_selected_target(self):
        unit = card("combo_bolt", "MINION", "Combo : inflige 2 points de dégâts.", 2, 2)
        self.solo_engine([unit])
        self.player.cards_played = 1
        self.player.hand = [unit.id]
        self.act("play", index=0, target=HERO_TARGET)
        self.assertEqual(self.enemy.resolve, 28)

    def test_targeted_outcast_minion_resolves_at_a_hand_edge(self):
        unit = card("outcast_bolt", "MINION", "Marginal : inflige 2 points de dégâts.", 2, 2)
        self.solo_engine([unit])
        self.player.hand = [unit.id, "damage"]
        self.act("play", index=0, target=HERO_TARGET)
        self.assertEqual(self.enemy.resolve, 28)

    def test_battlecry_can_damage_its_own_hero(self):
        source = card("self_harm", "MINION", "Cri de guerre : inflige 5 points de dégâts à votre héros.", 3, 3)
        self.solo_engine([source])
        self.player.hand = [source.id]
        self.act("play", index=0)
        self.assertEqual(self.player.resolve, 25)

    def test_battlecry_damages_and_buffs_the_same_surviving_target(self):
        source = card("wounded_ally", "MINION",
                      "Cri de guerre : inflige 1 point de dégâts à un serviteur et lui donne +1 ATQ.", 3, 3)
        target = card("wounded_target", "MINION", "", 1, 3)
        self.solo_engine([source, target])
        self.player.hand = [source.id]
        victim = self.engine._summon(self.enemy, target.id)
        self.act("play", index=0, target=0)
        self.assertEqual((victim.health, victim.attack), (2, 2))

    def test_battlecry_sets_both_players_mana_crystals(self):
        source = card("mana_equalizer", "MINION",
                      "Cri de guerre : fait passer les cristaux de mana de chaque joueur à 1.", 3, 3)
        self.solo_engine([source])
        self.player.hand = [source.id]
        self.player.max_mana = self.player.energy = 8
        self.enemy.max_mana = self.enemy.energy = 6
        self.act("play", index=0)
        self.assertEqual((self.player.max_mana, self.player.energy), (1, 1))
        self.assertEqual((self.enemy.max_mana, self.enemy.energy), (1, 1))

    def test_generic_targeted_battlecries_set_stats_or_heal_from_health(self):
        setter = card("stat_setter", "MINION",
                      "Cri de guerre : fait passer l’ATQ et les PV d’un serviteur à 1.", 2, 2)
        healer = card("health_harvester", "MINION",
                      "Cri de guerre : détruit un serviteur et gagne ses points de vie.", 2, 2)
        target = card("large_target", "MINION", "", 4, 5)
        self.solo_engine([setter, healer, target])
        self.player.hand = [setter.id, healer.id]
        victim = self.engine._summon(self.enemy, target.id)
        self.act("play", index=0, target=0)
        self.assertEqual((victim.attack, victim.health), (1, 1))
        self.player.resolve = 20
        self.act("play", index=0, target=0)
        self.assertEqual((victim.health, self.player.resolve), (0, 21))

    def test_self_attack_trigger_can_damage_its_controller(self):
        attacker = card("backlash_attacker", "MINION",
                        "Chaque fois que ce serviteur attaque, inflige 2 points de dégâts à votre héros.", 2, 3)
        self.solo_engine([attacker])
        unit = self.engine._summon(self.player, attacker.id)
        unit.ready = True
        self.act("strike", index=0, target=HERO_TARGET)
        self.assertEqual((self.player.resolve, self.enemy.resolve), (28, 28))

    def test_assemble_builds_a_playable_minion_from_supported_text_halves(self):
        assembler = catalog_card(card(
            "assembler", "MINION", "Cri de guerre : vous assemblez un serviteur coûtant 4 cristaux.", 3, 3,
        ))
        base = DuelCard("Base", 4, "Cri de guerre : vous piochez une carte.", 2, 5,
                        battlecry=Spell("draw", 1), collection_classes=frozenset({"MAGE"}))
        side_a = DuelCard("Option A", 4, "Râle d’agonie : gagne 2 points d’armure.", 7, 1,
                          deathrattle=Spell("armor", 2), collection_classes=frozenset({"MAGE"}))
        side_b = DuelCard("Option B", 5, "Cri de guerre : gagne 3 points d’armure.", 1, 7,
                          battlecry=Spell("armor", 3), collection_classes=frozenset({"MAGE"}))
        self.cards[assembler.name] = assembler
        self.cards.update({"assembly_base": base, "assembly_a": side_a, "assembly_b": side_b})
        self.engine.cards.update(self.cards)
        self.engine.summon_pools[RANDOM_MINION_POOL] = ("assembly_base", "assembly_a", "assembly_b")
        self.engine.rng.choice = lambda options: options[0]
        self.engine.rng.sample = lambda options, count: list(options)[:count]
        self.player.hand = [assembler.name]

        self.act("play", index=0)
        self.assertTrue(self.engine.choice.assembly)
        self.act("choose", index=0)

        assembled_key = self.player.hand[0]
        assembled = self.engine.cards[assembled_key]
        self.assertEqual((assembled.name, assembled.cost, assembled.attack, assembled.health),
                         ("Base", 4, 2, 5))
        self.assertIsNone(assembled.battlecry)
        self.assertEqual(assembled.deathrattle, Spell("draw", 1))
        self.assertEqual(assembled.description, "Râle d’agonie : vous piochez une carte.")
        self.assertEqual(self.player.last_discover_turn, -1)

    def test_elise_crafts_a_two_effect_location_and_fires_geyser_on_final_use(self):
        elise_source = card("TLC_100", "MINION",
                            "Cri de guerre : si votre deck de départ contenait 10 cartes de coûts différents, "
                            "crée un lieu personnalisé.", 3, 5)
        elise = catalog_card(elise_source)
        self.assertEqual(elise.battlecry, Spell("elise_craft", 10))
        self.solo_engine([elise_source])
        self.player.starting_deck = tuple(f"cost_{cost}" for cost in range(10))
        for cost in range(10):
            self.engine.cards[f"cost_{cost}"] = DuelCard(f"Coût {cost}", cost, "")
        self.player.hand = [elise_source.id]
        self.engine._resolve_effect(0, elise.battlecry, source_card=elise_source.id)
        self.act("choose", index=0)  # lieu à 1 mana
        self.act("choose", index=0)  # geyser
        self.act("choose", index=0)  # armure
        location_key = self.player.hand[-1]
        location_card = self.engine.cards[location_key]
        self.assertEqual((location_card.cost, location_card.health, location_card.spell.kind), (1, 2, "elise_location"))
        self.assertEqual(location_card.deathrattle, Spell("enemy_team", 1))
        self.engine._place_location(self.player, location_key)
        enemy = self.engine.players[1]
        enemy.resolve = 30
        self.engine._activate_location(0, 0, None)
        self.assertEqual((enemy.resolve, self.player.armor), (30, 3))
        self.engine.turn += 4
        self.engine._activate_location(0, 0, None)
        self.assertEqual((enemy.resolve, self.player.armor), (29, 6))

    def test_trailing_dragon_condition_wraps_a_targeted_battlecry(self):
        source = card("dragon_corruptor", "MINION",
                      "Cri de guerre : inflige 3 points de dégâts si vous avez un dragon en main.", 5, 4)
        dragon = card("held_dragon", "MINION", "", 4, 4)
        dragon.minion_types = ("DRAGON",)
        self.solo_engine([source, dragon])
        self.player.hand = [source.id, dragon.id]
        self.act("play", index=0, target=HERO_TARGET)
        self.assertEqual(self.enemy.resolve, 27)

    def test_battlecry_buff_targets_the_declared_minion_tribe(self):
        source = card("mech_caller", "MINION", "Cri de guerre : donne +2/+2 à un méca allié.", 2, 2)
        mech = card("mech_target", "MINION", "", 1, 1)
        mech.minion_types = ("MECHANICAL",)
        other = card("plain_target", "MINION", "", 1, 1)
        self.solo_engine([source, mech, other])
        self.player.hand = [source.id]
        chosen = self.engine._summon(self.player, mech.id)
        self.act("play", index=0, target="own:0")
        self.assertEqual((chosen.attack, chosen.health), (3, 3))

    def test_all_minion_types_clause_compiles_as_a_shared_type(self):
        unit = catalog_card(card("all_types", "MINION", "Ce serviteur est de tous les types.", 2, 2))
        self.assertEqual(unit.minion_types, frozenset({"ALL"}))

    def test_combo_can_buff_a_selected_friendly_minion(self):
        combo = card("combo_buff", "MINION", "Combo : donne +2 ATQ à un serviteur allié.", 2, 2)
        ally = card("combo_buff_target", "MINION", "", 1, 1)
        self.solo_engine([combo, ally])
        self.player.cards_played = 1
        self.player.hand = [combo.id]
        selected = self.engine._summon(self.player, ally.id)
        self.act("play", index=0, target="own:0")
        self.assertEqual(selected.attack, 3)

    def test_generic_targeted_battlecry_can_swap_minion_stats(self):
        source = card("stat_alchemist", "MINION", "Cri de guerre : échange l’ATQ et les PV d’un serviteur.", 2, 2)
        target = card("stat_target", "MINION", "", 4, 2)
        self.solo_engine([source, target])
        self.player.hand = [source.id]
        unit = self.engine._summon(self.enemy, target.id)
        self.act("play", index=0, target=0)
        self.assertEqual((unit.attack, unit.health), (2, 4))

    def test_generic_adjacent_buff_resolves_after_placement(self):
        middle = card("middle", "MINION",
                      "Cri de guerre : donne +1/+1 et Provocation aux serviteurs adjacents.", 1, 2)
        ally = card("ally", "MINION", "", 1, 2)
        self.solo_engine([middle, ally])
        first = self.engine._summon(self.player, ally.id)
        self.engine._summon(self.player, ally.id)
        third = self.engine._summon(self.player, ally.id)
        self.player.hand = [middle.id]
        self.act("play", index=0, position=2)
        self.assertFalse(first.granted_taunt)
        for neighbor in (self.player.board[1], third):
            self.assertEqual((neighbor.attack, neighbor.health), (2, 3))
            self.assertTrue(neighbor.granted_taunt)

    def test_trial_battlecry_builds_a_spell_from_the_chosen_components(self):
        kazakus = card("CAP_405", "MINION",
                       "Cri de guerre : vous organisez un simulacre de procès, puis choisissez sa durée !", 3, 3)
        self.solo_engine([kazakus])
        self.player.hand = [kazakus.id]
        with patch.object(self.engine.rng, "sample", side_effect=lambda options, count: sorted(options)[-count:]):
            self.act("play", index=0, position=0)
            self.act("choose", index=self.engine.choice.offered_cards.index("duel_trial_effect:8"))
            self.act("choose", index=self.engine.choice.offered_cards.index("duel_trial_effect:7"))
        self.act("choose", index=0)
        self.player.resolve = 12
        self.act("play", index=0)
        self.assertEqual(self.player.resolve, 24)
        lord = self.player.board[-1]
        self.assertEqual((lord.attack, lord.health), (3, 9))
        lord.health = 0
        self.engine._resolve_deaths()
        self.assertEqual([unit.card_id for unit in self.player.board[1:]], ["duel_trial_voidwalker"] * 3)

    def test_spell_composition_chooses_distinct_effects_then_schedules_the_result(self):
        self.solo_engine([])
        self.engine.cards.update({
            "armor_option": DuelCard("Armure", 0, "Gagne 3 armure.", spell=Spell("armor", 3)),
            "draw_option": DuelCard("Pioche", 0, "Pioche une carte.", spell=Spell("draw", 1)),
            "delay_option": DuelCard("Sort différé", 2, "Au début de votre prochain tour.",
                                     effect="catalog_spell", spell=Spell("scheduled_sequence", 1)),
        })
        self.player.hand = []
        self.player.deck = ["damage", "damage"]
        self.engine._offer_spell_composition(
            0, SpellComposition(("armor_option", "draw_option"), ("delay_option",), 2),
        )
        self.act("choose", index=self.engine.choice.offered_cards.index("armor_option"))
        self.assertEqual(self.engine.choice.offered_cards, ("draw_option",))
        self.act("choose", index=0)
        self.assertEqual(self.engine.choice.offered_cards, ("delay_option",))
        self.act("choose", index=0)
        self.assertEqual(len(self.player.hand), 1)
        self.act("play", index=0)
        self.assertEqual(self.player.armor, 0)
        self.assertEqual(self.player.energy, 8)
        self.act("end")
        self.engine.apply(1, {"kind": "end", "revision": self.engine.revision})
        self.assertEqual(self.player.armor, 3)
        self.assertEqual(self.player.hand, ["damage", "damage"])

    def test_scheduled_effect_waits_for_the_requested_controller_starts(self):
        source = card("source", "SPELL", "Vous gagnez 1 point d’armure.")
        self.solo_engine([source])
        self.player.next_turn_effects.append(ScheduledEffect(source.id, Spell("armor", 3), starts_remaining=2))
        for before, after in ((0, 0), (0, 3), (3, 3)):
            self.act("end")
            self.assertEqual(self.player.armor, before)
            self.engine.apply(1, {"kind": "end", "revision": self.engine.revision})
            self.assertEqual(self.player.armor, after)
        self.assertEqual(self.player.next_turn_effects, [])

    def test_generic_conditional_battlecry_buffs_before_copying_source(self):
        source = card("source", "MINION",
                      "Cri de guerre : si vous avez 10 PV ou moins, gagne +5/+5 et invoque une copie de ce serviteur.",
                      2, 2)
        self.solo_engine([source])
        self.player.hand = [source.id, source.id]
        self.act("play", index=0, position=0)
        self.assertEqual([(unit.attack, unit.health) for unit in self.player.board], [(2, 2)])
        self.player.resolve = 10
        self.act("play", index=0, position=1)
        self.assertEqual([(unit.attack, unit.health) for unit in self.player.board], [(2, 2), (7, 7), (7, 7)])

    def test_generic_cast_trigger_fires_only_for_its_school(self):
        watcher = card("watcher", "MINION",
                       "Une fois que vous avez lancé un sort de feu, vous obtenez un Élémentaire aléatoire.", 1, 2)
        flame = card("flame", "SPELL", "Vous gagnez 1 point d’armure.")
        frost = card("frost", "SPELL", "Vous gagnez 1 point d’armure.")
        flame.spell_school = "FIRE"
        frost.spell_school = "FROST"
        elemental = card("elemental", "MINION", "", 1, 1)
        elemental.minion_types = ["ELEMENTAL"]
        self.solo_engine([watcher, flame, frost, elemental])
        self.engine.summon_pools[("random_tribe:ELEMENTAL", 0)] = (elemental.id,)
        self.engine._summon(self.player, watcher.id)
        self.player.hand = [frost.id, flame.id]
        self.act("play", index=0)
        self.assertEqual(self.player.hand, [flame.id])
        self.act("play", index=0)
        self.assertEqual(self.player.hand, [elemental.id])

    def test_generic_generation_filters_spell_class_and_discounts_generated_copy(self):
        source = card("source", "SPELL",
                      "Vous obtenez un sort de mage aléatoire. Il coûte (2) cristaux de moins.")
        mage = card("mage", "SPELL", "Vous piochez une carte.")
        priest = card("priest", "SPELL", "Vous piochez une carte.")
        mage.cost = 4
        priest.card_class = "PRIEST"
        catalog = {entry.id: entry for entry in (source, mage, priest)}
        _, _, pools = inspect_deck(Deck(0, "Test", "MAGE", [source.id]), catalog)
        self.assertIn(mage.id, pools[("random_class_spell:MAGE", 0)])
        self.assertNotIn(priest.id, pools[("random_class_spell:MAGE", 0)])
        self.solo_engine([source, mage, priest])
        self.engine.summon_pools.update(pools)
        self.player.hand = [source.id]
        self.act("play", index=0)
        self.assertEqual(len(self.player.hand), 1)
        self.assertEqual(self.engine.cards[self.player.hand[0]].cost, 2)
        self.assertEqual(self.engine.cards[mage.id].cost, 4)

    def test_generic_recruit_checks_cost_and_does_not_play_battlecry(self):
        recruit = card("recruit", "SPELL",
                       "Vous gagnez 6 points d’armure. Invoque un serviteur coûtant (4) cristaux ou moins de votre deck.")
        expensive = card("expensive", "MINION", "", 4, 4)
        expensive.cost = 5
        eligible = card("eligible", "MINION", "Cri de guerre : invoque une copie de ce serviteur.", 1, 2)
        self.solo_engine([recruit, expensive, eligible])
        self.player.deck = [eligible.id, expensive.id]
        self.player.hand = [recruit.id, eligible.id]
        self.act("play", index=0)
        self.assertEqual(self.player.armor, 6)
        self.assertEqual(self.player.deck, [expensive.id])
        self.assertEqual([unit.card_id for unit in self.player.board], [eligible.id])
        self.act("play", index=0, position=1)
        self.assertEqual([unit.card_id for unit in self.player.board], [eligible.id] * 3)

    def test_end_turn_random_buff_filters_wounds_tribe_and_source(self):
        supporter = card("supporter", "MINION",
                         "À la fin de votre tour, donne +2/+3 à un autre Dragon allié blessé aléatoire.", 1, 3)
        dragon = card("dragon", "MINION", "", 1, 3)
        outsider = card("outsider", "MINION", "", 1, 3)
        supporter.minion_types = dragon.minion_types = ["DRAGON"]
        self.solo_engine([supporter, dragon, outsider])
        source = self.engine._summon(self.player, supporter.id)
        injured = self.engine._summon(self.player, dragon.id)
        healthy = self.engine._summon(self.player, dragon.id)
        other = self.engine._summon(self.player, outsider.id)
        source.health = injured.health = other.health = 2
        self.act("end")
        self.assertEqual([(unit.attack, unit.health) for unit in (source, injured, healthy, other)],
                         [(1, 2), (3, 5), (1, 3), (1, 2)])

    def test_generic_cost_discount_counts_deaths_on_both_sides(self):
        recruit = card("recruit", "MINION",
                       "Coûte (1) cristaux de moins pour chaque serviteur mort pendant ce tour.\n"
                       "Cri de guerre : vous piochez une carte.", 3, 3)
        recruit.cost = 5
        fodder = card("fodder", "MINION", "", 1, 1)
        self.solo_engine([recruit, fodder])
        self.player.hand = [recruit.id]
        self.player.deck = [fodder.id]
        self.engine._summon(self.player, fodder.id).health = 0
        self.engine._summon(self.enemy, fodder.id).health = 0
        self.engine._resolve_deaths()
        self.act("play", index=0, position=0)
        self.assertEqual(self.player.energy, 7)
        self.assertEqual(self.player.hand, [fodder.id])

    def test_generic_start_turn_destroy_checks_controller_and_skips_destroyed_triggers(self):
        sweeper = card("sweeper", "MINION", "Au début de votre tour, détruit TOUS les serviteurs.", 0, 7)
        pinger = card("pinger", "MINION", "Au début de votre tour, inflige 4 points de dégâts au héros adverse.", 1, 2)
        self.solo_engine([sweeper, pinger])
        self.engine._summon(self.player, sweeper.id)
        self.engine._summon(self.player, pinger.id)
        self.engine._summon(self.enemy, pinger.id)
        seat = self.engine.active
        self.act("end")
        self.assertEqual(len(self.player.board), 2)
        self.assertEqual(self.player.resolve, 26)
        self.engine.apply(1 - seat, {"kind": "end", "revision": self.engine.revision})
        self.assertEqual(self.player.board, [])
        self.assertEqual(self.enemy.board, [])
        self.assertEqual(self.enemy.resolve, 30)

    def test_generic_end_turn_effects_buff_hand_and_damage_opponent(self):
        supporter = card("supporter", "MINION",
                         "À la fin de votre tour, donne +2/+3 à chaque serviteur dans votre main.", 1, 2)
        attacker = card("attacker", "MINION",
                        "À la fin de votre tour, inflige 4 points de dégâts au héros adverse.", 2, 2)
        reserve = card("reserve", "MINION", "", 1, 1)
        self.solo_engine([supporter, attacker, reserve])
        self.engine._summon(self.player, supporter.id)
        self.engine._summon(self.player, attacker.id)
        self.player.hand = [reserve.id]
        self.act("end")
        buffed = self.engine.cards[self.player.hand[0]]
        self.assertEqual((buffed.attack, buffed.health), (3, 4))
        self.assertEqual(self.enemy.resolve, 26)

    def test_generic_deathrattle_spell_replays_effect_without_killing_target(self):
        coinbearer = card("coinbearer", "MINION", "Râle d’agonie : vous obtenez une carte La Pièce.", 1, 2)
        trigger = card("rattle_replay", "SPELL", "Déclenche le Râle d’agonie d’un serviteur allié.")
        self.solo_engine([coinbearer, trigger])
        unit = self.engine._summon(self.player, coinbearer.id)
        self.player.hand = [trigger.id]
        self.act("play", index=0, target="own:0")
        self.assertEqual(self.player.hand, [COIN])
        self.assertIs(self.player.board[0], unit)

    def test_generic_summon_sequence_uses_distinct_cost_pools_in_order(self):
        summoner = card("generic_summoner", "SPELL",
                        "Invoque deux serviteurs aléatoires avec Provocation coûtant respectivement 1 et 3 cristaux.")
        first = card("generic_first", "MINION", "Provocation", 1, 2)
        second = card("generic_second", "MINION", "Provocation", 2, 4)
        second.cost = 3
        self.solo_engine([summoner, first, second])
        self.engine.summon_pools.update({("taunt_exact", 1): (first.id,), ("taunt_exact", 3): (second.id,)})
        self.player.hand = [summoner.id]
        self.act("play", index=0)
        self.assertEqual([unit.card_id for unit in self.player.board], [first.id, second.id])

    def test_generic_damage_trigger_draws_on_lethal_hit_but_not_through_shield(self):
        source = card("generic_damaged_draw", "MINION",
                      "Chaque fois que ce serviteur subit des dégâts, vous piochez une carte.", 1, 2)
        fuel = card("generic_damage_draw_fuel", "MINION", "", 1, 1)
        self.solo_engine([source, fuel])
        unit = self.engine._summon(self.player, source.id)
        unit.shield = True
        self.player.deck = [fuel.id]
        self.player.hand = []
        self.engine._damage_unit(unit, 2)
        self.engine._resolve_deaths()
        self.assertEqual(self.player.hand, [])
        self.engine._damage_unit(unit, 2)
        self.engine._resolve_deaths()
        self.assertEqual(self.player.hand, [fuel.id])
        self.assertEqual(self.player.board, [])

    def test_generic_damage_observer_gains_attack_when_any_minion_is_damaged(self):
        watcher = card("generic_damage_observer", "MINION",
                       "Chaque fois qu'un serviteur subit des dégâts, gagne +1 ATQ.", 2, 4)
        victim = card("generic_damage_victim", "MINION", "", 1, 4)
        self.solo_engine([watcher, victim])
        observer = self.engine._summon(self.player, watcher.id)
        enemy = self.engine._summon(self.enemy, victim.id)
        self.engine._damage_unit(enemy, 2)
        self.engine._resolve_deaths()
        self.assertEqual((observer.attack, enemy.health), (3, 2))

    def test_generic_damage_reflection_uses_damage_that_reached_the_minion(self):
        reflector = card("generic_damage_reflector", "MINION",
                         "Chaque fois que ce serviteur subit des dégâts, inflige le même montant de dégâts à votre héros.",
                         1, 3)
        self.solo_engine([reflector])
        unit = self.engine._summon(self.player, reflector.id)
        unit.shield = True
        self.engine._damage_unit(unit, 3)
        self.engine._resolve_deaths()
        self.assertEqual(self.player.resolve, 30)
        self.engine._damage_unit(unit, 2)
        self.engine._resolve_deaths()
        self.assertEqual((self.player.resolve, unit.health), (28, 1))

    def test_generic_start_turn_attack_setter_uses_the_source_minion(self):
        setter = card("generic_start_attack", "MINION",
                      "Au début de votre tour, porte l'attaque de ce serviteur à 3.", 0, 3)
        self.solo_engine([setter])
        unit = self.engine._summon(self.player, setter.id)
        unit.attack = 1
        self.engine._run_board_triggers(self.player, unit, "start_turn")
        self.assertEqual(unit.attack, 3)

    def test_generic_opponent_spell_trigger_buffs_its_source_minion(self):
        watcher = card("generic_spell_watcher", "MINION",
                       "Chaque fois que votre adversaire lance un sort, gagne +1 ATQ.", 1, 3)
        bolt = card("generic_spell_bolt", "SPELL", "Inflige 1 point de dégâts.")
        self.solo_engine([watcher, bolt])
        source = self.engine._summon(self.engine.players[1 - self.engine.active], watcher.id)
        self.player.hand = [bolt.id]
        self.act("play", index=0, target=HERO_TARGET)
        self.assertEqual(source.attack, 2)

    def test_generic_targetless_heal_restores_its_controller(self):
        healing = card("generic_targetless_heal", "SPELL", "Rend 3 points de vie.")
        self.solo_engine([healing])
        self.player.resolve = 20
        self.player.hand = [healing.id]
        self.act("play", index=0)
        self.assertEqual(self.player.resolve, 23)

    def test_lifesteal_weapon_heals_hero_from_combat_damage(self):
        weapon = card("generic_lifesteal_weapon", "WEAPON", "Vol de vie", 2, 2)
        self.solo_engine([weapon])
        self.player.resolve = 20
        self.player.hand = [weapon.id]
        self.act("play", index=0)
        self.act("strike", index=HERO_TARGET, target=HERO_TARGET)
        self.assertEqual(self.player.resolve, 22)

    def test_generic_end_turn_draw_uses_the_existing_trigger_loop(self):
        drawer = card("generic_end_turn_draw", "MINION",
                      "Vous piochez une carte à la fin de votre tour.", 1, 2)
        fuel = card("generic_end_turn_draw_fuel", "MINION", "", 1, 1)
        self.solo_engine([drawer, fuel])
        self.engine._summon(self.player, drawer.id)
        self.player.hand = []
        self.player.deck = [fuel.id]
        self.act("end")
        self.assertEqual(self.player.hand, [fuel.id])

    def test_generic_battlecry_returns_selected_ally_without_deathrattle(self):
        caller = card("generic_bounce_battlecry", "MINION",
                      "Cri de guerre : renvoie un serviteur allié du champ de bataille et le place dans votre main.",
                      2, 2)
        ally = card("generic_bounce_ally", "MINION", "", 1, 2)
        self.solo_engine([caller, ally])
        self.engine._summon(self.player, ally.id)
        self.player.hand = [caller.id]
        self.act("play", index=0, target="own:0")
        self.assertEqual(self.player.hand, [ally.id])
        self.assertEqual([unit.card_id for unit in self.player.board], [caller.id])

    def test_random_damage_to_two_enemy_minions_uses_generic_multi_hit(self):
        spell = card("generic_multi_hit", "SPELL",
                     "Inflige 2 points de dégâts à deux serviteurs adverses aléatoires.")
        victim = card("generic_multi_hit_victim", "MINION", "", 1, 8)
        self.solo_engine([spell, victim])
        self.engine._summon(self.enemy, victim.id)
        self.player.hand = [spell.id]
        self.act("play", index=0)
        self.assertEqual(self.enemy.board[0].health, 4)

    def test_split_enemy_damage_accepts_all_adversaries_wording(self):
        spell = card("generic_split_damage", "SPELL",
                     "Inflige 3 points de dégâts répartis de façon aléatoire entre tous les adversaires.")
        self.solo_engine([spell])
        self.player.hand = [spell.id]
        self.act("play", index=0)
        self.assertEqual(self.enemy.resolve, 27)

    def test_generic_attack_aura_applies_while_its_source_is_present(self):
        aura = card("generic_attack_aura", "MINION", "Vos autres serviteurs ont +1 ATQ.", 1, 3)
        ally = card("generic_aura_ally", "MINION", "", 2, 2)
        self.solo_engine([aura, ally])
        self.engine._summon(self.player, aura.id)
        unit = self.engine._summon(self.player, ally.id)
        owner = self.engine.players.index(self.player)
        self.assertEqual(self.engine._unit_attack(owner, unit), 3)
        self.player.board[0].silenced = True
        self.assertEqual(self.engine._unit_attack(owner, unit), 2)

    def test_generic_minion_buff_composes_attack_health_and_taunt(self):
        spell = card("generic_buff_stats", "SPELL", "Confère Provocation et +2/+3 à un serviteur.")
        ally = card("generic_buff_target", "MINION", "", 1, 1)
        self.solo_engine([spell, ally])
        unit = self.engine._summon(self.player, ally.id)
        self.player.hand = [spell.id]
        self.act("play", index=0, target="own:0")
        self.assertEqual((unit.attack, unit.health, unit.max_health, unit.granted_taunt), (3, 4, 4, True))

    def test_generic_end_turn_randomly_buffs_another_friendly_minion(self):
        source_card = card("generic_random_buff_source", "MINION",
                           "À la fin de votre tour, donne +1 ATQ à un autre serviteur allié aléatoire.", 1, 3)
        ally_a = card("generic_random_buff_a", "MINION", "", 1, 2)
        ally_b = card("generic_random_buff_b", "MINION", "", 2, 2)
        self.solo_engine([source_card, ally_a, ally_b])
        source = self.engine._summon(self.player, source_card.id)
        first = self.engine._summon(self.player, ally_a.id)
        second = self.engine._summon(self.player, ally_b.id)
        self.engine._run_board_triggers(self.player, source, "end_turn")
        self.assertEqual((source.attack, first.attack + second.attack), (1, 4))

    def test_generic_draw_trigger_discounts_the_drawn_card(self):
        discount = card("generic_draw_discount", "MINION",
                        "Chaque fois que vous piochez une carte, réduit son coût de (1) cristaux.", 1, 3)
        fuel = card("generic_draw_discount_fuel", "MINION", "", 1, 2)
        fuel.cost = 4
        self.solo_engine([discount, fuel])
        self.engine._summon(self.player, discount.id)
        self.player.hand = []
        self.engine._receive_drawn(self.player, fuel.id)
        self.assertEqual(self.engine.cards[self.player.hand[0]].cost, 3)

    def test_generic_discard_event_buffs_its_source_minion(self):
        grower = card("generic_discard_grower", "MINION",
                      "Chaque fois que vous vous défaussez d'une carte, gagne +2/+1.", 1, 3)
        fuel = card("generic_discard_fuel", "MINION", "", 1, 2)
        self.solo_engine([grower, fuel])
        source = self.engine._summon(self.player, grower.id)
        self.player.hand = [fuel.id]
        self.engine._discard_random_cards((self.player,), 1)
        self.assertEqual((source.attack, source.health), (3, 4))

    def test_generic_spell_event_can_summon_and_generate(self):
        totem = card("generic_spell_totem", "MINION",
                     "Chaque fois que vous lancez un sort, invoque un totem de base aléatoire.", 1, 3)
        fireball = card("generic_spell_fireball", "MINION",
                        "Chaque fois que vous lancez un sort, ajoute un sort boule de feu dans votre main.", 1, 3)
        spell = card("generic_spell_event_source", "SPELL", "Inflige 1 point de dégâts.")
        self.solo_engine([totem, fireball, spell])
        self.engine._summon(self.player, totem.id)
        self.engine._summon(self.player, fireball.id)
        self.player.hand = [spell.id]
        self.act("play", index=0, target=HERO_TARGET)
        self.assertEqual(len(self.player.board), 3)
        self.assertEqual(self.player.hand, ["CS2_029"])

    def test_generic_draw_event_buffs_and_summons_by_reusable_trigger(self):
        grower = card("generic_draw_grower", "MINION",
                      "Chaque fois que vous piochez une carte, gagne +1/+1.", 1, 2)
        summoner = card("generic_draw_summoner", "MINION",
                        "Chaque fois que vous piochez une carte,& invoque un Démon 1/1 avec Ruée.", 1, 2)
        fuel = card("generic_draw_trigger_fuel", "MINION", "", 1, 1)
        self.solo_engine([grower, summoner, fuel])
        source = self.engine._summon(self.player, grower.id)
        self.engine._summon(self.player, summoner.id)
        self.player.hand = []
        self.engine._receive_drawn(self.player, fuel.id)
        summoned = self.player.board[-1]
        self.assertEqual((source.attack, source.health), (2, 3))
        self.assertEqual(self.engine._keywords(summoned), frozenset({"RUSH"}))
        self.assertIn("DEMON", self.engine.cards[summoned.card_id].minion_types)

    def test_generic_opponent_draw_trigger_adds_fixed_cost_copy(self):
        watcher = card("generic_opponent_draw_copy", "MINION",
                       "Chaque fois que votre adversaire pioche une carte, en ajoute une copie coûtant (2) cristaux dans votre main.",
                       1, 3)
        fuel = card("generic_opponent_draw_fuel", "MINION", "", 1, 1)
        fuel.cost = 4
        self.solo_engine([watcher, fuel])
        self.engine._summon(self.player, watcher.id)
        self.player.hand = []
        self.enemy.hand = []
        self.engine._receive_drawn(self.enemy, fuel.id)
        self.assertEqual(self.enemy.hand, [fuel.id])
        self.assertEqual(self.engine.cards[self.player.hand[0]].cost, 2)

    def test_generic_combo_stats_scale_with_other_cards_played_this_turn(self):
        combo = card("generic_combo_growth", "MINION",
                     "Combo : gagne +2/+2 pour chaque autre carte que vous avez jouée pendant ce tour.", 1, 1)
        self.solo_engine([combo])
        self.player.cards_played = 1
        self.player.hand = [combo.id]
        self.act("play", index=0)
        unit = self.player.board[0]
        self.assertEqual((unit.attack, unit.health), (3, 3))

    def test_generic_combo_can_summon_a_defias_bandit(self):
        combo = card("generic_combo_defias", "MINION", "Combo : invoque un bandit défias 2/1.", 2, 2)
        self.solo_engine([combo])
        self.player.cards_played = 1
        self.player.hand = [combo.id]
        self.act("play", index=0)
        self.assertEqual([self.engine.cards[unit.card_id].name for unit in self.player.board],
                         [combo.name, "Bandit défias"])

    def test_generic_class_discover_resolves_french_class_list(self):
        source = card("generic_class_discover", "MINION",
                      "Cri de guerre : découvre une carte de chasseur, paladin ou guerrier.", 2, 2)
        compiled = catalog_card(source)
        self.assertEqual(compiled.battlecry, Spell("discover_classes", 3, token="HUNTER PALADIN WARRIOR"))

    def test_generic_battlecry_discards_a_requested_number_of_random_cards(self):
        source = card("generic_discard_two", "MINION",
                      "Charge. Cri de guerre : vous vous défaussez de deux cartes aléatoires.", 4, 3)
        source.mechanics = ["CHARGE"]
        first = card("generic_discard_two_first", "MINION", "", 1, 1)
        second = card("generic_discard_two_second", "MINION", "", 1, 1)
        self.solo_engine([source, first, second])
        self.player.hand = [source.id, first.id, second.id]
        self.act("play", index=0)
        self.assertEqual(self.player.hand, [])

    def test_generic_next_card_discounts_filter_secret_combo_and_elemental(self):
        secret_setter = card("generic_secret_setter", "MINION",
                             "Cri de guerre : le prochain Secret que vous jouez pendant ce tour coûte (1) cristaux.",
                             1, 2)
        combo_setter = card("generic_combo_setter", "MINION",
                            "Cri de guerre : la prochaine carte avec Combo que vous jouez pendant ce tour "
                            "coûte (2) cristaux de moins.", 1, 2)
        elemental_setter = card("generic_elemental_setter", "MINION",
                                "Cri de guerre : le prochain élémentaire que vous jouez coûte (1) cristaux de moins.",
                                1, 2)
        secret = card("generic_discounted_secret", "SPELL",
                      "Secret : quand votre adversaire joue un serviteur, le contre.")
        secret.cost = 3
        combo = card("generic_discounted_combo", "MINION", "Combo : gagne +1 ATQ.", 1, 1)
        combo.cost = 3
        elemental = card("generic_discounted_elemental", "MINION", "", 2, 2)
        elemental.cost = 4
        elemental.minion_types = ["ELEMENTAL"]
        self.solo_engine([secret_setter, combo_setter, elemental_setter, secret, combo, elemental])
        self.player.hand = [secret_setter.id, combo_setter.id, elemental_setter.id, secret.id, combo.id,
                            elemental.id]
        for _ in range(3):
            self.act("play", index=0)
        self.act("play", index=0)
        self.act("play", index=0)
        self.act("play", index=0)
        self.assertEqual(self.player.energy, 2)
        self.assertEqual(self.player.next_card_type_discounts, {})

    def test_generic_minion_play_trigger_draws_and_can_modify_the_played_minion(self):
        watcher = card("generic_watch_draw", "MINION", "Une fois que vous avez joué un serviteur, vous piochez une carte.", 1, 3)
        pinger = card("generic_watch_damage", "MINION", "Une fois que vous avez joué un serviteur, lui inflige 1 point de dégâts.", 1, 3)
        recruit = card("generic_watch_recruit", "MINION", "", 2, 4)
        self.solo_engine([watcher, pinger, recruit])
        self.engine._summon(self.player, watcher.id)
        self.engine._summon(self.player, pinger.id)
        self.player.deck = [recruit.id]
        self.player.hand = [recruit.id]
        self.act("play", index=0)
        self.assertEqual(self.player.hand, [recruit.id])
        self.assertEqual([unit.health for unit in self.player.board], [3, 3, 3])

    def test_filtered_draw_applies_stat_bonus_to_drawn_copy_only(self):
        source = card("generic_buffed_tutor", "SPELL", "Vous piochez un serviteur avec Provocation. Lui donne +2/+2.")
        guard = card("tutor_buff_guard", "MINION", "Provocation", 1, 3)
        guard.mechanics = ("TAUNT",)
        self.solo_engine([source, guard])
        self.player.hand = [source.id, guard.id]
        self.player.deck = [guard.id]
        self.act("play", index=0)
        original, drawn = (self.engine.cards[key] for key in self.player.hand)
        self.assertEqual((original.attack, original.health), (1, 3))
        self.assertEqual((drawn.attack, drawn.health), (3, 5))

    def test_filtered_draw_uses_tribes_and_keywords_without_card_ids(self):
        tutor = card("generic_tribe_tutor", "SPELL", "Vous piochez 2 Murlocs dans votre deck.")
        shield_tutor = card("generic_keyword_tutor", "SPELL", "Vous piochez un serviteur avec Bouclier divin.")
        murloc = card("generic_tutor_murloc", "MINION", "", 1, 1)
        murloc.minion_types = ["MURLOC"]
        shield = card("generic_tutor_shield", "MINION", "Bouclier divin", 1, 1)
        shield.mechanics = ("DIVINE_SHIELD",)
        self.solo_engine([tutor, shield_tutor, murloc, shield])
        self.player.hand = [tutor.id, shield_tutor.id]
        self.player.deck = [murloc.id, shield.id, murloc.id]
        self.act("play", index=0)
        self.assertEqual(self.player.hand, [shield_tutor.id, murloc.id, murloc.id])
        self.act("play", index=0)
        self.assertEqual(self.player.hand[-1], shield.id)
        self.assertEqual(self.player.fatigue, 0)

    def test_composed_spell_runs_catalog_actions_in_order_without_a_card_id_rule(self):
        source = card("composed_damage_and_draw", "SPELL", "Inflige 3 points de dégâts. Vous piochez une carte.")
        fuel = card("composed_fuel", "MINION", "", 1, 1)
        self.solo_engine([source, fuel])
        self.player.hand = [source.id]
        self.player.deck = [fuel.id]
        with self.assertRaises(ValueError):
            self.act("play", index=0)
        self.assertEqual(self.player.deck, [fuel.id])
        self.act("play", index=0, target=HERO_TARGET)
        self.assertEqual(self.enemy.resolve, 27)
        self.assertEqual(self.player.hand, [fuel.id])

    def test_aya_replaces_coins_and_the_jade_coin_summons_a_golem(self):
        aya = card("JAIL_504", "MINION", "Vous jouez toujours en deuxième.\nCri de guerre : choisissez une "
                   "contrefaçon améliorée pour remplacer vos cartes La pièce pendant cette partie. Vous en obtenez 3.", 6, 3)
        self.solo_engine([aya])
        self.player.hand = [aya.id, COIN]
        self.player.deck = [COIN]
        self.act("play", index=0)
        self.act("choose", index=0)
        self.assertEqual(self.player.hand, ["JAIL_504t"] * 4)
        self.assertEqual(self.player.deck, ["JAIL_504t"])
        energy = self.player.energy
        self.act("play", index=0)
        self.assertEqual(self.player.energy, energy + 1)
        self.assertEqual(self.player.jade_golems_summoned, 1)

    def test_shaladrassil_corrupts_only_after_paying_more_mana_while_it_is_held(self):
        source = card("EDR_846", "SPELL", "Vous obtenez les 5 cartes de Rêve. Elles sont corrompues si vous avez "
                      "joué une carte de coût supérieur avec cette carte en main !")
        source.cost = 3
        expensive = card("shaladrassil_expensive", "MINION", "", 4, 4)
        expensive.cost = 4
        for corrupted in (False, True):
            with self.subTest(corrupted=corrupted):
                self.solo_engine([source, expensive])
                self.player.hand = [source.id, expensive.id]
                self.player.energy = 10
                if corrupted:
                    self.act("play", index=1)
                self.act("play", index=0)
                prefix = "EDR_846t" if corrupted else "DREAM_0"
                self.assertEqual(len([key for key in self.player.hand if key.startswith(prefix)]), 5)

    def test_archaedas_creates_a_weapon_that_casts_the_discovered_spell(self):
        source = card("BE_055", "MINION", "Cri de guerre : découvre un sort. Le transforme en une arme 3/3 "
                      "de même coût, qui lance ce sort à chaque attaque.", 4, 4)
        spell = card("archaedas_draw", "SPELL", "Vous piochez une carte.")
        fuel = card("archaedas_fuel", "MINION", "", 1, 1)
        self.solo_engine([source, spell, fuel])
        self.engine.summon_pools[CLASS_SPELL_POOL] = (spell.id,)
        self.player.deck = [fuel.id]
        self.player.hand = [source.id]
        self.act("play", index=0)
        self.act("choose", index=0)
        weapon = self.engine.cards[self.player.hand[0]]
        self.assertEqual((weapon.effect, weapon.cost, weapon.attack, weapon.health), ("weapon", 1, 3, 3))
        self.act("play", index=0)
        self.act("hero_strike", target=HERO_TARGET)
        self.assertEqual(self.player.hand, [fuel.id])
        self.assertEqual((self.enemy.resolve, self.player.durability), (27, 2))

    def test_scion_gains_one_bonus_for_each_distinct_rune_on_the_selected_card(self):
        source = card("BE_298", "MINION", "Cri de guerre : découvre une carte avec une rune de sang, de givre ou "
                      "impie. Selon votre choix, gagne Vol de vie, Réincarnation ou Ruée.", 2, 2)
        spell = card("scion_rune_test", "SPELL", "Vous piochez une carte.")
        spell.rune_cost = {"blood": 1, "unholy": 1}
        self.solo_engine([source, spell])
        self.engine.summon_pools[("discover_rune_card", 0)] = (spell.id,)
        self.player.hand = [source.id]
        self.act("play", index=0)
        self.act("choose", index=0)
        self.assertEqual(self.player.hand, [spell.id])
        self.assertEqual(self.engine._keywords(self.player.board[0]), {"LIFESTEAL", "RUSH"})
        self.assertTrue(self.player.board[0].ready)

    def test_skeleton_key_refresh_costs_health_without_counting_as_discovery(self):
        key = card("JAIL_319", "SPELL", "Découvre un sort ou actualise vos choix. "
                   "(20 % de chances de subir 5 points de dégâts à chaque actualisation !)")
        spell = card("skeleton_key_option", "SPELL", "Vous piochez une carte.")
        self.solo_engine([key, spell])
        self.engine.summon_pools[CLASS_SPELL_POOL] = (spell.id,)
        self.player.hand = [key.id]
        self.player.forbidden_sequence_remaining = 2
        self.act("play", index=0)
        with patch.object(self.engine.rng, "randrange", return_value=0):
            self.act("choose", index=1)
        self.assertEqual(self.player.resolve, 25)
        self.assertEqual(self.player.forbidden_sequence_remaining, 2)
        self.act("choose", index=0)
        self.assertEqual(self.player.hand, [spell.id])
        self.assertEqual(self.player.forbidden_sequence_remaining, 1)

    def test_alakir_counts_the_attack_from_both_appendages(self):
        alakir = card("CATA_153", "MINION", "Colossal : +2, Ruée, Furie des vents\nCri de guerre : vous obtenez "
                      "2 serviteurs au coût égal à l’ATQ de ce serviteur. Passe leur coût à (1) cristaux.", 2, 8)
        fuel = card("alakir_fuel", "MINION", "", 4, 4)
        fuel.cost = 4
        self.solo_engine([alakir, fuel])
        self.engine.summon_pools[("random_minion", 0)] = (fuel.id,)
        self.player.hand = [alakir.id]
        self.act("play", index=0)
        self.assertEqual(self.engine._unit_attack(0, self.player.board[1]), 4)
        self.assertEqual(len(self.player.hand), 2)
        self.assertTrue(all(self.engine.cards[key].cost == 1 for key in self.player.hand))

    def test_augur_discards_only_the_marked_duplicate(self):
        augur = card("JAIL_303", "MINION", "Cri de guerre : vous regardez 3 cartes de la main de votre adversaire "
                     "et en choisissez secrètement une.\nRâle d’agonie : vous vous défaussez de la carte.", 1, 4)
        filler = card("augur_duplicate", "MINION", "", 1, 1)
        self.solo_engine([augur, filler])
        self.player.hand = [augur.id]
        self.enemy.hand = [filler.id, filler.id]
        self.act("play", index=0)
        self.act("choose", index=0)
        marked = self.player.board[0].augur_marked_cards[0]
        self.player.board[0].health = 0
        self.engine._resolve_deaths()
        self.assertEqual(self.enemy.hand, [filler.id])
        self.assertEqual(self.enemy.discarded, [marked])

    def test_qonzu_discovery_can_go_to_the_opponents_deck_instead_of_hand(self):
        qonzu = card("EDR_517", "MINION", "Cri de guerre : découvre un sort. Choisissez de le garder ou de le "
                     "placer sur le dessus du deck de votre adversaire.", 3, 4)
        spell = card("qonzu_spell_test", "SPELL", "Vous piochez une carte.")
        self.solo_engine([qonzu, spell])
        self.engine.summon_pools[CLASS_SPELL_POOL] = (spell.id,)
        self.player.hand = [qonzu.id]
        self.act("play", index=0)
        self.act("choose", index=0)
        self.act("choose", index=1)
        self.assertFalse(self.player.hand)
        self.assertEqual(self.enemy.deck[-1], spell.id)

    def test_shadowflame_suffusion_damages_then_offers_a_warrior_minion_with_a_dark_gift(self):
        source = card("FIR_939", "SPELL", "Inflige $2 points de dégâts. Découvre un serviteur de guerrier "
                      "avec un Sombre don.")
        warrior = card("suffusion_warrior", "MINION", "", 4, 4)
        warrior.card_class = "WARRIOR"
        self.solo_engine([source, warrior])
        self.engine.summon_pools[("warrior_dark_gift", 0)] = (warrior.id,)
        self.player.hand = [source.id]
        self.act("play", index=0, target=HERO_TARGET)
        self.assertEqual(self.enemy.resolve, 28)
        self.act("choose", index=0)
        chosen = self.engine.cards[self.player.hand[0]]
        self.assertEqual(chosen.art_id, warrior.id)
        self.assertTrue(chosen.dark_gift_label)

    def test_spell_conduit_places_discounted_discovery_on_top_of_the_deck(self):
        conduit = card("BE_150", "MINION", "Cri de guerre :& découvre un sort et le place en haut de votre deck. "
                       "Réduit son coût de (2) cristaux.", 2, 2)
        spell = card("conduit_spell", "SPELL", "Vous piochez une carte.")
        spell.cost = 4
        self.solo_engine([conduit, spell])
        self.engine.summon_pools[CLASS_SPELL_POOL] = (spell.id,)
        self.player.hand = [conduit.id]
        self.act("play", index=0)
        self.act("choose", index=0)
        self.assertFalse(self.player.hand)
        top = self.engine.cards[self.player.deck[-1]]
        self.assertEqual((top.art_id, top.cost), (spell.id, 2))

    def test_harsh_sentence_taxes_the_next_enemy_turn_and_draws_imps_for_the_caster(self):
        sentence = card("CAP_404", "SPELL", "Les serviteurs adverses coûtent (2) cristaux de plus au prochain tour. "
                        "Place deux diablotindics 3/3 dans le deck de l’adversaire.")
        fuel = card("sentence_fuel", "MINION", "", 4, 4)
        self.solo_engine([sentence, fuel])
        self.player.hand = [sentence.id]
        self.enemy.deck = [fuel.id]
        self.act("play", index=0)
        self.assertEqual(self.enemy.deck.count("CAP_400t2t"), 2)
        self.enemy.deck = [fuel.id, "CAP_400t2t", "CAP_400t2t"]
        self.act("end")
        self.assertEqual([unit.card_id for unit in self.player.board], ["CAP_400t2t"] * 2)
        self.assertFalse(self.enemy.board)
        self.assertEqual(self.enemy.hand[-1], fuel.id)
        self.assertEqual(self.engine.visible_to(1)["players"][1]["hand_costs"][-1], 3)
        self.act("end")
        self.assertEqual(self.engine.visible_to(1)["players"][1]["hand_costs"][-1], 1)

    def test_shadow_of_demise_keeps_transforming_until_played(self):
        shadow = card("CORE_RLK_567", "SPELL", "Chaque fois que vous lancez un sort, se transforme en copie de celui-ci.")
        first = card("shadow_first", "SPELL", "Inflige 1 point de dégâts.")
        second = card("shadow_second", "SPELL", "Inflige 2 points de dégâts.")
        self.solo_engine([shadow, first, second])
        self.player.hand = [shadow.id, first.id, second.id]
        with self.assertRaises(ValueError):
            self.act("play", index=0)
        self.act("play", index=1, target=HERO_TARGET)
        self.assertEqual(self.engine.cards[self.player.hand[0]].art_id, first.id)
        self.act("play", index=1, target=HERO_TARGET)
        self.assertEqual(self.engine.cards[self.player.hand[0]].art_id, second.id)
        self.act("play", index=0, target=HERO_TARGET)
        self.assertEqual(self.enemy.resolve, 25)

    def test_conjurers_calling_replaces_target_on_its_side_and_creates_one_copy(self):
        spell = card("DAL_177", "SPELL", "Sort double\nDétruit un serviteur et invoque 2 serviteurs de même "
                     "coût pour le remplacer.")
        target = card("conjurers_target", "MINION", "", 4, 4)
        replacement = card("conjurers_replacement", "MINION", "", 2, 2)
        target.cost = replacement.cost = 4
        self.solo_engine([spell, target, replacement])
        self.engine.summon_pools[("random_minion", 0)] = (replacement.id,)
        self.player.hand = [spell.id]
        self.engine._summon(self.enemy, target.id)
        self.act("play", index=0, target=0)
        self.assertEqual([unit.card_id for unit in self.enemy.board], [replacement.id, replacement.id])
        self.assertEqual(self.player.hand, ["DAL_177ts"])
        self.assertFalse(self.engine.cards["DAL_177ts"].twinspell_copy)

    def test_devolving_missiles_can_hit_the_same_board_slot_repeatedly(self):
        missiles = card("SCH_235", "SPELL", "Lance trois missiles sur des serviteurs adverses aléatoires "
                         "qui les transforment en serviteurs coûtant (1) cristaux de moins.")
        candidates = [card(f"devolve_{cost}", "MINION", "", cost, 2) for cost in range(1, 5)]
        for cost, candidate in enumerate(candidates, 1):
            candidate.cost = cost
        self.solo_engine([missiles, *candidates])
        self.engine.summon_pools[("random_minion", 0)] = tuple(candidate.id for candidate in candidates)
        self.player.hand = [missiles.id]
        self.engine._summon(self.enemy, candidates[-1].id)
        self.act("play", index=0)
        self.assertEqual([unit.card_id for unit in self.enemy.board], [candidates[0].id])

    def test_pocket_dimension_stops_after_offering_a_previous_option_again(self):
        pocket = card("GDB_133", "SPELL", "Découvre un sort. Recommence jusqu’à en voir un pour la deuxième fois.")
        fuel = [card(f"dimension_fuel_{index}", "SPELL", "Vous piochez une carte.") for index in range(3)]
        self.solo_engine([pocket, *fuel])
        self.engine.summon_pools[("discover_spell_mage", 0)] = tuple(key.id for key in fuel)
        self.player.hand = [pocket.id]
        self.act("play", index=0)
        self.act("choose", index=0)
        self.assertIsNotNone(self.engine.choice)
        self.act("choose", index=0)
        self.assertIsNone(self.engine.choice)
        self.assertEqual(len(self.player.hand), 2)

    def test_stargazing_recasts_only_the_arcane_spell_drawn_this_turn(self):
        stargazing = card("WW_425", "SPELL", "Vous piochez un sort des arcanes différent. "
                         "Si vous le jouez pendant ce tour, il se lance deux fois.")
        damage = card("stargazing_damage", "SPELL", "Inflige 1 point de dégâts.")
        stargazing.spell_school = damage.spell_school = "ARCANE"
        self.solo_engine([stargazing, damage])
        self.player.hand = [stargazing.id]
        self.player.deck = [damage.id, stargazing.id]
        self.act("play", index=0)
        self.assertEqual(self.player.deck, [stargazing.id])
        self.act("play", index=0, target=HERO_TARGET)
        self.assertEqual(self.enemy.resolve, 28)

    def test_spell_rewind_discovers_previously_cast_spells(self):
        rewind = card("ETC_532", "SPELL", "Découvre une copie d’un autre sort que vous avez lancé pendant la partie.")
        draw = card("rewind_source_draw", "SPELL", "Vous piochez une carte.")
        filler = card("rewind_source_filler", "MINION", "", 1, 1)
        self.solo_engine([rewind, draw, filler])
        self.player.deck = [filler.id]
        self.player.hand = [draw.id, rewind.id]
        self.act("play", index=0)
        self.act("play", index=0)
        self.assertEqual(self.engine.choice.offered_cards, (draw.id,))
        self.act("choose", index=0)
        self.assertEqual(self.player.hand, [filler.id, draw.id])

    def test_power_of_creation_summons_two_copies_without_adding_one_to_hand(self):
        power = card("DAL_578", "SPELL", "Découvre un serviteur à 6 cristaux de mana. En invoque deux copies.")
        minion = card("power_of_creation_minion", "MINION", "", 5, 6)
        minion.cost = 6
        self.solo_engine([power, minion])
        self.engine.summon_pools[("discover_minion", 6)] = (minion.id,)
        self.player.hand = [power.id]
        self.act("play", index=0)
        self.act("choose", index=0)
        self.assertEqual([unit.card_id for unit in self.player.board], [minion.id, minion.id])
        self.assertFalse(self.player.hand)

    def test_arcane_overflow_summons_only_the_excess_damage_as_stats(self):
        overflow = card("DED_517", "SPELL", "Inflige $8 points de dégâts à un serviteur adverse. "
                        "Invoque un vestige avec des caractéristiques équivalentes au surplus de dégâts.")
        victim = card("overflow_target", "MINION", "", 0, 5)
        self.solo_engine([overflow, victim])
        self.player.hand = [overflow.id]
        self.engine._summon(self.enemy, victim.id)
        self.act("play", index=0, target=0)
        self.assertFalse(self.enemy.board)
        remnant, = self.player.board
        self.assertEqual((remnant.attack, remnant.health), (3, 3))

    def test_honorable_kill_discounts_spells_on_exact_damage_only(self):
        spell = card("AV_212", "SPELL", "Inflige $2 points de dégâts. Victoire honorable : "
                     "réduit de (1) cristal le coût des sorts de votre main.")
        exact = card("honorable_target", "MINION", "", 0, 2)
        smaller = card("honorable_small_target", "MINION", "", 0, 1)
        fuel = card("honorable_fuel", "SPELL", "Vous piochez une carte.")
        fuel.cost = 4
        self.solo_engine([spell, exact, smaller, fuel])
        self.player.hand = [spell.id, spell.id, fuel.id]
        self.engine._summon(self.enemy, smaller.id)
        self.engine._summon(self.enemy, exact.id)
        self.act("play", index=0, target=0)
        self.assertEqual(self.engine.cards[self.player.hand[-1]].cost, 4)
        self.act("play", index=0, target=0)
        self.assertEqual(self.engine.cards[self.player.hand[-1]].cost, 3)

    def test_polymorph_secret_then_mirror_entity_copies_the_sheep(self):
        potion = card("CFM_620", "SPELL", "Secret : une fois que votre adversaire a joué un serviteur, "
                      "le transforme en mouton 1/1.")
        mirror = card("EX1_294", "SPELL", "Secret : une fois que votre adversaire a joué un serviteur, "
                      "en invoque une copie.")
        target = card("secret_minion", "MINION", "Cri de guerre : vous piochez une carte.", 4, 5)
        fuel = card("secret_drawn", "MINION", "", 0, 1)
        self.solo_engine([potion, mirror, target, fuel])
        self.enemy.secrets = [potion.id, mirror.id]
        self.player.hand = [target.id]
        self.player.deck = [fuel.id]
        self.act("play", index=0)
        self.assertEqual(self.player.hand, [fuel.id])
        self.assertFalse(self.enemy.secrets)
        self.assertEqual([unit.card_id for unit in self.player.board], ["CS2_tk1"])
        self.assertEqual([unit.card_id for unit in self.enemy.board], ["CS2_tk1"])

    def test_volume_up_draws_only_spells_and_final_discovers_a_copy(self):
        volume = card("ETC_205", "SPELL", "Vous piochez 3 sorts.\nFinal : découvre une copie d’un de ces sorts.")
        fuel = [card(f"volume_fuel_{index}", "SPELL", "Vous piochez une carte.") for index in range(3)]
        minion = card("volume_minion", "MINION", "", 4, 4)
        self.solo_engine([volume, *fuel, minion])
        self.player.hand = [volume.id]
        self.player.deck = [minion.id, *(item.id for item in fuel)]
        self.player.energy = 1
        self.act("play", index=0)
        self.assertEqual(self.player.deck, [minion.id])
        self.assertCountEqual(self.engine.choice.offered_cards, [item.id for item in fuel])
        option = self.engine.choice.offered_cards[0]
        self.act("choose", index=0)
        self.assertEqual(self.player.hand.count(option), 2)

    def test_polymorph_replaces_minion_without_triggering_its_deathrattle(self):
        sheep = card("CS2_022", "SPELL", "Transforme un serviteur en mouton 1/1.")
        victim = card("sheep_victim", "MINION", "Râle d’agonie : vous piochez une carte.", 4, 5)
        filler = card("sheep_filler", "MINION", "", 1, 1)
        self.solo_engine([sheep, victim, filler])
        self.enemy.deck = [filler.id]
        self.enemy.hand.clear()
        self.engine._summon(self.enemy, victim.id)
        self.player.hand = [sheep.id]
        self.act("play", index=0, target=0)
        token, = self.enemy.board
        self.assertEqual((token.card_id, token.attack, token.health), ("CS2_tk1", 1, 1))
        self.assertFalse(self.enemy.hand)
        self.assertEqual(self.enemy.deck, [filler.id])

    def test_treasure_demon_discards_the_paired_copy_only(self):
        demon = card("BE_EVENT_103", "MINION", "Cri de guerre : vous piochez deux cartes. Une fois que vous en avez "
                     "joué une, vous vous défaussez de l’autre.", 3, 3)
        filler = card("treasure_duplicate", "MINION", "", 1, 2)
        self.solo_engine([demon, filler])
        self.player.hand = [filler.id, demon.id]
        self.player.deck = [filler.id, filler.id]
        self.act("play", index=1)
        first, second = self.player.hand[1:]
        self.assertNotEqual(first, second)
        self.act("play", index=1)
        self.assertEqual(self.player.hand, [filler.id])
        self.assertEqual(self.player.discarded, [second])

    def test_alter_time_offers_two_independent_discounted_discoveries(self):
        alter = card("TIME_857", "SPELL", "Découvre deux sorts des arcanes du passé. "
                     "Ils coûtent (2) cristaux de moins.")
        fuel = card("past_arcane_fuel", "SPELL", "Vous piochez une carte.")
        fuel.cost = 4
        self.solo_engine([alter, fuel])
        self.engine.summon_pools[("past_arcane_spell", 0)] = (fuel.id,)
        self.player.hand = [alter.id]
        self.act("play", index=0)
        self.act("choose", index=0)
        self.assertIsNotNone(self.engine.choice)
        self.act("choose", index=0)
        self.assertIsNone(self.engine.choice)
        self.assertEqual([self.engine.cards[key].cost for key in self.player.hand], [2, 2])

    def test_ursoc_resurrects_enemies_and_allies_killed_by_its_attacks(self):
        ursoc = card("EDR_819", "MINION", "Cri de guerre : attaque TOUS les autres serviteurs.\n"
                     "Râle d’agonie : ressuscite tous les serviteurs tués par celui-ci.", 6, 14)
        ally = card("ursoc_ally", "MINION", "", 0, 3)
        rival = card("ursoc_rival", "MINION", "", 1, 4)
        self.solo_engine([ursoc, ally, rival])
        self.engine._summon(self.player, ally.id)
        self.engine._summon(self.enemy, rival.id)
        self.player.hand = [ursoc.id]
        self.act("play", index=0)
        self.assertFalse(self.enemy.board)
        self.assertEqual([unit.card_id for unit in self.player.board], [ursoc.id])
        self.player.board[0].health = 0
        self.engine._resolve_deaths()
        self.assertCountEqual([unit.card_id for unit in self.player.board], [ally.id, rival.id])

    def test_shokk_generation_obeys_deck_building_and_imbue_exclusions(self):
        king = card("JAIL_831", "MINION", attack=6, health=5)
        malorne = card("EDR_888", "MINION", "Son coût passe à (1) cristaux si vous avez empreint "
                       "votre pouvoir héroïque 4 fois.", 8, 6)
        self.assertFalse(_can_generate_from_catalog(king, imbue_in_deck=True))
        self.assertFalse(_can_generate_from_catalog(malorne))
        self.assertTrue(_can_generate_from_catalog(malorne, imbue_in_deck=True))

    def test_random_card_pools_exclude_non_collectible_hero_portraits(self):
        portrait = card("HERO_01", "HERO", health=30)
        portrait.cost = 0
        playable_hero = card("hero_spell", "HERO", "Cri de guerre : inflige 2 points de dégâts.", health=5)
        playable_hero.cost = 7
        self.assertFalse(_can_generate_from_catalog(portrait))
        self.assertTrue(_can_generate_from_catalog(playable_hero))

    def test_health_theft_reoffers_targets_after_each_death(self):
        thief = card("CATA_699", "MINION", "Provocation\nCri de guerre : choisissez un serviteur adverse "
                     "à qui voler 3 PV, trois fois.", 8, 8)
        small = card("health_theft_small", "MINION", "", 0, 2)
        large = card("health_theft_large", "MINION", "", 0, 8)
        self.solo_engine([thief, small, large])
        self.engine._summon(self.enemy, small.id)
        survivor = self.engine._summon(self.enemy, large.id)
        self.player.hand = [thief.id]
        self.act("play", index=0)
        self.assertEqual(self.engine.choice.earth_roar_slots, (0, 1))
        for _ in range(3):
            self.act("choose", index=0)
        self.assertEqual(self.enemy.board, [survivor])
        self.assertEqual((survivor.health, survivor.max_health), (2, 2))
        self.assertEqual(self.player.board[0].health, 16)
        self.assertIsNone(self.engine.choice)

    def test_edge_aura_grants_rush_without_hero_access_and_blocks_retaliation_on_right(self):
        aura = card("BE_230", "MINION", "Votre serviteur le plus à gauche a Ruée. "
                    "Votre serviteur le plus à droite est Insensible en attaquant.", 4, 4)
        fighter = card("edge_fighter", "MINION", "", 2, 6)
        self.solo_engine([aura, fighter])
        left = self.engine._summon(self.player, fighter.id)
        self.engine._summon(self.player, aura.id)
        right = self.engine._summon(self.player, fighter.id)
        self.engine._summon(self.enemy, fighter.id)
        with self.assertRaises(ValueError):
            self.act("strike", index=0, target=HERO_TARGET)
        self.act("strike", index=0, target=0)
        self.assertEqual(left.health, 4)
        right.ready = True
        right.summoned = False
        self.act("strike", index=2, target=0)
        self.assertEqual(right.health, 6)

    def test_ash_worm_wakes_when_a_location_fills_the_last_slot(self):
        worm = card("MEND_040", "MINION", "En sommeil. Se réveille quand votre plateau est plein.", 6, 6)
        filler = card("worm_filler", "MINION", "", 1, 1)
        self.solo_engine([worm, filler])
        sleeping = self.engine._summon(self.player, worm.id)
        for _ in range(self.engine.board_limit - 2):
            self.engine._summon(self.player, filler.id)
        location = self.engine._variant(filler.id, effect="location")
        self.assertEqual(sleeping.dormant_remaining, -1)
        self.player.hand = [location]
        self.act("play", index=0)
        self.assertEqual(sleeping.dormant_remaining, 0)
        self.assertFalse(sleeping.ready)

    def test_ancient_pterrordax_camouflage_expires_on_its_controllers_turn(self):
        pterrordax = card("TLC_246", "MINION", "Cri de guerre : vous choisissez de gagner Camouflage jusqu’à "
                         "votre prochain tour, Insaisissable ou Furie des vents.", 4, 4)
        self.solo_engine([pterrordax])
        self.player.hand = [pterrordax.id]
        self.act("play", index=0)
        self.assertEqual(len(self.engine.choice.offered_cards), 3)
        self.act("choose", index=0)
        unit = self.player.board[0]
        self.act("end")
        self.assertTrue(unit.stealth)
        self.act("end")
        self.assertFalse(unit.stealth)

    def test_ulfars_granted_deathrattle_can_be_triggered_by_sewer_swimmer(self):
        ulfar = card("CORE_CATA_006", "MINION", "Cri de guerre : confère à vos autres serviteurs "
                     "« Râle d’agonie : invoque un serviteur avec le coût de ce serviteur-ci. »", 4, 3)
        swimmer = card("JAIL_395", "MINION", "Préparation\nCri de guerre : déclenche le Râle d’agonie "
                       "d’un serviteur allié.", 4, 3)
        original = card("ulfars_ally", "MINION", "", 2, 2)
        match = card("ulfars_match", "MINION", "", 3, 3)
        original.cost = match.cost = 2
        self.solo_engine([ulfar, swimmer, original, match])
        self.engine.summon_pools[("random_minion", 0)] = (match.id,)
        ally = self.engine._summon(self.player, original.id)
        self.player.hand = [ulfar.id, swimmer.id]
        self.act("play", index=0)
        with self.assertRaises(ValueError):
            self.act("play", index=0, target="own:1")
        self.act("play", index=0, target="own:0")
        self.assertIn(ally, self.player.board)
        self.assertEqual(self.player.board[-1].card_id, match.id)
        self.assertEqual(sum(unit.card_id == match.id for unit in self.player.board), 1)

    def test_damage_triggers_ignore_shields_and_destroy_only_after_damage(self):
        watcher = card("WON_024", "MINION", "Chaque fois qu’un serviteur adverse subit des dégâts, le détruit.", 4, 2)
        victim = card("damage_trigger_victim", "MINION", "Bouclier divin", 1, 5)
        victim.mechanics = ("DIVINE_SHIELD",)
        self.solo_engine([watcher, victim])
        self.engine._summon(self.player, watcher.id)
        unit = self.engine._summon(self.enemy, victim.id)
        self.engine._damage_unit(unit, 1)
        self.engine._resolve_deaths()
        self.assertIn(unit, self.enemy.board)
        self.engine._damage_unit(unit, 1)
        self.engine._resolve_deaths()
        self.assertFalse(self.enemy.board)

    def test_omen_deathrattle_counts_forced_attacks(self):
        omen = card("EDR_421", "MINION", "Ruée, Furie des vents\nRâle d’agonie : inflige 1 point de dégâts "
                    "à l’ensemble des adversaires. (S’améliore une fois que ce serviteur a attaqué !)", 6, 12)
        rival = card("omen_rival", "MINION", "", 0, 10)
        self.solo_engine([omen, rival])
        unit = self.engine._summon(self.player, omen.id)
        target = self.engine._summon(self.enemy, rival.id)
        self.engine._strike(0, 0, 0, forced=True)
        unit.health = 0
        self.engine._resolve_deaths()
        self.assertEqual(self.enemy.resolve, 28)
        self.assertEqual(target.health, 2)

    def test_discounted_dreamsaber_attacks_two_distinct_minions(self):
        saber = card("EDR_014", "MINION", "Cri de guerre : si ce serviteur coûte (3) cristaux ou moins, "
                     "& attaque deux serviteurs adverses aléatoires.", 4, 7)
        saber.cost = 5
        rival = card("saber_rival", "MINION", "", 1, 8)
        self.solo_engine([saber, rival])
        first = self.engine._summon(self.enemy, rival.id)
        second = self.engine._summon(self.enemy, rival.id)
        self.player.hand = [saber.id, self.engine._variant(saber.id, cost=3)]
        self.player.energy = 10
        self.act("play", index=0)
        self.assertEqual((first.health, second.health), (8, 8))
        self.act("play", index=0)
        self.assertEqual((first.health, second.health), (4, 4))
        self.assertEqual(self.player.board[-1].health, 5)
        self.assertFalse(self.player.board[-1].ready)

    def test_mechathun_forced_attack_does_not_spend_its_next_normal_attack(self):
        tiger = card("BE_999", "MINION", "Au début du tour de CHAQUE adversaire, "
                     "& attaque un personnage adverse aléatoire.", 6, 6)
        self.solo_engine([tiger])
        unit = self.engine._summon(self.player, tiger.id)
        self.act("end")
        self.assertEqual(self.enemy.resolve, 24)
        self.assertEqual(unit.attacks, 0)
        self.act("end")
        self.act("strike", index=0, target=HERO_TARGET)
        self.assertEqual(self.enemy.resolve, 18)

    def test_halazzi_keeps_existing_cards_and_fills_only_free_hand_slots(self):
        halazzi = card("CORE_TRL_900", "MINION", "Ruée\nCri de guerre :& remplit votre main de lynx 1/1 avec Ruée.", 4, 2)
        filler = card("lynx_filler", "MINION", "", 4, 4)
        self.solo_engine([halazzi, filler], hero="HUNTER")
        self.player.hand = [halazzi.id, filler.id]
        self.act("play", index=0)
        self.assertEqual(self.player.hand[0], filler.id)
        self.assertEqual(len(self.player.hand), self.engine.hand_limit)
        lynx = self.engine.cards[self.player.hand[1]]
        self.assertEqual((lynx.cost, lynx.attack, lynx.health, lynx.minion_types, lynx.keywords),
                         (1, 1, 1, {"BEAST"}, {"RUSH"}))

    def test_tunnel_terror_generates_two_independent_temporary_minions(self):
        terror = card("TLC_469", "MINION", "Râle d’agonie :& vous obtenez deux serviteurs temporaires aléatoires "
                      "coûtant 2 cristaux.", 4, 3)
        generated = card("temporary_fuel", "MINION", "", 1, 2)
        generated.cost = 2
        self.solo_engine([terror, generated])
        self.engine.summon_pools[2] = (generated.id,)
        self.player.hand = [generated.id]
        self.engine._summon(self.player, terror.id).health = 0
        self.engine._resolve_deaths()
        self.assertEqual(len(set(self.player.hand)), 3)
        self.assertTrue(all(self.engine.cards[key].temporary for key in self.player.hand[1:]))
        self.act("end")
        self.assertEqual(self.player.hand, [generated.id])

    def test_food_chain_tracks_distinct_beast_attacks_and_shokk_discovers_at_fixed_cost(self):
        quest = card("TLC_830", "SPELL", "Quête : jouer une Bête avec 1, 3, 5 et 7 ATQ. Récompense : Shokk.")
        beasts = [card(f"food_beast_{attack}", "MINION", "", attack, 2) for attack in (1, 3, 5, 7, 8, 6, 4)]
        for beast in beasts:
            beast.minion_types = ["BEAST"]
        self.solo_engine([quest, *beasts], hero="HUNTER")
        for beast in beasts[4:]:
            self.engine.summon_pools[("shokk_beast", beast.attack)] = (beast.id,)
        self.player.hand = [quest.id, beasts[0].id, *(beast.id for beast in beasts[:4])]
        self.player.energy = 10
        self.act("play", index=0)
        self.act("play", index=0)
        self.act("play", index=0)
        self.assertEqual(self.player.food_chain_remaining, {3, 5, 7})
        for _ in range(3):
            self.act("play", index=0)
        self.assertEqual(self.player.hand, ["TLC_830t"])
        self.player.energy = 5
        self.act("play", index=0)
        for attack in (8, 6, 4):
            option, = self.engine.choice.offered_cards
            self.assertEqual(self.engine.cards[option].attack, attack)
            self.assertEqual(self.engine.cards[option].cost, 2)
            self.act("choose", index=0)
        self.assertIsNone(self.engine.choice)

    def test_forbidden_sequence_rewards_discoveries_and_origin_stone_plays_other_options(self):
        quest = card("TLC_460", "SPELL", "Quête : découvrir 8 cartes. Récompense : Pierre des Origines.")
        discover = card("stone_discover", "SPELL", "Découvre une carte de votre deck.")
        minions = [card(f"stone_minion_{index}", "MINION", "", index + 1, 2) for index in range(3)]
        self.solo_engine([quest, discover, *minions])
        self.player.hand = [quest.id]
        self.act("play", index=0)
        self.assertEqual(self.player.forbidden_sequence_remaining, 8)
        for remaining in reversed(range(8)):
            self.player.hand = [discover.id]
            self.player.energy = 10
            self.player.deck = [minions[0].id]
            self.act("play", index=0)
            self.act("choose", index=0)
            self.assertEqual(self.player.forbidden_sequence_remaining, remaining)
        self.assertEqual(self.player.hand, [minions[0].id, "TLC_460t"])
        self.act("play", index=1)
        self.player.hand = [discover.id]
        self.player.deck = [entry.id for entry in minions]
        self.act("play", index=0)
        slots = self.engine.choice.deck_slots
        expected = [self.player.deck[slot] for slot in slots]
        self.act("choose", index=0)
        self.assertEqual(self.player.hand, expected[:1])
        self.assertEqual([unit.card_id for unit in self.player.board], expected[1:])
        self.assertEqual(self.player.durability, 7)

    def test_cultist_map_second_choice_tracks_remaining_deck_card_after_draw(self):
        source = card("TLC_515", "SPELL", "Découvre une carte de votre deck. Si vous la jouez pendant ce tour, "
                      "vous choisissez également une des autres cartes.")
        fuel = [card(f"cultist_fuel_{index}", "MINION", "", 2, 2) for index in range(3)]
        self.solo_engine([source, *fuel])
        self.player.deck = [entry.id for entry in fuel]
        self.player.hand = [source.id]
        self.act("play", index=0)
        first_slot = self.engine.choice.deck_slots[0]
        self.act("choose", index=0)
        self.assertEqual(self.engine.cards[self.player.hand[0]].art_id, fuel[first_slot].id)
        self.engine._draw(self.player)
        remaining = self.player.deck[0]
        self.act("play", index=0)
        self.assertEqual(self.engine.choice.deck_slots, (0,))
        self.act("choose", index=0)
        self.assertEqual(self.player.hand[-1], remaining)
        self.assertFalse(self.player.deck)

    def test_scrappy_scavenger_discovers_at_the_mana_left_after_payment(self):
        source = card("TLC_461", "MINION", "Cri de guerre :& découvre une carte avec un coût équivalent "
                      "à vos cristaux de mana restants.", 1, 2)
        cheap = card("scavenger_cheap", "MINION", "", 1, 1)
        matching = card("scavenger_matching", "SPELL", "Vous piochez une carte.")
        matching.cost = 2
        self.solo_engine([source, cheap, matching])
        self.engine.summon_pools[("discover_any_card", 0)] = (cheap.id, matching.id)
        self.player.hand = [source.id]
        self.player.energy = 3
        self.act("play", index=0)
        self.assertEqual(self.engine.choice.offered_cards, (matching.id,))

    def test_emissary_transforms_only_the_selected_hand_slot(self):
        emissary = card("CATA_200", "MINION", "Cri de guerre : choisissez une carte dans votre main "
                        "pour la transformer en carte La pièce.", 2, 2)
        filler = card("emissary_filler", "MINION", "", 4, 4)
        self.solo_engine([emissary, filler])
        self.player.hand = [filler.id, emissary.id, filler.id]
        self.act("play", index=1)
        self.assertEqual(self.engine.choice.offered_cards, (filler.id, filler.id))
        self.act("choose", index=1)
        self.assertEqual(self.player.hand, [filler.id, COIN])

    def test_triumph_shuffles_five_independent_minions_with_double_stats(self):
        triumph = card("CATA_136", "SPELL", "Place 5 serviteurs aléatoires coûtant (8) cristaux ou plus "
                       "dans votre deck. Double leurs caractéristiques.")
        large = card("triumph_large", "MINION", "", 7, 9)
        large.cost = 8
        self.solo_engine([triumph, large])
        self.engine.summon_pools[("min_cost", 8)] = (large.id,)
        self.player.hand = [triumph.id]
        self.player.deck = [large.id]
        self.act("play", index=0)
        copies = [key for key in self.player.deck if key != large.id]
        self.assertEqual(len(set(copies)), 5)
        self.assertEqual(self.player.deck.count(large.id), 1)
        self.assertEqual({(self.engine.cards[key].attack, self.engine.cards[key].health) for key in copies}, {(14, 18)})

    def test_violet_punisher_steals_active_bonus_effects(self):
        punisher = card("JAIL_101", "MINION", "Cri de guerre : choisissez un serviteur adverse. Lui vole ses "
                        "effets bonus et gagne +1/+1 pour chaque effet volé.", 4, 3)
        victim = card("bonus_victim", "MINION", "Provocation\nBouclier divin\nFurie des vents\nRuée", 2, 4)
        victim.mechanics = ("TAUNT", "DIVINE_SHIELD", "WINDFURY", "RUSH")
        self.solo_engine([punisher, victim])
        target = self.engine._summon(self.enemy, victim.id)
        self.engine._damage_unit(target, 1)
        self.player.hand = [punisher.id]
        self.act("play", index=0, target=0)
        thief = self.player.board[0]
        self.assertEqual((thief.attack, thief.health), (7, 6))
        self.assertEqual(self.engine._keywords(thief), {"TAUNT", "WINDFURY", "RUSH"})
        self.assertFalse(thief.shield)
        self.assertTrue(thief.ready)
        self.assertEqual(self.engine._keywords(target), {"DIVINE_SHIELD"})
        self.assertFalse(target.shield)
        self.assertTrue(self.engine.visible_to(0)["players"][1]["board"][0]["stolen_taunt"])
        self.assertFalse(target.ready)

    def test_classic_cthun_cards_require_a_related_card_in_the_opening_deck(self):
        for key in ("WON_124", "WON_304", "WON_135", "OG_280"):
            candidate = card(key, "MINION", attack=2, health=2)
            self.assertFalse(_can_generate_from_catalog(candidate))
            self.assertTrue(_can_generate_from_catalog(candidate, classic_cthun_in_deck=True))
        modern_cthun = card("BE_013", "MINION", attack=2, health=2)
        self.assertFalse(_can_generate_from_catalog(modern_cthun, classic_cthun_in_deck=True))

    def test_nature_damage_replacement_only_applies_to_the_controllers_spells(self):
        guard = card("TIME_214", "MINION", "Provocation\nChaque fois où vous auriez dû infliger des dégâts à ce "
                     "serviteur avec un sort de nature, il gagne +2/+1 à la place.", 2, 5)
        nature = card("nature_hit", "SPELL", "Inflige 1 point de dégâts.")
        nature.spell_school = "NATURE"
        arcane = card("arcane_hit", "SPELL", "Inflige 1 point de dégâts.")
        arcane.spell_school = "ARCANE"
        self.solo_engine([guard, nature, arcane])
        ally = self.engine._summon(self.player, guard.id)
        rival = self.engine._summon(self.enemy, guard.id)
        self.player.hand = [nature.id, nature.id, arcane.id]
        self.act("play", index=0, target="own:0")
        self.assertEqual((ally.attack, ally.health), (4, 6))
        self.act("play", index=0, target=0)
        self.assertEqual((rival.attack, rival.health), (2, 4))
        self.act("play", index=0, target="own:0")
        self.assertEqual((ally.attack, ally.health), (4, 5))

    def test_deathrot_maw_summons_one_of_three_fel_beasts(self):
        maw = card("TLC_479", "MINION", "Provocation\nRâle d’agonie : invoque une Bête de fiel aléatoire.", 2, 8)
        self.solo_engine([maw])
        self.engine._summon(self.player, maw.id).health = 0
        self.engine._resolve_deaths()
        self.assertEqual(len(self.player.board), 1)
        summoned = self.engine.cards[self.player.board[0].card_id]
        self.assertEqual(summoned.minion_types, {"BEAST", "DEMON"})
        self.assertIn(summoned.keywords, ({"RUSH", "LIFESTEAL"}, {"CHARGE", "ELUSIVE"}, {"TAUNT", "REBORN"}))

    def test_overload_discount_and_ankylodon_deathrattle_attacks(self):
        buffalo = card("END_030", "MINION", "Insaisissable\nProvocation\nCoûte (1) cristaux de moins pour chaque "
                       "cristal de mana en Surcharge pendant cette partie.", 4, 6)
        buffalo.cost = 6
        overload = card("buffalo_overload", "SPELL", "Vous piochez une carte. Surcharge : (2).")
        ankylodon = card("DINO_422", "MINION", "Provocation\nRâle d’agonie : invoque 2 Bêtes aléatoires coûtant "
                         "3 cristaux. Elles attaquent des adversaires aléatoires.", 4, 4)
        beast = card("anky_beast", "MINION", "", 2, 2)
        self.solo_engine([buffalo, overload, ankylodon, beast])
        self.engine.summon_pools[("beast_cost", 3)] = (beast.id,)
        self.player.deck = [beast.id]
        self.player.hand = [overload.id, buffalo.id]
        self.act("play", index=0)
        self.assertEqual(self.engine.visible_to(0)["players"][0]["hand_costs"][0], 4)
        self.engine._summon(self.player, ankylodon.id).health = 0
        self.engine._resolve_deaths()
        self.assertEqual([unit.card_id for unit in self.player.board], [beast.id, beast.id])
        self.assertEqual(self.enemy.resolve, 26)

    def test_krona_changes_only_bottom_cards_and_amber_heals_for_current_health(self):
        krona = card("TIME_705", "MINION", "Provocation\nCri de guerre : fait passer le coût des 5 cartes au fond de "
                     "votre deck à (1) cristaux.", 4, 5)
        amber = card("TIME_431", "MINION", "Provocation\nCri de guerre : rend à un personnage un montant de PV "
                     "égal aux PV de ce serviteur.", 1, 4)
        fuel = card("krona_fuel", "MINION", "", 4, 4)
        fuel.cost = 4
        self.solo_engine([krona, amber, fuel])
        self.player.deck = [fuel.id] * 6
        self.player.hand = [krona.id, amber.id]
        self.player.resolve = 20
        self.act("play", index=0)
        self.assertEqual([self.engine.cards[key].cost for key in self.player.deck], [1] * 5 + [4])
        self.act("play", index=0, target=OWN_HERO_TARGET)
        self.assertEqual(self.player.resolve, 24)

    def test_taunts_track_hero_power_and_silence_removes_extra_damage_taken(self):
        growing = card("EDR_470", "MINION", "Provocation\nUne fois que vous avez utilisé votre pouvoir héroïque, gagne +2 PV.", 1, 3)
        cheap = card("EDR_477", "MINION", "Provocation\nCoûte (1) cristaux de moins pour chaque fois que vous avez "
                    "utilisé votre pouvoir héroïque pendant cette partie.", 4, 5)
        cheap.cost = 6
        vulnerable = card("CATA_208", "MINION", "Provocation\nCe serviteur subit un point de dégâts supplémentaire "
                          "de toutes les sources.", 1, 5)
        self.solo_engine([growing, cheap, vulnerable])
        ally = self.engine._summon(self.player, growing.id)
        enemy = self.engine._summon(self.enemy, vulnerable.id)
        self.player.hand = [cheap.id]
        self.act("power", target=0)
        self.assertEqual((ally.health, enemy.health), (5, 3))
        self.assertEqual(self.engine.visible_to(0)["players"][0]["hand_costs"], [5])
        self.engine._silence(enemy)
        self.assertEqual(self.engine._damage_unit(enemy, 1), 1)

    def test_taunt_discovery_uses_class_and_chef_uses_mana_crystals_not_available_mana(self):
        defender = card("Core_UNG_072", "MINION", "Provocation\nCri de guerre : découvre un serviteur avec Provocation.", 1, 4)
        chef = card("JAIL_507", "MINION", "Cri de guerre : invoque un serviteur avec Provocation coûtant 2 cristaux. "
                    "Si vous avez 10 cristaux de mana ou plus, en invoque un qui coûte 6 cristaux à la place.", 2, 2)
        small = card("chef_small", "MINION", "Provocation", 1, 3)
        large = card("chef_large", "MINION", "Provocation", 5, 6)
        large.card_class = "DRUID"
        small.mechanics = large.mechanics = ("TAUNT",)
        self.solo_engine([defender, chef, small, large])
        self.engine.summon_pools[("discover_taunt", 0)] = (small.id, large.id)
        self.engine.summon_pools[("taunt_exact", 2)] = (small.id,)
        self.engine.summon_pools[("taunt_exact", 6)] = (large.id,)
        self.player.hand = [defender.id, chef.id, chef.id]
        self.player.max_mana = 9
        self.act("play", index=0)
        self.assertEqual(self.engine.choice.offered_cards, (small.id,))
        self.act("choose", index=0)
        self.act("play", index=0)
        self.assertEqual(self.player.board[-1].card_id, small.id)
        self.player.max_mana = 10
        self.player.energy = 1
        self.act("play", index=0)
        self.assertEqual(self.player.board[-1].card_id, large.id)

    def test_external_minion_generation_excludes_fabled_cards_with_or_without_keyword_tag(self):
        source = card("END_005", "SPELL", "Invoque un serviteur aléatoire coûtant 4 cristaux. "
                      "Dépensez 4 cadavres pour en invoquer un autre. Marginal : et un autre.")
        playable = card("fabled_pool_minion", "MINION", "", 4, 4)
        described = card("fabled_described", "MINION", "Icône\nCri de guerre : effet indisponible.", 4, 4)
        tagged = card("fabled_tagged", "MINION", "", 4, 4)
        tagged.mechanics = ("FABLED",)
        for minion in (playable, described, tagged):
            minion.cost = 4
        deck = Deck(0, "Test", "MAGE", [source.id])
        catalog = {entry.id: entry for entry in (source, playable, described, tagged)}
        cards, issues, pools = inspect_deck(deck, catalog)
        self.assertNotIn(source.id, issues)
        self.assertEqual(pools[4], (playable.id,))

    def test_merithra_counts_only_mana_spent_while_held(self):
        merithra = card("CATA_140", "MINION", "Cri de guerre : remplit votre main de Dragons aléatoires. "
                        "Si vous avez dépensé 2 cristaux avec cette carte en main, ils en coûtent (1).", 4, 12)
        dragon = card("merithra_dragon", "MINION", "", 4, 4)
        dragon.cost = 4
        self.solo_engine([merithra, dragon])
        self.engine.summon_pools[("dragon", 0)] = (dragon.id,)
        self.player.hand = [merithra.id]
        self.act("power", target=HERO_TARGET)
        self.assertEqual(self.engine.cards[self.player.hand[0]].battlecry.amount, 0)
        self.act("play", index=0)
        self.assertEqual(len(self.player.hand), self.engine.hand_limit)
        self.assertTrue(all(self.engine.cards[key].cost == 1 for key in self.player.hand))

    def test_finley_restores_original_hand_and_holmes_rewards_named_play(self):
        finley = card("TIME_706", "MINION", "Cri de guerre : remplace votre main avec votre main de départ. "
                      "Vous récupérez votre main initiale à la fin de votre tour.", 3, 3)
        holmes = card("JAIL_851", "MINION", "Cri de guerre : examine une carte de la main de l’adversaire. "
                      "Si l’adversaire joue une carte avec ce nom au prochain tour, vous obtenez 3 cartes La pièce.", 4, 4)
        filler = card("holmes_filler", "MINION", "", 1, 1)
        self.solo_engine([finley, holmes, filler])
        self.player.opening_hand = (holmes.id, filler.id)
        self.player.hand = [finley.id, filler.id]
        self.enemy.hand = [filler.id]
        self.act("play", index=0)
        self.assertTrue(all(self.engine.cards[key].finley_borrowed_hand for key in self.player.hand))
        self.act("play", index=0)
        self.assertFalse(self.engine.visible_to(1)["choices"])
        self.act("choose", index=0)
        self.act("end")
        self.assertEqual(self.player.hand, [filler.id])
        self.act("play", index=0)
        self.assertEqual(self.player.hand, [filler.id, COIN, COIN, COIN])

    def test_murloc_health_payment_and_glider_shield_apply_to_next_eligible_play(self):
        source = card("CATA_180", "MINION", "Cri de guerre : votre prochain Murloc coûtant (3) cristaux ou moins "
                      "coûte des PV à la place.", 2, 2)
        glider = card("TLC_428", "MINION", "Cri de guerre : votre prochain Murloc coûte (1) cristaux de moins. "
                      "Parenté : et il gagne Bouclier divin.", 2, 4)
        cheap = card("health_murloc", "MINION", "", 2, 2)
        cheap.cost = 3
        glider.cost = 4
        source.minion_types = glider.minion_types = cheap.minion_types = ("MURLOC",)
        self.solo_engine([source, glider, cheap])
        self.player.previous_minion_types = {"MURLOC"}
        self.player.hand = [source.id, glider.id, cheap.id, cheap.id]
        self.act("play", index=0)
        self.act("play", index=0)
        state = self.engine.visible_to(0)["players"][0]
        self.assertEqual(state["hand_costs"], [2, 2])
        self.assertEqual(state["hand_resources"], ["health", "health"])
        health, energy = self.player.resolve, self.player.energy
        self.act("play", index=0)
        self.assertEqual((self.player.resolve, self.player.energy), (health - 2, energy))
        self.assertTrue(self.player.board[-1].shield)
        self.assertEqual(self.engine.visible_to(0)["players"][0]["hand_resources"], ["mana"])

    def test_goldgill_casts_an_eligible_deck_spell_on_itself(self):
        goldgill = card("TLC_438", "MINION", "Cri de guerre : lance un sort aléatoire de votre deck coûtant "
                        "(2) cristaux ou moins. (Il cible ce serviteur si possible).", 2, 4)
        spell = card("goldgill_spell", "SPELL", "Inflige 2 points de dégâts.")
        expensive = card("goldgill_expensive", "SPELL", "Inflige 3 points de dégâts.")
        expensive.cost = 3
        self.solo_engine([goldgill, spell, expensive])
        self.player.deck = [spell.id, expensive.id]
        self.player.hand = [goldgill.id]
        self.act("play", index=0)
        self.assertEqual(self.player.deck, [expensive.id])
        self.assertEqual(self.player.board[0].health, 2)

    def test_primalfin_challenger_waits_for_a_kindred_effect_that_actually_triggers(self):
        primalfin = card("TLC_251", "MINION", "Cri de guerre : votre prochain effet Parenté se déclenche deux fois.", 3, 2)
        thief = card("TLC_429", "MINION", "Parenté : invoque deux Murlocs 1/1 avec Ruée.", 4, 2)
        primalfin.minion_types = thief.minion_types = ("MURLOC",)
        self.solo_engine([primalfin, thief])
        self.player.hand = [primalfin.id, thief.id, thief.id]
        self.act("play", index=0)
        self.act("play", index=0)
        self.assertEqual(len(self.player.board), 2)
        self.assertEqual(self.player.double_kindred_charges, 1)
        self.act("end")
        self.act("end")
        self.act("play", index=0)
        self.assertEqual(self.player.double_kindred_charges, 0)
        self.assertEqual(len(self.player.board), 7)
        self.assertTrue(all("RUSH" in self.engine._keywords(unit) for unit in self.player.board[-4:]))

    def test_murloc_warleader_and_coldlight_seer_affect_other_friendly_murlocs(self):
        leader = card("CORE_EX1_507", "MINION", "Vos autres Murlocs\nont +2 ATQ.", 3, 3)
        seer = card("CORE_EX1_103", "MINION", "Cri de guerre : donne +2 PV à vos autres Murlocs.", 2, 3)
        other = card("seer_other", "MINION", "", 1, 1)
        leader.minion_types = seer.minion_types = ("MURLOC",)
        self.solo_engine([leader, seer, other])
        first = self.engine._summon(self.player, leader.id)
        untyped = self.engine._summon(self.player, other.id)
        enemy = self.engine._summon(self.enemy, leader.id)
        self.player.hand = [seer.id]
        self.act("play", index=0)
        shown = self.engine.visible_to(0)["players"][0]["board"]
        self.assertEqual([(unit["attack"], unit["health"]) for unit in shown], [(3, 5), (1, 1), (4, 3)])
        self.engine._silence(first)
        self.assertEqual(self.engine.visible_to(0)["players"][0]["board"][-1]["attack"], 2)
        self.assertEqual((untyped.health, enemy.health), (1, 3))

    def test_crystal_core_sets_base_stats_and_galvadon_offers_five_choices(self):
        fuel = card("crystal_fuel", "MINION", "", 1, 1)
        self.solo_engine([fuel], hero="WARRIOR")
        self.engine.cards.update(UNGORO_REWARD_CARDS)
        existing = self.engine._summon(self.player, fuel.id)
        self.player.deck = [fuel.id]
        self.player.hand = ["duel_crystal_core", "duel_galvadon", fuel.id]
        self.act("play", index=0)
        self.assertEqual((existing.attack, existing.health), (5, 5))
        self.assertEqual(self.engine.cards[self.player.hand[-1]].attack, 5)
        self.assertEqual(self.engine.cards[self.player.deck[-1]].health, 5)
        self.engine._buff(existing, 2, 2)
        self.engine._silence(existing)
        self.assertEqual((existing.attack, existing.health), (5, 5))
        self.act("play", index=0)
        for _ in range(5):
            self.assertTrue(self.engine.visible_to(0)["adapting"])
            self.assertEqual(len(self.engine.choice.offered_cards), 3)
            self.act("choose", index=0)
        self.assertIsNone(self.engine.choice)

    def test_time_warp_queues_once_and_nether_portal_summons_on_each_friendly_turn(self):
        fuel = card("reward_fuel", "MINION", "", 1, 1)
        self.solo_engine([fuel], hero="WARRIOR")
        self.engine.cards.update(UNGORO_REWARD_CARDS)
        self.player.hand = ["duel_nether_portal", "duel_time_warp", "duel_time_warp"]
        self.player.max_mana = self.player.energy = 10
        self.act("play", index=0)
        self.act("play", index=0)
        self.assertEqual(len(self.player.board), 1)
        self.act("end")
        self.assertEqual(self.engine.active, 0)
        self.assertEqual([unit.card_id for unit in self.player.board],
                         ["duel_nether_imp", "duel_nether_portal_permanent", "duel_nether_imp"])
        self.act("play", index=0)
        self.act("end")
        self.assertEqual(self.engine.active, 1)
        self.assertEqual(len(self.player.board), 5)

    def test_lost_city_counts_friendly_turns_and_waits_for_hand_space(self):
        quest = card("TLC_602", "SPELL", "Quête : survivre 10 tours. Récompense : Latorvius, œil de la cité.")
        fuel = card("lost_city_fuel", "MINION", "", 1, 1)
        self.solo_engine([quest, fuel], hero="WARRIOR")
        self.player.deck = [fuel.id] * 30
        self.enemy.deck = [fuel.id] * 30
        self.player.hand = [quest.id]
        self.act("play", index=0)
        for remaining in range(9, 0, -1):
            self.act("end")
            self.assertEqual(self.player.lost_city_remaining, remaining)
            self.act("end")
            self.assertEqual(self.player.lost_city_remaining, remaining)
        self.player.hand = [fuel.id] * 10
        self.act("end")
        self.assertTrue(self.player.lost_city_reward_pending)
        self.act("end")
        self.act("play", index=0)
        self.assertEqual(self.player.hand[-1], "TLC_602t")
        self.assertFalse(self.player.lost_city_reward_pending)

    def test_external_spell_generation_excludes_quests_and_questlines(self):
        manifest = card("JAIL_892", "SPELL", "Inflige $2 points de dégâts. Place un sort aléatoire de "
                        "chasseur de démons dans votre deck. Marginal : recommence.")
        fuel = card("generation_fuel", "SPELL", "Vous piochez une carte.")
        quest = card("generation_quest", "SPELL", "Quête : atteindre une condition.")
        quest.mechanics = ("QUEST",)
        line = card("generation_questline", "SPELL", "Suite de quêtes : atteindre une condition.")
        for spell in (manifest, fuel, quest, line):
            spell.card_class = "DEMONHUNTER"
        deck = Deck(0, "Test", "DEMONHUNTER", [manifest.id])
        catalog = {spell.id: spell for spell in (manifest, fuel, quest, line)}
        _, issues, pools = inspect_deck(deck, catalog)
        self.assertNotIn(manifest.id, issues)
        self.assertCountEqual(pools[("discover_spell_demonhunter", 0)], (manifest.id, fuel.id))
        deck.card_ids.append(quest.id)
        _, issues, _ = inspect_deck(deck, catalog)
        self.assertIn(quest.id, issues)

    def test_hive_map_offers_remaining_spells_only_if_the_selected_copy_is_played_this_turn(self):
        hive = card("TLC_900", "SPELL", "Découvre un sort de fiel. Si vous le jouez pendant ce tour, "
                    "prenez aussi l’une des deux autres cartes.")
        fuel = [card(f"hive_spell_{index}", "SPELL", "Vous piochez une carte.") for index in range(3)]
        for spell in fuel:
            spell.card_class = "DEMONHUNTER"
        for same_turn in (True, False):
            with self.subTest(same_turn=same_turn):
                self.solo_engine([hive, *fuel], hero="DEMONHUNTER")
                self.engine.summon_pools[("fel_spell", 0)] = (hive.id, *(spell.id for spell in fuel))
                self.player.hand = [hive.id]
                self.act("play", index=0)
                options = self.engine.choice.offered_cards
                self.assertCountEqual(options, [spell.id for spell in fuel])
                self.act("choose", index=0)
                if not same_turn:
                    self.act("end")
                    self.act("end")
                self.act("play", index=0)
                if same_turn:
                    self.assertEqual(self.engine.choice.offered_cards, options[1:])
                    self.act("choose", index=0)
                    self.assertIn(options[1], self.player.hand)
                else:
                    self.assertIsNone(self.engine.choice)

    def test_odd_beast_map_filters_the_pool_and_offers_the_other_beasts(self):
        odd_map = card("TLC_824", "SPELL", "Découvre une Bête avec une valeur d’ATQ impaire. "
                       "Si vous la jouez pendant ce tour, prenez aussi l’une des deux autres cartes.")
        odd_map.card_class = "HUNTER"
        beasts = [card(f"map_beast_{index}", "MINION", "", index * 2 + 1, 2) for index in range(3)]
        even = card("map_even", "MINION", "", 2, 2)
        other_class = card("map_other_class", "MINION", "", 1, 2)
        for beast in [*beasts, even, other_class]:
            beast.card_class = "HUNTER"
            beast.minion_types = ["BEAST"]
        other_class.card_class = "MAGE"
        entries = [odd_map, *beasts, even, other_class]
        _, issues, pools = inspect_deck(Deck(0, "Test", "HUNTER", [odd_map.id]),
                                        {entry.id: entry for entry in entries})
        self.assertNotIn(odd_map.id, issues)
        group = ("discover_odd_beast", 0)
        self.assertCountEqual(pools[group], [beast.id for beast in beasts])
        self.solo_engine(entries, hero="HUNTER")
        self.engine.summon_pools[group] = pools[group]
        self.player.hand = [odd_map.id]
        self.act("play", index=0)
        options = self.engine.choice.offered_cards
        self.act("choose", index=0)
        self.act("play", index=0)
        self.assertEqual(self.engine.choice.offered_cards, options[1:])
        self.act("choose", index=1)
        self.assertIn(options[2], self.player.hand)

    def test_jumpscare_grants_only_the_selected_dark_gift_and_shuffles_other_demons(self):
        scare = card("EDR_882", "SPELL", "Découvre un Démon coûtant (5) cristaux ou plus avec un Sombre don. "
                     "Place les deux autres cartes dans votre deck.")
        demons = [card(f"jumpscare_demon_{index}", "MINION", "", 4, 5) for index in range(3)]
        for demon in demons:
            demon.card_class = "DEMONHUNTER"
            demon.minion_types = ("DEMON",)
            demon.cost = 5
        self.solo_engine([scare, *demons], hero="DEMONHUNTER")
        self.engine.summon_pools[("discover_demon_min_cost", 5)] = tuple(demon.id for demon in demons)
        self.player.hand = [scare.id]
        self.player.deck.clear()
        self.act("play", index=0)
        choice = self.engine.choice
        selected_slot = next(slot for slot, gift in enumerate(choice.gifts) if gift != "top")
        self.act("choose", index=selected_slot)
        self.assertEqual(self.player.hand, [choice.offered_cards[selected_slot]])
        self.assertTrue(self.engine.cards[self.player.hand[0]].dark_gift_label)
        self.assertCountEqual(self.player.deck, [key for index, key in enumerate(choice.shuffle_unselected_cards)
                                                 if index != selected_slot])
        self.assertTrue(all(not self.engine.cards[key].dark_gift_label for key in self.player.deck))

    def test_all_fel_breaks_loose_infuses_only_demon_deaths_while_held(self):
        revive = card("CORE_MAW_012", "SPELL", "Invoque un Démon allié mort pendant cette partie.\n"
                      "Imprégnation (3 Démons) : en invoque trois à la place.")
        demon = card("infuse_demon", "MINION", "", 4, 4)
        demon.minion_types = ("DEMON",)
        other = card("infuse_non_demon", "MINION", "", 1, 1)
        self.solo_engine([revive, demon, other], hero="DEMONHUNTER")
        self.engine._summon(self.player, demon.id).health = 0
        self.engine._resolve_deaths()
        self.player.hand = [revive.id]
        self.engine._summon(self.player, other.id).health = 0
        self.engine._summon(self.enemy, demon.id).health = 0
        for _ in range(2):
            self.engine._summon(self.player, demon.id).health = 0
        self.engine._resolve_deaths()
        self.assertEqual(self.engine.cards[self.player.hand[0]].spell.extra, 1)
        self.engine._summon(self.player, demon.id).health = 0
        self.engine._resolve_deaths()
        self.act("play", index=0)
        self.assertEqual([unit.card_id for unit in self.player.board], [demon.id] * 3)

    def test_illidans_gift_is_temporary_and_solitude_offers_two_separate_discoveries(self):
        gift = card("CORE_GIFT_08", "SPELL", "Découvre une copie temporaire de Barrage gangrené, "
                    "Frappe du chaos ou Nova du chaos.")
        solitude = card("TIME_448", "SPELL", "Découvre 2 serviteurs. Si votre deck ne contient pas de serviteur, "
                        "réduit le coût d’un serviteur dans votre main de (2) cristaux.")
        neutral = card("solitude_neutral", "MINION", "", 4, 4)
        neutral.card_class = "NEUTRAL"
        neutral.cost = 4
        self.solo_engine([gift, solitude, neutral], hero="DEMONHUNTER")
        self.engine.summon_pools[WATFIN_DISCOVERY_POOL] = (neutral.id,)
        self.player.deck = [gift.id]
        self.player.hand = [gift.id, solitude.id]
        self.act("play", index=0)
        self.assertEqual(self.engine.choice.offered_cards, ("SW_040", "CORE_BT_035", "CORE_BT_235"))
        self.act("choose", index=0)
        temporary = self.player.hand[-1]
        self.assertTrue(self.engine.cards[temporary].temporary)
        self.act("play", index=0)
        self.act("choose", index=0)
        self.assertEqual(self.engine.choice.offered_cards, (neutral.id,))
        self.act("choose", index=0)
        self.assertCountEqual([self.engine.cards[key].cost for key in self.player.hand[1:]], [2, 4])
        self.act("end")
        self.assertNotIn(temporary, self.player.hand)

    def test_performers_respawn_only_once_and_brand_triggers_on_each_hit(self):
        performers = card("CORE_DMF_224", "SPELL", "Invoque sept Illidari 1/1 avec Ruée. "
                          "S’ils meurent tous pendant ce tour, en invoque sept de plus.")
        brand = card("CORE_REV_506", "SPELL", "Marque un serviteur adverse. Inflige 1 point de dégâts au héros "
                     "ou à l’héroïne adverse chaque fois que ce serviteur subit des dégâts.")
        defender = card("performers_defender", "MINION", "", 4, 20)
        self.solo_engine([performers, brand, defender], hero="DEMONHUNTER")
        self.player.hand = [brand.id, performers.id]
        self.engine._summon(self.enemy, defender.id)
        self.act("play", index=0, target=0)
        self.act("play", index=0)
        for remaining in (7, 0):
            for _ in range(7):
                self.act("strike", index=0, target=0)
            self.assertEqual(len(self.player.board), remaining)
        self.assertEqual(self.enemy.resolve, 16)

    def test_dark_bribe_only_offers_drawn_cards_and_dispose_shuffles_one_choice(self):
        bribe = card("JAIL_206", "SPELL", "Vous piochez 3 cartes. Choisissez-en une à donner à votre adversaire.")
        dispose = card("CORE_REV_507", "SPELL", "Donne +3 ATQ à votre héros ou héroïne pendant ce tour. "
                       "Choisissez 3 cartes de votre main à placer dans votre deck.")
        picks = [card(f"bribe_option_{index}", "MINION", "", 1, 1) for index in range(3)]
        self.solo_engine([bribe, dispose, *picks], hero="DEMONHUNTER")
        self.player.deck = [pick.id for pick in picks]
        self.player.hand = [bribe.id, dispose.id]
        self.enemy.hand.clear()
        self.act("play", index=0)
        self.assertCountEqual(self.engine.choice.offered_cards, [pick.id for pick in picks])
        given = self.engine.choice.offered_cards[1]
        self.act("choose", index=1)
        self.assertEqual(self.enemy.hand, [given])
        self.assertEqual(self.player.hand[0], dispose.id)
        self.act("play", index=0)
        self.assertEqual(self.player.bonus_attack, 3)
        selected = self.engine.choice.offered_cards[0]
        self.act("choose", index=0)
        self.assertEqual(self.player.deck, [selected])
        self.assertEqual(len(self.player.hand), 1)

    def test_collapsing_star_refreshes_and_returns_after_two_uses_of_demonic_blast(self):
        soul = card("JAIL_EVENT_101", "SPELL", "Votre pouvoir héroïque devient « Effondrement d’étoile ». "
                    "Augmente ses dégâts de 1 s’il s’agit déjà de votre pouvoir héroïque.")
        meta = card("CORE_BT_429", "SPELL", "Change votre pouvoir héroïque en « Inflige 5 points de dégâts. » "
                    "Après 2 utilisations, vous retrouvez le pouvoir précédent.")
        demon = card("star_demon", "MINION", "", 1, 1)
        demon.minion_types = ("DEMON",)
        self.solo_engine([soul, meta, demon], hero="DEMONHUNTER")
        self.player.hand = [soul.id, soul.id, demon.id, meta.id]
        self.act("play", index=0)
        self.act("power")
        self.act("play", index=0)
        self.assertTrue(self.player.power_used)
        self.act("play", index=0)
        self.assertFalse(self.player.power_used)
        self.act("power")
        self.assertEqual(self.enemy.resolve, 25)
        self.act("play", index=0)
        self.act("power", target=HERO_TARGET)
        self.act("end")
        self.act("end")
        self.act("power", target=HERO_TARGET)
        visible = self.engine.visible_to(0)["players"][0]
        self.assertEqual((visible["power_key"], visible["power_damage"]), ("JAIL_EVENT_101hp", 3))

    def test_outcast_hero_immunity_lasts_until_owners_next_turn(self):
        guard = card("TIME_021", "MINION", "Marginal : votre héros ou héroïne est Insensible jusqu’à votre prochain tour.", 1, 3)
        spell = card("immunity_bolt", "SPELL", "Inflige 3 points de dégâts.")
        self.solo_engine([guard, spell], hero="DEMONHUNTER")
        self.player.hand = [guard.id]
        self.act("play", index=0)
        self.act("end")
        self.enemy.hand = [spell.id]
        self.enemy.energy = 10
        with self.assertRaises(ValueError):
            self.act("play", index=0, target=HERO_TARGET)
        health = self.player.resolve
        self.assertEqual(self.engine._damage_hero(self.player, 3), 0)
        self.assertEqual(self.player.resolve, health)
        self.act("end")
        self.assertFalse(self.player.hero_immune)

    def test_bygone_echoes_outcast_does_not_require_spending_corpses(self):
        echoes = card("END_005", "SPELL", "Invoque un serviteur aléatoire coûtant 4 cristaux. "
                      "Dépensez 4 cadavres pour en invoquer un autre. Marginal : et un autre.")
        minion = card("echoes_minion", "MINION", "", 4, 4)
        self.solo_engine([echoes, minion], hero="DEMONHUNTER")
        self.engine.summon_pools[4] = (minion.id,)
        self.player.hand = [echoes.id, echoes.id]
        self.act("play", index=0)
        self.assertEqual(len(self.player.board), 2)
        self.player.corpses = 4
        self.act("play", index=0)
        self.assertEqual(len(self.player.board), 5)
        self.assertEqual(self.player.corpses, 0)

    def test_outcast_reduces_remaining_hand_edges_and_protects_raptors_while_attacking(self):
        discount = card("CORE_TSC_217", "MINION", "Marginal : réduit de (1) cristaux le coût des cartes "
                        "les plus à gauche et à droite de votre main.", 1, 1)
        horn = card("DINO_136", "SPELL", "Invoque trois raptors 2/1 avec Ruée. "
                    "Marginal : ils sont insensibles quand ils attaquent pendant ce tour.")
        foe = card("horn_foe", "MINION", "", 4, 8)
        self.solo_engine([discount, horn, foe], hero="DEMONHUNTER")
        self.player.hand = [discount.id, horn.id, foe.id, horn.id]
        self.act("play", index=0)
        self.assertEqual(self.engine.visible_to(0)["players"][0]["hand_costs"], [0, 1, 0])
        enemy = self.engine._summon(self.enemy, foe.id)
        self.act("play", index=0)
        raptor = self.player.board[1]
        self.act("strike", index=1, target=0)
        self.assertEqual((raptor.health, enemy.health), (1, 6))
        self.act("end")
        self.act("strike", index=0, target=1)
        self.assertNotIn(raptor, self.player.board)

    def test_illidari_studies_discount_persists_and_combines_with_eye_beams_edge_cost(self):
        studies = card("CORE_YOP_001", "SPELL", "Découvre une carte avec Marginal. "
                       "Votre prochaine carte avec Marginal coûte (1) cristaux de moins.")
        beam = card("CORE_BT_801", "SPELL", "Vol de vie\nInflige $3 points de dégâts à un serviteur. "
                    "Marginal : coûte (1) |4(cristal,cristaux).")
        beam.cost = 3
        filler = card("illidari_filler", "MINION", "", 0, 5)
        self.solo_engine([studies, beam, filler], hero="DEMONHUNTER")
        self.engine.summon_pools[("outcast", 0)] = (beam.id,)
        self.player.hand = [studies.id, filler.id]
        self.act("play", index=0)
        self.act("choose", index=0)
        self.assertEqual(self.engine.visible_to(0)["players"][0]["hand_costs"], [1, 0])
        self.player.deck.append(filler.id)
        self.act("end")
        self.act("end")
        self.assertEqual(self.engine.visible_to(0)["players"][0]["hand_costs"], [1, 2, 1])
        self.engine._summon(self.enemy, filler.id)
        self.act("play", index=1, target=0)
        self.assertEqual(self.player.next_outcast_discount, 0)

    def test_void_blast_generates_void_soul_and_souls_increase_demon_cost(self):
        blast = card("JAIL_891", "SPELL", "Inflige $3 points de dégâts à un serviteur. S’il meurt, vous obtenez une âme du Vide.")
        demon = card("void_demon_one", "MINION", "", 1, 2)
        large = card("void_demon_two", "MINION", "", 2, 2)
        large.cost = 2
        demon.minion_types = large.minion_types = ("DEMON",)
        self.solo_engine([blast, demon, large], hero="DEMONHUNTER")
        self.engine.summon_pools[VOID_DEMON_POOL] = (demon.id, large.id)
        self.player.hand = [blast.id, blast.id]
        self.engine._summon(self.enemy, demon.id)
        self.engine._summon(self.enemy, demon.id)
        self.act("play", index=0, target=0)
        self.act("play", index=0, target=0)
        self.assertEqual(self.player.hand, ["JAIL_732", "JAIL_732"])
        self.act("play", index=0)
        self.act("play", index=0)
        self.assertEqual([unit.card_id for unit in self.player.board], [demon.id, large.id])

    def test_fumigation_hits_matching_types_on_both_boards(self):
        spell = card("TLC_901", "SPELL", "Inflige $3 points de dégâts à un serviteur et à chaque autre serviteur de même type.")
        beast = card("fumigation_beast", "MINION", "", 2, 4)
        beast.minion_types = ("BEAST",)
        other = card("fumigation_other", "MINION", "", 2, 4)
        self.solo_engine([spell, beast, other], hero="DEMONHUNTER")
        ally = self.engine._summon(self.player, beast.id)
        target = self.engine._summon(self.enemy, beast.id)
        unaffected = self.engine._summon(self.enemy, other.id)
        self.player.hand = [spell.id]
        self.act("play", index=0, target=0)
        self.assertEqual((ally.health, target.health, unaffected.health), (1, 1, 4))

    def test_flash_flood_rechecks_board_edges_after_first_wave(self):
        flood = card("CATA_533", "SPELL", "Inflige $5 points de dégâts aux serviteurs adverses les plus "
                     "à gauche et à droite. Marginal : recommence.")
        defender = card("flood_defender", "MINION", "", 0, 5)
        self.solo_engine([flood, defender], hero="DEMONHUNTER")
        for _ in range(4):
            self.engine._summon(self.enemy, defender.id)
        self.player.hand = [flood.id]
        self.act("play", index=0)
        self.assertFalse(self.enemy.board)

    def test_broxigar_draws_for_actual_kills_and_legacy_buffs_hand_without_deck_minions(self):
        baroud = card("CATA_526", "SPELL", "Inflige $1 point de dégâts à chaque serviteur. "
                      "Vous piochez une carte pour chaque serviteur tué par ce sort.")
        legacy = card("TIME_449", "SPELL", "Donne +4 ATQ à votre héros ou héroïne pendant ce tour. "
                      "Donne +4 ATQ à un serviteur de votre main si votre deck ne contient pas de serviteur.")
        minion = card("baroud_minion", "MINION", "", 1, 1)
        self.solo_engine([baroud, legacy, minion], hero="DEMONHUNTER")
        self.engine._summon(self.player, minion.id)
        self.engine._summon(self.enemy, minion.id).shield = True
        self.player.deck = [baroud.id, legacy.id]
        self.player.hand = [baroud.id, minion.id]
        self.act("play", index=0)
        self.assertEqual(self.player.hand, [minion.id, legacy.id])
        self.assertEqual(len(self.enemy.board), 1)
        self.act("play", index=1)
        self.assertEqual(self.player.bonus_attack, 4)
        self.assertEqual(self.engine.cards[self.player.hand[0]].attack, 5)

    def test_relics_share_upgrades_across_their_three_effects(self):
        phantasms = card("CORE_REV_943", "SPELL", "Invoque deux esprits 1/1. Améliore vos futures reliques.")
        extinction = card("CORE_REV_834", "SPELL", "Inflige $1 point de dégâts à un serviteur adverse aléatoire "
                          "deux fois. Améliore vos futures reliques.")
        dimensions = card("CORE_REV_508", "SPELL", "Vous piochez deux cartes. Réduit leur coût de (1) cristal. "
                          "Améliore vos futures reliques.")
        target = card("relic_target", "MINION", "", 0, 5)
        target.cost = 5
        self.solo_engine([phantasms, extinction, dimensions, target], hero="DEMONHUNTER")
        self.player.hand = [phantasms.id, extinction.id, dimensions.id]
        self.player.deck = [target.id] * 2
        defender = self.engine._summon(self.enemy, target.id)
        self.act("play", index=0)
        self.assertEqual([(unit.attack, unit.health) for unit in self.player.board], [(1, 1), (1, 1)])
        self.act("play", index=0)
        self.assertEqual(defender.health, 1)
        self.act("play", index=0)
        self.assertEqual([self.engine.cards[key].cost for key in self.player.hand], [2, 2])
        self.assertEqual(self.player.relic_upgrades, 3)

    def test_soul_feast_counts_only_this_turns_friendly_deaths(self):
        feast = card("CORE_BT_427", "SPELL", "Vous piochez une carte pour chaque serviteur allié mort pendant ce tour.@ (@)")
        strike = card("CORE_BT_036", "SPELL", "Invoque trois Illidari 1/1 avec Ruée.")
        aura = card("CORE_BT_514", "SPELL", "Inflige $1 points de dégâts à tous les serviteurs deux fois.")
        self.solo_engine([feast, strike, aura], hero="DEMONHUNTER")
        self.player.hand = [strike.id, aura.id, feast.id]
        self.player.deck = [strike.id] * 5
        self.act("play", index=0)
        self.assertEqual(len(self.player.board), 3)
        self.assertTrue(all("RUSH" in self.engine._keywords(unit) for unit in self.player.board))
        self.act("play", index=0)
        self.assertFalse(self.player.board)
        self.act("play", index=0)
        self.assertEqual(self.player.hand, [strike.id] * 3)
        self.act("end")
        self.assertEqual(self.player.friendly_deaths_this_turn, 0)

    def test_cosmic_manifestations_repeats_two_separate_hits_only_at_hand_edge(self):
        cosmic = card("JAIL_892", "SPELL", "Inflige $2 points de dégâts. Place un sort aléatoire de "
                      "chasseur de démons dans votre deck. Marginal : recommence.")
        fuel = card("cosmic_fuel", "SPELL", "Vous piochez une carte.")
        defender = card("cosmic_shield", "MINION", "Bouclier divin", 1, 5)
        defender.mechanics = ("DIVINE_SHIELD",)
        self.solo_engine([cosmic, fuel, defender], hero="DEMONHUNTER")
        self.engine.summon_pools[("discover_spell_demonhunter", 0)] = (cosmic.id, fuel.id)
        self.player.deck = []
        self.player.hand = [fuel.id, cosmic.id, fuel.id, cosmic.id]
        unit = self.engine._summon(self.enemy, defender.id)
        self.act("play", index=1, target=0)
        self.assertEqual(unit.health, 5)
        self.assertEqual(self.player.deck, [fuel.id])
        self.act("play", index=2, target=0)
        self.assertEqual(unit.health, 1)
        self.assertEqual(self.player.deck, [fuel.id] * 3)

    def test_irida_returns_void_cards_after_dying_and_normal_draw_still_fatigues(self):
        irida = card("JAIL_719", "MINION", "Vol de vie\nCri de guerre : envoie votre deck dans le Vide, "
                     "sauf pour une carte. Au début de vos tours, vous obtenez deux cartes du Vide.", 7, 7)
        filler = [card(f"irida_{index}", "MINION", "", 1, 1) for index in range(4)]
        self.solo_engine([irida, *filler], hero="DEMONHUNTER")
        self.player.deck = [example.id for example in filler]
        self.player.hand = [irida.id]
        self.act("play", index=0)
        self.assertIn("LIFESTEAL", self.engine._keywords(self.player.board[0]))
        self.assertEqual(len(self.player.deck), 1)
        self.assertEqual(len(self.player.void_cards), 3)
        self.player.board[0].health = 0
        self.engine._resolve_deaths()
        self.act("end")
        self.act("end")
        self.assertEqual(len(self.player.hand), 3)
        self.assertEqual(self.player.fatigue, 0)
        self.act("end")
        self.act("end")
        self.assertCountEqual(self.player.hand, [example.id for example in filler])
        self.assertFalse(self.player.void_cards)
        self.assertEqual(self.player.fatigue, 1)

    def test_earth_roar_offers_only_other_targetable_enemies_with_dragon(self):
        roar = card("CATA_554", "SPELL", "Fait passer les PV d’un serviteur adverse à 1. "
                    "Si vous avez un Dragon en main, vous en choisissez un autre.")
        dragon = card("roar_dragon", "MINION", "", 4, 5)
        dragon.minion_types = ("DRAGON",)
        self.solo_engine([roar, dragon])
        first, second, hidden = [self.engine._summon(self.enemy, dragon.id) for _ in range(3)]
        hidden.stealth = True
        self.player.hand = [roar.id, dragon.id]
        self.act("play", index=0, target=0)
        self.assertEqual((first.attack, first.health, first.max_health), (4, 1, 1))
        state = self.engine.visible_to(0)
        self.assertEqual(state["earth_roar_slots"], [1])
        action = choose_action(state, self.engine.cards)
        self.assertEqual(action["kind"], "choose")
        self.engine.apply(0, action)
        self.assertEqual((second.health, hidden.health), (1, 5))
        self.player.hand = [roar.id]
        self.act("play", index=0, target=0)
        self.assertIsNone(self.engine.choice)

    def test_horn_discounts_druid_fallback_and_living_seed_uses_selected_class(self):
        horn = card("EDR_270", "SPELL", "Découvre un sort de nature. Il coûte (2) cristaux de moins.")
        seed = card("EDR_872", "SPELL", "Choix des armes : découvre un sort de mage ou découvre un sort de druide.")
        druid = card("horn_druid", "SPELL", "Vous piochez une carte.")
        druid.cost = 3
        druid.card_class = "DRUID"
        shaman = card("horn_shaman", "SPELL", "Vous piochez une carte.")
        shaman.card_class = "SHAMAN"
        mage = card("seed_mage", "SPELL", "Vous piochez une carte.")
        self.solo_engine([horn, seed, druid, shaman, mage])
        self.engine.summon_pools[NATURE_SPELL_POOL] = (druid.id, shaman.id)
        self.engine.summon_pools[("discover_spell_mage", 0)] = (mage.id,)
        self.engine.summon_pools[("discover_spell_druid", 0)] = (druid.id,)
        self.player.hand = [horn.id, seed.id]
        self.act("play", index=0)
        self.assertEqual(self.engine.choice.offered_cards, (druid.id,))
        self.act("choose", index=0)
        self.assertEqual(self.engine.cards[self.player.hand[-1]].cost, 1)
        self.act("play", index=0, option=0)
        self.assertEqual(self.engine.choice.offered_cards, (mage.id,))

    def test_runic_orb_and_winter_whelp_use_distinct_spell_pools(self):
        orb = card("CORE_BAR_541", "SPELL", "Inflige $2 points de dégâts. Découvre un sort.")
        whelp = card("CATA_484", "MINION",
                     "Cri de guerre : découvre un sort coûtant 1 cristal de n’importe quelle classe.", 1, 1)
        mage_spell = card("orb_mage", "SPELL", "Vous piochez une carte.")
        other_spell = card("orb_other", "SPELL", "Vous piochez une carte.")
        other_spell.card_class = "DRUID"
        self.solo_engine([orb, whelp, mage_spell, other_spell])
        self.engine.summon_pools[CLASS_SPELL_POOL] = (mage_spell.id, other_spell.id)
        self.engine.summon_pools[("random_spell_cost", 1)] = (mage_spell.id, other_spell.id)
        self.player.hand = [orb.id, whelp.id]
        health = self.enemy.resolve
        self.act("play", index=0, target=HERO_TARGET)
        self.assertEqual(self.enemy.resolve, health - 2)
        self.assertEqual(self.engine.choice.offered_cards, (mage_spell.id,))
        self.act("choose", index=0)
        self.act("play", index=0)
        self.assertCountEqual(self.engine.choice.offered_cards, (mage_spell.id, other_spell.id))

    def test_preparable_minions_keep_their_spell_damage_and_battlecry(self):
        caster = card("CATA_EVENT_401", "MINION", "Préparation\nDégâts des sorts : +1", 1, 2)
        captain = card("JAIL_457", "MINION", "Préparation\nCri de guerre : donne +1/+1 à vos autres serviteurs.", 2, 2)
        self.solo_engine([caster, captain])
        self.player.hand = [caster.id, captain.id]
        self.act("play", index=0)
        self.assertEqual(self.engine._spell_damage(self.player), 1)
        self.act("play", index=0)
        self.assertEqual([(unit.attack, unit.health) for unit in self.player.board], [(2, 3), (2, 2)])
        self.assertTrue(all(catalog_card(example).preparable for example in (caster, captain)))

    def test_free_hero_power_follows_hand_size_and_silence(self):
        archer = card("TIME_606", "MINION",
                      "Votre pouvoir héroïque coûte (0) cristaux tant qu’il y a 3 cartes ou moins dans votre main.",
                      1, 3)
        self.solo_engine([archer])
        unit = self.engine._summon(self.player, archer.id)
        self.player.energy = 0
        self.player.hand = [archer.id] * 4
        self.assertEqual(self.engine.visible_to(0)["players"][0]["power_cost"], 2)
        with self.assertRaises(ValueError):
            self.act("power", target=HERO_TARGET)
        self.player.hand.pop()
        unit.silenced = True
        self.assertEqual(self.engine.visible_to(0)["players"][0]["power_cost"], 2)
        unit.silenced = False
        self.assertEqual(self.engine.visible_to(0)["players"][0]["power_cost"], 0)
        health = self.enemy.resolve
        self.act("power", target=HERO_TARGET)
        self.assertEqual(self.enemy.resolve, health - 1)
        self.assertEqual(self.player.energy, 0)
        with self.assertRaises(ValueError):
            self.act("power", target=HERO_TARGET)

    def test_skeletal_acolyte_only_buffs_friendly_undead(self):
        acolyte = card("RLK_958", "MINION", "Cri de guerre : donne +2 ATQ à un Mort-vivant allié.", 1, 1)
        undead = card("acolyte_undead", "MINION", "", 2, 2)
        undead.minion_types = ("UNDEAD",)
        other = card("acolyte_other", "MINION", "", 2, 2)
        self.solo_engine([acolyte, undead, other], hero="DEATHKNIGHT")
        self.engine._summon(self.player, other.id)
        ally = self.engine._summon(self.player, undead.id)
        self.engine._summon(self.enemy, undead.id)
        self.player.hand = [acolyte.id]
        for target in ("own:0", 0):
            with self.assertRaises(ValueError):
                self.act("play", index=0, target=target)
        self.act("play", index=0, target="own:1", position=0)
        self.assertEqual(ally.attack, 4)

    def test_black_market_overseer_gives_rush_only_to_deathrattle_minions_played_from_hand(self):
        overseer = card("JAIL_880", "MINION", "Chaque fois que vous jouez un serviteur avec Râle d’agonie, "
                        "lui confère Ruée.", 1, 2)
        recruit = card("overseer_recruit", "MINION", "Râle d’agonie : vous piochez une carte.", 2, 2)
        self.solo_engine([overseer, recruit], hero="HUNTER")
        self.engine._summon(self.player, overseer.id)
        summoned = self.engine._summon(self.player, recruit.id)
        self.player.hand = [recruit.id]
        self.act("play", index=0)
        self.assertNotIn("RUSH", self.engine._keywords(summoned))
        played = self.engine.visible_to(0)["players"][0]["board"][-1]
        self.assertTrue(played["ready"])
        self.assertTrue(played["rush_only"])

    def test_gullible_guard_unlocks_sorry_only_for_its_controller(self):
        guard = card("JAIL_703", "MINION", "Râle d’agonie : vous pouvez dire Pardon pendant cette partie.", 1, 3)
        self.solo_engine([guard])
        with self.assertRaises(ValueError):
            self.act("say_sorry")
        self.engine._summon(self.player, guard.id).health = 0
        self.engine._resolve_deaths()
        self.act("end")
        self.engine.apply(0, {"kind": "say_sorry", "revision": self.engine.revision})
        self.assertIn("Pardon", self.engine.history[-1])
        self.assertEqual(self.engine.active, 1)
        self.assertFalse(self.enemy.can_say_sorry)

    def test_disguised_doctor_shuffles_blights_for_its_controller(self):
        doctor = card("JAIL_442", "MINION", "Peut être jouée des deux côtés. "
                      "Râle d’agonie : place 4 plaies dans votre deck. Elles infligent 2 points de dégâts "
                      "quand elles sont piochées.", 5, 1)
        filler = card("blight_filler", "MINION", "", 1, 1)
        self.solo_engine([doctor, filler], hero="DEATHKNIGHT")
        self.player.hand = [doctor.id]
        self.enemy.hand = []
        self.enemy.deck = [filler.id]
        self.act("play", index=0, target="enemy:0")
        self.enemy.board[0].health = 0
        self.engine._resolve_deaths()
        self.assertCountEqual(self.enemy.deck, ["JAIL_443t"] * 4 + [filler.id])
        self.enemy.deck[:] = [filler.id] + ["JAIL_443t"] * 4
        self.engine._draw(self.enemy)
        self.assertEqual((self.enemy.resolve, self.enemy.hand, self.player.resolve), (22, [filler.id], 30))

    def test_purifying_vines_changes_maximum_health_without_dealing_damage(self):
        ecologist = card("TLC_820", "MINION", "Râle d’agonie : vous obtenez un sort du Sacré coûtant 1 cristal "
                         "qui donne +2 PV ou -2 PV à un serviteur.", 2, 1)
        victim = card("vines_victim", "MINION", "Bouclier divin", 1, 4)
        victim.mechanics = ["DIVINE_SHIELD"]
        self.solo_engine([ecologist, victim], hero="PRIEST")
        self.player.hand = []
        self.engine._summon(self.player, ecologist.id).health = 0
        self.engine._resolve_deaths()
        self.assertEqual(self.player.hand, ["TLC_813"])
        rival = self.engine._summon(self.enemy, victim.id)
        rival.health = 2
        self.act("play", index=0, target=0)
        self.assertEqual((rival.health, rival.max_health, rival.shield), (2, 2, True))
        ally = self.engine._summon(self.player, victim.id)
        self.player.hand = ["TLC_813"]
        self.act("play", index=0, target="own:0")
        self.assertEqual((ally.health, ally.max_health), (6, 6))

    def test_twilight_egg_grows_its_whelp_without_changing_its_own_stats(self):
        egg = card("CATA_210", "MINION", "Râle d’agonie : invoque un dragonnet {0}/{1}. "
                   "(Gagne +1/+1 au début de vos tours !)", 0, 2)
        self.solo_engine([egg])
        first = self.engine._summon(self.player, egg.id)
        self.engine._start_turn()
        self.engine._start_turn()
        self.assertEqual((first.attack, first.health), (0, 2))
        first.health = 0
        self.engine._resolve_deaths()
        whelp, = self.player.board
        self.assertEqual((whelp.attack, whelp.health), (4, 3))
        self.engine._start_turn()
        self.assertEqual((whelp.attack, whelp.health), (4, 3))

    def test_flutterwing_summons_a_minion_that_wakes_after_two_friendly_turns(self):
        flutter = card("TIME_058", "MINION", "Râle d’agonie : invoque un serviteur aléatoire coûtant "
                       "2 cristaux. Il est en sommeil pendant 2 tours.", 1, 1)
        recruit = card("flutter_recruit", "MINION", "", 4, 4)
        recruit.cost = 2
        self.solo_engine([flutter, recruit])
        self.engine.summon_pools[2] = (recruit.id,)
        self.engine._summon(self.player, flutter.id).health = 0
        self.engine._resolve_deaths()
        unit, = self.player.board
        self.assertEqual((unit.card_id, unit.dormant_remaining), (recruit.id, 2))
        self.assertEqual(self.engine._damage_unit(unit, 3), 0)
        for _ in range(4):
            self.engine.apply(self.engine.active, {"kind": "end", "revision": self.engine.revision})
        self.assertEqual((unit.dormant_remaining, unit.ready, unit.health), (0, False, 4))

    def test_raptor_nest_nurse_generates_a_minion_on_play_and_a_spell_on_death(self):
        nurse = card("DINO_434", "MINION", "Cri de guerre : vous obtenez un serviteur aléatoire coûtant "
                     "1 cristal. Râle d’agonie :& vous obtenez un sort aléatoire coûtant 1 cristal.", 1, 1)
        minion = card("nurse_minion", "MINION", "", 1, 1)
        spell = card("nurse_spell", "SPELL", "Vous gagnez 1 point d’armure.")
        self.solo_engine([nurse, minion, spell], hero="HUNTER")
        self.engine.summon_pools.update({1: (minion.id,), ("random_spell_cost", 1): (spell.id,)})
        self.player.hand = [nurse.id]
        self.act("play", index=0)
        self.assertEqual(self.player.hand, [minion.id])
        self.player.board[0].health = 0
        self.engine._resolve_deaths()
        self.assertEqual(self.player.hand, [minion.id, spell.id])

    def test_watchdog_and_macaw_use_their_own_generation_pools(self):
        dog = card("JAIL_878", "MINION", "Râle d’agonie :& invoque un serviteur aléatoire avec "
                   "Râle d’agonie coûtant 1 cristal.", 2, 1)
        macaw = card("CORE_UNG_912", "MINION", "Cri de guerre :& ajoute une Bête aléatoire dans votre main.", 1, 1)
        recruit = card("dog_recruit", "MINION", "Râle d’agonie : vous piochez une carte.", 1, 1)
        beast = card("macaw_beast", "MINION", "", 4, 4)
        self.solo_engine([dog, macaw, recruit, beast], hero="HUNTER")
        self.engine.summon_pools.update({("deathrattle_cost", 1): (recruit.id,), ("random_beast", 0): (beast.id,)})
        self.player.hand = [macaw.id, dog.id]
        self.act("play", index=0)
        self.assertEqual(self.player.hand, [dog.id, beast.id])
        self.act("play", index=0)
        self.player.board[-1].health = 0
        self.engine._resolve_deaths()
        self.assertEqual([unit.card_id for unit in self.player.board], [macaw.id, recruit.id])
        self.assertEqual(self.player.hand, [beast.id])

    def test_fetid_devourer_replaces_its_runes_and_resolves_all_three_effects(self):
        devourer = card("BE_781", "MINION", "Ce serviteur se transforme lorsque vous jouez une carte avec une rune "
                        "tant qu’il est dans votre main.", 9, 6)
        blood = card("two_blood", "SPELL", "Vous gagnez 1 point d’armure.")
        blood.rune_cost = {"blood": 2}
        mixed = card("mixed_runes", "SPELL", "Vous gagnez 1 point d’armure.")
        mixed.rune_cost = {"blood": 1, "frost": 1, "unholy": 1}
        minion = card("devourer_minion", "MINION", "", 4, 5)
        minion.cost = 3
        self.solo_engine([devourer, blood, mixed, minion], hero="DEATHKNIGHT")
        self.engine.summon_pools[3] = (minion.id,)
        self.player.deck = [minion.id]
        self.player.hand = [blood.id, mixed.id, devourer.id]
        self.engine._summon(self.enemy, minion.id)
        surviving = self.engine._summon(self.enemy, minion.id)
        self.act("play", index=0)
        self.assertEqual(self.engine.cards[self.player.hand[-1]].battlecry.amount, 2)
        self.act("play", index=0)
        form = self.engine.cards[self.player.hand[0]]
        self.assertEqual((form.blood_runes, form.frost_runes, form.unholy_runes), (1, 1, 1))
        with self.assertRaises(ValueError):
            self.act("play", index=0, target=[0, 0])
        self.act("play", index=0, target=[0])
        self.assertEqual(self.enemy.board, [surviving])
        self.assertEqual([unit.card_id for unit in self.player.board[1:]], [minion.id] * 2)
        self.assertEqual(self.engine.cards[self.player.hand[0]].cost, 0)

    def test_ghuun_counts_prior_blood_runes_and_steals_from_the_lowest_health_until_spent(self):
        ghuun = card("BE_287", "MINION", "Cri de guerre : vole 6 PV répartis entre les adversaires aux PV "
                    "les plus bas. S’améliore pour chaque rune de sang que vous avez jouée.", 8, 1)
        ghuun.rune_cost = {"blood": 3}
        rune_spell = card("ghuun_rune_spell", "SPELL", "Vous gagnez 1 point d’armure.")
        rune_spell.rune_cost = {"blood": 2, "frost": 1}
        victim = card("ghuun_victim", "MINION", "Bouclier divin", 1, 3)
        victim.mechanics = ["DIVINE_SHIELD"]
        self.solo_engine([ghuun, rune_spell, victim], hero="DEATHKNIGHT")
        self.player.hand = [rune_spell.id, ghuun.id]
        self.enemy.armor = 10
        self.engine._summon(self.enemy, victim.id)
        self.act("play", index=0)
        self.act("play", index=0)
        self.assertEqual(self.enemy.board, [])
        self.assertEqual((self.enemy.resolve, self.enemy.armor, self.enemy.max_health), (25, 10, 25))
        self.assertEqual((self.player.resolve, self.player.max_health, self.player.blood_runes_played), (38, 38, 5))

    def test_husk_resurrection_is_single_use_and_caps_the_corpses_spent(self):
        husk = card("TIME_618", "MINION", "Cri de guerre : confère à votre héros ou héroïne « Râle d’agonie : "
                    "dépensez jusqu’à 20 cadavres pour ressusciter avec autant de PV. »", 5, 3)
        hit = card("husk_hit", "SPELL", "Inflige 30 points de dégâts.")
        self.solo_engine([husk, hit], hero="DEATHKNIGHT")
        self.player.hand = [husk.id, husk.id, hit.id, hit.id]
        self.player.corpses = 27
        self.act("play", index=0)
        self.act("play", index=0)
        self.act("play", index=0, target=OWN_HERO_TARGET)
        self.assertEqual((self.player.resolve, self.player.corpses, self.engine.winner), (20, 7, None))
        self.act("play", index=0, target=OWN_HERO_TARGET)
        self.assertEqual((self.player.resolve, self.player.corpses, self.engine.winner), (0, 7, 1))

    def test_husk_resurrection_resolves_before_a_simultaneous_hero_death_is_scored(self):
        husk = card("TIME_618", "MINION", "Cri de guerre : confère à votre héros ou héroïne « Râle d’agonie : "
                    "dépensez jusqu’à 20 cadavres pour ressusciter avec autant de PV. »", 5, 3)
        sweep = card("husk_sweep", "SPELL", "Inflige 5 points de dégâts à tous les personnages.")
        self.solo_engine([husk, sweep], hero="DEATHKNIGHT")
        self.player.hand = [husk.id, sweep.id]
        self.player.resolve = self.enemy.resolve = 5
        self.act("play", index=0)
        self.act("play", index=0)
        self.assertEqual((self.player.resolve, self.enemy.resolve, self.engine.winner), (1, 0, 0))

    def test_spire_of_solitude_attacks_a_minion_and_uses_its_last_charge_as_board_space(self):
        spire = card("JAIL_511", "LOCATION", "Invoque un Démon avec des caractéristiques égales à la taille "
                    "de votre main. Il attaque un serviteur adverse aléatoire.", health=2)
        filler = card("spire_filler", "MINION", "", 2, 2)
        self.solo_engine([spire, filler], hero="WARLOCK")
        self.player.hand = [spire.id] + [filler.id] * 4
        self.engine._summon(self.enemy, filler.id)
        self.act("play", index=0)
        self.act("location", index=0)
        demon, = self.player.board
        self.assertEqual(self.engine.cards[demon.card_id].art_id, "JAIL_511t")
        self.assertEqual((demon.attack, demon.health), (4, 2))
        self.assertEqual(self.enemy.board, [])
        self.assertEqual(self.enemy.resolve, 30)
        with self.assertRaises(ValueError):
            self.act("location", index=0)
        for _ in range(4):
            self.engine.apply(self.engine.active, {"kind": "end", "revision": self.engine.revision})
        while len(self.player.board) + len(self.player.locations) < self.engine.board_limit:
            self.engine._summon(self.player, filler.id)
        expected = len(self.player.hand)
        self.act("location", index=0)
        self.assertEqual(self.player.locations, [])
        self.assertEqual(len(self.player.board), self.engine.board_limit)
        self.assertEqual((self.player.board[-1].attack, self.player.board[-1].health), (expected, expected))

    def test_cursed_chains_returns_the_same_minion_after_its_owners_turn_and_stops_rush(self):
        chains = card("CATA_496", "SPELL", "Vous prenez le contrôle d’un serviteur adverse jusqu’à la fin "
                      "de son tour. Il ne peut pas attaquer pendant ce tour.")
        target = card("chain_target", "MINION", "Ruée", 4, 5)
        target.mechanics = ["RUSH"]
        self.solo_engine([chains, target], hero="WARLOCK")
        self.player.hand = [chains.id]
        captive = self.engine._summon(self.enemy, target.id)
        other = self.engine._summon(self.enemy, target.id)
        captive.health = 3
        self.act("play", index=0, target=0)
        self.assertIs(self.player.board[0], captive)
        self.assertFalse(self.engine.visible_to(0)["players"][0]["board"][0]["ready"])
        with self.assertRaises(ValueError):
            self.act("strike", index=0, target=0)
        self.act("end")
        self.assertIs(self.player.board[0], captive)
        self.assertEqual(self.enemy.board, [other])
        self.engine.apply(1, {"kind": "end", "revision": self.engine.revision})
        self.assertEqual(self.player.board, [])
        self.assertIs(self.enemy.board[-1], captive)
        self.assertEqual((captive.health, captive.return_control_to), (3, None))

    def test_disguised_operator_can_be_placed_on_either_board_and_draws_for_the_other_side(self):
        operator = card("CAP_004", "MINION", "Peut être jouée des deux côtés.\nRuée\n"
                        "Râle d’agonie : votre adversaire pioche 2 cartes.", 4, 2)
        filler = card("operator_filler", "MINION", "", 1, 1)
        self.solo_engine([operator, filler], hero="ROGUE")
        self.player.hand = [operator.id, operator.id, filler.id]
        self.enemy.hand = []
        self.player.deck = [filler.id] * 2
        self.enemy.deck = [filler.id] * 2
        self.engine._summon(self.enemy, filler.id)
        with self.assertRaises(ValueError):
            self.act("play", index=2, target="enemy:0")
        self.act("play", index=0, target="enemy:0")
        enemy_operator = self.enemy.board[0]
        self.assertEqual(enemy_operator.card_id, operator.id)
        enemy_operator.health = 0
        self.engine._resolve_deaths()
        self.assertEqual(self.player.hand, [operator.id, filler.id, filler.id, filler.id])
        self.act("play", index=0, target=0)
        own_operator = self.player.board[0]
        self.assertTrue(own_operator.ready)
        own_operator.health = 0
        self.engine._resolve_deaths()
        self.assertEqual(self.enemy.hand, [filler.id, filler.id])

    def test_verr_minh_selects_passives_from_the_starting_deck(self):
        verr_minh = card("JAIL_800", "MINION", "Début de partie : si votre deck ne contient aucun autre serviteur, "
                         "vous obtenez le pouvoir héroïque de Verr. S’il ne contient aucun sort, "
                         "vous obtenez celui de Minh !", 6, 7)
        spell = card("verr_spell", "SPELL", "Vous gagnez 1 point d’armure.")
        minion = card("minh_minion", "MINION", "Cri de guerre : vous piochez une carte.", 3, 4)
        minion.cost = 3
        self.solo_engine([verr_minh, spell, minion], hero="SHAMAN")
        for contents, expected in (
            ([verr_minh.id, spell.id], ("JAIL_800hp1",)),
            ([verr_minh.id, minion.id], ("JAIL_800hp2",)),
            ([verr_minh.id, spell.id, minion.id], ()),
            ([verr_minh.id], ("JAIL_800hp1", "JAIL_800hp2")),
        ):
            self.player.deck = contents
            self.engine._apply_opening_deck_effects(self.player)
            self.assertEqual(self.player.passive_powers, expected)

        self.player.hand = [minion.id, minion.id]
        self.player.deck = [spell.id] * 5
        self.player.turns_finished = 1
        self.assertEqual(self.engine.visible_to(0)["players"][0]["hand_costs"], [3, 3])
        self.player.turns_finished = 2
        self.assertEqual(self.engine.visible_to(0)["players"][0]["hand_costs"], [1, 1])
        with self.assertRaises(ValueError):
            self.act("power")
        self.player.minions_played = 3
        self.act("play", index=0)
        self.assertEqual(self.player.hand, [minion.id, spell.id])
        self.assertEqual(self.engine.visible_to(0)["players"][0]["hand_costs"], [3, 1])
        self.act("play", index=0)
        self.assertEqual(self.player.hand, [spell.id] * 3)
        self.assertEqual(self.engine.visible_to(0)["players"][0]["passive_powers"], ["JAIL_800hp1", "JAIL_800hp2"])

    def test_nethrek_checks_the_original_deck_and_caps_mana_after_its_owners_fifth_turn(self):
        chef = card("JAIL_860", "MINION", "Début de partie : si votre deck ne contient que des cartes coûtant "
                    "(3) cristaux ou moins, fait passer vos cristaux de mana à 10 après cinq tours !", 3, 3)
        chef.cost = 3
        blocker = card("nethrek_blocker", "MINION", "", 4, 4)
        blocker.cost = 4
        self.solo_engine([chef, blocker], hero="DRUID")
        for last in (chef.id, blocker.id):
            with self.subTest(last=last):
                engine = DuelEngine(
                    [("Joueur", (chef.id,) * 29 + (last,)), ("IA", ("damage",) * 30)],
                    random.Random(0), crests=("DRUID", "MAGE"), cards=self.engine.cards, hearthstone=True,
                )
                for seat in (0, 1):
                    engine.apply(seat, {"kind": "mulligan", "indices": [], "revision": engine.revision})
                while engine.players[0].turns_finished < 5:
                    engine.apply(engine.active, {"kind": "end", "revision": engine.revision})
                self.assertEqual(engine.players[0].max_mana, 10 if last == chef.id else 5)
                self.assertLess(engine.players[1].max_mana, 10)

    def test_godfrey_recovers_an_overdrawn_card_without_casting_it(self):
        godfrey = card("JAIL_509", "MINION", "Début de partie : les cartes excédentaires retournent dans "
                       "votre main quand vous avez de la place. Elles coûtent (1) cristaux de moins.", 4, 4)
        self.solo_engine([godfrey], hero="WARLOCK")
        self.player.deck = [godfrey.id, ACORN]
        self.engine._apply_opening_deck_effects(self.player)
        self.player.hand = [COIN] * self.engine.hand_limit
        self.engine._draw(self.player)
        self.assertEqual(self.player.overdrawn_cards, [ACORN])
        self.assertEqual(self.player.board, [])
        self.act("play", index=0)
        returned = self.engine.cards[self.player.hand[-1]]
        self.assertEqual((returned.art_id, returned.cost), (ACORN, 0))
        self.assertEqual(self.player.overdrawn_cards, [])
        self.assertEqual(self.player.board, [])
        self.assertEqual(self.player.deck, [godfrey.id])

    def test_dreadseed_spells_resolve_both_choices_and_wake_at_their_own_pace(self):
        wyvern = card("EDR_820", "SPELL", "Choix des armes : invoque deux graineffrois en sommeil "
                      "ou inflige $2 points de dégâts à l’ensemble des serviteurs.")
        harvest = card("EDR_840", "SPELL", "Vous piochez une carte. Invoque une graineffroi en sommeil aléatoire.")
        other = card("dreadseed_other", "MINION", "", 4, 5)
        self.solo_engine([wyvern, harvest, other], hero="DEMONHUNTER")
        self.player.hand = [harvest.id, wyvern.id, wyvern.id]
        self.player.deck = [other.id] * 4
        rival = self.engine._summon(self.enemy, other.id)
        with patch.object(self.engine.rng, "choice", side_effect=["EDR_840t", "EDR_840t1", "EDR_840t2"]):
            self.act("play", index=0)
            self.act("play", index=0, option=0)
        self.assertEqual(self.player.hand, [wyvern.id, other.id])
        hound, crow, serpent = self.player.board
        self.assertEqual([unit.dormant_remaining for unit in self.player.board], [2, 1, 3])
        self.act("play", index=0, option=1)
        self.assertEqual((hound.health, crow.health, serpent.health, rival.health), (4, 3, 5, 3))
        self.engine._start_turn()
        self.assertEqual((crow.dormant_remaining, hound.dormant_remaining, self.player.bonus_attack), (0, 1, 0))
        self.engine._start_turn()
        self.assertEqual((hound.dormant_remaining, serpent.dormant_remaining, self.player.bonus_attack), (0, 1, 3))
        self.engine._start_turn()
        self.assertEqual((serpent.dormant_remaining, self.player.bonus_attack), (0, 0))
        self.assertEqual(self.engine._keywords(serpent), {"TAUNT", "LIFESTEAL"})

    def test_ultraxion_discounts_every_deathwing_by_the_total_heralds_including_its_own(self):
        ultraxion = card("CATA_497", "MINION", "Cri de guerre : convoque {0}. "
                         "Réduit le coût d’Aile de mort de ({1}) cristal. "
                         "(Effectuez une Convocation pour l’améliorer !)", 6, 7)
        deathwing = card("CATA_190h", "HERO", "Choisissez un Cataclysme.")
        deathwing.cost = 10
        destroyer = card("CS3_036", "MINION", "Cri de guerre : détruit tous les autres serviteurs. "
                         "Vous vous défaussez d’une carte pour chaque serviteur détruit.", 12, 12)
        destroyer.cost = 10
        other = card("ultraxion_other", "MINION", "", 4, 4)
        self.solo_engine([ultraxion, deathwing, destroyer, other], hero="SHAMAN")
        self.player.hand = [ultraxion.id, deathwing.id, destroyer.id, other.id]
        self.player.heralds = 2
        self.act("play", index=0)
        self.assertEqual(self.player.heralds, 3)
        self.assertEqual(self.engine.visible_to(0)["players"][0]["hand_costs"], [7, 7, 1])
        self.assertEqual(self.engine._mana_cost(1, self.engine.cards[deathwing.id]), 10)
        while len(self.player.board) < self.engine.board_limit - 1:
            self.engine._summon(self.player, other.id)
        self.player.hand.insert(0, ultraxion.id)
        self.act("play", index=0)
        self.assertEqual(len(self.player.board), self.engine.board_limit)
        self.assertEqual(self.player.heralds, 4)
        self.assertEqual(self.engine.visible_to(0)["players"][0]["hand_costs"], [3, 3, 1])

    def test_envoy_of_the_end_heralds_the_players_class(self):
        envoy = card("CATA_722", "MINION", "Provocation\nCri de guerre : convoque {0}.", 4, 5)
        expected = {"WARRIOR": "CATA_580t", "DEMONHUNTER": "CATA_525t", "SHAMAN": "CATA_565t",
                    "WARLOCK": "CATA_725t", "DEATHKNIGHT": "CATA_780t", "ROGUE": "CATA_158t"}
        for hero, soldier_id in expected.items():
            with self.subTest(hero=hero):
                self.solo_engine([envoy], hero=hero)
                self.player.hand = [envoy.id]
                self.act("play", index=0)
                soldier = self.player.board[-1]
                self.assertEqual(self.engine.cards[soldier.card_id].art_id, soldier_id)
                self.assertEqual(self.player.heralds, 1)

    def test_rite_of_twilight_always_heralds_but_targets_only_with_combo(self):
        rite = card("CATA_785", "SPELL", "Convoque {0}.\nCombo : inflige $3 points de dégâts.")
        self.solo_engine([rite], hero="ROGUE")
        self.player.hand = [rite.id, rite.id]
        self.assertFalse(self.engine.visible_to(0)["players"][0]["combo_active"])
        self.act("play", index=0)
        self.assertEqual((self.player.heralds, self.enemy.resolve), (1, 30))
        state = self.engine.visible_to(0)
        self.assertTrue(state["players"][0]["combo_active"])
        with self.assertRaises(ValueError):
            self.act("play", index=0)
        self.assertEqual(self.player.heralds, 1)
        self.act("play", index=0, target=HERO_TARGET)
        self.assertEqual((self.player.heralds, self.enemy.resolve), (2, 27))

    def test_sinestra_soldier_replaces_the_fallen_follower_and_discounts_another_class_spell(self):
        follower = card("CATA_158", "MINION", "Camouflage\nRâle d’agonie : convoque {0}.", 4, 1)
        spell = card("sinestra_spell", "SPELL", "Vous gagnez 1 point d’armure.")
        spell.cost = 3
        rogue_spell = card("sinestra_rogue_spell", "SPELL", "Vous gagnez 1 point d’armure.")
        rogue_spell.card_class = "ROGUE"
        ally = card("sinestra_ally", "MINION", "", 4, 4)
        self.solo_engine([follower, spell, rogue_spell, ally], hero="ROGUE")
        self.engine.summon_pools[CLASS_SPELL_POOL] = (spell.id, rogue_spell.id)
        source = self.engine._summon(self.player, follower.id)
        neighbor = self.engine._summon(self.player, ally.id)
        self.player.hand = []
        self.player.heralds = 2
        self.assertTrue(source.stealth)
        source.health = 0
        self.engine._resolve_deaths()
        soldier, right = self.player.board
        self.assertIs(right, neighbor)
        self.assertEqual(self.engine.cards[soldier.card_id].art_id, "CATA_158t")
        generated, = self.player.hand
        self.assertEqual((self.engine.cards[generated].art_id, self.engine.cards[generated].cost), (spell.id, 1))

    def test_onyxia_soldier_generates_the_right_cost_and_charges_health_for_one_turn(self):
        technician = card("CATA_780", "MINION", "Vol de vie\nCri de guerre : convoque {0}.", 3, 5)
        cheap = card("onyxia_cheap", "MINION", "", 2, 2)
        cheap.cost = 2
        expensive = card("onyxia_expensive", "MINION", "", 4, 4)
        expensive.cost = 4
        self.solo_engine([technician, cheap, expensive], hero="DEATHKNIGHT")
        self.engine.summon_pools.update({2: (cheap.id,), 4: (expensive.id,)})
        self.player.hand = [technician.id, technician.id]
        self.player.heralds = 1
        self.act("play", index=0)
        soldier = self.player.board[-1]
        self.assertEqual(self.engine.cards[soldier.card_id].minion_types, {"DRAGON", "UNDEAD"})
        self.assertEqual((soldier.attack, soldier.health), (1, 1))
        self.assertEqual(self.engine.visible_to(0)["players"][0]["hand_resources"], ["mana", "health"])
        energy = self.player.energy
        self.act("play", index=1)
        self.assertEqual((self.player.resolve, self.player.energy), (28, energy))

        self.act("play", index=0)
        soldier = self.player.board[-1]
        self.assertEqual((soldier.attack, soldier.health), (2, 2))
        self.assertEqual(self.engine.visible_to(0)["players"][0]["hand_costs"], [4])
        self.assertEqual(self.engine.visible_to(0)["players"][0]["hand_resources"], ["health"])
        self.engine._start_turn()
        self.assertEqual(self.engine.visible_to(0)["players"][0]["hand_resources"][0], "mana")

    def test_shadowsworn_disciple_places_chogalls_soldier_next_to_it_and_heals_on_death(self):
        disciple = card("CATA_725", "MINION", "Cri de guerre : convoque {0}.\n"
                        "Râle d’agonie : rend #3 PV à votre héros ou héroïne.", 2, 1)
        victim = card("chogall_victim", "MINION", "", 4, 5)
        self.solo_engine([disciple, victim], hero="WARLOCK")
        self.player.resolve = 21
        self.player.heralds = 2
        eaten = self.engine._summon(self.player, victim.id)
        self.player.hand = [disciple.id]
        self.act("play", index=0, position=0)
        summoned_disciple, soldier, neighbor = self.player.board
        self.assertIs(neighbor, eaten)
        self.assertEqual(self.engine.cards[soldier.card_id].art_id, "CATA_725t")
        self.assertEqual((soldier.attack, soldier.health), (2, 2))
        self.act("end")
        self.assertEqual(len(self.player.board), 2)
        self.assertEqual((soldier.attack, soldier.health), (6, 6))
        summoned_disciple.health = 0
        self.engine._resolve_deaths()
        self.assertEqual(self.player.resolve, 24)

    def test_skywall_sentinel_uses_herald_level_before_summoning_and_grants_an_adjacent_aura(self):
        sentinel = card("CATA_565", "MINION", "Provocation\nCri de guerre : convoque {0}.", 0, 2)
        sentinel.minion_types = ("ELEMENTAL",)
        self.solo_engine([sentinel], hero="SHAMAN")
        self.player.hand = [sentinel.id] * 3
        self.act("play", index=0)
        self.act("play", index=0)
        self.assertEqual(self.player.heralds, 2)
        self.assertEqual([(unit.attack, unit.health) for unit in self.player.board[1::2]], [(1, 2), (1, 2)])
        self.act("play", index=0)
        _, _, _, second, adjacent, upgraded = self.player.board
        self.assertEqual((upgraded.attack, upgraded.health, self.player.heralds), (2, 4, 3))
        self.assertEqual(self.engine._unit_attack(0, adjacent), 3)
        self.engine._silence(second)
        self.assertEqual(self.engine._unit_attack(0, adjacent), 2)
        self.engine._silence(adjacent)
        self.assertEqual(self.engine._unit_attack(0, adjacent), 2)
        upgraded.health = 0
        self.engine._resolve_deaths()
        self.assertEqual(self.engine._unit_attack(0, adjacent), 0)

    def test_opu_casts_fan_of_knives_for_battlecry_combo_and_deathrattle(self):
        opu = card("TLC_522", "MINION",
                   "Camouflage\nCri de guerre, Combo et Râle d’agonie : lance Éventail de couteaux.", 4, 4)
        victim = card("opu_victim", "MINION", "", 4, 10)
        caster = card("opu_caster", "MINION", "Dégâts des sorts : +1", 1, 2)
        self.solo_engine([opu, victim, caster], hero="ROGUE")
        self.engine._summon(self.player, caster.id)
        enemy = self.engine._summon(self.enemy, victim.id)
        self.player.deck = [victim.id] * 4
        self.player.hand = [COIN, opu.id]
        self.act("play", index=0)
        self.act("play", index=0)
        self.assertEqual((enemy.health, self.player.hand), (6, [victim.id] * 2))
        opu_unit = self.player.board[-1]
        self.assertTrue(opu_unit.stealth)
        opu_unit.health = 0
        self.engine._resolve_deaths()
        self.assertEqual((enemy.health, self.player.hand), (4, [victim.id] * 3))

    def test_briarspawn_drake_forces_combat_and_sends_only_excess_damage_to_the_hero(self):
        drake = card("EDR_453", "MINION", "À la fin de votre tour, attaque un serviteur adverse aléatoire "
                     "(tout surplus de dégâts frappe le héros ou l’héroïne adverse).", 12, 7)
        victim = card("briarspawn_victim", "MINION", "", 3, 5)
        self.solo_engine([drake, victim], hero="HUNTER")
        source = self.engine._summon(self.player, drake.id)
        rival = self.engine._summon(self.enemy, victim.id)
        rival.shield = True
        self.engine._end_turn(0)
        self.assertEqual((rival.health, source.health, self.enemy.resolve), (5, 4, 30))
        self.engine._end_turn(0)
        self.assertEqual((rival.health, source.health, self.enemy.resolve), (-7, 1, 23))

    def test_ominous_roar_discounts_only_the_next_beast_and_expires_at_turn_change(self):
        roar = card("TLC_823", "SPELL", "Inflige $3 points de dégâts à un serviteur. La prochaine Bête "
                    "que vous jouez pendant ce tour coûte (2) |4(cristal,cristaux) de moins.")
        beast = card("roar_beast", "MINION", "", 4, 5)
        beast.cost = 4
        beast.minion_types = ("BEAST",)
        other = card("roar_other", "MINION", "", 1, 1)
        self.solo_engine([roar, beast, other], hero="HUNTER")
        self.player.hand = [roar.id, other.id, beast.id, roar.id]
        self.engine._summon(self.enemy, beast.id)
        self.engine._summon(self.enemy, beast.id)
        self.act("play", index=0, target=0)
        self.assertEqual(self.enemy.board[0].health, 2)
        self.assertEqual(self.engine.visible_to(0)["players"][0]["hand_costs"], [1, 2, 1])
        self.act("play", index=0)
        self.act("play", index=0)
        self.assertEqual(self.player.energy, 6)
        self.act("play", index=0, target=1)
        self.assertEqual(self.engine._mana_cost(0, self.engine.cards[beast.id]), 2)
        self.engine._start_turn()
        self.assertEqual(self.engine._mana_cost(0, self.engine.cards[beast.id]), 4)

    def test_ravasaur_matriarch_only_targets_after_a_matching_previous_turn(self):
        matriarch = card("TLC_825", "MINION", "Parenté : inflige des dégâts à un serviteur adverse "
                         "d’un montant égal à l’ATQ de ce serviteur.", 4, 3)
        matriarch.minion_types = ("BEAST",)
        beast = card("kindred_beast", "MINION", "", 1, 1)
        beast.minion_types = ("BEAST",)
        rival = card("kindred_rival", "MINION", "Insaisissable", 2, 5)
        rival.mechanics = ["ELUSIVE"]
        self.solo_engine([matriarch, beast, rival], hero="HUNTER")
        self.player.hand = [beast.id, matriarch.id]
        self.engine._summon(self.enemy, rival.id)
        self.act("play", index=0)
        state = self.engine.visible_to(0)
        self.assertEqual(state["players"][0]["hand_battlecry_targets"], [""])
        self.assertIsNone(choose_action(state, self.engine.cards)["target"])
        self.act("play", index=0, position=0)
        self.assertEqual(self.enemy.board[0].health, 5)
        self.assertEqual(self.player.board[0].card_id, matriarch.id)

        self.engine._start_turn()
        self.player.hand = [matriarch.id]
        state = self.engine.visible_to(0)
        self.assertEqual(state["players"][0]["hand_battlecry_targets"], ["enemy_unit"])
        with self.assertRaises(ValueError):
            self.act("play", index=0)
        action = choose_action(state, self.engine.cards)
        self.assertEqual((action["kind"], action["target"]), ("play", 0))
        self.engine.apply(0, action)
        self.assertEqual(self.enemy.board[0].health, 1)

    def test_dream_raptor_grants_a_bonus_to_the_minion_played_from_hand(self):
        raptor = card("EDR_849", "MINION",
                      "Une fois que vous avez joué un serviteur, lui confère un effet bonus aléatoire.", 1, 3)
        ally = card("raptor_ally", "MINION", "", 2, 2)
        self.solo_engine([raptor, ally], hero="DRUID")
        self.player.hand = [raptor.id, ally.id]
        self.act("play", index=0)
        summoned = self.engine._summon(self.player, ally.id)
        self.act("play", index=0)
        source, _, played = self.player.board
        self.assertFalse(source.granted_keywords)
        self.assertFalse(summoned.granted_keywords)
        self.assertEqual(len(played.granted_keywords), 1)

    def test_frontline_minion_grows_for_each_enemy_death_only_during_its_turn(self):
        frontline = card("BE_996", "MINION", "Une fois qu’un serviteur adverse meurt pendant votre tour, "
                         "gagne +2/+2 et un effet bonus aléatoire.", 3, 3)
        victim = card("frontline_victim", "MINION", "", 1, 1)
        self.solo_engine([frontline, victim], hero="ROGUE")
        source = self.engine._summon(self.player, frontline.id)
        self.engine._summon(self.player, victim.id).health = 0
        self.engine._summon(self.enemy, victim.id).health = 0
        self.engine._summon(self.enemy, victim.id).health = 0
        self.engine._resolve_deaths()
        self.assertEqual((source.attack, source.health, len(source.granted_keywords)), (7, 7, 2))
        self.engine.active = 1
        self.engine._summon(self.enemy, victim.id).health = 0
        self.engine._resolve_deaths()
        self.assertEqual((source.attack, source.health, len(source.granted_keywords)), (7, 7, 2))

    def test_ebb_and_flow_only_grants_armor_if_the_copy_was_held_when_playing_a_minion(self):
        ebb = card("TIME_702", "SPELL", "Inflige $3 points de dégâts. Si vous avez joué un serviteur "
                   "avec cette carte en main, vous gagnez 5 points d’armure.")
        minion = card("ebb_minion", "MINION", "", 2, 2)
        self.solo_engine([ebb, minion], hero="DRUID")
        self.player.hand = [minion.id, ebb.id]
        self.act("play", index=0)
        self.player.hand.append(ebb.id)
        self.act("play", index=1, target=HERO_TARGET)
        self.assertEqual(self.player.armor, 0)
        self.engine._start_turn()
        self.act("play", index=0, target=HERO_TARGET)
        self.assertEqual((self.player.armor, self.enemy.resolve), (5, 24))

    def test_infestation_gives_stingers_that_damage_and_summon_a_rush_beast(self):
        infestation = card("TLC_902", "SPELL", "Vous obtenez deux dards gorishi coûtant 1 cristal. "
                           "Chacun inflige $2 points de dégâts et invoque une larve 2/1 avec Ruée.")
        self.solo_engine([infestation], hero="DEMONHUNTER")
        self.player.hand = [infestation.id]
        self.act("play", index=0)
        self.assertEqual(self.player.hand, ["TLC_630t", "TLC_630t"])
        self.act("play", index=0, target=HERO_TARGET)
        grub, = self.player.board
        self.assertEqual((grub.card_id, grub.attack, grub.health, grub.ready), ("TLC_903t", 2, 1, True))
        self.assertEqual(self.engine.cards[grub.card_id].minion_types, {"BEAST"})
        self.assertEqual(self.enemy.resolve, 28)

    def test_netherspite_historian_requires_another_dragon_and_discovers_for_the_hero_class(self):
        historian = card("CORE_KAR_062", "MINION",
                         "Cri de guerre : découvre un Dragon si vous en avez déjà un en main.", 1, 3)
        dragon = card("historian_dragon", "MINION", "", 4, 4)
        dragon.minion_types = ("DRAGON",)
        off_class = card("historian_off_class", "MINION", "", 5, 5)
        off_class.card_class = "WARRIOR"
        off_class.minion_types = ("DRAGON",)
        self.solo_engine([historian, dragon, off_class])
        self.engine.summon_pools[("discover_dragon", 0)] = (dragon.id, off_class.id)
        self.player.hand = [historian.id]
        self.act("play", index=0)
        self.assertIsNone(self.engine.choice)
        self.player.hand = [historian.id, dragon.id]
        self.act("play", index=0)
        self.assertEqual(self.engine.choice.offered_cards, (dragon.id,))
        self.act("choose", index=0)
        self.assertEqual(self.player.hand, [dragon.id, dragon.id])

    def test_sly_coyote_counts_enemy_hero_damage_events_including_armor(self):
        coyote = card("TIME_047", "MINION", "Camouflage\nCoûte (1) cristaux de moins pour chaque fois où "
                      "le héros ou l’héroïne adverse a subi des dégâts pendant ce tour.", 3, 3)
        coyote.cost = 5
        self.solo_engine([coyote])
        self.enemy.armor = 9
        self.engine._damage_hero(self.enemy, 4)
        self.engine._damage_hero(self.enemy, 1)
        self.engine._damage_hero(self.player, 1)
        self.engine._damage_hero(self.enemy, 0)
        self.assertEqual(self.engine._mana_cost(0, self.engine.cards[coyote.id]), 3)
        self.engine._start_turn()
        self.assertEqual(self.engine._mana_cost(0, self.engine.cards[coyote.id]), 5)

    def test_ruckus_becomes_free_after_discovering_until_the_turn_ends(self):
        ruckus = card("TLC_365", "SPELL", "Inflige $3 points de dégâts à un serviteur.\n"
                      "Coûte (0) |4(cristal,cristaux) si vous avez découvert une carte\npendant ce tour.")
        ruckus.cost = 3
        target = card("ruckus_target", "MINION", "", 4, 4)
        self.solo_engine([ruckus, target])
        duel_card = self.engine.cards[ruckus.id]
        self.player.deck = [target.id]
        self.engine._offer_deck_discovery(0)
        self.assertEqual(self.engine._mana_cost(0, duel_card), 3)
        self.act("choose", index=0)
        self.player.hand = [ruckus.id]
        self.engine._summon(self.enemy, target.id)
        self.player.energy = 0
        self.act("play", index=0, target=0)
        self.assertEqual(self.enemy.board[0].health, 1)
        self.engine._start_turn()
        self.assertEqual(self.engine._mana_cost(0, duel_card), 3)

    def test_sindragosa_summons_champions_that_generate_legendaries_on_death(self):
        dragon = card("CORE_ICC_838", "MINION", "Cri de guerre : invoque deux champions gelés 0/1.", 8, 8)
        reward = card("champion_reward", "MINION", "", 4, 4)
        reward.rarity = "LEGENDARY"
        self.solo_engine([dragon, reward])
        self.engine.summon_pools[LEGENDARY_MINION_POOL] = (reward.id,)
        self.assertEqual(self.engine.cards[dragon.id].battlecry.summon_pool, LEGENDARY_MINION_POOL)
        self.player.hand = [dragon.id]
        self.act("play", index=0)
        champions = [unit for unit in self.player.board if unit.card_id == "ICC_838t"]
        self.assertEqual([(unit.attack, unit.health) for unit in champions], [(0, 1), (0, 1)])
        self.assertEqual(self.player.hand, [])
        for champion in champions:
            champion.health = 0
        self.engine._resolve_deaths()
        self.assertEqual(self.player.hand, [reward.id, reward.id])

    def test_topior_summons_whelps_for_nature_spells_after_leaving_the_board(self):
        dragon = card("CORE_REV_314", "MINION", "Cri de guerre : pendant le reste de la partie, "
                      "invoque un dragonnet 3/3 avec Ruée chaque fois que vous lancez un sort de nature.", 5, 5)
        nature = card("topior_nature", "SPELL", "Vous gagnez 1 point d’armure.")
        nature.spell_school = "NATURE"
        shadow = card("topior_shadow", "SPELL", "Vous gagnez 1 point d’armure.")
        shadow.spell_school = "SHADOW"
        self.solo_engine([dragon, nature, shadow], hero="DRUID")
        self.player.hand = [dragon.id, shadow.id, nature.id]
        self.act("play", index=0)
        self.player.board[0].health = 0
        self.engine._resolve_deaths()
        self.act("play", index=0)
        self.assertEqual(self.player.board, [])
        self.act("play", index=0)
        whelp, = self.player.board
        self.assertEqual((whelp.card_id, whelp.attack, whelp.health, whelp.ready), ("REV_314t", 3, 3, True))

    def test_ysondre_counts_real_deaths_before_resolving_her_deathrattle(self):
        ysondre = card("EDR_465", "MINION", "Provocation\nRâle d’agonie : "
                       "invoque un Dragon aléatoire pour chaque fois qu’Ysondre est morte pendant cette partie.", 8, 5)
        dragon = card("ysondre_reward", "MINION", "", 4, 4)
        self.solo_engine([ysondre, dragon], hero="WARRIOR")
        self.engine.summon_pools[("dragon", 0)] = (dragon.id,)
        source = self.engine._summon(self.player, ysondre.id)
        self.engine._trigger_deathrattle(0, source)
        self.assertEqual(len(self.player.board), 1)
        source.health = 0
        self.engine._resolve_deaths()
        self.assertEqual(len(self.player.board), 1)
        self.engine._summon(self.player, ysondre.id).health = 0
        self.engine._resolve_deaths()
        self.assertEqual([unit.card_id for unit in self.player.board], [dragon.id] * 3)

    def test_deathwing_destroyer_discards_for_each_other_minion_destroyed(self):
        dragon = card("CS3_036", "MINION", "Cri de guerre : détruit tous les autres serviteurs. "
                      "Vous vous défaussez d’une carte pour chaque serviteur détruit.", 12, 12)
        victim = card("destroyer_victim", "MINION", "", 4, 4)
        self.solo_engine([dragon, victim])
        self.player.hand = [dragon.id] + [victim.id] * 4
        self.engine._summon(self.player, victim.id)
        self.engine._summon(self.enemy, victim.id)
        dormant = self.engine._summon(self.enemy, victim.id)
        dormant.dormant_remaining = 1
        self.act("play", index=0)
        self.assertEqual(self.player.hand, [victim.id] * 2)
        self.assertEqual(self.player.discarded, [victim.id] * 2)
        self.assertEqual([unit.card_id for unit in self.player.board], [dragon.id])
        self.assertEqual(self.enemy.board, [dormant])

    def test_hooktail_gives_the_chest_to_the_opponent_and_its_coins_to_the_other_player(self):
        dragon = card("TIME_713", "MINION", "Cri de guerre : invoque un coffre 0/8 pour votre adversaire. "
                      "Il est REMPLI de cartes La pièce !", 4, 6)
        filler = card("chest_hand_filler", "MINION", "", 4, 4)
        self.solo_engine([dragon, filler], hero="ROGUE")
        self.player.hand = [dragon.id, filler.id]
        self.act("play", index=0)
        chest, = self.enemy.board
        self.assertEqual((chest.card_id, chest.attack, chest.health), ("TIME_713t", 0, 8))
        enemy_hand = self.enemy.hand.copy()
        chest.health = 0
        self.engine._resolve_deaths()
        self.assertEqual(self.player.hand, [filler.id] + [COIN] * (self.engine.hand_limit - 1))
        self.assertEqual(self.enemy.hand, enemy_hand)

    def test_previous_turn_destruction_distinguishes_played_from_summoned_minions(self):
        dragon = card("TIME_714", "MINION",
                      "Cri de guerre : détruit chaque serviteur que votre adversaire a joué au tour précédent.", 6, 6)
        victim = card("previous_turn_minion", "MINION", "", 4, 4)
        self.solo_engine([dragon, victim], hero="ROGUE")
        self.player.hand = [dragon.id]
        self.act("end")
        self.enemy.hand = [victim.id]
        self.act("play", index=0)
        summoned = self.engine._summon(self.enemy, victim.id)
        self.act("end")
        self.act("play", index=0)
        self.assertEqual(len(self.enemy.board), 1)
        self.assertIs(self.enemy.board[0], summoned)

    def test_eternus_can_take_a_wounded_minion_but_rejects_excess_health(self):
        dragon = card("TIME_435", "MINION", "Cri de guerre : prend le contrôle d’un serviteur adverse "
                      "ayant un montant de PV égal ou inférieur aux PV de ce serviteur.", 4, 5)
        victim = card("eternus_target", "MINION", "", 4, 8)
        self.solo_engine([dragon, victim], hero="PRIEST")
        self.player.hand = [dragon.id]
        large = self.engine._summon(self.enemy, victim.id)
        wounded = self.engine._summon(self.enemy, victim.id)
        wounded.health = 5
        with self.assertRaises(ValueError):
            self.act("play", index=0, target=0)
        self.assertEqual(self.player.hand, [dragon.id])
        self.act("play", index=0, target=1)
        self.assertEqual(self.enemy.board, [large])
        self.assertIs(self.player.board[1], wounded)
        self.assertEqual(wounded.health, 5)

    def test_chronikar_grants_attack_on_three_of_its_controllers_turns(self):
        dragon = card("END_006", "MINION", "Cri de guerre : donne +3 ATQ à votre héros ou héroïne pendant "
                      "ce tour, au prochain tour et au tour d’après.", 4, 4)
        self.solo_engine([dragon])
        self.player.hand = [dragon.id]
        self.act("play", index=0)
        self.assertEqual(self.player.bonus_attack, 3)
        for expected in (3, 3, 0):
            self.act("end")
            self.assertEqual(self.player.bonus_attack, 0)
            self.assertEqual(self.enemy.bonus_attack, 0)
            self.act("end")
            self.assertEqual(self.player.bonus_attack, expected)

    def test_chronogor_draws_to_both_hands_from_only_its_controllers_deck(self):
        dragon = card("TIME_032", "MINION", "Cri de guerre : vous piochez vos 2 cartes au coût le plus élevé. "
                      "Votre adversaire pioche vos 2 cartes au coût le plus bas.", 6, 7)
        cards = [card(f"chronogor_draw_{cost}", "MINION", "", 1, 1) for cost in range(1, 6)]
        for cost, entry in enumerate(cards, start=1):
            entry.cost = cost
        self.solo_engine([dragon, *cards], hero="WARLOCK")
        self.player.hand = [dragon.id]
        self.player.deck = [entry.id for entry in cards]
        self.enemy.hand.clear()
        opponent_deck = self.enemy.deck.copy()
        self.act("play", index=0)
        self.assertEqual(self.player.hand, [cards[4].id, cards[3].id])
        self.assertEqual(self.enemy.hand, [cards[0].id, cards[1].id])
        self.assertEqual(self.player.deck, [cards[2].id])
        self.assertEqual(self.enemy.deck, opponent_deck)

    def test_onyxia_fills_her_own_board_at_the_end_of_either_turn(self):
        onyxia = card("CS3_032", "MINION", "À la fin de chaque tour, remplit votre plateau de dragonnets 1/1.", 8, 8)
        self.solo_engine([onyxia])
        dragon = self.engine._summon(self.enemy, onyxia.id)
        self.act("end")
        self.assertEqual(len(self.enemy.board), self.engine.board_limit)
        self.assertEqual(self.player.board, [])
        self.enemy.board[:] = [dragon]
        self.act("end")
        self.assertEqual(len(self.enemy.board), self.engine.board_limit)
        for whelp in self.enemy.board[1:]:
            self.assertEqual((whelp.attack, whelp.health), (1, 1))
            self.assertEqual(self.engine.cards[whelp.card_id].minion_types, {"DRAGON"})

    def test_alexstrasza_sets_remaining_health_without_consuming_armor(self):
        dragon = card("CORE_VAN_EX1_561", "MINION", "Cri de guerre : fixe à 15 les points de vie "
                      "restants d’un héros ou d’une héroïne.", 8, 8)
        body = card("alexstrasza_invalid_target", "MINION", "", 4, 4)
        self.solo_engine([dragon, body])
        self.player.hand = [dragon.id]
        self.enemy.armor = 9
        self.enemy.board = [Unit(body.id, 4, 4)]
        with self.assertRaises(ValueError):
            self.act("play", index=0, target=0)
        self.act("play", index=0, target=HERO_TARGET)
        self.assertEqual((self.enemy.resolve, self.enemy.armor), (15, 9))

    def test_spellweaver_draws_spells_until_full_and_leaves_minions_in_deck(self):
        dragon = card("CS3_034", "MINION", "Cri de guerre : vous piochez des sorts jusqu’à ce que votre main soit pleine.", 4, 12)
        spell = card("spellweaver_spell", "SPELL", "Vous gagnez 1 point d’armure.")
        filler = card("spellweaver_minion", "MINION", "", 1, 1)
        self.solo_engine([dragon, spell, filler])
        self.player.hand = [dragon.id] + [filler.id] * 8
        self.player.deck = [spell.id, filler.id, spell.id, filler.id, spell.id]
        self.act("play", index=0)
        self.assertEqual(self.player.hand, [filler.id] * 8 + [spell.id] * 2)
        self.assertEqual(self.player.deck.count(spell.id), 1)
        self.assertEqual(self.player.deck.count(filler.id), 2)

    def test_deathwing_uses_all_four_cataclysms_after_four_heralds(self):
        hero = card("CATA_190h", "HERO", "Cri de guerre : choisissez un Cataclysme à déclencher !")
        hero.cost = 10
        dragon = card("deathwing_legendary_dragon", "MINION", "", 4, 5)
        dragon.rarity, dragon.minion_types = "LEGENDARY", ("DRAGON",)
        weapon = card("deathwing_held_weapon", "WEAPON", attack=2, health=2)
        self.solo_engine([hero, dragon, weapon], hero="SHAMAN")
        self.engine.summon_pools[("legendary_dragon", 0)] = (dragon.id,)
        self.engine._equip_weapon(0, weapon.id)
        self.player.heralds = 4
        self.player.hand = [hero.id]
        self.player.resolve = 16
        self.enemy.board = [Unit(dragon.id, 4, 7), Unit(dragon.id, 4, 4)]
        before = len(self.player.deck)
        self.act("play", index=0)
        for key in ("CATA_190t11", "CATA_190t12", "CATA_190t10", "CATA_190t13"):
            choices = self.engine.visible_to(0)["choices"]
            self.act("choose", index=choices.index(key))
        self.assertEqual(self.enemy.board, [])
        self.assertEqual(self.player.board[0].card_id, "CATA_190t14")
        self.assertEqual(len(self.player.deck), before + 5)
        self.assertEqual((self.player.crest, self.player.resolve, self.player.armor), ("SHAMAN", 16, 12))
        self.assertEqual(self.player.weapon_card, weapon.id)
        self.player.energy = 2
        self.act("power")
        self.assertEqual(self.engine.visible_to(0)["players"][0]["hero_attack"], 7)

    def test_morchie_discovery_then_keeps_both_rewind_results_with_deaths_between_them(self):
        morchie = card("END_036", "MINION", "Vos Rembobinages conservent les DEUX résultats possibles. "
                       "Cri de guerre : découvre une carte avec Rembobinage de n’importe quelle classe.", 3, 6)
        spell = card("TIME_433", "SPELL",
                     "Rembobinage\nRéduit au Silence un serviteur adverse aléatoire et le détruit.")
        spell.card_class = "PRIEST"
        victim = card("morchie_target", "MINION", "", 4, 5)
        self.solo_engine([morchie, spell, victim], hero="ROGUE")
        self.engine.summon_pools[REWIND_POOL] = (spell.id,)
        self.player.hand = [morchie.id]
        self.act("play", index=0)
        self.act("choose", index=0)
        self.enemy.board = [Unit(victim.id, 4, 5), Unit(victim.id, 4, 5)]
        self.act("play", index=0)
        self.assertEqual(self.enemy.board, [])
        self.assertEqual(self.enemy.friendly_deaths, 2)
        self.assertEqual(self.player.energy, 8)
        self.assertEqual(self.player.cards_played, 2)
        self.assertFalse(self.engine.visible_to(0)["rewind_available"])

    def test_storm_the_gates_requires_three_plays_and_builds_a_discounted_zombeast(self):
        quest = card("TLC_EVENT_400", "SPELL", "Quête annexe : jouer 3 Morts-vivants ou Bêtes. "
                     "Récompense : crée une bête zombifiée personnalisée. Elle coûte (3) cristaux de moins.")
        first = card("zombeast_text", "MINION", "Râle d’agonie : vous piochez une carte.", 3, 2)
        first.cost, first.minion_types = 3, ("BEAST",)
        second = card("zombeast_keyword", "MINION", "Provocation", 1, 4)
        second.cost, second.minion_types, second.mechanics = 2, ("BEAST",), ["TAUNT"]
        self.solo_engine([quest, first, second], hero="HUNTER")
        self.engine.summon_pools[ZOMBEAST_TEXT_POOL] = (first.id,)
        self.engine.summon_pools[ZOMBEAST_KEYWORD_POOL] = (second.id,)
        self.player.hand = [quest.id, second.id, second.id, second.id]
        self.act("play", index=0)
        self.engine._summon(self.player, first.id)
        self.assertEqual(self.player.storm_gates_remaining, 3)
        for _ in range(3):
            self.act("play", index=0)
        self.assertEqual(self.engine.visible_to(0)["choices"], [first.id])
        self.act("choose", index=0)
        self.assertEqual(self.engine.visible_to(0)["choices"], [second.id])
        self.act("choose", index=0)
        result = self.engine.cards[self.player.hand[0]]
        self.assertEqual((result.attack, result.health, result.cost), (4, 6, 2))
        self.assertEqual(result.minion_types, {"BEAST", "UNDEAD"})
        self.assertTrue(result.deathrattle and result.guard)

    def test_watfin_rewards_the_modified_discovery_and_preserves_its_variant(self):
        watfin = card("JAIL_EVENT_100", "MINION",
                      "Cri de guerre : découvre un serviteur. Choisissez le bon suspect pour obtenir +1/+1.", 3, 2)
        suspects = [card(f"watfin_candidate_{index}", "MINION", "", 2, 2) for index in range(3)]
        for candidate in suspects:
            candidate.card_class = "NEUTRAL"
        self.solo_engine([watfin, *suspects], hero="PRIEST")
        self.engine.summon_pools[WATFIN_DISCOVERY_POOL] = tuple(candidate.id for candidate in suspects)
        self.player.hand = [watfin.id]
        self.act("play", index=0)
        choices = self.engine.visible_to(0)["choices"]
        self.assertEqual(len(choices), 3)
        modified, = [index for index, key in enumerate(choices) if self.engine.cards[key].art_id]
        self.act("choose", index=modified)
        self.assertEqual(self.player.hand, [choices[modified]])
        self.assertEqual((self.player.board[0].attack, self.player.board[0].health), (4, 3))

    def test_defile_recalculates_spell_damage_between_death_waves(self):
        defile = card("CORE_ICC_041", "SPELL", "Inflige 1 point de dégâts à tous les serviteurs. "
                      "Si l’un d’eux meurt, relance ce sort.")
        caster = card("defile_caster", "MINION", "Dégâts des sorts : +1", 1, 2)
        victim = card("defile_victim", "MINION", "", 4, 4)
        self.solo_engine([defile, caster, victim], hero="WARLOCK")
        self.engine._summon(self.player, caster.id)
        remaining = self.engine._summon(self.enemy, victim.id)
        self.player.hand = [defile.id]
        self.act("play", index=0)
        self.assertEqual(self.player.board, [])
        self.assertEqual((remaining.health, self.player.cards_played), (1, 1))

    def test_temporary_draw_discards_only_its_unplayed_cards_at_end_of_turn(self):
        study = card("CORE_BOT_568", "SPELL", "Vous piochez 3 cartes. Elles sont temporaires.")
        recruit = card("temporary_draw_recruit", "MINION", "", 1, 1)
        self.solo_engine([study, recruit], hero="WARLOCK")
        self.player.deck = [recruit.id] * 4
        self.player.hand = [study.id, recruit.id]
        self.act("play", index=0)
        drawn = self.player.hand[1:]
        self.assertEqual(len(drawn), 3)
        self.assertTrue(all(self.engine.cards[key].temporary for key in drawn))
        self.act("play", index=1)
        self.act("end")
        self.assertEqual(self.player.hand, [recruit.id])
        self.assertEqual(self.player.discarded, drawn[1:])

    def test_instant_multiverse_respects_remaining_slots_and_overloads_only_once(self):
        multiverse = card("TIME_014", "SPELL", "Rembobinage\nInvoque des serviteurs aléatoires valant "
                          "un total de 12 cristaux de mana.\nSurcharge : (3)")
        small = card("multiverse_small", "MINION", "", 1, 1)
        giant = card("multiverse_giant", "MINION", "", 12, 12)
        giant.cost = 12
        self.solo_engine([multiverse, small, giant], hero="SHAMAN")
        self.engine.summon_pools[("minion_budget", 12)] = (small.id, giant.id)
        self.player.hand = [multiverse.id]
        for _ in range(self.engine.board_limit - 1):
            self.engine._summon(self.player, small.id)
        self.act("play", index=0)
        self.assertEqual(self.player.board[-1].card_id, giant.id)
        self.act("rewind")
        player = self.engine.players[0]
        self.assertEqual(len(player.board), self.engine.board_limit)
        self.assertEqual(player.board[-1].card_id, giant.id)
        self.assertEqual(player.overload_next, 3)

    def test_raptor_herald_kindred_discounts_a_beast_from_the_catalog(self):
        herald = card("CORE_EDR_004_2026", "MINION",
                      "Rembobinage\nCri de guerre : découvre une Bête avec un Sombre don.\n"
                      "Parenté : elle coûte (1) cristaux de moins.", 4, 2)
        beast = card("raptor_catalog_beast", "MINION", "", 1, 4)
        beast.card_class, beast.cost, beast.minion_types = "NEUTRAL", 4, ("BEAST",)
        self.solo_engine([herald, beast], hero="PRIEST")
        self.engine.summon_pools[BEAST_DISCOVERY_POOL] = (beast.id,)
        self.player.previous_minion_types.add("BEAST")
        self.player.hand = [herald.id]
        self.act("play", index=0)
        option, = self.engine.visible_to(0)["choices"]
        offered = self.engine.cards[option]
        self.assertEqual((offered.art_id, offered.cost), (beast.id, 3))
        self.assertTrue(offered.dark_gift_label)
        before = self.player.deck.copy()
        self.act("choose", index=0)
        self.assertIn(option, self.player.hand + self.player.deck)
        self.assertEqual([key for key in self.player.deck if key != option], before)
        self.assertTrue(self.engine.visible_to(0)["rewind_available"])

    def test_sands_of_time_replaces_first_discovery_with_a_spell_from_the_players_class(self):
        sands = card("TIME_EVENT_999", "SPELL", "Rembobinage\nDécouvre un sort de n’importe quelle classe. "
                     "(Ou de votre propre classe une fois que vous avez rembobiné !)")
        priest = card("sands_priest", "SPELL", "Vous gagnez 1 point d’armure.")
        priest.card_class = "PRIEST"
        other = card("sands_other", "SPELL", "Vous gagnez 2 points d’armure.")
        self.solo_engine([sands, priest, other], hero="PRIEST")
        self.engine.summon_pools[CLASS_SPELL_POOL] = (priest.id, other.id)
        self.player.hand = [sands.id]
        self.act("play", index=0)
        first = self.engine.visible_to(0)
        self.assertFalse(first["rewind_available"])
        self.act("choose", index=first["choices"].index(other.id))
        self.assertEqual(self.player.hand, [other.id])
        self.assertTrue(self.engine.visible_to(0)["rewind_available"])
        self.act("rewind")
        self.assertEqual(self.engine.visible_to(0)["choices"], [priest.id])
        self.act("choose", index=0)
        self.assertEqual(self.engine.players[0].hand, [priest.id])

    def test_shadows_of_yesterday_grants_two_distinct_silenceable_keywords_per_shade(self):
        shades = card("TIME_610", "SPELL", "Rembobinage\nInvoque quatre ombres 3/2. "
                      "Chacune gagne deux effets bonus aléatoires.")
        self.solo_engine([shades], hero="DEATHKNIGHT")
        self.player.hand = [shades.id]
        self.act("play", index=0)
        self.act("rewind")
        board = self.engine.players[0].board
        self.assertEqual(len(board), 4)
        for unit in board:
            self.assertEqual((unit.attack, unit.health), (3, 2))
            self.assertEqual(len(unit.granted_keywords), 2)
            self.assertEqual(unit.shield, "DIVINE_SHIELD" in unit.granted_keywords)
            self.assertEqual(unit.reborn, "REBORN" in unit.granted_keywords)
            self.engine._silence(unit)
            self.assertFalse(unit.granted_keywords or unit.shield or unit.reborn or unit.granted_taunt)

    def test_wormhole_forces_a_freshly_summoned_beast_to_attack(self):
        portal = card("TIME_602", "SPELL", "Rembobinage\nInvoque une Bête aléatoire coûtant "
                      "3 cristaux. Elle attaque un personnage adverse aléatoire.")
        beast = card("wormhole_beast", "MINION", "", 4, 3)
        beast.cost, beast.minion_types = 3, ("BEAST",)
        self.solo_engine([portal, beast])
        self.engine.summon_pools[("beast_cost", 3)] = (beast.id,)
        self.player.hand = [portal.id]
        self.act("play", index=0)
        self.assertEqual(self.enemy.resolve, 26)
        self.assertEqual(self.player.board[0].attacks, 0)
        self.assertFalse(self.player.board[0].ready)
        self.act("rewind")
        player, enemy = self.engine.players
        self.assertEqual(enemy.resolve, 26)
        self.assertEqual([unit.card_id for unit in player.board], [beast.id])

    def test_random_weapon_rewind_replaces_both_weapons_and_buffs_only_the_caster(self):
        source = card("TIME_034", "MINION", "Rembobinage\nCri de guerre : les deux adversaires s’équipent "
                      "d’une arme aléatoire. Donne +1/+1 à la vôtre.", 3, 3)
        old = card("rewind_old_weapon", "WEAPON", "Râle d’agonie : gagne 2 points d’armure.", 1, 1)
        new = card("rewind_new_weapon", "WEAPON", attack=2, health=3)
        self.solo_engine([source, old, new])
        self.engine.summon_pools[RANDOM_WEAPON_POOL] = (new.id,)
        self.engine._equip_weapon(0, old.id)
        self.engine._equip_weapon(1, old.id)
        self.player.hand = [source.id]
        self.act("play", index=0)
        self.act("rewind")
        player, enemy = self.engine.players
        self.assertEqual((player.weapon_card, player.weapon_attack, player.durability, player.armor),
                         (new.id, 3, 4, 2))
        self.assertEqual((enemy.weapon_card, enemy.weapon_attack, enemy.durability, enemy.armor),
                         (new.id, 2, 3, 2))

    def test_holy_spell_generation_heals_once_for_the_selected_timeline(self):
        source = card("TIME_018", "SPELL", "Rembobinage\nVous obtenez 2 sorts aléatoires du sacré. "
                      "Rend un montant de PV équivalent à leur coût à votre héros ou héroïne.")
        holy = card("generated_holy", "SPELL", "Vous gagnez 1 point d’armure.")
        holy.cost, holy.spell_school = 3, "HOLY"
        self.solo_engine([source, holy], hero="PRIEST")
        self.engine.summon_pools[HOLY_SPELL_POOL] = (holy.id,)
        self.player.resolve = 20
        self.player.hand = [source.id]
        self.act("play", index=0)
        self.assertEqual(self.player.resolve, 26)
        self.act("rewind")
        player = self.engine.players[0]
        self.assertEqual(player.resolve, 26)
        self.assertEqual(player.hand, [holy.id, holy.id])

    def test_rewinding_discard_restores_both_hands_before_replaying(self):
        crasher = card("TIME_008", "MINION", "Rembobinage\nCri de guerre : les deux adversaires "
                       "se défaussent d’une carte aléatoire.", 4, 4)
        filler = card("discard_filler", "MINION", "", 1, 1)
        self.solo_engine([crasher, filler])
        self.player.hand = [crasher.id, filler.id]
        self.enemy.hand = [filler.id]
        self.act("play", index=0)
        self.assertEqual((self.player.hand, self.enemy.hand), ([], []))
        self.act("rewind")
        player, enemy = self.engine.players
        self.assertEqual((player.hand, enemy.hand), ([], []))
        self.assertEqual((player.discarded, enemy.discarded), ([filler.id], [filler.id]))
        self.assertEqual([unit.card_id for unit in player.board], [crasher.id])

    def test_temporal_daggers_apply_spell_damage_per_knife_on_each_timeline(self):
        daggers = card("TIME_001", "SPELL",
                       "Rembobinage\nLance 3 couteaux infligeant chacun $2 points de dégâts à des adversaires aléatoires.")
        mage = card("dagger_spell_damage", "MINION", "Dégâts des sorts : +1", 1, 2)
        self.solo_engine([daggers, mage], hero="ROGUE")
        self.engine._summon(self.player, mage.id)
        self.player.hand = [daggers.id]
        self.act("play", index=0)
        self.assertEqual(self.enemy.resolve, 21)
        self.act("rewind")
        self.assertEqual(self.engine.players[1].resolve, 21)
        self.assertFalse(self.engine.visible_to(0)["rewind_available"])

    def test_rewind_replaces_the_first_timeline_without_charging_twice(self):
        vanish = card("TIME_433", "SPELL",
                      "Rembobinage\nRéduit au Silence un serviteur adverse aléatoire et le détruit.")
        victim = card("rewind_victim", "MINION", "Râle d’agonie : vous piochez une carte.", 3, 5)
        self.solo_engine([vanish, victim], hero="PRIEST")
        self.player.hand = [vanish.id]
        self.engine._summon(self.enemy, victim.id)
        original_cards = self.engine.cards
        self.act("play", index=0)
        self.assertTrue(self.engine.visible_to(0)["rewind_available"])
        self.assertEqual(self.enemy.friendly_deaths, 1)
        with self.assertRaises(ValueError):
            self.act("end")
        self.act("rewind")
        player, enemy = self.engine.players
        self.assertEqual((player.energy, player.cards_played, enemy.friendly_deaths), (9, 1, 1))
        self.assertIs(self.engine.cards, original_cards)
        self.assertEqual(enemy.board, [])
        self.assertFalse(self.engine.visible_to(0)["rewind_available"])

    def test_amber_warden_summons_from_wild_sets_even_in_a_standard_deck(self):
        warden = card("TIME_052", "MINION", "Provocation\nRâle d’agonie : "
                      "invoque un serviteur aléatoire du passé.", 4, 12)
        warden.card_set = "TIME_TRAVEL"
        past = card("past_minion", "MINION", "", 4, 3)
        past.card_set = "NAXX"
        present = card("present_minion", "MINION", "", 9, 9)
        present.card_set = "CORE"
        colossal = card("past_colossal", "MINION", "Colossal +2", 7, 7)
        colossal.card_set, colossal.mechanics = "NAXX", ["COLOSSAL"]
        catalog = {entry.id: entry for entry in (warden, past, present, colossal)}
        _, issues, pools = inspect_deck(Deck(0, "Test", "MAGE", [warden.id]), catalog)
        self.assertNotIn(warden.id, issues)
        self.assertEqual(pools[("past_minion", 0)], (past.id,))
        self.solo_engine([warden, past, present])
        self.engine.summon_pools.update(pools)
        self.engine._summon(self.player, warden.id).health = 0
        self.engine._resolve_deaths()
        self.assertEqual([unit.card_id for unit in self.player.board], [past.id])

    def test_impfernal_triggers_on_overdraw_and_spares_its_source_when_replayed(self):
        imp = card("JAIL_398", "MINION", "Râle d’agonie : inflige 3 points de dégâts à chaque autre "
                   "personnage. (Se déclenche aussi dans votre main ou votre deck.)", 6, 6)
        victim = card("impfernal_target", "MINION", "", 0, 7)
        self.solo_engine([imp, victim], hero="PRIEST")
        self.player.hand = [victim.id] * self.engine.hand_limit
        self.player.deck = [imp.id]
        self.engine._draw(self.player)
        self.assertEqual(len(self.player.hand), self.engine.hand_limit)
        self.assertEqual((self.player.resolve, self.enemy.resolve), (27, 27))
        source = self.engine._summon(self.player, imp.id)
        target = self.engine._summon(self.enemy, victim.id)
        self.engine._trigger_deathrattle(0, source)
        self.assertEqual((source.health, target.health), (6, 4))
        source.health = 0
        self.engine._resolve_deaths()
        self.assertEqual(target.health, 1)
        self.assertEqual((self.player.resolve, self.enemy.resolve), (21, 21))

    def test_taka_gains_discovered_beast_stats_and_summons_it_on_death(self):
        taka = card("DINO_430", "MINION",
                    "Cri de guerre : découvre une Bête légendaire de n’importe quelle classe afin de "
                    "gagner ses caractéristiques. Râle d’agonie : l’invoque.", 2, 2)
        beast = card("taka_beast", "MINION", "Provocation", 5, 6)
        beast.card_class, beast.rarity, beast.minion_types = "HUNTER", "LEGENDARY", ("BEAST",)
        beast.mechanics = ["TAUNT"]
        self.solo_engine([taka, beast], hero="PRIEST")
        self.engine.summon_pools[LEGENDARY_BEAST_POOL] = (beast.id,)
        self.player.hand = [taka.id]
        self.act("play", index=0)
        self.assertEqual(self.engine.visible_to(0)["choices"], [beast.id])
        self.act("choose", index=0)
        unit, = self.player.board
        self.assertEqual((unit.attack, unit.health), (7, 8))
        self.assertEqual(self.player.hand, [])
        unit.health = 0
        self.engine._resolve_deaths()
        self.assertEqual([unit.card_id for unit in self.player.board], [beast.id])

    def test_chromie_draws_one_remaining_copy_per_play_across_turns(self):
        chromie = card("TIME_103", "MINION", "Râle d’agonie : vous piochez une autre copie des cartes "
                       "que vous avez jouées pendant cette partie.@ (@ cartes).", 4, 6)
        played = card("chromie_played", "MINION", "", 1, 1)
        untouched = card("chromie_unplayed", "MINION", "", 2, 1)
        self.solo_engine([chromie, played, untouched], hero="PRIEST")
        self.player.hand = [played.id, played.id, chromie.id]
        self.act("play", index=0)
        self.act("end")
        self.act("end")
        self.act("play", index=0)
        self.act("play", index=0)
        self.player.hand.clear()
        self.player.deck = [untouched.id, played.id, played.id, played.id]
        self.player.board[-1].health = 0
        self.engine._resolve_deaths()
        self.assertEqual(self.player.hand, [played.id, played.id])
        self.assertEqual(self.player.deck, [untouched.id, played.id])

    def test_jade_golems_grow_per_player_across_battlecry_and_deathrattle(self):
        aya = card("WON_136", "MINION",
                   "Cri de guerre et Râle d’agonie : invoque un golem de jade {0}.", 5, 3)
        self.solo_engine([aya], hero="PRIEST")
        self.player.hand = [aya.id]
        self.act("play", index=0)
        self.assertEqual(self.player.board[1].attack, 1)
        self.player.board[0].health = 0
        self.engine._resolve_deaths()
        self.assertEqual([(unit.attack, unit.health) for unit in self.player.board], [(1, 1), (2, 2)])
        self.engine._summon_jade(self.enemy)
        self.assertEqual(self.enemy.board[0].attack, 1)
        self.player.board[:] = [Unit(aya.id, 5, 3) for _ in range(self.engine.board_limit)]
        self.engine._summon_jade(self.player)
        self.assertEqual(self.player.jade_golems_summoned, 2)

    def test_karov_generates_playable_one_mana_legendary_copies(self):
        karov = card("JAIL_448", "MINION", "Provocation\nRâle d’agonie : vous obtenez trois copies 1/1 "
                     "de serviteurs légendaires aléatoires. Ils coûtent (1) cristaux.", 5, 5)
        legend = card("karov_legend", "MINION", "Provocation", 5, 6)
        legend.rarity, legend.cost, legend.mechanics = "LEGENDARY", 7, ["TAUNT"]
        self.solo_engine([karov, legend], hero="PRIEST")
        self.engine.summon_pools[LEGENDARY_MINION_POOL] = (legend.id,)
        self.player.hand = []
        self.engine._summon(self.player, karov.id).health = 0
        self.engine._resolve_deaths()
        self.assertEqual(len(set(self.player.hand)), 3)
        self.assertEqual(self.engine.visible_to(0)["players"][0]["hand_costs"], [1, 1, 1])
        self.act("play", index=0)
        unit, = self.player.board
        self.assertEqual((unit.attack, unit.health), (1, 1))
        self.assertTrue(self.engine.cards[unit.card_id].guard)

    def test_vault_guardian_buffs_neighbors_when_played_and_when_it_dies(self):
        guard = card("BE_151", "MINION", "Cri de guerre et Râle d’agonie : donne +2/+2 aux "
                     "serviteurs adjacents.", 3, 5)
        ally = card("guard_neighbor", "MINION", "", 1, 2)
        self.solo_engine([guard, ally], hero="PRIEST")
        distant, left, right = [self.engine._summon(self.player, ally.id) for _ in range(3)]
        self.player.hand = [guard.id]
        self.act("play", index=0, target=2)
        self.assertEqual((distant.attack, left.attack, right.attack), (1, 3, 3))
        self.player.board[2].health = 0
        self.engine._resolve_deaths()
        self.assertEqual((distant.attack, left.attack, right.attack), (1, 5, 5))

    def test_spore_deathrattle_applies_poison_only_when_damage_gets_through(self):
        spore = card("EDR_110", "MINION", "Toxicité\nRâle d’agonie : "
                     "inflige 1 point de dégâts à un serviteur adverse aléatoire.", 4, 3)
        spore.mechanics = ["POISONOUS", "DEATHRATTLE"]
        large = card("spore_target", "MINION", "", 4, 7)
        self.solo_engine([spore, large], hero="PRIEST")
        target = self.engine._summon(self.enemy, large.id)
        target.shield = True
        self.engine._summon(self.player, spore.id).health = 0
        self.engine._resolve_deaths()
        self.assertEqual(target.health, 7)
        self.assertFalse(target.shield)
        self.engine._summon(self.player, spore.id).health = 0
        self.engine._resolve_deaths()
        self.assertEqual(self.enemy.board, [])

    def test_sylvanas_transfers_the_existing_unit_without_summoning_it_again(self):
        sylvanas = card("CORE_EX1_016", "MINION",
                        "Râle d’agonie : prend le contrôle d’un serviteur adverse aléatoire.", 5, 5)
        victim = card("stolen_unit", "MINION", "Râle d’agonie : vous piochez une carte.", 3, 5)
        self.solo_engine([sylvanas, victim], hero="PRIEST")
        stolen = self.engine._summon(self.enemy, victim.id)
        stolen.attack, stolen.health, stolen.ready = 7, 2, True
        dying = self.engine._summon(self.player, sylvanas.id)
        dying.health = 0
        self.engine._resolve_deaths()
        self.assertIs(self.player.board[0], stolen)
        self.assertEqual((stolen.attack, stolen.health, stolen.ready), (7, 2, False))
        self.assertEqual(self.player.deathrattles_summoned, 1)
        self.assertEqual(self.enemy.board, [])
        before = len(self.player.deck)
        stolen.health = 0
        self.engine._resolve_deaths()
        self.assertEqual(len(self.player.deck), before - 1)

    def test_taelan_deathrattle_draws_highest_cost_minion_through_keyword_lines(self):
        taelan = card("CS3_024", "MINION", "Provocation\nBouclier divin\nRâle d’agonie : "
                      "vous piochez votre serviteur au coût le plus élevé.", 3, 3)
        taelan.mechanics = ["TAUNT", "DIVINE_SHIELD", "DEATHRATTLE"]
        large = card("expensive_minion", "MINION", "", 4, 4)
        large.cost = 7
        small = card("cheaper_minion", "MINION", "", 1, 1)
        spell = card("expensive_non_minion", "SPELL", "Vous piochez une carte.")
        spell.cost = 9
        self.solo_engine([taelan, large, small, spell], hero="PRIEST")
        self.player.deck = [large.id, small.id, spell.id]
        self.player.hand = []
        unit = self.engine._summon(self.player, taelan.id)
        self.assertTrue(unit.shield)
        unit.health = 0
        self.engine._resolve_deaths()
        self.assertEqual(self.player.hand, [large.id])
        self.assertEqual(self.player.deck, [small.id, spell.id])

    def test_nzoth_discount_discovery_and_friendly_deathrattle_abilities(self):
        god = card("BE_017", "MINION", "Dieu très ancien. Coûte (1) cristaux de moins pour chaque serviteur "
                   "avec Râle d’agonie que vous avez invoqué pendant cette partie.", 5, 7)
        god.cost = 15
        ally = card("nzoth_ally", "MINION", "Râle d’agonie : vous piochez une carte.", 4, 4)
        ally.card_class = "NEUTRAL"
        ally.cost = 5
        rival = card("nzoth_rival", "MINION", "", 0, 5)
        self.solo_engine([god, ally, rival], hero="PRIEST")
        self.engine.summon_pools[("discover_deathrattle", 5)] = (ally.id,)
        for _ in range(5):
            self.engine._summon(self.player, ally.id).health = 0
        self.engine._resolve_deaths()
        self.player.hand = [god.id]
        self.assertEqual(self.engine.visible_to(0)["players"][0]["hand_costs"], [10])
        self.act("play", index=0)
        self.act("old_god_ability", index=0, option=0)
        self.act("choose", index=0)
        self.assertEqual(self.player.hand, [])
        self.assertEqual(self.player.board[1].card_id, ally.id)
        self.act("old_god_ability", index=0, option=3, target="own:1")
        self.enemy.board = [Unit(rival.id, 0, 5)]
        self.act("end")
        self.act("end")
        self.act("old_god_ability", index=0, option=1, target="own:1")
        self.assertEqual(self.enemy.board[0].health, 1)
        self.act("old_god_ability", index=0, option=2)
        self.assertEqual([unit.card_id for unit in self.player.board], [god.id, ally.id, ally.id])

    def test_soothsayer_prepares_once_then_heals_and_summons_on_death(self):
        seer = card("JAIL_912", "MINION", "Préparation, Provocation\nRâle d’agonie : rend #6 PV à votre héros "
                    "ou héroïne.& Invoque un serviteur aléatoire coûtant 6 cristaux.", 6, 6)
        seer.cost = 7
        seer.mechanics = ["TAUNT", "DEATHRATTLE"]
        recruit = card("six_mana_recruit", "MINION", "", 4, 5)
        recruit.cost = 6
        self.solo_engine([seer, recruit], hero="PRIEST")
        self.engine.summon_pools[6] = (recruit.id,)
        self.player.hand = [seer.id]
        self.player.energy = 9
        before = self.player.deck.copy()
        self.act("prepare", index=0)
        self.assertEqual(self.player.energy, 3)
        self.assertEqual(self.player.deck, before)
        self.assertEqual(self.engine.visible_to(0)["players"][0]["hand_costs"], [0])
        with self.assertRaises(ValueError):
            self.act("play", index=0)
        self.act("end")
        self.act("end")
        with self.assertRaises(ValueError):
            self.act("prepare", index=0)
        self.act("play", index=0)
        self.player.resolve = 21
        self.player.board[0].health = 0
        self.engine._resolve_deaths()
        self.assertEqual(self.player.resolve, 27)
        self.assertEqual([unit.card_id for unit in self.player.board], [recruit.id])

    def test_entropic_rift_generates_playable_shadow_spells_with_replacement(self):
        rift = card("BE_220", "SPELL", "Vous obtenez deux sorts d’ombre aléatoires.")
        coil = card("CORE_EX1_302", "SPELL", "Inflige $1 point de dégâts à un serviteur. S’il meurt, vous piochez une carte.")
        rift.spell_school = coil.spell_school = "SHADOW"
        coil.card_class = "WARLOCK"
        victim = card("coil_victim", "MINION", "", 0, 1)
        self.solo_engine([rift, coil, victim], hero="PRIEST")
        self.engine.summon_pools[SHADOW_SPELL_POOL] = (coil.id,)
        self.player.hand = [rift.id]
        self.enemy.board = [Unit(victim.id, 0, 1)]
        self.act("play", index=0)
        self.assertEqual(self.player.hand, [coil.id, coil.id])
        before = len(self.player.deck)
        self.act("play", index=0, target=0)
        self.assertEqual(len(self.player.deck), before - 1)
        self.assertEqual(self.enemy.board, [])

    def test_ritual_of_life_discovers_a_card_and_summons_a_two_three_copy(self):
        ritual = card("DINO_426", "SPELL", "Découvre un serviteur coûtant 3 cristaux et en invoque une copie 2/3.")
        recruit = card("ritual_recruit", "MINION", "Provocation", 5, 5)
        recruit.card_class = "NEUTRAL"
        recruit.mechanics = ["TAUNT"]
        recruit.cost = 3
        self.solo_engine([ritual, recruit], hero="PRIEST")
        self.engine.summon_pools[("discover_minion", 3)] = (recruit.id,)
        self.player.hand = [ritual.id]
        deck_before = self.player.deck.copy()
        self.act("play", index=0)
        self.assertEqual(self.engine.visible_to(0)["choices"], [recruit.id])
        self.act("choose", index=0)
        self.assertEqual(self.player.hand, [recruit.id])
        self.assertEqual(self.player.deck, deck_before)
        copy, = self.player.board
        self.assertEqual((copy.attack, copy.health), (2, 3))
        self.assertIn("TAUNT", self.engine.cards[copy.card_id].keywords)

    def test_equilibrium_tracks_schools_independently_and_combines_rewards(self):
        quest = card("TLC_817", "SPELL", "Quête : lancer 6 sorts du sacré. Récompense : Souffle de vie. "
                     "Quête : lancer 6 sorts d’ombre. Récompense : Toucher de la mort.")
        holy = card("holy_progress", "SPELL", "Vous gagnez 1 point d’armure.")
        shadow = card("shadow_progress", "SPELL", "Vous gagnez 1 point d’armure.")
        holy.cost = shadow.cost = 0
        holy.spell_school, shadow.spell_school = "HOLY", "SHADOW"
        self.solo_engine([quest, holy, shadow], hero="PRIEST")
        self.player.hand = [holy.id, quest.id]
        self.act("play", index=0)
        self.act("play", index=0)
        self.assertEqual(self.player.equilibrium_remaining, {"HOLY": 6, "SHADOW": 6})
        for spell in [holy] * 6 + [shadow] * 6:
            self.player.hand.insert(0, spell.id)
            self.act("play", index=0)
        self.assertEqual(self.player.hand, ["TLC_817t5"])
        self.assertEqual(self.player.equilibrium_remaining, {})
        self.act("play", index=0)
        self.assertEqual([(unit.attack, unit.health, unit.reborn) for unit in self.player.board],
                         [(8, 8, True), (8, 8, True)])

    def test_raith_resurrects_previously_reborn_minions_and_forces_combat(self):
        raith = card("CAP_806", "MINION", "Cri de guerre : ressuscite les serviteurs qui ont été "
                     "réincarnés pendant cette partie. Ils attaquent des serviteurs adverses aléatoires.", 5, 5)
        ghost = card("reborn_ghost", "MINION", "Réincarnation", 3, 2)
        ghost.mechanics = ["REBORN"]
        other = card("other_fallen", "MINION", "", 1, 1)
        victim = card("raith_victim", "MINION", "", 1, 3)
        self.solo_engine([raith, ghost, other, victim], hero="PRIEST")
        original = self.engine._summon(self.player, ghost.id)
        original.health = 0
        self.player.board.append(Unit(other.id, 1, 0))
        self.engine._resolve_deaths()
        self.assertEqual(self.player.board[0].health, 1)
        self.player.board[0].health = 0
        self.engine._resolve_deaths()
        self.enemy.board = [Unit(victim.id, 1, 3)]
        self.player.hand = [raith.id]
        self.act("play", index=0)
        self.assertEqual([unit.card_id for unit in self.player.board], [raith.id, ghost.id])
        self.assertEqual(self.player.board[1].health, 1)
        self.assertTrue(self.player.board[1].reborn)
        self.assertEqual(self.enemy.board, [])

    def test_slime_em_gives_each_player_a_spell_with_their_own_destroyed_minions(self):
        slime = card("CAP_805", "SPELL", "Détruit chaque serviteur. Chaque adversaire obtient un sort "
                     "coûtant 3 cristaux qui réinvoque ses serviteurs.")
        ally = card("slimed_ally", "MINION", "", 4, 4)
        rival = card("slimed_rival", "MINION", "", 1, 2)
        self.solo_engine([slime, ally, rival], hero="PRIEST")
        self.player.hand = [slime.id]
        self.enemy.hand.clear()
        self.player.board = [Unit(ally.id, 9, 1)]
        self.enemy.board = [Unit(rival.id, 1, 2)]
        self.act("play", index=0)
        self.assertFalse(self.player.board or self.enemy.board)
        self.assertNotEqual(self.player.hand[0], self.enemy.hand[0])
        self.act("play", index=0)
        restored, = self.player.board
        self.assertEqual((restored.card_id, restored.attack, restored.health), (ally.id, 4, 4))
        self.act("end")
        self.enemy.energy = 3
        self.engine.apply(1, {"kind": "play", "index": 0, "revision": self.engine.revision})
        self.assertEqual([unit.card_id for unit in self.enemy.board], [rival.id])

    def test_undeath_sentence_repeats_a_fallen_allied_deathrattle(self):
        sentence = card("JAIL_940", "SPELL",
                        "Déclenche le Râle d’agonie d’un serviteur allié aléatoire mort pendant cette partie.")
        draw = card("draw_on_death", "MINION", "Râle d’agonie : vous piochez une carte.", 1, 1)
        armor = card("armor_on_death", "MINION", "Râle d’agonie : gagne 8 points d’armure.", 1, 1)
        self.solo_engine([sentence, draw, armor], hero="PRIEST")
        self.player.hand = [sentence.id]
        self.player.board = [Unit(draw.id, 1, 0), Unit(armor.id, 1, 0, silenced=True)]
        self.enemy.board = [Unit(armor.id, 1, 0)]
        deck_size = len(self.player.deck)
        self.engine._resolve_deaths()
        self.act("play", index=0)
        self.assertEqual(len(self.player.deck), deck_size - 2)
        self.assertEqual(self.player.friendly_deaths, 2)
        self.assertEqual(self.player.armor, 0)
        self.assertEqual(self.enemy.armor, 8)

    def test_holy_embrace_heals_and_generates_a_playable_shadow_spell(self):
        embrace = card("JAIL_941", "SPELL",
                       "Rend #4 PV. Vous obtenez une carte Sombre étreinte qui inflige 4 points de dégâts.")
        embrace.spell_school = "HOLY"
        self.solo_engine([embrace], hero="PRIEST")
        self.player.resolve = 23
        self.player.hand = [embrace.id]
        self.act("play", index=0, target=OWN_HERO_TARGET)
        self.assertEqual(self.player.resolve, 27)
        self.assertEqual(self.player.hand, [DARK_EMBRACE])
        self.assertEqual(self.engine.cards[DARK_EMBRACE].cost, 2)
        self.act("play", index=0, target=HERO_TARGET)
        self.assertEqual(self.enemy.resolve, 26)
        self.assertEqual(self.player.spell_schools_played, {"HOLY", "SHADOW"})

    def test_elder_words_chain_across_turns_without_rearming_repeated_effects(self):
        flay = card("BE_223", "SPELL", "Inflige 3 points de dégâts à un personnage adverse aléatoire. "
                    "(Le prochain sort d’ombre que vous jouez répète cet effet !)")
        foresight = card("BE_221", "SPELL", "Vous piochez une carte. Son coût est réduit de (2) cristaux. "
                        "(Le prochain sort d’ombre que vous jouez répète cet effet !)")
        flay.spell_school = foresight.spell_school = "SHADOW"
        self.solo_engine([flay, foresight], hero="PRIEST")
        self.player.hand = [flay.id, foresight.id, flay.id]
        self.act("play", index=0)
        self.act("end")
        self.act("end")
        self.act("play", index=0)
        self.assertEqual(self.enemy.resolve, 24)
        self.act("play", index=0)
        self.assertEqual(self.enemy.resolve, 21)
        self.assertEqual([effect.kind for effect in self.player.shadow_repeats], ["random_enemy_damage"])
        self.assertEqual(self.engine.visible_to(0)["players"][0]["hand_costs"].count(0), 2)

    def test_priest_spell_discounts_use_previous_school_and_current_legendary(self):
        bloom = card("TLC_816", "SPELL", "Vous piochez 2 cartes. Parenté : coûte (2) cristaux de moins.")
        triumph = card("CATA_308", "SPELL", "Inflige 4 points de dégâts à chaque serviteur. "
                       "Coûte (1) |4(cristal,cristaux) si vous contrôlez une carte légendaire.")
        bloom.cost = triumph.cost = 4
        bloom.spell_school = "HOLY"
        ally = card("legend", "MINION", "", 4, 4)
        ally.rarity = "LEGENDARY"
        self.solo_engine([bloom, triumph, ally], hero="PRIEST")
        self.player.hand = [bloom.id, triumph.id]
        self.player.board = [Unit(ally.id, 4, 4)]
        self.player.previous_spell_schools.add("HOLY")
        self.assertEqual(self.engine.visible_to(0)["players"][0]["hand_costs"], [2, 1])
        self.act("play", index=1)
        self.assertEqual((self.player.energy, self.player.board), (9, []))

    def test_specter_specialist_copies_reborn_minion_with_its_buff(self):
        haunt = card("CAP_801", "SPELL", "Donne +2/+3, Réincarnation et Provocation à un serviteur.")
        specialist = card("CAP_804", "MINION",
                          "Cri de guerre : confère Réincarnation à un serviteur allié. "
                          "S’il a déjà Réincarnation, en invoque une copie.", 3, 3)
        ally = card("ally", "MINION", "", 2, 2)
        self.solo_engine([haunt, specialist, ally], hero="PRIEST")
        self.player.hand = [haunt.id, specialist.id]
        self.player.board = [Unit(ally.id, 2, 2)]
        self.act("play", index=0, target="own:0")
        self.act("play", index=0, target="own:0", position=0)
        original, copy = self.player.board[1:]
        self.assertEqual((copy.attack, copy.health, copy.reborn, copy.granted_taunt), (4, 5, True, True))
        original.health = 0
        self.engine._resolve_deaths()
        returned = self.player.board[1]
        self.assertEqual((returned.attack, returned.health, returned.reborn, returned.granted_taunt),
                         (2, 1, False, False))

    def test_titanic_size_draws_minion_then_buffs_beasts_including_that_draw(self):
        size = card("BE_208", "SPELL", "Vous piochez un serviteur. Donne +2/+2 aux Bêtes dans votre main.")
        beast = card("beast", "MINION", "", 2, 2)
        beast.minion_types = ("BEAST",)
        self.solo_engine([size, beast])
        self.player.deck = [beast.id, "damage"]
        self.player.hand = [size.id]
        self.act("play", index=0)
        result = self.engine.cards[self.player.hand[0]]
        self.assertEqual((result.attack, result.health, self.player.deck), (4, 4, ["damage"]))

    def test_leeches_steal_max_health_through_shield_and_armor(self):
        husk = card("EDR_810", "MINION", "Vos sangsues volent 1 PV supplémentaire à leurs victimes.\n"
                    "Cri de guerre : invoque deux sangsues 0/2.", 3, 5)
        victim = card("victim", "MINION", "", 0, 2)
        self.solo_engine([husk, victim], hero="DEATHKNIGHT")
        self.player.hand = [husk.id]
        self.enemy.board = [Unit(victim.id, 0, 2, shield=True)]
        self.enemy.armor = 10
        self.act("play", index=0)

        self.act("end")

        self.assertEqual(self.enemy.board, [])
        self.assertEqual((self.enemy.resolve, self.enemy.max_health, self.enemy.armor), (28, 28, 10))
        self.assertEqual((self.player.resolve, self.player.max_health), (34, 34))
        self.engine._heal_hero(self.enemy, 5)
        self.assertEqual(self.enemy.resolve, 28)

    def test_conditional_health_and_corpse_cards_use_their_own_resources(self):
        knight = card("CORE_ETC_523", "MINION", "Provocation\nCoûte des PV au lieu de cristaux de mana si votre "
                      "héros ou héroïne a récupéré des PV pendant ce tour.", 3, 4)
        corpse_minion = card("TLC_436", "MINION", "Ruée, Vol de vie\nCoûte des cadavres au lieu de cristaux.", 3, 3)
        knight.cost, corpse_minion.cost = 3, 4
        self.solo_engine([knight, corpse_minion], hero="DEATHKNIGHT")
        self.player.hand = [knight.id, corpse_minion.id]
        self.player.energy, self.player.corpses, self.player.resolve = 0, 4, 25
        with self.assertRaises(ValueError):
            self.act("play", index=0)
        self.engine._heal_hero(self.player, 1)
        self.assertEqual(self.engine.visible_to(0)["players"][0]["hand_resources"], ["health", "corpses"])

        self.act("play", index=0)
        self.act("play", index=0)

        self.assertEqual((self.player.resolve, self.player.corpses, self.player.energy), (23, 0, 0))

    def test_yshaarj_tracks_mana_and_survives_forced_attacks_while_immune(self):
        body = card("BE_784", "MINION", "Dieu très ancien\nCri de guerre : si vous avez dépensé 30 cristaux "
                    "de mana pour des serviteurs pendant cette partie, gagne Insensible pendant 1 tour.", 10, 10)
        body.cost = 9
        self.solo_engine([body])
        self.player.hand = [body.id, "damage"]
        self.player.mana_spent_on_minions = 21
        self.enemy.board = [Unit(body.id, 9, 3), Unit(body.id, 9, 3)]

        self.act("play", index=0)
        deity = self.player.board[0]
        self.assertTrue(deity.immune_for_turn)
        self.assertEqual(self.player.mana_spent_on_minions, 30)
        self.act("old_god_ability", index=0, option=1)
        self.assertEqual((self.enemy.board, deity.health), ([], 10))
        self.act("old_god_ability", index=0, option=2)
        self.assertEqual(self.engine.visible_to(0)["players"][0]["hand_costs"], [0])
        self.act("play", index=0, target=HERO_TARGET)
        self.assertEqual((self.player.energy, self.player.next_card_discount), (1, 0))
        self.act("end")
        self.assertTrue(deity.immune_for_turn)
        self.act("end")
        self.assertFalse(deity.immune_for_turn)

    def test_arrival_of_the_old_gods_refreshes_only_unlocked_mana_and_limits_plays(self):
        arrival = card("BE_EVENT_100", "SPELL", "Vous piochez 2 serviteurs et réinitialisez 5 cristaux de mana. "
                       "Vous ne pouvez jouer que des serviteurs jusqu’à la fin de votre tour.")
        arrival.cost = 5
        recruit = card("recruit", "MINION", "", 2, 2)
        self.solo_engine([arrival, recruit])
        self.player.hand = [arrival.id, "damage"]
        self.player.deck = [recruit.id, "damage", recruit.id]
        self.player.max_mana = self.player.energy = 7
        self.player.overload_locked = 1
        self.act("play", index=0)
        self.assertEqual((self.player.hand, self.player.energy, self.player.deck),
                         (["damage", recruit.id, recruit.id], 6, ["damage"]))
        with self.assertRaises(ValueError):
            self.act("play", index=0, target=HERO_TARGET)
        self.act("play", index=1)
        self.act("end")
        self.assertFalse(self.player.minions_only)

    def test_cthun_followers_record_powers_and_empower_the_god(self):
        body = card("BE_013", "MINION", "Dieu très ancien\nSi vous avez déclenché les 4 capacités de C’Thun "
                    "pendant cette partie, les capacités de ce serviteur sont quadruplées.", 12, 12)
        follower = card("BE_204", "MINION", "Provocation\nCri de guerre : choisissez une capacité de C’Thun "
                        "à déclencher.", 6, 7)
        self.solo_engine([body, follower])
        self.player.hand = [follower.id, body.id]
        self.enemy.board = [Unit(follower.id, 6, 7)]
        self.act("play", index=0)
        self.assertIn("enemy_unit", self.engine.visible_to(0)["choice_targets"])
        self.act("choose", index=2, target=0)
        self.assertEqual(self.enemy.board[0].health, 2)
        self.assertEqual(self.player.cthun_powers_used, {2})
        self.player.cthun_powers_used.update((0, 1, 3))
        self.act("play", index=0)
        self.act("old_god_ability", index=1, option=3)
        self.assertEqual([(unit.attack, unit.health) for unit in self.player.board[-2:]], [(8, 8), (8, 8)])

    def test_cthun_ritual_waits_for_two_friendly_turns(self):
        ritual = card("BE_726", "SPELL", "Dans 2 tours, choisissez une capacité de C’Thun à déclencher.")
        self.solo_engine([ritual])
        self.player.hand = [ritual.id]
        self.act("play", index=0)
        self.act("end")
        self.act("end")
        self.assertIsNone(self.engine.choice)
        self.act("end")
        self.act("end")
        self.assertIsNotNone(self.engine.choice)
        self.act("choose", index=0)
        self.assertEqual((self.enemy.resolve, self.player.cthun_powers_used), (24, {0}))

    def setUp(self):
        examples = (
            card("damage", "SPELL", "Inflige $3 points de dégâts."),
            card("blade", "WEAPON", attack=2, health=2),
            card("ETC_449", "LOCATION", health=2),
            card("EX1_323", "HERO"),
        )
        self.cards = {**CARDS, **CLASS_TOKENS, **{c.id: catalog_card(c) for c in examples}}
        self.engine = DuelEngine(
            [("Joueur", ("damage", "blade", "ETC_449", "EX1_323", "blade") + ("damage",) * 8),
             ("IA", tuple(CARDS) * 2 + tuple(CARDS)[:6])],
            random.Random(1), crests=("MAGE", "HUNTER"), cards=self.cards, energy_limit=10,
        )
        self.player, self.enemy = self.engine.players
        self.player.hand = ["damage", "blade", "ETC_449", "EX1_323"]
        self.player.energy = 10

    def act(self, kind, **intent):
        self.engine.apply(self.engine.active, {"kind": kind, "revision": self.engine.revision, **intent})

    def test_targeted_actions_validate_before_consuming_resources(self):
        with self.assertRaises(ValueError):
            self.act("play", index=0, target=None)
        self.assertEqual(self.player.hand[0], "damage")
        self.assertEqual(self.player.energy, 10)
        self.act("play", index=0, target=HERO_TARGET)
        self.act("power", target=HERO_TARGET)
        self.assertEqual(self.enemy.resolve, 16)

    def test_weapon_attack_consumes_durability_and_hero_changes_power(self):
        self.act("play", index=1)
        self.act("hero_strike", target=HERO_TARGET)
        self.assertEqual((self.enemy.resolve, self.player.durability), (18, 1))
        with self.assertRaises(ValueError):
            self.act("hero_strike", target=HERO_TARGET)
        self.act("play", index=2)
        self.assertEqual((self.player.crest, self.player.armor), ("EX1_323", 5))
        self.act("power")
        self.assertEqual(self.player.board[0].card_id, "duel_infernal")

    def test_location_can_activate_immediately_then_skips_next_turn(self):
        self.player.resolve = 12
        self.act("play", index=2)
        self.act("location", index=0)
        self.assertEqual(self.player.resolve, 15)
        self.assertEqual(self.player.locations[0].durability, 1)
        self.act("end")
        self.act("end")
        with self.assertRaises(ValueError):
            self.act("location", index=0)
        self.act("end")
        self.act("end")
        self.act("location", index=0)
        self.assertEqual(self.player.locations, [])

    def test_generic_battlecry_conditions_cover_starting_deck_and_previous_turn(self):
        singleton = card(
            "singleton_battlecry", "MINION",
            "Cri de guerre : si votre deck de départ ne contenait pas de cartes en double, "
            "vous gagnez 2 points d'armure.", 1, 1,
        )
        elemental = card(
            "elemental_battlecry", "MINION",
            "Cri de guerre : si vous avez joué un élémentaire au tour précédent, "
            "vous gagnez 3 points d'armure.", 1, 1,
        )
        self.solo_engine([singleton, elemental])
        unique_ids = tuple(f"unique_{index}" for index in range(30))
        for index, key in enumerate(unique_ids):
            self.engine.cards[key] = DuelCard(f"Carte unique {index}", 1, "", 1, 1)
        self.player.starting_deck = unique_ids
        self.engine._resolve_effect(0, self.engine.cards[singleton.id].battlecry)
        self.assertEqual(self.player.armor, 2)

        self.player.armor = 0
        self.player.starting_deck = ("damage",) * 30
        self.engine._resolve_effect(0, self.engine.cards[singleton.id].battlecry)
        self.assertEqual(self.player.armor, 0)

        self.player.previous_minion_types = {"ELEMENTAL"}
        self.engine._resolve_effect(0, self.engine.cards[elemental.id].battlecry)
        self.assertEqual(self.player.armor, 3)

    def test_generic_battlecry_conditions_cover_deck_turn_and_board_state(self):
        odd_cost = card(
            "odd_cost_battlecry", "MINION",
            "Cri de guerre : si votre deck ne contient que des cartes de coût impair, "
            "vous gagnez 2 points d'armure.", 1, 1,
        )
        ten_mana = card(
            "ten_mana_battlecry", "MINION",
            "Cri de guerre : si vous avez 10 cristaux de mana, vous gagnez 3 points d'armure.", 1, 1,
        )
        prior_spell = card(
            "prior_spell_battlecry", "MINION",
            "Cri de guerre : si vous avez lancé un sort au tour précédent, vous gagnez 4 points d'armure.", 1, 1,
        )
        murloc_condition = card(
            "murloc_battlecry", "MINION",
            "Cri de guerre : si vous contrôlez un autre murloc, vous gagnez 5 points d'armure.", 1, 1,
        )
        murloc = card("condition_murloc", "MINION", "", 1, 1)
        murloc.minion_types = ("MURLOC",)
        even_card = card("even_spell", "SPELL", "")
        even_card.cost = 2
        self.solo_engine([odd_cost, ten_mana, prior_spell, murloc_condition, murloc])
        self.engine.cards[even_card.id] = DuelCard(
            even_card.name, even_card.cost, "", effect="catalog_spell", spell=Spell("armor", 0),
        )

        self.engine._resolve_effect(0, self.engine.cards[odd_cost.id].battlecry)
        self.assertEqual(self.player.armor, 2)
        self.player.deck[0] = even_card.id
        self.engine._resolve_effect(0, self.engine.cards[odd_cost.id].battlecry)
        self.assertEqual(self.player.armor, 2)

        self.player.max_mana = 10
        self.engine._resolve_effect(0, self.engine.cards[ten_mana.id].battlecry)
        self.assertEqual(self.player.armor, 5)
        self.player.spells_played_previous_turn = ["damage"]
        self.engine._resolve_effect(0, self.engine.cards[prior_spell.id].battlecry)
        self.assertEqual(self.player.armor, 9)
        self.engine._summon(self.player, murloc.id)
        source = self.engine._summon(self.player, murloc_condition.id)
        self.engine._resolve_effect(0, self.engine.cards[murloc_condition.id].battlecry, source_unit=source)
        self.assertEqual(self.player.armor, 14)

    def test_spells_cast_while_a_minion_is_held_unlock_its_battlecry(self):
        watcher = card(
            "spell_watcher", "MINION",
            "Cri de guerre : si vous avez lancé un sort avec cette carte en main, "
            "vous gagnez 2 points d'armure.", 2, 2,
        )
        holy_watcher = card(
            "holy_spell_watcher", "MINION",
            "Cri de guerre : si vous avez lancé un sort du sacré avec cette carte en main, "
            "vous gagnez 3 points d'armure.", 2, 2,
        )
        holy_spell = card("held_holy_spell", "SPELL", "Inflige 1 point de dégâts.")
        holy_spell.spell_school = "HOLY"
        self.solo_engine([watcher, holy_watcher, holy_spell])
        self.player.hand = ["damage", watcher.id]
        self.act("play", index=0, target=HERO_TARGET)
        self.assertEqual(self.player.spells_cast_while_held[watcher.id], 1)
        self.act("play", index=0)
        self.assertEqual(self.player.armor, 2)

        self.player.hand = [holy_spell.id, holy_watcher.id]
        self.act("play", index=0, target=HERO_TARGET)
        self.act("play", index=0)
        self.assertEqual(self.player.armor, 5)

    def test_conditional_battlecry_passes_its_selected_target_to_the_effect(self):
        conditional = card(
            "secret_conditional_target", "MINION",
            "Cri de guerre : si vous contrôlez un secret, inflige 3 points de dégâts.", 2, 2,
        )
        self.solo_engine([conditional])
        self.player.secrets = ["damage"]
        self.player.hand = [conditional.id]
        self.act("play", index=0, target=HERO_TARGET)
        self.assertEqual(self.enemy.resolve, 27)

    def test_unknown_spell_has_no_substitute_effect(self):
        quest = card("quest", "SPELL", "Quête : découvrez huit cartes.")
        with self.assertRaises(ValueError):
            catalog_card(quest)

    def test_solo_mulligan_coin_and_mana_curve(self):
        deck = tuple(f"test_{index}" for index in range(30))
        cards = {**self.cards, **{key: self.cards["blade"] for key in deck}}
        self.engine = DuelEngine(
            [("Joueur", deck), ("IA", deck)], random.Random(1),
            crests=("MAGE", "HUNTER"), cards=cards, hearthstone=True,
        )
        player, enemy = self.engine.players
        self.assertEqual((len(player.hand), len(enemy.hand), self.engine.turn), (3, 4, 0))
        returned = player.hand[0]
        self.act("mulligan", indices=[0])
        self.assertNotIn(returned, player.hand)
        self.assertIn(returned, player.deck)
        self.engine.apply(1, {"kind": "mulligan", "indices": [], "revision": self.engine.revision})
        self.assertEqual((player.resolve, player.energy, player.max_mana, len(player.hand)), (30, 1, 1, 4))
        self.assertEqual((self.engine.board_limit, self.engine.hand_limit, enemy.hand[-1]), (7, 10, COIN))
        coin_index = len(enemy.hand) - 1
        self.act("end")
        self.act("play", index=coin_index)
        self.assertEqual((enemy.energy, enemy.max_mana), (2, 1))
        self.act("end")
        self.assertEqual((player.energy, player.max_mana), (2, 2))
        self.act("end")
        self.assertEqual((enemy.energy, enemy.max_mana), (2, 2))

    def test_solo_fatigue_uses_armor_and_simultaneous_death_is_a_draw(self):
        area = catalog_card(card("area", "SPELL", "Inflige 3 points de dégâts à tous les personnages."))
        cards = {**self.cards, "area": area}
        self.engine = DuelEngine(
            [("Joueur", ("area",) * 30), ("IA", tuple(CARDS) * 2 + tuple(CARDS)[:6])],
            random.Random(1), crests=("MAGE", "HUNTER"), cards=cards, hearthstone=True,
        )
        self.act("mulligan", indices=[])
        self.engine.apply(1, {"kind": "mulligan", "indices": [], "revision": self.engine.revision})
        player, enemy = self.engine.players
        player.armor = 1
        player.deck.clear()
        self.act("end")
        self.act("end")
        self.assertEqual((player.fatigue, player.armor, player.resolve), (1, 0, 30))
        self.act("end")
        self.act("end")
        self.assertEqual((player.fatigue, player.resolve), (2, 28))
        player.resolve = enemy.resolve = 3
        self.act("play", index=0)
        self.assertEqual(self.engine.winner, DRAW)
        with self.assertRaises(ValueError):
            self.act("end")

    def test_battlecry_and_deathrattle_do_not_repeat_on_reborn_summon(self):
        acolyte = card(
            "acolyte", "MINION",
            "Réincarnation\nCri de guerre et Râle d’agonie : vous piochez une carte.",
            1, 2,
        )
        acolyte.mechanics = ["REBORN"]
        cards = {**self.cards, "acolyte": catalog_card(acolyte)}
        deck = ("acolyte",) * 30
        self.engine = DuelEngine([("Joueur", deck), ("IA", deck)], random.Random(1),
                                 crests=("MAGE", "HUNTER"), cards=cards, hearthstone=True)
        self.act("mulligan", indices=[])
        self.engine.apply(1, {"kind": "mulligan", "indices": [], "revision": self.engine.revision})
        player, _ = self.engine.players
        remaining = len(player.deck)
        self.act("play", index=0, target=0)
        self.assertEqual(len(player.deck), remaining - 1)
        player.board[0].health = 0
        self.engine._resolve_deaths()
        self.assertEqual(len(player.deck), remaining - 2)
        self.assertEqual(len(player.board), 1)
        self.assertEqual(player.board[0].health, 1)
        self.assertFalse(player.board[0].reborn)
        player.board[0].health = 0
        self.engine._resolve_deaths()
        self.assertEqual(len(player.deck), remaining - 3)
        self.assertEqual(player.board, [])

    def solo_engine(self, examples, hero="MAGE"):
        cards = {**self.cards, **{c.id: catalog_card(c) for c in examples}}
        deck = ("damage",) * 30
        self.engine = DuelEngine(
            [("Joueur", deck), ("IA", deck)], random.Random(1),
            crests=(hero, "HUNTER"), cards=cards, hearthstone=True,
        )
        self.act("mulligan", indices=[])
        self.engine.apply(1, {"kind": "mulligan", "indices": [], "revision": self.engine.revision})
        self.player, self.enemy = self.engine.players
        self.player.energy = 10

    def test_silence_battlecry_can_target_elusive_before_friendly_slot_shifts(self):
        elusive = card("elusive", "MINION", "Insaisissable, Provocation", 1, 3)
        elusive.mechanics = ["ELUSIVE", "TAUNT"]
        speaker = card("speaker", "MINION", "Cri de guerre : réduit au Silence un serviteur.", 2, 1)
        self.solo_engine([elusive, speaker])
        self.player.board = [Unit("elusive", 3, 5, max_health=6, shield=True)]
        self.player.hand = ["damage", "speaker"]
        with self.assertRaises(ValueError):
            self.act("play", index=0, target="own:0")
        self.assertEqual((self.player.energy, len(self.player.hand)), (10, 2))
        with self.assertRaises(ValueError):
            self.act("play", index=1, position=0)
        self.act("play", index=1, position=0, target="own:0")
        newcomer, old = self.player.board
        self.assertEqual(newcomer.card_id, "speaker")
        self.assertTrue(old.silenced)
        self.assertFalse(old.shield)
        self.assertEqual(old.attack, 1)

    def test_spell_damage_overload_and_fatigue_are_independent(self):
        anth = card("anth", "MINION", "Dégâts des sorts : +2", 1, 2)
        strike = card("shock", "SPELL", "Inflige $1 point de dégâts. Surcharge : (2)")
        self.solo_engine([anth, strike], hero="SHAMAN")
        self.player.board = [Unit("anth", 1, 2)]
        self.player.hand = ["shock"]
        self.act("play", index=0, target=HERO_TARGET)
        self.assertEqual((self.enemy.resolve, self.player.energy, self.player.overload_next), (27, 9, 2))
        self.act("end")
        self.act("end")
        self.assertEqual((self.player.max_mana, self.player.energy, self.player.overload_locked), (2, 0, 2))
        self.act("end")
        self.act("end")
        self.assertEqual((self.player.max_mana, self.player.energy, self.player.overload_locked), (3, 3, 0))

    def test_frozen_minion_misses_attack_then_thaws(self):
        freeze = card("freeze", "SPELL", "Gèle un serviteur. Vous piochez une carte.")
        self.solo_engine([freeze])
        self.player.hand = ["freeze"]
        self.enemy.board = [Unit("keeper", 2, 3, ready=True)]
        remaining = len(self.player.deck)
        self.act("play", index=0, target=0)
        self.assertEqual(len(self.player.deck), remaining - 1)
        self.act("end")
        with self.assertRaises(ValueError):
            self.act("strike", index=0, target=HERO_TARGET)
        self.act("end")
        self.act("end")
        self.act("strike", index=0, target=HERO_TARGET)
        self.assertEqual(self.player.resolve, 28)

    def test_trade_does_not_activate_combo_and_draws_before_returning_card(self):
        tradeable = card("tradeable", "SPELL", "Échangeable\nVous gagnez 8 points d’armure.")
        combo = card("combo", "SPELL", "Vous gagnez 1 point d’armure. Combo : vous piochez une carte.")
        self.solo_engine([tradeable, combo])
        self.player.hand = ["tradeable", "combo", "combo"]
        self.player.deck = ["damage", "damage"]
        self.act("trade", index=0)
        self.assertEqual(self.player.hand, ["combo", "combo", "damage"])
        self.assertEqual(self.player.energy, 9)
        self.assertIn("tradeable", self.player.deck)
        self.act("play", index=0)
        self.assertEqual(len(self.player.deck), 2)
        self.act("play", index=0)
        self.assertEqual(len(self.player.deck), 1)

    def test_weapon_deathrattle_destroys_minions_and_counts_corpses(self):
        opener = card("opener", "WEAPON", "Râle d’agonie : détruit chaque serviteur.", 2, 1)
        self.solo_engine([opener], hero="DEATHKNIGHT")
        self.player.hand = ["opener"]
        self.player.board = [Unit("keeper", 2, 3)]
        self.enemy.board = [Unit("keeper", 2, 3)]
        self.act("play", index=0)
        self.act("hero_strike", target=0)
        self.assertEqual((self.player.board, self.enemy.board), ([], []))
        self.assertEqual((self.player.durability, self.player.corpses), (0, 1))

    def test_discover_from_deck_pauses_turn_and_keeps_other_cards_in_order(self):
        tracking = card("tracking", "SPELL", "Découvre une carte de votre deck.")
        self.solo_engine([tracking], hero="HUNTER")
        deck = ["damage", "ETC_449", "blade", "damage"]
        self.player.deck = deck.copy()
        self.player.hand = ["tracking"]
        self.act("play", index=0)
        choices = self.engine.visible_to(0)["choices"]
        self.assertCountEqual(choices, ["damage", "ETC_449", "blade"])
        self.assertEqual(self.engine.visible_to(1)["choices"], [])
        with self.assertRaises(ValueError):
            self.act("end")
        self.act("choose", index=choices.index("blade"))
        self.assertEqual(self.player.hand, ["blade"])
        self.assertEqual(self.player.deck, ["damage", "ETC_449", "damage"])
        self.assertFalse(self.engine.visible_to(0)["choosing"])

    def test_secret_does_not_reveal_itself_until_a_valid_spell_is_countered(self):
        secret = card("counter", "SPELL", "Secret : quand votre adversaire lance un sort, le contre.")
        self.solo_engine([secret])
        self.player.hand = ["counter", "counter"]
        self.act("play", index=0)
        with self.assertRaises(ValueError):
            self.act("play", index=0)
        rival_view = self.engine.visible_to(1)
        self.assertEqual(rival_view["players"][0]["secret_count"], 1)
        self.assertNotIn("secrets", rival_view["players"][0])
        self.assertNotIn("counter", " ".join(rival_view["history"]))
        self.act("end")
        with self.assertRaises(ValueError):
            self.act("play", index=0, target=None)
        self.assertEqual(self.player.secrets, ["counter"])
        self.act("play", index=0, target=HERO_TARGET)
        self.assertEqual(self.player.secrets, [])
        self.assertEqual((self.player.resolve, self.enemy.energy, self.enemy.cards_played), (30, 0, 1))

    def test_choose_one_validates_branch_and_pays_once(self):
        roots = card("roots", "SPELL", "Choix des armes : inflige 2 points de dégâts ou invoque deux arbrisseaux 1/1.")
        self.solo_engine([roots], hero="DRUID")
        self.player.hand = ["roots", "roots"]
        with self.assertRaises(ValueError):
            self.act("play", index=0, option=0)
        with self.assertRaises(ValueError):
            self.act("play", index=0, option=2)
        self.assertEqual(self.player.energy, 10)
        self.act("play", index=0, option=0, target=HERO_TARGET)
        self.assertEqual(self.enemy.resolve, 28)
        self.assertEqual(self.player.board, [])
        self.act("play", index=0, option=1)
        self.assertEqual([unit.card_id for unit in self.player.board], ["duel_sapling", "duel_sapling"])
        self.assertEqual(self.player.energy, 8)

    def test_manathirst_uses_maximum_mana_and_not_available_mana(self):
        arcane = card("arcane", "SPELL", "Inflige 2 points de dégâts. Soif de mana (8) : inflige 3 points de dégâts à la place.")
        self.solo_engine([arcane])
        self.player.hand = ["arcane", "arcane"]
        self.player.max_mana = 7
        self.player.energy = 9
        self.act("play", index=0, target=HERO_TARGET)
        self.player.max_mana = 8
        self.player.energy = 1
        self.act("play", index=0, target=HERO_TARGET)
        self.assertEqual((self.enemy.resolve, self.player.energy), (25, 0))

    def test_dormant_minion_is_untargetable_and_wakes_on_its_second_turn(self):
        sleeper = card("sleeper", "MINION",
                       "En sommeil pendant 2 tours. À son réveil, inflige 2 points de dégâts à tous les serviteurs adverses.",
                       3, 3)
        self.solo_engine([sleeper])
        self.player.hand = ["sleeper"]
        self.act("play", index=0)
        self.enemy.board = [Unit("runner", 2, 1)]
        self.act("end")
        with self.assertRaises(ValueError):
            self.act("play", index=0, target=0)
        self.act("end")
        self.assertEqual(self.player.board[0].dormant_remaining, 1)
        self.act("end")
        self.act("end")
        self.assertEqual(self.player.board[0].dormant_remaining, 0)
        self.assertFalse(self.player.board[0].ready)
        self.assertEqual(self.enemy.board, [])

    def test_choice_spends_corpses_only_for_the_selected_branch(self):
        colony = card("colony", "SPELL",
                      "Choix des armes : invoque deux fourmis 1/1 ou dépensez 2 cadavres pour infliger 4 points de dégâts à un serviteur.")
        self.solo_engine([colony], hero="DEATHKNIGHT")
        self.player.hand = ["colony", "colony"]
        self.enemy.board = [Unit("keeper", 2, 3)]
        with self.assertRaises(ValueError):
            self.act("play", index=0, option=1, target=0)
        self.player.corpses = 2
        self.act("play", index=0, option=0)
        self.assertEqual(self.player.corpses, 2)
        self.act("play", index=0, option=1, target=0)
        self.assertEqual(self.player.corpses, 0)
        self.assertEqual(self.enemy.board, [])

    def test_chaos_strike_and_spectral_sight_use_their_own_effects(self):
        strike = card("chaos", "SPELL", "Donne +2 ATQ à votre héros pendant ce tour. Vous piochez une carte.")
        sight = card("sight", "SPELL", "Vous piochez une carte. Marginal : vous en piochez une autre.")
        self.solo_engine([strike, sight], hero="DEMONHUNTER")
        self.player.hand = ["chaos", "sight"]
        remaining = len(self.player.deck)
        self.act("play", index=0)
        self.assertEqual((self.player.bonus_attack, len(self.player.deck)), (2, remaining - 1))
        self.act("play", index=0)
        self.assertEqual(len(self.player.deck), remaining - 3)
        self.act("hero_strike", target=HERO_TARGET)
        self.assertEqual(self.enemy.resolve, 28)
        self.act("end")
        self.assertEqual(self.player.bonus_attack, 0)

    def test_kayn_aura_stops_when_silenced(self):
        kayn = card("kayn", "MINION", "Charge\nLes attaques alliées ignorent Provocation.", 3, 5)
        kayn.mechanics = ["CHARGE"]
        silence = card("silence", "SPELL", "Réduit au Silence un serviteur.")
        self.solo_engine([kayn, silence], hero="DEMONHUNTER")
        self.player.hand = ["kayn", "silence"]
        self.player.board = [Unit("runner", 2, 1, ready=True)]
        self.enemy.board = [Unit("keeper", 2, 3)]
        self.act("play", index=0)
        self.assertTrue(self.engine.visible_to(0)["players"][0]["ignores_taunt"])
        self.act("strike", index=1, target=HERO_TARGET)
        self.act("play", index=0, target="own:1")
        self.assertFalse(self.engine.visible_to(0)["players"][0]["ignores_taunt"])
        with self.assertRaises(ValueError):
            self.act("strike", index=0, target=HERO_TARGET)

    def test_preparation_preserves_discount_on_invalid_cast_and_spends_it_once(self):
        prepare = card("preparation", "SPELL", "Le prochain sort que vous lancez pendant ce tour coûte (2) cristaux de moins.")
        blast = card("blast", "SPELL", "Inflige 3 points de dégâts.")
        blast.cost = 4
        self.solo_engine([prepare, blast], hero="ROGUE")
        self.player.hand = ["preparation", "blast", "blast"]
        self.player.energy = 3
        self.act("play", index=0)
        self.assertEqual(self.engine.visible_to(0)["players"][0]["hand_costs"], [2, 2])
        with self.assertRaises(ValueError):
            self.act("play", index=0)
        self.assertEqual(self.player.next_spell_discount, 2)
        self.act("play", index=0, target=HERO_TARGET)
        self.assertEqual((self.player.energy, self.enemy.resolve), (0, 27))
        self.assertEqual(self.engine.visible_to(0)["players"][0]["hand_costs"], [4])

    def test_dynamic_cost_counts_hand_before_the_card_leaves_it(self):
        atlas = card("atlas", "SPELL", "Vous piochez 3 cartes. Coûte (1) cristaux de moins pour chaque carte dans votre main.")
        atlas.cost = 5
        self.solo_engine([atlas], hero="WARLOCK")
        self.player.hand = ["atlas", "damage", "damage"]
        self.player.energy = 2
        self.assertEqual(self.engine.visible_to(0)["players"][0]["hand_costs"][0], 2)
        self.act("play", index=0)
        self.assertEqual((self.player.energy, len(self.player.hand)), (0, 5))

    def test_dirty_rat_summons_without_triggering_enemy_battlecry(self):
        rat = card("rat", "MINION", "Provocation. Cri de guerre : votre adversaire invoque un serviteur aléatoire de sa main.", 2, 6)
        rat.mechanics = ["TAUNT", "BATTLECRY"]
        novice = card("novice", "MINION", "Cri de guerre : vous piochez une carte.", 1, 1)
        self.solo_engine([rat, novice])
        self.player.hand = ["rat"]
        self.enemy.hand = ["novice"]
        remaining = len(self.enemy.deck)
        self.act("play", index=0)
        self.assertEqual([unit.card_id for unit in self.enemy.board], ["novice"])
        self.assertFalse(self.enemy.hand)
        self.assertEqual(len(self.enemy.deck), remaining)

    def test_catacombs_exclude_other_copies_and_expire_only_selected_card(self):
        catacombs = card("catacombs", "SPELL", "Découvre une autre carte de votre deck et la rend temporaire.")
        self.solo_engine([catacombs], hero="WARLOCK")
        self.player.hand = ["catacombs", "damage"]
        self.player.deck = ["catacombs", "damage"]
        self.act("play", index=0)
        state = self.engine.visible_to(0)
        self.assertEqual(state["choices"], ["damage"])
        self.assertTrue(state["temporary_choice"])
        self.assertFalse(self.engine.visible_to(1)["temporary_choice"])
        self.act("choose", index=0)
        selected = self.player.hand[-1]
        self.assertNotEqual(selected, "damage")
        self.assertTrue(self.engine.cards[selected].temporary)
        self.assertEqual(self.engine.cards[selected].spell, self.engine.cards["damage"].spell)
        self.act("end")
        self.assertEqual(self.player.hand, ["damage"])
        self.assertEqual(self.player.deck, ["catacombs"])

    def test_temporary_spell_uses_its_original_cost_and_effect(self):
        catacombs = card("catacombs", "SPELL", "Découvre une autre carte de votre deck et la rend temporaire.")
        self.solo_engine([catacombs], hero="WARLOCK")
        self.player.hand = ["catacombs"]
        self.player.deck = ["damage"]
        self.act("play", index=0)
        self.act("choose", index=0)
        self.act("play", index=0, target=HERO_TARGET)
        self.assertEqual((self.player.energy, self.enemy.resolve), (8, 27))
        self.assertFalse(self.player.hand)

    def test_mukla_gives_bananas_to_opponent_and_obeys_hand_limit(self):
        mukla = card("mukla", "MINION", "Cri de guerre : donne 2 bananes à votre adversaire.", 5, 5)
        self.solo_engine([mukla], hero="HUNTER")
        self.player.hand = ["mukla"]
        self.enemy.hand = ["damage"] * 9
        self.act("play", index=0)
        self.assertEqual(self.enemy.hand, ["damage"] * 9 + [BANANA])
        self.act("end")
        self.act("play", index=9, target=0)
        unit = self.player.board[0]
        self.assertEqual((unit.attack, unit.health, unit.max_health), (6, 6, 6))

    def test_anticipatory_strike_draws_only_a_minion_after_damage(self):
        strike = card("anticipate", "SPELL", "Inflige 3 points de dégâts. Si vous avez en main un serviteur coûtant (5) cristaux ou plus, vous piochez un serviteur.")
        large = card("large", "MINION", attack=4, health=5)
        large.cost = 5
        self.solo_engine([strike, large], hero="WARRIOR")
        self.player.hand = ["anticipate", "large"]
        self.player.deck = ["blade", "keeper", "damage"]
        self.act("play", index=0, target=HERO_TARGET)
        self.assertEqual(self.enemy.resolve, 27)
        self.assertEqual(self.player.hand, ["large", "keeper"])
        self.assertEqual(self.player.deck, ["blade", "damage"])

    def test_ysera_raises_both_caps_at_start_and_ramps_when_played(self):
        ysera = card("ysera", "MINION",
                     "Début de partie : augmente le maximum de mana des deux adversaires de 5.\n"
                     "Cri de guerre : vous gagnez 3 cristaux de mana.", 4, 5)
        cards = {**self.cards, "ysera": catalog_card(ysera)}
        deck = ("damage",) * 29 + ("ysera",)
        self.engine = DuelEngine([("Joueur", deck), ("IA", deck)], random.Random(1),
                                 crests=("MAGE", "HUNTER"), cards=cards, hearthstone=True)
        self.assertEqual(self.engine.visible_to(0)["mana_cap"], 20)
        self.act("mulligan", indices=[])
        self.engine.apply(1, {"kind": "mulligan", "indices": [], "revision": self.engine.revision})
        player, enemy = self.engine.players
        player.hand = ["ysera"]
        player.max_mana = player.energy = 10
        self.act("play", index=0)
        self.assertEqual((player.max_mana, player.energy, enemy.max_mana), (13, 12, 0))

    def test_crowd_control_checks_deck_threshold_and_resolves_between_waves(self):
        crowd = card("crowd", "SPELL",
                     "Inflige 2 points de dégâts à chaque serviteur deux fois. "
                     "Si votre deck contient 25 cartes ou plus, coûte (2) cristaux de moins.")
        crowd.cost = 5
        murmie = card("murmie", "MINION", "Réincarnation", 1, 1)
        murmie.mechanics = ["REBORN"]
        self.solo_engine([crowd, murmie])
        self.player.hand = ["murmie", "crowd", "crowd"]
        self.act("play", index=0)
        self.player.deck = ["damage"] * 25
        self.assertEqual(self.engine.visible_to(0)["players"][0]["hand_costs"], [3, 3])
        self.player.deck.pop()
        self.assertEqual(self.engine.visible_to(0)["players"][0]["hand_costs"], [5, 5])
        self.player.deck.append("damage")
        self.enemy.board = [Unit("keeper", 2, 3, shield=True)]
        self.act("play", index=0)
        self.assertEqual(self.player.board, [])
        self.assertEqual((self.enemy.board[0].health, self.player.energy), (1, 6))

    def test_armor_trigger_counts_armor_gained_then_lost_and_expires_next_turn(self):
        force = card("force", "SPELL",
                     "Inflige 3 points de dégâts à un serviteur. Si vous avez gagné de l’armure pendant ce tour, le détruit à la place.")
        self.solo_engine([force], hero="WARRIOR")
        self.player.hand = ["force", "force"]
        self.enemy.board = [Unit("keeper", 2, 3, shield=True), Unit("keeper", 2, 3, shield=True)]
        self.act("power")
        self.engine._damage_hero(self.player, 2)
        self.assertEqual(self.player.armor, 0)
        self.act("play", index=0, target=0)
        self.assertEqual(len(self.enemy.board), 1)
        self.act("end")
        self.act("end")
        self.act("play", index=0, target=0)
        self.assertEqual((self.enemy.board[0].health, self.enemy.board[0].shield), (3, False))

    def test_paladin_auras_track_their_own_timing(self):
        resistance = card("resist", "SPELL", "Les sorts de votre adversaire coûtent (1) cristaux de plus. Dure 2 tours adverses.")
        haste = card("haste", "SPELL", "Vous gagnez un cristal de mana temporaire au début de votre tour. Dure 3 tours.")
        dragons = card("dragons", "SPELL", "À la fin de votre tour, invoque un Dragon 3/5 avec Provocation. Dure 3 tours.")
        self.solo_engine([resistance, haste, dragons], hero="PALADIN")
        self.player.hand = ["resist", "haste", "dragons"]
        self.enemy.hand = ["damage"]
        for _ in range(3):
            self.act("play", index=0)
        for turn in range(3):
            self.act("end")
            self.assertEqual(len(self.player.board), turn + 1)
            self.assertEqual(self.engine.visible_to(1)["players"][1]["hand_costs"][0], 2 if turn < 2 else 1)
            self.act("end")
            self.assertEqual(self.player.energy, self.player.max_mana + 1)
        self.act("end")
        self.act("end")
        self.assertEqual(len(self.player.board), 3)
        self.assertEqual(self.player.energy, self.player.max_mana)

    def test_torch_returns_only_the_excess_damage_and_rejects_full_health(self):
        torch = card("torch", "SPELL",
                     "Inflige 8 points de dégâts à un serviteur blessé. Ce sort revient dans votre main avec l’excédent de dégâts.")
        self.solo_engine([torch], hero="WARRIOR")
        self.player.hand = ["torch"]
        self.enemy.board = [Unit("keeper", 2, 3), Unit("keeper", 2, 2, shield=True)]
        with self.assertRaises(ValueError):
            self.act("play", index=0, target=0)
        self.assertEqual(self.player.energy, 10)
        self.enemy.board[0].health = 2
        self.act("play", index=0, target=0)
        returned = self.player.hand[0]
        self.assertEqual(self.engine.cards[returned].spell.amount, 6)
        self.assertEqual(self.engine.cards["torch"].spell.amount, 8)
        self.act("play", index=0, target=0)
        self.assertFalse(self.player.hand)
        self.assertEqual((self.enemy.board[0].health, self.enemy.board[0].shield), (2, False))

    def test_setesh_converts_remaining_armor_after_two_own_turns(self):
        setesh = card("setesh", "MINION",
                      "Cri de guerre : vous gagnez 20 points d’armure. Dans 2 tours, convertit votre total d’armure en un golem avec Provocation et aux caractéristiques équivalentes.",
                      6, 6)
        self.solo_engine([setesh], hero="WARRIOR")
        self.player.hand = ["setesh"]
        self.act("play", index=0)
        self.assertEqual(self.player.armor, 20)
        self.engine._damage_hero(self.player, 7)
        self.act("end")
        self.act("end")
        self.assertEqual((self.player.armor, len(self.player.board)), (13, 1))
        self.player.board[0].health = 0
        self.engine._resolve_deaths()
        self.act("end")
        self.act("end")
        self.assertEqual(self.player.armor, 0)
        golem = self.player.board[0]
        self.assertEqual((golem.attack, golem.health), (13, 13))
        self.assertTrue(self.engine.cards[golem.card_id].guard)

    def test_geddon_instead_of_draw_burns_offers_and_discounts_only_the_chosen_copy(self):
        geddon = card("geddon", "MINION",
                      "Cri de guerre : à chaque tour, au lieu de piocher, vous découvrez une carte de votre deck. Elle coûte (3) cristaux de moins. Détruit les deux autres choix.",
                      7, 7)
        large = card("large", "MINION", attack=4, health=5)
        large.cost = 6
        self.solo_engine([geddon, large], hero="WARRIOR")
        self.player.hand = ["geddon", "large"]
        self.player.deck = ["damage", "blade", "large"]
        self.act("play", index=0)
        self.act("end")
        self.act("end")
        visible = self.engine.visible_to(0)
        self.assertCountEqual(visible["choices"], ["damage", "blade", "large"])
        self.assertEqual((visible["choice_discount"], len(self.player.hand)), (3, 1))
        self.act("choose", index=visible["choices"].index("large"))
        self.assertEqual(self.player.deck, [])
        self.assertEqual(self.engine.visible_to(0)["players"][0]["hand_costs"], [6, 3])
        self.act("end")
        self.act("end")
        self.assertEqual(self.player.fatigue, 1)

    def test_hogger_duplicates_other_legendary_cards_once_at_opening(self):
        hogger = card("hogger", "MINION",
                      "Provocation\nDébut de partie : duplique toutes les autres cartes légendaires de votre deck.",
                      4, 5)
        hogger.mechanics = ["TAUNT"]
        hogger.rarity = "LEGENDARY"
        champion = card("champion", "MINION", attack=1, health=1)
        champion.rarity = "LEGENDARY"
        cards = {**self.cards, "hogger": catalog_card(hogger), "champion": catalog_card(champion)}
        deck = ("hogger", "champion", "damage", "blade", "damage")
        self.engine = DuelEngine([("Joueur", deck), ("IA", ("damage",) * 5)], random.Random(1),
                                 crests=("WARRIOR", "HUNTER"), cards=cards, hearthstone=True)
        player = self.engine.players[0]
        opening = player.deck + player.hand
        self.assertCountEqual([self.engine.cards[key].art_id or key for key in opening], [*deck, "champion"])
        self.assertEqual(sum(self.engine.cards[key].added_to_deck for key in opening), 1)

    def test_sigil_and_emblem_resolve_on_next_own_turn(self):
        sigil = card("sigil", "SPELL",
                     "Au début de votre prochain tour, inflige 6 points de dégâts répartis de façon aléatoire entre chaque adversaire.")
        emblem = card("emblem", "SPELL", "Au début de votre prochain tour, invoque un Naga 3/3 avec Provocation.")
        self.solo_engine([sigil, emblem], hero="DEMONHUNTER")
        self.player.hand = ["sigil", "emblem"]
        self.act("play", index=0)
        self.act("play", index=0)
        self.act("end")
        self.assertEqual(self.enemy.resolve, 30)
        self.assertEqual(self.player.board, [])
        self.act("end")
        naga, = self.player.board
        self.assertEqual((self.enemy.resolve, naga.attack, naga.health), (24, 3, 3))
        self.assertFalse(naga.ready)
        self.assertEqual(self.player.next_turn_effects, [])

    def test_ornithosaur_discards_only_its_linked_copy(self):
        bird = card("bird", "MINION",
                    "Cri de guerre : vous piochez une carte. Râle d’agonie : vous vous en défaussez.", 2, 1)
        self.solo_engine([bird])
        self.player.hand = ["damage", "bird"]
        self.player.deck = ["damage"]
        self.act("play", index=1)
        linked = self.player.board[0].linked_hand_card
        self.assertEqual(self.player.hand, ["damage", linked])
        self.player.board[0].health = 0
        self.engine._resolve_deaths()
        self.assertEqual(self.player.hand, ["damage"])

    def test_dracorex_splashes_other_minions_using_its_attack(self):
        dracorex = card("draco", "MINION",
                        "Ruée\nUne fois que ce serviteur a attaqué un serviteur adverse, il inflige des dégâts à TOUS les autres serviteurs adverses.",
                        5, 12)
        dracorex.mechanics = ["RUSH"]
        self.solo_engine([dracorex], hero="WARRIOR")
        self.player.hand = ["draco"]
        self.enemy.board = [Unit("keeper", 2, 3), Unit("keeper", 2, 9), Unit("keeper", 2, 3, shield=True)]
        self.act("play", index=0)
        self.player.board[0].attack = 7
        self.act("strike", index=0, target=0)
        self.assertEqual([unit.health for unit in self.enemy.board], [2, 3])
        self.assertFalse(self.enemy.board[1].shield)
        self.assertEqual(self.enemy.resolve, 30)

    def test_cult_tax_changes_only_opponent_spells_for_one_turn(self):
        cult = card("cult", "MINION",
                    "Cri de guerre : les sorts de votre adversaire coûtent (1) cristaux de plus au prochain tour.", 3, 2)
        self.solo_engine([cult])
        self.player.hand = ["cult"]
        self.enemy.hand = ["blade", "damage"]
        self.act("play", index=0)
        self.act("end")
        self.assertEqual(self.engine.visible_to(1)["players"][1]["hand_costs"][:2], [1, 2])
        self.act("end")
        self.act("end")
        self.assertEqual(self.engine.visible_to(1)["players"][1]["hand_costs"][:2], [1, 1])

    def test_maiev_buffs_and_sleeps_the_next_minion_until_own_turn(self):
        maiev = card("maiev", "MINION",
                     "Une fois que vous avez joué un serviteur, lui donne +3/+3 et le fait entrer en sommeil pendant 1 tour.", 1, 3)
        self.solo_engine([maiev])
        self.player.hand = ["maiev", "keeper"]
        self.act("play", index=0)
        self.act("play", index=0)
        maiev_unit, sleeping = self.player.board
        self.assertEqual(maiev_unit.dormant_remaining, 0)
        self.assertEqual((sleeping.attack, sleeping.health, sleeping.dormant_remaining), (5, 6, 1))
        self.act("end")
        self.act("end")
        self.assertFalse(sleeping.dormant_remaining)
        self.assertEqual(sleeping.health, 6)

    def test_sun_reckoning_token_is_drawn_as_an_added_spell_and_has_lifesteal(self):
        sun = card("sun", "SPELL", "Inflige 1 point de dégâts à chaque serviteur adverse. Place la carte Rétorsion finale dans votre deck.")
        scales = card("scales", "SPELL",
                      "Vous piochez un sort qui se trouvait dans votre deck en début de partie et un sort qui ne s’y trouvait pas.")
        self.solo_engine([sun, scales], hero="PALADIN")
        self.player.hand = ["sun", "scales"]
        self.player.deck = ["damage", "keeper"]
        self.player.resolve = 12
        self.enemy.board = [Unit("keeper", 2, 3), Unit("keeper", 2, 3, shield=True)]
        self.act("play", index=0)
        self.assertIn(FINAL_RECKONING, self.player.deck)
        self.act("play", index=0)
        self.assertEqual(self.player.hand, ["damage", FINAL_RECKONING])
        self.act("play", index=1)
        self.assertEqual(self.enemy.board, [])
        self.assertEqual(self.player.resolve, 18)

    def test_judgment_changes_only_drawn_minions_and_silence_reveals_base_stats(self):
        judgment = card("judgment", "SPELL", "Vous piochez 3 cartes. Si des serviteurs sont piochés, porte leur ATQ et leurs PV à 2.")
        self.solo_engine([judgment], hero="PALADIN")
        self.player.hand = ["judgment", "keeper"]
        self.player.deck = ["damage", "keeper", "blade"]
        self.act("play", index=0)
        unchanged, weapon, modified, spell = self.player.hand
        self.assertEqual((unchanged, weapon, spell), ("keeper", "blade", "damage"))
        self.assertNotEqual(modified, unchanged)
        self.act("play", index=2)
        unit = self.player.board[0]
        self.assertEqual((unit.attack, unit.health), (2, 2))
        self.engine._silence(unit)
        self.assertEqual((unit.attack, unit.health), (2, 3))

    def test_march_uses_available_mana_and_soldier_has_divine_shield(self):
        march = card("march", "SPELL",
                     "Les nombres sur cette carte sont égaux au montant de cristaux de mana qu’il vous reste. Invoque un soldat 1/1 avec Bouclier divin.")
        self.solo_engine([march], hero="PALADIN")
        self.player.hand = ["march"]
        self.player.energy = 7
        self.assertEqual(self.engine.visible_to(0)["players"][0]["hand_costs"], [7])
        self.act("play", index=0)
        soldier = self.player.board[0]
        self.assertEqual((self.player.energy, soldier.attack, soldier.health, soldier.shield), (0, 7, 7, True))

    def test_oathbinder_uses_only_holy_spells_and_expires(self):
        aura = card("oath", "SPELL",
                    "Une fois que vous avez lancé un sort du sacré, invoque un soldat aux caractéristiques équivalentes à son coût et avec Bouclier divin. Dure 3 tours.")
        holy = card("holy", "SPELL", "Vous gagnez 2 points d’armure.")
        holy.cost = 2
        holy.spell_school = "HOLY"
        self.solo_engine([aura, holy], hero="PALADIN")
        self.player.hand = ["oath", "damage", "holy", "holy"]
        self.act("play", index=0)
        self.act("play", index=0, target=HERO_TARGET)
        self.assertEqual(self.player.board, [])
        self.act("play", index=0)
        self.assertEqual((self.player.board[0].attack, self.player.board[0].shield), (2, True))
        for _ in range(3):
            self.act("end")
            self.act("end")
        self.act("play", index=0)
        self.assertEqual(len(self.player.board), 1)

    def test_amitut_copies_only_holy_spells_and_casts_copies_before_replacement_draw(self):
        amitut = card("BE_143", "MINION",
                      "<b>Provocation</b>\n<b>Cri de guerre :</b> pour chaque sort du sacré dans votre deck, "
                      "y place une copie avec <b>Jouée quand piochée</b>.", 3, 5)
        holy = card("holy", "SPELL", "Vous gagnez 2 points d’armure.")
        holy.spell_school = "HOLY"
        self.solo_engine([amitut, holy], hero="PALADIN")
        self.player.hand = ["BE_143"]
        self.player.deck = ["holy", "damage", "holy"]
        self.act("play", index=0)
        copies = [key for key in self.player.deck if self.engine.cards[key].cast_when_drawn]
        self.assertEqual(len(copies), 2)
        self.assertTrue(all(self.engine.cards[key].added_to_deck for key in copies))
        self.assertEqual(self.player.deck.count("holy"), 2)
        self.assertEqual(self.player.deck.count("damage"), 1)
        self.player.deck = ["holy", *copies]
        self.player.oathbinder_auras = [1]
        self.engine._draw(self.player)
        self.assertEqual((self.player.armor, self.player.hand, self.player.energy), (4, ["holy"], 9))
        self.assertEqual(len(self.player.board), 3)

    def test_ursol_uses_highest_cost_spell_for_three_end_turns(self):
        ursol = card("EDR_259", "MINION",
                     "Cri de guerre : lance le sort au coût le plus élevé de votre main sous forme d’aura "
                     "qui dure pendant 3 tours.", 7, 7)
        holy = card("holy", "SPELL", "Vous gagnez 2 points d’armure.")
        holy.cost = 5
        holy.spell_school = "HOLY"
        self.solo_engine([ursol, holy], hero="PALADIN")
        self.player.hand = ["damage", "EDR_259", "holy"]
        self.player.oathbinder_auras = [1]
        self.act("play", index=1)
        self.assertEqual((self.player.hand, self.player.armor), (["damage"], 0))
        for expected in (2, 4, 6, 6):
            self.act("end")
            self.assertEqual(self.player.armor, expected)
            self.act("end")
        self.assertEqual(self.player.spell_auras, [])
        self.assertEqual(len(self.player.board), 2)

    def test_halls_lifesteal_ignores_absorbed_damage_and_summons_without_battlecry(self):
        halls = card("BE_183", "SPELL",
                     "<b>Vol de vie</b>\nInflige $8 points de dégâts répartis de façon aléatoire entre "
                     "les adversaires. Invoque un serviteur à 8 cristaux.")
        recruit = card("recruit", "MINION", "Cri de guerre : vous piochez une carte.", 6, 6)
        recruit.cost = 8
        self.solo_engine([halls, recruit], hero="PALADIN")
        self.engine.summon_pools[8] = ("recruit",)
        self.engine.rng.choice = lambda candidates: candidates[0]
        self.enemy.board = [Unit("recruit", 1, 1, shield=True)]
        self.enemy.armor = 2
        self.player.resolve = 12
        self.player.hand = ["BE_183"]

        self.act("play", index=0)

        self.assertEqual((self.enemy.resolve, self.enemy.armor, self.enemy.board), (26, 0, []))
        self.assertEqual(self.player.resolve, 19)
        self.assertEqual([unit.card_id for unit in self.player.board], ["recruit"])
        self.assertEqual(self.player.hand, [])

    def test_halls_filters_unhandled_cards_from_its_generated_pool(self):
        halls = card("BE_183", "SPELL", "Vol de vie. Inflige 8 points de dégâts répartis de façon aléatoire "
                     "entre les adversaires. Invoque un serviteur à 8 cristaux.")
        supported = card("supported", "MINION", "", 6, 6)
        unsupported = card("unsupported", "MINION", "Modifie les règles du jeu.", 6, 6)
        supported.cost = unsupported.cost = 8
        colossal = card("colossal", "MINION", "Colossal +2", 6, 6)
        colossal.cost = 8
        colossal.mechanics = ["COLOSSAL"]
        deck = Deck(0, "Test", "MAGE", [halls.id])
        catalog = {entry.id: entry for entry in (halls, supported, unsupported, colossal)}

        cards, issues, pools = inspect_deck(deck, catalog)

        self.assertNotIn(halls.id, issues)
        self.assertEqual(pools, {8: (supported.id,)})
        self.assertNotIn(unsupported.id, cards)
        del catalog[unsupported.id]
        cards, issues, pools = inspect_deck(deck, catalog)
        self.assertNotIn(halls.id, issues)
        self.assertIn(supported.id, cards)
        self.assertEqual(pools, {8: (supported.id,)})

    def test_primordial_drake_damages_both_boards_except_itself(self):
        drake = card("CORE_UNG_848", "MINION",
                     "Provocation\nCri de guerre :& inflige 2 points de dégâts à tous les autres serviteurs.", 4, 8)
        self.solo_engine([drake])
        self.player.board = [Unit(drake.id, 4, 8)]
        self.enemy.board = [Unit(drake.id, 4, 8)]
        self.player.hand = [drake.id]

        self.act("play", index=0, target=0)

        self.assertEqual([unit.health for unit in self.player.board], [8, 6])
        self.assertEqual(self.enemy.board[0].health, 6)
        self.assertEqual(self.enemy.resolve, 30)

    def test_deathrattles_restore_armor_and_place_a_fresh_copy_at_bottom(self):
        forgefiend = card("CORE_SW_068", "MINION", "Provocation\nRâle d’agonie : gagne 8 points d’armure.", 8, 8)
        walker = card("EDR_978", "MINION",
                      "Provocation\nRâle d’agonie : place un arpenteur des prairies au fond de votre deck. "
                      "Il coûte (1) cristaux.", 8, 8)
        self.solo_engine([forgefiend, walker])
        self.player.deck = ["damage"]
        buffed = self.engine._variant(walker.id, attack=12, health=12)
        self.player.board = [Unit(forgefiend.id, 8, 0), Unit(buffed, 12, 0)]

        self.engine._resolve_deaths()

        self.assertEqual(self.player.armor, 8)
        self.assertEqual(self.player.deck[-1], "damage")
        copy = self.engine.cards[self.player.deck[0]]
        self.assertEqual((copy.cost, copy.attack, copy.health, copy.art_id), (1, 8, 8, walker.id))

    def test_conditional_attack_matches_snapshot_and_simultaneous_retaliation(self):
        wounded = card("CORE_EX1_414", "MINION", "Charge\nA +6 ATQ s’il est blessé.", 4, 9)
        defending = card("TLC_605", "MINION", "Provocation, Vol de vie\nA +6 ATQ pendant le tour de votre adversaire.",
                         2, 12)
        defending.mechanics = ["TAUNT", "LIFESTEAL"]
        self.solo_engine([wounded, defending])
        attacker = Unit(wounded.id, 4, 8, ready=True)
        defender = Unit(defending.id, 2, 12)
        self.player.board = [attacker]
        self.enemy.board = [defender]
        self.enemy.resolve = 12

        snapshot = self.engine.visible_to(0)["players"]
        self.assertEqual([side["board"][0]["attack"] for side in snapshot], [10, 8])
        self.act("strike", index=0, target=0)
        self.assertEqual((self.player.board, defender.health, self.enemy.resolve), ([], 2, 20))
        self.act("end")
        self.assertEqual(self.engine.visible_to(1)["players"][1]["board"][0]["attack"], 2)

    def test_dormant_discount_also_checks_opposing_board_and_end_turn_damage_skips_it(self):
        serpent = card("TIME_022", "MINION",
                       "Ruée\nCoûte (4) cristaux de moins si un serviteur est en sommeil.", 6, 6)
        serpent.cost = 8
        asphyxiodon = card("DINO_132", "MINION", "Provocation\nÀ la fin de votre tour,& inflige "
                           "5 points de dégâts à un serviteur adverse aléatoire.", 6, 12)
        self.solo_engine([serpent, asphyxiodon])
        self.player.hand = [serpent.id]
        sleeper = Unit(serpent.id, 6, 6, dormant_remaining=2)
        enemy = Unit(serpent.id, 6, 6)
        self.enemy.board = [sleeper, enemy]
        self.player.board = [Unit(asphyxiodon.id, 6, 12)]

        self.assertEqual(self.engine.visible_to(0)["players"][0]["hand_costs"], [4])
        self.act("end")
        self.assertEqual((sleeper.health, enemy.health), (6, 1))
        self.enemy.board.remove(sleeper)
        self.assertEqual(self.engine.visible_to(0)["players"][0]["hand_costs"], [8])

    def test_seismopod_buffs_minions_in_both_zones_without_changing_printed_stats(self):
        seismopod = card("DINO_421", "MINION", "Provocation, Insaisissable\nRâle d’agonie :& donne +3/+3 "
                         "à chaque serviteur dans votre main et votre deck.", 7, 7)
        self.solo_engine([seismopod])
        self.player.hand = ["damage", seismopod.id]
        self.player.deck = [seismopod.id, "damage"]
        self.player.board = [Unit(seismopod.id, 7, 0)]

        self.engine._resolve_deaths()

        self.assertEqual((self.player.hand[0], self.player.deck[1]), ("damage", "damage"))
        for key in (self.player.hand[1], self.player.deck[0]):
            buffed = self.engine.cards[key]
            self.assertEqual((buffed.attack, buffed.health, buffed.printed_stats), (10, 10, (7, 7)))

    def test_tirion_replaces_weapon_and_triggers_its_deathrattle(self):
        tirion = card("CORE_EX1_383", "MINION",
                      "Bouclier divin, Provocation\nRâle d’agonie :& vous équipe de Porte-Cendres 5/3.", 8, 8)
        weapon = card("old_weapon", "WEAPON", "Râle d’agonie : gagne 2 points d’armure.", 1, 1)
        self.solo_engine([tirion, weapon], hero="PALADIN")
        self.player.hand = [weapon.id]
        self.act("play", index=0)
        self.player.board = [Unit(tirion.id, 8, 0)]

        self.engine._resolve_deaths()
        self.assertEqual((self.player.weapon_attack, self.player.durability, self.player.armor), (5, 3, 2))
        self.act("hero_strike", target=HERO_TARGET)
        self.assertEqual((self.enemy.resolve, self.player.durability), (25, 2))

    def test_boneguard_commander_only_spends_corpses_with_space_for_a_footman(self):
        commander = card("CORE_RLK_506", "MINION", "Provocation\nCri de guerre : jusqu’à 6 cadavres reprennent vie "
                         "et deviennent des fantassins ressuscités 1/3 avec Provocation.", 8, 8)
        self.solo_engine([commander], hero="DEATHKNIGHT")
        self.player.board = [Unit(commander.id, 8, 8) for _ in range(5)]
        self.player.hand = [commander.id]
        self.player.corpses = 4

        self.act("play", index=0)

        footman = self.player.board[-1]
        self.assertEqual((len(self.player.board), self.player.corpses, footman.attack, footman.health), (7, 3, 1, 3))
        self.assertTrue(self.engine.cards[footman.card_id].guard)

    def test_stone_trogg_checks_whether_the_target_survives(self):
        trogg = card("BE_994", "MINION", "Cri de guerre : inflige 6 points de dégâts à un serviteur. "
                     "S’il survit,& gagne +6 PV et Provocation.", 6, 6)
        self.solo_engine([trogg])
        self.player.hand = [trogg.id, trogg.id]
        self.enemy.board = [Unit(trogg.id, 6, 7)]

        self.act("play", index=0, target=0)
        self.act("play", index=0, target=0)

        self.assertEqual(self.enemy.board, [])
        self.assertEqual([(unit.health, unit.granted_taunt) for unit in self.player.board], [(12, True), (6, False)])

    def test_zerontu_gains_stats_only_from_minions_that_fit(self):
        zerontu = card("BE_790", "MINION", "Provocation\nCri de guerre : invoque trois serviteurs ayant "
                      "respectivement 0, 1 et 2 ATQ de votre deck. Gagne leurs caractéristiques.", 3, 3)
        recruits = [card(f"recruit{attack}", "MINION", "", attack, attack + 2) for attack in range(3)]
        self.solo_engine([zerontu, *recruits], hero="PRIEST")
        self.player.hand = [zerontu.id]
        self.player.deck = ["damage", *(recruit.id for recruit in recruits)]
        self.player.board = [Unit(zerontu.id, 3, 3) for _ in range(4)]

        self.act("play", index=0)

        self.assertEqual([(unit.attack, unit.health) for unit in self.player.board[-3:]], [(4, 8), (0, 2), (1, 3)])
        self.assertEqual(self.player.deck, ["damage", recruits[2].id])

    def test_herenn_fight_deals_simultaneous_damage_and_resolves_both_deathrattles(self):
        herenn = card("TLC_810", "MINION", "Cri de guerre : invoque deux serviteurs avec Râle d’agonie "
                      "de votre deck. Ils s’affrontent !", 8, 6)
        recruit = card("recruit", "MINION", "Râle d’agonie : gagne 2 points d’armure.", 3, 2)
        self.solo_engine([herenn, recruit], hero="DEATHKNIGHT")
        self.player.hand = [herenn.id]
        self.player.deck = [recruit.id, "damage", recruit.id]

        self.act("play", index=0)

        self.assertEqual(self.player.deck, ["damage"])
        self.assertEqual([unit.card_id for unit in self.player.board], [herenn.id])
        self.assertEqual((self.player.armor, self.player.corpses), (4, 2))

    def test_goliath_counts_combo_cards_even_if_their_bonus_did_not_activate(self):
        aqir = card("BE_721", "MINION", "Coûte (2) cristaux de moins pour chaque carte avec Combo jouée "
                    "pendant ce tour. Cri de guerre : vous piochez 2 cartes.", 8, 8)
        aqir.cost = 8
        combo = card("combo", "SPELL", "Vous gagnez 1 point d’armure. Combo : vous piochez une carte.")
        self.solo_engine([aqir, combo], hero="ROGUE")
        self.player.hand = [combo.id, aqir.id]

        self.act("play", index=0)
        self.assertEqual(self.engine.visible_to(0)["players"][0]["hand_costs"], [6])
        self.act("end")
        self.act("end")
        self.assertEqual(self.engine.visible_to(0)["players"][0]["hand_costs"][0], 8)

    def test_ancient_returns_only_the_minions_it_devoured_without_drawing(self):
        ancient = card("EDR_494", "MINION",
                       "À la fin de votre tour, engloutit un serviteur dans votre deck et gagne ses caractéristiques.\n"
                       "Râle d’agonie : ajoute les serviteurs engloutis dans votre main.", 4, 4)
        victim = card("victim", "MINION", "", 2, 3)
        self.solo_engine([ancient, victim])
        self.player.deck = ["damage", victim.id]
        self.player.hand = []
        unit = Unit(ancient.id, 4, 4)
        self.player.board = [unit]

        self.act("end")
        self.assertEqual((unit.attack, unit.health, self.player.deck), (6, 7, ["damage"]))
        unit.health = 0
        self.engine._resolve_deaths()
        self.assertEqual((self.player.hand, self.player.deck), ([victim.id], ["damage"]))

    def test_ammunae_duplicates_played_deathrattles_and_anubarak_returns(self):
        ammunae = card("BE_852", "MINION", "Cri de guerre : pendant le reste de la partie, une fois que vous avez "
                      "joué un serviteur avec Râle d’agonie, en invoque une copie.", 6, 6)
        anubarak = card("WON_076", "MINION", "Râle d’agonie : invoque un nérubien 4/4 avec\n"
                      "« Râle d’agonie : invoque Anub’arak. »", 8, 4)
        self.solo_engine([ammunae, anubarak])
        self.player.hand = [ammunae.id, anubarak.id]
        self.act("play", index=0)
        self.player.board[0].health = 0
        self.engine._resolve_deaths()
        self.act("play", index=0)
        self.assertEqual([unit.card_id for unit in self.player.board], [anubarak.id] * 2)

        self.player.board[0].health = 0
        self.engine._resolve_deaths()
        token = self.player.board[-1]
        self.assertEqual((token.attack, token.health), (4, 4))
        token.health = 0
        self.engine._resolve_deaths()
        self.assertEqual([unit.card_id for unit in self.player.board], [anubarak.id] * 2)

    def test_bronze_keeper_summons_shielded_dragon_only_with_board_space(self):
        keeper = card("CATA_476", "MINION", "À la fin de votre tour,& invoque un Dragon élémentaire 6/6 "
                      "avec Bouclier divin.", 6, 6)
        self.solo_engine([keeper])
        self.player.board = [Unit(keeper.id, 6, 6) for _ in range(6)]

        self.act("end")
        dragon = self.player.board[-1]
        self.assertEqual((len(self.player.board), dragon.attack, dragon.health, dragon.shield), (7, 6, 6, True))

    def test_ragnaros_places_one_appendage_on_each_side_and_triggers_both_without_killing_them(self):
        ragnaros = card("CATA_150", "MINION",
                        "Colossal +2\nÀ la fin de votre tour, déclenche les Râles d’agonie de vos serviteurs.", 8, 8)
        self.solo_engine([ragnaros], hero="WARRIOR")
        self.player.hand = [ragnaros.id]
        self.player.heralds = 2

        self.act("play", index=0)

        left, body, right = self.player.board
        self.assertEqual(body.card_id, ragnaros.id)
        self.assertEqual([self.engine.cards[limb.card_id].art_id for limb in (left, right)],
                         ["CATA_150t", "CATA_150t1"])
        self.assertEqual([(limb.attack, limb.health) for limb in (left, right)], [(4, 2), (4, 2)])
        self.act("end")
        self.assertEqual((self.enemy.resolve, len(self.player.board), self.player.friendly_deaths), (22, 3, 0))

    def test_herald_from_weapon_and_minion_improves_new_soldier_and_respects_board_limit(self):
        axe = card("CATA_580", "WEAPON", "Cri de guerre : convoque {0}.", 2, 2)
        ravager = card("CATA_160", "MINION", "Cri de guerre : convoque {0}. Confère Ruée au soldat.", 4, 4)
        ragnaros = card("CATA_150", "MINION",
                        "Colossal +2\nÀ la fin de votre tour, déclenche les Râles d’agonie de vos serviteurs.", 8, 8)
        self.solo_engine([axe, ravager, ragnaros], hero="WARRIOR")
        self.player.hand = [axe.id, ravager.id, ragnaros.id]
        self.player.board = [Unit(ravager.id, 4, 4) for _ in range(2)]

        self.act("play", index=0)
        self.act("play", index=0)
        first, second = self.player.board[2], self.player.board[-1]
        self.assertEqual((first.attack, first.health, first.ready), (2, 1, False))
        self.assertEqual((second.attack, second.health, second.ready), (2, 1, True))
        self.act("play", index=0)
        self.assertEqual(len(self.player.board), 7)
        self.assertEqual(self.engine.cards[self.player.board[-2].card_id].art_id, "CATA_150t")

    def test_aessina_counts_friendly_deaths_outside_death_knight(self):
        aessina = card("EDR_430", "MINION", "Cri de guerre : si 20 serviteurs alliés sont morts pendant cette partie, "
                       "inflige 20 points de dégâts répartis entre l’ensemble des adversaires.@ "
                       "<i>(Encore {0} !)</i>@ <i>(Prêt !)</i>", 5, 5)
        self.solo_engine([aessina], hero="DRUID")
        self.player.hand = [aessina.id, aessina.id]
        self.player.friendly_deaths = 19
        self.act("play", index=0)
        self.assertEqual(self.enemy.resolve, 30)
        self.player.board[0].health = 0
        self.engine._resolve_deaths()
        self.act("play", index=0)
        self.assertEqual((self.enemy.resolve, self.player.corpses), (10, 1))

    def test_azshara_unlocks_second_hero_attack_after_first_and_loses_it_when_silenced(self):
        azshara = card("CATA_151", "MINION",
                       "Colossal : +2\nVotre héros ou héroïne a Furie des vents.", 8, 8)
        self.solo_engine([azshara], hero="DEMONHUNTER")
        self.player.hand = [azshara.id]
        self.player.bonus_attack = 1

        self.act("hero_strike", target=HERO_TARGET)
        self.assertTrue(self.engine.visible_to(0)["players"][0]["hero_attacked"])
        self.act("play", index=0)

        left, body, right = self.player.board
        self.assertEqual([self.engine.cards[limb.card_id].art_id for limb in (left, right)],
                         ["CATA_151t", "CATA_151t1"])
        self.assertEqual(self.player.bonus_attack, 3)
        self.assertFalse(self.engine.visible_to(0)["players"][0]["hero_attacked"])
        self.engine._silence(body)
        with self.assertRaises(ValueError):
            self.act("hero_strike", target=HERO_TARGET)
        body.silenced = False
        self.act("hero_strike", target=HERO_TARGET)
        with self.assertRaises(ValueError):
            self.act("hero_strike", target=HERO_TARGET)
        self.assertEqual(self.enemy.resolve, 26)

    def test_fel_infusion_grants_temporary_attack_and_hero_lifesteal(self):
        infusion = card("CATA_530", "SPELL", "Convoque {0}. Votre héros ou héroïne a Vol de vie pendant ce tour.")
        self.solo_engine([infusion], hero="DEMONHUNTER")
        self.player.hand = [infusion.id]
        self.player.heralds = 1
        self.player.resolve = 12

        self.act("play", index=0)
        self.act("hero_strike", target=HERO_TARGET)
        self.assertEqual((self.player.resolve, self.enemy.resolve), (13, 29))
        self.act("end")
        self.assertEqual((self.player.bonus_attack, self.player.hero_lifesteal), (0, False))

    def test_togwaggle_shuffles_both_hands_without_changing_their_sizes(self):
        smuggler = card("JAIL_852", "MINION",
                        "Cri de guerre : mélange ensemble les mains des deux adversaires.", 5, 5)
        self.solo_engine([smuggler])
        self.player.hand = [smuggler.id, "damage"]
        self.enemy.hand = ["blade", "damage", "blade"]
        self.engine.rng.shuffle = lambda cards: cards.reverse()

        self.act("play", index=0)

        self.assertEqual(self.player.hand, ["blade"])
        self.assertEqual(self.enemy.hand, ["damage", "blade", "damage"])

    def test_toru_jars_replace_only_minions_and_release_unbuffed_originals(self):
        toru = card("TLC_841", "MINION", "Cri de guerre : place chaque serviteur de votre main dans des bocaux "
                    "0/1 coûtant (1) cristal. Les bocaux doivent être brisés pour libérer les serviteurs !", 7, 7)
        recruit = card("jar_recruit", "MINION", "Cri de guerre : vous piochez une carte.", 2, 3)
        self.solo_engine([toru, recruit], hero="DEMONHUNTER")
        buffed = self.engine._variant(recruit.id, attack=5, health=6)
        self.player.hand = [toru.id, "damage", buffed]

        self.act("play", index=0)
        self.assertEqual(self.player.hand[0], "damage")
        jar = self.engine.cards[self.player.hand[1]]
        self.assertEqual((jar.cost, jar.attack, jar.health), (1, 0, 1))
        self.act("play", index=1)
        self.player.board[-1].health = 0
        self.engine._resolve_deaths()
        released = self.player.board[-1]
        self.assertEqual((released.card_id, released.attack, released.health), (recruit.id, 2, 3))
        self.assertEqual(self.player.hand, ["damage"])

    def test_willow_summons_hand_first_and_leaves_deck_intact_when_board_fills(self):
        willow = card("CORE_SCH_181", "MINION",
                      "Cri de guerre : invoque un Démon aléatoire de votre main et de votre deck.", 5, 5)
        demon = card("demon", "MINION", "", 3, 3)
        demon.minion_types = ("DEMON", "BEAST")
        self.solo_engine([willow, demon], hero="WARLOCK")
        self.player.hand = [willow.id, demon.id]
        self.player.deck = ["damage", demon.id]
        self.player.board = [Unit(willow.id, 5, 5) for _ in range(5)]

        self.act("play", index=0)

        self.assertEqual(self.player.board[-1].card_id, demon.id)
        self.assertEqual(self.player.hand, [])
        self.assertEqual(self.player.deck, ["damage", demon.id])

    def test_disciple_repeats_once_per_dragon_and_never_targets_itself(self):
        disciple = card("TIME_EVENT_301", "MINION", "Cri de guerre : détruit un autre serviteur aléatoire. "
                        "Recommence pour chaque Dragon que vous avez en main.", 6, 6)
        dragon = card("dragon", "MINION", "", 4, 4)
        dragon.minion_types = ("DRAGON",)
        self.solo_engine([disciple, dragon])
        self.player.hand = [disciple.id, dragon.id, "damage"]
        self.player.board = [Unit(dragon.id, 4, 4)]
        self.enemy.board = [Unit(dragon.id, 4, 4)]

        self.act("play", index=0)

        self.assertEqual([unit.card_id for unit in self.player.board], [disciple.id])
        self.assertEqual(self.enemy.board, [])
        self.assertEqual(self.player.hand, [dragon.id, "damage"])

    def test_windpeak_wyrm_checks_previous_own_turn_and_can_target_a_hero(self):
        wyrm = card("TLC_600", "MINION", "Cri de guerre : inflige 5 points de dégâts et vous gagnez 5 points d’armure.\n"
                    "Parenté : coûte (2) cristaux de moins.", 6, 6)
        wyrm.cost = 8
        wyrm.minion_types = ("DRAGON",)
        dragon = card("dragon", "MINION", "", 4, 4)
        dragon.minion_types = ("DRAGON", "BEAST")
        self.solo_engine([wyrm, dragon], hero="WARRIOR")
        self.player.hand = [dragon.id, wyrm.id, wyrm.id]

        self.act("play", index=0)
        self.assertEqual(self.engine.visible_to(0)["players"][0]["hand_costs"][0], 8)
        self.act("end")
        self.act("end")
        self.assertEqual(self.engine.visible_to(0)["players"][0]["hand_costs"][0], 6)
        self.player.energy = 6
        self.act("play", index=0, target=HERO_TARGET, position=0)
        self.assertEqual((self.player.armor, self.enemy.resolve, self.player.energy), (5, 25, 0))
        for _ in range(4):
            self.act("end")
        self.assertEqual(self.engine.visible_to(0)["players"][0]["hand_costs"][0], 8)

    def test_inquisitor_follows_hero_attack_while_frozen_and_skips_a_dead_target(self):
        inquisitor = card("CS3_020", "MINION",
                         "Ruée\nUne fois que votre héros a attaqué un adversaire, ce serviteur l’attaque également.", 8, 8)
        inquisitor.mechanics = ["RUSH"]
        self.solo_engine([inquisitor], hero="DEMONHUNTER")
        follower = Unit(inquisitor.id, 8, 8, ready=False, summoned=True, frozen_until=self.engine.turn)
        self.player.board = [follower]
        self.player.bonus_attack = 1
        self.act("hero_strike", target=HERO_TARGET)
        self.assertEqual((self.enemy.resolve, self.player.hero_attacks), (21, 1))

        self.act("end")
        self.act("end")
        self.player.bonus_attack = 1
        self.enemy.board = [Unit(inquisitor.id, 3, 1)]
        self.act("hero_strike", target=0)
        self.assertEqual((self.enemy.board, follower.health, self.player.resolve), ([], 8, 27))

    def test_chogall_recovers_discards_and_spends_health_without_armor_or_mana(self):
        chogall = card("WON_105", "MINION", "Cri de guerre : renvoie dans votre main toutes les cartes dont votre "
                       "héroïne ou héros s’est défaussé pendant cette partie. Elles coûtent des PV au lieu de cristaux "
                       "de mana.", 7, 7)
        self.solo_engine([chogall], hero="WARLOCK")
        temporary = self.engine._variant("damage", temporary=True)
        self.player.hand = [chogall.id, temporary]
        self.act("end")
        self.act("end")
        self.act("play", index=0)
        returned = self.engine.cards[self.player.hand[-1]]
        self.assertTrue(returned.pays_health)
        self.assertFalse(returned.temporary)
        self.player.hand = self.player.hand[-1:]
        self.player.resolve, self.player.armor, self.player.energy = 1, 10, 0
        with self.assertRaises(ValueError):
            self.act("play", index=0, target=HERO_TARGET)
        self.player.resolve = 2
        with self.assertRaises(ValueError):
            self.act("play", index=0)
        self.assertEqual((self.player.resolve, self.player.armor, self.player.energy), (2, 10, 0))
        self.act("play", index=0, target=HERO_TARGET)
        self.assertEqual((self.player.resolve, self.player.armor, self.player.energy, self.enemy.resolve), (1, 10, 0, 27))

    def test_volcoross_only_spends_the_chosen_affordable_amount(self):
        volcoross = card("FIR_951", "MINION",
                         "Ruée, Provocation\nCri de guerre : vous choisissez de dépenser 10, 20 ou 30 cadavres "
                         "pour gagner un montant équivalent en caractéristiques.", 5, 5)
        volcoross.mechanics = ["RUSH", "TAUNT"]
        volcoross.cost = 8
        self.solo_engine([volcoross], hero="PALADIN")
        self.player.hand = [volcoross.id]
        self.player.corpses = 25
        for invalid in ({"option": 2}, {}):
            with self.assertRaises(ValueError):
                self.act("play", index=0, **invalid)
            self.assertEqual((self.player.energy, self.player.corpses, self.player.hand), (10, 25, [volcoross.id]))

        self.act("play", index=0, option=1)
        summoned = self.player.board[0]
        self.assertEqual((summoned.attack, summoned.health, self.player.corpses, self.player.energy), (25, 25, 5, 2))
        self.assertTrue(summoned.ready)
        self.assertTrue(self.engine.cards[summoned.card_id].guard)

    def test_volcoross_can_be_played_without_corpses_and_raised_footmen_leave_none(self):
        volcoross = card("FIR_951", "MINION",
                         "Ruée, Provocation\nCri de guerre : vous choisissez de dépenser 10, 20 ou 30 cadavres "
                         "pour gagner un montant équivalent en caractéristiques.", 5, 5)
        self.solo_engine([volcoross])
        self.player.hand = [volcoross.id]
        self.player.corpses = 8
        self.player.board = [Unit("duel_risen_footman", 1, 0)]

        self.act("play", index=0)

        summoned = self.player.board[0]
        self.assertEqual((summoned.attack, summoned.health, self.player.corpses), (5, 5, 8))

    def test_summon_readiness_checks_nested_pool_and_terminates_on_self_reference(self):
        halls = card("BE_183", "SPELL", "Vol de vie. Inflige 8 points de dégâts répartis de façon aléatoire "
                     "entre les adversaires. Invoque un serviteur à 8 cristaux.")
        atlas = card("DINO_431", "MINION", "Provocation\nRâle d’agonie :& invoque un serviteur aléatoire avec "
                     "Provocation coûtant (5) cristaux ou plus.", 5, 10)
        atlas.cost, atlas.mechanics = 8, ["TAUNT", "DEATHRATTLE"]
        missing = card("missing_taunt", "MINION", "Effet indisponible.", 6, 6)
        missing.cost, missing.mechanics = 6, ["TAUNT"]
        deck = Deck(0, "Test", "MAGE", [halls.id])
        catalog = {entry.id: entry for entry in (halls, atlas, missing)}

        _, issues, pools = inspect_deck(deck, catalog)
        self.assertNotIn(halls.id, issues)
        self.assertEqual(pools, {8: (atlas.id,), ("taunt", 5): (atlas.id,)})
        del catalog[missing.id]
        _, issues, pools = inspect_deck(deck, catalog)
        self.assertNotIn(halls.id, issues)
        self.assertEqual(pools, {8: (atlas.id,), ("taunt", 5): (atlas.id,)})

    def test_atlasaurus_summons_on_death_without_playing_the_recruits_battlecry(self):
        atlas = card("DINO_431", "MINION", "Provocation\nRâle d’agonie : invoque un serviteur aléatoire avec "
                     "Provocation coûtant (5) cristaux ou plus.", 5, 10)
        recruit = card("taunt_recruit", "MINION", "Provocation\nCri de guerre : vous piochez une carte.", 4, 5)
        self.solo_engine([atlas, recruit])
        self.engine.summon_pools[("taunt", 5)] = (recruit.id,)
        self.player.hand = []
        self.player.board = [Unit(atlas.id, 5, 0)]

        self.engine._resolve_deaths()

        self.assertEqual([unit.card_id for unit in self.player.board], [recruit.id])
        self.assertEqual(self.player.hand, [])

    def test_champion_fills_opposing_empty_slots_without_replacing_locations(self):
        champion = card("TIME_872", "MINION", "Ruée\nCri de guerre :& remplit le plateau de votre adversaire "
                        "de serviteurs aléatoires coûtant 1 cristal.", 13, 13)
        recruit = card("recruit", "MINION", "", 1, 1)
        self.solo_engine([champion, recruit])
        self.engine.summon_pools[1] = (recruit.id,)
        self.player.hand = [champion.id]
        self.enemy.board = [Unit(champion.id, 13, 13)]
        self.enemy.locations = [Location("ETC_449", 2, 0)]

        self.act("play", index=0)

        self.assertEqual([unit.card_id for unit in self.enemy.board], [champion.id, *([recruit.id] * 5)])
        self.assertEqual(len(self.enemy.locations), 1)

    def test_xavius_offers_only_distinct_minions_and_the_top_gift_stays_in_deck(self):
        xavius = card("EDR_856", "MINION", "Cri de guerre : découvre un serviteur de votre deck.\n"
                      "Lui confère un Sombre don.", 4, 4)
        recruits = [card(f"gift_minion{index}", "MINION", "", 4, index + 2) for index in range(3)]
        self.solo_engine([xavius, *recruits])
        self.player.hand = [xavius.id]
        self.player.deck = ["damage", recruits[0].id, recruits[0].id, recruits[1].id, recruits[2].id]
        self.engine.rng.choice = lambda options: next((gift for gift in options if gift[0] == "top"), options[0])

        self.act("play", index=0)

        choice = self.engine.choice
        self.assertEqual(len(set(choice.gifts)), 3)
        self.assertEqual(len(set(self.engine.cards[key].name for key in choice.offered_cards)), 3)
        self.assertEqual(self.engine.visible_to(1)["choices"], [])
        top = choice.gifts.index("top")
        selected = self.engine.cards[choice.offered_cards[top]]
        self.act("choose", index=top)
        self.assertEqual(self.player.deck[-1], choice.offered_cards[top])
        self.assertEqual(self.player.hand, [])
        self.assertEqual((selected.attack, selected.health),
                         (8, self.engine.cards[selected.art_id].health + 5))

    def test_dark_gift_rebirth_preserves_buffs_but_only_resurrects_once(self):
        minion = card("minion", "MINION", "", 2, 3)
        self.solo_engine([minion])
        key = self.engine._variant(minion.id, keywords=frozenset({"REBORN"}), dark_gift_full_reborn=True)
        unit = self.engine._summon(self.player, key)
        self.engine._buff(unit, 3, 4, taunt=True)
        unit.health = 0

        self.engine._resolve_deaths()
        returned = self.player.board[0]
        self.assertEqual((returned.attack, returned.health, returned.granted_taunt, returned.reborn), (5, 7, True, False))
        returned.health = 0
        self.engine._resolve_deaths()
        self.assertEqual(self.player.board, [])

    def test_xavius_with_doubled_battlecry_offers_two_successive_discoveries(self):
        xavius = card("EDR_856", "MINION", "Cri de guerre : découvre un serviteur de votre deck. "
                      "Lui confère un Sombre don.", 4, 4)
        minion = card("minion", "MINION", "", 3, 3)
        self.solo_engine([xavius, minion])
        self.player.hand = [self.engine._variant(xavius.id, dark_gift_double_battlecry=True)]
        self.player.deck = [minion.id, minion.id]
        self.engine.rng.choice = lambda options: options[0]

        self.act("play", index=0)
        self.act("choose", index=0)
        self.assertIsNotNone(self.engine.choice)
        self.assertEqual((len(self.player.hand), len(self.player.deck)), (1, 1))
        self.act("choose", index=0)
        self.assertIsNone(self.engine.choice)
        self.assertEqual((len(self.player.hand), len(self.player.deck)), (2, 0))

    def test_yogg_extra_turn_is_automated_once_and_limits_ability_uses(self):
        yogg = card("BE_009", "MINION", "Dieu très ancien\nCri de guerre : met fin à votre tour. Yogg-Saron "
                    "joue un tour supplémentaire pour vous. (Une fois par partie.)", 7, 5)
        self.solo_engine([yogg], hero="PALADIN")
        self.player.hand = [yogg.id, yogg.id]
        self.player.deck = ["damage"] * 8
        initial_turn = self.engine.turn

        self.act("play", index=0)

        self.assertEqual((self.engine.turn, self.engine.active, self.engine.yogg_controls_turn),
                         (initial_turn + 1, 0, True))
        self.assertEqual(len(self.player.hand), 2)
        with self.assertRaises(ValueError):
            self.act("end")

        def automated(kind, **kwargs):
            self.engine.apply(0, {"kind": kind, "revision": self.engine.revision, **kwargs}, automated=True)

        automated("old_god_ability", index=0, option=0)
        automated("old_god_ability", index=0, option=3)
        with self.assertRaises(ValueError):
            automated("old_god_ability", index=0, option=1, target=HERO_TARGET)
        automated("play", index=1, target=HERO_TARGET)
        self.assertEqual(self.enemy.resolve, 24)
        automated("end")
        self.assertEqual((self.engine.active, self.engine.yogg_controls_turn), (1, False))
        self.act("end")
        with self.assertRaises(ValueError):
            self.act("old_god_ability", index=0, option=0)
        self.act("old_god_ability", index=0, option=1, target=HERO_TARGET)
        self.player.hand = [yogg.id]
        self.act("play", index=0)
        self.assertFalse(self.engine.yogg_controls_turn)

    def test_yogg_ascent_changes_spell_but_keeps_its_original_cost(self):
        yogg = card("BE_009", "MINION", "Dieu très ancien\nCri de guerre : met fin à votre tour. Yogg-Saron "
                    "joue un tour supplémentaire pour vous. (Une fois par partie.)", 7, 5)
        replacement = card("upgrade", "SPELL", "Vous gagnez 4 points d’armure.")
        replacement.cost = 4
        self.solo_engine([yogg, replacement])
        self.engine.summon_pools[("spell", 4)] = (replacement.id,)
        self.player.board = [Unit(yogg.id, 7, 5)]
        self.player.hand = ["damage"]
        self.act("old_god_ability", index=0, option=2)
        self.assertEqual(self.engine.visible_to(0)["players"][0]["hand_costs"], [1])
        self.act("play", index=0)
        self.assertEqual(self.player.armor, 4)

    def test_temporary_battlecry_attack_preserves_target_during_placement_and_expires(self):
        sergeant = card("CORE_CS2_188", "MINION",
                        "Cri de guerre : donne +2 ATQ à un serviteur pendant ce tour.", 1, 1)
        ally = card("ally", "MINION", "", 2, 4)
        self.solo_engine([sergeant, ally])
        self.player.hand = [sergeant.id]
        original = Unit(ally.id, 2, 4, ready=True)
        self.player.board = [original]

        self.act("play", index=0, target="own:0", position=0)
        self.assertEqual([unit["attack"] for unit in self.engine.visible_to(0)["players"][0]["board"]], [1, 4])
        self.act("strike", index=1, target=HERO_TARGET)
        self.assertEqual(self.enemy.resolve, 26)
        self.act("end")
        self.assertEqual(self.engine.visible_to(0)["players"][0]["board"][1]["attack"], 2)

    def test_friendly_battlecry_rejects_enemy_target_before_spending_mana(self):
        sidekick = card("CORE_ULD_191", "MINION", "Cri de guerre : donne +2 PV à un serviteur allié.", 1, 2)
        self.solo_engine([sidekick])
        self.player.hand = [sidekick.id]
        self.enemy.board = [Unit(sidekick.id, 1, 2)]

        with self.assertRaises(ValueError):
            self.act("play", index=0, target=0)
        self.assertEqual((self.player.energy, self.player.hand), (10, [sidekick.id]))
        self.act("play", index=0)
        self.assertEqual((self.player.board[0].health, self.enemy.board[0].health), (2, 2))

    def test_archer_battlecry_can_target_elusive_without_borrowing_spell_damage(self):
        archer = card("CORE_CS2_189", "MINION", "Cri de guerre : inflige 1 point de dégâts.", 1, 1)
        target = card("elusive", "MINION", "Insaisissable", 2, 4)
        target.mechanics = ["ELUSIVE"]
        self.solo_engine([archer, target])
        self.engine.cards["amplifier"] = self.engine.cards[target.id]
        amplifier = self.engine._variant("amplifier", spell_damage=3)
        self.player.board = [Unit(amplifier, 2, 4)]
        self.enemy.board = [Unit(target.id, 2, 4)]
        self.player.hand = [archer.id]

        self.act("play", index=0, target=0)

        self.assertEqual(self.enemy.board[0].health, 3)

    def test_summoning_buffs_existing_murloc_and_applies_summon_health_bonus(self):
        tidecaller = card("CORE_EX1_509", "MINION", "Gagne +1 ATQ chaque fois que vous invoquez un Murloc.", 1, 2)
        tidecaller.minion_types = ("MURLOC",)
        guardian = card("WON_065", "MINION", "Après que vous avez invoqué un serviteur, lui donne +1 PV.", 1, 2)
        self.solo_engine([tidecaller, guardian])
        self.player.hand = [guardian.id, tidecaller.id, tidecaller.id]
        self.act("play", index=0)
        self.act("play", index=0)
        self.act("play", index=0)
        self.assertEqual([(unit.attack, unit.health) for unit in self.player.board], [(1, 2), (2, 3), (1, 3)])

        self.engine._silence(self.player.board[1])
        self.engine._summon(self.player, "duel_murloc")
        self.assertEqual([(unit.attack, unit.health) for unit in self.player.board[1:]], [(1, 2), (2, 3), (1, 2)])

    def test_one_mana_triggers_distinguish_hero_attacks_spell_casts_and_mana_spent(self):
        fiend = card("CORE_BT_351", "MINION", "Une fois que votre héros ou héroïne a attaqué,& gagne +1 ATQ.", 1, 2)
        wyrm = card("WON_031", "MINION", "Chaque fois que vous lancez un sort, gagne +1 ATQ.", 1, 3)
        spender = card("CATA_130", "MINION", "Chaque fois que vous dépensez votre dernier cristal de mana,& "
                       "gagne +1/+1.", 1, 2)
        self.solo_engine([fiend, wyrm, spender])
        self.player.board = [Unit(entry.id, entry.attack, entry.health) for entry in (fiend, wyrm, spender)]
        self.player.hand = ["damage"]
        self.player.energy = self.player.bonus_attack = 1

        self.act("hero_strike", target=HERO_TARGET)
        self.act("play", index=0, target=HERO_TARGET)

        self.assertEqual([(unit.attack, unit.health) for unit in self.player.board], [(2, 2), (2, 3), (2, 3)])

    def test_squirrel_death_shuffles_four_acorns_and_casting_draws_replacements(self):
        squirrel = card("CORE_SW_439", "MINION", "Râle d’agonie : place 4 glands dans votre deck. "
                        "Chaque fois que vous en piochez un, invoque un écureuil 2/1.", 2, 1)
        self.solo_engine([squirrel])
        self.player.deck = ["damage"]
        self.player.hand = []
        self.player.board = [Unit(squirrel.id, 2, 0)]

        self.engine._resolve_deaths()
        self.assertCountEqual(self.player.deck, ["damage", *([ACORN] * 4)])
        self.player.deck = ["damage", *([ACORN] * 4)]
        self.engine._draw(self.player)
        self.assertEqual([(unit.attack, unit.health) for unit in self.player.board], [(2, 1)] * 4)
        self.assertEqual((self.player.hand, self.player.energy), (["damage"], 10))

    def test_acorn_burns_without_casting_or_drawing_again_when_hand_is_full(self):
        self.solo_engine([])
        self.player.hand = ["damage"] * self.engine.hand_limit
        self.player.deck = ["damage", ACORN]

        self.engine._draw(self.player)

        self.assertEqual(self.player.deck, ["damage"])
        self.assertEqual(self.player.board, [])

    def test_wounded_spell_damage_is_removed_when_healed_or_silenced(self):
        seer = card("END_022", "MINION", "A +2 aux dégâts des sorts tant qu’elle est blessée.", 1, 4)
        self.solo_engine([seer])
        unit = Unit(seer.id, 1, 3)
        self.player.board = [unit]
        self.player.hand = ["damage", "damage", "damage"]
        self.act("play", index=0, target=HERO_TARGET)
        self.assertEqual(self.enemy.resolve, 25)
        self.engine._heal_unit(unit, 1)
        self.act("play", index=0, target=HERO_TARGET)
        self.assertEqual(self.enemy.resolve, 22)
        self.engine._damage_unit(unit, 1)
        self.engine._silence(unit)
        self.act("play", index=0, target=HERO_TARGET)
        self.assertEqual(self.enemy.resolve, 19)
