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

## Cấu trúc thư mục
- `grouped/` — **10 file tổng hợp theo nhóm** (khuyên dùng cho NotebookLM bản miễn phí vì chỉ dùng 10/50 slot nguồn)
- `individual/` — **48 file riêng lẻ** (47 chuẩn mực + 1 bảng thuật ngữ)
- `00_MUC_LUC_TONG_HOP.md` — Bảng mục lục đầy đủ (mã chuẩn mực, Thông tư ban hành, tình trạng, số từ)
- `crawl_vsa.py` — Script crawler (chỉ dùng Python stdlib, idempotent — chỉ ghi file khi nội dung thay đổi)
- `.github/workflows/crawl.yml` — GitHub Actions workflow

## 10 Link raw để dán thẳng vào NotebookLM (`grouped/`)
```text
https://raw.githubusercontent.com/hung140113/kreston-vsa-notebooklm/main/grouped/01_VSQC1_Kiem_soat_chat_luong.md
https://raw.githubusercontent.com/hung140113/kreston-vsa-notebooklm/main/grouped/02_VSA_200-299_Nguyen_tac_chung_va_trach_nhiem.md
https://raw.githubusercontent.com/hung140113/kreston-vsa-notebooklm/main/grouped/03_VSA_300-499_Danh_gia_va_xu_ly_rui_ro.md
https://raw.githubusercontent.com/hung140113/kreston-vsa-notebooklm/main/grouped/04_VSA_500-599_Bang_chung_kiem_toan.md
https://raw.githubusercontent.com/hung140113/kreston-vsa-notebooklm/main/grouped/05_VSA_600-699_Su_dung_cong_viec_nguoi_khac.md
https://raw.githubusercontent.com/hung140113/kreston-vsa-notebooklm/main/grouped/06_VSA_700-799_Ket_luan_va_bao_cao_kiem_toan.md
https://raw.githubusercontent.com/hung140113/kreston-vsa-notebooklm/main/grouped/07_VSA_800-899_Linh_vuc_chuyen_biet.md
https://raw.githubusercontent.com/hung140113/kreston-vsa-notebooklm/main/grouped/08_VSA_1000_Kiem_toan_quyet_toan_du_an.md
https://raw.githubusercontent.com/hung140113/kreston-vsa-notebooklm/main/grouped/09_Chuan_muc_khac_va_Dao_duc_nghe_nghiep.md
https://raw.githubusercontent.com/hung140113/kreston-vsa-notebooklm/main/grouped/10_Thuat_ngu_kiem_toan.md
```

## Cách import vào NotebookLM
1. Mở [NotebookLM](https://notebooklm.google.com/) → bấm **Create new notebook**.
2. Chọn **Add sources** → **Website**.
3. Dán 10 link raw ở trên (NotebookLM hỗ trợ dán nhiều URL cách nhau bằng xuống dòng) rồi bấm **Insert**.
4. Nếu NotebookLM báo không đọc được file `.md` dạng raw URL, bạn có thể bấm **Code → Download ZIP** trên repo này, giải nén rồi kéo thả 10 file trong thư mục `grouped/` vào **Upload sources**.
