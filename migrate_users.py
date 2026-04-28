import json
import os
from database import Session, User, District, Microdistrict

def migrate_users():
    if not os.path.exists('user_data.json'):
        print("user_data.json not found.")
        return

    try:
        with open('user_data.json', 'r', encoding='windows-1251') as f:
            user_data = json.load(f)
    except Exception as e:
        print(f"Error reading user_data.json: {e}")
        return

    session = Session()
    
    for user_id, data in user_data.items():
        # Check if user already exists
        if session.query(User).filter_by(telegram_id=user_id).first():
            print(f"User {user_id} already exists in DB.")
            continue

        role = data.get('role')
        user = User(telegram_id=user_id, role=role)
        
        if role == 'citizen':
            district_str = data.get('district')
            if district_str:
                if district_str.startswith("Другой: "):
                    user.custom_location = district_str.replace("Другой: ", "", 1).strip()
                else:
                    parts = district_str.split(', ')
                    if len(parts) == 2:
                        d_name, m_name = parts
                        district = session.query(District).filter_by(name=d_name).first()
                        if district:
                            user.district_id = district.id
                            micro = session.query(Microdistrict).filter_by(name=m_name, district_id=district.id).first()
                            if micro:
                                user.microdistrict_id = micro.id
        
        session.add(user)
        print(f"Migrated user {user_id}")

    session.commit()
    session.close()
    print("Migration completed.")

if __name__ == "__main__":
    migrate_users()
