require('dotenv').config();
const express = require('express');
const cors = require('cors');
const helmet = require('helmet');
const path = require('path');
const crypto = require('crypto');
const yupay = require('./yupay');
const db = require('./db');
const admin = require('./admin');
const { isTelegramBrand, verifyTelegramRecipient } = require('./telegramCheck');
const { UZS_RATE, notifyAdminsNewReceipt, notifyAdminsChatMessage, notifyUserOrderSuccess } = require('./notify');
const { normalizeLang } = require('./i18n');

const app = express();
const fs = require('fs');
require('./bot'); // registers user bot in notify.js
app.use(helmet({ contentSecurityPolicy: false, crossOriginEmbedderPolicy: false }));
const allowedOrigins = new Set();
if (process.env.PUBLIC_URL) {
  try { allowedOrigins.add(new URL(process.env.PUBLIC_URL).origin); } catch {}
}
app.use(cors((req, cb) => {
  const origin = req.headers.origin;
  if (!origin) return cb(null, { origin: true });
  if (allowedOrigins.has(origin)) return cb(null, { origin: true });
  try {
    const reqHost = req.headers['x-forwarded-host'] || req.headers.host;
    if (reqHost && new URL(origin).host === String(reqHost).split(',')[0].trim()) {
      return cb(null, { origin: true });
    }
  } catch {}
  return cb(null, { origin: false });
}));
app.use(express.json({ limit: '10mb' }));

// ---- Telegram initData validation ----
function getBotTokens() {
  const raw = [process.env.TELEGRAM_BOT_TOKEN, process.env.ADMIN_BOT_TOKEN];
  return [...new Set(raw.map(t => String(t || '').trim()).filter(Boolean))];
}

function validateInitData(initData) {
  if (!initData || typeof initData !== 'string') return { user: null, reason: 'missing_init_data' };
  const tokens = getBotTokens();
  if (!tokens.length) return { user: null, reason: 'missing_bot_token' };

  let raw = initData.trim();
  if (raw.startsWith('#')) raw = raw.slice(1);
  if (raw.includes('tgWebAppData=')) {
    const outer = new URLSearchParams(raw);
    if (outer.get('tgWebAppData')) raw = outer.get('tgWebAppData');
  }

  const params = new URLSearchParams(raw);
  const hash = params.get('hash');
  if (!hash || !/^[0-9a-fA-F]+$/.test(hash)) return { user: null, reason: 'missing_or_bad_hash' };
  params.delete('hash');

  // Telegram spec requires lexicographical (ASCII code-point) key sort, not localeCompare.
  const dataCheckString = [...params.entries()]
    .sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0))
    .map(([k, v]) => `${k}=${v}`)
    .join('\n');

  const hashBuf = Buffer.from(hash, 'hex');
  let matched = false;
  for (const token of tokens) {
    const secretKey = crypto.createHmac('sha256', 'WebAppData').update(token).digest();
    const calcHash = crypto.createHmac('sha256', secretKey).update(dataCheckString).digest('hex');
    const calcBuf = Buffer.from(calcHash, 'hex');
    if (calcBuf.length === hashBuf.length && crypto.timingSafeEqual(calcBuf, hashBuf)) {
      matched = true;
      break;
    }
  }
  if (!matched) return { user: null, reason: 'hash_mismatch' };

  const userStr = params.get('user');
  if (!userStr) return { user: null, reason: 'missing_user_field' };
  try {
    return { user: JSON.parse(userStr), reason: null };
  } catch {
    return { user: null, reason: 'invalid_user_json' };
  }
}

function extractInitData(req) {
  const auth = String(req.headers.authorization || '').trim();
  if (/^tma\s+/i.test(auth)) return auth.replace(/^tma\s+/i, '').trim();
  return req.headers['x-telegram-init-data']
    || req.headers['x-tg-init-data']
    || req.body?.initData
    || req.query?.initData
    || '';
}

function getUser(req) {
  const initData = extractInitData(req);
  if (initData) {
    const { user, reason } = validateInitData(initData);
    if (user) return user;
    console.warn(`[auth] Rejected initData on ${req.method} ${req.path}: ${reason}`);
  }
  // Fallback for dev: allow ?dev_user_id only outside production
  if (process.env.NODE_ENV !== 'production' && req.query?.dev_user_id) {
    const id = Number(req.query.dev_user_id);
    if (Number.isFinite(id) && id > 0) {
      return { id, first_name: 'Dev', username: 'dev' };
    }
  }
  return null;
}

// ---- Catalog cache ----
let catalogCache = null;
let catalogUpdatedAt = 0;
const CATALOG_TTL = 10 * 60 * 1000;
async function getCatalog({ fresh = false } = {}) {
  if (!fresh && catalogCache && Date.now() - catalogUpdatedAt < CATALOG_TTL) return catalogCache;
  catalogCache = await yupay.catalog();
  catalogUpdatedAt = Date.now();
  return catalogCache;
}

async function findCatalogSku(skuId, { fresh = false } = {}) {
  if (!skuId) return null;
  const c = await getCatalog({ fresh });
  for (const b of c.brands || []) {
    for (const p of b.products || []) {
      for (const s of p.skus || []) {
        if (s.sku_id === skuId) return s;
      }
    }
  }
  return null;
}

function computeYupayExpectedPrice(rawSku, { quantity, amount_usd }) {
  if (!rawSku) return undefined;
  if (rawSku.kind === 'unit' && quantity != null) {
    return toTwoDecimals(Number(rawSku.unit_price_usd) * Number(quantity));
  }
  if (rawSku.kind === 'amount' && amount_usd != null) {
    return toTwoDecimals(Number(rawSku.unit_price_usd) * Number(amount_usd));
  }
  return toTwoDecimals(rawSku.price_usd);
}

function isPriceMovedError(err) {
  const msg = String(err?.message || '').toLowerCase();
  const detail = String(err?.data?.detail || err?.data?.title || err?.data?.error || '').toLowerCase();
  return /price has moved|price.?changed|price.?mismatch/.test(`${msg} ${detail}`);
}

// ---- API routes ----
const api = express.Router();

api.get('/health', (req, res) => res.json({
  ok: true,
  time: new Date().toISOString(),
  hasYupayKey: !!process.env.YUPAY_API_KEY,
  hasBotToken: !!process.env.TELEGRAM_BOT_TOKEN,
  hasAdminBotToken: !!process.env.ADMIN_BOT_TOKEN,
  hasMongoUri: !!process.env.MONGODB_URI,
  mongoConnected: db.isMongoConnected(),
  mongoDb: db.getMongoMeta().dbName,
  mongoError: db.isMongoConnected() ? db.getMongoMeta().writeError : db.getLastMongoError(),
  publicUrl: process.env.PUBLIC_URL || null,
}));

api.use(async (req, res, next) => {
  if (req.path === '/health') return next();
  if (!db.isMongoConnected() && process.env.MONGODB_URI) {
    await db.initMongo();
  } else if (db.isMongoConnected() && (req.method === 'GET' || req.path.startsWith('/admin'))) {
    await db.syncFromMongo();
  }
  next();
});

api.get('/me', async (req, res) => {
  try {
    const m = await yupay.me();
    res.json(m);
  } catch (e) { res.status(e.status || 500).json({ error: e.message, data: e.data }); }
});

api.get('/catalog', async (req, res) => {
  try {
    const c = await getCatalog();
    const q = (req.query.q || '').toLowerCase().trim();
    const cat = req.query.category;
    let brands = c.brands;
    if (cat) brands = brands.filter(b => b.category_slug === cat);
    if (q) brands = brands.filter(b => (b.name + ' ' + b.slug).toLowerCase().includes(q));
    // Return compact list
    const list = brands.map(b => ({
      brand_id: b.brand_id,
      slug: b.slug,
      name: b.name,
      region: b.region,
      category_slug: b.category_slug,
      category_name: b.category_name,
      logo_url: b.logo_url,
      hero_image_url: b.hero_image_url,
      product_count: b.products.length,
    }));
    res.json({ categories: [...new Set(c.brands.map(b => b.category_slug))], brands: list, total: list.length });
  } catch (e) { res.status(e.status || 500).json({ error: e.message }); }
});

function isSteamSlug(slug) {
  const s = String(slug || '').toLowerCase();
  return s === 'steam' || s.startsWith('steam-wallet') || s.startsWith('steam');
}

function getEffectivePricing() {
  const p = db.getPricingSettings();
  return {
    usd_rate: p.usd_rate || UZS_RATE,
    steam_markup_percent: p.steam_markup_percent,
    steam_min_profit_uzs: p.steam_min_profit_uzs,
  };
}

function computeRetailUzs({ brandSlug, rawSku, override, quantity, amount_usd, pricing }) {
  const pr = pricing || getEffectivePricing();
  let baseUsd = 0;
  if (rawSku?.kind === 'unit' && quantity != null) {
    const unit = override?.unit_price_usd != null ? Number(override.unit_price_usd) : Number(rawSku.unit_price_usd);
    baseUsd = unit * Number(quantity);
  } else if (rawSku?.kind === 'amount' && amount_usd != null) {
    const unit = override?.unit_price_usd != null ? Number(override.unit_price_usd) : Number(rawSku.unit_price_usd);
    baseUsd = unit * Number(amount_usd);
  } else {
    const fixed = override?.price_usd != null ? Number(override.price_usd) : Number(rawSku?.price_usd);
    baseUsd = Number.isFinite(fixed) ? fixed : 0;
  }
  if (!Number.isFinite(baseUsd) || baseUsd <= 0) return 0;
  const baseUzs = baseUsd * pr.usd_rate;
  const applySteamMarkup = isSteamSlug(brandSlug) && !override;
  if (applySteamMarkup) {
    const profitUzs = Math.max(
      pr.steam_min_profit_uzs,
      Math.round(baseUzs * (pr.steam_markup_percent / 100))
    );
    return Math.round(baseUzs + profitUzs);
  }
  return Math.round(baseUzs);
}

api.get('/config', (req, res) => {
  res.json(getEffectivePricing());
});

api.post('/promo/validate', (req, res) => {
  const code = req.body?.code;
  const result = db.validatePromoCode(code);
  if (!result.valid) {
    return res.status(400).json(result);
  }
  res.json(result);
});

function applyOverride(sku, ov) {
  if (!ov) return sku;
  const out = { ...sku };
  if (ov.price_usd != null) out.price_usd = ov.price_usd;
  if (ov.unit_price_usd != null) out.unit_price_usd = ov.unit_price_usd;
  return out;
}

api.get('/brand/:slug', async (req, res) => {
  try {
    const c = await getCatalog();
    const brand = c.brands.find(b => b.slug === req.params.slug);
    if (!brand) return res.status(404).json({ error: 'Brand not found' });
    const overrides = db.getPriceOverridesMap();
    const pricing = getEffectivePricing();
    const steamFlag = isSteamSlug(brand.slug);
    const out = {
      ...brand,
      pricing,
      is_steam: steamFlag,
      products: brand.products.map(p => ({
        ...p,
        skus: p.skus.map(s => ({
          ...applyOverride(s, overrides[s.sku_id]),
          has_override: !!overrides[s.sku_id],
          auto_priced: steamFlag && !overrides[s.sku_id] && (Number(s.unit_price_usd) > 0 || Number(s.price_usd) > 0),
        })),
      })),
    };
    res.json(out);
  } catch (e) { res.status(e.status || 500).json({ error: e.message }); }
});

const SKIP_VALIDATE_RE = /(voucher|diamond-pins|-pins?$|gift-card|riot-access|-shells|coins-steam|-adventure|-code$)/i;
const REGION_SUFFIX_RE = /-(cis|eu|ru|us|br|bd|id|latam|mena|my-sg|mysg|my|sg|ph|th|tw|vn|tr|uk|ua|by|kz|ca|au|nz|sa|ae|bh|kw|qa|jp|kr|hk|in|mx|ar|cl|co|cr|pe|uy|za|pl|fr|at|ch|dk|no|se|kh|global|asia|sea|americas|max|uc|tokens|special|exclusive)$/i;
const CURATED_GAME_FAMILIES = [
  ['free-fire', 'garena-free-fire'],
  ['pubg-mobile'],
  ['mobile-legends'],
  ['call-of-duty-mobile', 'codm-garena'],
  ['delta-force', 'garena-deltaforce', 'garena-delta-force'],
  ['blood-strike'],
  ['honkai-impact-3rd'],
  ['honkai-star-rail'],
  ['arena-of-valor'],
  ['zenless-zone-zero'],
  ['garena-undawn'],
  ['eafc-mobile'],
  ['tft-mobile'],
  ['bleach-soul-resonance'],
];

function stripRegionSuffixes(slug) {
  let s = String(slug || '').toLowerCase();
  for (let i = 0; i < 3; i++) {
    const next = s.replace(REGION_SUFFIX_RE, '');
    if (next === s) break;
    s = next;
  }
  return s;
}

function getSiblingRegionBrands(brands, primarySlug) {
  const pSlug = String(primarySlug || '').toLowerCase();
  if (!pSlug || SKIP_VALIDATE_RE.test(pSlug)) return [];
  const pBase = stripRegionSuffixes(pSlug);
  const familyPrefixes = CURATED_GAME_FAMILIES.find((fam) =>
    fam.some((prefix) => pSlug === prefix || pSlug.startsWith(prefix + '-'))
  );

  const candidates = [];
  const seen = new Set([pSlug]);
  for (const b of brands || []) {
    const slug = String(b.slug || '').toLowerCase();
    if (!slug || seen.has(slug) || SKIP_VALIDATE_RE.test(slug)) continue;
    let matches = false;
    if (familyPrefixes) {
      matches = familyPrefixes.some((prefix) => slug === prefix || slug.startsWith(prefix + '-'));
    } else if (pBase.length >= 4) {
      matches = stripRegionSuffixes(slug) === pBase;
    }
    if (!matches) continue;
    seen.add(slug);
    candidates.push({ slug: b.slug, name: b.name || b.slug, region: b.region || null });
  }
  return candidates;
}

async function runWithConcurrency(items, limit, worker) {
  let found = null;
  let nextIdx = 0;
  const count = Math.min(limit, items.length);
  const runners = Array.from({ length: count }, async () => {
    while (!found && nextIdx < items.length) {
      const idx = nextIdx++;
      const res = await worker(items[idx]);
      if (res) {
        found = res;
        return;
      }
    }
  });
  await Promise.all(runners);
  return found;
}

api.post('/validate', async (req, res) => {
  try {
    const { brand, player_id, server_id, zone_id, username, steam_login, account_id, user_id, login, uid } = req.body || {};
    if (!brand || typeof brand !== 'string') {
      return res.status(400).json({ error: 'brand required' });
    }
    const targetId = player_id || steam_login || account_id || user_id || login || uid || '';
    if (isTelegramBrand(brand)) {
      const target = username || targetId;
      if (!target) return res.status(400).json({ error: 'username required' });
      const r = await verifyTelegramRecipient(brand, target);
      return res.json(r);
    }
    const resolvedPlayerId = String(targetId || username || '').trim();
    if (!resolvedPlayerId) {
      return res.status(400).json({ error: 'ID yoki login kiriting' });
    }
    const baseBody = { player_id: resolvedPlayerId };
    const srv = server_id || zone_id;
    if (srv) baseBody.server_id = String(srv).trim();
    if (username) baseBody.username = String(username).trim();

    let catalogBrands = [];
    try {
      const cat = await getCatalog();
      catalogBrands = cat?.brands || [];
    } catch {}
    const brandBySlug = new Map(catalogBrands.map((b) => [String(b.slug || '').toLowerCase(), b]));
    const primaryMeta = brandBySlug.get(brand.toLowerCase()) || { slug: brand, name: brand, region: null };

    // 1. Check the selected brand/region first (fast path)
    let primaryRes = null;
    try {
      primaryRes = await yupay.validatePlayer({ brand, ...baseBody });
    } catch (e) {
      primaryRes = { status: 'error', reason: e.message };
    }
    if (primaryRes && primaryRes.status === 'valid') {
      return res.json({
        ...primaryRes,
        matched_brand: primaryMeta.slug,
        matched_brand_name: primaryMeta.name || primaryMeta.slug,
        matched_region: primaryMeta.region || null,
        from_other_region: false,
      });
    }

    // 2. Fallback: search suggested_brands + ALL sibling regions for this game family
    const siblings = getSiblingRegionBrands(catalogBrands, brand);
    const suggested = Array.isArray(primaryRes?.suggested_brands) ? primaryRes.suggested_brands : [];
    const queue = [];
    const seenSlugs = new Set([brand.toLowerCase()]);

    for (const sg of suggested) {
      const s = String(sg || '').toLowerCase();
      if (!s || seenSlugs.has(s) || SKIP_VALIDATE_RE.test(s)) continue;
      seenSlugs.add(s);
      const m = brandBySlug.get(s);
      queue.push({ slug: m?.slug || sg, name: m?.name || sg, region: m?.region || null });
    }
    for (const sb of siblings) {
      const s = String(sb.slug || '').toLowerCase();
      if (seenSlugs.has(s)) continue;
      seenSlugs.add(s);
      queue.push(sb);
    }

    const candidates = queue.slice(0, 20);
    const searchedRegions = [primaryMeta.region || primaryMeta.slug];
    for (const c of candidates) {
      const label = c.region || c.slug;
      if (!searchedRegions.includes(label)) searchedRegions.push(label);
    }

    if (candidates.length > 0) {
      const match = await runWithConcurrency(candidates, 5, async (cand) => {
        try {
          const cr = await yupay.validatePlayer({ brand: cand.slug, ...baseBody });
          if (cr && cr.status === 'valid') {
            return {
              ...cr,
              matched_brand: cand.slug,
              matched_brand_name: cand.name || cand.slug,
              matched_region: cand.region || null,
              from_other_region: true,
              searched_regions: searchedRegions,
            };
          }
        } catch {}
        return null;
      });
      if (match) return res.json(match);
    }

    res.json({
      ...(primaryRes || { status: 'invalid', name: null }),
      searched_regions: searchedRegions,
    });
  } catch (e) { res.status(e.status || 500).json({ error: e.message, data: e.data }); }
});

function toTwoDecimals(val) {
  if (val === undefined || val === null || val === '') return undefined;
  const n = Number(val);
  if (!Number.isFinite(n)) return undefined;
  return Number((Math.round((n + Number.EPSILON) * 100) / 100).toFixed(2));
}

const DONE_ORDER_STATUSES = new Set(['delivered', 'completed']);
const activeOrderPolls = new Set();

async function maybeNotifyOrderSuccess(localOrder, nextStatus) {
  if (!localOrder || localOrder.notified_done) return false;
  const st = String(nextStatus || localOrder.status || '').toLowerCase();
  if (!DONE_ORDER_STATUSES.has(st)) return false;
  db.updateOrder(localOrder.merchant_order_id, { notified_done: true });
  localOrder.notified_done = true;
  const sent = await notifyUserOrderSuccess(localOrder, { rate: getEffectivePricing().usd_rate });
  if (!sent) {
    // Allow retry if user bot was temporarily unavailable
    db.updateOrder(localOrder.merchant_order_id, { notified_done: false });
    localOrder.notified_done = false;
  }
  await db.flushWrites();
  return sent;
}

function scheduleOrderCompletionPoll(merchantOrderId) {
  const mid = String(merchantOrderId || '');
  if (!mid || activeOrderPolls.has(mid)) return;
  activeOrderPolls.add(mid);
  const delays = [6000, 18000, 45000];
  let idx = 0;
  const tick = async () => {
    try {
      const local = db.getOrderByMerchantId(mid);
      if (!local || local.notified_done) {
        activeOrderPolls.delete(mid);
        return;
      }
      const r = await yupay.getOrder(mid);
      db.updateOrder(mid, {
        status: r.status,
        failure_reason: r.failure_reason || null,
        delivery_json: r.delivery ? JSON.stringify(r.delivery) : null,
      });
      const st = String(r.status || '').toLowerCase();
      if (DONE_ORDER_STATUSES.has(st)) {
        await maybeNotifyOrderSuccess(local, st);
        activeOrderPolls.delete(mid);
        return;
      }
      if (st.includes('fail') || st.includes('cancel') || st.includes('refund')) {
        activeOrderPolls.delete(mid);
        return;
      }
    } catch {}
    idx++;
    if (idx < delays.length) {
      const timer = setTimeout(tick, delays[idx]);
      if (typeof timer.unref === 'function') timer.unref();
    } else {
      activeOrderPolls.delete(mid);
    }
  };
  const first = setTimeout(tick, delays[0]);
  if (typeof first.unref === 'function') first.unref();
}

api.post('/order', async (req, res) => {
  const user = getUser(req);
  if (!user) return res.status(401).json({ error: 'Unauthorized: open via Telegram' });
  try {
    const { sku_id, brand_slug, product_name, sku_name, quantity, amount_usd, expected_price, fulfillment_data, promo_code } = req.body || {};
    let validatedPromo = null;
    if (promo_code && String(promo_code).trim()) {
      const check = db.validatePromoCode(promo_code);
      if (!check.valid) {
        return res.status(400).json({ error: check.error, reason: check.reason });
      }
      validatedPromo = check;
    }

    const merchant_order_id = `ZV-${user.id}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
    const body = { merchant_order_id, sku_id, fulfillment_data: fulfillment_data || {} };
    if (quantity != null) body.quantity = quantity;
    const normAmt = toTwoDecimals(amount_usd);
    if (normAmt !== undefined) body.amount_usd = normAmt;

    // Always use YuPay's live wholesale SKU price for expected_price (never the admin's retail override or profit markup).
    let rawSku = await findCatalogSku(sku_id);
    if (!rawSku) rawSku = await findCatalogSku(sku_id, { fresh: true });
    const yupayExpected = computeYupayExpectedPrice(rawSku, { quantity, amount_usd: normAmt });
    if (yupayExpected !== undefined) {
      body.expected_price = yupayExpected;
    } else {
      const normFallback = toTwoDecimals(expected_price);
      if (normFallback !== undefined) body.expected_price = normFallback;
    }

    let r;
    try {
      r = await yupay.createOrder(body);
    } catch (firstErr) {
      if (!isPriceMovedError(firstErr)) throw firstErr;
      const freshSku = await findCatalogSku(sku_id, { fresh: true });
      const errPrice = toTwoDecimals(
        firstErr?.data?.current_price_usd ?? firstErr?.data?.price_usd ?? firstErr?.data?.expected_price
      );
      const retryPrice = computeYupayExpectedPrice(freshSku, { quantity, amount_usd: normAmt }) ?? errPrice;
      if (retryPrice !== undefined) {
        body.expected_price = retryPrice;
      } else {
        delete body.expected_price;
      }
      r = await yupay.createOrder(body);
    }

    const override = db.getPriceOverride(sku_id);
    const pricing = getEffectivePricing();
    const retailBeforePromoUzs = computeRetailUzs({
      brandSlug: brand_slug,
      rawSku: rawSku || { kind: normAmt !== undefined ? 'amount' : 'fixed', price_usd: r.price_usd },
      override,
      quantity,
      amount_usd: normAmt,
      pricing,
    });
    const discountPct = validatedPromo ? validatedPromo.discount_percent : 0;
    const finalPriceUzs = validatedPromo
      ? Math.max(0, Math.round(retailBeforePromoUzs * (1 - discountPct / 100)))
      : retailBeforePromoUzs;

    if (validatedPromo) {
      db.incrementPromoUsage(validatedPromo.code);
    }

    db.upsertUser({ id: user.id, username: user.username, first_name: user.first_name, last_name: user.last_name });
    const savedOrder = db.saveOrder({
      telegram_user_id: user.id,
      merchant_order_id: r.merchant_order_id,
      order_id: r.order_id,
      sku_id: r.sku_id,
      brand_slug,
      product_name,
      sku_name,
      price_usd: r.price_usd,
      promo_code: validatedPromo ? validatedPromo.code : null,
      discount_percent: discountPct,
      final_price_uzs: finalPriceUzs,
      status: r.status,
    });
    const st = String(r.status || '').toLowerCase();
    if (DONE_ORDER_STATUSES.has(st)) {
      maybeNotifyOrderSuccess(savedOrder, st).catch(() => {});
    } else if (!st.includes('fail') && !st.includes('cancel')) {
      scheduleOrderCompletionPoll(savedOrder.merchant_order_id);
    }
    res.json({
      ...r,
      merchant_order_id: r.merchant_order_id,
      promo_code: validatedPromo ? validatedPromo.code : null,
      discount_percent: discountPct,
      final_price_uzs: finalPriceUzs,
    });
  } catch (e) { res.status(e.status || 500).json({ error: e.message, data: e.data }); }
});

api.get('/order/:id', async (req, res) => {
  const user = getUser(req);
  if (!user) return res.status(401).json({ error: 'Unauthorized' });
  const local = db.getOrderByMerchantId(req.params.id);
  if (local && local.telegram_user_id !== Number(user.id) && !admin.isAdmin(user.id)) {
    return res.status(403).json({ error: 'Forbidden' });
  }
  try {
    const r = await yupay.getOrder(req.params.id);
    if (local) {
      db.updateOrder(req.params.id, {
        status: r.status,
        failure_reason: r.failure_reason || null,
        delivery_json: r.delivery ? JSON.stringify(r.delivery) : null,
      });
      await maybeNotifyOrderSuccess(local, r.status);
    }
    res.json(r);
  } catch (e) { res.status(e.status || 500).json({ error: e.message, data: e.data }); }
});

api.get('/orders', (req, res) => {
  const user = getUser(req);
  if (!user) return res.status(401).json({ error: 'Unauthorized' });
  const rows = db.getOrdersByUser(user.id, 50);
  res.json(rows.map(r => ({
    ...r,
    delivery: r.delivery_json ? JSON.parse(r.delivery_json) : null,
  })));
});

api.post('/topup/receipt', async (req, res) => {
  const user = getUser(req);
  if (!user) return res.status(401).json({ error: 'Unauthorized' });
  const { amount, image_base64 } = req.body || {};
  const amountUzs = Number(amount);
  if (!Number.isFinite(amountUzs) || amountUzs <= 0) {
    return res.status(400).json({ error: 'valid positive amount required' });
  }
  if (!image_base64 || typeof image_base64 !== 'string') {
    return res.status(400).json({ error: 'image required' });
  }
  try {
    const raw = image_base64.trim();
    const mimeMatch = raw.match(/^data:image\/([a-z0-9.+-]+);base64,/i);
    let ext = 'jpg';
    if (mimeMatch) {
      const subtype = mimeMatch[1].toLowerCase();
      const allowed = { jpeg: 'jpg', jpg: 'jpg', png: 'png', webp: 'webp', gif: 'gif', heic: 'heic', heif: 'heif', bmp: 'bmp' };
      if (!allowed[subtype]) {
        return res.status(400).json({ error: 'unsupported image format' });
      }
      ext = allowed[subtype];
    }
    const base64 = (mimeMatch ? raw.slice(mimeMatch[0].length) : raw).replace(/\s+/g, '');
    const buf = Buffer.from(base64, 'base64');
    if (!buf.length || buf.length > 5 * 1024 * 1024) {
      return res.status(400).json({ error: 'image must be under 5MB' });
    }
    const uploadsDir = path.resolve(process.cwd(), 'uploads');
    fs.mkdirSync(uploadsDir, { recursive: true });
    const filename = `receipt_${Number(user.id)}_${Date.now()}.${ext}`;
    const filePath = path.resolve(uploadsDir, filename);
    if (!filePath.startsWith(uploadsDir + path.sep)) {
      return res.status(400).json({ error: 'invalid file path' });
    }
    fs.writeFileSync(filePath, buf);

    const amountUsd = Number((amountUzs / UZS_RATE).toFixed(4));
    db.upsertUser({ id: user.id, username: user.username, first_name: user.first_name, last_name: user.last_name });
    const receipt = db.saveTopupReceipt({
      telegram_user_id: user.id,
      user_name: `${user.first_name || ''} ${user.last_name || ''}`.trim() || user.username || 'User',
      amount_uzs: amountUzs,
      amount_usd: amountUsd,
      file_path: filePath,
    });
    const notifyRes = await notifyAdminsNewReceipt({ receipt, photoBuffer: buf });
    res.json({ ok: true, id: receipt.id, file: filename, notified: notifyRes.delivered });
  } catch (e) { res.status(500).json({ error: e.message }); }
});

api.get('/balance', (req, res) => {
  const user = getUser(req);
  if (!user) return res.status(401).json({ error: 'Unauthorized' });
  db.upsertUser({ id: user.id, username: user.username, first_name: user.first_name, last_name: user.last_name });
  res.json({ balance_usd: db.getUserBalance(user.id) });
});

api.get('/user/lang', (req, res) => {
  const user = getUser(req);
  if (!user) return res.status(401).json({ error: 'Unauthorized' });
  res.json({ lang: db.getUserLang(user.id) });
});

api.post('/user/lang', (req, res) => {
  const user = getUser(req);
  if (!user) return res.status(401).json({ error: 'Unauthorized' });
  const lang = normalizeLang(req.body?.lang);
  db.upsertUser({ id: user.id, username: user.username, first_name: user.first_name, last_name: user.last_name, lang });
  db.setUserLang(user.id, lang);
  res.json({ ok: true, lang });
});

// ---- Online Chat (Mini App <-> Admin Bot) ----
const chatLastSentAt = new Map();

api.get('/chat/messages', (req, res) => {
  const user = getUser(req);
  if (!user) return res.status(401).json({ error: 'Unauthorized' });
  const rows = db.getChatMessages(user.id, 50);
  res.json({ messages: rows });
});

api.post('/chat/send', async (req, res) => {
  const user = getUser(req);
  if (!user) return res.status(401).json({ error: 'Unauthorized' });
  const raw = typeof req.body?.text === 'string' ? req.body.text : '';
  const text = raw.trim();
  if (!text) return res.status(400).json({ error: 'Message text required' });
  if (text.length > 1500) return res.status(400).json({ error: 'Message is too long (max 1500 chars)' });

  const now = Date.now();
  const prev = chatLastSentAt.get(Number(user.id)) || 0;
  if (now - prev < 1000) {
    return res.status(429).json({ error: 'Please wait a moment before sending again' });
  }
  chatLastSentAt.set(Number(user.id), now);

  try {
    db.upsertUser({ id: user.id, username: user.username, first_name: user.first_name, last_name: user.last_name });
    const fullName = `${user.first_name || ''} ${user.last_name || ''}`.trim() || user.username || 'User';
    const message = db.saveChatMessage({
      telegram_user_id: user.id,
      user_name: fullName,
      username: user.username || null,
      direction: 'user',
      text,
    });
    await db.flushWrites();
    const notifyRes = await notifyAdminsChatMessage({ message, username: user.username });
    res.json({ ok: true, message, notified: notifyRes.delivered });
  } catch (e) {
    res.status(500).json({ error: e.message });
  }
});

// ---- Admin endpoints ----
function requireAdmin(req, res) {
  const user = getUser(req);
  if (!user) { res.status(401).json({ error: 'Unauthorized' }); return null; }
  if (!admin.isAdmin(user.id)) { res.status(403).json({ error: 'Forbidden: admin only' }); return null; }
  return user;
}

api.get('/admin/check', (req, res) => {
  const user = getUser(req);
  res.json({ is_admin: !!(user && admin.isAdmin(user.id)) });
});

api.get('/admin/stats', (req, res) => {
  if (!requireAdmin(req, res)) return;
  res.json({
    users: db.countUsers(),
    orders: db.countOrders(),
    revenue_usd: db.revenueUsd(),
    by_status: db.ordersByStatus(),
  });
});

api.get('/admin/users', (req, res) => {
  if (!requireAdmin(req, res)) return;
  const rows = db.getAllUsers(100);
  res.json(rows);
});

api.get('/admin/orders', (req, res) => {
  if (!requireAdmin(req, res)) return;
  const rows = db.getAllOrders(100);
  res.json(rows.map(r => ({
    ...r,
    delivery: r.delivery_json ? JSON.parse(r.delivery_json) : null,
  })));
});

api.post('/admin/order/:id/refresh', async (req, res) => {
  if (!requireAdmin(req, res)) return;
  try {
    const r = await yupay.getOrder(req.params.id);
    const local = db.getOrderByMerchantId(req.params.id);
    if (local) {
      db.updateOrder(req.params.id, {
        status: r.status,
        failure_reason: r.failure_reason || null,
        delivery_json: r.delivery ? JSON.stringify(r.delivery) : null,
      });
      await maybeNotifyOrderSuccess(local, r.status);
    }
    res.json(r);
  } catch (e) { res.status(e.status || 500).json({ error: e.message, data: e.data }); }
});

api.get('/admin/products', async (req, res) => {
  if (!requireAdmin(req, res)) return;
  try {
    const c = await getCatalog();
    const overrides = db.getPriceOverridesMap();
    const list = [];
    for (const b of c.brands) {
      for (const p of b.products) {
        for (const s of p.skus) {
          const ov = overrides[s.sku_id];
          const eff = applyOverride(s, ov);
          list.push({
            brand_slug: b.slug,
            brand_name: b.name,
            product_name: p.name,
            product_kind: p.kind,
            sku_id: s.sku_id,
            sku_name: s.name,
            sku_kind: s.kind,
            price_usd: eff.price_usd,
            unit_price_usd: eff.unit_price_usd,
            retail_price_usd: s.retail_price_usd,
            has_override: !!ov,
          });
        }
      }
    }
    res.json(list);
  } catch (e) { res.status(e.status || 500).json({ error: e.message }); }
});

api.post('/admin/product/price', (req, res) => {
  if (!requireAdmin(req, res)) return;
  const { sku_id, price_usd, unit_price_usd } = req.body || {};
  if (!sku_id) return res.status(400).json({ error: 'sku_id required' });
  db.setPriceOverride(sku_id, price_usd, unit_price_usd);
  res.json({ ok: true });
});

api.delete('/admin/product/price/:sku_id', (req, res) => {
  if (!requireAdmin(req, res)) return;
  db.deletePriceOverride(req.params.sku_id);
  res.json({ ok: true });
});

api.post('/admin/balance/add', (req, res) => {
  if (!requireAdmin(req, res)) return;
  const { telegram_id, amount } = req.body || {};
  if (!telegram_id || amount == null) return res.status(400).json({ error: 'telegram_id and amount required' });
  const amt = Number(amount);
  if (!isFinite(amt)) return res.status(400).json({ error: 'invalid amount' });
  const newBal = db.addUserBalance(Number(telegram_id), amt);
  res.json({ telegram_id: Number(telegram_id), balance_usd: newBal });
});

api.get('/admin/balance/:id', (req, res) => {
  if (!requireAdmin(req, res)) return;
  res.json({ telegram_id: Number(req.params.id), balance_usd: db.getUserBalance(Number(req.params.id)) });
});

// ---- Admin Promocodes & Pricing ----
api.get('/admin/pricing', (req, res) => {
  if (!requireAdmin(req, res)) return;
  res.json(getEffectivePricing());
});

api.post('/admin/pricing', async (req, res) => {
  if (!requireAdmin(req, res)) return;
  const { usd_rate, steam_markup_percent, steam_min_profit_uzs } = req.body || {};
  const saved = db.setPricingSettings({ usd_rate, steam_markup_percent, steam_min_profit_uzs });
  await db.flushWrites();
  res.json({ ok: true, pricing: saved });
});

api.get('/admin/promos', (req, res) => {
  if (!requireAdmin(req, res)) return;
  res.json({ promos: db.getAllPromos() });
});

api.post('/admin/promos', async (req, res) => {
  const adminUser = requireAdmin(req, res);
  if (!adminUser) return;
  const { code, discount_percent, duration_minutes, expires_at, max_uses } = req.body || {};
  const cleanCode = String(code || '').trim().toUpperCase().replace(/[^A-Z0-9_-]/g, '');
  if (cleanCode.length < 2 || cleanCode.length > 32) {
    return res.status(400).json({ error: 'Kod 2–32 belgi bo\'lishi kerak (harf/raqam)' });
  }
  const disc = Number(discount_percent);
  if (!Number.isFinite(disc) || disc < 1 || disc > 90) {
    return res.status(400).json({ error: 'Chegirma 1% dan 90% gacha bo\'lishi kerak' });
  }
  let expIso = null;
  if (expires_at) {
    const dt = new Date(expires_at);
    if (!Number.isNaN(dt.getTime()) && dt.getTime() > Date.now()) {
      expIso = dt.toISOString();
    }
  }
  if (!expIso) {
    const mins = Number(duration_minutes);
    if (!Number.isFinite(mins) || mins < 1 || mins > 525600) {
      return res.status(400).json({ error: 'Amal qilish vaqtini kiriting (kamida 1 daqiqa)' });
    }
    expIso = new Date(Date.now() + mins * 60 * 1000).toISOString();
  }
  const saved = db.savePromo({
    code: cleanCode,
    discount_percent: Math.round(disc),
    expires_at: expIso,
    max_uses: Number.isFinite(Number(max_uses)) ? Math.max(0, Math.floor(Number(max_uses))) : 0,
    created_by: adminUser.id,
    active: true,
  });
  if (!saved) return res.status(400).json({ error: 'Promokodni saqlab bo\'lmadi' });
  await db.flushWrites();
  res.json({ ok: true, promo: saved });
});

api.post('/admin/promos/:code/toggle', async (req, res) => {
  if (!requireAdmin(req, res)) return;
  const updated = db.togglePromo(req.params.code);
  if (!updated) return res.status(404).json({ error: 'Promokod topilmadi' });
  await db.flushWrites();
  res.json({ ok: true, promo: updated });
});

api.delete('/admin/promos/:code', async (req, res) => {
  if (!requireAdmin(req, res)) return;
  db.deletePromo(req.params.code);
  await db.flushWrites();
  res.json({ ok: true });
});

// ---- Top Donators (1..100) & Customer Reviews ----
const reviewRateLimit = new Map();

api.get('/top-donators', (req, res) => {
  const limit = Math.max(1, Math.min(100, Number(req.query.limit) || 100));
  const result = db.getTopDonators(limit);
  res.json(result);
});

api.get('/reviews', (req, res) => {
  const limit = Math.max(1, Math.min(100, Number(req.query.limit) || 50));
  const list = db.getReviews(limit);
  res.json({ reviews: list, total: db.countReviews() });
});

api.get('/reviews/eligibility', async (req, res) => {
  const user = getUser(req);
  if (!user) return res.json({ can_review: false, reason: 'unauthorized', error: 'Telegram orqali kiring', orders: [] });
  if (!db.isMongoConnected() && process.env.MONGODB_URI) {
    await db.initMongo();
  }
  const orderId = req.query.order_id ? String(req.query.order_id).trim() : null;
  const check = db.canUserReview(user.id, orderId);
  const avail = db.getReviewableOrders(user.id).map((o) => ({
    merchant_order_id: o.merchant_order_id,
    sku_name: o.sku_name || o.product_name || o.sku_id,
    created_at: o.created_at,
  }));
  res.json({
    can_review: check.ok,
    reason: check.ok ? null : check.reason,
    error: check.ok ? null : check.error,
    order_id: check.ok ? check.order_id : null,
    orders: avail,
  });
});

api.post('/reviews', async (req, res) => {
  const user = getUser(req);
  if (!user) return res.status(401).json({ error: 'Unauthorized: open via Telegram' });
  const text = String(req.body?.text || '').trim();
  const rating = Math.max(1, Math.min(5, Math.round(Number(req.body?.rating) || 5)));
  const requestedOrderId = req.body?.order_id ? String(req.body.order_id).trim().slice(0, 80) : null;
  if (text.length < 2) return res.status(400).json({ error: 'Izoh kamida 2 ta belgi bo\'lishi kerak' });
  if (text.length > 500) return res.status(400).json({ error: 'Izoh 500 belgidan oshmasligi kerak' });

  const now = Date.now();
  const lastAt = reviewRateLimit.get(Number(user.id)) || 0;
  if (now - lastAt < 8000) {
    return res.status(429).json({ error: 'Iltimos, biroz kuting va qayta urinib ko\'ring' });
  }

  if (!db.isMongoConnected() && process.env.MONGODB_URI) {
    await db.initMongo();
  }
  const eligibility = db.canUserReview(user.id, requestedOrderId);
  if (!eligibility.ok) {
    return res.status(403).json({ error: eligibility.error, reason: eligibility.reason });
  }
  reviewRateLimit.set(Number(user.id), now);

  const userName = `${user.first_name || ''} ${user.last_name || ''}`.trim() || user.username || 'Mijoz';
  db.upsertUser({ id: user.id, username: user.username, first_name: user.first_name, last_name: user.last_name });
  const review = db.saveReview({
    telegram_user_id: user.id,
    user_name: userName,
    username: user.username || null,
    rating,
    text,
    order_id: eligibility.order_id,
    source: 'app',
  });
  await db.flushWrites();
  res.json({ ok: true, review });
});

api.delete('/admin/reviews/:id', async (req, res) => {
  if (!requireAdmin(req, res)) return;
  const ok = db.deleteReview(req.params.id);
  if (!ok) return res.status(404).json({ error: 'Izoh topilmadi' });
  await db.flushWrites();
  res.json({ ok: true });
});

app.use('/api', api);

// static mini app
app.use(express.static(path.join(__dirname, '..', 'public')));

// SPA fallback
app.use((req, res, next) => {
  if (req.path.startsWith('/api')) return next();
  if (req.method !== 'GET') return next();
  res.sendFile(path.join(__dirname, '..', 'public', 'index.html'));
});

const PORT = Number(process.env.PORT) || 3000;
app.listen(PORT, '0.0.0.0', () => console.log(`Server listening on http://0.0.0.0:${PORT}`));

module.exports = app;