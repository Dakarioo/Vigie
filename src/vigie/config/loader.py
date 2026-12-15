"""Loading and validation of YAML configuration files."""

from __future__ import annotations

import os
from collections.abc import Hashable
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from vigie.config.messages import describe_errors
from vigie.errors import ConfigurationError
from vigie.models.config import ConfigFile, Settings
from vigie.protocols.presets import BUILTIN_PROTOCOLS, resolve_source

DEFAULT_CONFIG_NAME = "vigie.yaml"
MAX_CONFIG_BYTES = 1_000_000


class _StrictLoader(yaml.SafeLoader):
    """Safe loader that refuses duplicate keys and aliases (memory amplification)."""

    def compose_node(self, parent: Any, index: Any) -> Any:
        if self.check_event(yaml.AliasEvent):
            event = self.peek_event()
            raise yaml.constructor.ConstructorError(
                None, None, "les alias YAML ne sont pas acceptés", event.start_mark
            )
        return super().compose_node(parent, index)

    def construct_mapping(self, node: Any, deep: bool = False) -> dict[Hashable, Any]:
        seen: set[Any] = set()
        for key_node, _ in node.value:
            key = self.construct_object(key_node, deep=True)
            if isinstance(key, Hashable) and key in seen:
                raise yaml.constructor.ConstructorError(
                    None, None, f"clé en double : {key}", key_node.start_mark
                )
            if isinstance(key, Hashable):
                seen.add(key)
        return super().construct_mapping(node, deep)


class _PlainDumper(yaml.SafeDumper):
    """The loader refuses aliases, hence repeated objects are written in full."""

    def ignore_aliases(self, data: Any) -> bool:
        return True


def parse_config(text: str) -> ConfigFile:
    try:
        content = yaml.load(text, Loader=_StrictLoader)  # noqa: S506 - subclass of SafeLoader
    except yaml.MarkedYAMLError as error:
        mark = error.problem_mark
        position = f" (ligne {mark.line + 1}, colonne {mark.column + 1})" if mark else ""
        raise ConfigurationError(f"YAML illisible{position}.", [str(error.problem)]) from None
    except (yaml.YAMLError, RecursionError):
        raise ConfigurationError("YAML illisible.") from None
    if not isinstance(content, dict):
        raise ConfigurationError("La configuration doit contenir des sections clé : valeur.")
    try:
        config = ConfigFile.model_validate(content)
    except ValidationError as error:
        raise ConfigurationError("Configuration invalide.", describe_errors(error)) from None
    _check_protocols(config)
    return config


def _check_protocols(config: ConfigFile) -> None:
    """Every protocol must exist and stay compatible with the sources that use it."""
    protocols = BUILTIN_PROTOCOLS | {protocol.id: protocol for protocol in config.protocols}
    problems: list[str] = []
    for source in config.sources:
        try:
            resolve_source(source, protocols, config.settings)
        except ConfigurationError as error:
            problems.append(f"sources.{source.id} : {error.message}")
            problems.extend(f"sources.{source.id}.{detail}" for detail in error.details)
    if problems:
        raise ConfigurationError("Configuration invalide.", problems)


def dump_config(content: dict[str, Any]) -> str:
    """Readable YAML, accepted as is by ``parse_config``."""
    return yaml.dump(
        content, Dumper=_PlainDumper, sort_keys=False, allow_unicode=True, default_flow_style=False
    )


def load_config(path: str | Path) -> ConfigFile:
    file = Path(path)
    try:
        if file.stat().st_size > MAX_CONFIG_BYTES:
            raise ConfigurationError(f"Le fichier {file} dépasse 1 Mo.")
        text = file.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        raise ConfigurationError(f"Le fichier {file} est introuvable.") from None
    except (OSError, UnicodeDecodeError):
        raise ConfigurationError(f"Le fichier {file} est illisible (UTF-8 attendu).") from None
    return parse_config(text)


def load_settings(path: str | Path | None = None) -> Settings:
    """Settings of the active configuration. ``VIGIE_DATABASE`` overrides the database path."""
    file = Path(path) if path else Path(DEFAULT_CONFIG_NAME)
    settings = load_config(file).settings if path or file.exists() else Settings()
    database = os.environ.get("VIGIE_DATABASE")
    return settings.model_copy(update={"database": database}) if database else settings
