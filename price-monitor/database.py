import sqlite3
import os
import json
import logging
from datetime import datetime, timedelta

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

DB_DIR = os.path.join(os.path.dirname(__file__), 'data')
DB_PATH = os.path.join(DB_DIR, 'price_monitor.db')

os.makedirs(DB_DIR, exist_ok=True)

SQL_CREATE_TABLES = '''
CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    model TEXT NOT NULL,
    category TEXT DEFAULT '',
    target_price REAL DEFAULT 0,
    max_price REAL DEFAULT 0,
    is_active INTEGER DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS price_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL,
    platform TEXT NOT NULL,
    title TEXT DEFAULT '',
    price REAL DEFAULT 0,
    coupon_price REAL DEFAULT 0,
    sales INTEGER DEFAULT 0,
    shop TEXT DEFAULT '',
    is_used INTEGER DEFAULT 0,
    is_refurbished INTEGER DEFAULT 0,
    is_overseas INTEGER DEFAULT 0,
    scraped_at TEXT NOT NULL,
    FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS price_drops (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL,
    platform TEXT NOT NULL,
    old_price REAL DEFAULT 0,
    new_price REAL DEFAULT 0,
    drop_amount REAL DEFAULT 0,
    drop_percent REAL DEFAULT 0,
    title TEXT DEFAULT '',
    shop TEXT DEFAULT '',
    logged_at TEXT NOT NULL,
    notified INTEGER DEFAULT 0,
    FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS schedule_config (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    interval_hours REAL DEFAULT 3,
    is_running INTEGER DEFAULT 0,
    last_run_at TEXT,
    next_run_at TEXT
);

CREATE TABLE IF NOT EXISTS system_config (
    key TEXT PRIMARY KEY,
    value TEXT
);

CREATE INDEX IF NOT EXISTS idx_price_records_product ON price_records(product_id);
CREATE INDEX IF NOT EXISTS idx_price_records_time ON price_records(scraped_at);
CREATE INDEX IF NOT EXISTS idx_price_drops_product ON price_drops(product_id);
CREATE INDEX IF NOT EXISTS idx_price_drops_time ON price_drops(logged_at);
'''


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    conn = get_conn()
    try:
        conn.executescript(SQL_CREATE_TABLES)
        conn.commit()
        cur = conn.execute("SELECT COUNT(*) FROM schedule_config")
        if cur.fetchone()[0] == 0:
            conn.execute(
                "INSERT INTO schedule_config (interval_hours, is_running) VALUES (3, 0)")
            conn.commit()
        logger.info('database initialized')
    finally:
        conn.close()


def clean_old_data(days=90):
    cutoff = (datetime.now() - timedelta(days=days)).strftime('%Y-%m-%d %H:%M:%S')
    conn = get_conn()
    try:
        cur = conn.execute("DELETE FROM price_records WHERE scraped_at < ?", (cutoff,))
        deleted_records = cur.rowcount
        cur = conn.execute("DELETE FROM price_drops WHERE logged_at < ?", (cutoff,))
        deleted_drops = cur.rowcount
        conn.commit()
        if deleted_records > 0 or deleted_drops > 0:
            logger.info(f'cleanup: removed {deleted_records} records, {deleted_drops} drops older than {days} days')
    finally:
        conn.close()


# ====== Products ======

def add_product(name, model, category='', target_price=0, max_price=0):
    now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    conn = get_conn()
    try:
        cur = conn.execute(
            "INSERT INTO products (name, model, category, target_price, max_price, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (name.strip(), model.strip(), category.strip(), target_price, max_price, now, now))
        conn.commit()
        pid = cur.lastrowid
        logger.info(f'product added: {name} ({model}) id={pid}')
        return pid
    finally:
        conn.close()


def batch_add_products(models):
    pids = []
    for m in models:
        name = m.get('name', m.get('model', ''))
        model = m.get('model', name)
        category = m.get('category', '')
        target = float(m.get('target_price', 0))
        max_p = float(m.get('max_price', 0))
        pid = add_product(name, model, category, target, max_p)
        pids.append(pid)
    return pids


def get_all_products(active_only=True):
    conn = get_conn()
    try:
        if active_only:
            rows = conn.execute(
                "SELECT * FROM products WHERE is_active=1 ORDER BY created_at DESC").fetchall()
        else:
            rows = conn.execute("SELECT * FROM products ORDER BY created_at DESC").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_product(pid):
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def update_product(pid, **kwargs):
    allowed = {'name', 'model', 'category', 'target_price', 'max_price', 'is_active'}
    fields = {k: v for k, v in kwargs.items() if k in allowed}
    if not fields:
        return False
    fields['updated_at'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    set_clause = ', '.join(f'{k}=?' for k in fields.keys())
    values = list(fields.values()) + [pid]
    conn = get_conn()
    try:
        conn.execute(f"UPDATE products SET {set_clause} WHERE id=?", values)
        conn.commit()
        return True
    finally:
        conn.close()


def delete_product(pid):
    conn = get_conn()
    try:
        conn.execute("DELETE FROM price_records WHERE product_id=?", (pid,))
        conn.execute("DELETE FROM price_drops WHERE product_id=?", (pid,))
        conn.execute("DELETE FROM products WHERE id=?", (pid,))
        conn.commit()
        logger.info(f'product deleted: id={pid}')
        return True
    finally:
        conn.close()


# ====== Price Records ======

def add_price_record(product_id, platform, title, price, coupon_price=0,
                     sales=0, shop='', is_used=0, is_refurbished=0, is_overseas=0):
    now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    conn = get_conn()
    try:
        conn.execute(
            "INSERT INTO price_records (product_id, platform, title, price, coupon_price, "
            "sales, shop, is_used, is_refurbished, is_overseas, scraped_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (product_id, platform, title[:200], price, coupon_price,
             sales, shop[:100], int(is_used), int(is_refurbished), int(is_overseas), now))
        conn.commit()
    finally:
        conn.close()


def get_latest_price(product_id, platform=None):
    conn = get_conn()
    try:
        if platform:
            row = conn.execute(
                "SELECT * FROM price_records WHERE product_id=? AND platform=? "
                "ORDER BY scraped_at DESC LIMIT 1",
                (product_id, platform)).fetchone()
        else:
            row = conn.execute(
                "SELECT * FROM price_records WHERE product_id=? "
                "ORDER BY scraped_at DESC LIMIT 1",
                (product_id,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def get_price_history(product_id, days=90):
    cutoff = (datetime.now() - timedelta(days=days)).strftime('%Y-%m-%d %H:%M:%S')
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT * FROM price_records WHERE product_id=? AND scraped_at>=? "
            "ORDER BY scraped_at DESC",
            (product_id, cutoff)).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_all_latest_prices():
    conn = get_conn()
    try:
        rows = conn.execute("""
            SELECT p.id, p.name, p.model, p.target_price, p.max_price,
                pr.platform, pr.price, pr.coupon_price, pr.title, pr.shop,
                pr.sales, pr.is_used, pr.is_refurbished, pr.is_overseas,
                pr.scraped_at
            FROM products p
            LEFT JOIN price_records pr ON pr.id = (
                SELECT id FROM price_records
                WHERE product_id = p.id
                ORDER BY scraped_at DESC LIMIT 1
            )
            WHERE p.is_active = 1
            ORDER BY p.created_at DESC
        """).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


# ====== Price Drops ======

def add_price_drop(product_id, platform, old_price, new_price, title='', shop=''):
    drop_amount = old_price - new_price
    drop_percent = round((drop_amount / old_price) * 100, 2) if old_price else 0
    now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    conn = get_conn()
    try:
        cur = conn.execute(
            "INSERT INTO price_drops (product_id, platform, old_price, new_price, "
            "drop_amount, drop_percent, title, shop, logged_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (product_id, platform, old_price, new_price, drop_amount,
             drop_percent, title[:200], shop[:100], now))
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def get_price_drops(product_id=None, days=90):
    cutoff = (datetime.now() - timedelta(days=days)).strftime('%Y-%m-%d %H:%M:%S')
    conn = get_conn()
    try:
        if product_id:
            rows = conn.execute(
                "SELECT d.*, p.name as product_name, p.model as product_model "
                "FROM price_drops d JOIN products p ON d.product_id = p.id "
                "WHERE d.product_id=? AND d.logged_at>=? ORDER BY d.logged_at DESC",
                (product_id, cutoff)).fetchall()
        else:
            rows = conn.execute(
                "SELECT d.*, p.name as product_name, p.model as product_model "
                "FROM price_drops d JOIN products p ON d.product_id = p.id "
                "WHERE d.logged_at>=? ORDER BY d.logged_at DESC",
                (cutoff,)).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


# ====== Schedule Config ======

def get_schedule_config():
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM schedule_config WHERE id=1").fetchone()
        return dict(row) if row else {}
    finally:
        conn.close()


def update_schedule_config(**kwargs):
    allowed = {'interval_hours', 'is_running', 'last_run_at', 'next_run_at'}
    fields = {k: v for k, v in kwargs.items() if k in allowed}
    if not fields:
        return
    set_clause = ', '.join(f'{k}=?' for k in fields.keys())
    values = list(fields.values())
    conn = get_conn()
    try:
        conn.execute(f"UPDATE schedule_config SET {set_clause} WHERE id=1", values)
        conn.commit()
    finally:
        conn.close()


# ====== System Config ======

def set_config(key, value):
    conn = get_conn()
    try:
        conn.execute(
            "INSERT OR REPLACE INTO system_config (key, value) VALUES (?, ?)",
            (key, str(value)))
        conn.commit()
    finally:
        conn.close()


def get_config(key, default=None):
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT value FROM system_config WHERE key=?", (key,)).fetchone()
        return row[0] if row else default
    finally:
        conn.close()
