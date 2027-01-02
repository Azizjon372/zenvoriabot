require('dotenv').config();
const { Telegraf, Markup } = require('telegraf');
const fs = require('fs');
const path = require('path');
const db = require('./db');
const admin = require('./admin');
const yupay = require('./yupay');
const { t, langKeyboard, normalizeLang } = require('./i18n');
const { fmtUzs, fmtUsd, receiptKeyboard, notifyUser, getUserBot, registerAdminBot } = require('./notify');

// Per-admin interactive state: Map<adminId, { mode: 'price_search' | 'price_value', skuId?, skuKind?, skuName?, brandName? }>
const adminSessions = new Map();

const POPULAR_BRANDS = ['pubg-mobile', 'free-fire', 'mobile-legends', 'telegram-premium', 'telegram-stars', 'steam'];

function isAdminCtx(ctx) {
  return admin.isAdmin(ctx.from?.id);
}

function getLang(ctx) {
  return db.getUserLang(ctx.from?.id);
}

function adminMenuKeyboard(lang) {
  return Markup.inlineKeyboard([
    [
      Markup.button.callback(t(lang, 'admin_btn_balance'), 'adm_balance'),
      Markup.button.callback(t(lang, 'admin_btn_stats'), 'adm_stats'),
    ],
    [
      Markup.button.callback(t(lang, 'admin_btn_receipts'), 'adm_receipts'),
      Markup.button.callback(t(lang, 'admin_btn_prices'), 'adm_prices'),
    ],
    [
      Markup.button.callback(t(lang, 'admin_btn_orders'), 'adm_orders'),
      Markup.button.callback(t(lang, 'admin_btn_users'), 'adm_users'),
    ],
    [
      Markup.button.callback(t(lang, 'admin_btn_refresh'), 'adm_refresh'),
      Markup.button.callback(t(lang, 'admin_btn_broadcast'), 'adm_broadcast'),
    ],
    [
      Markup.button.callback(lang === 'ru' ? '🎁 Промокоды' : lang === 'en' ? '🎁 Promocodes' : '🎁 Promokodlar', 'adm_promos'),
      Markup.button.callback(t(lang, 'btn_lang'), 'adm_lang'),
    ],
  ]);
}

function formatPromoRemaining(expiresAt) {
  const expMs = new Date(expiresAt || 0).getTime();
  const sec = Math.max(0, Math.floor((expMs - Date.now()) / 1000));
  if (sec <= 0) return '00:00:00';
  const d = Math.floor(sec / 86400);
  const h = Math.floor((sec % 86400) / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = sec % 60;
  const pad = (x) => String(x).padStart(2, '0');
  return d > 0 ? `${d}k ${pad(h)}:${pad(m)}:${pad(s)}` : `${pad(h)}:${pad(m)}:${pad(s)}`;
}

async function showPromosHome(ctx) {
  if (db.isMongoConnected()) await db.syncFromMongo({ force: true });
  const lang = getLang(ctx);
  const promos = db.getAllPromos();
  const lines = [
    lang === 'ru' ? '🎁 Промокоды' : lang === 'en' ? '🎁 Promocodes' : '🎁 Promokodlar bo\'limi',
    '',
  ];
  if (!promos.length) {
    lines.push(
      lang === 'ru' ? 'Пока нет промокодов.' : lang === 'en' ? 'No promocodes yet.' : "Hozircha promokodlar yo'q."
    );
  } else {
    for (const p of promos.slice(0, 12)) {
      const status = p.expired ? '⌛ Muddati tugagan' : (p.active ? '🟢 Faol' : '⏸ To\'xtatilgan');
      const rem = p.expired ? '' : ` • ⏱ ${formatPromoRemaining(p.expires_at)}`;
      const lim = p.max_uses > 0 ? `${p.used_count}/${p.max_uses}` : `${p.used_count}/∞`;
      lines.push(`• ${p.code} (-${p.discount_percent}%) — ${status}${rem} • ${lim}`);
    }
  }
  lines.push(
    '',
    lang === 'ru'
      ? 'Быстрая команда: /promocode КОД % МИНУТЫ [ЛИМИТ]\nПример: /promocode VIP15 15 60 50'
      : lang === 'en'
      ? 'Quick command: /promocode CODE % MINUTES [MAX_USES]\nExample: /promocode VIP15 15 60 50'
      : "Tezkor buyruq: /promocode KOD % DAQIQA [LIMIT]\nMasalan: /promocode VIP15 15 60 50"
  );

  const kb = [
    [Markup.button.callback(lang === 'ru' ? '➕ Новый промокод' : lang === 'en' ? '➕ New promo' : '➕ Yangi promokod', 'promo_new')],
  ];
  for (const p of promos.slice(0, 8)) {
    kb.push([
      Markup.button.callback(`${p.active ? '⏸' : '▶️'} ${p.code} (-${p.discount_percent}%)`, `promo_tog:${p.code}`),
      Markup.button.callback('🗑', `promo_del:${p.code}`),
    ]);
  }
  kb.push([Markup.button.callback(t(lang, 'admin_btn_back'), 'adm_home')]);
  await ctx.reply(lines.join('\n'), Markup.inlineKeyboard(kb));
}

function promoDurationKeyboard() {
  return Markup.inlineKeyboard([
    [
      Markup.button.callback('15 daq', 'promo_dur:15'),
      Markup.button.callback('1 soat', 'promo_dur:60'),
      Markup.button.callback('6 soat', 'promo_dur:360'),
    ],
    [
      Markup.button.callback('1 kun', 'promo_dur:1440'),
      Markup.button.callback('3 kun', 'promo_dur:4320'),
      Markup.button.callback('7 kun', 'promo_dur:10080'),
    ],
    [Markup.button.callback('❌ Bekor qilish', 'adm_promos')],
  ]);
}

async function finalizePromoCreate(ctx, { code, discount_percent, duration_minutes, max_uses = 0 }) {
  const cleanCode = String(code || '').trim().toUpperCase().replace(/[^A-Z0-9_-]/g, '');
  if (cleanCode.length < 2 || cleanCode.length > 32) {
    return ctx.reply("❌ Kod 2–32 ta harf/raqamdan iborat bo'lishi kerak.");
  }
  const disc = Math.round(Number(discount_percent));
  if (!Number.isFinite(disc) || disc < 1 || disc > 90) {
    return ctx.reply("❌ Chegirma 1% dan 90% gacha bo'lishi kerak.");
  }
  const mins = Number(duration_minutes);
  if (!Number.isFinite(mins) || mins < 1 || mins > 525600) {
    return ctx.reply("❌ Vaqt kamida 1 daqiqa bo'lishi kerak.");
  }
  const maxU = Number.isFinite(Number(max_uses)) ? Math.max(0, Math.floor(Number(max_uses))) : 0;
  const expires_at = new Date(Date.now() + mins * 60 * 1000).toISOString();
  if (!db.isMongoConnected() && process.env.MONGODB_URI) {
    await db.initMongo();
  }
  const saved = db.savePromo({
    code: cleanCode,
    discount_percent: disc,
    expires_at,
    max_uses: maxU,
    created_by: ctx.from.id,
    active: true,
  });
  await db.flushWrites();
  adminSessions.delete(ctx.from.id);
  const limText = maxU > 0 ? `${maxU} marta` : 'Cheksiz';
  await ctx.reply(
    `✅ Promokod yaratildi!\n\n🎁 Kod: ${saved.code}\n💸 Chegirma: -${saved.discount_percent}%\n⏱ Muddat: ${formatPromoRemaining(saved.expires_at)} (${mins} daqiqa)\n👥 Limit: ${limText}\n\nBarcha xizmatlarga amal qiladi. Vaqti tugagach avtomatik o'chadi.`,
    Markup.inlineKeyboard([
      [Markup.button.callback('🎁 Promokodlar ro\'yxati', 'adm_promos')],
      [Markup.button.callback(t(getLang(ctx), 'admin_btn_back'), 'adm_home')],
    ])
  );
}

async function findCatalog() {
  return yupay.catalog();
}

async function findSkuById(skuId) {
  const c = await findCatalog();
  for (const b of c.brands || []) {
    for (const p of b.products || []) {
      for (const s of p.skus || []) {
        if (s.sku_id === skuId) return { brand: b, product: p, sku: s };
      }
    }
  }
  return null;
}

function buildBrandListKeyboard(brands, lang) {
  const rows = brands.slice(0, 12).map((b) => [
    Markup.button.callback(
      `${b.name}${b.region ? ` (${b.region})` : ''}`.slice(0, 40),
      `pbr:${b.brand_id}`
    ),
  ]);
  rows.push([Markup.button.callback(t(lang, 'admin_btn_back'), 'adm_home')]);
  return Markup.inlineKeyboard(rows);
}

async function showPricesHome(ctx) {
  const lang = getLang(ctx);
  adminSessions.set(ctx.from.id, { mode: 'price_search' });
  const c = await findCatalog();
  const featured = POPULAR_BRANDS
    .map((slug) => (c.brands || []).find((b) => b.slug === slug))
    .filter(Boolean);
  await ctx.reply(t(lang, 'admin_price_prompt'), buildBrandListKeyboard(featured.length ? featured : (c.brands || []).slice(0, 8), lang));
}

async function sendReceiptCard(ctx, receipt, lang) {
  const caption = t(lang, 'admin_receipt_caption', {
    id: receipt.id,
    user_name: receipt.user_name || 'User',
    user_id: receipt.telegram_user_id,
    uzs: fmtUzs(receipt.amount_uzs),
    usd: fmtUsd(receipt.amount_usd),
  });
  const markup = receiptKeyboard(lang, receipt.id);
  if (receipt.file_path && fs.existsSync(receipt.file_path)) {
    try {
      const uploadsDir = path.resolve(process.cwd(), 'uploads');
      const resolved = path.resolve(receipt.file_path);
      if (resolved.startsWith(uploadsDir + path.sep)) {
        const buf = fs.readFileSync(resolved);
        return await ctx.replyWithPhoto({ source: buf }, { caption, reply_markup: markup });
      }
    } catch (e) {
      console.error('[adminBot] Failed reading receipt file:', e.message);
    }
  }
  return ctx.reply(caption, { reply_markup: markup });
}

function attachAdminHandlers(bot, { isDedicated = false } = {}) {
  if (isDedicated) {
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
      if (!isAdminCtx(ctx)) return ctx.reply(t(getLang(ctx), 'forbidden'));
      const lang = getLang(ctx);
      await ctx.reply(t(lang, 'choose_lang'), {
        reply_markup: { inline_keyboard: langKeyboard('adm_set_lang') },
      });
      await ctx.reply(t(lang, 'admin_title'), adminMenuKeyboard(lang));
    });

    bot.command('lang', async (ctx) => {
      if (!isAdminCtx(ctx)) return ctx.reply(t(getLang(ctx), 'forbidden'));
      await ctx.reply(t(getLang(ctx), 'choose_lang'), {
        reply_markup: { inline_keyboard: langKeyboard('adm_set_lang') },
      });
    });
  }

  bot.action('adm_lang', async (ctx) => {
    if (!isAdminCtx(ctx)) return ctx.answerCbQuery('Not allowed', { show_alert: true });
    await ctx.answerCbQuery();
    await ctx.reply(t(getLang(ctx), 'choose_lang'), {
      reply_markup: { inline_keyboard: langKeyboard('adm_set_lang') },
    });
  });

  bot.action(/^adm_set_lang:(uz|ru|en)$/, async (ctx) => {
    if (!isAdminCtx(ctx)) return ctx.answerCbQuery('Not allowed', { show_alert: true });
    const lang = normalizeLang(ctx.match[1]);
    db.setUserLang(ctx.from.id, lang);
    await ctx.answerCbQuery();
    await ctx.reply(t(lang, 'lang_saved'), adminMenuKeyboard(lang));
  });

  bot.command('admin', async (ctx) => {
    if (!isAdminCtx(ctx)) return;
    adminSessions.delete(ctx.from.id);
    const lang = getLang(ctx);
    await ctx.reply(t(lang, 'admin_title'), adminMenuKeyboard(lang));
  });

  bot.command('cancel', async (ctx) => {
    if (!isAdminCtx(ctx)) return;
    adminSessions.delete(ctx.from.id);
    await ctx.reply(t(getLang(ctx), 'admin_cancel'), adminMenuKeyboard(getLang(ctx)));
  });

  bot.action('adm_home', async (ctx) => {
    if (!isAdminCtx(ctx)) return ctx.answerCbQuery('Not allowed', { show_alert: true });
    adminSessions.delete(ctx.from.id);
    await ctx.answerCbQuery();
    const lang = getLang(ctx);
    await ctx.reply(t(lang, 'admin_title'), adminMenuKeyboard(lang));
  });

  // ---- Balance (YuPay Merchant) ----
  const handleMerchantBalance = async (ctx) => {
    if (!isAdminCtx(ctx)) return ctx.reply(t(getLang(ctx), 'forbidden'));
    const lang = getLang(ctx);
    try {
      const m = await yupay.me();
      await ctx.reply(t(lang, 'admin_merchant_tpl', {
        title: m.title,
        status: m.status,
        balance: m.balance_usd,
        id: m.merchant_id,
      }));
    } catch (e) {
      await ctx.reply('Error: ' + e.message);
    }
  };
  bot.command('merchantbalance', handleMerchantBalance);
  if (isDedicated) bot.command('balance', handleMerchantBalance);

  bot.action('adm_balance', async (ctx) => {
    if (!isAdminCtx(ctx)) return ctx.answerCbQuery('Not allowed', { show_alert: true });
    await ctx.answerCbQuery();
    await handleMerchantBalance(ctx);
  });

  // ---- Orders ----
  const handleAllOrders = async (ctx) => {
    if (!isAdminCtx(ctx)) return ctx.reply(t(getLang(ctx), 'forbidden'));
    if (db.isMongoConnected()) await db.syncFromMongo({ force: true });
    const lang = getLang(ctx);
    const rows = db.getAllOrders(20);
    if (!rows.length) return ctx.reply(t(lang, 'admin_no_orders'));
    const lines = rows.map(
      (r) => `#${r.id} ${r.sku_name || r.sku_id} — ${r.status} — $${r.price_usd} (user ${r.telegram_user_id})`
    );
    await ctx.reply(lines.join('\n'));
  };
  bot.command('allorders', handleAllOrders);
  if (isDedicated) bot.command('orders', handleAllOrders);

  bot.action('adm_orders', async (ctx) => {
    if (!isAdminCtx(ctx)) return ctx.answerCbQuery('Not allowed', { show_alert: true });
    await ctx.answerCbQuery();
    await handleAllOrders(ctx);
  });

  // ---- Stats ----
  const handleStats = async (ctx) => {
    if (!isAdminCtx(ctx)) return ctx.reply(t(getLang(ctx), 'forbidden'));
    if (db.isMongoConnected()) await db.syncFromMongo({ force: true });
    const lang = getLang(ctx);
    const byStatus = db.ordersByStatus();
    const lines = [
      t(lang, 'admin_stats_tpl', {
        users: db.countUsers(),
        orders: db.countOrders(),
        pending: db.countPendingReceipts(),
        rev: Number(db.revenueUsd()).toFixed(2),
      }),
    ];
    if (byStatus.length) {
      lines.push('', ...byStatus.map((s) => `  ${s.status || 'unknown'}: ${s.c}`));
    }
    await ctx.reply(lines.join('\n'));
  };
  bot.command('stats', handleStats);
  bot.action('adm_stats', async (ctx) => {
    if (!isAdminCtx(ctx)) return ctx.answerCbQuery('Not allowed', { show_alert: true });
    await ctx.answerCbQuery();
    await handleStats(ctx);
  });

  // ---- Users ----
  const handleUsers = async (ctx) => {
    if (!isAdminCtx(ctx)) return ctx.reply(t(getLang(ctx), 'forbidden'));
    if (db.isMongoConnected()) await db.syncFromMongo({ force: true });
    const lang = getLang(ctx);
    const rows = db.getAllUsers(20);
    if (!rows.length) return ctx.reply(t(lang, 'admin_no_users'));
    const lines = rows.map(
      (r) => `#${r.telegram_id} ${r.first_name || ''} @${r.username || '-'} — $${fmtUsd(r.balance_usd)} (${r.lang || 'uz'})`
    );
    await ctx.reply(lines.join('\n'));
  };
  bot.command('users', handleUsers);
  bot.action('adm_users', async (ctx) => {
    if (!isAdminCtx(ctx)) return ctx.answerCbQuery('Not allowed', { show_alert: true });
    await ctx.answerCbQuery();
    await handleUsers(ctx);
  });

  // ---- Pending Receipts ----
  const handleReceipts = async (ctx) => {
    if (!isAdminCtx(ctx)) return ctx.reply(t(getLang(ctx), 'forbidden'));
    const lang = getLang(ctx);
    const pending = db.getPendingReceipts(10);
    if (!pending.length) return ctx.reply(t(lang, 'admin_no_receipts'));
    for (const r of pending) {
      await sendReceiptCard(ctx, r, lang);
    }
  };
  bot.command('receipts', handleReceipts);
  bot.action('adm_receipts', async (ctx) => {
    if (!isAdminCtx(ctx)) return ctx.answerCbQuery('Not allowed', { show_alert: true });
    await ctx.answerCbQuery();
    await handleReceipts(ctx);
  });

  // ---- Receipt Approve / Reject callbacks ----
  bot.action(/^rcpt_ok:(\d+)$/, async (ctx) => {
    if (!isAdminCtx(ctx)) return ctx.answerCbQuery('Not allowed', { show_alert: true });
    const lang = getLang(ctx);
    const id = Number(ctx.match[1]);
    const r = db.getTopupReceipt(id);
    if (!r) return ctx.answerCbQuery('Not found', { show_alert: true });
    if (r.status !== 'pending') {
      return ctx.answerCbQuery(t(lang, 'admin_receipt_already', { status: r.status }), { show_alert: true });
    }
    db.updateTopupReceipt(id, {
      status: 'approved',
      reviewed_by: ctx.from.id,
      reviewed_at: new Date().toISOString(),
    });
    const newBalUsd = db.addUserBalance(r.telegram_user_id, r.amount_usd);
    const newBalUzs = newBalUsd * 12800;

    await ctx.answerCbQuery('✅');
    const summary = t(lang, 'admin_receipt_approved', {
      id: r.id,
      admin_id: ctx.from.id,
      usd: fmtUsd(r.amount_usd),
      uzs: fmtUzs(r.amount_uzs),
      bal_usd: fmtUsd(newBalUsd),
    });
    try {
      if (ctx.callbackQuery?.message?.photo) {
        await ctx.editMessageCaption(summary);
      } else {
        await ctx.editMessageText(summary);
      }
    } catch {
      await ctx.reply(summary);
    }

    const userLang = db.getUserLang(r.telegram_user_id);
    await notifyUser(
      r.telegram_user_id,
      t(userLang, 'receipt_approved_user', {
        id: r.id,
        uzs: fmtUzs(r.amount_uzs),
        usd: fmtUsd(r.amount_usd),
        bal_uzs: fmtUzs(newBalUzs),
        bal_usd: fmtUsd(newBalUsd),
      })
    );
  });

  bot.action(/^rcpt_no:(\d+)$/, async (ctx) => {
    if (!isAdminCtx(ctx)) return ctx.answerCbQuery('Not allowed', { show_alert: true });
    const lang = getLang(ctx);
    const id = Number(ctx.match[1]);
    const r = db.getTopupReceipt(id);
    if (!r) return ctx.answerCbQuery('Not found', { show_alert: true });
    if (r.status !== 'pending') {
      return ctx.answerCbQuery(t(lang, 'admin_receipt_already', { status: r.status }), { show_alert: true });
    }
    db.updateTopupReceipt(id, {
      status: 'rejected',
      reviewed_by: ctx.from.id,
      reviewed_at: new Date().toISOString(),
    });

    await ctx.answerCbQuery('❌');
    const summary = t(lang, 'admin_receipt_rejected', {
      id: r.id,
      admin_id: ctx.from.id,
    });
    try {
      if (ctx.callbackQuery?.message?.photo) {
        await ctx.editMessageCaption(summary);
      } else {
        await ctx.editMessageText(summary);
      }
    } catch {
      await ctx.reply(summary);
    }

    const userLang = db.getUserLang(r.telegram_user_id);
    await notifyUser(r.telegram_user_id, t(userLang, 'receipt_rejected_user', { id: r.id }));
  });

  // ---- Add Balance ----
  bot.command('addbalance', async (ctx) => {
    if (!isAdminCtx(ctx)) return ctx.reply(t(getLang(ctx), 'forbidden'));
    const lang = getLang(ctx);
    const parts = (ctx.message.text || '').trim().split(/\s+/);
    const tid = Number(parts[1]);
    const amt = Number(parts[2]);
    if (!tid || !Number.isFinite(amt)) return ctx.reply(t(lang, 'admin_addbal_usage'));
    const bal = db.addUserBalance(tid, amt);
    await ctx.reply(`User ${tid} → $${Number(bal).toFixed(2)} (${fmtUzs(bal * 12800)} so'm)`);
  });

  // ---- Price Manager (Interactive + Commands) ----
  bot.command('prices', async (ctx) => {
    if (!isAdminCtx(ctx)) return ctx.reply(t(getLang(ctx), 'forbidden'));
    await showPricesHome(ctx);
  });

  bot.action('adm_prices', async (ctx) => {
    if (!isAdminCtx(ctx)) return ctx.answerCbQuery('Not allowed', { show_alert: true });
    await ctx.answerCbQuery();
    await showPricesHome(ctx);
  });

  bot.action(/^pbr:([A-Za-z0-9-]+)$/, async (ctx) => {
    if (!isAdminCtx(ctx)) return ctx.answerCbQuery('Not allowed', { show_alert: true });
    await ctx.answerCbQuery();
    const lang = getLang(ctx);
    const brandId = ctx.match[1];
    const c = await findCatalog();
    const brand = (c.brands || []).find((b) => b.brand_id === brandId);
    if (!brand) return ctx.reply(t(lang, 'admin_price_no_match'));
    const overrides = db.getPriceOverridesMap();
    const rows = [];
    for (const p of brand.products || []) {
      for (const s of p.skus || []) {
        const ov = overrides[s.sku_id];
        const isUnit = s.kind === 'unit' || s.kind === 'amount';
        const priceLabel = ov
          ? `$${isUnit ? ov.unit_price_usd : ov.price_usd} ★`
          : `$${isUnit ? s.unit_price_usd : s.price_usd}`;
        rows.push([
          Markup.button.callback(
            `${s.name} — ${priceLabel}`.slice(0, 48),
            `psku:${s.sku_id}`
          ),
        ]);
        if (rows.length >= 25) break;
      }
      if (rows.length >= 25) break;
    }
    rows.push([Markup.button.callback(t(lang, 'admin_btn_back'), 'adm_prices')]);
    await ctx.reply(`${brand.name} (${brand.slug})`, Markup.inlineKeyboard(rows));
  });

  bot.action(/^psku:([A-Za-z0-9-]+)$/, async (ctx) => {
    if (!isAdminCtx(ctx)) return ctx.answerCbQuery('Not allowed', { show_alert: true });
    await ctx.answerCbQuery();
    const lang = getLang(ctx);
    const skuId = ctx.match[1];
    const found = await findSkuById(skuId);
    if (!found) return ctx.reply(t(lang, 'admin_price_no_match'));
    const { brand, sku } = found;
    const isUnit = sku.kind === 'unit' || sku.kind === 'amount';
    const ov = db.getPriceOverride(skuId);
    const base = isUnit ? sku.unit_price_usd : sku.price_usd;
    const current = ov ? (isUnit ? ov.unit_price_usd : ov.price_usd) : base;

    adminSessions.set(ctx.from.id, {
      mode: 'price_value',
      skuId,
      skuKind: sku.kind,
      skuName: sku.name,
      brandName: brand.name,
      brandId: brand.brand_id,
    });

    const buttons = [];
    if (ov) {
      buttons.push([Markup.button.callback(t(lang, 'admin_btn_reset_price'), `prst:${skuId}`)]);
    }
    buttons.push([Markup.button.callback(t(lang, 'admin_btn_back'), `pbr:${brand.brand_id}`)]);

    await ctx.reply(
      t(lang, 'admin_price_enter', {
        brand: brand.name,
        sku: sku.name,
        kind: sku.kind,
        base: base != null ? `$${base}` : '—',
        current: current != null ? `$${current}` : '—',
      }),
      Markup.inlineKeyboard(buttons)
    );
  });

  bot.action(/^prst:([A-Za-z0-9-]+)$/, async (ctx) => {
    if (!isAdminCtx(ctx)) return ctx.answerCbQuery('Not allowed', { show_alert: true });
    await ctx.answerCbQuery();
    const lang = getLang(ctx);
    const skuId = ctx.match[1];
    db.deletePriceOverride(skuId);
    adminSessions.delete(ctx.from.id);
    await ctx.reply(t(lang, 'admin_price_reset', { sku: skuId }));
  });

  bot.command('setprice', async (ctx) => {
    if (!isAdminCtx(ctx)) return ctx.reply(t(getLang(ctx), 'forbidden'));
    const lang = getLang(ctx);
    const parts = (ctx.message.text || '').trim().split(/\s+/);
    const skuId = parts[1];
    const price = Number(parts[2]);
    if (!skuId || !Number.isFinite(price) || price <= 0) return ctx.reply(t(lang, 'admin_setprice_usage'));
    const found = await findSkuById(skuId);
    const isUnit = found && (found.sku.kind === 'unit' || found.sku.kind === 'amount');
    db.setPriceOverride(skuId, isUnit ? null : price, isUnit ? price : null);
    await ctx.reply(t(lang, 'admin_price_saved', { sku: found ? `${found.brand.name} — ${found.sku.name}` : skuId, price }));
  });

  bot.command('resetprice', async (ctx) => {
    if (!isAdminCtx(ctx)) return ctx.reply(t(getLang(ctx), 'forbidden'));
    const lang = getLang(ctx);
    const skuId = (ctx.message.text || '').trim().split(/\s+/)[1];
    if (!skuId) return ctx.reply(t(lang, 'admin_resetprice_usage'));
    db.deletePriceOverride(skuId);
    await ctx.reply(t(lang, 'admin_price_reset', { sku: skuId }));
  });

  // ---- Order refresh ----
  bot.command('orderinfo', async (ctx) => {
    if (!isAdminCtx(ctx)) return ctx.reply(t(getLang(ctx), 'forbidden'));
    const lang = getLang(ctx);
    const arg = (ctx.message.text || '').split(/\s+/)[1];
    if (!arg) return ctx.reply(t(lang, 'admin_refresh_prompt'));
    const local = db.getOrderByMerchantId(arg);
    if (!local) return ctx.reply(t(lang, 'admin_order_not_found'));
    let remote = null;
    try {
      remote = await yupay.getOrder(arg);
    } catch (e) {
      remote = { error: e.message };
    }
    if (remote && !remote.error) {
      db.updateOrder(arg, {
        status: remote.status,
        failure_reason: remote.failure_reason || null,
        delivery_json: remote.delivery ? JSON.stringify(remote.delivery) : null,
      });
    }
    const fresh = db.getOrderByMerchantId(arg);
    const delivery = fresh.delivery_json ? JSON.parse(fresh.delivery_json) : null;
    const lines = [
      `Order #${fresh.id}`,
      `Merchant: ${fresh.merchant_order_id}`,
      `YuPay: ${fresh.order_id || '-'}`,
      `User: ${fresh.telegram_user_id}`,
      `SKU: ${fresh.sku_name || fresh.sku_id}`,
      `Brand: ${fresh.brand_slug}`,
      `Price: $${fresh.price_usd}`,
      `Status: ${fresh.status}`,
      fresh.failure_reason ? `Reason: ${fresh.failure_reason}` : '',
      delivery ? `Delivery: ${JSON.stringify(delivery)}` : '',
      `Created: ${fresh.created_at}`,
    ].filter(Boolean);
    await ctx.reply(lines.join('\n'));
  });

  // ---- Broadcast (sends through User Bot so users receive messages!) ----
  bot.command('broadcast', async (ctx) => {
    if (!isAdminCtx(ctx)) return ctx.reply(t(getLang(ctx), 'forbidden'));
    const lang = getLang(ctx);
    const text = (ctx.message.text || '').replace(/^\/broadcast\s*/i, '').trim();
    if (!text) return ctx.reply(t(lang, 'admin_broadcast_prompt'));
    const sender = getUserBot() || bot;
    const users = db.getAllUsers(10000);
    let ok = 0;
    let fail = 0;
    for (const u of users) {
      try {
        await sender.telegram.sendMessage(u.telegram_id, text);
        ok++;
      } catch {
        fail++;
      }
      await new Promise((r) => setTimeout(r, 40));
    }
    await ctx.reply(t(lang, 'admin_broadcast_done', { ok, fail }));
  });

  bot.action('adm_refresh', async (ctx) => {
    if (!isAdminCtx(ctx)) return ctx.answerCbQuery('Not allowed', { show_alert: true });
    await ctx.answerCbQuery();
    await ctx.reply(t(getLang(ctx), 'admin_refresh_prompt'));
  });

  bot.action('adm_broadcast', async (ctx) => {
    if (!isAdminCtx(ctx)) return ctx.answerCbQuery('Not allowed', { show_alert: true });
    await ctx.answerCbQuery();
    await ctx.reply(t(getLang(ctx), 'admin_broadcast_prompt'));
  });

  // ---- Promocodes (/promocode & inline manager) ----
  const handlePromocodeCommand = async (ctx) => {
    if (!isAdminCtx(ctx)) return ctx.reply(t(getLang(ctx), 'forbidden'));
    const rawArgs = (ctx.message.text || '').replace(/^\/(?:promocode|promocodes|promo)\s*/i, '').trim();
    if (!rawArgs) {
      return showPromosHome(ctx);
    }
    const parts = rawArgs.split(/\s+/);
    if (parts.length < 3) {
      return ctx.reply(
        "Format: /promocode KOD % DAQIQA [LIMIT]\nMasalan: /promocode VIP15 15 60 50\nYoki shunchaki /promocode deb yozing."
      );
    }
    const [code, disc, mins, maxUses] = parts;
    return finalizePromoCreate(ctx, {
      code,
      discount_percent: Number(disc),
      duration_minutes: Number(mins),
      max_uses: maxUses != null ? Number(maxUses) : 0,
    });
  };
  bot.command('promocode', handlePromocodeCommand);
  bot.command('promocodes', handlePromocodeCommand);
  bot.command('promo', handlePromocodeCommand);

  bot.action('adm_promos', async (ctx) => {
    if (!isAdminCtx(ctx)) return ctx.answerCbQuery('Not allowed', { show_alert: true });
    adminSessions.delete(ctx.from.id);
    await ctx.answerCbQuery();
    await showPromosHome(ctx);
  });

  bot.action('promo_new', async (ctx) => {
    if (!isAdminCtx(ctx)) return ctx.answerCbQuery('Not allowed', { show_alert: true });
    adminSessions.set(ctx.from.id, { mode: 'promo_code' });
    await ctx.answerCbQuery();
    await ctx.reply(
      "🎁 Yangi promokod nomini yozing (masalan: ZENVORIA15)\n\nBekor qilish: /cancel"
    );
  });

  bot.action(/^promo_dur:(\d+)$/, async (ctx) => {
    if (!isAdminCtx(ctx)) return ctx.answerCbQuery('Not allowed', { show_alert: true });
    const session = adminSessions.get(ctx.from.id);
    if (!session || !session.promoCode || !session.promoDisc) {
      await ctx.answerCbQuery('Avval /promocode bosib boshlang', { show_alert: true });
      return;
    }
    const mins = Number(ctx.match[1]);
    adminSessions.set(ctx.from.id, { ...session, mode: 'promo_max', promoMins: mins });
    await ctx.answerCbQuery();
    await ctx.reply(
      `⏱ Muddat tanlandi: ${mins} daqiqa.\n\nNechta mijoz ishlata olsin? Raqam yozing (cheksiz uchun 0) yoki tugmani bosing:`,
      Markup.inlineKeyboard([
        [Markup.button.callback('♾ Cheksiz (0)', 'promo_max:0')],
        [
          Markup.button.callback('10 ta', 'promo_max:10'),
          Markup.button.callback('50 ta', 'promo_max:50'),
          Markup.button.callback('100 ta', 'promo_max:100'),
        ],
      ])
    );
  });

  bot.action(/^promo_max:(\d+)$/, async (ctx) => {
    if (!isAdminCtx(ctx)) return ctx.answerCbQuery('Not allowed', { show_alert: true });
    const session = adminSessions.get(ctx.from.id);
    if (!session || !session.promoCode || !session.promoDisc || !session.promoMins) {
      await ctx.answerCbQuery('Avval /promocode bosib boshlang', { show_alert: true });
      return;
    }
    await ctx.answerCbQuery();
    await finalizePromoCreate(ctx, {
      code: session.promoCode,
      discount_percent: session.promoDisc,
      duration_minutes: session.promoMins,
      max_uses: Number(ctx.match[1]),
    });
  });

  bot.action(/^promo_tog:([A-Z0-9_-]+)$/i, async (ctx) => {
    if (!isAdminCtx(ctx)) return ctx.answerCbQuery('Not allowed', { show_alert: true });
    if (!db.isMongoConnected() && process.env.MONGODB_URI) await db.initMongo();
    const updated = db.togglePromo(ctx.match[1]);
    await db.flushWrites();
    if (!updated) return ctx.answerCbQuery('Topilmadi', { show_alert: true });
    await ctx.answerCbQuery(updated.active ? 'Faollashtirildi' : "To'xtatildi");
    await showPromosHome(ctx);
  });

  bot.action(/^promo_del:([A-Z0-9_-]+)$/i, async (ctx) => {
    if (!isAdminCtx(ctx)) return ctx.answerCbQuery('Not allowed', { show_alert: true });
    if (!db.isMongoConnected() && process.env.MONGODB_URI) await db.initMongo();
    db.deletePromo(ctx.match[1]);
    await db.flushWrites();
    await ctx.answerCbQuery("O'chirildi");
    await showPromosHome(ctx);
  });

  bot.action(/^chat_reply:(\d+)$/, async (ctx) => {
    if (!isAdminCtx(ctx)) return ctx.answerCbQuery('Not allowed', { show_alert: true });
    const targetUserId = Number(ctx.match[1]);
    adminSessions.set(ctx.from.id, { mode: 'chat_reply', targetUserId });
    await ctx.answerCbQuery();
    const lang = getLang(ctx);
    await ctx.reply(t(lang, 'admin_chat_reply_prompt', { user_id: targetUserId }));
  });

  // ---- Handle interactive text input for price search / price editing / chat replies ----
  bot.on('text', async (ctx, next) => {
    const text = (ctx.message.text || '').trim();
    if (!text || text.startsWith('/')) return next();
    const session = adminSessions.get(ctx.from?.id);
    if (!session || !isAdminCtx(ctx)) return next();

    const lang = getLang(ctx);
    if (session.mode === 'chat_reply') {
      const targetUserId = Number(session.targetUserId);
      const replyText = text.slice(0, 1500);
      if (!db.isMongoConnected() && process.env.MONGODB_URI) {
        await db.initMongo();
      }
      db.saveChatMessage({
        telegram_user_id: targetUserId,
        user_name: 'Admin',
        username: ctx.from?.username || null,
        direction: 'admin',
        text: replyText,
        admin_id: ctx.from?.id,
      });
      await db.flushWrites();
      const userLang = db.getUserLang(targetUserId);
      const delivered = await notifyUser(
        targetUserId,
        t(userLang, 'admin_chat_reply_prefix', { text: replyText })
      );
      adminSessions.delete(ctx.from.id);
      return ctx.reply(
        t(lang, delivered ? 'admin_chat_reply_sent' : 'admin_chat_reply_failed', {
          user_id: targetUserId,
        }),
        adminMenuKeyboard(lang)
      );
    }

    if (session.mode === 'price_search') {
      const q = text.toLowerCase();
      const c = await findCatalog();
      const matches = (c.brands || []).filter((b) =>
        `${b.name} ${b.slug}`.toLowerCase().includes(q)
      );
      if (!matches.length) {
        return ctx.reply(t(lang, 'admin_price_no_match'));
      }
      return ctx.reply(
        `🔎 ${text} (${matches.length}):`,
        buildBrandListKeyboard(matches, lang)
      );
    }

    if (session.mode === 'price_value') {
      const normalized = text.replace(',', '.').replace(/[^0-9.]/g, '');
      const val = Number(normalized);
      if (!Number.isFinite(val) || val <= 0) {
        return ctx.reply(t(lang, 'admin_price_invalid'));
      }
      const isUnit = session.skuKind === 'unit' || session.skuKind === 'amount';
      db.setPriceOverride(session.skuId, isUnit ? null : val, isUnit ? val : null);
      adminSessions.delete(ctx.from.id);
      return ctx.reply(
        t(lang, 'admin_price_saved', {
          sku: `${session.brandName} — ${session.skuName}`,
          price: val,
        }),
        Markup.inlineKeyboard([
          [Markup.button.callback(t(lang, 'admin_btn_back'), `pbr:${session.brandId}`)],
        ])
      );
    }

    if (session.mode === 'promo_code') {
      const code = text.toUpperCase().replace(/[^A-Z0-9_-]/g, '');
      if (code.length < 2 || code.length > 32) {
        return ctx.reply("❌ Kod 2–32 ta harf/raqamdan iborat bo'lsin (masalan: SALE15):");
      }
      adminSessions.set(ctx.from.id, { mode: 'promo_disc', promoCode: code });
      return ctx.reply(`🎁 Kod: ${code}\n\nNecha foiz chegirma (%) bo'lsin? (1–90):`);
    }

    if (session.mode === 'promo_disc') {
      const disc = Math.round(Number(text.replace(/[^0-9.]/g, '')));
      if (!Number.isFinite(disc) || disc < 1 || disc > 90) {
        return ctx.reply("❌ 1 dan 90 gacha son kiriting (masalan: 15):");
      }
      adminSessions.set(ctx.from.id, { mode: 'promo_dur', promoCode: session.promoCode, promoDisc: disc });
      return ctx.reply(
        `💸 Chegirma: -${disc}%\n\nAmal qilish muddatini tanlang yoki daqiqa sonini yozing (masalan: 120):`,
        promoDurationKeyboard()
      );
    }

    if (session.mode === 'promo_dur') {
      const mins = Number(text.replace(/[^0-9.]/g, ''));
      if (!Number.isFinite(mins) || mins < 1 || mins > 525600) {
        return ctx.reply("❌ Kamida 1 daqiqa kiriting (masalan: 60):");
      }
      adminSessions.set(ctx.from.id, { mode: 'promo_max', promoCode: session.promoCode, promoDisc: session.promoDisc, promoMins: mins });
      return ctx.reply(
        `⏱ Muddat: ${mins} daqiqa.\n\nNechta mijoz ishlata olsin? Raqam yozing (cheksiz uchun 0):`,
        Markup.inlineKeyboard([
          [Markup.button.callback('♾ Cheksiz (0)', 'promo_max:0')],
          [
            Markup.button.callback('10 ta', 'promo_max:10'),
            Markup.button.callback('50 ta', 'promo_max:50'),
            Markup.button.callback('100 ta', 'promo_max:100'),
          ],
        ])
      );
    }

    if (session.mode === 'promo_max') {
      const maxU = Math.max(0, Math.floor(Number(text.replace(/[^0-9]/g, '')) || 0));
      return finalizePromoCreate(ctx, {
        code: session.promoCode,
        discount_percent: session.promoDisc,
        duration_minutes: session.promoMins,
        max_uses: maxU,
      });
    }
    return next();
  });
}

function createAdminBot() {
  const adminToken = String(process.env.ADMIN_BOT_TOKEN || '').trim();
  const userToken = String(process.env.TELEGRAM_BOT_TOKEN || '').trim();

  if (!adminToken || adminToken === userToken) {
    const stub = {
      enabled: false,
      telegram: {
        sendPhoto: async () => { throw new Error('Dedicated admin bot not configured'); },
        sendMessage: async () => { throw new Error('Dedicated admin bot not configured'); },
      },
      launch: async () => {},
      stop: () => {},
    };
    registerAdminBot(stub);
    return stub;
  }

  const bot = new Telegraf(adminToken);
  bot.enabled = true;
  attachAdminHandlers(bot, { isDedicated: true });
  bot.catch((err) => {
    console.error('[adminBot] Error:', err);
  });
  registerAdminBot(bot);
  return bot;
}

module.exports = { attachAdminHandlers, createAdminBot };
