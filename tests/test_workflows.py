"""Check the guidance returned by the in-memory MCP server without vendor calls."""

import ast
import asyncio
import json
import re
import unittest
from unittest.mock import patch

from mcp import Client
from mcp_text import require_text

from mycase_mcp import server


async def _guidance():
    async with Client(server.mcp, cache=None) as client:
        tools = {t.name: t.input_schema for t in (await client.list_tools()).tools}
        prompts = {}
        for prompt in (await client.list_prompts()).prompts:
            args = {a.name: "42" for a in prompt.arguments or []}
            result = await client.get_prompt(prompt.name, arguments=args)
            body = "\n".join(require_text(m.content) for m in result.messages)
            prompts[prompt.name] = (prompt.description or "") + "\n" + body
        notes = await client.read_resource("mycase://security-notes")
        return tools, prompts, require_text(notes.contents[0])


class TestWorkflows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tools, cls.prompts, cls.notes = asyncio.run(_guidance())

    def test_every_call_matches_its_registered_schema(self):
        self.assertEqual(len(self.prompts), 3)
        for name, text in self.prompts.items():
            with self.subTest(prompt=name):
                # Keep calls in inline code so a new bare tool or argument cannot slip by.
                examples = re.findall(r"`([^`]+)`", text)
                self.assertTrue(examples)
                prose = re.sub(r"`[^`]+`", "", text)
                self.assertNotRegex(prose, r"\b\w+_\w+\b|\w+\s*=")
                for example in examples:
                    call = ast.parse(example, mode="eval").body
                    self.assertIsInstance(call, ast.Call)
                    self.assertIsInstance(call.func, ast.Name)
                    self.assertFalse(call.args, example)
                    self.assertIn(call.func.id, self.tools)
                    schema = self.tools[call.func.id]
                    keys = {kw.arg for kw in call.keywords}
                    self.assertEqual(len(keys), len(call.keywords), example)
                    self.assertLessEqual(
                        keys, set(schema.get("properties", {})), example
                    )
                    self.assertLessEqual(set(schema.get("required", [])), keys, example)

    def test_201_open_cases_require_partial_coverage_in_both_reports(self):
        properties = self.tools["list_cases"]["properties"]
        self.assertEqual(set(properties), {"status", "limit"})
        limit = properties["limit"]
        self.assertEqual((limit["default"], limit["maximum"]), (25, 200))
        cases = [{"id": i, "status": "open"} for i in range(1, 202)]
        # Keep the real list_cases and response cap, replacing only the vendor GET.
        client = object.__new__(server.MyCaseClient)
        for name in ("case_status_briefing", "billing_cycle_review"):
            with self.subTest(prompt=name):
                text = self.prompts[name]
                example = re.findall(r"`(list_cases\([^`]+\))`", text)
                self.assertEqual(len(example), 1)
                call = ast.parse(example[0], mode="eval").body
                args = {kw.arg: ast.literal_eval(kw.value) for kw in call.keywords}
                self.assertEqual(args, {"status": "open", "limit": limit["maximum"]})
                with (
                    patch.object(client, "get", return_value=cases) as get,
                    patch.object(server, "MyCaseClient", return_value=client),
                ):
                    result = asyncio.run(server.mcp.call_tool("list_cases", args))
                get.assert_called_once_with(
                    "/cases", {"filter[status]": "open", "page_size": args["limit"]}
                )
                self.assertFalse(result.is_error)
                batch = json.loads(result.content[0].text)
                self.assertEqual(batch, result.structured_content)
                self.assertEqual(
                    batch["meta"],
                    {
                        "returned": 200,
                        "requested_limit": 200,
                        "has_more": True,
                        "truncated": True,
                    },
                )
                rows = batch["data"]
                self.assertEqual(rows, cases[:200])
                self.assertLess(len(rows), len(cases))
                self.assertIn("at least the requested limit", text)
                self.assertIn('label the report "partial coverage"', text)
                self.assertIn("lower bound", text)
                self.assertIn(f"at least {len(rows)} open cases", text)
                self.assertIn("no next page", text)
                self.assertIn("MyCase export", text)
                self.assertIn("reconcile remaining IDs", text)
                self.assertIn("Withhold totals", text)
                self.assertNotRegex(text, r"list all open|full open matter list")
                self.assertNotIn("request the remaining pages", text)

                # A matching export includes overlap. Only the missing ID needs a read.
                export = [*cases, cases[0]]
                known = {row["id"]: row for row in rows}
                missing = {row["id"] for row in export} - known.keys()
                self.assertEqual(missing, {201})
                lookup = re.search(r"`(get_case\([^`]+\))`", text)
                assert lookup is not None
                call = ast.parse(lookup[1], mode="eval").body
                assert isinstance(call, ast.Call) and isinstance(call.func, ast.Name)
                key = call.keywords[0].arg
                assert key is not None
                self.assertEqual(ast.unparse(call), "get_case(case_id=missing_id)")
                self.assertIn(lookup[0] + " before totals", text)
                with (
                    patch.object(client, "get", return_value=cases[-1]) as get,
                    patch.object(server, "MyCaseClient", return_value=client),
                ):
                    result = asyncio.run(
                        server.mcp.call_tool(call.func.id, {key: missing.pop()})
                    )
                get.assert_called_once_with("/cases/201")
                self.assertFalse(result.is_error)
                recovered = json.loads(result.content[0].text)
                self.assertEqual(recovered["status"], "open")
                known[recovered["id"]] = recovered
                self.assertEqual(list(known.values()), cases)
                self.assertEqual(len(known), 201)

    def test_resource_classifies_each_registered_tool_once(self):
        section = self.notes.split("## Tool classification")[1].split("##")[0]
        self.assertCountEqual(
            re.findall(r"\b[a-z]+(?:_[a-z]+)+\b", section), self.tools
        )
