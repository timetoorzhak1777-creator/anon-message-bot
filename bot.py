import asyncio
import logging
import os
import sqlite3
from datetime import datetime, timezone

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties

TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_IDS_RAW = os.getenv("ADMIN_IDS", "").strip()
ADMIN_IDS = {int(x.strip()) for x in ADMIN_IDS_RAW.split(",") if x.strip().isdigit()}
DB_PATH = os.getenv("DB_PATH", "messages.db")

if not TOKEN:
    raise RuntimeError("BOT_TOKEN is missing. Add it in Render environment variables.")
if len(ADMIN_IDS) != 2:
    raise RuntimeError("ADMIN_IDS must contain exactly two Telegram numeric IDs.")

logging.basicConfig(level=logging.INFO)
bot = Bot(TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sender_id INTEGER NOT NULL,
                sender_username TEXT,
                recipient_id INTEGER NOT NULL,
                message_text TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)


def display_user(user):
    username = f"@{user.username}" if user.username else "(username отсутствует)"
    return f"{user.full_name} | ID: <code>{user.id}</code> | {username}"


@dp.message(CommandStart())
async def start(message: Message):
    args = (message.text or "").split(maxsplit=1)
    if len(args) > 1 and args[1].startswith("msg_"):
        recipient_text = args[1][4:]
        if not recipient_text.isdigit():
            await message.answer("Некорректная ссылка.")
            return
        recipient_id = int(recipient_text)
        if recipient_id == message.from_user.id:
            await message.answer("Нельзя отправить сообщение самому себе через эту ссылку.")
            return
        await message.answer(
            "Напиши сообщение следующим сообщением — я передам его получателю.\n\n"
            "Важно: получатель не увидит твой аккаунт, но два администратора бота "
            "могут видеть Telegram ID, username (если есть) и текст сообщения."
        )
        # Store target temporarily in FSM-like in-memory mapping.
        pending_recipient[message.from_user.id] = recipient_id
        return

    me = await bot.get_me()
    link = f"https://t.me/{me.username}?start=msg_{message.from_user.id}"
    await message.answer(
        "Привет! Это бот для получения анонимных сообщений.\n\n"
        "Твоя персональная ссылка:\n"
        f"<code>{link}</code>\n\n"
        "Поделись ей. Отправители не видны получателю, однако администраторы "
        "могут видеть данные отправителя и текст сообщения."
    )


pending_recipient = {}


@dp.message(Command("cancel"))
async def cancel(message: Message):
    pending_recipient.pop(message.from_user.id, None)
    await message.answer("Отправка отменена. Чтобы начать заново, открой ссылку получателя.")


@dp.message(Command("admin"))
async def admin(message: Message):
    if message.from_user.id not in ADMIN_IDS:
        await message.answer("Доступ запрещён.")
        return

    with db() as conn:
        rows = conn.execute(
            "SELECT id, sender_id, sender_username, recipient_id, message_text, created_at "
            "FROM messages ORDER BY id DESC LIMIT 20"
        ).fetchall()

    if not rows:
        await message.answer("Сообщений пока нет.")
        return

    parts = ["<b>Последние 20 сообщений</b>\n"]
    for row in rows:
        username = f"@{row['sender_username']}" if row["sender_username"] else "(нет username)"
        text = row["message_text"]
        if len(text) > 700:
            text = text[:700] + "…"
        # Escape user-controlled text to avoid HTML formatting/injection.
        from html import escape
        parts.append(
            f"\n<b>#{row['id']} | {row['created_at']}</b>\n"
            f"Отправитель: <code>{row['sender_id']}</code> {username}\n"
            f"Получатель: <code>{row['recipient_id']}</code>\n"
            f"Текст: {escape(text)}"
        )
    output = "\n".join(parts)
    # Telegram message size limit; split into safe chunks.
    for i in range(0, len(output), 3800):
        await message.answer(output[i:i+3800])


@dp.message(F.text)
async def receive_text(message: Message):
    recipient_id = pending_recipient.pop(message.from_user.id, None)
    if not recipient_id:
        await message.answer("Чтобы отправить анонимное сообщение, сначала открой персональную ссылку получателя.")
        return

    text = message.text.strip()
    if not text:
        await message.answer("Пустое сообщение не отправлено.")
        return

    created_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    with db() as conn:
        cur = conn.execute(
            "INSERT INTO messages(sender_id, sender_username, recipient_id, message_text, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (message.from_user.id, message.from_user.username, recipient_id, text, created_at)
        )
        message_id = cur.lastrowid

    try:
        from html import escape
        await bot.send_message(
            recipient_id,
            "📩 <b>Тебе пришло анонимное сообщение:</b>\n\n" + escape(text)
        )
        await message.answer("Сообщение отправлено!")
    except Exception:
        await message.answer(
            "Не удалось доставить сообщение. Возможно, получатель ещё не запускал бота. "
            "Попроси его открыть бота и повтори отправку."
        )

    # Optional admin notification is intentionally omitted; admins can use /admin.
    logging.info("Stored message #%s from %s to %s", message_id, message.from_user.id, recipient_id)


@dp.message()
async def unsupported(message: Message):
    await message.answer("Пока принимаю только текстовые сообщения. Для отмены отправки используй /cancel.")


async def main():
    init_db()
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
