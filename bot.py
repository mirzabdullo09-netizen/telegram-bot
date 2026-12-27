import asyncio, logging, os, time
from datetime import datetime, timedelta, timezone
from html import escape

from aiohttp import ClientSession, web
from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import (CallbackQuery, InlineKeyboardButton as Btn, InlineKeyboardMarkup,
                           KeyboardButton, Message, ReplyKeyboardMarkup, ReplyKeyboardRemove)


def env(name, default=""):
    return os.getenv(name, default).strip()


URL = "https://xcgsysjpdjltdapjajil.supabase.co"
KEY = "sb_publishable_1gOl5Oxp1hRNVhIM56MPuw_pXizOlXC"  # ochiq (publishable) kalit
dp = Dispatcher()
DB, LINKS, PHONES, SESSION = {}, {}, {}, {"token": None}
BOT = {"name": ""}


# ---------- sayt bilan aloqa ----------
async def rpc(name, args):
    async with ClientSession() as http:
        async with http.post(f"{URL}/rest/v1/rpc/{name}", json=args, headers={"apikey": KEY}) as r:
            data = await r.json(content_type=None) or {}
            if r.status >= 400 or data.get("error"):
                raise RuntimeError(f"{name}: {data.get('error') or data.get('message') or r.status}")
            return data


async def login():
    # Parol xato bo'lsa, admin bloklanib qolmasligi uchun 10 daqiqa kutiladi
    if time.time() < SESSION.get("wait", 0):
        raise RuntimeError("SITE_LOGIN yoki SITE_PASSWORD xato. Render'da tekshiring.")
    try:
        res = await rpc("fe_login", {"p_login": env("SITE_LOGIN"), "p_password": env("SITE_PASSWORD"),
                                     "p_role": "teacher"})
    except RuntimeError:
        SESSION["wait"] = time.time() + 600
        raise
    if res["user"]["role"] != "admin":
        SESSION["wait"] = time.time() + 600
        raise RuntimeError("SITE_LOGIN admin logini bo'lishi kerak")
    SESSION["token"] = res["token"]


async def pull():
    try:
        if not SESSION["token"]:
            await login()
        data = await rpc("fe_db", {"p_token": SESSION["token"]})
        sync = await rpc("fe_bot_sync", {"p_token": SESSION["token"], "p_username": BOT["name"]})
    except Exception:
        SESSION["token"] = None
        raise
    DB.clear()
    DB.update(data)
    LINKS.clear()
    LINKS.update(sync["links"])


async def link(chat, **extra):
    await pull()
    res = await rpc("fe_bot_link", {"p_token": SESSION["token"], "p_chat": str(chat), **extra})
    await pull()
    return res.get("sid")


def students():
    return {s["id"]: s for s in DB.get("students", []) if s.get("active", True)}


def find(kind, key):
    return next((x["name"] for x in DB.get(kind, []) if x["id"] == key), "—")


def now():
    return datetime.now(timezone(timedelta(hours=5)))


def history(kind, sid):
    return DB.get(kind, {}).get(sid) or {}


def average(sid):
    month = now().strftime("%Y-%m")
    v = [g["score"] for d, g in history("grades", sid).items()
         if d.startswith(month) and isinstance(g.get("score"), (int, float))]
    return round(sum(v) / len(v), 1) if v else 0


def bar(value):
    n = max(0, min(10, round(value)))
    return "▰" * n + "▱" * (10 - n)


def league(a):
    if a >= 9: return "💎 Olmos liga"
    if a >= 7: return "🥇 Oltin liga"
    if a >= 5: return "🥈 Kumush liga"
    return "🚀 Start liga" if a else "🌱 Hali baho yo'q"


# ---------- ekranlar ----------
def keyboard():
    rows = [[("🏠 Bosh sahifa", "home"), ("🏆 Reyting", "rate")],
            [("⭐️ Baholar", "grade"), ("🗓 Davomat", "att")],
            [("📞 Aloqa", "call"), ("🔄 Chiqish", "exit")]]
    return InlineKeyboardMarkup(inline_keyboard=[[Btn(text=t, callback_data=d) for t, d in r] for r in rows])


def screen(page, sid):
    s = students()[sid]
    name, group, a = escape(s["name"]), escape(find("groups", s.get("groupId"))), average(sid)
    if page == "rate":
        top = sorted((i for i, x in students().items() if x.get("groupId") == s.get("groupId")),
                     key=average, reverse=True)
        place = top.index(sid) + 1
        medals = ["🥇", "🥈", "🥉"]
        rows = [f"{medals[n] if n < 3 else f'  {n + 1}.'} {f'<b>{name}</b> 👈' if i == sid else 'O‘quvchi'} · {average(i)}"
                for n, i in enumerate(top[:10])]
        return f"🏆 <b>REYTING</b> · {group}\n\n" + "\n".join(rows) + \
               f"\n\n📍 Sizning o'rin: <b>{place} / {len(top)}</b>"
    if page == "grade":
        last = sorted(history("grades", sid).items(), reverse=True)[:5]
        rows = [f"📅 {d} — <b>{g['score'] if g.get('score') is not None else '—'}</b>\n"
                f"<blockquote>{escape(g.get('note') or 'Izoh yozilmagan')}</blockquote>" for d, g in last]
        return "⭐️ <b>OXIRGI BAHOLAR</b>\n\n" + ("\n".join(rows) or "Hali baho qo'yilmagan.")
    if page == "att":
        last = sorted(history("records", sid).items(), reverse=True)[:7]
        rows = [f"🔴 {d} — kelmadi" if r.get("absent") else
                f"🟢 {d} — {r.get('in') or '—'} → {r.get('out') or '…'}" for d, r in last]
        return "🗓 <b>DAVOMAT</b>\n\n" + ("\n".join(rows) or "Hali belgilanmagan.")
    if page == "call":
        return "📞 <b>ALOQA</b>\n\n" + escape(env("TEACHER_CONTACT", "O'quv markaziga murojaat qiling."))
    return (f"✨ <b>FLEX EDU</b> ✨\n\n👦 <b>{name}</b>\n📚 {group}\n\n"
            f"{league(a)}\n<code>{bar(a)}</code>  <b>{a or '—'}</b>\n<i>Shu oylik o'rtacha baho</i>")


# ---------- ro'yxatdan o'tish ----------
@dp.message(CommandStart())
async def start(m: Message, command: CommandObject):
    try:
        if command.args:  # saytdagi "Telegram botga ulanish" havolasi
            if not await link(m.from_user.id, p_code=command.args):
                await m.answer("⌛️ Havola eskirgan. Saytdan yangisini oling.")
        else:
            await pull()
    except Exception:
        logging.exception("start")
        await m.answer("⚠️ Sayt bilan aloqa yo'q. Keyinroq urinib ko'ring.")
        return
    sid = LINKS.get(str(m.from_user.id))
    if sid in students():
        await m.answer(screen("home", sid), reply_markup=keyboard())
        return
    kb = ReplyKeyboardMarkup(resize_keyboard=True, keyboard=[[
        KeyboardButton(text="📱 Raqamimni yuborish", request_contact=True)]])
    await m.answer("✨ <b>FLEX EDU</b> ga xush kelibsiz!\n\n1️⃣ Pastdagi tugma bilan raqamingizni yuboring.",
                   reply_markup=kb)


@dp.message(Command("holat"))
async def status(m: Message):
    try:
        await pull()
        await m.answer(f"✅ Sayt ulangan. O'quvchilar: {len(students())}")
    except Exception as e:
        logging.exception("holat")
        await m.answer(f"❌ Saytga ulanmadi:\n<code>{escape(str(e)[:300])}</code>")


@dp.message(F.contact)
async def contact(m: Message):
    if m.contact.user_id != m.from_user.id:
        await m.answer("Faqat o'z raqamingizni tugma orqali yuboring.")
        return
    PHONES[m.from_user.id] = m.contact.phone_number
    await m.answer("2️⃣ Endi farzandingizning <b>ism-familiyasini</b> yozing:",
                   reply_markup=ReplyKeyboardRemove())


@dp.message(F.text)
async def text(m: Message):
    phone = PHONES.get(m.from_user.id)
    if not phone:
        await m.answer("Boshlash uchun /start bosing.")
        return
    try:
        sid = await link(m.from_user.id, p_phone=phone, p_name=m.text)
    except Exception:
        logging.exception("link")
        await m.answer("⚠️ Sayt bilan aloqa yo'q. Keyinroq urinib ko'ring.")
        return
    if sid in students():
        del PHONES[m.from_user.id]
        await m.answer("🎉 Muvaffaqiyatli ulandingiz!\n\n" + screen("home", sid), reply_markup=keyboard())
        return
    await m.answer("❌ Ism va raqam saytdagiga mos kelmadi. Ismni saytdagidek qayta yozing.")


@dp.callback_query()
async def click(c: CallbackQuery):
    sid = LINKS.get(str(c.from_user.id))
    await c.answer()
    if c.data == "exit":
        try:
            await link(c.from_user.id, p_unlink=True)
        except Exception:
            logging.exception("exit")
            await c.message.answer("⚠️ Chiqib bo'lmadi. Keyinroq urinib ko'ring.")
            return
        await c.message.edit_text("👋 Chiqdingiz. Qayta kirish uchun /start")
    elif sid not in students():
        await c.message.answer("Ma'lumot yuklanmadi. /start bosing.")
    else:
        new = screen(c.data, sid)
        if new != c.message.html_text:
            try:
                await c.message.edit_text(new, reply_markup=keyboard())
            except Exception:
                logging.exception("edit")


# ---------- avtomatik xabarlar ----------
def events():
    out = {}
    day = now().strftime("%Y-%m-%d")
    for sid in students():
        r, g = history("records", sid).get(day, {}), history("grades", sid).get(day, {})
        if r.get("in"): out[f"{sid}|{day}|in"] = f"🟢 <b>Darsga keldi</b> · {r['in']}"
        if r.get("out"): out[f"{sid}|{day}|out"] = f"👋 <b>Darsdan ketdi</b> · {r['out']}"
        if r.get("absent"): out[f"{sid}|{day}|no"] = "🔴 <b>Bugun darsga kelmadi</b>"
        if g.get("score") is not None or g.get("note"):
            out[f"{sid}|{day}|grade"] = (f"⭐️ <b>Yangi baho: {g.get('score', '—')}</b>\n"
                                         f"<blockquote>{escape(g.get('note') or 'Izoh yozilmagan')}</blockquote>")
    # to'lov eslatmalari, markaz xabarlari va yangiliklar
    for sid in students():
        for n in DB.get("notifications", {}).get(sid) or []:
            if not n.get("read"):
                out[f"{sid}|note|{n.get('id')}"] = f"🔔 {escape(n.get('message') or '')}"
        for x in DB.get("messages", []):
            if x.get("studentId") == sid and x.get("from") == "staff":
                out[f"{sid}|msg|{x['id']}"] = f"💬 <b>Markazdan xabar</b>\n{escape(x.get('text') or '')}"
        for x in DB.get("news", []):
            if x.get("tg") and x.get("date") == day:
                out[f"{sid}|news|{x['id']}"] = (f"📰 <b>{escape(x.get('title') or '')}</b>\n"
                                                f"{escape(x.get('text') or '')}")
    return out


async def watch(bot):
    seen = None
    while True:
        try:
            await pull()
            fresh = events()
            for key, msg in fresh.items():
                if seen is None or seen.get(key) == msg:
                    continue
                sid = key.split("|")[0]
                for user, linked in list(LINKS.items()):
                    if linked == sid:
                        try:
                            await bot.send_message(int(user), f"👦 {escape(students()[sid]['name'])}\n{msg}")
                        except Exception:
                            logging.exception("send")
            seen = fresh
        except Exception:
            logging.exception("Saytdan o'qib bo'lmadi")
        await asyncio.sleep(30)


async def health(request):
    return web.Response(text="FLEX EDU bot ishlayapti")


async def main():
    logging.basicConfig(level=logging.INFO)
    app = web.Application()
    app.router.add_get("/", health)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", int(env("PORT", "10000"))).start()

    missing = [k for k in ("BOT_TOKEN", "SITE_LOGIN", "SITE_PASSWORD") if not env(k)]
    if missing:
        logging.error("Render -> Environment'ga qo'shing: %s", ", ".join(missing))
    if not env("BOT_TOKEN"):
        await asyncio.Event().wait()
    bot = Bot(env("BOT_TOKEN"), default=DefaultBotProperties(parse_mode="HTML"))
    await bot.delete_webhook()
    BOT["name"] = (await bot.get_me()).username
    watcher = asyncio.create_task(watch(bot))
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
