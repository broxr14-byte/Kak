import asyncio
import base64
import html
import io
import logging
import os
import re
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import aiohttp
import aiosqlite
import qrcode
from PIL import Image, ImageDraw, ImageFont, ImageOps
from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import CommandStart, Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    BotCommand,
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
)

# ==============================================================================
# CONFIGURATION (កំណត់ Token, Owner ID និង API Key នៅទីនេះដោយផ្ទាល់ មិនបាច់ប្រើ .env)
# ==============================================================================
BOT_TOKEN = "9264669756:AAHiYFVWV7ZTOBWP4sm2hf9Bt9VdNMsACTY"
OWNER_IDS = {8371081776}  # ដាក់ Telegram User ID របស់ Owner (មិនអាចដកចេញពី Admin បានទេ)
KHQRPAY_API_KEY = "sk_your_khqrpay_api_key"  # API Key ពី khqrpay.site

KHQRPAY_BASE_URL = "https://khqrpay.site"
DB_PATH = "store_bot.db"
CONTACT_ADMIN_URL = "https://t.me/Vbebstore168"
ASSETS_DIR = Path("assets")
ASSETS_DIR.mkdir(parents=True, exist_ok=True)

# Custom Emoji IDs
EMOJI_WELCOME = "5413694143601842851"
EMOJI_PRODUCT = "5312361253610475399"
EMOJI_ACLEDA = "6197067402111361583"
EMOJI_KHQR_BTN = "6197254065685014187"
EMOJI_MANUAL_QR_HDR = "6197053550841832565"
EMOJI_PRICE = "6194817350349366208"
EMOJI_PLAN = "5445146945024720188"
EMOJI_TX_ID = "6194731287794689167"
EMOJI_AUTO_DELIVERY = "6204102949384233652"
EMOJI_CONTACT_ADMIN = "6194990119703814128"
EMOJI_BACK = "6323379851961049041"
EMOJI_PAY_HEADER = "6197458579142746424"
EMOJI_ITEM = "6323532254580580757"
EMOJI_PACKAGE = "6194707296107372914"
EMOJI_STOCK = "6021767126514144698"
EMOJI_QTY = "6323534814381089462"
EMOJI_INPUT_QTY = "6005570495603282482"

# Purchase Success Receipt Emoji IDs
EMOJI_SUCCESS_TITLE = "5445195276291693508"
EMOJI_SUCCESS_PROD = "5258049708525380488"
EMOJI_SUCCESS_PLAN = "5413879192267805083"
EMOJI_SUCCESS_PRICE = "6235459831302460476"
EMOJI_SUCCESS_KEY = "5413395871008058098"
EMOJI_SUCCESS_TIME = "6242308461598610637"
EMOJI_SUCCESS_THANKS = "5436040291507247633"
EMOJI_SUCCESS_GUIDE_BTN = "6289583858115417261"

# Group Notification Emoji IDs
EMOJI_GRP_NEW_USER = "5422369870165584898"
EMOJI_GRP_USER_NAME = "5256143829672672750"
EMOJI_GRP_TIME = "6023880246128810031"
EMOJI_GRP_INVITE = "5285070644864628879"

# Order History (/vben_order) Emoji IDs
EMOJI_ORD_HISTORY = "6323413305461319561"
EMOJI_ORD_CLEAR = "5472363448404809929"
EMOJI_ORD_CLOSE = "6323271180698526585"

# Alert Custom Emoji IDs
EMOJI_ALERT_NEW = "6284847737548578337"
EMOJI_ALERT_PKG = "5413879192267805083"
EMOJI_ALERT_TAP = "6102563003314479651"
EMOJI_ALERT_BUY = "6147439566107186310"
EMOJI_ALERT_DISCOUNT = "6194777518822662250"
EMOJI_ALERT_PROD = "6195203351945158669"
EMOJI_ALERT_NEW_PRICE = "6323531378407252820"
EMOJI_ALERT_REM_STOCK = "6197234210051203792"
EMOJI_ALERT_DISCOUNT_TAP = "6195120012399748086"
EMOJI_ALERT_OUT = "6201692991694839983"
EMOJI_ALERT_OUT_TAP = "6194804005885979475"

QR_POLL_INTERVAL_SECONDS = 4
QR_EXPIRE_SECONDS = 600  # 10 minutes (khqrpay.site standard)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("AutoStoreBot")

router = Router()
active_poll_tasks: Dict[str, asyncio.Task] = {}
dynamic_admins: Set[int] = set()


# ==============================================================================
# HELPER FUNCTIONS (Button Styles: primary, success, danger & Custom Emojis)
# ==============================================================================
def kb_btn(
    text: str,
    style: Optional[str] = None,
    icon_custom_emoji_id: Optional[str] = None,
) -> KeyboardButton:
    kwargs: Dict[str, Any] = {"text": text}
    if style in ("primary", "success", "danger"):
        kwargs["style"] = style
    if icon_custom_emoji_id and str(icon_custom_emoji_id).strip().isdigit():
        kwargs["icon_custom_emoji_id"] = str(icon_custom_emoji_id).strip()
    return KeyboardButton(**kwargs)


def ikb_btn(
    text: str,
    callback_data: Optional[str] = None,
    url: Optional[str] = None,
    style: Optional[str] = None,
    icon_custom_emoji_id: Optional[str] = None,
) -> InlineKeyboardButton:
    kwargs: Dict[str, Any] = {"text": text}
    if callback_data is not None:
        kwargs["callback_data"] = callback_data
    if url is not None:
        kwargs["url"] = url
    if style in ("primary", "success", "danger"):
        kwargs["style"] = style
    if icon_custom_emoji_id and str(icon_custom_emoji_id).strip().isdigit():
        kwargs["icon_custom_emoji_id"] = str(icon_custom_emoji_id).strip()
    return InlineKeyboardButton(**kwargs)


def tg_emoji(emoji_id: Optional[str], fallback: str = "✨") -> str:
    if emoji_id and str(emoji_id).strip().isdigit():
        return f'<tg-emoji emoji-id="{str(emoji_id).strip()}">{fallback}</tg-emoji>'
    return fallback


def extract_custom_emoji_id(message: Message) -> Optional[str]:
    """Extract custom_emoji_id from either a Telegram Premium Emoji entity or numeric ID text."""
    if message.entities:
        for ent in message.entities:
            if ent.type == "custom_emoji" and getattr(ent, "custom_emoji_id", None):
                return str(ent.custom_emoji_id).strip()
    raw = (message.text or "").strip()
    if raw.isdigit():
        return raw
    m = re.search(r"\b(\d{10,25})\b", raw)
    if m:
        return m.group(1)
    return None


def now_kh_dt() -> datetime:
    """Accurate Cambodia local time (UTC+7 / Asia/Phnom_Penh)."""
    return datetime.now(timezone(timedelta(hours=7)))


def now_kh_str() -> str:
    return now_kh_dt().strftime("%d/%m/%Y %I:%M:%S %p")


def now_kh_db_str() -> str:
    return now_kh_dt().strftime("%Y-%m-%d %H:%M:%S")


def is_owner(user_id: int) -> bool:
    return user_id in OWNER_IDS


def is_admin(user_id: int) -> bool:
    return user_id in OWNER_IDS or user_id in dynamic_admins


def all_admin_ids() -> Set[int]:
    return set(OWNER_IDS) | set(dynamic_admins)


def normalize_url(raw: str) -> str:
    u = raw.strip()
    if u.startswith("@"):
        return f"https://t.me/{u[1:]}"
    if u.startswith("t.me/"):
        return f"https://{u}"
    if not u.startswith(("http://", "https://", "tg://")):
        return f"https://{u}"
    return u


async def send_or_edit_text(
    callback: CallbackQuery,
    text: str,
    reply_markup: Optional[InlineKeyboardMarkup] = None,
) -> None:
    msg = callback.message
    if msg and not (msg.photo or msg.video or msg.animation or msg.document):
        try:
            await msg.edit_text(text, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
            return
        except Exception:
            pass
    if msg:
        try:
            await msg.delete()
        except Exception:
            pass
        await msg.answer(text, reply_markup=reply_markup, parse_mode=ParseMode.HTML)


# ==============================================================================
# DATABASE LAYER (SQLite via aiosqlite)
# ==============================================================================
async def init_db() -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                full_name TEXT,
                created_at TEXT
            )
            """
        )
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS admins (
                user_id INTEGER PRIMARY KEY,
                added_by INTEGER,
                created_at TEXT
            )
            """
        )
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                emoji_id TEXT,
                guide_url TEXT,
                custom_text TEXT,
                media_type TEXT,
                media_file_id TEXT,
                is_active INTEGER DEFAULT 1,
                sort_order INTEGER DEFAULT 0
            )
            """
        )
        async with db.execute("PRAGMA table_info(products)") as cur:
            p_cols = {r[1] for r in await cur.fetchall()}
        for col_name, col_def in [
            ("guide_url", "TEXT"),
            ("custom_text", "TEXT"),
            ("media_type", "TEXT"),
            ("media_file_id", "TEXT"),
        ]:
            if col_name not in p_cols:
                await db.execute(f"ALTER TABLE products ADD COLUMN {col_name} {col_def}")

        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS plans (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                price REAL NOT NULL,
                emoji_id TEXT,
                is_active INTEGER DEFAULT 1,
                sort_order INTEGER DEFAULT 0,
                FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE CASCADE
            )
            """
        )
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS stocks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                plan_id INTEGER NOT NULL,
                item_type TEXT NOT NULL,
                key_text TEXT,
                file_id TEXT,
                file_name TEXT,
                is_sold INTEGER DEFAULT 0,
                sold_to INTEGER,
                sold_at TEXT,
                FOREIGN KEY (plan_id) REFERENCES plans(id) ON DELETE CASCADE
            )
            """
        )
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                product_id INTEGER NOT NULL,
                plan_id INTEGER NOT NULL,
                qty INTEGER DEFAULT 1,
                amount REAL NOT NULL,
                payment_id TEXT UNIQUE,
                qr_string TEXT,
                checkout_url TEXT,
                status TEXT DEFAULT 'pending',
                qr_message_id INTEGER,
                created_at TEXT,
                paid_at TEXT
            )
            """
        )
        async with db.execute("PRAGMA table_info(stocks)") as cur:
            s_cols = {r[1] for r in await cur.fetchall()}
        if "order_id" not in s_cols:
            await db.execute("ALTER TABLE stocks ADD COLUMN order_id INTEGER")

        async with db.execute("PRAGMA table_info(orders)") as cur:
            o_cols = {r[1] for r in await cur.fetchall()}
        if "qty" not in o_cols:
            await db.execute("ALTER TABLE orders ADD COLUMN qty INTEGER DEFAULT 1")
        if "user_hidden" not in o_cols:
            await db.execute("ALTER TABLE orders ADD COLUMN user_hidden INTEGER DEFAULT 0")

        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
            )
            """
        )
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS start_media (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                media_type TEXT NOT NULL,
                file_id TEXT NOT NULL,
                created_at TEXT
            )
            """
        )
        await db.commit()

    await refresh_dynamic_admins()


async def refresh_dynamic_admins() -> None:
    global dynamic_admins
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT user_id FROM admins") as cur:
            rows = await cur.fetchall()
            dynamic_admins = {r[0] for r in rows}


async def get_setting(key: str, default: Optional[str] = None) -> Optional[str]:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT value FROM settings WHERE key = ?", (key,)) as cur:
            row = await cur.fetchone()
            return row[0] if row else default


async def set_setting(key: str, value: Optional[str]) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        if value is None:
            await db.execute("DELETE FROM settings WHERE key = ?", (key,))
        else:
            await db.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value),
            )
        await db.commit()


async def upsert_user(user_id: int, username: Optional[str], full_name: str) -> bool:
    """Insert or update user. Returns True if this is a brand-new user."""
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT 1 FROM users WHERE user_id = ?", (user_id,)) as cur:
            exists = await cur.fetchone() is not None
        await db.execute(
            """
            INSERT INTO users (user_id, username, full_name, created_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                username = excluded.username,
                full_name = excluded.full_name
            """,
            (user_id, username or "", full_name, now_kh_db_str()),
        )
        await db.commit()
    return not exists


async def get_all_user_ids() -> List[int]:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT user_id FROM users") as cur:
            rows = await cur.fetchall()
            return [r[0] for r in rows]


async def get_products_for_store() -> List[Tuple[int, str, Optional[str], int, int]]:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            """
            SELECT p.id, p.name, p.emoji_id, p.is_active,
                   COALESCE((
                       SELECT COUNT(*) FROM stocks s
                       JOIN plans pl ON pl.id = s.plan_id
                       WHERE pl.product_id = p.id AND pl.is_active = 1 AND s.is_sold = 0
                   ), 0) AS total_stock
            FROM products p
            ORDER BY p.sort_order ASC, p.id ASC
            """
        ) as cur:
            return await cur.fetchall()


async def get_all_products() -> List[Tuple[int, str, Optional[str]]]:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT id, name, emoji_id FROM products ORDER BY sort_order ASC, id ASC"
        ) as cur:
            return await cur.fetchall()


async def get_product(product_id: int) -> Optional[Tuple[int, str, Optional[str], Optional[str], Optional[str], Optional[str], Optional[str], int]]:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT id, name, emoji_id, guide_url, custom_text, media_type, media_file_id, is_active FROM products WHERE id = ?",
            (product_id,),
        ) as cur:
            return await cur.fetchone()


async def get_plans_by_product(product_id: int) -> List[Tuple[int, str, float, Optional[str], int]]:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            """
            SELECT p.id, p.name, p.price, p.emoji_id,
                   (SELECT COUNT(*) FROM stocks s WHERE s.plan_id = p.id AND s.is_sold = 0) AS stock_count
            FROM plans p
            WHERE p.product_id = ? AND p.is_active = 1
            ORDER BY p.sort_order ASC, p.id ASC
            """,
            (product_id,),
        ) as cur:
            return await cur.fetchall()


async def get_plan(plan_id: int) -> Optional[Tuple[int, int, str, float, Optional[str]]]:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT id, product_id, name, price, emoji_id FROM plans WHERE id = ?",
            (plan_id,),
        ) as cur:
            return await cur.fetchone()


async def get_stock_count(plan_id: int) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT COUNT(*) FROM stocks WHERE plan_id = ? AND is_sold = 0",
            (plan_id,),
        ) as cur:
            return (await cur.fetchone())[0]


# ==============================================================================
# KHQRPAY.SITE API CLIENT (ABA KHQR)
# ==============================================================================
async def get_khqrpay_key() -> str:
    saved = await get_setting("khqrpay_api_key")
    return (saved or KHQRPAY_API_KEY).strip()


async def create_aba_qr(amount: float) -> Dict[str, Any]:
    api_key = await get_khqrpay_key()
    if not api_key or api_key == "sk_your_khqrpay_api_key":
        raise RuntimeError("មិនទាន់បានកំណត់ KHQRPAY_API_KEY ទេ! សូមដាក់ API Key ជាមុនសិន។")

    url = f"{KHQRPAY_BASE_URL}/api/v1/aba/create"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {"amount": round(float(amount), 2)}

    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=25)) as session:
        async with session.post(url, json=payload, headers=headers) as resp:
            raw_text = await resp.text()
            try:
                data = await resp.json(content_type=None)
            except Exception:
                raise RuntimeError(f"HTTP {resp.status}: {raw_text[:200]}")

            if resp.status >= 400 or data.get("ok") is False or data.get("code") == 1:
                raise RuntimeError(data.get("msg") or data.get("error") or f"HTTP {resp.status}")
            return data


async def check_aba_payment(payment_id: str) -> Dict[str, Any]:
    api_key = await get_khqrpay_key()
    url = f"{KHQRPAY_BASE_URL}/api/v1/payment"
    headers = {"Authorization": f"Bearer {api_key}"}

    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as session:
        async with session.get(url, params={"id": str(payment_id)}, headers=headers) as resp:
            return await resp.json(content_type=None)


def extract_qr_fields(resp: Dict[str, Any]) -> Tuple[str, Optional[str], Optional[str], Optional[str]]:
    root = resp.get("data") if isinstance(resp.get("data"), dict) else resp
    payment_id = str(
        root.get("id")
        or root.get("payment_id")
        or root.get("paymentId")
        or resp.get("id")
        or resp.get("payment_id")
        or ""
    )
    qr_string = (
        root.get("qr_string")
        or root.get("qrString")
        or root.get("qr")
        or root.get("khqr")
        or root.get("qr_code")
    )

    if not qr_string:
        for dl_key in ("aba_deeplink", "aba_deeplink_android", "deeplink"):
            dl = root.get(dl_key) or resp.get(dl_key)
            if isinstance(dl, str) and "qrcode=" in dl:
                parsed = urllib.parse.urlparse(dl)
                qs = urllib.parse.parse_qs(parsed.query)
                if "qrcode" in qs and qs["qrcode"]:
                    qr_string = qs["qrcode"][0]
                    break

    qr_image = (
        root.get("qr_image")
        or root.get("qrImage")
        or root.get("image")
        or root.get("qr_url")
    )
    checkout_url = root.get("checkout_url") or root.get("checkoutUrl")
    return payment_id, qr_string, qr_image, checkout_url


def is_payment_paid(resp: Dict[str, Any]) -> bool:
    root = resp.get("data") if isinstance(resp.get("data"), dict) else resp
    status = str(root.get("status") or resp.get("status") or "").strip().lower()
    if status in ("paid", "completed", "success", "settled", "approved"):
        return True
    if root.get("paid") is True or root.get("is_paid") is True:
        return True
    return False


# ==============================================================================
# QR IMAGE GENERATOR (Full Background Mascot + Smaller Centered QR)
# ==============================================================================
async def download_qr_image_bytes(qr_image_val: str) -> Optional[bytes]:
    if qr_image_val.startswith("data:"):
        try:
            header, payload = qr_image_val.split(",", 1)
            if ";base64" in header:
                return base64.b64decode(payload)
            return urllib.parse.unquote(payload).encode("utf-8")
        except Exception:
            return None
    if qr_image_val.startswith("http://") or qr_image_val.startswith("https://"):
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as session:
                async with session.get(qr_image_val) as resp:
                    if resp.status == 200:
                        return await resp.read()
        except Exception:
            return None
    try:
        return base64.b64decode(qr_image_val)
    except Exception:
        return None


def _render_svg_qr_to_pil(svg_bytes: bytes, target_size: int = 640) -> Image.Image:
    svg_text = svg_bytes.decode("utf-8", errors="ignore")
    root = ET.fromstring(svg_text)

    view_box = root.attrib.get("viewBox")
    if view_box:
        parts = [float(x) for x in re.split(r"[\s,]+", view_box.strip()) if x]
        vb_x, vb_y, vb_w, vb_h = parts[0], parts[1], parts[2], parts[3]
    else:
        vb_x, vb_y = 0.0, 0.0
        vb_w = float(re.sub(r"[^0-9.]", "", root.attrib.get("width", "100")) or 100)
        vb_h = float(re.sub(r"[^0-9.]", "", root.attrib.get("height", "100")) or 100)

    scale = target_size / max(vb_w, vb_h)
    img = Image.new("RGBA", (target_size, target_size), (255, 255, 255, 255))
    draw = ImageDraw.Draw(img)

    def _is_dark(fill: Optional[str]) -> bool:
        if not fill:
            return True
        f = fill.strip().lower()
        return f not in ("none", "#fff", "#ffffff", "white", "transparent")

    for elem in root.iter():
        tag = elem.tag.split("}")[-1]
        fill = elem.attrib.get("fill")
        if tag == "rect" and _is_dark(fill):
            x = float(elem.attrib.get("x", 0)) - vb_x
            y = float(elem.attrib.get("y", 0)) - vb_y
            w = float(elem.attrib.get("width", 0))
            h = float(elem.attrib.get("height", 0))
            if w >= vb_w * 0.95 and h >= vb_h * 0.95:
                continue
            draw.rectangle(
                [x * scale, y * scale, (x + w) * scale, (y + h) * scale],
                fill=(15, 23, 42, 255),
            )
        elif tag == "path" and _is_dark(fill):
            d = elem.attrib.get("d", "")
            tokens = re.findall(r"[A-Za-z]|[-+]?\d*\.?\d+", d)
            idx = 0
            cx, cy = 0.0, 0.0
            pts: List[Tuple[float, float]] = []
            while idx < len(tokens):
                t = tokens[idx]
                if t == "M":
                    cx, cy = float(tokens[idx + 1]), float(tokens[idx + 2])
                    pts = [(cx, cy)]
                    idx += 3
                elif t == "m":
                    cx += float(tokens[idx + 1])
                    cy += float(tokens[idx + 2])
                    pts = [(cx, cy)]
                    idx += 3
                elif t == "h":
                    cx += float(tokens[idx + 1])
                    pts.append((cx, cy))
                    idx += 2
                elif t == "H":
                    cx = float(tokens[idx + 1])
                    pts.append((cx, cy))
                    idx += 2
                elif t == "v":
                    cy += float(tokens[idx + 1])
                    pts.append((cx, cy))
                    idx += 2
                elif t == "V":
                    cy = float(tokens[idx + 1])
                    pts.append((cx, cy))
                    idx += 2
                elif t == "L":
                    cx, cy = float(tokens[idx + 1]), float(tokens[idx + 2])
                    pts.append((cx, cy))
                    idx += 3
                elif t == "l":
                    cx += float(tokens[idx + 1])
                    cy += float(tokens[idx + 2])
                    pts.append((cx, cy))
                    idx += 3
                elif t in ("z", "Z"):
                    if len(pts) >= 3:
                        scaled = [((px - vb_x) * scale, (py - vb_y) * scale) for px, py in pts]
                        draw.polygon(scaled, fill=(15, 23, 42, 255))
                    pts = []
                    idx += 1
                else:
                    idx += 1

    return img


def _load_bold_font(size: int) -> ImageFont.ImageFont:
    for candidate in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/system/fonts/Roboto-Bold.ttf",
    ):
        if os.path.exists(candidate):
            try:
                return ImageFont.truetype(candidate, size=size)
            except Exception:
                pass
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def build_styled_qr_png(
    qr_string: Optional[str],
    api_qr_bytes: Optional[bytes],
    mascot_path: Optional[str],
    amount: Optional[float] = None,
) -> bytes:
    if qr_string:
        qr = qrcode.QRCode(
            version=None,
            error_correction=qrcode.constants.ERROR_CORRECT_H,
            box_size=12,
            border=2,
        )
        qr.add_data(qr_string)
        qr.make(fit=True)
        qr_img = qr.make_image(fill_color="#0F172A", back_color="#FFFFFF").convert("RGBA")
    elif api_qr_bytes:
        stripped = api_qr_bytes.lstrip()
        if stripped.startswith(b"<svg") or stripped.startswith(b"<?xml") or b"<svg" in stripped[:300]:
            qr_img = _render_svg_qr_to_pil(api_qr_bytes, target_size=640)
        else:
            qr_img = Image.open(io.BytesIO(api_qr_bytes)).convert("RGBA")
            qr_img = qr_img.resize((640, 640), Image.Resampling.LANCZOS)
    else:
        raise ValueError("No QR string or QR image available.")

    amount_label = f"${amount:.2f} USD" if amount is not None else ""

    # Case 1: With Admin's custom background image (🎨 ស្ទាយរូប QR)
    if mascot_path and os.path.exists(mascot_path):
        try:
            bg = Image.open(mascot_path).convert("RGBA")
            canvas_w, canvas_h = 900, 900
            bg = ImageOps.fit(bg, (canvas_w, canvas_h), Image.Resampling.LANCZOS)

            qr_target = int(min(canvas_w, canvas_h) * 0.48)
            qr_resized = qr_img.resize((qr_target, qr_target), Image.Resampling.LANCZOS)

            pad = 24
            header_h = 68 if amount_label else 0
            box_w = qr_target + pad * 2
            box_h = qr_target + pad * 2 + header_h

            box = Image.new("RGBA", (box_w, box_h), (0, 0, 0, 0))
            draw_box = ImageDraw.Draw(box)
            draw_box.rounded_rectangle(
                [0, 0, box_w - 1, box_h - 1],
                radius=28,
                fill=(255, 255, 255, 245),
            )

            if amount_label:
                # Dark-navy pill banner at top of QR card showing exact amount
                draw_box.rounded_rectangle(
                    [16, 14, box_w - 17, 14 + 52],
                    radius=16,
                    fill=(15, 23, 42, 255),
                )
                font = _load_bold_font(30)
                bbox = draw_box.textbbox((0, 0), amount_label, font=font)
                tw = bbox[2] - bbox[0]
                th = bbox[3] - bbox[1]
                draw_box.text(
                    ((box_w - tw) / 2, 14 + (52 - th) / 2 - bbox[1]),
                    amount_label,
                    fill=(255, 255, 255, 255),
                    font=font,
                )

            box.paste(qr_resized, (pad, pad + header_h), qr_resized)

            pos_x = (canvas_w - box_w) // 2
            pos_y = (canvas_h - box_h) // 2
            bg.paste(box, (pos_x, pos_y), box)

            out = io.BytesIO()
            bg.convert("RGB").save(out, format="PNG")
            return out.getvalue()
        except Exception as exc:
            logger.warning("Failed to apply QR background style: %s", exc)

    # Case 2: Standard clean card with amount header above QR
    qr_w, qr_h = qr_img.size
    pad = 36
    header_h = 84 if amount_label else 0
    card_w = qr_w + pad * 2
    card_h = qr_h + pad * 2 + header_h

    card = Image.new("RGBA", (card_w, card_h), (248, 250, 252, 255))
    draw_card = ImageDraw.Draw(card)
    if amount_label:
        draw_card.rounded_rectangle(
            [pad, 24, card_w - pad, 24 + 62],
            radius=18,
            fill=(15, 23, 42, 255),
        )
        font = _load_bold_font(34)
        bbox = draw_card.textbbox((0, 0), amount_label, font=font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        draw_card.text(
            ((card_w - tw) / 2, 24 + (62 - th) / 2 - bbox[1]),
            amount_label,
            fill=(255, 255, 255, 255),
            font=font,
        )

    card.paste(qr_img, (pad, pad + header_h), qr_img)

    out = io.BytesIO()
    card.convert("RGB").save(out, format="PNG")
    return out.getvalue()


# ==============================================================================
# KEYBOARDS
# ==============================================================================
def main_reply_keyboard(user_id: int) -> ReplyKeyboardMarkup:
    rows = [
        [
            kb_btn(
                "ទិញឥឡូវនេះ",
                style="success",
                icon_custom_emoji_id=EMOJI_PRODUCT,
            )
        ]
    ]
    if is_admin(user_id):
        rows.append([kb_btn("⚙️ Admin Panel")])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True, is_persistent=True)


async def admin_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                ikb_btn("🛒 បង្កើត Product", callback_data="adm:add_prod"),
                ikb_btn("🛍️ បង្កើត Plan", callback_data="adm:add_plan"),
            ],
            [
                ikb_btn("🗑️ លុប Product", callback_data="adm:del_prod"),
                ikb_btn("🗑️ លុប Plan", callback_data="adm:del_plan"),
            ],
            [
                ikb_btn("✏️ កែ Product / Plan", callback_data="adm:edit_menu"),
                ikb_btn("💰 កែតម្លៃ Plan", callback_data="adm:edit_price"),
            ],
            [
                ikb_btn("📦 បន្ថែម Stock (Key/File)", callback_data="adm:add_stock"),
                ikb_btn("📋 មើលស្តុក", callback_data="adm:view_stock"),
            ],
            [
                ikb_btn("🗑️ លុបស្តុក", callback_data="adm:del_stock"),
                ikb_btn("🎨 ស្ទាយរូប QR", callback_data="adm:qr_style"),
            ],
            [
                ikb_btn("🔗 អេតលីង (ពេលទិញរួច)", callback_data="adm:set_guide_link"),
                ikb_btn("💬 ផ្ញើសារ", callback_data="adm:broadcast"),
            ],
            [
                ikb_btn("✏️ អេតអត្ថបទ", callback_data="adm:set_prod_text"),
                ikb_btn("🗑️ ដកអត្ថបទ", callback_data="adm:del_prod_text"),
            ],
            [
                ikb_btn("🖼️ ដាក់វីដេអូរូបភាព", callback_data="adm:set_prod_media"),
                ikb_btn("🗑️ ដកវីដេអូរូបភាព", callback_data="adm:del_prod_media"),
            ],
            [
                ikb_btn("🔒 បិទProduct", callback_data="adm:toggle_prod_list"),
                ikb_btn("⬆️⬇️ រៀបលំដាប់ Product/Plan", callback_data="adm:reorder_menu"),
            ],
            [
                ikb_btn("⚙️ ការកំណត់ម៊ីនុយ", callback_data="adm:settings_menu"),
            ],
        ]
    )


async def settings_menu_keyboard() -> InlineKeyboardMarkup:
    aba_on = (await get_setting("aba_enabled", "1")) == "1"
    mqr_on = (await get_setting("manual_qr_enabled", "0")) == "1"

    aba_btn_text = "🏦 បិទ ABA" if aba_on else "🏦 បើក ABA"
    mqr_btn_text = "🔴 បិទ QR" if mqr_on else "🟢 បើក QR"

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                ikb_btn(aba_btn_text, callback_data="adm:toggle_aba"),
                ikb_btn(mqr_btn_text, callback_data="adm:toggle_manual_qr"),
            ],
            [
                ikb_btn("🖼️ កំណត់ QR ដៃ", callback_data="adm:set_manual_qr"),
                ikb_btn("🔑 កំណត់ API khqrpay.site", callback_data="adm:set_api_key"),
            ],
            [
                ikb_btn("👥 អ្នកប្រើប្រាស់", callback_data="adm:users:0"),
                ikb_btn("📊 ស្ថិតិ", callback_data="adm:stats"),
            ],
            [
                ikb_btn("👥 អេតអេតមីន", callback_data="adm:admins_menu"),
                ikb_btn("📢 គ្រុបវិក្កយប័ត្រ", callback_data="adm:set_receipt_group"),
            ],
            [
                ikb_btn("🎬 ដាក់Video Photo GIF Files Vioe", callback_data="adm:add_start_media"),
            ],
            [
                ikb_btn("🗑️ ដកVideo Photo GIF Files Vioe", callback_data="adm:del_start_media"),
                ikb_btn("✏️ កែអក្សរStart", callback_data="adm:edit_start_text"),
            ],
            [
                ikb_btn("⬅️ ត្រឡប់ក្រោយ", callback_data="adm:home"),
            ],
        ]
    )


# ==============================================================================
# FSM STATES
# ==============================================================================
class BuyStates(StatesGroup):
    enter_qty = State()
    upload_manual_receipt = State()


class AdminStates(StatesGroup):
    add_prod_name = State()
    add_prod_emoji = State()

    add_plan_name = State()
    add_plan_price = State()
    add_plan_emoji = State()

    edit_prod_name = State()
    edit_prod_emoji = State()
    edit_plan_name = State()
    edit_plan_emoji = State()

    edit_plan_price = State()
    add_stock_input = State()
    broadcast_msg = State()
    qr_style_photo = State()
    set_api_key = State()

    set_guide_link = State()
    set_prod_text = State()
    set_prod_media = State()

    set_manual_qr = State()
    reply_customer_msg = State()
    add_admin_id = State()
    set_receipt_group = State()
    add_start_media = State()
    edit_start_text = State()


# ==============================================================================
# GROUP NOTIFICATIONS (New User Join & Order Success Receipt)
# ==============================================================================
async def send_group_new_user_alert(bot: Bot, user_id: int, username: Optional[str], full_name: str) -> None:
    grp = await get_setting("receipt_group_id")
    if not grp:
        return
    try:
        me = await bot.get_me()
        bot_url = f"https://t.me/{me.username}" if me.username else CONTACT_ADMIN_URL
        u_tag = f"@{html.escape(username)}" if username else "គ្មាន @"
        text = (
            f"{tg_emoji(EMOJI_GRP_NEW_USER, '🆕')} <b>អតិថិជនថ្មី</b>\n"
            f"{tg_emoji(EMOJI_GRP_USER_NAME, '👤')} ឈ្មោះ : <b>{html.escape(full_name)}</b>\n"
            f"🆔 លេខសម្គាល់ : <code>{user_id}</code> • {u_tag}\n"
            f"{tg_emoji(EMOJI_GRP_TIME, '🕒')} ម៉ោង : <b>{now_kh_str()} (កម្ពុជា)</b>\n"
            f"{tg_emoji(EMOJI_GRP_INVITE, '🛒')} សូមបងចុចចូលបតទៅទិញអុីវាន់បានណាបង!"
        )
        kb = InlineKeyboardMarkup(
            inline_keyboard=[[ikb_btn("🛒 ទិញឥឡូវនេះ", url=bot_url, style="success")]]
        )
        chat_target: Any = int(grp) if re.fullmatch(r"-?\d+", grp) else grp
        await bot.send_message(chat_id=chat_target, text=text, reply_markup=kb, parse_mode=ParseMode.HTML)
    except Exception as exc:
        logger.warning("Failed to send new user alert to group %s: %s", grp, exc)


async def send_group_order_receipt(
    bot: Bot,
    prod_name: str,
    plan_name: str,
    amount: float,
    key_count: int,
    paid_time_display: str,
) -> None:
    grp = await get_setting("receipt_group_id")
    if not grp:
        return
    try:
        text = (
            f"✅ <b>អតិថិជនបានកុម្មង់ជោគជ័យ</b>\n\n"
            f"{tg_emoji(EMOJI_SUCCESS_PROD, '📦')} Products : <b>{html.escape(prod_name)}</b>\n"
            f"{tg_emoji(EMOJI_SUCCESS_PLAN, '🏷️')} Plan : <b>{html.escape(plan_name)}</b>\n"
            f"{tg_emoji(EMOJI_SUCCESS_PRICE, '💵')} Price : <b>${amount:.2f}</b>\n"
            f"{tg_emoji(EMOJI_SUCCESS_KEY, '🔑')} Key : <b>{key_count}</b>\n"
            f"{tg_emoji(EMOJI_SUCCESS_TIME, '🕒')} time : <b>{paid_time_display} (កម្ពុជា)</b>\n"
            f"{tg_emoji(EMOJI_SUCCESS_THANKS, '🙏')} សូមអរគុណបងសម្រាប់ការគាំទ្រ ."
        )
        chat_target: Any = int(grp) if re.fullmatch(r"-?\d+", grp) else grp
        await bot.send_message(chat_id=chat_target, text=text, parse_mode=ParseMode.HTML)
    except Exception as exc:
        logger.warning("Failed to send order receipt to group %s: %s", grp, exc)


# ==============================================================================
# BROADCAST ALERTS (User-only: skip all admins)
# ==============================================================================
async def broadcast_html_with_buy_btn(
    bot: Bot,
    text: str,
    plan_id: int,
    btn_style: str = "success",
    btn_emoji: Optional[str] = EMOJI_ALERT_BUY,
) -> Tuple[int, int]:
    """Send stock/discount/sold-out alert to ALL users AND admins, with safe fallback if button emoji fails."""
    user_ids = list(set(await get_all_user_ids()) | all_admin_ids())
    primary_markup = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                ikb_btn(
                    text="ទិញឥឡូវនេះ",
                    callback_data=f"buy:plan:{plan_id}",
                    style=btn_style,
                    icon_custom_emoji_id=btn_emoji,
                )
            ]
        ]
    )
    fallback_markup = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                ikb_btn(
                    text="🛒 ទិញឥឡូវនេះ",
                    callback_data=f"buy:plan:{plan_id}",
                    style=btn_style,
                )
            ]
        ]
    )
    sent = 0
    failed = 0
    for uid in user_ids:
        try:
            await bot.send_message(
                chat_id=uid,
                text=text,
                reply_markup=primary_markup,
                parse_mode=ParseMode.HTML,
            )
            sent += 1
        except Exception as exc:
            logger.warning("Broadcast alert primary failed for %s: %s — retrying fallback", uid, exc)
            try:
                await bot.send_message(
                    chat_id=uid,
                    text=text,
                    reply_markup=fallback_markup,
                    parse_mode=ParseMode.HTML,
                )
                sent += 1
            except Exception as exc2:
                logger.warning("Broadcast alert fallback failed for %s: %s", uid, exc2)
                failed += 1
        await asyncio.sleep(0.04)
    return sent, failed


# ==============================================================================
# CUSTOMER FLOW (/start -> ទិញឥឡូវនេះ -> Product -> Plan -> ACLEDA / KHQR)
# ==============================================================================
@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext, bot: Bot) -> None:
    await state.clear()
    user = message.from_user
    if not user:
        return
    is_new = await upsert_user(user.id, user.username, user.full_name)
    if is_new:
        asyncio.create_task(send_group_new_user_alert(bot, user.id, user.username, user.full_name))

    # Send any Start Media (Video, Photo, GIF, File, Voice) above the welcome text
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT media_type, file_id FROM start_media ORDER BY id ASC") as cur:
            media_rows = await cur.fetchall()

    for m_type, m_fid in media_rows:
        try:
            if m_type == "video":
                await message.answer_video(video=m_fid)
            elif m_type == "photo":
                await message.answer_photo(photo=m_fid)
            elif m_type == "animation":
                await message.answer_animation(animation=m_fid)
            elif m_type == "document":
                await message.answer_document(document=m_fid)
            elif m_type == "voice":
                await message.answer_voice(voice=m_fid)
        except Exception as exc:
            logger.warning("Failed to send start media (%s): %s", m_type, exc)

    safe_name = html.escape(user.full_name or "បង")
    custom_start = await get_setting("start_welcome_text")
    if custom_start:
        welcome_text = custom_start.replace("{name}", safe_name)
    else:
        welcome_text = (
            f"សួស្តី {safe_name} ! {tg_emoji(EMOJI_WELCOME, '👋')}\n"
            f"សូមស្វាគមន៍មកកាន់ប្រព័ន្ធលក់ទំនិញស្វ័យប្រវត្តិ ។ សូមបងរើសទំនិញតាមចំណូលចិត្ត។"
        )
    await message.answer(
        welcome_text,
        reply_markup=main_reply_keyboard(user.id),
        parse_mode=ParseMode.HTML,
    )

    # Handle deep link /start buy_<plan_id> from Group alerts
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) == 2 and parts[1].startswith("buy_"):
        pid_str = parts[1][4:]
        if pid_str.isdigit():
            plan_id = int(pid_str)
            plan = await get_plan(plan_id)
            if plan:
                prod = await get_product(plan[1])
                if prod and not prod[7]:
                    await message.answer("ម៉ូតកំពង់ Update")
                    return
                if await get_stock_count(plan_id) > 0:
                    text, markup = await build_payment_screen(plan_id, qty=1)
                    await message.answer(text, reply_markup=markup, parse_mode=ParseMode.HTML)
                else:
                    await message.answer("❌ សូមអភ័យទោស Plan នេះអស់ស្តុកហើយ!")


def build_products_keyboard(products: List[Tuple[int, str, Optional[str], int, int]]) -> InlineKeyboardMarkup:
    buttons = []
    for prod_id, prod_name, prod_emoji, is_active, total_stock in products:
        btn_style = "danger" if (not is_active or total_stock <= 0) else "primary"
        buttons.append(
            [
                ikb_btn(
                    text=prod_name,
                    callback_data=f"buy:prod:{prod_id}",
                    style=btn_style,
                    icon_custom_emoji_id=prod_emoji,
                )
            ]
        )
    buttons.append(
        [
            ikb_btn(
                text="Contact Admin",
                url=CONTACT_ADMIN_URL,
                style="success",
                icon_custom_emoji_id=EMOJI_CONTACT_ADMIN,
            )
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=buttons)


@router.message(Command("buy_now"))
@router.message(F.text == "ទិញឥឡូវនេះ")
async def handle_buy_now(message: Message, state: FSMContext) -> None:
    await state.clear()
    products = await get_products_for_store()
    if not products:
        await message.answer(
            "😔 បច្ចុប្បន្នមិនទាន់មានទំនិញនៅក្នុងប្រព័ន្ធទេ។",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        ikb_btn(
                            text="Contact Admin",
                            url=CONTACT_ADMIN_URL,
                            style="success",
                            icon_custom_emoji_id=EMOJI_CONTACT_ADMIN,
                        )
                    ]
                ]
            ),
        )
        return

    header = f"{tg_emoji(EMOJI_PRODUCT, '🛒')} <b>សូមជ្រើសរើស Products</b>"
    await message.answer(
        header,
        reply_markup=build_products_keyboard(products),
        parse_mode=ParseMode.HTML,
    )



def format_kh_display_time(db_time_str: Optional[str]) -> str:
    if not db_time_str:
        return now_kh_str()
    try:
        dt = datetime.strptime(db_time_str.strip(), "%Y-%m-%d %H:%M:%S")
        return dt.strftime("%d/%m/%Y %I:%M:%S %p")
    except Exception:
        return db_time_str


@router.message(Command("vben_order"))
async def cmd_vben_order(message: Message) -> None:
    user = message.from_user
    if not user:
        return

    u_tag = f"@{html.escape(user.username)}" if user.username else "គ្មាន @"
    header_name = f"<b>{html.escape(user.full_name)}</b> - {u_tag}"

    async with aiosqlite.connect(DB_PATH) as db:
        total_orders = (
            await (
                await db.execute(
                    "SELECT COUNT(*) FROM orders WHERE user_id = ? AND status = 'paid' AND COALESCE(user_hidden, 0) = 0",
                    (user.id,),
                )
            ).fetchone()
        )[0]

        async with db.execute(
            """
            SELECT o.id, o.product_id, o.plan_id, o.paid_at,
                   p.name, p.emoji_id,
                   pl.name, pl.emoji_id
            FROM orders o
            LEFT JOIN products p ON p.id = o.product_id
            LEFT JOIN plans pl ON pl.id = o.plan_id
            WHERE o.user_id = ? AND o.status = 'paid' AND COALESCE(o.user_hidden, 0) = 0
            ORDER BY o.id DESC
            LIMIT 10
            """,
            (user.id,),
        ) as cur:
            orders = await cur.fetchall()

        order_blocks: List[str] = []
        for oid, _, _, paid_at, prod_name, prod_emoji, plan_name, plan_emoji in orders:
            async with db.execute(
                """
                SELECT item_type, key_text, file_name FROM stocks
                WHERE order_id = ? OR (order_id IS NULL AND sold_to = ? AND sold_at = ?)
                ORDER BY id ASC
                """,
                (oid, user.id, paid_at or ""),
            ) as scur:
                st_rows = await scur.fetchall()

            key_parts = []
            for itype, ktext, fname in st_rows:
                if itype == "file":
                    key_parts.append(f"📁 {html.escape(fname or 'File')}")
                elif ktext:
                    key_parts.append(f"<code>{html.escape(ktext)}</code>")
            keys_str = "\n".join(key_parts) if key_parts else "<i>(គ្មានទិន្នន័យ Key)</i>"
            t_str = format_kh_display_time(paid_at)

            block = (
                f"- {tg_emoji(EMOJI_SUCCESS_PROD, '📦')} Products : {tg_emoji(prod_emoji, '')} <b>{html.escape(prod_name or 'Product')}</b>\n"
                f"- {tg_emoji(EMOJI_SUCCESS_PLAN, '🏷️')} Plan : {tg_emoji(plan_emoji, '')} <b>{html.escape(plan_name or 'Plan')}</b>\n"
                f"- {tg_emoji(EMOJI_SUCCESS_KEY, '🔑')} Key (s) :\n{keys_str}\n"
                f"- {tg_emoji(EMOJI_SUCCESS_TIME, '🕒')} time : <b>{t_str} (កម្ពុជា)</b>\n"
                f"-----------------------------------------"
            )
            order_blocks.append(block)

    if not order_blocks:
        body = "<i>មិនទាន់មានប្រវត្តិការបព្ជាទិញទេ។</i>"
    else:
        body = "\n".join(order_blocks)

    full_text = (
        f"{header_name}\n"
        f"{tg_emoji(EMOJI_ORD_HISTORY, '🧾')} ការបព្ជាទិញចុងក្រោយ <b>{total_orders}</b> ដង\n"
        f"-----------------------------------------\n"
        f"{body}"
    )

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                ikb_btn(
                    text="ឃ្លាទិន្នន័យការបព្ជាទិញ",
                    callback_data="ord:clear_history",
                    style="danger",
                    icon_custom_emoji_id=EMOJI_ORD_CLEAR,
                )
            ],
            [
                ikb_btn(
                    text="បិទម៊ុីនុយ",
                    callback_data="ord:close",
                    style="primary",
                    icon_custom_emoji_id=EMOJI_ORD_CLOSE,
                )
            ],
        ]
    )
    await message.answer(full_text, reply_markup=kb, parse_mode=ParseMode.HTML)


@router.callback_query(F.data == "ord:clear_history")
async def cb_clear_user_orders(callback: CallbackQuery) -> None:
    uid = callback.from_user.id
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE orders SET user_hidden = 1 WHERE user_id = ? AND status = 'paid'", (uid,))
        await db.commit()

    u_tag = f"@{html.escape(callback.from_user.username)}" if callback.from_user.username else "គ្មាន @"
    text = (
        f"<b>{html.escape(callback.from_user.full_name)}</b> - {u_tag}\n"
        f"{tg_emoji(EMOJI_ORD_HISTORY, '🧾')} ការបព្ជាទិញចុងក្រោយ <b>0</b> ដង\n"
        f"-----------------------------------------\n"
        f"<i>បានសម្អាតទិន្នន័យការបព្ជាទិញរួចរាល់!</i>"
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                ikb_btn(
                    text="បិទម៊ុីនុយ",
                    callback_data="ord:close",
                    style="primary",
                    icon_custom_emoji_id=EMOJI_ORD_CLOSE,
                )
            ]
        ]
    )
    await callback.message.edit_text(text, reply_markup=kb, parse_mode=ParseMode.HTML)
    await callback.answer("🗑️ បានឃ្លាទិន្នន័យការបព្ជាទិញរួចរាល់!", show_alert=True)


@router.callback_query(F.data == "ord:close")
async def cb_close_order_menu(callback: CallbackQuery) -> None:
    try:
        await callback.message.delete()
    except Exception:
        pass
    await callback.answer()


@router.callback_query(F.data == "buy:back_prods")
async def cb_back_products(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    products = await get_products_for_store()
    if not products:
        await callback.answer("មិនទាន់មានទំនិញទេ!", show_alert=True)
        return

    await send_or_edit_text(
        callback,
        f"{tg_emoji(EMOJI_PRODUCT, '🛒')} <b>សូមជ្រើសរើស Products</b>",
        reply_markup=build_products_keyboard(products),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("buy:prod:"))
async def cb_select_product(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    product_id = int(callback.data.split(":")[2])
    prod = await get_product(product_id)
    if not prod:
        await callback.answer("រកមិនឃើញ Product នេះទេ!", show_alert=True)
        return

    _, prod_name, prod_emoji, _, custom_text, media_type, media_file_id, prod_active = prod
    if not prod_active:
        await callback.answer("ម៉ូតកំពង់ Update", show_alert=True)
        return

    plans = await get_plans_by_product(product_id)
    if not plans:
        await callback.answer("Product នេះមិនទាន់មាន Plan ទេ!", show_alert=True)
        return

    buttons = []
    for plan_id, plan_name, price, plan_emoji, stock_count in plans:
        label = f"{plan_name} • ${price:.2f} (ស្តុក: {stock_count})"
        btn_style = "success" if stock_count > 0 else "danger"
        buttons.append(
            [
                ikb_btn(
                    text=label,
                    callback_data=f"buy:plan:{plan_id}",
                    style=btn_style,
                    icon_custom_emoji_id=plan_emoji,
                )
            ]
        )
    buttons.append(
        [
            ikb_btn(
                text="ត្រលប់ផលលិតផល",
                callback_data="buy:back_prods",
                style="danger",
                icon_custom_emoji_id=EMOJI_BACK,
            )
        ]
    )
    markup = InlineKeyboardMarkup(inline_keyboard=buttons)

    text = f"{tg_emoji(prod_emoji or EMOJI_PRODUCT, '📦')} <b>{html.escape(prod_name)}</b>"
    if custom_text:
        text += f"\n\n{custom_text}"

    if media_type in ("photo", "video") and media_file_id:
        try:
            await callback.message.delete()
        except Exception:
            pass
        if len(text) <= 1000:
            if media_type == "photo":
                await callback.message.answer_photo(
                    photo=media_file_id,
                    caption=text,
                    reply_markup=markup,
                    parse_mode=ParseMode.HTML,
                )
            else:
                await callback.message.answer_video(
                    video=media_file_id,
                    caption=text,
                    reply_markup=markup,
                    parse_mode=ParseMode.HTML,
                )
        else:
            # Long text (>1000 chars): send media first, then full text + buttons
            if media_type == "photo":
                await callback.message.answer_photo(photo=media_file_id)
            else:
                await callback.message.answer_video(video=media_file_id)
            await callback.message.answer(text, reply_markup=markup, parse_mode=ParseMode.HTML)
    else:
        await send_or_edit_text(callback, text, reply_markup=markup)
    await callback.answer()


async def build_payment_screen(plan_id: int, qty: int = 1) -> Tuple[str, InlineKeyboardMarkup]:
    plan = await get_plan(plan_id)
    if not plan:
        raise ValueError("រកមិនឃើញ Plan នេះទេ!")

    _, product_id, plan_name, unit_price, plan_emoji = plan
    prod = await get_product(product_id)
    prod_name = prod[1] if prod else "Product"
    prod_emoji = prod[2] if prod else EMOJI_ITEM
    stock_count = await get_stock_count(plan_id)
    total_price = round(unit_price * qty, 2)

    text = (
        f"{tg_emoji(EMOJI_PAY_HEADER, '💳')} <b>សូមរើសវិធីបង់ប្រាក់ខាងក្រោម</b>\n\n"
        f"{tg_emoji(EMOJI_ITEM, '📦')} ទំនិញ : {tg_emoji(prod_emoji, '')} <b>{html.escape(prod_name)}</b>\n"
        f"{tg_emoji(EMOJI_PACKAGE, '🏷️')} កព្ចាប់ : {tg_emoji(plan_emoji, '')} <b>{html.escape(plan_name)}</b>\n"
        f"{tg_emoji(EMOJI_STOCK, '📊')} ស្តុកមាន : <b>{stock_count}</b>\n"
        f"{tg_emoji(EMOJI_QTY, '🔢')} ចំនួនបរិមា : <b>{qty}</b>\n"
        f"{tg_emoji(EMOJI_PRICE, '💵')} តម្លៃ : <b>${total_price:.2f}</b>"
    )

    aba_on = (await get_setting("aba_enabled", "1")) == "1"
    mqr_on = (await get_setting("manual_qr_enabled", "0")) == "1"
    mqr_file = await get_setting("manual_qr_file_id")

    buttons = []
    if aba_on:
        buttons.append(
            [
                ikb_btn(
                    text="ACLEDA",
                    callback_data=f"pay:acleda:{plan_id}:{qty}",
                    style="primary",
                    icon_custom_emoji_id=EMOJI_ACLEDA,
                )
            ]
        )
    if mqr_on and mqr_file:
        buttons.append(
            [
                ikb_btn(
                    text="KHQR",
                    callback_data=f"pay:manual:{plan_id}:{qty}",
                    style="success",
                    icon_custom_emoji_id=EMOJI_KHQR_BTN,
                )
            ]
        )
    buttons.append(
        [
            ikb_btn(
                text="បញ្ចូលចំនួន",
                callback_data=f"buy:qty:{plan_id}",
                style="success",
                icon_custom_emoji_id=EMOJI_INPUT_QTY,
            )
        ]
    )
    buttons.append(
        [
            ikb_btn(
                text="ត្រលប់",
                callback_data=f"buy:prod:{product_id}",
                style="danger",
                icon_custom_emoji_id=EMOJI_BACK,
            )
        ]
    )
    return text, InlineKeyboardMarkup(inline_keyboard=buttons)


@router.callback_query(F.data.startswith("buy:plan:"))
async def cb_select_plan(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    plan_id = int(callback.data.split(":")[2])
    plan = await get_plan(plan_id)
    if plan:
        prod = await get_product(plan[1])
        if prod and not prod[7]:
            await callback.answer("ម៉ូតកំពង់ Update", show_alert=True)
            return
    stock_count = await get_stock_count(plan_id)
    if stock_count <= 0:
        await callback.answer("❌ អស់ស្តុកហើយ! សូមជ្រើសរើស Plan ផ្សេង ឬទាក់ទង Admin។", show_alert=True)
        return

    text, markup = await build_payment_screen(plan_id, qty=1)
    await send_or_edit_text(callback, text, reply_markup=markup)
    await callback.answer()


@router.callback_query(F.data.startswith("buy:qty:"))
async def cb_ask_qty(callback: CallbackQuery, state: FSMContext) -> None:
    plan_id = int(callback.data.split(":")[2])
    stock_count = await get_stock_count(plan_id)
    if stock_count <= 0:
        await callback.answer("❌ អស់ស្តុកហើយ!", show_alert=True)
        return

    await state.set_state(BuyStates.enter_qty)
    prompt_msg = await callback.message.answer(
        f"{tg_emoji(EMOJI_INPUT_QTY, '🔢')} សូមវាយបញ្ចូល <b>ចំនួនដែលអ្នកចង់ទិញ</b> (ពី 1 ដល់ {stock_count})៖",
        parse_mode=ParseMode.HTML,
    )
    await state.update_data(
        plan_id=plan_id,
        cleanup_msg_ids=[callback.message.message_id, prompt_msg.message_id],
    )
    await callback.answer()


@router.message(BuyStates.enter_qty)
async def st_enter_qty(message: Message, state: FSMContext, bot: Bot) -> None:
    data = await state.get_data()
    plan_id = data["plan_id"]
    cleanup_ids: List[int] = list(data.get("cleanup_msg_ids", []))
    cleanup_ids.append(message.message_id)
    stock_count = await get_stock_count(plan_id)

    raw = (message.text or "").strip()
    if not raw.isdigit() or int(raw) < 1:
        err = await message.answer("⚠️ សូមវាយបញ្ចូលលេខចំនួនត្រឹមត្រូវ (ឧ. 2)៖")
        cleanup_ids.append(err.message_id)
        await state.update_data(cleanup_msg_ids=cleanup_ids)
        return

    qty = int(raw)
    if qty > stock_count:
        err = await message.answer(
            f"⚠️ ស្តុកមានត្រឹមតែ <b>{stock_count}</b> ប៉ុណ្ណោះ! សូមបញ្ចូលចំនួនតូចជាង ឬស្មើ {stock_count}៖",
            parse_mode=ParseMode.HTML,
        )
        cleanup_ids.append(err.message_id)
        await state.update_data(cleanup_msg_ids=cleanup_ids)
        return

    await state.clear()
    for mid in cleanup_ids:
        try:
            await bot.delete_message(chat_id=message.chat.id, message_id=mid)
        except Exception:
            pass

    text, markup = await build_payment_screen(plan_id, qty=qty)
    await message.answer(text, reply_markup=markup, parse_mode=ParseMode.HTML)


# --- MANUAL KHQR FLOW (QRដៃ) ---
@router.callback_query(F.data.startswith("pay:manual:"))
async def cb_pay_manual(callback: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    parts = callback.data.split(":")
    plan_id = int(parts[2])
    qty = int(parts[3]) if len(parts) > 3 else 1

    mqr_file = await get_setting("manual_qr_file_id")
    if not mqr_file:
        await callback.answer("⚠️ Admin មិនទាន់បានកំណត់ QR ដៃទេ!", show_alert=True)
        return

    plan = await get_plan(plan_id)
    if not plan:
        await callback.answer("រកមិនឃើញ Plan នេះទេ!", show_alert=True)
        return

    _, product_id, plan_name, unit_price, _ = plan
    prod = await get_product(product_id)
    prod_name = prod[1] if prod else "Product"
    stock_count = await get_stock_count(plan_id)
    if stock_count < qty:
        await callback.answer(f"❌ ស្តុកមានត្រឹមតែ {stock_count} ប៉ុណ្ណោះ!", show_alert=True)
        return

    total_amount = round(unit_price * qty, 2)
    try:
        await callback.message.delete()
    except Exception:
        pass

    caption = (
        f"{tg_emoji(EMOJI_MANUAL_QR_HDR, '🏦')} <b>KHQR ដោយដៃផ្ទាល់របស់អេតមីន</b>\n\n"
        f"{tg_emoji(EMOJI_ALERT_PROD, '📦')} Product - Plan : <b>{html.escape(prod_name)} - {html.escape(plan_name)} (x{qty})</b>\n"
        f"{tg_emoji(EMOJI_PRICE, '💵')} តម្លៃ : <b>${total_amount:.2f}</b>\n"
        f"{tg_emoji(EMOJI_ALERT_DISCOUNT, '📌')} បព្ជាក់៖ ពេលផ្ទេររួចសូមថតវិក្កយមួយសម្លឹកផ្ញើចូលបតមកដើម្បីអោយអេតមីនពិនិត្យមើល ។"
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[[ikb_btn("❌ បោះបង់", callback_data="pay:manual_cancel", style="danger")]]
    )
    sent_qr = await bot.send_photo(
        chat_id=callback.message.chat.id,
        photo=mqr_file,
        caption=caption,
        reply_markup=kb,
        parse_mode=ParseMode.HTML,
    )

    await state.set_state(BuyStates.upload_manual_receipt)
    await state.update_data(
        product_id=product_id,
        plan_id=plan_id,
        qty=qty,
        total_amount=total_amount,
        qr_msg_id=sent_qr.message_id,
    )
    await callback.answer()


@router.callback_query(F.data == "pay:manual_cancel")
async def cb_manual_cancel(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    try:
        await callback.message.delete()
    except Exception:
        pass
    await callback.answer("❌ បានបោះបង់ការបង់ប្រាក់។", show_alert=True)


@router.message(BuyStates.upload_manual_receipt)
async def st_upload_manual_receipt(message: Message, state: FSMContext, bot: Bot) -> None:
    if not message.photo:
        await message.answer("📸 សូមផ្ញើ <b>រូបភាពវិក្កយបត្រ (Photo)</b> មកដើម្បីអោយអេតមីនពិនិត្យ!", parse_mode=ParseMode.HTML)
        return

    data = await state.get_data()
    await state.clear()

    product_id = data["product_id"]
    plan_id = data["plan_id"]
    qty = data["qty"]
    total_amount = data["total_amount"]
    user = message.from_user
    receipt_photo_id = message.photo[-1].file_id

    payment_id = f"MAN-{int(now_kh_dt().timestamp())}-{user.id}"
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            """
            INSERT INTO orders (user_id, product_id, plan_id, qty, amount, payment_id, status, qr_message_id, created_at)
            VALUES (?, ?, ?, ?, ?, ?, 'waiting_verify', ?, ?)
            """,
            (user.id, product_id, plan_id, qty, total_amount, payment_id, data.get("qr_msg_id"), now_kh_db_str()),
        )
        order_id = cur.lastrowid

        # Customer history summary
        paid_cnt, total_spent = await (
            await db.execute(
                "SELECT COUNT(*), COALESCE(SUM(amount), 0) FROM orders WHERE user_id = ? AND status = 'paid'",
                (user.id,),
            )
        ).fetchone()
        async with db.execute(
            "SELECT payment_id, amount, paid_at FROM orders WHERE user_id = ? AND status = 'paid' ORDER BY id DESC LIMIT 3",
            (user.id,),
        ) as hcur:
            recent_hist = await hcur.fetchall()
        await db.commit()

    prod = await get_product(product_id)
    plan = await get_plan(plan_id)
    prod_name = prod[1] if prod else "Product"
    plan_name = plan[2] if plan else "Plan"

    hist_lines = [
        f"• <code>{h_pid}</code> (${h_amt:.2f} | {h_dt})"
        for h_pid, h_amt, h_dt in recent_hist
    ]
    hist_text = "\n".join(hist_lines) if hist_lines else "<i>មិនទាន់មានប្រវត្តិទិញពីមុនទេ</i>"

    u_tag = f"@{html.escape(user.username)}" if user.username else "គ្មាន @"
    admin_caption = (
        f"🧾 <b>មានវិក្កយបត្រថ្មីត្រូវពិនិត្យ (QR ដៃ)</b>\n\n"
        f"👤 អតិថិជន : <b>{html.escape(user.full_name)}</b> ({u_tag})\n"
        f"🆔 User ID : <code>{user.id}</code>\n"
        f"📦 Product - Plan : <b>{html.escape(prod_name)} - {html.escape(plan_name)} (x{qty})</b>\n"
        f"💵 តម្លៃ : <b>${total_amount:.2f}</b>\n"
        f"🕒 ម៉ោង : <b>{now_kh_str()}</b>\n\n"
        f"📜 <b>ប្រវត្តិទិញរបស់អតិថិជន</b> (សរុប {paid_cnt} ដង | ${total_spent:.2f}):\n{hist_text}"
    )

    adm_kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                ikb_btn("✅ បព្ជាក់", callback_data=f"man:approve:{payment_id}"),
                ikb_btn("❌ បោះបង់", callback_data=f"man:reject:{payment_id}"),
            ],
            [
                ikb_btn("💬 វាយសារ", callback_data=f"man:msg:{user.id}"),
            ],
        ]
    )

    for adm_id in all_admin_ids():
        try:
            await bot.send_photo(
                chat_id=adm_id,
                photo=receipt_photo_id,
                caption=admin_caption,
                reply_markup=adm_kb,
                parse_mode=ParseMode.HTML,
            )
        except Exception:
            pass

    await message.answer(
        "✅ បានផ្ញើវិក្កយបត្រទៅអេតមីនរួចរាល់! សូមរង់ចាំអេតមីនពិនិត្យ និងបញ្ជាក់បន្តិចណាបង 🙏"
    )


@router.callback_query(F.data.startswith("man:approve:"))
async def cb_manual_approve(callback: CallbackQuery, bot: Bot) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer("គ្មានសិទ្ធិ!", show_alert=True)
        return
    payment_id = callback.data.split(":", 2)[2]
    ok, msg = await fulfill_paid_order(bot, payment_id)
    if ok:
        try:
            await callback.message.edit_caption(
                caption=(callback.message.caption or "") + f"\n\n✅ <b>បានបញ្ជាក់ដោយ {html.escape(callback.from_user.full_name)}</b>",
                parse_mode=ParseMode.HTML,
            )
        except Exception:
            pass
    await callback.answer(msg, show_alert=True)


@router.callback_query(F.data.startswith("man:reject:"))
async def cb_manual_reject(callback: CallbackQuery, bot: Bot) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer("គ្មានសិទ្ធិ!", show_alert=True)
        return
    payment_id = callback.data.split(":", 2)[2]
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT user_id, status FROM orders WHERE payment_id = ?", (payment_id,)) as cur:
            row = await cur.fetchone()
        if not row or row[1] != "waiting_verify":
            await callback.answer("ការបញ្ជាទិញនេះត្រូវបានដោះស្រាយរួចហើយ!", show_alert=True)
            return
        user_id = row[0]
        await db.execute("UPDATE orders SET status = 'rejected' WHERE payment_id = ?", (payment_id,))
        await db.commit()

    try:
        await bot.send_message(
            chat_id=user_id,
            text="❌ <b>វិក្កយបត្ររបស់អ្នកត្រូវបានបដិសេធដោយអេតមីន!</b> សូមពិនិត្យម្ដងទៀត ឬទាក់ទងអេតមីន។",
            parse_mode=ParseMode.HTML,
        )
    except Exception:
        pass
    try:
        await callback.message.edit_caption(
            caption=(callback.message.caption or "") + f"\n\n❌ <b>បានបោះបង់ដោយ {html.escape(callback.from_user.full_name)}</b>",
            parse_mode=ParseMode.HTML,
        )
    except Exception:
        pass
    await callback.answer("❌ បានបោះបង់វិក្កយបត្ររួចរាល់!", show_alert=True)


@router.callback_query(F.data.startswith("man:msg:"))
async def cb_manual_msg_prompt(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        return
    target_uid = int(callback.data.split(":")[2])
    await state.set_state(AdminStates.reply_customer_msg)
    await state.update_data(target_uid=target_uid)
    await callback.message.answer(
        f"💬 សូមវាយសារផ្ញើទៅកាន់អតិថិជន <code>{target_uid}</code> (អាចផ្ញើ Text ឬរូបភាព)៖",
        parse_mode=ParseMode.HTML,
    )
    await callback.answer()


@router.message(AdminStates.reply_customer_msg)
async def st_manual_msg_send(message: Message, state: FSMContext, bot: Bot) -> None:
    if not is_admin(message.from_user.id):
        return
    data = await state.get_data()
    target_uid = data["target_uid"]
    await state.clear()
    try:
        await bot.copy_message(chat_id=target_uid, from_chat_id=message.chat.id, message_id=message.message_id)
        await message.answer(f"✅ បានផ្ញើសារទៅកាន់ <code>{target_uid}</code> រួចរាល់!", parse_mode=ParseMode.HTML)
    except Exception as exc:
        await message.answer(f"❌ មិនអាចផ្ញើសារបានទេ៖ {exc}")


# --- ACLEDA (khqrpay.site API) ---
@router.callback_query(F.data.startswith("pay:acleda:"))
async def cb_pay_acleda(callback: CallbackQuery, bot: Bot) -> None:
    parts = callback.data.split(":")
    plan_id = int(parts[2])
    qty = int(parts[3]) if len(parts) > 3 else 1

    plan = await get_plan(plan_id)
    if not plan:
        await callback.answer("រកមិនឃើញ Plan នេះទេ!", show_alert=True)
        return

    _, product_id, plan_name, unit_price, _ = plan
    prod = await get_product(product_id)
    prod_name = prod[1] if prod else "Product"

    stock_count = await get_stock_count(plan_id)
    if stock_count < qty:
        await callback.answer(f"❌ ស្តុកមានត្រឹមតែ {stock_count} ប៉ុណ្ណោះ!", show_alert=True)
        return

    total_amount = round(unit_price * qty, 2)

    await callback.answer()
    loading_msg = await callback.message.edit_text("⏳ កំពុងបង្កើត QR ...")

    try:
        api_resp = await create_aba_qr(total_amount)
        payment_id, qr_string, qr_image_val, checkout_url = extract_qr_fields(api_resp)
        if not payment_id:
            raise ValueError(f"API មិនបានត្រឡប់ Payment ID មកវិញទេ: {api_resp}")
    except Exception as exc:
        logger.exception("khqrpay.site create_aba_qr failed")
        await loading_msg.edit_text(
            f"❌ មិនអាចបង្កើត QR បានទេ៖ <code>{html.escape(str(exc))}</code>",
            parse_mode=ParseMode.HTML,
        )
        return

    try:
        api_qr_bytes = await download_qr_image_bytes(qr_image_val) if qr_image_val else None
        mascot_path = await get_setting("qr_mascot_path")
        png_bytes = await asyncio.to_thread(build_styled_qr_png, qr_string, api_qr_bytes, mascot_path, total_amount)
    except Exception as exc:
        logger.exception("QR image generation failed")
        await loading_msg.edit_text(
            f"❌ មានបញ្ហាក្នុងការគូរូប QR៖ <code>{html.escape(str(exc))}</code>",
            parse_mode=ParseMode.HTML,
        )
        return

    try:
        await bot.delete_message(chat_id=callback.message.chat.id, message_id=loading_msg.message_id)
    except Exception:
        pass

    caption = (
        f"{tg_emoji(EMOJI_ACLEDA, '🏦')} <b>បង់ប្រាក់តាមរយៈ ACLEDA Mobile</b>\n\n"
        f"- {tg_emoji(EMOJI_PRICE, '💵')} តម្លៃ : <b>${total_amount:.2f}</b>\n"
        f"- {tg_emoji(EMOJI_PRODUCT, '📦')} Product : <b>{html.escape(prod_name)}</b>\n"
        f"- {tg_emoji(EMOJI_PLAN, '🏷️')} Plan : <b>{html.escape(plan_name)}</b> (x{qty})\n"
        f"- {tg_emoji(EMOJI_TX_ID, '🆔')} លេខសម្គាល់ប្រវត្តិការ : <code>{html.escape(payment_id)}</code>\n"
        f"- {tg_emoji(EMOJI_AUTO_DELIVERY, '⚡')} ពេលអ្នកផ្ទេររួចប្រព័ន្ធនឹងទម្លាក់ Key / file ទៅអោយស្វ័យប្រវត្តិមង ។"
    )

    qr_markup = InlineKeyboardMarkup(
        inline_keyboard=[
            [ikb_btn("🔄 Check Payment", callback_data=f"pay:check:{payment_id}", style="success")],
            [ikb_btn("❌ បោះបង់", callback_data=f"pay:cancel:{payment_id}", style="danger")],
        ]
    )

    sent_qr = await bot.send_photo(
        chat_id=callback.message.chat.id,
        photo=BufferedInputFile(png_bytes, filename=f"khqr_{payment_id}.png"),
        caption=caption,
        reply_markup=qr_markup,
        parse_mode=ParseMode.HTML,
    )

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            INSERT INTO orders (user_id, product_id, plan_id, qty, amount, payment_id, qr_string, checkout_url, status, qr_message_id, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)
            """,
            (
                callback.from_user.id,
                product_id,
                plan_id,
                qty,
                total_amount,
                payment_id,
                qr_string or "",
                checkout_url or "",
                sent_qr.message_id,
                now_kh_db_str(),
            ),
        )
        await db.commit()

    task = asyncio.create_task(
        auto_poll_payment(bot, callback.message.chat.id, sent_qr.message_id, payment_id)
    )
    active_poll_tasks[payment_id] = task


async def fulfill_paid_order(bot: Bot, payment_id: str) -> Tuple[bool, str]:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("BEGIN IMMEDIATE")
        async with db.execute(
            "SELECT id, user_id, product_id, plan_id, COALESCE(qty, 1), amount, status, qr_message_id FROM orders WHERE payment_id = ?",
            (payment_id,),
        ) as cur:
            order = await cur.fetchone()

        if not order:
            await db.rollback()
            return False, "រកមិនឃើញការបញ្ជាទិញទេ។"

        order_id, user_id, product_id, plan_id, qty, amount, status, qr_message_id = order
        if status == "paid":
            await db.rollback()
            return True, "ការបញ្ជាទិញនេះបានទទួលរួចរាល់ហើយ!"

        async with db.execute(
            "SELECT id, item_type, key_text, file_id, file_name FROM stocks WHERE plan_id = ? AND is_sold = 0 ORDER BY id ASC LIMIT ?",
            (plan_id, qty),
        ) as cur:
            stocks = await cur.fetchall()

        paid_time_display = now_kh_str()
        await db.execute(
            "UPDATE orders SET status = 'paid', paid_at = ? WHERE id = ?",
            (now_kh_db_str(), order_id),
        )
        for st in stocks:
            await db.execute(
                "UPDATE stocks SET is_sold = 1, sold_to = ?, sold_at = ?, order_id = ? WHERE id = ?",
                (user_id, now_kh_db_str(), order_id, st[0]),
            )
        await db.commit()

    if qr_message_id:
        try:
            await bot.delete_message(chat_id=user_id, message_id=qr_message_id)
        except Exception:
            pass

    prod = await get_product(product_id)
    plan = await get_plan(plan_id)
    prod_name = prod[1] if prod else "Product"
    prod_emoji = prod[2] if prod else None
    guide_url = prod[3] if prod else None
    plan_name = plan[2] if plan else "Plan"
    plan_emoji = plan[4] if plan else None

    if not stocks:
        await bot.send_message(
            chat_id=user_id,
            text=(
                f"{tg_emoji(EMOJI_SUCCESS_TITLE, '✅')} <b>ការបព្ជាទិញបានជោគជ័យហើយ!</b>\n"
                f"⚠️ សូមអភ័យទោស ស្តុកសម្រាប់ {html.escape(prod_name)} - {html.escape(plan_name)} អស់បណ្ដោះអាសន្ន។ "
                f"សូមទាក់ទង Admin ដើម្បីទទួលទំនិញ!"
            ),
            parse_mode=ParseMode.HTML,
        )
        return True, "បង់ប្រាក់ជោគជ័យ (ស្តុកអស់)!"

    guide_markup = None
    if guide_url:
        guide_markup = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    ikb_btn(
                        text="របៀបដាក់",
                        url=guide_url,
                        style="primary",
                        icon_custom_emoji_id=EMOJI_SUCCESS_GUIDE_BTN,
                    )
                ]
            ]
        )

    text_keys = [st[2] or "" for st in stocks if st[1] != "file"]
    file_stocks = [st for st in stocks if st[1] == "file" and st[3]]

    keys_display = "\n".join(f"<code>{html.escape(k)}</code>" for k in text_keys) if text_keys else "<i>(សូមមើល File ខាងក្រោម)</i>"

    receipt_text = (
        f"{tg_emoji(EMOJI_SUCCESS_TITLE, '✅')} <b>ការបព្ជាទិញបានជោគជ័យហើយ!</b>\n\n"
        f"{tg_emoji(EMOJI_SUCCESS_PROD, '📦')} Product : <b>{html.escape(prod_name)}</b>\n"
        f"{tg_emoji(EMOJI_SUCCESS_PLAN, '🏷️')} Plan : <b>{html.escape(plan_name)}</b>\n"
        f"{tg_emoji(EMOJI_SUCCESS_PRICE, '💵')} Price : <b>${amount:.2f}</b>\n"
        f"{tg_emoji(EMOJI_SUCCESS_KEY, '🔑')} You Key (s) :\n{keys_display}\n"
        f"{tg_emoji(EMOJI_SUCCESS_TIME, '🕒')} ម៉ោង : <b>{paid_time_display} (កម្ពុជា)</b>\n\n"
        f"{tg_emoji(EMOJI_SUCCESS_THANKS, '🙏')} សូមអរគុណបងសម្រាប់ការគាំទ្រ។"
    )

    if file_stocks and not text_keys:
        for idx, st in enumerate(file_stocks):
            await bot.send_document(
                chat_id=user_id,
                document=st[3],
                caption=receipt_text if idx == 0 else None,
                reply_markup=guide_markup if idx == 0 else None,
                parse_mode=ParseMode.HTML,
            )
    else:
        await bot.send_message(
            chat_id=user_id,
            text=receipt_text,
            reply_markup=guide_markup,
            parse_mode=ParseMode.HTML,
        )
        for st in file_stocks:
            await bot.send_document(
                chat_id=user_id,
                document=st[3],
                caption=f"🔑 <code>{html.escape(st[2])}</code>" if st[2] else None,
                parse_mode=ParseMode.HTML,
            )

    # Send order receipt to Group (with Key count only, exact Cambodia time)
    asyncio.create_task(
        send_group_order_receipt(bot, prod_name, plan_name, amount, len(stocks), paid_time_display)
    )

    # Check remaining stock and send low/sold-out alert to Users ONLY
    remaining = await get_stock_count(plan_id)
    if remaining <= 2:
        alert_text = (
            f"{tg_emoji(EMOJI_ALERT_OUT, '⚠️')} <b>ស្តុកបានលក់អស់ហើយ!</b>\n"
            f"{tg_emoji(EMOJI_ALERT_PROD, '📦')} ទំនិញ : {tg_emoji(prod_emoji, '')} <b>{html.escape(prod_name)}</b> • "
            f"{tg_emoji(plan_emoji, '')} <b>{html.escape(plan_name)}</b>\n"
            f"{tg_emoji(EMOJI_ALERT_DISCOUNT, '📊')} នៅសល់ : <b>{remaining}</b>\n"
            f"{tg_emoji(EMOJI_ALERT_OUT_TAP, '👇')} ចុច ទិញឥឡូវនេះ ខាងក្រោមដើម្បីទិញ ។"
        )
        asyncio.create_task(
            broadcast_html_with_buy_btn(
                bot,
                alert_text,
                plan_id,
                btn_style="danger" if remaining == 0 else "primary",
                btn_emoji=EMOJI_ALERT_BUY,
            )
        )

    return True, "ទូទាត់ជោគជ័យ និងបានផ្ញើទំនិញជូនរួចរាល់!"


async def auto_poll_payment(bot: Bot, chat_id: int, qr_message_id: int, payment_id: str) -> None:
    elapsed = 0
    try:
        while elapsed < QR_EXPIRE_SECONDS:
            await asyncio.sleep(QR_POLL_INTERVAL_SECONDS)
            elapsed += QR_POLL_INTERVAL_SECONDS

            async with aiosqlite.connect(DB_PATH) as db:
                async with db.execute("SELECT status FROM orders WHERE payment_id = ?", (payment_id,)) as cur:
                    row = await cur.fetchone()
                    if not row or row[0] != "pending":
                        return

            try:
                resp = await check_aba_payment(payment_id)
                if is_payment_paid(resp):
                    await fulfill_paid_order(bot, payment_id)
                    return
            except Exception as exc:
                logger.debug("Poll check error for %s: %s", payment_id, exc)

        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "UPDATE orders SET status = 'expired' WHERE payment_id = ? AND status = 'pending'",
                (payment_id,),
            )
            await db.commit()
        try:
            await bot.delete_message(chat_id=chat_id, message_id=qr_message_id)
        except Exception:
            pass
        await bot.send_message(
            chat_id=chat_id,
            text=f"⌛ QR <code>{html.escape(payment_id)}</code> បានផុតកំណត់ហើយ (10 នាទី)។ សូមចុចទិញម្ដងទៀត។",
            parse_mode=ParseMode.HTML,
        )
    finally:
        active_poll_tasks.pop(payment_id, None)


@router.callback_query(F.data.startswith("pay:check:"))
async def cb_check_payment(callback: CallbackQuery, bot: Bot) -> None:
    payment_id = callback.data.split(":", 2)[2]
    try:
        resp = await check_aba_payment(payment_id)
        if is_payment_paid(resp):
            _, msg = await fulfill_paid_order(bot, payment_id)
            await callback.answer(f"✅ {msg}", show_alert=True)
            task = active_poll_tasks.pop(payment_id, None)
            if task and not task.done():
                task.cancel()
        else:
            await callback.answer("⏳ មិនទាន់ឃើញការទូទាត់នៅឡើយទេ! សូមស្កេនបង់ប្រាក់រួចចុចម្ដងទៀត។", show_alert=True)
    except Exception as exc:
        await callback.answer(f"❌ មានបញ្ហា៖ {exc}", show_alert=True)


@router.callback_query(F.data.startswith("pay:cancel:"))
async def cb_cancel_payment(callback: CallbackQuery, bot: Bot) -> None:
    payment_id = callback.data.split(":", 2)[2]
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE orders SET status = 'cancelled' WHERE payment_id = ? AND status = 'pending'",
            (payment_id,),
        )
        await db.commit()
    task = active_poll_tasks.pop(payment_id, None)
    if task and not task.done():
        task.cancel()
    try:
        await bot.delete_message(chat_id=callback.message.chat.id, message_id=callback.message.message_id)
    except Exception:
        pass
    await callback.answer("❌ បានបោះបង់ការទូទាត់។", show_alert=True)


# ==============================================================================
# ADMIN PANEL
# ==============================================================================
@router.message(Command("admin"))
@router.message(F.text == "⚙️ Admin Panel")
async def open_admin_panel(message: Message, state: FSMContext) -> None:
    if not message.from_user or not is_admin(message.from_user.id):
        return
    await state.clear()
    kb = await admin_menu_keyboard()
    await message.answer(
        "⚙️ <b>ផ្ទាំងគ្រប់គ្រង Admin Panel</b>\nសូមជ្រើសរើសមុខងារខាងក្រោម៖",
        reply_markup=kb,
        parse_mode=ParseMode.HTML,
    )


@router.callback_query(F.data == "adm:home")
async def cb_admin_home(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer("គ្មានសិទ្ធិ!", show_alert=True)
        return
    await state.clear()
    kb = await admin_menu_keyboard()
    await callback.message.edit_text(
        "⚙️ <b>ផ្ទាំងគ្រប់គ្រង Admin Panel</b>\nសូមជ្រើសរើសមុខងារខាងក្រោម៖",
        reply_markup=kb,
        parse_mode=ParseMode.HTML,
    )
    await callback.answer()


# --- Toggle ABA & Manual QR & Settings Menu ---
@router.callback_query(F.data == "adm:settings_menu")
async def cb_adm_settings_menu(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        return
    await state.clear()
    kb = await settings_menu_keyboard()
    await callback.message.edit_text(
        "⚙️ <b>ការកំណត់ម៊ីនុយ</b>\nសូមជ្រើសរើសការកំណត់ខាងក្រោម៖",
        reply_markup=kb,
        parse_mode=ParseMode.HTML,
    )
    await callback.answer()

@router.callback_query(F.data == "adm:toggle_aba")
async def cb_adm_toggle_aba(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    cur = await get_setting("aba_enabled", "1")
    new_val = "0" if cur == "1" else "1"
    await set_setting("aba_enabled", new_val)
    kb = await settings_menu_keyboard()
    await callback.message.edit_reply_markup(reply_markup=kb)
    await callback.answer("✅ បានបើក ABA!" if new_val == "1" else "🔴 បានបិទ ABA!", show_alert=True)


@router.callback_query(F.data == "adm:toggle_manual_qr")
async def cb_adm_toggle_manual_qr(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    cur = await get_setting("manual_qr_enabled", "0")
    new_val = "0" if cur == "1" else "1"
    if new_val == "1" and not await get_setting("manual_qr_file_id"):
        await callback.answer("⚠️ សូមកំណត់ QR ដៃ (🖼️ កំណត់ QRដៃ) ជាមុនសិន!", show_alert=True)
        return
    await set_setting("manual_qr_enabled", new_val)
    kb = await settings_menu_keyboard()
    await callback.message.edit_reply_markup(reply_markup=kb)
    await callback.answer("🟢 បានបើក QR ដៃ!" if new_val == "1" else "🔴 បានបិទ QR ដៃ!", show_alert=True)


@router.callback_query(F.data == "adm:set_manual_qr")
async def cb_adm_set_manual_qr(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        return
    await state.set_state(AdminStates.set_manual_qr)
    await callback.message.edit_text(
        "🖼️ <b>កំណត់ QR ដៃ</b>\n\nសូមផ្ញើ <b>រូបភាព QR (Photo)</b> របស់អេតមីនមកឥឡូវនេះ៖",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[ikb_btn("❌ បោះបង់", callback_data="adm:settings_menu")]]
        ),
        parse_mode=ParseMode.HTML,
    )
    await callback.answer()


@router.message(AdminStates.set_manual_qr)
async def st_set_manual_qr(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    if not message.photo:
        await message.answer("⚠️ សូមផ្ញើជារូបភាព QR (Photo)!")
        return
    await set_setting("manual_qr_file_id", message.photo[-1].file_id)
    await state.clear()
    kb = await admin_menu_keyboard()
    await message.answer(
        "✅ បានរក្សាទុក <b>QR ដៃ</b> រួចរាល់! សូមចុចប៊ូតុង <b>🟢 បើក QR</b> ដើម្បីបង្ហាញជូនអតិថិជន។",
        reply_markup=kb,
        parse_mode=ParseMode.HTML,
    )


# --- 👥 អេតអេតមីន (View / Add / Remove Admins; Owners Protected) ---
@router.callback_query(F.data == "adm:admins_menu")
async def cb_adm_admins_menu(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [ikb_btn("👀 មើល អេតមីន", callback_data="adm:admins_view")],
            [ikb_btn("➕ អេត មីន", callback_data="adm:admins_add")],
            [ikb_btn("➖ ដកអេតមីន", callback_data="adm:admins_del_list")],
            [ikb_btn("⬅️ ត្រឡប់ក្រោយ", callback_data="adm:settings_menu")],
        ]
    )
    await callback.message.edit_text(
        "👥 <b>គ្រប់គ្រងអេតមីន</b>\nសូមជ្រើសរើស៖",
        reply_markup=kb,
        parse_mode=ParseMode.HTML,
    )
    await callback.answer()


@router.callback_query(F.data == "adm:admins_view")
async def cb_adm_admins_view(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    lines = ["👥 <b>បញ្ជីអេតមីនទាំងអស់</b>\n"]
    for oid in sorted(OWNER_IDS):
        lines.append(f"👑 Owner : <code>{oid}</code>")
    for aid in sorted(dynamic_admins):
        if aid not in OWNER_IDS:
            lines.append(f"🛡️ Admin : <code>{aid}</code>")
    kb = InlineKeyboardMarkup(
        inline_keyboard=[[ikb_btn("⬅️ ត្រឡប់ក្រោយ", callback_data="adm:admins_menu")]]
    )
    await callback.message.edit_text("\n".join(lines), reply_markup=kb, parse_mode=ParseMode.HTML)
    await callback.answer()


@router.callback_query(F.data == "adm:admins_add")
async def cb_adm_admins_add(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        return
    await state.set_state(AdminStates.add_admin_id)
    await callback.message.edit_text(
        "➕ សូមបញ្ចូល <b>Telegram User ID</b> របស់អ្នកដែលចង់តែងតាំងជា Admin៖",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[ikb_btn("❌ បោះបង់", callback_data="adm:admins_menu")]]
        ),
        parse_mode=ParseMode.HTML,
    )
    await callback.answer()


@router.message(AdminStates.add_admin_id)
async def st_add_admin_id(message: Message, state: FSMContext, bot: Bot) -> None:
    if not is_admin(message.from_user.id):
        return
    raw = (message.text or "").strip()
    if not raw.isdigit():
        await message.answer("⚠️ សូមបញ្ចូល User ID ជាលេខ (ឧ. 123456789)៖")
        return
    new_aid = int(raw)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR IGNORE INTO admins (user_id, added_by, created_at) VALUES (?, ?, ?)",
            (new_aid, message.from_user.id, now_kh_db_str()),
        )
        await db.commit()
    await refresh_dynamic_admins()
    await state.clear()

    try:
        await bot.send_message(
            chat_id=new_aid,
            text="🛡️ អ្នកត្រូវបានតែងតាំងជា <b>Admin</b> រួចរាល់!",
            reply_markup=main_reply_keyboard(new_aid),
            parse_mode=ParseMode.HTML,
        )
    except Exception:
        pass

    kb = await admin_menu_keyboard()
    await message.answer(
        f"✅ បានបន្ថែម <code>{new_aid}</code> ជា Admin រួចរាល់!",
        reply_markup=kb,
        parse_mode=ParseMode.HTML,
    )


@router.callback_query(F.data == "adm:admins_del_list")
async def cb_adm_admins_del_list(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    rows = []
    for oid in sorted(OWNER_IDS):
        rows.append([ikb_btn(f"👑 Owner: {oid}", callback_data=f"adm:admins_del:{oid}")])
    for aid in sorted(dynamic_admins):
        if aid not in OWNER_IDS:
            rows.append([ikb_btn(f"🗑️ ដក Admin: {aid}", callback_data=f"adm:admins_del:{aid}")])
    rows.append([ikb_btn("⬅️ ត្រឡប់ក្រោយ", callback_data="adm:admins_menu")])
    await callback.message.edit_text(
        "➖ <b>ដកអេតមីន</b>\nចុចលើ Admin ដែលចង់ដក៖",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        parse_mode=ParseMode.HTML,
    )
    await callback.answer()


@router.callback_query(F.data.startswith("adm:admins_del:"))
async def cb_adm_admins_del_exec(callback: CallbackQuery, bot: Bot) -> None:
    if not is_admin(callback.from_user.id):
        return
    target_id = int(callback.data.split(":")[2])
    if is_owner(target_id):
        await callback.answer("⛔ មិនអាចដក Owner ចេញពីអេតមីនបានទេ!", show_alert=True)
        return

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM admins WHERE user_id = ?", (target_id,))
        await db.commit()
    await refresh_dynamic_admins()

    try:
        await bot.send_message(
            chat_id=target_id,
            text="ℹ️ សិទ្ធិ Admin របស់អ្នកត្រូវបានដកចេញហើយ។",
            reply_markup=main_reply_keyboard(target_id),
        )
    except Exception:
        pass

    await callback.answer("🗑️ បានដក Admin រួចរាល់!", show_alert=True)
    await cb_adm_admins_del_list(callback)


# --- 📢 គ្រុបវិក្កយប័ត្រ ---
@router.callback_query(F.data == "adm:set_receipt_group")
async def cb_adm_set_receipt_group(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        return
    cur = await get_setting("receipt_group_id") or "មិនទាន់កំណត់"
    await state.set_state(AdminStates.set_receipt_group)
    await callback.message.edit_text(
        f"📢 <b>កំណត់គ្រុបវិក្កយប័ត្រ</b> (បច្ចុប្បន្ន: <code>{html.escape(cur)}</code>)\n\n"
        f"សូមបញ្ចូល <b>Group ID</b> (ឧ. <code>-1001234567890</code>) ឬ <b>@Username</b> របស់ Group "
        f"(ត្រូវដាក់ Bot ចូលជា Admin ក្នុង Group នោះផង)\n<i>(ឬវាយ <code>clear</code> ដើម្បីបិទ)</i>៖",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[ikb_btn("❌ បោះបង់", callback_data="adm:settings_menu")]]
        ),
        parse_mode=ParseMode.HTML,
    )
    await callback.answer()


@router.message(AdminStates.set_receipt_group)
async def st_set_receipt_group(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    raw = (message.text or "").strip()
    if raw.lower() == "clear":
        await set_setting("receipt_group_id", None)
    else:
        await set_setting("receipt_group_id", raw)
    await state.clear()
    kb = await admin_menu_keyboard()
    await message.answer(
        "✅ បានរក្សាទុក <b>គ្រុបវិក្កយប័ត្រ</b> រួចរាល់!",
        reply_markup=kb,
        parse_mode=ParseMode.HTML,
    )


# --- 🛒 បង្កើត Product ---
@router.callback_query(F.data == "adm:add_prod")
async def cb_adm_add_prod(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        return
    await state.set_state(AdminStates.add_prod_name)
    await callback.message.edit_text(
        "🛒 <b>បង្កើត Product ថ្មី</b>\n\nសូមវាយបញ្ចូល <b>ឈ្មោះ Product</b>៖",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[ikb_btn("❌ បោះបង់", callback_data="adm:home")]]
        ),
        parse_mode=ParseMode.HTML,
    )
    await callback.answer()


@router.message(AdminStates.add_prod_name)
async def st_add_prod_name(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    await state.update_data(prod_name=(message.text or "").strip())
    await state.set_state(AdminStates.add_prod_emoji)
    await message.answer(
        "✨ សូមផ្ញើ <b>Emoji Premium</b> ដោយផ្ទាល់ ឬវាយ <b>Emoji ID</b> សម្រាប់ Product នេះ\n"
        "<i>(ឬវាយពាក្យ <code>skip</code> បើមិនដាក់)</i>៖",
        parse_mode=ParseMode.HTML,
    )


@router.message(AdminStates.add_prod_emoji)
async def st_add_prod_emoji(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    emoji_id = extract_custom_emoji_id(message)
    data = await state.get_data()
    prod_name = data["prod_name"]

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("INSERT INTO products (name, emoji_id) VALUES (?, ?)", (prod_name, emoji_id))
        await db.commit()

    await state.clear()
    kb = await admin_menu_keyboard()
    await message.answer(
        f"✅ បានបង្កើត Product <b>{html.escape(prod_name)}</b> រួចរាល់! (Emoji ID: <code>{emoji_id or 'None'}</code>)",
        reply_markup=kb,
        parse_mode=ParseMode.HTML,
    )


# --- 🛍️ បង្កើត Plan ---
@router.callback_query(F.data == "adm:add_plan")
async def cb_adm_add_plan(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    products = await get_all_products()
    if not products:
        await callback.answer("សូមបង្កើត Product ជាមុនសិន!", show_alert=True)
        return

    buttons = [
        [ikb_btn(name, callback_data=f"adm:add_plan_p:{pid}", icon_custom_emoji_id=pe)]
        for pid, name, pe in products
    ]
    buttons.append([ikb_btn("⬅️ ត្រឡប់ក្រោយ", callback_data="adm:home")])
    await callback.message.edit_text(
        "🛍️ <b>បង្កើត Plan ថ្មី</b>\nសូមជ្រើសរើស Product៖",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode=ParseMode.HTML,
    )
    await callback.answer()


@router.callback_query(F.data.startswith("adm:add_plan_p:"))
async def cb_adm_add_plan_pick_prod(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        return
    product_id = int(callback.data.split(":")[2])
    await state.update_data(product_id=product_id)
    await state.set_state(AdminStates.add_plan_name)
    await callback.message.edit_text("🛍️ សូមវាយបញ្ចូល <b>ឈ្មោះ Plan</b> (ឧ. 1 Month, VIP Key)៖", parse_mode=ParseMode.HTML)
    await callback.answer()


@router.message(AdminStates.add_plan_name)
async def st_add_plan_name(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    await state.update_data(plan_name=(message.text or "").strip())
    await state.set_state(AdminStates.add_plan_price)
    await message.answer("💵 សូមបញ្ចូល <b>តម្លៃ (USD)</b> (ឧ. 2.50)៖", parse_mode=ParseMode.HTML)


@router.message(AdminStates.add_plan_price)
async def st_add_plan_price(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    try:
        price = float((message.text or "").strip().replace("$", ""))
        if price <= 0:
            raise ValueError
    except ValueError:
        await message.answer("⚠️ សូមបញ្ចូលលេខតម្លៃត្រឹមត្រូវ (ឧ. 1.50)៖")
        return

    await state.update_data(plan_price=price)
    await state.set_state(AdminStates.add_plan_emoji)
    await message.answer("✨ សូមផ្ញើ <b>Emoji Premium</b> ដោយផ្ទាល់ ឬវាយ <b>Emoji ID</b> សម្រាប់ Plan នេះ <i>(ឬវាយ <code>skip</code>)</i>៖", parse_mode=ParseMode.HTML)


@router.message(AdminStates.add_plan_emoji)
async def st_add_plan_emoji(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    emoji_id = extract_custom_emoji_id(message)
    data = await state.get_data()

    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT COALESCE(MAX(sort_order), 0) + 1 FROM plans WHERE product_id = ?",
            (data["product_id"],),
        ) as cur:
            next_order = (await cur.fetchone())[0]
        await db.execute(
            "INSERT INTO plans (product_id, name, price, emoji_id, sort_order) VALUES (?, ?, ?, ?, ?)",
            (data["product_id"], data["plan_name"], data["plan_price"], emoji_id, next_order),
        )
        await db.commit()

    await state.clear()
    kb = await admin_menu_keyboard()
    await message.answer(
        f"✅ បានបង្កើត Plan <b>{html.escape(data['plan_name'])}</b> (${data['plan_price']:.2f}) រួចរាល់!",
        reply_markup=kb,
        parse_mode=ParseMode.HTML,
    )


# --- ✏️ កែ Product / Plan ---
@router.callback_query(F.data == "adm:edit_menu")
async def cb_adm_edit_menu(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [ikb_btn("✏️ កែឈ្មោះ / Emoji Product", callback_data="adm:edit_prod_list")],
            [ikb_btn("✏️ កែឈ្មោះ / Emoji Plan", callback_data="adm:edit_plan_prod_list")],
            [ikb_btn("⬅️ ត្រឡប់ក្រោយ", callback_data="adm:home")],
        ]
    )
    await callback.message.edit_text("✏️ <b>កែ Product / Plan</b>\nសូមជ្រើសរើស៖", reply_markup=kb, parse_mode=ParseMode.HTML)
    await callback.answer()


@router.callback_query(F.data == "adm:edit_prod_list")
async def cb_adm_edit_prod_list(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    products = await get_all_products()
    buttons = [
        [ikb_btn(name, callback_data=f"adm:edit_prod:{pid}", icon_custom_emoji_id=pe)]
        for pid, name, pe in products
    ]
    buttons.append([ikb_btn("⬅️ ត្រឡប់ក្រោយ", callback_data="adm:edit_menu")])
    await callback.message.edit_text("ជ្រើសរើស Product ដើម្បីកែ៖", reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))
    await callback.answer()


@router.callback_query(F.data.startswith("adm:edit_prod:"))
async def cb_adm_edit_prod_select(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        return
    pid = int(callback.data.split(":")[2])
    await state.update_data(edit_product_id=pid)
    await state.set_state(AdminStates.edit_prod_name)
    await callback.message.edit_text("✏️ សូមវាយបញ្ចូល <b>ឈ្មោះ Product ថ្មី</b>៖", parse_mode=ParseMode.HTML)
    await callback.answer()


@router.message(AdminStates.edit_prod_name)
async def st_edit_prod_name(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    await state.update_data(new_prod_name=(message.text or "").strip())
    await state.set_state(AdminStates.edit_prod_emoji)
    await message.answer(
        "✨ សូមផ្ញើ <b>Emoji Premium ថ្មី</b> ឬវាយ <b>Emoji ID</b> <i>(ឬ <code>keep</code> ដើម្បីរក្សាទុកដដែល / <code>clear</code> ដើម្បីលុប)</i>៖",
        parse_mode=ParseMode.HTML,
    )


@router.message(AdminStates.edit_prod_emoji)
async def st_edit_prod_emoji(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    raw = (message.text or "").strip().lower()
    data = await state.get_data()
    pid = data["edit_product_id"]
    new_name = data["new_prod_name"]

    async with aiosqlite.connect(DB_PATH) as db:
        if raw == "keep":
            await db.execute("UPDATE products SET name = ? WHERE id = ?", (new_name, pid))
        elif raw == "clear":
            await db.execute("UPDATE products SET name = ?, emoji_id = NULL WHERE id = ?", (new_name, pid))
        else:
            emoji_id = extract_custom_emoji_id(message)
            await db.execute("UPDATE products SET name = ?, emoji_id = ? WHERE id = ?", (new_name, emoji_id, pid))
        await db.commit()

    await state.clear()
    kb = await admin_menu_keyboard()
    await message.answer(
        f"✅ បានកែ Product ទៅជា <b>{html.escape(new_name)}</b> រួចរាល់!",
        reply_markup=kb,
        parse_mode=ParseMode.HTML,
    )


@router.callback_query(F.data == "adm:edit_plan_prod_list")
async def cb_adm_edit_plan_prod_list(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    products = await get_all_products()
    buttons = [
        [ikb_btn(name, callback_data=f"adm:edit_plan_p:{pid}", icon_custom_emoji_id=pe)]
        for pid, name, pe in products
    ]
    buttons.append([ikb_btn("⬅️ ត្រឡប់ក្រោយ", callback_data="adm:edit_menu")])
    await callback.message.edit_text("ជ្រើសរើស Product ដើម្បីកែ Plan៖", reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))
    await callback.answer()


@router.callback_query(F.data.startswith("adm:edit_plan_p:"))
async def cb_adm_edit_plan_list(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    pid = int(callback.data.split(":")[2])
    plans = await get_plans_by_product(pid)
    buttons = [
        [ikb_btn(f"{pname} (${price:.2f})", callback_data=f"adm:edit_plan:{plid}", icon_custom_emoji_id=pe)]
        for plid, pname, price, pe, _ in plans
    ]
    buttons.append([ikb_btn("⬅️ ត្រឡប់ក្រោយ", callback_data="adm:edit_plan_prod_list")])
    await callback.message.edit_text("ជ្រើសរើស Plan ដើម្បីកែឈ្មោះ៖", reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))
    await callback.answer()


@router.callback_query(F.data.startswith("adm:edit_plan:"))
async def cb_adm_edit_plan_select(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        return
    plid = int(callback.data.split(":")[2])
    await state.update_data(edit_plan_id=plid)
    await state.set_state(AdminStates.edit_plan_name)
    await callback.message.edit_text("✏️ សូមវាយបញ្ចូល <b>ឈ្មោះ Plan ថ្មី</b>៖", parse_mode=ParseMode.HTML)
    await callback.answer()


@router.message(AdminStates.edit_plan_name)
async def st_edit_plan_name(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    await state.update_data(new_plan_name=(message.text or "").strip())
    await state.set_state(AdminStates.edit_plan_emoji)
    await message.answer(
        "✨ សូមផ្ញើ <b>Emoji Premium ថ្មី</b> ឬវាយ <b>Emoji ID</b> <i>(ឬ <code>keep</code> / <code>clear</code>)</i>៖",
        parse_mode=ParseMode.HTML,
    )


@router.message(AdminStates.edit_plan_emoji)
async def st_edit_plan_emoji(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    raw = (message.text or "").strip().lower()
    data = await state.get_data()
    plid = data["edit_plan_id"]
    new_name = data["new_plan_name"]

    async with aiosqlite.connect(DB_PATH) as db:
        if raw == "keep":
            await db.execute("UPDATE plans SET name = ? WHERE id = ?", (new_name, plid))
        elif raw == "clear":
            await db.execute("UPDATE plans SET name = ?, emoji_id = NULL WHERE id = ?", (new_name, plid))
        else:
            emoji_id = extract_custom_emoji_id(message)
            await db.execute("UPDATE plans SET name = ?, emoji_id = ? WHERE id = ?", (new_name, emoji_id, plid))
        await db.commit()

    await state.clear()
    kb = await admin_menu_keyboard()
    await message.answer(
        f"✅ បានកែ Plan ទៅជា <b>{html.escape(new_name)}</b> រួចរាល់!",
        reply_markup=kb,
        parse_mode=ParseMode.HTML,
    )


# --- 💰 កែតម្លៃ Plan ---
@router.callback_query(F.data == "adm:edit_price")
async def cb_adm_edit_price_prods(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    products = await get_all_products()
    buttons = [
        [ikb_btn(name, callback_data=f"adm:price_p:{pid}", icon_custom_emoji_id=pe)]
        for pid, name, pe in products
    ]
    buttons.append([ikb_btn("⬅️ ត្រឡប់ក្រោយ", callback_data="adm:home")])
    await callback.message.edit_text("💰 <b>កែតម្លៃ Plan</b>\nសូមជ្រើសរើស Product៖", reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons), parse_mode=ParseMode.HTML)
    await callback.answer()


@router.callback_query(F.data.startswith("adm:price_p:"))
async def cb_adm_edit_price_plans(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    pid = int(callback.data.split(":")[2])
    plans = await get_plans_by_product(pid)
    buttons = [
        [ikb_btn(f"{pname} • ${price:.2f}", callback_data=f"adm:price_pl:{plid}", icon_custom_emoji_id=pe)]
        for plid, pname, price, pe, _ in plans
    ]
    buttons.append([ikb_btn("⬅️ ត្រឡប់ក្រោយ", callback_data="adm:edit_price")])
    await callback.message.edit_text("ជ្រើសរើស Plan ដើម្បីកែតម្លៃ៖", reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))
    await callback.answer()


@router.callback_query(F.data.startswith("adm:price_pl:"))
async def cb_adm_edit_price_prompt(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        return
    plid = int(callback.data.split(":")[2])
    await state.update_data(price_plan_id=plid)
    await state.set_state(AdminStates.edit_plan_price)
    await callback.message.edit_text("💰 សូមបញ្ចូល <b>តម្លៃថ្មី (USD)</b>៖", parse_mode=ParseMode.HTML)
    await callback.answer()


@router.message(AdminStates.edit_plan_price)
async def st_edit_plan_price(message: Message, state: FSMContext, bot: Bot) -> None:
    if not is_admin(message.from_user.id):
        return
    try:
        new_price = float((message.text or "").strip().replace("$", ""))
        if new_price <= 0:
            raise ValueError
    except ValueError:
        await message.answer("⚠️ សូមបញ្ចូលតម្លៃលេខត្រឹមត្រូវ (ឧ. 3.00)៖")
        return

    data = await state.get_data()
    plid = data["price_plan_id"]
    plan = await get_plan(plid)
    old_price = plan[3] if plan else new_price

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE plans SET price = ? WHERE id = ?", (new_price, plid))
        await db.commit()

    await state.clear()
    kb = await admin_menu_keyboard()
    await message.answer(
        f"✅ បានកែតម្លៃ Plan ទៅជា <b>${new_price:.2f}</b> រួចរាល់! (ជូនដំណឹងទៅ User តែប៉ុណ្ណោះ)",
        reply_markup=kb,
        parse_mode=ParseMode.HTML,
    )

    if plan:
        _, product_id, plan_name, _, plan_emoji = plan
        prod = await get_product(product_id)
        prod_name = prod[1] if prod else "Product"
        prod_emoji = prod[2] if prod else None
        stock_count = await get_stock_count(plid)

        alert_text = (
            f"{tg_emoji(EMOJI_ALERT_DISCOUNT, '💸')} <b>ស្តុកបានបព្ចុាះតម្លៃហើយ!</b>\n"
            f"{tg_emoji(EMOJI_ALERT_PROD, '📦')} ទំនិញ : {tg_emoji(prod_emoji, '')} <b>{html.escape(prod_name)}</b> • "
            f"{tg_emoji(plan_emoji, '')} <b>{html.escape(plan_name)}</b>\n"
            f"{tg_emoji(EMOJI_PRICE, '💵')} តម្លៃចាស់ : <s>${old_price:.2f}</s>\n"
            f"{tg_emoji(EMOJI_ALERT_NEW_PRICE, '✨')} តម្លៃថ្មី : <b>${new_price:.2f}</b>\n"
            f"{tg_emoji(EMOJI_ALERT_REM_STOCK, '📊')} ស្តុកនៅសល់ : <b>{stock_count}</b>\n"
            f"{tg_emoji(EMOJI_ALERT_DISCOUNT_TAP, '👇')} ចុច ទិញឥឡូវនេះ ខាងក្រោមដើម្បីទិញ ។"
        )
        asyncio.create_task(
            broadcast_html_with_buy_btn(bot, alert_text, plid, btn_style="success", btn_emoji=EMOJI_ALERT_BUY)
        )


# --- 📦 បន្ថែម Stock ---
@router.callback_query(F.data == "adm:add_stock")
async def cb_adm_add_stock_prods(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    products = await get_all_products()
    buttons = [
        [ikb_btn(name, callback_data=f"adm:stock_p:{pid}", icon_custom_emoji_id=pe)]
        for pid, name, pe in products
    ]
    buttons.append([ikb_btn("⬅️ ត្រឡប់ក្រោយ", callback_data="adm:home")])
    await callback.message.edit_text("📦 <b>បន្ថែម Stock</b>\nសូមជ្រើសរើស Product៖", reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons), parse_mode=ParseMode.HTML)
    await callback.answer()


@router.callback_query(F.data.startswith("adm:stock_p:"))
async def cb_adm_add_stock_plans(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    pid = int(callback.data.split(":")[2])
    plans = await get_plans_by_product(pid)
    buttons = [
        [ikb_btn(f"{pname} (ស្តុក: {cnt})", callback_data=f"adm:stock_pl:{plid}", icon_custom_emoji_id=pe)]
        for plid, pname, _, pe, cnt in plans
    ]
    buttons.append([ikb_btn("⬅️ ត្រឡប់ក្រោយ", callback_data="adm:add_stock")])
    await callback.message.edit_text("ជ្រើសរើស Plan ដើម្បីបន្ថែម Key ឬ File៖", reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))
    await callback.answer()


@router.callback_query(F.data.startswith("adm:stock_pl:"))
async def cb_adm_add_stock_prompt(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        return
    plid = int(callback.data.split(":")[2])
    await state.update_data(stock_plan_id=plid, stock_added_total=0, stock_status_msg_id=None)
    await state.set_state(AdminStates.add_stock_input)
    await callback.message.edit_text(
        "📦 សូមផ្ញើ <b>Key</b> (ច្រើន Key ចុះបន្ទាត់មួយជួរមួយ) ឬផ្ញើជា <b>File (អាចផ្ញើម្ដង 1 ឬ 29 File ជាប់គ្នាបាន)</b> មក៖\n\n"
        "<i>ពេលផ្ញើរួច សូមចុចប៊ូតុង <b>✅ រួចរាល់</b> ដើម្បីបញ្ចប់ និងផ្ញើការជូនដំណឹង!</i>",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [ikb_btn("✅ រួចរាល់", callback_data="adm:stock_done")],
                [ikb_btn("❌ បោះបង់", callback_data="adm:home")],
            ]
        ),
        parse_mode=ParseMode.HTML,
    )
    await callback.answer()


@router.message(AdminStates.add_stock_input)
async def st_add_stock_input(message: Message, state: FSMContext, bot: Bot) -> None:
    if not is_admin(message.from_user.id):
        return
    data = await state.get_data()
    plan_id = data["stock_plan_id"]
    prev_total = int(data.get("stock_added_total", 0))
    status_msg_id = data.get("stock_status_msg_id")
    added = 0

    async with aiosqlite.connect(DB_PATH) as db:
        if message.document:
            await db.execute(
                "INSERT INTO stocks (plan_id, item_type, key_text, file_id, file_name) VALUES (?, 'file', ?, ?, ?)",
                (plan_id, message.caption or "", message.document.file_id, message.document.file_name or "file"),
            )
            added = 1
        elif message.text:
            lines = [ln.strip() for ln in message.text.splitlines() if ln.strip()]
            for ln in lines:
                await db.execute(
                    "INSERT INTO stocks (plan_id, item_type, key_text) VALUES (?, 'key', ?)",
                    (plan_id, ln),
                )
            added = len(lines)
        await db.commit()

    if added == 0:
        await message.answer("⚠️ សូមផ្ញើជា Key (Text) ឬ File (Document)!")
        return

    new_total = prev_total + added
    await state.update_data(stock_added_total=new_total)

    done_kb = InlineKeyboardMarkup(
        inline_keyboard=[[ikb_btn(f"✅ រួចរាល់ ({new_total} ស្តុក)", callback_data="adm:stock_done")]]
    )
    status_text = (
        f"📥 កំពុងបន្ថែមស្តុក... បញ្ចូលបាន <b>{new_total}</b> ហើយ!\n"
        f"បងអាចផ្ញើ Key ឬ File បន្ថែមទៀតបាន ឬចុច <b>✅ រួចរាល់</b> ដើម្បីផ្ញើការជូនដំណឹង។"
    )
    if status_msg_id:
        try:
            await bot.edit_message_text(
                chat_id=message.chat.id,
                message_id=status_msg_id,
                text=status_text,
                reply_markup=done_kb,
                parse_mode=ParseMode.HTML,
            )
            return
        except Exception:
            pass

    sent = await message.answer(status_text, reply_markup=done_kb, parse_mode=ParseMode.HTML)
    await state.update_data(stock_status_msg_id=sent.message_id)


@router.callback_query(F.data == "adm:stock_done")
async def cb_adm_stock_done(callback: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    if not is_admin(callback.from_user.id):
        return
    data = await state.get_data()
    plan_id = data.get("stock_plan_id")
    added = int(data.get("stock_added_total", 0))
    await state.clear()

    kb = await admin_menu_keyboard()
    await callback.message.edit_text(
        f"✅ បានបន្ថែម Stock ចំនួន <b>{added}</b> រួចរាល់!",
        reply_markup=kb,
        parse_mode=ParseMode.HTML,
    )
    await callback.answer()

    if added > 0 and plan_id:
        plan = await get_plan(plan_id)
        if plan:
            _, product_id, plan_name, _, plan_emoji = plan
            prod = await get_product(product_id)
            prod_name = prod[1] if prod else "Product"
            prod_emoji = prod[2] if prod else None

            alert_text = (
                f"{tg_emoji(EMOJI_ALERT_NEW, '🔥')} <b>ស្តុកថ្មីបានមកដល់ហើយ!</b>\n\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"{tg_emoji(EMOJI_ALERT_NEW, '📦')} ទំនិញ : {tg_emoji(prod_emoji, '')} <b>{html.escape(prod_name)}</b>\n"
                f"{tg_emoji(EMOJI_ALERT_PKG, '🏷️')} កព្ចាប់ : {tg_emoji(plan_emoji, '')} <b>{html.escape(plan_name)}</b>\n"
                f"{tg_emoji(EMOJI_INPUT_QTY, '📥')} បានបន្ថែមស្តុក បរិមាណ Key (s) : <b>{added}</b>\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"{tg_emoji(EMOJI_INPUT_QTY, '✅')} រួចរាល់សម្រាប់ការទិញនៅ\n"
                f"{tg_emoji(EMOJI_ALERT_TAP, '👇')} ចុច {tg_emoji(EMOJI_ALERT_BUY, '🛒')} ទិញឥឡូវនេះ ខាងក្រោមដើម្បីទិញ ។"
            )
            asyncio.create_task(
                broadcast_html_with_buy_btn(bot, alert_text, plan_id, btn_style="success", btn_emoji=EMOJI_ALERT_BUY)
            )


# --- 🔗 អេតលីង (ពេលទិញរួច) ---
@router.callback_query(F.data == "adm:set_guide_link")
async def cb_adm_set_guide_link(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    products = await get_all_products()
    if not products:
        await callback.answer("មិនទាន់មាន Product ទេ!", show_alert=True)
        return
    buttons = [
        [ikb_btn(name, callback_data=f"adm:guide_p:{pid}", icon_custom_emoji_id=pe)]
        for pid, name, pe in products
    ]
    buttons.append([ikb_btn("⬅️ ត្រឡប់ក្រោយ", callback_data="adm:home")])
    await callback.message.edit_text(
        "🔗 <b>អេតលីង (របៀបដាក់ ពេលទិញរួច)</b>\nសូមជ្រើសរើស Product (នឹងអនុវត្តសម្រាប់ Plan ទាំងអស់ក្នុង Product នោះ)៖",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode=ParseMode.HTML,
    )
    await callback.answer()


@router.callback_query(F.data.startswith("adm:guide_p:"))
async def cb_adm_guide_pick_prod(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        return
    pid = int(callback.data.split(":")[2])
    await state.update_data(guide_product_id=pid)
    await state.set_state(AdminStates.set_guide_link)
    await callback.message.edit_text(
        "🔗 សូមផ្ញើ <b>Link របៀបដាក់</b> (ឧ. <code>https://t.me/...</code> ឬ <code>https://youtube.com/...</code>)\n"
        "<i>(ឬវាយ <code>clear</code> ដើម្បីលុប Link)</i>៖",
        parse_mode=ParseMode.HTML,
    )
    await callback.answer()


@router.message(AdminStates.set_guide_link)
async def st_set_guide_link(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    raw = (message.text or "").strip()
    data = await state.get_data()
    pid = data["guide_product_id"]

    new_url = None if raw.lower() == "clear" else normalize_url(raw)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE products SET guide_url = ? WHERE id = ?", (new_url, pid))
        await db.commit()

    await state.clear()
    kb = await admin_menu_keyboard()
    await message.answer(
        f"✅ បាន{'លុប' if new_url is None else 'រក្សាទុក'} Link របៀបដាក់សម្រាប់ Product រួចរាល់!",
        reply_markup=kb,
        parse_mode=ParseMode.HTML,
    )


# --- ✏️ អេតអត្ថបទ & 🗑️ ដកអត្ថបទ (Supports BOTH Raw HTML Tags & Telegram Entities) ---
@router.callback_query(F.data == "adm:set_prod_text")
async def cb_adm_set_prod_text(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    products = await get_all_products()
    if not products:
        await callback.answer("មិនទាន់មាន Product ទេ!", show_alert=True)
        return
    buttons = [
        [ikb_btn(name, callback_data=f"adm:ptext_p:{pid}", icon_custom_emoji_id=pe)]
        for pid, name, pe in products
    ]
    buttons.append([ikb_btn("⬅️ ត្រឡប់ក្រោយ", callback_data="adm:home")])
    await callback.message.edit_text(
        "✏️ <b>អេតអត្ថបទលើ Product</b>\nសូមជ្រើសរើស Product៖",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode=ParseMode.HTML,
    )
    await callback.answer()


@router.callback_query(F.data.startswith("adm:ptext_p:"))
async def cb_adm_set_prod_text_pick(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        return
    pid = int(callback.data.split(":")[2])
    await state.update_data(text_product_id=pid)
    await state.set_state(AdminStates.set_prod_text)
    await callback.message.edit_text(
        "✏️ សូមផ្ញើ <b>អត្ថបទ</b> ដែលចង់ដាក់បង្ហាញក្រោមឈ្មោះ Product!\n\n"
        "💡 <i>ដើម្បីអោយអក្សរមានពណ៌/ស្ទាយស្អាតក្នុង Telegram បងអាចប្រើ៖</i>\n"
        "• <code>&lt;blockquote&gt;អក្សរពណ៌&lt;/blockquote&gt;</code>\n"
        "• <code>&lt;code&gt;អក្សរមានផ្ទៃពណ៌&lt;/code&gt;</code>\n"
        "• <code>&lt;a href=\"https://t.me/...\"&gt;អក្សរពណ៌ខៀវ&lt;/a&gt;</code>\n"
        "• ឬដាក់ Emoji Premium / Quote ផ្ទាល់ពី Telegram មកតែម្ដង!",
        parse_mode=ParseMode.HTML,
    )
    await callback.answer()


@router.message(AdminStates.set_prod_text)
async def st_set_prod_text(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    raw_text = message.text or ""
    if re.search(r"<(b|i|u|s|code|pre|blockquote|a|tg-emoji|tg-spoiler)\b", raw_text, re.IGNORECASE):
        formatted_text = raw_text
    else:
        formatted_text = message.html_text or html.escape(raw_text)

    await state.update_data(pending_prod_text=formatted_text)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [ikb_btn("🎨 ដាក់មានពណ៌អក្សរ", callback_data="adm:ptext_style:color")],
            [ikb_btn("📝 អត់ដាក់មានពណ៌", callback_data="adm:ptext_style:plain")],
            [ikb_btn("❌ បោះបង់", callback_data="adm:home")],
        ]
    )
    await message.answer(
        "🎨 សូមជ្រើសរើសស្ទាយអត្ថបទ៖\n• <b>ដាក់មានពណ៌អក្សរ</b> (ដាក់ក្នុងប្រអប់ពណ៌)\n• <b>អត់ដាក់មានពណ៌</b> (អក្សរធម្មតា)",
        reply_markup=kb,
        parse_mode=ParseMode.HTML,
    )


@router.callback_query(F.data.startswith("adm:ptext_style:"))
async def cb_adm_ptext_style(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        return
    choice = callback.data.split(":")[2]
    data = await state.get_data()
    pid = data.get("text_product_id")
    raw_html = data.get("pending_prod_text", "")
    if not pid:
        await callback.answer("សូមសាកល្បងម្ដងទៀត!", show_alert=True)
        return

    if choice == "color" and "<blockquote" not in raw_html.lower():
        final_text = f"<blockquote>{raw_html}</blockquote>"
    else:
        final_text = raw_html

    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT custom_text FROM products WHERE id = ?", (pid,)) as cur:
            row = await cur.fetchone()
        existing = (row[0] or "").strip() if row else ""
        combined_text = f"{existing}\n\n{final_text}" if existing else final_text
        await db.execute("UPDATE products SET custom_text = ? WHERE id = ?", (combined_text, pid))
        await db.commit()

    await state.clear()
    kb = await admin_menu_keyboard()
    await callback.message.edit_text(
        "✅ បានបន្ថែមអត្ថបទទៅក្នុង Product រួចរាល់!",
        reply_markup=kb,
        parse_mode=ParseMode.HTML,
    )
    await callback.answer()


@router.callback_query(F.data == "adm:del_prod_text")
async def cb_adm_del_prod_text(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    products = await get_all_products()
    buttons = [
        [ikb_btn(name, callback_data=f"adm:dtext_p:{pid}", icon_custom_emoji_id=pe)]
        for pid, name, pe in products
    ]
    buttons.append([ikb_btn("⬅️ ត្រឡប់ក្រោយ", callback_data="adm:home")])
    await callback.message.edit_text(
        "🗑️ <b>ដកអត្ថបទចេញពី Product</b>\nសូមជ្រើសរើស Product៖",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode=ParseMode.HTML,
    )
    await callback.answer()


@router.callback_query(F.data.startswith("adm:dtext_p:"))
async def cb_adm_del_prod_text_exec(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    pid = int(callback.data.split(":")[2])
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE products SET custom_text = NULL WHERE id = ?", (pid,))
        await db.commit()
    await callback.answer("🗑️ បានដកអត្ថបទចេញរួចរាល់!", show_alert=True)
    kb = await admin_menu_keyboard()
    await callback.message.edit_text(
        "⚙️ <b>ផ្ទាំងគ្រប់គ្រង Admin Panel</b>\nសូមជ្រើសរើសមុខងារខាងក្រោម៖",
        reply_markup=kb,
        parse_mode=ParseMode.HTML,
    )


# --- 🖼️ ដាក់វីដេអូរូបភាព & 🗑️ ដកវីដេអូរូបភាព ---
@router.callback_query(F.data == "adm:set_prod_media")
async def cb_adm_set_prod_media(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    products = await get_all_products()
    if not products:
        await callback.answer("មិនទាន់មាន Product ទេ!", show_alert=True)
        return
    buttons = [
        [ikb_btn(name, callback_data=f"adm:pmedia_p:{pid}", icon_custom_emoji_id=pe)]
        for pid, name, pe in products
    ]
    buttons.append([ikb_btn("⬅️ ត្រឡប់ក្រោយ", callback_data="adm:home")])
    await callback.message.edit_text(
        "🖼️ <b>ដាក់វីដេអូ ឬ រូបភាពលើ Product</b>\nសូមជ្រើសរើស Product៖",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode=ParseMode.HTML,
    )
    await callback.answer()


@router.callback_query(F.data.startswith("adm:pmedia_p:"))
async def cb_adm_set_prod_media_pick(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        return
    pid = int(callback.data.split(":")[2])
    await state.update_data(media_product_id=pid)
    await state.set_state(AdminStates.set_prod_media)
    await callback.message.edit_text(
        "🖼️ សូមផ្ញើ <b>រូបភាព (Photo)</b> ឬ <b>វីដេអូ (Video)</b> ដែលចង់ដាក់បង្ហាញពីលើ Plan៖",
        parse_mode=ParseMode.HTML,
    )
    await callback.answer()


@router.message(AdminStates.set_prod_media)
async def st_set_prod_media(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    media_type = None
    media_file_id = None
    if message.photo:
        media_type = "photo"
        media_file_id = message.photo[-1].file_id
    elif message.video:
        media_type = "video"
        media_file_id = message.video.file_id

    if not media_type or not media_file_id:
        await message.answer("⚠️ សូមផ្ញើជារូបភាព (Photo) ឬ វីដេអូ (Video)!")
        return

    data = await state.get_data()
    pid = data["media_product_id"]
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE products SET media_type = ?, media_file_id = ? WHERE id = ?",
            (media_type, media_file_id, pid),
        )
        await db.commit()

    await state.clear()
    kb = await admin_menu_keyboard()
    await message.answer(
        "✅ បានដាក់រូបភាព/វីដេអូទៅក្នុង Product រួចរាល់!",
        reply_markup=kb,
        parse_mode=ParseMode.HTML,
    )


@router.callback_query(F.data == "adm:del_prod_media")
async def cb_adm_del_prod_media(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    products = await get_all_products()
    buttons = [
        [ikb_btn(name, callback_data=f"adm:dmedia_p:{pid}", icon_custom_emoji_id=pe)]
        for pid, name, pe in products
    ]
    buttons.append([ikb_btn("⬅️ ត្រឡប់ក្រោយ", callback_data="adm:home")])
    await callback.message.edit_text(
        "🗑️ <b>ដកវីដេអូ/រូបភាពចេញពី Product</b>\nសូមជ្រើសរើស Product៖",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode=ParseMode.HTML,
    )
    await callback.answer()


@router.callback_query(F.data.startswith("adm:dmedia_p:"))
async def cb_adm_del_prod_media_exec(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    pid = int(callback.data.split(":")[2])
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE products SET media_type = NULL, media_file_id = NULL WHERE id = ?", (pid,))
        await db.commit()
    await callback.answer("🗑️ បានដកវីដេអូ/រូបភាពចេញរួចរាល់!", show_alert=True)
    kb = await admin_menu_keyboard()
    await callback.message.edit_text(
        "⚙️ <b>ផ្ទាំងគ្រប់គ្រង Admin Panel</b>\nសូមជ្រើសរើសមុខងារខាងក្រោម៖",
        reply_markup=kb,
        parse_mode=ParseMode.HTML,
    )


# --- 📊 ស្ថិតិ & 👥 អ្នកប្រើប្រាស់ ---
@router.callback_query(F.data == "adm:stats")
async def cb_adm_stats(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    today_prefix = now_kh_dt().strftime("%Y-%m-%d")
    async with aiosqlite.connect(DB_PATH) as db:
        total_users = (await (await db.execute("SELECT COUNT(*) FROM users")).fetchone())[0]
        total_prods = (await (await db.execute("SELECT COUNT(*) FROM products")).fetchone())[0]
        total_plans = (await (await db.execute("SELECT COUNT(*) FROM plans")).fetchone())[0]
        avail_stock = (await (await db.execute("SELECT COUNT(*) FROM stocks WHERE is_sold = 0")).fetchone())[0]
        sold_stock = (await (await db.execute("SELECT COUNT(*) FROM stocks WHERE is_sold = 1")).fetchone())[0]
        paid_orders, total_rev = await (
            await db.execute("SELECT COUNT(*), COALESCE(SUM(amount), 0) FROM orders WHERE status = 'paid'")
        ).fetchone()
        today_orders, today_rev = await (
            await db.execute(
                "SELECT COUNT(*), COALESCE(SUM(amount), 0) FROM orders WHERE status = 'paid' AND paid_at LIKE ?",
                (f"{today_prefix}%",),
            )
        ).fetchone()

    text = (
        f"📊 <b>ស្ថិតិប្រព័ន្ធលក់ស្វ័យប្រវត្តិ</b>\n\n"
        f"👥 អ្នកប្រើប្រាស់សរុប : <b>{total_users}</b>\n"
        f"🛒 Products : <b>{total_prods}</b> | 🛍️ Plans : <b>{total_plans}</b>\n"
        f"📦 ស្តុកនៅសល់ : <b>{avail_stock}</b> | លក់រួច : <b>{sold_stock}</b>\n\n"
        f"💵 <b>ថ្ងៃនេះ ({today_prefix})</b>\n"
        f"• ការបញ្ជាទិញ : <b>{today_orders}</b> | ចំណូល : <b>${today_rev:.2f}</b>\n\n"
        f"💰 <b>សរុបទាំងអស់</b>\n"
        f"• ការបញ្ជាទិញ : <b>{paid_orders}</b> | ចំណូល : <b>${total_rev:.2f}</b>"
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[[ikb_btn("⬅️ ត្រឡប់ក្រោយ", callback_data="adm:settings_menu")]]
    )
    await callback.message.edit_text(text, reply_markup=kb, parse_mode=ParseMode.HTML)
    await callback.answer()


@router.callback_query(F.data.startswith("adm:users:"))
async def cb_adm_users(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    page = int(callback.data.split(":")[2])
    per_page = 15
    offset = page * per_page

    async with aiosqlite.connect(DB_PATH) as db:
        total_users = (await (await db.execute("SELECT COUNT(*) FROM users")).fetchone())[0]
        async with db.execute(
            "SELECT user_id, username, full_name, created_at FROM users ORDER BY created_at DESC LIMIT ? OFFSET ?",
            (per_page, offset),
        ) as cur:
            rows = await cur.fetchall()

    lines = [f"👥 <b>បញ្ជីអ្នកប្រើប្រាស់ ({total_users} នាក់)</b>\n"]
    if not rows:
        lines.append("<i>មិនទាន់មានអ្នកប្រើប្រាស់ទេ។</i>")
    else:
        for idx, (uid, uname, fname, created) in enumerate(rows, start=offset + 1):
            u_tag = f"@{uname}" if uname else "គ្មាន @"
            lines.append(f"{idx}. <b>{html.escape(fname or 'User')}</b> ({html.escape(u_tag)}) • <code>{uid}</code>")

    nav = []
    if page > 0:
        nav.append(ikb_btn("⬅️ មុន", callback_data=f"adm:users:{page - 1}"))
    if offset + per_page < total_users:
        nav.append(ikb_btn("បន្ទាប់ ➡️", callback_data=f"adm:users:{page + 1}"))
    kb_rows = [nav] if nav else []
    kb_rows.append([ikb_btn("⬅️ ត្រឡប់ក្រោយ", callback_data="adm:settings_menu")])

    await callback.message.edit_text(
        "\n".join(lines),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=kb_rows),
        parse_mode=ParseMode.HTML,
    )
    await callback.answer()


# --- 💬 ផ្ញើសារ ---
@router.callback_query(F.data == "adm:broadcast")
async def cb_adm_broadcast(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        return
    await state.set_state(AdminStates.broadcast_msg)
    await callback.message.edit_text(
        "💬 <b>ផ្ញើសារទៅកាន់អតិថិជនទាំងអស់</b>\n\n"
        "សូមផ្ញើ <b>Text, Voice, Photo, Video, File ឬ GIF</b> ដែលអ្នកចង់ផ្សព្វផ្សាយ៖",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[ikb_btn("❌ បោះបង់", callback_data="adm:home")]]
        ),
        parse_mode=ParseMode.HTML,
    )
    await callback.answer()


@router.message(AdminStates.broadcast_msg)
async def st_broadcast_send(message: Message, state: FSMContext, bot: Bot) -> None:
    if not is_admin(message.from_user.id):
        return
    await state.clear()
    user_ids = await get_all_user_ids()
    status_msg = await message.answer(f"⏳ កំពុងផ្ញើសារទៅកាន់អ្នកប្រើប្រាស់ {len(user_ids)} នាក់...")

    sent = 0
    failed = 0
    for uid in user_ids:
        try:
            await bot.copy_message(
                chat_id=uid,
                from_chat_id=message.chat.id,
                message_id=message.message_id,
            )
            sent += 1
        except Exception:
            failed += 1
        await asyncio.sleep(0.05)

    kb = await admin_menu_keyboard()
    await status_msg.edit_text(
        f"✅ <b>ការផ្ញើសារបានបញ្ចប់!</b>\n• ជោគជ័យ: <b>{sent}</b>\n• បរាជ័យ: <b>{failed}</b>",
        reply_markup=kb,
        parse_mode=ParseMode.HTML,
    )


# --- 🎨 ស្ទាយរូប QR ---
@router.callback_query(F.data == "adm:qr_style")
async def cb_adm_qr_style(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        return
    current = await get_setting("qr_mascot_path")
    status_txt = "មានរូបភាពរួចហើយ ✅" if (current and os.path.exists(current)) else "មិនទាន់មានរូបភាពទេ ❌"
    await state.set_state(AdminStates.qr_style_photo)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [ikb_btn("🗑️ លុបស្ទាយរូប QR", callback_data="adm:qr_style_clear")],
            [ikb_btn("⬅️ ត្រឡប់ក្រោយ", callback_data="adm:home")],
        ]
    )
    await callback.message.edit_text(
        f"🎨 <b>ស្ទាយរូប QR</b> ({status_txt})\n\n"
        f"សូមផ្ញើ <b>រូបភាពតុក្តតា / ផ្ទៃខាងក្រោយ (Photo ឬ PNG)</b> មកឥឡូវនេះ — "
        f"រាល់ពេលទាញយក QR ពី API ប្រព័ន្ធនឹងដាក់រូបនេះនៅពីក្រោយ ហើយដាក់ QR តូចល្មមនៅចំកណ្ដាលដោយស្វ័យប្រវត្តិ!",
        reply_markup=kb,
        parse_mode=ParseMode.HTML,
    )
    await callback.answer()


@router.callback_query(F.data == "adm:qr_style_clear")
async def cb_adm_qr_style_clear(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        return
    await set_setting("qr_mascot_path", None)
    await state.clear()
    await callback.answer("🗑️ បានលុបស្ទាយរូប QR រួចរាល់!", show_alert=True)
    await cb_admin_home(callback, state)


@router.message(AdminStates.qr_style_photo)
async def st_qr_style_photo(message: Message, state: FSMContext, bot: Bot) -> None:
    if not is_admin(message.from_user.id):
        return
    file_id = None
    if message.photo:
        file_id = message.photo[-1].file_id
    elif message.document and (message.document.mime_type or "").startswith("image/"):
        file_id = message.document.file_id

    if not file_id:
        await message.answer("⚠️ សូមផ្ញើជារូបភាព (Photo ឬ Image File)!")
        return

    dest_path = str(ASSETS_DIR / "qr_mascot.png")
    tg_file = await bot.get_file(file_id)
    await bot.download_file(tg_file.file_path, destination=dest_path)
    await set_setting("qr_mascot_path", dest_path)

    await state.clear()
    kb = await admin_menu_keyboard()
    await message.answer(
        "✅ បានរក្សាទុក <b>ស្ទាយរូប QR</b> រួចរាល់! ប្រព័ន្ធនឹងដាក់រូបនេះនៅពីក្រោយ QR ដោយស្វ័យប្រវត្តិ។",
        reply_markup=kb,
        parse_mode=ParseMode.HTML,
    )


# --- ⬆️⬇️ រៀបលំដាប់ Product & Plan ---
@router.callback_query(F.data == "adm:reorder_menu")
async def cb_adm_reorder_menu(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [ikb_btn("📦 រៀបលំដាប់ Product", callback_data="adm:reorder_prods_list")],
            [ikb_btn("🛍️ រៀបលំដាប់ Plan", callback_data="adm:reorder_plans")],
            [ikb_btn("⬅️ ត្រឡប់ក្រោយ", callback_data="adm:home")],
        ]
    )
    await callback.message.edit_text(
        "⬆️⬇️ <b>រៀបលំដាប់ Product / Plan</b>\nសូមជ្រើសរើស៖",
        reply_markup=kb,
        parse_mode=ParseMode.HTML,
    )
    await callback.answer()


async def render_reorder_products_keyboard() -> InlineKeyboardMarkup:
    products = await get_all_products()
    rows = []
    for pid, pname, pe in products:
        rows.append(
            [
                ikb_btn(pname, callback_data="noop", icon_custom_emoji_id=pe),
                ikb_btn("⬆️ ឡើងលើ", callback_data=f"adm:move_prod:{pid}:up"),
                ikb_btn("⬇️ ចុះក្រោម", callback_data=f"adm:move_prod:{pid}:down"),
            ]
        )
    rows.append([ikb_btn("⬅️ ត្រឡប់ក្រោយ", callback_data="adm:reorder_menu")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@router.callback_query(F.data == "adm:reorder_prods_list")
async def cb_adm_reorder_prods_list(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    kb = await render_reorder_products_keyboard()
    await callback.message.edit_text(
        "⬆️⬇️ ចុច <b>ឡើងលើ</b> ឬ <b>ចុះក្រោម</b> ដើម្បីរៀបលំដាប់ Product៖",
        reply_markup=kb,
        parse_mode=ParseMode.HTML,
    )
    await callback.answer()


@router.callback_query(F.data.startswith("adm:move_prod:"))
async def cb_adm_move_prod(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    _, _, pid_s, direction = callback.data.split(":")
    pid = int(pid_s)

    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT id FROM products ORDER BY sort_order ASC, id ASC") as cur:
            rows = await cur.fetchall()
        ordered = [r[0] for r in rows]
        if pid in ordered:
            idx = ordered.index(pid)
            if direction == "up" and idx > 0:
                ordered[idx - 1], ordered[idx] = ordered[idx], ordered[idx - 1]
            elif direction == "down" and idx < len(ordered) - 1:
                ordered[idx + 1], ordered[idx] = ordered[idx], ordered[idx + 1]
            for new_pos, prod_id_val in enumerate(ordered):
                await db.execute("UPDATE products SET sort_order = ? WHERE id = ?", (new_pos, prod_id_val))
            await db.commit()

    kb = await render_reorder_products_keyboard()
    try:
        await callback.message.edit_reply_markup(reply_markup=kb)
    except Exception:
        pass
    await callback.answer("✅ បានប្ដូរលំដាប់ Product រួចរាល់!")


@router.callback_query(F.data == "adm:reorder_plans")
async def cb_adm_reorder_prods(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    products = await get_all_products()
    buttons = [
        [ikb_btn(name, callback_data=f"adm:reord_p:{pid}", icon_custom_emoji_id=pe)]
        for pid, name, pe in products
    ]
    buttons.append([ikb_btn("⬅️ ត្រឡប់ក្រោយ", callback_data="adm:reorder_menu")])
    await callback.message.edit_text(
        "⬆️⬇️ <b>រៀបលំដាប់ Plan</b>\nសូមជ្រើសរើស Product៖",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode=ParseMode.HTML,
    )
    await callback.answer()


async def render_reorder_plans_keyboard(product_id: int) -> InlineKeyboardMarkup:
    plans = await get_plans_by_product(product_id)
    rows = []
    for plid, pname, price, pe, _ in plans:
        rows.append(
            [
                ikb_btn(f"{pname} (${price:.2f})", callback_data="noop", icon_custom_emoji_id=pe),
                ikb_btn("⬆️ ឡើងលើ", callback_data=f"adm:move:{product_id}:{plid}:up"),
                ikb_btn("⬇️ ចុះក្រោម", callback_data=f"adm:move:{product_id}:{plid}:down"),
            ]
        )
    rows.append([ikb_btn("⬅️ ត្រឡប់ក្រោយ", callback_data="adm:reorder_plans")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@router.callback_query(F.data.startswith("adm:reord_p:"))
async def cb_adm_reord_select_prod(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    pid = int(callback.data.split(":")[2])
    kb = await render_reorder_plans_keyboard(pid)
    await callback.message.edit_text("⬆️⬇️ ចុច <b>ឡើងលើ</b> ឬ <b>ចុះក្រោម</b> ដើម្បីរៀបលំដាប់ Plan៖", reply_markup=kb, parse_mode=ParseMode.HTML)
    await callback.answer()


@router.callback_query(F.data.startswith("adm:move:"))
async def cb_adm_move_plan(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    _, _, pid_s, plid_s, direction = callback.data.split(":")
    pid, plid = int(pid_s), int(plid_s)

    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT id, sort_order FROM plans WHERE product_id = ? AND is_active = 1 ORDER BY sort_order ASC, id ASC",
            (pid,),
        ) as cur:
            rows = await cur.fetchall()

        ordered = [r[0] for r in rows]
        if plid in ordered:
            idx = ordered.index(plid)
            if direction == "up" and idx > 0:
                ordered[idx - 1], ordered[idx] = ordered[idx], ordered[idx - 1]
            elif direction == "down" and idx < len(ordered) - 1:
                ordered[idx + 1], ordered[idx] = ordered[idx], ordered[idx + 1]
            for new_pos, plan_id_val in enumerate(ordered):
                await db.execute("UPDATE plans SET sort_order = ? WHERE id = ?", (new_pos, plan_id_val))
            await db.commit()

    kb = await render_reorder_plans_keyboard(pid)
    try:
        await callback.message.edit_reply_markup(reply_markup=kb)
    except Exception:
        pass
    await callback.answer("✅ បានប្ដូរលំដាប់រួចរាល់!")


# --- 🔑 កំណត់ API khqrpay.site ---
@router.callback_query(F.data == "adm:set_api_key")
async def cb_adm_set_api_key(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        return
    await state.set_state(AdminStates.set_api_key)
    await callback.message.edit_text(
        "🔑 សូមបញ្ចូល <b>API Key របស់ khqrpay.site</b> (ចាប់ផ្ដើមដោយ <code>sk_...</code>)៖",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[ikb_btn("❌ បោះបង់", callback_data="adm:settings_menu")]]
        ),
        parse_mode=ParseMode.HTML,
    )
    await callback.answer()


@router.message(AdminStates.set_api_key)
async def st_set_api_key(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    key = (message.text or "").strip()
    await set_setting("khqrpay_api_key", key)
    await state.clear()
    kb = await admin_menu_keyboard()
    await message.answer(
        "✅ បានរក្សាទុក <b>khqrpay.site API Key</b> រួចរាល់!",
        reply_markup=kb,
        parse_mode=ParseMode.HTML,
    )


# --- 🔒 បិទProduct / បើកProduct ---
async def render_toggle_products_keyboard() -> InlineKeyboardMarkup:
    products = await get_products_for_store()
    rows = []
    for pid, name, pe, is_active, _ in products:
        status_label = "🟢 បើក" if is_active else "🔴 បិទ (Update)"
        btn_style = "success" if is_active else "danger"
        rows.append(
            [
                ikb_btn(
                    text=f"{name} • {status_label}",
                    callback_data=f"adm:toggle_prod:{pid}",
                    icon_custom_emoji_id=pe,
                )
            ]
        )
    rows.append([ikb_btn("⬅️ ត្រឡប់ក្រោយ", callback_data="adm:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@router.callback_query(F.data == "adm:toggle_prod_list")
async def cb_adm_toggle_prod_list(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    kb = await render_toggle_products_keyboard()
    await callback.message.edit_text(
        "🔒 <b>បិទ / បើក Product</b>\nចុចលើ Product ដើម្បីបិទ (លោតអក្សរ ម៉ូតកំពង់ Update) ឬបើកវិញ៖",
        reply_markup=kb,
        parse_mode=ParseMode.HTML,
    )
    await callback.answer()


@router.callback_query(F.data.startswith("adm:toggle_prod:"))
async def cb_adm_toggle_prod_exec(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    pid = int(callback.data.split(":")[2])
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE products SET is_active = CASE WHEN is_active = 1 THEN 0 ELSE 1 END WHERE id = ?",
            (pid,),
        )
        await db.commit()
    kb = await render_toggle_products_keyboard()
    try:
        await callback.message.edit_reply_markup(reply_markup=kb)
    except Exception:
        pass
    await callback.answer("✅ បានប្ដូរស្ថានភាព Product រួចរាល់!")


# --- 🗑️ លុបស្តុក ---
@router.callback_query(F.data == "adm:del_stock")
async def cb_adm_del_stock_prods(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    products = await get_all_products()
    if not products:
        await callback.answer("មិនទាន់មាន Product ទេ!", show_alert=True)
        return
    buttons = [
        [ikb_btn(name, callback_data=f"adm:dstock_p:{pid}", icon_custom_emoji_id=pe)]
        for pid, name, pe in products
    ]
    buttons.append([ikb_btn("⬅️ ត្រឡប់ក្រោយ", callback_data="adm:home")])
    await callback.message.edit_text(
        "🗑️ <b>លុបស្តុក</b>\nសូមជ្រើសរើស Product៖",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode=ParseMode.HTML,
    )
    await callback.answer()


@router.callback_query(F.data.startswith("adm:dstock_p:"))
async def cb_adm_del_stock_plans(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    pid = int(callback.data.split(":")[2])
    plans = await get_plans_by_product(pid)
    buttons = [
        [ikb_btn(f"{pname} (ស្តុក: {cnt})", callback_data=f"adm:dstock_pl:{plid}:0", icon_custom_emoji_id=pe)]
        for plid, pname, _, pe, cnt in plans
    ]
    buttons.append([ikb_btn("⬅️ ត្រឡប់ក្រោយ", callback_data="adm:del_stock")])
    await callback.message.edit_text(
        "🗑️ សូមជ្រើសរើស Plan ដែលចង់លុបស្តុក៖",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode=ParseMode.HTML,
    )
    await callback.answer()


async def render_del_stock_view(plan_id: int, page: int = 0) -> Tuple[str, InlineKeyboardMarkup]:
    plan = await get_plan(plan_id)
    product_id = plan[1] if plan else 0
    plan_name = plan[2] if plan else "Plan"
    per_page = 8
    offset = page * per_page

    async with aiosqlite.connect(DB_PATH) as db:
        total = (await (await db.execute("SELECT COUNT(*) FROM stocks WHERE plan_id = ? AND is_sold = 0", (plan_id,))).fetchone())[0]
        async with db.execute(
            "SELECT id, item_type, key_text, file_name FROM stocks WHERE plan_id = ? AND is_sold = 0 ORDER BY id ASC LIMIT ? OFFSET ?",
            (plan_id, per_page, offset),
        ) as cur:
            items = await cur.fetchall()

    rows = []
    if total > 0:
        rows.append([ikb_btn(f"🔥 លុបស្តុកទាំងអស់ ({total})", callback_data=f"adm:dstock_all:{plan_id}")])
    for sid, itype, ktext, fname in items:
        preview = (fname or "File") if itype == "file" else (ktext or "")
        if len(preview) > 28:
            preview = preview[:25] + "..."
        rows.append([ikb_btn(f"🗑️ {preview}", callback_data=f"adm:dstock_one:{plan_id}:{sid}:{page}")])

    nav = []
    if page > 0:
        nav.append(ikb_btn("⬅️ មុន", callback_data=f"adm:dstock_pl:{plan_id}:{page - 1}"))
    if offset + per_page < total:
        nav.append(ikb_btn("បន្ទាប់ ➡️", callback_data=f"adm:dstock_pl:{plan_id}:{page + 1}"))
    if nav:
        rows.append(nav)
    rows.append([ikb_btn("⬅️ ត្រឡប់ក្រោយ", callback_data=f"adm:dstock_p:{product_id}")])

    text = f"🗑️ <b>លុបស្តុកសម្រាប់ Plan: {html.escape(plan_name)}</b>\nស្តុកនៅសល់: <b>{total}</b>\n\nចុចលើ Key ដើម្បីលុបមួយៗ ឬចុចលុបទាំងអស់៖"
    return text, InlineKeyboardMarkup(inline_keyboard=rows)


@router.callback_query(F.data.startswith("adm:dstock_pl:"))
async def cb_adm_del_stock_list(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    parts = callback.data.split(":")
    plid, page = int(parts[2]), int(parts[3])
    text, kb = await render_del_stock_view(plid, page)
    await callback.message.edit_text(text, reply_markup=kb, parse_mode=ParseMode.HTML)
    await callback.answer()


@router.callback_query(F.data.startswith("adm:dstock_one:"))
async def cb_adm_del_stock_one(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    _, _, plid_s, sid_s, page_s = callback.data.split(":")
    plid, sid, page = int(plid_s), int(sid_s), int(page_s)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM stocks WHERE id = ? AND is_sold = 0", (sid,))
        await db.commit()
    text, kb = await render_del_stock_view(plid, page)
    await callback.message.edit_text(text, reply_markup=kb, parse_mode=ParseMode.HTML)
    await callback.answer("🗑️ បានលុប Key នេះរួចរាល់!")


@router.callback_query(F.data.startswith("adm:dstock_all:"))
async def cb_adm_del_stock_all(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    plid = int(callback.data.split(":")[2])
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM stocks WHERE plan_id = ? AND is_sold = 0", (plid,))
        await db.commit()
    text, kb = await render_del_stock_view(plid, 0)
    await callback.message.edit_text(text, reply_markup=kb, parse_mode=ParseMode.HTML)
    await callback.answer("🔥 បានលុបស្តុកទាំងអស់រួចរាល់!", show_alert=True)



# --- 16. 🗑️ លុប Product ---
@router.callback_query(F.data == "adm:del_prod")
async def cb_adm_del_prod_list(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    products = await get_all_products()
    if not products:
        await callback.answer("មិនទាន់មាន Product ទេ!", show_alert=True)
        return
    buttons = [
        [ikb_btn(f"🗑️ {name}", callback_data=f"adm:del_prod_exec:{pid}", icon_custom_emoji_id=pe)]
        for pid, name, pe in products
    ]
    buttons.append([ikb_btn("⬅️ ត្រឡប់ក្រោយ", callback_data="adm:home")])
    await callback.message.edit_text(
        "🗑️ <b>លុប Product</b>\nចុចលើ Product ដែលអ្នកចង់លុបចេញពីប្រព័ន្ធ (នឹងលុប Plan និង Stock ក្នុង Product នោះផងដែរ)៖",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode=ParseMode.HTML,
    )
    await callback.answer()


@router.callback_query(F.data.startswith("adm:del_prod_exec:"))
async def cb_adm_del_prod_exec(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    pid = int(callback.data.split(":")[2])
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM stocks WHERE plan_id IN (SELECT id FROM plans WHERE product_id = ?)", (pid,))
        await db.execute("DELETE FROM plans WHERE product_id = ?", (pid,))
        await db.execute("DELETE FROM products WHERE id = ?", (pid,))
        await db.commit()
    await callback.answer("🗑️ បានលុប Product រួចរាល់!", show_alert=True)
    kb = await admin_menu_keyboard()
    await callback.message.edit_text(
        "⚙️ <b>ផ្ទាំងគ្រប់គ្រង Admin Panel</b>\nសូមជ្រើសរើសមុខងារខាងក្រោម៖",
        reply_markup=kb,
        parse_mode=ParseMode.HTML,
    )


# --- 17. 🗑️ លុប Plan ---
@router.callback_query(F.data == "adm:del_plan")
async def cb_adm_del_plan_prods(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    products = await get_all_products()
    if not products:
        await callback.answer("មិនទាន់មាន Product ទេ!", show_alert=True)
        return
    buttons = [
        [ikb_btn(name, callback_data=f"adm:del_plan_p:{pid}", icon_custom_emoji_id=pe)]
        for pid, name, pe in products
    ]
    buttons.append([ikb_btn("⬅️ ត្រឡប់ក្រោយ", callback_data="adm:home")])
    await callback.message.edit_text(
        "🗑️ <b>លុប Plan</b>\nសូមជ្រើសរើស Product៖",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode=ParseMode.HTML,
    )
    await callback.answer()


@router.callback_query(F.data.startswith("adm:del_plan_p:"))
async def cb_adm_del_plan_list(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    pid = int(callback.data.split(":")[2])
    plans = await get_plans_by_product(pid)
    buttons = [
        [ikb_btn(f"🗑️ {pname} (${price:.2f})", callback_data=f"adm:del_plan_exec:{plid}", icon_custom_emoji_id=pe)]
        for plid, pname, price, pe, _ in plans
    ]
    buttons.append([ikb_btn("⬅️ ត្រឡប់ក្រោយ", callback_data="adm:del_plan")])
    await callback.message.edit_text(
        "🗑️ ចុចលើ Plan ដែលចង់លុបចេញ៖",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode=ParseMode.HTML,
    )
    await callback.answer()


@router.callback_query(F.data.startswith("adm:del_plan_exec:"))
async def cb_adm_del_plan_exec(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    plid = int(callback.data.split(":")[2])
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM stocks WHERE plan_id = ?", (plid,))
        await db.execute("DELETE FROM plans WHERE id = ?", (plid,))
        await db.commit()
    await callback.answer("🗑️ បានលុប Plan រួចរាល់!", show_alert=True)
    kb = await admin_menu_keyboard()
    await callback.message.edit_text(
        "⚙️ <b>ផ្ទាំងគ្រប់គ្រង Admin Panel</b>\nសូមជ្រើសរើសមុខងារខាងក្រោម៖",
        reply_markup=kb,
        parse_mode=ParseMode.HTML,
    )


# --- 18. 📋 មើលស្តុក ---
@router.callback_query(F.data == "adm:view_stock")
async def cb_adm_view_stock_prods(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    products = await get_all_products()
    if not products:
        await callback.answer("មិនទាន់មាន Product ទេ!", show_alert=True)
        return
    buttons = [
        [ikb_btn(name, callback_data=f"adm:vstock_p:{pid}", icon_custom_emoji_id=pe)]
        for pid, name, pe in products
    ]
    buttons.append([ikb_btn("⬅️ ត្រឡប់ក្រោយ", callback_data="adm:home")])
    await callback.message.edit_text(
        "📋 <b>មើលស្តុក</b>\nសូមជ្រើសរើស Product៖",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode=ParseMode.HTML,
    )
    await callback.answer()


@router.callback_query(F.data.startswith("adm:vstock_p:"))
async def cb_adm_view_stock_plans(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    pid = int(callback.data.split(":")[2])
    plans = await get_plans_by_product(pid)
    buttons = [
        [ikb_btn(f"{pname} (ស្តុក: {cnt})", callback_data=f"adm:vstock_pl:{plid}:0", icon_custom_emoji_id=pe)]
        for plid, pname, _, pe, cnt in plans
    ]
    buttons.append([ikb_btn("⬅️ ត្រឡប់ក្រោយ", callback_data="adm:view_stock")])
    await callback.message.edit_text(
        "📋 សូមជ្រើសរើស Plan ដើម្បីមើល Key / File ក្នុងស្តុក៖",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode=ParseMode.HTML,
    )
    await callback.answer()


@router.callback_query(F.data.startswith("adm:vstock_pl:"))
async def cb_adm_view_stock_items(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    parts = callback.data.split(":")
    plid, page = int(parts[2]), int(parts[3])
    plan = await get_plan(plid)
    product_id = plan[1] if plan else 0
    plan_name = plan[2] if plan else "Plan"

    per_page = 25
    offset = page * per_page
    async with aiosqlite.connect(DB_PATH) as db:
        total = (await (await db.execute("SELECT COUNT(*) FROM stocks WHERE plan_id = ? AND is_sold = 0", (plid,))).fetchone())[0]
        async with db.execute(
            "SELECT item_type, key_text, file_name FROM stocks WHERE plan_id = ? AND is_sold = 0 ORDER BY id ASC LIMIT ? OFFSET ?",
            (plid, per_page, offset),
        ) as cur:
            items = await cur.fetchall()

    lines = [f"📋 <b>ស្តុកសម្រាប់ Plan: {html.escape(plan_name)}</b> (សរុប: <b>{total}</b>)\n"]
    if not items:
        lines.append("<i>មិនមានស្តុកនៅសល់ទេ។</i>")
    else:
        for idx, (itype, ktext, fname) in enumerate(items, start=offset + 1):
            if itype == "file":
                lines.append(f"{idx}. 📁 <code>{html.escape(fname or 'File')}</code>")
            else:
                lines.append(f"{idx}. <code>{html.escape(ktext or '')}</code>")

    nav = []
    if page > 0:
        nav.append(ikb_btn("⬅️ មុន", callback_data=f"adm:vstock_pl:{plid}:{page - 1}"))
    if offset + per_page < total:
        nav.append(ikb_btn("បន្ទាប់ ➡️", callback_data=f"adm:vstock_pl:{plid}:{page + 1}"))
    rows = [nav] if nav else []
    rows.append([ikb_btn("⬅️ ត្រឡប់ក្រោយ", callback_data=f"adm:vstock_p:{product_id}")])

    await callback.message.edit_text(
        "\n".join(lines),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        parse_mode=ParseMode.HTML,
    )
    await callback.answer()



# --- 19. 🎬 ដាក់ / 🗑️ ដក Start Media & ✏️ កែអក្សរStart ---
@router.callback_query(F.data == "adm:add_start_media")
async def cb_adm_add_start_media(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        return
    await state.set_state(AdminStates.add_start_media)
    await callback.message.edit_text(
        "🎬 <b>ដាក់ Video / Photo / GIF / Files / Voice សម្រាប់ /start</b>\n\n"
        "សូមផ្ញើ <b>Video, Photo, GIF, File ឬ Voice</b> មកឥឡូវនេះ (រាល់ពេលដាក់ថ្មី វានឹងបង្ហាញទាំងអស់ជាប់គ្នាពេលចុច /start)៖",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[ikb_btn("❌ បោះបង់", callback_data="adm:settings_menu")]]
        ),
        parse_mode=ParseMode.HTML,
    )
    await callback.answer()


@router.message(AdminStates.add_start_media)
async def st_add_start_media(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    m_type = None
    m_fid = None
    if message.video:
        m_type, m_fid = "video", message.video.file_id
    elif message.photo:
        m_type, m_fid = "photo", message.photo[-1].file_id
    elif message.animation:
        m_type, m_fid = "animation", message.animation.file_id
    elif message.document:
        m_type, m_fid = "document", message.document.file_id
    elif message.voice:
        m_type, m_fid = "voice", message.voice.file_id

    if not m_type or not m_fid:
        await message.answer("⚠️ សូមផ្ញើជា Video, Photo, GIF, File ឬ Voice!")
        return

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO start_media (media_type, file_id, created_at) VALUES (?, ?, ?)",
            (m_type, m_fid, now_kh_db_str()),
        )
        total = (await (await db.execute("SELECT COUNT(*) FROM start_media")).fetchone())[0]
        await db.commit()

    await state.clear()
    kb = await settings_menu_keyboard()
    await message.answer(
        f"✅ បានបន្ថែម <b>{m_type.upper()}</b> ចូល /start រួចរាល់! (បច្ចុប្បន្នមាន <b>{total}</b> ឯកសារនឹងបង្ហាញពេលចុច /start)",
        reply_markup=kb,
        parse_mode=ParseMode.HTML,
    )


@router.callback_query(F.data == "adm:del_start_media")
async def cb_adm_del_start_media(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        return
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM start_media")
        await db.commit()
    await callback.answer("🗑️ បានដក Video/Photo/GIF/Files/Voice ទាំងអស់ចេញពី /start រួចរាល់!", show_alert=True)


@router.callback_query(F.data == "adm:edit_start_text")
async def cb_adm_edit_start_text(callback: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(callback.from_user.id):
        return
    await state.set_state(AdminStates.edit_start_text)
    await callback.message.edit_text(
        "✏️ <b>កែអក្សរ Start</b>\n\n"
        "សូមផ្ញើ <b>អក្សរស្វាគមន៍ថ្មី</b> សម្រាប់ /start (អាចប្រើ Emoji Premium ឬ <code>{name}</code> ដើម្បីបង្ហាញឈ្មោះអតិថិជន)\n"
        "<i>(ឬវាយ <code>reset</code> ដើម្បីត្រឡប់ទៅអក្សរដើមវិញ)</i>៖",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[ikb_btn("❌ បោះបង់", callback_data="adm:settings_menu")]]
        ),
        parse_mode=ParseMode.HTML,
    )
    await callback.answer()


@router.message(AdminStates.edit_start_text)
async def st_edit_start_text(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    raw_text = (message.text or "").strip()
    if raw_text.lower() == "reset":
        await set_setting("start_welcome_text", None)
    else:
        if re.search(r"<(b|i|u|s|code|pre|blockquote|a|tg-emoji|tg-spoiler)\b", raw_text, re.IGNORECASE):
            formatted = raw_text
        else:
            formatted = message.html_text or html.escape(raw_text)
        await set_setting("start_welcome_text", formatted)

    await state.clear()
    kb = await settings_menu_keyboard()
    await message.answer(
        "✅ បានកែអក្សរ Start រួចរាល់!",
        reply_markup=kb,
        parse_mode=ParseMode.HTML,
    )


@router.callback_query(F.data == "noop")
async def cb_noop(callback: CallbackQuery) -> None:
    await callback.answer()


# ==============================================================================
# ENTRYPOINT
# ==============================================================================
async def main() -> None:
    await init_db()
    bot = Bot(
        token=BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(router)
    await bot.set_my_commands(
        [
            BotCommand(command="start", description="ចាប់ផ្ដើមប្រព័ន្ធ"),
            BotCommand(command="buy_now", description="ទិញឥឡូវនេះ"),
            BotCommand(command="my_order", description="ការបព្ជាទិញរបស់ខ្ញុំ"),
        ]
    )
    logger.info("Starting Auto Store Bot...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
