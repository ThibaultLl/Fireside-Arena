"""Relie la session réseau, le moteur de l’hôte et le plateau Qt."""

from __future__ import annotations

import asyncio
import sqlite3
from collections.abc import Coroutine
from typing import Any

from hearthforge.core.card_effects import CARDS, DUEL_RULES
from hearthforge.core.database import Database
from hearthforge.core.engine import BOARD_CAPACITY, HAND_LIMIT, MAX_RESOLVE, TURN_ENERGY, DuelEngine
from hearthforge.network.p2p_node import PeerNode
from hearthforge.ui.views.board_view import BoardView


def _integer(value: object, minimum: int, maximum: int) -> bool:
    return type(value) is int and minimum <= value <= maximum


def _valid_state(state: object) -> bool:
    if not isinstance(state, dict) or type(state.get("viewer")) is not int or state["viewer"] != 1:
        return False
    if not _integer(state.get("active"), 0, 1) or not _integer(state.get("revision"), 0, 1_000_000):
        return False
    if not _integer(state.get("turn"), 1, 1_000_000):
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
            ("resolve", MAX_RESOLVE), ("energy", TURN_ENERGY), ("remaining", 30), ("hand_count", HAND_LIMIT)
        ):
            if not _integer(player.get(key), 0, maximum):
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
        if local is not None and self.node.peer is not None:
            self.board.set_crests(local.profile.hero_class, self.node.peer.hero_class)
        if local is not None and peer_offer is not None:
            self.engine = DuelEngine([
                (local.profile.name, local.card_ids),
                (peer_offer.profile.name, peer_offer.card_ids),
            ])
            self._publish()

    def _reset(self) -> None:
        self.connected = False
        self.recorded = False
        self.engine = None
        for task in self.tasks:
            task.cancel()
        self.board.reset()

    async def close(self) -> None:
        self._reset()
        await asyncio.gather(*self.tasks, return_exceptions=True)

    def _track(self, coroutine: Coroutine[Any, Any, None]) -> None:
        task = asyncio.create_task(coroutine)
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    def _intent(self, intent: dict) -> None:
        if not self.connected:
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
        self._track(self._send("STATE", {"board": self.engine.visible_to(1)}))

    def _show(self, state: dict, error: str = "") -> None:
        self.board.show_state(state, error)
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
