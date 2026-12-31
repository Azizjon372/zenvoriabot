const Database = require('better-sqlite3');
const path = require('path');
const db = new Database(path.join(process.cwd(), 'data.db'));

db.exec(`
CREATE TABLE IF NOT EXISTS users (
  telegram_id INTEGER PRIMARY KEY,
  username TEXT,
  first_name TEXT,
  last_name TEXT,
  balance_usd REAL DEFAULT 0,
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
CREATE TABLE IF NOT EXISTS price_overrides (
  sku_id TEXT PRIMARY KEY,
  price_usd TEXT,
  unit_price_usd TEXT,
  updated_at TEXT DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_orders_user ON orders(telegram_user_id);
CREATE TABLE IF NOT EXISTS topup_receipts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  telegram_user_id INTEGER,
  amount_usd REAL,
  file_path TEXT,
  created_at TEXT DEFAULT (datetime('now'))
);
`);
// Migrations for older databases
try { db.exec('ALTER TABLE users ADD COLUMN balance_usd REAL DEFAULT 0'); } catch (e) {}

module.exports = {
  upsertUser(u) {
    db.prepare(`INSERT INTO users (telegram_id, username, first_name, last_name)
      VALUES (?,?,?,?) ON CONFLICT(telegram_id) DO UPDATE SET username=excluded.username, first_name=excluded.first_name, last_name=excluded.last_name`)
      .run(u.id, u.username || null, u.first_name || null, u.last_name || null);
  },
  saveOrder(o) {
    db.prepare(`INSERT INTO orders (telegram_user_id, merchant_order_id, order_id, sku_id, brand_slug, product_name, sku_name, price_usd, status, failure_reason, delivery_json)
      VALUES (?,?,?,?,?,?,?,?,?,?,?)`)
      .run(o.telegram_user_id, o.merchant_order_id, o.order_id || null, o.sku_id, o.brand_slug, o.product_name, o.sku_name, o.price_usd, o.status || 'paid', o.failure_reason || null, o.delivery_json || null);
  },
  updateOrder(merchant_order_id, patch) {
    const fields = [];
    const vals = [];
    for (const [k, v] of Object.entries(patch)) { fields.push(`${k}=?`); vals.push(v); }
    fields.push('updated_at=datetime(\'now\')');
    vals.push(merchant_order_id);
    db.prepare(`UPDATE orders SET ${fields.join(',')} WHERE merchant_order_id=?`).run(...vals);
  },
  getOrdersByUser(tid, limit = 50) {
    return db.prepare('SELECT * FROM orders WHERE telegram_user_id=? ORDER BY id DESC LIMIT ?').all(tid, limit);
  },
  getAllOrders(limit = 100) {
    return db.prepare('SELECT * FROM orders ORDER BY id DESC LIMIT ?').all(limit);
  },
  getOrderByMerchantId(mid) {
    return db.prepare('SELECT * FROM orders WHERE merchant_order_id=?').get(mid);
  },
  getAllUsers(limit = 100) {
    return db.prepare('SELECT * FROM users ORDER BY created_at DESC LIMIT ?').all(limit);
  },
  getUser(id) {
    return db.prepare('SELECT * FROM users WHERE telegram_id=?').get(id);
  },
  countUsers() {
    return db.prepare('SELECT COUNT(*) c FROM users').get().c;
  },
  countOrders() {
    return db.prepare('SELECT COUNT(*) c FROM orders').get().c;
  },
  ordersByStatus() {
    return db.prepare('SELECT status, COUNT(*) c FROM orders GROUP BY status').all();
  },
  revenueUsd() {
    const r = db.prepare("SELECT COALESCE(SUM(CAST(price_usd AS REAL)),0) s FROM orders WHERE status IN ('delivered','paid','completed')").get();
    return r ? r.s : 0;
  },
  recentUsers(limit = 10) {
    return db.prepare('SELECT * FROM users ORDER BY created_at DESC LIMIT ?').all(limit);
  },
  getUserBalance(id) {
    const r = db.prepare('SELECT balance_usd FROM users WHERE telegram_id=?').get(id);
    return r ? Number(r.balance_usd || 0) : 0;
  },
  addUserBalance(id, amount) {
    db.prepare(`INSERT INTO users (telegram_id, balance_usd) VALUES (?, ?)
      ON CONFLICT(telegram_id) DO UPDATE SET balance_usd = COALESCE(balance_usd,0) + ?`).run(id, amount, amount);
    return this.getUserBalance(id);
  },
  setUserBalance(id, amount) {
    db.prepare(`INSERT INTO users (telegram_id, balance_usd) VALUES (?, ?)
      ON CONFLICT(telegram_id) DO UPDATE SET balance_usd = ?`).run(id, amount, amount);
    return this.getUserBalance(id);
  },
  saveTopupReceipt(r) {
    db.prepare('INSERT INTO topup_receipts (telegram_user_id, amount_usd, file_path) VALUES (?,?,?)').run(r.telegram_user_id, r.amount_usd, r.file_path);
  },
  getTopupReceipts(limit = 50) {
    return db.prepare('SELECT * FROM topup_receipts ORDER BY id DESC LIMIT ?').all(limit);
  },
  getPriceOverrides() {
    return db.prepare('SELECT * FROM price_overrides').all();
  },
  getPriceOverridesMap() {
    const rows = db.prepare('SELECT * FROM price_overrides').all();
    const m = {};
    for (const r of rows) m[r.sku_id] = r;
    return m;
  },
  setPriceOverride(sku_id, price_usd, unit_price_usd) {
    db.prepare(`INSERT INTO price_overrides (sku_id, price_usd, unit_price_usd, updated_at)
      VALUES (?,?,?,datetime('now'))
      ON CONFLICT(sku_id) DO UPDATE SET price_usd=excluded.price_usd, unit_price_usd=excluded.unit_price_usd, updated_at=datetime('now')`)
      .run(sku_id, price_usd == null ? null : String(price_usd), unit_price_usd == null ? null : String(unit_price_usd));
  },
  deletePriceOverride(sku_id) {
    db.prepare('DELETE FROM price_overrides WHERE sku_id=?').run(sku_id);
  },
};