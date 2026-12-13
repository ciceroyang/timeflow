"""timeflow clock: a stdio MCP server with one tool, current_time.

The agent can read wall-clock time from here but cannot change it. With
--start-epoch and --budget-s the reply also says how much of the run's budget
is left, so the tool is a fair "tool-level" control: the model is never more
than one call away from the exact remaining time.

Standard library only. Wire protocol: newline-delimited JSON-RPC 2.0 (MCP stdio).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone

SERVER_NAME = "timeflow_clock"
TOOL = {
    "name": "current_time",
    "description": "Return the current UTC time. With a budget, also return how many seconds of it have "
                   "elapsed and how many remain (negative when the budget is over).",
    "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
}


def reading(start: float | None, budget: float | None) -> dict:
    now = time.time()
    out = {"utc": datetime.fromtimestamp(now, timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")}
    if start is not None and budget is not None:
        out["elapsed_s"] = round(now - start, 1)
        out["remaining_s"] = round(budget - (now - start), 1)
    return out


def reply(msg: dict, start: float | None, budget: float | None) -> dict | None:
    method = msg.get("method")
    if "id" not in msg:  # a notification; nothing to answer
        return None
    rid = msg["id"]
    if method == "initialize":
        version = (msg.get("params") or {}).get("protocolVersion", "2025-06-18")
        return {"jsonrpc": "2.0", "id": rid, "result": {
            "protocolVersion": version, "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": SERVER_NAME, "version": "0.1.0"}}}
    if method == "ping":
        return {"jsonrpc": "2.0", "id": rid, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": rid, "result": {"tools": [TOOL]}}
    if method == "tools/call":
        params = msg.get("params") or {}
        if params.get("name") != TOOL["name"] or params.get("arguments") not in ({}, None):
            return {"jsonrpc": "2.0", "id": rid, "error": {
                "code": -32602, "message": "Only current_time with no arguments is available"}}
        return {"jsonrpc": "2.0", "id": rid, "result": {
            "content": [{"type": "text", "text": json.dumps(reading(start, budget))}], "isError": False}}
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": "Method not found"}}


def serve(stdin=None, stdout=None, start: float | None = None, budget: float | None = None) -> None:
    source = stdin or sys.stdin.buffer
    sink = stdout or sys.stdout.buffer
    for raw in source:
        raw = raw.strip()
        if not raw:
            continue
        try:
            out = reply(json.loads(raw), start, budget)
        except (UnicodeDecodeError, json.JSONDecodeError, AttributeError, TypeError):
            out = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
        if out is not None:
            sink.write((json.dumps(out) + "\n").encode("utf-8"))
            sink.flush()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--start-epoch", type=float, default=None, help="when the run started (unix seconds)")
    parser.add_argument("--budget-s", type=float, default=None, help="the run's requested duration in seconds")
    args = parser.parse_args(argv)
    serve(start=args.start_epoch, budget=args.budget_s)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
