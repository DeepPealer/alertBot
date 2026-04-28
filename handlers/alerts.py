"""
handlers/alerts.py
Логика рассылки оповещений жителям.
Содержит:
  - send_alert_from_web_app()  → вызывается из web_app_handler
  - Старый inline-flow для отправки оповещений через кнопки бота
"""
import telebot
from database import Session, User, District, Microdistrict

_bot: telebot.TeleBot = None
_districts: dict = {}


def register(bot: telebot.TeleBot, districts: dict):
    """Регистрирует хэндлеры модуля в экземпляре бота."""
    global _bot, _districts
    _bot = bot
    _districts = districts

    # ── Точка входа старого flow (кнопка в меню) ─────────────────────────────
    @bot.callback_query_handler(func=lambda call: call.data == "send_alert_old")
    def handle_send_alert_old(call):
        _show_alert_district_page(call.message, 0)
        bot.answer_callback_query(call.id)

    # ── Пагинация районов (оповещение) ───────────────────────────────────────
    @bot.callback_query_handler(func=lambda call: call.data.startswith('alert_district_page_'))
    def handle_alert_district_page(call):
        page = int(call.data.split('_')[3])
        bot.delete_message(call.message.chat.id, call.message.message_id)
        _show_alert_district_page(call.message, page)
        bot.answer_callback_query(call.id)

    # ── Выбор района (оповещение) ─────────────────────────────────────────────
    @bot.callback_query_handler(func=lambda call: call.data.startswith('alert_district_'))
    def choose_district_for_alert(call):
        district = call.data.split('_')[2]
        if district == 'other_old':
            bot.edit_message_text(
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                text="Вы выбрали 'Другой' микрорайон. Введите его название и причину "
                     "отключения (например: 'ул. Ленина, 10 - Плановые работы'):",
            )
            bot.answer_callback_query(call.id)
            bot.register_next_step_handler(call.message, _send_alert_for_other_old)
        else:
            bot.delete_message(call.message.chat.id, call.message.message_id)
            _show_alert_microdistrict_page(call.message, 0, district)
            bot.answer_callback_query(call.id)

    # ── Пагинация микрорайонов (оповещение) ──────────────────────────────────
    @bot.callback_query_handler(func=lambda call: call.data.startswith('alert_mc_page_old_'))
    def handle_alert_microdistrict_page_old(call):
        data = call.data.split('_')
        district = data[3]
        page = int(data[4])
        bot.delete_message(call.message.chat.id, call.message.message_id)
        _show_alert_microdistrict_page(call.message, page, district)
        bot.answer_callback_query(call.id)

    # ── Выбор микрорайона (оповещение) ───────────────────────────────────────
    @bot.callback_query_handler(func=lambda call: call.data.startswith('alert_m_old_'))
    def choose_alert_target_old(call):
        data = call.data.split('_')
        district = data[2]
        microdistrict = data[3]
        bot.edit_message_text(
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            text=f"Вы выбрали район: {district}, микрорайон {microdistrict}. Введите причину отключения:",
        )
        bot.answer_callback_query(call.id)
        bot.register_next_step_handler(
            call.message, _send_alert_with_reason_old, district, microdistrict
        )


# ── Публичные функции (вызываются из web_app_handler) ────────────────────────

def send_alert_from_web_app(initiator_id: str, district: str, microdistrict: str, reason: str):
    """Рассылает оповещение из Web App панели сотрудника."""
    alerted_users = 0
    full_alert_description = ""
    message_to_citizens = ""

    print(f"[Alert] Инициатор: {initiator_id}, Район: {district}, "
          f"Микрорайон: {microdistrict}, Причина: {reason}")

    session = Session()

    if district == 'Other':
        message_to_citizens = f"⚠️ Внимание! Перебои с электроснабжением: {microdistrict}."
        full_alert_description = microdistrict

        users = session.query(User).filter_by(role='citizen').filter(
            User.custom_location.isnot(None)
        ).all()
        for user in users:
            if user.custom_location and user.custom_location in microdistrict:
                try:
                    _bot.send_message(int(user.telegram_id), message_to_citizens)
                    alerted_users += 1
                except Exception as e:
                    print(f"[Alert] Ошибка отправки {user.telegram_id}: {e}")
    else:
        message_to_citizens = (
            f"⚠️ Внимание! Перебои с электроснабжением в районе {district}, "
            f"микрорайоне {microdistrict}. Причина: {reason}"
        )
        full_alert_description = f"{district}, {microdistrict}"

        d = session.query(District).filter_by(name=district).first()
        if d:
            m = session.query(Microdistrict).filter_by(name=microdistrict, district_id=d.id).first()
            if m:
                users = session.query(User).filter_by(
                    role='citizen', district_id=d.id, microdistrict_id=m.id
                ).all()
                for user in users:
                    try:
                        _bot.send_message(int(user.telegram_id), message_to_citizens)
                        alerted_users += 1
                    except Exception as e:
                        print(f"[Alert] Ошибка отправки {user.telegram_id}: {e}")

    session.close()
    _bot.send_message(
        initiator_id,
        f"✅ Оповещение отправлено {alerted_users} жителям для: {full_alert_description}.",
    )
    print(f"[Alert] Завершено. Отправлено {alerted_users} сообщений.")


# ── Приватные вспомогательные функции ────────────────────────────────────────

def _show_alert_district_page(message, page: int):
    items_per_page = 5
    start_index = page * items_per_page
    end_index = start_index + items_per_page

    all_districts_keys = list(_districts.keys())
    districts_page = all_districts_keys[start_index:end_index]

    markup = telebot.types.InlineKeyboardMarkup()
    for district in districts_page:
        markup.add(
            telebot.types.InlineKeyboardButton(
                district, callback_data=f'alert_district_{district}'
            )
        )
    markup.add(
        telebot.types.InlineKeyboardButton("Другой", callback_data='alert_district_other_old')
    )

    nav_buttons = []
    if page > 0:
        nav_buttons.append(
            telebot.types.InlineKeyboardButton(
                "⬅️ Назад", callback_data=f'alert_district_page_{page - 1}'
            )
        )
    if len(all_districts_keys) > end_index:
        nav_buttons.append(
            telebot.types.InlineKeyboardButton(
                "➡️ Вперёд", callback_data=f'alert_district_page_{page + 1}'
            )
        )
    if nav_buttons:
        markup.add(*nav_buttons)

    _bot.edit_message_text(
        chat_id=message.chat.id,
        message_id=message.message_id,
        text="Выберите район для оповещения:",
        reply_markup=markup,
    )


def _show_alert_microdistrict_page(message, page: int, district: str):
    user_id = message.chat.id
    items_per_page = 5
    start_index = page * items_per_page
    end_index = start_index + items_per_page

    if district not in _districts:
        _bot.send_message(user_id, "Ошибка: Район не найден.")
        return

    microdistricts_page = _districts[district][start_index:end_index]
    markup = telebot.types.InlineKeyboardMarkup()
    for microdistrict in microdistricts_page:
        markup.add(
            telebot.types.InlineKeyboardButton(
                microdistrict, callback_data=f'alert_m_old_{district}_{microdistrict}'
            )
        )

    nav_buttons = []
    if page > 0:
        nav_buttons.append(
            telebot.types.InlineKeyboardButton(
                "⬅️ Назад", callback_data=f'alert_mc_page_old_{district}_{page - 1}'
            )
        )
    if len(_districts[district]) > end_index:
        nav_buttons.append(
            telebot.types.InlineKeyboardButton(
                "➡️ Вперёд", callback_data=f'alert_mc_page_old_{district}_{page + 1}'
            )
        )
    if nav_buttons:
        markup.add(*nav_buttons)

    _bot.edit_message_text(
        chat_id=message.chat.id,
        message_id=message.message_id,
        text=f"Выберите микрорайон в районе {district}:",
        reply_markup=markup,
    )


def _send_alert_with_reason_old(message, district: str, microdistrict: str):
    reason = message.text
    alerted_users = 0

    session = Session()
    d = session.query(District).filter_by(name=district).first()
    if d:
        m = session.query(Microdistrict).filter_by(name=microdistrict, district_id=d.id).first()
        if m:
            users = session.query(User).filter_by(
                role='citizen', district_id=d.id, microdistrict_id=m.id
            ).all()
            for user in users:
                try:
                    _bot.send_message(
                        int(user.telegram_id),
                        f"⚠️ Внимание! Перебои с электроснабжением в районе {district}, "
                        f"микрорайоне {microdistrict}. Причина: {reason}",
                    )
                    alerted_users += 1
                except Exception as e:
                    print(f"Ошибка отправки {user.telegram_id}: {e}")
    session.close()

    _bot.send_message(
        message.chat.id,
        f"✅ Оповещение отправлено {alerted_users} жителям района {district}, "
        f"микрорайона {microdistrict}. Причина: {reason}",
    )


def _send_alert_for_other_old(message):
    employee_input_text = message.text.strip()
    alerted_users = 0

    message_to_citizens = f"⚠️ Внимание! Перебои с электроснабжением: {employee_input_text}."

    session = Session()
    users = session.query(User).filter_by(role='citizen').filter(
        User.custom_location.isnot(None)
    ).all()
    for user in users:
        if user.custom_location and user.custom_location in employee_input_text:
            try:
                _bot.send_message(int(user.telegram_id), message_to_citizens)
                alerted_users += 1
            except Exception as e:
                print(f"Ошибка отправки {user.telegram_id}: {e}")
    session.close()

    _bot.send_message(
        message.chat.id,
        f"✅ Оповещение отправлено {alerted_users} жителям для: {employee_input_text}.",
    )
