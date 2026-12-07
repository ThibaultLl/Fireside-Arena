import random
import unittest

from hearthforge.core.card_effects import CARDS
from hearthforge.core.engine import BOARD_CAPACITY, DuelEngine, Unit


class DuelEngineTest(unittest.TestCase):
    def setUp(self):
        self.engine = DuelEngine(
            [("Mage", tuple(CARDS) * 2 + tuple(CARDS)[:6]), ("Chasseur", tuple(CARDS) * 2 + tuple(CARDS)[:6])],
            random.Random(1),
        )
        self.actor = self.engine.active
        self.player = self.engine.players[self.actor]
        self.rival = self.engine.players[1 - self.actor]

    def act(self, kind, **intent):
        self.engine.apply(self.actor, {"kind": kind, "revision": self.engine.revision, **intent})

    def test_snapshot_only_exposes_viewers_hand(self):
        for viewer in range(2):
            players = self.engine.visible_to(viewer)["players"]
            self.assertIn("hand", players[viewer])
            self.assertNotIn("hand", players[1 - viewer])
            self.assertNotIn("deck", players[viewer])

    def test_out_of_turn_and_stale_intents_preserve_state(self):
        before = self.engine.visible_to(self.actor)
        with self.assertRaises(ValueError):
            self.engine.apply(1 - self.actor, {"kind": "end", "revision": 0})
        with self.assertRaises(ValueError):
            self.engine.apply(self.actor, {"kind": "end", "revision": -1})
        self.assertEqual(self.engine.visible_to(self.actor), before)

    def test_unit_is_exhausted_until_the_next_turn(self):
        self.player.hand = ["runner"]
        self.act("play", index=0)
        self.assertEqual(self.player.energy, 2)
        with self.assertRaises(ValueError):
            self.act("strike", index=0, target="hero")
        self.act("end")
        self.engine.apply(1 - self.actor, {"kind": "end", "revision": self.engine.revision})
        self.act("strike", index=0, target="hero")
        self.assertEqual(self.rival.resolve, 18)
        with self.assertRaises(ValueError):
            self.act("strike", index=0, target="hero")

    def test_targeted_defender_and_attacker_both_take_damage(self):
        self.player.board = [Unit("runner", 2, 1, True)]
        self.rival.board = [Unit("keeper", 2, 3), Unit("runner", 2, 1)]
        self.act("strike", index=0, target=0)
        self.assertFalse(self.player.board)
        self.assertEqual([unit.health for unit in self.rival.board], [1, 1])
        self.assertEqual(self.rival.resolve, 20)

    def test_effect_targets_the_first_enemy_unit(self):
        self.player.hand = ["bell"]
        self.rival.board = [Unit("keeper", 2, 3), Unit("runner", 2, 1)]
        self.act("play", index=0)
        self.assertEqual(self.rival.board, [Unit("runner", 2, 1)])
        self.assertEqual(self.rival.resolve, 20)

    def test_empty_enemy_board_allows_a_finishing_hit(self):
        self.player.board = [Unit("runner", 2, 1, True)]
        self.rival.resolve = 1
        self.act("strike", index=0, target="hero")
        self.assertEqual(self.engine.winner, self.actor)
        with self.assertRaises(ValueError):
            self.act("end")

    def test_full_board_rejects_another_unit(self):
        self.player.hand = ["runner"]
        self.player.board = [Unit("runner", 2, 1) for _ in range(BOARD_CAPACITY)]
        with self.assertRaises(ValueError):
            self.act("play", index=0)
        self.assertEqual(self.player.hand, ["runner"])
        self.assertEqual(len(self.player.board), BOARD_CAPACITY)
        self.assertEqual(self.player.energy, 3)

    def test_attack_can_pick_any_enemy_unit_without_guard(self):
        self.player.board = [Unit("runner", 2, 1, True)]
        untouched = Unit("runner", 2, 1)
        self.rival.board = [untouched, Unit("cinder", 4, 2)]
        self.act("strike", index=0, target=1)
        self.assertEqual(self.rival.board, [untouched])

    def test_guard_protects_the_hero_and_other_units(self):
        self.player.board = [Unit("cinder", 4, 2, True), Unit("runner", 2, 1, True)]
        self.rival.board = [Unit("runner", 2, 1), Unit("watcher", 1, 3)]
        for blocked in ("hero", 0):
            with self.assertRaises(ValueError):
                self.act("strike", index=0, target=blocked)
            self.assertTrue(self.player.board[0].ready)
        self.act("strike", index=0, target=1)
        self.act("strike", index=1, target="hero")
        self.assertEqual(self.rival.resolve, 18)
        self.assertEqual(len(self.rival.board), 1)

    def test_invalid_target_does_not_consume_attack(self):
        self.player.board = [Unit("runner", 2, 1, True)]
        self.rival.board = [Unit("runner", 2, 1)]
        for invalid in (None, True, -1, 1, {}, "0"):
            with self.assertRaises(ValueError):
                self.act("strike", index=0, target=invalid)
            self.assertTrue(self.player.board[0].ready)

    def test_targeted_power_costs_energy_and_only_works_once_per_turn(self):
        self.player.crest = "MAGE"
        self.player.resolve = 16
        self.rival.board = [Unit("keeper", 2, 1)]
        with self.assertRaises(ValueError):
            self.act("power")
        self.assertEqual(self.player.energy, 3)
        self.act("power", target=0)
        self.assertFalse(self.rival.board)
        self.assertEqual((self.player.energy, self.player.resolve), (1, 16))
        self.assertTrue(self.engine.visible_to(self.actor)["players"][self.actor]["power_used"])
        self.rival.board = [Unit("runner", 2, 1)]
        with self.assertRaises(ValueError):
            self.act("power", target=0)
        self.act("end")
        self.engine.apply(1 - self.actor, {"kind": "end", "revision": self.engine.revision})
        self.assertFalse(self.player.power_used)
        self.act("power", target=0)

    def test_ward_absorbs_damage_then_expires_on_its_owners_turn(self):
        self.player.crest = "WARRIOR"
        self.act("power")
        self.assertEqual((self.player.energy, self.player.armor), (1, 2))
        self.act("end")
        other = 1 - self.actor
        self.rival.board = [Unit("watcher", 1, 3, True)]
        self.engine.apply(other, {"kind": "strike", "revision": self.engine.revision, "index": 0, "target": "hero"})
        self.assertEqual((self.player.resolve, self.player.armor), (20, 1))
        self.engine.apply(other, {"kind": "end", "revision": self.engine.revision})
        self.assertEqual(self.player.armor, 1)
        self.assertFalse(self.player.power_used)

    def test_full_hand_discards_the_next_draw(self):
        self.rival.hand = ["runner"] * 7
        self.rival.deck = ["keeper"]
        self.act("end")
        self.assertFalse(self.rival.deck)
        self.assertEqual(self.rival.hand, ["runner"] * 7)

    def test_motion_records_public_targets_and_both_destroyed_units(self):
        self.player.board = [Unit("runner", 2, 1, True)]
        self.rival.board = [Unit("runner", 2, 1)]
        self.act("strike", index=0, target=0)
        motion = self.engine.visible_to(1 - self.actor)["motion"]
        self.assertEqual((motion["actor"], motion["source"], motion["target"]), (self.actor, 0, 0))
        self.assertEqual(motion["deaths"], [[1 - self.actor, 0], [self.actor, 0]])
        self.assertEqual(self.engine.visible_to(self.actor)["motion"], motion)

    def test_provocation_deployment_sends_sound_cue(self):
        self.player.hand = ["keeper"]
        self.act("play", index=0)
        self.assertEqual(self.engine.visible_to(1 - self.actor)["motion"]["cue"], "provocation")
