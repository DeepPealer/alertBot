import subprocess
import time
import requests
import os
import re

# ============================================================
# Автоматизация запуска AlertBot для разработки
# Скрипт запускает ngrok, обновляет .env и поднимает Docker
# ============================================================

NGROK_PATH = r".\web\ngrok.exe"
ENV_FILE = ".env"

def update_env(url):
    if not os.path.exists(ENV_FILE):
        print(f"❌ Ошибка: {ENV_FILE} не найден. Сначала создайте его из .env.example")
        return False

    try:
        with open(ENV_FILE, 'r', encoding='utf-8') as f:
            content = f.read()

        # Поиск и замена WEB_APP_URL
        if "WEB_APP_URL=" in content:
            new_content = re.sub(r'WEB_APP_URL=.*', f'WEB_APP_URL={url}', content)
        else:
            new_content = content + f"\nWEB_APP_URL={url}\n"
        
        with open(ENV_FILE, 'w', encoding='utf-8') as f:
            f.write(new_content)
        print(f"✅ .env обновлен: WEB_APP_URL={url}")
        return True
    except Exception as e:
        print(f"❌ Не удалось обновить .env: {e}")
        return False

def main():
    print("--- Подготовка окружения AlertBot ---")
    
    # 1. Запуск ngrok
    print("🚀 Запуск ngrok...")
    try:
        ngrok_proc = subprocess.Popen([NGROK_PATH, "http", "5000"], 
                                    stdout=subprocess.DEVNULL, 
                                    stderr=subprocess.DEVNULL)
    except FileNotFoundError:
        print(f"❌ Файл {NGROK_PATH} не найден! Проверьте путь.")
        return

    # 2. Ожидание и получение URL
    print("⏳ Ожидание инициализации ngrok...")
    public_url = None
    for _ in range(10): # 10 попыток с интервалом в 1 сек
        time.sleep(1)
        try:
            response = requests.get("http://localhost:4040/api/tunnels", timeout=2)
            if response.status_code == 200:
                tunnels = response.json().get('tunnels', [])
                public_url = next((t.get('public_url') for t in tunnels if t.get('proto') == 'https'), None)
                if public_url:
                    break
        except requests.exceptions.ConnectionError:
            continue

    if not public_url:
        print("❌ Не удалось получить публичный URL от ngrok. Попробуйте запустить его вручную.")
        ngrok_proc.terminate()
        return

    # 3. Обновление .env и запуск Docker
    if update_env(public_url):
        print("\n" + "="*40)
        print(f"📡 Ваш Web App доступен по адресу:")
        print(f"🔗 {public_url}")
        print("="*40 + "\n")
        
        print("📦 Запуск Docker Compose (это может занять время)...")
        try:
            # Запускаем docker-compose. Контроль передается ему.
            subprocess.run(["docker-compose", "up", "--build"], check=True)
        except KeyboardInterrupt:
            print("\n🛑 Получен сигнал остановки (Ctrl+C).")
        except subprocess.CalledProcessError as e:
            print(f"❌ Docker Compose завершился с ошибкой: {e}")
        finally:
            print("🧹 Остановка ngrok...")
            ngrok_proc.terminate()
    else:
        ngrok_proc.terminate()

if __name__ == "__main__":
    main()
