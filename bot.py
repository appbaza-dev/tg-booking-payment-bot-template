"""Telegram Booking & Payment Bot Template (aiogram 3 + SQLite).

Clean starter architecture for client booking flows, admin notifications,
and server-side payment preparation without hardcoded credentials.
"""

import asyncio
import logging
import os
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from dotenv import load_dotenv

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

DB_PATH = Path(__file__).with_name("bookings.db")

SERVICES = {
    "consult": ("Онлайн-консультация (30 мин)", 1500),
    "audit": ("Технический аудит и план", 3500),
    "setup": ("Настройка бота под ключ", 9900),
}


@dataclass(frozen=True)
class Settings:
    """Application settings loaded strictly from environment variables."""

    bot_token: str
    admin_chat_id: int | None
    yookassa_shop_id: str
    yookassa_secret_key: str

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv()
        token = os.getenv("BOT_TOKEN", "").strip()
        if not token:
            raise RuntimeError("BOT_TOKEN is not set. Copy .env.example to .env and fill it in.")

        raw_admin = os.getenv("ADMIN_CHAT_ID", "").strip()
        admin_id = int(raw_admin) if raw_admin.lstrip("-").isdigit() else None
        return cls(
            bot_token=token,
            admin_chat_id=admin_id,
            yookassa_shop_id=os.getenv("YOOKASSA_SHOP_ID", "").strip(),
            yookassa_secret_key=os.getenv("YOOKASSA_SECRET_KEY", "").strip(),
        )


class BookingForm(StatesGroup):
    """FSM states for the client booking flow."""

    choosing_service = State()
    entering_datetime = State()
    entering_contact = State()


def init_db() -> None:
    """Create the bookings table if it does not exist yet."""
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS bookings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                username TEXT,
                service_code TEXT NOT NULL,
                service_title TEXT NOT NULL,
                amount_rub INTEGER NOT NULL,
                preferred_time TEXT NOT NULL,
                contact TEXT NOT NULL,
                payment_status TEXT NOT NULL DEFAULT 'pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.commit()


def save_booking(
    user_id: int,
    username: str | None,
    service_code: str,
    preferred_time: str,
    contact: str,
) -> tuple[int, str, int]:
    """Persist a booking using server-side pricing from SERVICES."""
    if service_code not in SERVICES:
        raise ValueError(f"Unknown service code: {service_code}")
    title, amount_rub = SERVICES[service_code]
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute(
            """
            INSERT INTO bookings (user_id, username, service_code, service_title, amount_rub, preferred_time, contact)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (user_id, username or "", service_code, title, amount_rub, preferred_time, contact),
        )
        conn.commit()
        return int(cur.lastrowid), title, amount_rub


def build_payment_payload(booking_id: int, service_code: str) -> dict:
    """Prepare a server-side YooKassa payment payload (never trust client amounts)."""
    title, amount_rub = SERVICES[service_code]
    return {
        "amount": {"value": f"{amount_rub:.2f}", "currency": "RUB"},
        "capture": True,
        "description": f"Заказ #{booking_id}: {title}",
        "metadata": {"booking_id": str(booking_id), "service_code": service_code},
    }


def services_keyboard() -> InlineKeyboardMarkup:
    """Build inline buttons for available services."""
    buttons = [
        [InlineKeyboardButton(text=f"{title} — {price} ₽", callback_data=f"srv:{code}")]
        for code, (title, price) in SERVICES.items()
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def create_router(settings: Settings) -> Router:
    """Register bot handlers."""
    router = Router()

    @router.message(CommandStart())
    async def cmd_start(message: Message, state: FSMContext) -> None:
        await state.clear()
        await state.set_state(BookingForm.choosing_service)
        await message.answer(
            "Здравствуйте! Выберите услугу для записи:",
            reply_markup=services_keyboard(),
        )

    @router.message(Command("cancel"))
    async def cmd_cancel(message: Message, state: FSMContext) -> None:
        await state.clear()
        await message.answer("Запись отменена. Нажмите /start, чтобы начать заново.")

    @router.callback_query(BookingForm.choosing_service, F.data.startswith("srv:"))
    async def on_service_chosen(callback: CallbackQuery, state: FSMContext) -> None:
        service_code = callback.data.split(":", 1)[1]
        if service_code not in SERVICES:
            await callback.answer("Услуга не найдена.", show_alert=True)
            return

        title, price = SERVICES[service_code]
        await state.update_data(service_code=service_code)
        await state.set_state(BookingForm.entering_datetime)
        await callback.message.edit_text(
            f"Выбрано: <b>{title}</b> ({price} ₽).\n\nНапишите удобную дату и время (например: <i>завтра в 15:00 МСК</i>):",
            parse_mode="HTML",
        )
        await callback.answer()

    @router.message(BookingForm.entering_datetime)
    async def on_datetime_entered(message: Message, state: FSMContext) -> None:
        preferred_time = (message.text or "").strip()
        if len(preferred_time) < 3:
            await message.answer("Укажите, пожалуйста, дату и время чуть подробнее.")
            return

        await state.update_data(preferred_time=preferred_time)
        await state.set_state(BookingForm.entering_contact)
        await message.answer("Оставьте контакт для связи (телефон, Telegram @username или email):")

    @router.message(BookingForm.entering_contact)
    async def on_contact_entered(message: Message, state: FSMContext) -> None:
        contact = (message.text or "").strip()
        if len(contact) < 3:
            await message.answer("Пожалуйста, введите корректный контакт.")
            return

        data = await state.get_data()
        booking_id, title, amount_rub = save_booking(
            user_id=message.from_user.id,
            username=message.from_user.username,
            service_code=data["service_code"],
            preferred_time=data["preferred_time"],
            contact=contact,
        )
        payment_payload = build_payment_payload(booking_id, data["service_code"])
        logger.info("Prepared payment payload for booking #%s: %s", booking_id, payment_payload)

        await state.clear()
        await message.answer(
            f"Заявка <b>#{booking_id}</b> принята!\n"
            f"Услуга: {title}\n"
            f"Сумма: {amount_rub} ₽\n"
            f"Время: {data['preferred_time']}\n\n"
            "Для запуска новой заявки нажмите /start.",
            parse_mode="HTML",
        )

        if settings.admin_chat_id:
            user_tag = f"@{message.from_user.username}" if message.from_user.username else str(message.from_user.id)
            await message.bot.send_message(
                settings.admin_chat_id,
                f"Новая заявка #{booking_id}\n"
                f"Услуга: {title} ({amount_rub} ₽)\n"
                f"Время: {data['preferred_time']}\n"
                f"Клиент: {user_tag}\n"
                f"Контакт: {contact}",
            )

    return router


async def main() -> None:
    """Initialize database and start long polling."""
    init_db()
    settings = Settings.from_env()
    bot = Bot(token=settings.bot_token)
    dp = Dispatcher()
    dp.include_router(create_router(settings))
    logger.info("Bot started")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
