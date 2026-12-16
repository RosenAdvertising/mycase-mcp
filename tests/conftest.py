"""Offline MCP session with a synthetic MyCase HTTP boundary."""

from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest
import requests
from mcp import Client
from mcp_text import require_text

from mycase_mcp import client, fields, server


@pytest.fixture
def gold_adapter(monkeypatch):
    @asynccontextmanager
    async def session(contract):
        mutations = []
        reads = []
        status = 200
        payload = {"data": [{"id": 101, "name": "Example matter", "status": "open"}]}

        def respond(_session, method, url, **kwargs):
            if method not in {"GET", "HEAD"}:
                mutations.append((method, url))
                raise AssertionError("Unexpected mutation during discovery or read")
            reads.append((url, kwargs.get("params")))
            if status == 408:
                raise requests.Timeout(payload["message"])
            return SimpleNamespace(
                status_code=status, headers={"Retry-After": "61"}, json=lambda: payload
            )

        monkeypatch.setattr(requests.Session, "request", respond)
        monkeypatch.setattr(
            client.TokenManager, "_load", lambda self: {"access_token": "example"}
        )
        tools = await server.mcp.list_tools()
        metadata = {}
        samples = {}
        for tool in tools:
            name = tool.name
            assert tool.meta is not None, name
            meta = {"group": tool.meta["group"]}
            if name.startswith("list_"):
                meta["pagination"] = {
                    "class": "PG-C",
                    "parameters": {
                        "limit": {
                            "default": tool.input_schema["properties"]["limit"][
                                "default"
                            ],
                            "maximum": fields.MAX_LIMIT,
                        }
                    },
                }
            metadata[name] = meta
            if name.startswith(("list_", "get_")) or name == "who_am_i":
                samples[name] = {
                    key: 101 for key in tool.input_schema.get("required", [])
                }
        samples["list_cases"] = {"status": "open", "limit": 25}

        async with Client(server.mcp, cache=None) as session_client:

            async def error_probe(code, marker):
                nonlocal status, payload
                status = {
                    "AUTH_FAILED": 401,
                    "PERMISSION_DENIED": 403,
                    "NOT_FOUND": 404,
                    "VALIDATION_ERROR": 422,
                    "RATE_LIMITED": 429,
                    "UPSTREAM_ERROR": 500,
                    "TIMEOUT": 408,
                    "UNSUPPORTED": 405,
                }[code]
                payload = {"message": marker, "code": marker}
                result = await session_client.call_tool("get_case", {"case_id": 101})
                assert result.is_error
                return require_text(result.content[0])

            yield SimpleNamespace(
                server=server.mcp,
                client=session_client,
                metadata=metadata,
                mutations=mutations,
                reads=reads,
                tool_samples=samples,
                prompt_samples={
                    "intake_new_client": {"case_description": "Example intake"}
                },
                error_probe=error_probe,
                stdio="mycase_mcp.server:main",
                stdio_env={
                    "MYCASE_CLIENT_ID": "example",
                    "MYCASE_CLIENT_SECRET": "example",
                    "MYCASE_MCP_USE_KEYRING": "0",
                },
            )
            assert not mutations

    return session
