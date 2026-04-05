"""Конфигурация приложения"""
import os
from dotenv import load_dotenv

load_dotenv()

# Telegram - @bybit_token_top_bot
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "8765450016:AAHUmVEBAoNEs2SMFVoaS9q-5zEg7IE-Nx8")

# Разрешённые пользователи (список ID через запятую)
ALLOWED_USERS = [
    895809930,      # основной
    7954339041,     # дополнительный
]

# Bybit API (для реальной торговли)
BYBIT_API_KEY = os.getenv("BYBIT_API_KEY", "")
BYBIT_API_SECRET = os.getenv("BYBIT_API_SECRET", "")

# Настройки мониторинга
CHECK_INTERVAL_SECONDS = int(os.getenv("CHECK_INTERVAL", "5"))
PRICE_CHECK_INTERVAL_MS = int(os.getenv("PRICE_CHECK_INTERVAL", "500"))

# Фильтры
MIN_VOLUME_24H = float(os.getenv("MIN_VOLUME_24H", "10000"))  # минимальный объём в $
MIN_LIQUIDITY = float(os.getenv("MIN_LIQUIDITY", "5000"))      # минимальная ликвидность
PRICE_CHANGE_THRESHOLD = float(os.getenv("PRICE_CHANGE_THRESHOLD", "5"))  # % изменение для алерта

# Режим
TEST_MODE = os.getenv("TEST_MODE", "true").lower() == "true"

# База данных
DB_PATH = os.getenv("DB_PATH", "pump_dump.db")
