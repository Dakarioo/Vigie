"""Predefined protocols and resolution of the effective configuration of a source."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from pydantic import ValidationError

from vigie.config.messages import describe_errors
from vigie.errors import ConfigurationError
from vigie.models.config import (
    DEFAULT_INTERVAL_SECONDS,
    ChecksConfig,
    ProtocolConfig,
    RetryConfig,
    Settings,
    SourceConfig,
)

_OFF = {"enabled": False}
_ON = {"enabled": True}


def _preset(identifier: str, name: str, description: str, checks: dict[str, Any]) -> ProtocolConfig:
    return ProtocolConfig.model_validate(
        {"id": identifier, "name": name, "description": description, "checks": checks}
    )


BUILTIN_PROTOCOLS: dict[str, ProtocolConfig] = {
    protocol.id: protocol
    for protocol in (
        _preset(
            "disponibilite",
            "Disponibilité",
            "Réponse HTTP et temps de réponse.",
            {
                "availability": _ON,
                "latency": _ON,
                "schema": _OFF,
                "volume": _OFF,
                "freshness": _OFF,
                "content": _OFF,
            },
        ),
        _preset(
            "structure",
            "Structure",
            "Validité du format, schéma et mutations JSON ou CSV.",
            {
                "availability": _ON,
                "latency": _OFF,
                "schema": _ON,
                "volume": _OFF,
                "freshness": _OFF,
                "content": _ON,
            },
        ),
        _preset(
            "fraicheur",
            "Fraîcheur",
            "Ancienneté des données. Les seuils et la date de référence se règlent par source.",
            {
                "availability": _ON,
                "latency": _OFF,
                "schema": _OFF,
                "volume": _OFF,
                "freshness": _ON,
                "content": _ON,
            },
        ),
        _preset(
            "complet",
            "Complet",
            "Tous les contrôles compatibles avec la source.",
            {
                "availability": _ON,
                "latency": _ON,
                "schema": _ON,
                "volume": _ON,
                "freshness": _ON,
                "content": _ON,
            },
        ),
    )
}


def deep_merge(base: Mapping[str, Any], override: Mapping[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in override.items():
        current = merged.get(key)
        if isinstance(current, Mapping) and isinstance(value, Mapping):
            merged[key] = deep_merge(current, value)
        else:
            merged[key] = value
    return merged


def flatten_protocol(
    identifier: str, protocols: Mapping[str, ProtocolConfig]
) -> dict[str, dict[str, Any]]:
    """Merge a protocol with the ones it extends, from the most generic to the most specific."""
    chain: list[ProtocolConfig] = []
    current: str | None = identifier
    while current is not None:
        protocol = protocols.get(current)
        if protocol is None:
            raise ConfigurationError(f"Le protocole « {current} » n'existe pas.")
        if protocol in chain:
            raise ConfigurationError(f"Le protocole « {identifier} » s'étend lui-même.")
        chain.append(protocol)
        current = protocol.extends
    merged: dict[str, Any] = {"checks": {}, "retry": {}}
    for protocol in reversed(chain):
        explicit = protocol.explicit()
        for key in ("checks", "retry", "interval_seconds"):
            if key in explicit:
                merged = deep_merge(merged, {key: explicit[key]})
    return merged


def resolve_protocol(identifier: str, protocols: Mapping[str, ProtocolConfig]) -> ProtocolConfig:
    """Protocol with every value filled in, inherited and default ones included."""
    merged = flatten_protocol(identifier, protocols)
    own = protocols[identifier]
    try:
        return ProtocolConfig.model_validate(
            {
                "id": own.id,
                "name": own.name,
                "description": own.description,
                "extends": own.extends,
                "interval_seconds": merged.get("interval_seconds"),
                "checks": ChecksConfig.model_validate(merged["checks"]).model_dump(),
                "retry": RetryConfig.model_validate(merged["retry"]).model_dump(),
            }
        )
    except ValidationError as error:
        raise ConfigurationError(
            f"Le protocole « {identifier} » est incohérent avec celui qu'il étend.",
            describe_errors(error),
        ) from None


def resolve_source(
    source: SourceConfig, protocols: Mapping[str, ProtocolConfig], settings: Settings
) -> SourceConfig:
    """Return the effective configuration: protocol values overridden by explicit ones."""
    inherited: dict[str, Any] = (
        flatten_protocol(source.protocol, protocols)
        if source.protocol
        else {"checks": {}, "retry": {}}
    )
    explicit = source.explicit()
    try:
        checks = ChecksConfig.model_validate(
            deep_merge(inherited["checks"], explicit.get("checks", {}))
        )
        retry = RetryConfig.model_validate(
            deep_merge(inherited["retry"], explicit.get("retry", {}))
        )
        return SourceConfig.model_validate(
            {
                **explicit,
                "checks": checks.model_dump(),
                "retry": retry.model_dump(),
                "interval_seconds": source.interval_seconds
                or inherited.get("interval_seconds")
                or DEFAULT_INTERVAL_SECONDS,
                "timeout_seconds": source.timeout_seconds or settings.default_timeout_seconds,
            }
        )
    except ValidationError as error:
        raise ConfigurationError(
            f"La source « {source.id} » est incompatible avec son protocole.",
            describe_errors(error),
        ) from None
