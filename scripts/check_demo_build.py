"""Check the two distributions of the interface before they are published.

    python scripts/check_demo_build.py

The public demonstration must only contain its own files, under its own address, with the recorded
data that was checked. The Python package must never contain that demonstration.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "frontend" / "dist-demo"
DATA = ROOT / "frontend" / "demo-data" / "site"
PACKAGE = ROOT / "src" / "vigie_server" / "static"
BASE = "/Vigie/"

KINDS = {".css", ".html", ".ico", ".js", ".json", ".svg", ".txt", ".webp", ".woff2"}
REQUIRED = (
    "index.html",
    "brand/favicon.svg",
    "licences/bibliotheques.txt",
    "licences/cinzel-OFL.txt",
    "licences/ibm-plex-mono-OFL.txt",
    "licences/source-sans-3-OFL.txt",
)
# What only exists in one of the two distributions, as found in its compiled scripts.
ONLY_LOCAL = ("EventSource", "/session/", "/api/demo/")
ONLY_DEMO = ("manifest.json", "local_only")
MACHINE = re.compile(r"[A-Za-z]:[\\/]+Users[\\/]|/home/|/Users/")


def files(folder: Path) -> dict[str, Path]:
    return {
        path.relative_to(folder).as_posix(): path for path in folder.rglob("*") if path.is_file()
    }


def scripts(found: dict[str, Path]) -> str:
    return "\n".join(
        path.read_text(encoding="utf-8") for name, path in found.items() if name.endswith(".js")
    )


def demo_problems(demo: Path, data: Path) -> list[str]:
    found = files(demo)
    problems = [f"fichier absent : {name}" for name in REQUIRED if name not in found]
    problems += [
        f"type de fichier inattendu : {name}"
        for name in found
        if Path(name).suffix.lower() not in KINDS
    ]
    recorded = {f"demo/{name}": path.read_bytes() for name, path in files(data).items()}
    served = {name: path.read_bytes() for name, path in found.items() if name.startswith("demo/")}
    if not recorded or served != recorded:
        problems.append("les données publiées ne sont pas celles qui ont été contrôlées")
    if "index.html" in found:
        page = found["index.html"].read_text(encoding="utf-8")
        if "Content-Security-Policy" not in page:
            problems.append("politique de contenu absente de la page")
        for address in re.findall(r'(?:src|href)="([^"]+)"', page):
            if not address.startswith(BASE):
                problems.append(f"adresse hors de {BASE} : {address}")
            elif address.removeprefix(BASE) not in found:
                problems.append(f"fichier référencé absent : {address}")
    code = scripts(found)
    problems += [f"code de l'application locale : {text}" for text in ONLY_LOCAL if text in code]
    problems += [
        f"chemin de la machine de développement : {name}"
        for name, path in found.items()
        if path.suffix in {".html", ".js", ".json", ".css"}
        and MACHINE.search(path.read_text(encoding="utf-8"))
    ]
    return problems


def package_problems(package: Path) -> list[str]:
    found = files(package)
    problems = [f"donnée de démonstration : {name}" for name in found if name.startswith("demo/")]
    code = scripts(found)
    return problems + [
        f"code de la démonstration publique : {text}" for text in ONLY_DEMO if text in code
    ]


def main() -> None:
    reports = {
        "Démonstration publique": demo_problems(DEMO, DATA),
        "Interface du paquet": package_problems(PACKAGE),
    }
    for name, problems in reports.items():
        print(f"{name} : {'refusée' if problems else 'conforme'}")
        for problem in problems:
            print(f"  {problem}")
    if any(reports.values()):
        sys.exit(1)


if __name__ == "__main__":
    main()
