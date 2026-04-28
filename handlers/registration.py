"""
handlers/registration.py
Регистрация пользователей: /start, /re_register, выбор роли, района, микрорайона.
"""
import telebot
from database import Session, User, District, Microdistrict

def get_citizen_keyboard():
    markup = telebot.types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(
        telebot.types.KeyboardButton('🚨 Сообщить об аварии')
    )
    markup.add(
        telebot.types.KeyboardButton('📋 Мои заявки'),
        telebot.types.KeyboardButton('👤 Профиль')
    )
    return markup

# Модульный бот и справочник районов (обновляются через register())
_bot: telebot.TeleBot = None
_districts: dict = {}
_get_districts_dict = None


def register(bot: telebot.TeleBot, initial_districts: dict, get_districts_dict_fn):
    """Регистрирует все хэндлеры модуля в экземпляре бота."""
    global _bot, _districts, _get_districts_dict
    _bot = bot
    _districts = initial_districts
    _get_districts_dict = get_districts_dict_fn

    # ── /start ───────────────────────────────────────────────────────────────
    @bot.message_handler(commands=['start'])
    def start(message):
        user_id = str(message.chat.id)
        session = Session()
        user = session.query(User).filter_by(telegram_id=user_id).first()

        if not user:
            markup = telebot.types.InlineKeyboardMarkup()
            citizen_button = telebot.types.InlineKeyboardButton(
                'Начать ➡️', callback_data='role_citizen'
            )
            markup.add(citizen_button)
            bot.send_message(
                user_id,
                "👋 Добро пожаловать в службу ЖКХ Гомеля!\n\n"
                "Ваша безопасность — наш приоритет. Мы поможем вам быть в курсе всех "
                "перебоев с электроснабжением. Зарегистрируйтесь, чтобы вовремя получать уведомления "
                "и быстро сообщать об авариях.",
                reply_markup=markup,
            )
        elif user.role == 'employee':
            from handlers.employee import show_employee_menu
            show_employee_menu(message)
        elif user.role == 'citizen':
            registered_district = "Неизвестно"
            if user.custom_location:
                registered_district = f"Другой: {user.custom_location}"
            elif user.district and user.microdistrict:
                registered_district = f"{user.district.name}, {user.microdistrict.name}"

            bot.send_message(
                user_id,
                f"👋 С возвращением! Вы зарегистрированы в районе: *{registered_district}*.\n\n"
                f"Используйте нижнее меню для управления заявками и профилем.",
                parse_mode="Markdown",
                reply_markup=get_citizen_keyboard(),
            )
        else:
            bot.send_message(user_id, f"Вы уже зарегистрированы как {user.role}.")

        session.close()

    # ── /re_register ─────────────────────────────────────────────────────────
    @bot.message_handler(commands=['re_register'])
    def re_register_user(message):
        user_id = str(message.chat.id)
        session = Session()
        user = session.query(User).filter_by(telegram_id=user_id).first()

        current_role = user.role if user else None

        if user:
            if current_role == 'citizen':
                session.delete(user)
            elif current_role == 'employee':
                pass
            else:
                session.delete(user)
            session.commit()

        markup = telebot.types.InlineKeyboardMarkup()
        citizen_button = telebot.types.InlineKeyboardButton(
            'Начать ➡️', callback_data='role_citizen'
        )
        markup.add(citizen_button)

        if current_role != 'employee':
            bot.send_message(
                user_id,
                "Вы начали процесс перерегистрации! Пожалуйста, выберите свою роль, чтобы обновить данные:",
                reply_markup=markup,
            )
        else:
            bot.send_message(
                user_id,
                "Вы как сотрудник можете обновить свои данные. "
                "Если вы хотите изменить район, пожалуйста, выберите его ниже.",
                reply_markup=markup,
            )
        session.close()

    # ── Выбор роли ───────────────────────────────────────────────────────────
    @bot.callback_query_handler(func=lambda call: call.data.startswith('role_'))
    def choose_role(call):
        global _districts
        user_id = str(call.from_user.id)
        role = call.data.split('_')[1]

        session = Session()
        user = session.query(User).filter_by(telegram_id=user_id).first()

        if not user:
            user = User(telegram_id=user_id, role=role)
            session.add(user)
            session.commit()

            if role == 'citizen':
                markup = telebot.types.InlineKeyboardMarkup()
                _districts = _get_districts_dict()  # обновляем кэш
                for district in _districts:
                    markup.add(
                        telebot.types.InlineKeyboardButton(
                            district, callback_data=f'district_{district}'
                        )
                    )
                markup.add(
                    telebot.types.InlineKeyboardButton("Другой", callback_data='district_other')
                )
                bot.edit_message_text(
                    chat_id=call.message.chat.id,
                    message_id=call.message.message_id,
                    text="📍 Выберите ваш район:",
                    reply_markup=markup,
                )
            else:
                bot.send_message(user_id, "Вы зарегистрированы как сотрудник.")
                from handlers.employee import show_employee_menu
                show_employee_menu(call.message)
            bot.answer_callback_query(call.id)
        else:
            bot.answer_callback_query(
                call.id,
                text="Вы уже зарегистрированы! Используйте /re_register для обновления данных.",
            )

        session.close()

    # ── Выбор района ─────────────────────────────────────────────────────────
    @bot.callback_query_handler(func=lambda call: call.data.startswith('district_'))
    def choose_district(call):
        district = call.data.split('_')[1]
        if district == 'other':
            bot.edit_message_text(
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                text="Введите название вашего микрорайона (например: 'ул. Ленина, 10'):",
            )
            bot.register_next_step_handler(call.message, _process_other_district)
            bot.answer_callback_query(call.id)
        else:
            bot.delete_message(call.message.chat.id, call.message.message_id)
            _show_microdistrict_page(call.message, 0, district)
            bot.answer_callback_query(call.id)

    # ── Пагинация микрорайонов ────────────────────────────────────────────────
    @bot.callback_query_handler(func=lambda call: call.data.startswith('m_page_'))
    def handle_microdistrict_page(call):
        data = call.data.split('_')
        district = data[2]
        page = int(data[3])
        bot.delete_message(call.message.chat.id, call.message.message_id)
        _show_microdistrict_page(call.message, page, district)
        bot.answer_callback_query(call.id)

    # ── Выбор микрорайона ────────────────────────────────────────────────────
    @bot.callback_query_handler(func=lambda call: call.data.startswith('m_') and not call.data.startswith('m_page_'))
    def choose_microdistrict(call):
        user_id = str(call.from_user.id)
        data = call.data.split('_')
        district_name = data[1]
        microdistrict_name = data[2]

        session = Session()
        user = session.query(User).filter_by(telegram_id=user_id).first()

        if user:
            d = session.query(District).filter_by(name=district_name).first()
            if d:
                m = session.query(Microdistrict).filter_by(
                    name=microdistrict_name, district_id=d.id
                ).first()
                if m:
                    user.district_id = d.id
                    user.microdistrict_id = m.id
                    user.custom_location = None
                    session.commit()
                    # Удаляем инлайн-сообщение
                    bot.delete_message(call.message.chat.id, call.message.message_id)
                    # Отправляем новое сообщение с Reply-клавиатурой
                    bot.send_message(
                        chat_id=call.message.chat.id,
                        text=f"✅ Отлично! Вы зарегистрированы:\n📍 Район: *{district_name}*\n🏘 Микрорайон: *{microdistrict_name}*\n\nТеперь вы можете отправлять заявки с помощью меню ниже.",
                        parse_mode="Markdown",
                        reply_markup=get_citizen_keyboard()
                    )
                else:
                    bot.send_message(user_id, "Ошибка: Микрорайон не найден в базе.")
            else:
                bot.send_message(user_id, "Ошибка: Район не найден в базе.")

        session.close()

    # ── Профиль (Обработка кнопки) ───────────────────────────────────────────
    @bot.message_handler(func=lambda message: message.text == '👤 Профиль')
    def show_profile(message):
        user_id = str(message.chat.id)
        session = Session()
        user = session.query(User).filter_by(telegram_id=user_id).first()

        if user and user.role == 'citizen':
            registered_district = "Неизвестно"
            if user.custom_location:
                registered_district = f"Другой ({user.custom_location})"
            elif user.district and user.microdistrict:
                registered_district = f"Район: {user.district.name}\n🏘 Микрорайон: {user.microdistrict.name}"

            markup = telebot.types.InlineKeyboardMarkup()
            markup.add(telebot.types.InlineKeyboardButton('✏️ Изменить район', callback_data='change_district'))

            bot.send_message(
                user_id,
                f"👤 **Ваш профиль**\n\n📍 {registered_district}",
                parse_mode="Markdown",
                reply_markup=markup
            )
        else:
            bot.send_message(user_id, "Кажется, мы вас не узнали. Пожалуйста, отправьте /start")
        session.close()

    @bot.callback_query_handler(func=lambda call: call.data == 'change_district')
    def change_district_handler(call):
        global _districts
        _districts = _get_districts_dict()
        markup = telebot.types.InlineKeyboardMarkup()
        for district in _districts:
            markup.add(telebot.types.InlineKeyboardButton(district, callback_data=f'district_{district}'))
        markup.add(telebot.types.InlineKeyboardButton("Другой", callback_data='district_other'))
        
        bot.edit_message_text(
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            text="📍 Выберите ваш новый район:",
            reply_markup=markup,
        )
        bot.answer_callback_query(call.id)

# ── Вспомогательные функции (не хэндлеры) ────────────────────────────────────

def _show_microdistrict_page(message, page: int, district: str):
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
                microdistrict, callback_data=f'm_{district}_{microdistrict}'
            )
        )

    nav_buttons = []
    if page > 0:
        nav_buttons.append(
            telebot.types.InlineKeyboardButton(
                "⬅️ Назад", callback_data=f'm_page_{district}_{page - 1}'
            )
        )
    if len(_districts[district]) > end_index:
        nav_buttons.append(
            telebot.types.InlineKeyboardButton(
                "➡️ Вперёд", callback_data=f'm_page_{district}_{page + 1}'
            )
        )
    if nav_buttons:
        markup.add(*nav_buttons)

    _bot.send_message(
        user_id, text=f"Выберите ваш микрорайон в районе {district}:", reply_markup=markup
    )


def _process_other_district(message):
    user_id = str(message.chat.id)
    district_name = message.text.strip()

    session = Session()
    user = session.query(User).filter_by(telegram_id=user_id).first()
    if user:
        user.custom_location = district_name
        user.district_id = None
        user.microdistrict_id = None
        session.commit()
        _bot.send_message(
            user_id,
            f"✅ Вы успешно зарегистрированы!\n📍 Ваш адрес: *{district_name}*",
            parse_mode="Markdown",
            reply_markup=get_citizen_keyboard()
        )
    session.close()
