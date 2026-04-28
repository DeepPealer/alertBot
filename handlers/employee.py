"""
handlers/employee.py
Меню сотрудника, добавление новых сотрудников.
"""
import telebot
from telebot.types import WebAppInfo, KeyboardButton, ReplyKeyboardMarkup
from database import Session, User

_bot: telebot.TeleBot = None
_web_app_url: str = ''


def register(bot: telebot.TeleBot, web_app_url: str):
    """Регистрирует хэндлеры модуля в экземпляре бота."""
    global _bot, _web_app_url
    _bot = bot
    _web_app_url = web_app_url

    # ── /menu ────────────────────────────────────────────────────────────────
    @bot.message_handler(commands=['menu'])
    def menu_command(message):
        show_employee_menu(message)

    # ── Добавление сотрудника (старый inline-flow) ────────────────────────────
    @bot.callback_query_handler(func=lambda call: call.data == "add_employee_old")
    def handle_add_employee_old(call):
        bot.edit_message_text(
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            text="Введите Telegram ID сотрудника, которого нужно добавить:",
        )
        bot.answer_callback_query(call.id)
        bot.register_next_step_handler(call.message, _process_add_employee_old)


# ── Публичные вспомогательные функции ────────────────────────────────────────

def show_employee_menu(message):
    """Отображает меню сотрудника. Вызывается также из registration.py."""
    user_id = str(message.chat.id)
    session = Session()
    user = session.query(User).filter_by(telegram_id=user_id).first()

    if user and user.role == 'employee':
        markup = ReplyKeyboardMarkup(row_width=1, resize_keyboard=True)

        web_app_button = KeyboardButton(
            text="🚀 Открыть Панель Сотрудника",
            web_app=WebAppInfo(url=_web_app_url),
        )
        dispatcher_button = KeyboardButton(
            text="📋 Диспетчерская (Заявки)",
            web_app=WebAppInfo(url=f"{_web_app_url}/dispatcher.html"),
        )
        markup.add(web_app_button, dispatcher_button)

        _bot.send_message(user_id, "Меню сотрудника:", reply_markup=markup)
    else:
        _bot.send_message(user_id, "У вас нет доступа к меню сотрудника.")

    session.close()


def add_employee_from_web_app(initiator_id: str, employee_id: str):
    """Вызывается из web_app_handler при получении action=add_employee."""
    session = Session()
    initiator = session.query(User).filter_by(telegram_id=str(initiator_id)).first()

    if initiator and initiator.role == 'employee':
        existing_user = session.query(User).filter_by(telegram_id=employee_id).first()
        if not existing_user:
            new_employee = User(telegram_id=employee_id, role='employee')
            session.add(new_employee)
            session.commit()
            _bot.send_message(initiator_id, f"✅ Сотрудник с ID {employee_id} добавлен.")
        else:
            if existing_user.role != 'employee':
                existing_user.role = 'employee'
                existing_user.district_id = None
                existing_user.microdistrict_id = None
                existing_user.custom_location = None
                session.commit()
                _bot.send_message(
                    initiator_id,
                    f"✅ Пользователь {employee_id} переведён в статус сотрудника.",
                )
            else:
                _bot.send_message(
                    initiator_id,
                    f"❗️ Пользователь с ID {employee_id} уже является сотрудником.",
                )
    else:
        _bot.send_message(initiator_id, "У вас нет прав для добавления сотрудников.")

    session.close()


# ── Приватные next_step хэндлеры ─────────────────────────────────────────────

def _process_add_employee_old(message):
    try:
        employee_id = str(message.text)
        session = Session()
        initiator = session.query(User).filter_by(telegram_id=str(message.chat.id)).first()

        if initiator and initiator.role == 'employee':
            existing_user = session.query(User).filter_by(telegram_id=employee_id).first()
            if not existing_user:
                new_employee = User(telegram_id=employee_id, role='employee')
                session.add(new_employee)
                session.commit()
                _bot.send_message(message.chat.id, f"✅ Сотрудник с ID {employee_id} добавлен.")
            else:
                _bot.send_message(
                    message.chat.id,
                    f"❗️ Пользователь с ID {employee_id} уже зарегистрирован.",
                )
        else:
            _bot.send_message(message.chat.id, "У вас нет прав для добавления сотрудников.")

        session.close()
    except ValueError:
        _bot.send_message(message.chat.id, "❌ Некорректный ID. Попробуйте ещё раз.")
