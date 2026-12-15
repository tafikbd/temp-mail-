import os
import re
import random
import string
import logging

import aiohttp
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

# ---------- Config ----------
# নিচের YOUR_BOT_TOKEN_HERE জায়গায় সরাসরি তোমার BotFather টোকেন বসিয়ে দাও
BOT_TOKEN = os.environ.get("BOT_TOKEN", "9202468493:AAHsPN6FtcsmTRGHE7aS1SCSWICZguVb07I")

MAILTM = "https://api.mail.tm"
MAILGW = "https://api.mail.gw"
ONESEC = "https://www.1secmail.com/api/v1/"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept": "application/json",
}
TIMEOUT = aiohttp.ClientTimeout(total=15)

logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)
log = logging.getLogger("tempmail-bot")

# user_id -> mailbox dict
mailboxes = {}
session = None


def rand_str(n: int) -> str:
    return "".join(random.choices(string.ascii_lowercase + string.digits, k=n))


# ---------- mail.tm / mail.gw provider ----------
async def mail_base_create(base_url: str, provider_name: str) -> dict:
    async with session.get(f"{base_url}/domains") as r:
        r.raise_for_status()
        members = (await r.json())["hydra:member"]

    domains = [d["domain"] for d in members if d.get("isActive", True)]
    if not domains:
        raise RuntimeError("no active domains")

    address = f"{rand_str(10)}@{random.choice(domains)}"
    password = rand_str(16)

    async with session.post(
        f"{base_url}/accounts",
        json={"address": address, "password": password},
    ) as r:
        if r.status not in (200, 201):
            raise RuntimeError(f"account create HTTP {r.status}")

    return {
        "provider": provider_name,
        "base_url": base_url,
        "address": address,
        "password": password,
    }


async def mail_base_token(base_url: str, address: str, password: str) -> str:
    async with session.post(
        f"{base_url}/token",
        json={"address": address, "password": password},
    ) as r:
        r.raise_for_status()
        return (await r.json())["token"]


async def mail_base_messages(box: dict) -> list:
    base_url = box["base_url"]
    token = await mail_base_token(base_url, box["address"], box["password"])
    auth = {"Authorization": f"Bearer {token}"}

    async with session.get(f"{base_url}/messages", headers=auth) as r:
        r.raise_for_status()
        items = (await r.json())["hydra:member"]

    out = []
    for it in items:
        async with session.get(f"{base_url}/messages/{it['id']}", headers=auth) as r:
            full = await r.json()
        out.append({
            "from": it.get("from", {}).get("address", "unknown"),
            "subject": it.get("subject", ""),
            "body": full.get("text") or it.get("intro", ""),
        })
    return out


# ---------- 1secmail provider (fallback) ----------
async def onesec_create() -> dict:
    async with session.get(ONESEC, params={"action": "genRandomMailbox", "count": 1}) as r:
        r.raise_for_status()
        address = (await r.json())[0]
    login, domain = address.split("@")
    return {
        "provider": "1sec",
        "address": address,
        "login": login,
        "domain": domain,
    }


async def onesec_messages(box: dict) -> list:
    base = {"login": box["login"], "domain": box["domain"]}
    async with session.get(ONESEC, params={"action": "getMessages", **base}) as r:
        r.raise_for_status()
        items = await r.json()

    out = []
    for it in items:
        params = {"action": "readMessage", "id": it["id"], **base}
        async with session.get(ONESEC, params=params) as r:
            full = await r.json()
        out.append({
            "from": it.get("from", "unknown"),
            "subject": it.get("subject", ""),
            "body": full.get("textBody") or "",
        })
    return out


# ---------- Provider fallback ----------
PROVIDERS = [
    ("mail.tm", lambda: mail_base_create(MAILTM, "mailtm")),
    ("mail.gw", lambda: mail_base_create(MAILGW, "mailgw")),
    ("1secmail", onesec_create),
]


async def create_mailbox() -> dict:
    errors = []
    for name, create in PROVIDERS:
        try:
            box = await create()
            log.info("mailbox created via %s", name)
            return box
        except Exception as e:
            log.warning("%s failed: %s", name, e)
            errors.append(f"{name}: {e}")
    raise RuntimeError("; ".join(errors))


async def fetch_messages(box: dict) -> list:
    if box["provider"] in ("mailtm", "mailgw"):
        return await mail_base_messages(box)
    return await onesec_messages(box)


# ---------- OTP extraction ----------
KEYWORD_OTP = re.compile(
    r"(?:code|otp|verification|verify|pin|কোড)\D{0,40}?(\d{4,8})",
    re.IGNORECASE,
)
PLAIN_OTP = re.compile(r"(?<!\d)(\d{4,8})(?!\d)")


def find_otp(text: str):
    m = KEYWORD_OTP.search(text) or PLAIN_OTP.search(text)
    return m.group(1) if m else None


# ---------- Handlers ----------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Temp Mail Bot\n\n"
        "/new - নতুন temporary email তৈরি করুন\n"
        "/inbox - Inbox দেখুন\n"
        "/otp - সর্বশেষ OTP/verification code খুঁজুন"
    )


async def new(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        box = await create_mailbox()
    except Exception as e:
        log.error("create failed: %s", e)
        await update.message.reply_text(f"Email তৈরি করা যায়নি।\n{e}")
        return

    mailboxes[update.effective_user.id] = box
    await update.message.reply_text(
        f"আপনার নতুন ঠিকানা:\n{box['address']}\n\n"
        "এই ঠিকানায় মেইল এলে /inbox বা /otp ব্যবহার করুন।"
    )


async def inbox(update: Update, context: ContextTypes.DEFAULT_TYPE):
    box = mailboxes.get(update.effective_user.id)
    if not box:
        await update.message.reply_text("আগে /new দিয়ে email তৈরি করুন।")
        return

    try:
        msgs = await fetch_messages(box)
    except Exception as e:
        log.error("inbox fetch failed: %s", e)
        await update.message.reply_text(f"Inbox পড়া যায়নি।\n{e}")
        return

    if not msgs:
        await update.message.reply_text("Inbox খালি।")
        return

    lines = []
    for m in msgs[:5]:
        otp = find_otp(f"{m['subject']} {m['body']}")
        lines.append(
            f"From: {m['from']}\n"
            f"Subject: {m['subject']}\n"
            f"OTP: {otp or 'না পাওয়া গেছে'}\n"
            f"---"
        )
    await update.message.reply_text("\n".join(lines)[:4000])


async def otp(update: Update, context: ContextTypes.DEFAULT_TYPE):
    box = mailboxes.get(update.effective_user.id)
    if not box:
        await update.message.reply_text("আগে /new দিয়ে email তৈরি করুন।")
        return

    try:
        msgs = await fetch_messages(box)
    except Exception as e:
        await update.message.reply_text(f"Inbox পড়া যায়নি।\n{e}")
        return

    for m in msgs:
        code = find_otp(f"{m['subject']} {m['body']}")
        if code:
            await update.message.reply_text(f"OTP: {code}\nFrom: {m['from']}")
            return

    await update.message.reply_text(
        "এখনো কোনো OTP পাওয়া যায়নি। একটু পরে আবার /otp দিন।"
    )


# ---------- Lifecycle ----------
async def post_init(app: Application):
    global session
    session = aiohttp.ClientSession(
        headers=HEADERS,
        timeout=TIMEOUT,
        trust_env=True,
    )


async def post_shutdown(app: Application):
    if session:
        await session.close()


def main():
    app = (
        Application.builder()
        .token(BOT_TOKEN)
        .post_init(post_init)
        .post_shutdown(post_shutdown)
        .build()
    )
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("new", new))
    app.add_handler(CommandHandler("inbox", inbox))
    app.add_handler(CommandHandler("otp", otp))
    app.run_polling()


if __name__ == "__main__":
    main()
