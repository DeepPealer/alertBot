import sys
import os
from database import Session, User

def promote(telegram_id):
    session = Session()
    try:
        user = session.query(User).filter_by(telegram_id=str(telegram_id)).first()
        
        if not user:
            # Если пользователя нет в базе, создаем его сразу сотрудником
            user = User(telegram_id=str(telegram_id), role='employee')
            session.add(user)
            print(f"✅ Пользователь {telegram_id} не найден. Создан новый с ролью 'employee'.")
        else:
            # Если пользователь уже есть (например, зашел как житель), меняем роль
            user.role = 'employee'
            user.district_id = None
            user.microdistrict_id = None
            user.custom_location = None
            print(f"✅ Пользователь {telegram_id} найден. Роль изменена на 'employee'.")
        
        session.commit()
        print("🚀 Теперь вы можете использовать команду /menu в боте.")
    except Exception as e:
        print(f"❌ Ошибка: {e}")
        session.rollback()
    finally:
        session.close()

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Использование: python promote_user.py <ВАШ_TELEGRAM_ID>")
        print("Узнать свой ID можно в боте @userinfobot")
    else:
        promote(sys.argv[1])
