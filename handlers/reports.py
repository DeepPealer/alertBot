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

    # ── Начало подачи заявки (Новое меню и старая Inline-кнопка) ─────────────
    @bot.message_handler(func=lambda message: message.text == '🚨 Сообщить об аварии')
    def report_incident_text(message):
        _start_incident_report(message.chat.id)

    @bot.callback_query_handler(func=lambda call: call.data == 'report_incident')
    def report_incident_call(call):
        bot.answer_callback_query(call.id)
        _start_incident_report(call.message.chat.id)

    def _start_incident_report(chat_id):
        msg = _bot.send_message(
            chat_id,
            "✍️ **Пожалуйста, опишите проблему:**\n\n_Например: Нет света на ул. Лермонтова, 10, искрит щиток._",
            parse_mode="Markdown"
        )
        _bot.register_next_step_handler(msg, _process_incident_report)

    # ── Мои заявки (Просмотр статуса) ────────────────────────────────────────
    @bot.message_handler(func=lambda message: message.text == '📋 Мои заявки')
    def my_reports(message):
        user_id = str(message.chat.id)
        session = Session()
        user = session.query(User).filter_by(telegram_id=user_id).first()

        if user and user.role == 'citizen':
            # Получаем последние 5 заявок
            reports = session.query(Report).filter_by(user_id=user.id).order_by(Report.id.desc()).limit(5).all()
            
            if not reports:
                _bot.send_message(user_id, "📭 У вас пока нет поданных заявок.")
            else:
                text = "📋 **Ваши последние заявки:**\n\n"
                status_dict = {'new': '⚪️ Новая', 'in_work': '🛠 В работе', 'resolved': '✅ Решено'}
                
                for r in reports:
                    st = status_dict.get(r.status, r.status)
                    date_str = r.created_at.strftime('%d.%m %H:%M')
                    text += f"🔹 **Заявка #{r.id}** ({date_str})\n"
                    text += f"**Статус:** {st}\n"
                    text += f"**Описание:** {r.description}\n\n"
                
                _bot.send_message(user_id, text, parse_mode="Markdown")
        else:
            _bot.send_message(user_id, "Кажется, мы вас не узнали. Пожалуйста, отправьте /start")
        
        session.close()

    # ── Обработка оценок (Rating System) ────────────────────────────────────
    @bot.callback_query_handler(func=lambda call: call.data.startswith('rate_'))
    def handle_rating(call):
        # format: rate_REPORTID_STARS
        try:
            _, report_id, stars = call.data.split('_')
            session = Session()
            report = session.query(Report).get(int(report_id))
            if report:
                report.rating = int(stars)
                session.commit()
                bot.answer_callback_query(call.id, "Спасибо за оценку!")
                bot.edit_message_text(
                    chat_id=call.message.chat.id,
                    message_id=call.message.message_id,
                    text=f"✅ Спасибо! Вы поставили оценку: {'⭐' * int(stars)}"
                )
            session.close()
        except Exception as e:
            print(f"Rating error: {e}")
            bot.answer_callback_query(call.id, "Ошибка сохранения оценки")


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

        # ── Умная приоритизация (Smart Labeling) ──────────────────────────
        # Поиск ключевых слов для автоматического назначения высокого приоритета
        priority = 'normal'
        critical_keywords = ['искр', 'пожар', 'дым', 'болница', 'больниц', 'детский сад', 'школ', 'реанимац', 'взрыв', 'горит']
        desc_lower = description.lower()
        if any(kw in desc_lower for kw in critical_keywords):
            priority = 'critical'

        report = Report(user_id=user.id, description=description, status='new', lat=lat, lon=lon, priority=priority)
        session.add(report)
        session.commit()
        
        # Запускаем пересчёт кластеров (дедупликацию)
        recalculate_clusters(session)

        _bot.send_message(user_id, "✅ **Ваша заявка принята!**\n\nДиспетчер уже получил уведомление. Вы можете отслеживать её статус в разделе «📋 Мои заявки».", parse_mode="Markdown")
    else:
        _bot.send_message(user_id, "Кажется, мы вас не узнали. Пожалуйста, отправьте /start")

    session.close()
