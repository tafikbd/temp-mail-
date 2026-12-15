import asyncio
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
BOT_TOKEN = os.getenv("BOT_TOKEN", "9202468493:AAHsPN6FtcsmTRGHE7aS1SCSWICZguVb07I")
MAILTM_BASE = "https://api.mail.tm"
DB_PATH = "tempmail_bot.db"


# ============================================================
#  ডাটাবেজ হেল্পার (প্রতি ইউজারের অ্যাকাউন্ট সেভ রাখে)
# ============================================================
async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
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
            "SELECT address, password, token, account_id FROM users WHERE user_id = ?",
            (user_id,),
        ) as cur:
            return await cur.fetchone()


async def save_user(user_id: int, address: str, password: str, token: str, account_id: str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            INSERT INTO users (user_id, address, password, token, account_id)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                address = excluded.address,
                password = excluded.password,
                token = excluded.token,
                account_id = excluded.account_id
            """,
            (user_id, address, password, token, account_id),
        )
        await db.commit()


async def remove_user(user_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM users WHERE user_id = ?", (user_id,))
        await db.commit()


# ============================================================
#  Mail.tm API কল
# ============================================================
async def fetch_domains(session: aiohttp.ClientSession):
    async with session.get(f"{MAILTM_BASE}/domains") as resp:
        resp.raise_for_status()
        data = await resp.json()
        domains = data.get("hydra:member", data.get("data", []))
        return [d["domain"] for d in domains if d.get("isActive", True)]


async def create_account(session: aiohttp.ClientSession, address: str, password: str):
    payload = {"address": address, "password": password}
    async with session.post(f"{MAILTM_BASE}/accounts", json=payload) as resp:
        if resp.status == 422:
            text = await resp.text()
            raise RuntimeError(f"অ্যাকাউন্ট তৈরি ব্যর্থ: {text}")
        resp.raise_for_status()
        return await resp.json()


async def get_token(session: aiohttp.ClientSession, address: str, password: str):
    payload = {"address": address, "password": password}
    async with session.post(f"{MAILTM_BASE}/token", json=payload) as resp:
        resp.raise_for_status()
        return await resp.json()


async def get_messages(session: aiohttp.ClientSession, token: str):
    headers = {"Authorization": f"Bearer {token}"}
    async with session.get(f"{MAILTM_BASE}/messages", headers=headers) as resp:
        resp.raise_for_status()
        data = await resp.json()
        return data.get("hydra:member", data.get("data", []))


async def get_message(session: aiohttp.ClientSession, token: str, message_id: str):
    headers = {"Authorization": f"Bearer {token}"}
    async with session.get(f"{MAILTM_BASE}/messages/{message_id}", headers=headers) as resp:
        resp.raise_for_status()
        return await resp.json()


async def delete_message(session: aiohttp.ClientSession, token: str, message_id: str):
    headers = {"Authorization": f"Bearer {token}"}
    async with session.delete(f"{MAILTM_BASE}/messages/{message_id}", headers=headers) as resp:
        if resp.status not in (200, 204):
            resp.raise_for_status()


async def delete_account(session: aiohttp.ClientSession, token: str, account_id: str):
    headers = {"Authorization": f"Bearer {token}"}
    async with session.delete(f"{MAILTM_BASE}/accounts/{account_id}", headers=headers) as resp:
        if resp.status not in (200, 204):
            resp.raise_for_status()


# ============================================================
#  ইউটিলিটি
# ============================================================
def random_username(length=10):
    chars = string.ascii_lowercase + string.digits
    return "".join(secrets.choice(chars) for _ in range(length))


def random_password(length=14):
    chars = string.ascii_letters + string.digits + "!@#$%^&*"
    return "".join(secrets.choice(chars) for _ in range(length))


def strip_html(html: str) -> str:
    text = re.sub(r"<[^>]+>", " ", html)
    text = re.sub(r"\s+", " ", text).strip()
    return text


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


# ============================================================
#  Bot হ্যান্ডলার
# ============================================================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "👋 স্বাগতম! আমি একটি Temp Mail Bot।\n\n"
        "আপনি একটি অস্থায়ী ইমেইল তৈরি করে সেখানে আসা মেসেজ পড়তে পারবেন।\n"
        "নিচের বাটন থেকে শুরু করুন।"
    )
    await update.message.reply_text(text, reply_markup=main_menu())


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "📖 *সাহায্য*\n\n"
        "/start — মেইন মেনু\n"
        "/new — নতুন ইমেইল তৈরি\n"
        "/mail — ইনবক্স দেখুন\n"
        "/delete — অ্যাকাউন্ট ডিলিট\n\n"
        "ইনবক্সে মেসেজে ক্লিক করলে বিস্তারিত দেখাবে, এবং 🗑️ চেপে ডিলিট করতে পারবেন।"
    )
    await update.message.reply_text(text, parse_mode="Markdown")


async def new_email(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    message = update.effective_message

    status = await message.reply_text("⏳ নতুন ইমেইল তৈরি হচ্ছে...")

    async with aiohttp.ClientSession() as session:
        try:
            # পুরনো অ্যাকাউন্ট থাকলে ডিলিট করার চেষ্টা (ব্যর্থ হলেও সমস্যা নেই)
            old = await get_user(user_id)
            if old:
                try:
                    await delete_account(session, old[2], old[3])
                except Exception:
                    pass

            domains = await fetch_domains(session)
            if not domains:
                await status.edit_text("❌ কোনো ডোমেইন পাওয়া যায়নি। পরে চেষ্টা করুন।")
                return

            domain = domains[0]
            address = f"{random_username()}@{domain}"
            password = random_password()

            account = await create_account(session, address, password)
            token_data = await get_token(session, address, password)

            account_id = account.get("id", token_data.get("id"))
            token = token_data["token"]

            await save_user(user_id, address, password, token, account_id)

            text = (
                "✅ আপনার নতুন অস্থায়ী ইমেইল:\n\n"
                f"`{address}`\n\n"
                "এই ঠিকানায় যেকোনো মেসেজ পাঠান, তারপর 📥 ইনবক্স চেক করুন।"
            )
            await status.edit_text(text, parse_mode="Markdown")

        except Exception as e:
            await status.edit_text(f"❌ সমস্যা হয়েছে: {e}")


async def inbox(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    message = update.effective_message
    status = await message.reply_text("📬 ইনবক্স লোড হচ্ছে...")

    user = await get_user(user_id)
    if not user:
        await status.edit_text("আগে /new দিয়ে একটি ইমেইল তৈরি করুন।")
        return

    address, _, token, _ = user

    async with aiohttp.ClientSession() as session:
        try:
            messages = await get_messages(session, token)
        except Exception as e:
            await status.edit_text(f"❌ ইনবক্স লোড ব্যর্থ: {e}")
            return

    if not messages:
        keyboard = [[InlineKeyboardButton("🔄 রিফ্রেশ", callback_data="inbox")]]
        await status.edit_text(
            f"📭 `{address}`-এ কোনো মেসেজ নেই।",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
        return

    keyboard = []
    for msg in messages[:10]:  # Telegram মেসেজ লিমিটের জন্য সর্বোচ্চ ১০টি
        sender = msg.get("from", {}).get("address", "Unknown")
        subject = msg.get("subject") or "(No Subject)"
        label = f"📩 {subject[:35]} — {sender[:25]}"
        keyboard.append([InlineKeyboardButton(label, callback_data=f"msg:{msg['id']}")])

    keyboard.append([InlineKeyboardButton("🔄 রিফ্রেশ", callback_data="inbox")])
    await status.edit_text(
        f"📬 `{address}` — {len(messages)}টি মেসেজ",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


async def message_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    user_id = update.effective_user.id
    data = query.data

    if data == "inbox":
        # ইনবক্স রিফ্রেশের জন্য নতুন মেসেজ পাঠানো
        await query.message.delete()
        await inbox(update, context)
        return

    if data == "new_email":
        await query.message.delete()
        await new_email(update, context)
        return

    if data == "help":
        await query.message.delete()
        await help_command(update, context)
        return

    if data == "delete_account":
        await query.message.delete()
        await delete_account_command(update, context)
        return

    if data.startswith("msg:"):
        message_id = data.split(":", 1)[1]
        user = await get_user(user_id)
        if not user:
            await query.edit_message_text("আগে /new দিয়ে ইমেইল তৈরি করুন।")
            return

        _, _, token, _ = user
        async with aiohttp.ClientSession() as session:
            try:
                msg = await get_message(session, token, message_id)
            except Exception as e:
                await query.edit_message_text(f"❌ মেসেজ লোড ব্যর্থ: {e}")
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
            f"📧 *{subject}*\n"
            f"👤 প্রেরক: `{sender}`\n\n"
            f"{body or '(কোনো টেক্সট বডি নেই)'}"
            f"{attach_text}"
        )

        keyboard = [
            [
                InlineKeyboardButton("🗑️ ডিলিট", callback_data=f"del:{message_id}"),
                InlineKeyboardButton("⬅️ ইনবক্সে ফিরুন", callback_data="inbox"),
            ]
        ]
        await query.edit_message_text(
            text, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(keyboard)
        )

    elif data.startswith("del:"):
        message_id = data.split(":", 1)[1]
        user = await get_user(user_id)
        if not user:
            await query.edit_message_text("আগে /new দিয়ে ইমেইল তৈরি করুন।")
            return

        _, _, token, _ = user
        async with aiohttp.ClientSession() as session:
            try:
                await delete_message(session, token, message_id)
            except Exception as e:
                await query.answer(f"ডিলিট ব্যর্থ: {e}", show_alert=True)
                return

        await query.answer("✅ মেসেজ ডিলিট হয়েছে।")
        await query.message.delete()
        await inbox(update, context)


async def delete_account_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    message = update.effective_message

    user = await get_user(user_id)
    if not user:
        await message.reply_text("আপনার কোনো অ্যাকাউন্ট নেই।")
        return

    address, _, token, account_id = user
    async with aiohttp.ClientSession() as session:
        try:
            await delete_account(session, token, account_id)
        except Exception:
            pass  # সার্ভারে অ্যাকাউন্ট না থাকলেও লোকাল ডাটা মুছে ফেলব

    await remove_user(user_id)
    await message.reply_text(f"🗑️ `{address}` অ্যাকাউন্ট ডিলিট করা হয়েছে।", parse_mode="Markdown")


async def inbox_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await inbox(update, context)


# ============================================================
#  মেইন
# ============================================================
def main():
    if BOT_TOKEN == "YOUR_BOT_TOKEN_HERE":
        print("❌ BOT_TOKEN সেট করুন (environment variable অথবা কোডে বসিয়ে)।")
        return

    asyncio.run(init_db())

    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("new", new_email))
    app.add_handler(CommandHandler("mail", inbox_command))
    app.add_handler(CommandHandler("delete", delete_account_command))
    app.add_handler(CallbackQueryHandler(message_callback))

    print("🤖 Bot চালু হয়েছে...")
    app.run_polling()


if __name__ == "__main__":
    main()
