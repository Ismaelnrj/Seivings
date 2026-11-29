import asyncio

import pytest

pytest.importorskip("mcp.server.mcpserver")

from mcp import Client  # noqa: E402

from seivings.mcp_server import server  # noqa: E402

from pdfgen import make_pdf  # noqa: E402


def _call(name, args):
    async def go():
        async with Client(server) as client:
            tools = await client.list_tools()
            result = await client.call_tool(name, args)
            return tools, result
    return asyncio.run(go())


def _text(result) -> str:
    return "".join(getattr(block, "text", "") for block in result.content)


def test_tool_is_listed_and_converts(tmp_path):
    pdf = make_pdf(tmp_path / "m.pdf", ["MCP says hello"])
    tools, result = _call("read_as_text", {"path": str(pdf)})
    assert "read_as_text" in [t.name for t in tools.tools]
    text = _text(result)
    assert text.startswith("[seivings] m.pdf")
    assert "verdict: use_text" in text
    assert text.endswith("MCP says hello")


def test_tool_refuses_other_files(tmp_path):
    secret = tmp_path / "id_rsa"
    secret.write_text("PRIVATE")
    _, result = _call("read_as_text", {"path": str(secret)})
    assert "unsupported file type" in _text(result)
    assert "PRIVATE" not in _text(result)
