import os
import random
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from hearthforge.core.card_effects import PRESETS
from hearthforge.core.engine import DuelEngine
from hearthforge.ui.views.board_view import BoardView


class BoardInputTest(unittest.TestCase):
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
