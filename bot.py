import asyncio
import html
import os
import re
import secrets
import string

import aiohttp
import aiosqlite
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes,
)

# ============================================================
#  কনফিগারেশন
# ============================================================
BOT_TOKEN = os.getenv("BOT_TOKEN", "YOUR_BOT_TOKEN_HERE")
DB_PATH = "tempmail_bot.db"

API_BASES = ["https://api.mail.gw", "https://api.mail.tm"]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
    "Content-Type": "application/json",
}

_WORKING_BASE = None


# ============================================================
#  ডাটাবেজ হেল্পার
# ============================================================
async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                base_url TEXT NOT NULL,
                address TEXT NOT NULL,
                password TEXT NOT NULL,
                token TEXT NOT NULL,
                account_id TEXT NOT NULL
            )
            """
        )
        await db.commit()


async def get_user(user_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT base_url, address, password, token, account_id FROM users WHERE user_id = ?",
            (user_id,),
        ) as cur:
            return await cur.fetchone()


async def save_user(
    user_id: int, base_url: str, address: str, password: str, token: str, account_id: str
):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            INSERT INTO users (user_id, base_url, address, password, token, account_id)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                base_url = excluded.base_url,
                address = excluded.address,
                password = excluded.password,
                token = excluded.token,
                account_id = excluded.account_id
            """,
            (user_id, base_url, address, password, token, account_id),
        )
        await db.commit()


async def remove_user(user_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM users WHERE user_id = ?", (user_id,))
        await db.commit()


# ============================================================
#  Temp Mail API কল
# ============================================================
async def request_with_retry(session: aiohttp.ClientSession, method: str, url: str, **kwargs):
    headers = {**HEADERS, **kwargs.pop("headers", {})}
    resp = None
    for attempt in range(3):
        resp = await session.request(method, url, headers=headers, **kwargs)
        if resp.status == 429:
            await resp.release()
            await asyncio.sleep(1.5 * (attempt + 1))
            continue
        return resp
    return resp


async def get_working_domains(session: aiohttp.ClientSession):
    global _WORKING_BASE

    bases = []
    if _WORKING_BASE:
        bases.append(_WORKING_BASE)
    for b in API_BASES:
        if b not in bases:
            bases.append(b)

    last_error = None
    for base in bases:
        try:
            resp = await request_with_retry(session, "GET", f"{base}/domains")
            if resp.status == 200:
                data = await resp.json()
                domains = data.get("hydra:member", data.get("data", []))
                active = [d["domain"] for d in domains if d.get("isActive", True)]
                if active:
                    _WORKING_BASE = base
                    return base, active
            else:
                last_error = f"{base} -> HTTP {resp.status}"
        except Exception as e:
            last_error = f"{base} -> {e}"

    raise RuntimeError(f"কোনো সক্রিয় ডোমেইন পাওয়া যায়নি ({last_error})")


async def create_account(session: aiohttp.ClientSession, base: str, address: str, password: str):
    resp = await request_with_retry(
        session,
        "POST",
        f"{base}/accounts",
        json={"address": address, "password": password},
    )
    if resp.status not in (200, 201):
        text = await resp.text()
        raise RuntimeError(f"অ্যাকাউন্ট তৈরি ব্যর্থ ({resp.status}): {text[:150]}")
    return await resp.json()


async def get_token(session: aiohttp.ClientSession, base: str, address: str, password: str):
    resp = await request_with_retry(
        session,
        "POST",
        f"{base}/token",
        json={"address": address, "password": password},
    )
    if resp.status != 200:
        text = await resp.text()
        raise RuntimeError(f"টোকেন পাওয়া ব্যর্থ ({resp.status}): {text[:150]}")
    return await resp.json()


async def get_messages(session: aiohttp.ClientSession, base: str, token: str):
    resp = await request_with_retry(
        session,
        "GET",
        f"{base}/messages",
        headers={"Authorization": f"Bearer {token}"},
    )
    if resp.status != 200:
        text = await resp.text()
        raise RuntimeError(f"ইনবক্স লোড ব্যর্থ ({resp.status}): {text[:150]}")
    data = await resp.json()
    return data.get("hydra:member", data.get("data", []))


async def get_message(session: aiohttp.ClientSession, base: str, token: str, message_id: str):
    resp = await request_with_retry(
        session,
        "GET",
        f"{base}/messages/{message_id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    if resp.status != 200:
        raise RuntimeError(f"মেসেজ লোড ব্যর্থ ({resp.status})")
    return await resp.json()


async def delete_message(session: aiohttp.ClientSession, base: str, token: str, message_id: str):
    resp = await request_with_retry(
        session,
        "DELETE",
        f"{base}/messages/{message_id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    if resp.status not in (200, 204):
        raise RuntimeError(f"মেসেজ ডিলিট ব্যর্থ ({resp.status})")


async def delete_account(session: aiohttp.ClientSession, base: str, token: str, account_id: str):
    resp = await request_with_retry(
        session,
        "DELETE",
        f"{base}/accounts/{account_id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    if resp.status not in (200, 204):
        raise RuntimeError(f"অ্যাকাউন্ট ডিলিট ব্যর্থ ({resp.status})")


# ============================================================
#  ইউটিলিটি
# ============================================================
def random_username(length=10):
    chars = string.ascii_lowercase + string.digits
    return "".join(secrets.choice(chars) for _ in range(length))


def random_password(length=14):
    chars = string.ascii_letters + string.digits + "!@#$%^&*"
    return "".join(secrets.choice(chars) for _ in range(length))


def strip_html(text: str) -> str:
    clean = re.sub(r"<[^>]+>", " ", text)
    clean = re.sub(r"\s+", " ", clean).strip()
    return clean


def esc(text: str) -> str:
    return html.escape(text or "", quote=False)


def main_menu():
    keyboard = [
        [
            InlineKeyboardButton("🆕 নতুন ইমেইল", callback_data="new_email"),
            InlineKeyboardButton("📥 ইনবক্স", callback_data="inbox"),
        ],
        [
            InlineKeyboardButton("❓ সাহায্য", callback_data="help"),
            InlineKeyboardButton("🗑️ অ্যাকাউন্ট ডিলিট", callback_data="delete_account"),
        ],
    ]
    return InlineKeyboardMarkup(keyboard)


async def send_status(context: ContextTypes.DEFAULT_TYPE, chat_id: int, text: str, **kwargs):
    return await context.bot.send_message(chat_id=chat_id, text=text, **kwargs)


# ============================================================
#  Bot হ্যান্ডলার
# ============================================================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "👋 স্বাগতম! আমি একটি Temp Mail Bot।\n\n"
        "আপনি একটি অস্থায়ী ইমেইল তৈরি করে সেখানে আসা মেসেজ পড়তে পারবেন।\n"
        "নিচের বাটন থেকে শুরু করুন।"
    )
    await send_status(context, update.effective_chat.id, text, reply_markup=main_menu())


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "<b>📖 সাহায্য</b>\n\n"
        "/start — মেইন মেনু\n"
        "/new — নতুন ইমেইল তৈরি\n"
        "/mail — ইনবক্স দেখুন\n"
        "/delete — অ্যাকাউন্ট ডিলিট\n\n"
        "ইনবক্সে মেসেজে ক্লিক করলে বিস্তারিত দেখাবে, এবং 🗑️ চেপে ডিলিট করতে পারবেন।"
    )
    await send_status(context, update.effective_chat.id, text, parse_mode="HTML")


async def new_email(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    chat_id = update.effective_chat.id

    status = await send_status(context, chat_id, "⏳ নতুন ইমেইল তৈরি হচ্ছে...")

    async with aiohttp.ClientSession() as session:
        try:
            old = await get_user(user_id)
            if old:
                old_base, _, _, old_token, old_id = old
                try:
                    await delete_account(session, old_base, old_token, old_id)
                except Exception:
                    pass

            base, domains = await get_working_domains(session)
            domain = domains[0]
            address = f"{random_username()}@{domain}"
            password = random_password()

            account = await create_account(session, base, address, password)
            token_data = await get_token(session, base, address, password)

            account_id = account.get("id", token_data.get("id"))
            token = token_data["token"]

            await save_user(user_id, base, address, password, token, account_id)

            text = (
                "✅ আপনার নতুন অস্থায়ী ইমেইল:\n\n"
                f"<code>{esc(address)}</code>\n\n"
                "এই ঠিকানায় যেকোনো মেসেজ পাঠান, তারপর 📥 ইনবক্স চেক করুন।"
            )
            await status.edit_text(text, parse_mode="HTML")

        except Exception as e:
            await status.edit_text(f"❌ সমস্যা হয়েছে: {esc(str(e))}", parse_mode="HTML")


async def inbox(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    chat_id = update.effective_chat.id
    status = await send_status(context, chat_id, "📬 ইনবক্স লোড হচ্ছে...")

    user = await get_user(user_id)
    if not user:
        await status.edit_text("আগে /new বা 🆕 বাটন দিয়ে একটি ইমেইল তৈরি করুন।")
        return

    base, address, _, token, _ = user

    async with aiohttp.ClientSession() as session:
        try:
            messages = await get_messages(session, base, token)
        except Exception as e:
            await status.edit_text(f"❌ ইনবক্স লোড ব্যর্থ: {esc(str(e))}", parse_mode="HTML")
            return

    if not messages:
        keyboard = [[InlineKeyboardButton("🔄 রিফ্রেশ", callback_data="inbox")]]
        await status.edit_text(
            f"📭 <code>{esc(address)}</code>-এ কোনো মেসেজ নেই।",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
        return

    keyboard = []
    for msg in messages[:10]:
        sender = msg.get("from", {}).get("address", "Unknown")
        subject = msg.get("subject") or "(No Subject)"
        label = f"📩 {subject[:32]} — {sender[:22]}"
        keyboard.append([InlineKeyboardButton(label, callback_data=f"msg:{msg['id']}")])

    keyboard.append([InlineKeyboardButton("🔄 রিফ্রেশ", callback_data="inbox")])
    await status.edit_text(
        f"📬 <code>{esc(address)}</code> — {len(messages)}টি মেসেজ",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


async def delete_account_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    chat_id = update.effective_chat.id

    user = await get_user(user_id)
    if not user:
        await send_status(context, chat_id, "আপনার কোনো অ্যাকাউন্ট নেই।")
        return

    base, address, _, token, account_id = user
    async with aiohttp.ClientSession() as session:
        try:
            await delete_account(session, base, token, account_id)
        except Exception:
            pass

    await remove_user(user_id)
    await send_status(
        context,
        chat_id,
        f"🗑️ <code>{esc(address)}</code> অ্যাকাউন্ট ডিলিট করা হয়েছে।",
        parse_mode="HTML",
    )


async def message_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    user_id = update.effective_user.id
    data = query.data

    if data == "inbox":
        try:
            await query.message.delete()
        except Exception:
            pass
        await inbox(update, context)
        return

    if data == "new_email":
        try:
            await query.message.delete()
        except Exception:
            pass
        await new_email(update, context)
        return

    if data == "help":
        try:
            await query.message.delete()
        except Exception:
            pass
        await help_command(update, context)
        return

    if data == "delete_account":
        try:
            await query.message.delete()
        except Exception:
            pass
        await delete_account_command(update, context)
        return

    if data.startswith("msg:"):
        message_id = data.split(":", 1)[1]
        user = await get_user(user_id)
        if not user:
            await query.edit_message_text("আগে নতুন ইমেইল তৈরি করুন।")
            return

        base, _, _, token, _ = user
        async with aiohttp.ClientSession() as session:
            try:
                msg = await get_message(session, base, token, message_id)
            except Exception as e:
                await query.edit_message_text(f"❌ মেসেজ লোড ব্যর্থ: {esc(str(e))}", parse_mode="HTML")
                return

        sender = msg.get("from", {}).get("address", "Unknown")
        subject = msg.get("subject") or "(No Subject)"
        body = msg.get("text") or ""
        if not body and msg.get("html"):
            body = strip_html(msg["html"])
        body = body[:3500]

        attachments = msg.get("attachments", [])
        attach_text = ""
        if attachments:
            names = [a.get("filename", "file") for a in attachments]
            attach_text = "\n\n📎 সংযুক্তি: " + ", ".join(names)

        text = (
            f"📧 <b>{esc(subject)}</b>\n"
            f"👤 প্রেরক: <code>{esc(sender)}</code>\n\n"
            f"{esc(body) if body else '(কোনো টেক্সট বডি নেই)'}"
            f"{esc(attach_text)}"
        )

        keyboard = [
            [
                InlineKeyboardButton("🗑️ ডিলিট", callback_data=f"del:{message_id}"),
                InlineKeyboardButton("⬅️ ইনবক্সে ফিরুন", callback_data="inbox"),
            ]
        ]
        await query.edit_message_text(
            text, parse_mode="HTML", reply_markup=InlineKeyboardMarkup(keyboard)
        )

    elif data.startswith("del:"):
        message_id = data.split(":", 1)[1]
        user = await get_user(user_id)
        if not user:
            await query.edit_message_text("আগে নতুন ইমেইল তৈরি করুন।")
            return

        base, _, _, token, _ = user
        async with aiohttp.ClientSession() as session:
            try:
                await delete_message(session, base, token, message_id)
            except Exception as e:
                await query.answer(f"ডিলিট ব্যর্থ: {e}", show_alert=True)
                return

        await query.answer("✅ মেসেজ ডিলিট হয়েছে।")
        try:
            await query.message.delete()
        except Exception:
            pass
        await inbox(update, context)


# ============================================================
#  অ্যাপ ইনিশিয়ালাইজেশন ও Webhook/Polling
# ============================================================
async def post_init(application: Application):
    await init_db()


def main():
    if not BOT_TOKEN or BOT_TOKEN == "YOUR_BOT_TOKEN_HERE":
        print("❌ BOT_TOKEN সেট করুন।")
        return

    app = Application.builder().token(BOT_TOKEN).post_init(post_init).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("new", new_email))
    app.add_handler(CommandHandler("mail", inbox))
    app.add_handler(CommandHandler("delete", delete_account_command))
    app.add_handler(CallbackQueryHandler(message_callback))

    render_url = os.getenv("RENDER_EXTERNAL_URL", "").rstrip("/")
    port = int(os.getenv("PORT", "8080"))

    if render_url:
        # Render-এ Webhook মোড (Conflict এরর স্থায়ীভাবে দূর করে)
        print(f"🌐 Webhook মোডে চালু হচ্ছে: {render_url}/webhook")
        app.run_webhook(
            listen="0.0.0.0",
            port=port,
            url_path="webhook",
            webhook_url=f"{render_url}/webhook",
            drop_pending_updates=True,
        )
    else:
        # লোকাল পিসিতে Polling মোড
        print("🤖 Polling মোডে চালু হচ্ছে...")
        app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
