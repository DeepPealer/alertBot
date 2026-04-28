from sqlalchemy import text
from database import engine

def update_schema():
    try:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE reports ADD COLUMN cluster_id INTEGER;"))
        print("✅ Колонка cluster_id успешно добавлена в таблицу reports!")
    except Exception as e:
        if "already exists" in str(e) or "уже существует" in str(e):
            print("✅ Колонка cluster_id уже существует. Всё в порядке!")
        else:
            print(f"❌ Ошибка: {e}")

if __name__ == "__main__":
    update_schema()
