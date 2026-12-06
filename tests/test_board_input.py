import os
import random
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMenu

from hearthforge.core.card_effects import CARDS, PRESETS
from hearthforge.core.catalog_duel import catalog_card
from hearthforge.core.engine import HERO_TARGET, DuelEngine, Unit
from hearthforge.core.models import Card
from hearthforge.ui.views.board_view import BoardView


class BoardInputTest(unittest.TestCase):
    def test_disguised_card_drop_on_enemy_board_submits_its_position(self):
        operator = Card("CAP_004", "Opérateur déguisé", "ROGUE", 1, 4, 2, "MINION", "EPIC",
                        "Peut être jouée des deux côtés.\nRuée\n"
                        "Râle d’agonie : votre adversaire pioche 2 cartes.")
        state = self.state()
        state["players"][state["viewer"]]["hand"] = [operator.id]
        self.board.cards = {**CARDS, operator.id: catalog_card(operator)}
        self.board.show_state(state)
        zones = self.board.view.zones["place_on_either_board"]
        self.assertEqual([zone.target for zone in zones], [0, "enemy:0"])
        self.board._drop("place_on_either_board", 0, "enemy:0")
        self.app.processEvents()
        self.assertEqual((self.commands[0]["kind"], self.commands[0]["target"]), ("play", "enemy:0"))

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.board = BoardView("")
        self.board.resize(1100, 800)
        self.board.show()
        self.app.processEvents()
        self.end_button = self.board.end
        self.commands = []
        self.board.action.connect(self.commands.append)

    def tearDown(self):
        self.board.close()
        self.board.deleteLater()
        self.app.processEvents()

    def state(self):
        engine = DuelEngine(
            [("Braise", PRESETS["BRAISE"][1]), ("Brume", PRESETS["BRUME"][1])],
            random.Random(1),
        )
        return engine.visible_to(engine.active)

    def click_end_turn(self):
        position = self.board.view.mapFromScene(self.board.end_proxy.sceneBoundingRect().center())
        QTest.mouseClick(self.board.view.viewport(), Qt.MouseButton.LeftButton, pos=position)

    def test_end_turn_defers_dispatch_and_keeps_the_same_button(self):
        state = self.state()

        def apply(intent):
            updated = {**state, "revision": intent["revision"] + 1}
            self.board.show_state(updated)

        self.board.action.connect(apply)
        self.board.show_state(state)
        for revision in range(30):
            self.click_end_turn()
            self.assertEqual(len(self.commands), revision)
            self.assertFalse(self.end_button.isEnabled())
            self.app.processEvents()
            self.assertEqual(len(self.commands), revision + 1)
            self.assertEqual(self.commands[-1]["revision"], revision)
            self.assertIs(self.board.end, self.end_button)

    def test_disconnect_before_dispatch_drops_the_intent(self):
        self.board.show_state(self.state())
        self.click_end_turn()
        self.board.reset()
        self.app.processEvents()
        self.assertEqual(self.commands, [])
        self.assertFalse(self.board.end_proxy.isVisible())

    def test_drag_inserts_minion_between_existing_units(self):
        engine = DuelEngine(
            [("Braise", PRESETS["BRAISE"][1]), ("Brume", PRESETS["BRUME"][1])],
            random.Random(1),
        )
        player = engine.players[engine.active]
        player.board = [Unit("runner", 2, 1), Unit("keeper", 2, 3)]
        player.hand = ["runner"]
        self.board.show_state(engine.visible_to(engine.active))
        drag = self.board.card_buttons[0].graphicsProxyWidget()
        start = self.board.view.mapFromScene(drag.sceneBoundingRect().center())
        middle = self.board.view.zones["place_unit"][1]
        end = self.board.view.mapFromScene(middle.rect.center())
        viewport = self.board.view.viewport()
        QTest.mousePress(viewport, Qt.MouseButton.LeftButton, pos=start)
        QTest.mouseMove(viewport, end)
        QTest.mouseRelease(viewport, Qt.MouseButton.LeftButton, pos=end)
        self.app.processEvents()
        self.assertEqual(self.commands[0]["target"], 1)
        engine.apply(engine.active, self.commands[0])
        self.assertEqual([unit.card_id for unit in player.board], ["runner", "runner", "keeper"])

    def test_drag_hero_portrait_spends_weapon_durability(self):
        engine = DuelEngine(
            [("Braise", PRESETS["BRAISE"][1]), ("Brume", PRESETS["BRUME"][1])],
            random.Random(1),
        )
        player, opponent = engine.players
        player.weapon_attack, player.durability = 3, 2
        self.board.show_state(engine.visible_to(engine.active))
        attack = next(proxy for proxy in self.board.pieces if proxy.widget().accessibleName().startswith("Glisse ton héros"))
        start = self.board.view.mapFromScene(attack.sceneBoundingRect().center())
        end = self.board.view.mapFromScene(self.board.view.zones["hero_strike"][0].rect.center())
        viewport = self.board.view.viewport()
        QTest.mousePress(viewport, Qt.MouseButton.LeftButton, pos=start)
        QTest.mouseMove(viewport, end)
        QTest.mouseRelease(viewport, Qt.MouseButton.LeftButton, pos=end)
        self.app.processEvents()
        self.assertEqual((self.commands[0]["kind"], self.commands[0]["target"]), ("hero_strike", HERO_TARGET))
        engine.apply(engine.active, self.commands[0])
        self.assertEqual((player.durability, opponent.resolve), (1, 17))

    def test_discover_choice_dispatches_from_the_plateau(self):
        state = {**self.state(), "choosing": True, "choices": ["runner", "keeper"]}
        self.board.show_state(state)
        self.assertFalse(self.board.end.isEnabled())
        choice = next(proxy.widget() for proxy in self.board.pieces if proxy.zValue() == 110)
        choice.click()
        self.app.processEvents()
        self.assertEqual(self.commands[0]["kind"], "choose")
        self.assertEqual(self.commands[0]["index"], 0)

    def test_choose_one_spell_selects_option_then_hero_target(self):
        state = self.state()
        player = state["players"][state["viewer"]]
        player["hand"] = ["roots"]
        roots = Card("roots", "Racines vivantes", "DRUID", 1, None, None, "SPELL", "COMMON",
                     "Choix des armes : inflige 2 points de dégâts ou invoque deux arbrisseaux 1/1.")
        self.board.cards = {**CARDS, "roots": catalog_card(roots)}
        self.board.show_state(state)
        self.board._drop("play", 0, None)
        choices = self.board.findChild(QMenu, options=Qt.FindChildOption.FindDirectChildrenOnly)
        next(action for action in choices.actions() if action.text().startswith("Inflige")).trigger()
        targets = next(menu for menu in self.board.findChildren(QMenu) if menu.title() == "Cible du sort")
        next(action for action in targets.actions() if action.text() == "Héros adverse").trigger()
        self.app.processEvents()
        self.assertEqual((self.commands[0]["option"], self.commands[0]["target"]), (0, HERO_TARGET))
        choices.hide()
        targets.hide()
