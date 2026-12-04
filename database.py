"""Небольшой слой работы с базой магазина."""
import hashlib
import hmac
import secrets
import sqlite3, products
from pathlib import Path

DB = Path(__file__).with_name('gozon.db')
PRODUCTS = [(1, 'Беспроводные наушники', 2490, '🎧'), (2, 'Умные часы', 3990, '⌚'),
            (3, 'Рюкзак городской', 1890, '🎒'), (4, 'Настольная лампа', 1290, '💡'),
            (5, 'Кофейная кружка', 590, '☕'), (6, 'Клавиатура', 2190, '⌨️')] + products.EXTRA


def connect():
    db = sqlite3.connect(DB, timeout=10)
    db.row_factory = sqlite3.Row
    return db


def init_db():
    with connect() as db:
        db.executescript('''
        CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, login TEXT UNIQUE NOT NULL, salt TEXT NOT NULL, password TEXT NOT NULL, avatar TEXT);
        CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, user_id INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS sales (id INTEGER PRIMARY KEY, product TEXT NOT NULL, price INTEGER NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, demo INTEGER NOT NULL DEFAULT 0);
        ''')
        if not db.execute('SELECT 1 FROM sales LIMIT 1').fetchone():
            for days, product, price in [(6, 'Наушники', 2490), (5, 'Часы', 3990), (4, 'Лампа', 1290), (3, 'Рюкзак', 1890), (2, 'Клавиатура', 2190), (1, 'Кружка', 590)]:
                db.execute("INSERT INTO sales (product, price, created, demo) VALUES (?, ?, datetime('now', ?), 1)", (product, price, f'-{days} days'))


def password_hash(password, salt):
    return hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), 200_000).hex()


def register(login, password):
    salt = secrets.token_hex(16)
    try:
        with connect() as db:
            db.execute('INSERT INTO users (login, salt, password) VALUES (?, ?, ?)', (login, salt, password_hash(password, salt)))
        return True
    except sqlite3.IntegrityError:
        return False


def login_user(login, password):
    with connect() as db:
        user = db.execute('SELECT * FROM users WHERE login = ?', (login,)).fetchone()
        if not user or not hmac.compare_digest(user['password'], password_hash(password, user['salt'])):
            return None
        token = secrets.token_urlsafe(32)
        db.execute('INSERT INTO sessions VALUES (?, ?)', (token, user['id']))
        return token


def get_user(token):
    with connect() as db:
        return db.execute('SELECT users.id, users.login, users.avatar FROM users JOIN sessions ON users.id = sessions.user_id WHERE sessions.token = ?', (token,)).fetchone()


def find_product(product_id):
    # Проверяем тип отдельно: True в Python иначе считается равным 1.
    if type(product_id) is not int:
        return None
    for product in PRODUCTS:
        if product[0] == product_id:
            return product
    return None
