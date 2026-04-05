"""
Главный модуль мониторинга Pump & Dump
Запускает мониторинг и отправляет уведомления
"""
import asyncio
from datetime import datetime
from typing import List, Dict, Set
from loguru import logger
import config
from bybit_monitor import BybitMonitor
from telegram_bot import TelegramNotifier
from database import Database
from dexscreener import DexScreenerAPI, DexScreenerAnalyzer


class PumpDumpDetector:
    """Детектор Pump & Dump токенов"""
    
    def __init__(self):
        self.monitor = BybitMonitor()
        self.notifier = None
        self.db = Database()
        self._previous_top_gainers: Set[str] = set()
        self._previous_top_losers: Set[str] = set()
        self._running = False
        
    def set_notifier(self, notifier: TelegramNotifier):
        self.notifier = notifier
        
    async def analyze_token(self, token_data: Dict) -> Dict:
        """Анализ токена на признаки Pump & Dump"""
        analysis = {
            "is_pump": False,
            "is_dump": False,
            "risk_level": "low",  # low, medium, high
            "signals": []
        }
        
        change_pct = abs(token_data.get("price_24h_change_pct", 0))
        volume = token_data.get("volume_24h", 0)
        
        # Проверка на Pump
        if change_pct > 50:
            analysis["is_pump"] = True
            analysis["risk_level"] = "high"
            analysis["signals"].append("extreme_gain_50%+")
        elif change_pct > 20:
            analysis["risk_level"] = "medium"
            analysis["signals"].append("significant_gain_20%+")
            
        # Проверка на Dump
        if change_pct < -50:
            analysis["is_dump"] = True
            analysis["signals"].append("extreme_loss_-50%+")
        elif change_pct < -20:
            analysis["signals"].append("significant_loss_-20%+")
            
        # Проверка объёма
        if volume < config.MIN_VOLUME_24H:
            analysis["signals"].append("low_volume")
            
        return analysis
    
    async def check_new_leaders(
        self, 
        gainers: List[Dict], 
        losers: List[Dict]
    ) -> List[Dict]:
        """Проверить новых лидеров"""
        new_alerts = []
        
        # Новые лидеры роста
        current_gainers = {g.get("symbol") for g in gainers[:3]}
        new_gainer_symbols = current_gainers - self._previous_top_gainers
        
        for g in gainers:
            if g.get("symbol") in new_gainer_symbols:
                analysis = await self.analyze_token(g)
                if analysis["is_pump"] or analysis["risk_level"] != "low":
                    alert = {
                        "type": "gainer",
                        "symbol": g.get("symbol"),
                        "data": g,
                        "analysis": analysis
                    }
                    new_alerts.append(alert)
                    
                    # Сохраняем в БД
                    token = await self.db.add_token(g.get("symbol"))
                    await self.db.record_alert(
                        token_id=token.id,
                        alert_type="pump",
                        price=g.get("price", 0),
                        volume=g.get("volume_24h", 0),
                        change_pct=g.get("price_24h_change_pct", 0),
                        notes=str(analysis["signals"])
                    )
        
        # Новые лидеры падения
        current_losers = {l.get("symbol") for l in losers[:3]}
        new_loser_symbols = current_losers - self._previous_top_losers
        
        for l in losers:
            if l.get("symbol") in new_loser_symbols:
                analysis = await self.analyze_token(l)
                if analysis["is_dump"] or analysis["risk_level"] != "low":
                    alert = {
                        "type": "loser",
                        "symbol": l.get("symbol"),
                        "data": l,
                        "analysis": analysis
                    }
                    new_alerts.append(alert)
                    
                    # Сохраняем в БД
                    token = await self.db.add_token(l.get("symbol"))
                    await self.db.record_alert(
                        token_id=token.id,
                        alert_type="dump",
                        price=l.get("price", 0),
                        volume=l.get("volume_24h", 0),
                        change_pct=l.get("price_24h_change_pct", 0),
                        notes=str(analysis["signals"])
                    )
        
        # Обновляем предыдущее состояние
        self._previous_top_gainers = current_gainers
        self._previous_top_losers = current_losers
        
        return new_alerts
    
    async def send_alerts(self, alerts: List[Dict]):
        """Отправить алерты"""
        if not self.notifier:
            return
            
        for alert in alerts:
            await self.notifier.send_alert(alert["data"], alert["type"])
            logger.info(f"Alert sent: {alert['symbol']} ({alert['type']})")
    
    async def run_monitor(self):
        """Запустить мониторинг"""
        self._running = True
        self.db.init()
        
        logger.info("Starting Pump & Dump monitor...")
        
        while self._running:
            try:
                async with self.monitor:
                    # Получаем топы
                    gainers_raw = await self.monitor.get_top_gainers()
                    losers_raw = await self.monitor.get_top_losers()
                    
                    # Парсим данные
                    gainers = [self.monitor.parse_ticker_data(t) for t in gainers_raw]
                    losers = [self.monitor.parse_ticker_data(t) for t in losers_raw]
                    
                    # Фильтруем по объёму
                    gainers = [g for g in gainers if g["volume_24h"] >= config.MIN_VOLUME_24H]
                    losers = [l for l in losers if l["volume_24h"] >= config.MIN_VOLUME_24H]
                    
                    # Проверяем новых лидеров
                    new_alerts = await self.check_new_leaders(gainers, losers)
                    
                    if new_alerts:
                        await self.send_alerts(new_alerts)
                    
                    # Логируем
                    if gainers:
                        logger.info(
                            f"Top gainer: {gainers[0]['symbol']} "
                            f"({gainers[0]['price_24h_change_pct']:+.2f}%)"
                        )
                        
            except Exception as e:
                logger.error(f"Monitor error: {e}")
                
            await asyncio.sleep(config.CHECK_INTERVAL_SECONDS)
    
    def stop(self):
        """Остановить мониторинг"""
        self._running = False
        logger.info("Monitor stopped")


async def main():
    """Главная функция"""
    # Настройка логирования
    logger.add(
        "logs/pump_dump_{time}.log",
        rotation="1 day",
        retention="30 days",
        level="INFO"
    )
    
    # Инициализация
    db = Database()
    db.init()
    
    notifier = None
    if config.TELEGRAM_BOT_TOKEN and config.TELEGRAM_CHAT_ID:
        notifier = TelegramNotifier(
            config.TELEGRAM_BOT_TOKEN,
            config.TELEGRAM_CHAT_ID
        )
    
    detector = PumpDumpDetector()
    if notifier:
        detector.set_notifier(notifier)
    
    # Запуск мониторинга
    try:
        await detector.run_monitor()
    except KeyboardInterrupt:
        detector.stop()


if __name__ == "__main__":
    asyncio.run(main())
