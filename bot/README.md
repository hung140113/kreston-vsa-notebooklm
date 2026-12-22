# Bot Telegram tra cứu Chuẩn mực Kiểm toán Việt Nam (VSA)

Bot dùng **Python stdlib** (không cần cài thư viện ngoài), tự kéo dữ liệu từ repo GitHub `hung140113/kreston-vsa-notebooklm`, tìm kiếm nhanh bằng **BM25** và trả lời ngắn gọn kèm trích dẫn chuẩn mực qua **Gemini API**.

## 1. Chuẩn bị 2 key (mất ~2 phút, miễn phí)
1. **`TELEGRAM_BOT_TOKEN`**:
   - Mở Telegram → tìm `@BotFather` → gửi `/newbot` → đặt tên → copy token.
2. **`GEMINI_API_KEY`**:
   - Mở [Google AI Studio](https://aistudio.google.com/apikey) → bấm **Create API key** → copy key.
3. *(Khuyên dùng)* Lấy Telegram ID của bạn từ `@userinfobot` điền vào `ALLOWED_USER_IDS` để chỉ mình bạn dùng được bot.

## 2. Chạy thử trên máy (Local)
```bash
cp bot/.env.example bot/.env
# Mở bot/.env và dán 2 key vào
python3 bot/telegram_bot.py
```

## 3. Chạy bằng Docker (VPS / Railway / Render / Fly.io)
```bash
docker build -f bot/Dockerfile -t vsa-telegram-bot .
docker run -d --restart unless-stopped --env-file bot/.env vsa-telegram-bot
```

## 4. Các lệnh trong Telegram
- Hỏi tự nhiên: `VSA 530 quy định gì về cỡ mẫu?`
- `/tra 240` — xem nhanh thông tin & link gốc của VSA 240
- `/dinhnghia trọng yếu` — tra định nghĩa nguyên văn từ bảng thuật ngữ
- `/sync` — kéo dữ liệu mới nhất từ GitHub (dùng ngay sau khi bấm **Run workflow** trên Actions)
- `/status` — xem số chuẩn mực, số đoạn trích, lần đồng bộ gần nhất
