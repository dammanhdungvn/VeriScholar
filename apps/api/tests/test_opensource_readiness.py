import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent.parent.parent


def test_oss_community_governance_files_and_metadata_exist():
    required_files = [
        "README.md",
        "README.vi.md",
        "CHANGELOG.md",
        "CONTRIBUTING.md",
        "CODE_OF_CONDUCT.md",
        "SECURITY.md",
        "docs/ARCHITECTURE.md",
        "docs/DATABASE_ERD.md",
        "docs/PRODUCT_NORTH_STAR.md",
        "docs/README.md",
        "docs/assets/dashboard.png",
        "docs/assets/paper-discovery.png",
        "docs/assets/deep-reading.png",
        "docs/assets/knowledge-graph.png",
        "docs/assets/study-notes.png",
        "docs/assets/my-library.png",
        "docs/assets/writing-studio.png",
        "docs/assets/byok-settings.png",
        "docs/assets/langfuse-tracing.png",
        ".github/PULL_REQUEST_TEMPLATE.md",
        ".github/ISSUE_TEMPLATE/bug_report.yml",
        ".github/ISSUE_TEMPLATE/feature_request.yml",
        ".github/ISSUE_TEMPLATE/config.yml",
    ]
    missing = [f for f in required_files if not (ROOT_DIR / f).is_file()]
    assert not missing, f"Missing open-source governance/template files: {missing}"

    pkg = json.loads((ROOT_DIR / "package.json").read_text(encoding="utf-8"))
    assert pkg["license"] == "MIT"
    assert "verify.sh" in pkg["scripts"]["test"]
    assert "seed.py" in pkg["scripts"]["seed"]

    readme_en = (ROOT_DIR / "README.md").read_text(encoding="utf-8")
    for required in (
        "README.vi.md",
        "CONTRIBUTING.md",
        "SECURITY.md",
        "CHANGELOG.md",
        "docs/ARCHITECTURE.md",
        "docs/assets/deep-reading.png",
        "docs/assets/knowledge-graph.png",
        "docs/assets/writing-studio.png",
        "docker compose up --build",
        "docker-compose.prebuilt.yml",
        "docker-compose.dev.yml",
    ):
        assert required in readme_en, f"README.md missing expected content '{required}'"
    for stale in ("apps/api/.env.example", "BGE-M3", "--profile full", "report-datn/"):
        assert stale not in readme_en, f"README.md still contains stale reference '{stale}'"

    readme_vi = (ROOT_DIR / "README.vi.md").read_text(encoding="utf-8")
    for required in (
        "README.md",
        "docs/assets/deep-reading.png",
        "docs/assets/knowledge-graph.png",
        "docs/assets/writing-studio.png",
        "docker compose up --build",
        "docker-compose.prebuilt.yml",
        "docker-compose.dev.yml",
    ):
        assert required in readme_vi, f"README.vi.md missing expected content '{required}'"


def test_oss_hygiene_no_personal_defaults_in_configs_or_templates():
    import os

    os.environ.pop("APP_PUBLIC_URL", None)
    from api.core.config import Settings

    s = Settings(_env_file=None, ENVIRONMENT="test")
    assert s.APP_PUBLIC_URL == "http://localhost:5173"
    assert not (ROOT_DIR / "apps" / "api" / ".env.example").exists()

    env_example = (ROOT_DIR / ".env.example").read_text(encoding="utf-8")
    assert "verischolar.duckdns.org" not in env_example
    assert "LLM_PROVIDER=mock" in env_example
    assert "OPENAI_MODEL=gpt-6-luna" in env_example
    assert "LANGFUSE_ENABLED=false" in env_example
    assert "EXA_API_KEY=" in env_example
    assert "BYOK_ENCRYPTION_KEY=" in env_example

    files_to_scrub = [
        "apps/api/src/api/services/email_service.py",
        "apps/api/src/api/templates/email_templates.py",
        "scripts/dev/seed_landmark_papers.py",
        "apps/api/src/api/scripts/seed_large_library.py",
        "deploy/nginx/production-host.conf",
        "apps/web/src/features/auth/components/SocialConnectModal.tsx",
    ]
    banned_personal_markers = ("dungdam.gg15@gmail.com", "verischolar.duckdns.org", "48.193.46.15")
    for rel in files_to_scrub:
        content = (ROOT_DIR / rel).read_text(encoding="utf-8")
        for marker in banned_personal_markers:
            assert marker not in content, f"{rel} still contains personal default '{marker}'"

    cd_yml = (ROOT_DIR / ".github" / "workflows" / "cd.yml").read_text(encoding="utf-8")
    assert "github.repository ==" in cd_yml
    assert "verischolar.duckdns.org" not in cd_yml


def test_oss_hygiene_no_personal_markers_repo_wide():
    """Ensures zero personal emails/domains/IPs and zero thesis/VPS artifacts are tracked on main."""
    banned_prefixes = (
        "report-datn/",
        "slides-datn/",
        "docs/PRD/",
        "docs/specs/",
        "docs/HANDOFF.md",
        "docs/THESIS_DEFENSE_GUIDE.md",
        "docs/THESIS_OUTLINE_MAPPING.md",
        "scripts/deploy_to_vps.sh",
        "scripts/sync_db_to_vps.py",
    )
    tracked = subprocess.run(
        ["git", "ls-files"],
        cwd=ROOT_DIR,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()

    leftover = [
        rel
        for rel in tracked
        if any(rel == prefix or rel.startswith(prefix) for prefix in banned_prefixes)
    ]
    assert not leftover, f"Non-product thesis/VPS artifacts still tracked on main: {leftover[:10]}"

    banned_markers = ("dungdam.gg15@gmail.com", "verischolar.duckdns.org", "48.193.46.15")
    violations: list[str] = []
    self_rel = "apps/api/tests/test_opensource_readiness.py"
    for rel in tracked:
        if rel == self_rel:
            continue
        file_path = ROOT_DIR / rel
        if not file_path.is_file():
            continue
        try:
            content = file_path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for marker in banned_markers:
            if marker in content:
                violations.append(f"{rel}: contains personal marker '{marker}'")

    assert not violations, "Personal markers detected in tracked files:\n" + "\n".join(violations)


def test_settings_honors_cas_storage_root_env(monkeypatch, tmp_path):
    from api.core.config import Settings

    monkeypatch.setenv("CAS_STORAGE_ROOT", str(tmp_path / "cas"))
    s = Settings(_env_file=None, ENVIRONMENT="test")
    assert s.STORAGE_DIR == tmp_path / "cas"


def test_seed_script_uses_settings_storage_dir_and_start_script_supports_seed():
    seed_code = (ROOT_DIR / "scripts" / "dev" / "seed.py").read_text(encoding="utf-8")
    assert "settings.STORAGE_DIR" in seed_code
    assert "--if-empty" in seed_code

    makefile = (ROOT_DIR / "Makefile").read_text(encoding="utf-8")
    assert "\nseed:" in makefile

    res = subprocess.run(
        ["bash", str(ROOT_DIR / "scripts" / "start-project.sh"), "--help"],
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0
    assert "--seed" in res.stdout


def test_seed_bert_title_matches_landmark_seeder():
    seed_code = (ROOT_DIR / "scripts" / "dev" / "seed.py").read_text(encoding="utf-8")
    seeder_code = (
        ROOT_DIR / "apps" / "api" / "src" / "api" / "services" / "landmark_papers_seeder.py"
    ).read_text(encoding="utf-8")
    canonical_bert = (
        "BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding"
    )
    assert canonical_bert in seeder_code
    assert canonical_bert in seed_code, (
        "scripts/dev/seed.py BERT title must match landmark_papers_seeder.py to prevent duplicate rows"
    )


def test_docker_multimode_compose_and_dockerfile_configuration():
    import os

    entrypoint = ROOT_DIR / "deploy" / "entrypoint.sh"
    assert entrypoint.is_file(), "deploy/entrypoint.sh is missing"
    assert os.access(entrypoint, os.X_OK), "deploy/entrypoint.sh must be executable"
    ep_text = entrypoint.read_text(encoding="utf-8")
    assert "api.db.init_db" in ep_text
    assert "scripts/dev/seed.py --if-empty --with-landmark" in ep_text

    df_api = (ROOT_DIR / "deploy" / "Dockerfile.api").read_text(encoding="utf-8")
    assert "ARG INSTALL_TEXLIVE=false" in df_api
    assert "texlive-xetex" in df_api
    assert "lmodern" in df_api
    assert "texlive-lang-other" in df_api
    assert "fonts-liberation" in df_api or "fonts-dejavu-core" in df_api
    assert "HEALTHCHECK" in df_api
    assert "USER appuser" in df_api
    assert 'ENTRYPOINT ["/app/deploy/entrypoint.sh"]' in df_api
    assert "/app/data/cas" in df_api
    assert "COPY data/papers ./data/papers" in df_api

    df_web = (ROOT_DIR / "deploy" / "Dockerfile.web").read_text(encoding="utf-8")
    assert "AS dev" in df_web
    assert "AS builder" in df_web
    assert "HEALTHCHECK" in df_web
    assert "deploy/nginx/verischolar.conf" in df_web

    compose_txt = (ROOT_DIR / "docker-compose.yml").read_text(encoding="utf-8")
    assert 'profiles: ["full"]' not in compose_txt
    assert "required: false" in compose_txt
    assert "INSTALL_TEXLIVE: ${INSTALL_TEXLIVE:-true}" in compose_txt
    assert "verischolar-cas-data:/app/data/cas" in compose_txt
    assert "service_healthy" in compose_txt

    for rel in (
        "docker-compose.dev.yml",
        "docker-compose.infra.yml",
        "docker-compose.prebuilt.yml",
        ".github/workflows/docker.yml",
    ):
        assert (ROOT_DIR / rel).is_file(), f"Missing multi-mode Docker file: {rel}"

    dev_compose = (ROOT_DIR / "docker-compose.dev.yml").read_text(encoding="utf-8")
    assert "- /app/node_modules" in dev_compose
    assert "verischolar-web-node-modules" not in dev_compose

    docker_wf = (ROOT_DIR / ".github" / "workflows" / "docker.yml").read_text(encoding="utf-8")
    assert "ghcr.io" in docker_wf
    assert "INSTALL_TEXLIVE=true" in docker_wf
    assert "packages: write" in docker_wf
    assert "xelatex --version" in docker_wf
    assert "pdflatex --version" in docker_wf
    assert "latexmk -v" in docker_wf
    assert "kpsewhich lmodern.sty fontspec.sty vietnam.sty" in docker_wf

    vite_cfg = (ROOT_DIR / "apps" / "web" / "vite.config.ts").read_text(encoding="utf-8")
    assert "VITE_API_PROXY_TARGET" in vite_cfg

    if shutil.which("docker"):
        compose_checks = [
            ["docker", "compose", "config", "-q"],
            [
                "docker",
                "compose",
                "-f",
                "docker-compose.yml",
                "-f",
                "docker-compose.dev.yml",
                "config",
                "-q",
            ],
            ["docker", "compose", "-f", "docker-compose.infra.yml", "config", "-q"],
            ["docker", "compose", "-f", "docker-compose.prebuilt.yml", "config", "-q"],
        ]
        for cmd in compose_checks:
            res = subprocess.run(cmd, cwd=ROOT_DIR, capture_output=True, text=True)
            assert res.returncode == 0, f"{' '.join(cmd)} failed: {res.stderr}"


def test_database_erd_covers_live_tables_and_has_no_thesis_copy():
    erd_text = (ROOT_DIR / "docs" / "DATABASE_ERD.md").read_text(encoding="utf-8")
    assert "báo cáo đồ án" not in erd_text.lower()
    for table_name in (
        "session_threads",
        "paper_scratchpads",
        "lesson_folders",
        "study_lessons",
        "study_messages",
        "graph_messages",
        "chat_attachments",
        "assistant_message_feedback",
        "academic_catalog",
    ):
        assert table_name in erd_text, f"docs/DATABASE_ERD.md missing live table '{table_name}'"


@pytest.mark.asyncio
async def test_seed_database_inserts_chunks_with_user_id_and_populates_graph(
    db_session,
    monkeypatch,
    tmp_path,
):
    """Reproduces fresh-DB seeding via scripts/dev/seed.py against PostgreSQL constraints."""
    import importlib.util
    from contextlib import asynccontextmanager

    from api.core.config import settings
    from api.db.models.chunk import DocumentChunkModel
    from api.db.models.graph import GraphNodeModel
    from api.db.models.user import UserModel
    from sqlalchemy import delete, func, select

    seed_path = ROOT_DIR / "scripts" / "dev" / "seed.py"
    spec = importlib.util.spec_from_file_location("verischolar_dev_seed", seed_path)
    assert spec and spec.loader
    seed_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(seed_mod)

    # Clear dev user inside this rolled-back transaction so we exercise full fresh-user insertion
    existing = (
        await db_session.execute(
            select(UserModel).where(UserModel.email == "dev@verischolar.edu.vn")
        )
    ).scalar_one_or_none()
    if existing:
        await db_session.execute(delete(UserModel).where(UserModel.id == existing.id))
        await db_session.flush()

    class _NoCommitSessionProxy:
        def __init__(self, inner):
            self._inner = inner

        def __getattr__(self, name):
            return getattr(self._inner, name)

        async def commit(self):
            await self._inner.flush()

    @asynccontextmanager
    async def _fake_session_factory():
        yield _NoCommitSessionProxy(db_session)

    monkeypatch.setattr(seed_mod, "AsyncSessionLocal", _fake_session_factory)
    monkeypatch.setattr(settings, "STORAGE_DIR", tmp_path / "cas")

    await seed_mod.seed_database(if_empty=False, with_synthetic_fixtures=True)

    dev_user = (
        await db_session.execute(
            select(UserModel).where(UserModel.email == "dev@verischolar.edu.vn")
        )
    ).scalar_one_or_none()
    assert dev_user is not None, "seed_database failed to create dev@verischolar.edu.vn"

    chunk_count = (
        await db_session.execute(
            select(func.count(DocumentChunkModel.id)).where(
                DocumentChunkModel.user_id == dev_user.id
            )
        )
    ).scalar_one()
    assert chunk_count >= 5, f"Expected >=5 chunks with user_id populated, got {chunk_count}"

    node_count = (
        await db_session.execute(
            select(func.count(GraphNodeModel.id)).where(GraphNodeModel.user_id == dev_user.id)
        )
    ).scalar_one()
    assert node_count > 0, "Expected Knowledge Graph nodes seeded with --with-landmark"
