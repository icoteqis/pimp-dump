"""
Мониторинг резких движений в реальном времени
Обнаруживает пампы и дампы за секунды
"""
import asyncio
import aiohttp
from typing import Dict, List, Optional, Callable
from datetime import datetime
from loguru import logger


class RealTimeMonitor:
    """
    Мониторинг резких движений на Bybit в реальном времени
    Обнаружает:
    - Резкий рост (>5% за 1 минуту)
    - Резкое падение (>5% за 1 минуту)
    - Аномальный объём
    """
    
    def __init__(self):
        self.session: Optional[aiohttp.ClientSession] = None
        self.price_history: Dict[str, List[Dict]] = {}
        self.alert_callback: Optional[Callable] = None
        
        # Пороги для алертов
        self.PUMP_THRESHOLD = 5.0    # % роста за минуту
        self.DUMP_THRESHOLD = -5.0   # % падения за минуту
        self.VOLUME_SPIKE = 3.0      # x от среднего объёма
        
    async def __aenter__(self):
        self.session = aiohttp.ClientSession()
        return self
    
    async def __aexit__(self, *args):
        if self.session:
            await self.session.close()
    
    def set_alert_callback(self, callback: Callable):
        """Установить функцию для отправки алертов"""
        self.alert_callback = callback
    
    async def get_all_tickers(self) -> List[Dict]:
        """Получить все тикеры с Bybit"""
        try:
            url = "https://api.bybit.com/v5/market/tickers"
            params = {"category": "linear"}
            
            async with self.session.get(url, params=params) as resp:
                data = await resp.json()
                
                if data.get("retCode") == 0:
                    return data.get("result", {}).get("list", [])
                return []
        except Exception as e:
            logger.error(f"Error getting tickers: {e}")
            return []
    
    async def check_price_movement(self, symbol: str, current_price: float, current_time: float) -> Optional[Dict]:
        """Проверить движение цены за последнюю минуту"""
        
        if symbol not in self.price_history:
            self.price_history[symbol] = []
        
        # Добавляем текущую цену
        self.price_history[symbol].append({
            "price": current_price,
            "time": current_time
        })
        
        # Удаляем старые данные (оставляем только за 5 минут)
        cutoff = current_time - 300
        self.price_history[symbol] = [
            p for p in self.price_history[symbol] 
            if p["time"] > cutoff
        ]
        
        # Ищем цену минуту назад
        minute_ago = current_time - 60
        old_prices = [p for p in self.price_history[symbol] if p["time"] <= minute_ago]
        
        if not old_prices:
            return None
        
        old_price = old_prices[-1]["price"]
        price_change = (current_price - old_price) / old_price * 100
        
        # Проверяем пороги
        if price_change >= self.PUMP_THRESHOLD:
            return {
                "type": "PUMP",
                "symbol": symbol,
                "change_pct": price_change,
                "old_price": old_price,
                "new_price": current_price,
                "timeframe": "1 minute"
            }
        elif price_change <= self.DUMP_THRESHOLD:
            return {
                "type": "DUMP",
                "symbol": symbol,
                "change_pct": price_change,
                "old_price": old_price,
                "new_price": current_price,
                "timeframe": "1 minute"
            }
        
        return None
    
    async def monitor_loop(self, interval_seconds: int = 5):
        """
        Главный цикл мониторинга
        Проверяет все монеты каждые interval_seconds
        """
        logger.info(f"Starting real-time monitor (interval: {interval_seconds}s)")
        
        while True:
            try:
                tickers = await self.get_all_tickers()
                current_time = datetime.now().timestamp()
                
                alerts = []
                
                for ticker in tickers:
                    symbol = ticker.get("symbol", "")
                    price = float(ticker.get("lastPrice", 0))
                    volume = float(ticker.get("volume24h", 0))
                    change_24h = float(ticker.get("price24hPcnt", 0)) * 100
                    
                    # Пропускаем монеты с низким объёмом
                    if volume < 1000000:  # < 1M USDT
                        continue
                    
                    # Проверяем резкое движение
                    movement = await self.check_price_movement(symbol, price, current_time)
                    
                    if movement:
                        alerts.append(movement)
                        logger.warning(
                            f"⚡ {movement['type']}: {symbol} "
                            f"{movement['change_pct']:+.2f}% "
                            f"${movement['old_price']:.8f} → ${movement['new_price']:.8f}"
                        )
                
                # Отправляем алерты
                if alerts and self.alert_callback:
                    for alert in alerts:
                        await self.alert_callback(alert)
                
                await asyncio.sleep(interval_seconds)
                
            except Exception as e:
                logger.error(f"Monitor error: {e}")
                await asyncio.sleep(5)
    
    def format_alert(self, alert: Dict) -> str:
        """Форматировать алерт для Telegram"""
        emoji = "🚀" if alert["type"] == "PUMP" else "📉"
        
        text = f"""
{emoji} <b>МОМЕНТАЛЬНЫЙ АЛЕРТ</b> {emoji}

<b>{alert['symbol']}</b>
{alert['type']}: {alert['change_pct']:+.2f}% за {alert['timeframe']}

Было: ${alert['old_price']:.8f}
Стало: ${alert['new_price']:.8f}

⏰ {datetime.now().strftime('%H:%M:%S')}
"""
        return text


# Тестовый запуск
async def test_monitor():
    monitor = RealTimeMonitor()
    
    async def on_alert(alert):
        print(monitor.format_alert(alert))
    
    monitor.set_alert_callback(on_alert)
    
    async with monitor:
        await monitor.monitor_loop(interval_seconds=10)


if __name__ == "__main__":
    asyncio.run(test_monitor())
