"""Локальный учебный магазин gOzon: HTTP и простой WebSocket."""
import base64
import hashlib
import json
import mimetypes
import secrets
import struct
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import database, support

ROOT = Path(__file__).resolve().parent
UPLOADS = ROOT / 'uploads'
MAX_BODY = 2 * 1024 * 1024


def bot_answer(text):
    text = text.lower()
    answer = support.bot_answer(text)
    if answer:
        return answer
    # Если ни одно правило не подошло, показываем подсказку.
    return 'Я учебный бот с готовыми ответами. Спросите о доставке, оплате или возврате.'






def read_exact(stream, size):
    data = b''
    while len(data) < size:
        part = stream.read(size - len(data))
        if not part:
            raise ConnectionError('Соединение закрыто')
        data += part
    return data


def ws_frame(data, opcode=1):
    size = len(data)
    header = bytes([0x80 | opcode, size]) if size < 126 else bytes([0x80 | opcode, 126]) + struct.pack('!H', size)
    return header + data


class Handler(BaseHTTPRequestHandler):
    def respond(self, status, data, content_type='application/json; charset=utf-8', headers=None):
        if not isinstance(data, bytes):
            data = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('X-Content-Type-Options', 'nosniff')
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(data)

    def token(self):
        try:
            cookie = SimpleCookie(self.headers.get('Cookie', ''))
            return cookie['session'].value if 'session' in cookie else ''
        except Exception:
            return ''

    def user(self):
        return database.get_user(self.token())

    def read_body(self):
        try:
            length = int(self.headers.get('Content-Length', ''))
        except ValueError:
            raise ValueError('Некорректная длина запроса')
        if length < 0 or length > MAX_BODY:
            raise ValueError('Размер запроса не должен превышать 2 МиБ')
        data = self.rfile.read(length)
        if len(data) != length:
            raise ValueError('Данные получены не полностью')
        return data

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == '/ws':
            self.websocket()
        elif path == '/api/me':
            user = self.user()
            self.respond(200, {'user': dict(user) if user else None})
        elif path == '/api/products':
            self.respond(200, [{'id': p[0], 'name': p[1], 'price': p[2], 'icon': p[3]} for p in database.PRODUCTS])
        elif path == '/api/sales':
            with database.connect() as db:
                rows = db.execute("SELECT date(created) AS day, sum(price) AS total FROM sales WHERE date(created) >= date('now', '-6 days') GROUP BY date(created) ORDER BY day").fetchall()
            self.respond(200, [dict(row) for row in rows])
        elif path in ('/', '/auth', '/profile', '/static/style.css', '/static/app.js', '/static/account.js'):
            pages = {'/': 'index.html', '/auth': 'auth.html', '/profile': 'profile.html'}
            file = ROOT / pages.get(path, path.lstrip('/'))
            self.respond(200, file.read_bytes(), (mimetypes.guess_type(file.name)[0] or 'text/plain') + '; charset=utf-8')
        elif path.startswith('/uploads/'):
            name = path.removeprefix('/uploads/')
            file = UPLOADS / name
            if name and Path(name).name == name and file.is_file() and file.suffix in ('.png', '.jpg', '.gif'):
                self.respond(200, file.read_bytes(), mimetypes.guess_type(file.name)[0])
            else:
                self.respond(404, {'error': 'Файл не найден'})
        else:
            self.respond(404, {'error': 'Страница не найдена'})

    def do_POST(self):
        path = urlsplit(self.path).path
        try:
            data = self.read_body()
            if path == '/api/avatar':
                self.save_avatar(data)
                return
            form = json.loads(data or b'{}')
            if not isinstance(form, dict):
                raise ValueError('Ожидается объект JSON')
            if path in ('/api/register', '/api/login'):
                login, password = form.get('login', ''), form.get('password', '')
                if not isinstance(login, str) or not isinstance(password, str):
                    raise ValueError('Неверные данные')
                login = login.strip()
                if not 3 <= len(login) <= 50 or not 4 <= len(password) <= 200:
                    raise ValueError('Логин: 3–50 символов, пароль: 4–200 символов')
                if path == '/api/register':
                    if not database.register(login, password):
                        raise ValueError('Такой логин уже занят')
                    self.respond(200, {'message': 'Регистрация завершена. Теперь войдите.'})
                else:
                    token = database.login_user(login, password)
                    if not token:
                        self.respond(401, {'error': 'Неверный логин или пароль'})
                    else:
                        self.respond(200, {'message': 'Вход выполнен'}, headers={'Set-Cookie': f'session={token}; HttpOnly; SameSite=Strict; Path=/'})
            elif path == '/api/logout':
                with database.connect() as db:
                    db.execute('DELETE FROM sessions WHERE token = ?', (self.token(),))
                self.respond(200, {'message': 'Вы вышли'}, headers={'Set-Cookie': 'session=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0'})
            elif path == '/api/buy':
                if not self.user():
                    self.respond(401, {'error': 'Сначала войдите в аккаунт'})
                    return
                product = database.find_product(form.get('id'))
                if not product:
                    raise ValueError('Товар не найден')
                with database.connect() as db:
                    db.execute('INSERT INTO sales (product, price) VALUES (?, ?)', (product[1], product[2]))
                self.respond(200, {'message': 'Учебная покупка записана. Оплата не производилась.'})
            else:
                self.respond(404, {'error': 'Неизвестный адрес'})
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as error:
            self.respond(400, {'error': str(error)})

    def save_avatar(self, data):
        user = self.user()
        if not user:
            self.respond(401, {'error': 'Сначала войдите в аккаунт'})
            return
        if data.startswith(b'\x89PNG\r\n\x1a\n'):
            extension = '.png'
        elif data.startswith(b'\xff\xd8\xff'):
            extension = '.jpg'
        elif data.startswith((b'GIF87a', b'GIF89a')):
            extension = '.gif'
        else:
            raise ValueError('Выберите изображение PNG, JPEG или GIF')
        name = secrets.token_hex(16) + extension
        (UPLOADS / name).write_bytes(data)
        with database.connect() as db:
            db.execute('UPDATE users SET avatar = ? WHERE id = ?', (name, user['id']))
        old = user['avatar']
        if old and Path(old).name == old:
            (UPLOADS / old).unlink(missing_ok=True)
        self.respond(200, {'message': 'Фотография сохранена', 'avatar': name})

    def websocket(self):
        key = self.headers.get('Sec-WebSocket-Key')
        if self.headers.get('Upgrade', '').lower() != 'websocket' or not key:
            self.send_error(400, 'Expected WebSocket')
            return
        accept = base64.b64encode(hashlib.sha1((key + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest()).decode()
        self.send_response(101, 'Switching Protocols')
        self.send_header('Upgrade', 'websocket')
        self.send_header('Connection', 'Upgrade')
        self.send_header('Sec-WebSocket-Accept', accept)
        self.end_headers()
        try:
            while True:
                first, second = read_exact(self.rfile, 2)
                opcode, size = first & 15, second & 127
                if not first & 128 or not second & 128:
                    break
                if size == 126:
                    size = struct.unpack('!H', read_exact(self.rfile, 2))[0]
                elif size == 127:
                    size = struct.unpack('!Q', read_exact(self.rfile, 8))[0]
                if size > 4096:
                    break
                mask = read_exact(self.rfile, 4)
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(read_exact(self.rfile, size)))
                if opcode == 8:
                    break
                if opcode == 9:
                    self.connection.sendall(ws_frame(data, 10))
                elif opcode == 1:
                    self.connection.sendall(ws_frame(bot_answer(data.decode('utf-8')).encode('utf-8')))
        except (OSError, ConnectionError, UnicodeDecodeError):
            pass
        finally:
            self.close_connection = True


if __name__ == '__main__':
    UPLOADS.mkdir(exist_ok=True)
    database.init_db()
    print('gOzon: http://127.0.0.1:8000', flush=True)
    ThreadingHTTPServer(('127.0.0.1', 8000), Handler).serve_forever()
