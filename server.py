import os
import csv
import io
from dotenv import load_dotenv
from flask import Flask, request, jsonify, send_from_directory, Response
from database import Session, Report, User, District, Microdistrict, PlannedOutage
from flask_cors import CORS
from utils.geo import get_coordinates
import telebot
from datetime import datetime
from apscheduler.schedulers.background import BackgroundScheduler

load_dotenv()

app = Flask(__name__, static_folder='web')
CORS(app)

bot = telebot.TeleBot(os.environ.get('BOT_TOKEN'))
scheduler = BackgroundScheduler()

def broadcast_outage(outage_id):
    session = Session()
    outage = session.query(PlannedOutage).get(outage_id)
    if not outage or outage.is_sent:
        session.close()
        return

    users = session.query(User).filter_by(role='citizen', district_id=outage.district_id).all()
    for user in users:
        try:
            bot.send_message(user.telegram_id, f"⚠️ **ПЛАНОВОЕ ОТКЛЮЧЕНИЕ:**\n{outage.description}", parse_mode="Markdown")
        except Exception as e:
            print(f"Failed to send to {user.telegram_id}: {e}")
            
    outage.is_sent = 1
    session.commit()
    session.close()

def schedule_pending_outages():
    session = Session()
    pending = session.query(PlannedOutage).filter_by(is_sent=0).all()
    now = datetime.utcnow()
    for p in pending:
        if p.scheduled_for <= now:
            # Сразу рассылаем, если время пришло или прошло
            broadcast_outage(p.id)
        else:
            scheduler.add_job(broadcast_outage, 'date', run_date=p.scheduled_for, args=[p.id], id=f'outage_{p.id}', replace_existing=True)
    session.close()

scheduler.start()
schedule_pending_outages()

@app.route('/')
def index():
    return send_from_directory('web', 'webapp_panel.html')

@app.route('/<path:path>')
def serve_static(path):
    return send_from_directory('web', path)

# ── API: список заявок ────────────────────────────────────────────────────────
@app.route('/api/reports', methods=['GET'])
def get_reports():
    session = Session()
    reports = session.query(Report).order_by(Report.created_at.desc()).all()
    result = []
    for r in reports:
        user = session.query(User).get(r.user_id)
        user_info = "Unknown"
        district_name = None
        if user:
            if user.role == 'citizen':
                if user.custom_location:
                    user_info = f"Другой: {user.custom_location}"
                elif user.district and user.microdistrict:
                    district_name = user.district.name
                    user_info = f"{user.district.name}, {user.microdistrict.name}"

        result.append({
            'id': r.id,
            'description': r.description,
            'status': r.status,
            'created_at': r.created_at.strftime('%Y-%m-%d %H:%M:%S'),
            'user_info': user_info,
            'district': district_name,
            'lat': r.lat,
            'lon': r.lon,
            'cluster_id': r.cluster_id,
            'priority': r.priority,
            'rating': r.rating
        })
    session.close()
    return jsonify(result)

# ── API: обновление статуса ───────────────────────────────────────────────────
@app.route('/api/reports/<int:report_id>/status', methods=['POST'])
def update_report_status(report_id):
    data = request.json
    new_status = data.get('status')

    session = Session()
    report = session.query(Report).get(report_id)
    if report:
        report.status = new_status
        if new_status == 'resolved':
            from datetime import datetime
            report.resolved_at = datetime.utcnow()
            
        session.commit()
        
        # ── Уведомление пользователя о смене статуса ──────────────────────
        try:
            user = session.query(User).get(report.user_id)
            if user and user.telegram_id:
                status_texts = {
                    'in_work': "🛠 **Ваша заявка принята в работу!**\nСпециалисты уже занимаются устранением проблемы.",
                    'resolved': "✅ **Ваша заявка выполнена!**\nПроблема должна быть устранена."
                }
                msg_text = status_texts.get(new_status)
                if msg_text:
                    bot.send_message(user.telegram_id, msg_text, parse_mode="Markdown")
                
                # Если заявка решена — просим оценку
                if new_status == 'resolved':
                    from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
                    markup = InlineKeyboardMarkup()
                    btns = [InlineKeyboardButton(str(i), callback_data=f"rate_{report.id}_{i}") for i in range(1, 6)]
                    markup.add(*btns)
                    bot.send_message(
                        user.telegram_id, 
                        "⭐ Пожалуйста, оцените качество выполнения заявки:", 
                        reply_markup=markup
                    )
        except Exception as e:
            print(f"Error notifying user: {e}")

        session.close()
        return jsonify({'success': True})

    session.close()
    return jsonify({'success': False, 'error': 'Report not found'}), 404

# ── API: GeoJSON для карты ────────────────────────────────────────────────────
@app.route('/api/reports/geo', methods=['GET'])
def get_reports_geo():
    """Возвращает заявки в формате GeoJSON для Leaflet.js карты."""
    session = Session()
    reports = session.query(Report).filter(Report.status != 'resolved').all()

    features = []
    for r in reports:
        user = session.query(User).get(r.user_id)
        lat, lon = r.lat, r.lon

        # Если координаты не заданы явно — ищем микрорайон, затем район
        if lat is None or lon is None:
            if user:
                district_name_search = user.district.name if user.district else None
                micro_name_search = user.microdistrict.name if user.microdistrict else None
                lat, lon = get_coordinates(district_name_search, micro_name_search)

        if lat is None or lon is None:
            continue  # Пропускаем заявки без геоданных

        district_name = user.district.name if user and user.district else "Неизвестно"
        user_info = "Unknown"
        if user:
            if user.custom_location:
                user_info = f"Другой: {user.custom_location}"
            elif user.district and user.microdistrict:
                user_info = f"{user.district.name}, {user.microdistrict.name}"

        features.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [lon, lat]},
            "properties": {
                "id": r.id,
                "description": r.description,
                "status": r.status,
                "created_at": r.created_at.strftime('%Y-%m-%d %H:%M'),
                "user_info": user_info,
                "district": district_name,
                "cluster_id": r.cluster_id
            }
        })

    session.close()
    return jsonify({"type": "FeatureCollection", "features": features})

# ── API: статистика для дашборда ──────────────────────────────────────────────
@app.route('/api/stats', methods=['GET'])
def get_stats():
    session = Session()
    total = session.query(Report).count()
    new = session.query(Report).filter_by(status='new').count()
    in_work = session.query(Report).filter_by(status='in_work').count()
    resolved = session.query(Report).filter_by(status='resolved').count()
    session.close()
    return jsonify({'total': total, 'new': new, 'in_work': in_work, 'resolved': resolved})

# ── API: Расширенная аналитика для графиков ──────────────────────────────────
@app.route('/api/analytics', methods=['GET'])
def get_analytics():
    session = Session()
    reports = session.query(Report).all()
    
    by_status = {'new': 0, 'in_work': 0, 'resolved': 0}
    by_district = {}
    by_priority = {'low': 0, 'normal': 0, 'critical': 0}
    
    ratings_by_district = {} # {dist_name: [ratings]}
    all_ratings = []

    for r in reports:
        # Считаем статусы
        if r.status in by_status:
            by_status[r.status] += 1
            
        # Считаем приоритеты
        if r.priority in by_priority:
            by_priority[r.priority] += 1
            
        # Считаем районы и оценки
        user = session.query(User).get(r.user_id)
        d_name = "Неизвестно"
        if user and user.district:
            d_name = user.district.name
        elif user and user.custom_location:
            d_name = "Другое"
            
        by_district[d_name] = by_district.get(d_name, 0) + 1
        
        if r.rating:
            all_ratings.append(r.rating)
            if d_name not in ratings_by_district:
                ratings_by_district[d_name] = []
            ratings_by_district[d_name].append(r.rating)

    # Вычисляем средние оценки
    avg_total = round(sum(all_ratings) / len(all_ratings), 2) if all_ratings else 0
    avg_by_district = {}
    for d, ratings in ratings_by_district.items():
        avg_by_district[d] = round(sum(ratings) / len(ratings), 2)

    session.close()
    return jsonify({
        'by_status': by_status,
        'by_district': by_district,
        'by_priority': by_priority,
        'avg_rating_total': avg_total,
        'avg_rating_by_district': avg_by_district
    })

# ── API: Экспорт в CSV ────────────────────────────────────────────────────────
@app.route('/api/export', methods=['GET'])
def export_csv():
    session = Session()
    reports = session.query(Report).all()
    
    # Используем StringIO как in-memory file
    output = io.StringIO()
    writer = csv.writer(output, delimiter=';', dialect='excel')
    # Пишем заголовок
    writer.writerow(['ID', 'Дата', 'Статус', 'Описание', 'Район', 'Микрорайон', 'Доп. инфо', 'ID Кластера', 'Время решения'])
    
    for r in reports:
        user = session.query(User).get(r.user_id)
        district_name = user.district.name if user and user.district else ""
        micro_name = user.microdistrict.name if user and user.microdistrict else ""
        custom_loc = user.custom_location if user else ""
        date_str = r.created_at.strftime('%Y-%m-%d %H:%M:%S')
        
        status_ru = {'new': 'Новая', 'in_work': 'В работе', 'resolved': 'Решено'}.get(r.status, r.status)
        
        # Вычисляем время решения
        resolution_time = ""
        if r.resolved_at and r.created_at:
            delta = r.resolved_at - r.created_at
            # Округляем до минут
            minutes = int(delta.total_seconds() // 60)
            hours = minutes // 60
            mins = minutes % 60
            resolution_time = f"{hours} ч {mins} мин"
            
        writer.writerow([
            r.id, 
            date_str, 
            status_ru, 
            r.description, 
            district_name, 
            micro_name, 
            custom_loc,
            r.cluster_id if r.cluster_id else "",
            resolution_time
        ])
        
    session.close()
    
    # Оборачиваем в Response с правильными заголовками для скачивания (UTF-8 с BOM для Excel)
    csv_data = '\ufeff' + output.getvalue()
    return Response(
        csv_data,
        mimetype="text/csv",
        headers={"Content-disposition": "attachment; filename=reports_export.csv"}
    )

# ── API: Справочник районов ──────────────────────────────────────────────────
@app.route('/api/districts', methods=['GET'])
def get_districts():
    session = Session()
    districts = session.query(District).all()
    result = [{"id": d.id, "name": d.name} for d in districts]
    session.close()
    return jsonify(result)

# ── API: Создание планового отключения ───────────────────────────────────────
@app.route('/api/planned_outages', methods=['POST'])
def create_planned_outage():
    data = request.json
    district_id = data.get('district_id')
    description = data.get('description')
    scheduled_for_str = data.get('scheduled_for')
    
    if not all([district_id, description, scheduled_for_str]):
        return jsonify({'success': False, 'error': 'Missing fields'}), 400
        
    try:
        scheduled_for = datetime.fromisoformat(scheduled_for_str.replace('Z', '+00:00'))
        # Переводим в naive utc для базы
        scheduled_for = scheduled_for.replace(tzinfo=None)
    except Exception as e:
        return jsonify({'success': False, 'error': 'Invalid date format'}), 400

    session = Session()
    outage = PlannedOutage(district_id=district_id, description=description, scheduled_for=scheduled_for)
    session.add(outage)
    session.commit()
    
    # Добавляем задачу в планировщик
    now = datetime.utcnow()
    if scheduled_for <= now:
        broadcast_outage(outage.id)
    else:
        scheduler.add_job(broadcast_outage, 'date', run_date=scheduled_for, args=[outage.id], id=f'outage_{outage.id}')
        
    session.close()
    return jsonify({'success': True})

if __name__ == '__main__':
    port = int(os.environ.get('FLASK_PORT', 5000))
    debug = os.environ.get('FLASK_DEBUG', 'false').lower() == 'true'
    app.run(host='0.0.0.0', port=port, debug=debug)
