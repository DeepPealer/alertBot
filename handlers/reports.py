"""
handlers/reports.py
Обработка заявок от жителей (граждан).
"""
import telebot
from database import Session, User, Report
from utils.geo import get_coordinates, recalculate_clusters

_bot: telebot.TeleBot = None


def register(bot: telebot.TeleBot):
    """Регистрирует хэндлеры модуля в экземпляре бота."""
    global _bot
    _bot = bot

    # ── Начало подачи заявки ─────────────────────────────────────────────────
    @bot.callback_query_handler(func=lambda call: call.data == 'report_incident')
    def report_incident_start(call):
        bot.send_message(
            call.message.chat.id,
            "Опишите проблему (например: 'Нет света на ул. Советской, 5'):",
        )
        bot.register_next_step_handler(call.message, _process_incident_report)


# ── Приватные next_step хэндлеры ─────────────────────────────────────────────

def _process_incident_report(message):
    user_id = str(message.chat.id)
    description = message.text.strip()

    session = Session()
    user = session.query(User).filter_by(telegram_id=user_id).first()

    if user:
        # Пытаемся получить координаты по микрорайону или району
        lat, lon = None, None
        if user.district:
            district_name = user.district.name
            micro_name = user.microdistrict.name if user.microdistrict else None
            lat, lon = get_coordinates(district_name, micro_name)

        report = Report(user_id=user.id, description=description, status='new', lat=lat, lon=lon)
        session.add(report)
        session.commit()
        
        # Запускаем пересчёт кластеров (дедупликацию)
        recalculate_clusters(session)

        _bot.send_message(user_id, "✅ Ваша заявка принята! Мы передадим её диспетчеру.")
    else:
        _bot.send_message(user_id, "Ошибка: Пользователь не найден.")

    session.close()
