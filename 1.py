import telebot
import json
from telebot.types import WebAppInfo, KeyboardButton, ReplyKeyboardMarkup
from database import Session, User, District, Microdistrict, Report

BOT_TOKEN = '7826024721:AAEyE-J6ul5kAYBKY-OOHFvLtiiTzDfWvA8'
bot = telebot.TeleBot(BOT_TOKEN)

def get_districts_dict():
    session = Session()
    districts = session.query(District).all()
    result = {}
    for d in districts:
        result[d.name] = [m.name for m in d.microdistricts]
    session.close()
    return result

districts = get_districts_dict()

@bot.message_handler(commands=['start'])
def start(message):
    user_id = str(message.chat.id)
    session = Session()
    user = session.query(User).filter_by(telegram_id=user_id).first()
    
    if not user:
        markup = telebot.types.InlineKeyboardMarkup()
        citizen_button = telebot.types.InlineKeyboardButton('Начать ➡️', callback_data='role_citizen')
        markup.add(citizen_button)
        bot.send_message(user_id,
                         "Ваша безопасность — наш приоритет! Бот поможет вам быть в курсе всех перебоев с электроснабжением в Гомеле. Зарегистрируйтесь и получайте своевременные уведомления, чтобы избежать неприятных ситуаций.",
                         reply_markup=markup)
    elif user.role == 'employee':
        show_employee_menu(message)
    elif user.role == 'citizen':
        registered_district = "Неизвестно"
        if user.custom_location:
            registered_district = f"Другой: {user.custom_location}"
        elif user.district and user.microdistrict:
             d_name = user.district.name
             m_name = user.microdistrict.name
             registered_district = f"{d_name}, {m_name}"
        
        markup = telebot.types.InlineKeyboardMarkup()
        report_button = telebot.types.InlineKeyboardButton('📢 Сообщить об отключении', callback_data='report_incident')
        markup.add(report_button)

        bot.send_message(user_id,
                            f"Привет! Вы уже зарегистрированы как житель в районе: *{registered_district}*.\n"
                            f"Теперь вы будете получать уведомления о перебоях с электроснабжением в вашем районе.\n\n"
                            f"Если ваш микрорайон изменился или вы хотите обновить данные, используйте команду /re_register.",
                            reply_markup=markup)
    else:
        bot.send_message(user_id, f"Вы уже зарегистрированы как {user.role}.")
    
    session.close()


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
    citizen_button = telebot.types.InlineKeyboardButton('Начать ➡️', callback_data='role_citizen')
    markup.add(citizen_button)

    if current_role != 'employee':
        bot.send_message(user_id,
                         "Вы начали процесс перерегистрации! Пожалуйста, выберите свою роль, чтобы обновить данные:",
                         reply_markup=markup)
    else:
        bot.send_message(user_id, "Вы как сотрудник можете обновить свои данные. "
                                  "Если вы хотите изменить район, пожалуйста, выберите его ниже.",
                         reply_markup=markup)
    session.close()

@bot.callback_query_handler(func=lambda call: call.data.startswith('role_'))
def choose_role(call):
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
            global districts
            districts = get_districts_dict() 
            for district in districts:
                markup.add(telebot.types.InlineKeyboardButton(district, callback_data=f'district_{district}'))
            markup.add(telebot.types.InlineKeyboardButton("Другой", callback_data='district_other'))
            bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id,
                                  text="Выберите ваш район:", reply_markup=markup)
        else:
            bot.send_message(user_id, "Вы зарегистрированы как сотрудник.")
            show_employee_menu(call.message)
        bot.answer_callback_query(call.id)
    else:
        bot.answer_callback_query(call.id, text="Вы уже зарегистрированы! Используйте /re_register для обновления данных.")
    
    session.close()


@bot.callback_query_handler(func=lambda call: call.data.startswith('district_'))
def choose_district(call):
    district = call.data.split('_')[1]
    if district == 'other':
        bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id,
                              text="Введите название вашего микрорайона (например: 'ул. Ленина, 10'):")
        bot.register_next_step_handler(call.message, process_other_district)
        bot.answer_callback_query(call.id)
    else:
        bot.delete_message(call.message.chat.id, call.message.message_id)
        show_microdistrict_page(call.message, 0, district)
        bot.answer_callback_query(call.id)


def show_microdistrict_page(message, page, district):
    user_id = message.chat.id
    items_per_page = 5
    start_index = page * items_per_page
    end_index = start_index + items_per_page

    if district not in districts:
        bot.send_message(user_id, "Ошибка: Район не найден.")
        return

    microdistricts_page = districts[district][start_index:end_index]
    markup = telebot.types.InlineKeyboardMarkup()
    for microdistrict in microdistricts_page:
        markup.add(telebot.types.InlineKeyboardButton(microdistrict,
                                                      callback_data=f'm_{district}_{microdistrict}'))

    nav_buttons = []
    if page > 0:
        nav_buttons.append(
            telebot.types.InlineKeyboardButton("⬅️ Назад", callback_data=f'm_page_{district}_{page - 1}'))
    if len(districts[district]) > end_index:
        nav_buttons.append(
            telebot.types.InlineKeyboardButton("➡️ Вперёд", callback_data=f'm_page_{district}_{page + 1}'))

    if nav_buttons:
        markup.add(*nav_buttons)

    bot.send_message(user_id, text=f"Выберите ваш микрорайон в районе {district}:", reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith('m_page_'))
def handle_microdistrict_page(call):
    data = call.data.split('_')
    district = data[2]
    page = int(data[3])
    bot.delete_message(call.message.chat.id, call.message.message_id)
    show_microdistrict_page(call.message, page, district)
    bot.answer_callback_query(call.id)


def process_other_district(message):
    user_id = str(message.chat.id)
    district_name = message.text.strip()
    
    session = Session()
    user = session.query(User).filter_by(telegram_id=user_id).first()
    if user:
        user.custom_location = district_name
        user.district_id = None
        user.microdistrict_id = None
        session.commit()
        bot.send_message(user_id, f"Вы зарегистрированы как гражданин в микрорайоне {district_name} (категория 'Другой').")
    session.close()


@bot.callback_query_handler(func=lambda call: call.data.startswith('m_'))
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
            m = session.query(Microdistrict).filter_by(name=microdistrict_name, district_id=d.id).first()
            if m:
                user.district_id = d.id
                user.microdistrict_id = m.id
                user.custom_location = None
                session.commit()
                bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id,
                                      text=f"Вы зарегистрированы как гражданин в районе {district_name}, микрорайон {microdistrict_name}.")
            else:
                 bot.send_message(user_id, "Ошибка: Микрорайон не найден в базе.")
        else:
             bot.send_message(user_id, "Ошибка: Район не найден в базе.")


@bot.message_handler(commands=['menu'])
def show_employee_menu(message):
    user_id = str(message.chat.id)
    session = Session()
    user = session.query(User).filter_by(telegram_id=user_id).first()
    
    if user and user.role == 'employee':
        markup = ReplyKeyboardMarkup(row_width=1, resize_keyboard=True)

        web_app_button = KeyboardButton(
            text="🚀 Открыть Панель Сотрудника",
            web_app=WebAppInfo(url="https://1c3bd42896da.ngrok-free.app/")
        )
        
        dispatcher_button = KeyboardButton(
            text="📋 Диспетчерская (Заявки)",
            web_app=WebAppInfo(url="https://1c3bd42896da.ngrok-free.app/dispatcher.html")
        )

        markup.add(web_app_button, dispatcher_button)

        bot.send_message(user_id, "Меню сотрудника:", reply_markup=markup)
    else:
        bot.send_message(user_id, "У вас нет доступа к меню сотрудника.")
    session.close()


@bot.message_handler(content_types=['web_app_data'])
def handle_web_app_data(message):
    print(f"!!! DEBUG: handle_web_app_data TRIGGERED for user {message.chat.id} !!!")
    user_id = str(message.chat.id)
    session = Session()
    user = session.query(User).filter_by(telegram_id=user_id).first()
    
    if not user or user.role != 'employee':
        bot.send_message(user_id, "У вас нет доступа к этой функции.")
        session.close()
        return

    try:
        data = json.loads(message.web_app_data.data)
        action_type = data.get('type')
        print(f"[{user_id}] Распарсенные данные: {data}")

        if action_type == 'send_alert':
            district = data.get('district')
            microdistrict = data.get('microdistrict')
            reason = data.get('reason')

            send_alert_from_web_app(user_id, district, microdistrict, reason)

        elif action_type == 'add_employee':
            employee_id = str(data.get('employee_id'))
            add_employee_from_web_app(user_id, employee_id)

        else:
            bot.send_message(user_id, "Неизвестное действие из Web App.")

    except json.JSONDecodeError:
        bot.send_message(user_id, "Ошибка декодирования данных из Web App.")
    except Exception as e:
        bot.send_message(user_id, f"Произошла ошибка при обработке данных из Web App: {e}")
        print(f"[{user_id}] Произошла общая ошибка: {e}", exc_info=True)
    
    session.close()


def send_alert_from_web_app(initiator_id, district_from_webapp, microdistrict_from_webapp, reason_from_webapp):
    alerted_users = 0
    full_alert_description_for_employee = ""
    message_to_send_citizens = ""

    print(f"[Alert] Инициатор: {initiator_id}, Район: {district_from_webapp}, Микрорайон: {microdistrict_from_webapp}, Причина: {reason_from_webapp}")
    
    session = Session()

    if district_from_webapp == 'Other':
        message_to_send_citizens = f"⚠️ Внимание! Перебои с электроснабжением: {microdistrict_from_webapp}."
        full_alert_description_for_employee = microdistrict_from_webapp
        
        users = session.query(User).filter_by(role='citizen').filter(User.custom_location.isnot(None)).all()
        
        for user in users:
             if user.custom_location and user.custom_location in microdistrict_from_webapp:
                 try:
                     bot.send_message(int(user.telegram_id), message_to_send_citizens)
                     alerted_users += 1
                 except Exception as e:
                     print(f"[Alert] Не удалось отправить сообщение пользователю {user.telegram_id}: {e}")

    else:
        message_to_send_citizens = f"⚠️ Внимание! Перебои с электроснабжением в районе {district_from_webapp}, микрорайоне {microdistrict_from_webapp}. Причина: {reason_from_webapp}"
        full_alert_description_for_employee = f"{district_from_webapp}, {microdistrict_from_webapp}"
        
        d = session.query(District).filter_by(name=district_from_webapp).first()
        if d:
            m = session.query(Microdistrict).filter_by(name=microdistrict_from_webapp, district_id=d.id).first()
            if m:
                users = session.query(User).filter_by(role='citizen', district_id=d.id, microdistrict_id=m.id).all()
                for user in users:
                    try:
                        bot.send_message(int(user.telegram_id), message_to_send_citizens)
                        alerted_users += 1
                    except Exception as e:
                        print(f"[Alert] Не удалось отправить сообщение пользователю {user.telegram_id}: {e}")

    bot.send_message(initiator_id,
                     f"✅ Оповещение отправлено {alerted_users} жителям для: {full_alert_description_for_employee}.")
    print(f"[Alert] Завершено оповещение. Отправлено {alerted_users} сообщений.")
    session.close()


def add_employee_from_web_app(initiator_id, employee_id):
    session = Session()
    initiator = session.query(User).filter_by(telegram_id=str(initiator_id)).first()
    
    if initiator and initiator.role == 'employee':
        existing_user = session.query(User).filter_by(telegram_id=employee_id).first()
        if not existing_user:
            new_employee = User(telegram_id=employee_id, role='employee')
            session.add(new_employee)
            session.commit()
            bot.send_message(initiator_id, f"✅ Сотрудник с ID {employee_id} добавлен.")
        else:
            if existing_user.role != 'employee':
                existing_user.role = 'employee'
                existing_user.district_id = None
                existing_user.microdistrict_id = None
                existing_user.custom_location = None
                session.commit()
                bot.send_message(initiator_id, f"✅ Пользователь {employee_id} переведен в статус сотрудника.")
            else:
                bot.send_message(initiator_id, f"❗️ Пользователь с ID {employee_id} уже является сотрудником.")
    else:
        bot.send_message(initiator_id, "У вас нет прав для добавления сотрудников.")
    
    session.close()


@bot.callback_query_handler(func=lambda call: call.data == "send_alert_old")
def handle_send_alert_old(call):
    show_alert_district_page(call.message, 0)
    bot.answer_callback_query(call.id)


def show_alert_district_page(message, page):
    items_per_page = 5
    start_index = page * items_per_page
    end_index = start_index + items_per_page

    all_districts_keys = list(districts.keys())

    districts_page = all_districts_keys[start_index:end_index]
    markup = telebot.types.InlineKeyboardMarkup()
    for district in districts_page:
        markup.add(telebot.types.InlineKeyboardButton(district, callback_data=f'alert_district_{district}'))

    markup.add(telebot.types.InlineKeyboardButton("Другой", callback_data='alert_district_other_old'))

    nav_buttons = []
    if page > 0:
        nav_buttons.append(
            telebot.types.InlineKeyboardButton("⬅️ Назад", callback_data=f'alert_district_page_{page - 1}'))
    if len(all_districts_keys) > end_index:
        nav_buttons.append(
            telebot.types.InlineKeyboardButton("➡️ Вперёд", callback_data=f'alert_district_page_{page + 1}'))

    if nav_buttons:
        markup.add(*nav_buttons)

    bot.edit_message_text(chat_id=message.chat.id, message_id=message.message_id,
                          text="Выберите район для оповещения:", reply_markup=markup)


def show_alert_microdistrict_page(message, page, district):
    user_id = message.chat.id
    items_per_page = 5
    start_index = page * items_per_page
    end_index = start_index + items_per_page

    if district not in districts:
        bot.send_message(user_id, "Ошибка: Район не найден.")
        return

    microdistricts_page = districts[district][start_index:end_index]
    markup = telebot.types.InlineKeyboardMarkup()
    for microdistrict in microdistricts_page:
        markup.add(telebot.types.InlineKeyboardButton(microdistrict,
                                                      callback_data=f'alert_m_old_{district}_{microdistrict}'))

    nav_buttons = []
    if page > 0:
        nav_buttons.append(telebot.types.InlineKeyboardButton("⬅️ Назад",
                                                              callback_data=f'alert_mc_page_old_{district}_{page - 1}'))
    if len(districts[district]) > end_index:
        nav_buttons.append(telebot.types.InlineKeyboardButton("➡️ Вперёд",
                                                              callback_data=f'alert_mc_page_old_{district}_{page + 1}'))

    if nav_buttons:
        markup.add(*nav_buttons)

    bot.edit_message_text(chat_id=message.chat.id, message_id=message.message.id,
                          text=f"Выберите микрорайон в районе {district}:", reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith('alert_mc_page_old_'))
def handle_alert_microdistrict_page_old(call):
    data = call.data.split('_')
    district = data[3]
    page = int(data[4])
    bot.delete_message(call.message.chat.id, call.message.message_id)
    show_alert_microdistrict_page(call.message, page, district)
    bot.answer_callback_query(call.id)


@bot.callback_query_handler(func=lambda call: call.data.startswith('alert_district_page_'))
def handle_alert_district_page(call):
    page = int(call.data.split('_')[3])
    bot.delete_message(call.message.chat.id, call.message.message_id)
    show_alert_district_page(call.message, page)
    bot.answer_callback_query(call.id)


@bot.callback_query_handler(func=lambda call: call.data.startswith('alert_district_'))
def choose_district_for_alert(call):
    district = call.data.split('_')[2]
    if district == 'other_old':
        bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id,
                              text="Вы выбрали 'Другой' микрорайон. Введите его название и причину отключения (например: 'ул. Ленина, 10 - Плановые работы'):")
        bot.answer_callback_query(call.id)
        bot.register_next_step_handler(call.message, send_alert_for_other_old)
    else:
        bot.delete_message(call.message.chat.id, call.message.message_id)
        show_alert_microdistrict_page(call.message, 0, district)
        bot.answer_callback_query(call.id)


@bot.callback_query_handler(func=lambda call: call.data.startswith('alert_m_old_'))
def choose_alert_target_old(call):
    data = call.data.split('_')
    district = data[2]
    microdistrict = data[3]
    bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id,
                          text=f"Вы выбрали район: {district}, микрорайон {microdistrict}. Введите причину отключения:")
    bot.answer_callback_query(call.id)
    bot.register_next_step_handler(call.message, send_alert_with_reason_old, district, microdistrict)


def send_alert_with_reason_old(message, district, microdistrict):
    reason = message.text
    alerted_users = 0
    
    session = Session()
    d = session.query(District).filter_by(name=district).first()
    if d:
        m = session.query(Microdistrict).filter_by(name=microdistrict, district_id=d.id).first()
        if m:
            users = session.query(User).filter_by(role='citizen', district_id=d.id, microdistrict_id=m.id).all()
            for user in users:
                try:
                    bot.send_message(int(user.telegram_id),
                                     f"⚠️ Внимание! Перебои с электроснабжением в районе {district}, микрорайоне {microdistrict}. Причина: {reason}")
                    alerted_users += 1
                except Exception as e:
                    print(f"Не удалось отправить сообщение пользователю {user.telegram_id}: {e}")
    session.close()

    bot.send_message(message.chat.id,
                     f"✅ Оповещение отправлено {alerted_users} жителям района {district}, микрорайона {microdistrict}. Причина: {reason}")


def send_alert_for_other_old(message):
    employee_input_text = message.text.strip()
    alerted_users = 0

    message_to_send_citizens = f"⚠️ Внимание! Перебои с электроснабжением: {employee_input_text}."
    full_alert_description_for_employee = employee_input_text

    session = Session()
    users = session.query(User).filter_by(role='citizen').filter(User.custom_location.isnot(None)).all()
    
    for user in users:
        if user.custom_location and user.custom_location in employee_input_text:
            try:
                bot.send_message(int(user.telegram_id), message_to_send_citizens)
                alerted_users += 1
            except Exception as e:
                print(f"Не удалось отправить сообщение пользователю {user.telegram_id}: {e}")
    session.close()

    bot.send_message(message.chat.id,
                     f"✅ Оповещение отправлено {alerted_users} жителям для: {full_alert_description_for_employee}.")


@bot.callback_query_handler(func=lambda call: call.data == "add_employee_old")
def handle_add_employee_old(call):
    bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id,
                          text="Введите Telegram ID сотрудника, которого нужно добавить:")
    bot.answer_callback_query(call.id)
    bot.register_next_step_handler(call.message, process_add_employee_old)


def process_add_employee_old(message):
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
                bot.send_message(message.chat.id, f"✅ Сотрудник с ID {employee_id} добавлен.")
            else:
                bot.send_message(message.chat.id, f"❗️ Пользователь с ID {employee_id} уже зарегистрирован.")
        else:
            bot.send_message(message.chat.id, "У вас нет прав для добавления сотрудников.")
        session.close()
    except ValueError:
        bot.send_message(message.chat.id, "❌ Некорректный ID. Попробуйте ещё раз.")

@bot.callback_query_handler(func=lambda call: call.data == 'report_incident')
def report_incident_start(call):
    bot.send_message(call.message.chat.id, "Опишите проблему (например: 'Нет света на ул. Советской, 5'):")
    bot.register_next_step_handler(call.message, process_incident_report)

def process_incident_report(message):
    user_id = str(message.chat.id)
    description = message.text.strip()
    
    session = Session()
    user = session.query(User).filter_by(telegram_id=user_id).first()
    
    if user:
        report = Report(user_id=user.id, description=description, status='new')
        session.add(report)
        session.commit()
        bot.send_message(user_id, "✅ Ваша заявка принята! Мы передадим её диспетчеру.")
    else:
        bot.send_message(user_id, "Ошибка: Пользователь не найден.")
    
    session.close()

if __name__ == '__main__':
    print("Бот запущен...")
    try:
        bot.infinity_polling(none_stop=True, timeout=90, long_polling_timeout=10)
    except Exception as e:
        print(f"Произошла ошибка: {e}")