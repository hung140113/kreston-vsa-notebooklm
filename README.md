# Chuẩn mực Kiểm toán Việt Nam (VSA) — NotebookLM Dataset

Dữ liệu được crawl từ [Thư viện Kreston (VN)](https://thuvien.kreston.vn/kiem-toan/chuan-muc-kiem-toan/), chuẩn hóa sang định dạng **Markdown** sạch để import vào **NotebookLM** hoặc **Gemini** phục vụ học tập và tra cứu.

## Cập nhật chỉ với 1 nút bấm
1. Mở trang **[Actions → Crawl Kreston VSA Standards](https://github.com/hung140113/kreston-vsa-notebooklm/actions/workflows/crawl.yml)**.
2. Bấm **Run workflow** → **Run workflow**.
3. Workflow sẽ tự động:
   - Quét danh sách chuẩn mực mới nhất trên `thuvien.kreston.vn` (tự động phát hiện chuẩn mực mới nếu web bổ sung).
   - So sánh với dữ liệu hiện có: **nếu không có thay đổi thì KHÔNG sửa / KHÔNG tạo commit mới**.
   - Nếu có thay đổi: tự động cập nhật file, tạo commit mới và ghi rõ danh sách file thay đổi ngay trong phần **Summary** của lần chạy.

> Ngoài ra workflow cũng tự chạy kiểm tra định kỳ vào **09:00 giờ VN ngày 1 hàng tháng**.

## 2 Link cố định trọn đời cho NotebookLM (`bundle/` — khuyên dùng!)
Vì toàn bộ dữ liệu (~686.000 từ) vượt giới hạn **500.000 từ/nguồn** của NotebookLM nên repo gộp sẵn thành **2 file cố định** (mỗi file đều dưới 500.000 từ). Sau này dù web có thêm chuẩn mực mới thì **tên file và link vẫn giữ nguyên**, bạn không bao giờ phải thêm link thứ 3, 11, 12...

```text
https://raw.githubusercontent.com/hung140113/kreston-vsa-notebooklm/main/bundle/PHAN_1_VSQC_va_VSA.md
https://raw.githubusercontent.com/hung140113/kreston-vsa-notebooklm/main/bundle/PHAN_2_Chuan_muc_khac_Dao_duc_Thuat_ngu.md
```

### Cách import vào NotebookLM
1. Mở [NotebookLM](https://notebooklm.google.com/) → bấm **Create new notebook**.
2. Chọn **Add sources** → **Website**.
3. Dán **2 link trên** (mỗi link 1 dòng) → bấm **Insert**.
4. *(Khi repo có cập nhật mới)*: NotebookLM lưu bản chụp tại thời điểm import (không tự refresh URL), nên khi nào thấy GitHub Actions báo có thay đổi thì bạn chỉ cần xoá và dán lại **đúng 2 link này** là xong.

## Cấu trúc thư mục
- `bundle/` — **2 file cố định trọn bộ** (mỗi file < 500.000 từ, khuyên dùng nhất cho NotebookLM)
- `grouped/` — **10 file tổng hợp theo nhóm** (tiện khi muốn chỉ chọn 1 nhóm chuẩn mực cụ thể)
- `individual/` — **48 file riêng lẻ** (47 chuẩn mực + 1 bảng thuật ngữ)
- `00_MUC_LUC_TONG_HOP.md` — Bảng mục lục đầy đủ
- `crawl_vsa.py` — Script crawler (chỉ dùng Python stdlib, idempotent)
- `.github/workflows/crawl.yml` — GitHub Actions workflow
