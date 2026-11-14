import json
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
        "scripts/deploy_to_vps.sh",
        "scripts/sync_db_to_vps.py",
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
