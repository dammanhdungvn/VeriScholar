"""Loader, Pydantic validator, and Human QC Catalog exporter for the 6 Golden Eval Suites."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Literal

from api.services.ai_tracing_service import QC_ERROR_CATEGORIES
from pydantic import BaseModel, Field, model_validator

EVALS_DIR = Path(__file__).resolve().parent
DATASETS_DIR = EVALS_DIR / "datasets"

ALLOWED_GPT6_MODELS: frozenset[str] = frozenset(
    {
        "gpt-6-luna",
        "gpt-6.1-terra",
        "gpt-6.1-sol",
        "gpt-6-astra",
    }
)

VALID_SYNTHESIS_FORMATS: frozenset[str] = frozenset(
    {
        "80_20_guide",
        "literature_matrix",
        "math_breakdown",
        "active_recall",
        "research_gaps",
    }
)

VALID_LESSON_FORMATS: frozenset[str] = VALID_SYNTHESIS_FORMATS | frozenset({"custom"})

SUITE_FILES: dict[str, str] = {
    "reading": "01_reading_socratic.json",
    "notes": "02_notes_study_studio.json",
    "graph": "03_graph_knowledge_agent.json",
    "writing": "04_writing_latex_coauthor.json",
    "memory": "05_memory_continuity_multiturn.json",
    "qc_faults": "06_qc_fault_and_hallucination_probes.json",
}


class GoldenEvalCase(BaseModel):
    """Single-turn golden evaluation testcase across Reading, Notes, Graph, Writing, or QC."""

    id: str
    suite: Literal["reading", "notes", "graph", "writing", "qc_faults"]
    workspace: Literal["reading", "notes", "graph", "writing", "qc_faults"]
    category: str
    title: str
    model: str = "gpt-6-luna"
    language: str = "en"
    arxiv_ids: list[str] = Field(default_factory=list)
    paper_titles: list[str] = Field(default_factory=list)
    folder_name: str | None = None
    out_of_scope_folder_name: str | None = None
    prompt: str
    expected_facts: list[str] = Field(default_factory=list)
    forbidden_claims: list[str] = Field(default_factory=list)
    expected_citations: list[str] = Field(default_factory=list)
    expected_abstain: bool = False
    expected_qc_verdict: Literal["PASS", "WARN_DEGRADED", "FAIL"] = "PASS"
    expected_qc_error_category: str | None = None
    expected_qc_failed_stage: str | None = None
    fault_injection: dict[str, Any] | None = None
    latex_fixture: dict[str, Any] | None = None
    note_fixture: dict[str, Any] | None = None
    lesson_fixture: dict[str, Any] | None = None
    graph_fixture: dict[str, Any] | None = None
    smoke: bool = False
    human_qc_criteria: str
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_case(self) -> "GoldenEvalCase":
        if self.model not in ALLOWED_GPT6_MODELS:
            raise ValueError(
                f"Case {self.id}: model {self.model!r} is not in {sorted(ALLOWED_GPT6_MODELS)}"
            )
        if (
            self.expected_qc_error_category is not None
            and self.expected_qc_error_category not in QC_ERROR_CATEGORIES
        ):
            raise ValueError(
                f"Case {self.id}: invalid expected_qc_error_category "
                f"{self.expected_qc_error_category!r}"
            )
        if self.note_fixture and self.note_fixture.get("synthesis_format"):
            fmt = str(self.note_fixture["synthesis_format"]).strip()
            if fmt not in VALID_SYNTHESIS_FORMATS:
                raise ValueError(
                    f"Case {self.id}: invalid synthesis_format {fmt!r}; "
                    f"expected one of {sorted(VALID_SYNTHESIS_FORMATS)}"
                )
        if self.lesson_fixture and self.lesson_fixture.get("format_type"):
            lfmt = str(self.lesson_fixture["format_type"]).strip()
            if lfmt not in VALID_LESSON_FORMATS:
                raise ValueError(
                    f"Case {self.id}: invalid lesson_fixture.format_type {lfmt!r}; "
                    f"expected one of {sorted(VALID_LESSON_FORMATS)}"
                )
        return self


class GoldenMemoryTurnCheckpoint(BaseModel):
    """Single turn checkpoint inside a 9- or 12-turn Short/Long-Term Memory continuity chain."""

    id: str
    turn_number: int = Field(ge=1, le=15)
    phase: Literal[
        "initial_constraints",
        "short_term_coreference",
        "constraint_overwrite",
        "long_term_compaction",
        "long_term_retention",
    ]
    expected_memory_mode: Literal["first_turn", "short_term_only", "short_and_long_term"]
    expected_long_term_digest_used: bool
    prompt: str
    simulated_assistant_answer: str
    expected_retained_constraints: list[str] = Field(default_factory=list)
    forbidden_stale_constraints: list[str] = Field(default_factory=list)
    expected_retained_findings: list[str] = Field(default_factory=list)
    human_qc_criteria: str


class GoldenMultiTurnChain(BaseModel):
    """9- or 12-turn dual-memory continuity chain across overwrites and compactions."""

    id: str
    suite: Literal["memory"] = "memory"
    workspace: Literal["reading", "notes", "graph", "writing"]
    title: str
    model: str = "gpt-6-luna"
    arxiv_ids: list[str] = Field(default_factory=list)
    paper_titles: list[str] = Field(default_factory=list)
    folder_name: str | None = None
    draft_title: str | None = None
    smoke: bool = False
    turns: list[GoldenMemoryTurnCheckpoint]

    @model_validator(mode="after")
    def _validate_chain(self) -> "GoldenMultiTurnChain":
        if self.model not in ALLOWED_GPT6_MODELS:
            raise ValueError(
                f"Chain {self.id}: model {self.model!r} is not in {sorted(ALLOWED_GPT6_MODELS)}"
            )
        if len(self.turns) not in {9, 12}:
            raise ValueError(f"Chain {self.id}: expected 9 or 12 turns, got {len(self.turns)}")
        turn_nums = [t.turn_number for t in self.turns]
        expected_nums = list(range(1, len(self.turns) + 1))
        if turn_nums != expected_nums:
            raise ValueError(f"Chain {self.id}: expected turns {expected_nums}, got {turn_nums}")
        if self.turns[0].phase != "initial_constraints":
            raise ValueError(f"Chain {self.id}: Turn 1 must have phase='initial_constraints'")
        if self.turns[4].phase != "constraint_overwrite":
            raise ValueError(f"Chain {self.id}: Turn 5 must have phase='constraint_overwrite'")
        if self.turns[5].phase != "long_term_compaction":
            raise ValueError(f"Chain {self.id}: Turn 6 must have phase='long_term_compaction'")
        if len(self.turns) == 9:
            for cp in self.turns[6:]:
                if cp.phase != "long_term_retention" or not cp.expected_long_term_digest_used:
                    raise ValueError(
                        f"Chain {self.id}: Turn {cp.turn_number} must enforce long_term_retention"
                    )
        else:
            for cp in self.turns[6:8]:
                if cp.phase != "long_term_retention" or not cp.expected_long_term_digest_used:
                    raise ValueError(
                        f"Chain {self.id}: Turn {cp.turn_number} must enforce long_term_retention"
                    )
            if (
                self.turns[8].phase != "constraint_overwrite"
                or not self.turns[8].expected_long_term_digest_used
            ):
                raise ValueError(
                    f"Chain {self.id}: Turn 9 must enforce constraint_overwrite "
                    "with long-term digest"
                )
            if (
                self.turns[9].phase not in {"long_term_compaction", "long_term_retention"}
                or not self.turns[9].expected_long_term_digest_used
            ):
                raise ValueError(
                    f"Chain {self.id}: Turn 10 must enforce compaction/retention with digest"
                )
            if (
                self.turns[10].phase != "long_term_compaction"
                or not self.turns[10].expected_long_term_digest_used
            ):
                raise ValueError(
                    f"Chain {self.id}: Turn 11 must enforce long_term_compaction with digest"
                )
            if (
                self.turns[11].phase != "long_term_retention"
                or not self.turns[11].expected_long_term_digest_used
            ):
                raise ValueError(
                    f"Chain {self.id}: Turn 12 must enforce long_term_retention with digest"
                )
        return self


class GoldenSuitePack(BaseModel):
    """Validated bundle of single-turn cases and multi-turn memory chains."""

    cases: list[GoldenEvalCase] = Field(default_factory=list)
    memory_chains: list[GoldenMultiTurnChain] = Field(default_factory=list)

    @property
    def all_checkpoint_ids(self) -> list[str]:
        ids = [c.id for c in self.cases]
        for chain in self.memory_chains:
            ids.extend(t.id for t in chain.turns)
        return ids

    @property
    def total_cases(self) -> int:
        return len(self.cases) + len(self.memory_chains)

    @property
    def total_checkpoints(self) -> int:
        return len(self.cases) + sum(len(chain.turns) for chain in self.memory_chains)

    def by_suite(self, suite: str) -> list[GoldenEvalCase]:
        return [c for c in self.cases if c.suite == suite]


def load_golden_suites(
    suite: str = "all",
    *,
    smoke_only: bool = False,
    datasets_dir: Path | None = None,
) -> GoldenSuitePack:
    """Load and validate one or all of the 6 modular golden JSON suites."""
    root = datasets_dir or DATASETS_DIR
    norm = (suite or "all").strip().lower()
    if norm != "all" and norm not in SUITE_FILES:
        valid = ", ".join(["all", *SUITE_FILES.keys()])
        raise ValueError(f"Unknown suite {suite!r}. Valid options: {valid}")

    selected_keys = list(SUITE_FILES.keys()) if norm == "all" else [norm]
    cases: list[GoldenEvalCase] = []
    memory_chains: list[GoldenMultiTurnChain] = []

    for key in selected_keys:
        fpath = root / SUITE_FILES[key]
        if not fpath.exists():
            raise FileNotFoundError(f"Golden dataset file not found: {fpath}")
        raw = json.loads(fpath.read_text(encoding="utf-8"))
        if key == "memory":
            raw_chains = raw.get("chains") if isinstance(raw, dict) else raw
            for entry in raw_chains:
                memory_chains.append(GoldenMultiTurnChain.model_validate(entry))
        else:
            raw_cases = raw.get("cases") if isinstance(raw, dict) else raw
            for entry in raw_cases:
                cases.append(GoldenEvalCase.model_validate(entry))

    full_pack = GoldenSuitePack(cases=cases, memory_chains=memory_chains)
    seen: set[str] = set()
    duplicates: list[str] = []
    for cid in full_pack.all_checkpoint_ids:
        if cid in seen:
            duplicates.append(cid)
        seen.add(cid)
    if duplicates:
        raise ValueError(f"Duplicate golden testcase/checkpoint IDs: {duplicates}")

    if not smoke_only:
        return full_pack

    return GoldenSuitePack(
        cases=[c for c in cases if c.smoke],
        memory_chains=[ch for ch in memory_chains if ch.smoke],
    )


def _md_cell(text: str, max_len: int = 160) -> str:
    compact = " ".join((text or "").replace("|", "\\|").split())
    if len(compact) <= max_len:
        return compact
    return f"{compact[: max(0, max_len - 3)].rstrip()}..."


def render_qc_catalog_markdown(pack: GoldenSuitePack) -> str:
    """Render a human-readable Markdown QC catalog without any absolute file URLs."""
    memory_turns_count = sum(len(c.turns) for c in pack.memory_chains)
    smoke_checkpoints = sum(1 for c in pack.cases if c.smoke) + sum(
        len(c.turns) for c in pack.memory_chains if c.smoke
    )
    suite_labels: list[tuple[str, str]] = [
        ("reading", "Suite 01 — Reading Assistant (`/reading`, SocraticAssistant)"),
        ("notes", "Suite 02 — Notes & Study Studio (`/notes`, StudyAssistantService)"),
        ("graph", "Suite 03 — Knowledge Graph Agent (`/graph`, GraphAgent + GraphRAGService)"),
        ("writing", "Suite 04 — LaTeX Co-Author (`/writing`, LatexCoauthorAgent + CLSI)"),
        (
            "memory",
            f"Suite 05 — Short-Term & Long-Term Memory Continuity "
            f"({len(pack.memory_chains)} Chains, {memory_turns_count} Turns)",
        ),
        ("qc_faults", "Suite 06 — Langfuse QC Fault & Hallucination Probes"),
    ]

    lines: list[str] = [
        "# VeriScholar 4-AI Human QC Testcase Catalog",
        "",
        "> Auto-generated from `apps/api/evals/datasets/*.json` via `export_qc_catalog(...)`.",
        "> Every testcase is grounded in the 100 real arXiv PDFs and seeded artifacts in "
        "`dungdam.gg15@gmail.com`.",
        "",
        "## Summary Overview",
        "",
        f"- **Total Single-Turn Cases:** {len(pack.cases)}",
        f"- **Total Multi-Turn Memory Chains:** {len(pack.memory_chains)} "
        f"({memory_turns_count} checkpoints)",
        f"- **Total QC Checkpoints:** {pack.total_checkpoints}",
        f"- **Smoke Subset Checkpoints (`smoke=true`):** {smoke_checkpoints}",
        "",
        "| Suite | Workspace | Count | Coverage Focus |",
        "| :--- | :--- | :---: | :--- |",
    ]

    coverage_notes = {
        "reading": (
            "1P/3P/5P metric scaling, conflict subset, scope isolation, abstention, bilingual"
        ),
        "notes": (
            "Misconception correction, dual-layer checks, multi-note synthesis, "
            "revise, lessons, detached"
        ),
        "graph": ("100-paper needle, cross-vocab alias convergence, multi-hop, folder isolation"),
        "writing": (
            "pdflatex multi-fault healing, cross-section consistency, BibTeX hygiene, multi-file"
        ),
        "memory": (
            "Turn-1 constraints, Turns 2-4 coref, Turn-5/9 overwrites, "
            "Turn-6/11 compactions, Turn-12 synthesis"
        ),
        "qc_faults": (
            "All 13 QC_ERROR_CATEGORIES: auth/quota/rate/timeout/model/hallucination/"
            "citation/empty/leak/LaTeX/memory/tool/internal"
        ),
    }

    for key, _heading in suite_labels:
        if key == "memory":
            cnt = sum(len(c.turns) for c in pack.memory_chains)
            lines.append(
                f"| `05_memory_continuity_multiturn.json` | `4 workspaces` | "
                f"{len(pack.memory_chains)} chains ({cnt} turns) | {coverage_notes[key]} |"
            )
        else:
            cnt = len(pack.by_suite(key))
            lines.append(f"| `{SUITE_FILES[key]}` | `{key}` | {cnt} | {coverage_notes[key]} |")

    for key, heading in suite_labels:
        lines.extend(["", f"## {heading}", ""])
        if key == "memory":
            for chain in pack.memory_chains:
                papers = (
                    ", ".join(chain.paper_titles)
                    if chain.paper_titles
                    else (chain.draft_title or "-")
                )
                lines.extend(
                    [
                        f"### `{chain.id}` — {chain.title} (`{chain.workspace}`, `{chain.model}`)",
                        "",
                        f"- **Grounded Scope:** {_md_cell(papers, 200)}"
                        + (f" | Folder: `{chain.folder_name}`" if chain.folder_name else ""),
                        "",
                        "| Turn ID | Turn | Phase | Memory Mode | Digest Used | Prompt | "
                        "Retained / Stale Purged | Human QC Criteria |",
                        "| :--- | :---: | :--- | :--- | :---: | :--- | :--- | :--- |",
                    ]
                )
                for cp in chain.turns:
                    ret = "; ".join(
                        cp.expected_retained_constraints + cp.expected_retained_findings
                    )
                    stale = (
                        f"Purge: {', '.join(cp.forbidden_stale_constraints)}"
                        if cp.forbidden_stale_constraints
                        else ""
                    )
                    mem_check = " | ".join(x for x in (ret, stale) if x) or "-"
                    lines.append(
                        f"| `{cp.id}` | {cp.turn_number} | `{cp.phase}` | "
                        f"`{cp.expected_memory_mode}` | "
                        f"{'Yes' if cp.expected_long_term_digest_used else 'No'} | "
                        f"{_md_cell(cp.prompt, 120)} | {_md_cell(mem_check, 120)} | "
                        f"{_md_cell(cp.human_qc_criteria, 140)} |"
                    )
                lines.append("")
        else:
            suite_cases = pack.by_suite(key)
            lines.extend(
                [
                    "| ID | Category | Model | Scope / Papers | Prompt | "
                    "Expected Facts / Verdict | Human QC Criteria |",
                    "| :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
                ]
            )
            for case in suite_cases:
                scope_parts: list[str] = []
                if case.paper_titles:
                    scope_parts.append("; ".join(case.paper_titles[:3]))
                    if len(case.paper_titles) > 3:
                        scope_parts[-1] += f" (+{len(case.paper_titles) - 3} more)"
                if case.folder_name:
                    scope_parts.append(f"Folder: {case.folder_name}")
                scope_str = " | ".join(scope_parts) or "-"

                verdict_tag = case.expected_qc_verdict
                if case.expected_qc_error_category:
                    verdict_tag = f"{verdict_tag} ({case.expected_qc_error_category})"
                elif case.expected_abstain:
                    verdict_tag = f"{verdict_tag} (ABSTAIN)"

                facts_str = "; ".join(case.expected_facts[:3])
                expected_col = f"[{verdict_tag}] {facts_str}" if facts_str else f"[{verdict_tag}]"

                lines.append(
                    f"| `{case.id}` | `{case.category}` | `{case.model}` | "
                    f"{_md_cell(scope_str, 110)} | {_md_cell(case.prompt, 130)} | "
                    f"{_md_cell(expected_col, 140)} | {_md_cell(case.human_qc_criteria, 150)} |"
                )

    lines.append("")
    return "\n".join(lines)


def export_qc_catalog(pack: GoldenSuitePack, out_dir: Path) -> None:
    """Export both QC_TESTCASE_CATALOG.md and QC_TESTCASE_CATALOG.csv from a GoldenSuitePack."""
    out_dir.mkdir(parents=True, exist_ok=True)

    md_path = out_dir / "QC_TESTCASE_CATALOG.md"
    md_path.write_text(render_qc_catalog_markdown(pack), encoding="utf-8")

    csv_path = out_dir / "QC_TESTCASE_CATALOG.csv"
    fieldnames = [
        "id",
        "suite",
        "workspace",
        "category",
        "model",
        "turn_number",
        "paper_titles",
        "arxiv_ids",
        "folder_name",
        "prompt",
        "expected_facts",
        "forbidden_claims",
        "expected_qc_verdict",
        "expected_qc_error_category",
        "human_qc_criteria",
    ]
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for case in pack.cases:
            writer.writerow(
                {
                    "id": case.id,
                    "suite": case.suite,
                    "workspace": case.workspace,
                    "category": case.category,
                    "model": case.model,
                    "turn_number": "",
                    "paper_titles": " | ".join(case.paper_titles),
                    "arxiv_ids": " | ".join(case.arxiv_ids),
                    "folder_name": case.folder_name or "",
                    "prompt": case.prompt,
                    "expected_facts": " | ".join(case.expected_facts),
                    "forbidden_claims": " | ".join(case.forbidden_claims),
                    "expected_qc_verdict": case.expected_qc_verdict,
                    "expected_qc_error_category": case.expected_qc_error_category or "",
                    "human_qc_criteria": case.human_qc_criteria,
                }
            )
        for chain in pack.memory_chains:
            for cp in chain.turns:
                writer.writerow(
                    {
                        "id": cp.id,
                        "suite": chain.suite,
                        "workspace": chain.workspace,
                        "category": cp.phase,
                        "model": chain.model,
                        "turn_number": str(cp.turn_number),
                        "paper_titles": " | ".join(chain.paper_titles),
                        "arxiv_ids": " | ".join(chain.arxiv_ids),
                        "folder_name": chain.folder_name or "",
                        "prompt": cp.prompt,
                        "expected_facts": " | ".join(
                            cp.expected_retained_constraints + cp.expected_retained_findings
                        ),
                        "forbidden_claims": " | ".join(cp.forbidden_stale_constraints),
                        "expected_qc_verdict": "PASS",
                        "expected_qc_error_category": "",
                        "human_qc_criteria": cp.human_qc_criteria,
                    }
                )


if __name__ == "__main__":
    loaded = load_golden_suites("all")
    export_qc_catalog(loaded, EVALS_DIR)
    print(
        f"Exported QC catalog: {len(loaded.cases)} cases, "
        f"{len(loaded.memory_chains)} chains, {loaded.total_checkpoints} checkpoints"
    )
