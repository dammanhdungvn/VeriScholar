from pathlib import Path


def test_fig3_2_uses_modern_high_dpi_architecture_png():
    tex_path = Path("report-datn/chapters/ch3/3_3_kien_truc.tex")
    content = tex_path.read_text(encoding="utf-8")

    img_rel = "figures/architecture/verischolar_architecture.png"
    assert img_rel in content, f"Hình 3-2 phải sử dụng sơ đồ kiến trúc hiện đại {img_rel}"
    assert "width=0.95\\textwidth" in content, (
        "Hình 3-2 phải dùng width=0.95\\textwidth theo Rule 8"
    )
    assert (Path("report-datn") / img_rel).exists(), f"Thiếu tệp hình ảnh {img_rel}"
    assert "\\label{fig:hexagonal_architecture}" in content


def test_ch2_architecture_figures_use_modern_high_dpi_pngs():
    expected_figs = [
        (
            "report-datn/chapters/ch2/2_2_hybrid_rag.tex",
            "figures/architecture/hybrid_retrieval_rrf.png",
            "fig:hybrid_search_rrf",
        ),
        (
            "report-datn/chapters/ch2/2_3_advanced_rag.tex",
            "figures/architecture/corrective_rag.png",
            "fig:corrective_rag",
        ),
        (
            "report-datn/chapters/ch2/2_4_knowledge_graph_wiki.tex",
            "figures/architecture/graph_rag.png",
            "fig:academic_kg_wiki",
        ),
        (
            "report-datn/chapters/ch2/2_5_agentic_react.tex",
            "figures/architecture/react_pattern.png",
            "fig:react_e2b_sandbox",
        ),
    ]
    for tex_file, img_rel, label in expected_figs:
        content = Path(tex_file).read_text(encoding="utf-8")
        assert img_rel in content, f"{tex_file} phải nhúng sơ đồ hiện đại {img_rel}"
        assert "width=0.95\\textwidth" in content, f"{tex_file} phải dùng width=0.95\\textwidth"
        assert f"\\label{{{label}}}" in content, f"{tex_file} thiếu nhãn {label}"
        assert "\\begin{tikzpicture}" not in content, (
            f"{tex_file} không được giữ lại sơ đồ TikZ lỗi thời"
        )
        assert (Path("report-datn") / img_rel).exists(), f"Thiếu tệp PNG {img_rel}"


def test_fig3_12_class_diagram_styling():
    tex_path = Path("report-datn/chapters/ch3/3_6_thiet_ke_csdl.tex")
    content = tex_path.read_text(encoding="utf-8")

    # Kiểm tra inner sep/ysep đã được tinh gọn để tạo khoảng hở giữa các hộp lớp
    assert (
        "inner sep=2.0pt" in content
        or "inner sep=2.2pt" in content
        or "inner ysep=3.0pt" in content
    ), "Cần giảm inner sep của umlclass để thu hẹp chiều cao hộp lớp"

    # Kiểm tra không còn nhãn đè vào điểm neo south/north không có khoảng lùi an toàn
    assert "yshift=-3.5pt" not in content, (
        "Khoảng lệch yshift=-3.5pt quá nhỏ khiến nhãn đè vào đường phân cách hoặc thân hộp"
    )

    # Kiểm tra đường nối User -> Draft không rơi thẳng đứng cắt xuyên GraphNode và GraphEdge
    assert "-| (draft.north)" not in content, (
        "Đường nối -| (draft.north) cắt xuyên qua GraphNode và GraphEdge!"
    )
    assert "-- (draft.east)" in content, (
        "Đường nối User -> Draft cần đi vòng sườn ngoài kết nối vào draft.east"
    )

    # Kiểm tra hai đầu kim cương tại doc.east được phân tách cao độ
    assert "([yshift=-4pt]doc.east)" in content or "([yshift=4pt]doc.east)" in content, (
        "Cần phân tách cao độ neo tại doc.east để tránh đè 2 đầu kim cương"
    )


def test_sequence_diagrams_spacing_and_float_padding():
    seq_path = Path("report-datn/chapters/ch3/3_5_bieu_do_tuan_tu.tex")
    seq_content = seq_path.read_text(encoding="utf-8")

    # Kiểm tra cả 4 hình là biểu đồ tuần tự UML chuẩn mực với umlactor, participant và lifeline
    assert "umlactor" in seq_content, "Các sơ đồ Mục 3.5 phải dùng tác nhân umlactor"
    assert "participant" in seq_content, "Các sơ đồ Mục 3.5 phải có các hộp participant"
    assert "lifeline" in seq_content, "Các sơ đồ Mục 3.5 phải có các đường đời lifeline"

    # Kiểm tra không còn lifeline kéo dài quá -10cm
    assert "-- (0, -10.5)" not in seq_content, "Không còn sử dụng lifeline kéo dài gây choán trang"
    assert "-- (0, -10.4)" not in seq_content, "Không còn sử dụng lifeline kéo dài gây choán trang"

    # Kiểm tra cả 4 hình sử dụng định vị [H]
    assert seq_content.count("\\begin{figure}[H]") >= 4, (
        "Cả 4 sơ đồ Mục 3.5 cần sử dụng [H] để định vị chắc chắn, tránh khoảng trống đáy trang"
    )

    # Kiểm tra float spacing trong main.tex được tăng thêm 0.5 dòng (~10pt)
    main_path = Path("report-datn/main.tex")
    main_content = main_path.read_text(encoding="utf-8")
    assert (
        "\\setlength{\\intextsep}{10pt" in main_content
        or "\\setlength{\\intextsep}{11pt" in main_content
        or "\\setlength{\\intextsep}{12pt" in main_content
    ), "Cần tăng \\intextsep lên khoảng 10-12pt để có đệm 0.5 dòng với text"


def test_table_3_5_no_overfull_hbox():
    tex_path = Path("report-datn/chapters/ch3/3_6_thiet_ke_csdl.tex")
    content = tex_path.read_text(encoding="utf-8")

    # 1. Kiểm tra Bảng 3-5 có điểm ngắt dòng allowbreak cho chuỗi document_storage_blobs
    assert "\\allowbreak" in content, (
        "Bảng 3-5 cần bổ sung \\allowbreak để ngắt dòng chuỗi định danh dài trong cột 3.2cm"
    )
    expected_pattern = (
        "\\allowbreak\\texttt{document\\_}"
        "\\allowbreak\\texttt{storage\\_}"
        "\\allowbreak\\texttt{blobs}"
        "\\allowbreak\\texttt{(id)}"
    )
    assert expected_pattern in content, (
        "Bảng 3-5 cần phân rã chuỗi document_storage_blobs(id) thành các phần tử ngắt dòng"
    )

    # 2. Kiểm tra nếu log biên dịch tồn tại thì không còn lỗi Overfull \\hbox
    log_path = Path("report-datn/main.log")
    if log_path.exists():
        log_content = log_path.read_text(encoding="utf-8", errors="ignore")
        overfull_found = any(
            "Overfull \\hbox" in block and "document_storage_blobs" in block
            for block in log_content.split("\n\n")
        )
        assert not overfull_found, (
            "File report-datn/main.log vẫn còn Overfull \\hbox với document_storage_blobs"
        )
