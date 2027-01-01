"""
Zenvoria — Single-file Python Edition (FastAPI Mini App API + User Bot + Admin Bot)

Requirements (same as python/requirements.txt):
  pip install aiogram==3.13.1 fastapi==0.115.0 uvicorn==0.30.6 httpx==0.27.2 python-dotenv==1.0.1 python-multipart==0.0.9

Environment variables (.env):
  TELEGRAM_BOT_TOKEN=   # Main user bot token (required to start user bot)
  ADMIN_BOT_TOKEN=      # Optional separate admin bot token (falls back to main bot if empty)
  ADMIN_TELEGRAM_IDS=   # Comma-separated Telegram admin user IDs (e.g. 5494002744)
  YUPAY_API_KEY=        # Optional YuPay API key (falls back to bundled catalog.json if empty)
  YUPAY_BASE_URL=       # Default: https://api.yupay.uz
  PUBLIC_URL=           # Public HTTPS URL of the Mini App
  PORT=3000             # Server port (default: 3000)
  NODE_ENV=             # Set to "production" to disable ?dev_user_id fallback

Run:
  python zenvoria_bot.py
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import html
import io
import json
import os
import re
import secrets
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qsl, quote, urlparse

import httpx
import uvicorn
from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    MenuButtonWebApp,
    Message,
    WebAppInfo,
)
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

# ==============================================================================
# 1. CONFIG
# ==============================================================================
load_dotenv()

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
ADMIN_BOT_TOKEN = os.getenv("ADMIN_BOT_TOKEN", "").strip()
YUPAY_BASE_URL = os.getenv("YUPAY_BASE_URL", "https://api.yupay.uz").rstrip("/")
YUPAY_API_KEY = os.getenv("YUPAY_API_KEY", "").strip()
PUBLIC_URL = os.getenv("PUBLIC_URL", "").rstrip("/")
PORT = int(os.getenv("PORT", "3000"))
IS_PROD = os.getenv("NODE_ENV", "").lower() == "production"

UZS_RATE = 12800
MAX_RECEIPT_BYTES = 5 * 1024 * 1024
CATALOG_TTL = 600  # 10 minutes
TOPUP_CARD = os.getenv("TOPUP_CARD", "9860170130162846")
TOPUP_NAME = os.getenv("TOPUP_NAME", "Azizjon Ravshanov")

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "data.db"
UPLOADS_DIR = (BASE_DIR / "uploads").resolve()
CATALOG_FILE = BASE_DIR / "catalog.json"
PUBLIC_DIR = (BASE_DIR / "public") if (BASE_DIR / "public").exists() else (BASE_DIR / "python" / "public")

USERNAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{4,31}$")
DATA_URL_IMAGE_RE = re.compile(r"^data:image/([a-z0-9.+-]+);base64,", re.IGNORECASE)
ALLOWED_IMAGE_EXTS = {"jpeg": "jpg", "jpg": "jpg", "png": "png", "webp": "webp", "gif": "gif", "heic": "heic", "heif": "heif", "bmp": "bmp"}
POPULAR_BRANDS = ["pubg-mobile", "free-fire", "mobile-legends", "telegram-premium", "telegram-stars", "steam"]


def get_admin_ids() -> List[str]:
    raw = os.getenv("ADMIN_TELEGRAM_IDS", "")
    ids = [x.strip() for x in raw.split(",") if x.strip()]
    return ids if ids else ["5494002744"]


def is_admin(user_id: Optional[int | str]) -> bool:
    if user_id is None:
        return False
    s = str(user_id)
    return s in get_admin_ids() or s == "5494002744"


def fmt_uzs(val: Any) -> str:
    try:
        return f"{round(float(val)):,}".replace(",", " ")
    except Exception:
        return "0"


def fmt_usd(val: Any) -> str:
    try:
        return f"{float(val):.2f}"
    except Exception:
        return "0.00"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# ==============================================================================
# 2. I18N (O'ZBEKCHA / РУССКИЙ / ENGLISH)
# ==============================================================================
DEFAULT_LANG = "uz"
SUPPORTED_LANGS = ("uz", "ru", "en")

MESSAGES: Dict[str, Dict[str, str]] = {
    "uz": {
        "choose_lang": "🌐 Tilni tanlang / Выберите язык / Choose language:",
        "lang_saved": "✅ Til o'zbekchaga o'zgartirildi.",
        "welcome": (
            "Zenvoria ga xush kelibsiz, {name}! 🎮\n\n"
            "Sevimli o'yinlaringizga donat, sovg'a kartalari hamda Telegram Stars va Premium ni tez va xavfsiz xarid qiling.\n\n"
            "Mini ilovani ochish uchun tugmani bosing."
        ),
        "open_app_btn": "🎮 Zenvoria ni ochish",
        "open_app_msg": "Zenvoria mini ilovasini ochish:",
        "btn_balance": "💰 Hamyon",
        "btn_topup": "💳 Hisobni to'ldirish",
        "btn_orders": "📦 Buyurtmalar",
        "btn_check": "🔎 TG tekshirish",
        "btn_lang": "🌐 Til",
        "topup_info": (
            "💳 Hisobni to'ldirish uchun:\n"
            f"Karta: {TOPUP_CARD}\n"
            f"Ism: {TOPUP_NAME}\n\n"
            "To'lov qilgach chek rasmini shu botga yuboring.\n"
            "Izohda summani so'mda yozing (masalan: 50000)."
        ),
        "wallet_balance": "💰 Sizning hamyoningiz:\n{uzs} so'm (${usd})",
        "no_orders": "Sizda hali buyurtmalar yo'q.",
        "orders_header": "📦 Oxirgi buyurtmalaringiz:",
        "receipt_received": (
            "✅ Chekingiz qabul qilindi (#{id})!\n"
            "Summa: {uzs} so'm (~${usd})\n"
            "Admin tasdiqlagach balansingiz to'ldiriladi."
        ),
        "receipt_need_amount": (
            "ℹ️ Chek rasmini yuborishda izohda summani so'mda yozing.\n"
            "Masalan: rasmga 50000 deb izoh qo'shing."
        ),
        "receipt_approved_user": (
            "🎉 To'lovingiz tasdiqlandi! (Chek #{id})\n"
            "Qo'shildi: {uzs} so'm (${usd})\n"
            "Yangi balans: {bal_uzs} so'm (${bal_usd})"
        ),
        "receipt_rejected_user": (
            "❌ Chekingiz (#{id}) rad etildi.\n"
            "Savollar bo'lsa adminga murojaat qiling."
        ),
        "receipt_too_big": "⚠️ Rasm hajmi 5MB dan kichik bo'lishi kerak.",
        "check_usage": "Foydalanish: /check @username\nMasalan: /check @telegram",
        "check_checking": "🔎 @{username} tekshirilmoqda...",
        "check_valid": (
            "✅ Telegram akkaunt topildi!\n"
            "Username: @{username}\n"
            "Nomi: {name}{extra}\n\n"
            "Stars va Premium yuborish mumkin."
        ),
        "check_invalid": "❌ Bunday Telegram username topilmadi yoki noto'g'ri: @{username}",
        "check_error": "⚠️ Hozir tekshirib bo'lmadi: {reason}",
        "forbidden": "Sizga taqiqlangan.",
        "error_generic": "Xatolik yuz berdi. Qayta urinib ko'ring.",
        "set_public_url": "Mini ilovani yoqish uchun PUBLIC_URL ni sozlang.",
        "admin_title": "🛠 Zenvoria Admin Panel",
        "admin_btn_balance": "💰 YuPay Balans",
        "admin_btn_orders": "📦 Buyurtmalar",
        "admin_btn_stats": "📊 Statistika",
        "admin_btn_users": "👥 Foydalanuvchilar",
        "admin_btn_receipts": "🧾 Cheklar",
        "admin_btn_prices": "🏷 Narxlar",
        "admin_btn_refresh": "🔄 Buyurtma tekshirish",
        "admin_btn_broadcast": "📣 Xabar yuborish",
        "admin_btn_approve": "✅ Tasdiqlash",
        "admin_btn_reject": "❌ Rad etish",
        "admin_btn_back": "⬅️ Orqaga",
        "admin_btn_reset_price": "♻️ Standart narx",
        "admin_no_receipts": "Kutilayotgan cheklar yo'q.",
        "admin_receipt_caption": (
            "🧾 Yangi to'lov cheki #{id}\n"
            "👤 Foydalanuvchi: {user_name} ({user_id})\n"
            "💵 Summa: {uzs} so'm (~${usd})"
        ),
        "admin_receipt_approved": (
            "✅ Tasdiqlandi (#{id}) — {admin_id}\n"
            "Qo'shildi: ${usd} ({uzs} so'm)\n"
            "Yangi balans: ${bal_usd}"
        ),
        "admin_receipt_rejected": "❌ Rad etildi (#{id}) — {admin_id}",
        "admin_receipt_already": "Bu chek allaqachon ko'rib chiqilgan ({status}).",
        "admin_price_prompt": (
            "🏷 Narxlarni boshqarish\n\n"
            "Brend nomini yozing (masalan: pubg, telegram, free fire, steam)\n"
            "yoki quyidagi mashhur brendlardan tanlang:"
        ),
        "admin_price_no_match": "Hech narsa topilmadi. Boshqa nom bilan qidirib ko'ring.",
        "admin_price_enter": (
            "💵 {brand} — {sku}\n"
            "Tur: {kind}\n"
            "YuPay baza narxi: {base}\n"
            "Hozirgi narx: {current}\n\n"
            "Yangi narxni USD da yuboring (masalan: 1.25 yoki 0.018):"
        ),
        "admin_price_saved": "✅ Narx saqlandi!\n{sku} → ${price}",
        "admin_price_reset": "♻️ Narx standart holatga qaytarildi ({sku}).",
        "admin_price_invalid": "Noto'g'ri narx. Musbat raqam kiriting (masalan: 1.50).",
        "admin_broadcast_prompt": "Xabar yuborish uchun: /broadcast <matn>",
        "admin_refresh_prompt": "Buyurtma tekshirish uchun: /orderinfo <merchant_order_id>",
        "admin_order_not_found": "Buyurtma topilmadi.",
        "admin_no_orders": "Hali buyurtmalar yo'q.",
        "admin_no_users": "Hali foydalanuvchilar yo'q.",
        "admin_addbal_usage": "Foydalanish: /addbalance <telegram_id> <amount_usd>",
        "admin_setprice_usage": "Foydalanish: /setprice <sku_id> <price_usd>",
        "admin_resetprice_usage": "Foydalanish: /resetprice <sku_id>",
        "admin_stats_tpl": (
            "👥 Foydalanuvchilar: {users}\n"
            "📦 Buyurtmalar: {orders}\n"
            "🧾 Kutilayotgan cheklar: {pending}\n"
            "💵 Tushum: ${rev}"
        ),
        "admin_merchant_tpl": "Merchant: {title}\nStatus: {status}\nBalans: ${balance}\nID: {id}",
        "admin_broadcast_done": "Xabar yuborildi. Yuborildi: {ok}, xatolik: {fail}",
        "admin_cancel": "Bekor qilindi.",
    },
    "ru": {
        "choose_lang": "🌐 Tilni tanlang / Выберите язык / Choose language:",
        "lang_saved": "✅ Язык изменён на русский.",
        "welcome": (
            "Добро пожаловать в Zenvoria, {name}! 🎮\n\n"
            "Пополняйте любимые игры, покупайте подарочные карты, Telegram Stars и Premium быстро и безопасно.\n\n"
            "Нажмите кнопку ниже, чтобы открыть мини-приложение."
        ),
        "open_app_btn": "🎮 Открыть Zenvoria",
        "open_app_msg": "Открыть мини-приложение Zenvoria:",
        "btn_balance": "💰 Кошелёк",
        "btn_topup": "💳 Пополнить",
        "btn_orders": "📦 Заказы",
        "btn_check": "🔎 Проверить TG",
        "btn_lang": "🌐 Язык",
        "topup_info": (
            "💳 Для пополнения баланса:\n"
            f"Карта: {TOPUP_CARD}\n"
            f"Имя: {TOPUP_NAME}\n\n"
            "После оплаты отправьте фото чека этому боту.\n"
            "В подписи укажите сумму в сумах (например: 50000)."
        ),
        "wallet_balance": "💰 Ваш кошелёк:\n{uzs} сум (${usd})",
        "no_orders": "У вас пока нет заказов.",
        "orders_header": "📦 Ваши последние заказы:",
        "receipt_received": (
            "✅ Чек получен (#{id})!\n"
            "Сумма: {uzs} сум (~${usd})\n"
            "Баланс пополнится после подтверждения админом."
        ),
        "receipt_need_amount": (
            "ℹ️ При отправке чека укажите сумму в сумах в подписи к фото.\n"
            "Например: добавьте подпись 50000."
        ),
        "receipt_approved_user": (
            "🎉 Оплата подтверждена! (Чек #{id})\n"
            "Начислено: {uzs} сум (${usd})\n"
            "Новый баланс: {bal_uzs} сум (${bal_usd})"
        ),
        "receipt_rejected_user": (
            "❌ Ваш чек (#{id}) отклонён.\n"
            "Если есть вопросы, обратитесь к администратору."
        ),
        "receipt_too_big": "⚠️ Размер изображения должен быть меньше 5 МБ.",
        "check_usage": "Использование: /check @username\nНапример: /check @telegram",
        "check_checking": "🔎 Проверяем @{username}...",
        "check_valid": (
            "✅ Аккаунт Telegram найден!\n"
            "Username: @{username}\n"
            "Имя: {name}{extra}\n\n"
            "Можно отправлять Stars и Premium."
        ),
        "check_invalid": "❌ Такой username в Telegram не найден или неверен: @{username}",
        "check_error": "⚠️ Не удалось проверить сейчас: {reason}",
        "forbidden": "Доступ запрещён.",
        "error_generic": "Произошла ошибка. Попробуйте снова.",
        "set_public_url": "Установите PUBLIC_URL для включения мини-приложения.",
        "admin_title": "🛠 Админ-панель Zenvoria",
        "admin_btn_balance": "💰 Баланс YuPay",
        "admin_btn_orders": "📦 Заказы",
        "admin_btn_stats": "📊 Статистика",
        "admin_btn_users": "👥 Пользователи",
        "admin_btn_receipts": "🧾 Чеки",
        "admin_btn_prices": "🏷 Цены",
        "admin_btn_refresh": "🔄 Обновить заказ",
        "admin_btn_broadcast": "📣 Рассылка",
        "admin_btn_approve": "✅ Подтвердить",
        "admin_btn_reject": "❌ Отклонить",
        "admin_btn_back": "⬅️ Назад",
        "admin_btn_reset_price": "♻️ Сбросить цену",
        "admin_no_receipts": "Ожидающих чеков нет.",
        "admin_receipt_caption": (
            "🧾 Новый чек оплаты #{id}\n"
            "👤 Пользователь: {user_name} ({user_id})\n"
            "💵 Сумма: {uzs} сум (~${usd})"
        ),
        "admin_receipt_approved": (
            "✅ Подтверждён (#{id}) — {admin_id}\n"
            "Начислено: ${usd} ({uzs} сум)\n"
            "Новый баланс: ${bal_usd}"
        ),
        "admin_receipt_rejected": "❌ Отклонён (#{id}) — {admin_id}",
        "admin_receipt_already": "Этот чек уже обработан ({status}).",
        "admin_price_prompt": (
            "🏷 Управление ценами\n\n"
            "Введите название бренда (например: pubg, telegram, free fire, steam)\n"
            "или выберите популярный бренд ниже:"
        ),
        "admin_price_no_match": "Ничего не найдено. Попробуйте другой запрос.",
        "admin_price_enter": (
            "💵 {brand} — {sku}\n"
            "Тип: {kind}\n"
            "База YuPay: {base}\n"
            "Текущая цена: {current}\n\n"
            "Отправьте новую цену в USD (например: 1.25 или 0.018):"
        ),
        "admin_price_saved": "✅ Цена сохранена!\n{sku} → ${price}",
        "admin_price_reset": "♻️ Цена сброшена к стандартной ({sku}).",
        "admin_price_invalid": "Некорректная цена. Введите положительное число (например: 1.50).",
        "admin_broadcast_prompt": "Для рассылки: /broadcast <текст>",
        "admin_refresh_prompt": "Для проверки заказа: /orderinfo <merchant_order_id>",
        "admin_order_not_found": "Заказ не найден.",
        "admin_no_orders": "Заказов пока нет.",
        "admin_no_users": "Пользователей пока нет.",
        "admin_addbal_usage": "Использование: /addbalance <telegram_id> <amount_usd>",
        "admin_setprice_usage": "Использование: /setprice <sku_id> <price_usd>",
        "admin_resetprice_usage": "Использование: /resetprice <sku_id>",
        "admin_stats_tpl": (
            "👥 Пользователи: {users}\n"
            "📦 Заказы: {orders}\n"
            "🧾 Ожидают чеки: {pending}\n"
            "💵 Выручка: ${rev}"
        ),
        "admin_merchant_tpl": "Merchant: {title}\nСтатус: {status}\nБаланс: ${balance}\nID: {id}",
        "admin_broadcast_done": "Рассылка завершена. Отправлено: {ok}, ошибок: {fail}",
        "admin_cancel": "Отменено.",
    },
    "en": {
        "choose_lang": "🌐 Tilni tanlang / Выберите язык / Choose language:",
        "lang_saved": "✅ Language set to English.",
        "welcome": (
            "Welcome to Zenvoria, {name}! 🎮\n\n"
            "Top up your favorite games, buy gift cards, Telegram Stars and Premium — fast and secure.\n\n"
            "Tap the button below to open the mini app."
        ),
        "open_app_btn": "🎮 Open Zenvoria",
        "open_app_msg": "Open the Zenvoria mini app:",
        "btn_balance": "💰 Wallet",
        "btn_topup": "💳 Top up",
        "btn_orders": "📦 Orders",
        "btn_check": "🔎 Check TG",
        "btn_lang": "🌐 Language",
        "topup_info": (
            "💳 To top up your balance:\n"
            f"Card: {TOPUP_CARD}\n"
            f"Name: {TOPUP_NAME}\n\n"
            "After payment, send the receipt photo to this bot.\n"
            "Include the amount in UZS in the caption (e.g. 50000)."
        ),
        "wallet_balance": "💰 Your wallet:\n{uzs} so'm (${usd})",
        "no_orders": "You have no orders yet.",
        "orders_header": "📦 Your recent orders:",
        "receipt_received": (
            "✅ Receipt received (#{id})!\n"
            "Amount: {uzs} so'm (~${usd})\n"
            "Your balance will be credited after admin approval."
        ),
        "receipt_need_amount": (
            "ℹ️ Please include the amount in UZS in the photo caption.\n"
            "Example: add caption 50000."
        ),
        "receipt_approved_user": (
            "🎉 Payment approved! (Receipt #{id})\n"
            "Credited: {uzs} so'm (${usd})\n"
            "New balance: {bal_uzs} so'm (${bal_usd})"
        ),
        "receipt_rejected_user": (
            "❌ Your receipt (#{id}) was rejected.\n"
            "Please contact admin if you have questions."
        ),
        "receipt_too_big": "⚠️ Image size must be under 5 MB.",
        "check_usage": "Usage: /check @username\nExample: /check @telegram",
        "check_checking": "🔎 Checking @{username}...",
        "check_valid": (
            "✅ Telegram account found!\n"
            "Username: @{username}\n"
            "Name: {name}{extra}\n\n"
            "Ready for Stars & Premium."
        ),
        "check_invalid": "❌ Telegram username not found or invalid: @{username}",
        "check_error": "⚠️ Could not verify right now: {reason}",
        "forbidden": "Access denied.",
        "error_generic": "Something went wrong. Please try again.",
        "set_public_url": "Set PUBLIC_URL to enable the mini app.",
        "admin_title": "🛠 Zenvoria Admin Panel",
        "admin_btn_balance": "💰 YuPay Balance",
        "admin_btn_orders": "📦 Orders",
        "admin_btn_stats": "📊 Stats",
        "admin_btn_users": "👥 Users",
        "admin_btn_receipts": "🧾 Receipts",
        "admin_btn_prices": "🏷 Prices",
        "admin_btn_refresh": "🔄 Refresh order",
        "admin_btn_broadcast": "📣 Broadcast",
        "admin_btn_approve": "✅ Approve",
        "admin_btn_reject": "❌ Reject",
        "admin_btn_back": "⬅️ Back",
        "admin_btn_reset_price": "♻️ Reset price",
        "admin_no_receipts": "No pending receipts.",
        "admin_receipt_caption": (
            "🧾 New top-up receipt #{id}\n"
            "👤 User: {user_name} ({user_id})\n"
            "💵 Amount: {uzs} so'm (~${usd})"
        ),
        "admin_receipt_approved": (
            "✅ Approved (#{id}) — {admin_id}\n"
            "Credited: ${usd} ({uzs} so'm)\n"
            "New balance: ${bal_usd}"
        ),
        "admin_receipt_rejected": "❌ Rejected (#{id}) — {admin_id}",
        "admin_receipt_already": "This receipt was already processed ({status}).",
        "admin_price_prompt": (
            "🏷 Price Manager\n\n"
            "Send a brand name to search (e.g. pubg, telegram, free fire, steam)\n"
            "or pick a popular brand below:"
        ),
        "admin_price_no_match": "No brands matched. Try another search.",
        "admin_price_enter": (
            "💵 {brand} — {sku}\n"
            "Type: {kind}\n"
            "YuPay base: {base}\n"
            "Current price: {current}\n\n"
            "Send the new price in USD (e.g. 1.25 or 0.018):"
        ),
        "admin_price_saved": "✅ Price saved!\n{sku} → ${price}",
        "admin_price_reset": "♻️ Price reset to default ({sku}).",
        "admin_price_invalid": "Invalid price. Enter a positive number (e.g. 1.50).",
        "admin_broadcast_prompt": "To broadcast: /broadcast <message>",
        "admin_refresh_prompt": "To refresh an order: /orderinfo <merchant_order_id>",
        "admin_order_not_found": "Order not found.",
        "admin_no_orders": "No orders yet.",
        "admin_no_users": "No users yet.",
        "admin_addbal_usage": "Usage: /addbalance <telegram_id> <amount_usd>",
        "admin_setprice_usage": "Usage: /setprice <sku_id> <price_usd>",
        "admin_resetprice_usage": "Usage: /resetprice <sku_id>",
        "admin_stats_tpl": (
            "👥 Users: {users}\n"
            "📦 Orders: {orders}\n"
            "🧾 Pending receipts: {pending}\n"
            "💵 Revenue: ${rev}"
        ),
        "admin_merchant_tpl": "Merchant: {title}\nStatus: {status}\nBalance: ${balance}\nID: {id}",
        "admin_broadcast_done": "Broadcast done. Sent: {ok}, failed: {fail}",
        "admin_cancel": "Cancelled.",
    },
}


def normalize_lang(lang: Any) -> str:
    code = str(lang or "").lower()[:2]
    return code if code in SUPPORTED_LANGS else DEFAULT_LANG


def t(lang: Any, key: str, **kwargs: Any) -> str:
    code = normalize_lang(lang)
    text = MESSAGES.get(code, {}).get(key) or MESSAGES[DEFAULT_LANG].get(key) or key
    for k, v in kwargs.items():
        text = text.replace("{" + k + "}", str("" if v is None else v))
    return text


def lang_keyboard(prefix: str = "set_lang") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🇺🇿 O'zbekcha", callback_data=f"{prefix}:uz"),
                InlineKeyboardButton(text="🇷🇺 Русский", callback_data=f"{prefix}:ru"),
                InlineKeyboardButton(text="🇬🇧 English", callback_data=f"{prefix}:en"),
            ]
        ]
    )


# ==============================================================================
# 3. DATABASE (SQLite, parameterized queries)
# ==============================================================================
def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
              telegram_id INTEGER PRIMARY KEY,
              username TEXT,
              first_name TEXT,
              last_name TEXT,
              balance_usd REAL DEFAULT 0,
              lang TEXT DEFAULT 'uz',
              created_at TEXT DEFAULT (datetime('now'))
            );
            CREATE TABLE IF NOT EXISTS orders (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              telegram_user_id INTEGER,
              merchant_order_id TEXT UNIQUE,
              order_id TEXT,
              sku_id TEXT,
              brand_slug TEXT,
              product_name TEXT,
              sku_name TEXT,
              price_usd TEXT,
              status TEXT,
              failure_reason TEXT,
              delivery_json TEXT,
              created_at TEXT DEFAULT (datetime('now')),
              updated_at TEXT DEFAULT (datetime('now'))
            );
            CREATE INDEX IF NOT EXISTS idx_orders_user ON orders(telegram_user_id);
            CREATE TABLE IF NOT EXISTS price_overrides (
              sku_id TEXT PRIMARY KEY,
              price_usd TEXT,
              unit_price_usd TEXT,
              updated_at TEXT DEFAULT (datetime('now'))
            );
            CREATE TABLE IF NOT EXISTS topup_receipts (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              telegram_user_id INTEGER,
              user_name TEXT,
              amount_uzs REAL DEFAULT 0,
              amount_usd REAL DEFAULT 0,
              file_path TEXT,
              file_id TEXT,
              status TEXT DEFAULT 'pending',
              reviewed_by INTEGER,
              reviewed_at TEXT,
              created_at TEXT DEFAULT (datetime('now'))
            );
            """
        )
        # Migrations for older databases
        for alter in (
            "ALTER TABLE users ADD COLUMN balance_usd REAL DEFAULT 0",
            "ALTER TABLE users ADD COLUMN lang TEXT DEFAULT 'uz'",
            "ALTER TABLE topup_receipts ADD COLUMN user_name TEXT",
            "ALTER TABLE topup_receipts ADD COLUMN amount_uzs REAL DEFAULT 0",
            "ALTER TABLE topup_receipts ADD COLUMN file_id TEXT",
            "ALTER TABLE topup_receipts ADD COLUMN status TEXT DEFAULT 'pending'",
            "ALTER TABLE topup_receipts ADD COLUMN reviewed_by INTEGER",
            "ALTER TABLE topup_receipts ADD COLUMN reviewed_at TEXT",
        ):
            try:
                conn.execute(alter)
            except sqlite3.OperationalError:
                pass


def db_upsert_user(
    telegram_id: int,
    username: Optional[str] = None,
    first_name: Optional[str] = None,
    last_name: Optional[str] = None,
    lang: Optional[str] = None,
) -> None:
    with get_conn() as conn:
        if lang:
            conn.execute(
                """
                INSERT INTO users (telegram_id, username, first_name, last_name, lang)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(telegram_id) DO UPDATE SET
                  username=COALESCE(excluded.username, users.username),
                  first_name=COALESCE(excluded.first_name, users.first_name),
                  last_name=COALESCE(excluded.last_name, users.last_name),
                  lang=excluded.lang
                """,
                (int(telegram_id), username, first_name, last_name, normalize_lang(lang)),
            )
        else:
            conn.execute(
                """
                INSERT INTO users (telegram_id, username, first_name, last_name)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(telegram_id) DO UPDATE SET
                  username=COALESCE(excluded.username, users.username),
                  first_name=COALESCE(excluded.first_name, users.first_name),
                  last_name=COALESCE(excluded.last_name, users.last_name)
                """,
                (int(telegram_id), username, first_name, last_name),
            )


def db_get_user_lang(telegram_id: Optional[int]) -> str:
    if telegram_id is None:
        return DEFAULT_LANG
    with get_conn() as conn:
        row = conn.execute("SELECT lang FROM users WHERE telegram_id = ?", (int(telegram_id),)).fetchone()
    return normalize_lang(row["lang"]) if row else DEFAULT_LANG


def db_set_user_lang(telegram_id: int, lang: str) -> str:
    code = normalize_lang(lang)
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO users (telegram_id, lang) VALUES (?, ?)
            ON CONFLICT(telegram_id) DO UPDATE SET lang = excluded.lang
            """,
            (int(telegram_id), code),
        )
    return code


def db_get_user_balance(telegram_id: int) -> float:
    with get_conn() as conn:
        row = conn.execute("SELECT balance_usd FROM users WHERE telegram_id = ?", (int(telegram_id),)).fetchone()
    return float(row["balance_usd"] or 0.0) if row else 0.0


def db_add_user_balance(telegram_id: int, amount_usd: float) -> float:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO users (telegram_id, balance_usd) VALUES (?, ?)
            ON CONFLICT(telegram_id) DO UPDATE SET balance_usd = ROUND(COALESCE(balance_usd, 0) + ?, 6)
            """,
            (int(telegram_id), float(amount_usd), float(amount_usd)),
        )
    return db_get_user_balance(telegram_id)


def db_get_all_users(limit: int = 100) -> List[Dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM users ORDER BY created_at DESC LIMIT ?", (int(limit),)).fetchall()
    return [dict(r) for r in rows]


def db_count_users() -> int:
    with get_conn() as conn:
        return int(conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"])


def db_save_order(order: Dict[str, Any]) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO orders (
              telegram_user_id, merchant_order_id, order_id, sku_id, brand_slug,
              product_name, sku_name, price_usd, status, failure_reason, delivery_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                int(order["telegram_user_id"]),
                order["merchant_order_id"],
                order.get("order_id"),
                order["sku_id"],
                order.get("brand_slug"),
                order.get("product_name"),
                order.get("sku_name"),
                None if order.get("price_usd") is None else str(order["price_usd"]),
                order.get("status") or "paid",
                order.get("failure_reason"),
                order.get("delivery_json"),
            ),
        )


def db_update_order(merchant_order_id: str, status: Optional[str], failure_reason: Optional[str], delivery_json: Optional[str]) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            UPDATE orders
            SET status = ?, failure_reason = ?, delivery_json = ?, updated_at = datetime('now')
            WHERE merchant_order_id = ?
            """,
            (status, failure_reason, delivery_json, merchant_order_id),
        )


def db_get_order_by_merchant_id(merchant_order_id: str) -> Optional[Dict[str, Any]]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM orders WHERE merchant_order_id = ?", (merchant_order_id,)).fetchone()
    return dict(row) if row else None


def db_get_orders_by_user(telegram_id: int, limit: int = 50) -> List[Dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM orders WHERE telegram_user_id = ? ORDER BY id DESC LIMIT ?",
            (int(telegram_id), int(limit)),
        ).fetchall()
    return [dict(r) for r in rows]


def db_get_all_orders(limit: int = 100) -> List[Dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM orders ORDER BY id DESC LIMIT ?", (int(limit),)).fetchall()
    return [dict(r) for r in rows]


def db_count_orders() -> int:
    with get_conn() as conn:
        return int(conn.execute("SELECT COUNT(*) AS c FROM orders").fetchone()["c"])


def db_orders_by_status() -> List[Dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute("SELECT status, COUNT(*) AS c FROM orders GROUP BY status").fetchall()
    return [dict(r) for r in rows]


def db_revenue_usd() -> float:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT COALESCE(SUM(CAST(price_usd AS REAL)), 0) AS s FROM orders WHERE status IN ('delivered','paid','completed')"
        ).fetchone()
    return float(row["s"] or 0.0) if row else 0.0


def db_save_receipt(
    telegram_user_id: int,
    user_name: str,
    amount_uzs: float,
    amount_usd: float,
    file_path: Optional[str] = None,
    file_id: Optional[str] = None,
) -> Dict[str, Any]:
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO topup_receipts (telegram_user_id, user_name, amount_uzs, amount_usd, file_path, file_id, status)
            VALUES (?, ?, ?, ?, ?, ?, 'pending')
            """,
            (int(telegram_user_id), user_name, float(amount_uzs), float(amount_usd), file_path, file_id),
        )
        rid = cur.lastrowid
        row = conn.execute("SELECT * FROM topup_receipts WHERE id = ?", (rid,)).fetchone()
    return dict(row)


def db_get_receipt(receipt_id: int) -> Optional[Dict[str, Any]]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM topup_receipts WHERE id = ?", (int(receipt_id),)).fetchone()
    return dict(row) if row else None


def db_update_receipt_status(receipt_id: int, status: str, reviewed_by: int) -> bool:
    """Atomically transitions a pending receipt to approved/rejected to prevent double-crediting."""
    with get_conn() as conn:
        cur = conn.execute(
            """
            UPDATE topup_receipts
            SET status = ?, reviewed_by = ?, reviewed_at = ?
            WHERE id = ? AND status = 'pending'
            """,
            (status, int(reviewed_by), now_iso(), int(receipt_id)),
        )
    return cur.rowcount == 1


def db_get_pending_receipts(limit: int = 10) -> List[Dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM topup_receipts WHERE status = 'pending' ORDER BY id DESC LIMIT ?",
            (int(limit),),
        ).fetchall()
    return [dict(r) for r in rows]


def db_count_pending_receipts() -> int:
    with get_conn() as conn:
        return int(conn.execute("SELECT COUNT(*) AS c FROM topup_receipts WHERE status = 'pending'").fetchone()["c"])


def db_get_price_overrides_map() -> Dict[str, Dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM price_overrides").fetchall()
    return {r["sku_id"]: dict(r) for r in rows}


def db_get_price_override(sku_id: str) -> Optional[Dict[str, Any]]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM price_overrides WHERE sku_id = ?", (sku_id,)).fetchone()
    return dict(row) if row else None


def db_set_price_override(sku_id: str, price_usd: Optional[float], unit_price_usd: Optional[float]) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO price_overrides (sku_id, price_usd, unit_price_usd, updated_at)
            VALUES (?, ?, ?, datetime('now'))
            ON CONFLICT(sku_id) DO UPDATE SET
              price_usd = excluded.price_usd,
              unit_price_usd = excluded.unit_price_usd,
              updated_at = datetime('now')
            """,
            (
                sku_id,
                None if price_usd is None else str(price_usd),
                None if unit_price_usd is None else str(unit_price_usd),
            ),
        )


def db_delete_price_override(sku_id: str) -> None:
    with get_conn() as conn:
        conn.execute("DELETE FROM price_overrides WHERE sku_id = ?", (sku_id,))


# ==============================================================================
# 4. YUPAY API CLIENT + LOCAL CATALOG CACHE
# ==============================================================================
class YuPayError(Exception):
    def __init__(self, message: str, status: int = 500, data: Any = None):
        super().__init__(message)
        self.status = status
        self.data = data


_catalog_cache: Optional[Dict[str, Any]] = None
_catalog_updated_at: float = 0.0


async def yupay_request(path: str, method: str = "GET", json_body: Any = None, params: Any = None) -> Any:
    if not YUPAY_API_KEY:
        raise YuPayError("YUPAY_API_KEY is not configured", status=503)
    url = f"{YUPAY_BASE_URL}{path}"
    headers = {
        "Authorization": f"Bearer {YUPAY_API_KEY}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    async with httpx.AsyncClient(timeout=20.0) as client:
        res = await client.request(method, url, headers=headers, json=json_body, params=params)
    try:
        data = res.json() if res.text else None
    except Exception:
        data = res.text
    if not res.is_success:
        msg = (data.get("detail") or data.get("title")) if isinstance(data, dict) else f"YUPAY {res.status_code}"
        raise YuPayError(str(msg), status=res.status_code, data=data)
    return data


async def yupay_me() -> Any:
    return await yupay_request("/merchant/v1/me")


async def yupay_catalog() -> Dict[str, Any]:
    global _catalog_cache, _catalog_updated_at
    if _catalog_cache is not None and (time.time() - _catalog_updated_at) < CATALOG_TTL:
        return _catalog_cache
    if not YUPAY_API_KEY and CATALOG_FILE.exists():
        _catalog_cache = json.loads(CATALOG_FILE.read_text(encoding="utf-8"))
        _catalog_updated_at = time.time()
        return _catalog_cache
    data = await yupay_request("/merchant/v1/catalog")
    _catalog_cache = data
    _catalog_updated_at = time.time()
    return data


async def yupay_validate_player(body: Dict[str, Any]) -> Any:
    return await yupay_request("/merchant/v1/validate/player", method="POST", json_body=body)


async def yupay_create_order(body: Dict[str, Any]) -> Any:
    return await yupay_request("/merchant/v1/orders", method="POST", json_body=body)


async def yupay_get_order(order_id: str) -> Any:
    return await yupay_request(f"/merchant/v1/orders/{quote(order_id, safe='')}")


async def find_sku_by_id(sku_id: str) -> Optional[Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any]]]:
    c = await yupay_catalog()
    for b in c.get("brands", []):
        for p in b.get("products", []):
            for s in p.get("skus", []):
                if s.get("sku_id") == sku_id:
                    return b, p, s
    return None


def apply_override(sku: Dict[str, Any], ov: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    out = dict(sku)
    if ov:
        if ov.get("price_usd") is not None:
            out["price_usd"] = ov["price_usd"]
        if ov.get("unit_price_usd") is not None:
            out["unit_price_usd"] = ov["unit_price_usd"]
    return out


# ==============================================================================
# 5. REAL TELEGRAM PREMIUM / STARS VERIFICATION
# ==============================================================================
def clean_username(raw: Any) -> str:
    return str(raw or "").strip().lstrip("@")


def is_telegram_brand(brand_slug: Any) -> bool:
    s = str(brand_slug or "").lower()
    return s in ("telegram-premium", "telegram-stars") or s.startswith("telegram")


async def fetch_telegram_profile(username: str) -> Dict[str, Any]:
    if not USERNAME_RE.match(username):
        return {"status": "invalid", "reason": "invalid_username_format", "username": username}
    url = f"https://t.me/{quote(username, safe='')}"
    try:
        async with httpx.AsyncClient(timeout=8.0, follow_redirects=True) as client:
            res = await client.get(url, headers={"User-Agent": "Mozilla/5.0 (compatible; ZenvoriaBot/1.0)"})
        if not res.is_success:
            return {"status": "error", "reason": f"telegram_http_{res.status_code}", "username": username}
        page = res.text
        title_match = re.search(
            r'<div class="tgme_page_title"[^>]*>\s*<span dir="auto">(.*?)</span>', page, re.IGNORECASE | re.DOTALL
        ) or re.search(r'<div class="tgme_page_title"[^>]*>(.*?)</div>', page, re.IGNORECASE | re.DOTALL)
        extra_match = re.search(r'<div class="tgme_page_extra"[^>]*>(.*?)</div>', page, re.IGNORECASE | re.DOTALL)
        if title_match:
            name = html.unescape(re.sub(r"<[^>]+>", "", title_match.group(1)).strip())
            extra = html.unescape(re.sub(r"<[^>]+>", "", extra_match.group(1)).strip()) if extra_match else ""
            if re.search(r"\b(subscriber|subscribers|member|members|подписчик|участник)\b", extra, re.IGNORECASE):
                return {"status": "invalid", "reason": "not_a_user_account", "username": username, "name": name, "extra": extra}
            return {"status": "valid", "username": username, "name": name or f"@{username}", "extra": extra, "source": "telegram"}
        return {"status": "invalid", "reason": "not_found", "username": username}
    except Exception as e:
        return {"status": "error", "reason": str(e), "username": username}


async def verify_telegram_recipient(brand_slug: str, raw_username: Any) -> Dict[str, Any]:
    username = clean_username(raw_username)
    if not USERNAME_RE.match(username):
        return {"status": "invalid", "reason": "invalid_username_format", "username": username}
    if YUPAY_API_KEY:
        try:
            r = await yupay_validate_player({"brand": brand_slug, "username": f"@{username}"})
            if isinstance(r, dict) and r.get("status") in ("valid", "invalid"):
                return {**r, "username": username, "source": "yupay"}
        except Exception as e:
            print(f"[validate] YuPay check failed, falling back to t.me: {e}")
    return await fetch_telegram_profile(username)


# ==============================================================================
# 6. BOT NOTIFICATIONS (ROUTING BETWEEN USER BOT & ADMIN BOT)
# ==============================================================================
user_bot: Optional[Bot] = None
admin_bot: Optional[Bot] = None
admin_sessions: Dict[int, Dict[str, Any]] = {}


def active_admin_bot() -> Optional[Bot]:
    return admin_bot if admin_bot is not None else user_bot


def receipt_keyboard(lang: str, receipt_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=t(lang, "admin_btn_approve"), callback_data=f"rcpt_ok:{receipt_id}"),
                InlineKeyboardButton(text=t(lang, "admin_btn_reject"), callback_data=f"rcpt_no:{receipt_id}"),
            ]
        ]
    )


async def notify_admins_new_receipt(receipt: Dict[str, Any], photo_bytes: Optional[bytes] = None) -> int:
    target = active_admin_bot()
    if target is None:
        print(f"[notify] No bot configured to deliver receipt #{receipt['id']}")
        return 0
    delivered = 0
    for aid in get_admin_ids():
        lang = db_get_user_lang(int(aid))
        caption = t(
            lang,
            "admin_receipt_caption",
            id=receipt["id"],
            user_name=receipt.get("user_name") or "User",
            user_id=receipt["telegram_user_id"],
            uzs=fmt_uzs(receipt.get("amount_uzs")),
            usd=fmt_usd(receipt.get("amount_usd")),
        )
        markup = receipt_keyboard(lang, receipt["id"])
        try:
            if photo_bytes:
                photo = BufferedInputFile(photo_bytes, filename=f"receipt_{receipt['id']}.jpg")
                await target.send_photo(int(aid), photo=photo, caption=caption, reply_markup=markup)
            else:
                await target.send_message(int(aid), caption, reply_markup=markup)
            delivered += 1
        except Exception as e:
            print(f"[notify] Failed sending receipt #{receipt['id']} to admin {aid}: {e}")
    return delivered


async def notify_user(telegram_id: int, text: str) -> bool:
    if user_bot is None:
        return False
    try:
        await user_bot.send_message(int(telegram_id), text)
        return True
    except Exception as e:
        print(f"[notify] Failed messaging user {telegram_id}: {e}")
        return False


def save_receipt_bytes(user_id: int, data: bytes, ext: str = "jpg") -> Optional[str]:
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    safe_ext = ext if ext in ALLOWED_IMAGE_EXTS.values() else "jpg"
    safe_name = f"receipt_{int(user_id)}_{int(time.time() * 1000)}.{safe_ext}"
    resolved = (UPLOADS_DIR / safe_name).resolve()
    if not str(resolved).startswith(str(UPLOADS_DIR) + os.sep):
        return None
    resolved.write_bytes(data)
    return str(resolved)


def parse_amount_from_caption(caption: Optional[str]) -> float:
    if not caption:
        return 0.0
    cleaned = re.sub(r"[\s,._]", "", caption)
    m = re.search(r"(\d{3,10})", cleaned)
    if not m:
        return 0.0
    val = float(m.group(1))
    return val if val > 0 else 0.0


# ==============================================================================
# 7. ADMIN BOT HANDLERS
# ==============================================================================
def admin_menu_keyboard(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=t(lang, "admin_btn_balance"), callback_data="adm_balance"),
                InlineKeyboardButton(text=t(lang, "admin_btn_stats"), callback_data="adm_stats"),
            ],
            [
                InlineKeyboardButton(text=t(lang, "admin_btn_receipts"), callback_data="adm_receipts"),
                InlineKeyboardButton(text=t(lang, "admin_btn_prices"), callback_data="adm_prices"),
            ],
            [
                InlineKeyboardButton(text=t(lang, "admin_btn_orders"), callback_data="adm_orders"),
                InlineKeyboardButton(text=t(lang, "admin_btn_users"), callback_data="adm_users"),
            ],
            [
                InlineKeyboardButton(text=t(lang, "admin_btn_refresh"), callback_data="adm_refresh"),
                InlineKeyboardButton(text=t(lang, "admin_btn_broadcast"), callback_data="adm_broadcast"),
            ],
            [InlineKeyboardButton(text=t(lang, "btn_lang"), callback_data="adm_lang")],
        ]
    )


def brand_list_keyboard(brands: List[Dict[str, Any]], lang: str) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(
                text=f"{b.get('name', '')}{' (' + b['region'] + ')' if b.get('region') else ''}"[:40],
                callback_data=f"pbr:{b['brand_id']}",
            )
        ]
        for b in brands[:12]
    ]
    rows.append([InlineKeyboardButton(text=t(lang, "admin_btn_back"), callback_data="adm_home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def build_admin_router(is_dedicated: bool = False) -> Router:
    router = Router(name="admin_router")

    async def show_prices_home(msg: Message, user_id: int) -> None:
        lang = db_get_user_lang(user_id)
        admin_sessions[user_id] = {"mode": "price_search"}
        c = await yupay_catalog()
        brands = c.get("brands", [])
        featured = [next((b for b in brands if b.get("slug") == slug), None) for slug in POPULAR_BRANDS]
        featured = [b for b in featured if b is not None] or brands[:8]
        await msg.answer(t(lang, "admin_price_prompt"), reply_markup=brand_list_keyboard(featured, lang))

    async def send_receipt_card(msg: Message, receipt: Dict[str, Any], lang: str) -> None:
        caption = t(
            lang,
            "admin_receipt_caption",
            id=receipt["id"],
            user_name=receipt.get("user_name") or "User",
            user_id=receipt["telegram_user_id"],
            uzs=fmt_uzs(receipt.get("amount_uzs")),
            usd=fmt_usd(receipt.get("amount_usd")),
        )
        markup = receipt_keyboard(lang, receipt["id"])
        fp = receipt.get("file_path")
        if fp:
            resolved = Path(fp).resolve()
            if resolved.exists() and str(resolved).startswith(str(UPLOADS_DIR) + os.sep):
                await msg.answer_photo(
                    photo=BufferedInputFile(resolved.read_bytes(), filename=resolved.name),
                    caption=caption,
                    reply_markup=markup,
                )
                return
        await msg.answer(caption, reply_markup=markup)

    if is_dedicated:
        @router.message(CommandStart())
        async def adm_start(msg: Message) -> None:
            if not msg.from_user or not is_admin(msg.from_user.id):
                await msg.answer(t(db_get_user_lang(msg.from_user.id if msg.from_user else None), "forbidden"))
                return
            db_upsert_user(msg.from_user.id, msg.from_user.username, msg.from_user.first_name, msg.from_user.last_name)
            lang = db_get_user_lang(msg.from_user.id)
            await msg.answer(t(lang, "choose_lang"), reply_markup=lang_keyboard("adm_set_lang"))
            await msg.answer(t(lang, "admin_title"), reply_markup=admin_menu_keyboard(lang))

        @router.message(Command("lang"))
        async def adm_lang_cmd(msg: Message) -> None:
            if not msg.from_user or not is_admin(msg.from_user.id):
                return
            await msg.answer(t(db_get_user_lang(msg.from_user.id), "choose_lang"), reply_markup=lang_keyboard("adm_set_lang"))

    @router.callback_query(F.data == "adm_lang")
    async def adm_lang_cb(cb: CallbackQuery) -> None:
        if not is_admin(cb.from_user.id):
            await cb.answer("Not allowed", show_alert=True)
            return
        await cb.answer()
        await cb.message.answer(t(db_get_user_lang(cb.from_user.id), "choose_lang"), reply_markup=lang_keyboard("adm_set_lang"))

    @router.callback_query(F.data.regexp(r"^adm_set_lang:(uz|ru|en)$"))
    async def adm_set_lang_cb(cb: CallbackQuery) -> None:
        if not is_admin(cb.from_user.id):
            await cb.answer("Not allowed", show_alert=True)
            return
        lang = db_set_user_lang(cb.from_user.id, cb.data.split(":", 1)[1])
        await cb.answer()
        await cb.message.answer(t(lang, "lang_saved"), reply_markup=admin_menu_keyboard(lang))

    @router.message(Command("admin"))
    async def adm_panel(msg: Message) -> None:
        if not msg.from_user or not is_admin(msg.from_user.id):
            return
        admin_sessions.pop(msg.from_user.id, None)
        lang = db_get_user_lang(msg.from_user.id)
        await msg.answer(t(lang, "admin_title"), reply_markup=admin_menu_keyboard(lang))

    @router.message(Command("cancel"))
    async def adm_cancel(msg: Message) -> None:
        if not msg.from_user or not is_admin(msg.from_user.id):
            return
        admin_sessions.pop(msg.from_user.id, None)
        lang = db_get_user_lang(msg.from_user.id)
        await msg.answer(t(lang, "admin_cancel"), reply_markup=admin_menu_keyboard(lang))

    @router.callback_query(F.data == "adm_home")
    async def adm_home_cb(cb: CallbackQuery) -> None:
        if not is_admin(cb.from_user.id):
            await cb.answer("Not allowed", show_alert=True)
            return
        admin_sessions.pop(cb.from_user.id, None)
        await cb.answer()
        lang = db_get_user_lang(cb.from_user.id)
        await cb.message.answer(t(lang, "admin_title"), reply_markup=admin_menu_keyboard(lang))

    async def reply_merchant_balance(msg: Message, user_id: int) -> None:
        lang = db_get_user_lang(user_id)
        if not is_admin(user_id):
            await msg.answer(t(lang, "forbidden"))
            return
        try:
            m = await yupay_me()
            await msg.answer(
                t(
                    lang,
                    "admin_merchant_tpl",
                    title=m.get("title"),
                    status=m.get("status"),
                    balance=m.get("balance_usd"),
                    id=m.get("merchant_id"),
                )
            )
        except Exception as e:
            await msg.answer(f"Error: {e}")

    @router.message(Command("merchantbalance"))
    async def cmd_merchant_balance(msg: Message) -> None:
        if msg.from_user:
            await reply_merchant_balance(msg, msg.from_user.id)

    if is_dedicated:
        @router.message(Command("balance"))
        async def cmd_adm_balance(msg: Message) -> None:
            if msg.from_user:
                await reply_merchant_balance(msg, msg.from_user.id)

    @router.callback_query(F.data == "adm_balance")
    async def cb_adm_balance(cb: CallbackQuery) -> None:
        if not is_admin(cb.from_user.id):
            await cb.answer("Not allowed", show_alert=True)
            return
        await cb.answer()
        await reply_merchant_balance(cb.message, cb.from_user.id)

    async def reply_all_orders(msg: Message, user_id: int) -> None:
        lang = db_get_user_lang(user_id)
        if not is_admin(user_id):
            await msg.answer(t(lang, "forbidden"))
            return
        rows = db_get_all_orders(20)
        if not rows:
            await msg.answer(t(lang, "admin_no_orders"))
            return
        lines = [
            f"#{r['id']} {r.get('sku_name') or r['sku_id']} — {r['status']} — ${r['price_usd']} (user {r['telegram_user_id']})"
            for r in rows
        ]
        await msg.answer("\n".join(lines))

    @router.message(Command("allorders"))
    async def cmd_all_orders(msg: Message) -> None:
        if msg.from_user:
            await reply_all_orders(msg, msg.from_user.id)

    if is_dedicated:
        @router.message(Command("orders"))
        async def cmd_adm_orders(msg: Message) -> None:
            if msg.from_user:
                await reply_all_orders(msg, msg.from_user.id)

    @router.callback_query(F.data == "adm_orders")
    async def cb_adm_orders(cb: CallbackQuery) -> None:
        if not is_admin(cb.from_user.id):
            await cb.answer("Not allowed", show_alert=True)
            return
        await cb.answer()
        await reply_all_orders(cb.message, cb.from_user.id)

    async def reply_stats(msg: Message, user_id: int) -> None:
        lang = db_get_user_lang(user_id)
        if not is_admin(user_id):
            await msg.answer(t(lang, "forbidden"))
            return
        lines = [
            t(
                lang,
                "admin_stats_tpl",
                users=db_count_users(),
                orders=db_count_orders(),
                pending=db_count_pending_receipts(),
                rev=fmt_usd(db_revenue_usd()),
            )
        ]
        by_status = db_orders_by_status()
        if by_status:
            lines.append("")
            lines.extend(f"  {s['status'] or 'unknown'}: {s['c']}" for s in by_status)
        await msg.answer("\n".join(lines))

    @router.message(Command("stats"))
    async def cmd_stats(msg: Message) -> None:
        if msg.from_user:
            await reply_stats(msg, msg.from_user.id)

    @router.callback_query(F.data == "adm_stats")
    async def cb_stats(cb: CallbackQuery) -> None:
        if not is_admin(cb.from_user.id):
            await cb.answer("Not allowed", show_alert=True)
            return
        await cb.answer()
        await reply_stats(cb.message, cb.from_user.id)

    async def reply_users(msg: Message, user_id: int) -> None:
        lang = db_get_user_lang(user_id)
        if not is_admin(user_id):
            await msg.answer(t(lang, "forbidden"))
            return
        rows = db_get_all_users(20)
        if not rows:
            await msg.answer(t(lang, "admin_no_users"))
            return
        lines = [
            f"#{r['telegram_id']} {r.get('first_name') or ''} @{r.get('username') or '-'} — ${fmt_usd(r.get('balance_usd'))} ({r.get('lang') or 'uz'})"
            for r in rows
        ]
        await msg.answer("\n".join(lines))

    @router.message(Command("users"))
    async def cmd_users(msg: Message) -> None:
        if msg.from_user:
            await reply_users(msg, msg.from_user.id)

    @router.callback_query(F.data == "adm_users")
    async def cb_users(cb: CallbackQuery) -> None:
        if not is_admin(cb.from_user.id):
            await cb.answer("Not allowed", show_alert=True)
            return
        await cb.answer()
        await reply_users(cb.message, cb.from_user.id)

    async def reply_receipts(msg: Message, user_id: int) -> None:
        lang = db_get_user_lang(user_id)
        if not is_admin(user_id):
            await msg.answer(t(lang, "forbidden"))
            return
        pending = db_get_pending_receipts(10)
        if not pending:
            await msg.answer(t(lang, "admin_no_receipts"))
            return
        for r in pending:
            await send_receipt_card(msg, r, lang)

    @router.message(Command("receipts"))
    async def cmd_receipts(msg: Message) -> None:
        if msg.from_user:
            await reply_receipts(msg, msg.from_user.id)

    @router.callback_query(F.data == "adm_receipts")
    async def cb_receipts(cb: CallbackQuery) -> None:
        if not is_admin(cb.from_user.id):
            await cb.answer("Not allowed", show_alert=True)
            return
        await cb.answer()
        await reply_receipts(cb.message, cb.from_user.id)

    @router.callback_query(F.data.regexp(r"^rcpt_ok:(\d+)$"))
    async def cb_receipt_approve(cb: CallbackQuery) -> None:
        if not is_admin(cb.from_user.id):
            await cb.answer("Not allowed", show_alert=True)
            return
        lang = db_get_user_lang(cb.from_user.id)
        rid = int(cb.data.split(":", 1)[1])
        r = db_get_receipt(rid)
        if not r:
            await cb.answer("Not found", show_alert=True)
            return
        if not db_update_receipt_status(rid, "approved", cb.from_user.id):
            fresh = db_get_receipt(rid)
            await cb.answer(t(lang, "admin_receipt_already", status=fresh["status"] if fresh else "done"), show_alert=True)
            return
        new_bal_usd = db_add_user_balance(r["telegram_user_id"], r["amount_usd"])
        await cb.answer("✅")
        summary = t(
            lang,
            "admin_receipt_approved",
            id=rid,
            admin_id=cb.from_user.id,
            usd=fmt_usd(r["amount_usd"]),
            uzs=fmt_uzs(r["amount_uzs"]),
            bal_usd=fmt_usd(new_bal_usd),
        )
        try:
            if cb.message.photo:
                await cb.message.edit_caption(caption=summary)
            else:
                await cb.message.edit_text(summary)
        except Exception:
            await cb.message.answer(summary)

        user_lang = db_get_user_lang(r["telegram_user_id"])
        await notify_user(
            r["telegram_user_id"],
            t(
                user_lang,
                "receipt_approved_user",
                id=rid,
                uzs=fmt_uzs(r["amount_uzs"]),
                usd=fmt_usd(r["amount_usd"]),
                bal_uzs=fmt_uzs(new_bal_usd * UZS_RATE),
                bal_usd=fmt_usd(new_bal_usd),
            ),
        )

    @router.callback_query(F.data.regexp(r"^rcpt_no:(\d+)$"))
    async def cb_receipt_reject(cb: CallbackQuery) -> None:
        if not is_admin(cb.from_user.id):
            await cb.answer("Not allowed", show_alert=True)
            return
        lang = db_get_user_lang(cb.from_user.id)
        rid = int(cb.data.split(":", 1)[1])
        r = db_get_receipt(rid)
        if not r:
            await cb.answer("Not found", show_alert=True)
            return
        if not db_update_receipt_status(rid, "rejected", cb.from_user.id):
            fresh = db_get_receipt(rid)
            await cb.answer(t(lang, "admin_receipt_already", status=fresh["status"] if fresh else "done"), show_alert=True)
            return
        await cb.answer("❌")
        summary = t(lang, "admin_receipt_rejected", id=rid, admin_id=cb.from_user.id)
        try:
            if cb.message.photo:
                await cb.message.edit_caption(caption=summary)
            else:
                await cb.message.edit_text(summary)
        except Exception:
            await cb.message.answer(summary)

        user_lang = db_get_user_lang(r["telegram_user_id"])
        await notify_user(r["telegram_user_id"], t(user_lang, "receipt_rejected_user", id=rid))

    @router.message(Command("addbalance"))
    async def cmd_addbalance(msg: Message) -> None:
        if not msg.from_user:
            return
        lang = db_get_user_lang(msg.from_user.id)
        if not is_admin(msg.from_user.id):
            await msg.answer(t(lang, "forbidden"))
            return
        parts = (msg.text or "").split()
        if len(parts) < 3:
            await msg.answer(t(lang, "admin_addbal_usage"))
            return
        try:
            tid = int(parts[1])
            amt = float(parts[2])
        except ValueError:
            await msg.answer(t(lang, "admin_addbal_usage"))
            return
        bal = db_add_user_balance(tid, amt)
        await msg.answer(f"User {tid} → ${fmt_usd(bal)} ({fmt_uzs(bal * UZS_RATE)} so'm)")

    @router.message(Command("prices"))
    async def cmd_prices(msg: Message) -> None:
        if not msg.from_user or not is_admin(msg.from_user.id):
            if msg.from_user:
                await msg.answer(t(db_get_user_lang(msg.from_user.id), "forbidden"))
            return
        await show_prices_home(msg, msg.from_user.id)

    @router.callback_query(F.data == "adm_prices")
    async def cb_prices(cb: CallbackQuery) -> None:
        if not is_admin(cb.from_user.id):
            await cb.answer("Not allowed", show_alert=True)
            return
        await cb.answer()
        await show_prices_home(cb.message, cb.from_user.id)

    @router.callback_query(F.data.regexp(r"^pbr:([A-Za-z0-9-]+)$"))
    async def cb_price_brand(cb: CallbackQuery) -> None:
        if not is_admin(cb.from_user.id):
            await cb.answer("Not allowed", show_alert=True)
            return
        await cb.answer()
        lang = db_get_user_lang(cb.from_user.id)
        brand_id = cb.data.split(":", 1)[1]
        c = await yupay_catalog()
        brand = next((b for b in c.get("brands", []) if b.get("brand_id") == brand_id), None)
        if not brand:
            await cb.message.answer(t(lang, "admin_price_no_match"))
            return
        overrides = db_get_price_overrides_map()
        rows: List[List[InlineKeyboardButton]] = []
        for p in brand.get("products", []):
            for s in p.get("skus", []):
                ov = overrides.get(s["sku_id"])
                is_unit = s.get("kind") in ("unit", "amount")
                price_val = (ov.get("unit_price_usd") if is_unit else ov.get("price_usd")) if ov else (
                    s.get("unit_price_usd") if is_unit else s.get("price_usd")
                )
                star = " ★" if ov else ""
                rows.append([InlineKeyboardButton(text=f"{s['name']} — ${price_val}{star}"[:48], callback_data=f"psku:{s['sku_id']}")])
                if len(rows) >= 25:
                    break
            if len(rows) >= 25:
                break
        rows.append([InlineKeyboardButton(text=t(lang, "admin_btn_back"), callback_data="adm_prices")])
        await cb.message.answer(f"{brand['name']} ({brand['slug']})", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))

    @router.callback_query(F.data.regexp(r"^psku:([A-Za-z0-9-]+)$"))
    async def cb_price_sku(cb: CallbackQuery) -> None:
        if not is_admin(cb.from_user.id):
            await cb.answer("Not allowed", show_alert=True)
            return
        await cb.answer()
        lang = db_get_user_lang(cb.from_user.id)
        sku_id = cb.data.split(":", 1)[1]
        found = await find_sku_by_id(sku_id)
        if not found:
            await cb.message.answer(t(lang, "admin_price_no_match"))
            return
        brand, _product, sku = found
        is_unit = sku.get("kind") in ("unit", "amount")
        ov = db_get_price_override(sku_id)
        base = sku.get("unit_price_usd") if is_unit else sku.get("price_usd")
        current = (ov.get("unit_price_usd") if is_unit else ov.get("price_usd")) if ov else base
        admin_sessions[cb.from_user.id] = {
            "mode": "price_value",
            "sku_id": sku_id,
            "sku_kind": sku.get("kind"),
            "sku_name": sku.get("name"),
            "brand_name": brand.get("name"),
            "brand_id": brand.get("brand_id"),
        }
        buttons: List[List[InlineKeyboardButton]] = []
        if ov:
            buttons.append([InlineKeyboardButton(text=t(lang, "admin_btn_reset_price"), callback_data=f"prst:{sku_id}")])
        buttons.append([InlineKeyboardButton(text=t(lang, "admin_btn_back"), callback_data=f"pbr:{brand['brand_id']}")])
        await cb.message.answer(
            t(
                lang,
                "admin_price_enter",
                brand=brand["name"],
                sku=sku["name"],
                kind=sku["kind"],
                base=f"${base}" if base is not None else "—",
                current=f"${current}" if current is not None else "—",
            ),
            reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        )

    @router.callback_query(F.data.regexp(r"^prst:([A-Za-z0-9-]+)$"))
    async def cb_price_reset(cb: CallbackQuery) -> None:
        if not is_admin(cb.from_user.id):
            await cb.answer("Not allowed", show_alert=True)
            return
        await cb.answer()
        sku_id = cb.data.split(":", 1)[1]
        db_delete_price_override(sku_id)
        admin_sessions.pop(cb.from_user.id, None)
        await cb.message.answer(t(db_get_user_lang(cb.from_user.id), "admin_price_reset", sku=sku_id))

    @router.message(Command("setprice"))
    async def cmd_setprice(msg: Message) -> None:
        if not msg.from_user:
            return
        lang = db_get_user_lang(msg.from_user.id)
        if not is_admin(msg.from_user.id):
            await msg.answer(t(lang, "forbidden"))
            return
        parts = (msg.text or "").split()
        if len(parts) < 3:
            await msg.answer(t(lang, "admin_setprice_usage"))
            return
        sku_id = parts[1]
        try:
            price = float(parts[2])
        except ValueError:
            await msg.answer(t(lang, "admin_price_invalid"))
            return
        if price <= 0:
            await msg.answer(t(lang, "admin_price_invalid"))
            return
        found = await find_sku_by_id(sku_id)
        is_unit = bool(found and found[2].get("kind") in ("unit", "amount"))
        db_set_price_override(sku_id, None if is_unit else price, price if is_unit else None)
        label = f"{found[0]['name']} — {found[2]['name']}" if found else sku_id
        await msg.answer(t(lang, "admin_price_saved", sku=label, price=price))

    @router.message(Command("resetprice"))
    async def cmd_resetprice(msg: Message) -> None:
        if not msg.from_user:
            return
        lang = db_get_user_lang(msg.from_user.id)
        if not is_admin(msg.from_user.id):
            await msg.answer(t(lang, "forbidden"))
            return
        parts = (msg.text or "").split()
        if len(parts) < 2:
            await msg.answer(t(lang, "admin_resetprice_usage"))
            return
        db_delete_price_override(parts[1])
        await msg.answer(t(lang, "admin_price_reset", sku=parts[1]))

    @router.message(Command("orderinfo"))
    async def cmd_orderinfo(msg: Message) -> None:
        if not msg.from_user:
            return
        lang = db_get_user_lang(msg.from_user.id)
        if not is_admin(msg.from_user.id):
            await msg.answer(t(lang, "forbidden"))
            return
        parts = (msg.text or "").split()
        if len(parts) < 2:
            await msg.answer(t(lang, "admin_refresh_prompt"))
            return
        mid = parts[1]
        local = db_get_order_by_merchant_id(mid)
        if not local:
            await msg.answer(t(lang, "admin_order_not_found"))
            return
        try:
            remote = await yupay_get_order(mid)
            if isinstance(remote, dict):
                db_update_order(
                    mid,
                    remote.get("status"),
                    remote.get("failure_reason"),
                    json.dumps(remote["delivery"]) if remote.get("delivery") else None,
                )
        except Exception:
            pass
        fresh = db_get_order_by_merchant_id(mid)
        lines = [
            f"Order #{fresh['id']}",
            f"Merchant: {fresh['merchant_order_id']}",
            f"YuPay: {fresh.get('order_id') or '-'}",
            f"User: {fresh['telegram_user_id']}",
            f"SKU: {fresh.get('sku_name') or fresh['sku_id']}",
            f"Brand: {fresh.get('brand_slug') or '-'}",
            f"Price: ${fresh.get('price_usd')}",
            f"Status: {fresh.get('status')}",
        ]
        if fresh.get("failure_reason"):
            lines.append(f"Reason: {fresh['failure_reason']}")
        if fresh.get("delivery_json"):
            lines.append(f"Delivery: {fresh['delivery_json']}")
        await msg.answer("\n".join(lines))

    @router.message(Command("broadcast"))
    async def cmd_broadcast(msg: Message) -> None:
        if not msg.from_user:
            return
        lang = db_get_user_lang(msg.from_user.id)
        if not is_admin(msg.from_user.id):
            await msg.answer(t(lang, "forbidden"))
            return
        text = re.sub(r"^/broadcast\s*", "", msg.text or "", flags=re.IGNORECASE).strip()
        if not text:
            await msg.answer(t(lang, "admin_broadcast_prompt"))
            return
        ok = 0
        fail = 0
        for u in db_get_all_users(10000):
            sent = await notify_user(u["telegram_id"], text)
            if sent:
                ok += 1
            else:
                fail += 1
            await asyncio.sleep(0.04)
        await msg.answer(t(lang, "admin_broadcast_done", ok=ok, fail=fail))

    @router.callback_query(F.data == "adm_refresh")
    async def cb_refresh(cb: CallbackQuery) -> None:
        if not is_admin(cb.from_user.id):
            await cb.answer("Not allowed", show_alert=True)
            return
        await cb.answer()
        await cb.message.answer(t(db_get_user_lang(cb.from_user.id), "admin_refresh_prompt"))

    @router.callback_query(F.data == "adm_broadcast")
    async def cb_broadcast(cb: CallbackQuery) -> None:
        if not is_admin(cb.from_user.id):
            await cb.answer("Not allowed", show_alert=True)
            return
        await cb.answer()
        await cb.message.answer(t(db_get_user_lang(cb.from_user.id), "admin_broadcast_prompt"))

    @router.message(
        F.text,
        ~F.text.startswith("/"),
        F.from_user.id.func(lambda uid: uid in admin_sessions and is_admin(uid)),
    )
    async def adm_session_text(msg: Message) -> None:
        uid = msg.from_user.id
        session = admin_sessions.get(uid)
        if not session:
            return
        lang = db_get_user_lang(uid)
        txt = (msg.text or "").strip()
        if session["mode"] == "price_search":
            q = txt.lower()
            c = await yupay_catalog()
            matches = [b for b in c.get("brands", []) if q in f"{b.get('name', '')} {b.get('slug', '')}".lower()]
            if not matches:
                await msg.answer(t(lang, "admin_price_no_match"))
                return
            await msg.answer(f"🔎 {txt} ({len(matches)}):", reply_markup=brand_list_keyboard(matches, lang))
        elif session["mode"] == "price_value":
            cleaned = re.sub(r"[^0-9.]", "", txt.replace(",", "."))
            try:
                val = float(cleaned)
            except ValueError:
                await msg.answer(t(lang, "admin_price_invalid"))
                return
            if val <= 0:
                await msg.answer(t(lang, "admin_price_invalid"))
                return
            is_unit = session["sku_kind"] in ("unit", "amount")
            db_set_price_override(session["sku_id"], None if is_unit else val, val if is_unit else None)
            admin_sessions.pop(uid, None)
            await msg.answer(
                t(lang, "admin_price_saved", sku=f"{session['brand_name']} — {session['sku_name']}", price=val),
                reply_markup=InlineKeyboardMarkup(
                    inline_keyboard=[
                        [InlineKeyboardButton(text=t(lang, "admin_btn_back"), callback_data=f"pbr:{session['brand_id']}")]
                    ]
                ),
            )

    return router


# ==============================================================================
# 8. USER BOT HANDLERS
# ==============================================================================
def mini_app_button(lang: str) -> InlineKeyboardButton:
    if PUBLIC_URL.startswith("https://"):
        return InlineKeyboardButton(text=t(lang, "open_app_btn"), web_app=WebAppInfo(url=PUBLIC_URL))
    return InlineKeyboardButton(text=t(lang, "open_app_btn"), callback_data="open_app")


def user_main_keyboard(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [mini_app_button(lang)],
            [
                InlineKeyboardButton(text=t(lang, "btn_balance"), callback_data="u_balance"),
                InlineKeyboardButton(text=t(lang, "btn_topup"), callback_data="u_topup"),
            ],
            [
                InlineKeyboardButton(text=t(lang, "btn_orders"), callback_data="u_orders"),
                InlineKeyboardButton(text=t(lang, "btn_check"), callback_data="u_check"),
            ],
            [InlineKeyboardButton(text=t(lang, "btn_lang"), callback_data="u_lang")],
        ]
    )


def build_user_router() -> Router:
    router = Router(name="user_router")

    @router.message(CommandStart())
    async def cmd_start(msg: Message) -> None:
        if msg.from_user:
            db_upsert_user(msg.from_user.id, msg.from_user.username, msg.from_user.first_name, msg.from_user.last_name)
        lang = db_get_user_lang(msg.from_user.id if msg.from_user else None)
        await msg.answer(t(lang, "choose_lang"), reply_markup=lang_keyboard("set_lang"))

    @router.message(Command("lang"))
    async def cmd_lang(msg: Message) -> None:
        lang = db_get_user_lang(msg.from_user.id if msg.from_user else None)
        await msg.answer(t(lang, "choose_lang"), reply_markup=lang_keyboard("set_lang"))

    @router.callback_query(F.data == "u_lang")
    async def cb_u_lang(cb: CallbackQuery) -> None:
        await cb.answer()
        await cb.message.answer(t(db_get_user_lang(cb.from_user.id), "choose_lang"), reply_markup=lang_keyboard("set_lang"))

    @router.callback_query(F.data.regexp(r"^set_lang:(uz|ru|en)$"))
    async def cb_set_lang(cb: CallbackQuery) -> None:
        lang = normalize_lang(cb.data.split(":", 1)[1])
        db_upsert_user(cb.from_user.id, cb.from_user.username, cb.from_user.first_name, cb.from_user.last_name, lang=lang)
        db_set_user_lang(cb.from_user.id, lang)
        await cb.answer()
        await cb.message.answer(t(lang, "lang_saved"))
        await cb.message.answer(
            t(lang, "welcome", name=cb.from_user.first_name or "friend"),
            reply_markup=user_main_keyboard(lang),
        )

    @router.message(Command("app"))
    async def cmd_app(msg: Message) -> None:
        lang = db_get_user_lang(msg.from_user.id if msg.from_user else None)
        await msg.answer(t(lang, "open_app_msg"), reply_markup=InlineKeyboardMarkup(inline_keyboard=[[mini_app_button(lang)]]))

    async def reply_balance(msg: Message, user_id: int) -> None:
        lang = db_get_user_lang(user_id)
        bal = db_get_user_balance(user_id)
        await msg.answer(t(lang, "wallet_balance", uzs=fmt_uzs(bal * UZS_RATE), usd=fmt_usd(bal)))

    @router.message(Command("balance"))
    async def cmd_balance(msg: Message) -> None:
        if msg.from_user:
            await reply_balance(msg, msg.from_user.id)

    @router.callback_query(F.data == "u_balance")
    async def cb_u_balance(cb: CallbackQuery) -> None:
        await cb.answer()
        await reply_balance(cb.message, cb.from_user.id)

    @router.message(Command("topup", "hisobni", "hisobni_toldirish"))
    async def cmd_topup(msg: Message) -> None:
        lang = db_get_user_lang(msg.from_user.id if msg.from_user else None)
        await msg.answer(t(lang, "topup_info"))

    @router.callback_query(F.data == "u_topup")
    async def cb_u_topup(cb: CallbackQuery) -> None:
        await cb.answer()
        await cb.message.answer(t(db_get_user_lang(cb.from_user.id), "topup_info"))

    async def reply_orders(msg: Message, user_id: int) -> None:
        lang = db_get_user_lang(user_id)
        rows = db_get_orders_by_user(user_id, 15)
        if not rows:
            await msg.answer(t(lang, "no_orders"))
            return
        lines = [t(lang, "orders_header")]
        for r in rows:
            lines.append(
                f"#{r['id']} {r.get('sku_name') or r['sku_id']} — {r['status']} — {fmt_uzs(float(r.get('price_usd') or 0) * UZS_RATE)} so'm"
            )
        await msg.answer("\n".join(lines))

    @router.message(Command("orders"))
    async def cmd_orders(msg: Message) -> None:
        if msg.from_user:
            await reply_orders(msg, msg.from_user.id)

    @router.callback_query(F.data == "u_orders")
    async def cb_u_orders(cb: CallbackQuery) -> None:
        await cb.answer()
        await reply_orders(cb.message, cb.from_user.id)

    @router.message(Command("check"))
    async def cmd_check(msg: Message) -> None:
        lang = db_get_user_lang(msg.from_user.id if msg.from_user else None)
        parts = (msg.text or "").split()
        if len(parts) < 2:
            await msg.answer(t(lang, "check_usage"))
            return
        cleaned = clean_username(parts[1])
        await msg.answer(t(lang, "check_checking", username=cleaned))
        res = await verify_telegram_recipient("telegram-stars", cleaned)
        if res["status"] == "valid":
            extra = f"\n{res['extra']}" if res.get("extra") else ""
            await msg.answer(t(lang, "check_valid", username=res["username"], name=res.get("name") or res["username"], extra=extra))
        elif res["status"] == "invalid":
            await msg.answer(t(lang, "check_invalid", username=res.get("username") or cleaned))
        else:
            await msg.answer(t(lang, "check_error", reason=res.get("reason") or "unknown"))

    @router.callback_query(F.data == "u_check")
    async def cb_u_check(cb: CallbackQuery) -> None:
        await cb.answer()
        await cb.message.answer(t(db_get_user_lang(cb.from_user.id), "check_usage"))

    @router.callback_query(F.data == "open_app")
    async def cb_open_app(cb: CallbackQuery) -> None:
        await cb.answer(t(db_get_user_lang(cb.from_user.id), "set_public_url"), show_alert=True)

    async def handle_receipt_media(msg: Message, bot: Bot, media: Any, ext: str = "jpg") -> None:
        if not msg.from_user or media is None:
            return
        lang = db_get_user_lang(msg.from_user.id)
        amount_uzs = parse_amount_from_caption(msg.caption)
        if amount_uzs <= 0:
            await msg.answer(t(lang, "receipt_need_amount"))
            return
        if media.file_size and media.file_size > MAX_RECEIPT_BYTES:
            await msg.answer(t(lang, "receipt_too_big"))
            return

        buf = io.BytesIO()
        photo_bytes: Optional[bytes] = None
        file_path: Optional[str] = None
        try:
            file_info = await bot.get_file(media.file_id)
            await bot.download_file(file_info.file_path, destination=buf)
            photo_bytes = buf.getvalue()
            if len(photo_bytes) > MAX_RECEIPT_BYTES:
                await msg.answer(t(lang, "receipt_too_big"))
                return
            file_path = save_receipt_bytes(msg.from_user.id, photo_bytes, ext=ext)
        except Exception as e:
            print(f"[bot] Failed downloading receipt image: {e}")

        amount_usd = round(amount_uzs / UZS_RATE, 4)
        user_name = f"{msg.from_user.first_name or ''} {msg.from_user.last_name or ''}".strip() or msg.from_user.username or "User"
        db_upsert_user(msg.from_user.id, msg.from_user.username, msg.from_user.first_name, msg.from_user.last_name)
        receipt = db_save_receipt(
            telegram_user_id=msg.from_user.id,
            user_name=user_name,
            amount_uzs=amount_uzs,
            amount_usd=amount_usd,
            file_path=file_path,
            file_id=media.file_id,
        )
        await notify_admins_new_receipt(receipt, photo_bytes=photo_bytes)
        await msg.answer(t(lang, "receipt_received", id=receipt["id"], uzs=fmt_uzs(amount_uzs), usd=fmt_usd(amount_usd)))

    @router.message(F.photo)
    async def on_receipt_photo(msg: Message, bot: Bot) -> None:
        await handle_receipt_media(msg, bot, msg.photo[-1] if msg.photo else None, ext="jpg")

    @router.message(F.document)
    async def on_receipt_document(msg: Message, bot: Bot) -> None:
        doc = msg.document
        mime = (doc.mime_type or "").lower() if doc else ""
        if not mime.startswith("image/") or mime == "image/svg+xml":
            return
        subtype = mime.split("/", 1)[1]
        ext = ALLOWED_IMAGE_EXTS.get(subtype, "jpg")
        await handle_receipt_media(msg, bot, doc, ext=ext)

    return router


# ==============================================================================
# 9. FASTAPI MINI APP SERVER
# ==============================================================================
def validate_init_data(init_data: str) -> Optional[Dict[str, Any]]:
    tokens = [t.strip() for t in (TELEGRAM_BOT_TOKEN, ADMIN_BOT_TOKEN) if t and t.strip()]
    if not tokens or not init_data:
        return None
    raw = init_data.strip().lstrip("#")
    if "tgWebAppData=" in raw:
        outer = dict(parse_qsl(raw, keep_blank_values=True))
        if outer.get("tgWebAppData"):
            raw = outer["tgWebAppData"]
    pairs = parse_qsl(raw, keep_blank_values=True)
    received_hash = None
    filtered: List[Tuple[str, str]] = []
    for k, v in pairs:
        if k == "hash":
            received_hash = v
        else:
            filtered.append((k, v))
    if not received_hash or not re.fullmatch(r"[0-9a-fA-F]+", received_hash):
        return None
    filtered.sort(key=lambda item: item[0])
    check_string = "\n".join(f"{k}={v}" for k, v in filtered)
    matched = False
    for token in dict.fromkeys(tokens):
        secret_key = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
        calc_hash = hmac.new(secret_key, check_string.encode(), hashlib.sha256).hexdigest()
        if hmac.compare_digest(calc_hash, received_hash.lower()):
            matched = True
            break
    if not matched:
        return None
    user_json = dict(filtered).get("user")
    if not user_json:
        return None
    try:
        return json.loads(user_json)
    except Exception:
        return None


def get_request_user(request: Request, body: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
    auth = (request.headers.get("authorization") or "").strip()
    if re.match(r"^tma\s+", auth, re.IGNORECASE):
        init_data = re.sub(r"^tma\s+", "", auth, flags=re.IGNORECASE).strip()
    else:
        init_data = (
            request.headers.get("x-telegram-init-data")
            or request.headers.get("x-tg-init-data")
            or (body.get("initData") if isinstance(body, dict) else None)
            or request.query_params.get("initData")
            or ""
        )
    user = validate_init_data(init_data)
    if user:
        return user
    if not IS_PROD and request.query_params.get("dev_user_id"):
        try:
            uid = int(request.query_params["dev_user_id"])
            if uid > 0:
                return {"id": uid, "first_name": "Dev", "username": "dev"}
        except ValueError:
            return None
    return None


def require_user(request: Request, body: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    u = get_request_user(request, body)
    if not u:
        raise HTTPException(status_code=401, detail="Unauthorized: open via Telegram")
    return u


def require_admin_user(request: Request) -> Dict[str, Any]:
    u = require_user(request)
    if not is_admin(u.get("id")):
        raise HTTPException(status_code=403, detail="Forbidden: admin only")
    return u


app = FastAPI(title="Zenvoria API")

_allowed_origins: List[str] = []
if PUBLIC_URL:
    parsed = urlparse(PUBLIC_URL)
    if parsed.scheme and parsed.netloc:
        _allowed_origins.append(f"{parsed.scheme}://{parsed.netloc}")
app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-Telegram-Init-Data", "X-Tg-Init-Data", "Authorization"],
)


@app.get("/api/health")
async def api_health() -> Dict[str, Any]:
    return {
        "ok": True,
        "time": now_iso(),
        "hasYupayKey": bool(YUPAY_API_KEY),
        "hasBotToken": bool(TELEGRAM_BOT_TOKEN),
        "hasAdminBotToken": bool(ADMIN_BOT_TOKEN),
        "publicUrl": PUBLIC_URL or None,
    }


@app.get("/api/me")
async def api_me() -> Any:
    try:
        return await yupay_me()
    except YuPayError as e:
        return JSONResponse(status_code=e.status, content={"error": str(e), "data": e.data})


@app.get("/api/catalog")
async def api_catalog(q: str = "", category: Optional[str] = None) -> Any:
    try:
        c = await yupay_catalog()
    except YuPayError as e:
        return JSONResponse(status_code=e.status, content={"error": str(e)})
    brands = c.get("brands", [])
    categories = list(dict.fromkeys(b.get("category_slug") for b in brands if b.get("category_slug")))
    if category:
        brands = [b for b in brands if b.get("category_slug") == category]
    ql = q.lower().strip()
    if ql:
        brands = [b for b in brands if ql in f"{b.get('name', '')} {b.get('slug', '')}".lower()]
    compact = [
        {
            "brand_id": b.get("brand_id"),
            "slug": b.get("slug"),
            "name": b.get("name"),
            "region": b.get("region"),
            "category_slug": b.get("category_slug"),
            "category_name": b.get("category_name"),
            "logo_url": b.get("logo_url"),
            "hero_image_url": b.get("hero_image_url"),
            "product_count": len(b.get("products", [])),
        }
        for b in brands
    ]
    return {"categories": categories, "brands": compact, "total": len(compact)}


@app.get("/api/brand/{slug}")
async def api_brand(slug: str) -> Any:
    try:
        c = await yupay_catalog()
    except YuPayError as e:
        return JSONResponse(status_code=e.status, content={"error": str(e)})
    brand = next((b for b in c.get("brands", []) if b.get("slug") == slug), None)
    if not brand:
        raise HTTPException(status_code=404, detail="Brand not found")
    overrides = db_get_price_overrides_map()
    return {
        **brand,
        "products": [
            {
                **p,
                "skus": [
                    {**apply_override(s, overrides.get(s["sku_id"])), "has_override": s["sku_id"] in overrides}
                    for s in p.get("skus", [])
                ],
            }
            for p in brand.get("products", [])
        ],
    }


@app.post("/api/validate")
async def api_validate(request: Request) -> Any:
    body = await request.json()
    brand = body.get("brand")
    if not brand or not isinstance(brand, str):
        raise HTTPException(status_code=400, detail="brand required")
    if is_telegram_brand(brand):
        target = body.get("username") or body.get("player_id")
        if not target:
            raise HTTPException(status_code=400, detail="username required")
        return await verify_telegram_recipient(brand, target)
    payload: Dict[str, Any] = {"brand": brand}
    for k in ("player_id", "server_id", "username"):
        if body.get(k):
            payload[k] = str(body[k]).strip()
    try:
        return await yupay_validate_player(payload)
    except YuPayError as e:
        return JSONResponse(status_code=e.status, content={"error": str(e), "data": e.data})


@app.post("/api/order")
async def api_create_order(request: Request) -> Any:
    body = await request.json()
    user = require_user(request, body)
    merchant_order_id = f"ZV-{user['id']}-{int(time.time() * 1000)}-{secrets.token_hex(3)}"
    payload: Dict[str, Any] = {
        "merchant_order_id": merchant_order_id,
        "sku_id": body.get("sku_id"),
        "expected_price": body.get("expected_price"),
        "fulfillment_data": body.get("fulfillment_data") or {},
    }
    if body.get("quantity") is not None:
        payload["quantity"] = body["quantity"]
    if body.get("amount_usd") is not None:
        payload["amount_usd"] = body["amount_usd"]
    try:
        r = await yupay_create_order(payload)
    except YuPayError as e:
        return JSONResponse(status_code=e.status, content={"error": str(e), "data": e.data})
    db_upsert_user(user["id"], user.get("username"), user.get("first_name"), user.get("last_name"))
    db_save_order(
        {
            "telegram_user_id": user["id"],
            "merchant_order_id": r["merchant_order_id"],
            "order_id": r.get("order_id"),
            "sku_id": r.get("sku_id"),
            "brand_slug": body.get("brand_slug"),
            "product_name": body.get("product_name"),
            "sku_name": body.get("sku_name"),
            "price_usd": r.get("price_usd"),
            "status": r.get("status"),
        }
    )
    return r


@app.get("/api/order/{order_id}")
async def api_get_order(order_id: str, request: Request) -> Any:
    user = require_user(request)
    local = db_get_order_by_merchant_id(order_id)
    if local and int(local["telegram_user_id"]) != int(user["id"]) and not is_admin(user["id"]):
        raise HTTPException(status_code=403, detail="Forbidden")
    try:
        r = await yupay_get_order(order_id)
    except YuPayError as e:
        return JSONResponse(status_code=e.status, content={"error": str(e), "data": e.data})
    if local and isinstance(r, dict):
        db_update_order(
            order_id,
            r.get("status"),
            r.get("failure_reason"),
            json.dumps(r["delivery"]) if r.get("delivery") else None,
        )
    return r


@app.get("/api/orders")
async def api_orders(request: Request) -> Any:
    user = require_user(request)
    rows = db_get_orders_by_user(user["id"], 50)
    for r in rows:
        r["delivery"] = json.loads(r["delivery_json"]) if r.get("delivery_json") else None
    return rows


@app.post("/api/topup/receipt")
async def api_topup_receipt(request: Request) -> Any:
    body = await request.json()
    user = require_user(request, body)
    try:
        amount_uzs = float(body.get("amount"))
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="valid positive amount required")
    if amount_uzs <= 0:
        raise HTTPException(status_code=400, detail="valid positive amount required")
    raw_img = body.get("image_base64")
    if not isinstance(raw_img, str) or not raw_img:
        raise HTTPException(status_code=400, detail="image required")
    raw = raw_img.strip()
    m = DATA_URL_IMAGE_RE.match(raw)
    ext = "jpg"
    if m:
        subtype = m.group(1).lower()
        if subtype not in ALLOWED_IMAGE_EXTS:
            raise HTTPException(status_code=400, detail="unsupported image format")
        ext = ALLOWED_IMAGE_EXTS[subtype]
        raw = raw[m.end():]
    b64 = re.sub(r"\s+", "", raw)
    try:
        photo_bytes = base64.b64decode(b64, validate=False)
    except Exception:
        raise HTTPException(status_code=400, detail="invalid image data")
    if not photo_bytes or len(photo_bytes) > MAX_RECEIPT_BYTES:
        raise HTTPException(status_code=400, detail="image must be under 5MB")

    file_path = save_receipt_bytes(user["id"], photo_bytes, ext=ext)
    if not file_path:
        raise HTTPException(status_code=400, detail="invalid file path")

    amount_usd = round(amount_uzs / UZS_RATE, 4)
    user_name = f"{user.get('first_name') or ''} {user.get('last_name') or ''}".strip() or user.get("username") or "User"
    db_upsert_user(user["id"], user.get("username"), user.get("first_name"), user.get("last_name"))
    receipt = db_save_receipt(user["id"], user_name, amount_uzs, amount_usd, file_path=file_path)
    delivered = await notify_admins_new_receipt(receipt, photo_bytes=photo_bytes)
    return {"ok": True, "id": receipt["id"], "notified": delivered}


@app.get("/api/balance")
async def api_balance(request: Request) -> Any:
    user = require_user(request)
    return {"balance_usd": db_get_user_balance(user["id"])}


@app.get("/api/user/lang")
async def api_get_lang(request: Request) -> Any:
    user = require_user(request)
    return {"lang": db_get_user_lang(user["id"])}


@app.post("/api/user/lang")
async def api_set_lang(request: Request) -> Any:
    body = await request.json()
    user = require_user(request, body)
    lang = normalize_lang(body.get("lang"))
    db_upsert_user(user["id"], user.get("username"), user.get("first_name"), user.get("last_name"), lang=lang)
    db_set_user_lang(user["id"], lang)
    return {"ok": True, "lang": lang}


# ---- Admin Endpoints ----
@app.get("/api/admin/check")
async def api_admin_check(request: Request) -> Any:
    u = get_request_user(request)
    return {"is_admin": bool(u and is_admin(u.get("id")))}


@app.get("/api/admin/stats")
async def api_admin_stats(request: Request) -> Any:
    require_admin_user(request)
    return {
        "users": db_count_users(),
        "orders": db_count_orders(),
        "pending_receipts": db_count_pending_receipts(),
        "revenue_usd": db_revenue_usd(),
        "by_status": db_orders_by_status(),
    }


@app.get("/api/admin/users")
async def api_admin_users(request: Request) -> Any:
    require_admin_user(request)
    return db_get_all_users(100)


@app.get("/api/admin/orders")
async def api_admin_orders(request: Request) -> Any:
    require_admin_user(request)
    rows = db_get_all_orders(100)
    for r in rows:
        r["delivery"] = json.loads(r["delivery_json"]) if r.get("delivery_json") else None
    return rows


@app.post("/api/admin/order/{order_id}/refresh")
async def api_admin_order_refresh(order_id: str, request: Request) -> Any:
    require_admin_user(request)
    try:
        r = await yupay_get_order(order_id)
    except YuPayError as e:
        return JSONResponse(status_code=e.status, content={"error": str(e), "data": e.data})
    local = db_get_order_by_merchant_id(order_id)
    if local and isinstance(r, dict):
        db_update_order(
            order_id,
            r.get("status"),
            r.get("failure_reason"),
            json.dumps(r["delivery"]) if r.get("delivery") else None,
        )
    return r


@app.get("/api/admin/products")
async def api_admin_products(request: Request) -> Any:
    require_admin_user(request)
    try:
        c = await yupay_catalog()
    except YuPayError as e:
        return JSONResponse(status_code=e.status, content={"error": str(e)})
    overrides = db_get_price_overrides_map()
    out: List[Dict[str, Any]] = []
    for b in c.get("brands", []):
        for p in b.get("products", []):
            for s in p.get("skus", []):
                ov = overrides.get(s["sku_id"])
                eff = apply_override(s, ov)
                out.append(
                    {
                        "brand_slug": b.get("slug"),
                        "brand_name": b.get("name"),
                        "product_name": p.get("name"),
                        "product_kind": p.get("kind"),
                        "sku_id": s.get("sku_id"),
                        "sku_name": s.get("name"),
                        "sku_kind": s.get("kind"),
                        "price_usd": eff.get("price_usd"),
                        "unit_price_usd": eff.get("unit_price_usd"),
                        "retail_price_usd": s.get("retail_price_usd"),
                        "has_override": bool(ov),
                    }
                )
    return out


@app.post("/api/admin/product/price")
async def api_admin_set_price(request: Request) -> Any:
    require_admin_user(request)
    body = await request.json()
    sku_id = body.get("sku_id")
    if not sku_id:
        raise HTTPException(status_code=400, detail="sku_id required")
    db_set_price_override(sku_id, body.get("price_usd"), body.get("unit_price_usd"))
    return {"ok": True}


@app.delete("/api/admin/product/price/{sku_id}")
async def api_admin_del_price(sku_id: str, request: Request) -> Any:
    require_admin_user(request)
    db_delete_price_override(sku_id)
    return {"ok": True}


@app.post("/api/admin/balance/add")
async def api_admin_add_balance(request: Request) -> Any:
    require_admin_user(request)
    body = await request.json()
    tid = body.get("telegram_id")
    amt = body.get("amount")
    if tid is None or amt is None:
        raise HTTPException(status_code=400, detail="telegram_id and amount required")
    try:
        tid_i = int(tid)
        amt_f = float(amt)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="invalid amount")
    return {"telegram_id": tid_i, "balance_usd": db_add_user_balance(tid_i, amt_f)}


@app.get("/api/admin/balance/{telegram_id}")
async def api_admin_get_balance(telegram_id: int, request: Request) -> Any:
    require_admin_user(request)
    return {"telegram_id": telegram_id, "balance_usd": db_get_user_balance(telegram_id)}


# Serve Mini App static files (if public/ exists)
if PUBLIC_DIR.exists():
    for sub in ("css", "js"):
        sub_dir = PUBLIC_DIR / sub
        if sub_dir.exists():
            app.mount(f"/{sub}", StaticFiles(directory=str(sub_dir)), name=sub)

    @app.get("/")
    async def serve_index() -> FileResponse:
        return FileResponse(str(PUBLIC_DIR / "index.html"))

    @app.get("/{full_path:path}")
    async def spa_fallback(full_path: str) -> Any:
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found")
        candidate = (PUBLIC_DIR / full_path).resolve()
        if str(candidate).startswith(str(PUBLIC_DIR.resolve()) + os.sep) and candidate.is_file():
            return FileResponse(str(candidate))
        return FileResponse(str(PUBLIC_DIR / "index.html"))


# ==============================================================================
# 10. ENTRYPOINT (FASTAPI + USER BOT + ADMIN BOT)
# ==============================================================================
async def run_web_server() -> None:
    config = uvicorn.Config(app, host="0.0.0.0", port=PORT, log_level="info")
    server = uvicorn.Server(config)
    await server.serve()


async def main() -> None:
    global user_bot, admin_bot
    init_db()

    tasks: List[asyncio.Task[Any]] = [asyncio.create_task(run_web_server())]

    if TELEGRAM_BOT_TOKEN:
        user_bot = Bot(token=TELEGRAM_BOT_TOKEN)
        dp_user = Dispatcher()
        dp_user.include_router(build_user_router())

        dedicated_admin = bool(ADMIN_BOT_TOKEN and ADMIN_BOT_TOKEN != TELEGRAM_BOT_TOKEN)
        if not dedicated_admin:
            dp_user.include_router(build_admin_router(is_dedicated=False))

        if PUBLIC_URL.startswith("https://"):
            try:
                await user_bot.set_chat_menu_button(
                    menu_button=MenuButtonWebApp(text="Open Zenvoria", web_app=WebAppInfo(url=PUBLIC_URL))
                )
            except Exception as e:
                print(f"[bot] Menu button error: {e}")

        print("[bot] Starting User Bot polling...")
        tasks.append(asyncio.create_task(dp_user.start_polling(user_bot)))
    else:
        print("[bot] TELEGRAM_BOT_TOKEN not set — User Bot polling disabled.")

    if ADMIN_BOT_TOKEN and ADMIN_BOT_TOKEN != TELEGRAM_BOT_TOKEN:
        admin_bot = Bot(token=ADMIN_BOT_TOKEN)
        dp_admin = Dispatcher()
        dp_admin.include_router(build_admin_router(is_dedicated=True))
        print("[adminBot] Starting dedicated Admin Bot polling...")
        tasks.append(asyncio.create_task(dp_admin.start_polling(admin_bot)))

    try:
        await asyncio.gather(*tasks)
    finally:
        if user_bot is not None:
            await user_bot.session.close()
        if admin_bot is not None:
            await admin_bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
