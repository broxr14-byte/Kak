# ====================================================================================================
# 🤖 NAJA  MOD KEY BOT - AUTOMATION SYSTEM (ULTIMATE UPDATE PRO)
# ====================================================================================================

import os
import re
import shutil
import asyncio
import sqlite3
import logging
import time
import aiohttp
import base64
import hashlib
import hmac
import json
import contextvars
import urllib.parse
from datetime import datetime, timedelta
from typing import Any, Dict
from io import BytesIO

# អីមផត Library ថ្មីសម្រាប់គូរ KHQR
import qrcode
from PIL import Image, ImageDraw, ImageFont, ImageFilter

from aiogram import Bot, Dispatcher, F, html, BaseMiddleware
from aiogram.filters import CommandStart, Command, StateFilter
from aiogram.types import (
    Message, CallbackQuery, ReplyKeyboardMarkup, KeyboardButton, 
    InlineKeyboardMarkup, InlineKeyboardButton, BufferedInputFile, TelegramObject, BotCommand, WebAppInfo
)
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

# ====================================================================================================
# [ កំណត់រចនាសម្ព័ន្ធទូទៅ ]
# ====================================================================================================

BOT_TOKEN = "9177464928:AAE1xF1en5V8R_S0S-FAO8sdgwruuepHWPQ"
OWNER_ID = 8371081776
MAIN_BOT_ID = int(BOT_TOKEN.split(':')[0])

# 🚀 ABA API URL (https://khmer-system.com)
ABA_BASE_URL = "https://khmer-system.com"
ABA_CREATE_URL = "https://khmer-system.com/aba-api/generate-qr"
ABA_CHECK_URL = "https://khmer-system.com/aba-api/check-payment"
ABA_TRANSACTIONS_URL = "https://khmer-system.com/aba-api/transactions"
ABA_MARK_CREDITED_URL = "https://khmer-system.com/aba-api/mark-credited"

# 🚀 KHQRPAY.SITE ABA API
KHQRPAY_ABA_CREATE_URL = "https://khqrpay.site/api/v1/aba/create"
KHQRPAY_BAKONG_CREATE_URL = "https://khqrpay.site/api/v1/bakong/create"
KHQRPAY_CHECK_URL = "https://khqrpay.site/api/v1/payment"
KHQRPAY_PAYMENTS_URL = "https://khqrpay.site/api/v1/payments"

# 🚀 BAKONG CLIENT (Based on bakong_client.py with proxy support)
try:
    from bakong_khqr import KHQR
except Exception:
    KHQR = None

try:
    import cambodia_bank
except Exception:
    cambodia_bank = None


logging.basicConfig(level=logging.INFO, format='%(asctime)s - [%(levelname)s] - %(message)s')
logger = logging.getLogger("vbenstoreBot")

bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()

# Context variables សម្រាប់បំបែក Database និង Owner ដាច់ដោយឡែកពីគ្នាគ្រប់ Bot កូនទាំងអស់
current_db_var = contextvars.ContextVar('current_db', default='vbenstore.db')
current_owner_var = contextvars.ContextVar('current_owner', default=OWNER_ID)
is_clone_var = contextvars.ContextVar('is_clone', default=False)


def get_current_owner():
    return current_owner_var.get()


def is_clone_bot():
    return is_clone_var.get()

background_tasks = set()


def run_bg_task(coro):
    task = asyncio.create_task(coro)
    background_tasks.add(task)
    task.add_done_callback(background_tasks.discard)

cloned_bot_tasks = {}


async def clone_bot_poller(bot_instance):
    try:
        await bot_instance.delete_webhook(drop_pending_updates=True)
        await bot_instance.set_my_commands([
            BotCommand(command="start", description="ចាប់ផ្ដើមបត"),
            BotCommand(command="shop", description="🛍 ទិញទំនិញ / Buy Store"),
        ])
        offset = None
        while True:
            try:
                updates = await bot_instance.get_updates(offset=offset, timeout=10)
                for update in updates:
                    offset = update.update_id + 1
                    await dp.feed_update(bot_instance, update)
            except Exception as e:
                if not isinstance(e, asyncio.TimeoutError):
                    await asyncio.sleep(5)
            await asyncio.sleep(0.1)
    except asyncio.CancelledError:
        pass
    finally:
        try: await bot_instance.session.close()
        except: pass


async def start_cloned_bot(token, bot_id):
    cb = Bot(token=token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    # បង្កើត Database ដាច់ដោយឡែកសម្រាប់បតកូន
    row = execute_db('SELECT owner_id FROM cloned_bots WHERE id=?', (bot_id,), fetch=True, db_path='vbenstore.db')
    clone_owner = row[0] if row else 0
    tg_bot_id = int(token.split(':')[0])
    init_db(f"vbenstore_{tg_bot_id}.db", clone_owner, is_main=False)
    
    task = asyncio.create_task(clone_bot_poller(cb))
    cloned_bot_tasks[bot_id] = {'bot': cb, 'task': task}

# ====================================================================================================
# [ មូលដ្ឋានទិន្នន័យ (DATABASE) ]
# ====================================================================================================

DEFAULT_START_TEXT = """<tg-emoji emoji-id="5458904472598095631">👋</tg-emoji> <b>{bot_name}</b> សូមស្វារគមន៍ {name} !

Please Select: / សូមជ្រើសរើស៖"""


def init_db(db_path='vbenstore.db', owner_id=OWNER_ID, is_main=True):
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, is_admin INTEGER DEFAULT 0, is_reseller INTEGER DEFAULT 0, first_name TEXT, username TEXT, is_banned INTEGER DEFAULT 0)''')
    c.execute('''CREATE TABLE IF NOT EXISTS categories (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, icon TEXT, media_data TEXT, description TEXT)''')
    try: c.execute('ALTER TABLE categories ADD COLUMN description TEXT')
    except: pass
    c.execute('''CREATE TABLE IF NOT EXISTS items (id INTEGER PRIMARY KEY AUTOINCREMENT, cat_id INTEGER, name TEXT, price REAL, reseller_price REAL, icon TEXT, post_media TEXT, is_infinite INTEGER DEFAULT 0, infinite_data TEXT)''')
    try: c.execute('ALTER TABLE items ADD COLUMN is_infinite INTEGER DEFAULT 0')
    except: pass
    try: c.execute('ALTER TABLE items ADD COLUMN infinite_data TEXT')
    except: pass
    try: c.execute('ALTER TABLE items ADD COLUMN reseller_vip_price REAL DEFAULT 0.0')
    except: pass
    try: c.execute('ALTER TABLE items ADD COLUMN api_package_id INTEGER DEFAULT NULL')
    except: pass
    try: c.execute('ALTER TABLE users ADD COLUMN is_reseller_vip INTEGER DEFAULT 0')
    except: pass
    try: c.execute('ALTER TABLE users ADD COLUMN balance REAL DEFAULT 0.0')
    except: pass
    try: c.execute('ALTER TABLE categories ADD COLUMN is_disabled INTEGER DEFAULT 0')
    except: pass
    c.execute('''CREATE TABLE IF NOT EXISTS stock (id INTEGER PRIMARY KEY AUTOINCREMENT, item_id INTEGER, key_data TEXT, is_sold INTEGER DEFAULT 0, type TEXT DEFAULT 'text')''')
    c.execute('''CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS orders (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, item_id INTEGER, qty INTEGER, total_price REAL, date TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS cloned_bots (id INTEGER PRIMARY KEY AUTOINCREMENT, token TEXT, bot_username TEXT, bot_name TEXT, owner_id INTEGER, is_active INTEGER DEFAULT 1)''')
    c.execute('''CREATE TABLE IF NOT EXISTS pending_payments (payment_id TEXT PRIMARY KEY, pay_type TEXT, user_id INTEGER, chat_id INTEGER, item_id INTEGER, qty INTEGER, msg_id INTEGER, total REAL, item_name TEXT, created_at REAL, is_done INTEGER DEFAULT 0)''')
    
    try: c.execute('ALTER TABLE users ADD COLUMN first_name TEXT')
    except: pass
    try: c.execute('ALTER TABLE users ADD COLUMN username TEXT')
    except: pass
    try: c.execute('ALTER TABLE users ADD COLUMN is_banned INTEGER DEFAULT 0')
    except: pass
    try: c.execute('ALTER TABLE orders ADD COLUMN key_data TEXT')
    except: pass
    
    if owner_id:
        c.execute('INSERT OR IGNORE INTO users (id, is_admin) VALUES (?, 1)', (owner_id,))
        c.execute('UPDATE users SET is_admin=1 WHERE id=?', (owner_id,))
    
    # Default settings
    if is_main:
        c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)', ('aba_api_key', 'PK_3f705d8861aa25b2c2f3319bd51ad942a73586b2'))
        c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)', ('aba_merchant_id', 'LM2cgk'))
        c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)', ('aba_pay_status', 'on'))
        c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)', ('aba_qr_name', 'ITACHI BOT 24 H'))
        c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)', ('contact_admin_url', 'https://t.me/Vbenstore168'))
        c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)', ('manual_khqr_status', 'off'))
        c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)', ('bakong_api_key', ''))
        c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)', ('bakong_username_id', ''))
        c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)', ('bakong_pay_status', 'off'))
    else:
        c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)', ('aba_api_key', ''))
        c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)', ('aba_merchant_id', ''))
        c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)', ('aba_pay_status', 'off'))
        c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)', ('aba_qr_name', 'ITACHI BOT 24 H'))
        c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)', ('manual_khqr_status', 'off'))
        c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)', ('bakong_api_key', ''))
        c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)', ('bakong_username_id', ''))
        c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)', ('bakong_pay_status', 'off'))
        
    c.execute("UPDATE settings SET value=? WHERE key='start_text'", (DEFAULT_START_TEXT,))
    c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)', ('start_text', DEFAULT_START_TEXT))

    try: c.execute('ALTER TABLE pending_payments ADD COLUMN md5 TEXT')
    except: pass

    c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)', ('khqrpay_api_key', ''))
    c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)', ('khqrpay_pay_status', 'off'))
    c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)', ('truemoney_account_id', ''))
    c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)', ('truemoney_api_key', ''))
    c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)', ('truemoney_qr_name', 'TRUEMONEY STORE'))
    c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)', ('truemoney_pay_status', 'off'))
    c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)', ('raksmeypay_profile_id', ''))
    c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)', ('raksmeypay_profile_key', ''))
    c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)', ('raksmeypay_api_token', ''))
    c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)', ('raksmeypay_webhook_key', ''))
    c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)', ('raksmeypay_pay_status', 'off'))
    
    conn.commit()
    conn.close()


def execute_db(query, params=(), fetch=False, fetchall=False, db_path=None):
    target_db = db_path if db_path else current_db_var.get()
    conn = sqlite3.connect(target_db, timeout=30)
    c = conn.cursor()
    try:
        c.execute(query, params)
        if fetchall: res = c.fetchall()
        elif fetch: res = c.fetchone()
        else: 
            conn.commit()
            res = c.lastrowid
        return res
    except Exception as e:
        logger.error(f"DB Error ({target_db}): {e}")
        return None
    finally:
        conn.close()

# Auto-migrate from zento_store.db to vbenstore.db if needed
if os.path.exists("zento_store.db") and not os.path.exists("vbenstore.db"):
    try:
        import shutil
        shutil.copyfile("zento_store.db", "vbenstore.db")
        logger.info("Migrated zento_store.db to vbenstore.db successfully.")
    except Exception as e:
        logger.warning(f"Could not copy zento_store.db: {e}")

init_db('vbenstore.db', OWNER_ID, is_main=True)

# ====================================================================================================
# [ BAN & USER TRACKING & MULTI-BOT CONTEXT MIDDLEWARE ]
# ====================================================================================================


class BanCheckMiddleware(BaseMiddleware):
    async def __call__(self, handler, event: TelegramObject, data: Dict[str, Any]) -> Any:
        bot_obj: Bot = data.get("bot")
        if bot_obj and bot_obj.id != MAIN_BOT_ID:
            db_name = f"vbenstore_{bot_obj.id}.db"
            row = execute_db('SELECT owner_id FROM cloned_bots WHERE token LIKE ?', (f"{bot_obj.id}:%",), fetch=True, db_path='vbenstore.db')
            clone_owner = row[0] if row else 0
            init_db(db_name, clone_owner, is_main=False)
            current_db_var.set(db_name)
            current_owner_var.set(clone_owner)
            is_clone_var.set(True)
        else:
            current_db_var.set('vbenstore.db')
            current_owner_var.set(OWNER_ID)
            is_clone_var.set(False)

        user = data.get("event_from_user")
        if user:
            execute_db('UPDATE users SET first_name=?, username=? WHERE id=?', (user.first_name, user.username, user.id))
            banned_check = execute_db('SELECT is_banned FROM users WHERE id=?', (user.id,), fetch=True)
            if banned_check and banned_check[0] == 1:
                if isinstance(event, Message):
                    await event.answer("🚫 គណនីរបស់អ្នកត្រូវបាន Ban មិនអាចប្រើប្រាស់ប្រព័ន្ធបានទេ!")
                elif isinstance(event, CallbackQuery):
                    await event.answer("🚫 គណនីរបស់អ្នកត្រូវបាន Ban!", show_alert=True)
                return
        return await handler(event, data)

dp.update.middleware(BanCheckMiddleware())
# ====================================================================================================
# [ CUSTOM UI HELPERS & QR GENERATOR ]
# ====================================================================================================


def escape_html(text):
    if not text: return ""
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def render_clean_text(text: str) -> str:
    return text or ""


def IBtn(text, callback_data=None, style=None, icon_custom_emoji_id=None, url=None, web_app=None, btn_key=None):
    custom_icon = None
    if btn_key: custom_icon = get_setting(f"btn_emoji_{btn_key}")
    if not custom_icon and callback_data:
        custom_icon = get_setting(f"btn_emoji_{callback_data}")
        if not custom_icon and "_" in callback_data:
            cb_prefix = callback_data.split("_")[0]
            custom_icon = get_setting(f"btn_emoji_{cb_prefix}")
            
    if custom_icon == "none":
        final_icon = None
    else:
        final_icon = custom_icon if custom_icon is not None else icon_custom_emoji_id

    custom_style = None
    if btn_key: custom_style = get_setting(f"btn_style_{btn_key}")
    if not custom_style and callback_data:
        custom_style = get_setting(f"btn_style_{callback_data}")
        if not custom_style and "_" in callback_data:
            cb_prefix = callback_data.split("_")[0]
            custom_style = get_setting(f"btn_style_{cb_prefix}")
    if custom_style == "none":
        final_style = None
    elif custom_style in ("primary", "success", "danger"):
        final_style = custom_style
    else:
        final_style = style

    if web_app:
        btn = InlineKeyboardButton(text=text, web_app=web_app)
    elif url:
        btn = InlineKeyboardButton(text=text, url=url)
    else:
        btn = InlineKeyboardButton(text=text, callback_data=callback_data)
        
    if final_style:
        try: object.__setattr__(btn, 'style', final_style)
        except Exception: pass
        
    if final_icon:
        s_icon = str(final_icon).strip()
        if any(c.isdigit() for c in s_icon):
            try: object.__setattr__(btn, 'icon_custom_emoji_id', s_icon)
            except Exception: pass
    return btn


def cancel_inline():
    return InlineKeyboardMarkup(inline_keyboard=[[IBtn(text="បោះបង់", callback_data="cancel_action", style="danger", icon_custom_emoji_id="6102914615107133393")]])


def get_item_stock(item_id):
    inf_chk = execute_db('SELECT is_infinite FROM items WHERE id=?', (item_id,), fetch=True)
    if inf_chk and inf_chk[0]:
        return 9999
    res = execute_db('SELECT COUNT(*) FROM stock WHERE item_id=? AND is_sold=0', (item_id,), fetch=True)
    return res[0] if res else 0


def admin_back_inline(cb="adm_manage_products", text="ត្រលប់"):
    return InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text=text, callback_data=cb, style="primary", icon_custom_emoji_id="5253997076169115797")]
    ])


def skip_emoji_inline(skip_cb):
    return InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="រំលង ( មិនមានpremium )", callback_data=skip_cb, style="primary")],
        [IBtn(text="បោះបង់", callback_data="cancel_action", style="danger", icon_custom_emoji_id="6102914615107133393")]
    ])


def get_setting(key, default=None):
    res = execute_db('SELECT value FROM settings WHERE key=?', (key,), fetch=True)
    return res[0] if res else default


async def alert_to_channel(text, current_bot: Bot, target='user'):
    if target == 'reseller':
        chan_id = get_setting('channel_reseller_id')
    else:
        chan_id = get_setting('channel_user_id') or get_setting('channel_id')
    if chan_id:
        try: await current_bot.send_message(chan_id, render_clean_text(text))
        except Exception: pass


def get_emoji_str(icon_id, fallback=""):
    if not icon_id: return fallback
    s_id = str(icon_id).strip()
    if s_id.isdigit():
        return f"<tg-emoji emoji-id='{s_id}'>✨</tg-emoji>"
    return s_id


# Helper Functions សម្រាប់គូរ KHQR ដូច cards.py


def _font(size: int, bold: bool = False, italic: bool = False):
    try:
        if bold and italic:
            return ImageFont.truetype("arialbi.ttf", size)
        elif bold:
            return ImageFont.truetype("arialbd.ttf", size)
        else:
            return ImageFont.truetype("arial.ttf", size)
    except OSError:
        return ImageFont.load_default(size)


def _center(d, text, y, font, fill, cx):
    box = d.textbbox((0, 0), text, font=font)
    d.text((cx - (box[2] - box[0]) / 2 - box[0], y), text, font=font, fill=fill)

# គូរ KHQR ABA អោយដូចរូបភាពពិតៗ ១០០% (ABA' QR 900x1104)


def crc16_ccitt(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= (byte << 8)
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return crc


def generate_bakong_khqr_string(account_id: str, amount: float, merchant_name: str = "ITACHI STORE", bill_no: str = "") -> str:
    def tlv(tag: int, val: str) -> str:
        s = str(val)
        b_len = len(s.encode('utf-8'))
        return f"{tag:02d}{b_len:02d}{s}"
    
    acc = str(account_id or "").strip()
    if not acc:
        acc = "itachi_store@bakong"
    elif "@" not in acc:
        acc = f"{acc}@bakong"

    m_name = (merchant_name or "ITACHI STORE").strip()[:25]
    b_no = (bill_no or "").strip()[:25]

    res = tlv(0, "01") + tlv(1, "12") # Dynamic QR
    sub29 = tlv(0, acc)
    res += sub29(29, sub29)
    res += tlv(52, "5999") # MCC
    res += tlv(53, "840")  # USD
    res += tlv(54, f"{float(amount):.2f}")
    res += tlv(58, "KH")
    res += tlv(59, m_name)
    res += tlv(60, "Phnom Penh")
    sub62 = ""
    if b_no:
        sub62 += tlv(1, b_no)
    sub62 += tlv(7, "Terminal")
    if sub62:
        res += tlv(62, sub62)
    payload = res + "6304"
    crc = crc16_ccitt(payload.encode('utf-8'))
    return payload + f"{crc:04X}"


def create_custom_bakong_khqr(qr_string, amount, merchant_name=None, bakong_id=None):
    if not merchant_name:
        merchant_name = get_setting('aba_qr_name', 'ITACHI STORE') or 'ITACHI STORE'
        
    cw, ch = 900, 1104
    BG_COLOR = (237, 238, 243)
    NAVY_TITLE = (11, 35, 63)
    NAVY_BAR = (13, 34, 65)
    RED_COLOR = (204, 0, 25)
    DARK_TEXT = (26, 32, 44)
    GRAY_CCY = (113, 128, 150)
    DASH_LINE = (203, 213, 225)
    SUB_TEXT = (126, 147, 172)

    img = Image.new("RGB", (cw, ch), BG_COLOR)
    d = ImageDraw.Draw(img)

    f_title = _font(56, bold=True)
    _center(d, "BAKONG KHQR", 55, f_title, NAVY_TITLE, cx=cw // 2)

    L, T, R, B = 110, 160, 790, 980
    radius = 22
    d.rounded_rectangle((L, T, R, B), radius=radius, fill=(255, 255, 255))

    hdr_h = 68
    hdr_mask = Image.new("L", (R - L, hdr_h), 0)
    hd = ImageDraw.Draw(hdr_mask)
    hd.rounded_rectangle((0, 0, R - L, hdr_h + 30), radius=radius, fill=255)
    red_hdr = Image.new("RGB", (R - L, hdr_h), RED_COLOR)
    img.paste(red_hdr, (L, T), hdr_mask)

    f_khqr = _font(32, bold=True)
    _center(d, "KHQR", T + 18, f_khqr, (255, 255, 255), cx=cw // 2)

    f_name = _font(28, bold=True)
    disp_name = str(merchant_name).upper()
    if bakong_id and "@" in str(bakong_id):
        disp_name = f"{disp_name} ({bakong_id})"
    _center(d, disp_name[:26], T + 92, f_name, DARK_TEXT, cx=cw // 2)

    amt_str = f"{amount:,.2f}"
    f_amt = _font(52, bold=True)
    f_ccy = _font(26, bold=False)

    aw = d.textlength(amt_str, font=f_amt)
    cw_box = d.textlength(" USD", font=f_ccy)
    total_w = aw + cw_box

    start_x = (cw - total_w) / 2
    d.text((start_x, T + 135), amt_str, font=f_amt, fill=DARK_TEXT)
    d.text((start_x + aw + 8, T + 155), "USD", font=f_ccy, fill=GRAY_CCY)

    dash_y = T + 205
    x = L + 30
    while x < R - 30:
        d.line([(x, dash_y), (min(x + 10, R - 30), dash_y)], fill=DASH_LINE, width=2)
        x += 18

    qr = qrcode.QRCode(version=1, error_correction=qrcode.constants.ERROR_CORRECT_H, box_size=10, border=0)
    qr.add_data(qr_string)
    qr.make(fit=True)
    q = qr.make_image(fill_color="black", back_color="white").convert('RGB')

    qr_size = 490
    q = q.resize((qr_size, qr_size), Image.NEAREST if q.width <= qr_size else Image.LANCZOS)
    qx = (cw - qr_size) // 2
    qy = T + 235
    img.paste(q, (qx, qy))

    cx = qx + qr_size // 2
    cy = qy + qr_size // 2
    badge_r = 43
    d.ellipse((cx - badge_r, cy - badge_r, cx + badge_r, cy + badge_r), fill=RED_COLOR)

    f_logo = _font(22, bold=True)
    bb = d.textbbox((0, 0), "KHQR", font=f_logo)
    d.text((cx - (bb[2] - bb[0]) / 2 - bb[0], cy - (bb[3] - bb[1]) / 2 - bb[1]), "KHQR", font=f_logo, fill=(255, 255, 255))

    d.rectangle((0, 1018, cw, ch), fill=NAVY_BAR)
    f_bank = _font(24, bold=True)
    f_sub = _font(13, bold=False)
    _center(d, "BAKONG PAYMENT NETWORK", 1032, f_bank, (255, 255, 255), cx=cw // 2)
    _center(d, "NATIONAL BANK OF CAMBODIA", 1066, f_sub, SUB_TEXT, cx=cw // 2)

    bio = BytesIO()
    img.save(bio, format='PNG')
    bio.seek(0)
    return bio.getvalue()


def extract_khqr_merchant_name(qr_string: str, api_res: dict | None = None) -> str:
    if isinstance(api_res, dict):
        for k in ("merchant_name", "account_name", "name", "shop_name"):
            v = api_res.get(k)
            if v and str(v).strip():
                return str(v).strip()
        for sub_k in ("data", "payment", "result"):
            sub = api_res.get(sub_k)
            if isinstance(sub, dict):
                for k in ("merchant_name", "account_name", "name", "shop_name"):
                    v = sub.get(k)
                    if v and str(v).strip():
                        return str(v).strip()

    s = str(qr_string or "").strip()
    i = 0
    try:
        while i + 4 <= len(s):
            tag = s[i:i+2]
            length = int(s[i+2:i+4])
            val = s[i+4:i+4+length]
            if tag == "59" and val.strip():
                return val.strip()
            i += 4 + length
    except Exception:
        pass
    return "ABA MERCHANT"


def create_aba_khqr_card(qr_string: str, amount: float, merchant_name: str = "ABA MERCHANT") -> bytes:
    import math
    W, H = 640, 1080
    BG_WHITE = (255, 255, 255)
    ABA_DARK = (11, 79, 108)
    ABA_CYAN = (0, 180, 229)
    KHQR_RED = (225, 35, 46)
    TEXT_DARK = (30, 35, 45)
    TEXT_GRAY = (120, 130, 145)
    DASH_GRAY = (210, 215, 222)

    img = Image.new("RGB", (W, H), BG_WHITE)
    d = ImageDraw.Draw(img)

    # 1. Top Header: ABA' PAY
    f_aba = _font(54, bold=True)
    aba_txt = "ABA"
    pay_txt = "PAY"
    w_aba = d.textlength(aba_txt, font=f_aba)
    w_pay = d.textlength(pay_txt, font=f_aba)
    gap = 22
    total_hw = w_aba + gap + w_pay
    hx = (W - total_hw) / 2
    hy = 28

    d.text((hx, hy), aba_txt, font=f_aba, fill=ABA_DARK)
    ap_x = hx + w_aba + 4
    d.rectangle([ap_x, hy + 2, ap_x + 7, hy + 22], fill=KHQR_RED)
    d.text((hx + w_aba + gap, hy), pay_txt, font=f_aba, fill=ABA_CYAN)

    # 2. Soft Drop Shadow + Rounded White Card
    L, T, R, B = 58, 128, W - 58, 940
    radius = 30

    shadow_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow_layer)
    sd.rounded_rectangle((L, T + 6, R, B + 10), radius=radius, fill=(0, 0, 0, 42))
    shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(16))

    base_rgba = img.convert("RGBA")
    base_rgba = Image.alpha_composite(base_rgba, shadow_layer)
    img = base_rgba.convert("RGB")
    d = ImageDraw.Draw(img)

    d.rounded_rectangle((L, T, R, B), radius=radius, fill=(255, 255, 255), outline=(238, 240, 244), width=1)

    # 3. Red KHQR Header inside Card + Diagonal Right Tab
    hdr_h = 84
    hdr_mask = Image.new("L", (R - L, hdr_h), 0)
    hd = ImageDraw.Draw(hdr_mask)
    hd.rounded_rectangle((0, 0, R - L, hdr_h + 32), radius=radius, fill=255)
    red_hdr = Image.new("RGB", (R - L, hdr_h), KHQR_RED)
    img.paste(red_hdr, (L, T), hdr_mask)

    tab_size = 34
    d.polygon([(R - tab_size, T + hdr_h), (R, T + hdr_h), (R, T + hdr_h + tab_size)], fill=KHQR_RED)

    f_khqr = _font(32, bold=True)
    kw = d.textlength("KHQR", font=f_khqr)
    d.text(((W - kw) / 2, T + 24), "KHQR", font=f_khqr, fill=(255, 255, 255))

    # 4. Merchant Name & Amount (left-aligned)
    pad_x = L + 48
    m_name = (merchant_name or "ABA MERCHANT").strip()[:28]
    f_name = _font(25, bold=False)
    d.text((pad_x, T + hdr_h + 30), m_name, font=f_name, fill=TEXT_DARK)

    amt_str = f"{float(amount):,.2f}"
    f_amt = _font(46, bold=True)
    f_ccy = _font(23, bold=False)
    aw = d.textlength(amt_str, font=f_amt)
    amt_y = T + hdr_h + 68
    d.text((pad_x, amt_y), amt_str, font=f_amt, fill=TEXT_DARK)
    d.text((pad_x + aw + 10, amt_y + 18), "USD", font=f_ccy, fill=TEXT_DARK)

    # 5. Dashed Separator
    dash_y = T + hdr_h + 148
    dx = L + 2
    while dx < R - 12:
        d.line([(dx, dash_y), (min(dx + 10, R - 2), dash_y)], fill=DASH_GRAY, width=2)
        dx += 18

    # 6. QR Code
    qr = qrcode.QRCode(version=1, error_correction=qrcode.constants.ERROR_CORRECT_H, box_size=10, border=0)
    qr.add_data(str(qr_string).strip())
    qr.make(fit=True)
    q = qr.make_image(fill_color="black", back_color="white").convert("RGB")

    qr_size = 410
    q = q.resize((qr_size, qr_size), Image.NEAREST if q.width <= qr_size else Image.LANCZOS)
    qx = (W - qr_size) // 2
    qy = dash_y + 44
    img.paste(q, (qx, qy))

    # 7. Center White-Bordered Red Circle Badge
    cx = qx + qr_size // 2
    cy = qy + qr_size // 2
    outer_r = 38
    inner_r = 33
    d.ellipse((cx - outer_r, cy - outer_r, cx + outer_r, cy + outer_r), fill=(255, 255, 255))
    d.ellipse((cx - inner_r, cy - inner_r, cx + inner_r, cy + inner_r), fill=KHQR_RED)

    pts1, pts2 = [], []
    for k in range(8):
        ang = math.radians(k * 45)
        pts1.append((cx + 21 * math.cos(ang), cy + 21 * math.sin(ang)))
        ang2 = math.radians(k * 45 + 22.5)
        pts2.append((cx + 15 * math.cos(ang2), cy + 15 * math.sin(ang2)))
    star_pts = []
    for k in range(8):
        star_pts.append(pts1[k])
        star_pts.append(pts2[k])
    d.polygon(star_pts, outline=(255, 255, 255), width=2)
    f_badge = _font(20, bold=True)
    bb = d.textbbox((0, 0), "C", font=f_badge)
    d.text((cx - (bb[2] - bb[0]) / 2 - bb[0], cy - (bb[3] - bb[1]) / 2 - bb[1] - 1), "C", font=f_badge, fill=(255, 255, 255))

    # 8. Bottom Caption
    f_bot = _font(22, bold=False)
    line1 = "Scan with ABA Mobile or any KHQR"
    line2 = "supported banking app"
    w1 = d.textlength(line1, font=f_bot)
    w2 = d.textlength(line2, font=f_bot)
    d.text(((W - w1) / 2, B + 36), line1, font=f_bot, fill=TEXT_GRAY)
    d.text(((W - w2) / 2, B + 68), line2, font=f_bot, fill=TEXT_GRAY)

    bio = BytesIO()
    img.save(bio, format="PNG")
    bio.seek(0)
    return bio.getvalue()


def create_clean_qr_image(qr_string: str) -> bytes:
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=12,
        border=3,
    )
    qr.add_data(str(qr_string).strip())
    qr.make(fit=True)
    pil_img = qr.make_image(fill_color="black", back_color="white")
    if hasattr(pil_img, "get_image"):
        pil_img = pil_img.get_image()
    pil_img = pil_img.convert("RGB")
    bio = BytesIO()
    pil_img.save(bio, format="PNG")
    bio.seek(0)
    return bio.getvalue()


def create_custom_khqr(qr_string, amount, merchant_name=None):
    if not merchant_name:
        merchant_name = get_setting('aba_qr_name', 'ITACHI BOT 24 H') or 'ITACHI BOT 24 H'
        
    cw, ch = 900, 1104
    BG_COLOR = (237, 238, 243)
    NAVY_TITLE = (11, 35, 63)
    NAVY_BAR = (13, 34, 65)
    RED_COLOR = (204, 0, 25)
    DARK_TEXT = (26, 32, 44)
    GRAY_CCY = (113, 128, 150)
    DASH_LINE = (203, 213, 225)
    SUB_TEXT = (126, 147, 172)

    img = Image.new("RGB", (cw, ch), BG_COLOR)
    d = ImageDraw.Draw(img)

    # 1. Top Title: ABA' QR
    f_title = _font(56, bold=True)
    _center(d, "ABA' QR", 55, f_title, NAVY_TITLE, cx=cw // 2)

    # 2. White Card Bounds
    L, T, R, B = 110, 160, 790, 980
    radius = 22
    d.rounded_rectangle((L, T, R, B), radius=radius, fill=(255, 255, 255))

    # 3. Red Header inside card: KHQR
    hdr_h = 68
    hdr_mask = Image.new("L", (R - L, hdr_h), 0)
    hd = ImageDraw.Draw(hdr_mask)
    hd.rounded_rectangle((0, 0, R - L, hdr_h + 30), radius=radius, fill=255)
    red_hdr = Image.new("RGB", (R - L, hdr_h), RED_COLOR)
    img.paste(red_hdr, (L, T), hdr_mask)

    f_khqr = _font(32, bold=True)
    _center(d, "KHQR", T + 18, f_khqr, (255, 255, 255), cx=cw // 2)

    # 4. Merchant Name
    f_name = _font(28, bold=True)
    _center(d, str(merchant_name).upper(), T + 92, f_name, DARK_TEXT, cx=cw // 2)

    # 5. Amount & Currency
    amt_str = f"{amount:,.2f}"
    f_amt = _font(52, bold=True)
    f_ccy = _font(26, bold=False)

    aw = d.textlength(amt_str, font=f_amt)
    cw_box = d.textlength(" USD", font=f_ccy)
    total_w = aw + cw_box

    start_x = (cw - total_w) / 2
    d.text((start_x, T + 135), amt_str, font=f_amt, fill=DARK_TEXT)
    d.text((start_x + aw + 8, T + 155), "USD", font=f_ccy, fill=GRAY_CCY)

    # 6. Dashed Separator
    dash_y = T + 205
    x = L + 30
    while x < R - 30:
        d.line([(x, dash_y), (min(x + 10, R - 30), dash_y)], fill=DASH_LINE, width=2)
        x += 18

    # 7. QR Generator
    qr = qrcode.QRCode(version=1, error_correction=qrcode.constants.ERROR_CORRECT_H, box_size=10, border=0)
    qr.add_data(qr_string)
    qr.make(fit=True)
    q = qr.make_image(fill_color="black", back_color="white").convert('RGB')

    qr_size = 490
    q = q.resize((qr_size, qr_size), Image.NEAREST if q.width <= qr_size else Image.LANCZOS)
    qx = (cw - qr_size) // 2
    qy = T + 235
    img.paste(q, (qx, qy))

    # 8. Center Red Logo Badge with 'ABA'
    cx = qx + qr_size // 2
    cy = qy + qr_size // 2
    badge_r = 43
    d.ellipse((cx - badge_r, cy - badge_r, cx + badge_r, cy + badge_r), fill=RED_COLOR)

    f_logo = _font(24, bold=True)
    bb = d.textbbox((0, 0), "ABA", font=f_logo)
    d.text((cx - (bb[2] - bb[0]) / 2 - bb[0], cy - (bb[3] - bb[1]) / 2 - bb[1]), "ABA", font=f_logo, fill=(255, 255, 255))

    # 9. Bottom Navy Bar
    d.rectangle((0, 1018, cw, ch), fill=NAVY_BAR)
    f_bank = _font(26, bold=True)
    f_sub = _font(13, bold=False)
    _center(d, "ABA BANK", 1032, f_bank, (255, 255, 255), cx=cw // 2)
    _center(d, "NATIONAL BANK OF CANADA GROUP", 1066, f_sub, SUB_TEXT, cx=cw // 2)

    bio = BytesIO()
    img.save(bio, format='PNG')
    bio.seek(0)
    return bio.getvalue()

# ====================================================================================================
# [ API FUNCTIONS ]
# ====================================================================================================


async def aba_generate_qr_async(amount, ref_id, username="user01"):
    api_key = (os.getenv('ABA_WEBSITE_API_KEY', '') or get_setting('aba_api_key', '') or '').strip()
    merchant_id = (os.getenv('ABA_MERCHANT_ID', '') or get_setting('aba_merchant_id', '') or '').strip()
    if not api_key or not merchant_id:
        logger.error("ABA API key or merchant_id is not configured")
        return None
    payload = {
        "api_key": api_key,
        "merchant_id": merchant_id,
        "username": str(username or ref_id)[:60],
        "amount": round(float(amount), 2),
    }
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(ABA_CREATE_URL, json=payload,
                    headers={"Content-Type": "application/json"}, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                data = await resp.json(content_type=None)
                if resp.status >= 400 or (isinstance(data, dict) and data.get("ok") is False):
                    logger.error("ABA QR API error HTTP %s: %s", resp.status, data)
                    return None
                return data
    except Exception as e:
        logger.error("ABA QR create failed: %s", e)
        return None


async def aba_check_paid_async(payment_id):
    api_key = (os.getenv('ABA_WEBSITE_API_KEY', '') or get_setting('aba_api_key', '') or '').strip()
    merchant_id = (os.getenv('ABA_MERCHANT_ID', '') or get_setting('aba_merchant_id', '') or '').strip()
    if not api_key or not merchant_id or not payment_id:
        return False
    payload = {
        "api_key": api_key,
        "merchant_id": merchant_id,
        "payment_id": str(payment_id),
    }
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(ABA_CHECK_URL, json=payload,
                    headers={"Content-Type": "application/json"}, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                data = await resp.json(content_type=None)
                if resp.status < 400 and isinstance(data, dict):
                    status = str(data.get("status") or "").strip().upper()
                    paid_flag = data.get("paid") is True
                    if paid_flag or status in ("PAID", "SUCCESS", "COMPLETED", "APPROVED", "CONFIRMED"):
                        return True
    except Exception as e:
        logger.warning("ABA payment check failed: %s", e)
        return False
    return False


async def aba_transactions_async(status="PAID", limit=20):
    api_key = (os.getenv('ABA_WEBSITE_API_KEY', '') or get_setting('aba_api_key', '') or '').strip()
    merchant_id = (os.getenv('ABA_MERCHANT_ID', '') or get_setting('aba_merchant_id', '') or '').strip()
    if not api_key or not merchant_id:
        return []
    payload = {
        "api_key": api_key,
        "merchant_id": merchant_id,
        "status": status,
        "limit": int(limit),
    }
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(ABA_TRANSACTIONS_URL, json=payload,
                    headers={"Content-Type": "application/json"}, timeout=20) as resp:
                data = await resp.json(content_type=None)
                if resp.status < 400 and isinstance(data, dict) and data.get("ok"):
                    return data.get("transactions") or []
    except Exception as e:
        logger.warning("ABA transactions fetch failed: %s", e)
    return []


async def resolve_aba_app_url(res: dict, payment_id: str, qr_string: str = None) -> str:
    qr_val = qr_string or (res.get("qr_string") if isinstance(res, dict) else None)
    if qr_val and str(qr_val).strip():
        encoded_qr = urllib.parse.quote(str(qr_val).strip(), safe="")
        return f"https://dpayment-epreprod.ababank.com/deep-link?type=payway&qrcode={encoded_qr}"
    pay_url = res.get("pay_url") if isinstance(res, dict) else None
    if pay_url and str(pay_url).startswith("http"):
        return str(pay_url).strip()
    if payment_id:
        return f"https://khmer-system.com/aba/pay/{urllib.parse.quote(str(payment_id).strip(), safe='')}"
    return "https://khmer-system.com"


async def aba_mark_credited_async(payment_id):
    api_key = (os.getenv('ABA_WEBSITE_API_KEY', '') or get_setting('aba_api_key', '') or '').strip()
    merchant_id = (os.getenv('ABA_MERCHANT_ID', '') or get_setting('aba_merchant_id', '') or '').strip()
    if not api_key or not merchant_id or not payment_id:
        return False
    payload = {
        "api_key": api_key,
        "merchant_id": merchant_id,
        "payment_id": str(payment_id),
    }
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(ABA_MARK_CREDITED_URL, json=payload,
                    headers={"Content-Type": "application/json"}, timeout=15) as resp:
                data = await resp.json(content_type=None)
                return bool(resp.status < 400 and isinstance(data, dict) and data.get("ok"))
    except Exception as e:
        logger.warning("ABA mark-credited failed: %s", e)
    return False

# --- KHQRPAY.SITE ABA API MODULE ---


async def khqrpay_create_aba_async(amount: float) -> dict | None:
    api_key = (os.getenv('KHQRPAY_API_KEY', '') or get_setting('khqrpay_api_key', '') or '').strip()
    if not api_key:
        logger.error("khqrpay.site API key is not configured")
        return None
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    payload = {"amount": round(float(amount), 2)}
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as session:
            async with session.post(KHQRPAY_ABA_CREATE_URL, json=payload, headers=headers) as resp:
                data = await resp.json(content_type=None)
                if resp.status < 400 and isinstance(data, dict) and data.get("ok"):
                    return data
                logger.error("khqrpay.site ABA create error HTTP %s: %s", resp.status, data)
    except Exception as e:
        logger.error("khqrpay.site ABA create failed: %s", e)
    return None


def _khqrpay_is_paid_obj(obj) -> bool:
    if not isinstance(obj, dict):
        return False
    for candidate in (obj, obj.get("payment"), obj.get("data"), obj.get("result")):
        if not isinstance(candidate, dict):
            continue
        if candidate.get("paid") is True or candidate.get("is_paid") is True:
            return True
        st = str(candidate.get("status") or candidate.get("payment_status") or "").strip().lower()
        if st in ("paid", "success", "successful", "completed", "approved", "confirmed", "settled"):
            return True
    return False


async def _khqrpay_check_by_id(api_key: str, payment_id: str) -> bool:
    if not api_key or not payment_id:
        return False
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Accept": "application/json",
    }
    pid_str = str(payment_id).strip()
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=12)) as session:
            # 1. Check /api/v1/payment?id=...
            async with session.get(f"{KHQRPAY_CHECK_URL}?id={urllib.parse.quote(pid_str, safe='')}", headers=headers) as resp:
                if resp.status < 400:
                    data = await resp.json(content_type=None)
                    if _khqrpay_is_paid_obj(data):
                        return True
            # 2. Fallback: check /api/v1/payments?limit=20
            async with session.get(f"{KHQRPAY_PAYMENTS_URL}?limit=20", headers=headers) as resp2:
                if resp2.status < 400:
                    data2 = await resp2.json(content_type=None)
                    if isinstance(data2, dict):
                        items = data2.get("payments") or data2.get("data") or data2.get("items") or []
                        if isinstance(items, list):
                            for it in items:
                                if not isinstance(it, dict):
                                    continue
                                it_id = str(it.get("id") or it.get("payment_id") or "").strip()
                                if it_id == pid_str and _khqrpay_is_paid_obj(it):
                                    return True
    except Exception as e:
        logger.warning("khqrpay.site check payment failed: %s", e)
    return False


async def khqrpay_check_paid_async(payment_id) -> bool:
    api_key = (
        os.getenv('KHQRPAY_API_KEY', '')
        or get_setting('khqrpay_api_key', '')
        or get_setting('bakong_api_key', '')
        or ''
    ).strip()
    return await _khqrpay_check_by_id(api_key, str(payment_id or ""))


async def khqrpay_list_payments_async(limit: int = 20) -> list:
    api_key = (os.getenv('KHQRPAY_API_KEY', '') or get_setting('khqrpay_api_key', '') or '').strip()
    if not api_key:
        return []
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Accept": "application/json",
    }
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as session:
            async with session.get(f"{KHQRPAY_PAYMENTS_URL}?limit={int(limit)}", headers=headers) as resp:
                if resp.status < 400:
                    data = await resp.json(content_type=None)
                    if isinstance(data, dict) and data.get("ok"):
                        return data.get("payments") or data.get("data") or []
    except Exception as e:
        logger.warning("khqrpay.site list payments failed: %s", e)
    return []

# --- BAKONG CLIENT MODULE (KHQRPAY.SITE API) ---


def _get_bakong_api_key() -> str:
    bkg_key = (get_setting('bakong_api_key', '') or get_setting('bakong_token', '') or '').strip()
    khqr_key = (get_setting('khqrpay_api_key', '') or os.getenv('KHQRPAY_API_KEY', '') or '').strip()
    if bkg_key and not bkg_key.startswith("sk_") and khqr_key.startswith("sk_"):
        return khqr_key
    return (bkg_key or khqr_key or os.getenv('BAKONG_TOKEN', '') or '').strip()


async def bakong_fetch_api_qr(amount: float, ref_id: str) -> dict | None:
    """
    Create Bakong KHQR payment via khqrpay.site API:
    POST https://khqrpay.site/api/v1/bakong/create
    """
    api_key = _get_bakong_api_key()
    if not api_key:
        logger.error("Bakong khqrpay.site API key is not configured")
        return None
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    payload = {"amount": round(float(amount), 2)}
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as session:
            async with session.post(KHQRPAY_BAKONG_CREATE_URL, json=payload, headers=headers) as resp:
                data = await resp.json(content_type=None)
                if resp.status < 400 and isinstance(data, dict) and data.get("ok"):
                    qr_str = data.get("qr") or data.get("qr_string")
                    pid = data.get("id") or data.get("payment_id") or str(ref_id)
                    if qr_str:
                        return {
                            "qr_string": qr_str,
                            "transaction_id": str(pid),
                            "checkout_url": data.get("checkout_url"),
                            "merchant_name": data.get("merchant_name"),
                            "md5": data.get("md5"),
                            "amount": data.get("amount"),
                        }
                logger.error("khqrpay.site Bakong create error HTTP %s: %s", resp.status, data)
    except Exception as e:
        logger.error("khqrpay.site Bakong create failed: %s", e)
    return None


async def check_bakong_payment_status(payment_id: str) -> str:
    """
    Check Bakong payment status via khqrpay.site API:
    GET https://khqrpay.site/api/v1/payment?id=... (and /api/v1/payments fallback)
    Returns 'PAID' or 'UNPAID'
    """
    api_key = _get_bakong_api_key()
    if await _khqrpay_check_by_id(api_key, str(payment_id or "")):
        return "PAID"
    return "UNPAID"


async def bakong_check_paid_async(payment_id):
    if not payment_id:
        return False
    return (await check_bakong_payment_status(str(payment_id))) == "PAID"

# --- TRUEMONEY KHQR MODULE (cambodia-bank / EMVCo TRMC + Bakong MD5 Check) ---


def normalize_truemoney_account(account_id: str) -> str:
    acc = str(account_id or "").strip()
    if not acc:
        return ""
    if "@" not in acc:
        acc = f"{acc}@trmc"
    return acc


def generate_truemoney_khqr_string(account_id: str, amount: float, merchant_name: str = "TRUEMONEY STORE", bill_no: str = "") -> str:
    acc = normalize_truemoney_account(account_id)
    if not acc:
        return ""
    if cambodia_bank is not None:
        for fn_name in ("generate_truemoney_khqr", "truemoney_khqr", "generate_khqr", "create_khqr"):
            fn = getattr(cambodia_bank, fn_name, None)
            if callable(fn):
                try:
                    res = fn(acc, round(float(amount), 2))
                    if isinstance(res, str) and res.startswith("0002"):
                        return res
                except Exception:
                    pass

    def tlv(tag: int, val: str) -> str:
        s = str(val)
        b_len = len(s.encode("utf-8"))
        return f"{tag:02d}{b_len:02d}{s}"

    m_name = (merchant_name or "TRUEMONEY STORE").strip()[:25]
    b_no = (bill_no or "").strip()[:25]

    res = tlv(0, "01") + tlv(1, "12")
    res += tlv(29, tlv(0, acc))
    res += tlv(52, "5999")
    res += tlv(53, "840")
    res += tlv(54, f"{float(amount):.2f}")
    res += tlv(58, "KH")
    res += tlv(59, m_name)
    res += tlv(60, "Phnom Penh")
    sub62 = ""
    if b_no:
        sub62 += tlv(1, b_no)
    sub62 += tlv(7, "Terminal")
    if sub62:
        res += tlv(62, sub62)
    payload = res + "6304"
    crc = crc16_ccitt(payload.encode("utf-8"))
    return payload + f"{crc:04X}"


def create_truemoney_khqr_card(qr_string: str, amount: float, merchant_name: str = "TRUEMONEY MERCHANT") -> bytes:
    W, H = 760, 1020
    BG_OUTER = (242, 244, 248)
    CARD_WHITE = (255, 255, 255)
    KHQR_RED = (214, 26, 33)
    TEXT_DARK = (24, 28, 36)
    TEXT_GRAY = (107, 114, 128)
    DASH_GRAY = (205, 210, 218)
    BOX_BORDER = (210, 214, 222)

    img = Image.new("RGB", (W, H), BG_OUTER)
    d = ImageDraw.Draw(img)

    # Rounded White Card
    L, T, R, B = 48, 36, W - 48, H - 36
    radius = 38
    shadow_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow_layer)
    sd.rounded_rectangle((L, T + 4, R, B + 8), radius=radius, fill=(0, 0, 0, 22))
    shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(14))
    img = Image.alpha_composite(img.convert("RGBA"), shadow_layer).convert("RGB")
    d = ImageDraw.Draw(img)

    d.rounded_rectangle((L, T, R, B), radius=radius, fill=CARD_WHITE, outline=(232, 235, 240), width=1)

    # 1. Red KHQR Pill Badge at Top
    pill_w, pill_h = 220, 64
    px1 = (W - pill_w) // 2
    py1 = T + 40
    d.rounded_rectangle((px1, py1, px1 + pill_w, py1 + pill_h), radius=32, fill=KHQR_RED)
    f_khqr = _font(32, bold=True)
    bb_k = d.textbbox((0, 0), "KHQR", font=f_khqr)
    d.text((W // 2 - (bb_k[2] - bb_k[0]) / 2 - bb_k[0], py1 + (pill_h - (bb_k[3] - bb_k[1])) / 2 - bb_k[1] - 1), "KHQR", font=f_khqr, fill=(255, 255, 255))

    # 2. "Works with all banks"
    f_sub = _font(24, bold=True)
    _center(d, "Works with all banks", py1 + pill_h + 26, f_sub, TEXT_GRAY, cx=W // 2)

    # 3. Merchant Name
    m_name = (merchant_name or "TRUEMONEY STORE").strip()[:28]
    f_name = _font(26, bold=True)
    _center(d, m_name, py1 + pill_h + 66, f_name, TEXT_GRAY, cx=W // 2)

    # 4. Amount + Currency (e.g. "1.75 USD")
    amt_str = f"{float(amount):,.2f} USD"
    f_amt = _font(52, bold=True)
    _center(d, amt_str, py1 + pill_h + 108, f_amt, TEXT_DARK, cx=W // 2)

    # 5. Dashed Separator
    dash_y = py1 + pill_h + 188
    dx = L + 34
    while dx < R - 34:
        d.line([(dx, dash_y), (min(dx + 12, R - 34), dash_y)], fill=DASH_GRAY, width=3)
        dx += 24

    # 6. Rounded Border Box + Clean QR Code
    box_size = 450
    bx1 = (W - box_size) // 2
    by1 = dash_y + 34
    d.rounded_rectangle((bx1, by1, bx1 + box_size, by1 + box_size), radius=26, fill=(255, 255, 255), outline=BOX_BORDER, width=3)

    qr = qrcode.QRCode(version=1, error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=10, border=0)
    qr.add_data(str(qr_string).strip())
    qr.make(fit=True)
    q = qr.make_image(fill_color="black", back_color="white").convert("RGB")
    qr_size = 382
    q = q.resize((qr_size, qr_size), Image.NEAREST if q.width <= qr_size else Image.LANCZOS)
    qx = (W - qr_size) // 2
    qy = by1 + (box_size - qr_size) // 2
    img.paste(q, (qx, qy))

    # 7. Bottom Footer Text inside Card
    f_bot1 = _font(24, bold=False)
    f_bot2 = _font(22, bold=False)
    _center(d, "Scan with any bank app to pay", by1 + box_size + 26, f_bot1, TEXT_GRAY, cx=W // 2)
    _center(d, "Works with all banks", by1 + box_size + 60, f_bot2, TEXT_GRAY, cx=W // 2)

    bio = BytesIO()
    img.save(bio, format="PNG")
    bio.seek(0)
    return bio.getvalue()


def _get_truemoney_check_token() -> str:
    return (
        get_setting('truemoney_api_key', '')
        or get_setting('bakong_token', '')
        or get_setting('bakong_api_key', '')
        or os.getenv('BAKONG_TOKEN', '')
        or ''
    ).strip()


async def truemoney_check_paid_async(payment_id: str, md5_hash: str = "", expected_amount: float = 0.0) -> bool:
    if not md5_hash or not expected_amount:
        row = execute_db("SELECT md5, total FROM pending_payments WHERE payment_id=?", (str(payment_id),), fetch=True)
        if row:
            if not md5_hash and row[0]:
                md5_hash = str(row[0]).strip()
            if not expected_amount and len(row) > 1 and row[1] is not None:
                expected_amount = float(row[1])

    if cambodia_bank is not None and md5_hash:
        for fn_name in ("check_payment", "check_transaction_by_md5", "verify_payment"):
            fn = getattr(cambodia_bank, fn_name, None)
            if callable(fn):
                try:
                    res = await asyncio.to_thread(fn, md5_hash)
                    if isinstance(res, dict):
                        tx = res.get("data") if res.get("responseCode") == 0 else res
                        if isinstance(tx, dict) and (tx.get("hash") or tx.get("externalRef") or tx.get("fromAccountId") or str(tx.get("status", "")).upper() in ("PAID", "SUCCESS", "COMPLETED")):
                            return True
                    elif isinstance(res, str) and res.strip().upper() in ("PAID", "SUCCESS", "COMPLETED"):
                        return True
                except Exception:
                    pass

    token = _get_truemoney_check_token()
    if token and md5_hash:
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=12)) as session:
                async with session.post(
                    "https://api-bakong.nbc.gov.kh/v1/check_transaction_by_md5",
                    json={"md5": md5_hash},
                    headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                ) as resp:
                    if resp.status < 400:
                        data = await resp.json(content_type=None)
                        if isinstance(data, dict) and data.get("responseCode") == 0:
                            tx = data.get("data")
                            if isinstance(tx, dict) and (tx.get("hash") or tx.get("externalRef") or tx.get("fromAccountId")):
                                if expected_amount > 0 and tx.get("amount") is not None:
                                    try:
                                        if float(tx.get("amount")) + 0.01 < float(expected_amount):
                                            return False
                                    except Exception:
                                        return False
                                return True
        except Exception as e:
            logger.warning("TrueMoney Bakong MD5 check failed: %s", e)
    return False


# --- RAKSMEYPAY ABA API MODULE (raksmeypay.com) ---

RAKSMEYPAY_REQUEST_BASE = "https://www.raksmeypay.com/payment/request"
RAKSMEYPAY_VERIFY_BASE = "https://www.raksmeypay.com/api/payment/verify"
RAKSMEYPAY_PROFILES_URL = "https://www.raksmeypay.com/api/v1/profiles"


def raksmeypay_build_payment_url(
    transaction_id: str,
    amount: float,
    remark: str = "Payment",
    success_url: str = "https://www.raksmeypay.com",
    profile_id: str = "",
    profile_key: str = "",
) -> str | None:
    pid = (profile_id or get_setting('raksmeypay_profile_id', '') or os.getenv('RAKSMEYPAY_PROFILE_ID', '') or '').strip()
    pkey = (profile_key or get_setting('raksmeypay_profile_key', '') or os.getenv('RAKSMEYPAY_PROFILE_KEY', '') or '').strip()
    if not pid or not pkey:
        return None
    amt_str = f"{round(float(amount), 2):.2f}"
    enc_success = urllib.parse.quote(str(success_url), safe="")
    raw_sig = f"{pkey}{transaction_id}{amt_str}{enc_success}{remark}"
    sig_hash = hashlib.sha1(raw_sig.encode("utf-8")).hexdigest()
    params = urllib.parse.urlencode({
        "transaction_id": str(transaction_id),
        "amount": amt_str,
        "success_url": enc_success,
        "remark": remark,
        "hash": sig_hash,
    })
    return f"{RAKSMEYPAY_REQUEST_BASE}/{urllib.parse.quote(pid, safe='')}?{params}"


async def raksmeypay_create_qr_async(transaction_id: str, amount: float, remark: str = "Payment") -> dict:
    pay_url = raksmeypay_build_payment_url(transaction_id, amount, remark=remark)
    if not pay_url:
        return {"ok": False, "error": "មិនទាន់បានកំណត់ Profile ID ឬ Profile Key របស់ RaksmeyPay ទេ!"}
    qr_string = None
    qr_image = None
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as session:
            async with session.get(pay_url, headers={"Accept": "text/html,application/json"}) as resp:
                if resp.status >= 400:
                    return {"ok": False, "error": f"HTTP {resp.status}"}
                body_text = await resp.text()
                # Try JSON first
                try:
                    j = json.loads(body_text)
                    if isinstance(j, dict):
                        qr_string = j.get("qr_string") or j.get("qr") or j.get("khqr")
                        qr_image = j.get("qr_image")
                except Exception:
                    pass
                # Extract EMVCo KHQR string if embedded in HTML/JS
                if not qr_string:
                    m_qr = re.search(r'(00020101021[12][0-9A-Za-z@._\-\s]{30,300}6304[0-9A-Fa-f]{4})', body_text)
                    if m_qr:
                        qr_string = m_qr.group(1).strip()
                if not qr_image:
                    m_img = re.search(r'(data:image/(?:png|jpeg|jpg);base64,[A-Za-z0-9+/=]+)', body_text)
                    if m_img:
                        qr_image = m_img.group(1)
    except Exception as e:
        logger.warning("RaksmeyPay request fetch warning: %s", e)
    return {"ok": True, "pay_url": pay_url, "qr_string": qr_string, "qr_image": qr_image}


async def raksmeypay_verify_payment_async(transaction_id: str, expected_amount: float = 0.0) -> dict:
    pid = (get_setting('raksmeypay_profile_id', '') or os.getenv('RAKSMEYPAY_PROFILE_ID', '') or '').strip()
    pkey = (get_setting('raksmeypay_profile_key', '') or os.getenv('RAKSMEYPAY_PROFILE_KEY', '') or '').strip()
    if not pid or not pkey or not transaction_id:
        return {"ok": False, "paid": False, "error": "Missing RaksmeyPay credentials"}
    sig_hash = hashlib.sha1(f"{pkey}{transaction_id}".encode("utf-8")).hexdigest()
    verify_url = f"{RAKSMEYPAY_VERIFY_BASE}/{urllib.parse.quote(pid, safe='')}"
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=12)) as session:
            async with session.post(verify_url, data={"transaction_id": str(transaction_id), "hash": sig_hash}) as resp:
                data = await resp.json(content_type=None)
                if not isinstance(data, dict):
                    return {"ok": False, "paid": False, "error": "Invalid JSON response"}
                if data.get("status") == 0:
                    return {"ok": False, "paid": False, "error": str(data.get("err_msg") or "Payment not found")}
                p_status = str(data.get("payment_status") or "").strip().upper()
                p_amt = data.get("payment_amount")
                if p_status == "SUCCESS":
                    if expected_amount > 0 and p_amt is not None:
                        try:
                            if float(p_amt) + 0.01 < float(expected_amount):
                                return {"ok": True, "paid": False, "status": "AMOUNT_MISMATCH", "error": "Amount mismatch"}
                        except Exception:
                            return {"ok": False, "paid": False, "error": "Invalid amount"}
                    return {"ok": True, "paid": True, "status": "SUCCESS", "amount": p_amt}
                return {"ok": True, "paid": False, "status": p_status or "PENDING"}
    except Exception as e:
        logger.warning("RaksmeyPay verify error: %s", e)
        return {"ok": False, "paid": False, "error": str(e)}


def raksmeypay_verify_success_redirect(success_time: str, success_amount: str, bakong_hash: str, transaction_id: str, success_hash: str) -> dict:
    pkey = (get_setting('raksmeypay_profile_key', '') or os.getenv('RAKSMEYPAY_PROFILE_KEY', '') or '').strip()
    if not pkey or not success_amount:
        return {"ok": False, "error": "Missing key or amount"}
    try:
        if (time.time() - int(success_time)) > 180:
            return {"ok": False, "error": "Token expired"}
    except Exception:
        return {"ok": False, "error": "Invalid success_time"}
    b4hash = f"{pkey}{success_time}{success_amount}{bakong_hash}{transaction_id}"
    computed_hash = hashlib.sha1(b4hash.encode("utf-8")).hexdigest()
    if hmac.compare_digest(computed_hash, str(success_hash or "")):
        return {"ok": True, "transaction_id": transaction_id, "amount": success_amount, "bakong_hash": bakong_hash}
    return {"ok": False, "error": "Invalid hash"}


def raksmeypay_verify_webhook_payload(headers: dict, body: dict) -> dict:
    pkey = (get_setting('raksmeypay_profile_key', '') or os.getenv('RAKSMEYPAY_PROFILE_KEY', '') or '').strip()
    wkey = (get_setting('raksmeypay_webhook_key', '') or os.getenv('RAKSMEYPAY_WEBHOOK_KEY', '') or '').strip()
    received_key = ""
    if isinstance(headers, dict):
        for hk, hv in headers.items():
            if str(hk).lower() == "x-api-key":
                received_key = str(hv or "").strip()
                break
    if wkey and not hmac.compare_digest(received_key, wkey):
        return {"ok": False, "code": 401, "error": "Unauthorized"}
    if not isinstance(body, dict):
        return {"ok": False, "code": 400, "error": "Invalid body"}
    tx_id = str(body.get("transaction_id") or "")
    amt = str(body.get("amount") or "")
    bakong_hash = str(body.get("bakong_hash") or "")
    ts = str(body.get("timestamp") or "")
    sig = str(body.get("hash") or "")
    status = str(body.get("status") or "").strip().lower()
    expected_hash = hashlib.sha1(f"{pkey}{ts}{amt}{bakong_hash}{tx_id}".encode("utf-8")).hexdigest()
    if not hmac.compare_digest(expected_hash, sig):
        return {"ok": False, "code": 400, "error": "Invalid signature"}
    if status != "success":
        return {"ok": False, "code": 200, "error": f"Status is {status}"}
    return {"ok": True, "code": 200, "transaction_id": tx_id, "amount": amt, "bakong_hash": bakong_hash}


async def raksmeypay_fetch_profiles_async(api_token: str = "") -> dict:
    token = (api_token or get_setting('raksmeypay_api_token', '') or os.getenv('RAKSMEYPAY_API_TOKEN', '') or '').strip()
    if not token:
        return {"success": False, "message": "Missing API Token"}
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=12)) as session:
            async with session.get(RAKSMEYPAY_PROFILES_URL, headers={"Authorization": f"Bearer {token}"}) as resp:
                data = await resp.json(content_type=None)
                if isinstance(data, dict):
                    return data
    except Exception as e:
        return {"success": False, "message": str(e)}
    return {"success": False, "message": "Unknown error"}


# ====================================================================================================
# [ FSM STATES ]
# ====================================================================================================


class OrderFSM(StatesGroup): custom_qty = State()


class AdminAddCat(StatesGroup): name = State(); icon = State()


class AdminAddItem(StatesGroup): cat_id = State(); name = State(); price = State(); reseller_price = State(); reseller_vip_price = State(); icon = State()


class AdminAddStock(StatesGroup): item_id = State(); keys = State()


class AdminBroadcast(StatesGroup): msg = State()


class AdminReseller(StatesGroup): add_id = State(); add_admin = State(); del_id = State(); add_vip_id = State(); del_vip_id = State()


class AdminChannel(StatesGroup):
    channel_id = State()
    target_type = State()


class AdminStartMedia(StatesGroup): media = State()


class AdminCatMedia(StatesGroup): cat_id = State(); media = State()


class AdminCatDesc(StatesGroup): text = State()


class AdminRenameCat(StatesGroup): name = State(); icon = State()


class AdminRenameItem(StatesGroup): name = State(); icon = State()


class AdminAddInfinite(StatesGroup): data = State()


class AdminPostMedia(StatesGroup): item_id = State(); media = State()


class AdminEditPrice(StatesGroup): new_price = State()


class AdminABA(StatesGroup): api_key = State(); merchant_id = State(); qr_name = State()


class AdminKhqrPay(StatesGroup): api_key = State()


class AdminBakong(StatesGroup): api_key = State(); username_id = State()


class AdminTruemoney(StatesGroup): account_id = State(); api_key = State(); qr_name = State()


class AdminRaksmeypay(StatesGroup): profile_id = State(); profile_key = State(); api_token = State(); webhook_key = State()


class AdminManualQR(StatesGroup): photo = State()


class UserWaitReceipt(StatesGroup): receipt = State()


class AdminClone(StatesGroup): token = State(); owner_id = State()


class AdminContentSetting(StatesGroup): start_text = State(); help_media = State(); contact_url = State()


class AdminSetupEmoji(StatesGroup): emoji = State()


class UserChatAdmin(StatesGroup): message = State()


class AdminReplyChat(StatesGroup): reply_msg = State()


class AdminPremEmojiTarget(StatesGroup):
    waiting_emoji = State()


class AdminBinance(StatesGroup):
    pay_id = State()
    binance_id = State()
    api_key = State()
    api_secret = State()


class UserBinanceOrder(StatesGroup):
    order_id = State()


# ====================================================================================================
# [ ផ្នែក ADMIN - គ្រប់គ្រងទូទៅ ]
# ====================================================================================================


async def render_admin_panel(event, allow_all=True):
    owner_id = get_current_owner()
    uid = event.from_user.id
    execute_db('INSERT OR IGNORE INTO users (id, is_admin) VALUES (?, 0)', (uid,))
    
    rows = [
        [IBtn(text="Manage Product", callback_data="adm_manage_products", style="primary", icon_custom_emoji_id="5312361253610475399", btn_key="manage_products")],
        [IBtn(text="Manage Add Key", callback_data="adm_stock_hub", style="success", icon_custom_emoji_id="5447479640547428304", btn_key="stock_hub"),
         IBtn(text="Manager Reseller", callback_data="adm_reseller", style="primary", icon_custom_emoji_id="6136265963873511020", btn_key="reseller")],
        [IBtn(text="Manage Setting", callback_data="adm_settings", style="primary", icon_custom_emoji_id="6151986639393531426", btn_key="settings"),
         IBtn(text="Broadcast", callback_data="adm_broadcast", style="primary", icon_custom_emoji_id="5260268501515377807", btn_key="broadcast")],
        [IBtn(text="Add Group", callback_data="adm_channel", style="primary", icon_custom_emoji_id="5445221832074483553", btn_key="channel"),
         IBtn(text="Bot Content Setting", callback_data="adm_content_setting", style="primary", icon_custom_emoji_id="6138899547625102613", btn_key="content_setting")]
    ]
    
    if not is_clone_bot() and event.from_user.id == OWNER_ID:
        rows.append([IBtn(text="Clone Bot", callback_data="adm_clone_bot", style="primary", icon_custom_emoji_id="5364125616801073577", btn_key="clone_bot")])
        
    rows.append([
        IBtn(text="ត្រលប់ទៅបូតុងភ្ញៀវ", callback_data="back_to_start", style="danger", icon_custom_emoji_id="5253997076169115797", btn_key="back_to_start")
    ])
    
    kb = InlineKeyboardMarkup(inline_keyboard=rows)
    text = "<tg-emoji emoji-id=\"5890864241388293875\">⚙️</tg-emoji> <b>ផ្ទាំងគ្របគ្រង់អេតមីនឆ្លាតវ័យ</b>\nសូមជ្រើសរើសមុខងារខាងក្រោម៖"
    rendered_text = render_clean_text(text)
    
    if isinstance(event, CallbackQuery):
        try: await event.message.edit_text(rendered_text, reply_markup=kb)
        except Exception:
            try: await event.message.answer(rendered_text, reply_markup=kb)
            except Exception:
                plain = re.sub(r'<[^>]+>', '', rendered_text)
                await event.message.answer(plain, reply_markup=kb, parse_mode=None)
    else:
        try: await event.answer(rendered_text, reply_markup=kb)
        except Exception:
            plain = re.sub(r'<[^>]+>', '', rendered_text)
            try: await event.answer(plain, reply_markup=kb, parse_mode=None)
            except Exception: pass


@dp.message(Command("admin"), StateFilter("*"))
@dp.message(StateFilter("*"), F.text.contains("ADMIN PANEL") | F.text.contains("admin panel") | F.text.contains("អ្នកកាន់បត") | F.text.contains("Admin"))
async def open_admin(msg: Message, state: FSMContext):
    if not is_clone_bot():
        return
    await state.clear()
    uid = msg.from_user.id
    execute_db('INSERT OR IGNORE INTO users (id, is_admin) VALUES (?, 0)', (uid,))
    await render_admin_panel(msg, allow_all=True)


@dp.callback_query(F.data == "admin_panel")
@dp.callback_query(F.data == "back_admin")
async def back_to_admin(call: CallbackQuery, state: FSMContext):
    await state.clear()
    await call.answer()
    await render_admin_panel(call)

# ====================================================================================================
# [ ផ្នែក ADMIN - BOT CONTENT SETTING ]
# ====================================================================================================

# ====================================================================================================
# [ ផ្នែក ADMIN - SETUP EMOJI PREMIUM & DEL START MEDIA ]
# ====================================================================================================


@dp.callback_query(F.data == "adm_del_start_media")
async def adm_del_start_media_handler(call: CallbackQuery):
    execute_db('DELETE FROM settings WHERE key="start_media"')
    await call.answer("✅ បានដក វីដេអូ/រូបភាព /start រួចរាល់!", show_alert=True)
    await render_admin_panel(call)


@dp.callback_query(F.data == "adm_content_setting")
async def adm_content_setting_handler(call: CallbackQuery):
    try: await call.answer()
    except: pass
    curr_msg = get_setting('start_text', DEFAULT_START_TEXT)
    text = f"""<tg-emoji emoji-id="6138899547625102613">📝</tg-emoji> <b>Bot Content Setting ៖</b>
——————————————————————-
<tg-emoji emoji-id="6138589833238422233">💬</tg-emoji> <b>អក្សរ Welcome បច្ចុប្បន្ន៖</b>
{curr_msg}
——————————————————————-"""
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="Edit Welcome", callback_data="adm_edit_start_text", style="primary", icon_custom_emoji_id="5445373981290952548", btn_key="adm_edit_start_text")],
        [IBtn(text="Upload Video / Photo / GIFs", callback_data="adm_set_start_media", style="primary", icon_custom_emoji_id="5445373981290952548", btn_key="adm_set_start_media")],
        [IBtn(text="Del Video / Photo / GiFs", callback_data="adm_del_start_media", style="danger", icon_custom_emoji_id="5445373981290952548", btn_key="adm_del_start_media")],
        [IBtn(text="Back", callback_data="admin_panel", style="danger", icon_custom_emoji_id="6035130900075777681")]
    ])
    try: await call.message.edit_text(render_clean_text(text), reply_markup=kb)
    except: await call.message.answer(render_clean_text(text), reply_markup=kb)


@dp.callback_query(F.data == "adm_set_start_media")
async def adm_set_start_media_handler(call: CallbackQuery, state: FSMContext):
    try: await call.answer()
    except: pass
    await call.message.edit_text("🎬 <b>សូមផ្ញើ វីដេអូ (Video), រូបភាព (Photo), ឬ GIF សម្រាប់បង្ហាញលើសារ /start មកទីនេះ៖</b>", reply_markup=cancel_inline())
    await state.set_state(AdminStartMedia.media)


@dp.message(AdminStartMedia.media)
async def save_start_media_handler(msg: Message, state: FSMContext):
    if msg.video:
        val = f"video:{msg.video.file_id}"
    elif msg.photo:
        val = f"photo:{msg.photo[-1].file_id}"
    elif msg.animation:
        val = f"animation:{msg.animation.file_id}"
    elif msg.document:
        val = f"animation:{msg.document.file_id}"
    else:
        return await msg.answer("❌ សូមផ្ញើជា វីដេអូ រូបភាព ឬ GIF!", reply_markup=cancel_inline())
        
    execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('start_media', val))
    await msg.answer("✅ បានដាក់ Video / Photo / GIFs សម្រាប់ /start ជោគជ័យ!", reply_markup=admin_back_inline("adm_content_setting"))
    await state.clear()


@dp.callback_query(F.data == "adm_del_start_media")
async def adm_del_start_media_handler(call: CallbackQuery):
    execute_db('DELETE FROM settings WHERE key="start_media"')
    try: await call.answer("✅ បានដក Video / Photo / GIFs (/start) រួចរាល់!", show_alert=True)
    except: pass
    await adm_content_setting_handler(call)


@dp.callback_query(F.data == "adm_edit_start_text")
async def adm_edit_start_text_prompt(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("✏️ សូមវាយបញ្ចូលសារជូនដំណឹងថ្មីសម្រាប់ពេលចុច /start ៖", reply_markup=cancel_inline())
    await state.set_state(AdminContentSetting.start_text)
    await call.answer()


@dp.message(AdminContentSetting.start_text)
async def save_start_text(msg: Message, state: FSMContext):
    new_text = msg.html_text if msg.html_text else msg.text
    execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('start_text', new_text))
    await msg.answer("✅ បានកែសារជូនដំណឹងជោគជ័យ!")
    await state.clear()

# ====================================================================================================
# [ ផ្នែក ADMIN - មើលស្តុក ( VIEWS STOCK ) & Manage Stock & Clone Bot & Others ... ]
# ====================================================================================================


@dp.callback_query(F.data == "adm_set_help_media")
async def adm_set_help_media_handler(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("✏️ សូមផ្ញើ វីដេអូ / រូបភាព / ឬអត្ថបទ សម្រាប់បង្ហាញពេល User ចុច /help ៖", reply_markup=cancel_inline())
    await state.set_state(AdminContentSetting.help_media)
    await call.answer()


@dp.message(AdminContentSetting.help_media)
async def save_help_media_handler(msg: Message, state: FSMContext):
    cap = msg.html_text if (msg.caption or msg.text) else ""
    if msg.video:
        val = f"video:{msg.video.file_id}:{cap}"
    elif msg.photo:
        val = f"photo:{msg.photo[-1].file_id}:{cap}"
    elif msg.text:
        val = f"text:{msg.html_text}"
    else:
        return await msg.answer("❌ សូមផ្ញើជា វីដេអូ រូបភាព ឬ អត្ថបទ!", reply_markup=cancel_inline())

    execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('help_media', val))
    await msg.answer("✅ បានដាក់ វីដេអូ/រូបភាព/អត្ថបទ សម្រាប់ /help ជោគជ័យ!")
    await state.clear()


@dp.callback_query(F.data == "adm_del_help_media")
async def adm_del_help_media_handler(call: CallbackQuery):
    execute_db('DELETE FROM settings WHERE key="help_media"')
    await call.answer("✅ បានដក វីដេអូ/រូបភាព/អត្ថបទ (/help) រួចរាល់!", show_alert=True)
    await adm_content_setting_handler(call)


@dp.callback_query(F.data == "adm_stock_hub")
async def adm_stock_hub_handler(call: CallbackQuery):
    try: await call.answer()
    except Exception: pass
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="Add Stock / ដោយដៃ", callback_data="adm_manage_stock", style="success", icon_custom_emoji_id="5444908424015934570", btn_key="adm_manage_stock")],
        [IBtn(text="មើលស្តុក", callback_data="adm_view_stock", style="primary", icon_custom_emoji_id="5447607759421863856", btn_key="adm_view_stock")],
        [IBtn(text="Back", callback_data="back_admin", style="danger", icon_custom_emoji_id="6035130900075777681")]
    ])
    await call.message.edit_text(
        "<tg-emoji emoji-id=\"5447479640547428304\">📦</tg-emoji> <b>គ្រុបគ្រង (add stock / views Stock )</b>\nសូមជ្រើសរើសមុខងារខាងក្រោម៖",
        reply_markup=kb
    )


@dp.callback_query(F.data == "adm_view_stock")
async def adm_view_stock_handler(call: CallbackQuery):
    try: await call.answer()
    except Exception: pass
    cats = execute_db('SELECT id, name, icon FROM categories', fetchall=True)
    if not cats: return await call.answer("មិនមានទិន្នន័យទេ!", show_alert=True)
    kb = [[IBtn(text=c[1], callback_data=f"vstk_cat_{c[0]}", style="primary", icon_custom_emoji_id=c[2])] for c in cats]
    kb.append([IBtn(text="Back", callback_data="adm_stock_hub", style="danger", icon_custom_emoji_id="6035130900075777681")])
    text = "<tg-emoji emoji-id=\"6143084439204275121\">📊</tg-emoji>មើលស្តុកផលលិតផល \nជ្រើសរើស tier ដើម្បីមើល Keyលម្អិត៖"
    await call.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))
    await call.answer()


@dp.callback_query(F.data.startswith("vstk_cat_"))
async def vstk_cat_handler(call: CallbackQuery):
    cat_id = int(call.data.split("_")[2])
    items = execute_db('SELECT id, name, icon FROM items WHERE cat_id=?', (cat_id,), fetchall=True)
    kb = []
    for i in items:
        stk = execute_db('SELECT COUNT(*) FROM stock WHERE item_id=? AND is_sold=0', (i[0],), fetch=True)[0]
        kb.append([IBtn(text=f"{i[1]} ({stk})", callback_data=f"vstk_itm_{i[0]}", style="primary", icon_custom_emoji_id=i[2])])
    kb.append([IBtn(text="Back", callback_data="adm_view_stock", style="danger", icon_custom_emoji_id="6035130900075777681")])
    await call.message.edit_text("ជ្រើសរើសទំនិញដើម្បីមើល Key លម្អិត៖", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))
    await call.answer()


@dp.callback_query(F.data.startswith("vstk_itm_"))
async def vstk_itm_handler(call: CallbackQuery):
    item_id = int(call.data.split("_")[2])
    item_info = execute_db('SELECT name, post_media FROM items WHERE id=?', (item_id,), fetch=True)
    item_name = item_info[0] if item_info else "ទំនិញ"
    post_media = item_info[1] if item_info else None
    
    keys = execute_db('SELECT key_data, type FROM stock WHERE item_id=? AND is_sold=0', (item_id,), fetchall=True)
    
    if not keys and not post_media:
        await call.answer("អស់ស្តុកហើយ និងមិនទាន់មាន Media ទេ!", show_alert=True)
        return
        
    text = f"📦 <b>ព័ត៌មានស្តុក៖ {item_name}</b>\n\n"
    if keys:
        text += f"🔑 <b>Key ដែលមានក្នុងស្តុក ({len(keys)}):</b>\n"
        for k in keys:
            if k[1] == 'text': text += f"• <code>{k[0]}</code>\n"
            else: text += f"• [File/Media] {k[0].split(':')[0]}\n"
    else:
        text += "⚠️ <i>មិនមាន Key (Text) ក្នុងស្តុកទេ</i>\n"
        
    if post_media:
        text += "\n📂 <b>File/Media ពេលទិញរួច៖</b> មានកំណត់ (កំពុងផ្ញើជូនខាងក្រោម)"
        
    if len(text) > 4000: text = text[:4000] + "\n... (ច្រើនពេក)"
    kb = InlineKeyboardMarkup(inline_keyboard=[[IBtn(text="Back", callback_data="adm_view_stock", style="danger", icon_custom_emoji_id="6035130900075777681")]])
    try:
        await call.message.edit_text(text, reply_markup=kb)
    except: pass
    
    # ផ្ញើ File/Media ពេលទិញរួច (post_media) មកបង្ហាញជូន
    if post_media:
        media_list = []
        try:
            loaded = json.loads(post_media)
            if isinstance(loaded, list): media_list = loaded
            elif isinstance(loaded, dict): media_list = [loaded]
        except:
            if ':' in post_media:
                m_type, content = post_media.split(':', 1)
                media_list = [{'type': m_type, 'content': content, 'caption': None}]
                
        for pm in media_list:
            m_type, content, cap = pm.get('type'), pm.get('content'), pm.get('caption') or None
            pm_cap = f"📁 [File/Media ពេលទិញរួច - {item_name}]\n{cap}" if cap else f"📁 [File/Media ពេលទិញរួច - {item_name}]"
            try:
                if m_type == 'photo': await call.bot.send_photo(call.message.chat.id, content, caption=pm_cap)
                elif m_type == 'video': await call.bot.send_video(call.message.chat.id, content, caption=pm_cap)
                elif m_type == 'document': await call.bot.send_document(call.message.chat.id, content, caption=pm_cap)
                elif m_type == 'audio': await call.bot.send_audio(call.message.chat.id, content, caption=pm_cap)
                elif m_type == 'voice': await call.bot.send_voice(call.message.chat.id, content, caption=pm_cap)
                elif m_type == 'text': await call.bot.send_message(call.message.chat.id, f"📝 [សារ/Link ពេលទិញរួច - {item_name}]\n{content}")
            except Exception as e:
                logger.error(f"Error previewing post_media: {e}")

    # បើមានស្តុកជា File/Media (photo/video/document) ផ្ទាល់ក្នុង stock
    if keys:
        for k in keys:
            if k[1] != 'text' and ':' in k[0]:
                m_type, m_id = k[0].split(':', 1)
                try:
                    if m_type == 'photo': await call.bot.send_photo(call.message.chat.id, m_id, caption=f"📦 [រូបភាពក្នុងស្តុក - {item_name}]")
                    elif m_type == 'video': await call.bot.send_video(call.message.chat.id, m_id, caption=f"📦 [វីដេអូក្នុងស្តុក - {item_name}]")
                    elif m_type == 'document': await call.bot.send_document(call.message.chat.id, m_id, caption=f"📦 [File ក្នុងស្តុក - {item_name}]")
                except Exception as e:
                    logger.error(f"Error previewing file stock: {e}")

    await call.answer()


@dp.callback_query(F.data == "adm_manage_stock")
async def adm_manage_stock(call: CallbackQuery):
    try: await call.answer()
    except Exception: pass
    cats = execute_db('SELECT id, name, icon FROM categories', fetchall=True)
    if not cats: return await call.answer("មិនមានទិន្នន័យទេ!", show_alert=True)
    kb = [[IBtn(text=c[1], callback_data=f"mstk_cat_{c[0]}", style="primary", icon_custom_emoji_id=c[2])] for c in cats]
    kb.append([IBtn(text="Back", callback_data="adm_stock_hub", style="danger", icon_custom_emoji_id="6035130900075777681")])
    text = "<tg-emoji emoji-id=\"6138899547625102613\">📦</tg-emoji>ផ្ទាំងគ្រុបគ្រងស្តុកលឿនរហ័ស \n👉 សូមជ្រើសរើសឈ្មោះ ផលលិតផល ខាងក្រោមដើម្បីគ្រុបស្តុក៖"
    await call.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))
    await call.answer()


@dp.callback_query(F.data.startswith("mstk_cat_"))
async def mstk_cat_handler(call: CallbackQuery):
    cat_id = int(call.data.split("_")[2])
    items = execute_db('SELECT id, name, icon FROM items WHERE cat_id=?', (cat_id,), fetchall=True)
    kb = []
    for i in items:
        kb.append([IBtn(text=i[1], callback_data=f"stkopt_{i[0]}", style="primary", icon_custom_emoji_id=i[2])])
    kb.append([IBtn(text="Back", callback_data="adm_manage_stock", style="danger", icon_custom_emoji_id="6035130900075777681")])
    await call.message.edit_text("👉 សូមជ្រើសរើសទំនិញ៖", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))
    await call.answer()


@dp.callback_query(F.data.startswith("stkopt_"))
async def stk_options(call: CallbackQuery):
    item_id = int(call.data.split("_")[1])
    inf_row = execute_db('SELECT is_infinite FROM items WHERE id=?', (item_id,), fetch=True)
    is_inf = inf_row[0] if inf_row and inf_row[0] else 0
    if not is_inf:
        inf_btns = [IBtn(text="អេតស្តុកមិនចេះអស់", callback_data=f"addinf_{item_id}", style="primary", icon_custom_emoji_id="5447387942995655277", btn_key="addinf")]
    else:
        inf_btns = [
            IBtn(text="កែស្តុកមិនចេះអស់", callback_data=f"addinf_{item_id}", style="primary", icon_custom_emoji_id="5447387942995655277", btn_key="addinf"),
            IBtn(text="ដកស្តុកមិនចេះអស់", callback_data=f"delinf_{item_id}", style="danger", icon_custom_emoji_id="5258130763148172425", btn_key="delinf")
        ]
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="Add Key", callback_data=f"addstk_{item_id}", style="success", icon_custom_emoji_id="5397916757333654639", btn_key="addstk"),
         IBtn(text="ទាញយក", callback_data=f"dlstk_{item_id}", style="primary", icon_custom_emoji_id="5307746710682869587", btn_key="dlstk"),
         IBtn(text="ដក Key", callback_data=f"clrstk_{item_id}", style="danger", icon_custom_emoji_id="5258130763148172425", btn_key="clrstk")],
        inf_btns,
        [IBtn(text="Back", callback_data="adm_manage_stock", style="danger", icon_custom_emoji_id="6035130900075777681")]
    ])
    text = "<tg-emoji emoji-id=\"6138721800403559725\">👇</tg-emoji>សូមជ្រើសរើសបូតុងខាងក្រោម៖"
    await call.message.edit_text(text, reply_markup=kb)
    await call.answer()


@dp.callback_query(F.data.startswith("dlstk_"))
async def dl_stock(call: CallbackQuery, bot: Bot):
    item_id = int(call.data.split("_")[1])
    keys = execute_db('SELECT key_data FROM stock WHERE item_id=? AND is_sold=0 AND type="text"', (item_id,), fetchall=True)
    if not keys: return await call.answer("គ្មាន Key (Text) សម្រាប់ទាញយកទេ!", show_alert=True)
    content = "\n".join([k[0] for k in keys])
    bio = BytesIO(content.encode('utf-8'))
    item_name = execute_db('SELECT name FROM items WHERE id=?', (item_id,), fetch=True)[0]
    await bot.send_document(call.message.chat.id, BufferedInputFile(bio.getvalue(), filename=f"{item_name}_keys.txt"))
    await call.answer("✅ បានទាញយក!", show_alert=True)


@dp.callback_query(F.data == "adm_clone_bot")
async def adm_clone_bot_menu(call: CallbackQuery):
    if is_clone_bot() or call.from_user.id != OWNER_ID: return await call.answer("គ្មានសិទ្ធិទេ!", show_alert=True)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="Clone Bots", callback_data="cb_add", style="success", icon_custom_emoji_id="5258362837411045098")],
        [IBtn(text="My Bots", callback_data="cb_list", style="primary", icon_custom_emoji_id="5258093637450866522")],
        [IBtn(text="Back", callback_data="back_admin", style="danger", icon_custom_emoji_id="6035130900075777681")]
    ])
    text = "<tg-emoji emoji-id=\"5364125616801073577\">🤖</tg-emoji>Clone Bot សូមបងរើសមីនុយខាងក្រោមដ៏ឆ្លាតវ័យមួយនេះ៖"
    await call.message.edit_text(text, reply_markup=kb)
    await call.answer()


@dp.callback_query(F.data == "cb_add")
async def cb_add_prompt(call: CallbackQuery, state: FSMContext):
    if is_clone_bot() or call.from_user.id != OWNER_ID: return await call.answer("គ្មានសិទ្ធិទេ!", show_alert=True)
    text = "<tg-emoji emoji-id=\"5258362837411045098\">➕</tg-emoji>សូមបងដាក់ Token ឬ API Bots ដែលបងបានមកពីរ @botfather បងអាចយកមកដាក់ទីនេះបានខ្ញុំនឹងទាញយកហើយដំណើរការដោយស្វ័យប្រវត្តិអោយមង  ( ឧ . 12345678:VBCxz******************** )"
    await call.message.edit_text(text, reply_markup=cancel_inline())
    await state.set_state(AdminClone.token)
    await call.answer()


@dp.message(AdminClone.token)
async def cb_save_token(msg: Message, state: FSMContext):
    token = msg.text.strip()
    test_bot = Bot(token=token)
    try:
        me = await test_bot.get_me()
        await test_bot.session.close()
        await state.update_data(token=token, username=me.username, first_name=me.first_name)
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [IBtn(text="ដាក់ ID ខ្ញុំផ្ទាល់", callback_data="cb_owner_me", style="primary")],
            [IBtn(text="បោះបង់", callback_data="cancel_action", style="danger", icon_custom_emoji_id="6102914615107133393")]
        ])
        await msg.answer(f"✅ Token ត្រឹមត្រូវ (@{me.username})!\n\n👑 សូមបញ្ចូល <b>Telegram User ID</b> របស់ម្ចាស់បតនេះ ដើម្បីអោយគេមានសិទ្ធិជា Admin គ្រប់គ្រងបតដោយខ្លួនឯងទាំងអស់៖", reply_markup=kb)
        await state.set_state(AdminClone.owner_id)
    except Exception as e:
        try: await test_bot.session.close()
        except: pass
        await msg.answer("❌ Token មិនត្រឹមត្រូវ! សូមព្យាយាមម្តងទៀត៖", reply_markup=cancel_inline())


@dp.callback_query(AdminClone.owner_id, F.data == "cb_owner_me")
async def cb_save_owner_me(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    token, username, first_name = data['token'], data['username'], data['first_name']
    owner_uid = call.from_user.id
    bot_id = execute_db('INSERT INTO cloned_bots (token, bot_username, bot_name, owner_id) VALUES (?, ?, ?, ?)', (token, username, first_name, owner_uid), db_path='vbenstore.db')
    await start_cloned_bot(token, bot_id)
    await call.message.edit_text(f"✅ បានបន្ថែម Bot: @{username}\n👑 Owner ID: <code>{owner_uid}</code>\nកំពុងដំណើរការពេញលេញហើយឥឡូវនេះ! (ទិន្នន័យ និងមុខងារ Admin ដាច់ដោយឡែក ១០០%)")
    await state.clear()
    await call.answer()


@dp.message(AdminClone.owner_id)
async def cb_save_owner_id(msg: Message, state: FSMContext):
    try: owner_uid = int(msg.text.strip())
    except: return await msg.answer("❌ សូមបញ្ចូល User ID ជាលេខត្រឹមត្រូវ!", reply_markup=cancel_inline())
    data = await state.get_data()
    token, username, first_name = data['token'], data['username'], data['first_name']
    bot_id = execute_db('INSERT INTO cloned_bots (token, bot_username, bot_name, owner_id) VALUES (?, ?, ?, ?)', (token, username, first_name, owner_uid), db_path='vbenstore.db')
    await start_cloned_bot(token, bot_id)
    await msg.answer(f"✅ បានបន្ថែម Bot: @{username}\n👑 Owner ID: <code>{owner_uid}</code>\nកំពុងដំណើរការពេញលេញហើយឥឡូវនេះ! (ទិន្នន័យ និងមុខងារ Admin ដាច់ដោយឡែក ១០០%)")
    await state.clear()


@dp.callback_query(F.data == "cb_list")
async def cb_list(call: CallbackQuery):
    if is_clone_bot() or call.from_user.id != OWNER_ID: return await call.answer("គ្មានសិទ្ធិទេ!", show_alert=True)
    bots = execute_db('SELECT id, bot_username, bot_name FROM cloned_bots', fetchall=True, db_path='vbenstore.db')
    if not bots: return await call.answer("មិនទាន់មាន Bot ទេ!", show_alert=True)
    kb = [[IBtn(text=f"@{b[1]}", callback_data=f"cbmng_{b[0]}", style="primary", icon_custom_emoji_id="5258093637450866522")] for b in bots]
    kb.append([IBtn(text="Back", callback_data="adm_clone_bot", style="danger", icon_custom_emoji_id="6035130900075777681")])
    await call.message.edit_text("ជ្រើសរើស Bot របស់អ្នក៖", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))
    await call.answer()


@dp.callback_query(F.data.startswith("cbmng_"))
async def cb_manage(call: CallbackQuery):
    if is_clone_bot() or call.from_user.id != OWNER_ID: return await call.answer("គ្មានសិទ្ធិទេ!", show_alert=True)
    bot_id = int(call.data.split("_")[1])
    b = execute_db('SELECT token, bot_username, bot_name, owner_id, is_active FROM cloned_bots WHERE id=?', (bot_id,), fetch=True, db_path='vbenstore.db')
    if not b: return await call.answer("រកមិនឃើញទេ!", show_alert=True)
    is_active = b[4]
    status_text = "កំពុងដំណើរការ 🟢" if is_active else "បានបញ្ឈប់ 🔴"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="▶ចាប់ផ្ដើម Bot", callback_data=f"cbstart_{bot_id}", style="success"), IBtn(text="បពា្ឈប់ Bot", callback_data=f"cbstop_{bot_id}", style="danger")],
        [IBtn(text="លុប បត", callback_data=f"cbdel_{bot_id}", style="danger", icon_custom_emoji_id="5258130763148172425")],
        [IBtn(text="Back", callback_data="cb_list", style="primary", icon_custom_emoji_id="6035130900075777681")]
    ])
    text = f"""<tg-emoji emoji-id="5258093637450866522">🤖</tg-emoji> <b>Username Bot:</b> @{b[1]}\n<tg-emoji emoji-id="5258328383183396223">🏷</tg-emoji> <b>Name Bot:</b> {b[2]}\n<tg-emoji emoji-id="5258215635996908355">🔑</tg-emoji> <b>Token Bot:</b> <code>{b[0][:15]}...</code>\n<tg-emoji emoji-id="5841276284155467413">👑</tg-emoji> <b>ID Owner Bot:</b> {b[3]}\n📊 <b>Status:</b> {status_text}"""
    await call.message.edit_text(text, reply_markup=kb)
    await call.answer()


@dp.callback_query(F.data.startswith("cbstart_"))
async def cb_start(call: CallbackQuery):
    bot_id = int(call.data.split("_")[1])
    b = execute_db('SELECT token FROM cloned_bots WHERE id=?', (bot_id,), fetch=True, db_path='vbenstore.db')
    execute_db('UPDATE cloned_bots SET is_active=1 WHERE id=?', (bot_id,), db_path='vbenstore.db')
    if bot_id not in cloned_bot_tasks: await start_cloned_bot(b[0], bot_id)
    await call.answer("✅ បានចាប់ផ្តើម Bot!", show_alert=True)
    await cb_manage(call) 


@dp.callback_query(F.data.startswith("cbstop_"))
async def cb_stop(call: CallbackQuery):
    bot_id = int(call.data.split("_")[1])
    execute_db('UPDATE cloned_bots SET is_active=0 WHERE id=?', (bot_id,), db_path='vbenstore.db')
    if bot_id in cloned_bot_tasks:
        cloned_bot_tasks[bot_id]['task'].cancel()
        del cloned_bot_tasks[bot_id]
    await call.answer("✅ បានបញ្ឈប់ Bot!", show_alert=True)
    await cb_manage(call) 


@dp.callback_query(F.data.startswith("cbdel_"))
async def cb_del(call: CallbackQuery):
    bot_id = int(call.data.split("_")[1])
    execute_db('DELETE FROM cloned_bots WHERE id=?', (bot_id,), db_path='vbenstore.db')
    if bot_id in cloned_bot_tasks:
        cloned_bot_tasks[bot_id]['task'].cancel()
        del cloned_bot_tasks[bot_id]
    await call.answer("✅ បានលុប Bot!", show_alert=True)
    await cb_list(call)

# ====================================================================================================
# [ ផ្នែក USER - មីនុយទូទៅ ]
# ====================================================================================================


def resolve_contact_admin_url() -> str:
    contact_uid = (get_setting("contact_admin_user_id", "") or "").strip()
    if contact_uid.isdigit():
        return f"tg://user?id={contact_uid}"
    contact_url = (get_setting("contact_admin_url", "https://t.me/Vbenstore168") or "https://t.me/Vbenstore168").strip()
    if contact_url.startswith("tg://user?id="):
        return contact_url
    uname = contact_url.replace("https://t.me/", "").replace("http://t.me/", "").lstrip("@").strip("/")
    if uname:
        row = execute_db("SELECT id FROM users WHERE LOWER(username)=LOWER(?)", (uname,), fetch=True)
        if row and row[0]:
            return f"tg://user?id={row[0]}"
        if uname.lower() == "vbenstore168":
            return f"tg://user?id={get_current_owner()}"
        return f"https://t.me/{uname}"
    return f"tg://user?id={get_current_owner()}"


def get_start_inline_kb(is_admin=False):
    contact_target = resolve_contact_admin_url()
    rows = [
        [IBtn(text="Buy Now / ទិញឥឡូវនេះ", callback_data="buy_now_inline", style="success", icon_custom_emoji_id="5445146945024720188", btn_key="buynow")],
        [IBtn(text="Top Up / បព្ចូាលទឹកប្រាក់", callback_data="topup_menu", style="primary", icon_custom_emoji_id="5447579253723918909", btn_key="topup")],
        [IBtn(text="My Orders / ការបព្ជាទិញរបស់ខ្ញុំ", callback_data="my_orders_cb", style="primary", icon_custom_emoji_id="5445023138297447592", btn_key="myorders")],
        [IBtn(text="Balance / តុល្យភាព", callback_data="my_balance", style="primary", icon_custom_emoji_id="5444960062407732826", btn_key="balance")],
        [IBtn(text="Contact Admin / ទាក់ទងអ្នកគ្រប់គ្រង", url=contact_target, style="success", icon_custom_emoji_id="5445046442789999895", btn_key="contact")],
    ]
    if is_admin:
        rows.append([IBtn(text="ADMIN PANEL / អ្នកកាន់បត", callback_data="admin_panel", style="danger", icon_custom_emoji_id="5444869180899752137", btn_key="adminpanel")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def has_active_pending_qr(uid: int) -> bool:
    now = time.time()
    rows = execute_db(
        "SELECT payment_id, pay_type, created_at FROM pending_payments WHERE user_id=? AND is_done=0",
        (uid,), fetchall=True
    ) or []
    for pid, ptype, created_at in rows:
        age = now - float(created_at or 0)
        ttl = 600
        if age < ttl:
            return True
        else:
            execute_db("UPDATE pending_payments SET is_done=3 WHERE payment_id=?", (pid,))
    return False


async def show_start_screen(event, current_bot: Bot):
    uid = event.from_user.id
    owner_id = get_current_owner()
    u_name = escape_html(event.from_user.first_name or "Friend")
    try:
        me = await current_bot.get_me()
        bot_name = escape_html(me.first_name or "Store Bot")
    except Exception:
        bot_name = "Store Bot"

    res = execute_db('SELECT is_admin FROM users WHERE id=?', (uid,), fetch=True)
    is_admin = res[0] if res else 0

    raw_text = get_setting('start_text', DEFAULT_START_TEXT) or DEFAULT_START_TEXT
    text = render_clean_text(raw_text.replace("{name}", u_name).replace("{bot_name}", bot_name))
    inline_kb = get_start_inline_kb(is_admin=(bool(is_admin) or uid == owner_id))

    chat_id = event.message.chat.id if isinstance(event, CallbackQuery) else event.chat.id

    # Delete previous /start menu message & previous /start command message if any
    prev_mid = get_setting(f"last_start_msg_{uid}")
    if prev_mid and str(prev_mid).isdigit():
        try:
            await current_bot.delete_message(chat_id, int(prev_mid))
        except Exception:
            pass

    if isinstance(event, Message):
        prev_cmd_mid = get_setting(f"last_start_cmd_msg_{uid}")
        if prev_cmd_mid and str(prev_cmd_mid).isdigit():
            try:
                await current_bot.delete_message(chat_id, int(prev_cmd_mid))
            except Exception:
                pass
        execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', (f"last_start_cmd_msg_{uid}", str(event.message_id)))

    if isinstance(event, CallbackQuery):
        try: await event.message.delete()
        except Exception: pass

    start_media = get_setting('start_media')
    sent_start_msg = None
    media_sent = False
    if start_media and ':' in str(start_media):
        try:
            m_type, m_id = start_media.split(':', 1)
            if m_type == 'photo':
                sent_start_msg = await current_bot.send_photo(chat_id, m_id, caption=text, reply_markup=inline_kb)
                media_sent = True
            elif m_type == 'video':
                sent_start_msg = await current_bot.send_video(chat_id, m_id, caption=text, reply_markup=inline_kb)
                media_sent = True
            elif m_type == 'animation':
                sent_start_msg = await current_bot.send_animation(chat_id, m_id, caption=text, reply_markup=inline_kb)
                media_sent = True
        except Exception as e:
            logger.warning(f"Failed to send start_media photo/video: {e}")
            execute_db("DELETE FROM settings WHERE key='start_media'")
            media_sent = False

    if not media_sent:
        try:
            sent_start_msg = await current_bot.send_message(chat_id, text, reply_markup=inline_kb)
        except Exception as e:
            logger.error(f"Error sending start text message: {e}")

    if sent_start_msg:
        execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', (f"last_start_msg_{uid}", str(sent_start_msg.message_id)))


@dp.message(CommandStart(), StateFilter("*"))
async def cmd_start(msg: Message, state: FSMContext, bot: Bot):
    await state.clear()
    owner_id = get_current_owner()
    user_exists = execute_db('SELECT id FROM users WHERE id=?', (msg.from_user.id,), fetch=True)
    if not user_exists:
        is_adm_init = 1 if msg.from_user.id == owner_id else 0
        execute_db('INSERT INTO users (id, is_admin, first_name, username) VALUES (?, ?, ?, ?)', (msg.from_user.id, is_adm_init, msg.from_user.first_name, msg.from_user.username))
        u_name = msg.from_user.first_name or "Unknown"
        u_user = f"@{msg.from_user.username}" if msg.from_user.username else "គ្មាន"
        kh_now = datetime.utcnow() + timedelta(hours=7)
        now_str = kh_now.strftime("%d-%m-%Y %I:%M:%S %p")
        alert_text = f"""━━━━━━━━━━━━━━━━━━━━ 
🆕 <b>អតថិជនថ្មី</b> 
━━━━━━━━━━━━━━━━━━━━ 
· លេខសម្គាល់ : <code>{msg.from_user.id}</code>
· ឈ្មោះអ្នកប្រើ : <b>{u_name}</b> ({u_user})
· ចូល : <b>{now_str}</b> 
━━━━━━━━━━━━━━━━━━━━ 
❤️ សូមបងបព្ជាទិញសេវាកម្មដែលមានក្នុង bot ចុះបង! 🙏
━━━━━━━━━━━━━━━━━━━━"""
        await alert_to_channel(alert_text, bot)

    await show_start_screen(msg, bot)

# ----------------- SHOP FLOW -----------------


@dp.callback_query(F.data == "buy_now_direct")
@dp.callback_query(F.data == "buy_now_inline")
async def buy_now_inline_handler(call: CallbackQuery, bot: Bot):
    await send_categories(call, bot)
    await call.answer()


@dp.callback_query(F.data == "back_to_start")
async def back_to_start_handler(call: CallbackQuery, bot: Bot):
    await show_start_screen(call, bot)
    await call.answer()


@dp.message(StateFilter("*"), F.text.contains("BUY NOW") | F.text.contains("Buy Now") | F.text.contains("ទិញឥឡូវនេះ"))
@dp.message(Command("shop"))
@dp.message(Command("buy"))
async def shop_categories(msg: Message, state: FSMContext, bot: Bot):
    await state.clear()
    await send_categories(msg, bot)

# (Commands /orders, /contact, /help, /share completely removed as requested)

# ----------------- CHAT ADMIN FLOW -----------------


@dp.message(Command("chat_admin"))
async def cmd_chat_admin(msg: Message):
    text = "<tg-emoji emoji-id=\"5282855515481711638\">ℹ️</tg-emoji> ចង់ដឹងព័ត៍មានសូមបងចុចបូតុងខាងក្រោមដើម្បីនិយាយជាមួយ Admin"
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        IBtn(text="Chat Admin / ឆាត អេតមីន", callback_data="user_chat_admin_click", style="primary", icon_custom_emoji_id="5235570365094188078")
    ]])
    await msg.answer(text, reply_markup=kb)


@dp.callback_query(F.data == "user_chat_admin_click")
async def user_chat_admin_click_handler(call: CallbackQuery, state: FSMContext):
    text = "<tg-emoji emoji-id=\"5235570365094188078\">💬</tg-emoji> សូមបងវាយសារដែលចង់ធ្ញើទៅ Admin វាយធ្ញើមកទីនេះមក"
    await call.message.edit_text(text, reply_markup=cancel_inline())
    await state.set_state(UserChatAdmin.message)
    await call.answer()


@dp.message(UserChatAdmin.message)
async def user_send_chat_admin(msg: Message, state: FSMContext, bot: Bot):
    await state.clear()
    await msg.answer("<tg-emoji emoji-id=\"5472239203590888751\">⏳</tg-emoji> Admin កំពង់មើលសារបឹងឆ្លើយតបវិញឆាប់ៗ.....")
    
    uid = msg.from_user.id
    u_name = escape_html(msg.from_user.first_name or "Unknown")
    u_user = f"@{msg.from_user.username}" if msg.from_user.username else "គ្មាន"
    admin_cap = f"💬 <b>សារថ្មីពីសមាជិក (Chat Admin):</b>\n- ID: <code>{uid}</code>\n- Name: {u_name}\n- Username: {u_user}\n━━━━━━━━━━━━━━━━━━━━\n"
    
    reply_kb = InlineKeyboardMarkup(inline_keyboard=[[
        IBtn(text="Reply Chat / តបឆាត", callback_data=f"adm_reply_chat_{uid}", style="primary", icon_custom_emoji_id="5188481279963715781")
    ]])
    
    owner_id = get_current_owner()
    admins = execute_db('SELECT id FROM users WHERE is_admin=1', fetchall=True) or [(owner_id,)]
    admin_ids = set([a[0] for a in admins] + [owner_id])
    
    for adm_id in admin_ids:
        try:
            if msg.text:
                await bot.send_message(adm_id, admin_cap + f"📝 <b>សារ៖</b>\n{msg.html_text}", reply_markup=reply_kb)
            elif msg.photo:
                await bot.send_photo(adm_id, msg.photo[-1].file_id, caption=admin_cap + f"📝 <b>សារ៖</b>\n{msg.html_text if msg.caption else ''}", reply_markup=reply_kb)
            elif msg.video:
                await bot.send_video(adm_id, msg.video.file_id, caption=admin_cap + f"📝 <b>សារ៖</b>\n{msg.html_text if msg.caption else ''}", reply_markup=reply_kb)
            elif msg.document:
                await bot.send_document(adm_id, msg.document.file_id, caption=admin_cap + f"📝 <b>សារ៖</b>\n{msg.html_text if msg.caption else ''}", reply_markup=reply_kb)
            elif msg.audio:
                await bot.send_audio(adm_id, msg.audio.file_id, caption=admin_cap + f"📝 <b>សារ៖</b>\n{msg.html_text if msg.caption else ''}", reply_markup=reply_kb)
            elif msg.voice:
                await bot.send_voice(adm_id, msg.voice.file_id, caption=admin_cap + f"📝 <b>សារ៖</b>\n{msg.html_text if msg.caption else ''}", reply_markup=reply_kb)
        except Exception as e:
            logger.error(f"Failed to forward user chat to admin {adm_id}: {e}")


@dp.callback_query(F.data.startswith("adm_reply_chat_"))
async def adm_reply_chat_start(call: CallbackQuery, state: FSMContext):
    target_uid = int(call.data.replace("adm_reply_chat_", ""))
    await state.update_data(reply_target_uid=target_uid)
    text = f"✍️ សូមវាយសារ ឬផ្ញើ (Text/រូបភាព/វីដេអូ/សំឡេង) ដើម្បីតបទៅកាន់ User <code>{target_uid}</code> ៖"
    await call.message.answer(text, reply_markup=cancel_inline())
    await state.set_state(AdminReplyChat.reply_msg)
    await call.answer()


@dp.message(AdminReplyChat.reply_msg)
async def adm_reply_chat_send(msg: Message, state: FSMContext, bot: Bot):
    data = await state.get_data()
    target_uid = data.get('reply_target_uid')
    if not target_uid:
        await state.clear()
        return await msg.answer("❌ មិនមានព័ត៌មាន User ទេ!")
        
    prefix = "<tg-emoji emoji-id=\"5298614648138919107\">👨‍💻</tg-emoji> <b>Admin Support</b>\n\n"
    sent_ok = False
    try:
        if msg.text:
            await bot.send_message(target_uid, prefix + msg.html_text)
            sent_ok = True
        elif msg.photo:
            await bot.send_photo(target_uid, msg.photo[-1].file_id, caption=prefix + (msg.html_text or ""))
            sent_ok = True
        elif msg.video:
            await bot.send_video(target_uid, msg.video.file_id, caption=prefix + (msg.html_text or ""))
            sent_ok = True
        elif msg.document:
            await bot.send_document(target_uid, msg.document.file_id, caption=prefix + (msg.html_text or ""))
            sent_ok = True
        elif msg.audio:
            await bot.send_audio(target_uid, msg.audio.file_id, caption=prefix + (msg.html_text or ""))
            sent_ok = True
        elif msg.voice:
            await bot.send_voice(target_uid, msg.voice.file_id, caption=prefix + (msg.html_text or ""))
            sent_ok = True
    except Exception as e:
        logger.error(f"Failed to send admin reply to user {target_uid}: {e}")
        await msg.answer(f"❌ មិនអាចផ្ញើសារទៅកាន់ User បានទេ ({e})")
        
    if sent_ok:
        await msg.answer(f"✅ បានឆ្លើយតបសារទៅកាន់ User <code>{target_uid}</code> រួចរាល់!")
    await state.clear()


async def send_categories(event, current_bot: Bot):
    cats = execute_db('SELECT id, name, icon, media_data FROM categories', fetchall=True)
    if not cats:
        txt = "<tg-emoji emoji-id='5258514780469075716'>⚠️</tg-emoji> មិនទាន់មានទំនិញ ឬ Category ត្រូវបានបង្កើតនៅឡើយទេ!\n\n👉 សូមចូលទៅកាន់ ADMIN PANEL ➔ គ្រុបគ្រងផលលិតផល & ទំនិញ  ដើម្បីបង្កើត Category ថ្មី។"
        if isinstance(event, CallbackQuery): 
            try: await event.message.edit_text(txt)
            except: pass
            return
        return await event.answer(txt)
    
    kb = []
    for c in cats:
        total_stock = execute_db('SELECT COUNT(*) FROM stock s JOIN items i ON s.item_id = i.id WHERE i.cat_id=? AND s.is_sold=0', (c[0],), fetch=True)[0]
        inf_c = execute_db('SELECT COUNT(*) FROM items WHERE cat_id=? AND is_infinite=1', (c[0],), fetch=True)[0]
        has_stk = (total_stock > 0 or inf_c > 0)
        saved_st = get_setting(f"cat_style_{c[0]}")
        if not has_stk:
            style = "danger"
        elif saved_st == "none":
            style = None
        elif saved_st in ("primary", "success", "danger"):
            style = saved_st
        else:
            style = "primary"
        btn = IBtn(text=c[1], callback_data=f"sel_cat_{c[0]}", style=style, icon_custom_emoji_id=c[2])
        kb.append([btn])
        
    kb.append([IBtn(text="Back", callback_data="back_to_start", style="danger", icon_custom_emoji_id="5447651546613449378", btn_key="back_to_start")])
    
    text = render_clean_text("<tg-emoji emoji-id=\"5447319442562251569\">🛒</tg-emoji> <b>Chosse &amp; Category</b> <tg-emoji emoji-id=\"5231102735817918643\">📦</tg-emoji> ៖")
    if isinstance(event, CallbackQuery):
        try: await event.message.delete()
        except: pass
        await current_bot.send_message(event.message.chat.id, text, reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))
    else:
        await event.answer(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))


@dp.callback_query(F.data.startswith("sel_cat_"))
async def shop_items(call: CallbackQuery, bot: Bot):
    cat_id = int(call.data.split("_")[2])
    uid = call.from_user.id
    res = execute_db('SELECT is_reseller, is_reseller_vip FROM users WHERE id=?', (uid,), fetch=True)
    is_res = res[0] if (res and res[0]) else 0
    is_vip = res[1] if (res and len(res) > 1 and res[1]) else 0
    cat = execute_db('SELECT name, media_data, icon, description, is_disabled FROM categories WHERE id=?', (cat_id,), fetch=True)
    if cat and len(cat) > 4 and cat[4] == 1:
        return await call.answer("♻️ ម៉ូតក្រុមហ៊ុនគេកំពង់ធ្វើការ Update សូមបងទៅទិញម៉ូតផ្សេងបានណា⏳", show_alert=True)
    items = execute_db('SELECT id, name, icon, price, reseller_price, is_infinite, reseller_vip_price FROM items WHERE cat_id=?', (cat_id,), fetchall=True)
    
    kb = []
    for i in items:
        is_inf = i[5] if len(i) > 5 and i[5] else 0
        stk = 9999 if is_inf else execute_db('SELECT COUNT(*) FROM stock WHERE item_id=? AND is_sold=0', (i[0],), fetch=True)[0]
        vip_p = i[6] if (len(i) > 6 and i[6] and i[6] > 0) else 0.0
        if is_vip and vip_p > 0: u_price = vip_p
        elif is_res: u_price = i[4]
        else: u_price = i[3]
        saved_st = get_setting(f"item_style_{i[0]}")
        if is_inf:
            btn_text, cb_data = f"{i[1]} (${u_price:.2f}) [Stock: ∞]", f"sel_item_{i[0]}"
            style = None if saved_st == "none" else (saved_st if saved_st in ("primary", "success", "danger") else "primary")
        elif stk > 0:
            if is_vip and vip_p > 0:
                btn_text = f"{i[1]} • ${u_price:.2f} • Stock: {stk} • Reseller VIP"
            elif is_res:
                btn_text = f"{i[1]} • ${u_price:.2f} • Stock: {stk} • Reseller"
            else:
                btn_text = f"{i[1]} (${u_price:.2f}) [Stock: {stk}]"
            cb_data = f"sel_item_{i[0]}"
            style = None if saved_st == "none" else (saved_st if saved_st in ("primary", "success", "danger") else "primary")
        else:
            btn_text, style, cb_data = f"{i[1]} (${u_price:.2f}) [Out of Stock]", "danger", "ignore_click"
        
        btn = IBtn(text=btn_text, callback_data=cb_data, style=style, icon_custom_emoji_id=i[2])
        kb.append([btn])
    kb.append([IBtn(text="Back to Category", callback_data="back_to_cat", style="danger", icon_custom_emoji_id="5352759161945867747", btn_key="back_to_cat")])
    
    cat_desc = cat[3] if cat and len(cat) > 3 and cat[3] else None
    desc_str = f"\n\n<blockquote>{cat_desc}</blockquote>" if cat_desc else ""
    text = render_clean_text(f"{get_emoji_str(cat[2])} <b>{cat[0]}</b>{desc_str}")
    
    try: await call.message.delete()
    except: pass
    cat_sent = False
    if cat[1] and ':' in str(cat[1]):
        try:
            m_type, m_id = cat[1].split(':', 1)
            if m_type == 'photo':
                await bot.send_photo(call.message.chat.id, m_id, caption=text, reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))
                cat_sent = True
            elif m_type == 'video':
                await bot.send_video(call.message.chat.id, m_id, caption=text, reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))
                cat_sent = True
        except Exception as e:
            logger.warning(f"Error sending category media: {e}")
            cat_sent = False
            
    if not cat_sent:
        try:
            await bot.send_message(call.message.chat.id, text, reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))
        except Exception as e:
            logger.error(f"Error sending category fallback text: {e}")
    await call.answer()


@dp.callback_query(F.data == "ignore_click")
async def ignore_click_handler(call: CallbackQuery):
    await call.answer("❌ ទំនិញនេះអស់ស្តុកហើយ!", show_alert=True)


@dp.callback_query(F.data == "back_to_cat")
async def back_to_cat_handler(call: CallbackQuery, bot: Bot):
    await send_categories(call, bot)
    await call.answer()


@dp.callback_query(F.data.startswith("sel_item_"))
async def pre_checkout_item(call: CallbackQuery, state: FSMContext, bot: Bot):
    try: await call.answer()
    except: pass
    await state.clear()
    parts = call.data.split("_")
    item_id = int(parts[2])
    qty = int(parts[3]) if len(parts) > 3 else 1
    await render_checkout(call, item_id, qty, is_edit=True, current_bot=bot)


async def render_checkout(event, item_id, qty, is_edit=True, old_msg_id=None, current_bot: Bot = bot):
    uid = event.from_user.id
    res = execute_db('SELECT is_reseller, is_reseller_vip FROM users WHERE id=?', (uid,), fetch=True)
    is_res = res[0] if (res and res[0]) else 0
    is_vip = res[1] if (res and len(res) > 1 and res[1]) else 0
    item = execute_db('''SELECT items.name, items.price, items.reseller_price, items.cat_id, categories.name, items.reseller_vip_price FROM items JOIN categories ON items.cat_id = categories.id WHERE items.id=?''', (item_id,), fetch=True)
    if not item:
        if isinstance(event, CallbackQuery):
            return await event.answer("❌ រកមិនឃើញទិន្នន័យទំនិញនេះទេ!", show_alert=True)
        return await event.answer("❌ រកមិនឃើញទិន្នន័យទំនិញនេះទេ!")
        
    item_name = escape_html(str(item[0] or "Unknown Item"))
    cat_name = escape_html(str(item[4] or "Unknown Category"))
    
    item_inf = execute_db('SELECT is_infinite FROM items WHERE id=?', (item_id,), fetch=True)
    is_inf = bool(item_inf[0]) if (item_inf and item_inf[0]) else False
    if is_inf:
        stock_qty = 9999
    else:
        res_stk = execute_db('SELECT COUNT(*) FROM stock WHERE item_id=? AND is_sold=0', (item_id,), fetch=True)
        stock_qty = res_stk[0] if res_stk else 0
    
    vip_p = item[5] if (len(item) > 5 and item[5] and item[5] > 0) else 0.0
    if is_vip and vip_p > 0: u_price = vip_p
    elif is_res: u_price = item[2]
    else: u_price = item[1]
    total = u_price * qty
    
    # 🎯 ទម្រង់អក្សរតូចស្អាតតាមរូបភាពអ្នកប្រើប្រាស់ (A8A654BB-B7E7-490A-97DC-18763714A9C2_3c99e5.jpeg)
    text = f"""<tg-emoji emoji-id="5332455502917949981">🏛️</tg-emoji> <b>ជ្រើសរើសវិធីទូរទាត់ខាងក្រោម</b>\n\n<tg-emoji emoji-id="6285019600664928290">💰</tg-emoji> <b>Quantity: {qty} | Total: ${total:.2f}</b>"""

    aba_status = get_setting('aba_pay_status', 'on')
    mkhqr_status = get_setting('manual_khqr_status', 'off')
    bakong_status = get_setting('bakong_pay_status', 'off')
    
    rows = []
    prev_q = max(1, qty - 1)
    next_q = min(stock_qty, qty + 1)
    
    stk_disp = "∞" if is_inf else str(stock_qty)
    text = f"""<tg-emoji emoji-id="5332455502917949981">🏛️</tg-emoji> <b>កំណត់ចំនួនទំនិញដែលចង់ទិញ</b>
━━━━━━━━━━━━━━━━━━━━━
- <tg-emoji emoji-id="5231102735817918643">📦</tg-emoji> <b>ទំនិញ៖</b> {cat_name}
- <tg-emoji emoji-id="5445023138297447592">🔑</tg-emoji> <b>កញ្ចប់៖</b> {item_name}
- <tg-emoji emoji-id="5444860552310457690">💰</tg-emoji> <b>តម្លៃរាយ៖</b> ${u_price:.2f} / មួយ
- <tg-emoji emoji-id="6138721800403559725">👀</tg-emoji> <b>ស្តុកនៅសល់៖</b> {stk_disp}
━━━━━━━━━━━━━━━━━━━━━
- <tg-emoji emoji-id="5213305971891248967">🔢</tg-emoji> <b>ចំនួនជ្រើសរើស៖</b> {qty}
- <tg-emoji emoji-id="5444860552310457690">💵</tg-emoji> <b>តម្លៃសរុប៖</b> ${total:.2f}

<tg-emoji emoji-id="6071034593287345457">👉</tg-emoji> ចុច 'ចំនួនផ្ទាល់ខ្លួន' ដើម្បីកែប្រែចំនួន ឬជ្រើសរើសវិធីបង់ប្រាក់ខាងក្រោម៖"""

    rows = []
    # 🎯 ប៊ូតុង "ចំនួនផ្ទាល់ខ្លួន"
    rows.append([
        IBtn(text="ចំនួនផ្ទាល់ខ្លួន", callback_data=f"custom_qty_{item_id}_{qty}", style="primary", icon_custom_emoji_id="5213305971891248967")
    ])
    
    # 🎯 វិធីសាស្ត្រទូទាត់ដែលមានបង្ហាញតម្លៃ
    rows.append([IBtn(text=f"Pay Balance (${total:.2f})", callback_data=f"paybal_{item_id}_{qty}", style="success", icon_custom_emoji_id="5444860552310457690", btn_key="paybal")])
    if aba_status == 'on':
        rows.append([IBtn(text=f"Pay with ABA (${total:.2f})", callback_data=f"abapay_{item_id}_{qty}", style="primary", icon_custom_emoji_id="6314519407443845610", btn_key="abapay")])
    if get_setting('khqrpay_pay_status', 'off') == 'on':
        rows.append([IBtn(text=f"Pay With ABA KHQR • ${total:.2f}", callback_data=f"khqrpay_{item_id}_{qty}", style="primary", icon_custom_emoji_id="6314519407443845610", btn_key="khqrpay")])
    if get_setting('raksmeypay_pay_status', 'off') == 'on':
        rows.append([IBtn(text=f"Pay with ABA (${total:.2f})", callback_data=f"raksmeypay_{item_id}_{qty}", style="primary", icon_custom_emoji_id="6314519407443845610", btn_key="raksmeypay")])
    if bakong_status == 'on':
        rows.append([IBtn(text=f"Pay with Bakong (${total:.2f})", callback_data=f"bakongpay_{item_id}_{qty}", style="primary", icon_custom_emoji_id="6095690437165586962", btn_key="bakongpay")])
    if get_setting('truemoney_pay_status', 'off') == 'on':
        rows.append([IBtn(text=f"Pay with Truemony (${total:.2f})", callback_data=f"truemoneypay_{item_id}_{qty}", style="primary", icon_custom_emoji_id="6197485379738674441", btn_key="truemoneypay")])
    binance_status = get_setting('binance_pay_status', 'off')
    if binance_status == 'on':
        rows.append([IBtn(text=f"Pay Binance - ${total:.2f}", callback_data=f"binancepay_{item_id}_{qty}", style="primary", icon_custom_emoji_id="5793944030861598035", btn_key="binancepay")])
    if mkhqr_status == 'on':
        rows.append([IBtn(text=f"Pay with KHQR (${total:.2f})", callback_data=f"mkhqr_{item_id}_{qty}", style="primary", icon_custom_emoji_id="5422814644093868925", btn_key="khqr")])
        
    # 🎯 ប៊ូតុង Back to Category
    rows.append([IBtn(text="Back to Category", callback_data=f"sel_cat_{item[3]}", style="danger", icon_custom_emoji_id="5352759161945867747")])
    
    kb = InlineKeyboardMarkup(inline_keyboard=rows)
    
    rendered = render_clean_text(text)
    if is_edit and isinstance(event, CallbackQuery):
        edited = False
        try:
            await event.message.edit_text(rendered, reply_markup=kb)
            edited = True
        except Exception:
            edited = False
            
        if not edited:
            sent_msg = None
            try:
                sent_msg = await current_bot.send_message(event.message.chat.id, rendered, reply_markup=kb)
            except Exception:
                plain = re.sub(r"<[^>]+>", "", rendered)
                try: sent_msg = await current_bot.send_message(event.message.chat.id, plain, reply_markup=kb, parse_mode=None)
                except Exception: pass
            if sent_msg:
                try: await event.message.delete()
                except Exception: pass
        try: await event.answer()
        except Exception: pass
    else:
        if old_msg_id:
            try: await current_bot.delete_message(event.chat.id, old_msg_id)
            except Exception: pass
        try:
            await event.answer(rendered, reply_markup=kb)
        except Exception:
            plain = re.sub(r"<[^>]+>", "", rendered)
            await event.answer(plain, reply_markup=kb, parse_mode=None)


@dp.callback_query(F.data == "noop_keys")
async def noop_keys_handler(call: CallbackQuery):
    try: await call.answer()
    except: pass


@dp.callback_query(F.data.startswith("adjqty_"))
async def adjust_qty_handler(call: CallbackQuery, bot: Bot):
    parts = call.data.split("_")
    item_id, target_qty = int(parts[1]), int(parts[2])
    stock_qty = get_item_stock(item_id)
    target_qty = max(1, min(stock_qty, target_qty))
    await render_checkout(call, item_id, target_qty, is_edit=True, current_bot=bot)


@dp.callback_query(F.data.startswith("cqty_"))
async def ask_custom_qty(call: CallbackQuery, state: FSMContext):
    item_id = int(call.data.split("_")[1])
    stock_qty = get_item_stock(item_id)
    text = f"""<tg-emoji emoji-id="5890864241388293875">✏️</tg-emoji> <b>បញ្ចូលចំនួនទំនិញផ្ទាល់ខ្លួន</b>\n\n<blockquote>• ស្តុកនៅសល់៖ {stock_qty}\n👉 <b>សូមផ្ញើចំនួនដែលចង់ទិញ (ជាលេខ) មកកាន់ខ្ញុំឥឡូវនេះ៖</b></blockquote>"""
    kb = InlineKeyboardMarkup(inline_keyboard=[[IBtn(text="Back", callback_data=f"sel_item_{item_id}", style="danger", icon_custom_emoji_id="5352759161945867747")]])
    try:
        await call.message.edit_text(text, reply_markup=kb)
        prompt_msg_id = call.message.message_id
    except:
        try: await call.message.delete()
        except: pass
        sent = await call.message.answer(text, reply_markup=kb)
        prompt_msg_id = sent.message_id
        
    await state.update_data(item_id=item_id, prompt_msg_id=prompt_msg_id)
    await state.set_state(OrderFSM.custom_qty)
    await call.answer()


@dp.message(OrderFSM.custom_qty)
async def process_custom_qty(msg: Message, state: FSMContext, bot: Bot):
    data = await state.get_data()
    item_id = data.get("target_item_id") or data.get("item_id")
    prompt_msg_id = data.get("prompt_msg_id")
    
    val_text = msg.text.strip() if msg.text else ""
    back_kb = InlineKeyboardMarkup(inline_keyboard=[[IBtn(text="Back", callback_data=f"sel_item_{item_id}", style="danger", icon_custom_emoji_id="5352759161945867747")]])
    
    if not val_text.isdigit() or int(val_text) <= 0:
        return await msg.answer("❌ សូមវាយបញ្ចូលចំនួនជាលេខត្រឹមត្រូវ (ឧទាហរណ៍: 2)៖", reply_markup=back_kb)
        
    qty = int(val_text)
    stock_qty = get_item_stock(item_id)
    
    if stock_qty < 9999 and qty > stock_qty:
        return await msg.answer(f"❌ ស្តុកមិនគ្រប់គ្រាន់ទេ! (ស្តុកនៅសល់៖ {stock_qty})", reply_markup=back_kb)
        
    await state.clear()
    try: await msg.delete()
    except: pass
    await render_checkout(msg, item_id, qty, is_edit=False, old_msg_id=prompt_msg_id, current_bot=bot)

# ----------------- BAKONG CHECKOUT FLOW (UPDATED API) -----------------


@dp.callback_query(F.data.startswith("bakongpay_"))
async def handle_bakong_pay(call: CallbackQuery, bot: Bot):
    try:
        await call.answer()
    except:
        pass
    parts = call.data.split("_")
    item_id, qty = int(parts[1]), int(parts[2])
    uid = call.from_user.id
    if has_active_pending_qr(uid):
        try: await call.answer("⏳ QR មានមួយហើយអ្នកបង្កើតនៅខាងលើមិញសូមអ្នកយក QR ខាងលើនឹងទៅផេរទៅ ទាល់តែ QR នឹងផុតកំណត់ ឬ ចុចបោះបង់វាទើបបងអាច បង្កើត QR ម្ដងទៀតបាន"[:195], show_alert=True)
        except Exception: pass
        return await call.message.answer("⏳ QR មានមួយហើយអ្នកបង្កើតនៅខាងលើមិញសូមអ្នកយក QR ខាងលើនឹងទៅផេរទៅ ទាល់តែ QR នឹងផុតកំណត់ ឬ ចុចបោះបង់វាទើបបងអាច បង្កើត QR ម្ដងទៀតបាន")
    
    stock_qty = get_item_stock(item_id)
    if qty > stock_qty:
        return await call.message.answer(f"❌ ស្តុកមិនគ្រប់គ្រាន់ទេ! (មាន {stock_qty})")
        
    res_usr = execute_db('SELECT is_reseller, is_reseller_vip FROM users WHERE id=?', (uid,), fetch=True)
    is_res = res_usr[0] if (res_usr and res_usr[0]) else 0
    is_vip = res_usr[1] if (res_usr and len(res_usr) > 1 and res_usr[1]) else 0
    
    item = execute_db('''SELECT items.name, items.price, items.reseller_price, categories.name, items.reseller_vip_price FROM items JOIN categories ON items.cat_id = categories.id WHERE items.id=?''', (item_id,), fetch=True)
    if not item:
        return await call.message.answer("❌ មិនមានទិន្នន័យទំនិញនេះទេ!")
        
    cat_name, item_name = item[3], item[0]
    vip_p = item[4] if (len(item) > 4 and item[4] and item[4] > 0) else 0.0
    if is_vip and vip_p > 0: u_price = vip_p
    elif is_res: u_price = item[2]
    else: u_price = item[1]
    total = u_price * qty

    try:
        loading_msg = await call.message.edit_text("<tg-emoji emoji-id=\"6316599954026535998\">🏦</tg-emoji> <b>QR បាគង (KHQR) កំពុងទាញចេញពីប្រព័ន្ធ API សូមរង់ចាំ...</b>")
    except:
        loading_msg = await call.message.answer("<tg-emoji emoji-id=\"6316599954026535998\">🏦</tg-emoji> <b>QR បាគង (KHQR) កំពុងទាញចេញពីប្រព័ន្ធ API សូមរង់ចាំ...</b>")
        
    ref_id = f"bkg_{uid}_{int(time.time())}"
    
    # 🚀 ទាញយក QR ពីប្រព័ន្ធ API ពិតៗ (ហាមដាច់ខាតមិនឱ្យ bot បង្កើត QR ដោយខ្លួនឯង)
    res = await bakong_fetch_api_qr(total, ref_id)
    
    if not res:
        err_msg = "<tg-emoji emoji-id=\"6100333528740801952\">⚠️</tg-emoji> <b>មិនអាចទាញយក QR ពីប្រព័ន្ធ API បាគងបានទេ!</b>\nសូមមេត្តាពិនិត្យមើលប្រព័ន្ធ API ឬទាក់ទង Admin។"
        try:
            await loading_msg.edit_text(err_msg)
        except:
            await call.message.answer(err_msg)
        return

    qr_image_url = res.get("qr_image_url")
    qr_string = res.get("qr_string")
    payment_id = res.get("transaction_id") or ref_id

    photo_input = None
    # ១. ប្រសិនបើ API ផ្ដល់ URL រូបភាព ទាញយករូបភាពពិតពី Server ផ្ទាល់
    if qr_image_url and str(qr_image_url).startswith("http"):
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(str(qr_image_url).strip(), timeout=12) as img_resp:
                    if img_resp.status == 200:
                        photo_input = BufferedInputFile(await img_resp.read(), filename="bakong_qr.png")
        except Exception as e:
            logger.warning(f"Error downloading qr_image_url from server: {e}")

    # ២. ប្រសិនបើ API ផ្ដល់កូដ QR String បង្កើតរូបភាព QR ស-ខ្មៅសុទ្ធតាមកូដពិតចេញពី API
    if not photo_input and qr_string:
        try:
            m_name = extract_khqr_merchant_name(qr_string, res)
            photo_input = BufferedInputFile(create_custom_bakong_khqr(qr_string, total, merchant_name=m_name), filename="bakong_qr.png")
        except Exception as e:
            logger.error(f"Error making QR image from API string: {e}")

    safe_cat = escape_html(cat_name)
    safe_item = escape_html(item_name)
    
    cap = f"""<tg-emoji emoji-id="5258049708525380488">🎮</tg-emoji> Game : <b>{safe_cat}</b>
<tg-emoji emoji-id="6242308461598610637">📦</tg-emoji> item : <b>{safe_item}</b>
<tg-emoji emoji-id="6235459831302460476">💰</tg-emoji> តម្លៃ : <b>${total:.2f}</b>
<tg-emoji emoji-id="5445195276291693508">✅</tg-emoji> សូមស្កេន QR បាគង (KHQR) នេះក្នុង App ធនាគារណាក៏បាន (Bakong, ABA, Wing, ACLEDA...)
<tg-emoji emoji-id="6095690437165586962">🏦</tg-emoji> ពេលផ្ទេររួចរាល់ ចុច "Verify Payment" ខាងក្រោមដើម្បីទទួលបានទំនិញភ្លាមៗ!
<tg-emoji emoji-id="5422814644093868925">🔖</tg-emoji> Ref ID : <code>{str(payment_id)[:20]}</code>  
<tg-emoji emoji-id="6253758805755038090">⏳</tg-emoji> QR ផុតសុពលភាព : 10 : 00 នាទី"""

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="Verify Payment", callback_data=f"vfy_bkg_{payment_id}", style="success", icon_custom_emoji_id="5904704361182798355", btn_key="vfy_bkg")],
        [IBtn(text="Cancel QR / បោះបង់ QR", callback_data=f"cancel_qr_{payment_id}", style="danger", icon_custom_emoji_id="6176808917549453468", btn_key="cancel_qr")]
    ])

    if loading_msg:
        try: await loading_msg.delete()
        except: pass
        
    sent_msg = None
    if photo_input:
        try:
            sent_msg = await bot.send_photo(call.message.chat.id, photo=photo_input, caption=cap, reply_markup=kb)
        except Exception as e:
            logger.error(f"Error send_photo bakong: {e}")
            try:
                sent_msg = await bot.send_message(call.message.chat.id, cap, reply_markup=kb)
            except Exception as e2:
                logger.error(f"Error send_message bakong fallback: {e2}")
    else:
        try:
            sent_msg = await bot.send_message(call.message.chat.id, cap, reply_markup=kb)
        except Exception as e:
            logger.error(f"Error send_message bakong: {e}")

    sent_msg_id = sent_msg.message_id if sent_msg else None
    execute_db("""INSERT OR REPLACE INTO pending_payments 
                  (payment_id, pay_type, user_id, chat_id, item_id, qty, msg_id, total, item_name, created_at, is_done) 
                  VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)""", 
               (str(payment_id), 'bakong', uid, call.message.chat.id, item_id, qty, sent_msg_id, total, item_name, time.time()))

    db_ctx, owner_ctx, clone_ctx = current_db_var.get(), current_owner_var.get(), is_clone_var.get()
    run_bg_task(poll_bakong_payment(call, uid, call.message.chat.id, payment_id, item_id, qty, sent_msg_id, total, item_name, bot, db_ctx, owner_ctx, clone_ctx))


def build_aba_qr_caption(cat_name, cat_icon, item_name, item_icon, total, payment_id, rem_secs=600):
    rem_secs = max(0, int(rem_secs))
    mm, ss = divmod(rem_secs, 60)
    cat_em = get_emoji_str(cat_icon, "")
    itm_em = get_emoji_str(item_icon, "")
    cat_disp = f"{escape_html(cat_name)} {cat_em}".strip()
    itm_disp = f"{escape_html(item_name)} {itm_em}".strip()
    return f"""<tg-emoji emoji-id="6194960359875420678">🏦</tg-emoji> <b>ABA PAY WAY</b> <tg-emoji emoji-id="6194960359875420678">🏦</tg-emoji>
━━━━━━━━━━━━━━━━━━━━
<blockquote>• <tg-emoji emoji-id="5445146945024720188">📦</tg-emoji> <b>Product :</b> <code>{cat_disp}</code>
• <tg-emoji emoji-id="5269501182258205420">🏷</tg-emoji> <b>Plan :</b> <code>{itm_disp}</code>
• <tg-emoji emoji-id="5447453226498552490">💰</tg-emoji> <b>Price :</b> <code>${float(total):.2f}</code>
• <tg-emoji emoji-id="6194707296107372914">🔖</tg-emoji> <b>Payment ID :</b> <code>VBEN-{escape_html(str(payment_id))}</code>
<tg-emoji emoji-id="6194754974539326139">🔒</tg-emoji> <b>QR 1 Scan only once</b>
<tg-emoji emoji-id="5348289410955754971">⏳</tg-emoji> <b>QR expired :</b> <code>{mm:02d} : {ss:02d}</code> <tg-emoji emoji-id="4954254104604967967">⏱</tg-emoji></blockquote>
<tg-emoji emoji-id="6194804005885979475">⚡</tg-emoji> <i>ពេលអ្នកផេរលុយរួចប្រព័ន្វនឹងពិនិត្រមើលដោយស្វ័យប្រវត្តិ…ហើយទម្លាក់ Key mod នឹងវីដេអូរបៀបដាក់អោយអូតូយកមង….</i>
━━━━━━━━━━━━━━━━━━━━"""


@dp.callback_query(F.data.startswith("abapay_"))
async def handle_aba_pay(call: CallbackQuery, bot: Bot):
    try:
        await call.answer()
    except Exception:
        pass
    parts = call.data.split("_")
    item_id, qty = int(parts[1]), int(parts[2])
    uid = call.from_user.id
    if has_active_pending_qr(uid):
        try: await call.answer("⏳ QR មានមួយហើយអ្នកបង្កើតនៅខាងលើមិញសូមអ្នកយក QR ខាងលើនឹងទៅផេរទៅ ទាល់តែ QR នឹងផុតកំណត់ ឬ ចុចបោះបង់វាទើបបងអាច បង្កើត QR ម្ដងទៀតបាន"[:195], show_alert=True)
        except Exception: pass
        return await call.message.answer("⏳ QR មានមួយហើយអ្នកបង្កើតនៅខាងលើមិញសូមអ្នកយក QR ខាងលើនឹងទៅផេរទៅ ទាល់តែ QR នឹងផុតកំណត់ ឬ ចុចបោះបង់វាទើបបងអាច បង្កើត QR ម្ដងទៀតបាន")
    
    stock_qty = get_item_stock(item_id)
    if qty > stock_qty:
        return await call.answer(f"❌ ស្តុកមិនគ្រប់គ្រាន់ទេ! (មាន {stock_qty})", show_alert=True)
        
    res_usr = execute_db('SELECT is_reseller, is_reseller_vip FROM users WHERE id=?', (uid,), fetch=True)
    is_res = res_usr[0] if (res_usr and res_usr[0]) else 0
    is_vip = res_usr[1] if (res_usr and len(res_usr) > 1 and res_usr[1]) else 0
    
    item = execute_db('''SELECT items.name, items.price, items.reseller_price, categories.name, items.reseller_vip_price, categories.icon, items.icon FROM items JOIN categories ON items.cat_id = categories.id WHERE items.id=?''', (item_id,), fetch=True)
    cat_name, item_name = item[3], item[0]
    cat_icon = item[5] if len(item) > 5 else None
    item_icon = item[6] if len(item) > 6 else None
    vip_p = item[4] if (len(item) > 4 and item[4] and item[4] > 0) else 0.0
    if is_vip and vip_p > 0: u_price = vip_p
    elif is_res: u_price = item[2]
    else: u_price = item[1]
    total = u_price * qty
    
    try: loading_msg = await call.message.edit_text("<tg-emoji emoji-id=\"6316599954026535998\">🏦</tg-emoji> <b>QR និងបង្កើតសូមរង់ចាំ…..</b>")
    except: loading_msg = await call.message.answer("<tg-emoji emoji-id=\"6316599954026535998\">🏦</tg-emoji> <b>QR និងបង្កើតសូមរង់ចាំ…..</b>")
    
    ref_id = f"znt_{uid}_{int(time.time())}"
    uname_arg = call.from_user.username or f"user_{uid}"
    try:
        res = await aba_generate_qr_async(total, ref_id, username=uname_arg)
    except Exception as e:
        logger.error(f"Error in aba_generate_qr_async: {e}")
        res = None
    
    if not res or (not res.get("payment_id") and not res.get("qr_string") and not res.get("qr_image")):
        api_key = (os.getenv('ABA_WEBSITE_API_KEY', '') or get_setting('aba_api_key', '') or '').strip()
        merchant_id = (os.getenv('ABA_MERCHANT_ID', '') or get_setting('aba_merchant_id', '') or '').strip()
        if not api_key or not merchant_id:
            err_msg = "<tg-emoji emoji-id=\"6100333528740801952\">⚠️</tg-emoji> សូមមេត្តាកំណត់ ABA API Key និង Merchant ID នៅក្នុង Setting Payment ABA ជាមុនសិន!"
        else:
            err_msg = "<tg-emoji emoji-id=\"6100333528740801952\">⚠️</tg-emoji> ប្រព័ន្ធធនាគារ ABA PAY កំពុងរវល់…សូមរង់ចាំ\n<tg-emoji emoji-id=\"6314519407443845610\">🏦</tg-emoji> ឬបង្កើត QR ម្តងទៀត៖"
        try: await loading_msg.edit_text(err_msg)
        except: pass
        return
        
    payment_id = res.get("payment_id") or res.get("transaction_id") or res.get("id")
    qr_image = res.get("qr_image") or res.get("card_image")
    pay_url = res.get("pay_url")
    qr_string = res.get("qr_string")
    
    cap = build_aba_qr_caption(cat_name, cat_icon, item_name, item_icon, total, payment_id, 600)

    photo_input = None
    if qr_string:
        try:
            m_name = extract_khqr_merchant_name(qr_string, res)
            img_bytes = create_aba_khqr_card(qr_string, total, m_name)
            photo_input = BufferedInputFile(img_bytes, filename="aba_khqr.png")
        except Exception as e:
            logger.error(f"create_aba_khqr_card failed: {e}")

    if not photo_input and qr_image:
        if str(qr_image).startswith("http"):
            try:
                async with aiohttp.ClientSession() as session:
                    async with session.get(str(qr_image).strip(), timeout=15) as qresp:
                        if qresp.status == 200:
                            photo_input = BufferedInputFile(await qresp.read(), filename="aba_qr.png")
            except Exception:
                photo_input = str(qr_image).strip()
        else:
            try:
                b64_str = qr_image.split(",")[1] if "," in qr_image else qr_image
                photo_input = BufferedInputFile(base64.b64decode(b64_str), filename="aba_qr.png")
            except: pass
                
    aba_url = await resolve_aba_app_url(res, payment_id, qr_string)

    kb_rows = [
        [IBtn(text="បើក App ABA ទូរទាត់", url=aba_url, style="primary", icon_custom_emoji_id="6325675417491481533", btn_key="open_aba")],
        [IBtn(text="Cancel QR", callback_data=f"cancel_qr_{payment_id}", style="danger", icon_custom_emoji_id="6102914615107133393", btn_key="cancel_qr")]
    ]
    kb = InlineKeyboardMarkup(inline_keyboard=kb_rows)

    sent_msg = None
    if photo_input:
        try:
            sent_msg = await bot.send_photo(call.message.chat.id, photo=photo_input, caption=cap, reply_markup=kb)
        except Exception as e:
            logger.warning(f"Error send_photo aba with direct link: {e}")

    if not sent_msg:
        try:
            sent_msg = await bot.send_message(call.message.chat.id, cap, reply_markup=kb)
        except Exception as e:
            logger.warning(f"Error send_message aba with direct link: {e}")
            
    if not sent_msg:
        fallback_aba = aba_url
        fb_rows = [
            [IBtn(text="បើក App ABA ទូរទាត់", url=fallback_aba, style="primary", icon_custom_emoji_id="6325675417491481533", btn_key="open_aba")],
            [IBtn(text="Cancel QR", callback_data=f"cancel_qr_{payment_id}", style="danger", icon_custom_emoji_id="6102914615107133393", btn_key="cancel_qr")]
        ]
        kb_fb = InlineKeyboardMarkup(inline_keyboard=fb_rows)
        try:
            if photo_input:
                sent_msg = await bot.send_photo(call.message.chat.id, photo=photo_input, caption=cap, reply_markup=kb_fb)
            else:
                sent_msg = await bot.send_message(call.message.chat.id, cap, reply_markup=kb_fb)
        except Exception as e:
            logger.error(f"Error sending aba fallback: {e}")
            safe_kb = InlineKeyboardMarkup(inline_keyboard=[
                [IBtn(text="Cancel QR", callback_data=f"cancel_qr_{payment_id}", style="danger", icon_custom_emoji_id="6102914615107133393", btn_key="cancel_qr")]
            ])
            if photo_input:
                sent_msg = await bot.send_photo(call.message.chat.id, photo=photo_input, caption=cap, reply_markup=safe_kb)
            else:
                sent_msg = await bot.send_message(call.message.chat.id, cap, reply_markup=safe_kb)

    # លុបសារ loading_msg ក្រោយពេលសារ QR ត្រូវបានផ្ញើជោគជ័យ
    if loading_msg:
        try: await loading_msg.delete()
        except: pass

    execute_db("""INSERT OR REPLACE INTO pending_payments 
                  (payment_id, pay_type, user_id, chat_id, item_id, qty, msg_id, total, item_name, created_at, is_done) 
                  VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)""", 
               (str(payment_id), 'aba', uid, call.message.chat.id, item_id, qty, sent_msg.message_id, total, item_name, time.time()))
        
    db_ctx, owner_ctx, clone_ctx = current_db_var.get(), current_owner_var.get(), is_clone_var.get()
    has_photo = bool(photo_input)
    run_bg_task(poll_aba_payment(call, uid, call.message.chat.id, payment_id, item_id, qty, sent_msg.message_id, total, item_name, cat_name, cat_icon, item_icon, kb, has_photo, bot, db_ctx, owner_ctx, clone_ctx))
    await call.answer()


async def poll_aba_payment(call, uid, chat_id, payment_id, item_id, qty, msg_id, total_paid, item_name, cat_name, cat_icon, item_icon, kb, has_photo, current_bot: Bot, db_ctx, owner_ctx, clone_ctx):
    current_db_var.set(db_ctx)
    current_owner_var.set(owner_ctx)
    is_clone_var.set(clone_ctx)
    timeout = time.time() + 600
    tick = 0
    while time.time() < timeout:
        p_row = execute_db('SELECT is_done FROM pending_payments WHERE payment_id=?', (str(payment_id),), fetch=True)
        if p_row and p_row[0] != 0:
            return

        paid = await aba_check_paid_async(payment_id)
        if paid:
            execute_db('UPDATE pending_payments SET is_done=1 WHERE payment_id=?', (str(payment_id),))
            await aba_mark_credited_async(payment_id)
            await deliver_item(call, uid, chat_id, item_id, qty, msg_id, total_paid, item_name, current_bot)
            return

        await asyncio.sleep(5)
        tick += 1
        if tick % 2 == 0 and msg_id:
            rem = max(0, int(timeout - time.time()))
            new_cap = build_aba_qr_caption(cat_name, cat_icon, item_name, item_icon, total_paid, payment_id, rem)
            try:
                if has_photo:
                    await current_bot.edit_message_caption(chat_id=chat_id, message_id=msg_id, caption=new_cap, reply_markup=kb)
                else:
                    await current_bot.edit_message_text(chat_id=chat_id, message_id=msg_id, text=new_cap, reply_markup=kb)
            except Exception:
                pass

    p_row = execute_db('SELECT is_done FROM pending_payments WHERE payment_id=?', (str(payment_id),), fetch=True)
    if p_row and p_row[0] == 0:
        execute_db('UPDATE pending_payments SET is_done=3 WHERE payment_id=?', (str(payment_id),))
        try:
            await current_bot.delete_message(chat_id, msg_id)
        except Exception:
            pass
        try:
            await current_bot.send_message(
                chat_id,
                f'<tg-emoji emoji-id="5348289410955754971">⏳</tg-emoji> <b>QR has expired for 10:00 minutes Payment ID.</b> <code>VBEN-{escape_html(str(payment_id))}</code>'
            )
        except Exception:
            pass


async def poll_bakong_payment(call, uid, chat_id, payment_id, item_id, qty, msg_id, total_paid, item_name, current_bot: Bot, db_ctx, owner_ctx, clone_ctx):
    current_db_var.set(db_ctx)
    current_owner_var.set(owner_ctx)
    is_clone_var.set(clone_ctx)
    start_time = time.time()
    timeout = start_time + 600
    while time.time() < timeout:
        p_row = execute_db('SELECT is_done FROM pending_payments WHERE payment_id=?', (str(payment_id),), fetch=True)
        if p_row and p_row[0] != 0:
            return

        paid = await bakong_check_paid_async(payment_id)
        if paid:
            execute_db('UPDATE pending_payments SET is_done=1 WHERE payment_id=?', (str(payment_id),))
            await deliver_item(call, uid, chat_id, item_id, qty, msg_id, total_paid, item_name, current_bot)
            return

        await asyncio.sleep(5)

    p_row = execute_db('SELECT is_done FROM pending_payments WHERE payment_id=?', (str(payment_id),), fetch=True)
    if p_row and p_row[0] == 0:
        execute_db('UPDATE pending_payments SET is_done=3 WHERE payment_id=?', (str(payment_id),))
        try:
            if msg_id:
                await current_bot.delete_message(chat_id, msg_id)
            await current_bot.send_message(chat_id, "🧭 QR បាគង ដែលអ្នកបានបង្កើតមុននេះផុតកំណត់ហើយ (10 នាទី) សូមចូលទៅបង្កើត QR ម្តងទៀតដើម្បីទូទាត់៖")
        except: pass


async def deliver_item(call, uid, chat_id, item_id, qty, msg_id, total_paid, item_name, current_bot: Bot):
    inf_chk = execute_db('SELECT is_infinite, infinite_data FROM items WHERE id=?', (item_id,), fetch=True)
    is_inf = inf_chk[0] if inf_chk and inf_chk[0] else 0
    inf_val = inf_chk[1] if inf_chk and len(inf_chk) > 1 else ""
    
    if is_inf and inf_val:
        key_text = ""
        if inf_val.startswith("text:"):
            k_val = inf_val.split("text:", 1)[1]
            key_text = f"- <tg-emoji emoji-id=\"5257969839313526622\">🔑</tg-emoji> <code>{k_val}</code>\n"
            keys_saved = k_val
        else:
            m_type, m_id = inf_val.split(':', 1)
            key_text = f"- <tg-emoji emoji-id=\"5257969839313526622\">🔑</tg-emoji> <code>[ឯកសារស្តុកមិនចេះអស់]</code>\n"
            keys_saved = inf_val
            try:
                if m_type == 'photo': await current_bot.send_photo(chat_id, m_id, caption="នេះគឺជាឯកសាររបស់អ្នក!")
                elif m_type == 'video': await current_bot.send_video(chat_id, m_id, caption="នេះគឺជាឯកសាររបស់អ្នក!")
                elif m_type == 'document': await current_bot.send_document(chat_id, m_id, caption="នេះគឺជាឯកសាររបស់អ្នក!")
            except: pass
        execute_db('INSERT INTO orders (user_id, item_id, qty, total_price, date, key_data) VALUES (?, ?, ?, ?, ?, ?)', (uid, item_id, qty, total_paid, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), keys_saved))
    else:
        stocks = execute_db('SELECT id, key_data, type FROM stock WHERE item_id=? AND is_sold=0 LIMIT ?', (item_id, qty), fetchall=True)
        if len(stocks) < qty:
            return await current_bot.send_message(chat_id, "❌ ស្តុកត្រូវបានទិញអស់លឿនពេក! សូមទាក់ទង Admin។")
            
        keys_bought = [s[1] for s in stocks]
        keys_saved = "\n".join(keys_bought)
        execute_db('INSERT INTO orders (user_id, item_id, qty, total_price, date, key_data) VALUES (?, ?, ?, ?, ?, ?)', (uid, item_id, qty, total_paid, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), keys_saved))
                   
        key_text = ""
        for s in stocks:
            execute_db('UPDATE stock SET is_sold=1 WHERE id=?', (s[0],))
            if s[2] == 'text': key_text += f"- <tg-emoji emoji-id=\"5257969839313526622\">🔑</tg-emoji> <code>{s[1]}</code>\n"
            else:
                m_type, m_id = s[1].split(':', 1)
                try:
                    if m_type == 'photo': await current_bot.send_photo(chat_id, m_id, caption="នេះគឺជាឯកសាររបស់អ្នក!")
                    elif m_type == 'video': await current_bot.send_video(chat_id, m_id, caption="នេះគឺជាឯកសាររបស់អ្នក!")
                    elif m_type == 'document': await current_bot.send_document(chat_id, m_id, caption="នេះគឺជាឯកសាររបស់អ្នក!")
                except: pass
        
    row_cat = execute_db('SELECT c.name FROM items i JOIN categories c ON i.cat_id = c.id WHERE i.id=?', (item_id,), fetch=True)
    cat_name = row_cat[0] if row_cat else "Unknown"
    current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    u_info = execute_db('SELECT username, first_name, is_admin, is_reseller, is_reseller_vip FROM users WHERE id=?', (uid,), fetch=True)
    uname = f"@{u_info[0]}" if (u_info and u_info[0]) else (u_info[1] if (u_info and u_info[1]) else str(uid))
    is_adm = (u_info and u_info[2] == 1) or (uid == get_current_owner())
    is_res = (u_info and u_info[3] == 1)
    is_vip = (u_info and len(u_info) > 4 and u_info[4] == 1)
    if is_adm:
        role_str = '<tg-emoji emoji-id="6314076231243404806">👑</tg-emoji> admin'
    elif is_vip:
        role_str = '<tg-emoji emoji-id="6314076231243404806">👑</tg-emoji> Reseller VIP'
    elif is_res:
        role_str = '<tg-emoji emoji-id="6314076231243404806">👑</tg-emoji> reseller'
    else:
        role_str = '<tg-emoji emoji-id="6314076231243404806">👤</tg-emoji> Member'

    last_order = execute_db('SELECT id FROM orders WHERE user_id=? ORDER BY id DESC LIMIT 1', (uid,), fetch=True)
    order_id_val = last_order[0] if last_order else int(time.time())

    kh_now = datetime.utcnow() + timedelta(hours=7)
    time_str = kh_now.strftime("%d-%m-%Y %I:%M:%S %p")

    msg = f"""<tg-emoji emoji-id="5445195276291693508">✅</tg-emoji> <b>Payment Verified!</b>
<tg-emoji emoji-id="5197269100878907942">🧾</tg-emoji> <b>Orders ID :</b> <code>{order_id_val}</code>
<tg-emoji emoji-id="5409250385753829649">👤</tg-emoji> <b>User :</b> {uname}
<tg-emoji emoji-id="5287231198098117669">🔰</tg-emoji> <b>Role :</b> {role_str}
<tg-emoji emoji-id="5258049708525380488">🎮</tg-emoji> <b>Game :</b> {cat_name}
<tg-emoji emoji-id="5431897022456145283">⏱</tg-emoji> <b>Duration :</b> {item_name}
<tg-emoji emoji-id="5413395871008058098">🔑</tg-emoji> <b>Key :</b>
{key_text}
<tg-emoji emoji-id="6242308461598610637">⏰</tg-emoji> <b>Time :</b> {time_str}
<tg-emoji emoji-id="5445195276291693508">✅</tg-emoji> <b>Status:</b> Completed (Auto)
<tg-emoji emoji-id="5436040291507247633">🙏</tg-emoji> <b>Thank you for your purchase!</b>"""

    row_pm = execute_db('SELECT post_media FROM items WHERE id=?', (item_id,), fetch=True)
    post_media = row_pm[0] if row_pm else None
    media_list = []
    link_btns = []
    other_media = []
    if post_media:
        try:
            loaded = json.loads(post_media)
            if isinstance(loaded, list): media_list = loaded
            elif isinstance(loaded, dict): media_list = [loaded]
        except:
            if ':' in post_media:
                m_type, content = post_media.split(':', 1)
                media_list = [{'type': m_type, 'content': content, 'caption': None}]
        for pm in media_list:
            m_type = pm.get('type')
            content = (pm.get('content') or '').strip()
            if m_type == 'text' and content:
                plain_c = re.sub(r'<[^>]+>', '', content).strip()
                url_m = re.search(r'(https?://\S+|t\.me/\S+)', plain_c)
                if url_m:
                    u_val = url_m.group(1)
                    if u_val.startswith("t.me/"):
                        u_val = "https://" + u_val
                    link_btns.append([IBtn(text="របៀបតម្លើង", url=u_val, style="primary", icon_custom_emoji_id="6019391833505798253")])
                    continue
            other_media.append(pm)

    receipt_kb = InlineKeyboardMarkup(inline_keyboard=link_btns) if link_btns else None
    if msg_id:
        try: await current_bot.delete_message(chat_id, msg_id)
        except: pass
    await current_bot.send_message(chat_id, msg, reply_markup=receipt_kb)

    for pm in other_media:
        m_type, content, cap = pm.get('type'), pm.get('content'), pm.get('caption') or None
        try:
            if m_type == 'photo': await current_bot.send_photo(chat_id, content, caption=cap)
            elif m_type == 'video': await current_bot.send_video(chat_id, content, caption=cap)
            elif m_type == 'document': await current_bot.send_document(chat_id, content, caption=cap)
            elif m_type == 'audio': await current_bot.send_audio(chat_id, content, caption=cap)
            elif m_type == 'voice': await current_bot.send_voice(chat_id, content, caption=cap)
            elif m_type == 'text': await current_bot.send_message(chat_id, content)
        except: pass

    user_row = execute_db('SELECT first_name, username FROM users WHERE id=?', (uid,), fetch=True)
    u_name = user_row[0] if user_row and user_row[0] else "Unknown"
    u_user = f"@{user_row[1]}" if user_row and user_row[1] else "គ្មាន"
    
    row_cat_info = execute_db('SELECT c.name, c.icon, i.icon FROM items i JOIN categories c ON i.cat_id = c.id WHERE i.id=?', (item_id,), fetch=True)
    c_name_bought = row_cat_info[0] if row_cat_info else "ផលលិតផល"
    c_icon_bought = row_cat_info[1] if row_cat_info else None
    i_icon_bought = row_cat_info[2] if row_cat_info else None
    c_emoji_bought = get_emoji_str(c_icon_bought, "")
    i_emoji_bought = get_emoji_str(i_icon_bought, "")

    kh_now = datetime.utcnow() + timedelta(hours=7)
    order_time_str = kh_now.strftime("%d-%m-%Y %I:%M:%S %p")

    if is_vip or is_res:
        res_role_txt = "🥇 Reseller VIP" if is_vip else "🥈 Reseller Normal"
        res_alert_txt = f"""<tg-emoji emoji-id="5197269100878907942">🧾</tg-emoji> <b>ID Order :</b> <code>{order_id_val}</code>
<tg-emoji emoji-id="5888781182249738113">🆔</tg-emoji> <b>User ID :</b> <code>{uid}</code>
<tg-emoji emoji-id="5904630315946611415">👤</tg-emoji> <b>User :</b> {uname}
<tg-emoji emoji-id="5298877105000439431">🔰</tg-emoji> <b>Role :</b> {res_role_txt}
<tg-emoji emoji-id="5258049708525380488">🎮</tg-emoji> <b>Game:</b> {c_name_bought} {c_emoji_bought}
<tg-emoji emoji-id="5413879192267805083">⏱</tg-emoji> <b>Duration:</b> {item_name} {i_emoji_bought}
<tg-emoji emoji-id="5413395871008058098">🔑</tg-emoji> <b>Key(s):</b> {qty}
<tg-emoji emoji-id="6235459831302460476">💰</tg-emoji> <b>Amount Paid:</b> ${total_paid:.2f} USD
<tg-emoji emoji-id="5451937962629544243">⏰</tg-emoji> <b>Time:</b> {order_time_str}
<tg-emoji emoji-id="5445195276291693508">✅</tg-emoji> <b>Status:</b> Completed (Auto)
<tg-emoji emoji-id="5436040291507247633">🙏</tg-emoji> <b>Thank you for your purchase!</b>"""
        await alert_to_channel(res_alert_txt, current_bot, target='reseller')
    else:
        alert_txt = f"""━━━━━━━━━━━━━━━━━━━━
🛒 <b>ការកម្មង់ពីរអតថិជនថ្មី!</b>
━━━━━━━━━━━━━━━━━━━━
· លេខសម្គាល់អតិថិជន : <code>{uid}</code>
· ឈ្មោះអ្នកអតិថិជិត : <b>{u_name}</b> ({u_user})
· ផលលិតផល : <b>{c_name_bought}</b>
· កព្ចាប់ : <b>{item_name}</b>
· តម្លៃ : <b>${total_paid:.2f}</b>
· ចំនួនដែលបានទិញ : <b>{qty}</b>
· បានទិញនៅម៉ោង : <b>{order_time_str}</b>
━━━━━━━━━━━━━━━━━━━━ 
🙏 សូមអរគុណបងដែលបងបានគាំទ្រឆានែលរបស់យើង❤️! 
━━━━━━━━━━━━━━━━━━━━"""
        await alert_to_channel(alert_txt, current_bot, target='user')

    rem_stock = execute_db('SELECT COUNT(*) FROM stock WHERE item_id=? AND is_sold=0', (item_id,), fetch=True)[0]
    if rem_stock <= 3:
        item_row = execute_db('SELECT price, cat_id, icon FROM items WHERE id=?', (item_id,), fetch=True)
        c_row = execute_db('SELECT name, icon FROM categories WHERE id=?', (item_row[1],), fetch=True) if item_row else None
        c_name = c_row[0] if c_row else "ទំនិញ"
        c_emoji = get_emoji_str(c_row[1], "") if c_row else ""
        i_emoji = get_emoji_str(item_row[2], "") if item_row else ""
        stock_status_title = "ស្តុកបានលក់អស់ហើយ!" if rem_stock == 0 else "ស្តុកជិតអស់ហើយ!"
        alert = f"""<tg-emoji emoji-id="6201692991694839983">🚨</tg-emoji>  • <b>{stock_status_title}</b>
<tg-emoji emoji-id="5409125874651903587">📦</tg-emoji> • <b>ទំនិញ</b> {c_name} {c_emoji} | {item_name} {i_emoji}
<tg-emoji emoji-id="6269366244462301331">⏳</tg-emoji> • <b>ស្តុកនៅសល់តែ {rem_stock} ប៉ុណ្ណោះ</b>
<tg-emoji emoji-id="6102563003314479651">✅</tg-emoji> ចុច <tg-emoji emoji-id="6284847737548578337">🛒</tg-emoji> <b>BUY NOW</b> ដើម្បីទិញបង្ហើយ"""
        kb = InlineKeyboardMarkup(inline_keyboard=[[IBtn(text="BUY NOW", callback_data=f"sel_item_{item_id}", style="success", icon_custom_emoji_id="6195203351945158669")]])
        users = execute_db('SELECT id FROM users', fetchall=True)
        for u in users:
            try: await current_bot.send_message(u[0], render_clean_text(alert), reply_markup=kb)
            except: pass

# --- VERIFY PAYMENT & CANCEL QR HANDLERS ---



def build_truemoney_qr_caption(cat_name, cat_icon, item_name, item_icon, total, payment_id, rem_secs=600):
    rem_secs = max(0, int(rem_secs))
    mm, ss = divmod(rem_secs, 60)
    cat_em = get_emoji_str(cat_icon, "")
    itm_em = get_emoji_str(item_icon, "")
    cat_disp = f"{escape_html(cat_name)} {cat_em}".strip()
    itm_disp = f"{escape_html(item_name)} {itm_em}".strip()
    return f"""<tg-emoji emoji-id="6197485379738674441">🏦</tg-emoji> <b>TRUEMONEY PAY WAY</b> <tg-emoji emoji-id="6197485379738674441">🏦</tg-emoji>
━━━━━━━━━━━━━━━━━━━━
<blockquote>• <tg-emoji emoji-id="5445146945024720188">📦</tg-emoji> <b>Product :</b> <code>{cat_disp}</code>
• <tg-emoji emoji-id="5269501182258205420">🏷</tg-emoji> <b>Plan :</b> <code>{itm_disp}</code>
• <tg-emoji emoji-id="5447453226498552490">💰</tg-emoji> <b>Price :</b> <code>${float(total):.2f}</code>
• <tg-emoji emoji-id="6194707296107372914">🔖</tg-emoji> <b>Payment ID :</b> <code>VBEN-{escape_html(str(payment_id))}</code>
<tg-emoji emoji-id="6194754974539326139">🔒</tg-emoji> <b>QR 1 Scan only once</b>
<tg-emoji emoji-id="5348289410955754971">⏳</tg-emoji> <b>QR expired :</b> <code>{mm:02d} : {ss:02d}</code> <tg-emoji emoji-id="4954254104604967967">⏱</tg-emoji></blockquote>
<tg-emoji emoji-id="6194804005885979475">⚡</tg-emoji> <i>ពេលអ្នកផេរលុយរួចប្រព័ន្វនឹងពិនិត្រមើលដោយស្វ័យប្រវត្តិ…ហើយទម្លាក់ Key mod នឹងវីដេអូរបៀបដាក់អោយអូតូយកមង….</i>
━━━━━━━━━━━━━━━━━━━━"""


@dp.callback_query(F.data.startswith("truemoneypay_"))
async def handle_truemoney_pay(call: CallbackQuery, bot: Bot):
    try:
        await call.answer()
    except Exception:
        pass
    parts = call.data.split("_")
    item_id, qty = int(parts[1]), int(parts[2])
    uid = call.from_user.id
    if has_active_pending_qr(uid):
        try: await call.answer("⏳ QR មានមួយហើយអ្នកបង្កើតនៅខាងលើមិញសូមអ្នកយក QR ខាងលើនឹងទៅផេរទៅ ទាល់តែ QR នឹងផុតកំណត់ ឬ ចុចបោះបង់វាទើបបងអាច បង្កើត QR ម្ដងទៀតបាន"[:195], show_alert=True)
        except Exception: pass
        return await call.message.answer("⏳ QR មានមួយហើយអ្នកបង្កើតនៅខាងលើមិញសូមអ្នកយក QR ខាងលើនឹងទៅផេរទៅ ទាល់តែ QR នឹងផុតកំណត់ ឬ ចុចបោះបង់វាទើបបងអាច បង្កើត QR ម្ដងទៀតបាន")

    stock_qty = get_item_stock(item_id)
    if qty > stock_qty:
        return await call.message.answer(f"❌ ស្តុកមិនគ្រប់គ្រាន់ទេ! (មាន {stock_qty})")

    acc_id = (get_setting('truemoney_account_id', '') or '').strip()
    if not acc_id:
        return await call.message.answer('<tg-emoji emoji-id="6100333528740801952">⚠️</tg-emoji> <b>Admin មិនទាន់បានកំណត់ ID Account TrueMoney នៅក្នុង Payment Truemony ទេ!</b>')

    res_usr = execute_db('SELECT is_reseller, is_reseller_vip FROM users WHERE id=?', (uid,), fetch=True)
    is_res = res_usr[0] if (res_usr and res_usr[0]) else 0
    is_vip = res_usr[1] if (res_usr and len(res_usr) > 1 and res_usr[1]) else 0

    item = execute_db('''SELECT items.name, items.price, items.reseller_price, categories.name, items.reseller_vip_price, categories.icon, items.icon FROM items JOIN categories ON items.cat_id = categories.id WHERE items.id=?''', (item_id,), fetch=True)
    if not item:
        return await call.message.answer("❌ មិនមានទិន្នន័យទំនិញនេះទេ!")

    cat_name, item_name = item[3], item[0]
    cat_icon = item[5] if len(item) > 5 else None
    item_icon = item[6] if len(item) > 6 else None
    vip_p = item[4] if (len(item) > 4 and item[4] and item[4] > 0) else 0.0
    if is_vip and vip_p > 0: u_price = vip_p
    elif is_res: u_price = item[2]
    else: u_price = item[1]
    total = round(u_price * qty, 2)

    try: loading_msg = await call.message.edit_text('<tg-emoji emoji-id="6197485379738674441">🏦</tg-emoji> <b>QR TrueMoney កំពុងបង្កើតសូមរង់ចាំ…..</b>')
    except Exception: loading_msg = await call.message.answer('<tg-emoji emoji-id="6197485379738674441">🏦</tg-emoji> <b>QR TrueMoney កំពុងបង្កើតសូមរង់ចាំ…..</b>')

    payment_id = f"TM{int(time.time())}{uid % 1000:03d}"
    m_name = (get_setting('truemoney_qr_name', '') or 'TRUEMONEY STORE').strip()
    qr_string = generate_truemoney_khqr_string(acc_id, total, merchant_name=m_name, bill_no=payment_id)
    md5_hash = hashlib.md5(qr_string.encode("utf-8")).hexdigest() if qr_string else ""

    photo_input = None
    if qr_string:
        try:
            photo_input = BufferedInputFile(create_truemoney_khqr_card(qr_string, total, m_name), filename="truemoney_khqr.png")
        except Exception as e:
            logger.error(f"create_truemoney_khqr_card failed: {e}")

    cap = build_truemoney_qr_caption(cat_name, cat_icon, item_name, item_icon, total, payment_id, 600)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="Cancel QR", callback_data=f"cancel_qr_{payment_id}", style="danger", icon_custom_emoji_id="6102914615107133393", btn_key="cancel_qr")]
    ])

    if loading_msg:
        try: await loading_msg.delete()
        except Exception: pass

    if photo_input:
        sent_msg = await bot.send_photo(call.message.chat.id, photo=photo_input, caption=cap, reply_markup=kb)
    else:
        sent_msg = await bot.send_message(call.message.chat.id, cap, reply_markup=kb)

    execute_db(
        """INSERT OR REPLACE INTO pending_payments
           (payment_id, pay_type, user_id, chat_id, item_id, qty, msg_id, total, item_name, created_at, is_done, md5)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)""",
        (payment_id, 'truemoney', uid, call.message.chat.id, item_id, qty, sent_msg.message_id, total, item_name, time.time(), md5_hash)
    )
    db_ctx, owner_ctx, clone_ctx = current_db_var.get(), current_owner_var.get(), is_clone_var.get()
    has_photo = bool(photo_input)
    run_bg_task(poll_truemoney_payment(call, uid, call.message.chat.id, payment_id, md5_hash, item_id, qty, sent_msg.message_id, total, item_name, cat_name, cat_icon, item_icon, kb, has_photo, bot, db_ctx, owner_ctx, clone_ctx))


async def poll_truemoney_payment(call, uid, chat_id, payment_id, md5_hash, item_id, qty, msg_id, total_paid, item_name, cat_name, cat_icon, item_icon, kb, has_photo, current_bot: Bot, db_ctx, owner_ctx, clone_ctx):
    current_db_var.set(db_ctx)
    current_owner_var.set(owner_ctx)
    is_clone_var.set(clone_ctx)
    timeout = time.time() + 600
    tick = 0
    while time.time() < timeout:
        p_row = execute_db('SELECT is_done FROM pending_payments WHERE payment_id=?', (str(payment_id),), fetch=True)
        if p_row and p_row[0] != 0:
            return
        paid = await truemoney_check_paid_async(payment_id, md5_hash, total_paid)
        if paid:
            execute_db('UPDATE pending_payments SET is_done=1 WHERE payment_id=?', (str(payment_id),))
            await deliver_item(call, uid, chat_id, item_id, qty, msg_id, total_paid, item_name, current_bot)
            return
        await asyncio.sleep(5)
        tick += 1
        if tick % 2 == 0 and msg_id:
            rem = max(0, int(timeout - time.time()))
            new_cap = build_truemoney_qr_caption(cat_name, cat_icon, item_name, item_icon, total_paid, payment_id, rem)
            try:
                if has_photo:
                    await current_bot.edit_message_caption(chat_id=chat_id, message_id=msg_id, caption=new_cap, reply_markup=kb)
                else:
                    await current_bot.edit_message_text(chat_id=chat_id, message_id=msg_id, text=new_cap, reply_markup=kb)
            except Exception:
                pass

    p_row = execute_db('SELECT is_done FROM pending_payments WHERE payment_id=?', (str(payment_id),), fetch=True)
    if p_row and p_row[0] == 0:
        execute_db('UPDATE pending_payments SET is_done=3 WHERE payment_id=?', (str(payment_id),))
        try: await current_bot.delete_message(chat_id, msg_id)
        except Exception: pass
        try:
            await current_bot.send_message(
                chat_id,
                f'<tg-emoji emoji-id="5348289410955754971">⏳</tg-emoji> <b>QR has expired for 10:00 minutes Payment ID.</b> <code>VBEN-{escape_html(str(payment_id))}</code>'
            )
        except Exception: pass


@dp.callback_query(F.data.startswith("raksmeypay_"))
async def handle_raksmeypay_aba(call: CallbackQuery, bot: Bot):
    try:
        await call.answer()
    except Exception:
        pass
    parts = call.data.split("_")
    item_id, qty = int(parts[1]), int(parts[2])
    uid = call.from_user.id
    if has_active_pending_qr(uid):
        try: await call.answer("⏳ QR មានមួយហើយអ្នកបង្កើតនៅខាងលើមិញសូមអ្នកយក QR ខាងលើនឹងទៅផេរទៅ ទាល់តែ QR នឹងផុតកំណត់ ឬ ចុចបោះបង់វាទើបបងអាច បង្កើត QR ម្ដងទៀតបាន"[:195], show_alert=True)
        except Exception: pass
        return await call.message.answer("⏳ QR មានមួយហើយអ្នកបង្កើតនៅខាងលើមិញសូមអ្នកយក QR ខាងលើនឹងទៅផេរទៅ ទាល់តែ QR នឹងផុតកំណត់ ឬ ចុចបោះបង់វាទើបបងអាច បង្កើត QR ម្ដងទៀតបាន")

    stock_qty = get_item_stock(item_id)
    if qty > stock_qty:
        return await call.message.answer(f"❌ ស្តុកមិនគ្រប់គ្រាន់ទេ! (មាន {stock_qty})")

    res_usr = execute_db('SELECT is_reseller, is_reseller_vip FROM users WHERE id=?', (uid,), fetch=True)
    is_res = res_usr[0] if (res_usr and res_usr[0]) else 0
    is_vip = res_usr[1] if (res_usr and len(res_usr) > 1 and res_usr[1]) else 0

    item = execute_db('''SELECT items.name, items.price, items.reseller_price, categories.name, items.reseller_vip_price, categories.icon, items.icon FROM items JOIN categories ON items.cat_id = categories.id WHERE items.id=?''', (item_id,), fetch=True)
    if not item:
        return await call.message.answer("❌ មិនមានទិន្នន័យទំនិញនេះទេ!")

    cat_name, item_name = item[3], item[0]
    cat_icon = item[5] if len(item) > 5 else None
    item_icon = item[6] if len(item) > 6 else None
    vip_p = item[4] if (len(item) > 4 and item[4] and item[4] > 0) else 0.0
    if is_vip and vip_p > 0: u_price = vip_p
    elif is_res: u_price = item[2]
    else: u_price = item[1]
    total = round(u_price * qty, 2)

    try: loading_msg = await call.message.edit_text('<tg-emoji emoji-id="6316599954026535998">🏦</tg-emoji> <b>QR RaksmeyPay កំពុងបង្កើតសូមរង់ចាំ…..</b>')
    except Exception: loading_msg = await call.message.answer('<tg-emoji emoji-id="6316599954026535998">🏦</tg-emoji> <b>QR RaksmeyPay កំពុងបង្កើតសូមរង់ចាំ…..</b>')

    payment_id = f"RP{int(time.time())}{uid % 1000:03d}"
    remark = f"Order {cat_name} {item_name}"[:50]
    res = await raksmeypay_create_qr_async(payment_id, total, remark=remark)
    if not res.get("ok"):
        err_msg = f'<tg-emoji emoji-id="6100333528740801952">⚠️</tg-emoji> <b>{escape_html(res.get("error") or "មិនអាចបង្កើត QR RaksmeyPay បានទេ!")}</b>'
        try: await loading_msg.edit_text(err_msg)
        except Exception: pass
        return

    pay_url = res.get("pay_url")
    qr_string = res.get("qr_string")
    qr_image = res.get("qr_image")
    photo_input = None
    if qr_string:
        try:
            m_name = extract_khqr_merchant_name(qr_string, res)
            photo_input = BufferedInputFile(create_aba_khqr_card(qr_string, total, m_name), filename="raksmeypay_aba.png")
        except Exception as e:
            logger.error(f"create_aba_khqr_card raksmeypay failed: {e}")
    elif qr_image and str(qr_image).startswith("data:image"):
        try:
            b64_str = qr_image.split(",", 1)[1]
            photo_input = BufferedInputFile(base64.b64decode(b64_str), filename="raksmeypay_aba.png")
        except Exception:
            pass
    elif pay_url:
        try:
            m_name = get_setting('aba_qr_name', 'ABA MERCHANT') or 'ABA MERCHANT'
            photo_input = BufferedInputFile(create_aba_khqr_card(pay_url, total, m_name), filename="raksmeypay_aba.png")
        except Exception:
            pass

    cap = build_aba_qr_caption(cat_name, cat_icon, item_name, item_icon, total, payment_id, 600)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="បើកទូរទាត់ ABA (RaksmeyPay)", url=pay_url, style="primary", icon_custom_emoji_id="6325675417491481533", btn_key="open_aba")],
        [IBtn(text="Verify Check Payment", callback_data=f"vfy_rp_{payment_id}", style="success", icon_custom_emoji_id="5904704361182798355", btn_key="vfy_rp")],
        [IBtn(text="Cancel QR", callback_data=f"cancel_qr_{payment_id}", style="danger", icon_custom_emoji_id="6102914615107133393", btn_key="cancel_qr")]
    ])

    if loading_msg:
        try: await loading_msg.delete()
        except Exception: pass

    if photo_input:
        sent_msg = await bot.send_photo(call.message.chat.id, photo=photo_input, caption=cap, reply_markup=kb)
    else:
        sent_msg = await bot.send_message(call.message.chat.id, cap, reply_markup=kb)

    execute_db(
        """INSERT OR REPLACE INTO pending_payments
           (payment_id, pay_type, user_id, chat_id, item_id, qty, msg_id, total, item_name, created_at, is_done)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)""",
        (payment_id, 'raksmeypay', uid, call.message.chat.id, item_id, qty, sent_msg.message_id, total, item_name, time.time())
    )
    db_ctx, owner_ctx, clone_ctx = current_db_var.get(), current_owner_var.get(), is_clone_var.get()
    has_photo = bool(photo_input)
    run_bg_task(poll_raksmeypay_payment(call, uid, call.message.chat.id, payment_id, item_id, qty, sent_msg.message_id, total, item_name, cat_name, cat_icon, item_icon, kb, has_photo, bot, db_ctx, owner_ctx, clone_ctx))


async def poll_raksmeypay_payment(call, uid, chat_id, payment_id, item_id, qty, msg_id, total_paid, item_name, cat_name, cat_icon, item_icon, kb, has_photo, current_bot: Bot, db_ctx, owner_ctx, clone_ctx):
    current_db_var.set(db_ctx)
    current_owner_var.set(owner_ctx)
    is_clone_var.set(clone_ctx)
    timeout = time.time() + 600
    tick = 0
    while time.time() < timeout:
        p_row = execute_db('SELECT is_done FROM pending_payments WHERE payment_id=?', (str(payment_id),), fetch=True)
        if p_row and p_row[0] != 0:
            return
        v_res = await raksmeypay_verify_payment_async(payment_id, total_paid)
        if v_res.get("paid"):
            execute_db('UPDATE pending_payments SET is_done=1 WHERE payment_id=?', (str(payment_id),))
            await deliver_item(call, uid, chat_id, item_id, qty, msg_id, total_paid, item_name, current_bot)
            return
        await asyncio.sleep(5)
        tick += 1
        if tick % 2 == 0 and msg_id:
            rem = max(0, int(timeout - time.time()))
            new_cap = build_aba_qr_caption(cat_name, cat_icon, item_name, item_icon, total_paid, payment_id, rem)
            try:
                if has_photo:
                    await current_bot.edit_message_caption(chat_id=chat_id, message_id=msg_id, caption=new_cap, reply_markup=kb)
                else:
                    await current_bot.edit_message_text(chat_id=chat_id, message_id=msg_id, text=new_cap, reply_markup=kb)
            except Exception:
                pass

    p_row = execute_db('SELECT is_done FROM pending_payments WHERE payment_id=?', (str(payment_id),), fetch=True)
    if p_row and p_row[0] == 0:
        execute_db('UPDATE pending_payments SET is_done=3 WHERE payment_id=?', (str(payment_id),))
        try: await current_bot.delete_message(chat_id, msg_id)
        except Exception: pass
        try:
            await current_bot.send_message(
                chat_id,
                f'<tg-emoji emoji-id="5348289410955754971">⏳</tg-emoji> <b>QR has expired for 10:00 minutes Payment ID.</b> <code>VBEN-{escape_html(str(payment_id))}</code>'
            )
        except Exception: pass


@dp.callback_query(F.data.startswith("vfy_rp_"))
async def verify_raksmeypay_handler(call: CallbackQuery, bot: Bot):
    payment_id = call.data.replace("vfy_rp_", "")
    row = execute_db("SELECT user_id, chat_id, item_id, qty, msg_id, total, item_name, is_done FROM pending_payments WHERE payment_id=?", (payment_id,), fetch=True)
    if not row:
        return await call.answer("❌ មិនមានទិន្នន័យ QR នេះទេ ឬផុតកំណត់ហើយ!", show_alert=True)
    uid, chat_id, item_id, qty, msg_id, total, item_name, is_done = row
    if is_done == 1:
        return await call.answer("✅ ការទូទាត់ត្រូវបានផ្ទៀងផ្ទាត់ និងប្រគល់ទំនិញរួចរាល់ហើយ!", show_alert=True)
    if is_done == 2:
        return await call.answer("❌ QR នេះត្រូវបានបោះបង់រួចហើយ!", show_alert=True)
    v_res = await raksmeypay_verify_payment_async(payment_id, float(total))
    if v_res.get("paid"):
        execute_db("UPDATE pending_payments SET is_done=1 WHERE payment_id=?", (payment_id,))
        await deliver_item(call, uid, chat_id, item_id, qty, msg_id, total, item_name, bot)
        await call.answer("✅ ការទូទាត់ទទួលបានជោគជ័យ! ទំនិញត្រូវបានទម្លាក់ជូនហើយ។", show_alert=True)
    else:
        err_note = v_res.get("error") or v_res.get("status") or "PENDING"
        await call.answer(f"❌ មិនទាន់ឃើញការបង់ប្រាក់ទេ ({err_note})!", show_alert=True)


@dp.callback_query(F.data.startswith("vfy_aba_"))
async def verify_aba_handler(call: CallbackQuery, bot: Bot):
    payment_id = call.data.replace("vfy_aba_", "")
    row = execute_db("SELECT user_id, chat_id, item_id, qty, msg_id, total, item_name, is_done FROM pending_payments WHERE payment_id=?", (payment_id,), fetch=True)
    if not row:
        return await call.answer("❌ មិនមានទិន្នន័យ QR នេះទេ ឬផុតកំណត់ហើយ!", show_alert=True)
    
    uid, chat_id, item_id, qty, msg_id, total, item_name, is_done = row
    if is_done == 1:
        return await call.answer("✅ ការទូទាត់ត្រូវបានផ្ទៀងផ្ទាត់ និងប្រគល់ទំនិញរួចរាល់ហើយ!", show_alert=True)
    if is_done == 2:
        return await call.answer("❌ QR នេះត្រូវបានបោះបង់រួចហើយ!", show_alert=True)

    paid = await aba_check_paid_async(payment_id)
    if paid:
        execute_db("UPDATE pending_payments SET is_done=1 WHERE payment_id=?", (payment_id,))
        await aba_mark_credited_async(payment_id)
        await deliver_item(call, uid, chat_id, item_id, qty, msg_id, total, item_name, bot)
        await call.answer("✅ ការទូទាត់ទទួលបានជោគជ័យ! ទំនិញត្រូវបានទម្លាក់ជូនហើយ។", show_alert=True)
    else:
        await call.answer("❌ មិនទាន់ឃើញការបង់ប្រាក់ទេ! សូមបាញ់ប្រាក់សិន រួចចុច Verify Payment ម្តងទៀត។", show_alert=True)


@dp.callback_query(F.data.startswith("vfy_bkg_"))
async def verify_bakong_handler(call: CallbackQuery, bot: Bot):
    payment_id = call.data.replace("vfy_bkg_", "")
    row = execute_db("SELECT user_id, chat_id, item_id, qty, msg_id, total, item_name, is_done FROM pending_payments WHERE payment_id=?", (payment_id,), fetch=True)
    if not row:
        return await call.answer("❌ មិនមានទិន្នន័យ QR នេះទេ ឬផុតកំណត់ហើយ!", show_alert=True)
    
    uid, chat_id, item_id, qty, msg_id, total, item_name, is_done = row
    if is_done == 1:
        return await call.answer("✅ ការទូទាត់ត្រូវបានផ្ទៀងផ្ទាត់ និងប្រគល់ទំនិញរួចរាល់ហើយ!", show_alert=True)
    if is_done == 2:
        return await call.answer("❌ QR នេះត្រូវបានបោះបង់រួចហើយ!", show_alert=True)

    paid = await bakong_check_paid_async(payment_id)
    if paid:
        execute_db("UPDATE pending_payments SET is_done=1 WHERE payment_id=?", (payment_id,))
        await deliver_item(call, uid, chat_id, item_id, qty, msg_id, total, item_name, bot)
        await call.answer("✅ ការទូទាត់ទទួលបានជោគជ័យ! ទំនិញត្រូវបានទម្លាក់ជូនហើយ។", show_alert=True)
    else:
        await call.answer("❌ មិនទាន់ឃើញការបង់ប្រាក់ទេ! សូមបាញ់ប្រាក់សិន រួចចុច Verify Payment ម្តងទៀត។", show_alert=True)


@dp.callback_query(F.data.startswith("cancel_qr_"))
async def cancel_qr_handler(call: CallbackQuery, bot: Bot):
    payment_id = call.data.replace("cancel_qr_", "")
    execute_db("UPDATE pending_payments SET is_done=2 WHERE payment_id=?", (payment_id,))
    try:
        await call.message.delete()
    except:
        pass
    await call.message.answer("<tg-emoji emoji-id=\"6176808917549453468\">❌</tg-emoji> <b>អ្នកបានបោះបង់ការទូទាត់ QR នេះរួចរាល់ហើយ!</b>")
    await call.answer("❌ បានបោះបង់ QR!", show_alert=True)


@dp.callback_query(F.data == "buy_now_direct")
async def buy_now_direct_btn(call: CallbackQuery, bot: Bot):
    await send_categories(call, bot)
    await call.answer()

# ====================================================================================================
# [ 💰 PAY BALANCE / TOP UP / BALANCE / MY ORDERS ]
# ====================================================================================================


@dp.callback_query(F.data.startswith("paybal_"))
async def handle_pay_balance(call: CallbackQuery, bot: Bot):
    parts = call.data.split("_")
    item_id, qty = int(parts[1]), int(parts[2])
    uid = call.from_user.id

    stock_qty = get_item_stock(item_id)
    if qty > stock_qty:
        return await call.answer(f"❌ ស្តុកមិនគ្រប់គ្រាន់ទេ! (មាន {stock_qty})", show_alert=True)

    res_usr = execute_db('SELECT is_reseller, is_reseller_vip, COALESCE(balance, 0.0) FROM users WHERE id=?', (uid,), fetch=True)
    is_res = res_usr[0] if (res_usr and res_usr[0]) else 0
    is_vip = res_usr[1] if (res_usr and len(res_usr) > 1 and res_usr[1]) else 0
    user_bal = float(res_usr[2] if (res_usr and len(res_usr) > 2 and res_usr[2] is not None) else 0.0)

    item = execute_db('SELECT name, price, reseller_price, reseller_vip_price FROM items WHERE id=?', (item_id,), fetch=True)
    if not item:
        return await call.answer("❌ មិនមានទិន្នន័យទំនិញនេះទេ!", show_alert=True)

    item_name = item[0]
    vip_p = item[3] if (len(item) > 3 and item[3] and item[3] > 0) else 0.0
    if is_vip and vip_p > 0: u_price = vip_p
    elif is_res: u_price = item[2]
    else: u_price = item[1]
    total = round(u_price * qty, 2)

    if user_bal < total:
        err_txt = (
            f"❌ សូមអភ័យទោសបងប្រុសបងមិនទាន់មានសមតុល្យគ្រប់គ្រាន់សម្រាប់ទិញតាម Pay Balance នោះតេ "
            f"បងមាន ${user_bal:.2f} / ${total:.2f} សូមបងចុច វិធីបង់ប្រាក់តាមវិធីផ្សេងទៅណា👃"
        )
        try:
            await call.answer(err_txt[:195], show_alert=True)
        except Exception:
            pass
        return await call.message.answer(err_txt)

    execute_db('UPDATE users SET balance = COALESCE(balance, 0.0) - ? WHERE id=?', (total, uid))
    await call.answer("✅ ទូទាត់តាម Pay Balance ជោគជ័យ!", show_alert=True)
    await deliver_item(call, uid, call.message.chat.id, item_id, qty, call.message.message_id, total, item_name, bot)


@dp.callback_query(F.data == "my_balance")
async def my_balance_handler(call: CallbackQuery):
    try: await call.answer()
    except Exception: pass
    uid = call.from_user.id
    row = execute_db('SELECT is_reseller, is_reseller_vip, COALESCE(balance, 0.0) FROM users WHERE id=?', (uid,), fetch=True)
    is_res = row[0] if (row and row[0]) else 0
    is_vip = row[1] if (row and len(row) > 1 and row[1]) else 0
    bal = float(row[2] if (row and len(row) > 2 and row[2] is not None) else 0.0)

    if is_vip:
        role_txt = "Reseller VIP"
    elif is_res:
        role_txt = "Reseller"
    else:
        role_txt = "Customers"

    text = render_clean_text(
        f'<tg-emoji emoji-id="6235459831302460476">💳</tg-emoji> <b>Balance / តុល្យភាព</b>\n\n'
        f'<tg-emoji emoji-id="5841276284155467413">👤</tg-emoji> <b>User ID:</b> <code>{uid}</code>\n'
        f'<tg-emoji emoji-id="5413395871008058098">🔰</tg-emoji> <b>Role:</b> {role_txt}\n'
        f'<tg-emoji emoji-id="6235459831302460476">💰</tg-emoji> <b>Your balance:</b> <code>${bal:.2f}</code>'
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="Top Up / បព្ចូាលទឹកប្រាក់", callback_data="topup_menu", style="primary", icon_custom_emoji_id="5447579253723918909", btn_key="topup")],
        [IBtn(text="Back", callback_data="back_to_start", style="danger", icon_custom_emoji_id="5447651546613449378")]
    ])
    try:
        await call.message.edit_text(text, reply_markup=kb)
    except Exception:
        try: await call.message.delete()
        except Exception: pass
        await call.message.answer(text, reply_markup=kb)


def _orders_font(size: int, bold: bool = False):
    candidates = (
        ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf", "arialbd.ttf"]
        if bold else
        ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", "arial.ttf"]
    )
    for path in candidates:
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            continue
    return ImageFont.load_default(size)


def _wrap_cell_text(draw, text: str, font, max_w: int) -> list[str]:
    if not text:
        return [""]
    lines = []
    for raw_line in str(text).splitlines():
        words = raw_line.split(" ")
        cur = ""
        for w in words:
            test = (cur + " " + w).strip() if cur else w
            if draw.textlength(test, font=font) <= max_w:
                cur = test
            else:
                if cur:
                    lines.append(cur)
                if draw.textlength(w, font=font) <= max_w:
                    cur = w
                else:
                    # Hard-break long key token
                    chunk = ""
                    for ch in w:
                        if draw.textlength(chunk + ch, font=font) <= max_w:
                            chunk += ch
                        else:
                            if chunk:
                                lines.append(chunk)
                            chunk = ch
                    cur = chunk
        if cur:
            lines.append(cur)
    return lines or [""]


def create_my_orders_image(orders: list, display_user: str) -> bytes:
    W = 1400
    margin_x = 45
    top_y = 42
    table_w = W - margin_x * 2

    # 6 columns matching reference table: Order ID | Product | Amount | Status | Key(s) | Date
    col_widths = [210, 210, 175, 195, 370, 200]  # sum = 1360? Adjust to table_w=1310
    col_widths = [205, 195, 165, 190, 360, 195]  # sum = 1310 = 1400 - 90
    headers = ["Order ID", "Product", "Amount", "Status", "Key(s)", "Date"]

    f_title = _orders_font(34, bold=True)
    f_sub = _orders_font(20, bold=False)
    f_hdr = _orders_font(20, bold=True)
    f_cell = _orders_font(19, bold=False)

    tmp_img = Image.new("RGB", (W, 400), (255, 255, 255))
    tmp_draw = ImageDraw.Draw(tmp_img)

    cell_pad_x = 12
    cell_pad_y = 14
    line_h = 26

    prepared_rows = []
    for o in orders:
        ord_id, qty, total_price, order_date, key_data, item_name, cat_name = o
        ord_str = f"ORD-{ord_id} (x{qty})"
        prod_str = f"{cat_name} - {item_name}" if cat_name else (item_name or "Package")
        amt_str = f"${float(total_price or 0):.2f}"
        status_str = "COMPLETED"
        raw_keys = [k.strip() for k in str(key_data or "").splitlines() if k.strip()]
        keys_str = ", ".join(raw_keys) if raw_keys else "-"
        date_str = str(order_date or "")[:16]

        vals = [ord_str, prod_str, amt_str, status_str, keys_str, date_str]
        wrapped_cols = [
            _wrap_cell_text(tmp_draw, vals[idx], f_cell, col_widths[idx] - cell_pad_x * 2)
            for idx in range(6)
        ]
        max_lines = max(len(c) for c in wrapped_cols)
        row_h = max(56, max_lines * line_h + cell_pad_y * 2)
        prepared_rows.append((wrapped_cols, row_h))

    hdr_h = 46
    table_top = 135
    total_rows_h = sum(rh for _, rh in prepared_rows)
    H = max(560, table_top + hdr_h + total_rows_h + 70)

    img = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(img)

    # Title & Generated Timestamp (UTC+7 Cambodia real time)
    now_kh = datetime.utcnow() + timedelta(hours=7)
    gen_str = now_kh.strftime("%d-%m-%Y %I:%M %p")
    d.text((margin_x, top_y), f"My Orders — {display_user}", font=f_title, fill=(17, 17, 17))
    d.text((margin_x, top_y + 46), f"Generated: {gen_str} · {len(orders)} order(s)", font=f_sub, fill=(102, 102, 102))

    # Draw Table Header (Dark Green #2E7D32)
    GREEN_HDR = (46, 125, 50)
    BORDER_GRAY = (140, 140, 140)
    d.rectangle([margin_x, table_top, margin_x + table_w, table_top + hdr_h], fill=GREEN_HDR, outline=BORDER_GRAY, width=1)

    cx = margin_x
    for idx, h_txt in enumerate(headers):
        d.text((cx + cell_pad_x, table_top + 11), h_txt, font=f_hdr, fill=(255, 255, 255))
        cx += col_widths[idx]
        if idx < 5:
            d.line([(cx, table_top), (cx, table_top + hdr_h)], fill=BORDER_GRAY, width=1)

    # Draw Data Rows
    cy = table_top + hdr_h
    for r_idx, (wrapped_cols, row_h) in enumerate(prepared_rows):
        row_bg = (255, 255, 255) if r_idx % 2 == 0 else (248, 250, 248)
        d.rectangle([margin_x, cy, margin_x + table_w, cy + row_h], fill=row_bg, outline=BORDER_GRAY, width=1)
        cx = margin_x
        for c_idx, lines_list in enumerate(wrapped_cols):
            ty = cy + cell_pad_y
            for ln in lines_list:
                d.text((cx + cell_pad_x, ty), ln, font=f_cell, fill=(20, 20, 20))
                ty += line_h
            cx += col_widths[c_idx]
            if c_idx < 5:
                d.line([(cx, cy), (cx, cy + row_h)], fill=BORDER_GRAY, width=1)
        cy += row_h

    bio = BytesIO()
    img.save(bio, format="PNG")
    bio.seek(0)
    return bio.getvalue()


@dp.callback_query(F.data == "my_orders_cb")
async def my_orders_cb_handler(call: CallbackQuery, state: FSMContext):
    try: await call.answer()
    except Exception: pass
    uid = call.from_user.id
    orders = execute_db("""
        SELECT o.id, o.qty, o.total_price, o.date, o.key_data, i.name, c.name
        FROM orders o
        LEFT JOIN items i ON o.item_id = i.id
        LEFT JOIN categories c ON i.cat_id = c.id
        WHERE o.user_id=?
        ORDER BY o.id DESC
        LIMIT 5
    """, (uid,), fetchall=True)

    back_kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="Back", callback_data="back_to_start", style="danger", icon_custom_emoji_id="5447651546613449378")]
    ])
    if not orders:
        text = render_clean_text(
            '<tg-emoji emoji-id="5447387942995655277">🔑</tg-emoji> <b>មិនទាន់មានការបព្ជាទិញនៅឡើយតេ!</b>\n'
            '<tg-emoji emoji-id="6071226041454564573">🛒</tg-emoji> សូមចុចមុខងារ Buy Now ដើម្បីកម្មង់ទំនិញ!'
        )
        try: return await call.message.edit_text(text, reply_markup=back_kb)
        except Exception: return await call.message.answer(text, reply_markup=back_kb)

    display_user = f"@{call.from_user.username}" if call.from_user.username else (call.from_user.first_name or f"User_{uid}")
    try:
        img_bytes = create_my_orders_image(orders, display_user)
        try: await call.message.delete()
        except Exception: pass
        return await call.message.answer_photo(
            BufferedInputFile(img_bytes, filename="my_orders.png"),
            caption=f"📄 Your last {len(orders)} orders",
            reply_markup=back_kb
        )
    except Exception as e:
        logger.error(f"Error generating my_orders image: {e}")

    cards = []
    for o in orders:
        ord_id, qty, total_price, order_date, key_data, item_name, cat_name = o
        cat_name = escape_html(cat_name or "ហ្គេម")
        item_name = escape_html(item_name or "កញ្ចប់ទំនិញ")
        key_data = escape_html(key_data or "គ្មានទិន្នន័យ Key")
        order_date = order_date or ""
        cards.append(
            f'<tg-emoji emoji-id="5445023138297447592">📦</tg-emoji> <b>#{ord_id} | {cat_name} - {item_name}</b>\n'
            f'🔑 Key: <code>{key_data}</code>\n'
            f'💰 តម្លៃ: <b>${total_price:.2f}</b> | 📅 {order_date}'
        )
    full_txt = render_clean_text(
        '<tg-emoji emoji-id="5445023138297447592">📋</tg-emoji> <b>ការបព្ជាទិញរបស់ខ្ញុំ (5 ចុងក្រោយ)៖</b>\n━━━━━━━━━━━━━━━━━━━━━\n'
        + "\n━━━━━━━━━━━━━━━━━━━━━\n".join(cards)
    )
    try:
        await call.message.edit_text(full_txt, reply_markup=back_kb)
    except Exception:
        await call.message.answer(full_txt, reply_markup=back_kb)


@dp.callback_query(F.data == "topup_menu")
async def topup_menu_handler(call: CallbackQuery):
    try: await call.answer()
    except Exception: pass
    text = render_clean_text(
        '<tg-emoji emoji-id="5447579253723918909">💵</tg-emoji> <b>Top Up Balance</b>\n\nChoose an amount:'
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            IBtn(text="$10.00", callback_data="topup_amt_10.00", style="primary", icon_custom_emoji_id="5447579253723918909"),
            IBtn(text="$20.00", callback_data="topup_amt_20.00", style="primary", icon_custom_emoji_id="5447579253723918909"),
        ],
        [
            IBtn(text="$30.00", callback_data="topup_amt_30.00", style="primary", icon_custom_emoji_id="5447579253723918909"),
            IBtn(text="$40.00", callback_data="topup_amt_40.00", style="primary", icon_custom_emoji_id="5447579253723918909"),
        ],
        [
            IBtn(text="$50.00", callback_data="topup_amt_50.00", style="primary", icon_custom_emoji_id="5447579253723918909"),
        ],
        [IBtn(text="Back", callback_data="back_to_start", style="danger", icon_custom_emoji_id="5447651546613449378")]
    ])
    try:
        await call.message.edit_text(text, reply_markup=kb)
    except Exception:
        try: await call.message.delete()
        except Exception: pass
        await call.message.answer(text, reply_markup=kb)


@dp.callback_query(F.data.startswith("topup_amt_"))
async def topup_choose_method_handler(call: CallbackQuery):
    try: await call.answer()
    except Exception: pass
    amt = float(call.data.replace("topup_amt_", ""))
    aba_status = get_setting('aba_pay_status', 'on')
    bakong_status = get_setting('bakong_pay_status', 'off')
    mkhqr_status = get_setting('manual_khqr_status', 'off')

    rows = []
    if aba_status == 'on':
        rows.append([IBtn(text=f"Pay with ABA (${amt:.2f})", callback_data=f"topup_aba_{amt:.2f}", style="primary", icon_custom_emoji_id="6314519407443845610", btn_key="abapay")])
    if get_setting('khqrpay_pay_status', 'off') == 'on':
        rows.append([IBtn(text=f"Pay With ABA KHQR • ${amt:.2f}", callback_data=f"topup_khqrpay_{amt:.2f}", style="primary", icon_custom_emoji_id="6314519407443845610", btn_key="khqrpay")])
    if get_setting('raksmeypay_pay_status', 'off') == 'on':
        rows.append([IBtn(text=f"Pay with ABA (${amt:.2f})", callback_data=f"topup_rp_{amt:.2f}", style="primary", icon_custom_emoji_id="6314519407443845610", btn_key="raksmeypay")])
    if bakong_status == 'on':
        rows.append([IBtn(text=f"Pay with Bakong (${amt:.2f})", callback_data=f"topup_bkg_{amt:.2f}", style="primary", icon_custom_emoji_id="6095690437165586962", btn_key="bakongpay")])
    if get_setting('truemoney_pay_status', 'off') == 'on':
        rows.append([IBtn(text=f"Pay with Truemony (${amt:.2f})", callback_data=f"topup_tm_{amt:.2f}", style="primary", icon_custom_emoji_id="6197485379738674441", btn_key="truemoneypay")])
    if mkhqr_status == 'on':
        rows.append([IBtn(text=f"Pay with KHQR (${amt:.2f})", callback_data=f"topup_mkhqr_{amt:.2f}", style="primary", icon_custom_emoji_id="5422814644093868925", btn_key="khqr")])
    if not rows:
        rows.append([IBtn(text=f"Pay with ABA (${amt:.2f})", callback_data=f"topup_aba_{amt:.2f}", style="primary", icon_custom_emoji_id="6314519407443845610", btn_key="abapay")])
    rows.append([IBtn(text="Back", callback_data="topup_menu", style="danger", icon_custom_emoji_id="5447651546613449378")])

    text = render_clean_text(
        f'<tg-emoji emoji-id="5447579253723918909">💵</tg-emoji> <b>Top Up Balance: ${amt:.2f}</b>\n\n'
        f'👉 សូមជ្រើសរើសវិធីសាស្ត្រទូទាត់ខាងក្រោម៖'
    )
    await call.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("topup_aba_"))
async def topup_aba_pay_handler(call: CallbackQuery, bot: Bot):
    try: await call.answer()
    except Exception: pass
    amt = float(call.data.replace("topup_aba_", ""))
    uid = call.from_user.id
    if has_active_pending_qr(uid):
        try: await call.answer("⏳ QR មានមួយហើយអ្នកបង្កើតនៅខាងលើមិញសូមអ្នកយក QR ខាងលើនឹងទៅផេរទៅ ទាល់តែ QR នឹងផុតកំណត់ ឬ ចុចបោះបង់វាទើបបងអាច បង្កើត QR ម្ដងទៀតបាន"[:195], show_alert=True)
        except Exception: pass
        return await call.message.answer("⏳ QR មានមួយហើយអ្នកបង្កើតនៅខាងលើមិញសូមអ្នកយក QR ខាងលើនឹងទៅផេរទៅ ទាល់តែ QR នឹងផុតកំណត់ ឬ ចុចបោះបង់វាទើបបងអាច បង្កើត QR ម្ដងទៀតបាន")

    try: loading_msg = await call.message.edit_text('<tg-emoji emoji-id="6316599954026535998">🏦</tg-emoji> <b>QR កំពុងបង្កើតពី API សូមរង់ចាំ...</b>')
    except Exception: loading_msg = await call.message.answer('<tg-emoji emoji-id="6316599954026535998">🏦</tg-emoji> <b>QR កំពុងបង្កើតពី API សូមរង់ចាំ...</b>')

    ref_id = f"topup_{uid}_{int(time.time())}"
    uname_arg = call.from_user.username or f"user_{uid}"
    res = await aba_generate_qr_async(amt, ref_id, username=uname_arg)
    if not res or (not res.get("payment_id") and not res.get("qr_string") and not res.get("qr_image")):
        try: await loading_msg.edit_text("⚠️ ប្រព័ន្ធ ABA PAY កំពុងរវល់ ឬមិនទាន់កំណត់ API Key & Merchant ID។ សូមព្យាយាមម្តងទៀត!")
        except Exception: pass
        return

    payment_id = res.get("payment_id") or res.get("transaction_id") or res.get("id")
    qr_image = res.get("qr_image") or res.get("card_image")
    pay_url = res.get("pay_url")
    qr_string = res.get("qr_string")

    photo_input = None
    if qr_string:
        try:
            m_name = extract_khqr_merchant_name(qr_string, res)
            img_bytes = create_aba_khqr_card(qr_string, amt, m_name)
            photo_input = BufferedInputFile(img_bytes, filename="topup_aba_khqr.png")
        except Exception as e:
            logger.error(f"create_aba_khqr_card topup failed: {e}")
    if not photo_input and qr_image:
        if str(qr_image).startswith("http"):
            try:
                async with aiohttp.ClientSession() as session:
                    async with session.get(str(qr_image).strip(), timeout=15) as qresp:
                        if qresp.status == 200:
                            photo_input = BufferedInputFile(await qresp.read(), filename="topup_aba.png")
            except Exception:
                photo_input = str(qr_image).strip()
        else:
            try:
                b64_str = qr_image.split(",")[1] if "," in qr_image else qr_image
                photo_input = BufferedInputFile(base64.b64decode(b64_str), filename="topup_aba.png")
            except Exception: pass

    aba_url = await resolve_aba_app_url(res, payment_id, qr_string)
    cap = (
        f"💵 <b>Top Up Balance (ABA Pay)</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━\n"
        f"💰 Amount: <b>${amt:.2f}</b>\n"
        f"🔖 Payment ID: <code>{payment_id}</code>\n"
        f"━━━━━━━━━━━━━━━━━━━━━\n"
        f"សូមស្កេន QR ដើម្បីបញ្ចូលទឹកប្រាក់ ប្រព័ន្ធនឹងបញ្ចូលជូនស្វ័យប្រវត្តិ!"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="បើក App ABA ទូរទាត់", url=aba_url, style="primary", icon_custom_emoji_id="6325675417491481533", btn_key="open_aba")],
        [IBtn(text="Cancel QR", callback_data=f"cancel_qr_{payment_id}", style="danger", icon_custom_emoji_id="6102914615107133393", btn_key="cancel_qr")]
    ])
    try: await loading_msg.delete()
    except Exception: pass
    if photo_input:
        sent_msg = await bot.send_photo(call.message.chat.id, photo=photo_input, caption=cap, reply_markup=kb)
    else:
        sent_msg = await bot.send_message(call.message.chat.id, cap, reply_markup=kb)

    execute_db(
        """INSERT OR REPLACE INTO pending_payments
           (payment_id, pay_type, user_id, chat_id, item_id, qty, msg_id, total, item_name, created_at, is_done)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)""",
        (str(payment_id), 'topup_aba', uid, call.message.chat.id, 0, 1, sent_msg.message_id, amt, f"Top Up ${amt:.2f}", time.time())
    )
    db_ctx, owner_ctx, clone_ctx = current_db_var.get(), current_owner_var.get(), is_clone_var.get()
    run_bg_task(poll_topup_aba_payment(uid, call.message.chat.id, payment_id, sent_msg.message_id, amt, bot, db_ctx, owner_ctx, clone_ctx))


async def _credit_topup_success(uid, chat_id, msg_id, amt, current_bot: Bot):
    execute_db('UPDATE users SET balance = COALESCE(balance, 0.0) + ? WHERE id=?', (amt, uid))
    new_bal_row = execute_db('SELECT COALESCE(balance, 0.0) FROM users WHERE id=?', (uid,), fetch=True)
    new_bal = float(new_bal_row[0]) if new_bal_row else amt
    if msg_id:
        try: await current_bot.delete_message(chat_id, msg_id)
        except Exception: pass
    await current_bot.send_message(
        chat_id,
        f"✅ <b>បញ្ចូលទឹកប្រាក់ជោគជ័យ!</b>\n💰 ចំនួនបញ្ចូល: <b>+${amt:.2f}</b>\n💳 សមតុល្យថ្មី: <b>${new_bal:.2f}</b>"
    )


async def poll_topup_aba_payment(uid, chat_id, payment_id, msg_id, amt, current_bot: Bot, db_ctx, owner_ctx, clone_ctx):
    current_db_var.set(db_ctx)
    current_owner_var.set(owner_ctx)
    is_clone_var.set(clone_ctx)
    timeout = time.time() + 180
    while time.time() < timeout:
        p_row = execute_db('SELECT is_done FROM pending_payments WHERE payment_id=?', (str(payment_id),), fetch=True)
        if p_row and p_row[0] != 0:
            return
        if await aba_check_paid_async(payment_id):
            execute_db('UPDATE pending_payments SET is_done=1 WHERE payment_id=?', (str(payment_id),))
            await aba_mark_credited_async(payment_id)
            await _credit_topup_success(uid, chat_id, msg_id, amt, current_bot)
            return
        await asyncio.sleep(5)


@dp.callback_query(F.data.startswith("vfy_topup_aba_"))
async def verify_topup_aba_handler(call: CallbackQuery, bot: Bot):
    payment_id = call.data.replace("vfy_topup_aba_", "")
    row = execute_db("SELECT user_id, chat_id, msg_id, total, is_done FROM pending_payments WHERE payment_id=?", (payment_id,), fetch=True)
    if not row:
        return await call.answer("❌ មិនមានទិន្នន័យ QR នេះទេ!", show_alert=True)
    uid, chat_id, msg_id, amt, is_done = row
    if is_done == 1:
        return await call.answer("✅ ទឹកប្រាក់ត្រូវបានបញ្ចូលរួចរាល់ហើយ!", show_alert=True)
    if await aba_check_paid_async(payment_id):
        execute_db("UPDATE pending_payments SET is_done=1 WHERE payment_id=?", (payment_id,))
        await aba_mark_credited_async(payment_id)
        await _credit_topup_success(uid, chat_id, msg_id, float(amt), bot)
        await call.answer("✅ បញ្ចូលទឹកប្រាក់ជោគជ័យ!", show_alert=True)
    else:
        await call.answer("❌ មិនទាន់ឃើញការបង់ប្រាក់ទេ! សូមស្កេនបង់ប្រាក់សិន។", show_alert=True)


@dp.callback_query(F.data.startswith("topup_bkg_"))
async def topup_bakong_pay_handler(call: CallbackQuery, bot: Bot):
    try: await call.answer()
    except Exception: pass
    amt = float(call.data.replace("topup_bkg_", ""))
    uid = call.from_user.id
    if has_active_pending_qr(uid):
        try: await call.answer("⏳ QR មានមួយហើយអ្នកបង្កើតនៅខាងលើមិញសូមអ្នកយក QR ខាងលើនឹងទៅផេរទៅ ទាល់តែ QR នឹងផុតកំណត់ ឬ ចុចបោះបង់វាទើបបងអាច បង្កើត QR ម្ដងទៀតបាន"[:195], show_alert=True)
        except Exception: pass
        return await call.message.answer("⏳ QR មានមួយហើយអ្នកបង្កើតនៅខាងលើមិញសូមអ្នកយក QR ខាងលើនឹងទៅផេរទៅ ទាល់តែ QR នឹងផុតកំណត់ ឬ ចុចបោះបង់វាទើបបងអាច បង្កើត QR ម្ដងទៀតបាន")
    ref_id = f"topup_bkg_{uid}_{int(time.time())}"
    res = await bakong_fetch_api_qr(amt, ref_id)
    if not res:
        return await call.message.answer("⚠️ មិនអាចទាញយក QR បាគងពី API បានទេ!")
    qr_string = res.get("qr_string")
    payment_id = res.get("transaction_id") or ref_id
    photo_input = None
    if qr_string:
        try:
            m_name = extract_khqr_merchant_name(qr_string, res)
            photo_input = BufferedInputFile(create_custom_bakong_khqr(qr_string, amt, merchant_name=m_name), filename="topup_bakong.png")
        except Exception:
            pass
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="Verify Payment", callback_data=f"vfy_topup_bkg_{payment_id}", style="success", icon_custom_emoji_id="5904704361182798355", btn_key="vfy_bkg")],
        [IBtn(text="Cancel QR / បោះបង់ QR", callback_data=f"cancel_qr_{payment_id}", style="danger", icon_custom_emoji_id="6176808917549453468", btn_key="cancel_qr")]
    ])
    cap = f"💵 <b>Top Up Balance (Bakong KHQR)</b>\n💰 Amount: <b>${amt:.2f}</b>\n🔖 Payment ID: <code>{payment_id}</code>"
    if photo_input:
        sent_msg = await bot.send_photo(call.message.chat.id, photo=photo_input, caption=cap, reply_markup=kb)
    else:
        sent_msg = await bot.send_message(call.message.chat.id, cap, reply_markup=kb)
    execute_db(
        """INSERT OR REPLACE INTO pending_payments
           (payment_id, pay_type, user_id, chat_id, item_id, qty, msg_id, total, item_name, created_at, is_done)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)""",
        (str(payment_id), 'topup_bkg', uid, call.message.chat.id, 0, 1, sent_msg.message_id, amt, f"Top Up ${amt:.2f}", time.time())
    )
    db_ctx, owner_ctx, clone_ctx = current_db_var.get(), current_owner_var.get(), is_clone_var.get()
    run_bg_task(poll_topup_bakong_payment(uid, call.message.chat.id, payment_id, sent_msg.message_id, amt, bot, db_ctx, owner_ctx, clone_ctx))


async def poll_topup_bakong_payment(uid, chat_id, payment_id, msg_id, amt, current_bot: Bot, db_ctx, owner_ctx, clone_ctx):
    current_db_var.set(db_ctx)
    current_owner_var.set(owner_ctx)
    is_clone_var.set(clone_ctx)
    timeout = time.time() + 600
    while time.time() < timeout:
        p_row = execute_db('SELECT is_done FROM pending_payments WHERE payment_id=?', (str(payment_id),), fetch=True)
        if p_row and p_row[0] != 0:
            return
        if await bakong_check_paid_async(payment_id):
            execute_db('UPDATE pending_payments SET is_done=1 WHERE payment_id=?', (str(payment_id),))
            await _credit_topup_success(uid, chat_id, msg_id, amt, current_bot)
            return
        await asyncio.sleep(5)


@dp.callback_query(F.data.startswith("vfy_topup_bkg_"))
async def verify_topup_bkg_handler(call: CallbackQuery, bot: Bot):
    payment_id = call.data.replace("vfy_topup_bkg_", "")
    row = execute_db("SELECT user_id, chat_id, msg_id, total, is_done FROM pending_payments WHERE payment_id=?", (payment_id,), fetch=True)
    if not row:
        return await call.answer("❌ មិនមានទិន្នន័យ QR នេះទេ!", show_alert=True)
    uid, chat_id, msg_id, amt, is_done = row
    if is_done == 1:
        return await call.answer("✅ ទឹកប្រាក់ត្រូវបានបញ្ចូលរួចរាល់ហើយ!", show_alert=True)
    if await bakong_check_paid_async(payment_id):
        execute_db("UPDATE pending_payments SET is_done=1 WHERE payment_id=?", (payment_id,))
        await _credit_topup_success(uid, chat_id, msg_id, float(amt), bot)
        await call.answer("✅ បញ្ចូលទឹកប្រាក់ជោគជ័យ!", show_alert=True)
    else:
        await call.answer("❌ មិនទាន់ឃើញការបង់ប្រាក់ទេ!", show_alert=True)


# ----------------- KHQRPAY.SITE ABA CHECKOUT & TOPUP FLOW -----------------


@dp.callback_query(F.data.startswith("topup_tm_"))
async def topup_truemoney_pay_handler(call: CallbackQuery, bot: Bot):
    try: await call.answer()
    except Exception: pass
    amt = float(call.data.replace("topup_tm_", ""))
    uid = call.from_user.id
    if has_active_pending_qr(uid):
        try: await call.answer("⏳ QR មានមួយហើយអ្នកបង្កើតនៅខាងលើមិញសូមអ្នកយក QR ខាងលើនឹងទៅផេរទៅ ទាល់តែ QR នឹងផុតកំណត់ ឬ ចុចបោះបង់វាទើបបងអាច បង្កើត QR ម្ដងទៀតបាន"[:195], show_alert=True)
        except Exception: pass
        return await call.message.answer("⏳ QR មានមួយហើយអ្នកបង្កើតនៅខាងលើមិញសូមអ្នកយក QR ខាងលើនឹងទៅផេរទៅ ទាល់តែ QR នឹងផុតកំណត់ ឬ ចុចបោះបង់វាទើបបងអាច បង្កើត QR ម្ដងទៀតបាន")
    acc_id = (get_setting('truemoney_account_id', '') or '').strip()
    if not acc_id:
        return await call.message.answer("⚠️ Admin មិនទាន់បានកំណត់ ID Account TrueMoney ទេ!")
    payment_id = f"TMT{int(time.time())}{uid % 1000:03d}"
    m_name = (get_setting('truemoney_qr_name', '') or 'TRUEMONEY STORE').strip()
    qr_string = generate_truemoney_khqr_string(acc_id, amt, merchant_name=m_name, bill_no=payment_id)
    md5_hash = hashlib.md5(qr_string.encode("utf-8")).hexdigest() if qr_string else ""
    photo_input = BufferedInputFile(create_truemoney_khqr_card(qr_string, amt, m_name), filename="topup_truemoney.png") if qr_string else None
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="Cancel QR", callback_data=f"cancel_qr_{payment_id}", style="danger", icon_custom_emoji_id="6102914615107133393", btn_key="cancel_qr")]
    ])
    cap = f"💵 <b>Top Up Balance (TrueMoney KHQR)</b>\n💰 Amount: <b>${amt:.2f}</b>\n🔖 Payment ID: <code>VBEN-{payment_id}</code>"
    if photo_input:
        sent_msg = await bot.send_photo(call.message.chat.id, photo=photo_input, caption=cap, reply_markup=kb)
    else:
        sent_msg = await bot.send_message(call.message.chat.id, cap, reply_markup=kb)
    execute_db(
        """INSERT OR REPLACE INTO pending_payments
           (payment_id, pay_type, user_id, chat_id, item_id, qty, msg_id, total, item_name, created_at, is_done, md5)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)""",
        (payment_id, 'topup_tm', uid, call.message.chat.id, 0, 1, sent_msg.message_id, amt, f"Top Up ${amt:.2f}", time.time(), md5_hash)
    )
    db_ctx, owner_ctx, clone_ctx = current_db_var.get(), current_owner_var.get(), is_clone_var.get()
    run_bg_task(poll_topup_truemoney_payment(uid, call.message.chat.id, payment_id, md5_hash, sent_msg.message_id, amt, bot, db_ctx, owner_ctx, clone_ctx))


async def poll_topup_truemoney_payment(uid, chat_id, payment_id, md5_hash, msg_id, amt, current_bot: Bot, db_ctx, owner_ctx, clone_ctx):
    current_db_var.set(db_ctx)
    current_owner_var.set(owner_ctx)
    is_clone_var.set(clone_ctx)
    timeout = time.time() + 600
    while time.time() < timeout:
        p_row = execute_db('SELECT is_done FROM pending_payments WHERE payment_id=?', (str(payment_id),), fetch=True)
        if p_row and p_row[0] != 0:
            return
        if await truemoney_check_paid_async(payment_id, md5_hash, amt):
            execute_db('UPDATE pending_payments SET is_done=1 WHERE payment_id=?', (str(payment_id),))
            await _credit_topup_success(uid, chat_id, msg_id, amt, current_bot)
            return
        await asyncio.sleep(5)


@dp.callback_query(F.data.startswith("topup_rp_"))
async def topup_raksmeypay_handler(call: CallbackQuery, bot: Bot):
    try: await call.answer()
    except Exception: pass
    amt = float(call.data.replace("topup_rp_", ""))
    uid = call.from_user.id
    if has_active_pending_qr(uid):
        try: await call.answer("⏳ QR មានមួយហើយអ្នកបង្កើតនៅខាងលើមិញសូមអ្នកយក QR ខាងលើនឹងទៅផេរទៅ ទាល់តែ QR នឹងផុតកំណត់ ឬ ចុចបោះបង់វាទើបបងអាច បង្កើត QR ម្ដងទៀតបាន"[:195], show_alert=True)
        except Exception: pass
        return await call.message.answer("⏳ QR មានមួយហើយអ្នកបង្កើតនៅខាងលើមិញសូមអ្នកយក QR ខាងលើនឹងទៅផេរទៅ ទាល់តែ QR នឹងផុតកំណត់ ឬ ចុចបោះបង់វាទើបបងអាច បង្កើត QR ម្ដងទៀតបាន")
    payment_id = f"RPT{int(time.time())}{uid % 1000:03d}"
    res = await raksmeypay_create_qr_async(payment_id, amt, remark=f"Top Up ${amt:.2f}")
    if not res.get("ok"):
        return await call.message.answer(f"⚠️ {escape_html(res.get('error') or 'មិនអាចបង្កើត QR RaksmeyPay បានទេ!')}")
    pay_url = res.get("pay_url")
    qr_string = res.get("qr_string")
    photo_input = None
    if qr_string:
        try:
            m_name = extract_khqr_merchant_name(qr_string, res)
            photo_input = BufferedInputFile(create_aba_khqr_card(qr_string, amt, m_name), filename="topup_raksmeypay.png")
        except Exception:
            pass
    elif pay_url:
        try:
            m_name = get_setting('aba_qr_name', 'ABA MERCHANT') or 'ABA MERCHANT'
            photo_input = BufferedInputFile(create_aba_khqr_card(pay_url, amt, m_name), filename="topup_raksmeypay.png")
        except Exception:
            pass
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="បើកទូរទាត់ ABA (RaksmeyPay)", url=pay_url, style="primary", icon_custom_emoji_id="6325675417491481533", btn_key="open_aba")],
        [IBtn(text="Verify Check Payment", callback_data=f"vfy_topup_rp_{payment_id}", style="success", icon_custom_emoji_id="5904704361182798355", btn_key="vfy_rp")],
        [IBtn(text="Cancel QR", callback_data=f"cancel_qr_{payment_id}", style="danger", icon_custom_emoji_id="6102914615107133393", btn_key="cancel_qr")]
    ])
    cap = f"💵 <b>Top Up Balance (ABA - RaksmeyPay)</b>\n💰 Amount: <b>${amt:.2f}</b>\n🔖 Payment ID: <code>VBEN-{payment_id}</code>"
    if photo_input:
        sent_msg = await bot.send_photo(call.message.chat.id, photo=photo_input, caption=cap, reply_markup=kb)
    else:
        sent_msg = await bot.send_message(call.message.chat.id, cap, reply_markup=kb)
    execute_db(
        """INSERT OR REPLACE INTO pending_payments
           (payment_id, pay_type, user_id, chat_id, item_id, qty, msg_id, total, item_name, created_at, is_done)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)""",
        (payment_id, 'topup_rp', uid, call.message.chat.id, 0, 1, sent_msg.message_id, amt, f"Top Up ${amt:.2f}", time.time())
    )
    db_ctx, owner_ctx, clone_ctx = current_db_var.get(), current_owner_var.get(), is_clone_var.get()
    run_bg_task(poll_topup_raksmeypay_payment(uid, call.message.chat.id, payment_id, sent_msg.message_id, amt, bot, db_ctx, owner_ctx, clone_ctx))


async def poll_topup_raksmeypay_payment(uid, chat_id, payment_id, msg_id, amt, current_bot: Bot, db_ctx, owner_ctx, clone_ctx):
    current_db_var.set(db_ctx)
    current_owner_var.set(owner_ctx)
    is_clone_var.set(clone_ctx)
    timeout = time.time() + 600
    while time.time() < timeout:
        p_row = execute_db('SELECT is_done FROM pending_payments WHERE payment_id=?', (str(payment_id),), fetch=True)
        if p_row and p_row[0] != 0:
            return
        v_res = await raksmeypay_verify_payment_async(payment_id, amt)
        if v_res.get("paid"):
            execute_db('UPDATE pending_payments SET is_done=1 WHERE payment_id=?', (str(payment_id),))
            await _credit_topup_success(uid, chat_id, msg_id, amt, current_bot)
            return
        await asyncio.sleep(5)


@dp.callback_query(F.data.startswith("vfy_topup_rp_"))
async def verify_topup_rp_handler(call: CallbackQuery, bot: Bot):
    payment_id = call.data.replace("vfy_topup_rp_", "")
    row = execute_db("SELECT user_id, chat_id, msg_id, total, is_done FROM pending_payments WHERE payment_id=?", (payment_id,), fetch=True)
    if not row:
        return await call.answer("❌ មិនមានទិន្នន័យ QR នេះទេ!", show_alert=True)
    uid, chat_id, msg_id, amt, is_done = row
    if is_done == 1:
        return await call.answer("✅ ទឹកប្រាក់ត្រូវបានបញ្ចូលរួចរាល់ហើយ!", show_alert=True)
    v_res = await raksmeypay_verify_payment_async(payment_id, float(amt))
    if v_res.get("paid"):
        execute_db("UPDATE pending_payments SET is_done=1 WHERE payment_id=?", (payment_id,))
        await _credit_topup_success(uid, chat_id, msg_id, float(amt), bot)
        await call.answer("✅ បញ្ចូលទឹកប្រាក់ជោគជ័យ!", show_alert=True)
    else:
        await call.answer(f"❌ មិនទាន់ឃើញការបង់ប្រាក់ទេ ({v_res.get('error') or v_res.get('status') or 'PENDING'})!", show_alert=True)


@dp.callback_query(F.data.startswith("khqrpay_"))
async def handle_khqrpay_aba(call: CallbackQuery, bot: Bot):
    try: await call.answer()
    except Exception: pass
    parts = call.data.split("_")
    item_id, qty = int(parts[1]), int(parts[2])
    uid = call.from_user.id
    if has_active_pending_qr(uid):
        try: await call.answer("⏳ QR មានមួយហើយអ្នកបង្កើតនៅខាងលើមិញសូមអ្នកយក QR ខាងលើនឹងទៅផេរទៅ ទាល់តែ QR នឹងផុតកំណត់ ឬ ចុចបោះបង់វាទើបបងអាច បង្កើត QR ម្ដងទៀតបាន"[:195], show_alert=True)
        except Exception: pass
        return await call.message.answer("⏳ QR មានមួយហើយអ្នកបង្កើតនៅខាងលើមិញសូមអ្នកយក QR ខាងលើនឹងទៅផេរទៅ ទាល់តែ QR នឹងផុតកំណត់ ឬ ចុចបោះបង់វាទើបបងអាច បង្កើត QR ម្ដងទៀតបាន")

    stock_qty = get_item_stock(item_id)
    if qty > stock_qty:
        return await call.message.answer(f"❌ ស្តុកមិនគ្រប់គ្រាន់ទេ! (មាន {stock_qty})")

    res_usr = execute_db('SELECT is_reseller, is_reseller_vip FROM users WHERE id=?', (uid,), fetch=True)
    is_res = res_usr[0] if (res_usr and res_usr[0]) else 0
    is_vip = res_usr[1] if (res_usr and len(res_usr) > 1 and res_usr[1]) else 0

    item = execute_db("SELECT items.name, items.price, items.reseller_price, categories.name, items.reseller_vip_price, categories.icon, items.icon FROM items JOIN categories ON items.cat_id = categories.id WHERE items.id=?", (item_id,), fetch=True)
    if not item:
        return await call.message.answer("❌ មិនមានទិន្នន័យទំនិញនេះទេ!")

    cat_name, item_name = item[3], item[0]
    cat_icon = item[5] if len(item) > 5 else None
    item_icon = item[6] if len(item) > 6 else None
    vip_p = item[4] if (len(item) > 4 and item[4] and item[4] > 0) else 0.0
    if is_vip and vip_p > 0: u_price = vip_p
    elif is_res: u_price = item[2]
    else: u_price = item[1]
    total = round(u_price * qty, 2)

    try: loading_msg = await call.message.edit_text('<tg-emoji emoji-id="5307905813451397794">⏳</tg-emoji> Creating a QR code, please wait.')
    except Exception: loading_msg = await call.message.answer('<tg-emoji emoji-id="5307905813451397794">⏳</tg-emoji> Creating a QR code, please wait.')

    res = await khqrpay_create_aba_async(total)
    if not res or not res.get("id"):
        api_key = (os.getenv('KHQRPAY_API_KEY', '') or get_setting('khqrpay_api_key', '') or '').strip()
        err_msg = (
            '<tg-emoji emoji-id="6100333528740801952">⚠️</tg-emoji> សូមកំណត់ API Key របស់ khqrpay.site នៅក្នុង Setting ជាមុនសិន!'
            if not api_key else
            '<tg-emoji emoji-id="6100333528740801952">⚠️</tg-emoji> មិនអាចបង្កើត QR ពី khqrpay.site បានទេ! សូមព្យាយាមម្តងទៀត។'
        )
        try: await loading_msg.edit_text(err_msg)
        except Exception: pass
        return

    payment_id = str(res.get("id"))
    qr_str = res.get("qr") or res.get("qr_string")
    aba_url = res.get("aba_deeplink") or res.get("checkout_url") or await resolve_aba_app_url(res, payment_id, qr_str)

    photo_input = None
    if qr_str:
        try:
            m_name = extract_khqr_merchant_name(qr_str, res)
            photo_input = BufferedInputFile(create_aba_khqr_card(qr_str, total, m_name), filename="khqrpay_aba.png")
        except Exception as e:
            logger.error(f"khqrpay QR image error: {e}")

    cap = build_aba_qr_caption(cat_name, cat_icon, item_name, item_icon, total, payment_id, 600)

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="បើក App ABA ទូរទាត់", url=aba_url, style="primary", icon_custom_emoji_id="6325675417491481533", btn_key="open_aba")],
        [IBtn(text="Cancel QR", callback_data=f"cancel_qr_{payment_id}", style="danger", icon_custom_emoji_id="6102914615107133393", btn_key="cancel_qr")]
    ])

    try: await loading_msg.delete()
    except Exception: pass

    if photo_input:
        sent_msg = await bot.send_photo(call.message.chat.id, photo=photo_input, caption=cap, reply_markup=kb)
    else:
        sent_msg = await bot.send_message(call.message.chat.id, cap, reply_markup=kb)

    execute_db(
        """INSERT OR REPLACE INTO pending_payments
           (payment_id, pay_type, user_id, chat_id, item_id, qty, msg_id, total, item_name, created_at, is_done)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)""",
        (payment_id, 'khqrpay', uid, call.message.chat.id, item_id, qty, sent_msg.message_id, total, item_name, time.time())
    )
    db_ctx, owner_ctx, clone_ctx = current_db_var.get(), current_owner_var.get(), is_clone_var.get()
    has_photo = bool(photo_input)
    run_bg_task(poll_khqrpay_payment(call, uid, call.message.chat.id, payment_id, item_id, qty, sent_msg.message_id, total, item_name, cat_name, cat_icon, item_icon, kb, has_photo, bot, db_ctx, owner_ctx, clone_ctx))


async def poll_khqrpay_payment(call, uid, chat_id, payment_id, item_id, qty, msg_id, total_paid, item_name, cat_name, cat_icon, item_icon, kb, has_photo, current_bot: Bot, db_ctx, owner_ctx, clone_ctx):
    current_db_var.set(db_ctx)
    current_owner_var.set(owner_ctx)
    is_clone_var.set(clone_ctx)
    timeout = time.time() + 600
    tick = 0
    while time.time() < timeout:
        p_row = execute_db('SELECT is_done FROM pending_payments WHERE payment_id=?', (str(payment_id),), fetch=True)
        if p_row and p_row[0] != 0:
            return
        if await khqrpay_check_paid_async(payment_id):
            execute_db('UPDATE pending_payments SET is_done=1 WHERE payment_id=?', (str(payment_id),))
            await deliver_item(call, uid, chat_id, item_id, qty, msg_id, total_paid, item_name, current_bot)
            return
        await asyncio.sleep(5)
        tick += 1
        if tick % 2 == 0 and msg_id:
            rem = max(0, int(timeout - time.time()))
            new_cap = build_aba_qr_caption(cat_name, cat_icon, item_name, item_icon, total_paid, payment_id, rem)
            try:
                if has_photo:
                    await current_bot.edit_message_caption(chat_id=chat_id, message_id=msg_id, caption=new_cap, reply_markup=kb)
                else:
                    await current_bot.edit_message_text(chat_id=chat_id, message_id=msg_id, text=new_cap, reply_markup=kb)
            except Exception:
                pass

    p_row = execute_db('SELECT is_done FROM pending_payments WHERE payment_id=?', (str(payment_id),), fetch=True)
    if p_row and p_row[0] == 0:
        execute_db('UPDATE pending_payments SET is_done=3 WHERE payment_id=?', (str(payment_id),))
        try:
            await current_bot.delete_message(chat_id, msg_id)
        except Exception:
            pass
        try:
            await current_bot.send_message(
                chat_id,
                f'<tg-emoji emoji-id="5348289410955754971">⏳</tg-emoji> <b>QR has expired for 10:00 minutes Payment ID.</b> <code>VBEN-{escape_html(str(payment_id))}</code>'
            )
        except Exception:
            pass


@dp.callback_query(F.data.startswith("vfy_khqrpay_"))
async def verify_khqrpay_handler(call: CallbackQuery, bot: Bot):
    payment_id = call.data.replace("vfy_khqrpay_", "")
    row = execute_db("SELECT user_id, chat_id, item_id, qty, msg_id, total, item_name, is_done FROM pending_payments WHERE payment_id=?", (payment_id,), fetch=True)
    if not row:
        return await call.answer("❌ មិនមានទិន្នន័យ QR នេះទេ ឬផុតកំណត់ហើយ!", show_alert=True)
    uid, chat_id, item_id, qty, msg_id, total, item_name, is_done = row
    if is_done == 1:
        return await call.answer("✅ ការទូទាត់ត្រូវបានផ្ទៀងផ្ទាត់ និងប្រគល់ទំនិញរួចរាល់ហើយ!", show_alert=True)
    if is_done == 2:
        return await call.answer("❌ QR នេះត្រូវបានបោះបង់រួចហើយ!", show_alert=True)
    if await khqrpay_check_paid_async(payment_id):
        execute_db("UPDATE pending_payments SET is_done=1 WHERE payment_id=?", (payment_id,))
        await deliver_item(call, uid, chat_id, item_id, qty, msg_id, total, item_name, bot)
        await call.answer("✅ ការទូទាត់ទទួលបានជោគជ័យ!", show_alert=True)
    else:
        await call.answer("❌ មិនទាន់ឃើញការបង់ប្រាក់ទេ! សូមស្កេនបង់ប្រាក់សិន។", show_alert=True)


@dp.callback_query(F.data.startswith("topup_khqrpay_"))
async def topup_khqrpay_handler(call: CallbackQuery, bot: Bot):
    try: await call.answer()
    except Exception: pass
    amt = float(call.data.replace("topup_khqrpay_", ""))
    uid = call.from_user.id
    if has_active_pending_qr(uid):
        try: await call.answer("⏳ QR មានមួយហើយអ្នកបង្កើតនៅខាងលើមិញសូមអ្នកយក QR ខាងលើនឹងទៅផេរទៅ ទាល់តែ QR នឹងផុតកំណត់ ឬ ចុចបោះបង់វាទើបបងអាច បង្កើត QR ម្ដងទៀតបាន"[:195], show_alert=True)
        except Exception: pass
        return await call.message.answer("⏳ QR មានមួយហើយអ្នកបង្កើតនៅខាងលើមិញសូមអ្នកយក QR ខាងលើនឹងទៅផេរទៅ ទាល់តែ QR នឹងផុតកំណត់ ឬ ចុចបោះបង់វាទើបបងអាច បង្កើត QR ម្ដងទៀតបាន")
    try: loading_msg = await call.message.edit_text('<tg-emoji emoji-id="5307905813451397794">⏳</tg-emoji> Creating a QR code, please wait.')
    except Exception: loading_msg = await call.message.answer('<tg-emoji emoji-id="5307905813451397794">⏳</tg-emoji> Creating a QR code, please wait.')
    res = await khqrpay_create_aba_async(amt)
    if not res or not res.get("id"):
        try: await loading_msg.edit_text("⚠️ មិនអាចបង្កើត QR ពី khqrpay.site បានទេ! សូមពិនិត្យ API Key។")
        except Exception: pass
        return
    payment_id = str(res.get("id"))
    qr_str = res.get("qr") or res.get("qr_string")
    aba_url = res.get("aba_deeplink") or res.get("checkout_url") or await resolve_aba_app_url(res, payment_id, qr_str)

    photo_input = None
    if qr_str:
        try:
            m_name = extract_khqr_merchant_name(qr_str, res)
            photo_input = BufferedInputFile(create_aba_khqr_card(qr_str, amt, m_name), filename="topup_khqrpay.png")
        except Exception as e:
            logger.error(f"khqrpay topup QR error: {e}")

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="បើក App ABA ទូរទាត់", url=aba_url, style="primary", icon_custom_emoji_id="6325675417491481533", btn_key="open_aba")],
        [IBtn(text="Cancel QR", callback_data=f"cancel_qr_{payment_id}", style="danger", icon_custom_emoji_id="6102914615107133393", btn_key="cancel_qr")]
    ])
    try: await loading_msg.delete()
    except Exception: pass
    cap = f"💵 <b>Top Up Balance (ABA - khqrpay.site)</b>\n💰 Amount: <b>${amt:.2f}</b>\n🔖 Payment ID: <code>{payment_id}</code>"
    if photo_input:
        sent_msg = await bot.send_photo(call.message.chat.id, photo=photo_input, caption=cap, reply_markup=kb)
    else:
        sent_msg = await bot.send_message(call.message.chat.id, cap, reply_markup=kb)

    execute_db(
        """INSERT OR REPLACE INTO pending_payments
           (payment_id, pay_type, user_id, chat_id, item_id, qty, msg_id, total, item_name, created_at, is_done)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)""",
        (payment_id, 'topup_khqrpay', uid, call.message.chat.id, 0, 1, sent_msg.message_id, amt, f"Top Up ${amt:.2f}", time.time())
    )
    db_ctx, owner_ctx, clone_ctx = current_db_var.get(), current_owner_var.get(), is_clone_var.get()
    run_bg_task(poll_topup_khqrpay_payment(uid, call.message.chat.id, payment_id, sent_msg.message_id, amt, bot, db_ctx, owner_ctx, clone_ctx))


async def poll_topup_khqrpay_payment(uid, chat_id, payment_id, msg_id, amt, current_bot: Bot, db_ctx, owner_ctx, clone_ctx):
    current_db_var.set(db_ctx)
    current_owner_var.set(owner_ctx)
    is_clone_var.set(clone_ctx)
    timeout = time.time() + 600
    while time.time() < timeout:
        p_row = execute_db('SELECT is_done FROM pending_payments WHERE payment_id=?', (str(payment_id),), fetch=True)
        if p_row and p_row[0] != 0:
            return
        if await khqrpay_check_paid_async(payment_id):
            execute_db('UPDATE pending_payments SET is_done=1 WHERE payment_id=?', (str(payment_id),))
            await _credit_topup_success(uid, chat_id, msg_id, amt, current_bot)
            return
        await asyncio.sleep(5)


@dp.callback_query(F.data.startswith("vfy_topup_khqrpay_"))
async def verify_topup_khqrpay_handler(call: CallbackQuery, bot: Bot):
    payment_id = call.data.replace("vfy_topup_khqrpay_", "")
    row = execute_db("SELECT user_id, chat_id, msg_id, total, is_done FROM pending_payments WHERE payment_id=?", (payment_id,), fetch=True)
    if not row:
        return await call.answer("❌ មិនមានទិន្នន័យ QR នេះទេ!", show_alert=True)
    uid, chat_id, msg_id, amt, is_done = row
    if is_done == 1:
        return await call.answer("✅ ទឹកប្រាក់ត្រូវបានបញ្ចូលរួចរាល់ហើយ!", show_alert=True)
    if await khqrpay_check_paid_async(payment_id):
        execute_db("UPDATE pending_payments SET is_done=1 WHERE payment_id=?", (payment_id,))
        await _credit_topup_success(uid, chat_id, msg_id, float(amt), bot)
        await call.answer("✅ បញ្ចូលទឹកប្រាក់ជោគជ័យ!", show_alert=True)
    else:
        await call.answer("❌ មិនទាន់ឃើញការបង់ប្រាក់ទេ!", show_alert=True)

# ----------------- MANUAL KHQR CHECKOUT FLOW -----------------


@dp.callback_query(F.data.startswith("mkhqr_"))
async def handle_manual_khqr(call: CallbackQuery, state: FSMContext, bot: Bot):
    parts = call.data.split("_")
    item_id, qty = int(parts[1]), int(parts[2])
    uid = call.from_user.id
    
    stock_qty = get_item_stock(item_id)
    if qty > stock_qty:
        return await call.answer(f"❌ ស្តុកមិនគ្រប់គ្រាន់ទេ! (មាន {stock_qty})", show_alert=True)
        
    res_usr = execute_db('SELECT is_reseller, is_reseller_vip FROM users WHERE id=?', (uid,), fetch=True)
    is_res = res_usr[0] if (res_usr and res_usr[0]) else 0
    is_vip = res_usr[1] if (res_usr and len(res_usr) > 1 and res_usr[1]) else 0
    item = execute_db('''SELECT items.name, items.price, items.reseller_price, categories.name, items.reseller_vip_price FROM items JOIN categories ON items.cat_id = categories.id WHERE items.id=?''', (item_id,), fetch=True)
        
    cat_name, item_name = item[3], item[0]
    vip_p = item[4] if (len(item) > 4 and item[4] and item[4] > 0) else 0.0
    if is_vip and vip_p > 0: u_price = vip_p
    elif is_res: u_price = item[2]
    else: u_price = item[1]
    total = u_price * qty
    
    manual_img = get_setting('manual_khqr_image')
    if not manual_img: return await call.answer("❌ Admin មិនទាន់បានកំណត់រូបភាព KHQR ទេ!", show_alert=True)
        
    cap = f"""<tg-emoji emoji-id="6235459831302460476">💰</tg-emoji> Amount Paid: <b>${total:.2f}</b>\n<tg-emoji emoji-id="5258049708525380488">🎮</tg-emoji> Game : <b>{cat_name}</b>\n<tg-emoji emoji-id="5431897022456145283">⏱</tg-emoji> Duration: <b>{item_name}</b>\n\n<tg-emoji emoji-id="5445195276291693508">✅</tg-emoji> សូមបងយក KHQR ផ្ទាល់ខ្លួនរបស់អេតមីនទៅផេរក្នុងធានាគារណាមួយដែលបងប្រើចុះ ។\n<tg-emoji emoji-id="6035162669948867129">📊</tg-emoji> បញ្ជាក់ពេលដែលបងផេររួចសូមថតវិក្កយប័ត្រផ្ញើចូលមកកាន់បតវិញផងដើម្បីអោយអេតមីនពិនិត្យមើលជូន"""
    try: await call.message.delete()
    except: pass
    
    kb = InlineKeyboardMarkup(inline_keyboard=[[IBtn(text="បោះបង់", callback_data="cancel_action", style="danger")]])
    await bot.send_photo(call.message.chat.id, manual_img, caption=cap, reply_markup=kb)
    await state.update_data(item_id=item_id, qty=qty, total=total, item_name=item_name)
    await state.set_state(UserWaitReceipt.receipt)
    await call.answer()


@dp.message(UserWaitReceipt.receipt, F.photo)
async def process_manual_receipt(msg: Message, state: FSMContext, bot: Bot):
    data = await state.get_data()
    item_id, qty, total, item_name = data['item_id'], data['qty'], data['total'], data['item_name']
    uid = msg.from_user.id
    
    await msg.answer("✅ បានបញ្ជូនវិក្កយប័ត្រទៅកាន់ Admin សូមរង់ចាំបន្តិចដើម្បី Admin ពិនិត្យបញ្ជាក់...")
    await state.clear()
    
    u_name, u_user = msg.from_user.first_name or "Unknown", f"@{msg.from_user.username}" if msg.from_user.username else "គ្មាន"
    cap = f"""🧾 <b>វិក្កយប័ត្រថ្មី (KHQR Manual)</b>\n- ID: <code>{uid}</code>\n- User: {u_name} ({u_user})\n- ទំនិញ: {item_name}\n- ចំនួន: {qty}\n- តម្លៃសរុប: ${total:.2f}"""
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="បព្ជាក់សំណើរ", callback_data=f"mqa_{uid}_{item_id}_{qty}_{total}", style="success", icon_custom_emoji_id="6102563003314479651")],
        [IBtn(text="បោះបង់សំណើរ", callback_data=f"mqr_{uid}", style="danger", icon_custom_emoji_id="6253758805755038090")]
    ])
    
    chan_id = get_setting('channel_id') or get_current_owner()
    await bot.send_photo(chan_id, msg.photo[-1].file_id, caption=cap, reply_markup=kb)


@dp.callback_query(F.data.startswith("mqa_"))
async def approve_manual_receipt(call: CallbackQuery, bot: Bot):
    parts = call.data.split("_")
    uid, item_id, qty, total = int(parts[1]), int(parts[2]), int(parts[3]), float(parts[4])
    await deliver_item(None, uid, uid, item_id, qty, None, total, "Manual Payment Item", bot)
    await call.message.edit_caption(caption=call.message.caption + "\n\n✅ <b>អេតមីនបានបញ្ជាក់សំណើរ និងផ្ញើទំនិញរួចរាល់!</b>", reply_markup=None)
    await call.answer("✅ បានបញ្ជាក់សំណើរ!", show_alert=True)


@dp.callback_query(F.data.startswith("mqr_"))
async def reject_manual_receipt(call: CallbackQuery, bot: Bot):
    uid = int(call.data.split("_")[1])
    try: await bot.send_message(uid, "❌ សំណើរបង់ប្រាក់របស់អ្នកត្រូវបានបដិសេធដោយ Admin! សូមទាក់ទង Admin សម្រាប់ព័ត៌មានបន្ថែម។")
    except: pass
    await call.message.edit_caption(caption=call.message.caption + "\n\n❌ <b>សំណើរត្រូវបានបោះបង់!</b>", reply_markup=None)
    await call.answer("❌ បានបោះបង់សំណើរ!", show_alert=True)

# ====================================================================================================
# [ ផ្នែក ADMIN PANEL SETTINGS (NEW SMART FEATURES) ]
# ====================================================================================================


@dp.callback_query(F.data == "adm_settings")
async def adm_settings_handler(call: CallbackQuery):
    try: await call.answer()
    except Exception: pass

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="User", callback_data="adm_users_list", style="primary", btn_key="adm_users_list")],
        [IBtn(text="Ban User", callback_data="adm_ban_list", style="danger", btn_key="adm_ban_list"), IBtn(text="Unban User", callback_data="adm_unban_list", style="success", btn_key="adm_unban_list")],
        [IBtn(text="Payment Giveway", callback_data="adm_payment_gateway", style="primary", icon_custom_emoji_id="6197497289682985804", btn_key="adm_payment_gateway")],
        [IBtn(text="Style Color", callback_data="adm_style_color", style="primary", icon_custom_emoji_id="5335054400513649848", btn_key="adm_style_color"),
         IBtn(text="Premium Emoji", callback_data="adm_prem_emoji_mgr", style="primary", icon_custom_emoji_id="6314076231243404806", btn_key="adm_prem_emoji_mgr")],
        [IBtn(text="Edit Contact Admin", callback_data="adm_edit_contact_url", style="primary", icon_custom_emoji_id="6154233835002271015", btn_key="adm_edit_contact_url")],
        [IBtn(text="Back", callback_data="back_admin", style="danger", icon_custom_emoji_id="6035130900075777681")]
    ])
    text = "<tg-emoji emoji-id=\"6151986639393531426\">⚙️</tg-emoji> សូមបងប្រើប្រាស់មុខងារក្នុង Setting នេះទៅដែលមានមុខងាឆ្លាតវ័យ\nចុចបូតុងខាងក្រោមដើម្បីប្រើវា៖"
    await call.message.edit_text(render_clean_text(text), reply_markup=kb)


@dp.callback_query(F.data == "adm_payment_gateway")
async def adm_payment_gateway_handler(call: CallbackQuery):
    try: await call.answer()
    except Exception: pass
    mkhqr_status = get_setting('manual_khqr_status', 'off')
    btn_khqr_toggle = IBtn(text="បិទKHQR", callback_data="toggle_mkhqr", style="danger") if mkhqr_status == 'on' else IBtn(text="បើកKHQR", callback_data="toggle_mkhqr", style="success")
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="Setting Payment ABA", callback_data="adm_aba_settings", style="primary", icon_custom_emoji_id="6316599954026535998", btn_key="adm_aba_settings")],
        [IBtn(text="Setting ABA (khqrpay.site)", callback_data="adm_khqrpay_settings", style="primary", icon_custom_emoji_id="6316599954026535998", btn_key="adm_khqrpay_settings")],
        [IBtn(text="Payment ABA Rakmaypay", callback_data="adm_raksmeypay_settings", style="primary", icon_custom_emoji_id="6316599954026535998", btn_key="adm_raksmeypay_settings")],
        [IBtn(text="Setting Payment Bakong", callback_data="adm_bakong_settings", style="primary", icon_custom_emoji_id="6095690437165586962", btn_key="adm_bakong_settings")],
        [IBtn(text="Payment Truemony", callback_data="adm_truemoney_settings", style="primary", icon_custom_emoji_id="6197485379738674441", btn_key="adm_truemoney_settings")],
        [IBtn(text="Setting Binance Pay", callback_data="adm_binance_settings", style="primary", icon_custom_emoji_id="5793944030861598035", btn_key="adm_binance_settings")],
        [IBtn(text="កំណត់ KHQR", callback_data="adm_set_mkhqr", style="primary"), btn_khqr_toggle],
        [IBtn(text="Back", callback_data="adm_settings", style="danger", icon_custom_emoji_id="6035130900075777681")]
    ])
    text = "<tg-emoji emoji-id=\"6197497289682985804\">💳</tg-emoji> <b>Payment Giveway Settings</b>\nសូមជ្រើសរើសប្រព័ន្ធទូទាត់ខាងក្រោម៖"
    await call.message.edit_text(render_clean_text(text), reply_markup=kb)


@dp.callback_query(F.data == "toggle_mkhqr")
async def toggle_mkhqr_handler(call: CallbackQuery):
    curr = get_setting('manual_khqr_status', 'off')
    execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('manual_khqr_status', 'off' if curr == 'on' else 'on'))
    await adm_payment_gateway_handler(call)


@dp.callback_query(F.data == "adm_set_mkhqr")
async def adm_set_mkhqr_handler(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("🖼 សូមផ្ញើរូបភាព KHQR ផ្ទាល់ខ្លួនរបស់ Admin មកទីនេះ៖", reply_markup=cancel_inline())
    await state.set_state(AdminManualQR.photo)
    await call.answer()


@dp.message(AdminManualQR.photo, F.photo)
async def save_manual_khqr(msg: Message, state: FSMContext):
    execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('manual_khqr_image', msg.photo[-1].file_id))
    await msg.answer("✅ បានកំណត់រូបភាព KHQR ផ្ទាល់ខ្លួនជោគជ័យ!", reply_markup=admin_back_inline("adm_payment_gateway"))
    await state.clear()


@dp.callback_query(F.data == "adm_users_list")
async def adm_users_list_handler(call: CallbackQuery):
    users = execute_db('SELECT id, first_name, username FROM users ORDER BY id DESC LIMIT 50', fetchall=True)
    count = execute_db('SELECT COUNT(*) FROM users', fetch=True)[0]
    text = f"👥អ្នកប្រើប្រាស់ចុងក្រោយ <b>{count} នាក់</b>\n\n"
    for u in users:
        uname = f"@{u[2]}" if u[2] else "គ្មាន"
        fname = u[1] or "Unknown"
        text += f"- <code>{u[0]}</code> | {fname} | {uname}\n"
    kb = InlineKeyboardMarkup(inline_keyboard=[[IBtn(text="Back", callback_data="adm_settings", style="danger", icon_custom_emoji_id="6035130900075777681")]])
    await call.message.edit_text(text, reply_markup=kb)
    await call.answer()

# --- KHQRPAY.SITE ABA SETTINGS ---


@dp.callback_query(F.data == "adm_khqrpay_settings")
async def adm_khqrpay_settings_handler(call: CallbackQuery):
    raw_key = (get_setting('khqrpay_api_key', '') or '').strip()
    key_disp = f"{raw_key[:6]}••••••••{raw_key[-4:]}" if len(raw_key) > 10 else ("••••••••" if raw_key else "មិនទាន់កំណត់")
    status = get_setting('khqrpay_pay_status', 'off')
    btn_toggle = IBtn(text="បិទ ABA (khqrpay)", callback_data="toggle_khqrpay", style="danger") if status == 'on' else IBtn(text="បើក ABA (khqrpay)", callback_data="toggle_khqrpay", style="success")

    text = f"""<tg-emoji emoji-id="6316599954026535998">🏦</tg-emoji> <b>Setting Payment ABA (khqrpay.site)</b>
━━━━━━━━━━━━━━━━━━━━━
🔑 <b>API Key :</b> <code>{key_disp}</code>
📊 <b>ស្ថានភាព :</b> <b>{"បើកដំណើរការ 🟢" if status == "on" else "បានបិទ 🔴"}</b>
⏱ <b>Check Payment :</b> <code>5 វិនាទី / ម្ដង</code>
━━━━━━━━━━━━━━━━━━━━━
👉 សូមបញ្ចូល API Key (<code>sk_...</code>) ពី khqrpay.site៖"""

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="ប្ដូរ API Key (khqrpay.site)", callback_data="adm_edit_khqrpay_api", style="primary")],
        [btn_toggle],
        [IBtn(text="Back", callback_data="adm_payment_gateway", style="danger", icon_custom_emoji_id="6035130900075777681")]
    ])
    await call.message.edit_text(text, reply_markup=kb)
    await call.answer()


@dp.callback_query(F.data == "toggle_khqrpay")
async def toggle_khqrpay_handler(call: CallbackQuery):
    curr = get_setting('khqrpay_pay_status', 'off')
    execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('khqrpay_pay_status', 'off' if curr == 'on' else 'on'))
    await adm_khqrpay_settings_handler(call)


@dp.callback_query(F.data == "adm_edit_khqrpay_api")
async def adm_edit_khqrpay_api_prompt(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("🔑 <b>សូមបញ្ចូល API Key (sk_...) របស់ khqrpay.site៖</b>", reply_markup=cancel_inline())
    await state.set_state(AdminKhqrPay.api_key)
    await call.answer()


@dp.message(AdminKhqrPay.api_key)
async def save_khqrpay_api_handler(msg: Message, state: FSMContext):
    key = (msg.text or "").strip()
    execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('khqrpay_api_key', key))
    await msg.answer("✅ បានកំណត់ API Key (khqrpay.site) ជោគជ័យ!", reply_markup=admin_back_inline("adm_khqrpay_settings"))
    await state.clear()

# --- BINANCE SETTINGS HANDLERS ---


@dp.callback_query(F.data == "adm_binance_settings")
async def adm_binance_settings_handler(call: CallbackQuery):
    try: await call.answer()
    except Exception: pass
    raw_binance_id = get_setting('binance_pay_id', 'មិនទាន់កំណត់') or 'មិនទាន់កំណត់'
    binance_status = get_setting('binance_pay_status', 'off')
    btn_binance_toggle = IBtn(text="បិទ Binance Pay", callback_data="toggle_binancepay", style="danger") if binance_status == 'on' else IBtn(text="បើក Binance Pay", callback_data="toggle_binancepay", style="success")
    
    if raw_binance_id and raw_binance_id != 'មិនទាន់កំណត់':
        binance_disp = f"{raw_binance_id[:3]}••••{raw_binance_id[-2:]}" if len(raw_binance_id) > 5 else raw_binance_id
    else:
        binance_disp = "មិនទាន់កំណត់"

    status_tag = "បើកដំណើរការ 🟢" if binance_status == 'on' else "បានបិទ 🔴"
    text = f"""<tg-emoji emoji-id="5793944030861598035">💳</tg-emoji> <b>Setting Binance Pay</b>
————————————————————-
🏷 <b>Binance Pay ID បច្ចុប្បន្ន៖</b> <code>{binance_disp}</code>
📊 <b>ស្ថានភាព (Status)៖</b> <b>{status_tag}</b>
—————————————————————
👉 សូមចុចបូតុងខាងក្រោមដើម្បីកំណត់ Binance Pay ID ឬ បើក/បិទ ការទូទាត់តាម Binance Pay"""
    
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="កំណត់ Binance Pay ID", callback_data="adm_edit_binance_id", style="primary", icon_custom_emoji_id="5793944030861598035")],
        [btn_binance_toggle],
        [IBtn(text="Back", callback_data="adm_payment_gateway", style="danger", icon_custom_emoji_id="6035130900075777681")]
    ])
    await call.message.edit_text(text, reply_markup=kb)


@dp.callback_query(F.data == "toggle_binancepay")
async def toggle_binancepay_handler(call: CallbackQuery):
    curr = get_setting('binance_pay_status', 'off')
    execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('binance_pay_status', 'off' if curr == 'on' else 'on'))
    await adm_binance_settings_handler(call)


@dp.callback_query(F.data == "adm_edit_binance_id")
async def adm_edit_binance_id_prompt(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("✏️ សូមបញ្ចូល Binance Pay ID (Pay ID / UID) ថ្មីរបស់អ្នក ៖", reply_markup=cancel_inline())
    await state.set_state(AdminBinance.binance_id)
    await call.answer()


@dp.message(AdminBinance.binance_id)
async def save_binance_id_handler(msg: Message, state: FSMContext):
    bid = msg.text.strip()
    execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('binance_pay_id', bid))
    await msg.answer(f"✅ បានផ្លាស់ប្តូរ Binance Pay ID ទៅជា: <code>{bid}</code> ជោគជ័យ!", reply_markup=admin_back_inline("adm_binance_settings"))
    await state.clear()

# --- ABA SETTINGS SYSTEM ---


@dp.callback_query(F.data == "adm_aba_settings")
async def adm_aba_settings_handler(call: CallbackQuery):
    raw_api_key = get_setting('aba_api_key', 'មិនទាន់កំណត់') or 'មិនទាន់កំណត់'
    qr_name = get_setting('aba_qr_name', 'ITACHI BOT 24 H') or 'ITACHI BOT 24 H'
    
    aba_status = get_setting('aba_pay_status', 'on')
    btn_aba_toggle = IBtn(text="បិទABA PAY", callback_data="toggle_abapay", style="danger") if aba_status == 'on' else IBtn(text="បើកABA PAY", callback_data="toggle_abapay", style="success")
        
    merchant_id = get_setting('aba_merchant_id', 'មិនទាន់កំណត់') or 'មិនទាន់កំណត់'
    
    # Hide/mask sensitive API key and merchant ID
    if raw_api_key and raw_api_key != 'មិនទាន់កំណត់':
        api_key_disp = f"{raw_api_key[:4]}••••••••{raw_api_key[-4:]}" if len(raw_api_key) > 8 else "••••••••"
    else:
        api_key_disp = "មិនទាន់កំណត់"
        
    if merchant_id and merchant_id != 'មិនទាន់កំណត់':
        merchant_disp = f"{merchant_id[:3]}••••{merchant_id[-2:]}" if len(merchant_id) > 5 else merchant_id
    else:
        merchant_disp = "មិនទាន់កំណត់"

    text = f"""<tg-emoji emoji-id="6316599954026535998">🏦</tg-emoji> <b>Setting Payment ABA</b>
————————————————————-
<tg-emoji emoji-id="6230825600244784296">🔑</tg-emoji> <b>API key បច្ចុកប្បន្ន៖</b> <code>{api_key_disp}</code>
<tg-emoji emoji-id="6231134485702779241">🏷</tg-emoji> <b>ID Merchants បច្ចុកប្បន្ន៖</b> <code>{merchant_disp}</code>
—————————————————————
👉 សូមចុចបូតុងខាងក្រោមដើម្បីប្ដូរ API ឬ ប្ដូរ ID Merchans បាន"""
    
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="ប្ដូរ API Key", callback_data="adm_edit_aba_api", style="primary")],
        [IBtn(text="ប្ដូរ ID Merchan", callback_data="adm_edit_aba_merch", style="primary", icon_custom_emoji_id="6231134485702779241")],
        [btn_aba_toggle],
        [IBtn(text="Back", callback_data="adm_payment_gateway", style="danger", icon_custom_emoji_id="6035130900075777681")]
    ])
    await call.message.edit_text(text, reply_markup=kb)
    await call.answer()


@dp.callback_query(F.data == "toggle_abapay")
async def toggle_abapay_handler(call: CallbackQuery):
    curr = get_setting('aba_pay_status', 'on')
    execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('aba_pay_status', 'off' if curr == 'on' else 'on'))
    await adm_aba_settings_handler(call)


@dp.callback_query(F.data == "adm_edit_aba_api")
async def adm_edit_aba_api(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("បញ្ចូល API Key ថ្មីរបស់អ្នក:", reply_markup=cancel_inline())
    await state.set_state(AdminABA.api_key)
    await call.answer()


@dp.message(AdminABA.api_key)
async def save_aba_api(msg: Message, state: FSMContext):
    execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('aba_api_key', msg.text.strip()))
    await msg.answer("✅ បានផ្លាស់ប្តូរ API Key ជោគជ័យ!")
    await state.clear()


@dp.callback_query(F.data == "adm_edit_aba_merch")
async def adm_edit_aba_merch(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("បញ្ចូល ID Merchants ថ្មីរបស់អ្នក:", reply_markup=cancel_inline())
    await state.set_state(AdminABA.merchant_id)
    await call.answer()


@dp.message(AdminABA.merchant_id)
async def save_aba_merch(msg: Message, state: FSMContext):
    execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('aba_merchant_id', msg.text.strip()))
    await msg.answer("✅ បានផ្លាស់ប្តូរ ID Merchants ជោគជ័យ!")
    await state.clear()

# --- BAKONG SETTINGS SYSTEM (NEW) ---


@dp.callback_query(F.data == "adm_edit_aba_qr_name")
async def adm_edit_aba_qr_name_handler(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("✏️ សូមបញ្ចូល ឈ្មោះ QR ថ្មីរបស់អ្នក (ឧទាហរណ៍: ITACHI BOT 24 H ឬ ANGKOR SERVICES):", reply_markup=cancel_inline())
    await state.set_state(AdminABA.qr_name)
    await call.answer()


@dp.message(AdminABA.qr_name)
async def save_aba_qr_name_handler(msg: Message, state: FSMContext):
    name = msg.text.strip()
    execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('aba_qr_name', name))
    await msg.answer(f"✅ បានផ្លាស់ប្តូរឈ្មោះ QR ទៅជា: <b>{name}</b> ជោគជ័យ!")
    await state.clear()


@dp.callback_query(F.data == "adm_bakong_settings")
async def adm_bakong_settings_handler(call: CallbackQuery):
    token = _get_bakong_api_key()
    account = (get_setting('bakong_account', '') or get_setting('bakong_username_id', '') or os.getenv('BAKONG_ACCOUNT', '') or '').strip()

    if token and token != 'មិនទាន់កំណត់':
        token_disp = f"{token[:6]}••••••••{token[-4:]}" if len(token) > 10 else "••••••••"
    else:
        token_disp = "មិនទាន់កំណត់"

    if account and account != 'មិនទាន់កំណត់':
        account_disp = f"{account[:4]}••••{account[-3:]}" if len(account) > 7 else account
    else:
        account_disp = "មិនទាន់កំណត់"

    bakong_status = get_setting('bakong_pay_status', 'off')
    btn_bakong_toggle = IBtn(text="បិទ បាគង", callback_data="toggle_bakongpay", style="danger") if bakong_status == 'on' else IBtn(text="បើក បាគង", callback_data="toggle_bakongpay", style="success")

    text = f"""<tg-emoji emoji-id="6095690437165586962">🏦</tg-emoji> <b>Setting Bakong (khqrpay.site KHQR)</b>
━━━━━━━━━━━━━━━━━━━━━
🏷 <b>ID Bakong :</b> <code>{account_disp}</code>
🔑 <b>API Key :</b> <code>{token_disp}</code>
⏱ <b>Check Payment :</b> <code>5 វិនាទី / ម្ដង</code>
━━━━━━━━━━━━━━━━━━━━━
👉 សូមចុចបូតុងខាងក្រោមដើម្បីប្ដូរ API ឬ ID Bakong៖"""

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="ប្ដូរ API", callback_data="adm_edit_bakong_token", style="primary")],
        [IBtn(text="ប្ដូរ ID Bakong", callback_data="adm_edit_bakong_user", style="primary")],
        [btn_bakong_toggle],
        [IBtn(text="Back", callback_data="adm_payment_gateway", style="danger", icon_custom_emoji_id="6035130900075777681")]
    ])
    await call.message.edit_text(text, reply_markup=kb, disable_web_page_preview=True)
    await call.answer()


@dp.callback_query(F.data == "toggle_bakongpay")
async def toggle_bakongpay_handler(call: CallbackQuery):
    curr = get_setting('bakong_pay_status', 'off')
    execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('bakong_pay_status', 'off' if curr == 'on' else 'on'))
    await adm_bakong_settings_handler(call)


@dp.callback_query(F.data == "adm_edit_bakong_user")
async def adm_edit_bakong_user(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("🏷️ <b>បញ្ចូល Bakong Account ID របស់អ្នក</b> (ឧទាហរណ៍: <code>user@bakong</code> ឬ <code>phone@abaa</code>) ៖", reply_markup=cancel_inline())
    await state.set_state(AdminBakong.username_id)
    await call.answer()


@dp.message(AdminBakong.username_id)
async def save_bakong_user(msg: Message, state: FSMContext):
    acc = msg.text.strip()
    execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('bakong_account', acc))
    execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('bakong_username_id', acc))
    await msg.answer(f"✅ បានកំណត់ Bakong Account ID: <b>{acc}</b> ជោគជ័យ!", reply_markup=admin_back_inline("adm_bakong_settings"))
    await state.clear()


@dp.callback_query(F.data.in_(["adm_edit_bakong_token", "adm_edit_bakong_api"]))
async def adm_edit_bakong_token(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("🔑 <b>បញ្ចូល Bakong Developer Token ថ្មីរបស់អ្នក៖</b>", reply_markup=cancel_inline())
    await state.set_state(AdminBakong.api_key)
    await call.answer()


@dp.message(AdminBakong.api_key)
async def save_bakong_token(msg: Message, state: FSMContext):
    token = msg.text.strip()
    execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('bakong_token', token))
    execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('bakong_api_key', token))
    await msg.answer("✅ បានផ្លាស់ប្តូរ Bakong Token ជោគជ័យ!", reply_markup=admin_back_inline("adm_bakong_settings"))
    await state.clear()


# --- TRUEMONEY SETTINGS SYSTEM ---


@dp.callback_query(F.data == "adm_truemoney_settings")
async def adm_truemoney_settings_handler(call: CallbackQuery):
    try: await call.answer()
    except Exception: pass
    account = (get_setting('truemoney_account_id', '') or '').strip()
    qr_name = (get_setting('truemoney_qr_name', '') or 'TRUEMONEY STORE').strip()
    tm_status = get_setting('truemoney_pay_status', 'off')

    account_disp = f"{account[:4]}••••{account[-3:]}" if len(account) > 7 else (account if account else "មិនទាន់កំណត់")
    btn_tm_toggle = (
        IBtn(text="បិទ KHQR Truemony", callback_data="toggle_truemoneypay", style="danger")
        if tm_status == 'on' else
        IBtn(text="បើក KHQR Truemony", callback_data="toggle_truemoneypay", style="success")
    )

    text = f"""<tg-emoji emoji-id="6197485379738674441">🏦</tg-emoji> <b>Setting Payment Truemony (KHQR)</b>
━━━━━━━━━━━━━━━━━━━━━
🏷 <b>ID Account :</b> <code>{escape_html(account_disp)}</code>
📝 <b>ឈ្មោះ QR :</b> <code>{escape_html(qr_name)}</code>
📊 <b>ស្ថានភាព :</b> <b>{"បើកដំណើរការ 🟢" if tm_status == "on" else "បានបិទ 🔴"}</b>
⏱ <b>Auto Check :</b> <code>5 វិនាទី / ម្ដង</code>
━━━━━━━━━━━━━━━━━━━━━
👉 សូមចុចបូតុងខាងក្រោមដើម្បី ប្ដូរ ID Account, Edit Name QR ឬ បើក/បិទ KHQR Truemony៖"""

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="ប្ដូរ ID Account", callback_data="adm_edit_truemoney_account", style="primary", icon_custom_emoji_id="6197485379738674441")],
        [IBtn(text="✏️ Edit Name QR", callback_data="adm_edit_truemoney_qr_name", style="primary")],
        [btn_tm_toggle],
        [IBtn(text="Back", callback_data="adm_payment_gateway", style="danger", icon_custom_emoji_id="6035130900075777681")]
    ])
    await call.message.edit_text(render_clean_text(text), reply_markup=kb)


@dp.callback_query(F.data == "toggle_truemoneypay")
async def toggle_truemoneypay_handler(call: CallbackQuery):
    curr = get_setting('truemoney_pay_status', 'off')
    execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('truemoney_pay_status', 'off' if curr == 'on' else 'on'))
    await adm_truemoney_settings_handler(call)


@dp.callback_query(F.data == "adm_edit_truemoney_account")
async def adm_edit_truemoney_account_prompt(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text(
        "🏷️ <b>សូមបញ្ចូល ID Account TrueMoney របស់អ្នក</b>\n<i>(ឧទាហរណ៍: <code>012345678@trmc</code> ឬ <code>012345678</code>)</i> ៖",
        reply_markup=cancel_inline()
    )
    await state.set_state(AdminTruemoney.account_id)
    await call.answer()


@dp.message(AdminTruemoney.account_id)
async def save_truemoney_account(msg: Message, state: FSMContext):
    raw_acc = (msg.text or "").strip()
    if not raw_acc:
        return await msg.answer("❌ សូមបញ្ចូល ID Account ត្រឹមត្រូវ!", reply_markup=cancel_inline())
    acc = normalize_truemoney_account(raw_acc)
    execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('truemoney_account_id', acc))
    await msg.answer(f"✅ បានកំណត់ ID Account TrueMoney: <code>{escape_html(acc)}</code> ជោគជ័យ!", reply_markup=admin_back_inline("adm_truemoney_settings"))
    await state.clear()


@dp.callback_query(F.data == "adm_edit_truemoney_qr_name")
async def adm_edit_truemoney_qr_name_prompt(call: CallbackQuery, state: FSMContext):
    curr_name = (get_setting('truemoney_qr_name', '') or 'TRUEMONEY STORE').strip()
    await call.message.edit_text(
        f"✏️ <b>សូមបញ្ចូលឈ្មោះ QR TrueMoney ថ្មីរបស់អ្នក</b>\n(បច្ចុប្បន្ន: <code>{escape_html(curr_name)}</code>) ៖",
        reply_markup=cancel_inline()
    )
    await state.set_state(AdminTruemoney.qr_name)
    await call.answer()


@dp.message(AdminTruemoney.qr_name)
async def save_truemoney_qr_name(msg: Message, state: FSMContext):
    name = (msg.text or "").strip()[:25]
    if not name:
        return await msg.answer("❌ សូមបញ្ចូលឈ្មោះ QR ត្រឹមត្រូវ!", reply_markup=cancel_inline())
    execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('truemoney_qr_name', name))
    await msg.answer(f"✅ បានផ្លាស់ប្តូរឈ្មោះ QR TrueMoney ទៅជា: <b>{escape_html(name)}</b> ជោគជ័យ!", reply_markup=admin_back_inline("adm_truemoney_settings"))
    await state.clear()


# --- RAKSMEYPAY ABA SETTINGS SYSTEM ---


@dp.callback_query(F.data == "adm_raksmeypay_settings")
async def adm_raksmeypay_settings_handler(call: CallbackQuery):
    try: await call.answer()
    except Exception: pass
    pid = (get_setting('raksmeypay_profile_id', '') or '').strip()
    pkey = (get_setting('raksmeypay_profile_key', '') or '').strip()
    api_tok = (get_setting('raksmeypay_api_token', '') or '').strip()
    wkey = (get_setting('raksmeypay_webhook_key', '') or '').strip()
    rp_status = get_setting('raksmeypay_pay_status', 'off')

    pid_disp = f"{pid[:6]}••••{pid[-4:]}" if len(pid) > 10 else (pid if pid else "មិនទាន់កំណត់")
    pkey_disp = f"{pkey[:6]}••••••••{pkey[-4:]}" if len(pkey) > 10 else ("••••••••" if pkey else "មិនទាន់កំណត់")
    tok_disp = f"{api_tok[:6]}••••{api_tok[-4:]}" if len(api_tok) > 10 else ("••••••••" if api_tok else "មិនទាន់កំណត់")
    wkey_disp = f"{wkey[:4]}••••{wkey[-4:]}" if len(wkey) > 8 else ("••••••••" if wkey else "មិនទាន់កំណត់")

    btn_toggle = (
        IBtn(text="បិទ ABA Rakmaypay", callback_data="toggle_raksmeypay", style="danger")
        if rp_status == 'on' else
        IBtn(text="បើក ABA Rakmaypay", callback_data="toggle_raksmeypay", style="success")
    )

    text = f"""<tg-emoji emoji-id="6316599954026535998">🏦</tg-emoji> <b>Setting Payment ABA Rakmaypay</b>
━━━━━━━━━━━━━━━━━━━━━
🆔 <b>Profile ID :</b> <code>{escape_html(pid_disp)}</code>
🔑 <b>Profile Key :</b> <code>{escape_html(pkey_disp)}</code>
🪙 <b>API Token (v1) :</b> <code>{escape_html(tok_disp)}</code>
🔗 <b>Webhook Key :</b> <code>{escape_html(wkey_disp)}</code>
📊 <b>ស្ថានភាព :</b> <b>{"បើកដំណើរការ 🟢" if rp_status == "on" else "បានបិទ 🔴"}</b>
⏱ <b>Verify Check :</b> <code>5 វិនាទី / ម្ដង</code>
━━━━━━━━━━━━━━━━━━━━━
👉 សូមចុចបូតុងខាងក្រោមដើម្បីកំណត់ Profile ID, Profile Key ឬ API Token៖"""

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="ប្ដូរ Profile ID", callback_data="adm_edit_rp_profile_id", style="primary"),
         IBtn(text="ប្ដូរ Profile Key", callback_data="adm_edit_rp_profile_key", style="primary")],
        [IBtn(text="ប្ដូរ API Token", callback_data="adm_edit_rp_api_token", style="primary"),
         IBtn(text="ប្ដូរ Webhook Key", callback_data="adm_edit_rp_webhook_key", style="primary")],
        [IBtn(text="Check API Profiles", callback_data="adm_check_rp_profiles", style="primary")],
        [btn_toggle],
        [IBtn(text="Back", callback_data="adm_payment_gateway", style="danger", icon_custom_emoji_id="6035130900075777681")]
    ])
    await call.message.edit_text(render_clean_text(text), reply_markup=kb)


@dp.callback_query(F.data == "toggle_raksmeypay")
async def toggle_raksmeypay_handler(call: CallbackQuery):
    curr = get_setting('raksmeypay_pay_status', 'off')
    execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('raksmeypay_pay_status', 'off' if curr == 'on' else 'on'))
    await adm_raksmeypay_settings_handler(call)


@dp.callback_query(F.data == "adm_edit_rp_profile_id")
async def adm_edit_rp_profile_id_prompt(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("🆔 <b>សូមបញ្ចូល Profile ID ពី raksmeypay.com៖</b>", reply_markup=cancel_inline())
    await state.set_state(AdminRaksmeypay.profile_id)
    await call.answer()


@dp.message(AdminRaksmeypay.profile_id)
async def save_rp_profile_id(msg: Message, state: FSMContext):
    val = (msg.text or "").strip()
    execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('raksmeypay_profile_id', val))
    await msg.answer("✅ បានកំណត់ Profile ID ជោគជ័យ!", reply_markup=admin_back_inline("adm_raksmeypay_settings"))
    await state.clear()


@dp.callback_query(F.data == "adm_edit_rp_profile_key")
async def adm_edit_rp_profile_key_prompt(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("🔑 <b>សូមបញ្ចូល Profile Key ពី raksmeypay.com៖</b>", reply_markup=cancel_inline())
    await state.set_state(AdminRaksmeypay.profile_key)
    await call.answer()


@dp.message(AdminRaksmeypay.profile_key)
async def save_rp_profile_key(msg: Message, state: FSMContext):
    val = (msg.text or "").strip()
    execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('raksmeypay_profile_key', val))
    await msg.answer("✅ បានកំណត់ Profile Key ជោគជ័យ!", reply_markup=admin_back_inline("adm_raksmeypay_settings"))
    await state.clear()


@dp.callback_query(F.data == "adm_edit_rp_api_token")
async def adm_edit_rp_api_token_prompt(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("🪙 <b>សូមបញ្ចូល API Token (rpt_...) ពី raksmeypay.com៖</b>", reply_markup=cancel_inline())
    await state.set_state(AdminRaksmeypay.api_token)
    await call.answer()


@dp.message(AdminRaksmeypay.api_token)
async def save_rp_api_token(msg: Message, state: FSMContext):
    val = (msg.text or "").strip()
    execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('raksmeypay_api_token', val))
    await msg.answer("✅ បានកំណត់ API Token ជោគជ័យ!", reply_markup=admin_back_inline("adm_raksmeypay_settings"))
    await state.clear()


@dp.callback_query(F.data == "adm_edit_rp_webhook_key")
async def adm_edit_rp_webhook_key_prompt(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("🔗 <b>សូមបញ្ចូល Webhook API Key (X-Api-Key)៖</b>", reply_markup=cancel_inline())
    await state.set_state(AdminRaksmeypay.webhook_key)
    await call.answer()


@dp.message(AdminRaksmeypay.webhook_key)
async def save_rp_webhook_key(msg: Message, state: FSMContext):
    val = (msg.text or "").strip()
    execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('raksmeypay_webhook_key', val))
    await msg.answer("✅ បានកំណត់ Webhook API Key ជោគជ័យ!", reply_markup=admin_back_inline("adm_raksmeypay_settings"))
    await state.clear()


@dp.callback_query(F.data == "adm_check_rp_profiles")
async def adm_check_rp_profiles_handler(call: CallbackQuery):
    res = await raksmeypay_fetch_profiles_async()
    if res.get("success") and isinstance(res.get("data"), list):
        lines = [f"• <b>{escape_html(str(p.get('company')))}</b> | <code>{escape_html(str(p.get('profile_id')))}</code> ({p.get('currency')}, active={p.get('active')})" for p in res["data"]]
        msg_txt = "✅ <b>RaksmeyPay Profiles:</b>\n" + ("\n".join(lines) if lines else "គ្មាន Profile")
        await call.message.answer(msg_txt)
        await call.answer("✅ ទាញយក Profiles ជោគជ័យ!")
    else:
        err = res.get("message") or res.get("code") or "Error"
        await call.answer(f"❌ {err}"[:190], show_alert=True)


# ====================================================================================================
# [ 📞 EDIT CONTACT ADMIN (ADMIN SETTINGS) ]
# ====================================================================================================


@dp.callback_query(F.data == "adm_edit_contact_url")
async def adm_edit_contact_url_prompt(call: CallbackQuery, state: FSMContext):
    curr = get_setting('contact_admin_url', 'https://t.me/Vbenstore168')
    await call.message.edit_text(
        f"✏️ <b>សូមវាយបញ្ចូល Username ឬ Link Telegram ឬ User ID សម្រាប់ Contact Admin៖</b>\n"
        f"(បច្ចុប្បន្ន: <code>{escape_html(curr)}</code>)\n\n"
        f"👉 <i>ឧទាហរណ៍: <code>Vbenstore168</code> ឬ <code>@Vbenstore168</code> ឬ <code>https://t.me/Vbenstore168</code></i>",
        reply_markup=cancel_inline()
    )
    await state.set_state(AdminContentSetting.contact_url)
    await call.answer()


@dp.message(AdminContentSetting.contact_url)
async def save_contact_url_handler(msg: Message, state: FSMContext, bot: Bot):
    raw = (msg.text or "").strip()
    if not raw:
        return await msg.answer("❌ សូមបញ្ចូល Username ឬ Link!", reply_markup=cancel_inline())

    resolved_uid = ""
    if raw.isdigit():
        resolved_uid = raw
        url = f"tg://user?id={raw}"
    else:
        uname = raw.replace("https://t.me/", "").replace("http://t.me/", "").lstrip("@").strip("/")
        url = f"https://t.me/{uname}"
        row = execute_db("SELECT id FROM users WHERE LOWER(username)=LOWER(?)", (uname,), fetch=True)
        if row and row[0]:
            resolved_uid = str(row[0])
        else:
            try:
                ch = await bot.get_chat(f"@{uname}")
                if ch and ch.id:
                    resolved_uid = str(ch.id)
            except Exception:
                pass

    execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('contact_admin_url', url))
    execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('contact_admin_user_id', resolved_uid))
    await msg.answer(f"✅ បានកែប្រែ Contact Admin ទៅជា: <b>{escape_html(url)}</b> ជោគជ័យ!", reply_markup=admin_back_inline("adm_settings"))
    await state.clear()

# ====================================================================================================
# [ 🔢 CUSTOM QUANTITY FLOW ]
# ====================================================================================================


@dp.callback_query(F.data.startswith("custom_qty_"))
async def custom_qty_prompt_handler(call: CallbackQuery, state: FSMContext):
    parts = call.data.split("_")
    item_id = int(parts[2])
    stock_qty = get_item_stock(item_id)
    stk_disp = "∞" if stock_qty >= 9999 else str(stock_qty)
    
    await state.update_data(target_item_id=item_id, item_stock=stock_qty)
    await state.set_state(OrderFSM.custom_qty)
    
    prompt = render_clean_text(f"""<tg-emoji emoji-id="5213305971891248967">🔢</tg-emoji> <b>បញ្ចូលចំនួនទំនិញផ្ទាល់ខ្លួន</b>

- <tg-emoji emoji-id="5447387942995655277">📦</tg-emoji> <b>ស្តុកនៅសល់៖</b> {stk_disp}

<tg-emoji emoji-id="6071034593287345457">👉</tg-emoji> សូមផ្ញើ <b>ចំនួនដែលចង់ទិញ (ជាលេខ)</b> មកកាន់ខ្ញុំឥឡូវនេះ៖""")

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="Back", callback_data=f"cancel_custom_qty_{item_id}", style="danger", icon_custom_emoji_id="5352759161945867747")]
    ])
    try:
        await call.message.edit_text(prompt, reply_markup=kb)
    except Exception:
        await call.message.answer(prompt, reply_markup=kb)
    await call.answer()


@dp.callback_query(F.data.startswith("cancel_custom_qty_"))
async def cancel_custom_qty_handler(call: CallbackQuery, state: FSMContext, bot: Bot):
    await state.clear()
    item_id = int(call.data.replace("cancel_custom_qty_", ""))
    await render_checkout(call, item_id, 1, is_edit=True, current_bot=bot)


# ====================================================================================================
# [ 🛍 BOT COMMAND HANDLERS ]
# ====================================================================================================


@dp.message(Command("shop"))
async def cmd_shop_handler(msg: Message, state: FSMContext, bot: Bot):
    await state.clear()
    await send_categories(msg, bot)


# --- BAN / UNBAN SYSTEM ---


@dp.callback_query(F.data == "adm_ban_list")
async def adm_ban_list(call: CallbackQuery):
    owner_id = get_current_owner()
    users = execute_db('SELECT id, first_name FROM users WHERE is_banned=0 AND id != ? LIMIT 40', (owner_id,), fetchall=True)
    kb, row = [], []
    for u in users:
        fname = u[1] or str(u[0])
        row.append(IBtn(text=f"{fname[:10]}", callback_data=f"ban_{u[0]}", style="danger"))
        if len(row) == 2:
            kb.append(row); row = []
    if row: kb.append(row)
    kb.append([IBtn(text="Back", callback_data="adm_settings", style="primary", icon_custom_emoji_id="6035130900075777681")])
    await call.message.edit_text("ជ្រើសរើស User ដើម្បី Ban:", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))
    await call.answer()


@dp.callback_query(F.data.startswith("ban_"))
async def do_ban(call: CallbackQuery):
    uid = int(call.data.split("_")[1])
    execute_db('UPDATE users SET is_banned=1 WHERE id=?', (uid,))
    await call.answer("✅ បាន Ban User រួចរាល់!", show_alert=True)
    await adm_ban_list(call)


@dp.callback_query(F.data == "adm_unban_list")
async def adm_unban_list(call: CallbackQuery):
    users = execute_db('SELECT id, first_name FROM users WHERE is_banned=1 LIMIT 40', fetchall=True)
    kb, row = [], []
    for u in users:
        fname = u[1] or str(u[0])
        row.append(IBtn(text=f"{fname[:10]}", callback_data=f"unban_{u[0]}", style="success"))
        if len(row) == 2:
            kb.append(row); row = []
    if row: kb.append(row)
    kb.append([IBtn(text="Back", callback_data="adm_settings", style="primary", icon_custom_emoji_id="6035130900075777681")])
    await call.message.edit_text("ជ្រើសរើស User ដើម្បីដោះ Ban (Unban):", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))
    await call.answer()


@dp.callback_query(F.data.startswith("unban_"))
async def do_unban(call: CallbackQuery):
    uid = int(call.data.split("_")[1])
    execute_db('UPDATE users SET is_banned=0 WHERE id=?', (uid,))
    await call.answer("✅ បានដោះ Ban រួចរាល់!", show_alert=True)
    await adm_unban_list(call)

# ====================================================================================================
# [ ផ្នែក ADMIN PANEL DETAILS ]
# ====================================================================================================


@dp.callback_query(F.data == "adm_manage_products")
async def adm_products(call: CallbackQuery):
    try: await call.answer()
    except Exception: pass
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="Create Product", callback_data="adm_add_cat", style="success", icon_custom_emoji_id="5445146945024720188", btn_key="adm_add_cat"),
         IBtn(text="Add Plan", callback_data="adm_add_item", style="success", icon_custom_emoji_id="5447253390260207116", btn_key="adm_add_item")],
        [IBtn(text="Del Product", callback_data="adm_del_cat", style="danger", icon_custom_emoji_id="5258130763148172425", btn_key="adm_del_cat"),
         IBtn(text="Del Plan", callback_data="adm_del_item", style="danger", icon_custom_emoji_id="5258215635996908355", btn_key="adm_del_item")],
        [IBtn(text="Add Text ( Product )", callback_data="adm_add_cat_desc", style="primary", icon_custom_emoji_id="5444988177263654261", btn_key="adm_add_cat_desc"),
         IBtn(text="del Text ( Product )", callback_data="adm_del_cat_desc", style="danger", icon_custom_emoji_id="5447385112612208213", btn_key="adm_del_cat_desc")],
        [IBtn(text="Edit Product", callback_data="adm_rename_cat", style="primary", icon_custom_emoji_id="5445128296276718145", btn_key="adm_rename_cat"),
         IBtn(text="Edit Plan", callback_data="adm_rename_item", style="primary", icon_custom_emoji_id="5445128296276718145", btn_key="adm_rename_item")],
        [IBtn(text="ដាក់វីដេអូ ( Category )", callback_data="adm_add_cat_media", style="primary", btn_key="adm_add_cat_media"),
         IBtn(text="លុបវីដេអូ/រូបភាព ( Category )", callback_data="adm_del_cat_media", style="danger", btn_key="adm_del_cat_media")],
        [IBtn(text="add File / link ពេលទិញរួច", callback_data="adm_add_post_media", style="primary", btn_key="adm_add_post_media"),
         IBtn(text="Del file / link ពេលទិញរួច", callback_data="adm_del_post_media", style="danger", btn_key="adm_del_post_media")],
        [IBtn(text="បិទ/បើកមុខងា", callback_data="adm_toggle_cat_status", style="primary", btn_key="adm_toggle_cat_status")],
        [IBtn(text="Back", callback_data="back_admin", style="danger", icon_custom_emoji_id="6035130900075777681")]
    ])
    await call.message.edit_text("🛒 <b>គ្រប់គ្រងផលិតផល និងទំនិញ</b>", reply_markup=kb)


@dp.callback_query(F.data == "adm_toggle_cat_status")
async def adm_toggle_cat_status_menu(call: CallbackQuery):
    try: await call.answer()
    except Exception: pass
    cats = execute_db('SELECT id, name, COALESCE(is_disabled, 0), icon FROM categories', fetchall=True)
    if not cats:
        return await call.answer("❌ មិនទាន់មានផលិតផលទេ!", show_alert=True)
    kb = []
    for c in cats:
        cid, cname, is_dis, cicon = c
        if is_dis == 1:
            btn_txt = f"🔔បើកមុខងា ({cname})"
            st = "danger"
        else:
            btn_txt = f"🔕បិទមុខងា ({cname})"
            st = "success"
        kb.append([IBtn(text=btn_txt, callback_data=f"togcat_{cid}", style=st, icon_custom_emoji_id=cicon)])
    kb.append([IBtn(text="Back", callback_data="adm_manage_products", style="danger", icon_custom_emoji_id="6035130900075777681")])
    await call.message.edit_text(
        "🔕 <b>បិទ/បើកមុខងារ ផលលិតផល</b>\n👉 ចុចលើផលិតផលណាមួយដើម្បី បិទ ឬ បើក ការទិញ៖",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=kb)
    )


@dp.callback_query(F.data.startswith("togcat_"))
async def adm_toggle_cat_exec(call: CallbackQuery):
    cid = int(call.data.split("_")[1])
    row = execute_db('SELECT COALESCE(is_disabled, 0) FROM categories WHERE id=?', (cid,), fetch=True)
    curr = row[0] if row else 0
    new_val = 0 if curr == 1 else 1
    execute_db('UPDATE categories SET is_disabled=? WHERE id=?', (new_val, cid))
    await call.answer("🔔 បានបើកមុខងារវិញ!" if new_val == 0 else "🔕 បានបិទផលិតផលរួចរាល់!", show_alert=True)
    await adm_toggle_cat_status_menu(call)

# --- RENAME CATEGORY HANDLERS ---


@dp.callback_query(F.data == "adm_rename_cat")
async def adm_rename_cat_menu(call: CallbackQuery):
    cats = execute_db('SELECT id, name FROM categories', fetchall=True)
    if not cats: return await call.answer("❌ មិនទាន់មាន Category ទេ!", show_alert=True)
    kb = [[IBtn(text=f"{c[1]}", callback_data=f"rencat_{c[0]}", style="primary")] for c in cats]
    kb.append([IBtn(text="Back", callback_data="adm_manage_products", style="danger", icon_custom_emoji_id="6035130900075777681")])
    await call.message.edit_text("📂 <b>ជ្រើសរើស ផលលិតផល ដែលចង់កែឈ្មោះ៖</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))
    await call.answer()


@dp.callback_query(F.data.startswith("rencat_"))
async def adm_rename_cat_prompt(call: CallbackQuery, state: FSMContext):
    cat_id = int(call.data.split("_")[1])
    cat = execute_db('SELECT name FROM categories WHERE id=?', (cat_id,), fetch=True)
    cat_name = cat[0] if cat else ""
    await state.update_data(cat_id=cat_id, old_name=cat_name)
    await call.message.edit_text(f"✏️ <b>សូមបញ្ចូលឈ្មោះថ្មីសម្រាប់ផលលិតផល: {cat_name}</b> ៖", reply_markup=cancel_inline())
    await state.set_state(AdminRenameCat.name)
    await call.answer()


@dp.message(AdminRenameCat.name)
async def adm_save_rename_cat(msg: Message, state: FSMContext):
    new_name = (msg.text or "").strip()
    if not new_name:
        return await msg.answer("❌ សូមបញ្ចូលឈ្មោះត្រឹមត្រូវ!", reply_markup=cancel_inline())
    await state.update_data(new_name=new_name)
    await msg.answer("✨ សូមបញ្ចូល Emoji Premium ឬ ID ថ្មីសម្រាប់ផលលិតផលនេះ (ឬចុច រំលង ប្រសិនបើចង់រក្សាទុក Emoji ចាស់) ៖", reply_markup=skip_emoji_inline("skip_ren_cat_emoji"))
    await state.set_state(AdminRenameCat.icon)


@dp.callback_query(AdminRenameCat.icon, F.data == "skip_ren_cat_emoji")
async def adm_save_rename_cat_skip(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    cat_id = data['cat_id']
    new_name = data['new_name']
    execute_db('UPDATE categories SET name=? WHERE id=?', (new_name, cat_id))
    await call.message.edit_text(f"✅ បានកែឈ្មោះផលលិតផលជា៖ <b>{new_name}</b> ជោគជ័យ!", reply_markup=admin_back_inline("adm_manage_products"))
    await state.clear()
    await call.answer()


@dp.message(AdminRenameCat.icon)
async def adm_save_rename_cat_icon(msg: Message, state: FSMContext):
    icon_id = extract_emoji(msg)
    if not icon_id:
        return await msg.answer("❌ ខុសហើយ! សូមផ្ញើជា Premium Emoji ពិតៗ ឬជាលេខ ID របស់វា (ឬចុច រំលង) ៖", reply_markup=skip_emoji_inline("skip_ren_cat_emoji"))
    data = await state.get_data()
    cat_id = data['cat_id']
    new_name = data['new_name']
    execute_db('UPDATE categories SET name=?, icon=? WHERE id=?', (new_name, icon_id, cat_id))
    await msg.answer(f"✅ បានកែឈ្មោះផលលិតផលជា៖ <b>{new_name}</b> និងកំណត់ Emoji ជោគជ័យ!", reply_markup=admin_back_inline("adm_manage_products"))
    await state.clear()

# --- RENAME ITEM HANDLERS ---


@dp.callback_query(F.data == "adm_rename_item")
async def adm_rename_item_pick_cat(call: CallbackQuery):
    cats = execute_db('SELECT id, name FROM categories', fetchall=True)
    if not cats: return await call.answer("❌ មិនទាន់មាន Category ទេ!", show_alert=True)
    kb = [[IBtn(text=c[1], callback_data=f"renitemcat_{c[0]}", style="primary")] for c in cats]
    kb.append([IBtn(text="Back", callback_data="adm_manage_products", style="danger", icon_custom_emoji_id="6035130900075777681")])
    await call.message.edit_text("📂 <b>ជ្រើសរើស ផលលិតផល ដើម្បីកែឈ្មោះទំនិញខាងក្នុង៖</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))
    await call.answer()


@dp.callback_query(F.data.startswith("renitemcat_"))
async def adm_rename_item_list(call: CallbackQuery):
    cat_id = int(call.data.split("_")[1])
    items = execute_db('SELECT id, name FROM items WHERE cat_id=?', (cat_id,), fetchall=True)
    if not items: return await call.answer("❌ មិនមានទំនិញក្នុងផលលិតផលនេះទេ!", show_alert=True)
    kb = [[IBtn(text=f"{i[1]}", callback_data=f"renitempick_{i[0]}", style="primary")] for i in items]
    kb.append([IBtn(text="Back", callback_data="adm_rename_item", style="danger", icon_custom_emoji_id="6035130900075777681")])
    await call.message.edit_text("📦 <b>ជ្រើសរើស ទំនិញ ដែលចង់កែឈ្មោះ៖</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))
    await call.answer()


@dp.callback_query(F.data.startswith("renitempick_"))
async def adm_rename_item_prompt(call: CallbackQuery, state: FSMContext):
    item_id = int(call.data.split("_")[1])
    item = execute_db('SELECT name FROM items WHERE id=?', (item_id,), fetch=True)
    item_name = item[0] if item else ""
    await state.update_data(item_id=item_id, old_name=item_name)
    await call.message.edit_text(f"✏️ <b>សូមបញ្ចូលឈ្មោះថ្មីសម្រាប់ទំនិញ: {item_name}</b> ៖", reply_markup=cancel_inline())
    await state.set_state(AdminRenameItem.name)
    await call.answer()


@dp.message(AdminRenameItem.name)
async def adm_save_rename_item(msg: Message, state: FSMContext):
    new_name = (msg.text or "").strip()
    if not new_name:
        return await msg.answer("❌ សូមបញ្ចូលឈ្មោះត្រឹមត្រូវ!", reply_markup=cancel_inline())
    await state.update_data(new_name=new_name)
    await msg.answer("✨ សូមបញ្ចូល Emoji Premium ឬ ID ថ្មីសម្រាប់ទំនិញនេះ (ឬចុច រំលង ប្រសិនបើចង់រក្សាទុក Emoji ចាស់) ៖", reply_markup=skip_emoji_inline("skip_ren_item_emoji"))
    await state.set_state(AdminRenameItem.icon)


@dp.callback_query(AdminRenameItem.icon, F.data == "skip_ren_item_emoji")
async def adm_save_rename_item_skip(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    item_id = data['item_id']
    new_name = data['new_name']
    execute_db('UPDATE items SET name=? WHERE id=?', (new_name, item_id))
    await call.message.edit_text(f"✅ បានកែឈ្មោះទំនិញជា៖ <b>{new_name}</b> ជោគជ័យ!", reply_markup=admin_back_inline("adm_manage_products"))
    await state.clear()
    await call.answer()


@dp.message(AdminRenameItem.icon)
async def adm_save_rename_item_icon(msg: Message, state: FSMContext):
    icon_id = extract_emoji(msg)
    if not icon_id:
        return await msg.answer("❌ ខុសហើយ! សូមផ្ញើជា Premium Emoji ពិតៗ ឬជាលេខ ID របស់វា (ឬចុច រំលង) ៖", reply_markup=skip_emoji_inline("skip_ren_item_emoji"))
    data = await state.get_data()
    item_id = data['item_id']
    new_name = data['new_name']
    execute_db('UPDATE items SET name=?, icon=? WHERE id=?', (new_name, icon_id, item_id))
    await msg.answer(f"✅ បានកែឈ្មោះទំនិញជា៖ <b>{new_name}</b> និងកំណត់ Emoji ជោគជ័យ!", reply_markup=admin_back_inline("adm_manage_products"))
    await state.clear()

# --- INFINITE STOCK HANDLERS ---


@dp.callback_query(F.data.startswith("addinf_"))
async def add_inf_prompt(call: CallbackQuery, state: FSMContext):
    item_id = int(call.data.split("_")[1])
    item = execute_db('SELECT name FROM items WHERE id=?', (item_id,), fetch=True)
    item_name = item[0] if item else ""
    await state.update_data(item_id=item_id)
    await call.message.edit_text(f"♾ <b>សូមផ្ញើទិន្នន័យ (Key / File / Link / រូបភាព / វីដេអូ ឬអត្ថបទ) សម្រាប់ស្តុកមិនចេះអស់ [{item_name}]៖</b>\n\n(ពេលភ្ញៀវទិញ ប្រព័ន្ធនឹងទម្លាក់ទិន្នន័យនេះជានិច្ច គ្មានថ្ងៃអស់ស្តុកឡើយ)៖", reply_markup=cancel_inline())
    await state.set_state(AdminAddInfinite.data)
    await call.answer()


@dp.message(AdminAddInfinite.data)
async def save_inf_data(msg: Message, state: FSMContext):
    data = await state.get_data()
    item_id = data['item_id']
    if msg.photo: val = f"photo:{msg.photo[-1].file_id}"
    elif msg.video: val = f"video:{msg.video.file_id}"
    elif msg.document: val = f"document:{msg.document.file_id}"
    elif msg.text: val = f"text:{msg.text.strip()}"
    else: return await msg.answer("❌ មិនគាំទ្រទម្រង់នេះទេ!", reply_markup=cancel_inline())
    execute_db('UPDATE items SET is_infinite=1, infinite_data=? WHERE id=?', (val, item_id))
    await msg.answer("✅ <b>បានកំណត់ស្តុកមិនចេះអស់ (Infinite Stock) ជោគជ័យ!</b>\nឥឡូវនេះភ្ញៀវទិញទំនិញនេះយ៉ាងណាក៏មិនអស់ស្តុកដែរ។", reply_markup=admin_back_inline("adm_manage_stock"))
    await state.clear()
    
    # Broadcast new stock alert to users
    item_info = execute_db('SELECT items.name, categories.name, categories.icon, items.icon FROM items JOIN categories ON items.cat_id = categories.id WHERE items.id=?', (item_id,), fetch=True)
    item_name = item_info[0] if item_info else "ទំនិញ"
    cat_name = item_info[1] if item_info else "ផលិតផល"
    cat_emoji = get_emoji_str(item_info[2], "") if item_info else ""
    item_emoji = get_emoji_str(item_info[3], "") if item_info else ""
    alert = f"""<tg-emoji emoji-id="6269366244462301331">📦</tg-emoji> <b>ស្តុកថ្មីបានបន្ថែមរួចរាល់ហើយ!</b>
━━━━━━━━━━━━━━━━━━━━━
- <tg-emoji emoji-id="6284847737548578337">📦</tg-emoji>ទំនិញ៖ <b>{cat_name}</b> {cat_emoji}
- <tg-emoji emoji-id="5413879192267805083">⏱</tg-emoji>រយៈពេល៖ <b>{item_name}</b> {item_emoji}
- <tg-emoji emoji-id="6284847737548578337">🔑</tg-emoji>ចំនួនបន្ថែមស្តុកថ្មី បរិមាណ៖ Key(s): <b>∞ មិនចេះអស់</b>
━━━━━━━━━━━━━━━━━━━━━
<tg-emoji emoji-id="6005570495603282482">⚡</tg-emoji>រួចរាល់សម្រាប់ទិញឥឡូវនេះ!
<tg-emoji emoji-id="6102563003314479651">✅</tg-emoji> ចុចប៊ូតុង <tg-emoji emoji-id="6147439566107186310">🛒</tg-emoji> <b>BUY NOW</b> ខាងក្រោមដើម្បីទិញ៖"""
    kb = InlineKeyboardMarkup(inline_keyboard=[[IBtn(text="BUY NOW", callback_data=f"sel_item_{item_id}", style="success", icon_custom_emoji_id="6195203351945158669")]])
    users = execute_db('SELECT id FROM users', fetchall=True)
    for u in users:
        try: await bot.send_message(u[0], render_clean_text(alert), reply_markup=kb)
        except: pass


@dp.callback_query(F.data.startswith("delinf_"))
async def del_inf_data(call: CallbackQuery):
    item_id = int(call.data.split("_")[1])
    execute_db('UPDATE items SET is_infinite=0, infinite_data=NULL WHERE id=?', (item_id,))
    await call.answer("✅ បានដកស្តុកមិនចេះអស់រួចរាល់!", show_alert=True)
    await stk_options(call)


def extract_emoji(msg: Message):
    if msg.entities:
        for ent in msg.entities:
            if ent.type == "custom_emoji": return ent.custom_emoji_id
    if msg.text:
        txt = msg.text.strip()
        return txt
    return None


@dp.callback_query(F.data == "adm_add_cat")
async def adm_add_cat_1(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("📝 សូមបញ្ចូល ឈ្មោះផលិតផល (Category):", reply_markup=cancel_inline())
    await state.set_state(AdminAddCat.name)
    await call.answer()


@dp.message(AdminAddCat.name)
async def adm_add_cat_2(msg: Message, state: FSMContext):
    await state.update_data(name=msg.text)
    await msg.answer("✨ សូមបញ្ចូល Emoji Premium ឬ ID Premium សម្រាប់ផលិតផលនេះ:", reply_markup=skip_emoji_inline("skip_cat_emoji"))
    await state.set_state(AdminAddCat.icon)


@dp.callback_query(AdminAddCat.icon, F.data == "skip_cat_emoji")
async def adm_add_cat_skip_emoji(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    execute_db('INSERT INTO categories (name, icon) VALUES (?, ?)', (data['name'], None))
    await call.message.edit_text("✅ បង្កើតផលិតផលជោគជ័យ!", reply_markup=admin_back_inline("adm_manage_products"))
    await state.clear()
    await call.answer()


@dp.message(AdminAddCat.icon)
async def adm_add_cat_3(msg: Message, state: FSMContext):
    icon_id = extract_emoji(msg)
    if not icon_id: return await msg.answer("❌ ខុសហើយ! សូមផ្ញើជា Premium Emoji ពិតៗ ឬជាលេខ ID Premium របស់វា (ឬចុច រំលង):", reply_markup=skip_emoji_inline("skip_cat_emoji"))
    data = await state.get_data()
    execute_db('INSERT INTO categories (name, icon) VALUES (?, ?)', (data['name'], icon_id))
    await msg.answer(render_clean_text(f"✅ បង្កើតផលិតផល {get_emoji_str(icon_id)} <b>{escape_html(data['name'])}</b> ជោគជ័យ!"), reply_markup=admin_back_inline("adm_manage_products"))
    await state.clear()


@dp.callback_query(F.data == "adm_del_cat")
async def adm_del_cat(call: CallbackQuery):
    cats = execute_db('SELECT id, name FROM categories', fetchall=True)
    kb = [[IBtn(text=f"{c[1]}", callback_data=f"docdelcat_{c[0]}", style="danger")] for c in cats]
    kb.append([IBtn(text="Back", callback_data="adm_manage_products", style="danger", icon_custom_emoji_id="6035130900075777681")])
    await call.message.edit_text("ជ្រើសរើសផលិតផលដើម្បីលុប:", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))
    await call.answer()


@dp.callback_query(F.data.startswith("docdelcat_"))
async def doc_del_cat(call: CallbackQuery):
    cid = int(call.data.split("_")[1])
    cat_items = execute_db('SELECT id FROM items WHERE cat_id=?', (cid,), fetchall=True) or []
    for it in cat_items:
        execute_db('DELETE FROM stock WHERE item_id=?', (it[0],))
    execute_db('DELETE FROM items WHERE cat_id=?', (cid,))
    execute_db('DELETE FROM categories WHERE id=?', (cid,))
    await call.answer("✅ លុបហ្គេម និងកញ្ចប់ទាំងអស់រួចរាល់!", show_alert=True)
    await adm_del_cat(call)


@dp.callback_query(F.data == "adm_add_item")
async def adm_add_item_1(call: CallbackQuery, state: FSMContext):
    cats = execute_db('SELECT id, name, icon FROM categories', fetchall=True)
    if not cats: return await call.answer("ត្រូវបង្កើតផលិតផល (Category) ជាមុនសិន!", show_alert=True)
    kb = [[IBtn(text=c[1], callback_data=f"setcat_{c[0]}", style="primary", icon_custom_emoji_id=c[2])] for c in cats]
    kb.append([IBtn(text="Back", callback_data="adm_manage_products", style="danger", icon_custom_emoji_id="6035130900075777681")])
    await call.message.edit_text("📂 ជ្រើសរើស ផលិតផល ដែលចង់បង្កើតកញ្ចប់ចូល:", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))
    await call.answer()


@dp.callback_query(F.data.startswith("setcat_"))
async def adm_add_item_2(call: CallbackQuery, state: FSMContext):
    await state.update_data(cat_id=int(call.data.split("_")[1]))
    await call.message.edit_text("📝 សូមបញ្ចូល ឈ្មោះកញ្ចប់:", reply_markup=cancel_inline())
    await state.set_state(AdminAddItem.name)
    await call.answer()


@dp.message(AdminAddItem.name)
async def adm_add_item_3(msg: Message, state: FSMContext):
    await state.update_data(name=msg.text)
    await msg.answer("💰 សូមបងដាក់ តម្លៃទូរទៅ មក ឧ. 0.34", reply_markup=cancel_inline())
    await state.set_state(AdminAddItem.price)


@dp.message(AdminAddItem.price)
async def adm_add_item_4(msg: Message, state: FSMContext):
    try:
        await state.update_data(price=float(msg.text))
        await msg.answer("💸 សូមបងដាក់តម្លៃ Resellers ធម្មតាមក ឧ . 0.10", reply_markup=cancel_inline())
        await state.set_state(AdminAddItem.reseller_price)
    except: await msg.answer("❌ លេខមិនត្រឹមត្រូវ!")


@dp.message(AdminAddItem.reseller_price)
async def adm_add_item_5(msg: Message, state: FSMContext):
    try:
        await state.update_data(reseller_price=float(msg.text))
        await msg.answer("💎 សូមបងដាកតម្លៃ Resellers VIP មក ឧ . 0.08", reply_markup=cancel_inline())
        await state.set_state(AdminAddItem.reseller_vip_price)
    except: await msg.answer("❌ លេខមិនត្រឹមត្រូវ!")


@dp.message(AdminAddItem.reseller_vip_price)
async def adm_add_item_vip_price(msg: Message, state: FSMContext):
    try:
        await state.update_data(reseller_vip_price=float(msg.text))
        await msg.answer("✨ សូមបញ្ចូល Emoji Premium ឬ ID Premium សម្រាប់កញ្ចប់នេះ:", reply_markup=skip_emoji_inline("skip_item_emoji"))
        await state.set_state(AdminAddItem.icon)
    except: await msg.answer("❌ លេខមិនត្រឹមត្រូវ!")


@dp.callback_query(AdminAddItem.icon, F.data == "skip_item_emoji")
async def adm_add_item_skip_emoji(call: CallbackQuery, state: FSMContext):
    d = await state.get_data()
    execute_db('INSERT INTO items (cat_id, name, price, reseller_price, reseller_vip_price, icon) VALUES (?,?,?,?,?,?)', (d['cat_id'], d['name'], d['price'], d['reseller_price'], d.get('reseller_vip_price', 0.0), None))
    await call.message.edit_text("✅ បង្កើតកញ្ចប់ជោគជ័យ!", reply_markup=admin_back_inline("adm_manage_products"))
    await state.clear()
    await call.answer()


@dp.message(AdminAddItem.icon)
async def adm_add_item_6(msg: Message, state: FSMContext):
    icon_id = extract_emoji(msg)
    if not icon_id: return await msg.answer("❌ ខុសហើយ! សូមផ្ញើជា Premium Emoji ពិតៗ ឬជាលេខ ID Premium របស់វា (ឬចុច រំលង):", reply_markup=skip_emoji_inline("skip_item_emoji"))
    d = await state.get_data()
    execute_db('INSERT INTO items (cat_id, name, price, reseller_price, reseller_vip_price, icon) VALUES (?,?,?,?,?,?)', (d['cat_id'], d['name'], d['price'], d['reseller_price'], d.get('reseller_vip_price', 0.0), icon_id))
    await msg.answer(render_clean_text(f"✅ បង្កើតកញ្ចប់ {get_emoji_str(icon_id)} <b>{escape_html(d['name'])}</b> ជោគជ័យ!"), reply_markup=admin_back_inline("adm_manage_products"))
    await state.clear()


@dp.callback_query(F.data == "adm_del_item")
async def adm_del_item(call: CallbackQuery):
    items = execute_db('SELECT items.id, items.name, categories.name FROM items JOIN categories ON items.cat_id = categories.id ORDER BY categories.id, items.id', fetchall=True)
    if not items:
        return await call.answer("❌ មិនមានកញ្ចប់ទំនិញសម្រាប់លុបទេ!", show_alert=True)
    kb = [[IBtn(text=f"{i[2]} - {i[1]}", callback_data=f"docdelitem_{i[0]}", style="danger", icon_custom_emoji_id="5258215635996908355")] for i in items]
    kb.append([IBtn(text="Back", callback_data="adm_manage_products", style="danger", icon_custom_emoji_id="6035130900075777681")])
    await call.message.edit_text("🗑 <b>ជ្រើសរើសកញ្ចប់ (Package) ដើម្បីលុប៖</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))
    await call.answer()


@dp.callback_query(F.data.startswith("docdelitem_"))
async def doc_del_item(call: CallbackQuery):
    iid = int(call.data.split("_")[1])
    execute_db('DELETE FROM stock WHERE item_id=?', (iid,))
    execute_db('DELETE FROM items WHERE id=?', (iid,))
    await call.answer("✅ លុបកញ្ចប់រួចរាល់!", show_alert=True)
    await adm_del_item(call)


@dp.callback_query(F.data == "adm_add_cat_media")
async def set_cat_media(call: CallbackQuery):
    cats = execute_db('SELECT id, name FROM categories', fetchall=True)
    kb = [[IBtn(text=c[1], callback_data=f"setcatmd_{c[0]}", style="primary")] for c in cats]
    kb.append([IBtn(text="Back", callback_data="adm_manage_products", style="danger", icon_custom_emoji_id="6035130900075777681")])
    await call.message.edit_text("ជ្រើសរើស Category ដើម្បីដាក់វីដេអូ/រូបភាព:", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))
    await call.answer()


@dp.callback_query(F.data.startswith("setcatmd_"))
async def set_cat_media2(call: CallbackQuery, state: FSMContext):
    await state.update_data(cat_id=int(call.data.split("_")[1]))
    await call.message.edit_text("ផ្ញើ វីដេអូ ឬ រូបភាពមកទីនេះ:", reply_markup=cancel_inline())
    await state.set_state(AdminCatMedia.media)
    await call.answer()


@dp.message(AdminCatMedia.media)
async def set_cat_media3(msg: Message, state: FSMContext):
    cat_id = (await state.get_data())['cat_id']
    if msg.photo: val = f"photo:{msg.photo[-1].file_id}"
    elif msg.video: val = f"video:{msg.video.file_id}"
    else: return await msg.answer("❌ សូមផ្ញើតែរូបភាព ឬ វីដេអូប៉ុណ្ណោះ!", reply_markup=cancel_inline())
    execute_db('UPDATE categories SET media_data=? WHERE id=?', (val, cat_id))
    await msg.answer("✅ ដាក់ជោគជ័យ!", reply_markup=admin_back_inline("adm_manage_products"))
    await state.clear()


@dp.callback_query(F.data == "adm_del_cat_media")
async def del_cat_media(call: CallbackQuery):
    cats = execute_db('SELECT id, name FROM categories', fetchall=True)
    kb = [[IBtn(text=c[1], callback_data=f"delcatmd_{c[0]}", style="danger")] for c in cats]
    kb.append([IBtn(text="Back", callback_data="adm_manage_products", style="danger", icon_custom_emoji_id="6035130900075777681")])
    await call.message.edit_text("ជ្រើសរើស Category ដើម្បីលុបវីដេអូ/រូបភាព:", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))
    await call.answer()


@dp.callback_query(F.data.startswith("delcatmd_"))
async def del_cat_media2(call: CallbackQuery):
    execute_db('UPDATE categories SET media_data=NULL WHERE id=?', (int(call.data.split("_")[1]),))
    await call.answer("✅ លុបរួចរាល់!", show_alert=True)
    await del_cat_media(call)

# --- MANAGE CATEGORY / PRODUCT DESCRIPTION ---


@dp.callback_query(F.data == "adm_add_cat_desc")
async def adm_add_cat_desc_start(call: CallbackQuery):
    cats = execute_db('SELECT id, name FROM categories', fetchall=True)
    if not cats:
        return await call.answer("❌ ត្រូវបង្កើតផលិតផល (Category) ជាមុនសិន!", show_alert=True)
    kb = [[IBtn(text=c[1], callback_data=f"setcatdesc_{c[0]}", style="primary")] for c in cats]
    kb.append([IBtn(text="Back", callback_data="adm_manage_products", style="danger", icon_custom_emoji_id="6035130900075777681")])
    await call.message.edit_text("📂 <b>ជ្រើសរើស ផលិតផល ដែលចង់ដាក់អត្ថបទ៖</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))
    await call.answer()


@dp.callback_query(F.data.startswith("setcatdesc_"))
async def adm_add_cat_desc_prompt(call: CallbackQuery, state: FSMContext):
    cat_id = int(call.data.split("_")[1])
    cat = execute_db('SELECT name FROM categories WHERE id=?', (cat_id,), fetch=True)
    cat_name = cat[0] if cat else ""
    await state.update_data(cat_id=cat_id)
    await call.message.edit_text(f"📝 <b>សូមផ្ញើអត្ថបទសម្រាប់ផលិតផល: {cat_name}</b>\n\n(អាចប្រើ Emoji Premium, ពណ៌, បន្ទាត់ និងការតុបតែងអក្សរបានគ្រប់បែបយ៉ាង)៖", reply_markup=cancel_inline())
    await state.set_state(AdminCatDesc.text)
    await call.answer()


@dp.message(AdminCatDesc.text)
async def adm_save_cat_desc(msg: Message, state: FSMContext):
    data = await state.get_data()
    cat_id = data.get("cat_id")
    desc_html = msg.html_text if (msg.text or msg.caption) else None
    if not desc_html:
        return await msg.answer("❌ សូមផ្ញើជាអត្ថបទ!", reply_markup=cancel_inline())
    execute_db('UPDATE categories SET description=? WHERE id=?', (desc_html, cat_id))
    await msg.answer("✅ <b>បានដាក់អត្ថបទលើផលិតផលជោគជ័យ!</b>\nអត្ថបទនឹងបង្ហាញលើផលិតផលភ្លាមៗដូចក្នុងគំរូ។", reply_markup=admin_back_inline("adm_manage_products"))
    await state.clear()


@dp.callback_query(F.data == "adm_del_cat_desc")
async def adm_del_cat_desc_start(call: CallbackQuery):
    cats = execute_db('SELECT id, name FROM categories WHERE description IS NOT NULL AND description != ""', fetchall=True)
    if not cats:
        return await call.answer("ℹ️ មិនទាន់មានផលិតផលណាមានអត្ថបទនៅឡើយទេ!", show_alert=True)
    kb = [[IBtn(text=f"{c[1]}", callback_data=f"deldoccatdesc_{c[0]}", style="danger")] for c in cats]
    kb.append([IBtn(text="Back", callback_data="adm_manage_products", style="danger", icon_custom_emoji_id="6035130900075777681")])
    await call.message.edit_text("🗑 <b>ជ្រើសរើស ផលិតផល ដែលចង់ដកអត្ថបទចេញ៖</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))
    await call.answer()


@dp.callback_query(F.data.startswith("deldoccatdesc_"))
async def adm_del_cat_desc_exec(call: CallbackQuery):
    cat_id = int(call.data.split("_")[1])
    execute_db('UPDATE categories SET description=NULL WHERE id=?', (cat_id,))
    await call.answer("✅ បានដកអត្ថបទចេញជោគជ័យ!", show_alert=True)
    await adm_del_cat_desc_start(call)


@dp.callback_query(F.data == "adm_add_post_media")
async def set_post_media(call: CallbackQuery):
    cats = execute_db('SELECT id, name, icon FROM categories ORDER BY id', fetchall=True)
    if not cats:
        return await call.answer("❌ មិនទាន់មាន Product នៅឡើយទេ!", show_alert=True)
    kb = [[IBtn(text=c[1], callback_data=f"setpostcat_{c[0]}", style="primary", icon_custom_emoji_id=c[2])] for c in cats]
    kb.append([IBtn(text="Back", callback_data="adm_manage_products", style="danger", icon_custom_emoji_id="6035130900075777681")])
    await call.message.edit_text("📂 ជ្រើសរើស Product ដើម្បីដាក់ File / Link ពេលទិញរួច៖", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))
    await call.answer()


@dp.callback_query(F.data.startswith("setpostcat_"))
async def set_post_media_pick_plan(call: CallbackQuery):
    cat_id = int(call.data.split("_")[1])
    items = execute_db('SELECT id, name, icon FROM items WHERE cat_id=? ORDER BY id', (cat_id,), fetchall=True)
    if not items:
        return await call.answer("❌ Product នេះមិនទាន់មាន Plan ទេ!", show_alert=True)
    kb = [[IBtn(text=i[1], callback_data=f"setpostmd_{i[0]}", style="primary", icon_custom_emoji_id=i[2])] for i in items]
    kb.append([IBtn(text="Back", callback_data="adm_add_post_media", style="danger", icon_custom_emoji_id="6035130900075777681")])
    await call.message.edit_text("📦 ជ្រើសរើស Plan ដើម្បីដាក់ File / Link ពេលទិញរួច៖", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))
    await call.answer()


@dp.callback_query(F.data.startswith("setpostmd_"))
async def set_post_media2(call: CallbackQuery, state: FSMContext):
    await state.update_data(item_id=int(call.data.split("_")[1]))
    await call.message.edit_text("ផ្ញើ វីដេអូ/រូបភាព/File/Link/Text/សំឡេង មកទីនេះ (បើផ្ញើ Link ពេលគេទិញរួចនឹងលោតប៊ូតុង របៀបតម្លើង នៅខាងក្រោម):", reply_markup=cancel_inline())
    await state.set_state(AdminPostMedia.media)
    await call.answer()


@dp.message(AdminPostMedia.media)
async def set_post_media3(msg: Message, state: FSMContext):
    item_id = (await state.get_data())['item_id']
    caption_html = msg.html_text if (msg.caption or msg.text) else None
    
    if msg.photo: new_entry = {'type': 'photo', 'content': msg.photo[-1].file_id, 'caption': caption_html}
    elif msg.video: new_entry = {'type': 'video', 'content': msg.video.file_id, 'caption': caption_html}
    elif msg.document: new_entry = {'type': 'document', 'content': msg.document.file_id, 'caption': caption_html}
    elif msg.audio: new_entry = {'type': 'audio', 'content': msg.audio.file_id, 'caption': caption_html}
    elif msg.voice: new_entry = {'type': 'voice', 'content': msg.voice.file_id, 'caption': caption_html}
    elif msg.text: new_entry = {'type': 'text', 'content': msg.html_text, 'caption': None}
    else: return await msg.answer("❌ មិនគាំទ្រទម្រង់នេះទេ!", reply_markup=cancel_inline())

    row = execute_db('SELECT post_media FROM items WHERE id=?', (item_id,), fetch=True)
    existing_raw = row[0] if row else None
    media_list = []
    if existing_raw:
        try:
            loaded = json.loads(existing_raw)
            if isinstance(loaded, list): media_list = loaded
            elif isinstance(loaded, dict): media_list = [loaded]
        except:
            if ':' in existing_raw:
                m_type, content = existing_raw.split(':', 1)
                media_list = [{'type': m_type, 'content': content, 'caption': None}]
                
    media_list.append(new_entry)
    execute_db('UPDATE items SET post_media=? WHERE id=?', (json.dumps(media_list, ensure_ascii=False), item_id))
    await msg.answer("✅ ដាក់ជោគជ័យ! (រក្សាទុកទាំង Media និង អត្ថបទ/Link រួចរាល់)", reply_markup=admin_back_inline("adm_manage_products"))
    await state.clear()


@dp.callback_query(F.data == "adm_del_post_media")
async def del_post_media(call: CallbackQuery):
    items = execute_db('SELECT items.id, items.name, categories.name, items.icon FROM items JOIN categories ON items.cat_id = categories.id ORDER BY categories.id, items.id', fetchall=True)
    kb = [[IBtn(text=f"{i[2]} - {i[1]}", callback_data=f"delpostmd_{i[0]}", style="danger", icon_custom_emoji_id=i[3])] for i in items]
    kb.append([IBtn(text="Back", callback_data="adm_manage_products", style="danger", icon_custom_emoji_id="6035130900075777681")])
    await call.message.edit_text("ជ្រើសរើសទំនិញ ដើម្បីលុប Media:", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))
    await call.answer()


@dp.callback_query(F.data.startswith("delpostmd_"))
async def del_post_media2(call: CallbackQuery):
    execute_db('UPDATE items SET post_media=NULL WHERE id=?', (int(call.data.split("_")[1]),))
    await call.answer("✅ លុបរួចរាល់!", show_alert=True)
    await del_post_media(call)

# --- MANAGE STOCK ---


@dp.callback_query(F.data.startswith("clrstk_"))
async def clear_stock(call: CallbackQuery):
    item_id = int(call.data.split("_")[1])
    execute_db('DELETE FROM stock WHERE item_id=? AND is_sold=0', (item_id,))
    await call.answer("✅ បានលុបស្តុកចោលទាំងអស់ជោគជ័យ!", show_alert=True)
    try: await call.message.delete()
    except: pass


@dp.callback_query(F.data.startswith("addstk_"))
async def add_stock_start(call: CallbackQuery, state: FSMContext):
    await state.update_data(item_id=int(call.data.split("_")[1]))
    await call.message.edit_text("📥 សូមផ្ញើ ស្តុកមកទីនេះ (ជា files / វីដេអូ / រូបភាព / លីង / អត្ថបទ):\n*បើអត្ថបទ វាយមួយជួរចុះបន្ទាត់មួយ វាចូល ២ keys*", reply_markup=cancel_inline())
    await state.set_state(AdminAddStock.keys)
    await call.answer()


@dp.message(AdminAddStock.keys)
async def add_stock_save(msg: Message, state: FSMContext, bot: Bot):
    item_id = (await state.get_data())['item_id']
    added = 0
    if msg.photo: 
        execute_db('INSERT INTO stock (item_id, key_data, type) VALUES (?, ?, ?)', (item_id, f"photo:{msg.photo[-1].file_id}", 'file')); added = 1
    elif msg.video: 
        execute_db('INSERT INTO stock (item_id, key_data, type) VALUES (?, ?, ?)', (item_id, f"video:{msg.video.file_id}", 'file')); added = 1
    elif msg.document:
        execute_db('INSERT INTO stock (item_id, key_data, type) VALUES (?, ?, ?)', (item_id, f"document:{msg.document.file_id}", 'file')); added = 1
    elif msg.text:
        lines = [L.strip() for L in msg.text.split('\n') if L.strip()]
        for k in lines: execute_db('INSERT INTO stock (item_id, key_data, type) VALUES (?, ?, ?)', (item_id, k, 'text'))
        added = len(lines)
    else: return await msg.answer("❌ មិនគាំទ្រទម្រង់នេះទេ!", reply_markup=cancel_inline())
    
    await msg.answer(f"✅ បានបញ្ចូលចំនួន {added} ចូលស្តុកជោគជ័យ!")
    await state.clear()
    
    item_info = execute_db('SELECT items.name, categories.name, categories.icon, items.icon FROM items JOIN categories ON items.cat_id = categories.id WHERE items.id=?', (item_id,), fetch=True)
    item_name = item_info[0] if item_info else "ទំនិញ"
    cat_name = item_info[1] if item_info else "ផលិតផល"
    cat_emoji = get_emoji_str(item_info[2], "") if item_info else ""
    item_emoji = get_emoji_str(item_info[3], "") if item_info else ""
    
    alert = f"""<tg-emoji emoji-id="6269366244462301331">📦</tg-emoji> <b>ស្តុកថ្មីបានបន្ថែមរួចរាល់ហើយ!</b>
━━━━━━━━━━━━━━━━━━━━━
- <tg-emoji emoji-id="6284847737548578337">📦</tg-emoji>ទំនិញ៖ <b>{cat_name}</b> {cat_emoji}
- <tg-emoji emoji-id="5413879192267805083">⏱</tg-emoji>រយៈពេល៖ <b>{item_name}</b> {item_emoji}
- <tg-emoji emoji-id="6284847737548578337">🔑</tg-emoji>ចំនួនបន្ថែមស្តុកថ្មី បរិមាណ៖ Key(s): <b>{added}</b>
━━━━━━━━━━━━━━━━━━━━━
<tg-emoji emoji-id="6005570495603282482">⚡</tg-emoji>រួចរាល់សម្រាប់ទិញឥឡូវនេះ!
<tg-emoji emoji-id="6102563003314479651">✅</tg-emoji> ចុចប៊ូតុង <tg-emoji emoji-id="6147439566107186310">🛒</tg-emoji> <b>BUY NOW</b> ខាងក្រោមដើម្បីទិញ៖"""
    kb = InlineKeyboardMarkup(inline_keyboard=[[IBtn(text="BUY NOW", callback_data=f"sel_item_{item_id}", style="success", icon_custom_emoji_id="6195203351945158669")]])
    users = execute_db('SELECT id FROM users', fetchall=True)
    for u in users:
        try: await bot.send_message(u[0], render_clean_text(alert), reply_markup=kb)
        except: pass

# --- BROADCAST ---


@dp.callback_query(F.data == "adm_broadcast")
async def adm_broadcast(call: CallbackQuery, state: FSMContext):
    try: await call.answer()
    except Exception: pass
    await state.update_data(broadcast_queue=[])
    await state.set_state(AdminBroadcast.msg)
    txt = (
        "📢 <b>Broadcast</b>\n\n"
        "សូមអ្នកវាយសារដែលចង់ធ្ញើទៅ Customer បស់អ្នកមក៖ video / photo / voice / gif / file \n"
        "អតិបរមា 20 \n\n"
        "❌ចុច /cancel ដើម្បីបោះបង់\n"
        "✅ ចុច /done ដើម្បីធ្ញើសារទៅយកមង"
    )
    await call.message.edit_text(txt, reply_markup=cancel_inline())


@dp.message(AdminBroadcast.msg, Command("cancel"))
async def broadcast_cancel_cmd(msg: Message, state: FSMContext):
    await state.clear()
    await msg.answer("❌ បានបោះបង់ការ Broadcast រួចរាល់!", reply_markup=admin_back_inline("back_admin"))


@dp.message(AdminBroadcast.msg, Command("done"))
async def broadcast_done_cmd(msg: Message, state: FSMContext, bot: Bot):
    data = await state.get_data()
    queue = data.get("broadcast_queue", [])
    if not queue:
        return await msg.answer("⚠️ មិនទាន់មានសារសម្រាប់ផ្ញើទេ! សូមផ្ញើសារសិន ឬចុច /cancel ដើម្បីបោះបង់។")
    users = execute_db('SELECT id FROM users', fetchall=True) or []
    success, fail = 0, 0
    await msg.answer(f"⏳ កំពុងផ្ញើសារចំនួន {len(queue)} ទៅកាន់ {len(users)} នាក់...")
    for u in users:
        u_ok = False
        for item in queue:
            try:
                t = item["type"]
                if t == "text": await bot.send_message(u[0], item["content"])
                elif t == "photo": await bot.send_photo(u[0], item["file_id"], caption=item.get("caption"))
                elif t == "video": await bot.send_video(u[0], item["file_id"], caption=item.get("caption"))
                elif t == "animation": await bot.send_animation(u[0], item["file_id"], caption=item.get("caption"))
                elif t == "document": await bot.send_document(u[0], item["file_id"], caption=item.get("caption"))
                elif t == "audio": await bot.send_audio(u[0], item["file_id"], caption=item.get("caption"))
                elif t == "voice": await bot.send_voice(u[0], item["file_id"], caption=item.get("caption"))
                u_ok = True
            except Exception:
                pass
        if u_ok: success += 1
        else: fail += 1
        await asyncio.sleep(0.05)

    res_text = f"""<tg-emoji emoji-id="6100288912620528566">📊</tg-emoji> បានធ្ញើចំនួន <b>{success+fail}</b> នាក់ \n- <tg-emoji emoji-id="6102563003314479651">✅</tg-emoji> ជោគជ័យចំនួន <b>{success}</b> នាក់ \n- <tg-emoji emoji-id="6102914615107133393">❌</tg-emoji> បរាជ័យ <b>{fail}</b> នាក់"""
    await msg.answer(res_text, reply_markup=admin_back_inline("back_admin"))
    await state.clear()


@dp.message(AdminBroadcast.msg)
async def queue_broadcast_item(msg: Message, state: FSMContext):
    data = await state.get_data()
    queue = data.get("broadcast_queue", [])
    if len(queue) >= 20:
        return await msg.answer("⚠️ អតិបរមា 20 សារហើយ! សូមចុច /done ដើម្បីផ្ញើចេញ ឬ /cancel ដើម្បីបោះបង់។")
    cap = msg.html_text if (msg.caption or msg.text) else None
    if msg.photo: entry = {"type": "photo", "file_id": msg.photo[-1].file_id, "caption": cap}
    elif msg.video: entry = {"type": "video", "file_id": msg.video.file_id, "caption": cap}
    elif msg.animation: entry = {"type": "animation", "file_id": msg.animation.file_id, "caption": cap}
    elif msg.document: entry = {"type": "document", "file_id": msg.document.file_id, "caption": cap}
    elif msg.audio: entry = {"type": "audio", "file_id": msg.audio.file_id, "caption": cap}
    elif msg.voice: entry = {"type": "voice", "file_id": msg.voice.file_id, "caption": cap}
    elif msg.text: entry = {"type": "text", "content": msg.html_text}
    else: return await msg.answer("❌ មិនគាំទ្រទម្រង់នេះទេ!")
    queue.append(entry)
    await state.update_data(broadcast_queue=queue)
    await msg.answer(f"✅ បានបន្ថែម ({len(queue)}/20)។ ផ្ញើបន្ថែមទៀត ឬចុច /done ដើម្បីផ្ញើ ឬ /cancel ដើម្បីបោះបង់។")

# --- RESELLER & PRICE SETTINGS ---


@dp.callback_query(F.data == "adm_reseller")
async def adm_reseller(call: CallbackQuery):
    try: await call.answer()
    except Exception: pass
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="Add Reseller", callback_data="add_reseller", style="success", btn_key="add_reseller"), IBtn(text="Del Reseller", callback_data="del_reseller", style="danger", btn_key="del_reseller")],
        [IBtn(text="Add Reseller VIP", callback_data="add_reseller_vip", style="success", icon_custom_emoji_id="6314076231243404806", btn_key="add_reseller_vip"),
         IBtn(text="Del Reseller VIP", callback_data="del_reseller_vip", style="danger", icon_custom_emoji_id="5301240299085906131", btn_key="del_reseller_vip")],
        [IBtn(text="តម្លៃ ទូទៅ", callback_data="adm_set_price_normal", style="primary", btn_key="adm_set_price_normal"), IBtn(text="តម្លៃ Reseller", callback_data="adm_set_price_reseller", style="primary", btn_key="adm_set_price_reseller")],
        [IBtn(text="តម្លៃ Reseller VIP", callback_data="adm_set_price_vip", style="primary", icon_custom_emoji_id="6154233835002271015", btn_key="adm_set_price_vip")],
        [IBtn(text="បញ្ជី Reseller + VIP", callback_data="adm_list_resellers", style="primary", icon_custom_emoji_id="6154222749691679144", btn_key="adm_list_resellers")],
        [IBtn(text="Admin ID", callback_data="adm_manage_perms", style="primary", btn_key="adm_manage_perms")],
        [IBtn(text="Back", callback_data="back_admin", style="danger", icon_custom_emoji_id="6035130900075777681")]
    ])
    await call.message.edit_text("👥 <b>គ្រប់គ្រង Reseller & VIP</b>", reply_markup=kb)
    await call.answer()


# ====================================================================================================
# [ 📋 បញ្ជី RESELLER + VIP ទាំងអស់ & CLEAR DATA ]
# ====================================================================================================


@dp.callback_query(F.data == "adm_list_resellers")
async def adm_list_resellers_handler(call: CallbackQuery):
    try: await call.answer()
    except Exception: pass
    
    vip_users = execute_db("SELECT id, username, first_name FROM users WHERE is_reseller_vip = 1", fetchall=True) or []
    normal_users = execute_db("SELECT id, username, first_name FROM users WHERE is_reseller = 1 AND (is_reseller_vip = 0 OR is_reseller_vip IS NULL)", fetchall=True) or []
    
    vip_lines = []
    if vip_users:
        for u in vip_users:
            uid = u[0]
            uname = f"@{u[1]}" if u[1] else (u[2] or f"User_{uid}")
            res = execute_db("SELECT COUNT(id), COALESCE(SUM(qty), 0), COALESCE(SUM(total_price), 0) FROM orders WHERE user_id=?", (uid,), fetch=True)
            t_orders = res[0] if res else 0
            t_qty = res[1] if res else 0
            t_price = res[2] if res else 0.0
            vip_lines.append(f"• {uname} (ID: <code>{uid}</code>) ➔ យកទំនិញទៅលក់សរុប: {t_qty} ({t_orders} ដង | ${t_price:.2f})")
    else:
        vip_lines.append("• (មិនទាន់មានទិន្នន័យ Reseller VIP ទេ)")
        
    norm_lines = []
    if normal_users:
        for u in normal_users:
            uid = u[0]
            uname = f"@{u[1]}" if u[1] else (u[2] or f"User_{uid}")
            res = execute_db("SELECT COUNT(id), COALESCE(SUM(qty), 0), COALESCE(SUM(total_price), 0) FROM orders WHERE user_id=?", (uid,), fetch=True)
            t_orders = res[0] if res else 0
            t_qty = res[1] if res else 0
            t_price = res[2] if res else 0.0
            norm_lines.append(f"• {uname} (ID: <code>{uid}</code>) ➔ យកទំនិញទៅលក់សរុប: {t_qty} ({t_orders} ដង | ${t_price:.2f})")
    else:
        norm_lines.append("• (មិនទាន់មានទិន្នន័យ Reseller ធម្មតាទេ)")
        
    text = f"""<tg-emoji emoji-id="6154222749691679144">📋</tg-emoji> <b>បញ្ជី Reseller + VIP ទាំងអស់ !</b>
———————————————————————
👱‍♂️ <b>Reseller អ្នកលក់បន្ត VIP៖</b>
{chr(10).join(vip_lines)}
———————————————————————
👤 <b>Reseller ធម្មតាអ្នកលក់បន្ត៖</b>
{chr(10).join(norm_lines)}
———————————————————————
👉 <i>សូមចុចប៊ូតុងខាងក្រោមដើម្បីឃ្លាសារចាស់ៗ!</i>"""

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="Clear ទិន្នន័យ Reseller VIP", callback_data="clear_reseller_vip", style="danger", icon_custom_emoji_id="6176808917549453468")],
        [IBtn(text="Clear ទិន្នន័យ Reseller ធម្មតា", callback_data="clear_reseller_normal", style="danger", icon_custom_emoji_id="6176808917549453468")],
        [IBtn(text="ត្រលប់", callback_data="adm_reseller", style="danger", icon_custom_emoji_id="5253997076169115797")]
    ])
    rendered = render_clean_text(text)
    try:
        await call.message.edit_text(rendered, reply_markup=kb)
    except Exception:
        try:
            await call.message.answer(rendered, reply_markup=kb)
        except Exception:
            plain = re.sub(r'<[^>]+>', '', rendered)
            await call.message.answer(plain, reply_markup=kb, parse_mode=None)


@dp.callback_query(F.data == "clear_reseller_vip")
async def clear_reseller_vip_handler(call: CallbackQuery):
    execute_db("UPDATE users SET is_reseller_vip = 0 WHERE is_reseller_vip = 1")
    await call.answer("✅ បាន Clear ទិន្នន័យ Reseller VIP រួចរាល់!", show_alert=True)
    await adm_list_resellers_handler(call)


@dp.callback_query(F.data == "clear_reseller_normal")
async def clear_reseller_normal_handler(call: CallbackQuery):
    execute_db("UPDATE users SET is_reseller = 0 WHERE is_reseller = 1 AND (is_reseller_vip = 0 OR is_reseller_vip IS NULL)")
    await call.answer("✅ បាន Clear ទិន្នន័យ Reseller ធម្មតា រួចរាល់!", show_alert=True)
    await adm_list_resellers_handler(call)


@dp.callback_query(F.data == "add_reseller_vip")
async def add_reseller_vip_st(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("👑 <b>បញ្ចូល ID របស់ User ដែលចង់ដាក់ជា Reseller VIP៖</b>", reply_markup=cancel_inline())
    await state.set_state(AdminReseller.add_vip_id)
    await call.answer()


@dp.message(AdminReseller.add_vip_id)
async def add_reseller_vip_save(msg: Message, state: FSMContext):
    try:
        uid = int(msg.text.strip())
        execute_db('INSERT OR IGNORE INTO users (id, is_reseller, is_reseller_vip) VALUES (?, 1, 1)', (uid,))
        execute_db('UPDATE users SET is_reseller=1, is_reseller_vip=1 WHERE id=?', (uid,))
        await msg.answer("✅ <b>បានបន្ថែម Reseller VIP ជោគជ័យ!</b>\nឥឡូវនេះ User នេះនឹងមើលឃើញ និងទិញក្នុងតម្លៃ Reseller VIP។", reply_markup=admin_back_inline("adm_reseller"))
    except:
        await msg.answer("❌ ID មិនត្រឹមត្រូវ! សូមផ្ញើជាលេខ Telegram ID។", reply_markup=cancel_inline())
        return
    await state.clear()


@dp.callback_query(F.data == "del_reseller_vip")
async def del_reseller_vip_st(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("❌ <b>បញ្ចូល ID របស់ User ដែលចង់ដកពី Reseller VIP៖</b>", reply_markup=cancel_inline())
    await state.set_state(AdminReseller.del_vip_id)
    await call.answer()


@dp.message(AdminReseller.del_vip_id)
async def del_reseller_vip_save(msg: Message, state: FSMContext):
    try:
        uid = int(msg.text.strip())
        execute_db('UPDATE users SET is_reseller=0, is_reseller_vip=0 WHERE id=?', (uid,))
        await msg.answer("✅ <b>បានដកពី Reseller VIP ជោគជ័យ!</b>\nUser នេះនឹងត្រឡប់ទៅមើលឃើញតម្លៃទូទៅធម្មតាវិញ។", reply_markup=admin_back_inline("adm_reseller"))
    except:
        await msg.answer("❌ ID មិនត្រឹមត្រូវ! សូមផ្ញើជាលេខ Telegram ID។", reply_markup=cancel_inline())
        return
    await state.clear()


@dp.callback_query(F.data == "adm_set_price_normal")
async def set_price_normal(call: CallbackQuery):
    items = execute_db('SELECT items.id, items.name, items.price, categories.name, items.icon FROM items JOIN categories ON items.cat_id = categories.id ORDER BY categories.id, items.id', fetchall=True)
    kb = [[IBtn(text=f"{i[3]} - {i[1]} (${float(i[2] or 0):.2f})", callback_data=f"setpn_{i[0]}", style="primary", icon_custom_emoji_id=i[4])] for i in items]
    kb.append([IBtn(text="Back", callback_data="adm_reseller", style="danger", icon_custom_emoji_id="6035130900075777681")])
    await call.message.edit_text("ជ្រើសរើសទំនិញដើម្បីកែប្រែ តម្លៃទូទៅ:", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))
    await call.answer()


@dp.callback_query(F.data == "adm_set_price_reseller")
async def set_price_reseller(call: CallbackQuery):
    items = execute_db('SELECT items.id, items.name, items.reseller_price, categories.name, items.icon FROM items JOIN categories ON items.cat_id = categories.id ORDER BY categories.id, items.id', fetchall=True)
    kb = [[IBtn(text=f"{i[3]} - {i[1]} (${float(i[2] or 0):.2f})", callback_data=f"setpr_{i[0]}", style="primary", icon_custom_emoji_id=i[4])] for i in items]
    kb.append([IBtn(text="Back", callback_data="adm_reseller", style="danger", icon_custom_emoji_id="6035130900075777681")])
    await call.message.edit_text("ជ្រើសរើសទំនិញដើម្បីកែប្រែ តម្លៃ Reseller:", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))
    await call.answer()


@dp.callback_query(F.data == "adm_set_price_vip")
async def set_price_vip(call: CallbackQuery):
    items = execute_db('SELECT items.id, items.name, items.reseller_vip_price, categories.name, items.icon FROM items JOIN categories ON items.cat_id = categories.id ORDER BY categories.id, items.id', fetchall=True)
    kb = [[IBtn(text=f"{i[3]} - {i[1]} (${float(i[2] or 0):.2f})", callback_data=f"setpv_{i[0]}", style="primary", icon_custom_emoji_id=i[4])] for i in items]
    kb.append([IBtn(text="Back", callback_data="adm_reseller", style="danger", icon_custom_emoji_id="6035130900075777681")])
    await call.message.edit_text("👑 <b>ជ្រើសរើសទំនិញដើម្បីកែប្រែ តម្លៃ Reseller VIP:</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))
    await call.answer()


@dp.callback_query(F.data.startswith("setpn_") | F.data.startswith("setpr_") | F.data.startswith("setpv_"))
async def ask_new_price(call: CallbackQuery, state: FSMContext):
    parts = call.data.split("_")
    item_id = int(parts[1])
    if parts[0] == "setpn": p_type = "normal"
    elif parts[0] == "setpr": p_type = "reseller"
    else: p_type = "vip"
    await state.update_data(edit_item_id=item_id, edit_price_type=p_type)
    await call.message.edit_text(f"វាយបញ្ចូលតម្លៃថ្មី (ជាលេខ USD):", reply_markup=cancel_inline())
    await state.set_state(AdminEditPrice.new_price)
    await call.answer()


@dp.message(AdminEditPrice.new_price)
async def save_new_price(msg: Message, state: FSMContext, bot: Bot):
    try:
        price = float(msg.text)
        data = await state.get_data()
        item_id, p_type = data['edit_item_id'], data['edit_price_type']
        
        old_item = execute_db('SELECT name, price, reseller_price, cat_id, reseller_vip_price FROM items WHERE id=?', (item_id,), fetch=True)
        if p_type == "normal":
            old_price = old_item[1]
            execute_db('UPDATE items SET price=? WHERE id=?', (price, item_id))
        elif p_type == "reseller":
            old_price = old_item[2]
            execute_db('UPDATE items SET reseller_price=? WHERE id=?', (price, item_id))
        else: # vip
            old_price = old_item[4] if (len(old_item) > 4 and old_item[4]) else 0.0
            execute_db('UPDATE items SET reseller_vip_price=? WHERE id=?', (price, item_id))
            
        cat_name = execute_db('SELECT name FROM categories WHERE id=?', (old_item[3],), fetch=True)[0]
        stock_count = execute_db('SELECT COUNT(*) FROM stock WHERE item_id=? AND is_sold=0', (item_id,), fetch=True)[0]

        await msg.answer("✅ កែប្រែតម្លៃជោគជ័យ និងបានជូនដំណឹងដល់ User រួចរាល់!", reply_markup=admin_back_inline("adm_reseller"))
        await state.clear()
        
        tag_str = " (VIP)" if p_type == "vip" else (" (Reseller)" if p_type == "reseller" else "")
        alert = f"""<tg-emoji emoji-id=\"6269366244462301331\">📦</tg-emoji> <b>ទំនិញបានបញ្ចុះតម្លៃហើយ{tag_str} !</b>
━━━━━━━━━━━━━━━━━━━━
- ផលលិតផល : <b>{cat_name}</b>
- កញ្ចប់ : <b>{old_item[0]}</b>
- តម្លៃចាស់ : <b>${old_price:.2f}</b>
- តម្លៃថ្មី : <b>${price:.2f}</b>
- ស្តុកនៅសល់ : <b>{stock_count}</b>
━━━━━━━━━━━━━━━━━━━━
<tg-emoji emoji-id=\"5832229652805985405\">🔥</tg-emoji> រួសរាន់ឡើងទាន់តម្លៃនៅធូថ្លៃ
<tg-emoji emoji-id=\"6071226041454564573\">👉</tg-emoji>សូមបងចុចបូតុង <tg-emoji emoji-id=\"5312361253610475399\">🛒</tg-emoji> <b>BUY NOW</b> ដើម្បីទិញ <tg-emoji emoji-id=\"5231102735817918643\">✨</tg-emoji>"""

        kb = InlineKeyboardMarkup(inline_keyboard=[[IBtn(text="Buy Now / ទិញឥឡូវនេះ", callback_data="buy_now_direct", style="primary", icon_custom_emoji_id="5445146945024720188")]])
        users = execute_db('SELECT id, is_reseller, is_reseller_vip FROM users', fetchall=True)
        for u in users:
            if p_type == "vip" and (len(u) < 3 or u[2] != 1): continue
            elif p_type == "reseller" and u[1] == 0: continue 
            try: await bot.send_message(u[0], alert, reply_markup=kb)
            except: pass
            await asyncio.sleep(0.05)
    except: await msg.answer("❌ សូមវាយជាលេខត្រឹមត្រូវ!", reply_markup=cancel_inline())


@dp.callback_query(F.data == "add_reseller")
async def add_reseller_st(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("បញ្ចូល ID របស់ User ដែលចង់ដាក់ជា Reseller:", reply_markup=cancel_inline())
    await state.set_state(AdminReseller.add_id)
    await call.answer()


@dp.message(AdminReseller.add_id)
async def add_reseller_save(msg: Message, state: FSMContext):
    try:
        uid = int(msg.text)
        execute_db('INSERT OR IGNORE INTO users (id, is_reseller) VALUES (?, 1)', (uid,))
        execute_db('UPDATE users SET is_reseller=1 WHERE id=?', (uid,))
        await msg.answer("✅ ជោគជ័យ!")
    except: pass
    await state.clear()


@dp.callback_query(F.data == "del_reseller")
async def del_reseller_st(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("បញ្ចូល ID របស់ User ដែលចង់ដកពី Reseller:", reply_markup=cancel_inline())
    await state.set_state(AdminReseller.del_id)
    await call.answer()


@dp.message(AdminReseller.del_id)
async def del_reseller_save(msg: Message, state: FSMContext):
    try:
        execute_db('UPDATE users SET is_reseller=0 WHERE id=?', (int(msg.text),))
        await msg.answer("✅ ជោគជ័យ!")
    except: pass
    await state.clear()

# --- ADMIN PERMISSIONS ---


@dp.callback_query(F.data == "adm_manage_perms")
async def adm_manage_perms_handler(call: CallbackQuery):
    owner_id = get_current_owner()
    admins = execute_db('SELECT id, first_name FROM users WHERE is_admin=1 AND (id == ? OR is_admin=1)', (owner_id,), fetchall=True)
    text = "👑 <b>បញ្ជី ADMIN IDs បច្ចុប្បន្ន ៖</b>\n"
    for i, a in enumerate(admins, 1): text += f"{i}. <code>{a[0]}</code> | {a[1] or 'Unknown'}\n"
    text += "\n👉 <i>លោកអ្នកអាចបន្ថែម ID ថ្មី ឬលុប ID ចាស់បាន៖</i>"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn("បន្ថែម Admin ថ្មី", "add_admin_perm", style="success", icon_custom_emoji_id="6033108709213736873")],
        [IBtn("លុប Admin ID", "del_admin_perm", style="danger", icon_custom_emoji_id="5891207662678317861")],
        [IBtn("Back", "adm_reseller", style="danger", icon_custom_emoji_id="6035130900075777681")]
    ])
    await call.message.edit_text(text, reply_markup=kb)
    await call.answer()


@dp.callback_query(F.data == "add_admin_perm")
async def add_admin_perm_handler(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("➕ សូមផ្ញើ Telegram User ID របស់ Admin ថ្មី៖", reply_markup=cancel_inline())
    await state.set_state(AdminReseller.add_admin)
    await call.answer()


@dp.message(AdminReseller.add_admin)
async def process_add_admin(msg: Message, state: FSMContext):
    try:
        uid = int(msg.text)
        execute_db('INSERT OR IGNORE INTO users (id, is_admin) VALUES (?, 1)', (uid,))
        execute_db('UPDATE users SET is_admin=1 WHERE id=?', (uid,))
        await msg.answer("✅ បានបន្ថែម Admin ជោគជ័យ!")
    except: pass
    await state.clear()


@dp.callback_query(F.data == "del_admin_perm")
async def del_admin_perm_handler(call: CallbackQuery):
    owner_id = get_current_owner()
    admins = execute_db('SELECT id, first_name FROM users WHERE is_admin=1 AND id != ?', (owner_id,), fetchall=True)
    kb = [[IBtn(text=f"ដក {a[1] or str(a[0])} ({a[0]})", callback_data=f"deladm_{a[0]}", style="danger")] for a in admins]
    kb.append([IBtn(text="Back", callback_data="adm_manage_perms", style="primary", icon_custom_emoji_id="6035130900075777681")])
    await call.message.edit_text("ជ្រើសរើស Admin ដើម្បីដកសិទ្ធិ:", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))
    await call.answer()


@dp.callback_query(F.data.startswith("deladm_"))
async def process_del_admin(call: CallbackQuery):
    uid = int(call.data.split("_")[1])
    execute_db('UPDATE users SET is_admin=0 WHERE id=?', (uid,))
    await call.answer("✅ បានលុបសិទ្ធិ Admin ជោគជ័យ!", show_alert=True)
    await del_admin_perm_handler(call)

# --- SET CHANNEL / GROUP វិក្កយប័ត្រ ---


@dp.callback_query(F.data == "adm_channel")
async def adm_channel(call: CallbackQuery, state: FSMContext):
    try: await call.answer()
    except Exception: pass
    await state.clear()

    u_id = get_setting("channel_user_id") or get_setting("channel_id") or ""
    u_lbl = get_setting("channel_user_label") or ""
    r_id = get_setting("channel_reseller_id") or ""
    r_lbl = get_setting("channel_reseller_label") or ""

    u_disp = f"<code>{u_id}</code> ({escape_html(u_lbl)})" if u_id else "<i>មិនទាន់កំណត់</i>"
    r_disp = f"<code>{r_id}</code> ({escape_html(r_lbl)})" if r_id else "<i>មិនទាន់កំណត់</i>"

    text = f"""<tg-emoji emoji-id="5413879192267805083">📢</tg-emoji> <b>ការកំណត់គ្រុប ឬ ឆានែល ពេលគេទិញលូតវិក្កយប័ត្រការបព្ជាទិញទៅ</b>
━━━━━━━━━━━━━━━━━━━━ 
📦 <b>Group / Chanel Orders User :</b> {u_disp}
🏷 <b>Group / Channel Order Reseller :</b> {r_disp}
━━━━━━━━━━━━━━━━━━━━"""

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="Add Group / Chanel", callback_data="adm_ch_add_menu", style="success", icon_custom_emoji_id="5447224884562263112", btn_key="adm_ch_add_menu")],
        [IBtn(text="Del Group / Chanel", callback_data="adm_ch_del_menu", style="danger", icon_custom_emoji_id="5447155993286832278", btn_key="adm_ch_del_menu")],
        [IBtn(text="Back", callback_data="back_admin", style="danger", icon_custom_emoji_id="5445283164207479914")]
    ])
    await call.message.edit_text(render_clean_text(text), reply_markup=kb)


@dp.callback_query(F.data == "adm_ch_add_menu")
async def adm_ch_add_menu_handler(call: CallbackQuery):
    try: await call.answer()
    except Exception: pass
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="order User", callback_data="adm_ch_set_user", style="primary", btn_key="adm_ch_set_user")],
        [IBtn(text="order Reseller", callback_data="adm_ch_set_reseller", style="primary", btn_key="adm_ch_set_reseller")],
        [IBtn(text="Back", callback_data="adm_channel", style="danger", icon_custom_emoji_id="5445283164207479914")]
    ])
    await call.message.edit_text("➕ <b>តើអ្នកចង់ Add Group / Chanel សម្រាប់សារវិក្កយប័ត្រមួយណា?</b>", reply_markup=kb)


@dp.callback_query(F.data.in_(["adm_ch_set_user", "adm_ch_set_reseller"]))
async def adm_ch_prompt_input(call: CallbackQuery, state: FSMContext):
    try: await call.answer()
    except Exception: pass
    target = "reseller" if call.data == "adm_ch_set_reseller" else "user"
    await state.update_data(target_type=target)
    await state.set_state(AdminChannel.channel_id)
    label = "Order Reseller" if target == "reseller" else "Orders User"
    await call.message.edit_text(
        f"🔔 <b>សូមបញ្ចូល Username ឬ ID Group / Channel សម្រាប់ {label}</b>\n"
        f"<i>(ឧ. <code>@mychannel</code> ឬ <code>-1001234567890</code> — ត្រូវដាក់ Bot ជា Admin ក្នុងគ្រុប/ឆានែលជាមុនសិន)</i>",
        reply_markup=cancel_inline()
    )


@dp.message(AdminChannel.channel_id)
async def save_channel(msg: Message, state: FSMContext, bot: Bot):
    raw = (msg.text or "").strip()
    if not raw:
        return await msg.answer("❌ សូមបញ្ចូល Username ឬ ID ត្រឹមត្រូវ!", reply_markup=cancel_inline())
    data = await state.get_data()
    target = data.get("target_type", "user")

    chat_val = raw
    if not raw.lstrip("-").isdigit():
        if raw.startswith("https://t.me/") or raw.startswith("http://t.me/"):
            chat_val = "@" + raw.split("/")[-1].lstrip("@")
        elif not raw.startswith("@"):
            chat_val = "@" + raw

    chat_id_to_save = chat_val
    chat_label = chat_val
    try:
        ch = await bot.get_chat(chat_val)
        chat_id_to_save = str(ch.id)
        if ch.username:
            chat_label = f"@{ch.username}"
        elif ch.title:
            chat_label = ch.title
    except Exception:
        pass

    if target == "reseller":
        execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('channel_reseller_id', str(chat_id_to_save)))
        execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('channel_reseller_label', str(chat_label)))
    else:
        execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('channel_user_id', str(chat_id_to_save)))
        execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('channel_user_label', str(chat_label)))
        execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('channel_id', str(chat_id_to_save)))

    await state.clear()
    await msg.answer(
        f"✅ <b>បានកំណត់ Group / Channel ជោគជ័យ!</b>\n📌 ID: <code>{escape_html(str(chat_id_to_save))}</code> ({escape_html(str(chat_label))})",
        reply_markup=admin_back_inline("adm_channel", "Back")
    )


@dp.callback_query(F.data == "adm_ch_del_menu")
async def adm_ch_del_menu_handler(call: CallbackQuery):
    try: await call.answer()
    except Exception: pass
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="លុប Order User", callback_data="adm_ch_del_user", style="danger")],
        [IBtn(text="លុប Order Reseller", callback_data="adm_ch_del_reseller", style="danger")],
        [IBtn(text="Back", callback_data="adm_channel", style="primary", icon_custom_emoji_id="5445283164207479914")]
    ])
    await call.message.edit_text("🗑 <b>តើអ្នកចង់លុបឆានែល/គ្រុបមួយណាចេញ?</b>", reply_markup=kb)


@dp.callback_query(F.data.in_(["adm_ch_del_user", "adm_ch_del_reseller"]))
async def adm_ch_del_exec(call: CallbackQuery):
    if call.data == "adm_ch_del_reseller":
        execute_db("DELETE FROM settings WHERE key IN ('channel_reseller_id', 'channel_reseller_label')")
        await call.answer("✅ បានលុប Order Reseller រួចរាល់!", show_alert=True)
    else:
        execute_db("DELETE FROM settings WHERE key IN ('channel_user_id', 'channel_user_label', 'channel_id')")
        await call.answer("✅ បានលុប Order User រួចរាល់!", show_alert=True)
    await adm_channel(call, FSMContext) if False else await adm_channel_refresh(call)


async def adm_channel_refresh(call: CallbackQuery):
    u_id = get_setting("channel_user_id") or get_setting("channel_id") or ""
    u_lbl = get_setting("channel_user_label") or ""
    r_id = get_setting("channel_reseller_id") or ""
    r_lbl = get_setting("channel_reseller_label") or ""
    u_disp = f"<code>{u_id}</code> ({escape_html(u_lbl)})" if u_id else "<i>មិនទាន់កំណត់</i>"
    r_disp = f"<code>{r_id}</code> ({escape_html(r_lbl)})" if r_id else "<i>មិនទាន់កំណត់</i>"
    text = f"""<tg-emoji emoji-id="5413879192267805083">📢</tg-emoji> <b>ការកំណត់គ្រុប ឬ ឆានែល ពេលគេទិញលូតវិក្កយប័ត្រការបព្ជាទិញទៅ</b>
━━━━━━━━━━━━━━━━━━━━ 
📦 <b>Group / Chanel Orders User :</b> {u_disp}
🏷 <b>Group / Channel Order Reseller :</b> {r_disp}
━━━━━━━━━━━━━━━━━━━━"""
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="Add Group / Chanel", callback_data="adm_ch_add_menu", style="success", icon_custom_emoji_id="5447224884562263112", btn_key="adm_ch_add_menu")],
        [IBtn(text="Del Group / Chanel", callback_data="adm_ch_del_menu", style="danger", icon_custom_emoji_id="5447155993286832278", btn_key="adm_ch_del_menu")],
        [IBtn(text="Back", callback_data="back_admin", style="danger", icon_custom_emoji_id="5445283164207479914")]
    ])
    await call.message.edit_text(render_clean_text(text), reply_markup=kb)

# --- START MEDIA ---


@dp.callback_query(F.data == "adm_start_media")
async def adm_start_media(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("ផ្ញើ វីដេអូ ឬ រូបភាព សម្រាប់ /start (ឬវាយពាក្យ 'del' ដើម្បីលុប):", reply_markup=cancel_inline())
    await state.set_state(AdminStartMedia.media)
    await call.answer()


@dp.message(AdminStartMedia.media)
async def save_start_media(msg: Message, state: FSMContext):
    if msg.text and msg.text.lower() == 'del': execute_db('DELETE FROM settings WHERE key=?', ('start_media',))
    elif msg.photo: execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('start_media', f"photo:{msg.photo[-1].file_id}"))
    elif msg.video: execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('start_media', f"video:{msg.video.file_id}"))
    await msg.answer("✅ កំណត់ជោគជ័យ!")
    await state.clear()


@dp.callback_query(F.data == "cancel_action")
async def cancel_action_handler(call: CallbackQuery, state: FSMContext):
    await state.clear()
    try: await call.message.edit_text("❌ បានបោះបង់ការប្រតិបត្តិការរូចរាល់!")
    except:
        try: await call.message.delete()
        except: pass
    await call.answer("❌ បានបោះបង់", show_alert=True)

# ====================================================================================================
# [ 🎨 STYLE COLOR & 🎭 PREMIUM EMOJI MANAGER (ALL BUTTONS, PRODUCTS, PACKAGES) ]
# ====================================================================================================

STATIC_STYLE_EMOJI_ITEMS = [
    # Admin Main Menu (New Names)
    ("btn", "manage_products", "Admin: Manage Product", "primary", "5312361253610475399"),
    ("btn", "stock_hub", "Admin: Manage Add Key", "success", "5447479640547428304"),
    ("btn", "reseller", "Admin: Manager Reseller", "primary", "6136265963873511020"),
    ("btn", "settings", "Admin: Manage Setting", "primary", "6151986639393531426"),
    ("btn", "broadcast", "Admin: Broadcast", "primary", "5260268501515377807"),
    ("btn", "channel", "Admin: Add Group", "primary", "5445221832074483553"),
    ("btn", "content_setting", "Admin: Bot Content Setting", "primary", "6138899547625102613"),
    ("btn", "clone_bot", "Admin: Clone Bot", "primary", "5364125616801073577"),
    ("btn", "back_to_start", "Admin: ត្រលប់ទៅបូតុងភ្ញៀវ", "danger", "5253997076169115797"),

    # Manage Product Submenu
    ("btn", "adm_add_cat", "Product: Create Product", "success", "5445146945024720188"),
    ("btn", "adm_add_item", "Product: Add Plan", "success", "5447253390260207116"),
    ("btn", "adm_del_cat", "Product: Del Product", "danger", "5258130763148172425"),
    ("btn", "adm_del_item", "Product: Del Plan", "danger", "5258215635996908355"),
    ("btn", "adm_add_cat_desc", "Product: Add Text ( Product )", "primary", "5444988177263654261"),
    ("btn", "adm_del_cat_desc", "Product: del Text ( Product )", "danger", "5447385112612208213"),
    ("btn", "adm_rename_cat", "Product: Edit Product", "primary", "5445128296276718145"),
    ("btn", "adm_rename_item", "Product: Edit Plan", "primary", "5445128296276718145"),
    ("btn", "adm_add_cat_media", "Product: ដាក់វីដេអូ (Category)", "primary", None),
    ("btn", "adm_del_cat_media", "Product: លុបវីដេអូ/រូបភាព", "danger", None),
    ("btn", "adm_add_post_media", "Product: add File / link ពេលទិញរួច", "primary", None),
    ("btn", "adm_del_post_media", "Product: Del file / link ពេលទិញរួច", "danger", None),
    ("btn", "adm_toggle_cat_status", "Product: បិទ/បើកមុខងា", "primary", None),

    # Manage Add Key Submenu
    ("btn", "adm_manage_stock", "Stock: Add Stock / ដោយដៃ", "success", "5444908424015934570"),
    ("btn", "adm_view_stock", "Stock: មើលស្តុក", "primary", "5447607759421863856"),
    ("btn", "addstk", "Stock: Add Key", "success", "5397916757333654639"),
    ("btn", "dlstk", "Stock: ទាញយក", "primary", "5307746710682869587"),
    ("btn", "clrstk", "Stock: ដក Key", "danger", "5258130763148172425"),
    ("btn", "addinf", "Stock: អេតស្តុកមិនចេះអស់", "primary", "5447387942995655277"),

    # Manager Reseller Submenu
    ("btn", "add_reseller", "Reseller: Add Reseller", "success", None),
    ("btn", "del_reseller", "Reseller: Del Reseller", "danger", None),
    ("btn", "add_reseller_vip", "Reseller: Add Reseller VIP", "success", "6314076231243404806"),
    ("btn", "del_reseller_vip", "Reseller: Del Reseller VIP", "danger", "5301240299085906131"),
    ("btn", "adm_set_price_normal", "Reseller: តម្លៃ ទូទៅ", "primary", None),
    ("btn", "adm_set_price_reseller", "Reseller: តម្លៃ Reseller", "primary", None),
    ("btn", "adm_set_price_vip", "Reseller: តម្លៃ Reseller VIP", "primary", "6154233835002271015"),
    ("btn", "adm_list_resellers", "Reseller: បញ្ជី Reseller + VIP", "primary", "6154222749691679144"),
    ("btn", "adm_manage_perms", "Reseller: Admin ID", "primary", None),

    # Add Group Submenu
    ("btn", "adm_ch_add_menu", "Group: Add Group / Chanel", "success", "5447224884562263112"),
    ("btn", "adm_ch_del_menu", "Group: Del Group / Chanel", "danger", "5447155993286832278"),
    ("btn", "adm_ch_set_user", "Group: order User", "primary", None),
    ("btn", "adm_ch_set_reseller", "Group: order Reseller", "primary", None),

    # Bot Content Setting Submenu
    ("btn", "adm_edit_start_text", "Content: Edit Welcome", "primary", "5445373981290952548"),
    ("btn", "adm_set_start_media", "Content: Upload Video / Photo / GIFs", "primary", "5445373981290952548"),
    ("btn", "adm_del_start_media", "Content: Del Video / Photo / GiFs", "danger", "5445373981290952548"),

    # Manage Setting & Payment Giveway
    ("btn", "adm_users_list", "Setting: User", "primary", None),
    ("btn", "adm_ban_list", "Setting: Ban User", "danger", None),
    ("btn", "adm_unban_list", "Setting: Unban User", "success", None),
    ("btn", "adm_payment_gateway", "Setting: Payment Giveway", "primary", "6197497289682985804"),
    ("btn", "adm_style_color", "Setting: Style Color", "primary", "5335054400513649848"),
    ("btn", "adm_prem_emoji_mgr", "Setting: Premium Emoji", "primary", "6314076231243404806"),
    ("btn", "adm_edit_contact_url", "Setting: Edit Contact Admin", "primary", "6154233835002271015"),
    ("btn", "adm_aba_settings", "Payment: Setting Payment ABA", "primary", "6316599954026535998"),
    ("btn", "adm_khqrpay_settings", "Payment: Setting ABA (khqrpay.site)", "primary", "6316599954026535998"),
    ("btn", "adm_raksmeypay_settings", "Payment: Payment ABA Rakmaypay", "primary", "6316599954026535998"),
    ("btn", "adm_bakong_settings", "Payment: Setting Payment Bakong", "primary", "6095690437165586962"),
    ("btn", "adm_truemoney_settings", "Payment: Payment Truemony", "primary", "6197485379738674441"),
    ("btn", "adm_binance_settings", "Payment: Setting Binance Pay", "primary", "5793944030861598035"),

    # User Buttons
    ("btn", "buynow", "User: Buy Now / ទិញឥឡូវនេះ", "success", "5445146945024720188"),
    ("btn", "topup", "User: Top Up / បព្ចូាលទឹកប្រាក់", "primary", "5447579253723918909"),
    ("btn", "myorders", "User: My Orders", "primary", "5445023138297447592"),
    ("btn", "balance", "User: Balance / តុល្យភាព", "primary", "5444960062407732826"),
    ("btn", "contact", "User: Contact Admin", "success", "5445046442789999895"),
    ("btn", "adminpanel", "User: ADMIN PANEL", "danger", "5444869180899752137"),
    ("btn", "paybal", "User: Pay Balance", "success", "5444860552310457690"),
    ("btn", "abapay", "User: Pay with ABA", "primary", "6314519407443845610"),
    ("btn", "khqrpay", "User: Pay ABA (khqrpay)", "primary", "6314519407443845610"),
    ("btn", "raksmeypay", "User: Pay with ABA (RaksmeyPay)", "primary", "6314519407443845610"),
    ("btn", "bakongpay", "User: Pay with Bakong", "primary", "6095690437165586962"),
    ("btn", "truemoneypay", "User: Pay with Truemony", "primary", "6197485379738674441"),
    ("btn", "binancepay", "User: Pay Binance", "primary", "5793944030861598035"),
    ("btn", "khqr", "User: Pay with KHQR", "primary", "5422814644093868925"),
    ("btn", "custom_qty", "User: ចំនួនផ្ទាល់ខ្លួន", "primary", "5213305971891248967"),
    ("btn", "back_to_cat", "User: Back to Category", "danger", "5352759161945867747"),
]


def _get_all_customizable_entries():
    entries = []
    for kind, key, label, def_st, def_em in STATIC_STYLE_EMOJI_ITEMS:
        s_val = get_setting(f"btn_style_{key}")
        cur_st = None if s_val == "none" else (s_val if s_val in ("primary", "success", "danger") else def_st)
        e_val = get_setting(f"btn_emoji_{key}")
        cur_em = None if e_val == "none" else (e_val if e_val is not None else def_em)
        entries.append({"kind": kind, "id": key, "label": label, "style": cur_st, "emoji": cur_em})
    cats = execute_db("SELECT id, name, icon FROM categories ORDER BY id", fetchall=True) or []
    for cid, cname, cicon in cats:
        s_val = get_setting(f"cat_style_{cid}")
        cur_st = None if s_val == "none" else (s_val if s_val in ("primary", "success", "danger") else "primary")
        entries.append({"kind": "cat", "id": str(cid), "label": f"Product: {cname}", "style": cur_st, "emoji": cicon})
    items = execute_db("SELECT items.id, items.name, categories.name, items.icon FROM items JOIN categories ON items.cat_id=categories.id ORDER BY categories.id, items.id", fetchall=True) or []
    for iid, iname, cname, iicon in items:
        s_val = get_setting(f"item_style_{iid}")
        cur_st = None if s_val == "none" else (s_val if s_val in ("primary", "success", "danger") else "primary")
        entries.append({"kind": "item", "id": str(iid), "label": f"Plan: {cname} - {iname}", "style": cur_st, "emoji": iicon})
    return entries


@dp.callback_query(F.data == "adm_style_color")
@dp.callback_query(F.data.startswith("sc_page_"))
async def adm_style_color_handler(call: CallbackQuery):
    try: await call.answer()
    except Exception: pass
    page = int(call.data.replace("sc_page_", "")) if call.data.startswith("sc_page_") else 1
    entries = _get_all_customizable_entries()
    per_page = 20
    total_pages = max(1, (len(entries) + per_page - 1) // per_page)
    page = max(1, min(page, total_pages))
    chunk = entries[(page - 1) * per_page : page * per_page]

    rows = []
    for e in chunk:
        rows.append([IBtn(
            text=e["label"],
            callback_data=f"sc_pick_{e['kind']}_{e['id']}_{page}",
            style=e["style"],
            icon_custom_emoji_id=e["emoji"]
        )])
    if total_pages > 1:
        prev_p = page - 1 if page > 1 else total_pages
        next_p = page + 1 if page < total_pages else 1
        rows.append([
            IBtn(text="Prev", callback_data=f"sc_page_{prev_p}", style="primary"),
            IBtn(text=f"{page}/{total_pages}", callback_data="noop_keys", style="primary"),
            IBtn(text="Next", callback_data=f"sc_page_{next_p}", style="primary"),
        ])
    rows.append([IBtn(text="Back", callback_data="adm_settings", style="danger", icon_custom_emoji_id="6035130900075777681")])
    await call.message.edit_text(
        "🎨 <b>Style Color</b>\nសូមចុចលើមុខងារ ឬ ផលិតផល/កញ្ចប់ ណាមួយដើម្បីប្ដូរពណ៌ (Primary / Success / Danger / អត់ពណ៌)៖",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows)
    )


@dp.callback_query(F.data.startswith("sc_pick_"))
async def sc_pick_color_handler(call: CallbackQuery):
    try: await call.answer()
    except Exception: pass
    parts = call.data.split("_")
    # sc_pick_{kind}_{id}_{page}
    kind = parts[2]
    page = parts[-1]
    target_id = "_".join(parts[3:-1])
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="Primary", callback_data=f"sc_set_{kind}_{target_id}_primary_{page}", style="primary"),
         IBtn(text="Success", callback_data=f"sc_set_{kind}_{target_id}_success_{page}", style="success")],
        [IBtn(text="Danger", callback_data=f"sc_set_{kind}_{target_id}_danger_{page}", style="danger"),
         IBtn(text="អត់ពណ៌", callback_data=f"sc_set_{kind}_{target_id}_none_{page}")],
        [IBtn(text="Back", callback_data=f"sc_page_{page}", style="danger", icon_custom_emoji_id="6035130900075777681")]
    ])
    await call.message.edit_text("🎨 <b>សូមជ្រើសរើសពណ៌សម្រាប់ប៊ូតុងនេះ៖</b>", reply_markup=kb)


@dp.callback_query(F.data.startswith("sc_set_"))
async def sc_set_color_exec(call: CallbackQuery):
    parts = call.data.split("_")
    # sc_set_{kind}_{id}_{color}_{page}
    kind = parts[2]
    color = parts[-2]
    page = parts[-1]
    target_id = "_".join(parts[3:-2])
    if kind == "btn":
        s_key = f"btn_style_{target_id}"
    elif kind == "cat":
        s_key = f"cat_style_{target_id}"
    else:
        s_key = f"item_style_{target_id}"
    execute_db("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (s_key, color))
    await call.answer(f"✅ បានប្ដូរពណ៌ទៅជា {color}!", show_alert=True)
    call.data = f"sc_page_{page}"
    await adm_style_color_handler(call)


@dp.callback_query(F.data == "adm_prem_emoji_mgr")
@dp.callback_query(F.data.startswith("pe_page_"))
async def adm_prem_emoji_mgr_handler(call: CallbackQuery, state: FSMContext):
    try: await call.answer()
    except Exception: pass
    await state.clear()
    page = int(call.data.replace("pe_page_", "")) if call.data.startswith("pe_page_") else 1
    entries = _get_all_customizable_entries()
    per_page = 20
    total_pages = max(1, (len(entries) + per_page - 1) // per_page)
    page = max(1, min(page, total_pages))
    chunk = entries[(page - 1) * per_page : page * per_page]

    rows = []
    for e in chunk:
        rows.append([IBtn(
            text=e["label"],
            callback_data=f"pe_pick_{e['kind']}_{e['id']}_{page}",
            style=e["style"],
            icon_custom_emoji_id=e["emoji"]
        )])
    if total_pages > 1:
        prev_p = page - 1 if page > 1 else total_pages
        next_p = page + 1 if page < total_pages else 1
        rows.append([
            IBtn(text="Prev", callback_data=f"pe_page_{prev_p}", style="primary"),
            IBtn(text=f"{page}/{total_pages}", callback_data="noop_keys", style="primary"),
            IBtn(text="Next", callback_data=f"pe_page_{next_p}", style="primary"),
        ])
    rows.append([IBtn(text="Back", callback_data="adm_settings", style="danger", icon_custom_emoji_id="6035130900075777681")])
    await call.message.edit_text(
        "🎭 <b>Premium Emoji</b>\nសូមចុចលើមុខងារ ឬ ផលិតផល/កញ្ចប់ ណាមួយដើម្បីដាក់ ឬ ប្ដូរ Emoji Premium៖",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows)
    )


@dp.callback_query(F.data.startswith("pe_pick_"))
async def pe_pick_target_handler(call: CallbackQuery, state: FSMContext):
    try: await call.answer()
    except Exception: pass
    parts = call.data.split("_")
    kind = parts[2]
    page = parts[-1]
    target_id = "_".join(parts[3:-1])
    await state.update_data(pe_kind=kind, pe_id=target_id, pe_page=page)
    await state.set_state(AdminPremEmojiTarget.waiting_emoji)
    await call.message.edit_text(
        "🎭 <b>សូមផ្ញើ Emoji Premium ឬ ID Premium ថ្មីមកទីនេះ៖</b>\n"
        "<i>(ឬវាយ <code>del</code> ដើម្បីដក Emoji ចេញ)</i>",
        reply_markup=cancel_inline()
    )


@dp.message(AdminPremEmojiTarget.waiting_emoji)
async def pe_save_emoji_handler(msg: Message, state: FSMContext):
    data = await state.get_data()
    kind = data.get("pe_kind")
    target_id = data.get("pe_id")
    raw_txt = (msg.text or "").strip()
    if raw_txt.lower() == "del":
        icon_val = "none" if kind == "btn" else None
    else:
        icon_val = extract_emoji(msg)
        if not icon_val:
            return await msg.answer("❌ សូមផ្ញើ Emoji Premium ឬ ID Premium ត្រឹមត្រូវ!", reply_markup=cancel_inline())

    if kind == "btn":
        execute_db("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (f"btn_emoji_{target_id}", icon_val))
    elif kind == "cat":
        execute_db("UPDATE categories SET icon=? WHERE id=?", (icon_val, int(target_id)))
    else:
        execute_db("UPDATE items SET icon=? WHERE id=?", (icon_val, int(target_id)))

    await state.clear()
    await msg.answer("✅ <b>បានប្ដូរ Emoji Premium ជោគជ័យ!</b>", reply_markup=admin_back_inline("adm_prem_emoji_mgr", "Back"))


async def main():
    logger.info("🚀 VBENSTORE BOT IS RUNNING...")
    await bot.set_my_commands([
        BotCommand(command="start", description="ចាប់ផ្ដើមបត"),
        BotCommand(command="shop", description="🛍 ទិញទំនិញ / Buy Store"),
    ])
    active_bots = execute_db('SELECT id, token FROM cloned_bots WHERE is_active=1', fetchall=True, db_path='vbenstore.db')
    if active_bots:
        for b in active_bots: await start_cloned_bot(b[1], b[0])
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())