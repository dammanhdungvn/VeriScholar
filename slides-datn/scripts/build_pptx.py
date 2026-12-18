# ruff: noqa: E501
"""Build the 11-slide VeriScholar DATN PowerPoint presentation (.pptx)
synchronized 1-to-1 with `slides-datn/slide-datn.html` (`slides-datn/index.html`).

Run with:
    node slides-datn/scripts/render_svgs_to_png.mjs
    uv run --with python-pptx --with pillow python slides-datn/scripts/build_pptx.py
"""

from __future__ import annotations

import html as html_lib
import re
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
PNG_DIR = ROOT / "assets" / "png"
LOGO_DIR = ROOT / "assets" / "logos"
TECH_LOGO_DIR = ROOT / "assets" / "tech-logos"
SCREEN_DIR = ROOT / "assets" / "screens"
OUT_PATH = ROOT / "VeriScholar_DATN_Presentation.pptx"

TOTAL_SLIDES = 11
FONT_MAIN = "Segoe UI"

# Editorial Light Brand Palette (1-to-1 with styles/presentation.css)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
SURFACE = RGBColor(0xF8, 0xFA, 0xFC)
SURFACE_ALT = RGBColor(0xF1, 0xF5, 0xF9)
NAVY = RGBColor(0x0F, 0x29, 0x4A)
NAVY_SOFT = RGBColor(0x1E, 0x3A, 0x5F)
BLUE = RGBColor(0x25, 0x63, 0xEB)
BLUE_DARK = RGBColor(0x1D, 0x4E, 0xD8)
BLUE_BG = RGBColor(0xEF, 0xF6, 0xFF)
BLUE_BORDER = RGBColor(0xBF, 0xDB, 0xFE)
BLUE_PILL = RGBColor(0xDB, 0xEA, 0xFE)
TEAL = RGBColor(0x0D, 0x94, 0x88)
TEAL_DARK = RGBColor(0x0F, 0x76, 0x6E)
TEAL_BG = RGBColor(0xF0, 0xFD, 0xFA)
TEAL_BORDER = RGBColor(0x99, 0xF6, 0xE4)
TEAL_PILL = RGBColor(0xCC, 0xFB, 0xF1)
ORANGE = RGBColor(0xEA, 0x58, 0x0C)
ORANGE_DARK = RGBColor(0xC2, 0x41, 0x0C)
ORANGE_BG = RGBColor(0xFF, 0xF7, 0xED)
ORANGE_BORDER = RGBColor(0xFE, 0xD7, 0xAA)
ORANGE_PILL = RGBColor(0xFF, 0xED, 0xD5)
AMBER = RGBColor(0xD9, 0x77, 0x06)
AMBER_BG = RGBColor(0xFF, 0xFB, 0xEB)
AMBER_BORDER = RGBColor(0xFD, 0xE6, 0x8A)
AMBER_TEXT = RGBColor(0xFD, 0xE6, 0x8A)
RED = RGBColor(0xDC, 0x26, 0x26)
RED_DARK = RGBColor(0xB9, 0x1C, 0x1C)
RED_BG = RGBColor(0xFE, 0xF2, 0xF2)
RED_BORDER = RGBColor(0xFE, 0xCA, 0xCA)
RED_PILL = RGBColor(0xFE, 0xE2, 0xE2)
PURPLE = RGBColor(0x7C, 0x3A, 0xED)
PURPLE_DARK = RGBColor(0x6D, 0x28, 0xD9)
PURPLE_BG = RGBColor(0xF5, 0xF3, 0xFF)
PURPLE_BORDER = RGBColor(0xDD, 0xD6, 0xFE)
PURPLE_PILL = RGBColor(0xED, 0xE9, 0xFE)
BORDER = RGBColor(0xE2, 0xE8, 0xF0)
BORDER_STRONG = RGBColor(0xCB, 0xD5, 0xE1)
TEXT_DARK = RGBColor(0x0F, 0x17, 0x2A)
TEXT_BODY = RGBColor(0x33, 0x41, 0x55)
TEXT_MUTED = RGBColor(0x64, 0x74, 0x8B)
GREEN_SOFT = RGBColor(0xEC, 0xFD, 0xF5)
GREEN_TEXT = RGBColor(0x04, 0x78, 0x57)

THESIS_TITLE = (
    "Xây dựng nền tảng AI hỗ trợ nghiên cứu và viết bài báo khoa học tại VinUni "
    "dựa trên Agentic RAG, truy xuất tri thức học thuật và kiểm chứng trích dẫn"
)

# Uniform logo & slide number geometry across ALL 11 slides (112x112px -> 0.75"x0.75")
LOGO_TOP = 0.24
LOGO_SIZE = 0.75
LOGO_LEFT_X = 0.53
LOGO_RIGHT_X = 13.333 - 0.53 - LOGO_SIZE  # 12.053


def set_bg(slide, color: RGBColor) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def add_rect(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    fill_color: RGBColor,
    line_color: RGBColor | None = None,
    line_pt: float = 1.0,
    rounded: bool = False,
    radius: float = 0.08,
):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    shape = slide.shapes.add_shape(
        shape_type, Inches(left), Inches(top), Inches(width), Inches(height)
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill_color
    if line_color is not None:
        shape.line.color.rgb = line_color
        shape.line.width = Pt(line_pt)
    else:
        shape.line.fill.background()
    if rounded and shape.adjustments:
        shape.adjustments[0] = radius
    return shape


def add_textbox(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    text: str = "",
    font_size: float = 14,
    bold: bool = False,
    italic: bool = False,
    color: RGBColor = TEXT_DARK,
    align: PP_ALIGN = PP_ALIGN.LEFT,
    valign: MSO_ANCHOR = MSO_ANCHOR.TOP,
    line_spacing: float | None = None,
):
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = valign
    tf.margin_left = Inches(0.04)
    tf.margin_right = Inches(0.04)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)
    p = tf.paragraphs[0]
    p.alignment = align
    if line_spacing is not None:
        p.line_spacing = line_spacing
    if text:
        run = p.add_run()
        run.text = text
        run.font.name = FONT_MAIN
        run.font.size = Pt(font_size)
        run.font.bold = bold
        run.font.italic = italic
        run.font.color.rgb = color
    return tb


def add_rich_paragraph(
    tf,
    runs: list[tuple[str, float, bool, bool, RGBColor]],
    align: PP_ALIGN = PP_ALIGN.LEFT,
    first: bool = True,
    space_before: float = 0,
    line_spacing: float | None = None,
) -> None:
    p = tf.paragraphs[0] if first else tf.add_paragraph()
    p.alignment = align
    if space_before:
        p.space_before = Pt(space_before)
    if line_spacing is not None:
        p.line_spacing = line_spacing
    for text, size, bold, italic, color in runs:
        run = p.add_run()
        run.text = text
        run.font.name = FONT_MAIN
        run.font.size = Pt(size)
        run.font.bold = bold
        run.font.italic = italic
        run.font.color.rgb = color


def add_picture_fit(
    slide,
    img_path: Path,
    left: float,
    top: float,
    max_w: float,
    max_h: float,
    align_h: str = "center",
    align_v: str = "center",
):
    with Image.open(img_path) as im:
        iw, ih = im.size
    ratio = min(max_w / iw, max_h / ih)
    w = iw * ratio
    h = ih * ratio
    if align_h == "center":
        x = left + (max_w - w) / 2
    elif align_h == "right":
        x = left + (max_w - w)
    else:
        x = left
    if align_v == "center":
        y = top + (max_h - h) / 2
    elif align_v == "bottom":
        y = top + (max_h - h)
    else:
        y = top
    return slide.shapes.add_picture(
        str(img_path), Inches(x), Inches(y), width=Inches(w), height=Inches(h)
    )


def add_notes(slide, text: str) -> None:
    slide.notes_slide.notes_text_frame.text = text


def add_corner_logos(slide) -> None:
    """Identical 0.75\" x 0.75\" corner logos across ALL 11 slides (HUMG left, Khoa CNTT right)."""
    add_picture_fit(
        slide,
        LOGO_DIR / "logo_humg.png",
        LOGO_LEFT_X,
        LOGO_TOP,
        LOGO_SIZE,
        LOGO_SIZE,
    )
    add_picture_fit(
        slide,
        LOGO_DIR / "logo_khoa_cntt.png",
        LOGO_RIGHT_X,
        LOGO_TOP,
        LOGO_SIZE,
        LOGO_SIZE,
    )


def add_slide_num(slide, num: int) -> None:
    """Clean minimalist bottom-right slide number pill (NO footer text, NO minutes)."""
    pill = add_rect(
        slide,
        12.16,
        7.02,
        0.74,
        0.30,
        SURFACE_ALT,
        BORDER,
        0.9,
        rounded=True,
        radius=0.5,
    )
    tf = pill.text_frame
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = tf.margin_right = Inches(0.02)
    tf.margin_top = tf.margin_bottom = Inches(0.01)
    add_rich_paragraph(
        tf,
        [(f"{num} / {TOTAL_SLIDES}", 10.5, True, False, NAVY)],
        align=PP_ALIGN.CENTER,
        first=True,
    )


def add_top_accent_bar(slide) -> None:
    """Top editorial tri-tone accent bar matching slide-datn.html cover/thankyou."""
    add_rect(slide, 0.0, 0.0, 4.6, 0.09, NAVY)
    add_rect(slide, 4.6, 0.0, 4.4, 0.09, BLUE)
    add_rect(slide, 9.0, 0.0, 4.333, 0.09, TEAL)


def add_content_chrome(slide, title: str, slide_num: int, subtitle: str | None = None) -> None:
    """Uniform light editorial header with identical corner logos & clean divider."""
    set_bg(slide, WHITE)
    add_corner_logos(slide)
    if subtitle:
        add_textbox(
            slide,
            1.45,
            0.22,
            10.43,
            0.46,
            title,
            font_size=24.5,
            bold=True,
            color=NAVY,
            align=PP_ALIGN.CENTER,
            valign=MSO_ANCHOR.MIDDLE,
        )
        add_textbox(
            slide,
            1.45,
            0.66,
            10.43,
            0.32,
            subtitle,
            font_size=14.0,
            bold=True,
            color=BLUE,
            align=PP_ALIGN.CENTER,
            valign=MSO_ANCHOR.MIDDLE,
        )
    else:
        add_textbox(
            slide,
            1.45,
            0.28,
            10.43,
            0.66,
            title,
            font_size=25.5,
            bold=True,
            color=NAVY,
            align=PP_ALIGN.CENTER,
            valign=MSO_ANCHOR.MIDDLE,
        )
    # Subtle header divider
    add_rect(slide, 0.53, 1.07, 12.27, 0.018, BORDER)
    add_slide_num(slide, slide_num)


def add_subhead(slide, top: float, text: str) -> None:
    add_rect(slide, 0.53, top + 0.04, 0.055, 0.24, BLUE, rounded=True, radius=0.5)
    add_textbox(
        slide,
        0.67,
        top,
        12.10,
        0.34,
        text,
        font_size=14.5,
        bold=True,
        color=BLUE,
        valign=MSO_ANCHOR.MIDDLE,
    )


def add_foundation_bar(slide, top: float, badge: str, text: str, is_gap: bool = False) -> None:
    add_rect(slide, 0.53, top, 12.27, 0.72, NAVY, rounded=True, radius=0.18)
    pill_bg = RGBColor(0x2A, 0x3F, 0x5F) if is_gap else RGBColor(0x13, 0x4E, 0x5E)
    pill_border = AMBER if is_gap else TEAL
    pill_fg = AMBER_TEXT if is_gap else TEAL_BORDER
    pill = add_rect(
        slide,
        0.72,
        top + 0.16,
        2.32,
        0.40,
        pill_bg,
        pill_border,
        1.0,
        rounded=True,
        radius=0.5,
    )
    tf = pill.text_frame
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    add_rich_paragraph(tf, [(badge, 11.0, True, False, pill_fg)], align=PP_ALIGN.CENTER, first=True)
    add_textbox(
        slide,
        3.18,
        top + 0.08,
        8.95,
        0.56,
        text,
        font_size=10.8,
        bold=True,
        color=WHITE,
        valign=MSO_ANCHOR.MIDDLE,
    )


# ==============================================================================
# SLIDE 1 / 11: COVER (LIGHT EDITORIAL — MATCHES slide-datn.html 1-to-1)
# ==============================================================================
def build_slide_1(prs: Presentation) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_bg(slide, WHITE)
    add_top_accent_bar(slide)
    add_corner_logos(slide)

    add_textbox(
        slide,
        1.50,
        0.26,
        10.33,
        0.36,
        "TRƯỜNG ĐẠI HỌC MỎ - ĐỊA CHẤT",
        font_size=15.0,
        bold=True,
        color=NAVY,
        align=PP_ALIGN.CENTER,
        valign=MSO_ANCHOR.MIDDLE,
    )
    add_textbox(
        slide,
        1.50,
        0.62,
        10.33,
        0.32,
        "KHOA CÔNG NGHỆ THÔNG TIN",
        font_size=13.0,
        bold=True,
        color=TEXT_MUTED,
        align=PP_ALIGN.CENTER,
        valign=MSO_ANCHOR.MIDDLE,
    )

    kicker = add_rect(
        slide,
        4.67,
        1.78,
        4.00,
        0.44,
        BLUE_BG,
        BLUE_BORDER,
        1.2,
        rounded=True,
        radius=0.5,
    )
    tf = kicker.text_frame
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    add_rich_paragraph(
        tf,
        [("BÁO CÁO ĐỒ ÁN TỐT NGHIỆP", 12.5, True, False, BLUE)],
        align=PP_ALIGN.CENTER,
        first=True,
    )

    add_textbox(
        slide,
        0.95,
        2.48,
        11.43,
        1.95,
        THESIS_TITLE,
        font_size=26.5,
        bold=True,
        color=NAVY,
        align=PP_ALIGN.CENTER,
        valign=MSO_ANCHOR.MIDDLE,
        line_spacing=1.22,
    )

    # Center accent gradient pill
    add_rect(slide, 6.22, 4.62, 0.45, 0.055, BLUE, rounded=True, radius=0.5)
    add_rect(slide, 6.67, 4.62, 0.45, 0.055, TEAL, rounded=True, radius=0.5)

    # Bottom meta card (generous width so supervisor name has ample inner margin)
    add_rect(slide, 1.25, 5.26, 10.83, 1.32, SURFACE, BORDER, 1.2, rounded=True, radius=0.14)
    add_rect(slide, 6.45, 5.52, 0.015, 0.80, BORDER_STRONG)

    tb_l = add_textbox(slide, 1.62, 5.44, 4.65, 0.96, valign=MSO_ANCHOR.MIDDLE)
    add_rich_paragraph(
        tb_l.text_frame,
        [
            ("Sinh viên thực hiện: ", 12.6, True, False, NAVY),
            ("Đàm Mạnh Dũng", 12.6, False, False, TEXT_BODY),
        ],
        first=True,
    )
    add_rich_paragraph(
        tb_l.text_frame,
        [
            ("MSSV: ", 12.6, True, False, NAVY),
            ("2221050359 · ", 12.6, False, False, TEXT_BODY),
            ("Lớp: ", 12.6, True, False, NAVY),
            ("DCCTCT67_09B", 12.6, False, False, TEXT_BODY),
        ],
        first=False,
        space_before=8,
    )

    tb_r = add_textbox(slide, 6.78, 5.44, 5.10, 0.96, valign=MSO_ANCHOR.MIDDLE)
    add_rich_paragraph(
        tb_r.text_frame,
        [
            ("Giảng viên hướng dẫn: ", 12.6, True, False, NAVY),
            ("ThS. Vũ Lan Phương", 12.6, False, False, TEXT_BODY),
        ],
        first=True,
    )
    add_rich_paragraph(
        tb_r.text_frame,
        [("Hà Nội, năm 2026", 12.6, True, False, NAVY)],
        first=False,
        space_before=8,
    )

    add_slide_num(slide, 1)
    add_notes(
        slide,
        "Kính thưa Chủ tịch Hội đồng và Quý Thầy Cô trong Hội đồng chấm Đồ án Tốt nghiệp. "
        "Em là Đàm Mạnh Dũng, sinh viên lớp DCCTCT67_09B, chuyên ngành Hệ thống thông tin. "
        "Hôm nay em xin phép trình bày đề tài: Xây dựng nền tảng AI hỗ trợ nghiên cứu và viết bài báo khoa học tại VinUni "
        "dựa trên Agentic RAG, truy xuất tri thức học thuật và kiểm chứng trích dẫn — sản phẩm là nền tảng VeriScholar.",
    )


# ==============================================================================
# SLIDE 2 / 11: NỘI DUNG TRÌNH BÀY (6 PHẦN — KHÔNG GHI PHÚT)
# ==============================================================================
def build_slide_2(prs: Presentation) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_content_chrome(slide, "NỘI DUNG TRÌNH BÀY", 2)

    items = [
        ("1", "Giới thiệu đề tài"),
        ("2", "Lý do & Mục tiêu nghiên cứu"),
        ("3", "Cơ sở lý thuyết"),
        ("4", "Công nghệ triển khai"),
        ("5", "Demo hệ thống"),
        ("6", "Kết luận & Hướng phát triển"),
    ]
    start_y = 1.48
    row_h = 0.72
    gap = 0.16
    for idx, (num, label) in enumerate(items):
        y = start_y + idx * (row_h + gap)
        add_rect(slide, 1.55, y, 10.23, row_h, SURFACE, BORDER, 1.1, rounded=True, radius=0.16)
        badge = add_rect(
            slide,
            1.78,
            y + 0.13,
            0.48,
            0.46,
            NAVY,
            rounded=True,
            radius=0.22,
        )
        tf = badge.text_frame
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        add_rich_paragraph(tf, [(num, 15.0, True, False, WHITE)], align=PP_ALIGN.CENTER, first=True)
        add_textbox(
            slide,
            2.48,
            y + 0.08,
            8.90,
            0.56,
            label,
            font_size=18.5,
            bold=True,
            color=NAVY,
            valign=MSO_ANCHOR.MIDDLE,
        )

    add_notes(
        slide,
        "Bài báo cáo của em gồm 6 phần chính: Giới thiệu đề tài, Lý do và Mục tiêu nghiên cứu, "
        "Cơ sở lý thuyết, Công nghệ triển khai, Demo và Kết quả thực nghiệm, cuối cùng là Kết luận và Hướng phát triển.",
    )


# ==============================================================================
# SLIDE 3 / 11: 2. LÝ DO & MỤC TIÊU — KHOẢNG TRỐNG NGHIÊN CỨU
# ==============================================================================
def build_slide_3(prs: Presentation) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_content_chrome(slide, "2. LÝ DO & MỤC TIÊU NGHIÊN CỨU", 3)
    add_subhead(slide, 1.24, "Khoảng trống trong quy trình nghiên cứu khoa học hiện nay")

    cards = [
        (
            "01",
            "Khảo sát",
            "Quá tải công trình mới",
            "Số lượng công trình công bố trên các kho học thuật mở (arXiv) tăng trưởng liên tục.",
            "Hệ quả: Khó xác định công trình nền tảng và quan hệ kế thừa.",
            RED,
            RED_PILL,
            RED_DARK,
            RED_BG,
            RED_BORDER,
        ),
        (
            "02",
            "Đọc hiểu",
            "Biểu thức toán & thuật ngữ",
            "Bài báo khoa học chứa mật độ cao công thức toán học, ký hiệu biến và thuật ngữ chuyên ngành.",
            "Hệ quả: Giảm hiệu suất tiếp cận và tiềm ẩn sai lệch diễn giải mô hình.",
            ORANGE,
            ORANGE_PILL,
            ORANGE_DARK,
            ORANGE_BG,
            ORANGE_BORDER,
        ),
        (
            "03",
            "Tổng hợp",
            "Tri thức phân mảnh",
            "Tài liệu lưu trữ rời rạc theo từng tệp PDF độc lập, thiếu cấu trúc liên kết xuyên thư viện.",
            "Hệ quả: Hạn chế khả năng đối sánh phương pháp và kết quả liên tài liệu.",
            BLUE,
            BLUE_PILL,
            BLUE_DARK,
            BLUE_BG,
            BLUE_BORDER,
        ),
        (
            "04",
            "Soạn thảo",
            "Môi trường LaTeX tách rời",
            "Môi trường soạn thảo LaTeX tách biệt khỏi kho tài liệu tham khảo và cơ sở tri thức.",
            "Hệ quả: Chuyển đổi ngữ cảnh thủ công, dễ phát sinh sai trích dẫn và lỗi biên dịch.",
            PURPLE,
            PURPLE_PILL,
            PURPLE_DARK,
            PURPLE_BG,
            PURPLE_BORDER,
        ),
    ]

    card_w = 2.82
    break_w = 0.33
    start_x = 0.53
    card_y = 1.78
    card_h = 4.02

    for i, (num, stage, title, desc, impact, accent, pill_bg, tag_col, imp_bg, imp_bd) in enumerate(
        cards
    ):
        x = start_x + i * (card_w + break_w)
        add_rect(slide, x, card_y, card_w, card_h, WHITE, BORDER, 1.1, rounded=True, radius=0.06)
        add_rect(slide, x + 0.04, card_y, card_w - 0.08, 0.065, accent)

        num_pill = add_rect(
            slide, x + 0.16, card_y + 0.22, 0.42, 0.28, pill_bg, rounded=True, radius=0.25
        )
        tf = num_pill.text_frame
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        add_rich_paragraph(tf, [(num, 10.5, True, False, tag_col)], align=PP_ALIGN.CENTER)

        add_textbox(
            slide,
            x + 0.64,
            card_y + 0.20,
            1.95,
            0.32,
            stage,
            font_size=12.0,
            bold=True,
            color=tag_col,
            valign=MSO_ANCHOR.MIDDLE,
        )
        add_textbox(
            slide,
            x + 0.16,
            card_y + 0.64,
            card_w - 0.34,
            0.66,
            title,
            font_size=13.8,
            bold=True,
            color=NAVY,
            line_spacing=1.18,
        )
        add_textbox(
            slide,
            x + 0.16,
            card_y + 1.38,
            card_w - 0.34,
            1.38,
            desc,
            font_size=11.8,
            color=TEXT_BODY,
            line_spacing=1.26,
        )

        imp_box = add_rect(
            slide,
            x + 0.14,
            card_y + card_h - 1.18,
            card_w - 0.28,
            1.02,
            imp_bg,
            imp_bd,
            1.0,
            rounded=True,
            radius=0.12,
        )
        itf = imp_box.text_frame
        itf.word_wrap = True
        itf.vertical_anchor = MSO_ANCHOR.MIDDLE
        itf.margin_left = Inches(0.10)
        itf.margin_right = Inches(0.16)
        add_rich_paragraph(
            itf,
            [(impact, 9.8, True, False, tag_col)],
            first=True,
            line_spacing=1.22,
        )

        if i < 3:
            add_textbox(
                slide,
                x + card_w,
                card_y + 1.68,
                break_w,
                0.50,
                "✕",
                font_size=18.0,
                bold=True,
                color=RED,
                align=PP_ALIGN.CENTER,
                valign=MSO_ANCHOR.MIDDLE,
            )

    add_foundation_bar(
        slide,
        6.04,
        "Khoảng trống nghiên cứu",
        "Cần một không gian nghiên cứu hợp nhất — gắn trực tiếp AI với kho bài báo gốc, đồ thị tri thức và trình biên dịch LaTeX có kiểm chứng.",
        is_gap=True,
    )
    add_notes(
        slide,
        "Thưa Quý Thầy Cô, khi phân tích thực tế chu trình nghiên cứu khoa học tại VinUni, quy trình đọc và viết bài báo hiện bị phân mảnh qua bốn mắt xích đứt gãy: "
        "Thứ nhất ở khâu khảo sát, tốc độ công bố bài báo AI tăng theo cấp số nhân khiến người mới nghiên cứu khó định vị công trình nền tảng và mạch kế thừa; "
        "Thứ hai ở khâu đọc hiểu, mật độ công thức toán, ký hiệu và thuật ngữ chuyên sâu cao làm việc tự học chậm và dễ sai bản chất; "
        "Thứ ba ở khâu tổng hợp, tri thức bị cô lập theo từng file PDF độc lập nên thiếu góc nhìn đối sánh phương pháp giữa nhiều bài; "
        "và Thứ tư ở khâu soạn thảo, môi trường LaTeX tách rời hoàn toàn khỏi kho tài liệu đã đọc, buộc người viết thao tác thủ công qua các công cụ AI rời rạc, dễ lệch trích dẫn và lỗi biên dịch. "
        "Đó chính là khoảng trống nghiên cứu đặt ra cho đồ án này.",
    )


# ==============================================================================
# SLIDE 4 / 11: 2. LÝ DO & MỤC TIÊU — GIẢI PHÁP VERISCHOLAR
# ==============================================================================
def build_slide_4(prs: Presentation) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_content_chrome(slide, "2. LÝ DO & MỤC TIÊU NGHIÊN CỨU", 4)
    add_subhead(slide, 1.24, "Mục tiêu & Kiến trúc giải pháp khép kín của VeriScholar tại VinUni")

    cards = [
        (
            "01",
            "Deep Reading",
            "Đọc hiểu sâu & Kiểm chứng",
            "Giải thích trực quan công thức, ký hiệu và thuật ngữ trên PDF 2 cột; mọi trích dẫn được ánh xạ tọa độ 2D Bbox về văn bản gốc.",
            "Advanced RAG · 2D Bbox Grounding",
            TEAL,
            TEAL_PILL,
            TEAL_DARK,
            TEAL_BG,
            TEAL_BORDER,
        ),
        (
            "02",
            "Knowledge Graph",
            "Đồ thị tri thức học thuật",
            "Trích xuất thực thể (Paper · Method · Dataset · Metric), dựng rõ quan hệ kế thừa phục vụ định hướng và tổng hợp đa tài liệu.",
            "GraphRAG · Tổng hợp liên tài liệu",
            BLUE,
            BLUE_PILL,
            BLUE_DARK,
            BLUE_BG,
            BLUE_BORDER,
        ),
        (
            "03",
            "Study Studio",
            "Tích lũy & Hệ thống hóa",
            "Lưu trữ ghi chú gắn với nguồn gốc; tổng hợp tự động đề cương ôn tập và bảng đối sánh thực nghiệm xuyên thư viện.",
            "Ghi chú gắn nguồn · Literature Matrix",
            PURPLE,
            PURPLE_PILL,
            PURPLE_DARK,
            PURPLE_BG,
            PURPLE_BORDER,
        ),
        (
            "04",
            "Writing Studio",
            "Đồng biên soạn LaTeX",
            "Soạn thảo kết nối trực tiếp kho tri thức GraphRAG, đồng bộ khóa BibTeX và tự sửa lỗi biên dịch trong Sandbox.",
            "Agentic ReAct · LaTeX Sandbox",
            NAVY,
            SURFACE_ALT,
            NAVY,
            SURFACE,
            BORDER_STRONG,
        ),
    ]

    card_w = 2.82
    arrow_w = 0.33
    start_x = 0.53
    card_y = 1.78
    card_h = 4.02

    for i, (num, stage, title, desc, tech_pill, accent, pill_bg, tag_col, t_bg, t_bd) in enumerate(
        cards
    ):
        x = start_x + i * (card_w + arrow_w)
        add_rect(slide, x, card_y, card_w, card_h, WHITE, BORDER, 1.1, rounded=True, radius=0.06)
        add_rect(slide, x + 0.04, card_y, card_w - 0.08, 0.065, accent)

        num_pill = add_rect(
            slide, x + 0.16, card_y + 0.22, 0.42, 0.28, pill_bg, rounded=True, radius=0.25
        )
        tf = num_pill.text_frame
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        add_rich_paragraph(tf, [(num, 10.5, True, False, tag_col)], align=PP_ALIGN.CENTER)

        add_textbox(
            slide,
            x + 0.64,
            card_y + 0.20,
            2.05,
            0.32,
            stage,
            font_size=12.0,
            bold=True,
            color=tag_col,
            valign=MSO_ANCHOR.MIDDLE,
        )
        add_textbox(
            slide,
            x + 0.16,
            card_y + 0.64,
            card_w - 0.32,
            0.66,
            title,
            font_size=15.0,
            bold=True,
            color=NAVY,
            line_spacing=1.18,
        )
        add_textbox(
            slide,
            x + 0.16,
            card_y + 1.38,
            card_w - 0.32,
            1.60,
            desc,
            font_size=12.2,
            color=TEXT_BODY,
            line_spacing=1.28,
        )

        pill = add_rect(
            slide,
            x + 0.14,
            card_y + card_h - 0.72,
            card_w - 0.28,
            0.52,
            t_bg,
            t_bd,
            1.0,
            rounded=True,
            radius=0.20,
        )
        ptf = pill.text_frame
        ptf.word_wrap = True
        ptf.vertical_anchor = MSO_ANCHOR.MIDDLE
        add_rich_paragraph(
            ptf, [(tech_pill, 10.4, True, False, tag_col)], align=PP_ALIGN.CENTER, first=True
        )

        if i < 3:
            add_textbox(
                slide,
                x + card_w,
                card_y + 1.68,
                arrow_w,
                0.50,
                "→",
                font_size=20.0,
                bold=True,
                color=TEAL,
                align=PP_ALIGN.CENTER,
                valign=MSO_ANCHOR.MIDDLE,
            )

    add_foundation_bar(
        slide,
        6.04,
        "Kho tri thức thống nhất",
        "Hợp nhất Vector · BM25 · Knowledge Graph xuyên suốt vòng đời nghiên cứu — giảm thiểu thao tác thủ công và nguy cơ ảo giác trích dẫn.",
        is_gap=False,
    )
    add_notes(
        slide,
        "Để khép kín trực tiếp bốn mắt xích đứt gãy đó, em xây dựng nền tảng VeriScholar hỗ trợ nghiên cứu và viết bài báo khoa học tại VinUni với 4 phân hệ nối tiếp trên một Kho Tri thức thống nhất: "
        "(1) Deep Reading giải thích trực quan công thức, ký hiệu và thuật ngữ ngay trên PDF 2 cột, đối chiếu nguồn bằng khung tọa độ 2D Bbox; "
        "(2) Knowledge Graph trích xuất mạng thực thể Paper, Method, Dataset, Metric để làm rõ mạch kế thừa và định hướng nghiên cứu; "
        "(3) Study Studio tích lũy ghi chú gắn tài liệu gốc và tổng hợp tự động đề cương ôn tập, bảng đối sánh thực nghiệm; "
        "và (4) Writing Studio đồng biên soạn LaTeX kết nối trực tiếp kho tri thức GraphRAG, đồng bộ BibTeX chuẩn xác và tự sửa lỗi biên dịch trong Sandbox.",
    )


# ==============================================================================
# SLIDES 5, 6, 7 / 11: 3. CƠ SỞ LÝ THUYẾT (ADVANCED RAG, GRAPHRAG, VERISCHOLAR)
# ==============================================================================
def build_theory_slide(
    prs: Presentation,
    slide_num: int,
    subtitle: str,
    desc: str,
    active_step: int,
    img_path: Path,
    caption: str,
    left_kicker: str,
    left_text: str,
    right_kicker: str,
    right_text: str,
    notes: str,
) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_content_chrome(slide, "3. CƠ SỞ LÝ THUYẾT", slide_num, subtitle=subtitle)

    # Arch description line (guaranteed single line, well clear of stepper bar)
    add_textbox(
        slide,
        0.45,
        1.13,
        12.43,
        0.32,
        desc,
        font_size=10.8,
        bold=False,
        color=TEXT_BODY,
        align=PP_ALIGN.CENTER,
        valign=MSO_ANCHOR.MIDDLE,
    )

    # Evolution stepper bar (01 Advanced RAG -> 02 GraphRAG -> 03 VeriScholar)
    steps = [
        ("01 Advanced RAG", 2.05),
        ("02 GraphRAG", 1.72),
        ("03 VeriScholar (Agentic · ReAct · CRAG)", 3.55),
    ]
    total_w = sum(w for _, w in steps) + 2 * 0.34
    cur_x = (13.333 - total_w) / 2
    evo_y = 1.56
    for idx, (lbl, w) in enumerate(steps, 1):
        if idx == active_step:
            bg, bd, fg = (NAVY, NAVY, WHITE) if idx == 3 else (BLUE, BLUE, WHITE)
        elif idx < active_step:
            bg, bd, fg = TEAL_BG, TEAL_BORDER, TEAL_DARK
        else:
            bg, bd, fg = SURFACE_ALT, BORDER, TEXT_MUTED
        pill = add_rect(slide, cur_x, evo_y, w, 0.30, bg, bd, 1.0, rounded=True, radius=0.5)
        tf = pill.text_frame
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        add_rich_paragraph(tf, [(lbl, 10.0, True, False, fg)], align=PP_ALIGN.CENTER)
        cur_x += w
        if idx < 3:
            add_textbox(
                slide,
                cur_x,
                evo_y,
                0.34,
                0.30,
                "→",
                font_size=12.5,
                bold=True,
                color=TEAL if idx < active_step else TEXT_MUTED,
                align=PP_ALIGN.CENTER,
                valign=MSO_ANCHOR.MIDDLE,
            )
            cur_x += 0.34

    # Figure card
    fig_y = 1.96
    fig_h = 4.20
    add_rect(slide, 0.53, fig_y, 12.27, fig_h, WHITE, BORDER, 1.1, rounded=True, radius=0.05)
    add_picture_fit(slide, img_path, 0.70, fig_y + 0.10, 11.93, fig_h - 0.54)
    add_textbox(
        slide,
        0.70,
        fig_y + fig_h - 0.38,
        11.93,
        0.30,
        caption,
        font_size=11.0,
        italic=True,
        bold=True,
        color=TEXT_MUTED,
        align=PP_ALIGN.CENTER,
        valign=MSO_ANCHOR.MIDDLE,
    )

    # Bottom 2-column tradeoff strip (matching .tradeoff-bar)
    bar_y = 6.26
    bar_h = 0.66
    add_rect(slide, 0.53, bar_y, 6.02, bar_h, TEAL_BG, TEAL_BORDER, 1.0, rounded=True, radius=0.14)
    tb_l = add_textbox(slide, 0.66, bar_y + 0.05, 5.76, bar_h - 0.10, valign=MSO_ANCHOR.MIDDLE)
    add_rich_paragraph(
        tb_l.text_frame,
        [
            (f"{left_kicker} ", 10.6, True, False, TEAL_DARK),
            (left_text, 10.6, False, False, TEXT_BODY),
        ],
        first=True,
        line_spacing=1.18,
    )

    add_rect(
        slide, 6.75, bar_y, 6.05, bar_h, AMBER_BG, AMBER_BORDER, 1.0, rounded=True, radius=0.14
    )
    tb_r = add_textbox(slide, 6.88, bar_y + 0.05, 5.79, bar_h - 0.10, valign=MSO_ANCHOR.MIDDLE)
    add_rich_paragraph(
        tb_r.text_frame,
        [
            (f"{right_kicker} ", 10.6, True, False, ORANGE_DARK),
            (right_text, 10.6, False, False, TEXT_BODY),
        ],
        first=True,
        line_spacing=1.18,
    )

    add_notes(slide, notes)


def build_slide_5(prs: Presentation) -> None:
    build_theory_slide(
        prs=prs,
        slide_num=5,
        subtitle="Kiến trúc Advanced RAG",
        desc="Kiến trúc hai pha dùng chung Hybrid Store: lập chỉ mục kết hợp và truy xuất song song ngữ nghĩa – từ khóa kèm sắp xếp lại thứ hạng.",
        active_step=1,
        img_path=PNG_DIR / "03-advanced-rag.png",
        caption="Hình 1: Kiến trúc Advanced RAG hai pha (Indexing & Hybrid Retrieval)",
        left_kicker="Khi nào dùng:",
        left_text="Tài liệu kỹ thuật và bài báo khoa học nơi cả ngữ nghĩa lẫn công thức, thuật ngữ đều quan trọng.",
        right_kicker="Đánh đổi:",
        right_text="Truy xuất chính xác hơn tìm kiếm đơn lẻ, nhưng chỉ xử lý từng đoạn rời rạc, hạn chế khi tổng hợp quan hệ liên tài liệu.",
        notes=(
            "Thưa Hội đồng, kiến trúc nền tảng đầu tiên là Advanced RAG gồm đầy đủ 2 pha dùng chung một Hybrid Store duy nhất: "
            "Ở Indexing Phase phía trên, tài liệu nguồn được cắt thành Chunks, đồng thời tạo Vector ngữ nghĩa và chỉ mục từ khóa BM25 lưu thẳng vào Hybrid Store (gồm Vector Store và Inverted Index). "
            "Sang Query Phase phía dưới, câu hỏi người dùng đi song song qua hai nhánh Query Embedding và BM25 Search truy vấn trực tiếp Hybrid Store, hợp nhất thứ hạng bằng RRF (k=60) rồi sắp xếp lại thứ hạng qua Cross-Encoder Reranker "
            "trước khi đưa vào Augmented Prompt để LLM sinh câu trả lời chính xác cả ngữ nghĩa lẫn công thức, thuật ngữ khoa học."
        ),
    )


def build_slide_6(prs: Presentation) -> None:
    build_theory_slide(
        prs=prs,
        slide_num=6,
        subtitle="Kiến trúc GraphRAG",
        desc="Truy xuất thông tin thông qua mạng lưới thực thể, quan hệ kế thừa và tóm tắt theo cụm cộng đồng trong đồ thị tri thức (Knowledge Graph).",
        active_step=2,
        img_path=PNG_DIR / "05-graph-rag.png",
        caption="Hình 2: Kiến trúc GraphRAG (Đồ thị Tri thức & Tổng hợp liên tài liệu)",
        left_kicker="Khi nào dùng:",
        left_text="Câu hỏi tổng hợp xuyên nhiều tài liệu, cần khai thác quan hệ kế thừa và đối sánh phương pháp giữa các công trình.",
        right_kicker="Đánh đổi:",
        right_text="Tăng chi phí xây dựng đồ thị thực thể ban đầu; bản thân truy xuất chưa tự kiểm định bằng chứng hay tìm nguồn ngoài.",
        notes=(
            "Nếu Advanced RAG giải quyết truy xuất chính xác ở mức đoạn văn trong từng bài báo, thì GraphRAG mở rộng lên mức liên tài liệu "
            "thông qua mạng lưới thực thể và quan hệ trong Knowledge Graph, kết hợp phân cụm cộng đồng và báo cáo tóm tắt theo cụm để trả lời các câu hỏi tổng hợp xuyên nhiều công trình. "
            "Đánh đổi là chi phí trích xuất thực thể ban đầu và độ phức tạp duy trì đồ thị."
        ),
    )


def build_slide_7(prs: Presentation) -> None:
    build_theory_slide(
        prs=prs,
        slide_num=7,
        subtitle="Kiến trúc Agentic RAG tổng thể VeriScholar",
        desc="Kiến trúc hai pha hợp nhất Advanced RAG, GraphRAG, vòng lặp suy luận ReAct và cổng kiểm định CRAG trên một kho tri thức thống nhất.",
        active_step=3,
        img_path=PNG_DIR / "08-verischolar-architecture.png",
        caption="Hình 3: Kiến trúc Agentic RAG tổng thể VeriScholar (tích hợp ReAct & CRAG)",
        left_kicker="Indexing Phase:",
        left_text="Phân tách PDF 2 cột bảo toàn tọa độ 2D Bbox; xây dựng đồng thời chỉ mục Vector, BM25 và Knowledge Graph.",
        right_kicker="Query Phase:",
        right_text="Vòng lặp ReAct định tuyến công cụ RAG qua cổng kiểm định CRAG — tự tìm nguồn ngoài hoặc sửa lỗi trước khi sinh câu trả lời.",
        notes=(
            "Thưa Hội đồng, kiến trúc tổng thể của VeriScholar hợp nhất đồng bộ toàn bộ các cơ chế RAG nâng cao vào 2 pha: "
            "Ở Indexing Phase, bài báo PDF 2 cột được tách bố cục bảo toàn tọa độ 2D Bbox rồi lập đồng thời chỉ mục Vector, BM25 và Knowledge Graph vào một Knowledge Store duy nhất. "
            "Sang Query Phase, tác nhân AI Agent vận hành theo vòng lặp ReAct (1. Thought lập kế hoạch → 2. Action gọi công cụ → 3. Observation đọc phản hồi) để chủ động điều phối giữa Advanced RAG, GraphRAG và Execution Tools. "
            "Mọi kết quả đều qua cổng kiểm định CRAG Evaluator: nếu thiếu hoặc sai ngữ cảnh sẽ quay lại Observation để gọi nguồn bổ sung hoặc tự sửa lỗi; chỉ khi đủ bằng chứng mới chuyển sang LLM sinh Final Answer gắn tọa độ 2D Bbox."
        ),
    )


# ==============================================================================
# SLIDE 8 / 11: 4. CÔNG NGHỆ TRIỂN KHAI (4 LAYERS · 14 SYSTEM PILLARS)
# ==============================================================================
def build_slide_8(prs: Presentation) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_content_chrome(slide, "4. CÔNG NGHỆ TRIỂN KHAI", 8)

    # Outer figure container
    add_rect(slide, 0.53, 1.24, 12.27, 5.66, WHITE, BORDER, 1.1, rounded=True, radius=0.04)

    layers = [
        (
            "Layer 1",
            "Presentation &\nStreaming",
            BLUE,
            BLUE_BG,
            BLUE_BORDER,
            [
                ("react.png", None, BLUE, "React 19", "SPA UI Architecture"),
                (None, "TS", BLUE, "TypeScript", "Static Type Safety"),
                (None, "SSE", PURPLE, "SSE Protocol", "Real-Time Token Streaming"),
            ],
        ),
        (
            "Layer 2",
            "Application &\nAgent Runtime",
            TEAL,
            TEAL_BG,
            TEAL_BORDER,
            [
                ("python.png", None, BLUE, "Python 3.12", "Core Backend & AI Runtime"),
                ("fastapi.png", None, TEAL, "FastAPI", "Async REST & SSE Gateway"),
                ("langgraph.png", None, NAVY, "LangGraph", "Stateful Agent Orchestration"),
                (None, "GPT", TEAL, "OpenAI GPT-6", "Foundation Reasoning LLM"),
            ],
        ),
        (
            "Layer 3",
            "Unified Data &\nVector Store",
            NAVY,
            SURFACE,
            BORDER_STRONG,
            [
                ("postgresql.png", None, NAVY, "PostgreSQL 16", "ACID Relational & Graph Store"),
                (None, "VEC", BLUE_DARK, "pgvector (HNSW)", "1536-d Dense Vector Index"),
                ("redis.png", None, RED, "Redis", "In-Memory Cache Layer"),
            ],
        ),
        (
            "Layer 4",
            "Sandbox, Ops\n& Cloud Infra",
            AMBER,
            AMBER_BG,
            AMBER_BORDER,
            [
                ("e2b.png", None, ORANGE, "E2B Sandbox", "Isolated MicroVM Execution"),
                ("langfuse.png", None, NAVY, "Langfuse", "LLM Tracing & Observability"),
                ("docker.png", None, BLUE, "Docker", "Containerized Deployment"),
                ("azure.png", None, BLUE_DARK, "Azure", "Cloud Compute Infrastructure"),
            ],
        ),
    ]

    row_y0 = 1.40
    row_h = 1.16
    row_gap = 0.14
    label_w = 2.15
    chips_x = 0.72 + label_w + 0.16
    chips_total_w = 11.88 - label_w - 0.34

    for r_idx, (l_num, l_name, accent, r_bg, r_bd, chips) in enumerate(layers):
        y = row_y0 + r_idx * (row_h + row_gap)
        add_rect(slide, 0.72, y, 11.88, row_h, r_bg, r_bd, 1.0, rounded=True, radius=0.10)
        add_rect(slide, 0.72, y + 0.08, 0.07, row_h - 0.16, accent, rounded=True, radius=0.5)

        add_textbox(
            slide,
            0.90,
            y + 0.14,
            1.92,
            0.24,
            l_num.upper(),
            font_size=9.5,
            bold=True,
            color=accent,
        )
        add_textbox(
            slide,
            0.90,
            y + 0.36,
            1.92,
            0.66,
            l_name,
            font_size=12.5,
            bold=True,
            color=NAVY,
            valign=MSO_ANCHOR.MIDDLE,
            line_spacing=1.12,
        )

        n_cols = len(chips)
        chip_gap = 0.14
        chip_w = (chips_total_w - chip_gap * (n_cols - 1)) / n_cols
        chip_h = 0.84
        chip_y = y + (row_h - chip_h) / 2

        for c_idx, (logo_fn, glyph, glyph_col, name, role) in enumerate(chips):
            cx = chips_x + c_idx * (chip_w + chip_gap)
            add_rect(
                slide, cx, chip_y, chip_w, chip_h, WHITE, BORDER, 0.9, rounded=True, radius=0.14
            )

            icon_box_x = cx + 0.12
            icon_box_y = chip_y + 0.15
            icon_sz = 0.54
            add_rect(
                slide,
                icon_box_x,
                icon_box_y,
                icon_sz,
                icon_sz,
                SURFACE,
                BORDER,
                0.7,
                rounded=True,
                radius=0.18,
            )
            if logo_fn:
                add_picture_fit(
                    slide,
                    TECH_LOGO_DIR / logo_fn,
                    icon_box_x + 0.06,
                    icon_box_y + 0.06,
                    icon_sz - 0.12,
                    icon_sz - 0.12,
                )
            else:
                add_textbox(
                    slide,
                    icon_box_x,
                    icon_box_y,
                    icon_sz,
                    icon_sz,
                    glyph or "",
                    font_size=11.0,
                    bold=True,
                    color=glyph_col,
                    align=PP_ALIGN.CENTER,
                    valign=MSO_ANCHOR.MIDDLE,
                )

            tx = icon_box_x + icon_sz + 0.10
            tw = chip_w - (tx - cx) - 0.08
            add_textbox(
                slide,
                tx,
                chip_y + 0.12,
                tw,
                0.30,
                name,
                font_size=12.0 if n_cols == 3 else 11.2,
                bold=True,
                color=NAVY,
                valign=MSO_ANCHOR.BOTTOM,
            )
            add_textbox(
                slide,
                tx,
                chip_y + 0.42,
                tw,
                0.34,
                role,
                font_size=9.5 if n_cols == 3 else 8.8,
                color=TEXT_MUTED,
                valign=MSO_ANCHOR.TOP,
            )

    add_textbox(
        slide,
        0.72,
        6.56,
        11.88,
        0.28,
        "Hình 4: Kiến trúc công nghệ 4 tầng triển khai nền tảng VeriScholar",
        font_size=11.0,
        bold=True,
        italic=True,
        color=TEXT_MUTED,
        align=PP_ALIGN.CENTER,
        valign=MSO_ANCHOR.MIDDLE,
    )
    add_notes(
        slide,
        "Hệ thống VeriScholar được thiết kế theo Hexagonal Architecture với 4 tầng công nghệ chuẩn hóa: "
        "Presentation Layer sử dụng React 19, TypeScript và giao thức SSE hỗ trợ streaming token độ trễ thấp; "
        "Application & Agent Runtime sử dụng Python 3.12 và FastAPI bất đồng bộ kết hợp LangGraph điều phối State-Machine cho tác nhân ReAct trên nền OpenAI GPT-6; "
        "Unified Data Layer hợp nhất dữ liệu quan hệ, lược đồ Knowledge Graph và chỉ mục pgvector HNSW ngay trên PostgreSQL 16 chuẩn ACID kèm bộ đệm Redis; "
        "và Infrastructure & LLMOps Layer cô lập biên dịch LaTeX bằng E2B MicroVM Sandbox, giám sát truy vết LLM qua Langfuse, đóng gói Docker và vận hành trên Azure.",
    )


# ==============================================================================
# SLIDE 9 / 11: 5. DEMO HỆ THỐNG (3 WORKSPACE SCREENS)
# ==============================================================================
def build_slide_9(prs: Presentation) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_content_chrome(slide, "5. DEMO HỆ THỐNG", 9)

    add_rect(slide, 0.53, 1.24, 12.27, 5.66, WHITE, BORDER, 1.1, rounded=True, radius=0.04)

    screens = [
        (
            "1. Deep Reading & 2D Bbox",
            SCREEN_DIR / "deep_read_paper.png",
            "Hybrid RAG Retrieval · Ánh xạ trích dẫn 2D Bounding Box trên PDF",
            TEAL,
            TEAL_BG,
            TEAL_BORDER,
            TEAL_DARK,
        ),
        (
            "2. Knowledge Graph & GraphRAG",
            SCREEN_DIR / "graph.png",
            "Tổng hợp thực thể liên tài liệu · Tự tìm bổ sung trên arXiv qua CRAG",
            BLUE,
            BLUE_BG,
            BLUE_BORDER,
            BLUE_DARK,
        ),
        (
            "3. Agentic LaTeX Co-Authoring",
            SCREEN_DIR / "writing_paper.png",
            "Đồng bộ trích dẫn BibTeX · ReAct tự sửa lỗi biên dịch trong MicroVM",
            NAVY,
            SURFACE_ALT,
            BORDER_STRONG,
            NAVY,
        ),
    ]

    card_w = 3.82
    gap = 0.21
    start_x = 0.72
    card_y = 1.44
    card_h = 4.96

    for idx, (head, img_p, sub, accent, h_bg, h_bd, h_fg) in enumerate(screens):
        x = start_x + idx * (card_w + gap)
        add_rect(slide, x, card_y, card_w, card_h, SURFACE, BORDER, 1.0, rounded=True, radius=0.05)
        add_rect(slide, x + 0.04, card_y, card_w - 0.08, 0.065, accent)

        h_pill = add_rect(
            slide,
            x + 0.14,
            card_y + 0.18,
            card_w - 0.28,
            0.42,
            h_bg,
            h_bd,
            0.9,
            rounded=True,
            radius=0.22,
        )
        htf = h_pill.text_frame
        htf.vertical_anchor = MSO_ANCHOR.MIDDLE
        add_rich_paragraph(htf, [(head, 12.5, True, False, h_fg)], align=PP_ALIGN.CENTER)

        # Crisp dark frame sized tightly to 16:10 screenshot aspect (zero ugly letterbox bars)
        add_rect(
            slide,
            x + 0.14,
            card_y + 0.86,
            card_w - 0.28,
            2.38,
            RGBColor(0x0B, 0x12, 0x20),
            BORDER_STRONG,
            0.8,
            rounded=True,
            radius=0.05,
        )
        add_picture_fit(slide, img_p, x + 0.18, card_y + 0.90, card_w - 0.36, 2.30)

        add_textbox(
            slide,
            x + 0.18,
            card_y + 3.44,
            card_w - 0.36,
            1.20,
            sub,
            font_size=12.0,
            bold=True,
            color=TEXT_BODY,
            align=PP_ALIGN.CENTER,
            valign=MSO_ANCHOR.MIDDLE,
            line_spacing=1.28,
        )

    add_textbox(
        slide,
        0.72,
        6.54,
        11.88,
        0.28,
        "Hình 5: Môi trường thực thi của VeriScholar trên 100 bài báo arXiv (22.438 chunks · 2.652 entities)",
        font_size=11.0,
        bold=True,
        italic=True,
        color=TEXT_MUTED,
        align=PP_ALIGN.CENTER,
        valign=MSO_ANCHOR.MIDDLE,
    )
    add_notes(
        slide,
        "Hệ thống hiện vận hành thực tế trên tập dữ liệu 100 bài báo arXiv với 22.438 phân đoạn vector và 2.652 thực thể Knowledge Graph. "
        "Em xin demo trực tiếp luồng làm việc tích hợp: "
        "(1) Deep Reading & 2D Bbox Grounding — truy xuất Hybrid RAG giải thích chuyên sâu và ánh xạ trích dẫn trực tiếp về tọa độ 2D Bounding Box trên PDF 2 cột; "
        "(2) Knowledge Graph & GraphRAG — tổng hợp thực thể liên tài liệu và tự động kích hoạt CRAG truy vấn arXiv khi thiếu bằng chứng nội bộ; "
        "(3) Agentic LaTeX Co-Authoring — đồng bộ khóa BibTeX từ kho tri thức và chạy vòng lặp ReAct tự phục hồi lỗi biên dịch trong MicroVM.",
    )


# ==============================================================================
# SLIDE 10 / 11: 6. KẾT LUẬN & HƯỚNG PHÁT TRIỂN (3 CONTRIBUTIONS + 3 ROADMAP)
# ==============================================================================
def build_slide_10(prs: Presentation) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_content_chrome(slide, "6. KẾT LUẬN & HƯỚNG PHÁT TRIỂN", 10)
    add_subhead(slide, 1.22, "Đóng góp cốt lõi & Lộ trình phát triển Mã nguồn mở")

    # Top Band: 3 Core Contributions
    top_y = 1.66
    top_h = 2.42
    add_rect(slide, 0.53, top_y, 12.27, top_h, SURFACE, BORDER, 1.0, rounded=True, radius=0.06)
    k1 = add_rect(
        slide, 0.72, top_y + 0.14, 2.75, 0.30, TEAL_BG, TEAL_BORDER, 0.9, rounded=True, radius=0.5
    )
    tf1 = k1.text_frame
    tf1.vertical_anchor = MSO_ANCHOR.MIDDLE
    add_rich_paragraph(
        tf1,
        [("Ba đóng góp cốt lõi của đồ án", 10.5, True, False, TEAL_DARK)],
        align=PP_ALIGN.CENTER,
    )

    contributions = [
        (
            "1. Hệ thống nghiên cứu khép kín",
            [
                ("Hợp nhất trọn vẹn 4 phân hệ ", 11.4, False, False, TEXT_BODY),
                (
                    "Đọc sâu PDF · Đồ thị Tri thức · Ghi chú · Soạn thảo LaTeX",
                    11.4,
                    True,
                    False,
                    NAVY,
                ),
                (" trên một nền tảng duy nhất.", 11.4, False, False, TEXT_BODY),
            ],
        ),
        (
            "2. Kiến trúc Agentic RAG kiểm chứng",
            [
                ("Kết hợp đồng bộ ", 11.4, False, False, TEXT_BODY),
                ("Advanced RAG", 11.4, True, False, TEAL_DARK),
                (", ", 11.4, False, False, TEXT_BODY),
                ("GraphRAG", 11.4, True, False, BLUE_DARK),
                (", ", 11.4, False, False, TEXT_BODY),
                ("ReAct", 11.4, True, False, TEAL_DARK),
                (" & ", 11.4, False, False, TEXT_BODY),
                ("CRAG", 11.4, True, False, BLUE_DARK),
                (" với ánh xạ tọa độ ", 11.4, False, False, TEXT_BODY),
                ("2D Bbox", 11.4, True, False, NAVY),
                (" minh bạch.", 11.4, False, False, TEXT_BODY),
            ],
        ),
        (
            "3. Hoàn thiện & Triển khai thực tế",
            [
                ("Vận hành đồng bộ trên ", 11.4, False, False, TEXT_BODY),
                ("PostgreSQL 16 ACID", 11.4, True, False, NAVY),
                (", cô lập biên dịch trong ", 11.4, False, False, TEXT_BODY),
                ("E2B Sandbox", 11.4, True, False, NAVY),
                (" và triển khai thực tế trên ", 11.4, False, False, TEXT_BODY),
                ("100 bài báo arXiv", 11.4, True, False, NAVY),
                (".", 11.4, False, False, TEXT_BODY),
            ],
        ),
    ]

    c_w = 3.82
    c_gap = 0.21
    for i, (title, runs) in enumerate(contributions):
        cx = 0.72 + i * (c_w + c_gap)
        cy = top_y + 0.54
        ch = 1.72
        add_rect(slide, cx, cy, c_w, ch, WHITE, TEAL_BORDER, 1.0, rounded=True, radius=0.08)
        add_rect(slide, cx + 0.04, cy, c_w - 0.08, 0.055, TEAL)
        add_textbox(
            slide,
            cx + 0.16,
            cy + 0.16,
            c_w - 0.32,
            0.36,
            title,
            font_size=11.8,
            bold=True,
            color=NAVY,
        )
        tb = add_textbox(slide, cx + 0.16, cy + 0.56, c_w - 0.32, 1.04)
        add_rich_paragraph(tb.text_frame, runs, first=True, line_spacing=1.24)

    # Bottom Band: 3-Phase Open-Source Roadmap
    bot_y = 4.24
    bot_h = 2.66
    add_rect(slide, 0.53, bot_y, 12.27, bot_h, SURFACE, BORDER, 1.0, rounded=True, radius=0.06)
    k2 = add_rect(
        slide, 0.72, bot_y + 0.14, 4.45, 0.30, BLUE_BG, BLUE_BORDER, 0.9, rounded=True, radius=0.5
    )
    tf2 = k2.text_frame
    tf2.vertical_anchor = MSO_ANCHOR.MIDDLE
    add_rich_paragraph(
        tf2,
        [("Lộ trình phát triển Mã nguồn mở (Open-Source)", 10.5, True, False, BLUE_DARK)],
        align=PP_ALIGN.CENTER,
    )

    phases = [
        (
            "Giai đoạn 01 · Triển khai Lab",
            "Đóng gói & Chia sẻ chỉ mục",
            [
                ("Phát hành gói ", 11.2, False, False, TEXT_BODY),
                ("Docker", 11.2, True, False, NAVY),
                (
                    " cho phòng Lab tự triển khai; chia sẻ chỉ mục vector dùng chung cho các tài liệu phổ biến.",
                    11.2,
                    False,
                    False,
                    TEXT_BODY,
                ),
            ],
        ),
        (
            "Giai đoạn 02 · Tự chủ hạ tầng",
            "Local LLM & Biên dịch nội bộ",
            [
                (
                    "Hỗ trợ mô hình ngôn ngữ nội bộ và máy chủ biên dịch LaTeX tại chỗ, giảm chi phí vận hành và tăng bảo mật.",
                    11.2,
                    False,
                    False,
                    TEXT_BODY,
                ),
            ],
        ),
        (
            "Giai đoạn 03 · Mở rộng quy mô",
            "OCR bản quét & Cộng tác",
            [
                ("Tích hợp nhận dạng ký tự quang học ", 11.2, False, False, TEXT_BODY),
                ("OCR", 11.2, True, False, NAVY),
                (
                    " cho tài liệu PDF dạng ảnh quét và đồng biên soạn bản thảo thời gian thực.",
                    11.2,
                    False,
                    False,
                    TEXT_BODY,
                ),
            ],
        ),
    ]

    p_w = 3.68
    p_arrow = 0.42
    for i, (pill_txt, title, runs) in enumerate(phases):
        px = 0.72 + i * (p_w + p_arrow)
        py = bot_y + 0.54
        ph = 1.96
        add_rect(slide, px, py, p_w, ph, WHITE, BLUE_BORDER, 1.0, rounded=True, radius=0.08)
        pill = add_rect(
            slide,
            px + 0.16,
            py + 0.16,
            2.82,
            0.28,
            BLUE_BG,
            BLUE_BORDER,
            0.8,
            rounded=True,
            radius=0.5,
        )
        ptf = pill.text_frame
        ptf.vertical_anchor = MSO_ANCHOR.MIDDLE
        add_rich_paragraph(ptf, [(pill_txt, 9.8, True, False, BLUE_DARK)], align=PP_ALIGN.CENTER)

        add_textbox(
            slide,
            px + 0.16,
            py + 0.52,
            p_w - 0.32,
            0.34,
            title,
            font_size=12.6,
            bold=True,
            color=NAVY,
        )
        tb = add_textbox(slide, px + 0.16, py + 0.88, p_w - 0.32, 0.98)
        add_rich_paragraph(tb.text_frame, runs, first=True, line_spacing=1.22)

        if i < 2:
            add_textbox(
                slide,
                px + p_w,
                py + 0.74,
                p_arrow,
                0.44,
                "→",
                font_size=20.0,
                bold=True,
                color=BLUE,
                align=PP_ALIGN.CENTER,
                valign=MSO_ANCHOR.MIDDLE,
            )

    add_notes(
        slide,
        "Tổng kết lại, đồ án hoàn thành 3 đóng góp cốt lõi: "
        "(1) xây dựng nền tảng nghiên cứu khép kín 4 phân hệ trên một kho tri thức thống nhất; "
        "(2) tích hợp đồng bộ kiến trúc Agentic RAG gồm Advanced RAG, GraphRAG, vòng lặp ReAct và cổng kiểm định CRAG gắn tọa độ 2D Bbox; "
        "và (3) hoàn thiện sản phẩm vận hành ổn định trên PostgreSQL 16 chuẩn ACID, cô lập biên dịch LaTeX trong E2B Sandbox trên tập 100 bài báo arXiv. "
        "Về hướng phát triển, em hoạch định lộ trình Mã nguồn mở (Open-Source) gồm 3 giai đoạn: "
        "Giai đoạn 1 đóng gói Docker và chia sẻ chỉ mục dùng chung cho phòng Lab; "
        "Giai đoạn 2 hỗ trợ mô hình AI nội bộ (Local LLM) và máy chủ biên dịch LaTeX tại chỗ; "
        "và Giai đoạn 3 tích hợp OCR đọc PDF bản quét cùng tính năng cộng tác đồng biên soạn thời gian thực.",
    )


# ==============================================================================
# SLIDE 11 / 11: THANK YOU (LIGHT EDITORIAL — MATCHES slide-datn.html 1-to-1)
# ==============================================================================
def build_slide_11(prs: Presentation) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_bg(slide, WHITE)
    add_top_accent_bar(slide)
    add_corner_logos(slide)

    add_textbox(
        slide,
        1.50,
        0.26,
        10.33,
        0.36,
        "TRƯỜNG ĐẠI HỌC MỎ - ĐỊA CHẤT",
        font_size=15.0,
        bold=True,
        color=NAVY,
        align=PP_ALIGN.CENTER,
        valign=MSO_ANCHOR.MIDDLE,
    )
    add_textbox(
        slide,
        1.50,
        0.62,
        10.33,
        0.32,
        "KHOA CÔNG NGHỆ THÔNG TIN",
        font_size=13.0,
        bold=True,
        color=TEXT_MUTED,
        align=PP_ALIGN.CENTER,
        valign=MSO_ANCHOR.MIDDLE,
    )

    add_textbox(
        slide,
        1.00,
        2.75,
        11.33,
        1.15,
        "TRÂN TRỌNG CẢM ƠN!",
        font_size=44.0,
        bold=True,
        color=NAVY,
        align=PP_ALIGN.CENTER,
        valign=MSO_ANCHOR.MIDDLE,
    )

    add_rect(slide, 6.22, 4.08, 0.45, 0.055, BLUE, rounded=True, radius=0.5)
    add_rect(slide, 6.67, 4.08, 0.45, 0.055, TEAL, rounded=True, radius=0.5)

    add_textbox(
        slide,
        1.20,
        4.38,
        10.93,
        0.66,
        "Em xin chân thành cảm ơn Quý Thầy Cô trong Hội đồng đã lắng nghe!",
        font_size=18.5,
        bold=True,
        color=TEAL,
        align=PP_ALIGN.CENTER,
        valign=MSO_ANCHOR.MIDDLE,
    )

    add_slide_num(slide, 11)
    add_notes(
        slide,
        "Trên đây là toàn bộ phần trình bày Đồ án Tốt nghiệp của em. Em xin chân thành cảm ơn Chủ tịch Hội đồng và Quý Thầy Cô đã lắng nghe. "
        "Em rất mong nhận được các câu hỏi và ý kiến đóng góp từ Quý Thầy Cô ạ!",
    )


def main() -> None:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    builders = [
        build_slide_1,
        build_slide_2,
        build_slide_3,
        build_slide_4,
        build_slide_5,
        build_slide_6,
        build_slide_7,
        build_slide_8,
        build_slide_9,
        build_slide_10,
        build_slide_11,
    ]
    for fn in builders:
        fn(prs)

    html_notes = [
        html_lib.unescape(m)
        for m in re.findall(
            r'data-notes="([^"]+)"', (ROOT / "index.html").read_text(encoding="utf-8")
        )
    ]
    assert len(html_notes) == TOTAL_SLIDES, f"Expected {TOTAL_SLIDES} data-notes in index.html"
    for slide, note_text in zip(prs.slides, html_notes, strict=True):
        add_notes(slide, note_text)

    prs.save(str(OUT_PATH))
    size_mb = OUT_PATH.stat().st_size / (1024 * 1024)
    print(f"Saved {OUT_PATH} ({len(prs.slides)} slides, {size_mb:.2f} MB)")


if __name__ == "__main__":
    main()
