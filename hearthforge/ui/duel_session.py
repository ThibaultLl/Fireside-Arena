"""Relie la session réseau, le moteur de l’hôte et le plateau Qt."""

from __future__ import annotations

import asyncio
import sqlite3
from collections.abc import Coroutine
from typing import Any

from hearthforge.core.card_effects import CARDS, CLASS_TOKENS, DUEL_RULES, POWERS
from hearthforge.core.catalog_duel import UnsupportedDeck, catalog_card
from hearthforge.core.database import Database
from hearthforge.core.duel_ai import choose_action
from hearthforge.core.engine import BOARD_CAPACITY, HAND_LIMIT, HERO_TARGET, MAX_RESOLVE, TURN_ENERGY, DuelEngine
from hearthforge.core.models import Deck
from hearthforge.core.solo_decks import CATALOG_STARTER, CATALOG_STARTER_NAME, HUNTER_DECK, MAGE_DECK
from hearthforge.core.solo_readiness import inspect_deck
from hearthforge.network.p2p_node import PeerNode
from hearthforge.ui.views.board_view import BoardView

AI_ACTION_DELAY = .40


def _integer(value: object, minimum: int, maximum: int) -> bool:
    return type(value) is int and minimum <= value <= maximum


def _valid_motion(motion: object) -> bool:
    if motion is None:
        return True
    if not isinstance(motion, dict) or not _integer(motion.get("actor"), 0, 1):
        return False
    source, target = motion.get("source"), motion.get("target")
    if (source is None) != (target is None):
        return False
    if source is not None and any(
        slot != HERO_TARGET and not _integer(slot, 0, BOARD_CAPACITY - 1) for slot in (source, target)
    ):
        return False
    deaths = motion.get("deaths", [])
    return (
        motion.get("cue") in (None, "provocation")
        and isinstance(deaths, list) and len(deaths) <= 2
        and all(isinstance(point, list) and len(point) == 2 and _integer(point[0], 0, 1)
                and _integer(point[1], 0, BOARD_CAPACITY - 1) for point in deaths)
    )


def _valid_state(state: object) -> bool:
    if not isinstance(state, dict) or type(state.get("viewer")) is not int or state["viewer"] != 1:
        return False
    if not _integer(state.get("active"), 0, 1) or not _integer(state.get("revision"), 0, 1_000_000):
        return False
    if not _integer(state.get("turn"), 1, 1_000_000):
        return False
    if not _valid_motion(state.get("motion")):
        return False
    winner = state.get("winner")
    if winner is not None and not _integer(winner, 0, 1):
        return False
    players, history = state.get("players"), state.get("history")
    if not isinstance(history, list) or len(history) > 15 or any(
        not isinstance(line, str) or len(line) > 230 for line in history
    ):
        return False
    if not isinstance(players, list) or len(players) != 2:
        return False
    for index, player in enumerate(players):
        if not isinstance(player, dict) or not isinstance(player.get("name"), str) or len(player["name"]) > 40:
            return False
        for key, maximum in (
            ("resolve", MAX_RESOLVE), ("energy", TURN_ENERGY), ("remaining", 30), ("hand_count", HAND_LIMIT), ("ward", 2)
        ):
            if not _integer(player.get(key), 0, maximum):
                return False
        crest = player.get("crest")
        if not isinstance(crest, str) or crest not in POWERS or type(player.get("power_used")) is not bool:
            return False
        hand = player.get("hand")
        if index == 1 and (
            not isinstance(hand, list) or len(hand) != player["hand_count"]
            or any(not isinstance(key, str) or key not in CARDS for key in hand)
        ):
            return False
        units = player.get("board")
        if not isinstance(units, list) or len(units) > BOARD_CAPACITY:
            return False
        for unit in units:
            if not isinstance(unit, dict) or not isinstance(unit.get("card"), str) or unit["card"] not in CARDS:
                return False
            if not _integer(unit.get("attack"), 1, 100) or not _integer(unit.get("health"), 1, 100):
                return False
            if type(unit.get("ready")) is not bool:
                return False
    return True


class DuelSession:
    def __init__(self, database: Database, node: PeerNode, board: BoardView) -> None:
        self.db = database
        self.node = node
        self.board = board
        self.engine: DuelEngine | None = None
        self.tasks: set[asyncio.Task] = set()
        self.connected = False
        self.solo = False
        self.recorded = False
        node.on_message = self._receive
        board.action.connect(self._intent)

    def update_status(self, phase: str, detail: str) -> None:
        self._reset()
        if phase != "connected":
            return
        if self.node.rules != DUEL_RULES:
            self.board.reset(f"{detail} · Sélectionne Duel de la Taverne pour jouer sur le plateau.")
            return
        self.connected = True
        local, peer_offer = self.node.local, self.node.peer_offer
        if local is not None and peer_offer is not None:
            self.engine = DuelEngine([
                (local.profile.name, local.card_ids),
                (peer_offer.profile.name, peer_offer.card_ids),
            ], crests=(local.profile.hero_class, peer_offer.profile.hero_class))
            self._publish()

    def start_solo(self, deck_id: int | str) -> None:
        deck = (Deck(0, CATALOG_STARTER_NAME, "MAGE", list(MAGE_DECK))
                if deck_id == CATALOG_STARTER else self.db.get_deck(deck_id))
        if deck is None:
            raise ValueError("Ce deck est introuvable.")
        catalog = self.db.all_cards()
        player_cards, issues, summon_pools = inspect_deck(deck, catalog)
        if "deck" in issues:
            raise ValueError(issues["deck"])
        if issues:
            raise UnsupportedDeck([
                f"{catalog[key].name if key in catalog else key} ({key}) — {issue}"
                for key, issue in issues.items()
            ])
        cards = {**CLASS_TOKENS, **player_cards}
        for key in dict.fromkeys(HUNTER_DECK):
            if key not in catalog:
                raise ValueError(f"Carte du deck IA introuvable : {key}. Synchronise la collection.")
            if key not in cards:
                cards[key] = catalog_card(catalog[key])

        self._reset()
        player_name = (self.db.get_setting("nickname").strip() or "Voyageur")[:40]
        self.solo = True
        self.engine = DuelEngine([
            (player_name, tuple(deck.card_ids)),
            ("IA", HUNTER_DECK),
        ], crests=(deck.hero_class, "HUNTER"), cards=cards, hearthstone=True, summon_pools=summon_pools)
        self.board.cards = self.engine.cards
        engine = self.engine
        opening = engine.visible_to(1)["players"][1]["hand"]
        replacements = [index for index, key in enumerate(opening) if cards[key].cost >= 4]
        engine.apply(1, {"kind": "mulligan", "indices": replacements, "revision": engine.revision})
        self._publish()

    def leave_solo(self) -> None:
        if self.solo:
            self._reset()

    async def _play_ai(self, engine: DuelEngine) -> None:
        while self.engine is engine and engine.winner is None and (engine.active == 1 or engine.yogg_controls_turn):
            await asyncio.sleep(AI_ACTION_DELAY)
            if self.engine is not engine:
                return
            actor = engine.active
            engine.apply(actor, choose_action(engine.visible_to(actor), engine.cards), automated=True)
            self._show(engine.visible_to(0))

    def _reset(self) -> None:
        self.connected = False
        self.solo = False
        self.recorded = False
        self.engine = None
        for task in self.tasks:
            task.cancel()
        self.board.cards = CARDS
        self.board.reset()

    async def close(self) -> None:
        self._reset()
        await asyncio.gather(*self.tasks, return_exceptions=True)

    def _track(self, coroutine: Coroutine[Any, Any, None]) -> None:
        task = asyncio.create_task(coroutine)
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    def _intent(self, intent: dict) -> None:
        if not (self.connected or self.solo):
            return
        if self.engine is not None:
            self._apply(0, intent)
        else:
            self._track(self._send("ACTION", intent))

    def _receive(self, kind: str, payload: dict) -> None:
        if not self.connected:
            return
        if kind == "ACTION" and self.engine is not None:
            self._apply(1, payload)
        elif kind == "STATE" and self.engine is None:
            state = payload.get("board")
            if not _valid_state(state):
                self.board.show_error("L’hôte a envoyé un état de duel invalide.")
                return
            if self.board.state is not None and state["revision"] < self.board.state["revision"]:
                return
            error = payload.get("error")
            self._show(state, error[:240] if isinstance(error, str) else "")

    def _apply(self, actor: int, intent: dict) -> None:
        try:
            self.engine.apply(actor, intent)
        except ValueError as exc:
            if actor == 0:
                self.board.show_error(str(exc))
            else:
                self._track(self._send("STATE", {"board": self.engine.visible_to(1), "error": str(exc)}))
        else:
            self._publish()

    def _publish(self) -> None:
        self._show(self.engine.visible_to(0))
        if self.solo:
            if ((self.engine.active == 1 or self.engine.yogg_controls_turn)
                    and self.engine.winner is None and not self.engine.mulligan_pending):
                self._track(self._play_ai(self.engine))
        else:
            self._track(self._send("STATE", {"board": self.engine.visible_to(1)}))

    def _show(self, state: dict, error: str = "") -> None:
        self.board.show_state(state, error)
        if self.solo:
            return
        winner, local, peer = state["winner"], self.node.local, self.node.peer
        if winner is not None and not self.recorded and local is not None and peer is not None:
            try:
                self.db.record_match(winner == state["viewer"], peer.name, local.profile.hero_class)
            except sqlite3.Error:
                self.board.notice.setText(f"{self.board.notice.text()} Résultat non enregistré.")
            else:
                self.recorded = True

    async def _send(self, kind: str, payload: dict) -> None:
        try:
            await self.node.send(kind, payload)
        except (OSError, ValueError, TimeoutError):
            if self.connected:
                self.board.show_error("Impossible d’envoyer le message à l’adversaire.")
