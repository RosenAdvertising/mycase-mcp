"""Cross-check MyCase discovery, transport effects and the public setup guide."""

import ast
import asyncio
from collections import Counter
import json
from pathlib import Path
import re
import shlex
import tomllib
from types import SimpleNamespace

from mcp import Client
from mcp_text import require_text
import pytest
import requests

from mycase_mcp import __version__, client, server
from scripts import inventory

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text(encoding="utf-8")


def _code_block(markdown: str, language: str) -> str:
    match = re.search(rf"```{language}\n(.+?)\n```", markdown, re.S)
    assert match, f"Missing {language} example"
    return match[1]


def test_readme_is_current_and_example_replays(gold_adapter):
    assert asyncio.run(inventory.render(README)) == README
    assert "utm_campaign=mycase-mcp" in README.splitlines()[0]
    lead = README.partition("## What it does")[0]
    assert len(lead.split()) <= 150
    source = _code_block(lead, "python")
    call = ast.parse(source, mode="eval").body
    assert isinstance(call, ast.Call) and isinstance(call.func, ast.Name)
    name = call.func.id
    assert name == "list_cases"
    assert not call.args
    args = {}
    for kw in call.keywords:
        assert kw.arg is not None
        args[kw.arg] = ast.literal_eval(kw.value)
    expected = json.loads(_code_block(lead, "json"))

    async def replay():
        async with gold_adapter({}) as app:
            result = await app.client.call_tool(name, args)
            assert not result.is_error
            assert result.structured_content == expected
            assert app.reads == [
                (
                    client.BASE_URL + "/cases",
                    {"filter[status]": "open", "page_size": 25},
                )
            ]

    asyncio.run(replay())


def test_metadata_and_client_commands_agree():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    locked = tomllib.loads((ROOT / "uv.lock").read_text())["package"]
    package = next(p for p in locked if p["name"] == project["name"])
    registry = json.loads((ROOT / "server.json").read_text())
    (entry,) = registry["packages"]
    assert registry["name"] == "io.github.rosenadvertising/" + project["name"]
    assert entry["identifier"] == project["name"] == server.mcp.name
    assert entry["transport"] == {"type": "stdio"}
    assert {
        __version__,
        project["version"],
        package["version"],
        registry["version"],
        entry["version"],
        server.mcp.version,
    } == {"0.3.0"}
    env = {e["name"]: e for e in entry["environmentVariables"]}
    sample = (ROOT / ".env.example").read_text()
    assert env.keys() == set(re.findall(r"^(\w+)=", sample, re.M))
    assert env.keys() == set(re.findall(r"^\| `([A-Z_]+)` +\|", README, re.M))
    assert env["MYCASE_CLIENT_SECRET"]["isSecret"]
    setup = README.split("## Connect a client")[1].split("## Verify")[0]
    desktop, cursor = [
        json.loads(block)["mcpServers"]["mycase"]
        for block in re.findall(r"```json\n(.+?)\n```", setup, re.S)
    ]
    command = shlex.split(_code_block(setup, "bash"))
    config = tomllib.loads(_code_block(setup, "toml"))
    assert desktop == cursor == config["mcp_servers"]["mycase"]
    assert command == [
        "claude",
        "mcp",
        "add",
        "mycase",
        "--",
        desktop["command"],
        *desktop["args"],
    ]
    assert desktop["args"][-1] in project["scripts"]


def test_tool_hints_match_mocked_http_effects(monkeypatch):
    # Exercise the actual tool functions, validation and MyCase request builder.
    calls = []

    def respond(_session, method, url, **kwargs):
        calls.append(method)
        return SimpleNamespace(
            status_code=200, headers={}, json=lambda: {"data": [{"id": 101}]}
        )

    monkeypatch.setattr(
        client.TokenManager, "_load", lambda self: {"access_token": "example"}
    )
    monkeypatch.setattr(requests.Session, "request", respond)
    monkeypatch.setenv("MYCASE_ALLOWED_DESTINATION_HOSTS", "hooks.example.com")
    examples = {
        "path": "Intake/form.pdf",
        "url": "https://hooks.example.com/records",
        "actions": "created",
        "date": "2026-12-01",
        "due_date": "2026-12-02",
        "entry_date": "2026-12-01",
        "start": "2026-12-01T08:00:00Z",
        "end": "2026-12-01T09:00:00Z",
        "called_at": "2026-12-01T08:00:00Z",
        "client_ids": "101",
        "staff_ids": "101",
    }
    side_effects = {
        "post_message",
        "create_case_message_thread",
        "create_message_thread",
        "record_invoice_payment",
        "create_webhook_subscription",
    }

    async def exercise():
        totals = Counter()
        async with Client(server.mcp, cache=None) as session:
            for tool in (await session.list_tools()).tools:
                name = tool.name
                props = tool.input_schema["properties"]
                assert tool.title and tool.description
                assert "confirm" not in props
                assert all(field.get("description") for field in props.values())
                args = {}
                for key, spec in props.items():
                    if key not in tool.input_schema.get(
                        "required", []
                    ) and not name.startswith("update_"):
                        continue
                    if "enum" in spec:
                        args[key] = next(value for value in spec["enum"] if value)
                    elif spec["type"] == "string":
                        args[key] = examples.get(key, "example")
                    else:
                        args[key] = 101
                calls.clear()
                result = await session.call_tool(name, args)
                assert not result.is_error, (name, result)
                (method,) = calls
                ann = tool.annotations
                assert ann is not None, name
                assert ann.open_world_hint is True
                assert ann.read_only_hint is (method == "GET")
                assert ann.destructive_hint is (
                    method in {"PUT", "DELETE"} or name in side_effects
                )
                assert ann.idempotent_hint is (method in {"GET", "PUT"})
                totals[
                    {"GET": "R", "DELETE": "D", "POST": "W", "PUT": "W"}[method]
                ] += 1
                if name.startswith("list_"):
                    assert result.structured_content["meta"] == {
                        "returned": 1,
                        "requested_limit": props["limit"]["default"],
                        "has_more": None,
                    }
        assert totals == {"R": 46, "W": 48, "D": 18}

    asyncio.run(exercise())


def test_schema_template_is_local_and_uses_real_inputs(monkeypatch):
    def unexpected():
        pytest.fail("schema discovery should not need a MyCase client")

    monkeypatch.setattr(server, "MyCaseClient", unexpected)

    async def check():
        async with Client(server.mcp, cache=None) as session:
            resource = await session.read_resource("mycase://guide/workflows")
            guide = require_text(resource.contents[0])
            expected = {}
            for tool in (await session.list_tools()).tools:
                assert tool.annotations is not None, tool.name
                if not tool.annotations.read_only_hint and not tool.name.startswith(
                    "delete_"
                ):
                    expected[tool.name] = tool.input_schema
            actual = {}
            for entity in guide.strip().splitlines()[-1].split(", "):
                result = await session.read_resource(f"mycase://schema/{entity}")
                actual.update(json.loads(require_text(result.contents[0])))
            assert actual == expected
            with pytest.raises(server.ResourceNotFoundError):
                await server.entity_schema("unknown")

    asyncio.run(check())


def test_live_resources_bound_results_and_redact_errors(monkeypatch):
    vendor = object.__new__(client.MyCaseClient)
    monkeypatch.setattr(server, "MyCaseClient", lambda: vendor)
    requests_seen = []

    def get(path, params):
        requests_seen.append((path, params))
        if len(requests_seen) > 2:
            raise requests.Timeout("sensitive example")
        return [{"id": i} for i in range(51)]

    monkeypatch.setattr(vendor, "get", get)

    async def exercise():
        async with Client(server.mcp, cache=None) as session:
            for key in ("practice_areas", "case_stages"):
                response = await session.read_resource("mycase://" + key)
                data = json.loads(require_text(response.contents[0]))
                assert len(data["data"]) == 50
                assert data["meta"]["truncated"] is True
                assert requests_seen[-1] == ("/" + key, {"page_size": 50})
            response = await session.read_resource("mycase://case_stages")
            assert json.loads(require_text(response.contents[0])) == {
                "error": "TIMEOUT: MyCase request timed out. Retry shortly.",
            }

    asyncio.run(exercise())
