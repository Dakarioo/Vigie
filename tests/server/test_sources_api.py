"""Sources and protocols managed from the interface."""

from __future__ import annotations

import yaml

from vigie.models.config import SourceConfig

API = "/api/v1"


async def _create(client, *bodies):
    for body in bodies:
        created = await client.post(f"{API}/sources", json=body)
        assert created.status_code == 201, created.text


async def test_a_source_is_created_checked_modified_then_deleted(client, source):
    body = source("catalogue", parsing={"records_path": "$.products"})
    probe = (await client.post(f"{API}/sources/probe", json=body)).json()
    assert (probe["outcome"], probe["record_count"]) == ("available", 20)
    assert (await client.get(f"{API}/sources")).json()["configured"] == 0, "a test saves nothing"

    await _create(client, body)
    assert (await client.post(f"{API}/sources", json=body)).status_code == 409
    before = (await client.get(f"{API}/sources/catalogue")).json()
    assert before["source"]["status"] == "not_evaluated"
    assert before["source"]["last_check"] is None

    check = (await client.post(f"{API}/sources/catalogue/check")).json()
    assert (check["outcome"], check["trigger"]) == ("available", "manual")
    after = (await client.get(f"{API}/sources/catalogue")).json()
    assert after["source"]["status"] == "available"
    assert after["source"]["timeline"]["availability"] == 1

    changed = {**body, "name": "Catalogue v2", "interval_seconds": 600}
    detail = (await client.put(f"{API}/sources/catalogue", json=changed)).json()
    assert (detail["source"]["name"], detail["source"]["interval_seconds"]) == ("Catalogue v2", 600)
    assert detail["source"]["last_check"], "the history is kept"
    assert (await client.put(f"{API}/sources/autre", json=changed)).status_code == 422

    disabled = (await client.post(f"{API}/sources/catalogue/disable")).json()
    assert disabled["source"]["status"] == "disabled"
    assert (await client.post(f"{API}/sources/catalogue/enable")).json()["source"]["enabled"]

    assert (await client.delete(f"{API}/sources/catalogue")).status_code == 204
    for path in ("sources/catalogue", "sources/catalogue/signals", f"checks/{check['run_id']}"):
        assert (await client.get(f"{API}/{path}")).status_code == 404


async def test_the_list_is_filtered_sorted_and_paginated_by_the_server(client, source):
    await _create(
        client,
        source("alpha"),
        source("bravo", "/status/503", checks={"availability": {"consecutive_failures": 1}}),
        source("charlie", "/csv/stable", type="csv_file", format="csv"),
        source("delta", enabled=False, name="Débit"),
    )
    for key in ("alpha", "bravo", "charlie"):
        await client.post(f"{API}/sources/{key}/check")

    async def names(**params):
        page = (await client.get(f"{API}/sources", params=params)).json()
        return [item["id"] for item in page["items"]], page["total"]

    assert await names() == (["alpha", "bravo", "charlie", "delta"], 4)
    assert await names(q="CHAR") == (["charlie"], 1)
    assert await names(q="debit") == (["delta"], 1), "accents do not matter"
    assert await names(format="csv") == (["charlie"], 1)
    assert await names(status="unavailable") == (["bravo"], 1)
    assert await names(page=2, page_size=3) == (["delta"], 4)
    assert (await names(sort="status"))[0][0] == "bravo"
    for order in ("asc", "desc"):
        found, _ = await names(sort="latency", order=order)
        assert found[-1] == "delta", "a source without measure comes last"
    assert (await client.get(f"{API}/sources", params={"page_size": 10_000})).status_code == 422


async def test_stored_secrets_are_masked_and_survive_a_modification(client, source, runtime):
    """The literal part of a value that also contains a reference is never shown."""
    registry = runtime.main.engine.registry
    body = source("api", headers={"Authorization": "Bearer ${VIGIE_TEST_TOKEN}"})
    body["url"] += "?api_key=sk-live-${VIGIE_TEST_TOKEN}&page=1"
    registry.add(SourceConfig.model_validate(body))

    detail = await client.get(f"{API}/sources/api")
    assert "sk-live" not in detail.text
    config = detail.json()["config"]
    assert config["headers"]["Authorization"] == "Bearer ${VIGIE_TEST_TOKEN}"
    assert "***" in config["url"]

    renamed = await client.put(f"{API}/sources/api", json={**config, "name": "API renommée"})
    assert renamed.status_code == 200, renamed.text
    assert registry.get("api").config.url == body["url"]
    assert "sk-live" not in renamed.text + (await client.get(f"{API}/config/export")).text

    masked = await client.post(f"{API}/sources", json={**config, "id": "copie"})
    assert masked.status_code == 422


async def test_a_protocol_changes_the_verifications(client, source):
    """A threshold modified in the interface is the one the engine applies."""
    protocol = {
        "id": "sensible",
        "name": "Sensible",
        "extends": "disponibilite",
        "checks": {"latency": {"warning_ms": 5000, "critical_ms": 6000, "consecutive_failures": 1}},
    }
    created = await client.post(f"{API}/protocols", json=protocol)
    assert created.status_code == 201, created.text
    assert created.json()["config"] == protocol, "defaults stay out: they would end the inheritance"
    assert (await client.post(f"{API}/protocols", json=protocol)).status_code == 409
    await _create(client, source("lente", "/slow", protocol="sensible"))

    async def latency_status():
        check = (await client.post(f"{API}/sources/lente/check")).json()
        return next(item["status"] for item in check["checks"] if item["check"] == "latency")

    assert await latency_status() == "ok"
    protocol["checks"]["latency"].update(warning_ms=50, critical_ms=100)
    updated = (await client.put(f"{API}/protocols/sensible", json=protocol)).json()
    assert updated["effective"]["checks"]["latency"]["critical_ms"] == 100
    assert [item["source_id"] for item in updated["used_by"]] == ["lente"]
    assert await latency_status() == "failed"

    used = await client.delete(f"{API}/protocols/sensible")
    assert used.status_code == 409
    assert (await client.delete(f"{API}/protocols/complet")).status_code in (409, 422)
    await client.delete(f"{API}/sources/lente")
    assert (await client.delete(f"{API}/protocols/sensible")).status_code == 204
    assert (await client.get(f"{API}/protocols/sensible")).status_code == 404


async def test_a_configuration_is_previewed_before_its_import(client, source):
    await _create(client, source("catalogue"), source("marees"))
    exported = (await client.get(f"{API}/config/export")).text
    config = yaml.safe_load(exported)
    config["sources"][0]["name"] = "Renommée"
    config["sources"].append(source("nouvelle"))
    text = yaml.safe_dump(config, allow_unicode=True)

    preview = (await client.post(f"{API}/config/preview", json={"content": text})).json()
    expected = {"added": ["nouvelle"], "updated": ["catalogue"], "unchanged": ["marees"]}
    assert {key: preview[key] for key in expected} == expected
    assert (await client.get(f"{API}/sources")).json()["configured"] == 2, "nothing is applied"

    applied = (await client.post(f"{API}/config/import", json={"content": text})).json()
    assert {key: applied[key] for key in expected} == expected
    assert (await client.get(f"{API}/sources/catalogue")).json()["source"]["name"] == "Renommée"

    invalid = await client.post(f"{API}/config/preview", json={"content": "version: 1\nsources: 3"})
    assert invalid.status_code == 200
    assert not invalid.json()["valid"] and invalid.json()["problems"]
    refused = await client.post(f"{API}/config/import", json={"content": "version: [1"})
    assert refused.status_code == 422
