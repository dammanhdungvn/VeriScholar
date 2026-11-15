"""Unit tests for DraftAssetSecurityValidator supporting PNG, JPEG, JPG, and WebP assets."""

import pytest
from core.domain.exceptions import MaliciousAssetContentError
from core.services.draft_asset_security import DraftAssetSecurityValidator


def test_validator_accepts_valid_png():
    validator = DraftAssetSecurityValidator()
    valid_png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 20
    ext = validator.validate_single_asset("figure.png", valid_png)
    assert ext == ".png"


def test_validator_accepts_valid_jpeg_and_jpg():
    validator = DraftAssetSecurityValidator()
    valid_jpeg = b"\xff\xd8\xff\xe0" + b"\x00" * 20

    ext_jpeg = validator.validate_single_asset("img-0.jpeg", valid_jpeg)
    assert ext_jpeg == ".jpeg"

    ext_jpg = validator.validate_single_asset("img-1.jpg", valid_jpeg)
    assert ext_jpg == ".jpg"


def test_validator_accepts_valid_webp():
    validator = DraftAssetSecurityValidator()
    valid_webp = b"RIFF" + b"\x00\x00\x00\x10" + b"WEBP" + b"\x00" * 10
    ext = validator.validate_single_asset("chart.webp", valid_webp)
    assert ext == ".webp"


def test_validator_rejects_corrupted_jpeg():
    validator = DraftAssetSecurityValidator()
    invalid_jpeg = b"NOT_A_JPEG_HEADER"
    with pytest.raises(MaliciousAssetContentError, match="valid JPEG image header"):
        validator.validate_single_asset("fake.jpeg", invalid_jpeg)


def test_validator_rejects_unsupported_extensions():
    validator = DraftAssetSecurityValidator()
    with pytest.raises(MaliciousAssetContentError, match="not permitted"):
        validator.validate_single_asset("malicious.sh", b"#!/bin/bash\n")


def test_allowed_latex_asset_extensions_and_nested_relpath():
    validator = DraftAssetSecurityValidator()
    # Accepts .tex, .eps, .bst with nested relative paths
    validator.validate_single_asset("sections/intro.tex", b"\\section{Introduction}\nText here.")
    validator.validate_single_asset("bib/plainnat.bst", b"ENTRY { author title year } {} {}")
    validator.validate_single_asset(
        "figures/arch.eps", b"%!PS-Adobe-3.0 EPSF-3.0\n%%BoundingBox: 0 0 100 100\nshowpage"
    )

    # Rejects dangerous shell escape in .tex or %pipe in .eps
    import pytest
    from core.domain.exceptions import MaliciousAssetContentError

    with pytest.raises(MaliciousAssetContentError):
        validator.validate_single_asset("sections/bad.tex", b"\\immediate\\write18{rm -rf /}")

    with pytest.raises(MaliciousAssetContentError):
        validator.validate_single_asset("figures/bad.eps", b"%!PS-Adobe-3.0\n(%pipe%id) (r) file")


def test_safe_extract_zip_preserves_relpaths_and_skips_os_metadata():
    import io
    import zipfile

    import pytest
    from core.domain.exceptions import MaliciousAssetContentError

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("__MACOSX/._intro.tex", b"garbage")
        zf.writestr(".DS_Store", b"\x00\x00\x00\x01")
        zf.writestr(".git/HEAD", b"ref: refs/heads/main\n")
        zf.writestr("sections/intro.tex", b"\\section{Intro}\nValid tex.")
        zf.writestr("figures/arch.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 24)

    validator = DraftAssetSecurityValidator()
    extracted = validator.safe_extract_zip_assets(buf.getvalue())
    paths = [relpath for relpath, _ in extracted]
    assert "sections/intro.tex" in paths
    assert "figures/arch.png" in paths
    assert len(paths) == 2

    # Unsupported extension inside zip still raises
    bad_buf = io.BytesIO()
    with zipfile.ZipFile(bad_buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("scripts/run.py", b"print('hi')")
    with pytest.raises(MaliciousAssetContentError):
        validator.safe_extract_zip_assets(bad_buf.getvalue())


def test_sanitize_and_validate_asset_relpath():
    import pytest
    from core.services.draft_skeleton import sanitize_and_validate_asset_relpath

    assert sanitize_and_validate_asset_relpath("figures/arch.png", 1024) == "figures/arch.png"
    assert (
        sanitize_and_validate_asset_relpath("sections/01_intro.tex", 2048)
        == "sections/01_intro.tex"
    )
    assert sanitize_and_validate_asset_relpath("chart.png", 512) == "chart.png"

    for bad in [
        "../evil.png",
        "/etc/passwd",
        "figures/../evil.png",
        "figures/.hidden.png",
        "figures\\sub.png",
    ]:
        with pytest.raises(ValueError):
            sanitize_and_validate_asset_relpath(bad, 512)
