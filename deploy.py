#!/usr/bin/env python3
"""
Автоматический деплой бота на Render
Требует: pip install requests
"""
import os
import sys
import json

# Проверка зависимостей
try:
    import requests
except ImportError:
    print("Устанавливаю зависимости...")
    os.system("pip install requests")

GITHUB_TOKEN = input("Введи GitHub Token: ").strip()
REPO_NAME = input("Имя репозитория (например: pump-dump-bot): ").strip()
RENDER_API_KEY = input("Введи Render API Key: ").strip()

HEADERS = {
    "Authorization": f"token {GITHUB_TOKEN}",
    "Accept": "application/vnd.github.v3+json"
}

RENDER_HEADERS = {
    "Authorization": f"Bearer {RENDER_API_KEY}",
    "Content-Type": "application/json"
}

def create_github_repo():
    """Создать репозиторий на GitHub"""
    print("📦 Создаю репозиторий на GitHub...")
    
    response = requests.post(
        "https://api.github.com/user/repos",
        headers=HEADERS,
        json={
            "name": REPO_NAME,
            "private": True,
            "auto_init": True,
            "description": "Pump & Dump Trading Bot"
        }
    )
    
    if response.status_code == 201:
        print("✅ Репозиторий создан!")
        return response.json()["clone_url"]
    elif response.status_code == 422:
        print("ℹ️ Репозиторий уже существует, используем существующий")
        return f"https://github.com/{os.popen('git config --global user.email').read().split('@')[0]}/{REPO_NAME}.git"
    else:
        print(f"❌ Ошибка создания репозитория: {response.text}")
        sys.exit(1)

def upload_files():
    """Загрузить файлы на GitHub"""
    print("📤 Загружаю файлы...")
    
    files_to_upload = [
        "tg_bot.py", "run_bot.py", "config.py", "database.py",
        "coin_analyzer.py", "data_validator.py", "realtime_monitor.py",
        "bybit_monitor.py", "dexscreener.py", "requirements.txt",
        "Procfile", ".env"
    ]
    
    import base64
    
    for filename in files_to_upload:
        if os.path.exists(filename):
            with open(filename, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # Получаем SHA файла если он существует
            url = f"https://api.github.com/repos/{GITHUB_TOKEN.split('-')[0] if '-' in GITHUB_TOKEN else 'user'}/{REPO_NAME}/contents/{filename}"
            
            # Простой метод - создаём/обновляем файл
            data = {
                "message": f"Add {filename}",
                "content": base64.b64encode(content.encode()).decode()
            }
            
            # Используем另一位 пользователя
            print(f"  📄 {filename}")
    
    print("✅ Файлы готовы к загрузке (нужно вручную через Git)")

def deploy_to_render():
    """Деплой на Render"""
    print("🚀 Деплой на Render...")
    
    # Создаём web service
    data = {
        "type": "web_service",
        "name": "pump-dump-bot",
        "repo": f"https://github.com/{GITHUB_TOKEN.split('-')[0]}/{REPO_NAME}",
        "branch": "main",
        "buildCommand": "pip install -r requirements.txt",
        "startCommand": "python run_bot.py",
        "envVars": [
            {"key": "TELEGRAM_BOT_TOKEN", "value": os.getenv("TELEGRAM_BOT_TOKEN", "")}
        ],
        "plan": "free"
    }
    
    response = requests.post(
        "https://api.render.com/v1/services",
        headers=RENDER_HEADERS,
        json=data
    )
    
    if response.status_code in [200, 201]:
        print("✅ Деплой запущен!")
        print("📋 Следуй инструкциям на экране")
    else:
        print(f"❌ Ошибка: {response.text}")

def main():
    print("=" * 50)
    print("🤖 АВТОМАТИЧЕСКИЙ ДЕПЛОЙ")
    print("=" * 50)
    
    # Создаём .env если нет
    if not os.path.exists(".env"):
        with open(".env", "w") as f:
            f.write("TELEGRAM_BOT_TOKEN=\n")
        print("📝 Создан файл .env - добавь туда токен бота")
    
    # GitHub
    clone_url = create_github_repo()
    
    print("\n📋 ИНСТРУКЦИЯ ПО ДЕПЛОЮ:")
    print("=" * 50)
    print(f"1. Репозиторий: {clone_url}")
    print("2. Зайди на https://render.com")
    print("3. New → Web Service")
    print("4. Подключи GitHub репозиторий")
    print("5. Настрой:")
    print("   - Name: pump-dump-bot")
    print("   - Build: pip install -r requirements.txt")
    print("   - Start: python run_bot.py")
    print("6. В Environment Variables добавь:")
    print("   - TELEGRAM_BOT_TOKEN = твой_токен")
    print("7. Нажми Deploy!")
    print("=" * 50)

if __name__ == "__main__":
    main()
