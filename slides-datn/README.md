# Bộ Slide Bảo Vệ ĐATN Bằng HTML + SVG Kết Hợp Archify (`slides-datn/`)

Bộ slide thuyết trình Đồ án Tốt nghiệp ngành Công nghệ Thông tin — Trường Đại học Mỏ - Địa chất, thiết kế theo đúng quy chuẩn của Khoa CNTT (`17` slide tổng cộng gồm `15` slide nội dung `<= 15`, cỡ chữ `>= 28pt` / `24pt`, `<= 8` dòng/slide, thời lượng `15 phút`).

## 1. Mở Trình Chiếu Trực Tiếp (Offline 100%)

Mở trực tiếp tệp độc lập [`slide-datn.html`](./slide-datn.html) hoặc [`index.html`](./index.html) trên trình duyệt Chrome / Edge (không cần chạy server hay kết nối mạng).

### Phím tắt điều khiển nhanh trên sân khấu
- `ArrowRight` / `Space` / `PageDown`: Chuyển slide tiếp theo (`Next`)
- `ArrowLeft` / `PageUp`: Quay lại slide trước (`Prev`)
- `Home` / `End`: Về slide bìa đầu hoặc slide cảm ơn cuối
- `P`: Tạm dừng / Tiếp tục hiệu ứng dòng chảy hạt sáng trên sơ đồ kiến trúc (Slides 5–11)
- `G`: Bật/tắt bảng chọn nhanh toàn bộ 17 slide (`Slide Grid`)
- `N`: Bật/tắt thanh ghi chú người trình bày (`Speaker Notes`) cho từng slide
- `B`: Bật/tắt ngăn ngân hàng câu hỏi phản biện Hội đồng (`Q&A Backup`) kèm 5 link mở **Archify Interactive Trace**
- `F`: Chế độ toàn màn hình (`Fullscreen` — tự động ẩn thanh điều khiển)

## 2. Xuất Sang File PDF 16:9 Nộp Bộ Môn

Bấm nút `Print PDF` ở thanh điều khiển góc dưới (hoặc nhấn `Ctrl + P`), chọn **Save as PDF** và bật **Background graphics** để xuất đúng 17 trang ngang tỉ lệ `16:9` (`1920×1080`).

## 3. Tái Biên Dịch Sơ Đồ, Đóng Gói & Kiểm Định Quy Chuẩn

```bash
# Sinh lại 7 sơ đồ SVG sạch và dữ liệu nhúng offline
node slides-datn/scripts/build_clean_svgs.mjs

# Đóng gói bản đơn tệp 100% offline slide-datn.html
node slides-datn/scripts/build_standalone.mjs

# Kiểm tra tự động cỡ chữ (>=28pt/24pt), số dòng, chú thích hình và bố cục 1920x1080
node slides-datn/scripts/verify_slides.mjs --html slides-datn/index.html
node slides-datn/scripts/verify_slides.mjs --html slides-datn/slide-datn.html
```
