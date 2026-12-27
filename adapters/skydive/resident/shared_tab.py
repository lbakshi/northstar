"""Codex MCP for the one shared Skydive viewer. No URL or shell input."""

import base64
import json
import socket
from mcp.types import ToolAnnotations
from pathlib import Path
from mcp.server.fastmcp import FastMCP, Image

app = FastMCP("Northstar")


def request(**op):
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(15)
        client.connect(str(Path.home() / "astra-resident/view.sock"))
        client.sendall(json.dumps(op).encode())
        result = json.load(client.makefile("rb"))
    return [
        result["text"],
        Image(data=base64.b64decode(result["image"]), format="jpeg"),
    ]


@app.tool(
    annotations=ToolAnnotations(
        readOnlyHint=True, destructiveHint=False, openWorldHint=False
    )
)
def observe():
    """See the shared 1200x820 Skydive tab. Verify timestamps before interpreting telemetry."""
    return request(action="observe")


@app.tool()
def click(x: int, y: int):
    """Click the shared Skydive observer tab in screenshot pixels. Spectators see the result."""
    return request(action="click", x=x, y=y)


if __name__ == "__main__":
    app.run()
