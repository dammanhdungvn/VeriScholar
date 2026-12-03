import json
import re
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import fitz

REPO_ROOT = Path(__file__).resolve().parents[2]
SLIDES_DIR = REPO_ROOT / "slides-datn"

EXPECTED_SVGS = [
    "01-llm-hallucination-problem.svg",
    "02-naive-rag-vs-hybrid-search.svg",
    "03-static-vs-agentic-rag.svg",
    "04-overall-ai-architecture.svg",
    "05-chunking-indexing-pipeline.svg",
    "06-hybrid-retrieval-rrf.svg",
    "07-agentic-rag-react-branches.svg",
    "08-self-reflection-grounding.svg",
    "09-live-demo-walkthrough.svg",
]

ARCHIFY_STEMS = [
    "04-overall-ai-architecture",
    "05-chunking-indexing-pipeline",
    "06-hybrid-retrieval-rrf",
    "07-agentic-rag-react-branches",
    "08-self-reflection-grounding",
]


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


def test_archify_ir_and_interactive_artifacts_exist_and_clean():
    forbidden = ("gpt-4o", "claude", "postgresql", "pgvector", "redis", "pdf parsing")
    for stem in ARCHIFY_STEMS:
        ir_path = SLIDES_DIR / "archify-ir" / f"{stem}.json"
        html_path = SLIDES_DIR / "archify-interactive" / f"{stem}.html"
        assert ir_path.exists(), f"Missing IR: {ir_path}"
        assert html_path.exists() and html_path.stat().st_size > 5000, (
            f"Missing interactive HTML: {html_path}"
        )
        ir_raw = ir_path.read_text(encoding="utf-8")
        json.loads(ir_raw)
        for bad in forbidden:
            assert bad not in ir_raw.lower(), f"Forbidden term {bad} in {ir_path}"

    react_ir = (
        (SLIDES_DIR / "archify-ir" / "07-agentic-rag-react-branches.json")
        .read_text(encoding="utf-8")
        .lower()
    )
    assert "hybrid" in react_ir and "search" in react_ir and "rewrite" in react_ir


def test_all_nine_svgs_have_valid_viewbox_and_clean_terms():
    forbidden_rx = re.compile(
        r"\b(gpt-4o(?:-mini)?|claude|postgresql|pgvector|redis|aes-256|sha-256|pdf\s+parsing)\b",
        re.IGNORECASE,
    )
    for name in EXPECTED_SVGS:
        svg_path = SLIDES_DIR / "assets" / "svg" / name
        assert svg_path.exists(), f"Missing SVG: {svg_path}"
        raw = svg_path.read_text(encoding="utf-8")
        root = ET.fromstring(raw)
        assert root.tag.endswith("svg")
        visible_text = " ".join(
            "".join(el.itertext()).strip()
            for el in root.iter()
            if el.tag.endswith(("text", "title", "desc"))
        )
        match = forbidden_rx.search(visible_text)
        assert match is None, f"Forbidden term {match.group(0)} in {name}"
        vb = [float(x) for x in root.attrib["viewBox"].replace(",", " ").split()]
        assert len(vb) == 4 and vb[2] >= 700 and vb[3] >= 360
        ratio = vb[2] / vb[3]
        assert 1.2 <= ratio <= 3.6, f"Extreme aspect ratio {ratio:.2f} in {name}"


def test_full_datn_deck_passes_khoa_cntt_and_thesis_invariants():
    index_html = SLIDES_DIR / "index.html"
    assert index_html.exists()
    proc = subprocess.run(
        [
            "node",
            str(SLIDES_DIR / "scripts" / "verify_slides.mjs"),
            "--html",
            str(index_html),
            "--json",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    report = json.loads(proc.stdout)
    assert proc.returncode == 0 and report["passed"] is True, f"Deck errors: {report.get('errors')}"
    assert report["slideCount"] == 15
    assert report["contentSlideCount"] == 13

    html_text = index_html.read_text(encoding="utf-8")
    for required in (
        "Đàm Mạnh Dũng",
        "2221050359",
        "ThS. Vũ Lan Phương",
        "ĐATN NGÀNH CÔNG NGHỆ THÔNG TIN",
        "80.56%",
        "83.33%",
        "94.44%",
        "97.75%",
        "93.32%",
        "1.15s",
        "Interactive Trace",
        "Slide Grid",
        "Print PDF",
    ):
        assert required in html_text, f"Missing required text in index.html: {required}"

    readme = (SLIDES_DIR / "README.md").read_text(encoding="utf-8")
    assert "file://" not in readme and "/home/" not in readme


def test_headless_chrome_print_to_pdf_produces_15_pages(tmp_path: Path):
    pdf_out = tmp_path / "slides.pdf"
    index_uri = (SLIDES_DIR / "index.html").resolve().as_uri()
    proc = subprocess.run(
        [
            "/usr/bin/google-chrome",
            "--headless=new",
            "--no-sandbox",
            "--disable-gpu",
            f"--print-to-pdf={pdf_out}",
            "--no-pdf-header-footer",
            index_uri,
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0 and pdf_out.exists(), proc.stderr
    with fitz.open(pdf_out) as doc:
        assert len(doc) == 15, f"Expected 15 printed PDF pages, got {len(doc)}"
        for idx, page in enumerate(doc):
            rect = page.rect
            ratio = rect.width / rect.height
            assert 1.70 <= ratio <= 1.85, f"Page {idx + 1} not 16:9: {rect}"
        assert "Đàm Mạnh Dũng" in doc[0].get_text()
        assert "94.44%" in doc[12].get_text()
        assert "THANK YOU!" in doc[14].get_text()


def test_archify_slide_svg_labels_are_projector_legible():
    """Critical #1: Node titles and sublabels inside 04..08.svg must be legible at 1920x1080."""
    html_text = (SLIDES_DIR / "index.html").read_text(encoding="utf-8")
    # Slides 6-10 must give diagrams full-width containers rather than narrow 600px+1fr split
    for stem in ARCHIFY_STEMS:
        svg_path = SLIDES_DIR / "assets" / "svg" / f"{stem}.svg"
        root = ET.fromstring(svg_path.read_text(encoding="utf-8"))
        vb = [float(x) for x in root.attrib["viewBox"].replace(",", " ").split()]
        vb_w, vb_h = vb[2], vb[3]
        # Full-width .figure-box.archify-h inner area is ~1744x535px on 1920x1080
        box_w = 1744.0 if "slide-body-split" not in html_text else 1068.0
        box_h = 535.0 if "slide-body-split" not in html_text else 600.0
        scale = min(box_w / vb_w, box_h / vb_h)

        node_font_sizes = [
            float(el.attrib["font-size"])
            for el in root.iter()
            if el.tag.endswith("text")
            and "data-node-label" in el.attrib
            and "font-size" in el.attrib
        ]
        assert node_font_sizes, f"No [data-node-label] found in {stem}.svg"
        min_effective_node_px = min(node_font_sizes) * scale
        assert min_effective_node_px >= 15.5, (
            f"{stem}.svg node label renders at {min_effective_node_px:.1f}px (< 15.5px projector floor)"
        )

        all_font_sizes = [
            float(el.attrib["font-size"])
            for el in root.iter()
            if el.tag.endswith("text") and "font-size" in el.attrib
        ]
        min_effective_any_px = min(all_font_sizes) * scale
        assert min_effective_any_px >= 11.5, (
            f"{stem}.svg smallest text renders at {min_effective_any_px:.1f}px (< 11.5px floor)"
        )


def test_all_slide_body_text_blocks_including_headings_have_cross_os_line_slack():
    """Important #1: Count all body text blocks (including .card-heading) <= 8 lines for cross-OS slack."""
    probe_js = """
    const fs = require('fs');
    const path = require('path');
    const { execFileSync } = require('child_process');
    const { pathToFileURL } = require('url');
    const htmlPath = path.resolve('slides-datn/index.html');
    const raw = fs.readFileSync(htmlPath, 'utf8');
    const script = `<script>window.addEventListener('load', () => {
      const stage = document.querySelector('.deck-stage');
      if (stage) stage.style.transform = 'none';
      const counts = [];
      document.querySelectorAll('.slide[data-kind="content"]').forEach((s, i) => {
        s.style.opacity = '1'; s.style.visibility = 'visible'; s.style.display = 'flex'; s.style.position = 'relative';
        let lines = 0;
        s.querySelectorAll('.content-line, .card-heading').forEach((el) => {
          const cs = getComputedStyle(el);
          const lh = parseFloat(cs.lineHeight) || (parseFloat(cs.fontSize) * 1.3);
          const h = el.getBoundingClientRect().height;
          if (h > 0) lines += Math.max(1, Math.round(h / lh));
        });
        counts.push({ slide: i + 1, lines });
      });
      const out = document.createElement('script');
      out.id = '__line_slack__'; out.type = 'application/json';
      out.textContent = JSON.stringify(counts);
      document.body.appendChild(out);
    });<\\/script>`;
    const tmp = path.join(path.dirname(htmlPath), '.slack-probe.html');
    fs.writeFileSync(tmp, raw.replace('</body>', script + '</body>'));
    try {
      const dom = execFileSync('/usr/bin/google-chrome', ['--headless=new','--no-sandbox','--disable-gpu','--window-size=1920,1080','--virtual-time-budget=1500','--dump-dom', pathToFileURL(tmp).href], { encoding: 'utf8' });
      const m = dom.match(/<script id="__line_slack__"[^>]*>([\\s\\S]*?)<\\/script>/);
      console.log(m[1]);
    } finally { if (fs.existsSync(tmp)) fs.unlinkSync(tmp); }
    """
    proc = subprocess.run(["node", "-e", probe_js], capture_output=True, text=True, check=True)
    counts = json.loads(proc.stdout)
    over = [item for item in counts if item["lines"] > 8]
    assert not over, f"Slides exceeding 8 total visual lines (including headings): {over}"


def test_archify_stage_and_lane_headers_have_no_duplicate_numbering():
    """Important #2: No '01 / 1. Input' or '01 / Branch 1' duplicated prefixes."""
    dup_rx = re.compile(r"\b0\d\s*/\s*(?:\d+\.|Branch\s+\d)", re.IGNORECASE)
    for stem in ARCHIFY_STEMS:
        svg_raw = (SLIDES_DIR / "assets" / "svg" / f"{stem}.svg").read_text(encoding="utf-8")
        root = ET.fromstring(svg_raw)
        visible_text = " | ".join(
            "".join(el.itertext()).strip()
            for el in root.iter()
            if el.tag.endswith("text") and "".join(el.itertext()).strip()
        )
        match = dup_rx.search(visible_text)
        assert match is None, f"Duplicate stage/lane numbering '{match.group(0)}' in {stem}.svg"


def test_deck_keyboard_handler_does_not_hijack_focused_buttons_or_open_grid():
    """Important #3: Space on focused button or ArrowRight while Grid is open must not advance slides."""
    probe_js = """
    const fs = require('fs');
    const path = require('path');
    const { execFileSync } = require('child_process');
    const { pathToFileURL } = require('url');
    const htmlPath = path.resolve('slides-datn/index.html');
    const raw = fs.readFileSync(htmlPath, 'utf8');
    const script = `<script>window.addEventListener('load', () => {
      const gridBtn = document.querySelector('[data-deck-action="grid"]');
      gridBtn.focus();
      gridBtn.dispatchEvent(new KeyboardEvent('keydown', { key: ' ', bubbles: true, cancelable: true }));
      const afterSpaceOnBtn = document.getElementById('deck-status').textContent;
      window.SlideDeck.toggleGrid(true);
      document.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true, cancelable: true }));
      const afterArrowInGrid = document.getElementById('deck-status').textContent;
      const out = document.createElement('script');
      out.id = '__kbd_probe__'; out.type = 'application/json';
      out.textContent = JSON.stringify({ afterSpaceOnBtn, afterArrowInGrid });
      document.body.appendChild(out);
    });<\\/script>`;
    const tmp = path.join(path.dirname(htmlPath), '.kbd-probe.html');
    fs.writeFileSync(tmp, raw.replace('</body>', script + '</body>'));
    try {
      const dom = execFileSync('/usr/bin/google-chrome', ['--headless=new','--no-sandbox','--disable-gpu','--window-size=1920,1080','--virtual-time-budget=1500','--dump-dom', pathToFileURL(tmp).href], { encoding: 'utf8' });
      const m = dom.match(/<script id="__kbd_probe__"[^>]*>([\\s\\S]*?)<\\/script>/);
      console.log(m[1]);
    } finally { if (fs.existsSync(tmp)) fs.unlinkSync(tmp); }
    """
    proc = subprocess.run(["node", "-e", probe_js], capture_output=True, text=True, check=True)
    res = json.loads(proc.stdout)
    assert res["afterSpaceOnBtn"] == "1 / 15", f"Space on focused button hijacked slide: {res}"
    assert res["afterArrowInGrid"] == "1 / 15", f"ArrowRight inside open Grid hijacked slide: {res}"


def test_qa_backup_drawer_is_separated_from_main_15_slides_and_print():
    """Q&A Backup drawer lives outside the 15 main slides and links all 5 Archify traces."""
    html_text = (SLIDES_DIR / "index.html").read_text(encoding="utf-8")
    assert 'id="qa-backup-overlay"' in html_text
    assert 'data-deck-action="backup"' in html_text
    for stem in ARCHIFY_STEMS:
        assert f"archify-interactive/{stem}.html" in html_text
    css_text = (SLIDES_DIR / "styles" / "presentation.css").read_text(encoding="utf-8")
    assert ".qa-backup-overlay" in css_text
