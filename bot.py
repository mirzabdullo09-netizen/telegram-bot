import asyncio
import logging
import os
from html import escape

from aiohttp import web
from aiogram import Bot, Dispatcher, F, types
from aiogram.client.default import DefaultBotProperties
from aiogram.filters import CommandStart
from aiogram.types import KeyboardButton, ReplyKeyboardMarkup

# Render -> Environment bo'limiga kiritiladi
TOKEN = os.environ["BOT_TOKEN"]
TEACHER_CONTACT = os.getenv("TEACHER_CONTACT", "O'quv markazi ma'muriyatiga murojaat qiling.")
DEMO_PARENT_ID = int(os.getenv("DEMO_PARENT_ID", "0"))  # sinov uchun o'z Telegram ID'ingiz

# Stiker file_id lari (botga stiker yuborsangiz, ID sini qaytaradi)
STICKERS = {k: os.getenv(f"STICKER_{k.upper()}", "") for k in ("start", "came", "left", "grade")}

bot = Bot(token=TOKEN, default=DefaultBotProperties(parse_mode="HTML"))
dp = Dispatcher()

# NAMUNA ma'lumotlar (hali saytdan olinmaydi)
GROUP = "English Intermediate #3"
STUDENTS_DB = {
    101: {"name": "Ali Valiyev", "group": GROUP, "parent_id": DEMO_PARENT_ID, "score": 132,
          "status": "Darsda 🟢", "last_time": "14:02", "last_grade": "5 / 5",
          "last_comment": "Bugun darsda juda faol bo'ldi, uy vazifalari a'lo!"},
    102: {"name": "Madina Karimova", "group": GROUP, "score": 145},
    103: {"name": "Jasur Toshmatov", "group": GROUP, "score": 138},
    104: {"name": "Azizbek Alimov", "group": GROUP, "score": 120},
    105: {"name": "Laylo Xasanova", "group": GROUP, "score": 115},
}

B_ATT, B_RATE = "🚪 Keldi / Ketdi", "🏆 Reyting"
B_GRADE, B_STAT = "⭐️ Baho va Izohlar", "📊 Statistika"
B_CHILD, B_CALL = "👦 Farzandim", "📞 O'qituvchi bilan aloqa"
LINE = "━━━━━━━━━━━━━━"


def menu():
    rows = [[B_ATT, B_RATE], [B_GRADE, B_STAT], [B_CHILD, B_CALL]]
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=t) for t in r] for r in rows],
        resize_keyboard=True, input_field_placeholder="Bo'limni tanlang 👇")


def card(title, *lines):
    return f"<b>{title}</b>\n{LINE}\n" + "\n".join(lines)


async def sticker(chat_id, key):
    if STICKERS[key]:
        try:
            await bot.send_sticker(chat_id, STICKERS[key])
        except Exception:
            logging.exception("Stiker yuborilmadi: %s", key)


async def find_child(message):
    for sid, s in STUDENTS_DB.items():
        if s.get("parent_id") == message.from_user.id:
            return sid, s
    await message.answer(card("🔒 Hali bog'lanmagan",
        f"Sizning Telegram ID: <code>{message.from_user.id}</code>",
        "Uni o'quv markaziga yuboring."))
    return None, None


def rank(sid):
    group = STUDENTS_DB[sid]["group"]
    top = sorted((i for i, s in STUDENTS_DB.items() if s["group"] == group),
                 key=lambda i: STUDENTS_DB[i]["score"], reverse=True)
    return top, top.index(sid) + 1


def comment_for(score):
    if score >= 140:
        return "🚀 Ajoyib natija! Shu zaylda davom etsin."
    if score >= 125:
        return "💪 Yaxshi ketyapti, yana ozgina harakat!"
    return "🌱 Uy vazifalarini birga ko'rib chiqsangiz, natija o'sadi."


@dp.message(CommandStart())
async def start(message: types.Message):
    await sticker(message.chat.id, "start")
    await message.answer(card("📚 FLEX EDU | Ota-onalar paneli",
        f"Assalomu alaykum, {escape(message.from_user.first_name)}! 👋",
        "",
        "🚪 Davomatni kuzating",
        "⭐️ Baho va izohlarni o'qing",
        "🏆 Guruhdagi o'rnini biling"), reply_markup=menu())


@dp.message(F.text == B_ATT)
async def attendance(message: types.Message):
    _, s = await find_child(message)
    if s:
        await message.answer(card("🚪 Davomat",
            f"👤 {escape(s['name'])}", f"📍 Holat: <b>{s['status']}</b>",
            f"🕒 Vaqt: {s['last_time']}"))


@dp.message(F.text == B_RATE)
async def rating(message: types.Message):
    sid, s = await find_child(message)
    if not s:
        return
    top, place = rank(sid)
    medals = ["🥇", "🥈", "🥉"]
    rows = []
    for n, i in enumerate(top, 1):
        mark = medals[n - 1] if n <= 3 else f"{n}."
        # boshqa bolalarning ismi ko'rsatilmaydi
        who = f"<b>{escape(s['name'])}</b> 👈" if i == sid else "O'quvchi"
        rows.append(f"{mark} {who} — {STUDENTS_DB[i]['score']} ball")
    tail = "👑 Guruhda birinchi o'rinda!"
    if place > 1:
        diff = STUDENTS_DB[top[place - 2]]["score"] - s["score"] + 1
        tail = f"🔥 {place - 1}-o'ringa o'tish uchun yana {diff} ball"
    await message.answer(card("🏆 Guruh reytingi", f"📚 {escape(s['group'])}", "", *rows, "",
        f"📍 O'rni: <b>{place}-o'rin</b> ({len(top)} o'quvchidan)", tail))


@dp.message(F.text == B_GRADE)
async def grades(message: types.Message):
    _, s = await find_child(message)
    if s:
        await message.answer(card("⭐️ Oxirgi baho",
            f"👤 {escape(s['name'])}", f"🎯 Baho: <b>{s['last_grade']}</b>", "",
            f"💬 <blockquote>{escape(s['last_comment'])}</blockquote>"))


@dp.message(F.text == B_STAT)
async def stats(message: types.Message):
    sid, s = await find_child(message)
    if not s:
        return
    top, place = rank(sid)
    best = STUDENTS_DB[top[0]]["score"]
    filled = round(10 * s["score"] / best) if best else 0
    await message.answer(card("📊 Statistika",
        f"💎 Ball: <b>{s['score']}</b>", f"🏅 O'rin: <b>{place} / {len(top)}</b>",
        f"{'🟩' * filled}{'⬜️' * (10 - filled)}", "<i>(guruhdagi eng yuqori ballga nisbatan)</i>",
        "", comment_for(s["score"])))


@dp.message(F.text == B_CHILD)
async def child(message: types.Message):
    _, s = await find_child(message)
    if s:
        await message.answer(card("👦 Farzandim",
            f"👤 {escape(s['name'])}", f"📚 {escape(s['group'])}", f"💎 {s['score']} ball"))


@dp.message(F.text == B_CALL)
async def contact(message: types.Message):
    await message.answer(card("📞 Aloqa", escape(TEACHER_CONTACT)))


@dp.message(F.sticker)
async def sticker_id(message: types.Message):
    await message.answer(f"Stiker ID:\n<code>{message.sticker.file_id}</code>")


@dp.message()
async def other(message: types.Message):
    await message.answer("Pastdagi menyudan bo'limni tanlang 👇", reply_markup=menu())


async def notify_parent_attendance(parent_id: int, student_name: str, group: str, is_came: bool, time_str: str):
    await sticker(parent_id, "came" if is_came else "left")
    title = "🟢 Farzandingiz darsga keldi!" if is_came else "👋 Dars tugadi, farzandingiz ketdi"
    wish = "✨ Yaxshi dars tilaymiz!" if is_came else "🏠 Uyga eson-omon yetib olsin!"
    await bot.send_message(parent_id, card(title,
        f"👤 {escape(student_name)}", f"📚 {escape(group)}", f"🕒 {escape(time_str)}", "", wish))


async def notify_parent_grade(parent_id: int, student_name: str, group: str, grade: str, comment: str, teacher: str):
    await sticker(parent_id, "grade")
    await bot.send_message(parent_id, card("⭐️ Yangi baho!",
        f"👤 {escape(student_name)}", f"📚 {escape(group)}", f"🎯 Baho: <b>{escape(grade)}</b>", "",
        f"<blockquote>{escape(comment)}</blockquote>", f"👨‍🏫 {escape(teacher)}"))


async def health(request):
    return web.Response(text="FLEX EDU bot ishlayapti")


async def main():
    logging.basicConfig(level=logging.INFO)
    # Render Web Service port ochilishini kutadi
    app = web.Application()
    app.router.add_get("/", health)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", int(os.getenv("PORT", "10000"))).start()
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
