"""
Запуск Telegram бота с кнопками
python run_bot.py
"""
import asyncio
import sys
from loguru import logger
from tg_bot import TelegramBot
import config


# Windows-специфичный фикс для asyncio
if sys.platform == 'win32':
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


def main():
    """Запуск"""
    logger.add("logs/bot_{time}.log", rotation="1 day", level="INFO")
    
    if not config.TELEGRAM_BOT_TOKEN:
        logger.error("TELEGRAM_BOT_TOKEN not set!")
        return
    
    logger.info("Starting Telegram bot...")
    
    bot = TelegramBot(config.TELEGRAM_BOT_TOKEN)
    bot.run()
    

if __name__ == "__main__":
    main()
