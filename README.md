# Chuẩn mực Kiểm toán Việt Nam (VSA) — NotebookLM Dataset

Dữ liệu được crawl từ [Thư viện Kreston (VN)](https://thuvien.kreston.vn/kiem-toan/chuan-muc-kiem-toan/), chuẩn hóa sang định dạng **Markdown** sạch để import vào **NotebookLM** hoặc **Gemini** phục vụ học tập và tra cứu.

## Nội dung
- **47 chuẩn mực kiểm toán Việt Nam** (VSQC 1, VSA 200–810, VSA 1000, Khuôn khổ dịch vụ đảm bảo, VSRE 2400/2410, VSAE 3000/3400/3420, VSRS 4400/4410, Chuẩn mực đạo đức nghề nghiệp)
- **151 thuật ngữ kiểm toán** từ 47 chuẩn mực
- Tổng cộng ~**687.025 từ** (tất cả file đều nhỏ hơn giới hạn 500.000 từ/nguồn của NotebookLM)

## Cấu trúc thư mục
- `grouped/` — **10 file tổng hợp theo nhóm** (khuyên dùng cho NotebookLM bản miễn phí vì chỉ dùng 10/50 slot nguồn)
- `individual/` — **48 file riêng lẻ** (47 chuẩn mực + 1 bảng thuật ngữ)
- `00_MUC_LUC_TONG_HOP.md` — Bảng mục lục đầy đủ (mã chuẩn mực, Thông tư ban hành, tình trạng, số từ)
- `crawl_vsa.py` — Script crawler (chỉ dùng Python stdlib, không cần cài thư viện ngoài)
- `.github/workflows/crawl.yml` — GitHub Actions tự động cập nhật dữ liệu định kỳ hàng tháng hoặc chạy thủ công

## Cập nhật dữ liệu
Chạy local:
```bash
python3 crawl_vsa.py
```
Hoặc trên GitHub: vào tab **Actions** → chọn **Crawl Kreston VSA Standards** → bấm **Run workflow**.

## Cách import vào NotebookLM
1. Tạo notebook mới trên [NotebookLM](https://notebooklm.google.com/).
2. Chọn **Add sources** → **Website** và dán 10 link raw từ thư mục `grouped/` (hoặc tải 10 file `.md` từ `grouped/` rồi upload).
3. Xem danh sách đầy đủ tại [`00_MUC_LUC_TONG_HOP.md`](./00_MUC_LUC_TONG_HOP.md).
