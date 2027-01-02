const tg = window.Telegram?.WebApp;
if (tg) { tg.ready(); tg.expand(); tg.enableClosingConfirmation?.(); }

const API = '/api';
const UZS_RATE = 12800;

// ---------- Modern Inline SVG Icons ----------
const ICO = {
  search: (s = 18) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>`,
  gamepad: (s = 18) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="2" y="6" width="20" height="12" rx="6"/><path d="M6 12h4M8 10v4"/><circle cx="15" cy="11" r="1" fill="currentColor" stroke="none"/><circle cx="18" cy="13" r="1" fill="currentColor" stroke="none"/></svg>`,
  gift: (s = 16) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="8" width="18" height="4" rx="1"/><path d="M12 8v13M5 12v7a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-7"/><path d="M12 8a3 3 0 0 1-3-3c0-1.1.9-2 2-2 1.7 0 2.7 2.2 1 5zm0 0a3 3 0 0 0 3-3c0-1.1-.9-2-2-2-1.7 0-2.7 2.2-1 5z"/></svg>`,
  bolt: (s = 16) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M13 2 3 14h7l-1 8 10-12h-7z"/></svg>`,
  grid: (s = 16) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="3" width="7" height="7" rx="2"/><rect x="14" y="3" width="7" height="7" rx="2"/><rect x="3" y="14" width="7" height="7" rx="2"/><rect x="14" y="14" width="7" height="7" rx="2"/></svg>`,
  wallet: (s = 18) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M19 7V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-2"/><path d="M21 12h-4a2 2 0 0 0 0 4h4z"/></svg>`,
  card: (s = 20) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="2" y="5" width="20" height="14" rx="3"/><path d="M2 10h20M6 15h4"/></svg>`,
  receipt: (s = 18) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 3h12v18l-3-2-3 2-3-2-3 2z"/><path d="M9 8h6M9 12h6"/></svg>`,
  pkg: (s = 26) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 8a2 2 0 0 0-1-1.7l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.7l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16Z"/><path d="m3.3 7 8.7 5 8.7-5M12 22V12"/></svg>`,
  chat: (s = 18) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>`,
  globe: (s = 18) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/></svg>`,
  send: (s = 18) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m22 2-7 20-4-9-9-4Z"/><path d="M22 2 11 13"/></svg>`,
  shield: (s = 18) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3 5 6v6c0 4 3 7 7 9 4-2 7-5 7-9V6z"/><path d="m9 12 2 2 4-4"/></svg>`,
  users: (s = 16) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.9M16 3.1a4 4 0 0 1 0 7.8"/></svg>`,
  tag: (s = 16) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 2H2v10l9.3 9.3a2 2 0 0 0 2.8 0l7.2-7.2a2 2 0 0 0 0-2.8Z"/><circle cx="7" cy="7" r="1.4" fill="currentColor" stroke="none"/></svg>`,
  dollar: (s = 16) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 2v20M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6"/></svg>`,
  chart: (s = 16) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 3v18h18"/><path d="m7 15 4-4 4 3 5-6"/></svg>`,
  lock: (s = 26) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/></svg>`,
  alert: (s = 24) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m21.7 18-8-14a2 2 0 0 0-3.4 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.7-3Z"/><path d="M12 9v4M12 17h.01"/></svg>`,
  check: (s = 30) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12.5 9.5 17 19 7.5"/></svg>`,
  refresh: (s = 16) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12a9 9 0 1 1-2.6-6.4L21 8"/><path d="M21 3v5h-5"/></svg>`,
  info: (s = 16) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 16v-4M12 8h.01"/></svg>`,
  flake: (s = 14) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"><path d="M12 2v20M2 12h20M4.9 4.9l14.2 14.2M19.1 4.9 4.9 19.1"/><path d="M12 5.5 9.8 3.6M12 5.5l2.2-1.9M12 18.5l-2.2 1.9M12 18.5l2.2 1.9"/></svg>`,
  chevronLeft: (s = 20) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m15 18-6-6 6-6"/></svg>`,
  clock: (s = 15) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg>`,
  trophy: (s = 18) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 9H4.5a2.5 2.5 0 0 1 0-5H6"/><path d="M18 9h1.5a2.5 2.5 0 0 0 0-5H18"/><path d="M4 22h16"/><path d="M10 14.66V17c0 .55-.47.98-.97 1.21C7.85 18.75 7 20.24 7 22"/><path d="M14 14.66V17c0 .55.47.98.97 1.21C16.15 18.75 17 20.24 17 22"/><path d="M18 2H6v7a6 6 0 0 0 12 0V2Z"/></svg>`,
  crown: (s = 15) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M3 7l4.5 4L12 5l4.5 6L21 7l-2 11H5L3 7zm2 13h14v2H5v-2z"/></svg>`,
  star: (s = 16) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" aria-hidden="true"><path d="m12 2 3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z"/></svg>`,
  starFill: (s = 14) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="m12 2 3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z"/></svg>`,
  edit: (s = 15) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z"/></svg>`,
};

// ---------- i18n (UZ / RU / EN) ----------
const SUPPORTED_LANGS = ['uz', 'ru', 'en'];
const I18N = {
  uz: {
    brand_sub: "GAME • TOP-UP • SERVICE",
    nav_home: "Asosiy",
    nav_catalog: "Do'kon",
    nav_orders: "Buyurtmalar",
    nav_profile: "Profil",
    nav_admin: "Admin",
    hero_title: "O'yiningizni soniyalarda to'ldiring ⚡",
    hero_sub: "PUBG, Free Fire, Mobile Legends, Steam, Telegram Stars va boshqalar.",
    hero_cta: "Katalogni ko'rish →",
    wallet_title: "Hamyon",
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
    val_region_label: "Region",
    val_other_region: "Boshqa regiondan topildi",
    val_switch_region: "Shu regionga o'tish",
    val_checked_regions: "ta region tekshirildi",
    val_invalid: "Topilmadi / noto'g'ri",
    val_error: "Tekshirib bo'lmadi (qayta urinib ko'ring)",
    val_unsupported: "Bu o'yin uchun ID tekshiruvi yo'q",
    val_try: "Sinab ko'ring:",
    order_placed_toast: "Buyurtma qabul qilindi!",
    order_placed_title: "Buyurtma berildi",
    status_label: "Holat",
    order_id_label: "Buyurtma ID",
    view_orders: "Buyurtmalarni ko'rish",
    no_orders: "Hali buyurtmalar yo'q.<br>Do'kondan xarid qiling!",
    open_from_tg: "Buyurtmalarni ko'rish uchun ilovani Telegram orqali oching.",
    code_label: "Kod",
    open_link: "Yetkazib berish havolasi",
    created_label: "Yaratilgan",
    delivered_label: "Yetkazilgan",
    reason_label: "Sabab",
    close: "Yopish",
    admin_required: "Admin ruxsati talab qilinadi.",
    admin_title: "Admin Panel",
    admin_sub: "Foydalanuvchilar, balans, narxlar va buyurtmalarni boshqarish",
    stat_users: "Foydalanuvchilar",
    stat_orders: "Buyurtmalar",
    stat_revenue: "Tushum",
    stat_status: "Holatlar",
    admin_topup: "Balans to'ldirish",
    by_tg_id: "Telegram ID bo'yicha",
    amount_usd: "Summa (USD)",
    add_balance: "Balans qo'shish",
    enter_tid_amt: "Telegram ID va summani kiriting",
    balance_updated: "Balans yangilandi",
    admin_prices: "Mahsulot narxlari",
    editable: "tahrirlanadi",
    edited: "o'zgartirilgan",
    unit_price_usd: "Birlik narxi (USD)",
    price_usd: "Narx (USD)",
    save: "Saqlash",
    price_saved: "Narx saqlandi",
    recent_users: "Oxirgi foydalanuvchilar",
    no_users: "Foydalanuvchilar yo'q",
    recent_orders: "Oxirgi buyurtmalar",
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
    hero_desc: "Tezkor top-up & raqamli xizmatlar",
    trust_fast_t: "Tezkor",
    trust_fast_s: "yetkazib berish",
    trust_safe_t: "100%",
    trust_safe_s: "xavfsiz",
    trust_sup_t: "24/7",
    trust_sup_s: "qo'llab-quvvatlash",
    bal_label: "Balans",
    online_status: "Online",
    support_247: "24/7 qo'llab-quvvatlash",
    act_topup: "To'ldirish",
    act_topup_s: "Hisobingizni to'ldiring",
    act_orders: "Buyurtmalar",
    act_orders_s: "Barcha buyurtmalar",
    act_chat: "Online chat",
    act_chat_s: "Admin bilan aloqa",
    games_title: "O'yinlar",
    sub_freefire: "Almaz va boshqa xizmatlar",
    sub_pubg: "UC va boshqa xizmatlar",
    sub_steam: "O'yinlar va balans",
    sub_tg_prem: "Obuna va xizmatlar",
    sub_tg_stars: "Yulduzlar va sovg'alar",
    support_title: "Biz har doim siz bilan!",
    support_sub: "Savollaringiz bo'lsa, qo'llab-quvvatlashga yozing",
    support_cta: "Yozish",
    shop_title: "Do'kon",
    shop_sub: "O'yinlar, obunalar va sovg'a kartalar",
    shop_brands: "brend",
    splash_searching: "Zenvoria poisk...",
    splash_loading: "Katalog yuklanmoqda...",
    splash_ready: "Tayyor!",
    act_promo: "Promokod",
    act_promo_s: "Chegirma va bonuslar",
    select_pack: "Paketni tanlang",
    promo_title: "Promokod",
    promo_sub: "Kodni kiriting — barcha xizmatlarga chegirma beriladi",
    promo_ph: "Masalan: ZENVORIA10",
    promo_apply: "Qo'llash",
    promo_remove: "O'chirish",
    promo_active: "Faol promokod",
    promo_expired: "Promokod muddati tugagan",
    promo_applied_toast: "Promokod qo'llandi",
    promo_removed_toast: "Promokod o'chirildi",
    promo_left: "Qolgan vaqt",
    promo_off: "chegirma",
    top_donators: "Top donaterlar",
    donators_all: "Top 100",
    donators_modal_title: "Top 100 donaterlar",
    donators_orders: "ta donat",
    donators_empty: "Hozircha donaterlar yo'q. Birinchi bo'ling!",
    reviews_title: "Mijozlar fikri",
    reviews_empty: "Hozircha izohlar yo'q. Birinchi bo'lib fikr qoldiring!",
    review_write: "Izoh yozish",
    review_leave_btn: "Izoh qoldirish",
    review_modal_title: "Fikringizni qoldiring",
    review_ph: "Xizmatimiz haqida fikringizni yozing (masalan: Zo'r, tez tushdi!)...",
    review_send: "Yuborish",
    review_sent: "Rahmat! Izohingiz qo'shildi",
    review_need_text: "Kamida 2 ta belgi kiriting",
    review_src_bot: "Bot",
    review_deleted: "Izoh o'chirildi",
    review_only_hint: "Donat tushgach, botga xabar va izoh qoldirish tugmasi keladi.",
    review_locked_title: "Hozircha izoh qoldirib bo'lmaydi",
    review_go_shop: "Do'konga o'tish",
    loading: "Yuklanmoqda...",
    steam_login_label: "Steam login (o'yindagi nik / login)",
    steam_login_ph: "Steam loginingizni kiriting",
    steam_profit_note: "Xizmat haqi bilan yakuniy narx",
    total_to_pay: "To'lov summasi",
    admin_promos: "Promokodlar",
    admin_promos_sub: "Barcha xizmatlarga amal qiluvchi chegirmalar",
    admin_pricing: "Steam va Valyuta sozlamalari",
    promo_code_label: "Promokod nomi",
    promo_disc_label: "Chegirma (%)",
    promo_dur_label: "Amal qilish muddati",
    promo_max_label: "Max ishlatish (0 = cheksiz)",
    promo_create: "Promokod yaratish",
    promo_created: "Promokod yaratildi",
    promo_deleted: "Promokod o'chirildi",
    promo_empty: "Hozircha promokodlar yo'q",
    promo_status_on: "Faol",
    promo_status_off: "To'xtatilgan",
    promo_status_exp: "Muddati tugagan",
    pricing_saved: "Narx sozlamalari saqlandi",
    save_settings: "Sozlamalarni saqlash",
  },
  ru: {
    brand_sub: "GAME • TOP-UP • SERVICE",
    nav_home: "Главная",
    nav_catalog: "Магазин",
    nav_orders: "Заказы",
    nav_profile: "Профиль",
    nav_admin: "Админ",
    hero_title: "Пополняйте игры за секунды ⚡",
    hero_sub: "PUBG, Free Fire, Mobile Legends, Steam, Telegram Stars и другое.",
    hero_cta: "Открыть каталог →",
    wallet_title: "Кошелёк",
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
    val_region_label: "Регион",
    val_other_region: "Найдено в другом регионе",
    val_switch_region: "Перейти в этот регион",
    val_checked_regions: "регионов проверено",
    val_invalid: "Не найден / неверно",
    val_error: "Не удалось проверить (попробуйте снова)",
    val_unsupported: "Проверка ID недоступна для этой игры",
    val_try: "Попробуйте:",
    order_placed_toast: "Заказ оформлен!",
    order_placed_title: "Заказ создан",
    status_label: "Статус",
    order_id_label: "ID заказа",
    view_orders: "Мои заказы",
    no_orders: "Заказов пока нет.<br>Выберите товар в магазине!",
    open_from_tg: "Откройте приложение через Telegram, чтобы видеть заказы.",
    code_label: "Код",
    open_link: "Ссылка выдачи",
    created_label: "Создан",
    delivered_label: "Выдан",
    reason_label: "Причина",
    close: "Закрыть",
    admin_required: "Требуются права администратора.",
    admin_title: "Админ-панель",
    admin_sub: "Управление пользователями, балансом, ценами и заказами",
    stat_users: "Пользователи",
    stat_orders: "Заказы",
    stat_revenue: "Выручка",
    stat_status: "Статусы",
    admin_topup: "Пополнить баланс",
    by_tg_id: "по Telegram ID",
    amount_usd: "Сумма (USD)",
    add_balance: "Начислить",
    enter_tid_amt: "Введите Telegram ID и сумму",
    balance_updated: "Баланс обновлён",
    admin_prices: "Цены товаров",
    editable: "редактируется",
    edited: "изменено",
    unit_price_usd: "Цена за единицу (USD)",
    price_usd: "Цена (USD)",
    save: "Сохранить",
    price_saved: "Цена сохранена",
    recent_users: "Новые пользователи",
    no_users: "Пользователей нет",
    recent_orders: "Последние заказы",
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
    hero_desc: "Быстрый донат и цифровые услуги",
    trust_fast_t: "Быстрая",
    trust_fast_s: "доставка",
    trust_safe_t: "100%",
    trust_safe_s: "безопасно",
    trust_sup_t: "24/7",
    trust_sup_s: "поддержка",
    bal_label: "Баланс",
    online_status: "Online",
    support_247: "Поддержка 24/7",
    act_topup: "Пополнить",
    act_topup_s: "Пополните баланс",
    act_orders: "Заказы",
    act_orders_s: "Все ваши заказы",
    act_chat: "Онлайн-чат",
    act_chat_s: "Связь с админом",
    games_title: "Игры",
    sub_freefire: "Алмазы и услуги",
    sub_pubg: "UC и услуги",
    sub_steam: "Игры и баланс",
    sub_tg_prem: "Подписка и услуги",
    sub_tg_stars: "Звёзды и подарки",
    support_title: "Мы всегда с вами!",
    support_sub: "Есть вопросы? Напишите в поддержку",
    support_cta: "Написать",
    shop_title: "Магазин",
    shop_sub: "Игры, подписки и подарочные карты",
    shop_brands: "брендов",
    splash_searching: "Zenvoria поиск...",
    splash_loading: "Загрузка каталога...",
    splash_ready: "Готово!",
    act_promo: "Промокод",
    act_promo_s: "Скидки и бонусы",
    select_pack: "Выберите пакет",
    promo_title: "Промокод",
    promo_sub: "Введите код — скидка действует на все услуги",
    promo_ph: "Например: ZENVORIA10",
    promo_apply: "Применить",
    promo_remove: "Удалить",
    promo_active: "Активный промокод",
    promo_expired: "Срок промокода истёк",
    promo_applied_toast: "Промокод применён",
    promo_removed_toast: "Промокод удалён",
    promo_left: "Осталось",
    promo_off: "скидка",
    top_donators: "Топ донатеры",
    donators_all: "Топ 100",
    donators_modal_title: "Топ 100 донатеров",
    donators_orders: "донатов",
    donators_empty: "Пока нет донатеров. Станьте первым!",
    reviews_title: "Отзывы клиентов",
    reviews_empty: "Пока нет отзывов. Оставьте первый отзыв!",
    review_write: "Написать отзыв",
    review_leave_btn: "Оставить отзыв",
    review_modal_title: "Оставьте ваш отзыв",
    review_ph: "Напишите отзыв о сервисе (например: Быстро и удобно!)...",
    review_send: "Отправить",
    review_sent: "Спасибо! Отзыв опубликован",
    review_need_text: "Введите минимум 2 символа",
    review_src_bot: "Бот",
    review_deleted: "Отзыв удалён",
    review_only_hint: "После зачисления доната придёт сообщение в бот с кнопкой для отзыва.",
    review_locked_title: "Пока нельзя оставить отзыв",
    review_go_shop: "Перейти в магазин",
    loading: "Загрузка...",
    steam_login_label: "Логин Steam (ник в Steam)",
    steam_login_ph: "Введите логин Steam",
    steam_profit_note: "Итоговая цена с учётом комиссии",
    total_to_pay: "К оплате",
    admin_promos: "Промокоды",
    admin_promos_sub: "Скидки на все услуги на заданное время",
    admin_pricing: "Настройки Steam и курса",
    promo_code_label: "Код промокода",
    promo_disc_label: "Скидка (%)",
    promo_dur_label: "Срок действия",
    promo_max_label: "Лимит (0 = без лимита)",
    promo_create: "Создать промокод",
    promo_created: "Промокод создан",
    promo_deleted: "Промокод удалён",
    promo_empty: "Промокодов пока нет",
    promo_status_on: "Активен",
    promo_status_off: "На паузе",
    promo_status_exp: "Истёк",
    pricing_saved: "Настройки цен сохранены",
    save_settings: "Сохранить настройки",
  },
  en: {
    brand_sub: "GAME • TOP-UP • SERVICE",
    nav_home: "Home",
    nav_catalog: "Shop",
    nav_orders: "Orders",
    nav_profile: "Profile",
    nav_admin: "Admin",
    hero_title: "Top up your game in seconds ⚡",
    hero_sub: "PUBG, Free Fire, Mobile Legends, Steam, Telegram Stars & more.",
    hero_cta: "Browse catalog →",
    wallet_title: "Wallet",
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
    val_region_label: "Region",
    val_other_region: "Found in another region",
    val_switch_region: "Switch to this region",
    val_checked_regions: "regions checked",
    val_invalid: "Invalid / not found",
    val_error: "Could not check (retry or order anyway)",
    val_unsupported: "This game has no ID check",
    val_try: "Try:",
    order_placed_toast: "Order placed!",
    order_placed_title: "Order placed",
    status_label: "Status",
    order_id_label: "Order ID",
    view_orders: "View orders",
    no_orders: "No orders yet.<br>Buy something from the shop!",
    open_from_tg: "Open this app from Telegram to see your orders.",
    code_label: "Code",
    open_link: "Open delivery link",
    created_label: "Created",
    delivered_label: "Delivered",
    reason_label: "Reason",
    close: "Close",
    admin_required: "Admin access required.",
    admin_title: "Admin Panel",
    admin_sub: "Manage users, balances, prices and orders",
    stat_users: "Users",
    stat_orders: "Orders",
    stat_revenue: "Revenue",
    stat_status: "Status",
    admin_topup: "Top up balance",
    by_tg_id: "by Telegram ID",
    amount_usd: "Amount (USD)",
    add_balance: "Add balance",
    enter_tid_amt: "Enter Telegram ID and amount",
    balance_updated: "Balance updated",
    admin_prices: "Product prices",
    editable: "editable",
    edited: "edited",
    unit_price_usd: "Unit price (USD)",
    price_usd: "Price (USD)",
    save: "Save",
    price_saved: "Price saved",
    recent_users: "Recent users",
    no_users: "No users",
    recent_orders: "Recent orders",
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
    hero_desc: "Instant top-up & digital services",
    trust_fast_t: "Instant",
    trust_fast_s: "delivery",
    trust_safe_t: "100%",
    trust_safe_s: "secure",
    trust_sup_t: "24/7",
    trust_sup_s: "support",
    bal_label: "Balance",
    online_status: "Online",
    support_247: "24/7 support",
    act_topup: "Top up",
    act_topup_s: "Add funds now",
    act_orders: "Orders",
    act_orders_s: "All your orders",
    act_chat: "Online chat",
    act_chat_s: "Contact admin",
    games_title: "Games",
    sub_freefire: "Diamonds & more",
    sub_pubg: "UC & services",
    sub_steam: "Games & wallet",
    sub_tg_prem: "Subscription & perks",
    sub_tg_stars: "Stars & gifts",
    support_title: "We're always here!",
    support_sub: "Questions? Message our support team",
    support_cta: "Message",
    shop_title: "Shop",
    shop_sub: "Games, subscriptions & gift cards",
    shop_brands: "brands",
    splash_searching: "Zenvoria search...",
    splash_loading: "Loading catalog...",
    splash_ready: "Ready!",
    act_promo: "Promocode",
    act_promo_s: "Discounts & bonuses",
    select_pack: "Choose package",
    promo_title: "Promocode",
    promo_sub: "Enter a code for instant discount on all services",
    promo_ph: "e.g. ZENVORIA10",
    promo_apply: "Apply",
    promo_remove: "Remove",
    promo_active: "Active promo",
    promo_expired: "Promocode expired",
    promo_applied_toast: "Promocode applied",
    promo_removed_toast: "Promocode removed",
    promo_left: "Time left",
    promo_off: "off",
    top_donators: "Top Donators",
    donators_all: "Top 100",
    donators_modal_title: "Top 100 Donators",
    donators_orders: "top-ups",
    donators_empty: "No donators yet. Be the first!",
    reviews_title: "Customer Reviews",
    reviews_empty: "No reviews yet. Be the first to review!",
    review_write: "Write review",
    review_leave_btn: "Leave review",
    review_modal_title: "Share your feedback",
    review_ph: "Write your review (e.g. Fast and reliable!)...",
    review_send: "Submit",
    review_sent: "Thank you! Review published",
    review_need_text: "Please enter at least 2 characters",
    review_src_bot: "Bot",
    review_deleted: "Review deleted",
    review_only_hint: "Once your top-up is delivered, you'll get a bot message with a review button.",
    review_locked_title: "Review unavailable yet",
    review_go_shop: "Go to Shop",
    loading: "Loading...",
    steam_login_label: "Steam login (account name)",
    steam_login_ph: "Enter your Steam login",
    steam_profit_note: "Final price including service fee",
    total_to_pay: "Total to pay",
    admin_promos: "Promocodes",
    admin_promos_sub: "Time-limited discounts for all services",
    admin_pricing: "Steam & Rate settings",
    promo_code_label: "Promo code",
    promo_disc_label: "Discount (%)",
    promo_dur_label: "Duration",
    promo_max_label: "Max uses (0 = unlimited)",
    promo_create: "Create promo",
    promo_created: "Promo created",
    promo_deleted: "Promo deleted",
    promo_empty: "No promocodes yet",
    promo_status_on: "Active",
    promo_status_off: "Paused",
    promo_status_exp: "Expired",
    pricing_saved: "Pricing settings saved",
    save_settings: "Save settings",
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
  prevRoute: 'home',
  lang: detectInitialLang(),
  catalog: null,
  brands: [],
  orders: [],
  isAdmin: false,
  pricing: { usd_rate: UZS_RATE, steam_markup_percent: 4, steam_min_profit_uzs: 3000 },
  promo: null, // { code, discount_percent, expires_at }
  currentBrand: null,
  brandProductIdx: 0,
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

// ---------- Utils & Pricing / Promo ----------
function getRate() {
  return Number(state.pricing?.usd_rate) || UZS_RATE;
}
function fmtUzs(n) {
  return Math.round(Number(n) || 0).toLocaleString('uz-UZ') + ' ' + t('som');
}
function money(v) { return Math.round(Number(v) * getRate()).toLocaleString('uz-UZ') + ' ' + t('som'); }
function isSteamSlug(slug) {
  const s = String(slug || '').toLowerCase();
  return s === 'steam' || s.startsWith('steam-wallet') || s.startsWith('steam');
}
function calcSteamUzs(baseUsd) {
  const rate = getRate();
  const baseUzs = Number(baseUsd) * rate;
  if (!Number.isFinite(baseUzs) || baseUzs <= 0) return 0;
  const pct = Number(state.pricing?.steam_markup_percent ?? 4);
  const minProfit = Number(state.pricing?.steam_min_profit_uzs ?? 3000);
  const profit = Math.max(minProfit, Math.round(baseUzs * (pct / 100)));
  return Math.round(baseUzs + profit);
}
function getActivePromo() {
  if (!state.promo || !state.promo.code || !state.promo.expires_at) return null;
  const expMs = new Date(state.promo.expires_at).getTime();
  if (!expMs || expMs <= Date.now()) return null;
  return state.promo;
}
function applyPromoDiscount(uzs) {
  const p = getActivePromo();
  const orig = Math.max(0, Math.round(Number(uzs) || 0));
  if (!p) return { orig, final: orig, discount: 0, promo: null };
  const final = Math.max(0, Math.round(orig * (1 - Number(p.discount_percent) / 100)));
  return { orig, final, discount: Number(p.discount_percent), promo: p };
}
function formatCountdown(expiresAtIso) {
  const expMs = new Date(expiresAtIso || 0).getTime();
  const sec = Math.max(0, Math.floor((expMs - Date.now()) / 1000));
  const d = Math.floor(sec / 86400);
  const h = Math.floor((sec % 86400) / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = sec % 60;
  const pad = (x) => String(x).padStart(2, '0');
  if (d > 0) return `${d}k ${pad(h)}:${pad(m)}:${pad(s)}`;
  return `${pad(h)}:${pad(m)}:${pad(s)}`;
}
function savePromoLocal(p) {
  state.promo = p;
  try {
    if (p) localStorage.setItem('zenvoria_promo', JSON.stringify(p));
    else localStorage.removeItem('zenvoria_promo');
  } catch {}
}
function clearPromo(notifyExpired = false) {
  const had = !!state.promo;
  savePromoLocal(null);
  if (notifyExpired && had) toast(t('promo_expired'));
  document.querySelectorAll('.promo-timer[data-exp]').forEach(el => {
    const strip = el.closest('.promo-strip');
    if (strip) strip.remove();
  });
}
async function loadConfig() {
  try {
    const cfg = await api('/config');
    if (cfg && cfg.usd_rate) state.pricing = cfg;
  } catch {}
}
async function validateAndSavePromo(code, silent = false) {
  const clean = String(code || '').trim().toUpperCase();
  if (!clean) throw new Error(t('promo_ph'));
  const res = await api('/promo/validate', { method: 'POST', body: JSON.stringify({ code: clean }) });
  const saved = { code: res.code, discount_percent: res.discount_percent, expires_at: res.expires_at };
  savePromoLocal(saved);
  if (!silent) toast(`${t('promo_applied_toast')}: -${saved.discount_percent}%`);
  return saved;
}
async function loadSavedPromo() {
  try {
    const raw = localStorage.getItem('zenvoria_promo');
    if (!raw) return;
    const parsed = JSON.parse(raw);
    if (!parsed?.code) return;
    if (new Date(parsed.expires_at || 0).getTime() <= Date.now()) {
      clearPromo(false);
      return;
    }
    await validateAndSavePromo(parsed.code, true);
  } catch {
    clearPromo(false);
  }
}
function startPromoTicker() {
  if (window._promoTicker) clearInterval(window._promoTicker);
  window._promoTicker = setInterval(() => {
    const p = state.promo;
    if (p && new Date(p.expires_at || 0).getTime() <= Date.now()) {
      clearPromo(true);
      if (state.route === 'brand' && state.currentBrand) renderBrandPage(document.getElementById('view'), state.currentBrand);
      return;
    }
    document.querySelectorAll('[data-promo-exp]').forEach(el => {
      const exp = el.getAttribute('data-promo-exp');
      if (!exp) return;
      const ms = new Date(exp).getTime();
      if (ms <= Date.now()) {
        el.textContent = '00:00:00';
      } else {
        el.textContent = formatCountdown(exp);
      }
    });
  }, 1000);
}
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
  if (route !== 'brand') state.prevRoute = route;
  state.route = route;
  document.querySelectorAll('.navbtn').forEach(b => {
    const active = b.dataset.route === route || (route === 'brand' && b.dataset.route === 'catalog');
    b.classList.toggle('active', active);
  });
  render();
}
document.querySelectorAll('.navbtn').forEach(b => b.addEventListener('click', () => setRoute(b.dataset.route)));

function render() {
  const v = document.getElementById('view');
  v.innerHTML = '<div class="spinner"></div>';
  switch (state.route) {
    case 'home': renderHome(v); break;
    case 'catalog': renderCatalog(v); break;
    case 'brand':
      if (state.currentBrand) renderBrandPage(v, state.currentBrand);
      else renderCatalog(v);
      break;
    case 'orders': renderOrders(v); break;
    case 'profile': renderProfile(v); break;
    case 'admin': renderAdmin(v); break;
  }
}

// ---------- Home ----------
function findFeaturedBrand(brands, matchers, usedSlugs) {
  const list = Array.isArray(brands) ? brands : [];
  for (const m of matchers) {
    const found = list.find(b => {
      if (usedSlugs.has(b.slug)) return false;
      const hay = `${b.slug || ''} ${b.name || ''}`.toLowerCase();
      return hay.includes(m);
    });
    if (found) { usedSlugs.add(found.slug); return found; }
  }
  const fallback = list.find(b => !usedSlugs.has(b.slug));
  if (fallback) usedSlugs.add(fallback.slug);
  return fallback || null;
}

function featuredGameCard({ brand, title, sub, image }) {
  const slug = brand?.slug || '';
  const imgSrc = image || brand?.logo_url || '';
  const action = slug ? `openBrand('${esc(slug)}')` : `setRoute('catalog')`;
  return `<button type="button" class="z-game-card" onclick="${action}">
    ${imgSrc ? `<img src="${esc(imgSrc)}" alt="${esc(title)}" loading="eager" decoding="async" onerror="this.style.display='none'">` : ''}
    <div class="z-game-scrim" aria-hidden="true"></div>
    <div class="z-game-info">
      <div class="z-game-text">
        <div class="z-game-name">${esc(title)}</div>
        <div class="z-game-sub">${esc(sub)}</div>
      </div>
      <span class="z-game-arrow" aria-hidden="true">›</span>
    </div>
  </button>`;
}

async function renderHome(v) {
  if (!state.catalog) {
    try { state.catalog = await api('/catalog'); }
    catch (e) { v.innerHTML = `<div class="empty"><div class="empty-icon warn">${ICO.alert(26)}</div><p>${esc(e.message)}</p></div>`; return; }
  }
  const brands = state.catalog.brands || [];
  const used = new Set();
  const ff = findFeaturedBrand(brands, ['free-fire', 'free fire', 'freefire'], used);
  const pubg = findFeaturedBrand(brands, ['pubg-mobile', 'pubg mobile', 'pubg'], used);
  const steam = findFeaturedBrand(brands, ['steam'], used);
  const tgPrem = findFeaturedBrand(brands, ['telegram-premium', 'telegram premium'], used);
  const tgStars = findFeaturedBrand(brands, ['telegram-stars', 'telegram stars', 'stars'], used);

  const row3 = [
    { brand: ff, title: 'Free Fire', sub: t('sub_freefire'), image: '/assets/card-freefire.jpg' },
    { brand: pubg, title: 'PUBG Mobile', sub: t('sub_pubg'), image: '/assets/card-pubg.jpg' },
    { brand: steam, title: 'Steam', sub: t('sub_steam'), image: '/assets/card-steam.jpg' },
  ];
  const row2 = [
    { brand: tgPrem, title: 'Telegram Premium', sub: t('sub_tg_prem'), image: '/assets/card-tg-premium.jpg' },
    { brand: tgStars, title: 'Telegram Stars', sub: t('sub_tg_stars'), image: '/assets/card-tg-stars.jpg' },
  ];

  v.innerHTML = `
    <section class="z-hero">
      <img class="z-hero-bg" src="/assets/hero-orb.jpg" alt="" aria-hidden="true" loading="eager" decoding="async" onerror="this.remove()" />
      <div class="z-hero-scrim" aria-hidden="true"></div>
      <div class="z-hero-orb-mark" aria-hidden="true">Z</div>
      <div class="z-hero-top">
        <div class="z-hero-chip"><span class="bolt">${ICO.bolt(11)}</span> ZENVORIA</div>
        <div class="z-hero-title">ZENVORIA<span class="grad">TOP-UP</span></div>
        <p class="z-hero-desc">${esc(t('hero_desc'))}</p>
      </div>
      <div class="z-hero-trust">
        <div class="z-trust-item">
          <span class="z-trust-icon" aria-hidden="true">
            <svg width="12" height="12" viewBox="0 0 24 24" fill="currentColor"><path d="M13 2 3 14h7l-1 8 10-12h-7z"/></svg>
          </span>
          <span class="z-trust-text"><strong>${esc(t('trust_fast_t'))}</strong><span>${esc(t('trust_fast_s'))}</span></span>
        </div>
        <div class="z-trust-item">
          <span class="z-trust-icon" aria-hidden="true">
            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M12 3 5 6v6c0 4 3 7 7 9 4-2 7-5 7-9V6z"/><path d="m9 12 2 2 4-4"/></svg>
          </span>
          <span class="z-trust-text"><strong>${esc(t('trust_safe_t'))}</strong><span>${esc(t('trust_safe_s'))}</span></span>
        </div>
        <div class="z-trust-item">
          <span class="z-trust-icon" aria-hidden="true">
            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M4 13a8 8 0 0 1 16 0"/><rect x="2" y="13" width="4" height="6" rx="1.5"/><rect x="18" y="13" width="4" height="6" rx="1.5"/></svg>
          </span>
          <span class="z-trust-text"><strong>${esc(t('trust_sup_t'))}</strong><span>${esc(t('trust_sup_s'))}</span></span>
        </div>
      </div>
    </section>

    <div class="z-wallet">
      <button type="button" class="z-wallet-left" onclick="openTopup()">
        <span class="z-wallet-icon" aria-hidden="true">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M19 7V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-2"/><path d="M21 12h-4a2 2 0 0 0 0 4h4z"/></svg>
        </span>
        <span>
          <span class="z-wallet-label">${esc(t('bal_label'))}</span>
          <span class="z-wallet-value"><span id="home-balance">0 ${esc(t('som'))}</span><span class="chev">›</span></span>
        </span>
      </button>
      <button type="button" class="z-wallet-status" onclick="openOnlineChat()">
        <span class="z-online-row"><span class="z-online-dot"></span>${esc(t('online_status'))}</span>
        <span class="z-online-sub"><span class="ico-inline">${ICO.bolt(11)}</span>${esc(t('support_247'))}</span>
      </button>
    </div>

    <div class="z-actions">
      <button type="button" class="z-action-card tone-violet" onclick="openTopup()">
        <span class="z-action-icon" aria-hidden="true">
          <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="5" width="18" height="14" rx="2"/><path d="M12 9v6M9 12h6"/></svg>
        </span>
        <span class="z-action-body">
          <span>
            <span class="z-action-title" style="display:block">${esc(t('act_topup'))}</span>
            <span class="z-action-sub" style="display:block">${esc(t('act_topup_s'))}</span>
          </span>
          <span class="z-action-chev">›</span>
        </span>
      </button>
      <button type="button" class="z-action-card tone-cyan" onclick="setRoute('orders')">
        <span class="z-action-icon" aria-hidden="true">
          <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M6 3h12v18l-3-2-3 2-3-2-3 2z"/><path d="M9 8h6M9 12h6"/></svg>
        </span>
        <span class="z-action-body">
          <span>
            <span class="z-action-title" style="display:block">${esc(t('act_orders'))}</span>
            <span class="z-action-sub" style="display:block">${esc(t('act_orders_s'))}</span>
          </span>
          <span class="z-action-chev">›</span>
        </span>
      </button>
      <button type="button" class="z-action-card tone-pink" onclick="openPromoModal()">
        <span class="z-action-icon" aria-hidden="true">
          ${ICO.gift(17)}
        </span>
        <span class="z-action-body">
          <span>
            <span class="z-action-title" style="display:block">${esc(t('act_promo'))}</span>
            <span class="z-action-sub" style="display:block">${esc(t('act_promo_s'))}</span>
          </span>
          <span class="z-action-chev">›</span>
        </span>
      </button>
    </div>

    <div class="section">
      <div class="section-head">
        <div class="section-title">
          <svg width="19" height="19" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M7 6h10a5 5 0 0 1 4.9 6l-.8 4.2A3 3 0 0 1 18.2 18a2.8 2.8 0 0 1-2.2-1l-1.5-1.8H9.5L8 17a2.8 2.8 0 0 1-2.2 1 3 3 0 0 1-2.9-1.8L2.1 12A5 5 0 0 1 7 6zm1 4v1.5H6.5V13H8v1.5h1.5V13H11v-1.5H9.5V10H8zm8.5.5a1 1 0 1 0 0 2 1 1 0 0 0 0-2zm2 2a1 1 0 1 0 0 2 1 1 0 0 0 0-2z"/></svg>
          ${esc(t('games_title'))}
        </div>
        <button class="section-link" onclick="setRoute('catalog')">${esc(t('see_all'))} ›</button>
      </div>
      <div class="z-games-3">${row3.map(featuredGameCard).join('')}</div>
      <div class="z-games-2">${row2.map(featuredGameCard).join('')}</div>
    </div>

    <div class="section" id="home-top-donators-sec">
      <div class="section-head">
        <div class="section-title"><span class="z-sec-ico-gold" style="display:inline-flex">${ICO.trophy(18)}</span> ${esc(t('top_donators'))}</div>
        <button class="section-link" onclick="openLeaderboardModal()">${esc(t('donators_all'))} ›</button>
      </div>
      <div class="z-lb-card" id="home-top-donators">
        <div class="z-lb-empty">${esc(t('loading'))}</div>
      </div>
    </div>

    <div class="section" id="home-reviews-sec">
      <div class="section-head">
        <div class="section-title"><span class="z-sec-ico-cyan" style="display:inline-flex">${ICO.star(18)}</span> ${esc(t('reviews_title'))}</div>
        <button class="section-link" onclick="openReviewModal()">${esc(t('review_write'))} ›</button>
      </div>
      <div class="z-rev-card" id="home-reviews">
        <div class="z-lb-empty">${esc(t('loading'))}</div>
      </div>
    </div>

    <div class="z-support">
      <div class="z-support-left">
        <span class="z-support-dot" aria-hidden="true"></span>
        <span class="z-support-icon" aria-hidden="true">
          <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 13a8 8 0 0 1 16 0"/><rect x="2" y="13" width="4" height="6" rx="1.5"/><rect x="18" y="13" width="4" height="6" rx="1.5"/><path d="M18 19a4 4 0 0 1-4 3h-2"/></svg>
        </span>
        <div style="min-width:0">
          <div class="z-support-title">${esc(t('support_title'))}</div>
          <div class="z-support-sub">${esc(t('support_sub'))}</div>
        </div>
      </div>
      <button type="button" class="z-support-btn" onclick="openOnlineChat()">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="m22 2-7 20-4-9-9-4Z"/></svg>
        ${esc(t('support_cta'))}
      </button>
    </div>
  `;

  (async () => {
    try {
      const b = await api('/balance');
      const el = document.getElementById('home-balance');
      if (el) el.textContent = money(b.balance_usd);
      const chip = document.getElementById('balance');
      if (chip) chip.textContent = money(b.balance_usd);
    } catch {}
  })();

  loadHomeDonators();
  loadHomeReviews();
}

function donatorRowHtml(d) {
  const rankCls = d.rank <= 3 ? `rank-${d.rank}` : '';
  const badge = d.rank === 1 ? ICO.crown(15) : String(d.rank);
  const initial = (d.name || 'U').replace(/^@/, '')[0] || 'U';
  return `<div class="z-lb-row ${rankCls}">
    <span class="z-lb-rank">${badge}</span>
    <span class="z-lb-avatar">${esc(initial)}</span>
    <div class="z-lb-info">
      <div class="z-lb-name">${esc(d.name)}</div>
      <div class="z-lb-meta">${d.orders_count} ${esc(t('donators_orders'))}</div>
    </div>
    <div class="z-lb-amt">${esc(fmtUzs(d.total_uzs))}</div>
  </div>`;
}

function starsRowHtml(rating) {
  const r = Math.max(1, Math.min(5, Math.round(Number(rating) || 5)));
  let html = '';
  for (let i = 1; i <= 5; i++) {
    html += `<span class="${i <= r ? '' : 'dim'}">${ICO.starFill(13)}</span>`;
  }
  return `<span class="z-rev-stars" aria-label="${r}/5">${html}</span>`;
}

function reviewItemHtml(rev) {
  const initial = (rev.user_name || 'M')[0] || 'M';
  const dateStr = rev.created_at ? new Date(rev.created_at).toLocaleDateString() : '';
  const srcBadge = rev.source === 'bot' ? `<span class="z-rev-src">${esc(t('review_src_bot'))}</span>` : '';
  const delBtn = state.isAdmin ? `<button type="button" class="z-rev-del" data-del-review="${rev.id}">×</button>` : '';
  return `<div class="z-rev-item">
    <div class="z-rev-head">
      <span class="z-lb-avatar" style="width:30px;height:30px;flex-basis:30px;font-size:12px">${esc(initial)}</span>
      <div class="z-rev-meta">
        <div class="z-rev-name-row"><span class="z-rev-name">${esc(rev.user_name)}</span>${srcBadge}</div>
        <div class="z-rev-date">${esc(dateStr)}</div>
      </div>
      ${starsRowHtml(rev.rating)}
      ${delBtn}
    </div>
    <div class="z-rev-text">${esc(rev.text)}</div>
  </div>`;
}

async function loadHomeDonators() {
  const box = document.getElementById('home-top-donators');
  if (!box) return;
  try {
    const res = await api('/top-donators?limit=100');
    const list = Array.isArray(res?.donators) ? res.donators : [];
    state.topDonators = list;
    if (!document.getElementById('home-top-donators')) return;
    if (!list.length) {
      box.innerHTML = `<div class="z-lb-empty">${esc(t('donators_empty'))}</div>`;
      return;
    }
    const preview = list.slice(0, 5);
    const moreBtn = list.length > 5
      ? `<button type="button" class="z-lb-foot-btn" onclick="openLeaderboardModal()">${ICO.trophy(14)} ${esc(t('donators_all'))} (${list.length}) ›</button>`
      : `<button type="button" class="z-lb-foot-btn" onclick="openLeaderboardModal()">${ICO.trophy(14)} ${esc(t('donators_all'))} ›</button>`;
    box.innerHTML = `<div class="z-lb-list">${preview.map(donatorRowHtml).join('')}</div>${moreBtn}`;
  } catch {
    box.innerHTML = `<div class="z-lb-empty">${esc(t('donators_empty'))}</div>`;
  }
}

async function loadHomeReviews() {
  const box = document.getElementById('home-reviews');
  if (!box) return;
  try {
    const res = await api('/reviews?limit=10');
    const list = Array.isArray(res?.reviews) ? res.reviews : [];
    state.reviews = list;
    if (!document.getElementById('home-reviews')) return;
    const writeBtn = `<div class="z-rev-cta-row"><button type="button" class="z-lb-foot-btn" style="margin-top:0" onclick="openReviewModal()">${ICO.edit(14)} ${esc(t('review_leave_btn'))}</button></div>`;
    if (!list.length) {
      box.innerHTML = `<div class="z-lb-empty">${esc(t('reviews_empty'))}</div>${writeBtn}`;
      return;
    }
    box.innerHTML = `<div class="z-rev-list">${list.slice(0, 6).map(reviewItemHtml).join('')}</div>${writeBtn}`;
    box.querySelectorAll('[data-del-review]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const rid = btn.dataset.delReview;
        try {
          await api(`/admin/reviews/${encodeURIComponent(rid)}`, { method: 'DELETE' });
          toast(t('review_deleted'));
          loadHomeReviews();
        } catch (e) { toast(e.message); }
      });
    });
  } catch {
    box.innerHTML = `<div class="z-lb-empty">${esc(t('reviews_empty'))}</div>`;
  }
}

async function openLeaderboardModal() {
  openModal(`
    <div style="display:flex;align-items:center;gap:11px;margin-bottom:14px">
      <span class="ico-box" style="background:rgba(250,204,21,.16);color:#facc15;border-color:rgba(250,204,21,.35)">${ICO.trophy(20)}</span>
      <div>
        <div class="product-title" style="font-size:18px">${esc(t('donators_modal_title'))}</div>
        <div class="product-sub">1 — 100</div>
      </div>
    </div>
    <div id="lb-modal-body" class="z-lb-modal-list"><div class="z-lb-empty">${esc(t('loading'))}</div></div>
  `);
  try {
    const res = await api('/top-donators?limit=100');
    const list = Array.isArray(res?.donators) ? res.donators : [];
    const body = document.getElementById('lb-modal-body');
    if (!body) return;
    if (!list.length) {
      body.innerHTML = `<div class="z-lb-empty">${esc(t('donators_empty'))}</div>`;
      return;
    }
    body.innerHTML = list.map(donatorRowHtml).join('');
  } catch (e) {
    const body = document.getElementById('lb-modal-body');
    if (body) body.innerHTML = `<div class="z-lb-empty">${esc(e.message)}</div>`;
  }
}

async function openReviewModal(orderId = '') {
  openModal(`
    <div style="display:flex;align-items:center;gap:11px;margin-bottom:10px">
      <span class="ico-box cyan">${ICO.star(20)}</span>
      <div>
        <div class="product-title" style="font-size:18px">${esc(t('review_modal_title'))}</div>
        <div class="product-sub">${esc(t('reviews_title'))}</div>
      </div>
    </div>
    <div id="rev-modal-body"><div class="z-lb-empty">${esc(t('loading'))}</div></div>
  `);

  let elig;
  try {
    const q = orderId ? `?order_id=${encodeURIComponent(orderId)}` : '';
    elig = await api(`/reviews/eligibility${q}`);
  } catch (e) {
    const box = document.getElementById('rev-modal-body');
    if (box) box.innerHTML = `<div class="z-lb-empty">${esc(e.message)}</div>`;
    return;
  }

  const box = document.getElementById('rev-modal-body');
  if (!box) return;

  if (!elig || !elig.can_review) {
    box.innerHTML = `
      <div style="text-align:center;padding:12px 6px">
        <div class="empty-icon" style="margin:0 auto 10px">${ICO.lock(24)}</div>
        <div style="font-weight:700;font-size:14.5px;color:#f5f6ff;margin-bottom:6px">${esc(t('review_locked_title'))}</div>
        <div style="font-size:12.5px;color:#a0a8cc;line-height:1.45">${esc(elig?.error || t('review_only_hint'))}</div>
        <button type="button" class="btn btn-primary" style="margin-top:16px" onclick="closeModal();setRoute('catalog')">${esc(t('review_go_shop'))}</button>
      </div>
    `;
    return;
  }

  const boundOrderId = elig.order_id || orderId || '';
  let selectedRating = 5;
  box.innerHTML = `
    <div class="z-star-picker" id="rev-star-picker">
      ${[1, 2, 3, 4, 5].map((n) => `<button type="button" class="z-star-btn active" data-star="${n}" aria-label="${n}">${ICO.starFill(20)}</button>`).join('')}
    </div>
    <textarea id="rev-text" class="z-rev-textarea" maxlength="500" placeholder="${esc(t('review_ph'))}"></textarea>
    <button type="button" class="btn btn-primary" id="rev-submit" style="margin-top:12px">${esc(t('review_send'))}</button>
  `;
  const picker = document.getElementById('rev-star-picker');
  const paintStars = () => {
    picker?.querySelectorAll('[data-star]').forEach((b) => {
      b.classList.toggle('active', Number(b.dataset.star) <= selectedRating);
    });
  };
  picker?.querySelectorAll('[data-star]').forEach((b) => {
    b.addEventListener('click', () => {
      selectedRating = Number(b.dataset.star) || 5;
      paintStars();
    });
  });
  const submitBtn = document.getElementById('rev-submit');
  submitBtn?.addEventListener('click', async () => {
    const txt = (document.getElementById('rev-text')?.value || '').trim();
    if (txt.length < 2) {
      toast(t('review_need_text'));
      return;
    }
    submitBtn.disabled = true;
    try {
      await api('/reviews', {
        method: 'POST',
        body: JSON.stringify({ rating: selectedRating, text: txt, order_id: boundOrderId || undefined }),
      });
      closeModal();
      toast(t('review_sent'));
      loadHomeReviews();
    } catch (e) {
      toast(e.message);
      submitBtn.disabled = false;
    }
  });
}

function catIcon(slug) {
  if (slug === 'top-ups') return ICO.bolt(14);
  if (slug === 'gift-cards') return ICO.gift(14);
  return ICO.grid(14);
}

function brandCard(b) {
  const countWord = b.product_count > 1 ? t('product_many') : t('product_one');
  return `<button type="button" class="brand-card" data-slug="${esc(b.slug)}">
    <div class="brand-logo">${b.logo_url ? `<img src="${esc(b.logo_url)}" alt="${esc(b.name)}" loading="lazy" onerror="this.style.display='none'">` : ICO.gamepad(32)}</div>
    <div class="brand-scrim" aria-hidden="true"></div>
    <span class="brand-cat-badge">${esc(catLabel(b.category_slug))}</span>
    <div class="brand-info">
      <div class="brand-text">
        <div class="brand-name">${esc(b.name)}</div>
        <div class="brand-meta">${b.product_count} ${esc(countWord)}${b.region ? ' · ' + esc(b.region) : ''}</div>
      </div>
      <span class="z-game-arrow" aria-hidden="true">›</span>
    </div>
  </button>`;
}

// ---------- Catalog (Do'kon) ----------
async function renderCatalog(v) {
  if (!state.catalog) {
    try { state.catalog = await api('/catalog'); }
    catch (e) { v.innerHTML = `<div class="empty"><div class="empty-icon warn">${ICO.alert(24)}</div><p>${esc(e.message)}</p></div>`; return; }
  }
  const cats = state.catalog.categories || [];
  const totalCount = (state.catalog.brands || []).length;
  v.innerHTML = `
    <div class="cat-head">
      <div class="cat-head-left">
        <span class="ico-box">${ICO.gamepad(18)}</span>
        <div>
          <div class="cat-head-title">${esc(t('shop_title'))}</div>
          <div class="cat-head-sub">${esc(t('shop_sub'))}</div>
        </div>
      </div>
      <span class="cat-count-pill" id="catalog-count">${totalCount} ${esc(t('shop_brands'))}</span>
    </div>
    <div class="searchbar">
      <span class="searchbar-ico">${ICO.search(18)}</span>
      <input id="search" type="search" placeholder="${esc(t('search_ph'))}" autocomplete="off" />
      <button type="button" class="searchbar-clear" id="search-clear" hidden aria-label="Clear">×</button>
    </div>
    <div class="cat-row" id="cat-row">
      <button type="button" class="cat-chip active" data-cat="">${ICO.grid(14)}<span>${esc(t('cat_all'))}</span></button>
      ${cats.map(c => `<button type="button" class="cat-chip" data-cat="${esc(c)}">${catIcon(c)}<span>${esc(catLabel(c))}</span></button>`).join('')}
    </div>
    <div class="brand-grid" id="catalog-grid" style="margin-top:14px"></div>
    <div id="catalog-empty" class="empty" hidden><div class="empty-icon">${ICO.search(26)}</div><p>${esc(t('no_results'))}</p></div>
  `;
  const grid = document.getElementById('catalog-grid');
  const countEl = document.getElementById('catalog-count');
  const searchEl = document.getElementById('search');
  const clearBtn = document.getElementById('search-clear');
  function draw(list) {
    if (countEl) countEl.textContent = `${list.length} ${t('shop_brands')}`;
    if (!list.length) { grid.innerHTML = ''; document.getElementById('catalog-empty').hidden = false; return; }
    document.getElementById('catalog-empty').hidden = true;
    grid.innerHTML = list.map(brandCard).join('');
    grid.querySelectorAll('.brand-card').forEach(el => el.addEventListener('click', () => openBrand(el.dataset.slug)));
  }
  draw(state.catalog.brands || []);
  let currentCat = '';
  function filter() {
    const q = (searchEl?.value || '').toLowerCase().trim();
    if (clearBtn) clearBtn.hidden = !q;
    let list = state.catalog.brands || [];
    if (currentCat) list = list.filter(b => b.category_slug === currentCat);
    if (q) list = list.filter(b => `${b.name || ''} ${b.slug || ''} ${b.category_name || ''}`.toLowerCase().includes(q));
    draw(list);
  }
  searchEl?.addEventListener('input', filter);
  clearBtn?.addEventListener('click', () => {
    if (searchEl) searchEl.value = '';
    filter();
    searchEl?.focus();
  });
  document.getElementById('cat-row')?.addEventListener('click', (e) => {
    const chip = e.target.closest('.cat-chip');
    if (!chip) return;
    currentCat = chip.dataset.cat;
    document.querySelectorAll('#cat-row .cat-chip').forEach(x => x.classList.remove('active'));
    chip.classList.add('active');
    filter();
  });
}

// ---------- Brand detail (Full-bleed banner + filter pills + 2-col packages) ----------
function shortProductPill(name) {
  const n = String(name || '').trim();
  const map = {
    'алмазы': 'Diamonds',
    'подписка': 'Subscription',
    'наборы': 'Packs',
    'пополнение кошелька steam': 'Steam Wallet',
  };
  return map[n.toLowerCase()] || n;
}

function skuDisplayPricing(brand, s) {
  const steamMode = !!(brand.is_steam || isSteamSlug(brand.slug));
  const hasPrice = !!s.has_override || !!s.auto_priced || (steamMode && (Number(s.unit_price_usd) > 0 || Number(s.price_usd) > 0));
  if (!hasPrice) return { hasPrice: false, origUzs: 0, finalUzs: 0, label: t('price_not_set'), sub: '' };

  if (steamMode && !s.has_override) {
    if (s.kind === 'fixed') {
      const origUzs = calcSteamUzs(Number(s.price_usd));
      const d = applyPromoDiscount(origUzs);
      return { hasPrice: true, origUzs: d.orig, finalUzs: d.final, disc: d.discount, label: fmtUzs(d.final), sub: '' };
    }
    const sampleUsd = s.kind === 'amount' ? Math.max(1, Number(s.min_amount_usd) || 1) : 1;
    const baseUsd = Number(s.unit_price_usd) * sampleUsd;
    const origUzs = calcSteamUzs(baseUsd);
    const d = applyPromoDiscount(origUzs);
    const unitLabel = s.kind === 'amount' ? `1$ dan · ${fmtUzs(d.final)}` : `${fmtUzs(d.final)}${t('unit_suffix')}`;
    return {
      hasPrice: true,
      origUzs: d.orig,
      finalUzs: d.final,
      disc: d.discount,
      label: unitLabel,
      sub: s.kind === 'amount' ? `min $${s.min_amount_usd} – max $${s.max_amount_usd}` : '',
    };
  }

  if (s.kind === 'fixed') {
    const origUzs = Math.round(Number(s.price_usd) * getRate());
    const d = applyPromoDiscount(origUzs);
    return { hasPrice: true, origUzs: d.orig, finalUzs: d.final, disc: d.discount, label: fmtUzs(d.final), sub: '' };
  }
  const baseUsd = Number(s.unit_price_usd) * (s.kind === 'unit' ? 1 : (Number(s.min_amount_usd) || 1));
  const origUzs = Math.round(baseUsd * getRate());
  const d = applyPromoDiscount(origUzs);
  return {
    hasPrice: true,
    origUzs: d.orig,
    finalUzs: d.final,
    disc: d.discount,
    label: s.kind === 'unit' ? `${fmtUzs(d.final)}${t('unit_suffix')}` : t('amount_kind'),
    sub: s.kind === 'unit' ? `min ${s.min_qty} max ${s.max_qty}` : `min $${s.min_amount_usd} max $${s.max_amount_usd}`,
  };
}

function renderActivePromoStrip() {
  const p = getActivePromo();
  if (!p) return '';
  return `<div class="promo-strip">
    <div class="promo-strip-left">
      <span class="ico-inline" style="color:#34d399;margin:0">${ICO.tag(14)}</span>
      <span class="promo-badge">${esc(p.code)}</span>
      <span>-${esc(p.discount_percent)}% ${esc(t('promo_off'))}</span>
    </div>
    <span class="promo-timer" data-promo-exp="${esc(p.expires_at)}">${esc(formatCountdown(p.expires_at))}</span>
  </div>`;
}

function renderBrandPage(v, brand) {
  const products = brand.products || [];
  let idx = Number(state.brandProductIdx) || 0;
  if (idx < 0 || idx >= products.length) idx = 0;
  state.brandProductIdx = idx;

  const activeProd = products[idx] || null;
  const heroSrc = brand.hero_image_url || brand.logo_url || '';
  const steamMode = !!(brand.is_steam || isSteamSlug(brand.slug));

  const pillsHtml = products.length > 1
    ? `<div class="bp-pills">${products.map((p, i) => `
        <button type="button" class="bp-pill ${i === idx ? 'active' : ''}" data-pidx="${i}">
          <span class="bp-pill-dot" aria-hidden="true"></span>
          <span>${esc(shortProductPill(p.name))}</span>
        </button>`).join('')}</div>`
    : '';

  const skus = activeProd?.skus || [];
  const cardsHtml = skus.map((s, si) => {
    const info = skuDisplayPricing(brand, s);
    const thumb = s.image_url || brand.logo_url || '';
    const isWide = skus.length === 1 || (steamMode && s.kind === 'amount');
    return `<button type="button" class="pkg-card ${isWide ? 'full' : ''}" data-si="${si}">
      ${info.disc ? `<span class="pkg-disc-badge">-${esc(info.disc)}%</span>` : ''}
      <span class="pkg-thumb">${thumb ? `<img src="${esc(thumb)}" alt="" loading="lazy" onerror="this.remove()">` : ICO.gamepad(22)}</span>
      <span class="pkg-info">
        <span class="pkg-name">${esc(s.name)}</span>
        <span class="pkg-price">${esc(info.label)}</span>
        ${info.disc && info.origUzs > info.finalUzs ? `<span class="pkg-old-price">${esc(fmtUzs(info.origUzs))}</span>` : ''}
        ${info.sub ? `<span class="pkg-meta">${esc(info.sub)}</span>` : ''}
      </span>
    </button>`;
  }).join('');

  v.innerHTML = `
    <div class="brand-page">
      <div class="bp-hero">
        ${heroSrc ? `<img class="bp-hero-img" src="${esc(heroSrc)}" alt="" onerror="this.remove()">` : ''}
        <div class="bp-hero-scrim" aria-hidden="true"></div>
        <button type="button" class="bp-back" id="bp-back-btn" aria-label="Back">${ICO.chevronLeft(20)}</button>
        <div class="bp-hero-info">
          <div style="min-width:0">
            <div class="bp-title">${esc(brand.name)}${brand.region ? ` <span style="opacity:.75;font-size:17px">(${esc(brand.region)})</span>` : ''}</div>
            <div class="bp-sub">${esc(catLabel(brand.category_slug))}${steamMode ? ` · 1$ = ${fmtUzs(getRate())}` : ''}</div>
          </div>
        </div>
      </div>
      <div class="bp-body">
        ${renderActivePromoStrip()}
        ${pillsHtml}
        <div class="bp-section-head">
          <div class="bp-section-title">${esc(t('select_pack'))}</div>
          <span class="bp-section-count">${skus.length} ${esc(t('product_many'))}</span>
        </div>
        ${skus.length
          ? `<div class="pkg-grid">${cardsHtml}</div>`
          : `<div class="empty"><div class="empty-icon">${ICO.pkg(24)}</div><p>${esc(t('no_products'))}</p></div>`}
      </div>
    </div>
  `;

  v.querySelector('#bp-back-btn')?.addEventListener('click', () => {
    const backTo = state.prevRoute && state.prevRoute !== 'brand' ? state.prevRoute : 'home';
    setRoute(backTo);
  });

  v.querySelectorAll('.bp-pill').forEach(btn => {
    btn.addEventListener('click', () => {
      state.brandProductIdx = Number(btn.dataset.pidx) || 0;
      renderBrandPage(v, brand);
    });
  });

  v.querySelectorAll('.pkg-card').forEach(btn => {
    btn.addEventListener('click', () => {
      const si = Number(btn.dataset.si);
      const sku = skus[si];
      if (sku && activeProd) openOrder(brand, activeProd, sku);
    });
  });
}

async function openBrand(slug) {
  closeModal();
  if (state.route !== 'brand') state.prevRoute = state.route;
  state.route = 'brand';
  state.brandProductIdx = 0;
  document.querySelectorAll('.navbtn').forEach(b => b.classList.toggle('active', b.dataset.route === 'catalog'));
  const v = document.getElementById('view');
  v.innerHTML = '<div class="spinner"></div>';
  window.scrollTo({ top: 0, behavior: 'instant' });
  try {
    const brand = await api('/brand/' + encodeURIComponent(slug));
    if (brand.pricing && brand.pricing.usd_rate) state.pricing = brand.pricing;
    state.currentBrand = brand;
    renderBrandPage(v, brand);
  } catch (e) {
    v.innerHTML = `<div class="empty"><div class="empty-icon warn">${ICO.alert(24)}</div><p>${esc(e.message)}</p><button class="btn btn-secondary" style="margin-top:14px;width:auto;padding:10px 20px" onclick="setRoute('catalog')">${esc(t('nav_catalog'))}</button></div>`;
  }
}

// ---------- Order flow ----------
function localizedObj(obj) {
  if (!obj) return '';
  return obj[state.lang] || obj.uz || obj.ru || obj.en || '';
}

function openOrder(brand, product, sku) {
  const steamMode = !!(brand.is_steam || isSteamSlug(brand.slug));
  const fields = product.required_fields || [];
  const fieldsHtml = fields.map(f => {
    const isSteamLogin = steamMode && /steam|login|user/i.test(f.key);
    const ph = isSteamLogin ? t('steam_login_ph') : localizedObj(f.placeholder);
    const label = isSteamLogin ? t('steam_login_label') : (localizedObj(f.label) || f.key);
    return `<div class="field">
      <label>${esc(label)}${f.required ? ' *' : ''}</label>
      <input name="${esc(f.key)}" placeholder="${esc(ph)}" ${f.pattern ? `pattern="${esc(f.pattern)}"` : ''} ${f.required ? 'required' : ''} />
    </div>`;
  }).join('');

  let amountField = '';
  const steamQuick = [1, 5, 10, 20, 50, 100];
  if (sku.kind === 'unit') {
    const minQ = sku.min_qty || 1;
    amountField = `<div class="field"><label>${esc(t('qty_label'))} (${minQ}–${sku.max_qty || 100000})</label><input name="quantity" type="number" min="${minQ}" max="${sku.max_qty || 100000}" value="${minQ}" required /></div>`;
  } else if (sku.kind === 'amount') {
    const minA = Number(sku.min_amount_usd) || 1;
    const maxA = Number(sku.max_amount_usd) || 500;
    const quickHtml = steamMode
      ? `<div class="steam-quick-row">${steamQuick.filter(x => x >= minA && x <= maxA).map(x => `<button type="button" class="steam-chip ${x === minA ? 'active' : ''}" data-amt="${x}">$${x}</button>`).join('')}</div>`
      : '';
    amountField = `<div class="field"><label>${esc(t('amount_label'))}, ${minA}–${maxA})</label><input name="amount_usd" type="number" step="0.01" min="${minA}" max="${maxA}" value="${minA}" required />${quickHtml}</div>`;
  }

  const hasPrice = !!sku.has_override || !!sku.auto_priced || (steamMode && (Number(sku.unit_price_usd) > 0 || Number(sku.price_usd) > 0));
  const round2 = (v) => {
    const n = Number(v);
    return Number.isFinite(n) ? Number((Math.round((n + Number.EPSILON) * 100) / 100).toFixed(2)) : undefined;
  };
  const computeCurrentUzs = (root) => {
    if (!hasPrice) return { orig: 0, final: 0, discount: 0, promo: null, baseUsd: 0 };
    let baseUsd = 0;
    const qEl = root?.querySelector('input[name="quantity"]');
    const aEl = root?.querySelector('input[name="amount_usd"]');
    if (sku.kind === 'unit') {
      baseUsd = Number(sku.unit_price_usd) * (Number(qEl?.value) || Number(sku.min_qty) || 1);
    } else if (sku.kind === 'amount') {
      baseUsd = Number(sku.unit_price_usd) * (Number(aEl?.value) || Number(sku.min_amount_usd) || 1);
    } else {
      baseUsd = Number(sku.price_usd);
    }
    const retailOrig = (steamMode && !sku.has_override) ? calcSteamUzs(baseUsd) : Math.round(baseUsd * getRate());
    return { ...applyPromoDiscount(retailOrig), baseUsd };
  };

  const initialPrice = computeCurrentUzs(null);
  const activePromo = getActivePromo();

  openModal(`
    <div style="display:flex;align-items:center;gap:11px;margin-bottom:12px">
      ${(sku.image_url || brand.logo_url) ? `<span class="pkg-thumb" style="width:46px;height:46px"><img src="${esc(sku.image_url || brand.logo_url)}" alt="" onerror="this.remove()"></span>` : `<span class="ico-box">${ICO.gamepad(20)}</span>`}
      <div style="min-width:0">
        <div class="product-title" style="font-size:17px">${esc(sku.name)}</div>
        <div class="product-sub">${esc(brand.name)} · ${esc(product.name)}</div>
      </div>
    </div>
    <div class="order-price-box" id="order-price-box">
      <div class="order-price-label">${esc(t('total_to_pay'))}</div>
      <div class="order-price-row">
        <span class="order-price-new" id="order-price-new">${esc(hasPrice ? fmtUzs(initialPrice.final) : t('price_not_set'))}</span>
        <span class="order-price-old" id="order-price-old" ${initialPrice.discount ? '' : 'hidden'}>${esc(fmtUzs(initialPrice.orig))}</span>
        <span class="pkg-disc-badge" id="order-disc-badge" style="position:static" ${initialPrice.discount ? '' : 'hidden'}>-${esc(initialPrice.discount)}%</span>
      </div>
      ${steamMode && !sku.has_override ? `<div class="order-price-note">${esc(t('steam_profit_note'))} (1$ = ${esc(fmtUzs(getRate()))})</div>` : ''}
    </div>
    ${fieldsHtml}
    ${amountField}
    <div class="field">
      <label>${esc(t('promo_title'))}</label>
      <div class="promo-inline-row">
        <input id="order-promo-input" placeholder="${esc(t('promo_ph'))}" value="${esc(activePromo ? activePromo.code : '')}" />
        <button type="button" class="btn btn-secondary" id="order-promo-btn" style="width:auto;padding:0 16px;white-space:nowrap">${esc(activePromo ? t('promo_remove') : t('promo_apply'))}</button>
      </div>
      <div id="order-promo-status" style="margin-top:6px;font-size:11.5px;color:var(--good)">
        ${activePromo ? `${esc(activePromo.code)} · -${esc(activePromo.discount_percent)}% · <span data-promo-exp="${esc(activePromo.expires_at)}">${esc(formatCountdown(activePromo.expires_at))}</span>` : ''}
      </div>
    </div>
    <div id="validate-box"></div>
    <div style="display:flex;gap:10px;margin-top:6px">
      ${fields.length ? `<button class="btn btn-secondary" id="btn-validate">${esc(t('check_id'))}</button>` : ''}
      <button class="btn btn-primary" id="btn-order" ${hasPrice ? '' : 'disabled'}>${esc(hasPrice ? t('order_now') : t('price_not_set'))}</button>
    </div>
  `);

  const modalBody = document.getElementById('modal-body');
  const updatePriceUI = () => {
    const calc = computeCurrentUzs(modalBody);
    const newEl = modalBody.querySelector('#order-price-new');
    const oldEl = modalBody.querySelector('#order-price-old');
    const badgeEl = modalBody.querySelector('#order-disc-badge');
    if (newEl) newEl.textContent = hasPrice ? fmtUzs(calc.final) : t('price_not_set');
    if (oldEl) { oldEl.textContent = fmtUzs(calc.orig); oldEl.hidden = !calc.discount; }
    if (badgeEl) { badgeEl.textContent = `-${calc.discount}%`; badgeEl.hidden = !calc.discount; }
  };

  modalBody.querySelector('input[name="quantity"]')?.addEventListener('input', updatePriceUI);
  const amtInput = modalBody.querySelector('input[name="amount_usd"]');
  amtInput?.addEventListener('input', () => {
    const val = Number(amtInput.value);
    modalBody.querySelectorAll('.steam-chip').forEach(ch => ch.classList.toggle('active', Number(ch.dataset.amt) === val));
    updatePriceUI();
  });
  modalBody.querySelectorAll('.steam-chip').forEach(ch => {
    ch.addEventListener('click', () => {
      if (amtInput) {
        amtInput.value = ch.dataset.amt;
        modalBody.querySelectorAll('.steam-chip').forEach(x => x.classList.toggle('active', x === ch));
        updatePriceUI();
      }
    });
  });

  const promoBtn = modalBody.querySelector('#order-promo-btn');
  const promoInput = modalBody.querySelector('#order-promo-input');
  const promoStatus = modalBody.querySelector('#order-promo-status');
  promoBtn?.addEventListener('click', async () => {
    if (getActivePromo() && promoBtn.dataset.mode !== 'apply') {
      clearPromo(false);
      if (promoInput) promoInput.value = '';
      if (promoStatus) promoStatus.textContent = '';
      promoBtn.textContent = t('promo_apply');
      promoBtn.dataset.mode = 'apply';
      updatePriceUI();
      toast(t('promo_removed_toast'));
      return;
    }
    const code = (promoInput?.value || '').trim();
    if (!code) { toast(t('promo_ph')); return; }
    promoBtn.disabled = true;
    try {
      const saved = await validateAndSavePromo(code);
      if (promoStatus) {
        promoStatus.style.color = 'var(--good)';
        promoStatus.innerHTML = `${esc(saved.code)} · -${esc(saved.discount_percent)}% · <span data-promo-exp="${esc(saved.expires_at)}">${esc(formatCountdown(saved.expires_at))}</span>`;
      }
      promoBtn.textContent = t('promo_remove');
      promoBtn.dataset.mode = 'remove';
      updatePriceUI();
    } catch (err) {
      clearPromo(false);
      if (promoStatus) { promoStatus.style.color = 'var(--bad)'; promoStatus.textContent = err.message; }
      updatePriceUI();
      toast(err.message);
    } finally {
      promoBtn.disabled = false;
    }
  });
  promoInput?.addEventListener('input', () => {
    const ap = getActivePromo();
    const typed = promoInput.value.trim().toUpperCase();
    if (promoBtn) {
      const isSame = ap && typed === ap.code;
      promoBtn.textContent = isSame ? t('promo_remove') : t('promo_apply');
      promoBtn.dataset.mode = isSame ? 'remove' : 'apply';
    }
  });

  const btnValidate = modalBody.querySelector('#btn-validate');
  if (btnValidate) {
    btnValidate.addEventListener('click', async () => {
      const fd = collectFields(modalBody, fields);
      const hasUsername = fields.find(f => f.key === 'username');
      const hasPlayerId = fields.find(f => f.key === 'player_id');
      const hasSteamLogin = fields.find(f => f.key === 'steam_login');
      const targetId = fd.player_id || fd.steam_login || fd.account_id || fd.user_id || fd.login || fd.uid || '';
      if (hasUsername && !fd.username) { toast(t('enter_username')); return; }
      if (hasSteamLogin && !fd.steam_login) { toast(t('steam_login_ph')); return; }
      if (hasPlayerId && !fd.player_id) { toast(t('enter_player_id')); return; }
      if (!hasUsername && !targetId) { toast(t('enter_player_id')); return; }
      btnValidate.disabled = true; btnValidate.textContent = t('checking');
      try {
        const valPayload = { brand: brand.slug, ...fd };
        if (!valPayload.player_id && targetId) valPayload.player_id = targetId;
        const r = await api('/validate', { method: 'POST', body: JSON.stringify(valPayload) });
        const box = document.getElementById('validate-box');
        if (r.status === 'valid') {
          const displayName = (r.name || fd.username || fd.player_id || fd.steam_login || t('val_valid')).toString().trim();
          const metaParts = [];
          if (fd.username) metaParts.push(`@${String(fd.username).replace(/^@+/, '')}`);
          if (fd.steam_login) metaParts.push(`Steam: ${fd.steam_login}`);
          if (fd.player_id) metaParts.push(`${t('val_id_label')}: ${fd.player_id}`);
          if (fd.server_id) metaParts.push(`${t('val_server_label')}: ${fd.server_id}`);
          if (r.matched_region) metaParts.push(`${t('val_region_label')}: ${String(r.matched_region).toUpperCase()}`);
          else if (r.from_other_region && r.matched_brand_name) metaParts.push(String(r.matched_brand_name));
          if (r.extra && !metaParts.includes(String(r.extra))) metaParts.push(String(r.extra));
          const metaText = metaParts.join(' · ') || brand.name;
          const kickerText = r.from_other_region ? `${t('val_other_region')} (${r.matched_brand_name || r.matched_region || r.matched_brand})` : t('val_verified_label');
          const switchBtn = (r.from_other_region && r.matched_brand)
            ? `<button type="button" class="btn btn-secondary" style="margin-top:8px;padding:8px 12px;font-size:12px" onclick="closeModal();openBrand('${esc(r.matched_brand)}')">${esc(t('val_switch_region'))} →</button>`
            : '';
          box.innerHTML = `
            <div class="val-card" role="status" aria-live="polite" style="flex-wrap:wrap">
              <div class="val-avatar-wrap" aria-hidden="true">
                <div class="val-avatar">
                  <svg width="24" height="24" viewBox="0 0 24 24" fill="none"><path d="M5.5 12.5L9.8 16.8L18.5 7.5" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></svg>
                </div>
              </div>
              <div class="val-info">
                <div class="val-kicker"><span class="val-kicker-dot"></span>${esc(kickerText)}</div>
                <div class="val-name">${esc(displayName)}</div>
                <div class="val-meta">${esc(metaText)}</div>
                ${switchBtn}
              </div>
            </div>`;
        } else if (r.status === 'invalid') {
          const reason = r.reason ? ` (${esc(r.reason)})` : '';
          const regNote = Array.isArray(r.searched_regions) && r.searched_regions.length > 1
            ? `<div style="font-size:11px;opacity:.8;margin-top:2px">${r.searched_regions.length} ${esc(t('val_checked_regions'))}</div>`
            : '';
          box.innerHTML = `
            <div class="validate-result invalid" role="alert">
              <div class="val-status-icon" aria-hidden="true">
                <svg width="15" height="15" viewBox="0 0 20 20" fill="none"><path d="M6 6L14 14M14 6L6 14" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/></svg>
              </div>
              <div><b>${esc(t('val_invalid'))}</b>${reason}${regNote}</div>
            </div>`;
        } else {
          const cls = r.status || 'error';
          const msg = r.status === 'unsupported' ? t('val_unsupported') : t('val_error');
          box.innerHTML = `<div class="validate-result ${esc(cls)}">${esc(msg)}</div>`;
        }
        if (r.suggested_brands?.length && r.status !== 'valid') box.innerHTML += `<div class="validate-result error">${esc(t('val_try'))} ${r.suggested_brands.map(esc).join(', ')}</div>`;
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
    const ap = getActivePromo();
    const expectedBase = sku.kind === 'fixed' ? sku.price_usd
      : sku.kind === 'unit' ? Number(sku.unit_price_usd) * Number(modalBody.querySelector('input[name="quantity"]')?.value || sku.min_qty || 1)
      : Number(sku.unit_price_usd) * Number(modalBody.querySelector('input[name="amount_usd"]')?.value || sku.min_amount_usd || 1);
    const body = {
      sku_id: sku.sku_id,
      brand_slug: brand.slug,
      product_name: product.name,
      sku_name: sku.name,
      expected_price: round2(expectedBase),
      fulfillment_data: fd,
      promo_code: ap ? ap.code : undefined,
    };
    const qInput = modalBody.querySelector('input[name="quantity"]');
    const aInput = modalBody.querySelector('input[name="amount_usd"]');
    if (qInput) body.quantity = Number(qInput.value);
    if (aInput) body.amount_usd = round2(aInput.value);

    const btn = modalBody.querySelector('#btn-order');
    btn.disabled = true; btn.textContent = t('placing_order');
    try {
      const r = await api('/order', { method: 'POST', body: JSON.stringify(body) });
      closeModal();
      toast(t('order_placed_toast'));
      state.orders = [];
      if (state.route === 'orders') renderOrders(document.getElementById('view'));
      const paidText = r.final_price_uzs ? fmtUzs(r.final_price_uzs) : money(r.price_usd);
      openModal(`
        <div style="text-align:center;padding:12px 0">
          <div class="order-success-ico">${ICO.check(32)}</div>
          <div class="product-title" style="font-size:18px">${esc(t('order_placed_title'))}</div>
          <div class="product-sub" style="margin:8px 0 14px">${esc(t('status_label'))}: ${esc(r.status)} · ${esc(paidText)}${r.promo_code ? ` (${esc(r.promo_code)} -${esc(r.discount_percent)}%)` : ''}</div>
          <div class="order-meta">${esc(t('order_id_label'))}: ${esc(r.merchant_order_id)}</div>
          ${['delivered', 'completed'].includes(String(r.status || '').toLowerCase())
            ? `<div class="z-order-btn-row">
                <button class="btn btn-primary" onclick="closeModal();setRoute('orders')">${esc(t('view_orders'))}</button>
                <button class="btn btn-ghost" onclick="openReviewModal('${esc(r.merchant_order_id || '')}')">${esc(t('review_leave_btn'))}</button>
              </div>`
            : `<div style="margin-top:8px;font-size:11.5px;color:#98a0c7">${esc(t('review_only_hint'))}</div>
               <button class="btn btn-primary" style="margin-top:14px" onclick="closeModal();setRoute('orders')">${esc(t('view_orders'))}</button>`}
        </div>
      `);
    } catch (e) {
      if (/promokod|promo/i.test(e.message)) {
        clearPromo(false);
        updatePriceUI();
      }
      toast(e.message);
    } finally {
      btn.disabled = false; btn.textContent = t('order_now');
    }
  });
}

// ---------- Promocode Modal ----------
function openPromoModal() {
  const ap = getActivePromo();
  openModal(`
    <div style="display:flex;align-items:center;gap:11px;margin-bottom:14px">
      <span class="ico-box pink">${ICO.gift(20)}</span>
      <div>
        <div class="product-title" style="font-size:18px">${esc(t('promo_title'))}</div>
        <div class="product-sub">${esc(t('promo_sub'))}</div>
      </div>
    </div>
    ${ap ? `<div class="promo-strip">
      <div class="promo-strip-left">
        <span class="promo-badge">${esc(ap.code)}</span>
        <span>-${esc(ap.discount_percent)}% ${esc(t('promo_off'))}</span>
      </div>
      <span class="promo-timer" data-promo-exp="${esc(ap.expires_at)}">${esc(formatCountdown(ap.expires_at))}</span>
    </div>` : ''}
    <div class="field">
      <label>${esc(t('promo_code_label'))}</label>
      <input id="pm-code" placeholder="${esc(t('promo_ph'))}" value="${esc(ap ? ap.code : '')}" style="text-transform:uppercase;letter-spacing:.06em;font-weight:800" />
    </div>
    <div style="display:flex;gap:8px">
      <button type="button" class="btn btn-primary" id="pm-apply">${esc(t('promo_apply'))}</button>
      ${ap ? `<button type="button" class="btn btn-secondary" id="pm-remove" style="width:auto;padding:0 18px">${esc(t('promo_remove'))}</button>` : ''}
    </div>
  `);
  const modalBody = document.getElementById('modal-body');
  modalBody.querySelector('#pm-apply')?.addEventListener('click', async () => {
    const code = modalBody.querySelector('#pm-code')?.value || '';
    const btn = modalBody.querySelector('#pm-apply');
    btn.disabled = true;
    try {
      await validateAndSavePromo(code);
      if (state.route === 'brand' && state.currentBrand) renderBrandPage(document.getElementById('view'), state.currentBrand);
      if (state.route === 'profile') renderProfile(document.getElementById('view'));
      closeModal();
    } catch (e) {
      toast(e.message);
    } finally {
      btn.disabled = false;
    }
  });
  modalBody.querySelector('#pm-remove')?.addEventListener('click', () => {
    clearPromo(false);
    toast(t('promo_removed_toast'));
    if (state.route === 'brand' && state.currentBrand) renderBrandPage(document.getElementById('view'), state.currentBrand);
    if (state.route === 'profile') renderProfile(document.getElementById('view'));
    closeModal();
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
      v.innerHTML = `<div class="empty"><div class="empty-icon">${ICO.pkg(26)}</div><p>${t('no_orders')}</p></div>`;
      return;
    }
    v.innerHTML = `
      <div class="cat-head" style="margin-bottom:12px">
        <div class="cat-head-left">
          <span class="ico-box cyan">${ICO.receipt(18)}</span>
          <div>
            <div class="cat-head-title">${esc(t('nav_orders'))}</div>
            <div class="cat-head-sub">${esc(t('act_orders_s'))}</div>
          </div>
        </div>
        <span class="cat-count-pill">${rows.length}</span>
      </div>
      ${rows.map(orderCard).join('')}
    `;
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
    v.innerHTML = `<div class="empty"><div class="empty-icon warn">${ICO.alert(24)}</div><p>${esc(e.message)}</p><p style="font-size:11px;margin-top:8px">${esc(t('open_from_tg'))}</p></div>`;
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
    ${r.failure_reason ? `<div class="order-meta" style="color:var(--bad);margin-top:4px;display:flex;align-items:center;gap:5px">${ICO.alert(13)}<span>${esc(r.failure_reason)}</span></div>` : ''}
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
    v.innerHTML = `<div class="empty"><div class="empty-icon">${ICO.lock(26)}</div><p>${esc(t('admin_required'))}</p></div>`;
    return;
  }
  v.innerHTML = '<div class="spinner"></div>';
  try {
    const [stats, users, orders, products, promoRes, pricingRes] = await Promise.all([
      api('/admin/stats'),
      api('/admin/users'),
      api('/admin/orders'),
      api('/admin/products'),
      api('/admin/promos').catch(() => ({ promos: [] })),
      api('/admin/pricing').catch(() => state.pricing),
    ]);
    if (pricingRes?.usd_rate) state.pricing = pricingRes;
    const promos = promoRes?.promos || [];
    const byStatus = (stats.by_status || []).map(s => `${esc(s.status || 'unknown')}: ${s.c}`).join(' · ');
    const steamEx1 = calcSteamUzs(1);
    const steamEx100 = calcSteamUzs(100);
    const promoListHtml = promos.map(p => {
      const stCls = p.expired ? 'exp' : (p.active ? 'on' : 'off');
      const stLbl = p.expired ? t('promo_status_exp') : (p.active ? t('promo_status_on') : t('promo_status_off'));
      return `<div class="promo-item">
        <div class="promo-item-top">
          <span class="promo-item-code">${esc(p.code)} <span style="color:#67e8f9">-${esc(p.discount_percent)}%</span></span>
          <span class="promo-status ${stCls}">${esc(stLbl)}</span>
        </div>
        <div style="font-size:11px;color:var(--muted);display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap">
          <span>${ICO.clock(11)} ${p.expired ? esc(t('promo_status_exp')) : `<span data-promo-exp="${esc(p.expires_at)}">${esc(formatCountdown(p.expires_at))}</span>`}</span>
          <span>${esc(p.used_count || 0)} / ${p.max_uses > 0 ? esc(p.max_uses) : '∞'}</span>
        </div>
        <div class="promo-actions">
          <button type="button" class="admin-btn admin-btn-secondary" data-ptoggle="${esc(p.code)}">${p.active ? t('promo_status_off') : t('promo_status_on')}</button>
          <button type="button" class="admin-btn admin-btn-secondary" style="color:var(--bad)" data-pdel="${esc(p.code)}">${esc(t('promo_remove'))}</button>
        </div>
      </div>`;
    }).join('') || `<div class="empty" style="padding:14px">${esc(t('promo_empty'))}</div>`;

    v.innerHTML = `
      <div class="admin-hero" style="display:flex;align-items:center;gap:12px">
        <span class="ico-box" style="width:44px;height:44px">${ICO.shield(22)}</span>
        <div>
          <h2>${esc(t('admin_title'))}</h2>
          <p>${esc(t('admin_sub'))}</p>
        </div>
      </div>
      <div class="stat-grid">
        <div class="stat-card"><div class="stat-label" style="display:flex;align-items:center;gap:5px">${ICO.users(13)}${esc(t('stat_users'))}</div><div class="stat-value">${stats.users}</div></div>
        <div class="stat-card"><div class="stat-label" style="display:flex;align-items:center;gap:5px">${ICO.receipt(13)}${esc(t('stat_orders'))}</div><div class="stat-value">${stats.orders}</div></div>
        <div class="stat-card"><div class="stat-label" style="display:flex;align-items:center;gap:5px">${ICO.dollar(13)}${esc(t('stat_revenue'))}</div><div class="stat-value">${money(stats.revenue_usd)}</div></div>
        <div class="stat-card"><div class="stat-label" style="display:flex;align-items:center;gap:5px">${ICO.chart(13)}${esc(t('stat_status'))}</div><div class="stat-sub">${byStatus || '—'}</div></div>
      </div>
      <div class="admin-card">
        <div class="admin-card-head"><div class="admin-card-title" style="display:flex;align-items:center;gap:7px"><span class="ico-inline">${ICO.gift(16)}</span>${esc(t('admin_promos'))}</div><span class="admin-badge">${promos.length}</span></div>
        <div class="field"><label>${esc(t('promo_code_label'))}</label><input class="admin-input" id="pr-code" placeholder="ZENVORIA10" style="text-transform:uppercase" /></div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px">
          <div class="field"><label>${esc(t('promo_disc_label'))}</label><input class="admin-input" id="pr-disc" type="number" min="1" max="90" value="10" /></div>
          <div class="field"><label>${esc(t('promo_max_label'))}</label><input class="admin-input" id="pr-max" type="number" min="0" value="0" /></div>
        </div>
        <div class="field">
          <label>${esc(t('promo_dur_label'))}</label>
          <div class="promo-preset-row" id="pr-presets">
            <button type="button" class="promo-preset" data-min="15">15 daq</button>
            <button type="button" class="promo-preset active" data-min="60">1 soat</button>
            <button type="button" class="promo-preset" data-min="360">6 soat</button>
            <button type="button" class="promo-preset" data-min="1440">1 kun</button>
            <button type="button" class="promo-preset" data-min="4320">3 kun</button>
            <button type="button" class="promo-preset" data-min="10080">7 kun</button>
          </div>
          <input class="admin-input" id="pr-mins" type="number" min="1" value="60" placeholder="Daqiqa" />
        </div>
        <button class="admin-btn admin-btn-primary" id="pr-create-btn" style="width:100%;margin-bottom:12px">${esc(t('promo_create'))}</button>
        <div class="admin-list" id="pr-list">${promoListHtml}</div>
      </div>
      <div class="admin-card">
        <div class="admin-card-head"><div class="admin-card-title" style="display:flex;align-items:center;gap:7px"><span class="ico-inline">${ICO.dollar(16)}</span>${esc(t('admin_pricing'))}</div><span class="admin-badge">Steam</span></div>
        <div class="field"><label>1$ kursi (so'm)</label><input class="admin-input" id="cfg-rate" type="number" min="1000" value="${esc(state.pricing.usd_rate)}" /></div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px">
          <div class="field"><label>Steam foyda (%)</label><input class="admin-input" id="cfg-pct" type="number" step="0.5" min="0" max="100" value="${esc(state.pricing.steam_markup_percent)}" /></div>
          <div class="field"><label>Minimal foyda (so'm)</label><input class="admin-input" id="cfg-min" type="number" min="0" value="${esc(state.pricing.steam_min_profit_uzs)}" /></div>
        </div>
        <div id="cfg-preview" style="font-size:11.5px;color:#cbd5f5;margin-bottom:10px">$1 → ${esc(fmtUzs(steamEx1))} · $100 → ${esc(fmtUzs(steamEx100))}</div>
        <button class="admin-btn admin-btn-primary" id="cfg-save-btn" style="width:100%">${esc(t('save_settings'))}</button>
      </div>
      <div class="admin-card">
        <div class="admin-card-head"><div class="admin-card-title" style="display:flex;align-items:center;gap:7px"><span class="ico-inline">${ICO.wallet(16)}</span>${esc(t('admin_topup'))}</div><span class="admin-badge">${esc(t('by_tg_id'))}</span></div>
        <div class="field"><label>Telegram ID</label><input class="admin-input" id="bal-tid" type="number" placeholder="5494002744" /></div>
        <div class="field"><label>${esc(t('amount_usd'))}</label><input class="admin-input" id="bal-amt" type="number" step="0.01" placeholder="10" /></div>
        <button class="admin-btn admin-btn-primary" id="bal-btn" style="width:100%">${esc(t('add_balance'))}</button>
      </div>
      <div class="admin-card">
        <div class="admin-card-head"><div class="admin-card-title" style="display:flex;align-items:center;gap:7px"><span class="ico-inline">${ICO.tag(16)}</span>${esc(t('admin_prices'))}</div><span class="admin-badge">${esc(t('editable'))}</span></div>
        <div id="prod-list" class="admin-list"></div>
      </div>
      <div class="admin-card">
        <div class="admin-card-head"><div class="admin-card-title" style="display:flex;align-items:center;gap:7px"><span class="ico-inline">${ICO.users(16)}</span>${esc(t('recent_users'))}</div></div>
        <div class="admin-list">
          ${(users || []).slice(0, 15).map(u => `<div class="admin-item"><span>#${esc(u.telegram_id)} ${esc(u.first_name || '')}</span><span class="meta">@${esc(u.username || '-')}</span></div>`).join('') || `<div class="empty">${esc(t('no_users'))}</div>`}
        </div>
      </div>
      <div class="admin-card">
        <div class="admin-card-head"><div class="admin-card-title" style="display:flex;align-items:center;gap:7px"><span class="ico-inline">${ICO.receipt(16)}</span>${esc(t('recent_orders'))}</div></div>
        ${(orders || []).slice(0, 20).map(orderCard).join('') || `<div class="empty"><p>${esc(t('no_orders_short'))}</p></div>`}
      </div>
    `;

    // Promo presets & create/toggle/delete handlers
    v.querySelectorAll('#pr-presets .promo-preset').forEach(btn => {
      btn.addEventListener('click', () => {
        v.querySelectorAll('#pr-presets .promo-preset').forEach(x => x.classList.remove('active'));
        btn.classList.add('active');
        const minIn = v.querySelector('#pr-mins');
        if (minIn) minIn.value = btn.dataset.min;
      });
    });
    v.querySelector('#pr-create-btn')?.addEventListener('click', async () => {
      const code = v.querySelector('#pr-code')?.value.trim();
      const discount_percent = Number(v.querySelector('#pr-disc')?.value);
      const duration_minutes = Number(v.querySelector('#pr-mins')?.value);
      const max_uses = Number(v.querySelector('#pr-max')?.value) || 0;
      const btn = v.querySelector('#pr-create-btn');
      btn.disabled = true;
      try {
        await api('/admin/promos', { method: 'POST', body: JSON.stringify({ code, discount_percent, duration_minutes, max_uses }) });
        toast(t('promo_created'));
        renderAdmin(v);
      } catch (e) { toast(e.message); }
      finally { btn.disabled = false; }
    });
    v.querySelectorAll('[data-ptoggle]').forEach(btn => {
      btn.addEventListener('click', async () => {
        try {
          await api('/admin/promos/' + encodeURIComponent(btn.dataset.ptoggle) + '/toggle', { method: 'POST' });
          renderAdmin(v);
        } catch (e) { toast(e.message); }
      });
    });
    v.querySelectorAll('[data-pdel]').forEach(btn => {
      btn.addEventListener('click', async () => {
        try {
          await api('/admin/promos/' + encodeURIComponent(btn.dataset.pdel), { method: 'DELETE' });
          toast(t('promo_deleted'));
          renderAdmin(v);
        } catch (e) { toast(e.message); }
      });
    });

    // Steam & currency live preview + save
    const updateCfgPreview = () => {
      const r = Number(v.querySelector('#cfg-rate')?.value) || getRate();
      const pct = Number(v.querySelector('#cfg-pct')?.value ?? 4);
      const minP = Number(v.querySelector('#cfg-min')?.value ?? 3000);
      const calc = (u) => {
        const b = u * r;
        return Math.round(b + Math.max(minP, Math.round(b * (pct / 100))));
      };
      const prev = v.querySelector('#cfg-preview');
      if (prev) prev.textContent = `$1 → ${fmtUzs(calc(1))} · $100 → ${fmtUzs(calc(100))}`;
    };
    ['#cfg-rate', '#cfg-pct', '#cfg-min'].forEach(sel => v.querySelector(sel)?.addEventListener('input', updateCfgPreview));
    v.querySelector('#cfg-save-btn')?.addEventListener('click', async () => {
      const btn = v.querySelector('#cfg-save-btn');
      btn.disabled = true;
      try {
        const res = await api('/admin/pricing', {
          method: 'POST',
          body: JSON.stringify({
            usd_rate: Number(v.querySelector('#cfg-rate')?.value),
            steam_markup_percent: Number(v.querySelector('#cfg-pct')?.value),
            steam_min_profit_uzs: Number(v.querySelector('#cfg-min')?.value),
          }),
        });
        if (res?.pricing) state.pricing = res.pricing;
        toast(t('pricing_saved'));
        updateCfgPreview();
      } catch (e) { toast(e.message); }
      finally { btn.disabled = false; }
    });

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
    v.innerHTML = `<div class="empty"><div class="empty-icon warn">${ICO.alert(24)}</div><p>${esc(e.message)}</p></div>`;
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
      <div class="topup-method-icon">${ICO.card(22)}</div>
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
      <div class="section-title" style="margin-bottom:8px"><span class="ico-inline">${ICO.globe(17)}</span>${esc(t('language'))}</div>
      <div class="profile-lang-row">
        <button type="button" class="lang-btn ${state.lang === 'uz' ? 'active' : ''}" data-lang="uz">UZ · O'zbek</button>
        <button type="button" class="lang-btn ${state.lang === 'ru' ? 'active' : ''}" data-lang="ru">RU · Русский</button>
        <button type="button" class="lang-btn ${state.lang === 'en' ? 'active' : ''}" data-lang="en">EN · English</button>
      </div>
    </div>
    <div class="section">
      <div class="profile-links">
        <button type="button" class="profile-link-row profile-link-btn" onclick="openPromoModal()">
          <div class="profile-link-left">
            <div class="profile-link-icon ico-box pink">${ICO.gift(18)}</div>
            <div>
              <div class="profile-link-title">${esc(t('promo_title'))}</div>
              <div class="profile-link-sub">${getActivePromo() ? `${esc(getActivePromo().code)} (-${esc(getActivePromo().discount_percent)}%)` : esc(t('act_promo_s'))}</div>
            </div>
          </div>
          <span class="profile-link-arrow">›</span>
        </button>
        <button type="button" class="profile-link-row profile-link-btn" onclick="openOnlineChat()">
          <div class="profile-link-left">
            <div class="profile-link-icon ico-box good">${ICO.chat(18)}</div>
            <div>
              <div class="profile-link-title">${esc(t('online_chat'))}</div>
              <div class="profile-link-sub">${esc(t('online_chat_sub'))}</div>
            </div>
          </div>
          <span class="profile-link-arrow">›</span>
        </button>
        <a href="https://zenvoria.uz" target="_blank" rel="noopener noreferrer" class="profile-link-row" id="profile-website-link">
          <div class="profile-link-left">
            <div class="profile-link-icon ico-box cyan">${ICO.globe(18)}</div>
            <div>
              <div class="profile-link-title">${esc(t('our_website'))}</div>
              <div class="profile-link-sub">zenvoria.uz</div>
            </div>
          </div>
          <span class="profile-link-arrow">›</span>
        </a>
        <a href="https://t.me/Aziz_Ravshanoff" target="_blank" rel="noopener noreferrer" class="profile-link-row" id="profile-operator-link">
          <div class="profile-link-left">
            <div class="profile-link-icon ico-box">${ICO.send(17)}</div>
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
      <div class="section-title" style="margin-bottom:10px"><span class="ico-inline">${ICO.info(17)}</span>${esc(t('about_title'))}</div>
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
    listEl.innerHTML = `<div class="chat-empty"><div class="empty-icon">${ICO.chat(24)}</div><div>${esc(t('chat_empty'))}</div></div>`;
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
      <div class="chat-title-wrap" style="display:flex;align-items:center;gap:10px">
        <span class="ico-box good">${ICO.chat(18)}</span>
        <div>
          <div class="chat-title">${esc(t('chat_title'))}</div>
          <div class="chat-sub">${esc(t('chat_sub'))}</div>
        </div>
      </div>
      <button type="button" class="chat-refresh-btn" id="chat-refresh-btn" aria-label="${esc(t('chat_refresh'))}" title="${esc(t('chat_refresh'))}">${ICO.refresh(16)}</button>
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
        listEl.innerHTML = `<div class="chat-empty"><div class="empty-icon warn">${ICO.alert(22)}</div><div>${esc(e.message)}</div></div>`;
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
  const nameEl = document.getElementById('topbar-name');
  const av = document.getElementById('user-avatar');
  if (u) {
    state.user = u;
    if (av) {
      if (u.photo_url) av.innerHTML = `<img src="${esc(u.photo_url)}" alt="">`;
      else av.textContent = (u.first_name || 'U')[0];
    }
    if (nameEl) nameEl.textContent = u.username || u.first_name || 'Zenvoria';
  } else {
    state.user = { id: 1, first_name: 'Dev', username: 'dev' };
    if (av) av.textContent = 'D';
    if (nameEl) nameEl.textContent = 'Dev';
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
    if (chip) chip.textContent = money(b.balance_usd);
    const homeBal = document.getElementById('home-balance');
    if (homeBal) homeBal.textContent = money(b.balance_usd);
  } catch {}
}

async function loadOrdersBadge() {
  try {
    const rows = await api('/orders');
    const badge = document.getElementById('orders-badge');
    if (!badge) return;
    const count = Array.isArray(rows) ? rows.length : 0;
    if (count > 0) {
      badge.textContent = count > 99 ? '99+' : String(count);
      badge.hidden = false;
    } else {
      badge.hidden = true;
    }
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

// ---------- Silky Layered Snowfall ----------
function initSnow() {
  const layer = document.getElementById('snow-layer');
  const toggleBtn = document.getElementById('snow-toggle');
  if (!layer) return;

  const count = 115;
  const frag = document.createDocumentFragment();
  for (let i = 0; i < count; i++) {
    const el = document.createElement('span');
    const mode = (i % 5 === 0) ? 'flake' : (i % 2 === 0 ? 'dot' : 'dot-soft');
    const lane = (i / count) * 100;
    const jitter = (Math.random() - 0.5) * 6;
    const left = Math.max(0, Math.min(99.5, lane + jitter));
    const duration = mode === 'dot-soft' ? (8 + Math.random() * 6) : (mode === 'dot' ? (6.5 + Math.random() * 5.5) : (8.5 + Math.random() * 6));
    const delay = -Math.random() * duration;
    const sway = (Math.random() > 0.5 ? 1 : -1) * (12 + Math.random() * 24);

    el.style.left = `${left.toFixed(2)}%`;
    el.style.animationDuration = `${duration.toFixed(2)}s`;
    el.style.animationDelay = `${delay.toFixed(2)}s`;
    el.style.setProperty('--sway', `${sway.toFixed(1)}px`);

    if (mode === 'flake') {
      const size = 10 + Math.random() * 8;
      el.className = 'snowflake';
      el.style.width = `${size.toFixed(1)}px`;
      el.style.height = `${size.toFixed(1)}px`;
      el.style.opacity = (0.62 + Math.random() * 0.30).toFixed(2);
      el.innerHTML = ICO.flake(Math.round(size));
    } else if (mode === 'dot') {
      const size = 3.5 + Math.random() * 3.8;
      el.className = 'snowflake dot';
      el.style.width = `${size.toFixed(1)}px`;
      el.style.height = `${size.toFixed(1)}px`;
      el.style.opacity = (0.58 + Math.random() * 0.34).toFixed(2);
    } else {
      const size = 2.4 + Math.random() * 2.4;
      el.className = 'snowflake dot-soft';
      el.style.width = `${size.toFixed(1)}px`;
      el.style.height = `${size.toFixed(1)}px`;
      el.style.opacity = (0.42 + Math.random() * 0.32).toFixed(2);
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

// ---------- Launch Splash ("Zenvoria Poisk") ----------
function hideSplash() {
  const sp = document.getElementById('splash');
  if (!sp || sp.classList.contains('hide')) return;
  const txt = document.getElementById('splash-text');
  if (txt) txt.textContent = t('splash_ready');
  setTimeout(() => {
    sp.classList.add('hide');
    setTimeout(() => sp.remove(), 520);
  }, 180);
}

async function bootApp() {
  const startedAt = Date.now();
  const txt = document.getElementById('splash-text');
  if (txt) txt.textContent = t('splash_searching');

  const safetyTimer = setTimeout(hideSplash, 2600);
  initUser();
  applyStaticLang();
  initSnow();

  const tasks = [
    loadConfig(),
    loadSavedPromo(),
    checkAdmin(),
    loadWallet(),
    loadOrdersBadge(),
    syncLangFromServer(),
    (async () => {
      try {
        if (txt) setTimeout(() => { if (txt && !document.getElementById('splash')?.classList.contains('hide')) txt.textContent = t('splash_loading'); }, 450);
        state.catalog = await api('/catalog');
      } catch {}
    })(),
  ];

  await Promise.allSettled(tasks);
  startPromoTicker();
  render();

  const elapsed = Date.now() - startedAt;
  const minDelay = 1150;
  clearTimeout(safetyTimer);
  setTimeout(hideSplash, Math.max(0, minDelay - elapsed));
}

bootApp();

// expose for inline handlers
window.setRoute = setRoute;
window.closeModal = closeModal;
window.openBrand = openBrand;
window.openTopup = openTopup;
window.openOnlineChat = openOnlineChat;
window.openPromoModal = openPromoModal;
window.openLeaderboardModal = openLeaderboardModal;
window.openReviewModal = openReviewModal;
window.setLanguage = setLanguage;