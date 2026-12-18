"""Extract official HUMG and Khoa CNTT logos for slides-datn."""

from __future__ import annotations

import shutil
import zipfile
from pathlib import Path


def extract_official_logos(repo_root: Path) -> dict[str, Path]:
    """Extract Khoa CNTT logo from template PPTX and copy HUMG logo."""
    logos_dir = repo_root / "slides-datn" / "assets" / "logos"
    logos_dir.mkdir(parents=True, exist_ok=True)

    humg_src = repo_root / "report-datn" / "figures" / "logos" / "logo_humg.png"
    humg_dst = logos_dir / "logo_humg.png"
    shutil.copy2(humg_src, humg_dst)

    pptx_path = repo_root / "Mau trinh bay Slide DATN - Khoa CNTT.pptx"
    cntt_dst = logos_dir / "logo_khoa_cntt.png"
    with zipfile.ZipFile(pptx_path, "r") as archive:
        cntt_dst.write_bytes(archive.read("ppt/media/image5.png"))

    return {"logo_humg": humg_dst, "logo_khoa_cntt": cntt_dst}


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[2]
    extracted = extract_official_logos(root)
    for key, out_path in extracted.items():
        print(f"{key}: {out_path.relative_to(root)} ({out_path.stat().st_size} bytes)")
