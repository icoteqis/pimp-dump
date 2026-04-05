"""
Telegram бот с кнопками и Bybit интеграцией
@bybit_token_top_bot
"""
import asyncio
import aiohttp
import threading
import time
from typing import Dict, Optional, List
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler, 
    MessageHandler, filters, ContextTypes
)
from loguru import logger
import config
from bybit_monitor import BybitMonitor
from dexscreener import DexScreenerAnalyzer
from coin_analyzer import CoinAnalyzer
from data_validator import DataValidator
from realtime_monitor import RealTimeMonitor
from database import db


# Состояния
WAITING_API_KEY, WAITING_API_SECRET = 1, 2

DEFAULT_BALANCE = 1000.0
_trend_cache: Dict[str, Dict] = {}


class TelegramBot:
    def __init__(self, token: str):
        self.token = token
        self.app: Optional[Application] = None
        self.monitor = BybitMonitor()
        self._monitoring_active = False
        
    def get_main_keyboard(self) -> InlineKeyboardMarkup:
        keyboard = [
            [InlineKeyboardButton("🔍 Начать анализ" if not self._monitoring_active else "⏹ Закончить анализ", 
                                  callback_data="toggle_monitoring")],
            [InlineKeyboardButton("📊 Топ монет", callback_data="top_coins")],
            [InlineKeyboardButton("💰 Баланс", callback_data="balance")],
            [InlineKeyboardButton("📈 Сделки", callback_data="trades")],
            [InlineKeyboardButton("⚙️ Настройки API", callback_data="settings")],
        ]
        return InlineKeyboardMarkup(keyboard)
    
    async def start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        user_id = update.effective_user.id
        
        if user_id not in config.ALLOWED_USERS:
            await update.message.reply_text(
                "⛔ <b>Доступ запрещён</b>\n\n"
                "Этот бот приватный.\n"
                "Ваш ID: " + str(user_id),
                parse_mode="HTML"
            )
            return
        
        # Инициализируем пользователя в БД
        db.create_user(user_id)
        
        await update.message.reply_text(
            "🤖 <b>Bybit Token Top Bot</b>\n\n"
            "Мониторинг токенов с анализом\n\n"
            "Выберите действие:",
            reply_markup=self.get_main_keyboard(),
            parse_mode="HTML"
        )
        
        # Запускаем мониторинг позиций для этого пользователя
        asyncio.create_task(self.restore_position_monitors(user_id))
    
    async def restore_position_monitors(self, user_id: int):
        """Восстановить мониторинг позиций после перезапуска"""
        positions = db.get_open_positions(user_id)
        
        for pos in positions:
            if pos.get("status") == "OPEN":
                asyncio.create_task(self.monitor_single_position(user_id, pos))
                logger.info(f"Restored monitor for {pos['symbol']}")
    
    async def button_handler(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        query = update.callback_query
        await query.answer()
        
        user_id = update.effective_user.id
        data = query.data
        
        if data == "toggle_monitoring":
            await self.toggle_monitoring(query, user_id)
        elif data == "top_coins":
            await self.show_top_coins(query)
        elif data.startswith("analyze_"):
            symbol = data.replace("analyze_", "")
            await self.analyze_single_coin(query, symbol)
        elif data.startswith("trade_long_"):
            symbol = data.replace("trade_long_", "")
            await self.show_trade_options(query, symbol, "LONG")
        elif data.startswith("trade_short_"):
            symbol = data.replace("trade_short_", "")
            await self.show_trade_options(query, symbol, "SHORT")
        elif data.startswith("select_leverage_"):
            parts = data.split("_")
            leverage = int(parts[2])
            symbol = parts[3]
            direction = parts[4]
            await self.execute_trade(query, symbol, direction, leverage)
        elif data.startswith("stake_"):
            parts = data.split("_")
            amount = float(parts[1])
            symbol = parts[2]
            direction = parts[3]
            leverage = int(parts[4])
            await self.process_stake(query, amount, symbol, direction, leverage)
        elif data.startswith("custom_stake_"):
            parts = data.split("_")
            symbol = parts[2]
            direction = parts[3]
            leverage = int(parts[4])
            await self.request_custom_stake(query, symbol, direction, leverage)
        elif data.startswith("close_pos_"):
            position_id = int(data.replace("close_pos_", ""))
            await self.close_position(query, user_id, position_id)
        elif data == "balance":
            await self.show_balance(query, user_id)
        elif data == "trades":
            await self.show_trades(query, user_id)
        elif data == "settings":
            await self.show_settings(query, user_id)
        elif data == "bind_api":
            await query.edit_message_text(
                "🔐 <b>Привязка API</b>\n\n"
                "Введите ваш <b>API Key</b>:",
                parse_mode="HTML"
            )
            context.user_data["api_state"] = WAITING_API_KEY
        elif data == "unbind_api":
            await self.unbind_api(query, user_id)
        elif data == "back_menu":
            await query.edit_message_text(
                "🤖 <b>Bybit Token Top Bot</b>\n\n"
                "Выберите действие:",
                reply_markup=self.get_main_keyboard(),
                parse_mode="HTML"
            )
    
    async def toggle_monitoring(self, query, user_id: int):
        user_data = db.get_user(user_id)
        monitoring = user_data.get("monitoring", 0) if user_data else 0
        new_monitoring = 1 - monitoring
        
        db.update_user_balance(user_id, user_data.get("balance", DEFAULT_BALANCE))  # just to trigger update
        
        with db.lock:
            conn = sqlite3.connect(db.db_file, check_same_thread=False)
            cursor = conn.cursor()
            cursor.execute("UPDATE users SET monitoring = ? WHERE user_id = ?", (new_monitoring, user_id))
            conn.commit()
            conn.close()
        
        self._monitoring_active = bool(new_monitoring)
        
        status = "✅ <b>Мониторинг ВКЛ</b>" if self._monitoring_active else "⏹ <b>Мониторинг ВЫКЛ</b>"
        
        await query.edit_message_text(
            f"{status}\n\nПроверка каждые 5 секунд...",
            reply_markup=self.get_main_keyboard(),
            parse_mode="HTML"
        )
        
        if self._monitoring_active:
            asyncio.create_task(self.run_realtime_monitoring(user_id))
    
    async def run_realtime_monitoring(self, user_id: int):
        from telegram_bot import TelegramNotifier
        
        monitor = RealTimeMonitor()
        
        async def send_alert(alert):
            try:
                notifier = TelegramNotifier(config.TELEGRAM_BOT_TOKEN, str(user_id))
                text = monitor.format_alert(alert)
                await notifier.send_message(text)
            except Exception as e:
                logger.error(f"Alert error: {e}")
        
        monitor.set_alert_callback(send_alert)
        
        async with monitor:
            await monitor.monitor_loop(interval_seconds=5)
    
    async def show_top_coins(self, query):
        await query.edit_message_text("⏳ Загружаю топ монет...")
        
        async with self.monitor:
            gainers = await self.monitor.get_top_gainers()
            losers = await self.monitor.get_top_losers()
        
        gainers_parsed = [self.monitor.parse_ticker_data(t) for t in gainers[:10]]
        losers_parsed = [self.monitor.parse_ticker_data(t) for t in losers[:10]]
        
        text = "🔥 <b>TOP 10 GAINERS</b>\n\n"
        
        for i, g in enumerate(gainers_parsed, 1):
            text += f"{i}. <b>{g['symbol']}</b>\n"
            text += f"   💵 ${g['price']:.6f} | {g['price_24h_change_pct']:+.2f}%\n"
            text += f"   📊 Vol: ${g['volume_24h']/1000:.1f}K\n\n"
        
        text += "━━━━━━━━━━━━━━━━━━━━━━\n"
        text += "🔻 <b>TOP 10 LOSERS</b>\n\n"
        
        for i, l in enumerate(losers_parsed, 1):
            text += f"{i}. <b>{l['symbol']}</b> | {l['price_24h_change_pct']:+.2f}%\n"
        
        keyboard = []
        
        for g in gainers_parsed[:5]:
            keyboard.append([
                InlineKeyboardButton(f"📈 {g['symbol'].replace('USDT', '')}", callback_data=f"analyze_{g['symbol']}")
            ])
        
        for l in losers_parsed[:5]:
            keyboard.append([
                InlineKeyboardButton(f"📉 {l['symbol'].replace('USDT', '')}", callback_data=f"analyze_{l['symbol']}")
            ])
        
        keyboard.append([InlineKeyboardButton("🔄 Обновить", callback_data="top_coins")])
        keyboard.append([InlineKeyboardButton("🔙 Назад", callback_data="back_menu")])
        
        await query.edit_message_text(
            text,
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML"
        )
    
    async def analyze_single_coin(self, query, symbol: str):
        await query.edit_message_text(f"⏳ Анализирую {symbol}...")
        
        validator = DataValidator()
        async with validator:
            real_data = await validator.get_bybit_price(symbol)
        
        if not real_data:
            await query.edit_message_text(
                f"❌ Не удалось получить данные по {symbol}",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("🔙 К топу", callback_data="top_coins")]
                ])
            )
            return
        
        coin_data = {
            "symbol": symbol,
            "price": real_data["price"],
            "price_24h_change_pct": real_data["price_change_24h"],
            "volume_24h": real_data["volume_24h"],
            "high_24h": real_data["high_24h"],
            "low_24h": real_data["low_24h"],
            "open_interest": real_data.get("open_interest", 0),
            "turnover_24h": real_data.get("turnover_24h", 0)
        }
        
        analyzer = CoinAnalyzer()
        async with analyzer:
            analysis = await analyzer.analyze_coin(symbol, coin_data)
            text = analyzer.format_analysis(analysis)
            text += "\n\n✅ Данные подтверждены через Bybit API"
        
        signal = analysis.get('final_signal', 'NEUTRAL')
        confidence = analysis.get('confidence', 0)
        
        if signal == "LONG":
            long_rec = f"✅ РЕКОМЕНДУЮ ({confidence}% уверенность)"
            short_rec = "⚠️ Против тренда"
        elif signal == "SHORT":
            long_rec = "⚠️ Против тренда"
            short_rec = f"✅ РЕКОМЕНДУЮ ({confidence}% уверенность)"
        else:
            long_rec = "⚪ Нейтрально"
            short_rec = "⚪ Нейтрально"
        
        keyboard = [
            [
                InlineKeyboardButton(f"🟢 LONG — {long_rec}", callback_data=f"trade_long_{symbol}"),
                InlineKeyboardButton(f"🔴 SHORT — {short_rec}", callback_data=f"trade_short_{symbol}")
            ],
            [InlineKeyboardButton("🔄 Обновить", callback_data=f"analyze_{symbol}")],
            [InlineKeyboardButton("🔙 К топу", callback_data="top_coins")]
        ]
        
        await query.edit_message_text(
            text,
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML"
        )
    
    async def show_trade_options(self, query, symbol: str, direction: str):
        user_id = query.from_user.id
        user_data = db.get_user(user_id)
        balance = user_data.get("balance", DEFAULT_BALANCE) if user_data else DEFAULT_BALANCE
        
        validator = DataValidator()
        async with validator:
            real_data = await validator.get_bybit_price(symbol)
        
        if not real_data:
            await query.edit_message_text(f"❌ Ошибка получения данных", parse_mode="HTML")
            return
        
        price = real_data["price"]
        
        analyzer = CoinAnalyzer()
        async with analyzer:
            coin_data = {
                "symbol": symbol,
                "price": price,
                "price_24h_change_pct": real_data["price_change_24h"],
                "volume_24h": real_data["volume_24h"],
                "high_24h": real_data["high_24h"],
                "low_24h": real_data["low_24h"],
                "open_interest": real_data.get("open_interest", 0),
                "turnover_24h": real_data.get("turnover_24h", 0)
            }
            analysis = await analyzer.analyze_coin(symbol, coin_data)
        
        signal = analysis.get('final_signal', 'NEUTRAL')
        confidence = analysis.get('confidence', 0)
        leverage_data = analysis.get('target', {}).get('leverage_data', [])
        
        emoji = "🟢" if direction == "LONG" else "🔴"
        
        text = f"""
{emoji} <b>{direction} ПОЗИЦИЯ</b>

<b>Монета:</b> {symbol}
<b>Цена входа:</b> ${price:.8f}
<b>Ваш баланс:</b> {balance:.2f} USDT

<b>📊 Рекомендации по плечу:</b>
"""
        
        recommended_lev = 2
        for ld in leverage_data:
            rec_marker = ""
            if signal == direction and ld['leverage'] <= 5:
                rec_marker = " ⭐"
                if ld['risk'] == 'LOW':
                    recommended_lev = ld['leverage']
            text += f"\n{ld['leverage']}x: TP ${ld['tp_1x']:.8f} (+{ld['profit_1x_pct']:.1f}%){rec_marker}"
        
        if signal == direction:
            text += f"\n\n✅ Сигнал {direction} подтверждён ({confidence}% уверенность)"
            text += f"\n💡 Рекомендую: {recommended_lev}x плечо"
        else:
            text += f"\n\n⚠️ Внимание: Анализ рекомендует {signal}"
        
        keyboard = []
        for ld in leverage_data:
            lev = ld['leverage']
            rec = " ⭐" if (signal == direction and lev <= 5) else ""
            keyboard.append([
                InlineKeyboardButton(f"{lev}x плечо{rec}", callback_data=f"select_leverage_{lev}_{symbol}_{direction}")
            ])
        
        keyboard.append([InlineKeyboardButton("❌ Отмена", callback_data=f"analyze_{symbol}")])
        
        await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="HTML")
    
    async def execute_trade(self, query, symbol: str, direction: str, leverage: int):
        user_id = query.from_user.id
        user_data = db.get_user(user_id)
        balance = user_data.get("balance", DEFAULT_BALANCE) if user_data else DEFAULT_BALANCE
        
        validator = DataValidator()
        async with validator:
            real_data = await validator.get_bybit_price(symbol)
        
        if not real_data:
            await query.answer("❌ Ошибка")
            return
        
        price = real_data["price"]
        high_24h = real_data["high_24h"]
        low_24h = real_data["low_24h"]
        
        if direction == "LONG":
            sl_distance = (high_24h - low_24h) * 0.15
            stop_loss = max(price - sl_distance, low_24h * 0.98)
            take_profit = price + (price - stop_loss) * leverage
        else:
            sl_distance = (high_24h - low_24h) * 0.15
            stop_loss = min(price + sl_distance, high_24h * 1.02)
            take_profit = price - (stop_loss - price) * leverage
        
        liq_price = price * (1 - 0.9/leverage) if direction == "LONG" else price * (1 + 0.9/leverage)
        
        emoji = "🟢" if direction == "LONG" else "🔴"
        
        text = f"""
{emoji} <b>{direction} {symbol}</b>
━━━━━━━━━━━━━━━━━━━━━━

💰 <b>Параметры:</b>
• Цена входа: ${price:.8f}
• Плечо: {leverage}x
• Ликвидация: ${liq_price:.8f}

🎯 TP: ${take_profit:.8f}
🛑 SL: ${stop_loss:.8f}

💵 <b>Ваш баланс:</b> {balance:.2f} USDT
"""
        
        amounts = [10, 25, 50, 100, 250, 500]
        keyboard = []
        
        for amt in amounts:
            if amt <= balance:
                keyboard.append([
                    InlineKeyboardButton(f"{amt} USDT", callback_data=f"stake_{amt}_{symbol}_{direction}_{leverage}")
                ])
        
        keyboard.append([InlineKeyboardButton(f"💵 Своя сумма", callback_data=f"custom_stake_{symbol}_{direction}_{leverage}")])
        keyboard.append([InlineKeyboardButton("❌ Отмена", callback_data=f"analyze_{symbol}")])
        
        await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="HTML")
    
    async def process_stake(self, query, amount: float, symbol: str, direction: str, leverage: int):
        user_id = query.from_user.id
        user_data = db.get_user(user_id)
        balance = user_data.get("balance", DEFAULT_BALANCE) if user_data else DEFAULT_BALANCE
        
        if amount > balance:
            await query.answer(f"❌ Недостаточно! Баланс: {balance:.2f}")
            return
        
        validator = DataValidator()
        async with validator:
            real_data = await validator.get_bybit_price(symbol)
        
        if not real_data:
            await query.answer("❌ Ошибка данных")
            return
        
        price = real_data["price"]
        high_24h = real_data["high_24h"]
        low_24h = real_data["low_24h"]
        
        if direction == "LONG":
            sl_distance = (high_24h - low_24h) * 0.15
            stop_loss = max(price - sl_distance, low_24h * 0.98)
            take_profit = price + (price - stop_loss) * leverage
        else:
            sl_distance = (high_24h - low_24h) * 0.15
            stop_loss = min(price + sl_distance, high_24h * 1.02)
            take_profit = price - (stop_loss - price) * leverage
        
        liq_price = price * (1 - 0.9/leverage) if direction == "LONG" else price * (1 + 0.9/leverage)
        
        # Обновляем баланс
        new_balance = balance - amount
        db.update_user_balance(user_id, new_balance)
        
        # Создаём позицию
        position = {
            "symbol": symbol,
            "direction": direction,
            "entry_price": price,
            "stake": amount,
            "leverage": leverage,
            "take_profit": take_profit,
            "stop_loss": stop_loss,
            "liquidation": liq_price,
            "open_time": datetime.now().isoformat(),
            "status": "OPEN",
            "alerts_sent": []
        }
        
        position_id = db.save_position(user_id, position)
        
        emoji = "🟢" if direction == "LONG" else "🔴"
        
        text = f"""
{emoji} <b>ПОЗИЦИЯ ОТКРЫТА!</b>
━━━━━━━━━━━━━━━━━━━━━━

<b>{symbol} ({direction})</b>

💰 Вход: ${price:.8f}
📊 Плечо: {leverage}x
💵 Ставка: {amount:.0f} USDT

🎯 TP: ${take_profit:.8f}
🛑 SL: ${stop_loss:.8f}
⚡ Ликвидация: ${liq_price:.8f}

💰 Баланс: {new_balance:.2f} USDT
"""
        
        keyboard = [
            [InlineKeyboardButton("🔴 ЗАКРЫТЬ", callback_data=f"close_pos_{position_id}")],
            [InlineKeyboardButton("📊 Топ монет", callback_data="top_coins")],
            [InlineKeyboardButton("📈 Сделки", callback_data="trades")]
        ]
        
        await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="HTML")
        
        # Запускаем мониторинг
        position["id"] = position_id
        asyncio.create_task(self.monitor_single_position(user_id, position))
    
    async def request_custom_stake(self, query, symbol: str, direction: str, leverage: int):
        user_id = query.from_user.id
        user_data = db.get_user(user_id)
        balance = user_data.get("balance", DEFAULT_BALANCE) if user_data else DEFAULT_BALANCE
        
        # Сохраняем ожидаемую сделку
        query.message.bot_data = query.message.bot_data or {}
        query.message.bot_data[f"pending_{user_id}"] = {"symbol": symbol, "direction": direction, "leverage": leverage}
        
        text = f"""
💵 <b>ВВОД СУММЫ</b>
━━━━━━━━━━━━━━━━━━━━━━

Доступно: {balance:.2f} USDT

<i>Введите сумму:</i>
"""
        
        await query.edit_message_text(text, parse_mode="HTML")
    
    async def close_position(self, query, user_id: int, position_id: int):
        positions = db.get_open_positions(user_id)
        
        for pos in positions:
            if pos.get("id") == position_id:
                validator = DataValidator()
                async with validator:
                    current_data = await validator.get_bybit_price(pos["symbol"])
                
                if not current_data:
                    await query.answer("❌ Ошибка цены")
                    return
                
                current_price = current_data["price"]
                entry_price = pos["entry_price"]
                direction = pos["direction"]
                stake = pos["stake"]
                leverage = pos["leverage"]
                
                if direction == "LONG":
                    pnl = stake * (current_price - entry_price) / entry_price * leverage
                else:
                    pnl = stake * (entry_price - current_price) / entry_price * leverage
                
                # Обновляем баланс
                user_data = db.get_user(user_id)
                balance = user_data.get("balance", DEFAULT_BALANCE) if user_data else DEFAULT_BALANCE
                new_balance = balance + stake + pnl
                db.update_user_balance(user_id, new_balance)
                
                # Удаляем позицию
                db.delete_position(position_id)
                
                # Сохраняем сделку
                trade = {
                    "symbol": pos["symbol"],
                    "direction": direction,
                    "entry_price": entry_price,
                    "exit_price": current_price,
                    "stake": stake,
                    "leverage": leverage,
                    "pnl": pnl,
                    "close_reason": "👤 Ручное закрытие",
                    "close_time": datetime.now().isoformat()
                }
                db.save_trade(user_id, trade)
                
                emoji = "🟢" if direction == "LONG" else "🔴"
                pnl_emoji = "✅" if pnl >= 0 else "❌"
                
                text = f"""
{emoji} <b>ПОЗИЦИЯ ЗАКРЫТА</b>
━━━━━━━━━━━━━━━━━━━━━━

<b>{pos['symbol']} ({direction})</b>

👤 Ручное закрытие
• Вход: ${entry_price:.8f}
• Выход: ${current_price:.8f}
{pnl_emoji} <b>P&L: {pnl:+.2f} USDT</b>

💰 Баланс: {new_balance:.2f} USDT
"""
                
                await query.edit_message_text(text, parse_mode="HTML")
                return
        
        await query.answer("❌ Позиция не найдена")
    
    async def monitor_single_position(self, user_id: int, position: Dict):
        from telegram_bot import TelegramNotifier
        
        validator = DataValidator()
        analyzer = CoinAnalyzer()
        
        symbol = position["symbol"]
        _trend_cache[symbol] = {
            "initial_change": 0,
            "direction": position["direction"]
        }
        
        check_count = 0
        
        while position.get("status") == "OPEN":
            try:
                check_count += 1
                
                async with validator:
                    current_data = await validator.get_bybit_price(symbol)
                
                if not current_data:
                    await asyncio.sleep(1)
                    continue
                
                current_price = current_data["price"]
                entry_price = position["entry_price"]
                direction = position["direction"]
                stake = position["stake"]
                leverage = position["leverage"]
                tp = position["take_profit"]
                sl = position["stop_loss"]
                liq = position["liquidation"]
                pos_id = position.get("id")
                
                should_close = False
                close_reason = ""
                pnl = 0
                
                if direction == "LONG":
                    if current_price >= tp:
                        should_close = True
                        close_reason = "🎯 TP"
                        pnl = stake * (tp - entry_price) / entry_price * leverage
                    elif current_price <= sl:
                        should_close = True
                        close_reason = "🛑 SL"
                        pnl = -stake * (entry_price - sl) / entry_price * leverage
                    elif current_price <= liq:
                        should_close = True
                        close_reason = "⚡ ЛИКВИДАЦИЯ"
                        pnl = -stake
                else:
                    if current_price <= tp:
                        should_close = True
                        close_reason = "🎯 TP"
                        pnl = stake * (entry_price - tp) / entry_price * leverage
                    elif current_price >= sl:
                        should_close = True
                        close_reason = "🛑 SL"
                        pnl = -stake * (sl - entry_price) / entry_price * leverage
                    elif current_price >= liq:
                        should_close = True
                        close_reason = "⚡ ЛИКВИДАЦИЯ"
                        pnl = -stake
                
                if should_close:
                    position["status"] = "CLOSED"
                    
                    # Обновляем баланс
                    user_data = db.get_user(user_id)
                    balance = user_data.get("balance", DEFAULT_BALANCE) if user_data else DEFAULT_BALANCE
                    db.update_user_balance(user_id, balance + stake + pnl)
                    
                    # Удаляем позицию
                    if pos_id:
                        db.delete_position(pos_id)
                    
                    # Сохраняем сделку
                    trade = {
                        "symbol": symbol,
                        "direction": direction,
                        "entry_price": entry_price,
                        "exit_price": current_price,
                        "stake": stake,
                        "leverage": leverage,
                        "pnl": pnl,
                        "close_reason": close_reason,
                        "close_time": datetime.now().isoformat()
                    }
                    db.save_trade(user_id, trade)
                    
                    emoji = "🟢" if direction == "LONG" else "🔴"
                    pnl_emoji = "✅" if pnl >= 0 else "❌"
                    
                    text = f"""
{emoji} <b>ПОЗИЦИЯ ЗАКРЫТА</b>
━━━━━━━━━━━━━━━━━━━━━━

<b>{symbol} ({direction})</b>

{close_reason}
• Вход: ${entry_price:.8f}
• Выход: ${current_price:.8f}
{pnl_emoji} <b>P&L: {pnl:+.2f} USDT</b>
"""
                    
                    notifier = TelegramNotifier(config.TELEGRAM_BOT_TOKEN, str(user_id))
                    await notifier.send_message(text)
                    return
                
                # Проверка тренда каждые 30 сек
                if check_count % 30 == 0:
                    current_change = current_data["price_change_24h"]
                    
                    trend_changed = False
                    trend_direction = ""
                    
                    if direction == "LONG":
                        if current_change < -10:
                            trend_changed = True
                            trend_direction = "📉 Разворот вниз"
                    else:
                        if current_change > 10:
                            trend_changed = True
                            trend_direction = "📈 Разворот вверх"
                    
                    if trend_changed and trend_direction not in position.get("alerts_sent", []):
                        position["alerts_sent"].append(trend_direction)
                        
                        if direction == "LONG":
                            current_pnl = stake * (current_price - entry_price) / entry_price * leverage
                        else:
                            current_pnl = stake * (entry_price - current_price) / entry_price * leverage
                        
                        emoji = "🟢" if direction == "LONG" else "🔴"
                        pnl_emoji = "✅" if current_pnl >= 0 else "❌"
                        
                        text = f"""
⚡ <b>ТРЕНД МЕНЯЕТСЯ!</b>
━━━━━━━━━━━━━━━━━━━━━━

{emoji} <b>{symbol} ({direction})</b>

{trend_direction}
• Цена: ${current_price:.8f}
• {pnl_emoji} P&L: {current_pnl:+.2f} USDT

⚠️ <b>РЕКОМЕНДУЮ ЗАКРЫТЬ</b>
"""
                        
                        notifier = TelegramNotifier(config.TELEGRAM_BOT_TOKEN, str(user_id))
                        await notifier.send_message(text)
                
                await asyncio.sleep(1)
                
            except Exception as e:
                logger.error(f"Monitor error: {e}")
                await asyncio.sleep(2)
    
    async def show_balance(self, query, user_id: int):
        user_data = db.get_user(user_id)
        balance = user_data.get("balance", DEFAULT_BALANCE) if user_data else DEFAULT_BALANCE
        initial = user_data.get("initial_balance", DEFAULT_BALANCE) if user_data else DEFAULT_BALANCE
        pnl = balance - initial
        pnl_pct = (pnl / initial) * 100
        pnl_emoji = "📈" if pnl >= 0 else "📉"
        
        text = f"""
💰 <b>БАЛАНС</b>
━━━━━━━━━━━━━━━━━━━━━━

💵 Текущий: {balance:.2f} USDT
📊 Начальный: {initial:.2f} USDT
{pnl_emoji} P&L: {pnl:+.2f} USDT ({pnl_pct:+.1f}%)
"""
        
        await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("🔙 Назад", callback_data="back_menu")]
        ]), parse_mode="HTML")
    
    async def show_trades(self, query, user_id: int):
        user_data = db.get_user(user_id)
        balance = user_data.get("balance", DEFAULT_BALANCE) if user_data else DEFAULT_BALANCE
        initial = user_data.get("initial_balance", DEFAULT_BALANCE) if user_data else DEFAULT_BALANCE
        
        pnl = balance - initial
        pnl_pct = (pnl / initial) * 100
        pnl_emoji = "📈" if pnl >= 0 else "📉"
        
        text = f"""
📊 <b>ПОРТФЕЛЬ</b>
━━━━━━━━━━━━━━━━━━━━━━

💰 Баланс: {balance:.2f} USDT
{pnl_emoji} P&L: {pnl:+.2f} USDT ({pnl_pct:+.1f}%)

"""
        
        positions = db.get_open_positions(user_id)
        
        if positions:
            text += f"<b>🔓 Открытые ({len(positions)}):</b>\n\n"
            
            validator = DataValidator()
            async with validator:
                for pos in positions:
                    symbol = pos["symbol"]
                    current_data = await validator.get_bybit_price(symbol)
                    
                    if current_data:
                        current_price = current_data["price"]
                        entry_price = pos["entry_price"]
                        direction = pos["direction"]
                        leverage = pos["leverage"]
                        stake = pos["stake"]
                        
                        if direction == "LONG":
                            pnl_pos = stake * (current_price - entry_price) / entry_price * leverage
                        else:
                            pnl_pos = stake * (entry_price - current_price) / entry_price * leverage
                        
                        emoji = "🟢" if direction == "LONG" else "🔴"
                        pnl_emoji_pos = "✅" if pnl_pos >= 0 else "❌"
                        
                        text += f"{emoji} <b>{symbol}</b> ({direction})\n"
                        text += f"   P&L: {pnl_emoji_pos} {pnl_pos:+.2f} USDT\n"
                        text += f"   TP: ${pos['take_profit']:.8f} | SL: ${pos['stop_loss']:.8f}\n\n"
        else:
            text += "🔓 Открытых позиций нет\n\n"
        
        trades = db.get_trades(user_id)
        
        if trades:
            text += "📜 <b>История:</b>\n\n"
            for trade in trades[:5]:
                emoji = "🟢" if trade["direction"] == "LONG" else "🔴"
                pnl_emoji = "✅" if trade["pnl"] >= 0 else "❌"
                text += f"{emoji} {trade['symbol']} | {pnl_emoji} {trade['pnl']:+.2f}\n"
        
        keyboard = [
            [InlineKeyboardButton("🔄 Обновить", callback_data="trades")],
            [InlineKeyboardButton("🏠 Меню", callback_data="back_menu")]
        ]
        
        await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="HTML")
    
    async def show_settings(self, query, user_id: int):
        user_data = db.get_user(user_id)
        api_bound = bool(user_data.get("bybit_api_key")) if user_data else False
        
        keyboard = []
        if api_bound:
            keyboard.append([InlineKeyboardButton("❌ Отвязать API", callback_data="unbind_api")])
        else:
            keyboard.append([InlineKeyboardButton("✅ Привязать API", callback_data="bind_api")])
        
        keyboard.append([InlineKeyboardButton("🔙 Назад", callback_data="back_menu")])
        
        status = "✅ API привязан" if api_bound else "❌ API не привязан"
        
        await query.edit_message_text(
            f"⚙️ <b>Настройки</b>\n\n{status}",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="HTML"
        )
    
    async def unbind_api(self, query, user_id: int):
        with db.lock:
            conn = sqlite3.connect(db.db_file, check_same_thread=False)
            cursor = conn.cursor()
            cursor.execute("UPDATE users SET bybit_api_key = NULL, bybit_api_secret = NULL WHERE user_id = ?", (user_id,))
            conn.commit()
            conn.close()
        
        await query.edit_message_text("✅ API удалён", parse_mode="HTML")
    
    async def handle_api_input(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        user_id = update.effective_user.id
        text = update.message.text
        
        state = context.user_data.get("api_state", 0)
        
        # Проверяем ожидаемую сумму
        pending_key = f"pending_{user_id}"
        pending = context.bot_data.get(pending_key)
        
        if pending:
            try:
                amount = float(text.replace(",", "."))
                if amount <= 0:
                    await update.message.reply_text("❌ Сумма должна быть > 0")
                    return
                
                context.bot_data.pop(pending_key, None)
                
                # Вызываем process_stake
                await self.process_stake(update.message, amount, pending["symbol"], pending["direction"], pending["leverage"])
                return
            except:
                await update.message.reply_text("❌ Введите число")
                return
        
        if state == WAITING_API_KEY:
            context.user_data["api_key"] = text
            context.user_data["api_state"] = WAITING_API_SECRET
            await update.message.reply_text("Введите <b>API Secret</b>:", parse_mode="HTML")
        elif state == WAITING_API_SECRET:
            api_key = context.user_data.get("api_key")
            with db.lock:
                conn = sqlite3.connect(db.db_file, check_same_thread=False)
                cursor = conn.cursor()
                cursor.execute("UPDATE users SET bybit_api_key = ?, bybit_api_secret = ? WHERE user_id = ?", 
                             (api_key, text, user_id))
                conn.commit()
                conn.close()
            
            context.user_data["api_state"] = 0
            await update.message.reply_text("✅ <b>API привязан!</b>", parse_mode="HTML")
    
    def run(self):
        self.app = (
            Application.builder()
            .token(self.token)
            .read_timeout(30)
            .write_timeout(30)
            .connect_timeout(30)
            .pool_timeout(30)
            .build()
        )
        
        self.app.add_handler(CommandHandler("start", self.start))
        self.app.add_handler(CallbackQueryHandler(self.button_handler))
        self.app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self.handle_api_input))
        
        logger.info("Telegram bot started")
        
        import time
        while True:
            try:
                self.app.run_polling(drop_pending_updates=True)
            except Exception as e:
                logger.error(f"Bot error: {e}")
                time.sleep(5)


import sqlite3
from telegram_bot import TelegramNotifier
