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
    "Советский":        (52.4234, 30.9856), # Немного сместил центр левее
    "Железнодорожный":  (52.4578, 30.9876), # Сместил севернее
    "Новобелицкий":     (52.3812, 31.0334), # Южнее
}

# Координаты микрорайонов Гомеля
MICRODISTRICT_COORDS = {
    # Центральный
    "Старый аэродром": (52.449, 31.002), "Мельников луг": (52.455, 31.020),
    "16": (52.460, 31.025), "17": (52.465, 31.030), "Приозёрный": (52.450, 31.010),
    "18": (52.470, 31.035), "19": (52.475, 31.040), "Клёнковский": (52.472, 31.048),
    "20": (52.478, 31.050), "20а": (52.480, 31.055), "21": (52.485, 31.060),
    "22": (52.490, 31.065), "Старая Волотова": (52.468, 31.052), "Набережный": (52.440, 31.015),

    # Советский
    "Любенский": (52.410, 30.970), "5": (52.415, 30.965), "5а": (52.418, 30.960),
    "Западный": (52.425, 30.950), "45": (52.430, 30.940), "Молодёжный": (52.420, 30.955),
    "50": (52.410, 30.940), "Речицкий": (52.415, 30.930), "51": (52.405, 30.925),
    "Солнечный": (52.400, 30.935), "52": (52.395, 30.920), "Давыдовка": (52.390, 30.915),
    "53": (52.385, 30.910), "Шведская горка": (52.405, 30.960), "Монастырёк": (52.415, 30.985),
    "Спутник Мира": (52.425, 30.975), "Фестивальный": (52.435, 30.965), "Медгородок": (52.400, 30.945),

    # Железнодорожный
    "Волотова": (52.460, 30.990), "11": (52.465, 30.985), "12": (52.470, 30.980),
    "13": (52.475, 30.975), "Сельмаш": (52.450, 30.950), "Костюковка": (52.535, 30.915),
    "Красный Октябрь": (52.440, 30.970), "Новая Жизнь": (52.460, 30.960), "Прудок": (52.470, 31.005),
    "Старая Мильча": (52.445, 30.930), "Новая Мильча": (52.450, 30.920), "Нижнее Брилёво": (52.430, 30.910),

    # Новобелицкий
    "15": (52.385, 31.030), "35": (52.380, 31.035), "Хутор": (52.370, 31.045),
    "94": (52.365, 31.050), "96": (52.360, 31.055), "Кристалл": (52.375, 31.025),
    "97": (52.355, 31.060), "Южный": (52.380, 31.010), "104": (52.350, 31.065),
    "Чапаево": (52.390, 31.040), "Якубовка": (52.405, 31.020), "Романовичи": (52.395, 31.080),
    "Мостище": (52.410, 31.050), "Химы": (52.420, 31.060),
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

        # Если координаты не заданы явно — ищем микрорайон, затем район
        if lat is None or lon is None:
            if user:
                coords = None
                # Сначала пытаемся найти точные координаты микрорайона
                if user.microdistrict:
                    coords = MICRODISTRICT_COORDS.get(user.microdistrict.name)
                
                # Если микрорайона нет, берём центр района
                if not coords and user.district:
                    coords = DISTRICT_COORDS.get(user.district.name)

                if coords:
                    # Очень маленький сдвиг, просто чтобы маркеры в одном доме не перекрывали друг друга
                    import random
                    lat = coords[0] + random.uniform(-0.001, 0.001)
                    lon = coords[1] + random.uniform(-0.001, 0.001)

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
