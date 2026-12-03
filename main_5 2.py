import asyncio
import hashlib
import hmac
import html
import json
import logging
import os
import re
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.parse
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import aiohttp
from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    BotCommand,
    BufferedInputFile,
    CallbackQuery,
    FSInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    LabeledPrice,
    Message,
    PreCheckoutQuery,
    ReplyKeyboardMarkup,
)

# ==========================================
# CONFIGURATION
# ==========================================
BOT_TOKEN = "9219311697:AAHuPupIMv96kV9yL_MHJrMEWnuHBBc3RdI"
BOT_USERNAME = "@Donat_Hosting_Bot"
ADMIN_IDS = [7071233939]
ADMIN_CONTACT = "@Kailang_ii"

# ABA KHQR Payment API (https://khqrpay.site)
KHQRPAY_API_KEY = "sk_98c99cdfff01a78707b83590dd181d709c04869a721ce304"  # <-- ដាក់ API Key ពី khqrpay.site នៅទីនេះ
KHQRPAY_BASE_URL = "https://khqrpay.site"
KHQRPAY_WEBHOOK_URL = ""     # (Optional) https://yourdomain.com/webhook/khqrpay
KHQRPAY_WEBHOOK_SECRET = ""  # (Optional) Webhook signing secret

# Self-assessment daily rate
DAILY_RATE_USD = 0.10
DAILY_RATE_STARS = 5

# Gemini AI Configuration (with multi-model fallback + auto-discovery)
DEFAULT_GEMINI_API_KEY = "AQ.Ab8RN6KSsSIF8zv8gCdb9eNv5q_EGDCZRPcQBfExnO69XO2Fcw"
GEMINI_MODELS = [
    "gemini-3.8-flash",
    "gemini-3.5-flash-lite",
    "gemini-flash-latest",
    "gemini-flash-lite-latest",
]
_GOOD_GEMINI_MODEL: List[str] = []

DB_NAME = "vbendevhisting.db"
HOSTED_DIR = Path("hosted_bots")
HOSTED_DIR.mkdir(parents=True, exist_ok=True)
MAX_FILE_SIZE = int(2.5 * 1024 * 1024)  # 2.5 MB

# Default Hosting Packages (Price in USD, Telegram Stars, Duration in Hours)
DEFAULT_PACKAGES: List[Dict[str, Any]] = [
    {"key": "free1h", "name": "Free Host 1 hour", "hours": 1, "price": 0.00, "stars": 0},
    {"key": "7d", "name": "Hosting 7 Day", "hours": 7 * 24, "price": 0.75, "stars": 35},
    {"key": "15d", "name": "Hosting 15 Day", "hours": 15 * 24, "price": 1.50, "stars": 75},
    {"key": "30d", "name": "Hosting 30 Days", "hours": 30 * 24, "price": 3.00, "stars": 150},
    {"key": "60d", "name": "Hosting 60 Days", "hours": 60 * 24, "price": 5.50, "stars": 275},
]

# Text-level Premium Custom Emoji IDs
EMOJI_IDS = {
    "hello": "5413694143601842851",
    "username": "5904630315946611415",
    "userid": "5888781182249738113",
    "balance": "5258049708525380488",
    "history": "5197269100878907942",
    "package": "5431376038628171216",
    "plan": "5447579253723918909",
    "back": "5258084656674250503",
    "topup_money": "6195200508676809790",
    "topup_ex": "6201623099692032873",
    "topup_aba": "6197097256429038948",
    "topup_check": "6195202819369215906",
    "topup_once": "5445033158456145975",
    "topup_auto": "6204102949384233652",
    "topup_timer": "5445350406215465190",
    "set_title": "5444869180899752137",
    "set_date": "5445350406215465190",
    "set_bal": "6195200508676809790",
    "set_dep": "6194817350349366208",
    "set_spent": "6197472048160186777",
    "set_hosts": "5445307250384075361",
    "set_files": "5807548507275403103",
    "set_run": "6197110630957196320",
    "set_stop": "6197472048160186777",
    "set_choose": "6323534814381089462",
    "buy_title": "5192732649046681353",
    "tg_bot": "5355051922862653659",
    "dc_bot": "4954332011016750073",
    "choose_type": "5206678515230989156",
    "plan_hdr": "4953974124276876243",
    "spec_dot": "5787420555359555384",
    "coat_shop": "6106892364708582106",
    "coat_robux": "6212995447242364617",
    "coat_topup": "6212995447242364617",
    "coat_sellmod": "6325675417491481533",
    "coat_rent": "4954254104604967967",
    "coat_rented": "5348386034835015762",
    "coat_disc_hdr": "4954359589001757382",
    "coat_disc_bot": "4953995745142244439",
    "coat_disc_send": "4954047727131427783",
}

# Master Registry of ALL Buttons (key, display_label, default_emoji_id, default_style)
ALL_BUTTON_DEFS: List[Tuple[str, str, Optional[str], Optional[str]]] = [
    # Main Menu
    ("my_hosting", "My Hosting", "5452165780579843515", "primary"),
    ("add_hosting", "Add Hosting Bot", "5447224884562263112", "success"),
    ("hosting_history", "Hosting history", "5197269100878907942", "primary"),
    ("package_premium", "Package Premium", "5431376038628171216", "primary"),
    ("deposit_menu", "Deposit / Top Up", "5447579253723918909", "success"),
    ("admin_contact", "Admin (Contact)", "5445372439397691719", "primary"),
    ("how_to_buy", "How to buy", "5447387942995655277", "primary"),
    ("user_setting", "Setting", "5444869180899752137", "primary"),
    ("admin_panel", "Admin Panel", "5445372439397691719", "primary"),
    # Settings Submenu
    ("notif_off", "Turn off notifications", "5244807637157029775", "danger"),
    ("notif_on", "Turn on notifications", "5242628160297641831", "success"),
    ("close_menu", "Close Menu", "6323379851961049041", "danger"),
    # Packages
    ("pkg_free1h", "Pkg: Free Host 1 hour", "5447579253723918909", "success"),
    ("pkg_7d", "Pkg: Hosting 7 Day", "5447579253723918909", "primary"),
    ("pkg_15d", "Pkg: Hosting 15 Day", "5447579253723918909", "primary"),
    ("pkg_30d", "Pkg: Hosting 30 Days", "5447579253723918909", "primary"),
    ("pkg_60d", "Pkg: Hosting 60 Days", "5447579253723918909", "primary"),
    ("pkg_self_custom", "Self-assessment", "5447479640547428304", "success"),
    ("type_telegram", "Telegram Bot", "5355051922862653659", "primary"),
    ("type_discord", "Discord Bot", "4954332011016750073", "primary"),
    # Hosting Controls
    ("bot_start", "Start", None, "success"),
    ("bot_restart", "Restart", None, "primary"),
    ("bot_stop", "Stop", None, "danger"),
    ("bot_log", "Log", "5197269100878907942", "primary"),
    ("bot_mgr", "Manager Bot", "5452165780579843515", "primary"),
    ("bot_backup_data", "Backup ទិន្នន័យ", "5447282724886839705", "primary"),
    ("bot_backup_env", "Backup + env", "6194731287794689167", "primary"),
    ("bot_restore_data", "Restore ទិន្នន័យ", "5433614747381538714", "primary"),
    ("bot_restore_env", "Restore + env", "6194731287794689167", "primary"),
    ("bot_change_env", "Change Environment Variable", "5444869180899752137", "primary"),
    ("bot_renew", "Renew Bot process", "5444860552310457690", "success"),
    ("bot_ai_fix", "Ai Fix Error install library", "5445373981290952548", "success"),
    ("bot_delete", "Delete Project", "5258130763148172425", "danger"),
    ("bot_del_yes", "ខ្ញុំចង់លុប", "5258453452631056344", "danger"),
    ("bot_del_no", "ខ្ញុំធ្វើលេងតេមិនលុបតេ", "5258108352008823107", "primary"),
    # Manager Bot Submenu
    ("mgr_token", "Change Token", None, "primary"),
    ("mgr_admin", "Change ID Admin", None, "primary"),
    ("mgr_code", "Change File Code", None, "primary"),
    ("mgr_lib", "Install Library", None, "primary"),
    # KHQR Payment Buttons
    ("khqr_pay_link", "Pay via ABA", None, "primary"),
    ("khqr_check", "Check Payment", None, "success"),
    ("pay_with_aba", "Pay With ABA", "6197097256429038948", "primary"),
    ("pay_with_balance", "Pay Balance", "6195200508676809790", "success"),
    # Navigation
    ("back_menu", "Back Menu", "5258084656674250503", "danger"),
    ("back", "Back", "5258084656674250503", "danger"),
    # Admin Panel Buttons
    ("adm_broadcast", "Admin: Broadcast", None, "primary"),
    ("adm_stats", "Admin: Statistics", None, "primary"),
    ("adm_deposit", "Admin: Deposit Money", None, "success"),
    ("adm_withdraw", "Admin: Withdraw Money", None, "danger"),
    ("adm_all_hosting", "Admin: View All Hosting", None, "primary"),
    ("adm_edit_pkg", "Admin: Edit Package Hosting", None, "primary"),
    ("adm_mgr_admin", "Admin: Manager Admin", "6019617138900212296", "primary"),
    ("adm_emoji", "Admin: Premium Emoji", None, "primary"),
    ("adm_client_server", "Admin: Client Server", None, "primary"),
    ("adm_log_chat", "Admin: Group / Channel", None, "primary"),
    ("adm_style_color", "Admin: Style Color", None, "primary"),
    ("adm_ai_security", "Admin: AI Security", None, "primary"),
    ("adm_set_howto", "Admin: Set How To buy", "5444961234933806330", "success"),
    ("adm_del_howto", "Admin: Del how to buy", "5447647474984449520", "danger"),
    # Edit Package Hosting Submenu
    ("adm_pkg_add", "PkgAdmin: Add Product", "54472248845622631", "success"),
    ("adm_pkg_del", "PkgAdmin: Delete Product", "5258130763148172425", "danger"),
    ("adm_pkg_price", "PkgAdmin: កែតម្លៃ Product", "5447579253723918909", "primary"),
    ("adm_free_close", "PkgAdmin: Close Free Bonuses", "6323271180698526585", "danger"),
    ("adm_free_open", "PkgAdmin: Open Free Bonuses", "6323433929894272747", "success"),
    ("adm_free_edit", "PkgAdmin: Edit Bonus Free", "6323546921893897438", "primary"),
    ("adm_back", "PkgAdmin: Back Admin", "6323379851961049041", "danger"),
    ("adm_cooldown", "PkgAdmin: Setting Coldow", "5433653135799228968", "primary"),
    ("adm_cd_limit", "Coldow: Set number of file changes", "5433653135799228968", "primary"),
    ("adm_cd_fee", "Coldow: Set file exchange rate", "5334673106202010226", "primary"),
    ("adm_cd_time", "Coldow: File change time", "5451646226975955576", "primary"),
    # Manager Admin Submenu
    ("adm_add_admin", "MgrAdmin: Add Admin", "6021868492037298942", "success"),
    ("adm_del_admin", "MgrAdmin: Del Admin", "6019548599812103366", "danger"),
    ("adm_view_admins", "MgrAdmin: Views Admin", "6021517988346206310", "primary"),
    ("adm_mgr_back", "MgrAdmin: Back Admin", "6023896773162967617", "danger"),
    # AI Security Submenu
    ("adm_ai_toggle", "AI: Scan ON/OFF", None, "primary"),
    ("adm_ai_set_key", "AI: Change Gemini API Key", None, "primary"),
    ("adm_ai_test", "AI: Test Gemini API", None, "success"),
    # Client Server Buttons
    ("adm_cs_files", "CS: មើល File កូត", "5452165780579843515", "primary"),
    ("adm_cs_zip", "CS: ទាញ កូត .zip", "5447282724886839705", "primary"),
    ("adm_cs_log", "CS: Log", "5197269100878907942", "primary"),
    ("adm_cs_stop", "CS: បញ្ឈប់", None, "danger"),
    ("adm_cs_restart", "CS: Restart", None, "primary"),
    ("adm_cs_full", "CS: Panel ពេញ", "5445372439397691719", "success"),
    # Coat Shop & Shop Coat Discount
    ("coat_shop", "Coat Shop", "6106892364708582106", "primary"),
    ("coat_robux", "Bot Robux", "6212995447242364617", "primary"),
    ("coat_topup", "Bot Topup", "6212995447242364617", "primary"),
    ("coat_sellmod", "Bot Sell Mod", "6325675417491481533", "primary"),
    ("coat_rent_btn", "ជួល Bot", "4954254104604967967", "success"),
    ("coat_discount", "Discount code", "6106892364708582106", "primary"),
    ("adm_coat_discount", "Admin: Shop Coat Discount", "6106892364708582106", "primary"),
    ("adm_coat_edit_price", "Coat: Edit Price rent Bot", "6106892364708582106", "primary"),
    ("adm_coat_edit_pct", "Coat: Edit Percentage", "4954047727131427783", "primary"),
]

TOKEN_REGEX = re.compile(r"\b(\d{8,12}:[A-Za-z0-9_-]{30,50})\b")
ADMIN_ID_REGEX = re.compile(
    r"(?:ADMIN_ID|OWNER_ID|ADMIN_IDS|OWNER|ADMIN)\s*[:=]\s*[\[\(\s'\"]*(\d{6,15})",
    re.IGNORECASE,
)

DANGEROUS_PATTERNS: List[Tuple[re.Pattern, str]] = [
    (re.compile(r"rm\s+-rf\s+/", re.I), "Destructive filesystem command (rm -rf /)"),
    (re.compile(r"shutil\.rmtree\s*\(\s*['\"]/['\"]", re.I), "Destructive rmtree on root"),
    (re.compile(r"os\.fork\s*\(", re.I), "Fork bomb / process fork detected"),
    (re.compile(r"socket\.SOCK_RAW", re.I), "Raw socket packet crafting (possible DDoS)"),
    (re.compile(r"\bfrom\s+scapy\b|\bimport\s+scapy\b", re.I), "Scapy packet flood library"),
    (re.compile(r":\(\)\s*\{\s*:\|:\s*&\s*\}\s*;", re.I), "Bash fork bomb"),
]

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("DonatHostingBot")

RUNNING_PROCESSES: Dict[int, subprocess.Popen] = {}
ACTIVE_KHQR_POLLERS: Dict[str, asyncio.Task] = {}

btn_fields = getattr(InlineKeyboardButton, "model_fields", {})
SUPPORTS_BTN_EMOJI = "icon_custom_emoji_id" in btn_fields
SUPPORTS_BTN_STYLE = "style" in btn_fields

rbtn_fields = getattr(KeyboardButton, "model_fields", {})
SUPPORTS_RBTN_EMOJI = "icon_custom_emoji_id" in rbtn_fields
SUPPORTS_RBTN_STYLE = "style" in rbtn_fields


def pe(key: str, fallback: str = "") -> str:
    eid = EMOJI_IDS.get(key)
    if not eid:
        return fallback
    return f'<tg-emoji emoji-id="{eid}">{fallback}</tg-emoji>'


async def safe_answer(
    call: CallbackQuery, text: Optional[str] = None, show_alert: bool = False
) -> None:
    try:
        await call.answer(text=text, show_alert=show_alert)
    except TelegramBadRequest:
        pass
    except Exception:
        pass


def _strip_custom_emojis_from_kb(
    kb: Optional[InlineKeyboardMarkup],
) -> Optional[InlineKeyboardMarkup]:
    if not kb:
        return None
    new_rows = []
    for row in kb.inline_keyboard:
        new_row = []
        for b in row:
            kwargs = {"text": b.text}
            if b.callback_data is not None:
                kwargs["callback_data"] = b.callback_data
            if b.url is not None:
                kwargs["url"] = b.url
            new_row.append(InlineKeyboardButton(**kwargs))
        new_rows.append(new_row)
    return InlineKeyboardMarkup(inline_keyboard=new_rows)


async def safe_edit_text(
    call: CallbackQuery, text: str, reply_markup: Optional[InlineKeyboardMarkup] = None
) -> None:
    try:
        await call.message.edit_text(text, reply_markup=reply_markup)
    except TelegramBadRequest as exc:
        if "message is not modified" in str(exc).lower():
            return
        logger.warning("safe_edit_text TelegramBadRequest: %s", exc)
        try:
            await call.message.answer(text, reply_markup=reply_markup)
            return
        except Exception:
            pass
        plain_text = re.sub(r"<tg-emoji[^>]*>(.*?)</tg-emoji>", r"\1", text)
        plain_kb = _strip_custom_emojis_from_kb(reply_markup)
        try:
            await call.message.edit_text(plain_text, reply_markup=plain_kb)
            return
        except Exception:
            pass
        try:
            await call.message.answer(plain_text, reply_markup=plain_kb)
        except Exception as exc2:
            logger.error("safe_edit_text final fallback failed: %s", exc2)
    except Exception as exc:
        logger.error("safe_edit_text unexpected error: %s", exc)
    except Exception:
        pass


# ==========================================
# DATABASE (vbendevhisting.db)
# ==========================================
def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with get_db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                full_name TEXT,
                balance REAL DEFAULT 0.0,
                created_at TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS admins (
                user_id INTEGER PRIMARY KEY,
                added_by INTEGER,
                created_at TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS hostings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                bot_token TEXT NOT NULL,
                bot_username TEXT,
                bot_name TEXT,
                owner_admin_id INTEGER NOT NULL,
                package_key TEXT NOT NULL,
                package_name TEXT NOT NULL,
                price REAL NOT NULL,
                file_type TEXT NOT NULL,
                entry_file TEXT NOT NULL,
                folder_path TEXT NOT NULL,
                status TEXT DEFAULT 'stopped',
                pid INTEGER,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS khqr_payments (
                payment_id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                amount REAL NOT NULL,
                status TEXT DEFAULT 'Pending',
                checkout_url TEXT,
                aba_deeplink TEXT,
                expires_at TEXT,
                pkg_meta TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS packages (
                pkg_key TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                hours INTEGER NOT NULL,
                price REAL NOT NULL,
                stars INTEGER NOT NULL,
                sort_order INTEGER NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS button_configs (
                btn_key TEXT PRIMARY KEY,
                label TEXT NOT NULL,
                emoji_id TEXT,
                style TEXT
            )
            """
        )
        for idx, p in enumerate(DEFAULT_PACKAGES):
            conn.execute(
                """
                INSERT OR IGNORE INTO packages (pkg_key, name, hours, price, stars, sort_order)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (p["key"], p["name"], p["hours"], p["price"], p["stars"], idx),
            )
        for bkey, blabel, bemoji, bstyle in ALL_BUTTON_DEFS:
            conn.execute(
                """
                INSERT OR IGNORE INTO button_configs (btn_key, label, emoji_id, style)
                VALUES (?, ?, ?, ?)
                """,
                (bkey, blabel, bemoji, bstyle),
            )
        conn.execute(
            "INSERT OR IGNORE INTO settings (key, value) VALUES ('gemini_api_key', ?)",
            (DEFAULT_GEMINI_API_KEY,),
        )
        conn.execute(
            "INSERT OR IGNORE INTO settings (key, value) VALUES ('ai_scan_enabled', '1')"
        )
        conn.execute(
            "INSERT OR IGNORE INTO settings (key, value) VALUES ('free_bonus_enabled', '1')"
        )
        conn.execute(
            "INSERT OR IGNORE INTO settings (key, value) VALUES ('max_file_changes', '0')"
        )
        conn.execute(
            "INSERT OR IGNORE INTO settings (key, value) VALUES ('file_change_fee', '0')"
        )
        conn.execute(
            "INSERT OR IGNORE INTO settings (key, value) VALUES ('file_change_cooldown_min', '0')"
        )
        conn.execute(
            "INSERT OR IGNORE INTO settings (key, value) VALUES ('coat_price_robux', '1.00')"
        )
        conn.execute(
            "INSERT OR IGNORE INTO settings (key, value) VALUES ('coat_price_topup', '1.00')"
        )
        conn.execute(
            "INSERT OR IGNORE INTO settings (key, value) VALUES ('coat_price_sellmod', '1.00')"
        )
        conn.execute(
            "INSERT OR IGNORE INTO settings (key, value) VALUES ('coat_discount_pct', '2')"
        )
        for col_sql in (
            "ALTER TABLE khqr_payments ADD COLUMN pkg_meta TEXT",
            "ALTER TABLE users ADD COLUMN total_deposited REAL DEFAULT 0.0",
            "ALTER TABLE users ADD COLUMN total_spent REAL DEFAULT 0.0",
            "ALTER TABLE users ADD COLUMN file_changes_count INTEGER DEFAULT 0",
            "ALTER TABLE users ADD COLUMN notifications_enabled INTEGER DEFAULT 1",
            "ALTER TABLE packages ADD COLUMN bot_type TEXT DEFAULT 'telegram'",
            "ALTER TABLE packages ADD COLUMN cpu TEXT DEFAULT '30%'",
            "ALTER TABLE packages ADD COLUMN ram TEXT DEFAULT '128MB'",
            "ALTER TABLE packages ADD COLUMN disk TEXT DEFAULT '512MB'",
            "ALTER TABLE packages ADD COLUMN emoji_id TEXT",
            "ALTER TABLE hostings ADD COLUMN bot_type TEXT DEFAULT 'telegram'",
            "ALTER TABLE hostings ADD COLUMN file_changes_used INTEGER DEFAULT 0",
            "ALTER TABLE hostings ADD COLUMN last_file_change_at TEXT",
            "ALTER TABLE hostings ADD COLUMN is_coat_shop INTEGER DEFAULT 0",
            "ALTER TABLE users ADD COLUMN coat_discount_unlocked INTEGER DEFAULT 0",
        ):
            try:
                conn.execute(col_sql)
            except Exception:
                pass
        conn.execute(
            """
            INSERT OR IGNORE INTO packages (pkg_key, name, hours, price, stars, sort_order, bot_type, cpu, ram, disk)
            VALUES ('dc_plan1', 'Plan 1', 720, 0.50, 25, 10, 'discord', '30%', '128MB', '512MB')
            """
        )
        conn.commit()


def is_admin(user_id: int) -> bool:
    if user_id in ADMIN_IDS:
        return True
    with get_db() as conn:
        row = conn.execute("SELECT 1 FROM admins WHERE user_id = ?", (user_id,)).fetchone()
        return row is not None


def get_all_admin_ids() -> List[int]:
    ids = list(ADMIN_IDS)
    with get_db() as conn:
        rows = conn.execute("SELECT user_id FROM admins").fetchall()
        for r in rows:
            if r["user_id"] not in ids:
                ids.append(r["user_id"])
    return ids


def add_db_admin(user_id: int, added_by: int) -> None:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with get_db() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO admins (user_id, added_by, created_at) VALUES (?, ?, ?)",
            (user_id, added_by, now),
        )
        conn.commit()


def del_db_admin(user_id: int) -> bool:
    if user_id in ADMIN_IDS:
        return False
    with get_db() as conn:
        cur = conn.execute("DELETE FROM admins WHERE user_id = ?", (user_id,))
        conn.commit()
        return cur.rowcount > 0


def get_btn_config(btn_key: str) -> Tuple[Optional[str], Optional[str]]:
    with get_db() as conn:
        row = conn.execute(
            "SELECT emoji_id, style FROM button_configs WHERE btn_key = ?", (btn_key,)
        ).fetchone()
        if row:
            return row["emoji_id"], row["style"]
    return None, None


def get_all_btn_configs() -> List[sqlite3.Row]:
    with get_db() as conn:
        return conn.execute("SELECT * FROM button_configs ORDER BY rowid ASC").fetchall()


def set_btn_emoji(btn_key: str, emoji_id: Optional[str]) -> None:
    with get_db() as conn:
        conn.execute(
            "UPDATE button_configs SET emoji_id = ? WHERE btn_key = ?",
            (emoji_id, btn_key),
        )
        conn.commit()


def set_btn_style(btn_key: str, style: Optional[str]) -> None:
    with get_db() as conn:
        if btn_key == "__ALL__":
            conn.execute("UPDATE button_configs SET style = ?", (style,))
        else:
            conn.execute(
                "UPDATE button_configs SET style = ? WHERE btn_key = ?",
                (style, btn_key),
            )
        conn.commit()


def make_btn(
    text: str,
    callback_data: Optional[str] = None,
    url: Optional[str] = None,
    btn_key: Optional[str] = None,
    fallback_emoji: str = "",
) -> InlineKeyboardButton:
    emoji_id, btn_style = get_btn_config(btn_key) if btn_key else (None, None)

    if emoji_id and SUPPORTS_BTN_EMOJI:
        btn_text = text
    else:
        btn_text = f"{fallback_emoji} {text}".strip() if fallback_emoji else text

    kwargs: Dict[str, Any] = {"text": btn_text}
    if callback_data is not None:
        kwargs["callback_data"] = callback_data
    if url is not None:
        kwargs["url"] = url
    if emoji_id and SUPPORTS_BTN_EMOJI:
        kwargs["icon_custom_emoji_id"] = emoji_id
    if btn_style in {"primary", "danger", "success"} and SUPPORTS_BTN_STYLE:
        kwargs["style"] = btn_style
    return InlineKeyboardButton(**kwargs)


def make_reply_btn(text: str, btn_key: Optional[str] = None) -> KeyboardButton:
    """Create Reply KeyboardButton with Premium Custom Emoji & Style Color if supported."""
    emoji_id, btn_style = get_btn_config(btn_key) if btn_key else (None, None)
    kwargs: Dict[str, Any] = {"text": text}
    if emoji_id and SUPPORTS_RBTN_EMOJI:
        kwargs["icon_custom_emoji_id"] = emoji_id
    if btn_style in {"primary", "danger", "success"} and SUPPORTS_RBTN_STYLE:
        kwargs["style"] = btn_style
    return KeyboardButton(**kwargs)


def add_user_stat(user_id: int, col: str, delta: float) -> None:
    if col not in {"total_deposited", "total_spent", "file_changes_count"}:
        return
    with get_db() as conn:
        conn.execute(
            f"UPDATE users SET {col} = COALESCE({col}, 0) + ? WHERE user_id = ?",
            (delta, user_id),
        )
        conn.commit()


def get_packages(include_free: bool = True, bot_type: Optional[str] = None) -> List[sqlite3.Row]:
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM packages ORDER BY sort_order ASC").fetchall()
    out = []
    for r in rows:
        if not include_free and r["pkg_key"] == "free1h":
            continue
        rtype = (r["bot_type"] if "bot_type" in r.keys() else "telegram") or "telegram"
        if bot_type and rtype != bot_type and r["pkg_key"] != "free1h":
            continue
        out.append(r)
    return out


def get_package(pkg_key: str) -> Optional[sqlite3.Row]:
    with get_db() as conn:
        return conn.execute(
            "SELECT * FROM packages WHERE pkg_key = ?", (pkg_key,)
        ).fetchone()


def update_package_price(pkg_key: str, price: float, stars: Optional[int] = None) -> None:
    with get_db() as conn:
        if stars is not None:
            conn.execute(
                "UPDATE packages SET price = ?, stars = ? WHERE pkg_key = ?",
                (price, stars, pkg_key),
            )
        else:
            conn.execute(
                "UPDATE packages SET price = ? WHERE pkg_key = ?",
                (price, pkg_key),
            )
        conn.commit()


def add_package(
    name: str,
    hours: int,
    price: float,
    stars: int,
    bot_type: str = "telegram",
    cpu: str = "30%",
    ram: str = "128MB",
    disk: str = "512MB",
    emoji_id: Optional[str] = None,
) -> str:
    pkg_key = f"p{int(datetime.now().timestamp())}"
    em = emoji_id or "5447579253723918909"
    with get_db() as conn:
        max_ord = conn.execute("SELECT COALESCE(MAX(sort_order), 0) FROM packages").fetchone()[0]
        conn.execute(
            """
            INSERT INTO packages (pkg_key, name, hours, price, stars, sort_order, bot_type, cpu, ram, disk, emoji_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (pkg_key, name, hours, price, stars, max_ord + 1, bot_type, cpu, ram, disk, em),
        )
        conn.execute(
            "INSERT OR IGNORE INTO button_configs (btn_key, label, emoji_id, style) VALUES (?, ?, ?, ?)",
            (f"pkg_{pkg_key}", f"Pkg: {name}", em, "primary"),
        )
        conn.commit()
    return pkg_key


def delete_package(pkg_key: str) -> bool:
    if pkg_key == "free1h":
        return False
    with get_db() as conn:
        cur = conn.execute("DELETE FROM packages WHERE pkg_key = ?", (pkg_key,))
        conn.execute("DELETE FROM button_configs WHERE btn_key = ?", (f"pkg_{pkg_key}",))
        conn.commit()
        return cur.rowcount > 0


def ensure_user(user_id: int, username: Optional[str], full_name: str) -> Tuple[sqlite3.Row, bool]:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    uname = username or "NoUsername"
    is_new = False
    with get_db() as conn:
        row = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
        if row is None:
            is_new = True
            conn.execute(
                "INSERT INTO users (user_id, username, full_name, balance, created_at) VALUES (?, ?, ?, 0.0, ?)",
                (user_id, uname, full_name, now),
            )
        else:
            conn.execute(
                "UPDATE users SET username = ?, full_name = ? WHERE user_id = ?",
                (uname, full_name, user_id),
            )
        conn.commit()
        return conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone(), is_new


def get_user(user_id: int) -> Optional[sqlite3.Row]:
    with get_db() as conn:
        return conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()


def update_balance(user_id: int, delta: float) -> float:
    with get_db() as conn:
        conn.execute(
            "UPDATE users SET balance = MAX(0.0, balance + ?) WHERE user_id = ?",
            (delta, user_id),
        )
        conn.commit()
        row = conn.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,)).fetchone()
        return float(row["balance"]) if row else 0.0


def get_setting(key: str) -> Optional[str]:
    with get_db() as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else None


def set_setting(key: str, value: str) -> None:
    with get_db() as conn:
        conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )
        conn.commit()


async def send_log_to_group(bot: Bot, text: str) -> None:
    chat_id = get_setting("log_chat_id")
    if not chat_id:
        return
    try:
        target: Any = int(chat_id) if chat_id.lstrip("-").isdigit() else chat_id
        await bot.send_message(chat_id=target, text=text)
    except Exception as exc:
        logger.warning("Failed to send log to Group/Channel (%s): %s", chat_id, exc)


# ==========================================
# KHQRPAY.SITE ABA PAYMENT CLIENT
# ==========================================
KHQR_ERROR_MESSAGES: Dict[str, str] = {
    "missing_api_key": "មិនទាន់បានកំណត់ KHQRPAY_API_KEY នៅក្នុងកូដទេ។",
    "invalid_api_key": "KHQRPAY_API_KEY មិនត្រឹមត្រូវ ឬត្រូវបានបិទ។",
    "ip_not_allowed": "IP របស់ Server មិនត្រូវបានអនុញ្ញាតក្នុង Whitelist ទេ។",
    "key_not_configured": "API Key មិនទាន់បានភ្ជាប់ ABA Link នៅលើ khqrpay.site ទេ។",
    "wrong_key_type": "API Key នេះមិនមែនជា ABA Key ទេ។",
    "missing_payment_link": "ABA static link មិនទាន់បានកំណត់លើ API Key ទេ។",
    "invalid_amount": "ចំនួនទឹកប្រាក់មិនត្រឹមត្រូវ ($0.01 - $10,000)។",
    "payment_not_found": "រកមិនឃើញ Payment ID នេះទេ។",
    "rate_limited": "សំណើច្រើនពេក សូមរង់ចាំបន្តិច។",
    "qr_creation_failed": "មិនអាចបង្កើត QR បានទេ សូមសាកល្បងម្ដងទៀត។",
    "aba_unavailable": "ប្រព័ន្ធ ABA កំពុងរអាក់រអួលបណ្ដោះអាសន្ន។",
}


async def khqr_create_aba_payment(amount: float) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """
    Create real ABA KHQR payment via POST https://khqrpay.site/api/v1/aba/create
    """
    if not KHQRPAY_API_KEY or KHQRPAY_API_KEY == "sk_your_api_key":
        return None, KHQR_ERROR_MESSAGES["missing_api_key"]

    url = f"{KHQRPAY_BASE_URL}/api/v1/aba/create"
    headers = {
        "Authorization": f"Bearer {KHQRPAY_API_KEY}",
        "Content-Type": "application/json",
    }
    payload: Dict[str, Any] = {"amount": round(float(amount), 2)}
    if KHQRPAY_WEBHOOK_URL:
        payload["webhook"] = KHQRPAY_WEBHOOK_URL
    if KHQRPAY_WEBHOOK_SECRET:
        payload["webhook_secret"] = KHQRPAY_WEBHOOK_SECRET

    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(
                url, json=payload, headers=headers, timeout=aiohttp.ClientTimeout(total=20)
            ) as resp:
                data = await resp.json(content_type=None)
                if resp.status == 200 and data.get("ok"):
                    return data, None
                err_code = str(data.get("error", f"http_{resp.status}"))
                err_msg = KHQR_ERROR_MESSAGES.get(
                    err_code, data.get("error_text") or data.get("msg") or err_code
                )
                return None, f"[{err_code}] {err_msg}"
    except Exception as exc:
        return None, f"Network error: {exc}"


async def khqr_check_payment(payment_id: str) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """
    Check payment status via GET https://khqrpay.site/api/v1/payment?id={id}
    """
    url = f"{KHQRPAY_BASE_URL}/api/v1/payment?id={urllib.parse.quote(str(payment_id))}"
    headers = {"Authorization": f"Bearer {KHQRPAY_API_KEY}"}
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(
                url, headers=headers, timeout=aiohttp.ClientTimeout(total=15)
            ) as resp:
                data = await resp.json(content_type=None)
                if resp.status == 200 and "payment" in data:
                    return data["payment"], None
                if resp.status == 200 and "status" in data:
                    return data, None
                err_code = str(data.get("error", f"http_{resp.status}"))
                err_msg = KHQR_ERROR_MESSAGES.get(
                    err_code, data.get("error_text") or data.get("msg") or err_code
                )
                return None, f"[{err_code}] {err_msg}"
    except Exception as exc:
        return None, f"Network error: {exc}"


def verify_khqr_webhook_signature(raw_body: bytes, sig_header: str) -> bool:
    """Verify X-Webhook-Signature (sha256=...) using KHQRPAY_WEBHOOK_SECRET."""
    if not KHQRPAY_WEBHOOK_SECRET:
        return True
    expected = "sha256=" + hmac.new(
        KHQRPAY_WEBHOOK_SECRET.encode("utf-8"), raw_body, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, sig_header or "")


def extract_khqr_merchant_name(qr_payload: str) -> str:
    """Parse EMVCo KHQR TLV Tag 59 (Merchant Name) from the API qr string."""
    i = 0
    n = len(qr_payload)
    while i + 4 <= n:
        tag = qr_payload[i : i + 2]
        len_str = qr_payload[i + 2 : i + 4]
        if not len_str.isdigit():
            break
        val_len = int(len_str)
        val_start = i + 4
        val_end = val_start + val_len
        if val_end > n:
            break
        val = qr_payload[val_start:val_end]
        if tag == "59" and val.strip():
            return val.strip()
        i = val_end
    return "ABA PAY"


def compose_khqr_card(
    qr_bytes: bytes, amount: float, merchant_name: str = "ABA PAY"
) -> bytes:
    """Draw the vertical ABA PAY / KHQR card matching the official KHQR layout."""
    import io
    from PIL import Image, ImageDraw, ImageFont

    W, H = 600, 1080
    canvas = Image.new("RGB", (W, H), (255, 255, 255))
    draw = ImageDraw.Draw(canvas)

    def load_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
        candidates = (
            [
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            ]
            if bold
            else [
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            ]
        )
        for fp in candidates:
            if Path(fp).exists():
                return ImageFont.truetype(fp, size)
        return ImageFont.load_default()

    f_aba = load_font(62, bold=True)
    f_khqr = load_font(34, bold=True)
    f_name = load_font(26, bold=False)
    f_amt = load_font(52, bold=True)
    f_usd = load_font(26, bold=False)
    f_foot = load_font(21, bold=False)

    # 1. Top "ABA'PAY" header
    aba_w = draw.textbbox((0, 0), "ABA", font=f_aba)[2]
    pay_w = draw.textbbox((0, 0), "PAY", font=f_aba)[2]
    gap = 18
    start_x = (W - (aba_w + gap + pay_w)) // 2
    draw.text((start_x, 34), "ABA", fill=(0, 82, 114), font=f_aba)
    # Red apostrophe/tick between ABA and PAY
    tick_x = start_x + aba_w + 3
    draw.rectangle([tick_x, 26, tick_x + 7, 50], fill=(225, 35, 46))
    draw.text((start_x + aba_w + gap, 34), "PAY", fill=(0, 180, 229), font=f_aba)

    # 2. Card shadow + white rounded card
    cx1, cy1, cx2, cy2 = 45, 145, 555, 945
    draw.rounded_rectangle([cx1 + 3, cy1 + 6, cx2 + 3, cy2 + 8], radius=30, fill=(229, 231, 235))
    draw.rounded_rectangle(
        [cx1, cy1, cx2, cy2], radius=28, fill=(255, 255, 255), outline=(229, 231, 235), width=2
    )

    # 3. Red KHQR top banner + right angled notch
    red = (225, 35, 46)
    banner_h = 84
    draw.rounded_rectangle([cx1, cy1, cx2, cy1 + banner_h], radius=28, fill=red)
    draw.rectangle([cx1, cy1 + 32, cx2, cy1 + banner_h], fill=red)
    # Angled red triangle notch on bottom-right of banner
    draw.polygon(
        [(cx2 - 42, cy1 + banner_h), (cx2, cy1 + banner_h), (cx2, cy1 + banner_h + 42)],
        fill=red,
    )
    khqr_w = draw.textbbox((0, 0), "KHQR", font=f_khqr)[2]
    draw.text(((W - khqr_w) // 2, cy1 + 24), "KHQR", fill=(255, 255, 255), font=f_khqr)

    # 4. Merchant Name & Amount
    m_name = (merchant_name or "ABA PAY")[:28].upper()
    draw.text((cx1 + 42, cy1 + 114), m_name, fill=(31, 41, 55), font=f_name)

    amt_str = f"{amount:.2f}"
    amt_bbox = draw.textbbox((0, 0), amt_str, font=f_amt)
    amt_w = amt_bbox[2] - amt_bbox[0]
    draw.text((cx1 + 42, cy1 + 154), amt_str, fill=(17, 24, 39), font=f_amt)
    draw.text((cx1 + 42 + amt_w + 12, cy1 + 178), "USD", fill=(55, 65, 81), font=f_usd)

    # 5. Dashed divider line
    dash_y = cy1 + 242
    for dx in range(cx1 + 18, cx2 - 18, 18):
        draw.line([(dx, dash_y), (min(dx + 9, cx2 - 18), dash_y)], fill=(209, 213, 219), width=2)

    # 6. QR Code centered + red Bakong/KHQR center icon
    qr_size = 410
    qr_img = Image.open(io.BytesIO(qr_bytes)).convert("RGB").resize((qr_size, qr_size), Image.NEAREST)
    qx = (W - qr_size) // 2
    qy = dash_y + 44
    canvas.paste(qr_img, (qx, qy))

    mx, my = qx + qr_size // 2, qy + qr_size // 2
    draw.ellipse([mx - 28, my - 28, mx + 28, my + 28], fill=(255, 255, 255))
    draw.ellipse([mx - 23, my - 23, mx + 23, my + 23], fill=red)
    draw.ellipse([mx - 11, my - 11, mx + 11, my + 11], outline=(255, 255, 255), width=3)

    # 7. Footer text
    foot1 = "Scan with ABA Mobile or any KHQR"
    foot2 = "supported banking app"
    f1w = draw.textbbox((0, 0), foot1, font=f_foot)[2]
    f2w = draw.textbbox((0, 0), foot2, font=f_foot)[2]
    draw.text(((W - f1w) // 2, cy2 + 30), foot1, fill=(107, 114, 128), font=f_foot)
    draw.text(((W - f2w) // 2, cy2 + 58), foot2, fill=(107, 114, 128), font=f_foot)

    out = io.BytesIO()
    canvas.save(out, format="PNG")
    return out.getvalue()


def ensure_pillow() -> bool:
    try:
        import PIL  # noqa: F401
        return True
    except ImportError:
        try:
            subprocess.check_call([sys.executable, "-m", "pip", "install", "pillow"])
            return True
        except Exception as exc:
            logger.error("Failed to auto-install pillow: %s", exc)
            return False


async def fetch_qr_png_bytes(qr_payload: str, amount: Optional[float] = None) -> Optional[bytes]:
    """Render KHQR payload string into a clean PNG QR card for Telegram sendPhoto."""
    qr_url = (
        "https://api.qrserver.com/v1/create-qr-code/?size=600x600&margin=10&data="
        + urllib.parse.quote(qr_payload)
    )
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(qr_url, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                if resp.status == 200:
                    raw_qr = await resp.read()
                    if amount is not None:
                        ensure_pillow()
                        try:
                            return compose_khqr_card(raw_qr, amount, extract_khqr_merchant_name(qr_payload))
                        except Exception as exc:
                            logger.error("QR card composite failed: %s", exc, exc_info=True)
                    return raw_qr
    except Exception as exc:
        logger.warning("QR PNG render failed: %s", exc)
    return None


async def settle_khqr_payment(
    bot: Bot,
    payment_id: str,
    amount: float,
    dp: Optional[Dispatcher] = None,
) -> bool:
    """Idempotently mark a KHQR payment as Paid and credit balance or unlock package upload."""
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM khqr_payments WHERE payment_id = ?", (str(payment_id),)
        ).fetchone()
        if not row or row["status"] == "Paid":
            return False
        conn.execute(
            "UPDATE khqr_payments SET status = 'Paid' WHERE payment_id = ?",
            (str(payment_id),),
        )
        conn.commit()
        uid = int(row["user_id"])
        amt = float(amount or row["amount"])
        pkg_meta_raw = row["pkg_meta"] if "pkg_meta" in row.keys() else None

    if pkg_meta_raw:
        try:
            meta = json.loads(pkg_meta_raw)
        except Exception:
            meta = None
    else:
        meta = None

    if meta and dp is not None:
        from aiogram.fsm.storage.base import StorageKey
        ctx = FSMContext(
            storage=dp.storage,
            key=StorageKey(bot_id=bot.id, chat_id=uid, user_id=uid),
        )
        if meta.get("coat_prod"):
            await ctx.set_state(UserStates.waiting_coat_token)
            await ctx.update_data(
                coat_prod=meta.get("coat_prod"),
                pkg_key=meta.get("pkg_key"),
                custom_pkg=meta.get("custom_pkg"),
                paid_via_stars=False,
                paid_via_aba=True,
                aba_paid_amount=amt,
            )
            try:
                await bot.send_message(
                    uid,
                    f"✅ <b>ការទូទាត់ ABA KHQR ${amt:.2f} សម្រាប់ {html.escape(meta.get('name', 'Bot'))} ជោគជ័យ!</b>\n\n"
                    "🔑 <b>សូមផ្ញើ Token Bot របស់អ្នក (ពី @BotFather) មកទីនេះ៖</b>",
                    reply_markup=back_menu_kb("back_menu", "Back Menu"),
                )
            except Exception:
                pass
            await send_log_to_group(
                bot,
                f"🛍 <b>Coat Shop ABA KHQR Paid!</b>\n"
                f"• Payment ID: <code>{html.escape(str(payment_id))}</code>\n"
                f"• User ID: <code>{uid}</code>\n"
                f"• Product: <b>{html.escape(meta.get('name', ''))}</b> (${amt:.2f})",
            )
            return True
        await ctx.set_state(UserStates.waiting_bot_file)
        await ctx.update_data(
            pkg_key=meta.get("pkg_key"),
            custom_pkg=meta.get("custom_pkg"),
            paid_via_stars=False,
            paid_via_aba=True,
            aba_paid_amount=amt,
        )
        try:
            await bot.send_message(
                uid,
                f"✅ <b>ការទូទាត់ ABA KHQR ${amt:.2f} សម្រាប់ {html.escape(meta.get('name', 'Hosting'))} ជោគជ័យ!</b>\n\n"
                "☺️ <b>Please upload your Bot code file here៖</b>\n"
                "📥 You can upload files in the following file types: <b>.zip / .py / .js</b>\n\n"
                "⚠️ Please note that the code file will contain the Token Bot. "
                "You can only upload a file of <b>2.5MB</b>:",
                reply_markup=back_menu_kb("back_menu", "Back Menu"),
            )
        except Exception:
            pass
        await send_log_to_group(
            bot,
            f"💳 <b>ABA KHQR Package Paid!</b>\n"
            f"• Payment ID: <code>{html.escape(str(payment_id))}</code>\n"
            f"• User ID: <code>{uid}</code>\n"
            f"• Package: <b>{html.escape(meta.get('name', ''))}</b> (${amt:.2f})",
        )
        return True

    new_bal = update_balance(uid, amt)
    add_user_stat(uid, 'total_deposited', amt)
    try:
        await bot.send_message(
            uid,
            f"✅ <b>ការទូទាត់ ABA KHQR ជោគជ័យ!</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"• <b>Payment ID:</b> <code>{html.escape(str(payment_id))}</code>\n"
            f"• <b>Amount:</b> <b>+${amt:.2f}</b>\n"
            f"• <b>Current Balance:</b> <b>${new_bal:.2f}</b>",
            reply_markup=main_reply_kb(uid),
        )
    except Exception:
        pass
    await send_log_to_group(
        bot,
        f"💳 <b>ABA KHQR Paid!</b>\n"
        f"• Payment ID: <code>{html.escape(str(payment_id))}</code>\n"
        f"• User ID: <code>{uid}</code>\n"
        f"• Amount: <b>${amt:.2f}</b>\n"
        f"• New Balance: <b>${new_bal:.2f}</b>",
    )
    return True


def build_khqr_caption(amount: float, remaining_sec: int) -> str:
    mins, secs = divmod(max(0, remaining_sec), 60)
    return (
        f"{pe('topup_aba', '🏦')} <b>ABA PAY WAY</b>\n"
        f"{pe('topup_money', '💵')} <b>តម្លៃត្រូវ Pay៖</b> <b>${amount:.2f}</b>\n"
        f"{pe('topup_check', '🔄')} ពេលដែលផេររួចប្រព័ន្វនឹងឆែក5វិនាទីម្ដង…..\n"
        f"{pe('topup_once', '⚠️')} QR 1 ស្គេនបានតែ 1ម្ដងតេ\n"
        f"{pe('topup_auto', '⚡')} ពេលអ្នកផេររួចភ្លាមប្រព័ន្វទម្លាក់លុយចូលគណនីអ្នកស្វ័យប្រវត្តិមង….\n"
        f"{pe('topup_timer', '⏳')} QR ផុត <b>{mins} : {secs:02d} នាទី</b>"
    )


async def poll_khqr_payment_task(
    bot: Bot,
    payment_id: str,
    amount: float,
    chat_id: int,
    message_id: int,
    reply_markup: InlineKeyboardMarkup,
    dp: Optional[Dispatcher] = None,
) -> None:
    """Check payment every 5s and update 9:00 countdown timer live."""
    remaining = 540  # 9 minutes
    try:
        while remaining > 0:
            await asyncio.sleep(5)
            remaining = max(0, remaining - 5)

            with get_db() as conn:
                row = conn.execute(
                    "SELECT status FROM khqr_payments WHERE payment_id = ?",
                    (str(payment_id),),
                ).fetchone()
                if not row or row["status"] in {"Paid", "Expired", "Failed"}:
                    return

            pmt, err = await khqr_check_payment(str(payment_id))
            if not err and pmt:
                status = str(pmt.get("status", "Pending"))
                if status == "Paid":
                    amt = float(pmt.get("amount", amount))
                    await settle_khqr_payment(bot, str(payment_id), amt, dp=dp)
                    try:
                        await bot.delete_message(chat_id=chat_id, message_id=message_id)
                    except Exception:
                        pass
                    return
                if status in {"Expired", "Failed"}:
                    with get_db() as conn:
                        conn.execute(
                            "UPDATE khqr_payments SET status = ? WHERE payment_id = ?",
                            (status, str(payment_id)),
                        )
                        conn.commit()
                    try:
                        await bot.edit_message_caption(
                            chat_id=chat_id,
                            message_id=message_id,
                            caption=f"⌛ <b>QR ផុតកំណត់ហើយ ({status}) — Payment #{payment_id}</b>",
                        )
                    except Exception:
                        pass
                    return

            if remaining <= 0:
                with get_db() as conn:
                    conn.execute(
                        "UPDATE khqr_payments SET status = 'Expired' WHERE payment_id = ?",
                        (str(payment_id),),
                    )
                    conn.commit()
                try:
                    await bot.edit_message_caption(
                        chat_id=chat_id,
                        message_id=message_id,
                        caption=f"{pe('topup_timer', '⌛')} <b>QR ផុតកំណត់ហើយ (0 : 00 នាទី)</b>",
                    )
                except Exception:
                    pass
                return

            try:
                await bot.edit_message_caption(
                    chat_id=chat_id,
                    message_id=message_id,
                    caption=build_khqr_caption(amount, remaining),
                    reply_markup=reply_markup,
                )
            except Exception:
                pass
    except asyncio.CancelledError:
        pass
    finally:
        ACTIVE_KHQR_POLLERS.pop(str(payment_id), None)


# ==========================================
# GEMINI AI ENGINE (Multi-Model + Auto-Discovery)
# ==========================================
async def discover_gemini_models(api_key: str) -> List[str]:
    url = "https://generativelanguage.googleapis.com/v1beta/models?pageSize=200"
    names: List[str] = []
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(
                url,
                headers={"x-goog-api-key": api_key},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp:
                if resp.status != 200:
                    return []
                data = await resp.json()
                for m in data.get("models", []):
                    n = m.get("name", "").split("/", 1)[-1]
                    if (
                        "generateContent" in m.get("supportedGenerationMethods", [])
                        and "flash" in n
                        and not any(
                            x in n
                            for x in ("image", "tts", "live", "audio", "embed", "thinking", "exp", "robotics")
                        )
                    ):
                        names.append(n)
    except Exception:
        return []

    def sort_key(n: str) -> Tuple[bool, float, str]:
        v = re.search(r"(\d+(?:\.\d+)?)", n)
        return ("lite" in n, -(float(v.group(1)) if v else 0.0), n)

    return sorted(names, key=sort_key)


async def call_gemini_json(prompt: str, api_key: str) -> Tuple[Optional[Dict[str, Any]], Optional[str], str]:
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.1,
            "responseMimeType": "application/json",
        },
    }
    headers = {"Content-Type": "application/json", "x-goog-api-key": api_key}
    order = _GOOD_GEMINI_MODEL + [m for m in GEMINI_MODELS if m not in _GOOD_GEMINI_MODEL]
    errs: List[str] = []

    async def try_list(models: List[str]) -> Optional[Tuple[Dict[str, Any], str]]:
        async with aiohttp.ClientSession() as session:
            for model in models:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
                try:
                    async with session.post(
                        url,
                        json=body,
                        headers=headers,
                        timeout=aiohttp.ClientTimeout(total=30),
                    ) as resp:
                        raw = await resp.text()
                        if resp.status in (400, 401, 403):
                            raise RuntimeError(f"HTTP {resp.status} ({model}): {raw[:300]}")
                        if resp.status != 200:
                            errs.append(f"{model}→HTTP {resp.status}")
                            continue
                        data = json.loads(raw)
                        text_out = "".join(
                            p.get("text", "")
                            for p in data["candidates"][0]["content"]["parts"]
                        ).strip()
                        if text_out:
                            _GOOD_GEMINI_MODEL[:] = [model]
                            return json.loads(text_out), model
                except RuntimeError:
                    raise
                except Exception as exc:
                    errs.append(f"{model}→{exc}")
        return None

    try:
        res = await try_list(order)
        if res is None:
            discovered = [m for m in await discover_gemini_models(api_key) if m not in order]
            if discovered:
                res = await try_list(discovered)
        if res is not None:
            return res[0], None, res[1]
        return None, " | ".join(errs) or "No working Gemini model found", ""
    except Exception as exc:
        return None, str(exc), ""


def collect_code_sample(folder: Path, max_chars: int = 24000) -> str:
    code_exts = {".py", ".js", ".ts", ".sh", ".json", ".txt"}
    chunks: List[str] = []
    total = 0
    for root, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in {"node_modules", "__pycache__", ".git", "venv"}]
        for fname in sorted(files):
            fpath = Path(root) / fname
            if fpath.suffix.lower() not in code_exts:
                continue
            try:
                content = fpath.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                continue
            rel = str(fpath.relative_to(folder))
            block = f"\n=== FILE: {rel} ===\n{content[:8000]}\n"
            chunks.append(block)
            total += len(block)
            if total >= max_chars:
                return "".join(chunks)[:max_chars]
    return "".join(chunks)


def static_security_check(code_text: str) -> Tuple[bool, str]:
    for pat, reason in DANGEROUS_PATTERNS:
        if pat.search(code_text):
            return False, reason
    return True, "OK"


async def run_full_security_scan(
    folder: Path, bot: Bot, user_id: int, filename: str
) -> Tuple[bool, str]:
    if get_setting("ai_scan_enabled") == "0":
        return True, "AI Scan disabled"

    code_sample = collect_code_sample(folder)
    if not code_sample.strip():
        return True, "OK"

    s_ok, s_reason = static_security_check(code_sample)
    if not s_ok:
        await send_log_to_group(
            bot,
            f"🚨 <b>Security Blocked (Static)</b>\n"
            f"• User ID: <code>{user_id}</code>\n"
            f"• File: <code>{html.escape(filename)}</code>\n"
            f"• Reason: {html.escape(s_reason)}",
        )
        return False, s_reason

    api_key = (get_setting("gemini_api_key") or DEFAULT_GEMINI_API_KEY).strip()
    if not api_key:
        return True, "No Gemini API key"

    prompt = (
        "You are a strict cybersecurity code auditor for a Telegram Bot Hosting server.\n"
        "Analyze the following uploaded bot code and decide if it is SAFE to run.\n\n"
        "BLOCK (safe=false) ONLY if the code contains:\n"
        "1. DDoS / DoS / HTTP/TCP/UDP/Socket flooding or stress-testing attacks.\n"
        "2. Nested Bot Hosting / Process Spawning panels (e.g. spawning arbitrary user bots via subprocess/os.system/child_process/pm2).\n"
        "3. Server sabotage, malware, crypto miners, fork bombs, reverse shells, or stealing files/databases outside its own directory.\n\n"
        "ALLOW (safe=true) normal Telegram bots (aiogram, telebot, python-telegram-bot, telegraf, node-telegram-bot-api, sqlite3, aiohttp, requests, etc.).\n\n"
        'Respond strictly in JSON: {"safe": true/false, "category": "safe|ddos|nested_hosting|malware", "reason": "short explanation"}\n\n'
        f"CODE TO AUDIT:\n{code_sample}"
    )

    result, api_err, _ = await call_gemini_json(prompt, api_key)
    if api_err:
        logger.warning("Gemini API warning: %s", api_err)
        for adm_id in get_all_admin_ids():
            try:
                await bot.send_message(
                    adm_id,
                    f"⚠️ <b>Gemini AI API Warning:</b>\n<code>{html.escape(api_err)}</code>",
                )
            except Exception:
                pass
        return True, "AI check skipped"

    is_safe = bool((result or {}).get("safe", True))
    category = str((result or {}).get("category", "safe"))
    reason = str((result or {}).get("reason", "No issues found"))

    if not is_safe:
        alert = (
            f"🛡 <b>AI Security Blocked!</b>\n"
            f"• User ID: <code>{user_id}</code>\n"
            f"• File: <code>{html.escape(filename)}</code>\n"
            f"• Reason: [{html.escape(category)}] {html.escape(reason)}"
        )
        await send_log_to_group(bot, alert)
        for adm_id in get_all_admin_ids():
            try:
                await bot.send_message(adm_id, alert)
            except Exception:
                pass
        return False, f"[{category}] {reason}"

    return True, reason


# ==========================================
# FSM STATES
# ==========================================
class UserStates(StatesGroup):
    waiting_bot_file = State()
    waiting_self_days = State()
    waiting_deposit_amount = State()
    waiting_new_token = State()
    waiting_new_admin_id = State()
    waiting_new_code_file = State()
    waiting_install_library = State()
    waiting_restore_zip = State()
    waiting_env_vars = State()
    waiting_coat_discount_file = State()
    waiting_coat_token = State()
    waiting_coat_admin_id = State()


class AdminStates(StatesGroup):
    waiting_broadcast = State()
    waiting_deposit_user = State()
    waiting_withdraw_user = State()
    waiting_pkg_new_price = State()
    waiting_pkg_add = State()
    waiting_free_hours = State()
    waiting_add_admin = State()
    waiting_del_admin = State()
    waiting_btn_emoji = State()
    waiting_log_chat = State()
    waiting_gemini_key = State()
    waiting_howto_content = State()
    waiting_cd_limit = State()
    waiting_cd_fee = State()
    waiting_cd_time = State()
    waiting_coat_price = State()
    waiting_coat_pct = State()


# ==========================================
# PROCESS & CODE MANAGEMENT HELPERS
# ==========================================
async def fetch_bot_info(token: str) -> Tuple[str, str]:
    url = f"https://api.telegram.org/bot{token}/getMe"
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=8)) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    if data.get("ok"):
                        res = data["result"]
                        name = res.get("first_name", "Hosted Bot")
                        uname = f"@{res['username']}" if res.get("username") else "NoUsername"
                        return name, uname
    except Exception as exc:
        logger.warning("getMe failed for token: %s", exc)
    return "Hosted Bot", "Unknown"


def scan_folder_for_token_and_admin(
    folder: Path, default_admin_id: int
) -> Tuple[Optional[str], int, Optional[str], str]:
    found_token: Optional[str] = None
    found_admin: int = default_admin_id
    candidates_py: List[Path] = []
    candidates_js: List[Path] = []

    text_exts = {".py", ".js", ".ts", ".env", ".json", ".txt", ".yaml", ".yml", ".ini", ".cfg"}
    for root, _, files in os.walk(folder):
        for fname in files:
            fpath = Path(root) / fname
            if fpath.suffix.lower() == ".py":
                candidates_py.append(fpath)
            elif fpath.suffix.lower() == ".js":
                candidates_js.append(fpath)

            if fpath.suffix.lower() in text_exts or fname.startswith(".env"):
                try:
                    content = fpath.read_text(encoding="utf-8", errors="ignore")
                except Exception:
                    continue
                if not found_token:
                    m_tok = TOKEN_REGEX.search(content)
                    if m_tok:
                        found_token = m_tok.group(1)
                m_adm = ADMIN_ID_REGEX.search(content)
                if m_adm:
                    try:
                        found_admin = int(m_adm.group(1))
                    except ValueError:
                        pass

    priority_py = ["main.py", "bot.py", "app.py", "run.py", "index.py", "vbendev.py"]
    priority_js = ["index.js", "bot.js", "main.js", "app.js", "vbendev.js"]

    entry_file = ""
    file_type = "py"

    if candidates_py:
        file_type = "py"
        chosen = None
        for pname in priority_py:
            for c in candidates_py:
                if c.name.lower() == pname:
                    chosen = c
                    break
            if chosen:
                break
        if not chosen:
            chosen = candidates_py[0]
        entry_file = str(chosen.relative_to(folder))
    elif candidates_js:
        file_type = "js"
        chosen = None
        for jname in priority_js:
            for c in candidates_js:
                if c.name.lower() == jname:
                    chosen = c
                    break
            if chosen:
                break
        if not chosen:
            chosen = candidates_js[0]
        entry_file = str(chosen.relative_to(folder))

    return found_token, found_admin, entry_file, file_type


def load_env_file(folder: Path) -> Dict[str, str]:
    env_vars = os.environ.copy()
    env_path = folder / ".env"
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env_vars[k.strip()] = v.strip().strip('"').strip("'")
    return env_vars


def is_process_running(hosting_id: int) -> bool:
    proc = RUNNING_PROCESSES.get(hosting_id)
    if proc is None:
        return False
    if proc.poll() is None:
        return True
    RUNNING_PROCESSES.pop(hosting_id, None)
    return False


def stop_bot_process(hosting_id: int, new_status: str = "stopped") -> None:
    proc = RUNNING_PROCESSES.pop(hosting_id, None)
    if proc is not None and proc.poll() is None:
        try:
            if os.name != "nt":
                os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
            else:
                proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                if os.name != "nt":
                    os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                else:
                    proc.kill()
        except Exception as exc:
            logger.error("Error stopping process %s: %s", hosting_id, exc)

    with get_db() as conn:
        conn.execute(
            "UPDATE hostings SET status = ?, pid = NULL WHERE id = ?",
            (new_status, hosting_id),
        )
        conn.commit()


def start_bot_process(hosting_id: int) -> Tuple[bool, str]:
    with get_db() as conn:
        row = conn.execute("SELECT * FROM hostings WHERE id = ?", (hosting_id,)).fetchone()
    if not row:
        return False, "Hosting not found."

    expires_at = datetime.strptime(row["expires_at"], "%Y-%m-%d %H:%M:%S")
    if datetime.now() >= expires_at:
        stop_bot_process(hosting_id, new_status="expired")
        return False, "Hosting package has expired."

    if is_process_running(hosting_id):
        return True, "Bot is already running."

    folder = Path(row["folder_path"])
    entry_file = row["entry_file"]
    entry_path = folder / entry_file
    if not entry_path.exists():
        return False, f"Entry file not found: {entry_file}"

    log_path = folder / "bot.log"
    cmd = (
        [sys.executable, "-u", entry_file]
        if row["file_type"] == "py"
        else ["node", entry_file]
    )

    try:
        log_fp = open(log_path, "a", encoding="utf-8")
        log_fp.write(f"\n--- [{datetime.now():%Y-%m-%d %H:%M:%S}] Starting {entry_file} ---\n")
        log_fp.flush()

        popen_kwargs: Dict[str, Any] = {
            "cwd": str(folder),
            "stdout": log_fp,
            "stderr": subprocess.STDOUT,
            "env": load_env_file(folder),
        }
        if os.name != "nt":
            popen_kwargs["preexec_fn"] = os.setsid

        proc = subprocess.Popen(cmd, **popen_kwargs)
        RUNNING_PROCESSES[hosting_id] = proc

        with get_db() as conn:
            conn.execute(
                "UPDATE hostings SET status = 'running', pid = ? WHERE id = ?",
                (proc.pid, hosting_id),
            )
            conn.commit()
        return True, f"Started successfully (PID: {proc.pid})"
    except FileNotFoundError:
        return False, "Runtime not found (Python/Node.js)."
    except Exception as exc:
        return False, f"Failed to start: {exc}"


def replace_in_folder(folder: Path, old_val: str, new_val: str) -> int:
    changed = 0
    text_exts = {".py", ".js", ".ts", ".env", ".json", ".txt", ".yaml", ".yml", ".ini", ".cfg"}
    for root, _, files in os.walk(folder):
        for fname in files:
            fpath = Path(root) / fname
            if fpath.suffix.lower() in text_exts or fname.startswith(".env"):
                try:
                    content = fpath.read_text(encoding="utf-8", errors="ignore")
                    if old_val in content:
                        fpath.write_text(content.replace(old_val, new_val), encoding="utf-8")
                        changed += 1
                except Exception:
                    pass
    return changed


def read_tail_log(folder: Path, lines: int = 35) -> str:
    log_path = folder / "bot.log"
    if not log_path.exists():
        return "No log output yet."
    try:
        all_lines = log_path.read_text(encoding="utf-8", errors="ignore").splitlines()
        tail = "\n".join(all_lines[-lines:])
        return tail[-3500:] if len(tail) > 3500 else (tail or "Log file is empty.")
    except Exception as exc:
        return f"Unable to read log: {exc}"


def create_folder_zip(folder: Path, out_zip: Path, include_env: bool = True) -> None:
    with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        for root, dirs, files in os.walk(folder):
            dirs[:] = [d for d in dirs if d not in {"node_modules", "__pycache__", ".git"}]
            for fname in files:
                if not include_env and (fname == ".env" or fname.startswith(".env.")):
                    continue
                fpath = Path(root) / fname
                zf.write(fpath, arcname=str(fpath.relative_to(folder)))


def get_hosting_for_actor(hid: int, actor_id: int) -> Optional[sqlite3.Row]:
    with get_db() as conn:
        if is_admin(actor_id):
            return conn.execute("SELECT * FROM hostings WHERE id = ?", (hid,)).fetchone()
        return conn.execute(
            "SELECT * FROM hostings WHERE id = ? AND user_id = ?", (hid, actor_id)
        ).fetchone()


# ==========================================
# KEYBOARDS
# ==========================================
def main_reply_kb(user_id: int) -> ReplyKeyboardMarkup:
    rows = [
        [make_reply_btn("My Hosting", "my_hosting"), make_reply_btn("Add Hosting Bot", "add_hosting")],
        [make_reply_btn("Hosting History", "hosting_history"), make_reply_btn("Package Premium Hosting", "package_premium")],
        [make_reply_btn("Deposit / Topup", "deposit_menu"), make_reply_btn("Admin", "admin_contact")],
    ]
    rows.append([make_reply_btn("Coat Shop", "coat_shop")])
    bottom_row = []
    if get_setting("howto_chat_id") and get_setting("howto_message_id"):
        bottom_row.append(make_reply_btn("How to buy", "how_to_buy"))
    bottom_row.append(make_reply_btn("Setting", "user_setting"))
    rows.append(bottom_row)

    if is_admin(user_id):
        rows.append([make_reply_btn("Admin Panel", "admin_panel")])
    return ReplyKeyboardMarkup(
        keyboard=rows,
        resize_keyboard=True,
        input_field_placeholder="សូមជ្រើសរើស Menu",
    )


def deposit_reply_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[make_reply_btn("Back Menu", "back_menu")]],
        resize_keyboard=True,
        input_field_placeholder="សូមជ្រើសរើស Menu",
    )


def main_menu_kb(user_id: int) -> InlineKeyboardMarkup:
    rows = [
        [
            make_btn("My Hosting", callback_data="my_hosting", btn_key="my_hosting"),
            make_btn("Add Hosting Bot", callback_data="add_hosting", btn_key="add_hosting"),
        ],
        [
            make_btn("Hosting history", callback_data="hosting_history", btn_key="hosting_history"),
            make_btn("Package Premium", callback_data="package_premium", btn_key="package_premium"),
        ],
        [
            make_btn("Deposit / Top Up", callback_data="deposit_menu", btn_key="deposit_menu"),
            make_btn(
                "Admin",
                url=f"https://t.me/{ADMIN_CONTACT.lstrip('@')}",
                btn_key="admin_contact",
            ),
        ],
    ]
    if is_admin(user_id):
        rows.append([make_btn("Admin Panel", callback_data="admin_panel", btn_key="admin_panel")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def bot_type_select_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                make_btn("Telegram Bot", callback_data="choose_bot_type:telegram", btn_key="type_telegram"),
                make_btn("Discord Bot", callback_data="choose_bot_type:discord", btn_key="type_discord"),
            ],
            [make_btn("Back Menu", callback_data="back_menu", btn_key="back_menu")],
        ]
    )


def build_bot_type_intro_text() -> str:
    return (
        f"{pe('buy_title', '🛒')} <b>ទិញ Hosting</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"{pe('tg_bot', '🤖')} <b>Telegram Bot</b> — Python (.py)\n"
        f"{pe('dc_bot', '🎮')} <b>Discord Bot</b> — Python (.py) ដោយប្រើ discord.py\n\n"
        f"ដំណើរការ 24/7 • ទទួលតែ Bot ដែលដំណើរការដោយ .py ប៉ុណ្ណោះ\n"
        f"{pe('choose_type', '👇')} <b>ជ្រើសរើសប្រភេទ៖</b>"
    )


def build_plans_text(bot_type: str) -> str:
    include_free = get_setting("free_bonus_enabled") != "0"
    type_emoji = pe("tg_bot", "🤖") if bot_type == "telegram" else pe("dc_bot", "🎮")
    type_name = "Telegram Bot" if bot_type == "telegram" else "Discord Bot"
    lines = [
        f"{pe('plan_hdr', '📋')} <b>ជ្រើសរើស Plan —</b> {type_emoji} <b>{type_name}</b>",
        "━━━━━━━━━━━━━━━━━━",
        "",
    ]
    for idx, p in enumerate(get_packages(include_free=include_free, bot_type=bot_type), start=1):
        price_str = "FREE" if float(p["price"]) <= 0 else f"${float(p['price']):.2f}/ខែ"
        cpu = p["cpu"] if "cpu" in p.keys() and p["cpu"] else "30%"
        ram = p["ram"] if "ram" in p.keys() and p["ram"] else "128MB"
        disk = p["disk"] if "disk" in p.keys() and p["disk"] else "512MB"
        plan_em = f'<tg-emoji emoji-id="{p["emoji_id"]}">🔹</tg-emoji>' if ("emoji_id" in p.keys() and p["emoji_id"]) else f"{idx}️⃣"
        lines.append(f"{plan_em} <b>{html.escape(p['name'])} — {price_str}</b>")
        lines.append(f"- {pe('spec_dot', '⚡')} CPU: <b>{html.escape(cpu)}</b>")
        lines.append(f"- {pe('spec_dot', '⚡')} RAM: <b>{html.escape(ram)}</b>")
        lines.append(f"- {pe('spec_dot', '⚡')} Disk: <b>{html.escape(disk)}</b>")
        lines.append("")
    lines.append("━━━━━━━━━━━━━━━━━━")
    lines.append(f"{pe('plan_hdr', '👇')} សូមចុចជ្រើសរើសគម្រោងខាងក្រោម៖")
    return "\n".join(lines)


def packages_kb(back_cb: str = "package_premium", bot_type: str = "telegram") -> InlineKeyboardMarkup:
    include_free = get_setting("free_bonus_enabled") != "0"
    rows = []
    for p in get_packages(include_free=include_free, bot_type=bot_type):
        price_str = "FREE" if float(p["price"]) <= 0 else f"${float(p['price']):.2f}"
        rows.append(
            [
                make_btn(
                    f"{p['name']} ({price_str})",
                    callback_data=f"buy_pkg:{p['pkg_key']}:{bot_type}",
                    btn_key=f"pkg_{p['pkg_key']}",
                )
            ]
        )
    rows.append([make_btn("Self-assessment", callback_data=f"pkg_self_custom:{bot_type}", btn_key="pkg_self_custom")])
    rows.append([make_btn("Back", callback_data=back_cb, btn_key="back")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def back_menu_kb(
    cb: str = "back_menu", label: str = "Back Menu", btn_key: str = "back_menu"
) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[make_btn(label, callback_data=cb, btn_key=btn_key)]]
    )


def hosting_control_kb(hosting_id: int, back_cb: str = "my_hosting") -> InlineKeyboardMarkup:
    with get_db() as conn:
        hrow = conn.execute("SELECT is_coat_shop FROM hostings WHERE id = ?", (hosting_id,)).fetchone()
    is_coat = bool(hrow and "is_coat_shop" in hrow.keys() and hrow["is_coat_shop"])
    if is_coat:
        return InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    make_btn("Start", callback_data=f"bot_start:{hosting_id}", btn_key="bot_start"),
                    make_btn("Restart", callback_data=f"bot_restart:{hosting_id}", btn_key="bot_restart"),
                    make_btn("Stop", callback_data=f"bot_stop:{hosting_id}", btn_key="bot_stop"),
                ],
                [
                    make_btn("Log", callback_data=f"bot_log:{hosting_id}", btn_key="bot_log"),
                    make_btn("Renew Bot process", callback_data=f"bot_renew:{hosting_id}", btn_key="bot_renew"),
                ],
                [
                    make_btn("Delete Project", callback_data=f"bot_del_ask:{hosting_id}", btn_key="bot_delete"),
                ],
                [make_btn("Back", callback_data=back_cb, btn_key="back")],
            ]
        )
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                make_btn("Start", callback_data=f"bot_start:{hosting_id}", btn_key="bot_start"),
                make_btn("Restart", callback_data=f"bot_restart:{hosting_id}", btn_key="bot_restart"),
                make_btn("Stop", callback_data=f"bot_stop:{hosting_id}", btn_key="bot_stop"),
            ],
            [
                make_btn("Log", callback_data=f"bot_log:{hosting_id}", btn_key="bot_log"),
                make_btn("Manager Bot", callback_data=f"bot_mgr:{hosting_id}", btn_key="bot_mgr"),
            ],
            [
                make_btn("Backup ទិន្នន័យ", callback_data=f"bot_bk_data:{hosting_id}", btn_key="bot_backup_data"),
                make_btn("Backup + env", callback_data=f"bot_bk_env:{hosting_id}", btn_key="bot_backup_env"),
            ],
            [
                make_btn("Restore ទិន្នន័យ", callback_data=f"bot_rs_data:{hosting_id}", btn_key="bot_restore_data"),
                make_btn("Restore + env", callback_data=f"bot_rs_env:{hosting_id}", btn_key="bot_restore_env"),
            ],
            [
                make_btn("Change Environment Variable", callback_data=f"bot_env:{hosting_id}", btn_key="bot_change_env"),
            ],
            [
                make_btn("Ai Fix Error install library", callback_data=f"bot_ai_fix:{hosting_id}", btn_key="bot_ai_fix"),
            ],
            [
                make_btn("Renew Bot process", callback_data=f"bot_renew:{hosting_id}", btn_key="bot_renew"),
                make_btn("Delete Project", callback_data=f"bot_del_ask:{hosting_id}", btn_key="bot_delete"),
            ],
            [make_btn("Back", callback_data=back_cb, btn_key="back")],
        ]
    )


def manager_bot_kb(hosting_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                make_btn("Change Token", callback_data=f"mgr_token:{hosting_id}", btn_key="mgr_token"),
                make_btn("Change ID Admin", callback_data=f"mgr_admin:{hosting_id}", btn_key="mgr_admin"),
            ],
            [
                make_btn("Change File Code", callback_data=f"mgr_code:{hosting_id}", btn_key="mgr_code"),
                make_btn("Install Library", callback_data=f"mgr_lib:{hosting_id}", btn_key="mgr_lib"),
            ],
            [make_btn("Back", callback_data=f"view_bot:{hosting_id}", btn_key="back")],
        ]
    )


def admin_panel_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                make_btn("Broadcast", callback_data="adm_broadcast", btn_key="adm_broadcast"),
                make_btn("Statistics", callback_data="adm_stats", btn_key="adm_stats"),
            ],
            [
                make_btn("Deposit User Money", callback_data="adm_deposit", btn_key="adm_deposit"),
                make_btn("Withdraw User Money", callback_data="adm_withdraw", btn_key="adm_withdraw"),
            ],
            [
                make_btn("View All Hosting", callback_data="adm_all_hosting", btn_key="adm_all_hosting"),
                make_btn("Edit Package Hosting", callback_data="adm_edit_pkg", btn_key="adm_edit_pkg"),
            ],
            [
                make_btn("Manager Admin", callback_data="adm_mgr_admin", btn_key="adm_mgr_admin"),
                make_btn("Premium Emoji", callback_data="adm_emoji", btn_key="adm_emoji"),
            ],
            [
                make_btn("Client Server", callback_data="adm_client_server", btn_key="adm_client_server"),
                make_btn("Group / Channel", callback_data="adm_log_chat", btn_key="adm_log_chat"),
            ],
            [
                make_btn("Style Color", callback_data="adm_style_color", btn_key="adm_style_color"),
                make_btn("AI Security", callback_data="adm_ai_security", btn_key="adm_ai_security"),
            ],
            [
                make_btn("Set How To buy", callback_data="adm_set_howto", btn_key="adm_set_howto"),
                make_btn("Del how to buy", callback_data="adm_del_howto", btn_key="adm_del_howto"),
            ],
            [
                make_btn("Shop Coat Discount", callback_data="adm_coat_discount", btn_key="adm_coat_discount"),
            ],
            [make_btn("Back Menu", callback_data="back_menu", btn_key="back_menu")],
        ]
    )


# ==========================================
# TEXT BUILDERS
# ==========================================
def build_start_text(user_row: sqlite3.Row) -> str:
    full_name = html.escape(user_row["full_name"] or "User")
    username = html.escape(user_row["username"] or "NoUsername")
    uid = user_row["user_id"]
    bal = float(user_row["balance"] or 0.0)
    return (
        f"{pe('hello', '👋')} <b>Hello {full_name} !</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"- {pe('username', '👤')} <b>Username៖</b> @{username}\n"
        f"• {pe('userid', '🆔')} <b>User ID៖</b> <code>{uid}</code>\n"
        f"- {pe('balance', '💰')} <b>Current Balance៖</b> <b>${bal:.2f}</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━"
    )


def build_bot_detail_text(row: sqlite3.Row) -> str:
    hid = row["id"]
    running = is_process_running(hid)
    if row["status"] == "expired":
        status_label = "⌛ Expired"
    elif running:
        status_label = f"🟢 Running (PID: {row['pid']})"
    else:
        status_label = "🔴 Stopped"

    bot_name = html.escape(row["bot_name"] or "Hosted Bot")
    bot_uname = html.escape(row["bot_username"] or "Unknown")
    return (
        f"🤖 <b>{bot_name}</b> ({bot_uname})\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Status៖</b> {status_label}\n"
        f"• <b>Package៖</b> {html.escape(row['package_name'])}\n"
        f"• <b>Owner ID Admin Bot៖</b> <code>{row['owner_admin_id']}</code>\n"
        f"• <b>Entry File៖</b> <code>{html.escape(row['entry_file'])}</code>\n"
        f"• <b>Expiry date៖</b> <code>{row['expires_at']}</code>\n"
        f"━━━━━━━━━━━━━━━━━━━━"
    )


# ==========================================
# ROUTER & HANDLERS
# ==========================================
router = Router()


@router.message(Command("start", "menu"))
async def cmd_start(message: Message, state: FSMContext, bot: Bot) -> None:
    await state.clear()
    u = message.from_user
    if not u:
        return
    user_row, is_new = ensure_user(u.id, u.username, u.full_name)
    await message.answer(
        build_start_text(user_row),
        reply_markup=main_reply_kb(u.id),
    )
    if is_new:
        uname = f"@{u.username}" if u.username else "NoUsername"
        await send_log_to_group(
            bot,
            f"🆕 <b>New User Registered!</b>\n"
            f"• Name: {html.escape(u.full_name)}\n"
            f"• Username: {uname}\n"
            f"• ID: <code>{u.id}</code>",
        )


@router.callback_query(F.data == "back_menu")
async def cb_back_menu(call: CallbackQuery, state: FSMContext) -> None:
    await safe_answer(call)
    await state.clear()
    u = call.from_user
    user_row, _ = ensure_user(u.id, u.username, u.full_name)
    try:
        await call.message.delete()
    except Exception:
        pass
    await call.message.answer(build_start_text(user_row), reply_markup=main_reply_kb(u.id))


# ---------- REPLY KEYBOARD HANDLERS ----------
@router.message(F.text == "Back Menu")
async def rkb_back_menu(message: Message, state: FSMContext) -> None:
    await state.clear()
    u = message.from_user
    user_row, _ = ensure_user(u.id, u.username, u.full_name)
    await message.answer(build_start_text(user_row), reply_markup=main_reply_kb(u.id))


@router.message(F.text == "My Hosting")
async def rkb_my_hosting(message: Message, state: FSMContext) -> None:
    await state.clear()
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM hostings WHERE user_id = ? ORDER BY id DESC",
            (message.from_user.id,),
        ).fetchall()

    buttons = []
    for r in rows:
        running = is_process_running(r["id"])
        icon = "⌛" if r["status"] == "expired" else ("🟢" if running else "🔴")
        label = f"{icon} {r['bot_name']} ({r['bot_username']})"
        buttons.append([make_btn(label, callback_data=f"view_bot:{r['id']}")])

    buttons.append([make_btn("Back", callback_data="back_menu", btn_key="back")])
    text = (
        "📁 <b>My Hosting Select Bot</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "- សូមជ្រើសរើស Bot ខាងក្រោមដែលបងចង់គ្រុបគ្រង Hosting"
    )
    if not rows:
        text += "\n\n<i>មិនទាន់មាន Bot ដែលបាន Host នៅឡើយទេ។</i>"
    await message.answer(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))


@router.message(F.text.in_({"Add Hosting Bot", "Package Premium Hosting"}))
async def rkb_packages(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(build_bot_type_intro_text(), reply_markup=bot_type_select_kb())


@router.message(F.text == "Hosting History")
async def rkb_history(message: Message, state: FSMContext) -> None:
    await state.clear()
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM hostings WHERE user_id = ? ORDER BY id DESC LIMIT 15",
            (message.from_user.id,),
        ).fetchall()

    if not rows:
        txt = f"{pe('history', '📜')} <b>Hosting history</b>\n━━━━━━━━━━━━━━━━━━━━\nមិនទាន់មានប្រវត្តិ Hosting នៅឡើយទេ。"
    else:
        lines = [f"{pe('history', '📜')} <b>Hosting history</b>", "━━━━━━━━━━━━━━━━━━━━"]
        for r in rows:
            lines.append(
                f"• <b>{html.escape(r['bot_name'])}</b> ({html.escape(r['package_name'])}) — "
                f"<code>${r['price']:.2f}</code> | {r['status']} | Exp: <code>{r['expires_at']}</code>"
            )
        txt = "\n".join(lines)
    await message.answer(txt, reply_markup=back_menu_kb("back_menu", "Back Menu"))


@router.message(F.text == "Deposit / Topup")
async def rkb_deposit(message: Message, state: FSMContext) -> None:
    await state.set_state(UserStates.waiting_deposit_amount)
    await message.answer(
        f"{pe('topup_money', '💳')} <b>Top Up / Deposit</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"{pe('topup_money', '💵')} សូមបងវាយចំនួនដែលចង់ដាក់មកខ្ញុំនឹងបង្កើតQRអោយផេរ៖\n"
        f"{pe('topup_ex', '💡')} ឧទាហណ៍ . <code>0.50</code> , <code>1</code> , <code>5</code>",
        reply_markup=deposit_reply_kb(),
    )


@router.message(F.text == "Admin")
async def rkb_admin_contact(message: Message) -> None:
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                make_btn(
                    "Admin",
                    url=f"https://t.me/{ADMIN_CONTACT.lstrip('@')}",
                    btn_key="admin_contact",
                )
            ]
        ]
    )
    await message.answer(f"👨‍💻 សូមទាក់ទង Admin៖ {ADMIN_CONTACT}", reply_markup=kb)


def build_settings_text_and_kb(user_row: sqlite3.Row) -> Tuple[str, InlineKeyboardMarkup]:
    uid = user_row["user_id"]
    raw_dt = user_row["created_at"] or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        dt_obj = datetime.strptime(raw_dt, "%Y-%m-%d %H:%M:%S")
        dt_str = dt_obj.strftime("%d / %m / %Y  %H:%M:%S")
    except Exception:
        dt_str = raw_dt

    bal = float(user_row["balance"] or 0.0)
    total_dep = float(user_row["total_deposited"] or 0.0) if "total_deposited" in user_row.keys() else 0.0
    total_spent = float(user_row["total_spent"] or 0.0) if "total_spent" in user_row.keys() else 0.0
    file_changes = int(user_row["file_changes_count"] or 0) if "file_changes_count" in user_row.keys() else 0
    raw_notif = user_row["notifications_enabled"] if "notifications_enabled" in user_row.keys() else 1
    notif_on = 1 if raw_notif is None else int(raw_notif)

    with get_db() as conn:
        rows = conn.execute("SELECT id, status FROM hostings WHERE user_id = ?", (uid,)).fetchall()
    total_hosts = len(rows)
    running_cnt = sum(1 for r in rows if is_process_running(r["id"]))
    stopped_cnt = max(0, total_hosts - running_cnt)

    text = (
        f"╭━━━━━━━━━━━━━━━━━━━━━━╮\n"
        f"      {pe('set_title', '⚙️')} <b>ការកំណត់ប្រព័ន្ធ</b>\n"
        f"          <b>SETTINGS</b>\n"
        f"╰━━━━━━━━━━━━━━━━━━━━━━╯\n\n"
        f"{pe('set_date', '📅')} <b>ថ្ងៃប្រើ Bot៖</b>\n"
        f"└ <code>{dt_str}</code>\n\n"
        f"{pe('set_bal', '💰')} <b>ប្រាក់នៅសល់៖</b> <b>${bal:.2f}</b>\n"
        f"{pe('set_dep', '💳')} <b>ដាក់ប្រាក់សរុប៖</b> <b>${total_dep:.2f}</b>\n"
        f"{pe('set_spent', '💸')} <b>ចំណាយសរុប៖</b> <b>${total_spent:.2f}</b>\n\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"{pe('set_hosts', '🖥')} <b>ជួល Host សរុប៖</b> <b>{total_hosts}</b>\n"
        f"{pe('set_files', '📂')} <b>ប្ដូរ File សរុប៖</b> <b>{file_changes}</b>\n"
        f"{pe('set_run', '🟢')} <b>កំពុងដំណើរការ៖</b> <b>{running_cnt}</b>\n"
        f"{pe('set_stop', '🔴')} <b>ផ្អាកដំណើរការ៖</b> <b>{stopped_cnt}</b>\n\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"1. {pe('set_choose', '👇')} សូមជ្រើសរើសមុខងារខាងក្រោម៖"
    )
    notif_btn = (
        make_btn("Turn off notifications", callback_data="notif_toggle:0", btn_key="notif_off")
        if notif_on
        else make_btn("Turn on notifications", callback_data="notif_toggle:1", btn_key="notif_on")
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [notif_btn],
            [make_btn("Close Menu", callback_data="close_menu", btn_key="close_menu")],
        ]
    )
    return text, kb


@router.message(F.text == "Setting")
async def rkb_setting(message: Message, state: FSMContext) -> None:
    await state.clear()
    u = message.from_user
    user_row, _ = ensure_user(u.id, u.username, u.full_name)
    text, kb = build_settings_text_and_kb(user_row)
    await message.answer(text, reply_markup=kb)


@router.callback_query(F.data.startswith("notif_toggle:"))
async def cb_notif_toggle(call: CallbackQuery) -> None:
    val = int(call.data.split(":", 1)[1])
    with get_db() as conn:
        conn.execute(
            "UPDATE users SET notifications_enabled = ? WHERE user_id = ?",
            (val, call.from_user.id),
        )
        conn.commit()
    await safe_answer(call, "🔕 បិទការជូនដំណឹង!" if val == 0 else "🔔 បើកការជូនដំណឹង!")
    user_row = get_user(call.from_user.id)
    if user_row:
        text, kb = build_settings_text_and_kb(user_row)
        await safe_edit_text(call, text, kb)


@router.callback_query(F.data == "close_menu")
async def cb_close_menu(call: CallbackQuery) -> None:
    await safe_answer(call)
    try:
        await call.message.delete()
    except Exception:
        pass
    await call.message.answer("🏠")


@router.message(F.text == "How to buy")
async def rkb_how_to_buy(message: Message, bot: Bot) -> None:
    c_id = get_setting("howto_chat_id")
    m_id = get_setting("howto_message_id")
    if not c_id or not m_id:
        await message.answer("⚠️ មិនទាន់មានការណែនាំ How to buy នៅឡើយទេ។")
        return
    try:
        await bot.copy_message(
            chat_id=message.chat.id,
            from_chat_id=int(c_id),
            message_id=int(m_id),
        )
    except Exception as exc:
        await message.answer(f"⚠️ មិនអាចបង្ហាញមេរៀនបានទេ: {html.escape(str(exc))}")


@router.callback_query(F.data == "adm_set_howto")
async def cb_adm_set_howto(call: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(call.from_user.id):
        return
    await safe_answer(call)
    await state.set_state(AdminStates.waiting_howto_content)
    await safe_edit_text(
        call,
        "📘 <b>Set How To buy</b>\n"
        "សូមផ្ញើ <b>Video / Photo / Text / File / Voice</b> ដែលអ្នកចង់បង្ហាញពេល User ចុច How to buy៖",
        back_menu_kb("admin_panel", "Back", "back"),
    )


@router.message(AdminStates.waiting_howto_content)
async def handle_adm_set_howto(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    set_setting("howto_chat_id", str(message.chat.id))
    set_setting("howto_message_id", str(message.message_id))
    await state.clear()
    await message.answer(
        "✅ បានរក្សាទុក How to buy រួចរាល់! បូតុង <b>How to buy</b> នឹងបង្ហាញលើ Reply Keyboard របស់ User។",
        reply_markup=main_reply_kb(message.from_user.id),
    )


@router.callback_query(F.data == "adm_del_howto")
async def cb_adm_del_howto(call: CallbackQuery) -> None:
    if not is_admin(call.from_user.id):
        return
    set_setting("howto_chat_id", "")
    set_setting("howto_message_id", "")
    await safe_answer(call, "🗑 បានលុប How to buy ចេញហើយ!", show_alert=True)


@router.message(F.text == "Admin Panel")
async def rkb_admin_panel(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    await state.clear()
    await message.answer(
        "👑 <b>Admin Control Panel</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "សូមជ្រើសរើសមុខងារ Admin ខាងក្រោម៖",
        reply_markup=admin_panel_kb(),
    )


# ---------- PACKAGE PREMIUM, ADD HOSTING & SELF-ASSESSMENT ----------
@router.callback_query(F.data.in_({"package_premium", "add_hosting"}))
async def cb_show_packages(call: CallbackQuery, state: FSMContext) -> None:
    await safe_answer(call)
    await state.clear()
    await safe_edit_text(call, build_bot_type_intro_text(), bot_type_select_kb())


@router.callback_query(F.data.startswith("choose_bot_type:"))
async def cb_choose_bot_type(call: CallbackQuery, state: FSMContext) -> None:
    bot_type = call.data.split(":", 1)[1]
    await safe_answer(call)
    await state.clear()
    await safe_edit_text(
        call,
        build_plans_text(bot_type),
        packages_kb(back_cb="package_premium", bot_type=bot_type),
    )


@router.callback_query(F.data.startswith("pkg_self_custom"))
async def cb_pkg_self_custom(call: CallbackQuery, state: FSMContext) -> None:
    await safe_answer(call)
    await state.set_state(UserStates.waiting_self_days)
    await safe_edit_text(
        call,
        f"🧮 <b>Self-assessment (កំណត់ថ្ងៃជួលដោយខ្លួនឯង)</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"• តម្លៃក្នុង ១ ថ្ងៃ៖ <b>${DAILY_RATE_USD:.2f}</b> ឬ ⭐ <b>{DAILY_RATE_STARS} Stars</b>\n\n"
        f"សូមវាយ <b>ចំនួនថ្ងៃ</b> ដែលអ្នកចង់ជួល Hosting (ពី <code>1</code> ដល់ <code>365</code> ថ្ងៃ)៖",
        back_menu_kb("package_premium", "Back", "back"),
    )


@router.message(UserStates.waiting_self_days)
async def handle_self_days(message: Message, state: FSMContext) -> None:
    txt = (message.text or "").strip()
    if not txt.isdigit() or not (1 <= int(txt) <= 365):
        await message.answer("❌ សូមបញ្ចូលចំនួនថ្ងៃជាលេខពី <code>1</code> ដល់ <code>365</code>។")
        return

    days = int(txt)
    hours = days * 24
    price = round(days * DAILY_RATE_USD, 2)
    stars = days * DAILY_RATE_STARS
    pkg_name = f"Custom {days} Days"

    user_row, _ = ensure_user(
        message.from_user.id, message.from_user.username, message.from_user.full_name
    )
    balance = float(user_row["balance"])

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [make_btn(f"Pay With ABA • ${price:.2f}", callback_data=f"pay_aba_custom:{days}", btn_key="pay_with_aba")],
            [make_btn(f"Pay Balance • ${balance:.2f}", callback_data=f"pay_bal_custom:{days}", btn_key="pay_with_balance")],
            [make_btn(f"Pay Star ({stars} ⭐)", callback_data=f"pay_star_custom:{days}")],
            [make_btn("Back Menu", callback_data="back_menu", btn_key="back_menu")],
        ]
    )
    await state.clear()
    await message.answer(
        f"💳 <b>ជ្រើសរើសវិធីទូទាត់</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Package៖</b> {pkg_name}\n"
        f"• <b>Price៖</b> <b>${price:.2f}</b> ឬ ⭐ <b>{stars} Stars</b>\n"
        f"• <b>Current Balance៖</b> <b>${balance:.2f}</b>",
        reply_markup=kb,
    )


@router.callback_query(F.data.startswith("buy_pkg:"))
async def cb_buy_pkg(call: CallbackQuery, state: FSMContext) -> None:
    parts = call.data.split(":")
    pkg_key = parts[1]
    selected_bot_type = parts[2] if len(parts) > 2 else "telegram"
    pkg = get_package(pkg_key)
    if not pkg:
        await safe_answer(call, "Invalid package.", show_alert=True)
        return

    await safe_answer(call)
    user_row, _ = ensure_user(
        call.from_user.id, call.from_user.username, call.from_user.full_name
    )
    balance = float(user_row["balance"])
    price = float(pkg["price"])
    stars = int(pkg["stars"])

    if price <= 0:
        await state.set_state(UserStates.waiting_bot_file)
        await state.update_data(pkg_key=pkg_key, custom_pkg=None, paid_via_stars=False, paid_via_aba=False, bot_type=selected_bot_type)
        await safe_edit_text(
            call,
            "☺️ <b>Please upload your Bot code file here៖</b>\n"
            "📥 You can upload files in the following file types: <b>.zip / .py / .js</b>\n\n"
            "⚠️ Please note that the code file will contain the Token Bot. "
            "You can only upload a file of <b>2.5MB</b>:",
            back_menu_kb("back_menu", "Back Menu"),
        )
        return

    buttons = [
        [make_btn(f"Pay With ABA • ${price:.2f}", callback_data=f"pay_aba_pkg:{pkg_key}", btn_key="pay_with_aba")],
        [make_btn(f"Pay Balance • ${balance:.2f}", callback_data=f"pay_bal_pkg:{pkg_key}", btn_key="pay_with_balance")],
    ]
    if stars > 0:
        buttons.append([make_btn(f"Pay Star ({stars} ⭐)", callback_data=f"pay_star:{pkg_key}")])
    buttons.append([make_btn("Back Menu", callback_data="back_menu", btn_key="back_menu")])

    await safe_edit_text(
        call,
        f"💳 <b>ជ្រើសរើសវិធីទូទាត់</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Package៖</b> {html.escape(pkg['name'])}\n"
        f"• <b>Price៖</b> <b>${price:.2f}</b> ឬ ⭐ <b>{stars} Stars</b>\n"
        f"• <b>Current Balance៖</b> <b>${balance:.2f}</b>",
        InlineKeyboardMarkup(inline_keyboard=buttons),
    )


@router.callback_query(F.data.startswith("pay_bal_pkg:"))
async def cb_pay_bal_pkg(call: CallbackQuery, state: FSMContext) -> None:
    pkg_key = call.data.split(":", 1)[1]
    pkg = get_package(pkg_key)
    if not pkg:
        await safe_answer(call, "Invalid package.", show_alert=True)
        return
    user_row, _ = ensure_user(call.from_user.id, call.from_user.username, call.from_user.full_name)
    balance = float(user_row["balance"])
    price = float(pkg["price"])
    if balance < price:
        await safe_answer(call, f"❌ ទឹកប្រាក់មិនគ្រប់គ្រាន់ (${balance:.2f} < ${price:.2f})!", show_alert=True)
        return
    await safe_answer(call)
    await state.set_state(UserStates.waiting_bot_file)
    await state.update_data(pkg_key=pkg_key, custom_pkg=None, paid_via_stars=False, paid_via_aba=False, bot_type=selected_bot_type)
    await safe_edit_text(
        call,
        "☺️ <b>Please upload your Bot code file here៖</b>\n"
        "📥 You can upload files in the following file types: <b>.zip / .py / .js</b>\n\n"
        "⚠️ Please note that the code file will contain the Token Bot. "
        "You can only upload a file of <b>2.5MB</b>:",
        back_menu_kb("back_menu", "Back Menu"),
    )


async def start_aba_pkg_checkout(
    target_msg: Message, user_id: int, amount: float, pkg_meta: Dict[str, Any], bot: Bot, dp: Optional[Dispatcher] = None
) -> None:
    wait_msg = await target_msg.answer(
        f"{pe('topup_aba', '⏳')} កំពុងបង្កើតQR ABA ទាញយកពី API ហើយសូមរង់ចាំបន្តិច…."
    )
    pmt, err = await khqr_create_aba_payment(amount)
    if err or not pmt:
        await wait_msg.edit_text(
            f"❌ <b>មិនអាចបង្កើត ABA KHQR បានទេ៖</b>\n<code>{html.escape(err or 'Unknown error')}</code>",
            reply_markup=back_menu_kb("back_menu", "Back Menu"),
        )
        return

    payment_id = str(pmt["id"])
    qr_payload = str(pmt.get("qr", ""))
    checkout_url = str(pmt.get("checkout_url", f"{KHQRPAY_BASE_URL}/pay/{payment_id}"))
    raw_deeplink = str(pmt.get("aba_deeplink") or "")
    if raw_deeplink.startswith("https://"):
        aba_deeplink = raw_deeplink
    elif qr_payload:
        aba_deeplink = f"https://dpayment-epreprod.ababank.com/deep-link?type=payway&qrcode={urllib.parse.quote(qr_payload, safe='')}"
    else:
        aba_deeplink = checkout_url
    expires_at = str(pmt.get("expires_at", ""))
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO khqr_payments (payment_id, user_id, amount, status, checkout_url, aba_deeplink, expires_at, pkg_meta, created_at)
            VALUES (?, ?, ?, 'Pending', ?, ?, ?, ?, ?)
            """,
            (payment_id, user_id, amount, checkout_url, aba_deeplink, expires_at, json.dumps(pkg_meta), now),
        )
        conn.commit()

    qr_png = await fetch_qr_png_bytes(qr_payload, amount) if qr_payload else None
    try:
        await wait_msg.delete()
    except Exception:
        pass

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [make_btn("Pay via ABA", url=aba_deeplink, btn_key="khqr_pay_link")],
            [make_btn("Check Payment", callback_data=f"khqr_chk:{payment_id}", btn_key="khqr_check")],
            [make_btn("Back Menu", callback_data="back_menu", btn_key="back_menu")],
        ]
    )
    caption = build_khqr_caption(amount, 540)
    if qr_png:
        sent_msg = await target_msg.answer_photo(
            BufferedInputFile(qr_png, filename=f"khqr_{payment_id}.png"),
            caption=caption,
            reply_markup=kb,
        )
    else:
        sent_msg = await target_msg.answer(caption, reply_markup=kb)

    task = asyncio.create_task(
        poll_khqr_payment_task(bot, payment_id, amount, sent_msg.chat.id, sent_msg.message_id, kb, dp=dp)
    )
    ACTIVE_KHQR_POLLERS[payment_id] = task


@router.callback_query(F.data.startswith("pay_aba_pkg:"))
async def cb_pay_aba_pkg(call: CallbackQuery, bot: Bot, dispatcher: Dispatcher) -> None:
    pkg_key = call.data.split(":", 1)[1]
    pkg = get_package(pkg_key)
    if not pkg or float(pkg["price"]) <= 0:
        await safe_answer(call, "Invalid package.", show_alert=True)
        return
    await safe_answer(call)
    meta = {"pkg_key": pkg_key, "name": pkg["name"], "custom_pkg": None}
    await start_aba_pkg_checkout(call.message, call.from_user.id, float(pkg["price"]), meta, bot, dp=dispatcher)


@router.callback_query(F.data.startswith("pay_aba_custom:"))
async def cb_pay_aba_custom(call: CallbackQuery, bot: Bot, dispatcher: Dispatcher) -> None:
    days = int(call.data.split(":", 1)[1])
    price = round(days * DAILY_RATE_USD, 2)
    stars = days * DAILY_RATE_STARS
    pkg_name = f"Custom {days} Days"
    await safe_answer(call)
    meta = {
        "pkg_key": f"custom_{days}d",
        "name": pkg_name,
        "custom_pkg": {"name": pkg_name, "hours": days * 24, "price": price, "stars": stars},
    }
    await start_aba_pkg_checkout(call.message, call.from_user.id, price, meta, bot, dp=dispatcher)


@router.callback_query(F.data.startswith("pay_bal_custom:"))
async def cb_pay_bal_custom(call: CallbackQuery, state: FSMContext) -> None:
    days = int(call.data.split(":", 1)[1])
    price = round(days * DAILY_RATE_USD, 2)
    stars = days * DAILY_RATE_STARS
    pkg_name = f"Custom {days} Days"
    user_row, _ = ensure_user(call.from_user.id, call.from_user.username, call.from_user.full_name)
    balance = float(user_row["balance"])
    if balance < price:
        await safe_answer(call, f"❌ ទឹកប្រាក់មិនគ្រប់គ្រាន់ (${balance:.2f} < ${price:.2f})!", show_alert=True)
        return
    await safe_answer(call)
    await state.set_state(UserStates.waiting_bot_file)
    await state.update_data(
        pkg_key=f"custom_{days}d",
        custom_pkg={"name": pkg_name, "hours": days * 24, "price": price, "stars": stars},
        paid_via_stars=False,
        paid_via_aba=False,
    )
    await safe_edit_text(
        call,
        f"✅ <b>{pkg_name} — ${price:.2f}</b>\n\n"
        "☺️ <b>Please upload your Bot code file here៖</b>\n"
        "📥 You can upload files in the following file types: <b>.zip / .py / .js</b>\n\n"
        "⚠️ Please note that the code file will contain the Token Bot. "
        "You can only upload a file of <b>2.5MB</b>:",
        back_menu_kb("back_menu", "Back Menu"),
    )


# ---------- TELEGRAM STARS PAYMENT (XTR) ----------
@router.callback_query(F.data.startswith("pay_star:"))
async def cb_pay_star(call: CallbackQuery, bot: Bot) -> None:
    pkg_key = call.data.split(":", 1)[1]
    pkg = get_package(pkg_key)
    if not pkg or int(pkg["stars"]) <= 0:
        await safe_answer(call, "Invalid Stars package.", show_alert=True)
        return

    await safe_answer(call)
    await bot.send_invoice(
        chat_id=call.from_user.id,
        title=pkg["name"],
        description=f"Telegram Bot Hosting ({pkg['hours']} Hours) — @Donat_Hosting_Bot",
        payload=f"star_pkg:{pkg_key}:{call.from_user.id}",
        currency="XTR",
        provider_token="",
        prices=[LabeledPrice(label=pkg["name"], amount=int(pkg["stars"]))],
    )


@router.callback_query(F.data.startswith("pay_star_custom:"))
async def cb_pay_star_custom(call: CallbackQuery, bot: Bot) -> None:
    days = int(call.data.split(":", 1)[1])
    stars = days * DAILY_RATE_STARS
    await safe_answer(call)
    await bot.send_invoice(
        chat_id=call.from_user.id,
        title=f"Custom {days} Days Hosting",
        description=f"Self-assessment Bot Hosting ({days} Days)",
        payload=f"star_custom:{days}:{call.from_user.id}",
        currency="XTR",
        provider_token="",
        prices=[LabeledPrice(label=f"Custom {days} Days", amount=stars)],
    )


@router.callback_query(F.data.startswith("renew_star:"))
async def cb_renew_star(call: CallbackQuery, bot: Bot) -> None:
    _, hid_s, pkg_key = call.data.split(":", 2)
    pkg = get_package(pkg_key)
    if not pkg or int(pkg["stars"]) <= 0:
        await safe_answer(call, "Invalid Stars package.", show_alert=True)
        return

    await safe_answer(call)
    await bot.send_invoice(
        chat_id=call.from_user.id,
        title=f"Renew: {pkg['name']}",
        description=f"Renew Hosting #{hid_s} (+{pkg['hours']} Hours)",
        payload=f"renew_star:{hid_s}:{pkg_key}:{call.from_user.id}",
        currency="XTR",
        provider_token="",
        prices=[LabeledPrice(label=pkg["name"], amount=int(pkg["stars"]))],
    )


@router.pre_checkout_query()
async def handle_pre_checkout(pre_checkout_query: PreCheckoutQuery) -> None:
    await pre_checkout_query.answer(ok=True)


def apply_renewal(hid: int, pkg: sqlite3.Row) -> Optional[str]:
    with get_db() as conn:
        row = conn.execute("SELECT * FROM hostings WHERE id = ?", (hid,)).fetchone()
        if not row:
            return None
        cur_exp = datetime.strptime(row["expires_at"], "%Y-%m-%d %H:%M:%S")
        base_time = max(datetime.now(), cur_exp)
        new_exp = (base_time + timedelta(hours=int(pkg["hours"]))).strftime(
            "%Y-%m-%d %H:%M:%S"
        )
        conn.execute(
            "UPDATE hostings SET expires_at = ?, package_key = ?, package_name = ?, status = 'stopped' WHERE id = ?",
            (new_exp, pkg["pkg_key"], pkg["name"], hid),
        )
        conn.commit()
    start_bot_process(hid)
    return new_exp


@router.message(F.successful_payment)
async def handle_successful_star_payment(
    message: Message, state: FSMContext, bot: Bot
) -> None:
    sp = message.successful_payment
    if not sp:
        return

    if sp.invoice_payload.startswith("renew_star:"):
        _, hid_s, pkg_key, _ = sp.invoice_payload.split(":", 3)
        hid = int(hid_s)
        pkg = get_package(pkg_key)
        if pkg:
            new_exp = apply_renewal(hid, pkg)
            await message.answer(
                f"✅ <b>Renew Bot #{hid} ជោគជ័យ (⭐ {sp.total_amount} Stars)!</b>\n"
                f"• <b>Expiry date ថ្មី៖</b> <code>{new_exp}</code>",
                reply_markup=back_menu_kb(f"view_bot:{hid}", "Back", "back"),
            )
            await send_log_to_group(
                bot,
                f"🔄 <b>Bot Renewed (Stars) #{hid}</b>\n"
                f"• User: <code>{message.from_user.id}</code>\n"
                f"• Package: {html.escape(pkg['name'])}\n"
                f"• New Expiry: <code>{new_exp}</code>",
            )
        return

    if sp.invoice_payload.startswith("star_custom:"):
        _, days_s, _ = sp.invoice_payload.split(":", 2)
        days = int(days_s)
        pkg_name = f"Custom {days} Days"
        await state.set_state(UserStates.waiting_bot_file)
        await state.update_data(
            pkg_key=f"custom_{days}d",
            custom_pkg={
                "name": pkg_name,
                "hours": days * 24,
                "price": round(days * DAILY_RATE_USD, 2),
                "stars": sp.total_amount,
            },
            paid_via_stars=True,
            stars_paid=sp.total_amount,
        )
        await message.answer(
            f"✅ <b>ទូទាត់ ⭐ {sp.total_amount} Telegram Stars សម្រាប់ {pkg_name} ជោគជ័យ!</b>\n\n"
            "☺️ <b>Please upload your Bot code file here៖</b>\n"
            "📥 You can upload files in the following file types: <b>.zip / .py / .js</b>\n\n"
            "⚠️ Please note that the code file will contain the Token Bot. "
            "You can only upload a file of <b>2.5MB</b>:",
            reply_markup=back_menu_kb("back_menu", "Back Menu"),
        )
        return

    if sp.invoice_payload.startswith("star_pkg:"):
        parts = sp.invoice_payload.split(":")
        pkg_key = parts[1] if len(parts) > 1 else "15d"
        pkg = get_package(pkg_key)
        pkg_name = pkg["name"] if pkg else pkg_key

        await state.set_state(UserStates.waiting_bot_file)
        await state.update_data(
            pkg_key=pkg_key,
            custom_pkg=None,
            paid_via_stars=True,
            stars_paid=sp.total_amount,
        )
        await message.answer(
            f"✅ <b>ទូទាត់ ⭐ {sp.total_amount} Telegram Stars សម្រាប់ {html.escape(pkg_name)} ជោគជ័យ!</b>\n\n"
            "☺️ <b>Please upload your Bot code file here៖</b>\n"
            "📥 You can upload files in the following file types: <b>.zip / .py / .js</b>\n\n"
            "⚠️ Please note that the code file will contain the Token Bot. "
            "You can only upload a file of <b>2.5MB</b>:",
            reply_markup=back_menu_kb("back_menu", "Back Menu"),
        )
        await send_log_to_group(
            bot,
            f"⭐ <b>Package Purchased (Telegram Stars)</b>\n"
            f"• User: <code>{message.from_user.id}</code>\n"
            f"• Package: <b>{html.escape(pkg_name)}</b>\n"
            f"• Paid: ⭐ {sp.total_amount} Stars",
        )


@router.message(UserStates.waiting_bot_file, F.document)
async def handle_bot_upload(message: Message, state: FSMContext, bot: Bot) -> None:
    doc = message.document
    if not doc or not doc.file_name:
        await message.answer("⚠️ សូមផ្ញើជាឯកសារ (.zip / .py / .js)។")
        return

    ext = Path(doc.file_name).suffix.lower()
    if ext not in {".zip", ".py", ".js"}:
        await message.answer(
            "❌ ឯកសារមិនត្រឹមត្រូវ! សូមផ្ញើតែ <b>.zip / .py / .js</b> ប៉ុណ្ណោះ។"
        )
        return

    if doc.file_size and doc.file_size > MAX_FILE_SIZE:
        await message.answer("❌ ទំហំឯកសារលើសពី <b>2.5MB</b>! សូមបន្ថយទំហំរួចផ្ញើម្ដងទៀត។")
        return

    data = await state.get_data()
    pkg_key = data.get("pkg_key", "15d")
    custom_pkg = data.get("custom_pkg")
    paid_via_stars = bool(data.get("paid_via_stars", False))
    paid_via_aba = bool(data.get("paid_via_aba", False))
    stars_paid = int(data.get("stars_paid", 0))

    pkg = custom_pkg if custom_pkg else get_package(pkg_key)
    if not pkg:
        await state.clear()
        await message.answer("❌ Package not found.", reply_markup=back_menu_kb())
        return

    pkg_price = float(pkg["price"])
    user_row = get_user(message.from_user.id)
    if not paid_via_stars and not paid_via_aba and pkg_price > 0:
        if not user_row or float(user_row["balance"]) < pkg_price:
            await state.clear()
            await message.answer("❌ ទឹកប្រាក់មិនគ្រប់គ្រាន់!", reply_markup=back_menu_kb())
            return

    scan_msg = await message.answer("🔍 Scan for tokens..." if get_setting("ai_scan_enabled") == "0" else "🔍 Scan for tokens & 🤖 AI Security Check...")

    stamp = int(datetime.now().timestamp())
    folder = HOSTED_DIR / f"u{message.from_user.id}_{stamp}"
    folder.mkdir(parents=True, exist_ok=True)
    dest_file = folder / doc.file_name

    tg_file = await bot.get_file(doc.file_id)
    await bot.download_file(tg_file.file_path, destination=dest_file)

    if ext == ".zip":
        try:
            with zipfile.ZipFile(dest_file, "r") as zf:
                zf.extractall(folder)
            dest_file.unlink(missing_ok=True)
        except Exception as exc:
            shutil.rmtree(folder, ignore_errors=True)
            await scan_msg.delete()
            await message.answer(f"❌ មិនអាចពន្លាឯកសារ .zip បានទេ: {html.escape(str(exc))}")
            return

    is_safe, sec_reason = await run_full_security_scan(
        folder, bot, message.from_user.id, doc.file_name
    )
    if not is_safe:
        shutil.rmtree(folder, ignore_errors=True)
        try:
            await scan_msg.delete()
        except Exception:
            pass
        await state.clear()
        await message.answer(
            f"🛡 <b>កូដរបស់អ្នកត្រូវបានបដិសេធដោយ AI Security!</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"• <b>មូលហេតុ៖</b> {html.escape(sec_reason)}\n"
            f"⚠️ មិនអនុញ្ញាតឱ្យ Host កូដ DDoS, Nested Hosting ឬកូដបង្កគ្រោះថ្នាក់ដល់ Server ឡើយ។",
            reply_markup=back_menu_kb("back_menu", "Back Menu"),
        )
        return

    found_token, owner_id, entry_file, file_type = scan_folder_for_token_and_admin(
        folder, message.from_user.id
    )

    sel_btype = data.get("bot_type", "telegram")
    if sel_btype == "discord" and entry_file and not found_token:
        found_token = "DISCORD_BOT"
        bot_name = Path(entry_file).stem
        bot_username = "DiscordBot"
    if not found_token or not entry_file:
        shutil.rmtree(folder, ignore_errors=True)
        await scan_msg.delete()
        await message.answer(
            "❌ រកមិនឃើញ <b>Token Bot</b> ឬឯកសារកូដ (.py/.js) នៅក្នុង File របស់អ្នកទេ!\n"
            "សូមពិនិត្យកូដរបស់អ្នករួចផ្ញើម្ដងទៀត។",
            reply_markup=back_menu_kb("back_menu", "Back Menu"),
        )
        return

    if sel_btype == "discord":
        bot_name, bot_username = Path(entry_file).stem, "DiscordBot"
    else:
        bot_name, bot_username = await fetch_bot_info(found_token)

    if not paid_via_stars:
        if not paid_via_aba and pkg_price > 0:
            update_balance(message.from_user.id, -pkg_price)
            add_user_stat(message.from_user.id, 'total_spent', pkg_price)
        recorded_price = pkg_price
        price_display = "FREE" if pkg_price <= 0 else (f"ABA ${pkg_price:.2f}" if paid_via_aba else f"${pkg_price:.2f}")
    else:
        recorded_price = pkg_price
        price_display = f"⭐ {stars_paid} Stars"

    now = datetime.now()
    expires_at = (now + timedelta(hours=int(pkg["hours"]))).strftime("%Y-%m-%d %H:%M:%S")
    created_at = now.strftime("%Y-%m-%d %H:%M:%S")

    with get_db() as conn:
        cur = conn.execute(
            """
            INSERT INTO hostings (
                user_id, bot_token, bot_username, bot_name, owner_admin_id,
                package_key, package_name, price, file_type, entry_file,
                folder_path, status, pid, created_at, expires_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'stopped', NULL, ?, ?)
            """,
            (
                message.from_user.id,
                found_token,
                bot_username,
                bot_name,
                owner_id,
                pkg_key,
                pkg["name"],
                recorded_price,
                file_type,
                entry_file,
                str(folder),
                created_at,
                expires_at,
            ),
        )
        hosting_id = cur.lastrowid
        conn.commit()

    try:
        await scan_msg.delete()
    except Exception:
        pass

    ok, start_info = start_bot_process(hosting_id)
    run_note = (
        f"🟢 Auto-Deploy: <b>{html.escape(start_info)}</b>"
        if ok
        else f"⚠️ {html.escape(start_info)}"
    )

    await state.clear()
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [make_btn("My Hosting", callback_data="my_hosting", btn_key="my_hosting")],
            [make_btn("Back", callback_data="back_menu", btn_key="back")],
        ]
    )
    await message.answer(
        f"✅ <b>Successfully created Hosting Bot!</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"- <b>Token Bot៖</b> <code>{html.escape(found_token)}</code>\n"
        f"- <b>Owner ID Admin Bot៖</b> <code>{owner_id}</code>\n"
        f"- <b>Expiry date៖</b> <code>{expires_at}</code>\n"
        f"- <b>Hosting Packages៖</b> {html.escape(pkg['name'])}\n"
        f"- <b>Price៖</b> {price_display}\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"{run_note}\n\n"
        f"🔰 សូមបងចុចបូតុង <b>My Hosting</b> ដើម្បីទៅគ្រុបគ្រងនឹង Deploy Bot អោយដើរ៖",
        reply_markup=kb,
    )

    await send_log_to_group(
        bot,
        f"🚀 <b>New Bot Hosted (#{hosting_id})</b>\n"
        f"• User ID: <code>{message.from_user.id}</code>\n"
        f"• Bot: <b>{html.escape(bot_name)}</b> ({html.escape(bot_username)})\n"
        f"• Package: <b>{html.escape(pkg['name'])}</b> ({price_display})\n"
        f"• Expiry: <code>{expires_at}</code>",
    )


# ---------- MY HOSTING & BOT CONTROL ----------
@router.callback_query(F.data == "my_hosting")
async def cb_my_hosting(call: CallbackQuery, state: FSMContext) -> None:
    await safe_answer(call)
    await state.clear()
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM hostings WHERE user_id = ? ORDER BY id DESC",
            (call.from_user.id,),
        ).fetchall()

    buttons = []
    for r in rows:
        running = is_process_running(r["id"])
        icon = "⌛" if r["status"] == "expired" else ("🟢" if running else "🔴")
        label = f"{icon} {r['bot_name']} ({r['bot_username']})"
        buttons.append([make_btn(label, callback_data=f"view_bot:{r['id']}")])

    buttons.append([make_btn("Back", callback_data="back_menu", btn_key="back")])
    text = (
        "📁 <b>My Hosting Select Bot</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "- សូមជ្រើសរើស Bot ខាងក្រោមដែលបងចង់គ្រុបគ្រង Hosting"
    )
    if not rows:
        text += "\n\n<i>មិនទាន់មាន Bot ដែលបាន Host នៅឡើយទេ។</i>"

    await safe_edit_text(call, text, InlineKeyboardMarkup(inline_keyboard=buttons))


@router.callback_query(F.data.startswith("view_bot:"))
async def cb_view_bot(call: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    hid = int(call.data.split(":", 1)[1])
    row = get_hosting_for_actor(hid, call.from_user.id)
    if not row:
        await safe_answer(call, "Bot not found.", show_alert=True)
        return

    await safe_answer(call)
    back_target = (
        f"adm_cs_bot:{hid}"
        if (is_admin(call.from_user.id) and row["user_id"] != call.from_user.id)
        else "my_hosting"
    )
    await safe_edit_text(
        call, build_bot_detail_text(row), hosting_control_kb(hid, back_cb=back_target)
    )


@router.callback_query(F.data.startswith("bot_start:"))
async def cb_bot_start(call: CallbackQuery) -> None:
    hid = int(call.data.split(":", 1)[1])
    ok, msg = start_bot_process(hid)
    await safe_answer(call, msg, show_alert=not ok)
    row = get_hosting_for_actor(hid, call.from_user.id)
    if row:
        await safe_edit_text(call, build_bot_detail_text(row), hosting_control_kb(hid))


@router.callback_query(F.data.startswith("bot_stop:"))
async def cb_bot_stop(call: CallbackQuery) -> None:
    hid = int(call.data.split(":", 1)[1])
    stop_bot_process(hid, new_status="stopped")
    await safe_answer(call, "🔴 Bot stopped immediately.", show_alert=False)
    row = get_hosting_for_actor(hid, call.from_user.id)
    if row:
        await safe_edit_text(call, build_bot_detail_text(row), hosting_control_kb(hid))


@router.callback_query(F.data.startswith("bot_restart:"))
async def cb_bot_restart(call: CallbackQuery) -> None:
    hid = int(call.data.split(":", 1)[1])
    stop_bot_process(hid, new_status="stopped")
    await asyncio.sleep(0.5)
    ok, msg = start_bot_process(hid)
    await safe_answer(call, f"Restart: {msg}", show_alert=not ok)
    row = get_hosting_for_actor(hid, call.from_user.id)
    if row:
        await safe_edit_text(call, build_bot_detail_text(row), hosting_control_kb(hid))


@router.callback_query(F.data.startswith("bot_log:"))
async def cb_bot_log(call: CallbackQuery) -> None:
    hid = int(call.data.split(":", 1)[1])
    row = get_hosting_for_actor(hid, call.from_user.id)
    if not row:
        await safe_answer(call, "Bot not found.", show_alert=True)
        return

    await safe_answer(call)
    log_txt = read_tail_log(Path(row["folder_path"]))
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [make_btn("Refresh Log", callback_data=f"bot_log:{hid}", btn_key="bot_log")],
            [make_btn("Back", callback_data=f"view_bot:{hid}", btn_key="back")],
        ]
    )
    await safe_edit_text(
        call,
        f"📜 <b>Hosting Log — {html.escape(row['bot_name'])}</b>\n"
        f"<pre>{html.escape(log_txt)}</pre>",
        kb,
    )


# ---------- AI FIX ERROR & INSTALL LIBRARY ----------
@router.callback_query(F.data.startswith("bot_ai_fix:"))
async def cb_bot_ai_fix(call: CallbackQuery) -> None:
    hid = int(call.data.split(":", 1)[1])
    row = get_hosting_for_actor(hid, call.from_user.id)
    if not row:
        await safe_answer(call, "Bot not found.", show_alert=True)
        return

    await safe_answer(call)
    wait_msg = await call.message.answer("🤖 AI កំពុងវិភាគ Error & ដំឡើង Library ជូនអ្នក...")

    folder = Path(row["folder_path"])
    log_txt = read_tail_log(folder, lines=50)
    entry_path = folder / row["entry_file"]
    entry_code = (
        entry_path.read_text(encoding="utf-8", errors="ignore")[:8000]
        if entry_path.exists()
        else ""
    )

    api_key = (get_setting("gemini_api_key") or DEFAULT_GEMINI_API_KEY).strip()
    prompt = (
        f"You are an automated Python/Node.js debugger for a Telegram Bot Hosting panel.\n"
        f"Runtime type: {row['file_type']} | Entry file: {row['entry_file']}\n\n"
        f"LOG OUTPUT:\n{log_txt}\n\n"
        f"ENTRY CODE:\n{entry_code}\n\n"
        "Identify any missing libraries (ModuleNotFoundError / ImportError / Cannot find module) "
        "or simple syntax/import bugs preventing startup.\n"
        "Respond strictly in JSON:\n"
        '{"install_packages": ["pkg1", "pkg2"], '
        '"replacements": [{"old": "exact snippet", "new": "fixed snippet"}], '
        '"explanation": "short explanation in Khmer"}'
    )

    result, api_err, _ = await call_gemini_json(prompt, api_key)
    installed_msg = ""
    fixed_msg = ""

    if api_err or not result:
        await wait_msg.edit_text(
            f"⚠️ <b>AI Fix Error មិនអាចតភ្ជាប់ Gemini API បានទេ៖</b>\n<code>{html.escape(api_err or 'Unknown')}</code>",
            reply_markup=back_menu_kb(f"view_bot:{hid}", "Back", "back"),
        )
        return

    pkgs = [
        str(p).strip()
        for p in result.get("install_packages", [])
        if re.fullmatch(r"[A-Za-z0-9._\-@/]+", str(p).strip())
    ]
    if pkgs:
        cmd = (
            [sys.executable, "-m", "pip", "install", *pkgs]
            if row["file_type"] == "py"
            else ["npm", "install", *pkgs]
        )
        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                cwd=str(folder),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )
            await asyncio.wait_for(proc.communicate(), timeout=120)
            installed_msg = f"\n📦 <b>Installed:</b> <code>{html.escape(', '.join(pkgs))}</code>"
        except Exception as exc:
            installed_msg = f"\n⚠️ Install error: <code>{html.escape(str(exc))}</code>"

    reps = result.get("replacements") or []
    if reps and entry_path.exists():
        content = entry_path.read_text(encoding="utf-8", errors="ignore")
        applied = 0
        for r in reps:
            old_s, new_s = r.get("old", ""), r.get("new", "")
            if old_s and old_s in content:
                content = content.replace(old_s, new_s, 1)
                applied += 1
        if applied:
            entry_path.write_text(content, encoding="utf-8")
            fixed_msg = f"\n🛠 <b>Code patched:</b> {applied} fix(es)"

    stop_bot_process(hid, new_status="stopped")
    ok, start_info = start_bot_process(hid)
    explanation = str(result.get("explanation", "Done"))

    await wait_msg.edit_text(
        f"🤖 <b>AI Fix Error Complete!</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>ការវិភាគ៖</b> {html.escape(explanation)}"
        f"{installed_msg}{fixed_msg}\n"
        f"• <b>Status៖</b> {'🟢 ' + html.escape(start_info) if ok else '🔴 ' + html.escape(start_info)}",
        reply_markup=back_menu_kb(f"view_bot:{hid}", "Back", "back"),
    )


# ---------- DELETE PROJECT (CONFIRMATION) ----------
@router.callback_query(F.data.startswith("bot_del_ask:"))
async def cb_bot_del_ask(call: CallbackQuery) -> None:
    hid = int(call.data.split(":", 1)[1])
    row = get_hosting_for_actor(hid, call.from_user.id)
    if not row:
        await safe_answer(call, "Bot not found.", show_alert=True)
        return
    await safe_answer(call)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                make_btn("ខ្ញុំចង់លុប", callback_data=f"bot_del_confirm:{hid}", btn_key="bot_del_yes"),
                make_btn("ខ្ញុំធ្វើលេងតេមិនលុបតេ", callback_data=f"view_bot:{hid}", btn_key="bot_del_no"),
            ]
        ]
    )
    await safe_edit_text(
        call,
        f"🗑 <b>Delete Project — {html.escape(row['bot_name'])}</b>\n"
        f"តើបងពិតជាចង់លុប Hosting នេះចោលមែនទេ? (ទិន្នន័យ និងកូដនឹងត្រូវលុបទាំងអស់)",
        kb,
    )


@router.callback_query(F.data.startswith("bot_del_confirm:"))
async def cb_bot_del_confirm(call: CallbackQuery) -> None:
    hid = int(call.data.split(":", 1)[1])
    row = get_hosting_for_actor(hid, call.from_user.id)
    if not row:
        await safe_answer(call, "Bot not found.", show_alert=True)
        return

    stop_bot_process(hid, new_status="deleted")
    shutil.rmtree(Path(row["folder_path"]), ignore_errors=True)
    with get_db() as conn:
        conn.execute("DELETE FROM hostings WHERE id = ?", (hid,))
        conn.commit()

    await safe_answer(call, "🗑 បានលុប Project រួចរាល់!")
    back_cb = "adm_client_server" if (is_admin(call.from_user.id) and row["user_id"] != call.from_user.id) else "my_hosting"
    await safe_edit_text(
        call,
        f"✅ <b>បានលុប Hosting #{hid} ({html.escape(row['bot_name'])}) ចោលរួចរាល់!</b>",
        back_menu_kb(back_cb, "Back", "back"),
    )


# ---------- BACKUP / RESTORE / ENV / RENEW ----------
@router.callback_query(F.data.startswith("bot_bk_data:"))
async def cb_bot_bk_data(call: CallbackQuery) -> None:
    hid = int(call.data.split(":", 1)[1])
    row = get_hosting_for_actor(hid, call.from_user.id)
    if not row:
        await safe_answer(call, "Bot not found.", show_alert=True)
        return
    await safe_answer(call)
    folder = Path(row["folder_path"])
    tmp_zip = Path(tempfile.gettempdir()) / f"backup_data_{hid}.zip"
    create_folder_zip(folder, tmp_zip, include_env=False)
    await call.message.answer_document(
        FSInputFile(tmp_zip),
        caption=f"💾 <b>Backup ទិន្នន័យ</b> — {html.escape(row['bot_name'])} (No .env)",
    )
    tmp_zip.unlink(missing_ok=True)


@router.callback_query(F.data.startswith("bot_bk_env:"))
async def cb_bot_bk_env(call: CallbackQuery) -> None:
    hid = int(call.data.split(":", 1)[1])
    row = get_hosting_for_actor(hid, call.from_user.id)
    if not row:
        await safe_answer(call, "Bot not found.", show_alert=True)
        return
    await safe_answer(call)
    folder = Path(row["folder_path"])
    tmp_zip = Path(tempfile.gettempdir()) / f"backup_full_env_{hid}.zip"
    create_folder_zip(folder, tmp_zip, include_env=True)
    await call.message.answer_document(
        FSInputFile(tmp_zip),
        caption=f"📦 <b>Backup + env</b> — {html.escape(row['bot_name'])} (Includes .env)",
    )
    tmp_zip.unlink(missing_ok=True)


@router.callback_query(F.data.startswith("bot_rs_data:"))
async def cb_bot_rs_data(call: CallbackQuery, state: FSMContext) -> None:
    await safe_answer(call)
    hid = int(call.data.split(":", 1)[1])
    await state.set_state(UserStates.waiting_restore_zip)
    await state.update_data(hid=hid, include_env=False)
    await safe_edit_text(
        call,
        "♻️ <b>Restore ទិន្នន័យ</b>\n"
        "សូមផ្ញើឯកសារ <b>.zip</b> Backup មកទីនេះ (រក្សា .env ចាស់ទុកដដែល)៖",
        back_menu_kb(f"view_bot:{hid}", "Back", "back"),
    )


@router.callback_query(F.data.startswith("bot_rs_env:"))
async def cb_bot_rs_env(call: CallbackQuery, state: FSMContext) -> None:
    await safe_answer(call)
    hid = int(call.data.split(":", 1)[1])
    await state.set_state(UserStates.waiting_restore_zip)
    await state.update_data(hid=hid, include_env=True)
    await safe_edit_text(
        call,
        "♻️ <b>Restore + env</b>\n"
        "សូមផ្ញើឯកសារ <b>.zip</b> Backup មកទីនេះ (Restore ទាំង .env)៖",
        back_menu_kb(f"view_bot:{hid}", "Back", "back"),
    )


@router.message(UserStates.waiting_restore_zip, F.document)
async def handle_restore_zip(message: Message, state: FSMContext, bot: Bot) -> None:
    doc = message.document
    if not doc or Path(doc.file_name or "").suffix.lower() != ".zip":
        await message.answer("❌ សូមផ្ញើជាឯកសារ .zip ប៉ុណ្ណោះ។")
        return
    if doc.file_size and doc.file_size > MAX_FILE_SIZE:
        await message.answer("❌ ទំហំឯកសារលើសពី 2.5MB!")
        return

    data = await state.get_data()
    hid = data["hid"]
    include_env = bool(data.get("include_env", False))
    row = get_hosting_for_actor(hid, message.from_user.id)
    if not row:
        await state.clear()
        return

    was_running = is_process_running(hid)
    stop_bot_process(hid)
    folder = Path(row["folder_path"])
    env_backup = (folder / ".env").read_bytes() if (not include_env and (folder / ".env").exists()) else None

    tmp_zip = folder / "__restore_tmp.zip"
    tg_file = await bot.get_file(doc.file_id)
    await bot.download_file(tg_file.file_path, destination=tmp_zip)
    try:
        with zipfile.ZipFile(tmp_zip, "r") as zf:
            zf.extractall(folder)
    finally:
        tmp_zip.unlink(missing_ok=True)

    if env_backup is not None:
        (folder / ".env").write_bytes(env_backup)

    is_safe, sec_reason = await run_full_security_scan(
        folder, bot, message.from_user.id, doc.file_name or "restore.zip"
    )
    if not is_safe:
        await state.clear()
        await message.answer(
            f"🛡 <b>Restore ត្រូវបានបដិសេធដោយ AI Security!</b>\n• មូលហេតុ៖ {html.escape(sec_reason)}",
            reply_markup=back_menu_kb(f"view_bot:{hid}", "Back", "back"),
        )
        return

    add_user_stat(row['user_id'], 'file_changes_count', 1)
    if was_running:
        start_bot_process(hid)

    await state.clear()
    await message.answer(
        "✅ <b>Restore ទិន្នន័យជោគជ័យ!</b>",
        reply_markup=back_menu_kb(f"view_bot:{hid}", "Back", "back"),
    )


@router.callback_query(F.data.startswith("bot_env:"))
async def cb_bot_env(call: CallbackQuery, state: FSMContext) -> None:
    hid = int(call.data.split(":", 1)[1])
    row = get_hosting_for_actor(hid, call.from_user.id)
    if not row:
        await safe_answer(call, "Bot not found.", show_alert=True)
        return
    await safe_answer(call)
    env_path = Path(row["folder_path"]) / ".env"
    current_env = env_path.read_text(encoding="utf-8", errors="ignore")[:1500] if env_path.exists() else "(No .env file yet)"

    await state.set_state(UserStates.waiting_env_vars)
    await state.update_data(hid=hid)
    await safe_edit_text(
        call,
        f"⚙️ <b>Change Environment Variable (.env)</b>\n"
        f"<pre>{html.escape(current_env)}</pre>\n\n"
        f"សូមផ្ញើ Variable ថ្មីតាមទម្រង់ <code>KEY=VALUE</code> (អាចផ្ញើច្រើនបន្ទាត់)៖",
        back_menu_kb(f"view_bot:{hid}", "Back", "back"),
    )


@router.message(UserStates.waiting_env_vars)
async def handle_env_vars(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    hid = data["hid"]
    row = get_hosting_for_actor(hid, message.from_user.id)
    if not row:
        await state.clear()
        return

    txt = (message.text or "").strip()
    if "=" not in txt:
        await message.answer("❌ សូមបញ្ចូលតាមទម្រង់ <code>KEY=VALUE</code> (ឧ. <code>PORT=8080</code>)។")
        return

    env_path = Path(row["folder_path"]) / ".env"
    existing: Dict[str, str] = {}
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                existing[k.strip()] = v.strip()

    for line in txt.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            existing[k.strip()] = v.strip()

    env_path.write_text("\n".join(f"{k}={v}" for k, v in existing.items()) + "\n", encoding="utf-8")

    if is_process_running(hid):
        stop_bot_process(hid)
        start_bot_process(hid)

    await state.clear()
    await message.answer(
        "✅ បានរក្សាទុក Environment Variables (.env) និង Restart Bot រួចរាល់!",
        reply_markup=back_menu_kb(f"view_bot:{hid}", "Back", "back"),
    )


@router.callback_query(F.data.startswith("bot_renew:"))
async def cb_bot_renew(call: CallbackQuery) -> None:
    hid = int(call.data.split(":", 1)[1])
    row = get_hosting_for_actor(hid, call.from_user.id)
    if not row:
        await safe_answer(call, "Bot not found.", show_alert=True)
        return

    await safe_answer(call)
    rows = []
    for p in get_packages(include_free=False):
        rows.append(
            [
                make_btn(
                    f"Renew {p['name']} (${float(p['price']):.2f})",
                    callback_data=f"renew_do:{hid}:{p['pkg_key']}",
                    btn_key=f"pkg_{p['pkg_key']}",
                )
            ]
        )
    rows.append([make_btn("Back", callback_data=f"view_bot:{hid}", btn_key="back")])
    await safe_edit_text(
        call,
        f"🔄 <b>Renew Bot Process — {html.escape(row['bot_name'])}</b>\n"
        f"• Expiry បច្ចុប្បន្ន: <code>{row['expires_at']}</code>\n\n"
        f"សូមជ្រើសរើសកញ្ចប់ដើម្បីបន្តសុពលភាព៖",
        InlineKeyboardMarkup(inline_keyboard=rows),
    )


@router.callback_query(F.data.startswith("renew_do:"))
async def cb_renew_do(call: CallbackQuery, bot: Bot) -> None:
    _, hid_s, pkg_key = call.data.split(":", 2)
    hid = int(hid_s)
    pkg = get_package(pkg_key)
    if not pkg:
        await safe_answer(call, "Invalid package.", show_alert=True)
        return

    await safe_answer(call)
    user_row, _ = ensure_user(
        call.from_user.id, call.from_user.username, call.from_user.full_name
    )
    balance = float(user_row["balance"])
    price = float(pkg["price"])
    stars = int(pkg["stars"])

    if balance < price:
        buttons = []
        if stars > 0:
            buttons.append(
                [make_btn(f"Pay Star ({stars} ⭐)", callback_data=f"renew_star:{hid}:{pkg_key}")]
            )
        buttons.append(
            [make_btn("Deposit / Top Up", callback_data="deposit_menu", btn_key="deposit_menu")]
        )
        buttons.append([make_btn("Back", callback_data=f"bot_renew:{hid}", btn_key="back")])
        await safe_edit_text(
            call,
            f"❌ <b>ទឹកប្រាក់មិនគ្រប់គ្រាន់សម្រាប់ Renew!</b>\n"
            f"• តម្លៃ: ${price:.2f} ឬ ⭐ {stars} Stars\n"
            f"• Current Balance: ${balance:.2f}",
            InlineKeyboardMarkup(inline_keyboard=buttons),
        )
        return

    update_balance(call.from_user.id, -price)
    add_user_stat(call.from_user.id, 'total_spent', price)
    new_exp = apply_renewal(hid, pkg)
    await safe_edit_text(
        call,
        f"✅ <b>Renew Bot #{hid} ជោគជ័យ!</b>\n"
        f"• Package: <b>{html.escape(pkg['name'])}</b>\n"
        f"• Expiry date ថ្មី៖ <code>{new_exp}</code>",
        back_menu_kb(f"view_bot:{hid}", "Back", "back"),
    )
    await send_log_to_group(
        bot,
        f"🔄 <b>Bot Renewed #{hid}</b>\n"
        f"• User: <code>{call.from_user.id}</code>\n"
        f"• Package: {html.escape(pkg['name'])}\n"
        f"• New Expiry: <code>{new_exp}</code>",
    )


# ---------- MANAGER BOT SUBMENU ----------
@router.callback_query(F.data.startswith("bot_mgr:"))
async def cb_bot_mgr(call: CallbackQuery, state: FSMContext) -> None:
    await safe_answer(call)
    await state.clear()
    hid = int(call.data.split(":", 1)[1])
    await safe_edit_text(
        call,
        "🗂 <b>Manager Bot</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "សូមជ្រើសរើសមុខងារគ្រប់គ្រងខាងក្រោម៖",
        manager_bot_kb(hid),
    )


@router.callback_query(F.data.startswith("mgr_token:"))
async def cb_mgr_token(call: CallbackQuery, state: FSMContext) -> None:
    await safe_answer(call)
    hid = int(call.data.split(":", 1)[1])
    await state.set_state(UserStates.waiting_new_token)
    await state.update_data(hid=hid)
    await safe_edit_text(
        call,
        "🔑 សូមផ្ញើ <b>Token Bot ថ្មី</b> មកទីនេះ៖",
        back_menu_kb(f"bot_mgr:{hid}", "Back", "back"),
    )


@router.message(UserStates.waiting_new_token)
async def handle_new_token(message: Message, state: FSMContext) -> None:
    new_tok = (message.text or "").strip()
    if not TOKEN_REGEX.fullmatch(new_tok):
        await message.answer("❌ Token មិនត្រឹមត្រូវទេ! សូមផ្ញើម្ដងទៀត។")
        return
    data = await state.get_data()
    hid = data["hid"]
    row = get_hosting_for_actor(hid, message.from_user.id)
    if not row:
        await state.clear()
        return

    was_running = is_process_running(hid)
    if was_running:
        stop_bot_process(hid)

    replace_in_folder(Path(row["folder_path"]), row["bot_token"], new_tok)
    bot_name, bot_uname = await fetch_bot_info(new_tok)

    with get_db() as conn:
        conn.execute(
            "UPDATE hostings SET bot_token = ?, bot_name = ?, bot_username = ? WHERE id = ?",
            (new_tok, bot_name, bot_uname, hid),
        )
        conn.commit()

    if was_running:
        start_bot_process(hid)

    await state.clear()
    await message.answer(
        f"✅ បានប្តូរ Token ថ្មីជោគជ័យ ({html.escape(bot_uname)})!",
        reply_markup=back_menu_kb(f"view_bot:{hid}", "Back", "back"),
    )


@router.callback_query(F.data.startswith("mgr_admin:"))
async def cb_mgr_admin(call: CallbackQuery, state: FSMContext) -> None:
    await safe_answer(call)
    hid = int(call.data.split(":", 1)[1])
    await state.set_state(UserStates.waiting_new_admin_id)
    await state.update_data(hid=hid)
    await safe_edit_text(
        call,
        "🆔 សូមផ្ញើ <b>Admin ID ថ្មី</b> (ជាលេខ) មកទីនេះ៖",
        back_menu_kb(f"bot_mgr:{hid}", "Back", "back"),
    )


@router.message(UserStates.waiting_new_admin_id)
async def handle_new_admin_id(message: Message, state: FSMContext) -> None:
    txt = (message.text or "").strip()
    if not txt.isdigit():
        await message.answer("❌ សូមបញ្ចូលជាលេខ ID ត្រឹមត្រូវ។")
        return
    new_admin = int(txt)
    data = await state.get_data()
    hid = data["hid"]
    row = get_hosting_for_actor(hid, message.from_user.id)
    if not row:
        await state.clear()
        return

    replace_in_folder(Path(row["folder_path"]), str(row["owner_admin_id"]), str(new_admin))
    with get_db() as conn:
        conn.execute("UPDATE hostings SET owner_admin_id = ? WHERE id = ?", (new_admin, hid))
        conn.commit()

    await state.clear()
    await message.answer(
        f"✅ បានប្តូរ Owner ID Admin Bot ទៅ <code>{new_admin}</code> ជោគជ័យ!",
        reply_markup=back_menu_kb(f"view_bot:{hid}", "Back", "back"),
    )


def check_file_change_allowed(row: sqlite3.Row, actor_id: int) -> Tuple[bool, str]:
    if is_admin(actor_id):
        return True, ""
    lim = int(get_setting("max_file_changes") or 0)
    used = int(row["file_changes_used"] or 0) if "file_changes_used" in row.keys() else 0
    if lim > 0 and used >= lim:
        return False, f"❌ អ្នកបានប្ដូរ File គ្រប់ចំនួនកំណត់ ({used}/{lim} ដង) ហើយ!"
    mins = int(get_setting("file_change_cooldown_min") or 0)
    last_at = row["last_file_change_at"] if "last_file_change_at" in row.keys() else None
    if mins > 0 and last_at:
        try:
            elapsed = (datetime.now() - datetime.strptime(last_at, "%Y-%m-%d %H:%M:%S")).total_seconds()
            if elapsed < mins * 60:
                rem = int(mins * 60 - elapsed)
                return False, f"⏳ សូមរង់ចាំ {rem} វិនាទីទៀត មុនពេលប្ដូរ File ម្តងទៀត!"
        except Exception:
            pass
    fee = float(get_setting("file_change_fee") or 0.0)
    if fee > 0:
        u = get_user(actor_id)
        bal = float(u["balance"]) if u else 0.0
        if bal < fee:
            return False, f"❌ ការប្ដូរ File ត្រូវការថ្លៃសេវា ${fee:.2f} (Balance អ្នកមាន ${bal:.2f})!"
    return True, ""


@router.callback_query(F.data.startswith("mgr_code:"))
async def cb_mgr_code(call: CallbackQuery, state: FSMContext) -> None:
    hid = int(call.data.split(":", 1)[1])
    row = get_hosting_for_actor(hid, call.from_user.id)
    if row:
        ok, err_msg = check_file_change_allowed(row, call.from_user.id)
        if not ok:
            await safe_answer(call, err_msg, show_alert=True)
            return
    await safe_answer(call)
    await state.set_state(UserStates.waiting_new_code_file)
    await state.update_data(hid=hid)
    await safe_edit_text(
        call,
        "📄 សូមផ្ញើឯកសារកូដថ្មី (<b>.zip / .py / .js</b>, អតិបរមា 2.5MB) មកទីនេះ៖",
        back_menu_kb(f"bot_mgr:{hid}", "Back", "back"),
    )


@router.message(UserStates.waiting_new_code_file, F.document)
async def handle_new_code_file(message: Message, state: FSMContext, bot: Bot) -> None:
    doc = message.document
    ext = Path(doc.file_name or "").suffix.lower()
    if ext not in {".zip", ".py", ".js"}:
        await message.answer("❌ សូមផ្ញើតែ .zip / .py / .js ប៉ុណ្ណោះ។")
        return
    if doc.file_size and doc.file_size > MAX_FILE_SIZE:
        await message.answer("❌ ទំហំឯកសារលើសពី 2.5MB!")
        return

    data = await state.get_data()
    hid = data["hid"]
    row = get_hosting_for_actor(hid, message.from_user.id)
    if not row:
        await state.clear()
        return

    stop_bot_process(hid)
    folder = Path(row["folder_path"])
    for item in folder.iterdir():
        if item.name in {"bot.log", ".env"}:
            continue
        if item.is_dir():
            shutil.rmtree(item, ignore_errors=True)
        else:
            item.unlink(missing_ok=True)

    dest = folder / doc.file_name
    tg_file = await bot.get_file(doc.file_id)
    await bot.download_file(tg_file.file_path, destination=dest)
    if ext == ".zip":
        with zipfile.ZipFile(dest, "r") as zf:
            zf.extractall(folder)
        dest.unlink(missing_ok=True)

    is_safe, sec_reason = await run_full_security_scan(
        folder, bot, message.from_user.id, doc.file_name or "update"
    )
    if not is_safe:
        for item in folder.iterdir():
            if item.name not in {"bot.log", ".env"}:
                if item.is_dir():
                    shutil.rmtree(item, ignore_errors=True)
                else:
                    item.unlink(missing_ok=True)
        await state.clear()
        await message.answer(
            f"🛡 <b>កូដថ្មីត្រូវបានបដិសេធដោយ AI Security!</b>\n• មូលហេតុ៖ {html.escape(sec_reason)}",
            reply_markup=back_menu_kb(f"view_bot:{hid}", "Back", "back"),
        )
        return

    tok, adm, entry_file, ftype = scan_folder_for_token_and_admin(folder, row["owner_admin_id"])
    new_tok = tok or row["bot_token"]
    bot_name, bot_uname = await fetch_bot_info(new_tok)

    if not is_admin(message.from_user.id):
        fee = float(get_setting("file_change_fee") or 0.0)
        if fee > 0:
            update_balance(message.from_user.id, -fee)
            add_user_stat(message.from_user.id, "total_spent", fee)

    now_fc = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with get_db() as conn:
        conn.execute(
            """
            UPDATE hostings
            SET bot_token = ?, bot_name = ?, bot_username = ?,
                owner_admin_id = ?, entry_file = ?, file_type = ?,
                file_changes_used = COALESCE(file_changes_used, 0) + 1,
                last_file_change_at = ?
            WHERE id = ?
            """,
            (new_tok, bot_name, bot_uname, adm, entry_file or row["entry_file"], ftype, now_fc, hid),
        )
        conn.commit()

    add_user_stat(row['user_id'], 'file_changes_count', 1)
    start_bot_process(hid)
    await state.clear()
    await message.answer(
        "✅ បានផ្លាស់ប្តូរកូដថ្មី និងចាប់ផ្តើម Bot ឡើងវិញជោគជ័យ!",
        reply_markup=back_menu_kb(f"view_bot:{hid}", "Back", "back"),
    )


@router.callback_query(F.data.startswith("mgr_lib:"))
async def cb_mgr_lib(call: CallbackQuery, state: FSMContext) -> None:
    await safe_answer(call)
    hid = int(call.data.split(":", 1)[1])
    await state.set_state(UserStates.waiting_install_library)
    await state.update_data(hid=hid)
    await safe_edit_text(
        call,
        "📦 សូមវាយឈ្មោះ Library ដែលចង់ដំឡើង (ឧ. <code>aiohttp requests</code> ឬ <code>telegraf</code>)៖",
        back_menu_kb(f"bot_mgr:{hid}", "Back", "back"),
    )


@router.message(UserStates.waiting_install_library)
async def handle_install_library(message: Message, state: FSMContext) -> None:
    pkgs = (message.text or "").strip().split()
    if not pkgs or any(not re.fullmatch(r"[A-Za-z0-9._\-@/]+", p) for p in pkgs):
        await message.answer("❌ ឈ្មោះ Library មិនត្រឹមត្រូវទេ។")
        return

    data = await state.get_data()
    hid = data["hid"]
    row = get_hosting_for_actor(hid, message.from_user.id)
    if not row:
        await state.clear()
        return

    wait_msg = await message.answer("⏳ កំពុងដំឡើង Library...")
    cmd = (
        [sys.executable, "-m", "pip", "install", *pkgs]
        if row["file_type"] == "py"
        else ["npm", "install", *pkgs]
    )
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            cwd=row["folder_path"],
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=120)
        output = out.decode("utf-8", errors="ignore")[-2000:]
    except Exception as exc:
        output = str(exc)

    await wait_msg.delete()
    await state.clear()
    await message.answer(
        f"📦 <b>លទ្ធផលដំឡើង Library៖</b>\n<pre>{html.escape(output)}</pre>",
        reply_markup=back_menu_kb(f"bot_mgr:{hid}", "Back", "back"),
    )


# ---------- HOSTING HISTORY ----------
@router.callback_query(F.data == "hosting_history")
async def cb_hosting_history(call: CallbackQuery) -> None:
    await safe_answer(call)
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM hostings WHERE user_id = ? ORDER BY id DESC LIMIT 15",
            (call.from_user.id,),
        ).fetchall()

    if not rows:
        txt = f"{pe('history', '📜')} <b>Hosting history</b>\n━━━━━━━━━━━━━━━━━━━━\nមិនទាន់មានប្រវត្តិ Hosting នៅឡើយទេ។"
    else:
        lines = [f"{pe('history', '📜')} <b>Hosting history</b>", "━━━━━━━━━━━━━━━━━━━━"]
        for r in rows:
            lines.append(
                f"• <b>{html.escape(r['bot_name'])}</b> ({html.escape(r['package_name'])}) — "
                f"<code>${r['price']:.2f}</code> | {r['status']} | Exp: <code>{r['expires_at']}</code>"
            )
        txt = "\n".join(lines)

    await safe_edit_text(call, txt, back_menu_kb("back_menu", "Back Menu"))


# ---------- USER DEPOSIT VIA KHQRPAY.SITE ABA API ----------
@router.callback_query(F.data == "deposit_menu")
async def cb_deposit_menu(call: CallbackQuery, state: FSMContext) -> None:
    await safe_answer(call)
    await state.set_state(UserStates.waiting_deposit_amount)
    await safe_edit_text(
        call,
        f"{pe('topup_money', '💳')} <b>Top Up / Deposit</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"{pe('topup_money', '💵')} សូមបងវាយចំនួនដែលចង់ដាក់មកខ្ញុំនឹងបង្កើតQRអោយផេរ៖\n"
        f"{pe('topup_ex', '💡')} ឧទាហណ៍ . <code>0.50</code> , <code>1</code> , <code>5</code>",
        back_menu_kb("back_menu", "Back Menu"),
    )


@router.message(UserStates.waiting_deposit_amount)
async def handle_deposit_amount(message: Message, state: FSMContext, bot: Bot, dispatcher: Dispatcher) -> None:
    try:
        amount = round(float((message.text or "").replace("$", "").strip()), 2)
        if not (0.01 <= amount <= 10000):
            raise ValueError
    except ValueError:
        await message.answer("❌ សូមបញ្ចូលចំនួនទឹកប្រាក់ពី <code>0.01</code> ដល់ <code>10000</code> ($)។")
        return

    wait_msg = await message.answer(
        f"{pe('topup_aba', '⏳')} កំពុងបង្កើតQR ABA ទាញយកពី API ហើយសូមរង់ចាំបន្តិច…."
    )
    pmt, err = await khqr_create_aba_payment(amount)
    if err or not pmt:
        await wait_msg.edit_text(
            f"❌ <b>មិនអាចបង្កើត ABA KHQR បានទេ៖</b>\n<code>{html.escape(err or 'Unknown error')}</code>",
            reply_markup=back_menu_kb("back_menu", "Back Menu"),
        )
        await state.clear()
        return

    payment_id = str(pmt["id"])
    qr_payload = str(pmt.get("qr", ""))
    checkout_url = str(pmt.get("checkout_url", f"{KHQRPAY_BASE_URL}/pay/{payment_id}"))
    raw_deeplink = str(pmt.get("aba_deeplink") or "")
    if raw_deeplink.startswith("https://"):
        aba_deeplink = raw_deeplink
    elif qr_payload:
        aba_deeplink = f"https://dpayment-epreprod.ababank.com/deep-link?type=payway&qrcode={urllib.parse.quote(qr_payload, safe='')}"
    else:
        aba_deeplink = checkout_url
    expires_at = str(pmt.get("expires_at", ""))
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO khqr_payments (payment_id, user_id, amount, status, checkout_url, aba_deeplink, expires_at, created_at)
            VALUES (?, ?, ?, 'Pending', ?, ?, ?, ?)
            """,
            (payment_id, message.from_user.id, amount, checkout_url, aba_deeplink, expires_at, now),
        )
        conn.commit()

    qr_png = await fetch_qr_png_bytes(qr_payload, amount) if qr_payload else None
    try:
        await wait_msg.delete()
    except Exception:
        pass

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [make_btn("Pay via ABA", url=aba_deeplink, btn_key="khqr_pay_link")],
            [make_btn("Check Payment", callback_data=f"khqr_chk:{payment_id}", btn_key="khqr_check")],
            [make_btn("Back Menu", callback_data="back_menu", btn_key="back_menu")],
        ]
    )
    caption = build_khqr_caption(amount, 540)

    await state.clear()
    if qr_png:
        sent_msg = await message.answer_photo(
            BufferedInputFile(qr_png, filename=f"khqr_{payment_id}.png"),
            caption=caption,
            reply_markup=kb,
        )
    else:
        sent_msg = await message.answer(caption, reply_markup=kb)

    task = asyncio.create_task(
        poll_khqr_payment_task(bot, payment_id, amount, sent_msg.chat.id, sent_msg.message_id, kb, dp=dispatcher)
    )
    ACTIVE_KHQR_POLLERS[payment_id] = task


@router.callback_query(F.data.startswith("khqr_chk:"))
async def cb_khqr_check(call: CallbackQuery, bot: Bot, dispatcher: Dispatcher) -> None:
    payment_id = call.data.split(":", 1)[1]
    pmt, err = await khqr_check_payment(payment_id)
    if err or not pmt:
        await safe_answer(call, f"⚠️ {err or 'Check failed'}", show_alert=True)
        return

    status = str(pmt.get("status", "Pending"))
    if status == "Paid":
        await safe_answer(call, "✅ ទូទាត់ជោគជ័យ!", show_alert=True)
        await settle_khqr_payment(bot, payment_id, float(pmt.get("amount", 0)), dp=dispatcher)
        try:
            await call.message.delete()
        except Exception:
            pass
    elif status in {"Expired", "Failed"}:
        await safe_answer(call, f"❌ Payment {status}", show_alert=True)
    else:
        await safe_answer(call, f"⏳ Status: {status} (មិនទាន់បង់ប្រាក់)", show_alert=True)


# ---------- ADMIN PANEL ----------
@router.callback_query(F.data == "admin_panel")
async def cb_admin_panel(call: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(call.from_user.id):
        await safe_answer(call, "Admin only!", show_alert=True)
        return
    await safe_answer(call)
    await state.clear()
    await safe_edit_text(
        call,
        "👑 <b>Admin Control Panel</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "សូមជ្រើសរើសមុខងារ Admin ខាងក្រោម៖",
        admin_panel_kb(),
    )


# ---------- ADMIN: EDIT PACKAGE HOSTING ----------
@router.callback_query(F.data == "adm_edit_pkg")
async def cb_adm_edit_pkg(call: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(call.from_user.id):
        return
    await safe_answer(call)
    await state.clear()
    free_on = get_setting("free_bonus_enabled") != "0"
    free_pkg = get_package("free1h")
    free_hours = int(free_pkg["hours"]) if free_pkg else 1

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                make_btn("Add Product", callback_data="adm_pkg_add", btn_key="adm_pkg_add"),
                make_btn("Delete Product", callback_data="adm_pkg_del", btn_key="adm_pkg_del"),
            ],
            [
                make_btn("កែតម្លៃ Product", callback_data="adm_pkg_price", btn_key="adm_pkg_price"),
                make_btn("Edit Bonus Free", callback_data="adm_free_edit", btn_key="adm_free_edit"),
            ],
            [
                make_btn("Close Free Bonuses", callback_data="adm_free_close", btn_key="adm_free_close"),
                make_btn("Open Free Bonuses", callback_data="adm_free_open", btn_key="adm_free_open"),
            ],
            [make_btn("Setting Coldow", callback_data="adm_cooldown", btn_key="adm_cooldown")],
            [make_btn("Back Admin", callback_data="admin_panel", btn_key="adm_back")],
        ]
    )
    await safe_edit_text(
        call,
        f"📦 <b>Edit Package Hosting</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Free Bonus Status:</b> {'🟢 Open' if free_on else '🔴 Closed'} ({free_hours} hour)\n"
        f"សូមជ្រើសរើសមុខងារខាងក្រោម៖",
        kb,
    )


@router.callback_query(F.data == "adm_pkg_add")
async def cb_adm_pkg_add(call: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(call.from_user.id):
        return
    await safe_answer(call)
    await state.clear()
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                make_btn("Telegram Bot", callback_data="adm_add_type:telegram", btn_key="type_telegram"),
                make_btn("Discord Bot", callback_data="adm_add_type:discord", btn_key="type_discord"),
            ],
            [make_btn("Back Admin", callback_data="adm_edit_pkg", btn_key="adm_back")],
        ]
    )
    await safe_edit_text(
        call,
        "➕ <b>Create Product (Package ថ្មី)</b>\n"
        "សូមជ្រើសរើសប្រភេទ Bot ដែលអ្នកចង់បង្កើត Package៖",
        kb,
    )


@router.callback_query(F.data.startswith("adm_add_type:"))
async def cb_adm_add_type(call: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(call.from_user.id):
        return
    btype = call.data.split(":", 1)[1]
    await safe_answer(call)
    await state.set_state(AdminStates.waiting_pkg_add)
    await state.update_data(new_pkg_bot_type=btype)
    await safe_edit_text(
        call,
        f"➕ <b>បង្កើត Package លើ {btype.title()} Bot</b>\n"
        "សូមវាយតាមទម្រង់៖\n"
        "<code>ឈ្មោះ | ថ្ងៃ | USD | Stars | CPU | RAM | Disk | EmojiID</code>\n\n"
        "ឧទាហរណ៍៖\n"
        "<code>Plan 1 | 30 | 1.00 | 50 | 30% | 128MB | 512MB | 5447579253723918909</code>\n"
        "<i>(EmojiID អាចដាក់ ឬមិនដាក់ក៏បាន)</i>",
        back_menu_kb("adm_pkg_add", "Back Admin", "adm_back"),
    )


@router.message(AdminStates.waiting_pkg_add)
async def handle_adm_pkg_add(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    parts = [p.strip() for p in (message.text or "").split("|")]
    if len(parts) < 7:
        await message.answer(
            "❌ ទម្រង់មិនត្រឹមត្រូវ! ឧ. <code>Plan 1 | 30 | 1.00 | 50 | 30% | 128MB | 512MB | 5447579253723918909</code>"
        )
        return
    try:
        name = parts[0]
        days = int(parts[1])
        usd = float(parts[2].replace("$", ""))
        stars = int(parts[3])
        cpu, ram, disk = parts[4], parts[5], parts[6]
        emoji_id = parts[7] if len(parts) > 7 and parts[7].isdigit() else None
        if days <= 0 or usd < 0 or stars < 0:
            raise ValueError
    except ValueError:
        await message.answer("❌ ទិន្នន័យថ្ងៃ ឬតម្លៃមិនត្រឹមត្រូវ។")
        return

    data = await state.get_data()
    btype = data.get("new_pkg_bot_type", "telegram")
    add_package(name, days * 24, usd, stars, bot_type=btype, cpu=cpu, ram=ram, disk=disk, emoji_id=emoji_id)
    await state.clear()
    await message.answer(
        f"✅ បានបន្ថែម <b>{html.escape(name)}</b> ({btype.title()}) — "
        f"${usd:.2f} | ⭐ {stars} | CPU {cpu} | RAM {ram} | Disk {disk}!",
        reply_markup=back_menu_kb("adm_edit_pkg", "Back Admin", "adm_back"),
    )


# ---------- ADMIN: SETTING COLDOW (FILE CHANGE LIMITS) ----------
@router.callback_query(F.data == "adm_cooldown")
async def cb_adm_cooldown(call: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(call.from_user.id):
        return
    await safe_answer(call)
    await state.clear()
    lim = int(get_setting("max_file_changes") or 0)
    fee = float(get_setting("file_change_fee") or 0.0)
    mins = int(get_setting("file_change_cooldown_min") or 0)

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [make_btn("Set the number of file changes", callback_data="adm_cd_limit", btn_key="adm_cd_limit")],
            [make_btn("Set file exchange rate", callback_data="adm_cd_fee", btn_key="adm_cd_fee")],
            [make_btn("File change time", callback_data="adm_cd_time", btn_key="adm_cd_time")],
            [make_btn("Back", callback_data="adm_edit_pkg", btn_key="back")],
        ]
    )
    await safe_edit_text(
        call,
        f"⏱ <b>Setting Coldow (File Change Rules)</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"• ចំនួនប្ដូរ File អតិបរមា៖ <b>{lim if lim > 0 else 'Unlimited'}</b>\n"
        f"• តម្លៃប្ដូរ File៖ <b>${fee:.2f}</b>\n"
        f"• រយៈពេលរង់ចាំ៖ <b>{mins} នាទី</b>",
        kb,
    )


@router.callback_query(F.data == "adm_cd_limit")
async def cb_adm_cd_limit(call: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(call.from_user.id):
        return
    await safe_answer(call)
    await state.set_state(AdminStates.waiting_cd_limit)
    await safe_edit_text(
        call,
        "🔢 សូមបញ្ចូល <b>ចំនួនដងអតិបរមា</b> ដែល User អាចប្ដូរ File បាន (ឧ. <code>5</code> ឬ <code>0</code> = គ្មានកំណត់)៖",
        back_menu_kb("adm_cooldown", "Back", "back"),
    )


@router.message(AdminStates.waiting_cd_limit)
async def handle_adm_cd_limit(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    txt = (message.text or "").strip()
    if not txt.isdigit():
        await message.answer("❌ សូមបញ្ចូលជាលេខ (ឧ. <code>5</code>)។")
        return
    set_setting("max_file_changes", txt)
    await state.clear()
    await message.answer(
        f"✅ កំណត់ចំនួនប្ដូរ File ទៅ <b>{txt}</b> ដង រួចរាល់!",
        reply_markup=back_menu_kb("adm_cooldown", "Back", "back"),
    )


@router.callback_query(F.data == "adm_cd_fee")
async def cb_adm_cd_fee(call: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(call.from_user.id):
        return
    await safe_answer(call)
    await state.set_state(AdminStates.waiting_cd_fee)
    await safe_edit_text(
        call,
        "💲 សូមបញ្ចូល <b>តម្លៃ ($)</b> ពេល User ប្ដូរ File ម្តងៗ (ឧ. <code>0.25</code> ឬ <code>0</code> = ឥតគិតថ្លៃ)៖",
        back_menu_kb("adm_cooldown", "Back", "back"),
    )


@router.message(AdminStates.waiting_cd_fee)
async def handle_adm_cd_fee(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    try:
        val = float((message.text or "").replace("$", "").strip())
        if val < 0:
            raise ValueError
    except ValueError:
        await message.answer("❌ សូមបញ្ចូលជាលេខត្រឹមត្រូវ (ឧ. <code>0.25</code>)។")
        return
    set_setting("file_change_fee", f"{val:.2f}")
    await state.clear()
    await message.answer(
        f"✅ កំណត់តម្លៃប្ដូរ File ទៅ <b>${val:.2f}</b> រួចរាល់!",
        reply_markup=back_menu_kb("adm_cooldown", "Back", "back"),
    )


@router.callback_query(F.data == "adm_cd_time")
async def cb_adm_cd_time(call: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(call.from_user.id):
        return
    await safe_answer(call)
    await state.set_state(AdminStates.waiting_cd_time)
    await safe_edit_text(
        call,
        "⏱ សូមបញ្ចូល <b>ចំនួននាទី</b> រង់ចាំមុនពេលប្ដូរ File ម្តងទៀត (ឧ. <code>1</code> ឬ <code>0</code> = គ្មានការរង់ចាំ)៖",
        back_menu_kb("adm_cooldown", "Back", "back"),
    )


@router.message(AdminStates.waiting_cd_time)
async def handle_adm_cd_time(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    txt = (message.text or "").strip()
    if not txt.isdigit():
        await message.answer("❌ សូមបញ្ចូលចំនួននាទីជាលេខ (ឧ. <code>1</code>)។")
        return
    set_setting("file_change_cooldown_min", txt)
    await state.clear()
    await message.answer(
        f"✅ កំណត់ពេលវេលារង់ចាំប្ដូរ File ទៅ <b>{txt} នាទី</b> រួចរាល់!",
        reply_markup=back_menu_kb("adm_cooldown", "Back", "back"),
    )


@router.callback_query(F.data == "adm_pkg_del")
async def cb_adm_pkg_del(call: CallbackQuery) -> None:
    if not is_admin(call.from_user.id):
        return
    await safe_answer(call)
    rows = []
    for p in get_packages(include_free=False):
        rows.append(
            [
                make_btn(
                    f"🗑 {p['name']} (${float(p['price']):.2f})",
                    callback_data=f"adm_pkg_del_do:{p['pkg_key']}",
                )
            ]
        )
    rows.append([make_btn("Back Admin", callback_data="adm_edit_pkg", btn_key="adm_back")])
    await safe_edit_text(
        call,
        "🗑 <b>Delete Product</b>\nសូមជ្រើសរើស Package ដែលអ្នកចង់លុប៖",
        InlineKeyboardMarkup(inline_keyboard=rows),
    )


@router.callback_query(F.data.startswith("adm_pkg_del_do:"))
async def cb_adm_pkg_del_do(call: CallbackQuery) -> None:
    if not is_admin(call.from_user.id):
        return
    pkg_key = call.data.split(":", 1)[1]
    ok = delete_package(pkg_key)
    await safe_answer(call, "✅ បានលុប Package!" if ok else "❌ មិនអាចលុបបានទេ។", show_alert=not ok)
    await cb_adm_pkg_del(call)


@router.callback_query(F.data == "adm_pkg_price")
async def cb_adm_pkg_price(call: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(call.from_user.id):
        return
    await safe_answer(call)
    await state.clear()
    rows = []
    for p in get_packages():
        rows.append(
            [
                make_btn(
                    f"{p['name']} — ${float(p['price']):.2f} | ⭐{int(p['stars'])}",
                    callback_data=f"adm_pkg_sel:{p['pkg_key']}",
                )
            ]
        )
    rows.append([make_btn("Back Admin", callback_data="adm_edit_pkg", btn_key="adm_back")])
    await safe_edit_text(
        call,
        "💲 <b>កែតម្លៃ Product</b>\nសូមជ្រើសរើសកញ្ចប់ដែលអ្នកចង់កែតម្លៃ៖",
        InlineKeyboardMarkup(inline_keyboard=rows),
    )


@router.callback_query(F.data.startswith("adm_pkg_sel:"))
async def cb_adm_pkg_sel(call: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(call.from_user.id):
        return
    pkg_key = call.data.split(":", 1)[1]
    pkg = get_package(pkg_key)
    if not pkg:
        await safe_answer(call, "Package not found.", show_alert=True)
        return

    await safe_answer(call)
    await state.set_state(AdminStates.waiting_pkg_new_price)
    await state.update_data(edit_pkg_key=pkg_key)
    await safe_edit_text(
        call,
        f"✏️ កំពុងកែតម្លៃសម្រាប់ <b>{html.escape(pkg['name'])}</b>\n"
        f"• តម្លៃបច្ចុប្បន្ន: <b>${float(pkg['price']):.2f}</b> | ⭐ <b>{int(pkg['stars'])} Stars</b>\n\n"
        f"សូមវាយតម្លៃថ្មីតាមទម្រង់៖ <code>USD STARS</code> (ឧ. <code>2.50 125</code>) "
        f"ឬវាយតែតម្លៃ USD (ឧ. <code>2.50</code>)៖",
        back_menu_kb("adm_pkg_price", "Back Admin", "adm_back"),
    )


@router.message(AdminStates.waiting_pkg_new_price)
async def handle_adm_pkg_new_price(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    parts = (message.text or "").replace("$", "").strip().split()
    if not parts or len(parts) > 2:
        await message.answer("❌ ទម្រង់មិនត្រឹមត្រូវ! ឧ. <code>2.50 125</code> ឬ <code>2.50</code>")
        return

    try:
        new_usd = float(parts[0])
        if new_usd < 0:
            raise ValueError
        new_stars = int(parts[1]) if len(parts) == 2 else None
        if new_stars is not None and new_stars < 0:
            raise ValueError
    except ValueError:
        await message.answer("❌ សូមបញ្ចូលតម្លៃជាលេខត្រឹមត្រូវ។")
        return

    data = await state.get_data()
    pkg_key = data["edit_pkg_key"]
    update_package_price(pkg_key, new_usd, new_stars)
    pkg = get_package(pkg_key)
    await state.clear()
    await message.answer(
        f"✅ បានកែតម្លៃ <b>{html.escape(pkg['name'])}</b> ទៅ <b>${float(pkg['price']):.2f}</b> "
        f"(⭐ {int(pkg['stars'])} Stars) រួចរាល់!",
        reply_markup=back_menu_kb("adm_pkg_price", "Back Admin", "adm_back"),
    )


@router.callback_query(F.data == "adm_free_close")
async def cb_adm_free_close(call: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(call.from_user.id):
        return
    set_setting("free_bonus_enabled", "0")
    await safe_answer(call, "🔴 Closed Free Bonuses!", show_alert=False)
    await cb_adm_edit_pkg(call, state)


@router.callback_query(F.data == "adm_free_open")
async def cb_adm_free_open(call: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(call.from_user.id):
        return
    set_setting("free_bonus_enabled", "1")
    await safe_answer(call, "🟢 Opened Free Bonuses!", show_alert=False)
    await cb_adm_edit_pkg(call, state)


@router.callback_query(F.data == "adm_free_edit")
async def cb_adm_free_edit(call: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(call.from_user.id):
        return
    await safe_answer(call)
    await state.set_state(AdminStates.waiting_free_hours)
    await safe_edit_text(
        call,
        "⏱ <b>Edit Bonus Free</b>\n"
        "សូមវាយ <b>ចំនួនម៉ោង</b> សម្រាប់ Free Hosting (ឧ. <code>3</code> -> Free Hosting 3 hour)៖",
        back_menu_kb("adm_edit_pkg", "Back Admin", "adm_back"),
    )


@router.message(AdminStates.waiting_free_hours)
async def handle_adm_free_hours(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    txt = (message.text or "").strip()
    if not txt.isdigit() or int(txt) <= 0:
        await message.answer("❌ សូមបញ្ចូលចំនួនម៉ោងជាលេខវិជ្ជមាន (ឧ. <code>3</code>)។")
        return
    hrs = int(txt)
    new_name = f"Free Hosting {hrs} hour"
    with get_db() as conn:
        conn.execute(
            "UPDATE packages SET name = ?, hours = ? WHERE pkg_key = 'free1h'",
            (new_name, hrs),
        )
        conn.commit()
    await state.clear()
    await message.answer(
        f"✅ បានប្តូរ Free Bonus ទៅ <b>{new_name}</b> រួចរាល់!",
        reply_markup=back_menu_kb("adm_edit_pkg", "Back Admin", "adm_back"),
    )


# ---------- ADMIN: MANAGER ADMIN ----------
@router.callback_query(F.data == "adm_mgr_admin")
async def cb_adm_mgr_admin(call: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(call.from_user.id):
        return
    await safe_answer(call)
    await state.clear()
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                make_btn("Add Admin", callback_data="adm_add_admin", btn_key="adm_add_admin"),
                make_btn("Del Admin", callback_data="adm_del_admin", btn_key="adm_del_admin"),
            ],
            [make_btn("Views Admin", callback_data="adm_view_admins", btn_key="adm_view_admins")],
            [make_btn("Back Admin", callback_data="admin_panel", btn_key="adm_mgr_back")],
        ]
    )
    await safe_edit_text(
        call,
        "👮 <b>Manager Admin</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "សូមជ្រើសរើសមុខងារគ្រប់គ្រង Admin ខាងក្រោម៖",
        kb,
    )


@router.callback_query(F.data == "adm_add_admin")
async def cb_adm_add_admin(call: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(call.from_user.id):
        return
    await safe_answer(call)
    await state.set_state(AdminStates.waiting_add_admin)
    await safe_edit_text(
        call,
        "➕ <b>Add Admin</b>\nសូមផ្ញើ <b>Telegram User ID</b> ដែលអ្នកចង់តាំងជា Admin៖",
        back_menu_kb("adm_mgr_admin", "Back Admin", "adm_mgr_back"),
    )


@router.message(AdminStates.waiting_add_admin)
async def handle_adm_add_admin(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    txt = (message.text or "").strip()
    if not txt.isdigit():
        await message.answer("❌ សូមបញ្ចូលជាលេខ User ID ត្រឹមត្រូវ។")
        return
    add_db_admin(int(txt), message.from_user.id)
    await state.clear()
    await message.answer(
        f"✅ បានបន្ថែម <code>{txt}</code> ជា Admin រួចរាល់!",
        reply_markup=back_menu_kb("adm_mgr_admin", "Back Admin", "adm_mgr_back"),
    )


@router.callback_query(F.data == "adm_del_admin")
async def cb_adm_del_admin(call: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(call.from_user.id):
        return
    await safe_answer(call)
    await state.set_state(AdminStates.waiting_del_admin)
    await safe_edit_text(
        call,
        "➖ <b>Del Admin</b>\nសូមផ្ញើ <b>Telegram User ID</b> របស់ Admin ដែលចង់ដកសិទ្ធិ៖",
        back_menu_kb("adm_mgr_admin", "Back Admin", "adm_mgr_back"),
    )


@router.message(AdminStates.waiting_del_admin)
async def handle_adm_del_admin(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    txt = (message.text or "").strip()
    if not txt.isdigit():
        await message.answer("❌ សូមបញ្ចូលជាលេខ User ID ត្រឹមត្រូវ។")
        return
    uid = int(txt)
    if uid in ADMIN_IDS:
        await message.answer("❌ មិនអាចដក Super Admin ដើមបានទេ!")
        return
    ok = del_db_admin(uid)
    await state.clear()
    await message.answer(
        f"✅ បានដក Admin <code>{uid}</code> រួចរាល់!" if ok else "⚠️ រកមិនឃើញ Admin ID នេះទេ។",
        reply_markup=back_menu_kb("adm_mgr_admin", "Back Admin", "adm_mgr_back"),
    )


@router.callback_query(F.data == "adm_view_admins")
async def cb_adm_view_admins(call: CallbackQuery) -> None:
    if not is_admin(call.from_user.id):
        return
    await safe_answer(call)
    lines = ["👮 <b>Views Admin</b>", "━━━━━━━━━━━━━━━━━━━━"]
    for aid in get_all_admin_ids():
        u = get_user(aid)
        tag = " (Super Admin)" if aid in ADMIN_IDS else ""
        uname = f"@{u['username']}" if (u and u["username"]) else ""
        lines.append(f"• <code>{aid}</code> {html.escape(uname)}{tag}")
    await safe_edit_text(
        call, "\n".join(lines), back_menu_kb("adm_mgr_admin", "Back Admin", "adm_mgr_back")
    )


# ---------- ADMIN: AI SECURITY SETTINGS ----------
@router.callback_query(F.data == "adm_ai_security")
async def cb_adm_ai_security(call: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(call.from_user.id):
        return
    await safe_answer(call)
    await state.clear()
    enabled = get_setting("ai_scan_enabled") != "0"
    cur_key = get_setting("gemini_api_key") or DEFAULT_GEMINI_API_KEY
    masked_key = f"{cur_key[:8]}...{cur_key[-6:]}" if len(cur_key) > 14 else cur_key
    active_model = _GOOD_GEMINI_MODEL[0] if _GOOD_GEMINI_MODEL else GEMINI_MODELS[0]
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                make_btn(
                    "AI Scan: ON" if enabled else "AI Scan: OFF",
                    callback_data="adm_ai_toggle",
                    btn_key="adm_ai_toggle",
                ),
                make_btn(
                    "Change Gemini API Key",
                    callback_data="adm_ai_set_key",
                    btn_key="adm_ai_set_key",
                ),
            ],
            [make_btn("Test Gemini API", callback_data="adm_ai_test", btn_key="adm_ai_test")],
            [make_btn("Back", callback_data="admin_panel", btn_key="back")],
        ]
    )
    await safe_edit_text(
        call,
        f"🛡 <b>AI Security Scanner (Gemini)</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Status:</b> {'Enabled' if enabled else 'Disabled'}\n"
        f"• <b>Model:</b> <code>{html.escape(active_model)}</code>\n"
        f"• <b>API Key:</b> <code>{html.escape(masked_key)}</code>",
        kb,
    )


@router.callback_query(F.data == "adm_ai_toggle")
async def cb_adm_ai_toggle(call: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(call.from_user.id):
        return
    cur = get_setting("ai_scan_enabled") != "0"
    set_setting("ai_scan_enabled", "0" if cur else "1")
    await cb_adm_ai_security(call, state)


@router.callback_query(F.data == "adm_ai_set_key")
async def cb_adm_ai_set_key(call: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(call.from_user.id):
        return
    await safe_answer(call)
    await state.set_state(AdminStates.waiting_gemini_key)
    await safe_edit_text(
        call,
        "🔑 សូមផ្ញើ <b>Gemini API Key</b> ថ្មីមកទីនេះ៖",
        back_menu_kb("adm_ai_security", "Back", "back"),
    )


@router.message(AdminStates.waiting_gemini_key)
async def handle_adm_gemini_key(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    new_key = (message.text or "").strip()
    if len(new_key) < 15:
        await message.answer("❌ API Key មិនត្រឹមត្រូវទេ។")
        return
    set_setting("gemini_api_key", new_key)
    _GOOD_GEMINI_MODEL.clear()
    await state.clear()
    await message.answer(
        "✅ បានរក្សាទុក Gemini API Key ថ្មីជោគជ័យ!",
        reply_markup=back_menu_kb("adm_ai_security", "Back", "back"),
    )


@router.callback_query(F.data == "adm_ai_test")
async def cb_adm_ai_test(call: CallbackQuery) -> None:
    if not is_admin(call.from_user.id):
        return
    await safe_answer(call)
    api_key = (get_setting("gemini_api_key") or DEFAULT_GEMINI_API_KEY).strip()
    prompt = 'Respond strictly in JSON: {"safe": true, "reason": "Gemini API OK"}'
    res, err, model_used = await call_gemini_json(prompt, api_key)
    if err:
        await call.message.answer(f"❌ <b>Gemini API Error:</b>\n<code>{html.escape(err)}</code>")
    else:
        await call.message.answer(
            f"✅ <b>Gemini API Working!</b>\n"
            f"• Model: <code>{html.escape(model_used)}</code>\n"
            f"• Response: <code>{html.escape(json.dumps(res))}</code>"
        )


# ---------- ADMIN: PREMIUM EMOJI MANAGER (ALL BUTTONS) ----------
@router.callback_query(F.data == "adm_emoji")
async def cb_adm_emoji(call: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(call.from_user.id):
        return
    await safe_answer(call)
    await state.clear()
    all_btns = get_all_btn_configs()
    rows = []
    pair: List[InlineKeyboardButton] = []
    for b in all_btns:
        btn = make_btn(
            b["label"],
            callback_data=f"adm_em_sel:{b['btn_key']}",
            btn_key=b["btn_key"],
        )
        pair.append(btn)
        if len(pair) == 2:
            rows.append(pair)
            pair = []
    if pair:
        rows.append(pair)
    rows.append([make_btn("Back", callback_data="admin_panel", btn_key="back")])

    await safe_edit_text(
        call,
        "✨ <b>Premium Emoji Manager (All Buttons)</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "សូមជ្រើសរើសបូតុងខាងក្រោមណាមួយ ដើម្បីដាក់ ឬផ្លាស់ប្តូរ Premium Emoji៖",
        InlineKeyboardMarkup(inline_keyboard=rows),
    )


@router.callback_query(F.data.startswith("adm_em_sel:"))
async def cb_adm_em_sel(call: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(call.from_user.id):
        return
    await safe_answer(call)
    btn_key = call.data.split(":", 1)[1]
    await state.set_state(AdminStates.waiting_btn_emoji)
    await state.update_data(edit_btn_key=btn_key)
    await safe_edit_text(
        call,
        f"✨ <b>កែ Premium Emoji សម្រាប់៖</b> <code>{html.escape(btn_key)}</code>\n\n"
        "សូមផ្ញើ <b>Premium Emoji</b> មកទីនេះផ្ទាល់ ឬវាយ <b>Emoji ID</b> (លេខ)។\n"
        "<i>(វាយ <code>clear</code> ដើម្បីដក Emoji ចេញ)</i>",
        back_menu_kb("adm_emoji", "Back", "back"),
    )


@router.message(AdminStates.waiting_btn_emoji)
async def handle_adm_btn_emoji(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    data = await state.get_data()
    btn_key = data["edit_btn_key"]

    new_emoji_id: Optional[str] = None
    if message.entities:
        for ent in message.entities:
            if ent.type == "custom_emoji" and ent.custom_emoji_id:
                new_emoji_id = ent.custom_emoji_id
                break

    txt = (message.text or "").strip()
    if new_emoji_id is None:
        if txt.lower() == "clear":
            set_btn_emoji(btn_key, None)
            await state.clear()
            await message.answer(
                f"✅ បានដក Premium Emoji ចេញពី <code>{html.escape(btn_key)}</code> រួចរាល់!",
                reply_markup=back_menu_kb("adm_emoji", "Back", "back"),
            )
            return
        if txt.isdigit():
            new_emoji_id = txt
        else:
            await message.answer(
                "❌ រកមិនឃើញ Premium Emoji ឬលេខ ID ទេ! សូមផ្ញើ Premium Emoji ផ្ទាល់ ឬលេខ ID។"
            )
            return

    set_btn_emoji(btn_key, new_emoji_id)
    await state.clear()
    await message.answer(
        f"✅ បានភ្ជាប់ Premium Emoji ID <code>{new_emoji_id}</code> ទៅ <code>{html.escape(btn_key)}</code> រួចរាល់!",
        reply_markup=back_menu_kb("adm_emoji", "Back", "back"),
    )


# ---------- ADMIN: STYLE COLOR MANAGER (ALL BUTTONS) ----------
@router.callback_query(F.data == "adm_style_color")
async def cb_adm_style_color(call: CallbackQuery) -> None:
    if not is_admin(call.from_user.id):
        return
    await safe_answer(call)
    all_btns = get_all_btn_configs()
    rows = [
        [make_btn("🎨 Apply Color to ALL Buttons", callback_data="adm_st_sel:__ALL__")]
    ]
    pair: List[InlineKeyboardButton] = []
    for b in all_btns:
        btn = make_btn(
            b["label"],
            callback_data=f"adm_st_sel:{b['btn_key']}",
            btn_key=b["btn_key"],
        )
        pair.append(btn)
        if len(pair) == 2:
            rows.append(pair)
            pair = []
    if pair:
        rows.append(pair)
    rows.append([make_btn("Back", callback_data="admin_panel", btn_key="back")])

    await safe_edit_text(
        call,
        "🎨 <b>Style Color Manager (All Buttons)</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "សូមជ្រើសរើសបូតុងខាងក្រោម ឬចុច Apply Color to ALL ដើម្បីប្តូរពណ៌ (primary / success / danger)៖",
        InlineKeyboardMarkup(inline_keyboard=rows),
    )


@router.callback_query(F.data.startswith("adm_st_sel:"))
async def cb_adm_st_sel(call: CallbackQuery) -> None:
    if not is_admin(call.from_user.id):
        return
    await safe_answer(call)
    btn_key = call.data.split(":", 1)[1]
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                make_btn("🔵 Primary", callback_data=f"adm_st_set:{btn_key}:primary"),
                make_btn("🟢 Success", callback_data=f"adm_st_set:{btn_key}:success"),
                make_btn("🔴 Danger", callback_data=f"adm_st_set:{btn_key}:danger"),
            ],
            [make_btn("⚪ Default (No Color)", callback_data=f"adm_st_set:{btn_key}:none")],
            [make_btn("Back", callback_data="adm_style_color", btn_key="back")],
        ]
    )
    target_lbl = "បូតុងទាំងអស់ (ALL)" if btn_key == "__ALL__" else f"<code>{html.escape(btn_key)}</code>"
    await safe_edit_text(call, f"🎨 ជ្រើសរើសពណ៌សម្រាប់ {target_lbl}៖", kb)


@router.callback_query(F.data.startswith("adm_st_set:"))
async def cb_adm_st_set(call: CallbackQuery) -> None:
    if not is_admin(call.from_user.id):
        return
    _, btn_key, style_val = call.data.split(":", 2)
    final_style = None if style_val == "none" else style_val
    set_btn_style(btn_key, final_style)
    await safe_answer(call, f"✅ Updated style to {style_val}!", show_alert=False)
    await cb_adm_style_color(call)


# ---------- ADMIN: CLIENT SERVER ----------
@router.callback_query(F.data == "adm_client_server")
async def cb_adm_client_server(call: CallbackQuery) -> None:
    if not is_admin(call.from_user.id):
        return
    await safe_answer(call)
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM hostings ORDER BY id DESC LIMIT 30").fetchall()

    buttons = []
    for r in rows:
        running = is_process_running(r["id"])
        icon = "⌛" if r["status"] == "expired" else ("🟢" if running else "🔴")
        buttons.append(
            [
                make_btn(
                    f"{icon} #{r['id']} {r['bot_name']} ({r['user_id']})",
                    callback_data=f"adm_cs_bot:{r['id']}",
                )
            ]
        )
    buttons.append([make_btn("Back", callback_data="admin_panel", btn_key="back")])

    txt = (
        "🖥 <b>Client Server — Hosted Bots</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "សូមជ្រើសរើស Bot របស់អតិថិជនខាងក្រោមដើម្បីគ្រប់គ្រង៖"
    )
    if not rows:
        txt += "\n\n<i>មិនទាន់មាន Bot កំពុង Hosting ទេ។</i>"
    await safe_edit_text(call, txt, InlineKeyboardMarkup(inline_keyboard=buttons))


@router.callback_query(F.data.startswith("adm_cs_bot:"))
async def cb_adm_cs_bot(call: CallbackQuery) -> None:
    if not is_admin(call.from_user.id):
        return
    hid = int(call.data.split(":", 1)[1])
    with get_db() as conn:
        row = conn.execute("SELECT * FROM hostings WHERE id = ?", (hid,)).fetchone()
    if not row:
        await safe_answer(call, "Hosting not found.", show_alert=True)
        return

    await safe_answer(call)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                make_btn("មើល File កូត", callback_data=f"adm_cs_files:{hid}", btn_key="adm_cs_files"),
                make_btn("ទាញ កូត .zip", callback_data=f"adm_cs_zip:{hid}", btn_key="adm_cs_zip"),
            ],
            [
                make_btn("Log", callback_data=f"adm_cs_log:{hid}", btn_key="adm_cs_log"),
                make_btn("បញ្ឈប់", callback_data=f"adm_cs_stop:{hid}", btn_key="adm_cs_stop"),
            ],
            [
                make_btn("Restart", callback_data=f"adm_cs_restart:{hid}", btn_key="adm_cs_restart"),
                make_btn("Panel ពេញ", callback_data=f"view_bot:{hid}", btn_key="adm_cs_full"),
            ],
            [make_btn("Back", callback_data="adm_client_server", btn_key="back")],
        ]
    )
    await safe_edit_text(
        call,
        f"🖥 <b>Client Server (#{hid})</b>\n"
        f"• Owner User ID: <code>{row['user_id']}</code>\n"
        + build_bot_detail_text(row),
        kb,
    )


@router.callback_query(F.data.startswith("adm_cs_files:"))
async def cb_adm_cs_files(call: CallbackQuery) -> None:
    if not is_admin(call.from_user.id):
        return
    await safe_answer(call)
    hid = int(call.data.split(":", 1)[1])
    with get_db() as conn:
        row = conn.execute("SELECT * FROM hostings WHERE id = ?", (hid,)).fetchone()
    if not row:
        return

    folder = Path(row["folder_path"])
    file_list: List[Path] = []
    if folder.exists():
        for root, dirs, files in os.walk(folder):
            dirs[:] = [d for d in dirs if d not in {"node_modules", "__pycache__", ".git"}]
            for fname in sorted(files):
                file_list.append(Path(root) / fname)

    buttons = []
    for idx, fpath in enumerate(file_list[:25]):
        rel = str(fpath.relative_to(folder))
        buttons.append(
            [make_btn(f"📄 {rel}", callback_data=f"adm_cs_read:{hid}:{idx}")]
        )
    buttons.append([make_btn("Back", callback_data=f"adm_cs_bot:{hid}", btn_key="back")])

    await safe_edit_text(
        call,
        f"📂 <b>Files in Hosting #{hid}</b>\nសូមជ្រើសរើស File ដើម្បីមើលកូដ៖",
        InlineKeyboardMarkup(inline_keyboard=buttons),
    )


@router.callback_query(F.data.startswith("adm_cs_read:"))
async def cb_adm_cs_read(call: CallbackQuery) -> None:
    if not is_admin(call.from_user.id):
        return
    _, hid_s, idx_s = call.data.split(":", 2)
    hid, idx = int(hid_s), int(idx_s)
    with get_db() as conn:
        row = conn.execute("SELECT * FROM hostings WHERE id = ?", (hid,)).fetchone()
    if not row:
        return

    folder = Path(row["folder_path"])
    file_list: List[Path] = []
    for root, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in {"node_modules", "__pycache__", ".git"}]
        for fname in sorted(files):
            file_list.append(Path(root) / fname)

    if idx >= len(file_list):
        await safe_answer(call, "File not found.", show_alert=True)
        return

    await safe_answer(call)
    fpath = file_list[idx]
    content = fpath.read_text(encoding="utf-8", errors="ignore")[:3500]
    await safe_edit_text(
        call,
        f"📄 <b>{html.escape(str(fpath.relative_to(folder)))}</b>\n"
        f"<pre>{html.escape(content or '(Empty file)')}</pre>",
        back_menu_kb(f"adm_cs_files:{hid}", "Back", "back"),
    )


@router.callback_query(F.data.startswith("adm_cs_zip:"))
async def cb_adm_cs_zip(call: CallbackQuery) -> None:
    if not is_admin(call.from_user.id):
        return
    hid = int(call.data.split(":", 1)[1])
    with get_db() as conn:
        row = conn.execute("SELECT * FROM hostings WHERE id = ?", (hid,)).fetchone()
    if not row:
        return

    folder = Path(row["folder_path"])
    if not folder.exists():
        await safe_answer(call, "Folder not found.", show_alert=True)
        return

    await safe_answer(call)
    tmp_zip = Path(tempfile.gettempdir()) / f"hosting_{hid}_code.zip"
    create_folder_zip(folder, tmp_zip, include_env=True)
    await call.message.answer_document(
        FSInputFile(tmp_zip),
        caption=f"📥 កូដរបស់ Hosting #{hid} ({html.escape(row['bot_name'])})",
    )
    tmp_zip.unlink(missing_ok=True)


@router.callback_query(F.data.startswith("adm_cs_log:"))
async def cb_adm_cs_log(call: CallbackQuery) -> None:
    if not is_admin(call.from_user.id):
        return
    await safe_answer(call)
    hid = int(call.data.split(":", 1)[1])
    with get_db() as conn:
        row = conn.execute("SELECT * FROM hostings WHERE id = ?", (hid,)).fetchone()
    if not row:
        return
    log_txt = read_tail_log(Path(row["folder_path"]))
    await safe_edit_text(
        call,
        f"📜 <b>Client Log #{hid} — {html.escape(row['bot_name'])}</b>\n"
        f"<pre>{html.escape(log_txt)}</pre>",
        back_menu_kb(f"adm_cs_bot:{hid}", "Back", "back"),
    )


@router.callback_query(F.data.startswith("adm_cs_stop:"))
async def cb_adm_cs_stop(call: CallbackQuery) -> None:
    if not is_admin(call.from_user.id):
        return
    hid = int(call.data.split(":", 1)[1])
    stop_bot_process(hid, new_status="stopped")
    await safe_answer(call, "🔴 Stopped client bot.", show_alert=False)
    await cb_adm_cs_bot(call)


@router.callback_query(F.data.startswith("adm_cs_restart:"))
async def cb_adm_cs_restart(call: CallbackQuery) -> None:
    if not is_admin(call.from_user.id):
        return
    hid = int(call.data.split(":", 1)[1])
    stop_bot_process(hid, new_status="stopped")
    await asyncio.sleep(0.5)
    ok, msg = start_bot_process(hid)
    await safe_answer(call, f"Restart: {msg}", show_alert=not ok)
    await cb_adm_cs_bot(call)


# ---------- ADMIN: GROUP / CHANNEL LOGS ----------
@router.callback_query(F.data == "adm_log_chat")
async def cb_adm_log_chat(call: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(call.from_user.id):
        return
    await safe_answer(call)
    current = get_setting("log_chat_id") or "Not Set"
    await state.set_state(AdminStates.waiting_log_chat)
    await safe_edit_text(
        call,
        f"📣 <b>Group / Channel Notification</b>\n"
        f"• បច្ចុប្បន្ន: <code>{html.escape(current)}</code>\n\n"
        f"សូមផ្ញើ <b>Group/Channel ID</b> (ឧ. <code>-1001234567890</code> ឬ <code>@channel</code>) "
        f"ដើម្បីទទួលដំណឹងពេល User ចុះឈ្មោះ ដាក់លុយ ទិញកញ្ចប់ ឬដាក់ File Host។\n"
        f"<i>(ត្រូវដាក់ Bot ជា Admin ក្នុង Group/Channel ជាមុនសិន។ វាយ <code>off</code> ដើម្បីបិទ)</i>",
        back_menu_kb("admin_panel", "Back", "back"),
    )


@router.message(AdminStates.waiting_log_chat)
async def handle_adm_log_chat(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    txt = (message.text or "").strip()
    if txt.lower() == "off":
        set_setting("log_chat_id", "")
        await state.clear()
        await message.answer(
            "✅ បានបិទការផ្ញើដំណឹងទៅ Group / Channel ហើយ។",
            reply_markup=back_menu_kb("admin_panel", "Back", "back"),
        )
        return

    set_setting("log_chat_id", txt)
    await state.clear()
    await message.answer(
        f"✅ បានរក្សាទុក Group / Channel: <code>{html.escape(txt)}</code>",
        reply_markup=back_menu_kb("admin_panel", "Back", "back"),
    )


@router.callback_query(F.data == "adm_stats")
async def cb_adm_stats(call: CallbackQuery) -> None:
    if not is_admin(call.from_user.id):
        return
    await safe_answer(call)
    with get_db() as conn:
        total_users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        total_hostings = conn.execute("SELECT COUNT(*) FROM hostings").fetchone()[0]
        expired_hostings = conn.execute(
            "SELECT COUNT(*) FROM hostings WHERE status = 'expired'"
        ).fetchone()[0]
        total_rev = conn.execute("SELECT COALESCE(SUM(price), 0) FROM hostings").fetchone()[0]
    running_count = sum(1 for hid in list(RUNNING_PROCESSES) if is_process_running(hid))

    await safe_edit_text(
        call,
        f"📊 <b>Bot Statistics</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"• 👥 Total Users: <b>{total_users}</b>\n"
        f"• 🖥 Total Hostings: <b>{total_hostings}</b>\n"
        f"• 🟢 Running Bots: <b>{running_count}</b>\n"
        f"• ⌛ Expired Bots: <b>{expired_hostings}</b>\n"
        f"• 💵 Total Hosting Revenue: <b>${float(total_rev):.2f}</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━",
        back_menu_kb("admin_panel", "Back", "back"),
    )


@router.callback_query(F.data == "adm_broadcast")
async def cb_adm_broadcast(call: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(call.from_user.id):
        return
    await safe_answer(call)
    await state.set_state(AdminStates.waiting_broadcast)
    await safe_edit_text(
        call,
        "📢 <b>Broadcast Message</b>\n"
        "សូមផ្ញើសារ (<b>Voice / Text / Video / Photo / GIF / File</b>) ដែលអ្នកចង់ផ្សព្វផ្សាយទៅកាន់ User ទាំងអស់៖",
        back_menu_kb("admin_panel", "Back", "back"),
    )


@router.message(AdminStates.waiting_broadcast)
async def handle_adm_broadcast(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    await state.clear()
    with get_db() as conn:
        users = conn.execute("SELECT user_id FROM users").fetchall()

    sent = 0
    failed = 0
    status_msg = await message.answer(f"⏳ កំពុងផ្ញើទៅកាន់ {len(users)} users...")
    for u in users:
        try:
            await message.copy_to(chat_id=u["user_id"])
            sent += 1
        except Exception:
            failed += 1
        await asyncio.sleep(0.05)

    await status_msg.edit_text(
        f"✅ <b>Broadcast Complete!</b>\n• ជោគជ័យ: <b>{sent}</b>\n• បរាជ័យ: <b>{failed}</b>",
        reply_markup=back_menu_kb("admin_panel", "Back", "back"),
    )


@router.callback_query(F.data == "adm_deposit")
async def cb_adm_deposit(call: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(call.from_user.id):
        return
    await safe_answer(call)
    await state.set_state(AdminStates.waiting_deposit_user)
    await safe_edit_text(
        call,
        "💵 <b>Deposit User Money</b>\n"
        "សូមវាយតាមទម្រង់៖ <code>USER_ID AMOUNT</code> (ឧ. <code>8371081776 10</code>)",
        back_menu_kb("admin_panel", "Back", "back"),
    )


@router.message(AdminStates.waiting_deposit_user)
async def handle_adm_deposit(message: Message, state: FSMContext, bot: Bot) -> None:
    if not is_admin(message.from_user.id):
        return
    parts = (message.text or "").split()
    if len(parts) != 2 or not parts[0].isdigit():
        await message.answer("❌ ទម្រង់មិនត្រឹមត្រូវ! ឧទាហរណ៍: <code>8371081776 10</code>")
        return
    try:
        uid = int(parts[0])
        amt = float(parts[1])
    except ValueError:
        await message.answer("❌ ចំនួនទឹកប្រាក់មិនត្រឹមត្រូវ។")
        return

    new_bal = update_balance(uid, amt)
    await state.clear()
    await message.answer(
        f"✅ បានបន្ថែម <b>${amt:.2f}</b> ទៅ <code>{uid}</code> (Balance: ${new_bal:.2f})",
        reply_markup=back_menu_kb("admin_panel", "Back", "back"),
    )
    try:
        await bot.send_message(uid, f"💵 Admin បានបន្ថែមទឹកប្រាក់ <b>${amt:.2f}</b> ទៅគណនីរបស់អ្នក!")
    except Exception:
        pass


@router.callback_query(F.data == "adm_withdraw")
async def cb_adm_withdraw(call: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(call.from_user.id):
        return
    await safe_answer(call)
    await state.set_state(AdminStates.waiting_withdraw_user)
    await safe_edit_text(
        call,
        "💸 <b>Withdraw User Money</b>\n"
        "សូមវាយតាមទម្រង់៖ <code>USER_ID AMOUNT</code> (ឧ. <code>8371081776 5</code>)",
        back_menu_kb("admin_panel", "Back", "back"),
    )


@router.message(AdminStates.waiting_withdraw_user)
async def handle_adm_withdraw(message: Message, state: FSMContext, bot: Bot) -> None:
    if not is_admin(message.from_user.id):
        return
    parts = (message.text or "").split()
    if len(parts) != 2 or not parts[0].isdigit():
        await message.answer("❌ ទម្រង់មិនត្រឹមត្រូវ! ឧទាហរណ៍: <code>8371081776 5</code>")
        return
    try:
        uid = int(parts[0])
        amt = float(parts[1])
    except ValueError:
        await message.answer("❌ ចំនួនទឹកប្រាក់មិនត្រឹមត្រូវ។")
        return

    new_bal = update_balance(uid, -amt)
    await state.clear()
    await message.answer(
        f"✅ បានដក <b>${amt:.2f}</b> ពី <code>{uid}</code> (Balance: ${new_bal:.2f})",
        reply_markup=back_menu_kb("admin_panel", "Back", "back"),
    )
    try:
        await bot.send_message(uid, f"💸 Admin បានដកទឹកប្រាក់ <b>${amt:.2f}</b> ពីគណនីរបស់អ្នក!")
    except Exception:
        pass


@router.callback_query(F.data == "adm_all_hosting")
async def cb_adm_all_hosting(call: CallbackQuery) -> None:
    if not is_admin(call.from_user.id):
        return
    await safe_answer(call)
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM hostings ORDER BY id DESC LIMIT 20").fetchall()

    if not rows:
        txt = "🖥 <b>All Hosting</b>\nមិនទាន់មាន Hosting នៅឡើយទេ។"
    else:
        lines = ["🖥 <b>View All Hosting (Latest 20)</b>", "━━━━━━━━━━━━━━━━━━━━"]
        for r in rows:
            running = is_process_running(r["id"])
            st = "🟢" if running else ("⌛" if r["status"] == "expired" else "🔴")
            lines.append(
                f"{st} #{r['id']} <b>{html.escape(r['bot_name'])}</b> ({html.escape(r['bot_username'])}) | "
                f"User: <code>{r['user_id']}</code> | Exp: <code>{r['expires_at']}</code>"
            )
        txt = "\n".join(lines)

    await safe_edit_text(call, txt, back_menu_kb("admin_panel", "Back", "back"))


# ==========================================
# BACKGROUND AUTO-EXPIRY WATCHER
# ==========================================
async def expiry_watcher(bot: Bot) -> None:
    while True:
        try:
            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            with get_db() as conn:
                expired = conn.execute(
                    "SELECT * FROM hostings WHERE status != 'expired' AND expires_at <= ?",
                    (now_str,),
                ).fetchall()

            for row in expired:
                stop_bot_process(row["id"], new_status="expired")
                try:
                    await bot.send_message(
                        row["user_id"],
                        f"⌛ <b>Hosting Expired!</b>\n"
                        f"Bot <b>{html.escape(row['bot_name'])}</b> ({html.escape(row['bot_username'])}) "
                        f"បានផុតកំណត់ ហើយត្រូវបានបិទដោយស្វ័យប្រវត្តិ។\n"
                        f"អ្នកអាចចុច <b>My Hosting -> Renew Bot process</b> ដើម្បីបន្តសុពលភាព!",
                    )
                except Exception:
                    pass
        except Exception as exc:
            logger.error("Expiry watcher error: %s", exc)
        await asyncio.sleep(30)



# ==============================================================================
# COAT SHOP (3 FULL READABLE BOT CODEBASES + DISCOUNT SYSTEM)
# ==============================================================================

# ------------------------------------------------------------------------------
# 1) BOT TOPUP TEMPLATE (code_topup_vip.py)
# ------------------------------------------------------------------------------
COAT_TEMPLATE_TOPUP = ('''
import asyncio
import sqlite3
import logging
import time
import aiohttp
import json
import os
import contextvars
from datetime import datetime
from io import BytesIO

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import (
    Message, CallbackQuery, ReplyKeyboardMarkup, KeyboardButton,
    InlineKeyboardMarkup, InlineKeyboardButton, BufferedInputFile, ReplyKeyboardRemove
)
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

# =====================================================================
# [ កំណត់រចនាសម្ព័ន្ធទូទៅ ]
# =====================================================================
BOT_TOKEN = "8316333314:AAGNfkbnyQy5AZOBAmzQL6REbkZBPrNjm5M"
ADMIN_ID = 7708363434

logging.basicConfig(level=logging.INFO)
bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()

_ctx_db_path: contextvars.ContextVar[str] = contextvars.ContextVar("ctx_db_path", default="topup_system.db")
_ctx_admin_id: contextvars.ContextVar[int] = contextvars.ContextVar("ctx_admin_id", default=ADMIN_ID)
_ctx_is_clone: contextvars.ContextVar[bool] = contextvars.ContextVar("ctx_is_clone", default=False)
_bot_configs: dict[int, tuple[str, int, bool]] = {}
_clone_tasks: dict[int, asyncio.Task] = {}

def get_admin_id() -> int:
    return _ctx_admin_id.get()

@dp.update.outer_middleware()
async def _clone_context_middleware(handler, event, data):
    b = data.get("bot")
    if b and b.id in _bot_configs:
        db_p, adm_id, is_cl = _bot_configs[b.id]
        t1 = _ctx_db_path.set(db_p)
        t2 = _ctx_admin_id.set(adm_id)
        t3 = _ctx_is_clone.set(is_cl)
        try:
            return await handler(event, data)
        finally:
            _ctx_db_path.reset(t1)
            _ctx_admin_id.reset(t2)
            _ctx_is_clone.reset(t3)
    return await handler(event, data)

# =====================================================================
# [ DATABASE ]
# =====================================================================
def init_db():
    init_db_for("topup_system.db", ADMIN_ID, is_clone=False)

def init_db_for(db_path: str, admin_id: int, is_clone: bool = False):
    parent_dir = os.path.dirname(db_path)
    if parent_dir:
        os.makedirs(parent_dir, exist_ok=True)
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY, 
        balance REAL DEFAULT 0, 
        is_admin INTEGER DEFAULT 0, 
        name TEXT,
        total_spent REAL DEFAULT 0,
        total_orders INTEGER DEFAULT 0,
        last_order_date TEXT,
        is_premium INTEGER DEFAULT 0
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS games (
        id INTEGER PRIMARY KEY AUTOINCREMENT, 
        name TEXT, 
        game_code TEXT, 
        emoji_id TEXT,
        id_label TEXT,
        server_label TEXT
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS packages (
        id INTEGER PRIMARY KEY AUTOINCREMENT, 
        game_id INTEGER, 
        name TEXT, 
        product_code TEXT, 
        price REAL, 
        emoji_id TEXT,
        tag TEXT
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS deposits (
        id INTEGER PRIMARY KEY AUTOINCREMENT, 
        user_id INTEGER, 
        amount REAL, 
        ref_id TEXT, 
        status TEXT
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT, 
        user_id INTEGER, 
        game TEXT, 
        pack TEXT, 
        price REAL, 
        status TEXT, 
        ref_id TEXT, 
        date TEXT
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY, 
        value TEXT
    )""")

    try: c.execute("ALTER TABLE users ADD COLUMN total_spent REAL DEFAULT 0")
    except: pass
    try: c.execute("ALTER TABLE users ADD COLUMN total_orders INTEGER DEFAULT 0")
    except: pass
    try: c.execute("ALTER TABLE users ADD COLUMN last_order_date TEXT")
    except: pass
    try: c.execute("ALTER TABLE users ADD COLUMN is_premium INTEGER DEFAULT 0")
    except: pass
    try: c.execute("ALTER TABLE games ADD COLUMN id_label TEXT")
    except: pass
    try: c.execute("ALTER TABLE games ADD COLUMN server_label TEXT")
    except: pass
    try: c.execute("ALTER TABLE packages ADD COLUMN tag TEXT")
    except: pass

    if not is_clone:
        c.execute("""CREATE TABLE IF NOT EXISTS cloned_bots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            bot_id INTEGER UNIQUE,
            username TEXT,
            token TEXT,
            admin_id INTEGER,
            db_path TEXT,
            is_active INTEGER DEFAULT 1,
            created_at TEXT
        )""")

    c.execute('INSERT OR IGNORE INTO users (id, is_admin, name) VALUES (?, 1, "Admin")', (admin_id,))
    c.execute('UPDATE users SET is_admin=1 WHERE id=?', (admin_id,))

    # Settings សម្រាប់ TOPUP API (khmer-topup.com) តាម api URL.py
    c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES ("topup_api", "https://khmer-topup.com/api/v1")')
    if not is_clone:
        c.execute('INSERT OR REPLACE INTO settings (key, value) VALUES ("topup_api", "https://khmer-topup.com/api/v1")')
        c.execute('INSERT OR REPLACE INTO settings (key, value) VALUES ("topup_key", "kt_92a981610e7ba1ebb35447447057406ab8ce1536")')
        c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES ("vng_api", "https://www.vngzz2game.site/api/v1")')
        c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES ("vng_key", "pwrUNoXbvETmidNt8DbF6jAsVJXqPY4W")')
    else:
        c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES ("topup_key", "")')
        c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES ("vng_api", "https://www.vngzz2game.site/api/v1")')
        c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES ("vng_key", "")')

    # Settings សម្រាប់ ABA PAYMENT (Khmer System) តាម bot.py
    c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES ("aba_base_url", "https://khmer-system.com")')
    c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES ("aba_create_url", "https://khmer-system.com/aba-api/generate-qr")')
    c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES ("aba_check_url", "https://khmer-system.com/aba-api/check-payment")')
    c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES ("aba_api_key", "")')
    c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES ("aba_merchant_id", "")')
    c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES ("aba_pay_enabled", "1")')

    c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES ("profit_margin", "0")')
    c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES ("static_qr_file_id", "")')
    c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES ("static_qr_enabled", "1")')
    c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES ("maintenance_mode", "0")')
    c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES ("maintenance_text", "ប្រព័ន្ធកំពុងស្ថិតក្នុងការជួសជុល និងថែទាំបណ្ដោះអាសន្ន។ សូមអភ័យទោសចំពោះការរំខាន។")')
    c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES ("start_text", "")')
    c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES ("start_media_id", "")')
    c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES ("start_media_type", "")')

    conn.commit()
    conn.close()

def db_query(query, params=(), fetch=False, fetchall=False, db_path=None):
    conn = sqlite3.connect(db_path or _ctx_db_path.get())
    c = conn.cursor()
    c.execute(query, params)
    if fetchall: res = c.fetchall()
    elif fetch: res = c.fetchone()
    else:
        conn.commit()
        res = c.lastrowid
    conn.close()
    return res

init_db()

def get_setting(key):
    res = db_query("SELECT value FROM settings WHERE key=?", (key,), fetch=True)
    return res[0] if res else ""

def set_setting(key, value):
    db_query("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, str(value)))

def is_user_admin(uid: int) -> bool:
    if uid == get_admin_id():
        return True
    res = db_query("SELECT is_admin FROM users WHERE id=?", (uid,), fetch=True)
    return bool(res and res[0] == 1)

def check_maintenance(uid: int) -> bool:
    if is_user_admin(uid):
        return False
    return get_setting("maintenance_mode") == "1"

# =====================================================================
# [ EMOJI PREMIUM & STYLE COLOR KEYBOARDS ]
# =====================================================================
def pemoji(emoji_id: str, fallback: str = "✨") -> str:
    """បង្ហាញ Custom Premium Animated Emoji ក្នុងអត្ថបទ Message"""
    if emoji_id:
        return f"<tg-emoji emoji-id='{emoji_id}'>{fallback}</tg-emoji>"
    return fallback

def IBtn(text, callback_data, style="primary", icon_custom_emoji_id=None):
    """ប៊ូតុង InlineKeyboard ជាមួយ Style Color (primary, success, danger) និង Emoji Premium"""
    btn = InlineKeyboardButton(text=text, callback_data=callback_data)
    if style: object.__setattr__(btn, 'style', style)
    if icon_custom_emoji_id:
        object.__setattr__(btn, 'icon_custom_emoji_id', str(icon_custom_emoji_id))
    return btn

def RBtn(text, style="primary", icon_custom_emoji_id=None):
    """ប៊ូតុង ReplyKeyboard ជាមួយ Style Color (primary, success, danger) និង Emoji Premium"""
    btn = KeyboardButton(text=text)
    if style: object.__setattr__(btn, 'style', style)
    if icon_custom_emoji_id:
        object.__setattr__(btn, 'icon_custom_emoji_id', str(icon_custom_emoji_id))
    return btn

CUSTOM_EMOJI_BUTTONS = [
    ("btn_account", "គណនី", "5458585579866307689"),
    ("btn_deposit", "បព្ចូាលលុយ", "6001434068435079689"),
    ("btn_topup", "ថប់អាប់ហ្គេម", "5427168083074628963"),
    ("btn_orders", "ការបព្ជាទិញ", "5884479287171485878"),
    ("btn_ticket", "សំបុត្រ", "5418010521309815154"),
    ("btn_top_buyers", "កំពូលអ្នកទិញ", "6194737030165959506"),
    ("btn_admin_panel", "ADMIN PANEL", "5895592588064328942"),
    ("btn_ord_all", "All (Orders)", "6154222749691679144"),
    ("btn_ord_pending", "Pending", "5386367538735104399"),
    ("btn_ord_completed", "Completed", "6023773095284707791"),
    ("btn_ord_failed", "Failed", "6176808917549453468"),
    ("btn_ord_canceled", "Canceled", "6176808917549453468"),
    ("btn_ord_search", "Search Ordes", "5445023138297447592"),
    ("btn_ord_dep_hist", "ប្រវត្តិការបព្ចូាលលុយ", "6023773095284707791"),
    ("btn_ord_back", "ត្រលប់ (Orders)", "6071034593287345457"),
    ("btn_tk_owner", "ធ្ញើសារទៅ Owner", "5335054400513649848"),
    ("btn_tk_diamond", "Diamon អត់ដំណើការ", "6176808917549453468"),
    ("btn_tk_money", "ដាក់លុយអត់ចូល", "6176808917549453468"),
    ("btn_tk_back", "Back To Menu", "5253997076169115797"),
    ("btn_page_prev", "ថយទំព័រវិញ", "6071034593287345457"),
    ("btn_page_next", "ទំព័រមួយទៀត", "6071226041454564573"),
    ("btn_inline_back", "ត្រលប់ (Game/Pack)", "5253997076169115797"),
    ("btn_confirm_buy", "យល់ព្រមទិញ", "6023773095284707791"),
    ("btn_cancel_buy", "មិនយល់ព្រមទិញ", "5253997076169115797"),
    ("btn_reenter_id", "វាយបញ្ចូល ID ម្ដងទៀត", ""),
    ("btn_khqr_pay", "បង់ប្រាក់ KHQR", "6314519407443845610"),
    ("btn_default_pack", "កញ្ចប់ហ្គេម (Packages)", "5427168083074628963"),
]

def get_btn_emoji(key: str, default_id: str = "") -> str | None:
    custom = get_setting(f"ce_{key}")
    if custom and str(custom).strip():
        return str(custom).strip()
    return default_id if default_id else None


def calc_price(base_price: float) -> float:
    try:
        pct = float(get_setting("profit_margin") or 0)
        if pct <= 0:
            return float(base_price)
        return float(base_price) * (1.0 + (pct / 100.0))
    except Exception:
        return float(base_price)

# =====================================================================
# [ ពិនិត្យ PLAYER ID ឆ្លាតវៃ និងលឿនរហ័ស (FAST PARALLEL CHECK) ]
# =====================================================================
def get_topup_headers():
    default_key = "" if _ctx_is_clone.get() else "kt_92a981610e7ba1ebb35447447057406ab8ce1536"
    key = get_setting("topup_key") or default_key
    return {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "Accept": "application/json"
    }

async def _check_single_vng(session, base_url, api_key, game, pid, zid):
    try:
        headers = {"X-API-Key": api_key, "User-Agent": "Mozilla/5.0", "Accept": "application/json"}
        params = {"game": str(game).strip(), "userid": str(pid).strip()}
        if zid and str(zid).strip():
            params["zoneid"] = str(zid).strip()
        async with session.get(f"{base_url}/game/check_id", params=params, headers=headers, timeout=aiohttp.ClientTimeout(total=4)) as resp:
            text = await resp.text()
            try: data = json.loads(text)
            except: return None
            if isinstance(data, dict):
                if data.get("valid") is True or str(data.get("status", "")).upper() in ["APPROVED", "SUCCESS"]:
                    uname = data.get("username") or data.get("name") or data.get("nickname")
                    if uname:
                        return str(uname).strip()
    except: pass
    return None

async def _check_single_kt(session, base_url, token, slug, pid, zid):
    try:
        headers = {"Authorization": f"Bearer {token}", "User-Agent": "Mozilla/5.0", "Accept": "application/json"}
        params = {"slug": str(slug).strip(), "player_id": str(pid).strip()}
        if zid and str(zid).strip():
            params["server_id"] = str(zid).strip()
        async with session.get(f"{base_url}/check", params=params, headers=headers, timeout=aiohttp.ClientTimeout(total=4)) as resp:
            text = await resp.text()
            try: data = json.loads(text)
            except: return None
            if isinstance(data, dict):
                if data.get("result") == "valid" or data.get("nickname"):
                    uname = data.get("nickname") or data.get("username") or data.get("name")
                    if uname:
                        return str(uname).strip()
    except: pass
    return None

# ឆែក Player ID លឿនបំផុតក្នុងរង្វង់ 1-2 វិនាទី គាំទ្រទាំង Free Fire (គ្រប់ server) និង Mobile Legends
async def api_topup_check_player(slug, player_id, server_id=None):
    clean_slug = str(slug or "").strip().lower()
    clean_pid = str(player_id or "").strip()
    clean_zid = str(server_id or "").strip()

    # សម្អាតចោលពាក្យ Menu ជៀសវាងការច្រឡំ Zone ID
    menu_words = ["admin panel", "គណនី", "ថប់អាប់ហ្គេម", "ការបព្ជាទិញ", "សំបុត្រ", "កំពូលអ្នកទិញ", "បព្ចូាលលុយ", "ត្រលប់", "none", "null"]
    if clean_zid.lower() in menu_words:
        clean_zid = ""

    if not clean_pid:
        return {"result": "invalid"}

    # បង្កើតបញ្ជីឈ្មោះ Game Code ដើម្បីស្វែងរកគ្រប់ Server
    slug_candidates = [clean_slug]
    if "free" in clean_slug:
        slug_candidates = ["freefire_sgmy", "freefire", "free-fire", "freefire_tw", "freefire_taiwan", "free-fire-global", clean_slug]
    elif "mobile" in clean_slug or "mlbb" in clean_slug:
        slug_candidates = ["mobile-legends", "mlbb", "mobile_legends", "mobile_legends_cambodia", clean_slug]
    elif "pubg" in clean_slug:
        slug_candidates = ["pubg-mobile", "pubgm", "pubg_mobile", clean_slug]
    elif "hok" in clean_slug or "honor" in clean_slug:
        slug_candidates = ["honor-of-kings", "hok", "honor_of_kings", clean_slug]

    seen = set()
    unique_slugs = [s for s in slug_candidates if not (s in seen or seen.add(s))]

    kt_api = (get_setting("topup_api") or "https://khmer-topup.com/api/v1").rstrip("/")
    kt_key = get_setting("topup_key") or ("" if _ctx_is_clone.get() else "kt_92a981610e7ba1ebb35447447057406ab8ce1536")

    vng_api = (get_setting("vng_api") or "https://www.vngzz2game.site/api/v1").rstrip("/")
    vng_key = get_setting("vng_key") or ("" if _ctx_is_clone.get() else "pwrUNoXbvETmidNt8DbF6jAsVJXqPY4W")

    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5)) as session:
        tasks = []
        for s in unique_slugs[:4]:
            tasks.append(_check_single_vng(session, vng_api, vng_key, s, clean_pid, clean_zid))
            if clean_zid:
                tasks.append(_check_single_vng(session, vng_api, vng_key, s, clean_pid, ""))
            tasks.append(_check_single_kt(session, kt_api, kt_key, s, clean_pid, clean_zid))
            if clean_zid:
                tasks.append(_check_single_kt(session, kt_api, kt_key, s, clean_pid, ""))

        results = await asyncio.gather(*tasks, return_exceptions=True)
        for res in results:
            if isinstance(res, str) and res.strip():
                return {"result": "valid", "nickname": res.strip()}

    return {"result": "unverified"}

async def api_topup_me():
    base = (get_setting("topup_api") or "https://khmer-topup.com/api/v1").rstrip("/")
    headers = get_topup_headers()
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
            async with session.get(f"{base}/me", headers=headers) as resp:
                text = await resp.text()
                try: return json.loads(text)
                except: return await resp.json(content_type=None)
    except Exception as e:
        logging.error(f"API Topup Me Error: {e}")
    return None

async def api_topup_get_games():
    base = (get_setting("topup_api") or "https://khmer-topup.com/api/v1").rstrip("/")
    headers = get_topup_headers()
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as session:
            async with session.get(f"{base}/games", headers=headers) as resp:
                text = await resp.text()
                try: return json.loads(text)
                except: return await resp.json(content_type=None)
    except Exception as e:
        logging.error(f"API Topup Get Games Error: {e}")
    return None

async def api_topup_create_order(package_id, player_id, reference, server_id=None):
    base = (get_setting("topup_api") or "https://khmer-topup.com/api/v1").rstrip("/")
    headers = get_topup_headers()
    payload = {
        "package_id": int(package_id),
        "player_id": str(player_id).strip(),
        "reference": str(reference).strip()
    }
    if server_id and str(server_id).strip():
        payload["server_id"] = str(server_id).strip()

    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as session:
            async with session.post(f"{base}/orders", json=payload, headers=headers) as resp:
                text = await resp.text()
                try: return json.loads(text)
                except: return {"status": "error", "message": text[:500]}
    except Exception as e:
        logging.error(f"API Topup Create Order Error: {e}")
    return None

async def api_topup_get_order(order_code):
    base = (get_setting("topup_api") or "https://khmer-topup.com/api/v1").rstrip("/")
    headers = get_topup_headers()
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
            async with session.get(f"{base}/orders/{order_code}", headers=headers) as resp:
                text = await resp.text()
                try: return json.loads(text)
                except: return None
    except Exception as e:
        logging.error(f"API Topup Get Order Error: {e}")
    return None

# =====================================================================
# [ ABA PAYMENT (Khmer System) ]
# =====================================================================
_active_deposits: dict[int, dict] = {}

async def api_aba_generate_qr(amount, username):
    create_url = get_setting("aba_create_url") or "https://khmer-system.com/aba-api/generate-qr"
    api_key = get_setting("aba_api_key")
    merchant_id = get_setting("aba_merchant_id")

    payload = {
        "api_key": api_key,
        "merchant_id": merchant_id,
        "username": str(username or "user")[:64],
        "amount": round(float(amount), 2)
    }
    headers = {"Content-Type": "application/json", "Accept": "application/json"}

    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=25)) as session:
            async with session.post(create_url, json=payload, headers=headers) as resp:
                text = await resp.text()
                try: data = json.loads(text)
                except: data = await resp.json(content_type=None)
                if isinstance(data, dict) and (data.get("ok") or data.get("payment_id") or (data.get("data") or {}).get("payment_id")):
                    return data
                return None
    except Exception as e:
        logging.error(f"ABA Generate QR Exception: {e}")
    return None

async def api_aba_check_paid(payment_id):
    if not payment_id:
        return False
    check_url = get_setting("aba_check_url") or "https://khmer-system.com/aba-api/check-payment"
    api_key = get_setting("aba_api_key")
    merchant_id = get_setting("aba_merchant_id")

    payload = {
        "api_key": api_key,
        "merchant_id": merchant_id,
        "payment_id": str(payment_id)
    }
    headers = {"Content-Type": "application/json", "Accept": "application/json"}

    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as session:
            async with session.post(check_url, json=payload, headers=headers) as resp:
                text = await resp.text()
                try: data = json.loads(text)
                except: data = await resp.json(content_type=None)

                if isinstance(data, dict):
                    d = data.get("data") if isinstance(data.get("data"), dict) else {}
                    st = str(data.get("status") or data.get("payment_status") or d.get("status") or d.get("payment_status") or "").strip().upper()
                    if st in ("PAID", "SUCCESS", "COMPLETED", "APPROVED", "CONFIRMED"):
                        return True
                    if data.get("paid") is True or d.get("paid") is True:
                        return True
    except Exception as e:
        logging.error(f"ABA Check Paid Exception: {e}")
    return False

def extract_aba_fields(data: dict):
    d = data.get("data") if isinstance(data.get("data"), dict) else {}
    payment_id = data.get("payment_id") or d.get("payment_id") or data.get("id")
    qr_image = data.get("qr_image") or data.get("card_image") or data.get("image") or d.get("qr_image") or d.get("card_image")
    pay_url = data.get("pay_url") or data.get("checkout_url") or d.get("pay_url")
    return payment_id, qr_image, pay_url

async def poll_aba_payment_loop(bot: Bot, uid: int, chat_id: int, amount: float, payment_id: str, msg_id: int, max_minutes: int = 5, db_path: str = "topup_system.db", admin_id: int = ADMIN_ID):
    t1 = _ctx_db_path.set(db_path)
    t2 = _ctx_admin_id.set(admin_id)
    dep_key = (db_path, uid)
    try:
        deadline = time.time() + (max_minutes * 60)
        while time.time() < deadline:
            await asyncio.sleep(8)
            is_paid = await api_aba_check_paid(payment_id)
            if is_paid:
                dep = db_query("SELECT status FROM deposits WHERE ref_id=?", (str(payment_id),), fetch=True)
                if dep and dep[0] == "PAID":
                    return
                db_query("UPDATE deposits SET status='PAID' WHERE ref_id=?", (str(payment_id),))
                db_query("UPDATE users SET balance=balance+? WHERE id=?", (amount, uid))
                u = db_query("SELECT balance FROM users WHERE id=?", (uid,), fetch=True)
                new_bal = u[0] if u else amount

                try: await bot.delete_message(chat_id, msg_id)
                except: pass

                text = (f"{pemoji('6023773095284707791', '✅')} <b>ការទូទាត់ទទួលបានជោគជ័យ!</b>\\n\\n"
                        f"{pemoji('6001434068435079689', '💰')} ប្រាក់បញ្ចូល : <b>${amount:.2f}</b>\\n"
                        f"{pemoji('5458585579866307689', '👤')} សមតុល្យថ្មី : <b>${new_bal:.2f}</b>\\n\\n"
                        f"សូមអរគុណបងដែលបានប្រើប្រាស់សេវាកម្មរបស់យើងខ្ញុំ!")
                await bot.send_message(uid, text)

                if admin_id:
                    try:
                        await bot.send_message(
                            admin_id,
                            f"{pemoji('6001434068435079689', '💰')} <b>Auto Deposit (ABA)</b>\\nUser: <code>{uid}</code>\\nAmount: <b>${amount:.2f}</b>\\nRef: <code>{payment_id}</code>"
                        )
                    except: pass
                return

        db_query("UPDATE deposits SET status='EXPIRED' WHERE ref_id=? AND status='PENDING'", (str(payment_id),))
        try:
            await bot.delete_message(chat_id, msg_id)
            await bot.send_message(chat_id, f"{pemoji('6176808917549453468', '❌')} QR Code ផុតកំណត់ ឬមិនទាន់បានបង់ប្រាក់។ សូមបញ្ចូលម្ដងទៀត។")
        except: pass
    finally:
        _active_deposits.pop(dep_key, None)
        _ctx_db_path.reset(t1)
        _ctx_admin_id.reset(t2)

# =====================================================================
# [ STATES (FSM) ]
# =====================================================================
class FlowState(StatesGroup):
    dep_amount = State()
    wait_for_slip = State()
    topup_pid = State()
    topup_zone = State()
    check_order_id = State()
    ticket_msg = State()
    ticket_diamond = State()
    ticket_money = State()

class AdminState(StatesGroup):
    add_game_code = State()
    edit_pack_price = State()
    set_profit = State()
    edit_start_text = State()
    edit_start_media = State()
    bc_msg = State()
    bal_uid = State()
    bal_amt = State()
    rem_bal_uid = State()
    rem_bal_amt = State()
    set_topup_key = State()
    set_aba_key = State()
    set_aba_merchant = State()
    set_maintenance_text = State()
    add_adm_uid = State()
    static_qr_img = State()
    reply_ticket_uid = State()
    set_custom_emoji = State()
    clone_token = State()
    clone_admin_id = State()

# =====================================================================
# [ KEYBOARDS ជាមួយ STYLE COLOR ពេញលេញ ]
# =====================================================================
def main_menu(uid):
    is_admin = is_user_admin(uid)
    kb = [
        [
            RBtn("គណនី", style="primary", icon_custom_emoji_id=get_btn_emoji("btn_account", "5458585579866307689")),
            RBtn("បព្ចូាលលុយ", style="success", icon_custom_emoji_id=get_btn_emoji("btn_deposit", "6001434068435079689"))
        ],
        [
            RBtn("ថប់អាប់ហ្គេម", style=None, icon_custom_emoji_id=get_btn_emoji("btn_topup", "5427168083074628963")),
            RBtn("ការបព្ជាទិញ", style=None, icon_custom_emoji_id=get_btn_emoji("btn_orders", "5884479287171485878"))
        ],
        [
            RBtn("សំបុត្រ", style=None, icon_custom_emoji_id=get_btn_emoji("btn_ticket", "5418010521309815154")),
            RBtn("កំពូលអ្នកទិញ", style=None, icon_custom_emoji_id=get_btn_emoji("btn_top_buyers", "6194737030165959506"))
        ]
    ]
    if is_admin:
        kb.append([
            RBtn("ADMIN PANEL", style=None, icon_custom_emoji_id=get_btn_emoji("btn_admin_panel", "5895592588064328942"))
        ])
    return ReplyKeyboardMarkup(keyboard=kb, resize_keyboard=True)

def orders_menu():
    kb = [
        [
            RBtn("All", style="primary", icon_custom_emoji_id=get_btn_emoji("btn_ord_all", "6154222749691679144")),
            RBtn("Pending", style="primary", icon_custom_emoji_id=get_btn_emoji("btn_ord_pending", "5386367538735104399"))
        ],
        [
            RBtn("Completed", style="success", icon_custom_emoji_id=get_btn_emoji("btn_ord_completed", "6023773095284707791")),
            RBtn("Failed", style="danger", icon_custom_emoji_id=get_btn_emoji("btn_ord_failed", "6176808917549453468"))
        ],
        [
            RBtn("Canceled", style="danger", icon_custom_emoji_id=get_btn_emoji("btn_ord_canceled", "6176808917549453468")),
            RBtn("Search Ordes", style="primary", icon_custom_emoji_id=get_btn_emoji("btn_ord_search", "5445023138297447592"))
        ],
        [
            RBtn("ប្រវត្តិការបព្ចូាលលុយ", style="success", icon_custom_emoji_id=get_btn_emoji("btn_ord_dep_hist", "6023773095284707791")),
            RBtn("ត្រលប់", style="danger", icon_custom_emoji_id=get_btn_emoji("btn_ord_back", "6071034593287345457"))
        ]
    ]
    return ReplyKeyboardMarkup(keyboard=kb, resize_keyboard=True)

def ticket_menu():
    kb = [
        [RBtn("ធ្ញើសារទៅ Owner", style="primary", icon_custom_emoji_id=get_btn_emoji("btn_tk_owner", "5335054400513649848"))],
        [RBtn("Diamon អត់ដំណើការ", style="danger", icon_custom_emoji_id=get_btn_emoji("btn_tk_diamond", "6176808917549453468"))],
        [RBtn("ដាក់លុយអត់ចូល", style="danger", icon_custom_emoji_id=get_btn_emoji("btn_tk_money", "6176808917549453468"))],
        [RBtn("Back To Menu", style="primary", icon_custom_emoji_id=get_btn_emoji("btn_tk_back", "5253997076169115797"))]
    ]
    return ReplyKeyboardMarkup(keyboard=kb, resize_keyboard=True)

def get_pagination_kb(items, page, prefix, back_cb, items_per_page=8):
    total_pages = max(1, (len(items) + items_per_page - 1) // items_per_page)
    page = max(0, min(page, total_pages - 1))
    start = page * items_per_page
    end = start + items_per_page
    page_items = items[start:end]

    kb = []
    for item in page_items:
        if len(item) == 4:
            price = calc_price(item[3])
            pkg_emoji = item[2] if item[2] else get_btn_emoji("btn_default_pack", "5427168083074628963")
            kb.append([
                IBtn(f"{item[1]} - ${price:.2f}", f"{prefix}_{item[0]}", style=None, icon_custom_emoji_id=pkg_emoji)
            ])
        else:
            game_emoji = item[2] if item[2] else "6131808852972144634"
            kb.append([
                IBtn(item[1], f"{prefix}_{item[0]}", style=None, icon_custom_emoji_id=game_emoji)
            ])

    prev_cb = f"page_{prefix}_{page-1}" if page > 0 else "noop_prev"
    next_cb = f"page_{prefix}_{page+1}" if (page + 1) < total_pages else "noop_next"
    nav_row = [
        IBtn("⬅️", prev_cb, style=None),
        IBtn(f"{page + 1}/{total_pages}", "noop_page", style=None),
        IBtn("➡️", next_cb, style=None)
    ]
    kb.append(nav_row)

    if back_cb:
        kb.append([
            IBtn("ត្រលប់", back_cb, style=None, icon_custom_emoji_id=get_btn_emoji("btn_inline_back", "5253997076169115797"))
        ])
    return InlineKeyboardMarkup(inline_keyboard=kb)

def admin_menu_kb():
    kb = [
        [
            IBtn("Add Game", "adm_add_game", style=None, icon_custom_emoji_id="6131808852972144634"),
            IBtn("Edit Price", "adm_edit_price", style=None, icon_custom_emoji_id="5458382591121964689")
        ],
        [
            IBtn("ដាក់ប្រាក់ចំណេញ (%)", "adm_set_profit", style=None, icon_custom_emoji_id="5397916757333654639"),
            IBtn("Delete Game", "adm_del_game", style=None, icon_custom_emoji_id="5258130763148172425")
        ],
        [
            IBtn("Start and How to buy", "adm_start_settings", style=None, icon_custom_emoji_id="5258331647358540449"),
            IBtn("គ្រប់គ្រងទូទៅ", "adm_general_menu", style=None, icon_custom_emoji_id="5444869180899752137")
        ],
        [
            IBtn("Payment ABA", "adm_payment_aba", style=None, icon_custom_emoji_id="6138932923815960721"),
            IBtn("គ្រុបគ្រង ( អេតមីន )", "adm_admin", style=None, icon_custom_emoji_id="5895592588064328942")
        ],
        [
            IBtn("🎨 Custom Emoji", "adm_custom_emoji", style=None)
        ]
    ]
    if not _ctx_is_clone.get():
        kb[-1].append(IBtn("Clone", "adm_clone_menu", style=None, icon_custom_emoji_id="5445163772706582819"))
    return InlineKeyboardMarkup(inline_keyboard=kb)

# =====================================================================
# [ START & គណនី ]
# =====================================================================
@dp.message(Command("cancel"))
async def cancel_handler(msg: Message, state: FSMContext):
    cur_state = await state.get_state()
    if cur_state:
        await state.clear()
        await msg.answer("បានបោះបង់ប្រតិបត្តិការ!", reply_markup=main_menu(msg.from_user.id))

@dp.message(CommandStart())
async def start_cmd(msg: Message, state: FSMContext):
    await state.clear()
    uid = msg.from_user.id

    if check_maintenance(uid):
        mtn_text = get_setting("maintenance_text") or "ប្រព័ន្ធកំពុងស្ថិតក្នុងការជួសជុល និងថែទាំបណ្ដោះអាសន្ន។ សូមអភ័យទោសចំពោះការរំខាន។"
        return await msg.answer(mtn_text)

    db_query("INSERT OR IGNORE INTO users (id, name) VALUES (?, ?)", (uid, msg.from_user.full_name))

    custom_start = get_setting("start_text")
    if custom_start:
        text = custom_start.replace("{name}", msg.from_user.first_name or "").replace("{full_name}", msg.from_user.full_name or "")
    else:
        text = (f"{pemoji('5458904472598095631', '👋')} សួរស្ដីបង {msg.from_user.full_name} !\\n\\n"
                f"{pemoji('6073244216522186277', '🤖')} សូមស្វារគមន៍បងមកកាន់ប្រព័ន្វ Topup Game ដោយស្វ័យប្រវត្តិ\\n"
                f"{pemoji('6071226041454564573', '👇')} សូមបងចុចបូតុងខាងក្រោមបានណា {pemoji('5231102735817918643', '🎮')}")

    media_id = get_setting("start_media_id")
    media_type = get_setting("start_media_type")

    if media_id:
        try:
            if media_type == "photo":
                return await msg.answer_photo(media_id, caption=text, reply_markup=main_menu(uid))
            elif media_type == "video":
                return await msg.answer_video(media_id, caption=text, reply_markup=main_menu(uid))
            elif media_type == "animation":
                return await msg.answer_animation(media_id, caption=text, reply_markup=main_menu(uid))
        except Exception as e:
            logging.error(f"Error sending start media: {e}")

    await msg.answer(text, reply_markup=main_menu(uid))

@dp.message(F.text == "គណនី")
async def acc_info(msg: Message):
    if check_maintenance(msg.from_user.id):
        return await msg.answer(get_setting("maintenance_text"))

    u = db_query("SELECT balance, total_orders FROM users WHERE id=?", (msg.from_user.id,), fetch=True)
    bal = u[0] if u else 0.0
    orders = u[1] if u else 0
    text = (f"{pemoji('5458585579866307689', '👤')} ព័ត៍មានគណនីរបស់អ្នក\\n━━━━━━━━━━━━━━━━━━━━\\n"
            f"{pemoji('5458585579866307689', '👤')} ឈ្មោះ : {msg.from_user.full_name}\\n"
            f"{pemoji('5841276284155467413', '🆔')} លេខសម្គាល់ : <code>{msg.from_user.id}</code>\\n"
            f"{pemoji('6001434068435079689', '💰')} សមតុល្យ : ${bal:.2f}\\n"
            f"{pemoji('5884479287171485878', '🛒')} ការបព្ជាទិញ : {orders} ដង")
    await msg.answer(text)

# =====================================================================
# [ ការបញ្ជាទិញ (Orders) ]
# =====================================================================
@dp.message(F.text == "ការបព្ជាទិញ")
async def orders_menu_show(msg: Message, state: FSMContext):
    if check_maintenance(msg.from_user.id):
        return await msg.answer(get_setting("maintenance_text"))

    await state.clear()
    text = f"{pemoji('5884479287171485878', '🛒')} ការបញ្ជាទិញ\\n\\nសូមជ្រើសរើសប្រភេទ:"
    await msg.answer(text, reply_markup=orders_menu())

@dp.message(F.text.in_({"All", "Pending", "Completed", "Failed", "Canceled"}))
async def show_orders_status(msg: Message):
    if check_maintenance(msg.from_user.id):
        return await msg.answer(get_setting("maintenance_text"))

    uid = msg.from_user.id
    status_map = {
        "All": None,
        "Pending": "PENDING",
        "Completed": "SUCCESS",
        "Failed": "FAILED",
        "Canceled": "CANCELED"
    }
    st = status_map.get(msg.text)
    if st:
        orders = db_query("SELECT game, pack, price, status, date, ref_id FROM orders WHERE user_id=? AND status=? ORDER BY id DESC LIMIT 10", (uid, st), fetchall=True)
    else:
        orders = db_query("SELECT game, pack, price, status, date, ref_id FROM orders WHERE user_id=? ORDER BY id DESC LIMIT 10", (uid,), fetchall=True)

    if not orders:
        return await msg.answer(f"មិនមានទិន្នន័យការបញ្ជាទិញប្រភេទ {msg.text} ទេ!")

    text = f"{pemoji('5884479287171485878', '🛒')} ប្រវត្តិការបញ្ជាទិញ {msg.text} (10 ចុងក្រោយ) របស់អ្នក៖\\n\\n"
    for o in orders:
        text += f"Game: {o[0]}\\nPack: {o[1]}\\nតម្លៃ: ${o[2]:.2f}\\nស្ថានភាព: {o[3]}\\nថ្ងៃទី: {o[4]}\\nលេខប័ណ្ណ: <code>{o[5]}</code>\\n━━━━━━━━━━━━━━━━━━━━\\n"
    await msg.answer(text)

@dp.message(F.text == "Search Ordes")
async def search_orders_start(msg: Message, state: FSMContext):
    if check_maintenance(msg.from_user.id):
        return await msg.answer(get_setting("maintenance_text"))

    await msg.answer(f"{pemoji('5445023138297447592', '🔍')} សូមវាយលេខប័ណ្ណបញ្ជាទិញ (Order Code / Reference) របស់អ្នកដើម្បីស្វែងរក៖")
    await state.set_state(FlowState.check_order_id)

@dp.message(FlowState.check_order_id)
async def process_search_order(msg: Message, state: FSMContext):
    ref = msg.text.strip()
    o = db_query("SELECT game, pack, price, status, date, ref_id FROM orders WHERE ref_id=? AND user_id=?", (ref, msg.from_user.id), fetch=True)
    if not o:
        api_order = await api_topup_get_order(ref)
        if api_order and "order_code" in api_order:
            text = (f"{pemoji('6023773095284707791', '✅')} រកឃើញការបញ្ជាទិញក្នុង API៖\\n\\n"
                    f"Game: {api_order.get('game')}\\nPack: {api_order.get('package')}\\nតម្លៃ: ${api_order.get('price', 0):.2f}\\n"
                    f"ស្ថានភាព: {api_order.get('status')}\\nលេខប័ណ្ណ: <code>{api_order.get('order_code')}</code>")
            return await msg.answer(text)
        await msg.answer("រកមិនឃើញការបញ្ជាទិញនេះទេ! សូមពិនិត្យលេខប័ណ្ណឡើងវិញ។")
    else:
        text = (f"{pemoji('6023773095284707791', '✅')} រកឃើញការបញ្ជាទិញ៖\\n\\n"
                f"Game: {o[0]}\\nPack: {o[1]}\\nតម្លៃ: ${o[2]:.2f}\\n"
                f"ស្ថានភាព: {o[3]}\\nថ្ងៃទី: {o[4]}\\nលេខប័ណ្ណ: <code>{o[5]}</code>")
        await msg.answer(text)
    await state.clear()

@dp.message(F.text == "ប្រវត្តិការបព្ចូាលលុយ")
async def show_deposit_history(msg: Message):
    if check_maintenance(msg.from_user.id):
        return await msg.answer(get_setting("maintenance_text"))

    deps = db_query("SELECT amount, status, ref_id FROM deposits WHERE user_id=? ORDER BY id DESC LIMIT 10", (msg.from_user.id,), fetchall=True)
    if not deps:
        return await msg.answer("មិនមានប្រវត្តិបញ្ចូលលុយទេ!")

    text = f"{pemoji('6001434068435079689', '💰')} ប្រវត្តិបញ្ចូលលុយ (10 ចុងក្រោយ) របស់អ្នក៖\\n\\n"
    for d in deps:
        text += f"ចំនួន: ${d[0]:.2f} | ស្ថានភាព: {d[1]}\\nលេខសម្គាល់: <code>{d[2]}</code>\\n━━━━━━━━━━━━━━━━━━━━\\n"
    await msg.answer(text)

# =====================================================================
# [ សំបុត្រ (Tickets) ]
# =====================================================================
@dp.message(F.text == "សំបុត្រ")
async def ticket_menu_show(msg: Message):
    if check_maintenance(msg.from_user.id):
        return await msg.answer(get_setting("maintenance_text"))

    text = (f"═════════════════════\\n"
            f"{pemoji('5418010521309815154', '🎫')} <b>សំបុត្រ</b>\\n"
            f"═════════════════════\\n\\n"
            f"ជ្រើស ticket type:")
    await msg.answer(text, reply_markup=ticket_menu())

@dp.message(F.text == "Back To Menu")
@dp.message(F.text == "ត្រលប់")
async def back_to_main_menu(msg: Message, state: FSMContext):
    await start_cmd(msg, state)

@dp.message(F.text == "ធ្ញើសារទៅ Owner")
async def ticket_msg_owner(msg: Message, state: FSMContext):
    if check_maintenance(msg.from_user.id):
        return await msg.answer(get_setting("maintenance_text"))

    await msg.answer("សូមវាយបញ្ចូលសារដែលអ្នកចង់ផ្ញើទៅកាន់ Admin៖", reply_markup=ReplyKeyboardRemove())
    await state.set_state(FlowState.ticket_msg)

@dp.message(FlowState.ticket_msg)
async def ticket_msg_send(msg: Message, state: FSMContext, bot: Bot):
    user_info = f"សារពី User: {msg.from_user.full_name} (ID: <code>{msg.from_user.id}</code>)\\n\\nអត្ថបទ: {msg.text}"
    kb = InlineKeyboardMarkup(inline_keyboard=[[IBtn("ឆ្លើយតប / Reply", f"reply_tk_{msg.from_user.id}", style=None)]])
    await bot.send_message(get_admin_id(), user_info, reply_markup=kb)
    await msg.answer("សាររបស់អ្នកត្រូវបានផ្ញើទៅកាន់ Admin រួចរាល់។", reply_markup=ticket_menu())
    await state.clear()

@dp.message(F.text == "Diamon អត់ដំណើការ")
async def ticket_diamond_err(msg: Message, state: FSMContext):
    if check_maintenance(msg.from_user.id):
        return await msg.answer(get_setting("maintenance_text"))

    await msg.answer("សូមវាយបញ្ចូលលេខ Orders របស់អ្នកដែលទិញហើយមិនចូល៖", reply_markup=ReplyKeyboardRemove())
    await state.set_state(FlowState.ticket_diamond)

@dp.message(FlowState.ticket_diamond)
async def ticket_diamond_send(msg: Message, state: FSMContext, bot: Bot):
    user_info = f"រាយការណ៍ Diamond មិនចូល!\\nUser: {msg.from_user.full_name} (ID: <code>{msg.from_user.id}</code>)\\nលេខ Order: <code>{msg.text}</code>"
    kb = InlineKeyboardMarkup(inline_keyboard=[[IBtn("ឆ្លើយតប / Reply", f"reply_tk_{msg.from_user.id}", style=None)]])
    await bot.send_message(get_admin_id(), user_info, reply_markup=kb)
    await msg.answer("របាយការណ៍របស់អ្នកត្រូវបានផ្ញើទៅ Admin។ យើងនឹងត្រួតពិនិត្យឆាប់ៗ។", reply_markup=ticket_menu())
    await state.clear()

@dp.message(F.text == "ដាក់លុយអត់ចូល")
async def ticket_money_err(msg: Message, state: FSMContext):
    if check_maintenance(msg.from_user.id):
        return await msg.answer(get_setting("maintenance_text"))

    await msg.answer("សូមវាយបញ្ចូលលេខ Payment ID / Transaction ID ដែលដាក់លុយមិនចូល៖", reply_markup=ReplyKeyboardRemove())
    await state.set_state(FlowState.ticket_money)

@dp.message(FlowState.ticket_money)
async def ticket_money_send(msg: Message, state: FSMContext, bot: Bot):
    user_info = f"រាយការណ៍ដាក់លុយមិនចូល!\\nUser: {msg.from_user.full_name} (ID: <code>{msg.from_user.id}</code>)\\nPayment Ref: <code>{msg.text}</code>"
    kb = InlineKeyboardMarkup(inline_keyboard=[[IBtn("ឆ្លើយតប / Reply", f"reply_tk_{msg.from_user.id}", style=None)]])
    await bot.send_message(get_admin_id(), user_info, reply_markup=kb)
    await msg.answer("របាយការណ៍របស់អ្នកត្រូវបានផ្ញើទៅ Admin។ យើងនឹងត្រួតពិនិត្យឆាប់ៗ។", reply_markup=ticket_menu())
    await state.clear()

@dp.callback_query(F.data.startswith("reply_tk_"))
async def admin_reply_ticket_cb(call: CallbackQuery, state: FSMContext):
    uid = int(call.data.split("_")[2])
    await state.update_data(reply_ticket_uid=uid)
    await call.message.answer(f"សូមវាយសារដើម្បីឆ្លើយតបទៅកាន់ User ID <code>{uid}</code>៖")
    await state.set_state(AdminState.reply_ticket_uid)

@dp.message(AdminState.reply_ticket_uid)
async def admin_send_ticket_reply(msg: Message, state: FSMContext, bot: Bot):
    data = await state.get_data()
    uid = data['reply_ticket_uid']
    try:
        reply_text = f"សារឆ្លើយតបពី Admin៖\\n\\n{msg.text}"
        await bot.send_message(uid, reply_text)
        await msg.answer("បានផ្ញើសារឆ្លើយតបទៅកាន់ User រួចរាល់។")
    except Exception as e:
        await msg.answer("បរាជ័យក្នុងការផ្ញើសារឆ្លើយតប! User ប្រហែលជាបានបិទ Bot។")
    await state.clear()

# =====================================================================
# [ កំពូលអ្នកទិញ ]
# =====================================================================
@dp.message(F.text == "កំពូលអ្នកទិញ")
async def top_buyers(msg: Message):
    if check_maintenance(msg.from_user.id):
        return await msg.answer(get_setting("maintenance_text"))

    users = db_query("SELECT id, total_spent, total_orders, last_order_date FROM users WHERE total_orders > 0 ORDER BY total_spent DESC LIMIT 10", fetchall=True)
    if not users:
        text = f"{pemoji('6194737030165959506', '🏆')} មិនទាន់មាន អថិតិជនណាមួយបាន Topup ហ្គេមនៅឡើយតេ សូម Topup ហ្គេមជាមុនសិនទើបអាចជាប់ Top"
        return await msg.answer(text)

    text = f"{pemoji('6194737030165959506', '🏆')} <b>Top កំពូលអ្នកទិញចុងក្រោយ 10 នាក់</b>\\n\\n"
    for i, u in enumerate(users, 1):
        uid_str = str(u[0])
        hidden_id = "·" * 16 + uid_str[-2:] if len(uid_str) >= 2 else "·" * 16 + uid_str
        date_str = u[3] if u[3] else "មិនមានទិន្នន័យ"
        text += (f"{i} . {pemoji('5841276284155467413', '🆔')} {hidden_id}\\n"
                 f"{pemoji('5278467510604160626', '💵')} សរុប : ${u[1]:.2f}\\n"
                 f"{pemoji('5231200819986047254', '🎮')} ចំនួនទិញ : {u[2]}\\n"
                 f"{pemoji('5283187967425268516', '📅')} ចូល : {date_str}\\n\\n")
    await msg.answer(text)

# =====================================================================
# [ ការបញ្ចូលលុយ (DEPOSIT & ABA AUTO PAYMENT) ]
# =====================================================================
@dp.message(F.text == "បព្ចូាលលុយ")
async def dep_start(msg: Message, state: FSMContext):
    if check_maintenance(msg.from_user.id):
        return await msg.answer(get_setting("maintenance_text"))

    text = (f"═════════════════════\\n"
            f"{pemoji('6001434068435079689', '💰')} <b>បព្ចូាលុយ</b>\\n"
            f"═════════════════════\\n"
            f"សូមបញ្ចូលចំនួន USD (អប្បបរមា $0.50):\\n\\nឧទាហរណ៍: 1, 2, 5 ឬ 10.50")
    await msg.answer(text)
    await state.set_state(FlowState.dep_amount)

@dp.message(FlowState.dep_amount)
async def dep_choose_method(msg: Message, state: FSMContext, bot: Bot):
    try:
        amount = float(msg.text.strip().replace("$", ""))
        if amount < 0.50:
            return await msg.answer("ចំនួនទឹកប្រាក់អប្បបរមាគឺ $0.50!")
    except:
        return await msg.answer("ចំនួនមិនត្រឹមត្រូវ! សូមបញ្ចូលជាលេខ (ឧ. 5)")

    uid = msg.from_user.id
    username = msg.from_user.username or msg.from_user.first_name or str(uid)

    aba_enabled = get_setting("aba_pay_enabled") == "1"
    aba_api_key = get_setting("aba_api_key")
    aba_merchant_id = get_setting("aba_merchant_id")
    static_qr_enabled = get_setting("static_qr_enabled") == "1"
    static_qr = get_setting("static_qr_file_id")

    khqr_btn = IBtn("បង់ប្រាក់ KHQR", f"use_static_qr_{amount:.2f}", style="primary", icon_custom_emoji_id=get_btn_emoji("btn_khqr_pay", "6314519407443845610"))

    dep_key = (_ctx_db_path.get(), uid)
    if dep_key in _active_deposits and aba_enabled and aba_api_key and aba_merchant_id:
        await state.clear()
        return await msg.answer("មាន QR កំពុងរង់ចាំបង់។ សូមបញ្ចប់ ឬរង់ចាំផុតពេល មុនបង្កើតថ្មី។")

    if not aba_enabled or not aba_api_key or not aba_merchant_id:
        if static_qr_enabled and static_qr:
            kb = InlineKeyboardMarkup(inline_keyboard=[[khqr_btn]])
            await msg.answer(f"{pemoji('6001434068435079689', '💰')} ចំនួនទឹកប្រាក់ត្រូវបញ្ចូល៖ <b>${amount:.2f}</b>\\nសូមចុចប៊ូតុងខាងក្រោមដើម្បីបង់ប្រាក់៖", reply_markup=kb)
            return await state.clear()
        return await msg.answer("ប្រព័ន្ធបង់ប្រាក់មិនទាន់ត្រូវបានបើក ឬកំណត់ដោយ Admin ទេ។ សូមទាក់ទង Admin។")

    load_msg = await msg.answer("កំពុងទាញយក ABA KHQR ពីប្រព័ន្ធ សូមរង់ចាំបន្តិច...")

    data = await api_aba_generate_qr(amount, username)
    if not data:
        try: await bot.delete_message(msg.chat.id, load_msg.message_id)
        except: pass
        if static_qr_enabled and static_qr:
            kb = InlineKeyboardMarkup(inline_keyboard=[[khqr_btn]])
            await msg.answer(f"បង្កើត ABA Auto QR បរាជ័យ! អ្នកអាចបង់ប្រាក់តាមប៊ូតុង KHQR ខាងក្រោម៖", reply_markup=kb)
            return await state.clear()
        return await msg.answer("បង្កើត QR បរាជ័យ! សូមព្យាយាមម្ដងទៀតនៅពេលក្រោយ ឬទាក់ទង Admin។")

    payment_id, qr_image, pay_url = extract_aba_fields(data)
    if not payment_id:
        try: await bot.delete_message(msg.chat.id, load_msg.message_id)
        except: pass
        return await msg.answer("មិនទទួលបាន Payment ID ពីធនាគារ ABA ទេ។")

    caption = (f"{pemoji('6314519407443845610', '🏦')} <b>ABA KHQR AUTO PAYMENT</b>\\n\\n"
               f"{pemoji('6001434068435079689', '💰')} ប្រាក់ត្រូវបង់ : <b>${amount:.2f}</b>\\n"
               f"{pemoji('5794182096603847292', '💳')} សូម Scan QR តាមរយៈ ABA Mobile ឬគ្រប់ធនាគារក្នុងប្រទេសកម្ពុជា\\n"
               f"{pemoji('5794303034292968945', '⏳')} បន្ទាប់ពីបង់ប្រាក់រួច ប្រព័ន្ធនឹងឆែក និងបញ្ចូលសមតុល្យចូលគណនីស្វ័យប្រវត្តិ!\\n"
               f"Ref: <code>{payment_id}</code>\\n"
               f"ផុតកំណត់: 5 នាទី")

    try: await bot.delete_message(msg.chat.id, load_msg.message_id)
    except: pass

    extra_kb = InlineKeyboardMarkup(inline_keyboard=[[khqr_btn]]) if (static_qr_enabled and static_qr) else None

    sent_msg = None
    if qr_image and str(qr_image).startswith("http"):
        try:
            sent_msg = await msg.answer_photo(qr_image, caption=caption, reply_markup=extra_kb)
        except:
            sent_msg = await msg.answer(caption, reply_markup=extra_kb)
    else:
        sent_msg = await msg.answer(caption, reply_markup=extra_kb)

    _active_deposits[dep_key] = {"payment_id": str(payment_id), "amount": amount, "started": time.time()}
    db_query("INSERT INTO deposits (user_id, amount, ref_id, status) VALUES (?, ?, ?, 'PENDING')", (uid, amount, str(payment_id)))
    asyncio.create_task(poll_aba_payment_loop(bot, uid, msg.chat.id, amount, str(payment_id), sent_msg.message_id, db_path=_ctx_db_path.get(), admin_id=get_admin_id()))
    await state.clear()

@dp.callback_query(F.data.startswith("use_static_qr_"))
async def use_static_qr_cb(call: CallbackQuery, state: FSMContext):
    if get_setting("static_qr_enabled") != "1":
        return await call.answer("មុខងារ QR នេះត្រូវបានបិទជាបណ្ដោះអាសន្ន!", show_alert=True)
    static_qr = get_setting("static_qr_file_id")
    if not static_qr:
        return await call.answer("មិនទាន់មានរូបភាព QR ទេ!", show_alert=True)
    amount = float(call.data.split("_")[3])
    await state.update_data(dep_amt=amount)
    await state.set_state(FlowState.wait_for_slip)
    await call.message.answer_photo(static_qr, caption=f"សូមផ្ញើប្រាក់ចំនួន <b>${amount:.2f}</b> ទៅកាន់ QR ខាងលើ រួចថតវិក្កយប័ត្រផ្ញើមកទីនេះ។")
    await call.answer()

@dp.message(FlowState.wait_for_slip, F.photo | F.document)
async def receive_slip(msg: Message, state: FSMContext, bot: Bot):
    data = await state.get_data()
    amount = data.get('dep_amt', 0)
    uid = msg.from_user.id

    await msg.answer("វិក្កយប័ត្ររបស់អ្នកត្រូវបានបញ្ជូនទៅកាន់អេតមីនដើម្បីពិនិត្យ! សូមរង់ចាំបន្តិច...")

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn("យល់ព្រម (Approve)", f"cfmslip_{uid}_{amount}", style=None), IBtn("បដិសេធ (Reject)", f"rejslip_{uid}", style=None)]
    ])
    admin_text = f"ការស្នើសុំដាក់ប្រាក់ដោយដៃ!\\nUser ID: <code>{uid}</code>\\nឈ្មោះ: {msg.from_user.full_name}\\nចំនួន: ${amount:.2f}"
    await msg.copy_to(chat_id=get_admin_id(), caption=admin_text, reply_markup=kb)
    await state.clear()

@dp.callback_query(F.data.startswith("cfmslip_"))
async def admin_cfm_slip(call: CallbackQuery, bot: Bot):
    parts = call.data.split("_")
    uid = int(parts[1])
    amount = float(parts[2])

    db_query("UPDATE users SET balance=balance+? WHERE id=?", (amount, uid))
    u = db_query("SELECT balance FROM users WHERE id=?", (uid,), fetch=True)

    await call.message.edit_reply_markup(reply_markup=None)
    await call.message.reply(f"បានយល់ព្រមទឹកប្រាក់ ${amount:.2f} ទៅកាន់ ID: {uid}")

    text = f"វិក្កយប័ត្ររបស់អ្នកត្រូវបានបញ្ជាក់!\\nទទួលបាន : ${amount:.2f}\\nសមតុល្យសរុប : ${u[0]:.2f}\\nសូមអរគុណបង"
    try: await bot.send_message(uid, text)
    except: pass

@dp.callback_query(F.data.startswith("rejslip_"))
async def admin_rej_slip(call: CallbackQuery, bot: Bot):
    uid = int(call.data.split("_")[1])
    await call.message.edit_reply_markup(reply_markup=None)
    await call.message.reply(f"បានបដិសេធវិក្កយប័ត្រពី ID: {uid}")
    try: await bot.send_message(uid, "វិក្កយប័ត្ររបស់អ្នកត្រូវបានបដិសេធដោយ Admin!")
    except: pass

# =====================================================================
# [ ការបញ្ជាទិញហ្គេម (TOPUP) ]
# =====================================================================
@dp.message(F.text == "ថប់អាប់ហ្គេម")
async def topup_game(msg: Message):
    if check_maintenance(msg.from_user.id):
        return await msg.answer(get_setting("maintenance_text"))

    await show_games(msg, page=0)

async def show_games(target, page=0, is_edit=False):
    games = db_query("SELECT id, name, emoji_id FROM games", fetchall=True)
    if not games:
        text = "មិនទាន់មានហ្គេមទេ! សូមប្រាប់ Admin ឲ្យ Add Game។"
        if is_edit: return await target.edit_text(text)
        else: return await target.answer(text)

    kb = get_pagination_kb(games, page, "gm", "cancel_to_start")
    text = f"{pemoji('5427168083074628963', '🎮')} <b>Game Service</b>\\n🔽 សូមជ្រើសរើសហ្គេមខាងក្រោម៖"

    if is_edit: await target.edit_text(text, reply_markup=kb)
    else: await target.answer(text, reply_markup=kb)

@dp.callback_query(F.data == "noop_page")
async def noop_page_cb(call: CallbackQuery):
    await call.answer()

@dp.callback_query(F.data == "noop_prev")
async def noop_prev_cb(call: CallbackQuery):
    await call.answer("អ្នកកំពុងស្ថិតនៅទំព័រដំបូងហើយ!")

@dp.callback_query(F.data == "noop_next")
async def noop_next_cb(call: CallbackQuery):
    await call.answer("អ្នកកំពុងស្ថិតនៅទំព័រចុងក្រោយហើយ!")

@dp.callback_query(F.data.startswith("page_gm_"))
async def page_games(call: CallbackQuery):
    page = int(call.data.split("_")[2])
    await show_games(call.message, page, is_edit=True)

@dp.callback_query(F.data == "cancel_to_start")
async def back_to_start_cmd(call: CallbackQuery, state: FSMContext):
    await state.clear()
    await call.message.delete()
    text = f"{pemoji('6071226041454564573', '👇')} លោកអ្នកបានត្រលប់មកកាន់ម៉ឺនុយដើមវិញហើយ។ សូមបងចុចបូតុងខាងក្រោមបានណា {pemoji('5231102735817918643', '🎮')}"
    await call.message.answer(text, reply_markup=main_menu(call.from_user.id))

@dp.callback_query(F.data.startswith("gm_"))
async def topup_pack(call: CallbackQuery, state: FSMContext):
    gid = int(call.data.split("_")[1])
    await show_packs(call.message, gid, page=0, is_edit=True)

async def show_packs(msg, gid, page=0, is_edit=False):
    g = db_query("SELECT name, emoji_id FROM games WHERE id=?", (gid,), fetch=True)
    packs = db_query("SELECT id, name, emoji_id, price FROM packages WHERE game_id=?", (gid,), fetchall=True)
    if not packs:
        text = "មិនទាន់មានកញ្ចប់លុយទេ!"
        if is_edit: return await msg.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[IBtn("ត្រលប់", "back_to_games", style=None, icon_custom_emoji_id=get_btn_emoji("btn_inline_back", "5253997076169115797"))]]))
        return await msg.answer(text)

    kb = get_pagination_kb(packs, page, f"pk_{gid}", "back_to_games")
    g_emoji = pemoji(g[1] if g and g[1] else "6131808852972144634", "🎮")
    text = f"{g_emoji} <b>{g[0]}</b>\\n🔽 សូមជ្រើសរើស Packege ដែលចង់ទិញ៖"

    if is_edit: await msg.edit_text(text, reply_markup=kb)
    else: await msg.answer(text, reply_markup=kb)

@dp.callback_query(F.data == "back_to_games")
async def back_to_games(call: CallbackQuery):
    await show_games(call.message, page=0, is_edit=True)

@dp.callback_query(F.data.startswith("page_pk_"))
async def page_packs(call: CallbackQuery):
    parts = call.data.split("_")
    gid = int(parts[2])
    page = int(parts[3])
    await show_packs(call.message, gid, page, is_edit=True)

@dp.callback_query(F.data.startswith("pk_"))
async def topup_id(call: CallbackQuery, state: FSMContext):
    parts = call.data.split("_")
    gid = int(parts[1])
    pack_id = int(parts[2])
    await state.update_data(pack_id=pack_id, gid=gid)

    game_info = db_query("SELECT name, id_label, server_label FROM games WHERE id=?", (gid,), fetch=True)
    id_lbl = (game_info[1] if game_info and game_info[1] else "Player ID")

    kb = InlineKeyboardMarkup(inline_keyboard=[[IBtn("ត្រលប់", f"back_to_packs_{gid}", style="danger", icon_custom_emoji_id=get_btn_emoji("btn_inline_back", "5253997076169115797"))]])
    await call.message.edit_text(f"{pemoji('6154233835002271015', '🆔')} សូមបងវាយបញ្ចូល <b>{id_lbl}</b> របស់បងមកទីនេះ៖", reply_markup=kb)
    await state.set_state(FlowState.topup_pid)

@dp.callback_query(F.data.startswith("back_to_packs_"))
async def back_to_packs_cb(call: CallbackQuery, state: FSMContext):
    await state.clear()
    gid = int(call.data.split("_")[3])
    await show_packs(call.message, gid, page=0, is_edit=True)

@dp.message(FlowState.topup_pid)
async def topup_zone(msg: Message, state: FSMContext, bot: Bot):
    text_in = msg.text.strip()
    # ពិនិត្យមើលបើជាប៊ូតុង Menu ផ្ដាច់ State ភ្លាម
    menu_cmds = {"គណនី", "បព្ចូាលលុយ", "ថប់អាប់ហ្គេម", "ការបព្ជាទិញ", "សំបុត្រ", "កំពូលអ្នកទិញ", "ADMIN PANEL", "ត្រលប់", "/start", "/cancel"}
    if text_in in menu_cmds:
        await state.clear()
        return await start_cmd(msg, state)

    await state.update_data(player_id=text_in)
    data = await state.get_data()
    gid = data['gid']
    game_info = db_query("SELECT name, server_label, game_code FROM games WHERE id=?", (gid,), fetch=True)
    srv_lbl = game_info[1] if game_info and game_info[1] else None
    g_slug = str(game_info[2] or "").lower() if game_info else ""
    g_name = str(game_info[0] or "").lower() if game_info else ""

    # Free Fire ឬ PUBG មិនត្រូវការ Zone ID ទេ -> រំលងភ្លាមៗ
    if "free" in g_slug or "free" in g_name or "pubg" in g_slug or "pubg" in g_name:
        await state.update_data(zone_id="")
        return await process_topup_confirm(msg, state, bot, None)

    # បើហ្គេមជា Mobile Legends ឬមាន server_label ជាក់លាក់
    if srv_lbl or "mobile" in g_slug or "mlbb" in g_slug or "mobile" in g_name:
        label = srv_lbl or "Zone ID"
        kb = InlineKeyboardMarkup(inline_keyboard=[[IBtn("ត្រលប់", f"back_to_packs_{gid}", style="danger", icon_custom_emoji_id=get_btn_emoji("btn_inline_back", "5253997076169115797"))]])
        await msg.answer(f"{pemoji('5841276284155467413', '🆔')} សូមវាយបញ្ចូល <b>{label}</b> របស់អ្នក (ឧ. 1234)៖", reply_markup=kb)
        await state.set_state(FlowState.topup_zone)
    else:
        # បើហ្គេមផ្សេងៗ មិនត្រូវការ Zone
        await state.update_data(zone_id="")
        await process_topup_confirm(msg, state, bot, None)

@dp.message(FlowState.topup_zone)
async def topup_confirm_zone(msg: Message, state: FSMContext, bot: Bot):
    text_in = msg.text.strip()
    menu_cmds = {"គណនី", "បព្ចូាលលុយ", "ថប់អាប់ហ្គេម", "ការបព្ជាទិញ", "សំបុត្រ", "កំពូលអ្នកទិញ", "ADMIN PANEL", "ត្រលប់", "/start", "/cancel"}
    if text_in in menu_cmds:
        await state.clear()
        return await start_cmd(msg, state)

    await state.update_data(zone_id=text_in)
    await process_topup_confirm(msg, state, bot, None)

async def process_topup_confirm(msg: Message, state: FSMContext, bot: Bot, edit_msg_id=None):
    scan_text = f"{pemoji('5445023138297447592', '🔍')} សូមរង់ចាំបន្តិច ប្រព័ន្ធកំពុងស្គេនរកមើលឈ្មោះគណនីពី Player ID របស់បង....."

    scan_msg_id = None
    if edit_msg_id:
        try:
            await bot.edit_message_text(scan_text, chat_id=msg.chat.id, message_id=edit_msg_id)
            scan_msg_id = edit_msg_id
        except: pass

    if not scan_msg_id:
        scan_msg = await msg.answer(scan_text)
        scan_msg_id = scan_msg.message_id

    data = await state.get_data()
    pid = str(data.get('player_id') or '').strip()
    zid = str(data.get('zone_id') or '').strip()

    # សម្អាត Zone ID ប្រសិនបើមានពាក្យ Menu ជ្រៀតចូល
    if zid.lower() in ["admin panel", "none", "null", "គណនី", "ថប់អាប់ហ្គេម", "ត្រលប់"]:
        zid = ""

    pack = db_query(
        "SELECT p.name, p.price, g.name, g.game_code, p.product_code, p.id "
        "FROM packages p JOIN games g ON p.game_id=g.id WHERE p.id=?",
        (data.get('pack_id'),), fetch=True
    )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn("វាយបញ្ចូល ID ម្ដងទៀត", f"pk_{data.get('gid')}_{data.get('pack_id')}", style="primary")],
        [IBtn("ត្រលប់", f"back_to_packs_{data.get('gid')}", style="danger", icon_custom_emoji_id=get_btn_emoji("btn_inline_back", "5253997076169115797"))]
    ])

    if not pack:
        try: await bot.delete_message(msg.chat.id, scan_msg_id)
        except: pass
        return await bot.send_message(msg.chat.id, "រកកញ្ចប់ហ្គេមមិនឃើញទេ។ សូមត្រឡប់ទៅជ្រើសរើសកញ្ចប់ម្ដងទៀត។", reply_markup=kb)

    slug = str(pack[3] or '').strip()
    check_res = await api_topup_check_player(slug, pid, zid)

    is_valid = bool(check_res and check_res.get("result") == "valid")
    uname = check_res.get("nickname") if is_valid else None

    try: await bot.delete_message(msg.chat.id, scan_msg_id)
    except: pass

    final_price = calc_price(pack[1])

    zone_info = f" (Zone: <code>{zid}</code>)" if zid else ""
    if uname:
        name_display = f"<b>Name</b> : <b>{uname}</b>"
        note_display = ""
    else:
        name_display = f"<b>Name</b> : <i>(គណនីហ្គេម Player ID: <code>{pid}</code>)</i>"
        note_display = "\\n⚠️ <i>ចំណាំ៖ សូមពិនិត្យមើល Player ID ឱ្យបានច្បាស់លាស់មុននឹងចុចយល់ព្រមទិញ។</i>\\n"

    text = (f"{pemoji('5427168083074628963', '🎮')} <b>Game</b> : {pack[2]}\\n"
            f"{pemoji('5841276284155467413', '🆔')} <b>Player ID</b> : <code>{pid}</code>{zone_info}\\n"
            f"{pemoji('5458585579866307689', '👤')} {name_display}\\n"
            f"{pemoji('5445023138297447592', '🔍')} <b>Packege</b> : {pack[0]}\\n"
            f"{pemoji('6001434068435079689', '💰')} <b>តម្លៃ</b> : ${final_price:.2f}\\n"
            f"{note_display}\\n"
            f"បើបងយល់ព្រមសូមចុចប៊ូតុងខាងក្រោម៖")

    confirm_kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            IBtn("យល់ព្រមទិញ", f"cfmbuy_{pack[5]}", style="success", icon_custom_emoji_id=get_btn_emoji("btn_confirm_buy", "6023773095284707791")),
            IBtn("មិនយល់ព្រមទិញ", f"back_to_packs_{data['gid']}", style="danger", icon_custom_emoji_id=get_btn_emoji("btn_cancel_buy", "5253997076169115797"))
        ],
        [
            IBtn("🔄 វាយបញ្ចូល ID ម្ដងទៀត", f"pk_{data.get('gid')}_{data.get('pack_id')}", style="primary", icon_custom_emoji_id=get_btn_emoji("btn_reenter_id", ""))
        ]
    ])
    await bot.send_message(msg.chat.id, text, reply_markup=confirm_kb)

@dp.callback_query(F.data.startswith("cfmbuy_"))
async def execute_buy(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    uid = call.from_user.id
    pack_id = int(call.data.split("_")[1])
    pack = db_query("SELECT p.name, p.price, g.name, p.product_code, g.game_code FROM packages p JOIN games g ON p.game_id=g.id WHERE p.id=?", (pack_id,), fetch=True)
    u = db_query("SELECT balance FROM users WHERE id=?", (uid,), fetch=True)

    final_price = calc_price(pack[1])

    if u[0] < final_price:
        return await call.answer("សមតុល្យមិនគ្រប់គ្រាន់ទេ! សូមបញ្ចូលលុយជាមុនសិន។", show_alert=True)

    await call.message.edit_text("កំពុងដំណើរការបញ្ជាទិញទៅកាន់ API សូមរង់ចាំបន្តិច...")

    ref = f"KT-ORD-{int(time.time())}"
    package_api_id = pack[3]
    res = await api_topup_create_order(package_api_id, data.get('player_id'), ref, data.get('zone_id', ''))

    order_st = str((res or {}).get("status", "")).lower()
    order_code = (res or {}).get("order_code") or ref

    if res and (order_st in ["processing", "completed", "success"] or (res or {}).get("order_code")):
        date_str = datetime.now().strftime("%Y-%m-%d")
        db_query("UPDATE users SET balance=balance-?, total_spent=total_spent+?, total_orders=total_orders+1, last_order_date=? WHERE id=?", (final_price, final_price, date_str, uid))
        db_query("INSERT INTO orders (user_id, game, pack, price, status, ref_id, date) VALUES (?, ?, ?, ?, ?, ?, ?)", (uid, pack[2], pack[0], final_price, "COMPLETED", order_code, date_str))

        text = (f"{pemoji('6023773095284707791', '✅')} <b>ការបញ្ជាទិញពេជ្រហ្គេមទទួលបានជោគជ័យ!</b>\\n\\n"
                f"Game: <b>{pack[2]}</b>\\n"
                f"Pack: <b>{pack[0]}</b>\\n"
                f"តម្លៃ: <b>${final_price:.2f}</b>\\n"
                f"លេខប័ណ្ណ: <code>{order_code}</code>\\n\\n"
                f"ពេជ្រនឹងចូលទៅក្នុងអាខោនរបស់អ្នកដោយស្វ័យប្រវត្តិ។ សូមអរគុណ!")
        await call.message.edit_text(text)
    else:
        err_msg = (res or {}).get("message") or "API Error"
        date_str = datetime.now().strftime("%Y-%m-%d")
        db_query("INSERT INTO orders (user_id, game, pack, price, status, ref_id, date) VALUES (?, ?, ?, ?, ?, ?, ?)", (uid, pack[2], pack[0], final_price, "FAILED", ref, date_str))
        await call.message.edit_text(f"ការបញ្ជាទិញបរាជ័យ (Failed)៖ {err_msg}។ មិនមានការកាត់ប្រាក់ឡើយ។")

# =====================================================================
# [ ADMIN PANEL ]
# =====================================================================
@dp.message(F.text == "ADMIN PANEL")
async def admin_panel(msg: Message):
    if not is_user_admin(msg.from_user.id):
        return
    text = (f"{pemoji('5895592588064328942', '⚙️')} <b>ADMIN PANEL គ្រប់គ្រងប្រព័ន្ធ</b>\\n"
            f"━━━━━━━━━━━━━━━━━━━━\\n"
            f"សូមជ្រើសរើសមុខងារគ្រប់គ្រងខាងក្រោម៖")
    await msg.answer(text, reply_markup=admin_menu_kb())

@dp.callback_query(F.data == "back_admin")
async def back_adm_btn(call: CallbackQuery, state: FSMContext):
    await state.clear()
    text = (f"{pemoji('5895592588064328942', '⚙️')} <b>ADMIN PANEL គ្រប់គ្រងប្រព័ន្ធ</b>\\n"
            f"━━━━━━━━━━━━━━━━━━━━\\n"
            f"សូមជ្រើសរើសមុខងារគ្រប់គ្រងខាងក្រោម៖")
    await call.message.edit_text(text, reply_markup=admin_menu_kb())

# --- 1. ADD GAME TO STORE ពី API ថ្មី (khmer-topup.com) ---
@dp.callback_query(F.data == "adm_add_game")
async def adm_add_game_cb(call: CallbackQuery, state: FSMContext):
    text = (f"{pemoji('6131808852972144634', '➕')} <b>ADD GAME TO STORE (khmer-topup.com)</b>\\n"
            f"━━━━━━━━━━━━━━━━━━━━\\n"
            f"សូមបញ្ចូល Game Slug ដើម្បីទាញយកទំនិញពី API (ឬវាយពាក្យ <b>all</b> ដើម្បីទាញយកហ្គេមទាំងអស់)៖\\n\\n"
            f"ឧទាហរណ៍:\\n"
            f"- mobile-legends\\n"
            f"- freefire\\n"
            f"- all\\n\\n"
            f"(ឬចុច /cancel ដើម្បីបោះបង់)")
    await call.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
        IBtn("ត្រលប់", "back_admin", icon_custom_emoji_id="5253997076169115797")
    ]]))
    await state.set_state(AdminState.add_game_code)

@dp.message(AdminState.add_game_code)
async def process_add_game_code(msg: Message, state: FSMContext, bot: Bot):
    if msg.text and msg.text.strip() == "/cancel":
        await state.clear()
        return await msg.answer("បានបោះបង់!", reply_markup=main_menu(msg.from_user.id))

    input_slug = msg.text.strip().lower()
    load_msg = await msg.answer("កំពុងទាញយកទិន្នន័យពី khmer-topup.com សូមរង់ចាំបន្តិច...")

    api_data = await api_topup_get_games()
    games_list = (api_data or {}).get("games", [])

    if not games_list:
        try: await bot.delete_message(msg.chat.id, load_msg.message_id)
        except: pass
        return await msg.answer(f"មិនអាចទាញយកទិន្នន័យពី API បានទេ! សូមពិនិត្យមើល Topup Key ក្នុង Settings។")

    imported_games = 0
    imported_packs = 0

    target_games = games_list if input_slug in ["all", "ទាញយកទាំងអស់"] else [g for g in games_list if g.get("slug") == input_slug or g.get("slug") == input_slug.replace("_", "-")]

    if not target_games:
        try: await bot.delete_message(msg.chat.id, load_msg.message_id)
        except: pass
        avail_slugs = ", ".join([f"<code>{g.get('slug')}</code>" for g in games_list[:8]])
        return await msg.answer(f"រកមិនឃើញ Game Slug <code>{input_slug}</code> ទេ!\\n\\nហ្គេមដែលមានក្នុង API: {avail_slugs}\\n\\n(ឬវាយ <b>all</b> ដើម្បីទាញយកទាំងអស់)")

    for g in target_games:
        gname = g.get("name", "Unknown")
        gslug = g.get("slug", "")
        id_lbl = g.get("id_label", "User ID")
        srv_lbl = g.get("server_label")

        exist_game = db_query("SELECT id FROM games WHERE game_code=?", (gslug,), fetch=True)
        if exist_game:
            gid = exist_game[0]
            db_query("UPDATE games SET name=?, id_label=?, server_label=?, emoji_id=COALESCE(NULLIF(emoji_id, ''), ?) WHERE id=?", (gname, id_lbl, srv_lbl, "6131808852972144634", gid))
        else:
            gid = db_query("INSERT INTO games (name, game_code, emoji_id, id_label, server_label) VALUES (?, ?, ?, ?, ?)",
                            (gname, gslug, "6131808852972144634", id_lbl, srv_lbl))
        imported_games += 1

        for p in g.get("packages", []):
            p_api_id = str(p.get("package_id"))
            pname = p.get("name", "Diamond")
            price = float(p.get("price", 0.0))
            ptag = p.get("tag", "")

            exist_pkg = db_query("SELECT id FROM packages WHERE product_code=? AND game_id=?", (p_api_id, gid), fetch=True)
            if exist_pkg:
                db_query("UPDATE packages SET name=?, price=?, tag=?, emoji_id=COALESCE(NULLIF(emoji_id, ''), ?) WHERE id=?", (pname, price, ptag, "5427168083074628963", exist_pkg[0]))
            else:
                db_query("INSERT INTO packages (game_id, name, product_code, price, emoji_id, tag) VALUES (?, ?, ?, ?, ?, ?)",
                         (gid, pname, p_api_id, price, "5427168083074628963", ptag))
            imported_packs += 1

    try: await bot.delete_message(msg.chat.id, load_msg.message_id)
    except: pass

    added_game_ids = []
    for g in target_games:
        row = db_query("SELECT id, name FROM games WHERE game_code=?", (g.get("slug", ""),), fetch=True)
        if row:
            added_game_ids.append(row)
    emoji_kb = []
    for agid, agname in added_game_ids[:8]:
        emoji_kb.append([IBtn(f"🎨 ដាក់ Emoji: {agname}", f"ce_edit_game_{agid}", style=None)])
    emoji_kb.append([IBtn("🎨 Custom Emoji ទាំងអស់", "adm_custom_emoji", style=None)])
    emoji_kb.append([IBtn("⚙️ Admin Panel", "back_admin", style=None)])

    await msg.answer(
        f"{pemoji('6023773095284707791', '✅')} បានទាញយកហ្គេមចំនួន <b>{imported_games}</b> និងកញ្ចប់ចំនួន <b>{imported_packs}</b> ពី khmer-topup.com ដោយជោគជ័យ!\\n\\n👇 ចង់ដាក់ Emoji Premium ឱ្យហ្គេមដែលទើប Add សូមចុចខាងក្រោម៖",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=emoji_kb)
    )
    await state.clear()

# --- 2. EDIT PRICE (កែសម្រួលតម្លៃកញ្ចប់) ---
@dp.callback_query(F.data == "adm_edit_price")
async def adm_edit_price_cb(call: CallbackQuery):
    games = db_query("SELECT id, name FROM games", fetchall=True)
    if not games:
        return await call.answer("មិនទាន់មានហ្គេមទេ! សូម Add Game ជាមុនសិន។", show_alert=True)

    kb = []
    for g in games:
        kb.append([IBtn(g[1], f"edp_g_{g[0]}")])
    kb.append([IBtn("Back", "back_admin", icon_custom_emoji_id="5253997076169115797")])

    await call.message.edit_text(
        f"{pemoji('5458382591121964689', '📝')} <b>កែប្រែតម្លៃកញ្ចប់ហ្គេម (Edit Price)</b>\\n━━━━━━━━━━━━━━━━━━━━\\nសូមជ្រើសរើសហ្គេមដែលចង់កែប្រែតម្លៃ៖",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=kb)
    )

@dp.callback_query(F.data.startswith("edp_g_"))
async def adm_edit_price_packs(call: CallbackQuery):
    gid = int(call.data.split("_")[2])
    game = db_query("SELECT name FROM games WHERE id=?", (gid,), fetch=True)
    packs = db_query("SELECT id, name, price FROM packages WHERE game_id=?", (gid,), fetchall=True)

    if not packs:
        return await call.answer("ហ្គេមនេះមិនទាន់មានកញ្ចប់ទេ!", show_alert=True)

    kb = []
    for p in packs:
        kb.append([IBtn(f"{p[1]} - ${p[2]:.2f}", f"edp_p_{p[0]}")])
    kb.append([IBtn("ត្រលប់", "adm_edit_price", icon_custom_emoji_id="5253997076169115797")])

    await call.message.edit_text(
        f"{pemoji('5427168083074628963', '🎮')} <b>ហ្គេម៖ {game[0]}</b>\\n━━━━━━━━━━━━━━━━━━━━\\nសូមជ្រើសរើសកញ្ចប់ដែលចង់កែប្រែតម្លៃ៖",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=kb)
    )

@dp.callback_query(F.data.startswith("edp_p_"))
async def adm_edit_price_input(call: CallbackQuery, state: FSMContext):
    pid = int(call.data.split("_")[2])
    pkg = db_query("SELECT id, name, price, game_id FROM packages WHERE id=?", (pid,), fetch=True)
    if not pkg:
        return await call.answer("រកកញ្ចប់មិនឃើញ!", show_alert=True)

    await state.update_data(edp_pkg_id=pid, edp_game_id=pkg[3])
    text = (f"{pemoji('5458382591121964689', '📝')} <b>កែប្រែតម្លៃកញ្ចប់៖</b> {pkg[1]}\\n"
            f"តម្លៃបច្ចុប្បន្ន៖ ${pkg[2]:.2f}\\n\\n"
            f"សូមបញ្ចូលតម្លៃថ្មីជាប្រាក់ USD (ឧទាហរណ៍: 0.50 ឬ 1.20)៖\\n"
            f"(ឬចុច /cancel ដើម្បីបោះបង់)")
    await call.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
        IBtn("ត្រលប់", f"edp_g_{pkg[3]}", icon_custom_emoji_id="5253997076169115797")
    ]]))
    await state.set_state(AdminState.edit_pack_price)

@dp.message(AdminState.edit_pack_price)
async def adm_edit_price_save(msg: Message, state: FSMContext):
    if msg.text and msg.text.strip() == "/cancel":
        await state.clear()
        return await msg.answer("បានបោះបង់!", reply_markup=main_menu(msg.from_user.id))

    try:
        new_price = float(msg.text.strip().replace("$", ""))
        if new_price < 0: raise ValueError
    except Exception:
        return await msg.answer("តម្លៃត្រូវតែជាលេខវិជ្ជមាន (ឧទាហរណ៍: 0.50)៖")

    data = await state.get_data()
    pid = data.get("edp_pkg_id")

    db_query("UPDATE packages SET price=? WHERE id=?", (new_price, pid))
    pkg = db_query("SELECT name FROM packages WHERE id=?", (pid,), fetch=True)
    pname = pkg[0] if pkg else "Package"

    await msg.answer(
        f"{pemoji('6023773095284707791', '✅')} បានកែប្រែតម្លៃកញ្ចប់ <b>{pname}</b> ទៅជា <b>${new_price:.2f}</b> ដោយជោគជ័យ!",
        reply_markup=admin_menu_kb()
    )
    await state.clear()

# --- 3. ដាក់ប្រាក់ចំណេញ (%) ---
@dp.callback_query(F.data == "adm_set_profit")
async def adm_set_profit_cb(call: CallbackQuery, state: FSMContext):
    cur_profit = get_setting("profit_margin") or "0"
    text = (f"{pemoji('5397916757333654639', '📈')} <b>ដាក់ប្រាក់ចំណេញ (%)</b>\\n"
            f"━━━━━━━━━━━━━━━━━━━━\\n"
            f"ប្រាក់ចំណេញបច្ចុប្បន្ន៖ <b>+{cur_profit}%</b>\\n\\n"
            f"សូមបញ្ចូលភាគរយ (%) ដែលចង់បូកបន្ថែមលើតម្លៃដើមពី API:\\n"
            f"(ឧទាហរណ៍: 5 សម្រាប់ 5%, 10 សម្រាប់ 10%)\\n\\n"
            f"(ឬចុច /cancel ដើម្បីបោះបង់)")
    await call.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
        IBtn("ត្រលប់", "back_admin", icon_custom_emoji_id="5253997076169115797")
    ]]))
    await state.set_state(AdminState.set_profit)

@dp.message(AdminState.set_profit)
async def adm_save_profit_msg(msg: Message, state: FSMContext):
    if msg.text and msg.text.strip() == "/cancel":
        await state.clear()
        return await msg.answer("បានបោះបង់!", reply_markup=main_menu(msg.from_user.id))

    try:
        val = float(msg.text.strip().replace("%", ""))
        if val < 0: raise ValueError
        set_setting("profit_margin", str(val))
        await msg.answer(
            f"{pemoji('6023773095284707791', '✅')} បានកំណត់ប្រាក់ចំណេញបូកបន្ថែម <b>+{val:.2f}%</b> ដោយជោគជ័យ!",
            reply_markup=admin_menu_kb()
        )
        await state.clear()
    except Exception:
        await msg.answer("សូមបញ្ចូលជាលេខភាគរយត្រឹមត្រូវ (ឧទាហរណ៍: 5 ឬ 10.5)៖")

# --- 4. DELETE GAME (លុបទាំងហ្គេម និងកញ្ចប់) ---
@dp.callback_query(F.data == "adm_del_game")
@dp.callback_query(F.data.startswith("adm_del_game_p_"))
async def adm_del_game_cb(call: CallbackQuery):
    games = db_query("SELECT id, name FROM games ORDER BY id ASC", fetchall=True)
    if not games:
        return await call.answer("មិនមានហ្គេមសម្រាប់លុបទេ!", show_alert=True)

    page = 0
    if call.data.startswith("adm_del_game_p_"):
        page = int(call.data.split("_")[-1])

    per_page = 20
    total_pages = max(1, (len(games) + per_page - 1) // per_page)
    page = max(0, min(page, total_pages - 1))
    page_games = games[page * per_page:(page + 1) * per_page]

    kb = [
        [
            IBtn("♻️ Reset Game ( Full )", "del_g_reset_full", style=None),
            IBtn("⚙️ Admin Panel", "back_admin", style=None)
        ]
    ]
    row = []
    for g in page_games:
        row.append(IBtn(f"🗑 {g[1]}", f"del_g_run_{g[0]}", style=None))
        if len(row) == 2:
            kb.append(row)
            row = []
    if row:
        kb.append(row)

    if total_pages > 1:
        prev_cb = f"adm_del_game_p_{page-1}" if page > 0 else "noop_prev"
        next_cb = f"adm_del_game_p_{page+1}" if (page + 1) < total_pages else "noop_next"
        kb.append([
            IBtn("⬅️", prev_cb, style=None),
            IBtn(f"{page + 1}/{total_pages}", "noop_page", style=None),
            IBtn("➡️", next_cb, style=None)
        ])

    await call.message.edit_text(
        f"{pemoji('5258130763148172425', '🗑')} <b>Delete Game</b> (សរុប {len(games)} ហ្គេម)\\n"
        f"━━━━━━━━━━━━━━━━━━━━\\n"
        f"ជ្រើសរើសហ្គេមដែលចង់លុប ឬចុច <b>♻️ Reset Game ( Full )</b> ដើម្បីលុបទាំងអស់៖",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=kb)
    )

@dp.callback_query(F.data.startswith("del_g_run_"))
async def adm_del_game_run(call: CallbackQuery):
    gid = int(call.data.split("_")[3])
    game = db_query("SELECT name FROM games WHERE id=?", (gid,), fetch=True)
    gname = game[0] if game else "Game"

    db_query("DELETE FROM packages WHERE game_id=?", (gid,))
    db_query("DELETE FROM games WHERE id=?", (gid,))

    await call.answer(f"បានលុបហ្គេម {gname} និងកញ្ចប់ទាំងអស់ជោគជ័យ!", show_alert=True)
    rem_games = db_query("SELECT id, name FROM games", fetchall=True)
    if not rem_games:
        return await call.message.edit_text(
            f"{pemoji('6023773095284707791', '✅')} បានលុបហ្គេមទាំងអស់រួចរាល់! មិនមានហ្គេមនៅសល់ទេ។",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[IBtn("⚙️ Admin Panel", "back_admin", style=None)]])
        )
    await adm_del_game_cb(call)

@dp.callback_query(F.data == "del_g_reset_full")
async def adm_del_game_reset_full_confirm(call: CallbackQuery):
    kb = [
        [
            IBtn("✅ បញ្ជាក់ Reset Game ( Full )", "del_g_reset_full_exec", style=None),
            IBtn("ត្រលប់", "adm_del_game", style=None, icon_custom_emoji_id="5253997076169115797")
        ],
        [
            IBtn("⚙️ Admin Panel", "back_admin", style=None)
        ]
    ]
    await call.message.edit_text(
        "⚠️ <b>បញ្ជាក់ការ Reset Game ( Full )</b>\\n"
        "━━━━━━━━━━━━━━━━━━━━\\n"
        "តើអ្នកពិតជាចង់លុបហ្គេម និងកញ្ចប់ទាំងអស់ចោលម្ដងទាំងអស់មែនទេ?",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=kb)
    )

@dp.callback_query(F.data == "del_g_reset_full_exec")
async def adm_del_game_reset_full_exec(call: CallbackQuery):
    db_query("DELETE FROM packages")
    db_query("DELETE FROM games")
    await call.answer("បានលុបហ្គេម និងកញ្ចប់ទាំងអស់ដោយជោគជ័យ!", show_alert=True)
    await call.message.edit_text(
        f"{pemoji('6023773095284707791', '✅')} <b>បាន Reset Game ( Full ) រួចរាល់!</b>\\n"
        f"━━━━━━━━━━━━━━━━━━━━\\n"
        f"ហ្គេម និងកញ្ចប់ទាំងអស់ត្រូវបានលុបចេញពីប្រព័ន្ធទាំងស្រុង។",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[IBtn("⚙️ Admin Panel", "back_admin", style=None)]])
    )

# --- 5. START AND HOW TO BUY ---
@dp.callback_query(F.data == "adm_start_settings")
async def adm_start_settings_cb(call: CallbackQuery):
    cur_start = get_setting("start_text") or (
        f"{pemoji('5458904472598095631', '👋')} សួរស្ដីបង {{full_name}} !\\n\\n"
        f"{pemoji('6073244216522186277', '🤖')} សូមស្វារគមន៍បងមកកាន់ប្រព័ន្វ Topup Game ដោយស្វ័យប្រវត្តិ\\n"
        f"{pemoji('6071226041454564573', '👇')} សូមបងចុចបូតុងខាងក្រោមបានណា {pemoji('5231102735817918643', '🎮')}"
    )

    media_id = get_setting("start_media_id")
    media_type = get_setting("start_media_type")
    media_status = f"មាន ({media_type})" if media_id else "គ្មាន"

    text = (f"{pemoji('5258331647358540449', '✏️')} <b>Start and How to buy</b>\\n"
            f"━━━━━━━━━━━━━━━━━━━━\\n"
            f"Start បច្ចុប្បន្ន៖\\n{cur_start}\\n\\n"
            f"Media បច្ចុប្បន្ន៖ {media_status}\\n━━━━━━━━━━━━━━━━━━━━\\n"
            f"សូមជ្រើសរើសមុខងារកែប្រែខាងក្រោម៖")

    kb = [
        [
            IBtn("Edit Start", "adm_edit_start"),
            IBtn("Reset start", "adm_reset_start")
        ],
        [
            IBtn("Edit Video / photo / GIFs", "adm_edit_media"),
            IBtn("Reset Vdeo / GIF / Photo", "adm_reset_media")
        ],
        [
            IBtn("Back", "back_admin", icon_custom_emoji_id="5253997076169115797")
        ]
    ]
    await call.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

@dp.callback_query(F.data == "adm_edit_start")
async def adm_edit_start_cb(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text(
        "សូមវាយបញ្ចូលអត្ថបទសម្រាប់ /start ថ្មី (អាចប្រើ {name} ឬ {full_name} សម្រាប់ឈ្មោះអ្នកប្រើប្រាស់)៖\\n\\n(ឬចុច /cancel ដើម្បីបោះបង់)"
    )
    await state.set_state(AdminState.edit_start_text)

@dp.message(AdminState.edit_start_text)
async def adm_save_start_text(msg: Message, state: FSMContext):
    if msg.text and msg.text.strip() == "/cancel":
        await state.clear()
        return await msg.answer("បានបោះបង់!", reply_markup=main_menu(msg.from_user.id))

    set_setting("start_text", msg.text)
    await msg.answer("បានកែប្រែអត្ថបទ Start ថ្មីដោយជោគជ័យ!", reply_markup=admin_menu_kb())
    await state.clear()

@dp.callback_query(F.data == "adm_reset_start")
async def adm_reset_start_cb(call: CallbackQuery):
    set_setting("start_text", "")
    await call.answer("បាន Reset អត្ថបទ Start ទៅជាដើមវិញហើយ!", show_alert=True)
    await adm_start_settings_cb(call)

@dp.callback_query(F.data == "adm_edit_media")
async def adm_edit_media_cb(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text(
        "សូមផ្ញើ រូបភាព (Photo), វីដេអូ (Video) ឬ GIFs (Animation) មកទីនេះដើម្បីដាក់ពីលើអក្សរ Start៖\\n\\n(ឬចុច /cancel ដើម្បីបោះបង់)"
    )
    await state.set_state(AdminState.edit_start_media)

@dp.message(AdminState.edit_start_media, F.photo | F.video | F.animation | F.document)
async def adm_save_start_media(msg: Message, state: FSMContext):
    media_id = ""
    media_type = ""
    if msg.photo:
        media_id = msg.photo[-1].file_id
        media_type = "photo"
    elif msg.video:
        media_id = msg.video.file_id
        media_type = "video"
    elif msg.animation:
        media_id = msg.animation.file_id
        media_type = "animation"
    elif msg.document:
        media_id = msg.document.file_id
        media_type = "animation"

    set_setting("start_media_id", media_id)
    set_setting("start_media_type", media_type)

    await msg.answer(f"បានកំណត់ Media ({media_type}) សម្រាប់ Start ដោយជោគជ័យ!", reply_markup=admin_menu_kb())
    await state.clear()

@dp.callback_query(F.data == "adm_reset_media")
async def adm_reset_media_cb(call: CallbackQuery):
    set_setting("start_media_id", "")
    set_setting("start_media_type", "")
    await call.answer("បានដក Media ចេញពី Start រួចរាល់!", show_alert=True)
    await adm_start_settings_cb(call)

# --- 6. គ្រប់គ្រងទូទៅ (GENERAL SYSTEM SETTINGS) ---
@dp.callback_query(F.data == "adm_general_menu")
async def adm_general_menu_cb(call: CallbackQuery):
    is_mtn = get_setting("maintenance_mode") == "1"
    mtn_btn_text = "បើក ជួលជុល" if is_mtn else "បិទ ជួលជុល"
    mtn_style = "success" if is_mtn else "danger"

    kb = [
        [
            IBtn("Broadcart", "adm_broadcast"),
            IBtn("ស្ថានភាព API game", "adm_api_status")
        ],
        [
            IBtn("ដាក់ប្រាក់ User", "adm_add_bal"),
            IBtn("ដកប្រាក់ User", "adm_rem_bal")
        ],
        [
            IBtn("ប្រាក់ចំណូល", "adm_income"),
            IBtn(mtn_btn_text, "adm_toggle_mtn")
        ],
        [
            IBtn("📦 Order", "adm_orders_list")
        ],
        [
            IBtn("Back", "back_admin", icon_custom_emoji_id="5253997076169115797")
        ]
    ]

    text = (f"{pemoji('5444869180899752137', '⚙️')} <b>គ្រប់គ្រងទូទៅ (General Settings)</b>\\n"
            f"━━━━━━━━━━━━━━━━━━━━\\n"
            f"សូមជ្រើសរើសមុខងារខាងក្រោម៖")
    await call.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

# Broadcast
@dp.callback_query(F.data == "adm_broadcast")
async def adm_bcast_cb(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text(
        "<b>Broadcast ផ្ញើសារទៅកាន់ User ទាំងអស់</b>\\n"
        "━━━━━━━━━━━━━━━━━━━━\\n"
        "សូមផ្ញើសារដែលអ្នកចង់ Broadcast (អាចជា អត្ថបទ, រូបភាព, វីដេអូ, GIFs, Sticker, ឬ សំឡេង/Voice)៖\\n\\n"
        "(ឬចុច /cancel ដើម្បីបោះបង់)"
    )
    await state.set_state(AdminState.bc_msg)

@dp.message(AdminState.bc_msg)
async def adm_exec_bcast(msg: Message, state: FSMContext, bot: Bot):
    if msg.text and msg.text.strip() == "/cancel":
        await state.clear()
        return await msg.answer("បានបោះបង់!", reply_markup=main_menu(msg.from_user.id))

    users = db_query("SELECT id FROM users", fetchall=True)
    status_msg = await msg.answer("កំពុងផ្ញើសារទៅកាន់ Users ទាំងអស់...")
    ok = 0
    fail = 0
    for u in users:
        try:
            await msg.copy_to(chat_id=u[0])
            ok += 1
            await asyncio.sleep(0.04)
        except Exception:
            fail += 1

    try: await bot.delete_message(msg.chat.id, status_msg.message_id)
    except Exception: pass

    await msg.answer(
        f"{pemoji('6023773095284707791', '✅')} បានផ្ញើសារជោគជ័យទៅកាន់ User ចំនួន <b>{ok}</b> នាក់! (បរាជ័យ: {fail})",
        reply_markup=admin_menu_kb()
    )
    await state.clear()

# ស្ថានភាព API Topup & ប្ដូរ Topup Key
@dp.callback_query(F.data == "adm_api_status")
async def adm_api_status_cb(call: CallbackQuery):
    topup_api = get_setting("topup_api") or "https://khmer-topup.com/api/v1"
    topup_key = get_setting("topup_key") or "kt_92a981610e7ba1ebb35447447057406ab8ce1536"
    prof = await api_topup_me()

    if prof and "username" in prof:
        uname = prof.get("username", "Unknown")
        bal = float(prof.get("balance", 0.0))
        role = prof.get("role", "reseller")
        curr = prof.get("currency", "USD")
        text = (f"{pemoji('5335054400513649848', '🔑')} <b>ស្ថានភាព TOPUP API (khmer-topup.com)</b>\\n"
                f"━━━━━━━━━━━━━━━━━━━━\\n"
                f"API URL: <b>{topup_api}</b>\\n"
                f"Reseller: <b>{uname}</b>\\n"
                f"សមតុល្យ API: <b>${bal:.2f} {curr}</b>\\n"
                f"Role: <b>{role}</b>\\n"
                f"Topup Key: <code>{topup_key}</code>")
    else:
        text = (f"<b>មិនអាចភ្ជាប់ទៅកាន់ TOPUP API បានទេ!</b>\\n"
                f"━━━━━━━━━━━━━━━━━━━━\\n"
                f"API URL: {topup_api}\\n"
                f"Topup Key: <code>{topup_key}</code>\\n\\n"
                f"សូមពិនិត្យមើល Topup Key ឡើងវិញ។")

    kb = [
        [IBtn("ប្ដូរ Topup API Key", "adm_change_topup_key")],
        [IBtn("ត្រលប់", "adm_general_menu", icon_custom_emoji_id="5253997076169115797")]
    ]
    await call.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

@dp.callback_query(F.data == "adm_change_topup_key")
async def adm_change_topup_key_cb(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("សូមវាយបញ្ចូល API Key ថ្មីរបស់អ្នក (khmer-topup.com)៖\\n\\n(ឬចុច /cancel ដើម្បីបោះបង់)")
    await state.set_state(AdminState.set_topup_key)

@dp.message(AdminState.set_topup_key)
async def adm_save_topup_key(msg: Message, state: FSMContext):
    if msg.text and msg.text.strip() == "/cancel":
        await state.clear()
        return await msg.answer("បានបោះបង់!", reply_markup=main_menu(msg.from_user.id))

    new_key = msg.text.strip()
    set_setting("topup_key", new_key)
    await msg.answer(f"{pemoji('6023773095284707791', '✅')} បានកំណត់ Topup API Key ថ្មីដោយជោគជ័យ!\\n<code>{new_key}</code>", reply_markup=admin_menu_kb())
    await state.clear()

# ដាក់ប្រាក់ / ដកប្រាក់ User
@dp.callback_query(F.data == "adm_add_bal")
async def adm_add_bal_cb(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("សូមបញ្ចូល ID របស់ User ដែលចង់បញ្ចូលលុយឲ្យ៖\\n\\n(ឬចុច /cancel ដើម្បីបោះបង់)")
    await state.set_state(AdminState.bal_uid)

@dp.message(AdminState.bal_uid)
async def adm_add_bal_uid(msg: Message, state: FSMContext):
    if msg.text and msg.text.strip() == "/cancel":
        await state.clear()
        return await msg.answer("បានបោះបង់!", reply_markup=main_menu(msg.from_user.id))

    try: uid = int(msg.text.strip())
    except Exception: return await msg.answer("ID ត្រូវតែជាលេខ៖")

    u = db_query("SELECT id, name, balance FROM users WHERE id=?", (uid,), fetch=True)
    if not u:
        return await msg.answer(f"រកមិនឃើញ User ID {uid} នៅក្នុងប្រព័ន្ធទេ!")

    await state.update_data(b_uid=uid)
    await msg.answer(f"User: {u[1]} (ID: <code>{uid}</code>)\\nសមតុល្យបច្ចុប្បន្ន: ${u[2]:.2f}\\n\\nសូមវាយចំនួនលុយដែលចង់បញ្ចូល (USD) ឧ. 10 ឬ 5.50 ៖")
    await state.set_state(AdminState.bal_amt)

@dp.message(AdminState.bal_amt)
async def adm_add_bal_amt(msg: Message, state: FSMContext, bot: Bot):
    if msg.text and msg.text.strip() == "/cancel":
        await state.clear()
        return await msg.answer("បានបោះបង់!", reply_markup=main_menu(msg.from_user.id))

    try:
        amt = float(msg.text.strip().replace("$", ""))
        if amt <= 0: raise ValueError
    except Exception:
        return await msg.answer("ចំនួនលុយត្រូវតែជាលេខវិជ្ជមាន (ឧ. 5 ឬ 10.5)៖")

    data = await state.get_data()
    uid = data['b_uid']
    db_query("UPDATE users SET balance=balance+? WHERE id=?", (amt, uid))
    u = db_query("SELECT balance FROM users WHERE id=?", (uid,), fetch=True)

    try:
        await bot.send_message(uid, f"{pemoji('6023773095284707791', '✅')} គណនីរបស់អ្នកត្រូវបានបញ្ចូលទឹកប្រាក់ចំនួន <b>+${amt:.2f}</b> ដោយ Admin!\\nសមតុល្យបច្ចុប្បន្ន៖ ${u[0]:.2f}")
    except Exception: pass

    await msg.answer(
        f"{pemoji('6023773095284707791', '✅')} បានបញ្ចូលប្រាក់ចំនួន <b>${amt:.2f}</b> ឲ្យ User ID <code>{uid}</code> ជោគជ័យ!\\nសមតុល្យថ្មី៖ ${u[0]:.2f}",
        reply_markup=admin_menu_kb()
    )
    await state.clear()

@dp.callback_query(F.data == "adm_rem_bal")
async def adm_rem_bal_cb(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("សូមបញ្ចូល ID របស់ User ដែលចង់ដកលុយចេញ៖\\n\\n(ឬចុច /cancel ដើម្បីបោះបង់)")
    await state.set_state(AdminState.rem_bal_uid)

@dp.message(AdminState.rem_bal_uid)
async def adm_rem_bal_uid_input(msg: Message, state: FSMContext):
    if msg.text and msg.text.strip() == "/cancel":
        await state.clear()
        return await msg.answer("បានបោះបង់!", reply_markup=main_menu(msg.from_user.id))

    try: uid = int(msg.text.strip())
    except Exception: return await msg.answer("ID ត្រូវតែជាលេខ៖")

    u = db_query("SELECT id, name, balance FROM users WHERE id=?", (uid,), fetch=True)
    if not u:
        return await msg.answer(f"រកមិនឃើញ User ID {uid} នៅក្នុងប្រព័ន្ធទេ!")

    await state.update_data(rem_uid=uid)
    await msg.answer(f"User: {u[1]} (ID: <code>{uid}</code>)\\nសមតុល្យបច្ចុប្បន្ន: ${u[2]:.2f}\\n\\nសូមវាយចំនួនលុយដែលចង់ដកចេញ (USD) ឧ. 5 ឬ 2.50 ៖")
    await state.set_state(AdminState.rem_bal_amt)

@dp.message(AdminState.rem_bal_amt)
async def adm_rem_bal_amt_input(msg: Message, state: FSMContext, bot: Bot):
    if msg.text and msg.text.strip() == "/cancel":
        await state.clear()
        return await msg.answer("បានបោះបង់!", reply_markup=main_menu(msg.from_user.id))

    try:
        amt = float(msg.text.strip().replace("$", ""))
        if amt <= 0: raise ValueError
    except Exception:
        return await msg.answer("ចំនួនលុយត្រូវតែជាលេខវិជ្ជមាន (ឧ. 5 ឬ 2.5)៖")

    data = await state.get_data()
    uid = data['rem_uid']
    u = db_query("SELECT balance FROM users WHERE id=?", (uid,), fetch=True)
    if u[0] < amt:
        return await msg.answer(f"សមតុល្យ User មានតែ ${u[0]:.2f} ប៉ុណ្ណោះ មិនអាចដក ${amt:.2f} បានទេ!")

    db_query("UPDATE users SET balance=balance-? WHERE id=?", (amt, uid))
    new_u = db_query("SELECT balance FROM users WHERE id=?", (uid,), fetch=True)

    try:
        await bot.send_message(uid, f"គណនីរបស់អ្នកត្រូវបានកាត់ដកប្រាក់ចំនួន <b>-${amt:.2f}</b> ដោយ Admin!\\nសមតុល្យបច្ចុប្បន្ន៖ ${new_u[0]:.2f}")
    except Exception: pass

    await msg.answer(
        f"{pemoji('6023773095284707791', '✅')} បានដកប្រាក់ចំនួន <b>${amt:.2f}</b> ពី User ID <code>{uid}</code> ជោគជ័យ!\\nសមតុល្យថ្មី៖ ${new_u[0]:.2f}",
        reply_markup=admin_menu_kb()
    )
    await state.clear()

# ប្រាក់ចំណូល (Income)
@dp.callback_query(F.data == "adm_income")
async def adm_income_cb(call: CallbackQuery):
    inc_dep = db_query("SELECT SUM(amount) FROM deposits WHERE status='PAID'", fetch=True)
    total_dep = inc_dep[0] if inc_dep and inc_dep[0] else 0.0

    inc_ord = db_query("SELECT SUM(price), COUNT(*) FROM orders WHERE status='COMPLETED'", fetch=True)
    total_ord = inc_ord[0] if inc_ord and inc_ord[0] else 0.0
    ord_cnt = inc_ord[1] if inc_ord and inc_ord[1] else 0

    u_cnt = db_query("SELECT COUNT(*) FROM users", fetch=True)[0]

    text = (f"<b>ស្ថិតិ និងប្រាក់ចំណូលសរុប</b>\\n"
            f"━━━━━━━━━━━━━━━━━━━━\\n"
            f"ប្រាក់បញ្ចូលសរុប (Deposits): <b>${total_dep:.2f}</b>\\n"
            f"ការទិញពេជ្រសរុប (Orders): <b>${total_ord:.2f}</b>\\n"
            f"ចំនួនការបញ្ជាទិញជោគជ័យ: <b>{ord_cnt} ដង</b>\\n"
            f"អតិថិជនសរុប: <b>{u_cnt} នាក់</b>")
    await call.answer(f"ប្រាក់បញ្ចូល: ${total_dep:.2f} | ការទិញ: ${total_ord:.2f}", show_alert=True)

# បិទ/បើក ជួសជុល (Maintenance Mode)
@dp.callback_query(F.data == "adm_toggle_mtn")
async def adm_toggle_mtn_cb(call: CallbackQuery, state: FSMContext):
    cur = get_setting("maintenance_mode")
    if cur == "1":
        set_setting("maintenance_mode", "0")
        await call.answer("បានបើកដំណើរការ Bot ឡើងវិញជោគជ័យ! User អាចប្រើប្រាស់ Bot ធម្មតា។", show_alert=True)
        await adm_general_menu_cb(call)
    else:
        await call.message.edit_text(
            "<b>បិទដំណើរការ Bot ដើម្បីជួសជុល (Maintenance Mode)</b>\\n"
            "━━━━━━━━━━━━━━━━━━━━\\n"
            "សូមវាយបញ្ចូលសារជូនដំណឹងប្រាប់ User ពេលពួកគេចុច /start ៖\\n\\n"
            "(ឬវាយពាក្យ 'skip' ដើម្បីប្រើសារលំនាំដើម)\\n"
            "(ឬចុច /cancel ដើម្បីបោះបង់)"
        )
        await state.set_state(AdminState.set_maintenance_text)

@dp.message(AdminState.set_maintenance_text)
async def adm_save_mtn_text(msg: Message, state: FSMContext):
    if msg.text and msg.text.strip() == "/cancel":
        await state.clear()
        return await msg.answer("បានបោះបង់!", reply_markup=main_menu(msg.from_user.id))

    if msg.text.strip().lower() == 'skip':
        mtn_text = "ប្រព័ន្ធកំពុងស្ថិតក្នុងការជួសជុល និងថែទាំបណ្ដោះអាសន្ន។ សូមអភ័យទោសចំពោះការរំខាន។"
    else:
        mtn_text = msg.text.strip()

    set_setting("maintenance_mode", "1")
    set_setting("maintenance_text", mtn_text)

    await msg.answer(
        f"{pemoji('6023773095284707791', '✅')} បានបិទដំណើរការ Bot ដើម្បីជួសជុលជោគជ័យ!\\nUser ធម្មតានឹងមិនអាចប្រើប្រាស់ Bot បានឡើយរហូតដល់អ្នកបើកឡើងវិញ។",
        reply_markup=admin_menu_kb()
    )
    await state.clear()

# --- 7. PAYMENT ABA (Khmer System API) ---
@dp.callback_query(F.data == "adm_payment_aba")
async def adm_payment_aba_cb(call: CallbackQuery):
    aba_enabled = get_setting("aba_pay_enabled") == "1"
    static_qr_enabled = get_setting("static_qr_enabled") == "1"
    status_text = "កំពុងបើក (Active)" if aba_enabled else "កំពុងបិទ (Disabled)"
    qr_status_text = "កំពុងបើក (Active)" if static_qr_enabled else "កំពុងបិទ (Disabled)"
    api_key = get_setting("aba_api_key") or "មិនទាន់កំណត់"
    merchant_id = get_setting("aba_merchant_id") or "មិនទាន់កំណត់"

    text = (f"{pemoji('6138932923815960721', '💳')} <b>ការកំណត់ ABA AUTO PAYMENT (Khmer System)</b>\\n"
            f"━━━━━━━━━━━━━━━━━━━━\\n"
            f"API Base: <code>https://khmer-system.com</code>\\n"
            f"ស្ថានភាព ABA: <b>{status_text}</b>\\n"
            f"ស្ថានភាព KHQR ផ្ទាល់ដៃ: <b>{qr_status_text}</b>\\n"
            f"Merchant ID: <code>{merchant_id}</code>\\n"
            f"API Key: <code>{api_key}</code>\\n\\n"
            f"សូមជ្រើសរើសមុខងារកែប្រែខាងក្រោម៖")

    tgl_btn_text = "បិទ ABA PAY" if aba_enabled else "បើក ABA PAY"
    qr_btn_text = "បិទ QR" if static_qr_enabled else "បើក QR"

    kb = [
        [
            IBtn("កំណត់ ABA API Key", "set_aba_key_btn", style=None),
            IBtn("កំណត់ Merchant ID", "set_aba_merchant_btn", style=None)
        ],
        [
            IBtn(tgl_btn_text, "toggle_aba_from_payment", style=None),
            IBtn("កំណត់ QR ផ្ទាល់ដៃ", "adm_set_qr_img", style=None)
        ],
        [
            IBtn(qr_btn_text, "toggle_static_qr", style=None)
        ],
        [
            IBtn("Back", "back_admin", style=None, icon_custom_emoji_id="5253997076169115797")
        ]
    ]

    await call.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

@dp.callback_query(F.data == "set_aba_key_btn")
async def set_aba_key_cb(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("សូមវាយបញ្ចូល ABA API Key (Khmer System) របស់អ្នក៖\\n\\n(ឬចុច /cancel ដើម្បីបោះបង់)")
    await state.set_state(AdminState.set_aba_key)

@dp.message(AdminState.set_aba_key)
async def save_aba_key_msg(msg: Message, state: FSMContext):
    if msg.text and msg.text.strip() == "/cancel":
        await state.clear()
        return await msg.answer("បានបោះបង់!", reply_markup=main_menu(msg.from_user.id))

    set_setting("aba_api_key", msg.text.strip())
    await msg.answer(f"{pemoji('6023773095284707791', '✅')} បានរក្សាទុក ABA API Key ជោគជ័យ!", reply_markup=admin_menu_kb())
    await state.clear()

@dp.callback_query(F.data == "set_aba_merchant_btn")
async def set_aba_merchant_cb(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("សូមវាយបញ្ចូល ABA Merchant ID (Khmer System) របស់អ្នក៖\\n\\n(ឬចុច /cancel ដើម្បីបោះបង់)")
    await state.set_state(AdminState.set_aba_merchant)

@dp.message(AdminState.set_aba_merchant)
async def save_aba_merchant_msg(msg: Message, state: FSMContext):
    if msg.text and msg.text.strip() == "/cancel":
        await state.clear()
        return await msg.answer("បានបោះបង់!", reply_markup=main_menu(msg.from_user.id))

    set_setting("aba_merchant_id", msg.text.strip())
    await msg.answer(f"{pemoji('6023773095284707791', '✅')} បានរក្សាទុក ABA Merchant ID ជោគជ័យ!", reply_markup=admin_menu_kb())
    await state.clear()

@dp.callback_query(F.data == "toggle_aba_from_payment")
async def toggle_aba_from_payment_cb(call: CallbackQuery):
    cur = get_setting("aba_pay_enabled")
    new_status = "0" if cur == "1" else "1"
    set_setting("aba_pay_enabled", new_status)
    msg_text = "បានបើក ABA PAY រួចរាល់!" if new_status == "1" else "បានបិទ ABA PAY រួចរាល់!"
    await call.answer(msg_text, show_alert=True)
    await adm_payment_aba_cb(call)

# --- 8. គ្រុបគ្រង ( អេតមីន ) ---
@dp.callback_query(F.data == "adm_admin")
async def adm_admin(call: CallbackQuery):
    kb = [
        [
            IBtn("អេត អេតមីន", "add_adm", icon_custom_emoji_id="5895592588064328942"), 
            IBtn("ដក អេតមីន", "del_adm", icon_custom_emoji_id="6176808917549453468")
        ],
        [
            IBtn("Back", "back_admin", icon_custom_emoji_id="5253997076169115797")
        ]
    ]
    await call.message.edit_text(f"{pemoji('5895592588064328942', '👑')} <b>គ្រុបគ្រង អេតមីន:</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

@dp.callback_query(F.data == "adm_set_qr_img")
async def adm_set_qr_img(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("សូមផ្ញើរូបភាព KHQR សម្រាប់អតិថិជនផ្ទេរលុយផ្ទាល់ដៃ៖\\n\\n(ឬចុច /cancel ដើម្បីបោះបង់)")
    await state.set_state(AdminState.static_qr_img)

@dp.message(AdminState.static_qr_img, F.photo)
async def adm_set_qr_img_sv(msg: Message, state: FSMContext):
    set_setting("static_qr_file_id", msg.photo[-1].file_id)
    await msg.answer(f"{pemoji('6023773095284707791', '✅')} បានកំណត់រូបភាព KHQR រួចរាល់!", reply_markup=admin_menu_kb())
    await state.clear()

@dp.callback_query(F.data == "add_adm")
async def add_adm(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("សូមវាយបញ្ជូល ID របស់អ្នកដែលចង់តម្លើងជា Admin:")
    await state.set_state(AdminState.add_adm_uid)

@dp.message(AdminState.add_adm_uid)
async def execute_add_adm(msg: Message, state: FSMContext, bot: Bot):
    try:
        new_adm_id = int(msg.text.strip())
        db_query("UPDATE users SET is_admin=1 WHERE id=?", (new_adm_id,))
        await msg.answer(f"{pemoji('6023773095284707791', '✅')} ជោគជ័យ! អ្នកប្រើប្រាស់នេះបានក្លាយជា Admin ហើយ។")
        try:
            text_notify = "អបអរសាទរ! អ្នកត្រូវបានតែងតាំងជា Admin។ នេះគឺជាម៉ឺនុយថ្មីរបស់អ្នកដែលមានប៊ូតុង ADMIN PANEL៖"
            await bot.send_message(chat_id=new_adm_id, text=text_notify, reply_markup=main_menu(new_adm_id))
        except: pass
    except:
        await msg.answer("ID ត្រូវតែជាលេខ!")
    await state.clear()

@dp.callback_query(F.data == "del_adm")
async def del_adm(call: CallbackQuery):
    adms = db_query("SELECT id, name FROM users WHERE is_admin=1", fetchall=True)
    kb = [[IBtn(f"ដក {a[1]}", f"rmadm_{a[0]}")] for a in adms]
    kb.append([IBtn("Back", "adm_admin", icon_custom_emoji_id="5253997076169115797")])
    await call.message.edit_text("ជ្រើសរើស Admin ដើម្បីដកសិទ្ធិ៖", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

@dp.callback_query(F.data.startswith("rmadm_"))
async def execute_del_adm(call: CallbackQuery):
    uid = int(call.data.split("_")[1])
    if uid == get_admin_id(): return await call.answer("មិនអាចដកសិទ្ធិម្ចាស់ដើមបានទេ!", show_alert=True)
    db_query("UPDATE users SET is_admin=0 WHERE id=?", (uid,))
    await call.answer("បានដកសិទ្ធិ Admin ជោគជ័យ!", show_alert=True)
    await del_adm(call)

# =====================================================================

# --- 9. បិទ/បើក Static QR ---
@dp.callback_query(F.data == "toggle_static_qr")
async def toggle_static_qr_cb(call: CallbackQuery):
    cur = get_setting("static_qr_enabled")
    new_status = "0" if cur == "1" else "1"
    set_setting("static_qr_enabled", new_status)
    msg_text = "បានបើក QR រួចរាល់! ប៊ូតុង បង់ប្រាក់ KHQR នឹងបង្ហាញវិញ។" if new_status == "1" else "បានបិទ QR រួចរាល់! ប៊ូតុង បង់ប្រាក់ KHQR នឹងត្រូវលាក់។"
    await call.answer(msg_text, show_alert=True)
    await adm_payment_aba_cb(call)

# --- 10. 📦 Order & ♻️ Reset Order ---
@dp.callback_query(F.data == "adm_orders_list")
async def adm_orders_list_cb(call: CallbackQuery):
    orders = db_query("SELECT id, user_id, game, pack, price, status, ref_id, date FROM orders ORDER BY id DESC LIMIT 15", fetchall=True)
    total_cnt = db_query("SELECT COUNT(*) FROM orders", fetch=True)[0]

    if not orders:
        kb = [
            [IBtn("Back", "adm_general_menu", style=None, icon_custom_emoji_id="5253997076169115797")]
        ]
        return await call.message.edit_text("📦 <b>បញ្ជីការបញ្ជាទិញរបស់ភ្ញៀវ (Orders)</b>\\n━━━━━━━━━━━━━━━━━━━━\\nមិនទាន់មានការបញ្ជាទិញនៅឡើយទេ!", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

    text = f"📦 <b>ការបញ្ជាទិញរបស់ភ្ញៀវ (15 ចុងក្រោយ / សរុប {total_cnt})</b>\\n━━━━━━━━━━━━━━━━━━━━\\n"
    for o in orders:
        text += f"#{o[0]} | ID: <code>{o[1]}</code> | {o[2]} ({o[3]})\\n💵 ${o[4]:.2f} | {o[5]} | {o[7]}\\nRef: <code>{o[6]}</code>\\n━━━━━━━━━━━━━━━━━━━━\\n"

    kb = [
        [IBtn("♻️ Reset Order", "adm_reset_orders_confirm", style=None)],
        [IBtn("Back", "adm_general_menu", style=None, icon_custom_emoji_id="5253997076169115797")]
    ]
    await call.message.edit_text(text[:4000], reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

@dp.callback_query(F.data == "adm_reset_orders_confirm")
async def adm_reset_orders_confirm_cb(call: CallbackQuery):
    kb = [
        [
            IBtn("✅ បញ្ជាក់ Reset Order", "adm_reset_orders_exec", style=None),
            IBtn("ត្រលប់", "adm_orders_list", style=None, icon_custom_emoji_id="5253997076169115797")
        ]
    ]
    await call.message.edit_text(
        "⚠️ <b>បញ្ជាក់ការ Reset ទិន្នន័យ Order</b>\\n━━━━━━━━━━━━━━━━━━━━\\nតើអ្នកពិតជាចង់លុបទិន្នន័យ Order ចាស់ៗទាំងអស់មែនទេ?",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=kb)
    )

@dp.callback_query(F.data == "adm_reset_orders_exec")
async def adm_reset_orders_exec_cb(call: CallbackQuery):
    db_query("DELETE FROM orders")
    db_query("UPDATE users SET total_orders=0, total_spent=0, last_order_date=NULL")
    await call.answer("បាន Reset ទិន្នន័យ Order ចាស់ៗទាំងអស់ដោយជោគជ័យ!", show_alert=True)
    await adm_orders_list_cb(call)

# --- 11. 🎨 CUSTOM EMOJI (PREMIUM) ---
def _get_all_custom_emoji_items():
    items = []
    custom_count = 0
    for key, label, default_id in CUSTOM_EMOJI_BUTTONS:
        val = get_setting(f"ce_{key}")
        is_set = bool(val and str(val).strip())
        if is_set:
            custom_count += 1
        items.append(("btn", key, label, is_set, val if is_set else default_id))

    games = db_query("SELECT id, name, emoji_id FROM games ORDER BY id ASC", fetchall=True)
    for gid, gname, gemoji in games:
        is_set = bool(gemoji and str(gemoji).strip() and str(gemoji).strip() != "6131808852972144634")
        if is_set:
            custom_count += 1
        items.append(("game", str(gid), f"🎮 {gname}", is_set, gemoji if is_set else "6131808852972144634"))
    return items, custom_count

async def show_custom_emoji_menu(call: CallbackQuery, page: int = 0):
    items, custom_count = _get_all_custom_emoji_items()
    per_page = 16
    start = page * per_page
    end = start + per_page
    page_items = items[start:end]

    text = (
        f"🎨 Custom Emoji (Premium)\\n"
        f"━━━━━━━━━━━━━━━━━━━━\\n"
        f"✅ = កំណត់រួច · ▫️ = ប្រើ Emoji ដើម\\n"
        f"🎯 កំណត់រួច: {custom_count} ប៊ូតុង\\n"
        f"━━━━━━━━━━━━━━━━━━━━\\n"
        f"សូមជ្រើសរើសប៊ូតុងដែលចង់ដូរ Emoji៖"
    )

    kb = []
    row = []
    for kind, item_id, label, is_set, current_eid in page_items:
        mark = "✅" if is_set else "▫️"
        cb = f"ce_edit_btn_{item_id}" if kind == "btn" else f"ce_edit_game_{item_id}"
        row.append(IBtn(f"{mark} {label}", cb, style=None))
        if len(row) == 2:
            kb.append(row)
            row = []
    if row:
        kb.append(row)

    nav_row = []
    if page > 0:
        nav_row.append(IBtn("⬅️ ថយទំព័រ", f"ce_page_{page-1}", style=None))
    if end < len(items):
        nav_row.append(IBtn("ទំព័រ​បន្ទាប់ ➡️", f"ce_page_{page+1}", style=None))
    if nav_row:
        kb.append(nav_row)

    kb.append([
        IBtn("♻️ Reset Emoji", "ce_reset_all", style=None),
        IBtn("Back", "back_admin", style=None, icon_custom_emoji_id="5253997076169115797")
    ])

    await call.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

@dp.callback_query(F.data == "adm_custom_emoji")
async def adm_custom_emoji_cb(call: CallbackQuery, state: FSMContext):
    await state.clear()
    await show_custom_emoji_menu(call, page=0)

@dp.callback_query(F.data.startswith("ce_page_"))
async def ce_page_cb(call: CallbackQuery):
    page = int(call.data.split("_")[2])
    await show_custom_emoji_menu(call, page=page)

@dp.callback_query(F.data == "ce_reset_all")
async def ce_reset_all_cb(call: CallbackQuery):
    for key, _, _ in CUSTOM_EMOJI_BUTTONS:
        set_setting(f"ce_{key}", "")
    db_query("UPDATE games SET emoji_id=NULL")
    await call.answer("បាន Reset Emoji ទាំងអស់ទៅជាដើមវិញហើយ!", show_alert=True)
    await show_custom_emoji_menu(call, page=0)

@dp.callback_query(F.data.startswith("ce_edit_btn_"))
async def ce_edit_btn_cb(call: CallbackQuery, state: FSMContext):
    key = call.data[len("ce_edit_btn_"):]
    label = next((lbl for k, lbl, _ in CUSTOM_EMOJI_BUTTONS if k == key), key)
    await state.update_data(ce_kind="btn", ce_target=key, ce_label=label)
    await state.set_state(AdminState.set_custom_emoji)
    text = (
        f"🎨 ដូរ Emoji សម្រាប់ប៊ូតុង: {label}\\n"
        f"━━━━━━━━━━━━━━━━━━━━\\n"
        f"សូមផ្ញើ Emoji Premium មកផ្ទាល់ (បើអ្នកមាន Telegram Premium)\\n"
        f"ឬផ្ញើលេខ custom_emoji_id ដែលបានពី @ShowJsonBot\\n\\n"
        f"ឧទាហរណ៍\\n"
        f"•5391044040860906456\\n\\n"
        f"🗑️ ផ្ញើ remove ដើម្បីត្រឡប់ទៅ Emoji ដើម\\n"
        f"❌ ចុច /cancel ដើម្បីបោះបង់"
    )
    await call.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
        IBtn("ត្រលប់", "adm_custom_emoji", style=None, icon_custom_emoji_id="5253997076169115797")
    ]]))

@dp.callback_query(F.data.startswith("ce_edit_game_"))
async def ce_edit_game_cb(call: CallbackQuery, state: FSMContext):
    gid = int(call.data[len("ce_edit_game_"):])
    g = db_query("SELECT name FROM games WHERE id=?", (gid,), fetch=True)
    label = g[0] if g else f"Game #{gid}"
    await state.update_data(ce_kind="game", ce_target=str(gid), ce_label=label)
    await state.set_state(AdminState.set_custom_emoji)
    text = (
        f"🎨 ដូរ Emoji សម្រាប់ប៊ូតុង: {label}\\n"
        f"━━━━━━━━━━━━━━━━━━━━\\n"
        f"សូមផ្ញើ Emoji Premium មកផ្ទាល់ (បើអ្នកមាន Telegram Premium)\\n"
        f"ឬផ្ញើលេខ custom_emoji_id ដែលបានពី @ShowJsonBot\\n\\n"
        f"ឧទាហរណ៍\\n"
        f"•5391044040860906456\\n\\n"
        f"🗑️ ផ្ញើ remove ដើម្បីត្រឡប់ទៅ Emoji ដើម\\n"
        f"❌ ចុច /cancel ដើម្បីបោះបង់"
    )
    await call.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
        IBtn("ត្រលប់", "adm_custom_emoji", style=None, icon_custom_emoji_id="5253997076169115797")
    ]]))

@dp.callback_query(F.data == "ce_preview_noop")
async def ce_preview_noop_cb(call: CallbackQuery):
    await call.answer("👁 នេះជាការបង្ហាញសាកល្បង Emoji Premium!", show_alert=False)

@dp.message(AdminState.set_custom_emoji)
async def ce_save_custom_emoji_msg(msg: Message, state: FSMContext):
    txt = (msg.text or "").strip()
    if txt == "/cancel":
        await state.clear()
        return await msg.answer("បានបោះបង់!", reply_markup=main_menu(msg.from_user.id))

    data = await state.get_data()
    kind = data.get("ce_kind")
    target = data.get("ce_target")
    label = data.get("ce_label", "Button")

    if txt.lower() == "remove":
        if kind == "btn":
            set_setting(f"ce_{target}", "")
            default_id = next((d for k, _, d in CUSTOM_EMOJI_BUTTONS if k == target), "")
        else:
            db_query("UPDATE games SET emoji_id=NULL WHERE id=?", (int(target),))
            default_id = "5427168083074628963"

        await state.clear()
        return await msg.answer(
            f"✅ បានត្រឡប់ទៅ Emoji ដើមរួចរាល់!\\n━━━━━━━━━━━━━━━━━━━━\\n- ប៊ូតុង: {label}",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [IBtn(label, "ce_preview_noop", style=None, icon_custom_emoji_id=default_id or None)],
                [IBtn("⚙️Admin Panel", "back_admin", style=None)]
            ])
        )

    emoji_id = None
    if msg.entities:
        for ent in msg.entities:
            if getattr(ent, "type", None) == "custom_emoji" and getattr(ent, "custom_emoji_id", None):
                emoji_id = str(ent.custom_emoji_id)
                break
    if not emoji_id and txt.isdigit():
        emoji_id = txt

    if not emoji_id:
        return await msg.answer("❌ ទម្រង់មិនត្រឹមត្រូវ! សូមផ្ញើ Emoji Premium ផ្ទាល់ ឬលេខ custom_emoji_id (ឧ. 5391044040860906456) ឬផ្ញើ remove។")

    if kind == "btn":
        set_setting(f"ce_{target}", emoji_id)
    else:
        db_query("UPDATE games SET emoji_id=? WHERE id=?", (emoji_id, int(target)))

    await state.clear()
    res_text = (
        f"✅ បានដូរ Emoji រួចរាល់!\\n"
        f"━━━━━━━━━━━━━━━━━━━━\\n"
        f"- ប៊ូតុង: {label}\\n"
        f"- Emoji ID: <code>{emoji_id}</code>\\n"
        f"━━━━━━━━━━━━━━━━━━━━\\n"
        f"👁 ខាងក្រោមនេះជាការបង្ហាញសាកល្បង៖"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(label, "ce_preview_noop", style=None, icon_custom_emoji_id=emoji_id)],
        [IBtn("⚙️Admin Panel", "back_admin", style=None)]
    ])
    await msg.answer(res_text, reply_markup=kb)


# --- 12. CLONE BOT & MY BOT (IN-PROCESS ASYNCIO) ---
async def _clone_polling_loop(clone_bot: Bot, db_path: str, clone_admin_id: int):
    _bot_configs[clone_bot.id] = (db_path, clone_admin_id, True)
    try:
        await clone_bot.delete_webhook(drop_pending_updates=True)
        offset = None
        while True:
            try:
                updates = await clone_bot.get_updates(
                    offset=offset,
                    timeout=30,
                    allowed_updates=dp.resolve_used_update_types()
                )
                for upd in updates:
                    offset = upd.update_id + 1
                    asyncio.create_task(dp.feed_update(clone_bot, upd))
            except asyncio.CancelledError:
                raise
            except Exception as e:
                logging.error(f"Clone bot {clone_bot.id} polling error: {e}")
                await asyncio.sleep(3)
    finally:
        _clone_tasks.pop(clone_bot.id, None)
        try:
            await clone_bot.session.close()
        except Exception:
            pass

def start_clone_bot_task(bot_id: int, token: str, db_path: str, clone_admin_id: int):
    existing = _clone_tasks.get(bot_id)
    if existing and not existing.done():
        return False
    init_db_for(db_path, clone_admin_id, is_clone=True)
    clone_bot = Bot(token=token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    task = asyncio.create_task(_clone_polling_loop(clone_bot, db_path, clone_admin_id))
    _clone_tasks[bot_id] = task
    return True

async def stop_clone_bot_task(bot_id: int):
    task = _clone_tasks.pop(bot_id, None)
    if task and not task.done():
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        except Exception:
            pass

@dp.callback_query(F.data == "adm_clone_menu")
async def adm_clone_menu_cb(call: CallbackQuery, state: FSMContext):
    if _ctx_is_clone.get():
        return await call.answer("មុខងារនេះសម្រាប់តែ Bot មេប៉ុណ្ណោះ!", show_alert=True)
    await state.clear()
    text = (
        f"{pemoji('5445163772706582819', '🤖')} <b>សូមរើសមុខងារ Clone Bot ដើម្បីបង្កើត Bot Topup អោយភ្ញៀវ៖</b>\\n"
        f"🔽 ជ្រើសរើស"
    )
    kb = [
        [
            IBtn("Clone Bot", "adm_clone_start", style=None, icon_custom_emoji_id="5445163772706582819"),
            IBtn("My Bot", "adm_my_bots", style=None, icon_custom_emoji_id="5258093637450866522")
        ],
        [
            IBtn("Back", "back_admin", style=None, icon_custom_emoji_id="5253997076169115797")
        ]
    ]
    await call.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

@dp.callback_query(F.data == "adm_clone_start")
async def adm_clone_start_cb(call: CallbackQuery, state: FSMContext):
    if _ctx_is_clone.get():
        return
    text = (
        f"🔑 <b>Token</b> លេខសម្ងាត់របស់ Bot ដែលយកមកពី @botfather\\n"
        f"⚠️ សូមប្រុងប្រយ័ត្នកុំអោយអ្នកដ៏ទ័យគេឃើញ Token\\n\\n"
        f"👉 ដាក់ចូលមកទីនេះមក (\\n"
        f"ឧ . <code>12345678:YcUfHtdBtdNyFbyfbydbydvurcbugbTrcYfbhy</code>\\n\\n"
        f"(ឬចុច /cancel ដើម្បីបោះបង់)"
    )
    await call.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
        IBtn("ត្រលប់", "adm_clone_menu", style=None, icon_custom_emoji_id="5253997076169115797")
    ]]))
    await state.set_state(AdminState.clone_token)

@dp.message(AdminState.clone_token)
async def adm_clone_token_input(msg: Message, state: FSMContext):
    txt = (msg.text or "").strip()
    if txt == "/cancel":
        await state.clear()
        return await msg.answer("បានបោះបង់!", reply_markup=main_menu(msg.from_user.id))

    if ":" not in txt or len(txt) < 20:
        return await msg.answer("❌ Token មិនត្រឹមត្រូវទេ! សូមផ្ញើ Token ពី @BotFather ម្ដងទៀត (ឬ /cancel)៖")

    temp_bot = Bot(token=txt)
    try:
        me = await temp_bot.get_me()
    except Exception:
        try: await temp_bot.session.close()
        except Exception: pass
        return await msg.answer("❌ មិនអាចភ្ជាប់ Token នេះបានទេ! សូមពិនិត្យ Token ឡើងវិញ (ឬ /cancel)៖")
    try:
        await temp_bot.session.close()
    except Exception:
        pass

    exist = db_query("SELECT id FROM cloned_bots WHERE bot_id=?", (me.id,), fetch=True, db_path="topup_system.db")
    if exist:
        return await msg.answer(f"⚠️ Bot @{me.username} នេះត្រូវបាន Clone រួចហើយ! សូមពិនិត្យក្នុង My Bot ឬប្រើ Token ថ្មី។")

    await state.update_data(clone_token=txt, clone_bot_id=me.id, clone_username=me.username or str(me.id))
    await state.set_state(AdminState.clone_admin_id)

    text = (
        f"🔑 <b>Token Bot :</b> <code>{txt}</code>\\n"
        f"🤖 <b>Username :</b> @{me.username}\\n\\n"
        f"👉 សូមដាក់ ID Telegram របស់បងមកទីនេះមកណា ខ្ញុំនឹងដាក់បងជា Admin Bot ៖"
    )
    await msg.answer(text)

@dp.message(AdminState.clone_admin_id)
async def adm_clone_admin_id_input(msg: Message, state: FSMContext):
    txt = (msg.text or "").strip()
    if txt == "/cancel":
        await state.clear()
        return await msg.answer("បានបោះបង់!", reply_markup=main_menu(msg.from_user.id))

    try:
        clone_adm_id = int(txt)
    except Exception:
        return await msg.answer("❌ ID Telegram ត្រូវតែជាលេខ (ឧ. 123456789)៖")

    data = await state.get_data()
    token = data["clone_token"]
    bot_id = data["clone_bot_id"]
    username = data["clone_username"]
    db_path = f"clone_bots/bot_{bot_id}.db"
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    db_query(
        "INSERT INTO cloned_bots (bot_id, username, token, admin_id, db_path, is_active, created_at) VALUES (?, ?, ?, ?, ?, 1, ?)",
        (bot_id, username, token, clone_adm_id, db_path, now_str),
        db_path="topup_system.db"
    )
    start_clone_bot_task(bot_id, token, db_path, clone_adm_id)
    await state.clear()

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn("My Bot", "adm_my_bots", style=None, icon_custom_emoji_id="5258093637450866522")],
        [IBtn("⚙️ Admin Panel", "back_admin", style=None)]
    ])
    await msg.answer(
        f"{pemoji('6023773095284707791', '✅')} <b>បាន Clone Bot ជោគជ័យ និងដំណើរការភ្លាមៗ!</b>\\n"
        f"━━━━━━━━━━━━━━━━━━━━\\n"
        f"🤖 Bot: @{username}\\n"
        f"👑 Admin ID: <code>{clone_adm_id}</code>\\n"
        f"🟢 ស្ថានភាព: <b>កំពុងដំណើរការ</b>",
        reply_markup=kb
    )

@dp.callback_query(F.data == "adm_my_bots")
async def adm_my_bots_cb(call: CallbackQuery):
    if _ctx_is_clone.get():
        return
    bots = db_query("SELECT id, bot_id, username, admin_id, is_active FROM cloned_bots ORDER BY id DESC", fetchall=True, db_path="topup_system.db")
    if not bots:
        return await call.message.edit_text(
            f"{pemoji('5258093637450866522', '🤖')} <b>My Bot</b>\\n━━━━━━━━━━━━━━━━━━━━\\nមិនទាន់មាន Bot ដែលបាន Clone នៅឡើយទេ!",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [IBtn("Clone Bot", "adm_clone_start", style=None, icon_custom_emoji_id="5445163772706582819")],
                [IBtn("Back", "adm_clone_menu", style=None, icon_custom_emoji_id="5253997076169115797")]
            ])
        )

    kb = []
    for cid, bid, uname, adm_id, is_act in bots:
        running = (bid in _clone_tasks and not _clone_tasks[bid].done())
        icon = "🟢" if (is_act and running) else "🔴"
        kb.append([IBtn(f"{icon} @{uname} (Admin: {adm_id})", f"adm_clone_view_{cid}", style=None)])
    kb.append([IBtn("Back", "adm_clone_menu", style=None, icon_custom_emoji_id="5253997076169115797")])

    await call.message.edit_text(
        f"{pemoji('5258093637450866522', '🤖')} <b>My Bot (សរុប {len(bots)})</b>\\n━━━━━━━━━━━━━━━━━━━━\\nសូមជ្រើសរើស Bot ដើម្បីគ្រប់គ្រង៖",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=kb)
    )

@dp.callback_query(F.data.startswith("adm_clone_view_"))
async def adm_clone_view_cb(call: CallbackQuery):
    cid = int(call.data.split("_")[-1])
    row = db_query("SELECT id, bot_id, username, admin_id, is_active, created_at FROM cloned_bots WHERE id=?", (cid,), fetch=True, db_path="topup_system.db")
    if not row:
        await call.answer("រកមិនឃើញ Bot នេះទេ!", show_alert=True)
        return await adm_my_bots_cb(call)

    _, bid, uname, adm_id, is_act, created_at = row
    running = (bid in _clone_tasks and not _clone_tasks[bid].done())
    status_str = "🟢 កំពុងដំណើរការ" if (is_act and running) else "🔴 បានបញ្ឈប់"

    text = (
        f"{pemoji('5258093637450866522', '🤖')} <b>គ្រប់គ្រង Bot: @{uname}</b>\\n"
        f"━━━━━━━━━━━━━━━━━━━━\\n"
        f"🆔 Bot ID: <code>{bid}</code>\\n"
        f"👑 Admin ID: <code>{adm_id}</code>\\n"
        f"📡 ស្ថានភាព: <b>{status_str}</b>\\n"
        f"📅 បង្កើតនៅ: {created_at}"
    )
    kb = [
        [
            IBtn("បពា្ឈប Bot", f"adm_clone_stop_{cid}", style=None, icon_custom_emoji_id="6323489940562780480"),
            IBtn("បពា្ឈេះ Bot", f"adm_clone_start_bot_{cid}", style=None, icon_custom_emoji_id="6323433929894272747")
        ],
        [
            IBtn("លុប Bot ចោល", f"adm_clone_del_{cid}", style=None, icon_custom_emoji_id="6325455545230697610")
        ],
        [
            IBtn("Back", "adm_my_bots", style=None, icon_custom_emoji_id="5253997076169115797")
        ]
    ]
    await call.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

@dp.callback_query(F.data.startswith("adm_clone_stop_"))
async def adm_clone_stop_cb(call: CallbackQuery):
    cid = int(call.data.split("_")[-1])
    row = db_query("SELECT bot_id, username FROM cloned_bots WHERE id=?", (cid,), fetch=True, db_path="topup_system.db")
    if not row:
        return await call.answer("រកមិនឃើញ Bot នេះទេ!", show_alert=True)
    bid, uname = row
    await stop_clone_bot_task(bid)
    db_query("UPDATE cloned_bots SET is_active=0 WHERE id=?", (cid,), db_path="topup_system.db")
    await call.answer(f"បានបញ្ឈប់ Bot @{uname} រួចរាល់!", show_alert=True)
    call_copy = call.model_copy(update={"data": f"adm_clone_view_{cid}"})
    await adm_clone_view_cb(call_copy)

@dp.callback_query(F.data.startswith("adm_clone_start_bot_"))
async def adm_clone_start_bot_cb(call: CallbackQuery):
    cid = int(call.data.split("_")[-1])
    row = db_query("SELECT bot_id, username, token, admin_id, db_path FROM cloned_bots WHERE id=?", (cid,), fetch=True, db_path="topup_system.db")
    if not row:
        return await call.answer("រកមិនឃើញ Bot នេះទេ!", show_alert=True)
    bid, uname, token, adm_id, db_path = row
    db_query("UPDATE cloned_bots SET is_active=1 WHERE id=?", (cid,), db_path="topup_system.db")
    started = start_clone_bot_task(bid, token, db_path, adm_id)
    msg = f"បានបញ្ឆេះ Bot @{uname} ដំណើរការវិញភ្លាម!" if started else f"Bot @{uname} កំពុងដំណើរការស្រាប់ហើយ!"
    await call.answer(msg, show_alert=True)
    call_copy = call.model_copy(update={"data": f"adm_clone_view_{cid}"})
    await adm_clone_view_cb(call_copy)

@dp.callback_query(F.data.startswith("adm_clone_del_"))
async def adm_clone_del_cb(call: CallbackQuery):
    cid = int(call.data.split("_")[-1])
    row = db_query("SELECT bot_id, username, db_path FROM cloned_bots WHERE id=?", (cid,), fetch=True, db_path="topup_system.db")
    if not row:
        return await call.answer("រកមិនឃើញ Bot នេះទេ!", show_alert=True)
    bid, uname, db_path = row
    await stop_clone_bot_task(bid)
    db_query("DELETE FROM cloned_bots WHERE id=?", (cid,), db_path="topup_system.db")
    if db_path and os.path.exists(db_path):
        try: os.remove(db_path)
        except Exception: pass
    await call.answer(f"បានលុប Bot @{uname} ចោលរួចរាល់!", show_alert=True)
    await adm_my_bots_cb(call)

# =====================================================================
# [ MAIN LOOP ]
# =====================================================================
async def main():
    active_clones = db_query("SELECT bot_id, token, db_path, admin_id FROM cloned_bots WHERE is_active=1", fetchall=True, db_path="topup_system.db")
    for bid, tok, dbp, adm in active_clones:
        try:
            start_clone_bot_task(bid, tok, dbp, adm)
        except Exception as e:
            logging.error(f"Failed to start clone bot {bid}: {e}")
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
''')[1:-1]


# ------------------------------------------------------------------------------
# 2) BOT SELL MOD TEMPLATE (app_3_2_2 2.py)
# ------------------------------------------------------------------------------
COAT_TEMPLATE_SELLMOD = ('''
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

BOT_TOKEN = "8841614257:AAGoDFXqRRnTP8D6c47qH1dtBWocmxu1CUI"
OWNER_ID = 7708363434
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

CAMRAPID_API_KEY_DEFAULT = "d9f5828e6913f9fccb3b9b2368aee92312f2a17a2c091947f4beb7ea579a60f4"
CAMRAPID_CREATE_URL = "https://pay.camrapidpay.com/api/v1/khqr/create-payments"
CAMRAPID_CHECK_URL = "https://pay.camrapidpay.com/check-transaction-api"
BAKONG_API_BASE_DEFAULT = os.getenv("BAKONG_API_BASE", "https://pay.camrapidpay.com").rstrip("/")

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
    c.execute(\'\'\'CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, is_admin INTEGER DEFAULT 0, is_reseller INTEGER DEFAULT 0, first_name TEXT, username TEXT, is_banned INTEGER DEFAULT 0)\'\'\')
    c.execute(\'\'\'CREATE TABLE IF NOT EXISTS categories (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, icon TEXT, media_data TEXT, description TEXT)\'\'\')
    try: c.execute('ALTER TABLE categories ADD COLUMN description TEXT')
    except: pass
    c.execute(\'\'\'CREATE TABLE IF NOT EXISTS items (id INTEGER PRIMARY KEY AUTOINCREMENT, cat_id INTEGER, name TEXT, price REAL, reseller_price REAL, icon TEXT, post_media TEXT, is_infinite INTEGER DEFAULT 0, infinite_data TEXT)\'\'\')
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
    c.execute(\'\'\'CREATE TABLE IF NOT EXISTS stock (id INTEGER PRIMARY KEY AUTOINCREMENT, item_id INTEGER, key_data TEXT, is_sold INTEGER DEFAULT 0, type TEXT DEFAULT 'text')\'\'\')
    c.execute(\'\'\'CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)\'\'\')
    c.execute(\'\'\'CREATE TABLE IF NOT EXISTS orders (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, item_id INTEGER, qty INTEGER, total_price REAL, date TEXT)\'\'\')
    c.execute(\'\'\'CREATE TABLE IF NOT EXISTS cloned_bots (id INTEGER PRIMARY KEY AUTOINCREMENT, token TEXT, bot_username TEXT, bot_name TEXT, owner_id INTEGER, is_active INTEGER DEFAULT 1)\'\'\')
    c.execute(\'\'\'CREATE TABLE IF NOT EXISTS pending_payments (payment_id TEXT PRIMARY KEY, pay_type TEXT, user_id INTEGER, chat_id INTEGER, item_id INTEGER, qty INTEGER, msg_id INTEGER, total REAL, item_name TEXT, created_at REAL, is_done INTEGER DEFAULT 0)\'\'\')
    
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
        c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)', ('bakong_api_key', CAMRAPID_API_KEY_DEFAULT))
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
    c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)', ('reseller_api_url', 'https://reseller.panelkey.shop/api/v1/reseller'))
    c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)', ('reseller_api_token', 'pk_e4d53cb2d92afba51cbb896ff40f882706afdc5e064dd243'))
    c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)', ('profit_margin', '0.0'))
    c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)', ('khqrpay_api_key', ''))
    c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)', ('khqrpay_pay_status', 'off'))
    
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
# [ 👑 PREMIUM & NORMAL EMOJI MAPPING - COMPLETE BOT CATALOG (ALL 87 IDS) ]
# ====================================================================================================

ALL_BOT_BTN_EMOJIS = [
    ("🎬 Upload Video/Photo/GIF", "🎬", "5445373981290952548"),
    ("💬 អក្សរ Welcome", "💬", "6138589833238422233"),
    ("📋 បញ្ជី Reseller + VIP", "📋", "6154222749691679144"),
    ("🛒 BUY NOW", "🛒", "5447319442562251569"),
    ("🔑 My Key", "🔑", "5447387942995655277"),
    ("👑 ADMIN PANEL", "👑", "5444869180899752137"),
    ("👨‍💻 Contact Admin", "👨‍💻", "5447510826304959724"),
    ("🔢 ចំនួនផ្ទាល់ខ្លួន", "🔢", "5213305971891248967"),
    ("🔙 Back / Back to Category", "🔙", "5352759161945867747"),
    ("🔙 Back (Admin)", "🔙", "6035130900075777681"),
    ("🚪 ចាកចេញពីរ Ai", "🚪", "5447651546613449378"),
    ("💳 Pay with ABA", "💳", "6314519407443845610"),
    ("🏦 Setting Payment ABA", "🏦", "6316599954026535998"),
    ("🏦 Pay/Setting Bakong", "🏦", "6095690437165586962"),
    ("🟡 Pay/Setting Binance Pay", "🟡", "5793944030861598035"),
    ("💳 Pay with KHQR", "💳", "5422814644093868925"),
    ("💳 Open App ABA Mobile", "💳", "6068999010717277166"),
    ("💳 បើក App ABA ទូរទាត់", "💳", "6325675417491481533"),
    ("✏️ Edit Contact Admin", "✏️", "6154233835002271015"),
    ("👑 Premium emoji Setting", "👑", "6314076231243404806"),
    ("📦 គ្រុបគ្រងផលលិតផល", "📦", "5312361253610475399"),
    ("👀 មើលស្តុក ( Views Stock )", "👀", "6138721800403559725"),
    ("➕ គ្រប់គ្រងស្តុក ( Add/Delete )", "➕", "6138856219995021560"),
    ("📢 Broadcast", "📢", "5260268501515377807"),
    ("👥 គ្រប់គ្រង់ ( Reseller )", "👥", "6136265963873511020"),
    ("⚙️ Setting", "⚙️", "6151986639393531426"),
    ("📝 Bot Content Setting", "📝", "5226513232549664618"),
    ("📢 កំណត់ Group/Chanel វិក្កយប័ត្រ", "📢", "5445221832074483553"),
    ("🎬 ដាក់វីដេអូ/រូបភាព /start", "🎬", "6138556641731159070"),
    ("❌ ដកវីដេអូ / រូបភាព", "❌", "6176808917549453468"),
    ("🎛 រៀបចំបូតុង", "🎛", "5335054400513649848"),
    ("✅ Verify Payment", "✅", "6023773095284707791"),
    ("⚡ Verify Payment (Auto)", "⚡", "5904704361182798355"),
    ("❌ បោះបង់", "❌", "6102914615107133393"),
    ("🏷 ID Merchants", "🏷", "6231134485702779241"),
    ("🔑 API Key", "🔑", "6230825600244784296"),
    ("➕ Add Mapping", "➕", "6033108614724456536"),
    ("⭐️ Switch Account", "⭐️", "6068828835523073231"),
    ("💬 Reply Chat", "💬", "5188481279963715781"),
    ("💬 Chat Admin", "💬", "5235570365094188078"),
    ("🔙 ត្រលប់ទៅបូតុងភ្ញៀវ", "🔙", "5253997076169115797"),
    ("🤖 My Bots", "🤖", "5258093637450866522"),
    ("🤖 Clone Bots", "🤖", "5258362837411045098"),
    ("🤖 Clone Bot (Admin)", "🤖", "5364125616801073577"),
    ("🗑️ លុប / ដកស្តុក", "🗑️", "5258130763148172425"),
    ("✏️ កែសារជូនដំណឹង", "✏️", "5258331647358540449"),
    ("🗑️ Del Reseller VIP", "🗑️", "5301240299085906131"),
    ("🎛️ រៀបបូតុងបព្ឈទាំងអស់", "🎛️", "5307739641166700726"),
    ("📥 ទាញយក", "📥", "5307746710682869587"),
    ("🎛️ រៀបបូតុង ផលលិតផល", "🎛️", "5352896944496728039"),
    ("➕ បន្ថែមស្តុក", "➕", "5397916757333654639"),
    ("🎬 ដាក់ វីដេអូ / រូបភាព / អត្ថបទ", "🎬", "5407025283456835913"),
    ("📝 ដាក់អត្ថបទ (ផលលិតផល)", "📝", "5444988177263654261"),
    ("✏️ កែឈ្មោះផលលិតផល", "✏️", "5445128296276718145"),
    ("🛒 Buy Now / ទិញឥឡូវនេះ", "🛒", "5445146945024720188"),
    ("❌ ដកអត្ថបទ (ផលលិតផល)", "❌", "5447385112612208213"),
    ("🎛️ រៀបបូតុង កន្លែងរើសវិធីបង់ប្រាក់", "🎛️", "5472238215748397135"),
    ("🎛️ រៀបបូតុង ទំនិញ", "🎛️", "5884479287171485878"),
    ("🗑️ លុប Admin ID", "🗑️", "5891207662678317861"),
    ("🎛️ រៀបបូតុង Admin ទាំងអស់", "🎛️", "5895592588064328942"),
    ("➕ បន្ថែម Admin ថ្មី", "➕", "6033108709213736873"),
    ("✅ បព្ជាក់សំណើរ", "✅", "6102563003314479651"),
    ("⏳ បោះបង់សំណើរ", "⏳", "6253758805755038090"),
    ("🛒 Buy Now / ទិញឥឡូវនេះ", "🛒", "5445146945024720188"),
    ("💵 Top Up / បព្ចូាលទឹកប្រាក់", "💵", "5447579253723918909"),
    ("📦 My Orders / ការបព្ជាទិញរបស់ខ្ញុំ", "📦", "5445023138297447592"),
    ("💳 Balance / តុល្យភាព", "💳", "5444960062407732826"),
    ("📞 Contact Admin / ទាក់ទងអ្នកគ្រប់គ្រង", "📞", "5445046442789999895"),
    ("💰 Pay Balance", "💰", "5444860552310457690"),
    ("🔑 Manager Add Game / del", "🔑", "5445023138297447592"),
    ("🎮 Add Game (API)", "🎮", "5258508428212445001"),
    ("💰 ដាក់ប្រាក់ចំណេញ", "💰", "5814557301196984341"),
    ("🔌 ប្ដូរ api", "🔌", "5447420365703773550"),
    ("📦 គ្រុបគ្រង (add stock / views Stock )", "📦", "5447479640547428304"),
    ("➕ Add Stock / ដោយដៃ", "➕", "5444908424015934570"),
    ("👀 មើលស្តុក", "👀", "5447607759421863856"),
]

ALL_BOT_MSG_EMOJIS = [
    ("👋 Welcome Start", "👋", "5413694143601842851"),
    ("✨ Star / Sparkle", "✨", "6147647300790396307"),
    ("🚀 Auto Delivery", "🚀", "5940672865450860704"),
    ("🛡 Security / Trust", "🛡", "5940466152969871694"),
    ("👉 Point / Click", "👉", "6071034593287345457"),
    ("📦 Product / Stock", "📦", "5231102735817918643"),
    ("🛒 Choose Category", "🛒", "5447319442562251569"),
    ("💰 Total / Price", "💰", "5444860552310457690"),
    ("📅 Order Date", "📅", "5445350406215465190"),
    ("⏱️ Duration Package", "⏱️", "5447253390260207116"),
    ("🔑 Key Data", "🔑", "5445023138297447592"),
    ("⚠️ Warning / Alert", "⚠️", "5258514780469075716"),
    ("✅ Verified / Completed", "✅", "6102563003314479651"),
    ("❌ Rejected / Cancel", "❌", "6102914615107133393"),
    ("⏳ Pending / Timeout", "⏳", "6253758805755038090"),
    ("🧾 Invoice / Bill", "🧾", "5197269100878907942"),
    ("🎮 Game Category", "🎮", "5258049708525380488"),
    ("🔰 Member Role", "🔰", "5287231198098117669"),
    ("🔢 Custom Qty Prompt", "🔢", "5213305971891248967"),
    ("⚡ Instant Auto", "⚡", "5904704361182798355"),
    ("🏛️ Checkout Header", "🏛️", "5332455502917949981"),
    ("💰 Quantity/Total Checkout", "💰", "6285019600664928290"),
    ("👤 User Info", "👤", "5409250385753829649"),
    ("🔑 Key Received", "🔑", "5413395871008058098"),
    ("⏱ Duration Item", "⏱", "5431897022456145283"),
    ("🙏 Thank You Purchase", "🙏", "5436040291507247633"),
    ("✅ QR Bakong Scan", "✅", "5445195276291693508"),
    ("🔑 Token Bot", "🔑", "5258215635996908355"),
    ("🏷 Name Bot", "🏷", "5258328383183396223"),
    ("👑 ID Owner Bot", "👑", "5841276284155467413"),
    ("⚙️ Admin Panel Header", "⚙️", "5890864241388293875"),
    ("📊 Report / Stats", "📊", "6100288912620528566"),
    ("📊 Transfer Note", "📊", "6035162669948867129"),
    ("💰 Amount Paid Note", "💰", "6235459831302460476"),
    ("📦 Item Purchased", "📦", "6242308461598610637"),
    ("📦 Stock Arrived Alert", "📦", "6269366244462301331"),
    ("💬 Notification Text", "💬", "5257965810634202885"),
    ("🛒 Buy Now Notification", "🛒", "6071226041454564573"),
]

ID_TO_CHAR_MAP = {}
for _, char, eid in ALL_BOT_BTN_EMOJIS + ALL_BOT_MSG_EMOJIS:
    ID_TO_CHAR_MAP[str(eid).strip()] = char
ID_TO_CHAR_MAP["6154222749691679144"] = "📋"
ID_TO_CHAR_MAP["5445373981290952548"] = "🎬"
ID_TO_CHAR_MAP["6138589833238422233"] = "💬"
ID_TO_CHAR_MAP["5258508428212445001"] = "🎮"
ID_TO_CHAR_MAP["5814557301196984341"] = "💰"
ID_TO_CHAR_MAP["5447420365703773550"] = "🔌"
ID_TO_CHAR_MAP["5447479640547428304"] = "📦"
ID_TO_CHAR_MAP["5444908424015934570"] = "➕"
ID_TO_CHAR_MAP["5447607759421863856"] = "👀"
ID_TO_CHAR_MAP["5458904472598095631"] = "👋"
ID_TO_CHAR_MAP["5447579253723918909"] = "💵"
ID_TO_CHAR_MAP["5444960062407732826"] = "💳"
ID_TO_CHAR_MAP["5445046442789999895"] = "📞"
ID_TO_CHAR_MAP["6325675417491481533"] = "💳"
ID_TO_CHAR_MAP["5307905813451397794"] = "⏳"


# ====================================================================================================
# [ CUSTOM UI HELPERS & QR GENERATOR ]
# ====================================================================================================

def escape_html(text):
    if not text: return ""
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")

def render_clean_text(text: str) -> str:
    if not text:
        return ""
    mode = get_setting("emoji_mode", "premium")
    if mode == "normal":
        def _replace_tg(m):
            inner = m.group(2)
            if inner and inner.strip():
                return inner.strip()
            eid_m = re.search(r'emoji-id=["\\']?(\\d+)["\\']?', m.group(1))
            if eid_m:
                return ID_TO_CHAR_MAP.get(eid_m.group(1), "")
            return ""
        return re.sub(r'<tg-emoji([^>]*)>(.*?)</tg-emoji>', _replace_tg, text)
    return text
def IBtn(text, callback_data=None, style=None, icon_custom_emoji_id=None, url=None, web_app=None, btn_key=None):
    mode = get_setting("emoji_mode", "premium")
    use_prem = (mode == "premium")
    
    custom_icon = None
    if btn_key: custom_icon = get_setting(f"btn_emoji_{btn_key}")
    if not custom_icon and callback_data:
        custom_icon = get_setting(f"btn_emoji_{callback_data}")
        if not custom_icon and "_" in callback_data:
            cb_prefix = callback_data.split("_")[0]
            custom_icon = get_setting(f"btn_emoji_{cb_prefix}")
            
    final_icon = custom_icon if custom_icon is not None else icon_custom_emoji_id
    
    btn_text = text
    if not use_prem and final_icon:
        emoji_char = ID_TO_CHAR_MAP.get(str(final_icon).strip())
        if emoji_char and not btn_text.startswith(emoji_char):
            btn_text = f"{emoji_char} {btn_text}"
            
    if web_app:
        btn = InlineKeyboardButton(text=btn_text, web_app=web_app)
    elif url:
        btn = InlineKeyboardButton(text=btn_text, url=url)
    else:
        btn = InlineKeyboardButton(text=btn_text, callback_data=callback_data)
        
    if style:
        try: object.__setattr__(btn, 'style', style)
        except Exception: pass
        
    if use_prem and final_icon:
        s_icon = str(final_icon).strip()
        if any(c.isdigit() for c in s_icon):
            try: object.__setattr__(btn, 'icon_custom_emoji_id', s_icon)
            except Exception: pass
        else:
            if not btn.text.startswith(s_icon):
                btn.text = f"{s_icon} {btn.text}"
    return btn

def RBtn(text, style=None, icon_custom_emoji_id=None, btn_key=None):
    mode = get_setting("emoji_mode", "premium")
    use_prem = (mode == "premium")
    
    custom_icon = get_setting(f"btn_emoji_{btn_key}") if btn_key else None
    final_icon = custom_icon if custom_icon is not None else icon_custom_emoji_id
    
    btn_text = text
    if not use_prem and final_icon:
        emoji_char = ID_TO_CHAR_MAP.get(str(final_icon).strip())
        if emoji_char and not btn_text.startswith(emoji_char):
            btn_text = f"{emoji_char} {btn_text}"
            
    btn = KeyboardButton(text=btn_text)
    if style:
        try: object.__setattr__(btn, 'style', style)
        except Exception: pass
    if use_prem and final_icon and any(c.isdigit() for c in str(final_icon)):
        try: object.__setattr__(btn, 'icon_custom_emoji_id', str(final_icon))
        except Exception: pass
    return btn

def cancel_inline():
    return InlineKeyboardMarkup(inline_keyboard=[[IBtn(text="❌ បោះបង់", callback_data="cancel_action", style="danger", icon_custom_emoji_id="6102914615107133393")]])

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
        [IBtn(text="❌ បោះបង់", callback_data="cancel_action", style="danger", icon_custom_emoji_id="6102914615107133393")]
    ])


EMOJI_PATTERN = re.compile(
    r"^(?:[🌀-🫿☀-➿🇠-🇿"
    r"✂-➰Ⓜ-🉑😀-🙏"
    r"🚀-🛿‍️⃣"
    r"🤀-🧿⌚-⌛⏩-⏳"
    r"▪-◾⬅-⬇⤴-⤵"
    r"⬛-⭕\\s]+)"
)

def _strip_leading_emoji(text: str) -> str:
    if not text:
        return text
    return EMOJI_PATTERN.sub("", text).strip()

def get_setting(key, default=None):
    res = execute_db('SELECT value FROM settings WHERE key=?', (key,), fetch=True)
    return res[0] if res else default

async def alert_to_channel(text, current_bot: Bot):
    chan_id = get_setting('channel_id')
    if chan_id:
        try: await current_bot.send_message(chan_id, text)
        except: pass

def get_emoji_str(icon_id, fallback="📦"):
    if not icon_id: return fallback
    mode = get_setting("emoji_mode", "premium")
    s_id = str(icon_id).strip()
    if mode == "normal":
        return ID_TO_CHAR_MAP.get(s_id, fallback)
    if s_id.isdigit():
        char = ID_TO_CHAR_MAP.get(s_id, fallback)
        return f"<tg-emoji emoji-id='{s_id}'>{char}</tg-emoji>"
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
    res += tlv(29, sub29)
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
    # Ignore legacy CamRapidPay key if khqrpay sk_ key is configured
    if bkg_key == CAMRAPID_API_KEY_DEFAULT and khqr_key:
        return khqr_key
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

# ====================================================================================================
# [ FSM STATES ]
# ====================================================================================================

class OrderFSM(StatesGroup): custom_qty = State()
class AdminAddCat(StatesGroup): name = State(); icon = State()
class AdminAddItem(StatesGroup): cat_id = State(); name = State(); price = State(); reseller_price = State(); reseller_vip_price = State(); icon = State()
class AdminAddStock(StatesGroup): item_id = State(); keys = State()
class AdminBroadcast(StatesGroup): msg = State()
class AdminReseller(StatesGroup): add_id = State(); add_admin = State(); del_id = State(); add_vip_id = State(); del_vip_id = State()
class AdminChannel(StatesGroup): channel_id = State()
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
class AdminBakong(StatesGroup): api_key = State(); username_id = State(); api_base = State()
class AdminManualQR(StatesGroup): photo = State()
class UserWaitReceipt(StatesGroup): receipt = State()
class AdminClone(StatesGroup): token = State(); owner_id = State()
class AdminContentSetting(StatesGroup): start_text = State(); help_media = State(); contact_url = State()
class AdminSetupEmoji(StatesGroup): emoji = State()
class UserChatAdmin(StatesGroup): message = State()
class AdminReplyChat(StatesGroup): reply_msg = State()
class AdminEmojiMap(StatesGroup):
    waiting_input = State()
class AdminBinance(StatesGroup):
    pay_id = State()
    binance_id = State()
    api_key = State()
    api_secret = State()
class UserBinanceOrder(StatesGroup):
    order_id = State()
class AdminApiAddGame(StatesGroup):
    game_name = State()
    stock_qty = State()
    icon = State()
class AdminSetProfit(StatesGroup):
    amount = State()
class AdminChangeApi(StatesGroup):
    api_url = State()
    api_token = State()
class AdminResellerPkgPrice(StatesGroup):
    reseller_price = State()
    vip_price = State()
class AdminAddStockAuto(StatesGroup):
    qty = State()
class AdminApiDeposit(StatesGroup):
    amount = State()

# ====================================================================================================
# [ 🌐 RESELLER API CLIENT (ASYNC) ]
# ====================================================================================================

class ResellerApiError(Exception):
    def __init__(self, code, message):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message

class ResellerAPIAsync:
    def __init__(self, base_url=None, token=None):
        self.base_url = (base_url or get_setting('reseller_api_url', 'https://reseller.panelkey.shop/api/v1/reseller') or 'https://reseller.panelkey.shop/api/v1/reseller').strip().rstrip('/')
        self.token = (token or get_setting('reseller_api_token', 'pk_e4d53cb2d92afba51cbb896ff40f882706afdc5e064dd243') or '').strip()

    def _call_sync(self, method, path, body=None):
        import urllib.request
        import urllib.error
        url = self.base_url + path
        headers = {
            "Accept": "application/json",
            "Authorization": f"Bearer {self.token}",
            "User-Agent": "reseller-client/1.0"
        }
        data = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body).encode("utf-8")

        # 1. Try curl_cffi (best Cloudflare TLS impersonation if installed)
        try:
            from curl_cffi import requests as cffi_req
            r = cffi_req.request(method, url, headers=headers, json=body, impersonate="chrome120", timeout=45)
            try:
                ans = r.json()
                if not ans.get("ok"):
                    err = ans.get("error") or {}
                    raise ResellerApiError(err.get("code", "ERROR"), err.get("message", "Unknown API Error"))
                return ans.get("data")
            except ValueError:
                if r.status_code != 403:
                    raise ResellerApiError(f"HTTP_{r.status_code}", r.text[:200])
        except ImportError:
            pass
        except ResellerApiError:
            raise
        except Exception:
            pass

        # 2. Try cloudscraper (if installed)
        try:
            import cloudscraper
            scraper = cloudscraper.create_scraper()
            r = scraper.request(method, url, headers=headers, json=body, timeout=45)
            try:
                ans = r.json()
                if not ans.get("ok"):
                    err = ans.get("error") or {}
                    raise ResellerApiError(err.get("code", "ERROR"), err.get("message", "Unknown API Error"))
                return ans.get("data")
            except ValueError:
                if r.status_code != 403:
                    raise ResellerApiError(f"HTTP_{r.status_code}", r.text[:200])
        except ImportError:
            pass
        except ResellerApiError:
            raise
        except Exception:
            pass

        # 3. Standard urllib.request (matches main.py reseller_client.py)
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                raw = resp.read().decode("utf-8")
                answer = json.loads(raw)
        except urllib.error.HTTPError as error:
            raw = error.read().decode("utf-8", "replace")
            try:
                answer = json.loads(raw)
            except ValueError:
                raise ResellerApiError(f"HTTP_{error.code}", raw[:200])
        if not answer.get("ok"):
            err = answer.get("error") or {}
            raise ResellerApiError(err.get("code", "ERROR"), err.get("message", "Unknown API Error"))
        return answer.get("data")

    async def _call(self, method, path, body=None):
        return await asyncio.to_thread(self._call_sync, method, path, body)

    async def ping(self):
        return await self._call("GET", "/ping")

    async def me(self):
        return await self._call("GET", "/me")

    async def balance(self):
        return await self._call("GET", "/balance")

    async def catalog(self):
        return await self._call("GET", "/catalog")

    async def generate(self, package_id, quantity=1, reference=None):
        body = {"package_id": int(package_id), "quantity": int(quantity)}
        if reference:
            body["reference"] = str(reference)
        return await self._call("POST", "/generate", body)

    async def history(self, page=1, limit=20):
        return await self._call("GET", f"/history?page={page}&limit={limit}")

    async def order(self, order_number):
        return await self._call("GET", "/orders/" + urllib.parse.quote(str(order_number), safe=""))

# ====================================================================================================
# [ ផ្នែក ADMIN - គ្រប់គ្រងទូទៅ ]
# ====================================================================================================

async def render_admin_panel(event, allow_all=True):
    owner_id = get_current_owner()
    uid = event.from_user.id
    execute_db('INSERT OR IGNORE INTO users (id, is_admin) VALUES (?, 0)', (uid,))
    
    admin_defs = {
        "content_setting": ("Bot Content setting", "adm_content_setting", "primary", "6138899547625102613"),
        "manage_products": ("គ្រុបគ្រងផលលិតផល", "adm_manage_products", "primary", "5312361253610475399"),
        "stock_hub": ("គ្រុបគ្រង (add stock / views Stock )", "adm_stock_hub", "success", "5447479640547428304"),
        "broadcast": ("Broadcast", "adm_broadcast", "primary", "5260268501515377807"),
        "reseller": ("គ្រប់គ្រង់ ( Reseller )", "adm_reseller", "primary", "6136265963873511020"),
        "settings": ("Setting", "adm_settings", "primary", "6151986639393531426"),
        "channel": ("កំណត់ Group/Chanel វិក្កយប័ត្រ", "adm_channel", "primary", "5445221832074483553"),
        "prem_emoji": ("Premium emoji Setting", "adm_emoji", "primary", "6314076231243404806")
    }
    
    rows = []
    raw_l = get_setting("org_layout_admin")
    raw_s = get_setting("org_styles_admin")
    if raw_l:
        try:
            c_layout = json.loads(raw_l)
            c_styles = json.loads(raw_s) if raw_s else {}
            for r in c_layout:
                row_btns = []
                for k in r:
                    if k in admin_defs:
                        txt, cb, def_st, icon_id = admin_defs[k]
                        st = c_styles.get(k, def_st)
                        row_btns.append(IBtn(text=txt, callback_data=cb, style=st, icon_custom_emoji_id=icon_id, btn_key=k))
                if row_btns: rows.append(row_btns)
            placed_keys = {k for row in c_layout for k in row}
            for k in ["stock_hub", "prem_emoji"]:
                if k in admin_defs and k not in placed_keys:
                    txt, cb, def_st, icon_id = admin_defs[k]
                    rows.append([IBtn(text=txt, callback_data=cb, style=def_st, icon_custom_emoji_id=icon_id, btn_key=k)])
        except:
            rows = []

    if not rows:
        rows = [
            [IBtn(text="Bot Content setting", callback_data="adm_content_setting", style="primary", icon_custom_emoji_id="6138899547625102613", btn_key="content_setting")],
            [IBtn(text="គ្រុបគ្រងផលលិតផល", callback_data="adm_manage_products", style="primary", icon_custom_emoji_id="5312361253610475399", btn_key="manage_products")],
            [IBtn(text="គ្រុបគ្រង (add stock / views Stock )", callback_data="adm_stock_hub", style="success", icon_custom_emoji_id="5447479640547428304", btn_key="stock_hub")],
            [IBtn(text="Broadcast", callback_data="adm_broadcast", style="primary", icon_custom_emoji_id="5260268501515377807", btn_key="broadcast")],
            [IBtn(text="គ្រប់គ្រង់ ( Reseller )", callback_data="adm_reseller", style="primary", icon_custom_emoji_id="6136265963873511020", btn_key="reseller")],
            [IBtn(text="Setting", callback_data="adm_settings", style="primary", icon_custom_emoji_id="6151986639393531426", btn_key="settings")],
            [IBtn(text="កំណត់ Group/Chanel វិក្កយប័ត្រ", callback_data="adm_channel", style="primary", icon_custom_emoji_id="5445221832074483553", btn_key="channel")],
            [IBtn(text="Premium emoji Setting", callback_data="adm_emoji", style="primary", icon_custom_emoji_id="6314076231243404806", btn_key="prem_emoji")]
        ]
    
    if not is_clone_bot() and event.from_user.id == OWNER_ID:
        rows.append([IBtn(text="Clone Bot", callback_data="adm_clone_bot", style="primary", icon_custom_emoji_id="5364125616801073577")])
        
    rows.append([
        IBtn(text="ត្រលប់ទៅបូតុងភ្ញៀវ", callback_data="back_to_start", style="danger", icon_custom_emoji_id="5253997076169115797")
    ])
    
    kb = InlineKeyboardMarkup(inline_keyboard=rows)
    text = "<tg-emoji emoji-id=\\"5890864241388293875\\">⚙️</tg-emoji> <b>ផ្ទាំងគ្របគ្រង់អេតមីនឆ្លាតវ័យ</b>\\nសូមជ្រើសរើសមុខងារខាងក្រោម៖"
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

# ====================================================================================================
# [ 👑 PREMIUM EMOJI SETTINGS & MAPPING (SMM ARCHITECTURE) ]
# ====================================================================================================

# [Emoji lists and mappings defined at top of file]
def load_emoji_char_map() -> dict:
    raw = get_setting("emoji_char_map", "")
    data = {}
    if raw:
        try:
            data = json.loads(raw)
        except Exception:
            pass
    for _, char, eid in ALL_BOT_BTN_EMOJIS + ALL_BOT_MSG_EMOJIS:
        if char not in data:
            data[char] = eid
    return data

def save_emoji_char_map(m: dict):
    execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('emoji_char_map', json.dumps(m, ensure_ascii=False)))

@dp.callback_query(F.data == "adm_emoji")
async def adm_emoji_settings_handler(call: CallbackQuery):
    try: await call.answer()
    except Exception: pass
    
    mapping = load_emoji_char_map()
    mode = get_setting("emoji_mode", "premium")
    
    lines = [
        "👑 ការកំណត់ផែនទីសញ្ញាអារម្មណ៍ពិសេស",
        "─────────────────────",
        "",
        "ម៉ឺនុយនេះអនុញ្ញាតឱ្យអ្នកភ្ជាប់សញ្ញាអារម្មណ៍/តួអក្សរធម្មតាទៅនឹងលេខសម្គាល់សញ្ញាអារម្មណ៍ Telegram Premium/ផ្ទាល់ខ្លួន។",
        "",
        "• Emoji ➔ ID Emoji",
        "",
        "• Current Mappings:",
        "",
        "⁃ សម្រាប់ Button ទាំងអស់"
    ]
    seen_btn = set()
    for _, ch, def_id in ALL_BOT_BTN_EMOJIS:
        if ch in seen_btn: continue
        seen_btn.add(ch)
        eid = mapping.get(ch) or def_id
        lines.append(f"• {ch} ➔ {eid}")
        
    lines.append("")
    lines.append("⁃ សម្រាប់សារទាំងអស់")
    seen_msg = set()
    for _, ch, def_id in ALL_BOT_MSG_EMOJIS:
        if ch in seen_msg: continue
        seen_msg.add(ch)
        eid = mapping.get(ch) or def_id
        lines.append(f"• {ch} ➔ {eid}")
        
    body = "\\n".join(lines)
    if len(body) > 3900:
        body = body[:3900] + "\\n…"
        
    toggle_label = "Switch to Normal Account" if mode == "premium" else "Switch to Premium Account"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="Add / Edit Mapping ( បន្ថែម / កែប្រែ )", callback_data="adm_emoji_edit", style="success", icon_custom_emoji_id="6033108614724456536")],
        [IBtn(text="Delete Mapping ( លុប )", callback_data="adm_emoji_del", style="danger", icon_custom_emoji_id="6176808917549453468")],
        [IBtn(text=toggle_label, callback_data="adm_toggle_emoji", style="primary", icon_custom_emoji_id="6068828835523073231")],
        [IBtn(text="Back", callback_data="admin_panel", style="danger", icon_custom_emoji_id="6035130900075777681")]
    ])
    try:
        await call.message.edit_text(body, reply_markup=kb, parse_mode=None)
    except Exception as e:
        logger.warning(f"Failed to edit_text in emoji settings: {e}")
        try:
            await call.message.answer(body, reply_markup=kb, parse_mode=None)
        except Exception:
            pass

@dp.callback_query(F.data == "adm_toggle_emoji")
async def adm_toggle_emoji_handler(call: CallbackQuery, bot: Bot):
    curr = get_setting("emoji_mode", "premium")
    new_mode = "normal" if curr == "premium" else "premium"
    execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('emoji_mode', new_mode))
    if new_mode == "premium":
        msg = "⭐️ Premium Account ON\\nButtons and messages use Premium custom emoji icons."
    else:
        msg = "🥰 Normal Account ON\\nButtons and messages use normal unicode emoji only."
    try: await call.answer(msg, show_alert=True)
    except: pass
    
    try:
        await bot.send_message(
            call.message.chat.id,
            f"🔄 <b>ប្ដូររបៀប Emoji ជោគជ័យ៖</b> {('⭐️ Premium Account' if new_mode == 'premium' else '🥰 Normal Account')}"
        )
    except Exception as e:
        logger.warning(f"Could not notify emoji toggle: {e}")
        
    await adm_emoji_settings_handler(call)

@dp.callback_query(F.data == "adm_emoji_edit")
async def adm_emoji_edit_prompt(call: CallbackQuery, state: FSMContext):
    await call.answer()
    prompt = """✍️ <b>សូមបញ្ចូល Emoji + Custom Emoji ID</b>
(អាចផ្ញើច្រើនជួរក្នុងមួយសារ)

👉 មួយ:
👾 5433696429069580735

👉 ច្រើន:
👤 5818715087237549366
💰 6311835757258478003

ឬផ្ញើ Premium emoji ផ្ទាល់ពី Telegram"""
    await call.message.edit_text(render_clean_text(prompt), reply_markup=cancel_inline())
    await state.set_state(AdminEmojiMap.waiting_input)

@dp.message(AdminEmojiMap.waiting_input)
async def process_emoji_mapping_input(msg: Message, state: FSMContext):
    mapping = load_emoji_char_map()
    added_count = 0
    
    if msg.entities:
        for ent in msg.entities:
            if ent.type == "custom_emoji" and ent.custom_emoji_id:
                char = msg.text[ent.offset : ent.offset + ent.length]
                mapping[char] = str(ent.custom_emoji_id)
                added_count += 1
                
    if msg.text:
        for line in msg.text.splitlines():
            line = line.strip()
            if not line:
                continue
            parts = re.split(r'[\\s:➔\\->]+', line)
            if len(parts) >= 2:
                char = parts[0].strip()
                eid = parts[1].strip()
                if eid.isdigit() and len(eid) > 6:
                    mapping[char] = eid
                    added_count += 1
                    
    save_emoji_char_map(mapping)
    await state.clear()
    await msg.answer(f"✅ បានបន្ថែម/កែប្រែចំនួន <b>{added_count}</b> Emoji Mapping ជោគជ័យ!", reply_markup=admin_back_inline("adm_emoji"))

@dp.callback_query(F.data == "adm_emoji_del")
async def adm_emoji_del_handler(call: CallbackQuery):
    await call.answer()
    mapping = load_emoji_char_map()
    rows = []
    for e, eid in list(mapping.items())[:30]:
        rows.append([IBtn(text=f"❌ {e} ➔ {eid}", callback_data=f"adm_emojirm_{e}", style="danger")])
    if not rows:
        rows.append([IBtn(text="📭 គ្មាន Mappings ទេ", callback_data="adm_emoji", style="primary")])
    rows.append([IBtn(text="Back", callback_data="adm_emoji", style="danger", icon_custom_emoji_id="6035130900075777681")])
    
    await call.message.edit_text("❌ <b>Delete Mapping</b>\\n\\nសូមចុចលើ Emoji ដែលចង់លុបចេញភ្លាមៗ៖", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))

@dp.callback_query(F.data.startswith("adm_emojirm_"))
async def adm_emoji_rm_item_handler(call: CallbackQuery):
    target = call.data.replace("adm_emojirm_", "")
    mapping = load_emoji_char_map()
    if target in mapping:
        del mapping[target]
        save_emoji_char_map(mapping)
        await call.answer(f"✅ បានលុប {target} រួចរាល់!", show_alert=True)
    else:
        await call.answer("រកមិនឃើញ", show_alert=True)
    await adm_emoji_del_handler(call)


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
        [IBtn(text="Edit Welcome", callback_data="adm_edit_start_text", style="primary", icon_custom_emoji_id="5445373981290952548")],
        [IBtn(text="Upload Video / Photo / GIFs", callback_data="adm_set_start_media", style="primary", icon_custom_emoji_id="5445373981290952548")],
        [IBtn(text="Del Video / Photo / GiFs", callback_data="adm_del_start_media", style="danger", icon_custom_emoji_id="5445373981290952548")],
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

@dp.callback_query(F.data == "adm_edit_contact_url")
async def adm_edit_contact_url_prompt(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("✏️ សូមវាយបញ្ចូល Link Telegram ថ្មីសម្រាប់ទាក់ទង Admin (ឧទាហរណ៍: https://t.me/Vbenstore168) ៖", reply_markup=cancel_inline())
    await state.set_state(AdminContentSetting.contact_url)
    await call.answer()

@dp.message(AdminContentSetting.contact_url)
async def save_contact_url_handler(msg: Message, state: FSMContext):
    url = msg.text.strip()
    if not url.startswith("http://") and not url.startswith("https://"):
        url = f"https://{url}"
    execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('contact_admin_url', url))
    await msg.answer(f"✅ បានកែប្រែ Link Contact Admin ទៅជា: <b>{url}</b> ជោគជ័យ!")
    await state.clear()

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
        [IBtn(text="Add Stock / ដោយដៃ", callback_data="adm_manage_stock", style="success", icon_custom_emoji_id="5444908424015934570")],
        [IBtn(text="មើលស្តុក", callback_data="adm_view_stock", style="primary", icon_custom_emoji_id="5447607759421863856")],
        [IBtn(text="Back", callback_data="back_admin", style="danger", icon_custom_emoji_id="6035130900075777681")]
    ])
    await call.message.edit_text(
        "<tg-emoji emoji-id=\\"5447479640547428304\\">📦</tg-emoji> <b>គ្រុបគ្រង (add stock / views Stock )</b>\\nសូមជ្រើសរើសមុខងារខាងក្រោម៖",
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
    text = "<tg-emoji emoji-id=\\"6143084439204275121\\">📊</tg-emoji>មើលស្តុកផលលិតផល \\nជ្រើសរើស tier ដើម្បីមើល Keyលម្អិត៖"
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
        
    text = f"📦 <b>ព័ត៌មានស្តុក៖ {item_name}</b>\\n\\n"
    if keys:
        text += f"🔑 <b>Key ដែលមានក្នុងស្តុក ({len(keys)}):</b>\\n"
        for k in keys:
            if k[1] == 'text': text += f"• <code>{k[0]}</code>\\n"
            else: text += f"• [File/Media] {k[0].split(':')[0]}\\n"
    else:
        text += "⚠️ <i>មិនមាន Key (Text) ក្នុងស្តុកទេ</i>\\n"
        
    if post_media:
        text += "\\n📂 <b>File/Media ពេលទិញរួច៖</b> មានកំណត់ (កំពុងផ្ញើជូនខាងក្រោម)"
        
    if len(text) > 4000: text = text[:4000] + "\\n... (ច្រើនពេក)"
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
            pm_cap = f"📁 [File/Media ពេលទិញរួច - {item_name}]\\n{cap}" if cap else f"📁 [File/Media ពេលទិញរួច - {item_name}]"
            try:
                if m_type == 'photo': await call.bot.send_photo(call.message.chat.id, content, caption=pm_cap)
                elif m_type == 'video': await call.bot.send_video(call.message.chat.id, content, caption=pm_cap)
                elif m_type == 'document': await call.bot.send_document(call.message.chat.id, content, caption=pm_cap)
                elif m_type == 'audio': await call.bot.send_audio(call.message.chat.id, content, caption=pm_cap)
                elif m_type == 'voice': await call.bot.send_voice(call.message.chat.id, content, caption=pm_cap)
                elif m_type == 'text': await call.bot.send_message(call.message.chat.id, f"📝 [សារ/Link ពេលទិញរួច - {item_name}]\\n{content}")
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
    text = "<tg-emoji emoji-id=\\"6138899547625102613\\">📦</tg-emoji>ផ្ទាំងគ្រុបគ្រងស្តុកលឿនរហ័ស \\n👉 សូមជ្រើសរើសឈ្មោះ ផលលិតផល ខាងក្រោមដើម្បីគ្រុបស្តុក៖"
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
        inf_btns = [IBtn(text="អេតស្តុកមិនចេះអស់", callback_data=f"addinf_{item_id}", style="primary", icon_custom_emoji_id="5447387942995655277")]
    else:
        inf_btns = [
            IBtn(text="កែស្តុកមិនចេះអស់", callback_data=f"addinf_{item_id}", style="primary", icon_custom_emoji_id="5447387942995655277"),
            IBtn(text="❌ ដកស្តុកមិនចេះអស់", callback_data=f"delinf_{item_id}", style="danger", icon_custom_emoji_id="5258130763148172425")
        ]
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="Add Key", callback_data=f"addstk_{item_id}", style="success", icon_custom_emoji_id="5397916757333654639"),
         IBtn(text="ទាញយក", callback_data=f"dlstk_{item_id}", style="primary", icon_custom_emoji_id="5307746710682869587"),
         IBtn(text="ដក Key", callback_data=f"clrstk_{item_id}", style="danger", icon_custom_emoji_id="5258130763148172425")],
        [IBtn(text="➕ Add Stock Auto", callback_data=f"addstk_auto_{item_id}", style="success")],
        inf_btns,
        [IBtn(text="Back", callback_data="adm_manage_stock", style="danger", icon_custom_emoji_id="6035130900075777681")]
    ])
    text = "<tg-emoji emoji-id=\\"6138721800403559725\\">👇</tg-emoji>សូមជ្រើសរើសបូតុងខាងក្រោម៖"
    await call.message.edit_text(text, reply_markup=kb)
    await call.answer()


@dp.callback_query(F.data.startswith("addstk_auto_"))
async def addstk_auto_start(call: CallbackQuery, state: FSMContext):
    try: await call.answer()
    except Exception: pass
    item_id = int(call.data.replace("addstk_auto_", ""))
    row = execute_db(
        "SELECT items.name, categories.name, items.api_package_id FROM items JOIN categories ON items.cat_id = categories.id WHERE items.id=?",
        (item_id,), fetch=True
    )
    if not row:
        return await call.message.edit_text("❌ រកមិនឃើញទំនិញនេះទេ!", reply_markup=admin_back_inline("adm_manage_stock"))
    item_name, cat_name, api_pkg_id = row

    await call.message.edit_text("⏳ <b>កំពុងទាញព័ត៌មានស្តុកពីវេបសាយ API...</b>")
    try:
        catalog = await ResellerAPIAsync().catalog() or []
    except Exception as e:
        return await call.message.edit_text(
            f"❌ <b>មិនអាចភ្ជាប់ API វេបសាយបានទេ!</b>\\n<code>{escape_html(str(e)[:200])}</code>",
            reply_markup=admin_back_inline(f"stkopt_{item_id}")
        )

    matched_pkg = None
    matched_prod_name = cat_name
    for prod in catalog:
        for pkg in prod.get("packages", []):
            if api_pkg_id and str(pkg.get("package_id")) == str(api_pkg_id):
                matched_pkg = pkg
                matched_prod_name = prod.get("name", cat_name)
                break
        if matched_pkg:
            break

    if not matched_pkg:
        for prod in catalog:
            if prod.get("name", "").strip().lower() == cat_name.strip().lower():
                for pkg in prod.get("packages", []):
                    if pkg.get("name", "").strip().lower() == item_name.strip().lower():
                        matched_pkg = pkg
                        matched_prod_name = prod.get("name", cat_name)
                        break
            if matched_pkg:
                break

    if not matched_pkg:
        # Let admin pick from API catalog products if not linked yet
        await state.update_data(auto_target_item_id=item_id, auto_api_catalog=catalog)
        kb_rows = []
        for idx, prod in enumerate(catalog[:15]):
            kb_rows.append([IBtn(text=f"{prod.get('name')} ({len(prod.get('packages', []))} កញ្ចប់)", callback_data=f"asaprod_{idx}", style="primary")])
        kb_rows.append([IBtn(text="Back", callback_data=f"stkopt_{item_id}", style="danger", icon_custom_emoji_id="6035130900075777681")])
        return await call.message.edit_text(
            f"📦 <b>ទំនិញ៖ {escape_html(cat_name)} - {escape_html(item_name)}</b>\\n"
            f"👉 សូមរើសហ្គេមពី API វេបសាយដើម្បីទាញស្តុកអូតូ៖",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=kb_rows)
        )

    stk_avail = "∞ (Unlimited)" if matched_pkg.get("stock") is None else str(matched_pkg.get("stock"))
    pkg_id = matched_pkg.get("package_id")
    await state.update_data(auto_target_item_id=item_id, auto_pkg_id=pkg_id, auto_pkg_name=matched_pkg.get("name"))
    await state.set_state(AdminAddStockAuto.qty)
    await call.message.edit_text(
        f"➕ <b>Add Stock Auto</b>\\n"
        f"━━━━━━━━━━━━━━━━━━━━━\\n"
        f"🎮 ផលិតផល៖ <b>{escape_html(matched_prod_name)}</b>\\n"
        f"📦 កញ្ចប់៖ <b>{escape_html(matched_pkg.get('name', item_name))}</b>\\n"
        f"🌐 ស្តុកក្នុងវេបសាយ API៖ <b>{stk_avail}</b>\\n"
        f"💵 តម្លៃដើម API៖ <b>${float(matched_pkg.get('price', 0)):.2f}</b>\\n"
        f"━━━━━━━━━━━━━━━━━━━━━\\n"
        f"📥 <b>តើអ្នកចង់ទាញយកប៉ុន្មានស្តុក? (បញ្ចូលជាលេខ)៖</b>",
        reply_markup=cancel_inline()
    )

@dp.callback_query(F.data.startswith("asaprod_"))
async def addstk_auto_pick_prod(call: CallbackQuery, state: FSMContext):
    try: await call.answer()
    except Exception: pass
    idx = int(call.data.replace("asaprod_", ""))
    data = await state.get_data()
    catalog = data.get("auto_api_catalog", [])
    item_id = data.get("auto_target_item_id")
    if idx < 0 or idx >= len(catalog):
        return await call.message.edit_text("❌ ហ្គេមមិនត្រឹមត្រូវ!", reply_markup=admin_back_inline("adm_manage_stock"))
    prod = catalog[idx]
    pkgs = prod.get("packages", [])
    kb_rows = []
    for p_idx, p in enumerate(pkgs):
        stk = "∞" if p.get("stock") is None else str(p.get("stock"))
        kb_rows.append([IBtn(text=f"{p.get('name')} | ${float(p.get('price', 0)):.2f} (ស្តុក: {stk})", callback_data=f"asapkg_{idx}_{p_idx}", style="primary")])
    kb_rows.append([IBtn(text="Back", callback_data=f"stkopt_{item_id}", style="danger", icon_custom_emoji_id="6035130900075777681")])
    await call.message.edit_text(
        f"🎮 <b>{escape_html(prod.get('name'))}</b>\\n👉 សូមរើសកញ្ចប់ដើម្បីទាញស្តុក៖",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=kb_rows)
    )

@dp.callback_query(F.data.startswith("asapkg_"))
async def addstk_auto_pick_pkg(call: CallbackQuery, state: FSMContext):
    try: await call.answer()
    except Exception: pass
    parts = call.data.split("_")
    p_i, k_i = int(parts[1]), int(parts[2])
    data = await state.get_data()
    catalog = data.get("auto_api_catalog", [])
    item_id = data.get("auto_target_item_id")
    pkg = catalog[p_i]["packages"][k_i]
    pkg_id = pkg.get("package_id")
    execute_db("UPDATE items SET api_package_id=? WHERE id=?", (pkg_id, item_id))
    stk_avail = "∞ (Unlimited)" if pkg.get("stock") is None else str(pkg.get("stock"))
    await state.update_data(auto_pkg_id=pkg_id, auto_pkg_name=pkg.get("name"))
    await state.set_state(AdminAddStockAuto.qty)
    await call.message.edit_text(
        f"📦 <b>កញ្ចប់៖ {escape_html(pkg.get('name'))}</b>\\n"
        f"🌐 ស្តុកក្នុងវេបសាយ API៖ <b>{stk_avail}</b>\\n"
        f"💵 តម្លៃដើម API៖ <b>${float(pkg.get('price', 0)):.2f}</b>\\n\\n"
        f"📥 <b>តើអ្នកចង់ទាញយកប៉ុន្មានស្តុក? (បញ្ចូលជាលេខ)៖</b>",
        reply_markup=cancel_inline()
    )

@dp.message(AdminAddStockAuto.qty)
async def addstk_auto_exec(msg: Message, state: FSMContext):
    txt = (msg.text or "").strip()
    if not txt.isdigit() or int(txt) <= 0:
        return await msg.answer("❌ សូមបញ្ចូលចំនួនស្តុកជាលេខត្រឹមត្រូវ (ឧ. 5)៖", reply_markup=cancel_inline())
    qty = int(txt)
    data = await state.get_data()
    item_id = data.get("auto_target_item_id")
    pkg_id = data.get("auto_pkg_id")
    await state.clear()
    wait_m = await msg.answer(f"⏳ កំពុងទាញយក {qty} Key ពីវេបសាយ API...")
    try:
        ref = f"stkauto_{item_id}_{int(time.time())}"
        res = await ResellerAPIAsync().generate(pkg_id, quantity=qty, reference=ref)
        keys = res.get("keys") or []
        added = 0
        for k in keys:
            k_str = str(k).strip()
            if k_str:
                execute_db("INSERT INTO stock (item_id, key_data, type) VALUES (?, ?, ?)", (item_id, k_str, "text"))
                added += 1
        await wait_m.edit_text(
            f"✅ <b>បានទាញយក {added} Key ចូលស្តុកជោគជ័យ!</b>",
            reply_markup=admin_back_inline(f"stkopt_{item_id}")
        )
    except Exception as e:
        await wait_m.edit_text(
            f"❌ <b>ទាញយកស្តុកបរាជ័យ៖</b>\\n<code>{escape_html(str(e)[:200])}</code>",
            reply_markup=admin_back_inline(f"stkopt_{item_id}")
        )

@dp.callback_query(F.data.startswith("dlstk_"))
async def dl_stock(call: CallbackQuery, bot: Bot):
    item_id = int(call.data.split("_")[1])
    keys = execute_db('SELECT key_data FROM stock WHERE item_id=? AND is_sold=0 AND type="text"', (item_id,), fetchall=True)
    if not keys: return await call.answer("គ្មាន Key (Text) សម្រាប់ទាញយកទេ!", show_alert=True)
    content = "\\n".join([k[0] for k in keys])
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
    text = "<tg-emoji emoji-id=\\"5364125616801073577\\">🤖</tg-emoji>Clone Bot សូមបងរើសមីនុយខាងក្រោមដ៏ឆ្លាតវ័យមួយនេះ៖"
    await call.message.edit_text(text, reply_markup=kb)
    await call.answer()

@dp.callback_query(F.data == "cb_add")
async def cb_add_prompt(call: CallbackQuery, state: FSMContext):
    if is_clone_bot() or call.from_user.id != OWNER_ID: return await call.answer("គ្មានសិទ្ធិទេ!", show_alert=True)
    text = "<tg-emoji emoji-id=\\"5258362837411045098\\">➕</tg-emoji>សូមបងដាក់ Token ឬ API Bots ដែលបងបានមកពីរ @botfather បងអាចយកមកដាក់ទីនេះបានខ្ញុំនឹងទាញយកហើយដំណើរការដោយស្វ័យប្រវត្តិអោយមង  ( ឧ . 12345678:VBCxz******************** )"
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
            [IBtn(text="❌ បោះបង់", callback_data="cancel_action", style="danger", icon_custom_emoji_id="6102914615107133393")]
        ])
        await msg.answer(f"✅ Token ត្រឹមត្រូវ (@{me.username})!\\n\\n👑 សូមបញ្ចូល <b>Telegram User ID</b> របស់ម្ចាស់បតនេះ ដើម្បីអោយគេមានសិទ្ធិជា Admin គ្រប់គ្រងបតដោយខ្លួនឯងទាំងអស់៖", reply_markup=kb)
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
    await call.message.edit_text(f"✅ បានបន្ថែម Bot: @{username}\\n👑 Owner ID: <code>{owner_uid}</code>\\nកំពុងដំណើរការពេញលេញហើយឥឡូវនេះ! (ទិន្នន័យ និងមុខងារ Admin ដាច់ដោយឡែក ១០០%)")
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
    await msg.answer(f"✅ បានបន្ថែម Bot: @{username}\\n👑 Owner ID: <code>{owner_uid}</code>\\nកំពុងដំណើរការពេញលេញហើយឥឡូវនេះ! (ទិន្នន័យ និងមុខងារ Admin ដាច់ដោយឡែក ១០០%)")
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
        [IBtn(text="▶️ចាប់ផ្ដើម Bot", callback_data=f"cbstart_{bot_id}", style="success"), IBtn(text="⏹ បពា្ឈប់ Bot", callback_data=f"cbstop_{bot_id}", style="danger")],
        [IBtn(text="🗑លុប បត", callback_data=f"cbdel_{bot_id}", style="danger", icon_custom_emoji_id="5258130763148172425")],
        [IBtn(text="Back", callback_data="cb_list", style="primary", icon_custom_emoji_id="6035130900075777681")]
    ])
    text = f"""<tg-emoji emoji-id="5258093637450866522">🤖</tg-emoji> <b>Username Bot:</b> @{b[1]}\\n<tg-emoji emoji-id="5258328383183396223">🏷</tg-emoji> <b>Name Bot:</b> {b[2]}\\n<tg-emoji emoji-id="5258215635996908355">🔑</tg-emoji> <b>Token Bot:</b> <code>{b[0][:15]}...</code>\\n<tg-emoji emoji-id="5841276284155467413">👑</tg-emoji> <b>ID Owner Bot:</b> {b[3]}\\n📊 <b>Status:</b> {status_text}"""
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

def get_start_inline_kb(is_admin=False):
    contact_url = (get_setting("contact_admin_url", "https://t.me/Vbenstore168") or "https://t.me/Vbenstore168").strip()
    start_defs = {
        "buynow": IBtn(text="Buy Now / ទិញឥឡូវនេះ", callback_data="buy_now_inline", style="success", icon_custom_emoji_id="5445146945024720188", btn_key="buynow"),
        "topup": IBtn(text="Top Up / បព្ចូាលទឹកប្រាក់", callback_data="topup_menu", style="primary", icon_custom_emoji_id="5447579253723918909", btn_key="topup"),
        "myorders": IBtn(text="My Orders / ការបព្ជាទិញរបស់ខ្ញុំ", callback_data="my_orders_cb", style="primary", icon_custom_emoji_id="5445023138297447592", btn_key="myorders"),
        "balance": IBtn(text="Balance / តុល្យភាព", callback_data="my_balance", style="primary", icon_custom_emoji_id="5444960062407732826", btn_key="balance"),
        "contact": IBtn(text="Contact Admin / ទាក់ទងអ្នកគ្រប់គ្រង", url=contact_url, style="success", icon_custom_emoji_id="5445046442789999895", btn_key="contact"),
    }
    rows = []
    raw_l = get_setting("org_layout_start_menu")
    raw_s = get_setting("org_styles_start_menu")
    if raw_l:
        try:
            c_layout = json.loads(raw_l)
            c_styles = json.loads(raw_s) if raw_s else {}
            for r in c_layout:
                r_btns = []
                for k in r:
                    if k in start_defs:
                        b = start_defs[k]
                        if k in c_styles:
                            try: object.__setattr__(b, 'style', c_styles[k])
                            except Exception: pass
                        r_btns.append(b)
                if r_btns:
                    rows.append(r_btns)
            placed = {k for r in c_layout for k in r}
            for k, b in start_defs.items():
                if k not in placed:
                    rows.append([b])
        except Exception:
            rows = []
    if not rows:
        rows = [
            [start_defs["buynow"]],
            [start_defs["topup"]],
            [start_defs["myorders"]],
            [start_defs["balance"]],
            [start_defs["contact"]],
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
        ttl = 180 if ptype in ("aba", "topup_aba") else 600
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

    raw_text = get_setting('start_text', DEFAULT_START_TEXT)
    if not raw_text or "Hellow brother" in raw_text or "Welcome to our store" in raw_text or "ITACHI BOT" in raw_text or "The items are as follows" in raw_text or "Hello {name}" in raw_text or "ប្រព័ន្ធទិញទំនិញស្វ័យប្រវត្តិ" in raw_text or "Wellcome to store" in raw_text or "BUY NOW ខាងក្រោម" in raw_text:
        raw_text = DEFAULT_START_TEXT
        execute_db('UPDATE settings SET value=? WHERE key=?', (DEFAULT_START_TEXT, 'start_text'))

    text = render_clean_text(raw_text.replace("{name}", u_name).replace("{bot_name}", bot_name))
    inline_kb = get_start_inline_kb(is_admin=(bool(is_admin) or uid == owner_id))

    chat_id = event.message.chat.id if isinstance(event, CallbackQuery) else event.chat.id
    dots_msg = None
    if isinstance(event, Message):
        try:
            dots_msg = await current_bot.send_message(chat_id, ". ..")
        except Exception:
            dots_msg = None

    # Delete previous /start menu message if any
    prev_mid = get_setting(f"last_start_msg_{uid}")
    if prev_mid and str(prev_mid).isdigit():
        try:
            await current_bot.delete_message(chat_id, int(prev_mid))
        except Exception:
            pass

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

    if dots_msg:
        try: await dots_msg.delete()
        except Exception: pass

    if sent_start_msg:
        execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', (f"last_start_msg_{uid}", str(sent_start_msg.message_id)))

@dp.message(CommandStart(), StateFilter("*"))
async def cmd_start(msg: Message, state: FSMContext, bot: Bot):
    await state.clear()
    try: await msg.delete()
    except Exception: pass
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
    text = "<tg-emoji emoji-id=\\"5282855515481711638\\">ℹ️</tg-emoji> ចង់ដឹងព័ត៍មានសូមបងចុចបូតុងខាងក្រោមដើម្បីនិយាយជាមួយ Admin"
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        IBtn(text="Chat Admin / ឆាត អេតមីន", callback_data="user_chat_admin_click", style="primary", icon_custom_emoji_id="5235570365094188078")
    ]])
    await msg.answer(text, reply_markup=kb)

@dp.callback_query(F.data == "user_chat_admin_click")
async def user_chat_admin_click_handler(call: CallbackQuery, state: FSMContext):
    text = "<tg-emoji emoji-id=\\"5235570365094188078\\">💬</tg-emoji> សូមបងវាយសារដែលចង់ធ្ញើទៅ Admin វាយធ្ញើមកទីនេះមក"
    await call.message.edit_text(text, reply_markup=cancel_inline())
    await state.set_state(UserChatAdmin.message)
    await call.answer()

@dp.message(UserChatAdmin.message)
async def user_send_chat_admin(msg: Message, state: FSMContext, bot: Bot):
    await state.clear()
    await msg.answer("<tg-emoji emoji-id=\\"5472239203590888751\\">⏳</tg-emoji> Admin កំពង់មើលសារបឹងឆ្លើយតបវិញឆាប់ៗ.....")
    
    uid = msg.from_user.id
    u_name = escape_html(msg.from_user.first_name or "Unknown")
    u_user = f"@{msg.from_user.username}" if msg.from_user.username else "គ្មាន"
    admin_cap = f"💬 <b>សារថ្មីពីសមាជិក (Chat Admin):</b>\\n- ID: <code>{uid}</code>\\n- Name: {u_name}\\n- Username: {u_user}\\n━━━━━━━━━━━━━━━━━━━━\\n"
    
    reply_kb = InlineKeyboardMarkup(inline_keyboard=[[
        IBtn(text="Reply Chat / តបឆាត", callback_data=f"adm_reply_chat_{uid}", style="primary", icon_custom_emoji_id="5188481279963715781")
    ]])
    
    owner_id = get_current_owner()
    admins = execute_db('SELECT id FROM users WHERE is_admin=1', fetchall=True) or [(owner_id,)]
    admin_ids = set([a[0] for a in admins] + [owner_id])
    
    for adm_id in admin_ids:
        try:
            if msg.text:
                await bot.send_message(adm_id, admin_cap + f"📝 <b>សារ៖</b>\\n{msg.html_text}", reply_markup=reply_kb)
            elif msg.photo:
                await bot.send_photo(adm_id, msg.photo[-1].file_id, caption=admin_cap + f"📝 <b>សារ៖</b>\\n{msg.html_text if msg.caption else ''}", reply_markup=reply_kb)
            elif msg.video:
                await bot.send_video(adm_id, msg.video.file_id, caption=admin_cap + f"📝 <b>សារ៖</b>\\n{msg.html_text if msg.caption else ''}", reply_markup=reply_kb)
            elif msg.document:
                await bot.send_document(adm_id, msg.document.file_id, caption=admin_cap + f"📝 <b>សារ៖</b>\\n{msg.html_text if msg.caption else ''}", reply_markup=reply_kb)
            elif msg.audio:
                await bot.send_audio(adm_id, msg.audio.file_id, caption=admin_cap + f"📝 <b>សារ៖</b>\\n{msg.html_text if msg.caption else ''}", reply_markup=reply_kb)
            elif msg.voice:
                await bot.send_voice(adm_id, msg.voice.file_id, caption=admin_cap + f"📝 <b>សារ៖</b>\\n{msg.html_text if msg.caption else ''}", reply_markup=reply_kb)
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
        
    prefix = "<tg-emoji emoji-id=\\"5298614648138919107\\">👨‍💻</tg-emoji> <b>Admin Support</b>\\n\\n"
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
        txt = "<tg-emoji emoji-id='5258514780469075716'>⚠️</tg-emoji> មិនទាន់មានទំនិញ ឬ Category ត្រូវបានបង្កើតនៅឡើយទេ!\\n\\n👉 សូមចូលទៅកាន់ ADMIN PANEL ➔ គ្រុបគ្រងផលលិតផល & ទំនិញ  ដើម្បីបង្កើត Category ថ្មី។"
        if isinstance(event, CallbackQuery): 
            try: await event.message.edit_text(txt)
            except: pass
            return
        return await event.answer(txt)
    
    raw_l = get_setting("org_layout_cats")
    raw_s = get_setting("org_styles_cats")
    custom_used = False
    if raw_l:
        try:
            c_layout = json.loads(raw_l)
            c_styles = json.loads(raw_s) if raw_s else {}
            cats_map = {str(c[0]): c for c in cats}
            kb = []
            for r in c_layout:
                row_btns = []
                for cid in r:
                    cid_str = str(cid)
                    if cid_str in cats_map:
                        c = cats_map[cid_str]
                        total_stock = execute_db('SELECT COUNT(*) FROM stock s JOIN items i ON s.item_id = i.id WHERE i.cat_id=? AND s.is_sold=0', (c[0],), fetch=True)[0]
                        inf_c = execute_db('SELECT COUNT(*) FROM items WHERE cat_id=? AND is_infinite=1', (c[0],), fetch=True)[0]
                        has_stk = (total_stock > 0 or inf_c > 0)
                        st = "danger" if not has_stk else c_styles.get(cid_str, "primary")
                        row_btns.append(IBtn(text=c[1], callback_data=f"sel_cat_{c[0]}", style=st, icon_custom_emoji_id=c[2]))
                if row_btns: kb.append(row_btns)
            custom_used = len(kb) > 0
        except:
            custom_used = False

    if not custom_used:
        kb = []
        row = []
        for c in cats:
            total_stock = execute_db('SELECT COUNT(*) FROM stock s JOIN items i ON s.item_id = i.id WHERE i.cat_id=? AND s.is_sold=0', (c[0],), fetch=True)[0]
            style = "primary" if total_stock > 0 else "danger"
            btn = IBtn(text=c[1], callback_data=f"sel_cat_{c[0]}", style=style, icon_custom_emoji_id=c[2])
            if len(c[1]) <= 18:
                row.append(btn)
                if len(row) == 2:
                    kb.append(row)
                    row = []
            else:
                if row:
                    kb.append(row)
                    row = []
                kb.append([btn])
        if row:
            kb.append(row)
        
    kb.append([IBtn(text="Back", callback_data="back_to_start", style="danger", icon_custom_emoji_id="5447651546613449378")])
    
    text = render_clean_text("<tg-emoji emoji-id=\\"5447319442562251569\\">🛒</tg-emoji> <b>Chosse &amp; Category</b> <tg-emoji emoji-id=\\"5231102735817918643\\">📦</tg-emoji> ៖")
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
    
    raw_l = get_setting(f"org_layout_items_{cat_id}")
    raw_s = get_setting(f"org_styles_items_{cat_id}")
    custom_used = False
    if raw_l:
        try:
            c_layout = json.loads(raw_l)
            c_styles = json.loads(raw_s) if raw_s else {}
            items_map = {str(i[0]): i for i in items}
            kb = []
            for r in c_layout:
                row_btns = []
                for iid in r:
                    iid_str = str(iid)
                    if iid_str in items_map:
                        i = items_map[iid_str]
                        is_inf = i[5] if len(i) > 5 and i[5] else 0
                        vip_p = i[6] if (len(i) > 6 and i[6] and i[6] > 0) else 0.0
                        if is_vip and vip_p > 0: u_price = vip_p
                        elif is_res: u_price = i[4]
                        else: u_price = i[3]
                        stk = 9999 if is_inf else execute_db('SELECT COUNT(*) FROM stock WHERE item_id=? AND is_sold=0', (i[0],), fetch=True)[0]
                        stk_disp = "∞" if is_inf else str(stk)
                        if stk > 0:
                            if is_vip and vip_p > 0:
                                btn_text = f"{i[1]} • ${u_price:.2f} • Stock: {stk_disp} • Reseller VIP"
                            elif is_res:
                                btn_text = f"{i[1]} • ${u_price:.2f} • Stock: {stk_disp} • Reseller"
                            else:
                                btn_text = f"{i[1]} • ${u_price:.2f} • Stock: {stk_disp}"
                            def_style, cb_data = "primary", f"sel_item_{i[0]}"
                            st = c_styles.get(iid_str, def_style)
                        else:
                            btn_text, def_style, cb_data = f"{i[1]} • ${u_price:.2f} • [Out of Stock]", "danger", "ignore_click"
                            st = "danger"
                        row_btns.append(IBtn(text=btn_text, callback_data=cb_data, style=st, icon_custom_emoji_id=i[2]))
                if row_btns: kb.append(row_btns)
            if kb:
                placed_ids = {str(iid) for r in c_layout for iid in r}
                for i in items:
                    if str(i[0]) not in placed_ids:
                        is_inf = i[5] if len(i) > 5 and i[5] else 0
                        vip_p = i[6] if (len(i) > 6 and i[6] and i[6] > 0) else 0.0
                        if is_vip and vip_p > 0: u_price = vip_p
                        elif is_res: u_price = i[4]
                        else: u_price = i[3]
                        if is_inf:
                            btn_text, def_style, cb_data = f"{i[1]} (${u_price:.2f}) [Stock: ∞]", "primary", f"sel_item_{i[0]}"
                        else:
                            stk = execute_db('SELECT COUNT(*) FROM stock WHERE item_id=? AND is_sold=0', (i[0],), fetch=True)[0]
                            if stk > 0:
                                btn_text, def_style, cb_data = f"{i[1]} (${u_price:.2f}) [Stock: {stk}]", "primary", f"sel_item_{i[0]}"
                            else:
                                btn_text, def_style, cb_data = f"{i[1]} (${u_price:.2f}) [Out of Stock]", "danger", "ignore_click"
                        kb.append([IBtn(text=btn_text, callback_data=cb_data, style=def_style, icon_custom_emoji_id=i[2])])
                kb.append([IBtn(text="Back to Category", callback_data="back_to_cat", style="danger", icon_custom_emoji_id="5352759161945867747")])
                custom_used = True
        except:
            custom_used = False

    if not custom_used:
        kb = []
        row = []
        for i in items:
            is_inf = i[5] if len(i) > 5 and i[5] else 0
            stk = 9999 if is_inf else execute_db('SELECT COUNT(*) FROM stock WHERE item_id=? AND is_sold=0', (i[0],), fetch=True)[0]
            vip_p = i[6] if (len(i) > 6 and i[6] and i[6] > 0) else 0.0
            if is_vip and vip_p > 0: u_price = vip_p
            elif is_res: u_price = i[4]
            else: u_price = i[3]
            if is_inf:
                btn_text, style, cb_data = f"{i[1]} (${u_price:.2f}) [Stock: ∞]", "primary", f"sel_item_{i[0]}"
            elif stk > 0:
                btn_text, style, cb_data = f"{i[1]} (${u_price:.2f}) [Stock: {stk}]", "primary", f"sel_item_{i[0]}"
            else:
                btn_text, style, cb_data = f"{i[1]} (${u_price:.2f}) [Out of Stock]", "danger", "ignore_click"
            
            btn = IBtn(text=btn_text, callback_data=cb_data, style=style, icon_custom_emoji_id=i[2])
            if len(btn_text) <= 22:
                row.append(btn)
                if len(row) == 2:
                    kb.append(row)
                    row = []
            else:
                if row:
                    kb.append(row)
                    row = []
                kb.append([btn])
        if row:
            kb.append(row)
        kb.append([IBtn(text="Back to Category", callback_data="back_to_cat", style="danger", icon_custom_emoji_id="5352759161945867747")])
    
    cat_desc = cat[3] if cat and len(cat) > 3 and cat[3] else None
    desc_str = f"\\n\\n<blockquote>{cat_desc}</blockquote>" if cat_desc else ""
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
    item = execute_db(\'\'\'SELECT items.name, items.price, items.reseller_price, items.cat_id, categories.name, items.reseller_vip_price FROM items JOIN categories ON items.cat_id = categories.id WHERE items.id=?\'\'\', (item_id,), fetch=True)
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
    text = f"""<tg-emoji emoji-id="5332455502917949981">🏛️</tg-emoji> <b>ជ្រើសរើសវិធីទូរទាត់ខាងក្រោម</b>\\n\\n<tg-emoji emoji-id="6285019600664928290">💰</tg-emoji> <b>Quantity: {qty} | Total: ${total:.2f}</b>"""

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
    if bakong_status == 'on':
        rows.append([IBtn(text=f"Pay with Bakong (${total:.2f})", callback_data=f"bakongpay_{item_id}_{qty}", style="primary", icon_custom_emoji_id="6095690437165586962", btn_key="bakongpay")])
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
    text = f"""<tg-emoji emoji-id="5890864241388293875">✏️</tg-emoji> <b>បញ្ចូលចំនួនទំនិញផ្ទាល់ខ្លួន</b>\\n\\n<blockquote>• ស្តុកនៅសល់៖ {stock_qty}\\n👉 <b>សូមផ្ញើចំនួនដែលចង់ទិញ (ជាលេខ) មកកាន់ខ្ញុំឥឡូវនេះ៖</b></blockquote>"""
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
    
    item = execute_db(\'\'\'SELECT items.name, items.price, items.reseller_price, categories.name, items.reseller_vip_price FROM items JOIN categories ON items.cat_id = categories.id WHERE items.id=?\'\'\', (item_id,), fetch=True)
    if not item:
        return await call.message.answer("❌ មិនមានទិន្នន័យទំនិញនេះទេ!")
        
    cat_name, item_name = item[3], item[0]
    vip_p = item[4] if (len(item) > 4 and item[4] and item[4] > 0) else 0.0
    if is_vip and vip_p > 0: u_price = vip_p
    elif is_res: u_price = item[2]
    else: u_price = item[1]
    total = u_price * qty

    try:
        loading_msg = await call.message.edit_text("<tg-emoji emoji-id=\\"6316599954026535998\\">🏦</tg-emoji> <b>QR បាគង (KHQR) កំពុងទាញចេញពីប្រព័ន្ធ API សូមរង់ចាំ...</b>")
    except:
        loading_msg = await call.message.answer("<tg-emoji emoji-id=\\"6316599954026535998\\">🏦</tg-emoji> <b>QR បាគង (KHQR) កំពុងទាញចេញពីប្រព័ន្ធ API សូមរង់ចាំ...</b>")
        
    ref_id = f"bkg_{uid}_{int(time.time())}"
    
    # 🚀 ទាញយក QR ពីប្រព័ន្ធ API ពិតៗ (ហាមដាច់ខាតមិនឱ្យ bot បង្កើត QR ដោយខ្លួនឯង)
    res = await bakong_fetch_api_qr(total, ref_id)
    
    if not res:
        err_msg = "<tg-emoji emoji-id=\\"6100333528740801952\\">⚠️</tg-emoji> <b>មិនអាចទាញយក QR ពីប្រព័ន្ធ API បាគងបានទេ!</b>\\nសូមមេត្តាពិនិត្យមើលប្រព័ន្ធ API ឬទាក់ទង Admin។"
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
            photo_input = BufferedInputFile(create_clean_qr_image(qr_string), filename="bakong_qr.png")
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
    
    item = execute_db(\'\'\'SELECT items.name, items.price, items.reseller_price, categories.name, items.reseller_vip_price FROM items JOIN categories ON items.cat_id = categories.id WHERE items.id=?\'\'\', (item_id,), fetch=True)
    cat_name, item_name = item[3], item[0]
    vip_p = item[4] if (len(item) > 4 and item[4] and item[4] > 0) else 0.0
    if is_vip and vip_p > 0: u_price = vip_p
    elif is_res: u_price = item[2]
    else: u_price = item[1]
    total = u_price * qty
    
    try: loading_msg = await call.message.edit_text("<tg-emoji emoji-id=\\"6316599954026535998\\">🏦</tg-emoji> <b>QR និងបង្កើតសូមរង់ចាំ…..</b>")
    except: loading_msg = await call.message.answer("<tg-emoji emoji-id=\\"6316599954026535998\\">🏦</tg-emoji> <b>QR និងបង្កើតសូមរង់ចាំ…..</b>")
    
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
            err_msg = "<tg-emoji emoji-id=\\"6100333528740801952\\">⚠️</tg-emoji> សូមមេត្តាកំណត់ ABA API Key និង Merchant ID នៅក្នុង Setting Payment ABA ជាមុនសិន!"
        else:
            err_msg = "<tg-emoji emoji-id=\\"6100333528740801952\\">⚠️</tg-emoji> ប្រព័ន្ធធនាគារ ABA PAY កំពុងរវល់…សូមរង់ចាំ\\n<tg-emoji emoji-id=\\"6314519407443845610\\">🏦</tg-emoji> ឬបង្កើត QR ម្តងទៀត៖"
        try: await loading_msg.edit_text(err_msg)
        except: pass
        return
        
    payment_id = res.get("payment_id") or res.get("transaction_id") or res.get("id")
    qr_image = res.get("qr_image") or res.get("card_image")
    pay_url = res.get("pay_url")
    qr_string = res.get("qr_string")
    
    cap = f"""Payment Summary 
━━━━━━━━━━━━━━━━━━━━━
Item: {cat_name}
Plan: {item_name}
Quantity: {qty}
Unit Price: ${u_price:.2f}
Total Price: ${total:.2f}
Payment ID: <code>{payment_id}</code>
Method: Instant Delivery (ABA Pay)
━━━━━━━━━━━━━━━━━━━━━
Scan the KHQR to pay. Your order will be fulfilled automatically after confirmation."""

    photo_input = None
    if qr_string:
        try:
            img_bytes = create_clean_qr_image(qr_string)
            photo_input = BufferedInputFile(img_bytes, filename="khqr.png")
        except Exception as e:
            logger.error(f"create_clean_qr_image failed: {e}")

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
        [IBtn(text="បើក  App ABA ទូរទាត់", url=aba_url, style="primary", icon_custom_emoji_id="6325675417491481533", btn_key="open_aba")],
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
            [IBtn(text="បើក  App ABA ទូរទាត់", url=fallback_aba, style="primary", icon_custom_emoji_id="6325675417491481533", btn_key="open_aba")],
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
    run_bg_task(poll_aba_payment(call, uid, call.message.chat.id, payment_id, item_id, qty, sent_msg.message_id, total, item_name, bot, db_ctx, owner_ctx, clone_ctx))
    await call.answer()

async def poll_aba_payment(call, uid, chat_id, payment_id, item_id, qty, msg_id, total_paid, item_name, current_bot: Bot, db_ctx, owner_ctx, clone_ctx):
    current_db_var.set(db_ctx)
    current_owner_var.set(owner_ctx)
    is_clone_var.set(clone_ctx)
    timeout = time.time() + 180
    while time.time() < timeout:
        # Check if already processed by manual verify or cancelled
        p_row = execute_db('SELECT is_done FROM pending_payments WHERE payment_id=?', (str(payment_id),), fetch=True)
        if p_row and p_row[0] != 0:
            return

        paid = await aba_check_paid_async(payment_id)
        if paid:
            execute_db('UPDATE pending_payments SET is_done=1 WHERE payment_id=?', (str(payment_id),))
            await aba_mark_credited_async(payment_id)
            await deliver_item(call, uid, chat_id, item_id, qty, msg_id, total_paid, item_name, current_bot)
            return
        await asyncio.sleep(5) # ឆែក 5 វិនាទីម្ដង

    p_row = execute_db('SELECT is_done FROM pending_payments WHERE payment_id=?', (str(payment_id),), fetch=True)
    if p_row and p_row[0] == 0:
        execute_db('UPDATE pending_payments SET is_done=3 WHERE payment_id=?', (str(payment_id),))
        try:
            await current_bot.delete_message(chat_id, msg_id)
            await current_bot.send_message(chat_id, "🧭 QR ដែលអ្នកបានបង្កើតមុននឹងផុតកំណត់ហើយ ( 3នាទី ) សូមបងចូលទៅបង្កើតQRម្ដងទៀតដើម្បីផេរ៖")
        except: pass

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
            key_text = f"- <tg-emoji emoji-id=\\"5257969839313526622\\">🔑</tg-emoji> <code>{k_val}</code>\\n"
            keys_saved = k_val
        else:
            m_type, m_id = inf_val.split(':', 1)
            key_text = f"- <tg-emoji emoji-id=\\"5257969839313526622\\">🔑</tg-emoji> <code>[ឯកសារស្តុកមិនចេះអស់]</code>\\n"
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
        keys_saved = "\\n".join(keys_bought)
        execute_db('INSERT INTO orders (user_id, item_id, qty, total_price, date, key_data) VALUES (?, ?, ?, ?, ?, ?)', (uid, item_id, qty, total_paid, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), keys_saved))
                   
        key_text = ""
        for s in stocks:
            execute_db('UPDATE stock SET is_sold=1 WHERE id=?', (s[0],))
            if s[2] == 'text': key_text += f"- <tg-emoji emoji-id=\\"5257969839313526622\\">🔑</tg-emoji> <code>{s[1]}</code>\\n"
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

    if msg_id:
        try: await current_bot.delete_message(chat_id, msg_id)
        except: pass
    await current_bot.send_message(chat_id, msg)
    
    row_pm = execute_db('SELECT post_media FROM items WHERE id=?', (item_id,), fetch=True)
    post_media = row_pm[0] if row_pm else None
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
    
    row_cat_info = execute_db('SELECT c.name FROM items i JOIN categories c ON i.cat_id = c.id WHERE i.id=?', (item_id,), fetch=True)
    c_name_bought = row_cat_info[0] if row_cat_info else "ផលលិតផល"
    
    kh_now = datetime.utcnow() + timedelta(hours=7)
    order_time_str = kh_now.strftime("%d-%m-%Y %I:%M:%S %p")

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
    await alert_to_channel(alert_txt, current_bot)

    rem_stock = execute_db('SELECT COUNT(*) FROM stock WHERE item_id=? AND is_sold=0', (item_id,), fetch=True)[0]
    if rem_stock <= 3:
        item_row = execute_db('SELECT price, cat_id FROM items WHERE id=?', (item_id,), fetch=True)
        i_price = item_row[0] if item_row else 0.0
        c_name = execute_db('SELECT name FROM categories WHERE id=?', (item_row[1],), fetch=True)[0] if item_row else "ទំនិញ"
        alert = f"""<tg-emoji emoji-id=\\"6143084439204275121\\">🚨</tg-emoji> <b>ទំនិញជិតអស់ស្តុកទៀតហើយ - មានគេទិញច្រើនណាស់ !</b>
━━━━━━━━━━━━━━━━━━━━
· <tg-emoji emoji-id=\\"6147552519452107586\\">📦</tg-emoji> ផលលិតផល : <b>{c_name}</b>
· <tg-emoji emoji-id=\\"6183573607004775460\\">⏱</tg-emoji> កញ្ចប់ : <b>{item_name}</b>
· <tg-emoji emoji-id=\\"6138932923815960721\\">💰</tg-emoji> តម្លៃ : <b>${i_price:.2f}</b>
· <tg-emoji emoji-id=\\"6138655185460797793\\">⏳</tg-emoji> ស្តុកនៅសល់តែ : <b>{rem_stock}</b>
━━━━━━━━━━━━━━━━━━━━
· <tg-emoji emoji-id=\\"6138702889662554181\\">🏃</tg-emoji> រួសរាន់ឡើងទាន់ទំនិញនៅមានស្តុកយ័ត្នគេទិញអស់លឿនៗមក!
· <tg-emoji emoji-id=\\"6138677811348513089\\">✨</tg-emoji> រួចរាល់សម្រាប់ការទិញស្តុកនឹងនៅសូមចុចបូតុង <tg-emoji emoji-id=\\"5312361253610475399\\">🛒</tg-emoji> <b>BUY NOW</b> ខាងក្រោមដើម្បីទិញ!"""
        if rem_stock == 0: alert = alert.replace("ទំនិញជិតអស់ស្តុកទៀតហើយ", "ទំនិញត្រូវបានលក់អស់ហើយ")
        kb = InlineKeyboardMarkup(inline_keyboard=[[IBtn(text="Buy Now / ទិញឥឡូវនេះ", callback_data="buy_now_direct", style="primary", icon_custom_emoji_id="5445146945024720188")]])
        users = execute_db('SELECT id FROM users', fetchall=True)
        for u in users:
            try: await current_bot.send_message(u[0], alert, reply_markup=kb)
            except: pass

# --- VERIFY PAYMENT & CANCEL QR HANDLERS ---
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
    await call.message.answer("<tg-emoji emoji-id=\\"6176808917549453468\\">❌</tg-emoji> <b>អ្នកបានបោះបង់ការទូទាត់ QR នេះរួចរាល់ហើយ!</b>")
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
        f'<tg-emoji emoji-id="6235459831302460476">💳</tg-emoji> <b>Balance / តុល្យភាព</b>\\n\\n'
        f'<tg-emoji emoji-id="5841276284155467413">👤</tg-emoji> <b>User ID:</b> <code>{uid}</code>\\n'
        f'<tg-emoji emoji-id="5413395871008058098">🔰</tg-emoji> <b>Role:</b> {role_txt}\\n'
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
            '<tg-emoji emoji-id="5447387942995655277">🔑</tg-emoji> <b>មិនទាន់មានការបព្ជាទិញនៅឡើយតេ!</b>\\n'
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
            f'<tg-emoji emoji-id="5445023138297447592">📦</tg-emoji> <b>#{ord_id} | {cat_name} - {item_name}</b>\\n'
            f'🔑 Key: <code>{key_data}</code>\\n'
            f'💰 តម្លៃ: <b>${total_price:.2f}</b> | 📅 {order_date}'
        )
    full_txt = render_clean_text(
        '<tg-emoji emoji-id="5445023138297447592">📋</tg-emoji> <b>ការបព្ជាទិញរបស់ខ្ញុំ (5 ចុងក្រោយ)៖</b>\\n━━━━━━━━━━━━━━━━━━━━━\\n'
        + "\\n━━━━━━━━━━━━━━━━━━━━━\\n".join(cards)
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
        '<tg-emoji emoji-id="5447579253723918909">💵</tg-emoji> <b>Top Up Balance</b>\\n\\nChoose an amount:'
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
    if bakong_status == 'on':
        rows.append([IBtn(text=f"Pay with Bakong (${amt:.2f})", callback_data=f"topup_bkg_{amt:.2f}", style="primary", icon_custom_emoji_id="6095690437165586962", btn_key="bakongpay")])
    if mkhqr_status == 'on':
        rows.append([IBtn(text=f"Pay with KHQR (${amt:.2f})", callback_data=f"topup_mkhqr_{amt:.2f}", style="primary", icon_custom_emoji_id="5422814644093868925", btn_key="khqr")])
    if not rows:
        rows.append([IBtn(text=f"Pay with ABA (${amt:.2f})", callback_data=f"topup_aba_{amt:.2f}", style="primary", icon_custom_emoji_id="6314519407443845610", btn_key="abapay")])
    rows.append([IBtn(text="Back", callback_data="topup_menu", style="danger", icon_custom_emoji_id="5447651546613449378")])

    text = render_clean_text(
        f'<tg-emoji emoji-id="5447579253723918909">💵</tg-emoji> <b>Top Up Balance: ${amt:.2f}</b>\\n\\n'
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
            img_bytes = create_clean_qr_image(qr_string)
            photo_input = BufferedInputFile(img_bytes, filename="topup_khqr.png")
        except Exception as e:
            logger.error(f"create_clean_qr_image topup failed: {e}")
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
        f"💵 <b>Top Up Balance (ABA Pay)</b>\\n"
        f"━━━━━━━━━━━━━━━━━━━━━\\n"
        f"💰 Amount: <b>${amt:.2f}</b>\\n"
        f"🔖 Payment ID: <code>{payment_id}</code>\\n"
        f"━━━━━━━━━━━━━━━━━━━━━\\n"
        f"សូមស្កេន QR ដើម្បីបញ្ចូលទឹកប្រាក់ ប្រព័ន្ធនឹងបញ្ចូលជូនស្វ័យប្រវត្តិ!"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="បើក  App ABA ទូរទាត់", url=aba_url, style="primary", icon_custom_emoji_id="6325675417491481533", btn_key="open_aba")],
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
        f"✅ <b>បញ្ចូលទឹកប្រាក់ជោគជ័យ!</b>\\n💰 ចំនួនបញ្ចូល: <b>+${amt:.2f}</b>\\n💳 សមតុល្យថ្មី: <b>${new_bal:.2f}</b>"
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
            photo_input = BufferedInputFile(create_clean_qr_image(qr_string), filename="topup_bakong.png")
        except Exception:
            pass
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="Verify Payment", callback_data=f"vfy_topup_bkg_{payment_id}", style="success", icon_custom_emoji_id="5904704361182798355", btn_key="vfy_bkg")],
        [IBtn(text="Cancel QR / បោះបង់ QR", callback_data=f"cancel_qr_{payment_id}", style="danger", icon_custom_emoji_id="6176808917549453468", btn_key="cancel_qr")]
    ])
    cap = f"💵 <b>Top Up Balance (Bakong KHQR)</b>\\n💰 Amount: <b>${amt:.2f}</b>\\n🔖 Payment ID: <code>{payment_id}</code>"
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

    item = execute_db("SELECT items.name, items.price, items.reseller_price, categories.name, items.reseller_vip_price FROM items JOIN categories ON items.cat_id = categories.id WHERE items.id=?", (item_id,), fetch=True)
    if not item:
        return await call.message.answer("❌ មិនមានទិន្នន័យទំនិញនេះទេ!")

    cat_name, item_name = item[3], item[0]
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
            photo_input = BufferedInputFile(create_clean_qr_image(qr_str), filename="khqrpay_aba.png")
        except Exception as e:
            logger.error(f"khqrpay QR image error: {e}")

    cap = f"""Payment Summary (khqrpay.site)
━━━━━━━━━━━━━━━━━━━━━
Item: {cat_name}
Plan: {item_name}
Quantity: {qty}
Unit Price: ${u_price:.2f}
Total Price: ${total:.2f}
Payment ID: <code>{payment_id}</code>
Method: Instant Delivery (ABA Pay)
━━━━━━━━━━━━━━━━━━━━━
Scan the KHQR to pay. Your order will be fulfilled automatically after confirmation."""

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="បើក  App ABA ទូរទាត់", url=aba_url, style="primary", icon_custom_emoji_id="6325675417491481533", btn_key="open_aba")],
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
    run_bg_task(poll_khqrpay_payment(call, uid, call.message.chat.id, payment_id, item_id, qty, sent_msg.message_id, total, item_name, bot, db_ctx, owner_ctx, clone_ctx))

async def poll_khqrpay_payment(call, uid, chat_id, payment_id, item_id, qty, msg_id, total_paid, item_name, current_bot: Bot, db_ctx, owner_ctx, clone_ctx):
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
            await deliver_item(call, uid, chat_id, item_id, qty, msg_id, total_paid, item_name, current_bot)
            return
        await asyncio.sleep(5)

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
            photo_input = BufferedInputFile(create_clean_qr_image(qr_str), filename="topup_khqrpay.png")
        except Exception as e:
            logger.error(f"khqrpay topup QR error: {e}")

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="បើក  App ABA ទូរទាត់", url=aba_url, style="primary", icon_custom_emoji_id="6325675417491481533", btn_key="open_aba")],
        [IBtn(text="Cancel QR", callback_data=f"cancel_qr_{payment_id}", style="danger", icon_custom_emoji_id="6102914615107133393", btn_key="cancel_qr")]
    ])
    try: await loading_msg.delete()
    except Exception: pass
    cap = f"💵 <b>Top Up Balance (ABA - khqrpay.site)</b>\\n💰 Amount: <b>${amt:.2f}</b>\\n🔖 Payment ID: <code>{payment_id}</code>"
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
    item = execute_db(\'\'\'SELECT items.name, items.price, items.reseller_price, categories.name, items.reseller_vip_price FROM items JOIN categories ON items.cat_id = categories.id WHERE items.id=?\'\'\', (item_id,), fetch=True)
        
    cat_name, item_name = item[3], item[0]
    vip_p = item[4] if (len(item) > 4 and item[4] and item[4] > 0) else 0.0
    if is_vip and vip_p > 0: u_price = vip_p
    elif is_res: u_price = item[2]
    else: u_price = item[1]
    total = u_price * qty
    
    manual_img = get_setting('manual_khqr_image')
    if not manual_img: return await call.answer("❌ Admin មិនទាន់បានកំណត់រូបភាព KHQR ទេ!", show_alert=True)
        
    cap = f"""<tg-emoji emoji-id="6235459831302460476">💰</tg-emoji> Amount Paid: <b>${total:.2f}</b>\\n<tg-emoji emoji-id="5258049708525380488">🎮</tg-emoji> Game : <b>{cat_name}</b>\\n<tg-emoji emoji-id="5431897022456145283">⏱</tg-emoji> Duration: <b>{item_name}</b>\\n\\n<tg-emoji emoji-id="5445195276291693508">✅</tg-emoji> សូមបងយក KHQR ផ្ទាល់ខ្លួនរបស់អេតមីនទៅផេរក្នុងធានាគារណាមួយដែលបងប្រើចុះ ។\\n<tg-emoji emoji-id="6035162669948867129">📊</tg-emoji> បញ្ជាក់ពេលដែលបងផេររួចសូមថតវិក្កយប័ត្រផ្ញើចូលមកកាន់បតវិញផងដើម្បីអោយអេតមីនពិនិត្យមើលជូន"""
    try: await call.message.delete()
    except: pass
    
    kb = InlineKeyboardMarkup(inline_keyboard=[[IBtn(text="❌ បោះបង់", callback_data="cancel_action", style="danger")]])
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
    cap = f"""🧾 <b>វិក្កយប័ត្រថ្មី (KHQR Manual)</b>\\n- ID: <code>{uid}</code>\\n- User: {u_name} ({u_user})\\n- ទំនិញ: {item_name}\\n- ចំនួន: {qty}\\n- តម្លៃសរុប: ${total:.2f}"""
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
    await call.message.edit_caption(caption=call.message.caption + "\\n\\n✅ <b>អេតមីនបានបញ្ជាក់សំណើរ និងផ្ញើទំនិញរួចរាល់!</b>", reply_markup=None)
    await call.answer("✅ បានបញ្ជាក់សំណើរ!", show_alert=True)

@dp.callback_query(F.data.startswith("mqr_"))
async def reject_manual_receipt(call: CallbackQuery, bot: Bot):
    uid = int(call.data.split("_")[1])
    try: await bot.send_message(uid, "❌ សំណើរបង់ប្រាក់របស់អ្នកត្រូវបានបដិសេធដោយ Admin! សូមទាក់ទង Admin សម្រាប់ព័ត៌មានបន្ថែម។")
    except: pass
    await call.message.edit_caption(caption=call.message.caption + "\\n\\n❌ <b>សំណើរត្រូវបានបោះបង់!</b>", reply_markup=None)
    await call.answer("❌ បានបោះបង់សំណើរ!", show_alert=True)

# ====================================================================================================
# [ ផ្នែក ADMIN PANEL SETTINGS (NEW SMART FEATURES) ]
# ====================================================================================================

@dp.callback_query(F.data == "adm_settings")
async def adm_settings_handler(call: CallbackQuery):
    try: await call.answer()
    except Exception: pass
    mkhqr_status = get_setting('manual_khqr_status', 'off')
    if mkhqr_status == 'on': btn_khqr_toggle = IBtn(text="🔕បិទKHQR", callback_data="toggle_mkhqr", style="danger")
    else: btn_khqr_toggle = IBtn(text="🔔បើកKHQR", callback_data="toggle_mkhqr", style="success")

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="📊Located", callback_data="adm_located", style="primary")],
        [IBtn(text="👥User", callback_data="adm_users_list", style="primary")],
        [IBtn(text="📉របាយការណ៍ការបព្ជាទិញបស់ភ្ញៀវ", callback_data="adm_sales_report", style="primary")],
        [IBtn(text="🚫Ban User", callback_data="adm_ban_list", style="danger"), IBtn(text="🔑Unban User", callback_data="adm_unban_list", style="success")],
        [IBtn(text="🖼កំណត់ KHQR", callback_data="adm_set_mkhqr", style="primary"), btn_khqr_toggle],
        [IBtn(text="Setting Payment ABA", callback_data="adm_aba_settings", style="primary", icon_custom_emoji_id="6316599954026535998")],
        [IBtn(text="Setting ABA (khqrpay.site)", callback_data="adm_khqrpay_settings", style="primary", icon_custom_emoji_id="6316599954026535998")],
        [IBtn(text="Setting Payment Bakong", callback_data="adm_bakong_settings", style="primary", icon_custom_emoji_id="6095690437165586962")],
        [IBtn(text="Setting Binance Pay", callback_data="adm_binance_settings", style="primary", icon_custom_emoji_id="5793944030861598035")],
        [IBtn(text="Edit Contact Admin", callback_data="adm_edit_contact_url", style="primary", icon_custom_emoji_id="6154233835002271015")],
        [IBtn(text="រៀបចំបូតុង", callback_data="adm_btn_organizer", style="primary", icon_custom_emoji_id="5335054400513649848")],
        [IBtn(text="Back", callback_data="back_admin", style="danger", icon_custom_emoji_id="6035130900075777681")]
    ])
    text = "<tg-emoji emoji-id=\\"6151986639393531426\\">⚙️</tg-emoji> សូមបងប្រើប្រាស់មុខងារក្នុង Setting នេះទៅដែលមានមុខងាឆ្លាតវ័យ\\nចុចបូតុងខាងក្រោមដើម្បីប្រើវា៖"
    await call.message.edit_text(text, reply_markup=kb)
    await call.answer()

@dp.callback_query(F.data == "toggle_mkhqr")
async def toggle_mkhqr_handler(call: CallbackQuery):
    curr = get_setting('manual_khqr_status', 'off')
    execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('manual_khqr_status', 'off' if curr == 'on' else 'on'))
    await adm_settings_handler(call)

@dp.callback_query(F.data == "adm_set_mkhqr")
async def adm_set_mkhqr_handler(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("🖼 សូមផ្ញើរូបភាព KHQR ផ្ទាល់ខ្លួនរបស់ Admin មកទីនេះ៖", reply_markup=cancel_inline())
    await state.set_state(AdminManualQR.photo)
    await call.answer()

@dp.message(AdminManualQR.photo, F.photo)
async def save_manual_khqr(msg: Message, state: FSMContext):
    execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('manual_khqr_image', msg.photo[-1].file_id))
    await msg.answer("✅ បានកំណត់រូបភាព KHQR ផ្ទាល់ខ្លួនជោគជ័យ!")
    await state.clear()

@dp.callback_query(F.data == "adm_located")
async def adm_located_handler(call: CallbackQuery):
    total_rev = execute_db('SELECT SUM(total_price) FROM orders', fetch=True)[0] or 0.0
    total_qty = execute_db('SELECT SUM(qty) FROM orders', fetch=True)[0] or 0
    text = f"📊Located\\n💸ប្រាក់ចំណូល : <b>${total_rev:.2f}</b>\\n📦លក់ទំនិញបាន : <b>{total_qty} ដុំ</b>"
    kb = InlineKeyboardMarkup(inline_keyboard=[[IBtn(text="Back", callback_data="adm_settings", style="danger", icon_custom_emoji_id="6035130900075777681")]])
    await call.message.edit_text(text, reply_markup=kb)
    await call.answer()

@dp.callback_query(F.data == "adm_users_list")
async def adm_users_list_handler(call: CallbackQuery):
    users = execute_db('SELECT id, first_name, username FROM users ORDER BY id DESC LIMIT 50', fetchall=True)
    count = execute_db('SELECT COUNT(*) FROM users', fetch=True)[0]
    text = f"👥អ្នកប្រើប្រាស់ចុងក្រោយ <b>{count} នាក់</b>\\n\\n"
    for u in users:
        uname = f"@{u[2]}" if u[2] else "គ្មាន"
        fname = u[1] or "Unknown"
        text += f"- <code>{u[0]}</code> | {fname} | {uname}\\n"
    kb = InlineKeyboardMarkup(inline_keyboard=[[IBtn(text="Back", callback_data="adm_settings", style="danger", icon_custom_emoji_id="6035130900075777681")]])
    await call.message.edit_text(text, reply_markup=kb)
    await call.answer()

@dp.callback_query(F.data == "adm_sales_report")
async def adm_sales_report_handler(call: CallbackQuery):
    total_rev = execute_db('SELECT SUM(total_price) FROM orders', fetch=True)[0] or 0.0
    total_qty = execute_db('SELECT SUM(qty) FROM orders', fetch=True)[0] or 0
    orders = execute_db('SELECT o.id, o.total_price, o.date, i.name FROM orders o JOIN items i ON o.item_id = i.id ORDER BY o.id DESC LIMIT 10', fetchall=True)
    
    text = f"📉 <b>របាយការណ៍ការបព្ជាទិញបស់ភ្ញៀវ</b>\\n━━━━━━━━━━━━━━━━━━━━━━━━━━━━\\n💸 ចំណូលសរុប : <b>${total_rev:.2f}</b>\\n📦 លក់បានសរុប : <b>{total_qty} ដុំ</b>\\n\\n📝 ប្រតិបត្តិការថ្មីៗ:\\n"
    for o in orders: text += f"▪️ #<b>{o[0]}</b> | ${o[1]:.2f} | {o[3]} | <code>{o[2]}</code>\\n"
        
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="🔄 Refresh", callback_data="adm_sales_report", style="success")],
        [IBtn(text="Back", callback_data="adm_settings", style="danger", icon_custom_emoji_id="6035130900075777681")]
    ])
    try: await call.message.edit_text(text, reply_markup=kb)
    except: pass
    await call.answer()

# --- KHQRPAY.SITE ABA SETTINGS ---
@dp.callback_query(F.data == "adm_khqrpay_settings")
async def adm_khqrpay_settings_handler(call: CallbackQuery):
    raw_key = (get_setting('khqrpay_api_key', '') or '').strip()
    key_disp = f"{raw_key[:6]}••••••••{raw_key[-4:]}" if len(raw_key) > 10 else ("••••••••" if raw_key else "មិនទាន់កំណត់")
    status = get_setting('khqrpay_pay_status', 'off')
    btn_toggle = IBtn(text="🔕បិទ ABA (khqrpay)", callback_data="toggle_khqrpay", style="danger") if status == 'on' else IBtn(text="🔔បើក ABA (khqrpay)", callback_data="toggle_khqrpay", style="success")

    text = f"""<tg-emoji emoji-id="6316599954026535998">🏦</tg-emoji> <b>Setting Payment ABA (khqrpay.site)</b>
━━━━━━━━━━━━━━━━━━━━━
🔑 <b>API Key :</b> <code>{key_disp}</code>
📊 <b>ស្ថានភាព :</b> <b>{"បើកដំណើរការ 🟢" if status == "on" else "បានបិទ 🔴"}</b>
⏱ <b>Check Payment :</b> <code>5 វិនាទី / ម្ដង</code>
━━━━━━━━━━━━━━━━━━━━━
👉 សូមបញ្ចូល API Key (<code>sk_...</code>) ពី khqrpay.site៖"""

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="🔑 ប្ដូរ API Key (khqrpay.site)", callback_data="adm_edit_khqrpay_api", style="primary")],
        [btn_toggle],
        [IBtn(text="Back", callback_data="adm_settings", style="danger", icon_custom_emoji_id="6035130900075777681")]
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
    btn_binance_toggle = IBtn(text="🔕បិទ Binance Pay", callback_data="toggle_binancepay", style="danger") if binance_status == 'on' else IBtn(text="🔔បើក Binance Pay", callback_data="toggle_binancepay", style="success")
    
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
        [IBtn(text="🏷 កំណត់ Binance Pay ID", callback_data="adm_edit_binance_id", style="primary", icon_custom_emoji_id="5793944030861598035")],
        [btn_binance_toggle],
        [IBtn(text="Back", callback_data="adm_settings", style="danger", icon_custom_emoji_id="6035130900075777681")]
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
    btn_aba_toggle = IBtn(text="🔕បិទABA PAY", callback_data="toggle_abapay", style="danger") if aba_status == 'on' else IBtn(text="🔔បើកABA PAY", callback_data="toggle_abapay", style="success")
        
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
        [IBtn(text="🔑 ប្ដូរ API Key", callback_data="adm_edit_aba_api", style="primary")],
        [IBtn(text="🏷 ប្ដូរ ID Merchan", callback_data="adm_edit_aba_merch", style="primary", icon_custom_emoji_id="6231134485702779241")],
        [btn_aba_toggle],
        [IBtn(text="Back", callback_data="adm_settings", style="danger", icon_custom_emoji_id="6035130900075777681")]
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
    btn_bakong_toggle = IBtn(text="🔕បិទ បាគង", callback_data="toggle_bakongpay", style="danger") if bakong_status == 'on' else IBtn(text="🔔បើក បាគង", callback_data="toggle_bakongpay", style="success")

    text = f"""<tg-emoji emoji-id="6095690437165586962">🏦</tg-emoji> <b>Setting Bakong (khqrpay.site KHQR)</b>
━━━━━━━━━━━━━━━━━━━━━
🏷 <b>ID Bakong :</b> <code>{account_disp}</code>
🔑 <b>API Key :</b> <code>{token_disp}</code>
⏱ <b>Check Payment :</b> <code>5 វិនាទី / ម្ដង</code>
━━━━━━━━━━━━━━━━━━━━━
👉 សូមចុចបូតុងខាងក្រោមដើម្បីប្ដូរ API ឬ ID Bakong៖"""

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="🔑 ប្ដូរ API", callback_data="adm_edit_bakong_token", style="primary")],
        [IBtn(text="🏷 ប្ដូរ ID Bakong", callback_data="adm_edit_bakong_user", style="primary")],
        [btn_bakong_toggle],
        [IBtn(text="Back", callback_data="adm_settings", style="danger", icon_custom_emoji_id="6035130900075777681")]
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

@dp.callback_query(F.data.in_(["adm_edit_bakong_base", "adm_edit_bakong_url"]))
async def adm_edit_bakong_base(call: CallbackQuery, state: FSMContext):
    curr = get_setting('bakong_api_base', BAKONG_API_BASE_DEFAULT)
    await call.message.edit_text(f"🌐 <b>បញ្ចូល API Base / Proxy របស់បាគង៖</b>\\n(បច្ចុប្បន្ន: <code>{curr}</code>)\\n\\n👉 <i>ឧទាហរណ៍៖\\n- <code>https://api-bakong.nbc.gov.kh/v1</code> (Official)\\n- <code>http://bakong.apsara.fun/v1</code> (Proxy)\\n- <code>https://api.khqr.dev/v1</code></i>", reply_markup=cancel_inline())
    await state.set_state(AdminBakong.api_base)
    await call.answer()

@dp.message(AdminBakong.api_base)
async def save_bakong_base(msg: Message, state: FSMContext):
    base = msg.text.strip().rstrip('/')
    execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('bakong_api_base', base))
    await msg.answer(f"✅ បានផ្លាស់ប្តូរ API Base: <b>{base}</b> ជោគជ័យ!", reply_markup=admin_back_inline("adm_bakong_settings"))
    await state.clear()


# ====================================================================================================
# [ 📞 EDIT CONTACT ADMIN (ADMIN SETTINGS) ]
# ====================================================================================================

@dp.callback_query(F.data == "adm_edit_contact_url")
async def adm_edit_contact_url_prompt(call: CallbackQuery, state: FSMContext):
    curr = get_setting('contact_admin_url', 'https://t.me/Vbenstore168')
    await call.message.edit_text(f"✏️ <b>សូមវាយបញ្ចូល Link ឬ Username Telegram សម្រាប់ Contact Admin៖</b>\\n(បច្ចុប្បន្ន: <code>{curr}</code>)\\n\\n👉 <i>ឧទាហរណ៍: @Vbenstore168 ឬ https://t.me/Vbenstore168</i>", reply_markup=cancel_inline())
    await state.set_state(AdminContentSetting.contact_url)
    await call.answer()

@dp.message(AdminContentSetting.contact_url)
async def save_contact_url_handler(msg: Message, state: FSMContext):
    raw = msg.text.strip()
    if raw.startswith("@"):
        url = f"https://t.me/{raw[1:]}"
    elif not raw.startswith("http://") and not raw.startswith("https://"):
        url = f"https://t.me/{raw}"
    else:
        url = raw
    execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('contact_admin_url', url))
    await msg.answer(f"✅ បានកែប្រែ Link Contact Admin ទៅជា: <b>{url}</b> ជោគជ័យ!", reply_markup=admin_back_inline("adm_settings"))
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
        row.append(IBtn(text=f"🚫 {fname[:10]}", callback_data=f"ban_{u[0]}", style="danger"))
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
        row.append(IBtn(text=f"🔑 {fname[:10]}", callback_data=f"unban_{u[0]}", style="success"))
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
        [IBtn(text="Manager Add Game / del", callback_data="adm_mgr_api_game", style="success", icon_custom_emoji_id="5445023138297447592")],
        [IBtn(text="💰ដាក់ប្រាក់", callback_data="adm_api_deposit", style="success")],
        [IBtn(text="បង្កើត ផលលិតផល", callback_data="adm_add_cat", style="success", icon_custom_emoji_id="5445146945024720188")],
        [IBtn(text="បង្កើត កព្ចាប់", callback_data="adm_add_item", style="success", icon_custom_emoji_id="5447253390260207116")],
        [IBtn(text="🔕បិទ/បើកមុខងា", callback_data="adm_toggle_cat_status", style="primary")],
        [IBtn(text="កែឈ្មោះផលលិតផល", callback_data="adm_rename_cat", style="primary", icon_custom_emoji_id="5445128296276718145")],
        [IBtn(text="កែឈ្មោះទំនិញ", callback_data="adm_rename_item", style="primary", icon_custom_emoji_id="5445128296276718145")],
        [IBtn(text="ដាក់វីដេអូ ឬ រូបភាព (Category)", callback_data="adm_add_cat_media", style="primary")],
        [IBtn(text="លុបវីដេអូ ឬ រូបភាព", callback_data="adm_del_cat_media", style="danger")],
        [IBtn(text="ដាក់អត្ថបទ ( ផលលិតផល )", callback_data="adm_add_cat_desc", style="primary", icon_custom_emoji_id="5444988177263654261")],
        [IBtn(text="ដកអត្ថបទ ( ផលលិតផល )", callback_data="adm_del_cat_desc", style="danger", icon_custom_emoji_id="5447385112612208213")],
        [IBtn(text="ដាក់ File/Link ពេលទិញរួច", callback_data="adm_add_post_media", style="primary")],
        [IBtn(text="លុប File/Link ពេលទិញរួច", callback_data="adm_del_post_media", style="danger")],
        [IBtn(text="Back", callback_data="back_admin", style="danger", icon_custom_emoji_id="6035130900075777681")]
    ])
    await call.message.edit_text("🛒 <b>គ្រប់គ្រងផលិតផល និងទំនិញ</b>", reply_markup=kb)


@dp.callback_query(F.data == "adm_api_deposit")
async def adm_api_deposit_start(call: CallbackQuery, state: FSMContext):
    try: await call.answer()
    except Exception: pass
    bal_str = "មិនស្គាល់"
    try:
        bal_data = await ResellerAPIAsync().balance()
        if isinstance(bal_data, dict):
            bal_str = f"${bal_data.get('balance', bal_data.get('amount', bal_data))}"
        else:
            bal_str = str(bal_data)
    except Exception:
        pass
    await state.set_state(AdminApiDeposit.amount)
    await call.message.edit_text(
        f"💰 <b>ដាក់ប្រាក់ចូលវេបសាយ API</b>\\n"
        f"━━━━━━━━━━━━━━━━━━━━━\\n"
        f"💳 សមតុល្យបច្ចុប្បន្នក្នុងវេបសាយ៖ <b>{escape_html(bal_str)}</b>\\n\\n"
        f"👉 <b>សូមវាយបញ្ចូលចំនួនទឹកប្រាក់ (USD) ដែលចង់ដាក់ចូលវេបសាយ (ឧ. 10 ឬ 50)៖</b>",
        reply_markup=cancel_inline()
    )

@dp.message(AdminApiDeposit.amount)
async def adm_api_deposit_amount(msg: Message, state: FSMContext):
    try:
        amt = float((msg.text or "").strip().replace("$", ""))
        if amt <= 0:
            raise ValueError("neg")
    except Exception:
        return await msg.answer("❌ សូមបញ្ចូលចំនួនទឹកប្រាក់ជាលេខត្រឹមត្រូវ (ឧ. 10)៖", reply_markup=cancel_inline())

    await state.update_data(api_dep_amt=amt)
    wait_m = await msg.answer("⏳ កំពុងពិនិត្យវិធីបង់ប្រាក់របស់វេបសាយ API...")
    api = ResellerAPIAsync()
    methods = []
    for path in ("/payment-methods", "/deposit/methods", "/deposit-methods"):
        try:
            res = await api._call("GET", path)
            if isinstance(res, list) and res:
                methods = res
                break
            elif isinstance(res, dict) and (res.get("methods") or res.get("data")):
                methods = res.get("methods") or res.get("data")
                break
        except Exception:
            continue

    if not methods:
        # Try direct deposit creation to see if /deposit or /topup exists
        for dep_path in ("/deposit", "/topup", "/aba/deposit"):
            try:
                dep_res = await api._call("POST", dep_path, {"amount": round(amt, 2), "method": "aba"})
                if isinstance(dep_res, dict) and (dep_res.get("qr") or dep_res.get("qr_string") or dep_res.get("qr_image") or dep_res.get("pay_url")):
                    await state.clear()
                    qr_s = dep_res.get("qr") or dep_res.get("qr_string")
                    cap = f"💰 <b>ដាក់ប្រាក់ចូលវេបសាយ (${amt:.2f})</b>\\nសូមស្កេន QR ខាងក្រោមដើម្បីដាក់ប្រាក់ចូលវេបសាយ!"
                    if qr_s:
                        await wait_m.delete()
                        return await msg.answer_photo(BufferedInputFile(create_clean_qr_image(qr_s), filename="api_dep.png"), caption=cap)
                    elif dep_res.get("pay_url"):
                        return await wait_m.edit_text(cap + f"\\n🔗 {dep_res.get('pay_url')}", reply_markup=admin_back_inline("adm_manage_products"))
            except Exception:
                continue

        await state.clear()
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [IBtn(text="🌐 បើកវេបសាយដាក់ប្រាក់", url="https://reseller.panelkey.shop", style="primary")],
            [IBtn(text="Back", callback_data="adm_manage_products", style="danger", icon_custom_emoji_id="6035130900075777681")]
        ])
        return await wait_m.edit_text(
            f"ℹ️ <b>វេបសាយ API មិនទាន់បើក Endpoint ដាក់ប្រាក់ផ្ទាល់តាម API ទេ</b>\\n"
            f"💰 ចំនួនដែលចង់ដាក់៖ <b>${amt:.2f}</b>\\n\\n"
            f"👉 សូមចុចបូតុងខាងក្រោមដើម្បីចូលទៅដាក់ប្រាក់ក្នុងវេបសាយដោយផ្ទាល់៖",
            reply_markup=kb
        )

    kb_rows = []
    for m_item in methods:
        m_id = m_item.get("id") or m_item.get("code") or m_item.get("name", "aba")
        m_name = m_item.get("name") or str(m_id).upper()
        kb_rows.append([IBtn(text=f"🏦 {m_name} (${amt:.2f})", callback_data=f"apidep_pay_{m_id}", style="primary")])
    kb_rows.append([IBtn(text="Back", callback_data="adm_manage_products", style="danger", icon_custom_emoji_id="6035130900075777681")])
    await wait_m.edit_text(
        f"💰 <b>ដាក់ប្រាក់ចូលវេបសាយ: ${amt:.2f}</b>\\n👉 សូមជ្រើសរើសធនាគាររបស់វេបសាយខាងក្រោម៖",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=kb_rows)
    )

@dp.callback_query(F.data.startswith("apidep_pay_"))
async def adm_api_deposit_exec(call: CallbackQuery, state: FSMContext):
    try: await call.answer()
    except Exception: pass
    method = call.data.replace("apidep_pay_", "")
    data = await state.get_data()
    amt = float(data.get("api_dep_amt", 0))
    await state.clear()
    api = ResellerAPIAsync()
    for dep_path in ("/deposit", "/topup"):
        try:
            dep_res = await api._call("POST", dep_path, {"amount": round(amt, 2), "method": method})
            if isinstance(dep_res, dict):
                qr_s = dep_res.get("qr") or dep_res.get("qr_string")
                if qr_s:
                    await call.message.delete()
                    return await call.message.answer_photo(
                        BufferedInputFile(create_clean_qr_image(qr_s), filename="api_dep.png"),
                        caption=f"💰 <b>ដាក់ប្រាក់ចូលវេបសាយ (${amt:.2f}) - {escape_html(method)}</b>"
                    )
                elif dep_res.get("pay_url"):
                    return await call.message.edit_text(
                        f"💰 <b>ដាក់ប្រាក់ (${amt:.2f})</b>\\n🔗 {dep_res.get('pay_url')}",
                        reply_markup=admin_back_inline("adm_manage_products")
                    )
        except Exception:
            continue
    await call.message.edit_text("❌ មិនអាចបង្កើត QR ពីវេបសាយបានទេ!", reply_markup=admin_back_inline("adm_manage_products"))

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
        "🔕 <b>បិទ/បើកមុខងារ ផលលិតផល</b>\\n👉 ចុចលើផលិតផលណាមួយដើម្បី បិទ ឬ បើក ការទិញ៖",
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

@dp.callback_query(F.data == "adm_mgr_api_game")
async def adm_mgr_api_game_handler(call: CallbackQuery):
    try: await call.answer()
    except Exception: pass
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="Add Game", callback_data="adm_api_add_game", style="success", icon_custom_emoji_id="5258508428212445001")],
        [IBtn(text="Delete Game", callback_data="adm_del_cat", style="danger", icon_custom_emoji_id="5258130763148172425")],
        [IBtn(text="Delete Package", callback_data="adm_del_item", style="danger", icon_custom_emoji_id="5258215635996908355")],
        [IBtn(text="ដាក់ប្រាក់ចំណេញ", callback_data="adm_set_profit", style="primary", icon_custom_emoji_id="5814557301196984341")],
        [IBtn(text="ដាក់តម្លៃ Reseller VIP នឹង តម្លៃ Reseller", callback_data="adm_set_reseller_prices", style="primary", icon_custom_emoji_id="5447387942995655277")],
        [IBtn(text="ប្ដូរ api", callback_data="adm_change_api", style="primary", icon_custom_emoji_id="5447420365703773550")],
        [IBtn(text="Back", callback_data="adm_manage_products", style="danger", icon_custom_emoji_id="6035130900075777681")]
    ])
    await call.message.edit_text(
        "<tg-emoji emoji-id=\\"5445023138297447592\\">🔑</tg-emoji> <b>Manager Add Game / del</b>\\nសូមជ្រើសរើសមុខងារខាងក្រោម៖",
        reply_markup=kb
    )

# ====================================================================================================
# [ 🎮 API AUTO ADD GAME / DELETE GAME & PACKAGE / PROFIT / RESELLER VIP PRICE / CHANGE API ]
# ====================================================================================================

def _build_api_game_page_kb(catalog, page=1, per_page=5):
    total = len(catalog)
    total_pages = max(1, (total + per_page - 1) // per_page)
    page = max(1, min(page, total_pages))
    start = (page - 1) * per_page
    end = start + per_page

    kb_rows = []
    for idx in range(start, min(end, total)):
        prod = catalog[idx]
        p_name = prod.get("name", f"Game {idx+1}")
        pkg_cnt = len(prod.get("packages", []))
        kb_rows.append([IBtn(
            text=f"{p_name} ({pkg_cnt} កញ្ចប់)",
            callback_data=f"apigame_pick_{idx}",
            style="primary",
            icon_custom_emoji_id="5258508428212445001"
        )])

    if total > per_page:
        prev_p = page - 1 if page > 1 else total_pages
        next_p = page + 1 if page < total_pages else 1
        kb_rows.append([
            IBtn(text="⬅️", callback_data=f"apigame_page_{prev_p}", style="primary"),
            IBtn(text=f"📋 {page}/{total_pages}", callback_data="apigame_page_noop", style="primary"),
            IBtn(text="➡️", callback_data=f"apigame_page_{next_p}", style="primary"),
        ])

    kb_rows.append([IBtn(text="Back", callback_data="adm_mgr_api_game", style="danger", icon_custom_emoji_id="6035130900075777681")])
    return InlineKeyboardMarkup(inline_keyboard=kb_rows), page, total_pages

@dp.callback_query(F.data == "adm_api_add_game")
async def adm_api_add_game_start(call: CallbackQuery, state: FSMContext):
    try: await call.answer()
    except Exception: pass
    await state.set_state(AdminApiAddGame.game_name)
    catalog = []
    api_err = None
    try:
        catalog = await ResellerAPIAsync().catalog() or []
    except Exception as e:
        api_err = str(e)

    await state.update_data(api_catalog=catalog)
    kb, page, total_pages = _build_api_game_page_kb(catalog, page=1, per_page=5)

    extra = ""
    if api_err:
        extra = f"\\n⚠️ <i>(API ភ្ជាប់បណ្ដោះអាសន្នមិនទាន់បាន: {escape_html(api_err[:80])})</i>"
    await call.message.edit_text(
        f"<tg-emoji emoji-id=\\"5258508428212445001\\">🎮</tg-emoji> <b>Add Game (Auto API Stock)</b>\\n"
        f"📋 <b>ហ្គេមក្នុងវេបសាយសរុប៖ {len(catalog)} ហ្គេម</b>\\n\\n"
        f"👉 <b>សូមវាយបញ្ចូលឈ្មោះហ្គេមដែលចង់ទាញយក (ឬចុចរើសហ្គេមខាងក្រោម)៖</b>" + extra,
        reply_markup=kb
    )

@dp.callback_query(F.data == "apigame_page_noop")
async def apigame_page_noop_handler(call: CallbackQuery):
    await call.answer()

@dp.callback_query(F.data.startswith("apigame_page_"))
async def apigame_page_nav_handler(call: CallbackQuery, state: FSMContext):
    try: await call.answer()
    except Exception: pass
    page = int(call.data.replace("apigame_page_", ""))
    data = await state.get_data()
    catalog = data.get("api_catalog", [])
    if not catalog:
        try:
            catalog = await ResellerAPIAsync().catalog() or []
            await state.update_data(api_catalog=catalog)
        except Exception:
            pass
    kb, page, total_pages = _build_api_game_page_kb(catalog, page=page, per_page=5)
    try:
        await call.message.edit_reply_markup(reply_markup=kb)
    except Exception:
        await call.message.edit_text(
            f"<tg-emoji emoji-id=\\"5258508428212445001\\">🎮</tg-emoji> <b>Add Game (Auto API Stock)</b>\\n"
            f"📋 <b>ហ្គេមក្នុងវេបសាយសរុប៖ {len(catalog)} ហ្គេម</b>\\n\\n"
            f"👉 <b>សូមវាយបញ្ចូលឈ្មោះហ្គេមដែលចង់ទាញយក (ឬចុចរើសហ្គេមខាងក្រោម)៖</b>",
            reply_markup=kb
        )

async def _process_selected_api_game(target_msg_or_call, state: FSMContext, prod: dict):
    game_name = prod.get("name", "Game")
    packages = prod.get("packages", [])
    if not packages:
        txt = f"❌ ហ្គេម <b>{escape_html(game_name)}</b> មិនមានកញ្ចប់ (Packages) ក្នុង API ទេ!"
        if isinstance(target_msg_or_call, CallbackQuery):
            return await target_msg_or_call.message.edit_text(txt, reply_markup=admin_back_inline("adm_mgr_api_game"))
        return await target_msg_or_call.answer(txt, reply_markup=admin_back_inline("adm_mgr_api_game"))

    await state.update_data(selected_product=prod)
    profit = float(get_setting("profit_margin", "0") or 0.0)
    kb_rows = []
    for p_idx, p in enumerate(packages):
        stk = "∞" if p.get("stock") is None else str(p.get("stock"))
        api_p = float(p.get("price", 0))
        sell_p = api_p + profit
        kb_rows.append([IBtn(
            text=f"{p.get('name')} | ${sell_p:.2f} (ស្តុក API: {stk})",
            callback_data=f"apipkg_pick_{p_idx}",
            style="primary",
            icon_custom_emoji_id="5258508428212445001"
        )])
    kb_rows.append([IBtn(text="✅ ទាញទាំងអស់ (All Packages)", callback_data="apipkg_pick_all", style="success")])
    kb_rows.append([IBtn(text="Back", callback_data="adm_api_add_game", style="danger", icon_custom_emoji_id="6035130900075777681")])

    txt = (
        f"<tg-emoji emoji-id=\\"5258508428212445001\\">🎮</tg-emoji> <b>ហ្គេម៖ {escape_html(game_name)}</b>\\n"
        f"📦 <b>មានកញ្ចប់សរុប {len(packages)} កញ្ចប់</b>\\n"
        f"━━━━━━━━━━━━━━━━━━━━━\\n"
        f"👉 <b>សូមចុចជ្រើសរើសកញ្ចប់ដែលចង់ទាញយកស្តុកខាងក្រោម៖</b>"
    )
    if isinstance(target_msg_or_call, CallbackQuery):
        await target_msg_or_call.message.edit_text(txt, reply_markup=InlineKeyboardMarkup(inline_keyboard=kb_rows))
    else:
        await target_msg_or_call.answer(txt, reply_markup=InlineKeyboardMarkup(inline_keyboard=kb_rows))

@dp.callback_query(F.data.startswith("apipkg_pick_"))
async def adm_api_pick_package_handler(call: CallbackQuery, state: FSMContext):
    try: await call.answer()
    except Exception: pass
    sel = call.data.replace("apipkg_pick_", "")
    data = await state.get_data()
    prod = data.get("selected_product", {})
    packages = prod.get("packages", [])
    if sel == "all":
        selected_pkgs = packages
        pkg_label = f"ទាំងអស់ ({len(packages)} កញ្ចប់)"
    else:
        idx = int(sel)
        if idx < 0 or idx >= len(packages):
            return await call.message.edit_text("❌ កញ្ចប់មិនត្រឹមត្រូវ!", reply_markup=admin_back_inline("adm_mgr_api_game"))
        selected_pkgs = [packages[idx]]
        pkg_label = packages[idx].get("name", "Package")

    await state.update_data(selected_packages=selected_pkgs)
    await state.set_state(AdminApiAddGame.stock_qty)
    await call.message.edit_text(
        f"📦 <b>កញ្ចប់ដែលបានរើស៖ {escape_html(pkg_label)}</b>\\n\\n"
        f"📥 <b>តើអ្នកចង់ទាញស្តុកនឹងមកប៉ុន្មាន Key?</b>\\n"
        f"<i>(បញ្ចូលជាលេខ ឧ. <code>5</code> ឬ <code>0</code> ប្រសិនបើមិនទាន់ទាញ Key ទេ)</i>",
        reply_markup=cancel_inline()
    )

@dp.callback_query(AdminApiAddGame.game_name, F.data.startswith("apigame_pick_"))
async def adm_api_add_game_pick_btn(call: CallbackQuery, state: FSMContext):
    try: await call.answer()
    except Exception: pass
    idx = int(call.data.split("_")[2])
    data = await state.get_data()
    catalog = data.get("api_catalog", [])
    if idx < 0 or idx >= len(catalog):
        return await call.message.edit_text("❌ ហ្គេមមិនត្រឹមត្រូវ!", reply_markup=admin_back_inline("adm_mgr_api_game"))
    await _process_selected_api_game(call, state, catalog[idx])

@dp.message(AdminApiAddGame.game_name)
async def adm_api_add_game_name_text(msg: Message, state: FSMContext):
    query = (msg.text or "").strip().lower()
    if not query:
        return await msg.answer("❌ សូមវាយបញ្ចូលឈ្មោះហ្គេម!", reply_markup=cancel_inline())
    data = await state.get_data()
    catalog = data.get("api_catalog", [])
    if not catalog:
        try:
            catalog = await ResellerAPIAsync().catalog() or []
            await state.update_data(api_catalog=catalog)
        except Exception as e:
            err_s = str(e)
            hint = ""
            if "403" in err_s or "Just a moment" in err_s:
                hint = "\\n\\n💡 <i>វេបសាយ API កំពុងបិទ Cloudflare (403)។ សូមដំឡើង <code>pip install cloudscraper curl_cffi</code> លើ Server ឬបើក Whitelist IP លើវេបសាយ API។</i>"
            return await msg.answer(
                f"❌ <b>មិនអាចទាញយកទិន្នន័យពី API បានទេ!</b>\\n<code>{escape_html(err_s[:220])}</code>{hint}",
                reply_markup=admin_back_inline("adm_mgr_api_game")
            )
    match = None
    for prod in catalog:
        if prod.get("name", "").strip().lower() == query:
            match = prod
            break
    if not match:
        for prod in catalog:
            if query in prod.get("name", "").strip().lower():
                match = prod
                break
    if not match:
        avail = ", ".join([p.get("name", "") for p in catalog[:15]])
        return await msg.answer(
            f"❌ រកមិនឃើញហ្គេមឈ្មោះ <b>{escape_html(msg.text)}</b> ក្នុង API ទេ!\\n\\n📋 <b>ហ្គេមដែលមានក្នុង API៖</b> {escape_html(avail)}\\n👉 សូមវាយឈ្មោះម្តងទៀត៖",
            reply_markup=cancel_inline()
        )
    await _process_selected_api_game(msg, state, match)

@dp.message(AdminApiAddGame.stock_qty)
async def adm_api_add_game_qty(msg: Message, state: FSMContext):
    txt = (msg.text or "").strip()
    if not txt.isdigit() or int(txt) < 0:
        return await msg.answer("❌ សូមបញ្ចូលចំនួនស្តុកជាលេខត្រឹមត្រូវ (ឧ. 5 ឬ 0)៖", reply_markup=cancel_inline())
    await state.update_data(pull_qty=int(txt))
    await state.set_state(AdminApiAddGame.icon)
    await msg.answer(
        "✨ <b>សូមបញ្ចូល Emoji Premium ឬ ID សម្រាប់ហ្គេមនេះ (ឬចុច រំលង)៖</b>",
        reply_markup=skip_emoji_inline("skip_api_game_emoji")
    )

async def _finalize_api_add_game(target, state: FSMContext, icon_id):
    data = await state.get_data()
    prod = data.get("selected_product", {})
    pull_qty = int(data.get("pull_qty", 0))
    game_name = prod.get("name", "Game")
    packages = data.get("selected_packages") or prod.get("packages", [])
    profit = float(get_setting("profit_margin", "0") or 0.0)

    status_msg = None
    if isinstance(target, CallbackQuery):
        status_msg = await target.message.edit_text(f"⏳ <b>កំពុងបង្កើតហ្គេម {escape_html(game_name)} និងទាញយក Key ពី API អូតូ...</b>")
    else:
        status_msg = await target.answer(f"⏳ <b>កំពុងបង្កើតហ្គេម {escape_html(game_name)} និងទាញយក Key ពី API អូតូ...</b>")

    existing_cat = execute_db('SELECT id FROM categories WHERE LOWER(name)=LOWER(?)', (game_name,), fetch=True)
    if existing_cat:
        cat_id = existing_cat[0]
        if icon_id:
            execute_db('UPDATE categories SET icon=? WHERE id=?', (icon_id, cat_id))
    else:
        cat_id = execute_db('INSERT INTO categories (name, icon) VALUES (?, ?)', (game_name, icon_id))
    api = ResellerAPIAsync()
    total_keys_pulled = 0
    pkg_summaries = []

    for p in packages:
        pkg_id = p.get("package_id")
        pkg_name = p.get("name", f"Package {pkg_id}")
        api_price = float(p.get("price", 0))
        sell_price = round(api_price + profit, 2)
        reseller_price = round(api_price + (profit * 0.5), 2) if profit > 0 else round(api_price, 2)
        vip_price = round(api_price, 2)

        item_id = execute_db(
            'INSERT INTO items (cat_id, name, price, reseller_price, reseller_vip_price, icon, api_package_id) VALUES (?, ?, ?, ?, ?, ?, ?)',
            (cat_id, pkg_name, sell_price, reseller_price, vip_price, icon_id, pkg_id)
        )

        pulled_here = 0
        err_note = ""
        if pull_qty > 0 and pkg_id is not None:
            avail_stk = p.get("stock")
            req_qty = pull_qty if avail_stk is None else min(pull_qty, int(avail_stk))
            if req_qty > 0:
                try:
                    ref = f"bot_{cat_id}_{item_id}_{int(time.time())}"
                    order_res = await api.generate(pkg_id, quantity=req_qty, reference=ref)
                    keys_list = order_res.get("keys") or []
                    for k in keys_list:
                        k_str = str(k).strip()
                        if k_str:
                            execute_db('INSERT INTO stock (item_id, key_data, type) VALUES (?, ?, ?)', (item_id, k_str, 'text'))
                            pulled_here += 1
                    total_keys_pulled += pulled_here
                except Exception as e:
                    err_note = f" ⚠️ ({str(e)[:40]})"
            else:
                err_note = " (ស្តុក API អស់)"

        pkg_summaries.append(f"• {escape_html(pkg_name)} — <b>${sell_price:.2f}</b> | ស្តុកទាញបាន: <b>{pulled_here}</b>{err_note}")

    await state.clear()
    summary = (
        f"✅ <b>បានបន្ថែមហ្គេម {escape_html(game_name)} ចូលហាងអូតូជោគជ័យ!</b>\\n"
        f"📦 <b>កញ្ចប់សរុប៖</b> {len(packages)} | 🔑 <b>Key ទាញចូលស្តុកសរុប៖</b> {total_keys_pulled}\\n"
        f"━━━━━━━━━━━━━━━━━━━━━\\n"
        + "\\n".join(pkg_summaries)
    )
    if len(summary) > 3950:
        summary = summary[:3950] + "\\n..."
    await status_msg.edit_text(summary, reply_markup=admin_back_inline("adm_mgr_api_game"))

@dp.callback_query(AdminApiAddGame.icon, F.data == "skip_api_game_emoji")
async def adm_api_add_game_skip_emoji(call: CallbackQuery, state: FSMContext):
    try: await call.answer()
    except Exception: pass
    await _finalize_api_add_game(call, state, None)

@dp.message(AdminApiAddGame.icon)
async def adm_api_add_game_icon(msg: Message, state: FSMContext):
    icon_id = extract_emoji(msg)
    if not icon_id:
        return await msg.answer("❌ ខុសហើយ! សូមផ្ញើជា Premium Emoji ពិតៗ ឬជាលេខ ID របស់វា (ឬចុច រំលង)៖", reply_markup=skip_emoji_inline("skip_api_game_emoji"))
    await _finalize_api_add_game(msg, state, icon_id)

# --- ដាក់ប្រាក់ចំណេញ (PROFIT MARGIN) ---
@dp.callback_query(F.data == "adm_set_profit")
async def adm_set_profit_handler(call: CallbackQuery, state: FSMContext):
    try: await call.answer()
    except Exception: pass
    curr = float(get_setting("profit_margin", "0") or 0.0)
    await state.set_state(AdminSetProfit.amount)
    await call.message.edit_text(
        f"<tg-emoji emoji-id=\\"5814557301196984341\\">💰</tg-emoji> <b>ដាក់ប្រាក់ចំណេញ (Profit Margin)</b>\\n"
        f"━━━━━━━━━━━━━━━━━━━━━\\n"
        f"💵 <b>ប្រាក់ចំណេញបច្ចុប្បន្ន៖</b> <code>+${curr:.2f}</code>\\n\\n"
        f"👉 សូមវាយបញ្ចូលចំនួនប្រាក់ចំណេញជាដុល្លារ (ឧ. <code>0.5</code> ឬ <code>1.0</code>) ដែលចង់បូកបន្ថែមលើតម្លៃដើមពី API៖",
        reply_markup=cancel_inline()
    )

@dp.message(AdminSetProfit.amount)
async def adm_save_profit_handler(msg: Message, state: FSMContext):
    try:
        amt = float((msg.text or "").strip())
        if amt < 0:
            raise ValueError("negative")
    except Exception:
        return await msg.answer("❌ សូមបញ្ចូលជាលេខត្រឹមត្រូវ (ឧ. 0.5 ឬ 1.0)៖", reply_markup=cancel_inline())
    execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('profit_margin', str(amt)))
    await state.clear()
    await msg.answer(
        f"✅ <b>បានកំណត់ប្រាក់ចំណេញ +${amt:.2f} ជោគជ័យ!</b>\\n"
        f"រាល់ការទាញយកហ្គេមថ្មីពី API នឹងបូកប្រាក់ចំណេញនេះដោយស្វ័យប្រវត្តិ។",
        reply_markup=admin_back_inline("adm_mgr_api_game")
    )

# --- ដាក់តម្លៃ RESELLER VIP នឹង តម្លៃ RESELLER (PICK PACKAGE DIRECTLY) ---
@dp.callback_query(F.data == "adm_set_reseller_prices")
async def adm_set_reseller_prices_menu(call: CallbackQuery):
    try: await call.answer()
    except Exception: pass
    items = execute_db("""
        SELECT items.id, items.name, categories.name, items.reseller_price, items.reseller_vip_price, items.icon
        FROM items
        JOIN categories ON items.cat_id = categories.id
        ORDER BY categories.id, items.id
    """, fetchall=True)
    if not items:
        return await call.answer("❌ មិនទាន់មានកញ្ចប់ទំនិញនៅឡើយទេ!", show_alert=True)
    kb = []
    for i in items:
        r_p = float(i[3] or 0)
        v_p = float(i[4] or 0)
        kb.append([IBtn(
            text=f"{i[2]} - {i[1]} (Res:${r_p:.2f} | VIP:${v_p:.2f})",
            callback_data=f"pkgres_{i[0]}",
            style="primary",
            icon_custom_emoji_id=i[5]
        )])
    kb.append([IBtn(text="Back", callback_data="adm_mgr_api_game", style="danger", icon_custom_emoji_id="6035130900075777681")])
    await call.message.edit_text(
        "<tg-emoji emoji-id=\\"5447387942995655277\\">💎</tg-emoji> <b>សូមជ្រើសរើសកញ្ចប់ដើម្បីដាក់តម្លៃ Reseller &amp; Reseller VIP៖</b>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=kb)
    )

@dp.callback_query(F.data.startswith("pkgres_"))
async def adm_pkgres_options(call: CallbackQuery):
    try: await call.answer()
    except Exception: pass
    item_id = int(call.data.split("_")[1])
    row = execute_db("""
        SELECT items.name, categories.name, items.price, items.reseller_price, items.reseller_vip_price
        FROM items JOIN categories ON items.cat_id = categories.id WHERE items.id=?
    """, (item_id,), fetch=True)
    if not row:
        return await call.answer("❌ រកមិនឃើញកញ្ចប់នេះទេ!", show_alert=True)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text=f"✏️ កែតម្លៃ Reseller (${float(row[3] or 0):.2f})", callback_data=f"edit_pkg_res_{item_id}", style="primary", icon_custom_emoji_id="5447387942995655277")],
        [IBtn(text=f"👑 កែតម្លៃ Reseller VIP (${float(row[4] or 0):.2f})", callback_data=f"edit_pkg_vip_{item_id}", style="success", icon_custom_emoji_id="5447387942995655277")],
        [IBtn(text="Back", callback_data="adm_set_reseller_prices", style="danger", icon_custom_emoji_id="6035130900075777681")]
    ])
    await call.message.edit_text(
        f"📦 <b>កញ្ចប់៖ {escape_html(row[1])} - {escape_html(row[0])}</b>\\n"
        f"💵 តម្លៃទូទៅ: <b>${float(row[2] or 0):.2f}</b>\\n"
        f"🏷 តម្លៃ Reseller: <b>${float(row[3] or 0):.2f}</b>\\n"
        f"👑 តម្លៃ Reseller VIP: <b>${float(row[4] or 0):.2f}</b>",
        reply_markup=kb
    )

@dp.callback_query(F.data.startswith("edit_pkg_res_"))
async def adm_edit_pkg_res_prompt(call: CallbackQuery, state: FSMContext):
    try: await call.answer()
    except Exception: pass
    item_id = int(call.data.replace("edit_pkg_res_", ""))
    await state.update_data(target_pkg_id=item_id)
    await state.set_state(AdminResellerPkgPrice.reseller_price)
    await call.message.edit_text("🏷 <b>សូមបញ្ចូលតម្លៃ Reseller ថ្មី (USD)៖</b>", reply_markup=cancel_inline())

@dp.message(AdminResellerPkgPrice.reseller_price)
async def adm_edit_pkg_res_save(msg: Message, state: FSMContext):
    try:
        val = float((msg.text or "").strip())
    except Exception:
        return await msg.answer("❌ សូមវាយបញ្ចូលជាលេខត្រឹមត្រូវ (ឧ. 3.5)៖", reply_markup=cancel_inline())
    data = await state.get_data()
    item_id = data["target_pkg_id"]
    execute_db('UPDATE items SET reseller_price=? WHERE id=?', (val, item_id))
    await state.clear()
    await msg.answer(f"✅ បានដាក់តម្លៃ Reseller: <b>${val:.2f}</b> ជោគជ័យ!", reply_markup=admin_back_inline("adm_set_reseller_prices"))

@dp.callback_query(F.data.startswith("edit_pkg_vip_"))
async def adm_edit_pkg_vip_prompt(call: CallbackQuery, state: FSMContext):
    try: await call.answer()
    except Exception: pass
    item_id = int(call.data.replace("edit_pkg_vip_", ""))
    await state.update_data(target_pkg_id=item_id)
    await state.set_state(AdminResellerPkgPrice.vip_price)
    await call.message.edit_text("👑 <b>សូមបញ្ចូលតម្លៃ Reseller VIP ថ្មី (USD)៖</b>", reply_markup=cancel_inline())

@dp.message(AdminResellerPkgPrice.vip_price)
async def adm_edit_pkg_vip_save(msg: Message, state: FSMContext):
    try:
        val = float((msg.text or "").strip())
    except Exception:
        return await msg.answer("❌ សូមវាយបញ្ចូលជាលេខត្រឹមត្រូវ (ឧ. 2.5)៖", reply_markup=cancel_inline())
    data = await state.get_data()
    item_id = data["target_pkg_id"]
    execute_db('UPDATE items SET reseller_vip_price=? WHERE id=?', (val, item_id))
    await state.clear()
    await msg.answer(f"✅ បានដាក់តម្លៃ Reseller VIP: <b>${val:.2f}</b> ជោគជ័យ!", reply_markup=admin_back_inline("adm_set_reseller_prices"))

# --- ប្ដូរ API (CHANGE RESELLER WEBSITE API) ---
@dp.callback_query(F.data == "adm_change_api")
async def adm_change_api_menu(call: CallbackQuery):
    try: await call.answer()
    except Exception: pass
    api_url = get_setting('reseller_api_url', 'https://reseller.panelkey.shop/api/v1/reseller') or ''
    api_tok = get_setting('reseller_api_token', '') or ''
    tok_disp = f"{api_tok[:6]}••••••••{api_tok[-4:]}" if len(api_tok) > 10 else (api_tok or "មិនទាន់កំណត់")
    bal_str = "កំពុងពិនិត្យ..."
    try:
        bal_data = await ResellerAPIAsync().balance()
        if isinstance(bal_data, dict):
            bal_val = bal_data.get("balance", bal_data.get("amount", bal_data))
            bal_str = f"${bal_val}"
        else:
            bal_str = str(bal_data)
    except Exception as e:
        bal_str = f"⚠️ Error ({str(e)[:35]})"

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="🔑 ប្ដូរ API Token", callback_data="adm_edit_res_api_token", style="primary", icon_custom_emoji_id="5447420365703773550")],
        [IBtn(text="🌐 ប្ដូរ API Base URL", callback_data="adm_edit_res_api_url", style="primary", icon_custom_emoji_id="5447420365703773550")],
        [IBtn(text="🔄 តេស្តការភ្ជាប់ API", callback_data="adm_change_api", style="success")],
        [IBtn(text="Back", callback_data="adm_manage_products", style="danger", icon_custom_emoji_id="6035130900075777681")]
    ])
    await call.message.edit_text(
        f"<tg-emoji emoji-id=\\"5447420365703773550\\">🔌</tg-emoji> <b>កំណត់ និងប្ដូរ API វេបសាយ</b>\\n"
        f"━━━━━━━━━━━━━━━━━━━━━\\n"
        f"🌐 <b>Base URL:</b> <code>{escape_html(api_url)}</code>\\n"
        f"🔑 <b>API Token:</b> <code>{tok_disp}</code>\\n"
        f"💰 <b>Balance API:</b> <b>{escape_html(bal_str)}</b>\\n"
        f"━━━━━━━━━━━━━━━━━━━━━\\n"
        f"👉 សូមជ្រើសរើសបូតុងខាងក្រោមដើម្បីប្ដូរ API វេបសាយ៖",
        reply_markup=kb
    )

@dp.callback_query(F.data == "adm_edit_res_api_token")
async def adm_edit_res_api_token_prompt(call: CallbackQuery, state: FSMContext):
    try: await call.answer()
    except Exception: pass
    await state.set_state(AdminChangeApi.api_token)
    await call.message.edit_text("🔑 <b>សូមបញ្ចូល API Token ថ្មីរបស់វេបសាយ៖</b>", reply_markup=cancel_inline())

@dp.message(AdminChangeApi.api_token)
async def adm_edit_res_api_token_save(msg: Message, state: FSMContext):
    tok = (msg.text or "").strip()
    if not tok:
        return await msg.answer("❌ សូមបញ្ចូល Token ត្រឹមត្រូវ!", reply_markup=cancel_inline())
    execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('reseller_api_token', tok))
    await state.clear()
    await msg.answer("✅ <b>បានប្ដូរ API Token ជោគជ័យ!</b>", reply_markup=admin_back_inline("adm_change_api"))

@dp.callback_query(F.data == "adm_edit_res_api_url")
async def adm_edit_res_api_url_prompt(call: CallbackQuery, state: FSMContext):
    try: await call.answer()
    except Exception: pass
    await state.set_state(AdminChangeApi.api_url)
    await call.message.edit_text("🌐 <b>សូមបញ្ចូល API Base URL ថ្មី (ឧ. https://reseller.panelkey.shop/api/v1/reseller)៖</b>", reply_markup=cancel_inline())

@dp.message(AdminChangeApi.api_url)
async def adm_edit_res_api_url_save(msg: Message, state: FSMContext):
    url = (msg.text or "").strip().rstrip('/')
    if not url.startswith("http"):
        return await msg.answer("❌ URL ត្រូវចាប់ផ្ដើមដោយ http:// ឬ https://", reply_markup=cancel_inline())
    execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('reseller_api_url', url))
    await state.clear()
    await msg.answer(f"✅ <b>បានប្ដូរ API Base URL ទៅជា:</b> <code>{escape_html(url)}</code>", reply_markup=admin_back_inline("adm_change_api"))

# --- RENAME CATEGORY HANDLERS ---
@dp.callback_query(F.data == "adm_rename_cat")
async def adm_rename_cat_menu(call: CallbackQuery):
    cats = execute_db('SELECT id, name FROM categories', fetchall=True)
    if not cats: return await call.answer("❌ មិនទាន់មាន Category ទេ!", show_alert=True)
    kb = [[IBtn(text=f"✏️ {c[1]}", callback_data=f"rencat_{c[0]}", style="primary")] for c in cats]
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
    await call.message.edit_text(f"✅ បានកែឈ្មោះផលលិតផលជា៖ <b>{new_name}</b> ជោគជ័យ!", reply_markup=admin_back_inline("adm_mgr_api_game"))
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
    await msg.answer(f"✅ បានកែឈ្មោះផលលិតផលជា៖ <b>{new_name}</b> និងកំណត់ Emoji ជោគជ័យ!", reply_markup=admin_back_inline("adm_mgr_api_game"))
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
    kb = [[IBtn(text=f"✏️ {i[1]}", callback_data=f"renitempick_{i[0]}", style="primary")] for i in items]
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
    await call.message.edit_text(f"✅ បានកែឈ្មោះទំនិញជា៖ <b>{new_name}</b> ជោគជ័យ!", reply_markup=admin_back_inline("adm_mgr_api_game"))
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
    await msg.answer(f"✅ បានកែឈ្មោះទំនិញជា៖ <b>{new_name}</b> និងកំណត់ Emoji ជោគជ័យ!", reply_markup=admin_back_inline("adm_mgr_api_game"))
    await state.clear()

# --- INFINITE STOCK HANDLERS ---
@dp.callback_query(F.data.startswith("addinf_"))
async def add_inf_prompt(call: CallbackQuery, state: FSMContext):
    item_id = int(call.data.split("_")[1])
    item = execute_db('SELECT name FROM items WHERE id=?', (item_id,), fetch=True)
    item_name = item[0] if item else ""
    await state.update_data(item_id=item_id)
    await call.message.edit_text(f"♾ <b>សូមផ្ញើទិន្នន័យ (Key / File / Link / រូបភាព / វីដេអូ ឬអត្ថបទ) សម្រាប់ស្តុកមិនចេះអស់ [{item_name}]៖</b>\\n\\n(ពេលភ្ញៀវទិញ ប្រព័ន្ធនឹងទម្លាក់ទិន្នន័យនេះជានិច្ច គ្មានថ្ងៃអស់ស្តុកឡើយ)៖", reply_markup=cancel_inline())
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
    await msg.answer("✅ <b>បានកំណត់ស្តុកមិនចេះអស់ (Infinite Stock) ជោគជ័យ!</b>\\nឥឡូវនេះភ្ញៀវទិញទំនិញនេះយ៉ាងណាក៏មិនអស់ស្តុកដែរ។", reply_markup=admin_back_inline("adm_manage_stock"))
    await state.clear()
    
    # Broadcast new stock alert to users
    item_info = execute_db('SELECT items.name, categories.name FROM items JOIN categories ON items.cat_id = categories.id WHERE items.id=?', (item_id,), fetch=True)
    item_name = item_info[0] if item_info else "ទំនិញ"
    cat_name = item_info[1] if item_info else "ផលិតផល"
    alert = f"""<tg-emoji emoji-id="6269366244462301331">📦</tg-emoji> <b>ស្តុកថ្មីបានមកដល់ហើយ!</b>
━━━━━━━━━━━━━━━━━━━━━
- ទំនិញ៖ <b>{cat_name}</b>
- កញ្ចប់៖ <b>{item_name}</b>
- ចំនួនបន្ថែមថ្មី៖ <b>∞ មិនចេះអស់</b>
━━━━━━━━━━━━━━━━━━━━━
<tg-emoji emoji-id="5904704361182798355">⚡</tg-emoji> <b>រួចរាល់សម្រាប់ទិញឥឡូវនេះ!</b>
👉 ចុចប៊ូតុង <tg-emoji emoji-id="5445146945024720188">🛒</tg-emoji> ខាងក្រោមដើម្បីទិញ ៖"""
    kb = InlineKeyboardMarkup(inline_keyboard=[[IBtn(text="Buy Now / ទិញឥឡូវនេះ", callback_data="buy_now_direct", style="primary", icon_custom_emoji_id="5445146945024720188")]])
    users = execute_db('SELECT id FROM users', fetchall=True)
    for u in users:
        try: await bot.send_message(u[0], alert, reply_markup=kb)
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
    kb = [[IBtn(text=f"🗑 {c[1]}", callback_data=f"docdelcat_{c[0]}", style="danger")] for c in cats]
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
    kb = [[IBtn(text=f"🗑 {i[2]} - {i[1]}", callback_data=f"docdelitem_{i[0]}", style="danger", icon_custom_emoji_id="5258215635996908355")] for i in items]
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
    await msg.answer("✅ ដាក់ជោគជ័យ!", reply_markup=admin_back_inline("adm_mgr_api_game"))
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
    await call.message.edit_text(f"📝 <b>សូមផ្ញើអត្ថបទសម្រាប់ផលិតផល: {cat_name}</b>\\n\\n(អាចប្រើ Emoji Premium, ពណ៌, បន្ទាត់ និងការតុបតែងអក្សរបានគ្រប់បែបយ៉ាង)៖", reply_markup=cancel_inline())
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
    await msg.answer("✅ <b>បានដាក់អត្ថបទលើផលិតផលជោគជ័យ!</b>\\nអត្ថបទនឹងបង្ហាញលើផលិតផលភ្លាមៗដូចក្នុងគំរូ។", reply_markup=admin_back_inline("adm_mgr_api_game"))
    await state.clear()

@dp.callback_query(F.data == "adm_del_cat_desc")
async def adm_del_cat_desc_start(call: CallbackQuery):
    cats = execute_db('SELECT id, name FROM categories WHERE description IS NOT NULL AND description != ""', fetchall=True)
    if not cats:
        return await call.answer("ℹ️ មិនទាន់មានផលិតផលណាមានអត្ថបទនៅឡើយទេ!", show_alert=True)
    kb = [[IBtn(text=f"🗑 {c[1]}", callback_data=f"deldoccatdesc_{c[0]}", style="danger")] for c in cats]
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
    items = execute_db('SELECT items.id, items.name, categories.name, items.icon FROM items JOIN categories ON items.cat_id = categories.id ORDER BY categories.id, items.id', fetchall=True)
    kb = [[IBtn(text=f"{i[2]} - {i[1]}", callback_data=f"setpostmd_{i[0]}", style="primary", icon_custom_emoji_id=i[3])] for i in items]
    kb.append([IBtn(text="Back", callback_data="adm_manage_products", style="danger", icon_custom_emoji_id="6035130900075777681")])
    await call.message.edit_text("ជ្រើសរើសទំនិញ ដើម្បីដាក់ Media ក្រោយពេលទិញរួច:", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))
    await call.answer()

@dp.callback_query(F.data.startswith("setpostmd_"))
async def set_post_media2(call: CallbackQuery, state: FSMContext):
    await state.update_data(item_id=int(call.data.split("_")[1]))
    await call.message.edit_text("ផ្ញើ វីដេអូ/រូបភាព/File/Text/សំឡេង មកទីនេះ (អាចដាក់វីដេអូ/រូបភាព/File ភ្ជាប់ជាមួយអត្ថបទ ឬ លីង ក្នុងសារតែមួយក៏បាន ឬបន្ថែមច្រើនដងក៏បាន):", reply_markup=cancel_inline())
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
    await msg.answer("✅ ដាក់ជោគជ័យ! (រក្សាទុកទាំង Media និង អត្ថបទ/Link រួចរាល់)", reply_markup=admin_back_inline("adm_mgr_api_game"))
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
    await call.message.edit_text("📥 សូមផ្ញើ ស្តុកមកទីនេះ (ជា files / វីដេអូ / រូបភាព / លីង / អត្ថបទ):\\n*បើអត្ថបទ វាយមួយជួរចុះបន្ទាត់មួយ វាចូល ២ keys*", reply_markup=cancel_inline())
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
        lines = [L.strip() for L in msg.text.split('\\n') if L.strip()]
        for k in lines: execute_db('INSERT INTO stock (item_id, key_data, type) VALUES (?, ?, ?)', (item_id, k, 'text'))
        added = len(lines)
    else: return await msg.answer("❌ មិនគាំទ្រទម្រង់នេះទេ!", reply_markup=cancel_inline())
    
    await msg.answer(f"✅ បានបញ្ចូលចំនួន {added} ចូលស្តុកជោគជ័យ!")
    await state.clear()
    
    item_info = execute_db('SELECT items.name, categories.name FROM items JOIN categories ON items.cat_id = categories.id WHERE items.id=?', (item_id,), fetch=True)
    item_name = item_info[0] if item_info else "ទំនិញ"
    cat_name = item_info[1] if item_info else "ផលិតផល"
    
    alert = f"""<tg-emoji emoji-id="6269366244462301331">📦</tg-emoji> <b>ស្តុកថ្មីបានមកដល់ហើយ!</b>
━━━━━━━━━━━━━━━━━━━━━
- ទំនិញ៖ <b>{cat_name}</b>
- កញ្ចប់៖ <b>{item_name}</b>
- ចំនួនបន្ថែមថ្មី៖ <b>{added}</b>
━━━━━━━━━━━━━━━━━━━━━
<tg-emoji emoji-id="5904704361182798355">⚡</tg-emoji> <b>រួចរាល់សម្រាប់ទិញឥឡូវនេះ!</b>
👉 ចុចប៊ូតុង <tg-emoji emoji-id="5445146945024720188">🛒</tg-emoji> ខាងក្រោមដើម្បីទិញ ៖"""
    kb = InlineKeyboardMarkup(inline_keyboard=[[IBtn(text="Buy Now / ទិញឥឡូវនេះ", callback_data="buy_now_direct", style="primary", icon_custom_emoji_id="5445146945024720188")]])
    users = execute_db('SELECT id FROM users', fetchall=True)
    for u in users:
        try: await bot.send_message(u[0], alert, reply_markup=kb)
        except: pass

# --- BROADCAST ---
@dp.callback_query(F.data == "adm_broadcast")
async def adm_broadcast(call: CallbackQuery, state: FSMContext):
    try: await call.answer()
    except Exception: pass
    await state.update_data(broadcast_queue=[])
    await state.set_state(AdminBroadcast.msg)
    txt = (
        "📢 <b>Broadcast</b>\\n\\n"
        "សូមអ្នកវាយសារដែលចង់ធ្ញើទៅ Customer បស់អ្នកមក៖ video / photo / voice / gif / file \\n"
        "អតិបរមា 20 \\n\\n"
        "❌ចុច /cancel ដើម្បីបោះបង់\\n"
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

    res_text = f"""<tg-emoji emoji-id="6100288912620528566">📊</tg-emoji> បានធ្ញើចំនួន <b>{success+fail}</b> នាក់ \\n- <tg-emoji emoji-id="6102563003314479651">✅</tg-emoji> ជោគជ័យចំនួន <b>{success}</b> នាក់ \\n- <tg-emoji emoji-id="6102914615107133393">❌</tg-emoji> បរាជ័យ <b>{fail}</b> នាក់"""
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
        [IBtn(text="Abb Reseller", callback_data="add_reseller", style="success"), IBtn(text="Del Reseller", callback_data="del_reseller", style="danger")],
        [IBtn(text="Add Reseller VIP", callback_data="add_reseller_vip", style="success", icon_custom_emoji_id="6314076231243404806"),
         IBtn(text="Del Reseller VIP", callback_data="del_reseller_vip", style="danger", icon_custom_emoji_id="5301240299085906131")],
        [IBtn(text="តម្លៃ ទូទៅ", callback_data="adm_set_price_normal", style="primary"), IBtn(text="តម្លៃ Reseller", callback_data="adm_set_price_reseller", style="primary")],
        [IBtn(text="តម្លៃ Reseller VIP", callback_data="adm_set_price_vip", style="primary", icon_custom_emoji_id="6154233835002271015")],
        [IBtn(text="📋 បញ្ជី Reseller + VIP", callback_data="adm_list_resellers", style="primary", icon_custom_emoji_id="6154222749691679144")],
        [IBtn(text="Abmin ID", callback_data="adm_manage_perms", style="primary")],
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
        [IBtn(text="🗑 Clear ទិន្នន័យ Reseller VIP", callback_data="clear_reseller_vip", style="danger", icon_custom_emoji_id="6176808917549453468")],
        [IBtn(text="🗑 Clear ទិន្នន័យ Reseller ធម្មតា", callback_data="clear_reseller_normal", style="danger", icon_custom_emoji_id="6176808917549453468")],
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
        await msg.answer("✅ <b>បានបន្ថែម Reseller VIP ជោគជ័យ!</b>\\nឥឡូវនេះ User នេះនឹងមើលឃើញ និងទិញក្នុងតម្លៃ Reseller VIP។", reply_markup=admin_back_inline("adm_reseller"))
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
        await msg.answer("✅ <b>បានដកពី Reseller VIP ជោគជ័យ!</b>\\nUser នេះនឹងត្រឡប់ទៅមើលឃើញតម្លៃទូទៅធម្មតាវិញ។", reply_markup=admin_back_inline("adm_reseller"))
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
        alert = f"""<tg-emoji emoji-id=\\"6269366244462301331\\">📦</tg-emoji> <b>ទំនិញបានបញ្ចុះតម្លៃហើយ{tag_str} !</b>
━━━━━━━━━━━━━━━━━━━━
- ផលលិតផល : <b>{cat_name}</b>
- កញ្ចប់ : <b>{old_item[0]}</b>
- តម្លៃចាស់ : <b>${old_price:.2f}</b>
- តម្លៃថ្មី : <b>${price:.2f}</b>
- ស្តុកនៅសល់ : <b>{stock_count}</b>
━━━━━━━━━━━━━━━━━━━━
<tg-emoji emoji-id=\\"5832229652805985405\\">🔥</tg-emoji> រួសរាន់ឡើងទាន់តម្លៃនៅធូថ្លៃ
<tg-emoji emoji-id=\\"6071226041454564573\\">👉</tg-emoji>សូមបងចុចបូតុង <tg-emoji emoji-id=\\"5312361253610475399\\">🛒</tg-emoji> <b>BUY NOW</b> ដើម្បីទិញ <tg-emoji emoji-id=\\"5231102735817918643\\">✨</tg-emoji>"""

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
    text = "👑 <b>បញ្ជី ADMIN IDs បច្ចុប្បន្ន ៖</b>\\n"
    for i, a in enumerate(admins, 1): text += f"{i}. <code>{a[0]}</code> | {a[1] or 'Unknown'}\\n"
    text += "\\n👉 <i>លោកអ្នកអាចបន្ថែម ID ថ្មី ឬលុប ID ចាស់បាន៖</i>"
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

# --- SET CHANNEL ---
@dp.callback_query(F.data == "adm_channel")
async def adm_channel(call: CallbackQuery, state: FSMContext):
    try: await call.answer()
    except Exception: pass
    await call.message.edit_text("🔔 សូមវាយបញ្ចូល Channel/Group ID របស់អ្នក:", reply_markup=cancel_inline())
    await state.set_state(AdminChannel.channel_id)
    await call.answer()

@dp.message(AdminChannel.channel_id)
async def save_channel(msg: Message, state: FSMContext):
    execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ('channel_id', msg.text))
    await msg.answer("✅ កំណត់ជោគជ័យ!")
    await state.clear()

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
# [ MAIN LOOP ]
# ====================================================================================================



# ====================================================================================================
# [ 🎛 ប៊ូតុង ORGANIZER & CUSTOMIZER ENGINE ]
# ====================================================================================================

def move_org_btn(rows, key, action):
    r_idx, c_idx = -1, -1
    for r, row in enumerate(rows):
        if key in row:
            r_idx, c_idx = r, row.index(key)
            break
    if r_idx == -1: return rows

    if action == 'up':
        if r_idx > 0:
            if len(rows[r_idx]) == 1 and len(rows[r_idx - 1]) == 1:
                rows[r_idx], rows[r_idx - 1] = rows[r_idx - 1], rows[r_idx]
            else:
                rows[r_idx].pop(c_idx)
                rows[r_idx - 1].append(key)
                if not rows[r_idx]: rows.pop(r_idx)
    elif action == 'down':
        if r_idx < len(rows) - 1:
            if len(rows[r_idx]) == 1 and len(rows[r_idx + 1]) == 1:
                rows[r_idx], rows[r_idx + 1] = rows[r_idx + 1], rows[r_idx]
            else:
                rows[r_idx].pop(c_idx)
                rows[r_idx + 1].insert(0, key)
                if not rows[r_idx]: rows.pop(r_idx)
    elif action == 'left':
        if c_idx > 0:
            rows[r_idx][c_idx], rows[r_idx][c_idx - 1] = rows[r_idx][c_idx - 1], rows[r_idx][c_idx]
        elif r_idx > 0:
            rows[r_idx].pop(c_idx)
            rows[r_idx - 1].append(key)
            if not rows[r_idx]: rows.pop(r_idx)
    elif action == 'right':
        if c_idx < len(rows[r_idx]) - 1:
            rows[r_idx][c_idx], rows[r_idx][c_idx + 1] = rows[r_idx][c_idx + 1], rows[r_idx][c_idx]
        elif len(rows[r_idx]) > 1:
            rows[r_idx].pop(c_idx)
            rows.insert(r_idx + 1, [key])
    return rows

def get_org_group_info(group_key):
    if group_key == "admin":
        items_dict = {
            "manage_products": {"name": "គ្រុបគ្រងផលលិតផល", "default_style": "primary"},
            "stock_hub": {"name": "គ្រុបគ្រង (add stock / views Stock )", "default_style": "success"},
            "broadcast": {"name": "Broadcast", "default_style": "primary"},
            "reseller": {"name": "គ្រប់គ្រង់ Reseller", "default_style": "primary"},
            "settings": {"name": "Setting", "default_style": "primary"},
            "content_setting": {"name": "Bot Content", "default_style": "primary"},
            "channel": {"name": "កំណត់ Channel", "default_style": "primary"},
            "start_media": {"name": "ដាក់មេឌៀ /start", "default_style": "primary"},
            "del_start_media": {"name": "ដកមេឌៀ /start", "default_style": "danger"},
            "setup_emoji": {"name": "Setup Emoji", "default_style": "primary"}
        }
        title = "រៀបបូតុង Admin ទាំងអស់"
        back_cb = "adm_btn_organizer"
    elif group_key == "cats":
        cats = execute_db('SELECT id, name FROM categories', fetchall=True)
        items_dict = {str(c[0]): {"name": c[1], "default_style": "primary"} for c in cats}
        title = "រៀបបូតុង ផលលិតផល"
        back_cb = "adm_btn_organizer"
    elif group_key.startswith("items_"):
        cat_id = int(group_key.split("_")[1])
        cat = execute_db('SELECT name FROM categories WHERE id=?', (cat_id,), fetch=True)
        c_title = cat[0] if cat else ""
        items = execute_db('SELECT id, name FROM items WHERE cat_id=?', (cat_id,), fetchall=True)
        items_dict = {str(i[0]): {"name": i[1], "default_style": "primary"} for i in items}
        title = f"រៀបបូតុង ទំនិញ ({c_title})"
        back_cb = "org_group_items"
    elif group_key == "start_menu":
        items_dict = {
            "buynow": {"name": "Buy Now / ទិញឥឡូវនេះ", "default_style": "success"},
            "topup": {"name": "Top Up / បព្ចូាលទឹកប្រាក់", "default_style": "primary"},
            "myorders": {"name": "My Orders / ការបព្ជាទិញរបស់ខ្ញុំ", "default_style": "primary"},
            "balance": {"name": "Balance / តុល្យភាព", "default_style": "primary"},
            "contact": {"name": "Contact Admin / ទាក់ទងអ្នកគ្រប់គ្រង", "default_style": "success"},
        }
        title = "រៀបបូតុង ម៉ឺនុយ /start"
        back_cb = "adm_btn_organizer"
    elif group_key == "pay":
        items_dict = {
            "cqty": {"name": "បញ្ចូលចំនួនខ្លួនឯង", "default_style": "primary"},
            "paybal": {"name": "Pay Balance", "default_style": "success"},
            "abapay": {"name": "Pay With ABA", "default_style": "success"},
            "bakongpay": {"name": "Pay With Bakong", "default_style": "success"},
            "khqr": {"name": "KHQR", "default_style": "primary"},
            "back": {"name": "Back", "default_style": "danger"}
        }
        title = "រៀបបូតុង កន្លែងរើសវិធីបង់ប្រាក់"
        back_cb = "adm_btn_organizer"
    else:
        items_dict, title, back_cb = {}, "រៀបចំបូតុង", "adm_btn_organizer"
    return items_dict, title, back_cb

async def render_org_editor(call: CallbackQuery, group_key: str):
    items_dict, title, back_cb = get_org_group_info(group_key)
    if not items_dict:
        await call.answer("❌ មិនមានទិន្នន័យបូតុងនៅក្នុងផ្នែកនេះទេ!", show_alert=True)
        return

    raw_l = get_setting(f"org_layout_{group_key}")
    raw_s = get_setting(f"org_styles_{group_key}")
    
    if raw_l:
        try: layout = json.loads(raw_l)
        except: layout = [[k] for k in items_dict.keys()]
    else:
        layout = [[k] for k in items_dict.keys()]

    if raw_s:
        try: styles = json.loads(raw_s)
        except: styles = {k: items_dict[k]["default_style"] for k in items_dict}
    else:
        styles = {k: items_dict[k]["default_style"] for k in items_dict}

    # Ensure all current keys are included in layout
    existing = set(k for row in layout for k in row)
    for k in items_dict:
        if k not in existing:
            layout.append([k])
        if k not in styles:
            styles[k] = items_dict[k]["default_style"]

    # Build Preview
    preview_rows = []
    for r_idx, row in enumerate(layout):
        row_tags = []
        for k in row:
            if k in items_dict:
                st = styles.get(k, "primary")
                dot = "🔵" if st == "primary" else ("🟢" if st == "success" else "🔴")
                row_tags.append(f"{dot} [{items_dict[k]['name'][:12]}]")
        if row_tags:
            preview_rows.append("  " + " | ".join(row_tags))
    preview_str = "\\n".join(preview_rows) if preview_rows else "<i>(គ្មានបូតុង)</i>"

    text = f"""<tg-emoji emoji-id="5335054400513649848">🎛</tg-emoji> <b>ផ្ទាំង{title}</b>
━━━━━━━━━━━━━━━━━━━━━
• <b>ខាងស្តាំ</b> : ចុចលើឈ្មោះបូតុងដើម្បីប្តូរពណ៌ (Primary 🔵 | Success 🟢 | Danger 🔴)
• <b>⬆️ ⬇️</b> : រំកិលបូតុងឡើងលើ / ចុះក្រោម
• <b>⬅️ ➡️</b> : រំកិលបូតុងទៅកៀន / ផ្តេកទទឹង / ចុះជួរ
• <b>រៀបបូតុងបញ្ឈរទាំងអស់</b> : រៀបជាជួរឈរ ១ ជួរ ១ បូតុង
━━━━━━━━━━━━━━━━━━━━━
👀 <b>ទម្រង់បច្ចុប្បន្ន (Layout Preview):</b>
<blockquote>{preview_str}</blockquote>"""

    kb_rows = []
    for row in layout:
        for k in row:
            if k not in items_dict: continue
            st = styles.get(k, "primary")
            b_label = items_dict[k]["name"][:10]
            kb_rows.append([
                IBtn(text="⬆️", callback_data=f"ob_mv_{group_key}_{k}_up", style="primary"),
                IBtn(text="⬇️", callback_data=f"ob_mv_{group_key}_{k}_down", style="primary"),
                IBtn(text="⬅️", callback_data=f"ob_mv_{group_key}_{k}_left", style="primary"),
                IBtn(text="➡️", callback_data=f"ob_mv_{group_key}_{k}_right", style="primary"),
                IBtn(text=b_label, callback_data=f"ob_st_{group_key}_{k}", style=st)
            ])

    kb_rows.append([IBtn(text="រៀបបូតុងបព្ឈទាំងអស់", callback_data=f"ob_vert_{group_key}", style="primary", icon_custom_emoji_id="5307739641166700726")])
    kb_rows.append([IBtn(text="Back", callback_data=back_cb, style="danger", icon_custom_emoji_id="6035130900075777681")])

    await call.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=kb_rows))
    await call.answer()

@dp.callback_query(F.data == "adm_btn_organizer")
async def adm_btn_organizer_menu(call: CallbackQuery):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [IBtn(text="រៀបបូតុង Admin ទាំងអស់", callback_data="org_group_admin", style="primary", icon_custom_emoji_id="5895592588064328942")],
        [IBtn(text="រៀបបូតុង ម៉ឺនុយ /start", callback_data="org_group_start_menu", style="primary", icon_custom_emoji_id="5335054400513649848")],
        [IBtn(text="រៀបបូតុង ផលលិតផល", callback_data="org_group_cats", style="primary", icon_custom_emoji_id="5352896944496728039")],
        [IBtn(text="រៀបបូតុង ទំនិញ", callback_data="org_group_items", style="primary", icon_custom_emoji_id="5884479287171485878")],
        [IBtn(text="រៀបបូតុង កន្លែងរើសវិធីបង់ប្រាក់", callback_data="org_group_pay", style="primary", icon_custom_emoji_id="5472238215748397135")],
        [IBtn(text="Back", callback_data="adm_settings", style="danger", icon_custom_emoji_id="6035130900075777681")]
    ])
    text = """<tg-emoji emoji-id="5335054400513649848">🎛</tg-emoji> <b>ផ្ទាំងរៀបចំបូតុង និងពណ៌ (Button Organizer)</b>
━━━━━━━━━━━━━━━━━━━━━
សូមជ្រើសរើសផ្នែកដែលអ្នកចង់រៀបចំបូតុង៖"""
    await call.message.edit_text(text, reply_markup=kb)
    await call.answer()

@dp.callback_query(F.data == "org_group_admin")
async def org_group_admin_handler(call: CallbackQuery):
    await render_org_editor(call, "admin")

@dp.callback_query(F.data == "org_group_start_menu")
async def org_group_start_menu_handler(call: CallbackQuery):
    await render_org_editor(call, "start_menu")

@dp.callback_query(F.data == "org_group_cats")
async def org_group_cats_handler(call: CallbackQuery):
    await render_org_editor(call, "cats")

@dp.callback_query(F.data == "org_group_items")
async def org_group_items_pick_cat(call: CallbackQuery):
    cats = execute_db('SELECT id, name FROM categories', fetchall=True)
    if not cats:
        return await call.answer("❌ មិនទាន់មានផលិតផល (Category) នៅឡើយទេ!", show_alert=True)
    kb = [[IBtn(text=c[1], callback_data=f"org_pickcat_items_{c[0]}", style="primary")] for c in cats]
    kb.append([IBtn(text="Back", callback_data="adm_btn_organizer", style="danger", icon_custom_emoji_id="6035130900075777681")])
    await call.message.edit_text("📂 <b>ជ្រើសរើស ផលិតផល ដើម្បីរៀបចំបូតុងទំនិញខាងក្នុង៖</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))
    await call.answer()

@dp.callback_query(F.data.startswith("org_pickcat_items_"))
async def org_pickcat_items_handler(call: CallbackQuery):
    cat_id = call.data.split("_")[3]
    await render_org_editor(call, f"items_{cat_id}")

@dp.callback_query(F.data == "org_group_pay")
async def org_group_pay_handler(call: CallbackQuery):
    await render_org_editor(call, "pay")

@dp.callback_query(F.data.startswith("ob_mv_"))
async def org_move_btn_handler(call: CallbackQuery):
    parts = call.data.split("_")
    # format: ob_mv_{group_key}_{k}_{action}
    # group_key can be admin, cats, pay, or items_{cat_id}
    action = parts[-1]
    if parts[2] == "items":
        group_key = f"items_{parts[3]}"
        key = parts[4]
    elif parts[2] == "start" and parts[3] == "menu":
        group_key = "start_menu"
        key = parts[4]
    else:
        group_key = parts[2]
        key = parts[3]

    items_dict, _, _ = get_org_group_info(group_key)
    raw_l = get_setting(f"org_layout_{group_key}")
    if raw_l:
        try: layout = json.loads(raw_l)
        except: layout = [[k] for k in items_dict.keys()]
    else:
        layout = [[k] for k in items_dict.keys()]

    layout = move_org_btn(layout, key, action)
    execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', (f"org_layout_{group_key}", json.dumps(layout, ensure_ascii=False)))
    await render_org_editor(call, group_key)

@dp.callback_query(F.data.startswith("ob_st_"))
async def org_style_btn_handler(call: CallbackQuery):
    parts = call.data.split("_")
    if parts[2] == "items":
        group_key = f"items_{parts[3]}"
        key = parts[4]
    elif parts[2] == "start" and parts[3] == "menu":
        group_key = "start_menu"
        key = parts[4]
    else:
        group_key = parts[2]
        key = parts[3]

    items_dict, _, _ = get_org_group_info(group_key)
    raw_s = get_setting(f"org_styles_{group_key}")
    if raw_s:
        try: styles = json.loads(raw_s)
        except: styles = {k: items_dict[k]["default_style"] for k in items_dict}
    else:
        styles = {k: items_dict[k]["default_style"] for k in items_dict}

    curr = styles.get(key, "primary")
    next_st = "success" if curr == "primary" else ("danger" if curr == "success" else "primary")
    styles[key] = next_st
    execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', (f"org_styles_{group_key}", json.dumps(styles, ensure_ascii=False)))
    await render_org_editor(call, group_key)

@dp.callback_query(F.data.startswith("ob_vert_"))
async def org_vert_btn_handler(call: CallbackQuery):
    group_key = call.data.replace("ob_vert_", "")
    items_dict, _, _ = get_org_group_info(group_key)
    raw_l = get_setting(f"org_layout_{group_key}")
    if raw_l:
        try: old_layout = json.loads(raw_l)
        except: old_layout = [[k] for k in items_dict.keys()]
    else:
        old_layout = [[k] for k in items_dict.keys()]

    # Make every button vertical (1 button per row)
    flat = [k for row in old_layout for k in row if k in items_dict]
    for k in items_dict:
        if k not in flat: flat.append(k)
    new_layout = [[k] for k in flat]
    execute_db('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', (f"org_layout_{group_key}", json.dumps(new_layout, ensure_ascii=False)))
    await call.answer("✅ បានរៀបបូតុងជាជួរឈរ (Vertical) ទាំងអស់!", show_alert=True)
    await render_org_editor(call, group_key)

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
''')[1:-1]


# ------------------------------------------------------------------------------
# 3) BOT ROBUX TEMPLATE (robux_bot_full_19.zip - multi-file project)
# ------------------------------------------------------------------------------
COAT_TEMPLATE_ROBUX_FILES = {
    "menu.py": ('''
import html, db, logging, ui
from style import SEP, card
from aiogram import Router, F
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import (Message, ReplyKeyboardMarkup, KeyboardButton,
                           InlineKeyboardMarkup, InlineKeyboardButton)
from config import ADMIN_CONTACT, ADMINS, ADMIN_GROUP_ID

router = Router()
log = logging.getLogger("menu")
DEFAULT_WELCOME = (f"👋 សូមស្វាគមន៍មកកាន់ {{bot}}!\\n{SEP}\\n"
                   "💎 លឿន • សុវត្ថិភាព • ងាយស្រួល\\n👇 សូមជ្រើសរើសម៉ឺនុយខាងក្រោម")
B = KeyboardButton


def contact():
    """Admin username ដែលកំណត់ក្នុង Admin Panel (បើគ្មាន ប្រើ .env)"""
    return db.get_setting("admin_contact") or ADMIN_CONTACT


def main_menu(uid):
    rows = [
        [B(text="👤 គណនី"), B(text="💰 បញ្ចូលលុយ")],
        [B(text="🛒 បញ្ជាទិញសេវា")],
        [B(text="📋 ប្រវត្តិការបញ្ជាទិញ"), B(text="🔎 តាមដានការបញ្ជាទិញ")],
        [B(text="💬 ជំនួយ"), B(text="💡 របៀបប្រើប្រាស់")],
    ]
    if uid in ADMINS:
        rows.append([B(text="🛠 Admin Panel")])
    return ReplyKeyboardMarkup(resize_keyboard=True, keyboard=rows)


_bot_name = None


async def bot_name(msg: Message):
    """ឈ្មោះ Bot ពិតពី Telegram (cache ក្នុង memory)"""
    global _bot_name
    if not _bot_name:
        try:
            _bot_name = (await msg.bot.get_me()).first_name
        except Exception as e:
            log.warning("get_me failed: %s", e)
            return "Bot យើង"
    return _bot_name


async def send_welcome(msg: Message, uid):
    """រូប (បើ Admin កំណត់) + អត្ថបទស្វាគមន៍ + Menu  ({bot} = ឈ្មោះ Bot)"""
    text = (db.get_setting("welcome_text") or DEFAULT_WELCOME).replace("{bot}", await bot_name(msg))
    kb = main_menu(uid)
    fid = db.get_setting("start_photo")
    if fid:
        try:
            return await msg.answer_photo(fid, caption=text, reply_markup=kb)
        except Exception as e:      # file_id ខូច/ប្តូរ Bot -> ផ្ញើអត្ថបទធម្មតា
            log.warning("start photo failed: %s", e)
    await msg.answer(text, reply_markup=kb)


@router.message(CommandStart())
async def start(m: Message, state: FSMContext):
    await state.clear()
    is_new = not await db.fetch("SELECT 1 FROM users WHERE id=?", (m.from_user.id,))
    await db.run("INSERT OR IGNORE INTO users(id) VALUES(?)", (m.from_user.id,))
    await send_welcome(m, m.from_user.id)
    if is_new:
        await notify_new_user(m)


async def notify_new_user(m: Message):
    """ជូនដំណឹងទៅ Group ពេលមានអ្នកចុះឈ្មោះចូលប្រើថ្មី"""
    gid = db.group_id()
    if not gid:
        return
    u = m.from_user
    name = html.escape(u.full_name or "—")
    rows = [f"🆔 ID : <code>{u.id}</code>",
            f"👤 ឈ្មោះ៖ <a href=\\"tg://user?id={u.id}\\">{name}</a>"]
    if u.username:
        rows.append(f"🔗 Username៖ @{html.escape(u.username)}")
    try:
        await m.bot.send_message(gid, card("🎉 មានអ្នកចុះឈ្មោះចូលប្រើថ្មី!", *rows), parse_mode="HTML")
    except Exception as e:
        log.warning("notify new user failed: %s", e)


@router.message(ui.btn("👤 គណនី"))
async def account(m: Message):
    rows = await db.fetch("SELECT balance_cents FROM users WHERE id=?", (m.from_user.id,))
    bal = (rows[0][0] if rows else 0) / 100
    await m.answer(card("👤 គណនីរបស់អ្នក",
                        f"🆔 ID៖ <code>{m.from_user.id}</code>",
                        f"💵 Balance៖ <b>${bal:.2f}</b>",
                        foot="💰 ចុច «បញ្ចូលលុយ» ដើម្បីបន្ថែម Balance"), parse_mode="HTML")


@router.message(ui.btn("💬 ជំនួយ"))
async def help_(m: Message):
    c = contact()
    kb = (InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(
        text="💬 ផ្ញើសារទៅ Admin", url=f"https://t.me/{c.lstrip('@')}")]])
        if c.lstrip("@").replace("_", "").isalnum() and c != "@your_admin" else None)
    await m.answer(card("💬 ជំនួយ", f"📞 ទាក់ទង Admin៖ {c}",
                        foot="⏰ យើងនឹងឆ្លើយតបឱ្យបានលឿនបំផុត"),
                   parse_mode="HTML", reply_markup=kb)


async def send_howto(m: Message):
    """Video បង្រៀន (បើ Admin បានដាក់) + ជំហាន ជា caption; បើគ្មាន/បរាជ័យ -> អត្ថបទ"""
    text = card("💡 របៀបប្រើប្រាស់",
                        "1️⃣ ជ្រើស Package Robux",
                        "2️⃣ ផ្ញើ Roblox Username (Bot ផ្ទៀងផ្ទាត់ឱ្យស្វ័យប្រវត្តិ)",
                        "3️⃣ បង់តាម ABA KHQR ឬប្រើលុយក្នុងគណនី",
                        "4️⃣ រង់ចាំ Admin ផ្ញើ Robux",
                        "5️⃣ មិនទទួលអាខោន Kids និង select",
                        foot="✅ ងាយៗ ត្រឹមតែ ៤ ជំហាន!")
    saved = db.get_setting("howto_video")
    if saved and ":" in saved:
        kind, fid = saved.split(":", 1)
        send = {"video": m.answer_video, "animation": m.answer_animation,
                "document": m.answer_document}.get(kind)
        if send:
            try:
                return await send(fid, caption=text, parse_mode="HTML")
            except Exception as e:           # file_id ខូច/ប្តូរ Bot -> ផ្ញើអត្ថបទធម្មតា
                log.warning("howto video failed: %s", e)
    await m.answer(text, parse_mode="HTML")


@router.message(ui.btn("💡 របៀបប្រើប្រាស់"))
async def howto(m: Message):
    await send_howto(m)

''')[1:-1],

    "main.py": ('''
import asyncio, logging, sys
from aiogram import Bot, Dispatcher
from aiogram import Router
from aiogram.filters import StateFilter
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram import BaseMiddleware
from aiogram.types import ErrorEvent, Message, CallbackQuery
import config
import db, ban, admin, menu, orders, tracking, deposit, ui


class PrivateOnly(BaseMiddleware):
    """Bot ដំណើរការតែក្នុង Private Chat — សារទិញ/បញ្ចូលលុយជោគជ័យ មិនលេចក្នុង Group ឡើយ
    (Group ទទួលតែសារ 🎉 អ្នកចុះឈ្មោះថ្មី ដែល Bot ផ្ញើដោយខ្លួនឯង)"""
    async def __call__(self, handler, event, data):
        chat = event.chat if isinstance(event, Message) else (event.message.chat if event.message else None)
        if chat is not None and chat.type != "private":
            if isinstance(event, CallbackQuery):
                await event.answer("⛔ សូមប្រើ Bot ក្នុង Private Chat", show_alert=True)
            return None
        return await handler(event, data)


fallback = Router()
log = logging.getLogger("main")


@fallback.message(StateFilter(None))
async def unhandled(m: Message):
    """សារដែលគ្មាន handler ណាចាប់ -> កុំស្ងាត់ + log ឱ្យឃើញមូលហេតុ"""
    t = m.text or ""
    log.warning("UNHANDLED message from %s: %r %s", m.from_user.id, t[:60],
                [hex(ord(c)) for c in t[:12]])
    msg = "👇 សូមប្រើប៊ូតុង Menu ខាងក្រោម"
    if m.from_user.id in config.ADMINS:      # បង្ហាញ Admin ឱ្យឃើញអ្វីដែល Bot ទទួលបាន
        msg += f"\\n\\n🛠 [debug] bot ទទួល: {t[:40]!r}"
    await m.answer(msg)


def _scrub(text):
    """លាក់ URL/Host ទូទាត់ មិនឱ្យ Admin/Owner ឃើញក្នុងសារ debug"""
    import re, khqr
    hosts = {re.sub(r"^https?://", "", u).split("/")[0]
             for u in (config.KHQR_BASE, khqr.base("aba"), khqr.base("bakong")) if u}
    for h in hosts:
        text = text.replace(h, "***")
    return re.sub(r"https?://\\S+", "***", text)


async def on_error(event: ErrorEvent):
    """handler គាំង -> log traceback + ប្រាប់ User (Admin ឃើញមូលហេតុ)"""
    log.error("handler error", exc_info=event.exception)
    upd, e = event.update, event.exception
    try:
        uid = (upd.message or upd.callback_query).from_user.id
        note = "⚠️ មានបញ្ហាបច្ចេកទេស សូមព្យាយាមម្តងទៀត"
        if uid in config.ADMINS:
            note += _scrub(f"\\n\\n🛠 [debug] {type(e).__name__}: {str(e)[:300]}")
        if upd.callback_query:
            await upd.callback_query.answer(note[:200], show_alert=True)
        elif upd.message:
            await upd.message.answer(note)
    except Exception:
        pass
    return True


async def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    if not config.BOT_TOKEN or not config.ADMINS:
        sys.exit("សូមបំពេញ .env: BOT_TOKEN, ADMIN_IDS")
    if not db.group_id():
        logging.warning("មិនទាន់កំណត់ Group/Channel — Admin ដាក់តាម Admin Panel → 📣 Group/Channel (ឬ ADMIN_GROUP_ID ក្នុង .env)")
    if not db.api_key():
        logging.warning("មិនទាន់មាន API Key (KHQRPay) - Owner ត្រូវកំណត់ក្នុង Admin Panel → 🔑 API Key ឬ KHQR_API_KEY ក្នុង .env")
    bot = Bot(config.BOT_TOKEN)
    bot.session.middleware(ui.PremiumEmojiMiddleware())
    dp = Dispatcher(storage=MemoryStorage())
    dp.message.outer_middleware(PrivateOnly())
    dp.callback_query.outer_middleware(PrivateOnly())
    dp.message.outer_middleware(ban.BanMiddleware())
    dp.callback_query.outer_middleware(ban.BanMiddleware())
    # menu មុន ដើម្បីឱ្យប៊ូតុង Menu ដើរជានិច្ច ទោះ Admin កំពុងនៅក្នុង FSM state ក៏ដោយ
    dp.include_routers(menu.router, admin.router, orders.router, tracking.router, deposit.router,
                       fallback)
    dp.errors.register(on_error)
    await deposit.resume_pending(bot)
    await orders.resume_direct(bot)
    try:
        await dp.start_polling(bot)
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())

''')[1:-1],

    "khqr.py": ('''
"""KHQRPay API (https://khqrpay.site) — Bakong + ABA PayWay

POST /api/v1/bakong/create , POST /api/v1/aba/create  -> id, qr, qr_image, md5, checkout_url
GET  /api/v1/payment?id=...                           -> status
Auth: Authorization: Bearer sk_...
"""
import asyncio, base64, io, logging, aiohttp, db
from config import KHQR_BASE, DEPOSIT_TTL, PAID_STATES

log = logging.getLogger("khqr")

METHODS = {                      # key -> (ឈ្មោះបង្ហាញ, path)
    "aba": ("ABA PayWay", "/api/v1/aba/create"),
    "bakong": ("Bakong KHQR", "/api/v1/bakong/create"),
}
LABEL = {k: v[0] for k, v in METHODS.items()}
KHQR_PAID = {s for s in PAID_STATES if s not in ("0", "00")}
FAILED = {"expired", "failed", "cancelled", "canceled"}

ERR_STATUS = {
    401: "API Key មិនត្រឹមត្រូវ សូមទាក់ទង Admin",
    403: "API Key មិនត្រឹមត្រូវ ឬគ្មានសិទ្ធិ សូមទាក់ទង Admin",
    429: "ស្នើសុំញឹកពេក សូមរង់ចាំបន្តិច",
}
ERR_CODE = {"invalid_amount": "ចំនួនទឹកប្រាក់មិនត្រឹមត្រូវ"}


def base(method=None):
    """URL Website របស់ API (កំណត់ដាច់ដោយឡែកតាម method ក្នុង Admin Panel) -> លំនាំដើម KHQR_BASE"""
    u = db.get_setting(f"khqr_url_{method}") if method else None
    return (u or KHQR_BASE).rstrip("/")


def has_key(method):
    return bool(db.api_key(method))


def enabled(method):
    """Owner អាចបិទ/បើកវិធីទូទាត់នីមួយៗ (លំនាំដើម = បើក)"""
    return db.get_setting(f"pay_{method}") != "0"


def enabled_methods():
    return [m for m in METHODS if enabled(m)]


async def _req(method, path, *, body=None, params=None, key=None, retry_5xx=False, pay=None):
    """pay = aba | bakong -> ជ្រើស Key + URL របស់វិធីនោះ"""
    headers = {"Authorization": f"Bearer {key or db.api_key(pay)}"}
    timeout = aiohttp.ClientTimeout(total=20)
    codes = (429, 500, 502, 503, 504) if retry_5xx else (429,)
    for delay in (1, 2, 4, None):
        try:
            async with aiohttp.ClientSession(headers=headers, timeout=timeout) as s:
                async with s.request(method, f"{base(pay)}{path}", json=body, params=params) as r:
                    data = await r.json(content_type=None)
                    if r.status in codes and delay:
                        await asyncio.sleep(delay)
                        continue
                    return r.status, data if isinstance(data, dict) else {}
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as e:
            log.warning("khqr %s %s error: %s", method, path, e)
            if delay:
                await asyncio.sleep(delay)
                continue
            return 0, {}
    return 0, {}


def payload(res):
    d = res.get("data") if isinstance(res.get("data"), dict) else res
    if isinstance(d.get("payment"), dict):
        d = d["payment"]
    return d


def _ok(st, res):
    return 200 <= st < 300 and res.get("ok") is not False and res.get("code") in (0, None)


def err_text(st, res):
    code = res.get("error") if isinstance(res.get("error"), str) else ""
    return ERR_CODE.get(code) or ERR_STATUS.get(st) or "មានបញ្ហា សូមព្យាយាមម្តងទៀត"


def _ttl(d):
    for k in ("expire_in_sec", "expires_in", "ttl"):
        try:
            v = int(float(d.get(k) or 0))
        except (TypeError, ValueError):
            continue
        if 30 <= v <= 86400:
            return v
    return DEPOSIT_TTL


async def create(method, amount):
    """amount = '5.00' (USD). return (info | None, st, res)
    info = {id, ttl, qr, deeplink, checkout_url, raw}"""
    st, res = await _req("POST", METHODS[method][1], body={"amount": float(amount), "currency": "USD"},
                         pay=method)
    if not _ok(st, res):
        return None, st, res
    d = payload(res)
    pid = d.get("id") or d.get("payment_id")
    if not pid:
        return None, st, res
    info = {"id": str(pid), "ttl": _ttl(d), "qr": d.get("qr") or d.get("qr_string"),
            "deeplink": d.get("deeplink") or d.get("deep_link"),
            "checkout_url": d.get("checkout_url") or d.get("pay_url"), "raw": d}
    log.info("%s create ok: keys=%s", method, list(d))
    return info, st, res


async def _method_of(pid):
    """tx នេះបង្កើតតាម method ណា (ដើម្បីប្រើ Key/URL ត្រូវ) — ស្វែងរកក្នុង DB"""
    for t in ("deposits", "pay_orders"):
        rows = await db.fetch(f"SELECT method FROM {t} WHERE tx_id=?", (pid,))
        if rows and rows[0][0] in METHODS:
            return rows[0][0]
    return "aba"


async def status(pid):
    """return (paid: bool, state: str, http)"""
    pay = await _method_of(pid)
    st, res = await _req("GET", "/api/v1/payment", params={"id": pid}, retry_5xx=True, pay=pay)
    if not _ok(st, res):
        return False, "", st
    d = payload(res)
    vals = [str(d.get(k, "")).strip().lower() for k in ("status", "state", "payment_status")]
    paid = any(v in KHQR_PAID for v in vals) or d.get("paid") is True
    return paid, next((v for v in vals if v), ""), st


async def check_key(key, method=None):
    """ផ្ទៀងផ្ទាត់ Key តាម GET /api/v1/payments. return HTTP status (0 = បណ្តាញមានបញ្ហា)"""
    st, _ = await _req("GET", "/api/v1/payments", key=key, pay=method)
    return st


def _render_qr(text):
    try:
        import qrcode
    except ImportError:
        return None
    buf = io.BytesIO()
    qrcode.make(text).save(buf, format="PNG")
    return buf.getvalue()


def _is_img(raw):
    return raw[:4] == b"\\x89PNG" or raw[:3] == b"\\xff\\xd8\\xff"


async def qr_image_bytes(info):
    """រូប QR: qr_image (data URL/base64/URL) -> បើគ្មាន គូរខ្លួនឯងពី qr string"""
    src = info["raw"].get("qr_image") or info["raw"].get("qr_image_url")
    if isinstance(src, str) and src:
        try:
            if src.startswith(("http://", "https://")):
                async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as s:
                    async with s.get(src) as r:
                        raw = await r.read() if r.status == 200 else b""
            else:
                raw = base64.b64decode(src.split(",", 1)[1] if src.startswith("data:") else src)
            if raw and _is_img(raw):
                return raw
        except Exception as e:
            log.warning("qr_image failed: %s", e)
    if info.get("qr"):
        return await asyncio.to_thread(_render_qr, info["qr"])
    return None

''')[1:-1],

    "requirements.txt": ('''
aiogram>=3.22
aiohttp>=3.9
python-dotenv>=1.0
qrcode[pil]>=7.4

''')[1:-1],

    "config.py": ('''
import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
API_KEY = os.getenv("KHQR_API_KEY", "")            # sk_... ទុកតែក្នុង .env ឬកំណត់តាម Admin Panel (Owner)
KHQR_BASE = os.getenv("KHQR_API_BASE", "https://khqrpay.site").rstrip("/")
ADMIN_GROUP_ID = int(os.getenv("ADMIN_GROUP_ID", "0") or 0)
OWNERS = frozenset(int(x) for x in os.getenv("ADMIN_IDS", "").replace(" ", "").split(",") if x)  # ពី .env — លុបមិនបាន
ADMINS = set(OWNERS)   # Owner + Admin ដែលបន្ថែមតាម Bot (កែក្នុងកន្លែងតែមួយ ដូច្នេះគ្រប់ module ឃើញភ្លាម)
ADMIN_CONTACT = os.getenv("ADMIN_CONTACT", "@your_admin")
DB_PATH = os.getenv("DB_PATH", "bot.db")
DEPOSIT_TTL = 180  # 3 នាទី (លំនាំដើម; ប្រើ expire_in_sec ពី API បើមាន)

# តម្លៃ status ដែលចាត់ទុកថា "បានបង់" - សូមផ្ទៀងផ្ទាត់ជាមួយ response ពិតរបស់ check_transaction
PAID_STATES = {"paid", "success", "successful", "completed", "complete", "approved",
               "settled", "captured", "done", "succeeded", "confirmed", "00", "0"}
GRACE_SEC = 900   # បន្តឆែកបន្ថែម 15 នាទីក្រោយ QR ផុតកំណត់ (ករណីបង់ជិតផុតម៉ោង)

''')[1:-1],

    "README.md": ('''
# Robux Topup Bot (Khmer) — aiogram 3 + SQLite

## Run
    pip install -r requirements.txt
    cp .env.example .env     # បំពេញតម្លៃ
    python main.py

## .env
- BOT_TOKEN (មិនដាក់ក្នុង Git)
- KHQR_API_KEY ជាជម្រើស (sk_...): Owner អាចកំណត់/ប្តូរតាម Admin Panel → API Key (រក្សាក្នុង DB, ឈ្នះ .env)
- ADMIN_IDS: user id របស់ Owner (បំបែកដោយ comma) — Owner លុបមិនបាន។ Owner អាចបន្ថែម/លុប Admin ផ្សេងតាម Admin Panel → 👮 Admin (រក្សាក្នុង DB)
- ADMIN_GROUP_ID: ជម្រើស — Group/Channel ទទួលដំណឹង។ Admin អាចដាក់តាមក្រោយក្នុង Admin Panel → 📣 Group/Channel (ឈ្នះ .env)

## Admin
ផ្ញើ /admin ឬចុចប៊ូតុង «🛠 Admin Panel» (សម្រាប់ Admin) — គ្រប់មុខងារជាប៊ូតុង: Package (បន្ថែម/កែតម្លៃ/កែ Emoji/លុប), Balance, Order រង់ចាំ, Stats, Deposit Log, Ban/Unban, Broadcast, API Key, Backup

## ត្រូវផ្ទៀងផ្ទាត់មុនដាក់ប្រើពិត
- config.PAID_STATES: តម្លៃ status ពិតរបស់ /check_transaction (មើល docs ឬ log response)
- Premium Emoji លើប៊ូតុង ប្រើ field icon_custom_emoji_id (ត្រូវ aiogram/Bot API ថ្មី)
- deposit.py សន្មតថា qr_image_url ជា URL រូបភាពអាចទាញបាន

## សុវត្ថិភាព
- /backup មាន API Key នៅក្នុង DB ចាត់ទុកជាឯកសារសម្ងាត់ កុំចែកចាយ
- ប្រើ /setkey ក្នុង Private Chat ប៉ុណ្ណោះ

## រូប /start
Admin Panel → 🖼 រូប Start: ដាក់/ប្តូរ/លុបរូប, កែអត្ថបទស្វាគមន៍, មើលជាមុន (រក្សាក្នុង DB)

## ការទូទាត់ពេលទិញ
- User ជ្រើស: 💵 ប្រើលុយក្នុងគណនី ឬ 💳 បង់ភ្លាមៗតាម ABA KHQR (QR តាមតម្លៃ Package, ផុត 10 នាទី)
- បង់ ABA រួច Order បង្កើតស្វ័យប្រវត្តិម្តងគត់ (table pay_orders); បើ Admin Reject លុយសងចូល Balance

## Premium Emoji លើប៊ូតុង + អត្ថបទទាំងអស់
Admin Panel → ✨ Premium Emoji: ជ្រើស emoji ធម្មតា (👤 💰 🛒 ...) ហើយផ្ញើ Premium Emoji/ID ជំនួស
- ui.py (Request Middleware) ជំនួសស្វ័យប្រវត្តិលើប៊ូតុង (Inline + Menu) និងអត្ថបទ/Caption ទាំងអស់
- បើ Telegram បដិសេធ (ឧ. ម្ចាស់ Bot គ្មាន Premium) Bot ផ្ញើម្តងទៀតដោយ emoji ធម្មតា
- ប៊ូតុង Menu: handler ទទួលទាំងអត្ថបទមាន/គ្មាន emoji (ui.btn)

## ដកប្រាក់ (Admin ដែល Owner តែងតាំង)
Admin Panel → 🏧 ដកប្រាក់ (ឃើញតែ Admin ដែលមិនមែន Owner)
- ត្រូវរក្សាទុក QR Code (ABA KHQR) ជាមុន — បើមិនទាន់មាន QR ស្នើដកមិនបានទេ
- ស្នើដក → Balance ត្រូវកាត់ទុកភ្លាម → Owner ទទួលសារ (មានរូប QR) ក្នុង Private Chat ហើយចុច «បានបង់ហើយ» ឬ «បដិសេធ» (បដិសេធ = សងលុយវិញ)
- សេវាដក 3% (`WD_FEE_PCT`) កាត់ពីចំនួនដក: Balance កាត់ពេញ, Admin ទទួល 97%, Owner ផ្ទេរតែចំនួនសុទ្ធ; បដិសេធ = សងពេញចំនួន
- ដកអប្បបរមា $1.00 (`MIN_WD_CENTS` ក្នុង admin.py)
- Owner ត្រូវធ្លាប់ /start Bot ទើបទទួលសារបាន

## សិទ្ធិ
- **Owner** (ADMIN_IDS ក្នុង .env): គ្រប់មុខងារ
- **Admin** (បន្ថែមតាម Bot): គ្រប់មុខងារ **លើកលែង** 💰 Balance, 🔑 API Key (ABA), 👮 គ្រប់គ្រង Admin (បន្ថែម/លុប) និង Bakong API (ទុកសម្រាប់ពេលក្រោយ) — ប៊ូតុងទាំងនេះលាក់ និងត្រូវបានរារាំងនៅ server ផងដែរ
- Backup របស់ Admin លុប API Key ចេញស្វ័យប្រវត្តិ
- បន្ថែមមុខងារ Owner-only ថ្មី (ឧ. Bakong): ប្រើ callback prefix `ad:bk` ហើយបន្ថែម FSM state ក្នុង `OWNER_ONLY_STATES`

## ការទូទាត់ — KHQRPay (https://khqrpay.site)
- ប្រើ API: `POST /api/v1/aba/create`, `POST /api/v1/bakong/create`, `GET /api/v1/payment?id=` (Header `Authorization: Bearer sk_...`) — កូដទាំងអស់នៅ `khqr.py`
- User ជ្រើស ABA KHQR ឬ Bakong KHQR ទាំងពេលបញ្ចូលលុយ និងពេលទិញ Robux
- Owner: Admin Panel → Setting Payment ABA Pay / Setting Payment Bakong ដើម្បីដាក់ API Key, URL និង បើ/បិទ (Admin ធម្មតាមិនឃើញ)
- បើ API មិនផ្ញើរូប QR (qr_image) Bot គូរ QR ខ្លួនឯងពី `qr` (ត្រូវការ `qrcode[pil]`)
- `/api/v1/aba/create` ប្រើ "static payment link" — ត្រូវកំណត់ link នោះនៅ Dashboard របស់ KHQRPay ជាមុន

## Setting Payment ABA / Bakong (API ដាច់ដោយឡែក)
Admin Panel → **Setting Payment ABA Pay** ឬ **Setting Payment Bakong** (Owner ប៉ុណ្ណោះ)
- បង្ហាញ API Key (បិទបាំង) + អត្ថបទទំនាក់ទំនង @MOV_SAMOUN (URL Website មិនបង្ហាញ Admin/Owner)
- 🔑 ប្តូរ API Key (ផ្ទៀងផ្ទាត់មុនរក្សាទុក) • 🔍 ពិនិត្យ API (ដំណើរការទូទាត់នៅប្រើ URL ដដែល: KHQR_API_BASE ក្នុង .env ឬលំនាំដើម)
- 👤 ប្តូរ Username ID Bakong (Bakong ប៉ុណ្ណោះ — រក្សាទុកក្នុង DB តែមិនទាន់ផ្ញើទៅ API)
- 🔕 បិទ / 🔔 បើក វិធីទូទាត់នោះ
- បើ ABA ឬ Bakong មិនទាន់មាន Key ផ្ទាល់ខ្លួន វាប្រើ KHQR_API_KEY ក្នុង .env (បើមាន) ជំនួស
- ការឆែក status ប្រើ Key/URL របស់ method ដែលបង្កើត QR នោះ (ស្វែងរកតាម column `method`)

## ជូនដំណឹង Order ថ្មី
រាល់ការទិញ (Balance / ABA / Bakong) Bot ផ្ញើសារ 🆕 Order តែទៅ **អ្នកលក់ Package នោះ** (Admin/Owner ដែលបានដាក់លក់) ជា DM មានប៊ូតុង ✅ Done / ❌ Reject
- តែអ្នកលក់នោះប៉ុណ្ណោះចុច Done/Reject បាន • Done = លុយចូល Balance អ្នកលក់ • Reject = សងអតិថិជន
- Package ចាស់ដែលគ្មានអ្នកលក់ → ជូនដំណឹងទៅ Owner
- អ្នកលក់ត្រូវធ្លាប់ /start Bot ទើបទទួល DM បាន

## Broadcast
Admin Panel → 📢 Broadcast: ផ្ញើបាន អក្សរ, រូបភាព, វីដេអូ, សម្លេង (Audio/Voice), ឯកសារ, GIF, Sticker (មាន Caption បាន)
- មើលជាមុនមុនផ្ញើ • ប្រើ copy_message (រក្សា Caption/ទម្រង់អក្សរ មិនបង្ហាញ Forwarded)
- ផ្ញើម្តងមួយសារ (មិនគាំទ្រ Album) • រាយការណ៍: ផ្ញើបាន / Block Bot / បរាជ័យ

## លុប QR ក្រោយទូទាត់
បង់រួច (បញ្ចូលលុយ ឬទិញ Robux) Bot លុបសារ QR ចេញភ្លាម ហើយផ្ញើសារ ✅ ជោគជ័យដាច់ដោយឡែក។ បើលុបមិនបាន (ឧ. សារចាស់ជាង 48 ម៉ោង) វាកែសារជា «បានបង់ប្រាក់រួចរាល់» និងដកប៊ូតុងជំនួស
- បើ Bot ត្រូវបាន restart ពេលកំពុងរង់ចាំបង់ ការឆែកបន្តដំណើរការ តែសារ QR ចាស់មិនត្រូវបានលុបទេ

## សារទៅ Group (ADMIN_GROUP_ID)
Group ទទួលតែ៖
- 🎉 អ្នកចុះឈ្មោះចូលប្រើថ្មី (ID, ឈ្មោះ, Username) — ផ្ញើម្តងគត់ពេល /start លើកដំបូង
Deposit មិនផ្ញើទៅ Group ទៀតទេ (User នៅតែទទួលសារជោគជ័យ)

## Group/Channel (ដាក់តាមក្រោយ)
Admin Panel → 📣 Group/Channel: ដាក់ ID / @username / Forward សារ → Bot ផ្ទៀងផ្ទាត់ និងផ្ញើសារតេស្ត មុនរក្សាទុក • 🧪 តេស្ត • 🗑 លុប
- មិនបាច់ដាក់ ADMIN_GROUP_ID ក្នុង .env មុនចាប់ផ្តើម Bot ទៀតទេ (មិនទាន់កំណត់ = មិនផ្ញើទៅ Group តែ DM Owner/Admin នៅដដែល)

## លុប Item (Package ដាក់លក់ខុស)
Admin Panel → 📦 Package → 🗑 លុប Item (ឬចូល Package នោះ → 🗑 លុប) → បញ្ជាក់ ✅ លុប
- Owner លុបបានទាំងអស់ • Admin លុបបានតែ Item ដែលខ្លួនដាក់លក់
- Order ដែលបានទិញរួចមិនប៉ះពាល់ (តម្លៃ និងអ្នកលក់ត្រូវបានកត់ទុកក្នុង Order)

## Private Chat ប៉ុណ្ណោះ
Bot ឆ្លើយតបតែក្នុង Private Chat ដូច្នេះសារ ការទិញ/បញ្ចូលលុយជោគជ័យ មិនលេចក្នុង Group ទេ។ Group ទទួលតែសារ 🎉 អ្នកចុះឈ្មោះថ្មី ដែល Bot ផ្ញើដោយខ្លួនឯង។

''')[1:-1],

    "deposit.py": ('''
import time, asyncio, html, logging, db, ui, khqr
from style import SEP, card
from aiogram import Router, F, Bot
from aiogram.exceptions import TelegramBadRequest, TelegramRetryAfter
from aiogram.types import (Message, CallbackQuery, InlineKeyboardMarkup,
                           InlineKeyboardButton, BufferedInputFile)
from config import DEPOSIT_TTL, ADMIN_GROUP_ID, GRACE_SEC

log = logging.getLogger("deposit")
router = Router()
AMOUNTS = [1, 5, 10, 20, 50, 100]
_active: set[str] = set()

check_key = khqr.check_key          # Admin Panel ប្រើផ្ទៀងផ្ទាត់ Key


def ttl_text(ttl):
    return f"{ttl // 60} នាទី" if ttl % 60 == 0 else f"{ttl} វិនាទី"


BAR_LEN = 10


def clock(sec):
    """វិនាទី -> mm:ss (ប្រើ ceil ដើម្បីកុំបង្ហាញ 00:00 មុនពេលផុតពិតប្រាកដ)"""
    m, s = divmod(max(0, int(sec + 0.999)), 60)
    return f"{m:02d}:{s:02d}"


class Timer:
    """កែ caption របស់សារ QR ឱ្យម៉ោងរាប់ថយក្រោយ (03:00 -> 00:00)

    build(line) -> caption ពេញលេញ ដែល line ជាអត្ថបទបន្ទាត់ ⏱
    """

    def __init__(self, sent, build, kb, total):
        self.sent, self.build, self.kb, self.total = sent, build, kb, max(1, total)
        self.last = None
        self.dead = False          # សារត្រូវបានលុប/កែមិនបាន -> ឈប់កែ
        self.mute_until = 0.0      # គ្រប់គ្រង flood limit

    async def _edit(self, line, kb):
        cap = self.build(line)
        if self.dead or cap == self.last or time.time() < self.mute_until:
            return
        try:
            if self.sent.photo:
                await self.sent.edit_caption(caption=cap, parse_mode="HTML", reply_markup=kb)
            else:
                await self.sent.edit_text(cap, parse_mode="HTML", reply_markup=kb)
            self.last = cap
        except TelegramRetryAfter as e:
            self.mute_until = time.time() + e.retry_after + 1
        except TelegramBadRequest as e:
            if "not modified" in str(e).lower():
                self.last = cap
            else:
                self.dead = True
                log.info("timer stopped: %s", e)
        except Exception as e:
            log.warning("timer edit failed: %s", e)

    def running_line(self, remaining):
        n = min(BAR_LEN, max(0, int(remaining / self.total * BAR_LEN + 0.999)))
        return (f"⏱ នៅសល់ <b>{clock(remaining)}</b>\\n"
                f"{'▰' * n}{'▱' * (BAR_LEN - n)}")

    async def tick(self, remaining):
        await self._edit(self.running_line(remaining), self.kb)

    async def finish(self, line):
        self.mute_until = 0.0          # សារចុងក្រោយត្រូវតែព្យាយាមកែ
        await self._edit(line, None)   # ដកប៊ូតុងចេញ

    async def delete(self, fallback_line=None):
        """បានបង់រួច -> លុបសារ QR ចោល (បើលុបមិនបាន កែជាអត្ថបទ fallback_line + ដកប៊ូតុង)"""
        if self.sent is None:
            return
        self.dead = True               # ឈប់កែសារនេះ
        try:
            await self.sent.delete()
        except Exception as e:
            log.info("cannot delete QR message: %s", e)
            if fallback_line:
                self.dead = False
                await self.finish(fallback_line)


def link_markup(info):
    """Telegram អនុញ្ញាតតែ http/https/tg:// លើប៊ូតុង URL -> deeplink ផ្សេង (abamobilebank://) ត្រូវរំលង"""
    rows = []
    for key, label in (("deeplink", "OPEN ABA Mobile"), ("checkout_url", "បង់ប្រាក់")):
        u = info.get(key)
        if isinstance(u, str) and u.lower().startswith(("https://", "http://", "tg://")):
            rows.append([InlineKeyboardButton(text=label, url=u)])
    return InlineKeyboardMarkup(inline_keyboard=rows) if rows else None


def pay_hint(kb):
    return ("✅ ស្កេន QR ឬចុចប៊ូតុងខាងក្រោម" if kb else
            "✅ ស្កេន QR ជាមួយ App ធនាគារ (រក្សាទុករូប រួចស្កេនពី Gallery ក៏បាន)")


async def send_qr(msg, img, caption, kb):
    """ផ្ញើ QR ឱ្យបានជានិច្ច: រូប+ប៊ូតុង -> រូបតែឯង -> អត្ថបទ+ប៊ូតុង -> អត្ថបទ"""
    attempts = ([("photo", kb), ("photo", None)] if img else []) + [("text", kb), ("text", None)]
    last = None
    for kind, markup in attempts:
        try:
            if kind == "photo":
                return await msg.answer_photo(BufferedInputFile(img, "qr.png"), caption=caption,
                                              parse_mode="HTML", reply_markup=markup)
            return await msg.answer(caption, parse_mode="HTML", reply_markup=markup)
        except Exception as e:
            last = e
            log.warning("send QR (%s, markup=%s) failed: %s", kind, bool(markup), e)
    raise last


@router.message(ui.btn("💰 បញ្ចូលលុយ"))
async def deposit_menu(m: Message):
    rows = [AMOUNTS[i:i + 3] for i in range(0, len(AMOUNTS), 3)]
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"${a}", callback_data=f"dep:{a}") for a in r] for r in rows])
    names = " / ".join(khqr.LABEL[x] for x in khqr.enabled_methods()) or "—"
    await m.answer(card("💰 បញ្ចូលលុយ", "👇 ជ្រើសចំនួនទឹកប្រាក់ដែលចង់បញ្ចូល",
                        foot=f"💳 បង់តាម {names} • Balance ចូលស្វ័យប្រវត្តិ"),
                   parse_mode="HTML", reply_markup=kb)


METHOD_BTN = {"aba": "💳 ABA KHQR", "bakong": "🏦 Bakong KHQR"}


@router.callback_query(F.data.regexp(r"^dep:\\d+$"))
async def deposit_pick(c: CallbackQuery, bot: Bot):
    """ជ្រើសចំនួនរួច -> ជ្រើសវិធីទូទាត់ (បើមានតែមួយ ទៅត្រង់ៗ)"""
    await c.answer()
    ms = khqr.enabled_methods()
    if not ms:
        return await c.message.answer("❌ ប្រព័ន្ធបញ្ចូលលុយបានបិទជាបណ្តោះអាសន្ន សូមទាក់ទង Admin")
    amt = int(c.data.split(":")[1])
    if len(ms) == 1:
        return await deposit_create(c, bot, ms[0], amt)
    await c.message.answer(card("💳 ជ្រើសវិធីទូទាត់", f"💵 ចំនួន៖ <b>${amt}</b>", foot="👇 សូមជ្រើសរើសខាងក្រោម"),
                           parse_mode="HTML", reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                               [InlineKeyboardButton(text=METHOD_BTN[x], callback_data=f"depm:{x}:{amt}") for x in ms]]))


@router.callback_query(F.data.regexp(r"^depm:(aba|bakong):\\d+$"))
async def deposit_method(c: CallbackQuery, bot: Bot):
    await c.answer()
    try:
        await c.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    _, method, amt = c.data.split(":")
    await deposit_create(c, bot, method, int(amt))


async def deposit_create(c: CallbackQuery, bot: Bot, method, amt):
    if not db.api_key(method):
        return await c.message.answer("❌ ប្រព័ន្ធបញ្ចូលលុយមិនទាន់រួចរាល់ សូមទាក់ទង Admin")
    if not khqr.enabled(method):
        return await c.message.answer("❌ វិធីទូទាត់នេះបានបិទជាបណ្តោះអាសន្ន")
    amount = f"{amt:.2f}"
    info, st, res = await khqr.create(method, amount)
    if not info:
        log.error("%s create failed: %s %s", method, st, str(res)[:500])
        return await c.message.answer("❌ " + khqr.err_text(st, res))

    tx_id, ttl = info["id"], info["ttl"]
    expires = time.time() + ttl
    await db.run("INSERT OR IGNORE INTO users(id) VALUES(?)", (c.from_user.id,))
    await db.run("INSERT OR IGNORE INTO deposits(tx_id,user_id,amount_cents,expires_at,method) "
                 "VALUES(?,?,?,?,?)", (tx_id, c.from_user.id, int(round(float(amount) * 100)), expires, method))

    kb = link_markup(info)
    def build(line):
        return (f"💳 <b>{khqr.LABEL[method]}</b> · បញ្ចូលលុយ\\n{SEP}\\n"
                f"💵 ចំនួន៖ <b>${amount}</b>\\n"
                f"🧾 Ref៖ <code>{html.escape(tx_id)}</code>\\n{SEP}\\n"
                f"{line}\\n{SEP}\\n"
                f"{pay_hint(kb)}\\n💰 Balance នឹងចូលស្វ័យប្រវត្តិ")
    timer = Timer(None, build, kb, ttl)
    caption = build(timer.running_line(ttl))
    timer.sent = await send_qr(c.message, await khqr.qr_image_bytes(info), caption, kb)
    timer.last = caption
    asyncio.create_task(poll(bot, c.from_user.id, tx_id, amount, expires, timer))


_last_seen: dict = {}


async def _is_paid(tx_id):
    paid, state, st = await khqr.status(tx_id)
    sig = (st, state)
    if _last_seen.get(tx_id) != sig:          # log តែពេល status ប្តូរ (មិន spam)
        _last_seen[tx_id] = sig
        log.info("payment %s -> http=%s status=%r paid=%s", tx_id, st, state, paid)
    return paid


async def after_credit(bot: Bot, uid, amount):
    try:
        await bot.send_message(uid, card("✅ បញ្ចូលលុយជោគជ័យ",
                                         f"💵 ចំនួន៖ <b>${amount}</b>",
                                         foot="🛒 អ្នកអាចទិញ Robux បានហើយ!"), parse_mode="HTML")
    except Exception as e:
        log.warning("notify user failed: %s", e)
    # Group ទទួលតែ Order ជោគជ័យ + អ្នកប្រើថ្មី (Deposit មិនផ្ញើទៅ Group ទៀតទេ)

PAID_LINE = "✅ <b>បានបង់ប្រាក់រួចរាល់</b>"
EXPIRED_LINE = "⌛ <b>QR ផុតកំណត់ហើយ</b>"


async def poll(bot: Bot, uid, tx_id, amount, expires, timer=None):
    if tx_id in _active:
        return
    _active.add(tx_id)
    try:
        while True:
            remaining = expires - time.time()
            if remaining <= 0:
                break
            if timer:
                await timer.tick(remaining)       # រាប់ថយក្រោយ
            await asyncio.sleep(min(4, remaining))
            try:
                paid = await _is_paid(tx_id)
            except Exception as e:
                log.warning("poll error: %s", e)
                continue
            if paid:
                if timer:
                    await timer.delete(PAID_LINE)
                if await db.credit_once(tx_id):
                    await after_credit(bot, uid, amount)
                return
        if await _is_paid(tx_id):          # ឆែកចុងក្រោយមុនប្រកាសផុតកំណត់
            if timer:
                await timer.delete(PAID_LINE)
            if await db.credit_once(tx_id):
                await after_credit(bot, uid, amount)
            return
        await db.run("UPDATE deposits SET status='expired' WHERE tx_id=? AND status='pending'", (tx_id,))
        if timer:
            await timer.finish(EXPIRED_LINE)
        end = time.time() + GRACE_SEC            # grace: អ្នកបង់ជិតផុតម៉ោង
        while time.time() < end:
            await asyncio.sleep(10)
            try:
                paid = await _is_paid(tx_id)
            except Exception:
                continue
            if paid:
                if timer:
                    await timer.delete()
                if await db.credit_once(tx_id):
                    await after_credit(bot, uid, amount)
                return
        await bot.send_message(uid, "⌛ QR ផុតកំណត់ហើយ សូមបង្កើតថ្មី")
    finally:
        _active.discard(tx_id)


async def resume_pending(bot: Bot):
    for tx, uid, cents, exp in await db.fetch(
            "SELECT tx_id,user_id,amount_cents,expires_at FROM deposits WHERE status='pending'"):
        asyncio.create_task(poll(bot, uid, tx, f"{cents / 100:.2f}", exp))

''')[1:-1],

    "admin.py": ('''
import os, re, time, html, asyncio, tempfile, db, premium_emoji, menu, ui
from aiogram import Router, F, Bot, BaseMiddleware
from aiogram.filters import Command, BaseFilter
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.exceptions import TelegramRetryAfter, TelegramForbiddenError
from aiogram.types import (Message, CallbackQuery, FSInputFile,
                           InlineKeyboardMarkup, InlineKeyboardButton as Btn)
import deposit
import khqr
from config import ADMINS, OWNERS, DEPOSIT_TTL


class IsAdmin(BaseFilter):
    async def __call__(self, event):
        return bool(event.from_user) and event.from_user.id in ADMINS


router = Router()
router.message.filter(IsAdmin())
router.callback_query.filter(IsAdmin())

# ---- សិទ្ធិ: Admin មានសិទ្ធិគ្រប់យ៉ាង លើកលែងមុខងារខាងក្រោម (Owner ប៉ុណ្ណោះ) ----
# callback prefix: Balance (ad:bal*), API Key ABA (ad:key*), គ្រប់គ្រង Admin (ad:adm*), Bakong API (ad:bk* — ទុកសម្រាប់ពេលក្រោយ)
OWNER_ONLY_PREFIX = ("ad:bal", "ad:key", "ad:bk", "ad:adm")
OWNER_ONLY_PANEL = {"ad:bal", "ad:key", "ad:bk", "ad:adm"}          # ប៊ូតុងលាក់ពី Admin ក្នុង Panel
OWNER_ONLY_STATES = {"Bal:data", "SetKey:key", "AdmOp:uid", "PayKey:key", "PayUrl:url", "PayBkUser:name"}   # state ទទួលតម្លៃរសើប
DENY = "⛔ សម្រាប់ Owner ប៉ុណ្ណោះ"


class OwnerOnly(BaseMiddleware):
    """បិទ Admin ធម្មតាមិនឱ្យប្រើមុខងារ Owner-only ទោះកំពុងប្រើសារចាស់ក៏ដោយ"""
    async def __call__(self, handler, event, data):
        uid = event.from_user.id if event.from_user else 0
        if uid not in OWNERS:
            if isinstance(event, CallbackQuery) and (event.data or "").startswith(OWNER_ONLY_PREFIX):
                return await event.answer(DENY, show_alert=True)
            if isinstance(event, Message) and data.get("raw_state") in OWNER_ONLY_STATES:
                st = data.get("state")
                if st:
                    await st.clear()
                return await event.answer(DENY)
        return await handler(event, data)


router.message.middleware(OwnerOnly())
router.callback_query.middleware(OwnerOnly())


class AddItem(StatesGroup):
    robux = State(); price = State(); emoji = State()
class EditPrice(StatesGroup):
    price = State()
class EditEmoji(StatesGroup):
    emoji = State()
class Bal(StatesGroup):
    data = State()
class Bc(StatesGroup):
    text = State(); confirm = State()
class SetKey(StatesGroup):
    key = State()
class BanOp(StatesGroup):
    uid = State()
class StartCfg(StatesGroup):
    photo = State(); text = State()
class EmojiMap(StatesGroup):
    value = State(); bulk = State()
class SetContact(StatesGroup):
    name = State()
class HowtoVid(StatesGroup):
    video = State()
class AdmOp(StatesGroup):
    uid = State()
class WdQr(StatesGroup):
    photo = State()
class WdAmt(StatesGroup):
    amount = State()
class GrpSet(StatesGroup):
    id = State()
class PayKey(StatesGroup):
    key = State()
class PayUrl(StatesGroup):
    url = State()
class PayBkUser(StatesGroup):
    name = State()


def ik(rows):
    return InlineKeyboardMarkup(inline_keyboard=rows)


def back(to="ad:home", text="⬅️ ត្រឡប់"):
    return [Btn(text=text, callback_data=to)]


def flow_kb(skip_label=None):
    rows = []
    if skip_label:
        rows.append([Btn(text=skip_label, callback_data="ai:skip")])
    rows.append([Btn(text="បោះបង់", callback_data="ai:cancel")])
    return ik(rows)


PANEL = ik([
    [Btn(text="📦 Package", callback_data="ad:pkg"), Btn(text="💰 Balance", callback_data="ad:bal")],
    [Btn(text="📋 Order រង់ចាំ", callback_data="ad:orders"), Btn(text="📊 Stats", callback_data="ad:stats")],
    [Btn(text="📢 Broadcast", callback_data="ad:bc")],
    [Btn(text="💳 Deposit", callback_data="ad:dep"), Btn(text="🚫 Ban", callback_data="ad:ban")],
    [Btn(text="🖼 រូប Start", callback_data="ad:start"), Btn(text="✨ Premium Emoji", callback_data="ad:em")],
    [Btn(text="💾 Backup", callback_data="ad:backup"), Btn(text="👤 Admin Username", callback_data="ad:ct")],
    [Btn(text="🎬 Video បង្រៀនទិញ", callback_data="ad:vid"), Btn(text="👮 Admin", callback_data="ad:adm")],
    [Btn(text="📣 Group/Channel", callback_data="ad:grp")],
    [Btn(text="💳 Setting Payment ABA Pay", callback_data="ad:bk:cfg:aba")],
    [Btn(text="🏦 Setting Payment Bakong", callback_data="ad:bk:cfg:bakong")],
])
PANEL_TEXT = "🛠 <b>Admin Panel</b>\\nជ្រើសមុខងារ៖"


def panel_for(uid):
    """Owner ឃើញគ្រប់ប៊ូតុង។ Admin ដែល Owner តែងតាំង: លាក់ Balance/API Key ហើយបន្ថែម 🏧 ដកប្រាក់"""
    if uid in OWNERS:
        return PANEL
    rows = [[b for b in r if not b.callback_data.startswith(tuple(OWNER_ONLY_PANEL))] for r in PANEL.inline_keyboard]
    rows = [r for r in rows if r]                      # លាក់ Balance / API Key ពី Admin
    return ik(rows + [[Btn(text="🏧 ដកប្រាក់", callback_data="ad:wd")]])


async def show(ev, text, markup=None):
    """CallbackQuery -> កែសារចាស់; Message -> ផ្ញើថ្មី"""
    if isinstance(ev, CallbackQuery):
        try:
            return await ev.message.edit_text(text, reply_markup=markup, parse_mode="HTML")
        except Exception as e:
            if "not modified" in str(e):
                return
            return await ev.message.answer(text, reply_markup=markup, parse_mode="HTML")
    return await ev.answer(text, reply_markup=markup, parse_mode="HTML")


def get_emoji_id(m: Message):
    eid = next((e.custom_emoji_id for e in (m.entities or []) if e.type == "custom_emoji"), None)
    if not eid:
        eid = premium_emoji.extract_id(m.text)
    return eid


async def verify_emoji(m: Message, bot: Bot, eid):
    """ទាញព័ត៌មាន Emoji តាម ID. return info ឬ None (បានឆ្លើយ Admin រួច)"""
    try:
        info = (await premium_emoji.resolve(bot, [eid]))[eid]
    except Exception as e:
        await m.answer(f"⚠️ មិនអាចទាញ Emoji ពី Telegram ឥឡូវ ({type(e).__name__}) សូមព្យាយាមម្តងទៀត")
        return None
    if not info:
        await m.answer("❌ រកមិនឃើញ Emoji ID នេះក្នុង Telegram សូមពិនិត្យ ID ឬផ្ញើ Premium Emoji ផ្ទាល់")
        return None
    try:                                   # preview ឱ្យ Admin ឃើញ
        await m.answer_sticker(info["file_id"])
    except Exception:
        pass
    await m.answer(f"🔎 រកឃើញ: {info['char'] or '—'}  • Set: <code>{info['set'] or '—'}</code>\\n"
                   f"🆔 <code>{eid}</code>", parse_mode="HTML")
    return info


# ================= Home =================
@router.message(Command("admin"))
@router.message(ui.btn("🛠 Admin Panel"))
async def panel_msg(m: Message, state: FSMContext):
    await state.clear()
    await show(m, PANEL_TEXT, panel_for(m.from_user.id))


@router.callback_query(F.data == "ad:home")
async def panel_cb(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await c.answer()
    await show(c, PANEL_TEXT, panel_for(c.from_user.id))


@router.callback_query(F.data == "ai:cancel")
async def cancel(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await c.answer("🚫 បានបោះបង់")
    await show(c, PANEL_TEXT, panel_for(c.from_user.id))


@router.callback_query(F.data == "ai:skip")
async def skip(c: CallbackQuery, state: FSMContext):
    cur = await state.get_state()
    await c.answer()
    if cur == AddItem.emoji.state:
        await save_item(c.message, state, None, c.from_user.id)
    elif cur == EditEmoji.emoji.state:
        await set_emoji(c.message, state, None)


# ================= Package =================
async def can_manage(uid, robux):
    """លុបបានតែ Owner ឬ Admin ដែលជាអ្នកដាក់លក់ Package នោះ"""
    if uid in OWNERS:
        return True
    r = await db.fetch("SELECT seller_id FROM packages WHERE robux=?", (robux,))
    return bool(r) and r[0][0] == uid


@router.callback_query(F.data == "ad:pkg")
async def pkg_list(c: CallbackQuery):
    await c.answer()
    rows = [[Btn(text=f"{'✨ ' if e else ''}{r} RB — ${p / 100:.2f}", callback_data=f"ad:pk:{r}")]
            for r, p, e in await db.get_packages()]
    rows.append([Btn(text="➕ បន្ថែម Package", callback_data="ad:add"),
                 Btn(text="🗑 លុប Item", callback_data="ad:pkdl")])
    rows.append(back())
    await show(c, "📦 <b>Package</b>\\nជ្រើសដើម្បីកែ ឬលុប៖", ik(rows))


@router.callback_query(F.data == "ad:pkdl")
async def pkg_del_list(c: CallbackQuery):
    await c.answer()
    uid = c.from_user.id
    rows = [[Btn(text=f"🗑 {r} RB — ${p / 100:.2f}", callback_data=f"ad:pkd:{r}")]
            for r, p, e in await db.get_packages() if await can_manage(uid, r)]
    if not rows:
        return await show(c, "🗑 គ្មាន Item ដែលអ្នកអាចលុបបានទេ (លុបបានតែ Item ដែលអ្នកដាក់លក់)",
                          ik([back("ad:pkg", "⬅️ Package")]))
    rows.append(back("ad:pkg", "⬅️ Package"))
    await show(c, "🗑 <b>លុប Item</b>\\nជ្រើស Item ដែលដាក់លក់ខុស៖", ik(rows))


@router.callback_query(F.data.regexp(r"^ad:pk:\\d+$"))
async def pkg_detail(c: CallbackQuery):
    await c.answer()
    robux = int(c.data.split(":")[2])
    row = await db.fetch("SELECT price_cents,emoji_id,seller_id FROM packages WHERE robux=?", (robux,))
    if not row:
        return await show(c, "❌ រកមិនឃើញ Package", ik([back("ad:pkg")]))
    p, e, sl = row[0]
    sl_txt = f"<code>{sl}</code>" if sl else "មិនមាន (លុយមិនចូល Admin ណា)"
    kb = [[Btn(text="✏️ ប្តូរតម្លៃ", callback_data=f"ad:pkp:{robux}"),
           Btn(text="✨ ប្តូរ Emoji", callback_data=f"ad:pke:{robux}")]]
    if await can_manage(c.from_user.id, robux):
        kb.append([Btn(text="🗑 លុប", callback_data=f"ad:pkd:{robux}")])
    kb.append(back("ad:pkg"))
    await show(c, f"📦 <b>{robux} RB</b>\\n💵 ${p / 100:.2f}\\n✨ Premium Emoji: {'មាន' if e else 'គ្មាន'}\\n👤 អ្នកដាក់លក់៖ {sl_txt}",
               ik(kb))


@router.callback_query(F.data.regexp(r"^ad:pkd:\\d+$"))
async def pkg_del_confirm(c: CallbackQuery):
    robux = int(c.data.split(":")[2])
    if not await can_manage(c.from_user.id, robux):
        return await c.answer("⛔ លុបបានតែ Item ដែលអ្នកដាក់លក់", show_alert=True)
    await c.answer()
    await show(c, f"🗑 លុប Package <b>{robux} RB</b> មែនទេ?",
               ik([[Btn(text="✅ លុប", callback_data=f"ad:pkx:{robux}"),
                    Btn(text="បោះបង់", callback_data=f"ad:pk:{robux}")]]))


@router.callback_query(F.data.regexp(r"^ad:pkx:\\d+$"))
async def pkg_del(c: CallbackQuery):
    robux = int(c.data.split(":")[2])
    if not await can_manage(c.from_user.id, robux):
        return await c.answer("⛔ លុបបានតែ Item ដែលអ្នកដាក់លក់", show_alert=True)
    await c.answer("✅ លុបរួច")
    await db.run("DELETE FROM packages WHERE robux=?", (robux,))
    await pkg_list(c)


# ---- ប្តូរតម្លៃ ----
@router.callback_query(F.data.regexp(r"^ad:pkp:\\d+$"))
async def pk_price(c: CallbackQuery, state: FSMContext):
    await c.answer()
    robux = int(c.data.split(":")[2])
    await state.set_state(EditPrice.price)
    await state.update_data(robux=robux)
    await show(c, f"💵 សូមបញ្ចូលតម្លៃថ្មីសម្រាប់ {robux} RB (USD ឧ. 4.50)៖", flow_kb())


@router.message(EditPrice.price)
async def pk_price_val(m: Message, state: FSMContext):
    try:
        cents = round(float((m.text or "").strip()) * 100)
        assert cents > 0
    except Exception:
        return await m.answer("❌ តម្លៃមិនត្រឹមត្រូវ", reply_markup=flow_kb())
    robux = (await state.get_data())["robux"]
    await state.clear()
    await db.run("UPDATE packages SET price_cents=? WHERE robux=?", (cents, robux))
    await m.answer(f"✅ {robux} RB = ${cents / 100:.2f}", reply_markup=ik([back(f"ad:pk:{robux}")]))


# ---- ប្តូរ Emoji ----
@router.callback_query(F.data.regexp(r"^ad:pke:\\d+$"))
async def pk_emoji(c: CallbackQuery, state: FSMContext):
    await c.answer()
    robux = int(c.data.split(":")[2])
    await state.set_state(EditEmoji.emoji)
    await state.update_data(robux=robux)
    await show(c, "✨ សូមផ្ញើ Emoji Premium ឬ ID ថ្មី៖", flow_kb("លុប Premium Emoji ចេញ"))


async def set_emoji(msg: Message, state: FSMContext, emoji_id):
    robux = (await state.get_data())["robux"]
    await state.clear()
    await db.run("UPDATE packages SET emoji_id=? WHERE robux=?", (emoji_id, robux))
    await msg.answer("✅ បានកែ Emoji" if emoji_id else "✅ បានលុប Emoji", reply_markup=ik([back(f"ad:pk:{robux}")]))


@router.message(EditEmoji.emoji)
async def pk_emoji_val(m: Message, state: FSMContext, bot: Bot):
    eid = get_emoji_id(m)
    if not eid:
        return await m.answer("❌ សូមផ្ញើ Premium Emoji ឬ ID ជាលេខ", reply_markup=flow_kb("លុប Premium Emoji ចេញ"))
    if not await verify_emoji(m, bot, eid):
        return
    await set_emoji(m, state, eid)


# ---- បន្ថែម Package ថ្មី (សួរ Premium Emoji) ----
@router.callback_query(F.data == "ad:add")
async def add_start(c: CallbackQuery, state: FSMContext):
    await c.answer()
    await state.set_state(AddItem.robux)
    await show(c, "📝 សូមបញ្ចូលចំនួន Robux (ឧ. 400)៖", flow_kb())


@router.message(AddItem.robux)
async def add_robux(m: Message, state: FSMContext):
    if not (m.text or "").strip().isdigit():
        return await m.answer("❌ សូមបញ្ចូលជាលេខ", reply_markup=flow_kb())
    await state.update_data(robux=int(m.text.strip()))
    await state.set_state(AddItem.price)
    await m.answer("💵 សូមបញ្ចូលតម្លៃ USD (ឧ. 4.50)៖", reply_markup=flow_kb())


@router.message(AddItem.price)
async def add_price(m: Message, state: FSMContext):
    try:
        cents = round(float((m.text or "").strip()) * 100)
        assert cents > 0
    except Exception:
        return await m.answer("❌ តម្លៃមិនត្រឹមត្រូវ", reply_markup=flow_kb())
    await state.update_data(cents=cents)
    await state.set_state(AddItem.emoji)
    await m.answer("✨ សូមបញ្ចូល Emoji Premium ឬ ID សម្រាប់ផលិតផលនេះ៖",
                   reply_markup=flow_kb("រំលង ( មិនមាន premium )"))


async def save_item(msg: Message, state: FSMContext, emoji_id, seller_id):
    d = await state.get_data()
    await state.clear()
    # seller_id = អ្នកដាក់លក់ (Admin/Owner) — លុយពី Order Done ចូល Balance គាត់; បើមានម្ចាស់ស្រាប់ រក្សាម្ចាស់ដើម
    await db.run("INSERT INTO packages(robux,price_cents,emoji_id,seller_id) VALUES(?,?,?,?) "
                 "ON CONFLICT(robux) DO UPDATE SET price_cents=excluded.price_cents, "
                 "emoji_id=excluded.emoji_id, seller_id=COALESCE(packages.seller_id, excluded.seller_id)",
                 (d["robux"], d["cents"], emoji_id, seller_id))
    await msg.answer(f"✅ បន្ថែម {d['robux']} RB = ${d['cents'] / 100:.2f} "
                     f"{'(មាន Premium Emoji)' if emoji_id else ''}",
                     reply_markup=ik([back("ad:pkg", "⬅️ Package")]))


@router.message(AddItem.emoji)
async def add_emoji(m: Message, state: FSMContext, bot: Bot):
    eid = get_emoji_id(m)
    if not eid:
        return await m.answer("❌ សូមផ្ញើ Premium Emoji ឬ ID ជាលេខ",
                              reply_markup=flow_kb("រំលង ( មិនមាន premium )"))
    if not await verify_emoji(m, bot, eid):
        return
    await save_item(m, state, eid, m.from_user.id)


# ---- ពិនិត្យ Premium Emoji ទាំងអស់ស្វ័យប្រវត្តិ ----
@router.message(Command("emojicheck"))
async def emoji_check(m: Message, bot: Bot):
    rows = await db.fetch("SELECT robux,emoji_id FROM packages WHERE emoji_id IS NOT NULL ORDER BY robux")
    if not rows:
        return await m.answer("គ្មាន Package ណាមាន Premium Emoji ទេ")
    try:
        res = await premium_emoji.resolve(bot, [e for _, e in rows])
    except Exception as e:
        return await m.answer(f"⚠️ មិនអាចទាញពី Telegram: {type(e).__name__}")
    lines = []
    for r, e in rows:
        i = res.get(e)
        lines.append(f"✅ {r} RB {i['char']} • {i['set'] or '—'}" if i else f"❌ {r} RB • ID មិនត្រឹមត្រូវ <code>{e}</code>")
    await m.answer("✨ <b>Premium Emoji</b>\\n" + "\\n".join(lines), parse_mode="HTML")


# ================= Premium Emoji លើប៊ូតុង + អត្ថបទទាំងអស់ =================
def em_grid():
    mp = ui.get_map()
    btns = [Btn(text=f"{ch} ✓" if ui.norm(ch) in mp else ch, callback_data=f"ad:emp:{ch}")
            for ch in ui.KNOWN]
    rows = [btns[i:i + 5] for i in range(0, len(btns), 5)]
    rows.append([Btn(text="⚡ ស្វ័យប្រវត្តិ (ផ្ញើច្រើនម្តងបាន)", callback_data="ad:ema")])
    rows.append(back())
    return ik(rows)


EM_HEAD = ("✨ <b>Premium Emoji</b>\\nជ្រើស emoji ដែល Bot ប្រើ ហើយផ្ញើ Premium Emoji ជំនួស។\\n"
           "រួចរាល់ហើយ Bot នឹងរំកិលទៅ emoji បន្ទាប់ដោយស្វ័យប្រវត្តិ។\\n"
           "ឬចុច <b>⚡ ស្វ័យប្រវត្តិ</b> ហើយផ្ញើ Premium Emoji ច្រើនក្នុងសារតែមួយ។\\n"
           "វានឹងប្តូរលើ <b>ប៊ូតុង និងអត្ថបទទាំងអស់</b> (✓ = កំណត់រួច)")


@router.callback_query(F.data == "ad:em")
async def em_list(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await c.answer()
    await show(c, EM_HEAD, em_grid())


def _next_unset(ch):
    """emoji បន្ទាប់ក្នុងបញ្ជីដែលនៅមិនទាន់កំណត់ (None បើអស់)"""
    mp, ks = ui.get_map(), ui.KNOWN
    i = ks.index(ch) if ch in ks else -1
    return next((k for k in ks[i + 1:] if ui.norm(k) not in mp), None)


async def _ask_emoji(msg: Message, state: FSMContext, ch):
    await state.set_state(EmojiMap.value)
    await state.update_data(ch=ch)
    cur = ui.get_map().get(ui.norm(ch))
    rows = []
    if cur:
        rows.append([Btn(text="🗑 លុប Premium ចេញ", callback_data=f"ad:emd:{ch}")])
    rows.append([Btn(text="⏭ រំលង", callback_data=f"ad:ems:{ch}"),
                 Btn(text="បោះបង់", callback_data="ad:em")])
    await msg.answer(f"✨ សូមផ្ញើ Premium Emoji (ឬ ID) ដើម្បីជំនួស {ch}"
                     + (f"\\nបច្ចុប្បន្ន: <code>{cur}</code>" if cur else ""),
                     parse_mode="HTML", reply_markup=ik(rows))


@router.callback_query(F.data.startswith("ad:emp:"))
async def em_pick(c: CallbackQuery, state: FSMContext):
    await c.answer()
    await _ask_emoji(c.message, state, c.data.split(":", 2)[2])


@router.callback_query(F.data.startswith("ad:ems:"))
async def em_skip(c: CallbackQuery, state: FSMContext):
    await c.answer()
    await _drop(c.message)
    nxt = _next_unset(c.data.split(":", 2)[2])
    if nxt:
        await _ask_emoji(c.message, state, nxt)
    else:
        await state.clear()
        await c.message.answer("✅ អស់បញ្ជីហើយ", reply_markup=ik([back("ad:em", "⬅️ បញ្ជី Emoji")]))


async def _drop(msg: Message):
    try:
        await msg.edit_reply_markup(reply_markup=None)
    except Exception:
        pass


@router.message(EmojiMap.value)
async def em_set(m: Message, state: FSMContext, bot: Bot):
    eid = get_emoji_id(m)
    if not eid:
        return await m.answer("❌ សូមផ្ញើ Premium Emoji ឬ ID ជាលេខ")
    if not await verify_emoji(m, bot, eid):
        return
    ch = (await state.get_data())["ch"]
    await state.clear()
    await ui.set_mapping(ch, eid)
    nxt = _next_unset(ch)
    if nxt:                                  # រំកិលទៅ emoji បន្ទាប់ស្វ័យប្រវត្តិ
        await m.answer(f"✅ {ch} រួចរាល់ → បន្ទាប់៖ {nxt}")
        return await _ask_emoji(m, state, nxt)
    await m.answer(f"✅ {ch} រួចរាល់ • កំណត់គ្រប់ emoji ហើយ (ដំណើរការលើប៊ូតុង និងអត្ថបទទាំងអស់)",
                   reply_markup=ik([back("ad:em", "⬅️ បញ្ជី Emoji")]))


# ---- ស្វ័យប្រវត្តិ: ផ្ញើ Premium Emoji ច្រើន ហើយ Bot ផ្គូផ្គងតាម emoji ដើមឱ្យ ----
@router.callback_query(F.data == "ad:ema")
async def em_auto(c: CallbackQuery, state: FSMContext):
    await c.answer()
    await state.set_state(EmojiMap.bulk)
    await c.message.answer(
        "⚡ <b>ស្វ័យប្រវត្តិ</b>\\nផ្ញើ Premium Emoji ច្រើនក្នុងសារតែមួយ (ឬច្រើនសារ)។\\n"
        "Bot នឹងស្គាល់ emoji ដើមរបស់វា ហើយកំណត់ឱ្យដោយខ្លួនឯង។\\nរួចរាល់ហើយចុច «រួចរាល់»។",
        parse_mode="HTML", reply_markup=ik([[Btn(text="✅ រួចរាល់", callback_data="ad:em")]]))


@router.message(EmojiMap.bulk)
async def em_bulk(m: Message, state: FSMContext, bot: Bot):
    ids = list(dict.fromkeys(e.custom_emoji_id for e in (m.entities or []) if e.type == "custom_emoji"))
    if not ids and premium_emoji.extract_id(m.text):
        ids = [premium_emoji.extract_id(m.text)]
    if not ids:
        return await m.answer("❌ រកមិនឃើញ Premium Emoji ក្នុងសារនេះ សូមផ្ញើ Premium Emoji")
    try:
        res = await premium_emoji.resolve(bot, ids)
    except Exception as e:
        return await m.answer(f"⚠️ មិនអាចទាញពី Telegram ({type(e).__name__}) សូមព្យាយាមម្តងទៀត")
    lines = []
    for i in ids:
        info = res.get(i)
        if info and info["char"]:
            await ui.set_mapping(info["char"], i)
            lines.append(f"✅ {info['char']} → <code>{i}</code>")
        else:
            lines.append(f"❌ <code>{i}</code> រកមិនឃើញ ឬមិនស្គាល់ emoji ដើម")
    await m.answer("\\n".join(lines) + "\\n\\n📥 ផ្ញើបន្ថែមបាន ឬចុច «រួចរាល់»",
                   parse_mode="HTML",
                   reply_markup=ik([[Btn(text="✅ រួចរាល់", callback_data="ad:em")]]))


@router.callback_query(F.data.startswith("ad:emd:"))
async def em_del(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await ui.set_mapping(c.data.split(":", 2)[2], None)
    await c.answer("🗑 បានលុប")
    await c.message.answer("✅ បានលុប Premium ចេញ", reply_markup=ik([back("ad:em", "⬅️ បញ្ជី Emoji")]))


# ================= Video បង្រៀនទិញ (💡 របៀបប្រើប្រាស់) =================
def _vid_kb(has):
    rows = [[Btn(text="🎬 ដាក់/ប្តូរ Video", callback_data="ad:vid:set")]]
    if has:
        rows.append([Btn(text="👁 មើលជាមុន", callback_data="ad:vid:view"),
                     Btn(text="🗑 លុប Video", callback_data="ad:vid:del")])
    rows.append(back())
    return ik(rows)


@router.callback_query(F.data == "ad:vid")
async def vid_cfg(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await c.answer()
    has = bool(db.get_setting("howto_video"))
    await show(c, "🎬 <b>Video បង្រៀនទិញ</b>\\n\\n"
                  f"📹 Video: {'✅ មាន' if has else '— មិនទាន់មាន'}\\n"
                  "វានឹងបង្ហាញពេលអ្នកប្រើចុច «💡 របៀបប្រើប្រាស់» ជាមួយជំហានជា caption",
               _vid_kb(has))


@router.callback_query(F.data == "ad:vid:set")
async def vid_set(c: CallbackQuery, state: FSMContext):
    await c.answer()
    await state.set_state(HowtoVid.video)
    await show(c, "🎬 សូមផ្ញើ Video បង្រៀនទិញ (ផ្ញើជា Video ឬ File video)\\n"
                  "⚠️ ទំហំអតិបរមា 50MB", flow_kb())


@router.message(HowtoVid.video)
async def vid_val(m: Message, state: FSMContext):
    if m.video:
        saved = f"video:{m.video.file_id}"
    elif m.animation:
        saved = f"animation:{m.animation.file_id}"
    elif m.document and (m.document.mime_type or "").startswith("video/"):
        saved = f"document:{m.document.file_id}"
    else:
        return await m.answer("❌ សូមផ្ញើជា Video (មិនមែនអត្ថបទ ឬរូបភាព)", reply_markup=flow_kb())
    await state.clear()
    await db.set_setting("howto_video", saved)
    await m.answer("✅ បានដាក់ Video បង្រៀនទិញ", reply_markup=ik([
        [Btn(text="👁 មើលជាមុន", callback_data="ad:vid:view")], back("ad:vid", "⬅️ ត្រឡប់")]))


@router.callback_query(F.data == "ad:vid:view")
async def vid_view(c: CallbackQuery):
    await c.answer()
    await menu.send_howto(c.message)


@router.callback_query(F.data == "ad:vid:del")
async def vid_del(c: CallbackQuery, state: FSMContext):
    await db.set_setting("howto_video", None)
    await c.answer("🗑 បានលុប Video")
    await vid_cfg(c, state)


# ================= Admin Username (ទាក់ទង Admin) =================
@router.callback_query(F.data == "ad:ct")
async def ct_start(c: CallbackQuery, state: FSMContext):
    await c.answer()
    await state.set_state(SetContact.name)
    cur = menu.contact()
    await show(c, f"👤 <b>Admin Username</b>\\nបច្ចុប្បន្ន៖ <code>{html.escape(cur)}</code>\\n\\n"
                  "✍️ សូមផ្ញើ Username ថ្មី (ឧ. <code>@master_like</code>)\\n"
                  "វានឹងបង្ហាញក្នុងប៊ូតុង «💬 ជំនួយ» របស់អ្នកប្រើ", flow_kb())


@router.message(SetContact.name)
async def ct_set(m: Message, state: FSMContext):
    raw = (m.text or "").strip()
    for p in ("https://t.me/", "http://t.me/", "t.me/"):
        if raw.lower().startswith(p):
            raw = raw[len(p):]
    name = raw.lstrip("@").split("?")[0].strip("/")
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{4,31}", name):
        return await m.answer("❌ Username មិនត្រឹមត្រូវ (5-32 តួ: អក្សរ លេខ _) សូមផ្ញើម្តងទៀត", reply_markup=flow_kb())
    await state.clear()
    await db.set_setting("admin_contact", "@" + name)
    await m.answer(f"✅ បានរក្សាទុក Admin Username: <code>@{name}</code>", parse_mode="HTML",
                   reply_markup=ik([back("ad:home", "⬅️ Admin Panel")]))


# ================= រូប/អត្ថបទ /start =================
@router.callback_query(F.data == "ad:start")
async def start_cfg(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await c.answer()
    img, txt = db.get_setting("start_photo"), db.get_setting("welcome_text")
    head = (f"🖼 <b>រូប / សារ /start</b>\\n\\n📷 រូប: {'✅ មាន' if img else '— មិនទាន់មាន'}\\n"
            f"💬 អត្ថបទ: {html.escape(txt) if txt else '(លំនាំដើម)'}")
    await show(c, head, ik([
        [Btn(text="🖼 ដាក់/ប្តូររូប", callback_data="ad:start:img"),
         Btn(text="✍️ ប្តូរអត្ថបទ", callback_data="ad:start:txt")],
        [Btn(text="👁 មើលជាមុន", callback_data="ad:start:view"),
         Btn(text="🗑 លុបរូប", callback_data="ad:start:del")],
        back()]))


@router.callback_query(F.data == "ad:start:img")
async def start_img(c: CallbackQuery, state: FSMContext):
    await c.answer()
    await state.set_state(StartCfg.photo)
    await show(c, "🖼 សូមផ្ញើរូបភាព (ផ្ញើជា Photo មិនមែន File)៖", flow_kb())


@router.message(StartCfg.photo)
async def start_img_val(m: Message, state: FSMContext):
    if not m.photo:
        return await m.answer("❌ សូមផ្ញើជារូបភាព (Photo) មិនមែនអត្ថបទ ឬ File", reply_markup=flow_kb())
    await state.clear()
    await db.set_setting("start_photo", m.photo[-1].file_id)   # ទំហំធំបំផុត
    await m.answer("✅ បានដាក់រូប /start", reply_markup=ik([
        [Btn(text="👁 មើលជាមុន", callback_data="ad:start:view")], back("ad:start", "⬅️ ត្រឡប់")]))


@router.callback_query(F.data == "ad:start:txt")
async def start_txt(c: CallbackQuery, state: FSMContext):
    await c.answer()
    await state.set_state(StartCfg.text)
    await show(c, "✍️ សូមផ្ញើអត្ថបទស្វាគមន៍ (មិនលើស 1000 តួអក្សរ)៖", ik([
        [Btn(text="ប្រើអត្ថបទលំនាំដើម", callback_data="ad:start:txtdel")],
        [Btn(text="បោះបង់", callback_data="ai:cancel")]]))


@router.message(StartCfg.text)
async def start_txt_val(m: Message, state: FSMContext):
    txt = (m.text or "").strip()
    if not txt or len(txt) > 1000:
        return await m.answer("❌ អត្ថបទទទេ ឬវែងពេក (អតិបរមា 1000)", reply_markup=flow_kb())
    await state.clear()
    await db.set_setting("welcome_text", txt)
    await m.answer("✅ បានកែអត្ថបទ", reply_markup=ik([back("ad:start", "⬅️ ត្រឡប់")]))


@router.callback_query(F.data == "ad:start:txtdel")
async def start_txt_del(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await db.set_setting("welcome_text", None)
    await c.answer("✅ ប្រើអត្ថបទលំនាំដើម")
    await start_cfg(c, state)


@router.callback_query(F.data == "ad:start:del")
async def start_del(c: CallbackQuery, state: FSMContext):
    await db.set_setting("start_photo", None)
    await c.answer("🗑 បានលុបរូប")
    await start_cfg(c, state)


@router.callback_query(F.data == "ad:start:view")
async def start_view(c: CallbackQuery):
    await c.answer()
    await menu.send_welcome(c.message, c.from_user.id)


# ================= Balance =================
@router.callback_query(F.data == "ad:bal")
async def bal_menu(c: CallbackQuery):
    await c.answer()
    await show(c, "💰 <b>Balance</b>", ik([[Btn(text="➕ បន្ថែម", callback_data="ad:bal:add"),
                                          Btn(text="➖ កាត់", callback_data="ad:bal:sub")], back()]))


@router.callback_query(F.data.in_({"ad:bal:add", "ad:bal:sub"}))
async def bal_start(c: CallbackQuery, state: FSMContext):
    await c.answer()
    await state.set_state(Bal.data)
    await state.update_data(sign=1 if c.data.endswith("add") else -1)
    await show(c, "✍️ ផ្ញើ <code>user_id ចំនួន</code> (ឧ. <code>123456789 5.00</code>)៖", flow_kb())


@router.message(Bal.data)
async def bal_val(m: Message, state: FSMContext):
    sign = (await state.get_data()).get("sign", 1)
    try:
        uid, usd = (m.text or "").split()
        uid = int(uid)
        cents = round(float(usd) * 100)
        assert cents > 0
    except Exception:
        return await m.answer("❌ ទម្រង់៖ 123456789 5.00", reply_markup=flow_kb())
    cents *= sign
    if sign < 0:
        cur = await db.run("UPDATE users SET balance_cents=balance_cents+? "
                           "WHERE id=? AND balance_cents+?>=0", (cents, uid, cents))
    else:
        await db.run("INSERT OR IGNORE INTO users(id) VALUES(?)", (uid,))
        cur = await db.run("UPDATE users SET balance_cents=balance_cents+? WHERE id=?", (cents, uid))
    if not cur.rowcount:
        return await m.answer("❌ រកអ្នកប្រើមិនឃើញ ឬ balance មិនគ្រប់", reply_markup=flow_kb())
    await state.clear()
    now = (await db.fetch("SELECT balance_cents FROM users WHERE id=?", (uid,)))[0][0]
    await m.answer(f"✅ រួចរាល់ • Balance ថ្មី: <b>${now / 100:.2f}</b>", parse_mode="HTML",
                   reply_markup=ik([back("ad:bal", "⬅️ Balance")]))


# ================= Orders រង់ចាំ =================
@router.callback_query(F.data == "ad:orders")
async def pending_orders(c: CallbackQuery):
    await c.answer()
    rows = await db.fetch("SELECT id,user_id,robux,price_cents,roblox_user FROM orders "
                          "WHERE status='pending' ORDER BY id LIMIT 10")
    if not rows:
        return await show(c, "📋 គ្មាន Order រង់ចាំ", ik([back()]))
    await show(c, f"📋 Order រង់ចាំ ({len(rows)}) — ផ្ញើខាងក្រោម", ik([back()]))
    for oid, uid, r, p, u in rows:
        kb = ik([[Btn(text="✅ Done", callback_data=f"adm:done:{oid}"),
                  Btn(text="❌ Reject", callback_data=f"adm:rejected:{oid}")]])
        await c.message.answer(f"🆕 Order #{oid}\\n👤 {uid}\\n🎮 {u}\\n💎 {r} RB (${p / 100:.2f})", reply_markup=kb)


# ================= Stats =================
@router.callback_query(F.data == "ad:stats")
async def stats(c: CallbackQuery):
    await c.answer()
    q = lambda sql: db.fetch(sql)
    users = (await q("SELECT COUNT(*) FROM users"))[0][0]
    pend = (await q("SELECT COUNT(*) FROM orders WHERE status='pending'"))[0][0]
    done = (await q("SELECT COUNT(*) FROM orders WHERE status='done'"))[0][0]
    sold = (await q("SELECT COALESCE(SUM(price_cents),0) FROM orders WHERE status='done'"))[0][0]
    held = (await q("SELECT COALESCE(SUM(balance_cents),0) FROM users"))[0][0]
    await show(c, f"📊 <b>Stats</b>\\n\\n👥 Users: {users}\\n⏳ Pending: {pend}\\n✅ Done: {done}\\n"
                  f"💵 ចំណូល (Done): ${sold / 100:.2f}\\n👛 Balance អ្នកប្រើសរុប: ${held / 100:.2f}",
               ik([back()]))


# ================= Broadcast (អត្ថបទ / រូបភាព / វីដេអូ / សម្លេង / ឯកសារ) =================
# ប្រើ copy_message: ចម្លងសារដែល Admin ផ្ញើដូចដើម (រួមទាំង Caption, ទម្រង់អក្សរ, Premium Emoji)
# ដោយមិនបង្ហាញ "Forwarded from"
BC_TYPES = ("text", "photo", "video", "audio", "voice", "video_note", "animation", "document", "sticker")


@router.callback_query(F.data == "ad:bc")
async def bc_start(c: CallbackQuery, state: FSMContext):
    await c.answer()
    await state.set_state(Bc.text)
    await show(c, "📢 សូមផ្ញើសារដែលចង់ Broadcast៖\\n\\n"
                  "📝 អក្សរ • 🖼 រូបភាព • 🎬 វីដេអូ • 🎵 សម្លេង/Voice • 📎 ឯកសារ • GIF • Sticker\\n"
                  "(អាចដាក់ Caption ជាមួយរូប/វីដេអូបាន — ផ្ញើម្តងមួយសារ)", flow_kb())


@router.message(Bc.text)
async def bc_text(m: Message, state: FSMContext, bot: Bot):
    if m.media_group_id or not any(getattr(m, t, None) for t in BC_TYPES):
        if m.media_group_id and (await state.get_data()).get("warned") == m.media_group_id:
            return                                  # Album: ប្រាប់ម្តងគត់
        await state.update_data(warned=m.media_group_id)
        return await m.answer("❌ គាំទ្រ: អក្សរ រូបភាព វីដេអូ សម្លេង ឯកសារ GIF Sticker (ផ្ញើម្តងមួយសារ មិនមែន Album)",
                              reply_markup=flow_kb())
    await state.update_data(cid=m.chat.id, mid=m.message_id)
    await state.set_state(Bc.confirm)
    n = (await db.fetch("SELECT COUNT(*) FROM users"))[0][0]
    await m.answer("👀 មើលជាមុន៖")
    try:
        await bot.copy_message(m.chat.id, m.chat.id, m.message_id)
    except Exception as e:
        await state.clear()
        return await m.answer(f"❌ មិនអាចមើលជាមុនបាន: {e}", reply_markup=ik([back()]))
    await m.answer(f"ផ្ញើសារខាងលើទៅ {n} នាក់?",
                   reply_markup=ik([[Btn(text="✅ ផ្ញើ", callback_data="ad:bcgo"),
                                     Btn(text="បោះបង់", callback_data="ai:cancel")]]))


@router.callback_query(F.data == "ad:bcgo")
async def bc_go(c: CallbackQuery, state: FSMContext, bot: Bot):
    if await state.get_state() != Bc.confirm.state:
        return await c.answer("ផុតសុពលភាព", show_alert=True)
    d = await state.get_data()
    await state.clear()
    await c.answer("កំពុងផ្ញើ…")
    try:
        await c.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    ok = blocked = failed = 0
    for (uid,) in await db.fetch("SELECT id FROM users"):
        for attempt in range(3):
            try:
                await bot.copy_message(uid, d["cid"], d["mid"])
                ok += 1
                break
            except TelegramRetryAfter as e:
                await asyncio.sleep(e.retry_after + 1)
            except TelegramForbiddenError:
                blocked += 1                        # User បាន Block Bot
                break
            except Exception:
                failed += 1
                break
        await asyncio.sleep(0.05)
    await show(c, f"📢 ផ្ញើបាន {ok} នាក់\\n🚫 Block Bot {blocked} • ❌ បរាជ័យ {failed}", ik([back()]))


# ================= Group / Channel ទទួលដំណឹង (Admin ដាក់តាមក្រោយ) =================
def _grp_view():
    gid = db.group_id()
    text = ("📣 <b>Group / Channel ទទួលដំណឹង</b>\\n━━━━━━━━━━━━━━━\\n"
            f"បច្ចុប្បន្ន៖ <code>{gid or 'មិនទាន់កំណត់'}</code>\\n━━━━━━━━━━━━━━━\\n"
            "ទទួលតែ 🆕 Order ជោគជ័យ និង 🎉 អ្នកចុះឈ្មោះចូលប្រើថ្មី\\n"
            "⚠️ ត្រូវដាក់ Bot ជា Admin ក្នុង Group/Channel ជាមុន")
    rows = [[Btn(text="✏️ ដាក់/ប្តូរ ID", callback_data="ad:grp:set")]]
    if gid:
        r = [Btn(text="🧪 តេស្តផ្ញើ", callback_data="ad:grp:test")]
        if db.get_setting("admin_group_id"):
            r.append(Btn(text="🗑 លុប", callback_data="ad:grp:del"))
        rows.append(r)
    rows.append(back())
    return text, ik(rows)


@router.callback_query(F.data == "ad:grp")
async def grp_menu(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await c.answer()
    await show(c, *_grp_view())


@router.callback_query(F.data == "ad:grp:set")
async def grp_set(c: CallbackQuery, state: FSMContext):
    await c.answer()
    await state.set_state(GrpSet.id)
    await show(c, "📣 សូមផ្ញើមួយក្នុងចំណោមនេះ៖\\n"
                  "• ID របស់ Group/Channel (ឧ. <code>-1001234567890</code>)\\n"
                  "• @username របស់ Channel សាធារណៈ\\n"
                  "• ឬ Forward សារណាមួយពី Group/Channel នោះមក\\n\\n"
                  "⚠️ ត្រូវដាក់ Bot ជា Admin (មានសិទ្ធិផ្ញើសារ) ជាមុន",
               ik([[Btn(text="បោះបង់", callback_data="ad:grp")]]))


@router.message(GrpSet.id)
async def grp_value(m: Message, state: FSMContext, bot: Bot):
    chat_id = None
    origin = m.forward_origin
    if origin:
        ch = getattr(origin, "chat", None) or getattr(origin, "sender_chat", None)
        chat_id = ch.id if ch else None
    else:
        t = (m.text or "").strip()
        if re.fullmatch(r"-?\\d{5,}", t):
            chat_id = int(t)
        elif re.fullmatch(r"@[A-Za-z0-9_]{5,32}", t):
            chat_id = t
    cancel = ik([[Btn(text="បោះបង់", callback_data="ad:grp")]])
    if chat_id is None:
        return await m.answer("❌ មិនត្រឹមត្រូវ សូមផ្ញើ ID, @username ឬ Forward សារពី Group/Channel", reply_markup=cancel)
    try:
        chat = await bot.get_chat(chat_id)
        await bot.send_message(chat.id, "✅ ភ្ជាប់ Bot ជោគជ័យ — Group/Channel នេះនឹងទទួលដំណឹង Order ថ្មី និងអ្នកចុះឈ្មោះថ្មី")
    except Exception as e:
        return await m.answer(f"❌ ផ្ញើសារទៅ Group/Channel នេះមិនបាន ({html.escape(str(e)[:120])})\\n"
                              "សូមដាក់ Bot ជា Admin ហើយផ្ញើម្តងទៀត", parse_mode="HTML", reply_markup=cancel)
    await db.set_setting("admin_group_id", str(chat.id))
    await state.clear()
    await m.answer(f"✅ បានរក្សាទុក៖ <b>{html.escape(chat.title or str(chat.id))}</b> (<code>{chat.id}</code>)",
                   parse_mode="HTML", reply_markup=ik([back("ad:grp", "⬅️ Group/Channel")]))


@router.callback_query(F.data == "ad:grp:test")
async def grp_test(c: CallbackQuery, bot: Bot):
    gid = db.group_id()
    if not gid:
        return await c.answer("មិនទាន់កំណត់", show_alert=True)
    try:
        await bot.send_message(gid, "🧪 សារតេស្តពី Admin Panel")
        await c.answer("✅ ផ្ញើបាន", show_alert=True)
    except Exception as e:
        await c.answer(f"❌ ផ្ញើមិនបាន: {str(e)[:150]}", show_alert=True)


@router.callback_query(F.data == "ad:grp:del")
async def grp_del(c: CallbackQuery):
    await db.set_setting("admin_group_id", None)
    await c.answer("🗑 បានលុប")
    await show(c, *_grp_view())


# ================= API Key =================
async def key_menu_text():
    return (f"🔑 <b>API Key (KHQRPay)</b>\\nបច្ចុប្បន្ន: <code>{db.mask(db.api_key())}</code>\\n"
            "ប្រើសម្រាប់ទាំង ABA និង Bakong (<code>sk_...</code>)")


KEY_KB = ik([[Btn(text="🔑 កំណត់ថ្មី", callback_data="ad:keyset"),
              Btn(text="🔍 ពិនិត្យ", callback_data="ad:keycheck")], back()])


@router.callback_query(F.data == "ad:key")
async def key_menu(c: CallbackQuery):
    await c.answer()
    await show(c, await key_menu_text(), KEY_KB)


@router.callback_query(F.data == "ad:keycheck")
async def key_check(c: CallbackQuery):
    key = db.api_key()
    if not key:
        return await c.answer("មិនទាន់កំណត់ Key", show_alert=True)
    await c.answer("កំពុងពិនិត្យ…")
    st = await deposit.check_key(key)
    label = {200: "✅ ដំណើរការ", 401: "❌ មិនត្រឹមត្រូវ", 403: "❌ មិនត្រឹមត្រូវ", 0: "⚠️ ភ្ជាប់មិនបាន"}.get(st, f"⚠️ code {st}")
    await show(c, f"🔑 <code>{db.mask(key)}</code>\\n{label}", KEY_KB)


@router.callback_query(F.data == "ad:keyset")
async def key_set(c: CallbackQuery, state: FSMContext):
    if c.message.chat.type != "private":
        return await c.answer("⛔ ប្រើក្នុង Chat ឯកជនជាមួយ Bot ប៉ុណ្ណោះ", show_alert=True)
    await c.answer()
    await state.set_state(SetKey.key)
    await show(c, "🔑 សូមផ្ញើ API Key (KHQRPay • <code>sk_...</code>) ថ្មី។ សារដែលមាន Key នឹងត្រូវលុបភ្លាមៗ។", flow_kb())


@router.message(SetKey.key)
async def key_value(m: Message, state: FSMContext):
    key = (m.text or "").strip()
    try:
        await m.delete()
    except Exception:
        pass
    if len(key) < 8 or any(ch.isspace() for ch in key):
        return await m.answer("❌ Key មិនត្រឹមត្រូវ សូមផ្ញើម្តងទៀត", reply_markup=flow_kb())
    st = await deposit.check_key(key)
    if st == 200:
        await db.set_api_key(key)
        await state.clear()
        return await m.answer(f"✅ បានរក្សាទុក API Key: <code>{db.mask(key)}</code>", parse_mode="HTML",
                              reply_markup=ik([back("ad:key", "⬅️ API Key")]))
    if st in (401, 403):
        return await m.answer("❌ API Key មិនត្រឹមត្រូវ (INVALID_API_KEY) សូមផ្ញើម្តងទៀត", reply_markup=flow_kb())
    await m.answer(f"⚠️ មិនអាចផ្ទៀងផ្ទាត់បាន (code {st}) មិនបានរក្សាទុកទេ សូមព្យាយាមម្តងទៀត",
                   reply_markup=flow_kb())


# ================= Backup =================
@router.callback_query(F.data == "ad:backup")
async def backup(c: CallbackQuery):
    await c.answer("កំពុងបង្កើត…")
    path = os.path.join(tempfile.gettempdir(), "bot_backup.db")
    owner = c.from_user.id in OWNERS
    await asyncio.to_thread(db.backup_to, path, not owner)      # Admin: លុប API Key ចេញពី Backup
    await c.message.answer_document(FSInputFile(path), caption=(
        "💾 Backup (មាន API Key — រក្សាជាសម្ងាត់)" if owner else "💾 Backup (គ្មាន API Key)"))


# ================= Deposit Log =================
DEP_ICON = {"paid": "✅", "pending": "⏳", "expired": "⌛"}


@router.callback_query(F.data.in_({"ad:dep", "ad:dep:p"}))
async def deposit_log(c: CallbackQuery):
    await c.answer()
    only_pending = c.data.endswith(":p")
    where = "WHERE status='pending'" if only_pending else ""
    rows = await db.fetch("SELECT tx_id,user_id,amount_cents,status,expires_at FROM deposits "
                          f"{where} ORDER BY expires_at DESC LIMIT 15")
    n, total = (await db.fetch("SELECT COUNT(*),COALESCE(SUM(amount_cents),0) FROM deposits "
                               "WHERE status='paid'"))[0]
    lines = []
    for tx, uid, cents, st, exp in rows:
        t = time.strftime("%d/%m %H:%M", time.localtime(exp - DEPOSIT_TTL))
        lines.append(f"{DEP_ICON.get(st, '•')} ${cents / 100:.2f} • 👤 <code>{uid}</code> • {t}\\n"
                     f"   <code>{tx}</code>")
    head = f"💳 <b>Deposit {'(រង់ចាំ)' if only_pending else '(15 ចុងក្រោយ)'}</b>\\n" \\
           f"✅ បានបង់សរុប: {n} ដង • ${total / 100:.2f}\\n\\n"
    body = "\\n".join(lines) if lines else "គ្មានទិន្នន័យ"
    kb = ik([[Btn(text="⏳ រង់ចាំ", callback_data="ad:dep:p"),
              Btn(text="🔄 ទាំងអស់", callback_data="ad:dep")], back()])
    await show(c, head + body, kb)


# ================= Ban / Unban =================
@router.callback_query(F.data == "ad:ban")
async def ban_menu(c: CallbackQuery):
    await c.answer()
    await show(c, "🚫 <b>Ban / Unban</b>",
               ik([[Btn(text="🚫 Ban", callback_data="ad:ban:add"),
                    Btn(text="✅ Unban", callback_data="ad:ban:del")],
                   [Btn(text="📃 បញ្ជី Ban", callback_data="ad:ban:list")], back()]))


@router.callback_query(F.data == "ad:ban:list")
async def ban_list(c: CallbackQuery):
    await c.answer()
    ids = await db.banned_list()
    text = "📃 <b>បញ្ជី Ban</b>\\n\\n" + ("\\n".join(f"• <code>{i}</code>" for i in ids) if ids else "គ្មាន")
    await show(c, text, ik([back("ad:ban", "⬅️ Ban")]))


@router.callback_query(F.data.in_({"ad:ban:add", "ad:ban:del"}))
async def ban_start(c: CallbackQuery, state: FSMContext):
    await c.answer()
    await state.set_state(BanOp.uid)
    await state.update_data(flag=c.data.endswith("add"))
    await show(c, "✍️ សូមផ្ញើ user_id៖", flow_kb())


@router.message(BanOp.uid)
async def ban_val(m: Message, state: FSMContext):
    flag = (await state.get_data()).get("flag", True)
    if not (m.text or "").strip().isdigit():
        return await m.answer("❌ សូមផ្ញើ user_id ជាលេខ", reply_markup=flow_kb())
    uid = int(m.text.strip())
    if flag and uid in ADMINS:
        return await m.answer("❌ មិនអាច Ban Admin បានទេ", reply_markup=flow_kb())
    await db.set_banned(uid, flag)
    await state.clear()
    await m.answer(f"{'🚫 បាន Ban' if flag else '✅ បាន Unban'} <code>{uid}</code>", parse_mode="HTML",
                   reply_markup=ik([back("ad:ban", "⬅️ Ban")]))


# ================= Admin (បន្ថែម / លុប / បញ្ជី) =================
def _adm_kb():
    return ik([[Btn(text="➕ បន្ថែម Admin", callback_data="ad:adm:add"),
                Btn(text="➖ លុប Admin", callback_data="ad:adm:del")],
               [Btn(text="📃 បញ្ជី Admin", callback_data="ad:adm:list")], back()])


@router.callback_query(F.data == "ad:adm")
async def adm_menu(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await c.answer()
    await show(c, f"👮 <b>Admin</b>\\nសរុប: {len(ADMINS)} នាក់", _adm_kb())


@router.callback_query(F.data == "ad:adm:list")
async def adm_list(c: CallbackQuery):
    await c.answer()
    extra = {r[0] for r in await db.admin_rows()}
    lines = [f"👑 <code>{i}</code> (Owner)" for i in sorted(OWNERS)]
    lines += [f"👮 <code>{i}</code>" for i in sorted(extra - OWNERS)]
    await show(c, "📃 <b>បញ្ជី Admin</b>\\n\\n" + "\\n".join(lines), ik([back("ad:adm", "⬅️ Admin")]))


@router.callback_query(F.data.in_({"ad:adm:add", "ad:adm:del"}))
async def adm_start(c: CallbackQuery, state: FSMContext):
    await c.answer()
    await state.set_state(AdmOp.uid)
    await state.update_data(flag=c.data.endswith("add"))
    await show(c, "✍️ សូមផ្ញើ user_id របស់អ្នកដែលចង់" + ("បន្ថែមជា Admin" if c.data.endswith("add") else "លុបពី Admin")
               + "\\n💡 ឬ Forward សារពីអ្នកនោះមកក៏បាន", flow_kb())


@router.message(AdmOp.uid)
async def adm_val(m: Message, state: FSMContext, bot: Bot):
    flag = (await state.get_data()).get("flag", True)
    fwd = getattr(m, "forward_origin", None)
    fu = getattr(fwd, "sender_user", None)
    t = (m.text or "").strip()
    if fu:
        uid = fu.id
    elif t.isdigit():
        uid = int(t)
    else:
        return await m.answer("❌ សូមផ្ញើ user_id ជាលេខ ឬ Forward សារពីអ្នកនោះ", reply_markup=flow_kb())
    back_kb = ik([back("ad:adm", "⬅️ Admin")])
    if flag:
        if uid in ADMINS:
            await state.clear()
            return await m.answer(f"ℹ️ <code>{uid}</code> ជា Admin រួចហើយ", parse_mode="HTML", reply_markup=back_kb)
        await db.add_admin(uid, m.from_user.id)
        await state.clear()
        await m.answer(f"✅ បានបន្ថែម Admin <code>{uid}</code>", parse_mode="HTML", reply_markup=back_kb)
        try:
            await bot.send_message(uid, "🎉 អ្នកត្រូវបានតែងតាំងជា Admin ។ ផ្ញើ /admin ដើម្បីបើក Admin Panel")
        except Exception:
            await m.answer("⚠️ មិនអាចផ្ញើសារទៅគាត់បានទេ (គាត់ត្រូវ /start Bot ជាមុនសិន) ប៉ុន្តែសិទ្ធិបានដាក់រួចហើយ")
        return
    if uid in OWNERS:
        return await m.answer("❌ មិនអាចលុប Owner (ក្នុង .env) បានទេ", reply_markup=flow_kb())
    if uid not in ADMINS:
        await state.clear()
        return await m.answer(f"ℹ️ <code>{uid}</code> មិនមែនជា Admin ទេ", parse_mode="HTML", reply_markup=back_kb)
    await db.del_admin(uid)
    await state.clear()
    await m.answer(f"✅ បានលុប Admin <code>{uid}</code>", parse_mode="HTML", reply_markup=back_kb)


# ================= ដកប្រាក់ (Admin ដែល Owner តែងតាំង) =================
MIN_WD_CENTS = 100          # ដកអប្បបរមា $1.00
WD_FEE_PCT = 3              # សេវាដកប្រាក់ 3%


def wd_fee(cents):
    """សេវា (cents) = 3% បង្គត់ទៅ cent ជិតបំផុត"""
    return (cents * WD_FEE_PCT + 50) // 100


async def _balance(uid):
    r = await db.fetch("SELECT balance_cents FROM users WHERE id=?", (uid,))
    return r[0][0] if r else 0


async def _wd_menu(ev, state: FSMContext):
    await state.clear()
    uid = ev.from_user.id
    bal, qr = await _balance(uid), await db.get_qr(uid)
    pend = (await db.fetch("SELECT COUNT(*) FROM withdrawals WHERE user_id=? AND status='pending'", (uid,)))[0][0]
    text = (f"🏧 <b>ដកប្រាក់</b>\\n\\n👛 Balance: <b>${bal / 100:.2f}</b>\\n"
            f"📷 QR Code: {'✅ បានរក្សាទុក' if qr else '❌ មិនទាន់រក្សាទុក'}\\n"
            f"⏳ សំណើរង់ចាំ: {pend}\\n\\n"
            f"⚠️ ត្រូវរក្សាទុក QR Code (ABA KHQR របស់អ្នក) មុនពេលដក។ ដកអប្បបរមា ${MIN_WD_CENTS / 100:.2f}\\n"
            f"💸 សេវាដកប្រាក់ {WD_FEE_PCT}% ត្រូវកាត់ពីចំនួនដក")
    rows = [[Btn(text="📷 ប្តូរ QR Code" if qr else "📷 រក្សាទុក QR Code", callback_data="ad:wd:qr")]]
    if qr:
        rows[0].append(Btn(text="👁 មើល QR", callback_data="ad:wd:view"))
    rows.append([Btn(text="💸 ស្នើដកប្រាក់", callback_data="ad:wd:req")])
    rows.append([Btn(text="📜 ប្រវត្តិដក", callback_data="ad:wd:his")])
    rows.append(back())
    await show(ev, text, ik(rows))


def _wd_allowed(uid):
    return uid not in OWNERS


@router.callback_query(F.data == "ad:wd")
async def wd_menu(c: CallbackQuery, state: FSMContext):
    if not _wd_allowed(c.from_user.id):
        return await c.answer("⛔ សម្រាប់ Admin ដែល Owner តែងតាំងប៉ុណ្ណោះ", show_alert=True)
    await c.answer()
    await _wd_menu(c, state)


@router.callback_query(F.data == "ad:wd:qr")
async def wd_qr_start(c: CallbackQuery, state: FSMContext):
    if not _wd_allowed(c.from_user.id):
        return await c.answer("⛔", show_alert=True)
    await c.answer()
    await state.set_state(WdQr.photo)
    await show(c, "📷 សូមផ្ញើរូប QR Code ទទួលប្រាក់របស់អ្នក (ផ្ញើជា Photo មិនមែន File)\\n"
                  "💡 QR នេះនឹងត្រូវប្រើរាល់ពេលដក សូមប្រាកដថាច្បាស់ និងត្រឹមត្រូវ", flow_kb())


@router.message(WdQr.photo)
async def wd_qr_val(m: Message, state: FSMContext):
    if not m.photo:
        return await m.answer("❌ សូមផ្ញើជារូបភាព (Photo) មិនមែនអត្ថបទ ឬ File", reply_markup=flow_kb())
    await state.clear()
    await db.save_qr(m.from_user.id, m.photo[-1].file_id, time.time())
    await m.answer("✅ បានរក្សាទុក QR Code ហើយ", reply_markup=ik([
        [Btn(text="💸 ស្នើដកប្រាក់", callback_data="ad:wd:req")], back("ad:wd", "⬅️ ត្រឡប់")]))


@router.callback_query(F.data == "ad:wd:view")
async def wd_qr_view(c: CallbackQuery):
    qr = await db.get_qr(c.from_user.id)
    if not qr:
        return await c.answer("មិនទាន់មាន QR", show_alert=True)
    await c.answer()
    await c.message.answer_photo(qr, caption="📷 QR Code របស់អ្នក")


@router.callback_query(F.data == "ad:wd:req")
async def wd_req(c: CallbackQuery, state: FSMContext):
    uid = c.from_user.id
    if not _wd_allowed(uid):
        return await c.answer("⛔", show_alert=True)
    if not await db.get_qr(uid):                       # ត្រូវរក្សាទុក QR មុនដក
        return await c.answer("⚠️ សូមរក្សាទុក QR Code ជាមុនសិន", show_alert=True)
    bal = await _balance(uid)
    if bal < MIN_WD_CENTS:
        return await c.answer(f"❌ Balance មិនគ្រប់ (អប្បបរមា ${MIN_WD_CENTS / 100:.2f})", show_alert=True)
    await c.answer()
    await state.set_state(WdAmt.amount)
    await show(c, f"💸 សូមបញ្ចូលចំនួនទឹកប្រាក់ដែលចង់ដក (USD)\\n👛 Balance: <b>${bal / 100:.2f}</b>\\n"
                  f"ឧ. <code>5.00</code>\\n💡 សេវា {WD_FEE_PCT}% នឹងត្រូវកាត់ពីចំនួនដក", flow_kb())


@router.message(WdAmt.amount)
async def wd_amount(m: Message, state: FSMContext, bot: Bot):
    uid = m.from_user.id
    try:
        cents = round(float((m.text or "").strip()) * 100)
        assert cents >= MIN_WD_CENTS
    except Exception:
        return await m.answer(f"❌ ចំនួនមិនត្រឹមត្រូវ (អប្បបរមា ${MIN_WD_CENTS / 100:.2f})", reply_markup=flow_kb())
    qr = await db.get_qr(uid)
    if not qr:
        await state.clear()
        return await m.answer("⚠️ សូមរក្សាទុក QR Code ជាមុនសិន", reply_markup=ik([back("ad:wd", "⬅️ ដកប្រាក់")]))
    fee = wd_fee(cents)
    net = cents - fee
    wid = await db.place_withdraw(uid, cents, fee, qr, time.time())
    if not wid:
        return await m.answer("❌ Balance មិនគ្រប់", reply_markup=flow_kb())
    await state.clear()
    await m.answer(f"✅ បានផ្ញើសំណើដក (#{wid})\\n"
                   f"💵 ចំនួនដក: ${cents / 100:.2f}\\n"
                   f"➖ សេវា {WD_FEE_PCT}%: ${fee / 100:.2f}\\n"
                   f"💰 អ្នកនឹងទទួលបាន: <b>${net / 100:.2f}</b>\\n\\n"
                   "💡 ទឹកប្រាក់ត្រូវបានកាត់ទុកពី Balance ហើយ។ បើ Owner បដិសេធ នឹងសងវិញពេញចំនួន", parse_mode="HTML",
                   reply_markup=ik([back("ad:wd", "⬅️ ដកប្រាក់")]))
    who = html.escape(m.from_user.full_name or "")
    uname = f" @{m.from_user.username}" if m.from_user.username else ""
    kb = ik([[Btn(text="✅ បានបង់ហើយ", callback_data=f"wd:paid:{wid}"),
              Btn(text="❌ បដិសេធ", callback_data=f"wd:rejected:{wid}")]])
    sent = 0
    for owner in OWNERS:                               # ផ្ញើទៅ Owner តែប៉ុណ្ណោះ (មិនមែន Group)
        try:
            await bot.send_photo(owner, qr, parse_mode="HTML", reply_markup=kb,
                                 caption=f"🏧 <b>សំណើដកប្រាក់ #{wid}</b>\\n👤 {who}{uname}\\n🆔 <code>{uid}</code>\\n"
                                         f"💵 ចំនួនដក: ${cents / 100:.2f}\\n➖ សេវា {WD_FEE_PCT}%: ${fee / 100:.2f}\\n"
                                         f"💰 <b>ត្រូវផ្ទេរ: ${net / 100:.2f}</b>\\n\\n📷 QR ខាងលើ — សូមផ្ទេរ <b>${net / 100:.2f}</b> រួចចុច «បានបង់ហើយ»")
            sent += 1
        except Exception:
            pass
    if not sent:
        await m.answer("⚠️ មិនអាចជូនដំណឹងដល់ Owner បានទេ សូមទាក់ទង Owner ផ្ទាល់")


@router.callback_query(F.data.startswith("wd:"))
async def wd_decide(c: CallbackQuery, bot: Bot):
    if c.from_user.id not in OWNERS:
        return await c.answer("⛔ សម្រាប់ Owner ប៉ុណ្ណោះ", show_alert=True)
    _, status, wid = c.data.split(":")
    res = await db.finish_withdraw(int(wid), status, c.from_user.id)
    if not res:
        return await c.answer("សំណើនេះដំណើរការរួចហើយ", show_alert=True)
    uid, cents, fee = res
    net = cents - fee
    ok = status == "paid"
    await c.answer("✅ រួចរាល់" if ok else "❌ បានបដិសេធ និងសងលុយវិញ")
    try:
        await c.message.edit_caption(caption=(c.message.caption or "") +
                                     f"\\n\\n{'✅ បានបង់ហើយ' if ok else '❌ បានបដិសេធ (សងលុយវិញ)'}", reply_markup=None)
    except Exception:
        pass
    if ok:
        note = (f"✅ សំណើដក (#{wid}) ត្រូវបានបង់ជូនហើយ\\n"
                f"💵 ${cents / 100:.2f} − សេវា ${fee / 100:.2f} = <b>${net / 100:.2f}</b>")
    else:
        note = f"❌ សំណើដក ${cents / 100:.2f} (#{wid}) ត្រូវបានបដិសេធ ហើយសងចូល Balance វិញពេញចំនួន"
    try:
        await bot.send_message(uid, note, parse_mode="HTML")
    except Exception:
        pass


@router.callback_query(F.data == "ad:wd:his")
async def wd_history(c: CallbackQuery):
    if not _wd_allowed(c.from_user.id):
        return await c.answer("⛔", show_alert=True)
    await c.answer()
    ic = {"pending": "⏳", "paid": "✅", "rejected": "❌"}
    rows = await db.fetch("SELECT id,amount_cents,status,created,COALESCE(net_cents,amount_cents) FROM withdrawals WHERE user_id=? "
                          "ORDER BY id DESC LIMIT 10", (c.from_user.id,))
    body = "\\n".join(f"{ic.get(s, '•')} #{i} • ${a / 100:.2f} → ទទួល ${n / 100:.2f} • {time.strftime('%d/%m %H:%M', time.localtime(t))}"
                     for i, a, s, t, n in rows) or "គ្មានទិន្នន័យ"
    await show(c, "📜 <b>ប្រវត្តិដកប្រាក់</b>\\n\\n" + body, ik([back("ad:wd", "⬅️ ដកប្រាក់")]))


# ================= វិធីទូទាត់ ABA / Bakong (Owner ប៉ុណ្ណោះ — prefix ad:bk) =================
# ABA និង Bakong មាន API Key + URL Website ដាច់ដោយឡែកពីគ្នា (បើមិនកំណត់ -> ប្រើ Key ទូទៅ 🔑 API Key / .env)
TITLE = {"aba": "ABA PAY WAY", "bakong": "BAKONG"}
ICON = {"aba": "💳", "bakong": "🏦"}
CHK_LABEL = {200: "✅ ដំណើរការ", 401: "❌ Key មិនត្រឹមត្រូវ", 403: "❌ Key មិនត្រឹមត្រូវ", 0: "⚠️ ភ្ជាប់មិនបាន"}


def sbtn(text, data, style=None):
    """ប៊ូតុងមានពណ៌ (primary/success/danger) បើ aiogram ថ្មីគាំទ្រ field style — បើមិនគាំទ្រ ប្រើប៊ូតុងធម្មតា"""
    if style and "style" in Btn.model_fields:
        return Btn(text=text, callback_data=data, style=style)
    return Btn(text=text, callback_data=data)


def _cfg_view(m):
    """ទំព័រ Setting Payment របស់ ABA / Bakong"""
    on = khqr.enabled(m)
    key = db.api_key(m)
    src = "" if db.method_key(m) else " <i>(ប្រើ Key ទូទៅ)</i>" if key else ""
    text = (f"{ICON[m]} <b>Setting Payment {TITLE[m]}</b>\\n━━━━━━━━━━━━━━━\\n"
            "សូមទំនាក់ទំនងយើងដើម្បីទទួលបាន API Key\\n👤 Telegram : @MOV_SAMOUN\\n━━━━━━━━━━━━━━━\\n"
            f"🔑 API Key បច្ចុប្បន្ន៖\\n<code>{html.escape(db.mask(key))}</code>{src}")
    if m == "bakong":
        text += ("\\n━━━━━━━━━━━━━━━\\n👤 Username ID Bakong៖\\n"
                 f"<code>{html.escape(db.get_setting('bakong_username') or '(មិនទាន់កំណត់)')}</code>")
    r1 = [sbtn("🔑 ប្តូរ API Key", f"ad:bk:key:{m}", "primary")]
    rows = [r1]
    if m == "bakong":
        rows.append([sbtn("👤 ប្តូរ Username ID Bakong", "ad:bk:uid", "primary")])
    rows.append([sbtn("🔍 ពិនិត្យ API", f"ad:bk:chk:{m}", "primary"),
                 sbtn(("🔕 បិទ " if on else "🔔 បើក ") + ("Bakong" if m == "bakong" else "ABA PAY"),
                      f"ad:bk:t:{m}:cfg", "danger" if on else "success")])
    rows.append([sbtn("↩️ Back", "ad:home", "danger")])
    return text, ik(rows)


@router.callback_query(F.data.regexp(r"^ad:bk:cfg:(aba|bakong)$"))
async def bk_cfg(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await c.answer()
    await show(c, *_cfg_view(c.data.split(":")[3]))


@router.callback_query(F.data.regexp(r"^ad:bk:t:(aba|bakong):cfg$"))
async def bk_toggle(c: CallbackQuery):
    parts = c.data.split(":")
    m = parts[3]
    await db.set_setting(f"pay_{m}", "0" if khqr.enabled(m) else None)
    await c.answer((" បានបើក " if khqr.enabled(m) else " បានបិទ ") + khqr.LABEL[m])
    await show(c, *_cfg_view(m))


@router.callback_query(F.data.regexp(r"^ad:bk:chk:(aba|bakong)$"))
async def bk_check(c: CallbackQuery):
    m = c.data.split(":")[3]
    key = db.api_key(m)
    if not key:
        return await c.answer("មិនទាន់កំណត់ API Key", show_alert=True)
    await c.answer("កំពុងពិនិត្យ…")
    st = await khqr.check_key(key, m)
    text, kb = _cfg_view(m)
    await show(c, text + f"\\n\\n🔍 ស្ថានភាព API: {CHK_LABEL.get(st, f'⚠️ code {st}')}", kb)


# ---- ប្តូរ API Key ----
@router.callback_query(F.data.regexp(r"^ad:bk:key:(aba|bakong)$"))
async def bk_key_ask(c: CallbackQuery, state: FSMContext):
    if c.message.chat.type != "private":
        return await c.answer("⛔ ប្រើក្នុង Chat ឯកជនជាមួយ Bot ប៉ុណ្ណោះ", show_alert=True)
    m = c.data.split(":")[3]
    await c.answer()
    await state.set_state(PayKey.key)
    await state.update_data(pay=m)
    await show(c, f"🔑 សូមផ្ញើ API Key <b>{TITLE[m]}</b> ថ្មី។ សារដែលមាន Key នឹងត្រូវលុបភ្លាមៗ។",
               ik([[Btn(text="បោះបង់", callback_data=f"ad:bk:cfg:{m}")]]))


@router.message(PayKey.key)
async def bk_key_value(m: Message, state: FSMContext):
    pay = (await state.get_data()).get("pay", "aba")
    key = (m.text or "").strip()
    try:
        await m.delete()
    except Exception:
        pass
    cancel = ik([[Btn(text="បោះបង់", callback_data=f"ad:bk:cfg:{pay}")]])
    if len(key) < 8 or any(ch.isspace() for ch in key):
        return await m.answer("❌ Key មិនត្រឹមត្រូវ សូមផ្ញើម្តងទៀត", reply_markup=cancel)
    st = await khqr.check_key(key, pay)
    if st == 200:
        await db.set_method_key(pay, key)
        await state.clear()
        return await m.answer(f"✅ បានរក្សាទុក API Key {TITLE[pay]}: <code>{db.mask(key)}</code>", parse_mode="HTML",
                              reply_markup=ik([back(f"ad:bk:cfg:{pay}", f"⬅️ Setting {TITLE[pay].title()}")]))
    if st in (401, 403):
        return await m.answer("❌ API Key មិនត្រឹមត្រូវ (INVALID_API_KEY) សូមផ្ញើម្តងទៀត", reply_markup=cancel)
    await m.answer(f"⚠️ មិនអាចផ្ទៀងផ្ទាត់បាន (code {st}) មិនបានរក្សាទុកទេ សូមព្យាយាមម្តងទៀត", reply_markup=cancel)


# ---- URL Website: មិនបង្ហាញ/មិនអនុញ្ញាតឱ្យកែតាម Bot ទៀតទេ (ដំណើរការទូទាត់នៅប្រើ URL ដដែល) ----
@router.callback_query(F.data.regexp(r"^ad:bk:url:(aba|bakong)$"))
async def bk_url_hidden(c: CallbackQuery):
    await c.answer("សូមទំនាក់ទំនង @MOV_SAMOUN", show_alert=True)


# ---- ប្តូរ Username ID Bakong ----
@router.callback_query(F.data == "ad:bk:uid")
async def bk_uid_ask(c: CallbackQuery, state: FSMContext):
    await c.answer()
    await state.set_state(PayBkUser.name)
    await show(c, "👤 សូមផ្ញើ Username ID Bakong ថ្មី (ឧ. <code>name@bank</code>)\\nផ្ញើ <code>-</code> ដើម្បីលុប",
               ik([[Btn(text="បោះបង់", callback_data="ad:bk:cfg:bakong")]]))


@router.message(PayBkUser.name)
async def bk_uid_value(m: Message, state: FSMContext):
    v = (m.text or "").strip()
    if not v or len(v) > 100 or any(ch.isspace() for ch in v):
        return await m.answer("❌ Username ID មិនត្រឹមត្រូវ សូមផ្ញើម្តងទៀត",
                              reply_markup=ik([[Btn(text="បោះបង់", callback_data="ad:bk:cfg:bakong")]]))
    await db.set_setting("bakong_username", None if v == "-" else v)
    await state.clear()
    await m.answer("✅ បានរក្សាទុក Username ID Bakong", reply_markup=ik([back("ad:bk:cfg:bakong", "⬅️ Setting Bakong")]))

''')[1:-1],

    "ui.py": ('''
"""Premium Emoji ស្វ័យប្រវត្តិលើ "ប៊ូតុង" និង "អត្ថបទ" ទាំងអស់

Admin កំណត់ម្តងគត់: emoji ធម្មតា (ឧ. 👤) -> Premium Emoji ID  (Admin Panel -> ✨ Premium Emoji)
បន្ទាប់មក Request Middleware នេះជំនួសដោយស្វ័យប្រវត្តិលើគ្រប់សារដែល Bot ផ្ញើ:
  - ប៊ូតុង (Inline + Menu): emoji នៅដើមអត្ថបទ -> icon_custom_emoji_id
  - អត្ថបទ/Caption: emoji ក្នុងអត្ថបទ -> custom_emoji entity (ឬ <tg-emoji> បើ parse_mode=HTML)
បើ Telegram បដិសេធ (ឧ. ម្ចាស់ Bot គ្មាន Premium) -> ផ្ញើម្តងទៀតដោយគ្មាន Premium (emoji ធម្មតា)
"""
import re, json, logging
from aiogram import F
from aiogram.client.session.middlewares.base import BaseRequestMiddleware
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import (InlineKeyboardMarkup, ReplyKeyboardMarkup, MessageEntity)
import db

log = logging.getLogger("ui")
KEY = "emoji_map"
FE0F = "\\ufe0f"

# emoji ដែល Bot ប្រើ (បង្ហាញក្នុងបញ្ជី Admin)
KNOWN = list("👋👤💰🛒📋🔎💬💡🛠💵💳🧾💎🎮👥👛📦📊📢🔑💾🖼📷📝📌📃🏷"
             "✅❌⚠⛔🚫⏳⌛⏱🕒🔄🔍👀👁✨➕➖✏✍🗑⬅➡")


def norm(s):
    return s.replace(FE0F, "")


# ---------- mapping (រក្សាក្នុង DB settings) ----------
_cache = {"raw": None, "map": {}, "rx": None}


def get_map():
    raw = db.get_setting(KEY)
    if raw != _cache["raw"]:
        try:
            mp = {norm(k): v for k, v in json.loads(raw or "{}").items() if v}
        except Exception:
            mp = {}
        _cache.update(raw=raw, map=mp)
        _cache["rx"] = (re.compile("(?:" + "|".join(re.escape(k) for k in
                        sorted(mp, key=len, reverse=True)) + ")" + FE0F + "?") if mp else None)
    return _cache["map"]


async def set_mapping(char, emoji_id):
    mp = dict(get_map())
    if emoji_id:
        mp[norm(char)] = emoji_id
    else:
        mp.pop(norm(char), None)
    await db.set_setting(KEY, json.dumps(mp, ensure_ascii=False))


# ---------- filter សម្រាប់ប៊ូតុង Menu (ទទួលទាំងមាន/គ្មាន emoji នៅដើម) ----------
def btn(label):
    head, _, rest = label.partition(" ")
    ok = rest and not any(c.isalnum() for c in head)
    return F.text.in_({label, rest} if ok else {label})


# ---------- បំលែងប៊ូតុង ----------
def _lead(text, mp):
    for k in sorted(mp, key=len, reverse=True):
        if text.startswith(k):
            rest = text[len(k):].lstrip(FE0F).lstrip()
            return mp[k], rest
    return None, text


def _fix_button(b, mp):
    if getattr(b, "icon_custom_emoji_id", None):
        return b
    eid, rest = _lead(b.text or "", mp)
    if not eid or not rest:                   # មិនឱ្យអត្ថបទប៊ូតុងទទេ
        return b
    return b.model_copy(update={"text": rest, "icon_custom_emoji_id": eid})


def _fix_markup(mk, mp):
    if isinstance(mk, InlineKeyboardMarkup):
        return mk.model_copy(update={"inline_keyboard":
                             [[_fix_button(b, mp) for b in row] for row in mk.inline_keyboard]})
    if isinstance(mk, ReplyKeyboardMarkup):
        return mk.model_copy(update={"keyboard":
                             [[_fix_button(b, mp) for b in row] for row in mk.keyboard]})
    return mk


# ---------- បំលែងអត្ថបទ ----------
def _u16(s):
    return len(s.encode("utf-16-le")) // 2


def _html(text, rx, mp):
    out, depth = [], 0
    for part in re.split(r"(<[^>]*>)", text):
        if len(part) > 1 and part[0] == "<" and part[-1] == ">":
            m = re.match(r"</?\\s*([A-Za-z-]+)", part)
            if m and m.group(1).lower() in ("code", "pre", "tg-emoji"):
                depth += -1 if part.startswith("</") else 1
            out.append(part)
        elif depth > 0:
            out.append(part)
        else:
            out.append(rx.sub(lambda x: f'<tg-emoji emoji-id="{mp[norm(x.group(0))]}">'
                                        f'{x.group(0)}</tg-emoji>', part))
    return "".join(out)


def _fix_text(method, tf, ef, rx, mp):
    text = getattr(method, tf, None)
    if not text or not rx.search(text):
        return {}
    pm = getattr(method, "parse_mode", None)
    if pm == "HTML":
        return {tf: _html(text, rx, mp)}
    if isinstance(pm, str):                   # Markdown ផ្សេងៗ: មិនប៉ះ
        return {}
    ents = list(getattr(method, ef, None) or [])
    for x in rx.finditer(text):
        ents.append(MessageEntity(type="custom_emoji", offset=_u16(text[:x.start()]),
                                  length=_u16(x.group(0)), custom_emoji_id=mp[norm(x.group(0))]))
    return {ef: ents}


def transform(method):
    mp = get_map()
    if not mp:
        return None
    rx, upd = _cache["rx"], {}
    mk = getattr(method, "reply_markup", None)
    if mk is not None:
        new = _fix_markup(mk, mp)
        if new is not mk:
            upd["reply_markup"] = new
    for tf, ef in (("text", "entities"), ("caption", "caption_entities")):
        if hasattr(method, tf) and hasattr(method, ef):
            upd.update(_fix_text(method, tf, ef, rx, mp))
    changed = {k: v for k, v in upd.items() if v is not getattr(method, k, None)}
    return method.model_copy(update=changed) if changed else None


class PremiumEmojiMiddleware(BaseRequestMiddleware):
    async def __call__(self, make_request, bot, method):
        new = None
        try:
            new = transform(method)
        except Exception as e:
            log.warning("emoji transform failed: %s", e)
        if new is not None:
            try:
                return await make_request(bot, new)
            except TelegramBadRequest as e:
                log.warning("premium emoji rejected -> fallback to plain: %s", e)
        return await make_request(bot, method)

''')[1:-1],

    ".env.example": ('''
BOT_TOKEN=123456:ABC
# KHQR_API_KEY=sk_your_key   (ជម្រើស - ឬកំណត់តាម Admin Panel → 🔑 API Key)
# KHQR_API_BASE=https://khqrpay.site
ADMIN_IDS=111111111,222222222
# ADMIN_GROUP_ID=-1001234567890   (ជម្រើស - Admin អាចដាក់តាម Admin Panel → 📣 Group/Channel ក្រោយ)
ADMIN_CONTACT=@your_admin
DB_PATH=bot.db

''')[1:-1],

    "ban.py": ('''
from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery
import db
from config import ADMINS

TEXT = "⛔ គណនីរបស់អ្នកត្រូវបានហាមឃាត់\\n📞 សូមទាក់ទង Admin"


class BanMiddleware(BaseMiddleware):
    async def __call__(self, handler, event, data):
        u = getattr(event, "from_user", None)
        if u and u.id not in ADMINS and db.is_banned(u.id):
            if isinstance(event, CallbackQuery):
                await event.answer(TEXT, show_alert=True)
            else:
                await event.answer(TEXT)
            return None
        return await handler(event, data)

''')[1:-1],

    "orders.py": ('''
import re, time, html, asyncio, logging, aiohttp, db, deposit, khqr, premium_emoji, ui
from style import SEP, card
from aiogram import Router, F, Bot
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.types import (Message, CallbackQuery, BufferedInputFile,
                           InlineKeyboardMarkup, InlineKeyboardButton)
from config import ADMIN_GROUP_ID, ADMINS, OWNERS, DEPOSIT_TTL, GRACE_SEC

log = logging.getLogger("orders")
router = Router()


class Buy(StatesGroup):
    username = State()
    confirm = State()


def pkg_button(robux, price, emoji_id, prefix=""):
    extra = {"icon_custom_emoji_id": emoji_id} if emoji_id else {}
    label = f"{robux} RB — ${price / 100:.2f}"
    return InlineKeyboardButton(text=f"{prefix} {label}" if prefix else label,
                                callback_data=f"buy:{robux}", **extra)


async def roblox_lookup(name):
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as s:
        async with s.post("https://users.roblox.com/v1/usernames/users",
                          json={"usernames": [name], "excludeBannedUsers": True}) as r:
            if r.status != 200:
                raise RuntimeError(f"roblox api {r.status}")
            data = (await r.json()).get("data", [])
            return data[0] if data else None


async def roblox_avatar(user_id):
    """Return headshot URL or None (never raises)."""
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8)) as s:
            async with s.get("https://thumbnails.roblox.com/v1/users/avatar-headshot",
                             params={"userIds": user_id, "size": "150x150",
                                     "format": "Png"}) as r:
                if r.status != 200:
                    return None
                d = (await r.json()).get("data", [])
                if d and d[0].get("state") == "Completed":
                    return d[0].get("imageUrl")
    except Exception as e:
        log.info("avatar fetch failed: %s", e)
    return None


@router.message(ui.btn("🛒 បញ្ជាទិញសេវា"))
async def packages(m: Message, state: FSMContext, bot: Bot):
    await state.clear()
    pk = await db.get_packages()
    if not pk:
        return await m.answer("❌ មិនទាន់មាន Package")

    # ទាញ/ផ្ទៀងផ្ទាត់ Premium Emoji ស្វ័យប្រវត្តិតាម ID (cache ក្នុង memory)
    ids = [e for _, _, e in pk if e]
    good = set(ids)                       # បើ API មានបញ្ហា សាកប្រើតាមដើមសិន
    if ids:
        try:
            good = {i for i, v in (await premium_emoji.resolve(bot, ids)).items() if v}
        except Exception as e:
            log.warning("emoji resolve failed: %s", e)

    def build(icons):
        rows = []
        for r, p, e in pk:
            if icons and e and e in good:
                rows.append([pkg_button(r, p, e)])
            else:                          # fallback: emoji ធម្មតា ឬគ្មាន
                rows.append([pkg_button(r, p, None, premium_emoji.char(e) if e else "")])
        return InlineKeyboardMarkup(inline_keyboard=rows)

    head = card("🛒 Package Robux", "👇 ចុចលើ Package ដែលអ្នកចង់ទិញ", foot="⚡ ដំណើរការលឿន • សុវត្ថិភាព")
    try:
        await m.answer(head, parse_mode="HTML", reply_markup=build(True))
    except TelegramBadRequest as e:       # Telegram មិនទទួល icon -> ផ្ញើដោយគ្មាន icon
        log.warning("premium icons rejected, fallback: %s", e)
        await m.answer(head, parse_mode="HTML", reply_markup=build(False))


@router.callback_query(F.data.startswith("buy:"))
async def pick(c: CallbackQuery, state: FSMContext):
    await c.answer()
    robux = int(c.data.split(":")[1])
    if robux not in {r for r, _, _ in await db.get_packages()}:
        return await c.message.answer("❌ Package នេះលែងមានហើយ")
    await state.update_data(robux=robux)
    await state.set_state(Buy.username)
    await c.message.answer(card("👤 Roblox Username", "✍️ សូមផ្ញើ Username Roblox របស់អ្នក"),
                           parse_mode="HTML")


@router.message(Buy.username)
async def got_username(m: Message, state: FSMContext, bot: Bot):
    rbx = (m.text or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_]{3,20}", rbx):
        return await m.answer("❌ Username មិនត្រឹមត្រូវ សូមផ្ញើម្តងទៀត")
    try:
        u = await roblox_lookup(rbx)
    except Exception as e:
        log.warning("roblox lookup failed: %s", e)
        return await m.answer("❌ មិនអាចផ្ទៀងផ្ទាត់ Username បានឥឡូវ សូមព្យាយាមម្តងទៀត")
    if not u:
        return await m.answer("❌ រកមិនឃើញ Username នេះ សូមផ្ញើម្តងទៀត")
    rbx = u["name"]
    display = u.get("displayName") or rbx
    robux = (await state.get_data()).get("robux")
    await state.clear()   # ទិន្នន័យទុកក្នុងប៊ូតុង មិនពឹងលើ memory ទេ

    caption = card("🔎 រកឃើញគណនី Roblox",
                   f"👤 Username៖ <code>{html.escape(rbx)}</code>",
                   f"🏷 Display name៖ {html.escape(display)}",
                   f"💎 Package៖ <b>{robux} RB</b>")
    # រូប/ព័ត៌មាន ផ្ញើដោយឡែក (គ្មានប៊ូតុង) រួចផ្ញើសារតូចមួយដែលមានប៊ូតុង
    # -> ប៊ូតុងនៅខាងក្រោមបំផុតជានិច្ច មិនត្រូវរូបធំបាំងបាត់
    img = await roblox_avatar(u["id"])
    sent = False
    if img:
        try:
            await m.answer_photo(img, caption=caption, parse_mode="HTML")
            sent = True
        except Exception as e:
            log.info("send photo failed: %s", e)
    if not sent:
        await m.answer(caption, parse_mode="HTML")
    # ផ្ទៀងផ្ទាត់ជោគជ័យ -> បន្តទៅជ្រើសរបៀបទូទាត់ដោយស្វ័យប្រវត្តិ (មិនបាច់ចុចបញ្ជាក់)
    await send_pay_choice(m, m.from_user.id, robux, rbx, can_change=True)


@router.callback_query(F.data.startswith("cfm:n:"))
async def confirm_no(c: CallbackQuery, state: FSMContext):
    await c.answer()
    try:
        await c.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    await state.update_data(robux=int(c.data.split(":")[2]))
    await state.set_state(Buy.username)
    await c.message.answer(card("✏️ ប្តូរ Username", "✍️ សូមផ្ញើ Roblox Username ត្រឹមត្រូវម្តងទៀត"),
                           parse_mode="HTML")


_busy: set = set()            # ការពារចុចពីរដង
_polling: set = set()
NAME_RE = r"[A-Za-z0-9_]{3,20}"


def _parse(data, n):
    """pay:bal:800:name -> (800, 'name')"""
    parts = data.split(":", n)
    return int(parts[2]), parts[3] if len(parts) > 3 else None


async def notify_admin(bot, oid, uid, rbx, robux, price, method):
    """ជូនដំណឹង Order ថ្មីទៅអ្នកលក់ Package នោះតែម្នាក់ (DM)"""
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ Done", callback_data=f"adm:done:{oid}"),
        InlineKeyboardButton(text="❌ Reject", callback_data=f"adm:rejected:{oid}")]])
    text = card(f"🆕 Order #{oid} · {method}",
                f"👤 User៖ <a href=\\"tg://user?id={uid}\\">{uid}</a>",
                f"🎮 Roblox៖ <code>{html.escape(rbx)}</code>",
                f"💎 Package៖ <b>{robux} RB</b>",
                f"💵 តម្លៃ៖ <b>${price / 100:.2f}</b>")
    # ជូនដំណឹងតែអ្នកលក់ Package នោះប៉ុណ្ណោះ (បើ Package មិនមានអ្នកលក់ → Owner)
    sr = await db.fetch("SELECT seller_id FROM orders WHERE id=?", (oid,))
    seller = sr[0][0] if sr else None
    targets = [seller] if seller else sorted(OWNERS)

    async def send(chat_id):
        try:
            await bot.send_message(chat_id, text, parse_mode="HTML", reply_markup=kb)
        except Exception as e:      # Admin ដែលមិនទាន់ /start Bot ទទួល DM មិនបាន
            log.warning("cannot notify %s: %s", chat_id, e)

    await asyncio.gather(*(send(t) for t in targets if t))


async def _drop_buttons(m):
    try:
        await m.edit_reply_markup(reply_markup=None)
    except Exception:
        pass


# ---------- ជំហាន ៣: ជ្រើសរបៀបទូទាត់ ----------
async def send_pay_choice(m, uid, robux, rbx, can_change=False):
    price = {r: p for r, p, _ in await db.get_packages()}.get(robux)
    if price is None:
        return await m.answer("❌ Package នេះលែងមានហើយ")
    rows = await db.fetch("SELECT balance_cents FROM users WHERE id=?", (uid,))
    bal = rows[0][0] if rows else 0
    kb_rows = [
        [InlineKeyboardButton(text=f"💵 ប្រើលុយក្នុងគណនី (${bal / 100:.2f})",
                              callback_data=f"pay:bal:{robux}:{rbx}")],
    ]
    if khqr.enabled("aba"):
        kb_rows.append([InlineKeyboardButton(text="💳 បង់ភ្លាមៗតាម ABA KHQR",
                                             callback_data=f"pay:aba:{robux}:{rbx}")])
    if khqr.enabled("bakong"):
        kb_rows.append([InlineKeyboardButton(text="🏦 បង់ភ្លាមៗតាម Bakong KHQR",
                                             callback_data=f"pay:bak:{robux}:{rbx}")])
    last = [InlineKeyboardButton(text="🚫 បោះបង់", callback_data="pay:x")]
    if can_change:
        last.insert(0, InlineKeyboardButton(text="✏️ ប្តូរ Username", callback_data=f"cfm:n:{robux}"))
    kb_rows.append(last)
    await m.answer(card("💳 ជ្រើសរបៀបទូទាត់",
                        f"💎 <b>{robux} RB</b> → <code>{html.escape(rbx)}</code>",
                        f"💵 តម្លៃ៖ <b>${price / 100:.2f}</b>",
                        f"💰 Balance របស់អ្នក៖ ${bal / 100:.2f}",
                        foot="👇 សូមជ្រើសរើសខាងក្រោម"),
                   parse_mode="HTML", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb_rows))


@router.callback_query(F.data.startswith("cfm:y:"))
async def confirm_yes(c: CallbackQuery, state: FSMContext):
    await c.answer()
    m = c.message
    try:
        robux, rbx = _parse(c.data, 3)
    except ValueError:
        return await m.answer("❌ ទិន្នន័យមិនត្រឹមត្រូវ សូមចាប់ផ្តើមម្តងទៀត")
    await state.clear()
    await _drop_buttons(m)
    if not rbx or not re.fullmatch(NAME_RE, rbx):
        return await m.answer("❌ Username មិនត្រឹមត្រូវ")
    await send_pay_choice(m, c.from_user.id, robux, rbx)


@router.callback_query(F.data == "pay:x")
async def pay_cancel(c: CallbackQuery):
    await c.answer("🚫 បានបោះបង់")
    await _drop_buttons(c.message)


# ---------- ជម្រើស ១: ប្រើលុយក្នុងគណនី ----------
@router.callback_query(F.data.startswith("pay:bal:"))
async def pay_balance(c: CallbackQuery, bot: Bot):
    await c.answer()
    m = c.message
    key = (m.chat.id, m.message_id)
    if key in _busy:
        return
    _busy.add(key)
    try:
        robux, rbx = _parse(c.data, 3)
        await _drop_buttons(m)
        if not rbx or not re.fullmatch(NAME_RE, rbx):
            return await m.answer("❌ Username មិនត្រឹមត្រូវ")
        price = {r: p for r, p, _ in await db.get_packages()}.get(robux)
        if price is None:
            return await m.answer("❌ Package នេះលែងមានហើយ")
        oid = await db.place_order(c.from_user.id, robux, price, rbx, time.time())
        if not oid:
            return await m.answer(card("❌ សមតុល្យមិនគ្រប់គ្រាន់",
                                       f"💵 ត្រូវការ៖ <b>${price / 100:.2f}</b>",
                                       foot="💰 សូមបញ្ចូលលុយ ឬជ្រើស «💳 បង់ភ្លាមៗតាម ABA» ពេលទិញម្តងទៀត"),
                                  parse_mode="HTML")
        await m.answer(card(f"✅ Order #{oid} ជោគជ័យ",
                            f"💎 <b>{robux} RB</b> → <code>{html.escape(rbx)}</code>",
                            f"💵 បានកាត់ Balance៖ ${price / 100:.2f}",
                            foot="⏳ សូមរង់ចាំ Admin ដំណើរការ"), parse_mode="HTML")
        await notify_admin(bot, oid, c.from_user.id, rbx, robux, price, "💵 Balance")
    finally:
        _busy.discard(key)


# ---------- ជម្រើស ២/៣: បង់ផ្ទាល់តាម ABA ឬ Bakong (KHQRPay) ----------
PAY_METHOD = {"aba": "aba", "bak": "bakong"}


@router.callback_query(F.data.regexp(r"^pay:(aba|bak):"))
async def pay_direct(c: CallbackQuery, bot: Bot):
    await c.answer()
    m = c.message
    method = PAY_METHOD[c.data.split(":")[1]]
    key = (m.chat.id, m.message_id)
    if key in _busy:
        return
    _busy.add(key)
    try:
        robux, rbx = _parse(c.data, 3)
        await _drop_buttons(m)
        if not rbx or not re.fullmatch(NAME_RE, rbx):
            return await m.answer("❌ Username មិនត្រឹមត្រូវ")
        price = {r: p for r, p, _ in await db.get_packages()}.get(robux)
        if price is None:
            return await m.answer("❌ Package នេះលែងមានហើយ")
        if not db.api_key(method):
            return await m.answer("❌ ប្រព័ន្ធបង់ប្រាក់មិនទាន់រួចរាល់ សូមទាក់ទង Admin")
        if not khqr.enabled(method):
            return await m.answer("❌ វិធីទូទាត់នេះបានបិទជាបណ្តោះអាសន្ន សូមជ្រើសវិធីផ្សេង")
        amount = f"{price / 100:.2f}"
        info, st, res = await khqr.create(method, amount)
        if not info:
            log.error("%s create failed: %s %s", method, st, str(res)[:500])
            return await m.answer("❌ " + khqr.err_text(st, res))

        tx_id, ttl = info["id"], info["ttl"]
        expires = time.time() + ttl
        await db.add_pay_order(tx_id, c.from_user.id, robux, price, rbx, expires, method)

        kb = deposit.link_markup(info)
        def build(line):
            return (f"💳 <b>{khqr.LABEL[method]}</b> · បង់ទិញ Robux\\n{deposit.SEP}\\n"
                    f"💎 <b>{robux} RB</b> → <code>{html.escape(rbx)}</code>\\n"
                    f"💵 ចំនួន៖ <b>${amount}</b>\\n"
                    f"🧾 Ref៖ <code>{html.escape(tx_id)}</code>\\n{deposit.SEP}\\n"
                    f"{line}\\n{deposit.SEP}\\n"
                    f"{deposit.pay_hint(kb)}\\n📦 បង់រួច Order នឹងបង្កើតស្វ័យប្រវត្តិ")
        timer = deposit.Timer(None, build, kb, ttl)
        caption = build(timer.running_line(ttl))
        timer.sent = await deposit.send_qr(m, await khqr.qr_image_bytes(info), caption, kb)
        timer.last = caption
        asyncio.create_task(poll_direct(bot, tx_id, expires, timer))
    finally:
        _busy.discard(key)


async def _complete_direct(bot, tx_id):
    mrow = await db.fetch("SELECT method FROM pay_orders WHERE tx_id=?", (tx_id,))
    method = (mrow[0][0] if mrow else None) or "aba"
    r = await db.fulfill_direct(tx_id, time.time())
    if not r:
        return
    oid, uid, robux, price, rbx = r
    try:
        await bot.send_message(uid, card("✅ ទទួលការបង់ប្រាក់ជោគជ័យ",
                                         f"🧾 Order៖ <b>#{oid}</b>",
                                         f"💎 <b>{robux} RB</b> → <code>{html.escape(rbx)}</code>",
                                         f"💵 ចំនួន៖ <b>${price / 100:.2f}</b>",
                                         foot="⏳ សូមរង់ចាំ Admin ដំណើរការ"), parse_mode="HTML")
    except Exception as e:
        log.warning("notify user failed: %s", e)
    await notify_admin(bot, oid, uid, rbx, robux, price, ("🏦 " if method == "bakong" else "💳 ") + khqr.LABEL.get(method, method))


async def _safe_paid(tx_id):
    try:
        return await deposit._is_paid(tx_id)
    except Exception as e:
        log.warning("poll error: %s", e)
        return False


async def poll_direct(bot, tx_id, expires, timer=None):
    if tx_id in _polling:
        return
    _polling.add(tx_id)
    try:
        while True:
            remaining = expires - time.time()
            if remaining <= 0:
                break
            if timer:
                await timer.tick(remaining)       # រាប់ថយក្រោយ
            await asyncio.sleep(min(4, remaining))
            if await _safe_paid(tx_id):
                if timer:
                    await timer.delete(deposit.PAID_LINE)
                return await _complete_direct(bot, tx_id)
        if await _safe_paid(tx_id):          # ឆែកចុងក្រោយមុនប្រកាសផុតកំណត់
            if timer:
                await timer.delete(deposit.PAID_LINE)
            return await _complete_direct(bot, tx_id)
        rows = await db.fetch("SELECT user_id FROM pay_orders WHERE tx_id=? AND status='pending'", (tx_id,))
        await db.run("UPDATE pay_orders SET status='expired' WHERE tx_id=? AND status='pending'", (tx_id,))
        if timer:
            await timer.finish(deposit.EXPIRED_LINE)
        end = time.time() + GRACE_SEC            # grace: អ្នកបង់ជិតផុតម៉ោង
        while time.time() < end:
            await asyncio.sleep(10)
            if await _safe_paid(tx_id):
                if timer:
                    await timer.delete()
                return await _complete_direct(bot, tx_id)
        if rows:
            try:
                await bot.send_message(rows[0][0], "⌛ QR ផុតកំណត់ហើយ សូមទិញម្តងទៀត")
            except Exception:
                pass
    finally:
        _polling.discard(tx_id)


async def resume_direct(bot):
    for tx, exp in await db.fetch("SELECT tx_id,expires_at FROM pay_orders WHERE status='pending'"):
        asyncio.create_task(poll_direct(bot, tx, exp))


@router.callback_query(F.data.startswith("adm:"))
async def admin_action(c: CallbackQuery, bot: Bot):
    if c.from_user.id not in ADMINS:
        return await c.answer("⛔ សម្រាប់ Admin ប៉ុណ្ណោះ", show_alert=True)
    _, status, oid = c.data.split(":")
    sr = await db.fetch("SELECT seller_id FROM orders WHERE id=?", (int(oid),))
    owner_of = sr[0][0] if sr else None
    allowed = (c.from_user.id == owner_of) if owner_of else (c.from_user.id in OWNERS)
    if not allowed:
        return await c.answer("⛔ Order នេះជារបស់អ្នកលក់ផ្សេង", show_alert=True)
    res = await db.finish_order(int(oid), status)
    if not res:
        return await c.answer("Order នេះដំណើរការរួចហើយ", show_alert=True)
    uid, price, seller = res
    msg = (card(f"🎉 Order #{oid} បញ្ចប់ហើយ", "💎 Robux ត្រូវបានផ្ញើជូនអ្នក", foot="🙏 អរគុណដែលបានប្រើប្រាស់សេវា")
           if status == "done" else
           card(f"❌ Order #{oid} ត្រូវបានបដិសេធ", f"💵 ប្រាក់ ${price / 100:.2f} ត្រូវបានសងវិញ",
                foot="📞 សូមទាក់ទង Admin បើមានសំណួរ"))
    try:
        await bot.send_message(uid, msg, parse_mode="HTML")
    except Exception as e:
        log.warning("cannot notify user %s: %s", uid, e)
    if seller and seller != uid:       # ជូនដំណឹងអ្នកដាក់លក់ថាលុយចូលហើយ
        try:
            await bot.send_message(seller, card(f"💰 លក់បាន Order #{oid}",
                                                f"💵 +<b>${price / 100:.2f}</b> ចូល Balance របស់អ្នក"),
                                   parse_mode="HTML")
        except Exception as e:
            log.warning("cannot notify seller %s: %s", seller, e)
    await c.message.edit_text((c.message.text or "") + f"\\n\\n➡️ {status.upper()}")
    await c.answer()


@router.callback_query(F.data.startswith("cfm:"))
async def stale_confirm(c: CallbackQuery):
    await c.answer("⌛ ប៊ូតុងនេះផុតកំណត់ សូមចុច 🛒 បញ្ជាទិញសេវា ម្តងទៀត", show_alert=True)

''')[1:-1],

    "tracking.py": ('''
import time, html, db, ui
from style import THIN, card
from aiogram import Router, F
from aiogram.types import (Message, CallbackQuery,
                           InlineKeyboardMarkup, InlineKeyboardButton)

router = Router()
STATUS = {"pending": "⏳ កំពុងរង់ចាំ", "done": "✅ បានបញ្ចប់", "rejected": "❌ បដិសេធ (សងលុយវិញ)"}


def fmt_time(ts):
    return time.strftime("%d/%m/%Y %H:%M", time.localtime(ts))


@router.message(ui.btn("📋 ប្រវត្តិការបញ្ជាទិញ"))
async def history(m: Message):
    rows = await db.fetch(
        "SELECT id,robux,price_cents,roblox_user,status,created FROM orders "
        "WHERE user_id=? ORDER BY id DESC LIMIT 10", (m.from_user.id,))
    if not rows:
        return await m.answer("📋 អ្នកមិនទាន់មានការបញ្ជាទិញទេ")
    lines = [f"🧾 <b>#{i}</b>  💎 {r} RB  💵 ${p / 100:.2f}\\n"
             f"🎮 <code>{html.escape(u)}</code>\\n"
             f"{STATUS[s]}  🕒 {fmt_time(t)}" for i, r, p, u, s, t in rows]
    await m.answer(card("📋 ប្រវត្តិការបញ្ជាទិញ", f"\\n{THIN}\\n".join(lines),
                        foot="📌 បង្ហាញ ១០ Order ចុងក្រោយ"), parse_mode="HTML")


@router.message(ui.btn("🔎 តាមដានការបញ្ជាទិញ"))
async def track_menu(m: Message):
    rows = await db.fetch(
        "SELECT id,robux,status FROM orders WHERE user_id=? "
        "ORDER BY (status='pending') DESC, id DESC LIMIT 5", (m.from_user.id,))
    if not rows:
        return await m.answer("🔎 អ្នកមិនទាន់មានការបញ្ជាទិញទេ")
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(
        text=f"#{i} • {r} RB • {STATUS[s]}", callback_data=f"track:{i}")] for i, r, s in rows])
    await m.answer(card("🔎 តាមដានការបញ្ជាទិញ", "👇 ជ្រើស Order ដែលចង់តាមដាន"),
                   parse_mode="HTML", reply_markup=kb)


@router.callback_query(F.data.startswith("track:"))
async def track_one(c: CallbackQuery):
    oid = int(c.data.split(":")[1])
    rows = await db.fetch(
        "SELECT robux,price_cents,roblox_user,status,created FROM orders "
        "WHERE id=? AND user_id=?", (oid, c.from_user.id))
    if not rows:
        return await c.answer("រកមិនឃើញ Order", show_alert=True)
    r, p, u, s, t = rows[0]
    await c.message.answer(card(f"🔎 Order #{oid}",
                                f"💎 Package៖ <b>{r} RB</b>",
                                f"💵 តម្លៃ៖ <b>${p / 100:.2f}</b>",
                                f"🎮 Roblox៖ <code>{html.escape(u)}</code>",
                                f"🕒 ពេលវេលា៖ {fmt_time(t)}",
                                foot=f"📌 {STATUS[s]}"), parse_mode="HTML")
    await c.answer()

''')[1:-1],

    "db.py": ('''
import sqlite3, threading, asyncio
from config import DB_PATH, API_KEY, ADMIN_GROUP_ID

_lock = threading.RLock()
_c = sqlite3.connect(DB_PATH, check_same_thread=False)

with _lock:
    _c.executescript("""
    CREATE TABLE IF NOT EXISTS users(
      id INTEGER PRIMARY KEY, balance_cents INTEGER NOT NULL DEFAULT 0);
    CREATE TABLE IF NOT EXISTS deposits(
      tx_id TEXT PRIMARY KEY, user_id INTEGER, amount_cents INTEGER,
      status TEXT DEFAULT 'pending', expires_at REAL);
    CREATE TABLE IF NOT EXISTS packages(
      robux INTEGER PRIMARY KEY, price_cents INTEGER, emoji_id TEXT);
    CREATE TABLE IF NOT EXISTS settings(
      key TEXT PRIMARY KEY, value TEXT);
    CREATE TABLE IF NOT EXISTS orders(
      id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER,
      robux INTEGER, price_cents INTEGER, roblox_user TEXT,
      status TEXT DEFAULT 'pending', created REAL);
    """)
    try:  # សម្រាប់ DB ចាស់ដែលមិនទាន់មាន emoji_id
        _c.execute("ALTER TABLE packages ADD COLUMN emoji_id TEXT")
    except sqlite3.OperationalError:
        pass
    # DB ចាស់ អាចខ្វះ column -> បន្ថែមស្វ័យប្រវត្តិ
    _cols = {r[1] for r in _c.execute("PRAGMA table_info(users)")}
    if "balance_cents" not in _cols:
        _c.execute("ALTER TABLE users ADD COLUMN balance_cents INTEGER NOT NULL DEFAULT 0")
    # DB ចាស់ -> បន្ថែម column ដែលខ្វះក្នុងគ្រប់តារាង (ដោះស្រាយ "no column named robux")
    _need = {
        "orders": {"user_id": "INTEGER", "robux": "INTEGER", "price_cents": "INTEGER",
                   "roblox_user": "TEXT", "status": "TEXT DEFAULT 'pending'", "created": "REAL"},
        "deposits": {"user_id": "INTEGER", "amount_cents": "INTEGER",
                     "status": "TEXT DEFAULT 'pending'", "expires_at": "REAL"},
        "packages": {"price_cents": "INTEGER", "emoji_id": "TEXT"},
    }
    for _t, _cl in _need.items():
        _have = {r[1] for r in _c.execute(f"PRAGMA table_info({_t})")}
        for _n, _ty in _cl.items():
            if _n not in _have:
                _c.execute(f"ALTER TABLE {_t} ADD COLUMN {_n} {_ty}")
    # seller_id = Admin/Owner ដែលដាក់លក់ Package (ទឹកប្រាក់ត្រូវចូល Balance របស់គាត់ពេល Order Done)
    for _t in ("packages", "orders"):
        if "seller_id" not in {r[1] for r in _c.execute(f"PRAGMA table_info({_t})")}:
            _c.execute(f"ALTER TABLE {_t} ADD COLUMN seller_id INTEGER")
    # គ្មាន Package លំនាំដើមទៀតទេ — Admin/Owner ជាអ្នកបញ្ចូលតាម Admin Panel → 📦 Package ទាំងអស់
    # លុប Package លំនាំដើមចាស់ (80/400/800) ដែល Bot ធ្លាប់ដាក់ឱ្យ (គ្មានអ្នកដាក់លក់ + តម្លៃដើម) ចេញពី DB ចាស់
    _c.execute("DELETE FROM packages WHERE seller_id IS NULL AND "
               "((robux=80 AND price_cents=100) OR (robux=400 AND price_cents=450) OR (robux=800 AND price_cents=880))")
    _c.commit()


def _exec(sql, args=()):
    with _lock:
        cur = _c.execute(sql, args)
        _c.commit()
        return cur


def _fetch(sql, args=()):
    with _lock:
        return _c.execute(sql, args).fetchall()


async def run(sql, args=()):
    return await asyncio.to_thread(_exec, sql, args)


async def fetch(sql, args=()):
    return await asyncio.to_thread(_fetch, sql, args)


async def get_packages():
    return await fetch("SELECT robux,price_cents,emoji_id FROM packages ORDER BY robux")


def _credit_once(tx_id):
    with _lock:
        try:
            cur = _c.execute("UPDATE deposits SET status='paid' "
                             "WHERE tx_id=? AND status IN ('pending','expired')", (tx_id,))
            if cur.rowcount != 1:
                _c.rollback()
                return None
            uid, cents = _c.execute("SELECT user_id,amount_cents FROM deposits WHERE tx_id=?",
                                    (tx_id,)).fetchone()
            _c.execute("INSERT OR IGNORE INTO users(id) VALUES(?)", (uid,))
            _c.execute("UPDATE users SET balance_cents=balance_cents+? WHERE id=?", (cents, uid))
            _c.commit()
            return uid
        except Exception:
            _c.rollback()
            raise


async def credit_once(tx_id):
    """បូក balance តែម្តងគត់ (atomic). return user_id បើជោគជ័យ"""
    return await asyncio.to_thread(_credit_once, tx_id)


def _place_order(uid, robux, price, rbx, now):
    with _lock:
        try:
            cur = _c.execute("UPDATE users SET balance_cents=balance_cents-? "
                             "WHERE id=? AND balance_cents>=?", (price, uid, price))
            if cur.rowcount != 1:
                _c.rollback()
                return None
            sr = _c.execute("SELECT seller_id FROM packages WHERE robux=?", (robux,)).fetchone()
            cur = _c.execute("INSERT INTO orders(user_id,robux,price_cents,roblox_user,created,seller_id) "
                             "VALUES(?,?,?,?,?,?)", (uid, robux, price, rbx, now, sr[0] if sr else None))
            _c.commit()
            return cur.lastrowid
        except Exception:
            _c.rollback()
            raise


async def place_order(uid, robux, price, rbx, now):
    return await asyncio.to_thread(_place_order, uid, robux, price, rbx, now)


def _finish_order(oid, status):
    with _lock:
        try:
            cur = _c.execute("UPDATE orders SET status=? WHERE id=? AND status='pending'",
                             (status, oid))
            if cur.rowcount != 1:
                _c.rollback()
                return None
            uid, price, seller = _c.execute("SELECT user_id,price_cents,seller_id FROM orders WHERE id=?",
                                            (oid,)).fetchone()
            if status == "rejected":
                _c.execute("UPDATE users SET balance_cents=balance_cents+? WHERE id=?", (price, uid))
                seller = None
            elif status == "done" and seller:      # លក់ជោគជ័យ -> លុយចូល Balance អ្នកដាក់លក់ (Admin/Owner)
                _c.execute("INSERT OR IGNORE INTO users(id) VALUES(?)", (seller,))
                _c.execute("UPDATE users SET balance_cents=balance_cents+? WHERE id=?", (price, seller))
            _c.commit()
            return uid, price, seller
        except Exception:
            _c.rollback()
            raise


async def finish_order(oid, status):
    """status = done | rejected. Reject = សងលុយអ្នកទិញវិញ; Done = បូកលុយឱ្យអ្នកដាក់លក់. return (uid, price, seller_id|None)"""
    return await asyncio.to_thread(_finish_order, oid, status)


SECRET_SETTINGS = ("api_key", "khqr_api_key", "khqr_api_key_aba", "khqr_api_key_bakong", "khqr_url_aba", "khqr_url_bakong")   # Key ដែលមិនត្រូវចែកឱ្យ Admin ធម្មតា


def backup_to(path, scrub=False):
    """scrub=True -> លុប Key សម្ងាត់ចេញពីឯកសារ Backup (មិនប៉ះ DB ពិត)"""
    import sqlite3 as s, os
    with _lock:
        if os.path.exists(path):
            os.remove(path)
        dst = s.connect(path)
        _c.backup(dst)
        if scrub:
            dst.execute(f"DELETE FROM settings WHERE key IN ({','.join('?' * len(SECRET_SETTINGS))})",
                        SECRET_SETTINGS)
            dst.commit()
        dst.close()


# ---------- បង់ផ្ទាល់តាម ABA (មិនឆ្លងកាត់ Balance) ----------
with _lock:
    _c.execute("""CREATE TABLE IF NOT EXISTS pay_orders(
      tx_id TEXT PRIMARY KEY, user_id INTEGER, robux INTEGER, price_cents INTEGER,
      roblox_user TEXT, status TEXT DEFAULT 'pending', expires_at REAL)""")
    _have = {r[1] for r in _c.execute("PRAGMA table_info(pay_orders)")}
    for _n, _ty in {"user_id": "INTEGER", "robux": "INTEGER", "price_cents": "INTEGER",
                    "roblox_user": "TEXT", "status": "TEXT DEFAULT 'pending'", "expires_at": "REAL"}.items():
        if _n not in _have:
            _c.execute(f"ALTER TABLE pay_orders ADD COLUMN {_n} {_ty}")
    _c.commit()


with _lock:                       # វិធីទូទាត់ (aba | bakong) សម្រាប់កត់ត្រា
    for _t in ("pay_orders", "deposits"):
        if "method" not in {r[1] for r in _c.execute(f"PRAGMA table_info({_t})")}:
            _c.execute(f"ALTER TABLE {_t} ADD COLUMN method TEXT DEFAULT 'aba'")
    _c.commit()


async def add_pay_order(tx_id, uid, robux, price, rbx, expires, method="aba"):
    await run("INSERT OR IGNORE INTO users(id) VALUES(?)", (uid,))
    await run("INSERT OR IGNORE INTO pay_orders(tx_id,user_id,robux,price_cents,roblox_user,expires_at,method) "
              "VALUES(?,?,?,?,?,?,?)", (tx_id, uid, robux, price, rbx, expires, method))


def _fulfill_direct(tx_id, now):
    """បានបង់ហើយ -> បង្កើត Order តែម្តងគត់ (atomic) return (oid,uid,robux,price,rbx)"""
    with _lock:
        try:
            cur = _c.execute("UPDATE pay_orders SET status='paid' "
                             "WHERE tx_id=? AND status IN ('pending','expired')", (tx_id,))
            if cur.rowcount != 1:
                _c.rollback()
                return None
            uid, robux, price, rbx = _c.execute(
                "SELECT user_id,robux,price_cents,roblox_user FROM pay_orders WHERE tx_id=?",
                (tx_id,)).fetchone()
            sr = _c.execute("SELECT seller_id FROM packages WHERE robux=?", (robux,)).fetchone()
            cur = _c.execute("INSERT INTO orders(user_id,robux,price_cents,roblox_user,created,seller_id) "
                             "VALUES(?,?,?,?,?,?)", (uid, robux, price, rbx, now, sr[0] if sr else None))
            _c.commit()
            return cur.lastrowid, uid, robux, price, rbx
        except Exception:
            _c.rollback()
            raise


async def fulfill_direct(tx_id, now):
    return await asyncio.to_thread(_fulfill_direct, tx_id, now)


# ---------- Settings (API Key កំណត់ពី Admin) ----------
_cache = {}


def load_settings():
    _cache.update(dict(_fetch("SELECT key,value FROM settings")))


def api_key(method=None):
    """Key របស់វិធីទូទាត់នីមួយៗ (aba | bakong) -> បើគ្មាន ប្រើ Key ទូទៅ (khqr_api_key) -> .env"""
    if method:
        k = _cache.get(f"khqr_api_key_{method}")
        if k:
            return k
    return _cache.get("khqr_api_key") or API_KEY


def group_id():
    """Group/Channel ទទួលដំណឹង: Admin កំណត់តាម Panel (DB) មុន បើគ្មានប្រើ ADMIN_GROUP_ID ក្នុង .env (0 = មិនទាន់កំណត់)"""
    v = _cache.get("admin_group_id")
    try:
        return int(v) if v else ADMIN_GROUP_ID
    except ValueError:
        return ADMIN_GROUP_ID


def method_key(method):
    """Key ដែលកំណត់ដាច់ដោយឡែកសម្រាប់ method (គ្មាន fallback)"""
    return _cache.get(f"khqr_api_key_{method}") or ""


async def set_method_key(method, value):
    await set_setting(f"khqr_api_key_{method}", value)


async def set_api_key(value):
    await run("INSERT INTO settings(key,value) VALUES('khqr_api_key',?) "
              "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (value,))
    _cache["khqr_api_key"] = value


def get_setting(key):
    return _cache.get(key)


async def set_setting(key, value):
    """value=None -> លុប"""
    if value is None:
        await run("DELETE FROM settings WHERE key=?", (key,))
        _cache.pop(key, None)
    else:
        await run("INSERT INTO settings(key,value) VALUES(?,?) "
                  "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))
        _cache[key] = value


def mask(key):
    return key[:4] + "…" + key[-4:] if key and len(key) > 10 else ("(មាន)" if key else "(មិនទាន់កំណត់)")


load_settings()


# ---------- Ban / Unban ----------
with _lock:
    try:
        _c.execute("ALTER TABLE users ADD COLUMN banned INTEGER NOT NULL DEFAULT 0")
        _c.commit()
    except sqlite3.OperationalError:
        pass

_banned = {r[0] for r in _fetch("SELECT id FROM users WHERE banned=1")}


def is_banned(uid):
    return uid in _banned


async def set_banned(uid, flag):
    await run("INSERT OR IGNORE INTO users(id) VALUES(?)", (uid,))
    await run("UPDATE users SET banned=? WHERE id=?", (1 if flag else 0, uid))
    (_banned.add if flag else _banned.discard)(uid)


async def banned_list():
    return [r[0] for r in await fetch("SELECT id FROM users WHERE banned=1 ORDER BY id")]


# ---------- Admins (បន្ថែម/លុបតាម Bot) ----------
import config as _cfg

with _lock:
    _c.execute("CREATE TABLE IF NOT EXISTS admins(id INTEGER PRIMARY KEY, added_by INTEGER, added REAL)")
    _c.commit()

_cfg.ADMINS.update(r[0] for r in _fetch("SELECT id FROM admins"))   # ផ្ទុក Admin ដែលបានបន្ថែមពីមុន


async def add_admin(uid, by):
    await run("INSERT OR IGNORE INTO admins(id,added_by,added) VALUES(?,?,strftime('%s','now'))", (uid, by))
    _cfg.ADMINS.add(uid)


async def del_admin(uid):
    """លុបបានតែ Admin ដែលបន្ថែមតាម Bot (Owner ក្នុង .env លុបមិនបាន)"""
    if uid in _cfg.OWNERS:
        return False
    await run("DELETE FROM admins WHERE id=?", (uid,))
    _cfg.ADMINS.discard(uid)
    return True


async def admin_rows():
    return await fetch("SELECT id,added_by FROM admins ORDER BY added")


# ---------- ដកប្រាក់ (Admin ដែល Owner តែងតាំង) ----------
with _lock:
    _c.execute("""CREATE TABLE IF NOT EXISTS admin_qr(user_id INTEGER PRIMARY KEY, file_id TEXT, saved REAL)""")
    _c.execute("""CREATE TABLE IF NOT EXISTS withdrawals(
      id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, amount_cents INTEGER,
      qr_file_id TEXT, status TEXT DEFAULT 'pending', created REAL, decided_by INTEGER)""")
    _have = {r[1] for r in _c.execute("PRAGMA table_info(withdrawals)")}
    for _n in ("fee_cents", "net_cents"):
        if _n not in _have:
            _c.execute(f"ALTER TABLE withdrawals ADD COLUMN {_n} INTEGER")
    _c.commit()


async def get_qr(uid):
    r = await fetch("SELECT file_id FROM admin_qr WHERE user_id=?", (uid,))
    return r[0][0] if r else None


async def save_qr(uid, file_id, now):
    await run("INSERT INTO admin_qr(user_id,file_id,saved) VALUES(?,?,?) "
              "ON CONFLICT(user_id) DO UPDATE SET file_id=excluded.file_id, saved=excluded.saved",
              (uid, file_id, now))


def _place_withdraw(uid, cents, fee, qr, now):
    """កាត់ Balance ទុកភ្លាម (hold) + បង្កើតសំណើ តែម្តងគត់ (atomic). return id ឬ None បើ Balance មិនគ្រប់"""
    with _lock:
        try:
            cur = _c.execute("UPDATE users SET balance_cents=balance_cents-? "
                             "WHERE id=? AND balance_cents>=?", (cents, uid, cents))
            if cur.rowcount != 1:
                _c.rollback()
                return None
            cur = _c.execute("INSERT INTO withdrawals(user_id,amount_cents,fee_cents,net_cents,qr_file_id,created) "
                             "VALUES(?,?,?,?,?,?)", (uid, cents, fee, cents - fee, qr, now))
            _c.commit()
            return cur.lastrowid
        except Exception:
            _c.rollback()
            raise


async def place_withdraw(uid, cents, fee, qr, now):
    """cents = ចំនួនកាត់ពី Balance, fee = សេវា (Admin ទទួលបាន cents - fee)"""
    return await asyncio.to_thread(_place_withdraw, uid, cents, fee, qr, now)


def _finish_withdraw(wid, status, by):
    """status = paid | rejected. Reject = សងលុយចូល Balance វិញ. return (uid,cents) ឬ None"""
    with _lock:
        try:
            cur = _c.execute("UPDATE withdrawals SET status=?, decided_by=? WHERE id=? AND status='pending'",
                             (status, by, wid))
            if cur.rowcount != 1:
                _c.rollback()
                return None
            uid, cents, fee = _c.execute("SELECT user_id,amount_cents,COALESCE(fee_cents,0) "
                                        "FROM withdrawals WHERE id=?", (wid,)).fetchone()
            if status == "rejected":      # បដិសេធ = សងពេញចំនួន (រួមទាំងសេវា)
                _c.execute("UPDATE users SET balance_cents=balance_cents+? WHERE id=?", (cents, uid))
            _c.commit()
            return uid, cents, fee
        except Exception:
            _c.rollback()
            raise


async def finish_withdraw(wid, status, by):
    return await asyncio.to_thread(_finish_withdraw, wid, status, by)

''')[1:-1],

    "style.py": ('''
"""រចនាបទសារតែមួយសម្រាប់ Bot ទាំងមូល (HTML)"""
SEP = "━━━━━━━━━━━━━━━"
THIN = "┈┈┈┈┈┈┈┈┈┈┈┈┈┈┈"


def card(title, *rows, foot=None):
    """<b>title</b> / ━━━ / rows... / ━━━ / foot"""
    parts = [f"<b>{title}</b>", SEP, *rows]
    if foot:
        parts += [SEP, foot]
    return "\\n".join(parts)

''')[1:-1],

    "premium_emoji.py": ('''
"""ទាញ/ផ្ទៀងផ្ទាត់ Premium (custom) Emoji ស្វ័យប្រវត្តិតាម ID តាមរយៈ Bot API
getCustomEmojiStickers -> ទទួលបាន emoji ធម្មតា (fallback), ឈ្មោះ Set, file_id សម្រាប់ preview"""
import re, time, logging
from aiogram import Bot

log = logging.getLogger("premium_emoji")
BAD_TTL = 600                       # ID ដែលរកមិនឃើញ ឆែកម្តងទៀតក្រោយ 10 នាទី
_ok: dict[str, dict] = {}           # id -> {"char","set","file_id"}
_bad: dict[str, float] = {}         # id -> ពេលដែលអាចឆែកម្តងទៀត


def extract_id(text):
    """យកលេខ ID ពីអត្ថបទ (ទាំង '5368...' ឬ 'id: 5368...')"""
    m = re.search(r"\\d{10,25}", text or "")
    return m.group(0) if m else None


async def resolve(bot: Bot, ids):
    """return {id: info | None}. Raise បើ Telegram API មានបញ្ហា (caller សម្រេច)"""
    ids = list(dict.fromkeys(i for i in ids if i))
    now = time.time()
    need = [i for i in ids if i not in _ok and _bad.get(i, 0) <= now]
    for k in range(0, len(need), 200):            # Telegram អនុញ្ញាត 200/ហៅ
        chunk = need[k:k + 200]
        found = {s.custom_emoji_id: s for s in await bot.get_custom_emoji_stickers(chunk)}
        for i in chunk:
            s = found.get(i)
            if s:
                _ok[i] = {"char": s.emoji or "", "set": s.set_name, "file_id": s.file_id}
                _bad.pop(i, None)
            else:
                _bad[i] = now + BAD_TTL
    return {i: _ok.get(i) for i in ids}


def char(emoji_id):
    """emoji ធម្មតាសម្រាប់ fallback (ទទេ បើមិនស្គាល់)"""
    return (_ok.get(emoji_id) or {}).get("char", "")

''')[1:-1],
}


COAT_SHOP_PRODUCTS = {
    "robux": {"name": "Bot Robux", "btn_key": "coat_robux", "emoji": "6212995447242364617"},
    "topup": {"name": "Bot Topup", "btn_key": "coat_topup", "emoji": "6212995447242364617"},
    "sellmod": {"name": "Bot Sell Mod", "btn_key": "coat_sellmod", "emoji": "6325675417491481533"},
}


def get_coat_price(prod_key: str) -> float:
    raw = get_setting(f"coat_price_{prod_key}") or "1.00"
    try:
        return max(0.01, float(raw))
    except Exception:
        return 1.00


def get_coat_discount_pct() -> float:
    raw = get_setting("coat_discount_pct") or "2"
    try:
        return max(0.0, min(90.0, float(raw)))
    except Exception:
        return 2.0


def user_has_coat_discount(user_id: int) -> bool:
    try:
        with get_db() as conn:
            row = conn.execute(
                "SELECT coat_discount_unlocked FROM users WHERE user_id = ?",
                (user_id,),
            ).fetchone()
        return bool(row and row["coat_discount_unlocked"])
    except Exception as exc:
        logger.warning("user_has_coat_discount fallback: %s", exc)
        return False


def set_user_coat_discount(user_id: int, unlocked: int = 1) -> None:
    try:
        with get_db() as conn:
            conn.execute(
                "UPDATE users SET coat_discount_unlocked = ? WHERE user_id = ?",
                (unlocked, user_id),
            )
            conn.commit()
    except Exception as exc:
        logger.warning("set_user_coat_discount error: %s", exc)


def get_coat_rented_count(prod_key: str) -> int:
    try:
        with get_db() as conn:
            row = conn.execute(
                "SELECT COUNT(*) FROM hostings WHERE pkg_key = ?",
                (f"coat_{prod_key}",),
            ).fetchone()
        return int(row[0]) if row else 0
    except Exception as exc:
        logger.warning("get_coat_rented_count fallback: %s", exc)
        return 0


def build_coat_shop_menu() -> Tuple[str, InlineKeyboardMarkup]:
    p_robux = get_coat_price("robux")
    p_topup = get_coat_price("topup")
    p_sellmod = get_coat_price("sellmod")

    text = (
        f"{pe('coat_shop', '🛍')} <b>Shop Code</b>\n"
        f"{pe('choose_type', '👇')} <b>Select product:</b>"
    )

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [make_btn(f"Bot Robux • {p_robux:.2f}/ខែ", callback_data="coat_prod:robux", btn_key="coat_robux")],
            [make_btn(f"Bot Topup • {p_topup:.2f}/ខែ", callback_data="coat_prod:topup", btn_key="coat_topup")],
            [make_btn(f"Bot Sell Mod • {p_sellmod:.2f}/ខែ", callback_data="coat_prod:sellmod", btn_key="coat_sellmod")],
            [make_btn("Back Menu", callback_data="back_menu", btn_key="back_menu")],
        ]
    )
    return text, kb


def build_coat_product_detail(prod_key: str, user_id: int) -> Tuple[str, InlineKeyboardMarkup]:
    prod = COAT_SHOP_PRODUCTS[prod_key]
    base_price = get_coat_price(prod_key)
    disc_pct = get_coat_discount_pct()
    has_disc = user_has_coat_discount(user_id)

    if has_disc and disc_pct > 0:
        final_price = round(base_price * (1.0 - disc_pct / 100.0), 2)
    else:
        final_price = base_price

    rented_cnt = get_coat_rented_count(prod_key)
    disc_note = (
        f"\n🎉 <i>បានបញ្ចុះតម្លៃ {disc_pct:g}% (តម្លៃដើម ${base_price:.2f})</i>"
        if (has_disc and disc_pct > 0)
        else ""
    )

    text = (
        f"{pe('coat_shop', '🛍')} <b>{prod['name']}</b>\n\n"
        f"━━━━━━━━━━━━━━━━\n\n"
        f"{pe('coat_rent', '🖥')} <b>ជួល — Code រត់លើ Server របស់យើង (មិនទទួល Source) • បន្តបាន</b>\n"
        f"តម្លៃ៖ <b>${final_price:.2f} / 30 ថ្ងៃ</b>  •  {pe('coat_rented', '👥')} <b>ជួលហើយ៖ {rented_cnt}</b>"
        f"{disc_note}"
    )

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [make_btn(f"ជួល {final_price:.2f}/1ខែ", callback_data=f"coat_rent_aba:{prod_key}", btn_key="coat_rent_btn")],
            [make_btn("Discount code", callback_data=f"coat_disc:{prod_key}", btn_key="coat_discount")],
            [make_btn("Back", callback_data="coat_shop", btn_key="back")],
        ]
    )
    return text, kb


def deploy_coat_shop_bot(
    user_id: int,
    prod_key: str,
    bot_token: str,
    admin_id: int,
    bot_name: str,
    bot_username: str,
    paid_price: float,
) -> Tuple[bool, str, Optional[int]]:
    if prod_key not in COAT_SHOP_PRODUCTS:
        return False, "Unknown Coat Shop product.", None

    ts = int(time.time())
    folder = HOSTED_DIR / f"coat_{prod_key}_{user_id}_{ts}"
    folder.mkdir(parents=True, exist_ok=True)

    if prod_key == "topup":
        code = COAT_TEMPLATE_TOPUP
        code = re.sub(r'^BOT_TOKEN\s*=\s*["\'][^"\']*["\']', f'BOT_TOKEN = "{bot_token}"', code, count=1, flags=re.M)
        code = re.sub(r'^ADMIN_ID\s*=\s*\d+', f'ADMIN_ID = {admin_id}', code, count=1, flags=re.M)
        (folder / "main.py").write_text(code, encoding="utf-8")
        entry_file = "main.py"

    elif prod_key == "sellmod":
        code = COAT_TEMPLATE_SELLMOD
        code = re.sub(r'^BOT_TOKEN\s*=\s*["\'][^"\']*["\']', f'BOT_TOKEN = "{bot_token}"', code, count=1, flags=re.M)
        code = re.sub(r'^OWNER_ID\s*=\s*\d+', f'OWNER_ID = {admin_id}', code, count=1, flags=re.M)
        (folder / "main.py").write_text(code, encoding="utf-8")
        entry_file = "main.py"

    elif prod_key == "robux":
        for rel_name, content in COAT_TEMPLATE_ROBUX_FILES.items():
            dest = folder / rel_name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(content, encoding="utf-8")

        cfg_path = folder / "config.py"
        if cfg_path.exists():
            cfg_txt = cfg_path.read_text(encoding="utf-8", errors="ignore")
            cfg_txt = cfg_txt.replace(
                'BOT_TOKEN = os.getenv("BOT_TOKEN", "")',
                f'BOT_TOKEN = os.getenv("BOT_TOKEN", "{bot_token}") or "{bot_token}"',
            )
            cfg_txt = cfg_txt.replace(
                'os.getenv("ADMIN_IDS", "")',
                f'os.getenv("ADMIN_IDS", "{admin_id}")',
            )
            cfg_path.write_text(cfg_txt, encoding="utf-8")

        (folder / ".env").write_text(
            f"BOT_TOKEN={bot_token}\nADMIN_IDS={admin_id}\n",
            encoding="utf-8",
        )
        entry_file = "main.py"

    else:
        return False, "Unsupported product.", None

    now = datetime.now()
    expires_at = (now + timedelta(hours=30 * 24)).strftime("%Y-%m-%d %H:%M:%S")
    prod_name = COAT_SHOP_PRODUCTS[prod_key]["name"]

    with get_db() as conn:
        cur = conn.execute(
            """
            INSERT INTO hostings (
                user_id, pkg_key, package_name, price, bot_name, bot_username,
                bot_token, admin_id, folder_path, entry_file, file_type,
                status, expires_at, created_at, bot_type, is_coat_shop
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'py', 'stopped', ?, ?, 'telegram', 1)
            """,
            (
                user_id,
                f"coat_{prod_key}",
                f"{prod_name} (30 Days)",
                paid_price,
                bot_name,
                bot_username,
                bot_token,
                admin_id,
                str(folder),
                entry_file,
                expires_at,
                now.strftime("%Y-%m-%d %H:%M:%S"),
            ),
        )
        hid = cur.lastrowid
        conn.commit()

    ok, msg = start_bot_process(hid)
    return ok, msg, hid


@router.message(StateFilter("*"), F.text.in_({"Coat Shop", "Coat shop"}))
async def rkb_coat_shop(message: Message, state: FSMContext) -> None:
    await state.clear()
    txt, kb = build_coat_shop_menu()
    try:
        await message.answer(txt, reply_markup=kb)
    except TelegramBadRequest as exc:
        logger.warning("rkb_coat_shop TelegramBadRequest: %s", exc)
        plain_txt = re.sub(r"<tg-emoji[^>]*>(.*?)</tg-emoji>", r"\1", txt)
        await message.answer(plain_txt, reply_markup=_strip_custom_emojis_from_kb(kb))


@router.callback_query(F.data == "coat_shop")
async def cb_coat_shop(call: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await safe_answer(call)
    txt, kb = build_coat_shop_menu()
    await safe_edit_text(call, txt, reply_markup=kb)


@router.callback_query(F.data.startswith("coat_prod:"))
async def cb_coat_prod(call: CallbackQuery, state: FSMContext) -> None:
    try:
        await state.clear()
        prod_key = call.data.split(":", 1)[1]
        if prod_key not in COAT_SHOP_PRODUCTS:
            await safe_answer(call, "Product not found.", show_alert=True)
            return
        await safe_answer(call)
        txt, kb = build_coat_product_detail(prod_key, call.from_user.id)
        await safe_edit_text(call, txt, reply_markup=kb)
    except Exception as exc:
        logger.exception("cb_coat_prod failed: %s", exc)
        await safe_answer(call, f"Error: {str(exc)[:160]}", show_alert=True)


@router.callback_query(F.data.startswith("coat_disc:"))
async def cb_coat_disc(call: CallbackQuery, state: FSMContext) -> None:
    prod_key = call.data.split(":", 1)[1]
    if prod_key not in COAT_SHOP_PRODUCTS:
        await safe_answer(call, "Product not found.", show_alert=True)
        return
    prod = COAT_SHOP_PRODUCTS[prod_key]
    base_price = get_coat_price(prod_key)
    disc_pct = get_coat_discount_pct()
    await state.set_state(UserStates.waiting_coat_discount_file)
    await state.update_data(coat_prod_key=prod_key)
    await safe_answer(call)
    await safe_edit_text(
        call,
        f"{pe('coat_disc_hdr', '🏷')} <b>កូដបញ្ចុះតម្លៃ</b>\n"
        f"{pe('coat_disc_bot', '🤖')} <b>{prod['name']} • ${base_price:.2f}/ខែ</b>\n\n"
        f"{pe('coat_disc_send', '📥')} <b>សូមផ្ញើកូដរបស់អ្នក</b>\n"
        f"<i>(Upload File កូដ .py ឬ .zip ដើម្បីទទួលបានការបញ្ចុះតម្លៃ {disc_pct:g}%)</i>\n"
        f"/cancel ដើម្បីបោះបង់",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[make_btn("Back", callback_data=f"coat_prod:{prod_key}", btn_key="back")]]
        ),
    )


@router.message(UserStates.waiting_coat_discount_file, F.text == "/cancel")
async def coat_disc_cancel(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    prod_key = data.get("coat_prod_key", "robux")
    await state.clear()
    txt, kb = build_coat_product_detail(prod_key, message.from_user.id)
    await message.answer(txt, reply_markup=kb)


@router.message(UserStates.waiting_coat_discount_file, F.document)
async def handle_coat_discount_file(message: Message, state: FSMContext) -> None:
    doc = message.document
    ext = Path(doc.file_name or "").suffix.lower()
    if ext not in {".py", ".zip", ".js"}:
        await message.answer("❌ សូមផ្ញើ File កូដប្រភេទ <code>.py</code>, <code>.zip</code> ឬ <code>.js</code> (ឬ /cancel ដើម្បីបោះបង់)៖")
        return
    data = await state.get_data()
    prod_key = data.get("coat_prod_key", "robux")
    set_user_coat_discount(message.from_user.id, 1)
    await state.clear()
    disc_pct = get_coat_discount_pct()
    txt, kb = build_coat_product_detail(prod_key, message.from_user.id)
    await message.answer(
        f"✅ <b>បានទទួល File កូដ! អ្នកទទួលបានការបញ្ចុះតម្លៃ {disc_pct:g}% ហើយ។</b>\n\n" + txt,
        reply_markup=kb,
    )


@router.callback_query(F.data.startswith("coat_rent_aba:"))
async def cb_coat_rent_aba(call: CallbackQuery, bot: Bot, dispatcher: Dispatcher) -> None:
    prod_key = call.data.split(":", 1)[1]
    if prod_key not in COAT_SHOP_PRODUCTS:
        await safe_answer(call, "Product not found.", show_alert=True)
        return
    uid = call.from_user.id
    prod = COAT_SHOP_PRODUCTS[prod_key]
    base_price = get_coat_price(prod_key)
    disc_pct = get_coat_discount_pct()
    final_price = round(base_price * (1.0 - disc_pct / 100.0), 2) if (user_has_coat_discount(uid) and disc_pct > 0) else base_price
    await safe_answer(call)
    meta = {
        "pkg_key": f"coat_{prod_key}",
        "name": prod["name"],
        "coat_prod": prod_key,
        "custom_pkg": {"name": f"{prod['name']} (30 Days)", "hours": 30 * 24, "price": final_price, "stars": 0},
    }
    await start_aba_pkg_checkout(call.message, uid, final_price, meta, bot, dp=dispatcher)


@router.message(UserStates.waiting_coat_token)
async def handle_coat_token(message: Message, state: FSMContext) -> None:
    txt = (message.text or "").strip()
    m = TOKEN_REGEX.search(txt)
    if not m:
        await message.answer("❌ Token មិនត្រឹមត្រូវទេ! សូមផ្ញើ Token Bot ពី @BotFather ម្តងទៀត៖")
        return
    token = m.group(1)
    bot_name, bot_username = await fetch_bot_info(token)
    await state.update_data(coat_token=token, coat_bot_name=bot_name, coat_bot_username=bot_username)
    await state.set_state(UserStates.waiting_coat_admin_id)
    await message.answer(
        f"✅ <b>Token ត្រឹមត្រូវ៖</b> <b>{html.escape(bot_name)}</b> (<code>{html.escape(bot_username)}</code>)\n\n"
        "👑 <b>សូមផ្ញើ Telegram User ID របស់អ្នក (សម្រាប់ធ្វើជា Admin គ្រប់គ្រងបត)៖</b>"
    )


@router.message(UserStates.waiting_coat_admin_id)
async def handle_coat_admin_id(message: Message, state: FSMContext, bot: Bot) -> None:
    txt = (message.text or "").strip()
    if not txt.isdigit():
        await message.answer("❌ សូមបញ្ចូល Telegram User ID ជាលេខត្រឹមត្រូវ (ឧ. 7071233939)៖")
        return
    admin_id = int(txt)
    data = await state.get_data()
    prod_key = data.get("coat_prod", "topup")
    token = data.get("coat_token", "")
    bot_name = data.get("coat_bot_name", "Coat Bot")
    bot_username = data.get("coat_bot_username", "Unknown")
    paid_price = float(data.get("aba_paid_amount") or get_coat_price(prod_key))
    await state.clear()

    ok, msg, hid = deploy_coat_shop_bot(
        message.from_user.id, prod_key, token, admin_id, bot_name, bot_username, paid_price
    )
    if hid:
        add_user_stat(message.from_user.id, "total_spent", paid_price)
        await message.answer(
            f"🚀 <b>បតរបស់អ្នកត្រូវបានបង្កើត និងដំណើរការហើយ!</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"🤖 <b>Bot៖</b> {html.escape(bot_name)} ({html.escape(bot_username)})\n"
            f"📦 <b>ប្រភេទ៖</b> {html.escape(COAT_SHOP_PRODUCTS[prod_key]['name'])} (30 ថ្ងៃ)\n"
            f"👑 <b>Admin ID៖</b> <code>{admin_id}</code>\n"
            f"📡 <b>ស្ថានភាព៖</b> {'🟢 កំពុងដំណើរការ' if ok else '🔴 ' + html.escape(msg)}",
            reply_markup=hosting_control_kb(hid, back_cb="my_hosting"),
        )
        await send_log_to_group(
            bot,
            f"🚀 <b>Coat Shop Bot Deployed</b>\n"
            f"• User: <code>{message.from_user.id}</code>\n"
            f"• Product: <b>{html.escape(COAT_SHOP_PRODUCTS[prod_key]['name'])}</b>\n"
            f"• Bot: {html.escape(bot_username)} | Admin ID: <code>{admin_id}</code>",
        )
    else:
        await message.answer(f"❌ <b>មិនអាចដំឡើងបតបានទេ៖</b> {html.escape(msg)}")


# --- Admin: Shop Coat Discount ---
def coat_discount_admin_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [make_btn("E.dit Price rent Bot", callback_data="adm_coat_edit_price", btn_key="adm_coat_edit_price")],
            [make_btn("E.dit Percentage", callback_data="adm_coat_edit_pct", btn_key="adm_coat_edit_pct")],
            [make_btn("Back", callback_data="admin_panel", btn_key="adm_back")],
        ]
    )


@router.callback_query(F.data == "adm_coat_discount")
async def cb_adm_coat_discount(call: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(call.from_user.id):
        await safe_answer(call, "Admin only.", show_alert=True)
        return
    await state.clear()
    await safe_answer(call)
    p_r = get_coat_price("robux")
    p_t = get_coat_price("topup")
    p_s = get_coat_price("sellmod")
    pct = get_coat_discount_pct()
    await safe_edit_text(
        call,
        f"{pe('coat_shop', '🛍')} <b>Shop Coat Discount</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Bot Robux:</b> <code>${p_r:.2f}/ខែ</code>\n"
        f"• <b>Bot Topup:</b> <code>${p_t:.2f}/ខែ</code>\n"
        f"• <b>Bot Sell Mod:</b> <code>${p_s:.2f}/ខែ</code>\n"
        f"• <b>Discount Percentage:</b> <code>{pct:g}%</code>",
        reply_markup=coat_discount_admin_kb(),
    )


@router.callback_query(F.data == "adm_coat_edit_price")
async def cb_adm_coat_edit_price(call: CallbackQuery) -> None:
    if not is_admin(call.from_user.id):
        return
    await safe_answer(call)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [make_btn(f"Bot Robux (${get_coat_price('robux'):.2f})", callback_data="adm_coat_setp:robux", btn_key="coat_robux")],
            [make_btn(f"Bot Topup (${get_coat_price('topup'):.2f})", callback_data="adm_coat_setp:topup", btn_key="coat_topup")],
            [make_btn(f"Bot Sell Mod (${get_coat_price('sellmod'):.2f})", callback_data="adm_coat_setp:sellmod", btn_key="coat_sellmod")],
            [make_btn("All Bots (ទាំងអស់)", callback_data="adm_coat_setp:all", btn_key="coat_shop")],
            [make_btn("Back", callback_data="adm_coat_discount", btn_key="adm_back")],
        ]
    )
    await safe_edit_text(
        call,
        f"{pe('coat_shop', '🛍')} <b>E.dit Price rent Bot</b>\nសូមជ្រើសរើស Bot ដែលចង់កែតម្លៃជួល៖",
        reply_markup=kb,
    )


@router.callback_query(F.data.startswith("adm_coat_setp:"))
async def cb_adm_coat_setp(call: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(call.from_user.id):
        return
    target = call.data.split(":", 1)[1]
    await state.set_state(AdminStates.waiting_coat_price)
    await state.update_data(coat_price_target=target)
    await safe_answer(call)
    await safe_edit_text(
        call,
        f"💵 <b>សូមបញ្ចូលតម្លៃជួលថ្មី (USD/ខែ)</b> សម្រាប់ <b>{html.escape(target)}</b> (ឧ. <code>1.00</code>):",
        reply_markup=back_menu_kb("adm_coat_discount", "Back"),
    )


@router.message(AdminStates.waiting_coat_price)
async def handle_adm_coat_price(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    try:
        price = float((message.text or "").strip().replace("$", ""))
        if price <= 0:
            raise ValueError
    except Exception:
        await message.answer("❌ សូមបញ្ចូលតម្លៃជាលេខត្រឹមត្រូវ (ឧ. 1.00)៖")
        return
    data = await state.get_data()
    target = data.get("coat_price_target", "all")
    await state.clear()
    keys = ["robux", "topup", "sellmod"] if target == "all" else [target]
    for k in keys:
        set_setting(f"coat_price_{k}", f"{price:.2f}")
    await message.answer(
        f"✅ បានកែតម្លៃជួល ({html.escape(target)}) ទៅជា <b>${price:.2f}/ខែ</b> រួចរាល់!",
        reply_markup=coat_discount_admin_kb(),
    )


@router.callback_query(F.data == "adm_coat_edit_pct")
async def cb_adm_coat_edit_pct(call: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(call.from_user.id):
        return
    await state.set_state(AdminStates.waiting_coat_pct)
    await safe_answer(call)
    await safe_edit_text(
        call,
        f"{pe('coat_disc_send', '🏷')} <b>E.dit Percentage</b>\n"
        f"បច្ចុប្បន្ន: <code>{get_coat_discount_pct():g}%</code>\n\n"
        f"សូមបញ្ចូលភាគរយបញ្ចុះតម្លៃថ្មី (ឧ. <code>2</code> ឬ <code>5</code>):",
        reply_markup=back_menu_kb("adm_coat_discount", "Back"),
    )


@router.message(AdminStates.waiting_coat_pct)
async def handle_adm_coat_pct(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        return
    try:
        pct = float((message.text or "").strip().replace("%", ""))
        if pct < 0 or pct > 90:
            raise ValueError
    except Exception:
        await message.answer("❌ សូមបញ្ចូលភាគរយពី 0 ដល់ 90 (ឧ. 2)៖")
        return
    await state.clear()
    set_setting("coat_discount_pct", f"{pct:g}")
    await message.answer(
        f"✅ បានកំណត់ភាគរយបញ្ចុះតម្លៃ <b>{pct:g}%</b> រួចរាល់!",
        reply_markup=coat_discount_admin_kb(),
    )


async def main() -> None:
    ensure_pillow()
    init_db()
    bot = Bot(
        token=BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(router)

    try:
        await bot.set_my_commands(
            [
                BotCommand(command="start", description="🤖 Start Hosting"),
                BotCommand(command="menu", description="🤖 Start Hosting"),
            ]
        )
    except Exception as exc:
        logger.warning("Failed to set bot commands: %s", exc)

    with get_db() as conn:
        active = conn.execute("SELECT id FROM hostings WHERE status = 'running'").fetchall()
    for r in active:
        start_bot_process(r["id"])

    asyncio.create_task(expiry_watcher(bot))
    logger.info("Starting %s ...", BOT_USERNAME)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())