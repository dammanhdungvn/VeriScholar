# Bộ Slide Bảo Vệ ĐATN Bằng HTML + SVG Kết Hợp Archify (`slides-datn/`)

Bộ slide thuyết trình Đồ án Tốt nghiệp ngành Công nghệ Thông tin — Trường Đại học Mỏ - Địa chất (HUMG), thiết kế theo đúng quy chuẩn của Khoa CNTT (`<= 15` slide nội dung, cỡ chữ `>= 28pt` / `24pt`, `<= 9` dòng/slide, thời lượng `15 phút`).

## 1. Mở Trình Chiếu Trực Tiếp (Offline 100%)

Mở trực tiếp tệp [`index.html`](./index.html) trên trình duyệt Chrome / Edge (không cần chạy server hay kết nối mạng).

### Phím tắt điều khiển nhanh
- `ArrowRight` / `Space` / `PageDown`: Chuyển slide tiếp theo (`Next`)
- `ArrowLeft` / `PageUp`: Quay lại slide trước (`Prev`)
- `Home` / `End`: Về slide bìa đầu hoặc slide cảm ơn cuối
- `G`: Bật/tắt bảng chọn nhanh toàn bộ 15 slide (`Slide Grid`)
- `N`: Bật/tắt thanh ghi chú người trình bày (`Speaker Notes`) chứa ví dụ trực quan cho từng slide
- `B`: Bật/tắt ngăn slide phụ dự phòng (`Q&A Backup`) chứa câu hỏi phản biện & 6 link mở **Archify Interactive Trace**
- `T`: Bắt đầu / tạm dừng đồng hồ đếm ngược `15:00`
- `F`: Chế độ toàn màn hình (`Fullscreen`)
- Nút `Interactive Trace` trên các slide kiến trúc (Slide 6–10): Mở trang Archify tương tác hỗ trợ zoom/pan và trace luồng dữ liệu trực tiếp khi hỏi đáp.

## 2. Xuất Sang File PDF 16:9 Nộp Bộ Môn

Bấm nút `Print PDF` ở thanh điều khiển góc dưới phải (hoặc nhấn `Ctrl + P`), chọn **Save as PDF** và bật **Background graphics** để xuất đúng 15 trang ngang tỉ lệ `16:9` (`1920×1080`).

## 3. Tái Biên Dịch Sơ Đồ Archify & Kiểm Định Quy Chuẩn

```bash
# Biên dịch lại 5 JSON IR qua Archify và xuất toàn bộ 9 sơ đồ .svg
node slides-datn/scripts/build_diagrams.mjs

# Kiểm tra tự động cỡ chữ (>=28pt/24pt), số dòng (<=9), chú thích hình và bố cục 1920x1080
node slides-datn/scripts/verify_slides.mjs --html slides-datn/index.html
```
