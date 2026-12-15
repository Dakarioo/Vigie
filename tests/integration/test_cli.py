"""Commands as a user runs them. The demonstration server lives in its own thread."""

from __future__ import annotations

import asyncio
import io
import json
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from rich.console import Console

from vigie import __version__
from vigie.cli import run
from vigie.cli.context import THEME
from vigie.cli.watch import watch_sources
from vigie.config.loader import load_config, load_settings
from vigie.demo.server import DemoServer

Vigie = Callable[..., tuple[int, str]]


@pytest.fixture
def web() -> Iterator[DemoServer]:
    server = DemoServer()
    with server.in_thread():
        yield server


@pytest.fixture
def vigie(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> Vigie:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("COLUMNS", "200")

    def execute(*arguments: str) -> tuple[int, str]:
        capsys.readouterr()
        code = run(list(arguments))
        captured = capsys.readouterr()
        return code, captured.out + captured.err

    return execute


@pytest.fixture
def ready(vigie: Vigie, web: DemoServer, tmp_path: Path) -> Vigie:
    """A workspace allowed to query the demonstration server."""
    assert vigie("init")[0] == 0
    file = tmp_path / "vigie.yaml"
    text = file.read_text(encoding="utf-8")
    text = text.replace("settings:\n", f"settings:\n  demo_server_port: {web.port}\n")
    file.write_text(text, encoding="utf-8")
    return vigie


def add(vigie: Vigie, web: DemoServer, path: str, *options: str) -> None:
    code, output = vigie("sources", "add", "--name", "Source", "--url", web.url(path), *options)
    assert code == 0, output


def test_init_never_overwrites(vigie: Vigie, tmp_path: Path) -> None:
    code, output = vigie("init")
    assert code == 0
    assert "Configuration créée" in output
    assert (tmp_path / "data" / "vigie.db").exists()
    (tmp_path / "vigie.yaml").write_text("version: 1\n# mine\n", encoding="utf-8")
    code, output = vigie("init")
    assert code == 0
    assert "conservée" in output
    assert "# mine" in (tmp_path / "vigie.yaml").read_text(encoding="utf-8")


def test_help_and_version(vigie: Vigie) -> None:
    assert vigie("--version") == (0, f"Vigie {__version__}\n")
    for arguments in ([], ["--help"], ["sources", "--help"], ["check", "--help"]):
        code, output = vigie(*arguments)
        assert code == 0
        assert "vigie" in output


def test_source_management(ready: Vigie, web: DemoServer) -> None:
    assert "Aucune source" in ready("sources", "list")[1]
    assert "Aucune source" in ready("status")[1]
    add(ready, web, "/json/stable", "--interval", "15m", "--set", "checks.volume.min_records=10")
    output = ready("sources", "show", "source")[1]
    assert "interval_seconds: 900" in output
    assert "min_records: 10" in output
    assert ready("sources", "update", "source", "--interval", "1h")[0] == 0
    output = ready("sources", "show", "source")[1]
    assert "interval_seconds: 3600" in output
    assert "min_records: 10" in output
    assert "inactive" in ready("sources", "disable", "source")[1]
    assert "déjà" in ready("sources", "disable", "source")[1]
    assert ready("sources", "enable", "source")[0] == 0
    assert "source" in ready("sources", "list")[1]
    assert "fraicheur" in ready("protocols", "list")[1]
    assert ready("sources", "remove", "source", "--yes")[0] == 0
    assert ready("sources", "show", "source")[0] == 4


def test_removal_requires_a_confirmation(
    ready: Vigie, web: DemoServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    add(ready, web, "/json/stable")
    monkeypatch.setattr("typer.prompt", lambda *_, **__: "non")
    assert "annulée" in ready("sources", "remove", "source")[1]
    assert ready("sources", "show", "source")[0] == 0
    monkeypatch.setattr("typer.prompt", lambda *_, **__: "Oui")
    assert ready("sources", "remove", "source")[0] == 0
    assert ready("sources", "show", "source")[0] == 4


def test_mutation_workflow(ready: Vigie, web: DemoServer, tmp_path: Path) -> None:
    add(ready, web, "/json/type-changed", "--protocol", "structure")
    assert ready("check", "source")[0] == 0
    assert ready("schemas", "diff", "source")[0] == 0
    assert ready("check", "source")[0] == 0
    code, output = ready("check", "source")
    assert code == 1
    assert "price" in output
    code, output = ready("schemas", "diff", "source")
    assert code == 1
    assert "vigie schemas approve source" in output
    assert "Source" in ready("status")[1]
    assert "price" in ready("incidents", "list")[1]
    assert ready("incidents", "acknowledge", "1", "--note", "Vu")[0] == 0
    assert "Vu" in ready("incidents", "show", "1")[1]
    assert "1 incident(s) résolu(s)" in ready("schemas", "approve", "source", "--note", "Voulu")[1]
    assert ready("incidents", "list")[1] == "Aucun incident.\n"
    assert "price" in ready("incidents", "list", "--all", "--source", "source")[1]
    assert ready("incidents", "resolve", "1")[0] == 4
    assert "Voulu" in ready("schemas", "list", "source")[1]
    assert "price" in ready("schemas", "show", "source")[1]
    assert "price" in ready("schemas", "show", "source", "--version-id", "1")[1]
    assert ready("schemas", "show", "source", "--version-id", "99")[0] == 4

    assert ready("history", "source", "--by", "day", "--period", "2d")[0] == 0
    assert ready("report", "source", "-o", "reports/source.md")[0] == 0
    assert (tmp_path / "reports" / "source.md").read_text(encoding="utf-8").startswith("# ")
    assert "# " in ready("report", "source", "--period", "90d")[1]
    assert len(json.loads(ready("export", "--source", "source")[1])["checks"]) == 3


def test_volume_approval(ready: Vigie, web: DemoServer) -> None:
    add(ready, web, "/json/volume-drop")
    assert [ready("check", "source")[0] for _ in range(4)] == [0, 0, 1, 1]
    assert "1 incident(s) résolu(s)" in ready("volumes", "approve", "source")[1]
    assert ready("check", "source")[0] == 0


def test_json_output_is_machine_readable(ready: Vigie, web: DemoServer) -> None:
    add(ready, web, "/json/stable")
    code, output = ready("check", "--all", "--json")
    assert code == 0
    (result,) = json.loads(output)
    assert result["outcome"] == "available"
    assert ready("check", "source", "--all")[0] == 2
    assert ready("check")[0] == 2


def test_configuration_commands(ready: Vigie, web: DemoServer, tmp_path: Path) -> None:
    file = tmp_path / "other.yaml"
    file.write_text(
        "version: 1\nsettings: {}\nsources:\n"
        f"  - {{name: Importée, url: '{web.url('/csv/stable')}', format: csv}}\n",
        encoding="utf-8",
    )
    assert "1 source(s)" in ready("config", "validate", "other.yaml")[1]
    code, output = ready("config", "import", "other.yaml")
    assert code == 0
    assert "importee" in output
    assert "n'est pas importée" in output
    file.write_text("version: 1\nsources: [{name: X, url: 'ftp://x', format: json}]", "utf-8")
    code, output = ready("config", "validate", "other.yaml")
    assert code == 3
    assert "url" in output


@pytest.mark.parametrize(
    ("arguments", "code", "message"),
    [
        (["inconnue"], 2, "inconnue"),
        (["check", "source", "--nope"], 2, "--nope"),
        (["sources", "add"], 2, "--name"),
        (["check", "absent"], 4, "absent"),
        (["incidents", "show", "12"], 4, "12"),
        (["history", "absent"], 4, "absent"),
        (["schemas", "diff", "absent"], 4, "absent"),
        (["config", "validate", "absent.yaml"], 3, "absent.yaml"),
        (["--database", "absent.db", "status"], 5, "vigie init"),
        (["sources", "add", "--name", "A", "--url", "file:///etc/passwd"], 3, "http"),
        (["sources", "add", "--name", "A", "--url", "https://u:s3cret@example.org"], 3, "url"),
        (["sources", "add", "--name", "A", "--url", "https://a.fr", "--set", "x"], 3, "chemin"),
    ],
)
def test_errors_are_explained(ready: Vigie, arguments: list[str], code: int, message: str) -> None:
    result, output = ready(*arguments)
    assert result == code
    assert message in output
    assert "Traceback" not in output
    assert "s3cret" not in output


def test_invalid_options(ready: Vigie, web: DemoServer) -> None:
    add(ready, web, "/json/stable")
    assert ready("history", "source", "--period", "bientôt")[0] == 3
    assert ready("sources", "update", "source")[0] == 3
    assert ready("sources", "update", "source", "--header", "illisible")[0] == 3


def test_unexpected_errors_do_not_reveal_their_content(
    ready: Vigie, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_: object, **__: object) -> None:
        raise RuntimeError("token=hunter2")

    monkeypatch.setattr("vigie.cli.context.VigieEngine.open", broken)
    code, output = ready("status")
    assert code == 70
    assert "RuntimeError" in output
    assert "hunter2" not in output


def test_secrets_stay_hidden_in_every_output(
    ready: Vigie, web: DemoServer, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("API_TOKEN", "hunter2-secret")
    path = "/json/type-changed?token=${API_TOKEN}"
    add(ready, web, path, "--header", "Authorization: Bearer ${API_TOKEN}")
    outputs = [ready("--verbose", "check", "source")[1] for _ in range(3)]
    for arguments in (
        ["sources", "show", "source"], ["sources", "list"], ["history", "source"],
        ["export"], ["report", "source"], ["incidents", "list"],
    ):  # fmt: skip
        code, output = ready(*arguments)
        assert code == 0
        outputs.append(output)
    assert any("hunter2-secret" in target for _, target, _ in web.requests)
    assert "hunter2" not in "".join(outputs)
    for file in tmp_path.rglob("*"):
        if file.is_file():
            assert b"hunter2" not in file.read_bytes()


def test_demonstration(vigie: Vigie) -> None:
    code, output = vigie("demo", "run")
    assert code == 0
    assert "price" in output
    assert "volume" in output


def test_watch(ready: Vigie, web: DemoServer, capsys: pytest.CaptureFixture[str]) -> None:
    add(ready, web, "/json/stable")

    async def short_session() -> None:
        stop = asyncio.Event()
        task = asyncio.create_task(watch_sources(load_settings(None), simple=True, stop=stop))
        async with asyncio.timeout(10):
            while not web.requests:
                await asyncio.sleep(0.02)
        stop.set()
        await task

    capsys.readouterr()
    asyncio.run(short_session())
    output = capsys.readouterr().out
    assert "Surveillance démarrée" in output
    assert "Surveillance arrêtée" in output


async def _watch_until(web: DemoServer, requests: int) -> None:
    stop = asyncio.Event()
    task = asyncio.create_task(watch_sources(load_settings(None), stop=stop))
    async with asyncio.timeout(15):
        while len(web.requests) < requests:
            await asyncio.sleep(0.02)
        await asyncio.sleep(1.5)  # at least one refresh of the display
    stop.set()
    await task


def test_watch_dashboard(ready: Vigie, web: DemoServer, monkeypatch: pytest.MonkeyPatch) -> None:
    """The live display shows the sources, the results and the active incidents."""
    add(ready, web, "/json/field-removed")
    for _ in range(3):
        ready("check", "source")
    ready("sources", "add", "--name", "Nouvelle", "--url", web.url("/json/stable"))
    output = io.StringIO()
    console = Console(file=output, force_terminal=True, width=160, theme=THEME)
    monkeypatch.setattr("vigie.cli.watch.stdout", lambda: console)
    asyncio.run(_watch_until(web, len(web.requests) + 1))
    text = output.getvalue()
    for expected in ("Prochaines vérifications", "Derniers résultats", "Nouvelle", "stock"):
        assert expected in text


def test_exports_to_files(ready: Vigie, web: DemoServer, tmp_path: Path) -> None:
    add(ready, web, "/json/stable")
    ready("check", "source")
    command = ("export", "--format", "csv", "--dataset", "metrics", "--period", "1d")
    code, output = ready(*command, "--output", "out/metrics.csv")
    assert code == 0
    assert "Fichier créé" in output
    content = (tmp_path / "out" / "metrics.csv").read_text(encoding="utf-8")
    assert content.startswith("run_id,source_id,started_at,name,value,unit\n")
    assert ready(*command, "--output", ".")[0] == 5
    code, output = ready("purge", "--compact")
    assert code == 0
    assert "90 jours" in output


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        (["export", "--format", "xml"], "Valeurs possibles"),
        (["history", "source", "--limit", "-3"], "--limit"),
        (["history", "source", "--limit"], "attend une valeur"),
        (["status", "extra"], "Trop d'arguments"),
        (["incidents", "show", "abc"], "Valeur refusée"),
    ],
)
def test_usage_errors_are_in_french(vigie: Vigie, arguments: list[str], message: str) -> None:
    code, output = vigie(*arguments)
    assert code == 2
    assert message in output


def test_demonstration_port_already_used(vigie: Vigie, web: DemoServer) -> None:
    code, output = vigie("demo", "serve", "--port", str(web.port))
    assert code == 5
    assert "déjà utilisé" in output


def test_local_example_raises_the_announced_incidents(
    ready: Vigie, web: DemoServer, tmp_path: Path
) -> None:
    example = Path(__file__).parents[2] / "examples" / "local-demo.yaml"
    content = example.read_text(encoding="utf-8").replace(":8765", f":{web.port}")
    (tmp_path / "demo.yaml").write_text(content, encoding="utf-8")
    assert ready("config", "import", "demo.yaml")[0] == 0
    for _ in range(3):
        ready("check", "--all")
    incidents = json.loads(ready("export")[1])["incidents"]
    assert {item["source_id"]: item["rule"] for item in incidents} == {
        "prix-devenu-texte": "schema.drift",
        "catalogue-ampute": "volume.decrease",
        "stations-meteo": "schema.drift",
        "service-en-panne": "availability.reachable",
        "donnees-perimees": "freshness.age",
    }


def test_public_examples_are_disabled() -> None:
    examples = Path(__file__).parents[2] / "examples"
    for name in ("public-sources.yaml", "protected-api.yaml"):
        sources = load_config(examples / name).sources
        assert sources
        assert not any(source.enabled for source in sources)
