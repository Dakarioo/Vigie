"""CSV decoding, dialect detection and type inference. Every row is examined."""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from itertools import islice

from vigie.collectors.json_parser import looks_like_html
from vigie.collectors.observation import ContentError
from vigie.errors import StructureLimitError
from vigie.models.config import ParsingConfig
from vigie.models.enums import DataFormat, ErrorKind
from vigie.models.results import FieldProfile, SchemaSnapshot
from vigie.mutations.fingerprints import schema_fingerprint

_DELIMITERS = (",", ";", "\t", "|")
_SNIFF_ROWS = 50
_MAX_CELL = 1_000_000

_BOOLEAN = re.compile(r"true|false", re.IGNORECASE)
# A leading zero denotes a code (postal code, identifier), not a quantity.
_INTEGER = re.compile(r"[+-]?(?:0|[1-9]\d{0,17})")
_NUMBER = {
    ".": re.compile(r"[+-]?(?:0|[1-9]\d*)?(?:\.\d+)?(?:[eE][+-]?\d+)?(?<=\d)"),
    ",": re.compile(r"[+-]?(?:0|[1-9]\d*)?(?:,\d+)?(?:[eE][+-]?\d+)?(?<=\d)"),
}
_DATE = re.compile(r"\d{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])")
_DATETIME = re.compile(
    r"\d{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])[T ]\d{2}:\d{2}(?::\d{2}(?:[.,]\d+)?)?"
    r"(?:Z|[+-]\d{2}:?\d{2})?"
)


@dataclass(slots=True)
class CsvTable:
    header: list[str]
    rows: list[list[str]]
    delimiter: str
    encoding: str
    malformed_rows: int = 0
    notes: list[str] = field(default_factory=list)


def decode_text(body: bytes, configured: str | None, charset: str | None) -> tuple[str, str]:
    """Decode with the configured encoding, or with the first one that fits."""
    if configured:
        candidates = [configured]
    elif body.startswith(b"\xef\xbb\xbf"):
        candidates = ["utf-8-sig"]
    elif body.startswith((b"\xff\xfe", b"\xfe\xff")):
        candidates = ["utf-16"]
    else:
        candidates = [name for name in ("utf-8", charset, "cp1252", "latin-1") if name]
    for name in candidates:
        try:
            text = body.decode(name).removeprefix("\ufeff")
            # Without accents, the encoding cannot be told apart from UTF-8.
            return text, "ascii" if text.isascii() else name.lower()
        except (UnicodeDecodeError, LookupError):
            continue
    raise ContentError(ErrorKind.UNREADABLE, "L'encodage du fichier CSV n'a pas pu être lu.")


def detect_delimiter(text: str) -> str:
    """Delimiter giving the most regular table over the first rows."""
    best, best_score = ",", (0.0, 0)
    sample = text[:200_000]
    for delimiter in _DELIMITERS:
        try:
            reader = csv.reader(io.StringIO(sample, newline=""), delimiter=delimiter)
            widths = [len(row) for row in islice(reader, _SNIFF_ROWS) if row]
        except csv.Error:
            continue
        if not widths or widths[0] < 2:
            continue
        score = (widths.count(widths[0]) / len(widths), widths[0])
        if score > best_score:
            best, best_score = delimiter, score
    return best


def _read_rows(text: str, delimiter: str) -> tuple[list[list[str]], bool]:
    """Return the non-empty rows, and whether the quoting was correct."""
    csv.field_size_limit(_MAX_CELL)

    def read(strict: bool) -> list[list[str]]:
        # StringIO only splits on real line endings, unlike str.splitlines.
        stream = io.StringIO(text, newline="")
        return [row for row in csv.reader(stream, delimiter=delimiter, strict=strict) if row]

    try:
        return read(strict=True), True
    except csv.Error:
        pass
    try:
        return read(strict=False), False
    except csv.Error:
        raise ContentError(ErrorKind.UNREADABLE, "Le fichier CSV est illisible.") from None


def parse_csv(body: bytes, config: ParsingConfig, charset: str | None = None) -> CsvTable:
    if not body.strip():
        raise ContentError(ErrorKind.UNREADABLE, "La réponse est vide.")
    if looks_like_html(body):
        raise ContentError(
            ErrorKind.UNEXPECTED_FORMAT, "Du CSV était attendu, une page HTML a été reçue."
        )
    text, encoding = decode_text(body, config.csv.encoding, charset)
    if "\x00" in text:
        raise ContentError(ErrorKind.UNEXPECTED_FORMAT, "Le contenu reçu est binaire.")
    if text.lstrip()[:1] in ("{", "[") and text.rstrip()[-1:] in ("}", "]"):
        raise ContentError(
            ErrorKind.UNEXPECTED_FORMAT, "Du CSV était attendu, du JSON semble avoir été reçu."
        )
    delimiter = config.csv.delimiter or detect_delimiter(text)
    rows, well_quoted = _read_rows(text, delimiter)
    notes = [] if well_quoted else ["Des guillemets mal formés ont été rencontrés."]
    if not rows:
        raise ContentError(ErrorKind.UNREADABLE, "Le fichier CSV ne contient aucune ligne.")
    if config.csv.has_header:
        header, data = _unique_names(rows[0], notes), rows[1:]
    else:
        header, data = [f"colonne_{index + 1}" for index in range(len(rows[0]))], rows
    if len(header) > config.max_fields:
        raise StructureLimitError(f"Plus de {config.max_fields} colonnes.")
    regular = [row for row in data if len(row) == len(header)]
    malformed = len(data) - len(regular) + (0 if well_quoted else 1)
    return CsvTable(header, regular, delimiter, encoding, malformed, notes)


def _unique_names(raw: list[str], notes: list[str]) -> list[str]:
    names: list[str] = []
    counts: dict[str, int] = {}
    for index, cell in enumerate(raw):
        name = cell.strip() or f"colonne_{index + 1}"
        counts[name] = counts.get(name, 0) + 1
        if counts[name] > 1:
            notes.append("Plusieurs colonnes portent le même nom.")
            name = f"{name}#{counts[name]}"
        names.append(name)
    return names


def infer_type(current: str | None, value: str, number: re.Pattern[str]) -> str:
    """Widen the type of a column so that it accepts one more value."""
    if current in (None, "boolean") and _BOOLEAN.fullmatch(value):
        return "boolean"
    if current in (None, "integer") and _INTEGER.fullmatch(value):
        return "integer"
    if current in (None, "integer", "number") and value and number.fullmatch(value):
        return "number"
    if current in (None, "date") and _DATE.fullmatch(value):
        return "date"
    if current in (None, "date", "datetime") and (
        _DATETIME.fullmatch(value) or (current == "datetime" and _DATE.fullmatch(value))
    ):
        return "datetime"
    return "string"


def analyze_csv(table: CsvTable, config: ParsingConfig) -> SchemaSnapshot:
    number = _NUMBER[config.csv.decimal]
    missing = frozenset(config.csv.null_values)
    ignored = {path.removeprefix("$.") for path in config.ignored_paths}
    total = len(table.rows)
    fields: list[FieldProfile] = []
    for index, name in enumerate(table.header):
        if name in ignored:
            continue
        kind: str | None = None
        nulls = 0
        for row in table.rows:
            value = row[index].strip()
            if value in missing:
                nulls += 1
            elif kind != "string":
                kind = infer_type(kind, value, number)
        fields.append(
            FieldProfile(
                path=name,
                types=[kind] if kind else [],
                inferred=True,
                observations=total,
                present=total,
                nulls=nulls,
            )
        )
    return SchemaSnapshot(
        format=DataFormat.CSV,
        fingerprint=schema_fingerprint(DataFormat.CSV, fields),
        fields=fields,
        attributes={"delimiter": table.delimiter, "encoding": table.encoding},
        column_order=[profile.path for profile in fields],
        record_count=total,
    )
