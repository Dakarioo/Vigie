from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from vigie.config.loader import load_config, load_settings, parse_config
from vigie.errors import ConfigurationError
from vigie.models.config import Settings, SourceConfig
from vigie.models.enums import DataFormat, FreshnessMethod, SourceType
from vigie.protocols.presets import BUILTIN_PROTOCOLS, deep_merge, resolve_source

URL = "https://example.com/data"


def source_yaml(body: str) -> str:
    return f"version: 1\nsources:\n  - name: Démo\n    url: {URL}\n    format: json\n{body}"


def problems(text: str) -> str:
    with pytest.raises(ConfigurationError) as caught:
        parse_config(text)
    return " / ".join([caught.value.message, *caught.value.details])


def test_documented_example_is_valid() -> None:
    config = parse_config(
        source_yaml(
            """\
    interval_seconds: 5m
    checks:
      availability: {enabled: true, consecutive_failures: 2}
      latency: {warning_ms: 1000, critical_ms: 3000}
      schema: {enabled: true}
      volume: {max_decrease_percent: 30, min_records: 1}
      freshness: {enabled: false}
"""
        )
    )
    source = config.sources[0]
    assert source.id == "demo"
    assert source.type is SourceType.REST_API
    assert source.interval_seconds == 300
    assert source.checks.structure.enabled


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ("    interval_seconds: 2\n", "interval_seconds : valeur supérieure ou égale à 10"),
        ("    surprise: 1\n", "surprise : champ inconnu"),
        ("    protocol: absent\n", "Le protocole « absent » n'existe pas."),
        ("    method: HEAD\n", "HEAD ne renvoie pas de données"),
        ("    type: csv_file\n", "incompatible avec le format json"),
        ("    checks: {latency: {warning_ms: 9, critical_ms: 3}}\n", "warning_ms"),
        ("    checks: {volume: {min_records: 9, max_records: 3}}\n", "min_records"),
        ("    checks: {freshness: {enabled: true, method: field}}\n", "path est obligatoire"),
        ("    checks: {freshness: {timezone: Mars/Olympus}}\n", "fuseau horaire inconnu"),
        ("    checks: {freshness: {date_format: hier}}\n", "strptime|iso8601"),
        ("    parsing: {records_path: 'a b['}\n", "chemin illisible"),
        ("    parsing: {csv: {encoding: klingon}}\n", "encodage inconnu"),
    ],
)
def test_invalid_source_is_explained_in_french(body: str, expected: str) -> None:
    message = problems(source_yaml(body))
    assert any(part in message for part in expected.split("|"))


def test_yaml_errors_are_located() -> None:
    assert "clé en double" in problems("version: 1\nversion: 1")
    assert "alias" in problems("version: 1\nsettings: &a {}\nprotocols: *a")
    assert "ligne" in problems("version: [1")
    assert "sections" in problems("- 1")


def test_unsupported_version_and_duplicates() -> None:
    assert "version" in problems("version: 2")
    duplicated = source_yaml("") + f"  - {{name: Démo, url: '{URL}', format: json}}\n"
    assert "identifiant de source en double : demo" in problems(duplicated)


def test_rejected_secret_is_never_repeated() -> None:
    message = problems(source_yaml("    headers: {Authorization: Bearer hunter2-secret}\n"))
    assert "variable d'environnement" in message
    assert "hunter2" not in message


def test_load_config_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ConfigurationError, match="introuvable"):
        load_config(tmp_path / "absent.yaml")
    file = tmp_path / "vigie.yaml"
    file.write_bytes(b"\xff\xfe\x00")
    with pytest.raises(ConfigurationError, match="illisible"):
        load_config(file)
    file.write_text("version: 1\nsettings: {retention_days: 7}", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert load_settings().retention_days == 7
    monkeypatch.setenv("VIGIE_DATABASE", "other.db")
    assert load_settings().database == "other.db"


def test_protocol_values_are_inherited_and_overridden() -> None:
    source = SourceConfig.model_validate(
        {
            "name": "a",
            "url": URL,
            "format": "json",
            "protocol": "structure",
            "checks": {"volume": {"enabled": True, "min_records": 3}},
        }
    )
    effective = resolve_source(source, BUILTIN_PROTOCOLS, Settings(default_timeout_seconds=7))
    assert effective.checks.structure.enabled
    assert not effective.checks.latency.enabled
    assert effective.checks.volume.enabled
    assert effective.checks.volume.min_records == 3
    assert effective.timeout_seconds == 7
    assert effective.interval_seconds == 300


def test_protocol_extension_and_cycle() -> None:
    config = parse_config(
        f"""
version: 1
protocols:
  - {{id: strict, name: Strict, extends: complet, interval_seconds: 1h,
      retry: {{max_attempts: 1}}, checks: {{latency: {{warning_ms: 100}}}}}}
sources:
  - {{name: a, url: "{URL}", format: json, protocol: strict}}
"""
    )
    protocols = BUILTIN_PROTOCOLS | {"strict": config.protocols[0]}
    effective = resolve_source(config.sources[0], protocols, config.settings)
    assert effective.checks.latency.warning_ms == 100
    assert effective.checks.freshness.enabled
    assert effective.retry.max_attempts == 1
    assert effective.interval_seconds == 3600
    assert "s'étend lui-même" in problems(
        f"""
version: 1
protocols: [{{id: a, name: a, extends: b}}, {{id: b, name: b, extends: a}}]
sources: [{{name: a, url: "{URL}", format: json, protocol: a}}]
"""
    )


def test_http_format_refuses_content_dates() -> None:
    with pytest.raises(ValidationError, match="http_header"):
        SourceConfig.model_validate(
            {
                "name": "a",
                "url": URL,
                "format": "http",
                "checks": {
                    "freshness": {"enabled": True, "method": FreshnessMethod.FIELD, "path": "x"}
                },
            }
        )


def test_only_explicit_values_are_kept() -> None:
    source = SourceConfig(name="a", url=URL, format=DataFormat.CSV)
    assert set(source.explicit()) == {"id", "name", "url", "format", "type"}


def test_deep_merge_does_not_modify_its_arguments() -> None:
    base = {"a": {"b": 1, "c": 2}}
    assert deep_merge(base, {"a": {"b": 3}}) == {"a": {"b": 3, "c": 2}}
    assert base == {"a": {"b": 1, "c": 2}}


def test_tab_delimiter_survives_validation() -> None:
    source = SourceConfig.model_validate(
        {"name": "a", "url": URL, "format": "csv", "parsing": {"csv": {"delimiter": "tab"}}}
    )
    assert source.parsing.csv.delimiter == "\t"
