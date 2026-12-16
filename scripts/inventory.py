"""Refresh discovery tables from the local MCP registry without reading firm data."""

import asyncio
import json
from pathlib import Path

from mycase_mcp import server

README = Path(__file__).resolve().parents[1] / "README.md"


def replace_section(markdown, name, body):
    start = f"<!-- BEGIN {name} -->"
    end = f"<!-- END {name} -->"
    before, rest = markdown.split(start)
    _, after = rest.split(end)
    return f"{before}{start}\n\n{body}\n\n{end}{after}"


def markdown_table(rows):
    """Pad the inventory columns to match Prettier's Markdown tables."""
    widths = [max(map(len, column)) for column in zip(*rows, strict=True)]
    separator = ["-" * width for width in widths]
    lines = []
    for row in [rows[0], separator, *rows[1:]]:
        cells = (text.ljust(width) for text, width in zip(row, widths, strict=True))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


async def render(markdown):
    capabilities = json.loads(await server.capabilities_resource())
    tools = capabilities["tools"]
    counts = capabilities["counts"]
    templates = await server.mcp.list_resource_templates()
    summary = (
        f"**{len(tools)} live tools** ({counts['R']} read · {counts['W']} write · "
        f"{counts['D']} delete · {counts['U']} unavailable) · {counts['prompts']} prompts · "
        f"{counts['resources']} fixed resources · {len(templates)} schema template"
    )
    markdown = replace_section(markdown, "scope", summary)
    effects = {"R": "Read", "W": "Write", "D": "Delete"}
    rows = [("Tool", "Group", "Effect", "Purpose")]
    for t in await server.mcp.list_tools():
        entry = tools[t.name]
        group = entry["group"].replace("-", " ").capitalize()
        effect = effects[entry["class"]]
        if not t.description:
            raise ValueError(f"Missing description for tool {t.name}")
        purpose = t.description.removesuffix(
            " Later records are unreachable by this tool."
        )
        rows.append((f"`{t.name}`", group, effect, purpose))
    markdown = replace_section(markdown, "tools", markdown_table(rows))
    rows = [("Prompt", "Arguments", "Outcome")]
    for p in await server.mcp.list_prompts():
        args = ", ".join(f"`{name}`" for name in capabilities["prompts"][p.name])
        rows.append((f"`{p.name}`", args or "None", p.description or ""))
    markdown = replace_section(markdown, "prompts", markdown_table(rows))
    rows = [("Resource URI", "Format", "Contents")]
    for r in [*await server.mcp.list_resources(), *templates]:
        uri = r.uri if hasattr(r, "uri") else r.uri_template
        rows.append((f"`{uri}`", r.mime_type or "", r.description or ""))
    return replace_section(markdown, "resources", markdown_table(rows))


if __name__ == "__main__":
    README.write_text(
        asyncio.run(render(README.read_text(encoding="utf-8"))), encoding="utf-8"
    )
