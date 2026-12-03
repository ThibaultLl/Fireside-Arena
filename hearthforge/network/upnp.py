"""Ouverture de port via UPnP. L'échec ne bloque pas la partie."""

from __future__ import annotations


def try_map_port(port: int) -> tuple[bool, str]:
    """Retourne ``(ok, ip_publique ou message)``."""
    try:
        import miniupnpc
    except ImportError:
        return False, "miniupnpc n'est pas installé"
    try:
        upnp = miniupnpc.UPnP()
        upnp.discoverdelay = 300
        found = upnp.discover()
        if not found:
            return False, "Aucun routeur UPnP détecté"
        upnp.selectigd()
        mapped = upnp.addportmapping(port, "TCP", upnp.lanaddr, port, "HearthForge", "")
        external = upnp.externalipaddress() or ""
        if mapped:
            return True, external
        return False, "Le routeur a refusé l'ouverture du port"
    except Exception as exc:  # noqa: BLE001 — UPnP échoue de façon très variable
        return False, str(exc)


def release_port(port: int) -> None:
    try:
        import miniupnpc
    except ImportError:
        return
    try:
        upnp = miniupnpc.UPnP()
        upnp.discoverdelay = 200
        if not upnp.discover():
            return
        upnp.selectigd()
        upnp.deleteportmapping(port, "TCP")
    except Exception:
        return
