"""Records of the public demonstration: what is published, and what must be refused."""

from __future__ import annotations

import asyncio
import json
import shutil
import socket
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from scripts import generate_demo_data as generator


@pytest.fixture(scope="module")
def generated(tmp_path_factory: pytest.TempPathFactory) -> Path:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    target = tmp_path_factory.mktemp("records")
    asyncio.run(generator.generate(target, port))
    return target


def read(target: Path, name: str) -> Any:
    return json.loads((target / "site" / name).read_text(encoding="utf-8"))


def test_the_records_pass_every_check(generated: Path) -> None:
    manifest = generator.check_files(generated)
    assert [item["number"] for item in manifest["scenarios"]] == list(range(1, 8))
    assert set(manifest["states"]) == set(generator.EXPECTED)
    assert len(manifest["sources"]) == 6
    assert "Aucune API publique" in manifest["provenance"]["statement"]


def test_each_situation_continues_the_same_history(generated: Path) -> None:
    states = read(generated, "manifest.json")["states"]
    common = states["stable"]["checks"]
    assert len(common) == 1
    for state in states.values():
        assert state["checks"][-1:] == common
    # Two events never share anything else.
    assert not set(states["volume"]["checks"][:-1]) & set(states["lenteur"]["checks"][:-1])


def test_the_dates_are_those_of_the_scenario(generated: Path) -> None:
    states = read(generated, "manifest.json")["states"]
    checks = [item["check"] for item in read(generated, states["stable"]["checks"][0])]
    assert len(checks) == 24 * 6
    assert min(item["started_at"] for item in checks).startswith("2026-12-15T12:02:30")
    assert states["stable"]["now"] == "2026-12-15T13:58:30+00:00"


def test_a_missing_observation_is_not_a_failure(generated: Path) -> None:
    core = read(generated, read(generated, "manifest.json")["states"]["non-observee"]["core"])
    timeline = core["sources"]["items"][0]["timeline"]
    assert timeline["availability"] is not None
    for source in core["overview"]["2h"]["sources"]:
        assert source["timeline"]["states"].count("unobserved") == 5
        assert sum(source["timeline"]["failures"]) == 0


def _edit(folder: Path, name: str, change: Callable[[str], str]) -> None:
    path = folder / name
    path.write_text(change(path.read_text(encoding="utf-8")), encoding="utf-8", newline="\n")


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (lambda site: (site / "perso.json").write_text("{}"), "fichiers absents ou en trop"),
        (lambda site: next(site.glob("etat-*")).unlink(), "fichiers absents ou en trop"),
        (
            lambda site: _edit(site, "manifest.json", lambda text: text.replace("0.2.0", "9.9.9")),
            "données de Vigie 9.9.9",
        ),
        (
            lambda site: _edit(
                site, "manifest.json", lambda text: text.replace("Horizon stable", "/home/moi/x")
            ),
            "contenu interdit",
        ),
        (
            lambda site: _edit(
                site, next(site.glob("rapports-*")).name, lambda text: text.replace("Marées", "X")
            ),
            "empreinte différente",
        ),
    ],
)
def test_altered_records_are_refused(
    generated: Path, tmp_path: Path, change: Callable[[Path], object], reason: str
) -> None:
    target = tmp_path / "records"
    shutil.copytree(generated, target)
    change(target / "site")
    with pytest.raises(SystemExit, match=reason):
        generator.check_files(target)


def test_an_unexpected_conclusion_stops_the_generation(generated: Path) -> None:
    core = read(generated, read(generated, "manifest.json")["states"]["interruption"]["core"])
    stable = generator.STATES[0]
    with pytest.raises(SystemExit, match="Scénario stable incohérent"):
        generator.audit(stable, core, {})
