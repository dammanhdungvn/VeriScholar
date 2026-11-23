"""Tests for expanded SandboxWorkspace coding tools, hardened shell execution, and multi-file compilation."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from api.agents.sandbox_tools import (
    SandboxWorkspace,
    get_chat_completions_tool_definitions,
    get_openai_tool_definitions,
    get_responses_tool_definitions,
)


def test_write_file_action_and_lines(tmp_path: Path) -> None:
    """Test write_file returns action='created' on first write and 'edited' on overwrite."""
    workspace = SandboxWorkspace(workspace_dir=tmp_path)
    file_rel = "chapters/ch1.tex"
    content_initial = "\\section{Intro}\nFirst draft.\nMore lines."

    res_first = workspace.write_file(file_rel, content_initial)
    assert res_first["success"] is True
    assert res_first["path"] == file_rel
    assert res_first["action"] == "created"
    assert res_first["total_lines"] == 3
    assert res_first["bytes_written"] == len(content_initial.encode("utf-8"))

    content_updated = "\\section{Intro}\nUpdated line 1.\nLine 2.\nLine 3.\nLine 4."
    res_second = workspace.write_file(file_rel, content_updated)
    assert res_second["success"] is True
    assert res_second["path"] == file_rel
    assert res_second["action"] == "edited"
    assert res_second["total_lines"] == 5


def test_read_file_line_metadata(tmp_path: Path) -> None:
    """Test read_file returns start_line, end_line, and total_lines."""
    workspace = SandboxWorkspace(workspace_dir=tmp_path)
    test_file = tmp_path / "doc.tex"
    lines = [f"Line {i}" for i in range(1, 11)]
    test_file.write_text("\n".join(lines), encoding="utf-8")

    # Full read
    res_full = workspace.read_file("doc.tex")
    assert res_full["success"] is True
    assert res_full["total_lines"] == 10
    assert res_full["start_line"] == 1
    assert res_full["end_line"] == 10
    assert res_full["content"] == "\n".join(lines)

    # Sliced read
    res_slice = workspace.read_file("doc.tex", start_line=3, end_line=6)
    assert res_slice["success"] is True
    assert res_slice["total_lines"] == 10
    assert res_slice["start_line"] == 3
    assert res_slice["end_line"] == 6
    assert res_slice["content"] == "\n".join(lines[2:6])


def test_edit_file_block_line_numbers(tmp_path: Path) -> None:
    """Test edit_file_block returns exact start_line and end_line for replacements."""
    workspace = SandboxWorkspace(workspace_dir=tmp_path)
    doc_path = tmp_path / "main.tex"
    lines = [
        "\\documentclass{article}",
        "\\title{Old Title}",
        "\\author{John Doe}",
        "\\begin{document}",
        "\\maketitle",
        "\\section{Intro}",
        "Some text here.",
        "More text here.",
        "\\end{document}",
    ]
    doc_path.write_text("\n".join(lines), encoding="utf-8")

    # Replace 1 line at line 2
    res_title = workspace.edit_file_block(
        path="main.tex",
        target_block="\\title{Old Title}",
        replacement_block="\\title{Unified Reasoning IDE}",
    )
    assert res_title["success"] is True
    assert res_title["start_line"] == 2
    assert res_title["end_line"] == 2
    assert "successfully replaced" in res_title["message"].lower()

    # Replace multi-line block (lines 6-8: 3 lines replaced by 4 lines)
    target_block = "\\section{Intro}\nSome text here.\nMore text here."
    replacement_block = "\\section{Introduction}\nParagraph 1.\nParagraph 2.\nParagraph 3."
    res_multi = workspace.edit_file_block(
        path="main.tex",
        target_block=target_block,
        replacement_block=replacement_block,
    )
    assert res_multi["success"] is True
    assert res_multi["start_line"] == 6
    assert res_multi["end_line"] == 9  # 6, 7, 8, 9 (4 lines)

    # Failure case
    res_fail = workspace.edit_file_block(
        path="main.tex",
        target_block="NonExistentBlock",
        replacement_block="Replacement",
    )
    assert res_fail["success"] is False
    assert "not found" in res_fail["error"].lower()


def test_delete_file_safety(tmp_path: Path) -> None:
    """Test delete_file deletes non-root files and protects main.tex and sandbox bounds."""
    workspace = SandboxWorkspace(workspace_dir=tmp_path)
    (tmp_path / "main.tex").write_text("\\documentclass{article}", encoding="utf-8")
    sub_file = tmp_path / "chapters" / "scratch.tex"
    sub_file.parent.mkdir(parents=True, exist_ok=True)
    sub_file.write_text("temporary scratch", encoding="utf-8")

    # 1. Delete custom file succeeds
    res_del = workspace.delete_file("chapters/scratch.tex")
    assert res_del["success"] is True
    assert not sub_file.exists()

    # 2. Refuses main.tex deletion
    res_main = workspace.delete_file("main.tex")
    assert res_main["success"] is False
    assert "main.tex" in res_main["error"].lower()
    assert (tmp_path / "main.tex").exists()

    # 3. Refuses traversal escape
    res_escape = workspace.delete_file("../outside.txt")
    assert res_escape["success"] is False

    # 4. Refuses directory deletion
    (tmp_path / "chapters" / "nested").mkdir(parents=True, exist_ok=True)
    res_dir = workspace.delete_file("chapters/nested")
    assert res_dir["success"] is False
    assert "directory" in res_dir["error"].lower()

    # 5. Non-existent file
    res_missing = workspace.delete_file("chapters/non_existent.tex")
    assert res_missing["success"] is False
    assert "not found" in res_missing["error"].lower()


def test_find_files_nested_glob(tmp_path: Path) -> None:
    """Test find_files discovers files matching glob patterns across subdirectories."""
    workspace = SandboxWorkspace(workspace_dir=tmp_path)
    (tmp_path / "main.tex").write_text("% main", encoding="utf-8")
    (tmp_path / "chapters").mkdir(parents=True, exist_ok=True)
    (tmp_path / "chapters" / "intro.tex").write_text("% intro", encoding="utf-8")
    (tmp_path / "chapters" / "deep").mkdir(parents=True, exist_ok=True)
    (tmp_path / "chapters" / "deep" / "method.tex").write_text("% method", encoding="utf-8")
    (tmp_path / "config").mkdir(parents=True, exist_ok=True)
    (tmp_path / "config" / "style.sty").write_text("% style", encoding="utf-8")
    (tmp_path / "references.bib").write_text("@article{}", encoding="utf-8")

    # 1. Glob *.tex
    res_tex = workspace.find_files("*.tex")
    assert res_tex["success"] is True
    paths = [m["path"] for m in res_tex["matches"]]
    assert "main.tex" in paths
    assert "chapters/intro.tex" in paths
    assert "chapters/deep/method.tex" in paths
    assert "config/style.sty" not in paths
    assert "references.bib" not in paths
    assert all("name" in m and "size" in m for m in res_tex["matches"])

    # 2. Glob in subdirectory
    res_sub = workspace.find_files("*.tex", directory="chapters")
    assert res_sub["success"] is True
    sub_paths = [m["path"] for m in res_sub["matches"]]
    assert "chapters/intro.tex" in sub_paths
    assert "chapters/deep/method.tex" in sub_paths
    assert "main.tex" not in sub_paths

    # 3. Path traversal blocked
    res_bad = workspace.find_files("*.tex", directory="../")
    assert res_bad["success"] is False


def test_find_files_ignores_vcs_and_build_dirs_while_allowing_root_dotfiles(tmp_path: Path) -> None:
    """Test find_files ignores VCS, build/cache directories, and hidden directories, but allows root dotfiles."""
    workspace = SandboxWorkspace(workspace_dir=tmp_path)
    (tmp_path / "main.tex").write_text("% main", encoding="utf-8")
    (tmp_path / ".latexmkrc").write_text("$pdf_mode = 1;\n", encoding="utf-8")
    (tmp_path / "chapters").mkdir(parents=True, exist_ok=True)
    (tmp_path / "chapters" / "intro.tex").write_text("% intro", encoding="utf-8")

    # Ignored directories
    (tmp_path / ".git").mkdir(parents=True, exist_ok=True)
    (tmp_path / ".git" / "config").write_text("git config", encoding="utf-8")
    (tmp_path / ".texmf-var").mkdir(parents=True, exist_ok=True)
    (tmp_path / ".texmf-var" / "ls-R").write_text("ls-R", encoding="utf-8")
    (tmp_path / "output").mkdir(parents=True, exist_ok=True)
    (tmp_path / "output" / "main.pdf").write_bytes(b"%PDF-1.5")
    (tmp_path / "cache").mkdir(parents=True, exist_ok=True)
    (tmp_path / "cache" / "cache.bin").write_bytes(b"\x00\x01\x02")
    (tmp_path / ".hidden").mkdir(parents=True, exist_ok=True)
    (tmp_path / ".hidden" / "secret.tex").write_text("% secret", encoding="utf-8")

    res = workspace.find_files("*")
    assert res["success"] is True
    paths = [m["path"] for m in res["matches"]]

    # Root dotfiles and regular files must be included
    assert ".latexmkrc" in paths
    assert "main.tex" in paths
    assert "chapters/intro.tex" in paths

    # VCS, build/cache, and hidden subdirectories must be excluded
    assert not any(p.startswith(".git") for p in paths)
    assert not any(p.startswith(".texmf-var") for p in paths)
    assert not any(p.startswith("output") for p in paths)
    assert not any(p.startswith("cache") for p in paths)
    assert not any(p.startswith(".hidden") for p in paths)


def test_grep_search_options_and_binary_skip(tmp_path: Path) -> None:
    """Test grep_search finds line numbers, matches regex/case options, and skips binaries."""
    workspace = SandboxWorkspace(workspace_dir=tmp_path)
    (tmp_path / "main.tex").write_text(
        "\\documentclass{article}\n% Introduction to VeriScholar\n\\begin{document}\nHello\n\\end{document}",
        encoding="utf-8",
    )
    (tmp_path / "chapters").mkdir(parents=True, exist_ok=True)
    (tmp_path / "chapters" / "intro.tex").write_text(
        "\\section{Intro}\nverischolar is an agentic platform.\nFinal line.\n",
        encoding="utf-8",
    )
    # Add a binary file containing the target string
    (tmp_path / "figures").mkdir(parents=True, exist_ok=True)
    binary_data = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00VeriScholar\xff\xfe"
    (tmp_path / "figures" / "image.png").write_bytes(binary_data)

    # 1. Case-insensitive text search (default)
    res_ci = workspace.grep_search("verischolar")
    assert res_ci["success"] is True
    matched_files = {m["file"] for m in res_ci["matches"]}
    assert "main.tex" in matched_files
    assert "chapters/intro.tex" in matched_files
    # Binary file must be skipped
    assert "figures/image.png" not in matched_files

    # Check line numbers and previews
    intro_match = next(m for m in res_ci["matches"] if m["file"] == "chapters/intro.tex")
    assert intro_match["line"] == 2
    assert "verischolar is an agentic platform" in intro_match["preview"]

    # 2. Case-sensitive text search
    res_cs = workspace.grep_search("VeriScholar", case_sensitive=True)
    assert res_cs["success"] is True
    cs_files = {m["file"] for m in res_cs["matches"]}
    assert "main.tex" in cs_files
    assert "chapters/intro.tex" not in cs_files

    # 3. Regex search
    res_re = workspace.grep_search(r"agentic\s+\w+", is_regex=True)
    assert res_re["success"] is True
    assert len(res_re["matches"]) == 1
    assert res_re["matches"][0]["file"] == "chapters/intro.tex"
    assert res_re["matches"][0]["line"] == 2

    # 4. Invalid regex handled gracefully
    res_invalid = workspace.grep_search("[invalid", is_regex=True)
    assert res_invalid["success"] is False
    assert (
        "regex" in res_invalid["error"].lower()
        or "regular expression" in res_invalid["error"].lower()
    )


@pytest.mark.asyncio
async def test_run_sandbox_command_execution_and_file_diff(tmp_path: Path) -> None:
    """Test run_sandbox_command runs in workspace_dir and tracks created, updated, and deleted files."""
    workspace = SandboxWorkspace(workspace_dir=tmp_path)

    # 1. Command creating a file
    cmd_create = (
        'python3 -c "'
        "import pathlib; "
        "p = pathlib.Path('chapters/generated.tex'); "
        "p.parent.mkdir(parents=True, exist_ok=True); "
        "p.write_text('\\\\section{Generated}\\\\nContent\\\\n')\""
    )
    res_create = await workspace.run_sandbox_command(
        command=cmd_create, description="Generate chapter"
    )
    assert res_create["success"] is True
    assert res_create["exit_code"] == 0
    assert res_create["duration_ms"] >= 0
    assert "chapters/generated.tex" in res_create["created_files"]
    assert res_create["updated_files"] == []
    assert res_create["deleted_files"] == []
    assert (tmp_path / "chapters" / "generated.tex").exists()

    # 2. Command updating existing file
    cmd_update = "bash -c \"echo '% extra line' >> chapters/generated.tex\""
    res_update = await workspace.run_sandbox_command(command=cmd_update, description="Append line")
    assert res_update["success"] is True
    assert "chapters/generated.tex" in res_update["updated_files"]
    assert res_update["created_files"] == []
    assert res_update["deleted_files"] == []

    # 3. Command deleting existing file
    cmd_delete = "rm chapters/generated.tex"
    res_delete = await workspace.run_sandbox_command(command=cmd_delete, description="Delete file")
    assert res_delete["success"] is True
    assert "chapters/generated.tex" in res_delete["deleted_files"]
    assert res_delete["created_files"] == []
    assert res_delete["updated_files"] == []


@pytest.mark.asyncio
async def test_run_sandbox_command_env_scrubbing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test run_sandbox_command scrubs sensitive secrets from child process environment."""
    monkeypatch.setenv("OPENAI_API_KEY", "sk-super-secret-key-12345")
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@localhost:5432/db")
    monkeypatch.setenv("JWT_SECRET_KEY", "jwt-very-secret-token-abcdef")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "lf-sk-987654321")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "aws-secret-key-xyz")

    workspace = SandboxWorkspace(workspace_dir=tmp_path)
    res = await workspace.run_sandbox_command(command="env")
    assert res["success"] is True
    child_stdout = res["stdout"]

    assert "OPENAI_API_KEY" not in child_stdout
    assert "sk-super-secret-key-12345" not in child_stdout
    assert "DATABASE_URL" not in child_stdout
    assert "JWT_SECRET_KEY" not in child_stdout
    assert "LANGFUSE_SECRET_KEY" not in child_stdout
    assert "AWS_SECRET_ACCESS_KEY" not in child_stdout
    assert "PATH=" in child_stdout


@pytest.mark.asyncio
async def test_run_sandbox_command_blocked_guardrails(tmp_path: Path) -> None:
    """Test run_sandbox_command rejects dangerous privilege escalation and root traversal commands."""
    workspace = SandboxWorkspace(workspace_dir=tmp_path)

    blocked_commands = [
        "sudo apt update",
        "su root",
        "cat /etc/passwd",
        "cat ../.env",
        "cat ./../.env",
        "cat chapters/../../outside.txt",
        "cd ..",
        "rm -rf /",
        "rm -rf /*",
        "rm -rf /home",
        "rm -r -f /var",
        "rm --no-preserve-root /",
        "chmod 777 /",
    ]

    for cmd in blocked_commands:
        res = await workspace.run_sandbox_command(cmd)
        assert res["success"] is False
        assert res["exit_code"] != 0
        combined = (res.get("stderr", "") + " " + res.get("error", "")).lower()
        assert (
            "rejected" in combined
            or "guardrail" in combined
            or "forbidden" in combined
            or "blocked" in combined
        )


@pytest.mark.asyncio
async def test_run_sandbox_command_timeout_pg_kill(tmp_path: Path) -> None:
    """Test run_sandbox_command terminates long-running process group on timeout without hanging."""
    workspace = SandboxWorkspace(workspace_dir=tmp_path)
    res = await workspace.run_sandbox_command("sleep 5", timeout_seconds=1)
    assert res["success"] is False
    assert res["exit_code"] != 0
    combined = (res.get("stderr", "") + " " + res.get("error", "")).lower()
    assert "timed out" in combined or "timeout" in combined


@pytest.mark.asyncio
async def test_run_latex_compiler_multi_file_collection(tmp_path: Path) -> None:
    """Test run_latex_compiler collects all nested workspace assets and respects draft_id."""
    mock_compiler = MagicMock()
    mock_compiler.compile = AsyncMock(
        return_value={
            "success": True,
            "pdf_path": "/tmp/output.pdf",
            "logs": "Compilation finished",
        }
    )

    custom_draft_id = uuid4()
    workspace = SandboxWorkspace(
        workspace_dir=tmp_path,
        compiler=mock_compiler,
        draft_id=custom_draft_id,
    )

    (tmp_path / "main.tex").write_text(
        "\\documentclass{article}\n\\begin{document}Test\\end{document}"
    )
    (tmp_path / "references.bib").write_text("@article{key, title={Paper}}")
    (tmp_path / "chapters").mkdir(parents=True, exist_ok=True)
    (tmp_path / "chapters" / "intro.tex").write_text("\\section{Intro}")
    (tmp_path / "config").mkdir(parents=True, exist_ok=True)
    (tmp_path / "config" / "macros.sty").write_text("% macros")
    (tmp_path / ".latexmkrc").write_text("$pdf_mode = 1;")
    # Build artifacts that must NOT be collected
    (tmp_path / "output.pdf").write_bytes(b"%PDF")
    (tmp_path / "main.aux").write_text("aux content")
    (tmp_path / "main.log").write_text("log content")

    res = await workspace.run_latex_compiler()
    assert res["success"] is True
    assert mock_compiler.compile.called

    kwargs = mock_compiler.compile.call_args.kwargs
    assert kwargs["draft_id"] == custom_draft_id
    assert kwargs["main_tex"] == "\\documentclass{article}\n\\begin{document}Test\\end{document}"
    assert kwargs["bib_content"] == "@article{key, title={Paper}}"

    collected_assets = kwargs.get("assets", [])
    collected_filenames = {a["filename"] for a in collected_assets}

    assert "chapters/intro.tex" in collected_filenames
    assert "config/macros.sty" in collected_filenames
    assert ".latexmkrc" in collected_filenames

    # Excluded files
    assert "main.tex" not in collected_filenames
    assert "main.aux" not in collected_filenames
    assert "main.log" not in collected_filenames
    assert "output.pdf" not in collected_filenames


@pytest.mark.asyncio
async def test_tool_definitions_and_async_dispatch(tmp_path: Path) -> None:
    """Test all 16 tool schemas are registered and execute_tool dispatches new tools."""
    workspace = SandboxWorkspace(workspace_dir=tmp_path)

    # 1. 16 tool definitions
    flat_tools = get_responses_tool_definitions()
    nested_tools = get_chat_completions_tool_definitions()
    openai_flat = get_openai_tool_definitions(flat=True)

    assert len(flat_tools) == 16
    assert len(nested_tools) == 16
    assert len(openai_flat) == 16

    expected_tool_names = {
        "read_file",
        "write_file",
        "edit_file_block",
        "delete_file",
        "create_directory",
        "move_entry",
        "delete_entry",
        "list_directory",
        "find_files",
        "grep_search",
        "run_sandbox_command",
        "run_latex_compiler",
        "inspect_compiler_log",
        "search_bibtex_keys",
        "query_library_evidence",
        "search_arxiv_live",
    }
    assert {t["name"] for t in flat_tools} == expected_tool_names
    assert {t["function"]["name"] for t in nested_tools} == expected_tool_names

    # 2. Dispatch find_files via execute_tool
    (tmp_path / "file1.tex").write_text("content")
    find_res = await workspace.execute_tool("find_files", {"pattern": "*.tex"})
    assert find_res["success"] is True
    assert any(m["path"] == "file1.tex" for m in find_res["matches"])

    # 3. Dispatch grep_search via execute_tool
    grep_res = await workspace.execute_tool("grep_search", {"query": "content"})
    assert grep_res["success"] is True
    assert any(m["file"] == "file1.tex" for m in grep_res["matches"])

    # 4. Dispatch delete_file via execute_tool
    del_res = await workspace.execute_tool("delete_file", {"path": "file1.tex"})
    assert del_res["success"] is True
    assert not (tmp_path / "file1.tex").exists()

    # 5. Dispatch create_directory, move_entry, and delete_entry via execute_tool
    mkdir_res = await workspace.execute_tool("create_directory", {"path": "sections/drafts"})
    assert mkdir_res["success"] is True
    (tmp_path / "note.tex").write_text("notes", encoding="utf-8")
    mv_res = await workspace.execute_tool(
        "move_entry", {"old_path": "note.tex", "new_path": "sections/drafts/note.tex"}
    )
    assert mv_res["success"] is True
    assert mv_res["created_files"] == ["sections/drafts/note.tex"]
    assert mv_res["deleted_files"] == ["note.tex"]
    rm_res = await workspace.execute_tool("delete_entry", {"path": "sections"})
    assert rm_res["success"] is True
    assert rm_res["is_dir"] is True
    assert rm_res["deleted_files"] == ["sections/drafts/note.tex"]


@pytest.mark.asyncio
async def test_synctex_gz_excluded_from_diff_and_assets(tmp_path: Path) -> None:
    """Test .synctex.gz and multi-part build files are excluded from command diffs and assets."""
    mock_compiler = MagicMock()
    mock_compiler.compile = AsyncMock(return_value={"success": True, "logs": "OK"})
    workspace = SandboxWorkspace(workspace_dir=tmp_path, compiler=mock_compiler)

    (tmp_path / "main.tex").write_text("\\documentclass{article}\\begin{document}Hi\\end{document}")
    (tmp_path / "main.synctex.gz").write_bytes(b"\x1f\x8b\x08")
    (tmp_path / "main.fdb_latexmk").write_text("# latexmk")

    # Verify not captured in snapshot
    snap = workspace._snapshot_workspace_files()
    assert "main.synctex.gz" not in snap
    assert "main.fdb_latexmk" not in snap

    # Run command creating synctex.gz
    res_cmd = await workspace.run_sandbox_command("touch generated.synctex.gz")
    assert res_cmd["success"] is True
    assert "generated.synctex.gz" not in res_cmd["created_files"]

    # Verify run_latex_compiler excludes .synctex.gz from collected assets
    await workspace.run_latex_compiler()
    kwargs = mock_compiler.compile.call_args.kwargs
    asset_names = {a["filename"] for a in kwargs.get("assets", [])}
    assert "main.synctex.gz" not in asset_names
    assert "generated.synctex.gz" not in asset_names
    assert "main.fdb_latexmk" not in asset_names


def test_escaping_symlink_excluded_from_tools(tmp_path: Path) -> None:
    """Test symlinks escaping workspace are skipped by find_files, grep_search, and asset collector."""
    workspace = SandboxWorkspace(workspace_dir=tmp_path)
    outside_file = tmp_path.parent / "outside_secret_data.txt"
    outside_file.write_text("SUPER_SECRET_HOST_DATA_LEAK\nLine 2")

    leak_link = tmp_path / "leak_symlink.txt"
    leak_link.symlink_to(outside_file)

    # 1. grep_search must NOT inspect or match escaping symlink
    res_grep = workspace.grep_search("SUPER_SECRET_HOST_DATA")
    assert res_grep["success"] is True
    assert len(res_grep["matches"]) == 0

    # 2. find_files must NOT return escaping symlink
    res_find = workspace.find_files("*")
    assert res_find["success"] is True
    found_paths = [m["path"] for m in res_find["matches"]]
    assert "leak_symlink.txt" not in found_paths

    # 3. list_directory must NOT return escaping symlink
    res_list = workspace.list_directory(".")
    assert res_list["success"] is True
    list_names = [e["name"] for e in res_list["entries"]]
    assert "leak_symlink.txt" not in list_names

    # 4. _collect_workspace_assets must NOT collect escaping symlink
    assets = workspace._collect_workspace_assets()
    asset_filenames = {a["filename"] for a in assets}
    assert "leak_symlink.txt" not in asset_filenames

    # 5. _snapshot_workspace_files must NOT snapshot escaping symlink
    snap = workspace._snapshot_workspace_files()
    assert "leak_symlink.txt" not in snap


def test_create_directory_move_entry_and_delete_entry_happy_path(tmp_path: Path) -> None:
    """Test create_directory, move_entry (file & dir), and recursive delete_entry happy path."""
    workspace = SandboxWorkspace(workspace_dir=tmp_path)
    (tmp_path / "img.png").write_bytes(b"\x89PNG\r\n\x1a\n")

    # 1. Create nested directory figures/sub
    res_mkdir = workspace.create_directory("figures/sub")
    assert res_mkdir["success"] is True
    assert res_mkdir["path"] == "figures/sub"
    assert "figures/sub" in res_mkdir["created_dirs"]
    assert (tmp_path / "figures" / "sub").is_dir()

    # 2. Move file img.png -> figures/sub/img.png
    res_move_file = workspace.move_entry("img.png", "figures/sub/img.png")
    assert res_move_file["success"] is True
    assert res_move_file["old_path"] == "img.png"
    assert res_move_file["new_path"] == "figures/sub/img.png"
    assert res_move_file["is_dir"] is False
    assert res_move_file["created_files"] == ["figures/sub/img.png"]
    assert res_move_file["deleted_files"] == ["img.png"]
    assert not (tmp_path / "img.png").exists()
    assert (tmp_path / "figures" / "sub" / "img.png").is_file()

    # 3. Move directory figures -> assets/figures
    res_move_dir = workspace.move_entry("figures", "assets/figures")
    assert res_move_dir["success"] is True
    assert res_move_dir["old_path"] == "figures"
    assert res_move_dir["new_path"] == "assets/figures"
    assert res_move_dir["is_dir"] is True
    assert res_move_dir["created_files"] == ["assets/figures/sub/img.png"]
    assert res_move_dir["deleted_files"] == ["figures/sub/img.png"]
    assert not (tmp_path / "figures").exists()
    assert (tmp_path / "assets" / "figures" / "sub" / "img.png").is_file()

    # 4. Delete directory assets recursively
    res_del_dir = workspace.delete_entry("assets")
    assert res_del_dir["success"] is True
    assert res_del_dir["path"] == "assets"
    assert res_del_dir["is_dir"] is True
    assert "assets/figures/sub/img.png" in res_del_dir["deleted_files"]
    assert not (tmp_path / "assets").exists()


def test_move_entry_and_delete_entry_protect_main_tex_and_prevent_loops(tmp_path: Path) -> None:
    """Test move_entry and delete_entry protect main.tex, workspace root, and prevent directory loops."""
    workspace = SandboxWorkspace(workspace_dir=tmp_path)
    main_content = "\\documentclass{article}\n\\begin{document}Root\\end{document}\n"
    other_content = "% secondary file\n"
    ch1_content = "\\chapter{One}\n"

    (tmp_path / "main.tex").write_text(main_content, encoding="utf-8")
    (tmp_path / "other.tex").write_text(other_content, encoding="utf-8")
    (tmp_path / "chapters").mkdir(parents=True, exist_ok=True)
    (tmp_path / "chapters" / "ch1.tex").write_text(ch1_content, encoding="utf-8")

    # 1. Moving main.tex is blocked
    res_move_main = workspace.move_entry("main.tex", "backup.tex")
    assert res_move_main["success"] is False
    assert (tmp_path / "main.tex").read_text(encoding="utf-8") == main_content
    assert not (tmp_path / "backup.tex").exists()

    # 2. Overwriting main.tex is blocked
    res_overwrite_main = workspace.move_entry("other.tex", "main.tex")
    assert res_overwrite_main["success"] is False
    assert (tmp_path / "main.tex").read_text(encoding="utf-8") == main_content
    assert (tmp_path / "other.tex").read_text(encoding="utf-8") == other_content

    # 3. Moving directory chapters into chapters/sub is blocked
    res_loop = workspace.move_entry("chapters", "chapters/sub")
    assert res_loop["success"] is False
    assert (tmp_path / "chapters" / "ch1.tex").read_text(encoding="utf-8") == ch1_content
    assert not (tmp_path / "chapters" / "sub").exists()

    # 4. Deleting main.tex is blocked
    res_del_main = workspace.delete_entry("main.tex")
    assert res_del_main["success"] is False
    assert (tmp_path / "main.tex").read_text(encoding="utf-8") == main_content

    # 5. Deleting workspace root '.' is blocked
    res_del_root = workspace.delete_entry(".")
    assert res_del_root["success"] is False
    assert (tmp_path / "main.tex").exists()
    assert (tmp_path / "other.tex").exists()
    assert (tmp_path / "chapters" / "ch1.tex").exists()


def test_edit_file_block_ambiguity_guard_normalized_fallback_and_closest_lines(
    tmp_path: Path,
) -> None:
    """Test edit_file_block ambiguity rejection, normalized whitespace fallback, and closest-line hints."""
    workspace = SandboxWorkspace(workspace_dir=tmp_path)
    doc_path = tmp_path / "paper.tex"
    initial_lines = [
        "\\begin{table}",
        "\\begin{tabular}{ll}",
        "\\hline",
        "Metric & Score \\\\",
        "\\hline",
        "F1 & 0.94 \\\\",
        "\\end{tabular}",
        "\\end{table}",
        "  \\section{Experimental Setup}   ",
        "    We evaluate our model on three scholarly benchmarks.  ",
        "\\section{Conclusion}",
    ]
    initial_content = "\n".join(initial_lines) + "\n"
    doc_path.write_text(initial_content, encoding="utf-8")

    # 1. Duplicate target_block (\hline at lines 3 and 5) returns Ambiguous with both 1-based line numbers
    res_ambig = workspace.edit_file_block(
        path="paper.tex",
        target_block="\\hline",
        replacement_block="\\midrule",
    )
    assert res_ambig["success"] is False
    assert "Ambiguous" in res_ambig["error"]
    assert "3" in res_ambig["error"]
    assert "5" in res_ambig["error"]
    assert doc_path.read_text(encoding="utf-8") == initial_content

    # 2. Unique block with minor leading/trailing whitespace difference succeeds via normalized_whitespace
    res_norm = workspace.edit_file_block(
        path="paper.tex",
        target_block="\\section{Experimental Setup}\nWe evaluate our model on three scholarly benchmarks.",
        replacement_block="\\section{Experiments}\nWe evaluate VeriScholar on four scholarly benchmarks.",
    )
    assert res_norm["success"] is True
    assert res_norm["match_mode"] == "normalized_whitespace"
    assert res_norm["start_line"] == 9
    assert res_norm["end_line"] == 10
    updated_lines = doc_path.read_text(encoding="utf-8").splitlines()
    assert updated_lines[8] == "\\section{Experiments}"
    assert updated_lines[9] == "We evaluate VeriScholar on four scholarly benchmarks."
    assert updated_lines[10] == "\\section{Conclusion}"

    # 3. Exact match returns match_mode == "exact"
    res_exact = workspace.edit_file_block(
        path="paper.tex",
        target_block="\\section{Conclusion}",
        replacement_block="\\section{Conclusions}",
    )
    assert res_exact["success"] is True
    assert res_exact["match_mode"] == "exact"

    # 4. Non-matching block returns closest candidate line number(s) and snippet excerpt
    res_miss = workspace.edit_file_block(
        path="paper.tex",
        target_block="\\section{Experiments}\nWe evaluate VeriScholar on ten unseen datasets.",
        replacement_block="\\section{Experiments}\nReplacement.",
    )
    assert res_miss["success"] is False
    assert "9" in res_miss["error"]
    assert "\\section{Experiments}" in res_miss["error"]


def test_new_tools_present_in_flat_responses_schema() -> None:
    """Test get_openai_tool_definitions(flat=True) exposes create_directory, move_entry, and delete_entry."""
    flat_tools = get_openai_tool_definitions(flat=True)
    by_name = {t["name"]: t for t in flat_tools}

    for tool_name in ("create_directory", "move_entry", "delete_entry"):
        assert tool_name in by_name
        entry = by_name[tool_name]
        assert entry["type"] == "function"
        assert entry["name"] == tool_name
        assert "description" in entry
        assert "parameters" in entry
        assert "function" not in entry


def test_create_directory_move_entry_delete_entry_reject_none_paths(tmp_path: Path) -> None:
    """Test None/non-string paths are rejected instead of being coerced to literal 'None'."""
    workspace = SandboxWorkspace(workspace_dir=tmp_path)
    (tmp_path / "source.tex").write_text("% src", encoding="utf-8")

    res_mkdir = workspace.create_directory(None)  # type: ignore[arg-type]
    assert res_mkdir["success"] is False
    assert not (tmp_path / "None").exists()

    res_move_old = workspace.move_entry(None, "dest.tex")  # type: ignore[arg-type]
    assert res_move_old["success"] is False
    assert not (tmp_path / "dest.tex").exists()

    res_move_new = workspace.move_entry("source.tex", None)  # type: ignore[arg-type]
    assert res_move_new["success"] is False
    assert (tmp_path / "source.tex").exists()
    assert not (tmp_path / "None").exists()

    res_del = workspace.delete_entry(None)  # type: ignore[arg-type]
    assert res_del["success"] is False
    assert (tmp_path / "source.tex").exists()
