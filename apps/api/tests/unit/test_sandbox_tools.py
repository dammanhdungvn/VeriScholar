"""Unit tests for ReAct Sandbox Workspace Actuator Tools."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
from api.agents.sandbox_tools import (
    SandboxWorkspace,
    get_openai_tool_definitions,
)


def test_read_file_and_line_ranges(tmp_path: Path):
    """Test reading full files and specific line ranges (1-indexed)."""
    workspace = SandboxWorkspace(workspace_dir=tmp_path)
    test_file = tmp_path / "document.tex"
    lines = [f"Line {i}: Content for line {i}" for i in range(1, 11)]
    test_file.write_text("\n".join(lines), encoding="utf-8")

    # Full read
    res_full = workspace.read_file("document.tex")
    assert res_full["success"] is True
    assert res_full["content"] == "\n".join(lines)
    assert res_full["total_lines"] == 10

    # Line range read (lines 3 through 5 inclusive)
    res_range = workspace.read_file("document.tex", start_line=3, end_line=5)
    assert res_range["success"] is True
    assert res_range["content"] == "\n".join(lines[2:5])
    assert res_range["start_line"] == 3
    assert res_range["end_line"] == 5

    # Single line read (line 1)
    res_single = workspace.read_file("document.tex", start_line=1, end_line=1)
    assert res_single["success"] is True
    assert res_single["content"] == lines[0]

    # Non-existent file
    res_missing = workspace.read_file("does_not_exist.tex")
    assert res_missing["success"] is False
    assert "not found" in res_missing["error"].lower()


def test_read_file_path_traversal_blocked(tmp_path: Path):
    """Test that path traversal attempts to escape workspace are blocked."""
    workspace = SandboxWorkspace(workspace_dir=tmp_path)

    # Relative ../ traversal
    res_rel = workspace.read_file("../outside.txt")
    assert res_rel["success"] is False
    assert "access denied" in res_rel["error"].lower() or "outside" in res_rel["error"].lower()

    # Deep traversal
    res_deep = workspace.read_file("../../etc/passwd")
    assert res_deep["success"] is False
    assert "access denied" in res_deep["error"].lower() or "outside" in res_deep["error"].lower()

    # Direct check of _resolve_safe_path
    with pytest.raises(PermissionError):
        workspace._resolve_safe_path("../outside.txt")


def test_write_file_and_create_subdirs(tmp_path: Path):
    """Test writing a file and automatically creating any missing parent subdirectories."""
    workspace = SandboxWorkspace(workspace_dir=tmp_path)
    content = "\\section{Introduction}\nDeep learning has revolutionized AI."

    res = workspace.write_file("sections/ch1/intro.tex", content)
    assert res["success"] is True

    written_path = tmp_path / "sections" / "ch1" / "intro.tex"
    assert written_path.exists()
    assert written_path.read_text(encoding="utf-8") == content


def test_write_file_path_traversal_blocked(tmp_path: Path):
    """Test that writing outside workspace boundaries is blocked."""
    workspace = SandboxWorkspace(workspace_dir=tmp_path)

    res = workspace.write_file("../escape.txt", "malicious payload")
    assert res["success"] is False
    assert "access denied" in res["error"].lower() or "outside" in res["error"].lower()

    escape_target = tmp_path.parent / "escape.txt"
    assert not escape_target.exists()


def test_edit_file_block_success(tmp_path: Path):
    """Test replacing an exact target block of text within a file."""
    workspace = SandboxWorkspace(workspace_dir=tmp_path)
    doc_path = tmp_path / "main.tex"
    doc_path.write_text(
        "\\begin{document}\n\\title{Old Title}\n\\maketitle\n\\end{document}",
        encoding="utf-8",
    )

    res = workspace.edit_file_block(
        path="main.tex",
        target_block="\\title{Old Title}",
        replacement_block="\\title{New Scholarly Title}",
    )
    assert res["success"] is True

    updated_content = doc_path.read_text(encoding="utf-8")
    assert "\\title{New Scholarly Title}" in updated_content
    assert "\\title{Old Title}" not in updated_content


def test_edit_file_block_target_not_found(tmp_path: Path):
    """Test that edit_file_block fails safely when target block does not exist."""
    workspace = SandboxWorkspace(workspace_dir=tmp_path)
    doc_path = tmp_path / "main.tex"
    doc_path.write_text("\\begin{document}\nOriginal\n\\end{document}", encoding="utf-8")

    res = workspace.edit_file_block(
        path="main.tex",
        target_block="This block does not exist in the file",
        replacement_block="Replacement",
    )
    assert res["success"] is False
    assert "not found" in res["error"].lower()

    # Content remains unchanged
    assert doc_path.read_text(encoding="utf-8") == "\\begin{document}\nOriginal\n\\end{document}"


def test_list_directory(tmp_path: Path):
    """Test listing directory contents with file types and names."""
    workspace = SandboxWorkspace(workspace_dir=tmp_path)

    (tmp_path / "main.tex").write_text("\\documentclass{article}", encoding="utf-8")
    (tmp_path / "references.bib").write_text("@article{test,}", encoding="utf-8")
    sub = tmp_path / "figures"
    sub.mkdir()
    (sub / "diagram.png").write_bytes(b"dummy image")

    # List root
    res_root = workspace.list_directory(".")
    assert res_root["success"] is True
    entry_names = [e["name"] for e in res_root["entries"]]
    assert "main.tex" in entry_names
    assert "references.bib" in entry_names
    assert "figures" in entry_names

    # Check figure directory listing
    res_sub = workspace.list_directory("figures")
    assert res_sub["success"] is True
    assert any(e["name"] == "diagram.png" for e in res_sub["entries"])


@pytest.mark.asyncio
async def test_run_latex_compiler(tmp_path: Path):
    """Test running LaTeX compiler with mock compiler and inspecting log output."""
    mock_compiler = MagicMock()
    mock_compiler.compile = AsyncMock(
        return_value={
            "success": True,
            "pdf_path": "/tmp/output.pdf",
            "synctex_path": "/tmp/output.synctex.gz",
            "log_path": "/tmp/output.log",
            "logs": "Output written on output.pdf (1 page, 12345 bytes).\nTranscript written on output.log.",
            "diagnostics": [],
            "errors": [],
        }
    )

    (tmp_path / "main.tex").write_text(
        "\\documentclass{article}\n\\begin{document}\nHi\n\\end{document}",
        encoding="utf-8",
    )
    workspace = SandboxWorkspace(workspace_dir=tmp_path, compiler=mock_compiler)

    result = await workspace.run_latex_compiler(engine="pdflatex", synctex=True)
    assert result["success"] is True
    assert mock_compiler.compile.called
    assert "Output written on output.pdf" in workspace.last_compiler_log


def test_inspect_compiler_log_filtering(tmp_path: Path):
    """Test inspecting compiler logs with 'all', 'errors_only', and 'warnings' filters."""
    workspace = SandboxWorkspace(workspace_dir=tmp_path)

    raw_log = """
This is pdfTeX, Version 3.141592653-2.6-1.40.24 (TeX Live 2022)
(./main.tex
LaTeX2e <2021-11-15> patch level 1
! Undefined control sequence.
l.15 \\unknowncommand
               {argument}
LaTeX Warning: Reference `sec:intro' on page 1 undefined on input line 25.
Output written on main.pdf (1 page, 12345 bytes).
Transcript written on main.log.
"""
    workspace.last_compiler_log = raw_log

    # Filter 'all'
    all_res = workspace.inspect_compiler_log(filter="all")
    assert all_res["success"] is True
    assert len(all_res["diagnostics"]) >= 2
    assert all_res["total_errors"] >= 1
    assert all_res["total_warnings"] >= 1

    # Filter 'errors_only'
    err_res = workspace.inspect_compiler_log(filter="errors_only")
    assert err_res["success"] is True
    assert all(d["severity"] == "error" for d in err_res["diagnostics"])
    assert len(err_res["diagnostics"]) >= 1

    # Filter 'warnings'
    warn_res = workspace.inspect_compiler_log(filter="warnings")
    assert warn_res["success"] is True
    assert all(d["severity"] == "warning" for d in warn_res["diagnostics"])
    assert len(warn_res["diagnostics"]) >= 1


def test_search_bibtex_keys(tmp_path: Path):
    """Test extracting and filtering citation keys from references.bib."""
    workspace = SandboxWorkspace(workspace_dir=tmp_path)

    bib_content = """
@article{vaswani2017attention,
  title={Attention is all you need},
  author={Vaswani, Ashish and others},
  journal={NeurIPS},
  year={2017}
}

@book{knuth1984texbook,
  title={The TeXbook},
  author={Knuth, Donald E},
  year={1984}
}

@inproceedings{goodfellow2014generative,
  title={Generative adversarial nets},
  author={Goodfellow, Ian and others},
  booktitle={NeurIPS},
  year={2014}
}
"""
    (tmp_path / "references.bib").write_text(bib_content, encoding="utf-8")

    # Search all
    all_keys = workspace.search_bibtex_keys()
    assert all_keys["success"] is True
    assert set(all_keys["keys"]) == {
        "vaswani2017attention",
        "knuth1984texbook",
        "goodfellow2014generative",
    }
    assert all_keys["count"] == 3

    # Search specific query
    filtered = workspace.search_bibtex_keys(query="attention")
    assert filtered["success"] is True
    assert "vaswani2017attention" in filtered["keys"]
    assert "knuth1984texbook" not in filtered["keys"]

    # Search non-matching query
    none_match = workspace.search_bibtex_keys(query="nonexistent_key_xyz")
    assert none_match["success"] is True
    assert len(none_match["keys"]) == 0


@pytest.mark.asyncio
async def test_query_library_evidence(tmp_path: Path):
    """Test querying library evidence callback."""

    # With custom callback
    async def custom_retriever(query: str):
        return [
            {
                "claim": f"Evidence for {query}",
                "source_title": "Transformer Foundations",
                "bibtex_key": "vaswani2017attention",
            }
        ]

    workspace = SandboxWorkspace(workspace_dir=tmp_path, evidence_retriever=custom_retriever)
    res = await workspace.query_library_evidence("self-attention mechanism")
    assert res["success"] is True
    assert len(res["evidence"]) == 1
    assert "self-attention mechanism" in res["evidence"][0]["claim"]

    # Without retriever configured
    no_retriever_workspace = SandboxWorkspace(workspace_dir=tmp_path)
    res_none = await no_retriever_workspace.query_library_evidence("query")
    assert res_none["success"] is True
    assert res_none["evidence"] == []


def test_get_openai_tool_definitions():
    """Verify tool definitions conform to flat Responses API schema and nested Chat Completions schema."""
    # 1. Flat schema (OpenAI Responses API)
    flat_tools = get_openai_tool_definitions(flat=True)
    assert isinstance(flat_tools, list)
    assert len(flat_tools) == 16

    expected_names = {
        "read_file",
        "write_file",
        "edit_file_block",
        "list_directory",
        "run_latex_compiler",
        "inspect_compiler_log",
        "search_bibtex_keys",
        "query_library_evidence",
        "search_arxiv_live",
        "run_sandbox_command",
        "find_files",
        "grep_search",
        "delete_file",
        "create_directory",
        "move_entry",
        "delete_entry",
    }

    discovered_flat_names = set()
    for tool in flat_tools:
        assert tool["type"] == "function"
        assert "name" in tool
        assert "description" in tool
        assert "parameters" in tool
        assert tool["parameters"]["type"] == "object"
        assert "properties" in tool["parameters"]
        discovered_flat_names.add(tool["name"])

    assert discovered_flat_names == expected_names

    # 2. Nested schema (OpenAI Chat Completions fallback)
    nested_tools = get_openai_tool_definitions(flat=False)
    assert isinstance(nested_tools, list)
    assert len(nested_tools) == 16

    discovered_nested_names = set()
    for tool in nested_tools:
        assert tool["type"] == "function"
        fn = tool["function"]
        assert "name" in fn
        assert "description" in fn
        assert "parameters" in fn
        assert fn["parameters"]["type"] == "object"
        assert "properties" in fn["parameters"]
        discovered_nested_names.add(fn["name"])

    assert discovered_nested_names == expected_names
    assert SandboxWorkspace.get_responses_tool_definitions() == flat_tools
    assert SandboxWorkspace.get_chat_completions_tool_definitions() == nested_tools


@pytest.mark.asyncio
async def test_execute_tool_dispatch(tmp_path: Path):
    """Test unified execute_tool dispatch for both sync and async tools."""
    workspace = SandboxWorkspace(workspace_dir=tmp_path)

    # 1. Dispatch write_file
    res_write = await workspace.execute_tool(
        "write_file", {"path": "sample.tex", "content": "Hello World"}
    )
    assert res_write["success"] is True
    assert (tmp_path / "sample.tex").read_text() == "Hello World"

    # 2. Dispatch read_file
    res_read = await workspace.execute_tool("read_file", {"path": "sample.tex"})
    assert res_read["success"] is True
    assert res_read["content"] == "Hello World"

    # 3. Dispatch edit_file_block
    res_edit = await workspace.execute_tool(
        "edit_file_block",
        {
            "path": "sample.tex",
            "target_block": "World",
            "replacement_block": "VeriScholar",
        },
    )
    assert res_edit["success"] is True
    assert (tmp_path / "sample.tex").read_text() == "Hello VeriScholar"

    # 4. Dispatch unknown tool
    res_unknown = await workspace.execute_tool("nonexistent_tool", {})
    assert res_unknown["success"] is False
    assert "unknown tool" in res_unknown["error"].lower()
