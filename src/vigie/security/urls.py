"""Static URL validation and IP address policy (SSRF protection)."""

from __future__ import annotations

import ipaddress
from urllib.parse import urlsplit

IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address

# Public addresses that nevertheless expose cloud platform services.
_CLOUD_SERVICE_ADDRESSES = frozenset({ipaddress.ip_address("168.63.129.16")})
_NAT64 = ipaddress.ip_network("64:ff9b::/96")


def validate_url(url: str) -> None:
    """Raise ``ValueError`` when the URL must be refused whatever it resolves to."""
    if any(ord(char) <= 32 or ord(char) == 127 for char in url) or "\\" in url:
        raise ValueError("l'URL contient des caractères interdits")
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        raise ValueError("URL illisible") from None
    if parts.scheme.lower() not in ("http", "https"):
        raise ValueError("seuls les protocoles http et https sont autorisés")
    if not parts.hostname:
        raise ValueError("l'URL ne contient pas de nom d'hôte")
    if "@" in parts.netloc:
        raise ValueError("l'URL ne doit pas contenir d'identifiants intégrés")
    if "$" in parts.netloc:
        raise ValueError("une variable ne peut pas définir l'hôte de l'URL")
    if port == 0:
        raise ValueError("port invalide")
    literal = literal_address(parts.hostname)
    # Loopback literals are left to the connection guard, which alone knows whether
    # the local demonstration server has been explicitly authorized.
    if literal is not None and not literal.is_loopback and is_forbidden(literal):
        raise ValueError("l'adresse IP ciblée est locale, privée ou réservée")


def literal_address(host: str) -> IPAddress | None:
    try:
        return ipaddress.ip_address(host.strip("[]").split("%")[0])
    except ValueError:
        return None


def _embedded_ipv4(address: ipaddress.IPv6Address) -> ipaddress.IPv4Address | None:
    """IPv4 address reachable through a mapped, 6to4, Teredo or NAT64 IPv6 address."""
    if address.ipv4_mapped:
        return address.ipv4_mapped
    if address.sixtofour:
        return address.sixtofour
    if address.teredo:
        return address.teredo[1]
    if address in _NAT64:
        return ipaddress.IPv4Address(int(address) & 0xFFFFFFFF)
    return None


def is_forbidden(address: IPAddress) -> bool:
    """True for loopback, private, link-local, reserved, multicast and metadata addresses."""
    if isinstance(address, ipaddress.IPv6Address):
        embedded = _embedded_ipv4(address)
        if embedded is not None:
            return is_forbidden(embedded)
    return (
        not address.is_global
        or address.is_multicast
        or address.is_reserved
        or address in _CLOUD_SERVICE_ADDRESSES
    )
