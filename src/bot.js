require('dotenv').config();
const fs = require('fs');
const path = require('path');
const { Telegraf, Markup } = require('telegraf');
const db = require('./db');
const { t, langKeyboard, normalizeLang } = require('./i18n');
const { verifyTelegramRecipient } = require('./telegramCheck');
const { attachAdminHandlers } = require('./adminBot');
const {
  UZS_RATE,
  fmtUzs,
  fmtUsd,
  registerUserBot,
  notifyAdminsNewReceipt,
  notifyAdminsTopupRequest,
} = require('./notify');

const TOKEN = String(process.env.TELEGRAM_BOT_TOKEN || '').trim();
const ADMIN_TOKEN = String(process.env.ADMIN_BOT_TOKEN || '').trim();
const PUBLIC_URL = (process.env.PUBLIC_URL || '').replace(/\/$/, '');
const MAX_RECEIPT_BYTES = 5 * 1024 * 1024;
const USERNAME_RE = /^[A-Za-z][A-Za-z0-9_]{4,31}$/;
const TOPUP_PRESETS_UZS = [25000, 50000, 100000, 250000];
const topupSessions = new Map();
const reviewSessions = new Map();

function getAdminContactUrl() {
  const clean = String(process.env.ADMIN_USERNAME || '').trim().replace(/^@+/, '');
  return USERNAME_RE.test(clean) ? `https://t.me/${clean}` : '';
}

function topupMethodKeyboard(lang) {
  return Markup.inlineKeyboard([
    [Markup.button.callback(t(lang, 'topup_btn_card'), 'topup_card')],
    [Markup.button.callback(t(lang, 'topup_btn_admin'), 'topup_admin')],
  ]);
}

function topupAdminKeyboard(lang) {
  const rows = [
    [
      Markup.button.callback(`${fmtUzs(TOPUP_PRESETS_UZS[0])} so'm`, `topup_amt:${TOPUP_PRESETS_UZS[0]}`),
      Markup.button.callback(`${fmtUzs(TOPUP_PRESETS_UZS[1])} so'm`, `topup_amt:${TOPUP_PRESETS_UZS[1]}`),
    ],
    [
      Markup.button.callback(`${fmtUzs(TOPUP_PRESETS_UZS[2])} so'm`, `topup_amt:${TOPUP_PRESETS_UZS[2]}`),
      Markup.button.callback(`${fmtUzs(TOPUP_PRESETS_UZS[3])} so'm`, `topup_amt:${TOPUP_PRESETS_UZS[3]}`),
    ],
    [Markup.button.callback(t(lang, 'topup_btn_custom_amt'), 'topup_admin_custom')],
  ];
  const adminUrl = getAdminContactUrl();
  if (adminUrl) {
    rows.push([Markup.button.url(t(lang, 'topup_btn_contact_admin'), adminUrl)]);
  }
  rows.push([Markup.button.callback(t(lang, 'topup_btn_back'), 'u_topup')]);
  return Markup.inlineKeyboard(rows);
}

function parseTopupAmountUzs(raw) {
  const cleaned = String(raw || '').replace(/[\s,._]/g, '');
  const m = cleaned.match(/(\d{3,10})/);
  if (!m) return 0;
  const val = Number(m[1]);
  return Number.isFinite(val) && val >= 1000 ? val : 0;
}

function miniAppButton(lang) {
  if (!PUBLIC_URL || PUBLIC_URL.indexOf('https://') !== 0) {
    return Markup.button.callback(t(lang, 'open_app_btn'), 'open_app');
  }
  return Markup.button.webApp(t(lang, 'open_app_btn'), PUBLIC_URL);
}

function userMainKeyboard(lang) {
  return Markup.inlineKeyboard([
    [miniAppButton(lang)],
    [
      Markup.button.callback(t(lang, 'btn_balance'), 'u_balance'),
      Markup.button.callback(t(lang, 'btn_topup'), 'u_topup'),
    ],
    [
      Markup.button.callback(t(lang, 'btn_orders'), 'u_orders'),
      Markup.button.callback(t(lang, 'btn_check'), 'u_check'),
    ],
    [Markup.button.callback(t(lang, 'btn_lang'), 'u_lang')],
  ]);
}

function parseAmountFromCaption(caption) {
  if (!caption) return 0;
  const cleaned = String(caption).replace(/[\s,._]/g, '');
  const m = cleaned.match(/(\d{3,10})/);
  if (!m) return 0;
  const val = Number(m[1]);
  return Number.isFinite(val) && val > 0 ? val : 0;
}

function buildUserBot() {
  if (!TOKEN) {
    console.warn('[AI Studio] TELEGRAM_BOT_TOKEN not set — Telegram bot polling disabled.');
    const stub = {
      enabled: false,
      telegram: {
        setChatMenuButton: async () => {},
        sendPhoto: async () => { throw new Error('Telegram bot not configured'); },
        sendMessage: async () => { throw new Error('Telegram bot not configured'); },
      },
      launch: async () => {},
      stop: () => {},
    };
    registerUserBot(stub);
    return stub;
  }

  const bot = new Telegraf(TOKEN);
  bot.enabled = true;
  registerUserBot(bot);

  const getLang = (ctx) => db.getUserLang(ctx.from?.id);

  const sendWelcome = async (ctx) => {
    db.upsertUser({
      id: ctx.from.id,
      username: ctx.from.username,
      first_name: ctx.from.first_name,
      last_name: ctx.from.last_name,
    });
    const lang = getLang(ctx);
    await ctx.reply(
      t(lang, 'welcome', { name: ctx.from.first_name || 'friend' }),
      userMainKeyboard(lang)
    );
  };

  bot.start(async (ctx) => {
    if (!db.isMongoConnected() && process.env.MONGODB_URI) {
      await db.initMongo();
    }
    db.upsertUser({
      id: ctx.from.id,
      username: ctx.from.username,
      first_name: ctx.from.first_name,
      last_name: ctx.from.last_name,
    });
    await db.flushWrites();
    const lang = getLang(ctx);
    await ctx.reply(t(lang, 'choose_lang'), {
      reply_markup: { inline_keyboard: langKeyboard('set_lang') },
    });
  });

  // ---- Language Selection (UZ / RU / EN) ----
  bot.command('lang', async (ctx) => {
    await ctx.reply(t(getLang(ctx), 'choose_lang'), {
      reply_markup: { inline_keyboard: langKeyboard('set_lang') },
    });
  });

  bot.action('u_lang', async (ctx) => {
    await ctx.answerCbQuery();
    await ctx.reply(t(getLang(ctx), 'choose_lang'), {
      reply_markup: { inline_keyboard: langKeyboard('set_lang') },
    });
  });

  bot.action(/^set_lang:(uz|ru|en)$/, async (ctx) => {
    const lang = normalizeLang(ctx.match[1]);
    if (!db.isMongoConnected() && process.env.MONGODB_URI) {
      await db.initMongo();
    }
    db.upsertUser({
      id: ctx.from.id,
      username: ctx.from.username,
      first_name: ctx.from.first_name,
      last_name: ctx.from.last_name,
      lang,
    });
    db.setUserLang(ctx.from.id, lang);
    await db.flushWrites();
    await ctx.answerCbQuery();
    await ctx.reply(t(lang, 'lang_saved'));
    await sendWelcome(ctx);
  });

  bot.command('app', async (ctx) => {
    const lang = getLang(ctx);
    await ctx.reply(t(lang, 'open_app_msg'), Markup.inlineKeyboard([[miniAppButton(lang)]]));
  });

  // ---- Wallet & Top-up ----
  const showBalance = async (ctx) => {
    const lang = getLang(ctx);
    const balUsd = db.getUserBalance(ctx.from.id);
    await ctx.reply(
      t(lang, 'wallet_balance', {
        uzs: fmtUzs(balUsd * UZS_RATE),
        usd: fmtUsd(balUsd),
      })
    );
  };
  bot.command('balance', showBalance);
  bot.action('u_balance', async (ctx) => {
    await ctx.answerCbQuery();
    await showBalance(ctx);
  });

  const showTopup = async (ctx) => {
    const lang = getLang(ctx);
    topupSessions.delete(ctx.from.id);
    await ctx.reply(t(lang, 'topup_choose'), topupMethodKeyboard(lang));
  };
  bot.command('topup', showTopup);
  bot.command('hisobni', showTopup);
  bot.command('hisobni_toldirish', showTopup);
  bot.hears(/^\/hisobni\s*to['’]?ldirish/i, showTopup);
  bot.action('u_topup', async (ctx) => {
    await ctx.answerCbQuery();
    await showTopup(ctx);
  });

  bot.action('topup_card', async (ctx) => {
    await ctx.answerCbQuery();
    const lang = getLang(ctx);
    topupSessions.delete(ctx.from.id);
    await ctx.reply(t(lang, 'topup_info'), Markup.inlineKeyboard([
      [Markup.button.callback(t(lang, 'topup_btn_admin'), 'topup_admin')],
      [Markup.button.callback(t(lang, 'topup_btn_back'), 'u_topup')],
    ]));
  });

  bot.action('topup_admin', async (ctx) => {
    await ctx.answerCbQuery();
    const lang = getLang(ctx);
    topupSessions.delete(ctx.from.id);
    await ctx.reply(
      t(lang, 'topup_admin_info', { user_id: ctx.from.id }),
      topupAdminKeyboard(lang)
    );
  });

  bot.action('topup_admin_custom', async (ctx) => {
    await ctx.answerCbQuery();
    const lang = getLang(ctx);
    topupSessions.set(ctx.from.id, { mode: 'admin_topup_amount' });
    await ctx.reply(t(lang, 'topup_admin_enter_amount'));
  });

  const submitAdminTopupRequest = async (ctx, amountUzs) => {
    const lang = getLang(ctx);
    const amountUsd = Number((amountUzs / UZS_RATE).toFixed(4));
    db.upsertUser({
      id: ctx.from.id,
      username: ctx.from.username,
      first_name: ctx.from.first_name,
      last_name: ctx.from.last_name,
    });
    const receipt = db.saveTopupReceipt({
      telegram_user_id: ctx.from.id,
      user_name: `${ctx.from.first_name || ''} ${ctx.from.last_name || ''}`.trim() || ctx.from.username || 'User',
      amount_uzs: amountUzs,
      amount_usd: amountUsd,
      file_path: null,
      file_id: null,
    });
    await notifyAdminsTopupRequest({
      receipt,
      username: ctx.from.username,
    });
    const adminUrl = getAdminContactUrl();
    const buttons = adminUrl
      ? Markup.inlineKeyboard([[Markup.button.url(t(lang, 'topup_btn_contact_admin'), adminUrl)]])
      : undefined;
    await ctx.reply(
      t(lang, 'topup_admin_req_sent', {
        id: receipt.id,
        uzs: fmtUzs(amountUzs),
        usd: fmtUsd(amountUsd),
        user_id: ctx.from.id,
      }),
      buttons
    );
  };

  bot.action(/^topup_amt:(\d+)$/, async (ctx) => {
    await ctx.answerCbQuery();
    topupSessions.delete(ctx.from.id);
    const amountUzs = Number(ctx.match[1]);
    if (!Number.isFinite(amountUzs) || amountUzs < 1000) return;
    await submitAdminTopupRequest(ctx, amountUzs);
  });

  // ---- Customer Reviews (ONLY after a delivered/completed donate) ----
  const startReviewFlow = async (ctx, orderId = null) => {
    if (!db.isMongoConnected() && process.env.MONGODB_URI) {
      await db.initMongo();
    }
    const check = db.canUserReview(ctx.from.id, orderId);
    const lang = getLang(ctx);
    if (!check.ok) {
      const msg = lang === 'ru'
        ? (check.reason === 'already_reviewed' ? 'Вы уже оставили отзыв для этого заказа.' : 'Чтобы оставить отзыв, сначала должен успешно завершиться хотя бы один донат.')
        : lang === 'en'
        ? (check.reason === 'already_reviewed' ? 'You have already reviewed this order.' : 'You can leave a review only after at least one top-up is delivered.')
        : check.error;
      return ctx.reply(msg);
    }
    topupSessions.delete(ctx.from.id);
    reviewSessions.set(ctx.from.id, { orderId: check.order_id });
    const prompt = lang === 'ru'
      ? '⭐️ Напишите ваш отзыв о сервисе (например: Быстро и надёжно!).\nДля отмены: /cancel'
      : lang === 'en'
      ? '⭐️ Please write your review (e.g. Fast and smooth!).\nCancel: /cancel'
      : "⭐️ Xizmatimiz haqida izohingizni yozib yuboring (masalan: Zo'r, tez tushdi!).\nBekor qilish: /cancel";
    await ctx.reply(prompt);
  };

  bot.action(/^leave_review(?::(.+))?$/, async (ctx) => {
    await ctx.answerCbQuery();
    const oid = ctx.match[1] || null;
    await startReviewFlow(ctx, oid);
  });

  bot.command('izoh', async (ctx) => {
    await startReviewFlow(ctx, null);
  });
  bot.command('review', async (ctx) => {
    await startReviewFlow(ctx, null);
  });

  bot.command('cancel', async (ctx, next) => {
    if (topupSessions.has(ctx.from.id) || reviewSessions.has(ctx.from.id)) {
      topupSessions.delete(ctx.from.id);
      reviewSessions.delete(ctx.from.id);
      return ctx.reply(t(getLang(ctx), 'topup_admin_cancelled'));
    }
    return next();
  });

  bot.on('text', async (ctx, next) => {
    const txt = (ctx.message.text || '').trim();
    if (txt.startsWith('/')) return next();

    const rSession = reviewSessions.get(ctx.from?.id);
    if (rSession) {
      const lang = getLang(ctx);
      if (txt.length < 2) {
        return ctx.reply(
          lang === 'ru' ? 'Напишите минимум 2 символа.' : lang === 'en' ? 'Please write at least 2 characters.' : 'Izoh kamida 2 ta belgi bo\'lsin.'
        );
      }
      if (!db.isMongoConnected() && process.env.MONGODB_URI) {
        await db.initMongo();
      }
      const recheck = db.canUserReview(ctx.from.id, rSession.orderId);
      if (!recheck.ok) {
        reviewSessions.delete(ctx.from.id);
        return ctx.reply(recheck.error);
      }
      const userName = `${ctx.from.first_name || ''} ${ctx.from.last_name || ''}`.trim() || ctx.from.username || 'Mijoz';
      db.upsertUser({
        id: ctx.from.id,
        username: ctx.from.username,
        first_name: ctx.from.first_name,
        last_name: ctx.from.last_name,
      });
      db.saveReview({
        telegram_user_id: ctx.from.id,
        user_name: userName,
        username: ctx.from.username || null,
        rating: 5,
        text: txt.slice(0, 500),
        order_id: recheck.order_id,
        source: 'bot',
      });
      await db.flushWrites();
      reviewSessions.delete(ctx.from.id);
      const thanks = lang === 'ru'
        ? '✅ Спасибо! Ваш отзыв опубликован в разделе «Отзывы клиентов».'
        : lang === 'en'
        ? '✅ Thank you! Your review is now live in the Customer Reviews section.'
        : "✅ Rahmat! Izohingiz Mini ilovadagi «Mijozlar fikri» bo'limida ko'rinadi.";
      return ctx.reply(thanks, Markup.inlineKeyboard([[miniAppButton(lang)]]));
    }

    const session = topupSessions.get(ctx.from?.id);
    if (!session || session.mode !== 'admin_topup_amount') return next();
    const amountUzs = parseTopupAmountUzs(txt);
    if (!amountUzs) {
      return ctx.reply(t(getLang(ctx), 'topup_admin_invalid_amount'));
    }
    topupSessions.delete(ctx.from.id);
    await submitAdminTopupRequest(ctx, amountUzs);
  });

  // ---- User Orders ----
  const showUserOrders = async (ctx) => {
    const lang = getLang(ctx);
    const rows = db.getOrdersByUser(ctx.from.id, 15);
    if (!rows.length) return ctx.reply(t(lang, 'no_orders'));
    const lines = [
      t(lang, 'orders_header'),
      ...rows.map((r) => `#${r.id} ${r.sku_name || r.sku_id} — ${r.status} — ${fmtUzs(Number(r.price_usd) * UZS_RATE)} so'm`),
    ];
    await ctx.reply(lines.join('\n'));
  };
  bot.command('orders', showUserOrders);
  bot.action('u_orders', async (ctx) => {
    await ctx.answerCbQuery();
    await showUserOrders(ctx);
  });

  // ---- Real Telegram Premium / Stars Username Verification ----
  bot.command('check', async (ctx) => {
    const lang = getLang(ctx);
    const raw = (ctx.message.text || '').trim().split(/\s+/)[1];
    if (!raw) return ctx.reply(t(lang, 'check_usage'));
    const cleaned = raw.replace(/^@+/, '');
    await ctx.reply(t(lang, 'check_checking', { username: cleaned }));
    const res = await verifyTelegramRecipient('telegram-stars', cleaned);
    if (res.status === 'valid') {
      return ctx.reply(
        t(lang, 'check_valid', {
          username: res.username,
          name: res.name || res.username,
          extra: res.extra ? `\n${res.extra}` : '',
        })
      );
    }
    if (res.status === 'invalid') {
      return ctx.reply(t(lang, 'check_invalid', { username: res.username || cleaned }));
    }
    return ctx.reply(t(lang, 'check_error', { reason: res.reason || 'unknown' }));
  });

  bot.action('u_check', async (ctx) => {
    await ctx.answerCbQuery();
    await ctx.reply(t(getLang(ctx), 'check_usage'));
  });

  // ---- Direct Top-Up Receipt Upload (photo or image file) -> Forwarded to Admin Bot ----
  const handleReceiptMedia = async (ctx, media, ext = 'jpg') => {
    const lang = getLang(ctx);
    const amountUzs = parseAmountFromCaption(ctx.message.caption);
    if (!amountUzs) {
      return ctx.reply(t(lang, 'receipt_need_amount'));
    }
    if (!media) return;
    if (media.file_size && media.file_size > MAX_RECEIPT_BYTES) {
      return ctx.reply(t(lang, 'receipt_too_big'));
    }

    let photoBuffer = null;
    let filePath = null;
    try {
      const link = await ctx.telegram.getFileLink(media.file_id);
      const res = await fetch(link.href);
      if (res.ok) {
        const arrBuf = await res.arrayBuffer();
        if (arrBuf.byteLength > MAX_RECEIPT_BYTES) {
          return ctx.reply(t(lang, 'receipt_too_big'));
        }
        photoBuffer = Buffer.from(arrBuf);
        const uploadsDir = path.resolve(process.cwd(), 'uploads');
        fs.mkdirSync(uploadsDir, { recursive: true });
        const safeExt = ['jpg', 'png', 'webp', 'gif', 'heic', 'heif', 'bmp'].includes(ext) ? ext : 'jpg';
        const safeName = `receipt_${Number(ctx.from.id)}_${Date.now()}.${safeExt}`;
        const resolved = path.resolve(uploadsDir, safeName);
        if (resolved.startsWith(uploadsDir + path.sep)) {
          fs.writeFileSync(resolved, photoBuffer);
          filePath = resolved;
        }
      }
    } catch (e) {
      console.error('[bot] Failed downloading receipt image:', e.message);
    }

    const amountUsd = Number((amountUzs / UZS_RATE).toFixed(4));
    db.upsertUser({
      id: ctx.from.id,
      username: ctx.from.username,
      first_name: ctx.from.first_name,
      last_name: ctx.from.last_name,
    });
    const receipt = db.saveTopupReceipt({
      telegram_user_id: ctx.from.id,
      user_name: `${ctx.from.first_name || ''} ${ctx.from.last_name || ''}`.trim() || ctx.from.username || 'User',
      amount_uzs: amountUzs,
      amount_usd: amountUsd,
      file_path: filePath,
      file_id: media.file_id,
    });

    await notifyAdminsNewReceipt({
      receipt,
      photoBuffer,
      fileId: media.file_id,
    });

    await ctx.reply(
      t(lang, 'receipt_received', {
        id: receipt.id,
        uzs: fmtUzs(amountUzs),
        usd: fmtUsd(amountUsd),
      })
    );
  };

  bot.on('photo', async (ctx) => {
    const photos = ctx.message.photo || [];
    await handleReceiptMedia(ctx, photos[photos.length - 1], 'jpg');
  });

  bot.on('document', async (ctx, next) => {
    const doc = ctx.message.document;
    const mime = String(doc?.mime_type || '').toLowerCase();
    if (!mime.startsWith('image/') || mime === 'image/svg+xml') return next();
    const rawExt = mime.split('/')[1] || 'jpg';
    await handleReceiptMedia(ctx, doc, rawExt === 'jpeg' ? 'jpg' : rawExt);
  });

  bot.action('open_app', (ctx) => ctx.answerCbQuery(t(getLang(ctx), 'set_public_url')));

  // If no separate ADMIN_BOT_TOKEN is configured, attach admin handlers directly to this bot
  // (avoids 409 Conflict from launching two polling loops on the same token).
  if (!ADMIN_TOKEN || ADMIN_TOKEN === TOKEN) {
    attachAdminHandlers(bot, { isDedicated: false });
  }

  bot.catch((err, ctx) => {
    console.error('[bot] Error:', err);
    try {
      ctx.reply(t(getLang(ctx), 'error_generic'));
    } catch {}
  });

  return bot;
}

const bot = buildUserBot();

module.exports = bot;

if (require.main === module) {
  if (!bot.enabled) process.exit(0);
  (async () => {
    await db.initMongo();
    await bot.launch();
    console.log('User bot started (polling)');
  })().catch((e) => {
    console.error(e);
    process.exit(1);
  });
  const stopStandalone = async (sig) => {
    try { bot.stop(sig); } catch {}
    try { await db.closeMongo(); } catch {}
    process.exit(0);
  };
  process.once('SIGINT', () => stopStandalone('SIGINT'));
  process.once('SIGTERM', () => stopStandalone('SIGTERM'));
}