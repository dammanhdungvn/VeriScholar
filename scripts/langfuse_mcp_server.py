#!/usr/bin/env python3
"""Langfuse MCP Server Bridge for Antigravity CLI and Local Project.

This script acts as a Model Context Protocol (MCP) stdio server that connects
to the authenticated Langfuse MCP endpoint (https://cloud.langfuse.com or self-hosted).
It automatically discovers project credentials from environment variables or .env files.
"""

from __future__ import annotations

import base64
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


def load_env_file(filepath: Path) -> None:
    """Load simple KEY=VALUE pairs from a .env file into os.environ if not already set."""
    if not filepath.is_file():
        return
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k = k.strip()
                v = v.strip().strip("'\"")
                if k not in os.environ and v:
                    os.environ[k] = v
    except Exception as e:
        sys.stderr.write(f"[Langfuse MCP] Error reading {filepath}: {e}\n")


def resolve_credentials() -> tuple[str, str]:
    """Find Langfuse API keys and base URL, returning (endpoint_url, auth_header)."""
    # 1. Search for .env files in likely workspace locations
    curr = Path(__file__).resolve().parent
    candidates = [
        curr / ".env",
        curr.parent / ".env",
        curr.parent / "apps" / "api" / ".env",
        Path.cwd() / ".env",
        Path.cwd() / "apps" / "api" / ".env",
    ]
    for candidate in candidates:
        load_env_file(candidate)

    public_key = os.getenv("LANGFUSE_PUBLIC_KEY", "").strip()
    secret_key = os.getenv("LANGFUSE_SECRET_KEY", "").strip()
    base_url = (
        os.getenv("LANGFUSE_BASE_URL")
        or os.getenv("LANGFUSE_HOST")
        or "https://jp.cloud.langfuse.com"
    ).rstrip("/")

    if not public_key or not secret_key:
        sys.stderr.write(
            "[Langfuse MCP] Warning: LANGFUSE_PUBLIC_KEY or LANGFUSE_SECRET_KEY missing. "
            "Please configure in .env or environment variables.\n"
        )

    # Calculate Basic Auth token
    raw_token = f"{public_key}:{secret_key}"
    b64_token = base64.b64encode(raw_token.encode("utf-8")).decode("utf-8")
    auth_header = f"Basic {b64_token}"

    endpoint = f"{base_url}/api/public/mcp"
    return endpoint, auth_header


class LangfuseMcpBridge:
    def __init__(self, endpoint: str, auth_header: str) -> None:
        self.endpoint = endpoint
        self.auth_header = auth_header
        self.session_id: str | None = None

    def forward_request(self, payload: dict[str, Any]) -> dict[str, Any] | None:
        """Forward a JSON-RPC payload to Langfuse MCP endpoint and return the parsed response."""
        data = json.dumps(payload).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "Authorization": self.auth_header,
        }
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id

        req = urllib.request.Request(self.endpoint, data=data, headers=headers, method="POST")

        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                # Capture Mcp-Session-Id header if returned
                resp_session_id = resp.headers.get("Mcp-Session-Id")
                if resp_session_id:
                    self.session_id = resp_session_id

                body = resp.read().decode("utf-8").strip()
                if not body:
                    return None

                # Handle text/event-stream SSE or direct application/json
                content_type = resp.headers.get("Content-Type", "")
                if "text/event-stream" in content_type:
                    # Parse SSE data line
                    for line in body.splitlines():
                        if line.startswith("data:"):
                            return json.loads(line[5:].strip())
                    return None

                return json.loads(body)

        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8")
            sys.stderr.write(f"[Langfuse MCP HTTP Error {e.code}] {err_body}\n")
            try:
                return json.loads(err_body)
            except Exception:
                return {
                    "jsonrpc": "2.0",
                    "id": payload.get("id"),
                    "error": {
                        "code": -32000,
                        "message": f"Langfuse server HTTP error {e.code}: {e.reason}",
                    },
                }
        except Exception as e:
            sys.stderr.write(f"[Langfuse MCP Error] {e}\n")
            return {
                "jsonrpc": "2.0",
                "id": payload.get("id"),
                "error": {"code": -32603, "message": f"Bridge internal error: {e}"},
            }

    def run(self) -> None:
        """Run stdio JSON-RPC loop handling newline-delimited or Content-Length framing."""
        sys.stderr.write(f"[Langfuse MCP] Starting bridge to {self.endpoint}\n")
        sys.stderr.flush()

        while True:
            line = sys.stdin.readline()
            if not line:
                break

            line_str = line.strip()
            if not line_str:
                continue

            content: str = ""
            # Handle Content-Length header framing if client uses LSP style
            if line_str.lower().startswith("content-length:"):
                try:
                    length = int(line_str.split(":", 1)[1].strip())
                    # Consume following blank line(s)
                    while True:
                        blank = sys.stdin.readline()
                        if blank in ("\r\n", "\n", ""):
                            break
                    content = sys.stdin.read(length)
                except Exception as e:
                    sys.stderr.write(f"[Langfuse MCP] Error parsing Content-Length: {e}\n")
                    continue
            else:
                content = line_str

            try:
                msg = json.loads(content)
            except json.JSONDecodeError as e:
                sys.stderr.write(f"[Langfuse MCP] Invalid JSON: {e}\n")
                continue

            # Notifications (e.g. "notifications/initialized") don't have an id and don't expect responses
            is_notification = "id" not in msg
            resp = self.forward_request(msg)

            if resp is not None and not is_notification:
                out = json.dumps(resp)
                sys.stdout.write(out + "\n")
                sys.stdout.flush()


def main() -> None:
    endpoint, auth_header = resolve_credentials()
    bridge = LangfuseMcpBridge(endpoint, auth_header)
    bridge.run()


if __name__ == "__main__":
    main()
