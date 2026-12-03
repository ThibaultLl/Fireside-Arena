"""Code de session court : IPv4 + port sur 6 octets, préfixe HF-."""

from __future__ import annotations

import ipaddress
import re

_CODE = re.compile(r"^HF-([0-9A-F]{12})$")


def encode_session(ip: str, port: int) -> str:
    """Encode ``82.120.45.10:55432`` en ``HF-52782D0AD888``."""
    if not 1 <= int(port) <= 65535:
        raise ValueError("Port invalide")
    packed = ipaddress.IPv4Address(ip).packed + int(port).to_bytes(2, "big")
    return "HF-" + packed.hex().upper()


def decode_session(code: str) -> tuple[str, int]:
    match = _CODE.match(code.strip().upper())
    if not match:
        raise ValueError("Code de session invalide")
    data = bytes.fromhex(match.group(1))
    ip = str(ipaddress.IPv4Address(data[:4]))
    port = int.from_bytes(data[4:6], "big")
    if not 1 <= port <= 65535:
        raise ValueError("Port invalide")
    return ip, port
