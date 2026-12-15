"""French labels of the enumerations and metrics."""

from __future__ import annotations

from datetime import datetime

from vigie.models.enums import (
    BaselineOrigin,
    CheckStatus,
    ContentState,
    DataFormat,
    ErrorKind,
    FreshnessMethod,
    IncidentCategory,
    IncidentEventKind,
    IncidentState,
    MutationKind,
    Outcome,
    Severity,
    SourceType,
    Trigger,
)

OUTCOMES = {
    Outcome.AVAILABLE: "Disponible",
    Outcome.AVAILABLE_INVALID: "Contenu invalide",
    Outcome.UNAVAILABLE: "Indisponible",
    Outcome.NOT_PERFORMED: "Non vérifiée",
    Outcome.UNKNOWN: "Résultat inconnu",
}
STATUSES = {
    CheckStatus.OK: "Conforme",
    CheckStatus.WARNING: "Attention",
    CheckStatus.FAILED: "Anomalie",
    CheckStatus.NOT_EVALUABLE: "Non évaluable",
}
CATEGORIES = {
    IncidentCategory.AVAILABILITY: "Disponibilité",
    IncidentCategory.LATENCY: "Latence",
    IncidentCategory.SCHEMA: "Structure",
    IncidentCategory.VOLUME: "Volumétrie",
    IncidentCategory.FRESHNESS: "Fraîcheur",
    IncidentCategory.CONTENT: "Contenu",
}
SEVERITIES = {
    Severity.INFO: "Information",
    Severity.LOW: "Faible",
    Severity.MEDIUM: "Moyenne",
    Severity.HIGH: "Élevée",
    Severity.CRITICAL: "Critique",
}
INCIDENT_STATES = {
    IncidentState.OPEN: "Ouvert",
    IncidentState.ACKNOWLEDGED: "Acquitté",
    IncidentState.RESOLVED: "Résolu",
}
INCIDENT_EVENTS = {
    IncidentEventKind.OPENED: "Ouverture",
    IncidentEventKind.SEVERITY_CHANGED: "Changement de gravité",
    IncidentEventKind.ACKNOWLEDGED: "Acquittement",
    IncidentEventKind.REOPENED: "Réouverture",
    IncidentEventKind.RESOLVED: "Résolution",
}
ERRORS = {
    ErrorKind.CONNECTION: "Connexion impossible",
    ErrorKind.TIMEOUT: "Délai dépassé",
    ErrorKind.DNS: "Erreur DNS",
    ErrorKind.TLS: "Erreur TLS",
    ErrorKind.HTTP_STATUS: "Erreur HTTP",
    ErrorKind.PROTOCOL: "Réponse HTTP invalide",
    ErrorKind.TOO_LARGE: "Réponse trop volumineuse",
    ErrorKind.TOO_MANY_REDIRECTS: "Trop de redirections",
    ErrorKind.UNEXPECTED_FORMAT: "Format inattendu",
    ErrorKind.UNREADABLE: "Réponse illisible",
    ErrorKind.BLOCKED_DESTINATION: "Destination refusée",
    ErrorKind.BLOCKED_REDIRECT: "Redirection refusée",
    ErrorKind.CONFIGURATION: "Configuration incomplète",
    ErrorKind.OVERLAP: "Vérification déjà en cours",
    ErrorKind.DEFERRED: "Attente demandée par la source",
    ErrorKind.INTERRUPTED: "Vérification interrompue",
}
CONTENT_STATES = {
    ContentState.FIRST_OBSERVATION: "Première observation",
    ContentState.UNCHANGED: "Contenu identique",
    ContentState.DATA_CHANGED: "Données modifiées",
    ContentState.STRUCTURE_CHANGED: "Structure modifiée",
}
TRIGGERS = {Trigger.MANUAL: "Manuelle", Trigger.SCHEDULED: "Planifiée"}
ORIGINS = {BaselineOrigin.INITIAL: "Initiale", BaselineOrigin.APPROVED: "Approuvée"}

MUTATIONS = {
    MutationKind.FIELD_ADDED: "Champ ajouté",
    MutationKind.FIELD_REMOVED: "Champ supprimé",
    MutationKind.FIELD_DISCOVERED: "Champ découvert",
    MutationKind.TYPE_ADDED: "Type supplémentaire",
    MutationKind.TYPE_REMOVED: "Type disparu",
    MutationKind.TYPE_CHANGED: "Type modifié",
    MutationKind.STRUCTURE_CHANGED: "Structure modifiée",
    MutationKind.NULLABILITY_CHANGED: "Valeurs nulles",
    MutationKind.PRESENCE_CHANGED: "Présence modifiée",
    MutationKind.COLUMN_ORDER_CHANGED: "Ordre des colonnes",
    MutationKind.RENAME_SUSPECTED: "Renommage possible",
    MutationKind.FORMAT_CHANGED: "Format du fichier",
}
FORMATS = {DataFormat.JSON: "JSON", DataFormat.CSV: "CSV", DataFormat.HTTP: "HTTP"}
SOURCE_TYPES = {
    SourceType.REST_API: "API REST (JSON)",
    SourceType.JSON_FILE: "Fichier JSON",
    SourceType.CSV_FILE: "Fichier CSV",
    SourceType.HTTP_ENDPOINT: "Point d'accès HTTP",
}
FRESHNESS_METHODS = {
    FreshnessMethod.HTTP_HEADER: "En-tête HTTP Last-Modified",
    FreshnessMethod.FIELD: "Champ du document",
    FreshnessMethod.RECORDS_MAX: "Date la plus récente des enregistrements",
}


def format_date(moment: datetime | None) -> str:
    return "jamais" if moment is None else f"{moment:%d/%m/%Y %H:%M:%S} UTC"


def format_ms(value: float | None) -> str:
    return "inconnue" if value is None else f"{value:.0f} ms"


def format_ratio(value: float | None) -> str:
    return "non évaluable" if value is None else f"{value * 100:.2f} %".replace(".", ",")


def format_number(value: float | None) -> str:
    return "inconnu" if value is None else f"{value:,.0f}".replace(",", " ")
