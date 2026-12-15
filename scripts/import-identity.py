"""Import the resources of the visual identity used by the interface.

The identity folder is the source of truth and is never modified. This script only converts:
PNG images to WebP, TTF fonts to WOFF2 (every glyph is kept), SVG icons to their path. It is
run by hand when the identity changes; its results are committed with the project.

    uv run --with pillow --with fonttools --with brotli \
        python scripts/import-identity.py ../Identite_Vigie
"""

from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

from fontTools.ttLib import TTFont
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "frontend" / "src" / "assets"
PUBLIC = ROOT / "frontend" / "public" / "brand"

# Original path: (destination, width, WebP quality)
IMAGES = {
    "illustrations/principale/la-vigie.png": ("illustrations/la-vigie.webp", 1672, 84),
    "illustrations/etats/horizon-degage.png": ("illustrations/horizon-degage.webp", 480, 82),
    "illustrations/etats/journal-vierge.png": ("illustrations/journal-vierge.webp", 480, 82),
    "illustrations/etats/navigation-interrompue.png": (
        "illustrations/navigation-interrompue.webp",
        480,
        82,
    ),
    "illustrations/etats/nouvelle-expedition.png": (
        "illustrations/nouvelle-expedition.webp",
        480,
        82,
    ),
    "illustrations/etats/signal-repere.png": ("illustrations/signal-repere.webp", 480, 82),
    "illustrations/etats/veille-en-cours.png": ("illustrations/veille-en-cours.webp", 480, 82),
}
FONTS = {
    "cinzel": "cinzel",
    "sourcesans3": "source-sans-3",
    "ibmplexmono": "ibm-plex-mono",
}
COPIES = {
    "logos/proposition-principale/logo-primary.svg": ASSETS / "brand/logo-primary.svg",
    "logos/proposition-principale/logo-symbol.svg": ASSETS / "brand/logo-symbol.svg",
    "logos/proposition-principale/favicon.svg": PUBLIC / "favicon.svg",
    "logos/proposition-principale/favicon.ico": PUBLIC / "favicon.ico",
    "motifs/rose.svg": ASSETS / "motifs/rose.svg",
    "motifs/relevements.svg": ASSETS / "motifs/relevements.svg",
}
ICONS = (
    "observatoire",
    "sources",
    "signaux",
    "mutations",
    "incidents",
    "protocoles",
    "disponible",
    "alerte",
    "indisponible",
    "inconnu",
    "veille",
    "acquitte",
)


def main(identity: Path) -> None:
    for origin, (name, width, quality) in IMAGES.items():
        target = ASSETS / name
        target.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(identity / origin) as image:
            if image.width > width:
                height = round(image.height * width / image.width)
                image = image.resize((width, height), Image.Resampling.LANCZOS)
            image.save(target, "WEBP", quality=quality, method=6)
        print(f"{origin} -> {target.relative_to(ROOT)} ({target.stat().st_size // 1024} Ko)")

    folder = ASSETS / "fonts"
    folder.mkdir(parents=True, exist_ok=True)
    for origin, name in FONTS.items():
        target = folder / f"{name}.woff2"
        # Compression only: two of these names are reserved by the OFL for unmodified fonts.
        source = identity / "typographies/fonts" / f"{origin}.ttf"
        font = TTFont(source, recalcBBoxes=False, recalcTimestamp=False)
        font.flavor = "woff2"
        font.save(target)
        licence = (identity / "licenses" / f"{origin}.txt").read_text(encoding="utf-8")
        # Published with the interface: the licence of a font has to accompany it.
        (PUBLIC.parent / "licences" / f"{name}-OFL.txt").write_text(licence, "utf-8", newline="\n")
        print(f"{origin}.ttf -> {target.relative_to(ROOT)} ({target.stat().st_size // 1024} Ko)")

    for origin, target in COPIES.items():
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(identity / origin, target)

    icons = {}
    for name in ICONS:
        source = (identity / "iconographie" / f"{name}.svg").read_text(encoding="utf-8")
        match = re.search(r'<path [^>]*\bd="([^"]+)"', source)
        if match is None:
            raise SystemExit(f"Icône illisible : {name}.svg")
        icons[name] = match.group(1)
    (ASSETS / "brand/icons.json").write_text(
        json.dumps(icons, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )

    tokens = (identity / "design-system/tokens.css").read_text(encoding="utf-8")
    styles = ROOT / "frontend/src/styles"
    styles.mkdir(parents=True, exist_ok=True)
    (styles / "tokens.css").write_text(
        "/* Copie de Identite_Vigie/design-system/tokens.css par scripts/import-identity.py.\n"
        "   Ne pas modifier ici : les ajouts propres à l'application sont dans base.css. */\n"
        + tokens.rstrip()
        + "\n",
        encoding="utf-8",
        newline="\n",
    )


if __name__ == "__main__":
    if len(sys.argv) != 2 or not Path(sys.argv[1]).is_dir():
        raise SystemExit(__doc__)
    main(Path(sys.argv[1]).resolve())
