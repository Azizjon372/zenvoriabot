const tg = window.Telegram?.WebApp;
if (tg) { tg.ready(); tg.expand(); tg.enableClosingConfirmation?.(); }

const API = '/api';
const UZS_RATE = 12800;

// ---------- i18n (UZ / RU / EN) ----------
const SUPPORTED_LANGS = ['uz', 'ru', 'en'];
const I18N = {
  uz: {
    brand_sub: "O'yin donati va kartalar",
    nav_home: "Asosiy",
    nav_catalog: "Katalog",
    nav_orders: "Buyurtmalar",
    nav_profile: "Profil",
    nav_admin: "Admin",
    hero_title: "O'yiningizni soniyalarda to'ldiring ⚡",
    hero_sub: "PUBG, Free Fire, Mobile Legends, Steam, Telegram Stars va boshqalar.",
    hero_cta: "Katalogni ko'rish →",
    wallet_title: "💳 Hamyon",
    topup_btn: "Hisobni to'ldirish",
    categories: "Kategoriyalar",
    cat_all: "Barchasi",
    cat_topups: "Top-Up",
    cat_giftcards: "Sovg'a kartalar",
    popular: "Mashhur",
    see_all: "Barchasi",
    search_ph: "O'yin yoki karta qidirish...",
    no_results: "Hech narsa topilmadi",
    product_one: "mahsulot",
    product_many: "mahsulot",
    no_products: "Mahsulotlar mavjud emas",
    price_not_set: "Narx belgilanmagan",
    price_label: "Narx",
    qty_label: "Miqdor",
    amount_label: "Summa (USD",
    unit_suffix: "/dona",
    amount_kind: "Summa",
    check_id: "ID tekshirish",
    checking: "Tekshirilmoqda...",
    order_now: "Buyurtma berish",
    placing_order: "Yuborilmoqda...",
    enter_username: "Telegram @username kiriting",
    enter_player_id: "O'yinchi ID kiriting",
    enter_field: "Kiriting:",
    val_valid: "Topildi",
    val_verified_label: "Tasdiqlangan akkaunt",
    val_id_label: "ID",
    val_server_label: "Server",
    val_invalid: "Topilmadi / noto'g'ri",
    val_error: "⚠️ Tekshirib bo'lmadi (qayta urinib ko'ring)",
    val_unsupported: "ℹ️ Bu o'yin uchun ID tekshiruvi yo'q",
    val_try: "Sinab ko'ring:",
    order_placed_toast: "Buyurtma qabul qilindi! 🎉",
    order_placed_title: "Buyurtma berildi",
    status_label: "Holat",
    order_id_label: "Buyurtma ID",
    view_orders: "Buyurtmalarni ko'rish",
    no_orders: "Hali buyurtmalar yo'q.<br>Katalogdan xarid qiling!",
    open_from_tg: "Buyurtmalarni ko'rish uchun ilovani Telegram orqali oching.",
    code_label: "Kod",
    open_link: "Yetkazib berish havolasi",
    created_label: "Yaratilgan",
    delivered_label: "Yetkazilgan",
    reason_label: "Sabab",
    close: "Yopish",
    admin_required: "Admin ruxsati talab qilinadi.",
    admin_title: "🛠 Admin Panel",
    admin_sub: "Foydalanuvchilar, balans, narxlar va buyurtmalarni boshqarish",
    stat_users: "👥 Foydalanuvchilar",
    stat_orders: "📦 Buyurtmalar",
    stat_revenue: "💵 Tushum",
    stat_status: "📊 Holatlar",
    admin_topup: "💰 Balans to'ldirish",
    by_tg_id: "Telegram ID bo'yicha",
    amount_usd: "Summa (USD)",
    add_balance: "Balans qo'shish",
    enter_tid_amt: "Telegram ID va summani kiriting",
    balance_updated: "Balans yangilandi",
    admin_prices: "🏷 Mahsulot narxlari",
    editable: "tahrirlanadi",
    edited: "o'zgartirilgan",
    unit_price_usd: "Birlik narxi (USD)",
    price_usd: "Narx (USD)",
    save: "Saqlash",
    price_saved: "Narx saqlandi",
    recent_users: "👥 Oxirgi foydalanuvchilar",
    no_users: "Foydalanuvchilar yo'q",
    recent_orders: "📦 Oxirgi buyurtmalar",
    no_orders_short: "Buyurtmalar yo'q",
    topup_title: "Hisobni to'ldirish",
    topup_sub: "To'ldirish usulini tanlang",
    topup_atm_title: "Bankomatdan to'ldirish",
    topup_atm_sub: "Karta raqamiga to'lab chek yuboring",
    topup_amount_step_sub: "To'ldirmoqchi bo'lgan summani kiriting",
    topup_amount_label: "Summa (so'm)",
    topup_continue: "Davom etish →",
    topup_pay: "To'lash",
    topup_back: "← Orqaga",
    topup_change_amt: "← Summani o'zgartirish",
    topup_card_title: "To'lov uchun karta raqami",
    topup_copy: "Karta raqamini nusxalash",
    topup_copied: "Nusxalandi ✓",
    enter_amount: "Summa kiriting",
    amount_line: "Summa",
    card_line: "Karta",
    name_line: "Ism",
    upload_hint: "To'lov qilgach chek rasmini tanlab yuboring.",
    upload_btn: "Chekni yuborish",
    uploading: "Yuklanmoqda...",
    select_image: "Rasm tanlang",
    image_too_big: "Rasm 10MB dan kichik bo'lsin",
    receipt_sent: "Chek adminga yuborildi ✅",
    guest: "Mehmon",
    language: "Til",
    about_title: "Zenvoria haqida",
    about_text: "Zenvoria — o'yinlarga donat, sovg'a kartalari va Telegram Stars/Premium ni tez va xavfsiz xarid qilish platformasi. 24/7 tezkor yetkazib berish va qulay to'lovlar.",
    our_website: "Bizning veb-sayt",
    contact_operator: "Operator bilan bog'lanish",
    close_app: "Ilovani yopish",
    som: "so'm",
    lang_toast: "Til: O'zbekcha 🇺🇿",
    snow_on: "Qor yoqildi ❄️",
    snow_off: "Qor o'chirildi",
    online_chat: "Online chat",
    online_chat_sub: "Admin bilan tezkor aloqa",
    chat_title: "Online chat",
    chat_sub: "Xabaringiz to'g'ridan-to'g'ri admin botiga yuboriladi",
    chat_empty: "Savolingiz bormi? Quyida xabar yozing — admin tez orada javob beradi.",
    chat_placeholder: "Xabar yozing...",
    chat_send: "Yuborish",
    chat_sending: "Yuborilmoqda...",
    chat_sent: "Xabar adminga yuborildi ✅",
    chat_admin_label: "Admin",
    chat_you_label: "Siz",
    chat_need_text: "Xabar matnini kiriting",
    chat_refresh: "Yangilash",
    banner_kicker: "RASMIY • 24/7",
    banner_line1: "O‘YINLARGA",
    banner_line2: "TEZKOR DONAT",
    banner_cta: "XARID QILING",
  },
  ru: {
    brand_sub: "Донат игр и карты",
    nav_home: "Главная",
    nav_catalog: "Каталог",
    nav_orders: "Заказы",
    nav_profile: "Профиль",
    nav_admin: "Админ",
    hero_title: "Пополняйте игры за секунды ⚡",
    hero_sub: "PUBG, Free Fire, Mobile Legends, Steam, Telegram Stars и другое.",
    hero_cta: "Открыть каталог →",
    wallet_title: "💳 Кошелёк",
    topup_btn: "Пополнить баланс",
    categories: "Категории",
    cat_all: "Все",
    cat_topups: "Пополнения",
    cat_giftcards: "Подарочные карты",
    popular: "Популярное",
    see_all: "Все",
    search_ph: "Поиск игр и карт...",
    no_results: "Ничего не найдено",
    product_one: "товар",
    product_many: "товаров",
    no_products: "Нет доступных товаров",
    price_not_set: "Цена не указана",
    price_label: "Цена",
    qty_label: "Количество",
    amount_label: "Сумма (USD",
    unit_suffix: "/шт",
    amount_kind: "Сумма",
    check_id: "Проверить ID",
    checking: "Проверка...",
    order_now: "Заказать",
    placing_order: "Оформление...",
    enter_username: "Введите Telegram @username",
    enter_player_id: "Введите ID игрока",
    enter_field: "Введите:",
    val_valid: "Найден",
    val_verified_label: "Аккаунт подтверждён",
    val_id_label: "ID",
    val_server_label: "Сервер",
    val_invalid: "Не найден / неверно",
    val_error: "⚠️ Не удалось проверить (попробуйте снова)",
    val_unsupported: "ℹ️ Проверка ID недоступна для этой игры",
    val_try: "Попробуйте:",
    order_placed_toast: "Заказ оформлен! 🎉",
    order_placed_title: "Заказ создан",
    status_label: "Статус",
    order_id_label: "ID заказа",
    view_orders: "Мои заказы",
    no_orders: "Заказов пока нет.<br>Выберите товар в каталоге!",
    open_from_tg: "Откройте приложение через Telegram, чтобы видеть заказы.",
    code_label: "Код",
    open_link: "Ссылка выдачи",
    created_label: "Создан",
    delivered_label: "Выдан",
    reason_label: "Причина",
    close: "Закрыть",
    admin_required: "Требуются права администратора.",
    admin_title: "🛠 Админ-панель",
    admin_sub: "Управление пользователями, балансом, ценами и заказами",
    stat_users: "👥 Пользователи",
    stat_orders: "📦 Заказы",
    stat_revenue: "💵 Выручка",
    stat_status: "📊 Статусы",
    admin_topup: "💰 Пополнить баланс",
    by_tg_id: "по Telegram ID",
    amount_usd: "Сумма (USD)",
    add_balance: "Начислить",
    enter_tid_amt: "Введите Telegram ID и сумму",
    balance_updated: "Баланс обновлён",
    admin_prices: "🏷 Цены товаров",
    editable: "редактируется",
    edited: "изменено",
    unit_price_usd: "Цена за единицу (USD)",
    price_usd: "Цена (USD)",
    save: "Сохранить",
    price_saved: "Цена сохранена",
    recent_users: "👥 Новые пользователи",
    no_users: "Пользователей нет",
    recent_orders: "📦 Последние заказы",
    no_orders_short: "Заказов нет",
    topup_title: "Пополнение баланса",
    topup_sub: "Выберите способ пополнения",
    topup_atm_title: "Пополнить через банкомат",
    topup_atm_sub: "Оплата на карту и отправка чека",
    topup_amount_step_sub: "Введите сумму пополнения",
    topup_amount_label: "Сумма (сум)",
    topup_continue: "Продолжить →",
    topup_pay: "Оплатить",
    topup_back: "← Назад",
    topup_change_amt: "← Изменить сумму",
    topup_card_title: "Номер карты для оплаты",
    topup_copy: "Скопировать номер карты",
    topup_copied: "Скопировано ✓",
    enter_amount: "Введите сумму",
    amount_line: "Сумма",
    card_line: "Карта",
    name_line: "Имя",
    upload_hint: "После оплаты выберите фото чека и отправьте.",
    upload_btn: "Отправить чек",
    uploading: "Загрузка...",
    select_image: "Выберите изображение",
    image_too_big: "Размер изображения должен быть меньше 10 МБ",
    receipt_sent: "Чек отправлен админу ✅",
    guest: "Гость",
    language: "Язык",
    about_title: "О Zenvoria",
    about_text: "Zenvoria — быстрое и безопасное пополнение игр, подарочные карты и Telegram Stars/Premium. Круглосуточная мгновенная доставка и удобная оплата.",
    our_website: "Наш веб-сайт",
    contact_operator: "Связаться с оператором",
    close_app: "Закрыть приложение",
    som: "сум",
    lang_toast: "Язык: Русский 🇷🇺",
    snow_on: "Снег включён ❄️",
    snow_off: "Снег выключен",
    online_chat: "Онлайн-чат",
    online_chat_sub: "Быстрая связь с админом",
    chat_title: "Онлайн-чат",
    chat_sub: "Ваше сообщение сразу поступит в админ-бот",
    chat_empty: "Есть вопрос? Напишите сообщение ниже — админ скоро ответит.",
    chat_placeholder: "Напишите сообщение...",
    chat_send: "Отправить",
    chat_sending: "Отправка...",
    chat_sent: "Сообщение отправлено админу ✅",
    chat_admin_label: "Админ",
    chat_you_label: "Вы",
    chat_need_text: "Введите текст сообщения",
    chat_refresh: "Обновить",
    banner_kicker: "ОФИЦИАЛЬНО • 24/7",
    banner_line1: "ДОНАТ В ИГРЫ",
    banner_line2: "ЗА СЕКУНДЫ",
    banner_cta: "КУПИТЬ",
  },
  en: {
    brand_sub: "Game Top-Up & Cards",
    nav_home: "Home",
    nav_catalog: "Catalog",
    nav_orders: "Orders",
    nav_profile: "Profile",
    nav_admin: "Admin",
    hero_title: "Top up your game in seconds ⚡",
    hero_sub: "PUBG, Free Fire, Mobile Legends, Steam, Telegram Stars & more.",
    hero_cta: "Browse catalog →",
    wallet_title: "💳 Wallet",
    topup_btn: "Top up balance",
    categories: "Categories",
    cat_all: "All",
    cat_topups: "Top-Ups",
    cat_giftcards: "Gift Cards",
    popular: "Popular",
    see_all: "See all",
    search_ph: "Search games, cards...",
    no_results: "No results",
    product_one: "product",
    product_many: "products",
    no_products: "No products available",
    price_not_set: "Price not set",
    price_label: "Price",
    qty_label: "Quantity",
    amount_label: "Amount (USD",
    unit_suffix: "/unit",
    amount_kind: "Amount",
    check_id: "Check ID",
    checking: "Checking...",
    order_now: "Order now",
    placing_order: "Placing order...",
    enter_username: "Enter Telegram @username",
    enter_player_id: "Enter player ID",
    enter_field: "Enter:",
    val_valid: "Verified",
    val_verified_label: "Account verified",
    val_id_label: "ID",
    val_server_label: "Server",
    val_invalid: "Invalid / not found",
    val_error: "⚠️ Could not check (retry or order anyway)",
    val_unsupported: "ℹ️ This game has no ID check",
    val_try: "Try:",
    order_placed_toast: "Order placed! 🎉",
    order_placed_title: "Order placed",
    status_label: "Status",
    order_id_label: "Order ID",
    view_orders: "View orders",
    no_orders: "No orders yet.<br>Buy something from the catalog!",
    open_from_tg: "Open this app from Telegram to see your orders.",
    code_label: "Code",
    open_link: "Open delivery link",
    created_label: "Created",
    delivered_label: "Delivered",
    reason_label: "Reason",
    close: "Close",
    admin_required: "Admin access required.",
    admin_title: "🛠 Admin Panel",
    admin_sub: "Manage users, balances, prices and orders",
    stat_users: "👥 Users",
    stat_orders: "📦 Orders",
    stat_revenue: "💵 Revenue",
    stat_status: "📊 Status",
    admin_topup: "💰 Top up balance",
    by_tg_id: "by Telegram ID",
    amount_usd: "Amount (USD)",
    add_balance: "Add balance",
    enter_tid_amt: "Enter Telegram ID and amount",
    balance_updated: "Balance updated",
    admin_prices: "🏷 Product prices",
    editable: "editable",
    edited: "edited",
    unit_price_usd: "Unit price (USD)",
    price_usd: "Price (USD)",
    save: "Save",
    price_saved: "Price saved",
    recent_users: "👥 Recent users",
    no_users: "No users",
    recent_orders: "📦 Recent orders",
    no_orders_short: "No orders",
    topup_title: "Top up balance",
    topup_sub: "Choose a top-up method",
    topup_atm_title: "Top up via ATM",
    topup_atm_sub: "Transfer to card and upload receipt",
    topup_amount_step_sub: "Enter the amount to top up",
    topup_amount_label: "Amount (UZS)",
    topup_continue: "Continue →",
    topup_pay: "Pay",
    topup_back: "← Back",
    topup_change_amt: "← Change amount",
    topup_card_title: "Card number for payment",
    topup_copy: "Copy card number",
    topup_copied: "Copied ✓",
    enter_amount: "Enter amount",
    amount_line: "Amount",
    card_line: "Card",
    name_line: "Name",
    upload_hint: "After paying, choose and send the receipt photo.",
    upload_btn: "Send receipt",
    uploading: "Uploading...",
    select_image: "Select an image",
    image_too_big: "Image must be under 10MB",
    receipt_sent: "Receipt sent to admin ✅",
    guest: "Guest",
    language: "Language",
    about_title: "About Zenvoria",
    about_text: "Zenvoria — fast and secure game top-ups, gift cards and Telegram Stars/Premium. 24/7 instant delivery and convenient payments.",
    our_website: "Our website",
    contact_operator: "Contact operator",
    close_app: "Close app",
    som: "so'm",
    lang_toast: "Language: English 🇬🇧",
    snow_on: "Snow enabled ❄️",
    snow_off: "Snow disabled",
    online_chat: "Online chat",
    online_chat_sub: "Direct support with admin",
    chat_title: "Online chat",
    chat_sub: "Your message goes straight to the admin bot",
    chat_empty: "Have a question? Write below and an admin will reply shortly.",
    chat_placeholder: "Write a message...",
    chat_send: "Send",
    chat_sending: "Sending...",
    chat_sent: "Message sent to admin ✅",
    chat_admin_label: "Admin",
    chat_you_label: "You",
    chat_need_text: "Please enter a message",
    chat_refresh: "Refresh",
    banner_kicker: "OFFICIAL • 24/7",
    banner_line1: "INSTANT GAME",
    banner_line2: "TOP-UP & CARDS",
    banner_cta: "BUY NOW",
  },
};

function normLang(code) {
  const c = String(code || '').toLowerCase().slice(0, 2);
  return SUPPORTED_LANGS.includes(c) ? c : 'uz';
}

function detectInitialLang() {
  try {
    const saved = localStorage.getItem('zenvoria_lang');
    if (saved && SUPPORTED_LANGS.includes(saved)) return saved;
  } catch {}
  const tgLang = tg?.initDataUnsafe?.user?.language_code;
  if (tgLang) return normLang(tgLang);
  return 'uz';
}

const state = {
  user: null,
  initData: tg?.initData || '',
  route: 'home',
  lang: detectInitialLang(),
  catalog: null,
  brands: [],
  orders: [],
  isAdmin: false,
};

function t(key) {
  return (I18N[state.lang] && I18N[state.lang][key]) || I18N.uz[key] || key;
}

function catLabel(slug) {
  if (slug === 'top-ups') return t('cat_topups');
  if (slug === 'gift-cards') return t('cat_giftcards');
  return slug;
}

function applyStaticLang() {
  document.documentElement.lang = state.lang;
  document.querySelectorAll('[data-i18n]').forEach(el => {
    const k = el.getAttribute('data-i18n');
    if (k) el.textContent = t(k);
  });
  document.querySelectorAll('.lang-btn').forEach(btn => {
    btn.classList.toggle('active', btn.dataset.lang === state.lang);
  });
}

async function setLanguage(lang, { syncServer = true, notify = true } = {}) {
  state.lang = normLang(lang);
  try { localStorage.setItem('zenvoria_lang', state.lang); } catch {}
  applyStaticLang();
  render();
  if (notify) toast(t('lang_toast'), 1600);
  if (syncServer && state.initData) {
    try {
      await api('/user/lang', { method: 'POST', body: JSON.stringify({ lang: state.lang }) });
    } catch {}
  }
}

document.addEventListener('click', (e) => {
  const lb = e.target.closest('.lang-btn');
  if (lb && lb.dataset.lang) {
    setLanguage(lb.dataset.lang);
  }
});

// ---------- API helpers ----------
function getInitData() {
  const fromTg = window.Telegram?.WebApp?.initData || '';
  if (fromTg) {
    state.initData = fromTg;
    try { sessionStorage.setItem('zenvoria_init_data', fromTg); } catch {}
    return fromTg;
  }
  try {
    const hash = window.location.hash ? window.location.hash.slice(1) : '';
    if (hash) {
      const hp = new URLSearchParams(hash);
      const val = hp.get('tgWebAppData');
      if (val) {
        state.initData = val;
        sessionStorage.setItem('zenvoria_init_data', val);
        return val;
      }
    }
    const sp = new URLSearchParams(window.location.search);
    const sval = sp.get('tgWebAppData');
    if (sval) {
      state.initData = sval;
      sessionStorage.setItem('zenvoria_init_data', sval);
      return sval;
    }
    const saved = sessionStorage.getItem('zenvoria_init_data');
    if (saved) {
      state.initData = saved;
      return saved;
    }
  } catch {}
  return state.initData || '';
}

function parseUserFromInitData(initData) {
  if (!initData) return null;
  try {
    const raw = new URLSearchParams(initData).get('user');
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

async function api(path, opts = {}, _retried = false) {
  const headers = { 'Content-Type': 'application/json' };
  const initData = getInitData();
  let url = API + path;
  if (initData) {
    headers['X-Telegram-Init-Data'] = initData;
    headers['Authorization'] = `tma ${initData}`;
  } else if (state.user?.id) {
    const sep = url.includes('?') ? '&' : '?';
    url += `${sep}dev_user_id=${encodeURIComponent(state.user.id)}`;
  }
  const res = await fetch(url, { ...opts, headers: { ...headers, ...(opts.headers || {}) } });
  if (res.status === 401 && !_retried) {
    const fresh = window.Telegram?.WebApp?.initData || '';
    if (fresh && fresh !== initData) {
      state.initData = fresh;
      return api(path, opts, true);
    }
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || data.detail || `HTTP ${res.status}`);
  return data;
}

// ---------- Utils ----------
function money(v) { return Math.round(Number(v) * UZS_RATE).toLocaleString('uz-UZ') + ' ' + t('som'); }
function esc(s) { return String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }
function toast(msg, ms = 2600) {
  const tEl = document.getElementById('toast');
  tEl.textContent = msg; tEl.hidden = false;
  clearTimeout(tEl._t); tEl._t = setTimeout(() => tEl.hidden = true, ms);
}
function openModal(html) {
  document.getElementById('modal-body').innerHTML = html;
  document.getElementById('modal').hidden = false;
  document.body.style.overflow = 'hidden';
}
let chatPollTimer = null;
function stopChatPolling() {
  if (chatPollTimer) {
    clearInterval(chatPollTimer);
    chatPollTimer = null;
  }
}
function closeModal() {
  stopChatPolling();
  document.getElementById('modal').hidden = true;
  document.body.style.overflow = '';
}
document.addEventListener('click', (e) => {
  if (e.target.matches('[data-close]')) closeModal();
});

// ---------- Routing ----------
function setRoute(route) {
  state.route = route;
  document.querySelectorAll('.navbtn').forEach(b => b.classList.toggle('active', b.dataset.route === route));
  render();
}
document.querySelectorAll('.navbtn').forEach(b => b.addEventListener('click', () => setRoute(b.dataset.route)));

function render() {
  const v = document.getElementById('view');
  v.innerHTML = '<div class="spinner"></div>';
  switch (state.route) {
    case 'home': renderHome(v); break;
    case 'catalog': renderCatalog(v); break;
    case 'orders': renderOrders(v); break;
    case 'profile': renderProfile(v); break;
    case 'admin': renderAdmin(v); break;
  }
}

// ---------- Home ----------
async function renderHome(v) {
  if (!state.catalog) {
    try { state.catalog = await api('/catalog'); }
    catch (e) { v.innerHTML = `<div class="empty"><div class="emoji">⚠️</div><p>${esc(e.message)}</p></div>`; return; }
  }
  const cats = state.catalog.categories || [];
  const popular = (state.catalog.brands || []).slice(0, 8);
  v.innerHTML = `
    <div class="section" style="margin-bottom:16px">
      <div class="admin-card wallet-card" style="text-align:center">
        <svg class="snow-cap snow-cap-wallet" viewBox="0 0 360 22" preserveAspectRatio="none" aria-hidden="true">
          <defs>
            <linearGradient id="snowGradWallet" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stop-color="#ffffff" stop-opacity="0.96"/>
              <stop offset="70%" stop-color="#dff2ff" stop-opacity="0.92"/>
              <stop offset="100%" stop-color="#b7ddf8" stop-opacity="0.7"/>
            </linearGradient>
          </defs>
          <path fill="url(#snowGradWallet)" d="M0,15 Q18,2 42,8 Q66,14 90,6 Q116,-1 142,8 Q168,16 196,6 Q222,-2 248,8 Q274,15 300,6 Q326,-1 344,10 Q352,14 360,16 L360,22 L0,22 Z"/>
        </svg>
        <div class="admin-card-head" style="justify-content:center">
          <div class="admin-card-title">${esc(t('wallet_title'))}</div>
        </div>
        <div id="home-balance" style="font-size:28px;font-weight:800;color:var(--accent2);margin:6px 0 12px">0 ${esc(t('som'))}</div>
        <button class="btn btn-primary" id="btn-topup">${esc(t('topup_btn'))}</button>
      </div>
    </div>
    <button type="button" class="hero-banner" onclick="setRoute('catalog')" aria-label="${esc(t('hero_cta'))}">
      <img class="hero-banner-bg" src="/assets/zenvoria-banner-bg.jpg" alt="" aria-hidden="true" loading="eager" decoding="async" onerror="this.remove()" />
      <div class="hero-banner-scrim" aria-hidden="true"></div>
      <div class="hero-banner-copy">
        <span class="hero-banner-kicker">${esc(t('banner_kicker'))}</span>
        <span class="hero-banner-title">
          <span>${esc(t('banner_line1'))}</span>
          <span class="accent">${esc(t('banner_line2'))}</span>
        </span>
        <span class="hero-banner-cta"><span>${esc(t('banner_cta'))}</span></span>
      </div>
      <div class="hero-banner-mark" aria-hidden="true">Z</div>
    </button>
    <div class="section">
      <div class="section-head"><div class="section-title">${esc(t('categories'))}</div></div>
      <div class="cat-row">
        <div class="cat-chip active" data-cat=""><span class="dot"></span>${esc(t('cat_all'))}</div>
        ${cats.map(c => `<div class="cat-chip" data-cat="${esc(c)}"><span class="dot"></span>${esc(catLabel(c))}</div>`).join('')}
      </div>
    </div>
    <div class="section">
      <div class="section-head"><div class="section-title">${esc(t('popular'))}</div><button class="section-link" onclick="setRoute('catalog')">${esc(t('see_all'))}</button></div>
      <div class="brand-grid" id="popular-grid"></div>
    </div>
  `;
  const grid = document.getElementById('popular-grid');
  grid.innerHTML = popular.map(brandCard).join('');
  grid.querySelectorAll('.brand-card').forEach(el => el.addEventListener('click', () => openBrand(el.dataset.slug)));
  v.querySelectorAll('.cat-chip').forEach(c => c.addEventListener('click', () => {
    const cat = c.dataset.cat;
    v.querySelectorAll('.cat-chip').forEach(x => x.classList.remove('active'));
    c.classList.add('active');
    const filtered = cat ? state.catalog.brands.filter(b => b.category_slug === cat) : state.catalog.brands;
    grid.innerHTML = filtered.slice(0, 8).map(brandCard).join('');
    grid.querySelectorAll('.brand-card').forEach(el => el.addEventListener('click', () => openBrand(el.dataset.slug)));
  }));
  (async () => {
    try {
      const b = await api('/balance');
      const el = document.getElementById('home-balance');
      if (el) el.textContent = money(b.balance_usd);
    } catch {}
  })();
  const topupBtn = document.getElementById('btn-topup');
  if (topupBtn) topupBtn.addEventListener('click', openTopup);
}

function brandCard(b) {
  const countWord = b.product_count > 1 ? t('product_many') : t('product_one');
  return `<div class="brand-card" data-slug="${esc(b.slug)}">
    <div class="brand-logo">${b.logo_url ? `<img src="${esc(b.logo_url)}" alt="" loading="lazy" onerror="this.style.display='none'">` : '🎮'}</div>
    <div>
      <div class="brand-name">${esc(b.name)}</div>
      <div class="brand-meta">${esc(catLabel(b.category_slug))} · ${b.product_count} ${esc(countWord)}</div>
    </div>
  </div>`;
}

// ---------- Catalog ----------
async function renderCatalog(v) {
  if (!state.catalog) {
    try { state.catalog = await api('/catalog'); }
    catch (e) { v.innerHTML = `<div class="empty"><div class="emoji">⚠️</div><p>${esc(e.message)}</p></div>`; return; }
  }
  const cats = state.catalog.categories || [];
  v.innerHTML = `
    <div class="searchbar">
      <span>🔍</span>
      <input id="search" placeholder="${esc(t('search_ph'))}" />
    </div>
    <div class="cat-row" id="cat-row">
      <div class="cat-chip active" data-cat="">${esc(t('cat_all'))}</div>
      ${cats.map(c => `<div class="cat-chip" data-cat="${esc(c)}">${esc(catLabel(c))}</div>`).join('')}
    </div>
    <div class="brand-grid" id="catalog-grid" style="margin-top:14px"></div>
    <div id="catalog-empty" class="empty" hidden><div class="emoji">🔍</div><p>${esc(t('no_results'))}</p></div>
  `;
  const grid = document.getElementById('catalog-grid');
  function draw(list) {
    if (!list.length) { grid.innerHTML = ''; document.getElementById('catalog-empty').hidden = false; return; }
    document.getElementById('catalog-empty').hidden = true;
    grid.innerHTML = list.map(brandCard).join('');
    grid.querySelectorAll('.brand-card').forEach(el => el.addEventListener('click', () => openBrand(el.dataset.slug)));
  }
  draw(state.catalog.brands);
  let currentCat = '';
  function filter() {
    const q = document.getElementById('search').value.toLowerCase().trim();
    let list = state.catalog.brands;
    if (currentCat) list = list.filter(b => b.category_slug === currentCat);
    if (q) list = list.filter(b => (b.name + ' ' + b.slug + ' ' + b.category_name).toLowerCase().includes(q));
    draw(list);
  }
  document.getElementById('search').addEventListener('input', filter);
  document.getElementById('cat-row').addEventListener('click', (e) => {
    const chip = e.target.closest('.cat-chip');
    if (!chip) return;
    currentCat = chip.dataset.cat;
    document.querySelectorAll('#cat-row .cat-chip').forEach(x => x.classList.remove('active'));
    chip.classList.add('active');
    filter();
  });
}

// ---------- Brand detail ----------
async function openBrand(slug) {
  openModal('<div class="spinner"></div>');
  try {
    const brand = await api('/brand/' + encodeURIComponent(slug));
    const hero = brand.hero_image_url ? `<div class="brand-hero"><img src="${esc(brand.hero_image_url)}" alt="" onerror="this.parentElement.style.display='none'"></div>` : '';
    const productsHtml = brand.products.map(p => {
      const skus = p.skus.map(s => {
        const hasPrice = !!s.has_override;
        const price = hasPrice
          ? (s.kind === 'fixed' ? money(s.price_usd) : (s.kind === 'unit' ? `${money(s.unit_price_usd)}${t('unit_suffix')}` : t('amount_kind')))
          : t('price_not_set');
        const retail = s.retail_price_usd ? `<span class="sku-retail">${money(s.retail_price_usd)}</span>` : '';
        return `<div class="sku" data-sku='${esc(JSON.stringify({sku:s,product:p,brand}))}'>
          <div>
            <div class="sku-name">${esc(s.name)}</div>
            ${s.kind !== 'fixed' ? `<div class="sku-meta" style="font-size:11px;color:var(--muted)">${s.kind === 'unit' ? `min ${s.min_qty} max ${s.max_qty}` : `min $${s.min_amount_usd} max $${s.max_amount_usd}`}</div>` : ''}
          </div>
          <div><span class="sku-price">${esc(price)}</span>${retail}</div>
        </div>`;
      }).join('');
      return `<div class="product">
        <div class="product-head">
          <div class="product-img">${p.skus[0]?.image_url ? `<img src="${esc(p.skus[0].image_url)}" alt="">` : '🎮'}</div>
          <div><div class="product-title">${esc(p.name)}</div><div class="product-sub">${esc(p.kind.replace('_',' '))}</div></div>
        </div>
        <div class="sku-list">${skus}</div>
      </div>`;
    }).join('');
    openModal(`
      ${hero}
      <div style="display:flex;align-items:center;gap:12px;margin-bottom:14px">
        <div class="product-img" style="width:48px;height:48px">${brand.logo_url ? `<img src="${esc(brand.logo_url)}" alt="">` : '🎮'}</div>
        <div><div class="product-title" style="font-size:18px">${esc(brand.name)}</div><div class="product-sub">${esc(catLabel(brand.category_slug))}${brand.region ? ' · ' + esc(brand.region) : ''}</div></div>
      </div>
      ${productsHtml || `<div class="empty"><p>${esc(t('no_products'))}</p></div>`}
    `);
    document.querySelectorAll('#modal-body .sku').forEach(el => {
      el.addEventListener('click', () => {
        const d = JSON.parse(el.dataset.sku);
        openOrder(d.brand, d.product, d.sku);
      });
    });
  } catch (e) {
    openModal(`<div class="empty"><div class="emoji">⚠️</div><p>${esc(e.message)}</p></div>`);
  }
}

// ---------- Order flow ----------
function localizedObj(obj) {
  if (!obj) return '';
  return obj[state.lang] || obj.uz || obj.ru || obj.en || '';
}

function openOrder(brand, product, sku) {
  const fields = product.required_fields || [];
  const fieldsHtml = fields.map(f => {
    const ph = localizedObj(f.placeholder);
    const label = localizedObj(f.label) || f.key;
    return `<div class="field">
      <label>${esc(label)}${f.required ? ' *' : ''}</label>
      <input name="${esc(f.key)}" placeholder="${esc(ph)}" ${f.pattern ? `pattern="${esc(f.pattern)}"` : ''} ${f.required ? 'required' : ''} />
    </div>`;
  }).join('');

  let amountField = '';
  if (sku.kind === 'unit') {
    amountField = `<div class="field"><label>${esc(t('qty_label'))} (${sku.min_qty}–${sku.max_qty})</label><input name="quantity" type="number" min="${sku.min_qty}" max="${sku.max_qty}" value="${sku.min_qty || 1}" required /></div>`;
  } else if (sku.kind === 'amount') {
    amountField = `<div class="field"><label>${esc(t('amount_label'))}, ${sku.min_amount_usd}–${sku.max_amount_usd})</label><input name="amount_usd" type="number" step="0.01" min="${sku.min_amount_usd}" max="${sku.max_amount_usd}" value="${sku.min_amount_usd}" required /></div>`;
  }

  const hasPrice = !!sku.has_override;
  const expectedPrice = hasPrice ? (sku.kind === 'fixed' ? sku.price_usd
    : sku.kind === 'unit' ? (Number(sku.unit_price_usd) * (sku.min_qty || 1)).toFixed(2)
    : (Number(sku.unit_price_usd) * Number(sku.min_amount_usd)).toFixed(2)) : null;

  openModal(`
    <div class="product-title" style="font-size:18px;margin-bottom:4px">${esc(sku.name)}</div>
    <div class="product-sub" style="margin-bottom:14px">${esc(brand.name)} · ${esc(product.name)}</div>
    <div class="field"><label>${esc(t('price_label'))}</label><input value="${esc(hasPrice ? money(expectedPrice) : t('price_not_set'))}" disabled /></div>
    ${fieldsHtml}
    ${amountField}
    <div id="validate-box"></div>
    <div style="display:flex;gap:10px;margin-top:6px">
      ${fields.length ? `<button class="btn btn-secondary" id="btn-validate">${esc(t('check_id'))}</button>` : ''}
      <button class="btn btn-primary" id="btn-order" ${hasPrice ? '' : 'disabled'}>${esc(hasPrice ? t('order_now') : t('price_not_set'))}</button>
    </div>
  `);

  const modalBody = document.getElementById('modal-body');
  const btnValidate = modalBody.querySelector('#btn-validate');
  if (btnValidate) {
    btnValidate.addEventListener('click', async () => {
      const fd = collectFields(modalBody, fields);
      const hasUsername = fields.find(f => f.key === 'username');
      const hasPlayerId = fields.find(f => f.key === 'player_id');
      if (hasUsername && !fd.username) { toast(t('enter_username')); return; }
      if (hasPlayerId && !fd.player_id) { toast(t('enter_player_id')); return; }
      btnValidate.disabled = true; btnValidate.textContent = t('checking');
      try {
        const r = await api('/validate', { method: 'POST', body: JSON.stringify({ brand: brand.slug, ...fd }) });
        const box = document.getElementById('validate-box');
        if (r.status === 'valid') {
          const displayName = (r.name || fd.username || fd.player_id || t('val_valid')).toString().trim();
          const metaParts = [];
          if (fd.username) metaParts.push(`@${String(fd.username).replace(/^@+/, '')}`);
          if (fd.player_id) metaParts.push(`${t('val_id_label')}: ${fd.player_id}`);
          if (fd.server_id) metaParts.push(`${t('val_server_label')}: ${fd.server_id}`);
          if (r.extra && !metaParts.includes(String(r.extra))) metaParts.push(String(r.extra));
          const metaText = metaParts.join(' · ') || brand.name;
          box.innerHTML = `
            <div class="val-card" role="status" aria-live="polite">
              <div class="val-avatar-wrap" aria-hidden="true">
                <div class="val-avatar">
                  <svg width="24" height="24" viewBox="0 0 24 24" fill="none"><path d="M5.5 12.5L9.8 16.8L18.5 7.5" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></svg>
                </div>
              </div>
              <div class="val-info">
                <div class="val-kicker"><span class="val-kicker-dot"></span>${esc(t('val_verified_label'))}</div>
                <div class="val-name">${esc(displayName)}</div>
                <div class="val-meta">${esc(metaText)}</div>
              </div>
            </div>`;
        } else if (r.status === 'invalid') {
          const reason = r.reason ? ` (${esc(r.reason)})` : '';
          box.innerHTML = `
            <div class="validate-result invalid" role="alert">
              <div class="val-status-icon" aria-hidden="true">
                <svg width="15" height="15" viewBox="0 0 20 20" fill="none"><path d="M6 6L14 14M14 6L6 14" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/></svg>
              </div>
              <div><b>${esc(t('val_invalid'))}</b>${reason}</div>
            </div>`;
        } else {
          const cls = r.status || 'error';
          const msg = r.status === 'unsupported' ? t('val_unsupported') : t('val_error');
          box.innerHTML = `<div class="validate-result ${esc(cls)}">${esc(msg)}</div>`;
        }
        if (r.suggested_brands?.length) box.innerHTML += `<div class="validate-result error">${esc(t('val_try'))} ${r.suggested_brands.map(esc).join(', ')}</div>`;
      } catch (e) { toast(e.message); }
      finally { btnValidate.disabled = false; btnValidate.textContent = t('check_id'); }
    });
  }

  modalBody.querySelector('#btn-order').addEventListener('click', async () => {
    const fd = collectFields(modalBody, fields);
    for (const f of fields) {
      if (f.required && !fd[f.key]) {
        toast(`${t('enter_field')} ${localizedObj(f.label) || f.key}`);
        return;
      }
    }
    const round2 = (v) => {
      const n = Number(v);
      return Number.isFinite(n) ? Number((Math.round((n + Number.EPSILON) * 100) / 100).toFixed(2)) : undefined;
    };
    const body = {
      sku_id: sku.sku_id,
      brand_slug: brand.slug,
      product_name: product.name,
      sku_name: sku.name,
      expected_price: round2(expectedPrice),
      fulfillment_data: fd,
    };
    const qInput = modalBody.querySelector('input[name="quantity"]');
    const aInput = modalBody.querySelector('input[name="amount_usd"]');
    if (qInput) body.quantity = Number(qInput.value);
    if (aInput) body.amount_usd = round2(aInput.value);
    if (sku.kind === 'unit' && qInput) body.expected_price = round2(Number(sku.unit_price_usd) * Number(qInput.value));
    if (sku.kind === 'amount' && aInput) body.expected_price = round2(Number(sku.unit_price_usd) * Number(aInput.value));

    const btn = modalBody.querySelector('#btn-order');
    btn.disabled = true; btn.textContent = t('placing_order');
    try {
      const r = await api('/order', { method: 'POST', body: JSON.stringify(body) });
      closeModal();
      toast(t('order_placed_toast'));
      state.orders = [];
      if (state.route === 'orders') renderOrders(document.getElementById('view'));
      openModal(`
        <div style="text-align:center;padding:10px 0">
          <div style="font-size:48px;margin-bottom:8px">🎉</div>
          <div class="product-title" style="font-size:18px">${esc(t('order_placed_title'))}</div>
          <div class="product-sub" style="margin:8px 0 14px">${esc(t('status_label'))}: ${esc(r.status)} · ${esc(money(r.price_usd))}</div>
          <div class="order-meta">${esc(t('order_id_label'))}: ${esc(r.merchant_order_id)}</div>
          <button class="btn btn-primary" style="margin-top:14px" onclick="closeModal();setRoute('orders')">${esc(t('view_orders'))}</button>
        </div>
      `);
    } catch (e) {
      toast(e.message);
    } finally {
      btn.disabled = false; btn.textContent = t('order_now');
    }
  });
}

function collectFields(root, fields) {
  const fd = {};
  fields.forEach(f => {
    const el = root.querySelector(`[name="${f.key}"]`);
    if (el) fd[f.key] = el.value.trim();
  });
  return fd;
}

// ---------- Orders ----------
async function renderOrders(v) {
  v.innerHTML = '<div class="spinner"></div>';
  try {
    const rows = await api('/orders');
    state.orders = rows;
    if (!rows.length) {
      v.innerHTML = `<div class="empty"><div class="emoji">📦</div><p>${t('no_orders')}</p></div>`;
      return;
    }
    v.innerHTML = rows.map(orderCard).join('');
    v.querySelectorAll('.order-card').forEach(card => {
      card.addEventListener('click', async () => {
        const id = card.dataset.id;
        try {
          const r = await api('/order/' + encodeURIComponent(id));
          showOrderDetail(r);
        } catch (e) { toast(e.message); }
      });
    });
  } catch (e) {
    v.innerHTML = `<div class="empty"><div class="emoji">⚠️</div><p>${esc(e.message)}</p><p style="font-size:11px;margin-top:8px">${esc(t('open_from_tg'))}</p></div>`;
  }
}

function orderCard(r) {
  const status = r.status || 'paid';
  const cls = status === 'delivered' ? 'status-delivered' : (status.includes('fail') ? 'status-failed' : 'status-paid');
  const delivery = r.delivery || (r.delivery_json ? JSON.parse(r.delivery_json) : null);
  let codeHtml = '';
  if (delivery && delivery.code) codeHtml = `<div class="order-code">${esc(t('code_label'))}: ${esc(delivery.code)}</div>`;
  else if (delivery && delivery.url) codeHtml = `<div class="order-code"><a href="${esc(delivery.url)}" target="_blank" style="color:var(--accent2)">${esc(t('open_link'))}</a></div>`;
  return `<div class="order-card" data-id="${esc(r.merchant_order_id)}">
    <div class="order-head">
      <div class="order-title">${esc(r.sku_name || r.sku_id)}</div>
      <div class="order-status ${cls}">${esc(status)}</div>
    </div>
    <div class="order-meta">${esc(r.product_name || '')} · ${money(r.price_usd)} · ${new Date(r.created_at).toLocaleString()}</div>
    ${r.failure_reason ? `<div class="order-meta" style="color:var(--bad);margin-top:4px">⚠️ ${esc(r.failure_reason)}</div>` : ''}
    ${codeHtml}
  </div>`;
}

function showOrderDetail(r) {
  const delivery = r.delivery;
  let codeHtml = '';
  if (delivery?.code) codeHtml = `<div class="order-code">${esc(t('code_label'))}: ${esc(delivery.code)}</div>`;
  else if (delivery?.url) codeHtml = `<div class="order-code"><a href="${esc(delivery.url)}" target="_blank" style="color:var(--accent2)">${esc(t('open_link'))}</a></div>`;
  openModal(`
    <div class="product-title" style="font-size:18px;margin-bottom:8px">${esc(r.sku_id)}</div>
    <div class="order-meta">${esc(t('status_label'))}: <b>${esc(r.status)}</b></div>
    <div class="order-meta">${esc(t('price_label'))}: ${money(r.price_usd)}</div>
    <div class="order-meta">${esc(t('created_label'))}: ${new Date(r.created_at).toLocaleString()}</div>
    ${r.delivered_at ? `<div class="order-meta">${esc(t('delivered_label'))}: ${new Date(r.delivered_at).toLocaleString()}</div>` : ''}
    ${r.failure_reason ? `<div class="order-meta" style="color:var(--bad)">${esc(t('reason_label'))}: ${esc(r.failure_reason)}</div>` : ''}
    ${codeHtml}
    <button class="btn btn-secondary" style="margin-top:14px" onclick="closeModal()">${esc(t('close'))}</button>
  `);
}

// ---------- Admin ----------
async function renderAdmin(v) {
  if (!state.isAdmin) {
    v.innerHTML = `<div class="empty"><div class="emoji">🔒</div><p>${esc(t('admin_required'))}</p></div>`;
    return;
  }
  v.innerHTML = '<div class="spinner"></div>';
  try {
    const [stats, users, orders, products] = await Promise.all([
      api('/admin/stats'),
      api('/admin/users'),
      api('/admin/orders'),
      api('/admin/products'),
    ]);
    const byStatus = (stats.by_status || []).map(s => `${esc(s.status || 'unknown')}: ${s.c}`).join(' · ');
    v.innerHTML = `
      <div class="admin-hero">
        <h2>${esc(t('admin_title'))}</h2>
        <p>${esc(t('admin_sub'))}</p>
      </div>
      <div class="stat-grid">
        <div class="stat-card"><div class="stat-label">${esc(t('stat_users'))}</div><div class="stat-value">${stats.users}</div></div>
        <div class="stat-card"><div class="stat-label">${esc(t('stat_orders'))}</div><div class="stat-value">${stats.orders}</div></div>
        <div class="stat-card"><div class="stat-label">${esc(t('stat_revenue'))}</div><div class="stat-value">${money(stats.revenue_usd)}</div></div>
        <div class="stat-card"><div class="stat-label">${esc(t('stat_status'))}</div><div class="stat-sub">${byStatus || '—'}</div></div>
      </div>
      <div class="admin-card">
        <div class="admin-card-head"><div class="admin-card-title">${esc(t('admin_topup'))}</div><span class="admin-badge">${esc(t('by_tg_id'))}</span></div>
        <div class="field"><label>Telegram ID</label><input class="admin-input" id="bal-tid" type="number" placeholder="5494002744" /></div>
        <div class="field"><label>${esc(t('amount_usd'))}</label><input class="admin-input" id="bal-amt" type="number" step="0.01" placeholder="10" /></div>
        <button class="admin-btn admin-btn-primary" id="bal-btn" style="width:100%">${esc(t('add_balance'))}</button>
      </div>
      <div class="admin-card">
        <div class="admin-card-head"><div class="admin-card-title">${esc(t('admin_prices'))}</div><span class="admin-badge">${esc(t('editable'))}</span></div>
        <div id="prod-list" class="admin-list"></div>
      </div>
      <div class="admin-card">
        <div class="admin-card-head"><div class="admin-card-title">${esc(t('recent_users'))}</div></div>
        <div class="admin-list">
          ${(users || []).slice(0, 15).map(u => `<div class="admin-item"><span>#${esc(u.telegram_id)} ${esc(u.first_name || '')}</span><span class="meta">@${esc(u.username || '-')}</span></div>`).join('') || `<div class="empty">${esc(t('no_users'))}</div>`}
        </div>
      </div>
      <div class="admin-card">
        <div class="admin-card-head"><div class="admin-card-title">${esc(t('recent_orders'))}</div></div>
        ${(orders || []).slice(0, 20).map(orderCard).join('') || `<div class="empty"><p>${esc(t('no_orders_short'))}</p></div>`}
      </div>
    `;
    const balBtn = v.querySelector('#bal-btn');
    if (balBtn) {
      balBtn.addEventListener('click', async () => {
        const tid = Number(v.querySelector('#bal-tid').value);
        const amt = Number(v.querySelector('#bal-amt').value);
        if (!tid || !isFinite(amt)) { toast(t('enter_tid_amt')); return; }
        balBtn.disabled = true;
        try {
          const r = await api('/admin/balance/add', { method: 'POST', body: JSON.stringify({ telegram_id: tid, amount: amt }) });
          toast(`${t('balance_updated')}: $${Number(r.balance_usd).toFixed(2)}`);
        } catch (e) { toast(e.message); }
        finally { balBtn.disabled = false; }
      });
    }
    const prodList = v.querySelector('#prod-list');
    if (prodList) {
      prodList.innerHTML = (products || []).map(p => {
        const val = p.sku_kind === 'unit' || p.sku_kind === 'amount' ? (p.unit_price_usd || '') : (p.price_usd || '');
        const label = p.sku_kind === 'unit' || p.sku_kind === 'amount' ? t('unit_price_usd') : t('price_usd');
        return `<div class="admin-item" style="flex-direction:column;align-items:stretch;gap:8px">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px">
            <span style="font-weight:600">${esc(p.brand_name)} · ${esc(p.product_name)}</span>
            ${p.has_override ? `<span class="admin-badge">${esc(t('edited'))}</span>` : ''}
          </div>
          <div style="font-size:11px;color:var(--muted)">${esc(p.sku_name)} · ${esc(p.sku_kind)}</div>
          <div class="admin-row">
            <input class="admin-input" type="number" step="0.000001" data-sku="${esc(p.sku_id)}" data-kind="${esc(p.sku_kind)}" value="${esc(val)}" placeholder="${esc(label)}" />
            <button class="admin-btn admin-btn-primary" data-save="${esc(p.sku_id)}">${esc(t('save'))}</button>
          </div>
        </div>`;
      }).join('');
      prodList.querySelectorAll('[data-save]').forEach(btn => {
        btn.addEventListener('click', async () => {
          const skuId = btn.dataset.save;
          const input = prodList.querySelector(`input[data-sku="${skuId}"]`);
          const kind = input.dataset.kind;
          const val = input.value;
          const body = { sku_id: skuId };
          if (kind === 'unit' || kind === 'amount') body.unit_price_usd = Number(val);
          else body.price_usd = Number(val);
          btn.disabled = true;
          try {
            await api('/admin/product/price', { method: 'POST', body: JSON.stringify(body) });
            toast(t('price_saved'));
          } catch (e) { toast(e.message); }
          finally { btn.disabled = false; }
        });
      });
    }
    v.querySelectorAll('.order-card').forEach(card => {
      card.addEventListener('click', async () => {
        const id = card.dataset.id;
        try {
          const r = await api('/admin/order/' + encodeURIComponent(id) + '/refresh', { method: 'POST' });
          showOrderDetail(r);
        } catch (e) { toast(e.message); }
      });
    });
  } catch (e) {
    v.innerHTML = `<div class="empty"><div class="emoji">⚠️</div><p>${esc(e.message)}</p></div>`;
  }
}

// ---------- Top up ----------
function readFileAsDataUrl(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ''));
    reader.onerror = () => reject(new Error('Could not read image file'));
    reader.readAsDataURL(file);
  });
}

async function readAndCompressImage(file) {
  const dataUrl = await readFileAsDataUrl(file);
  try {
    const img = await new Promise((resolve, reject) => {
      const el = new Image();
      el.onload = () => resolve(el);
      el.onerror = () => reject(new Error('Image decode failed'));
      el.src = dataUrl;
    });
    const maxDim = 1600;
    let { width, height } = img;
    if (width > maxDim || height > maxDim) {
      const ratio = Math.min(maxDim / width, maxDim / height);
      width = Math.max(1, Math.round(width * ratio));
      height = Math.max(1, Math.round(height * ratio));
    }
    const canvas = document.createElement('canvas');
    canvas.width = width;
    canvas.height = height;
    const ctx = canvas.getContext('2d');
    ctx.drawImage(img, 0, 0, width, height);
    return canvas.toDataURL('image/jpeg', 0.82);
  } catch {
    // Fallback to raw data URL (e.g. if browser canvas cannot decode format)
    return dataUrl;
  }
}

const TOPUP_CARD_RAW = '9860170130162846';
const TOPUP_CARD_DISPLAY = '9860 1701 3016 2846';
const TOPUP_HOLDER = 'Azizjon Ravshanov';
const TOPUP_PRESETS = [25000, 50000, 100000, 250000];

function copyText(text) {
  if (navigator.clipboard && navigator.clipboard.writeText) {
    return navigator.clipboard.writeText(text).catch(() => fallbackCopy(text));
  }
  return fallbackCopy(text);
}

function fallbackCopy(text) {
  const ta = document.createElement('textarea');
  ta.value = text;
  ta.setAttribute('readonly', '');
  ta.style.position = 'fixed';
  ta.style.opacity = '0';
  document.body.appendChild(ta);
  ta.select();
  try { document.execCommand('copy'); } catch {}
  document.body.removeChild(ta);
  return Promise.resolve();
}

function openTopup() {
  openModal(`
    <div class="product-title" style="font-size:18px;margin-bottom:4px">${esc(t('topup_title'))}</div>
    <div class="product-sub" style="margin-bottom:14px">${esc(t('topup_sub'))}</div>
    <button type="button" class="topup-method-btn" id="topup-atm-btn">
      <div class="topup-method-icon">🏧</div>
      <div>
        <div class="topup-method-title">${esc(t('topup_atm_title'))}</div>
        <div class="topup-method-sub">${esc(t('topup_atm_sub'))}</div>
      </div>
      <div class="topup-method-arrow">›</div>
    </button>
  `);
  const atmBtn = document.getElementById('topup-atm-btn');
  if (atmBtn) atmBtn.addEventListener('click', () => openTopupAmountStep());
}

function openTopupAmountStep(initialAmt = '') {
  openModal(`
    <button type="button" class="topup-back" id="topup-back-methods">${esc(t('topup_back'))}</button>
    <div class="product-title" style="font-size:18px;margin-bottom:4px">${esc(t('topup_atm_title'))}</div>
    <div class="product-sub" style="margin-bottom:14px">${esc(t('topup_amount_step_sub'))}</div>
    <div class="field"><label>${esc(t('topup_amount_label'))}</label><input id="topup-amount" type="number" inputmode="numeric" step="1000" min="1000" value="${esc(initialAmt)}" placeholder="50000" /></div>
    <div class="topup-presets">
      ${TOPUP_PRESETS.map(p => `<button type="button" class="topup-preset" data-amt="${p}">${Number(p).toLocaleString('uz-UZ')} ${esc(t('som'))}</button>`).join('')}
    </div>
    <button type="button" class="btn btn-primary" id="topup-continue">${esc(t('topup_continue'))}</button>
  `);
  document.getElementById('topup-back-methods')?.addEventListener('click', openTopup);
  const amtInput = document.getElementById('topup-amount');
  document.querySelectorAll('.topup-preset').forEach(btn => {
    btn.addEventListener('click', () => {
      if (amtInput) amtInput.value = btn.dataset.amt;
      document.querySelectorAll('.topup-preset').forEach(b => b.classList.toggle('active', b === btn));
    });
  });
  document.getElementById('topup-continue')?.addEventListener('click', () => {
    const amt = Number(amtInput?.value);
    if (!isFinite(amt) || amt < 1000) { toast(t('enter_amount')); return; }
    openTopupReceiptStep(amt);
  });
  amtInput?.focus();
}

function openTopupReceiptStep(amt) {
  openModal(`
    <button type="button" class="topup-back" id="topup-back-amount">${esc(t('topup_change_amt'))}</button>
    <div class="product-title" style="font-size:18px;margin-bottom:10px">${esc(t('topup_atm_title'))}</div>
    <div class="topup-card">
      <div class="topup-card-label">${esc(t('topup_card_title'))}</div>
      <div class="topup-card-number">${esc(TOPUP_CARD_DISPLAY)}</div>
      <button type="button" class="topup-copy-btn" id="topup-copy-btn">${esc(t('topup_copy'))}</button>
      <div class="topup-card-meta">
        <span>${esc(TOPUP_HOLDER)}</span>
        <b>${Number(amt).toLocaleString('uz-UZ')} ${esc(t('som'))}</b>
      </div>
    </div>
    <p style="font-size:12px;color:var(--muted);margin-bottom:10px">${esc(t('upload_hint'))}</p>
    <input type="file" id="topup-file" class="topup-file-input" accept="image/*,.jpg,.jpeg,.png,.webp,.heic" />
    <div id="topup-preview"></div>
    <div id="topup-status" style="font-size:12px;margin-top:8px;color:var(--muted)"></div>
    <button type="button" class="btn btn-primary" id="topup-upload" style="margin-top:10px" disabled>${esc(t('upload_btn'))}</button>
  `);

  document.getElementById('topup-back-amount')?.addEventListener('click', () => openTopupAmountStep(String(amt)));
  const copyBtn = document.getElementById('topup-copy-btn');
  if (copyBtn) {
    copyBtn.addEventListener('click', async () => {
      await copyText(TOPUP_CARD_RAW);
      copyBtn.classList.add('copied');
      copyBtn.textContent = t('topup_copied');
      toast(t('topup_copied'), 1500);
      setTimeout(() => {
        copyBtn.classList.remove('copied');
        copyBtn.textContent = t('topup_copy');
      }, 2200);
    });
  }

  const fileInput = document.getElementById('topup-file');
  const preview = document.getElementById('topup-preview');
  const statusEl = document.getElementById('topup-status');
  const uploadBtn = document.getElementById('topup-upload');
  if (fileInput && preview && uploadBtn) {
    fileInput.addEventListener('change', async () => {
      const f = fileInput.files && fileInput.files[0];
      preview.dataset.base64 = '';
      uploadBtn.disabled = true;
      if (statusEl) { statusEl.textContent = ''; statusEl.style.color = 'var(--muted)'; }
      if (!f) { preview.innerHTML = ''; return; }
      if (f.size > 10 * 1024 * 1024) {
        toast(t('image_too_big'));
        if (statusEl) { statusEl.textContent = t('image_too_big'); statusEl.style.color = 'var(--bad)'; }
        fileInput.value = '';
        return;
      }
      try {
        const compressed = await readAndCompressImage(f);
        preview.innerHTML = `<img src="${compressed}" style="max-width:100%;border-radius:12px;margin-top:8px" />`;
        preview.dataset.base64 = compressed;
        uploadBtn.disabled = false;
      } catch (e) {
        const msg = e?.message || 'Image read error';
        toast(msg);
        if (statusEl) { statusEl.textContent = msg; statusEl.style.color = 'var(--bad)'; }
      }
    });
  }
  if (uploadBtn) {
    uploadBtn.addEventListener('click', async () => {
      const base64 = preview ? preview.dataset.base64 : '';
      if (!base64) { toast(t('select_image')); return; }
      uploadBtn.disabled = true;
      uploadBtn.textContent = t('uploading');
      if (statusEl) { statusEl.textContent = t('uploading'); statusEl.style.color = 'var(--muted)'; }
      try {
        await api('/topup/receipt', { method: 'POST', body: JSON.stringify({ amount: amt, image_base64: base64 }) });
        toast(t('receipt_sent'));
        if (statusEl) { statusEl.textContent = t('receipt_sent'); statusEl.style.color = 'var(--good)'; }
        preview.dataset.base64 = '';
        fileInput.value = '';
      } catch (e) {
        toast(e.message);
        if (statusEl) { statusEl.textContent = e.message; statusEl.style.color = 'var(--bad)'; }
        uploadBtn.disabled = false;
      } finally {
        uploadBtn.textContent = t('upload_btn');
      }
    });
  }
}

// ---------- Profile ----------
async function renderProfile(v) {
  const u = state.user;
  const avatar = u?.photo_url ? `<img src="${esc(u.photo_url)}" alt="">` : (u?.first_name?.[0] || 'U');
  v.innerHTML = `
    <div class="profile-card">
      <div class="profile-avatar">${avatar}</div>
      <div class="profile-name">${esc(u?.first_name || t('guest'))}${u?.last_name ? ' ' + esc(u.last_name) : ''}</div>
      <div class="profile-username">${u?.username ? '@' + esc(u.username) : ''}</div>
      <div class="profile-meta">
        <div class="profile-row"><span class="label">Telegram ID</span><span class="value">${esc(u?.id ?? '-')}</span></div>
        <div class="profile-row"><span class="label">${esc(t('wallet_title'))}</span><span class="value" id="user-balance">0 ${esc(t('som'))}</span></div>
      </div>
      <button class="btn btn-primary" style="margin-top:14px" onclick="openTopup()">${esc(t('topup_btn'))}</button>
    </div>
    <div class="section">
      <div class="section-title" style="margin-bottom:8px">🌐 ${esc(t('language'))}</div>
      <div class="profile-lang-row">
        <button type="button" class="lang-btn ${state.lang === 'uz' ? 'active' : ''}" data-lang="uz">🇺🇿 O'zbek</button>
        <button type="button" class="lang-btn ${state.lang === 'ru' ? 'active' : ''}" data-lang="ru">🇷🇺 Русский</button>
        <button type="button" class="lang-btn ${state.lang === 'en' ? 'active' : ''}" data-lang="en">🇬🇧 English</button>
      </div>
    </div>
    <div class="section">
      <div class="profile-links">
        <button type="button" class="profile-link-row profile-link-btn" onclick="openOnlineChat()">
          <div class="profile-link-left">
            <div class="profile-link-icon">🗨️</div>
            <div>
              <div class="profile-link-title">${esc(t('online_chat'))}</div>
              <div class="profile-link-sub">${esc(t('online_chat_sub'))}</div>
            </div>
          </div>
          <span class="profile-link-arrow">›</span>
        </button>
        <a href="https://zenvoria.uz" target="_blank" rel="noopener noreferrer" class="profile-link-row" id="profile-website-link">
          <div class="profile-link-left">
            <div class="profile-link-icon">🌐</div>
            <div>
              <div class="profile-link-title">${esc(t('our_website'))}</div>
              <div class="profile-link-sub">zenvoria.uz</div>
            </div>
          </div>
          <span class="profile-link-arrow">›</span>
        </a>
        <a href="https://t.me/Aziz_Ravshanoff" target="_blank" rel="noopener noreferrer" class="profile-link-row" id="profile-operator-link">
          <div class="profile-link-left">
            <div class="profile-link-icon">💬</div>
            <div>
              <div class="profile-link-title">${esc(t('contact_operator'))}</div>
              <div class="profile-link-sub">@Aziz_Ravshanoff</div>
            </div>
          </div>
          <span class="profile-link-arrow">›</span>
        </a>
      </div>
    </div>
    <div class="section">
      <div class="section-title" style="margin-bottom:10px">${esc(t('about_title'))}</div>
      <div class="product" style="font-size:13px;color:var(--muted);line-height:1.6">
        ${esc(t('about_text'))}
      </div>
    </div>
    <button class="btn btn-secondary" onclick="window.Telegram?.WebApp?.close()">${esc(t('close_app'))}</button>
  `;
  const webLink = document.getElementById('profile-website-link');
  if (webLink && window.Telegram?.WebApp?.openLink) {
    webLink.addEventListener('click', (e) => {
      e.preventDefault();
      window.Telegram.WebApp.openLink('https://zenvoria.uz');
    });
  }
  const opLink = document.getElementById('profile-operator-link');
  if (opLink && window.Telegram?.WebApp?.openTelegramLink) {
    opLink.addEventListener('click', (e) => {
      e.preventDefault();
      window.Telegram.WebApp.openTelegramLink('https://t.me/Aziz_Ravshanoff');
    });
  }
  try {
    const b = await api('/balance');
    const el = document.getElementById('user-balance');
    if (el) el.textContent = money(b.balance_usd);
    const chip = document.getElementById('balance');
    if (chip) { chip.textContent = money(b.balance_usd); chip.hidden = false; }
  } catch {}
}

// ---------- Online Chat ----------
function formatChatTime(iso) {
  if (!iso) return '';
  try {
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return '';
    return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  } catch {
    return '';
  }
}

function renderChatMessages(listEl, messages) {
  if (!listEl) return;
  const nearBottom = (listEl.scrollHeight - listEl.scrollTop - listEl.clientHeight) < 80;
  if (!messages || !messages.length) {
    listEl.innerHTML = `<div class="chat-empty"><div class="emoji">💬</div><div>${esc(t('chat_empty'))}</div></div>`;
    return;
  }
  listEl.innerHTML = messages.map((m) => {
    const isAdmin = m.direction === 'admin';
    const label = isAdmin ? t('chat_admin_label') : t('chat_you_label');
    const time = formatChatTime(m.created_at);
    return `
      <div class="chat-bubble ${isAdmin ? 'admin' : 'user'}">
        <div class="chat-meta"><span>${esc(label)}</span><span>${esc(time)}</span></div>
        <div>${esc(m.text)}</div>
      </div>
    `;
  }).join('');
  if (nearBottom || !listEl.dataset.initialized) {
    listEl.scrollTop = listEl.scrollHeight;
    listEl.dataset.initialized = '1';
  }
}

async function openOnlineChat() {
  stopChatPolling();
  openModal(`
    <div class="chat-head">
      <div class="chat-title-wrap">
        <div class="chat-title">💬 ${esc(t('chat_title'))}</div>
        <div class="chat-sub">${esc(t('chat_sub'))}</div>
      </div>
      <button type="button" class="chat-refresh-btn" id="chat-refresh-btn" aria-label="${esc(t('chat_refresh'))}" title="${esc(t('chat_refresh'))}">↻</button>
    </div>
    <div class="chat-box">
      <div class="chat-list" id="chat-list">
        <div class="spinner" style="margin:auto"></div>
      </div>
      <form class="chat-form" id="chat-form">
        <textarea class="chat-input" id="chat-input" rows="1" maxlength="1500" placeholder="${esc(t('chat_placeholder'))}"></textarea>
        <button type="submit" class="chat-send-btn" id="chat-send-btn">${esc(t('chat_send'))}</button>
      </form>
      <div class="chat-note" id="chat-note"></div>
    </div>
  `);

  const listEl = document.getElementById('chat-list');
  const formEl = document.getElementById('chat-form');
  const inputEl = document.getElementById('chat-input');
  const sendBtn = document.getElementById('chat-send-btn');
  const noteEl = document.getElementById('chat-note');
  const refreshBtn = document.getElementById('chat-refresh-btn');

  const loadHistory = async () => {
    try {
      const r = await api('/chat/messages');
      renderChatMessages(listEl, r.messages || []);
    } catch (e) {
      if (listEl && !listEl.dataset.initialized) {
        listEl.innerHTML = `<div class="chat-empty"><div class="emoji">⚠️</div><div>${esc(e.message)}</div></div>`;
      }
    }
  };

  await loadHistory();
  if (inputEl) inputEl.focus();

  chatPollTimer = setInterval(() => {
    if (document.getElementById('modal').hidden || !document.getElementById('chat-list')) {
      stopChatPolling();
      return;
    }
    loadHistory();
  }, 6000);

  if (refreshBtn) {
    refreshBtn.addEventListener('click', () => loadHistory());
  }

  if (inputEl) {
    inputEl.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        formEl?.requestSubmit();
      }
    });
  }

  if (formEl) {
    formEl.addEventListener('submit', async (e) => {
      e.preventDefault();
      const text = (inputEl?.value || '').trim();
      if (!text) {
        toast(t('chat_need_text'));
        return;
      }
      sendBtn.disabled = true;
      sendBtn.textContent = t('chat_sending');
      if (noteEl) { noteEl.textContent = ''; noteEl.style.color = 'var(--muted)'; }
      try {
        await api('/chat/send', { method: 'POST', body: JSON.stringify({ text }) });
        if (inputEl) inputEl.value = '';
        if (noteEl) { noteEl.textContent = t('chat_sent'); noteEl.style.color = 'var(--good)'; }
        toast(t('chat_sent'));
        if (listEl) delete listEl.dataset.initialized;
        await loadHistory();
      } catch (err) {
        if (noteEl) { noteEl.textContent = err.message; noteEl.style.color = 'var(--bad)'; }
        toast(err.message);
      } finally {
        sendBtn.disabled = false;
        sendBtn.textContent = t('chat_send');
      }
    });
  }
}

// ---------- Init ----------
function initUser() {
  const initData = getInitData();
  const u = window.Telegram?.WebApp?.initDataUnsafe?.user || parseUserFromInitData(initData);
  if (u) {
    state.user = u;
    const av = document.getElementById('user-avatar');
    if (u.photo_url) av.innerHTML = `<img src="${esc(u.photo_url)}" alt="">`;
    else av.textContent = (u.first_name || 'U')[0];
  } else {
    state.user = { id: 1, first_name: 'Dev', username: 'dev' };
    document.getElementById('user-avatar').textContent = 'D';
  }
  state.initData = initData;
}

async function syncLangFromServer() {
  if (!state.initData) return;
  try {
    const r = await api('/user/lang');
    if (r?.lang && SUPPORTED_LANGS.includes(r.lang) && r.lang !== state.lang) {
      await setLanguage(r.lang, { syncServer: false, notify: false });
    }
  } catch {}
}

async function loadWallet() {
  try {
    const b = await api('/balance');
    const chip = document.getElementById('balance');
    if (chip) { chip.textContent = money(b.balance_usd); chip.hidden = false; }
  } catch {}
}

async function checkAdmin() {
  try {
    const r = await api('/admin/check');
    state.isAdmin = !!r.is_admin;
    const nav = document.getElementById('nav-admin');
    if (nav) nav.hidden = !state.isAdmin;
  } catch { state.isAdmin = false; }
}

// ---------- December Snowfall ----------
function initSnow() {
  const layer = document.getElementById('snow-layer');
  const toggleBtn = document.getElementById('snow-toggle');
  if (!layer) return;

  const symbols = ['❄', '❅', '✻', '✶', '*'];
  const count = 34;
  const frag = document.createDocumentFragment();
  for (let i = 0; i < count; i++) {
    const el = document.createElement('span');
    const isDot = i % 3 === 0;
    const size = isDot ? (3 + Math.random() * 4.5) : (10 + Math.random() * 11);
    const left = Math.random() * 100;
    const duration = 8 + Math.random() * 11;
    const delay = -Math.random() * duration;
    const sway = (Math.random() > 0.5 ? 1 : -1) * (14 + Math.random() * 28);
    const opacity = isDot ? (0.4 + Math.random() * 0.45) : (0.5 + Math.random() * 0.45);
    el.className = isDot ? 'snowflake dot' : 'snowflake';
    el.style.left = `${left.toFixed(2)}%`;
    el.style.animationDuration = `${duration.toFixed(2)}s`;
    el.style.animationDelay = `${delay.toFixed(2)}s`;
    el.style.setProperty('--sway', `${sway.toFixed(1)}px`);
    el.style.opacity = opacity.toFixed(2);
    if (isDot) {
      el.style.width = `${size.toFixed(1)}px`;
      el.style.height = `${size.toFixed(1)}px`;
    } else {
      el.style.fontSize = `${size.toFixed(1)}px`;
      el.textContent = symbols[i % symbols.length];
    }
    frag.appendChild(el);
  }
  layer.innerHTML = '';
  layer.appendChild(frag);

  let enabled = true;
  try {
    const saved = localStorage.getItem('zenvoria_snow');
    if (saved === '0') enabled = false;
  } catch {}

  const applySnow = () => {
    document.body.classList.toggle('snow-off', !enabled);
    if (toggleBtn) {
      toggleBtn.classList.toggle('active', enabled);
      toggleBtn.setAttribute('aria-pressed', String(enabled));
    }
  };
  applySnow();

  if (toggleBtn) {
    toggleBtn.addEventListener('click', () => {
      enabled = !enabled;
      try { localStorage.setItem('zenvoria_snow', enabled ? '1' : '0'); } catch {}
      applySnow();
      toast(t(enabled ? 'snow_on' : 'snow_off'), 1400);
    });
  }
}

initUser();
applyStaticLang();
initSnow();
checkAdmin();
loadWallet();
syncLangFromServer();
render();

// expose for inline handlers
window.setRoute = setRoute;
window.closeModal = closeModal;
window.openBrand = openBrand;
window.openTopup = openTopup;
window.openOnlineChat = openOnlineChat;
window.setLanguage = setLanguage;