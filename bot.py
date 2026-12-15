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

API_BASE = "https://www.1secmail.com/api/v1/"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
}

# ============================================================
#  ডাটাবেজ হেল্পার (প্রতি ইউজারের ইমেইল সেভ করে)
# ============================================================
async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                email TEXT NOT NULL
            )
            """
        )
        await db.commit()


async def get_user(user_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT email FROM users WHERE user_id = ?", (user_id,)
        ) as cur:
            return await cur.fetchone()


async def save_user(user_id: int, email: str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            INSERT INTO users (user_id, email) VALUES (?, ?)
            ON CONFLICT(user_id) DO UPDATE SET email = excluded.email
            """,
            (user_id, email),
        )
        await db.commit()


async def remove_user(user_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM users WHERE user_id = ?", (user_id,))
        await db.commit()

# ============================================================
#  1secmail API কল
# ============================================================
async def get_domains(session: aiohttp.ClientSession):
    params = {"action": "getDomainList"}
    async with session.get(API_BASE, params=params, headers=HEADERS) as resp:
        resp.raise_for_status()
        return await resp.json()


async def gen_random_mailbox(session: aiohttp.ClientSession):
    params = {"action": "genRandomMailbox", "count": 1}
    async with session.get(API_BASE, params=params, headers=HEADERS) as resp:
        resp.raise_for_status()
        data = await resp.json()
        return data[0]  # returns email string


async def get_messages(session: aiohttp.ClientSession, email: str):
    login, domain = email.split("@")
    params = {"action": "getMessages", "login": login, "domain": domain}
    async with session.get(API_BASE, params=params, headers=HEADERS) as resp:
        resp.raise_for_status()
        return await resp.json()


async def read_message(session: aiohttp.ClientSession, email: str, msg_id: int):
    login, domain = email.split("@")
    params = {
        "action": "readMessage",
        "login": login,
        "domain": domain,
        "id": msg_id,
    }
    async with session.get(API_BASE, params=params, headers=HEADERS) as resp:
        resp.raise_for_status()
        return await resp.json()

# ============================================================
#  ইউটিলিটি
# ============================================================
def strip_html(html_text: str) -> str:
    clean = re.sub(r"<[^>]+>", " ", html_text)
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
        "👋 স্বাগতম! আমি একটি Temp Mail Bot (1secmail powered)।\n\n"
        "আপনি একটি অস্থায়ী ইমেইল তৈরি করে সেখানে আসা মেসেজ পড়তে পারবেন।\n"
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
        "ইনবক্সে মেসেজে ক্লিক করলে বিস্তারিত দেখাবে।"
    )
    await send_status(context, update.effective_chat.id, text, parse_mode="HTML")


async def new_email(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    chat_id = update.effective_chat.id

    status = await send_status(context, chat_id, "⏳ নতুন ইমেইল তৈরি হচ্ছে...")

    async with aiohttp.ClientSession() as session:
        try:
            email = await gen_random_mailbox(session)
            await save_user(user_id, email)

            text = (
                "✅ আপনার নতুন অস্থায়ী ইমেইল:\n\n"
                f"<code>{esc(email)}</code>\n\n"
                "এই ঠিকানায় যেকোনো মেসেজ পাঠান, তারপর 📥 ইনবক্স চেক করুন।"
            )
            await status.edit_text(text, parse_mode="HTML")
        except Exception as e:
            await status.edit_text(f"❌ সমস্যা হয়েছে: {esc(str(e))}", parse_mode="HTML")


async def inbox(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    chat_id = update.effective_chat.id
    status = await send_status(context, chat_id, "📬 ইনবক্স লোড হচ্ছে...")

    user = await get_user(user_id)
    if not user:
        await status.edit_text("আগে /new বা 🆕 বাটন দিয়ে একটি ইমেইল তৈরি করুন।")
        return

    email = user[0]

    async with aiohttp.ClientSession() as session:
        try:
            messages = await get_messages(session, email)
        except Exception as e:
            await status.edit_text(f"❌ ইনবক্স লোড ব্যর্থ: {esc(str(e))}", parse_mode="HTML")
            return

    if not messages:
        keyboard = [[InlineKeyboardButton("🔄 রিফ্রেশ", callback_data="inbox")]]
        await status.edit_text(
            f"📭 <code>{esc(email)}</code>-এ কোনো মেসেজ নেই।",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
        return

    keyboard = []
    for msg in messages[:10]:
        sender = msg.get("from", "Unknown")
        subject = msg.get("subject") or "(No Subject)"
        label = f"📩 {subject[:32]} — {sender[:22]}"
        keyboard.append([InlineKeyboardButton(label, callback_data=f"msg:{msg['id']}")])

    keyboard.append([InlineKeyboardButton("🔄 রিফ্রেশ", callback_data="inbox")])
    await status.edit_text(
        f"📬 <code>{esc(email)}</code> — {len(messages)}টি মেসেজ",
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

    email = user[0]
    await remove_user(user_id)
    await send_status(
        context,
        chat_id,
        f"🗑️ <code>{esc(email)}</code> অ্যাকাউন্ট ডিলিট করা হয়েছে।",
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
        message_id = int(data.split(":", 1)[1])
        user = await get_user(user_id)
        if not user:
            await query.edit_message_text("আগে নতুন ইমেইল তৈরি করুন।")
            return

        email = user[0]
        async with aiohttp.ClientSession() as session:
            try:
                msg = await read_message(session, email, message_id)
            except Exception as e:
                await query.edit_message_text(f"❌ মেসেজ লোড ব্যর্থ: {esc(str(e))}", parse_mode="HTML")
                return

        sender = msg.get("from", "Unknown")
        subject = msg.get("subject") or "(No Subject)"
        body = msg.get("textBody") or msg.get("body") or ""
        if not body and msg.get("htmlBody"):
            body = strip_html(msg["htmlBody"])
        body = body[:3500]

        text = (
            f"📧 <b>{esc(subject)}</b>\n"
            f"👤 প্রেরক: <code>{esc(sender)}</code>\n\n"
            f"{esc(body) if body else '(কোনো টেক্সট বডি নেই)'}"
        )

        keyboard = [
            [
                InlineKeyboardButton("⬅️ ইনবক্সে ফিরুন", callback_data="inbox"),
            ]
        ]
        await query.edit_message_text(
            text, parse_mode="HTML", reply_markup=InlineKeyboardMarkup(keyboard)
        )

# ============================================================
#  অ্যাপ ইনিশিয়ালাইজেশন ও Webhook/Polling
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
        print(f"🌐 Webhook মোডে চালু হচ্ছে: {render_url}/webhook")
        app.run_webhook(
            listen="0.0.0.0",
            port=port,
            url_path="webhook",
            webhook_url=f"{render_url}/webhook",
            drop_pending_updates=True,
        )
    else:
        print("🤖 Polling মোডে চালু হচ্ছে...")
        app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
