"""Text expectations shared by the in-memory MCP client tests."""

from mcp_types import (
    BlobResourceContents,
    ContentBlock,
    TextContent,
    TextResourceContents,
)


def require_text(
    block: ContentBlock | TextResourceContents | BlobResourceContents,
) -> str:
    assert isinstance(block, (TextContent, TextResourceContents)), type(block)
    return block.text
