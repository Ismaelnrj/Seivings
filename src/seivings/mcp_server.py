"""MCP server so AI agents (Claude Code, Claude Desktop, other MCP clients)
can read screenshots and PDFs as text instead of images.

Install with `pip install "seivings[mcp]"`, then register the
`seivings-mcp` command with your client. Requires the MCP Python SDK 2.x.
"""

from __future__ import annotations

from pathlib import Path

try:
    from mcp.server.mcpserver import MCPServer
except ImportError as exc:  # pragma: no cover
    raise SystemExit(
        "seivings-mcp needs the MCP SDK 2.x: pip install \"seivings[mcp]\""
    ) from exc

from . import core

server = MCPServer(
    name="seivings",
    instructions=(
        "Before viewing an image, screenshot, scanned page or PDF from disk, call "
        "read_as_text on it. Use the returned text instead of the image when the "
        "verdict is use_text. Open the original only when the verdict is review or "
        "keep_original, or when you need visual details such as colors or layout."
    ),
)


@server.tool()
def read_as_text(path: str, mode: str = "auto") -> str:
    """Transform an image, screenshot, scanned document, PDF or .docx file into
    compact text or code that keeps the whole picture: layout, on/off states,
    chart data as Python, diagrams as Mermaid, tables as Markdown. Costs far
    fewer tokens than viewing the file as an image.

    Args:
        path: Absolute path to the file on this machine.
        mode: "auto" (default), "text" for prose and UI, or "code" to keep
            indentation for source code, terminals and tables.

    Returns a one line header with the estimated token savings, OCR confidence
    and a verdict (use_text, review or keep_original), followed by the text.
    """
    p = Path(path).expanduser()
    if not p.is_file():
        return f"[seivings] error: no such file: {path}"
    if p.suffix.lower() not in core.SUPPORTED:
        return f"[seivings] error: unsupported file type {p.suffix or '(none)'}"
    try:
        res = core.convert(p, mode=mode if mode in core.MODES else "auto")
    except Exception as exc:
        return f"[seivings] error: {exc}"
    header = "[seivings] " + res.summary().replace("\n  note:", " | note:")
    return f"{header}\n\n{res.text}"


def main() -> None:
    server.run("stdio")


if __name__ == "__main__":
    main()
