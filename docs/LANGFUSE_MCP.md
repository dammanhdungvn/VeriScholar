# Langfuse MCP Server for Antigravity CLI

This project integrates a native [Model Context Protocol (MCP)](https://modelcontextprotocol.io) server for **Langfuse**, allowing Antigravity CLI (`agy`) and AI agents to directly interact with Langfuse traces, prompts, datasets, scores, and evaluation metrics.

---

## 1. Architecture Overview

```mermaid
flowchart LR
    Antigravity["Antigravity CLI (Language Server)"]
    Bridge["scripts/langfuse_mcp_server.py (stdio JSON-RPC)"]
    Cloud["Langfuse Cloud API (https://jp.cloud.langfuse.com/api/public/mcp)"]

    Antigravity <-->|stdio JSON-RPC| Bridge
    Bridge <-->|Streamable HTTP + Basic Auth| Cloud
```

The server runs as a local lightweight Python stdio bridge (`scripts/langfuse_mcp_server.py`) using only standard libraries (`urllib`, `json`, `base64`). It handles:
- Authentication via HTTP Basic Auth header (`LANGFUSE_PUBLIC_KEY` & `LANGFUSE_SECRET_KEY`).
- Automatic resolution of credentials from `.env` files or environment variables.
- Required MCP Streamable HTTP headers (`Accept: application/json, text/event-stream`).
- Session tracking (`Mcp-Session-Id`).
- Bidirectional framing (stdio JSON-RPC $\leftrightarrow$ HTTP/SSE).

---

## 2. Configuration

### Project Configuration (`.agents/mcp_config.json`)
The server is declared in the project repository at `.agents/mcp_config.json`:

```json
{
  "mcpServers": {
    "langfuse": {
      "command": "python3",
      "args": ["scripts/langfuse_mcp_server.py"],
      "env": {
        "PYTHONUNBUFFERED": "1"
      }
    }
  }
}
```

### Global Configuration (`~/.gemini/config/mcp_config.json`)
For machine-wide access across all workspaces:

```json
{
  "mcpServers": {
    "langfuse": {
      "command": "python3",
      "args": ["/home/dammanhdungvn/Downloads/Workspace/VeriScholar/scripts/langfuse_mcp_server.py"],
      "env": {
        "PYTHONUNBUFFERED": "1"
      }
    }
  }
}
```

---

## 3. Environment Variables

Set in `.env` or in shell environment:

```bash
LANGFUSE_PUBLIC_KEY=pk-lf-...
LANGFUSE_SECRET_KEY=sk-lf-...
LANGFUSE_BASE_URL=https://jp.cloud.langfuse.com
```

---

## 4. Key MCP Tools Provided

Once connected, the Langfuse MCP server provides 95+ programmatic tools:

| Category | Available Tools |
| :--- | :--- |
| **Prompts** | `getPrompt`, `listPrompts`, `createTextPrompt`, `createChatPrompt`, `promotePrompt` |
| **Traces & Observations** | `listTraces`, `getTrace`, `listObservations`, `getObservation` |
| **Scores & Evaluations** | `createScore`, `listScores`, `deleteScore` |
| **Datasets** | `listDatasets`, `getDataset`, `createDatasetItem`, `listDatasetRuns` |
| **Metrics & Analytics** | `getDailyMetrics`, `listDashboards`, `getDashboard` |

---

## 5. Testing & Verification

Run the test suite to verify bridge functionality:

```bash
uv run pytest tests/unit/test_langfuse_mcp_server.py
```
