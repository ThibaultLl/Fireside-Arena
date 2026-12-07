"""Transport TCP d'une session entre deux joueurs."""

from __future__ import annotations

import asyncio
import json
import re
from contextlib import suppress
from dataclasses import dataclass
from collections.abc import Coroutine
from typing import Any, Callable

PROTOCOL_VERSION = 6
MAX_MESSAGE = 64 * 1024
HANDSHAKE_TIMEOUT = 8
RULES = ("standard",)


@dataclass(frozen=True)
class PlayerProfile:
    name: str
    hero_class: str
    hero_skin: str = ""
    card_back: str = ""


@dataclass(frozen=True)
class PlayerOffer:
    profile: PlayerProfile
    card_ids: tuple[str, ...]


def _profile(message: dict) -> PlayerProfile:
    name, hero_class = message.get("name"), message.get("hero_class")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 40 or not name.isprintable():
        raise ValueError("Pseudo invalide.")
    if not isinstance(hero_class, str) or not 1 <= len(hero_class) <= 24:
        raise ValueError("Classe invalide.")
    hero_skin = message.get("hero_skin", "")
    card_back = message.get("card_back", "")
    if not isinstance(hero_skin, str) or len(hero_skin) > 64 or (hero_skin and not re.fullmatch(r"[A-Za-z0-9_]+", hero_skin)):
        raise ValueError("Portrait de héros invalide.")
    if not isinstance(card_back, str) or len(card_back) > 16 or not card_back.isdigit() and card_back:
        raise ValueError("Dos de carte invalide.")
    return PlayerProfile(name.strip(), hero_class, hero_skin, card_back)


def _offer(message: dict) -> PlayerOffer:
    profile = _profile(message)
    cards = message.get("deck")
    if not isinstance(cards, list) or not 1 <= len(cards) <= 30 or any(
        not isinstance(card, str) or not card.isascii() or not 1 <= len(card) <= 64
        for card in cards
    ):
        raise ValueError("Deck adverse invalide.")
    return PlayerOffer(profile, tuple(cards))


async def _read(reader: asyncio.StreamReader) -> dict:
    try:
        line = await reader.readline()
        if not line:
            raise ConnectionError("Connexion fermée.")
        message = json.loads(line.decode("utf-8"))
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise ValueError("Message de session invalide.") from exc
    if not isinstance(message, dict):
        raise ValueError("Message de session invalide.")
    return message


async def _send(writer: asyncio.StreamWriter, message: dict) -> None:
    data = json.dumps(message, ensure_ascii=False, allow_nan=False).encode("utf-8")
    if len(data) >= MAX_MESSAGE:
        raise ValueError("Message de session trop volumineux.")
    writer.write(data + b"\n")
    await asyncio.wait_for(writer.drain(), HANDSHAKE_TIMEOUT)


class PeerNode:
    def __init__(
        self,
        on_status: Callable[[str, str], None],
        on_message: Callable[[str, dict], None] | None = None,
    ) -> None:
        self.on_status = on_status
        self.on_message = on_message
        self.server: asyncio.Server | None = None
        self.writer: asyncio.StreamWriter | None = None
        self._connections: set[asyncio.Task] = set()
        self.local: PlayerOffer | None = None
        self.peer: PlayerProfile | None = None
        self.peer_offer: PlayerOffer | None = None
        self.rules = ""
        self._validate: Callable[[PlayerOffer, str], None] | None = None
        self._closing = False

    async def host(
        self,
        port: int,
        local: PlayerOffer,
        rules: str,
        validate: Callable[[PlayerOffer, str], None],
        *,
        bind: str = "0.0.0.0",
    ) -> int:
        if self.server or self.writer:
            raise ValueError("Une session est déjà ouverte.")
        if rules not in RULES:
            raise ValueError("Format de partie inconnu.")
        validate(local, rules)
        self.local, self.rules, self._validate = local, rules, validate
        self.server = await asyncio.start_server(self._accept, bind, port, limit=MAX_MESSAGE)
        address = self.server.sockets[0].getsockname()
        self.on_status("listening", "En attente d’un adversaire.")
        return address[1]

    def _accept(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self._track(self._serve(reader, writer))

    def _track(self, coroutine: Coroutine[Any, Any, None]) -> None:
        task = asyncio.create_task(coroutine)
        self._connections.add(task)
        task.add_done_callback(self._connections.discard)

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        if self.writer is not None or self._closing:
            try:
                await _send(writer, {"type": "ERROR", "message": "Cette session est occupée."})
            except (OSError, TimeoutError):
                pass
            finally:
                await self._close_writer(writer)
            return
        self.writer = writer
        try:
            hello = await asyncio.wait_for(_read(reader), HANDSHAKE_TIMEOUT)
            if hello.get("type") != "HELLO" or hello.get("version") != PROTOCOL_VERSION:
                raise ValueError("Version de session incompatible.")
            peer = _offer(hello)
            assert self._validate is not None and self.local is not None
            self._validate(peer, self.rules)
            await _send(writer, {
                "type": "WELCOME", "version": PROTOCOL_VERSION, "rules": self.rules,
                "name": self.local.profile.name, "hero_class": self.local.profile.hero_class,
                "hero_skin": self.local.profile.hero_skin, "card_back": self.local.profile.card_back,
            })
            self.peer = peer.profile
            self.peer_offer = peer
            self.on_status("connected", "Adversaire connecté.")
            await self._receive(reader, "ACTION")
        except ValueError as exc:
            with suppress(OSError, TimeoutError):
                await _send(writer, {"type": "ERROR", "message": str(exc)})
        except (OSError, TimeoutError):
            pass
        finally:
            await self._end_connection(writer)

    async def join(
        self,
        ip: str,
        port: int,
        local: PlayerOffer,
        validate: Callable[[PlayerOffer, str], None],
    ) -> None:
        if self.server or self.writer:
            raise ValueError("Une session est déjà ouverte.")
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(ip, port, limit=MAX_MESSAGE), HANDSHAKE_TIMEOUT
        )
        self.writer = writer
        try:
            await _send(writer, {
                "type": "HELLO", "version": PROTOCOL_VERSION, "name": local.profile.name,
                "hero_class": local.profile.hero_class, "hero_skin": local.profile.hero_skin,
                "card_back": local.profile.card_back, "deck": list(local.card_ids),
            })
            welcome = await asyncio.wait_for(_read(reader), HANDSHAKE_TIMEOUT)
            if welcome.get("type") == "ERROR":
                reason = welcome.get("message")
                raise ValueError(reason[:240] if isinstance(reason, str) else "Connexion refusée.")
            rules = welcome.get("rules")
            if welcome.get("type") != "WELCOME" or welcome.get("version") != PROTOCOL_VERSION or rules not in RULES:
                raise ValueError("Réponse de session incompatible.")
            peer = _profile(welcome)
            validate(local, rules)
        except (Exception, asyncio.CancelledError):
            self.writer = None
            await self._close_writer(writer)
            raise
        self.local, self.rules, self.peer = local, rules, peer
        self._track(self._watch_host(reader, writer))
        self.on_status("connected", "Hôte connecté.")

    async def _watch_host(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            await self._receive(reader, "STATE")
        except (OSError, ValueError):
            pass
        finally:
            await self._end_connection(writer)

    async def _receive(self, reader: asyncio.StreamReader, expected: str) -> None:
        while True:
            message = await _read(reader)
            payload = message.get("payload")
            kind = message.get("type")
            if kind not in {expected, "REMATCH_PROPOSE", "REMATCH_ACCEPT", "REMATCH_DECLINE"} or not isinstance(payload, dict):
                raise ValueError("Message inattendu pour ce joueur.")
            if self.on_message is not None:
                self.on_message(kind, payload)

    async def send(self, kind: str, payload: dict) -> None:
        expected = "STATE" if self.server is not None else "ACTION"
        if kind not in {expected, "REMATCH_PROPOSE", "REMATCH_ACCEPT", "REMATCH_DECLINE"} \
                or self.peer is None or self.writer is None:
            raise ValueError("Ce message ne peut pas être envoyé dans cette session.")
        await _send(self.writer, {"type": kind, "payload": payload})

    async def _end_connection(self, writer: asyncio.StreamWriter) -> None:
        await self._close_writer(writer)
        if self.writer is writer:
            self.writer = None
        had_peer = self.peer is not None
        self.peer = self.peer_offer = None
        if not self._closing:
            if self.server:
                detail = "Adversaire déconnecté. En attente d’un joueur." if had_peer else "En attente d’un adversaire."
                self.on_status("listening", detail)
            else:
                self.local = None
                self.rules = ""
                self.on_status("offline", "La connexion avec l’hôte est fermée.")

    @staticmethod
    async def _close_writer(writer: asyncio.StreamWriter) -> None:
        writer.close()
        with suppress(OSError, TimeoutError):
            await asyncio.wait_for(writer.wait_closed(), 2)

    async def close(self) -> None:
        self._closing = True
        try:
            server, self.server = self.server, None
            if server is not None:
                server.close()
            tasks = tuple(self._connections)
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            if self.writer is not None:
                await self._close_writer(self.writer)
                self.writer = None
            if server is not None:
                await server.wait_closed()
            self.peer = self.peer_offer = self.local = None
            self.rules = ""
        finally:
            self._closing = False
        self.on_status("offline", "Hors ligne.")
