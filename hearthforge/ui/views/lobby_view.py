"""Accueil multijoueur, hébergement et connexion par code."""

from __future__ import annotations

import asyncio
import ipaddress
import socket
from collections import Counter
from contextlib import suppress
from collections.abc import Awaitable, Callable

import httpx
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QPushButton, QVBoxLayout, QWidget,
)

from hearthforge.core.card_effects import DUEL_RULES, PRESETS
from hearthforge.core.database import Database
from hearthforge.core.models import CLASS_NAMES, MAX_DECK, is_standard_set, max_copies
from hearthforge.network.p2p_node import PeerNode, PlayerOffer, PlayerProfile
from hearthforge.network.session_code import decode_session, encode_session
from hearthforge.network.upnp import release_port, try_map_port

FORMATS = {DUEL_RULES: "Duel de la Taverne", "standard": "Standard", "libre": "Libre", "illimite": "Sans limite"}


def _label(text: str, role: str = "") -> QLabel:
    label = QLabel(text)
    label.setObjectName(role)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    return label


def _lan_ip() -> str:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("192.0.2.1", 9))
            return probe.getsockname()[0]
        except OSError:
            return "127.0.0.1"


def _public_ip(value: str) -> str | None:
    try:
        address = ipaddress.IPv4Address(value)
    except ipaddress.AddressValueError:
        return None
    return str(address) if address.is_global else None


class LobbyView(QWidget):
    session_changed = Signal(str, str)

    def __init__(self, database: Database) -> None:
        super().__init__()
        self.db = database
        self.node = PeerNode(self._on_status)
        self._operation: asyncio.Task | None = None
        self._mapped_port: int | None = None
        self._leaving = False
        self._phase = "offline"
        self._peer_code = ""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 22, 26, 22)
        layout.setSpacing(14)
        layout.addWidget(_label("Accueil & multijoueur", "heading"))
        self.profile = _label("", "section")
        layout.addWidget(self.profile)
        layout.addWidget(_label("Héberge une session ou rejoins un adversaire avec son code.", "hint"))

        panels = QHBoxLayout()
        panels.setSpacing(14)
        host = QFrame()
        host.setObjectName("lobbyPanel")
        host_layout = QVBoxLayout(host)
        host_layout.setContentsMargins(16, 16, 16, 16)
        host_layout.addWidget(_label("Héberger", "section"))
        self.host_deck = QComboBox()
        self.host_deck.setAccessibleName("Deck de l’hôte")
        host_layout.addWidget(self.host_deck)
        self.rules = QComboBox()
        self.rules.setAccessibleName("Format de partie")
        for value, label in FORMATS.items():
            self.rules.addItem(label, value)
        self.rules.currentIndexChanged.connect(self._refresh_host_decks)
        host_layout.addWidget(self.rules)
        self.scope = QComboBox()
        self.scope.setAccessibleName("Portée de la session")
        self.scope.addItem("Même ordinateur", "local")
        self.scope.addItem("Réseau local", "lan")
        self.scope.addItem("Internet (UPnP)", "internet")
        host_layout.addWidget(self.scope)
        self.host_button = QPushButton("Héberger la session")
        self.host_button.setObjectName("primary")
        self.host_button.clicked.connect(self.start_host)
        host_layout.addWidget(self.host_button)
        self.host_code = _label("", "sessionCode")
        self.host_code.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        host_layout.addWidget(self.host_code)
        self.copy = QPushButton("Copier le code")
        self.copy.clicked.connect(lambda: QApplication.clipboard().setText(self.host_code.text()))
        host_layout.addWidget(self.copy)
        self.host_hint = _label("", "hint")
        host_layout.addWidget(self.host_hint)
        host_layout.addStretch()
        panels.addWidget(host, 1)

        join = QFrame()
        join.setObjectName("lobbyPanel")
        join_layout = QVBoxLayout(join)
        join_layout.setContentsMargins(16, 16, 16, 16)
        join_layout.addWidget(_label("Rejoindre", "section"))
        self.join_code = QLineEdit()
        self.join_code.setPlaceholderText("HF-XXXXXXXXXXXX")
        self.join_code.setAccessibleName("Code de session")
        self.join_code.setMaxLength(40)
        self.join_code.returnPressed.connect(self.start_join)
        join_layout.addWidget(self.join_code)
        self.join_deck = QComboBox()
        self.join_deck.setAccessibleName("Deck de l’invité")
        join_layout.addWidget(self.join_deck)
        self.join_button = QPushButton("Rejoindre la session")
        self.join_button.setObjectName("primary")
        self.join_button.clicked.connect(self.start_join)
        join_layout.addWidget(self.join_button)
        join_layout.addStretch()
        panels.addWidget(join, 1)
        layout.addLayout(panels)

        status = QHBoxLayout()
        self.status = _label("Hors ligne.", "hint")
        status.addWidget(self.status, 1)
        self.leave_button = QPushButton("Fermer la session")
        self.leave_button.clicked.connect(self.leave)
        status.addWidget(self.leave_button)
        layout.addLayout(status)
        layout.addWidget(_label("Sessions récentes", "section"))
        self.recent = QListWidget()
        self.recent.itemClicked.connect(self._use_recent)
        layout.addWidget(self.recent, 1)
        self.refresh()

    def refresh(self) -> None:
        name = self.db.get_setting("nickname").strip() or "Voyageur"
        wins, played = self.db.match_stats()
        ratio = f"{wins / played:.0%}" if played else "0 %"
        self.profile.setText(f"{name}   ·   {wins} victoire(s)   ·   {ratio}")
        self._refresh_host_decks()
        self._fill_decks(self.join_deck, presets=True, saved=True, default="BRUME")
        self._refresh_recent()
        self._update_controls()

    def _refresh_host_decks(self) -> None:
        original = self.rules.currentData() == DUEL_RULES
        self._fill_decks(self.host_deck, presets=original, saved=not original, default="BRAISE")
        self._update_controls()

    def _fill_decks(self, menu: QComboBox, *, presets: bool, saved: bool, default: str) -> None:
        selected = menu.currentData()
        menu.clear()
        if presets:
            for key, (name, _cards) in PRESETS.items():
                menu.addItem(name, key)
        if saved:
            for deck in self.db.list_decks():
                menu.addItem(f"{deck.name} ? {CLASS_NAMES.get(deck.hero_class, deck.hero_class)}", deck.id)
        index = menu.findData(selected) if selected is not None else -1
        if index < 0:
            index = menu.findData(default)
        menu.setCurrentIndex(max(0, index))

    def _refresh_recent(self) -> None:
        self.recent.clear()
        for row in self.db.recent_peers():
            item = QListWidgetItem(f"{row['name']}   ·   {row['code']}")
            item.setData(Qt.ItemDataRole.UserRole, row["code"])
            self.recent.addItem(item)

    def _use_recent(self, item: QListWidgetItem) -> None:
        self.join_code.setText(item.data(Qt.ItemDataRole.UserRole))
        self.join_code.setFocus()

    def _update_controls(self) -> None:
        available = self._phase == "offline" and self._operation is None
        self.host_button.setEnabled(available and self.host_deck.count() > 0)
        self.join_button.setEnabled(available and self.join_deck.count() > 0)
        for widget in (self.host_deck, self.join_deck, self.rules, self.scope, self.join_code):
            widget.setEnabled(available)
        self.copy.setEnabled(bool(self.host_code.text()))
        self.leave_button.setEnabled(self._phase != "offline" and self._operation is None)
        if available and not self.host_deck.count():
            self.status.setText("Enregistre un deck dans le constructeur pour jouer en ligne.")

    def _on_status(self, phase: str, detail: str) -> None:
        self._phase = phase
        self.status.setText(detail)
        peer = self.node.peer
        if phase == "connected" and peer is not None:
            code = self._peer_code
            if code and self.node.server is None:
                self.db.remember_peer(code, peer.name)
                self._refresh_recent()
            detail = f"{peer.name} · {FORMATS[self.node.rules]}"
            self.status.setText(detail)
        self._update_controls()
        self.session_changed.emit(phase, detail)

    def _run(self, operation: Callable[[], Awaitable[None]]) -> None:
        if self._operation is None:
            self._operation = asyncio.create_task(self._perform(operation))
            self._update_controls()

    async def _perform(self, operation: Callable[[], Awaitable[None]]) -> None:
        try:
            await operation()
        except TimeoutError:
            self.status.setText("La connexion a expiré.")
        except (ValueError, OSError) as exc:
            self.status.setText(str(exc))
        finally:
            self._operation = None
            self._update_controls()

    def _selected_offer(self, menu: QComboBox) -> PlayerOffer:
        deck_id = menu.currentData()
        name = self.db.get_setting("nickname").strip() or "Voyageur"
        if deck_id in PRESETS:
            return PlayerOffer(PlayerProfile(name[:40], deck_id), PRESETS[deck_id][1])
        deck = self.db.get_deck(deck_id) if isinstance(deck_id, int) else None
        if deck is None:
            raise ValueError("Choisis un deck enregistré.")
        return PlayerOffer(PlayerProfile(name[:40], deck.hero_class), tuple(deck.card_ids))

    def _validate(self, offer: PlayerOffer, rules: str) -> None:
        hero = offer.profile.hero_class
        if rules == DUEL_RULES:
            if hero not in PRESETS or Counter(offer.card_ids) != Counter(PRESETS[hero][1]):
                raise ValueError("Choisis un deck du Duel de la Taverne (Braise ou Brume).")
            return
        if hero not in CLASS_NAMES or hero == "NEUTRAL":
            raise ValueError("La classe du deck est invalide.")
        if len(offer.card_ids) != MAX_DECK:
            raise ValueError(f"Le deck doit contenir {MAX_DECK} cartes.")
        cards = self.db.cards_by_ids(list(offer.card_ids))
        for card_id, count in Counter(offer.card_ids).items():
            card = cards.get(card_id)
            if card is None:
                raise ValueError("Carte inconnue du catalogue local. Synchronise le catalogue.")
            playable = card.type in {"MINION", "SPELL", "WEAPON"} or (card.type == "HERO" and card.cost > 0)
            compatible = hero in card.classes if card.classes else card.allows_class(hero)
            if not playable or not compatible or count > max_copies(card.rarity, rules):
                raise ValueError(f"Deck incompatible avec le format choisi : {card.name}.")
            if rules == "standard" and not is_standard_set(card.card_set):
                raise ValueError(f"Carte hors du format Standard : {card.name}.")

    def start_host(self) -> None:
        if self.host_button.isEnabled():
            self._run(self._host)

    async def _host(self) -> None:
        slot = self._selected_offer(self.host_deck)
        port = int(self.db.get_setting("listen_port", "55432"))
        if not 1 <= port <= 65535:
            raise ValueError("Port d’écoute invalide.")
        scope = self.scope.currentData()
        bind = "127.0.0.1" if scope == "local" else "0.0.0.0"
        effective_port = await self.node.host(port, slot, self.rules.currentData(), self._validate, bind=bind)
        address = bind if scope == "local" else _lan_ip()
        self.host_hint.clear()
        if scope == "internet":
            mapping = asyncio.create_task(asyncio.to_thread(try_map_port, effective_port))
            try:
                mapped, result = await asyncio.shield(mapping)
            except asyncio.CancelledError:
                mapped, _ = await mapping
                if mapped:
                    await asyncio.to_thread(release_port, effective_port)
                raise
            if mapped:
                self._mapped_port = effective_port
                public = _public_ip(result)
                if public is None:
                    with suppress(httpx.HTTPError):
                        async with httpx.AsyncClient(timeout=4) as client:
                            response = await client.get("https://api.ipify.org")
                            response.raise_for_status()
                            public = _public_ip(response.text.strip())
                if public:
                    address = public
                else:
                    self.host_hint.setText("Adresse publique indisponible. Code limité au réseau local.")
            else:
                self.host_hint.setText(f"UPnP indisponible. Code local uniquement. {result}")
        if address == "127.0.0.1":
            self.host_hint.setText("Ce code fonctionne sur cet ordinateur.")
        self.host_code.setText(encode_session(address, effective_port))
        self._update_controls()

    def start_join(self) -> None:
        if self.join_button.isEnabled():
            self._run(self._join)

    async def _join(self) -> None:
        code = self.join_code.text().strip().upper()
        ip, port = decode_session(code)
        slot = self._selected_offer(self.join_deck)
        self._peer_code = code
        self.status.setText("Connexion à l’hôte…")
        await self.node.join(ip, port, slot, self._validate)

    def leave(self) -> None:
        if self._operation is None:
            self._leaving = True
            self._run(self._close_session)

    async def _close_session(self) -> None:
        await self.node.close()
        if self._mapped_port is not None:
            port, self._mapped_port = self._mapped_port, None
            await asyncio.to_thread(release_port, port)
        self._leaving = False
        self._peer_code = ""
        self.host_code.clear()
        self.host_hint.clear()

    async def shutdown(self) -> None:
        if self._operation is not None:
            operation = self._operation
            if not self._leaving:
                operation.cancel()
            with suppress(asyncio.CancelledError):
                await operation
        await self._close_session()
