"""Codex MCP for the one shared Skydive viewer. No URL or shell input."""

import base64
import json
import socket
from lab import experiment
from mcp.types import ToolAnnotations
from pathlib import Path
from mcp.server.fastmcp import FastMCP, Image

app = FastMCP("Northstar")
app.tool()(experiment)


def request(**op):
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(15)
        client.connect(str(Path.home() / "astra-resident/view.sock"))
        client.sendall(json.dumps(op).encode())
        result = json.load(client.makefile("rb"))
    image = base64.b64decode(result["image"])
    if op["action"] == "observe":
        frames = Path.home() / "astra-resident/frames"
        frames.mkdir(mode=0o700,exist_ok=True)
        for suffix, data in [("jpg",image), ("txt",result["text"].encode())]:
            temp = frames / ("new."+suffix)
            temp.write_bytes(data)
            temp.replace(frames / ("latest."+suffix))
    return [
        result["text"],
        Image(data=image, format="jpeg"),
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
    """Click the shared Skydive tab. Pilot buttons can move real hardware in screenshot pixels. Spectators see the result."""
    return request(action="click", x=x, y=y)


@app.tool()
def draft(rows: list[list[int]]):
    """Paste a Sequence draft in the shared UI without sending it. Six signed count offsets per row."""
    return request(action="draft", rows=rows)


if __name__ == "__main__":
    app.run()
