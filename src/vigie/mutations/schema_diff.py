"""Comparison of two schema snapshots.

Rules that avoid false alarms:

* a field is only reported as removed when its parent was actually observed, so an empty
  array or a null object never looks like a deletion;
* children of an added, removed or restructured field are covered by that single mutation;
* renames are hypotheses that come in addition to the removal and the addition.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from difflib import SequenceMatcher
from typing import Any

from vigie.models.enums import DataFormat, MutationKind, Severity
from vigie.models.results import FieldProfile, SchemaMutation, SchemaSnapshot
from vigie.utils.paths import ELEMENTS, VALUES, parse_path, render_path

_STRUCTURED = frozenset({"object", "array"})
_RENAME_SIMILARITY = 0.6

DEFAULT_SEVERITIES: dict[MutationKind, Severity] = {
    MutationKind.FIELD_ADDED: Severity.LOW,
    MutationKind.FIELD_REMOVED: Severity.HIGH,
    MutationKind.FIELD_DISCOVERED: Severity.INFO,
    MutationKind.TYPE_ADDED: Severity.MEDIUM,
    MutationKind.TYPE_REMOVED: Severity.INFO,
    MutationKind.TYPE_CHANGED: Severity.HIGH,
    MutationKind.STRUCTURE_CHANGED: Severity.CRITICAL,
    MutationKind.NULLABILITY_CHANGED: Severity.LOW,
    MutationKind.PRESENCE_CHANGED: Severity.LOW,
    MutationKind.COLUMN_ORDER_CHANGED: Severity.LOW,
    MutationKind.RENAME_SUSPECTED: Severity.INFO,
    MutationKind.FORMAT_CHANGED: Severity.MEDIUM,
}

# (potential impact, recommendation). Nothing here claims a certain business impact.
_GUIDANCE: dict[MutationKind, tuple[str, str]] = {
    MutationKind.FIELD_ADDED: (
        "Impact généralement limité, sauf si un traitement impose une liste fermée de champs.",
        "Vérifier si ce champ doit être intégré, puis approuver le nouveau schéma.",
    ),
    MutationKind.FIELD_REMOVED: (
        "Les traitements qui lisent ce champ pourraient échouer ou produire des valeurs vides.",
        "Rechercher les usages de ce champ dans les pipelines dépendants.",
    ),
    MutationKind.FIELD_DISCOVERED: (
        "Aucun impact attendu : la référence ne contenait aucune observation à cet endroit.",
        "Approuver le schéma pour compléter la référence.",
    ),
    MutationKind.TYPE_ADDED: (
        "Les conversions prévues pour les types habituels pourraient échouer sur certaines lignes.",
        "Vérifier la gestion des types multiples dans les pipelines dépendants.",
    ),
    MutationKind.TYPE_REMOVED: (
        "Aucun impact attendu : les types restants étaient déjà connus.",
        "Aucune action immédiate. Approuver le schéma si la situation est durable.",
    ),
    MutationKind.TYPE_CHANGED: (
        "Les conversions, les calculs et les jointures sur ce champ pourraient échouer.",
        "Vérifier les conversions de type dans les pipelines dépendants.",
    ),
    MutationKind.STRUCTURE_CHANGED: (
        "Les chemins d'accès situés sous ce champ pourraient ne plus exister.",
        "Revoir l'extraction de cette partie du document avant toute nouvelle ingestion.",
    ),
    MutationKind.NULLABILITY_CHANGED: (
        "Une contrainte NOT NULL ou un calcul sur ce champ pourrait échouer.",
        "Vérifier le traitement des valeurs nulles.",
    ),
    MutationKind.PRESENCE_CHANGED: (
        "Un traitement qui suppose ce champ toujours présent pourrait échouer.",
        "Vérifier le traitement des champs absents.",
    ),
    MutationKind.COLUMN_ORDER_CHANGED: (
        "Seuls les traitements qui lisent les colonnes par position pourraient être affectés.",
        "Lire les colonnes par leur nom plutôt que par leur position.",
    ),
    MutationKind.RENAME_SUSPECTED: (
        "S'il s'agit d'un renommage, les traitements utilisant l'ancien nom seraient affectés.",
        "Confirmer l'hypothèse auprès de la documentation de la source.",
    ),
    MutationKind.FORMAT_CHANGED: (
        "La lecture du fichier avec les anciens paramètres pourrait produire des données erronées.",
        "Vérifier le séparateur et l'encodage utilisés par les pipelines dépendants.",
    ),
}

TYPE_LABELS = {
    "array": "tableau",
    "boolean": "booléen",
    "date": "date",
    "datetime": "date et heure",
    "integer": "entier",
    "number": "nombre",
    "object": "objet",
    "string": "texte",
}


def type_label(types: list[str]) -> str:
    return " ou ".join(TYPE_LABELS.get(name, name) for name in types) or "inconnu"


def _parent(path: str, data_format: DataFormat) -> str | None:
    if data_format is DataFormat.CSV:
        return None
    tokens = parse_path(path)
    return render_path(tokens[:-1]) if tokens else None


def _observable(path: str, snapshot: SchemaSnapshot) -> bool:
    """Whether the snapshot contains enough data to conclude that ``path`` is absent."""
    if snapshot.format is DataFormat.CSV:
        return True
    if path.endswith((ELEMENTS, VALUES)):
        return False  # an empty array or dictionary says nothing about its elements
    parent = _parent(path, snapshot.format)
    return parent is not None and snapshot.containers.get(parent, 0) > 0


def is_conclusive(path: str, snapshot: SchemaSnapshot) -> bool:
    """Whether the snapshot says something about a path reported by an earlier mutation.

    Otherwise the earlier mutation must be kept: an empty response does not fix anything.
    """
    if snapshot.format is DataFormat.CSV:
        return bool(snapshot.record_count)
    if any(field.path == path and field.present for field in snapshot.fields):
        return True
    return _observable(path, snapshot)


class _Builder:
    def __init__(
        self,
        source_id: str,
        reference: str,
        detected_at: datetime,
        severities: Mapping[MutationKind, Severity],
    ) -> None:
        self._source_id = source_id
        self._reference = reference
        self._detected_at = detected_at
        self._severities = severities
        self.mutations: list[SchemaMutation] = []

    def add(
        self,
        kind: MutationKind,
        path: str,
        description: str,
        previous: dict[str, Any] | None = None,
        current: dict[str, Any] | None = None,
        severity: Severity | None = None,
    ) -> None:
        impact, recommendation = _GUIDANCE[kind]
        self.mutations.append(
            SchemaMutation(
                source_id=self._source_id,
                detected_at=self._detected_at,
                reference=self._reference,
                kind=kind,
                field=path,
                previous=previous or {},
                current=current or {},
                severity=self._severities.get(kind) or severity or DEFAULT_SEVERITIES[kind],
                hypothesis=kind is MutationKind.RENAME_SUSPECTED,
                description=description,
                potential_impact=impact,
                recommendation=recommendation,
            )
        )


def compare_schemas(
    previous: SchemaSnapshot,
    current: SchemaSnapshot,
    *,
    source_id: str,
    reference: str,
    detected_at: datetime,
    presence_tolerance: float = 0.2,
    severities: Mapping[MutationKind, Severity] | None = None,
) -> list[SchemaMutation]:
    builder = _Builder(source_id, reference, detected_at, severities or {})
    if previous.format is not current.format:
        builder.add(
            MutationKind.FORMAT_CHANGED,
            "$",
            f"Le format passe de {previous.format} à {current.format}.",
            {"format": previous.format.value},
            {"format": current.format.value},
            Severity.CRITICAL,
        )
        return builder.mutations

    before, after = previous.field_map(), current.field_map()
    covered: set[str] = set()  # paths whose children are explained by a mutation
    removed: list[FieldProfile] = []
    added: list[FieldProfile] = []

    def is_covered(path: str) -> bool:
        parent = _parent(path, previous.format)
        while parent is not None:
            if parent in covered:
                return True
            parent = _parent(parent, previous.format)
        return False

    # A path always sorts after its ancestors once ordered by depth.
    def by_depth(path: str) -> tuple[int, str]:
        return (0 if previous.format is DataFormat.CSV else len(parse_path(path)), path)

    for path in sorted(before.keys() | after.keys(), key=by_depth):
        if is_covered(path):
            continue
        old, new = before.get(path), after.get(path)
        if old is not None and new is not None:
            if _compare_field(builder, old, new, presence_tolerance):
                covered.add(path)
        elif old is not None:
            if _observable(path, current):
                covered.add(path)
                removed.append(old)
        elif new is not None:
            covered.add(path)
            if _observable(path, previous):
                added.append(new)
            else:
                builder.add(
                    MutationKind.FIELD_DISCOVERED,
                    path,
                    f"Première observation de {path}, absent des données de référence.",
                    {},
                    {"types": new.types},
                )

    _report_removed_and_added(builder, removed, added, previous, current)
    _compare_attributes(builder, previous, current)
    return builder.mutations


def _compare_field(
    builder: _Builder, old: FieldProfile, new: FieldProfile, tolerance: float
) -> bool:
    """Report the differences. Returns True when the children must not be compared."""
    path = old.path
    before, after = set(old.types), set(new.types)
    states = ({"types": old.types}, {"types": new.types})
    if before and after and before != after:
        change = f"de {type_label(old.types)} à {type_label(new.types)}"
        if (before & _STRUCTURED) != (after & _STRUCTURED):
            builder.add(
                MutationKind.STRUCTURE_CHANGED, path, f"La structure de {path} passe {change}.",
                *states,
            )  # fmt: skip
            return not (before & after & _STRUCTURED)
        if before == {"integer"} and after == {"number"}:
            builder.add(
                MutationKind.TYPE_CHANGED,
                path,
                f"Le champ {path}, jusqu'ici entier, contient désormais des décimales.",
                *states,
                severity=Severity.LOW,
            )
        elif before == {"number"} and after == {"integer"}:
            builder.add(
                MutationKind.TYPE_REMOVED,
                path,
                f"Seules des valeurs entières sont observées pour {path}.",
                *states,
            )
        elif before < after:
            builder.add(
                MutationKind.TYPE_ADDED,
                path,
                f"Le champ {path} accepte un type supplémentaire : passage {change}.",
                *states,
            )
        elif after < before:
            builder.add(
                MutationKind.TYPE_REMOVED,
                path,
                f"Le champ {path} présente moins de types : passage {change}.",
                *states,
            )
        else:
            builder.add(
                MutationKind.TYPE_CHANGED, path, f"Le type de {path} passe {change}.", *states
            )
    _compare_nulls(builder, old, new)
    _compare_presence(builder, old, new, tolerance)
    return False


def _compare_nulls(builder: _Builder, old: FieldProfile, new: FieldProfile) -> None:
    if not old.present or not new.present:
        return
    states = (
        {"null_ratio": round(old.null_ratio, 4), "observations": old.present},
        {"null_ratio": round(new.null_ratio, 4), "observations": new.present},
    )
    if new.null_ratio == 1 and old.null_ratio < 1:
        builder.add(
            MutationKind.NULLABILITY_CHANGED,
            old.path,
            f"Toutes les valeurs observées de {old.path} sont désormais nulles.",
            *states,
            severity=Severity.HIGH,
        )
    elif old.nulls == 0 and new.nulls:
        builder.add(
            MutationKind.NULLABILITY_CHANGED,
            old.path,
            f"Des valeurs nulles apparaissent dans {old.path} "
            f"({new.nulls} sur {new.present} observations).",
            *states,
        )


def _compare_presence(
    builder: _Builder, old: FieldProfile, new: FieldProfile, tolerance: float
) -> None:
    if not old.observations or not new.observations:
        return  # a CSV file without any row
    before, after = old.presence_ratio, new.presence_ratio
    became_optional = old.always_present and not new.always_present
    if not became_optional and abs(before - after) < max(tolerance, 1e-9):
        return
    builder.add(
        MutationKind.PRESENCE_CHANGED,
        old.path,
        f"La présence observée de {old.path} passe de {before:.0%} à {after:.0%}.",
        {"presence_ratio": round(before, 4), "observations": old.observations},
        {"presence_ratio": round(after, 4), "observations": new.observations},
        severity=Severity.LOW if became_optional else Severity.INFO,
    )


def _report_removed_and_added(
    builder: _Builder,
    removed: list[FieldProfile],
    added: list[FieldProfile],
    previous: SchemaSnapshot,
    current: SchemaSnapshot,
) -> None:
    noun = "Colonne" if previous.format is DataFormat.CSV else "Champ"
    for field in removed:
        if field.always_present:
            severity = Severity.HIGH
            detail = "était présent dans toutes les observations de la référence"
        else:
            severity = Severity.LOW
            detail = f"n'était présent que dans {field.presence_ratio:.0%} des observations"
        builder.add(
            MutationKind.FIELD_REMOVED,
            field.path,
            f"{noun} {field.path} : plus aucune observation. Ce champ {detail}.",
            {"types": field.types, "presence_ratio": round(field.presence_ratio, 4)},
            {},
            severity,
        )
    for field in added:
        builder.add(
            MutationKind.FIELD_ADDED,
            field.path,
            f"{noun} {field.path} : première apparition, de type {type_label(field.types)}.",
            {},
            {"types": field.types, "presence_ratio": round(field.presence_ratio, 4)},
        )
    for old, new, reason in _rename_candidates(removed, added, previous, current):
        builder.add(
            MutationKind.RENAME_SUSPECTED,
            old.path,
            f"Hypothèse : {old.path} pourrait avoir été renommé en {new.path} ({reason}).",
            {"path": old.path, "types": old.types},
            {"path": new.path, "types": new.types},
        )


def _rename_candidates(
    removed: list[FieldProfile],
    added: list[FieldProfile],
    previous: SchemaSnapshot,
    current: SchemaSnapshot,
) -> list[tuple[FieldProfile, FieldProfile, str]]:
    """One-to-one pairs with the same parent and types, and a similar name or position."""
    if len(removed) * len(added) > 10_000:
        return []
    old_order, new_order = previous.column_order or [], current.column_order or []
    pairs: list[tuple[float, FieldProfile, FieldProfile, str]] = []
    for old in removed:
        for new in added:
            if not old.types or old.types != new.types:
                continue
            if _parent(old.path, previous.format) != _parent(new.path, current.format):
                continue
            same_position = (
                old.path in old_order
                and new.path in new_order
                and old_order.index(old.path) == new_order.index(new.path)
                and len(old_order) == len(new_order)
            )
            names = [path.rsplit(".", 1)[-1].lower() for path in (old.path, new.path)]
            similarity = SequenceMatcher(None, *names).ratio()
            if same_position or similarity >= _RENAME_SIMILARITY:
                reason = (
                    "même type et même position" if same_position else "même type et nom proche"
                )
                pairs.append((similarity + same_position, old, new, reason))
    result = []
    used: set[str] = set()
    for _, old, new, reason in sorted(pairs, key=lambda pair: (-pair[0], pair[1].path)):
        if old.path not in used and new.path not in used:
            used.update((old.path, new.path))
            result.append((old, new, reason))
    return result


def _compare_attributes(
    builder: _Builder, previous: SchemaSnapshot, current: SchemaSnapshot
) -> None:
    for name, label in (("delimiter", "séparateur"), ("encoding", "encodage")):
        old, new = previous.attributes.get(name), current.attributes.get(name)
        if old == new or old is None or new is None:
            continue
        if name == "encoding" and "ascii" in (old, new):
            continue  # an ASCII file is compatible with every supported encoding
        builder.add(
            MutationKind.FORMAT_CHANGED,
            name,
            f"Le {label} du fichier passe de {old!r} à {new!r}."
            if name == "delimiter"
            else f"L'{label} du fichier passe de {old} à {new}.",
            {name: old},
            {name: new},
        )
    old_order, new_order = previous.column_order, current.column_order
    if old_order is None or new_order is None:
        return
    common = set(old_order) & set(new_order)
    old_common = [name for name in old_order if name in common]
    new_common = [name for name in new_order if name in common]
    if old_common != new_common:
        builder.add(
            MutationKind.COLUMN_ORDER_CHANGED,
            "columns",
            "L'ordre des colonnes a changé.",
            {"order": old_common},
            {"order": new_common},
        )
