"""
Zenvoria — Single-file Python Edition (FastAPI Mini App API + User Bot + Admin Bot)

Requirements (same as python/requirements.txt):
  pip install -r requirements.txt

Environment variables (.env):
  TELEGRAM_BOT_TOKEN=   # Main user bot token (required to start user bot)
  ADMIN_BOT_TOKEN=      # Optional separate admin bot token (falls back to main bot if empty)
  ADMIN_TELEGRAM_IDS=   # Comma-separated Telegram admin user IDs (e.g. 5494002744)
  MONGODB_URI=          # Optional MongoDB Atlas URI (falls back to local SQLite data.db if empty)
  MONGODB_DB=           # Optional MongoDB database name (default: extracted from URI or "zenvoria")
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
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qsl, quote, urlparse

import httpx
import uvicorn
from aiogram import Bot, Dispatcher, F, Router
from aiogram.exceptions import TelegramConflictError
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
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

try:
    from pymongo import ASCENDING, DESCENDING, MongoClient
    from pymongo.errors import DuplicateKeyError
except ImportError:
    MongoClient = None  # type: ignore[assignment]
    ASCENDING = 1  # type: ignore[assignment]
    DESCENDING = -1  # type: ignore[assignment]
    DuplicateKeyError = Exception  # type: ignore[assignment,misc]

# ==============================================================================
# 1. CONFIG
# ==============================================================================
BASE_DIR = Path(__file__).resolve().parent
for _env_path in (BASE_DIR / ".env", BASE_DIR.parent / ".env"):
    if _env_path.exists():
        load_dotenv(_env_path, override=False)
load_dotenv(override=False)

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
ADMIN_BOT_TOKEN = os.getenv("ADMIN_BOT_TOKEN", "").strip()
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "").strip()
YUPAY_BASE_URL = os.getenv("YUPAY_BASE_URL", "https://api.yupay.uz").rstrip("/")
YUPAY_API_KEY = os.getenv("YUPAY_API_KEY", "").strip()
PUBLIC_URL = os.getenv("PUBLIC_URL", "").rstrip("/")
MONGODB_URI = os.getenv("MONGODB_URI", "").strip()
MONGODB_DB = os.getenv("MONGODB_DB", "").strip()
PORT = int(os.getenv("PORT", "3000"))
IS_PROD = os.getenv("NODE_ENV", "").lower() == "production"

UZS_RATE = 12800
MAX_RECEIPT_BYTES = 5 * 1024 * 1024
CATALOG_TTL = 600  # 10 minutes
TOPUP_CARD = os.getenv("TOPUP_CARD", "9860 1701 3016 2846")
TOPUP_NAME = os.getenv("TOPUP_NAME", "Azizjon Ravshanov")
TOPUP_PRESETS_UZS = (25000, 50000, 100000, 250000)

DB_PATH = BASE_DIR / "data.db"
UPLOADS_DIR = (BASE_DIR / "uploads").resolve()
CATALOG_FILE = (BASE_DIR / "catalog.json") if (BASE_DIR / "catalog.json").exists() else (BASE_DIR.parent / "catalog.json")
PUBLIC_DIR = (BASE_DIR / "public") if (BASE_DIR / "public").exists() else (BASE_DIR.parent / "public")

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
        "topup_choose": "💳 Hisobni to'ldirish usulini tanlang:",
        "topup_btn_card": "🏧 Bankomatdan to'ldirish",
        "topup_btn_admin": "👨‍💼 Admin orqali to'ldirish",
        "topup_btn_contact_admin": "💬 Admin bilan bog'lanish",
        "topup_btn_custom_amt": "✍️ Boshqa summa kiritish",
        "topup_btn_back": "⬅️ Orqaga",
        "topup_admin_info": (
            "👨‍💼 Admin orqali hisobni to'ldirish:\n\n"
            "Kerakli summani tanlang yoki o'zingiz kiriting — so'rovingiz darhol adminga yuboriladi.\n\n"
            "Sizning Telegram ID: {user_id}"
        ),
        "topup_admin_enter_amount": (
            "✍️ To'ldirmoqchi bo'lgan summani so'mda kiriting (masalan: 50000).\n"
            "Bekor qilish uchun /cancel yozing."
        ),
        "topup_admin_invalid_amount": "⚠️ Noto'g'ri summa. Kamida 1 000 so'm kiriting (masalan: 50000).",
        "topup_admin_req_sent": (
            "✅ Admin orqali to'ldirish so'rovingiz yuborildi (#{id})!\n"
            "Summa: {uzs} so'm (~${usd})\n"
            "Telegram ID: {user_id}\n\n"
            "Admin tasdiqlagach balansingiz to'ldiriladi va sizga xabar keladi."
        ),
        "topup_admin_cancelled": "Bekor qilindi.",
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
        "admin_btn_msg_user": "💬 Foydalanuvchiga yozish",
        "admin_receipt_caption": (
            "🧾 Yangi to'lov cheki #{id}\n"
            "👤 Foydalanuvchi: {user_name} ({user_id})\n"
            "💵 Summa: {uzs} so'm (~${usd})"
        ),
        "admin_topup_req_caption": (
            "👨‍💼 Admin orqali to'ldirish so'rovi #{id}\n"
            "👤 Foydalanuvchi: {user_name} {user_handle}\n"
            "🆔 ID: {user_id}\n"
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
        "admin_chat_msg": (
            "💬 Online chat — yangi xabar (#{id})\n"
            "👤 Foydalanuvchi: {user_name} {user_handle}\n"
            "🆔 ID: {user_id}\n\n"
            "✉️ {text}"
        ),
        "admin_btn_reply": "↩️ Javob berish",
        "admin_chat_reply_prompt": (
            "✍️ Foydalanuvchi {user_id} ga javob matnini yozing.\n"
            "Bekor qilish uchun /cancel yuboring."
        ),
        "admin_chat_reply_sent": "✅ Javob foydalanuvchiga yuborildi ({user_id}).",
        "admin_chat_reply_failed": (
            "⚠️ Javob chatda saqlandi, lekin Telegram bot orqali yuborib bo'lmadi ({user_id})."
        ),
        "admin_chat_reply_prefix": "💬 Operator javobi:\n\n{text}",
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
        "topup_choose": "💳 Выберите способ пополнения баланса:",
        "topup_btn_card": "🏧 Пополнить через банкомат",
        "topup_btn_admin": "👨‍💼 Пополнить через админа",
        "topup_btn_contact_admin": "💬 Написать админу",
        "topup_btn_custom_amt": "✍️ Другая сумма",
        "topup_btn_back": "⬅️ Назад",
        "topup_admin_info": (
            "👨‍💼 Пополнение через администратора:\n\n"
            "Выберите нужную сумму или введите свою — запрос сразу отправится админу.\n\n"
            "Ваш Telegram ID: {user_id}"
        ),
        "topup_admin_enter_amount": (
            "✍️ Введите сумму пополнения в сумах (например: 50000).\n"
            "Для отмены отправьте /cancel."
        ),
        "topup_admin_invalid_amount": "⚠️ Некорректная сумма. Введите не менее 1 000 сум (например: 50000).",
        "topup_admin_req_sent": (
            "✅ Запрос на пополнение через админа отправлен (#{id})!\n"
            "Сумма: {uzs} сум (~${usd})\n"
            "Telegram ID: {user_id}\n\n"
            "После подтверждения админом баланс обновится и придёт уведомление."
        ),
        "topup_admin_cancelled": "Отменено.",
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
        "admin_btn_msg_user": "💬 Написать пользователю",
        "admin_receipt_caption": (
            "🧾 Новый чек оплаты #{id}\n"
            "👤 Пользователь: {user_name} ({user_id})\n"
            "💵 Сумма: {uzs} сум (~${usd})"
        ),
        "admin_topup_req_caption": (
            "👨‍💼 Запрос на пополнение через админа #{id}\n"
            "👤 Пользователь: {user_name} {user_handle}\n"
            "🆔 ID: {user_id}\n"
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
        "admin_chat_msg": (
            "💬 Онлайн-чат — новое сообщение (#{id})\n"
            "👤 Пользователь: {user_name} {user_handle}\n"
            "🆔 ID: {user_id}\n\n"
            "✉️ {text}"
        ),
        "admin_btn_reply": "↩️ Ответить",
        "admin_chat_reply_prompt": (
            "✍️ Введите текст ответа для пользователя {user_id}.\n"
            "Для отмены отправьте /cancel."
        ),
        "admin_chat_reply_sent": "✅ Ответ отправлен пользователю ({user_id}).",
        "admin_chat_reply_failed": (
            "⚠️ Ответ сохранён в чате, но не удалось доставить через Telegram-бот ({user_id})."
        ),
        "admin_chat_reply_prefix": "💬 Ответ оператора:\n\n{text}",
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
        "topup_choose": "💳 Choose a top-up method:",
        "topup_btn_card": "🏧 Top up via ATM",
        "topup_btn_admin": "👨‍💼 Top up via admin",
        "topup_btn_contact_admin": "💬 Contact admin",
        "topup_btn_custom_amt": "✍️ Enter custom amount",
        "topup_btn_back": "⬅️ Back",
        "topup_admin_info": (
            "👨‍💼 Top up via admin:\n\n"
            "Select an amount or enter your own — your request will be sent to the admin right away.\n\n"
            "Your Telegram ID: {user_id}"
        ),
        "topup_admin_enter_amount": (
            "✍️ Enter the amount in UZS (e.g. 50000).\n"
            "Send /cancel to cancel."
        ),
        "topup_admin_invalid_amount": "⚠️ Invalid amount. Enter at least 1,000 UZS (e.g. 50000).",
        "topup_admin_req_sent": (
            "✅ Your admin top-up request was sent (#{id})!\n"
            "Amount: {uzs} so'm (~${usd})\n"
            "Telegram ID: {user_id}\n\n"
            "Your balance will be credited once the admin approves it."
        ),
        "topup_admin_cancelled": "Cancelled.",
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
        "admin_btn_msg_user": "💬 Message user",
        "admin_receipt_caption": (
            "🧾 New top-up receipt #{id}\n"
            "👤 User: {user_name} ({user_id})\n"
            "💵 Amount: {uzs} so'm (~${usd})"
        ),
        "admin_topup_req_caption": (
            "👨‍💼 Admin top-up request #{id}\n"
            "👤 User: {user_name} {user_handle}\n"
            "🆔 ID: {user_id}\n"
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
        "admin_chat_msg": (
            "💬 Online chat — new message (#{id})\n"
            "👤 User: {user_name} {user_handle}\n"
            "🆔 ID: {user_id}\n\n"
            "✉️ {text}"
        ),
        "admin_btn_reply": "↩️ Reply",
        "admin_chat_reply_prompt": (
            "✍️ Type your reply for user {user_id}.\n"
            "Send /cancel to cancel."
        ),
        "admin_chat_reply_sent": "✅ Reply sent to user ({user_id}).",
        "admin_chat_reply_failed": (
            "⚠️ Reply saved in chat, but failed to deliver via Telegram bot ({user_id})."
        ),
        "admin_chat_reply_prefix": "💬 Operator reply:\n\n{text}",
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
# 3. DATABASE (MongoDB Atlas via MONGODB_URI, with SQLite fallback)
# ==============================================================================
_mongo_client: Any = None
_mongo_db: Any = None
_mongo_ready: bool = False


def _extract_mongo_db_name(uri: str) -> str:
    try:
        cleaned = (uri or "").strip()
        after_proto = cleaned.split("://", 1)[1] if "://" in cleaned else ""
        slash_idx = after_proto.find("/")
        if slash_idx == -1:
            return MONGODB_DB or "zenvoria"
        path_part = after_proto[slash_idx + 1 :].split("?", 1)[0].strip()
        return path_part or MONGODB_DB or "zenvoria"
    except Exception:
        return MONGODB_DB or "zenvoria"


def _strip_mongo_id(doc: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not doc:
        return None
    out = dict(doc)
    out.pop("_id", None)
    return out


def is_mongo_connected() -> bool:
    return bool(_mongo_ready and _mongo_db is not None)


def close_mongo() -> None:
    global _mongo_client, _mongo_db, _mongo_ready
    if _mongo_client is not None:
        try:
            _mongo_client.close()
        except Exception:
            pass
    _mongo_client = None
    _mongo_db = None
    _mongo_ready = False


def _normalize_mongo_uri(raw: str) -> str:
    uri = (raw or "").strip()
    if (uri.startswith('"') and uri.endswith('"')) or (uri.startswith("'") and uri.endswith("'")):
        uri = uri[1:-1].strip()
    return uri


def _sanitize_mongo_err(err: Any) -> str:
    msg = re.sub(r"mongodb(\+srv)?://[^\s'\"]+", "[URI]", str(err or "unknown"), flags=re.IGNORECASE)
    msg = re.sub(r"://[^@\s]+@", "://[REDACTED]@", msg)
    return msg[:200]


def _init_mongo() -> bool:
    global _mongo_client, _mongo_db, _mongo_ready
    uri = _normalize_mongo_uri(MONGODB_URI)
    if not uri:
        print("[db] MONGODB_URI not set — using local SQLite data.db.")
        return False
    if not (uri.startswith("mongodb://") or uri.startswith("mongodb+srv://")):
        print("[db] MONGODB_URI must start with mongodb:// or mongodb+srv:// — using local SQLite data.db.")
        return False
    if MongoClient is None:
        print("[db] pymongo not installed — using local SQLite data.db.")
        return False
    if _mongo_ready:
        return True
    try:
        client = MongoClient(uri, serverSelectionTimeoutMS=10000)
        client.admin.command("ping")
        db_name = _extract_mongo_db_name(uri)
        mdb = client[db_name]
        mdb["users"].create_index([("telegram_id", ASCENDING)], unique=True)
        mdb["orders"].create_index([("merchant_order_id", ASCENDING)], unique=True)
        mdb["orders"].create_index([("telegram_user_id", ASCENDING), ("id", DESCENDING)])
        mdb["price_overrides"].create_index([("sku_id", ASCENDING)], unique=True)
        mdb["topup_receipts"].create_index([("id", ASCENDING)], unique=True)
        mdb["topup_receipts"].create_index([("status", ASCENDING), ("id", DESCENDING)])
        mdb["chat_messages"].create_index([("id", ASCENDING)], unique=True)
        mdb["chat_messages"].create_index([("telegram_user_id", ASCENDING), ("id", ASCENDING)])
        _mongo_client = client
        _mongo_db = mdb
        _mongo_ready = True
        print(
            f"[db] Connected to MongoDB ({db_name}) — "
            f"{mdb['users'].count_documents({})} users, "
            f"{mdb['orders'].count_documents({})} orders, "
            f"{mdb['topup_receipts'].count_documents({})} receipts."
        )
        return True
    except Exception as e:
        safe_msg = _sanitize_mongo_err(e)
        if re.search(r"alert number 80|tlsv1 alert internal error", safe_msg, re.IGNORECASE):
            print("[db] MongoDB Atlas rejected TLS handshake (SSL alert 80). Add 0.0.0.0/0 in Atlas Network Access.")
        else:
            print(f"[db] MongoDB connection failed — falling back to SQLite data.db: {safe_msg}")
        close_mongo()
        return False


def _mongo_next_id(collection_name: str) -> int:
    last = _mongo_db[collection_name].find_one({}, {"id": 1}, sort=[("id", DESCENDING)])
    try:
        return int(last["id"]) + 1 if last and last.get("id") is not None else 1
    except Exception:
        return 1


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    if _init_mongo():
        return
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
            CREATE TABLE IF NOT EXISTS chat_messages (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              telegram_user_id INTEGER,
              user_name TEXT,
              username TEXT,
              direction TEXT DEFAULT 'user',
              text TEXT,
              admin_id INTEGER,
              created_at TEXT DEFAULT (datetime('now'))
            );
            CREATE INDEX IF NOT EXISTS idx_chat_user ON chat_messages(telegram_user_id, id);
            CREATE TABLE IF NOT EXISTS promocodes (
              code TEXT PRIMARY KEY,
              discount_percent INTEGER NOT NULL,
              expires_at TEXT NOT NULL,
              max_uses INTEGER DEFAULT 0,
              used_count INTEGER DEFAULT 0,
              active INTEGER DEFAULT 1,
              created_by INTEGER,
              created_at TEXT DEFAULT (datetime('now')),
              updated_at TEXT DEFAULT (datetime('now'))
            );
            CREATE TABLE IF NOT EXISTS settings (
              key TEXT PRIMARY KEY,
              value_json TEXT
            );
            CREATE TABLE IF NOT EXISTS reviews (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              telegram_user_id INTEGER,
              user_name TEXT,
              username TEXT,
              rating INTEGER DEFAULT 5,
              text TEXT,
              order_id TEXT,
              source TEXT DEFAULT 'app',
              created_at TEXT DEFAULT (datetime('now'))
            );
            CREATE INDEX IF NOT EXISTS idx_reviews_created ON reviews(created_at DESC);
            """
        )
        # Migrations for older databases
        for alter in (
            "ALTER TABLE users ADD COLUMN balance_usd REAL DEFAULT 0",
            "ALTER TABLE users ADD COLUMN lang TEXT DEFAULT 'uz'",
            "ALTER TABLE orders ADD COLUMN final_price_uzs INTEGER",
            "ALTER TABLE orders ADD COLUMN notified_done INTEGER DEFAULT 0",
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
    tid = int(telegram_id)
    if is_mongo_connected():
        patch: Dict[str, Any] = {}
        set_on_insert: Dict[str, Any] = {"balance_usd": 0.0, "created_at": now_iso()}
        if username is not None:
            patch["username"] = str(username)
        else:
            set_on_insert["username"] = None
        if first_name is not None:
            patch["first_name"] = str(first_name)
        else:
            set_on_insert["first_name"] = None
        if last_name is not None:
            patch["last_name"] = str(last_name)
        else:
            set_on_insert["last_name"] = None
        if lang:
            patch["lang"] = normalize_lang(lang)
        else:
            set_on_insert["lang"] = DEFAULT_LANG
        update: Dict[str, Any] = {"$setOnInsert": set_on_insert}
        if patch:
            update["$set"] = patch
        _mongo_db["users"].update_one({"telegram_id": tid}, update, upsert=True)
        return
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
                (tid, username, first_name, last_name, normalize_lang(lang)),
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
                (tid, username, first_name, last_name),
            )


def db_get_user_lang(telegram_id: Optional[int]) -> str:
    if telegram_id is None:
        return DEFAULT_LANG
    tid = int(telegram_id)
    if is_mongo_connected():
        doc = _mongo_db["users"].find_one({"telegram_id": tid}, {"lang": 1})
        return normalize_lang(doc.get("lang")) if doc else DEFAULT_LANG
    with get_conn() as conn:
        row = conn.execute("SELECT lang FROM users WHERE telegram_id = ?", (tid,)).fetchone()
    return normalize_lang(row["lang"]) if row else DEFAULT_LANG


def db_set_user_lang(telegram_id: int, lang: str) -> str:
    tid = int(telegram_id)
    code = normalize_lang(lang)
    if is_mongo_connected():
        _mongo_db["users"].update_one(
            {"telegram_id": tid},
            {
                "$set": {"lang": code},
                "$setOnInsert": {
                    "username": None,
                    "first_name": None,
                    "last_name": None,
                    "balance_usd": 0.0,
                    "created_at": now_iso(),
                },
            },
            upsert=True,
        )
        return code
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO users (telegram_id, lang) VALUES (?, ?)
            ON CONFLICT(telegram_id) DO UPDATE SET lang = excluded.lang
            """,
            (tid, code),
        )
    return code


def db_get_user_balance(telegram_id: int) -> float:
    tid = int(telegram_id)
    if is_mongo_connected():
        doc = _mongo_db["users"].find_one({"telegram_id": tid}, {"balance_usd": 1})
        return float(doc.get("balance_usd") or 0.0) if doc else 0.0
    with get_conn() as conn:
        row = conn.execute("SELECT balance_usd FROM users WHERE telegram_id = ?", (tid,)).fetchone()
    return float(row["balance_usd"] or 0.0) if row else 0.0


def db_add_user_balance(telegram_id: int, amount_usd: float) -> float:
    tid = int(telegram_id)
    delta = float(amount_usd)
    if is_mongo_connected():
        _mongo_db["users"].update_one(
            {"telegram_id": tid},
            {
                "$inc": {"balance_usd": delta},
                "$setOnInsert": {
                    "username": None,
                    "first_name": None,
                    "last_name": None,
                    "lang": DEFAULT_LANG,
                    "created_at": now_iso(),
                },
            },
            upsert=True,
        )
        bal = round(db_get_user_balance(tid), 6)
        _mongo_db["users"].update_one({"telegram_id": tid}, {"$set": {"balance_usd": bal}})
        return bal
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO users (telegram_id, balance_usd) VALUES (?, ?)
            ON CONFLICT(telegram_id) DO UPDATE SET balance_usd = ROUND(COALESCE(balance_usd, 0) + ?, 6)
            """,
            (tid, delta, delta),
        )
    return db_get_user_balance(tid)


def db_get_all_users(limit: int = 100) -> List[Dict[str, Any]]:
    lim = max(1, min(10000, int(limit)))
    if is_mongo_connected():
        docs = _mongo_db["users"].find({}, {"_id": 0}).sort("created_at", DESCENDING).limit(lim)
        return [dict(d) for d in docs]
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM users ORDER BY created_at DESC LIMIT ?", (lim,)).fetchall()
    return [dict(r) for r in rows]


def db_count_users() -> int:
    if is_mongo_connected():
        return int(_mongo_db["users"].count_documents({}))
    with get_conn() as conn:
        return int(conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"])


def db_save_order(order: Dict[str, Any]) -> None:
    if is_mongo_connected():
        ts = now_iso()
        mid = str(order["merchant_order_id"])
        doc = {
            "id": _mongo_next_id("orders"),
            "telegram_user_id": int(order["telegram_user_id"]),
            "merchant_order_id": mid,
            "order_id": None if order.get("order_id") is None else str(order["order_id"]),
            "sku_id": str(order["sku_id"]),
            "brand_slug": None if order.get("brand_slug") is None else str(order["brand_slug"]),
            "product_name": None if order.get("product_name") is None else str(order["product_name"]),
            "sku_name": None if order.get("sku_name") is None else str(order["sku_name"]),
            "price_usd": None if order.get("price_usd") is None else str(order["price_usd"]),
            "final_price_uzs": int(order["final_price_uzs"]) if order.get("final_price_uzs") is not None else None,
            "notified_done": bool(order.get("notified_done", False)),
            "status": str(order.get("status") or "paid"),
            "failure_reason": None if order.get("failure_reason") is None else str(order["failure_reason"]),
            "delivery_json": None if order.get("delivery_json") is None else str(order["delivery_json"]),
            "created_at": ts,
            "updated_at": ts,
        }
        _mongo_db["orders"].update_one({"merchant_order_id": mid}, {"$set": doc}, upsert=True)
        return
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO orders (
              telegram_user_id, merchant_order_id, order_id, sku_id, brand_slug,
              product_name, sku_name, price_usd, final_price_uzs, notified_done, status, failure_reason, delivery_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
                int(order["final_price_uzs"]) if order.get("final_price_uzs") is not None else None,
                1 if order.get("notified_done") else 0,
                order.get("status") or "paid",
                order.get("failure_reason"),
                order.get("delivery_json"),
            ),
        )


def db_update_order(merchant_order_id: str, status: Optional[str], failure_reason: Optional[str], delivery_json: Optional[str]) -> None:
    mid = str(merchant_order_id)
    if is_mongo_connected():
        _mongo_db["orders"].update_one(
            {"merchant_order_id": mid},
            {
                "$set": {
                    "status": status,
                    "failure_reason": failure_reason,
                    "delivery_json": delivery_json,
                    "updated_at": now_iso(),
                }
            },
        )
        return
    with get_conn() as conn:
        conn.execute(
            """
            UPDATE orders
            SET status = ?, failure_reason = ?, delivery_json = ?, updated_at = datetime('now')
            WHERE merchant_order_id = ?
            """,
            (status, failure_reason, delivery_json, mid),
        )


def db_get_order_by_merchant_id(merchant_order_id: str) -> Optional[Dict[str, Any]]:
    mid = str(merchant_order_id)
    if is_mongo_connected():
        return _strip_mongo_id(_mongo_db["orders"].find_one({"merchant_order_id": mid}))
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM orders WHERE merchant_order_id = ?", (mid,)).fetchone()
    return dict(row) if row else None


def db_get_orders_by_user(telegram_id: int, limit: int = 50) -> List[Dict[str, Any]]:
    tid = int(telegram_id)
    lim = max(1, min(200, int(limit)))
    if is_mongo_connected():
        docs = (
            _mongo_db["orders"]
            .find({"telegram_user_id": tid}, {"_id": 0})
            .sort("id", DESCENDING)
            .limit(lim)
        )
        return [dict(d) for d in docs]
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM orders WHERE telegram_user_id = ? ORDER BY id DESC LIMIT ?",
            (tid, lim),
        ).fetchall()
    return [dict(r) for r in rows]


def db_get_all_orders(limit: int = 100) -> List[Dict[str, Any]]:
    lim = max(1, min(500, int(limit)))
    if is_mongo_connected():
        docs = _mongo_db["orders"].find({}, {"_id": 0}).sort("id", DESCENDING).limit(lim)
        return [dict(d) for d in docs]
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM orders ORDER BY id DESC LIMIT ?", (lim,)).fetchall()
    return [dict(r) for r in rows]


def db_count_orders() -> int:
    if is_mongo_connected():
        return int(_mongo_db["orders"].count_documents({}))
    with get_conn() as conn:
        return int(conn.execute("SELECT COUNT(*) AS c FROM orders").fetchone()["c"])


def db_orders_by_status() -> List[Dict[str, Any]]:
    if is_mongo_connected():
        rows = _mongo_db["orders"].aggregate(
            [{"$group": {"_id": "$status", "c": {"$sum": 1}}}]
        )
        return [{"status": r.get("_id"), "c": int(r.get("c") or 0)} for r in rows]
    with get_conn() as conn:
        rows = conn.execute("SELECT status, COUNT(*) AS c FROM orders GROUP BY status").fetchall()
    return [dict(r) for r in rows]


def db_revenue_usd() -> float:
    if is_mongo_connected():
        total = 0.0
        for doc in _mongo_db["orders"].find(
            {"status": {"$in": ["delivered", "paid", "completed"]}},
            {"_id": 0, "price_usd": 1},
        ):
            try:
                val = float(doc.get("price_usd"))
                if val == val:  # not NaN
                    total += val
            except Exception:
                pass
        return total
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
    if is_mongo_connected():
        for _ in range(5):
            rid = _mongo_next_id("topup_receipts")
            doc = {
                "id": rid,
                "telegram_user_id": int(telegram_user_id),
                "user_name": str(user_name or ""),
                "amount_uzs": float(amount_uzs),
                "amount_usd": float(amount_usd),
                "file_path": None if file_path is None else str(file_path),
                "file_id": None if file_id is None else str(file_id),
                "status": "pending",
                "reviewed_by": None,
                "reviewed_at": None,
                "created_at": now_iso(),
            }
            try:
                _mongo_db["topup_receipts"].insert_one(dict(doc))
                return doc
            except DuplicateKeyError:
                continue
        raise RuntimeError("Failed to allocate unique top-up receipt ID")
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
    rid = int(receipt_id)
    if is_mongo_connected():
        return _strip_mongo_id(_mongo_db["topup_receipts"].find_one({"id": rid}))
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM topup_receipts WHERE id = ?", (rid,)).fetchone()
    return dict(row) if row else None


def db_update_receipt_status(receipt_id: int, status: str, reviewed_by: int) -> bool:
    """Atomically transitions a pending receipt to approved/rejected to prevent double-crediting."""
    rid = int(receipt_id)
    if is_mongo_connected():
        res = _mongo_db["topup_receipts"].update_one(
            {"id": rid, "status": "pending"},
            {"$set": {"status": str(status), "reviewed_by": int(reviewed_by), "reviewed_at": now_iso()}},
        )
        return res.modified_count == 1
    with get_conn() as conn:
        cur = conn.execute(
            """
            UPDATE topup_receipts
            SET status = ?, reviewed_by = ?, reviewed_at = ?
            WHERE id = ? AND status = 'pending'
            """,
            (status, int(reviewed_by), now_iso(), rid),
        )
    return cur.rowcount == 1


def db_get_pending_receipts(limit: int = 10) -> List[Dict[str, Any]]:
    lim = max(1, min(100, int(limit)))
    if is_mongo_connected():
        docs = (
            _mongo_db["topup_receipts"]
            .find({"status": "pending"}, {"_id": 0})
            .sort("id", DESCENDING)
            .limit(lim)
        )
        return [dict(d) for d in docs]
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM topup_receipts WHERE status = 'pending' ORDER BY id DESC LIMIT ?",
            (lim,),
        ).fetchall()
    return [dict(r) for r in rows]


def db_count_pending_receipts() -> int:
    if is_mongo_connected():
        return int(_mongo_db["topup_receipts"].count_documents({"status": "pending"}))
    with get_conn() as conn:
        return int(conn.execute("SELECT COUNT(*) AS c FROM topup_receipts WHERE status = 'pending'").fetchone()["c"])


def db_save_chat_message(
    telegram_user_id: int,
    user_name: str,
    text: str,
    direction: str = "user",
    username: Optional[str] = None,
    admin_id: Optional[int] = None,
) -> Dict[str, Any]:
    dir_val = "admin" if direction == "admin" else "user"
    if is_mongo_connected():
        for _ in range(5):
            mid = _mongo_next_id("chat_messages")
            doc = {
                "id": mid,
                "telegram_user_id": int(telegram_user_id),
                "user_name": str(user_name or ""),
                "username": None if username is None else str(username),
                "direction": dir_val,
                "text": str(text or ""),
                "admin_id": None if admin_id is None else int(admin_id),
                "created_at": now_iso(),
            }
            try:
                _mongo_db["chat_messages"].insert_one(dict(doc))
                return doc
            except DuplicateKeyError:
                continue
        raise RuntimeError("Failed to allocate unique chat message ID")
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO chat_messages (telegram_user_id, user_name, username, direction, text, admin_id)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (int(telegram_user_id), str(user_name or ""), username, dir_val, str(text or ""), admin_id),
        )
        mid = cur.lastrowid
        row = conn.execute("SELECT * FROM chat_messages WHERE id = ?", (mid,)).fetchone()
    return dict(row)


def db_get_chat_messages(telegram_user_id: int, limit: int = 50) -> List[Dict[str, Any]]:
    lim = max(1, min(200, int(limit or 50)))
    tid = int(telegram_user_id)
    if is_mongo_connected():
        docs = list(
            _mongo_db["chat_messages"]
            .find({"telegram_user_id": tid}, {"_id": 0})
            .sort("id", DESCENDING)
            .limit(lim)
        )
        docs.reverse()
        return [dict(d) for d in docs]
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM (SELECT * FROM chat_messages WHERE telegram_user_id = ? ORDER BY id DESC LIMIT ?) ORDER BY id ASC",
            (tid, lim),
        ).fetchall()
    return [dict(r) for r in rows]


DEFAULT_PRICING_CFG: Dict[str, Any] = {
    "usd_rate": 12800,
    "steam_markup_percent": 4.0,
    "steam_min_profit_uzs": 3000,
}


def db_get_pricing_settings() -> Dict[str, Any]:
    if is_mongo_connected():
        doc = _mongo_db["settings"].find_one({"key": "pricing"}, {"_id": 0})
        if doc:
            return {
                "usd_rate": max(1000, int(doc.get("usd_rate") or DEFAULT_PRICING_CFG["usd_rate"])),
                "steam_markup_percent": max(0.0, min(100.0, float(doc.get("steam_markup_percent", DEFAULT_PRICING_CFG["steam_markup_percent"])))),
                "steam_min_profit_uzs": max(0, int(doc.get("steam_min_profit_uzs", DEFAULT_PRICING_CFG["steam_min_profit_uzs"]))),
            }
        return dict(DEFAULT_PRICING_CFG)
    with get_conn() as conn:
        row = conn.execute("SELECT value_json FROM settings WHERE key = 'pricing'").fetchone()
    if row and row["value_json"]:
        try:
            d = json.loads(row["value_json"])
            return {
                "usd_rate": max(1000, int(d.get("usd_rate") or DEFAULT_PRICING_CFG["usd_rate"])),
                "steam_markup_percent": max(0.0, min(100.0, float(d.get("steam_markup_percent", DEFAULT_PRICING_CFG["steam_markup_percent"])))),
                "steam_min_profit_uzs": max(0, int(d.get("steam_min_profit_uzs", DEFAULT_PRICING_CFG["steam_min_profit_uzs"]))),
            }
        except Exception:
            pass
    return dict(DEFAULT_PRICING_CFG)


def db_set_pricing_settings(patch: Dict[str, Any]) -> Dict[str, Any]:
    cur = db_get_pricing_settings()
    nxt = {
        "usd_rate": max(1000, int(patch.get("usd_rate") or cur["usd_rate"])),
        "steam_markup_percent": max(0.0, min(100.0, round(float(patch.get("steam_markup_percent") if patch.get("steam_markup_percent") is not None else cur["steam_markup_percent"]), 2))),
        "steam_min_profit_uzs": max(0, int(patch.get("steam_min_profit_uzs") if patch.get("steam_min_profit_uzs") is not None else cur["steam_min_profit_uzs"])),
    }
    if is_mongo_connected():
        _mongo_db["settings"].update_one(
            {"key": "pricing"},
            {"$set": {"key": "pricing", **nxt, "updated_at": now_iso()}},
            upsert=True,
        )
    else:
        with get_conn() as conn:
            conn.execute(
                "INSERT INTO settings (key, value_json) VALUES ('pricing', ?) ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json",
                (json.dumps(nxt),),
            )
    return nxt


def _parse_iso_ts(val: Optional[str]) -> float:
    if not val:
        return 0.0
    try:
        s = str(val).replace("Z", "+00:00")
        return datetime.fromisoformat(s).timestamp()
    except Exception:
        return 0.0


def _enrich_promo(d: Dict[str, Any]) -> Dict[str, Any]:
    now_ts = time.time()
    exp_ts = _parse_iso_ts(d.get("expires_at"))
    rem = max(0, int(exp_ts - now_ts)) if exp_ts > now_ts else 0
    return {
        **d,
        "code": str(d.get("code", "")).upper(),
        "discount_percent": int(d.get("discount_percent") or 0),
        "max_uses": int(d.get("max_uses") or 0),
        "used_count": int(d.get("used_count") or 0),
        "active": bool(d.get("active", True)),
        "expired": (not exp_ts) or (exp_ts <= now_ts),
        "remaining_sec": rem,
    }


def db_get_all_promos() -> List[Dict[str, Any]]:
    if is_mongo_connected():
        docs = list(_mongo_db["promocodes"].find({}, {"_id": 0}))
        rows = [_enrich_promo(dict(d)) for d in docs]
    else:
        with get_conn() as conn:
            docs = conn.execute("SELECT * FROM promocodes").fetchall()
        rows = [_enrich_promo(dict(d)) for d in docs]
    rows.sort(key=lambda x: str(x.get("created_at") or ""), reverse=True)
    return rows


def db_get_promo(code: str) -> Optional[Dict[str, Any]]:
    c = str(code or "").strip().upper()
    if not c:
        return None
    if is_mongo_connected():
        doc = _mongo_db["promocodes"].find_one({"code": c}, {"_id": 0})
        return dict(doc) if doc else None
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM promocodes WHERE code = ?", (c,)).fetchone()
    return dict(row) if row else None


def db_save_promo(code: str, discount_percent: int, expires_at: str, max_uses: int = 0, created_by: Optional[int] = None) -> Dict[str, Any]:
    c = re.sub(r"[^A-Z0-9_-]", "", str(code or "").strip().upper())
    now_s = now_iso()
    existing = db_get_promo(c)
    doc = {
        "code": c,
        "discount_percent": max(1, min(90, int(discount_percent))),
        "expires_at": expires_at,
        "max_uses": max(0, int(max_uses or 0)),
        "used_count": int(existing.get("used_count", 0)) if existing else 0,
        "active": True,
        "created_by": int(created_by) if created_by is not None else (existing.get("created_by") if existing else None),
        "created_at": existing.get("created_at", now_s) if existing else now_s,
        "updated_at": now_s,
    }
    if is_mongo_connected():
        _mongo_db["promocodes"].update_one({"code": c}, {"$set": doc}, upsert=True)
    else:
        with get_conn() as conn:
            conn.execute(
                """INSERT INTO promocodes (code, discount_percent, expires_at, max_uses, used_count, active, created_by, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?)
                   ON CONFLICT(code) DO UPDATE SET discount_percent=excluded.discount_percent, expires_at=excluded.expires_at, max_uses=excluded.max_uses, active=1, updated_at=excluded.updated_at""",
                (c, doc["discount_percent"], expires_at, doc["max_uses"], doc["used_count"], doc["created_by"], doc["created_at"], now_s),
            )
    return _enrich_promo(doc)


def db_toggle_promo(code: str) -> Optional[Dict[str, Any]]:
    row = db_get_promo(code)
    if not row:
        return None
    new_active = not bool(row.get("active", True))
    now_s = now_iso()
    if is_mongo_connected():
        _mongo_db["promocodes"].update_one({"code": row["code"]}, {"$set": {"active": new_active, "updated_at": now_s}})
    else:
        with get_conn() as conn:
            conn.execute("UPDATE promocodes SET active = ?, updated_at = ? WHERE code = ?", (1 if new_active else 0, now_s, row["code"]))
    row["active"] = new_active
    return _enrich_promo(row)


def db_delete_promo(code: str) -> bool:
    c = str(code or "").strip().upper()
    if is_mongo_connected():
        res = _mongo_db["promocodes"].delete_one({"code": c})
        return res.deleted_count > 0
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM promocodes WHERE code = ?", (c,))
        return cur.rowcount > 0


def db_validate_promo_code(code: str) -> Dict[str, Any]:
    c = str(code or "").strip().upper()
    if not c:
        return {"valid": False, "reason": "empty", "error": "Promokod kiriting"}
    row = db_get_promo(c)
    if not row:
        return {"valid": False, "reason": "not_found", "error": "Bunday promokod topilmadi"}
    if not bool(row.get("active", True)):
        return {"valid": False, "reason": "inactive", "error": "Promokod faol emas"}
    exp_ts = _parse_iso_ts(row.get("expires_at"))
    now_ts = time.time()
    if (not exp_ts) or (exp_ts <= now_ts):
        return {"valid": False, "reason": "expired", "error": "Promokod muddati tugagan"}
    max_u = int(row.get("max_uses") or 0)
    used_u = int(row.get("used_count") or 0)
    if max_u > 0 and used_u >= max_u:
        return {"valid": False, "reason": "limit_reached", "error": "Promokod limiti tugagan"}
    return {
        "valid": True,
        "code": row["code"],
        "discount_percent": int(row.get("discount_percent") or 0),
        "expires_at": row["expires_at"],
        "remaining_sec": int(exp_ts - now_ts),
        "max_uses": max_u,
        "used_count": used_u,
    }


def db_increment_promo_usage(code: str) -> None:
    c = str(code or "").strip().upper()
    now_s = now_iso()
    if is_mongo_connected():
        _mongo_db["promocodes"].update_one({"code": c}, {"$inc": {"used_count": 1}, "$set": {"updated_at": now_s}})
    else:
        with get_conn() as conn:
            conn.execute("UPDATE promocodes SET used_count = used_count + 1, updated_at = ? WHERE code = ?", (now_s, c))


def db_mark_order_notified(merchant_order_id: str, flag: bool = True) -> None:
    mid = str(merchant_order_id)
    if is_mongo_connected():
        _mongo_db["orders"].update_one({"merchant_order_id": mid}, {"$set": {"notified_done": bool(flag), "updated_at": now_iso()}})
    else:
        with get_conn() as conn:
            conn.execute("UPDATE orders SET notified_done = ?, updated_at = datetime('now') WHERE merchant_order_id = ?", (1 if flag else 0, mid))


def db_get_top_donators(limit: int = 100) -> Dict[str, Any]:
    lim = max(1, min(100, int(limit or 100)))
    valid = {"delivered", "paid", "completed"}
    rate = float(db_get_pricing_settings().get("usd_rate") or UZS_RATE)
    if is_mongo_connected():
        orders_list = list(_mongo_db["orders"].find({}, {"_id": 0}))
        users_map = {int(u["telegram_id"]): u for u in _mongo_db["users"].find({}, {"_id": 0}) if u.get("telegram_id") is not None}
    else:
        with get_conn() as conn:
            orders_list = [dict(r) for r in conn.execute("SELECT * FROM orders").fetchall()]
            users_map = {int(r["telegram_id"]): dict(r) for r in conn.execute("SELECT * FROM users").fetchall()}
    agg: Dict[int, Dict[str, Any]] = {}
    for o in orders_list:
        if str(o.get("status") or "").lower() not in valid:
            continue
        uid = int(o.get("telegram_user_id") or 0)
        if not uid:
            continue
        uzs = 0
        if o.get("final_price_uzs") is not None and float(o.get("final_price_uzs") or 0) > 0:
            uzs = round(float(o["final_price_uzs"]))
        else:
            try:
                usd = float(o.get("price_usd") or 0)
                if usd > 0:
                    uzs = round(usd * rate)
            except (TypeError, ValueError):
                uzs = 0
        if uzs <= 0:
            continue
        cur = agg.get(uid) or {"telegram_user_id": uid, "total_uzs": 0, "orders_count": 0}
        cur["total_uzs"] += uzs
        cur["orders_count"] += 1
        agg[uid] = cur
    ranked = sorted(agg.values(), key=lambda x: (-x["total_uzs"], -x["orders_count"]))[:lim]
    out: List[Dict[str, Any]] = []
    for idx, item in enumerate(ranked, start=1):
        u = users_map.get(item["telegram_user_id"]) or {}
        full = f"{u.get('first_name') or ''} {u.get('last_name') or ''}".strip()
        disp = full or (f"@{u['username']}" if u.get("username") else f"Foydalanuvchi #{str(item['telegram_user_id'])[-4:]}")
        out.append({
            "rank": idx,
            "telegram_user_id": item["telegram_user_id"],
            "name": disp,
            "username": u.get("username"),
            "total_uzs": item["total_uzs"],
            "orders_count": item["orders_count"],
        })
    return {"donators": out, "total_donators": len(agg)}


def db_save_review(r: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    text = str(r.get("text") or "").strip()[:500]
    if not text:
        return None
    rating = max(1, min(5, int(round(float(r.get("rating") or 5)))))
    user_name = str(r.get("user_name") or "").strip() or "Mijoz"
    username = r.get("username")
    order_id = str(r["order_id"]).strip()[:80] if r.get("order_id") else None
    source = "bot" if r.get("source") == "bot" else "app"
    ts = now_iso()
    if is_mongo_connected():
        last = _mongo_db["reviews"].find_one({}, sort=[("id", -1)], projection={"id": 1})
        rid = int(last["id"]) + 1 if last and last.get("id") is not None else 1
        doc = {
            "id": rid,
            "telegram_user_id": int(r.get("telegram_user_id") or 0),
            "user_name": user_name,
            "username": username,
            "rating": rating,
            "text": text,
            "order_id": order_id,
            "source": source,
            "created_at": ts,
        }
        _mongo_db["reviews"].insert_one(dict(doc))
        return doc
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO reviews (telegram_user_id, user_name, username, rating, text, order_id, source, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (int(r.get("telegram_user_id") or 0), user_name, username, rating, text, order_id, source, ts),
        )
        rid = cur.lastrowid
    return {
        "id": rid,
        "telegram_user_id": int(r.get("telegram_user_id") or 0),
        "user_name": user_name,
        "username": username,
        "rating": rating,
        "text": text,
        "order_id": order_id,
        "source": source,
        "created_at": ts,
    }


def db_get_reviews(limit: int = 50) -> List[Dict[str, Any]]:
    lim = max(1, min(200, int(limit or 50)))
    if is_mongo_connected():
        docs = list(_mongo_db["reviews"].find({}, {"_id": 0}).sort("id", -1).limit(lim))
        return docs
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM reviews ORDER BY id DESC LIMIT ?", (lim,)).fetchall()
    return [dict(r) for r in rows]


def db_count_reviews() -> int:
    if is_mongo_connected():
        return int(_mongo_db["reviews"].count_documents({}))
    with get_conn() as conn:
        row = conn.execute("SELECT COUNT(*) AS c FROM reviews").fetchone()
    return int(row["c"]) if row else 0


def db_delete_review(review_id: int) -> bool:
    rid = int(review_id)
    if is_mongo_connected():
        res = _mongo_db["reviews"].delete_one({"id": rid})
        return bool(res.deleted_count)
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM reviews WHERE id = ?", (rid,))
        return cur.rowcount > 0


def db_get_reviewable_orders(telegram_user_id: int) -> List[Dict[str, Any]]:
    uid = int(telegram_user_id or 0)
    if not uid:
        return []
    done = {"delivered", "completed"}
    if is_mongo_connected():
        user_orders = list(_mongo_db["orders"].find({"telegram_user_id": uid}, {"_id": 0}).sort("id", -1))
        user_reviews = list(_mongo_db["reviews"].find({"telegram_user_id": uid}, {"_id": 0, "order_id": 1}))
    else:
        with get_conn() as conn:
            user_orders = [dict(r) for r in conn.execute("SELECT * FROM orders WHERE telegram_user_id = ? ORDER BY id DESC", (uid,)).fetchall()]
            user_reviews = [dict(r) for r in conn.execute("SELECT order_id FROM reviews WHERE telegram_user_id = ?", (uid,)).fetchall()]
    reviewed_ids = {str(r.get("order_id")) for r in user_reviews if r.get("order_id")}
    return [
        o for o in user_orders
        if str(o.get("status") or "").lower() in done and str(o.get("merchant_order_id") or "") not in reviewed_ids
    ]


def db_can_user_review(telegram_user_id: int, order_id: Optional[str] = None) -> Dict[str, Any]:
    uid = int(telegram_user_id or 0)
    if not uid:
        return {"ok": False, "reason": "unauthorized", "error": "Telegram orqali kiring"}
    done = {"delivered", "completed"}
    target_id = str(order_id or "").strip()
    if target_id:
        ord_doc = db_get_order_by_merchant_id(target_id)
        if not ord_doc or int(ord_doc.get("telegram_user_id") or 0) != uid:
            return {"ok": False, "reason": "not_found", "error": "Faqat muvaffaqiyatli tushgan o'z buyurtmangizga izoh qoldirishingiz mumkin."}
        if str(ord_doc.get("status") or "").lower() not in done:
            return {"ok": False, "reason": "not_delivered", "error": "Bu donat hali tushmagan. Donat tushgandan keyin izoh qoldira olasiz."}
        if is_mongo_connected():
            exists = _mongo_db["reviews"].find_one({"telegram_user_id": uid, "order_id": target_id}) is not None
        else:
            with get_conn() as conn:
                exists = conn.execute("SELECT 1 FROM reviews WHERE telegram_user_id = ? AND order_id = ?", (uid, target_id)).fetchone() is not None
        if exists:
            return {"ok": False, "reason": "already_reviewed", "error": "Bu buyurtma uchun izoh allaqachon qoldirilgan."}
        return {"ok": True, "order_id": target_id, "order": ord_doc}
    avail = db_get_reviewable_orders(uid)
    if not avail:
        if is_mongo_connected():
            has_done = _mongo_db["orders"].find_one({"telegram_user_id": uid, "status": {"$in": ["delivered", "completed"]}}) is not None
        else:
            with get_conn() as conn:
                has_done = conn.execute("SELECT 1 FROM orders WHERE telegram_user_id = ? AND LOWER(status) IN ('delivered','completed')", (uid,)).fetchone() is not None
        if has_done:
            return {"ok": False, "reason": "already_reviewed", "error": "Barcha tushgan donatlaringiz uchun izoh qoldirgansiz. Yangi donatdan keyin yana yozishingiz mumkin."}
        return {"ok": False, "reason": "no_completed_order", "error": "Izoh qoldirish uchun avval kamida bitta donatingiz muvaffaqiyatli tushgan bo'lishi kerak."}
    return {"ok": True, "order_id": avail[0]["merchant_order_id"], "order": avail[0], "orders": avail}


def db_get_price_overrides_map() -> Dict[str, Dict[str, Any]]:
    if is_mongo_connected():
        docs = _mongo_db["price_overrides"].find({}, {"_id": 0})
        return {str(d["sku_id"]): dict(d) for d in docs if d.get("sku_id")}
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM price_overrides").fetchall()
    return {r["sku_id"]: dict(r) for r in rows}


def db_get_price_override(sku_id: str) -> Optional[Dict[str, Any]]:
    sid = str(sku_id)
    if is_mongo_connected():
        return _strip_mongo_id(_mongo_db["price_overrides"].find_one({"sku_id": sid}))
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM price_overrides WHERE sku_id = ?", (sid,)).fetchone()
    return dict(row) if row else None


def db_set_price_override(sku_id: str, price_usd: Optional[float], unit_price_usd: Optional[float]) -> None:
    sid = str(sku_id)
    if is_mongo_connected():
        _mongo_db["price_overrides"].update_one(
            {"sku_id": sid},
            {
                "$set": {
                    "sku_id": sid,
                    "price_usd": None if price_usd is None else str(price_usd),
                    "unit_price_usd": None if unit_price_usd is None else str(unit_price_usd),
                    "updated_at": now_iso(),
                }
            },
            upsert=True,
        )
        return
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
                sid,
                None if price_usd is None else str(price_usd),
                None if unit_price_usd is None else str(unit_price_usd),
            ),
        )


def db_delete_price_override(sku_id: str) -> None:
    sid = str(sku_id)
    if is_mongo_connected():
        _mongo_db["price_overrides"].delete_one({"sku_id": sid})
        return
    with get_conn() as conn:
        conn.execute("DELETE FROM price_overrides WHERE sku_id = ?", (sid,))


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


async def yupay_catalog(fresh: bool = False) -> Dict[str, Any]:
    global _catalog_cache, _catalog_updated_at
    if not fresh and _catalog_cache is not None and (time.time() - _catalog_updated_at) < CATALOG_TTL:
        return _catalog_cache
    if not YUPAY_API_KEY and CATALOG_FILE.exists():
        _catalog_cache = json.loads(CATALOG_FILE.read_text(encoding="utf-8"))
        _catalog_updated_at = time.time()
        return _catalog_cache
    data = await yupay_request("/merchant/v1/catalog")
    _catalog_cache = data
    _catalog_updated_at = time.time()
    return data


async def _find_catalog_sku(sku_id: Optional[str], fresh: bool = False) -> Optional[Dict[str, Any]]:
    if not sku_id:
        return None
    cat = await yupay_catalog(fresh=fresh)
    for b in cat.get("brands") or []:
        for p in b.get("products") or []:
            for s in p.get("skus") or []:
                if s.get("sku_id") == sku_id:
                    return s
    return None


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
topup_sessions: Dict[int, Dict[str, Any]] = {}
review_sessions: Dict[int, Dict[str, Any]] = {}


def get_admin_contact_url() -> str:
    clean = clean_username(ADMIN_USERNAME)
    return f"https://t.me/{clean}" if USERNAME_RE.match(clean) else ""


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


async def notify_admins_topup_request(receipt: Dict[str, Any], username: Optional[str] = None) -> int:
    target = active_admin_bot()
    if target is None:
        print(f"[notify] No bot configured to deliver top-up request #{receipt['id']}")
        return 0
    clean_user = clean_username(username)
    valid_user = clean_user if USERNAME_RE.match(clean_user) else ""
    delivered = 0
    for aid in get_admin_ids():
        lang = db_get_user_lang(int(aid))
        caption = t(
            lang,
            "admin_topup_req_caption",
            id=receipt["id"],
            user_name=receipt.get("user_name") or "User",
            user_handle=f"(@{valid_user})" if valid_user else "",
            user_id=receipt["telegram_user_id"],
            uzs=fmt_uzs(receipt.get("amount_uzs")),
            usd=fmt_usd(receipt.get("amount_usd")),
        )
        rows = [
            [
                InlineKeyboardButton(text=t(lang, "admin_btn_approve"), callback_data=f"rcpt_ok:{receipt['id']}"),
                InlineKeyboardButton(text=t(lang, "admin_btn_reject"), callback_data=f"rcpt_no:{receipt['id']}"),
            ]
        ]
        if valid_user:
            rows.append([InlineKeyboardButton(text=t(lang, "admin_btn_msg_user"), url=f"https://t.me/{valid_user}")])
        try:
            await target.send_message(int(aid), caption, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
            delivered += 1
        except Exception as e:
            print(f"[notify] Failed sending top-up request #{receipt['id']} to admin {aid}: {e}")
    return delivered


async def notify_admins_chat_message(message: Dict[str, Any], username: Optional[str] = None) -> int:
    target = active_admin_bot()
    if target is None:
        print(f"[notify] No bot configured to deliver chat message #{message['id']}")
        return 0
    clean_user = clean_username(username or message.get("username"))
    valid_user = clean_user if USERNAME_RE.match(clean_user) else ""
    delivered = 0
    for aid in get_admin_ids():
        lang = db_get_user_lang(int(aid))
        caption = t(
            lang,
            "admin_chat_msg",
            id=message["id"],
            user_name=message.get("user_name") or "User",
            user_handle=f"(@{valid_user})" if valid_user else "",
            user_id=message["telegram_user_id"],
            text=message.get("text") or "",
        )
        rows = [
            [
                InlineKeyboardButton(
                    text=t(lang, "admin_btn_reply"),
                    callback_data=f"chat_reply:{message['telegram_user_id']}",
                )
            ]
        ]
        if valid_user:
            rows.append([InlineKeyboardButton(text=t(lang, "admin_btn_msg_user"), url=f"https://t.me/{valid_user}")])
        try:
            await target.send_message(int(aid), caption, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
            delivered += 1
        except Exception as e:
            print(f"[notify] Failed sending chat message #{message['id']} to admin {aid}: {e}")
    return delivered


def _esc_html(val: Any) -> str:
    return str(val or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


async def notify_user_order_success(order: Dict[str, Any]) -> bool:
    if user_bot is None or not order or not order.get("telegram_user_id"):
        return False
    uid = int(order["telegram_user_id"])
    lang = db_get_user_lang(uid)
    rate = float(db_get_pricing_settings().get("usd_rate") or UZS_RATE)
    if order.get("final_price_uzs") and float(order["final_price_uzs"]) > 0:
        uzs = round(float(order["final_price_uzs"]))
    else:
        uzs = round(float(order.get("price_usd") or 0) * rate)
    sku_lbl = _esc_html(order.get("sku_name") or order.get("product_name") or order.get("sku_id") or "Xizmat")
    ord_code = _esc_html(order.get("merchant_order_id") or order.get("order_id") or "")
    uzs_txt = fmt_uzs(uzs)

    if lang == "ru":
        text = (
            f"✅ <b>Донат успешно зачислен!</b>\n\n"
            f"🎮 Услуга: <b>{sku_lbl}</b>\n"
            f"💰 Сумма: <b>{uzs_txt} сум</b>\n"
            f"🧾 Заказ: <code>{ord_code}</code>\n\n"
            f"Нам важно ваше мнение! Оставьте отзыв кнопкой ниже 👇"
        )
        btn_rev, btn_open = "✍️ Оставить отзыв", "🎮 Открыть Mini App"
    elif lang == "en":
        text = (
            f"✅ <b>Top-up delivered successfully!</b>\n\n"
            f"🎮 Service: <b>{sku_lbl}</b>\n"
            f"💰 Amount: <b>{uzs_txt} UZS</b>\n"
            f"🧾 Order: <code>{ord_code}</code>\n\n"
            f"We value your feedback! Tap below to leave a review 👇"
        )
        btn_rev, btn_open = "✍️ Leave a review", "🎮 Open Mini App"
    else:
        text = (
            f"✅ <b>Donat muvaffaqiyatli tushdi!</b>\n\n"
            f"🎮 Xizmat: <b>{sku_lbl}</b>\n"
            f"💰 Summa: <b>{uzs_txt} so'm</b>\n"
            f"🧾 Buyurtma: <code>{ord_code}</code>\n\n"
            f"Fikringiz biz uchun muhim! Pastdagi tugma orqali izoh qoldirishingiz mumkin 👇"
        )
        btn_rev, btn_open = "✍️ Izoh qoldirish", "🎮 Mini ilovani ochish"

    cb_data = f"leave_review:{str(order.get('merchant_order_id') or order.get('id') or '')[:48]}"
    rows = [[InlineKeyboardButton(text=btn_rev, callback_data=cb_data)]]
    if PUBLIC_URL.startswith("https://"):
        rows.append([InlineKeyboardButton(text=btn_open, web_app=WebAppInfo(url=PUBLIC_URL))])
    try:
        await user_bot.send_message(uid, text, parse_mode="HTML", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
        return True
    except Exception as e:
        print(f"[notify] Failed sending order success to user {uid}: {e}")
        return False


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
            [
                InlineKeyboardButton(
                    text="🎁 Промокоды" if lang == "ru" else ("🎁 Promocodes" if lang == "en" else "🎁 Promokodlar"),
                    callback_data="adm_promos",
                ),
                InlineKeyboardButton(text=t(lang, "btn_lang"), callback_data="adm_lang"),
            ],
        ]
    )


def _format_promo_remaining_py(expires_at: Optional[str]) -> str:
    exp_ts = _parse_iso_ts(expires_at)
    sec = max(0, int(exp_ts - time.time()))
    if sec <= 0:
        return "00:00:00"
    d, rem = divmod(sec, 86400)
    h, rem = divmod(rem, 3600)
    m, s = divmod(rem, 60)
    return f"{d}k {h:02d}:{m:02d}:{s:02d}" if d > 0 else f"{h:02d}:{m:02d}:{s:02d}"


def _promo_duration_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="15 daq", callback_data="promo_dur:15"),
                InlineKeyboardButton(text="1 soat", callback_data="promo_dur:60"),
                InlineKeyboardButton(text="6 soat", callback_data="promo_dur:360"),
            ],
            [
                InlineKeyboardButton(text="1 kun", callback_data="promo_dur:1440"),
                InlineKeyboardButton(text="3 kun", callback_data="promo_dur:4320"),
                InlineKeyboardButton(text="7 kun", callback_data="promo_dur:10080"),
            ],
            [InlineKeyboardButton(text="❌ Bekor qilish", callback_data="adm_promos")],
        ]
    )


def _promo_max_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="♾ Cheksiz (0)", callback_data="promo_max:0")],
            [
                InlineKeyboardButton(text="10 ta", callback_data="promo_max:10"),
                InlineKeyboardButton(text="50 ta", callback_data="promo_max:50"),
                InlineKeyboardButton(text="100 ta", callback_data="promo_max:100"),
            ],
        ]
    )


async def show_promos_home(msg: Message, uid: int) -> None:
    lang = db_get_user_lang(uid)
    promos = db_get_all_promos()
    title = "🎁 Промокоды" if lang == "ru" else ("🎁 Promocodes" if lang == "en" else "🎁 Promokodlar bo'limi")
    lines = [title, ""]
    if not promos:
        lines.append("Пока нет промокодов." if lang == "ru" else ("No promocodes yet." if lang == "en" else "Hozircha promokodlar yo'q."))
    else:
        for p in promos[:12]:
            st = "⌛ Muddati tugagan" if p["expired"] else ("🟢 Faol" if p["active"] else "⏸ To'xtatilgan")
            rem = "" if p["expired"] else f" • ⏱ {_format_promo_remaining_py(p.get('expires_at'))}"
            lim = f"{p['used_count']}/{p['max_uses']}" if p["max_uses"] > 0 else f"{p['used_count']}/∞"
            lines.append(f"• {p['code']} (-{p['discount_percent']}%) — {st}{rem} • {lim}")
    lines.append("")
    lines.append("Tezkor buyruq: /promocode KOD % DAQIQA [LIMIT]\nMasalan: /promocode VIP15 15 60 50")
    rows = [
        [InlineKeyboardButton(text="➕ Yangi promokod", callback_data="promo_new")],
    ]
    for p in promos[:8]:
        rows.append([
            InlineKeyboardButton(text=f"{'⏸' if p['active'] else '▶️'} {p['code']} (-{p['discount_percent']}%)", callback_data=f"promo_tog:{p['code']}"),
            InlineKeyboardButton(text="🗑", callback_data=f"promo_del:{p['code']}"),
        ])
    rows.append([InlineKeyboardButton(text=t(lang, "admin_btn_back"), callback_data="adm_home")])
    await msg.answer("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


async def finalize_promo_create(msg: Message, uid: int, code: str, disc: float, mins: float, max_uses: int = 0) -> None:
    clean_code = re.sub(r"[^A-Z0-9_-]", "", str(code or "").strip().upper())
    if len(clean_code) < 2 or len(clean_code) > 32:
        await msg.answer("❌ Kod 2–32 ta harf/raqamdan iborat bo'lishi kerak.")
        return
    disc_i = int(round(float(disc)))
    if disc_i < 1 or disc_i > 90:
        await msg.answer("❌ Chegirma 1% dan 90% gacha bo'lishi kerak.")
        return
    if mins < 1 or mins > 525600:
        await msg.answer("❌ Vaqt kamida 1 daqiqa bo'lishi kerak.")
        return
    max_u = max(0, int(max_uses or 0))
    exp_iso = datetime.fromtimestamp(time.time() + mins * 60, tz=timezone.utc).isoformat()
    saved = db_save_promo(clean_code, disc_i, exp_iso, max_uses=max_u, created_by=uid)
    admin_sessions.pop(uid, None)
    lim_text = f"{max_u} marta" if max_u > 0 else "Cheksiz"
    await msg.answer(
        f"✅ Promokod yaratildi!\n\n🎁 Kod: {saved['code']}\n💸 Chegirma: -{saved['discount_percent']}%\n⏱ Muddat: {_format_promo_remaining_py(saved['expires_at'])} ({int(mins)} daqiqa)\n👥 Limit: {lim_text}\n\nBarcha xizmatlarga amal qiladi. Vaqti tugagach avtomatik o'chadi.",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="🎁 Promokodlar ro'yxati", callback_data="adm_promos")],
                [InlineKeyboardButton(text=t(db_get_user_lang(uid), "admin_btn_back"), callback_data="adm_home")],
            ]
        ),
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

    @router.message(Command("promocode", "promocodes", "promo"))
    async def cmd_promocode(msg: Message) -> None:
        if not msg.from_user:
            return
        if not is_admin(msg.from_user.id):
            await msg.answer(t(db_get_user_lang(msg.from_user.id), "forbidden"))
            return
        raw_args = re.sub(r"^/(?:promocode|promocodes|promo)\s*", "", msg.text or "", flags=re.IGNORECASE).strip()
        if not raw_args:
            await show_promos_home(msg, msg.from_user.id)
            return
        parts = raw_args.split()
        if len(parts) < 3:
            await msg.answer("Format: /promocode KOD % DAQIQA [LIMIT]\nMasalan: /promocode VIP15 15 60 50\nYoki shunchaki /promocode deb yozing.")
            return
        try:
            disc_f = float(parts[1])
            mins_f = float(parts[2])
            max_u = int(parts[3]) if len(parts) >= 4 else 0
        except ValueError:
            await msg.answer("❌ Chegirma, daqiqa va limit son bo'lishi kerak.")
            return
        await finalize_promo_create(msg, msg.from_user.id, parts[0], disc_f, mins_f, max_u)

    @router.callback_query(F.data == "adm_promos")
    async def cb_promos(cb: CallbackQuery) -> None:
        if not is_admin(cb.from_user.id):
            await cb.answer("Not allowed", show_alert=True)
            return
        admin_sessions.pop(cb.from_user.id, None)
        await cb.answer()
        await show_promos_home(cb.message, cb.from_user.id)

    @router.callback_query(F.data == "promo_new")
    async def cb_promo_new(cb: CallbackQuery) -> None:
        if not is_admin(cb.from_user.id):
            await cb.answer("Not allowed", show_alert=True)
            return
        admin_sessions[cb.from_user.id] = {"mode": "promo_code"}
        await cb.answer()
        await cb.message.answer("🎁 Yangi promokod nomini yozing (masalan: ZENVORIA15)\n\nBekor qilish: /cancel")

    @router.callback_query(F.data.regexp(r"^promo_dur:(\d+)$"))
    async def cb_promo_dur(cb: CallbackQuery) -> None:
        if not is_admin(cb.from_user.id):
            await cb.answer("Not allowed", show_alert=True)
            return
        sess = admin_sessions.get(cb.from_user.id)
        if not sess or not sess.get("promo_code") or not sess.get("promo_disc"):
            await cb.answer("Avval /promocode bosib boshlang", show_alert=True)
            return
        mins = int(cb.data.split(":", 1)[1])
        admin_sessions[cb.from_user.id] = {**sess, "mode": "promo_max", "promo_mins": mins}
        await cb.answer()
        await cb.message.answer(f"⏱ Muddat tanlandi: {mins} daqiqa.\n\nNechta mijoz ishlata olsin? Raqam yozing (cheksiz uchun 0) yoki tugmani bosing:", reply_markup=_promo_max_kb())

    @router.callback_query(F.data.regexp(r"^promo_max:(\d+)$"))
    async def cb_promo_max(cb: CallbackQuery) -> None:
        if not is_admin(cb.from_user.id):
            await cb.answer("Not allowed", show_alert=True)
            return
        sess = admin_sessions.get(cb.from_user.id)
        if not sess or not sess.get("promo_code") or not sess.get("promo_disc") or not sess.get("promo_mins"):
            await cb.answer("Avval /promocode bosib boshlang", show_alert=True)
            return
        await cb.answer()
        await finalize_promo_create(cb.message, cb.from_user.id, sess["promo_code"], sess["promo_disc"], sess["promo_mins"], int(cb.data.split(":", 1)[1]))

    @router.callback_query(F.data.regexp(r"^promo_tog:([A-Za-z0-9_-]+)$"))
    async def cb_promo_tog(cb: CallbackQuery) -> None:
        if not is_admin(cb.from_user.id):
            await cb.answer("Not allowed", show_alert=True)
            return
        updated = db_toggle_promo(cb.data.split(":", 1)[1])
        if not updated:
            await cb.answer("Topilmadi", show_alert=True)
            return
        await cb.answer("Faollashtirildi" if updated["active"] else "To'xtatildi")
        await show_promos_home(cb.message, cb.from_user.id)

    @router.callback_query(F.data.regexp(r"^promo_del:([A-Za-z0-9_-]+)$"))
    async def cb_promo_del(cb: CallbackQuery) -> None:
        if not is_admin(cb.from_user.id):
            await cb.answer("Not allowed", show_alert=True)
            return
        db_delete_promo(cb.data.split(":", 1)[1])
        await cb.answer("O'chirildi")
        await show_promos_home(cb.message, cb.from_user.id)

    @router.callback_query(F.data.regexp(r"^chat_reply:(\d+)$"))
    async def adm_chat_reply_cb(cb: CallbackQuery) -> None:
        if not is_admin(cb.from_user.id):
            await cb.answer("Not allowed", show_alert=True)
            return
        target_uid = int(cb.data.split(":", 1)[1])
        admin_sessions[cb.from_user.id] = {"mode": "chat_reply", "target_user_id": target_uid}
        await cb.answer()
        await cb.message.answer(t(db_get_user_lang(cb.from_user.id), "admin_chat_reply_prompt", user_id=target_uid))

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
        if session["mode"] == "chat_reply":
            target_uid = int(session["target_user_id"])
            reply_text = txt[:1500]
            db_save_chat_message(
                telegram_user_id=target_uid,
                user_name="Admin",
                username=msg.from_user.username,
                direction="admin",
                text=reply_text,
                admin_id=uid,
            )
            user_lang = db_get_user_lang(target_uid)
            delivered = await notify_user(
                target_uid,
                t(user_lang, "admin_chat_reply_prefix", text=reply_text),
            )
            admin_sessions.pop(uid, None)
            await msg.answer(
                t(lang, "admin_chat_reply_sent" if delivered else "admin_chat_reply_failed", user_id=target_uid),
                reply_markup=admin_menu_keyboard(lang),
            )
            return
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
        elif session["mode"] == "promo_code":
            code = re.sub(r"[^A-Z0-9_-]", "", txt.upper())
            if len(code) < 2 or len(code) > 32:
                await msg.answer("❌ Kod 2–32 ta harf/raqamdan iborat bo'lsin (masalan: SALE15):")
                return
            admin_sessions[uid] = {"mode": "promo_disc", "promo_code": code}
            await msg.answer(f"🎁 Kod: {code}\n\nNecha foiz chegirma (%) bo'lsin? (1–90):")
        elif session["mode"] == "promo_disc":
            cleaned = re.sub(r"[^0-9.]", "", txt)
            try:
                disc = int(round(float(cleaned)))
            except ValueError:
                disc = 0
            if disc < 1 or disc > 90:
                await msg.answer("❌ 1 dan 90 gacha son kiriting (masalan: 15):")
                return
            admin_sessions[uid] = {"mode": "promo_dur", "promo_code": session["promo_code"], "promo_disc": disc}
            await msg.answer(f"💸 Chegirma: -{disc}%\n\nAmal qilish muddatini tanlang yoki daqiqa sonini yozing (masalan: 120):", reply_markup=_promo_duration_kb())
        elif session["mode"] == "promo_dur":
            cleaned = re.sub(r"[^0-9.]", "", txt)
            try:
                mins = float(cleaned)
            except ValueError:
                mins = 0
            if mins < 1 or mins > 525600:
                await msg.answer("❌ Kamida 1 daqiqa kiriting (masalan: 60):")
                return
            admin_sessions[uid] = {"mode": "promo_max", "promo_code": session["promo_code"], "promo_disc": session["promo_disc"], "promo_mins": mins}
            await msg.answer(f"⏱ Muddat: {int(mins)} daqiqa.\n\nNechta mijoz ishlata olsin? Raqam yozing (cheksiz uchun 0):", reply_markup=_promo_max_kb())
        elif session["mode"] == "promo_max":
            cleaned = re.sub(r"[^0-9]", "", txt)
            max_u = int(cleaned) if cleaned else 0
            await finalize_promo_create(msg, uid, session["promo_code"], session["promo_disc"], session["promo_mins"], max_u)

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

    def topup_method_keyboard(lang: str) -> InlineKeyboardMarkup:
        return InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text=t(lang, "topup_btn_card"), callback_data="topup_card")],
                [InlineKeyboardButton(text=t(lang, "topup_btn_admin"), callback_data="topup_admin")],
            ]
        )

    def topup_admin_keyboard(lang: str) -> InlineKeyboardMarkup:
        rows: List[List[InlineKeyboardButton]] = [
            [
                InlineKeyboardButton(text=f"{fmt_uzs(TOPUP_PRESETS_UZS[0])} so'm", callback_data=f"topup_amt:{TOPUP_PRESETS_UZS[0]}"),
                InlineKeyboardButton(text=f"{fmt_uzs(TOPUP_PRESETS_UZS[1])} so'm", callback_data=f"topup_amt:{TOPUP_PRESETS_UZS[1]}"),
            ],
            [
                InlineKeyboardButton(text=f"{fmt_uzs(TOPUP_PRESETS_UZS[2])} so'm", callback_data=f"topup_amt:{TOPUP_PRESETS_UZS[2]}"),
                InlineKeyboardButton(text=f"{fmt_uzs(TOPUP_PRESETS_UZS[3])} so'm", callback_data=f"topup_amt:{TOPUP_PRESETS_UZS[3]}"),
            ],
            [InlineKeyboardButton(text=t(lang, "topup_btn_custom_amt"), callback_data="topup_admin_custom")],
        ]
        admin_url = get_admin_contact_url()
        if admin_url:
            rows.append([InlineKeyboardButton(text=t(lang, "topup_btn_contact_admin"), url=admin_url)])
        rows.append([InlineKeyboardButton(text=t(lang, "topup_btn_back"), callback_data="u_topup")])
        return InlineKeyboardMarkup(inline_keyboard=rows)

    async def submit_admin_topup_request(msg: Message, user: Any, amount_uzs: float) -> None:
        lang = db_get_user_lang(user.id)
        amount_usd = round(amount_uzs / UZS_RATE, 4)
        user_name = f"{user.first_name or ''} {user.last_name or ''}".strip() or user.username or "User"
        db_upsert_user(user.id, user.username, user.first_name, user.last_name)
        receipt = db_save_receipt(
            telegram_user_id=user.id,
            user_name=user_name,
            amount_uzs=amount_uzs,
            amount_usd=amount_usd,
            file_path=None,
            file_id=None,
        )
        await notify_admins_topup_request(receipt, username=user.username)
        admin_url = get_admin_contact_url()
        markup = (
            InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=t(lang, "topup_btn_contact_admin"), url=admin_url)]])
            if admin_url
            else None
        )
        await msg.answer(
            t(
                lang,
                "topup_admin_req_sent",
                id=receipt["id"],
                uzs=fmt_uzs(amount_uzs),
                usd=fmt_usd(amount_usd),
                user_id=user.id,
            ),
            reply_markup=markup,
        )

    @router.message(Command("topup", "hisobni", "hisobni_toldirish"))
    async def cmd_topup(msg: Message) -> None:
        if msg.from_user:
            topup_sessions.pop(msg.from_user.id, None)
        lang = db_get_user_lang(msg.from_user.id if msg.from_user else None)
        await msg.answer(t(lang, "topup_choose"), reply_markup=topup_method_keyboard(lang))

    @router.callback_query(F.data == "u_topup")
    async def cb_u_topup(cb: CallbackQuery) -> None:
        await cb.answer()
        topup_sessions.pop(cb.from_user.id, None)
        lang = db_get_user_lang(cb.from_user.id)
        await cb.message.answer(t(lang, "topup_choose"), reply_markup=topup_method_keyboard(lang))

    @router.callback_query(F.data == "topup_card")
    async def cb_topup_card(cb: CallbackQuery) -> None:
        await cb.answer()
        topup_sessions.pop(cb.from_user.id, None)
        lang = db_get_user_lang(cb.from_user.id)
        markup = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text=t(lang, "topup_btn_admin"), callback_data="topup_admin")],
                [InlineKeyboardButton(text=t(lang, "topup_btn_back"), callback_data="u_topup")],
            ]
        )
        await cb.message.answer(t(lang, "topup_info"), reply_markup=markup)

    @router.callback_query(F.data == "topup_admin")
    async def cb_topup_admin(cb: CallbackQuery) -> None:
        await cb.answer()
        topup_sessions.pop(cb.from_user.id, None)
        lang = db_get_user_lang(cb.from_user.id)
        await cb.message.answer(t(lang, "topup_admin_info", user_id=cb.from_user.id), reply_markup=topup_admin_keyboard(lang))

    @router.callback_query(F.data == "topup_admin_custom")
    async def cb_topup_admin_custom(cb: CallbackQuery) -> None:
        await cb.answer()
        topup_sessions[cb.from_user.id] = {"mode": "admin_topup_amount"}
        await cb.message.answer(t(db_get_user_lang(cb.from_user.id), "topup_admin_enter_amount"))

    @router.callback_query(F.data.regexp(r"^topup_amt:(\d+)$"))
    async def cb_topup_amt(cb: CallbackQuery) -> None:
        await cb.answer()
        topup_sessions.pop(cb.from_user.id, None)
        amount_uzs = float(cb.data.split(":", 1)[1])
        if amount_uzs < 1000:
            return
        await submit_admin_topup_request(cb.message, cb.from_user, amount_uzs)

    async def start_review_flow(msg: Message, user_id: int, order_id: Optional[str] = None) -> None:
        check = db_can_user_review(user_id, order_id)
        lang = db_get_user_lang(user_id)
        if not check["ok"]:
            if lang == "ru":
                err_txt = "Вы уже оставили отзыв для этого заказа." if check["reason"] == "already_reviewed" else "Чтобы оставить отзыв, сначала должен успешно завершиться хотя бы один донат."
            elif lang == "en":
                err_txt = "You have already reviewed this order." if check["reason"] == "already_reviewed" else "You can leave a review only after at least one top-up is delivered."
            else:
                err_txt = check["error"]
            await msg.answer(err_txt)
            return
        topup_sessions.pop(user_id, None)
        review_sessions[user_id] = {"order_id": check["order_id"]}
        if lang == "ru":
            prompt = "⭐️ Напишите ваш отзыв о сервисе (например: Быстро и надёжно!).\nДля отмены: /cancel"
        elif lang == "en":
            prompt = "⭐️ Please write your review (e.g. Fast and smooth!).\nCancel: /cancel"
        else:
            prompt = "⭐️ Xizmatimiz haqida izohingizni yozib yuboring (masalan: Zo'r, tez tushdi!).\nBekor qilish: /cancel"
        await msg.answer(prompt)

    @router.callback_query(F.data.regexp(r"^leave_review(?::(.+))?$"))
    async def cb_leave_review(cb: CallbackQuery) -> None:
        await cb.answer()
        oid = cb.data.split(":", 1)[1] if ":" in cb.data else None
        await start_review_flow(cb.message, cb.from_user.id, oid)

    @router.message(Command("izoh", "review"))
    async def cmd_izoh(msg: Message) -> None:
        await start_review_flow(msg, msg.from_user.id, None)

    @router.message(Command("cancel"), F.from_user.id.func(lambda uid: uid in topup_sessions or uid in review_sessions))
    async def cmd_topup_cancel(msg: Message) -> None:
        topup_sessions.pop(msg.from_user.id, None)
        review_sessions.pop(msg.from_user.id, None)
        await msg.answer(t(db_get_user_lang(msg.from_user.id), "topup_admin_cancelled"))

    @router.message(F.text, ~F.text.startswith("/"), F.from_user.id.func(lambda uid: uid in review_sessions))
    async def on_review_text(msg: Message) -> None:
        uid = msg.from_user.id
        lang = db_get_user_lang(uid)
        txt = (msg.text or "").strip()
        if len(txt) < 2:
            await msg.answer("Izoh kamida 2 ta belgi bo'lsin.")
            return
        sess = review_sessions.get(uid, {})
        recheck = db_can_user_review(uid, sess.get("order_id"))
        if not recheck["ok"]:
            review_sessions.pop(uid, None)
            await msg.answer(recheck["error"])
            return
        review_sessions.pop(uid, None)
        uname = f"{msg.from_user.first_name or ''} {msg.from_user.last_name or ''}".strip() or msg.from_user.username or "Mijoz"
        db_upsert_user(uid, msg.from_user.username, msg.from_user.first_name, msg.from_user.last_name)
        db_save_review({
            "telegram_user_id": uid,
            "user_name": uname,
            "username": msg.from_user.username,
            "rating": 5,
            "text": txt[:500],
            "order_id": recheck["order_id"],
            "source": "bot",
        })
        if lang == "ru":
            thanks = "✅ Спасибо! Ваш отзыв опубликован в разделе «Отзывы клиентов»."
        elif lang == "en":
            thanks = "✅ Thank you! Your review is now live in the Customer Reviews section."
        else:
            thanks = "✅ Rahmat! Izohingiz Mini ilovadagi «Mijozlar fikri» bo'limida ko'rinadi."
        await msg.answer(thanks, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[mini_app_button(lang)]]))

    @router.message(F.text, ~F.text.startswith("/"), F.from_user.id.func(lambda uid: uid in topup_sessions))
    async def on_topup_custom_amount(msg: Message) -> None:
        amount_uzs = parse_amount_from_caption(msg.text)
        if amount_uzs < 1000:
            await msg.answer(t(db_get_user_lang(msg.from_user.id), "topup_admin_invalid_amount"))
            return
        topup_sessions.pop(msg.from_user.id, None)
        await submit_admin_topup_request(msg, msg.from_user, amount_uzs)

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
        "hasMongoUri": bool(MONGODB_URI),
        "mongoConnected": is_mongo_connected(),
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


def _is_steam_slug(slug: Any) -> bool:
    s = str(slug or "").lower()
    return s == "steam" or s.startswith("steam-wallet") or s.startswith("steam")


def _compute_retail_uzs(
    brand_slug: Any,
    raw_sku: Optional[Dict[str, Any]],
    override: Optional[Dict[str, Any]],
    quantity: Any = None,
    amount_usd: Any = None,
    pricing: Optional[Dict[str, Any]] = None,
) -> int:
    pr = pricing or db_get_pricing_settings()
    base_usd = 0.0
    if raw_sku:
        kind = raw_sku.get("kind")
        if kind == "unit" and quantity is not None:
            unit = float(override["unit_price_usd"]) if (override and override.get("unit_price_usd") is not None) else float(raw_sku.get("unit_price_usd") or 0)
            base_usd = unit * float(quantity)
        elif kind == "amount" and amount_usd is not None:
            unit = float(override["unit_price_usd"]) if (override and override.get("unit_price_usd") is not None) else float(raw_sku.get("unit_price_usd") or 0)
            base_usd = unit * float(amount_usd)
        else:
            fixed = float(override["price_usd"]) if (override and override.get("price_usd") is not None) else float(raw_sku.get("price_usd") or 0)
            base_usd = fixed
    if base_usd <= 0:
        return 0
    base_uzs = base_usd * float(pr["usd_rate"])
    if _is_steam_slug(brand_slug) and not override:
        profit = max(int(pr["steam_min_profit_uzs"]), round(base_uzs * (float(pr["steam_markup_percent"]) / 100.0)))
        return round(base_uzs + profit)
    return round(base_uzs)


@app.get("/api/config")
async def api_config() -> Dict[str, Any]:
    return db_get_pricing_settings()


@app.post("/api/promo/validate")
async def api_promo_validate(request: Request) -> Any:
    body = await request.json()
    res = db_validate_promo_code(body.get("code", ""))
    if not res.get("valid"):
        return JSONResponse(status_code=400, content=res)
    return res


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
    pricing = db_get_pricing_settings()
    steam_flag = _is_steam_slug(brand.get("slug"))
    return {
        **brand,
        "pricing": pricing,
        "is_steam": steam_flag,
        "products": [
            {
                **p,
                "skus": [
                    {
                        **apply_override(s, overrides.get(s["sku_id"])),
                        "has_override": s["sku_id"] in overrides,
                        "auto_priced": steam_flag
                        and (s["sku_id"] not in overrides)
                        and (float(s.get("unit_price_usd") or 0) > 0 or float(s.get("price_usd") or 0) > 0),
                    }
                    for s in p.get("skus", [])
                ],
            }
            for p in brand.get("products", [])
        ],
    }


_SKIP_VALIDATE_RE = re.compile(r"(voucher|diamond-pins|-pins?$|gift-card|riot-access|-shells|coins-steam|-adventure|-code$)", re.I)
_REGION_SUFFIX_RE = re.compile(
    r"-(cis|eu|ru|us|br|bd|id|latam|mena|my-sg|mysg|my|sg|ph|th|tw|vn|tr|uk|ua|by|kz|ca|au|nz|sa|ae|bh|kw|qa|jp|kr|hk|in|mx|ar|cl|co|cr|pe|uy|za|pl|fr|at|ch|dk|no|se|kh|global|asia|sea|americas|max|uc|tokens|special|exclusive)$",
    re.I,
)
_CURATED_GAME_FAMILIES = [
    ("free-fire", "garena-free-fire"),
    ("pubg-mobile",),
    ("mobile-legends",),
    ("call-of-duty-mobile", "codm-garena"),
    ("delta-force", "garena-deltaforce", "garena-delta-force"),
    ("blood-strike",),
    ("honkai-impact-3rd",),
    ("honkai-star-rail",),
    ("arena-of-valor",),
    ("zenless-zone-zero",),
    ("garena-undawn",),
    ("eafc-mobile",),
    ("tft-mobile",),
    ("bleach-soul-resonance",),
]


def _strip_region_suffixes(slug: str) -> str:
    s = str(slug or "").lower()
    for _ in range(3):
        nxt = _REGION_SUFFIX_RE.sub("", s)
        if nxt == s:
            break
        s = nxt
    return s


def _get_sibling_region_brands(brands: List[Dict[str, Any]], primary_slug: str) -> List[Dict[str, Any]]:
    p_slug = str(primary_slug or "").lower()
    if not p_slug or _SKIP_VALIDATE_RE.search(p_slug):
        return []
    p_base = _strip_region_suffixes(p_slug)
    family = next((fam for fam in _CURATED_GAME_FAMILIES if any(p_slug == pf or p_slug.startswith(pf + "-") for pf in fam)), None)
    seen = {p_slug}
    out: List[Dict[str, Any]] = []
    for b in brands or []:
        slug = str(b.get("slug") or "").lower()
        if not slug or slug in seen or _SKIP_VALIDATE_RE.search(slug):
            continue
        if family:
            matched = any(slug == pf or slug.startswith(pf + "-") for pf in family)
        else:
            matched = len(p_base) >= 4 and _strip_region_suffixes(slug) == p_base
        if not matched:
            continue
        seen.add(slug)
        out.append({"slug": b["slug"], "name": b.get("name") or b["slug"], "region": b.get("region")})
    return out


@app.post("/api/validate")
async def api_validate(request: Request) -> Any:
    body = await request.json()
    brand = body.get("brand")
    if not brand or not isinstance(brand, str):
        raise HTTPException(status_code=400, detail="brand required")
    target_id = (
        body.get("player_id")
        or body.get("steam_login")
        or body.get("account_id")
        or body.get("user_id")
        or body.get("login")
        or body.get("uid")
        or ""
    )
    if is_telegram_brand(brand):
        target = body.get("username") or target_id
        if not target:
            raise HTTPException(status_code=400, detail="username required")
        return await verify_telegram_recipient(brand, target)
    resolved_player_id = str(target_id or body.get("username") or "").strip()
    if not resolved_player_id:
        raise HTTPException(status_code=400, detail="ID yoki login kiriting")
    base_payload: Dict[str, Any] = {"player_id": resolved_player_id}
    srv = body.get("server_id") or body.get("zone_id")
    if srv:
        base_payload["server_id"] = str(srv).strip()
    if body.get("username"):
        base_payload["username"] = str(body["username"]).strip()

    try:
        cat = await get_catalog()
        catalog_brands = cat.get("brands") or []
    except Exception:
        catalog_brands = []
    by_slug = {str(b.get("slug") or "").lower(): b for b in catalog_brands}
    primary_meta = by_slug.get(brand.lower()) or {"slug": brand, "name": brand, "region": None}

    # 1. Fast path: requested region first
    try:
        primary_res = await yupay_validate_player({"brand": brand, **base_payload})
    except YuPayError as e:
        primary_res = {"status": "error", "reason": str(e)}
    if isinstance(primary_res, dict) and primary_res.get("status") == "valid":
        return {
            **primary_res,
            "matched_brand": primary_meta.get("slug") or brand,
            "matched_brand_name": primary_meta.get("name") or brand,
            "matched_region": primary_meta.get("region"),
            "from_other_region": False,
        }

    # 2. Fallback: search suggested_brands + ALL sibling region brands concurrently
    siblings = _get_sibling_region_brands(catalog_brands, brand)
    suggested = primary_res.get("suggested_brands") if isinstance(primary_res, dict) and isinstance(primary_res.get("suggested_brands"), list) else []
    seen_slugs = {brand.lower()}
    candidates: List[Dict[str, Any]] = []
    for sg in suggested:
        s = str(sg or "").lower()
        if not s or s in seen_slugs or _SKIP_VALIDATE_RE.search(s):
            continue
        seen_slugs.add(s)
        m = by_slug.get(s)
        candidates.append({"slug": m["slug"] if m else sg, "name": (m.get("name") if m else sg) or sg, "region": m.get("region") if m else None})
    for sb in siblings:
        s = str(sb.get("slug") or "").lower()
        if s in seen_slugs:
            continue
        seen_slugs.add(s)
        candidates.append(sb)
    candidates = candidates[:20]

    searched_regions: List[str] = [str(primary_meta.get("region") or primary_meta.get("slug") or brand)]
    for c in candidates:
        lbl = str(c.get("region") or c.get("slug"))
        if lbl not in searched_regions:
            searched_regions.append(lbl)

    if candidates:
        found_event = asyncio.Event()
        found_holder: List[Dict[str, Any]] = []
        sem = asyncio.Semaphore(5)

        async def _probe(cand: Dict[str, Any]) -> None:
            if found_event.is_set():
                return
            async with sem:
                if found_event.is_set():
                    return
                try:
                    cr = await yupay_validate_player({"brand": cand["slug"], **base_payload})
                    if isinstance(cr, dict) and cr.get("status") == "valid" and not found_event.is_set():
                        found_holder.append({
                            **cr,
                            "matched_brand": cand["slug"],
                            "matched_brand_name": cand.get("name") or cand["slug"],
                            "matched_region": cand.get("region"),
                            "from_other_region": True,
                            "searched_regions": searched_regions,
                        })
                        found_event.set()
                except Exception:
                    pass

        await asyncio.gather(*(_probe(c) for c in candidates))
        if found_holder:
            return found_holder[0]

    out = dict(primary_res) if isinstance(primary_res, dict) else {"status": "invalid", "name": None}
    out["searched_regions"] = searched_regions
    return out


def _round_price_2(val: Any) -> Optional[float]:
    if val is None or val == "":
        return None
    try:
        return float(Decimal(str(val)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    except (InvalidOperation, ValueError, TypeError):
        return None


def _compute_yupay_expected_price(
    raw_sku: Optional[Dict[str, Any]],
    quantity: Any = None,
    amount_usd: Any = None,
) -> Optional[float]:
    if not raw_sku:
        return None
    kind = raw_sku.get("kind")
    if kind == "unit" and quantity is not None:
        try:
            return _round_price_2(Decimal(str(raw_sku.get("unit_price_usd"))) * Decimal(str(quantity)))
        except (InvalidOperation, ValueError, TypeError):
            return None
    if kind == "amount" and amount_usd is not None:
        try:
            return _round_price_2(Decimal(str(raw_sku.get("unit_price_usd"))) * Decimal(str(amount_usd)))
        except (InvalidOperation, ValueError, TypeError):
            return None
    return _round_price_2(raw_sku.get("price_usd"))


def _is_price_moved_error(err: YuPayError) -> bool:
    parts = [str(err)]
    if isinstance(err.data, dict):
        for k in ("detail", "title", "error"):
            if err.data.get(k):
                parts.append(str(err.data[k]))
    hay = " ".join(parts).lower()
    return bool(re.search(r"price has moved|price.?changed|price.?mismatch", hay))


@app.post("/api/order")
async def api_create_order(request: Request) -> Any:
    body = await request.json()
    user = require_user(request, body)
    sku_id = body.get("sku_id")
    quantity = body.get("quantity")
    norm_amt = _round_price_2(body.get("amount_usd"))
    promo_code_raw = str(body.get("promo_code") or "").strip()
    validated_promo = None
    if promo_code_raw:
        pcheck = db_validate_promo_code(promo_code_raw)
        if not pcheck.get("valid"):
            return JSONResponse(status_code=400, content={"error": pcheck.get("error"), "reason": pcheck.get("reason")})
        validated_promo = pcheck

    merchant_order_id = f"ZV-{user['id']}-{int(time.time() * 1000)}-{secrets.token_hex(3)}"
    payload: Dict[str, Any] = {
        "merchant_order_id": merchant_order_id,
        "sku_id": sku_id,
        "fulfillment_data": body.get("fulfillment_data") or {},
    }
    if quantity is not None:
        payload["quantity"] = quantity
    if norm_amt is not None:
        payload["amount_usd"] = norm_amt

    # Always use YuPay's live wholesale SKU price for expected_price (never the admin's retail override or profit markup).
    raw_sku = await _find_catalog_sku(sku_id, fresh=False)
    if raw_sku is None:
        raw_sku = await _find_catalog_sku(sku_id, fresh=True)
    yupay_expected = _compute_yupay_expected_price(raw_sku, quantity=quantity, amount_usd=norm_amt)
    if yupay_expected is not None:
        payload["expected_price"] = yupay_expected
    else:
        norm_price = _round_price_2(body.get("expected_price"))
        if norm_price is not None:
            payload["expected_price"] = norm_price

    try:
        try:
            r = await yupay_create_order(payload)
        except YuPayError as first_err:
            if not _is_price_moved_error(first_err):
                raise
            fresh_sku = await _find_catalog_sku(sku_id, fresh=True)
            err_price = None
            if isinstance(first_err.data, dict):
                err_price = _round_price_2(
                    first_err.data.get("current_price_usd")
                    or first_err.data.get("price_usd")
                    or first_err.data.get("expected_price")
                )
            retry_price = _compute_yupay_expected_price(fresh_sku, quantity=quantity, amount_usd=norm_amt)
            if retry_price is None:
                retry_price = err_price
            if retry_price is not None:
                payload["expected_price"] = retry_price
            else:
                payload.pop("expected_price", None)
            r = await yupay_create_order(payload)
    except YuPayError as e:
        return JSONResponse(status_code=e.status, content={"error": str(e), "data": e.data})

    override = db_get_price_override(sku_id) if sku_id else None
    retail_uzs = _compute_retail_uzs(
        body.get("brand_slug"),
        raw_sku or {"kind": "amount" if norm_amt is not None else "fixed", "price_usd": r.get("price_usd")},
        override,
        quantity=quantity,
        amount_usd=norm_amt,
    )
    disc_pct = int(validated_promo["discount_percent"]) if validated_promo else 0
    final_uzs = max(0, round(retail_uzs * (1 - disc_pct / 100.0))) if validated_promo else retail_uzs
    if validated_promo:
        db_increment_promo_usage(validated_promo["code"])

    db_upsert_user(user["id"], user.get("username"), user.get("first_name"), user.get("last_name"))
    order_doc = {
        "telegram_user_id": user["id"],
        "merchant_order_id": r["merchant_order_id"],
        "order_id": r.get("order_id"),
        "sku_id": r.get("sku_id"),
        "brand_slug": body.get("brand_slug"),
        "product_name": body.get("product_name"),
        "sku_name": body.get("sku_name"),
        "price_usd": r.get("price_usd"),
        "final_price_uzs": final_uzs,
        "status": r.get("status"),
    }
    db_save_order(order_doc)
    st = str(r.get("status") or "").lower()
    if st in ("delivered", "completed"):
        db_mark_order_notified(r["merchant_order_id"], True)
        sent = await notify_user_order_success(order_doc)
        if not sent:
            db_mark_order_notified(r["merchant_order_id"], False)
    return {
        **r,
        "promo_code": validated_promo["code"] if validated_promo else None,
        "discount_percent": disc_pct,
        "final_price_uzs": final_uzs,
    }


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
        st = str(r.get("status") or "").lower()
        if st in ("delivered", "completed") and not local.get("notified_done"):
            db_mark_order_notified(order_id, True)
            local["status"] = r.get("status")
            sent = await notify_user_order_success(local)
            if not sent:
                db_mark_order_notified(order_id, False)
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


# ---- Online Chat (Mini App <-> Admin Bot) ----
_chat_last_sent_at: Dict[int, float] = {}


@app.get("/api/chat/messages")
async def api_chat_messages(request: Request) -> Any:
    user = require_user(request)
    return {"messages": db_get_chat_messages(user["id"], 50)}


@app.post("/api/chat/send")
async def api_chat_send(request: Request) -> Any:
    body = await request.json()
    user = require_user(request, body)
    raw = body.get("text") if isinstance(body.get("text"), str) else ""
    text = raw.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Message text required")
    if len(text) > 1500:
        raise HTTPException(status_code=400, detail="Message is too long (max 1500 chars)")
    uid = int(user["id"])
    now = time.time()
    if now - _chat_last_sent_at.get(uid, 0.0) < 1.0:
        raise HTTPException(status_code=429, detail="Please wait a moment before sending again")
    _chat_last_sent_at[uid] = now
    db_upsert_user(uid, user.get("username"), user.get("first_name"), user.get("last_name"))
    full_name = f"{user.get('first_name') or ''} {user.get('last_name') or ''}".strip() or user.get("username") or "User"
    msg = db_save_chat_message(
        telegram_user_id=uid,
        user_name=full_name,
        username=user.get("username"),
        direction="user",
        text=text,
    )
    delivered = await notify_admins_chat_message(msg, username=user.get("username"))
    return {"ok": True, "message": msg, "notified": delivered}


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


@app.get("/api/admin/pricing")
async def api_admin_get_pricing(request: Request) -> Any:
    require_admin_user(request)
    return db_get_pricing_settings()


@app.post("/api/admin/pricing")
async def api_admin_set_pricing(request: Request) -> Any:
    require_admin_user(request)
    body = await request.json()
    saved = db_set_pricing_settings(body)
    return {"ok": True, "pricing": saved}


@app.get("/api/admin/promos")
async def api_admin_get_promos(request: Request) -> Any:
    require_admin_user(request)
    return {"promos": db_get_all_promos()}


@app.post("/api/admin/promos")
async def api_admin_create_promo(request: Request) -> Any:
    admin_u = require_admin_user(request)
    body = await request.json()
    clean_code = re.sub(r"[^A-Z0-9_-]", "", str(body.get("code") or "").strip().upper())
    if len(clean_code) < 2 or len(clean_code) > 32:
        raise HTTPException(status_code=400, detail="Kod 2–32 belgi bo'lishi kerak")
    try:
        disc = int(round(float(body.get("discount_percent") or 0)))
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Noto'g'ri chegirma")
    if disc < 1 or disc > 90:
        raise HTTPException(status_code=400, detail="Chegirma 1% dan 90% gacha bo'lishi kerak")
    exp_iso = None
    raw_exp = body.get("expires_at")
    if raw_exp:
        ts = _parse_iso_ts(raw_exp)
        if ts > time.time():
            exp_iso = datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()
    if not exp_iso:
        try:
            mins = float(body.get("duration_minutes") or 0)
        except (TypeError, ValueError):
            mins = 0
        if mins < 1 or mins > 525600:
            raise HTTPException(status_code=400, detail="Amal qilish vaqtini kiriting")
        exp_iso = datetime.fromtimestamp(time.time() + mins * 60, tz=timezone.utc).isoformat()
    max_u = int(body.get("max_uses") or 0)
    saved = db_save_promo(clean_code, disc, exp_iso, max_uses=max_u, created_by=admin_u["id"])
    return {"ok": True, "promo": saved}


@app.post("/api/admin/promos/{code}/toggle")
async def api_admin_toggle_promo(code: str, request: Request) -> Any:
    require_admin_user(request)
    updated = db_toggle_promo(code)
    if not updated:
        raise HTTPException(status_code=404, detail="Promokod topilmadi")
    return {"ok": True, "promo": updated}


@app.delete("/api/admin/promos/{code}")
async def api_admin_delete_promo(code: str, request: Request) -> Any:
    require_admin_user(request)
    db_delete_promo(code)
    return {"ok": True}


@app.get("/api/top-donators")
async def api_top_donators(limit: int = 100) -> Any:
    return db_get_top_donators(limit)


@app.get("/api/reviews")
async def api_get_reviews(limit: int = 50) -> Any:
    return {"reviews": db_get_reviews(limit), "total": db_count_reviews()}


@app.get("/api/reviews/eligibility")
async def api_review_eligibility(request: Request, order_id: Optional[str] = None) -> Any:
    user = get_request_user(request)
    if not user:
        return {"can_review": False, "reason": "unauthorized", "error": "Telegram orqali kiring", "orders": []}
    check = db_can_user_review(user["id"], order_id)
    avail = [
        {
            "merchant_order_id": o.get("merchant_order_id"),
            "sku_name": o.get("sku_name") or o.get("product_name") or o.get("sku_id"),
            "created_at": o.get("created_at"),
        }
        for o in db_get_reviewable_orders(user["id"])
    ]
    return {
        "can_review": bool(check["ok"]),
        "reason": None if check["ok"] else check.get("reason"),
        "error": None if check["ok"] else check.get("error"),
        "order_id": check.get("order_id") if check["ok"] else None,
        "orders": avail,
    }


@app.post("/api/reviews")
async def api_post_review(request: Request) -> Any:
    user = require_user(request)
    body = await request.json()
    text = str(body.get("text") or "").strip()
    if len(text) < 2:
        raise HTTPException(status_code=400, detail="Izoh kamida 2 ta belgi bo'lishi kerak")
    if len(text) > 500:
        raise HTTPException(status_code=400, detail="Izoh 500 belgidan oshmasligi kerak")
    rating = max(1, min(5, int(round(float(body.get("rating") or 5)))))
    req_order_id = str(body.get("order_id") or "").strip()[:80] or None
    elig = db_can_user_review(user["id"], req_order_id)
    if not elig["ok"]:
        raise HTTPException(status_code=403, detail=elig["error"])
    user_name = f"{user.get('first_name') or ''} {user.get('last_name') or ''}".strip() or user.get("username") or "Mijoz"
    db_upsert_user(user["id"], user.get("username"), user.get("first_name"), user.get("last_name"))
    review = db_save_review({
        "telegram_user_id": user["id"],
        "user_name": user_name,
        "username": user.get("username"),
        "rating": rating,
        "text": text,
        "order_id": elig["order_id"],
        "source": "app",
    })
    return {"ok": True, "review": review}


@app.delete("/api/admin/reviews/{review_id}")
async def api_admin_delete_review(review_id: int, request: Request) -> Any:
    require_admin_user(request)
    if not db_delete_review(review_id):
        raise HTTPException(status_code=404, detail="Izoh topilmadi")
    return {"ok": True}


# ==============================================================================
# 9B. EMBEDDED MINI APP DESIGN (HTML + CSS + JS — SINGLE-FILE EDITION)
# ==============================================================================
INDEX_HTML = "<!DOCTYPE html>\n<html lang=\"uz\">\n<head>\n<meta charset=\"UTF-8\" />\n<meta name=\"viewport\" content=\"width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no, viewport-fit=cover\" />\n<meta name=\"theme-color\" content=\"#05060f\" />\n<title>Zenvoria — Game Top-Up</title>\n<link rel=\"preconnect\" href=\"https://fonts.googleapis.com\">\n<link rel=\"preconnect\" href=\"https://fonts.gstatic.com\" crossorigin>\n<link href=\"https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700;800&display=swap\" rel=\"stylesheet\">\n<link rel=\"stylesheet\" href=\"/css/style.css\" />\n<script src=\"https://telegram.org/js/telegram-web-app.js\"></script>\n</head>\n<body>\n  <div id=\"snow-layer\" class=\"snow-layer\" aria-hidden=\"true\"></div>\n  <div id=\"splash\" class=\"splash\" role=\"status\" aria-live=\"polite\" aria-label=\"Zenvoria\">\n    <div class=\"splash-aurora\" aria-hidden=\"true\"></div>\n    <div class=\"splash-core\">\n      <div class=\"splash-radar\" aria-hidden=\"true\">\n        <span class=\"splash-ring r1\"></span>\n        <span class=\"splash-ring r2\"></span>\n        <span class=\"splash-sweep\"></span>\n        <span class=\"splash-logo\">\n          <svg width=\"46\" height=\"46\" viewBox=\"0 0 40 40\" fill=\"none\">\n            <defs>\n              <linearGradient id=\"zSplashGrad\" x1=\"4\" y1=\"4\" x2=\"36\" y2=\"36\" gradientUnits=\"userSpaceOnUse\">\n                <stop offset=\"0%\" stop-color=\"#e9d5ff\"/>\n                <stop offset=\"48%\" stop-color=\"#8b5cf6\"/>\n                <stop offset=\"100%\" stop-color=\"#22d3ee\"/>\n              </linearGradient>\n            </defs>\n            <path d=\"M9 8h24l-3.2 6.8H19.4L30.8 25l-2.6 7H6l3.4-7h10.8L8.4 14.6 9 8z\" fill=\"url(#zSplashGrad)\"/>\n          </svg>\n        </span>\n      </div>\n      <div class=\"splash-brand\">ZEN<span>VORIA</span></div>\n      <div class=\"splash-status\">\n        <svg class=\"splash-search-ico\" width=\"14\" height=\"14\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2.4\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><circle cx=\"11\" cy=\"11\" r=\"7\"/><path d=\"m20 20-3.5-3.5\"/></svg>\n        <span id=\"splash-text\">Zenvoria poisk...</span>\n      </div>\n      <div class=\"splash-bar\" aria-hidden=\"true\"><span class=\"splash-bar-fill\"></span></div>\n    </div>\n  </div>\n  <div id=\"app\">\n    <header class=\"topbar\">\n      <button type=\"button\" class=\"brand brand-btn\" onclick=\"setRoute('home')\" aria-label=\"Zenvoria\">\n        <span class=\"logo-mark\" aria-hidden=\"true\">\n          <svg width=\"34\" height=\"34\" viewBox=\"0 0 40 40\" fill=\"none\">\n            <defs>\n              <linearGradient id=\"zLogoGrad\" x1=\"4\" y1=\"4\" x2=\"36\" y2=\"36\" gradientUnits=\"userSpaceOnUse\">\n                <stop offset=\"0%\" stop-color=\"#c084fc\"/>\n                <stop offset=\"50%\" stop-color=\"#7c3aed\"/>\n                <stop offset=\"100%\" stop-color=\"#22d3ee\"/>\n              </linearGradient>\n            </defs>\n            <path d=\"M9 8h24l-3.2 6.8H19.4L30.8 25l-2.6 7H6l3.4-7h10.8L8.4 14.6 9 8z\" fill=\"url(#zLogoGrad)\"/>\n            <path d=\"M9 8h24l-3.2 6.8H19.4\" stroke=\"rgba(255,255,255,.45)\" stroke-width=\"1\" stroke-linejoin=\"round\"/>\n          </svg>\n        </span>\n        <span class=\"brand-text\">\n          <span class=\"brand-name\">ZEN<span class=\"brand-accent\">VORIA</span></span>\n          <span class=\"brand-sub\" data-i18n=\"brand_sub\">GAME • TOP-UP • SERVICE</span>\n        </span>\n      </button>\n\n      <div class=\"topbar-right\">\n        <div class=\"user-pill\" id=\"user-pill\">\n          <div id=\"user-avatar\" class=\"avatar\" onclick=\"setRoute('profile')\"></div>\n          <div class=\"user-pill-info\" onclick=\"setRoute('profile')\">\n            <div class=\"user-pill-name\"><span id=\"topbar-name\">Zenvoria</span> <span class=\"user-pill-chev\">›</span></div>\n            <div class=\"user-pill-bal\" id=\"balance\">0 so'm</div>\n          </div>\n          <button type=\"button\" class=\"user-pill-plus\" onclick=\"openTopup()\" aria-label=\"Top up\">+</button>\n        </div>\n        <button type=\"button\" id=\"snow-toggle\" class=\"icon-btn active\" aria-label=\"Snow\" aria-pressed=\"true\" title=\"Qor\">\n          <svg width=\"17\" height=\"17\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.85\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\">\n            <path d=\"M12 2v20M2 12h20\"/>\n            <path d=\"m4.9 4.9 14.2 14.2M19.1 4.9 4.9 19.1\"/>\n            <path d=\"M12 5.5 9.8 3.3M12 5.5l2.2-2.2M12 18.5l-2.2 2.2M12 18.5l2.2 2.2\"/>\n            <path d=\"M5.5 12 3.3 9.8M5.5 12l-2.2 2.2M18.5 12l2.2-2.2M18.5 12l2.2 2.2\"/>\n          </svg>\n        </button>\n      </div>\n    </header>\n\n    <main id=\"view\"></main>\n\n    <nav class=\"bottomnav\">\n      <button class=\"navbtn active\" data-route=\"home\">\n        <span class=\"navicon\">\n          <svg width=\"21\" height=\"21\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.9\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\">\n            <path d=\"M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z\"/>\n          </svg>\n        </span><span data-i18n=\"nav_home\">Asosiy</span>\n      </button>\n      <button class=\"navbtn\" data-route=\"catalog\">\n        <span class=\"navicon\">\n          <svg width=\"21\" height=\"21\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.9\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\">\n            <rect x=\"2\" y=\"6\" width=\"20\" height=\"12\" rx=\"6\"/>\n            <path d=\"M6 12h4M8 10v4\"/>\n            <circle cx=\"15\" cy=\"11\" r=\"1\" fill=\"currentColor\" stroke=\"none\"/>\n            <circle cx=\"18\" cy=\"13\" r=\"1\" fill=\"currentColor\" stroke=\"none\"/>\n          </svg>\n        </span><span data-i18n=\"nav_catalog\">Do'kon</span>\n      </button>\n      <button class=\"navbtn\" data-route=\"orders\">\n        <span class=\"navicon\">\n          <svg width=\"21\" height=\"21\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.9\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\">\n            <path d=\"M6 3h12v18l-3-2-3 2-3-2-3 2z\"/>\n            <path d=\"M9 8h6M9 12h6\"/>\n          </svg>\n          <span class=\"nav-badge\" id=\"orders-badge\" hidden>0</span>\n        </span><span data-i18n=\"nav_orders\">Buyurtmalar</span>\n      </button>\n      <button class=\"navbtn\" data-route=\"profile\">\n        <span class=\"navicon\">\n          <svg width=\"21\" height=\"21\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.9\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\">\n            <circle cx=\"12\" cy=\"8\" r=\"4\"/>\n            <path d=\"M4 21c0-4 3.6-6 8-6s8 2 8 6\"/>\n          </svg>\n        </span><span data-i18n=\"nav_profile\">Profil</span>\n      </button>\n      <button class=\"navbtn\" data-route=\"admin\" id=\"nav-admin\" hidden>\n        <span class=\"navicon\">\n          <svg width=\"21\" height=\"21\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.9\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\">\n            <path d=\"M12 3 4 6v6c0 4.5 3.4 7.8 8 9 4.6-1.2 8-4.5 8-9V6z\"/>\n            <path d=\"m9 12 2 2 4-4\"/>\n          </svg>\n        </span><span data-i18n=\"nav_admin\">Admin</span>\n      </button>\n    </nav>\n  </div>\n\n  <!-- Modal -->\n  <div id=\"modal\" class=\"modal\" hidden>\n    <div class=\"modal-backdrop\" data-close></div>\n    <div class=\"modal-sheet\">\n      <div class=\"modal-handle\"></div>\n      <div id=\"modal-body\"></div>\n    </div>\n  </div>\n\n  <div id=\"toast\" class=\"toast\" hidden></div>\n\n  <script src=\"/js/app.js\"></script>\n</body>\n</html>"

STYLE_CSS = ":root{\n  --bg:#05060f;--bg2:#0d1022;\n  --card:rgba(18,21,40,.78);--card2:rgba(28,32,58,.72);\n  --border:rgba(139,108,255,.16);\n  --border-soft:rgba(255,255,255,.08);\n  --text:#f4f5ff;--muted:#9aa1c2;\n  --accent:#8b5cf6;--accent2:#22d3ee;\n  --good:#34d399;--warn:#ffcc66;--bad:#ff7373;\n  --grad:linear-gradient(135deg,#9333ea 0%,#6366f1 55%,#22d3ee 100%);\n  --glass:rgba(10,12,24,.9);\n  --blur:blur(22px) saturate(180%);\n  --shine:inset 0 1px 0 rgba(255,255,255,.1);\n  --radius:18px;--radius-sm:13px;\n  --safe-bottom:max(env(safe-area-inset-bottom,0px),var(--tg-safe-area-inset-bottom,0px));\n}\n\n/* Base */\n*{box-sizing:border-box;margin:0;padding:0}\n[hidden]{display:none!important}\nhtml,body{height:100%;overflow:hidden;background:var(--bg);color:var(--text);font-family:'Manrope',system-ui,sans-serif;-webkit-font-smoothing:antialiased}\nbody{display:flex;justify-content:center}\nbutton,input,select,textarea{font-family:inherit}\nbutton{-webkit-tap-highlight-color:transparent}\n:focus-visible{outline:2px solid var(--accent2);outline-offset:2px}\n#app{\n  width:100%;max-width:480px;height:100vh;height:var(--tg-viewport-stable-height,100dvh);\n  display:flex;flex-direction:column;position:relative;\n  background:\n    radial-gradient(ellipse 90% 45% at 80% 0%,rgba(139,92,246,.22),transparent 58%),\n    radial-gradient(ellipse 70% 40% at 0% 32%,rgba(34,211,238,.12),transparent 55%),\n    radial-gradient(ellipse 80% 45% at 50% 100%,rgba(99,102,241,.16),transparent 60%),\n    var(--bg);\n}\n.avatar img,.profile-avatar img,.brand-logo img,.product-img img,.brand-hero img{width:100%;height:100%;object-fit:cover}\n\n/* Topbar */\n.topbar{\n  display:flex;align-items:center;justify-content:space-between;gap:8px;\n  padding:10px 14px;padding-top:calc(10px + env(safe-area-inset-top));\n  background:rgba(7,8,18,.86);backdrop-filter:var(--blur);-webkit-backdrop-filter:var(--blur);\n  border-bottom:1px solid rgba(255,255,255,.06);z-index:10;\n}\n.brand-btn{display:flex;align-items:center;gap:8px;background:none;border:0;color:inherit;cursor:pointer;text-align:left;min-width:0;padding:2px 0}\n.logo-mark{display:grid;place-items:center;flex-shrink:0;filter:drop-shadow(0 0 12px rgba(139,92,246,.55))}\n.brand-text{display:flex;flex-direction:column;min-width:0}\n.brand-name{font-size:15px;font-weight:800;letter-spacing:.03em;line-height:1.05;color:#fff;white-space:nowrap}\n.brand-accent{background:linear-gradient(90deg,#c084fc,#22d3ee);-webkit-background-clip:text;background-clip:text;-webkit-text-fill-color:transparent}\n.brand-sub{font-size:7.5px;font-weight:700;letter-spacing:.12em;color:var(--muted);margin-top:2px;white-space:nowrap}\n\n.topbar-right{display:flex;align-items:center;gap:7px;flex-shrink:0}\n.user-pill{\n  display:flex;align-items:center;gap:7px;padding:4px 5px 4px 4px;border-radius:999px;\n  background:rgba(20,22,42,.92);border:1px solid rgba(139,108,255,.28);\n  box-shadow:inset 0 1px 0 rgba(255,255,255,.08),0 4px 16px rgba(0,0,0,.35);\n}\n.avatar{\n  width:32px;height:32px;flex-shrink:0;border-radius:50%;\n  background:linear-gradient(135deg,#7c3aed,#22d3ee);border:1.5px solid rgba(192,132,252,.5);\n  display:grid;place-items:center;font-size:12px;font-weight:800;color:#fff;overflow:hidden;cursor:pointer;\n}\n.user-pill-info{display:flex;flex-direction:column;justify-content:center;min-width:0;max-width:96px;cursor:pointer}\n.user-pill-name{display:flex;align-items:center;gap:3px;font-size:10.5px;font-weight:700;color:#d6dbff;line-height:1.15;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}\n.user-pill-name span:first-child{overflow:hidden;text-overflow:ellipsis}\n.user-pill-chev{color:var(--muted);font-size:12px;flex-shrink:0}\n.user-pill-bal{font-size:11px;font-weight:800;color:#fff;line-height:1.2;white-space:nowrap;font-variant-numeric:tabular-nums}\n.user-pill-plus{\n  width:25px;height:25px;flex-shrink:0;border-radius:50%;border:0;\n  background:linear-gradient(135deg,#8b5cf6,#6366f1);color:#fff;\n  font-size:16px;font-weight:700;line-height:1;display:grid;place-items:center;cursor:pointer;\n  box-shadow:0 0 12px rgba(139,92,246,.55),inset 0 1px 0 rgba(255,255,255,.3);\n  transition:transform .12s ease;\n}\n.user-pill-plus:active{transform:scale(.9)}\n.icon-btn{\n  width:34px;height:34px;flex-shrink:0;border-radius:50%;\n  border:1px solid rgba(255,255,255,.1);background:rgba(20,22,42,.8);color:var(--muted);\n  display:grid;place-items:center;cursor:pointer;transition:background .2s,color .2s,border-color .2s,box-shadow .2s,transform .14s;\n}\n.icon-btn:active{transform:scale(.92)}\n.icon-btn.active{border-color:rgba(125,211,252,.45);color:#cfefff;box-shadow:0 0 14px rgba(34,211,238,.22)}\n\n/* View */\nmain#view{flex:1;overflow-y:auto;padding:12px 14px calc(86px + var(--safe-bottom));scrollbar-width:none}\nmain#view::-webkit-scrollbar{display:none}\n\n/* Docked Bottom Nav */\n.bottomnav{\n  position:absolute;left:0;right:0;bottom:0;\n  display:flex;align-items:center;justify-content:space-around;gap:2px;\n  padding:8px 8px calc(8px + var(--safe-bottom));\n  background:var(--glass);backdrop-filter:var(--blur);-webkit-backdrop-filter:var(--blur);\n  border-top:1px solid rgba(139,108,255,.16);\n  box-shadow:0 -10px 30px rgba(0,0,0,.45);z-index:10;\n}\n.navbtn{\n  flex:1;min-width:0;display:flex;flex-direction:column;align-items:center;gap:4px;\n  padding:4px 2px;border:0;background:none;color:#8a90b3;\n  font-size:10.5px;font-weight:700;cursor:pointer;transition:color .2s ease;\n}\n.navicon{position:relative;display:grid;place-items:center;line-height:1;transition:transform .2s ease,filter .2s ease}\n.navbtn.active{color:#c084fc}\n.navbtn.active .navicon{transform:translateY(-1px);filter:drop-shadow(0 0 10px rgba(168,85,247,.75))}\n.navbtn.active[data-route=\"home\"] .navicon svg path{fill:#a855f7;stroke:#c084fc}\n.nav-badge{\n  position:absolute;top:-5px;right:-9px;min-width:16px;height:16px;padding:0 4px;\n  border-radius:999px;background:linear-gradient(135deg,#a855f7,#ec4899);color:#fff;\n  font-size:9.5px;font-weight:800;display:grid;place-items:center;\n  border:1.5px solid var(--bg);box-shadow:0 2px 8px rgba(168,85,247,.55);\n}\n\n/* Home Hero */\n.z-hero{\n  position:relative;overflow:hidden;border-radius:20px;min-height:192px;\n  padding:16px 15px 14px;margin-bottom:12px;\n  border:1px solid rgba(139,108,255,.28);\n  background:#090b1a;\n  box-shadow:0 14px 36px rgba(0,0,0,.5),inset 0 1px 0 rgba(255,255,255,.12);\n  display:flex;flex-direction:column;justify-content:space-between;gap:14px;\n}\n.z-hero-bg{\n  position:absolute;inset:0;width:100%;height:100%;object-fit:cover;object-position:right center;\n  pointer-events:none;z-index:0;\n}\n.z-hero-scrim{\n  position:absolute;inset:0;pointer-events:none;z-index:1;\n  background:linear-gradient(90deg,#080a18 0%,#0b0d20 34%,rgba(12,13,34,.82) 52%,rgba(12,13,34,.18) 72%,rgba(9,11,26,.08) 100%);\n}\n.z-hero-top{position:relative;z-index:2;max-width:58%}\n.z-hero-chip{\n  display:inline-flex;align-items:center;gap:5px;padding:4px 10px;border-radius:999px;\n  background:rgba(28,31,58,.78);border:1px solid rgba(167,139,250,.32);\n  font-size:10px;font-weight:800;letter-spacing:.08em;text-transform:uppercase;color:#e9d5ff;\n  margin-bottom:9px;\n}\n.z-hero-chip .bolt{color:#22d3ee;display:inline-flex;align-items:center}\n.z-hero-title{font-size:28px;font-weight:800;font-style:italic;line-height:.94;letter-spacing:-.025em;text-transform:uppercase;color:#fff;text-shadow:0 4px 16px rgba(0,0,0,.7)}\n.z-hero-title .grad{display:block;background:linear-gradient(90deg,#c084fc 0%,#818cf8 48%,#22d3ee 100%);-webkit-background-clip:text;background-clip:text;-webkit-text-fill-color:transparent;filter:drop-shadow(0 3px 12px rgba(99,102,241,.45))}\n.z-hero-desc{margin-top:8px;font-size:12px;font-weight:600;line-height:1.38;color:#d6dbff;text-shadow:0 2px 10px rgba(0,0,0,.85)}\n.z-hero-orb-mark{\n  position:absolute;right:11%;top:42%;transform:translateY(-50%) rotate(-6deg);z-index:2;\n  pointer-events:none;font-size:52px;font-weight:800;font-style:italic;line-height:1;\n  background:linear-gradient(135deg,#f5d0fe 0%,#a855f7 45%,#22d3ee 100%);\n  -webkit-background-clip:text;background-clip:text;-webkit-text-fill-color:transparent;\n  filter:drop-shadow(0 0 18px rgba(168,85,247,.9)) drop-shadow(0 0 34px rgba(34,211,238,.65));\n}\n.z-hero-trust{position:relative;z-index:2;display:flex;align-items:center;gap:12px;flex-wrap:wrap}\n.z-trust-item{display:flex;align-items:center;gap:6px}\n.z-trust-icon{\n  width:24px;height:24px;border-radius:50%;flex-shrink:0;\n  display:grid;place-items:center;\n  background:rgba(139,92,246,.22);border:1px solid rgba(167,139,250,.32);color:#e9d5ff;\n}\n.z-trust-text{display:flex;flex-direction:column;line-height:1.1}\n.z-trust-text strong{font-size:10px;font-weight:800;color:#fff}\n.z-trust-text span{font-size:8.5px;color:#aeb5d8;font-weight:600}\n\n/* Wallet Card */\n.z-wallet{\n  position:relative;overflow:hidden;border-radius:18px;padding:12px 13px;margin-bottom:12px;\n  display:flex;align-items:center;justify-content:space-between;gap:10px;\n  background:\n    radial-gradient(ellipse 80% 100% at 15% 50%,rgba(124,58,237,.32),transparent 65%),\n    radial-gradient(ellipse 70% 100% at 95% 80%,rgba(34,211,238,.22),transparent 60%),\n    rgba(13,15,30,.92);\n  border:1px solid rgba(139,92,246,.4);\n  box-shadow:0 8px 26px rgba(99,102,241,.22),inset 0 1px 0 rgba(255,255,255,.12),inset 0 -1px 0 rgba(34,211,238,.35);\n}\n.z-wallet-left{display:flex;align-items:center;gap:11px;background:none;border:0;color:inherit;text-align:left;cursor:pointer;min-width:0;padding:0}\n.z-wallet-icon{\n  width:42px;height:42px;flex-shrink:0;border-radius:13px;display:grid;place-items:center;\n  background:linear-gradient(135deg,rgba(139,92,246,.38),rgba(99,102,241,.22));\n  border:1px solid rgba(192,132,252,.4);color:#e9d5ff;\n  box-shadow:0 4px 16px rgba(139,92,246,.32);\n}\n.z-wallet-label{font-size:11px;font-weight:600;color:#aeb5d8}\n.z-wallet-value{font-size:18px;font-weight:800;color:#fff;line-height:1.15;display:flex;align-items:center;gap:4px;white-space:nowrap;font-variant-numeric:tabular-nums}\n.z-wallet-value .chev{color:#8a90b3;font-size:16px}\n.z-wallet-status{\n  flex-shrink:0;display:flex;flex-direction:column;justify-content:center;gap:4px;\n  padding:8px 11px;border-radius:13px;cursor:pointer;\n  background:rgba(10,12,26,.65);border:1px solid rgba(255,255,255,.08);text-align:left;\n}\n.z-online-row{display:flex;align-items:center;gap:6px;font-size:11px;font-weight:800;color:#34d399}\n.z-online-dot{width:7px;height:7px;border-radius:50%;background:#34d399;box-shadow:0 0 8px #34d399}\n.z-online-sub{display:inline-flex;align-items:center;gap:4px;font-size:10px;font-weight:600;color:#cbd1f0;white-space:nowrap}\n\n/* 3 Quick Actions */\n.z-actions{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:9px;margin-bottom:16px}\n.z-action-card{\n  position:relative;overflow:hidden;border-radius:16px;padding:12px 10px 11px;\n  display:flex;flex-direction:column;align-items:flex-start;gap:10px;text-align:left;\n  background:rgba(16,18,36,.88);border:1px solid rgba(139,108,255,.22);\n  box-shadow:inset 0 1px 0 rgba(255,255,255,.09);cursor:pointer;\n  transition:transform .14s ease,border-color .2s ease;\n}\n.z-action-card:active{transform:scale(.97)}\n.z-action-card.tone-violet{background:radial-gradient(circle at 85% 15%,rgba(147,51,234,.28),transparent 62%),rgba(16,18,36,.9)}\n.z-action-card.tone-cyan{background:radial-gradient(circle at 85% 15%,rgba(34,211,238,.22),transparent 62%),rgba(16,18,36,.9)}\n.z-action-card.tone-pink{background:radial-gradient(circle at 85% 15%,rgba(192,132,252,.24),transparent 62%),rgba(16,18,36,.9)}\n.z-action-icon{\n  width:34px;height:34px;border-radius:11px;display:grid;place-items:center;\n  border:1px solid rgba(255,255,255,.16);color:#fff;\n}\n.tone-violet .z-action-icon{background:linear-gradient(135deg,#7c3aed,#a855f7)}\n.tone-cyan .z-action-icon{background:linear-gradient(135deg,#0891b2,#22d3ee)}\n.tone-pink .z-action-icon{background:linear-gradient(135deg,#6d28d9,#c084fc)}\n.z-action-body{width:100%;display:flex;align-items:flex-end;justify-content:space-between;gap:4px}\n.z-action-title{font-size:12px;font-weight:800;color:#fff;line-height:1.15}\n.z-action-sub{font-size:9.5px;font-weight:500;color:var(--muted);line-height:1.25;margin-top:2px}\n.z-action-chev{color:#a855f7;font-size:15px;font-weight:800;line-height:1;flex-shrink:0}\n\n/* Featured Games Section */\n.section{margin-bottom:16px}\n.section-head{display:flex;align-items:center;justify-content:space-between;margin-bottom:10px}\n.section-title{font-size:16px;font-weight:800;display:flex;align-items:center;gap:7px;color:#fff}\n.section-title svg{color:#818cf8}\n.section-link{font-size:12px;font-weight:700;color:#cbd1f0;background:none;border:0;cursor:pointer;display:inline-flex;align-items:center;gap:3px}\n\n.z-games-3{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:9px;margin-bottom:9px}\n.z-games-2{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:9px}\n.z-game-card{\n  position:relative;overflow:hidden;border-radius:16px;border:1px solid rgba(139,108,255,.22);\n  background:#0d1022;cursor:pointer;text-align:left;padding:0;\n  box-shadow:0 8px 22px rgba(0,0,0,.38);transition:transform .14s ease,border-color .2s ease;\n}\n.z-games-3 .z-game-card{aspect-ratio:0.84}\n.z-games-2 .z-game-card{aspect-ratio:1.62}\n.z-game-card:hover{border-color:rgba(167,139,250,.55)}\n.z-game-card:active{transform:scale(.97)}\n.z-game-card img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;object-position:center top}\n.z-game-scrim{position:absolute;inset:0;background:linear-gradient(180deg,rgba(8,10,22,0) 36%,rgba(8,10,22,.82) 74%,rgba(6,7,18,.96) 100%)}\n.z-game-info{position:absolute;left:9px;right:8px;bottom:9px;display:flex;align-items:flex-end;justify-content:space-between;gap:6px;z-index:2}\n.z-game-text{min-width:0}\n.z-game-name{font-size:12px;font-weight:800;color:#fff;line-height:1.15;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}\n.z-games-2 .z-game-name{font-size:13px}\n.z-game-sub{font-size:9px;font-weight:600;color:#b8bfdc;margin-top:2px;line-height:1.2;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}\n.z-game-arrow{\n  width:22px;height:22px;flex-shrink:0;border-radius:50%;\n  background:rgba(139,92,246,.32);border:1px solid rgba(192,132,252,.4);\n  color:#f3e8ff;display:grid;place-items:center;font-size:13px;font-weight:800;\n}\n\n/* Support Strip */\n.z-support{\n  display:flex;align-items:center;justify-content:space-between;gap:10px;\n  padding:11px 12px;border-radius:16px;margin-top:14px;\n  background:linear-gradient(90deg,rgba(16,20,38,.94),rgba(20,18,46,.92));\n  border:1px solid rgba(139,108,255,.22);\n  box-shadow:inset 0 1px 0 rgba(255,255,255,.08);\n}\n.z-support-left{display:flex;align-items:center;gap:9px;min-width:0}\n.z-support-dot{width:7px;height:7px;flex-shrink:0;border-radius:50%;background:#34d399;box-shadow:0 0 8px #34d399}\n.z-support-icon{color:#38bdf8;flex-shrink:0;display:grid;place-items:center}\n.z-support-title{font-size:12px;font-weight:800;color:#fff;line-height:1.2}\n.z-support-sub{font-size:10px;font-weight:500;color:var(--muted);line-height:1.25;margin-top:1px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}\n.z-support-btn{\n  flex-shrink:0;display:inline-flex;align-items:center;gap:6px;\n  padding:9px 14px;border-radius:999px;border:0;cursor:pointer;\n  background:linear-gradient(135deg,#9333ea 0%,#6366f1 100%);color:#fff;\n  font-size:12px;font-weight:800;\n  box-shadow:0 6px 18px rgba(139,92,246,.45),inset 0 1px 0 rgba(255,255,255,.25);\n  transition:transform .12s ease;\n}\n.z-support-btn:active{transform:scale(.95)}\n\n/* Shared Cards */\n.product,.order-card,.admin-card,.stat-card,.admin-item,.brand-card,.searchbar,.cat-chip{background:var(--card);border:1px solid var(--border);box-shadow:var(--shine)}\n\n/* Categories */\n.cat-row{display:flex;gap:8px;overflow-x:auto;padding-bottom:4px;scrollbar-width:none}\n.cat-row::-webkit-scrollbar{display:none}\n.cat-chip{flex:0 0 auto;display:inline-flex;align-items:center;gap:6px;padding:9px 14px;border-radius:999px;cursor:pointer;white-space:nowrap;font-size:12.5px;font-weight:700;color:var(--text);transition:background .2s,border-color .2s,transform .12s}\n.cat-chip:active{transform:scale(.96)}\n.cat-chip svg{width:14px;height:14px;flex-shrink:0;color:var(--accent2)}\n.cat-chip.active{background:var(--grad);border-color:transparent;color:#fff;box-shadow:0 4px 16px rgba(139,92,246,.35)}\n.cat-chip.active svg{color:#fff}\n.cat-chip .dot{width:6px;height:6px;border-radius:50%;background:var(--accent2)}\n.cat-chip.active .dot{background:#fff}\n\n/* Do'kon (Catalog) Header & Brand Cards */\n.cat-head{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:12px}\n.cat-head-left{display:flex;align-items:center;gap:10px;min-width:0}\n.cat-head-title{font-size:18px;font-weight:800;color:#fff;line-height:1.15}\n.cat-head-sub{font-size:11px;font-weight:600;color:var(--muted);margin-top:2px}\n.cat-count-pill{flex-shrink:0;padding:5px 10px;border-radius:999px;font-size:11px;font-weight:800;color:var(--accent2);background:rgba(34,211,238,.12);border:1px solid rgba(34,211,238,.28)}\n.brand-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:11px}\n.brand-card{\n  position:relative;overflow:hidden;display:flex;flex-direction:column;justify-content:flex-end;\n  aspect-ratio:1.06;padding:0;border-radius:18px;cursor:pointer;text-align:left;\n  background:radial-gradient(circle at 75% 20%,rgba(139,92,246,.22),transparent 60%),#0e1124;\n  border:1px solid rgba(139,108,255,.22);box-shadow:0 8px 22px rgba(0,0,0,.38);\n  transition:transform .14s ease,border-color .2s ease,box-shadow .2s ease;\n}\n.brand-card:hover{border-color:rgba(167,139,250,.55);box-shadow:0 12px 26px rgba(139,92,246,.24)}\n.brand-card:active{transform:scale(.97)}\n.brand-logo{position:absolute;inset:0;width:100%;height:100%;border-radius:0;background:linear-gradient(135deg,rgba(139,92,246,.16),rgba(34,211,238,.08));overflow:hidden;display:grid;place-items:center;color:rgba(192,132,252,.7)}\n.brand-logo img{width:100%;height:100%;object-fit:cover;transition:transform .28s ease}\n.brand-card:hover .brand-logo img{transform:scale(1.04)}\n.brand-scrim{position:absolute;inset:0;background:linear-gradient(180deg,rgba(7,8,20,0) 32%,rgba(7,8,20,.82) 72%,rgba(5,6,16,.97) 100%);pointer-events:none;z-index:1}\n.brand-info{position:relative;z-index:2;padding:10px 10px 11px;display:flex;align-items:flex-end;justify-content:space-between;gap:6px}\n.brand-text{min-width:0}\n.brand-name{font-weight:800;font-size:13px;line-height:1.18;color:#fff;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}\n.brand-meta{font-size:10px;font-weight:600;color:#b8bfdc;margin-top:2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}\n.brand-cat-badge{position:absolute;top:8px;left:8px;z-index:2;padding:3px 8px;border-radius:999px;font-size:9px;font-weight:800;letter-spacing:.04em;text-transform:uppercase;color:#e9d5ff;background:rgba(10,12,26,.72);backdrop-filter:blur(8px);-webkit-backdrop-filter:blur(8px);border:1px solid rgba(192,132,252,.28)}\n.brand-hero{width:100%;aspect-ratio:16/9;border-radius:20px;overflow:hidden;margin-bottom:14px;background:var(--card);border:1px solid var(--border)}\n\n/* Search */\n.searchbar{display:flex;align-items:center;gap:9px;border-radius:16px;padding:10px 12px;margin-bottom:12px;background:rgba(16,19,38,.9);border:1px solid rgba(139,108,255,.26)}\n.searchbar:focus-within{border-color:var(--accent2);box-shadow:0 0 0 3px rgba(34,211,238,.16)}\n.searchbar-ico{display:grid;place-items:center;color:var(--accent2);flex-shrink:0}\n.searchbar input{flex:1;min-width:0;background:none;border:0;outline:0;color:var(--text);font-size:14.5px;font-weight:600}\n.searchbar-clear{width:24px;height:24px;flex-shrink:0;border-radius:50%;border:0;background:rgba(255,255,255,.1);color:#d6dbff;display:grid;place-items:center;cursor:pointer;font-size:14px}\n\n/* Modern Icon Containers */\n.ico-box{width:34px;height:34px;flex-shrink:0;border-radius:11px;display:grid;place-items:center;background:linear-gradient(135deg,rgba(139,92,246,.28),rgba(99,102,241,.16));border:1px solid rgba(167,139,250,.32);color:#e9d5ff}\n.ico-box.cyan{background:linear-gradient(135deg,rgba(34,211,238,.25),rgba(59,130,246,.16));border-color:rgba(34,211,238,.36);color:#67e8f9}\n.ico-box.good{background:linear-gradient(135deg,rgba(52,211,153,.28),rgba(6,182,212,.16));border-color:rgba(52,211,153,.4);color:#6ee7b7}\n.ico-box.amber{background:linear-gradient(135deg,rgba(251,191,36,.26),rgba(245,158,11,.14));border-color:rgba(251,191,36,.38);color:#fde68a}\n.ico-box.pink{background:linear-gradient(135deg,rgba(236,72,153,.26),rgba(139,92,246,.18));border-color:rgba(244,114,182,.35);color:#f9a8d4}\n.ico-box.lg{width:56px;height:56px;border-radius:18px;margin:0 auto 12px}\n.ico-inline{display:inline-flex;align-items:center;vertical-align:middle;color:var(--accent2);margin-right:4px}\n.section-title .ico-inline{color:#a78bfa}\n.empty-icon{width:58px;height:58px;border-radius:18px;margin:0 auto 12px;display:grid;place-items:center;background:linear-gradient(135deg,rgba(139,92,246,.22),rgba(34,211,238,.12));border:1px solid rgba(167,139,250,.28);color:#c4b5fd}\n.empty-icon.warn{background:rgba(255,204,102,.12);border-color:rgba(255,204,102,.32);color:var(--warn)}\n.order-success-ico{width:64px;height:64px;border-radius:20px;margin:0 auto 12px;display:grid;place-items:center;background:linear-gradient(135deg,#34d399,#06b6d4);color:#fff;box-shadow:0 10px 28px rgba(52,211,153,.35),inset 0 1px 0 rgba(255,255,255,.4)}\n\n/* Product */\n.product{border-radius:var(--radius);padding:14px;margin-bottom:12px}\n.product-head{display:flex;gap:12px;align-items:center;margin-bottom:12px}\n.product-img{width:56px;height:56px;flex-shrink:0;border-radius:14px;background:var(--card2);overflow:hidden;display:grid;place-items:center}\n.product-title{font-weight:800;font-size:14.5px}\n.product-sub{font-size:12px;color:var(--muted);margin-top:2px}\n.sku-list,.admin-list{display:flex;flex-direction:column;gap:8px}\n.sku{display:flex;align-items:center;justify-content:space-between;background:var(--card2);border:1px solid var(--border-soft);border-radius:var(--radius-sm);padding:12px 14px;cursor:pointer;transition:border-color .2s,background .2s}\n.sku:hover{border-color:var(--accent);background:rgba(139,92,246,.16)}\n.sku-name{font-weight:700;font-size:13.5px}\n.sku-price{font-weight:800;color:var(--accent2)}\n.sku-retail{font-size:11px;color:var(--muted);text-decoration:line-through;margin-left:6px}\n\n/* Form */\n.field{margin-bottom:14px}\n.field label{display:block;font-size:12px;font-weight:600;color:var(--muted);margin-bottom:6px}\n.field input,.field select,.admin-input{background:var(--card2);border:1px solid var(--border);border-radius:var(--radius-sm);color:var(--text);outline:0;transition:border-color .2s,box-shadow .2s}\n.field input,.field select{width:100%;padding:13px 14px;font-size:15px}\n.field select option{background:var(--bg2)}\n.field input:focus,.field select:focus,.admin-input:focus{border-color:var(--accent);box-shadow:0 0 0 3px rgba(139,92,246,.25)}\n.btn,.admin-btn{border:0;font-weight:700;cursor:pointer;transition:transform .1s,opacity .2s}\n.btn{width:100%;border-radius:14px;padding:13px 16px;font-size:14px}\n.btn:active,.admin-btn:active{transform:scale(.98)}\n.btn-primary,.admin-btn-primary{background:var(--grad);color:#fff;box-shadow:0 8px 24px rgba(139,92,246,.3),var(--shine)}\n.btn-secondary,.admin-btn-secondary{background:var(--card2);color:var(--text);border:1px solid var(--border)}\n.btn:disabled,.admin-btn:disabled{opacity:.5;cursor:not-allowed}\n\n/* Validate */\n.validate-result{padding:12px 14px;border-radius:16px;margin-bottom:14px;font-size:13px;border:1px solid var(--border);background:var(--card);animation:valPopIn .32s cubic-bezier(.22,1,.36,1)}\n.validate-result.invalid{color:var(--bad);border-color:rgba(255,115,115,.35);background:linear-gradient(135deg,rgba(255,115,115,.14),rgba(255,115,115,.04));display:flex;align-items:center;gap:10px}\n.validate-result.error{color:var(--warn);border-color:rgba(255,204,102,.32);background:linear-gradient(135deg,rgba(255,204,102,.12),rgba(255,204,102,.03))}\n.validate-result.unsupported{color:var(--muted);background:var(--card2)}\n.val-card{position:relative;overflow:hidden;display:flex;align-items:center;gap:12px;padding:13px 14px;margin-bottom:14px;border-radius:18px;background:linear-gradient(135deg,rgba(52,211,153,.16),rgba(34,211,238,.08) 60%,rgba(139,92,246,.08));border:1px solid rgba(52,211,153,.4);box-shadow:0 10px 26px rgba(52,211,153,.12),inset 0 1px 0 rgba(255,255,255,.16);animation:valPopIn .35s cubic-bezier(.22,1,.36,1)}\n.val-card::after{content:'';position:absolute;inset:0;background:linear-gradient(105deg,transparent 30%,rgba(255,255,255,.16) 50%,transparent 70%);transform:translateX(-110%);animation:valShimmer .9s ease .12s forwards;pointer-events:none}\n.val-avatar-wrap{position:relative;flex-shrink:0;width:44px;height:44px}\n.val-avatar{width:44px;height:44px;border-radius:14px;background:linear-gradient(135deg,#34d399 0%,#10b981 55%,#06b6d4 100%);color:#fff;display:grid;place-items:center;border:1.5px solid rgba(255,255,255,.35);box-shadow:0 8px 20px rgba(16,185,129,.35),0 0 0 4px rgba(52,211,153,.12),inset 0 1px 0 rgba(255,255,255,.45)}\n.val-avatar svg path{stroke-dasharray:26;stroke-dashoffset:26;animation:valDrawCheck .42s cubic-bezier(.22,1,.36,1) .12s forwards}\n.val-info{min-width:0;flex:1}\n.val-kicker{display:inline-flex;align-items:center;gap:5px;font-size:10px;font-weight:800;letter-spacing:.08em;text-transform:uppercase;color:var(--good)}\n.val-kicker-dot{width:6px;height:6px;border-radius:50%;background:var(--good);box-shadow:0 0 8px var(--good)}\n.val-name{margin-top:2px;font-size:15px;font-weight:800;color:#fff;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}\n.val-meta{margin-top:2px;font-size:12px;color:#bdd5d1;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}\n.val-status-icon{flex-shrink:0;width:28px;height:28px;border-radius:10px;background:rgba(255,115,115,.16);color:var(--bad);display:grid;place-items:center}\n@keyframes valPopIn{from{opacity:0;transform:translateY(8px) scale(.97)}to{opacity:1;transform:translateY(0) scale(1)}}\n@keyframes valShimmer{to{transform:translateX(120%)}}\n@keyframes valDrawCheck{to{stroke-dashoffset:0}}\n\n/* Orders */\n.order-card{border-radius:var(--radius);padding:14px;margin-bottom:10px}\n.order-head{display:flex;justify-content:space-between;align-items:center;gap:10px;margin-bottom:6px}\n.order-title{font-weight:700;font-size:14px}\n.order-status{font-size:11px;font-weight:700;padding:4px 9px;border-radius:999px}\n.status-paid,.status-processing{background:rgba(255,204,102,.15);color:var(--warn)}\n.status-delivered{background:rgba(52,211,153,.15);color:var(--good)}\n.status-failed{background:rgba(255,115,115,.15);color:var(--bad)}\n.order-meta{font-size:12px;color:var(--muted)}\n.order-code{margin-top:10px;padding:11px;background:var(--card2);border:1px dashed var(--accent);border-radius:12px;font-family:monospace;font-size:13px;word-break:break-all;color:var(--accent2)}\n\n/* Profile */\n.profile-card{display:grid;grid-template-columns:auto minmax(0,1fr);column-gap:12px;align-items:center;padding:14px;margin-bottom:12px;border-radius:var(--radius);border:1px solid var(--border);box-shadow:var(--shine);background:linear-gradient(135deg,rgba(139,92,246,.22),rgba(34,211,238,.09))}\n.profile-card>*{grid-column:1/-1}\n.profile-card>.profile-avatar{grid-column:1;grid-row:span 2;width:52px;height:52px;border-radius:50%;background:var(--grad);display:grid;place-items:center;overflow:hidden;font-size:20px;font-weight:800;color:#fff;box-shadow:0 4px 14px rgba(139,92,246,.35),var(--shine)}\n.profile-card>.profile-name{grid-column:2;align-self:end;font-size:16px;font-weight:800;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}\n.profile-card>.profile-username{grid-column:2;align-self:start;margin-top:2px;font-size:12px;color:var(--muted)}\n.profile-meta{display:grid;gap:6px;margin-top:12px}\n.profile-row{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:9px 12px;border-radius:12px;background:rgba(255,255,255,.05);border:1px solid var(--border-soft)}\n.profile-row .label{font-size:12px;font-weight:600;color:var(--muted)}\n.profile-row .value{font-size:13px;font-weight:800;color:var(--accent2)}\n.profile-lang-row{display:flex;gap:8px;margin-top:8px}\n.profile-lang-row .lang-btn{flex:1;padding:10px 8px;font-size:12px;font-weight:700;border:1px solid var(--border);background:var(--card2);color:var(--muted);border-radius:12px;cursor:pointer;transition:background .2s,color .2s}\n.profile-lang-row .lang-btn.active{background:var(--grad);border-color:transparent;color:#fff}\n.profile-links{display:flex;flex-direction:column;gap:8px}\n.profile-link-row{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:12px 14px;border-radius:16px;background:var(--card);border:1px solid var(--border);box-shadow:var(--shine);color:var(--text);text-decoration:none;transition:border-color .2s,background .2s,transform .12s}\n.profile-link-row:hover{border-color:var(--accent);background:var(--card2)}\n.profile-link-row:active{transform:scale(.98)}\n.profile-link-left{display:flex;align-items:center;gap:10px;min-width:0}\n.profile-link-icon{width:36px;height:36px;flex-shrink:0;border-radius:12px;background:var(--card2);border:1px solid var(--border);display:grid;place-items:center;font-size:17px}\n.profile-link-title{font-size:13px;font-weight:700}\n.profile-link-sub{font-size:12px;color:var(--accent2);font-weight:600;margin-top:1px}\n.profile-link-arrow{color:var(--muted);font-size:18px;font-weight:700;flex-shrink:0}\n.profile-link-btn{width:100%;font-family:inherit;text-align:left;cursor:pointer}\n\n/* Empty / loading */\n.empty{text-align:center;padding:44px 20px;color:var(--muted)}\n.empty .emoji{font-size:42px;margin-bottom:10px}\n.spinner{width:30px;height:30px;border:3px solid var(--border);border-top-color:var(--accent2);border-radius:50%;animation:spin .8s linear infinite;margin:40px auto}\n@keyframes spin{to{transform:rotate(360deg)}}\n\n/* Modal + toast */\n.modal{position:fixed;inset:0;z-index:100;display:flex;align-items:flex-end;justify-content:center}\n.modal-backdrop{position:absolute;inset:0;background:rgba(3,4,10,.68);backdrop-filter:blur(6px);-webkit-backdrop-filter:blur(6px)}\n.modal-sheet{position:relative;width:100%;max-width:480px;max-height:92vh;overflow-y:auto;padding:12px 18px calc(24px + var(--safe-bottom));border-radius:26px 26px 0 0;background:rgba(14,16,34,.95);backdrop-filter:var(--blur);-webkit-backdrop-filter:var(--blur);border-top:1px solid rgba(139,108,255,.28);animation:slideUp .28s ease}\n@keyframes slideUp{from{transform:translateY(100%)}to{transform:translateY(0)}}\n.modal-handle{width:42px;height:4px;border-radius:2px;background:rgba(255,255,255,.2);margin:0 auto 14px}\n.toast{position:fixed;left:50%;bottom:calc(86px + var(--safe-bottom));transform:translateX(-50%);width:max-content;max-width:90%;padding:11px 18px;border-radius:999px;background:rgba(18,21,42,.95);backdrop-filter:var(--blur);-webkit-backdrop-filter:var(--blur);border:1px solid rgba(139,108,255,.35);font-size:13px;z-index:200;color:#fff}\n\n/* Admin */\n.admin-hero{padding:18px;margin-bottom:14px;border-radius:20px;border:1px solid var(--border);box-shadow:var(--shine);background:linear-gradient(135deg,rgba(139,92,246,.3),rgba(34,211,238,.12))}\n.admin-hero h2{font-size:19px;font-weight:800}\n.admin-hero p{color:#c3c7df;font-size:12px;margin-top:4px}\n.stat-grid{display:grid;grid-template-columns:repeat(2,1fr);gap:10px;margin-bottom:14px}\n.stat-card{display:flex;flex-direction:column;gap:4px;padding:13px;border-radius:16px}\n.stat-label{font-size:11px;font-weight:600;color:var(--muted)}\n.stat-value{font-size:18px;font-weight:800;color:var(--accent2)}\n.stat-sub{font-size:10px;color:var(--muted)}\n.admin-card{border-radius:var(--radius);padding:14px;margin-bottom:10px}\n.admin-card-head{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:10px}\n.admin-card-title{font-weight:800;font-size:14px}\n.admin-badge{font-size:10px;font-weight:700;padding:4px 9px;border-radius:999px;background:rgba(139,92,246,.2);color:var(--accent2)}\n.admin-row{display:flex;gap:8px;align-items:center}\n.admin-input{flex:1;min-width:0;padding:11px 12px;font-size:13px}\n.admin-btn{border-radius:12px;padding:11px 15px;font-size:13px}\n.admin-item{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:12px;border-radius:14px;font-size:13px}\n.admin-item .meta{color:var(--muted);font-size:11px}\n\n/* Top-up modal */\n.topup-back{display:inline-flex;align-items:center;gap:6px;background:none;border:0;color:var(--accent2);font-size:13px;font-weight:700;padding:2px 0;margin-bottom:10px;cursor:pointer}\n.topup-method-btn{width:100%;display:flex;align-items:center;gap:12px;text-align:left;padding:14px;border-radius:16px;border:1px solid var(--border);background:var(--card2);color:var(--text);cursor:pointer;transition:border-color .2s,background .2s,transform .12s;margin-bottom:10px}\n.topup-method-btn:hover{border-color:var(--accent);background:rgba(139,92,246,.16)}\n.topup-method-btn:active{transform:scale(.98)}\n.topup-method-icon{width:44px;height:44px;flex-shrink:0;border-radius:14px;background:var(--grad);display:grid;place-items:center;font-size:22px;box-shadow:0 6px 16px rgba(139,92,246,.3),var(--shine)}\n.topup-method-title{font-size:15px;font-weight:800}\n.topup-method-sub{font-size:12px;color:var(--muted);margin-top:2px}\n.topup-method-arrow{margin-left:auto;color:var(--muted);font-size:18px;font-weight:700}\n.topup-presets{display:grid;grid-template-columns:repeat(2,1fr);gap:8px;margin-bottom:14px}\n.topup-preset{padding:10px 8px;border-radius:12px;border:1px solid var(--border);background:var(--card2);color:var(--text);font-size:13px;font-weight:700;cursor:pointer;transition:border-color .2s,background .2s}\n.topup-preset:hover,.topup-preset.active{border-color:var(--accent2);background:rgba(34,211,238,.16);color:#fff}\n.topup-card{padding:16px;border-radius:18px;background:linear-gradient(135deg,rgba(139,92,246,.28),rgba(34,211,238,.16));border:1px solid rgba(139,92,246,.45);box-shadow:0 10px 26px rgba(0,0,0,.28),var(--shine);margin-bottom:14px}\n.topup-card-label{font-size:11px;font-weight:700;color:#c9d3f5;text-transform:uppercase;letter-spacing:.06em}\n.topup-card-number{margin-top:8px;font-family:'SFMono-Regular',Consolas,'Liberation Mono',monospace;font-size:22px;font-weight:800;letter-spacing:.08em;color:#fff;font-variant-numeric:tabular-nums;word-spacing:2px;user-select:all;text-shadow:0 2px 10px rgba(34,211,238,.3)}\n.topup-copy-btn{margin-top:10px;width:100%;padding:10px 12px;border-radius:12px;border:1px solid rgba(255,255,255,.2);background:rgba(255,255,255,.1);color:#fff;font-size:13px;font-weight:700;cursor:pointer;transition:background .2s,border-color .2s}\n.topup-copy-btn:active{transform:scale(.98)}\n.topup-copy-btn.copied{background:rgba(52,211,153,.22);border-color:rgba(52,211,153,.5);color:var(--good)}\n.topup-card-meta{display:flex;justify-content:space-between;align-items:center;gap:8px;margin-top:12px;padding-top:10px;border-top:1px solid rgba(255,255,255,.12);font-size:12px;color:#dfe4fa}\n.topup-card-meta b{color:var(--accent2);font-weight:800;font-size:13px}\n.topup-file-input{width:100%;padding:12px;border-radius:14px;border:1px dashed var(--accent);background:var(--card2);color:var(--muted);font-size:13px;cursor:pointer}\n\n/* Online Chat */\n.chat-head{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:12px}\n.chat-title-wrap{min-width:0}\n.chat-title{font-size:17px;font-weight:800;display:flex;align-items:center;gap:8px}\n.chat-sub{font-size:12px;color:var(--muted);margin-top:2px}\n.chat-refresh-btn{flex-shrink:0;width:36px;height:36px;border-radius:12px;border:1px solid var(--border);background:var(--card2);color:var(--accent2);font-size:16px;display:grid;place-items:center;cursor:pointer;transition:background .2s,border-color .2s,transform .15s}\n.chat-refresh-btn:active{transform:scale(.92)}\n.chat-box{display:flex;flex-direction:column;gap:10px}\n.chat-list{display:flex;flex-direction:column;gap:9px;min-height:220px;max-height:52vh;overflow-y:auto;padding:12px;border-radius:18px;background:rgba(7,9,20,.72);border:1px solid var(--border);scrollbar-width:thin}\n.chat-empty{margin:auto;text-align:center;color:var(--muted);font-size:13px;line-height:1.5;padding:24px 12px}\n.chat-empty .emoji{font-size:32px;margin-bottom:6px}\n.chat-bubble{max-width:82%;padding:10px 13px;border-radius:16px;font-size:13px;line-height:1.45;word-break:break-word;white-space:pre-wrap;animation:valPopIn .22s ease}\n.chat-bubble.user{align-self:flex-end;background:var(--grad);color:#fff;border-bottom-right-radius:6px;box-shadow:0 6px 16px rgba(139,92,246,.28)}\n.chat-bubble.admin{align-self:flex-start;background:var(--card2);border:1px solid var(--border);color:var(--text);border-bottom-left-radius:6px}\n.chat-meta{display:flex;align-items:center;justify-content:space-between;gap:10px;font-size:10px;font-weight:700;opacity:.78;margin-bottom:3px}\n.chat-bubble.user .chat-meta{color:rgba(255,255,255,.88)}\n.chat-bubble.admin .chat-meta{color:var(--accent2)}\n.chat-form{display:flex;align-items:flex-end;gap:8px;margin-top:2px}\n.chat-input{flex:1;min-width:0;min-height:44px;max-height:110px;resize:none;padding:11px 13px;border-radius:14px;border:1px solid var(--border);background:var(--card2);color:var(--text);font-family:inherit;font-size:15px;line-height:1.35;outline:0;transition:border-color .2s,box-shadow .2s}\n.chat-input:focus{border-color:var(--accent);box-shadow:0 0 0 3px rgba(139,92,246,.25)}\n.chat-send-btn{flex-shrink:0;height:44px;padding:0 16px;border:0;border-radius:14px;background:var(--grad);color:#fff;font-size:13px;font-weight:800;cursor:pointer;box-shadow:0 6px 18px rgba(139,92,246,.3),var(--shine);transition:transform .12s,opacity .2s}\n.chat-send-btn:active{transform:scale(.96)}\n.chat-send-btn:disabled{opacity:.5;cursor:not-allowed}\n.chat-note{font-size:11px;color:var(--muted);text-align:center;min-height:15px}\n\n/* Wintry Dot + Crystal Snowfall */\n.snow-layer{position:fixed;inset:0;pointer-events:none;overflow:hidden;z-index:35;transition:opacity .4s ease}\n.snowflake{\n  position:absolute;top:-28px;color:#bfdbfe;user-select:none;will-change:transform;\n  display:grid;place-items:center;\n  animation-name:snowDrift;animation-timing-function:linear;animation-iteration-count:infinite;\n  filter:drop-shadow(0 0 5px rgba(147,197,253,.7));\n}\n.snowflake.dot{\n  border-radius:50%;filter:none;\n  background:radial-gradient(circle,rgba(239,246,255,.98) 0%,rgba(147,197,253,.88) 55%,rgba(96,165,250,.15) 100%);\n  box-shadow:0 0 6px rgba(147,197,253,.45);\n}\n.snowflake.dot-soft{\n  border-radius:50%;filter:none;\n  background:rgba(191,219,254,.78);\n}\n@keyframes snowDrift{\n  0%{transform:translate3d(0,-30px,0) rotate(0deg)}\n  25%{transform:translate3d(calc(var(--sway,18px) * .72),26vh,0) rotate(75deg)}\n  50%{transform:translate3d(calc(var(--sway,18px) * -0.52),54vh,0) rotate(155deg)}\n  75%{transform:translate3d(calc(var(--sway,18px) * .48),80vh,0) rotate(240deg)}\n  100%{transform:translate3d(calc(var(--sway,18px) * -0.24),108vh,0) rotate(320deg)}\n}\nbody.snow-off .snow-layer{opacity:0;visibility:hidden}\n\n/* Brand Detail View (Full-bleed banner + filter pills + 2-col package cards) */\n.brand-page{\n  margin:-12px -14px -20px;min-height:calc(100vh - 140px);\n  padding-bottom:28px;animation:bpIn .24s cubic-bezier(.22,1,.36,1);\n}\n@keyframes bpIn{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:translateY(0)}}\n.bp-hero{\n  position:relative;width:100%;height:208px;overflow:hidden;\n  background:linear-gradient(135deg,#1d1442,#0c1836 60%,#070814);\n}\n.bp-hero-img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;object-position:center}\n.bp-hero-scrim{\n  position:absolute;inset:0;pointer-events:none;\n  background:\n    linear-gradient(180deg,rgba(6,7,20,.28) 0%,rgba(6,7,20,.1) 38%,rgba(6,7,20,.78) 76%,#060714 100%);\n}\n.bp-back{\n  position:absolute;top:14px;left:14px;z-index:4;\n  width:38px;height:38px;border-radius:50%;border:1px solid rgba(255,255,255,.18);\n  background:rgba(12,14,28,.62);backdrop-filter:blur(10px);-webkit-backdrop-filter:blur(10px);\n  color:#fff;display:grid;place-items:center;cursor:pointer;\n  box-shadow:0 6px 18px rgba(0,0,0,.38);transition:transform .14s ease,background .18s ease;\n}\n.bp-back:active{transform:scale(.92)}\n.bp-hero-info{position:absolute;left:16px;right:16px;bottom:14px;z-index:3;display:flex;align-items:flex-end;justify-content:space-between;gap:10px}\n.bp-title{font-size:24px;font-weight:800;line-height:1.12;letter-spacing:-.02em;color:#fff;text-shadow:0 3px 16px rgba(0,0,0,.75)}\n.bp-sub{margin-top:3px;font-size:11.5px;font-weight:600;color:#cbd5f5;opacity:.92}\n.bp-body{padding:12px 14px 0}\n.bp-pills{display:flex;gap:8px;overflow-x:auto;padding:2px 0 14px;scrollbar-width:none}\n.bp-pills::-webkit-scrollbar{display:none}\n.bp-pill{\n  flex-shrink:0;display:inline-flex;align-items:center;gap:7px;\n  padding:8px 15px;border-radius:999px;cursor:pointer;\n  font-size:12.5px;font-weight:700;letter-spacing:.01em;\n  background:rgba(20,23,44,.9);color:#c5cbe6;border:1px solid rgba(255,255,255,.1);\n  transition:all .18s ease;\n}\n.bp-pill-dot{width:7px;height:7px;border-radius:2px;transform:rotate(45deg);background:#fb923c;box-shadow:0 0 6px rgba(251,146,60,.65)}\n.bp-pill.active{\n  background:linear-gradient(135deg,#8b5cf6,#6366f1);color:#fff;border-color:rgba(196,181,253,.45);\n  box-shadow:0 6px 18px rgba(139,92,246,.38),inset 0 1px 0 rgba(255,255,255,.28);\n}\n.bp-pill.active .bp-pill-dot{background:#fde047;box-shadow:0 0 8px rgba(253,224,71,.8)}\n.bp-section-head{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:10px}\n.bp-section-title{font-size:16px;font-weight:800;color:#fff;letter-spacing:-.01em}\n.bp-section-count{font-size:11.5px;font-weight:700;color:#aeb5d8}\n\n/* 2-Column Horizontal Package Cards */\n.pkg-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}\n.pkg-card{\n  position:relative;display:flex;align-items:center;gap:10px;width:100%;text-align:left;\n  padding:11px 11px;border-radius:16px;cursor:pointer;color:var(--text);\n  background:rgba(16,19,38,.94);border:1px solid rgba(255,255,255,.09);\n  box-shadow:0 6px 18px rgba(0,0,0,.28),inset 0 1px 0 rgba(255,255,255,.06);\n  transition:transform .14s ease,border-color .18s ease,background .18s ease,box-shadow .18s ease;\n}\n.pkg-card:hover{border-color:rgba(139,92,246,.55);background:rgba(24,27,54,.98);box-shadow:0 8px 24px rgba(139,92,246,.2)}\n.pkg-card:active{transform:scale(.97)}\n.pkg-card.full{grid-column:1/-1;padding:13px 14px}\n.pkg-thumb{\n  width:46px;height:46px;flex-shrink:0;border-radius:12px;overflow:hidden;\n  display:grid;place-items:center;color:#c4b5fd;\n  background:linear-gradient(135deg,rgba(139,92,246,.22),rgba(34,211,238,.12));\n  border:1px solid rgba(255,255,255,.08);\n}\n.pkg-thumb img{width:100%;height:100%;object-fit:contain;padding:2px}\n.pkg-info{min-width:0;flex:1}\n.pkg-name{font-size:12.5px;font-weight:800;line-height:1.22;color:#fff;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}\n.pkg-price{margin-top:3px;font-size:12.5px;font-weight:800;color:#67e8f9;font-variant-numeric:tabular-nums;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}\n.pkg-price .som{font-size:10px;font-weight:600;color:#9aa3c7}\n.pkg-old-price{margin-top:1px;font-size:10px;font-weight:600;color:#8289ab;text-decoration:line-through;font-variant-numeric:tabular-nums}\n.pkg-meta{margin-top:2px;font-size:10px;font-weight:600;color:#9aa3c7}\n.pkg-disc-badge{\n  position:absolute;top:6px;right:6px;padding:2px 6px;border-radius:999px;\n  font-size:9px;font-weight:800;color:#052e16;background:linear-gradient(135deg,#34d399,#22d3ee);\n  box-shadow:0 2px 8px rgba(52,211,153,.35);\n}\n\n/* Promo Banner & Controls */\n.promo-strip{\n  display:flex;align-items:center;justify-content:space-between;gap:8px;\n  padding:9px 12px;margin-bottom:12px;border-radius:14px;\n  background:linear-gradient(135deg,rgba(52,211,153,.16),rgba(34,211,238,.12));\n  border:1px solid rgba(52,211,153,.38);color:#d1fae5;font-size:12px;font-weight:700;\n}\n.promo-strip-left{display:flex;align-items:center;gap:8px;min-width:0}\n.promo-badge{padding:2px 8px;border-radius:999px;background:rgba(52,211,153,.24);color:#6ee7b7;font-size:10.5px;font-weight:800;letter-spacing:.04em}\n.promo-timer{font-variant-numeric:tabular-nums;color:#67e8f9;font-size:11.5px;font-weight:800;white-space:nowrap}\n.promo-inline-row{display:flex;gap:8px;align-items:stretch}\n.promo-inline-row input{flex:1;min-width:0;text-transform:uppercase;letter-spacing:.05em;font-weight:700}\n.promo-preset-row{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:10px}\n.promo-preset{\n  padding:6px 10px;border-radius:10px;font-size:11px;font-weight:700;cursor:pointer;\n  background:var(--card2);color:var(--muted);border:1px solid var(--border-soft);\n}\n.promo-preset.active{background:rgba(139,92,246,.24);color:#fff;border-color:rgba(167,139,250,.55)}\n.promo-item{\n  display:flex;flex-direction:column;gap:7px;padding:11px 12px;border-radius:14px;\n  background:var(--card2);border:1px solid var(--border-soft);\n}\n.promo-item-top{display:flex;align-items:center;justify-content:space-between;gap:8px}\n.promo-item-code{font-weight:800;font-size:13.5px;letter-spacing:.04em;color:#fff}\n.promo-status{padding:3px 8px;border-radius:999px;font-size:10px;font-weight:800}\n.promo-status.on{background:rgba(52,211,153,.18);color:#34d399;border:1px solid rgba(52,211,153,.35)}\n.promo-status.off{background:rgba(255,204,102,.15);color:#fbbf24;border:1px solid rgba(255,204,102,.32)}\n.promo-status.exp{background:rgba(255,115,115,.16);color:#f87171;border:1px solid rgba(255,115,115,.32)}\n.promo-actions{display:flex;gap:6px}\n.promo-actions .admin-btn{padding:6px 10px;font-size:11px;border-radius:9px}\n\n/* Steam Quick Amount Chips & Order Price Breakdown */\n.steam-quick-row{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:7px;margin-top:8px}\n.steam-chip{\n  padding:8px 6px;border-radius:11px;font-size:12px;font-weight:800;cursor:pointer;text-align:center;\n  background:var(--card2);color:#d6dbff;border:1px solid rgba(255,255,255,.1);transition:all .16s ease;\n}\n.steam-chip.active,.steam-chip:hover{background:linear-gradient(135deg,rgba(139,92,246,.35),rgba(34,211,238,.22));border-color:rgba(103,232,249,.5);color:#fff}\n.order-price-box{\n  padding:12px 14px;margin-bottom:14px;border-radius:14px;\n  background:linear-gradient(135deg,rgba(139,92,246,.16),rgba(34,211,238,.08));\n  border:1px solid rgba(139,92,246,.3);\n}\n.order-price-label{font-size:11px;font-weight:700;color:var(--muted);margin-bottom:3px;text-transform:uppercase;letter-spacing:.05em}\n.order-price-row{display:flex;align-items:baseline;gap:8px;flex-wrap:wrap}\n.order-price-new{font-size:20px;font-weight:800;color:#67e8f9;font-variant-numeric:tabular-nums}\n.order-price-old{font-size:13px;font-weight:700;color:#8a90b3;text-decoration:line-through;font-variant-numeric:tabular-nums}\n.order-price-note{margin-top:4px;font-size:11px;color:#cbd5f5}\n\n/* Launch Splash (\"Zenvoria Poisk\") */\n.splash{\n  position:fixed;inset:0;z-index:999;display:flex;align-items:center;justify-content:center;\n  background:radial-gradient(circle at 50% 42%,rgba(109,40,217,.35),rgba(7,8,20,.98) 58%,#04050c 100%);\n  transition:opacity .48s ease,visibility .48s ease,transform .48s ease;\n}\n.splash.hide{opacity:0;visibility:hidden;transform:scale(1.04);pointer-events:none}\n.splash-aurora{\n  position:absolute;width:320px;height:320px;border-radius:50%;\n  background:radial-gradient(circle,rgba(34,211,238,.22),rgba(139,92,246,.24) 45%,transparent 70%);\n  filter:blur(32px);animation:splashPulse 2.4s ease-in-out infinite;\n}\n.splash-core{position:relative;z-index:2;display:flex;flex-direction:column;align-items:center;gap:14px;padding:24px}\n.splash-radar{position:relative;width:116px;height:116px;display:grid;place-items:center}\n.splash-ring{position:absolute;inset:0;border-radius:50%;border:1px solid rgba(167,139,250,.32)}\n.splash-ring.r1{animation:splashRing 2s ease-out infinite}\n.splash-ring.r2{inset:12px;border-color:rgba(34,211,238,.36);animation:splashRing 2s ease-out .55s infinite}\n.splash-sweep{\n  position:absolute;inset:6px;border-radius:50%;\n  background:conic-gradient(from 0deg,rgba(34,211,238,0) 0deg,rgba(34,211,238,.06) 240deg,rgba(192,132,252,.45) 330deg,rgba(34,211,238,.9) 360deg);\n  -webkit-mask:radial-gradient(farthest-side,transparent 62%,#000 64%);\n  mask:radial-gradient(farthest-side,transparent 62%,#000 64%);\n  animation:spin 1.35s linear infinite;\n}\n.splash-logo{\n  width:72px;height:72px;border-radius:22px;display:grid;place-items:center;\n  background:linear-gradient(145deg,rgba(24,20,54,.95),rgba(11,13,28,.98));\n  border:1px solid rgba(192,132,252,.45);\n  box-shadow:0 0 34px rgba(139,92,246,.55),inset 0 1px 0 rgba(255,255,255,.22);\n}\n.splash-brand{font-size:28px;font-weight:800;font-style:italic;letter-spacing:.08em;color:#fff;text-shadow:0 4px 18px rgba(139,92,246,.45)}\n.splash-brand span{background:linear-gradient(90deg,#c084fc,#22d3ee);-webkit-background-clip:text;background-clip:text;-webkit-text-fill-color:transparent}\n.splash-status{display:inline-flex;align-items:center;gap:7px;font-size:12.5px;font-weight:700;color:#cbd5ff;letter-spacing:.03em}\n.splash-search-ico{color:#22d3ee;animation:splashBlink 1.1s ease-in-out infinite}\n.splash-bar{width:184px;height:4px;border-radius:999px;background:rgba(255,255,255,.1);overflow:hidden}\n.splash-bar-fill{display:block;width:44%;height:100%;border-radius:999px;background:linear-gradient(90deg,#8b5cf6,#22d3ee);box-shadow:0 0 12px rgba(34,211,238,.65);animation:splashScan 1.15s ease-in-out infinite}\n@keyframes splashPulse{0%,100%{transform:scale(.92);opacity:.7}50%{transform:scale(1.12);opacity:1}}\n@keyframes splashRing{0%{transform:scale(.76);opacity:.9}100%{transform:scale(1.28);opacity:0}}\n@keyframes splashBlink{0%,100%{opacity:.5;transform:scale(.95)}50%{opacity:1;transform:scale(1.1)}}\n@keyframes splashScan{0%{transform:translateX(-110%)}100%{transform:translateX(260%)}}\n\n/* ---------- Top Donaterlar (1..100) & Mijozlar Fikri ---------- */\n.z-lb-card,.z-rev-card{\n  background:linear-gradient(160deg,rgba(20,23,46,.88),rgba(12,14,29,.92));\n  border:1px solid rgba(139,108,255,.22);\n  border-radius:18px;padding:12px;\n  box-shadow:0 10px 28px rgba(0,0,0,.35),inset 0 1px 0 rgba(255,255,255,.06);\n}\n.z-lb-list{display:flex;flex-direction:column;gap:8px}\n.z-lb-row{\n  display:flex;align-items:center;gap:10px;padding:9px 11px;border-radius:13px;\n  background:rgba(255,255,255,.035);border:1px solid rgba(255,255,255,.06);\n  transition:transform .16s ease,border-color .16s ease;\n}\n.z-lb-row.rank-1{\n  background:linear-gradient(135deg,rgba(250,204,21,.16),rgba(245,158,11,.06) 55%,rgba(20,23,46,.6));\n  border-color:rgba(250,204,21,.42);\n}\n.z-lb-row.rank-2{\n  background:linear-gradient(135deg,rgba(203,213,225,.15),rgba(148,163,184,.05) 55%,rgba(20,23,46,.6));\n  border-color:rgba(203,213,225,.35);\n}\n.z-lb-row.rank-3{\n  background:linear-gradient(135deg,rgba(251,146,60,.15),rgba(180,83,9,.06) 55%,rgba(20,23,46,.6));\n  border-color:rgba(251,146,60,.36);\n}\n.z-lb-rank{\n  width:30px;height:30px;flex:0 0 30px;border-radius:10px;\n  display:grid;place-items:center;font-size:12px;font-weight:800;\n  background:rgba(139,92,246,.16);color:#c4b5fd;font-variant-numeric:tabular-nums;\n}\n.z-lb-row.rank-1 .z-lb-rank{background:linear-gradient(135deg,#facc15,#f59e0b);color:#1f1500;box-shadow:0 0 14px rgba(250,204,21,.4)}\n.z-lb-row.rank-2 .z-lb-rank{background:linear-gradient(135deg,#e2e8f0,#94a3b8);color:#0f172a}\n.z-lb-row.rank-3 .z-lb-rank{background:linear-gradient(135deg,#fdba74,#c2410c);color:#fff}\n.z-lb-avatar{\n  width:32px;height:32px;flex:0 0 32px;border-radius:50%;\n  display:grid;place-items:center;font-size:13px;font-weight:800;color:#fff;\n  background:linear-gradient(135deg,rgba(139,92,246,.55),rgba(34,211,238,.45));\n  border:1px solid rgba(255,255,255,.16);text-transform:uppercase;\n}\n.z-lb-info{flex:1;min-width:0}\n.z-lb-name{font-size:13px;font-weight:700;color:#f5f6ff;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}\n.z-lb-meta{font-size:11px;color:#98a0c7;margin-top:1px}\n.z-lb-amt{font-size:12.5px;font-weight:800;color:#67e8f9;white-space:nowrap;font-variant-numeric:tabular-nums;text-align:right}\n.z-lb-row.rank-1 .z-lb-amt{color:#fde047}\n.z-lb-modal-list{display:flex;flex-direction:column;gap:7px;max-height:58vh;overflow-y:auto;padding-right:2px}\n.z-lb-foot-btn{\n  width:100%;margin-top:10px;padding:10px 12px;border-radius:12px;cursor:pointer;\n  background:rgba(139,92,246,.14);border:1px solid rgba(139,92,246,.32);\n  color:#ddd6fe;font-size:12.5px;font-weight:700;display:flex;align-items:center;justify-content:center;gap:6px;\n}\n.z-lb-foot-btn:active{transform:scale(.98)}\n.z-lb-empty{text-align:center;padding:18px 10px;color:#9aa1c2;font-size:12.5px}\n\n.z-rev-list{display:flex;flex-direction:column;gap:9px}\n.z-rev-item{\n  padding:11px 12px;border-radius:14px;\n  background:rgba(255,255,255,.035);border:1px solid rgba(255,255,255,.07);\n}\n.z-rev-head{display:flex;align-items:center;gap:9px;margin-bottom:6px}\n.z-rev-meta{flex:1;min-width:0}\n.z-rev-name-row{display:flex;align-items:center;gap:6px}\n.z-rev-name{font-size:13px;font-weight:700;color:#f5f6ff;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}\n.z-rev-src{\n  font-size:9.5px;font-weight:700;padding:1px 6px;border-radius:6px;\n  background:rgba(34,211,238,.14);color:#67e8f9;border:1px solid rgba(34,211,238,.25);flex-shrink:0;\n}\n.z-rev-date{font-size:10.5px;color:#8e96ba;margin-top:1px}\n.z-rev-stars{display:inline-flex;align-items:center;gap:2px;color:#facc15;flex-shrink:0}\n.z-rev-stars .dim{color:rgba(255,255,255,.18)}\n.z-rev-text{font-size:12.8px;line-height:1.45;color:#dbe0f7;word-break:break-word}\n.z-rev-del{\n  background:rgba(255,115,115,.12);color:#ff8f8f;border:1px solid rgba(255,115,115,.25);\n  border-radius:8px;padding:3px 7px;font-size:11px;font-weight:700;cursor:pointer;margin-left:4px;\n}\n.z-rev-cta-row{display:flex;gap:8px;margin-top:10px}\n.z-star-picker{display:flex;gap:8px;justify-content:center;margin:8px 0 14px}\n.z-star-btn{\n  width:40px;height:40px;border-radius:12px;border:1px solid rgba(255,255,255,.12);\n  background:rgba(255,255,255,.04);color:rgba(255,255,255,.28);cursor:pointer;\n  display:grid;place-items:center;transition:all .15s ease;\n}\n.z-star-btn.active{background:rgba(250,204,21,.16);border-color:rgba(250,204,21,.5);color:#facc15;transform:scale(1.06)}\n.z-rev-textarea{\n  width:100%;min-height:92px;resize:vertical;border-radius:13px;padding:11px 12px;\n  background:rgba(10,12,24,.7);border:1px solid rgba(139,108,255,.28);color:#f5f6ff;\n  font-size:13.5px;font-family:inherit;outline:none;\n}\n.z-rev-textarea:focus{border-color:#22d3ee;box-shadow:0 0 0 3px rgba(34,211,238,.12)}\n.z-order-btn-row{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:16px}\n.z-sec-ico-gold{color:#facc15}\n.z-sec-ico-cyan{color:#22d3ee}\n\n@media (prefers-reduced-motion:reduce){.modal-sheet,.snowflake,.validate-result,.val-card,.val-card::after,.val-avatar svg path,.chat-bubble,.splash-sweep,.splash-ring,.splash-bar-fill,.splash-aurora{animation:none}.val-avatar svg path{stroke-dashoffset:0}.navbtn,.navicon,.brand-card,.z-game-card,.z-action-card,.btn,.icon-btn{transition:none}.snow-layer{display:none}}"

APP_JS = "const tg = window.Telegram?.WebApp;\nif (tg) { tg.ready(); tg.expand(); tg.enableClosingConfirmation?.(); }\n\nconst API = '/api';\nconst UZS_RATE = 12800;\n\n// ---------- Modern Inline SVG Icons ----------\nconst ICO = {\n  search: (s = 18) => `<svg width=\"${s}\" height=\"${s}\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2.1\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><circle cx=\"11\" cy=\"11\" r=\"7\"/><path d=\"m20 20-3.5-3.5\"/></svg>`,\n  gamepad: (s = 18) => `<svg width=\"${s}\" height=\"${s}\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><rect x=\"2\" y=\"6\" width=\"20\" height=\"12\" rx=\"6\"/><path d=\"M6 12h4M8 10v4\"/><circle cx=\"15\" cy=\"11\" r=\"1\" fill=\"currentColor\" stroke=\"none\"/><circle cx=\"18\" cy=\"13\" r=\"1\" fill=\"currentColor\" stroke=\"none\"/></svg>`,\n  gift: (s = 16) => `<svg width=\"${s}\" height=\"${s}\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><rect x=\"3\" y=\"8\" width=\"18\" height=\"4\" rx=\"1\"/><path d=\"M12 8v13M5 12v7a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-7\"/><path d=\"M12 8a3 3 0 0 1-3-3c0-1.1.9-2 2-2 1.7 0 2.7 2.2 1 5zm0 0a3 3 0 0 0 3-3c0-1.1-.9-2-2-2-1.7 0-2.7 2.2-1 5z\"/></svg>`,\n  bolt: (s = 16) => `<svg width=\"${s}\" height=\"${s}\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"M13 2 3 14h7l-1 8 10-12h-7z\"/></svg>`,\n  grid: (s = 16) => `<svg width=\"${s}\" height=\"${s}\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><rect x=\"3\" y=\"3\" width=\"7\" height=\"7\" rx=\"2\"/><rect x=\"14\" y=\"3\" width=\"7\" height=\"7\" rx=\"2\"/><rect x=\"3\" y=\"14\" width=\"7\" height=\"7\" rx=\"2\"/><rect x=\"14\" y=\"14\" width=\"7\" height=\"7\" rx=\"2\"/></svg>`,\n  wallet: (s = 18) => `<svg width=\"${s}\" height=\"${s}\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"M19 7V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-2\"/><path d=\"M21 12h-4a2 2 0 0 0 0 4h4z\"/></svg>`,\n  card: (s = 20) => `<svg width=\"${s}\" height=\"${s}\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><rect x=\"2\" y=\"5\" width=\"20\" height=\"14\" rx=\"3\"/><path d=\"M2 10h20M6 15h4\"/></svg>`,\n  receipt: (s = 18) => `<svg width=\"${s}\" height=\"${s}\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"M6 3h12v18l-3-2-3 2-3-2-3 2z\"/><path d=\"M9 8h6M9 12h6\"/></svg>`,\n  pkg: (s = 26) => `<svg width=\"${s}\" height=\"${s}\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.9\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"M21 8a2 2 0 0 0-1-1.7l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.7l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16Z\"/><path d=\"m3.3 7 8.7 5 8.7-5M12 22V12\"/></svg>`,\n  chat: (s = 18) => `<svg width=\"${s}\" height=\"${s}\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z\"/></svg>`,\n  globe: (s = 18) => `<svg width=\"${s}\" height=\"${s}\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><circle cx=\"12\" cy=\"12\" r=\"9\"/><path d=\"M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18\"/></svg>`,\n  send: (s = 18) => `<svg width=\"${s}\" height=\"${s}\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"m22 2-7 20-4-9-9-4Z\"/><path d=\"M22 2 11 13\"/></svg>`,\n  shield: (s = 18) => `<svg width=\"${s}\" height=\"${s}\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"M12 3 5 6v6c0 4 3 7 7 9 4-2 7-5 7-9V6z\"/><path d=\"m9 12 2 2 4-4\"/></svg>`,\n  users: (s = 16) => `<svg width=\"${s}\" height=\"${s}\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2\"/><circle cx=\"9\" cy=\"7\" r=\"4\"/><path d=\"M22 21v-2a4 4 0 0 0-3-3.9M16 3.1a4 4 0 0 1 0 7.8\"/></svg>`,\n  tag: (s = 16) => `<svg width=\"${s}\" height=\"${s}\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"M12 2H2v10l9.3 9.3a2 2 0 0 0 2.8 0l7.2-7.2a2 2 0 0 0 0-2.8Z\"/><circle cx=\"7\" cy=\"7\" r=\"1.4\" fill=\"currentColor\" stroke=\"none\"/></svg>`,\n  dollar: (s = 16) => `<svg width=\"${s}\" height=\"${s}\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"M12 2v20M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6\"/></svg>`,\n  chart: (s = 16) => `<svg width=\"${s}\" height=\"${s}\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"M3 3v18h18\"/><path d=\"m7 15 4-4 4 3 5-6\"/></svg>`,\n  lock: (s = 26) => `<svg width=\"${s}\" height=\"${s}\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><rect x=\"4\" y=\"11\" width=\"16\" height=\"10\" rx=\"2\"/><path d=\"M8 11V7a4 4 0 0 1 8 0v4\"/></svg>`,\n  alert: (s = 24) => `<svg width=\"${s}\" height=\"${s}\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"m21.7 18-8-14a2 2 0 0 0-3.4 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.7-3Z\"/><path d=\"M12 9v4M12 17h.01\"/></svg>`,\n  check: (s = 30) => `<svg width=\"${s}\" height=\"${s}\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2.6\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"M5 12.5 9.5 17 19 7.5\"/></svg>`,\n  refresh: (s = 16) => `<svg width=\"${s}\" height=\"${s}\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2.1\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"M21 12a9 9 0 1 1-2.6-6.4L21 8\"/><path d=\"M21 3v5h-5\"/></svg>`,\n  info: (s = 16) => `<svg width=\"${s}\" height=\"${s}\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><circle cx=\"12\" cy=\"12\" r=\"9\"/><path d=\"M12 16v-4M12 8h.01\"/></svg>`,\n  flake: (s = 14) => `<svg width=\"${s}\" height=\"${s}\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.9\" stroke-linecap=\"round\"><path d=\"M12 2v20M2 12h20M4.9 4.9l14.2 14.2M19.1 4.9 4.9 19.1\"/><path d=\"M12 5.5 9.8 3.6M12 5.5l2.2-1.9M12 18.5l-2.2 1.9M12 18.5l2.2 1.9\"/></svg>`,\n  chevronLeft: (s = 20) => `<svg width=\"${s}\" height=\"${s}\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2.4\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"m15 18-6-6 6-6\"/></svg>`,\n  clock: (s = 15) => `<svg width=\"${s}\" height=\"${s}\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><circle cx=\"12\" cy=\"12\" r=\"9\"/><path d=\"M12 7v5l3 2\"/></svg>`,\n  trophy: (s = 18) => `<svg width=\"${s}\" height=\"${s}\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"M6 9H4.5a2.5 2.5 0 0 1 0-5H6\"/><path d=\"M18 9h1.5a2.5 2.5 0 0 0 0-5H18\"/><path d=\"M4 22h16\"/><path d=\"M10 14.66V17c0 .55-.47.98-.97 1.21C7.85 18.75 7 20.24 7 22\"/><path d=\"M14 14.66V17c0 .55.47.98.97 1.21C16.15 18.75 17 20.24 17 22\"/><path d=\"M18 2H6v7a6 6 0 0 0 12 0V2Z\"/></svg>`,\n  crown: (s = 15) => `<svg width=\"${s}\" height=\"${s}\" viewBox=\"0 0 24 24\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M3 7l4.5 4L12 5l4.5 6L21 7l-2 11H5L3 7zm2 13h14v2H5v-2z\"/></svg>`,\n  star: (s = 16) => `<svg width=\"${s}\" height=\"${s}\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"m12 2 3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z\"/></svg>`,\n  starFill: (s = 14) => `<svg width=\"${s}\" height=\"${s}\" viewBox=\"0 0 24 24\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"m12 2 3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z\"/></svg>`,\n  edit: (s = 15) => `<svg width=\"${s}\" height=\"${s}\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\"><path d=\"M12 20h9\"/><path d=\"M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z\"/></svg>`,\n};\n\n// ---------- i18n (UZ / RU / EN) ----------\nconst SUPPORTED_LANGS = ['uz', 'ru', 'en'];\nconst I18N = {\n  uz: {\n    brand_sub: \"GAME • TOP-UP • SERVICE\",\n    nav_home: \"Asosiy\",\n    nav_catalog: \"Do'kon\",\n    nav_orders: \"Buyurtmalar\",\n    nav_profile: \"Profil\",\n    nav_admin: \"Admin\",\n    hero_title: \"O'yiningizni soniyalarda to'ldiring ⚡\",\n    hero_sub: \"PUBG, Free Fire, Mobile Legends, Steam, Telegram Stars va boshqalar.\",\n    hero_cta: \"Katalogni ko'rish →\",\n    wallet_title: \"Hamyon\",\n    topup_btn: \"Hisobni to'ldirish\",\n    categories: \"Kategoriyalar\",\n    cat_all: \"Barchasi\",\n    cat_topups: \"Top-Up\",\n    cat_giftcards: \"Sovg'a kartalar\",\n    popular: \"Mashhur\",\n    see_all: \"Barchasi\",\n    search_ph: \"O'yin yoki karta qidirish...\",\n    no_results: \"Hech narsa topilmadi\",\n    product_one: \"mahsulot\",\n    product_many: \"mahsulot\",\n    no_products: \"Mahsulotlar mavjud emas\",\n    price_not_set: \"Narx belgilanmagan\",\n    price_label: \"Narx\",\n    qty_label: \"Miqdor\",\n    amount_label: \"Summa (USD\",\n    unit_suffix: \"/dona\",\n    amount_kind: \"Summa\",\n    check_id: \"ID tekshirish\",\n    checking: \"Tekshirilmoqda...\",\n    order_now: \"Buyurtma berish\",\n    placing_order: \"Yuborilmoqda...\",\n    enter_username: \"Telegram @username kiriting\",\n    enter_player_id: \"O'yinchi ID kiriting\",\n    enter_field: \"Kiriting:\",\n    val_valid: \"Topildi\",\n    val_verified_label: \"Tasdiqlangan akkaunt\",\n    val_id_label: \"ID\",\n    val_server_label: \"Server\",\n    val_region_label: \"Region\",\n    val_other_region: \"Boshqa regiondan topildi\",\n    val_switch_region: \"Shu regionga o'tish\",\n    val_checked_regions: \"ta region tekshirildi\",\n    val_invalid: \"Topilmadi / noto'g'ri\",\n    val_error: \"Tekshirib bo'lmadi (qayta urinib ko'ring)\",\n    val_unsupported: \"Bu o'yin uchun ID tekshiruvi yo'q\",\n    val_try: \"Sinab ko'ring:\",\n    order_placed_toast: \"Buyurtma qabul qilindi!\",\n    order_placed_title: \"Buyurtma berildi\",\n    status_label: \"Holat\",\n    order_id_label: \"Buyurtma ID\",\n    view_orders: \"Buyurtmalarni ko'rish\",\n    no_orders: \"Hali buyurtmalar yo'q.<br>Do'kondan xarid qiling!\",\n    open_from_tg: \"Buyurtmalarni ko'rish uchun ilovani Telegram orqali oching.\",\n    code_label: \"Kod\",\n    open_link: \"Yetkazib berish havolasi\",\n    created_label: \"Yaratilgan\",\n    delivered_label: \"Yetkazilgan\",\n    reason_label: \"Sabab\",\n    close: \"Yopish\",\n    admin_required: \"Admin ruxsati talab qilinadi.\",\n    admin_title: \"Admin Panel\",\n    admin_sub: \"Foydalanuvchilar, balans, narxlar va buyurtmalarni boshqarish\",\n    stat_users: \"Foydalanuvchilar\",\n    stat_orders: \"Buyurtmalar\",\n    stat_revenue: \"Tushum\",\n    stat_status: \"Holatlar\",\n    admin_topup: \"Balans to'ldirish\",\n    by_tg_id: \"Telegram ID bo'yicha\",\n    amount_usd: \"Summa (USD)\",\n    add_balance: \"Balans qo'shish\",\n    enter_tid_amt: \"Telegram ID va summani kiriting\",\n    balance_updated: \"Balans yangilandi\",\n    admin_prices: \"Mahsulot narxlari\",\n    editable: \"tahrirlanadi\",\n    edited: \"o'zgartirilgan\",\n    unit_price_usd: \"Birlik narxi (USD)\",\n    price_usd: \"Narx (USD)\",\n    save: \"Saqlash\",\n    price_saved: \"Narx saqlandi\",\n    recent_users: \"Oxirgi foydalanuvchilar\",\n    no_users: \"Foydalanuvchilar yo'q\",\n    recent_orders: \"Oxirgi buyurtmalar\",\n    no_orders_short: \"Buyurtmalar yo'q\",\n    topup_title: \"Hisobni to'ldirish\",\n    topup_sub: \"To'ldirish usulini tanlang\",\n    topup_atm_title: \"Bankomatdan to'ldirish\",\n    topup_atm_sub: \"Karta raqamiga to'lab chek yuboring\",\n    topup_amount_step_sub: \"To'ldirmoqchi bo'lgan summani kiriting\",\n    topup_amount_label: \"Summa (so'm)\",\n    topup_continue: \"Davom etish →\",\n    topup_pay: \"To'lash\",\n    topup_back: \"← Orqaga\",\n    topup_change_amt: \"← Summani o'zgartirish\",\n    topup_card_title: \"To'lov uchun karta raqami\",\n    topup_copy: \"Karta raqamini nusxalash\",\n    topup_copied: \"Nusxalandi ✓\",\n    enter_amount: \"Summa kiriting\",\n    amount_line: \"Summa\",\n    card_line: \"Karta\",\n    name_line: \"Ism\",\n    upload_hint: \"To'lov qilgach chek rasmini tanlab yuboring.\",\n    upload_btn: \"Chekni yuborish\",\n    uploading: \"Yuklanmoqda...\",\n    select_image: \"Rasm tanlang\",\n    image_too_big: \"Rasm 10MB dan kichik bo'lsin\",\n    receipt_sent: \"Chek adminga yuborildi ✅\",\n    guest: \"Mehmon\",\n    language: \"Til\",\n    about_title: \"Zenvoria haqida\",\n    about_text: \"Zenvoria — o'yinlarga donat, sovg'a kartalari va Telegram Stars/Premium ni tez va xavfsiz xarid qilish platformasi. 24/7 tezkor yetkazib berish va qulay to'lovlar.\",\n    our_website: \"Bizning veb-sayt\",\n    contact_operator: \"Operator bilan bog'lanish\",\n    close_app: \"Ilovani yopish\",\n    som: \"so'm\",\n    lang_toast: \"Til: O'zbekcha 🇺🇿\",\n    snow_on: \"Qor yoqildi ❄️\",\n    snow_off: \"Qor o'chirildi\",\n    online_chat: \"Online chat\",\n    online_chat_sub: \"Admin bilan tezkor aloqa\",\n    chat_title: \"Online chat\",\n    chat_sub: \"Xabaringiz to'g'ridan-to'g'ri admin botiga yuboriladi\",\n    chat_empty: \"Savolingiz bormi? Quyida xabar yozing — admin tez orada javob beradi.\",\n    chat_placeholder: \"Xabar yozing...\",\n    chat_send: \"Yuborish\",\n    chat_sending: \"Yuborilmoqda...\",\n    chat_sent: \"Xabar adminga yuborildi ✅\",\n    chat_admin_label: \"Admin\",\n    chat_you_label: \"Siz\",\n    chat_need_text: \"Xabar matnini kiriting\",\n    chat_refresh: \"Yangilash\",\n    banner_kicker: \"RASMIY • 24/7\",\n    banner_line1: \"O‘YINLARGA\",\n    banner_line2: \"TEZKOR DONAT\",\n    banner_cta: \"XARID QILING\",\n    hero_desc: \"Tezkor top-up & raqamli xizmatlar\",\n    trust_fast_t: \"Tezkor\",\n    trust_fast_s: \"yetkazib berish\",\n    trust_safe_t: \"100%\",\n    trust_safe_s: \"xavfsiz\",\n    trust_sup_t: \"24/7\",\n    trust_sup_s: \"qo'llab-quvvatlash\",\n    bal_label: \"Balans\",\n    online_status: \"Online\",\n    support_247: \"24/7 qo'llab-quvvatlash\",\n    act_topup: \"To'ldirish\",\n    act_topup_s: \"Hisobingizni to'ldiring\",\n    act_orders: \"Buyurtmalar\",\n    act_orders_s: \"Barcha buyurtmalar\",\n    act_chat: \"Online chat\",\n    act_chat_s: \"Admin bilan aloqa\",\n    games_title: \"O'yinlar\",\n    sub_freefire: \"Almaz va boshqa xizmatlar\",\n    sub_pubg: \"UC va boshqa xizmatlar\",\n    sub_steam: \"O'yinlar va balans\",\n    sub_tg_prem: \"Obuna va xizmatlar\",\n    sub_tg_stars: \"Yulduzlar va sovg'alar\",\n    support_title: \"Biz har doim siz bilan!\",\n    support_sub: \"Savollaringiz bo'lsa, qo'llab-quvvatlashga yozing\",\n    support_cta: \"Yozish\",\n    shop_title: \"Do'kon\",\n    shop_sub: \"O'yinlar, obunalar va sovg'a kartalar\",\n    shop_brands: \"brend\",\n    splash_searching: \"Zenvoria poisk...\",\n    splash_loading: \"Katalog yuklanmoqda...\",\n    splash_ready: \"Tayyor!\",\n    act_promo: \"Promokod\",\n    act_promo_s: \"Chegirma va bonuslar\",\n    select_pack: \"Paketni tanlang\",\n    promo_title: \"Promokod\",\n    promo_sub: \"Kodni kiriting — barcha xizmatlarga chegirma beriladi\",\n    promo_ph: \"Masalan: ZENVORIA10\",\n    promo_apply: \"Qo'llash\",\n    promo_remove: \"O'chirish\",\n    promo_active: \"Faol promokod\",\n    promo_expired: \"Promokod muddati tugagan\",\n    promo_applied_toast: \"Promokod qo'llandi\",\n    promo_removed_toast: \"Promokod o'chirildi\",\n    promo_left: \"Qolgan vaqt\",\n    promo_off: \"chegirma\",\n    top_donators: \"Top donaterlar\",\n    donators_all: \"Top 100\",\n    donators_modal_title: \"Top 100 donaterlar\",\n    donators_orders: \"ta donat\",\n    donators_empty: \"Hozircha donaterlar yo'q. Birinchi bo'ling!\",\n    reviews_title: \"Mijozlar fikri\",\n    reviews_empty: \"Hozircha izohlar yo'q. Birinchi bo'lib fikr qoldiring!\",\n    review_write: \"Izoh yozish\",\n    review_leave_btn: \"Izoh qoldirish\",\n    review_modal_title: \"Fikringizni qoldiring\",\n    review_ph: \"Xizmatimiz haqida fikringizni yozing (masalan: Zo'r, tez tushdi!)...\",\n    review_send: \"Yuborish\",\n    review_sent: \"Rahmat! Izohingiz qo'shildi\",\n    review_need_text: \"Kamida 2 ta belgi kiriting\",\n    review_src_bot: \"Bot\",\n    review_deleted: \"Izoh o'chirildi\",\n    review_only_hint: \"Donat tushgach, botga xabar va izoh qoldirish tugmasi keladi.\",\n    review_locked_title: \"Hozircha izoh qoldirib bo'lmaydi\",\n    review_go_shop: \"Do'konga o'tish\",\n    loading: \"Yuklanmoqda...\",\n    steam_login_label: \"Steam login (o'yindagi nik / login)\",\n    steam_login_ph: \"Steam loginingizni kiriting\",\n    steam_profit_note: \"Xizmat haqi bilan yakuniy narx\",\n    total_to_pay: \"To'lov summasi\",\n    admin_promos: \"Promokodlar\",\n    admin_promos_sub: \"Barcha xizmatlarga amal qiluvchi chegirmalar\",\n    admin_pricing: \"Steam va Valyuta sozlamalari\",\n    promo_code_label: \"Promokod nomi\",\n    promo_disc_label: \"Chegirma (%)\",\n    promo_dur_label: \"Amal qilish muddati\",\n    promo_max_label: \"Max ishlatish (0 = cheksiz)\",\n    promo_create: \"Promokod yaratish\",\n    promo_created: \"Promokod yaratildi\",\n    promo_deleted: \"Promokod o'chirildi\",\n    promo_empty: \"Hozircha promokodlar yo'q\",\n    promo_status_on: \"Faol\",\n    promo_status_off: \"To'xtatilgan\",\n    promo_status_exp: \"Muddati tugagan\",\n    pricing_saved: \"Narx sozlamalari saqlandi\",\n    save_settings: \"Sozlamalarni saqlash\",\n  },\n  ru: {\n    brand_sub: \"GAME • TOP-UP • SERVICE\",\n    nav_home: \"Главная\",\n    nav_catalog: \"Магазин\",\n    nav_orders: \"Заказы\",\n    nav_profile: \"Профиль\",\n    nav_admin: \"Админ\",\n    hero_title: \"Пополняйте игры за секунды ⚡\",\n    hero_sub: \"PUBG, Free Fire, Mobile Legends, Steam, Telegram Stars и другое.\",\n    hero_cta: \"Открыть каталог →\",\n    wallet_title: \"Кошелёк\",\n    topup_btn: \"Пополнить баланс\",\n    categories: \"Категории\",\n    cat_all: \"Все\",\n    cat_topups: \"Пополнения\",\n    cat_giftcards: \"Подарочные карты\",\n    popular: \"Популярное\",\n    see_all: \"Все\",\n    search_ph: \"Поиск игр и карт...\",\n    no_results: \"Ничего не найдено\",\n    product_one: \"товар\",\n    product_many: \"товаров\",\n    no_products: \"Нет доступных товаров\",\n    price_not_set: \"Цена не указана\",\n    price_label: \"Цена\",\n    qty_label: \"Количество\",\n    amount_label: \"Сумма (USD\",\n    unit_suffix: \"/шт\",\n    amount_kind: \"Сумма\",\n    check_id: \"Проверить ID\",\n    checking: \"Проверка...\",\n    order_now: \"Заказать\",\n    placing_order: \"Оформление...\",\n    enter_username: \"Введите Telegram @username\",\n    enter_player_id: \"Введите ID игрока\",\n    enter_field: \"Введите:\",\n    val_valid: \"Найден\",\n    val_verified_label: \"Аккаунт подтверждён\",\n    val_id_label: \"ID\",\n    val_server_label: \"Сервер\",\n    val_region_label: \"Регион\",\n    val_other_region: \"Найдено в другом регионе\",\n    val_switch_region: \"Перейти в этот регион\",\n    val_checked_regions: \"регионов проверено\",\n    val_invalid: \"Не найден / неверно\",\n    val_error: \"Не удалось проверить (попробуйте снова)\",\n    val_unsupported: \"Проверка ID недоступна для этой игры\",\n    val_try: \"Попробуйте:\",\n    order_placed_toast: \"Заказ оформлен!\",\n    order_placed_title: \"Заказ создан\",\n    status_label: \"Статус\",\n    order_id_label: \"ID заказа\",\n    view_orders: \"Мои заказы\",\n    no_orders: \"Заказов пока нет.<br>Выберите товар в магазине!\",\n    open_from_tg: \"Откройте приложение через Telegram, чтобы видеть заказы.\",\n    code_label: \"Код\",\n    open_link: \"Ссылка выдачи\",\n    created_label: \"Создан\",\n    delivered_label: \"Выдан\",\n    reason_label: \"Причина\",\n    close: \"Закрыть\",\n    admin_required: \"Требуются права администратора.\",\n    admin_title: \"Админ-панель\",\n    admin_sub: \"Управление пользователями, балансом, ценами и заказами\",\n    stat_users: \"Пользователи\",\n    stat_orders: \"Заказы\",\n    stat_revenue: \"Выручка\",\n    stat_status: \"Статусы\",\n    admin_topup: \"Пополнить баланс\",\n    by_tg_id: \"по Telegram ID\",\n    amount_usd: \"Сумма (USD)\",\n    add_balance: \"Начислить\",\n    enter_tid_amt: \"Введите Telegram ID и сумму\",\n    balance_updated: \"Баланс обновлён\",\n    admin_prices: \"Цены товаров\",\n    editable: \"редактируется\",\n    edited: \"изменено\",\n    unit_price_usd: \"Цена за единицу (USD)\",\n    price_usd: \"Цена (USD)\",\n    save: \"Сохранить\",\n    price_saved: \"Цена сохранена\",\n    recent_users: \"Новые пользователи\",\n    no_users: \"Пользователей нет\",\n    recent_orders: \"Последние заказы\",\n    no_orders_short: \"Заказов нет\",\n    topup_title: \"Пополнение баланса\",\n    topup_sub: \"Выберите способ пополнения\",\n    topup_atm_title: \"Пополнить через банкомат\",\n    topup_atm_sub: \"Оплата на карту и отправка чека\",\n    topup_amount_step_sub: \"Введите сумму пополнения\",\n    topup_amount_label: \"Сумма (сум)\",\n    topup_continue: \"Продолжить →\",\n    topup_pay: \"Оплатить\",\n    topup_back: \"← Назад\",\n    topup_change_amt: \"← Изменить сумму\",\n    topup_card_title: \"Номер карты для оплаты\",\n    topup_copy: \"Скопировать номер карты\",\n    topup_copied: \"Скопировано ✓\",\n    enter_amount: \"Введите сумму\",\n    amount_line: \"Сумма\",\n    card_line: \"Карта\",\n    name_line: \"Имя\",\n    upload_hint: \"После оплаты выберите фото чека и отправьте.\",\n    upload_btn: \"Отправить чек\",\n    uploading: \"Загрузка...\",\n    select_image: \"Выберите изображение\",\n    image_too_big: \"Размер изображения должен быть меньше 10 МБ\",\n    receipt_sent: \"Чек отправлен админу ✅\",\n    guest: \"Гость\",\n    language: \"Язык\",\n    about_title: \"О Zenvoria\",\n    about_text: \"Zenvoria — быстрое и безопасное пополнение игр, подарочные карты и Telegram Stars/Premium. Круглосуточная мгновенная доставка и удобная оплата.\",\n    our_website: \"Наш веб-сайт\",\n    contact_operator: \"Связаться с оператором\",\n    close_app: \"Закрыть приложение\",\n    som: \"сум\",\n    lang_toast: \"Язык: Русский 🇷🇺\",\n    snow_on: \"Снег включён ❄️\",\n    snow_off: \"Снег выключен\",\n    online_chat: \"Онлайн-чат\",\n    online_chat_sub: \"Быстрая связь с админом\",\n    chat_title: \"Онлайн-чат\",\n    chat_sub: \"Ваше сообщение сразу поступит в админ-бот\",\n    chat_empty: \"Есть вопрос? Напишите сообщение ниже — админ скоро ответит.\",\n    chat_placeholder: \"Напишите сообщение...\",\n    chat_send: \"Отправить\",\n    chat_sending: \"Отправка...\",\n    chat_sent: \"Сообщение отправлено админу ✅\",\n    chat_admin_label: \"Админ\",\n    chat_you_label: \"Вы\",\n    chat_need_text: \"Введите текст сообщения\",\n    chat_refresh: \"Обновить\",\n    banner_kicker: \"ОФИЦИАЛЬНО • 24/7\",\n    banner_line1: \"ДОНАТ В ИГРЫ\",\n    banner_line2: \"ЗА СЕКУНДЫ\",\n    banner_cta: \"КУПИТЬ\",\n    hero_desc: \"Быстрый донат и цифровые услуги\",\n    trust_fast_t: \"Быстрая\",\n    trust_fast_s: \"доставка\",\n    trust_safe_t: \"100%\",\n    trust_safe_s: \"безопасно\",\n    trust_sup_t: \"24/7\",\n    trust_sup_s: \"поддержка\",\n    bal_label: \"Баланс\",\n    online_status: \"Online\",\n    support_247: \"Поддержка 24/7\",\n    act_topup: \"Пополнить\",\n    act_topup_s: \"Пополните баланс\",\n    act_orders: \"Заказы\",\n    act_orders_s: \"Все ваши заказы\",\n    act_chat: \"Онлайн-чат\",\n    act_chat_s: \"Связь с админом\",\n    games_title: \"Игры\",\n    sub_freefire: \"Алмазы и услуги\",\n    sub_pubg: \"UC и услуги\",\n    sub_steam: \"Игры и баланс\",\n    sub_tg_prem: \"Подписка и услуги\",\n    sub_tg_stars: \"Звёзды и подарки\",\n    support_title: \"Мы всегда с вами!\",\n    support_sub: \"Есть вопросы? Напишите в поддержку\",\n    support_cta: \"Написать\",\n    shop_title: \"Магазин\",\n    shop_sub: \"Игры, подписки и подарочные карты\",\n    shop_brands: \"брендов\",\n    splash_searching: \"Zenvoria поиск...\",\n    splash_loading: \"Загрузка каталога...\",\n    splash_ready: \"Готово!\",\n    act_promo: \"Промокод\",\n    act_promo_s: \"Скидки и бонусы\",\n    select_pack: \"Выберите пакет\",\n    promo_title: \"Промокод\",\n    promo_sub: \"Введите код — скидка действует на все услуги\",\n    promo_ph: \"Например: ZENVORIA10\",\n    promo_apply: \"Применить\",\n    promo_remove: \"Удалить\",\n    promo_active: \"Активный промокод\",\n    promo_expired: \"Срок промокода истёк\",\n    promo_applied_toast: \"Промокод применён\",\n    promo_removed_toast: \"Промокод удалён\",\n    promo_left: \"Осталось\",\n    promo_off: \"скидка\",\n    top_donators: \"Топ донатеры\",\n    donators_all: \"Топ 100\",\n    donators_modal_title: \"Топ 100 донатеров\",\n    donators_orders: \"донатов\",\n    donators_empty: \"Пока нет донатеров. Станьте первым!\",\n    reviews_title: \"Отзывы клиентов\",\n    reviews_empty: \"Пока нет отзывов. Оставьте первый отзыв!\",\n    review_write: \"Написать отзыв\",\n    review_leave_btn: \"Оставить отзыв\",\n    review_modal_title: \"Оставьте ваш отзыв\",\n    review_ph: \"Напишите отзыв о сервисе (например: Быстро и удобно!)...\",\n    review_send: \"Отправить\",\n    review_sent: \"Спасибо! Отзыв опубликован\",\n    review_need_text: \"Введите минимум 2 символа\",\n    review_src_bot: \"Бот\",\n    review_deleted: \"Отзыв удалён\",\n    review_only_hint: \"После зачисления доната придёт сообщение в бот с кнопкой для отзыва.\",\n    review_locked_title: \"Пока нельзя оставить отзыв\",\n    review_go_shop: \"Перейти в магазин\",\n    loading: \"Загрузка...\",\n    steam_login_label: \"Логин Steam (ник в Steam)\",\n    steam_login_ph: \"Введите логин Steam\",\n    steam_profit_note: \"Итоговая цена с учётом комиссии\",\n    total_to_pay: \"К оплате\",\n    admin_promos: \"Промокоды\",\n    admin_promos_sub: \"Скидки на все услуги на заданное время\",\n    admin_pricing: \"Настройки Steam и курса\",\n    promo_code_label: \"Код промокода\",\n    promo_disc_label: \"Скидка (%)\",\n    promo_dur_label: \"Срок действия\",\n    promo_max_label: \"Лимит (0 = без лимита)\",\n    promo_create: \"Создать промокод\",\n    promo_created: \"Промокод создан\",\n    promo_deleted: \"Промокод удалён\",\n    promo_empty: \"Промокодов пока нет\",\n    promo_status_on: \"Активен\",\n    promo_status_off: \"На паузе\",\n    promo_status_exp: \"Истёк\",\n    pricing_saved: \"Настройки цен сохранены\",\n    save_settings: \"Сохранить настройки\",\n  },\n  en: {\n    brand_sub: \"GAME • TOP-UP • SERVICE\",\n    nav_home: \"Home\",\n    nav_catalog: \"Shop\",\n    nav_orders: \"Orders\",\n    nav_profile: \"Profile\",\n    nav_admin: \"Admin\",\n    hero_title: \"Top up your game in seconds ⚡\",\n    hero_sub: \"PUBG, Free Fire, Mobile Legends, Steam, Telegram Stars & more.\",\n    hero_cta: \"Browse catalog →\",\n    wallet_title: \"Wallet\",\n    topup_btn: \"Top up balance\",\n    categories: \"Categories\",\n    cat_all: \"All\",\n    cat_topups: \"Top-Ups\",\n    cat_giftcards: \"Gift Cards\",\n    popular: \"Popular\",\n    see_all: \"See all\",\n    search_ph: \"Search games, cards...\",\n    no_results: \"No results\",\n    product_one: \"product\",\n    product_many: \"products\",\n    no_products: \"No products available\",\n    price_not_set: \"Price not set\",\n    price_label: \"Price\",\n    qty_label: \"Quantity\",\n    amount_label: \"Amount (USD\",\n    unit_suffix: \"/unit\",\n    amount_kind: \"Amount\",\n    check_id: \"Check ID\",\n    checking: \"Checking...\",\n    order_now: \"Order now\",\n    placing_order: \"Placing order...\",\n    enter_username: \"Enter Telegram @username\",\n    enter_player_id: \"Enter player ID\",\n    enter_field: \"Enter:\",\n    val_valid: \"Verified\",\n    val_verified_label: \"Account verified\",\n    val_id_label: \"ID\",\n    val_server_label: \"Server\",\n    val_region_label: \"Region\",\n    val_other_region: \"Found in another region\",\n    val_switch_region: \"Switch to this region\",\n    val_checked_regions: \"regions checked\",\n    val_invalid: \"Invalid / not found\",\n    val_error: \"Could not check (retry or order anyway)\",\n    val_unsupported: \"This game has no ID check\",\n    val_try: \"Try:\",\n    order_placed_toast: \"Order placed!\",\n    order_placed_title: \"Order placed\",\n    status_label: \"Status\",\n    order_id_label: \"Order ID\",\n    view_orders: \"View orders\",\n    no_orders: \"No orders yet.<br>Buy something from the shop!\",\n    open_from_tg: \"Open this app from Telegram to see your orders.\",\n    code_label: \"Code\",\n    open_link: \"Open delivery link\",\n    created_label: \"Created\",\n    delivered_label: \"Delivered\",\n    reason_label: \"Reason\",\n    close: \"Close\",\n    admin_required: \"Admin access required.\",\n    admin_title: \"Admin Panel\",\n    admin_sub: \"Manage users, balances, prices and orders\",\n    stat_users: \"Users\",\n    stat_orders: \"Orders\",\n    stat_revenue: \"Revenue\",\n    stat_status: \"Status\",\n    admin_topup: \"Top up balance\",\n    by_tg_id: \"by Telegram ID\",\n    amount_usd: \"Amount (USD)\",\n    add_balance: \"Add balance\",\n    enter_tid_amt: \"Enter Telegram ID and amount\",\n    balance_updated: \"Balance updated\",\n    admin_prices: \"Product prices\",\n    editable: \"editable\",\n    edited: \"edited\",\n    unit_price_usd: \"Unit price (USD)\",\n    price_usd: \"Price (USD)\",\n    save: \"Save\",\n    price_saved: \"Price saved\",\n    recent_users: \"Recent users\",\n    no_users: \"No users\",\n    recent_orders: \"Recent orders\",\n    no_orders_short: \"No orders\",\n    topup_title: \"Top up balance\",\n    topup_sub: \"Choose a top-up method\",\n    topup_atm_title: \"Top up via ATM\",\n    topup_atm_sub: \"Transfer to card and upload receipt\",\n    topup_amount_step_sub: \"Enter the amount to top up\",\n    topup_amount_label: \"Amount (UZS)\",\n    topup_continue: \"Continue →\",\n    topup_pay: \"Pay\",\n    topup_back: \"← Back\",\n    topup_change_amt: \"← Change amount\",\n    topup_card_title: \"Card number for payment\",\n    topup_copy: \"Copy card number\",\n    topup_copied: \"Copied ✓\",\n    enter_amount: \"Enter amount\",\n    amount_line: \"Amount\",\n    card_line: \"Card\",\n    name_line: \"Name\",\n    upload_hint: \"After paying, choose and send the receipt photo.\",\n    upload_btn: \"Send receipt\",\n    uploading: \"Uploading...\",\n    select_image: \"Select an image\",\n    image_too_big: \"Image must be under 10MB\",\n    receipt_sent: \"Receipt sent to admin ✅\",\n    guest: \"Guest\",\n    language: \"Language\",\n    about_title: \"About Zenvoria\",\n    about_text: \"Zenvoria — fast and secure game top-ups, gift cards and Telegram Stars/Premium. 24/7 instant delivery and convenient payments.\",\n    our_website: \"Our website\",\n    contact_operator: \"Contact operator\",\n    close_app: \"Close app\",\n    som: \"so'm\",\n    lang_toast: \"Language: English 🇬🇧\",\n    snow_on: \"Snow enabled ❄️\",\n    snow_off: \"Snow disabled\",\n    online_chat: \"Online chat\",\n    online_chat_sub: \"Direct support with admin\",\n    chat_title: \"Online chat\",\n    chat_sub: \"Your message goes straight to the admin bot\",\n    chat_empty: \"Have a question? Write below and an admin will reply shortly.\",\n    chat_placeholder: \"Write a message...\",\n    chat_send: \"Send\",\n    chat_sending: \"Sending...\",\n    chat_sent: \"Message sent to admin ✅\",\n    chat_admin_label: \"Admin\",\n    chat_you_label: \"You\",\n    chat_need_text: \"Please enter a message\",\n    chat_refresh: \"Refresh\",\n    banner_kicker: \"OFFICIAL • 24/7\",\n    banner_line1: \"INSTANT GAME\",\n    banner_line2: \"TOP-UP & CARDS\",\n    banner_cta: \"BUY NOW\",\n    hero_desc: \"Instant top-up & digital services\",\n    trust_fast_t: \"Instant\",\n    trust_fast_s: \"delivery\",\n    trust_safe_t: \"100%\",\n    trust_safe_s: \"secure\",\n    trust_sup_t: \"24/7\",\n    trust_sup_s: \"support\",\n    bal_label: \"Balance\",\n    online_status: \"Online\",\n    support_247: \"24/7 support\",\n    act_topup: \"Top up\",\n    act_topup_s: \"Add funds now\",\n    act_orders: \"Orders\",\n    act_orders_s: \"All your orders\",\n    act_chat: \"Online chat\",\n    act_chat_s: \"Contact admin\",\n    games_title: \"Games\",\n    sub_freefire: \"Diamonds & more\",\n    sub_pubg: \"UC & services\",\n    sub_steam: \"Games & wallet\",\n    sub_tg_prem: \"Subscription & perks\",\n    sub_tg_stars: \"Stars & gifts\",\n    support_title: \"We're always here!\",\n    support_sub: \"Questions? Message our support team\",\n    support_cta: \"Message\",\n    shop_title: \"Shop\",\n    shop_sub: \"Games, subscriptions & gift cards\",\n    shop_brands: \"brands\",\n    splash_searching: \"Zenvoria search...\",\n    splash_loading: \"Loading catalog...\",\n    splash_ready: \"Ready!\",\n    act_promo: \"Promocode\",\n    act_promo_s: \"Discounts & bonuses\",\n    select_pack: \"Choose package\",\n    promo_title: \"Promocode\",\n    promo_sub: \"Enter a code for instant discount on all services\",\n    promo_ph: \"e.g. ZENVORIA10\",\n    promo_apply: \"Apply\",\n    promo_remove: \"Remove\",\n    promo_active: \"Active promo\",\n    promo_expired: \"Promocode expired\",\n    promo_applied_toast: \"Promocode applied\",\n    promo_removed_toast: \"Promocode removed\",\n    promo_left: \"Time left\",\n    promo_off: \"off\",\n    top_donators: \"Top Donators\",\n    donators_all: \"Top 100\",\n    donators_modal_title: \"Top 100 Donators\",\n    donators_orders: \"top-ups\",\n    donators_empty: \"No donators yet. Be the first!\",\n    reviews_title: \"Customer Reviews\",\n    reviews_empty: \"No reviews yet. Be the first to review!\",\n    review_write: \"Write review\",\n    review_leave_btn: \"Leave review\",\n    review_modal_title: \"Share your feedback\",\n    review_ph: \"Write your review (e.g. Fast and reliable!)...\",\n    review_send: \"Submit\",\n    review_sent: \"Thank you! Review published\",\n    review_need_text: \"Please enter at least 2 characters\",\n    review_src_bot: \"Bot\",\n    review_deleted: \"Review deleted\",\n    review_only_hint: \"Once your top-up is delivered, you'll get a bot message with a review button.\",\n    review_locked_title: \"Review unavailable yet\",\n    review_go_shop: \"Go to Shop\",\n    loading: \"Loading...\",\n    steam_login_label: \"Steam login (account name)\",\n    steam_login_ph: \"Enter your Steam login\",\n    steam_profit_note: \"Final price including service fee\",\n    total_to_pay: \"Total to pay\",\n    admin_promos: \"Promocodes\",\n    admin_promos_sub: \"Time-limited discounts for all services\",\n    admin_pricing: \"Steam & Rate settings\",\n    promo_code_label: \"Promo code\",\n    promo_disc_label: \"Discount (%)\",\n    promo_dur_label: \"Duration\",\n    promo_max_label: \"Max uses (0 = unlimited)\",\n    promo_create: \"Create promo\",\n    promo_created: \"Promo created\",\n    promo_deleted: \"Promo deleted\",\n    promo_empty: \"No promocodes yet\",\n    promo_status_on: \"Active\",\n    promo_status_off: \"Paused\",\n    promo_status_exp: \"Expired\",\n    pricing_saved: \"Pricing settings saved\",\n    save_settings: \"Save settings\",\n  },\n};\n\nfunction normLang(code) {\n  const c = String(code || '').toLowerCase().slice(0, 2);\n  return SUPPORTED_LANGS.includes(c) ? c : 'uz';\n}\n\nfunction detectInitialLang() {\n  try {\n    const saved = localStorage.getItem('zenvoria_lang');\n    if (saved && SUPPORTED_LANGS.includes(saved)) return saved;\n  } catch {}\n  const tgLang = tg?.initDataUnsafe?.user?.language_code;\n  if (tgLang) return normLang(tgLang);\n  return 'uz';\n}\n\nconst state = {\n  user: null,\n  initData: tg?.initData || '',\n  route: 'home',\n  prevRoute: 'home',\n  lang: detectInitialLang(),\n  catalog: null,\n  brands: [],\n  orders: [],\n  isAdmin: false,\n  pricing: { usd_rate: UZS_RATE, steam_markup_percent: 4, steam_min_profit_uzs: 3000 },\n  promo: null, // { code, discount_percent, expires_at }\n  currentBrand: null,\n  brandProductIdx: 0,\n};\n\nfunction t(key) {\n  return (I18N[state.lang] && I18N[state.lang][key]) || I18N.uz[key] || key;\n}\n\nfunction catLabel(slug) {\n  if (slug === 'top-ups') return t('cat_topups');\n  if (slug === 'gift-cards') return t('cat_giftcards');\n  return slug;\n}\n\nfunction applyStaticLang() {\n  document.documentElement.lang = state.lang;\n  document.querySelectorAll('[data-i18n]').forEach(el => {\n    const k = el.getAttribute('data-i18n');\n    if (k) el.textContent = t(k);\n  });\n  document.querySelectorAll('.lang-btn').forEach(btn => {\n    btn.classList.toggle('active', btn.dataset.lang === state.lang);\n  });\n}\n\nasync function setLanguage(lang, { syncServer = true, notify = true } = {}) {\n  state.lang = normLang(lang);\n  try { localStorage.setItem('zenvoria_lang', state.lang); } catch {}\n  applyStaticLang();\n  render();\n  if (notify) toast(t('lang_toast'), 1600);\n  if (syncServer && state.initData) {\n    try {\n      await api('/user/lang', { method: 'POST', body: JSON.stringify({ lang: state.lang }) });\n    } catch {}\n  }\n}\n\ndocument.addEventListener('click', (e) => {\n  const lb = e.target.closest('.lang-btn');\n  if (lb && lb.dataset.lang) {\n    setLanguage(lb.dataset.lang);\n  }\n});\n\n// ---------- API helpers ----------\nfunction getInitData() {\n  const fromTg = window.Telegram?.WebApp?.initData || '';\n  if (fromTg) {\n    state.initData = fromTg;\n    try { sessionStorage.setItem('zenvoria_init_data', fromTg); } catch {}\n    return fromTg;\n  }\n  try {\n    const hash = window.location.hash ? window.location.hash.slice(1) : '';\n    if (hash) {\n      const hp = new URLSearchParams(hash);\n      const val = hp.get('tgWebAppData');\n      if (val) {\n        state.initData = val;\n        sessionStorage.setItem('zenvoria_init_data', val);\n        return val;\n      }\n    }\n    const sp = new URLSearchParams(window.location.search);\n    const sval = sp.get('tgWebAppData');\n    if (sval) {\n      state.initData = sval;\n      sessionStorage.setItem('zenvoria_init_data', sval);\n      return sval;\n    }\n    const saved = sessionStorage.getItem('zenvoria_init_data');\n    if (saved) {\n      state.initData = saved;\n      return saved;\n    }\n  } catch {}\n  return state.initData || '';\n}\n\nfunction parseUserFromInitData(initData) {\n  if (!initData) return null;\n  try {\n    const raw = new URLSearchParams(initData).get('user');\n    return raw ? JSON.parse(raw) : null;\n  } catch {\n    return null;\n  }\n}\n\nasync function api(path, opts = {}, _retried = false) {\n  const headers = { 'Content-Type': 'application/json' };\n  const initData = getInitData();\n  let url = API + path;\n  if (initData) {\n    headers['X-Telegram-Init-Data'] = initData;\n    headers['Authorization'] = `tma ${initData}`;\n  } else if (state.user?.id) {\n    const sep = url.includes('?') ? '&' : '?';\n    url += `${sep}dev_user_id=${encodeURIComponent(state.user.id)}`;\n  }\n  const res = await fetch(url, { ...opts, headers: { ...headers, ...(opts.headers || {}) } });\n  if (res.status === 401 && !_retried) {\n    const fresh = window.Telegram?.WebApp?.initData || '';\n    if (fresh && fresh !== initData) {\n      state.initData = fresh;\n      return api(path, opts, true);\n    }\n  }\n  const data = await res.json().catch(() => ({}));\n  if (!res.ok) throw new Error(data.error || data.detail || `HTTP ${res.status}`);\n  return data;\n}\n\n// ---------- Utils & Pricing / Promo ----------\nfunction getRate() {\n  return Number(state.pricing?.usd_rate) || UZS_RATE;\n}\nfunction fmtUzs(n) {\n  return Math.round(Number(n) || 0).toLocaleString('uz-UZ') + ' ' + t('som');\n}\nfunction money(v) { return Math.round(Number(v) * getRate()).toLocaleString('uz-UZ') + ' ' + t('som'); }\nfunction isSteamSlug(slug) {\n  const s = String(slug || '').toLowerCase();\n  return s === 'steam' || s.startsWith('steam-wallet') || s.startsWith('steam');\n}\nfunction calcSteamUzs(baseUsd) {\n  const rate = getRate();\n  const baseUzs = Number(baseUsd) * rate;\n  if (!Number.isFinite(baseUzs) || baseUzs <= 0) return 0;\n  const pct = Number(state.pricing?.steam_markup_percent ?? 4);\n  const minProfit = Number(state.pricing?.steam_min_profit_uzs ?? 3000);\n  const profit = Math.max(minProfit, Math.round(baseUzs * (pct / 100)));\n  return Math.round(baseUzs + profit);\n}\nfunction getActivePromo() {\n  if (!state.promo || !state.promo.code || !state.promo.expires_at) return null;\n  const expMs = new Date(state.promo.expires_at).getTime();\n  if (!expMs || expMs <= Date.now()) return null;\n  return state.promo;\n}\nfunction applyPromoDiscount(uzs) {\n  const p = getActivePromo();\n  const orig = Math.max(0, Math.round(Number(uzs) || 0));\n  if (!p) return { orig, final: orig, discount: 0, promo: null };\n  const final = Math.max(0, Math.round(orig * (1 - Number(p.discount_percent) / 100)));\n  return { orig, final, discount: Number(p.discount_percent), promo: p };\n}\nfunction formatCountdown(expiresAtIso) {\n  const expMs = new Date(expiresAtIso || 0).getTime();\n  const sec = Math.max(0, Math.floor((expMs - Date.now()) / 1000));\n  const d = Math.floor(sec / 86400);\n  const h = Math.floor((sec % 86400) / 3600);\n  const m = Math.floor((sec % 3600) / 60);\n  const s = sec % 60;\n  const pad = (x) => String(x).padStart(2, '0');\n  if (d > 0) return `${d}k ${pad(h)}:${pad(m)}:${pad(s)}`;\n  return `${pad(h)}:${pad(m)}:${pad(s)}`;\n}\nfunction savePromoLocal(p) {\n  state.promo = p;\n  try {\n    if (p) localStorage.setItem('zenvoria_promo', JSON.stringify(p));\n    else localStorage.removeItem('zenvoria_promo');\n  } catch {}\n}\nfunction clearPromo(notifyExpired = false) {\n  const had = !!state.promo;\n  savePromoLocal(null);\n  if (notifyExpired && had) toast(t('promo_expired'));\n  document.querySelectorAll('.promo-timer[data-exp]').forEach(el => {\n    const strip = el.closest('.promo-strip');\n    if (strip) strip.remove();\n  });\n}\nasync function loadConfig() {\n  try {\n    const cfg = await api('/config');\n    if (cfg && cfg.usd_rate) state.pricing = cfg;\n  } catch {}\n}\nasync function validateAndSavePromo(code, silent = false) {\n  const clean = String(code || '').trim().toUpperCase();\n  if (!clean) throw new Error(t('promo_ph'));\n  const res = await api('/promo/validate', { method: 'POST', body: JSON.stringify({ code: clean }) });\n  const saved = { code: res.code, discount_percent: res.discount_percent, expires_at: res.expires_at };\n  savePromoLocal(saved);\n  if (!silent) toast(`${t('promo_applied_toast')}: -${saved.discount_percent}%`);\n  return saved;\n}\nasync function loadSavedPromo() {\n  try {\n    const raw = localStorage.getItem('zenvoria_promo');\n    if (!raw) return;\n    const parsed = JSON.parse(raw);\n    if (!parsed?.code) return;\n    if (new Date(parsed.expires_at || 0).getTime() <= Date.now()) {\n      clearPromo(false);\n      return;\n    }\n    await validateAndSavePromo(parsed.code, true);\n  } catch {\n    clearPromo(false);\n  }\n}\nfunction startPromoTicker() {\n  if (window._promoTicker) clearInterval(window._promoTicker);\n  window._promoTicker = setInterval(() => {\n    const p = state.promo;\n    if (p && new Date(p.expires_at || 0).getTime() <= Date.now()) {\n      clearPromo(true);\n      if (state.route === 'brand' && state.currentBrand) renderBrandPage(document.getElementById('view'), state.currentBrand);\n      return;\n    }\n    document.querySelectorAll('[data-promo-exp]').forEach(el => {\n      const exp = el.getAttribute('data-promo-exp');\n      if (!exp) return;\n      const ms = new Date(exp).getTime();\n      if (ms <= Date.now()) {\n        el.textContent = '00:00:00';\n      } else {\n        el.textContent = formatCountdown(exp);\n      }\n    });\n  }, 1000);\n}\nfunction esc(s) { return String(s ?? '').replace(/[&<>\"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;',\"'\":'&#39;'}[c])); }\nfunction toast(msg, ms = 2600) {\n  const tEl = document.getElementById('toast');\n  tEl.textContent = msg; tEl.hidden = false;\n  clearTimeout(tEl._t); tEl._t = setTimeout(() => tEl.hidden = true, ms);\n}\nfunction openModal(html) {\n  document.getElementById('modal-body').innerHTML = html;\n  document.getElementById('modal').hidden = false;\n  document.body.style.overflow = 'hidden';\n}\nlet chatPollTimer = null;\nfunction stopChatPolling() {\n  if (chatPollTimer) {\n    clearInterval(chatPollTimer);\n    chatPollTimer = null;\n  }\n}\nfunction closeModal() {\n  stopChatPolling();\n  document.getElementById('modal').hidden = true;\n  document.body.style.overflow = '';\n}\ndocument.addEventListener('click', (e) => {\n  if (e.target.matches('[data-close]')) closeModal();\n});\n\n// ---------- Routing ----------\nfunction setRoute(route) {\n  if (route !== 'brand') state.prevRoute = route;\n  state.route = route;\n  document.querySelectorAll('.navbtn').forEach(b => {\n    const active = b.dataset.route === route || (route === 'brand' && b.dataset.route === 'catalog');\n    b.classList.toggle('active', active);\n  });\n  render();\n}\ndocument.querySelectorAll('.navbtn').forEach(b => b.addEventListener('click', () => setRoute(b.dataset.route)));\n\nfunction render() {\n  const v = document.getElementById('view');\n  v.innerHTML = '<div class=\"spinner\"></div>';\n  switch (state.route) {\n    case 'home': renderHome(v); break;\n    case 'catalog': renderCatalog(v); break;\n    case 'brand':\n      if (state.currentBrand) renderBrandPage(v, state.currentBrand);\n      else renderCatalog(v);\n      break;\n    case 'orders': renderOrders(v); break;\n    case 'profile': renderProfile(v); break;\n    case 'admin': renderAdmin(v); break;\n  }\n}\n\n// ---------- Home ----------\nfunction findFeaturedBrand(brands, matchers, usedSlugs) {\n  const list = Array.isArray(brands) ? brands : [];\n  for (const m of matchers) {\n    const found = list.find(b => {\n      if (usedSlugs.has(b.slug)) return false;\n      const hay = `${b.slug || ''} ${b.name || ''}`.toLowerCase();\n      return hay.includes(m);\n    });\n    if (found) { usedSlugs.add(found.slug); return found; }\n  }\n  const fallback = list.find(b => !usedSlugs.has(b.slug));\n  if (fallback) usedSlugs.add(fallback.slug);\n  return fallback || null;\n}\n\nfunction featuredGameCard({ brand, title, sub, image }) {\n  const slug = brand?.slug || '';\n  const imgSrc = image || brand?.logo_url || '';\n  const action = slug ? `openBrand('${esc(slug)}')` : `setRoute('catalog')`;\n  return `<button type=\"button\" class=\"z-game-card\" onclick=\"${action}\">\n    ${imgSrc ? `<img src=\"${esc(imgSrc)}\" alt=\"${esc(title)}\" loading=\"eager\" decoding=\"async\" onerror=\"this.style.display='none'\">` : ''}\n    <div class=\"z-game-scrim\" aria-hidden=\"true\"></div>\n    <div class=\"z-game-info\">\n      <div class=\"z-game-text\">\n        <div class=\"z-game-name\">${esc(title)}</div>\n        <div class=\"z-game-sub\">${esc(sub)}</div>\n      </div>\n      <span class=\"z-game-arrow\" aria-hidden=\"true\">›</span>\n    </div>\n  </button>`;\n}\n\nasync function renderHome(v) {\n  if (!state.catalog) {\n    try { state.catalog = await api('/catalog'); }\n    catch (e) { v.innerHTML = `<div class=\"empty\"><div class=\"empty-icon warn\">${ICO.alert(26)}</div><p>${esc(e.message)}</p></div>`; return; }\n  }\n  const brands = state.catalog.brands || [];\n  const used = new Set();\n  const ff = findFeaturedBrand(brands, ['free-fire', 'free fire', 'freefire'], used);\n  const pubg = findFeaturedBrand(brands, ['pubg-mobile', 'pubg mobile', 'pubg'], used);\n  const steam = findFeaturedBrand(brands, ['steam'], used);\n  const tgPrem = findFeaturedBrand(brands, ['telegram-premium', 'telegram premium'], used);\n  const tgStars = findFeaturedBrand(brands, ['telegram-stars', 'telegram stars', 'stars'], used);\n\n  const row3 = [\n    { brand: ff, title: 'Free Fire', sub: t('sub_freefire'), image: '/assets/card-freefire.jpg' },\n    { brand: pubg, title: 'PUBG Mobile', sub: t('sub_pubg'), image: '/assets/card-pubg.jpg' },\n    { brand: steam, title: 'Steam', sub: t('sub_steam'), image: '/assets/card-steam.jpg' },\n  ];\n  const row2 = [\n    { brand: tgPrem, title: 'Telegram Premium', sub: t('sub_tg_prem'), image: '/assets/card-tg-premium.jpg' },\n    { brand: tgStars, title: 'Telegram Stars', sub: t('sub_tg_stars'), image: '/assets/card-tg-stars.jpg' },\n  ];\n\n  v.innerHTML = `\n    <section class=\"z-hero\">\n      <img class=\"z-hero-bg\" src=\"/assets/hero-orb.jpg\" alt=\"\" aria-hidden=\"true\" loading=\"eager\" decoding=\"async\" onerror=\"this.remove()\" />\n      <div class=\"z-hero-scrim\" aria-hidden=\"true\"></div>\n      <div class=\"z-hero-orb-mark\" aria-hidden=\"true\">Z</div>\n      <div class=\"z-hero-top\">\n        <div class=\"z-hero-chip\"><span class=\"bolt\">${ICO.bolt(11)}</span> ZENVORIA</div>\n        <div class=\"z-hero-title\">ZENVORIA<span class=\"grad\">TOP-UP</span></div>\n        <p class=\"z-hero-desc\">${esc(t('hero_desc'))}</p>\n      </div>\n      <div class=\"z-hero-trust\">\n        <div class=\"z-trust-item\">\n          <span class=\"z-trust-icon\" aria-hidden=\"true\">\n            <svg width=\"12\" height=\"12\" viewBox=\"0 0 24 24\" fill=\"currentColor\"><path d=\"M13 2 3 14h7l-1 8 10-12h-7z\"/></svg>\n          </span>\n          <span class=\"z-trust-text\"><strong>${esc(t('trust_fast_t'))}</strong><span>${esc(t('trust_fast_s'))}</span></span>\n        </div>\n        <div class=\"z-trust-item\">\n          <span class=\"z-trust-icon\" aria-hidden=\"true\">\n            <svg width=\"12\" height=\"12\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2.2\"><path d=\"M12 3 5 6v6c0 4 3 7 7 9 4-2 7-5 7-9V6z\"/><path d=\"m9 12 2 2 4-4\"/></svg>\n          </span>\n          <span class=\"z-trust-text\"><strong>${esc(t('trust_safe_t'))}</strong><span>${esc(t('trust_safe_s'))}</span></span>\n        </div>\n        <div class=\"z-trust-item\">\n          <span class=\"z-trust-icon\" aria-hidden=\"true\">\n            <svg width=\"12\" height=\"12\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2.2\"><path d=\"M4 13a8 8 0 0 1 16 0\"/><rect x=\"2\" y=\"13\" width=\"4\" height=\"6\" rx=\"1.5\"/><rect x=\"18\" y=\"13\" width=\"4\" height=\"6\" rx=\"1.5\"/></svg>\n          </span>\n          <span class=\"z-trust-text\"><strong>${esc(t('trust_sup_t'))}</strong><span>${esc(t('trust_sup_s'))}</span></span>\n        </div>\n      </div>\n    </section>\n\n    <div class=\"z-wallet\">\n      <button type=\"button\" class=\"z-wallet-left\" onclick=\"openTopup()\">\n        <span class=\"z-wallet-icon\" aria-hidden=\"true\">\n          <svg width=\"20\" height=\"20\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path d=\"M19 7V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-2\"/><path d=\"M21 12h-4a2 2 0 0 0 0 4h4z\"/></svg>\n        </span>\n        <span>\n          <span class=\"z-wallet-label\">${esc(t('bal_label'))}</span>\n          <span class=\"z-wallet-value\"><span id=\"home-balance\">0 ${esc(t('som'))}</span><span class=\"chev\">›</span></span>\n        </span>\n      </button>\n      <button type=\"button\" class=\"z-wallet-status\" onclick=\"openOnlineChat()\">\n        <span class=\"z-online-row\"><span class=\"z-online-dot\"></span>${esc(t('online_status'))}</span>\n        <span class=\"z-online-sub\"><span class=\"ico-inline\">${ICO.bolt(11)}</span>${esc(t('support_247'))}</span>\n      </button>\n    </div>\n\n    <div class=\"z-actions\">\n      <button type=\"button\" class=\"z-action-card tone-violet\" onclick=\"openTopup()\">\n        <span class=\"z-action-icon\" aria-hidden=\"true\">\n          <svg width=\"17\" height=\"17\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2.1\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><rect x=\"3\" y=\"5\" width=\"18\" height=\"14\" rx=\"2\"/><path d=\"M12 9v6M9 12h6\"/></svg>\n        </span>\n        <span class=\"z-action-body\">\n          <span>\n            <span class=\"z-action-title\" style=\"display:block\">${esc(t('act_topup'))}</span>\n            <span class=\"z-action-sub\" style=\"display:block\">${esc(t('act_topup_s'))}</span>\n          </span>\n          <span class=\"z-action-chev\">›</span>\n        </span>\n      </button>\n      <button type=\"button\" class=\"z-action-card tone-cyan\" onclick=\"setRoute('orders')\">\n        <span class=\"z-action-icon\" aria-hidden=\"true\">\n          <svg width=\"17\" height=\"17\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2.1\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path d=\"M6 3h12v18l-3-2-3 2-3-2-3 2z\"/><path d=\"M9 8h6M9 12h6\"/></svg>\n        </span>\n        <span class=\"z-action-body\">\n          <span>\n            <span class=\"z-action-title\" style=\"display:block\">${esc(t('act_orders'))}</span>\n            <span class=\"z-action-sub\" style=\"display:block\">${esc(t('act_orders_s'))}</span>\n          </span>\n          <span class=\"z-action-chev\">›</span>\n        </span>\n      </button>\n      <button type=\"button\" class=\"z-action-card tone-pink\" onclick=\"openPromoModal()\">\n        <span class=\"z-action-icon\" aria-hidden=\"true\">\n          ${ICO.gift(17)}\n        </span>\n        <span class=\"z-action-body\">\n          <span>\n            <span class=\"z-action-title\" style=\"display:block\">${esc(t('act_promo'))}</span>\n            <span class=\"z-action-sub\" style=\"display:block\">${esc(t('act_promo_s'))}</span>\n          </span>\n          <span class=\"z-action-chev\">›</span>\n        </span>\n      </button>\n    </div>\n\n    <div class=\"section\">\n      <div class=\"section-head\">\n        <div class=\"section-title\">\n          <svg width=\"19\" height=\"19\" viewBox=\"0 0 24 24\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"M7 6h10a5 5 0 0 1 4.9 6l-.8 4.2A3 3 0 0 1 18.2 18a2.8 2.8 0 0 1-2.2-1l-1.5-1.8H9.5L8 17a2.8 2.8 0 0 1-2.2 1 3 3 0 0 1-2.9-1.8L2.1 12A5 5 0 0 1 7 6zm1 4v1.5H6.5V13H8v1.5h1.5V13H11v-1.5H9.5V10H8zm8.5.5a1 1 0 1 0 0 2 1 1 0 0 0 0-2zm2 2a1 1 0 1 0 0 2 1 1 0 0 0 0-2z\"/></svg>\n          ${esc(t('games_title'))}\n        </div>\n        <button class=\"section-link\" onclick=\"setRoute('catalog')\">${esc(t('see_all'))} ›</button>\n      </div>\n      <div class=\"z-games-3\">${row3.map(featuredGameCard).join('')}</div>\n      <div class=\"z-games-2\">${row2.map(featuredGameCard).join('')}</div>\n    </div>\n\n    <div class=\"section\" id=\"home-top-donators-sec\">\n      <div class=\"section-head\">\n        <div class=\"section-title\"><span class=\"z-sec-ico-gold\" style=\"display:inline-flex\">${ICO.trophy(18)}</span> ${esc(t('top_donators'))}</div>\n        <button class=\"section-link\" onclick=\"openLeaderboardModal()\">${esc(t('donators_all'))} ›</button>\n      </div>\n      <div class=\"z-lb-card\" id=\"home-top-donators\">\n        <div class=\"z-lb-empty\">${esc(t('loading'))}</div>\n      </div>\n    </div>\n\n    <div class=\"section\" id=\"home-reviews-sec\">\n      <div class=\"section-head\">\n        <div class=\"section-title\"><span class=\"z-sec-ico-cyan\" style=\"display:inline-flex\">${ICO.star(18)}</span> ${esc(t('reviews_title'))}</div>\n        <button class=\"section-link\" onclick=\"openReviewModal()\">${esc(t('review_write'))} ›</button>\n      </div>\n      <div class=\"z-rev-card\" id=\"home-reviews\">\n        <div class=\"z-lb-empty\">${esc(t('loading'))}</div>\n      </div>\n    </div>\n\n    <div class=\"z-support\">\n      <div class=\"z-support-left\">\n        <span class=\"z-support-dot\" aria-hidden=\"true\"></span>\n        <span class=\"z-support-icon\" aria-hidden=\"true\">\n          <svg width=\"24\" height=\"24\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\" stroke-linecap=\"round\" stroke-linejoin=\"round\"><path d=\"M4 13a8 8 0 0 1 16 0\"/><rect x=\"2\" y=\"13\" width=\"4\" height=\"6\" rx=\"1.5\"/><rect x=\"18\" y=\"13\" width=\"4\" height=\"6\" rx=\"1.5\"/><path d=\"M18 19a4 4 0 0 1-4 3h-2\"/></svg>\n        </span>\n        <div style=\"min-width:0\">\n          <div class=\"z-support-title\">${esc(t('support_title'))}</div>\n          <div class=\"z-support-sub\">${esc(t('support_sub'))}</div>\n        </div>\n      </div>\n      <button type=\"button\" class=\"z-support-btn\" onclick=\"openOnlineChat()\">\n        <svg width=\"14\" height=\"14\" viewBox=\"0 0 24 24\" fill=\"currentColor\" aria-hidden=\"true\"><path d=\"m22 2-7 20-4-9-9-4Z\"/></svg>\n        ${esc(t('support_cta'))}\n      </button>\n    </div>\n  `;\n\n  (async () => {\n    try {\n      const b = await api('/balance');\n      const el = document.getElementById('home-balance');\n      if (el) el.textContent = money(b.balance_usd);\n      const chip = document.getElementById('balance');\n      if (chip) chip.textContent = money(b.balance_usd);\n    } catch {}\n  })();\n\n  loadHomeDonators();\n  loadHomeReviews();\n}\n\nfunction donatorRowHtml(d) {\n  const rankCls = d.rank <= 3 ? `rank-${d.rank}` : '';\n  const badge = d.rank === 1 ? ICO.crown(15) : String(d.rank);\n  const initial = (d.name || 'U').replace(/^@/, '')[0] || 'U';\n  return `<div class=\"z-lb-row ${rankCls}\">\n    <span class=\"z-lb-rank\">${badge}</span>\n    <span class=\"z-lb-avatar\">${esc(initial)}</span>\n    <div class=\"z-lb-info\">\n      <div class=\"z-lb-name\">${esc(d.name)}</div>\n      <div class=\"z-lb-meta\">${d.orders_count} ${esc(t('donators_orders'))}</div>\n    </div>\n    <div class=\"z-lb-amt\">${esc(fmtUzs(d.total_uzs))}</div>\n  </div>`;\n}\n\nfunction starsRowHtml(rating) {\n  const r = Math.max(1, Math.min(5, Math.round(Number(rating) || 5)));\n  let html = '';\n  for (let i = 1; i <= 5; i++) {\n    html += `<span class=\"${i <= r ? '' : 'dim'}\">${ICO.starFill(13)}</span>`;\n  }\n  return `<span class=\"z-rev-stars\" aria-label=\"${r}/5\">${html}</span>`;\n}\n\nfunction reviewItemHtml(rev) {\n  const initial = (rev.user_name || 'M')[0] || 'M';\n  const dateStr = rev.created_at ? new Date(rev.created_at).toLocaleDateString() : '';\n  const srcBadge = rev.source === 'bot' ? `<span class=\"z-rev-src\">${esc(t('review_src_bot'))}</span>` : '';\n  const delBtn = state.isAdmin ? `<button type=\"button\" class=\"z-rev-del\" data-del-review=\"${rev.id}\">×</button>` : '';\n  return `<div class=\"z-rev-item\">\n    <div class=\"z-rev-head\">\n      <span class=\"z-lb-avatar\" style=\"width:30px;height:30px;flex-basis:30px;font-size:12px\">${esc(initial)}</span>\n      <div class=\"z-rev-meta\">\n        <div class=\"z-rev-name-row\"><span class=\"z-rev-name\">${esc(rev.user_name)}</span>${srcBadge}</div>\n        <div class=\"z-rev-date\">${esc(dateStr)}</div>\n      </div>\n      ${starsRowHtml(rev.rating)}\n      ${delBtn}\n    </div>\n    <div class=\"z-rev-text\">${esc(rev.text)}</div>\n  </div>`;\n}\n\nasync function loadHomeDonators() {\n  const box = document.getElementById('home-top-donators');\n  if (!box) return;\n  try {\n    const res = await api('/top-donators?limit=100');\n    const list = Array.isArray(res?.donators) ? res.donators : [];\n    state.topDonators = list;\n    if (!document.getElementById('home-top-donators')) return;\n    if (!list.length) {\n      box.innerHTML = `<div class=\"z-lb-empty\">${esc(t('donators_empty'))}</div>`;\n      return;\n    }\n    const preview = list.slice(0, 5);\n    const moreBtn = list.length > 5\n      ? `<button type=\"button\" class=\"z-lb-foot-btn\" onclick=\"openLeaderboardModal()\">${ICO.trophy(14)} ${esc(t('donators_all'))} (${list.length}) ›</button>`\n      : `<button type=\"button\" class=\"z-lb-foot-btn\" onclick=\"openLeaderboardModal()\">${ICO.trophy(14)} ${esc(t('donators_all'))} ›</button>`;\n    box.innerHTML = `<div class=\"z-lb-list\">${preview.map(donatorRowHtml).join('')}</div>${moreBtn}`;\n  } catch {\n    box.innerHTML = `<div class=\"z-lb-empty\">${esc(t('donators_empty'))}</div>`;\n  }\n}\n\nasync function loadHomeReviews() {\n  const box = document.getElementById('home-reviews');\n  if (!box) return;\n  try {\n    const res = await api('/reviews?limit=10');\n    const list = Array.isArray(res?.reviews) ? res.reviews : [];\n    state.reviews = list;\n    if (!document.getElementById('home-reviews')) return;\n    const writeBtn = `<div class=\"z-rev-cta-row\"><button type=\"button\" class=\"z-lb-foot-btn\" style=\"margin-top:0\" onclick=\"openReviewModal()\">${ICO.edit(14)} ${esc(t('review_leave_btn'))}</button></div>`;\n    if (!list.length) {\n      box.innerHTML = `<div class=\"z-lb-empty\">${esc(t('reviews_empty'))}</div>${writeBtn}`;\n      return;\n    }\n    box.innerHTML = `<div class=\"z-rev-list\">${list.slice(0, 6).map(reviewItemHtml).join('')}</div>${writeBtn}`;\n    box.querySelectorAll('[data-del-review]').forEach((btn) => {\n      btn.addEventListener('click', async () => {\n        const rid = btn.dataset.delReview;\n        try {\n          await api(`/admin/reviews/${encodeURIComponent(rid)}`, { method: 'DELETE' });\n          toast(t('review_deleted'));\n          loadHomeReviews();\n        } catch (e) { toast(e.message); }\n      });\n    });\n  } catch {\n    box.innerHTML = `<div class=\"z-lb-empty\">${esc(t('reviews_empty'))}</div>`;\n  }\n}\n\nasync function openLeaderboardModal() {\n  openModal(`\n    <div style=\"display:flex;align-items:center;gap:11px;margin-bottom:14px\">\n      <span class=\"ico-box\" style=\"background:rgba(250,204,21,.16);color:#facc15;border-color:rgba(250,204,21,.35)\">${ICO.trophy(20)}</span>\n      <div>\n        <div class=\"product-title\" style=\"font-size:18px\">${esc(t('donators_modal_title'))}</div>\n        <div class=\"product-sub\">1 — 100</div>\n      </div>\n    </div>\n    <div id=\"lb-modal-body\" class=\"z-lb-modal-list\"><div class=\"z-lb-empty\">${esc(t('loading'))}</div></div>\n  `);\n  try {\n    const res = await api('/top-donators?limit=100');\n    const list = Array.isArray(res?.donators) ? res.donators : [];\n    const body = document.getElementById('lb-modal-body');\n    if (!body) return;\n    if (!list.length) {\n      body.innerHTML = `<div class=\"z-lb-empty\">${esc(t('donators_empty'))}</div>`;\n      return;\n    }\n    body.innerHTML = list.map(donatorRowHtml).join('');\n  } catch (e) {\n    const body = document.getElementById('lb-modal-body');\n    if (body) body.innerHTML = `<div class=\"z-lb-empty\">${esc(e.message)}</div>`;\n  }\n}\n\nasync function openReviewModal(orderId = '') {\n  openModal(`\n    <div style=\"display:flex;align-items:center;gap:11px;margin-bottom:10px\">\n      <span class=\"ico-box cyan\">${ICO.star(20)}</span>\n      <div>\n        <div class=\"product-title\" style=\"font-size:18px\">${esc(t('review_modal_title'))}</div>\n        <div class=\"product-sub\">${esc(t('reviews_title'))}</div>\n      </div>\n    </div>\n    <div id=\"rev-modal-body\"><div class=\"z-lb-empty\">${esc(t('loading'))}</div></div>\n  `);\n\n  let elig;\n  try {\n    const q = orderId ? `?order_id=${encodeURIComponent(orderId)}` : '';\n    elig = await api(`/reviews/eligibility${q}`);\n  } catch (e) {\n    const box = document.getElementById('rev-modal-body');\n    if (box) box.innerHTML = `<div class=\"z-lb-empty\">${esc(e.message)}</div>`;\n    return;\n  }\n\n  const box = document.getElementById('rev-modal-body');\n  if (!box) return;\n\n  if (!elig || !elig.can_review) {\n    box.innerHTML = `\n      <div style=\"text-align:center;padding:12px 6px\">\n        <div class=\"empty-icon\" style=\"margin:0 auto 10px\">${ICO.lock(24)}</div>\n        <div style=\"font-weight:700;font-size:14.5px;color:#f5f6ff;margin-bottom:6px\">${esc(t('review_locked_title'))}</div>\n        <div style=\"font-size:12.5px;color:#a0a8cc;line-height:1.45\">${esc(elig?.error || t('review_only_hint'))}</div>\n        <button type=\"button\" class=\"btn btn-primary\" style=\"margin-top:16px\" onclick=\"closeModal();setRoute('catalog')\">${esc(t('review_go_shop'))}</button>\n      </div>\n    `;\n    return;\n  }\n\n  const boundOrderId = elig.order_id || orderId || '';\n  let selectedRating = 5;\n  box.innerHTML = `\n    <div class=\"z-star-picker\" id=\"rev-star-picker\">\n      ${[1, 2, 3, 4, 5].map((n) => `<button type=\"button\" class=\"z-star-btn active\" data-star=\"${n}\" aria-label=\"${n}\">${ICO.starFill(20)}</button>`).join('')}\n    </div>\n    <textarea id=\"rev-text\" class=\"z-rev-textarea\" maxlength=\"500\" placeholder=\"${esc(t('review_ph'))}\"></textarea>\n    <button type=\"button\" class=\"btn btn-primary\" id=\"rev-submit\" style=\"margin-top:12px\">${esc(t('review_send'))}</button>\n  `;\n  const picker = document.getElementById('rev-star-picker');\n  const paintStars = () => {\n    picker?.querySelectorAll('[data-star]').forEach((b) => {\n      b.classList.toggle('active', Number(b.dataset.star) <= selectedRating);\n    });\n  };\n  picker?.querySelectorAll('[data-star]').forEach((b) => {\n    b.addEventListener('click', () => {\n      selectedRating = Number(b.dataset.star) || 5;\n      paintStars();\n    });\n  });\n  const submitBtn = document.getElementById('rev-submit');\n  submitBtn?.addEventListener('click', async () => {\n    const txt = (document.getElementById('rev-text')?.value || '').trim();\n    if (txt.length < 2) {\n      toast(t('review_need_text'));\n      return;\n    }\n    submitBtn.disabled = true;\n    try {\n      await api('/reviews', {\n        method: 'POST',\n        body: JSON.stringify({ rating: selectedRating, text: txt, order_id: boundOrderId || undefined }),\n      });\n      closeModal();\n      toast(t('review_sent'));\n      loadHomeReviews();\n    } catch (e) {\n      toast(e.message);\n      submitBtn.disabled = false;\n    }\n  });\n}\n\nfunction catIcon(slug) {\n  if (slug === 'top-ups') return ICO.bolt(14);\n  if (slug === 'gift-cards') return ICO.gift(14);\n  return ICO.grid(14);\n}\n\nfunction brandCard(b) {\n  const countWord = b.product_count > 1 ? t('product_many') : t('product_one');\n  return `<button type=\"button\" class=\"brand-card\" data-slug=\"${esc(b.slug)}\">\n    <div class=\"brand-logo\">${b.logo_url ? `<img src=\"${esc(b.logo_url)}\" alt=\"${esc(b.name)}\" loading=\"lazy\" onerror=\"this.style.display='none'\">` : ICO.gamepad(32)}</div>\n    <div class=\"brand-scrim\" aria-hidden=\"true\"></div>\n    <span class=\"brand-cat-badge\">${esc(catLabel(b.category_slug))}</span>\n    <div class=\"brand-info\">\n      <div class=\"brand-text\">\n        <div class=\"brand-name\">${esc(b.name)}</div>\n        <div class=\"brand-meta\">${b.product_count} ${esc(countWord)}${b.region ? ' · ' + esc(b.region) : ''}</div>\n      </div>\n      <span class=\"z-game-arrow\" aria-hidden=\"true\">›</span>\n    </div>\n  </button>`;\n}\n\n// ---------- Catalog (Do'kon) ----------\nasync function renderCatalog(v) {\n  if (!state.catalog) {\n    try { state.catalog = await api('/catalog'); }\n    catch (e) { v.innerHTML = `<div class=\"empty\"><div class=\"empty-icon warn\">${ICO.alert(24)}</div><p>${esc(e.message)}</p></div>`; return; }\n  }\n  const cats = state.catalog.categories || [];\n  const totalCount = (state.catalog.brands || []).length;\n  v.innerHTML = `\n    <div class=\"cat-head\">\n      <div class=\"cat-head-left\">\n        <span class=\"ico-box\">${ICO.gamepad(18)}</span>\n        <div>\n          <div class=\"cat-head-title\">${esc(t('shop_title'))}</div>\n          <div class=\"cat-head-sub\">${esc(t('shop_sub'))}</div>\n        </div>\n      </div>\n      <span class=\"cat-count-pill\" id=\"catalog-count\">${totalCount} ${esc(t('shop_brands'))}</span>\n    </div>\n    <div class=\"searchbar\">\n      <span class=\"searchbar-ico\">${ICO.search(18)}</span>\n      <input id=\"search\" type=\"search\" placeholder=\"${esc(t('search_ph'))}\" autocomplete=\"off\" />\n      <button type=\"button\" class=\"searchbar-clear\" id=\"search-clear\" hidden aria-label=\"Clear\">×</button>\n    </div>\n    <div class=\"cat-row\" id=\"cat-row\">\n      <button type=\"button\" class=\"cat-chip active\" data-cat=\"\">${ICO.grid(14)}<span>${esc(t('cat_all'))}</span></button>\n      ${cats.map(c => `<button type=\"button\" class=\"cat-chip\" data-cat=\"${esc(c)}\">${catIcon(c)}<span>${esc(catLabel(c))}</span></button>`).join('')}\n    </div>\n    <div class=\"brand-grid\" id=\"catalog-grid\" style=\"margin-top:14px\"></div>\n    <div id=\"catalog-empty\" class=\"empty\" hidden><div class=\"empty-icon\">${ICO.search(26)}</div><p>${esc(t('no_results'))}</p></div>\n  `;\n  const grid = document.getElementById('catalog-grid');\n  const countEl = document.getElementById('catalog-count');\n  const searchEl = document.getElementById('search');\n  const clearBtn = document.getElementById('search-clear');\n  function draw(list) {\n    if (countEl) countEl.textContent = `${list.length} ${t('shop_brands')}`;\n    if (!list.length) { grid.innerHTML = ''; document.getElementById('catalog-empty').hidden = false; return; }\n    document.getElementById('catalog-empty').hidden = true;\n    grid.innerHTML = list.map(brandCard).join('');\n    grid.querySelectorAll('.brand-card').forEach(el => el.addEventListener('click', () => openBrand(el.dataset.slug)));\n  }\n  draw(state.catalog.brands || []);\n  let currentCat = '';\n  function filter() {\n    const q = (searchEl?.value || '').toLowerCase().trim();\n    if (clearBtn) clearBtn.hidden = !q;\n    let list = state.catalog.brands || [];\n    if (currentCat) list = list.filter(b => b.category_slug === currentCat);\n    if (q) list = list.filter(b => `${b.name || ''} ${b.slug || ''} ${b.category_name || ''}`.toLowerCase().includes(q));\n    draw(list);\n  }\n  searchEl?.addEventListener('input', filter);\n  clearBtn?.addEventListener('click', () => {\n    if (searchEl) searchEl.value = '';\n    filter();\n    searchEl?.focus();\n  });\n  document.getElementById('cat-row')?.addEventListener('click', (e) => {\n    const chip = e.target.closest('.cat-chip');\n    if (!chip) return;\n    currentCat = chip.dataset.cat;\n    document.querySelectorAll('#cat-row .cat-chip').forEach(x => x.classList.remove('active'));\n    chip.classList.add('active');\n    filter();\n  });\n}\n\n// ---------- Brand detail (Full-bleed banner + filter pills + 2-col packages) ----------\nfunction shortProductPill(name) {\n  const n = String(name || '').trim();\n  const map = {\n    'алмазы': 'Diamonds',\n    'подписка': 'Subscription',\n    'наборы': 'Packs',\n    'пополнение кошелька steam': 'Steam Wallet',\n  };\n  return map[n.toLowerCase()] || n;\n}\n\nfunction skuDisplayPricing(brand, s) {\n  const steamMode = !!(brand.is_steam || isSteamSlug(brand.slug));\n  const hasPrice = !!s.has_override || !!s.auto_priced || (steamMode && (Number(s.unit_price_usd) > 0 || Number(s.price_usd) > 0));\n  if (!hasPrice) return { hasPrice: false, origUzs: 0, finalUzs: 0, label: t('price_not_set'), sub: '' };\n\n  if (steamMode && !s.has_override) {\n    if (s.kind === 'fixed') {\n      const origUzs = calcSteamUzs(Number(s.price_usd));\n      const d = applyPromoDiscount(origUzs);\n      return { hasPrice: true, origUzs: d.orig, finalUzs: d.final, disc: d.discount, label: fmtUzs(d.final), sub: '' };\n    }\n    const sampleUsd = s.kind === 'amount' ? Math.max(1, Number(s.min_amount_usd) || 1) : 1;\n    const baseUsd = Number(s.unit_price_usd) * sampleUsd;\n    const origUzs = calcSteamUzs(baseUsd);\n    const d = applyPromoDiscount(origUzs);\n    const unitLabel = s.kind === 'amount' ? `1$ dan · ${fmtUzs(d.final)}` : `${fmtUzs(d.final)}${t('unit_suffix')}`;\n    return {\n      hasPrice: true,\n      origUzs: d.orig,\n      finalUzs: d.final,\n      disc: d.discount,\n      label: unitLabel,\n      sub: s.kind === 'amount' ? `min $${s.min_amount_usd} – max $${s.max_amount_usd}` : '',\n    };\n  }\n\n  if (s.kind === 'fixed') {\n    const origUzs = Math.round(Number(s.price_usd) * getRate());\n    const d = applyPromoDiscount(origUzs);\n    return { hasPrice: true, origUzs: d.orig, finalUzs: d.final, disc: d.discount, label: fmtUzs(d.final), sub: '' };\n  }\n  const baseUsd = Number(s.unit_price_usd) * (s.kind === 'unit' ? 1 : (Number(s.min_amount_usd) || 1));\n  const origUzs = Math.round(baseUsd * getRate());\n  const d = applyPromoDiscount(origUzs);\n  return {\n    hasPrice: true,\n    origUzs: d.orig,\n    finalUzs: d.final,\n    disc: d.discount,\n    label: s.kind === 'unit' ? `${fmtUzs(d.final)}${t('unit_suffix')}` : t('amount_kind'),\n    sub: s.kind === 'unit' ? `min ${s.min_qty} max ${s.max_qty}` : `min $${s.min_amount_usd} max $${s.max_amount_usd}`,\n  };\n}\n\nfunction renderActivePromoStrip() {\n  const p = getActivePromo();\n  if (!p) return '';\n  return `<div class=\"promo-strip\">\n    <div class=\"promo-strip-left\">\n      <span class=\"ico-inline\" style=\"color:#34d399;margin:0\">${ICO.tag(14)}</span>\n      <span class=\"promo-badge\">${esc(p.code)}</span>\n      <span>-${esc(p.discount_percent)}% ${esc(t('promo_off'))}</span>\n    </div>\n    <span class=\"promo-timer\" data-promo-exp=\"${esc(p.expires_at)}\">${esc(formatCountdown(p.expires_at))}</span>\n  </div>`;\n}\n\nfunction renderBrandPage(v, brand) {\n  const products = brand.products || [];\n  let idx = Number(state.brandProductIdx) || 0;\n  if (idx < 0 || idx >= products.length) idx = 0;\n  state.brandProductIdx = idx;\n\n  const activeProd = products[idx] || null;\n  const heroSrc = brand.hero_image_url || brand.logo_url || '';\n  const steamMode = !!(brand.is_steam || isSteamSlug(brand.slug));\n\n  const pillsHtml = products.length > 1\n    ? `<div class=\"bp-pills\">${products.map((p, i) => `\n        <button type=\"button\" class=\"bp-pill ${i === idx ? 'active' : ''}\" data-pidx=\"${i}\">\n          <span class=\"bp-pill-dot\" aria-hidden=\"true\"></span>\n          <span>${esc(shortProductPill(p.name))}</span>\n        </button>`).join('')}</div>`\n    : '';\n\n  const skus = activeProd?.skus || [];\n  const cardsHtml = skus.map((s, si) => {\n    const info = skuDisplayPricing(brand, s);\n    const thumb = s.image_url || brand.logo_url || '';\n    const isWide = skus.length === 1 || (steamMode && s.kind === 'amount');\n    return `<button type=\"button\" class=\"pkg-card ${isWide ? 'full' : ''}\" data-si=\"${si}\">\n      ${info.disc ? `<span class=\"pkg-disc-badge\">-${esc(info.disc)}%</span>` : ''}\n      <span class=\"pkg-thumb\">${thumb ? `<img src=\"${esc(thumb)}\" alt=\"\" loading=\"lazy\" onerror=\"this.remove()\">` : ICO.gamepad(22)}</span>\n      <span class=\"pkg-info\">\n        <span class=\"pkg-name\">${esc(s.name)}</span>\n        <span class=\"pkg-price\">${esc(info.label)}</span>\n        ${info.disc && info.origUzs > info.finalUzs ? `<span class=\"pkg-old-price\">${esc(fmtUzs(info.origUzs))}</span>` : ''}\n        ${info.sub ? `<span class=\"pkg-meta\">${esc(info.sub)}</span>` : ''}\n      </span>\n    </button>`;\n  }).join('');\n\n  v.innerHTML = `\n    <div class=\"brand-page\">\n      <div class=\"bp-hero\">\n        ${heroSrc ? `<img class=\"bp-hero-img\" src=\"${esc(heroSrc)}\" alt=\"\" onerror=\"this.remove()\">` : ''}\n        <div class=\"bp-hero-scrim\" aria-hidden=\"true\"></div>\n        <button type=\"button\" class=\"bp-back\" id=\"bp-back-btn\" aria-label=\"Back\">${ICO.chevronLeft(20)}</button>\n        <div class=\"bp-hero-info\">\n          <div style=\"min-width:0\">\n            <div class=\"bp-title\">${esc(brand.name)}${brand.region ? ` <span style=\"opacity:.75;font-size:17px\">(${esc(brand.region)})</span>` : ''}</div>\n            <div class=\"bp-sub\">${esc(catLabel(brand.category_slug))}${steamMode ? ` · 1$ = ${fmtUzs(getRate())}` : ''}</div>\n          </div>\n        </div>\n      </div>\n      <div class=\"bp-body\">\n        ${renderActivePromoStrip()}\n        ${pillsHtml}\n        <div class=\"bp-section-head\">\n          <div class=\"bp-section-title\">${esc(t('select_pack'))}</div>\n          <span class=\"bp-section-count\">${skus.length} ${esc(t('product_many'))}</span>\n        </div>\n        ${skus.length\n          ? `<div class=\"pkg-grid\">${cardsHtml}</div>`\n          : `<div class=\"empty\"><div class=\"empty-icon\">${ICO.pkg(24)}</div><p>${esc(t('no_products'))}</p></div>`}\n      </div>\n    </div>\n  `;\n\n  v.querySelector('#bp-back-btn')?.addEventListener('click', () => {\n    const backTo = state.prevRoute && state.prevRoute !== 'brand' ? state.prevRoute : 'home';\n    setRoute(backTo);\n  });\n\n  v.querySelectorAll('.bp-pill').forEach(btn => {\n    btn.addEventListener('click', () => {\n      state.brandProductIdx = Number(btn.dataset.pidx) || 0;\n      renderBrandPage(v, brand);\n    });\n  });\n\n  v.querySelectorAll('.pkg-card').forEach(btn => {\n    btn.addEventListener('click', () => {\n      const si = Number(btn.dataset.si);\n      const sku = skus[si];\n      if (sku && activeProd) openOrder(brand, activeProd, sku);\n    });\n  });\n}\n\nasync function openBrand(slug) {\n  closeModal();\n  if (state.route !== 'brand') state.prevRoute = state.route;\n  state.route = 'brand';\n  state.brandProductIdx = 0;\n  document.querySelectorAll('.navbtn').forEach(b => b.classList.toggle('active', b.dataset.route === 'catalog'));\n  const v = document.getElementById('view');\n  v.innerHTML = '<div class=\"spinner\"></div>';\n  window.scrollTo({ top: 0, behavior: 'instant' });\n  try {\n    const brand = await api('/brand/' + encodeURIComponent(slug));\n    if (brand.pricing && brand.pricing.usd_rate) state.pricing = brand.pricing;\n    state.currentBrand = brand;\n    renderBrandPage(v, brand);\n  } catch (e) {\n    v.innerHTML = `<div class=\"empty\"><div class=\"empty-icon warn\">${ICO.alert(24)}</div><p>${esc(e.message)}</p><button class=\"btn btn-secondary\" style=\"margin-top:14px;width:auto;padding:10px 20px\" onclick=\"setRoute('catalog')\">${esc(t('nav_catalog'))}</button></div>`;\n  }\n}\n\n// ---------- Order flow ----------\nfunction localizedObj(obj) {\n  if (!obj) return '';\n  return obj[state.lang] || obj.uz || obj.ru || obj.en || '';\n}\n\nfunction openOrder(brand, product, sku) {\n  const steamMode = !!(brand.is_steam || isSteamSlug(brand.slug));\n  const fields = product.required_fields || [];\n  const fieldsHtml = fields.map(f => {\n    const isSteamLogin = steamMode && /steam|login|user/i.test(f.key);\n    const ph = isSteamLogin ? t('steam_login_ph') : localizedObj(f.placeholder);\n    const label = isSteamLogin ? t('steam_login_label') : (localizedObj(f.label) || f.key);\n    return `<div class=\"field\">\n      <label>${esc(label)}${f.required ? ' *' : ''}</label>\n      <input name=\"${esc(f.key)}\" placeholder=\"${esc(ph)}\" ${f.pattern ? `pattern=\"${esc(f.pattern)}\"` : ''} ${f.required ? 'required' : ''} />\n    </div>`;\n  }).join('');\n\n  let amountField = '';\n  const steamQuick = [1, 5, 10, 20, 50, 100];\n  if (sku.kind === 'unit') {\n    const minQ = sku.min_qty || 1;\n    amountField = `<div class=\"field\"><label>${esc(t('qty_label'))} (${minQ}–${sku.max_qty || 100000})</label><input name=\"quantity\" type=\"number\" min=\"${minQ}\" max=\"${sku.max_qty || 100000}\" value=\"${minQ}\" required /></div>`;\n  } else if (sku.kind === 'amount') {\n    const minA = Number(sku.min_amount_usd) || 1;\n    const maxA = Number(sku.max_amount_usd) || 500;\n    const quickHtml = steamMode\n      ? `<div class=\"steam-quick-row\">${steamQuick.filter(x => x >= minA && x <= maxA).map(x => `<button type=\"button\" class=\"steam-chip ${x === minA ? 'active' : ''}\" data-amt=\"${x}\">$${x}</button>`).join('')}</div>`\n      : '';\n    amountField = `<div class=\"field\"><label>${esc(t('amount_label'))}, ${minA}–${maxA})</label><input name=\"amount_usd\" type=\"number\" step=\"0.01\" min=\"${minA}\" max=\"${maxA}\" value=\"${minA}\" required />${quickHtml}</div>`;\n  }\n\n  const hasPrice = !!sku.has_override || !!sku.auto_priced || (steamMode && (Number(sku.unit_price_usd) > 0 || Number(sku.price_usd) > 0));\n  const round2 = (v) => {\n    const n = Number(v);\n    return Number.isFinite(n) ? Number((Math.round((n + Number.EPSILON) * 100) / 100).toFixed(2)) : undefined;\n  };\n  const computeCurrentUzs = (root) => {\n    if (!hasPrice) return { orig: 0, final: 0, discount: 0, promo: null, baseUsd: 0 };\n    let baseUsd = 0;\n    const qEl = root?.querySelector('input[name=\"quantity\"]');\n    const aEl = root?.querySelector('input[name=\"amount_usd\"]');\n    if (sku.kind === 'unit') {\n      baseUsd = Number(sku.unit_price_usd) * (Number(qEl?.value) || Number(sku.min_qty) || 1);\n    } else if (sku.kind === 'amount') {\n      baseUsd = Number(sku.unit_price_usd) * (Number(aEl?.value) || Number(sku.min_amount_usd) || 1);\n    } else {\n      baseUsd = Number(sku.price_usd);\n    }\n    const retailOrig = (steamMode && !sku.has_override) ? calcSteamUzs(baseUsd) : Math.round(baseUsd * getRate());\n    return { ...applyPromoDiscount(retailOrig), baseUsd };\n  };\n\n  const initialPrice = computeCurrentUzs(null);\n  const activePromo = getActivePromo();\n\n  openModal(`\n    <div style=\"display:flex;align-items:center;gap:11px;margin-bottom:12px\">\n      ${(sku.image_url || brand.logo_url) ? `<span class=\"pkg-thumb\" style=\"width:46px;height:46px\"><img src=\"${esc(sku.image_url || brand.logo_url)}\" alt=\"\" onerror=\"this.remove()\"></span>` : `<span class=\"ico-box\">${ICO.gamepad(20)}</span>`}\n      <div style=\"min-width:0\">\n        <div class=\"product-title\" style=\"font-size:17px\">${esc(sku.name)}</div>\n        <div class=\"product-sub\">${esc(brand.name)} · ${esc(product.name)}</div>\n      </div>\n    </div>\n    <div class=\"order-price-box\" id=\"order-price-box\">\n      <div class=\"order-price-label\">${esc(t('total_to_pay'))}</div>\n      <div class=\"order-price-row\">\n        <span class=\"order-price-new\" id=\"order-price-new\">${esc(hasPrice ? fmtUzs(initialPrice.final) : t('price_not_set'))}</span>\n        <span class=\"order-price-old\" id=\"order-price-old\" ${initialPrice.discount ? '' : 'hidden'}>${esc(fmtUzs(initialPrice.orig))}</span>\n        <span class=\"pkg-disc-badge\" id=\"order-disc-badge\" style=\"position:static\" ${initialPrice.discount ? '' : 'hidden'}>-${esc(initialPrice.discount)}%</span>\n      </div>\n      ${steamMode && !sku.has_override ? `<div class=\"order-price-note\">${esc(t('steam_profit_note'))} (1$ = ${esc(fmtUzs(getRate()))})</div>` : ''}\n    </div>\n    ${fieldsHtml}\n    ${amountField}\n    <div class=\"field\">\n      <label>${esc(t('promo_title'))}</label>\n      <div class=\"promo-inline-row\">\n        <input id=\"order-promo-input\" placeholder=\"${esc(t('promo_ph'))}\" value=\"${esc(activePromo ? activePromo.code : '')}\" />\n        <button type=\"button\" class=\"btn btn-secondary\" id=\"order-promo-btn\" style=\"width:auto;padding:0 16px;white-space:nowrap\">${esc(activePromo ? t('promo_remove') : t('promo_apply'))}</button>\n      </div>\n      <div id=\"order-promo-status\" style=\"margin-top:6px;font-size:11.5px;color:var(--good)\">\n        ${activePromo ? `${esc(activePromo.code)} · -${esc(activePromo.discount_percent)}% · <span data-promo-exp=\"${esc(activePromo.expires_at)}\">${esc(formatCountdown(activePromo.expires_at))}</span>` : ''}\n      </div>\n    </div>\n    <div id=\"validate-box\"></div>\n    <div style=\"display:flex;gap:10px;margin-top:6px\">\n      ${fields.length ? `<button class=\"btn btn-secondary\" id=\"btn-validate\">${esc(t('check_id'))}</button>` : ''}\n      <button class=\"btn btn-primary\" id=\"btn-order\" ${hasPrice ? '' : 'disabled'}>${esc(hasPrice ? t('order_now') : t('price_not_set'))}</button>\n    </div>\n  `);\n\n  const modalBody = document.getElementById('modal-body');\n  const updatePriceUI = () => {\n    const calc = computeCurrentUzs(modalBody);\n    const newEl = modalBody.querySelector('#order-price-new');\n    const oldEl = modalBody.querySelector('#order-price-old');\n    const badgeEl = modalBody.querySelector('#order-disc-badge');\n    if (newEl) newEl.textContent = hasPrice ? fmtUzs(calc.final) : t('price_not_set');\n    if (oldEl) { oldEl.textContent = fmtUzs(calc.orig); oldEl.hidden = !calc.discount; }\n    if (badgeEl) { badgeEl.textContent = `-${calc.discount}%`; badgeEl.hidden = !calc.discount; }\n  };\n\n  modalBody.querySelector('input[name=\"quantity\"]')?.addEventListener('input', updatePriceUI);\n  const amtInput = modalBody.querySelector('input[name=\"amount_usd\"]');\n  amtInput?.addEventListener('input', () => {\n    const val = Number(amtInput.value);\n    modalBody.querySelectorAll('.steam-chip').forEach(ch => ch.classList.toggle('active', Number(ch.dataset.amt) === val));\n    updatePriceUI();\n  });\n  modalBody.querySelectorAll('.steam-chip').forEach(ch => {\n    ch.addEventListener('click', () => {\n      if (amtInput) {\n        amtInput.value = ch.dataset.amt;\n        modalBody.querySelectorAll('.steam-chip').forEach(x => x.classList.toggle('active', x === ch));\n        updatePriceUI();\n      }\n    });\n  });\n\n  const promoBtn = modalBody.querySelector('#order-promo-btn');\n  const promoInput = modalBody.querySelector('#order-promo-input');\n  const promoStatus = modalBody.querySelector('#order-promo-status');\n  promoBtn?.addEventListener('click', async () => {\n    if (getActivePromo() && promoBtn.dataset.mode !== 'apply') {\n      clearPromo(false);\n      if (promoInput) promoInput.value = '';\n      if (promoStatus) promoStatus.textContent = '';\n      promoBtn.textContent = t('promo_apply');\n      promoBtn.dataset.mode = 'apply';\n      updatePriceUI();\n      toast(t('promo_removed_toast'));\n      return;\n    }\n    const code = (promoInput?.value || '').trim();\n    if (!code) { toast(t('promo_ph')); return; }\n    promoBtn.disabled = true;\n    try {\n      const saved = await validateAndSavePromo(code);\n      if (promoStatus) {\n        promoStatus.style.color = 'var(--good)';\n        promoStatus.innerHTML = `${esc(saved.code)} · -${esc(saved.discount_percent)}% · <span data-promo-exp=\"${esc(saved.expires_at)}\">${esc(formatCountdown(saved.expires_at))}</span>`;\n      }\n      promoBtn.textContent = t('promo_remove');\n      promoBtn.dataset.mode = 'remove';\n      updatePriceUI();\n    } catch (err) {\n      clearPromo(false);\n      if (promoStatus) { promoStatus.style.color = 'var(--bad)'; promoStatus.textContent = err.message; }\n      updatePriceUI();\n      toast(err.message);\n    } finally {\n      promoBtn.disabled = false;\n    }\n  });\n  promoInput?.addEventListener('input', () => {\n    const ap = getActivePromo();\n    const typed = promoInput.value.trim().toUpperCase();\n    if (promoBtn) {\n      const isSame = ap && typed === ap.code;\n      promoBtn.textContent = isSame ? t('promo_remove') : t('promo_apply');\n      promoBtn.dataset.mode = isSame ? 'remove' : 'apply';\n    }\n  });\n\n  const btnValidate = modalBody.querySelector('#btn-validate');\n  if (btnValidate) {\n    btnValidate.addEventListener('click', async () => {\n      const fd = collectFields(modalBody, fields);\n      const hasUsername = fields.find(f => f.key === 'username');\n      const hasPlayerId = fields.find(f => f.key === 'player_id');\n      const hasSteamLogin = fields.find(f => f.key === 'steam_login');\n      const targetId = fd.player_id || fd.steam_login || fd.account_id || fd.user_id || fd.login || fd.uid || '';\n      if (hasUsername && !fd.username) { toast(t('enter_username')); return; }\n      if (hasSteamLogin && !fd.steam_login) { toast(t('steam_login_ph')); return; }\n      if (hasPlayerId && !fd.player_id) { toast(t('enter_player_id')); return; }\n      if (!hasUsername && !targetId) { toast(t('enter_player_id')); return; }\n      btnValidate.disabled = true; btnValidate.textContent = t('checking');\n      try {\n        const valPayload = { brand: brand.slug, ...fd };\n        if (!valPayload.player_id && targetId) valPayload.player_id = targetId;\n        const r = await api('/validate', { method: 'POST', body: JSON.stringify(valPayload) });\n        const box = document.getElementById('validate-box');\n        if (r.status === 'valid') {\n          const displayName = (r.name || fd.username || fd.player_id || fd.steam_login || t('val_valid')).toString().trim();\n          const metaParts = [];\n          if (fd.username) metaParts.push(`@${String(fd.username).replace(/^@+/, '')}`);\n          if (fd.steam_login) metaParts.push(`Steam: ${fd.steam_login}`);\n          if (fd.player_id) metaParts.push(`${t('val_id_label')}: ${fd.player_id}`);\n          if (fd.server_id) metaParts.push(`${t('val_server_label')}: ${fd.server_id}`);\n          if (r.matched_region) metaParts.push(`${t('val_region_label')}: ${String(r.matched_region).toUpperCase()}`);\n          else if (r.from_other_region && r.matched_brand_name) metaParts.push(String(r.matched_brand_name));\n          if (r.extra && !metaParts.includes(String(r.extra))) metaParts.push(String(r.extra));\n          const metaText = metaParts.join(' · ') || brand.name;\n          const kickerText = r.from_other_region ? `${t('val_other_region')} (${r.matched_brand_name || r.matched_region || r.matched_brand})` : t('val_verified_label');\n          const switchBtn = (r.from_other_region && r.matched_brand)\n            ? `<button type=\"button\" class=\"btn btn-secondary\" style=\"margin-top:8px;padding:8px 12px;font-size:12px\" onclick=\"closeModal();openBrand('${esc(r.matched_brand)}')\">${esc(t('val_switch_region'))} →</button>`\n            : '';\n          box.innerHTML = `\n            <div class=\"val-card\" role=\"status\" aria-live=\"polite\" style=\"flex-wrap:wrap\">\n              <div class=\"val-avatar-wrap\" aria-hidden=\"true\">\n                <div class=\"val-avatar\">\n                  <svg width=\"24\" height=\"24\" viewBox=\"0 0 24 24\" fill=\"none\"><path d=\"M5.5 12.5L9.8 16.8L18.5 7.5\" stroke=\"currentColor\" stroke-width=\"3\" stroke-linecap=\"round\" stroke-linejoin=\"round\"/></svg>\n                </div>\n              </div>\n              <div class=\"val-info\">\n                <div class=\"val-kicker\"><span class=\"val-kicker-dot\"></span>${esc(kickerText)}</div>\n                <div class=\"val-name\">${esc(displayName)}</div>\n                <div class=\"val-meta\">${esc(metaText)}</div>\n                ${switchBtn}\n              </div>\n            </div>`;\n        } else if (r.status === 'invalid') {\n          const reason = r.reason ? ` (${esc(r.reason)})` : '';\n          const regNote = Array.isArray(r.searched_regions) && r.searched_regions.length > 1\n            ? `<div style=\"font-size:11px;opacity:.8;margin-top:2px\">${r.searched_regions.length} ${esc(t('val_checked_regions'))}</div>`\n            : '';\n          box.innerHTML = `\n            <div class=\"validate-result invalid\" role=\"alert\">\n              <div class=\"val-status-icon\" aria-hidden=\"true\">\n                <svg width=\"15\" height=\"15\" viewBox=\"0 0 20 20\" fill=\"none\"><path d=\"M6 6L14 14M14 6L6 14\" stroke=\"currentColor\" stroke-width=\"2.2\" stroke-linecap=\"round\"/></svg>\n              </div>\n              <div><b>${esc(t('val_invalid'))}</b>${reason}${regNote}</div>\n            </div>`;\n        } else {\n          const cls = r.status || 'error';\n          const msg = r.status === 'unsupported' ? t('val_unsupported') : t('val_error');\n          box.innerHTML = `<div class=\"validate-result ${esc(cls)}\">${esc(msg)}</div>`;\n        }\n        if (r.suggested_brands?.length && r.status !== 'valid') box.innerHTML += `<div class=\"validate-result error\">${esc(t('val_try'))} ${r.suggested_brands.map(esc).join(', ')}</div>`;\n      } catch (e) { toast(e.message); }\n      finally { btnValidate.disabled = false; btnValidate.textContent = t('check_id'); }\n    });\n  }\n\n  modalBody.querySelector('#btn-order').addEventListener('click', async () => {\n    const fd = collectFields(modalBody, fields);\n    for (const f of fields) {\n      if (f.required && !fd[f.key]) {\n        toast(`${t('enter_field')} ${localizedObj(f.label) || f.key}`);\n        return;\n      }\n    }\n    const ap = getActivePromo();\n    const expectedBase = sku.kind === 'fixed' ? sku.price_usd\n      : sku.kind === 'unit' ? Number(sku.unit_price_usd) * Number(modalBody.querySelector('input[name=\"quantity\"]')?.value || sku.min_qty || 1)\n      : Number(sku.unit_price_usd) * Number(modalBody.querySelector('input[name=\"amount_usd\"]')?.value || sku.min_amount_usd || 1);\n    const body = {\n      sku_id: sku.sku_id,\n      brand_slug: brand.slug,\n      product_name: product.name,\n      sku_name: sku.name,\n      expected_price: round2(expectedBase),\n      fulfillment_data: fd,\n      promo_code: ap ? ap.code : undefined,\n    };\n    const qInput = modalBody.querySelector('input[name=\"quantity\"]');\n    const aInput = modalBody.querySelector('input[name=\"amount_usd\"]');\n    if (qInput) body.quantity = Number(qInput.value);\n    if (aInput) body.amount_usd = round2(aInput.value);\n\n    const btn = modalBody.querySelector('#btn-order');\n    btn.disabled = true; btn.textContent = t('placing_order');\n    try {\n      const r = await api('/order', { method: 'POST', body: JSON.stringify(body) });\n      closeModal();\n      toast(t('order_placed_toast'));\n      state.orders = [];\n      if (state.route === 'orders') renderOrders(document.getElementById('view'));\n      const paidText = r.final_price_uzs ? fmtUzs(r.final_price_uzs) : money(r.price_usd);\n      openModal(`\n        <div style=\"text-align:center;padding:12px 0\">\n          <div class=\"order-success-ico\">${ICO.check(32)}</div>\n          <div class=\"product-title\" style=\"font-size:18px\">${esc(t('order_placed_title'))}</div>\n          <div class=\"product-sub\" style=\"margin:8px 0 14px\">${esc(t('status_label'))}: ${esc(r.status)} · ${esc(paidText)}${r.promo_code ? ` (${esc(r.promo_code)} -${esc(r.discount_percent)}%)` : ''}</div>\n          <div class=\"order-meta\">${esc(t('order_id_label'))}: ${esc(r.merchant_order_id)}</div>\n          ${['delivered', 'completed'].includes(String(r.status || '').toLowerCase())\n            ? `<div class=\"z-order-btn-row\">\n                <button class=\"btn btn-primary\" onclick=\"closeModal();setRoute('orders')\">${esc(t('view_orders'))}</button>\n                <button class=\"btn btn-ghost\" onclick=\"openReviewModal('${esc(r.merchant_order_id || '')}')\">${esc(t('review_leave_btn'))}</button>\n              </div>`\n            : `<div style=\"margin-top:8px;font-size:11.5px;color:#98a0c7\">${esc(t('review_only_hint'))}</div>\n               <button class=\"btn btn-primary\" style=\"margin-top:14px\" onclick=\"closeModal();setRoute('orders')\">${esc(t('view_orders'))}</button>`}\n        </div>\n      `);\n    } catch (e) {\n      if (/promokod|promo/i.test(e.message)) {\n        clearPromo(false);\n        updatePriceUI();\n      }\n      toast(e.message);\n    } finally {\n      btn.disabled = false; btn.textContent = t('order_now');\n    }\n  });\n}\n\n// ---------- Promocode Modal ----------\nfunction openPromoModal() {\n  const ap = getActivePromo();\n  openModal(`\n    <div style=\"display:flex;align-items:center;gap:11px;margin-bottom:14px\">\n      <span class=\"ico-box pink\">${ICO.gift(20)}</span>\n      <div>\n        <div class=\"product-title\" style=\"font-size:18px\">${esc(t('promo_title'))}</div>\n        <div class=\"product-sub\">${esc(t('promo_sub'))}</div>\n      </div>\n    </div>\n    ${ap ? `<div class=\"promo-strip\">\n      <div class=\"promo-strip-left\">\n        <span class=\"promo-badge\">${esc(ap.code)}</span>\n        <span>-${esc(ap.discount_percent)}% ${esc(t('promo_off'))}</span>\n      </div>\n      <span class=\"promo-timer\" data-promo-exp=\"${esc(ap.expires_at)}\">${esc(formatCountdown(ap.expires_at))}</span>\n    </div>` : ''}\n    <div class=\"field\">\n      <label>${esc(t('promo_code_label'))}</label>\n      <input id=\"pm-code\" placeholder=\"${esc(t('promo_ph'))}\" value=\"${esc(ap ? ap.code : '')}\" style=\"text-transform:uppercase;letter-spacing:.06em;font-weight:800\" />\n    </div>\n    <div style=\"display:flex;gap:8px\">\n      <button type=\"button\" class=\"btn btn-primary\" id=\"pm-apply\">${esc(t('promo_apply'))}</button>\n      ${ap ? `<button type=\"button\" class=\"btn btn-secondary\" id=\"pm-remove\" style=\"width:auto;padding:0 18px\">${esc(t('promo_remove'))}</button>` : ''}\n    </div>\n  `);\n  const modalBody = document.getElementById('modal-body');\n  modalBody.querySelector('#pm-apply')?.addEventListener('click', async () => {\n    const code = modalBody.querySelector('#pm-code')?.value || '';\n    const btn = modalBody.querySelector('#pm-apply');\n    btn.disabled = true;\n    try {\n      await validateAndSavePromo(code);\n      if (state.route === 'brand' && state.currentBrand) renderBrandPage(document.getElementById('view'), state.currentBrand);\n      if (state.route === 'profile') renderProfile(document.getElementById('view'));\n      closeModal();\n    } catch (e) {\n      toast(e.message);\n    } finally {\n      btn.disabled = false;\n    }\n  });\n  modalBody.querySelector('#pm-remove')?.addEventListener('click', () => {\n    clearPromo(false);\n    toast(t('promo_removed_toast'));\n    if (state.route === 'brand' && state.currentBrand) renderBrandPage(document.getElementById('view'), state.currentBrand);\n    if (state.route === 'profile') renderProfile(document.getElementById('view'));\n    closeModal();\n  });\n}\n\nfunction collectFields(root, fields) {\n  const fd = {};\n  fields.forEach(f => {\n    const el = root.querySelector(`[name=\"${f.key}\"]`);\n    if (el) fd[f.key] = el.value.trim();\n  });\n  return fd;\n}\n\n// ---------- Orders ----------\nasync function renderOrders(v) {\n  v.innerHTML = '<div class=\"spinner\"></div>';\n  try {\n    const rows = await api('/orders');\n    state.orders = rows;\n    if (!rows.length) {\n      v.innerHTML = `<div class=\"empty\"><div class=\"empty-icon\">${ICO.pkg(26)}</div><p>${t('no_orders')}</p></div>`;\n      return;\n    }\n    v.innerHTML = `\n      <div class=\"cat-head\" style=\"margin-bottom:12px\">\n        <div class=\"cat-head-left\">\n          <span class=\"ico-box cyan\">${ICO.receipt(18)}</span>\n          <div>\n            <div class=\"cat-head-title\">${esc(t('nav_orders'))}</div>\n            <div class=\"cat-head-sub\">${esc(t('act_orders_s'))}</div>\n          </div>\n        </div>\n        <span class=\"cat-count-pill\">${rows.length}</span>\n      </div>\n      ${rows.map(orderCard).join('')}\n    `;\n    v.querySelectorAll('.order-card').forEach(card => {\n      card.addEventListener('click', async () => {\n        const id = card.dataset.id;\n        try {\n          const r = await api('/order/' + encodeURIComponent(id));\n          showOrderDetail(r);\n        } catch (e) { toast(e.message); }\n      });\n    });\n  } catch (e) {\n    v.innerHTML = `<div class=\"empty\"><div class=\"empty-icon warn\">${ICO.alert(24)}</div><p>${esc(e.message)}</p><p style=\"font-size:11px;margin-top:8px\">${esc(t('open_from_tg'))}</p></div>`;\n  }\n}\n\nfunction orderCard(r) {\n  const status = r.status || 'paid';\n  const cls = status === 'delivered' ? 'status-delivered' : (status.includes('fail') ? 'status-failed' : 'status-paid');\n  const delivery = r.delivery || (r.delivery_json ? JSON.parse(r.delivery_json) : null);\n  let codeHtml = '';\n  if (delivery && delivery.code) codeHtml = `<div class=\"order-code\">${esc(t('code_label'))}: ${esc(delivery.code)}</div>`;\n  else if (delivery && delivery.url) codeHtml = `<div class=\"order-code\"><a href=\"${esc(delivery.url)}\" target=\"_blank\" style=\"color:var(--accent2)\">${esc(t('open_link'))}</a></div>`;\n  return `<div class=\"order-card\" data-id=\"${esc(r.merchant_order_id)}\">\n    <div class=\"order-head\">\n      <div class=\"order-title\">${esc(r.sku_name || r.sku_id)}</div>\n      <div class=\"order-status ${cls}\">${esc(status)}</div>\n    </div>\n    <div class=\"order-meta\">${esc(r.product_name || '')} · ${money(r.price_usd)} · ${new Date(r.created_at).toLocaleString()}</div>\n    ${r.failure_reason ? `<div class=\"order-meta\" style=\"color:var(--bad);margin-top:4px;display:flex;align-items:center;gap:5px\">${ICO.alert(13)}<span>${esc(r.failure_reason)}</span></div>` : ''}\n    ${codeHtml}\n  </div>`;\n}\n\nfunction showOrderDetail(r) {\n  const delivery = r.delivery;\n  let codeHtml = '';\n  if (delivery?.code) codeHtml = `<div class=\"order-code\">${esc(t('code_label'))}: ${esc(delivery.code)}</div>`;\n  else if (delivery?.url) codeHtml = `<div class=\"order-code\"><a href=\"${esc(delivery.url)}\" target=\"_blank\" style=\"color:var(--accent2)\">${esc(t('open_link'))}</a></div>`;\n  openModal(`\n    <div class=\"product-title\" style=\"font-size:18px;margin-bottom:8px\">${esc(r.sku_id)}</div>\n    <div class=\"order-meta\">${esc(t('status_label'))}: <b>${esc(r.status)}</b></div>\n    <div class=\"order-meta\">${esc(t('price_label'))}: ${money(r.price_usd)}</div>\n    <div class=\"order-meta\">${esc(t('created_label'))}: ${new Date(r.created_at).toLocaleString()}</div>\n    ${r.delivered_at ? `<div class=\"order-meta\">${esc(t('delivered_label'))}: ${new Date(r.delivered_at).toLocaleString()}</div>` : ''}\n    ${r.failure_reason ? `<div class=\"order-meta\" style=\"color:var(--bad)\">${esc(t('reason_label'))}: ${esc(r.failure_reason)}</div>` : ''}\n    ${codeHtml}\n    <button class=\"btn btn-secondary\" style=\"margin-top:14px\" onclick=\"closeModal()\">${esc(t('close'))}</button>\n  `);\n}\n\n// ---------- Admin ----------\nasync function renderAdmin(v) {\n  if (!state.isAdmin) {\n    v.innerHTML = `<div class=\"empty\"><div class=\"empty-icon\">${ICO.lock(26)}</div><p>${esc(t('admin_required'))}</p></div>`;\n    return;\n  }\n  v.innerHTML = '<div class=\"spinner\"></div>';\n  try {\n    const [stats, users, orders, products, promoRes, pricingRes] = await Promise.all([\n      api('/admin/stats'),\n      api('/admin/users'),\n      api('/admin/orders'),\n      api('/admin/products'),\n      api('/admin/promos').catch(() => ({ promos: [] })),\n      api('/admin/pricing').catch(() => state.pricing),\n    ]);\n    if (pricingRes?.usd_rate) state.pricing = pricingRes;\n    const promos = promoRes?.promos || [];\n    const byStatus = (stats.by_status || []).map(s => `${esc(s.status || 'unknown')}: ${s.c}`).join(' · ');\n    const steamEx1 = calcSteamUzs(1);\n    const steamEx100 = calcSteamUzs(100);\n    const promoListHtml = promos.map(p => {\n      const stCls = p.expired ? 'exp' : (p.active ? 'on' : 'off');\n      const stLbl = p.expired ? t('promo_status_exp') : (p.active ? t('promo_status_on') : t('promo_status_off'));\n      return `<div class=\"promo-item\">\n        <div class=\"promo-item-top\">\n          <span class=\"promo-item-code\">${esc(p.code)} <span style=\"color:#67e8f9\">-${esc(p.discount_percent)}%</span></span>\n          <span class=\"promo-status ${stCls}\">${esc(stLbl)}</span>\n        </div>\n        <div style=\"font-size:11px;color:var(--muted);display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap\">\n          <span>${ICO.clock(11)} ${p.expired ? esc(t('promo_status_exp')) : `<span data-promo-exp=\"${esc(p.expires_at)}\">${esc(formatCountdown(p.expires_at))}</span>`}</span>\n          <span>${esc(p.used_count || 0)} / ${p.max_uses > 0 ? esc(p.max_uses) : '∞'}</span>\n        </div>\n        <div class=\"promo-actions\">\n          <button type=\"button\" class=\"admin-btn admin-btn-secondary\" data-ptoggle=\"${esc(p.code)}\">${p.active ? t('promo_status_off') : t('promo_status_on')}</button>\n          <button type=\"button\" class=\"admin-btn admin-btn-secondary\" style=\"color:var(--bad)\" data-pdel=\"${esc(p.code)}\">${esc(t('promo_remove'))}</button>\n        </div>\n      </div>`;\n    }).join('') || `<div class=\"empty\" style=\"padding:14px\">${esc(t('promo_empty'))}</div>`;\n\n    v.innerHTML = `\n      <div class=\"admin-hero\" style=\"display:flex;align-items:center;gap:12px\">\n        <span class=\"ico-box\" style=\"width:44px;height:44px\">${ICO.shield(22)}</span>\n        <div>\n          <h2>${esc(t('admin_title'))}</h2>\n          <p>${esc(t('admin_sub'))}</p>\n        </div>\n      </div>\n      <div class=\"stat-grid\">\n        <div class=\"stat-card\"><div class=\"stat-label\" style=\"display:flex;align-items:center;gap:5px\">${ICO.users(13)}${esc(t('stat_users'))}</div><div class=\"stat-value\">${stats.users}</div></div>\n        <div class=\"stat-card\"><div class=\"stat-label\" style=\"display:flex;align-items:center;gap:5px\">${ICO.receipt(13)}${esc(t('stat_orders'))}</div><div class=\"stat-value\">${stats.orders}</div></div>\n        <div class=\"stat-card\"><div class=\"stat-label\" style=\"display:flex;align-items:center;gap:5px\">${ICO.dollar(13)}${esc(t('stat_revenue'))}</div><div class=\"stat-value\">${money(stats.revenue_usd)}</div></div>\n        <div class=\"stat-card\"><div class=\"stat-label\" style=\"display:flex;align-items:center;gap:5px\">${ICO.chart(13)}${esc(t('stat_status'))}</div><div class=\"stat-sub\">${byStatus || '—'}</div></div>\n      </div>\n      <div class=\"admin-card\">\n        <div class=\"admin-card-head\"><div class=\"admin-card-title\" style=\"display:flex;align-items:center;gap:7px\"><span class=\"ico-inline\">${ICO.gift(16)}</span>${esc(t('admin_promos'))}</div><span class=\"admin-badge\">${promos.length}</span></div>\n        <div class=\"field\"><label>${esc(t('promo_code_label'))}</label><input class=\"admin-input\" id=\"pr-code\" placeholder=\"ZENVORIA10\" style=\"text-transform:uppercase\" /></div>\n        <div style=\"display:grid;grid-template-columns:1fr 1fr;gap:8px\">\n          <div class=\"field\"><label>${esc(t('promo_disc_label'))}</label><input class=\"admin-input\" id=\"pr-disc\" type=\"number\" min=\"1\" max=\"90\" value=\"10\" /></div>\n          <div class=\"field\"><label>${esc(t('promo_max_label'))}</label><input class=\"admin-input\" id=\"pr-max\" type=\"number\" min=\"0\" value=\"0\" /></div>\n        </div>\n        <div class=\"field\">\n          <label>${esc(t('promo_dur_label'))}</label>\n          <div class=\"promo-preset-row\" id=\"pr-presets\">\n            <button type=\"button\" class=\"promo-preset\" data-min=\"15\">15 daq</button>\n            <button type=\"button\" class=\"promo-preset active\" data-min=\"60\">1 soat</button>\n            <button type=\"button\" class=\"promo-preset\" data-min=\"360\">6 soat</button>\n            <button type=\"button\" class=\"promo-preset\" data-min=\"1440\">1 kun</button>\n            <button type=\"button\" class=\"promo-preset\" data-min=\"4320\">3 kun</button>\n            <button type=\"button\" class=\"promo-preset\" data-min=\"10080\">7 kun</button>\n          </div>\n          <input class=\"admin-input\" id=\"pr-mins\" type=\"number\" min=\"1\" value=\"60\" placeholder=\"Daqiqa\" />\n        </div>\n        <button class=\"admin-btn admin-btn-primary\" id=\"pr-create-btn\" style=\"width:100%;margin-bottom:12px\">${esc(t('promo_create'))}</button>\n        <div class=\"admin-list\" id=\"pr-list\">${promoListHtml}</div>\n      </div>\n      <div class=\"admin-card\">\n        <div class=\"admin-card-head\"><div class=\"admin-card-title\" style=\"display:flex;align-items:center;gap:7px\"><span class=\"ico-inline\">${ICO.dollar(16)}</span>${esc(t('admin_pricing'))}</div><span class=\"admin-badge\">Steam</span></div>\n        <div class=\"field\"><label>1$ kursi (so'm)</label><input class=\"admin-input\" id=\"cfg-rate\" type=\"number\" min=\"1000\" value=\"${esc(state.pricing.usd_rate)}\" /></div>\n        <div style=\"display:grid;grid-template-columns:1fr 1fr;gap:8px\">\n          <div class=\"field\"><label>Steam foyda (%)</label><input class=\"admin-input\" id=\"cfg-pct\" type=\"number\" step=\"0.5\" min=\"0\" max=\"100\" value=\"${esc(state.pricing.steam_markup_percent)}\" /></div>\n          <div class=\"field\"><label>Minimal foyda (so'm)</label><input class=\"admin-input\" id=\"cfg-min\" type=\"number\" min=\"0\" value=\"${esc(state.pricing.steam_min_profit_uzs)}\" /></div>\n        </div>\n        <div id=\"cfg-preview\" style=\"font-size:11.5px;color:#cbd5f5;margin-bottom:10px\">$1 → ${esc(fmtUzs(steamEx1))} · $100 → ${esc(fmtUzs(steamEx100))}</div>\n        <button class=\"admin-btn admin-btn-primary\" id=\"cfg-save-btn\" style=\"width:100%\">${esc(t('save_settings'))}</button>\n      </div>\n      <div class=\"admin-card\">\n        <div class=\"admin-card-head\"><div class=\"admin-card-title\" style=\"display:flex;align-items:center;gap:7px\"><span class=\"ico-inline\">${ICO.wallet(16)}</span>${esc(t('admin_topup'))}</div><span class=\"admin-badge\">${esc(t('by_tg_id'))}</span></div>\n        <div class=\"field\"><label>Telegram ID</label><input class=\"admin-input\" id=\"bal-tid\" type=\"number\" placeholder=\"5494002744\" /></div>\n        <div class=\"field\"><label>${esc(t('amount_usd'))}</label><input class=\"admin-input\" id=\"bal-amt\" type=\"number\" step=\"0.01\" placeholder=\"10\" /></div>\n        <button class=\"admin-btn admin-btn-primary\" id=\"bal-btn\" style=\"width:100%\">${esc(t('add_balance'))}</button>\n      </div>\n      <div class=\"admin-card\">\n        <div class=\"admin-card-head\"><div class=\"admin-card-title\" style=\"display:flex;align-items:center;gap:7px\"><span class=\"ico-inline\">${ICO.tag(16)}</span>${esc(t('admin_prices'))}</div><span class=\"admin-badge\">${esc(t('editable'))}</span></div>\n        <div id=\"prod-list\" class=\"admin-list\"></div>\n      </div>\n      <div class=\"admin-card\">\n        <div class=\"admin-card-head\"><div class=\"admin-card-title\" style=\"display:flex;align-items:center;gap:7px\"><span class=\"ico-inline\">${ICO.users(16)}</span>${esc(t('recent_users'))}</div></div>\n        <div class=\"admin-list\">\n          ${(users || []).slice(0, 15).map(u => `<div class=\"admin-item\"><span>#${esc(u.telegram_id)} ${esc(u.first_name || '')}</span><span class=\"meta\">@${esc(u.username || '-')}</span></div>`).join('') || `<div class=\"empty\">${esc(t('no_users'))}</div>`}\n        </div>\n      </div>\n      <div class=\"admin-card\">\n        <div class=\"admin-card-head\"><div class=\"admin-card-title\" style=\"display:flex;align-items:center;gap:7px\"><span class=\"ico-inline\">${ICO.receipt(16)}</span>${esc(t('recent_orders'))}</div></div>\n        ${(orders || []).slice(0, 20).map(orderCard).join('') || `<div class=\"empty\"><p>${esc(t('no_orders_short'))}</p></div>`}\n      </div>\n    `;\n\n    // Promo presets & create/toggle/delete handlers\n    v.querySelectorAll('#pr-presets .promo-preset').forEach(btn => {\n      btn.addEventListener('click', () => {\n        v.querySelectorAll('#pr-presets .promo-preset').forEach(x => x.classList.remove('active'));\n        btn.classList.add('active');\n        const minIn = v.querySelector('#pr-mins');\n        if (minIn) minIn.value = btn.dataset.min;\n      });\n    });\n    v.querySelector('#pr-create-btn')?.addEventListener('click', async () => {\n      const code = v.querySelector('#pr-code')?.value.trim();\n      const discount_percent = Number(v.querySelector('#pr-disc')?.value);\n      const duration_minutes = Number(v.querySelector('#pr-mins')?.value);\n      const max_uses = Number(v.querySelector('#pr-max')?.value) || 0;\n      const btn = v.querySelector('#pr-create-btn');\n      btn.disabled = true;\n      try {\n        await api('/admin/promos', { method: 'POST', body: JSON.stringify({ code, discount_percent, duration_minutes, max_uses }) });\n        toast(t('promo_created'));\n        renderAdmin(v);\n      } catch (e) { toast(e.message); }\n      finally { btn.disabled = false; }\n    });\n    v.querySelectorAll('[data-ptoggle]').forEach(btn => {\n      btn.addEventListener('click', async () => {\n        try {\n          await api('/admin/promos/' + encodeURIComponent(btn.dataset.ptoggle) + '/toggle', { method: 'POST' });\n          renderAdmin(v);\n        } catch (e) { toast(e.message); }\n      });\n    });\n    v.querySelectorAll('[data-pdel]').forEach(btn => {\n      btn.addEventListener('click', async () => {\n        try {\n          await api('/admin/promos/' + encodeURIComponent(btn.dataset.pdel), { method: 'DELETE' });\n          toast(t('promo_deleted'));\n          renderAdmin(v);\n        } catch (e) { toast(e.message); }\n      });\n    });\n\n    // Steam & currency live preview + save\n    const updateCfgPreview = () => {\n      const r = Number(v.querySelector('#cfg-rate')?.value) || getRate();\n      const pct = Number(v.querySelector('#cfg-pct')?.value ?? 4);\n      const minP = Number(v.querySelector('#cfg-min')?.value ?? 3000);\n      const calc = (u) => {\n        const b = u * r;\n        return Math.round(b + Math.max(minP, Math.round(b * (pct / 100))));\n      };\n      const prev = v.querySelector('#cfg-preview');\n      if (prev) prev.textContent = `$1 → ${fmtUzs(calc(1))} · $100 → ${fmtUzs(calc(100))}`;\n    };\n    ['#cfg-rate', '#cfg-pct', '#cfg-min'].forEach(sel => v.querySelector(sel)?.addEventListener('input', updateCfgPreview));\n    v.querySelector('#cfg-save-btn')?.addEventListener('click', async () => {\n      const btn = v.querySelector('#cfg-save-btn');\n      btn.disabled = true;\n      try {\n        const res = await api('/admin/pricing', {\n          method: 'POST',\n          body: JSON.stringify({\n            usd_rate: Number(v.querySelector('#cfg-rate')?.value),\n            steam_markup_percent: Number(v.querySelector('#cfg-pct')?.value),\n            steam_min_profit_uzs: Number(v.querySelector('#cfg-min')?.value),\n          }),\n        });\n        if (res?.pricing) state.pricing = res.pricing;\n        toast(t('pricing_saved'));\n        updateCfgPreview();\n      } catch (e) { toast(e.message); }\n      finally { btn.disabled = false; }\n    });\n\n    const balBtn = v.querySelector('#bal-btn');\n    if (balBtn) {\n      balBtn.addEventListener('click', async () => {\n        const tid = Number(v.querySelector('#bal-tid').value);\n        const amt = Number(v.querySelector('#bal-amt').value);\n        if (!tid || !isFinite(amt)) { toast(t('enter_tid_amt')); return; }\n        balBtn.disabled = true;\n        try {\n          const r = await api('/admin/balance/add', { method: 'POST', body: JSON.stringify({ telegram_id: tid, amount: amt }) });\n          toast(`${t('balance_updated')}: $${Number(r.balance_usd).toFixed(2)}`);\n        } catch (e) { toast(e.message); }\n        finally { balBtn.disabled = false; }\n      });\n    }\n    const prodList = v.querySelector('#prod-list');\n    if (prodList) {\n      prodList.innerHTML = (products || []).map(p => {\n        const val = p.sku_kind === 'unit' || p.sku_kind === 'amount' ? (p.unit_price_usd || '') : (p.price_usd || '');\n        const label = p.sku_kind === 'unit' || p.sku_kind === 'amount' ? t('unit_price_usd') : t('price_usd');\n        return `<div class=\"admin-item\" style=\"flex-direction:column;align-items:stretch;gap:8px\">\n          <div style=\"display:flex;justify-content:space-between;align-items:center;gap:8px\">\n            <span style=\"font-weight:600\">${esc(p.brand_name)} · ${esc(p.product_name)}</span>\n            ${p.has_override ? `<span class=\"admin-badge\">${esc(t('edited'))}</span>` : ''}\n          </div>\n          <div style=\"font-size:11px;color:var(--muted)\">${esc(p.sku_name)} · ${esc(p.sku_kind)}</div>\n          <div class=\"admin-row\">\n            <input class=\"admin-input\" type=\"number\" step=\"0.000001\" data-sku=\"${esc(p.sku_id)}\" data-kind=\"${esc(p.sku_kind)}\" value=\"${esc(val)}\" placeholder=\"${esc(label)}\" />\n            <button class=\"admin-btn admin-btn-primary\" data-save=\"${esc(p.sku_id)}\">${esc(t('save'))}</button>\n          </div>\n        </div>`;\n      }).join('');\n      prodList.querySelectorAll('[data-save]').forEach(btn => {\n        btn.addEventListener('click', async () => {\n          const skuId = btn.dataset.save;\n          const input = prodList.querySelector(`input[data-sku=\"${skuId}\"]`);\n          const kind = input.dataset.kind;\n          const val = input.value;\n          const body = { sku_id: skuId };\n          if (kind === 'unit' || kind === 'amount') body.unit_price_usd = Number(val);\n          else body.price_usd = Number(val);\n          btn.disabled = true;\n          try {\n            await api('/admin/product/price', { method: 'POST', body: JSON.stringify(body) });\n            toast(t('price_saved'));\n          } catch (e) { toast(e.message); }\n          finally { btn.disabled = false; }\n        });\n      });\n    }\n    v.querySelectorAll('.order-card').forEach(card => {\n      card.addEventListener('click', async () => {\n        const id = card.dataset.id;\n        try {\n          const r = await api('/admin/order/' + encodeURIComponent(id) + '/refresh', { method: 'POST' });\n          showOrderDetail(r);\n        } catch (e) { toast(e.message); }\n      });\n    });\n  } catch (e) {\n    v.innerHTML = `<div class=\"empty\"><div class=\"empty-icon warn\">${ICO.alert(24)}</div><p>${esc(e.message)}</p></div>`;\n  }\n}\n\n// ---------- Top up ----------\nfunction readFileAsDataUrl(file) {\n  return new Promise((resolve, reject) => {\n    const reader = new FileReader();\n    reader.onload = () => resolve(String(reader.result || ''));\n    reader.onerror = () => reject(new Error('Could not read image file'));\n    reader.readAsDataURL(file);\n  });\n}\n\nasync function readAndCompressImage(file) {\n  const dataUrl = await readFileAsDataUrl(file);\n  try {\n    const img = await new Promise((resolve, reject) => {\n      const el = new Image();\n      el.onload = () => resolve(el);\n      el.onerror = () => reject(new Error('Image decode failed'));\n      el.src = dataUrl;\n    });\n    const maxDim = 1600;\n    let { width, height } = img;\n    if (width > maxDim || height > maxDim) {\n      const ratio = Math.min(maxDim / width, maxDim / height);\n      width = Math.max(1, Math.round(width * ratio));\n      height = Math.max(1, Math.round(height * ratio));\n    }\n    const canvas = document.createElement('canvas');\n    canvas.width = width;\n    canvas.height = height;\n    const ctx = canvas.getContext('2d');\n    ctx.drawImage(img, 0, 0, width, height);\n    return canvas.toDataURL('image/jpeg', 0.82);\n  } catch {\n    // Fallback to raw data URL (e.g. if browser canvas cannot decode format)\n    return dataUrl;\n  }\n}\n\nconst TOPUP_CARD_RAW = '9860170130162846';\nconst TOPUP_CARD_DISPLAY = '9860 1701 3016 2846';\nconst TOPUP_HOLDER = 'Azizjon Ravshanov';\nconst TOPUP_PRESETS = [25000, 50000, 100000, 250000];\n\nfunction copyText(text) {\n  if (navigator.clipboard && navigator.clipboard.writeText) {\n    return navigator.clipboard.writeText(text).catch(() => fallbackCopy(text));\n  }\n  return fallbackCopy(text);\n}\n\nfunction fallbackCopy(text) {\n  const ta = document.createElement('textarea');\n  ta.value = text;\n  ta.setAttribute('readonly', '');\n  ta.style.position = 'fixed';\n  ta.style.opacity = '0';\n  document.body.appendChild(ta);\n  ta.select();\n  try { document.execCommand('copy'); } catch {}\n  document.body.removeChild(ta);\n  return Promise.resolve();\n}\n\nfunction openTopup() {\n  openModal(`\n    <div class=\"product-title\" style=\"font-size:18px;margin-bottom:4px\">${esc(t('topup_title'))}</div>\n    <div class=\"product-sub\" style=\"margin-bottom:14px\">${esc(t('topup_sub'))}</div>\n    <button type=\"button\" class=\"topup-method-btn\" id=\"topup-atm-btn\">\n      <div class=\"topup-method-icon\">${ICO.card(22)}</div>\n      <div>\n        <div class=\"topup-method-title\">${esc(t('topup_atm_title'))}</div>\n        <div class=\"topup-method-sub\">${esc(t('topup_atm_sub'))}</div>\n      </div>\n      <div class=\"topup-method-arrow\">›</div>\n    </button>\n  `);\n  const atmBtn = document.getElementById('topup-atm-btn');\n  if (atmBtn) atmBtn.addEventListener('click', () => openTopupAmountStep());\n}\n\nfunction openTopupAmountStep(initialAmt = '') {\n  openModal(`\n    <button type=\"button\" class=\"topup-back\" id=\"topup-back-methods\">${esc(t('topup_back'))}</button>\n    <div class=\"product-title\" style=\"font-size:18px;margin-bottom:4px\">${esc(t('topup_atm_title'))}</div>\n    <div class=\"product-sub\" style=\"margin-bottom:14px\">${esc(t('topup_amount_step_sub'))}</div>\n    <div class=\"field\"><label>${esc(t('topup_amount_label'))}</label><input id=\"topup-amount\" type=\"number\" inputmode=\"numeric\" step=\"1000\" min=\"1000\" value=\"${esc(initialAmt)}\" placeholder=\"50000\" /></div>\n    <div class=\"topup-presets\">\n      ${TOPUP_PRESETS.map(p => `<button type=\"button\" class=\"topup-preset\" data-amt=\"${p}\">${Number(p).toLocaleString('uz-UZ')} ${esc(t('som'))}</button>`).join('')}\n    </div>\n    <button type=\"button\" class=\"btn btn-primary\" id=\"topup-continue\">${esc(t('topup_continue'))}</button>\n  `);\n  document.getElementById('topup-back-methods')?.addEventListener('click', openTopup);\n  const amtInput = document.getElementById('topup-amount');\n  document.querySelectorAll('.topup-preset').forEach(btn => {\n    btn.addEventListener('click', () => {\n      if (amtInput) amtInput.value = btn.dataset.amt;\n      document.querySelectorAll('.topup-preset').forEach(b => b.classList.toggle('active', b === btn));\n    });\n  });\n  document.getElementById('topup-continue')?.addEventListener('click', () => {\n    const amt = Number(amtInput?.value);\n    if (!isFinite(amt) || amt < 1000) { toast(t('enter_amount')); return; }\n    openTopupReceiptStep(amt);\n  });\n  amtInput?.focus();\n}\n\nfunction openTopupReceiptStep(amt) {\n  openModal(`\n    <button type=\"button\" class=\"topup-back\" id=\"topup-back-amount\">${esc(t('topup_change_amt'))}</button>\n    <div class=\"product-title\" style=\"font-size:18px;margin-bottom:10px\">${esc(t('topup_atm_title'))}</div>\n    <div class=\"topup-card\">\n      <div class=\"topup-card-label\">${esc(t('topup_card_title'))}</div>\n      <div class=\"topup-card-number\">${esc(TOPUP_CARD_DISPLAY)}</div>\n      <button type=\"button\" class=\"topup-copy-btn\" id=\"topup-copy-btn\">${esc(t('topup_copy'))}</button>\n      <div class=\"topup-card-meta\">\n        <span>${esc(TOPUP_HOLDER)}</span>\n        <b>${Number(amt).toLocaleString('uz-UZ')} ${esc(t('som'))}</b>\n      </div>\n    </div>\n    <p style=\"font-size:12px;color:var(--muted);margin-bottom:10px\">${esc(t('upload_hint'))}</p>\n    <input type=\"file\" id=\"topup-file\" class=\"topup-file-input\" accept=\"image/*,.jpg,.jpeg,.png,.webp,.heic\" />\n    <div id=\"topup-preview\"></div>\n    <div id=\"topup-status\" style=\"font-size:12px;margin-top:8px;color:var(--muted)\"></div>\n    <button type=\"button\" class=\"btn btn-primary\" id=\"topup-upload\" style=\"margin-top:10px\" disabled>${esc(t('upload_btn'))}</button>\n  `);\n\n  document.getElementById('topup-back-amount')?.addEventListener('click', () => openTopupAmountStep(String(amt)));\n  const copyBtn = document.getElementById('topup-copy-btn');\n  if (copyBtn) {\n    copyBtn.addEventListener('click', async () => {\n      await copyText(TOPUP_CARD_RAW);\n      copyBtn.classList.add('copied');\n      copyBtn.textContent = t('topup_copied');\n      toast(t('topup_copied'), 1500);\n      setTimeout(() => {\n        copyBtn.classList.remove('copied');\n        copyBtn.textContent = t('topup_copy');\n      }, 2200);\n    });\n  }\n\n  const fileInput = document.getElementById('topup-file');\n  const preview = document.getElementById('topup-preview');\n  const statusEl = document.getElementById('topup-status');\n  const uploadBtn = document.getElementById('topup-upload');\n  if (fileInput && preview && uploadBtn) {\n    fileInput.addEventListener('change', async () => {\n      const f = fileInput.files && fileInput.files[0];\n      preview.dataset.base64 = '';\n      uploadBtn.disabled = true;\n      if (statusEl) { statusEl.textContent = ''; statusEl.style.color = 'var(--muted)'; }\n      if (!f) { preview.innerHTML = ''; return; }\n      if (f.size > 10 * 1024 * 1024) {\n        toast(t('image_too_big'));\n        if (statusEl) { statusEl.textContent = t('image_too_big'); statusEl.style.color = 'var(--bad)'; }\n        fileInput.value = '';\n        return;\n      }\n      try {\n        const compressed = await readAndCompressImage(f);\n        preview.innerHTML = `<img src=\"${compressed}\" style=\"max-width:100%;border-radius:12px;margin-top:8px\" />`;\n        preview.dataset.base64 = compressed;\n        uploadBtn.disabled = false;\n      } catch (e) {\n        const msg = e?.message || 'Image read error';\n        toast(msg);\n        if (statusEl) { statusEl.textContent = msg; statusEl.style.color = 'var(--bad)'; }\n      }\n    });\n  }\n  if (uploadBtn) {\n    uploadBtn.addEventListener('click', async () => {\n      const base64 = preview ? preview.dataset.base64 : '';\n      if (!base64) { toast(t('select_image')); return; }\n      uploadBtn.disabled = true;\n      uploadBtn.textContent = t('uploading');\n      if (statusEl) { statusEl.textContent = t('uploading'); statusEl.style.color = 'var(--muted)'; }\n      try {\n        await api('/topup/receipt', { method: 'POST', body: JSON.stringify({ amount: amt, image_base64: base64 }) });\n        toast(t('receipt_sent'));\n        if (statusEl) { statusEl.textContent = t('receipt_sent'); statusEl.style.color = 'var(--good)'; }\n        preview.dataset.base64 = '';\n        fileInput.value = '';\n      } catch (e) {\n        toast(e.message);\n        if (statusEl) { statusEl.textContent = e.message; statusEl.style.color = 'var(--bad)'; }\n        uploadBtn.disabled = false;\n      } finally {\n        uploadBtn.textContent = t('upload_btn');\n      }\n    });\n  }\n}\n\n// ---------- Profile ----------\nasync function renderProfile(v) {\n  const u = state.user;\n  const avatar = u?.photo_url ? `<img src=\"${esc(u.photo_url)}\" alt=\"\">` : (u?.first_name?.[0] || 'U');\n  v.innerHTML = `\n    <div class=\"profile-card\">\n      <div class=\"profile-avatar\">${avatar}</div>\n      <div class=\"profile-name\">${esc(u?.first_name || t('guest'))}${u?.last_name ? ' ' + esc(u.last_name) : ''}</div>\n      <div class=\"profile-username\">${u?.username ? '@' + esc(u.username) : ''}</div>\n      <div class=\"profile-meta\">\n        <div class=\"profile-row\"><span class=\"label\">Telegram ID</span><span class=\"value\">${esc(u?.id ?? '-')}</span></div>\n        <div class=\"profile-row\"><span class=\"label\">${esc(t('wallet_title'))}</span><span class=\"value\" id=\"user-balance\">0 ${esc(t('som'))}</span></div>\n      </div>\n      <button class=\"btn btn-primary\" style=\"margin-top:14px\" onclick=\"openTopup()\">${esc(t('topup_btn'))}</button>\n    </div>\n    <div class=\"section\">\n      <div class=\"section-title\" style=\"margin-bottom:8px\"><span class=\"ico-inline\">${ICO.globe(17)}</span>${esc(t('language'))}</div>\n      <div class=\"profile-lang-row\">\n        <button type=\"button\" class=\"lang-btn ${state.lang === 'uz' ? 'active' : ''}\" data-lang=\"uz\">UZ · O'zbek</button>\n        <button type=\"button\" class=\"lang-btn ${state.lang === 'ru' ? 'active' : ''}\" data-lang=\"ru\">RU · Русский</button>\n        <button type=\"button\" class=\"lang-btn ${state.lang === 'en' ? 'active' : ''}\" data-lang=\"en\">EN · English</button>\n      </div>\n    </div>\n    <div class=\"section\">\n      <div class=\"profile-links\">\n        <button type=\"button\" class=\"profile-link-row profile-link-btn\" onclick=\"openPromoModal()\">\n          <div class=\"profile-link-left\">\n            <div class=\"profile-link-icon ico-box pink\">${ICO.gift(18)}</div>\n            <div>\n              <div class=\"profile-link-title\">${esc(t('promo_title'))}</div>\n              <div class=\"profile-link-sub\">${getActivePromo() ? `${esc(getActivePromo().code)} (-${esc(getActivePromo().discount_percent)}%)` : esc(t('act_promo_s'))}</div>\n            </div>\n          </div>\n          <span class=\"profile-link-arrow\">›</span>\n        </button>\n        <button type=\"button\" class=\"profile-link-row profile-link-btn\" onclick=\"openOnlineChat()\">\n          <div class=\"profile-link-left\">\n            <div class=\"profile-link-icon ico-box good\">${ICO.chat(18)}</div>\n            <div>\n              <div class=\"profile-link-title\">${esc(t('online_chat'))}</div>\n              <div class=\"profile-link-sub\">${esc(t('online_chat_sub'))}</div>\n            </div>\n          </div>\n          <span class=\"profile-link-arrow\">›</span>\n        </button>\n        <a href=\"https://zenvoria.uz\" target=\"_blank\" rel=\"noopener noreferrer\" class=\"profile-link-row\" id=\"profile-website-link\">\n          <div class=\"profile-link-left\">\n            <div class=\"profile-link-icon ico-box cyan\">${ICO.globe(18)}</div>\n            <div>\n              <div class=\"profile-link-title\">${esc(t('our_website'))}</div>\n              <div class=\"profile-link-sub\">zenvoria.uz</div>\n            </div>\n          </div>\n          <span class=\"profile-link-arrow\">›</span>\n        </a>\n        <a href=\"https://t.me/Aziz_Ravshanoff\" target=\"_blank\" rel=\"noopener noreferrer\" class=\"profile-link-row\" id=\"profile-operator-link\">\n          <div class=\"profile-link-left\">\n            <div class=\"profile-link-icon ico-box\">${ICO.send(17)}</div>\n            <div>\n              <div class=\"profile-link-title\">${esc(t('contact_operator'))}</div>\n              <div class=\"profile-link-sub\">@Aziz_Ravshanoff</div>\n            </div>\n          </div>\n          <span class=\"profile-link-arrow\">›</span>\n        </a>\n      </div>\n    </div>\n    <div class=\"section\">\n      <div class=\"section-title\" style=\"margin-bottom:10px\"><span class=\"ico-inline\">${ICO.info(17)}</span>${esc(t('about_title'))}</div>\n      <div class=\"product\" style=\"font-size:13px;color:var(--muted);line-height:1.6\">\n        ${esc(t('about_text'))}\n      </div>\n    </div>\n    <button class=\"btn btn-secondary\" onclick=\"window.Telegram?.WebApp?.close()\">${esc(t('close_app'))}</button>\n  `;\n  const webLink = document.getElementById('profile-website-link');\n  if (webLink && window.Telegram?.WebApp?.openLink) {\n    webLink.addEventListener('click', (e) => {\n      e.preventDefault();\n      window.Telegram.WebApp.openLink('https://zenvoria.uz');\n    });\n  }\n  const opLink = document.getElementById('profile-operator-link');\n  if (opLink && window.Telegram?.WebApp?.openTelegramLink) {\n    opLink.addEventListener('click', (e) => {\n      e.preventDefault();\n      window.Telegram.WebApp.openTelegramLink('https://t.me/Aziz_Ravshanoff');\n    });\n  }\n  try {\n    const b = await api('/balance');\n    const el = document.getElementById('user-balance');\n    if (el) el.textContent = money(b.balance_usd);\n    const chip = document.getElementById('balance');\n    if (chip) { chip.textContent = money(b.balance_usd); chip.hidden = false; }\n  } catch {}\n}\n\n// ---------- Online Chat ----------\nfunction formatChatTime(iso) {\n  if (!iso) return '';\n  try {\n    const d = new Date(iso);\n    if (Number.isNaN(d.getTime())) return '';\n    return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });\n  } catch {\n    return '';\n  }\n}\n\nfunction renderChatMessages(listEl, messages) {\n  if (!listEl) return;\n  const nearBottom = (listEl.scrollHeight - listEl.scrollTop - listEl.clientHeight) < 80;\n  if (!messages || !messages.length) {\n    listEl.innerHTML = `<div class=\"chat-empty\"><div class=\"empty-icon\">${ICO.chat(24)}</div><div>${esc(t('chat_empty'))}</div></div>`;\n    return;\n  }\n  listEl.innerHTML = messages.map((m) => {\n    const isAdmin = m.direction === 'admin';\n    const label = isAdmin ? t('chat_admin_label') : t('chat_you_label');\n    const time = formatChatTime(m.created_at);\n    return `\n      <div class=\"chat-bubble ${isAdmin ? 'admin' : 'user'}\">\n        <div class=\"chat-meta\"><span>${esc(label)}</span><span>${esc(time)}</span></div>\n        <div>${esc(m.text)}</div>\n      </div>\n    `;\n  }).join('');\n  if (nearBottom || !listEl.dataset.initialized) {\n    listEl.scrollTop = listEl.scrollHeight;\n    listEl.dataset.initialized = '1';\n  }\n}\n\nasync function openOnlineChat() {\n  stopChatPolling();\n  openModal(`\n    <div class=\"chat-head\">\n      <div class=\"chat-title-wrap\" style=\"display:flex;align-items:center;gap:10px\">\n        <span class=\"ico-box good\">${ICO.chat(18)}</span>\n        <div>\n          <div class=\"chat-title\">${esc(t('chat_title'))}</div>\n          <div class=\"chat-sub\">${esc(t('chat_sub'))}</div>\n        </div>\n      </div>\n      <button type=\"button\" class=\"chat-refresh-btn\" id=\"chat-refresh-btn\" aria-label=\"${esc(t('chat_refresh'))}\" title=\"${esc(t('chat_refresh'))}\">${ICO.refresh(16)}</button>\n    </div>\n    <div class=\"chat-box\">\n      <div class=\"chat-list\" id=\"chat-list\">\n        <div class=\"spinner\" style=\"margin:auto\"></div>\n      </div>\n      <form class=\"chat-form\" id=\"chat-form\">\n        <textarea class=\"chat-input\" id=\"chat-input\" rows=\"1\" maxlength=\"1500\" placeholder=\"${esc(t('chat_placeholder'))}\"></textarea>\n        <button type=\"submit\" class=\"chat-send-btn\" id=\"chat-send-btn\">${esc(t('chat_send'))}</button>\n      </form>\n      <div class=\"chat-note\" id=\"chat-note\"></div>\n    </div>\n  `);\n\n  const listEl = document.getElementById('chat-list');\n  const formEl = document.getElementById('chat-form');\n  const inputEl = document.getElementById('chat-input');\n  const sendBtn = document.getElementById('chat-send-btn');\n  const noteEl = document.getElementById('chat-note');\n  const refreshBtn = document.getElementById('chat-refresh-btn');\n\n  const loadHistory = async () => {\n    try {\n      const r = await api('/chat/messages');\n      renderChatMessages(listEl, r.messages || []);\n    } catch (e) {\n      if (listEl && !listEl.dataset.initialized) {\n        listEl.innerHTML = `<div class=\"chat-empty\"><div class=\"empty-icon warn\">${ICO.alert(22)}</div><div>${esc(e.message)}</div></div>`;\n      }\n    }\n  };\n\n  await loadHistory();\n  if (inputEl) inputEl.focus();\n\n  chatPollTimer = setInterval(() => {\n    if (document.getElementById('modal').hidden || !document.getElementById('chat-list')) {\n      stopChatPolling();\n      return;\n    }\n    loadHistory();\n  }, 6000);\n\n  if (refreshBtn) {\n    refreshBtn.addEventListener('click', () => loadHistory());\n  }\n\n  if (inputEl) {\n    inputEl.addEventListener('keydown', (e) => {\n      if (e.key === 'Enter' && !e.shiftKey) {\n        e.preventDefault();\n        formEl?.requestSubmit();\n      }\n    });\n  }\n\n  if (formEl) {\n    formEl.addEventListener('submit', async (e) => {\n      e.preventDefault();\n      const text = (inputEl?.value || '').trim();\n      if (!text) {\n        toast(t('chat_need_text'));\n        return;\n      }\n      sendBtn.disabled = true;\n      sendBtn.textContent = t('chat_sending');\n      if (noteEl) { noteEl.textContent = ''; noteEl.style.color = 'var(--muted)'; }\n      try {\n        await api('/chat/send', { method: 'POST', body: JSON.stringify({ text }) });\n        if (inputEl) inputEl.value = '';\n        if (noteEl) { noteEl.textContent = t('chat_sent'); noteEl.style.color = 'var(--good)'; }\n        toast(t('chat_sent'));\n        if (listEl) delete listEl.dataset.initialized;\n        await loadHistory();\n      } catch (err) {\n        if (noteEl) { noteEl.textContent = err.message; noteEl.style.color = 'var(--bad)'; }\n        toast(err.message);\n      } finally {\n        sendBtn.disabled = false;\n        sendBtn.textContent = t('chat_send');\n      }\n    });\n  }\n}\n\n// ---------- Init ----------\nfunction initUser() {\n  const initData = getInitData();\n  const u = window.Telegram?.WebApp?.initDataUnsafe?.user || parseUserFromInitData(initData);\n  const nameEl = document.getElementById('topbar-name');\n  const av = document.getElementById('user-avatar');\n  if (u) {\n    state.user = u;\n    if (av) {\n      if (u.photo_url) av.innerHTML = `<img src=\"${esc(u.photo_url)}\" alt=\"\">`;\n      else av.textContent = (u.first_name || 'U')[0];\n    }\n    if (nameEl) nameEl.textContent = u.username || u.first_name || 'Zenvoria';\n  } else {\n    state.user = { id: 1, first_name: 'Dev', username: 'dev' };\n    if (av) av.textContent = 'D';\n    if (nameEl) nameEl.textContent = 'Dev';\n  }\n  state.initData = initData;\n}\n\nasync function syncLangFromServer() {\n  if (!state.initData) return;\n  try {\n    const r = await api('/user/lang');\n    if (r?.lang && SUPPORTED_LANGS.includes(r.lang) && r.lang !== state.lang) {\n      await setLanguage(r.lang, { syncServer: false, notify: false });\n    }\n  } catch {}\n}\n\nasync function loadWallet() {\n  try {\n    const b = await api('/balance');\n    const chip = document.getElementById('balance');\n    if (chip) chip.textContent = money(b.balance_usd);\n    const homeBal = document.getElementById('home-balance');\n    if (homeBal) homeBal.textContent = money(b.balance_usd);\n  } catch {}\n}\n\nasync function loadOrdersBadge() {\n  try {\n    const rows = await api('/orders');\n    const badge = document.getElementById('orders-badge');\n    if (!badge) return;\n    const count = Array.isArray(rows) ? rows.length : 0;\n    if (count > 0) {\n      badge.textContent = count > 99 ? '99+' : String(count);\n      badge.hidden = false;\n    } else {\n      badge.hidden = true;\n    }\n  } catch {}\n}\n\nasync function checkAdmin() {\n  try {\n    const r = await api('/admin/check');\n    state.isAdmin = !!r.is_admin;\n    const nav = document.getElementById('nav-admin');\n    if (nav) nav.hidden = !state.isAdmin;\n  } catch { state.isAdmin = false; }\n}\n\n// ---------- Silky Layered Snowfall ----------\nfunction initSnow() {\n  const layer = document.getElementById('snow-layer');\n  const toggleBtn = document.getElementById('snow-toggle');\n  if (!layer) return;\n\n  const count = 115;\n  const frag = document.createDocumentFragment();\n  for (let i = 0; i < count; i++) {\n    const el = document.createElement('span');\n    const mode = (i % 5 === 0) ? 'flake' : (i % 2 === 0 ? 'dot' : 'dot-soft');\n    const lane = (i / count) * 100;\n    const jitter = (Math.random() - 0.5) * 6;\n    const left = Math.max(0, Math.min(99.5, lane + jitter));\n    const duration = mode === 'dot-soft' ? (8 + Math.random() * 6) : (mode === 'dot' ? (6.5 + Math.random() * 5.5) : (8.5 + Math.random() * 6));\n    const delay = -Math.random() * duration;\n    const sway = (Math.random() > 0.5 ? 1 : -1) * (12 + Math.random() * 24);\n\n    el.style.left = `${left.toFixed(2)}%`;\n    el.style.animationDuration = `${duration.toFixed(2)}s`;\n    el.style.animationDelay = `${delay.toFixed(2)}s`;\n    el.style.setProperty('--sway', `${sway.toFixed(1)}px`);\n\n    if (mode === 'flake') {\n      const size = 10 + Math.random() * 8;\n      el.className = 'snowflake';\n      el.style.width = `${size.toFixed(1)}px`;\n      el.style.height = `${size.toFixed(1)}px`;\n      el.style.opacity = (0.62 + Math.random() * 0.30).toFixed(2);\n      el.innerHTML = ICO.flake(Math.round(size));\n    } else if (mode === 'dot') {\n      const size = 3.5 + Math.random() * 3.8;\n      el.className = 'snowflake dot';\n      el.style.width = `${size.toFixed(1)}px`;\n      el.style.height = `${size.toFixed(1)}px`;\n      el.style.opacity = (0.58 + Math.random() * 0.34).toFixed(2);\n    } else {\n      const size = 2.4 + Math.random() * 2.4;\n      el.className = 'snowflake dot-soft';\n      el.style.width = `${size.toFixed(1)}px`;\n      el.style.height = `${size.toFixed(1)}px`;\n      el.style.opacity = (0.42 + Math.random() * 0.32).toFixed(2);\n    }\n    frag.appendChild(el);\n  }\n  layer.innerHTML = '';\n  layer.appendChild(frag);\n\n  let enabled = true;\n  try {\n    const saved = localStorage.getItem('zenvoria_snow');\n    if (saved === '0') enabled = false;\n  } catch {}\n\n  const applySnow = () => {\n    document.body.classList.toggle('snow-off', !enabled);\n    if (toggleBtn) {\n      toggleBtn.classList.toggle('active', enabled);\n      toggleBtn.setAttribute('aria-pressed', String(enabled));\n    }\n  };\n  applySnow();\n\n  if (toggleBtn) {\n    toggleBtn.addEventListener('click', () => {\n      enabled = !enabled;\n      try { localStorage.setItem('zenvoria_snow', enabled ? '1' : '0'); } catch {}\n      applySnow();\n      toast(t(enabled ? 'snow_on' : 'snow_off'), 1400);\n    });\n  }\n}\n\n// ---------- Launch Splash (\"Zenvoria Poisk\") ----------\nfunction hideSplash() {\n  const sp = document.getElementById('splash');\n  if (!sp || sp.classList.contains('hide')) return;\n  const txt = document.getElementById('splash-text');\n  if (txt) txt.textContent = t('splash_ready');\n  setTimeout(() => {\n    sp.classList.add('hide');\n    setTimeout(() => sp.remove(), 520);\n  }, 180);\n}\n\nasync function bootApp() {\n  const startedAt = Date.now();\n  const txt = document.getElementById('splash-text');\n  if (txt) txt.textContent = t('splash_searching');\n\n  const safetyTimer = setTimeout(hideSplash, 2600);\n  initUser();\n  applyStaticLang();\n  initSnow();\n\n  const tasks = [\n    loadConfig(),\n    loadSavedPromo(),\n    checkAdmin(),\n    loadWallet(),\n    loadOrdersBadge(),\n    syncLangFromServer(),\n    (async () => {\n      try {\n        if (txt) setTimeout(() => { if (txt && !document.getElementById('splash')?.classList.contains('hide')) txt.textContent = t('splash_loading'); }, 450);\n        state.catalog = await api('/catalog');\n      } catch {}\n    })(),\n  ];\n\n  await Promise.allSettled(tasks);\n  startPromoTicker();\n  render();\n\n  const elapsed = Date.now() - startedAt;\n  const minDelay = 1150;\n  clearTimeout(safetyTimer);\n  setTimeout(hideSplash, Math.max(0, minDelay - elapsed));\n}\n\nbootApp();\n\n// expose for inline handlers\nwindow.setRoute = setRoute;\nwindow.closeModal = closeModal;\nwindow.openBrand = openBrand;\nwindow.openTopup = openTopup;\nwindow.openOnlineChat = openOnlineChat;\nwindow.openPromoModal = openPromoModal;\nwindow.openLeaderboardModal = openLeaderboardModal;\nwindow.openReviewModal = openReviewModal;\nwindow.setLanguage = setLanguage;"

@app.get("/css/style.css")
async def serve_css() -> Response:
    return Response(content=STYLE_CSS, media_type="text/css; charset=utf-8")

@app.get("/js/app.js")
async def serve_js() -> Response:
    return Response(content=APP_JS, media_type="application/javascript; charset=utf-8")

@app.get("/")
async def serve_index() -> HTMLResponse:
    return HTMLResponse(content=INDEX_HTML)

@app.get("/{full_path:path}")
async def spa_fallback(full_path: str) -> Any:
    if full_path.startswith("api/"):
        raise HTTPException(status_code=404, detail="Not found")
    return HTMLResponse(content=INDEX_HTML)


# ==============================================================================
# 10. ENTRYPOINT (FASTAPI + USER BOT + ADMIN BOT)
# ==============================================================================
async def run_web_server() -> None:
    config = uvicorn.Config(app, host="0.0.0.0", port=PORT, log_level="info")
    server = uvicorn.Server(config)
    await server.serve()


async def run_polling_safely(label: str, dp: Dispatcher, bot: Bot, attempt: int = 1) -> None:
    try:
        await bot.delete_webhook(drop_pending_updates=True)
        print(f"[{label}] Starting polling...")
        await dp.start_polling(bot, handle_signals=False)
    except TelegramConflictError:
        if attempt == 1:
            print(f"[{label}] 409 Conflict on startup, retrying once after 3s...")
            await asyncio.sleep(3)
            await run_polling_safely(label, dp, bot, attempt=2)
            return
        print(f"[{label}] Polling skipped: another bot instance is already active (409 Conflict). Web API remains active.")
    except asyncio.CancelledError:
        raise
    except Exception as e:
        print(f"[{label}] Polling error: {e}")


async def main() -> None:
    global user_bot, admin_bot
    init_db()

    disable_polling = os.getenv("DISABLE_POLLING", "").strip().lower() == "true"
    tasks: List[asyncio.Task[Any]] = [asyncio.create_task(run_web_server())]

    if TELEGRAM_BOT_TOKEN:
        user_bot = Bot(token=TELEGRAM_BOT_TOKEN)
        if not disable_polling:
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

            tasks.append(asyncio.create_task(run_polling_safely("bot", dp_user, user_bot)))
        else:
            print("[bot] Polling disabled via DISABLE_POLLING=true.")
    else:
        print("[bot] TELEGRAM_BOT_TOKEN not set — User Bot polling disabled.")

    if ADMIN_BOT_TOKEN and ADMIN_BOT_TOKEN != TELEGRAM_BOT_TOKEN:
        admin_bot = Bot(token=ADMIN_BOT_TOKEN)
        if not disable_polling:
            dp_admin = Dispatcher()
            dp_admin.include_router(build_admin_router(is_dedicated=True))
            tasks.append(asyncio.create_task(run_polling_safely("adminBot", dp_admin, admin_bot)))
        else:
            print("[adminBot] Polling disabled via DISABLE_POLLING=true.")

    try:
        await asyncio.gather(*tasks)
    finally:
        if user_bot is not None:
            await user_bot.session.close()
        if admin_bot is not None:
            await admin_bot.session.close()
        close_mongo()


if __name__ == "__main__":
    asyncio.run(main())
