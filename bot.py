"""
bot.py — точка входа Telegram-бота AlertBot.

Инициализирует бота, загружает конфигурацию из .env,
регистрирует все модули-хэндлеры и запускает polling.
"""
import os
from dotenv import load_dotenv
import telebot

from database import Session, District, init_db
import handlers.registration as registration
import handlers.alerts as alerts
import handlers.employee as employee
import handlers.reports as reports
import handlers.web_app_handler as web_app_handler

# ── Конфигурация ──────────────────────────────────────────────────────────────
load_dotenv()

BOT_TOKEN = os.environ.get('BOT_TOKEN')
WEB_APP_URL = os.environ.get('WEB_APP_URL', 'https://your-domain.com')

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN не задан! Создайте файл .env на основе .env.example")

# ── Инициализация БД и бота ───────────────────────────────────────────────────
init_db()
bot = telebot.TeleBot(BOT_TOKEN)


def get_districts_dict() -> dict:
    """Загружает актуальный справочник районов из БД."""
    session = Session()
    districts_list = session.query(District).all()
    result = {d.name: [m.name for m in d.microdistricts] for d in districts_list}
    session.close()
    return result


# ── Регистрация хэндлеров ─────────────────────────────────────────────────────
districts = get_districts_dict()

registration.register(bot, districts, get_districts_dict)
alerts.register(bot, districts)
employee.register(bot, WEB_APP_URL)
reports.register(bot)
web_app_handler.register(bot)

# ── Запуск ────────────────────────────────────────────────────────────────────
if __name__ == '__main__':
    print("Бот запущен...")
    try:
        bot.infinity_polling(none_stop=True, timeout=90, long_polling_timeout=10)
    except Exception as e:
        print(f"Произошла ошибка: {e}")
