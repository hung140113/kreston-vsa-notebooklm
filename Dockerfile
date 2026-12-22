FROM python:3.12-slim

WORKDIR /app
COPY bot/telegram_bot.py ./bot/telegram_bot.py

# Không cần cài thêm thư viện ngoài (chỉ dùng Python stdlib)
CMD ["python3", "-u", "bot/telegram_bot.py"]
