import os
import json
import asyncio
from pathlib import Path
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.types import Message
from aiohttp import web

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "change-me-secret")
PORT = int(os.getenv("PORT", 8080))

LINKS_FILE = Path("user_links.json")  # { "student_id": chat_id }

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()


def load_links() -> dict:
    if LINKS_FILE.exists():
        return json.loads(LINKS_FILE.read_text(encoding="utf-8"))
    return {}


def save_links(data: dict) -> None:
    LINKS_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


@dp.message(CommandStart())
async def cmd_start(message: Message):
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) == 2 and parts[1].strip():
        student_id = parts[1].strip()
        links = load_links()
        links[student_id] = message.chat.id
        save_links(links)
        await message.answer(
            f"✅ Bot muvaffaqiyatli ulandi!\nID: <code>{student_id}</code>\n"
            "Endi davomat, to‘lov va bayram xabarlari shu yerga keladi.",
            parse_mode="HTML",
        )
    else:
        await message.answer(
            "Assalomu alaykum! O‘quv markazi xabarnoma botiga xush kelibsiz.\n"
            "Ulanish uchun saytdagi shaxsiy havola orqali kiring yoki ID yuboring:\n"
            "Masalan: <code>ID:1042</code>",
            parse_mode="HTML",
        )


@dp.message(F.text.startswith("ID:"))
async def link_by_text(message: Message):
    student_id = message.text.split(":", 1)[1].strip()
    if not student_id:
        await message.answer("ID bo‘sh bo‘lmasligi kerak.")
        return
    links = load_links()
    links[student_id] = message.chat.id
    save_links(links)
    await message.answer(f"✅ <code>{student_id}</code> ID bilan ulandingiz!", parse_mode="HTML")


async def handle_health(request: web.Request):
    return web.Response(text="OK")


async def handle_notify(request: web.Request):
    secret = request.headers.get("X-Webhook-Secret", "")
    if secret != WEBHOOK_SECRET:
        return web.json_response({"ok": False, "error": "unauthorized"}, status=401)

    try:
        payload = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "invalid json"}, status=400)

    event_type = payload.get("type")
    links = load_links()

    if event_type == "holiday":
        title = payload.get("title", "Bayram tabrigi")
        text = payload.get("message", "")
        msg = f"🎉 <b>{title}</b>\n\n{text}"
        target_chats = payload.get("chat_ids") or list(links.values())
        sent = 0
        for chat_id in set(target_chats):
            try:
                await bot.send_message(chat_id, msg, parse_mode="HTML")
                sent += 1
            except Exception:
                pass
        return web.json_response({"ok": True, "sent": sent})

    student_id = str(payload.get("student_id", "")).strip()
    chat_id = payload.get("chat_id") or links.get(student_id)
    if not chat_id:
        return web.json_response({"ok": False, "error": "student not linked"}, status=404)

    student_name = payload.get("student_name", "O‘quvchi")

    if event_type == "attendance":
        status = payload.get("status", "keldi")
        time_str = payload.get("time", "")
        course = payload.get("course", "")
        icon = {"keldi": "🟢", "ketdi": "🔵", "kelmadi": "🔴"}.get(status, "ℹ️")
        msg = (
            f"{icon} <b>Davomat xabari</b>\n"
            f"O‘quvchi: <b>{student_name}</b>\n"
            f"Holat: <b>{status}</b>\n"
            + (f"Kurs: {course}\n" if course else "")
            + (f"Vaqt: {time_str}" if time_str else "")
        )
    elif event_type == "payment":
        amount = payload.get("amount", "")
        month = payload.get("month", "")
        msg = (
            f"💳 <b>Oylik to‘lov qabul qilindi</b>\n"
            f"O‘quvchi: <b>{student_name}</b>\n"
            + (f"Davr: {month}\n" if month else "")
            + (f"Summa: <b>{amount}</b>" if amount else "")
        )
    else:
        msg = payload.get("message") or "Yangi xabarnoma."

    await bot.send_message(chat_id, msg, parse_mode="HTML")
    return web.json_response({"ok": True})


async def main():
    app = web.Application()
    app.router.add_get("/", handle_health)
    app.router.add_get("/health", handle_health)
    app.router.add_post("/webhook/notify", handle_notify)

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", PORT)
    await site.start()

    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
