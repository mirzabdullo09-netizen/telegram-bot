import asyncio
import json
import logging
import os
import re
from datetime import datetime
from pathlib import Path

from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import KeyboardButton, ReplyKeyboardMarkup
from aiohttp import web

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_CHAT_ID_RAW = os.getenv("ADMIN_CHAT_ID", "0").strip()
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "").strip()
ALLOWED_ORIGIN = os.getenv("ALLOWED_ORIGIN", "*").strip()

try:
    ADMIN_CHAT_ID = int(ADMIN_CHAT_ID_RAW)
except ValueError:
    ADMIN_CHAT_ID = 0

PARENTS_FILE = Path("parents.json")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)

bot = Bot(token=BOT_TOKEN) if BOT_TOKEN else None
dp = Dispatcher()


class ParentAuthStates(StatesGroup):
    entering_name = State()
    entering_phone = State()


def normalize_phone(phone: str) -> str:
    """Telefon raqamni faqat oxirgi 9 ta raqamga keltiradi (masalan: 901234567)."""
    digits = re.sub(r"\D", "", str(phone or ""))
    return digits[-9:] if len(digits) >= 9 else digits


def load_parents() -> dict:
    if not PARENTS_FILE.exists():
        return {}
    try:
        data = json.loads(PARENTS_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_parents(parents: dict) -> None:
    PARENTS_FILE.write_text(json.dumps(parents, ensure_ascii=False, indent=2), encoding="utf-8")


def main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🔄 Ma'lumotlarni yangilash")],
            [KeyboardButton(text="ℹ️ Flex Edu haqida")],
        ],
        resize_keyboard=True,
    )


def format_parent_message(data: dict) -> str:
    event_type = str(data.get("type", "info")).strip().lower()
    student = data.get("student") or "O'quvchi"
    status = data.get("status") or "-"
    amount = data.get("amount") or "-"
    note = data.get("note") or ""
    date = data.get("date") or datetime.now().strftime("%Y-%m-%d")

    if event_type == "attendance":
        text = (
            "📋 <b>Davomat xabari</b>\n"
            f"📅 Sana: {date}\n"
            f"🎓 O'quvchi: {student}\n"
            f"📌 Holat: <b>{status}</b>"
        )
    elif event_type == "payment":
        text = (
            "💳 <b>Oylik to'lov xabari</b>\n"
            f"📅 Sana: {date}\n"
            f"🎓 O'quvchi: {student}\n"
            f"💰 Summa: <b>{amount}</b>"
        )
    elif event_type == "holiday":
        text = (
            "🎉 <b>Dam olish / Bayram e'loni</b>\n"
            f"📅 Sana: {date}\n"
            f"📌 Holat: <b>{status or 'Dam berildi'}</b>"
        )
    else:
        text = (
            "📌 <b>Flex Edu yangiligi</b>\n"
            f"📅 Sana: {date}\n"
            f"🎓 O'quvchi: {student}"
        )

    if note:
        text += f"\n📝 Izoh: {note}"
    return text


# --- Ota-ona ro'yxatdan o'tishi ---
@dp.message(CommandStart())
async def cmd_start(message: types.Message, state: FSMContext):
    await state.set_state(ParentAuthStates.entering_name)
    await message.answer(
        "Assalomu alaykum! <b>Flex Edu</b> ota-onalar botiga xush kelibsiz.\n\n"
        "Farzandingizning keldi-ketdisi, to'lovlar va dam olish kunlari haqida xabar olish uchun ro'yxatdan o'ting.\n\n"
        "1️⃣ Iltimos, <b>ism va familiyangizni</b> kiriting:",
        parse_mode="HTML",
        reply_markup=types.ReplyKeyboardRemove(),
    )


@dp.message(F.text == "🔄 Ma'lumotlarni yangilash")
async def update_info(message: types.Message, state: FSMContext):
    await cmd_start(message, state)


@dp.message(F.text == "ℹ️ Flex Edu haqida")
async def about_edu(message: types.Message):
    await message.answer(
        "🌐 Sayt: https://flex-edu.netlify.app/\n"
        "Bu bot orqali sizga farzandingizning davomat, oylik to'lov va dam olish kunlari haqida xabarlar yuboriladi."
    )


@dp.message(Command("myid"))
async def cmd_myid(message: types.Message):
    await message.answer(f"Chat ID: <code>{message.chat.id}</code>", parse_mode="HTML")


@dp.message(Command("parents"))
async def cmd_parents(message: types.Message):
    if ADMIN_CHAT_ID and message.chat.id != ADMIN_CHAT_ID:
        return
    parents = load_parents()
    await message.answer(f"Ulangan ota-onalar soni: <b>{len(parents)}</b> ta", parse_mode="HTML")


@dp.message(ParentAuthStates.entering_name)
async def process_name(message: types.Message, state: FSMContext):
    full_name = (message.text or "").strip()
    if len(full_name) < 2:
        await message.answer("Iltimos, ism va familiyangizni to'liqroq kiriting:")
        return

    await state.update_data(full_name=full_name)
    await state.set_state(ParentAuthStates.entering_phone)

    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="📱 Telefon raqamni yuborish", request_contact=True)]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )
    await message.answer(
        "2️⃣ Endi o'quv markazga berilgan <b>telefon raqamingizni</b> yuboring (tugmani bosing yoki yozib qoldiring):",
        parse_mode="HTML",
        reply_markup=kb,
    )


@dp.message(ParentAuthStates.entering_phone)
async def process_phone(message: types.Message, state: FSMContext):
    raw_phone = message.contact.phone_number if message.contact else (message.text or "").strip()
    norm_phone = normalize_phone(raw_phone)

    if len(norm_phone) < 9:
        await message.answer("Telefon raqam noto'g'ri kiritildi. Masalan: +998901234567")
        return

    data = await state.get_data()
    full_name = data.get("full_name", "Ota-ona")

    parents = load_parents()
    parents[norm_phone] = {
        "chat_id": message.chat.id,
        "full_name": full_name,
        "phone": raw_phone,
        "updated_at": datetime.now().isoformat(timespec="seconds"),
    }
    save_parents(parents)
    await state.clear()

    await message.answer(
        f"✅ Rahmat, <b>{full_name}</b>!\n"
        f"📞 Raqamingiz (<code>{raw_phone}</code>) muvaffaqiyatli ulandi.\n\n"
        "Endi keldi-ketdi, oylik to'lov va dam olish xabarlari sizga shu bot orqali keladi.",
        parse_mode="HTML",
        reply_markup=main_menu(),
    )

    if ADMIN_CHAT_ID and bot and message.chat.id != ADMIN_CHAT_ID:
        await bot.send_message(
            ADMIN_CHAT_ID,
            f"🆕 <b>Yangi ota-ona ulandi:</b>\n👤 {full_name}\n📞 {raw_phone}",
            parse_mode="HTML",
        )


# --- CORS va Sayt uchun Webhook ---
def cors_headers() -> dict:
    return {
        "Access-Control-Allow-Origin": ALLOWED_ORIGIN,
        "Access-Control-Allow-Methods": "POST, GET, OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type, X-Webhook-Secret",
    }


@web.middleware
async def cors_middleware(request: web.Request, handler):
    if request.method == "OPTIONS":
        return web.Response(status=204, headers=cors_headers())
    response = await handler(request)
    response.headers.update(cors_headers())
    return response


async def health_check(request: web.Request) -> web.Response:
    return web.Response(text="Flex Edu Parent Bot OK")


async def notify_webhook(request: web.Request) -> web.Response:
    if not WEBHOOK_SECRET:
        return web.json_response({"ok": False, "error": "WEBHOOK_SECRET not configured"}, status=500)

    if request.headers.get("X-Webhook-Secret", "") != WEBHOOK_SECRET:
        return web.json_response({"ok": False, "error": "Unauthorized"}, status=401)

    try:
        payload = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)

    if not bot:
        return web.json_response({"ok": False, "error": "Bot not initialized"}, status=500)

    event_type = str(payload.get("type", "")).strip().lower()
    text = format_parent_message(payload)
    parents = load_parents()
    sent_count = 0

    # Bayram / dam olish bo'lsa va aniq telefon berilmasa -> hamma ulangan ota-onalarga yuboradi
    target_phone_raw = payload.get("parent_phone") or payload.get("phone") or ""
    norm_phone = normalize_phone(target_phone_raw)

    if event_type == "holiday" and not norm_phone:
        for info in parents.values():
            try:
                await bot.send_message(info["chat_id"], text, parse_mode="HTML")
                sent_count += 1
            except Exception as e:
                logging.warning("Send holiday failed: %s", e)
        return web.json_response({"ok": True, "mode": "broadcast", "sent": sent_count})

    # Aniq bitta ota-onaga yuborish (keldi-ketdi yoki to'lov)
    if norm_phone and norm_phone in parents:
        chat_id = parents[norm_phone]["chat_id"]
        await bot.send_message(chat_id, text, parse_mode="HTML")
        return web.json_response({"ok": True, "mode": "single", "sent": 1})

    # Agar ota-ona hali botga ulanmagan bo'lsa, adminga xabar berib qo'yadi
    if ADMIN_CHAT_ID:
        await bot.send_message(
            ADMIN_CHAT_ID,
            f"⚠️ <i>Ota-ona botga ulanmagan ({target_phone_raw}):</i>\n\n{text}",
            parse_mode="HTML",
        )
    return web.json_response({"ok": False, "error": "Parent not registered in bot"}, status=404)


async def start_http_server() -> web.AppRunner:
    app = web.Application(middlewares=[cors_middleware])
    app.router.add_get("/", health_check)
    app.router.add_post("/api/notify", notify_webhook)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.environ.get("PORT", 10000))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    logging.info("HTTP server listening on 0.0.0.0:%s", port)
    return runner


async def main():
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN muhit o'zgaruvchisi kiritilmagan")

    runner = await start_http_server()
    await bot.delete_webhook(drop_pending_updates=True)
    try:
        await dp.start_polling(bot)
    finally:
        await runner.cleanup()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
