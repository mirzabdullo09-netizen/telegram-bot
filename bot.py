import asyncio
import json
import logging
import os
import re
from datetime import datetime, timedelta, timezone
from html import escape

from aiohttp import ClientSession, web
from aiogram import Bot, Dispatcher, F, types
from aiogram.client.default import DefaultBotProperties
from aiogram.filters import CommandStart
from aiogram.types import KeyboardButton, ReplyKeyboardMarkup

# Render -> Environment bo'limiga kiritiladi
TOKEN = os.environ["BOT_TOKEN"]
TEACHER_CONTACT = os.getenv("TEACHER_CONTACT", "O'quv markazi ma'muriyatiga murojaat qiling.")
SITE_URL = os.getenv("SUPABASE_URL", "https://vmndeweglsuvtgouybft.supabase.co")
SITE_KEY = os.getenv("SUPABASE_KEY", "sb_publishable_EdtcFAO51MemIQ67ZLqGlA_pE4MHfMO")
SITE_LOGIN = os.environ["SITE_LOGIN"]        # saytdagi admin logini
SITE_PASSWORD = os.environ["SITE_PASSWORD"]  # admin paroli (faqat Render'da!)
LINKS_FILE = os.getenv("LINKS_FILE", "links.json")

# Stiker file_id lari (botga stiker yuborsangiz, ID sini qaytaradi)
STICKERS = {k: os.getenv(f"STICKER_{k.upper()}", "") for k in ("start", "came", "left", "grade")}

bot = Bot(token=TOKEN, default=DefaultBotProperties(parse_mode="HTML"))
dp = Dispatcher()

DB, TOKENS, PENDING = {}, {"t": None}, {}
try:
    with open(LINKS_FILE) as f:
        LINKS = json.load(f)  # {telegram_id: student_id}
except (OSError, ValueError):
    LINKS = {}


async def rpc(name, args):
    async with ClientSession() as http:
        async with http.post(f"{SITE_URL}/rest/v1/rpc/{name}", json=args,
                             headers={"apikey": SITE_KEY}) as r:
            data = await r.json(content_type=None) or {}
            if r.status >= 400 or data.get("error"):
                raise RuntimeError(data.get("error") or data.get("message"))
            return data


async def pull():
    for attempt in (1, 2):
        try:
            if not TOKENS["t"]:
                res = await rpc("fe_login", {"p_login": SITE_LOGIN, "p_password": SITE_PASSWORD, "p_role": "admin"})
                TOKENS["t"] = res["token"]
            data = await rpc("fe_db", {"p_token": TOKENS["t"]})
            DB.clear()
            DB.update(data)
            return
        except Exception:
            TOKENS["t"] = None  # sessiya tugagan bo'lsa, qayta kiradi
            if attempt == 2:
                raise


def students():
    return {x["id"]: x for x in DB.get("students", []) if x.get("active", True)}


def group_name(s):
    return next((g["name"] for g in DB.get("groups", []) if g["id"] == s.get("groupId")), "Guruhsiz")


def today():
    return datetime.now(timezone(timedelta(hours=5))).strftime("%Y-%m-%d")


def average(sid):
    month = today()[:7]
    v = [g["score"] for d, g in (DB.get("grades", {}).get(sid) or {}).items()
         if d.startswith(month) and isinstance(g.get("score"), (int, float))]
    return round(sum(v) / len(v), 1) if v else 0


def digits(x):
    return re.sub(r"\D", "", x or "")[-9:]


def norm(x):
    return sorted(re.sub(r"[`'‘’ʻʼ]", "", (x or "").lower()).split())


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


def ask_phone():
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text="📱 Raqamimni yuborish", request_contact=True)]],
                               resize_keyboard=True, one_time_keyboard=True)


async def find_child(message):
    sid = LINKS.get(str(message.from_user.id))
    s = students().get(sid)
    if s:
        return sid, s
    await message.answer(card("🔒 Ro'yxatdan o'tmagansiz", "Boshlash uchun /start bosing."))
    return None, None


def rank(sid):
    all_ = students()
    top = sorted((i for i, s in all_.items() if s.get("groupId") == all_[sid].get("groupId")),
                 key=average, reverse=True)
    return top, top.index(sid) + 1


def comment_for(score):
    if score >= 9:
        return "🚀 Ajoyib natija! Shu zaylda davom etsin."
    if score >= 7:
        return "💪 Yaxshi ketyapti, yana ozgina harakat!"
    return "🌱 Uy vazifalarini birga ko'rib chiqsangiz, natija o'sadi."


@dp.message(CommandStart())
async def start(message: types.Message):
    await sticker(message.chat.id, "start")
    if LINKS.get(str(message.from_user.id)):
        await message.answer(card("📚 FLEX EDU", "Xush kelibsiz! 👋"), reply_markup=menu())
        return
    PENDING.pop(message.from_user.id, None)
    await message.answer(card("📚 FLEX EDU | Ro'yxatdan o'tish",
        "Assalomu alaykum! 👋", "Pastdagi tugma orqali telefon raqamingizni yuboring."),
        reply_markup=ask_phone())


@dp.message(F.contact)
async def got_phone(message: types.Message):
    c = message.contact
    if c.user_id != message.from_user.id:  # birovning raqami qabul qilinmaydi
        await message.answer("Faqat o'z raqamingizni tugma orqali yuboring.", reply_markup=ask_phone())
        return
    PENDING[message.from_user.id] = digits(c.phone_number)
    await message.answer("✍️ Endi farzandingizning <b>ism va familiyasini</b> saytdagidek yozing:")


@dp.message(F.text == B_ATT)
async def attendance(message: types.Message):
    sid, s = await find_child(message)
    if s:
        r = (DB.get("records", {}).get(sid) or {}).get(today()) or {}
        state = "🔴 Kelmadi" if r.get("absent") else "👋 Ketdi" if r.get("out") else "🟢 Darsda" if r.get("in") else "⏳ Hali belgilanmagan"
        await message.answer(card("🚪 Bugungi davomat", f"👤 {escape(s['name'])}", f"📍 <b>{state}</b>",
            f"🟢 Keldi: {r.get('in') or '—'}", f"👋 Ketdi: {r.get('out') or '—'}"))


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
        rows.append(f"{mark} {who} — {average(i)}")
    tail = "👑 Guruhda birinchi o'rinda!" if place == 1 else \
        f"🔥 {place - 1}-o'ringacha farq: {round(average(top[place - 2]) - average(sid), 1)}"
    await message.answer(card("🏆 Guruh reytingi (shu oy)", f"📚 {escape(group_name(s))}", "", *rows, "",
        f"📍 O'rni: <b>{place}-o'rin</b> ({len(top)} o'quvchidan)", tail))


@dp.message(F.text == B_GRADE)
async def grades(message: types.Message):
    sid, s = await find_child(message)
    if not s:
        return
    last = sorted((DB.get("grades", {}).get(sid) or {}).items(), reverse=True)[:5]
    rows = [f"📅 {d}: <b>{g.get('score', '—')}</b>\n💬 {escape(g.get('note') or 'izoh yo`q')}" for d, g in last]
    await message.answer(card("⭐️ Oxirgi baholar", *(rows or ["Hali baho qo'yilmagan."])))


@dp.message(F.text == B_STAT)
async def stats(message: types.Message):
    sid, s = await find_child(message)
    if not s:
        return
    a = average(sid)
    n = min(10, round(a))
    await message.answer(card("📊 Shu oy statistikasi", f"💎 O'rtacha baho: <b>{a or '—'}</b>",
        "🟩" * n + "⬜️" * (10 - n), "", comment_for(a) if a else "Hali baho yo'q."))


@dp.message(F.text == B_CHILD)
async def child(message: types.Message):
    _, s = await find_child(message)
    if s:
        await message.answer(card("👦 Farzandim", f"👤 {escape(s['name'])}", f"📚 {escape(group_name(s))}"))


@dp.message(F.text == B_CALL)
async def contact(message: types.Message):
    await message.answer(card("📞 Aloqa", escape(TEACHER_CONTACT)))


@dp.message(F.sticker)
async def sticker_id(message: types.Message):
    await message.answer(f"Stiker ID:\n<code>{message.sticker.file_id}</code>")


@dp.message()
async def other(message: types.Message):
    phone = PENDING.get(message.from_user.id)
    if not phone:
        await message.answer("Menyudan tanlang yoki /start bosing 👇")
        return
    await pull()
    for sid, st in students().items():
        phones = {digits(st.get("phone")), digits(st.get("parentPhone"))}
        if phone in phones and norm(st.get("name")) == norm(message.text):
            LINKS[str(message.from_user.id)] = sid
            with open(LINKS_FILE, "w") as f:
                json.dump(LINKS, f)
            PENDING.pop(message.from_user.id)
            await message.answer(card("✅ Ulandingiz!", f"👦 {escape(st['name'])}",
                                      f"📚 {escape(group_name(st))}"), reply_markup=menu())
            return
    await message.answer("❌ Ism va raqam saytdagi ma'lumotga mos kelmadi. Ismni qayta yozing "
                         "yoki markazga murojaat qiling.")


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


def events():
    out = {}
    for sid, st in students().items():
        for d, r in (DB.get("records", {}).get(sid) or {}).items():
            for k in ("in", "out"):
                if r.get(k):
                    out[(sid, d, k)] = str(r[k])
        for d, g in (DB.get("grades", {}).get(sid) or {}).items():
            if g.get("score") is not None or g.get("note"):
                out[(sid, d, "grade")] = (g.get("score"), g.get("note"))
    return out


async def watch():
    """Saytni har 60 soniyada tekshiradi va yangiliklarni yuboradi."""
    seen = None
    while True:
        try:
            await pull()
            now = events()
            if seen is not None:
                for (sid, d, kind), val in now.items():
                    if seen.get((sid, d, kind)) == val or d != today():
                        continue
                    st = students()[sid]
                    for uid, linked in list(LINKS.items()):
                        if linked != sid:
                            continue
                        try:
                            if kind == "grade":
                                teacher = next((t["name"] for t in DB.get("teachers", []) if t["id"] == st.get("teacherId")), "—")
                                await notify_parent_grade(int(uid), st["name"], group_name(st),
                                    str(val[0] if val[0] is not None else "—"), val[1] or "—", teacher)
                            else:
                                await notify_parent_attendance(int(uid), st["name"], group_name(st), kind == "in", val)
                        except Exception:
                            logging.exception("Xabar yuborilmadi")
            seen = now
        except Exception:
            logging.exception("Saytdan o'qib bo'lmadi")
        await asyncio.sleep(60)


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
    watcher = asyncio.create_task(watch())
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
