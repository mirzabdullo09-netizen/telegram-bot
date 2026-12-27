import asyncio
import logging
from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import CommandStart
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton

TOKEN = "BOT_TOKENINGIZNI_SHU_YERGA_YOZING"

# Stiker ID lari (O'zingizga yoqqan stikerning file_id sini qo'yishingiz mumkin)
STICKER_CAME = "CAACAgIAAxkBAAEL..."   # Keldi stikeri (masalan, quvnoq salom)
STICKER_LEFT = "CAACAgIAAxkBAAEL..."   # Ketdi stikeri (masalan, xayr)
STICKER_GRADE = "CAACAgIAAxkBAAEL..."  # A'lo baho stikeri (masalan, yulduzcha)

bot = Bot(token=TOKEN)
dp = Dispatcher()

# --- Namuna ma'lumotlar bazasi (Keyinchalik SQLite / PostgreSQL ga ulaysiz) ---
STUDENTS_DB = {
    101: {
        "name": "Ali Valiyev",
        "group": "English Intermediate #3",
        "parent_id": 123456789,  # Ota-onaning Telegram ID si
        "score": 132,
        "status": "Darsda 🟢",
        "last_time": "14:02",
        "last_grade": "5 / 5",
        "last_comment": "Bugun darsda juda faol bo'ldi, uy vazifalari a'lo!"
    },
    102: {"name": "Madina Karimova", "group": "English Intermediate #3", "score": 145},
    103: {"name": "Jasur Toshmatov", "group": "English Intermediate #3", "score": 138},
    104: {"name": "Azizbek Alimov", "group": "English Intermediate #3", "score": 120},
    105: {"name": "Laylo Xasanova", "group": "English Intermediate #3", "score": 115},
}

# --- Asosiy menyu tugmalari ---
def main_menu():
    kb = [
        [KeyboardButton(text="🟢 Keldi / Ketdi"), KeyboardButton(text="🏆 Reyting")],
        [KeyboardButton(text="⭐️ Baho va Izohlar"), KeyboardButton(text="📊 Statistika")],
        [KeyboardButton(text="👤 Farzandim"), KeyboardButton(text="📞 O'qituvchi bilan aloqa")]
    ]
    return ReplyKeyboardMarkup(keyboard=kb, resize_keyboard=True)

# --- /start buyrug'i ---
@dp.message(CommandStart())
async def cmd_start(message: types.Message):
    text = (
        "📚 <b>Flex Edu — Ota-onalar paneli</b>\n\n"
        "Assalomu alaykum! Farzandingizning darsdagi davomati, "
        "reytingi va o'qituvchi izohlarini shu yerdan kuzatib boring."
    )
    await message.answer(text, parse_mode="HTML", reply_markup=main_menu())

# --- 1. Keldi / Ketdi bo'limi ---
@dp.message(F.text == "🟢 Keldi / Ketdi")
async def show_attendance(message: types.Message):
    student = STUDENTS_DB[101]
    text = (
        f"<b>{student['status']} Holat ma'lumoti</b>\n\n"
        f"👤 <b>O'quvchi:</b> {student['name']}\n"
        f"📚 <b>Guruh:</b> {student['group']}\n"
        f"🕒 <b>Oxirgi vaqt:</b> {student['last_time']}\n"
    )
    await message.answer(text, parse_mode="HTML")

# --- 2. Reyting bo'limi ---
@dp.message(F.text == "🏆 Reyting")
async def show_rating(message: types.Message):
    my_student_id = 101
    my_group = STUDENTS_DB[my_student_id]["group"]

    # Guruhdagi o'quvchilarni ball bo'yicha saralash
    group_students = [
        (sid, data) for sid, data in STUDENTS_DB.items()
        if data["group"] == my_group
    ]
    group_students.sort(key=lambda x: x[1]["score"], reverse=True)

    text = f"🏆 <b>Guruh Reytingi</b>\n📚 <b>Guruh:</b> {my_group}\n\n"
    medals = ["🥇", "🥈", "🥉"]
    my_rank = 0
    my_score = 0
    next_score = None

    for idx, (sid, data) in enumerate(group_students, start=1):
        medal = medals[idx - 1] if idx <= 3 else f"{idx}."
        if sid == my_student_id:
            my_rank = idx
            my_score = data["score"]
            text += f"{medal} <b>{data['name']} — {data['score']} ball</b> ⬅️ <i>(Sizning farzandingiz)</i>\n"
            if idx > 1:
                next_score = group_students[idx - 2][1]["score"]
        else:
            text += f"{medal} {data['name']} — {data['score']} ball\n"

    text += f"\n📍 <b>O'rni:</b> {my_rank}-o'rin ({len(group_students)} nafar o'quvchidan)\n"
    if next_score:
        diff = next_score - my_score
        text += f"🔥 <i>{my_rank - 1}-o'ringa chiqish uchun yana {diff} ball kerak!</i>"

    await message.answer(text, parse_mode="HTML")

# --- 3. Baho va Izohlar bo'limi ---
@dp.message(F.text == "⭐️ Baho va Izohlar")
async def show_grades(message: types.Message):
    student = STUDENTS_DB[101]
    text = (
        "⭐️ <b>Oxirgi baho va o'qituvchi izohi</b>\n\n"
        f"👤 <b>O'quvchi:</b> {student['name']}\n"
        f"📚 <b>Guruh:</b> {student['group']}\n"
        f"🎯 <b>Baho:</b> {student['last_grade']}\n\n"
        f"💬 <b>Izoh:</b>\n<i>\"{student['last_comment']}\"</i>"
    )
    await message.answer(text, parse_mode="HTML")

# --- O'qituvchi o'quvchini "Keldi" / "Ketdi" qilganda yoki izoh yozganda chaqiriladigan funksiyalar ---
async def notify_parent_attendance(parent_id: int, student_name: str, group: str, is_came: bool, time_str: str):
    if is_came:
        # await bot.send_sticker(chat_id=parent_id, sticker=STICKER_CAME)
        text = (
            "🟢 <b>Farzandingiz darsga keldi!</b>\n\n"
            f"👤 <b>O'quvchi:</b> {student_name}\n"
            f"📚 <b>Guruh:</b> {group}\n"
            f"🕒 <b>Vaqt:</b> {time_str}\n\n"
            "<i>Yaxshi dars tilaymiz!</i> ✨"
        )
    else:
        # await bot.send_sticker(chat_id=parent_id, sticker=STICKER_LEFT)
        text = (
            "👋 <b>Farzandingiz darsdan chiqdi!</b>\n\n"
            f"👤 <b>O'quvchi:</b> {student_name}\n"
            f"📚 <b>Guruh:</b> {group}\n"
            f"🕒 <b>Vaqt:</b> {time_str}\n\n"
            "<i>Uyga eson-omon yetib olsin!</i> 🏠"
        )
    await bot.send_message(chat_id=parent_id, text=text, parse_mode="HTML")

async def notify_parent_grade(parent_id: int, student_name: str, group: str, grade: str, comment: str, teacher: str):
    # await bot.send_sticker(chat_id=parent_id, sticker=STICKER_GRADE)
    text = (
        "⭐️ <b>Yangi baho va o'qituvchi izohi!</b>\n\n"
        f"👤 <b>O'quvchi:</b> {student_name}\n"
        f"📚 <b>Guruh:</b> {group}\n"
        f"🎯 <b>Baho:</b> {grade}\n\n"
        f"💬 <b>O'qituvchi izohi:</b>\n<i>\"{comment}\"</i>\n\n"
        f"👨‍🏫 <i>O'qituvchi: {teacher}</i>"
    )
    await bot.send_message(chat_id=parent_id, text=text, parse_mode="HTML")

async def main():
    logging.basicConfig(level=logging.INFO)
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
