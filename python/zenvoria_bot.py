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

    @router.message(Command("cancel"), F.from_user.id.func(lambda uid: uid in topup_sessions))
    async def cmd_topup_cancel(msg: Message) -> None:
        topup_sessions.pop(msg.from_user.id, None)
        await msg.answer(t(db_get_user_lang(msg.from_user.id), "topup_admin_cancelled"))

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

    # Always use YuPay's live wholesale SKU price for expected_price (never the admin's retail override).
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


# ==============================================================================
# 9B. EMBEDDED MINI APP DESIGN (HTML + CSS + JS — SINGLE-FILE EDITION)
# ==============================================================================
INDEX_HTML = "<!DOCTYPE html>\n<html lang=\"uz\">\n<head>\n<meta charset=\"UTF-8\" />\n<meta name=\"viewport\" content=\"width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no, viewport-fit=cover\" />\n<meta name=\"theme-color\" content=\"#080a14\" />\n<title>Zenvoria — Game Top-Up</title>\n<link rel=\"preconnect\" href=\"https://fonts.googleapis.com\">\n<link rel=\"preconnect\" href=\"https://fonts.gstatic.com\" crossorigin>\n<link href=\"https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700;800&display=swap\" rel=\"stylesheet\">\n<link rel=\"stylesheet\" href=\"/css/style.css\" />\n<script src=\"https://telegram.org/js/telegram-web-app.js\"></script>\n</head>\n<body>\n  <div id=\"snow-layer\" class=\"snow-layer\" aria-hidden=\"true\"></div>\n  <div id=\"app\">\n    <header class=\"topbar\">\n      <div class=\"brand\">\n        <div class=\"logo\">Z</div>\n        <div>\n          <div class=\"brand-name\">Zenvoria</div>\n          <div class=\"brand-sub\" data-i18n=\"brand_sub\">O'yin donati va kartalar</div>\n        </div>\n      </div>\n      <div class=\"topbar-right\">\n        <button type=\"button\" id=\"snow-toggle\" class=\"snow-toggle active\" aria-label=\"Snow\" aria-pressed=\"true\" title=\"Qor\">\n          <svg width=\"16\" height=\"16\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\">\n            <path d=\"M12 2v20M2 12h20\"/>\n            <path d=\"m4.93 4.93 14.14 14.14M19.07 4.93 4.93 19.07\"/>\n            <path d=\"M12 6 9.5 3.5M12 6l2.5-2.5M12 18l-2.5 2.5M12 18l2.5 2.5\"/>\n          </svg>\n        </button>\n        <div class=\"lang-switcher\" id=\"lang-switcher\" aria-label=\"Language\">\n          <button type=\"button\" class=\"lang-btn\" data-lang=\"uz\">UZ</button>\n          <button type=\"button\" class=\"lang-btn\" data-lang=\"ru\">RU</button>\n          <button type=\"button\" class=\"lang-btn\" data-lang=\"en\">EN</button>\n        </div>\n        <div id=\"balance\" class=\"balance-chip\" hidden>$0.00</div>\n        <div id=\"user-avatar\" class=\"avatar\"></div>\n      </div>\n    </header>\n\n    <main id=\"view\"></main>\n\n    <nav class=\"bottomnav\">\n      <svg class=\"snow-cap snow-cap-nav\" viewBox=\"0 0 360 22\" preserveAspectRatio=\"none\" aria-hidden=\"true\">\n        <defs>\n          <linearGradient id=\"snowGradNav\" x1=\"0\" y1=\"0\" x2=\"0\" y2=\"1\">\n            <stop offset=\"0%\" stop-color=\"#ffffff\" stop-opacity=\"0.96\"/>\n            <stop offset=\"70%\" stop-color=\"#dff2ff\" stop-opacity=\"0.92\"/>\n            <stop offset=\"100%\" stop-color=\"#b7ddf8\" stop-opacity=\"0.72\"/>\n          </linearGradient>\n        </defs>\n        <path fill=\"url(#snowGradNav)\" d=\"M0,16 Q16,2 38,8 Q60,14 82,6 Q106,-1 130,8 Q154,16 178,7 Q204,-2 230,8 Q254,15 278,6 Q304,-1 328,8 Q344,13 360,16 L360,22 L0,22 Z\"/>\n      </svg>\n      <button class=\"navbtn active\" data-route=\"home\">\n        <span class=\"navicon\">\n          <svg width=\"22\" height=\"22\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.8\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\" style=\"display:block\">\n            <path d=\"M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z\"/>\n          </svg>\n        </span><span data-i18n=\"nav_home\">Asosiy</span>\n      </button>\n      <button class=\"navbtn\" data-route=\"catalog\">\n        <span class=\"navicon\">\n          <svg width=\"22\" height=\"22\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.8\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\" style=\"display:block\">\n            <rect x=\"3\" y=\"3\" width=\"7\" height=\"7\" rx=\"2\"/>\n            <rect x=\"14\" y=\"3\" width=\"7\" height=\"7\" rx=\"2\"/>\n            <rect x=\"3\" y=\"14\" width=\"7\" height=\"7\" rx=\"2\"/>\n            <rect x=\"14\" y=\"14\" width=\"7\" height=\"7\" rx=\"2\"/>\n          </svg>\n        </span><span data-i18n=\"nav_catalog\">Katalog</span>\n      </button>\n      <button class=\"navbtn\" data-route=\"orders\">\n        <span class=\"navicon\">\n          <svg width=\"22\" height=\"22\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.8\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\" style=\"display:block\">\n            <path d=\"M6 3h12v18l-3-2-3 2-3-2-3 2z\"/>\n            <path d=\"M9 8h6M9 12h6\"/>\n          </svg>\n        </span><span data-i18n=\"nav_orders\">Buyurtmalar</span>\n      </button>\n      <button class=\"navbtn\" data-route=\"profile\">\n        <span class=\"navicon\">\n          <svg width=\"22\" height=\"22\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.8\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\" style=\"display:block\">\n            <circle cx=\"12\" cy=\"8\" r=\"4\"/>\n            <path d=\"M4 21c0-4 3.6-6 8-6s8 2 8 6\"/>\n          </svg>\n        </span><span data-i18n=\"nav_profile\">Profil</span>\n      </button>\n      <button class=\"navbtn\" data-route=\"admin\" id=\"nav-admin\" hidden>\n        <span class=\"navicon\">\n          <svg width=\"22\" height=\"22\" viewBox=\"0 0 24 24\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.8\" stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\" style=\"display:block\">\n            <path d=\"M12 3 4 6v6c0 4.5 3.4 7.8 8 9 4.6-1.2 8-4.5 8-9V6z\"/>\n            <path d=\"m9 12 2 2 4-4\"/>\n          </svg>\n        </span><span data-i18n=\"nav_admin\">Admin</span>\n      </button>\n    </nav>\n  </div>\n\n  <!-- Modal -->\n  <div id=\"modal\" class=\"modal\" hidden>\n    <div class=\"modal-backdrop\" data-close></div>\n    <div class=\"modal-sheet\">\n      <div class=\"modal-handle\"></div>\n      <div id=\"modal-body\"></div>\n    </div>\n  </div>\n\n  <div id=\"toast\" class=\"toast\" hidden></div>\n\n  <script src=\"/js/app.js\"></script>\n</body>\n</html>"

STYLE_CSS = ":root{\n  --bg:#080a14;--bg2:#111427;\n  --card:rgba(255,255,255,.045);--card2:rgba(255,255,255,.075);\n  --border:rgba(255,255,255,.1);\n  --text:#f1f2fa;--muted:#9a9fbc;\n  --accent:#8b6cff;--accent2:#4fe0f7;\n  --good:#45e09a;--warn:#ffcc66;--bad:#ff7373;\n  --grad:linear-gradient(135deg,var(--accent),#5b8cff 55%,var(--accent2));\n  --glass:rgba(22,25,46,.55);\n  --blur:blur(22px) saturate(180%);\n  --shine:inset 0 1px 0 rgba(255,255,255,.12);\n  --radius:20px;--radius-sm:14px;\n  --safe-bottom:max(env(safe-area-inset-bottom,0px),var(--tg-safe-area-inset-bottom,0px));\n}\n\n/* Base */\n*{box-sizing:border-box;margin:0;padding:0}\n[hidden]{display:none!important}\nhtml,body{height:100%;overflow:hidden;background:var(--bg);color:var(--text);font-family:'Manrope',system-ui,sans-serif;-webkit-font-smoothing:antialiased}\nbody{display:flex;justify-content:center}\nbutton,input,select{font-family:inherit}\nbutton{-webkit-tap-highlight-color:transparent}\n:focus-visible{outline:2px solid var(--accent2);outline-offset:2px}\n#app{width:100%;max-width:480px;height:100vh;height:var(--tg-viewport-stable-height,100dvh);display:flex;flex-direction:column;position:relative;background:radial-gradient(circle at 100% 0,rgba(139,108,255,.25),transparent 45%),radial-gradient(circle at 0 70%,rgba(79,224,247,.14),transparent 45%),var(--bg)}\n.avatar img,.profile-avatar img,.brand-logo img,.product-img img,.brand-hero img{width:100%;height:100%;object-fit:cover}\n\n/* Topbar */\n.topbar{display:flex;align-items:center;justify-content:space-between;padding:14px 16px;padding-top:calc(14px + env(safe-area-inset-top));background:var(--glass);backdrop-filter:var(--blur);-webkit-backdrop-filter:var(--blur);border-bottom:1px solid var(--border);z-index:10}\n.brand{display:flex;align-items:center;gap:10px}\n.logo{width:40px;height:40px;border-radius:14px;background:var(--grad);display:grid;place-items:center;font-weight:800;font-size:20px;color:#fff;box-shadow:0 6px 20px rgba(139,108,255,.45),var(--shine)}\n.topbar .brand-name{font-weight:800;font-size:16px}\n.brand-sub{font-size:11px;color:var(--muted);margin-top:2px}\n.topbar-right{display:flex;align-items:center;gap:6px}\n.snow-toggle{width:30px;height:30px;flex-shrink:0;border-radius:50%;border:1px solid var(--border);background:var(--card2);color:var(--muted);display:grid;place-items:center;cursor:pointer;transition:background .2s,color .2s,border-color .2s,box-shadow .2s,transform .15s}\n.snow-toggle:active{transform:scale(.92)}\n.snow-toggle.active{background:linear-gradient(135deg,rgba(125,211,252,.35),rgba(79,224,247,.25));border-color:rgba(165,228,255,.55);color:#e6f6ff;box-shadow:0 0 14px rgba(125,211,252,.35),var(--shine)}\n.lang-switcher{display:flex;align-items:center;gap:2px;padding:3px;border-radius:999px;background:var(--card2);border:1px solid var(--border)}\n.lang-btn{border:0;background:none;color:var(--muted);font-size:10px;font-weight:800;padding:4px 7px;border-radius:999px;cursor:pointer;transition:background .2s,color .2s}\n.lang-btn.active{background:var(--grad);color:#fff}\n.profile-lang-row{display:flex;gap:8px;margin-top:10px}\n.profile-lang-row .lang-btn{flex:1;padding:9px 8px;font-size:12px;border:1px solid var(--border);background:var(--card2);border-radius:12px}\n.profile-lang-row .lang-btn.active{border-color:transparent}\n.balance-chip{background:rgba(69,224,154,.12);border:1px solid rgba(69,224,154,.3);color:var(--good);padding:6px 10px;border-radius:999px;font-size:11px;font-weight:700;white-space:nowrap}\n.avatar{width:34px;height:34px;flex-shrink:0;border-radius:50%;background:var(--card2);border:1px solid var(--border);display:grid;place-items:center;font-size:13px;font-weight:700;color:var(--accent2);overflow:hidden}\n\n/* View */\nmain#view{flex:1;overflow-y:auto;padding:16px;padding-bottom:calc(104px + var(--safe-bottom));scrollbar-width:none}\nmain#view::-webkit-scrollbar{display:none}\n\n/* Glass menu */\n.bottomnav{position:absolute;left:12px;right:12px;bottom:calc(12px + var(--safe-bottom));display:flex;gap:4px;padding:6px;border-radius:26px;background:var(--glass);backdrop-filter:var(--blur);-webkit-backdrop-filter:var(--blur);border:1px solid var(--border);box-shadow:0 16px 40px rgba(0,0,0,.45),var(--shine);z-index:10}\n.navbtn{flex:1;min-width:0;display:flex;flex-direction:column;align-items:center;gap:3px;padding:9px 2px;border:0;border-radius:20px;background:none;color:var(--muted);font-size:10px;font-weight:600;cursor:pointer;transition:color .25s,background .25s,box-shadow .25s}\n.navbtn.active{color:#fff;background:linear-gradient(135deg,rgba(139,108,255,.45),rgba(79,224,247,.25));box-shadow:var(--shine),0 4px 16px rgba(139,108,255,.3)}\n.navicon{line-height:1;transition:transform .25s}\n.navbtn.active .navicon{transform:translateY(-1px) scale(1.12)}\n\n/* Cards */\n.product,.order-card,.admin-card,.stat-card,.admin-item,.brand-card,.searchbar,.cat-chip{background:var(--card);border:1px solid var(--border);box-shadow:var(--shine)}\n\n/* Hero */\n.hero,.admin-hero{position:relative;overflow:hidden;border-radius:26px;border:1px solid var(--border);box-shadow:var(--shine);background:linear-gradient(135deg,rgba(139,108,255,.35),rgba(79,224,247,.12))}\n.hero{padding:22px 20px;margin-bottom:20px}\n.hero h1{font-size:24px;font-weight:800;line-height:1.18;letter-spacing:-.02em}\n.hero p{color:#c3c7df;font-size:13px;line-height:1.5;margin-top:8px}\n.hero .cta{margin-top:14px;display:inline-flex;align-items:center;gap:8px;background:#fff;color:#161233;border:0;padding:10px 18px;border-radius:999px;font-weight:800;font-size:13px;cursor:pointer}\n.hero-banner{position:relative;display:flex;align-items:center;justify-content:space-between;width:100%;height:126px;padding:12px 14px;margin:0 0 18px;border:1px solid rgba(167,139,250,.45);border-radius:16px;overflow:hidden;cursor:pointer;text-align:left;background:linear-gradient(125deg,#18083a 0%,#3a1078 48%,#1e1b6e 76%,#06b6d4 100%);box-shadow:0 10px 28px rgba(109,40,217,.42),0 2px 10px rgba(0,0,0,.5),inset 0 1px 0 rgba(255,255,255,.22);transition:transform .16s ease,box-shadow .2s ease}\n.hero-banner:hover{box-shadow:0 14px 34px rgba(139,92,246,.55),0 4px 14px rgba(0,0,0,.55),inset 0 1px 0 rgba(255,255,255,.3)}\n.hero-banner:active{transform:scale(.985)}\n.hero-banner-bg{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;object-position:center 46%;pointer-events:none;z-index:0}\n.hero-banner-scrim{position:absolute;inset:0;background:linear-gradient(90deg,rgba(12,5,32,.9) 0%,rgba(28,8,64,.72) 48%,rgba(16,8,48,.18) 76%,rgba(8,6,28,.08) 100%);pointer-events:none;z-index:1}\n.hero-banner-copy{position:relative;z-index:2;display:flex;flex-direction:column;align-items:flex-start;justify-content:center;gap:2px;max-width:66%;min-width:0}\n.hero-banner-kicker{font-size:10px;font-weight:800;font-style:italic;letter-spacing:.1em;text-transform:uppercase;color:#e9d5ff;text-shadow:0 2px 8px rgba(0,0,0,.7)}\n.hero-banner-title{display:flex;flex-direction:column;line-height:.96;font-size:21px;font-weight:800;font-style:italic;text-transform:uppercase;letter-spacing:-.02em;color:#fff;transform:skewX(-6deg);text-shadow:0 3px 12px rgba(0,0,0,.85),0 0 18px rgba(139,92,246,.65)}\n.hero-banner-title .accent{background:linear-gradient(90deg,#ffffff 0%,#67e8f9 60%,#c084fc 100%);-webkit-background-clip:text;background-clip:text;-webkit-text-fill-color:transparent;filter:drop-shadow(0 2px 8px rgba(0,0,0,.8))}\n.hero-banner-cta{margin-top:6px;display:inline-flex;align-items:center;gap:5px;padding:4px 13px;border-radius:8px;transform:skewX(-12deg);background:linear-gradient(90deg,#7c3aed 0%,#a855f7 55%,#ec4899 100%);border:1px solid rgba(255,255,255,.35);box-shadow:0 4px 14px rgba(168,85,247,.55);font-size:10.5px;font-weight:800;letter-spacing:.06em;text-transform:uppercase;color:#fff}\n.hero-banner-cta span{display:inline-block;transform:skewX(12deg)}\n.hero-banner-mark{position:relative;z-index:2;flex-shrink:0;width:58px;height:58px;margin-right:4px;border-radius:18px;display:grid;place-items:center;transform:rotate(-8deg);background:linear-gradient(135deg,rgba(124,58,237,.92) 0%,rgba(59,130,246,.88) 55%,rgba(34,211,238,.92) 100%);border:2px solid rgba(255,255,255,.55);box-shadow:0 0 26px rgba(79,224,247,.65),0 8px 20px rgba(0,0,0,.55),inset 0 2px 0 rgba(255,255,255,.45);font-size:32px;font-weight:800;font-style:italic;color:#fff;text-shadow:0 3px 10px rgba(0,0,0,.45)}\n\n/* Section */\n.section{margin-bottom:22px}\n.section-head{display:flex;align-items:center;justify-content:space-between;margin-bottom:12px}\n.section-title{font-size:17px;font-weight:800}\n.section-link{font-size:12px;font-weight:600;color:var(--accent2);background:none;border:0;cursor:pointer}\n\n/* Categories */\n.cat-row{display:flex;gap:8px;overflow-x:auto;padding-bottom:4px;scrollbar-width:none}\n.cat-row::-webkit-scrollbar{display:none}\n.cat-chip{flex:0 0 auto;display:flex;align-items:center;gap:8px;padding:10px 15px;border-radius:999px;cursor:pointer;white-space:nowrap;font-size:13px;font-weight:600;color:var(--text);transition:background .2s,border-color .2s}\n.cat-chip.active{background:var(--grad);border-color:transparent;color:#fff}\n.cat-chip .dot{width:7px;height:7px;border-radius:50%;background:var(--accent2)}\n.cat-chip.active .dot{background:#fff}\n\n/* Brand grid */\n.brand-grid{display:grid;grid-template-columns:repeat(2,1fr);gap:12px}\n.brand-card{display:flex;flex-direction:column;gap:9px;padding:9px 9px 13px;border-radius:var(--radius);cursor:pointer;transition:transform .15s,border-color .2s}\n.brand-card:hover{border-color:var(--accent)}\n.brand-card:active{transform:scale(.97)}\n.brand-logo{width:100%;aspect-ratio:4/3;border-radius:14px;background:var(--card2);overflow:hidden;display:grid;place-items:center}\n.brand-name{font-weight:700;font-size:14px;line-height:1.25}\n.brand-meta{font-size:11px;color:var(--muted)}\n.brand-hero{width:100%;aspect-ratio:16/9;border-radius:26px;overflow:hidden;margin-bottom:14px;background:var(--card)}\n\n/* Search */\n.searchbar{display:flex;align-items:center;gap:10px;border-radius:999px;padding:12px 16px;margin-bottom:14px}\n.searchbar:focus-within{border-color:var(--accent)}\n.searchbar input{flex:1;background:none;border:0;outline:0;color:var(--text);font-size:16px}\ninput::placeholder{color:var(--muted)}\n\n/* Product */\n.product{border-radius:var(--radius);padding:15px;margin-bottom:12px}\n.product-head{display:flex;gap:12px;align-items:center;margin-bottom:12px}\n.product-img{width:60px;height:60px;flex-shrink:0;border-radius:16px;background:var(--card2);overflow:hidden;display:grid;place-items:center}\n.product-title{font-weight:800;font-size:15px}\n.product-sub{font-size:12px;color:var(--muted);margin-top:2px}\n.sku-list,.admin-list{display:flex;flex-direction:column;gap:8px}\n.sku{display:flex;align-items:center;justify-content:space-between;background:var(--card2);border:1px solid var(--border);border-radius:var(--radius-sm);padding:12px 14px;cursor:pointer;transition:border-color .2s,background .2s}\n.sku:hover{border-color:var(--accent);background:rgba(139,108,255,.15)}\n.sku-name{font-weight:700;font-size:14px}\n.sku-price{font-weight:800;color:var(--accent2)}\n.sku-retail{font-size:11px;color:var(--muted);text-decoration:line-through;margin-left:6px}\n\n/* Form */\n.field{margin-bottom:14px}\n.field label{display:block;font-size:12px;font-weight:600;color:var(--muted);margin-bottom:6px}\n.field input,.field select,.admin-input{background:var(--card2);border:1px solid var(--border);border-radius:var(--radius-sm);color:var(--text);outline:0;transition:border-color .2s,box-shadow .2s}\n.field input,.field select{width:100%;padding:13px 15px;font-size:16px}\n.field select option{background:var(--bg2)}\n.field input:focus,.field select:focus,.admin-input:focus{border-color:var(--accent);box-shadow:0 0 0 3px rgba(139,108,255,.25)}\n.btn,.admin-btn{border:0;font-weight:700;cursor:pointer;transition:transform .1s,opacity .2s}\n.btn{width:100%;border-radius:15px;padding:13px 16px;font-size:14px}\n.btn:active,.admin-btn:active{transform:scale(.98)}\n.btn-primary,.admin-btn-primary{background:var(--grad);color:#fff;box-shadow:0 8px 24px rgba(139,108,255,.3),var(--shine)}\n.btn-secondary,.admin-btn-secondary{background:var(--card2);color:var(--text);border:1px solid var(--border)}\n.btn:disabled,.admin-btn:disabled{opacity:.5;cursor:not-allowed}\n\n/* Validate */\n.validate-result{padding:12px 14px;border-radius:16px;margin-bottom:14px;font-size:13px;border:1px solid var(--border);background:var(--card);animation:valPopIn .32s cubic-bezier(.22,1,.36,1)}\n.validate-result.invalid{color:var(--bad);border-color:rgba(255,115,115,.35);background:linear-gradient(135deg,rgba(255,115,115,.14),rgba(255,115,115,.04));display:flex;align-items:center;gap:10px}\n.validate-result.error{color:var(--warn);border-color:rgba(255,204,102,.32);background:linear-gradient(135deg,rgba(255,204,102,.12),rgba(255,204,102,.03))}\n.validate-result.unsupported{color:var(--muted);background:var(--card2)}\n.val-card{position:relative;overflow:hidden;display:flex;align-items:center;gap:12px;padding:13px 14px;margin-bottom:14px;border-radius:18px;background:linear-gradient(135deg,rgba(69,224,154,.16),rgba(79,224,247,.08) 60%,rgba(139,108,255,.08));border:1px solid rgba(69,224,154,.4);box-shadow:0 10px 26px rgba(69,224,154,.12),inset 0 1px 0 rgba(255,255,255,.16);animation:valPopIn .35s cubic-bezier(.22,1,.36,1)}\n.val-card::after{content:'';position:absolute;inset:0;background:linear-gradient(105deg,transparent 30%,rgba(255,255,255,.16) 50%,transparent 70%);transform:translateX(-110%);animation:valShimmer .9s ease .12s forwards;pointer-events:none}\n.val-avatar-wrap{position:relative;flex-shrink:0;width:44px;height:44px}\n.val-avatar{width:44px;height:44px;border-radius:14px;background:linear-gradient(135deg,#34d399 0%,#10b981 55%,#06b6d4 100%);color:#fff;display:grid;place-items:center;border:1.5px solid rgba(255,255,255,.35);box-shadow:0 8px 20px rgba(16,185,129,.35),0 0 0 4px rgba(69,224,154,.12),inset 0 1px 0 rgba(255,255,255,.45)}\n.val-avatar svg path{stroke-dasharray:26;stroke-dashoffset:26;animation:valDrawCheck .42s cubic-bezier(.22,1,.36,1) .12s forwards}\n.val-info{min-width:0;flex:1}\n.val-kicker{display:inline-flex;align-items:center;gap:5px;font-size:10px;font-weight:800;letter-spacing:.08em;text-transform:uppercase;color:var(--good)}\n.val-kicker-dot{width:6px;height:6px;border-radius:50%;background:var(--good);box-shadow:0 0 8px var(--good)}\n.val-name{margin-top:2px;font-size:15px;font-weight:800;color:#fff;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}\n.val-meta{margin-top:2px;font-size:12px;color:#bdd5d1;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}\n.val-status-icon{flex-shrink:0;width:28px;height:28px;border-radius:10px;background:rgba(255,115,115,.16);color:var(--bad);display:grid;place-items:center}\n@keyframes valPopIn{from{opacity:0;transform:translateY(8px) scale(.97)}to{opacity:1;transform:translateY(0) scale(1)}}\n@keyframes valShimmer{to{transform:translateX(120%)}}\n@keyframes valDrawCheck{to{stroke-dashoffset:0}}\n\n/* Orders */\n.order-card{border-radius:var(--radius);padding:14px;margin-bottom:10px}\n.order-head{display:flex;justify-content:space-between;align-items:center;gap:10px;margin-bottom:6px}\n.order-title{font-weight:700;font-size:14px}\n.order-status{font-size:11px;font-weight:700;padding:4px 9px;border-radius:999px}\n.status-paid,.status-processing{background:rgba(255,204,102,.15);color:var(--warn)}\n.status-delivered{background:rgba(69,224,154,.15);color:var(--good)}\n.status-failed{background:rgba(255,115,115,.15);color:var(--bad)}\n.order-meta{font-size:12px;color:var(--muted)}\n.order-code{margin-top:10px;padding:11px;background:var(--card2);border:1px dashed var(--accent);border-radius:12px;font-family:monospace;font-size:13px;word-break:break-all;color:var(--accent2)}\n\n/* Profile */\n.profile-card{display:grid;grid-template-columns:auto minmax(0,1fr);column-gap:12px;align-items:center;padding:14px;margin-bottom:12px;border-radius:var(--radius);border:1px solid var(--border);box-shadow:var(--shine);background:linear-gradient(135deg,rgba(139,108,255,.22),rgba(79,224,247,.1))}\n.profile-card>*{grid-column:1/-1}\n.profile-card>.profile-avatar{grid-column:1;grid-row:span 2;width:52px;height:52px;border-radius:50%;background:var(--grad);display:grid;place-items:center;overflow:hidden;font-size:20px;font-weight:800;color:#fff;box-shadow:0 4px 14px rgba(139,108,255,.35),var(--shine)}\n.profile-card>.profile-name{grid-column:2;align-self:end;font-size:16px;font-weight:800;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}\n.profile-card>.profile-username{grid-column:2;align-self:start;margin-top:2px;font-size:12px;color:var(--muted)}\n.profile-meta{display:grid;gap:6px;margin-top:12px}\n.profile-row{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:9px 12px;border-radius:12px;background:rgba(255,255,255,.06);border:1px solid var(--border)}\n.profile-row .label{font-size:12px;font-weight:600;color:var(--muted)}\n.profile-row .value{font-size:13px;font-weight:800;color:var(--accent2)}\n.profile-links{display:flex;flex-direction:column;gap:8px}\n.profile-link-row{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:12px 14px;border-radius:16px;background:var(--card);border:1px solid var(--border);box-shadow:var(--shine);color:var(--text);text-decoration:none;transition:border-color .2s,background .2s,transform .12s}\n.profile-link-row:hover{border-color:var(--accent);background:var(--card2)}\n.profile-link-row:active{transform:scale(.98)}\n.profile-link-left{display:flex;align-items:center;gap:10px;min-width:0}\n.profile-link-icon{width:36px;height:36px;flex-shrink:0;border-radius:12px;background:var(--card2);border:1px solid var(--border);display:grid;place-items:center;font-size:17px}\n.profile-link-title{font-size:13px;font-weight:700}\n.profile-link-sub{font-size:12px;color:var(--accent2);font-weight:600;margin-top:1px}\n.profile-link-arrow{color:var(--muted);font-size:18px;font-weight:700;flex-shrink:0}\n\n/* Empty / loading */\n.empty{text-align:center;padding:44px 20px;color:var(--muted)}\n.empty .emoji{font-size:42px;margin-bottom:10px}\n.spinner{width:30px;height:30px;border:3px solid var(--border);border-top-color:var(--accent2);border-radius:50%;animation:spin .8s linear infinite;margin:40px auto}\n@keyframes spin{to{transform:rotate(360deg)}}\n\n/* Modal + toast */\n.modal{position:fixed;inset:0;z-index:100;display:flex;align-items:flex-end;justify-content:center}\n.modal-backdrop{position:absolute;inset:0;background:rgba(3,4,10,.6);backdrop-filter:blur(6px);-webkit-backdrop-filter:blur(6px)}\n.modal-sheet{position:relative;width:100%;max-width:480px;max-height:92vh;overflow-y:auto;padding:12px 18px calc(24px + var(--safe-bottom));border-radius:28px 28px 0 0;background:rgba(19,22,42,.88);backdrop-filter:var(--blur);-webkit-backdrop-filter:var(--blur);border-top:1px solid var(--border);animation:slideUp .28s ease}\n@keyframes slideUp{from{transform:translateY(100%)}to{transform:translateY(0)}}\n.modal-handle{width:42px;height:4px;border-radius:2px;background:rgba(255,255,255,.2);margin:0 auto 16px}\n.toast{position:fixed;left:50%;bottom:calc(100px + var(--safe-bottom));transform:translateX(-50%);width:max-content;max-width:90%;padding:11px 18px;border-radius:999px;background:var(--glass);backdrop-filter:var(--blur);-webkit-backdrop-filter:var(--blur);border:1px solid var(--border);font-size:13px;z-index:200}\n\n/* Admin */\n.admin-hero{padding:18px;margin-bottom:16px}\n.admin-hero h2{font-size:20px;font-weight:800}\n.admin-hero p{color:#c3c7df;font-size:12px;margin-top:4px}\n.stat-grid{display:grid;grid-template-columns:repeat(2,1fr);gap:10px;margin-bottom:16px}\n.stat-card{display:flex;flex-direction:column;gap:4px;padding:14px;border-radius:16px}\n.stat-label{font-size:11px;font-weight:600;color:var(--muted)}\n.stat-value{font-size:18px;font-weight:800;color:var(--accent2)}\n.stat-sub{font-size:10px;color:var(--muted)}\n.admin-card{border-radius:var(--radius);padding:14px;margin-bottom:10px}\n.admin-card-head{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:10px}\n.admin-card-title{font-weight:800;font-size:14px}\n.admin-badge{font-size:10px;font-weight:700;padding:4px 9px;border-radius:999px;background:rgba(139,108,255,.18);color:var(--accent2)}\n.admin-row{display:flex;gap:8px;align-items:center}\n.admin-input{flex:1;min-width:0;padding:11px 12px;font-size:13px}\n.admin-btn{border-radius:12px;padding:11px 15px;font-size:13px}\n.admin-item{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:12px;border-radius:14px;font-size:13px}\n.admin-item .meta{color:var(--muted);font-size:11px}\n\n/* Top-up modal (ATM flow + large card number) */\n.topup-back{display:inline-flex;align-items:center;gap:6px;background:none;border:0;color:var(--accent2);font-size:13px;font-weight:700;padding:2px 0;margin-bottom:10px;cursor:pointer}\n.topup-method-btn{width:100%;display:flex;align-items:center;gap:12px;text-align:left;padding:14px;border-radius:16px;border:1px solid var(--border);background:var(--card2);color:var(--text);cursor:pointer;transition:border-color .2s,background .2s,transform .12s;margin-bottom:10px}\n.topup-method-btn:hover{border-color:var(--accent);background:rgba(139,108,255,.16)}\n.topup-method-btn:active{transform:scale(.98)}\n.topup-method-icon{width:44px;height:44px;flex-shrink:0;border-radius:14px;background:var(--grad);display:grid;place-items:center;font-size:22px;box-shadow:0 6px 16px rgba(139,108,255,.3),var(--shine)}\n.topup-method-title{font-size:15px;font-weight:800}\n.topup-method-sub{font-size:12px;color:var(--muted);margin-top:2px}\n.topup-method-arrow{margin-left:auto;color:var(--muted);font-size:18px;font-weight:700}\n.topup-presets{display:grid;grid-template-columns:repeat(2,1fr);gap:8px;margin-bottom:14px}\n.topup-preset{padding:10px 8px;border-radius:12px;border:1px solid var(--border);background:var(--card2);color:var(--text);font-size:13px;font-weight:700;cursor:pointer;transition:border-color .2s,background .2s}\n.topup-preset:hover,.topup-preset.active{border-color:var(--accent2);background:rgba(79,224,247,.16);color:#fff}\n.topup-card{padding:16px;border-radius:18px;background:linear-gradient(135deg,rgba(139,108,255,.28),rgba(79,224,247,.16));border:1px solid rgba(139,108,255,.45);box-shadow:0 10px 26px rgba(0,0,0,.28),var(--shine);margin-bottom:14px}\n.topup-card-label{font-size:11px;font-weight:700;color:#c9d3f5;text-transform:uppercase;letter-spacing:.06em}\n.topup-card-number{margin-top:8px;font-family:'SFMono-Regular',Consolas,'Liberation Mono',monospace;font-size:22px;font-weight:800;letter-spacing:.08em;color:#fff;font-variant-numeric:tabular-nums;word-spacing:2px;user-select:all;text-shadow:0 2px 10px rgba(79,224,247,.3)}\n.topup-copy-btn{margin-top:10px;width:100%;padding:10px 12px;border-radius:12px;border:1px solid rgba(255,255,255,.2);background:rgba(255,255,255,.1);color:#fff;font-size:13px;font-weight:700;cursor:pointer;transition:background .2s,border-color .2s}\n.topup-copy-btn:active{transform:scale(.98)}\n.topup-copy-btn.copied{background:rgba(69,224,154,.22);border-color:rgba(69,224,154,.5);color:var(--good)}\n.topup-card-meta{display:flex;justify-content:space-between;align-items:center;gap:8px;margin-top:12px;padding-top:10px;border-top:1px solid rgba(255,255,255,.12);font-size:12px;color:#dfe4fa}\n.topup-card-meta b{color:var(--accent2);font-weight:800;font-size:13px}\n.topup-file-input{width:100%;padding:12px;border-radius:14px;border:1px dashed var(--accent);background:var(--card2);color:var(--muted);font-size:13px;cursor:pointer}\n\n/* December Snowfall */\n.snow-layer{position:fixed;inset:0;pointer-events:none;overflow:hidden;z-index:35;transition:opacity .35s ease}\n.snowflake{position:absolute;top:-28px;color:#eaf6ff;opacity:.85;user-select:none;will-change:transform;text-shadow:0 0 6px rgba(150,220,255,.65);animation-name:snowFall;animation-timing-function:linear;animation-iteration-count:infinite}\n.snowflake.dot{border-radius:50%;background:radial-gradient(circle,#fff 0%,#cbe9ff 65%,rgba(203,233,255,0) 100%);text-shadow:none}\n@keyframes snowFall{\n  0%{transform:translate3d(0,-32px,0) rotate(0deg)}\n  50%{transform:translate3d(var(--sway,18px),52vh,0) rotate(180deg)}\n  100%{transform:translate3d(calc(var(--sway,18px) * -0.4),108vh,0) rotate(360deg)}\n}\n.wallet-card{position:relative;overflow:visible;margin-top:8px}\n.snow-cap{position:absolute;left:10px;right:10px;width:calc(100% - 20px);pointer-events:none;z-index:2;filter:drop-shadow(0 2px 6px rgba(165,220,255,.35));transition:opacity .3s ease}\n.snow-cap-wallet{top:-10px;height:18px}\n.snow-cap-nav{top:-11px;height:18px;left:18px;right:18px;width:calc(100% - 36px)}\nbody.snow-off .snow-layer,body.snow-off .snow-cap{opacity:0;visibility:hidden}\n\n/* Online Chat */\n.chat-head{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:12px}\n.chat-title-wrap{min-width:0}\n.chat-title{font-size:17px;font-weight:800;display:flex;align-items:center;gap:8px}\n.chat-sub{font-size:12px;color:var(--muted);margin-top:2px}\n.chat-refresh-btn{flex-shrink:0;width:36px;height:36px;border-radius:12px;border:1px solid var(--border);background:var(--card2);color:var(--accent2);font-size:16px;display:grid;place-items:center;cursor:pointer;transition:background .2s,border-color .2s,transform .15s}\n.chat-refresh-btn:active{transform:scale(.92)}\n.chat-box{display:flex;flex-direction:column;gap:10px}\n.chat-list{display:flex;flex-direction:column;gap:9px;min-height:220px;max-height:52vh;overflow-y:auto;padding:12px;border-radius:18px;background:rgba(9,11,22,.6);border:1px solid var(--border);scrollbar-width:thin}\n.chat-empty{margin:auto;text-align:center;color:var(--muted);font-size:13px;line-height:1.5;padding:24px 12px}\n.chat-empty .emoji{font-size:32px;margin-bottom:6px}\n.chat-bubble{max-width:82%;padding:10px 13px;border-radius:16px;font-size:13px;line-height:1.45;word-break:break-word;white-space:pre-wrap;animation:valPopIn .22s ease}\n.chat-bubble.user{align-self:flex-end;background:var(--grad);color:#fff;border-bottom-right-radius:6px;box-shadow:0 6px 16px rgba(139,108,255,.28)}\n.chat-bubble.admin{align-self:flex-start;background:var(--card2);border:1px solid var(--border);color:var(--text);border-bottom-left-radius:6px}\n.chat-meta{display:flex;align-items:center;justify-content:space-between;gap:10px;font-size:10px;font-weight:700;opacity:.78;margin-bottom:3px}\n.chat-bubble.user .chat-meta{color:rgba(255,255,255,.88)}\n.chat-bubble.admin .chat-meta{color:var(--accent2)}\n.chat-form{display:flex;align-items:flex-end;gap:8px;margin-top:2px}\n.chat-input{flex:1;min-width:0;min-height:44px;max-height:110px;resize:none;padding:11px 13px;border-radius:14px;border:1px solid var(--border);background:var(--card2);color:var(--text);font-family:inherit;font-size:15px;line-height:1.35;outline:0;transition:border-color .2s,box-shadow .2s}\n.chat-input:focus{border-color:var(--accent);box-shadow:0 0 0 3px rgba(139,108,255,.25)}\n.chat-send-btn{flex-shrink:0;height:44px;padding:0 16px;border:0;border-radius:14px;background:var(--grad);color:#fff;font-size:13px;font-weight:800;cursor:pointer;box-shadow:0 6px 18px rgba(139,108,255,.3),var(--shine);transition:transform .12s,opacity .2s}\n.chat-send-btn:active{transform:scale(.96)}\n.chat-send-btn:disabled{opacity:.5;cursor:not-allowed}\n.chat-note{font-size:11px;color:var(--muted);text-align:center;min-height:15px}\n.profile-link-btn{width:100%;font-family:inherit;text-align:left;cursor:pointer}\n\n@media (prefers-reduced-motion:reduce){.modal-sheet,.snowflake,.validate-result,.val-card,.val-card::after,.val-avatar svg path,.chat-bubble{animation:none}.val-avatar svg path{stroke-dashoffset:0}.navbtn,.navicon,.brand-card,.btn,.snow-toggle{transition:none}.snow-layer{display:none}}"

APP_JS = "const tg = window.Telegram?.WebApp;\nif (tg) { tg.ready(); tg.expand(); tg.enableClosingConfirmation?.(); }\n\nconst API = '/api';\nconst UZS_RATE = 12800;\n\n// ---------- i18n (UZ / RU / EN) ----------\nconst SUPPORTED_LANGS = ['uz', 'ru', 'en'];\nconst I18N = {\n  uz: {\n    brand_sub: \"O'yin donati va kartalar\",\n    nav_home: \"Asosiy\",\n    nav_catalog: \"Katalog\",\n    nav_orders: \"Buyurtmalar\",\n    nav_profile: \"Profil\",\n    nav_admin: \"Admin\",\n    hero_title: \"O'yiningizni soniyalarda to'ldiring ⚡\",\n    hero_sub: \"PUBG, Free Fire, Mobile Legends, Steam, Telegram Stars va boshqalar.\",\n    hero_cta: \"Katalogni ko'rish →\",\n    wallet_title: \"💳 Hamyon\",\n    topup_btn: \"Hisobni to'ldirish\",\n    categories: \"Kategoriyalar\",\n    cat_all: \"Barchasi\",\n    cat_topups: \"Top-Up\",\n    cat_giftcards: \"Sovg'a kartalar\",\n    popular: \"Mashhur\",\n    see_all: \"Barchasi\",\n    search_ph: \"O'yin yoki karta qidirish...\",\n    no_results: \"Hech narsa topilmadi\",\n    product_one: \"mahsulot\",\n    product_many: \"mahsulot\",\n    no_products: \"Mahsulotlar mavjud emas\",\n    price_not_set: \"Narx belgilanmagan\",\n    price_label: \"Narx\",\n    qty_label: \"Miqdor\",\n    amount_label: \"Summa (USD\",\n    unit_suffix: \"/dona\",\n    amount_kind: \"Summa\",\n    check_id: \"ID tekshirish\",\n    checking: \"Tekshirilmoqda...\",\n    order_now: \"Buyurtma berish\",\n    placing_order: \"Yuborilmoqda...\",\n    enter_username: \"Telegram @username kiriting\",\n    enter_player_id: \"O'yinchi ID kiriting\",\n    enter_field: \"Kiriting:\",\n    val_valid: \"Topildi\",\n    val_verified_label: \"Tasdiqlangan akkaunt\",\n    val_id_label: \"ID\",\n    val_server_label: \"Server\",\n    val_invalid: \"Topilmadi / noto'g'ri\",\n    val_error: \"⚠️ Tekshirib bo'lmadi (qayta urinib ko'ring)\",\n    val_unsupported: \"ℹ️ Bu o'yin uchun ID tekshiruvi yo'q\",\n    val_try: \"Sinab ko'ring:\",\n    order_placed_toast: \"Buyurtma qabul qilindi! 🎉\",\n    order_placed_title: \"Buyurtma berildi\",\n    status_label: \"Holat\",\n    order_id_label: \"Buyurtma ID\",\n    view_orders: \"Buyurtmalarni ko'rish\",\n    no_orders: \"Hali buyurtmalar yo'q.<br>Katalogdan xarid qiling!\",\n    open_from_tg: \"Buyurtmalarni ko'rish uchun ilovani Telegram orqali oching.\",\n    code_label: \"Kod\",\n    open_link: \"Yetkazib berish havolasi\",\n    created_label: \"Yaratilgan\",\n    delivered_label: \"Yetkazilgan\",\n    reason_label: \"Sabab\",\n    close: \"Yopish\",\n    admin_required: \"Admin ruxsati talab qilinadi.\",\n    admin_title: \"🛠 Admin Panel\",\n    admin_sub: \"Foydalanuvchilar, balans, narxlar va buyurtmalarni boshqarish\",\n    stat_users: \"👥 Foydalanuvchilar\",\n    stat_orders: \"📦 Buyurtmalar\",\n    stat_revenue: \"💵 Tushum\",\n    stat_status: \"📊 Holatlar\",\n    admin_topup: \"💰 Balans to'ldirish\",\n    by_tg_id: \"Telegram ID bo'yicha\",\n    amount_usd: \"Summa (USD)\",\n    add_balance: \"Balans qo'shish\",\n    enter_tid_amt: \"Telegram ID va summani kiriting\",\n    balance_updated: \"Balans yangilandi\",\n    admin_prices: \"🏷 Mahsulot narxlari\",\n    editable: \"tahrirlanadi\",\n    edited: \"o'zgartirilgan\",\n    unit_price_usd: \"Birlik narxi (USD)\",\n    price_usd: \"Narx (USD)\",\n    save: \"Saqlash\",\n    price_saved: \"Narx saqlandi\",\n    recent_users: \"👥 Oxirgi foydalanuvchilar\",\n    no_users: \"Foydalanuvchilar yo'q\",\n    recent_orders: \"📦 Oxirgi buyurtmalar\",\n    no_orders_short: \"Buyurtmalar yo'q\",\n    topup_title: \"Hisobni to'ldirish\",\n    topup_sub: \"To'ldirish usulini tanlang\",\n    topup_atm_title: \"Bankomatdan to'ldirish\",\n    topup_atm_sub: \"Karta raqamiga to'lab chek yuboring\",\n    topup_amount_step_sub: \"To'ldirmoqchi bo'lgan summani kiriting\",\n    topup_amount_label: \"Summa (so'm)\",\n    topup_continue: \"Davom etish →\",\n    topup_pay: \"To'lash\",\n    topup_back: \"← Orqaga\",\n    topup_change_amt: \"← Summani o'zgartirish\",\n    topup_card_title: \"To'lov uchun karta raqami\",\n    topup_copy: \"Karta raqamini nusxalash\",\n    topup_copied: \"Nusxalandi ✓\",\n    enter_amount: \"Summa kiriting\",\n    amount_line: \"Summa\",\n    card_line: \"Karta\",\n    name_line: \"Ism\",\n    upload_hint: \"To'lov qilgach chek rasmini tanlab yuboring.\",\n    upload_btn: \"Chekni yuborish\",\n    uploading: \"Yuklanmoqda...\",\n    select_image: \"Rasm tanlang\",\n    image_too_big: \"Rasm 10MB dan kichik bo'lsin\",\n    receipt_sent: \"Chek adminga yuborildi ✅\",\n    guest: \"Mehmon\",\n    language: \"Til\",\n    about_title: \"Zenvoria haqida\",\n    about_text: \"Zenvoria — o'yinlarga donat, sovg'a kartalari va Telegram Stars/Premium ni tez va xavfsiz xarid qilish platformasi. 24/7 tezkor yetkazib berish va qulay to'lovlar.\",\n    our_website: \"Bizning veb-sayt\",\n    contact_operator: \"Operator bilan bog'lanish\",\n    close_app: \"Ilovani yopish\",\n    som: \"so'm\",\n    lang_toast: \"Til: O'zbekcha 🇺🇿\",\n    snow_on: \"Qor yoqildi ❄️\",\n    snow_off: \"Qor o'chirildi\",\n    online_chat: \"Online chat\",\n    online_chat_sub: \"Admin bilan tezkor aloqa\",\n    chat_title: \"Online chat\",\n    chat_sub: \"Xabaringiz to'g'ridan-to'g'ri admin botiga yuboriladi\",\n    chat_empty: \"Savolingiz bormi? Quyida xabar yozing — admin tez orada javob beradi.\",\n    chat_placeholder: \"Xabar yozing...\",\n    chat_send: \"Yuborish\",\n    chat_sending: \"Yuborilmoqda...\",\n    chat_sent: \"Xabar adminga yuborildi ✅\",\n    chat_admin_label: \"Admin\",\n    chat_you_label: \"Siz\",\n    chat_need_text: \"Xabar matnini kiriting\",\n    chat_refresh: \"Yangilash\",\n    banner_kicker: \"RASMIY • 24/7\",\n    banner_line1: \"O‘YINLARGA\",\n    banner_line2: \"TEZKOR DONAT\",\n    banner_cta: \"XARID QILING\",\n  },\n  ru: {\n    brand_sub: \"Донат игр и карты\",\n    nav_home: \"Главная\",\n    nav_catalog: \"Каталог\",\n    nav_orders: \"Заказы\",\n    nav_profile: \"Профиль\",\n    nav_admin: \"Админ\",\n    hero_title: \"Пополняйте игры за секунды ⚡\",\n    hero_sub: \"PUBG, Free Fire, Mobile Legends, Steam, Telegram Stars и другое.\",\n    hero_cta: \"Открыть каталог →\",\n    wallet_title: \"💳 Кошелёк\",\n    topup_btn: \"Пополнить баланс\",\n    categories: \"Категории\",\n    cat_all: \"Все\",\n    cat_topups: \"Пополнения\",\n    cat_giftcards: \"Подарочные карты\",\n    popular: \"Популярное\",\n    see_all: \"Все\",\n    search_ph: \"Поиск игр и карт...\",\n    no_results: \"Ничего не найдено\",\n    product_one: \"товар\",\n    product_many: \"товаров\",\n    no_products: \"Нет доступных товаров\",\n    price_not_set: \"Цена не указана\",\n    price_label: \"Цена\",\n    qty_label: \"Количество\",\n    amount_label: \"Сумма (USD\",\n    unit_suffix: \"/шт\",\n    amount_kind: \"Сумма\",\n    check_id: \"Проверить ID\",\n    checking: \"Проверка...\",\n    order_now: \"Заказать\",\n    placing_order: \"Оформление...\",\n    enter_username: \"Введите Telegram @username\",\n    enter_player_id: \"Введите ID игрока\",\n    enter_field: \"Введите:\",\n    val_valid: \"Найден\",\n    val_verified_label: \"Аккаунт подтверждён\",\n    val_id_label: \"ID\",\n    val_server_label: \"Сервер\",\n    val_invalid: \"Не найден / неверно\",\n    val_error: \"⚠️ Не удалось проверить (попробуйте снова)\",\n    val_unsupported: \"ℹ️ Проверка ID недоступна для этой игры\",\n    val_try: \"Попробуйте:\",\n    order_placed_toast: \"Заказ оформлен! 🎉\",\n    order_placed_title: \"Заказ создан\",\n    status_label: \"Статус\",\n    order_id_label: \"ID заказа\",\n    view_orders: \"Мои заказы\",\n    no_orders: \"Заказов пока нет.<br>Выберите товар в каталоге!\",\n    open_from_tg: \"Откройте приложение через Telegram, чтобы видеть заказы.\",\n    code_label: \"Код\",\n    open_link: \"Ссылка выдачи\",\n    created_label: \"Создан\",\n    delivered_label: \"Выдан\",\n    reason_label: \"Причина\",\n    close: \"Закрыть\",\n    admin_required: \"Требуются права администратора.\",\n    admin_title: \"🛠 Админ-панель\",\n    admin_sub: \"Управление пользователями, балансом, ценами и заказами\",\n    stat_users: \"👥 Пользователи\",\n    stat_orders: \"📦 Заказы\",\n    stat_revenue: \"💵 Выручка\",\n    stat_status: \"📊 Статусы\",\n    admin_topup: \"💰 Пополнить баланс\",\n    by_tg_id: \"по Telegram ID\",\n    amount_usd: \"Сумма (USD)\",\n    add_balance: \"Начислить\",\n    enter_tid_amt: \"Введите Telegram ID и сумму\",\n    balance_updated: \"Баланс обновлён\",\n    admin_prices: \"🏷 Цены товаров\",\n    editable: \"редактируется\",\n    edited: \"изменено\",\n    unit_price_usd: \"Цена за единицу (USD)\",\n    price_usd: \"Цена (USD)\",\n    save: \"Сохранить\",\n    price_saved: \"Цена сохранена\",\n    recent_users: \"👥 Новые пользователи\",\n    no_users: \"Пользователей нет\",\n    recent_orders: \"📦 Последние заказы\",\n    no_orders_short: \"Заказов нет\",\n    topup_title: \"Пополнение баланса\",\n    topup_sub: \"Выберите способ пополнения\",\n    topup_atm_title: \"Пополнить через банкомат\",\n    topup_atm_sub: \"Оплата на карту и отправка чека\",\n    topup_amount_step_sub: \"Введите сумму пополнения\",\n    topup_amount_label: \"Сумма (сум)\",\n    topup_continue: \"Продолжить →\",\n    topup_pay: \"Оплатить\",\n    topup_back: \"← Назад\",\n    topup_change_amt: \"← Изменить сумму\",\n    topup_card_title: \"Номер карты для оплаты\",\n    topup_copy: \"Скопировать номер карты\",\n    topup_copied: \"Скопировано ✓\",\n    enter_amount: \"Введите сумму\",\n    amount_line: \"Сумма\",\n    card_line: \"Карта\",\n    name_line: \"Имя\",\n    upload_hint: \"После оплаты выберите фото чека и отправьте.\",\n    upload_btn: \"Отправить чек\",\n    uploading: \"Загрузка...\",\n    select_image: \"Выберите изображение\",\n    image_too_big: \"Размер изображения должен быть меньше 10 МБ\",\n    receipt_sent: \"Чек отправлен админу ✅\",\n    guest: \"Гость\",\n    language: \"Язык\",\n    about_title: \"О Zenvoria\",\n    about_text: \"Zenvoria — быстрое и безопасное пополнение игр, подарочные карты и Telegram Stars/Premium. Круглосуточная мгновенная доставка и удобная оплата.\",\n    our_website: \"Наш веб-сайт\",\n    contact_operator: \"Связаться с оператором\",\n    close_app: \"Закрыть приложение\",\n    som: \"сум\",\n    lang_toast: \"Язык: Русский 🇷🇺\",\n    snow_on: \"Снег включён ❄️\",\n    snow_off: \"Снег выключен\",\n    online_chat: \"Онлайн-чат\",\n    online_chat_sub: \"Быстрая связь с админом\",\n    chat_title: \"Онлайн-чат\",\n    chat_sub: \"Ваше сообщение сразу поступит в админ-бот\",\n    chat_empty: \"Есть вопрос? Напишите сообщение ниже — админ скоро ответит.\",\n    chat_placeholder: \"Напишите сообщение...\",\n    chat_send: \"Отправить\",\n    chat_sending: \"Отправка...\",\n    chat_sent: \"Сообщение отправлено админу ✅\",\n    chat_admin_label: \"Админ\",\n    chat_you_label: \"Вы\",\n    chat_need_text: \"Введите текст сообщения\",\n    chat_refresh: \"Обновить\",\n    banner_kicker: \"ОФИЦИАЛЬНО • 24/7\",\n    banner_line1: \"ДОНАТ В ИГРЫ\",\n    banner_line2: \"ЗА СЕКУНДЫ\",\n    banner_cta: \"КУПИТЬ\",\n  },\n  en: {\n    brand_sub: \"Game Top-Up & Cards\",\n    nav_home: \"Home\",\n    nav_catalog: \"Catalog\",\n    nav_orders: \"Orders\",\n    nav_profile: \"Profile\",\n    nav_admin: \"Admin\",\n    hero_title: \"Top up your game in seconds ⚡\",\n    hero_sub: \"PUBG, Free Fire, Mobile Legends, Steam, Telegram Stars & more.\",\n    hero_cta: \"Browse catalog →\",\n    wallet_title: \"💳 Wallet\",\n    topup_btn: \"Top up balance\",\n    categories: \"Categories\",\n    cat_all: \"All\",\n    cat_topups: \"Top-Ups\",\n    cat_giftcards: \"Gift Cards\",\n    popular: \"Popular\",\n    see_all: \"See all\",\n    search_ph: \"Search games, cards...\",\n    no_results: \"No results\",\n    product_one: \"product\",\n    product_many: \"products\",\n    no_products: \"No products available\",\n    price_not_set: \"Price not set\",\n    price_label: \"Price\",\n    qty_label: \"Quantity\",\n    amount_label: \"Amount (USD\",\n    unit_suffix: \"/unit\",\n    amount_kind: \"Amount\",\n    check_id: \"Check ID\",\n    checking: \"Checking...\",\n    order_now: \"Order now\",\n    placing_order: \"Placing order...\",\n    enter_username: \"Enter Telegram @username\",\n    enter_player_id: \"Enter player ID\",\n    enter_field: \"Enter:\",\n    val_valid: \"Verified\",\n    val_verified_label: \"Account verified\",\n    val_id_label: \"ID\",\n    val_server_label: \"Server\",\n    val_invalid: \"Invalid / not found\",\n    val_error: \"⚠️ Could not check (retry or order anyway)\",\n    val_unsupported: \"ℹ️ This game has no ID check\",\n    val_try: \"Try:\",\n    order_placed_toast: \"Order placed! 🎉\",\n    order_placed_title: \"Order placed\",\n    status_label: \"Status\",\n    order_id_label: \"Order ID\",\n    view_orders: \"View orders\",\n    no_orders: \"No orders yet.<br>Buy something from the catalog!\",\n    open_from_tg: \"Open this app from Telegram to see your orders.\",\n    code_label: \"Code\",\n    open_link: \"Open delivery link\",\n    created_label: \"Created\",\n    delivered_label: \"Delivered\",\n    reason_label: \"Reason\",\n    close: \"Close\",\n    admin_required: \"Admin access required.\",\n    admin_title: \"🛠 Admin Panel\",\n    admin_sub: \"Manage users, balances, prices and orders\",\n    stat_users: \"👥 Users\",\n    stat_orders: \"📦 Orders\",\n    stat_revenue: \"💵 Revenue\",\n    stat_status: \"📊 Status\",\n    admin_topup: \"💰 Top up balance\",\n    by_tg_id: \"by Telegram ID\",\n    amount_usd: \"Amount (USD)\",\n    add_balance: \"Add balance\",\n    enter_tid_amt: \"Enter Telegram ID and amount\",\n    balance_updated: \"Balance updated\",\n    admin_prices: \"🏷 Product prices\",\n    editable: \"editable\",\n    edited: \"edited\",\n    unit_price_usd: \"Unit price (USD)\",\n    price_usd: \"Price (USD)\",\n    save: \"Save\",\n    price_saved: \"Price saved\",\n    recent_users: \"👥 Recent users\",\n    no_users: \"No users\",\n    recent_orders: \"📦 Recent orders\",\n    no_orders_short: \"No orders\",\n    topup_title: \"Top up balance\",\n    topup_sub: \"Choose a top-up method\",\n    topup_atm_title: \"Top up via ATM\",\n    topup_atm_sub: \"Transfer to card and upload receipt\",\n    topup_amount_step_sub: \"Enter the amount to top up\",\n    topup_amount_label: \"Amount (UZS)\",\n    topup_continue: \"Continue →\",\n    topup_pay: \"Pay\",\n    topup_back: \"← Back\",\n    topup_change_amt: \"← Change amount\",\n    topup_card_title: \"Card number for payment\",\n    topup_copy: \"Copy card number\",\n    topup_copied: \"Copied ✓\",\n    enter_amount: \"Enter amount\",\n    amount_line: \"Amount\",\n    card_line: \"Card\",\n    name_line: \"Name\",\n    upload_hint: \"After paying, choose and send the receipt photo.\",\n    upload_btn: \"Send receipt\",\n    uploading: \"Uploading...\",\n    select_image: \"Select an image\",\n    image_too_big: \"Image must be under 10MB\",\n    receipt_sent: \"Receipt sent to admin ✅\",\n    guest: \"Guest\",\n    language: \"Language\",\n    about_title: \"About Zenvoria\",\n    about_text: \"Zenvoria — fast and secure game top-ups, gift cards and Telegram Stars/Premium. 24/7 instant delivery and convenient payments.\",\n    our_website: \"Our website\",\n    contact_operator: \"Contact operator\",\n    close_app: \"Close app\",\n    som: \"so'm\",\n    lang_toast: \"Language: English 🇬🇧\",\n    snow_on: \"Snow enabled ❄️\",\n    snow_off: \"Snow disabled\",\n    online_chat: \"Online chat\",\n    online_chat_sub: \"Direct support with admin\",\n    chat_title: \"Online chat\",\n    chat_sub: \"Your message goes straight to the admin bot\",\n    chat_empty: \"Have a question? Write below and an admin will reply shortly.\",\n    chat_placeholder: \"Write a message...\",\n    chat_send: \"Send\",\n    chat_sending: \"Sending...\",\n    chat_sent: \"Message sent to admin ✅\",\n    chat_admin_label: \"Admin\",\n    chat_you_label: \"You\",\n    chat_need_text: \"Please enter a message\",\n    chat_refresh: \"Refresh\",\n    banner_kicker: \"OFFICIAL • 24/7\",\n    banner_line1: \"INSTANT GAME\",\n    banner_line2: \"TOP-UP & CARDS\",\n    banner_cta: \"BUY NOW\",\n  },\n};\n\nfunction normLang(code) {\n  const c = String(code || '').toLowerCase().slice(0, 2);\n  return SUPPORTED_LANGS.includes(c) ? c : 'uz';\n}\n\nfunction detectInitialLang() {\n  try {\n    const saved = localStorage.getItem('zenvoria_lang');\n    if (saved && SUPPORTED_LANGS.includes(saved)) return saved;\n  } catch {}\n  const tgLang = tg?.initDataUnsafe?.user?.language_code;\n  if (tgLang) return normLang(tgLang);\n  return 'uz';\n}\n\nconst state = {\n  user: null,\n  initData: tg?.initData || '',\n  route: 'home',\n  lang: detectInitialLang(),\n  catalog: null,\n  brands: [],\n  orders: [],\n  isAdmin: false,\n};\n\nfunction t(key) {\n  return (I18N[state.lang] && I18N[state.lang][key]) || I18N.uz[key] || key;\n}\n\nfunction catLabel(slug) {\n  if (slug === 'top-ups') return t('cat_topups');\n  if (slug === 'gift-cards') return t('cat_giftcards');\n  return slug;\n}\n\nfunction applyStaticLang() {\n  document.documentElement.lang = state.lang;\n  document.querySelectorAll('[data-i18n]').forEach(el => {\n    const k = el.getAttribute('data-i18n');\n    if (k) el.textContent = t(k);\n  });\n  document.querySelectorAll('.lang-btn').forEach(btn => {\n    btn.classList.toggle('active', btn.dataset.lang === state.lang);\n  });\n}\n\nasync function setLanguage(lang, { syncServer = true, notify = true } = {}) {\n  state.lang = normLang(lang);\n  try { localStorage.setItem('zenvoria_lang', state.lang); } catch {}\n  applyStaticLang();\n  render();\n  if (notify) toast(t('lang_toast'), 1600);\n  if (syncServer && state.initData) {\n    try {\n      await api('/user/lang', { method: 'POST', body: JSON.stringify({ lang: state.lang }) });\n    } catch {}\n  }\n}\n\ndocument.addEventListener('click', (e) => {\n  const lb = e.target.closest('.lang-btn');\n  if (lb && lb.dataset.lang) {\n    setLanguage(lb.dataset.lang);\n  }\n});\n\n// ---------- API helpers ----------\nfunction getInitData() {\n  const fromTg = window.Telegram?.WebApp?.initData || '';\n  if (fromTg) {\n    state.initData = fromTg;\n    try { sessionStorage.setItem('zenvoria_init_data', fromTg); } catch {}\n    return fromTg;\n  }\n  try {\n    const hash = window.location.hash ? window.location.hash.slice(1) : '';\n    if (hash) {\n      const hp = new URLSearchParams(hash);\n      const val = hp.get('tgWebAppData');\n      if (val) {\n        state.initData = val;\n        sessionStorage.setItem('zenvoria_init_data', val);\n        return val;\n      }\n    }\n    const sp = new URLSearchParams(window.location.search);\n    const sval = sp.get('tgWebAppData');\n    if (sval) {\n      state.initData = sval;\n      sessionStorage.setItem('zenvoria_init_data', sval);\n      return sval;\n    }\n    const saved = sessionStorage.getItem('zenvoria_init_data');\n    if (saved) {\n      state.initData = saved;\n      return saved;\n    }\n  } catch {}\n  return state.initData || '';\n}\n\nfunction parseUserFromInitData(initData) {\n  if (!initData) return null;\n  try {\n    const raw = new URLSearchParams(initData).get('user');\n    return raw ? JSON.parse(raw) : null;\n  } catch {\n    return null;\n  }\n}\n\nasync function api(path, opts = {}, _retried = false) {\n  const headers = { 'Content-Type': 'application/json' };\n  const initData = getInitData();\n  let url = API + path;\n  if (initData) {\n    headers['X-Telegram-Init-Data'] = initData;\n    headers['Authorization'] = `tma ${initData}`;\n  } else if (state.user?.id) {\n    const sep = url.includes('?') ? '&' : '?';\n    url += `${sep}dev_user_id=${encodeURIComponent(state.user.id)}`;\n  }\n  const res = await fetch(url, { ...opts, headers: { ...headers, ...(opts.headers || {}) } });\n  if (res.status === 401 && !_retried) {\n    const fresh = window.Telegram?.WebApp?.initData || '';\n    if (fresh && fresh !== initData) {\n      state.initData = fresh;\n      return api(path, opts, true);\n    }\n  }\n  const data = await res.json().catch(() => ({}));\n  if (!res.ok) throw new Error(data.error || data.detail || `HTTP ${res.status}`);\n  return data;\n}\n\n// ---------- Utils ----------\nfunction money(v) { return Math.round(Number(v) * UZS_RATE).toLocaleString('uz-UZ') + ' ' + t('som'); }\nfunction esc(s) { return String(s ?? '').replace(/[&<>\"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;',\"'\":'&#39;'}[c])); }\nfunction toast(msg, ms = 2600) {\n  const tEl = document.getElementById('toast');\n  tEl.textContent = msg; tEl.hidden = false;\n  clearTimeout(tEl._t); tEl._t = setTimeout(() => tEl.hidden = true, ms);\n}\nfunction openModal(html) {\n  document.getElementById('modal-body').innerHTML = html;\n  document.getElementById('modal').hidden = false;\n  document.body.style.overflow = 'hidden';\n}\nlet chatPollTimer = null;\nfunction stopChatPolling() {\n  if (chatPollTimer) {\n    clearInterval(chatPollTimer);\n    chatPollTimer = null;\n  }\n}\nfunction closeModal() {\n  stopChatPolling();\n  document.getElementById('modal').hidden = true;\n  document.body.style.overflow = '';\n}\ndocument.addEventListener('click', (e) => {\n  if (e.target.matches('[data-close]')) closeModal();\n});\n\n// ---------- Routing ----------\nfunction setRoute(route) {\n  state.route = route;\n  document.querySelectorAll('.navbtn').forEach(b => b.classList.toggle('active', b.dataset.route === route));\n  render();\n}\ndocument.querySelectorAll('.navbtn').forEach(b => b.addEventListener('click', () => setRoute(b.dataset.route)));\n\nfunction render() {\n  const v = document.getElementById('view');\n  v.innerHTML = '<div class=\"spinner\"></div>';\n  switch (state.route) {\n    case 'home': renderHome(v); break;\n    case 'catalog': renderCatalog(v); break;\n    case 'orders': renderOrders(v); break;\n    case 'profile': renderProfile(v); break;\n    case 'admin': renderAdmin(v); break;\n  }\n}\n\n// ---------- Home ----------\nasync function renderHome(v) {\n  if (!state.catalog) {\n    try { state.catalog = await api('/catalog'); }\n    catch (e) { v.innerHTML = `<div class=\"empty\"><div class=\"emoji\">⚠️</div><p>${esc(e.message)}</p></div>`; return; }\n  }\n  const cats = state.catalog.categories || [];\n  const popular = (state.catalog.brands || []).slice(0, 8);\n  v.innerHTML = `\n    <div class=\"section\" style=\"margin-bottom:16px\">\n      <div class=\"admin-card wallet-card\" style=\"text-align:center\">\n        <svg class=\"snow-cap snow-cap-wallet\" viewBox=\"0 0 360 22\" preserveAspectRatio=\"none\" aria-hidden=\"true\">\n          <defs>\n            <linearGradient id=\"snowGradWallet\" x1=\"0\" y1=\"0\" x2=\"0\" y2=\"1\">\n              <stop offset=\"0%\" stop-color=\"#ffffff\" stop-opacity=\"0.96\"/>\n              <stop offset=\"70%\" stop-color=\"#dff2ff\" stop-opacity=\"0.92\"/>\n              <stop offset=\"100%\" stop-color=\"#b7ddf8\" stop-opacity=\"0.7\"/>\n            </linearGradient>\n          </defs>\n          <path fill=\"url(#snowGradWallet)\" d=\"M0,15 Q18,2 42,8 Q66,14 90,6 Q116,-1 142,8 Q168,16 196,6 Q222,-2 248,8 Q274,15 300,6 Q326,-1 344,10 Q352,14 360,16 L360,22 L0,22 Z\"/>\n        </svg>\n        <div class=\"admin-card-head\" style=\"justify-content:center\">\n          <div class=\"admin-card-title\">${esc(t('wallet_title'))}</div>\n        </div>\n        <div id=\"home-balance\" style=\"font-size:28px;font-weight:800;color:var(--accent2);margin:6px 0 12px\">0 ${esc(t('som'))}</div>\n        <button class=\"btn btn-primary\" id=\"btn-topup\">${esc(t('topup_btn'))}</button>\n      </div>\n    </div>\n    <button type=\"button\" class=\"hero-banner\" onclick=\"setRoute('catalog')\" aria-label=\"${esc(t('hero_cta'))}\">\n      <img class=\"hero-banner-bg\" src=\"/assets/zenvoria-banner-bg.jpg\" alt=\"\" aria-hidden=\"true\" loading=\"eager\" decoding=\"async\" onerror=\"this.remove()\" />\n      <div class=\"hero-banner-scrim\" aria-hidden=\"true\"></div>\n      <div class=\"hero-banner-copy\">\n        <span class=\"hero-banner-kicker\">${esc(t('banner_kicker'))}</span>\n        <span class=\"hero-banner-title\">\n          <span>${esc(t('banner_line1'))}</span>\n          <span class=\"accent\">${esc(t('banner_line2'))}</span>\n        </span>\n        <span class=\"hero-banner-cta\"><span>${esc(t('banner_cta'))}</span></span>\n      </div>\n      <div class=\"hero-banner-mark\" aria-hidden=\"true\">Z</div>\n    </button>\n    <div class=\"section\">\n      <div class=\"section-head\"><div class=\"section-title\">${esc(t('categories'))}</div></div>\n      <div class=\"cat-row\">\n        <div class=\"cat-chip active\" data-cat=\"\"><span class=\"dot\"></span>${esc(t('cat_all'))}</div>\n        ${cats.map(c => `<div class=\"cat-chip\" data-cat=\"${esc(c)}\"><span class=\"dot\"></span>${esc(catLabel(c))}</div>`).join('')}\n      </div>\n    </div>\n    <div class=\"section\">\n      <div class=\"section-head\"><div class=\"section-title\">${esc(t('popular'))}</div><button class=\"section-link\" onclick=\"setRoute('catalog')\">${esc(t('see_all'))}</button></div>\n      <div class=\"brand-grid\" id=\"popular-grid\"></div>\n    </div>\n  `;\n  const grid = document.getElementById('popular-grid');\n  grid.innerHTML = popular.map(brandCard).join('');\n  grid.querySelectorAll('.brand-card').forEach(el => el.addEventListener('click', () => openBrand(el.dataset.slug)));\n  v.querySelectorAll('.cat-chip').forEach(c => c.addEventListener('click', () => {\n    const cat = c.dataset.cat;\n    v.querySelectorAll('.cat-chip').forEach(x => x.classList.remove('active'));\n    c.classList.add('active');\n    const filtered = cat ? state.catalog.brands.filter(b => b.category_slug === cat) : state.catalog.brands;\n    grid.innerHTML = filtered.slice(0, 8).map(brandCard).join('');\n    grid.querySelectorAll('.brand-card').forEach(el => el.addEventListener('click', () => openBrand(el.dataset.slug)));\n  }));\n  (async () => {\n    try {\n      const b = await api('/balance');\n      const el = document.getElementById('home-balance');\n      if (el) el.textContent = money(b.balance_usd);\n    } catch {}\n  })();\n  const topupBtn = document.getElementById('btn-topup');\n  if (topupBtn) topupBtn.addEventListener('click', openTopup);\n}\n\nfunction brandCard(b) {\n  const countWord = b.product_count > 1 ? t('product_many') : t('product_one');\n  return `<div class=\"brand-card\" data-slug=\"${esc(b.slug)}\">\n    <div class=\"brand-logo\">${b.logo_url ? `<img src=\"${esc(b.logo_url)}\" alt=\"\" loading=\"lazy\" onerror=\"this.style.display='none'\">` : '🎮'}</div>\n    <div>\n      <div class=\"brand-name\">${esc(b.name)}</div>\n      <div class=\"brand-meta\">${esc(catLabel(b.category_slug))} · ${b.product_count} ${esc(countWord)}</div>\n    </div>\n  </div>`;\n}\n\n// ---------- Catalog ----------\nasync function renderCatalog(v) {\n  if (!state.catalog) {\n    try { state.catalog = await api('/catalog'); }\n    catch (e) { v.innerHTML = `<div class=\"empty\"><div class=\"emoji\">⚠️</div><p>${esc(e.message)}</p></div>`; return; }\n  }\n  const cats = state.catalog.categories || [];\n  v.innerHTML = `\n    <div class=\"searchbar\">\n      <span>🔍</span>\n      <input id=\"search\" placeholder=\"${esc(t('search_ph'))}\" />\n    </div>\n    <div class=\"cat-row\" id=\"cat-row\">\n      <div class=\"cat-chip active\" data-cat=\"\">${esc(t('cat_all'))}</div>\n      ${cats.map(c => `<div class=\"cat-chip\" data-cat=\"${esc(c)}\">${esc(catLabel(c))}</div>`).join('')}\n    </div>\n    <div class=\"brand-grid\" id=\"catalog-grid\" style=\"margin-top:14px\"></div>\n    <div id=\"catalog-empty\" class=\"empty\" hidden><div class=\"emoji\">🔍</div><p>${esc(t('no_results'))}</p></div>\n  `;\n  const grid = document.getElementById('catalog-grid');\n  function draw(list) {\n    if (!list.length) { grid.innerHTML = ''; document.getElementById('catalog-empty').hidden = false; return; }\n    document.getElementById('catalog-empty').hidden = true;\n    grid.innerHTML = list.map(brandCard).join('');\n    grid.querySelectorAll('.brand-card').forEach(el => el.addEventListener('click', () => openBrand(el.dataset.slug)));\n  }\n  draw(state.catalog.brands);\n  let currentCat = '';\n  function filter() {\n    const q = document.getElementById('search').value.toLowerCase().trim();\n    let list = state.catalog.brands;\n    if (currentCat) list = list.filter(b => b.category_slug === currentCat);\n    if (q) list = list.filter(b => (b.name + ' ' + b.slug + ' ' + b.category_name).toLowerCase().includes(q));\n    draw(list);\n  }\n  document.getElementById('search').addEventListener('input', filter);\n  document.getElementById('cat-row').addEventListener('click', (e) => {\n    const chip = e.target.closest('.cat-chip');\n    if (!chip) return;\n    currentCat = chip.dataset.cat;\n    document.querySelectorAll('#cat-row .cat-chip').forEach(x => x.classList.remove('active'));\n    chip.classList.add('active');\n    filter();\n  });\n}\n\n// ---------- Brand detail ----------\nasync function openBrand(slug) {\n  openModal('<div class=\"spinner\"></div>');\n  try {\n    const brand = await api('/brand/' + encodeURIComponent(slug));\n    const hero = brand.hero_image_url ? `<div class=\"brand-hero\"><img src=\"${esc(brand.hero_image_url)}\" alt=\"\" onerror=\"this.parentElement.style.display='none'\"></div>` : '';\n    const productsHtml = brand.products.map(p => {\n      const skus = p.skus.map(s => {\n        const hasPrice = !!s.has_override;\n        const price = hasPrice\n          ? (s.kind === 'fixed' ? money(s.price_usd) : (s.kind === 'unit' ? `${money(s.unit_price_usd)}${t('unit_suffix')}` : t('amount_kind')))\n          : t('price_not_set');\n        const retail = s.retail_price_usd ? `<span class=\"sku-retail\">${money(s.retail_price_usd)}</span>` : '';\n        return `<div class=\"sku\" data-sku='${esc(JSON.stringify({sku:s,product:p,brand}))}'>\n          <div>\n            <div class=\"sku-name\">${esc(s.name)}</div>\n            ${s.kind !== 'fixed' ? `<div class=\"sku-meta\" style=\"font-size:11px;color:var(--muted)\">${s.kind === 'unit' ? `min ${s.min_qty} max ${s.max_qty}` : `min $${s.min_amount_usd} max $${s.max_amount_usd}`}</div>` : ''}\n          </div>\n          <div><span class=\"sku-price\">${esc(price)}</span>${retail}</div>\n        </div>`;\n      }).join('');\n      return `<div class=\"product\">\n        <div class=\"product-head\">\n          <div class=\"product-img\">${p.skus[0]?.image_url ? `<img src=\"${esc(p.skus[0].image_url)}\" alt=\"\">` : '🎮'}</div>\n          <div><div class=\"product-title\">${esc(p.name)}</div><div class=\"product-sub\">${esc(p.kind.replace('_',' '))}</div></div>\n        </div>\n        <div class=\"sku-list\">${skus}</div>\n      </div>`;\n    }).join('');\n    openModal(`\n      ${hero}\n      <div style=\"display:flex;align-items:center;gap:12px;margin-bottom:14px\">\n        <div class=\"product-img\" style=\"width:48px;height:48px\">${brand.logo_url ? `<img src=\"${esc(brand.logo_url)}\" alt=\"\">` : '🎮'}</div>\n        <div><div class=\"product-title\" style=\"font-size:18px\">${esc(brand.name)}</div><div class=\"product-sub\">${esc(catLabel(brand.category_slug))}${brand.region ? ' · ' + esc(brand.region) : ''}</div></div>\n      </div>\n      ${productsHtml || `<div class=\"empty\"><p>${esc(t('no_products'))}</p></div>`}\n    `);\n    document.querySelectorAll('#modal-body .sku').forEach(el => {\n      el.addEventListener('click', () => {\n        const d = JSON.parse(el.dataset.sku);\n        openOrder(d.brand, d.product, d.sku);\n      });\n    });\n  } catch (e) {\n    openModal(`<div class=\"empty\"><div class=\"emoji\">⚠️</div><p>${esc(e.message)}</p></div>`);\n  }\n}\n\n// ---------- Order flow ----------\nfunction localizedObj(obj) {\n  if (!obj) return '';\n  return obj[state.lang] || obj.uz || obj.ru || obj.en || '';\n}\n\nfunction openOrder(brand, product, sku) {\n  const fields = product.required_fields || [];\n  const fieldsHtml = fields.map(f => {\n    const ph = localizedObj(f.placeholder);\n    const label = localizedObj(f.label) || f.key;\n    return `<div class=\"field\">\n      <label>${esc(label)}${f.required ? ' *' : ''}</label>\n      <input name=\"${esc(f.key)}\" placeholder=\"${esc(ph)}\" ${f.pattern ? `pattern=\"${esc(f.pattern)}\"` : ''} ${f.required ? 'required' : ''} />\n    </div>`;\n  }).join('');\n\n  let amountField = '';\n  if (sku.kind === 'unit') {\n    amountField = `<div class=\"field\"><label>${esc(t('qty_label'))} (${sku.min_qty}–${sku.max_qty})</label><input name=\"quantity\" type=\"number\" min=\"${sku.min_qty}\" max=\"${sku.max_qty}\" value=\"${sku.min_qty || 1}\" required /></div>`;\n  } else if (sku.kind === 'amount') {\n    amountField = `<div class=\"field\"><label>${esc(t('amount_label'))}, ${sku.min_amount_usd}–${sku.max_amount_usd})</label><input name=\"amount_usd\" type=\"number\" step=\"0.01\" min=\"${sku.min_amount_usd}\" max=\"${sku.max_amount_usd}\" value=\"${sku.min_amount_usd}\" required /></div>`;\n  }\n\n  const hasPrice = !!sku.has_override;\n  const expectedPrice = hasPrice ? (sku.kind === 'fixed' ? sku.price_usd\n    : sku.kind === 'unit' ? (Number(sku.unit_price_usd) * (sku.min_qty || 1)).toFixed(2)\n    : (Number(sku.unit_price_usd) * Number(sku.min_amount_usd)).toFixed(2)) : null;\n\n  openModal(`\n    <div class=\"product-title\" style=\"font-size:18px;margin-bottom:4px\">${esc(sku.name)}</div>\n    <div class=\"product-sub\" style=\"margin-bottom:14px\">${esc(brand.name)} · ${esc(product.name)}</div>\n    <div class=\"field\"><label>${esc(t('price_label'))}</label><input value=\"${esc(hasPrice ? money(expectedPrice) : t('price_not_set'))}\" disabled /></div>\n    ${fieldsHtml}\n    ${amountField}\n    <div id=\"validate-box\"></div>\n    <div style=\"display:flex;gap:10px;margin-top:6px\">\n      ${fields.length ? `<button class=\"btn btn-secondary\" id=\"btn-validate\">${esc(t('check_id'))}</button>` : ''}\n      <button class=\"btn btn-primary\" id=\"btn-order\" ${hasPrice ? '' : 'disabled'}>${esc(hasPrice ? t('order_now') : t('price_not_set'))}</button>\n    </div>\n  `);\n\n  const modalBody = document.getElementById('modal-body');\n  const btnValidate = modalBody.querySelector('#btn-validate');\n  if (btnValidate) {\n    btnValidate.addEventListener('click', async () => {\n      const fd = collectFields(modalBody, fields);\n      const hasUsername = fields.find(f => f.key === 'username');\n      const hasPlayerId = fields.find(f => f.key === 'player_id');\n      if (hasUsername && !fd.username) { toast(t('enter_username')); return; }\n      if (hasPlayerId && !fd.player_id) { toast(t('enter_player_id')); return; }\n      btnValidate.disabled = true; btnValidate.textContent = t('checking');\n      try {\n        const r = await api('/validate', { method: 'POST', body: JSON.stringify({ brand: brand.slug, ...fd }) });\n        const box = document.getElementById('validate-box');\n        if (r.status === 'valid') {\n          const displayName = (r.name || fd.username || fd.player_id || t('val_valid')).toString().trim();\n          const metaParts = [];\n          if (fd.username) metaParts.push(`@${String(fd.username).replace(/^@+/, '')}`);\n          if (fd.player_id) metaParts.push(`${t('val_id_label')}: ${fd.player_id}`);\n          if (fd.server_id) metaParts.push(`${t('val_server_label')}: ${fd.server_id}`);\n          if (r.extra && !metaParts.includes(String(r.extra))) metaParts.push(String(r.extra));\n          const metaText = metaParts.join(' · ') || brand.name;\n          box.innerHTML = `\n            <div class=\"val-card\" role=\"status\" aria-live=\"polite\">\n              <div class=\"val-avatar-wrap\" aria-hidden=\"true\">\n                <div class=\"val-avatar\">\n                  <svg width=\"24\" height=\"24\" viewBox=\"0 0 24 24\" fill=\"none\"><path d=\"M5.5 12.5L9.8 16.8L18.5 7.5\" stroke=\"currentColor\" stroke-width=\"3\" stroke-linecap=\"round\" stroke-linejoin=\"round\"/></svg>\n                </div>\n              </div>\n              <div class=\"val-info\">\n                <div class=\"val-kicker\"><span class=\"val-kicker-dot\"></span>${esc(t('val_verified_label'))}</div>\n                <div class=\"val-name\">${esc(displayName)}</div>\n                <div class=\"val-meta\">${esc(metaText)}</div>\n              </div>\n            </div>`;\n        } else if (r.status === 'invalid') {\n          const reason = r.reason ? ` (${esc(r.reason)})` : '';\n          box.innerHTML = `\n            <div class=\"validate-result invalid\" role=\"alert\">\n              <div class=\"val-status-icon\" aria-hidden=\"true\">\n                <svg width=\"15\" height=\"15\" viewBox=\"0 0 20 20\" fill=\"none\"><path d=\"M6 6L14 14M14 6L6 14\" stroke=\"currentColor\" stroke-width=\"2.2\" stroke-linecap=\"round\"/></svg>\n              </div>\n              <div><b>${esc(t('val_invalid'))}</b>${reason}</div>\n            </div>`;\n        } else {\n          const cls = r.status || 'error';\n          const msg = r.status === 'unsupported' ? t('val_unsupported') : t('val_error');\n          box.innerHTML = `<div class=\"validate-result ${esc(cls)}\">${esc(msg)}</div>`;\n        }\n        if (r.suggested_brands?.length) box.innerHTML += `<div class=\"validate-result error\">${esc(t('val_try'))} ${r.suggested_brands.map(esc).join(', ')}</div>`;\n      } catch (e) { toast(e.message); }\n      finally { btnValidate.disabled = false; btnValidate.textContent = t('check_id'); }\n    });\n  }\n\n  modalBody.querySelector('#btn-order').addEventListener('click', async () => {\n    const fd = collectFields(modalBody, fields);\n    for (const f of fields) {\n      if (f.required && !fd[f.key]) {\n        toast(`${t('enter_field')} ${localizedObj(f.label) || f.key}`);\n        return;\n      }\n    }\n    const round2 = (v) => {\n      const n = Number(v);\n      return Number.isFinite(n) ? Number((Math.round((n + Number.EPSILON) * 100) / 100).toFixed(2)) : undefined;\n    };\n    const body = {\n      sku_id: sku.sku_id,\n      brand_slug: brand.slug,\n      product_name: product.name,\n      sku_name: sku.name,\n      expected_price: round2(expectedPrice),\n      fulfillment_data: fd,\n    };\n    const qInput = modalBody.querySelector('input[name=\"quantity\"]');\n    const aInput = modalBody.querySelector('input[name=\"amount_usd\"]');\n    if (qInput) body.quantity = Number(qInput.value);\n    if (aInput) body.amount_usd = round2(aInput.value);\n    if (sku.kind === 'unit' && qInput) body.expected_price = round2(Number(sku.unit_price_usd) * Number(qInput.value));\n    if (sku.kind === 'amount' && aInput) body.expected_price = round2(Number(sku.unit_price_usd) * Number(aInput.value));\n\n    const btn = modalBody.querySelector('#btn-order');\n    btn.disabled = true; btn.textContent = t('placing_order');\n    try {\n      const r = await api('/order', { method: 'POST', body: JSON.stringify(body) });\n      closeModal();\n      toast(t('order_placed_toast'));\n      state.orders = [];\n      if (state.route === 'orders') renderOrders(document.getElementById('view'));\n      openModal(`\n        <div style=\"text-align:center;padding:10px 0\">\n          <div style=\"font-size:48px;margin-bottom:8px\">🎉</div>\n          <div class=\"product-title\" style=\"font-size:18px\">${esc(t('order_placed_title'))}</div>\n          <div class=\"product-sub\" style=\"margin:8px 0 14px\">${esc(t('status_label'))}: ${esc(r.status)} · ${esc(money(r.price_usd))}</div>\n          <div class=\"order-meta\">${esc(t('order_id_label'))}: ${esc(r.merchant_order_id)}</div>\n          <button class=\"btn btn-primary\" style=\"margin-top:14px\" onclick=\"closeModal();setRoute('orders')\">${esc(t('view_orders'))}</button>\n        </div>\n      `);\n    } catch (e) {\n      toast(e.message);\n    } finally {\n      btn.disabled = false; btn.textContent = t('order_now');\n    }\n  });\n}\n\nfunction collectFields(root, fields) {\n  const fd = {};\n  fields.forEach(f => {\n    const el = root.querySelector(`[name=\"${f.key}\"]`);\n    if (el) fd[f.key] = el.value.trim();\n  });\n  return fd;\n}\n\n// ---------- Orders ----------\nasync function renderOrders(v) {\n  v.innerHTML = '<div class=\"spinner\"></div>';\n  try {\n    const rows = await api('/orders');\n    state.orders = rows;\n    if (!rows.length) {\n      v.innerHTML = `<div class=\"empty\"><div class=\"emoji\">📦</div><p>${t('no_orders')}</p></div>`;\n      return;\n    }\n    v.innerHTML = rows.map(orderCard).join('');\n    v.querySelectorAll('.order-card').forEach(card => {\n      card.addEventListener('click', async () => {\n        const id = card.dataset.id;\n        try {\n          const r = await api('/order/' + encodeURIComponent(id));\n          showOrderDetail(r);\n        } catch (e) { toast(e.message); }\n      });\n    });\n  } catch (e) {\n    v.innerHTML = `<div class=\"empty\"><div class=\"emoji\">⚠️</div><p>${esc(e.message)}</p><p style=\"font-size:11px;margin-top:8px\">${esc(t('open_from_tg'))}</p></div>`;\n  }\n}\n\nfunction orderCard(r) {\n  const status = r.status || 'paid';\n  const cls = status === 'delivered' ? 'status-delivered' : (status.includes('fail') ? 'status-failed' : 'status-paid');\n  const delivery = r.delivery || (r.delivery_json ? JSON.parse(r.delivery_json) : null);\n  let codeHtml = '';\n  if (delivery && delivery.code) codeHtml = `<div class=\"order-code\">${esc(t('code_label'))}: ${esc(delivery.code)}</div>`;\n  else if (delivery && delivery.url) codeHtml = `<div class=\"order-code\"><a href=\"${esc(delivery.url)}\" target=\"_blank\" style=\"color:var(--accent2)\">${esc(t('open_link'))}</a></div>`;\n  return `<div class=\"order-card\" data-id=\"${esc(r.merchant_order_id)}\">\n    <div class=\"order-head\">\n      <div class=\"order-title\">${esc(r.sku_name || r.sku_id)}</div>\n      <div class=\"order-status ${cls}\">${esc(status)}</div>\n    </div>\n    <div class=\"order-meta\">${esc(r.product_name || '')} · ${money(r.price_usd)} · ${new Date(r.created_at).toLocaleString()}</div>\n    ${r.failure_reason ? `<div class=\"order-meta\" style=\"color:var(--bad);margin-top:4px\">⚠️ ${esc(r.failure_reason)}</div>` : ''}\n    ${codeHtml}\n  </div>`;\n}\n\nfunction showOrderDetail(r) {\n  const delivery = r.delivery;\n  let codeHtml = '';\n  if (delivery?.code) codeHtml = `<div class=\"order-code\">${esc(t('code_label'))}: ${esc(delivery.code)}</div>`;\n  else if (delivery?.url) codeHtml = `<div class=\"order-code\"><a href=\"${esc(delivery.url)}\" target=\"_blank\" style=\"color:var(--accent2)\">${esc(t('open_link'))}</a></div>`;\n  openModal(`\n    <div class=\"product-title\" style=\"font-size:18px;margin-bottom:8px\">${esc(r.sku_id)}</div>\n    <div class=\"order-meta\">${esc(t('status_label'))}: <b>${esc(r.status)}</b></div>\n    <div class=\"order-meta\">${esc(t('price_label'))}: ${money(r.price_usd)}</div>\n    <div class=\"order-meta\">${esc(t('created_label'))}: ${new Date(r.created_at).toLocaleString()}</div>\n    ${r.delivered_at ? `<div class=\"order-meta\">${esc(t('delivered_label'))}: ${new Date(r.delivered_at).toLocaleString()}</div>` : ''}\n    ${r.failure_reason ? `<div class=\"order-meta\" style=\"color:var(--bad)\">${esc(t('reason_label'))}: ${esc(r.failure_reason)}</div>` : ''}\n    ${codeHtml}\n    <button class=\"btn btn-secondary\" style=\"margin-top:14px\" onclick=\"closeModal()\">${esc(t('close'))}</button>\n  `);\n}\n\n// ---------- Admin ----------\nasync function renderAdmin(v) {\n  if (!state.isAdmin) {\n    v.innerHTML = `<div class=\"empty\"><div class=\"emoji\">🔒</div><p>${esc(t('admin_required'))}</p></div>`;\n    return;\n  }\n  v.innerHTML = '<div class=\"spinner\"></div>';\n  try {\n    const [stats, users, orders, products] = await Promise.all([\n      api('/admin/stats'),\n      api('/admin/users'),\n      api('/admin/orders'),\n      api('/admin/products'),\n    ]);\n    const byStatus = (stats.by_status || []).map(s => `${esc(s.status || 'unknown')}: ${s.c}`).join(' · ');\n    v.innerHTML = `\n      <div class=\"admin-hero\">\n        <h2>${esc(t('admin_title'))}</h2>\n        <p>${esc(t('admin_sub'))}</p>\n      </div>\n      <div class=\"stat-grid\">\n        <div class=\"stat-card\"><div class=\"stat-label\">${esc(t('stat_users'))}</div><div class=\"stat-value\">${stats.users}</div></div>\n        <div class=\"stat-card\"><div class=\"stat-label\">${esc(t('stat_orders'))}</div><div class=\"stat-value\">${stats.orders}</div></div>\n        <div class=\"stat-card\"><div class=\"stat-label\">${esc(t('stat_revenue'))}</div><div class=\"stat-value\">${money(stats.revenue_usd)}</div></div>\n        <div class=\"stat-card\"><div class=\"stat-label\">${esc(t('stat_status'))}</div><div class=\"stat-sub\">${byStatus || '—'}</div></div>\n      </div>\n      <div class=\"admin-card\">\n        <div class=\"admin-card-head\"><div class=\"admin-card-title\">${esc(t('admin_topup'))}</div><span class=\"admin-badge\">${esc(t('by_tg_id'))}</span></div>\n        <div class=\"field\"><label>Telegram ID</label><input class=\"admin-input\" id=\"bal-tid\" type=\"number\" placeholder=\"5494002744\" /></div>\n        <div class=\"field\"><label>${esc(t('amount_usd'))}</label><input class=\"admin-input\" id=\"bal-amt\" type=\"number\" step=\"0.01\" placeholder=\"10\" /></div>\n        <button class=\"admin-btn admin-btn-primary\" id=\"bal-btn\" style=\"width:100%\">${esc(t('add_balance'))}</button>\n      </div>\n      <div class=\"admin-card\">\n        <div class=\"admin-card-head\"><div class=\"admin-card-title\">${esc(t('admin_prices'))}</div><span class=\"admin-badge\">${esc(t('editable'))}</span></div>\n        <div id=\"prod-list\" class=\"admin-list\"></div>\n      </div>\n      <div class=\"admin-card\">\n        <div class=\"admin-card-head\"><div class=\"admin-card-title\">${esc(t('recent_users'))}</div></div>\n        <div class=\"admin-list\">\n          ${(users || []).slice(0, 15).map(u => `<div class=\"admin-item\"><span>#${esc(u.telegram_id)} ${esc(u.first_name || '')}</span><span class=\"meta\">@${esc(u.username || '-')}</span></div>`).join('') || `<div class=\"empty\">${esc(t('no_users'))}</div>`}\n        </div>\n      </div>\n      <div class=\"admin-card\">\n        <div class=\"admin-card-head\"><div class=\"admin-card-title\">${esc(t('recent_orders'))}</div></div>\n        ${(orders || []).slice(0, 20).map(orderCard).join('') || `<div class=\"empty\"><p>${esc(t('no_orders_short'))}</p></div>`}\n      </div>\n    `;\n    const balBtn = v.querySelector('#bal-btn');\n    if (balBtn) {\n      balBtn.addEventListener('click', async () => {\n        const tid = Number(v.querySelector('#bal-tid').value);\n        const amt = Number(v.querySelector('#bal-amt').value);\n        if (!tid || !isFinite(amt)) { toast(t('enter_tid_amt')); return; }\n        balBtn.disabled = true;\n        try {\n          const r = await api('/admin/balance/add', { method: 'POST', body: JSON.stringify({ telegram_id: tid, amount: amt }) });\n          toast(`${t('balance_updated')}: $${Number(r.balance_usd).toFixed(2)}`);\n        } catch (e) { toast(e.message); }\n        finally { balBtn.disabled = false; }\n      });\n    }\n    const prodList = v.querySelector('#prod-list');\n    if (prodList) {\n      prodList.innerHTML = (products || []).map(p => {\n        const val = p.sku_kind === 'unit' || p.sku_kind === 'amount' ? (p.unit_price_usd || '') : (p.price_usd || '');\n        const label = p.sku_kind === 'unit' || p.sku_kind === 'amount' ? t('unit_price_usd') : t('price_usd');\n        return `<div class=\"admin-item\" style=\"flex-direction:column;align-items:stretch;gap:8px\">\n          <div style=\"display:flex;justify-content:space-between;align-items:center;gap:8px\">\n            <span style=\"font-weight:600\">${esc(p.brand_name)} · ${esc(p.product_name)}</span>\n            ${p.has_override ? `<span class=\"admin-badge\">${esc(t('edited'))}</span>` : ''}\n          </div>\n          <div style=\"font-size:11px;color:var(--muted)\">${esc(p.sku_name)} · ${esc(p.sku_kind)}</div>\n          <div class=\"admin-row\">\n            <input class=\"admin-input\" type=\"number\" step=\"0.000001\" data-sku=\"${esc(p.sku_id)}\" data-kind=\"${esc(p.sku_kind)}\" value=\"${esc(val)}\" placeholder=\"${esc(label)}\" />\n            <button class=\"admin-btn admin-btn-primary\" data-save=\"${esc(p.sku_id)}\">${esc(t('save'))}</button>\n          </div>\n        </div>`;\n      }).join('');\n      prodList.querySelectorAll('[data-save]').forEach(btn => {\n        btn.addEventListener('click', async () => {\n          const skuId = btn.dataset.save;\n          const input = prodList.querySelector(`input[data-sku=\"${skuId}\"]`);\n          const kind = input.dataset.kind;\n          const val = input.value;\n          const body = { sku_id: skuId };\n          if (kind === 'unit' || kind === 'amount') body.unit_price_usd = Number(val);\n          else body.price_usd = Number(val);\n          btn.disabled = true;\n          try {\n            await api('/admin/product/price', { method: 'POST', body: JSON.stringify(body) });\n            toast(t('price_saved'));\n          } catch (e) { toast(e.message); }\n          finally { btn.disabled = false; }\n        });\n      });\n    }\n    v.querySelectorAll('.order-card').forEach(card => {\n      card.addEventListener('click', async () => {\n        const id = card.dataset.id;\n        try {\n          const r = await api('/admin/order/' + encodeURIComponent(id) + '/refresh', { method: 'POST' });\n          showOrderDetail(r);\n        } catch (e) { toast(e.message); }\n      });\n    });\n  } catch (e) {\n    v.innerHTML = `<div class=\"empty\"><div class=\"emoji\">⚠️</div><p>${esc(e.message)}</p></div>`;\n  }\n}\n\n// ---------- Top up ----------\nfunction readFileAsDataUrl(file) {\n  return new Promise((resolve, reject) => {\n    const reader = new FileReader();\n    reader.onload = () => resolve(String(reader.result || ''));\n    reader.onerror = () => reject(new Error('Could not read image file'));\n    reader.readAsDataURL(file);\n  });\n}\n\nasync function readAndCompressImage(file) {\n  const dataUrl = await readFileAsDataUrl(file);\n  try {\n    const img = await new Promise((resolve, reject) => {\n      const el = new Image();\n      el.onload = () => resolve(el);\n      el.onerror = () => reject(new Error('Image decode failed'));\n      el.src = dataUrl;\n    });\n    const maxDim = 1600;\n    let { width, height } = img;\n    if (width > maxDim || height > maxDim) {\n      const ratio = Math.min(maxDim / width, maxDim / height);\n      width = Math.max(1, Math.round(width * ratio));\n      height = Math.max(1, Math.round(height * ratio));\n    }\n    const canvas = document.createElement('canvas');\n    canvas.width = width;\n    canvas.height = height;\n    const ctx = canvas.getContext('2d');\n    ctx.drawImage(img, 0, 0, width, height);\n    return canvas.toDataURL('image/jpeg', 0.82);\n  } catch {\n    // Fallback to raw data URL (e.g. if browser canvas cannot decode format)\n    return dataUrl;\n  }\n}\n\nconst TOPUP_CARD_RAW = '9860170130162846';\nconst TOPUP_CARD_DISPLAY = '9860 1701 3016 2846';\nconst TOPUP_HOLDER = 'Azizjon Ravshanov';\nconst TOPUP_PRESETS = [25000, 50000, 100000, 250000];\n\nfunction copyText(text) {\n  if (navigator.clipboard && navigator.clipboard.writeText) {\n    return navigator.clipboard.writeText(text).catch(() => fallbackCopy(text));\n  }\n  return fallbackCopy(text);\n}\n\nfunction fallbackCopy(text) {\n  const ta = document.createElement('textarea');\n  ta.value = text;\n  ta.setAttribute('readonly', '');\n  ta.style.position = 'fixed';\n  ta.style.opacity = '0';\n  document.body.appendChild(ta);\n  ta.select();\n  try { document.execCommand('copy'); } catch {}\n  document.body.removeChild(ta);\n  return Promise.resolve();\n}\n\nfunction openTopup() {\n  openModal(`\n    <div class=\"product-title\" style=\"font-size:18px;margin-bottom:4px\">${esc(t('topup_title'))}</div>\n    <div class=\"product-sub\" style=\"margin-bottom:14px\">${esc(t('topup_sub'))}</div>\n    <button type=\"button\" class=\"topup-method-btn\" id=\"topup-atm-btn\">\n      <div class=\"topup-method-icon\">🏧</div>\n      <div>\n        <div class=\"topup-method-title\">${esc(t('topup_atm_title'))}</div>\n        <div class=\"topup-method-sub\">${esc(t('topup_atm_sub'))}</div>\n      </div>\n      <div class=\"topup-method-arrow\">›</div>\n    </button>\n  `);\n  const atmBtn = document.getElementById('topup-atm-btn');\n  if (atmBtn) atmBtn.addEventListener('click', () => openTopupAmountStep());\n}\n\nfunction openTopupAmountStep(initialAmt = '') {\n  openModal(`\n    <button type=\"button\" class=\"topup-back\" id=\"topup-back-methods\">${esc(t('topup_back'))}</button>\n    <div class=\"product-title\" style=\"font-size:18px;margin-bottom:4px\">${esc(t('topup_atm_title'))}</div>\n    <div class=\"product-sub\" style=\"margin-bottom:14px\">${esc(t('topup_amount_step_sub'))}</div>\n    <div class=\"field\"><label>${esc(t('topup_amount_label'))}</label><input id=\"topup-amount\" type=\"number\" inputmode=\"numeric\" step=\"1000\" min=\"1000\" value=\"${esc(initialAmt)}\" placeholder=\"50000\" /></div>\n    <div class=\"topup-presets\">\n      ${TOPUP_PRESETS.map(p => `<button type=\"button\" class=\"topup-preset\" data-amt=\"${p}\">${Number(p).toLocaleString('uz-UZ')} ${esc(t('som'))}</button>`).join('')}\n    </div>\n    <button type=\"button\" class=\"btn btn-primary\" id=\"topup-continue\">${esc(t('topup_continue'))}</button>\n  `);\n  document.getElementById('topup-back-methods')?.addEventListener('click', openTopup);\n  const amtInput = document.getElementById('topup-amount');\n  document.querySelectorAll('.topup-preset').forEach(btn => {\n    btn.addEventListener('click', () => {\n      if (amtInput) amtInput.value = btn.dataset.amt;\n      document.querySelectorAll('.topup-preset').forEach(b => b.classList.toggle('active', b === btn));\n    });\n  });\n  document.getElementById('topup-continue')?.addEventListener('click', () => {\n    const amt = Number(amtInput?.value);\n    if (!isFinite(amt) || amt < 1000) { toast(t('enter_amount')); return; }\n    openTopupReceiptStep(amt);\n  });\n  amtInput?.focus();\n}\n\nfunction openTopupReceiptStep(amt) {\n  openModal(`\n    <button type=\"button\" class=\"topup-back\" id=\"topup-back-amount\">${esc(t('topup_change_amt'))}</button>\n    <div class=\"product-title\" style=\"font-size:18px;margin-bottom:10px\">${esc(t('topup_atm_title'))}</div>\n    <div class=\"topup-card\">\n      <div class=\"topup-card-label\">${esc(t('topup_card_title'))}</div>\n      <div class=\"topup-card-number\">${esc(TOPUP_CARD_DISPLAY)}</div>\n      <button type=\"button\" class=\"topup-copy-btn\" id=\"topup-copy-btn\">${esc(t('topup_copy'))}</button>\n      <div class=\"topup-card-meta\">\n        <span>${esc(TOPUP_HOLDER)}</span>\n        <b>${Number(amt).toLocaleString('uz-UZ')} ${esc(t('som'))}</b>\n      </div>\n    </div>\n    <p style=\"font-size:12px;color:var(--muted);margin-bottom:10px\">${esc(t('upload_hint'))}</p>\n    <input type=\"file\" id=\"topup-file\" class=\"topup-file-input\" accept=\"image/*,.jpg,.jpeg,.png,.webp,.heic\" />\n    <div id=\"topup-preview\"></div>\n    <div id=\"topup-status\" style=\"font-size:12px;margin-top:8px;color:var(--muted)\"></div>\n    <button type=\"button\" class=\"btn btn-primary\" id=\"topup-upload\" style=\"margin-top:10px\" disabled>${esc(t('upload_btn'))}</button>\n  `);\n\n  document.getElementById('topup-back-amount')?.addEventListener('click', () => openTopupAmountStep(String(amt)));\n  const copyBtn = document.getElementById('topup-copy-btn');\n  if (copyBtn) {\n    copyBtn.addEventListener('click', async () => {\n      await copyText(TOPUP_CARD_RAW);\n      copyBtn.classList.add('copied');\n      copyBtn.textContent = t('topup_copied');\n      toast(t('topup_copied'), 1500);\n      setTimeout(() => {\n        copyBtn.classList.remove('copied');\n        copyBtn.textContent = t('topup_copy');\n      }, 2200);\n    });\n  }\n\n  const fileInput = document.getElementById('topup-file');\n  const preview = document.getElementById('topup-preview');\n  const statusEl = document.getElementById('topup-status');\n  const uploadBtn = document.getElementById('topup-upload');\n  if (fileInput && preview && uploadBtn) {\n    fileInput.addEventListener('change', async () => {\n      const f = fileInput.files && fileInput.files[0];\n      preview.dataset.base64 = '';\n      uploadBtn.disabled = true;\n      if (statusEl) { statusEl.textContent = ''; statusEl.style.color = 'var(--muted)'; }\n      if (!f) { preview.innerHTML = ''; return; }\n      if (f.size > 10 * 1024 * 1024) {\n        toast(t('image_too_big'));\n        if (statusEl) { statusEl.textContent = t('image_too_big'); statusEl.style.color = 'var(--bad)'; }\n        fileInput.value = '';\n        return;\n      }\n      try {\n        const compressed = await readAndCompressImage(f);\n        preview.innerHTML = `<img src=\"${compressed}\" style=\"max-width:100%;border-radius:12px;margin-top:8px\" />`;\n        preview.dataset.base64 = compressed;\n        uploadBtn.disabled = false;\n      } catch (e) {\n        const msg = e?.message || 'Image read error';\n        toast(msg);\n        if (statusEl) { statusEl.textContent = msg; statusEl.style.color = 'var(--bad)'; }\n      }\n    });\n  }\n  if (uploadBtn) {\n    uploadBtn.addEventListener('click', async () => {\n      const base64 = preview ? preview.dataset.base64 : '';\n      if (!base64) { toast(t('select_image')); return; }\n      uploadBtn.disabled = true;\n      uploadBtn.textContent = t('uploading');\n      if (statusEl) { statusEl.textContent = t('uploading'); statusEl.style.color = 'var(--muted)'; }\n      try {\n        await api('/topup/receipt', { method: 'POST', body: JSON.stringify({ amount: amt, image_base64: base64 }) });\n        toast(t('receipt_sent'));\n        if (statusEl) { statusEl.textContent = t('receipt_sent'); statusEl.style.color = 'var(--good)'; }\n        preview.dataset.base64 = '';\n        fileInput.value = '';\n      } catch (e) {\n        toast(e.message);\n        if (statusEl) { statusEl.textContent = e.message; statusEl.style.color = 'var(--bad)'; }\n        uploadBtn.disabled = false;\n      } finally {\n        uploadBtn.textContent = t('upload_btn');\n      }\n    });\n  }\n}\n\n// ---------- Profile ----------\nasync function renderProfile(v) {\n  const u = state.user;\n  const avatar = u?.photo_url ? `<img src=\"${esc(u.photo_url)}\" alt=\"\">` : (u?.first_name?.[0] || 'U');\n  v.innerHTML = `\n    <div class=\"profile-card\">\n      <div class=\"profile-avatar\">${avatar}</div>\n      <div class=\"profile-name\">${esc(u?.first_name || t('guest'))}${u?.last_name ? ' ' + esc(u.last_name) : ''}</div>\n      <div class=\"profile-username\">${u?.username ? '@' + esc(u.username) : ''}</div>\n      <div class=\"profile-meta\">\n        <div class=\"profile-row\"><span class=\"label\">Telegram ID</span><span class=\"value\">${esc(u?.id ?? '-')}</span></div>\n        <div class=\"profile-row\"><span class=\"label\">${esc(t('wallet_title'))}</span><span class=\"value\" id=\"user-balance\">0 ${esc(t('som'))}</span></div>\n      </div>\n      <button class=\"btn btn-primary\" style=\"margin-top:14px\" onclick=\"openTopup()\">${esc(t('topup_btn'))}</button>\n    </div>\n    <div class=\"section\">\n      <div class=\"section-title\" style=\"margin-bottom:8px\">🌐 ${esc(t('language'))}</div>\n      <div class=\"profile-lang-row\">\n        <button type=\"button\" class=\"lang-btn ${state.lang === 'uz' ? 'active' : ''}\" data-lang=\"uz\">🇺🇿 O'zbek</button>\n        <button type=\"button\" class=\"lang-btn ${state.lang === 'ru' ? 'active' : ''}\" data-lang=\"ru\">🇷🇺 Русский</button>\n        <button type=\"button\" class=\"lang-btn ${state.lang === 'en' ? 'active' : ''}\" data-lang=\"en\">🇬🇧 English</button>\n      </div>\n    </div>\n    <div class=\"section\">\n      <div class=\"profile-links\">\n        <button type=\"button\" class=\"profile-link-row profile-link-btn\" onclick=\"openOnlineChat()\">\n          <div class=\"profile-link-left\">\n            <div class=\"profile-link-icon\">🗨️</div>\n            <div>\n              <div class=\"profile-link-title\">${esc(t('online_chat'))}</div>\n              <div class=\"profile-link-sub\">${esc(t('online_chat_sub'))}</div>\n            </div>\n          </div>\n          <span class=\"profile-link-arrow\">›</span>\n        </button>\n        <a href=\"https://zenvoria.uz\" target=\"_blank\" rel=\"noopener noreferrer\" class=\"profile-link-row\" id=\"profile-website-link\">\n          <div class=\"profile-link-left\">\n            <div class=\"profile-link-icon\">🌐</div>\n            <div>\n              <div class=\"profile-link-title\">${esc(t('our_website'))}</div>\n              <div class=\"profile-link-sub\">zenvoria.uz</div>\n            </div>\n          </div>\n          <span class=\"profile-link-arrow\">›</span>\n        </a>\n        <a href=\"https://t.me/Aziz_Ravshanoff\" target=\"_blank\" rel=\"noopener noreferrer\" class=\"profile-link-row\" id=\"profile-operator-link\">\n          <div class=\"profile-link-left\">\n            <div class=\"profile-link-icon\">💬</div>\n            <div>\n              <div class=\"profile-link-title\">${esc(t('contact_operator'))}</div>\n              <div class=\"profile-link-sub\">@Aziz_Ravshanoff</div>\n            </div>\n          </div>\n          <span class=\"profile-link-arrow\">›</span>\n        </a>\n      </div>\n    </div>\n    <div class=\"section\">\n      <div class=\"section-title\" style=\"margin-bottom:10px\">${esc(t('about_title'))}</div>\n      <div class=\"product\" style=\"font-size:13px;color:var(--muted);line-height:1.6\">\n        ${esc(t('about_text'))}\n      </div>\n    </div>\n    <button class=\"btn btn-secondary\" onclick=\"window.Telegram?.WebApp?.close()\">${esc(t('close_app'))}</button>\n  `;\n  const webLink = document.getElementById('profile-website-link');\n  if (webLink && window.Telegram?.WebApp?.openLink) {\n    webLink.addEventListener('click', (e) => {\n      e.preventDefault();\n      window.Telegram.WebApp.openLink('https://zenvoria.uz');\n    });\n  }\n  const opLink = document.getElementById('profile-operator-link');\n  if (opLink && window.Telegram?.WebApp?.openTelegramLink) {\n    opLink.addEventListener('click', (e) => {\n      e.preventDefault();\n      window.Telegram.WebApp.openTelegramLink('https://t.me/Aziz_Ravshanoff');\n    });\n  }\n  try {\n    const b = await api('/balance');\n    const el = document.getElementById('user-balance');\n    if (el) el.textContent = money(b.balance_usd);\n    const chip = document.getElementById('balance');\n    if (chip) { chip.textContent = money(b.balance_usd); chip.hidden = false; }\n  } catch {}\n}\n\n// ---------- Online Chat ----------\nfunction formatChatTime(iso) {\n  if (!iso) return '';\n  try {\n    const d = new Date(iso);\n    if (Number.isNaN(d.getTime())) return '';\n    return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });\n  } catch {\n    return '';\n  }\n}\n\nfunction renderChatMessages(listEl, messages) {\n  if (!listEl) return;\n  const nearBottom = (listEl.scrollHeight - listEl.scrollTop - listEl.clientHeight) < 80;\n  if (!messages || !messages.length) {\n    listEl.innerHTML = `<div class=\"chat-empty\"><div class=\"emoji\">💬</div><div>${esc(t('chat_empty'))}</div></div>`;\n    return;\n  }\n  listEl.innerHTML = messages.map((m) => {\n    const isAdmin = m.direction === 'admin';\n    const label = isAdmin ? t('chat_admin_label') : t('chat_you_label');\n    const time = formatChatTime(m.created_at);\n    return `\n      <div class=\"chat-bubble ${isAdmin ? 'admin' : 'user'}\">\n        <div class=\"chat-meta\"><span>${esc(label)}</span><span>${esc(time)}</span></div>\n        <div>${esc(m.text)}</div>\n      </div>\n    `;\n  }).join('');\n  if (nearBottom || !listEl.dataset.initialized) {\n    listEl.scrollTop = listEl.scrollHeight;\n    listEl.dataset.initialized = '1';\n  }\n}\n\nasync function openOnlineChat() {\n  stopChatPolling();\n  openModal(`\n    <div class=\"chat-head\">\n      <div class=\"chat-title-wrap\">\n        <div class=\"chat-title\">💬 ${esc(t('chat_title'))}</div>\n        <div class=\"chat-sub\">${esc(t('chat_sub'))}</div>\n      </div>\n      <button type=\"button\" class=\"chat-refresh-btn\" id=\"chat-refresh-btn\" aria-label=\"${esc(t('chat_refresh'))}\" title=\"${esc(t('chat_refresh'))}\">↻</button>\n    </div>\n    <div class=\"chat-box\">\n      <div class=\"chat-list\" id=\"chat-list\">\n        <div class=\"spinner\" style=\"margin:auto\"></div>\n      </div>\n      <form class=\"chat-form\" id=\"chat-form\">\n        <textarea class=\"chat-input\" id=\"chat-input\" rows=\"1\" maxlength=\"1500\" placeholder=\"${esc(t('chat_placeholder'))}\"></textarea>\n        <button type=\"submit\" class=\"chat-send-btn\" id=\"chat-send-btn\">${esc(t('chat_send'))}</button>\n      </form>\n      <div class=\"chat-note\" id=\"chat-note\"></div>\n    </div>\n  `);\n\n  const listEl = document.getElementById('chat-list');\n  const formEl = document.getElementById('chat-form');\n  const inputEl = document.getElementById('chat-input');\n  const sendBtn = document.getElementById('chat-send-btn');\n  const noteEl = document.getElementById('chat-note');\n  const refreshBtn = document.getElementById('chat-refresh-btn');\n\n  const loadHistory = async () => {\n    try {\n      const r = await api('/chat/messages');\n      renderChatMessages(listEl, r.messages || []);\n    } catch (e) {\n      if (listEl && !listEl.dataset.initialized) {\n        listEl.innerHTML = `<div class=\"chat-empty\"><div class=\"emoji\">⚠️</div><div>${esc(e.message)}</div></div>`;\n      }\n    }\n  };\n\n  await loadHistory();\n  if (inputEl) inputEl.focus();\n\n  chatPollTimer = setInterval(() => {\n    if (document.getElementById('modal').hidden || !document.getElementById('chat-list')) {\n      stopChatPolling();\n      return;\n    }\n    loadHistory();\n  }, 6000);\n\n  if (refreshBtn) {\n    refreshBtn.addEventListener('click', () => loadHistory());\n  }\n\n  if (inputEl) {\n    inputEl.addEventListener('keydown', (e) => {\n      if (e.key === 'Enter' && !e.shiftKey) {\n        e.preventDefault();\n        formEl?.requestSubmit();\n      }\n    });\n  }\n\n  if (formEl) {\n    formEl.addEventListener('submit', async (e) => {\n      e.preventDefault();\n      const text = (inputEl?.value || '').trim();\n      if (!text) {\n        toast(t('chat_need_text'));\n        return;\n      }\n      sendBtn.disabled = true;\n      sendBtn.textContent = t('chat_sending');\n      if (noteEl) { noteEl.textContent = ''; noteEl.style.color = 'var(--muted)'; }\n      try {\n        await api('/chat/send', { method: 'POST', body: JSON.stringify({ text }) });\n        if (inputEl) inputEl.value = '';\n        if (noteEl) { noteEl.textContent = t('chat_sent'); noteEl.style.color = 'var(--good)'; }\n        toast(t('chat_sent'));\n        if (listEl) delete listEl.dataset.initialized;\n        await loadHistory();\n      } catch (err) {\n        if (noteEl) { noteEl.textContent = err.message; noteEl.style.color = 'var(--bad)'; }\n        toast(err.message);\n      } finally {\n        sendBtn.disabled = false;\n        sendBtn.textContent = t('chat_send');\n      }\n    });\n  }\n}\n\n// ---------- Init ----------\nfunction initUser() {\n  const initData = getInitData();\n  const u = window.Telegram?.WebApp?.initDataUnsafe?.user || parseUserFromInitData(initData);\n  if (u) {\n    state.user = u;\n    const av = document.getElementById('user-avatar');\n    if (u.photo_url) av.innerHTML = `<img src=\"${esc(u.photo_url)}\" alt=\"\">`;\n    else av.textContent = (u.first_name || 'U')[0];\n  } else {\n    state.user = { id: 1, first_name: 'Dev', username: 'dev' };\n    document.getElementById('user-avatar').textContent = 'D';\n  }\n  state.initData = initData;\n}\n\nasync function syncLangFromServer() {\n  if (!state.initData) return;\n  try {\n    const r = await api('/user/lang');\n    if (r?.lang && SUPPORTED_LANGS.includes(r.lang) && r.lang !== state.lang) {\n      await setLanguage(r.lang, { syncServer: false, notify: false });\n    }\n  } catch {}\n}\n\nasync function loadWallet() {\n  try {\n    const b = await api('/balance');\n    const chip = document.getElementById('balance');\n    if (chip) { chip.textContent = money(b.balance_usd); chip.hidden = false; }\n  } catch {}\n}\n\nasync function checkAdmin() {\n  try {\n    const r = await api('/admin/check');\n    state.isAdmin = !!r.is_admin;\n    const nav = document.getElementById('nav-admin');\n    if (nav) nav.hidden = !state.isAdmin;\n  } catch { state.isAdmin = false; }\n}\n\n// ---------- December Snowfall ----------\nfunction initSnow() {\n  const layer = document.getElementById('snow-layer');\n  const toggleBtn = document.getElementById('snow-toggle');\n  if (!layer) return;\n\n  const symbols = ['❄', '❅', '✻', '✶', '*'];\n  const count = 34;\n  const frag = document.createDocumentFragment();\n  for (let i = 0; i < count; i++) {\n    const el = document.createElement('span');\n    const isDot = i % 3 === 0;\n    const size = isDot ? (3 + Math.random() * 4.5) : (10 + Math.random() * 11);\n    const left = Math.random() * 100;\n    const duration = 8 + Math.random() * 11;\n    const delay = -Math.random() * duration;\n    const sway = (Math.random() > 0.5 ? 1 : -1) * (14 + Math.random() * 28);\n    const opacity = isDot ? (0.4 + Math.random() * 0.45) : (0.5 + Math.random() * 0.45);\n    el.className = isDot ? 'snowflake dot' : 'snowflake';\n    el.style.left = `${left.toFixed(2)}%`;\n    el.style.animationDuration = `${duration.toFixed(2)}s`;\n    el.style.animationDelay = `${delay.toFixed(2)}s`;\n    el.style.setProperty('--sway', `${sway.toFixed(1)}px`);\n    el.style.opacity = opacity.toFixed(2);\n    if (isDot) {\n      el.style.width = `${size.toFixed(1)}px`;\n      el.style.height = `${size.toFixed(1)}px`;\n    } else {\n      el.style.fontSize = `${size.toFixed(1)}px`;\n      el.textContent = symbols[i % symbols.length];\n    }\n    frag.appendChild(el);\n  }\n  layer.innerHTML = '';\n  layer.appendChild(frag);\n\n  let enabled = true;\n  try {\n    const saved = localStorage.getItem('zenvoria_snow');\n    if (saved === '0') enabled = false;\n  } catch {}\n\n  const applySnow = () => {\n    document.body.classList.toggle('snow-off', !enabled);\n    if (toggleBtn) {\n      toggleBtn.classList.toggle('active', enabled);\n      toggleBtn.setAttribute('aria-pressed', String(enabled));\n    }\n  };\n  applySnow();\n\n  if (toggleBtn) {\n    toggleBtn.addEventListener('click', () => {\n      enabled = !enabled;\n      try { localStorage.setItem('zenvoria_snow', enabled ? '1' : '0'); } catch {}\n      applySnow();\n      toast(t(enabled ? 'snow_on' : 'snow_off'), 1400);\n    });\n  }\n}\n\ninitUser();\napplyStaticLang();\ninitSnow();\ncheckAdmin();\nloadWallet();\nsyncLangFromServer();\nrender();\n\n// expose for inline handlers\nwindow.setRoute = setRoute;\nwindow.closeModal = closeModal;\nwindow.openBrand = openBrand;\nwindow.openTopup = openTopup;\nwindow.openOnlineChat = openOnlineChat;\nwindow.setLanguage = setLanguage;"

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
