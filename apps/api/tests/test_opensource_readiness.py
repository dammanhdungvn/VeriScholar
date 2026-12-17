import json
import shutil
import subprocess
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent.parent


def test_oss_community_governance_files_and_metadata_exist():
    required_files = [
        "CONTRIBUTING.md",
        "CODE_OF_CONDUCT.md",
        "SECURITY.md",
        "docs/ARCHITECTURE.md",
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

    readme_text = (ROOT_DIR / "README.md").read_text(encoding="utf-8")
    assert "CONTRIBUTING.md" in readme_text
    assert "SECURITY.md" in readme_text
    assert "docs/ARCHITECTURE.md" in readme_text
    assert "apps/api/.env.example" not in readme_text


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


def test_docker_full_profile_and_dockerfile_api_configuration():
    df_api = (ROOT_DIR / "deploy" / "Dockerfile.api").read_text(encoding="utf-8")
    assert "ARG INSTALL_TEXLIVE=false" in df_api
    assert "/app/data/cas" in df_api
    assert "COPY scripts ./scripts" in df_api
    assert "COPY data/papers ./data/papers" in df_api

    compose_txt = (ROOT_DIR / "docker-compose.yml").read_text(encoding="utf-8")
    assert 'profiles: ["full"]' in compose_txt or "- full" in compose_txt
    assert "INSTALL_TEXLIVE" in compose_txt
    assert "verischolar-cas-data:/app/data/cas" in compose_txt

    if shutil.which("docker"):
        res = subprocess.run(
            ["docker", "compose", "--profile", "full", "config", "-q"],
            capture_output=True,
            text=True,
        )
        assert res.returncode == 0, f"docker compose --profile full config failed: {res.stderr}"
