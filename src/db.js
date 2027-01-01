// In-memory store replacing native better-sqlite3 for AI Studio runtime.
// Data persists for the lifetime of the server process only.
console.warn('[AI Studio] Using in-memory database (better-sqlite3 replaced). Data resets on restart.');

const users = new Map(); // telegram_id -> user row
const orders = []; // order rows (with incrementing id)
const ordersByMerchantId = new Map(); // merchant_order_id -> order row
const priceOverrides = new Map(); // sku_id -> override row
const topupReceipts = []; // receipt rows
const receiptsById = new Map(); // id -> receipt row

let nextOrderId = 1;
let nextReceiptId = 1;

function nowIso() {
  return new Date().toISOString();
}

module.exports = {
  upsertUser(u) {
    const id = Number(u.id);
    const existing = users.get(id);
    if (existing) {
      existing.username = u.username ?? existing.username ?? null;
      existing.first_name = u.first_name ?? existing.first_name ?? null;
      existing.last_name = u.last_name ?? existing.last_name ?? null;
      if (u.lang) existing.lang = u.lang;
      return existing;
    }
    const row = {
      telegram_id: id,
      username: u.username || null,
      first_name: u.first_name || null,
      last_name: u.last_name || null,
      balance_usd: 0,
      lang: u.lang || 'uz',
      created_at: nowIso(),
    };
    users.set(id, row);
    return row;
  },
  getUserLang(id) {
    const u = users.get(Number(id));
    return (u && u.lang) || 'uz';
  },
  setUserLang(id, lang) {
    const key = Number(id);
    const u = users.get(key);
    if (u) {
      u.lang = lang;
      return lang;
    }
    users.set(key, {
      telegram_id: key,
      username: null,
      first_name: null,
      last_name: null,
      balance_usd: 0,
      lang,
      created_at: nowIso(),
    });
    return lang;
  },
  saveOrder(o) {
    const ts = nowIso();
    const row = {
      id: nextOrderId++,
      telegram_user_id: Number(o.telegram_user_id),
      merchant_order_id: o.merchant_order_id,
      order_id: o.order_id || null,
      sku_id: o.sku_id,
      brand_slug: o.brand_slug || null,
      product_name: o.product_name || null,
      sku_name: o.sku_name || null,
      price_usd: o.price_usd == null ? null : String(o.price_usd),
      status: o.status || 'paid',
      failure_reason: o.failure_reason || null,
      delivery_json: o.delivery_json || null,
      created_at: ts,
      updated_at: ts,
    };
    orders.push(row);
    ordersByMerchantId.set(row.merchant_order_id, row);
    return row;
  },
  updateOrder(merchant_order_id, patch) {
    const row = ordersByMerchantId.get(merchant_order_id);
    if (!row) return;
    for (const [k, v] of Object.entries(patch)) {
      if (k !== 'id' && k !== 'merchant_order_id') {
        row[k] = v;
      }
    }
    row.updated_at = nowIso();
  },
  getOrdersByUser(tid, limit = 50) {
    const id = Number(tid);
    return orders
      .filter((o) => o.telegram_user_id === id)
      .slice(-limit)
      .reverse();
  },
  getAllOrders(limit = 100) {
    return orders.slice(-limit).reverse();
  },
  getOrderByMerchantId(mid) {
    return ordersByMerchantId.get(mid) || undefined;
  },
  getAllUsers(limit = 100) {
    return Array.from(users.values())
      .sort((a, b) => (b.created_at || '').localeCompare(a.created_at || ''))
      .slice(0, limit);
  },
  getUser(id) {
    return users.get(Number(id));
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
    const u = users.get(Number(id));
    return u ? Number(u.balance_usd || 0) : 0;
  },
  addUserBalance(id, amount) {
    const key = Number(id);
    const delta = Number(amount);
    const u = users.get(key);
    if (u) {
      u.balance_usd = Number((Number(u.balance_usd || 0) + delta).toFixed(6));
      return u.balance_usd;
    }
    users.set(key, {
      telegram_id: key,
      username: null,
      first_name: null,
      last_name: null,
      balance_usd: Number(delta.toFixed(6)),
      lang: 'uz',
      created_at: nowIso(),
    });
    return Number(delta.toFixed(6));
  },
  setUserBalance(id, amount) {
    const key = Number(id);
    const val = Number(amount);
    const u = users.get(key);
    if (u) {
      u.balance_usd = val;
      return u.balance_usd;
    }
    users.set(key, {
      telegram_id: key,
      username: null,
      first_name: null,
      last_name: null,
      balance_usd: val,
      lang: 'uz',
      created_at: nowIso(),
    });
    return val;
  },
  saveTopupReceipt(r) {
    const row = {
      id: nextReceiptId++,
      telegram_user_id: Number(r.telegram_user_id),
      user_name: r.user_name || '',
      amount_uzs: Number(r.amount_uzs) || 0,
      amount_usd: Number(r.amount_usd) || 0,
      file_path: r.file_path || null,
      file_id: r.file_id || null,
      status: r.status || 'pending',
      reviewed_by: null,
      reviewed_at: null,
      created_at: nowIso(),
    };
    topupReceipts.push(row);
    receiptsById.set(row.id, row);
    return row;
  },
  getTopupReceipt(id) {
    return receiptsById.get(Number(id)) || null;
  },
  updateTopupReceipt(id, patch) {
    const row = receiptsById.get(Number(id));
    if (!row) return null;
    for (const [k, v] of Object.entries(patch)) {
      if (k !== 'id') row[k] = v;
    }
    return row;
  },
  getTopupReceipts(limit = 50) {
    return topupReceipts.slice(-limit).reverse();
  },
  getPendingReceipts(limit = 20) {
    return topupReceipts.filter((r) => r.status === 'pending').slice(-limit).reverse();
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
    return priceOverrides.get(sku_id) || null;
  },
  getPriceOverridesMap() {
    const m = {};
    for (const [skuId, row] of priceOverrides.entries()) {
      m[skuId] = row;
    }
    return m;
  },
  setPriceOverride(sku_id, price_usd, unit_price_usd) {
    priceOverrides.set(sku_id, {
      sku_id,
      price_usd: price_usd == null ? null : String(price_usd),
      unit_price_usd: unit_price_usd == null ? null : String(unit_price_usd),
      updated_at: nowIso(),
    });
  },
  deletePriceOverride(sku_id) {
    priceOverrides.delete(sku_id);
  },
};