import json
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SLIDES_DIR = REPO_ROOT / "slides-datn"


def test_official_logos_extracted():
    humg = SLIDES_DIR / "assets" / "logos" / "logo_humg.png"
    cntt = SLIDES_DIR / "assets" / "logos" / "logo_khoa_cntt.png"
    assert humg.exists() and humg.stat().st_size > 1000
    assert cntt.exists() and cntt.stat().st_size > 1000
    assert humg.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert cntt.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_verify_slides_rejects_rule_violations(tmp_path: Path):
    bad_html = tmp_path / "bad.html"
    long_text = "Chunking Hybrid Search Retrieval " * 60
    bad_html.write_text(
        f"""<!DOCTYPE html><html><head><style>
        .slide {{ width:1920px; height:1080px; font-size:18px; }}
        .level-1 {{ font-size:20px; line-height:28px; width:600px; }}
        </style></head><body>
        <section class="slide active" data-kind="content" data-section="1">
          <h2 class="slide-title" style="font-size:30px;">Bad Title</h2>
          <p class="content-line level-1">{long_text} gpt-4o Redis PostgreSQL</p>
          <div class="figure-box"><img src="missing.svg" alt="bad" /></div>
        </section>
        <script type="module" src="x.js"></script>
        </body></html>""",
        encoding="utf-8",
    )
    proc = subprocess.run(
        [
            "node",
            str(SLIDES_DIR / "scripts" / "verify_slides.mjs"),
            "--html",
            str(bad_html),
            "--json",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode != 0
    report = json.loads(proc.stdout)
    assert report["passed"] is False
    joined = " | ".join(report["errors"]).lower()
    assert "forbidden" in joined
    assert "module" in joined
    assert "print" in joined
    assert "line" in joined
    assert "font" in joined
