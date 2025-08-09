import os, sqlite3, threading
from pathlib import Path
import telebot
from telebot import types
from dotenv import load_dotenv

# load env
load_dotenv('.env')

TOKEN = os.getenv('TELEGRAM_BOT_TOKEN')
ADMIN_ID = int(os.getenv('ADMIN_ID', '0'))
ADMIN_PASSWORD = os.getenv('ADMIN_PASSWORD', 'adminpass')
VLESS_KEY = os.getenv('VLESS_KEY', '')

if not TOKEN:
    raise SystemExit('Set TELEGRAM_BOT_TOKEN in environment or .env')

bot = telebot.TeleBot(TOKEN)

DB = 'data.db'
lock = threading.Lock()

def init_db():
    with lock:
        conn = sqlite3.connect(DB, check_same_thread=False)
        cur = conn.cursor()
        cur.execute('''CREATE TABLE IF NOT EXISTS standard_files (id INTEGER PRIMARY KEY, path TEXT UNIQUE)''')
        cur.execute('''CREATE TABLE IF NOT EXISTS premium_keys (id INTEGER PRIMARY KEY, key TEXT UNIQUE)''')
        cur.execute('''CREATE TABLE IF NOT EXISTS orders (id INTEGER PRIMARY KEY, user_id INTEGER, product TEXT, price INTEGER, status TEXT DEFAULT "pending", file TEXT, key TEXT)''')
        conn.commit(); conn.close()

def seed():
    with lock:
        conn = sqlite3.connect(DB, check_same_thread=False); cur = conn.cursor()
        p = Path('data/standard')
        if p.exists():
            for f in sorted(p.iterdir()):
                if f.is_file():
                    cur.execute('INSERT OR IGNORE INTO standard_files(path) VALUES(?)', (str(f),))
        pk_file = Path('data/premium.txt')
        if pk_file.exists():
            for line in pk_file.read_text(encoding='utf-8').splitlines():
                line=line.strip()
                if line:
                    cur.execute('INSERT OR IGNORE INTO premium_keys(key) VALUES(?)', (line,))
        elif VLESS_KEY:
            cur.execute('INSERT OR IGNORE INTO premium_keys(key) VALUES(?)', (VLESS_KEY,))
        conn.commit(); conn.close()

def pop_standard():
    with lock:
        conn = sqlite3.connect(DB, check_same_thread=False); cur = conn.cursor()
        cur.execute('SELECT id,path FROM standard_files ORDER BY id LIMIT 1'); r = cur.fetchone()
        if not r: conn.close(); return None
        cur.execute('DELETE FROM standard_files WHERE id=?', (r[0],)); conn.commit(); conn.close()
        return {'id': r[0], 'path': r[1]}

def pop_premium():
    with lock:
        conn = sqlite3.connect(DB, check_same_thread=False); cur = conn.cursor()
        cur.execute('SELECT id,key FROM premium_keys ORDER BY id LIMIT 1'); r = cur.fetchone()
        if not r: conn.close(); return None
        cur.execute('DELETE FROM premium_keys WHERE id=?', (r[0],)); conn.commit(); conn.close()
        return {'id': r[0], 'key': r[1]}

def main_kb():
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton('📄 Standard — 1099₽', callback_data='buy_standard'))
    kb.add(types.InlineKeyboardButton('💎 VLESS — 2350₽', callback_data='buy_vless'))
    kb.add(types.InlineKeyboardButton('📖 Инструкция', callback_data='instr'))
    return kb

@bot.message_handler(commands=['start'])
def cmd_start(message):
    bot.send_message(message.chat.id, 'INFUTURE VPN — выберите тариф:', reply_markup=main_kb())

@bot.callback_query_handler(func=lambda call: True)
def cb_handler(call):
    data = call.data
    if data == 'instr':
        text = ('🔧 Инструкция подключения:\n\n'
                'Standard (WireGuard):\n1. Скачайте WireGuard.\n2. Импортируйте .conf.\n3. Включите профиль.\n\n'
                'VLESS (Premium):\n1. Скачайте Karing или V2rayTun.\n2. Импортируйте ключ через буфер обмена.\n3. Включите профиль.')
        bot.answer_callback_query(call.id)
        bot.send_message(call.message.chat.id, text)
        return
    if data.startswith('buy_'):
        product = data.split('_',1)[1]
        price = 1099 if product=='standard' else 2350
        conn = sqlite3.connect(DB, check_same_thread=False); cur = conn.cursor()
        cur.execute('INSERT INTO orders(user_id,product,price) VALUES(?,?,?)', (call.from_user.id, product, price))
        oid = cur.lastrowid; conn.commit(); conn.close()
        kb = types.InlineKeyboardMarkup()
        kb.add(types.InlineKeyboardButton('Оплатить (тест)', callback_data=f'pay_sim_{oid}'))
        bot.answer_callback_query(call.id)
        bot.send_message(call.message.chat.id, f'Заказ #{oid} создан — тариф {product}.', reply_markup=kb)
        return
    if data.startswith('pay_sim_'):
        oid = int(data.split('_')[-1])
        conn = sqlite3.connect(DB, check_same_thread=False); cur = conn.cursor()
        cur.execute('UPDATE orders SET status=? WHERE id=?', ('paid', oid))
        cur.execute('SELECT user_id,product FROM orders WHERE id=?', (oid,))
        row = cur.fetchone(); conn.commit(); conn.close()
        if not row:
            bot.answer_callback_query(call.id, 'Заказ не найден.')
            return
        user_id, product = row[0], row[1]
        if product == 'standard':
            f = pop_standard()
            if not f:
                bot.send_message(user_id, 'Извините, конфиги закончились. Свяжитесь с поддержкой.')
                bot.answer_callback_query(call.id)
                return
            with open(f['path'], 'rb') as fh:
                bot.send_document(user_id, fh, caption='Ваш .conf — не передавайте никому.')
            bot.send_message(user_id, 'Инструкция: откройте WireGuard → Импорт из файла → выберите скачанный конфиг.')
            conn = sqlite3.connect(DB, check_same_thread=False); cur = conn.cursor(); cur.execute('UPDATE orders SET status=?, file=? WHERE id=?', ('done', f['path'], oid)); conn.commit(); conn.close()
            bot.answer_callback_query(call.id, 'Файл выдан.')
        else:
            k = pop_premium()
            if not k:
                bot.send_message(user_id, 'Извините, ключи закончились. Свяжитесь с поддержкой.')
                bot.answer_callback_query(call.id)
                return
            bot.send_message(user_id, f'Ваш Premium ключ:\n{k["key"]}')
            bot.send_message(user_id, 'Инструкция: откройте Karing → Профили → Импорт из буфера обмена → вставьте ключ.')
            conn = sqlite3.connect(DB, check_same_thread=False); cur = conn.cursor(); cur.execute('UPDATE orders SET status=?, key=? WHERE id=?', ('done', k['key'], oid)); conn.commit(); conn.close()
            bot.answer_callback_query(call.id, 'Ключ выдан.')

@bot.message_handler(commands=['addkey'])
def cmd_addkey(message):
    if message.from_user.id != ADMIN_ID:
        bot.reply_to(message, 'Только админ.')
        return
    parts = message.text.split(maxsplit=2)
    if len(parts) < 3:
        bot.reply_to(message, 'Использование: /addkey <tariff> <key_text>')
        return
    tariff = parts[1].strip().lower()
    key = parts[2].strip()
    conn = sqlite3.connect(DB, check_same_thread=False); cur = conn.cursor()
    cur.execute('INSERT OR IGNORE INTO premium_keys(key) VALUES(?)', (key,)); conn.commit(); conn.close()
    bot.reply_to(message, 'Ключ добавлен.')

@bot.message_handler(commands=['addfile'])
def cmd_addfile(message):
    if message.from_user.id != ADMIN_ID:
        bot.reply_to(message, 'Только админ. Reply to a file with /addfile')
        return
    if not message.reply_to_message or not message.reply_to_message.document:
        bot.reply_to(message, 'Reply to a file with /addfile (in reply to file message)')
        return
    doc = message.reply_to_message.document
    file_info = bot.get_file(doc.file_id)
    downloaded = bot.download_file(file_info.file_path)
    dest_dir = Path('data/standard'); dest_dir.mkdir(parents=True, exist_ok=True)
    dest_path = dest_dir / doc.file_name
    with open(dest_path, 'wb') as f:
        f.write(downloaded)
    conn = sqlite3.connect(DB, check_same_thread=False); cur = conn.cursor(); cur.execute('INSERT OR IGNORE INTO standard_files(path) VALUES(?)', (str(dest_path),)); conn.commit(); conn.close()
    bot.reply_to(message, f'Файл добавлен: {dest_path.name}')

@bot.message_handler(commands=['list'])
def cmd_list(message):
    if message.from_user.id != ADMIN_ID:
        bot.reply_to(message, 'Только админ.')
        return
    conn = sqlite3.connect(DB, check_same_thread=False); cur = conn.cursor(); cur.execute('SELECT COUNT(*) FROM standard_files'); sf = cur.fetchone()[0]; cur.execute('SELECT COUNT(*) FROM premium_keys'); pk = cur.fetchone()[0]; conn.close()
    bot.reply_to(message, f'Standard files: {sf}\nPremium keys: {pk}')

if __name__ == '__main__':
    init_db(); seed(); print('Bot ready'); bot.infinity_polling()
