"""SQLite local : cartes, decks, réglages et historique."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path

from hearthforge.core.models import (
    Card, Deck, STANDARD_SET_RECENCY, STANDARD_SETS, is_standard_set, loads_list,
)

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PACKAGE_ROOT / "data"
ART_DIR = DATA_DIR / "cards_art"
HERO_ART_DIR = ART_DIR / "heroes"
CARD_BACK_DIR = ART_DIR / "card_backs"
DB_PATH = DATA_DIR / "hearthforge.db"
NON_CONSTRUCTED_CARD_SETS = {"BATTLEGROUNDS", "LETTUCE", "TB", "CREDITS"}
BUNDLED_ART_FILES = frozenset({
    "CATA_154t.png", "CATA_154t1.png", "CATA_158t.png", "CATA_190t14.png", "CATA_210t.png",
    "EX1_110t.png", "EX1_116t.png", "EX1_383t.png", "FP1_012t.png", "GAME_005.png",
    "ICC_019t.png", "JAIL_511t.png", "REV_012t.png", "REV_314t.png", "REV_375t.png",
    "TIME_610t2.png", "TLC_468t1.png", "TLC_468t2.png", "UNG_028t.png", "UNG_067t1.png",
    "UNG_809t1.png", "UNG_829t1.png", "UNG_934t1.png", "UNG_954t1.png",
})

_SCHEMA = """
CREATE TABLE IF NOT EXISTS cards (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    card_class TEXT,
    cost INTEGER,
    attack INTEGER,
    health INTEGER,
    type TEXT,
    rarity TEXT,
    text TEXT,
    mechanics TEXT,
    card_set TEXT,
    classes TEXT,
    spell_school TEXT,
    minion_types TEXT,
    rune_cost TEXT,
    collectible INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS decks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    hero_class TEXT NOT NULL,
    card_ids TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT
);
CREATE TABLE IF NOT EXISTS matches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    won INTEGER NOT NULL,
    opponent TEXT,
    hero_class TEXT,
    played_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS recent_peers (
    code TEXT PRIMARY KEY,
    name TEXT,
    seen_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_cards_class ON cards(card_class);
CREATE INDEX IF NOT EXISTS idx_cards_cost ON cards(cost);
"""


def art_file(card_id: str) -> Path:
    direct = ART_DIR / f"{card_id}.png"
    if direct.is_file() or not card_id.startswith("CORE_"):
        return direct
    original = ART_DIR / f"{card_id.removeprefix('CORE_')}.png"
    return original if original.is_file() else direct


def hero_art_file(card_id: str) -> Path:
    return HERO_ART_DIR / f"{card_id}.jpg"


def card_back_file(card_back_id: int | str) -> Path:
    return CARD_BACK_DIR / f"{card_back_id}.png"


def ensure_dirs() -> None:
    ART_DIR.mkdir(parents=True, exist_ok=True)
    HERO_ART_DIR.mkdir(parents=True, exist_ok=True)
    CARD_BACK_DIR.mkdir(parents=True, exist_ok=True)


class Database:
    def __init__(self, path: Path | None = None, *, readonly: bool = False) -> None:
        self.path = path or DB_PATH
        if readonly:
            self._conn = sqlite3.connect(self.path.resolve().as_uri() + "?mode=ro", uri=True)
        else:
            ensure_dirs()
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self._conn = sqlite3.connect(self.path)
            self._conn.executescript(_SCHEMA)
            columns = {row[1] for row in self._conn.execute("PRAGMA table_info(cards)")}
            if "spell_school" not in columns:
                self._conn.execute("ALTER TABLE cards ADD COLUMN spell_school TEXT")
            if "minion_types" not in columns:
                self._conn.execute("ALTER TABLE cards ADD COLUMN minion_types TEXT")
            if "rune_cost" not in columns:
                self._conn.execute("ALTER TABLE cards ADD COLUMN rune_cost TEXT")
            if "collectible" not in columns:
                self._conn.execute("ALTER TABLE cards ADD COLUMN collectible INTEGER NOT NULL DEFAULT 0")
            self._conn.commit()
        self._conn.row_factory = sqlite3.Row

    def close(self) -> None:
        self._conn.close()

    def upsert_cards(self, rows: list[dict]) -> None:
        if not rows:
            return
        with self._conn:
            self._conn.executemany(
                """
                INSERT INTO cards (
                    id, name, card_class, cost, attack, health, type, rarity,
                    text, mechanics, card_set, classes, spell_school, minion_types, rune_cost, collectible
                ) VALUES (
                    :id, :name, :card_class, :cost, :attack, :health, :type, :rarity,
                    :text, :mechanics, :card_set, :classes, :spell_school, :minion_types, :rune_cost, :collectible
                )
                ON CONFLICT(id) DO UPDATE SET
                    name = excluded.name,
                    card_class = excluded.card_class,
                    cost = excluded.cost,
                    attack = excluded.attack,
                    health = excluded.health,
                    type = excluded.type,
                    rarity = excluded.rarity,
                    text = excluded.text,
                    mechanics = excluded.mechanics,
                    card_set = excluded.card_set,
                    classes = excluded.classes,
                    spell_school = excluded.spell_school,
                    minion_types = excluded.minion_types,
                    rune_cost = coalesce(excluded.rune_cost, cards.rune_cost),
                    collectible = excluded.collectible
                """,
                ({"spell_school": None, "minion_types": None, "rune_cost": None,
                  "collectible": 0, **row} for row in rows),
            )

    def card_count(self) -> int:
        return len(self.search_cards())

    def playable_count(self) -> int:
        return len(self.search_cards())

    def remove_non_constructed_cards(self) -> int:
        marks = ",".join("?" for _ in NON_CONSTRUCTED_CARD_SETS)
        cursor = self._conn.execute(
            f"DELETE FROM cards WHERE card_set IN ({marks}) OR id LIKE 'BG%'",
            tuple(NON_CONSTRUCTED_CARD_SETS),
        )
        self._conn.commit()
        return int(cursor.rowcount)

    def remove_non_standard_cards(self) -> int:
        allowed = (*STANDARD_SETS, "HERO_SKINS")
        marks = ",".join("?" for _ in allowed)
        cursor = self._conn.execute(
            f"DELETE FROM cards WHERE coalesce(card_set, '') NOT IN ({marks})",
            allowed,
        )
        self._conn.commit()
        return int(cursor.rowcount)

    def remove_cards_missing_from_sync(self, card_ids: list[str]) -> int:
        """Prune stale prints using a temporary table to avoid SQLite bind limits."""
        with self._conn:
            self._conn.execute(
                "CREATE TEMP TABLE IF NOT EXISTS synced_card_ids (id TEXT PRIMARY KEY)"
            )
            self._conn.execute("DELETE FROM synced_card_ids")
            self._conn.executemany(
                "INSERT OR IGNORE INTO synced_card_ids (id) VALUES (?)",
                ((card_id,) for card_id in card_ids),
            )
            cursor = self._conn.execute(
                "DELETE FROM cards WHERE id NOT IN (SELECT id FROM synced_card_ids)"
            )
        return int(cursor.rowcount)

    def clear_synced_catalog(self) -> int:
        """Clear imported card data while preserving decks, settings and match history."""
        cursor = self._conn.execute("DELETE FROM cards")
        self._conn.execute("DELETE FROM settings WHERE key IN ('patch_version', 'last_sync')")
        self._conn.commit()
        return int(cursor.rowcount)

    def get_card(self, card_id: str) -> Card | None:
        row = self._conn.execute("SELECT * FROM cards WHERE id = ?", (card_id,)).fetchone()
        return _card_from_row(row) if row else None

    def cards_by_ids(self, card_ids: list[str]) -> dict[str, Card]:
        if not card_ids:
            return {}
        unique = list(dict.fromkeys(card_ids))
        placeholders = ",".join("?" for _ in unique)
        rows = self._conn.execute(
            f"SELECT * FROM cards WHERE id IN ({placeholders})",
            unique,
        ).fetchall()
        return {row["id"]: _card_from_row(row) for row in rows}

    def all_cards(self) -> dict[str, Card]:
        rows = self._conn.execute("SELECT * FROM cards").fetchall()
        return {row["id"]: _card_from_row(row) for row in rows}

    def search_cards(
        self,
        card_class: str | None = None,
        cost: int | None = None,
        rarities: list[str] | None = None,
        query: str = "",
    ) -> list[Card]:
        clauses = [
            "collectible = 1",
            "(type IN ('MINION', 'SPELL', 'WEAPON', 'LOCATION') OR (type = 'HERO' AND cost > 0))",
        ]
        # Set legality is explicit so old collectible expansions cannot leak
        # into the Standard deck builder after a sync.
        rows = [row for row in self._conn.execute(
            f"SELECT * FROM cards WHERE {' AND '.join(clauses)}"
        ) if is_standard_set(row["card_set"])]
        # Keep the newest Standard print per localized card name.
        newest: dict[str, sqlite3.Row] = {}
        for row in rows:
            key = " ".join((row["name"] or "").casefold().split())
            current = newest.get(key)
            candidate_rank = STANDARD_SET_RECENCY.get(row["card_set"], -1)
            current_rank = STANDARD_SET_RECENCY.get(current["card_set"], -1) if current else -1
            if current is None or candidate_rank > current_rank or (
                candidate_rank == current_rank and row["id"] > current["id"]
            ):
                newest[key] = row
        cards = [_card_from_row(row) for row in newest.values()]
        if card_class:
            cards = [card for card in cards if card.card_class == card_class]
        if cost is not None:
            cards = [card for card in cards if (card.cost >= 7 if cost >= 7 else card.cost == cost)]
        if rarities:
            cards = [card for card in cards if card.rarity in rarities]
        cards.sort(key=lambda card: (card.cost, card.name.casefold()))
        needle = query.strip().casefold()
        if not needle:
            return cards
        return [
            card
            for card in cards
            if needle in card.name.casefold() or needle in card.text.casefold()
        ]

    def save_deck(self, name: str, hero_class: str, card_ids: list[str], deck_id: int | None = None) -> int:
        payload = json.dumps(card_ids, ensure_ascii=False)
        if deck_id:
            self._conn.execute(
                "UPDATE decks SET name = ?, hero_class = ?, card_ids = ? WHERE id = ?",
                (name, hero_class, payload, deck_id),
            )
            self._conn.commit()
            return deck_id
        cursor = self._conn.execute(
            "INSERT INTO decks (name, hero_class, card_ids) VALUES (?, ?, ?)",
            (name, hero_class, payload),
        )
        self._conn.commit()
        return int(cursor.lastrowid)

    def delete_deck(self, deck_id: int) -> None:
        self._conn.execute("DELETE FROM decks WHERE id = ?", (deck_id,))
        self._conn.execute(
            "DELETE FROM settings WHERE key LIKE 'starter_deck.%' AND value = ?",
            (str(deck_id),),
        )
        self._conn.commit()

    def install_starter_decks(self) -> tuple[int, int]:
        """Install the bundled decks after a catalogue sync, without replacing user defaults."""
        manifest_path = DATA_DIR / "starter_decks.json"
        if not manifest_path.is_file():
            return 0, 0
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        installed = 0
        waiting_for_cards = 0
        existing_decks = self.list_decks()
        defaults = self.default_decks()

        for entry in manifest.get("decks", []):
            hero_class = str(entry.get("hero_class", ""))
            name = str(entry.get("name", "")).strip()
            card_ids = entry.get("card_ids", [])
            if not hero_class or not name or len(card_ids) != 30:
                continue

            marker = f"starter_deck.v1.{hero_class}"
            marked_id = self.get_setting(marker)
            if marked_id.isdigit() and self.get_deck(int(marked_id)) is not None:
                continue

            if any(self.get_card(card_id) is None for card_id in card_ids):
                waiting_for_cards += 1
                continue

            # Recognize the same decks already present in an existing local database.
            existing = next((deck for deck in existing_decks
                             if deck.hero_class == hero_class and deck.card_ids == card_ids), None)
            deck_id = existing.id if existing is not None else self.save_deck(name, hero_class, card_ids)
            if existing is None:
                installed += 1
                existing_decks.append(Deck(deck_id, name, hero_class, list(card_ids)))
            self.set_setting(marker, str(deck_id))
            if hero_class not in defaults:
                self.set_setting(f"default_deck.{hero_class}", str(deck_id))
                defaults[hero_class] = deck_id

        return installed, waiting_for_cards

    def list_decks(self) -> list[Deck]:
        rows = self._conn.execute("SELECT * FROM decks ORDER BY id").fetchall()
        return [
            Deck(
                id=int(row["id"]),
                name=row["name"],
                hero_class=row["hero_class"],
                card_ids=loads_list(row["card_ids"]),
            )
            for row in rows
        ]

    def get_deck(self, deck_id: int) -> Deck | None:
        row = self._conn.execute("SELECT * FROM decks WHERE id = ?", (deck_id,)).fetchone()
        if not row:
            return None
        return Deck(
            id=int(row["id"]),
            name=row["name"],
            hero_class=row["hero_class"],
            card_ids=loads_list(row["card_ids"]),
        )

    def default_decks(self) -> dict[str, int]:
        rows = self._conn.execute(
            """
            SELECT decks.hero_class, decks.id
            FROM decks JOIN settings
                ON settings.key = 'default_deck.' || decks.hero_class
                AND settings.value = CAST(decks.id AS TEXT)
            """
        )
        return {row["hero_class"]: row["id"] for row in rows}

    def get_setting(self, key: str, default: str = "") -> str:
        row = self._conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        if not row or row["value"] is None:
            return default
        return str(row["value"])

    def set_setting(self, key: str, value: str) -> None:
        self._conn.execute(
            """
            INSERT INTO settings (key, value) VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """,
            (key, value),
        )
        self._conn.commit()

    def record_match(self, won: bool, opponent: str, hero_class: str) -> None:
        self._conn.execute(
            "INSERT INTO matches (won, opponent, hero_class, played_at) VALUES (?, ?, ?, ?)",
            (1 if won else 0, opponent, hero_class, datetime.now().isoformat(timespec="minutes")),
        )
        self._conn.commit()

    def match_stats(self) -> tuple[int, int]:
        row = self._conn.execute("SELECT COUNT(*) AS n, COALESCE(SUM(won), 0) AS w FROM matches").fetchone()
        return int(row["w"]), int(row["n"])

    def remember_peer(self, code: str, name: str) -> None:
        self._conn.execute(
            """
            INSERT INTO recent_peers (code, name, seen_at) VALUES (?, ?, ?)
            ON CONFLICT(code) DO UPDATE SET name = excluded.name, seen_at = excluded.seen_at
            """,
            (code, name, datetime.now().isoformat(timespec="minutes")),
        )
        self._conn.commit()

    def recent_peers(self) -> list[dict]:
        rows = self._conn.execute(
            "SELECT code, name, seen_at FROM recent_peers ORDER BY seen_at DESC LIMIT 8"
        ).fetchall()
        return [{"code": row["code"], "name": row["name"], "seen_at": row["seen_at"]} for row in rows]


def _card_from_row(row: sqlite3.Row) -> Card:
    attack = row["attack"]
    health = row["health"]
    return Card(
        id=row["id"],
        name=row["name"],
        card_class=row["card_class"] or "NEUTRAL",
        cost=int(row["cost"] or 0),
        attack=None if attack is None else int(attack),
        health=None if health is None else int(health),
        type=row["type"] or "MINION",
        rarity=row["rarity"] or "COMMON",
        text=row["text"] or "",
        mechanics=loads_list(row["mechanics"]),
        card_set=row["card_set"] or "",
        classes=loads_list(row["classes"]),
        spell_school=row["spell_school"] if "spell_school" in row.keys() else None,
        minion_types=(tuple(loads_list(row["minion_types"]))
                      if "minion_types" in row.keys() and row["minion_types"] is not None else None),
        rune_cost=json.loads(row["rune_cost"]) if "rune_cost" in row.keys() and row["rune_cost"] else None,
    )
