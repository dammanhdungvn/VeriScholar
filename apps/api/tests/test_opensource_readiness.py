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
