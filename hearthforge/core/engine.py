"""Règles du duel. Seul l’hôte instancie le moteur."""

from __future__ import annotations

import random
from collections.abc import Iterable
from dataclasses import dataclass, field

from hearthforge.core.card_effects import CARDS

MAX_RESOLVE = 20
TURN_ENERGY = 3
HAND_LIMIT = 7
BOARD_CAPACITY = 6
HERO_TARGET = "hero"


def attack_targets(enemy_cards: Iterable[str]) -> tuple[int | str, ...]:
    cards = tuple(enemy_cards)
    guards = tuple(index for index, key in enumerate(cards) if CARDS[key].guard)
    return guards or (*range(len(cards)), HERO_TARGET)


@dataclass
class Unit:
    card_id: str
    attack: int
    health: int
    ready: bool = False


@dataclass
class DuelPlayer:
    name: str
    deck: list[str]
    hand: list[str] = field(default_factory=list)
    board: list[Unit] = field(default_factory=list)
    resolve: int = MAX_RESOLVE
    energy: int = 0


class DuelEngine:
    def __init__(
        self, players: list[tuple[str, tuple[str, ...]]], rng: random.Random | None = None
    ) -> None:
        rng = rng or random.Random()
        self.players = [DuelPlayer(name, list(deck)) for name, deck in players]
        self.active = rng.randrange(2)
        self.turn = 0
        self.revision = 0
        self.winner: int | None = None
        self.history: list[str] = []
        for player in self.players:
            rng.shuffle(player.deck)
            for _ in range(4):
                player.hand.append(player.deck.pop())
        self._start_turn()

    def apply(self, actor: int, intent: dict) -> None:
        if self.winner is not None:
            raise ValueError("Le duel est terminé.")
        if actor != self.active:
            raise ValueError("Ce n’est pas ton tour.")
        revision = intent.get("revision")
        if type(revision) is not int or revision != self.revision:
            raise ValueError("Le plateau a changé. Réessaie avec le nouvel état.")

        kind = intent.get("kind")
        if kind == "end":
            self.active = 1 - self.active
            self._start_turn()
        elif kind == "play":
            self._play(actor, intent.get("index"))
        elif kind == "strike":
            self._strike(actor, intent.get("index"), intent.get("target"))
        else:
            raise ValueError("Action inconnue.")
        for index, player in enumerate(self.players):
            if player.resolve == 0:
                self.winner = 1 - index
                self.history.append(f"{self.players[self.winner].name} remporte le duel.")
                break
        self.revision += 1

    def _start_turn(self) -> None:
        self.turn += 1
        player = self.players[self.active]
        player.energy = TURN_ENERGY
        for unit in player.board:
            unit.ready = True
        self.history.append(f"Tour {self.turn} · {player.name}")
        if not player.deck:
            player.resolve = max(0, player.resolve - 2)
            self.history.append(f"{player.name} perd 2 points d’endurance (pioche vide).")
        elif len(player.hand) < HAND_LIMIT:
            player.hand.append(player.deck.pop())

    def _play(self, actor: int, card_index: object) -> None:
        player = self.players[actor]
        enemy = self.players[1 - actor]
        index = self._index(card_index, len(player.hand), "Carte absente de la main.")
        card_id = player.hand[index]
        card = CARDS[card_id]
        allies, rivals = player.board, enemy.board
        if card.cost > player.energy:
            raise ValueError("Énergie insuffisante.")
        if not card.effect and len(allies) >= BOARD_CAPACITY:
            raise ValueError("Ton plateau est plein.")
        if card.effect in {"mend", "rally"} and not allies:
            raise ValueError("Tu dois avoir une unité sur ton plateau.")

        player.hand.pop(index)
        player.energy -= card.cost
        if not card.effect:
            allies.append(Unit(card_id, card.attack, card.health))
        elif card.effect == "flare":
            if rivals:
                rivals[0].health -= 3
                if rivals[0].health <= 0:
                    rivals.pop(0)
            else:
                enemy.resolve = max(0, enemy.resolve - 1)
        elif card.effect == "rally":
            allies[0].attack += 2
        elif card.effect == "mend":
            allies[0].health += 2
        elif card.effect == "restore":
            player.resolve = min(MAX_RESOLVE, player.resolve + 3)
        self.history.append(f"{player.name} joue {card.name}.")

    def _strike(self, actor: int, unit_index: object, target: object) -> None:
        allies = self.players[actor].board
        enemy = self.players[1 - actor]
        index = self._index(unit_index, len(allies), "Cette unité est absente de ton plateau.")
        unit = allies[index]
        if not unit.ready:
            raise ValueError("Cette unité ne peut pas encore attaquer.")
        rivals = enemy.board
        if target != HERO_TARGET:
            target = self._index(target, len(rivals), "Cible adverse invalide.")
        if target not in attack_targets(rival.card_id for rival in rivals):
            raise ValueError("Attaque d'abord une unité adverse avec Garde.")

        unit.ready = False
        if target == HERO_TARGET:
            enemy.resolve = max(0, enemy.resolve - unit.attack)
            target_name = enemy.name
        else:
            defender = rivals[target]
            target_name = CARDS[defender.card_id].name
            unit.health -= defender.attack
            defender.health -= unit.attack
            if defender.health <= 0:
                rivals.pop(target)
            if unit.health <= 0:
                allies.pop(index)
        self.history.append(f"{CARDS[unit.card_id].name} attaque {target_name}.")

    @staticmethod
    def _index(value: object, size: int, message: str) -> int:
        if type(value) is not int or not 0 <= value < size:
            raise ValueError(message)
        return value

    def visible_to(self, viewer: int) -> dict:
        return {
            "viewer": viewer, "active": self.active, "turn": self.turn,
            "revision": self.revision, "winner": self.winner,
            "history": self.history[-15:],
            "players": [
                {
                    "name": player.name, "resolve": player.resolve, "energy": player.energy,
                    "remaining": len(player.deck), "hand_count": len(player.hand),
                    "board": [
                        {"card": unit.card_id, "attack": unit.attack,
                         "health": unit.health, "ready": unit.ready}
                        for unit in player.board
                    ],
                    **({"hand": list(player.hand)} if index == viewer else {}),
                }
                for index, player in enumerate(self.players)
            ],
        }

