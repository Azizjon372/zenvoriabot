import config
import admin
import db
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo

bot = Bot(token=config.TELEGRAM_BOT_TOKEN)
dp = Dispatcher()

PUBLIC_URL = config.PUBLIC_URL


def mini_app_keyboard():
    if PUBLIC_URL and PUBLIC_URL.startswith("https://"):
        return InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="🎮 Open Zenvoria", web_app=WebAppInfo(url=PUBLIC_URL))
        ]])
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Open app", callback_data="open_app")
    ]])


TOPUP_INFO = "Hisobni to'ldirish uchun:\nKarta: 9860170130162846\nIsm: Azizjon Ravshanov"


@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    db.db.upsert_user({"id": message.from_user.id, "username": message.from_user.username,
                        "first_name": message.from_user.first_name, "last_name": message.from_user.last_name})
    await message.answer(
        f"Welcome to Zenvoria, {message.from_user.first_name or 'friend'}! 🎮\n\n"
        "Top up your favorite games, buy gift cards and Telegram Stars/Premium — fast and secure.\n\n"
        "Tap the button below to open the mini app.",
        reply_markup=mini_app_keyboard(),
    )


@dp.message(Command("app"))
async def cmd_app(message: types.Message):
    await message.answer("Open the Zenvoria mini app:", reply_markup=mini_app_keyboard())


@dp.message(Command("hisobni"))
async def cmd_hisobni(message: types.Message):
    await message.answer(TOPUP_INFO)


@dp.message(Command("hisobni_toldirish"))
async def cmd_hisobni_toldirish(message: types.Message):
    await message.answer(TOPUP_INFO)


@dp.message(F.text.regexp(r"^/hisobni\s*to['’]?ldirish"))
async def cmd_hisobni_text(message: types.Message):
    await message.answer(TOPUP_INFO)


def is_admin_ctx(message_or_cb):
    uid = None
    if hasattr(message_or_cb, "from_user") and message_or_cb.from_user is not None:
        uid = message_or_cb.from_user.id
    return admin.is_admin(uid)


@dp.message(Command("admin"))
async def cmd_admin(message: types.Message):
    if not is_admin_ctx(message):
        return  # silent
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💰 Balance", callback_data="adm_balance"),
         InlineKeyboardButton(text="📦 Orders", callback_data="adm_orders")],
        [InlineKeyboardButton(text="📊 Stats", callback_data="adm_stats"),
         InlineKeyboardButton(text="👥 Users", callback_data="adm_users")],
        [InlineKeyboardButton(text="🔄 Refresh order", callback_data="adm_refresh"),
         InlineKeyboardButton(text="📣 Broadcast", callback_data="adm_broadcast")],
    ])
    await message.answer("🛠 Admin panel", reply_markup=kb)


@dp.callback_query(F.data == "adm_balance")
async def cb_balance(cb: types.CallbackQuery):
    if not is_admin_ctx(cb):
        await cb.answer("Not allowed", show_alert=True)
        return
    try:
        import yupay
        m = await yupay.me()
        await cb.answer()
        await cb.message.answer(f"Merchant: {m.get('title')}\nStatus: {m.get('status')}\nBalance: ${m.get('balance_usd')}\nID: {m.get('merchant_id')}")
    except Exception as e:
        await cb.answer("Error", show_alert=True)
        await cb.message.answer("Error: " + str(e))


@dp.callback_query(F.data == "adm_orders")
async def cb_orders(cb: types.CallbackQuery):
    if not is_admin_ctx(cb):
        await cb.answer("Not allowed", show_alert=True)
        return
    rows = db.db.get_all_orders(20)
    await cb.answer()
    if not rows:
        await cb.message.answer("No orders yet.")
        return
    lines = [f"#{r['id']} {r.get('sku_name') or r.get('sku_id')} — {r.get('status')} — ${r.get('price_usd')} (user {r.get('telegram_user_id')})" for r in rows]
    await cb.message.answer("\n".join(lines))


@dp.callback_query(F.data == "adm_stats")
async def cb_stats(cb: types.CallbackQuery):
    if not is_admin_ctx(cb):
        await cb.answer("Not allowed", show_alert=True)
        return
    users = db.db.count_users()
    orders = db.db.count_orders()
    by_status = db.db.orders_by_status()
    rev = db.db.revenue_usd()
    lines = [f"👥 Users: {users}", f"📦 Orders: {orders}", f"💵 Revenue: ${float(rev):.2f}", "", "By status:"] + [f"  {s.get('status') or 'unknown'}: {s.get('c')}" for s in by_status]
    await cb.answer()
    await cb.message.answer("\n".join(lines))


@dp.callback_query(F.data == "adm_users")
async def cb_users(cb: types.CallbackQuery):
    if not is_admin_ctx(cb):
        await cb.answer("Not allowed", show_alert=True)
        return
    rows = db.db.get_all_users(20)
    await cb.answer()
    if not rows:
        await cb.message.answer("No users yet.")
        return
    lines = [f"#{r['telegram_id']} {r.get('first_name') or ''} @{r.get('username') or '-'} ({r.get('created_at')})" for r in rows]
    await cb.message.answer("\n".join(lines))


@dp.callback_query(F.data == "adm_refresh")
async def cb_refresh(cb: types.CallbackQuery):
    if not is_admin_ctx(cb):
        await cb.answer("Not allowed", show_alert=True)
        return
    await cb.answer("Use /orderinfo <id>")
    await cb.message.answer("Send: /orderinfo <merchant_order_id>")


@dp.callback_query(F.data == "adm_broadcast")
async def cb_broadcast(cb: types.CallbackQuery):
    if not is_admin_ctx(cb):
        await cb.answer("Not allowed", show_alert=True)
        return
    await cb.answer()
    await cb.message.answer("Send: /broadcast <your message>")


@dp.callback_query(F.data == "open_app")
async def cb_open_app(cb: types.CallbackQuery):
    await cb.answer("Set PUBLIC_URL in .env to enable the mini app.")


@dp.message(Command("balance"))
async def cmd_balance(message: types.Message):
    admins = config.ADMIN_TELEGRAM_IDS
    if str(message.from_user.id) not in admins:
        await message.answer("Sizga taqiqlangan.")
        return
    try:
        import yupay
        m = await yupay.me()
        await message.answer(f"Merchant: {m.get('title')}\nStatus: {m.get('status')}\nBalance: ${m.get('balance_usd')}\nID: {m.get('merchant_id')}")
    except Exception as e:
        await message.answer("Error: " + str(e))


@dp.message(Command("orders"))
async def cmd_orders(message: types.Message):
    admins = config.ADMIN_TELEGRAM_IDS
    if str(message.from_user.id) not in admins:
        await message.answer("Sizga taqiqlangan.")
        return
    rows = db.db.get_all_orders(20)
    if not rows:
        await message.answer("No orders yet.")
        return
    lines = [f"#{r['id']} {r.get('sku_name') or r.get('sku_id')} — {r.get('status')} — ${r.get('price_usd')} (user {r.get('telegram_user_id')})" for r in rows]
    await message.answer("\n".join(lines))


@dp.message(Command("addbalance"))
async def cmd_addbalance(message: types.Message):
    if not is_admin_ctx(message):
        await message.answer("Sizga taqiqlangan.")
        return
    parts = (message.text or "").strip().split()
    if len(parts) < 3:
        await message.answer("Usage: /addbalance <telegram_id> <amount>")
        return
    try:
        tid = int(parts[1])
        amt = float(parts[2])
    except ValueError:
        await message.answer("Usage: /addbalance <telegram_id> <amount>")
        return
    bal = db.db.add_user_balance(tid, amt)
    await message.answer(f"Balance updated. User {tid} new balance: ${bal:.2f}")


@dp.message(Command("stats"))
async def cmd_stats(message: types.Message):
    if not is_admin_ctx(message):
        await message.answer("Sizga taqiqlangan.")
        return
    users = db.db.count_users()
    orders = db.db.count_orders()
    by_status = db.db.orders_by_status()
    rev = db.db.revenue_usd()
    lines = [f"👥 Users: {users}", f"📦 Orders: {orders}", f"💵 Revenue (delivered/paid): ${float(rev):.2f}", "", "By status:"] + [f"  {s.get('status') or 'unknown'}: {s.get('c')}" for s in by_status]
    await message.answer("\n".join(lines))


@dp.message(Command("users"))
async def cmd_users(message: types.Message):
    if not is_admin_ctx(message):
        await message.answer("Sizga taqiqlangan.")
        return
    rows = db.db.get_all_users(20)
    if not rows:
        await message.answer("No users yet.")
        return
    lines = [f"#{r['telegram_id']} {r.get('first_name') or ''} {r.get('last_name') or ''} @{r.get('username') or '-'} ({r.get('created_at')})" for r in rows]
    await message.answer("\n".join(lines))


@dp.message(Command("orderinfo"))
async def cmd_orderinfo(message: types.Message):
    if not is_admin_ctx(message):
        await message.answer("Sizga taqiqlangan.")
        return
    parts = (message.text or "").split()
    if len(parts) < 2:
        await message.answer("Usage: /orderinfo <merchant_order_id>")
        return
    arg = parts[1]
    local = db.db.get_order_by_merchant_id(arg)
    if not local:
        await message.answer("Order not found in DB.")
        return
    try:
        import yupay
        remote = await yupay.get_order(arg)
        db.db.update_order(arg, {
            "status": remote.get("status"),
            "failure_reason": remote.get("failure_reason"),
            "delivery_json": __import__("json").dumps(remote.get("delivery")) if remote.get("delivery") else None,
        })
    except Exception as e:
        remote = {"error": str(e)}
    fresh = db.db.get_order_by_merchant_id(arg)
    delivery = None
    if fresh.get("delivery_json"):
        try:
            delivery = __import__("json").loads(fresh["delivery_json"])
        except Exception:
            delivery = None
    lines = [
        f"Order #{fresh['id']}",
        f"Merchant: {fresh.get('merchant_order_id')}",
        f"YuPay: {fresh.get('order_id') or '-'}",
        f"User: {fresh.get('telegram_user_id')}",
        f"SKU: {fresh.get('sku_name') or fresh.get('sku_id')}",
        f"Brand: {fresh.get('brand_slug')}",
        f"Price: ${fresh.get('price_usd')}",
        f"Status: {fresh.get('status')}",
    ]
    if fresh.get("failure_reason"):
        lines.append(f"Reason: {fresh.get('failure_reason')}")
    if delivery:
        lines.append(f"Delivery: {delivery}")
    lines.append(f"Created: {fresh.get('created_at')}")
    await message.answer("\n".join(lines))


@dp.message(Command("broadcast"))
async def cmd_broadcast(message: types.Message):
    if not is_admin_ctx(message):
        await message.answer("Sizga taqiqlangan.")
        return
    text = (message.text or "").replace("/broadcast", "", 1).strip()
    if not text:
        await message.answer("Usage: /broadcast <message>")
        return
    users = db.db.get_all_users(10000)
    ok = 0
    fail = 0
    for u in users:
        try:
            await bot.send_message(u["telegram_id"], text)
            ok += 1
        except Exception:
            fail += 1
        import asyncio
        await asyncio.sleep(0.04)
    await message.answer(f"Broadcast done. Sent: {ok}, failed: {fail}")


async def main():
    if config.PUBLIC_URL and config.PUBLIC_URL.startswith("https://"):
        try:
            await bot.set_chat_menu_button(menu_button=types.MenuButtonWebApp(text="Open Zenvoria", web_app=types.WebAppInfo(url=config.PUBLIC_URL)))
            print("Menu button set to mini app")
        except Exception as e:
            print("Menu button error:", e)
    print("Bot started (polling)")
    await dp.start_polling(bot)


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
