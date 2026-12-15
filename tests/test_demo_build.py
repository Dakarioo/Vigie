"""The last check before a publication refuses what must never be published."""

from __future__ import annotations

from pathlib import Path

import pytest
from scripts.check_demo_build import BASE, PACKAGE, REQUIRED, demo_problems, package_problems

PAGE = (
    '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'">'
    f'<link rel="icon" href="{BASE}brand/favicon.svg">'
    f'<script type="module" src="{BASE}assets/index.js"></script>'
)


def put(folder: Path, name: str, text: str) -> None:
    path = folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def site(tmp_path: Path) -> tuple[Path, Path]:
    demo, data = tmp_path / "site", tmp_path / "data"
    for name in REQUIRED:
        put(demo, name, "")
    put(demo, "index.html", PAGE)
    put(demo, "assets/index.js", "fetch('demo/manifest.json')")
    for folder, name in ((data, "manifest.json"), (demo, "demo/manifest.json")):
        put(folder, name, "{}")
    return demo, data


def test_a_complete_site_is_accepted(site: tuple[Path, Path]) -> None:
    assert demo_problems(*site) == []


@pytest.mark.parametrize(
    ("name", "text", "problem"),
    [
        ("assets/index.js.map", "{}", "type de fichier inattendu"),
        ("vigie.db", "", "type de fichier inattendu"),
        ("demo/personnel.json", "{}", "données publiées"),
        ("demo/manifest.json", '{"changed": true}', "données publiées"),
        ("index.html", PAGE.replace(BASE, "/"), "adresse hors de"),
        ("index.html", PAGE.replace("index.js", "missing.js"), "fichier référencé absent"),
        ("index.html", "<title>Vigie</title>", "politique de contenu absente"),
        ("assets/index.js", "new EventSource('x')", "application locale"),
        ("assets/index.js", r"'C:\\Users\\someone'", "machine de développement"),
    ],
)
def test_what_must_not_be_published_is_refused(
    site: tuple[Path, Path], name: str, text: str, problem: str
) -> None:
    put(site[0], name, text)
    assert any(problem in found for found in demo_problems(*site))


def test_a_site_without_its_data_is_refused(site: tuple[Path, Path], tmp_path: Path) -> None:
    assert demo_problems(site[0], tmp_path / "empty")


def test_the_package_never_contains_the_public_demonstration(tmp_path: Path) -> None:
    assert package_problems(PACKAGE) == []
    put(tmp_path, "demo/manifest.json", "{}")
    put(tmp_path, "assets/index.js", "load('manifest.json')")
    assert len(package_problems(tmp_path)) == 2
