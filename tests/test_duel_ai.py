import random
import unittest

from hearthforge.core.card_effects import CARDS
from hearthforge.core.duel_ai import choose_action
from hearthforge.core.engine import DuelEngine, Unit


def duel(seed):
    deck = tuple(CARDS) * 2 + tuple(CARDS)[:6]
    return DuelEngine([("Voyageur", deck), ("IA", deck)], random.Random(seed))


class DuelAITest(unittest.TestCase):
    def test_prefers_finish_and_cannot_bypass_guard(self):
        engine = duel(0)
        own, enemy = engine.players[1], engine.players[0]
        own.hand = []
        own.board = [Unit("cinder", 4, 2, True)]
        own.hand = []
        enemy.resolve = 1
        enemy.board = [Unit("runner", 2, 1)]
        self.assertEqual(choose_action(engine.visible_to(1))["target"], "hero")
        enemy.board.append(Unit("keeper", 2, 3))
        self.assertEqual(choose_action(engine.visible_to(1))["target"], 1)

    def test_duels_complete_using_only_each_players_visible_state(self):
        for seed in range(10):
            engine = duel(seed)
            with self.subTest(seed=seed):
                for _ in range(200):
                    if engine.winner is not None:
                        break
                    actor = engine.active
                    if actor == 0:
                        action = {"kind": "end", "revision": engine.revision}
                    else:
                        action = choose_action(engine.visible_to(1))
                    engine.apply(actor, action)
                self.assertEqual(engine.winner, 1)
