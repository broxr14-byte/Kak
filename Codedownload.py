#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Lang Media Downloader & Voice AI Telegram Bot

មុខងារ:
  📥 ទាញយកវីដេអូ + MP3 + រូបភាព (Thumbnail) ពី TikTok, Facebook Reels, Instagram Reels, YouTube
  🔎 វាយឈ្មោះបទចម្រៀង/វីដេអូ → ស្វែងរកលើ YouTube ហើយចុចទាញយកបានភ្លាម
  🎙️ Text to Voice AI (រើសសំឡេងស្រី/ប្រុស + សំឡេង AI ធម្មតា ផ្ញើចេញជា File ឈ្មោះ langsupport)
  ⚙️ Admin Panel: Broadcast (Voice/Text/Photo/Video), ស្ថិតិ, Edit Welcome, Edit Welcome Video/Photo/GIF
"""

import base64
import html
import http.client
import io
import json
import os
import random
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import wave
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

# ====== ការកំណត់ Bot ======
TOKEN = os.environ.get("BOT_TOKEN") or ""
GEMINI_KEY = os.environ.get("GEMINI_API_KEY") or "AQ.Ab8RN6KSsSIF8zv8gCdb9eNv5q_EGDCZRPcQBfExnO69XO2Fcw"
ADMIN_IDS = [8371081776]
DATA_FILE = "vben_bot_data.json"
BOT_NAME = "Kailang / Support"
UTC_OFFSET_HOURS = 7
BUTTON_STYLE = "primary"  # "primary", "success", "danger", ឬ ""
INSTANCE_LOCK_PORT = 48125
# ==========================

if ":" not in TOKEN:
    print("❌ មិនទាន់ដាក់ TOKEN ទេ!")
    sys.exit(1)

API = f"https://api.telegram.org/bot{TOKEN}/"
UA = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}

DEFAULT_WELCOME = (
    "╔══════ ✦ ✦ ✦ ══════╗\n"
    "✨ សួស្តី Kailang / Support! ✨\n"
    "╚══════ ✦ ✦ ✦ ══════╝\n\n"
    "Supported Platforms:\n"
    "- TikTok\n"
    "- Facebook Reels\n"
    "- Instagram Reels\n"
    "- YouTube (Link ឬ វាយឈ្មោះបទ)\n\n"
    "Tools:\n"
    "- 🎙️ Text to Voice AI\n\n"
    "សូមផ្ញើ Link ឬ វាយឈ្មោះបទចម្រៀងដែលចង់ទាញយកមកខ្ញុំ!"
)

# ====== ការកំណត់ Voice AI (សំឡេងស្រី / ប្រុស + សំឡេង AI ធម្មតា) ======
TTS_MODELS = ["gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts"]
TTS_FALLBACK = ["gemini-3.1-flash-tts-preview", "gemini-2.5-flash-preview-tts"]

VOICES = {
    "Kore": "👩 Kore · ស្រី រឹងមាំ",
    "Zephyr": "👩 Zephyr · ស្រី ភ្លឺស្រាល",
    "Aoede": "👩 Aoede · ស្រី ស្រទន់",
    "Sulafat": "👩 Sulafat · ស្រី កក់ក្តៅ",
    "Achernar": "👩 Achernar · ស្រី ទន់ភ្លន់",
    "Leda": "👧 Leda · ស្រី ក្មេង",
    "Puck": "👨 Puck · ប្រុស សប្បាយ",
    "Charon": "👨 Charon · ប្រុស ចេះដឹង",
    "Fenrir": "👨 Fenrir · ប្រុស ក្លៀវក្លា",
    "Orus": "👨 Orus · ប្រុស រឹងមាំ",
    "Algieba": "👨 Algieba · ប្រុស រលោង",
    "Achird": "👨 Achird · ប្រុស មិត្តភាព",
}

VOICE_LANGS = {
    "km": "🇰🇭 ខ្មែរ",
    "en": "🇺🇸 English",
    "zh-CN": "🇨🇳 中文",
    "ja": "🇯🇵 日本語",
    "ko": "🇰🇷 한국어",
    "vi": "🇻🇳 Tiếng Việt",
    "fr": "🇫🇷 Français",
}

LOCK = threading.RLock()
STATE = {}          # uid -> {"mode": ..., ...}
YT_CACHE = {}       # uid -> [{"id": ..., "title": ..., "url": ..., "duration": ...}, ...]
LAST_UI_MSG = {}    # chat_id -> message_id របស់សារ UI ចុងក្រោយ (លុបចោលពេលមានសារថ្មី)
ULOCKS = defaultdict(threading.Lock)
ASYNC_POOL = ThreadPoolExecutor(max_workers=6)
FAST_POOL = ThreadPoolExecutor(max_workers=12)
MSG_POOL = ThreadPoolExecutor(max_workers=16)


# ---------- ទិន្នន័យ ----------
def now():
    return datetime.utcnow() + timedelta(hours=UTC_OFFSET_HOURS)


def load_db():
    db = {}
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                db = json.load(f)
        except Exception:
            db = {}
    db.setdefault("users", {})
    st = db.setdefault("settings", {})
    st.setdefault("welcome", "")
    st.setdefault("welcome_media", {"type": "", "file_id": ""})
    stats = db.setdefault("stats", {})
    for k in ("tiktok", "facebook", "instagram", "youtube", "voice"):
        stats.setdefault(k, 0)
    return db


DB = load_db()


def save_db():
    with LOCK:
        tmp = DATA_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(DB, f, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp, DATA_FILE)


def is_admin(user):
    return bool(user) and user.get("id") in ADMIN_IDS


def get_user(user):
    uid = str(user["id"])
    with LOCK:
        u = DB["users"].setdefault(
            uid,
            {
                "joined": now().strftime("%Y-%m-%d %H:%M"),
                "banned": False,
                "downloads": 0,
                "voice_uses": 0,
            },
        )
        u["name"] = ((user.get("first_name") or "") + " " + (user.get("last_name") or "")).strip()
        u["username"] = user.get("username") or ""
        u["last"] = now().strftime("%Y-%m-%d %H:%M")
    return u


def count_stat(user, key):
    with LOCK:
        u = get_user(user)
        if key == "voice":
            u["voice_uses"] = u.get("voice_uses", 0) + 1
        else:
            u["downloads"] = u.get("downloads", 0) + 1
        DB["stats"][key] = DB["stats"].get(key, 0) + 1
    save_db()


# ---------- HTTP / Telegram API ----------
class HttpErr(Exception):
    def __init__(self, code, desc, retry_after=0):
        super().__init__(f"{code}: {desc}")
        self.code, self.desc, self.retry_after = code, desc, retry_after


POOLED_HOSTS = {"api.telegram.org"}
_TL = threading.local()


def _parse_err(code, raw, reason=""):
    desc, retry = (raw or reason)[:200], 0
    try:
        body = json.loads(raw)
        err = body.get("error")
        desc = body.get("description") or (err.get("message") if isinstance(err, dict) else None) or desc
        retry = (body.get("parameters") or {}).get("retry_after", 0)
    except Exception:
        pass
    return HttpErr(code, desc, retry)


def _pooled(req, timeout):
    u = urllib.parse.urlsplit(req.full_url)
    key = (u.scheme, u.netloc)
    path = u.path + ("?" + u.query if u.query else "")
    headers = dict(req.header_items())
    if req.data is not None and not any(h.lower() == "content-type" for h in headers):
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    conns = _TL.__dict__.setdefault("conns", {})
    for attempt in (0, 1):
        c = conns.get(key)
        if c is None:
            cls = http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection
            c = conns[key] = cls(u.netloc, timeout=timeout)
        try:
            c.timeout = timeout
            if c.sock:
                c.sock.settimeout(timeout)
            else:
                c.connect()
                c.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                c.sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
            c.request("POST" if req.data is not None else "GET", path, body=req.data, headers=headers)
            r = c.getresponse()
            raw = r.read()
            break
        except (http.client.HTTPException, ConnectionError):
            c.close()
            conns.pop(key, None)
            if attempt:
                raise HttpErr(0, "បណ្តាញមានបញ្ហា (ការតភ្ជាប់ដាច់)") from None
        except OSError as e:
            c.close()
            conns.pop(key, None)
            raise HttpErr(0, f"បណ្តាញមានបញ្ហា: {e}") from None
    if r.status >= 400:
        raise _parse_err(r.status, raw.decode("utf-8", "replace"), r.reason)
    return raw


def fetch(req, timeout=60):
    if isinstance(req, str):
        req = urllib.request.Request(req)
    if urllib.parse.urlsplit(req.full_url).netloc in POOLED_HOSTS:
        return _pooled(req, timeout)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        raise _parse_err(e.code, e.read().decode("utf-8", "replace"), e.reason) from None
    except urllib.error.URLError as e:
        raise HttpErr(0, f"បណ្តាញមានបញ្ហា: {e.reason}") from None
    except OSError as e:
        raise HttpErr(0, f"បណ្តាញមានបញ្ហា: {e}") from None


def call(method, params=None, timeout=60):
    data = urllib.parse.urlencode(params or {}).encode()
    return json.loads(fetch(urllib.request.Request(API + method, data=data), timeout))


def upload(method, params, field, fname, content, ctype="application/octet-stream"):
    return upload_multi(method, params, {field: (fname, content, ctype)})


def upload_multi(method, params, files):
    boundary = "----vbenbot" + str(int(time.time() * 1000)) + str(random.randint(100, 999))
    parts = []
    for k, v in params.items():
        parts.append(
            (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n").encode("utf-8")
        )
    for field, (fname, content, ctype) in files.items():
        safe_fname = str(fname).replace('"', "'")
        parts.append(
            (
                f"--{boundary}\r\nContent-Disposition: form-data; "
                f'name="{field}"; filename="{safe_fname}"\r\nContent-Type: {ctype}\r\n\r\n'
            ).encode("utf-8")
        )
        parts.append(content)
        parts.append(b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode("utf-8"))
    body = b"".join(parts)
    req = urllib.request.Request(
        API + method,
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    return json.loads(fetch(req, 180))


def delete_msg_safe(chat_id, message_id):
    if not message_id:
        return
    try:
        call("deleteMessage", {"chat_id": chat_id, "message_id": message_id}, 15)
    except Exception:
        pass


def clear_last_ui(chat_id, keep_id=None):
    old_mid = LAST_UI_MSG.pop(chat_id, None)
    if old_mid and old_mid != keep_id:
        delete_msg_safe(chat_id, old_mid)


def btn(text, data, style=None):
    b = {"text": text, "callback_data": data}
    if style or BUTTON_STYLE:
        b["style"] = style or BUTTON_STYLE
    return b


def kb(rows):
    return json.dumps({"inline_keyboard": rows})


def send_text(chat_id, text, markup=None, parse_mode=None, track_ui=True):
    if track_ui:
        clear_last_ui(chat_id)
    chunks = [text[i:i + 3900] for i in range(0, len(text), 3900)] or [" "]
    last_res = None
    for i, ch in enumerate(chunks):
        p = {"chat_id": chat_id, "text": ch}
        if parse_mode:
            p["parse_mode"] = parse_mode
        if markup and i == len(chunks) - 1:
            p["reply_markup"] = markup
        last_res = call("sendMessage", p)
    if track_ui and last_res and last_res.get("result"):
        LAST_UI_MSG[chat_id] = last_res["result"]["message_id"]
    return last_res


def show(chat_id, text, markup=None, msg=None):
    params = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
    if markup:
        params["reply_markup"] = markup
    if msg and not (
        msg.get("photo")
        or msg.get("video")
        or msg.get("animation")
        or msg.get("audio")
        or msg.get("voice")
        or msg.get("document")
    ):
        try:
            call("editMessageText", dict(params, message_id=msg["message_id"]))
            clear_last_ui(chat_id, keep_id=msg["message_id"])
            LAST_UI_MSG[chat_id] = msg["message_id"]
            return msg["message_id"]
        except HttpErr as e:
            if "not modified" in e.desc:
                LAST_UI_MSG[chat_id] = msg["message_id"]
                return msg["message_id"]
        except Exception:
            pass

    if msg:
        delete_msg_safe(chat_id, msg["message_id"])
    clear_last_ui(chat_id)
    res = call("sendMessage", params)
    mid = res["result"]["message_id"]
    LAST_UI_MSG[chat_id] = mid
    return mid


def _action(chat_id, act):
    try:
        call("sendChatAction", {"chat_id": chat_id, "action": act})
    except Exception:
        pass


def action(chat_id, act):
    ASYNC_POOL.submit(_action, chat_id, act)


# ---------- ម៉ឺនុយ Start / Welcome ----------
def main_kb(admin):
    rows = [[btn("🎙 Text សំឡេង Ai", "f:voice")]]
    if admin:
        rows.append([btn("⚙️ Admin Panel", "adm")])
    return kb(rows)


def send_welcome(chat_id, user, msg=None):
    admin = is_admin(user)
    markup = main_kb(admin)
    welcome_text = DB["settings"].get("welcome") or DEFAULT_WELCOME
    media = DB["settings"].get("welcome_media") or {}
    mtype, mfid = media.get("type", ""), media.get("file_id", "")
    text_to_send = html.escape(welcome_text) if not DB["settings"].get("welcome") else welcome_text

    if msg and not mtype:
        show(chat_id, text_to_send, markup, msg)
        return

    if msg:
        delete_msg_safe(chat_id, msg["message_id"])
    clear_last_ui(chat_id)

    res = None
    if mtype and mfid:
        method_map = {
            "photo": ("sendPhoto", "photo"),
            "video": ("sendVideo", "video"),
            "gif": ("sendAnimation", "animation"),
        }
        if mtype in method_map:
            method, field = method_map[mtype]
            try:
                res = call(
                    method,
                    {
                        "chat_id": chat_id,
                        field: mfid,
                        "caption": text_to_send[:1024],
                        "parse_mode": "HTML",
                        "reply_markup": markup,
                    },
                )
            except Exception:
                res = None
    if not res:
        res = call(
            "sendMessage",
            {
                "chat_id": chat_id,
                "text": text_to_send,
                "parse_mode": "HTML",
                "reply_markup": markup,
            },
        )
    if res and res.get("result"):
        LAST_UI_MSG[chat_id] = res["result"]["message_id"]


BACK = kb([[btn("🏠 ម៉ឺនុយ", "m")]])


# ---------- មុខងារ សំឡេង AI (រើសស្រី/ប្រុស + សំឡេងធម្មតា ផ្ញើជា File ឈ្មោះ Vbensupport) ----------
def pcm_to_wav(pcm, rate=24000):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()


def _find_audio(o):
    found = None
    if isinstance(o, dict):
        d, mime = o.get("data"), str(o.get("mime_type") or o.get("mimeType") or "")
        if isinstance(d, str) and (o.get("type") == "audio" or mime.startswith("audio/")):
            found = (mime, d)
        for v in o.values():
            r = _find_audio(v)
            if r:
                found = r
    elif isinstance(o, list):
        for v in o:
            r = _find_audio(v)
            if r:
                found = r
    return found


def _to_wav(audio):
    mime, b64 = audio
    data = base64.b64decode(b64)
    if data[:4] == b"RIFF":
        return data
    m = re.search(r"rate=(\d+)", mime)
    return pcm_to_wav(data, int(m.group(1)) if m else 24000)


def gemini_tts(text, voice):
    if not GEMINI_KEY or GEMINI_KEY == "ដាក់":
        raise RuntimeError("Admin មិនទាន់ដាក់ GEMINI_API_KEY ទេ")
    hdr = {"Content-Type": "application/json", "x-goog-api-key": GEMINI_KEY}
    base = "https://generativelanguage.googleapis.com/v1beta/"
    errs = []
    item = {"type": "text", "text": text}
    for model in TTS_MODELS:
        body = {
            "model": model,
            "input": [{"type": "user_input", "content": [item]}],
            "response_format": {"type": "audio"},
            "generation_config": {"speech_config": [{"voice": voice}]},
        }
        try:
            r = json.loads(
                fetch(urllib.request.Request(base + "interactions", data=json.dumps(body).encode(), headers=hdr), 180)
            )
            audio = _find_audio(r.get("steps") or r)
            if audio:
                return _to_wav(audio)
            errs.append(f"{model}: គ្មានសំឡេង")
        except HttpErr as e:
            if e.code in (401, 403):
                raise RuntimeError(f"Gemini: {e.desc}") from None
            errs.append(f"{model}→{e.code} {e.desc[:80]}")

    for model in TTS_FALLBACK:
        body = {
            "contents": [{"parts": [{"text": text}]}],
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}},
            },
        }
        try:
            r = json.loads(
                fetch(
                    urllib.request.Request(
                        base + f"models/{model}:generateContent", data=json.dumps(body).encode(), headers=hdr
                    ),
                    180,
                )
            )
            audio = _find_audio(r.get("candidates") or r)
            if audio:
                return _to_wav(audio)
            errs.append(f"{model}: គ្មានសំឡេង")
        except HttpErr as e:
            errs.append(f"{model}→{e.code} {e.desc[:80]}")
    if errs and all("→429" in e for e in errs):
        raise RuntimeError("សេវាសំឡេង AI កំពុងមមាញឹក (quota អស់) សូមសាកល្បងម្តងទៀតបន្តិចក្រោយ")
    raise RuntimeError("សំឡេង AI មានបញ្ហា: " + " | ".join(errs)[:400])


def split_chunks(text, n=180):
    out, cur = [], ""
    for piece in re.split(r"(?<=[.!?។៕\n])", text):
        piece = piece.strip()
        if not piece:
            continue
        while len(piece) > n:
            if cur:
                out.append(cur)
                cur = ""
            out.append(piece[:n])
            piece = piece[n:]
        if len(cur) + len(piece) + 1 <= n:
            cur = (cur + " " + piece).strip()
        else:
            if cur:
                out.append(cur)
            cur = piece
    if cur:
        out.append(cur)
    return out


def tts(text, lang):
    mp3 = b""
    for ch in split_chunks(text):
        url = (
            "https://translate.google.com/translate_tts?ie=UTF-8&client=tw-ob&tl=%s&q=%s"
            % (lang, urllib.parse.quote(ch))
        )
        mp3 += fetch(urllib.request.Request(url, headers=UA), 30)
    return mp3


def wav_to_mp3(wav):
    ff = shutil.which("ffmpeg")
    if not ff:
        return None
    try:
        r = subprocess.run(
            [ff, "-loglevel", "error", "-i", "pipe:0", "-c:a", "libmp3lame", "-q:a", "2", "-f", "mp3", "pipe:1"],
            input=wav,
            capture_output=True,
            timeout=60,
        )
        if r.returncode == 0 and r.stdout:
            return r.stdout
    except Exception:
        pass
    return None


def show_voice_menu(chat_id, msg=None):
    """បង្ហាញបញ្ជីរើសសំឡេងស្រី/ប្រុស និងសំឡេង AI ធម្មតា (ដកអារម្មណ៍ចេញទាំងអស់)"""
    rows = []
    row = []
    for k, name in VOICES.items():
        row.append(btn(name, "vo:" + k))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([btn("🔊 សំឡេង AI ធម្មតា (៧ ភាសា)", "nv")])
    rows.append([btn("🏠 ម៉ឺនុយ", "m")])
    show(chat_id, "🎙 <b>Text សំឡេង AI</b>\nជ្រើសរើសសំឡេង (ស្រី / ប្រុស) ឬ សំឡេងធម្មតា:", kb(rows), msg)


def lang_picker(chat_id, msg):
    rows = [[btn(name, f"vl:{code}")] for code, name in VOICE_LANGS.items()]
    rows.append([btn("⬅️ ត្រឡប់ក្រោយ", "f:voice")])
    show(chat_id, "🔊 <b>សំឡេង AI ធម្មតា</b>\nជ្រើសរើសភាសា:", kb(rows), msg)


def run_voice_feature(chat_id, user, text, st):
    if not text:
        send_text(chat_id, "⚠️ សូមវាយអក្សរដែលចង់ឲ្យអាន", BACK)
        return
    clear_last_ui(chat_id)
    wait_f = ASYNC_POOL.submit(call, "sendMessage", {"chat_id": chat_id, "text": "⏳ កំពុងបង្កើតសំឡេង AI..."})
    try:
        action(chat_id, "upload_document")
        again = kb([[btn("🎙 ប្តូរសំឡេង", "f:voice")], [btn("🏠 ម៉ឺនុយ", "m")]])
        if st.get("vname") in VOICES:
            vname = st["vname"]
            try:
                wav = gemini_tts(text[:600], vname)
                mp3 = wav_to_mp3(wav)
                if mp3:
                    res = upload(
                        "sendDocument",
                        {"chat_id": chat_id, "caption": f"🎙 {VOICES[vname]}", "reply_markup": again},
                        "document",
                        "Vbensupport.mp3",
                        mp3,
                        "audio/mpeg",
                    )
                else:
                    res = upload(
                        "sendDocument",
                        {"chat_id": chat_id, "caption": f"🎙 {VOICES[vname]}", "reply_markup": again},
                        "document",
                        "Vbensupport.wav",
                        wav,
                        "audio/wav",
                    )
            except RuntimeError as e:
                lang = "km" if re.search(r"[\u1780-\u17FF]", text) else "en"
                mp3 = tts(text[:1000], lang)
                res = upload(
                    "sendDocument",
                    {
                        "chat_id": chat_id,
                        "caption": f"⚠️ ប្រើសំឡេងធម្មតាជំនួស\n{str(e)[:200]}",
                        "reply_markup": again,
                    },
                    "document",
                    "Vbensupport.mp3",
                    mp3,
                    "audio/mpeg",
                )
        else:
            lang = st.get("lang", "km")
            mp3 = tts(text[:1000], lang)
            res = upload(
                "sendDocument",
                {
                    "chat_id": chat_id,
                    "caption": f"🔊 {VOICE_LANGS.get(lang, lang)}",
                    "reply_markup": again,
                },
                "document",
                "Vbensupport.mp3",
                mp3,
                "audio/mpeg",
            )
        if res and res.get("result"):
            LAST_UI_MSG[chat_id] = res["result"]["message_id"]
        count_stat(user, "voice")
    except Exception as e:
        send_text(chat_id, f"⚠️ មានបញ្ហា: {e}", BACK)
    finally:
        try:
            mid = wait_f.result(timeout=15)["result"]["message_id"]
            delete_msg_safe(chat_id, mid)
        except Exception:
            pass


# ---------- មុខងារ ទាញយកវីដេអូ & MP3 (TikTok / Facebook / Instagram / YouTube) ----------
URL_RE = re.compile(r"https?://\S+", re.I)


def detect_platform(url):
    u = url.lower()
    if any(d in u for d in ("tiktok.com", "vt.tiktok.com", "vm.tiktok.com")):
        return "tiktok", "TikTok"
    if any(d in u for d in ("facebook.com", "fb.watch", "fb.com", "m.facebook.com")):
        return "facebook", "Facebook"
    if any(d in u for d in ("instagram.com", "instagr.am")):
        return "instagram", "Instagram"
    if any(d in u for d in ("youtube.com", "youtu.be", "music.youtube.com")):
        return "youtube", "YouTube"
    return None, None


def find_ytdlp_cmd():
    yt_bin = shutil.which("yt-dlp")
    if yt_bin:
        return [yt_bin]
    try:
        r = subprocess.run([sys.executable, "-m", "yt_dlp", "--version"], capture_output=True, timeout=10)
        if r.returncode == 0:
            return [sys.executable, "-m", "yt_dlp"]
    except Exception:
        pass
    return None


def resolve_redirects(url):
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.geturl() or url
    except Exception:
        return url


def sanitize_filename(name, fallback="video"):
    name = re.sub(r'[\\/:*?"<>|\r\n\t]+', " ", (name or "")).strip()
    name = re.sub(r"\s+", " ", name)
    return name[:80] if name else fallback


def extract_thumbnail_from_video(video_path, thumb_path):
    ff = shutil.which("ffmpeg")
    if not ff or not os.path.exists(video_path):
        return None
    try:
        subprocess.run(
            [
                ff,
                "-loglevel",
                "error",
                "-y",
                "-ss",
                "00:00:01",
                "-i",
                video_path,
                "-vframes",
                "1",
                "-vf",
                "scale=320:-1",
                "-q:v",
                "3",
                thumb_path,
            ],
            capture_output=True,
            timeout=30,
        )
        if os.path.exists(thumb_path) and os.path.getsize(thumb_path) > 0:
            with open(thumb_path, "rb") as f:
                return f.read()
    except Exception:
        pass
    return None


def make_mp3_from_video(video_path, mp3_path, thumb_path=None):
    ff = shutil.which("ffmpeg")
    if not ff or not os.path.exists(video_path):
        return None
    cmd = [ff, "-loglevel", "error", "-y", "-i", video_path]
    if thumb_path and os.path.exists(thumb_path):
        cmd += ["-i", thumb_path, "-map", "0:a:0", "-map", "1:0", "-c:a", "libmp3lame", "-q:a", "2", "-id3v2_version", "3"]
    else:
        cmd += ["-vn", "-c:a", "libmp3lame", "-q:a", "2"]
    cmd.append(mp3_path)
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=90)
        if r.returncode == 0 and os.path.exists(mp3_path) and os.path.getsize(mp3_path) > 0:
            with open(mp3_path, "rb") as f:
                return f.read()
    except Exception:
        pass
    return None


def resize_thumb_bytes(raw_bytes, tmp_dir):
    ff = shutil.which("ffmpeg")
    if not ff:
        return raw_bytes if len(raw_bytes) <= 200_000 else None
    in_p = os.path.join(tmp_dir, "thumb_raw")
    out_p = os.path.join(tmp_dir, "thumb_320.jpg")
    with open(in_p, "wb") as f:
        f.write(raw_bytes)
    try:
        subprocess.run(
            [ff, "-loglevel", "error", "-y", "-i", in_p, "-vf", "scale=320:-1", "-q:v", "4", out_p],
            capture_output=True,
            timeout=20,
        )
        if os.path.exists(out_p) and os.path.getsize(out_p) > 0:
            with open(out_p, "rb") as f:
                return f.read()
    except Exception:
        pass
    return raw_bytes if len(raw_bytes) <= 200_000 else None


def download_via_ytdlp(url, tmp_dir):
    yt_cmd = find_ytdlp_cmd()
    if not yt_cmd:
        return None
    out_tpl = os.path.join(tmp_dir, "media.%(ext)s")
    cmd = yt_cmd + [
        "--no-playlist",
        "--no-warnings",
        "--write-info-json",
        "--write-thumbnail",
        "--user-agent",
        UA["User-Agent"],
        "-f",
        "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/bv*+ba/b",
        "--merge-output-format",
        "mp4",
        "-o",
        out_tpl,
        url,
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout or "yt-dlp បរាជ័យ")[:250])

    video_path = None
    info = {}
    thumb_path = None
    for fn in os.listdir(tmp_dir):
        full = os.path.join(tmp_dir, fn)
        if fn.endswith(".info.json"):
            try:
                with open(full, "r", encoding="utf-8") as f:
                    info = json.load(f)
            except Exception:
                pass
        elif fn.startswith("media.") and fn.rsplit(".", 1)[-1].lower() in ("mp4", "mkv", "webm", "mov"):
            video_path = full
        elif fn.startswith("media.") and fn.rsplit(".", 1)[-1].lower() in ("jpg", "jpeg", "png", "webp"):
            thumb_path = full

    if not video_path or not os.path.exists(video_path):
        raise RuntimeError("រកមិនឃើញ file វីដេអូបន្ទាប់ពីទាញយក")

    title = (info.get("title") or info.get("fulltitle") or info.get("description") or "").strip()
    if len(title) > 120:
        title = title[:117] + "..."

    thumb_bytes = None
    if thumb_path and os.path.exists(thumb_path):
        with open(thumb_path, "rb") as f:
            thumb_bytes = resize_thumb_bytes(f.read(), tmp_dir)
    if not thumb_bytes:
        thumb_bytes = extract_thumbnail_from_video(video_path, os.path.join(tmp_dir, "thumb_ext.jpg"))

    thumb_jpg = os.path.join(tmp_dir, "thumb_final.jpg")
    if thumb_bytes:
        with open(thumb_jpg, "wb") as f:
            f.write(thumb_bytes)
    else:
        thumb_jpg = None

    mp3_bytes = make_mp3_from_video(video_path, os.path.join(tmp_dir, "audio.mp3"), thumb_jpg)
    with open(video_path, "rb") as f:
        video_bytes = f.read()

    return {
        "title": title,
        "video": video_bytes,
        "mp3": mp3_bytes,
        "thumb": thumb_bytes,
    }


def download_facebook_fallback(url, tmp_dir):
    """វិធីបម្រុងសម្រាប់ទាញយក Facebook Reels/Video ដោយមិនបាច់ពឹង yt-dlp"""
    target = resolve_redirects(url)
    headers = {
        "User-Agent": UA["User-Agent"],
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Sec-Fetch-Mode": "navigate",
    }
    raw_html = fetch(urllib.request.Request(target, headers=headers), 30).decode("utf-8", "replace")

    def unescape_fb_url(u):
        u = u.replace("\\/", "/").replace("\\u0025", "%").replace("\\u0026", "&").replace("&amp;", "&")
        try:
            u = json.loads(f'"{u}"')
        except Exception:
            pass
        return u

    video_url = None
    for pat in (
        r'"playable_url_quality_hd":"(https:[^"]+)"',
        r'"browser_native_hd_url":"(https:[^"]+)"',
        r'"hd_src":"(https:[^"]+)"',
        r'"playable_url":"(https:[^"]+)"',
        r'"browser_native_sd_url":"(https:[^"]+)"',
        r'"sd_src":"(https:[^"]+)"',
        r'<meta[^>]+property="og:video(?::url)?"[^>]+content="([^"]+)"',
    ):
        m = re.search(pat, raw_html)
        if m:
            video_url = unescape_fb_url(m.group(1))
            break

    if not video_url:
        raise RuntimeError(
            "Facebook មិនអនុញ្ញាតឱ្យទាញយក Link នេះដោយផ្ទាល់ (អាចជាវីដេអូ Private ឬត្រូវការ yt-dlp ចុងក្រោយ: pip install -U yt-dlp)"
        )

    title = "Facebook Video"
    tm = re.search(r'<meta[^>]+property="og:title"[^>]+content="([^"]+)"', raw_html) or re.search(
        r"<title>([^<]+)</title>", raw_html
    )
    if tm:
        title = html.unescape(tm.group(1)).strip()[:120]

    video_bytes = fetch(urllib.request.Request(video_url, headers=UA), 120)
    video_path = os.path.join(tmp_dir, "fb.mp4")
    with open(video_path, "wb") as f:
        f.write(video_bytes)

    thumb_bytes = None
    im = re.search(r'<meta[^>]+property="og:image"[^>]+content="([^"]+)"', raw_html)
    if im:
        try:
            thumb_bytes = resize_thumb_bytes(
                fetch(urllib.request.Request(unescape_fb_url(im.group(1)), headers=UA), 30), tmp_dir
            )
        except Exception:
            thumb_bytes = None
    if not thumb_bytes:
        thumb_bytes = extract_thumbnail_from_video(video_path, os.path.join(tmp_dir, "thumb_ext.jpg"))

    thumb_jpg = os.path.join(tmp_dir, "thumb_final.jpg")
    if thumb_bytes:
        with open(thumb_jpg, "wb") as f:
            f.write(thumb_bytes)
    else:
        thumb_jpg = None

    mp3_bytes = make_mp3_from_video(video_path, os.path.join(tmp_dir, "audio.mp3"), thumb_jpg)
    return {
        "title": title,
        "video": video_bytes,
        "mp3": mp3_bytes,
        "thumb": thumb_bytes,
    }


def download_tiktok_tikwm(url, tmp_dir):
    api_url = "https://www.tikwm.com/api/?url=" + urllib.parse.quote(url, safe="")
    res = json.loads(fetch(urllib.request.Request(api_url, headers=UA), 30))
    if res.get("code") != 0 or not res.get("data"):
        raise RuntimeError(res.get("msg") or "មិនអាចទាញយក TikTok ពី Link នេះបានទេ")
    d = res["data"]
    title = (d.get("title") or "TikTok Video").strip()
    play_url = d.get("play") or d.get("wmplay")
    if not play_url:
        raise RuntimeError("រកមិនឃើញ Link វីដេអូ TikTok")
    video_bytes = fetch(urllib.request.Request(play_url, headers=UA), 120)

    thumb_bytes = None
    cover_url = d.get("cover") or d.get("origin_cover")
    if cover_url:
        try:
            thumb_bytes = resize_thumb_bytes(fetch(urllib.request.Request(cover_url, headers=UA), 30), tmp_dir)
        except Exception:
            thumb_bytes = None

    video_path = os.path.join(tmp_dir, "tik.mp4")
    with open(video_path, "wb") as f:
        f.write(video_bytes)
    if not thumb_bytes:
        thumb_bytes = extract_thumbnail_from_video(video_path, os.path.join(tmp_dir, "thumb_ext.jpg"))

    thumb_jpg = os.path.join(tmp_dir, "thumb_final.jpg")
    if thumb_bytes:
        with open(thumb_jpg, "wb") as f:
            f.write(thumb_bytes)
    else:
        thumb_jpg = None

    mp3_bytes = make_mp3_from_video(video_path, os.path.join(tmp_dir, "audio.mp3"), thumb_jpg)
    if not mp3_bytes and d.get("music"):
        try:
            mp3_bytes = fetch(urllib.request.Request(d["music"], headers=UA), 60)
        except Exception:
            mp3_bytes = None

    return {
        "title": title,
        "video": video_bytes,
        "mp3": mp3_bytes,
        "thumb": thumb_bytes,
    }


def search_youtube(query, limit=5):
    """ស្វែងរកបទចម្រៀង/វីដេអូលើ YouTube"""
    yt_cmd = find_ytdlp_cmd()
    if yt_cmd:
        try:
            r = subprocess.run(
                yt_cmd + [f"ytsearch{limit}:{query}", "--dump-json", "--flat-playlist", "--no-warnings"],
                capture_output=True,
                text=True,
                timeout=30,
            )
            results = []
            for line in r.stdout.splitlines():
                if not line.strip():
                    continue
                d = json.loads(line)
                vid = d.get("id")
                title = (d.get("title") or "").strip()
                dur = d.get("duration_string") or ""
                if vid and title:
                    results.append(
                        {
                            "id": vid,
                            "title": title[:80],
                            "duration": dur,
                            "url": f"https://www.youtube.com/watch?v={vid}",
                        }
                    )
            if results:
                return results[:limit]
        except Exception:
            pass

    # វិធីបម្រុង: ស្វែងរកតាមទំព័រ YouTube ដោយផ្ទាល់
    search_url = "https://www.youtube.com/results?search_query=" + urllib.parse.quote(query)
    raw = fetch(urllib.request.Request(search_url, headers=UA), 25).decode("utf-8", "replace")
    m = re.search(r"var ytInitialData = (\{.*?\});</script>", raw)
    if not m:
        return []
    data = json.loads(m.group(1))
    results = []

    def walk(obj):
        if len(results) >= limit:
            return
        if isinstance(obj, dict):
            vr = obj.get("videoRenderer")
            if isinstance(vr, dict) and vr.get("videoId"):
                vid = vr["videoId"]
                runs = (vr.get("title") or {}).get("runs") or []
                title = "".join(x.get("text", "") for x in runs).strip()
                dur = ((vr.get("lengthText") or {}).get("simpleText") or "").strip()
                if title:
                    results.append(
                        {
                            "id": vid,
                            "title": title[:80],
                            "duration": dur,
                            "url": f"https://www.youtube.com/watch?v={vid}",
                        }
                    )
                return
            for v in obj.values():
                walk(v)
        elif isinstance(obj, list):
            for v in obj:
                walk(v)

    walk(data)
    return results[:limit]


def process_download(chat_id, user, url):
    plat_key, plat_name = detect_platform(url)
    if not plat_key:
        return False

    clear_last_ui(chat_id)

    wait_msg = call(
        "sendMessage",
        {"chat_id": chat_id, "text": "⏳ កំពង់ដោនឡូតវីដេអូចេញពីលីងអោយអ្នកហើយរង់ចាំបន្តិចទៅ!"},
    )
    wait_mid = wait_msg["result"]["message_id"]

    drop_mid = None
    try:
        action(chat_id, "upload_video")
        if plat_key == "facebook":
            url = resolve_redirects(url)
        with tempfile.TemporaryDirectory(prefix="vben_dl_") as tmp_dir:
            data = None
            yt_err = None
            if find_ytdlp_cmd():
                try:
                    data = download_via_ytdlp(url, tmp_dir)
                except Exception as e:
                    yt_err = e
                    if plat_key not in ("tiktok", "facebook"):
                        raise e
            if data is None:
                if plat_key == "tiktok":
                    data = download_tiktok_tikwm(url, tmp_dir)
                elif plat_key == "facebook":
                    try:
                        data = download_facebook_fallback(url, tmp_dir)
                    except Exception as fb_err:
                        raise RuntimeError(str(yt_err or fb_err)) from None
                else:
                    raise RuntimeError(
                        f"សម្រាប់ {plat_name} ត្រូវការដំឡើង yt-dlp លើម៉ាស៊ីន Server (pip install yt-dlp)"
                    )

        delete_msg_safe(chat_id, wait_mid)
        wait_mid = None
        drop_msg = call(
            "sendMessage",
            {"chat_id": chat_id, "text": "📤បានទាញជោគជ័យហើយកំពងទម្លាក់អោយអ្នក!"},
        )
        drop_mid = drop_msg["result"]["message_id"]

        title = data.get("title") or f"{plat_name} Video"
        safe_name = sanitize_filename(title, plat_name)
        thumb_bytes = data.get("thumb")

        # ទម្លាក់វីដេអូ (មានចំណងជើង + រូបភាព Thumbnail)
        v_params = {
            "chat_id": chat_id,
            "caption": f"🎬 <b>{html.escape(title)}</b>\n📌 {plat_name}",
            "parse_mode": "HTML",
            "supports_streaming": "true",
        }
        v_files = {"video": (f"{safe_name}.mp4", data["video"], "video/mp4")}
        if thumb_bytes:
            v_params["thumbnail"] = "attach://thumbnail"
            v_files["thumbnail"] = ("thumb.jpg", thumb_bytes, "image/jpeg")
        upload_multi("sendVideo", v_params, v_files)

        # ទម្លាក់ MP3 ភ្លាមៗ (ឈ្មោះចំណងជើង + ឈ្មោះ Platform + រូបភាព Thumbnail)
        if data.get("mp3"):
            a_params = {
                "chat_id": chat_id,
                "title": title[:120],
                "performer": plat_name,
            }
            a_files = {"audio": (f"{safe_name}.mp3", data["mp3"], "audio/mpeg")}
            if thumb_bytes:
                a_params["thumbnail"] = "attach://thumbnail"
                a_files["thumbnail"] = ("thumb.jpg", thumb_bytes, "image/jpeg")
            upload_multi("sendAudio", a_params, a_files)

        count_stat(user, plat_key)
    except Exception as e:
        if wait_mid:
            delete_msg_safe(chat_id, wait_mid)
            wait_mid = None
        send_text(chat_id, f"⚠️ ទាញយកមិនបានសម្រេច: {e}", BACK)
    finally:
        if wait_mid:
            delete_msg_safe(chat_id, wait_mid)
        if drop_mid:
            delete_msg_safe(chat_id, drop_mid)
    return True


# ---------- Admin Panel ----------
def admin_menu(chat_id, msg=None):
    rows = [
        [btn("📊 ស្ថិតិ", "ad:stats"), btn("📢 Broadcast", "ad:bc")],
        [btn("📝 Edit Welcome", "ad:welcome"), btn("🎬 Edit Video/Photo/GIF", "ad:wmedia")],
        [btn("🏠 ទំព័រដើម", "m")],
    ]
    show(chat_id, "⚙️ <b>ADMIN PANEL</b>\nសូមជ្រើសរើសមុខងារ:", kb(rows), msg)


ADM_BACK = kb([[btn("⬅️ Admin Panel", "adm")]])


def admin_stats(chat_id, msg):
    users = DB["users"]
    today = now().strftime("%Y-%m-%d")
    active = sum(1 for u in users.values() if (u.get("last") or "").startswith(today))
    st = DB["stats"]
    text = (
        "📊 <b>ស្ថិតិ Bot</b>\n\n"
        f"👥 អ្នកប្រើសរុប: <b>{len(users)}</b>\n"
        f"🟢 សកម្មថ្ងៃនេះ: <b>{active}</b>\n\n"
        f"🎵 TikTok ទាញយក: <b>{st.get('tiktok', 0)}</b>\n"
        f"📘 Facebook ទាញយក: <b>{st.get('facebook', 0)}</b>\n"
        f"📸 Instagram ទាញយក: <b>{st.get('instagram', 0)}</b>\n"
        f"▶️ YouTube ទាញយក: <b>{st.get('youtube', 0)}</b>\n"
        f"🎙 សំឡេង AI: <b>{st.get('voice', 0)}</b>"
    )
    show(chat_id, text, ADM_BACK, msg)


def admin_wmedia_menu(chat_id, msg=None):
    wm = DB["settings"].get("welcome_media") or {}
    mtype = wm.get("type") or "គ្មាន"
    rows = [
        [btn("📤 ផ្ញើ Video / Photo / GIF ថ្មី", "ad:wmedia_set")],
    ]
    if wm.get("type"):
        rows.append([btn("🗑 លុប Media Welcome", "ad:wmedia_del", "danger")])
    rows.append([btn("⬅️ Admin Panel", "adm")])
    show(
        chat_id,
        f"🎬 <b>Edit Welcome Media</b>\n\nប្រភេទបច្ចុប្បន្ន: <b>{html.escape(mtype.upper())}</b>\n"
        "ពេល User ចុច /start នឹងបង្ហាញ Video / Photo / GIF នេះភ្ជាប់ជាមួយសារស្វាគមន៍។",
        kb(rows),
        msg,
    )


def handle_admin_input(msg, user):
    uid = user["id"]
    st = STATE.get(uid) or {}
    mode = st.get("mode", "")
    if not mode.startswith("a_"):
        return False
    chat_id = msg["chat"]["id"]
    text = (msg.get("text") or "").strip()

    if mode == "a_bc":
        STATE.pop(uid, None)
        ok = fail = 0
        send_text(chat_id, "📢 កំពុងផ្ញើ Broadcast...")
        for tid, u in list(DB["users"].items()):
            if u.get("banned"):
                continue
            try:
                call("copyMessage", {"chat_id": tid, "from_chat_id": chat_id, "message_id": msg["message_id"]})
                ok += 1
            except HttpErr as e:
                fail += 1
                if e.code == 429:
                    time.sleep(e.retry_after + 1)
            except Exception:
                fail += 1
            time.sleep(0.05)
        send_text(chat_id, f"✅ Broadcast រួចរាល់\nជោគជ័យ: {ok}\nបរាជ័យ: {fail}", ADM_BACK)
        return True

    if mode == "a_welcome":
        STATE.pop(uid, None)
        if text.lower() == "reset":
            DB["settings"]["welcome"] = ""
            save_db()
            send_text(chat_id, "✅ បានត្រឡប់ទៅសារស្វាគមន៍ដើមវិញ", ADM_BACK)
        elif text:
            DB["settings"]["welcome"] = text
            save_db()
            send_text(chat_id, "✅ បានកែសារស្វាគមន៍ថ្មីរួចរាល់", ADM_BACK)
        else:
            send_text(chat_id, "⚠️ សូមផ្ញើអត្ថបទ ឬពាក្យ reset", ADM_BACK)
        return True

    if mode == "a_wmedia":
        mtype, fid = None, None
        if msg.get("animation"):
            mtype, fid = "gif", msg["animation"]["file_id"]
        elif msg.get("video"):
            mtype, fid = "video", msg["video"]["file_id"]
        elif msg.get("photo"):
            mtype, fid = "photo", msg["photo"][-1]["file_id"]
        if not fid:
            send_text(chat_id, "⚠️ សូមផ្ញើជា Video, Photo ឬ GIF (ឬ /cancel ដើម្បីបោះបង់)")
            return True
        STATE.pop(uid, None)
        DB["settings"]["welcome_media"] = {"type": mtype, "file_id": fid}
        save_db()
        send_text(chat_id, f"✅ បានដាក់ {mtype.upper()} សម្រាប់ Welcome រួចរាល់!", ADM_BACK)
        return True

    return False


# ---------- Handlers ----------
def handle_message(msg):
    chat = msg["chat"]
    user = msg.get("from") or {}
    if chat["type"] != "private" or not user:
        return
    u = get_user(user)
    if u.get("banned") and not is_admin(user):
        return
    uid, chat_id = user["id"], chat["id"]
    text = (msg.get("text") or "").strip()
    cmd = text.split()[0].split("@")[0].lower() if text.startswith("/") else ""

    if cmd in ("/start", "/menu"):
        STATE.pop(uid, None)
        delete_msg_safe(chat_id, msg["message_id"])
        send_welcome(chat_id, user)
        save_db()
        return

    if cmd == "/cancel":
        STATE.pop(uid, None)
        delete_msg_safe(chat_id, msg["message_id"])
        send_text(chat_id, "✅ បានបោះបង់", BACK)
        return

    if cmd == "/admin" and is_admin(user):
        STATE.pop(uid, None)
        delete_msg_safe(chat_id, msg["message_id"])
        admin_menu(chat_id)
        return

    if is_admin(user) and handle_admin_input(msg, user):
        return

    # 1. ពិនិត្យមើលថា user ផ្ញើ Link TikTok / Facebook / Instagram / YouTube ឬអត់
    m = URL_RE.search(text)
    if m:
        url = m.group(0)
        plat_key, _ = detect_platform(url)
        if plat_key:
            STATE.pop(uid, None)
            process_download(chat_id, user, url)
            return

    # 2. បើកំពុងនៅក្នុងមុខងារ សំឡេង AI
    st = STATE.get(uid)
    if st and st.get("mode") == "voice":
        run_voice_feature(chat_id, user, text, st)
        return

    # 3. បើវាយជាឈ្មោះបទចម្រៀង/អក្សរ → ស្វែងរកលើ YouTube ឲ្យជ្រើសរើសទាញយកភ្លាម
    if text and not text.startswith("/"):
        clear_last_ui(chat_id)
        wait_msg = call("sendMessage", {"chat_id": chat_id, "text": f"🔎 កំពុងស្វែងរក «{text[:60]}» លើ YouTube..."})
        wait_mid = wait_msg["result"]["message_id"]
        try:
            items = search_youtube(text, limit=5)
        except Exception:
            items = []
        delete_msg_safe(chat_id, wait_mid)
        if not items:
            send_text(chat_id, "⚠️ រកមិនឃើញលទ្ធផលលើ YouTube ទេ សូមសាកល្បងឈ្មោះផ្សេង ឬផ្ញើ Link មកផ្ទាល់។", BACK)
            return
        YT_CACHE[uid] = items
        rows = []
        for idx, it in enumerate(items):
            dur = f" [{it['duration']}]" if it.get("duration") else ""
            rows.append([btn(f"🎵 {it['title'][:45]}{dur}", f"yt:{idx}")])
        rows.append([btn("🏠 ម៉ឺនុយ", "m")])
        send_text(
            chat_id,
            f"🔎 <b>លទ្ធផលស្វែងរក YouTube:</b> <i>{html.escape(text[:60])}</i>\n👇 ចុចលើបទដែលចង់ទាញយក:",
            kb(rows),
            "HTML",
        )
        return

    delete_msg_safe(chat_id, msg["message_id"])
    send_welcome(chat_id, user)


def _answer_cb(cid):
    try:
        call("answerCallbackQuery", {"callback_query_id": cid}, 15)
    except Exception:
        pass


def handle_callback(cb):
    ASYNC_POOL.submit(_answer_cb, cb["id"])
    msg = cb.get("message")
    user = cb["from"]
    if not msg:
        return
    u = get_user(user)
    if u.get("banned") and not is_admin(user):
        return
    chat_id, uid = msg["chat"]["id"], user["id"]
    data = cb.get("data") or ""
    p = data.split(":")

    if data == "m":
        STATE.pop(uid, None)
        send_welcome(chat_id, user, msg)
    elif data == "f:voice":
        STATE.pop(uid, None)
        show_voice_menu(chat_id, msg)
    elif data == "nv":
        lang_picker(chat_id, msg)
    elif p[0] == "vl" and len(p) == 2 and p[1] in VOICE_LANGS:
        STATE[uid] = {"mode": "voice", "lang": p[1]}
        show(
            chat_id,
            f"🔊 {VOICE_LANGS[p[1]]}\n\n✍️ វាយអក្សរដែលចង់ឲ្យអាន (អតិបរមា ១០០០ តួ)\n"
            "📁 លទ្ធផលនឹងផ្ញើចេញជា File ឈ្មោះ <b>Kailangsupport</b>",
            BACK,
            msg,
        )
    elif p[0] == "vo" and len(p) == 2 and p[1] in VOICES:
        STATE[uid] = {"mode": "voice", "vname": p[1]}
        show(
            chat_id,
            f"🎙 {VOICES[p[1]]}\n\n✍️ វាយអក្សរដែលចង់ឲ្យអាន (អតិបរមា ៦០០ តួ)\n"
            "📁 លទ្ធផលនឹងផ្ញើចេញជា File ឈ្មោះ <b>Kailang_Support</b>",
            kb([[btn("🎙 ប្តូរសំឡេង", "f:voice")], [btn("🏠 ម៉ឺនុយ", "m")]]),
            msg,
        )
    elif p[0] == "yt" and len(p) == 2 and p[1].isdigit():
        idx = int(p[1])
        items = YT_CACHE.get(uid) or []
        if 0 <= idx < len(items):
            delete_msg_safe(chat_id, msg["message_id"])
            LAST_UI_MSG.pop(chat_id, None)
            process_download(chat_id, user, items[idx]["url"])
        else:
            send_text(chat_id, "⚠️ ទិន្នន័យស្វែងរកផុតកំណត់ សូមវាយឈ្មោះបទម្តងទៀត", BACK)
    elif not is_admin(user):
        return
    elif data == "adm":
        STATE.pop(uid, None)
        admin_menu(chat_id, msg)
    elif data == "ad:stats":
        admin_stats(chat_id, msg)
    elif data == "ad:bc":
        STATE[uid] = {"mode": "a_bc"}
        show(
            chat_id,
            "📢 <b>Broadcast</b>\n\nផ្ញើសារដែលចង់ផ្សាយទៅគ្រប់ User ទាំងអស់\n"
            "(គាំទ្រ Voice / Text / Photo / Video / Document)\n/cancel ដើម្បីបោះបង់",
            kb([[btn("⬅️ បោះបង់", "adm")]]),
            msg,
        )
    elif data == "ad:welcome":
        STATE[uid] = {"mode": "a_welcome"}
        show(
            chat_id,
            "📝 <b>Edit Welcome</b>\n\nផ្ញើអត្ថបទស្វាគមន៍ថ្មី (គាំទ្រ HTML)\n"
            "ឬផ្ញើ <code>reset</code> ដើម្បីត្រឡប់ទៅអត្ថបទដើម",
            kb([[btn("⬅️ បោះបង់", "adm")]]),
            msg,
        )
    elif data == "ad:wmedia":
        admin_wmedia_menu(chat_id, msg)
    elif data == "ad:wmedia_set":
        STATE[uid] = {"mode": "a_wmedia"}
        show(
            chat_id,
            "🎬 <b>ផ្ញើ Video / Photo / GIF ថ្មី</b>\n\nសូមផ្ញើ Video, Photo ឬ GIF ដែលចង់ដាក់ពេល User ចុច /start",
            kb([[btn("⬅️ បោះបង់", "ad:wmedia")]]),
            msg,
        )
    elif data == "ad:wmedia_del":
        DB["settings"]["welcome_media"] = {"type": "", "file_id": ""}
        save_db()
        admin_wmedia_menu(chat_id, msg)


def handle(update):
    if update.get("message"):
        handle_message(update["message"])
    if update.get("callback_query"):
        handle_callback(update["callback_query"])


def safe_handle(update):
    try:
        if update.get("callback_query"):
            handle(update)
        else:
            src = (update.get("message") or {}).get("from") or {}
            with ULOCKS[src.get("id", 0)]:
                handle(update)
    except Exception:
        print("Handle error:")
        traceback.print_exc()


def single_instance():
    lock = socket.socket()
    try:
        lock.bind(("127.0.0.1", INSTANCE_LOCK_PORT))
    except OSError:
        print("⚠️ bot នេះកំពុងដំណើរការរួចហើយ!")
        sys.exit(1)
    return lock


def main():
    _lock = single_instance()
    while True:
        try:
            me = call("getMe")
            break
        except HttpErr as e:
            if e.code == 401:
                print("❌ TOKEN ខុស ឬត្រូវបាន revoke។")
                sys.exit(1)
            print("getMe error:", e)
            time.sleep(5)
    print("Bot ដំណើរការហើយ: @" + me["result"]["username"])
    try:
        call("deleteWebhook")
        call(
            "setMyCommands",
            {
                "commands": json.dumps(
                    [
                        {"command": "start", "description": "ចាប់ផ្តើម / ម៉ឺនុយដើម"},
                        {"command": "cancel", "description": "បោះបង់"},
                    ]
                )
            },
        )
    except Exception:
        pass

    offset = 0
    while True:
        try:
            res = call(
                "getUpdates",
                {"offset": offset, "timeout": 30, "allowed_updates": json.dumps(["message", "callback_query"])},
                60,
            )
            for u in res.get("result", []):
                offset = u["update_id"] + 1
                (FAST_POOL if u.get("callback_query") else MSG_POOL).submit(safe_handle, u)
        except KeyboardInterrupt:
            print("បិទ bot")
            break
        except HttpErr as e:
            if e.code == 429:
                time.sleep(e.retry_after + 1)
            elif e.code == 409:
                print("⚠️ 409: មាន bot ផ្សេងកំពុងប្រើ token ដូចគ្នា។")
                time.sleep(10)
            else:
                print("Error:", e)
                time.sleep(3)
        except Exception as e:
            print("Error:", e)
            time.sleep(3)


if __name__ == "__main__":
    main()
