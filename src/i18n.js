const DEFAULT_LANG = 'uz';
const SUPPORTED_LANGS = ['uz', 'ru', 'en'];

const MESSAGES = {
  uz: {
    choose_lang: "🌐 Tilni tanlang / Выберите язык / Choose language:",
    lang_saved: "✅ Til o'zbekchaga o'zgartirildi.",
    welcome:
      "Zenvoria ga xush kelibsiz, {name}! 🎮\n\nSevimli o'yinlaringizga donat, sovg'a kartalari hamda Telegram Stars va Premium ni tez va xavfsiz xarid qiling.\n\nMini ilovani ochish uchun tugmani bosing.",
    open_app_btn: "🎮 Zenvoria ni ochish",
    open_app_msg: "Zenvoria mini ilovasini ochish:",
    btn_catalog: "🎮 Katalog",
    btn_balance: "💰 Hamyon",
    btn_topup: "💳 Hisobni to'ldirish",
    btn_orders: "📦 Buyurtmalar",
    btn_check: "🔎 TG tekshirish",
    btn_lang: "🌐 Til",
    topup_choose:
      "💳 Hisobni to'ldirish usulini tanlang:",
    topup_btn_card: "🏧 Bankomatdan to'ldirish",
    topup_btn_admin: "👨‍💼 Admin orqali to'ldirish",
    topup_btn_contact_admin: "💬 Admin bilan bog'lanish",
    topup_btn_custom_amt: "✍️ Boshqa summa kiritish",
    topup_btn_back: "⬅️ Orqaga",
    topup_admin_info:
      "👨‍💼 Admin orqali hisobni to'ldirish:\n\nKerakli summani tanlang yoki o'zingiz kiriting — so'rovingiz darhol adminga yuboriladi.\n\nSizning Telegram ID: {user_id}",
    topup_admin_enter_amount:
      "✍️ To'ldirmoqchi bo'lgan summani so'mda kiriting (masalan: 50000).\nBekor qilish uchun /cancel yozing.",
    topup_admin_invalid_amount:
      "⚠️ Noto'g'ri summa. Kamida 1 000 so'm kiriting (masalan: 50000).",
    topup_admin_req_sent:
      "✅ Admin orqali to'ldirish so'rovingiz yuborildi (#{id})!\nSumma: {uzs} so'm (~${usd})\nTelegram ID: {user_id}\n\nAdmin tasdiqlagach balansingiz to'ldiriladi va sizga xabar keladi.",
    topup_admin_cancelled: "Bekor qilindi.",
    topup_info:
      "💳 Hisobni to'ldirish uchun:\nKarta: 9860 1701 3016 2846\nIsm: Azizjon Ravshanov\n\nTo'lov qilgach chek rasmini shu botga yuboring.\nIzohda summani so'mda yozing (masalan: 50000).",
    wallet_balance: "💰 Sizning hamyoningiz:\n{uzs} so'm (${usd})",
    no_orders: "Sizda hali buyurtmalar yo'q.",
    orders_header: "📦 Oxirgi buyurtmalaringiz:",
    receipt_received:
      "✅ Chekingiz qabul qilindi (#{id})!\nSumma: {uzs} so'm (~${usd})\nAdmin tasdiqlagach balansingiz to'ldiriladi.",
    receipt_need_amount:
      "ℹ️ Chek rasmini yuborishda izohda summani so'mda yozing.\nMasalan: rasmga 50000 deb izoh qo'shing.",
    receipt_approved_user:
      "🎉 To'lovingiz tasdiqlandi! (Chek #{id})\nQo'shildi: {uzs} so'm (${usd})\nYangi balans: {bal_uzs} so'm (${bal_usd})",
    receipt_rejected_user:
      "❌ Chekingiz (#{id}) rad etildi.\nSavollar bo'lsa adminga murojaat qiling.",
    receipt_too_big: "⚠️ Rasm hajmi 5MB dan kichik bo'lishi kerak.",
    check_usage: "Foydalanish: /check @username\nMasalan: /check @telegram",
    check_checking: "🔎 @{username} tekshirilmoqda...",
    check_valid: "✅ Telegram akkaunt topildi!\nUsername: @{username}\nNomi: {name}{extra}\n\nStars va Premium yuborish mumkin.",
    check_invalid: "❌ Bunday Telegram username topilmadi yoki noto'g'ri: @{username}",
    check_error: "⚠️ Hozir tekshirib bo'lmadi: {reason}",
    forbidden: "Sizga taqiqlangan.",
    error_generic: "Xatolik yuz berdi. Qayta urinib ko'ring.",
    set_public_url: "Mini ilovani yoqish uchun PUBLIC_URL ni sozlang.",
    admin_title: "🛠 Zenvoria Admin Panel",
    admin_btn_balance: "💰 YuPay Balans",
    admin_btn_orders: "📦 Buyurtmalar",
    admin_btn_stats: "📊 Statistika",
    admin_btn_users: "👥 Foydalanuvchilar",
    admin_btn_receipts: "🧾 Cheklar",
    admin_btn_prices: "🏷 Narxlar",
    admin_btn_refresh: "🔄 Buyurtma tekshirish",
    admin_btn_broadcast: "📣 Xabar yuborish",
    admin_btn_approve: "✅ Tasdiqlash",
    admin_btn_reject: "❌ Rad etish",
    admin_btn_back: "⬅️ Orqaga",
    admin_btn_reset_price: "♻️ Standart narx",
    admin_no_receipts: "Kutilayotgan cheklar yo'q.",
    admin_btn_msg_user: "💬 Foydalanuvchiga yozish",
    admin_receipt_caption:
      "🧾 Yangi to'lov cheki #{id}\n👤 Foydalanuvchi: {user_name} ({user_id})\n💵 Summa: {uzs} so'm (~${usd})",
    admin_topup_req_caption:
      "👨‍💼 Admin orqali to'ldirish so'rovi #{id}\n👤 Foydalanuvchi: {user_name} {user_handle}\n🆔 ID: {user_id}\n💵 Summa: {uzs} so'm (~${usd})",
    admin_receipt_approved: "✅ Tasdiqlandi (#{id}) — {admin_id}\nQo'shildi: ${usd} ({uzs} so'm)\nYangi balans: ${bal_usd}",
    admin_receipt_rejected: "❌ Rad etildi (#{id}) — {admin_id}",
    admin_receipt_already: "Bu chek allaqachon ko'rib chiqilgan ({status}).",
    admin_price_prompt:
      "🏷 Narxlarni boshqarish\n\nBrend nomini yozing (masalan: pubg, telegram, free fire, steam)\nyoki quyidagi mashhur brendlardan tanlang:",
    admin_price_no_match: "Hech narsa topilmadi. Boshqa nom bilan qidirib ko'ring.",
    admin_price_enter:
      "💵 {brand} — {sku}\nTur: {kind}\nYuPay baza narxi: {base}\nHozirgi narx: {current}\n\nYangi narxni USD da yuboring (masalan: 1.25 yoki 0.018):",
    admin_price_saved: "✅ Narx saqlandi!\n{sku} → ${price}",
    admin_price_reset: "♻️ Narx standart holatga qaytarildi ({sku}).",
    admin_price_invalid: "Noto'g'ri narx. Musbat raqam kiriting (masalan: 1.50).",
    admin_broadcast_prompt: "Xabar yuborish uchun: /broadcast <matn>",
    admin_refresh_prompt: "Buyurtma tekshirish uchun: /orderinfo <merchant_order_id>",
    admin_order_not_found: "Buyurtma topilmadi.",
    admin_no_orders: "Hali buyurtmalar yo'q.",
    admin_no_users: "Hali foydalanuvchilar yo'q.",
    admin_addbal_usage: "Foydalanish: /addbalance <telegram_id> <amount_usd>",
    admin_setprice_usage: "Foydalanish: /setprice <sku_id> <price_usd>",
    admin_resetprice_usage: "Foydalanish: /resetprice <sku_id>",
    admin_stats_tpl:
      "👥 Foydalanuvchilar: {users}\n📦 Buyurtmalar: {orders}\n🧾 Kutilayotgan cheklar: {pending}\n💵 Tushum: ${rev}",
    admin_merchant_tpl: "Merchant: {title}\nStatus: {status}\nBalans: ${balance}\nID: {id}",
    admin_broadcast_done: "Xabar yuborildi. Yuborildi: {ok}, xatolik: {fail}",
    admin_cancel: "Bekor qilindi.",
    admin_chat_msg:
      "💬 Online chat — yangi xabar (#{id})\n👤 Foydalanuvchi: {user_name} {user_handle}\n🆔 ID: {user_id}\n\n✉️ {text}",
    admin_btn_reply: "↩️ Javob berish",
    admin_chat_reply_prompt:
      "✍️ Foydalanuvchi {user_id} ga javob matnini yozing.\nBekor qilish uchun /cancel yuboring.",
    admin_chat_reply_sent: "✅ Javob foydalanuvchiga yuborildi ({user_id}).",
    admin_chat_reply_failed:
      "⚠️ Javob chatda saqlandi, lekin Telegram bot orqali yuborib bo'lmadi ({user_id}).",
    admin_chat_reply_prefix: "💬 Operator javobi:\n\n{text}",
  },
  ru: {
    choose_lang: "🌐 Tilni tanlang / Выберите язык / Choose language:",
    lang_saved: "✅ Язык изменён на русский.",
    welcome:
      "Добро пожаловать в Zenvoria, {name}! 🎮\n\nПополняйте любимые игры, покупайте подарочные карты, Telegram Stars и Premium быстро и безопасно.\n\nНажмите кнопку ниже, чтобы открыть мини-приложение.",
    open_app_btn: "🎮 Открыть Zenvoria",
    open_app_msg: "Открыть мини-приложение Zenvoria:",
    btn_catalog: "🎮 Каталог",
    btn_balance: "💰 Кошелёк",
    btn_topup: "💳 Пополнить",
    btn_orders: "📦 Заказы",
    btn_check: "🔎 Проверить TG",
    btn_lang: "🌐 Язык",
    topup_choose:
      "💳 Выберите способ пополнения баланса:",
    topup_btn_card: "🏧 Пополнить через банкомат",
    topup_btn_admin: "👨‍💼 Пополнить через админа",
    topup_btn_contact_admin: "💬 Написать админу",
    topup_btn_custom_amt: "✍️ Другая сумма",
    topup_btn_back: "⬅️ Назад",
    topup_admin_info:
      "👨‍💼 Пополнение через администратора:\n\nВыберите нужную сумму или введите свою — запрос сразу отправится админу.\n\nВаш Telegram ID: {user_id}",
    topup_admin_enter_amount:
      "✍️ Введите сумму пополнения в сумах (например: 50000).\nДля отмены отправьте /cancel.",
    topup_admin_invalid_amount:
      "⚠️ Некорректная сумма. Введите не менее 1 000 сум (например: 50000).",
    topup_admin_req_sent:
      "✅ Запрос на пополнение через админа отправлен (#{id})!\nСумма: {uzs} сум (~${usd})\nTelegram ID: {user_id}\n\nПосле подтверждения админом баланс обновится и придёт уведомление.",
    topup_admin_cancelled: "Отменено.",
    topup_info:
      "💳 Для пополнения баланса:\nКарта: 9860 1701 3016 2846\nИмя: Azizjon Ravshanov\n\nПосле оплаты отправьте фото чека этому боту.\nВ подписи укажите сумму в сумах (например: 50000).",
    wallet_balance: "💰 Ваш кошелёк:\n{uzs} сум (${usd})",
    no_orders: "У вас пока нет заказов.",
    orders_header: "📦 Ваши последние заказы:",
    receipt_received:
      "✅ Чек получен (#{id})!\nСумма: {uzs} сум (~${usd})\nБаланс пополнится после подтверждения админом.",
    receipt_need_amount:
      "ℹ️ При отправке чека укажите сумму в сумах в подписи к фото.\nНапример: добавьте подпись 50000.",
    receipt_approved_user:
      "🎉 Оплата подтверждена! (Чек #{id})\nНачислено: {uzs} сум (${usd})\nНовый баланс: {bal_uzs} сум (${bal_usd})",
    receipt_rejected_user:
      "❌ Ваш чек (#{id}) отклонён.\nЕсли есть вопросы, обратитесь к администратору.",
    receipt_too_big: "⚠️ Размер изображения должен быть меньше 5 МБ.",
    check_usage: "Использование: /check @username\nНапример: /check @telegram",
    check_checking: "🔎 Проверяем @{username}...",
    check_valid: "✅ Аккаунт Telegram найден!\nUsername: @{username}\nИмя: {name}{extra}\n\nМожно отправлять Stars и Premium.",
    check_invalid: "❌ Такой username в Telegram не найден или неверен: @{username}",
    check_error: "⚠️ Не удалось проверить сейчас: {reason}",
    forbidden: "Доступ запрещён.",
    error_generic: "Произошла ошибка. Попробуйте снова.",
    set_public_url: "Установите PUBLIC_URL для включения мини-приложения.",
    admin_title: "🛠 Админ-панель Zenvoria",
    admin_btn_balance: "💰 Баланс YuPay",
    admin_btn_orders: "📦 Заказы",
    admin_btn_stats: "📊 Статистика",
    admin_btn_users: "👥 Пользователи",
    admin_btn_receipts: "🧾 Чеки",
    admin_btn_prices: "🏷 Цены",
    admin_btn_refresh: "🔄 Обновить заказ",
    admin_btn_broadcast: "📣 Рассылка",
    admin_btn_approve: "✅ Подтвердить",
    admin_btn_reject: "❌ Отклонить",
    admin_btn_back: "⬅️ Назад",
    admin_btn_reset_price: "♻️ Сбросить цену",
    admin_no_receipts: "Ожидающих чеков нет.",
    admin_btn_msg_user: "💬 Написать пользователю",
    admin_receipt_caption:
      "🧾 Новый чек оплаты #{id}\n👤 Пользователь: {user_name} ({user_id})\n💵 Сумма: {uzs} сум (~${usd})",
    admin_topup_req_caption:
      "👨‍💼 Запрос на пополнение через админа #{id}\n👤 Пользователь: {user_name} {user_handle}\n🆔 ID: {user_id}\n💵 Сумма: {uzs} сум (~${usd})",
    admin_receipt_approved: "✅ Подтверждён (#{id}) — {admin_id}\nНачислено: ${usd} ({uzs} сум)\nНовый баланс: ${bal_usd}",
    admin_receipt_rejected: "❌ Отклонён (#{id}) — {admin_id}",
    admin_receipt_already: "Этот чек уже обработан ({status}).",
    admin_price_prompt:
      "🏷 Управление ценами\n\nВведите название бренда (например: pubg, telegram, free fire, steam)\nили выберите популярный бренд ниже:",
    admin_price_no_match: "Ничего не найдено. Попробуйте другой запрос.",
    admin_price_enter:
      "💵 {brand} — {sku}\nТип: {kind}\nБаза YuPay: {base}\nТекущая цена: {current}\n\nОтправьте новую цену в USD (например: 1.25 или 0.018):",
    admin_price_saved: "✅ Цена сохранена!\n{sku} → ${price}",
    admin_price_reset: "♻️ Цена сброшена к стандартной ({sku}).",
    admin_price_invalid: "Некорректная цена. Введите положительное число (например: 1.50).",
    admin_broadcast_prompt: "Для рассылки: /broadcast <текст>",
    admin_refresh_prompt: "Для проверки заказа: /orderinfo <merchant_order_id>",
    admin_order_not_found: "Заказ не найден.",
    admin_no_orders: "Заказов пока нет.",
    admin_no_users: "Пользователей пока нет.",
    admin_addbal_usage: "Использование: /addbalance <telegram_id> <amount_usd>",
    admin_setprice_usage: "Использование: /setprice <sku_id> <price_usd>",
    admin_resetprice_usage: "Использование: /resetprice <sku_id>",
    admin_stats_tpl:
      "👥 Пользователи: {users}\n📦 Заказы: {orders}\n🧾 Ожидают чеки: {pending}\n💵 Выручка: ${rev}",
    admin_merchant_tpl: "Merchant: {title}\nСтатус: {status}\nБаланс: ${balance}\nID: {id}",
    admin_broadcast_done: "Рассылка завершена. Отправлено: {ok}, ошибок: {fail}",
    admin_cancel: "Отменено.",
    admin_chat_msg:
      "💬 Онлайн-чат — новое сообщение (#{id})\n👤 Пользователь: {user_name} {user_handle}\n🆔 ID: {user_id}\n\n✉️ {text}",
    admin_btn_reply: "↩️ Ответить",
    admin_chat_reply_prompt:
      "✍️ Введите текст ответа для пользователя {user_id}.\nДля отмены отправьте /cancel.",
    admin_chat_reply_sent: "✅ Ответ отправлен пользователю ({user_id}).",
    admin_chat_reply_failed:
      "⚠️ Ответ сохранён в чате, но не удалось доставить через Telegram-бот ({user_id}).",
    admin_chat_reply_prefix: "💬 Ответ оператора:\n\n{text}",
  },
  en: {
    choose_lang: "🌐 Tilni tanlang / Выберите язык / Choose language:",
    lang_saved: "✅ Language set to English.",
    welcome:
      "Welcome to Zenvoria, {name}! 🎮\n\nTop up your favorite games, buy gift cards, Telegram Stars and Premium — fast and secure.\n\nTap the button below to open the mini app.",
    open_app_btn: "🎮 Open Zenvoria",
    open_app_msg: "Open the Zenvoria mini app:",
    btn_catalog: "🎮 Catalog",
    btn_balance: "💰 Wallet",
    btn_topup: "💳 Top up",
    btn_orders: "📦 Orders",
    btn_check: "🔎 Check TG",
    btn_lang: "🌐 Language",
    topup_choose:
      "💳 Choose a top-up method:",
    topup_btn_card: "🏧 Top up via ATM",
    topup_btn_admin: "👨‍💼 Top up via admin",
    topup_btn_contact_admin: "💬 Contact admin",
    topup_btn_custom_amt: "✍️ Enter custom amount",
    topup_btn_back: "⬅️ Back",
    topup_admin_info:
      "👨‍💼 Top up via admin:\n\nSelect an amount or enter your own — your request will be sent to the admin right away.\n\nYour Telegram ID: {user_id}",
    topup_admin_enter_amount:
      "✍️ Enter the amount in UZS (e.g. 50000).\nSend /cancel to cancel.",
    topup_admin_invalid_amount:
      "⚠️ Invalid amount. Enter at least 1,000 UZS (e.g. 50000).",
    topup_admin_req_sent:
      "✅ Your admin top-up request was sent (#{id})!\nAmount: {uzs} so'm (~${usd})\nTelegram ID: {user_id}\n\nYour balance will be credited once the admin approves it.",
    topup_admin_cancelled: "Cancelled.",
    topup_info:
      "💳 To top up your balance:\nCard: 9860 1701 3016 2846\nName: Azizjon Ravshanov\n\nAfter payment, send the receipt photo to this bot.\nInclude the amount in UZS in the caption (e.g. 50000).",
    wallet_balance: "💰 Your wallet:\n{uzs} so'm (${usd})",
    no_orders: "You have no orders yet.",
    orders_header: "📦 Your recent orders:",
    receipt_received:
      "✅ Receipt received (#{id})!\nAmount: {uzs} so'm (~${usd})\nYour balance will be credited after admin approval.",
    receipt_need_amount:
      "ℹ️ Please include the amount in UZS in the photo caption.\nExample: add caption 50000.",
    receipt_approved_user:
      "🎉 Payment approved! (Receipt #{id})\nCredited: {uzs} so'm (${usd})\nNew balance: {bal_uzs} so'm (${bal_usd})",
    receipt_rejected_user:
      "❌ Your receipt (#{id}) was rejected.\nPlease contact admin if you have questions.",
    receipt_too_big: "⚠️ Image size must be under 5 MB.",
    check_usage: "Usage: /check @username\nExample: /check @telegram",
    check_checking: "🔎 Checking @{username}...",
    check_valid: "✅ Telegram account found!\nUsername: @{username}\nName: {name}{extra}\n\nReady for Stars & Premium.",
    check_invalid: "❌ Telegram username not found or invalid: @{username}",
    check_error: "⚠️ Could not verify right now: {reason}",
    forbidden: "Access denied.",
    error_generic: "Something went wrong. Please try again.",
    set_public_url: "Set PUBLIC_URL to enable the mini app.",
    admin_title: "🛠 Zenvoria Admin Panel",
    admin_btn_balance: "💰 YuPay Balance",
    admin_btn_orders: "📦 Orders",
    admin_btn_stats: "📊 Stats",
    admin_btn_users: "👥 Users",
    admin_btn_receipts: "🧾 Receipts",
    admin_btn_prices: "🏷 Prices",
    admin_btn_refresh: "🔄 Refresh order",
    admin_btn_broadcast: "📣 Broadcast",
    admin_btn_approve: "✅ Approve",
    admin_btn_reject: "❌ Reject",
    admin_btn_back: "⬅️ Back",
    admin_btn_reset_price: "♻️ Reset price",
    admin_no_receipts: "No pending receipts.",
    admin_btn_msg_user: "💬 Message user",
    admin_receipt_caption:
      "🧾 New top-up receipt #{id}\n👤 User: {user_name} ({user_id})\n💵 Amount: {uzs} so'm (~${usd})",
    admin_topup_req_caption:
      "👨‍💼 Admin top-up request #{id}\n👤 User: {user_name} {user_handle}\n🆔 ID: {user_id}\n💵 Amount: {uzs} so'm (~${usd})",
    admin_receipt_approved: "✅ Approved (#{id}) — {admin_id}\nCredited: ${usd} ({uzs} so'm)\nNew balance: ${bal_usd}",
    admin_receipt_rejected: "❌ Rejected (#{id}) — {admin_id}",
    admin_receipt_already: "This receipt was already processed ({status}).",
    admin_price_prompt:
      "🏷 Price Manager\n\nSend a brand name to search (e.g. pubg, telegram, free fire, steam)\nor pick a popular brand below:",
    admin_price_no_match: "No brands matched. Try another search.",
    admin_price_enter:
      "💵 {brand} — {sku}\nType: {kind}\nYuPay base: {base}\nCurrent price: {current}\n\nSend the new price in USD (e.g. 1.25 or 0.018):",
    admin_price_saved: "✅ Price saved!\n{sku} → ${price}",
    admin_price_reset: "♻️ Price reset to default ({sku}).",
    admin_price_invalid: "Invalid price. Enter a positive number (e.g. 1.50).",
    admin_broadcast_prompt: "To broadcast: /broadcast <message>",
    admin_refresh_prompt: "To refresh an order: /orderinfo <merchant_order_id>",
    admin_order_not_found: "Order not found.",
    admin_no_orders: "No orders yet.",
    admin_no_users: "No users yet.",
    admin_addbal_usage: "Usage: /addbalance <telegram_id> <amount_usd>",
    admin_setprice_usage: "Usage: /setprice <sku_id> <price_usd>",
    admin_resetprice_usage: "Usage: /resetprice <sku_id>",
    admin_stats_tpl:
      "👥 Users: {users}\n📦 Orders: {orders}\n🧾 Pending receipts: {pending}\n💵 Revenue: ${rev}",
    admin_merchant_tpl: "Merchant: {title}\nStatus: {status}\nBalance: ${balance}\nID: {id}",
    admin_broadcast_done: "Broadcast done. Sent: {ok}, failed: {fail}",
    admin_cancel: "Cancelled.",
    admin_chat_msg:
      "💬 Online chat — new message (#{id})\n👤 User: {user_name} {user_handle}\n🆔 ID: {user_id}\n\n✉️ {text}",
    admin_btn_reply: "↩️ Reply",
    admin_chat_reply_prompt:
      "✍️ Type your reply for user {user_id}.\nSend /cancel to cancel.",
    admin_chat_reply_sent: "✅ Reply sent to user ({user_id}).",
    admin_chat_reply_failed:
      "⚠️ Reply saved in chat, but failed to deliver via Telegram bot ({user_id}).",
    admin_chat_reply_prefix: "💬 Operator reply:\n\n{text}",
  },
};

function normalizeLang(lang) {
  const code = String(lang || '').toLowerCase().slice(0, 2);
  return SUPPORTED_LANGS.includes(code) ? code : DEFAULT_LANG;
}

function t(lang, key, vars = {}) {
  const l = normalizeLang(lang);
  let str = (MESSAGES[l] && MESSAGES[l][key]) || MESSAGES[DEFAULT_LANG][key] || key;
  for (const [k, v] of Object.entries(vars)) {
    str = str.replaceAll(`{${k}}`, String(v ?? ''));
  }
  return str;
}

function langKeyboard(prefix = 'set_lang') {
  return [
    [
      { text: "🇺🇿 O'zbekcha", callback_data: `${prefix}:uz` },
      { text: "🇷🇺 Русский", callback_data: `${prefix}:ru` },
      { text: "🇬🇧 English", callback_data: `${prefix}:en` },
    ],
  ];
}

module.exports = { DEFAULT_LANG, SUPPORTED_LANGS, normalizeLang, t, langKeyboard };
