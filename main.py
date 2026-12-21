import asyncio
import hashlib
import logging
import os
import sqlite3
from datetime import datetime

import aiosqlite
from dotenv import load_dotenv
from aiogram import Bot, Dispatcher, F, types
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    BotCommand,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

# --- 1. SOZLAMALAR ---
load_dotenv()

API_TOKEN = os.getenv("API_TOKEN", "").strip()
if not API_TOKEN:
    raise RuntimeError("API_TOKEN environment variable o'rnatilmagan! Render/env'ga kiriting.")

ADMIN_ID = int(os.getenv("ADMIN_ID", "8761111637"))
BOT_USERNAME = os.getenv("BOT_USERNAME", "maktab_darslik_pdf_bot").lstrip("@")
DB_PATH = os.getenv("DB_PATH", "bot_data.db")

SUB_PHOTO_ID = os.getenv("SUB_PHOTO_ID", "").strip()
WELCOME_PHOTO_ID = os.getenv("WELCOME_PHOTO_ID", "").strip()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("darslik_bot")

bot = Bot(
    token=API_TOKEN,
    default=DefaultBotProperties(parse_mode=ParseMode.HTML),
)
dp = Dispatcher(storage=MemoryStorage())

# --- 2. KODGA OLDINDAN KIRITILADIGAN FILE_ID LUG'ATI ---
# PDF fayllarning o'zi emas, faqat Telegram file_id'lari saqlanadi.
PRELOADED_BOOK_FILE_IDS: dict[tuple[str, str], str] = {
    # ("1-sinf", "Alifbe"): "FILE_ID_BU_YERGA",
}

EXACT_CLASS_BOOKS: dict[str, list[str]] = {
    "1-sinf": ["Alifbe", "Matematika", "Ona tili", "O'qish kitobi", "Tasviriy san'at", "Musiqa", "Texnologiya", "Jismoniy tarbiya", "Tarbiya"],
    "2-sinf": ["Ona tili", "Matematika", "O'qish kitobi", "Rus tili", "Ingliz tili", "Tasviriy san'at", "Musiqa", "Texnologiya", "Jismoniy tarbiya", "Tarbiya"],
    "3-sinf": ["Ona tili", "Matematika", "O'qish kitobi", "Tabiatshunoslik", "Rus tili", "Ingliz tili", "Tasviriy san'at", "Musiqa", "Texnologiya", "Jismoniy tarbiya", "Tarbiya"],
    "4-sinf": ["Ona tili", "Matematika", "O'qish kitobi", "Tabiatshunoslik", "Tarixdan hikoyalar", "Rus tili", "Ingliz tili", "Tasviriy san'at", "Musiqa", "Texnologiya", "Jismoniy tarbiya", "Tarbiya"],
    "5-sinf": ["Ona tili", "Adabiyot 1-qism", "Adabiyot 2-qism", "Matematika", "Tarix", "Botanika", "Informatika", "Ingliz tili", "Rus tili", "Geografiya", "Tasviriy san'at", "Musiqa", "Texnologiya", "Jismoniy tarbiya", "Tarbiya"],
    "6-sinf": ["Adabiyot 1-qism", "Adabiyot 2-qism", "Matematika", "Qadimgi dunyo tarixi", "Botanika", "Fizika", "Geografiya", "Informatika", "Ingliz tili", "Ona tili", "Rus tili", "Tasviriy san'at", "Texnologiya", "Musiqa", "Jismoniy tarbiya", "Vatan tuyg'usi"],
    "7-sinf": ["Ona tili", "Adabiyot", "Algebra", "Geometriya", "Fizika", "Kimyo", "Biologiya (Zoologiya)", "O'zbekiston tarixi", "Jahon tarixi", "Geografiya", "Informatika", "Ingliz tili", "Rus tili", "Texnologiya", "Jismoniy tarbiya"],
    "8-sinf": ["Ona tili", "Adabiyot", "Algebra", "Geometriya", "Fizika", "Kimyo", "Biologiya (Inson)", "O'zbekiston tarixi", "Jahon tarixi", "Geografiya", "Informatika", "Ingliz tili", "Huquq asoslari", "Texnologiya"],
    "9-sinf": ["Ona tili", "Adabiyot", "Algebra", "Geometriya", "Fizika", "Kimyo", "Biologiya", "O'zbekiston tarixi", "Jahon tarixi", "Geografiya", "Informatika", "Ingliz tili", "Iqtisodiy bilim asoslari", "Huquq asoslari", "Boshlang'ich harbiy ta'lim"],
    "10-sinf": ["Ona tili", "Adabiyot", "Algebra", "Geometriya", "Fizika", "Kimyo", "Biologiya", "O'zbekiston tarixi", "Jahon tarixi", "Geografiya", "Informatika", "Ingliz tili", "Jamiyat tarixi va nazariyasi", "Chaqiruvga qadar boshlang'ich tayyorgarlik"],
    "11-sinf": ["Ona tili", "Adabiyot", "Algebra", "Geometriya", "Fizika", "Kimyo", "Biologiya", "O'zbekiston tarixi", "Jahon tarixi", "Informatika", "Ingliz tili", "Iqtisodiyot", "Dinshunoslik", "Hayotiy faoliyat xavfsizligi"],
}

# --- 3. HOLATLAR (STATES) ---
class SearchState(StatesGroup):
    waiting_for_query = State()

class AdminState(StatesGroup):
    waiting_for_channel = State()
    waiting_for_broadcast = State()
    waiting_for_book_file = State()

# --- 4. BAZA QATLAMI (AIOSQLITE) ---
async def init_db() -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("PRAGMA journal_mode=WAL;")
        await db.execute("""
            CREATE TABLE IF NOT EXISTS books (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT DEFAULT '',
                genre TEXT,
                title TEXT,
                file_id TEXT DEFAULT '',
                audio_file_id TEXT DEFAULT '',
                downloads INTEGER DEFAULT 0
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS channels (
                channel_username TEXT PRIMARY KEY,
                channel_title TEXT DEFAULT 'Kanal'
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                full_name TEXT DEFAULT '',
                phone_number TEXT DEFAULT '',
                last_class TEXT DEFAULT '',
                referrer_id INTEGER DEFAULT 0,
                created_at TEXT DEFAULT ''
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                book_title TEXT,
                downloaded_at TEXT
            )
        """)

        for col_sql in [
            "ALTER TABLE users ADD COLUMN full_name TEXT DEFAULT ''",
            "ALTER TABLE users ADD COLUMN referrer_id INTEGER DEFAULT 0",
            "ALTER TABLE users ADD COLUMN created_at TEXT DEFAULT ''",
        ]:
            try:
                await db.execute(col_sql)
            except sqlite3.OperationalError:
                pass

        for sinf, fanlar in EXACT_CLASS_BOOKS.items():
            for fan in fanlar:
                preloaded_fid = PRELOADED_BOOK_FILE_IDS.get((sinf, fan), "")
                async with db.execute(
                    "SELECT id, file_id FROM books WHERE LOWER(genre) = LOWER(?) AND LOWER(title) = LOWER(?)",
                    (sinf, fan),
                ) as cur:
                    existing = await cur.fetchone()
                if not existing:
                    await db.execute(
                        "INSERT INTO books (genre, title, file_id) VALUES (?, ?, ?)",
                        (sinf, fan, preloaded_fid),
                    )
                elif preloaded_fid and not existing[1]:
                    await db.execute(
                        "UPDATE books SET file_id = ? WHERE id = ?",
                        (preloaded_fid, existing[0]),
                    )
        await db.commit()

def channel_key(username: str) -> str:
    return hashlib.sha1(username.encode("utf-8")).hexdigest()[:12]

async def get_channel_by_key(key: str) -> str | None:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT channel_username FROM channels") as cur:
            for (ch,) in await cur.fetchall():
                if channel_key(ch) == key:
                    return ch
    return None

async def get_last_class(user_id: int) -> str:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT last_class FROM users WHERE user_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
            return row[0] if row and row[0] else ""

# --- 5. MAJBURIY OBUNA ---
async def get_channels() -> list[str]:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT channel_username FROM channels") as cur:
            return [r[0] for r in await cur.fetchall()]

async def check_subscription(user_id: int) -> bool:
    channels = await get_channels()
    if not channels:
        return True
    for ch_username in channels:
        try:
            member = await bot.get_chat_member(chat_id=ch_username, user_id=user_id)
            if member.status in ("left", "kicked"):
                return False
        except Exception as exc:
            logger.warning("Obuna tekshiruvida xato (%s): %s", ch_username, exc)
            return False
    return True

async def get_subscription_keyboard() -> InlineKeyboardMarkup:
    channels = await get_channels()
    rows = [
        [InlineKeyboardButton(text=f"📢 {ch} kanaliga obuna bo'ling", url=f"https://t.me/{ch.lstrip('@')}")]
        for ch in channels
    ]
    rows.append([InlineKeyboardButton(text="✅ Obunani tekshirish", callback_data="check_sub")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

# --- 6. KLAVIATURALAR ---
def get_main_keyboard(user_id: int, last_class: str = "") -> ReplyKeyboardMarkup:
    label = f"{last_class}-sinf" if last_class else "1-sinf"
    buttons = [
        [KeyboardButton(text=f"📚 {label} darsliklarim")],
        [KeyboardButton(text="📚 Darsliklar"), KeyboardButton(text="🔍 Qidirish")],
        [KeyboardButton(text="🔥 Eng ko'p yuklangan")],
        [KeyboardButton(text="👤 Profil"), KeyboardButton(text="👥 Do'st taklif")],
    ]
    if user_id == ADMIN_ID:
        buttons.append([KeyboardButton(text="⚙️ Admin Panel")])
    return ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)

def get_classes_keyboard(prefix: str = "class") -> InlineKeyboardMarkup:
    kb = [
        [
            InlineKeyboardButton(text=f"{i}-sinf", callback_data=f"{prefix}_{i}")
            for i in range(start, min(start + 3, 12))
        ]
        for start in (1, 4, 7, 10)
    ]
    kb.append([InlineKeyboardButton(text="🔙 Bosh menyu", callback_data="back_to_main")])
    return InlineKeyboardMarkup(inline_keyboard=kb)

def get_admin_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="➕ Kitob Qo'shish"), KeyboardButton(text="📢 Reklama Yuborish")],
            [KeyboardButton(text="📢 Kanallarni Boshqarish"), KeyboardButton(text="📊 Statistika")],
            [KeyboardButton(text="🔙 Bosh menyu")],
        ],
        resize_keyboard=True,
    )

async def set_bot_commands() -> None:
    commands = [
        BotCommand(command="start", description="Botni boshlash"),
        BotCommand(command="help", description="Yordam"),
        BotCommand(command="search", description="Darslik qidirish"),
        BotCommand(command="history", description="Yuklab olish tarixi"),
        BotCommand(command="profile", description="Mening profilim"),
        BotCommand(command="top", description="Reyting — eng faol foydalanuvchilar"),
        BotCommand(command="referral", description="Do'st taklif qilish"),
    ]
    try:
        await bot.set_my_commands(commands)
    except Exception as exc:
        logger.error("Buyruqlarni o'rnatishda xato: %s", exc)

# --- 7. FOYDALANUVCHI BUYRUQLARI ---
@dp.message(Command("help"))
async def help_command(message: types.Message) -> None:
    await message.answer(
        "ℹ️ <b>Qanday foydalanish kerak?</b>\n\n"
        "1️⃣ /start — botni boshlash\n"
        "2️⃣ 📚 <b>Darsliklar</b> → sinf → fan → PDF yuklab olish\n\n"
        "🔍 /search — darslik qidirish\n"
        "🗣 /history — yuklab olish tarixi\n"
        "👤 /profile — profilingiz\n"
        "🏆 /top — eng faol o'quvchilar\n"
        "👥 /referral — do'st taklif qilish"
    )

@dp.message(Command("top"))
async def top_command(message: types.Message) -> None:
    if not await check_subscription(message.from_user.id):
        await message.answer("⚠️ Avval kanallarga obuna bo'ling:", reply_markup=await get_subscription_keyboard())
        return

    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("""
            SELECT u.full_name, COUNT(h.id) AS dl_count,
            (SELECT COUNT(*) FROM users ref WHERE ref.referrer_id = u.user_id) AS ref_count
            FROM users u
            LEFT JOIN history h ON u.user_id = h.user_id
            GROUP BY u.user_id
            ORDER BY dl_count DESC
            LIMIT 10
        """) as cur:
            top_dl = await cur.fetchall()

        async with db.execute("""
            SELECT u.full_name,
            (SELECT COUNT(*) FROM history h WHERE h.user_id = u.user_id) AS dl_count,
            COUNT(ref.user_id) AS ref_count
            FROM users u
            JOIN users ref ON ref.referrer_id = u.user_id
            GROUP BY u.user_id
            ORDER BY ref_count DESC
            LIMIT 5
        """) as cur:
            top_ref = await cur.fetchall()

    medals = ["🥇", "🥈", "🥉", "4.", "5.", "6.", "7.", "8.", "9.", "10."]
    dl_text = "".join(f"{medals[i]} {r[0] or 'Foydalanuvchi'} — 📥 {r[1]} | 👥 {r[2]}\n" for i, r in enumerate(top_dl)) or "<i>Hozircha yuklab olganlar yo'q.</i>\n"
    ref_text = "".join(f"{medals[i]} {r[0] or 'Foydalanuvchi'} — 📥 {r[1]} | 👥 {r[2]}\n" for i, r in enumerate(top_ref)) or "<i>Hozircha do'st taklif qilganlar yo'q.</i>\n"

    await message.answer(f"🏆 <b>Eng faol o'quvchilar</b>\n\n{dl_text}\n🏆 <b>Eng ko'p do'st taklif qilganlar</b>\n\n{ref_text}")

@dp.message(Command("search"))
@dp.message(F.text == "🔍 Qidirish")
async def search_command(message: types.Message, state: FSMContext) -> None:
    if not await check_subscription(message.from_user.id):
        await message.answer("⚠️ Avval kanallarga obuna bo'ling:", reply_markup=await get_subscription_keyboard())
        return
    await state.set_state(SearchState.waiting_for_query)
    await message.answer(
        "🔍 <b>Darslik qidirish</b>\n\n"
        "Fan nomini yoki sinfni yozing (masalan: <i>8 sinf tarix</i>, <i>algebra</i>):"
    )

@dp.message(Command("history"))
async def history_command(message: types.Message) -> None:
    if not await check_subscription(message.from_user.id):
        await message.answer("⚠️ Avval kanallarga obuna bo'ling:", reply_markup=await get_subscription_keyboard())
        return
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT book_title, downloaded_at FROM history WHERE user_id = ? ORDER BY id DESC LIMIT 5",
            (message.from_user.id,),
        ) as cur:
            rows = await cur.fetchall()
    history_list = "\n\n".join(f"📖 {r[0]}\n⏰ {r[1]}" for r in rows) if rows else "<i>Hozircha darslik yuklab olmadingiz.</i>"
    await message.answer(f"🗣 <b>Yuklab olish tarixi</b>\n\n{history_list}\n\n📚 Barcha darsliklar bepul!")

@dp.message(Command("profile"))
@dp.message(F.text == "👤 Profil")
async def profile_command(message: types.Message) -> None:
    if not await check_subscription(message.from_user.id):
        await message.answer("⚠️ Avval kanallarga obuna bo'ling:", reply_markup=await get_subscription_keyboard())
        return
    uid = message.from_user.id
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT COUNT(*) FROM history WHERE user_id = ?", (uid,)) as cur:
            dl_count = (await cur.fetchone())[0]
        async with db.execute("SELECT COUNT(*) FROM users WHERE referrer_id = ?", (uid,)) as cur:
            ref_count = (await cur.fetchone())[0]
        async with db.execute("SELECT created_at FROM users WHERE user_id = ?", (uid,)) as cur:
            row = await cur.fetchone()
    reg_date = row[0] if row and row[0] else datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    ref_link = f"https://t.me/{BOT_USERNAME}?start=ref_{uid}"
    share_url = f"https://t.me/share/url?url={ref_link}&text=Maktab%20darsliklarini%20bepul%20yuklab%20oling!"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="👥 Do'stlarga ulashish ↗️", url=share_url)],
        [InlineKeyboardButton(text="📋 Havolani nusxalash", callback_data=f"copy_ref_{uid}")],
    ])
    await message.answer(
        f"👤 <b>Mening profilim</b>\n\n"
        f"👋 Ism: <b>{message.from_user.full_name}</b>\n"
        f"📥 Yuklab olingan: <b>{dl_count} ta</b>\n"
        f"👥 Taklif qilgan: <b>{ref_count} ta</b>\n"
        f"📅 Ro'yxatdan o'tgan: <b>{reg_date}</b>",
        reply_markup=kb,
    )

@dp.message(Command("referral"))
@dp.message(F.text == "👥 Do'st taklif")
async def referral_command(message: types.Message) -> None:
    if not await check_subscription(message.from_user.id):
        await message.answer("⚠️ Avval kanallarga obuna bo'ling:", reply_markup=await get_subscription_keyboard())
        return
    uid = message.from_user.id
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT COUNT(*) FROM history WHERE user_id = ?", (uid,)) as cur:
            dl_count = (await cur.fetchone())[0]
        async with db.execute("SELECT COUNT(*) FROM users WHERE referrer_id = ?", (uid,)) as cur:
            ref_count = (await cur.fetchone())[0]
    ref_link = f"https://t.me/{BOT_USERNAME}?start=ref_{uid}"
    share_url = f"https://t.me/share/url?url={ref_link}&text=Maktab%20darsliklarini%20bepul%20yuklab%20oling!"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="👥 Do'stlarga ulashish ↗️", url=share_url)],
        [InlineKeyboardButton(text="📋 Havolani nusxalash", callback_data=f"copy_ref_{uid}")],
    ])
    await message.answer(
        f"👥 <b>Do'stlarni taklif qiling!</b>\n\n"
        f"🔗 <code>{ref_link}</code>\n\n"
        f"📥 Yuklab olingan: <b>{dl_count} ta</b>\n"
        f"👥 Taklif qilgan: <b>{ref_count} ta</b>",
        reply_markup=kb,
    )

# --- 8. ADMIN PANEL ---
@dp.message(F.text == "➕ Kitob Qo'shish")
async def add_book_start(message: types.Message) -> None:
    if message.from_user.id != ADMIN_ID:
        return
    await message.answer("➕ <b>Kitob qo'shish</b>\n\nSinfni tanlang:", reply_markup=get_classes_keyboard("addclass"))

@dp.callback_query(F.data.startswith("addclass_"))
async def admin_select_class(callback: types.CallbackQuery, state: FSMContext) -> None:
    if callback.from_user.id != ADMIN_ID:
        return
    book_class = f"{callback.data.split('_')[1]}-sinf"
    await state.update_data(book_class=book_class)

    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT id, title, file_id FROM books WHERE genre = ? ORDER BY id ASC", (book_class,)) as cur:
            books = await cur.fetchall()

    inline_kb, row = [], []
    for b_id, title, fid in books:
        row.append(InlineKeyboardButton(text=f"{'✅' if fid else '📖'} {title}", callback_data=f"addbook_{b_id}"))
        if len(row) == 2:
            inline_kb.append(row)
            row = []
    if row:
        inline_kb.append(row)
    inline_kb.append([InlineKeyboardButton(text="🔙 Sinflar", callback_data="admin_back_classes")])

    await callback.message.edit_text(
        f"🏫 Sinf: <b>{book_class}</b>\n\n✅ — PDF bor | 📖 — bo'sh. Fanni tanlang:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=inline_kb),
    )
    await callback.answer()

@dp.callback_query(F.data == "admin_back_classes")
async def admin_back_classes(callback: types.CallbackQuery) -> None:
    if callback.from_user.id != ADMIN_ID:
        return
    await callback.message.edit_text("➕ <b>Kitob qo'shish</b>\n\nSinfni tanlang:", reply_markup=get_classes_keyboard("addclass"))
    await callback.answer()

@dp.callback_query(F.data.startswith("addbook_"))
async def admin_select_book(callback: types.CallbackQuery, state: FSMContext) -> None:
    if callback.from_user.id != ADMIN_ID:
        return
    book_id = int(callback.data.split("_")[1])
    await state.update_data(book_id=book_id)
    await state.set_state(AdminState.waiting_for_book_file)

    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT genre, title FROM books WHERE id = ?", (book_id,)) as cur:
            row = await cur.fetchone()
    if row:
        await callback.message.answer(f"✅ Tanlandi: <b>{row[0]} | {row[1]}</b>\n\n📄 PDF faylni yuboring:")
    await callback.answer()

@dp.message(AdminState.waiting_for_book_file, F.document)
async def process_book_file(message: types.Message, state: FSMContext) -> None:
    if message.from_user.id != ADMIN_ID:
        return
    data = await state.get_data()
    book_id = data.get("book_id")
    file_id = message.document.file_id

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE books SET file_id = ? WHERE id = ?", (file_id, book_id))
        async with db.execute("SELECT genre, title FROM books WHERE id = ?", (book_id,)) as cur:
            row = await cur.fetchone()
        await db.commit()

    genre, title = row if row else ("", "")
    await state.clear()
    await message.answer(
        f"✅ <b>Saqlandi!</b>\n\n🏫 <b>{genre}</b> | 📖 <b>{title}</b>\n"
        f"🔑 <code>{file_id}</code>\n\n"
        f"<code>(\"{genre}\", \"{title}\"): \"{file_id}\",</code>",
        reply_markup=get_admin_keyboard(),
    )

@dp.message(F.text == "📢 Reklama Yuborish")
async def start_broadcast(message: types.Message, state: FSMContext) -> None:
    if message.from_user.id != ADMIN_ID:
        return
    await state.set_state(AdminState.waiting_for_broadcast)
    await message.answer("📢 Reklama xabarini/faylini yuboring:")

@dp.message(AdminState.waiting_for_broadcast)
async def process_broadcast(message: types.Message, state: FSMContext) -> None:
    if message.from_user.id != ADMIN_ID:
        return
    await state.clear()
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT user_id FROM users") as cur:
            users = [r[0] for r in await cur.fetchall()]
    success = failed = 0
    status_msg = await message.answer("⏳ Reklama yuborilmoqda...")
    for uid in users:
        try:
            await message.copy_to(chat_id=uid)
            success += 1
            await asyncio.sleep(0.05)
        except Exception:
            failed += 1
    await status_msg.edit_text(f"✅ <b>Reklama tarqatildi!</b>\n\n👥 Yetkazildi: <b>{success}</b>\n❌ Xato/Blok: <b>{failed}</b>")

@dp.message(F.text == "📢 Kanallarni Boshqarish")
async def manage_channels(message: types.Message) -> None:
    if message.from_user.id != ADMIN_ID:
        return
    channels = await get_channels()
    ch_list = "\n".join(f"• {c}" for c in channels) if channels else "<i>Hozircha kanallar yo'q.</i>"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Kanal qo'shish", callback_data="add_channel_btn")],
        [InlineKeyboardButton(text="❌ Kanalni o'chirish", callback_data="del_channel_btn")],
    ])
    await message.answer(f"📢 <b>Majburiy obuna kanallari:</b>\n\n{ch_list}", reply_markup=kb)

@dp.callback_query(F.data == "add_channel_btn")
async def add_channel_callback(callback: types.CallbackQuery, state: FSMContext) -> None:
    if callback.from_user.id != ADMIN_ID:
        return
    await state.set_state(AdminState.waiting_for_channel)
    await callback.message.answer("📢 Kanal username'ini yuboring (masalan: @maktab_darsliklari):")
    await callback.answer()

@dp.callback_query(F.data == "del_channel_btn")
async def del_channel_callback(callback: types.CallbackQuery) -> None:
    if callback.from_user.id != ADMIN_ID:
        return
    channels = await get_channels()
    if not channels:
        await callback.answer("Kanallar yo'q!", show_alert=True)
        return
    kb = [[InlineKeyboardButton(text=f"🗑 {c}", callback_data=f"rmch_{channel_key(c)}")] for c in channels]
    kb.append([InlineKeyboardButton(text="🔙 Orqaga", callback_data="back_admin")])
    await callback.message.edit_text("O'chirish uchun kanalni tanlang:", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))
    await callback.answer()

@dp.callback_query(F.data.startswith("rmch_"))
async def remove_channel_action(callback: types.CallbackQuery) -> None:
    if callback.from_user.id != ADMIN_ID:
        return
    ch = await get_channel_by_key(callback.data.replace("rmch_", "", 1))
    if not ch:
        await callback.answer("Kanal topilmadi.", show_alert=True)
        return
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM channels WHERE channel_username = ?", (ch,))
        await db.commit()
    await callback.answer(f"✅ {ch} o'chirildi!", show_alert=True)
    await callback.message.edit_text(f"✅ Kanal o'chirildi: <b>{ch}</b>")

@dp.message(AdminState.waiting_for_channel)
async def process_add_channel(message: types.Message, state: FSMContext) -> None:
    if message.from_user.id != ADMIN_ID:
        return
    channel = message.text.strip()
    if not channel.startswith("@"):
        channel = "@" + channel
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("INSERT OR REPLACE INTO channels (channel_username) VALUES (?)", (channel,))
        await db.commit()
    await state.clear()
    await message.answer(
        f"✅ Saqlandi: <b>{channel}</b>\n<i>Eslatma: Bot kanalda ADMIN bo'lishi shart!</i>",
        reply_markup=get_admin_keyboard(),
    )

@dp.message(F.text == "📊 Statistika")
async def show_stats(message: types.Message) -> None:
    if message.from_user.id != ADMIN_ID:
        return
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT COUNT(*) FROM users") as cur:
            users_cnt = (await cur.fetchone())[0]
        async with db.execute("SELECT COUNT(*) FROM books") as cur:
            books_cnt = (await cur.fetchone())[0]
        async with db.execute("SELECT COUNT(*) FROM books WHERE file_id != ''") as cur:
            loaded_cnt = (await cur.fetchone())[0]
    await message.answer(
        f"📊 <b>Statistika</b>\n\n👥 Foydalanuvchilar: <b>{users_cnt}</b>\n"
        f"📚 Jami kitoblar: <b>{books_cnt}</b>\n📄 PDF yuklangan: <b>{loaded_cnt}</b>"
    )

# --- 9. INLINE CALLBACKLAR ---
@dp.callback_query(F.data == "check_sub")
async def check_subscription_callback(callback: types.CallbackQuery) -> None:
    uid = callback.from_user.id
    if await check_subscription(uid):
        last_class = await get_last_class(uid)
        await callback.message.delete()
        await callback.message.answer(
            "✅ <b>Obuna tasdiqlandi!</b>\n\nSinfni tanlang — darslik darhol yuboriladi ⚡️",
            reply_markup=get_main_keyboard(uid, last_class),
        )
    else:
        await callback.answer("❌ Siz hali barcha kanallarga obuna bo'lmadingiz!", show_alert=True)

@dp.callback_query(F.data.startswith("class_"))
async def show_class_books(callback: types.CallbackQuery) -> None:
    uid = callback.from_user.id
    if not await check_subscription(uid):
        await callback.answer("⚠️ Avval kanallarga obuna bo'ling!", show_alert=True)
        return

    class_num = callback.data.split("_")[1]
    book_class = f"{class_num}-sinf"

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET last_class = ? WHERE user_id = ?", (class_num, uid))
        await db.commit()
        async with db.execute("SELECT id, title, file_id FROM books WHERE genre = ? ORDER BY id ASC", (book_class,)) as cur:
            books = await cur.fetchall()

    inline_kb, row = [], []
    for book_id, title, file_id in books:
        row.append(InlineKeyboardButton(text=f"{'📄' if file_id else '⏳'} {title}", callback_data=f"getbook_{book_id}"))
        if len(row) == 2:
            inline_kb.append(row)
            row = []
    if row:
        inline_kb.append(row)
    inline_kb.append([
        InlineKeyboardButton(text="🔙 Sinflar", callback_data="back_to_classes"),
        InlineKeyboardButton(text="🏠 Bosh menyu", callback_data="back_to_main"),
    ])

    await callback.message.edit_text(
        f"📚 <b>{book_class} darsliklari:</b>\n\n📄 — PDF mavjud | ⏳ — tez kunda qo'shiladi",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=inline_kb),
    )
    await callback.answer()

@dp.callback_query(F.data.startswith("getbook_"))
async def send_book_file(callback: types.CallbackQuery) -> None:
    uid = callback.from_user.id
    if not await check_subscription(uid):
        await callback.answer("⚠️ Avval kanallarga obuna bo'ling!", show_alert=True)
        return

    book_id = int(callback.data.split("_")[1])
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT genre, title, file_id, downloads FROM books WHERE id = ?", (book_id,)) as cur:
            row = await cur.fetchone()
        if not row:
            await callback.answer("Kitob topilmadi.", show_alert=True)
            return
        genre, title, file_id, downloads = row
        if not file_id:
            await callback.answer("⏳ Bu darslik PDF'i hali yuklanmagan.", show_alert=True)
            return

        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        await db.execute("UPDATE books SET downloads = downloads + 1 WHERE id = ?", (book_id,))
        await db.execute("INSERT INTO history (user_id, book_title, downloaded_at) VALUES (?, ?, ?)", (uid, f"{genre} | {title}", now_str))
        await db.commit()

    await callback.message.answer_document(
        document=file_id,
        caption=f"📖 <b>{genre} — {title}</b>\n📥 Yuklanmalar: {downloads + 1}",
    )
    await callback.answer()

@dp.callback_query(F.data.startswith("copy_ref_"))
async def copy_referral_link(callback: types.CallbackQuery) -> None:
    owner_id = callback.data.split("_")[2]
    ref_link = f"https://t.me/{BOT_USERNAME}?start=ref_{owner_id}"
    await callback.answer("Havola tayyorlandi.", show_alert=False)
    await callback.message.answer(f"🔗 Taklif havolangiz:\n<code>{ref_link}</code>")

@dp.callback_query(F.data == "back_to_classes")
async def back_to_classes(callback: types.CallbackQuery) -> None:
    await callback.message.edit_text("📚 <b>Qaysi sinfdasiz?</b>\n\nSinfni tanlang 👇", reply_markup=get_classes_keyboard("class"))
    await callback.answer()

@dp.callback_query(F.data == "back_to_main")
async def back_to_main(callback: types.CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    uid = callback.from_user.id
    last_class = await get_last_class(uid)
    await callback.message.delete()
    await callback.message.answer("<b>🏠 Bosh menyu</b>", reply_markup=get_main_keyboard(uid, last_class))
    await callback.answer()

@dp.callback_query(F.data == "back_admin")
async def back_admin(callback: types.CallbackQuery) -> None:
    if callback.from_user.id != ADMIN_ID:
        return
    await callback.message.edit_text("<b>⚙️ ADMIN BOSHQARUV PANELI</b>")
    await callback.answer()

# --- 10. ASOSIY XABARLAR ---
@dp.message()
async def echo_all(message: types.Message, state: FSMContext) -> None:
    uid = message.from_user.id

    if message.text and message.text.startswith("/start"):
        ref_id = 0
        if "ref_" in message.text:
            try:
                candidate = int(message.text.split("ref_")[1].split()[0])
                if candidate != uid:
                    ref_id = candidate
            except Exception:
                ref_id = 0

        reg_date = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "INSERT OR IGNORE INTO users (user_id, full_name, referrer_id, created_at) VALUES (?, ?, ?, ?)",
                (uid, message.from_user.full_name, ref_id, reg_date),
            )
            await db.commit()

        if not await check_subscription(uid):
            sub_text = (
                "🔒 <b>BOTDAN FOYDALANISH — OBUNANGIZ KERAK</b>\n\n"
                "1️⃣ Kanallarga obuna bo'ling\n"
                "2️⃣ So'ng ✅ Obunani tekshirish ni bosing\n"
                "3️⃣ Darslik avtomatik keladi ⚡️"
            )
            if SUB_PHOTO_ID:
                try:
                    await message.answer_photo(photo=SUB_PHOTO_ID, caption=sub_text, reply_markup=await get_subscription_keyboard())
                    return
                except Exception:
                    pass
            await message.answer(sub_text, reply_markup=await get_subscription_keyboard())
            return

        last_class = await get_last_class(uid)
        welcome_text = (
            "👋 <b>Xush kelibsiz!</b>\n━━━━━━━━━━━━━━━━━━━━━━\n\n"
            "📚 <b>1–11 sinf barcha darsliklari — bepul, tez va telefoningizda!</b>\n\n"
            "🔍 Fan nomini yozsangiz ham bo'ladi: <i>8 sinf tarix</i>\n"
            "👇 Boshlash uchun 📚 <b>Darsliklar</b> tugmasini bosing\n\n"
            f"🔗 <a href='https://t.me/{BOT_USERNAME}'>@{BOT_USERNAME}</a>"
        )
        if WELCOME_PHOTO_ID:
            try:
                await message.answer_photo(photo=WELCOME_PHOTO_ID, caption=welcome_text, reply_markup=get_main_keyboard(uid, last_class))
                return
            except Exception:
                pass
        await message.answer(welcome_text, reply_markup=get_main_keyboard(uid, last_class))

    elif message.text == "📚 Darsliklar" or (message.text and "darsliklarim" in message.text):
        if not await check_subscription(uid):
            await message.answer("⚠️ Avval kanallarga obuna bo'ling:", reply_markup=await get_subscription_keyboard())
            return
        await message.answer("📚 <b>Qaysi sinfdasiz?</b>\n\nSinfni tanlang 👇", reply_markup=get_classes_keyboard("class"))

    elif message.text == "🔥 Eng ko'p yuklangan":
        if not await check_subscription(uid):
            await message.answer("⚠️ Avval kanallarga obuna bo'ling:", reply_markup=await get_subscription_keyboard())
            return
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute("SELECT genre, title, downloads FROM books WHERE file_id != '' ORDER BY downloads DESC LIMIT 5") as cur:
                top_b = await cur.fetchall()
        t_text = "🔥 <b>Eng ko'p yuklangan darsliklar:</b>\n\n" + (
            "".join(f"{i}. 📖 <b>{b[0]} | {b[1]}</b> — {b[2]} marta\n" for i, b in enumerate(top_b, 1))
            or "<i>Hozircha yuklangan PDF'lar yo'q.</i>"
        )
        await message.answer(t_text)

    elif message.text == "⚙️ Admin Panel":
        if uid != ADMIN_ID:
            return
        await message.answer("<b>⚙️ ADMIN BOSHQARUV PANELI</b>", reply_markup=get_admin_keyboard())

    elif message.text == "🔙 Bosh menyu":
        await state.clear()
        last_class = await get_last_class(uid)
        await message.answer("<b>🏠 Bosh menyu</b>", reply_markup=get_main_keyboard(uid, last_class))

    elif await state.get_state() == SearchState.waiting_for_query.state:
        if not await check_subscription(uid):
            await message.answer("⚠️ Avval kanallarga obuna bo'ling:", reply_markup=await get_subscription_keyboard())
            return
        query = message.text.strip() if message.text else ""
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute(
                "SELECT id, title, genre FROM books WHERE (title LIKE ? OR genre LIKE ?) AND file_id != '' LIMIT 10",
                (f"%{query}%", f"%{query}%"),
            ) as cur:
                books = await cur.fetchall()
        await state.clear()
        if not books:
            await message.answer("🔍 Mos PDF darslik topilmadi.")
            return
        inline_kb = [[InlineKeyboardButton(text=f"📖 {g} | {t}", callback_data=f"getbook_{b_id}")] for b_id, t, g in books]
        await message.answer("🔍 <b>Topilgan darsliklar:</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=inline_kb))

# --- 11. ISHGA TUSHIRISH ---
async def main() -> None:
    await init_db()
    await set_bot_commands()
    logger.info("Bot ishga tushmoqda...")
    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        await bot.session.close()

if __name__ == "__main__":
    asyncio.run(main())
