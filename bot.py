import asyncio
import html
import os
import re
import sqlite3
import time

import aiohttp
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
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))  # আপনার Telegram numeric ID (optional)
API_URL = "https://api.guerrillamail.com/ajax.php"
DB_PATH = "tempmail_public.db"

# রেট লিমিট: প্রতি ইউজারের জন্য সর্বনিম্ন বিরতি (সেকেন্ড)
COOLDOWN_SECONDS = 2.0
_last_action = {}


# ============================================================
#  ডাটাবেজ (Python-এর বিল্ট-ইন sqlite3)
# ============================================================
def _db_init():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                email TEXT NOT NULL,
                sid_token TEXT NOT NULL,
                created_at INTEGER NOT NULL
            )
            """
        )
        conn.commit()


async def init_db():
    await asyncio.to_thread(_db_init)


def _db_get(user_id: int):
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute(
            "SELECT email, sid_token, created_at FROM users WHERE user_id = ?",
            (user_id,),
        )
        return cur.fetchone()


async def get_user(user_id: int):
    return await asyncio.to_thread(_db_get, user_id)


def _db_save(user_id: int, email: str, sid_token: str):
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            INSERT INTO users (user_id, email, sid_token, created_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                email = excluded.email,
                sid_token = excluded.sid_token,
                created_at = excluded.created_at
            """,
            (user_id, email, sid_token, int(time.time())),
        )
        conn.commit()


async def save_user(user_id: int, email: str, sid_token: str):
    await asyncio.to_thread(_db_save, user_id, email, sid_token)


def _db_delete(user_id: int):
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("DELETE FROM users WHERE user_id = ?", (user_id,))
        conn.commit()


async def delete_user(user_id: int):
    await asyncio.to_thread(_db_delete, user_id)


def _db_stats():
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute("SELECT COUNT(*) FROM users")
        return cur.fetchone()[0]


async def get_stats():
    return await asyncio.to_thread(_db_stats)


# ============================================================
#  রেট লিমিট চেক
# ============================================================
def check_cooldown(user_id: int) -> bool:
    now = time.time()
    last = _last_action.get(user_id, 0)
    if now - last < COOLDOWN_SECONDS:
        return False
    _last_action[user_id] = now
    return True


# ============================================================
#  GuerrillaMail API
# ============================================================
async def gm_request(session: aiohttp.ClientSession, params: dict):
    base_params = {"lang": "en", "agent": "Mozilla/5.0"}
    base_params.update(params)
    headers = {"User-Agent": "Mozilla/5.0"}
    async with session.get(API_URL, params=base_params, headers=headers) as resp:
        resp.raise_for_status()
        return await resp.json(content_type=None)


def extract_otp(text: str):
    if not text:
        return None
    match = re.search(r"\b(\d{4,8})\b", text)
    return match.group(1) if match else None


def clean_html(text: str) -> str:
    clean = re.sub(r"<[^>]+>", " ", text or "")
    clean = re.sub(r"\s+", " ", clean).strip()
    return clean


def esc(text: str) -> str:
    return html.escape(text or "", quote=False)


# ============================================================
#  UI মেনু
# ============================================================
def main_menu():
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("🆕 নতুন ইমেইল", callback_data="new_email"),
                InlineKeyboardButton("📥 ইনবক্স", callback_data="inbox"),
            ],
            [
                InlineKeyboardButton("❓ সাহায্য", callback_data="help"),
                InlineKeyboardButton("🗑️ অ্যাকাউন্ট মুছুন", callback_data="delete_account"),
            ],
        ]
    )


# ============================================================
#  হ্যান্ডলার: /start ও /help
# ============================================================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "👋 <b>স্বাগতম Temp Mail Bot-এ!</b>\n\n"
        "এখানে আপনি ফ্রিতে অস্থায়ী ইমেইল তৈরি করে মেসেজ ও OTP কোড পড়তে পারবেন।\n"
        "নিচের বাটন থেকে শুরু করুন।"
    )
    await context.bot.send_message(
        update.effective_chat.id, text, parse_mode="HTML", reply_markup=main_menu()
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "<b>📖 সাহায্য</b>\n\n"
        "🔹 <b>নতুন ইমেইল:</b> একটি নতুন অস্থায়ী ঠিকানা তৈরি করে\n"
        "🔹 <b>ইনবক্স:</b> আসা মেসেজ ও OTP দেখায়\n"
        "🔹 <b>/setname &lt;নাম&gt;:</b> কাস্টম ইমেইল নাম (যেমন /setname rahim123)\n"
        "🔹 <b>/mail:</b> ইনবক্স রিফ্রেশ\n"
        "🔹 <b>/delete:</b> আপনার অ্যাকাউন্ট মুছে ফেলে\n\n"
        "⚠️ <i>সতর্কতা: এটি পাবলিক টেম্প মেইল। ব্যাংক বা গুরুত্বপূর্ণ অ্যাকাউন্টে ব্যবহার করবেন না।</i>"
    )
    await context.bot.send_message(
        update.effective_chat.id, text, parse_mode="HTML"
    )


# ============================================================
#  নতুন ইমেইল তৈরি
# ============================================================
async def new_email(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    chat_id = update.effective_chat.id

    if not check_cooldown(user_id):
        await context.bot.send_message(chat_id, "⏳ একটু অপেক্ষা করুন...")
        return

    status = await context.bot.send_message(chat_id, "⏳ নতুন ইমেইল তৈরি হচ্ছে...")

    async with aiohttp.ClientSession() as session:
        try:
            data = await gm_request(session, {"f": "get_email_address"})
            email_addr = data.get("email_addr")
            sid = data.get("sid_token")
            if not email_addr or not sid:
                raise RuntimeError("সার্ভার থেকে ইমেইল পাওয়া যায়নি")

            await save_user(user_id, email_addr, sid)

            await status.edit_text(
                "✅ <b>আপনার নতুন অস্থায়ী ইমেইল:</b>\n\n"
                f"<code>{esc(email_addr)}</code>\n\n"
                "এই ঠিকানায় মেসেজ পাঠান, তারপর 📥 <b>ইনবক্স</b> চাপুন।\n"
                "💡 চাইলে <code>/setname name123</code> দিয়ে নামও বদলাতে পারেন।",
                parse_mode="HTML",
            )
        except Exception as e:
            await status.edit_text(f"❌ সমস্যা: {esc(str(e))}", parse_mode="HTML")


# ============================================================
#  কাস্টম ইউজারনেম (/setname)
# ============================================================
async def set_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    chat_id = update.effective_chat.id

    if not context.args:
        await context.bot.send_message(
            chat_id, "ব্যবহার: <code>/setname yourname123</code>", parse_mode="HTML"
        )
        return

    username = re.sub(r"[^a-zA-Z0-9]", "", context.args[0])[:15]
    if len(username) < 3:
        await context.bot.send_message(
            chat_id, "❌ নাম কমপক্ষে ৩ অক্ষরের হতে হবে (শুধু a-z, 0-9)।"
        )
        return

    user = await get_user(user_id)
    if not user:
        await context.bot.send_message(chat_id, "আগে 🆕 নতুন ইমেইল তৈরি করুন।")
        return

    _, sid, _ = user

    async with aiohttp.ClientSession() as session:
        try:
            data = await gm_request(
                session,
                {"f": "set_email_user", "email_user": username, "sid_token": sid},
            )
            new_email_addr = data.get("email_addr")
            if not new_email_addr:
                raise RuntimeError("নাম পরিবর্তন ব্যর্থ")

            await save_user(user_id, new_email_addr, sid)
            await context.bot.send_message(
                chat_id,
                f"✅ নতুন ইমেইল ঠিকানা:\n\n<code>{esc(new_email_addr)}</code>",
                parse_mode="HTML",
            )
        except Exception as e:
            await context.bot.send_message(
                chat_id, f"❌ সমস্যা: {esc(str(e))}", parse_mode="HTML"
            )


# ============================================================
#  ইনবক্স
# ============================================================
async def inbox(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    chat_id = update.effective_chat.id

    if not check_cooldown(user_id):
        return

    status = await context.bot.send_message(chat_id, "📬 ইনবক্স লোড হচ্ছে...")

    user = await get_user(user_id)
    if not user:
        await status.edit_text("আগে 🆕 নতুন ইমেইল বাটনে চাপুন।")
        return

    email_addr, sid, _ = user

    async with aiohttp.ClientSession() as session:
        try:
            data = await gm_request(
                session, {"f": "get_email_list", "offset": "0", "sid_token": sid}
            )
            mails = data.get("list", [])
        except Exception as e:
            await status.edit_text(f"❌ ইনবক্স লোড ব্যর্থ: {esc(str(e))}")
            return

    if not mails:
        kb = [[InlineKeyboardButton("🔄 রিফ্রেশ", callback_data="inbox")]]
        await status.edit_text(
            f"📭 <code>{esc(email_addr)}</code>-এ কোনো মেসেজ নেই।",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(kb),
        )
        return

    buttons = []
    for m in mails[:10]:
        mid = str(m.get("mail_id"))
        subj = (m.get("mail_subject") or "(No Subject)")[:28]
        sender = (m.get("mail_from") or "Unknown")[:20]
        buttons.append(
            [InlineKeyboardButton(f"📩 {subj} — {sender}", callback_data=f"msg:{mid}")]
        )

    buttons.append([InlineKeyboardButton("🔄 রিফ্রেশ", callback_data="inbox")])
    await status.edit_text(
        f"📬 <code>{esc(email_addr)}</code> — {len(mails)}টি মেসেজ",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(buttons),
    )


# ============================================================
#  অ্যাকাউন্ট মুছুন
# ============================================================
async def delete_account_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    chat_id = update.effective_chat.id

    user = await get_user(user_id)
    if not user:
        await context.bot.send_message(chat_id, "আপনার কোনো অ্যাকাউন্ট নেই।")
        return

    email_addr, sid, _ = user
    async with aiohttp.ClientSession() as session:
        try:
            await gm_request(session, {"f": "forget_me", "sid_token": sid})
        except Exception:
            pass

    await delete_user(user_id)
    await context.bot.send_message(
        chat_id,
        f"🗑️ <code>{esc(email_addr)}</code> অ্যাকাউন্ট মুছে ফেলা হয়েছে।",
        parse_mode="HTML",
    )


# ============================================================
#  অ্যাডমিন স্ট্যাটস
# ============================================================
async def stats_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if ADMIN_ID and user_id != ADMIN_ID:
        await context.bot.send_message(update.effective_chat.id, "❌ শুধু অ্যাডমিনের জন্য।")
        return

    total = await get_stats()
    await context.bot.send_message(
        update.effective_chat.id, f"📊 মোট রেজিস্টার্ড ইউজার: <b>{total}</b>", parse_mode="HTML"
    )


# ============================================================
#  বাটন কলব্যাক
# ============================================================
async def button_click(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    user_id = update.effective_user.id
    data = query.data

    if data == "new_email":
        try:
            await query.message.delete()
        except Exception:
            pass
        await new_email(update, context)
        return

    if data == "inbox":
        try:
            await query.message.delete()
        except Exception:
            pass
        await inbox(update, context)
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
        mid = data.split(":", 1)[1]
        user = await get_user(user_id)
        if not user:
            await query.edit_message_text("আগে নতুন ইমেইল তৈরি করুন।")
            return

        _, sid, _ = user
        async with aiohttp.ClientSession() as session:
            try:
                m = await gm_request(
                    session, {"f": "fetch_email", "email_id": mid, "sid_token": sid}
                )
            except Exception as e:
                await query.edit_message_text(f"❌ মেসেজ লোড ব্যর্থ: {esc(str(e))}")
                return

        subject = m.get("mail_subject") or "(No Subject)"
        sender = m.get("mail_from") or "Unknown"
        raw_body = m.get("mail_body") or ""
        body = clean_html(raw_body)[:3000]
        otp = extract_otp(body)

        otp_block = f"\n🔑 <b>OTP/কোড:</b> <code>{esc(otp)}</code>\n" if otp else ""

        text = (
            f"📧 <b>{esc(subject)}</b>\n"
            f"👤 প্রেরক: <code>{esc(sender)}</code>\n"
            f"{otp_block}\n"
            f"{esc(body) if body else '(কোনো টেক্সট নেই)'}"
        )

        kb = [
            [
                InlineKeyboardButton("🗑️ ডিলিট", callback_data=f"del:{mid}"),
                InlineKeyboardButton("⬅️ ইনবক্স", callback_data="inbox"),
            ]
        ]
        await query.edit_message_text(
            text, parse_mode="HTML", reply_markup=InlineKeyboardMarkup(kb)
        )

    elif data.startswith("del:"):
        mid = data.split(":", 1)[1]
        user = await get_user(user_id)
        if not user:
            await query.edit_message_text("আগে নতুন ইমেইল তৈরি করুন।")
            return

        _, sid, _ = user
        async with aiohttp.ClientSession() as session:
            try:
                await gm_request(
                    session,
                    {"f": "del_email", "email_ids[]": mid, "sid_token": sid},
                )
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
#  গ্লোবাল এরর হ্যান্ডলার
# ============================================================
async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE):
    print(f"⚠️ Error: {context.error}")
    try:
        if isinstance(update, Update) and update.effective_chat:
            await context.bot.send_message(
                update.effective_chat.id,
                "⚠️ সাময়িক একটি সমস্যা হয়েছে। আবার চেষ্টা করুন।",
            )
    except Exception:
        pass


# ============================================================
#  মেইন
# ============================================================
async def post_init(application: Application):
    await init_db()


def main():
    if not BOT_TOKEN:
        print("❌ BOT_TOKEN নেই!")
        return

    app = Application.builder().token(BOT_TOKEN).post_init(post_init).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("new", new_email))
    app.add_handler(CommandHandler("mail", inbox))
    app.add_handler(CommandHandler("setname", set_name))
    app.add_handler(CommandHandler("delete", delete_account_command))
    app.add_handler(CommandHandler("stats", stats_command))
    app.add_handler(CallbackQueryHandler(button_click))
    app.add_error_handler(error_handler)

    render_url = os.getenv("RENDER_EXTERNAL_URL", "").rstrip("/")
    port = int(os.getenv("PORT", "8080"))

    if render_url:
        print(f"🌐 Webhook mode: {render_url}/webhook")
        app.run_webhook(
            listen="0.0.0.0",
            port=port,
            url_path="webhook",
            webhook_url=f"{render_url}/webhook",
            drop_pending_updates=True,
        )
    else:
        print("🤖 Polling mode...")
        app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
