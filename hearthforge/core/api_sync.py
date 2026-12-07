"""Téléchargement du catalogue français et des illustrations 512 px."""

from __future__ import annotations

import asyncio
import json
import re
import unicodedata
from contextlib import suppress
from datetime import datetime
from tempfile import NamedTemporaryFile
from pathlib import Path
from typing import TextIO

import httpx
from PySide6.QtCore import QObject, Signal

from hearthforge.core.database import (
    ART_DIR, BUNDLED_ART_FILES, DATA_DIR, NON_CONSTRUCTED_CARD_SETS, Database, art_file, card_back_file,
    ensure_dirs, hero_art_file,
)
from hearthforge.core.models import STANDARD_SETS

JSON_URL = "https://api.hearthstonejson.com/v1/latest/frFR/cards.json"
IMAGE_URL = "https://art.hearthstonejson.com/v1/render/latest/frFR/512x/{card_id}.png"
HERO_IMAGE_URL = "https://art.hearthstonejson.com/v1/512x/{card_id}.jpg"
CARD_BACKS_URL = "https://raw.githubusercontent.com/Zero-to-Heroes/hs-reference-data/master/src/card-backs.json"
CARD_BACK_IMAGE_URL = "https://d15f34w2p8l1cc.cloudfront.net/hearthstone/card-backs/{slug}.png"
CARD_BACK_WIKI_API = "https://hearthstone.wiki.gg/api.php"
MAX_PARALLEL_RENDERS = 5
MAX_PARALLEL_HERO_PORTRAITS = 4
MAX_PARALLEL_CARD_BACKS = 2
_PLAYABLE = {"MINION", "SPELL", "WEAPON", "HERO", "LOCATION"}


def format_size(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} o"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.0f} Ko"
    if num_bytes < 1024 * 1024 * 1024:
        return f"{num_bytes / (1024 * 1024):.1f} Mo"
    return f"{num_bytes / (1024 * 1024 * 1024):.2f} Go"


def art_storage_bytes() -> int:
    if not ART_DIR.exists():
        return 0
    return sum(path.stat().st_size for path in ART_DIR.rglob("*.*") if path.is_file())


def _row_from_api(raw: dict) -> dict | None:
    card_type = raw.get("type")
    if card_type not in _PLAYABLE:
        return None
    card_id = raw.get("id")
    if not isinstance(card_id, str):
        return None
    card_set = raw.get("set") or ""
    # Keep collectible definitions and Standard tokens used by the game engine;
    # alternate hero portraits remain available to the hero selection screen.
    if card_set not in STANDARD_SETS and card_set != "HERO_SKINS":
        return None
    if card_set in NON_CONSTRUCTED_CARD_SETS or card_id.startswith("BG"):
        return None
    name = raw.get("name")
    if not re.fullmatch(r"[A-Za-z0-9_]+", card_id) or not name:
        return None
    health = raw.get("health")
    if health is None and card_type in {"WEAPON", "LOCATION"}:
        health = raw.get("durability")
    mechanics = raw.get("mechanics") or []
    classes = raw.get("classes") or []
    races = raw.get("races") or ([raw["race"]] if raw.get("race") else [])

    return {
        "id": card_id,
        "name": name,
        "card_class": raw.get("cardClass") or "NEUTRAL",
        "cost": int(raw.get("cost") or 0),
        "attack": raw.get("attack"),
        "health": health,
        "type": card_type,
        "rarity": raw.get("rarity") or "FREE",
        "text": raw.get("text") or "",
        "mechanics": json.dumps(list(mechanics), ensure_ascii=False),
        "card_set": card_set,
        "classes": json.dumps(list(classes), ensure_ascii=False),
        "spell_school": raw.get("spellSchool") or "",
        "minion_types": json.dumps(races, ensure_ascii=False),
        "rune_cost": json.dumps(raw.get("runeCost") or {}),
        "collectible": 1 if raw.get("collectible") is True else 0,
    }


class CardSync(QObject):
    """Synchronise la base et le cache d'images sans bloquer Qt (boucle qasync)."""

    log_line = Signal(str)
    progress = Signal(int, str, str)
    counts = Signal(str, int, int, str, int, int)
    stats = Signal(int, str, str, str)
    finished = Signal()
    failed = Signal(str)

    def __init__(self, database: Database) -> None:
        super().__init__()
        self.db = database
        self._task: asyncio.Task | None = None

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    def start(self) -> None:
        if not self.running:
            self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        if self.running:
            self._task.cancel()
            with suppress(asyncio.CancelledError):
                await self._task

    def emit_stats(self, version: str | None = None) -> None:
        stored_version = version or self.db.get_setting("patch_version", "—")
        last = self.db.get_setting("last_sync", "Jamais")
        self.stats.emit(
            self.db.card_count(),
            format_size(art_storage_bytes()),
            stored_version,
            last,
        )

    def clear_imported_data(self) -> int:
        """Remove synchronized catalog and downloaded artwork, preserving player data."""
        if self.running:
            raise RuntimeError("Arrête la synchronisation avant de nettoyer les données importées.")
        removed = self.db.clear_synced_catalog()
        if ART_DIR.exists():
            for path in ART_DIR.rglob("*"):
                if path.is_file() and path.name not in BUNDLED_ART_FILES:
                    path.unlink(missing_ok=True)
            for path in sorted(ART_DIR.rglob("*"), key=lambda item: len(item.parts), reverse=True):
                if path.is_dir() and not path.is_symlink():
                    with suppress(OSError):
                        path.rmdir()
        (DATA_DIR / "card-backs.json").unlink(missing_ok=True)
        (DATA_DIR / "sync.log").write_text("", encoding="utf-8")
        ensure_dirs()
        return removed

    async def _run(self) -> None:
        self.progress.emit(0, "cards.json", "Téléchargement")
        self.counts.emit("cards.json", 0, 1, "Rendus 512x", 0, 0)
        try:
            ensure_dirs()
            with (DATA_DIR / "sync.log").open("a", encoding="utf-8") as journal:
                async with httpx.AsyncClient(
                    timeout=httpx.Timeout(30.0, connect=10.0),
                    limits=httpx.Limits(max_connections=8, max_keepalive_connections=4),
                    follow_redirects=True,
                    headers={"User-Agent": "HearthForge/1.0"},
                ) as client:
                    unavailable, failed = await self._download(client, journal)
            self.emit_stats()
            details = []
            if unavailable:
                details.append(f"{unavailable} rendu(s) indisponible(s) sur HearthstoneJSON (404)")
            if failed:
                details.append(f"{failed} rendu(s) à réessayer")
            if details:
                self.progress.emit(100, "Terminé avec avertissements", " · ".join(details))
            else:
                self.progress.emit(100, "Terminé", "Catalogue et rendus à jour")
        except Exception as exc:
            self.failed.emit(str(exc))
        else:
            self.finished.emit()

    async def _download(self, client: httpx.AsyncClient, journal: TextIO) -> tuple[int, int]:
        try:
            response = await client.get(JSON_URL)
        except httpx.HTTPError:
            self._log(journal, "ERR", httpx.URL(JSON_URL).path, 0)
            raise
        self._log(journal, str(response.status_code), response.url.path, len(response.content))
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, list):
            raise ValueError("Format du catalogue inattendu.")
        rows = [row for row in (_row_from_api(item) for item in payload) if row]
        if not rows:
            raise ValueError("Le catalogue ne contient aucune carte jouable.")
        self.db.upsert_cards(rows)
        stale = self.db.remove_cards_missing_from_sync([row["id"] for row in rows])
        if stale:
            self.log_line.emit(f"{stale} ancienne(s) entrée(s) absente(s) de la source retirée(s).")
        outdated = self.db.remove_non_standard_cards()
        if outdated:
            self.log_line.emit(f"{outdated} carte(s) hors Standard retirée(s) du catalogue.")
        removed = self.db.remove_non_constructed_cards()
        if removed:
            self.log_line.emit(f"{removed} carte(s) de modes non concernés retirée(s) du catalogue construit.")
        starter_decks, pending_decks = self.db.install_starter_decks()
        if starter_decks:
            self.log_line.emit(f"{starter_decks} deck(s) de classe ajouté(s) depuis le pack de départ.")
        if pending_decks:
            self.log_line.emit(
                f"{pending_decks} deck(s) de départ seront ajoutés après synchronisation de leurs cartes manquantes."
            )
        self.db.set_setting("patch_version", _version_from_url(str(response.url)))
        stamp = datetime.now().strftime("%d/%m/%Y %H:%M")
        self.db.set_setting("last_sync", stamp)
        self.emit_stats()

        # Alternate heroes have portrait renders rather than full card renders.
        hero_ids = [row["id"] for row in rows if row["type"] == "HERO" and row["card_set"] == "HERO_SKINS"]
        hero_ids.extend(f"HERO_{index:02d}" for index in range(1, 12))
        await self._download_hero_portraits(client, journal, hero_ids)
        await self._download_card_backs(client, journal)

        pending = []
        for row in rows:
            # HERO portraits are downloaded above; the full-card render
            # endpoint does not serve these IDs.
            if row["type"] == "HERO":
                continue
            render_id = row["id"].removeprefix("CORE_")
            path = art_file(render_id)
            if not path.is_file() or path.stat().st_size == 0:
                pending.append(render_id)
        pending = list(dict.fromkeys(pending))

        total = len(pending)
        done = unavailable = failed = 0
        self.counts.emit("cards.json", 1, 1, "Rendus 512x", 0, total)

        async def fetch_one(card_id: str) -> None:
            nonlocal done, unavailable, failed
            url = IMAGE_URL.format(card_id=card_id)
            relative_path = httpx.URL(url).path
            size = 0
            try:
                image = await client.get(url)
                status = str(image.status_code)
                size = len(image.content)
                if image.status_code == 200 and image.content.startswith(b"\x89PNG\r\n\x1a\n"):
                    _save_render(art_file(card_id), image.content)
                elif image.status_code == 404:
                    unavailable += 1
                else:
                    failed += 1
                    if image.status_code == 200:
                        status = "200 · PNG invalide"
            except (httpx.HTTPError, OSError) as exc:
                failed += 1
                status = f"ERR · {type(exc).__name__}"

            self._log(journal, status, relative_path, size)
            done += 1
            self.counts.emit("cards.json", 1, 1, "Rendus 512x", done, total)
            self.progress.emit(int(done * 100 / total), "Rendus 512x", relative_path)

        # qasync schedules each task through a Qt timer. Keep the task count
        # bounded even when thousands of illustrations are missing.
        remaining = iter(pending)

        async def fetch_pending() -> None:
            for card_id in remaining:
                await fetch_one(card_id)

        workers = [asyncio.create_task(fetch_pending()) for _ in range(min(total, MAX_PARALLEL_RENDERS))]
        try:
            await asyncio.gather(*workers)
        finally:
            for worker in workers:
                if not worker.done():
                    worker.cancel()
            await asyncio.gather(*workers, return_exceptions=True)
        return unavailable, failed

    async def _download_hero_portraits(self, client: httpx.AsyncClient, journal: TextIO, hero_ids: list[str]) -> None:
        hero_ids = list(dict.fromkeys(hero_ids))

        async def fetch(card_id: str) -> None:
            path = hero_art_file(card_id)
            if path.is_file() and path.stat().st_size:
                return
            url = HERO_IMAGE_URL.format(card_id=card_id)
            try:
                response = await client.get(url)
                if response.status_code == 200 and response.content[:3] == b"\xff\xd8\xff":
                    _save_render(path, response.content)
                    status = "200"
                else:
                    status = str(response.status_code)
                self._log(journal, status, response.url.path, len(response.content))
            except httpx.HTTPError as exc:
                self._log(journal, f"ERR · {type(exc).__name__}", httpx.URL(url).path, 0)

        remaining = iter(hero_ids)

        async def worker() -> None:
            for card_id in remaining:
                await fetch(card_id)

        workers = [asyncio.create_task(worker()) for _ in range(min(len(hero_ids), MAX_PARALLEL_HERO_PORTRAITS))]
        await asyncio.gather(*workers)

    async def _download_card_backs(self, client: httpx.AsyncClient, journal: TextIO) -> None:
        try:
            response = await client.get(CARD_BACKS_URL)
            response.raise_for_status()
            entries = response.json()
            if not isinstance(entries, list):
                return
            if not any(isinstance(item, dict) and item.get("id") == 0 for item in entries):
                entries.insert(0, {"id": 0, "name": "Classique"})
            (DATA_DIR / "card-backs.json").write_text(
                json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        except (httpx.HTTPError, ValueError, OSError):
            return

        # Keep the wiki lookup and image hosts below their request rate limits.
        async def fetch(entry: dict) -> None:
            back_id, name = entry.get("id"), entry.get("name")
            if not isinstance(back_id, int) or not isinstance(name, str):
                return
            path = card_back_file(back_id)
            if path.is_file():
                try:
                    with path.open("rb") as cached:
                        if cached.read(8) == b"\x89PNG\r\n\x1a\n":
                            return
                except OSError:
                    pass
            ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().strip()
            filename = re.sub(r"[^A-Za-z0-9]+", "_", ascii_name).strip("_")
            filenames = ("Default", "Classic") if back_id == 0 else (filename,)
            urls = []
            for attempt in range(3):
                try:
                    lookup = await client.get(CARD_BACK_WIKI_API, params={
                        "action": "query", "titles": f"File:CardBack{back_id}.png",
                        "prop": "imageinfo", "iiprop": "url", "format": "json",
                    })
                    if lookup.status_code == 200:
                        pages = lookup.json().get("query", {}).get("pages", {})
                        urls.extend(
                            info.get("url") for page in pages.values()
                            for info in page.get("imageinfo", []) if isinstance(info.get("url"), str)
                        )
                        break
                    if lookup.status_code not in {429, 500, 502, 503, 504}:
                        break
                except (httpx.HTTPError, ValueError, AttributeError):
                    if attempt == 2:
                        break
                await asyncio.sleep(0.5 * (attempt + 1))
            urls.extend(
                f"https://wow.zamimg.com/images/hearthstone/backs/original/Card_Back_{alias}.png"
                for alias in filenames
            )
            urls.append(CARD_BACK_IMAGE_URL.format(
                slug="classic" if back_id == 0 else re.sub(r"[^a-z0-9]+", "-", ascii_name.casefold()).strip("-")
            ))
            status, logged_path, size = "404", "", 0
            for url in urls:
                try:
                    image = await client.get(url)
                    status, logged_path, size = str(image.status_code), image.url.path, len(image.content)
                    if image.status_code == 200 and image.content.startswith(b"\x89PNG\r\n\x1a\n"):
                        _save_render(path, image.content)
                        break
                except (httpx.HTTPError, OSError) as exc:
                    status, logged_path = f"ERR · {type(exc).__name__}", httpx.URL(url).path
            self._log(journal, status, logged_path, size)

        # Never schedule one asyncio/qasync task per card back: Windows maps
        # these waits to USER timer objects and the full catalogue can exhaust
        # that quota. A small fixed worker pool keeps timer usage bounded.
        remaining = iter(entries)

        async def worker() -> None:
            for entry in remaining:
                await fetch(entry)

        workers = [asyncio.create_task(worker()) for _ in range(min(len(entries), MAX_PARALLEL_CARD_BACKS))]
        await asyncio.gather(*workers)

    def _log(self, journal: TextIO, status: str, path: str, size: int) -> None:
        clock = datetime.now().strftime("%H:%M:%S")
        line = f"[{clock}] GET  {status}  {path}  {format_size(size)}"
        try:
            journal.write(line + "\n")
            journal.flush()
        except OSError:
            self.log_line.emit(f"{line} · Écriture de sync.log impossible")
        else:
            self.log_line.emit(line)


def _save_render(path: Path, content: bytes) -> None:
    with NamedTemporaryFile(dir=path.parent, suffix=".part", delete=False) as output:
        temporary = Path(output.name)
    try:
        temporary.write_bytes(content)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def _version_from_url(url: str) -> str:
    parts = url.rstrip("/").split("/")
    for part in parts:
        if part.isdigit():
            return f"build {part}"
    return "latest"
