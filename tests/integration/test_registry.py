"""Protocol management, portable configuration and trial of a source."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from vigie import ConfigurationError, ConflictError, NotFoundError, ProtocolConfig, VigieEngine
from vigie.config.loader import dump_config, parse_config
from vigie.demo.server import DemoServer
from vigie.models.config import SourceConfig
from vigie.models.enums import ErrorKind, Outcome
from vigie.security.secrets import shareable_header, shareable_url
from vigie.storage.repository import Repository

AddSource = Callable[..., str]


def protocol(**values: object) -> ProtocolConfig:
    return ProtocolConfig.model_validate({"id": "strict", "name": "Strict", **values})


def test_protocol_lifecycle(engine: VigieEngine, add_source: AddSource) -> None:
    registry = engine.registry
    strict = protocol(extends="complet", checks={"latency": {"warning_ms": 300}})
    registry.save_protocol(strict, create=True)
    with pytest.raises(ConflictError, match="existe déjà"):
        registry.save_protocol(strict, create=True)
    add_source("/json/stable", protocol="strict")
    assert registry.get("source").effective.checks.latency.warning_ms == 300
    registry.save_protocol(
        protocol(extends="complet", checks={"latency": {"warning_ms": 100}}), create=False
    )
    assert registry.get("source").effective.checks.latency.warning_ms == 100
    stored = {item.config.id: item for item in registry.registered_protocols()}
    assert stored["strict"].used_by == ["source"] and not stored["strict"].builtin
    assert stored["complet"].extended_by == ["strict"] and stored["complet"].builtin
    assert stored["strict"].effective.checks.freshness.enabled
    with pytest.raises(ConflictError, match="utilisé par : source"):
        registry.remove_protocol("strict")
    registry.remove("source")
    registry.remove_protocol("strict")
    with pytest.raises(NotFoundError):
        registry.remove_protocol("strict")
    with pytest.raises(NotFoundError):
        registry.save_protocol(strict, create=False)


def test_predefined_and_extended_protocols_are_protected(engine: VigieEngine) -> None:
    registry = engine.registry
    with pytest.raises(ConflictError, match="prédéfini"):
        registry.save_protocol(protocol(id="complet"), create=False)
    with pytest.raises(ConflictError, match="prédéfini"):
        registry.remove_protocol("complet")
    registry.save_protocol(protocol(), create=True)
    registry.save_protocol(protocol(id="child", extends="strict"), create=True)
    with pytest.raises(ConflictError, match="étendu par : child"):
        registry.remove_protocol("strict")
    with pytest.raises(ConfigurationError):  # a cycle, refused and cancelled
        registry.save_protocol(protocol(extends="child"), create=False)
    assert registry.protocols()["strict"].extends is None


def test_an_incompatible_protocol_is_refused(engine: VigieEngine, add_source: AddSource) -> None:
    engine.registry.save_protocol(protocol(), create=True)
    add_source("/status/404", format="http", protocol="strict")
    change = protocol(checks={"freshness": {"enabled": True, "method": "field", "path": "$.d"}})
    with pytest.raises(ConfigurationError, match="incompatible"):
        engine.registry.save_protocol(change, create=False)


def test_replacing_a_source_removes_its_options(engine: VigieEngine, add_source: AddSource) -> None:
    add_source("/json/stable", headers={"X-Team": "data"}, description="Avant")
    config = engine.registry.get("source").config.explicit()
    config.pop("headers")
    updated = engine.registry.replace(SourceConfig.model_validate(config))
    assert updated.config.headers == {} and updated.config.description == "Avant"
    with pytest.raises(NotFoundError):
        engine.registry.replace(SourceConfig.model_validate({**config, "id": "other"}))


def test_export_is_portable_and_contains_no_secret(
    engine: VigieEngine, add_source: AddSource
) -> None:
    engine.registry.save_protocol(protocol(), create=True)
    add_source(
        "https://api.example.org/v1?api_key=${KEY}&page=1",
        protocol="strict",
        headers={"Authorization": "Bearer ${TOKEN}", "X-Api-Key": "prefix-${KEY}"},
    )
    exported = engine.registry.export_config()
    text = dump_config(exported)
    assert "database" not in exported["settings"] and "prefix-" not in text
    assert "demo_server_port" not in exported["settings"]
    again = parse_config(text)
    assert again.sources[0].headers["Authorization"] == "Bearer ${TOKEN}"
    assert again.sources[0].url == "https://api.example.org/v1?api_key=${KEY}&page=1"
    assert [item.id for item in again.protocols] == ["strict"]


def test_shareable_values() -> None:
    assert shareable_header("Authorization", "Bearer abc${X}def") == "***${X}***"
    assert shareable_header("Accept", "text/csv") == "text/csv"
    assert (
        shareable_url("https://a.fr/x?token=${T}s&b=é") == "https://a.fr/x?token=${T}***&b=%C3%A9"
    )
    assert shareable_url("https://a.fr/x?b=%20") == "https://a.fr/x?b=%20"


def test_simulated_import_changes_nothing(engine: VigieEngine, add_source: AddSource) -> None:
    add_source("https://example.org/a")
    config = parse_config(
        """
version: 1
protocols: [{id: strict, name: Strict}]
sources:
  - {id: source, name: Renommée, url: "https://example.org/a", format: json}
  - {name: Nouvelle, url: "https://example.org/b", format: csv, protocol: strict}
"""
    )
    report = engine.registry.import_config(config, dry_run=True)
    assert (report.added, report.updated, report.protocols) == (
        ["nouvelle"],
        ["source"],
        ["strict"],
    )
    assert [item.config.name for item in engine.registry.all()] == ["source"]
    assert "strict" not in engine.registry.protocols()
    assert engine.registry.import_config(config) == report


async def test_probe_records_nothing(engine: VigieEngine, server: DemoServer) -> None:
    def source(path: str, **values: object) -> SourceConfig:
        url = path if path.startswith("http") else server.url(path)
        return SourceConfig.model_validate(
            {"name": "Essai", "url": url, "format": "json", **values}
        )

    found = await engine.probe(source("/json/stable", parsing={"total_path": "$.total"}))
    assert (found.outcome, found.record_count, found.announced_total) == (
        Outcome.AVAILABLE,
        20,
        480,
    )
    assert "$.products[].price" in {field.path for field in found.fields}
    invalid = await engine.probe(source("/json/invalid"))
    assert (invalid.outcome, invalid.error) == (Outcome.AVAILABLE_INVALID, ErrorKind.UNREADABLE)
    down = await engine.probe(source("/status/404"))
    assert (down.outcome, down.http_status) == (Outcome.UNAVAILABLE, 404)
    blocked = await engine.probe(source("http://127.0.0.1:1/"))
    assert blocked.error is ErrorKind.BLOCKED_DESTINATION
    assert engine.registry.all() == []
    with engine.database.read() as session:
        assert Repository(session).runs() == []
