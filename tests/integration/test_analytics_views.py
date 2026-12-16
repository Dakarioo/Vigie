"""Timelines, states, journal and paginated queries read by the web application."""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta

import pytest
from tests.conftest import FakeClock

from vigie import ConfigurationError, NotFoundError, VigieEngine
from vigie.analytics.journal import JournalKind, read_journal
from vigie.analytics.overview import SourceStatus, build_overview, source_states
from vigie.analytics.timeline import (
    SlotState,
    SourceTimeline,
    build_timelines,
    signal_series,
    slot_grid,
)
from vigie.demo.server import DemoServer, Step, json_step, products
from vigie.models.enums import (
    IncidentCategory,
    IncidentState,
    MutationKind,
    Outcome,
    Severity,
    Trigger,
)
from vigie.scheduling.lease import MonitorKind, MonitorLease
from vigie.storage.queries import (
    IncidentFilter,
    MutationFilter,
    Window,
    count_incidents,
    find_checks,
    find_incidents,
    find_mutations,
    get_check,
    get_mutation,
)

AddSource = Callable[..., str]
FIVE_MINUTES = {"interval_seconds": 300, "protocol": "complet"}


def timeline(
    engine: VigieEngine, clock: FakeClock, source: str = "source", count: int = 12
) -> SourceTimeline:
    config = engine.registry.get(source).effective
    with engine.database.read() as session:
        return build_timelines(session, [config], clock(), timedelta(minutes=5 * count), count)[
            source
        ]


async def play(engine: VigieEngine, clock: FakeClock, count: int, source: str = "source") -> None:
    for _ in range(count):
        await engine.check_source(source, Trigger.SCHEDULED)
        clock.advance(minutes=5)


async def test_timeline_separates_failures_from_missing_observations(
    engine: VigieEngine, clock: FakeClock, add_source: AddSource, server: DemoServer
) -> None:
    good, bad = json_step(products()), Step(b"", 404)
    server.add("/mix", good, good, bad, good, good)
    add_source("/mix", **FIVE_MINUTES)
    clock.advance(minutes=2)
    await play(engine, clock, 3)
    clock.advance(minutes=15)  # three verifications missed
    await play(engine, clock, 2)
    clock.advance(minutes=-1)
    result = timeline(engine, clock)
    states = [slot.state for slot in result.slots]
    assert states[:3] == [SlotState.IDLE] * 3  # nothing was monitored yet
    assert states[3:] == [
        SlotState.AVAILABLE,
        SlotState.AVAILABLE,
        SlotState.UNAVAILABLE,
        SlotState.UNOBSERVED,
        SlotState.UNOBSERVED,
        SlotState.UNOBSERVED,
        SlotState.AVAILABLE,
        SlotState.AVAILABLE,
        SlotState.IDLE,  # the next verification is not late yet
    ]
    assert (result.reachable, result.evaluable) == (4, 5)  # missing slots do not count
    assert result.availability == pytest.approx(0.8)


async def test_timeline_of_a_rare_source_is_idle_between_two_verifications(
    engine: VigieEngine, clock: FakeClock, add_source: AddSource
) -> None:
    add_source("/json/stable", interval_seconds=1800)
    await engine.check_source("source")
    clock.advance(minutes=20)
    assert {slot.state for slot in timeline(engine, clock).slots} == {
        SlotState.AVAILABLE,
        SlotState.IDLE,
    }
    clock.advance(minutes=30)
    assert SlotState.UNOBSERVED in {slot.state for slot in timeline(engine, clock).slots}


def test_slot_grid_is_stable(clock: FakeClock) -> None:
    first = slot_grid(clock(), timedelta(hours=2), 24)
    clock.advance(minutes=4)
    assert slot_grid(clock(), timedelta(hours=2), 24) == first
    clock.advance(minutes=1)
    assert slot_grid(clock(), timedelta(hours=2), 24)[0] == first[0] + timedelta(minutes=5)
    with pytest.raises(ConfigurationError):
        slot_grid(clock(), timedelta(hours=2), 5000)


async def test_series_breaks_and_summarizes_without_losing_peaks(
    engine: VigieEngine, clock: FakeClock, add_source: AddSource, server: DemoServer
) -> None:
    server.add("/mix", json_step(products()), Step(b"", 404), json_step(products()))
    add_source("/mix", **FIVE_MINUTES)
    start = clock()
    await play(engine, clock, 3)
    clock.advance(minutes=15)
    await play(engine, clock, 3)
    config = engine.registry.get("source").effective
    with engine.database.read() as session:
        full = signal_series(session, config, start, clock())
        short = signal_series(session, config, start, clock(), max_points=2)
        later = signal_series(session, config, start + timedelta(minutes=20), clock())
    assert [point.latency_ms is None for point in full.points] == [False, True] + [False] * 4
    assert [point.record_count for point in full.points][:3] == [20, None, 20]
    assert len(full.unobserved) == 1 and full.bucket_seconds is None
    assert len(short.points) == 2 and short.bucket_seconds is not None
    assert sum(point.failures for point in short.points) == 1
    assert short.points[0].outcome is Outcome.UNAVAILABLE
    highest = max(point.latency_ms or 0 for point in full.points)
    assert max(point.latency_max_ms or 0 for point in short.points) == highest
    # The hole that starts before the period is cut at its beginning.
    assert later.unobserved[0].start == start + timedelta(minutes=20)


async def test_states_never_turn_unknown_into_available(
    engine: VigieEngine, clock: FakeClock, add_source: AddSource
) -> None:
    add_source("/json/stable", "good")
    add_source("/status/404", "down")
    add_source("/json/html", "invalid")
    add_source("/json/stable", "never")
    add_source("/json/stable", "off", enabled=False)
    for name in ("good", "down", "invalid", "invalid"):
        await engine.check_source(name)
    with engine.database.read() as session:
        states = source_states(session, engine.registry.all(), clock())
        overview = build_overview(session, states, clock(), clock() - timedelta(days=1))
    assert {key: state.status for key, state in states.items()} == {
        "good": SourceStatus.AVAILABLE,
        "down": SourceStatus.UNAVAILABLE,
        "invalid": SourceStatus.DEGRADED,
        "never": SourceStatus.NOT_EVALUATED,
        "off": SourceStatus.DISABLED,
    }
    assert (overview.configured, overview.enabled, overview.not_evaluated) == (5, 4, 1)
    assert overview.incidents_open == 1
    assert overview.median_latency_ms is not None
    assert not states["good"].stale
    clock.advance(hours=1)
    with engine.database.read() as session:
        assert source_states(session, engine.registry.all(), clock())["good"].stale


async def test_journal_merges_sources_of_facts(
    engine: VigieEngine, clock: FakeClock, add_source: AddSource
) -> None:
    add_source("/json/type-changed", protocol="structure")
    lease = MonitorLease(engine.database, clock, MonitorKind.APP)
    lease.acquire()
    for _ in range(3):
        clock.advance(minutes=5)
        await engine.check_source("source")
    clock.advance(minutes=1)
    engine.acknowledge_incident(1)
    clock.advance(minutes=1)
    engine.approve_schema("source", note="Prix en texte")
    clock.advance(minutes=1)
    lease.release()
    with engine.database.read() as session:
        page = read_journal(session)
        titles = [entry.title for entry in page.entries]
        only = read_journal(session, kinds={JournalKind.MONITORING})
        of_source = read_journal(session, source_id="source")
        seen, before = [], None
        while True:
            part = read_journal(session, before=before, limit=2)
            seen += part.entries
            if part.next_before is None:
                break
            before = part.next_before
    assert titles == [
        "Surveillance arrêtée",
        "Incident résolu",
        "Référence approuvée",
        "Incident acquitté",
        "Incident ouvert",
        "Mutation de structure",
        "Vérification manuelle",
        "Vérification manuelle",
        "Référence initiale",
        "Vérification manuelle",
        "Surveillance démarrée",
    ]
    assert [entry.id for entry in seen] == [entry.id for entry in page.entries]
    assert len(only.entries) == 2
    assert len(of_source.entries) == len(titles) - 2


async def test_paginated_queries(
    engine: VigieEngine, clock: FakeClock, add_source: AddSource
) -> None:
    add_source("/json/type-changed", "prices", protocol="structure")
    add_source("/status/404", "down-1")
    for _ in range(3):
        for name in ("prices", "down-1"):
            await engine.check_source(name)
        clock.advance(minutes=5)
    with engine.database.read() as session:
        checks = find_checks(session, Window(2, 1))
        assert (len(checks.items), checks.total) == (2, 6)
        failed = find_checks(session, Window(), outcomes=[Outcome.UNAVAILABLE])
        assert failed.total == 3 and {item.source_id for item in failed.items} == {"down-1"}
        every = find_incidents(session, Window(), IncidentFilter(), "severity")
        assert [item.severity for item in every.items] == [Severity.CRITICAL, Severity.HIGH]
        assert find_incidents(session, Window(), IncidentFilter(text="price")).total == 1
        # The special characters of LIKE are not wildcards.
        assert find_incidents(session, Window(), IncidentFilter(text="_%_")).total == 0
        assert find_incidents(session, Window(), IncidentFilter(text="down-")).total == 1
        criteria = IncidentFilter(
            categories=[IncidentCategory.SCHEMA],
            states=[IncidentState.OPEN],
            severities=[Severity.HIGH],
            since=clock() - timedelta(hours=1),
            source_id="prices",
        )
        assert find_incidents(session, Window(), criteria, "source", descending=False).total == 1
        totals = count_incidents(session, IncidentFilter())
        assert totals.by_state == {"open": 2}
        assert totals.by_category == {"schema": 1, "availability": 1}
        mutations = find_mutations(session, Window(), MutationFilter(active_only=True))
        assert [item.kind for item in mutations.items] == [MutationKind.TYPE_CHANGED]
        assert mutations.items[0].active
        recent = find_mutations(
            session,
            Window(),
            MutationFilter(
                source_id="prices",
                reference="previous",
                severities=[Severity.HIGH],
                kinds=[MutationKind.TYPE_CHANGED],
                since=clock() - timedelta(hours=1),
                text="price",
            ),
        )
        assert recent.total == 1 and not recent.items[0].active
        identifier = recent.items[0].id
        assert identifier is not None
        assert get_mutation(session, identifier).field == "$.products[].price"
        runs = find_checks(session, Window(), source_id="prices").items
        latest, revealed = get_check(session, runs[0].run_id)
        assert latest.source_name == "prices" and [item.id for item in revealed] == [identifier]
        assert get_check(session, runs[1].run_id)[1] == []
        with pytest.raises(NotFoundError):
            get_check(session, "chk_missing")
        with pytest.raises(NotFoundError):
            get_mutation(session, 999)


@pytest.mark.parametrize("kinds", [None, {JournalKind.CHECK}, {JournalKind.MUTATION}])
async def test_journal_loses_nothing_when_verifications_are_simultaneous(
    engine: VigieEngine,
    clock: FakeClock,
    add_source: AddSource,
    server: DemoServer,
    kinds: set[JournalKind] | None,
) -> None:
    before_change, after_change = ({"items": [{"price": price}]} for price in (1, "1"))
    names = [f"source-{number}" for number in range(5)]
    for name in names:
        server.add(f"/{name}", json_step(before_change), json_step(after_change))
        add_source(f"/{name}", name, protocol="structure")
    for _ in range(3):  # the five sources share the same instant, to the microsecond
        for name in names:
            await engine.check_source(name)
        clock.advance(minutes=5)
    with engine.database.read() as session:
        every = [entry.id for entry in read_journal(session, kinds=kinds, limit=1000).entries]
        assert len(every) >= 5
        for limit in range(1, len(every) + 2):
            seen, before, pages = [], None, 0
            while pages <= len(every):
                part = read_journal(session, before=before, kinds=kinds, limit=limit)
                seen += [entry.id for entry in part.entries]
                before, pages = part.next_before, pages + 1
                if before is None:
                    break
            assert seen == every, f"{limit} entries per page"
