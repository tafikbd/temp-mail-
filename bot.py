import html
import os
import re
import aiohttp
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
API_URL = "https://api.guerrillamail.com/ajax.php"

# ইউজারদের ইমেইল সাময়িকভাবে মনে রাখার জন্য
user_data = {}

def main_menu():
    keyboard = [
        [
            InlineKeyboardButton("🆕 নতুন ইমেইল", callback_data="new_email"),
            InlineKeyboardButton("📥 ইনবক্স", callback_data="inbox"),
        ],
        [
            InlineKeyboardButton("🗑️ অ্যাকাউন্ট মুছুন", callback_data="delete_account"),
        ],
    ]
    return InlineKeyboardMarkup(keyboard)

async def gm_request(session, params):
    base_params = {"lang": "en", "agent": "Mozilla/5.0"}
    base_params.update(params)
    headers = {"User-Agent": "Mozilla/5.0"}
    async with session.get(API_URL, params=base_params, headers=headers) as resp:
        resp.raise_for_status()
        return await resp.json(content_type=None)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "👋 স্বাগতম! আমি Temp Mail Bot।\n\n"
        "নিচের বাটনে চাপ দিয়ে নতুন অস্থায়ী ইমেইল তৈরি করুন এবং ইনবক্স চেক করুন।"
    )
    await context.bot.send_message(
        chat_id=update.effective_chat.id,
        text=text,
        reply_markup=main_menu(),
    )

async def new_email(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    chat_id = update.effective_chat.id
    msg = await context.bot.send_message(chat_id, "⏳ নতুন ইমেইল তৈরি হচ্ছে...")

    async with aiohttp.ClientSession() as session:
        try:
            data = await gm_request(session, {"f": "get_email_address"})
            email_addr = data.get("email_addr")
            sid = data.get("sid_token")
            if not email_addr or not sid:
                raise Exception("ইমেইল পাওয়া যায়নি")

            user_data[user_id] = {"email": email_addr, "sid": sid}
            text = (
                "✅ আপনার নতুন অস্থায়ী ইমেইল:\n\n"
                f"<code>{html.escape(email_addr)}</code>\n\n"
                "এই ঠিকানায় মেসেজ পাঠান, তারপর 📥 ইনবক্স চাপুন।"
            )
            await msg.edit_text(text, parse_mode="HTML")
        except Exception as e:
            await msg.edit_text(f"❌ সমস্যা: {html.escape(str(e))}")

async def inbox(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    chat_id = update.effective_chat.id
    msg = await context.bot.send_message(chat_id, "📬 ইনবক্স লোড হচ্ছে...")

    info = user_data.get(user_id)
    if not info:
        await msg.edit_text("আগে 🆕 নতুন ইমেইল বাটনে চাপুন।")
        return

    async with aiohttp.ClientSession() as session:
        try:
            data = await gm_request(
                session,
                {"f": "get_email_list", "offset": "0", "sid_token": info["sid"]},
            )
            mails = data.get("list", [])
        except Exception as e:
            await msg.edit_text(f"❌ ইনবক্স লোড ব্যর্থ: {html.escape(str(e))}")
            return

    if not mails:
        kb = [[InlineKeyboardButton("🔄 রিফ্রেশ", callback_data="inbox")]]
        await msg.edit_text(
            f"📭 <code>{html.escape(info['email'])}</code>-এ কোনো মেসেজ নেই।",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(kb),
        )
        return

    buttons = []
    for m in mails[:10]:
        mid = str(m.get("mail_id"))
        subj = (m.get("mail_subject") or "(No Subject)")[:25]
        sender = (m.get("mail_from") or "Unknown")[:18]
        buttons.append([InlineKeyboardButton(f"📩 {subj} — {sender}", callback_data=f"msg:{mid}")])

    buttons.append([InlineKeyboardButton("🔄 রিফ্রেশ", callback_data="inbox")])
    await msg.edit_text(
        f"📬 <code>{html.escape(info['email'])}</code> — {len(mails)}টি মেসেজ",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(buttons),
    )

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

    if data == "delete_account":
        user_data.pop(user_id, None)
        try:
            await query.message.delete()
        except Exception:
            pass
        await context.bot.send_message(update.effective_chat.id, "🗑️ আপনার ইমেইল মুছে ফেলা হয়েছে।")
        return

    if data.startswith("msg:"):
        mid = data.split(":", 1)[1]
        info = user_data.get(user_id)
        if not info:
            await query.edit_message_text("আগে নতুন ইমেইল তৈরি করুন।")
            return

        async with aiohttp.ClientSession() as session:
            try:
                m = await gm_request(
                    session,
                    {"f": "fetch_email", "email_id": mid, "sid_token": info["sid"]},
                )
            except Exception as e:
                await query.edit_message_text(f"❌ মেসেজ লোড ব্যর্থ: {html.escape(str(e))}")
                return

        subject = m.get("mail_subject") or "(No Subject)"
        sender = m.get("mail_from") or "Unknown"
        body = m.get("mail_body") or ""
        clean_body = re.sub(r"<[^>]+>", " ", body)
        clean_body = re.sub(r"\s+", " ", clean_body).strip()[:3500]

        text = (
            f"📧 <b>{html.escape(subject)}</b>\n"
            f"👤 প্রেরক: <code>{html.escape(sender)}</code>\n\n"
            f"{html.escape(clean_body or '(কোনো টেক্সট নেই)')}"
        )
        kb = [[InlineKeyboardButton("⬅️ ইনবক্সে ফিরুন", callback_data="inbox")]]
        await query.edit_message_text(text, parse_mode="HTML", reply_markup=InlineKeyboardMarkup(kb))

def main():
    if not BOT_TOKEN:
        print("❌ BOT_TOKEN নেই!")
        return

    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("new", new_email))
    app.add_handler(CommandHandler("mail", inbox))
    app.add_handler(CallbackQueryHandler(button_click))

    render_url = os.getenv("RENDER_EXTERNAL_URL", "").rstrip("/")
    port = int(os.getenv("PORT", "8080"))

    if render_url:
        app.run_webhook(
            listen="0.0.0.0",
            port=port,
            url_path="webhook",
            webhook_url=f"{render_url}/webhook",
            drop_pending_updates=True,
        )
    else:
        app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
