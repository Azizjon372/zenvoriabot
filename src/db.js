const { MongoClient } = require('mongodb');

const users = new Map(); // telegram_id -> user row
const orders = []; // order rows (with incrementing id)
const ordersByMerchantId = new Map(); // merchant_order_id -> order row
const priceOverrides = new Map(); // sku_id -> override row
const topupReceipts = []; // receipt rows
const receiptsById = new Map(); // id -> receipt row
const chatMessages = []; // chat message rows
const reviews = []; // customer review rows
const promocodes = new Map(); // CODE -> promo row
const DEFAULT_PRICING = {
  usd_rate: 12800,
  steam_markup_percent: 4,
  steam_min_profit_uzs: 3000,
};
let pricingSettings = { ...DEFAULT_PRICING };

let nextOrderId = 1;
let nextReceiptId = 1;
let nextChatId = 1;
let nextReviewId = 1;

let mongoClient = null;
let mongoDb = null;
let mongoDbName = null;
let mongoReady = false;
let lastMongoError = null;
let lastMongoWriteError = null;
let mongoInitPromise = null;
let lastInitAttemptAt = 0;
let lastSyncAt = 0;
let syncPromise = null;
let syncTimer = null;
const pendingWrites = [];
const inFlightWrites = new Set();

function sanitizeErrorMsg(err) {
  return String(err?.message || err || 'unknown')
    .replace(/mongodb(\+srv)?:\/\/[^\s'"]+/gi, '[URI]')
    .replace(/:\/\/[^@\s]+@/g, '://[REDACTED]@')
    .slice(0, 200);
}

const ORDER_PATCH_ALLOWLIST = new Set([
  'order_id',
  'sku_id',
  'brand_slug',
  'product_name',
  'sku_name',
  'price_usd',
  'status',
  'failure_reason',
  'delivery_json',
  'notified_done',
]);

const RECEIPT_PATCH_ALLOWLIST = new Set([
  'status',
  'reviewed_by',
  'reviewed_at',
  'file_path',
  'file_id',
]);

function nowIso() {
  return new Date().toISOString();
}

function safeStr(val, fallback = null) {
  if (val === undefined || val === null) return fallback;
  return String(val);
}

function safeNum(val, fallback = 0) {
  const n = Number(val);
  return Number.isFinite(n) ? n : fallback;
}

function extractDbName(uri) {
  try {
    const cleaned = String(uri || '').trim();
    const afterProto = cleaned.split('://')[1] || '';
    const slashIdx = afterProto.indexOf('/');
    if (slashIdx === -1) return process.env.MONGODB_DB || 'zenvoria';
    const pathPart = afterProto.slice(slashIdx + 1).split('?')[0].trim();
    return pathPart || process.env.MONGODB_DB || 'zenvoria';
  } catch {
    return process.env.MONGODB_DB || 'zenvoria';
  }
}

function stripMongoId(doc) {
  if (!doc || typeof doc !== 'object') return doc;
  const { _id, ...rest } = doc;
  return rest;
}

function persistAsync(label, fn) {
  if (!mongoReady || !mongoDb) {
    if (process.env.MONGODB_URI && pendingWrites.length < 500) {
      pendingWrites.push({ label, fn });
    }
    return;
  }
  let p;
  p = Promise.resolve()
    .then(fn)
    .then(() => {
      lastMongoWriteError = null;
    })
    .catch((err) => {
      const code = err?.code ? ` (${err.code})` : '';
      lastMongoWriteError = `${err?.name || 'Error'}${code}`;
      console.error(`[db] MongoDB write failed (${label}):`, sanitizeErrorMsg(err));
    })
    .finally(() => {
      inFlightWrites.delete(p);
    });
  inFlightWrites.add(p);
}

function flushPendingWrites() {
  if (!mongoReady || !mongoDb || !pendingWrites.length) return;
  const queued = pendingWrites.splice(0, pendingWrites.length);
  for (const item of queued) {
    persistAsync(item.label, item.fn);
  }
}

async function flushWrites() {
  if (mongoReady && mongoDb && pendingWrites.length) {
    flushPendingWrites();
  }
  if (inFlightWrites.size) {
    await Promise.allSettled(Array.from(inFlightWrites));
  }
}

function normalizeMongoUri(raw) {
  let uri = String(raw || '').trim();
  if ((uri.startsWith('"') && uri.endsWith('"')) || (uri.startsWith("'") && uri.endsWith("'"))) {
    uri = uri.slice(1, -1).trim();
  }
  return uri;
}

async function hydrateFromMongo() {
  if (!mongoDb) return;
  const [uDocs, oDocs, pDocs, rDocs, cDocs, revDocs, promoDocs, settingsDocs] = await Promise.all([
    mongoDb.collection('users').find({}).toArray(),
    mongoDb.collection('orders').find({}).sort({ id: 1 }).toArray(),
    mongoDb.collection('price_overrides').find({}).toArray(),
    mongoDb.collection('topup_receipts').find({}).sort({ id: 1 }).toArray(),
    mongoDb.collection('chat_messages').find({}).sort({ id: 1 }).toArray(),
    mongoDb.collection('reviews').find({}).sort({ id: 1 }).toArray(),
    mongoDb.collection('promocodes').find({}).toArray(),
    mongoDb.collection('settings').find({}).toArray(),
  ]);

  users.clear();
  for (const d of uDocs) {
    const row = stripMongoId(d);
    row.telegram_id = safeNum(row.telegram_id);
    row.balance_usd = safeNum(row.balance_usd);
    row.lang = safeStr(row.lang, 'uz');
    users.set(row.telegram_id, row);
  }

  orders.length = 0;
  ordersByMerchantId.clear();
  let maxOrderId = 0;
  for (const d of oDocs) {
    const row = stripMongoId(d);
    row.id = safeNum(row.id);
    if (row.id > maxOrderId) maxOrderId = row.id;
    orders.push(row);
    if (row.merchant_order_id) ordersByMerchantId.set(String(row.merchant_order_id), row);
  }
  nextOrderId = maxOrderId + 1;

  priceOverrides.clear();
  for (const d of pDocs) {
    const row = stripMongoId(d);
    if (row.sku_id) priceOverrides.set(String(row.sku_id), row);
  }

  topupReceipts.length = 0;
  receiptsById.clear();
  let maxReceiptId = 0;
  for (const d of rDocs) {
    const row = stripMongoId(d);
    row.id = safeNum(row.id);
    if (row.id > maxReceiptId) maxReceiptId = row.id;
    topupReceipts.push(row);
    receiptsById.set(row.id, row);
  }
  nextReceiptId = maxReceiptId + 1;

  chatMessages.length = 0;
  let maxChatId = 0;
  for (const d of cDocs) {
    const row = stripMongoId(d);
    row.id = safeNum(row.id);
    row.telegram_user_id = safeNum(row.telegram_user_id);
    if (row.id > maxChatId) maxChatId = row.id;
    chatMessages.push(row);
  }
  nextChatId = maxChatId + 1;

  reviews.length = 0;
  let maxReviewId = 0;
  for (const d of revDocs) {
    const row = stripMongoId(d);
    row.id = safeNum(row.id);
    row.telegram_user_id = safeNum(row.telegram_user_id);
    row.rating = Math.max(1, Math.min(5, Math.round(safeNum(row.rating, 5))));
    if (row.id > maxReviewId) maxReviewId = row.id;
    reviews.push(row);
  }
  nextReviewId = maxReviewId + 1;

  promocodes.clear();
  for (const d of promoDocs) {
    const row = stripMongoId(d);
    const code = String(row.code || '').trim().toUpperCase();
    if (!code) continue;
    promocodes.set(code, {
      ...row,
      code,
      discount_percent: Math.max(1, Math.min(90, safeNum(row.discount_percent, 0))),
      max_uses: Math.max(0, Math.floor(safeNum(row.max_uses, 0))),
      used_count: Math.max(0, Math.floor(safeNum(row.used_count, 0))),
      active: row.active !== false,
    });
  }

  const pSetting = settingsDocs.find((d) => d && d.key === 'pricing');
  if (pSetting) {
    pricingSettings = {
      usd_rate: Math.max(1000, safeNum(pSetting.usd_rate, DEFAULT_PRICING.usd_rate)),
      steam_markup_percent: Math.max(0, Math.min(100, safeNum(pSetting.steam_markup_percent, DEFAULT_PRICING.steam_markup_percent))),
      steam_min_profit_uzs: Math.max(0, Math.floor(safeNum(pSetting.steam_min_profit_uzs, DEFAULT_PRICING.steam_min_profit_uzs))),
    };
  }
  lastSyncAt = Date.now();
}

async function syncFromMongo({ force = false } = {}) {
  if (!mongoReady || !mongoDb) return false;
  if (pendingWrites.length > 0 || inFlightWrites.size > 0) return false;
  if (!force && Date.now() - lastSyncAt < 5000) return true;
  if (syncPromise) return syncPromise;
  syncPromise = hydrateFromMongo()
    .then(() => true)
    .catch((err) => {
      console.error('[db] MongoDB sync failed:', sanitizeErrorMsg(err));
      return false;
    })
    .finally(() => {
      syncPromise = null;
    });
  return syncPromise;
}

async function initMongo() {
  const uri = normalizeMongoUri(process.env.MONGODB_URI);
  if (!uri) {
    lastMongoError = 'MONGODB_URI_NOT_SET';
    console.warn('[db] MONGODB_URI not set — running with in-memory store. Data resets on restart.');
    return false;
  }
  if (!uri.startsWith('mongodb://') && !uri.startsWith('mongodb+srv://')) {
    lastMongoError = 'INVALID_URI_SCHEME';
    console.error('[db] MONGODB_URI must start with mongodb:// or mongodb+srv://');
    return false;
  }
  if (mongoReady) return true;
  if (mongoInitPromise) return mongoInitPromise;
  if (lastInitAttemptAt && Date.now() - lastInitAttemptAt < 5000) return false;
  lastInitAttemptAt = Date.now();

  mongoInitPromise = (async () => {
  try {
    mongoClient = new MongoClient(uri, {
      serverSelectionTimeoutMS: 10000,
      connectTimeoutMS: 10000,
    });
    await mongoClient.connect();
    await mongoClient.db('admin').command({ ping: 1 });
    const dbName = extractDbName(uri);
    mongoDb = mongoClient.db(dbName);
    mongoDbName = dbName;

    // Ensure indexes for fast, conflict-free queries
    await Promise.all([
      mongoDb.collection('users').createIndex({ telegram_id: 1 }, { unique: true }),
      mongoDb.collection('orders').createIndex({ merchant_order_id: 1 }, { unique: true }),
      mongoDb.collection('orders').createIndex({ telegram_user_id: 1, id: -1 }),
      mongoDb.collection('price_overrides').createIndex({ sku_id: 1 }, { unique: true }),
      mongoDb.collection('topup_receipts').createIndex({ id: 1 }, { unique: true }),
      mongoDb.collection('topup_receipts').createIndex({ status: 1, id: -1 }),
      mongoDb.collection('chat_messages').createIndex({ id: 1 }, { unique: true }),
      mongoDb.collection('chat_messages').createIndex({ telegram_user_id: 1, id: 1 }),
      mongoDb.collection('reviews').createIndex({ id: 1 }, { unique: true }),
      mongoDb.collection('reviews').createIndex({ created_at: -1 }),
      mongoDb.collection('promocodes').createIndex({ code: 1 }, { unique: true }),
      mongoDb.collection('settings').createIndex({ key: 1 }, { unique: true }),
    ]);

    // Hydrate in-memory cache from MongoDB so all existing synchronous reads stay fast
    await hydrateFromMongo();

    mongoReady = true;
    lastMongoError = null;
    flushPendingWrites();
    if (!syncTimer) {
      syncTimer = setInterval(() => {
        syncFromMongo().catch(() => {});
      }, 20000);
      if (typeof syncTimer.unref === 'function') syncTimer.unref();
    }
    console.log(
      `[db] Connected to MongoDB (${dbName}) — loaded ${users.size} users, ${orders.length} orders, ${topupReceipts.length} receipts, ${priceOverrides.size} price overrides.`
    );
    return true;
  } catch (err) {
    const rawMsg = sanitizeErrorMsg(err);
    const code = err?.code ? ` (${err.code})` : '';
    const name = err?.name || 'Error';
    if (/alert number 80|tlsv1 alert internal error/i.test(rawMsg)) {
      lastMongoError = 'IP_NOT_WHITELISTED';
      console.error('[db] MongoDB Atlas rejected the TLS handshake (SSL alert 80). Add 0.0.0.0/0 in MongoDB Atlas → Network Access → IP Access List.');
    } else if (/auth(entication)? failed|bad auth/i.test(rawMsg)) {
      lastMongoError = 'AUTH_FAILED';
      console.error('[db] MongoDB authentication failed. Check username and password in MONGODB_URI.');
    } else {
      lastMongoError = `${name}${code}`;
      console.error('[db] MongoDB connection failed — falling back to in-memory store:', `${name}${code}: ${rawMsg}`);
    }
    try { await mongoClient?.close(); } catch {}
    mongoClient = null;
    mongoDb = null;
    mongoReady = false;
    return false;
  } finally {
    mongoInitPromise = null;
  }
  })();
  return mongoInitPromise;
}

async function closeMongo() {
  if (syncTimer) {
    clearInterval(syncTimer);
    syncTimer = null;
  }
  await flushWrites().catch(() => {});
  if (mongoClient) {
    try { await mongoClient.close(); } catch {}
    mongoClient = null;
    mongoDb = null;
    mongoReady = false;
  }
}

function isMongoConnected() {
  return mongoReady;
}

function getLastMongoError() {
  return lastMongoError || lastMongoWriteError;
}

function getMongoMeta() {
  return {
    dbName: mongoDbName,
    pendingWrites: pendingWrites.length,
    writeError: lastMongoWriteError,
  };
}

module.exports = {
  initMongo,
  closeMongo,
  flushWrites,
  syncFromMongo,
  isMongoConnected,
  getLastMongoError,
  getMongoMeta,
  upsertUser(u) {
    const id = safeNum(u?.id);
    if (!id) return null;
    const username = u.username != null ? safeStr(u.username) : null;
    const first_name = u.first_name != null ? safeStr(u.first_name) : null;
    const last_name = u.last_name != null ? safeStr(u.last_name) : null;
    const lang = u.lang != null ? safeStr(u.lang, 'uz') : null;
    const existing = users.get(id);
    if (existing) {
      if (username !== null) existing.username = username;
      if (first_name !== null) existing.first_name = first_name;
      if (last_name !== null) existing.last_name = last_name;
      if (lang) existing.lang = lang;
      const patch = {};
      if (username !== null) patch.username = username;
      if (first_name !== null) patch.first_name = first_name;
      if (last_name !== null) patch.last_name = last_name;
      if (lang) patch.lang = lang;
      const updateDoc = {
        $setOnInsert: { balance_usd: 0, created_at: existing.created_at || nowIso() },
      };
      if (Object.keys(patch).length > 0) updateDoc.$set = patch;
      persistAsync('upsertUser:update', () =>
        mongoDb.collection('users').updateOne({ telegram_id: id }, updateDoc, { upsert: true })
      );
      return existing;
    }
    const row = {
      telegram_id: id,
      username,
      first_name,
      last_name,
      balance_usd: 0,
      lang: lang || 'uz',
      created_at: nowIso(),
    };
    users.set(id, row);
    persistAsync('upsertUser:insert', () =>
      mongoDb.collection('users').updateOne(
        { telegram_id: id },
        {
          $set: { username, first_name, last_name, lang: row.lang },
          $setOnInsert: { balance_usd: 0, created_at: row.created_at },
        },
        { upsert: true }
      )
    );
    return row;
  },
  getUserLang(id) {
    const u = users.get(safeNum(id));
    return (u && u.lang) || 'uz';
  },
  setUserLang(id, lang) {
    const key = safeNum(id);
    const code = safeStr(lang, 'uz');
    const u = users.get(key);
    if (u) {
      u.lang = code;
    } else {
      users.set(key, {
        telegram_id: key,
        username: null,
        first_name: null,
        last_name: null,
        balance_usd: 0,
        lang: code,
        created_at: nowIso(),
      });
    }
    persistAsync('setUserLang', () =>
      mongoDb.collection('users').updateOne(
        { telegram_id: key },
        {
          $set: { lang: code },
          $setOnInsert: { username: null, first_name: null, last_name: null, balance_usd: 0, created_at: nowIso() },
        },
        { upsert: true }
      )
    );
    return code;
  },
  saveOrder(o) {
    const ts = nowIso();
    const row = {
      id: nextOrderId++,
      telegram_user_id: safeNum(o.telegram_user_id),
      merchant_order_id: safeStr(o.merchant_order_id, ''),
      order_id: safeStr(o.order_id),
      sku_id: safeStr(o.sku_id, ''),
      brand_slug: safeStr(o.brand_slug),
      product_name: safeStr(o.product_name),
      sku_name: safeStr(o.sku_name),
      price_usd: o.price_usd == null ? null : safeStr(o.price_usd),
      promo_code: o.promo_code ? safeStr(o.promo_code).toUpperCase() : null,
      discount_percent: o.discount_percent != null ? safeNum(o.discount_percent, 0) : 0,
      final_price_uzs: o.final_price_uzs != null ? Math.round(safeNum(o.final_price_uzs, 0)) : null,
      status: safeStr(o.status, 'paid'),
      failure_reason: safeStr(o.failure_reason),
      delivery_json: safeStr(o.delivery_json),
      notified_done: !!o.notified_done,
      created_at: ts,
      updated_at: ts,
    };
    orders.push(row);
    ordersByMerchantId.set(row.merchant_order_id, row);
    persistAsync('saveOrder', () =>
      mongoDb.collection('orders').updateOne(
        { merchant_order_id: row.merchant_order_id },
        { $set: { ...row } },
        { upsert: true }
      )
    );
    return row;
  },
  updateOrder(merchant_order_id, patch) {
    const mid = safeStr(merchant_order_id, '');
    const row = ordersByMerchantId.get(mid);
    if (!row || !patch || typeof patch !== 'object') return;
    const safePatch = {};
    for (const [k, v] of Object.entries(patch)) {
      if (ORDER_PATCH_ALLOWLIST.has(k)) {
        safePatch[k] = v === undefined ? null : v;
        row[k] = safePatch[k];
      }
    }
    const ts = nowIso();
    row.updated_at = ts;
    safePatch.updated_at = ts;
    persistAsync('updateOrder', () =>
      mongoDb.collection('orders').updateOne({ merchant_order_id: mid }, { $set: safePatch })
    );
  },
  getOrdersByUser(tid, limit = 50) {
    const id = safeNum(tid);
    const lim = Math.max(1, Math.min(200, safeNum(limit, 50)));
    return orders
      .filter((o) => o.telegram_user_id === id)
      .slice(-lim)
      .reverse();
  },
  getAllOrders(limit = 100) {
    const lim = Math.max(1, Math.min(500, safeNum(limit, 100)));
    return orders.slice(-lim).reverse();
  },
  getOrderByMerchantId(mid) {
    return ordersByMerchantId.get(safeStr(mid, '')) || undefined;
  },
  getAllUsers(limit = 100) {
    const lim = Math.max(1, Math.min(10000, safeNum(limit, 100)));
    return Array.from(users.values())
      .sort((a, b) => (b.created_at || '').localeCompare(a.created_at || ''))
      .slice(0, lim);
  },
  getUser(id) {
    return users.get(safeNum(id));
  },
  countUsers() {
    return users.size;
  },
  countOrders() {
    return orders.length;
  },
  ordersByStatus() {
    const counts = new Map();
    for (const o of orders) {
      const key = o.status ?? null;
      counts.set(key, (counts.get(key) || 0) + 1);
    }
    return Array.from(counts.entries()).map(([status, c]) => ({ status, c }));
  },
  revenueUsd() {
    const valid = new Set(['delivered', 'paid', 'completed']);
    let sum = 0;
    for (const o of orders) {
      if (valid.has(o.status)) {
        const val = parseFloat(o.price_usd);
        if (Number.isFinite(val)) sum += val;
      }
    }
    return sum;
  },
  recentUsers(limit = 10) {
    return this.getAllUsers(limit);
  },
  getUserBalance(id) {
    const u = users.get(safeNum(id));
    return u ? safeNum(u.balance_usd) : 0;
  },
  addUserBalance(id, amount) {
    const key = safeNum(id);
    const delta = safeNum(amount);
    const u = users.get(key);
    let nextBal;
    if (u) {
      nextBal = Number((safeNum(u.balance_usd) + delta).toFixed(6));
      u.balance_usd = nextBal;
    } else {
      nextBal = Number(delta.toFixed(6));
      users.set(key, {
        telegram_id: key,
        username: null,
        first_name: null,
        last_name: null,
        balance_usd: nextBal,
        lang: 'uz',
        created_at: nowIso(),
      });
    }
    persistAsync('addUserBalance', () =>
      mongoDb.collection('users').updateOne(
        { telegram_id: key },
        {
          $inc: { balance_usd: delta },
          $setOnInsert: { username: null, first_name: null, last_name: null, lang: 'uz', created_at: nowIso() },
        },
        { upsert: true }
      )
    );
    return nextBal;
  },
  setUserBalance(id, amount) {
    const key = safeNum(id);
    const val = Number(safeNum(amount).toFixed(6));
    const u = users.get(key);
    if (u) {
      u.balance_usd = val;
    } else {
      users.set(key, {
        telegram_id: key,
        username: null,
        first_name: null,
        last_name: null,
        balance_usd: val,
        lang: 'uz',
        created_at: nowIso(),
      });
    }
    persistAsync('setUserBalance', () =>
      mongoDb.collection('users').updateOne(
        { telegram_id: key },
        {
          $set: { balance_usd: val },
          $setOnInsert: { username: null, first_name: null, last_name: null, lang: 'uz', created_at: nowIso() },
        },
        { upsert: true }
      )
    );
    return val;
  },
  saveTopupReceipt(r) {
    const row = {
      id: nextReceiptId++,
      telegram_user_id: safeNum(r.telegram_user_id),
      user_name: safeStr(r.user_name, ''),
      amount_uzs: safeNum(r.amount_uzs),
      amount_usd: safeNum(r.amount_usd),
      file_path: safeStr(r.file_path),
      file_id: safeStr(r.file_id),
      status: safeStr(r.status, 'pending'),
      reviewed_by: null,
      reviewed_at: null,
      created_at: nowIso(),
    };
    topupReceipts.push(row);
    receiptsById.set(row.id, row);
    persistAsync('saveTopupReceipt', async () => {
      const col = mongoDb.collection('topup_receipts');
      for (let attempt = 0; attempt < 5; attempt++) {
        try {
          await col.insertOne({ ...row });
          return;
        } catch (err) {
          if (err && err.code === 11000) {
            const last = await col.findOne({}, { sort: { id: -1 }, projection: { id: 1 } });
            const oldId = row.id;
            const freshId = (last && Number.isFinite(Number(last.id)) ? Number(last.id) : oldId) + 1;
            row.id = freshId;
            if (freshId >= nextReceiptId) nextReceiptId = freshId + 1;
            receiptsById.delete(oldId);
            receiptsById.set(freshId, row);
            continue;
          }
          throw err;
        }
      }
    });
    return row;
  },
  getTopupReceipt(id) {
    return receiptsById.get(safeNum(id)) || null;
  },
  updateTopupReceipt(id, patch) {
    const rid = safeNum(id);
    const row = receiptsById.get(rid);
    if (!row || !patch || typeof patch !== 'object') return null;
    const safePatch = {};
    for (const [k, v] of Object.entries(patch)) {
      if (RECEIPT_PATCH_ALLOWLIST.has(k)) {
        safePatch[k] = v === undefined ? null : v;
        row[k] = safePatch[k];
      }
    }
    persistAsync('updateTopupReceipt', () =>
      mongoDb.collection('topup_receipts').updateOne({ id: rid }, { $set: safePatch })
    );
    return row;
  },
  getTopupReceipts(limit = 50) {
    const lim = Math.max(1, Math.min(200, safeNum(limit, 50)));
    return topupReceipts.slice(-lim).reverse();
  },
  getPendingReceipts(limit = 20) {
    const lim = Math.max(1, Math.min(100, safeNum(limit, 20)));
    return topupReceipts.filter((r) => r.status === 'pending').slice(-lim).reverse();
  },
  countPendingReceipts() {
    let c = 0;
    for (const r of topupReceipts) if (r.status === 'pending') c++;
    return c;
  },
  getPriceOverrides() {
    return Array.from(priceOverrides.values());
  },
  getPriceOverride(sku_id) {
    return priceOverrides.get(safeStr(sku_id, '')) || null;
  },
  getPriceOverridesMap() {
    const m = {};
    for (const [skuId, row] of priceOverrides.entries()) {
      m[skuId] = row;
    }
    return m;
  },
  setPriceOverride(sku_id, price_usd, unit_price_usd) {
    const sid = safeStr(sku_id, '');
    if (!sid) return;
    const row = {
      sku_id: sid,
      price_usd: price_usd == null ? null : safeStr(price_usd),
      unit_price_usd: unit_price_usd == null ? null : safeStr(unit_price_usd),
      updated_at: nowIso(),
    };
    priceOverrides.set(sid, row);
    persistAsync('setPriceOverride', () =>
      mongoDb.collection('price_overrides').updateOne(
        { sku_id: sid },
        { $set: { ...row } },
        { upsert: true }
      )
    );
  },
  deletePriceOverride(sku_id) {
    const sid = safeStr(sku_id, '');
    if (!sid) return;
    priceOverrides.delete(sid);
    persistAsync('deletePriceOverride', () =>
      mongoDb.collection('price_overrides').deleteOne({ sku_id: sid })
    );
  },
  saveChatMessage(m) {
    const row = {
      id: nextChatId++,
      telegram_user_id: safeNum(m.telegram_user_id),
      user_name: safeStr(m.user_name, ''),
      username: m.username != null ? safeStr(m.username) : null,
      direction: m.direction === 'admin' ? 'admin' : 'user',
      text: safeStr(m.text, ''),
      admin_id: m.admin_id != null ? safeNum(m.admin_id) : null,
      created_at: nowIso(),
    };
    chatMessages.push(row);
    persistAsync('saveChatMessage', async () => {
      const col = mongoDb.collection('chat_messages');
      for (let attempt = 0; attempt < 5; attempt++) {
        try {
          await col.insertOne({ ...row });
          return;
        } catch (err) {
          if (err && err.code === 11000) {
            const last = await col.findOne({}, { sort: { id: -1 }, projection: { id: 1 } });
            const oldId = row.id;
            const freshId = (last && Number.isFinite(Number(last.id)) ? Number(last.id) : oldId) + 1;
            row.id = freshId;
            if (freshId >= nextChatId) nextChatId = freshId + 1;
            continue;
          }
          throw err;
        }
      }
    });
    return row;
  },
  getChatMessages(tid, limit = 50) {
    const id = safeNum(tid);
    const lim = Math.max(1, Math.min(200, safeNum(limit, 50)));
    return chatMessages.filter((m) => m.telegram_user_id === id).slice(-lim);
  },
  getPricingSettings() {
    return { ...pricingSettings };
  },
  setPricingSettings(patch = {}) {
    const next = {
      usd_rate: patch.usd_rate != null ? Math.max(1000, Math.round(safeNum(patch.usd_rate, pricingSettings.usd_rate))) : pricingSettings.usd_rate,
      steam_markup_percent: patch.steam_markup_percent != null ? Math.max(0, Math.min(100, Number(safeNum(patch.steam_markup_percent, pricingSettings.steam_markup_percent).toFixed(2)))) : pricingSettings.steam_markup_percent,
      steam_min_profit_uzs: patch.steam_min_profit_uzs != null ? Math.max(0, Math.round(safeNum(patch.steam_min_profit_uzs, pricingSettings.steam_min_profit_uzs))) : pricingSettings.steam_min_profit_uzs,
      updated_at: nowIso(),
    };
    pricingSettings = {
      usd_rate: next.usd_rate,
      steam_markup_percent: next.steam_markup_percent,
      steam_min_profit_uzs: next.steam_min_profit_uzs,
    };
    persistAsync('setPricingSettings', () =>
      mongoDb.collection('settings').updateOne(
        { key: 'pricing' },
        { $set: { key: 'pricing', ...next } },
        { upsert: true }
      )
    );
    return { ...pricingSettings };
  },
  getPromoByCode(rawCode) {
    const code = String(rawCode || '').trim().toUpperCase();
    if (!code) return null;
    return promocodes.get(code) || null;
  },
  getAllPromos() {
    const now = Date.now();
    return Array.from(promocodes.values())
      .map((p) => {
        const expMs = p.expires_at ? new Date(p.expires_at).getTime() : 0;
        const remainingSec = expMs > now ? Math.floor((expMs - now) / 1000) : 0;
        return {
          ...p,
          expired: !expMs || expMs <= now,
          remaining_sec: remainingSec,
        };
      })
      .sort((a, b) => String(b.created_at || '').localeCompare(String(a.created_at || '')));
  },
  savePromo(p) {
    const code = String(p?.code || '').trim().toUpperCase().replace(/[^A-Z0-9_-]/g, '');
    if (!code || code.length < 2 || code.length > 32) return null;
    const discount = Math.max(1, Math.min(90, Math.round(safeNum(p.discount_percent, 0))));
    const expDate = p.expires_at ? new Date(p.expires_at) : null;
    if (!expDate || Number.isNaN(expDate.getTime())) return null;
    const existing = promocodes.get(code);
    const row = {
      code,
      discount_percent: discount,
      expires_at: expDate.toISOString(),
      max_uses: Math.max(0, Math.floor(safeNum(p.max_uses, 0))),
      used_count: existing ? existing.used_count : 0,
      active: p.active !== undefined ? !!p.active : true,
      created_by: p.created_by != null ? safeNum(p.created_by) : (existing ? existing.created_by : null),
      created_at: existing ? existing.created_at : nowIso(),
      updated_at: nowIso(),
    };
    promocodes.set(code, row);
    persistAsync('savePromo', () =>
      mongoDb.collection('promocodes').updateOne(
        { code },
        { $set: { ...row } },
        { upsert: true }
      )
    );
    return row;
  },
  togglePromo(rawCode) {
    const code = String(rawCode || '').trim().toUpperCase();
    const row = promocodes.get(code);
    if (!row) return null;
    row.active = !row.active;
    row.updated_at = nowIso();
    persistAsync('togglePromo', () =>
      mongoDb.collection('promocodes').updateOne(
        { code },
        { $set: { active: row.active, updated_at: row.updated_at } }
      )
    );
    return { ...row };
  },
  deletePromo(rawCode) {
    const code = String(rawCode || '').trim().toUpperCase();
    if (!code) return false;
    const existed = promocodes.delete(code);
    persistAsync('deletePromo', () =>
      mongoDb.collection('promocodes').deleteOne({ code })
    );
    return existed;
  },
  validatePromoCode(rawCode) {
    const code = String(rawCode || '').trim().toUpperCase();
    if (!code) return { valid: false, reason: 'empty', error: 'Promokod kiriting' };
    const row = promocodes.get(code);
    if (!row) return { valid: false, reason: 'not_found', error: 'Bunday promokod topilmadi' };
    if (!row.active) return { valid: false, reason: 'inactive', error: 'Promokod faol emas' };
    const expMs = row.expires_at ? new Date(row.expires_at).getTime() : 0;
    const now = Date.now();
    if (!expMs || expMs <= now) return { valid: false, reason: 'expired', error: 'Promokod muddati tugagan' };
    if (row.max_uses > 0 && row.used_count >= row.max_uses) {
      return { valid: false, reason: 'limit_reached', error: 'Promokod limiti tugagan' };
    }
    return {
      valid: true,
      code: row.code,
      discount_percent: row.discount_percent,
      expires_at: row.expires_at,
      remaining_sec: Math.floor((expMs - now) / 1000),
      max_uses: row.max_uses,
      used_count: row.used_count,
    };
  },
  incrementPromoUsage(rawCode) {
    const code = String(rawCode || '').trim().toUpperCase();
    const row = promocodes.get(code);
    if (!row) return;
    row.used_count = (row.used_count || 0) + 1;
    row.updated_at = nowIso();
    persistAsync('incrementPromoUsage', () =>
      mongoDb.collection('promocodes').updateOne(
        { code },
        { $inc: { used_count: 1 }, $set: { updated_at: row.updated_at } }
      )
    );
  },
  getTopDonators(limit = 100) {
    const lim = Math.max(1, Math.min(100, safeNum(limit, 100)));
    const valid = new Set(['delivered', 'paid', 'completed']);
    const rate = safeNum(pricingSettings.usd_rate, DEFAULT_PRICING.usd_rate);
    const agg = new Map();
    for (const o of orders) {
      if (!valid.has(o.status)) continue;
      const uid = safeNum(o.telegram_user_id);
      if (!uid) continue;
      let uzs = 0;
      if (o.final_price_uzs != null && safeNum(o.final_price_uzs, 0) > 0) {
        uzs = Math.round(safeNum(o.final_price_uzs, 0));
      } else {
        const usd = parseFloat(o.price_usd);
        if (Number.isFinite(usd) && usd > 0) uzs = Math.round(usd * rate);
      }
      if (uzs <= 0) continue;
      const cur = agg.get(uid) || { telegram_user_id: uid, total_uzs: 0, orders_count: 0 };
      cur.total_uzs += uzs;
      cur.orders_count += 1;
      agg.set(uid, cur);
    }
    const list = Array.from(agg.values())
      .sort((a, b) => b.total_uzs - a.total_uzs || b.orders_count - a.orders_count)
      .slice(0, lim)
      .map((item, idx) => {
        const u = users.get(item.telegram_user_id);
        const fullName = u ? `${u.first_name || ''} ${u.last_name || ''}`.trim() : '';
        const display = fullName || (u?.username ? `@${u.username}` : `Foydalanuvchi #${String(item.telegram_user_id).slice(-4)}`);
        return {
          rank: idx + 1,
          telegram_user_id: item.telegram_user_id,
          name: display,
          username: u?.username || null,
          total_uzs: item.total_uzs,
          orders_count: item.orders_count,
        };
      });
    return { donators: list, total_donators: agg.size };
  },
  saveReview(r) {
    const cleanText = safeStr(r.text, '').trim().slice(0, 500);
    if (!cleanText) return null;
    const row = {
      id: nextReviewId++,
      telegram_user_id: safeNum(r.telegram_user_id),
      user_name: safeStr(r.user_name, '').trim() || 'Mijoz',
      username: r.username != null ? safeStr(r.username) : null,
      rating: Math.max(1, Math.min(5, Math.round(safeNum(r.rating, 5)))),
      text: cleanText,
      order_id: r.order_id != null ? safeStr(r.order_id) : null,
      source: r.source === 'bot' ? 'bot' : 'app',
      created_at: nowIso(),
    };
    reviews.push(row);
    persistAsync('saveReview', async () => {
      const col = mongoDb.collection('reviews');
      for (let attempt = 0; attempt < 5; attempt++) {
        try {
          await col.insertOne({ ...row });
          return;
        } catch (err) {
          if (err && err.code === 11000) {
            const last = await col.findOne({}, { sort: { id: -1 }, projection: { id: 1 } });
            const oldId = row.id;
            const freshId = (last && Number.isFinite(Number(last.id)) ? Number(last.id) : oldId) + 1;
            row.id = freshId;
            if (freshId >= nextReviewId) nextReviewId = freshId + 1;
            continue;
          }
          throw err;
        }
      }
    });
    return row;
  },
  getReviews(limit = 50) {
    const lim = Math.max(1, Math.min(200, safeNum(limit, 50)));
    return reviews.slice(-lim).reverse();
  },
  countReviews() {
    return reviews.length;
  },
  deleteReview(id) {
    const rid = safeNum(id);
    const idx = reviews.findIndex((x) => x.id === rid);
    if (idx === -1) return false;
    reviews.splice(idx, 1);
    persistAsync('deleteReview', () =>
      mongoDb.collection('reviews').deleteOne({ id: rid })
    );
    return true;
  },
  getReviewableOrders(telegramUserId) {
    const uid = safeNum(telegramUserId);
    if (!uid) return [];
    const done = new Set(['delivered', 'completed']);
    const reviewedOrderIds = new Set(
      reviews
        .filter((r) => r.telegram_user_id === uid && r.order_id)
        .map((r) => String(r.order_id))
    );
    return orders
      .filter((o) => o.telegram_user_id === uid && done.has(String(o.status || '').toLowerCase()) && !reviewedOrderIds.has(String(o.merchant_order_id)))
      .slice()
      .reverse();
  },
  canUserReview(telegramUserId, orderId = null) {
    const uid = safeNum(telegramUserId);
    if (!uid) return { ok: false, reason: 'unauthorized', error: 'Telegram orqali kiring' };
    const done = new Set(['delivered', 'completed']);
    const targetId = orderId ? String(orderId).trim() : '';
    if (targetId) {
      const ord = ordersByMerchantId.get(targetId);
      if (!ord || ord.telegram_user_id !== uid) {
        return { ok: false, reason: 'not_found', error: 'Faqat muvaffaqiyatli tushgan o\'z buyurtmangizga izoh qoldirishingiz mumkin.' };
      }
      if (!done.has(String(ord.status || '').toLowerCase())) {
        return { ok: false, reason: 'not_delivered', error: 'Bu donat hali tushmagan. Donat tushgandan keyin izoh qoldira olasiz.' };
      }
      const exists = reviews.some((r) => r.telegram_user_id === uid && String(r.order_id || '') === targetId);
      if (exists) {
        return { ok: false, reason: 'already_reviewed', error: 'Bu buyurtma uchun izoh allaqachon qoldirilgan.' };
      }
      return { ok: true, order_id: targetId, order: ord };
    }
    const available = this.getReviewableOrders(uid);
    if (!available.length) {
      const hasAnyDone = orders.some((o) => o.telegram_user_id === uid && done.has(String(o.status || '').toLowerCase()));
      return hasAnyDone
        ? { ok: false, reason: 'already_reviewed', error: 'Barcha tushgan donatlaringiz uchun izoh qoldirgansiz. Yangi donatdan keyin yana yozishingiz mumkin.' }
        : { ok: false, reason: 'no_completed_order', error: 'Izoh qoldirish uchun avval kamida bitta donatingiz muvaffaqiyatli tushgan bo\'lishi kerak.' };
    }
    return { ok: true, order_id: available[0].merchant_order_id, order: available[0], orders: available };
  },
};
