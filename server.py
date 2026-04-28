import os
from dotenv import load_dotenv
from flask import Flask, request, jsonify, send_from_directory
from database import Session, Report, User, District, Microdistrict
from flask_cors import CORS

load_dotenv()

app = Flask(__name__, static_folder='web')
CORS(app)

@app.route('/')
def index():
    return send_from_directory('web', 'webapp_panel.html')

@app.route('/<path:path>')
def serve_static(path):
    return send_from_directory('web', path)

@app.route('/api/reports', methods=['GET'])
def get_reports():
    session = Session()
    reports = session.query(Report).order_by(Report.created_at.desc()).all()
    result = []
    for r in reports:
        user = session.query(User).get(r.user_id)
        user_info = "Unknown"
        if user:
            if user.role == 'citizen':
                if user.custom_location:
                     user_info = f"Другой: {user.custom_location}"
                elif user.district and user.microdistrict:
                     user_info = f"{user.district.name}, {user.microdistrict.name}"
        
        result.append({
            'id': r.id,
            'description': r.description,
            'status': r.status,
            'created_at': r.created_at.strftime('%Y-%m-%d %H:%M:%S'),
            'user_info': user_info
        })
    session.close()
    return jsonify(result)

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

if __name__ == '__main__':
    port = int(os.environ.get('FLASK_PORT', 5000))
    debug = os.environ.get('FLASK_DEBUG', 'false').lower() == 'true'
    app.run(host='0.0.0.0', port=port, debug=debug)
