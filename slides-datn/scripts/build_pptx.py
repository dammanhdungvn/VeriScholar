# ruff: noqa: E501
"""Build the 15-slide VeriScholar DATN PowerPoint presentation (.pptx).

Run with:
    uv run --with python-pptx --with pillow python slides-datn/scripts/build_pptx.py
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = ROOT.parent
PNG_DIR = ROOT / "assets" / "png"
LOGO_DIR = ROOT / "assets" / "logos"
REPORT_FIG_DIR = REPO_ROOT / "report-datn" / "figures"
TECH_LOGO_DIR = REPORT_FIG_DIR / "logos"
FRONTEND_DIR = REPORT_FIG_DIR / "frontend"
OUT_PATH = ROOT / "VeriScholar_DATN_Presentation.pptx"

TOTAL_SLIDES = 15
FONT_MAIN = "Segoe UI"

# Brand Palette
NAVY = RGBColor(0x0F, 0x29, 0x4A)
NAVY_MID = RGBColor(0x1E, 0x3A, 0x5F)
NAVY_LIGHT = RGBColor(0xE2, 0xE8, 0xF0)
BLUE = RGBColor(0x1D, 0x4E, 0xD8)
BLUE_BG = RGBColor(0xEF, 0xF6, 0xFF)
TEAL = RGBColor(0x0D, 0x94, 0x88)
TEAL_DARK = RGBColor(0x0F, 0x76, 0x6E)
TEAL_BG = RGBColor(0xF0, 0xFD, 0xFA)
AMBER = RGBColor(0xD9, 0x77, 0x06)
AMBER_DARK = RGBColor(0xB4, 0x53, 0x09)
AMBER_BG = RGBColor(0xFF, 0xFB, 0xEB)
RED = RGBColor(0xDC, 0x26, 0x26)
RED_BG = RGBColor(0xFE, 0xF2, 0xF2)
BG_SLIDE = RGBColor(0xF8, 0xFA, 0xFC)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
BORDER = RGBColor(0xCB, 0xD5, 0xE1)
TEXT_DARK = RGBColor(0x0F, 0x17, 0x2A)
TEXT_BODY = RGBColor(0x33, 0x41, 0x55)
TEXT_MUTED = RGBColor(0x64, 0x74, 0x8B)

THESIS_TITLE = (
    "Xây dựng nền tảng AI hỗ trợ nghiên cứu và viết bài báo khoa học tại VinUni "
    "dựa trên Agentic RAG, truy xuất tri thức học thuật và kiểm chứng trích dẫn"
)


def set_bg(slide, color: RGBColor) -> None:
    bg = slide.background
    fill = bg.fill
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
        shape.adjustments[0] = 0.06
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
    if text:
        run = p.add_run()
        run.text = text
        run.font.name = FONT_MAIN
        run.font.size = Pt(font_size)
        run.font.bold = bold
        run.font.italic = italic
        run.font.color.rgb = color
    return tb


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
    notes_slide = slide.notes_slide
    tf = notes_slide.notes_text_frame
    tf.text = text.strip()


def add_slide_number_badge(slide, num: int, dark_bg: bool = False) -> None:
    pill_fill = TEAL if dark_bg else NAVY
    pill = add_rect(slide, 12.12, 7.05, 0.92, 0.32, pill_fill, rounded=True)
    if pill.adjustments:
        pill.adjustments[0] = 0.45
    tf = pill.text_frame
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = f"{num} / {TOTAL_SLIDES}"
    r.font.name = FONT_MAIN
    r.font.size = Pt(11.5)
    r.font.bold = True
    r.font.color.rgb = WHITE


def add_chrome(
    slide,
    section_label: str,
    title: str,
    slide_num: int,
    badge_color: RGBColor = NAVY,
) -> None:
    set_bg(slide, BG_SLIDE)
    # Top accent bar
    add_rect(slide, 0, 0, 13.333, 0.08, NAVY)
    add_rect(slide, 0, 0, 3.6, 0.08, TEAL)

    # Section badge pill
    badge_w = max(2.2, min(4.6, 0.115 * len(section_label) + 0.55))
    badge = add_rect(slide, 0.45, 0.22, badge_w, 0.30, badge_color, rounded=True)
    if badge.adjustments:
        badge.adjustments[0] = 0.45
    tf = badge.text_frame
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = Inches(0.12)
    tf.margin_right = Inches(0.12)
    p = tf.paragraphs[0]
    r = p.add_run()
    r.text = section_label
    r.font.name = FONT_MAIN
    r.font.size = Pt(10.5)
    r.font.bold = True
    r.font.color.rgb = WHITE

    # Mini logos top-right
    add_picture_fit(slide, LOGO_DIR / "logo_humg.png", 11.78, 0.16, 0.52, 0.52)
    add_picture_fit(slide, LOGO_DIR / "logo_khoa_cntt.png", 12.36, 0.16, 0.52, 0.52)

    # Slide title
    add_textbox(
        slide,
        0.45,
        0.58,
        11.2,
        0.52,
        title,
        font_size=23,
        bold=True,
        color=NAVY,
        valign=MSO_ANCHOR.MIDDLE,
    )

    # Subtle divider line
    add_rect(slide, 0.45, 1.14, 12.43, 0.02, BORDER)

    # Footer divider + text + mandatory slide number
    add_rect(slide, 0.45, 6.96, 12.43, 0.015, BORDER)
    add_textbox(
        slide,
        0.45,
        7.06,
        7.5,
        0.30,
        "ĐATN Ngành Công nghệ Thông tin · Trường ĐH Mỏ - Địa chất (HUMG)",
        font_size=10.5,
        color=TEXT_MUTED,
        valign=MSO_ANCHOR.MIDDLE,
    )
    add_textbox(
        slide,
        8.6,
        7.06,
        3.3,
        0.30,
        "VeriScholar · Agentic RAG Platform",
        font_size=10.5,
        bold=True,
        color=NAVY_MID,
        align=PP_ALIGN.RIGHT,
        valign=MSO_ANCHOR.MIDDLE,
    )
    add_slide_number_badge(slide, slide_num, dark_bg=False)


def add_bullet_cards(
    slide,
    items: list[tuple[str, str, RGBColor, RGBColor]],
    top: float = 1.28,
    height: float = 1.24,
) -> None:
    """Render 2 or 3 crisp horizontal callout cards side by side."""
    n = len(items)
    gap = 0.22
    total_w = 12.43
    card_w = (total_w - gap * (n - 1)) / n
    for idx, (tag, body, accent, soft_bg) in enumerate(items):
        x = 0.45 + idx * (card_w + gap)
        add_rect(slide, x, top, card_w, height, WHITE, BORDER, line_pt=1.0, rounded=True)
        add_rect(slide, x, top, 0.09, height, accent)
        # Tag pill
        pill_w = min(card_w - 0.35, max(1.35, 0.11 * len(tag) + 0.38))
        pill = add_rect(
            slide, x + 0.20, top + 0.11, pill_w, 0.26, soft_bg, accent, line_pt=0.8, rounded=True
        )
        if pill.adjustments:
            pill.adjustments[0] = 0.4
        ptf = pill.text_frame
        ptf.vertical_anchor = MSO_ANCHOR.MIDDLE
        pp = ptf.paragraphs[0]
        pp.alignment = PP_ALIGN.CENTER
        pr = pp.add_run()
        pr.text = tag
        pr.font.name = FONT_MAIN
        pr.font.size = Pt(10)
        pr.font.bold = True
        pr.font.color.rgb = accent

        add_textbox(
            slide,
            x + 0.20,
            top + 0.42,
            card_w - 0.32,
            height - 0.48,
            body,
            font_size=12.8,
            color=TEXT_BODY,
        )


def add_figure_card(
    slide,
    img_path: Path,
    caption: str,
    top: float = 2.66,
    height: float = 4.18,
) -> None:
    add_rect(slide, 0.45, top, 12.43, height, WHITE, BORDER, line_pt=1.1, rounded=True)
    img_h = height - 0.50
    add_picture_fit(slide, img_path, 0.62, top + 0.10, 12.09, img_h)
    add_textbox(
        slide,
        0.65,
        top + height - 0.38,
        12.03,
        0.32,
        caption,
        font_size=11.5,
        bold=True,
        italic=True,
        color=NAVY_MID,
        align=PP_ALIGN.CENTER,
        valign=MSO_ANCHOR.MIDDLE,
    )


def build_deck() -> None:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # =========================================================================
    # SLIDE 1: COVER — 1. ĐỀ TÀI
    # =========================================================================
    s1 = prs.slides.add_slide(blank)
    set_bg(s1, NAVY)
    # Decorative geometric accent bands
    add_rect(s1, 0, 0, 13.333, 0.14, TEAL)
    add_rect(s1, 0, 7.36, 13.333, 0.14, AMBER)
    add_rect(
        s1, 0.55, 0.42, 12.23, 1.05, NAVY_MID, RGBColor(0x33, 0x55, 0x7A), line_pt=1.0, rounded=True
    )

    add_textbox(
        s1,
        0.78,
        0.52,
        8.8,
        0.36,
        "TRƯỜNG ĐẠI HỌC MỎ - ĐỊA CHẤT (HUMG)",
        font_size=15,
        bold=True,
        color=RGBColor(0x99, 0xF6, 0xE4),
    )
    add_textbox(
        s1,
        0.78,
        0.88,
        8.8,
        0.42,
        "KHOA CÔNG NGHỆ THÔNG TIN · BỘ MÔN HỆ THỐNG THÔNG TIN & TRI THỨC",
        font_size=13,
        bold=True,
        color=WHITE,
    )
    # White badge behind logos so PNGs pop cleanly on navy
    add_rect(s1, 10.65, 0.53, 1.92, 0.84, WHITE, rounded=True)
    add_picture_fit(s1, LOGO_DIR / "logo_humg.png", 10.76, 0.59, 0.78, 0.72)
    add_picture_fit(s1, LOGO_DIR / "logo_khoa_cntt.png", 11.66, 0.59, 0.78, 0.72)

    # Kicker
    kicker = add_rect(s1, 3.65, 1.78, 6.03, 0.40, TEAL, rounded=True)
    if kicker.adjustments:
        kicker.adjustments[0] = 0.45
    ktf = kicker.text_frame
    ktf.vertical_anchor = MSO_ANCHOR.MIDDLE
    kp = ktf.paragraphs[0]
    kp.alignment = PP_ALIGN.CENTER
    kr = kp.add_run()
    kr.text = "BÁO CÁO BẢO VỆ ĐỒ ÁN TỐT NGHIỆP ĐẠI HỌC — NĂM 2026"
    kr.font.name = FONT_MAIN
    kr.font.size = Pt(13)
    kr.font.bold = True
    kr.font.color.rgb = WHITE

    # Main Thesis Title (VERBATIM)
    add_textbox(
        s1,
        0.75,
        2.36,
        11.83,
        2.15,
        THESIS_TITLE,
        font_size=26.5,
        bold=True,
        color=WHITE,
        align=PP_ALIGN.CENTER,
        valign=MSO_ANCHOR.MIDDLE,
    )

    # Subtitle
    add_textbox(
        s1,
        1.2,
        4.52,
        10.93,
        0.48,
        "VeriScholar — Nền tảng tích hợp Advanced RAG, GraphRAG và Agentic RAG đa công cụ",
        font_size=16,
        italic=True,
        color=RGBColor(0xCB, 0xD5, 0xE1),
        align=PP_ALIGN.CENTER,
        valign=MSO_ANCHOR.MIDDLE,
    )

    # Metadata panel
    add_rect(
        s1, 0.85, 5.25, 11.63, 1.48, NAVY_MID, RGBColor(0x33, 0x55, 0x7A), line_pt=1.0, rounded=True
    )
    add_rect(s1, 6.65, 5.45, 0.02, 1.08, RGBColor(0x47, 0x6A, 0x91))

    add_textbox(
        s1,
        1.15,
        5.42,
        5.3,
        0.40,
        "Sinh viên thực hiện:  Đàm Mạnh Dũng",
        font_size=15,
        bold=True,
        color=WHITE,
    )
    add_textbox(
        s1,
        1.15,
        5.88,
        5.3,
        0.36,
        "MSSV: 2221050359  ·  Lớp: DCCTCT67_09B",
        font_size=13.5,
        color=RGBColor(0xE2, 0xE8, 0xF0),
    )
    add_textbox(
        s1,
        1.15,
        6.26,
        5.3,
        0.32,
        "Chuyên ngành: Hệ thống thông tin",
        font_size=12.5,
        color=RGBColor(0x94, 0xA3, 0xB8),
    )

    add_textbox(
        s1,
        6.98,
        5.42,
        5.2,
        0.40,
        "Giảng viên hướng dẫn:  ThS. Vũ Lan Phương",
        font_size=15,
        bold=True,
        color=WHITE,
    )
    add_textbox(
        s1,
        6.98,
        5.88,
        5.2,
        0.36,
        "Đơn vị: Khoa Công nghệ Thông tin — HUMG",
        font_size=13.5,
        color=RGBColor(0xE2, 0xE8, 0xF0),
    )
    add_textbox(
        s1,
        6.98,
        6.26,
        5.2,
        0.32,
        "Hà Nội, tháng 12 năm 2026",
        font_size=12.5,
        color=RGBColor(0x94, 0xA3, 0xB8),
    )

    add_slide_number_badge(s1, 1, dark_bg=True)
    add_notes(
        s1,
        "Kính chào quý thầy cô trong Hội đồng bảo vệ Đồ án Tốt nghiệp. Em là Đàm Mạnh Dũng, sinh viên lớp DCCTCT67_09B, "
        "chuyên ngành Hệ thống thông tin. Hôm nay em xin trình bày đề tài: 'Xây dựng nền tảng AI hỗ trợ nghiên cứu và viết bài báo khoa học tại VinUni dựa trên Agentic RAG, truy xuất tri thức học thuật và kiểm chứng trích dẫn' — mang tên VeriScholar.",
    )

    # =========================================================================
    # SLIDE 2: 2. NỘI DUNG (AGENDA)
    # =========================================================================
    s2 = prs.slides.add_slide(blank)
    add_chrome(s2, "2. NỘI DUNG TRÌNH BÀY", "Nội dung báo cáo (Thời lượng: 15 phút)", 2, NAVY)

    agenda = [
        ("01", "Đề tài", "Giới thiệu tên đề tài và phạm vi nghiên cứu VeriScholar", "1 phút", NAVY),
        ("02", "Nội dung", "Cấu trúc tổng quan bài trình bày 6 phần", "—", NAVY_MID),
        (
            "03",
            "Lý do & Mục tiêu",
            "4 điểm nghẽn thực tế trong nghiên cứu khoa học và mục tiêu nền tảng",
            "2 phút",
            BLUE,
        ),
        (
            "04",
            "Cơ sở lý thuyết & Công nghệ",
            "Mạch tiến hóa RAG → GraphRAG → Agentic RAG, kiến trúc & công nghệ",
            "6 phút",
            TEAL,
        ),
        (
            "05",
            "Demo & Đánh giá thực nghiệm",
            "Demo trực tiếp 3 không gian, ảnh giao diện thực tế & bảng đối chứng",
            "4 phút",
            AMBER,
        ),
        (
            "06",
            "Kết luận & Hướng phát triển",
            "Đóng góp cốt lõi, hạn chế và lộ trình mở rộng hệ thống",
            "2 phút",
            NAVY,
        ),
    ]
    for idx, (num, heading, desc, mins, accent) in enumerate(agenda):
        y = 1.38 + idx * 0.89
        add_rect(s2, 0.65, y, 12.03, 0.76, WHITE, BORDER, line_pt=1.0, rounded=True)
        # Number box
        nb = add_rect(s2, 0.80, y + 0.13, 0.62, 0.50, accent, rounded=True)
        ntf = nb.text_frame
        ntf.vertical_anchor = MSO_ANCHOR.MIDDLE
        np = ntf.paragraphs[0]
        np.alignment = PP_ALIGN.CENTER
        nr = np.add_run()
        nr.text = num
        nr.font.name = FONT_MAIN
        nr.font.size = Pt(15)
        nr.font.bold = True
        nr.font.color.rgb = WHITE

        add_textbox(
            s2,
            1.62,
            y + 0.10,
            3.35,
            0.56,
            heading,
            font_size=15.5,
            bold=True,
            color=NAVY,
            valign=MSO_ANCHOR.MIDDLE,
        )
        add_textbox(
            s2,
            5.00,
            y + 0.10,
            6.25,
            0.56,
            desc,
            font_size=13.5,
            color=TEXT_BODY,
            valign=MSO_ANCHOR.MIDDLE,
        )

        # Time pill
        tp = add_rect(s2, 11.42, y + 0.20, 1.06, 0.36, BG_SLIDE, BORDER, line_pt=0.8, rounded=True)
        if tp.adjustments:
            tp.adjustments[0] = 0.45
        ttf = tp.text_frame
        ttf.vertical_anchor = MSO_ANCHOR.MIDDLE
        tp_p = ttf.paragraphs[0]
        tp_p.alignment = PP_ALIGN.CENTER
        tr = tp_p.add_run()
        tr.text = mins
        tr.font.name = FONT_MAIN
        tr.font.size = Pt(11.5)
        tr.font.bold = True
        tr.font.color.rgb = accent

    add_notes(
        s2,
        "Bài trình bày của em gồm 6 phần chính trong 15 phút: bắt đầu từ lý do và mục tiêu xây dựng VeriScholar, "
        "đi sâu vào phần cơ sở lý thuyết và công nghệ theo mạch RAG -> GraphRAG -> Agentic RAG, sau đó demo trực tiếp hệ thống, trình bày kết quả thực nghiệm và kết luận.",
    )

    # =========================================================================
    # SLIDE 3: 3. LÝ DO & MỤC TIÊU (1) — BÀI TOÁN THỰC TẾ
    # =========================================================================
    s3 = prs.slides.add_slide(blank)
    add_chrome(
        s3,
        "LÝ DO & MỤC TIÊU NGHIÊN CỨU",
        "Quy trình nghiên cứu khoa học hiện nay đứt gãy ở bốn khâu trọng yếu",
        3,
        BLUE,
    )

    add_bullet_cards(
        s3,
        [
            (
                "4 Điểm nghẽn thực tế",
                "Sàng lọc bài báo · Đọc sâu PDF · Tổng hợp liên bài · Gỡ lỗi LaTeX.",
                RED,
                RED_BG,
            ),
            (
                "Khoảng trống công cụ hiện có",
                "ChatPDF, NotebookLM, Overleaf rời rạc; thiếu đối soát tọa độ gốc.",
                BLUE,
                BLUE_BG,
            ),
        ],
        top=1.28,
        height=1.18,
    )
    add_figure_card(
        s3,
        PNG_DIR / "01-llm-hallucination-problem.png",
        "Hình 1: Bốn điểm nghẽn thực tế trong chu trình nghiên cứu khoa học dẫn tới yêu cầu xây dựng VeriScholar",
        top=2.62,
        height=4.22,
    )
    add_notes(
        s3,
        "Xuất phát từ thực tế nghiên cứu và công bố quốc tế tại môi trường đại học nghiên cứu như VinUni, người làm khoa học thường mất rất nhiều thời gian chuyển đổi giữa các công cụ rời rạc: "
        "tìm kiếm bài báo, đọc PDF, ghi chú so sánh rồi sang Overleaf gõ LaTeX. Trong khi đó, LLM thông thường lại hay suy diễn và bịa nguồn trích dẫn. Đó là lý do em lựa chọn đề tài này.",
    )

    # =========================================================================
    # SLIDE 4: 3. LÝ DO & MỤC TIÊU (2) — MỤC TIÊU VERISCHOLAR
    # =========================================================================
    s4 = prs.slides.add_slide(blank)
    add_chrome(
        s4,
        "LÝ DO & MỤC TIÊU NGHIÊN CỨU",
        "VeriScholar hợp nhất ba phân hệ học thuật trên một lõi AI kiểm chứng",
        4,
        BLUE,
    )

    add_textbox(
        s4,
        0.45,
        1.26,
        12.43,
        0.42,
        "Hợp nhất 3 không gian học thuật trên cùng một lõi AI có kiểm chứng nguồn và bảo vệ quyền riêng tư học giả:",
        font_size=15,
        bold=True,
        color=TEXT_DARK,
    )

    pillars = [
        (
            "1. Không gian Đọc sâu PDF",
            "/reading · Socratic Assistant",
            "Truy xuất tri thức chính xác kết hợp Advanced RAG; mọi câu trả lời đều gắn thẻ trích dẫn nhảy thẳng tới khung tọa độ gốc trên PDF.",
            TEAL,
            TEAL_BG,
        ),
        (
            "2. Đồ thị Tri thức Liên bài",
            "/graph · GraphRAG & Wiki",
            "Tự động trích xuất mạng thực thể (Bài báo – Phương pháp – Bộ dữ liệu – Kết quả) và sinh trang tổng hợp cộng đồng hỗ trợ so sánh liên bài.",
            BLUE,
            BLUE_BG,
        ),
        (
            "3. Soạn thảo LaTeX Tự phục hồi",
            "/writing · Co-Author Sandbox",
            "Tác nhân Agentic AI hỗ trợ viết bản thảo học thuật, chuẩn hóa BibTeX và tự động phát hiện – sửa lỗi biên dịch LaTeX trong môi trường cô lập.",
            AMBER,
            AMBER_BG,
        ),
    ]
    for i, (head, sub, desc, accent, soft) in enumerate(pillars):
        x = 0.45 + i * 4.21
        add_rect(s4, x, 1.78, 4.00, 2.72, WHITE, BORDER, line_pt=1.1, rounded=True)
        add_rect(s4, x, 1.78, 4.00, 0.12, accent)
        add_textbox(s4, x + 0.22, 2.02, 3.56, 0.38, head, font_size=16, bold=True, color=NAVY)
        badge = add_rect(s4, x + 0.22, 2.44, 2.55, 0.28, soft, accent, line_pt=0.8, rounded=True)
        if badge.adjustments:
            badge.adjustments[0] = 0.45
        btf = badge.text_frame
        btf.vertical_anchor = MSO_ANCHOR.MIDDLE
        bp = btf.paragraphs[0]
        bp.alignment = PP_ALIGN.CENTER
        br = bp.add_run()
        br.text = sub
        br.font.name = FONT_MAIN
        br.font.size = Pt(10.5)
        br.font.bold = True
        br.font.color.rgb = accent
        add_textbox(s4, x + 0.22, 2.86, 3.56, 1.48, desc, font_size=13.2, color=TEXT_BODY)

    # Quantitative Objectives Strip
    add_rect(s4, 0.45, 4.74, 12.43, 2.04, WHITE, BORDER, line_pt=1.1, rounded=True)
    add_rect(s4, 0.45, 4.74, 0.10, 2.04, NAVY)
    add_textbox(
        s4,
        0.72,
        4.86,
        11.9,
        0.34,
        "5 Mục tiêu kỹ thuật định lượng cụ thể của đề tài:",
        font_size=14.5,
        bold=True,
        color=NAVY,
    )

    metrics = [
        ("CAS SHA-256", "Khử trùng lặp tệp PDF nhị phân & quản lý vòng đời qua ref_count"),
        ("IoU ≥ 0.85", "Đối chiếu chính xác khung tọa độ trích dẫn trên bản gốc PDF"),
        ("ACID GraphRAG", "Lưu trữ đồng bộ Vector 1536d & Đồ thị 4 thực thể trên PostgreSQL 16"),
        (
            "Self-Healing > 90%",
            "Tác nhân LangGraph ReAct tự sửa lỗi biên dịch LaTeX trong E2B Sandbox",
        ),
        ("BYOK AES-256-GCM", "Mã hóa khóa API người dùng tự cấp, chỉ giải mã tạm thời trên RAM"),
    ]
    for i, (m_head, m_desc) in enumerate(metrics):
        mx = 0.72 + i * 2.40
        add_rect(s4, mx, 5.30, 2.26, 1.32, BG_SLIDE, BORDER, line_pt=0.8, rounded=True)
        add_textbox(
            s4,
            mx + 0.10,
            5.40,
            2.06,
            0.34,
            m_head,
            font_size=12.5,
            bold=True,
            color=TEAL_DARK,
            align=PP_ALIGN.CENTER,
        )
        add_textbox(
            s4,
            mx + 0.10,
            5.76,
            2.06,
            0.80,
            m_desc,
            font_size=10.5,
            color=TEXT_BODY,
            align=PP_ALIGN.CENTER,
        )

    add_notes(
        s4,
        "Mục tiêu của đề tài là xây dựng VeriScholar — một nền tảng duy nhất hợp nhất 3 không gian làm việc cốt lõi: Đọc sâu PDF, Đồ thị tri thức và Soạn thảo LaTeX, "
        "đáp ứng 5 chỉ tiêu kỹ thuật định lượng rõ ràng về lưu trữ, độ chính xác trích dẫn, tính toàn vẹn dữ liệu, tỷ lệ tự sửa lỗi LaTeX và bảo mật khóa API.",
    )

    # =========================================================================
    # SLIDE 5: 4. CƠ SỞ LÝ THUYẾT (1) — RAG & ADVANCED RAG LÀ GÌ?
    # =========================================================================
    s5 = prs.slides.add_slide(blank)
    add_chrome(
        s5,
        "CƠ SỞ LÝ THUYẾT · 1 / 3",
        "RAG và Advanced RAG đảm bảo truy xuất chính xác cho phân hệ Đọc sâu",
        5,
        TEAL,
    )

    add_bullet_cards(
        s5,
        [
            (
                "Kiến trúc gốc · Naive RAG",
                "Chunking · Embedding (1536d) · Vector DB · Similarity Search → LLM.",
                BLUE,
                BLUE_BG,
            ),
            (
                "Nâng cấp · Advanced RAG (Dual Index)",
                "Chunking Overlap · Full-Text BM25 · RRF (k=60) · Cross-Encoder Rerank.",
                TEAL,
                TEAL_BG,
            ),
        ],
        top=1.26,
        height=1.20,
    )
    add_figure_card(
        s5,
        PNG_DIR / "02-naive-rag-vs-hybrid-search.png",
        "Hình 2: Kiến trúc RAG đầy đủ gồm 2 pha Indexing (PDF → Chunks → Embeddings → Vector DB) và Retrieval & Generation",
        top=2.66,
        height=4.18,
    )
    add_notes(
        s5,
        "Đi vào phần Cơ sở lý thuyết, em xin trình bày theo mạch tiến hóa tự nhiên từ RAG -> GraphRAG -> Agentic RAG. "
        "Trước hết, RAG là gì? Nói một cách dễ hình dung, thay vì để LLM tự nhớ kiến thức cũ và dễ bịa thông tin, RAG cho phép hệ thống 'mở đúng trang tài liệu gốc ra tra cứu rồi mới trả lời'. "
        "Tuy nhiên RAG cơ bản chỉ tìm theo ngữ nghĩa nên hay bỏ sót ký hiệu toán hoặc tên mô hình; vì vậy VeriScholar nâng cấp lên Advanced RAG kết hợp cả tìm ngữ nghĩa lẫn từ khóa chính xác và chấm điểm xếp hạng lại.",
    )

    # =========================================================================
    # SLIDE 6: 4. CƠ SỞ LÝ THUYẾT (2) — GRAPHRAG LÀ GÌ?
    # =========================================================================
    s6 = prs.slides.add_slide(blank)
    add_chrome(
        s6,
        "CƠ SỞ LÝ THUYẾT · 2 / 3",
        "GraphRAG mô hình hóa liên kết liên tài liệu bằng đồ thị bốn thực thể",
        6,
        TEAL,
    )

    add_bullet_cards(
        s6,
        [
            (
                "Bài toán quy mô cả thư viện",
                "Đoạn văn rời cục bộ · Thiếu bức tranh so sánh xuyên hàng trăm bài báo.",
                RED,
                RED_BG,
            ),
            (
                "GraphRAG (Tư duy ERD 4 thực thể)",
                "Paper · Method · Dataset · MetricResult · Louvain · Graph Wiki.",
                TEAL,
                TEAL_BG,
            ),
        ],
        top=1.26,
        height=1.20,
    )
    add_figure_card(
        s6,
        PNG_DIR / "10-rag-vs-graphrag.png",
        "Hình 3: So sánh truy xuất đoạn văn rời rạc (RAG) và truy xuất theo Đồ thị Tri thức liên bài (GraphRAG)",
        top=2.62,
        height=4.22,
    )
    add_notes(
        s6,
        "Tiếp theo, GraphRAG là gì? Khi nghiên cứu hàng chục bài báo cùng lúc, tra từng đoạn văn lẻ sẽ không thấy được mối liên hệ tổng thể. "
        "GraphRAG giống như xây dựng một bản đồ liên kết tri thức nối các Bài báo, Phương pháp, Bộ dữ liệu và Kết quả lại với nhau, nhờ đó hệ thống có thể trả lời chính xác các câu hỏi so sánh và tổng hợp xuyên nhiều công trình.",
    )

    # =========================================================================
    # SLIDE 7: 4. CƠ SỞ LÝ THUYẾT (3) — AGENTIC RAG LÀ GÌ?
    # =========================================================================
    s7 = prs.slides.add_slide(blank)
    add_chrome(
        s7,
        "CƠ SỞ LÝ THUYẾT · 3 / 3",
        "Agentic RAG tái sử dụng kho tri thức cho soạn thảo học thuật tin cậy",
        7,
        TEAL,
    )

    add_bullet_cards(
        s7,
        [
            (
                "Máy trạng thái quy trình (ReAct)",
                "Planning · Memory · Vòng lặp Observation tự kiểm tra và sửa lỗi.",
                BLUE,
                BLUE_BG,
            ),
            (
                "3 Nhóm công cụ thực thi",
                "Search (HybridSearch, ArXivSearch) · Knowledge Graph · LaTeX Sandbox.",
                AMBER,
                AMBER_BG,
            ),
        ],
        top=1.26,
        height=1.20,
    )
    add_figure_card(
        s7,
        PNG_DIR / "03-static-vs-agentic-rag.png",
        "Hình 4: Bước tiến từ RAG tĩnh một chiều sang vòng lặp suy luận và hành động Agentic RAG (ReAct)",
        top=2.62,
        height=4.22,
    )
    add_notes(
        s7,
        "Vậy Agentic RAG là gì? Thưa Hội đồng, bản chất của nó rất dễ hiểu: LLM giống như một bộ não có khả năng suy luận như con người. "
        "Khi ta trang bị thêm cho bộ não đó các công cụ như tìm kiếm kho nội bộ, tra cứu đồ thị tri thức, tìm bài mới trên arXiv hay biên dịch LaTeX để nó tự lập kế hoạch và tự hành động đến khi xong việc, ta gọi đó là Agentic AI — và khi kết hợp với truy xuất tri thức thì tạo nên Agentic RAG.",
    )

    # =========================================================================
    # SLIDE 8: 4. KIẾN TRÚC TỔNG THỂ HỆ THỐNG AI VERISCHOLAR
    # =========================================================================
    s8 = prs.slides.add_slide(blank)
    add_chrome(
        s8,
        "KIẾN TRÚC & CÔNG NGHỆ · 1 / 3",
        "Kiến trúc tổng thể VeriScholar hợp nhất hai pha lập chỉ mục và suy luận",
        8,
        TEAL,
    )

    add_bullet_cards(
        s8,
        [
            (
                "Pha 1 · Xây dựng Tri thức",
                "Nạp PDF qua CAS SHA-256, phân đoạn bảo toàn ngữ cảnh & công thức, lập chỉ mục kép (Vector + từ khóa) và trích xuất Đồ thị Tri thức.",
                BLUE,
                BLUE_BG,
            ),
            (
                "Pha 2 · Điều phối Agentic RAG",
                "Tiếp nhận câu hỏi, chọn đúng công cụ theo không gian làm việc (Đọc sâu / Đồ thị / LaTeX) và đối soát nguồn trước khi phản hồi.",
                TEAL,
                TEAL_BG,
            ),
        ],
        top=1.26,
        height=1.24,
    )
    add_figure_card(
        s8,
        PNG_DIR / "04-overall-ai-architecture.png",
        "Hình 5: Kiến trúc tổng thể hai pha kết hợp Advanced RAG, GraphRAG và Agentic RAG trong VeriScholar",
        top=2.62,
        height=4.22,
    )
    add_notes(
        s8,
        "Hình 5 trình bày cách VeriScholar hợp nhất 3 trụ cột lý thuyết vừa nêu thành kiến trúc 2 pha: "
        "Pha 1 xử lý tài liệu PDF để dựng đồng thời kho truy xuất lai và đồ thị tri thức; Pha 2 là vòng lặp Agentic RAG trực tiếp phục vụ người nghiên cứu theo thời gian thực.",
    )

    # =========================================================================
    # SLIDE 9: 4. TỰ KIỂM CHỨNG (SELF-REFLECTION) & ĐỐI SOÁT TRÍCH DẪN
    # =========================================================================
    s9 = prs.slides.add_slide(blank)
    add_chrome(
        s9,
        "KIẾN TRÚC & CÔNG NGHỆ · 2 / 3",
        "Tự kiểm chứng bằng chứng và đối soát tọa độ PDF triệt tiêu ảo giác",
        9,
        TEAL,
    )

    add_bullet_cards(
        s9,
        [
            (
                "Vòng lặp Tự kiểm chứng",
                "Trước khi trả lời, tác nhân tự đánh giá độ đầy đủ của bằng chứng: nếu thiếu sẽ tự viết lại truy vấn hoặc tìm bổ sung trên arXiv.",
                AMBER,
                AMBER_BG,
            ),
            (
                "Đối soát tọa độ PDF [Cite:N]",
                "Mỗi phát biểu học thuật đều gắn thẻ trích dẫn [Cite:N]; khi nhấp chuột, giao diện cuộn và tô sáng đúng khung tọa độ trên trang PDF gốc.",
                TEAL,
                TEAL_BG,
            ),
        ],
        top=1.26,
        height=1.24,
    )
    add_figure_card(
        s9,
        PNG_DIR / "08-self-reflection-grounding.png",
        "Hình 6: Quy trình tự kiểm chứng bằng chứng (Self-Reflection) và ánh xạ trích dẫn [Cite:N] về bản gốc PDF",
        top=2.62,
        height=4.22,
    )
    add_notes(
        s9,
        "Để triệt tiêu ảo giác trích dẫn — yêu cầu sống còn trong nghiên cứu khoa học — VeriScholar áp dụng tầng tự kiểm chứng (Self-Reflection). "
        "Hệ thống chỉ được phép tổng hợp câu trả lời khi bằng chứng đạt ngưỡng tin cậy, đồng thời gắn sẵn thẻ [Cite:N] liên kết thẳng tới tọa độ thực tế trên trang PDF gốc để học giả kiểm tra trong 1 giây.",
    )

    # =========================================================================
    # SLIDE 10: 4. CÔNG NGHỆ & HẠ TẦNG TRIỂN KHAI (TECH STACK SHOWCASE)
    # =========================================================================
    s10 = prs.slides.add_slide(blank)
    add_chrome(
        s10,
        "KIẾN TRÚC & CÔNG NGHỆ · 3 / 3",
        "Kiến trúc Lục giác bốn tầng đảm bảo tách biệt miền nghiệp vụ và hạ tầng",
        10,
        TEAL,
    )

    tiers = [
        (
            "Tầng 1 · Giao diện Nghiên cứu (Frontend)",
            "React 19 · TypeScript · Tailwind CSS · PDF Canvas 2D Bbox · SSE Streaming",
            "Tối ưu trải nghiệm đọc sâu PDF đa cột, khám phá đồ thị tương tác và soạn thảo LaTeX trực tiếp.",
            [TECH_LOGO_DIR / "react.png"],
            BLUE,
            BLUE_BG,
        ),
        (
            "Tầng 2 · Lõi Nghiệp vụ & Điều phối AI (Backend)",
            "FastAPI · Python · Kiến trúc Lục giác · LangGraph ReAct · Nhóm mô hình GPT-6",
            "Cô lập lõi miền nghiệp vụ thuần khiết; hỗ trợ 4 mô hình chính thức: gpt-6-luna, gpt-6.1-terra, gpt-6.1-sol, gpt-6-astra.",
            [
                TECH_LOGO_DIR / "fastapi.png",
                TECH_LOGO_DIR / "python.png",
                TECH_LOGO_DIR / "langgraph.png",
            ],
            TEAL,
            TEAL_BG,
        ),
        (
            "Tầng 3 · Cơ sở dữ liệu & Bộ nhớ đệm (Data Layer)",
            "PostgreSQL 16 + pgvector (ACID) · Redis · Kho nhị phân CAS SHA-256",
            "Hợp nhất 20 bảng quan hệ, chỉ mục vector 1536 chiều và đồ thị tri thức 4 thực thể trong cùng một giao dịch ACID.",
            [TECH_LOGO_DIR / "postgresql.png", TECH_LOGO_DIR / "redis.png"],
            NAVY,
            NAVY_LIGHT,
        ),
        (
            "Tầng 4 · Thực thi, Giám sát & Bảo mật (Infra & Ops)",
            "E2B MicroVM Sandbox · Langfuse Observability · Docker · Azure · BYOK AES-256-GCM",
            "Biên dịch LaTeX cô lập an toàn, truy vết real-time từng bước suy luận AI và mã hóa khóa người dùng tự cấp.",
            [
                TECH_LOGO_DIR / "e2b.png",
                TECH_LOGO_DIR / "langfuse.png",
                TECH_LOGO_DIR / "docker.png",
                TECH_LOGO_DIR / "azure.png",
            ],
            AMBER,
            AMBER_BG,
        ),
    ]

    # Outer visual frame so it cleanly forms Hình 7
    add_rect(s10, 0.45, 1.26, 12.43, 5.56, WHITE, BORDER, line_pt=1.1, rounded=True)

    for idx, (t_head, t_stack, t_desc, logos, accent, soft) in enumerate(tiers):
        y = 1.38 + idx * 1.04
        add_rect(s10, 0.68, y, 11.97, 0.94, BG_SLIDE, BORDER, line_pt=0.9, rounded=True)
        add_rect(s10, 0.68, y, 0.11, 0.94, accent)

        add_textbox(s10, 0.94, y + 0.06, 7.6, 0.28, t_head, font_size=13.5, bold=True, color=NAVY)
        add_textbox(
            s10, 0.94, y + 0.34, 7.6, 0.26, t_stack, font_size=11.2, bold=True, color=accent
        )
        add_textbox(s10, 0.94, y + 0.60, 7.6, 0.30, t_desc, font_size=10.5, color=TEXT_BODY)

        # Logos container on right
        logo_box_w = 3.72
        logo_box_x = 8.76
        add_rect(
            s10, logo_box_x, y + 0.12, logo_box_w, 0.70, WHITE, BORDER, line_pt=0.7, rounded=True
        )
        slot_w = (logo_box_w - 0.24) / len(logos)
        for li, lp in enumerate(logos):
            add_picture_fit(s10, lp, logo_box_x + 0.12 + li * slot_w, y + 0.18, slot_w - 0.08, 0.58)

    # Compact 4-item Technology Comparison Strip (Rubric 3: 1.0pt)
    compares = [
        ("PG + pgvector vs Pinecone/Neo4j", "Hợp nhất ACID, không lệch đồng bộ"),
        ("FastAPI Async vs Django", "Tối ưu SSE Streaming & Hexagonal"),
        ("LangGraph vs Linear Chain", "Hỗ trợ vòng lặp kiểm chứng ReAct"),
        ("E2B MicroVM vs TeX cục bộ", "Cô lập an toàn mã nguồn LaTeX"),
    ]
    for ci, (ch, cd) in enumerate(compares):
        cx = 0.68 + ci * 3.03
        add_rect(s10, cx, 5.58, 2.88, 0.76, BG_SLIDE, BORDER, line_pt=0.8, rounded=True)
        add_rect(s10, cx, 5.58, 2.88, 0.07, NAVY)
        add_textbox(
            s10,
            cx + 0.08,
            5.68,
            2.72,
            0.28,
            ch,
            font_size=10.5,
            bold=True,
            color=NAVY,
            align=PP_ALIGN.CENTER,
        )
        add_textbox(
            s10,
            cx + 0.08,
            5.96,
            2.72,
            0.32,
            cd,
            font_size=9.8,
            color=TEXT_BODY,
            align=PP_ALIGN.CENTER,
        )

    add_textbox(
        s10,
        0.65,
        6.42,
        12.03,
        0.34,
        "Hình 7: Ngăn xếp công nghệ bốn tầng (Kiến trúc Lục giác) và lý do lựa chọn so với giải pháp thay thế",
        font_size=11.5,
        bold=True,
        italic=True,
        color=NAVY_MID,
        align=PP_ALIGN.CENTER,
        valign=MSO_ANCHOR.MIDDLE,
    )
    add_notes(
        s10,
        "Về mặt kỹ thuật triển khai, VeriScholar được xây dựng theo Kiến trúc Lục giác gồm 4 tầng rõ ràng như Hình 7: "
        "Frontend bằng React 19 và PDF Canvas; Backend bằng FastAPI kết hợp LangGraph và nhóm mô hình GPT-6; "
        "tầng dữ liệu hợp nhất trên PostgreSQL 16 + pgvector đảm bảo tính ACID; và hạ tầng biên dịch LaTeX cô lập qua E2B Sandbox kèm giám sát Langfuse.",
    )

    # =========================================================================
    # SLIDE 11: 5. DEMO & THỰC NGHIỆM (1) — KỊCH BẢN DEMO TRỰC TIẾP
    # =========================================================================
    s11 = prs.slides.add_slide(blank)
    add_chrome(
        s11,
        "DEMO & THỰC NGHIỆM · 1 / 3",
        "Trình diễn trực tiếp ba kịch bản khép kín trên kho 100 bài báo arXiv",
        11,
        AMBER,
    )

    add_bullet_cards(
        s11,
        [
            (
                "Kịch bản 1 · Đọc sâu PDF",
                "Đặt câu hỏi chuyên sâu về bài báo trên /reading (gpt-6-luna) và nhấp thẻ [Cite:N] đối soát đúng đoạn gốc.",
                TEAL,
                TEAL_BG,
            ),
            (
                "Kịch bản 2 · Đồ thị & arXiv",
                "Hỏi so sánh liên bài trên GraphRAG và kiểm chứng cơ chế tự phát hiện thiếu dữ kiện, gọi tìm kiếm bổ sung.",
                BLUE,
                BLUE_BG,
            ),
            (
                "Kịch bản 3 · LaTeX Sandbox",
                "Yêu cầu trợ lý soạn thảo bảng/công thức LaTeX và tự động phát hiện – sửa lỗi biên dịch trong Sandbox.",
                AMBER,
                AMBER_BG,
            ),
        ],
        top=1.26,
        height=1.26,
    )
    add_figure_card(
        s11,
        PNG_DIR / "09-live-demo-walkthrough.png",
        "Hình 8: Lưu đồ kịch bản Demo trực tiếp các tính năng cốt lõi trên nền tảng VeriScholar",
        top=2.64,
        height=4.20,
    )
    add_notes(
        s11,
        "Sau đây em xin chuyển sang phần Demo trực tiếp hệ thống trên kho dữ liệu thực tế gồm 100 bài báo arXiv thuộc 7 lĩnh vực với 3 kịch bản: "
        "(1) Đọc sâu PDF và đối chiếu tọa độ trích dẫn, (2) Truy vấn liên bài qua Đồ thị Tri thức và tự động bổ sung nguồn, (3) Biên soạn và tự sửa lỗi LaTeX.",
    )

    # =========================================================================
    # SLIDE 12: 5. DEMO & THỰC NGHIỆM (2) — GIAO DIỆN THỰC TẾ 3 KHÔNG GIAN
    # =========================================================================
    s12 = prs.slides.add_slide(blank)
    add_chrome(
        s12,
        "DEMO & THỰC NGHIỆM · 2 / 3",
        "Giao diện vận hành thực tế của ba phân hệ học thuật VeriScholar",
        12,
        AMBER,
    )

    add_rect(s12, 0.45, 1.28, 12.43, 5.54, WHITE, BORDER, line_pt=1.1, rounded=True)

    screens = [
        (
            "1. Đọc sâu PDF & Đối soát Bbox",
            "/reading · Socratic Assistant",
            FRONTEND_DIR / "deep_read_paper.png",
            TEAL,
        ),
        (
            "2. Đồ thị Tri thức GraphRAG",
            "/graph · Knowledge Graph",
            FRONTEND_DIR / "graph.png",
            BLUE,
        ),
        (
            "3. Soạn thảo LaTeX Tự sửa lỗi",
            "/writing · LaTeX Co-Author",
            FRONTEND_DIR / "writing_paper.png",
            AMBER,
        ),
    ]
    for i, (stitle, ssub, spath, accent) in enumerate(screens):
        x = 0.65 + i * 4.08
        add_rect(s12, x, 1.48, 3.88, 4.78, BG_SLIDE, BORDER, line_pt=1.0, rounded=True)
        add_rect(s12, x, 1.48, 3.88, 0.10, accent)
        add_textbox(s12, x + 0.14, 1.66, 3.60, 0.34, stitle, font_size=13.5, bold=True, color=NAVY)
        add_textbox(s12, x + 0.14, 1.98, 3.60, 0.26, ssub, font_size=11, bold=True, color=accent)
        # Image frame
        add_rect(s12, x + 0.14, 2.32, 3.60, 3.76, WHITE, BORDER, line_pt=0.8, rounded=True)
        add_picture_fit(s12, spath, x + 0.20, 2.38, 3.48, 3.64)

    add_textbox(
        s12,
        0.65,
        6.38,
        12.03,
        0.36,
        "Hình 9: Ảnh chụp giao diện thực tế 3 không gian nghiên cứu trên hệ thống VeriScholar",
        font_size=11.5,
        bold=True,
        italic=True,
        color=NAVY_MID,
        align=PP_ALIGN.CENTER,
        valign=MSO_ANCHOR.MIDDLE,
    )
    add_notes(
        s12,
        "Hình 9 ghi lại giao diện thực tế của cả 3 không gian làm việc trên VeriScholar: bên trái là không gian đọc sâu PDF kèm tô sáng vùng trích dẫn gốc, "
        "ở giữa là đồ thị tri thức tương tác giữa các bài báo, và bên phải là trình soạn thảo LaTeX tích hợp trợ lý AI tự biên dịch và sửa lỗi.",
    )

    # =========================================================================
    # SLIDE 13: 5. DEMO & THỰC NGHIỆM (3) — KẾT QUẢ ĐÁNH GIÁ THỰC NGHIỆM
    # =========================================================================
    s13 = prs.slides.add_slide(blank)
    add_chrome(
        s13,
        "DEMO & THỰC NGHIỆM · 3 / 3",
        "Truy xuất kết hợp nâng Recall@5 lên 94.44% với độ bám sát 97.75%",
        13,
        AMBER,
    )

    # Styled native PowerPoint table (Bảng 1)
    add_rect(s13, 0.45, 1.28, 12.43, 3.30, WHITE, BORDER, line_pt=1.1, rounded=True)
    rows, cols = 4, 5
    tbl_shape = s13.shapes.add_table(
        rows, cols, Inches(0.70), Inches(1.48), Inches(11.93), Inches(2.50)
    )
    tbl = tbl_shape.table
    col_widths = [4.53, 1.85, 1.85, 1.85, 1.85]
    for ci, cw in enumerate(col_widths):
        tbl.columns[ci].width = Inches(cw)

    headers = ["Phương pháp Truy xuất", "Recall@5", "MRR@10", "nDCG@10", "Độ trễ P50"]
    data = [
        ["Chỉ tìm theo Ngữ nghĩa (Dense Vector)", "80.56%", "0.7882", "0.7985", "65.12 ms"],
        ["Chỉ tìm theo Từ khóa (Sparse BM25)", "83.33%", "0.7964", "0.8241", "46.21 ms"],
        [
            "VeriScholar (Kết hợp Ngữ nghĩa + Từ khóa + Tái xếp hạng)",
            "94.44%",
            "0.9444",
            "0.9444",
            "93.95 ms",
        ],
    ]

    for ci, h in enumerate(headers):
        cell = tbl.cell(0, ci)
        cell.fill.solid()
        cell.fill.fore_color.rgb = NAVY
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        p = cell.text_frame.paragraphs[0]
        p.alignment = PP_ALIGN.LEFT if ci == 0 else PP_ALIGN.CENTER
        r = p.add_run()
        r.text = h
        r.font.name = FONT_MAIN
        r.font.size = Pt(13)
        r.font.bold = True
        r.font.color.rgb = WHITE

    for ri, row_vals in enumerate(data, start=1):
        is_best = ri == 3
        row_bg = TEAL_BG if is_best else (BG_SLIDE if ri % 2 == 0 else WHITE)
        for ci, val in enumerate(row_vals):
            cell = tbl.cell(ri, ci)
            cell.fill.solid()
            cell.fill.fore_color.rgb = row_bg
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            p = cell.text_frame.paragraphs[0]
            p.alignment = PP_ALIGN.LEFT if ci == 0 else PP_ALIGN.CENTER
            r = p.add_run()
            r.text = val
            r.font.name = FONT_MAIN
            r.font.size = Pt(13)
            r.font.bold = is_best or ci == 0
            r.font.color.rgb = TEAL_DARK if is_best else TEXT_DARK

    add_textbox(
        s13,
        0.65,
        4.10,
        12.03,
        0.36,
        "Bảng 1: Kết quả thực nghiệm đối chứng (Ablation Study) trên bộ 36 truy vấn học thuật chuẩn",
        font_size=11.5,
        bold=True,
        italic=True,
        color=NAVY_MID,
        align=PP_ALIGN.CENTER,
        valign=MSO_ANCHOR.MIDDLE,
    )

    # 4 KPI Highlight Cards
    kpis = [
        (
            "97.75%",
            "Độ bám sát nguồn (Groundedness)",
            "Triệt tiêu hiệu quả hiện tượng suy diễn không có bằng chứng",
            TEAL,
        ),
        (
            "IoU = 0.88",
            "Khớp tọa độ PDF gốc",
            "Vượt mục tiêu ≥ 0.85 khi khoanh vùng trên tài liệu hai cột",
            BLUE,
        ),
        (
            "96.0%",
            "Tự sửa lỗi biên dịch LaTeX",
            "Phục hồi thành công 24/25 ca lỗi thực tế trong E2B Sandbox",
            AMBER,
        ),
        (
            "580 Tests",
            "Kiểm thử tự động pass 100%",
            "340 Backend pytest + 240 Frontend vitest chạy trong 13.02s",
            NAVY,
        ),
    ]
    for i, (val, label, sub, accent) in enumerate(kpis):
        x = 0.45 + i * 3.16
        add_rect(s13, x, 4.78, 2.95, 2.02, WHITE, BORDER, line_pt=1.1, rounded=True)
        add_rect(s13, x, 4.78, 2.95, 0.10, accent)
        add_textbox(
            s13,
            x + 0.15,
            4.98,
            2.65,
            0.56,
            val,
            font_size=26,
            bold=True,
            color=accent,
            align=PP_ALIGN.CENTER,
        )
        add_textbox(
            s13,
            x + 0.15,
            5.56,
            2.65,
            0.36,
            label,
            font_size=12.5,
            bold=True,
            color=NAVY,
            align=PP_ALIGN.CENTER,
        )
        add_textbox(
            s13,
            x + 0.15,
            5.96,
            2.65,
            0.74,
            sub,
            font_size=10.8,
            color=TEXT_BODY,
            align=PP_ALIGN.CENTER,
        )

    add_notes(
        s13,
        "Về đánh giá thực nghiệm trên bộ 36 truy vấn học thuật chuẩn (Bảng 1), phương pháp truy xuất kết hợp trong VeriScholar nâng Recall@5 lên 94.44%, "
        "vượt trội hơn hẳn so với chỉ tìm ngữ nghĩa (80.56%) hay chỉ tìm từ khóa (83.33%). Độ bám sát bằng chứng đạt 97.75%, khớp tọa độ PDF đạt IoU 0.88, tự sửa lỗi LaTeX đạt 96% và toàn bộ 580 ca kiểm thử tự động đều đạt 100%.",
    )

    # =========================================================================
    # SLIDE 14: 6. KẾT LUẬN & HƯỚNG PHÁT TRIỂN
    # =========================================================================
    s14 = prs.slides.add_slide(blank)
    add_chrome(
        s14,
        "KẾT LUẬN & HƯỚNG PHÁT TRIỂN",
        "Hoàn thành mục tiêu nghiên cứu và định hướng mở rộng nền tảng",
        14,
        NAVY,
    )

    # Left Card: Kết quả đạt được
    add_rect(s14, 0.45, 1.32, 6.08, 5.44, WHITE, BORDER, line_pt=1.1, rounded=True)
    add_rect(s14, 0.45, 1.32, 6.08, 0.12, TEAL)
    add_textbox(
        s14,
        0.72,
        1.56,
        5.54,
        0.42,
        "Kết quả đạt được (100% mục tiêu đề cương)",
        font_size=17,
        bold=True,
        color=NAVY,
    )

    achievements = [
        (
            "Kiến trúc chuẩn mực & ACID:",
            "Hoàn thiện Kiến trúc Lục giác kết hợp PostgreSQL 16 + pgvector (20 bảng), đồng bộ siêu dữ liệu, vector 1536d và đồ thị tri thức.",
        ),
        (
            "Truy xuất lai & Kiểm chứng Bbox:",
            "Tích hợp Advanced RAG + Self-Reflection đạt Recall@5 94.44%, Groundedness 97.75% và khớp tọa độ PDF IoU = 0.88.",
        ),
        (
            "GraphRAG & Graph Wiki:",
            "Xây dựng đồ thị 4 thực thể liên tài liệu và tự động sinh trang tổng hợp cộng đồng hỗ trợ nghiên cứu tổng quan.",
        ),
        (
            "LaTeX Tự phục hồi & Bảo mật BYOK:",
            "Tác nhân LangGraph ReAct trong E2B Sandbox tự sửa lỗi LaTeX đạt 96.0%; bảo vệ khóa API người dùng bằng AES-256-GCM.",
        ),
    ]
    for i, (ah, ab) in enumerate(achievements):
        y = 2.12 + i * 1.12
        add_rect(
            s14, 0.72, y, 5.54, 0.98, TEAL_BG, RGBColor(0x99, 0xF6, 0xE4), line_pt=0.8, rounded=True
        )
        add_textbox(
            s14, 0.88, y + 0.08, 5.22, 0.30, f"✓  {ah}", font_size=12.5, bold=True, color=TEAL_DARK
        )
        add_textbox(s14, 0.88, y + 0.38, 5.22, 0.56, ab, font_size=11.3, color=TEXT_BODY)

    # Right Card: Hướng phát triển
    add_rect(s14, 6.80, 1.32, 6.08, 5.44, WHITE, BORDER, line_pt=1.1, rounded=True)
    add_rect(s14, 6.80, 1.32, 6.08, 0.12, AMBER)
    add_textbox(
        s14,
        7.07,
        1.56,
        5.54,
        0.42,
        "Hướng phát triển tiếp theo",
        font_size=17,
        bold=True,
        color=NAVY,
    )

    future = [
        (
            "1. Vận hành nội bộ (Local LLM & TeX Live):",
            "Tích hợp động cơ suy luận mở (vLLM, Ollama) cùng cụm biên dịch TeX Live cô lập (gVisor) để triển khai độc lập trong mạng nội bộ không cần Internet.",
        ),
        (
            "2. Chỉ mục công khai dùng chung (Canonical CAS):",
            "Mở rộng cơ chế CAS SHA-256 sang chia sẻ chỉ mục vector cho các bài báo truy cập mở ở quy mô toàn trường, tối ưu chi phí lưu trữ và tính toán.",
        ),
        (
            "3. GraphRAG Đa phương thức & Cộng tác thời gian thực:",
            "Trích xuất trực tiếp bảng biểu, biểu đồ và công thức từ ảnh PDF vào đồ thị tri thức; tích hợp CRDT (Yjs) hỗ trợ nhiều đồng tác giả viết bài cùng lúc.",
        ),
    ]
    for i, (fh, fb) in enumerate(future):
        y = 2.12 + i * 1.48
        add_rect(
            s14,
            7.07,
            y,
            5.54,
            1.32,
            AMBER_BG,
            RGBColor(0xFD, 0xE6, 0x8A),
            line_pt=0.8,
            rounded=True,
        )
        add_textbox(
            s14, 7.23, y + 0.10, 5.22, 0.34, fh, font_size=12.8, bold=True, color=AMBER_DARK
        )
        add_textbox(s14, 7.23, y + 0.46, 5.22, 0.80, fb, font_size=11.5, color=TEXT_BODY)

    add_notes(
        s14,
        "Tóm lại, đồ án đã hoàn thành toàn bộ mục tiêu đề ra với 4 đóng góp kỹ thuật cốt lõi được chứng minh bằng số liệu thực nghiệm rõ ràng. "
        "Trong thời gian tới, hệ thống định hướng mở rộng sang mô hình ngôn ngữ nội bộ (Local LLM), chia sẻ chỉ mục công khai toàn trường và hỗ trợ cộng tác đa tác giả thời gian thực.",
    )

    # =========================================================================
    # SLIDE 15: THANK YOU & Q&A
    # =========================================================================
    s15 = prs.slides.add_slide(blank)
    set_bg(s15, NAVY)
    add_rect(s15, 0, 0, 13.333, 0.14, TEAL)
    add_rect(s15, 0, 7.36, 13.333, 0.14, AMBER)

    add_rect(s15, 10.72, 0.42, 1.92, 0.84, WHITE, rounded=True)
    add_picture_fit(s15, LOGO_DIR / "logo_humg.png", 10.83, 0.48, 0.78, 0.72)
    add_picture_fit(s15, LOGO_DIR / "logo_khoa_cntt.png", 11.73, 0.48, 0.78, 0.72)

    add_textbox(
        s15,
        0.75,
        0.52,
        9.4,
        0.65,
        "TRƯỜNG ĐẠI HỌC MỎ - ĐỊA CHẤT · KHOA CÔNG NGHỆ THÔNG TIN\nĐỒ ÁN TỐT NGHIỆP ĐẠI HỌC — VERISCHOLAR",
        font_size=13.5,
        bold=True,
        color=RGBColor(0x99, 0xF6, 0xE4),
    )

    add_textbox(
        s15,
        1.0,
        2.15,
        11.33,
        1.15,
        "TRÂN TRỌNG CẢM ƠN!",
        font_size=44,
        bold=True,
        color=WHITE,
        align=PP_ALIGN.CENTER,
        valign=MSO_ANCHOR.MIDDLE,
    )
    add_textbox(
        s15,
        1.2,
        3.35,
        10.93,
        0.65,
        "Em xin chân thành cảm ơn Quý Thầy Cô trong Hội đồng đã lắng nghe!",
        font_size=20,
        color=RGBColor(0xE2, 0xE8, 0xF0),
        align=PP_ALIGN.CENTER,
    )
    add_textbox(
        s15,
        1.5,
        4.05,
        10.33,
        0.55,
        "Rất mong nhận được câu hỏi và ý kiến đóng góp của Hội đồng (Phiên Hỏi – Đáp)",
        font_size=15,
        italic=True,
        color=RGBColor(0x94, 0xA3, 0xB8),
        align=PP_ALIGN.CENTER,
    )

    add_rect(
        s15,
        1.65,
        5.15,
        10.03,
        1.35,
        NAVY_MID,
        RGBColor(0x33, 0x55, 0x7A),
        line_pt=1.0,
        rounded=True,
    )
    add_textbox(
        s15,
        2.0,
        5.32,
        9.33,
        0.40,
        "Sinh viên: Đàm Mạnh Dũng (2221050359)   ·   GVHD: ThS. Vũ Lan Phương",
        font_size=15,
        bold=True,
        color=WHITE,
        align=PP_ALIGN.CENTER,
    )
    add_textbox(
        s15,
        2.0,
        5.82,
        9.33,
        0.40,
        "Mã nguồn & Thực nghiệm tái lập:  https://github.com/dammanhdungvn/VeriScholar",
        font_size=13.5,
        color=RGBColor(0x99, 0xF6, 0xE4),
        align=PP_ALIGN.CENTER,
    )

    add_slide_number_badge(s15, 15, dark_bg=True)
    add_notes(
        s15,
        "Em xin chân thành cảm ơn Quý Thầy Cô trong Hội đồng đã lắng nghe phần trình bày của em. Em rất mong nhận được các câu hỏi và ý kiến đóng góp từ Hội đồng.",
    )

    prs.save(str(OUT_PATH))
    print(f"Saved {OUT_PATH} ({OUT_PATH.stat().st_size // 1024} KB, {len(prs.slides)} slides)")


if __name__ == "__main__":
    build_deck()
