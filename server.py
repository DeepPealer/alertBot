import os
from dotenv import load_dotenv
from flask import Flask, request, jsonify, send_from_directory
from database import Session, Report, User, District, Microdistrict
from flask_cors import CORS

load_dotenv()

app = Flask(__name__, static_folder='web')
CORS(app)

# Приблизительные координаты центров районов Гомеля
# Используются для GIS-карты когда у заявки нет точных координат
DISTRICT_COORDS = {
    "Центральный":      (52.4345, 31.0136),
    "Советский":        (52.4234, 31.0456),
    "Железнодорожный":  (52.4078, 30.9876),
    "Новобелицкий":     (52.3912, 31.0234),
}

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
        session.commit()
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

        # Если координаты не заданы явно — берём центр района
        if lat is None or lon is None:
            if user and user.district:
                coords = DISTRICT_COORDS.get(user.district.name)
                if coords:
                    # Небольшой случайный сдвиг чтобы точки не накладывались
                    import random
                    lat = coords[0] + random.uniform(-0.005, 0.005)
                    lon = coords[1] + random.uniform(-0.005, 0.005)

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

if __name__ == '__main__':
    port = int(os.environ.get('FLASK_PORT', 5000))
    debug = os.environ.get('FLASK_DEBUG', 'false').lower() == 'true'
    app.run(host='0.0.0.0', port=port, debug=debug)
