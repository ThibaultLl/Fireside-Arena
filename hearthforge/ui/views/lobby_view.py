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

from hearthforge.core.database import Database
from hearthforge.core.models import (
    CLASS_NAMES, Deck, MAX_DECK, card_group_id, card_group_limit, is_standard_set,
)
from hearthforge.core.solo_readiness import inspect_deck
from hearthforge.network.p2p_node import PeerNode, PlayerOffer, PlayerProfile
from hearthforge.network.session_code import decode_session, encode_session
from hearthforge.network.upnp import release_port, try_map_port

STANDARD_RULES = "standard"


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
    solo_requested = Signal(object)

    def __init__(self, database: Database) -> None:
        super().__init__()
        self.db = database
        self.node = PeerNode(self._on_status)
        self._operation: asyncio.Task | None = None
        self._mapped_port: int | None = None
        self._leaving = False
        self._phase = "offline"
        self._solo = False
        self._peer_code = ""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 22, 26, 22)
        layout.setSpacing(14)
        layout.addWidget(_label("Modes de jeu", "heading"))
        self.profile = _label("", "section")
        layout.addWidget(self.profile)
        layout.addWidget(_label("Héberge une session ou rejoins un adversaire avec son code.", "hint"))

        deck_panel = QFrame()
        deck_panel.setObjectName("lobbyPanel")
        deck_layout = QHBoxLayout(deck_panel)
        deck_layout.setContentsMargins(16, 10, 16, 10)
        deck_layout.addWidget(_label("Deck de classe", "section"))
        self.deck_select = QComboBox()
        self.deck_select.setAccessibleName("Deck utilisé en solo et en multijoueur")
        self.deck_select.setPlaceholderText("Aucun deck enregistré")
        deck_layout.addWidget(self.deck_select, 1)
        layout.addWidget(deck_panel)

        solo_panel = QFrame()
        solo_panel.setObjectName("lobbyPanel")
        solo_layout = QHBoxLayout(solo_panel)
        solo_layout.setContentsMargins(16, 10, 16, 10)
        solo_layout.addWidget(_label("En solo", "section"), 1)
        self.solo_button = QPushButton("Jouer contre l’IA")
        self.solo_button.setObjectName("primary")
        self.solo_button.clicked.connect(self.request_solo_selected)
        solo_layout.addWidget(self.solo_button)
        layout.addWidget(solo_panel)

        panels = QHBoxLayout()
        panels.setSpacing(14)
        host = QFrame()
        host.setObjectName("lobbyPanel")
        host_layout = QVBoxLayout(host)
        host_layout.setContentsMargins(16, 16, 16, 16)
        host_layout.addWidget(_label("Héberger", "section"))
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
        self._fill_decks()
        self._refresh_recent()
        self._update_controls()

    def _fill_decks(self) -> None:
        selected = self.deck_select.currentData()
        defaults = self.db.default_decks()
        class_order = {hero: index for index, hero in enumerate(CLASS_NAMES) if hero != "NEUTRAL"}
        decks = sorted(self.db.list_decks(), key=lambda deck: (
            deck.id not in defaults.values(), class_order.get(deck.hero_class, 99), deck.name.casefold(),
        ))
        self.deck_select.clear()
        for deck in decks:
            label = f"{deck.name} · {CLASS_NAMES.get(deck.hero_class, deck.hero_class)}"
            if defaults.get(deck.hero_class) == deck.id:
                label = f"★ {label}"
            self.deck_select.addItem(label, deck.id)
        index = self.deck_select.findData(selected) if selected is not None else -1
        self.deck_select.setCurrentIndex(max(0, index))

    def _refresh_recent(self) -> None:
        self.recent.clear()
        for row in self.db.recent_peers():
            item = QListWidgetItem(f"{row['name']}   ·   {row['code']}")
            item.setData(Qt.ItemDataRole.UserRole, row["code"])
            self.recent.addItem(item)

    def _use_recent(self, item: QListWidgetItem) -> None:
        self.join_code.setText(item.data(Qt.ItemDataRole.UserRole))
        self.join_code.setFocus()

    def request_solo_selected(self) -> None:
        if self._phase != "offline" or self._operation is not None:
            return
        deck = self.deck_select.currentData()
        if self._solo or isinstance(deck, int):
            self.solo_requested.emit(deck)

    def set_solo_active(self, active: bool) -> None:
        self._solo = active
        self.solo_button.setText("Reprendre le duel" if active else "Jouer contre l’IA")
        self._update_controls()

    def _update_controls(self) -> None:
        idle = self._phase == "offline" and self._operation is None
        has_deck = self.deck_select.count() > 0
        self.solo_button.setEnabled(idle and (self._solo or has_deck))
        self.deck_select.setEnabled(idle and not self._solo)
        available = idle and not self._solo
        self.host_button.setEnabled(available and has_deck)
        self.join_button.setEnabled(available and has_deck)
        for widget in (self.scope, self.join_code):
            widget.setEnabled(available)
        self.copy.setEnabled(bool(self.host_code.text()))
        self.leave_button.setEnabled(self._phase != "offline" and self._operation is None)
        if available and not has_deck:
            self.status.setText("Enregistre un deck dans la Collection pour jouer en ligne.")

    def _on_status(self, phase: str, detail: str) -> None:
        self._phase = phase
        self.status.setText(detail)
        peer = self.node.peer
        if phase == "connected" and peer is not None:
            code = self._peer_code
            if code and self.node.server is None:
                self.db.remember_peer(code, peer.name)
                self._refresh_recent()
            detail = f"{peer.name} · Standard"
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

    def _selected_offer(self) -> PlayerOffer:
        deck_id = self.deck_select.currentData()
        name = self.db.get_setting("nickname").strip() or "Voyageur"
        deck = self.db.get_deck(deck_id) if isinstance(deck_id, int) else None
        if deck is None:
            raise ValueError("Choisis un deck enregistré.")
        skin = self.db.get_setting(f"hero_skin.{deck.hero_class}", "")
        back = self.db.get_setting("favorite_card_back", "") or "0"
        return PlayerOffer(PlayerProfile(name[:40], deck.hero_class, skin, back), tuple(deck.card_ids))

    def _validate(self, offer: PlayerOffer, rules: str) -> None:
        hero = offer.profile.hero_class
        if rules != STANDARD_RULES:
            raise ValueError("Seul le format Standard est disponible.")
        if hero not in CLASS_NAMES or hero == "NEUTRAL":
            raise ValueError("La classe du deck est invalide.")
        if len(offer.card_ids) != MAX_DECK:
            raise ValueError(f"Le deck doit contenir {MAX_DECK} cartes.")
        cards = self.db.cards_by_ids(list(offer.card_ids))
        grouped_counts = Counter()
        grouped_cards = {}
        for card_id in offer.card_ids:
            card = cards.get(card_id)
            if card is None:
                raise ValueError("Carte inconnue du catalogue local. Synchronise le catalogue.")
            group = card_group_id(card)
            grouped_counts[group] += 1
            grouped_cards.setdefault(group, []).append(card)
        for group, count in grouped_counts.items():
            variants = grouped_cards[group]
            card = variants[0]
            playable = card.type in {"MINION", "SPELL", "WEAPON"} or (card.type == "HERO" and card.cost > 0)
            compatible = hero in card.classes if card.classes else card.allows_class(hero)
            if not playable or not compatible or count > card_group_limit(variants):
                raise ValueError(f"Deck incompatible avec le format choisi : {card.name}.")
            if not is_standard_set(card.card_set):
                raise ValueError(f"Carte hors du format Standard : {card.name}.")
        _, issues, _ = inspect_deck(Deck(0, "Session", hero, list(offer.card_ids)), self.db.all_cards())
        if issues:
            details = "; ".join(f"{self.db.get_card(key).name if self.db.get_card(key) else key} : {issue}"
                                 for key, issue in issues.items())
            raise ValueError(f"Deck incompatible avec le moteur actuel : {details}")

    def start_host(self) -> None:
        if self.host_button.isEnabled():
            self._run(self._host)

    async def _host(self) -> None:
        slot = self._selected_offer()
        port = int(self.db.get_setting("listen_port", "55432"))
        if not 1 <= port <= 65535:
            raise ValueError("Port d’écoute invalide.")
        scope = self.scope.currentData()
        bind = "127.0.0.1" if scope == "local" else "0.0.0.0"
        effective_port = await self.node.host(port, slot, STANDARD_RULES, self._validate, bind=bind)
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
        slot = self._selected_offer()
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
