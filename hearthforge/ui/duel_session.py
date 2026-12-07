"""Relie la session réseau, le moteur de l’hôte et le plateau Qt."""

from __future__ import annotations

import asyncio
import sqlite3
from dataclasses import fields
from collections.abc import Coroutine
from typing import Any

from hearthforge.core.card_effects import CARDS, CLASS_TOKENS, DuelCard, POWERS
from hearthforge.core.catalog_duel import Spell, UnsupportedDeck, catalog_card
from hearthforge.core.database import Database
from hearthforge.core.duel_ai import choose_action
from hearthforge.core.engine import BOARD_CAPACITY, HAND_LIMIT, HERO_TARGET, MAX_RESOLVE, TURN_ENERGY, DuelEngine
from hearthforge.core.models import CLASS_NAMES, Deck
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


def _valid_standard_motion(motion: object) -> bool:
    if motion is None:
        return True
    if not isinstance(motion, dict) or not _integer(motion.get("actor"), 0, 1):
        return False
    source, target = motion.get("source"), motion.get("target")
    if (source is None) != (target is None):
        return False
    if source is not None and any(
        slot != HERO_TARGET and not _integer(slot, 0, 6) for slot in (source, target)
    ):
        return False
    deaths = motion.get("deaths", [])
    return (motion.get("cue") in (None, "provocation") and isinstance(deaths, list) and len(deaths) <= 14
            and all(isinstance(point, list) and len(point) == 2 and _integer(point[0], 0, 1)
                    and _integer(point[1], 0, 6) for point in deaths))


def _wire_value(value):
    if isinstance(value, (Spell, DuelCard)):
        return {"$type": type(value).__name__, **{field.name: _wire_value(getattr(value, field.name))
                                                  for field in fields(value)}}
    if isinstance(value, frozenset):
        return {"$set": [_wire_value(item) for item in value]}
    if isinstance(value, tuple):
        return {"$tuple": [_wire_value(item) for item in value]}
    if isinstance(value, list):
        return [_wire_value(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _wire_value(item) for key, item in value.items()}
    if value is None or type(value) in {str, int, float, bool}:
        return value
    raise ValueError("Une carte créée utilise des données non transmissibles.")


def _unwire_value(value):
    if isinstance(value, list):
        return [_unwire_value(item) for item in value]
    if not isinstance(value, dict):
        return value
    if "$set" in value:
        return frozenset(_unwire_value(item) for item in value["$set"])
    if "$tuple" in value:
        return tuple(_unwire_value(item) for item in value["$tuple"])
    if value.get("$type") in {"Spell", "DuelCard"}:
        card_type = Spell if value["$type"] == "Spell" else DuelCard
        data = {key: _unwire_value(item) for key, item in value.items() if key != "$type"}
        allowed = {field.name for field in fields(card_type)}
        if set(data) - allowed:
            raise ValueError("Une carte créée contient des propriétés inconnues.")
        return card_type(**data)
    return {key: _unwire_value(item) for key, item in value.items()}


def _state_card_keys(state: dict) -> set[str]:
    keys = set(state.get("choices", ()))
    for player in state.get("players", ()):
        keys.update(player.get("hand", ()))
        keys.update(player.get("secrets", ()))
        keys.update(location.get("card", "") for location in player.get("locations", ()))
        keys.update(unit.get("card", "") for unit in player.get("board", ()))
    keys.discard("")
    return keys


def _valid_standard_state(state: dict, cards: dict) -> bool:
    if (state.get("viewer") != 1 or not _integer(state.get("active"), 0, 1)
            or not _integer(state.get("revision"), 0, 1_000_000)
            or not _integer(state.get("turn"), 1, 1_000_000)
            or state.get("board_limit") != 7 or state.get("max_health") != 30
            or type(state.get("preparing")) is not bool):
        return False
    winner = state.get("winner")
    if winner is not None and not _integer(winner, 0, 1):
        return False
    history = state.get("history")
    players = state.get("players")
    if (not isinstance(history, list) or len(history) > 15
            or any(not isinstance(line, str) or len(line) > 230 for line in history)
            or not isinstance(players, list) or len(players) != 2):
        return False
    known = set(cards)
    for index, player in enumerate(players):
        if not isinstance(player, dict) or not isinstance(player.get("name"), str) or len(player["name"]) > 40:
            return False
        for key, maximum in (("resolve", 100), ("energy", 10), ("remaining", 60), ("hand_count", 10),
                             ("max_health", 30), ("armor", 1000), ("corpses", 1000)):
            if not _integer(player.get(key), 0, maximum):
                return False
        if player.get("crest") not in CLASS_NAMES or type(player.get("power_used")) is not bool:
            return False
        if index == 1:
            hand = player.get("hand")
            if not isinstance(hand, list) or len(hand) != player["hand_count"] or any(key not in known for key in hand):
                return False
        board = player.get("board")
        locations = player.get("locations")
        if not isinstance(board, list) or len(board) > 7 or not isinstance(locations, list) or len(locations) > 7:
            return False
        for unit in board:
            if (not isinstance(unit, dict) or unit.get("card") not in known
                    or not _integer(unit.get("attack"), 0, 100)
                    or not _integer(unit.get("health"), 1, 100)
                    or type(unit.get("ready")) is not bool):
                return False
        for location in locations:
            if (not isinstance(location, dict) or location.get("card") not in known
                    or not _integer(location.get("durability"), 1, 3)
                    or type(location.get("ready")) is not bool):
                return False
    if not _valid_standard_motion(state.get("motion")):
        return False
    return all(isinstance(key, str) and key in known for key in _state_card_keys(state))


def _valid_state(state: object, cards: dict | None = None) -> bool:
    if not isinstance(state, dict) or type(state.get("viewer")) is not int or state["viewer"] != 1:
        return False
    if state.get("hearthstone"):
        return _valid_standard_state(state, cards or {})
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
        self.catalog = {}
        node.on_message = self._receive
        board.action.connect(self._intent)
        board.abandon.connect(self._abandon)
        board.rematch_response.connect(self._answer_rematch)

    def _abandon(self) -> None:
        self.board.show_abandon_screen(human_opponent=self.connected and not self.solo)

    def propose_rematch(self) -> None:
        if self.solo:
            self.board.restart.emit()
        elif self.connected:
            self.board.rematch_button.setEnabled(False)
            self.board.result_title.setText("Proposition de revanche envoyée…")
            self._track(self._send("REMATCH_PROPOSE", {}))

    def _answer_rematch(self, accepted: bool) -> None:
        if not self.connected:
            return
        if accepted:
            if self.node.server is not None:
                self._track(self._host_accept_rematch())
            else:
                self.board.reset("Nouvelle partie en préparation…")
                self._track(self._send("REMATCH_ACCEPT", {}))
        else:
            self.board.show_local_rematch_declined()
            self._track(self._send("REMATCH_DECLINE", {}))

    async def _host_accept_rematch(self) -> None:
        await self._send("REMATCH_ACCEPT", {})
        self._restart_network()

    def _restart_network(self) -> None:
        if self.node.server is None or self.node.local is None or self.node.peer_offer is None:
            return
        self.recorded = False
        self.board.reset("Nouvelle revanche…")
        self.engine = self._create_network_engine(self.node.local, self.node.peer_offer)
        self.board.cards = self.engine.cards
        self._publish()

    def update_status(self, phase: str, detail: str) -> None:
        self._reset()
        if phase != "connected":
            return
        self.connected = True
        self.catalog = self.db.all_cards()
        local, peer_offer = self.node.local, self.node.peer_offer
        if self.node.server is not None and local is not None and peer_offer is not None:
            self.engine = self._create_network_engine(local, peer_offer)
            self.board.cards = self.engine.cards
            self._publish()
        else:
            self.board.cards = dict(CLASS_TOKENS)

    def _create_network_engine(self, local, peer_offer) -> DuelEngine:
        offers = (local, peer_offer)
        cards = dict(CLASS_TOKENS)
        pools: dict[object, list[str]] = {}
        for seat, offer in enumerate(offers):
            deck = Deck(0, offer.profile.name, offer.profile.hero_class, list(offer.card_ids))
            parsed, issues, deck_pools = inspect_deck(deck, self.catalog)
            if issues:
                names = [f"{self.catalog[key].name if key in self.catalog else key} ({key}) — {issue}"
                         for key, issue in issues.items()]
                raise UnsupportedDeck(names)
            cards.update(parsed)
            for group, keys in deck_pools.items():
                bucket = pools.setdefault(group, [])
                for key in keys:
                    if key not in cards and key in self.catalog:
                        cards[key] = catalog_card(self.catalog[key])
                    if key in cards and key not in bucket:
                        bucket.append(key)
        engine = DuelEngine(
            [(offer.profile.name, offer.card_ids) for offer in offers],
            crests=tuple(offer.profile.hero_class for offer in offers), cards=cards,
            hearthstone=True, summon_pools={group: tuple(keys) for group, keys in pools.items()},
        )
        for player, offer in zip(engine.players, offers):
            player.hero_skin = offer.profile.hero_skin
            player.card_back = offer.profile.card_back or "0"
        return engine

    def start_solo(self, deck_id: int | str) -> None:
        deck = self.db.get_deck(deck_id) if isinstance(deck_id, int) else None
        if deck is None:
            raise ValueError("Ce deck est introuvable.")
        catalog = self.db.all_cards()
        self.catalog = catalog
        player_cards, issues, summon_pools = inspect_deck(deck, catalog)
        if "deck" in issues:
            raise ValueError(issues["deck"])
        if issues:
            raise UnsupportedDeck([
                f"{catalog[key].name if key in catalog else key} ({key}) — {issue}"
                for key, issue in issues.items()
            ])
        defaults = self.db.default_decks()
        candidates = [self.db.get_deck(deck_id) for deck_id in defaults.values()]
        candidates = [candidate for candidate in candidates if candidate is not None and candidate.id != deck.id]
        candidates.sort(key=lambda candidate: candidate.hero_class == deck.hero_class)
        ai_deck = None
        ai_cards = {}
        ai_pools = {}
        blockers = []
        for candidate in candidates:
            parsed, issues, pools = inspect_deck(candidate, catalog)
            if not issues:
                ai_deck, ai_cards, ai_pools = candidate, parsed, pools
                break
            blockers.extend(f"{catalog[key].name if key in catalog else key} ({key}) — {issue}"
                            for key, issue in issues.items())
        if ai_deck is None:
            if blockers:
                raise UnsupportedDeck(list(dict.fromkeys(blockers)))
            raise ValueError("Aucun deck préconstruit disponible pour l’IA.")
        cards = {**CLASS_TOKENS, **player_cards, **ai_cards}
        for group, keys in ai_pools.items():
            summon_pools[group] = tuple(dict.fromkeys((*summon_pools.get(group, ()), *keys)))

        self._reset()
        player_name = (self.db.get_setting("nickname").strip() or "Voyageur")[:40]
        self.solo = True
        self.engine = DuelEngine([
            (player_name, tuple(deck.card_ids)),
            ("IA", tuple(ai_deck.card_ids)),
        ], crests=(deck.hero_class, ai_deck.hero_class), cards=cards, hearthstone=True,
            summon_pools=summon_pools)
        self.engine.players[0].hero_skin = self.db.get_setting(f"hero_skin.{deck.hero_class}", "")
        self.engine.players[0].card_back = self.db.get_setting("favorite_card_back", "") or "0"
        self.engine.players[1].hero_skin = self.db.get_setting(f"hero_skin.{ai_deck.hero_class}", "")
        self.engine.players[1].card_back = "0"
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
        if kind == "REMATCH_PROPOSE":
            self.board.show_rematch_offer()
            return
        if kind == "REMATCH_ACCEPT":
            if self.node.server is not None:
                self._restart_network()
            else:
                self.board.reset("Nouvelle revanche…")
            return
        if kind == "REMATCH_DECLINE":
            self.board.show_rematch_declined()
            return
        if kind == "ACTION" and self.engine is not None:
            self._apply(1, payload)
        elif kind == "STATE" and self.engine is None:
            state = payload.get("board")
            try:
                self._hydrate_state_cards(state, payload.get("cards", {}))
            except (TypeError, ValueError, KeyError):
                self.board.show_error("L’hôte a envoyé des cartes inconnues ou invalides.")
                return
            if not _valid_state(state, self.board.cards):
                self.board.show_error("L’hôte a envoyé un état de duel invalide.")
                return
            restarting = (state.get("winner") is None and state.get("revision") == 0
                          and self.board.state is not None and self.board.state.get("winner") is not None)
            if self.board.state is not None and state["revision"] < self.board.state["revision"] and not restarting:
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
                state = self.engine.visible_to(1)
                self._track(self._send("STATE", {"board": state, "cards": self._wire_cards(state), "error": str(exc)}))
        else:
            self._publish()

    def _publish(self) -> None:
        self._show(self.engine.visible_to(0))
        if self.solo:
            if ((self.engine.active == 1 or self.engine.yogg_controls_turn)
                    and self.engine.winner is None and not self.engine.mulligan_pending):
                self._track(self._play_ai(self.engine))
        else:
            state = self.engine.visible_to(1)
            self._track(self._send("STATE", {"board": state, "cards": self._wire_cards(state)}))

    def _wire_cards(self, state: dict) -> dict:
        if self.engine is None:
            return {}
        return {key: _wire_value(self.engine.cards[key]) for key in _state_card_keys(state)
                if key not in self.catalog and key in self.engine.cards and key not in CLASS_TOKENS}

    def _hydrate_state_cards(self, state: object, encoded: object) -> None:
        if not isinstance(state, dict) or not isinstance(encoded, dict) or len(encoded) > 40:
            raise ValueError("État de partie invalide.")
        for key, payload in encoded.items():
            if not isinstance(key, str) or not 1 <= len(key) <= 128 or key in CLASS_TOKENS:
                raise ValueError("Identifiant de carte invalide.")
            card = _unwire_value(payload)
            if not isinstance(card, DuelCard) or not isinstance(card.name, str) or len(card.name) > 120:
                raise ValueError("Définition de carte invalide.")
            self.board.cards[key] = card
        for key in _state_card_keys(state):
            if key in self.board.cards:
                continue
            source = self.catalog.get(key)
            if source is None:
                raise ValueError(f"Carte absente du catalogue : {key}.")
            self.board.cards[key] = catalog_card(source)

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
