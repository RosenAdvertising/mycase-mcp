"""Regression coverage for bounded MyCase collection tools."""

from __future__ import annotations

import asyncio
from typing import Any
from typing import cast

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from mycase_mcp import server
from mycase_mcp.client import MyCaseClient


def _list_tools():
    return [
        tool
        for tool in asyncio.run(server.mcp.list_tools())
        if tool.name.startswith("list_")
    ]


class RecordingClient(MyCaseClient):
    def __init__(self, payload: Any):
        self.payload = payload
        self.requests: list[tuple[str, dict[str, Any] | None]] = []

    def get(self, path, params=None):
        self.requests.append((path, params))
        return self.payload


def test_every_list_tool_schema_exposes_one_to_two_hundred_total_limit() -> None:
    tools = _list_tools()

    assert len(tools) == 31
    for tool in tools:
        properties = tool.input_schema["properties"]
        assert "page_size" not in properties
        limit = properties["limit"]
        assert limit["minimum"] == 1
        assert limit["maximum"] == 200
        assert 1 <= limit["default"] <= 200


def test_list_tool_schemas_do_not_invent_unsupported_sort_parameters() -> None:
    # The retained MyCase OpenAPI history has no collection sort/order query
    # parameter. Do not claim a control that the vendor API cannot honor.
    for tool in _list_tools():
        properties = tool.input_schema["properties"]
        assert "order" not in properties
        assert "sort" not in properties


@pytest.mark.parametrize("limit", [0, 201])
def test_list_tool_rejects_out_of_bounds_limit(limit: int) -> None:
    tool = server.mcp._tool_manager.get_tool("list_staff")
    assert tool is not None

    with pytest.raises(ToolError, match="validation error"):
        asyncio.run(tool.run({"limit": limit}, cast(Any, None)))


def test_vendor_over_delivery_is_capped_for_plain_list_response() -> None:
    client = RecordingClient([{"id": record_id} for record_id in range(10)])

    result = client.list_cases(page_size=3)

    assert result["data"] == [{"id": 0}, {"id": 1}, {"id": 2}]
    assert client.requests == [("/cases", {"page_size": 3})]


def test_vendor_over_delivery_is_capped_inside_response_envelope() -> None:
    client = RecordingClient(
        {"data": [{"id": record_id} for record_id in range(10)], "meta": {}}
    )

    result = client.list_tasks(page_size=4)

    envelope = cast(dict[str, Any], result)
    assert [item["id"] for item in envelope["data"]] == [0, 1, 2, 3]
    assert envelope["meta"] == {
        "returned": 4,
        "requested_limit": 4,
        "has_more": True,
        "truncated": True,
    }
    assert client.requests == [("/tasks", {"page_size": 4})]


def test_unpaged_vendor_collection_is_locally_capped_without_fake_query() -> None:
    client = RecordingClient([{"id": record_id} for record_id in range(10)])

    result = client.list_webhook_subscriptions(page_size=2)

    assert result["data"] == [{"id": 0}, {"id": 1}]
    assert client.requests == [("/webhooks/subscriptions", None)]


@pytest.mark.parametrize("collection_key", ["data", "items", "list_options", "results"])
def test_coverage_signals_survive_collection_envelopes(collection_key):
    vendor = {
        collection_key: [{"id": 101}],
        "meta": {"request": "example"},
        "totalCount": 201,
        "totalPages": 2,
    }
    result = RecordingClient(vendor).list_cases(page_size=200)
    assert result == {
        **vendor,
        "meta": {
            "returned": 1,
            "requested_limit": 200,
            "has_more": True,
            "request": "example",
        },
    }
    assert vendor["meta"] == {"request": "example"}


def test_case_cap_is_not_evidence_of_completeness_or_an_extra_row():
    batch = [{"id": i, "status": "open"} for i in range(1, 201)]
    client = RecordingClient(batch)
    result = client.list_cases(status="open", page_size=200)
    assert result == {
        "data": batch,
        "meta": {"returned": 200, "requested_limit": 200, "has_more": None},
    }
    assert client.requests == [("/cases", {"filter[status]": "open", "page_size": 200})]


def test_explicit_end_signal_and_vendor_overdelivery():
    payload = {"data": [{"id": 1}, {"id": 2}], "hasMore": False}
    client = RecordingClient(payload)
    assert client.list_tasks(page_size=25)["meta"]["has_more"] is False
    assert client.list_tasks(page_size=1)["meta"]["has_more"] is True


def test_unrecognized_envelope_is_never_an_empty_success(monkeypatch):
    monkeypatch.setattr(
        server, "MyCaseClient", lambda: RecordingClient({"unknown": "private"})
    )
    result = asyncio.run(server.mcp.call_tool("list_cases", {}))
    assert result.is_error
    assert result.content[0].text.startswith("UPSTREAM_ERROR:")
    assert "private" not in result.content[0].text
