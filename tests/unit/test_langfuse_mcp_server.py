from __future__ import annotations

import io
import json
import os
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

# Ensure scripts dir is on sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "scripts"))
import langfuse_mcp_server


def test_resolve_credentials_from_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-lf-test-123")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-lf-test-456")
    monkeypatch.setenv("LANGFUSE_BASE_URL", "https://cloud.langfuse.com")

    endpoint, auth_header = langfuse_mcp_server.resolve_credentials()
    assert endpoint == "https://cloud.langfuse.com/api/public/mcp"
    assert auth_header.startswith("Basic ")
    # Decode base64
    import base64
    decoded = base64.b64decode(auth_header.split(" ")[1]).decode("utf-8")
    assert decoded == "pk-lf-test-123:sk-lf-test-456"


def test_forward_request_success():
    bridge = langfuse_mcp_server.LangfuseMcpBridge(
        endpoint="https://test.langfuse.com/api/public/mcp",
        auth_header="Basic dGVzdDp0ZXN0",
    )

    mock_resp = MagicMock()
    mock_resp.headers = {"Content-Type": "application/json", "Mcp-Session-Id": "sess-123"}
    mock_resp.read.return_value = json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"ok": True}}).encode("utf-8")
    mock_resp.__enter__.return_value = mock_resp

    with patch("urllib.request.urlopen", return_value=mock_resp) as mock_urlopen:
        result = bridge.forward_request({"jsonrpc": "2.0", "id": 1, "method": "test"})
        assert result == {"jsonrpc": "2.0", "id": 1, "result": {"ok": True}}
        assert bridge.session_id == "sess-123"


def test_forward_request_sse_stream():
    bridge = langfuse_mcp_server.LangfuseMcpBridge(
        endpoint="https://test.langfuse.com/api/public/mcp",
        auth_header="Basic dGVzdDp0ZXN0",
    )

    mock_resp = MagicMock()
    mock_resp.headers = {"Content-Type": "text/event-stream"}
    mock_resp.read.return_value = b"event: message\ndata: {\"jsonrpc\": \"2.0\", \"id\": 2, \"result\": {\"tools\": []}}\n\n"
    mock_resp.__enter__.return_value = mock_resp

    with patch("urllib.request.urlopen", return_value=mock_resp):
        result = bridge.forward_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        assert result == {"jsonrpc": "2.0", "id": 2, "result": {"tools": []}}
