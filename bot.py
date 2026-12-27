import asyncio, json, logging, os, re
from datetime import datetime, timedelta, timezone
from html import escape

from aiohttp import ClientSession, web
from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.filters import Command, CommandStart
from aiogram.types import (CallbackQuery, InlineKeyboardButton as Btn, InlineKeyboardMarkup,
                           KeyboardButton, Message, ReplyKeyboardMarkup, ReplyKeyboardRemove)


def env(name, default=""):
    return os.getenv(name, default).strip()


URL = env("SUPABASE_URL", "https://vmndeweglsuvtgouybft.supabase.co")
KEY = env("SUPABASE_KEY", "sb_publishable_EdtcFAO51MemIQ67ZLqGlA_pE4MHfMO")
dp = Dispatcher()
DB, LINKS, PHONES, SESSION = {}, {}, {}, {"token": None}
try:
    with open("links.json") as f:
        LINKS.update(json.load(f))
except (OSError, ValueError):
    pass


# ---------- sayt bilan aloqa ----------
async def rpc(name, args):
    async with ClientSession() as http:
        async with http.post(f"{URL}/rest/v1/rpc/{name}", json=args, headers={"apikey": KEY}) as r:
            data = await r.json(content_type=None) or {}
            if r.status >= 400 or data.get("error"):
                raise RuntimeError(f"{name}: {data.get('error') or data.get('message') or r.status}")
            return data


async def pull():
    try:
        if not SESSION["token"]:
            res = await rpc("fe_login", {"p_login": env("SITE_LOGIN"), "p_password": env("SITE_PASSWORD"),
                                         "p_role": "admin"})
            SESSION["token"] = res["token"]
        data = await rpc("fe_db", {"p_token": SESSION["token"]})
    except Exception:
        SESSION["token"] = None
        raise
    DB.clear()
    DB.update(data)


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
def digits(x):
    return re.sub(r"\D", "", x or "")[-9:]


def words(x):
    return sorted(re.sub(r"[`'‘’ʻʼ]", "", (x or "").lower()).split())


def save():
    with open("links.json", "w") as f:
        json.dump(LINKS, f)


@dp.message(CommandStart())
async def start(m: Message):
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
    PHONES[m.from_user.id] = digits(m.contact.phone_number)
    await m.answer("2️⃣ Endi farzandingizning <b>ism-familiyasini</b> yozing:",
                   reply_markup=ReplyKeyboardRemove())


@dp.message(F.text)
async def text(m: Message):
    phone = PHONES.get(m.from_user.id)
    if not phone:
        await m.answer("Boshlash uchun /start bosing.")
        return
    try:
        await pull()
    except Exception:
        logging.exception("pull")
        await m.answer("⚠️ Sayt bilan aloqa yo'q. Keyinroq urinib ko'ring.")
        return
    for sid, s in students().items():
        if phone in (digits(s.get("phone")), digits(s.get("parentPhone"))) and words(s.get("name")) == words(m.text):
            LINKS[str(m.from_user.id)] = sid
            save()
            del PHONES[m.from_user.id]
            await m.answer("🎉 Muvaffaqiyatli ulandingiz!\n\n" + screen("home", sid), reply_markup=keyboard())
            return
    await m.answer("❌ Ism va raqam saytdagiga mos kelmadi. Ismni qayta yozing.")


@dp.callback_query()
async def click(c: CallbackQuery):
    sid = LINKS.get(str(c.from_user.id))
    await c.answer()
    if c.data == "exit":
        LINKS.pop(str(c.from_user.id), None)
        save()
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
        await asyncio.sleep(60)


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
    watcher = asyncio.create_task(watch(bot))
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
