"""Automated Architectural Boundary & Mechanical Enforcement Tests.

Enforces:
1. Pure Hexagonal Domain Boundary: packages/core domain & ports must not import
   infrastructure, database, web frameworks, or apps.api.
2. Zero Legacy Artifacts: Banned strings (aiosqlite, sqlite3, neo4j, ComparisonMatrix, DeBERTa)
   must not exist in Python production code.
3. Harness Integrity: Root AGENTS.md symlink, .agents constitution, and core skills.
"""

from __future__ import annotations

import ast
import os
import re
from pathlib import Path
from urllib.parse import unquote

ROOT_DIR = Path(__file__).resolve().parent.parent.parent.parent


BANNED_MODULES = {
    "apps",
    "apps.api",
    "api",
    "fastapi",
    "starlette",
    "sqlalchemy",
    "sqlmodel",
    "alembic",
    "redis",
    "aioredis",
    "fitz",
    "pymupdf",
    "httpx",
    "aiohttp",
    "requests",
    "aiofiles",
    "e2b",
    "langfuse",
    "openai",
}


def is_banned_import(mod_name: str) -> bool:
    top_pkg = mod_name.split(".")[0]
    return (
        top_pkg in BANNED_MODULES
        or mod_name in BANNED_MODULES
        or any(mod_name == m or mod_name.startswith(f"{m}.") for m in BANNED_MODULES)
    )


def check_ast_violations(source: str, filename: str = "core/domain/entity.py") -> list[str]:
    tree = ast.parse(source, filename=filename)
    violations: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if is_banned_import(alias.name):
                    violations.append(f"{filename}:{node.lineno}: import {alias.name}")
        elif isinstance(node, ast.ImportFrom):
            if node.module and is_banned_import(node.module):
                violations.append(f"{filename}:{node.lineno}: from {node.module} import ...")
    return violations


def test_hexagonal_checker_catches_apps_api_submodules():
    source = "from apps.api.models import DocumentModel\nimport apps.api.db"
    violations = check_ast_violations(source)
    assert len(violations) == 2


def test_hexagonal_boundary_pure_domain():
    """Validates that packages/core domain and ports do not import framework/infra packages."""
    core_src = ROOT_DIR / "packages" / "core" / "src" / "core"
    scan_dirs = [core_src / "domain", core_src / "ports"]

    violations: list[str] = []

    for scan_dir in scan_dirs:
        if not scan_dir.exists():
            continue
        for py_file in scan_dir.rglob("*.py"):
            source = py_file.read_text(encoding="utf-8")
            violations.extend(
                check_ast_violations(source, filename=str(py_file.relative_to(ROOT_DIR)))
            )

    assert not violations, "Hexagonal architecture violation(s) detected in core:\n" + "\n".join(
        violations
    )


def test_banned_legacy_artifacts():
    """Scans Python production code to ensure obsolete 5-pillar artifacts do not exist."""
    search_dirs = [
        ROOT_DIR / "apps" / "api" / "src",
        ROOT_DIR / "packages" / "core" / "src",
    ]

    banned_keywords = [
        "aiosqlite",
        "sqlite3",
        "neo4j",
        "ComparisonMatrix",
        "DeBERTa",
    ]

    violations: list[str] = []

    for sdir in search_dirs:
        for py_file in sdir.rglob("*.py"):
            lines = py_file.read_text(encoding="utf-8").splitlines()
            for line_no, line in enumerate(lines, 1):
                # Ignore comment-only lines if any
                stripped = line.strip()
                if stripped.startswith("#"):
                    continue
                for kw in banned_keywords:
                    if kw in line:
                        violations.append(
                            f"{py_file.relative_to(ROOT_DIR)}:{line_no}: contains banned keyword '{kw}' -> {stripped}"
                        )

    assert not violations, (
        "Banned legacy artifact(s) found in production Python code:\n" + "\n".join(violations)
    )


def test_agent_harness_integrity():
    """Validates the structure and constraints of the Repo-Owned Agent Harness."""
    # 1. Root symlink check
    root_agents = ROOT_DIR / "AGENTS.md"
    assert root_agents.is_symlink(), "Root AGENTS.md must be a symlink to .agents/AGENTS.md"
    resolved_target = os.readlink(root_agents)
    assert resolved_target in [".agents/AGENTS.md", str(ROOT_DIR / ".agents" / "AGENTS.md")]

    # 2. Constitution length constraint (< 200 lines)
    target_agents = ROOT_DIR / ".agents" / "AGENTS.md"
    assert target_agents.exists(), ".agents/AGENTS.md does not exist"
    lines = target_agents.read_text(encoding="utf-8").splitlines()
    assert len(lines) <= 200, f".agents/AGENTS.md is too long ({len(lines)} lines; max 200 allowed)"

    # 3. Architecture principles check
    arch_doc = ROOT_DIR / ".agents" / "ARCHITECTURE_PRINCIPLES.md"
    assert arch_doc.exists(), ".agents/ARCHITECTURE_PRINCIPLES.md does not exist"
    arch_content = arch_doc.read_text(encoding="utf-8")
    assert "pgvector" in arch_content
    assert "Redis 7" in arch_content
    assert "Lục Giác" in arch_content or "Hexagonal" in arch_content

    # 4. Core Skills check
    core_skills = [
        "verischolar-backend",
        "verischolar-frontend",
        "verischolar-tdd",
        "agent-maintenance",
        "langfuse-observability",
    ]
    for skill in core_skills:
        skill_doc = ROOT_DIR / ".agents" / "skills" / skill / "SKILL.md"
        assert skill_doc.exists(), f"Core skill '{skill}' is missing at {skill_doc}"

    maint_doc = (ROOT_DIR / ".agents" / "skills" / "agent-maintenance" / "SKILL.md").read_text(
        encoding="utf-8"
    )
    assert "Locked Anti-Recurrence Registry" in maint_doc, (
        "agent-maintenance/SKILL.md must include Locked Anti-Recurrence Registry (/learn protocol)"
    )
    for stale_ref in ("docs/PRD/", "docs/HANDOFF.md", "report-datn/", ".agents/hooks.json"):
        assert stale_ref not in maint_doc, (
            f"agent-maintenance/SKILL.md still references pruned artifact '{stale_ref}'"
        )
    assert "CLSILatexCompiler" in arch_content, (
        ".agents/ARCHITECTURE_PRINCIPLES.md must reflect CLSILatexCompiler alongside E2B"
    )

    # 4b. Anti-Amnesia North Star, Scoped Rules & Clean Skill Models check
    north_star = ROOT_DIR / "docs" / "PRODUCT_NORTH_STAR.md"
    assert north_star.exists(), "docs/PRODUCT_NORTH_STAR.md is missing"

    north_star_text = north_star.read_text(encoding="utf-8")
    for token in (
        "gpt-6-luna",
        "gpt-6.1-terra",
        "gpt-6.1-sol",
        "gpt-6-astra",
        "SocraticAssistant",
        "GraphAgent",
        "LatexCoauthorAgent",
    ):
        assert token in north_star_text, f"docs/PRODUCT_NORTH_STAR.md missing '{token}'"

    for scoped_agents in (
        ROOT_DIR / "apps" / "api" / "AGENTS.md",
        ROOT_DIR / "apps" / "web" / "AGENTS.md",
    ):
        assert scoped_agents.exists(), f"Missing scoped rules file: {scoped_agents}"
        assert len(scoped_agents.read_text(encoding="utf-8").splitlines()) <= 60

    for skill_name in ("verischolar-backend", "verischolar-frontend"):
        skill_text = (ROOT_DIR / ".agents" / "skills" / skill_name / "SKILL.md").read_text(
            encoding="utf-8"
        )
        assert "gpt-6-luna" in skill_text, f"{skill_name}/SKILL.md must document gpt-6-luna"
        assert (
            "Primary (`gpt-4o" not in skill_text and "Nhóm chính (`gpt-4o-mini" not in skill_text
        ), f"{skill_name}/SKILL.md still promotes legacy gpt-4o primary models"

    # 5. Developer scripts check
    setup_sh = ROOT_DIR / "scripts" / "dev" / "setup.sh"
    seed_py = ROOT_DIR / "scripts" / "dev" / "seed.py"
    assert setup_sh.exists(), "scripts/dev/setup.sh is missing"
    assert os.access(setup_sh, os.X_OK), "scripts/dev/setup.sh is not executable"
    assert seed_py.exists(), "scripts/dev/seed.py is missing"
    assert os.access(seed_py, os.X_OK), "scripts/dev/seed.py is not executable"


def test_no_absolute_file_urls_in_markdown():
    """Validates that markdown documents do not contain absolute machine URLs like file:///home/ or ](file:///."""
    scan_dirs = [
        ROOT_DIR / "docs",
        ROOT_DIR / ".agents",
    ]
    markdown_files: list[Path] = []
    for sdir in scan_dirs:
        if sdir.exists():
            markdown_files.extend(sdir.rglob("*.md"))
    for root_md in ROOT_DIR.glob("*.md"):
        markdown_files.append(root_md)

    banned_link_patterns = [
        "file:///home/",
        "file:///Users/",
        "file:///root/",
        "](file:///",
    ]

    violations: list[str] = []
    for md_file in markdown_files:
        rel_posix = md_file.relative_to(ROOT_DIR).as_posix()
        if rel_posix.startswith(("docs/superpowers/", ".agents/teamwork/", ".agents/plugins/")):
            continue
        try:
            lines = md_file.read_text(encoding="utf-8").splitlines()
        except UnicodeDecodeError:
            continue
        for line_no, line in enumerate(lines, 1):
            for pattern in banned_link_patterns:
                if pattern in line:
                    rel_path = md_file.relative_to(ROOT_DIR)
                    violations.append(
                        f"{rel_path}:{line_no}: contains banned link pattern '{pattern}' -> {line.strip()}"
                    )

    assert not violations, (
        "Forbidden absolute file:/// URLs found in markdown documents:\n" + "\n".join(violations)
    )


def test_no_broken_relative_links_in_markdown():
    """Validates that all relative markdown links in docs/, .agents/, and root *.md resolve to existing files."""
    scan_dirs = [ROOT_DIR / "docs", ROOT_DIR / ".agents"]
    markdown_files: list[Path] = []
    for sdir in scan_dirs:
        if sdir.exists():
            markdown_files.extend(sdir.rglob("*.md"))
    markdown_files.extend(ROOT_DIR.glob("*.md"))
    for extra_md in (
        ROOT_DIR / "apps" / "api" / "AGENTS.md",
        ROOT_DIR / "apps" / "web" / "AGENTS.md",
        ROOT_DIR / "apps" / "api" / "README.md",
        ROOT_DIR / "apps" / "web" / "README.md",
        ROOT_DIR / "scripts" / "README.md",
    ):
        if extra_md.is_file():
            markdown_files.append(extra_md)

    link_re = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
    violations: list[str] = []

    for md_file in markdown_files:
        rel_posix = md_file.relative_to(ROOT_DIR).as_posix()
        # Skip gitignored local scratch directories (superpowers plans/specs, teamwork scratch)
        if rel_posix.startswith(("docs/superpowers/", ".agents/teamwork/", ".agents/plugins/")):
            continue
        text = md_file.read_text(encoding="utf-8")
        text_no_code = re.sub(r"```.*?```", "", text, flags=re.DOTALL)
        for match in link_re.finditer(text_no_code):
            target = match.group(1).strip()
            if target.startswith(("http://", "https://", "mailto:", "#", "conversation://")):
                continue
            target_path = unquote(target.split("#")[0].strip())
            if not target_path or "superpowers" in target_path or ".superpowers" in target_path:
                continue
            resolved = (md_file.resolve().parent / target_path).resolve()
            if not resolved.exists():
                violations.append(
                    f"{md_file.relative_to(ROOT_DIR)} -> broken relative link '{target}'"
                )

    assert not violations, "Broken relative markdown links detected:\n" + "\n".join(violations)


def test_deployment_configs_and_nginx_sse_routes():
    """Validates Nginx SSE unbuffered routing, Dockerfile.api uv sync/CAS volume, 2-tier CI, and CD deploy scripts."""
    nginx_files = [
        ROOT_DIR / "deploy" / "nginx" / "production-host.conf",
        ROOT_DIR / "deploy" / "nginx" / "verischolar.conf",
    ]
    required_sse_fragments = [
        "context-table:stream",
        "library/graph:query",
        "drafts/.*/chat:stream",
        "summary:stream",
        "proxy_buffering off;",
    ]
    for nf in nginx_files:
        assert nf.exists(), f"Missing Nginx config: {nf}"
        content = nf.read_text(encoding="utf-8")
        for frag in required_sse_fragments:
            assert frag in content, (
                f"{nf.relative_to(ROOT_DIR)} missing required SSE fragment '{frag}'"
            )

    dockerfile_api = ROOT_DIR / "deploy" / "Dockerfile.api"
    assert dockerfile_api.exists(), "deploy/Dockerfile.api is missing"
    df_text = dockerfile_api.read_text(encoding="utf-8")
    assert "uv sync" in df_text, "deploy/Dockerfile.api must use 'uv sync' for deterministic builds"
    assert "/app/data/cas" in df_text, "deploy/Dockerfile.api must declare /app/data/cas volume"

    ci_yml = ROOT_DIR / ".github" / "workflows" / "ci.yml"
    ci_text = ci_yml.read_text(encoding="utf-8")
    assert "pgvector/pgvector:0.8.6-pg18" in ci_text, (
        "ci.yml must include pgvector service container"
    )
    assert "redis:7-alpine" in ci_text, "ci.yml must include redis:7-alpine service container"
    assert "tectonic" not in ci_text.lower(), "ci.yml must not install legacy Tectonic compiler"

    for script_name in ("deploy_production.sh", "deploy_web.sh"):
        script_path = ROOT_DIR / "scripts" / script_name
        assert script_path.exists(), f"Missing deployment script: scripts/{script_name}"
        assert os.access(script_path, os.X_OK), (
            f"scripts/{script_name} must be executable (chmod +x)"
        )


def test_mermaid_diagrams_are_human_centric_paper_grade():
    """Enforces that Mermaid diagrams in living documentation remain clean, readable, and free of raw code extensions or HTML tags."""
    doc_candidates = [
        ROOT_DIR / "docs" / "ARCHITECTURE.md",
        ROOT_DIR / "README.md",
        ROOT_DIR / "README.vi.md",
    ]
    doc_files = [f for f in doc_candidates if f.exists()]
    assert doc_files, "Expected living documentation files to exist"

    mermaid_re = re.compile(r"```mermaid\n(.*?)```", re.DOTALL)
    banned_tokens_in_mermaid = (
        ".tsx",
        ".ts",
        ".py",
        ".sh",
        "<b>",
        "</b>",
        "<br/>",
        "<br>",
        "subgraph CoreTests",
    )

    violations: list[str] = []
    total_blocks = 0

    for doc_file in doc_files:
        text = doc_file.read_text(encoding="utf-8")
        blocks = mermaid_re.findall(text)
        rel_path = doc_file.relative_to(ROOT_DIR)
        for idx, block in enumerate(blocks, 1):
            total_blocks += 1
            for token in banned_tokens_in_mermaid:
                if token in block:
                    violations.append(
                        f"{rel_path} (Mermaid block #{idx}): contains banned clutter token '{token}'"
                    )

    assert total_blocks >= 2, (
        f"Expected at least 2 Mermaid diagrams across living docs, found {total_blocks}"
    )
    assert not violations, "Mermaid diagrams violated clean documentation standards:\n" + "\n".join(
        violations
    )


def test_no_engineering_brag_or_forbidden_copy_in_frontend():
    """Enforces ERR-05 & AGENTS.md Rule 6: Absolute prohibition of engineering brag,

    internal technical jargon (AES-256, ISO 32000-1, Zero-Retention), or bulky title badges
    in user-facing frontend code (apps/web/src).
    """
    web_src = ROOT_DIR / "apps" / "web" / "src"
    if not web_src.exists():
        return

    banned_ui_terms = (
        "ISO 32000-1",
        "AES-256",
        "Zero-Retention",
        "Zero Data Retention",
        "Học giả đã xác thực",
        "Nhà Nghiên Cứu",
        "Nhà nghiên cứu Khoa học",
        "• Đang hoạt động",
        "bits)",
        "Độ an toàn:",
        "Overleaf-grade",
        "Truy vấn dữ liệu mở",
        "arXiv • Semantic Scholar • Exa",
        "BÀI BÁO TIÊU BIỂU",
        "Kho tài liệu mở",
        "Chưa rõ tác giả",
        "Tra cứu bài báo khoa học",
    )

    violations: list[str] = []
    for code_file in web_src.rglob("*"):
        if code_file.suffix not in (".tsx", ".ts"):
            continue
        # Skip node_modules or dist if any
        if any(part in code_file.parts for part in ("node_modules", "dist", ".cache")):
            continue

        text = code_file.read_text(encoding="utf-8")
        for term in banned_ui_terms:
            if term in text:
                rel_path = code_file.relative_to(ROOT_DIR)
                violations.append(
                    f"{rel_path}: contains banned engineering-brag/verbose copy '{term}'"
                )

    assert not violations, (
        "Forbidden engineering-centric or verbose UI copy detected in apps/web/src:\n"
        + "\n".join(violations)
    )


def test_no_unmanaged_langfuse_clients():
    """Enforces singleton Langfuse initialization exclusively inside ai_tracing_service.py."""
    api_src = ROOT_DIR / "apps" / "api" / "src"
    allowed = {Path("apps/api/src/api/services/ai_tracing_service.py")}
    violations: list[str] = []

    for py_file in api_src.rglob("*.py"):
        rel = py_file.relative_to(ROOT_DIR)
        if rel in allowed:
            continue
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(rel))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                func = node.func
                call_name = (
                    func.id
                    if isinstance(func, ast.Name)
                    else (func.attr if isinstance(func, ast.Attribute) else None)
                )
                if call_name == "Langfuse":
                    violations.append(
                        f"{rel}:{node.lineno}: direct Langfuse() instantiation outside ai_tracing_service.py"
                    )

    assert not violations, (
        "Unmanaged Langfuse() client instantiation detected (use get_ai_tracing_service()):\n"
        + "\n".join(violations)
    )


def test_no_unmanaged_openai_clients():
    """Enforces OpenAI client creation exclusively through openai_client_factory.py."""
    api_src = ROOT_DIR / "apps" / "api" / "src"
    allowed_files = {
        Path("apps/api/src/api/services/openai_client_factory.py"),
    }
    violations: list[str] = []

    for py_file in api_src.rglob("*.py"):
        rel = py_file.relative_to(ROOT_DIR)
        if rel in allowed_files or "scripts" in rel.parts:
            continue
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(rel))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                func = node.func
                call_name = (
                    func.id
                    if isinstance(func, ast.Name)
                    else (func.attr if isinstance(func, ast.Attribute) else None)
                )
                if call_name in {"AsyncOpenAI", "OpenAI"}:
                    violations.append(
                        f"{rel}:{node.lineno}: direct {call_name}() instantiation outside openai_client_factory.py"
                    )

    assert not violations, (
        "Unmanaged OpenAI client instantiation detected (use openai_client_factory):\n"
        + "\n".join(violations)
    )


def test_no_empty_theater_spans():
    """Blocks 0ms post-hoc theater spans (`with ai_tracing.span(...): pass`)."""
    api_src = ROOT_DIR / "apps" / "api" / "src"
    span_methods = {"trace", "span", "generation", "tool", "retriever", "embedding", "guardrail"}
    violations: list[str] = []

    for py_file in api_src.rglob("*.py"):
        rel = py_file.relative_to(ROOT_DIR)
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(rel))
        for node in ast.walk(tree):
            if isinstance(node, (ast.With, ast.AsyncWith)):
                if len(node.body) == 1 and isinstance(node.body[0], ast.Pass):
                    for item in node.items:
                        ctx = item.context_expr
                        if (
                            isinstance(ctx, ast.Call)
                            and isinstance(ctx.func, ast.Attribute)
                            and ctx.func.attr in span_methods
                        ):
                            violations.append(
                                f"{rel}:{node.lineno}: empty 0ms theater span `{ctx.func.attr}(...)`"
                            )

    assert not violations, (
        "0ms post-hoc theater span(s) detected (wrap real execution inside span context):\n"
        + "\n".join(violations)
    )
