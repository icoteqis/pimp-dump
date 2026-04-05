# 🚀 Деплой на Render (Бесплатно 24/7)

## Почему Render?
- ✅ Бесплатный Python хостинг
- ✅ Работает 24/7 без VPN
- ✅ Автоматически сохраняет данные
- ✅ Не нужно держать компьютер включённым

---

## Шаг 1: Загрузить код на GitHub

1. Создай новый репозиторий на GitHub
2. Загрузи все файлы проекта:
   - tg_bot.py
   - run_bot.py
   - config.py
   - coin_analyzer.py
   - data_validator.py
   - realtime_monitor.py
   - data_persistence.py
   - bybit_monitor.py
   - dexscreener.py
   - database.py
   - requirements.txt
   - Procfile
   - .env

---

## Шаг 2: Деплой на Render

1. Зарегистрируйся на https://render.com (через GitHub)

2. Нажми **"New +"** → **"Web Service"**

3. Подключи свой GitHub репозиторий

4. Настрой:
   - **Name**: pump-dump-bot
   - **Runtime**: Python
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `python run_bot.py`

5. В разделе **Environment Variables** добавь:
   - `TELEGRAM_BOT_TOKEN` = твой токен бота

6. Нажми **"Deploy"**

---

## Шаг 3: Готово! 🎉

После деплоя бот будет работать на:
```
https://pump-dump-bot.onrender.com
```

И доступен в Telegram 24/7 без VPN!

---

## Важные настройки

### Для бесплатного аккаунта Render:
- Сервис засыпает после 15 минут без активности
- Чтобы не засыпал - добавь health check

Добавь в код (опционально):
```python
# В run_bot.py после создания app
app = Application.builder()
    .token(token)
    .webhook_url("https://твой-сервис.onrender.com/webhook")
    .build()
```

---

## Управление ботом на сервере

### Перезапуск:
Зайди в Render Dashboard → твой сервис → "Deploy" → "Manual Deploy" → "Deploy latest"

### Просмотр логов:
Render Dashboard → твой сервис → "Logs"

---

## Структура файлов для GitHub

```
pump-dump-bot/
├── tg_bot.py
├── run_bot.py
├── config.py
├── coin_analyzer.py
├── data_validator.py
├── realtime_monitor.py
├── data_persistence.py
├── bybit_monitor.py
├── dexscreener.py
├── database.py
├── requirements.txt
├── Procfile
├── .env
└── README.md
```
