"""Tests for Writing full-entry BibTeX search, .tex-authoritative citation audit, and system prompt."""

from __future__ import annotations

from pathlib import Path

from api.agents.latex_coauthor_agent import DEFAULT_LATEX_COAUTHOR_SYSTEM
from api.agents.sandbox_tools import SandboxWorkspace
from api.services.draft_service import _collect_workspace_bib_and_cited_keys


def test_search_bibtex_keys_matches_title_author_and_venue_tokens(tmp_path: Path) -> None:
    """search_bibtex_keys must parse full entries, strip braces, and match across key+title+author+year+venue."""
    bib_content = (
        "@inproceedings{kwon2023efficient,\n"
        "  title={Efficient Memory Management for Large Language Model Serving with {PagedAttention}},\n"
        "  author={Kwon, Woosuk},\n"
        "  booktitle={SOSP},\n"
        "  year={2023}\n"
        "}\n"
    )
    (tmp_path / "references.bib").write_text(bib_content, encoding="utf-8")
    ws = SandboxWorkspace(workspace_dir=tmp_path)

    res_title = ws.search_bibtex_keys("PagedAttention")
    assert res_title["success"] is True
    assert res_title["keys"] == ["kwon2023efficient"]
    assert res_title["count"] == 1
    assert len(res_title["entries"]) == 1
    assert "PagedAttention" in res_title["entries"][0]["title"]
    assert "{" not in res_title["entries"][0]["title"]
    assert res_title["entries"][0]["venue"] == "SOSP"

    res_author_year = ws.search_bibtex_keys("Woosuk 2023")
    assert res_author_year["keys"] == ["kwon2023efficient"]

    res_venue = ws.search_bibtex_keys("SOSP")
    assert res_venue["keys"] == ["kwon2023efficient"]

    snapshot = ws.build_initial_context_summary()
    assert "kwon2023efficient (" in snapshot
    assert "PagedAttention" in snapshot


def test_workspace_citation_audit_ignores_removed_key_quoted_in_assistant_prose(
    tmp_path: Path,
) -> None:
    """When workspace .tex files exist, cited_keys come strictly from uncommented .tex, ignoring answer prose."""
    main_tex = (
        "\\documentclass{article}\n"
        "\\begin{document}\n"
        "Low-rank adaptation reduces trainable parameters \\cite{hu2022lora}.\n"
        "\\end{document}\n"
    )
    bib_content = (
        "@inproceedings{hu2022lora,\n"
        "  title={LoRA: Low-Rank Adaptation of Large Language Models},\n"
        "  author={Hu, Edward J.},\n"
        "  booktitle={ICLR},\n"
        "  year={2022}\n"
        "}\n"
    )
    (tmp_path / "main.tex").write_text(main_tex, encoding="utf-8")
    (tmp_path / "references.bib").write_text(bib_content, encoding="utf-8")

    effective_answer = "I replaced \\cite{hu2021_missing_lora} with \\cite{hu2022lora}."
    valid_bib_keys, cited_keys = _collect_workspace_bib_and_cited_keys(
        tmp_path,
        main_tex,
        bib_content,
        effective_answer,
    )
    assert valid_bib_keys == {"hu2022lora"}
    assert cited_keys == ["hu2022lora"]
    missing = [k for k in cited_keys if k not in valid_bib_keys]
    assert missing == []
    ratio = (len(cited_keys) - len(missing)) / len(cited_keys)
    assert ratio == 1.0

    # Fallback when zero .tex files exist in workspace: answer prose is parsed
    empty_dir = tmp_path / "no_tex_ws"
    empty_dir.mkdir()
    _, fallback_cited = _collect_workspace_bib_and_cited_keys(
        empty_dir,
        "",
        bib_content,
        effective_answer,
    )
    assert fallback_cited == ["hu2021_missing_lora", "hu2022lora"]


def test_latex_coauthor_system_prompt_enforces_honest_diagnostics_and_consistency() -> None:
    """DEFAULT_LATEX_COAUTHOR_SYSTEM must enforce faithful CLSI warnings, package inspection, and consistency grounding."""
    prompt = DEFAULT_LATEX_COAUTHOR_SYSTEM
    prompt_lower = prompt.lower()

    assert "CLSILatexCompiler" in prompt
    assert "warning" in prompt_lower
    assert "main.tex" in prompt
    assert "package" in prompt_lower
    assert "query_library_evidence" in prompt
    assert "contradict" in prompt_lower or "inconsisten" in prompt_lower
