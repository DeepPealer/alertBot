"""
handlers/web_app_handler.py
Диспетчер web_app_data: получает данные из Telegram Mini App
и распределяет их по нужным обработчикам.
"""
import json
import telebot
from database import Session, User


def register(bot: telebot.TeleBot):
    """Регистрирует хэндлер web_app_data в экземпляре бота."""

    @bot.message_handler(content_types=['web_app_data'])
    def handle_web_app_data(message):
        print(f"!!! DEBUG: web_app_data от пользователя {message.chat.id} !!!")
        user_id = str(message.chat.id)

        # Проверяем права (только сотрудник)
        session = Session()
        user = session.query(User).filter_by(telegram_id=user_id).first()
        session.close()

        if not user or user.role != 'employee':
            bot.send_message(user_id, "У вас нет доступа к этой функции.")
            return

        try:
            data = json.loads(message.web_app_data.data)
            action_type = data.get('type')
            print(f"[{user_id}] Распарсенные данные: {data}")

            if action_type == 'send_alert':
                # Импорт здесь, чтобы избежать circular import на уровне модуля
                from handlers.alerts import send_alert_from_web_app
                send_alert_from_web_app(
                    initiator_id=user_id,
                    district=data.get('district'),
                    microdistrict=data.get('microdistrict'),
                    reason=data.get('reason'),
                )

            elif action_type == 'add_employee':
                from handlers.employee import add_employee_from_web_app
                add_employee_from_web_app(
                    initiator_id=user_id,
                    employee_id=str(data.get('employee_id')),
                )

            else:
                bot.send_message(user_id, "Неизвестное действие из Web App.")

        except json.JSONDecodeError:
            bot.send_message(user_id, "Ошибка декодирования данных из Web App.")
        except Exception as e:
            bot.send_message(user_id, f"Произошла ошибка при обработке данных: {e}")
            print(f"[{user_id}] Ошибка: {e}", exc_info=True)
