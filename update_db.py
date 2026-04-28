from sqlalchemy import text
from database import engine

def update_schema():
    try:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE reports ADD COLUMN lat FLOAT;"))
            conn.execute(text("ALTER TABLE reports ADD COLUMN lon FLOAT;"))
        print("✅ Колонки lat и lon успешно добавлены в таблицу reports!")
    except Exception as e:
        if "already exists" in str(e) or "уже существует" in str(e):
            print("✅ Колонки уже существуют. Всё в порядке!")
        else:
            print(f"❌ Ошибка: {e}")

if __name__ == "__main__":
    update_schema()
