"""Signals, structures, mutations, incidents and exports read through the API."""

from __future__ import annotations

import csv
import io
import json

from vigie.demo.server import DemoServer, Step, json_step, products

API = "/api/v1"
ONCE = {"max_attempts": 1}
PARSING = {"records_path": "$.products", "total_path": "$.total"}


async def _observe(client, identifier: str, times: int = 1) -> list[dict]:
    checks = []
    for _ in range(times):
        response = await client.post(f"{API}/sources/{identifier}/check")
        assert response.status_code == 200, response.text
        checks.append(response.json())
    return checks


async def test_signals_come_from_the_engine(client, source):
    await client.post(f"{API}/sources", json=source("catalogue", parsing=PARSING))
    empty = (await client.get(f"{API}/sources/catalogue/signals")).json()
    assert empty["latest"] is None and empty["series"]["points"] == []
    assert empty["summary"]["availability"] is None, "unknown is not zero"

    checks = await _observe(client, "catalogue", 3)
    view = (await client.get(f"{API}/sources/catalogue/signals", params={"period": "2h"})).json()
    assert view["summary"]["availability"] == 1
    assert view["summary"]["latency"]["count"] == 3
    assert view["volume_reference"]["value"] == 20
    assert [point["run_id"] for point in view["series"]["points"]] == [
        check["run_id"] for check in checks
    ]
    assert len(view["timeline"]["states"]) == 24
    for period in ("1min", "400d", "demain"):
        refused = await client.get(f"{API}/sources/catalogue/signals", params={"period": period})
        assert refused.status_code == 422

    page = await client.get(f"{API}/sources/catalogue/checks", params={"page": 2, "page_size": 2})
    assert (page.json()["total"], len(page.json()["items"])) == (3, 1)


async def test_a_mutation_persists_until_the_reference_is_approved(client, source):
    await client.post(
        f"{API}/sources", json=source("catalogue", "/json/type-changed", parsing=PARSING)
    )
    await _observe(client, "catalogue", 2)
    stable = (await client.get(f"{API}/sources/catalogue/schema")).json()
    assert stable["baseline"]["fingerprint"] == stable["observed"]["fingerprint"]
    comparison = await client.get(f"{API}/sources/catalogue/schema/comparison")
    assert comparison.json()["mutations"] == []

    await _observe(client, "catalogue", 2)
    journal = (await client.get(f"{API}/mutations", params={"reference": "baseline"})).json()
    assert [(item["kind"], item["field"], item["active"]) for item in journal["items"]] == [
        ("type_changed", "$.products[].price", True)
    ]
    mutation = await client.get(f"{API}/mutations/{journal['items'][0]['id']}")
    assert mutation.json() == journal["items"][0]
    incident = (await client.get(f"{API}/incidents")).json()["items"][0]
    assert (incident["category"], incident["state"]) == ("schema", "open")

    gap = (await client.get(f"{API}/sources/catalogue/schema/comparison")).json()
    previous = await client.get(
        f"{API}/sources/catalogue/schema/comparison", params={"against": "previous"}
    )
    assert gap["reference"] == "baseline"
    assert gap["mutations"] == journal["items"], "dated from its first observation, not from now"
    assert previous.json()["reference"] == "previous"

    # Confirming the old structure approves what was displayed, not what is observed.
    old = {"version_id": stable["observed"]["id"]}
    confirmed = await client.post(f"{API}/sources/catalogue/schema/approve", json=old)
    assert confirmed.json()["incident_changes"] == []
    assert (await client.get(f"{API}/incidents/{incident['id']}")).json()["state"] == "open"
    approved = await client.post(
        f"{API}/sources/catalogue/schema/approve",
        json={"version_id": gap["after_version_id"], "note": "Prix en texte, accord du métier"},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["baseline"]["note"] == "Prix en texte, accord du métier"
    assert (await client.get(f"{API}/incidents/{incident['id']}")).json()["state"] == "resolved"
    assert (await client.get(f"{API}/mutations", params={"active": True})).json()["total"] == 0
    assert (await client.get(f"{API}/mutations")).json()["total"] >= 1, "the history is kept"
    baselines = (await client.get(f"{API}/sources/catalogue/schema")).json()["baselines"]
    assert len(baselines) >= 2


async def test_an_incident_is_acknowledged_then_resolved_by_the_data(client, source, server):
    path = "/marees"
    server.add(path, Step(b"", 503))
    await client.post(
        f"{API}/sources",
        json=source(
            "marees", path, checks={"availability": {"consecutive_failures": 1}}, retry=ONCE
        ),
    )
    await _observe(client, "marees")
    listed = (await client.get(f"{API}/incidents", params={"state": "open"})).json()
    identifier = listed["items"][0]["id"]

    note = {"note": "Le fournisseur est prévenu"}
    taken = await client.post(f"{API}/incidents/{identifier}/acknowledge", json=note)
    assert taken.json()["state"] == "acknowledged"
    assert (await client.get(f"{API}/monitoring")).json()["active_incidents"] == 1
    summary = (await client.get(f"{API}/incidents/summary")).json()
    assert summary["by_state"] == {"acknowledged": 1}

    server.add(path, json_step(products()))
    await _observe(client, "marees", 2)
    resolved = (await client.get(f"{API}/incidents/{identifier}")).json()
    assert resolved["state"] == "resolved"
    assert next(event["kind"] for event in resolved["events"]) == "opened"
    assert "acknowledged" in [event["kind"] for event in resolved["events"]]
    again = await client.post(f"{API}/incidents/{identifier}/acknowledge", json={})
    assert again.status_code == 409
    assert (await client.get(f"{API}/incidents/999")).status_code == 404


async def test_filters_and_pages_of_incidents(client, source, server: DemoServer):
    for name in ("alpha", "bravo", "charlie"):
        server.add(f"/{name}", Step(b"", 503))
        await client.post(
            f"{API}/sources",
            json=source(
                name,
                f"/{name}",
                checks={"availability": {"consecutive_failures": 1}},
                retry=ONCE,
            ),
        )
        await _observe(client, name)

    async def total(**params):
        return (await client.get(f"{API}/incidents", params=params)).json()["total"]

    assert await total() == 3
    assert await total(source_id="alpha") == 1
    assert await total(state="resolved") == 0
    assert await total(category=["latency", "schema"]) == 0
    assert await total(severity="critical", period="1h") == 3
    assert await total(q="charlie") == 1
    page = await client.get(f"{API}/incidents", params={"page": 2, "page_size": 2})
    assert len(page.json()["items"]) == 1
    assert (await client.get(f"{API}/incidents", params={"state": "fermé"})).status_code == 422


async def test_exports_match_the_selection_and_contain_no_secret(client, source, monkeypatch):
    secret = "valeur-tres-secrete-42"
    monkeypatch.setenv("VIGIE_TEST_TOKEN", secret)
    body = source(
        "catalogue",
        "/json/type-changed",
        parsing=PARSING,
        headers={"Authorization": "Bearer ${VIGIE_TEST_TOKEN}"},
    )
    body["url"] += "?token=${VIGIE_TEST_TOKEN}"
    await client.post(f"{API}/sources", json=body)
    await client.post(f"{API}/sources", json=source("stable"))
    checks = await _observe(client, "catalogue", 3)
    await _observe(client, "stable")
    assert all(check["outcome"] == "available" for check in checks)

    async def export(name: str, **params):
        response = await client.get(f"{API}/exports/{name}", params=params)
        assert response.status_code == 200, response.text
        assert "attachment" in response.headers["content-disposition"]
        assert secret not in response.text
        return response.text

    only = await export("checks", source_id="catalogue", format="json")
    assert [item["source_id"] for item in json.loads(only)["checks"]] == ["catalogue"] * 3
    rows = list(csv.DictReader(io.StringIO((await export("checks")).lstrip("﻿"))))
    assert len(rows) == 4
    assert await export("checks", metrics=True, format="csv")
    mutations = json.loads(await export("mutations", reference="baseline", format="json"))
    incidents = json.loads(await export("incidents", format="json"))
    assert len(mutations["mutations"]) == 1 and len(incidents["incidents"]) == 1
    assert json.loads(await export("incidents", state="resolved", format="json"))["incidents"] == []

    report = await client.get(f"{API}/sources/catalogue/report", params={"period": "24h"})
    assert report.headers["content-type"].startswith("text/markdown")
    assert "Catalogue" in report.text and secret not in report.text
    for path in ("config/export", "sources/catalogue", "sources/catalogue/signals", "journal"):
        assert secret not in (await client.get(f"{API}/{path}")).text
