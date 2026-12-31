import sqlite3
import os
import config

DB_PATH = os.path.join(os.getcwd(), "data.db")


class DB:
    def __init__(self):
        self.conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init()

    def _init(self):
        self.conn.executescript("""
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
        """)
        try:
            self.conn.execute("ALTER TABLE users ADD COLUMN balance_usd REAL DEFAULT 0")
        except Exception:
            pass
        self.conn.commit()

    def _rows(self, cur):
        return [dict(r) for r in cur.fetchall()]

    def _one(self, cur):
        r = cur.fetchone()
        return dict(r) if r else None

    def upsert_user(self, u):
        self.conn.execute(
            """INSERT INTO users (telegram_id, username, first_name, last_name)
               VALUES (?,?,?,?) ON CONFLICT(telegram_id) DO UPDATE SET
               username=excluded.username, first_name=excluded.first_name, last_name=excluded.last_name""",
            (u["id"], u.get("username"), u.get("first_name"), u.get("last_name")),
        )
        self.conn.commit()

    def save_order(self, o):
        self.conn.execute(
            """INSERT INTO orders (telegram_user_id, merchant_order_id, order_id, sku_id, brand_slug, product_name, sku_name, price_usd, status, failure_reason, delivery_json)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (o["telegram_user_id"], o["merchant_order_id"], o.get("order_id"), o.get("sku_id"), o.get("brand_slug"),
             o.get("product_name"), o.get("sku_name"), o.get("price_usd"), o.get("status", "paid"),
             o.get("failure_reason"), o.get("delivery_json")),
        )
        self.conn.commit()

    def update_order(self, merchant_order_id, patch):
        fields = []
        vals = []
        for k, v in patch.items():
            fields.append(f"{k}=?")
            vals.append(v)
        fields.append("updated_at=datetime('now')")
        vals.append(merchant_order_id)
        self.conn.execute(f"UPDATE orders SET {','.join(fields)} WHERE merchant_order_id=?", vals)
        self.conn.commit()

    def get_orders_by_user(self, tid, limit=50):
        cur = self.conn.execute("SELECT * FROM orders WHERE telegram_user_id=? ORDER BY id DESC LIMIT ?", (tid, limit))
        return self._rows(cur)

    def get_all_orders(self, limit=100):
        cur = self.conn.execute("SELECT * FROM orders ORDER BY id DESC LIMIT ?", (limit,))
        return self._rows(cur)

    def get_order_by_merchant_id(self, mid):
        cur = self.conn.execute("SELECT * FROM orders WHERE merchant_order_id=?", (mid,))
        return self._one(cur)

    def get_all_users(self, limit=100):
        cur = self.conn.execute("SELECT * FROM users ORDER BY created_at DESC LIMIT ?", (limit,))
        return self._rows(cur)

    def get_user(self, uid):
        cur = self.conn.execute("SELECT * FROM users WHERE telegram_id=?", (uid,))
        return self._one(cur)

    def count_users(self):
        return self.conn.execute("SELECT COUNT(*) c FROM users").fetchone()["c"]

    def count_orders(self):
        return self.conn.execute("SELECT COUNT(*) c FROM orders").fetchone()["c"]

    def orders_by_status(self):
        cur = self.conn.execute("SELECT status, COUNT(*) c FROM orders GROUP BY status")
        return self._rows(cur)

    def revenue_usd(self):
        r = self.conn.execute("SELECT COALESCE(SUM(CAST(price_usd AS REAL)),0) s FROM orders WHERE status IN ('delivered','paid','completed')").fetchone()
        return r["s"] if r else 0

    def get_user_balance(self, uid):
        r = self.conn.execute("SELECT balance_usd FROM users WHERE telegram_id=?", (uid,)).fetchone()
        return float(r["balance_usd"] or 0) if r else 0.0

    def add_user_balance(self, uid, amount):
        self.conn.execute(
            """INSERT INTO users (telegram_id, balance_usd) VALUES (?, ?)
               ON CONFLICT(telegram_id) DO UPDATE SET balance_usd = COALESCE(balance_usd,0) + ?""",
            (uid, amount, amount),
        )
        self.conn.commit()
        return self.get_user_balance(uid)

    def set_user_balance(self, uid, amount):
        self.conn.execute(
            """INSERT INTO users (telegram_id, balance_usd) VALUES (?, ?)
               ON CONFLICT(telegram_id) DO UPDATE SET balance_usd = ?""",
            (uid, amount, amount),
        )
        self.conn.commit()
        return self.get_user_balance(uid)

    def save_topup_receipt(self, r):
        self.conn.execute(
            "INSERT INTO topup_receipts (telegram_user_id, amount_usd, file_path) VALUES (?,?,?)",
            (r["telegram_user_id"], r.get("amount_usd", 0), r.get("file_path")),
        )
        self.conn.commit()

    def get_topup_receipts(self, limit=50):
        cur = self.conn.execute("SELECT * FROM topup_receipts ORDER BY id DESC LIMIT ?", (limit,))
        return self._rows(cur)

    def get_price_overrides(self):
        cur = self.conn.execute("SELECT * FROM price_overrides")
        return self._rows(cur)

    def get_price_overrides_map(self):
        rows = self.get_price_overrides()
        return {r["sku_id"]: r for r in rows}

    def set_price_override(self, sku_id, price_usd, unit_price_usd):
        self.conn.execute(
            """INSERT INTO price_overrides (sku_id, price_usd, unit_price_usd, updated_at)
               VALUES (?,?,?,datetime('now'))
               ON CONFLICT(sku_id) DO UPDATE SET price_usd=excluded.price_usd, unit_price_usd=excluded.unit_price_usd, updated_at=datetime('now')""",
            (sku_id, None if price_usd is None else str(price_usd),
             None if unit_price_usd is None else str(unit_price_usd)),
        )
        self.conn.commit()

    def delete_price_override(self, sku_id):
        self.conn.execute("DELETE FROM price_overrides WHERE sku_id=?", (sku_id,))
        self.conn.commit()


db = DB()