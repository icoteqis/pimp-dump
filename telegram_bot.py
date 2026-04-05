"""Telegram бот для уведомлений"""
import asyncio
import aiohttp
from typing import List, Dict, Optional
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
from loguru import logger
import config
from dexscreener import DexScreenerAnalyzer


class TelegramNotifier:
    """Отправка уведомлений в Telegram"""
    
    def __init__(self, token: str, chat_id: str):
        self.token = token
        self.chat_id = chat_id
        self.app: Optional[Application] = None
        self.dex_analyzer = DexScreenerAnalyzer()
        
    async def send_message(self, text: str, parse_mode: str = "HTML") -> bool:
        """Отправить сообщение"""
        if not self.token or not self.chat_id:
            logger.warning("Telegram not configured")
            return False
            
        try:
            async with aiohttp.ClientSession() as session:
                url = f"https://api.telegram.org/bot{self.token}/sendMessage"
                data = {
                    "chat_id": self.chat_id,
                    "text": text,
                    "parse_mode": parse_mode
                }
                async with session.post(url, json=data) as resp:
                    return resp.status == 200
        except Exception as e:
            logger.error(f"Error sending Telegram message: {e}")
            return False
    
    async def send_alert(self, token_data: Dict, alert_type: str = "gainer", dex_data: Dict = None) -> bool:
        """Отправить алерт о токене с данными DexScreener"""
        symbol = token_data.get("symbol", "")
        price = token_data.get("price", 0)
        change_pct = token_data.get("price_24h_change_pct", 0)
        volume = token_data.get("volume_24h", 0)
        
        emoji = "🚀" if alert_type == "gainer" else "📉"
        
        text = f"""
{emoji} <b>PUMP & DUMP ALERT</b> {emoji}

<b>Symbol:</b> {symbol}
<b>Price:</b> ${price:.6f}
<b>Change 24h:</b> {change_pct:+.2f}%
<b>Volume 24h:</b> ${volume:,.0f}

<b>Type:</b> {"🔥 TOP GAINER" if alert_type == "gainer" else "🔻 TOP LOSER"}
"""
        # Добавляем данные DexScreener если есть
        if dex_data:
            liq = dex_data.get("liquidity_usd", 0)
            txns = dex_data.get("txns_5m", {})
            buy_ratio = dex_data.get("buy_sell_ratio_5m", 0)
            
            if liq > 0:
                text += f"""
━━━━━━━━━━━━━━━━━━━━━━
📊 <b>DexScreener Data</b>
💧 <b>Liquidity:</b> ${liq:,.0f}
📈 <b>Buys (5m):</b> {txns.get('buys', 0)}
📉 <b>Sells (5m):</b> {txns.get('sells', 0)}
⚖️ <b>Buy/Sell:</b> {buy_ratio:.2f}
"""
                if dex_data.get("signals"):
                    signals = ", ".join(dex_data["signals"][:3])
                    text += f"🚨 <b>Signals:</b> {signals}"
        
        return await self.send_message(text)
    
    async def send_summary(self, gainers: List[Dict], losers: List[Dict]) -> bool:
        """Отправить сводку топов"""
        text = "📊 <b>BYBIT FUTURES TOP MOVERS</b>\n\n"
        
        text += "🔥 <b>TOP GAINERS:</b>\n"
        for i, g in enumerate(gainers[:5], 1):
            text += f"{i}. {g.get('symbol')} — {g.get('price_24h_change_pct', 0):+.2f}%\n"
        
        text += "\n🔻 <b>TOP LOSERS:</b>\n"
        for i, l in enumerate(losers[:5], 1):
            text += f"{i}. {l.get('symbol')} — {l.get('price_24h_change_pct', 0):+.2f}%\n"
        
        return await self.send_message(text)


class TelegramBot:
    """Интерактивный Telegram бот с командами"""
    
    def __init__(self, token: str, monitor):
        self.token = token
        self.monitor = monitor
        self.app: Optional[Application] = None
        
    async def start_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Обработка /start"""
        await update.message.reply_text(
            "🤖 <b>Pump & Dump Monitor Bot</b>\n\n"
            "Команды:\n"
            "/gainers — Топ роста\n"
            "/losers — Топ падения\n"
            "/status — Статус мониторинга\n"
            "/help — Помощь",
            parse_mode="HTML"
        )
        
    async def help_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Обработка /help"""
        await update.message.reply_text(
            "📖 <b>Справка</b>\n\n"
            "Этот бот мониторит токены на Bybit Futures\n"
            "и присылает уведомления о Pump & Dump.",
            parse_mode="HTML"
        )
        
    async def gainers_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Показать топ роста"""
        async with BybitMonitor() as monitor:
            gainers = await monitor.get_top_gainers()
            parsed = [monitor.parse_ticker_data(t) for t in gainers[:10]]
            
        text = "🔥 <b>TOP 10 GAINERS</b>\n\n"
        for i, g in enumerate(parsed, 1):
            text += f"{i}. {g['symbol']} — ${g['price']:.6f} ({g['price_24h_change_pct']:+.2f}%)\n"
        
        await update.message.reply_text(text, parse_mode="HTML")
        
    async def losers_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Показать топ падения"""
        async with BybitMonitor() as monitor:
            losers = await monitor.get_top_losers()
            parsed = [monitor.parse_ticker_data(t) for t in losers[:10]]
            
        text = "🔻 <b>TOP 10 LOSERS</b>\n\n"
        for i, l in enumerate(parsed, 1):
            text += f"{i}. {l['symbol']} — ${l['price']:.6f} ({l['price_24h_change_pct']:+.2f}%)\n"
        
        await update.message.reply_text(text, parse_mode="HTML")
        
    async def status_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Статус мониторинга"""
        await update.message.reply_text(
            f"✅ <b>Мониторинг активен</b>\n\n"
            f"Интервал проверки: {config.CHECK_INTERVAL_SECONDS} сек\n"
            f"Мин. объём: ${config.MIN_VOLUME_24H:,.0f}\n"
            f"Тестовый режим: {config.TEST_MODE}",
            parse_mode="HTML"
        )
        
    async def run(self):
        """Запуск бота"""
        self.app = Application.builder().token(self.token).build()
        
        self.app.add_handler(CommandHandler("start", self.start_command))
        self.app.add_handler(CommandHandler("help", self.help_command))
        self.app.add_handler(CommandHandler("gainers", self.gainers_command))
        self.app.add_handler(CommandHandler("losers", self.losers_command))
        self.app.add_handler(CommandHandler("status", self.status_command))
        
        logger.info("Telegram bot started")
        await self.app.run_polling()


# Import for inline usage
import aiohttp
from bybit_monitor import BybitMonitor
