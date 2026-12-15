import asyncio
import html
import os
import re
import sqlite3
import time

import aiohttp
from aiohttp import web
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from telegram.ext import Application, CommandHandler, ContextTypes

# ============================================================
#  কনফিগারেশন
# ============================================================
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
WEBAPP_URL = os.getenv("WEBAPP_URL", "").rstrip("/")
DB_PATH = "tempmail_multi.db"
GM_API = "https://api.guerrillamail.com/ajax.php"

VALID_DOMAINS = {
    "cs.email",
    "grr.la",
    "spam4.me",
    "pokemail.net",
    "dismail.top",
    "guerrillamailblock.com",
    "sharklasers.com",
    "guerrillamail.com",
    "guerrillamail.net",
    "guerrillamail.org",
    "guerrillamail.biz",
    "guerrillamail.de",
}

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
}

CORS_HEADERS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET, POST, DELETE, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type, X-Telegram-Init-Data",
}


# ============================================================
#  ডাটাবেজ
# ============================================================
def _db_init():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS mailboxes (
                email TEXT PRIMARY KEY,
                sid_token TEXT NOT NULL,
                username TEXT,
                domain TEXT,
                expires_at REAL NOT NULL,
                created_at REAL NOT NULL
            )
            """
        )
        conn.commit()


def _db_get(email: str):
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute(
            "SELECT email, sid_token, username, domain, expires_at FROM mailboxes WHERE email = ?",
            (email.lower(),),
        )
        return cur.fetchone()


def _db_save(email: str, sid: str, username: str, domain: str, expires_at: float):
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            INSERT INTO mailboxes (email, sid_token, username, domain, expires_at, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(email) DO UPDATE SET
                sid_token = excluded.sid_token,
                username = excluded.username,
                domain = excluded.domain,
                expires_at = excluded.expires_at
            """,
            (email.lower(), sid, username, domain, expires_at, time.time()),
        )
        conn.commit()


def _db_extend(email: str, seconds: float):
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute(
            "SELECT expires_at FROM mailboxes WHERE email = ?", (email.lower(),)
        )
        row = cur.fetchone()
        if row:
            new_exp = max(time.time(), row[0]) + seconds
            conn.execute(
                "UPDATE mailboxes SET expires_at = ? WHERE email = ?",
                (new_exp, email.lower()),
            )
            conn.commit()
            return new_exp
    return time.time() + seconds


def _db_delete(email: str):
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("DELETE FROM mailboxes WHERE email = ?", (email.lower(),))
        conn.commit()


# ============================================================
#  GuerrillaMail API
# ============================================================
async def gm_call(session: aiohttp.ClientSession, params: dict):
    base = {"lang": "en", "agent": "Mozilla/5.0"}
    base.update(params)
    async with session.get(GM_API, params=base, headers=HEADERS) as resp:
        resp.raise_for_status()
        return await resp.json(content_type=None)


def guess_icon_color(sender: str):
    s = (sender or "").lower()
    if "telegram" in s:
        return "fa-brands fa-telegram", "#2aabee"
    if "facebook" in s or "meta" in s:
        return "fa-brands fa-facebook-f", "#1877f2"
    if "google" in s:
        return "fa-brands fa-google", "#ea4335"
    if "amazon" in s:
        return "fa-brands fa-amazon", "#ff9900"
    if "github" in s:
        return "fa-brands fa-github", "#24292e"
    return "fa-solid fa-envelope", "#64748b"


def extract_otp(text: str):
    if not text:
        return None
    m = re.search(r"\b(\d{4,8})\b", text)
    return m.group(1) if m else None


def clean_html(raw: str) -> str:
    s = re.sub(r"<[^>]+>", " ", raw or "")
    s = re.sub(r"\s+", " ", s).strip()
    return s


async def create_or_resolve_mailbox(session, username: str, domain: str):
    domain = domain if domain in VALID_DOMAINS else "cs.email"
    username = re.sub(r"[^a-z0-9._]", "", (username or "").lower())[:20]

    # সঠিক ডোমেইনের জন্য সেশন তৈরি
    data = await gm_call(
        session, {"f": "get_email_address", "site": domain}
    )
    sid = data.get("sid_token")
    if not sid:
        raise RuntimeError("GuerrillaMail session পাওয়া যায়নি")

    if username:
        res = await gm_call(
            session,
            {
                "f": "set_email_user",
                "email_user": username,
                "sid_token": sid,
                "site": domain,
            },
        )
        email_addr = res.get("email_addr") or data.get("email_addr")
    else:
        email_addr = data.get("email_addr")

    if not email_addr or "@" not in email_addr:
        raise RuntimeError("ইমেইল ঠিকানা তৈরি ব্যর্থ")

    email_addr = email_addr.lower()
    local, real_dom = email_addr.split("@", 1)
    expires_at = time.time() + 3599
    await asyncio.to_thread(_db_save, email_addr, sid, local, real_dom, expires_at)
    return email_addr, sid, expires_at


async def get_sid_for_email(session, email: str):
    email = email.lower()
    row = await asyncio.to_thread(_db_get, email)
    if row:
        return row[1]

    if "@" not in email:
        raise RuntimeError("অবৈধ ইমেইল")
    local, domain = email.split("@", 1)
    _, sid, _ = await create_or_resolve_mailbox(session, local, domain)
    return sid


# ============================================================
#  Mini App API
# ============================================================
@web.middleware
async def cors_middleware(request, handler):
    if request.method == "OPTIONS":
        return web.Response(headers=CORS_HEADERS)
    try:
        resp = await handler(request)
    except Exception as e:
        resp = web.json_response({"error": str(e)}, status=500)
    resp.headers.update(CORS_HEADERS)
    return resp


async def api_health(request):
    return web.json_response({"status": "ok"})


async def api_new_email(request):
    domain = request.query.get("domain", "cs.email")
    username = request.query.get("username", "") or f"user{int(time.time()) % 100000}"

    async with aiohttp.ClientSession() as session:
        email, _, expires_at = await create_or_resolve_mailbox(session, username, domain)

    expires_in = max(60, int(expires_at - time.time()))
    return web.json_response({"email": email, "expires_in": expires_in})


async def api_inbox(request):
    email = request.query.get("email", "").lower()
    if not email or "@" not in email:
        return web.json_response({"messages": []})

    async with aiohttp.ClientSession() as session:
        sid = await get_sid_for_email(session, email)
        data = await gm_call(session, {"f": "get_email_list", "offset": "0", "sid_token": sid})

    messages = []
    for m in data.get("list", []):
        sender = m.get("mail_from") or "Unknown"
        subject = m.get("mail_subject") or "(No Subject)"
        excerpt = m.get("mail_excerpt") or ""
        ts = int(float(m.get("mail_timestamp") or time.time()) * 1000)
        mid = str(m.get("mail_id"))
        otp = extract_otp(subject + " " + excerpt)
        icon, color = guess_icon_color(sender)
        unread = str(m.get("mail_read", "0")) == "0"
        messages.append(
            {
                "id": mid,
                "sender": sender,
                "icon": icon,
                "color": color,
                "subject": subject,
                "body": clean_html(excerpt),
                "otp": otp,
                "valid": 5,
                "ts": ts,
                "unread": unread,
            }
        )

    return web.json_response({"messages": messages})


async def api_read_message(request):
    mid = request.match_info["id"]
    email = request.query.get("email", "").lower()
    if not email:
        return web.json_response({"error": "email missing"}, status=400)

    async with aiohttp.ClientSession() as session:
        sid = await get_sid_for_email(session, email)
        m = await gm_call(session, {"f": "fetch_email", "email_id": mid, "sid_token": sid})

    sender = m.get("mail_from") or "Unknown"
    subject = m.get("mail_subject") or "(No Subject)"
    body = clean_html(m.get("mail_body") or "")
    otp = extract_otp(subject + " " + body)
    icon, color = guess_icon_color(sender)
    ts = int(float(m.get("mail_timestamp") or time.time()) * 1000)

    return web.json_response(
        {
            "message": {
                "id": str(mid),
                "sender": sender,
                "icon": icon,
                "color": color,
                "subject": subject,
                "body": body[:3000],
                "otp": otp,
                "valid": 5,
                "ts": ts,
                "unread": False,
            }
        }
    )


async def api_delete_message(request):
    mid = request.match_info["id"]
    email = request.query.get("email", "").lower()
    if not email:
        return web.json_response({"ok": False}, status=400)

    async with aiohttp.ClientSession() as session:
        sid = await get_sid_for_email(session, email)
        await gm_call(session, {"f": "del_email", "email_ids[]": mid, "sid_token": sid})

    return web.json_response({"ok": True})


async def api_delete_all(request):
    email = request.query.get("email", "").lower()
    if not email:
        return web.json_response({"ok": False}, status=400)

    async with aiohttp.ClientSession() as session:
        sid = await get_sid_for_email(session, email)
        data = await gm_call(session, {"f": "get_email_list", "offset": "0", "sid_token": sid})
        for x in data.get("list", []):
            await gm_call(session, {"f": "del_email", "email_ids[]": str(x["mail_id"]), "sid_token": sid})

    return web.json_response({"ok": True})


async def api_change_domain(request):
    body = await request.json()
    old_email = (body.get("email") or "").lower()
    new_domain = body.get("domain") or "cs.email"
    if new_domain not in VALID_DOMAINS:
        return web.json_response({"error": "Unsupported domain"}, status=400)

    username = old_email.split("@")[0] if "@" in old_email else "user123"

    async with aiohttp.ClientSession() as session:
        # পুরনো ডাটাবেজ এন্ট্রি মুছে নতুন ডোমেইনে সেশন তৈরি
        await asyncio.to_thread(_db_delete, old_email)
        email, _, _ = await create_or_resolve_mailbox(session, username, new_domain)

    return web.json_response({"email": email})


async def api_extend(request):
    body = await request.json()
    email = (body.get("email") or "").lower()
    seconds = float(body.get("seconds") or 600)
    new_exp = await asyncio.to_thread(_db_extend, email, seconds)
    return web.json_response({"ok": True, "expires_in": max(60, int(new_exp - time.time()))})


async def api_username(request):
    body = await request.json()
    username = body.get("username") or "user123"
    domain = body.get("domain") or "cs.email"
    if domain not in VALID_DOMAINS:
        domain = "cs.email"

    async with aiohttp.ClientSession() as session:
        email, _, _ = await create_or_resolve_mailbox(session, username, domain)

    return web.json_response({"email": email})


async def api_delete_account(request):
    body = await request.json()
    email = (body.get("email") or "").lower()
    row = await asyncio.to_thread(_db_get, email)
    if row:
        async with aiohttp.ClientSession() as session:
            try:
                await gm_call(session, {"f": "forget_me", "sid_token": row[1]})
            except Exception:
                pass
        await asyncio.to_thread(_db_delete, email)
    return web.json_response({"ok": True})


# ============================================================
#  মেইল পাঠানোর API (Compose / Send)
# ============================================================
async def api_send_email(request):
    body = await request.json()
    email = (body.get("email") or "").lower().strip()
    to_addr = (body.get("to") or "").strip()
    subject = (body.get("subject") or "").strip()
    message_body = (body.get("body") or "").strip()

    if not email or "@" not in email:
        return web.json_response({"ok": False, "error": "Invalid sender email"}, status=400)
    if not to_addr or "@" not in to_addr:
        return web.json_response({"ok": False, "error": "Invalid recipient email"}, status=400)
    if not subject or not message_body:
        return web.json_response({"ok": False, "error": "Subject and body are required"}, status=400)

    async with aiohttp.ClientSession() as session:
        try:
            sid = await get_sid_for_email(session, email)
            domain = email.split("@")[1]

            params = {
                "f": "send_email",
                "from": email,
                "to": to_addr,
                "subject": subject,
                "body": message_body,
                "attach": "",
                "domain": domain,
                "sid_token": sid,
            }
            result = await gm_call(session, params)
        except Exception as e:
            return web.json_response({"ok": False, "error": str(e)}, status=500)

    # GuerrillaMail সফল হলে mail_id বা status রিটার্ন করে
    success = False
    if isinstance(result, dict):
        if result.get("mail_id") or result.get("status") in ("sent", "success", True):
            success = True
        elif result.get("error"):
            return web.json_response({"ok": False, "error": str(result.get("error"))}, status=400)

    if success:
        return web.json_response({"ok": True, "message": "Email sent"})
    return web.json_response({"ok": False, "error": "Failed to send email"}, status=500)


# ============================================================
#  Telegram Bot
# ============================================================
def webapp_keyboard():
    if WEBAPP_URL:
        return InlineKeyboardMarkup(
            [[InlineKeyboardButton("📬 Open Temp Mail Mini App", web_app=WebAppInfo(url=WEBAPP_URL))]]
        )
    return None


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "👋 <b>স্বাগতম Temp Mail Bot-এ!</b>\n\n"
        "নিচের বাটনে চেপে <b>Mini App</b> খুলুন—সেখানে ডোমেইন বাছাই, কপি, QR, "
        "OTP অটো-ডিটেকশন, মেইল পাঠানো (Compose) ও দুই ভাষার (বাংলা/English) সুবিধা পাবেন।"
    )
    await context.bot.send_message(
        update.effective_chat.id, text, parse_mode="HTML", reply_markup=webapp_keyboard()
    )


# ============================================================
#  Web Server + Telegram Setup
# ============================================================
async def on_startup(app_web: web.Application):
    await asyncio.to_thread(_db_init)

    ptb_app = app_web["ptb_app"]
    await ptb_app.initialize()
    await ptb_app.start()

    render_url = os.getenv("RENDER_EXTERNAL_URL", "").rstrip("/")
    if render_url:
        webhook_url = f"{render_url}/webhook"
        await ptb_app.bot.set_webhook(
            webhook_url, drop_pending_updates=True, allowed_updates=Update.ALL_TYPES
        )
        print(f"🌐 Webhook সেট: {webhook_url}")
    else:
        await ptb_app.updater.start_polling(drop_pending_updates=True)
        print("🤖 Polling মোডে চলছে")


async def on_shutdown(app_web: web.Application):
    ptb_app = app_web["ptb_app"]
    try:
        if ptb_app.updater and ptb_app.updater.running:
            await ptb_app.updater.stop()
    except Exception:
        pass
    try:
        await ptb_app.stop()
        await ptb_app.shutdown()
    except Exception:
        pass


async def telegram_webhook(request):
    ptb_app = request.app["ptb_app"]
    data = await request.json()
    update = Update.de_json(data, ptb_app.bot)
    await ptb_app.process_update(update)
    return web.Response(text="OK")


def build_web_app(ptb_app: Application) -> web.Application:
    app_web = web.Application(middlewares=[cors_middleware])
    app_web["ptb_app"] = ptb_app
    app_web.on_startup.append(on_startup)
    app_web.on_shutdown.append(on_shutdown)

    app_web.router.add_get("/api/health", api_health)
    app_web.router.add_get("/api/email/new", api_new_email)
    app_web.router.add_get("/api/inbox", api_inbox)
    app_web.router.add_get("/api/message/{id}", api_read_message)
    app_web.router.add_delete("/api/message/{id}", api_delete_message)
    app_web.router.add_delete("/api/inbox", api_delete_all)
    app_web.router.add_post("/api/domain", api_change_domain)
    app_web.router.add_post("/api/extend", api_extend)
    app_web.router.add_post("/api/username", api_username)
    app_web.router.add_post("/api/send", api_send_email)  # নতুন রুট
    app_web.router.add_delete("/api/account", api_delete_account)
    app_web.router.add_post("/webhook", telegram_webhook)
    return app_web


def main():
    if not BOT_TOKEN or BOT_TOKEN == "YOUR_BOT_TOKEN_HERE":
        print("❌ BOT_TOKEN সেট করুন!")
        return

    ptb_app = Application.builder().token(BOT_TOKEN).build()
    ptb_app.add_handler(CommandHandler("start", start_command))

    web_app = build_web_app(ptb_app)
    port = int(os.getenv("PORT", "10000"))
    web.run_app(web_app, host="0.0.0.0", port=port)


if __name__ == "__main__":
    main()
