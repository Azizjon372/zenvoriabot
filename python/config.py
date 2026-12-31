import os
from dotenv import load_dotenv

# Load .env from python/ or parent
for p in (".env", "../.env"):
    if os.path.exists(p):
        load_dotenv(p, override=False)

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
YUPAY_BASE_URL = os.getenv("YUPAY_BASE_URL", "https://api.yupay.uz")
YUPAY_API_KEY = os.getenv("YUPAY_API_KEY", "ypk_QruWRKzgU0U2mYQoRPV_lup9NCz5qAbBMGKQp5wgq_Hl0hGiDZMLcQv0HFPrz7H-KJXAEjTSmPU")
PORT = int(os.getenv("PORT", "3000"))
PUBLIC_URL = (os.getenv("PUBLIC_URL") or "").rstrip("/")
ADMIN_TELEGRAM_IDS = [x.strip() for x in (os.getenv("ADMIN_TELEGRAM_IDS") or "5494002744").split(",") if x.strip()]
UZS_RATE = 12800
UPLOADS_DIR = os.path.join(os.getcwd(), "uploads")
