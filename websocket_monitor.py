"""
WebSocket мониторинг цен в реальном времени
"""
import asyncio
import json
from typing import Dict, Callable, Optional, Set
from loguru import logger
import config


class PriceWebSocket:
    """WebSocket подключение к Bybit для получения цен в реальном времени"""
    
    WS_URL = "wss://stream.bybit.com/v5/public/linear"
    
    def __init__(self):
        self.ws: Optional[asyncio.WebSocketClientProtocol] = None
        self.subscriptions: Set[str] = set()
        self.callbacks: Dict[str, Callable] = {}
        self._running = False
        self._reconnect_delay = 5
        
    async def connect(self):
        """Подключиться к WebSocket"""
        try:
            self.ws = await asyncio.wait_for(
                asyncio.open_connection(
                    "stream.bybit.com",
                    443,
                    ssl=True
                ),
                timeout=10
            )
            logger.info("WebSocket connected")
            self._reconnect_delay = 5
            return True
        except Exception as e:
            logger.error(f"WebSocket connection failed: {e}")
            self._reconnect_delay = min(self._reconnect_delay * 2, 60)
            return False
    
    async def subscribe(self, symbols: list):
        """Подписаться на тикеры"""
        for symbol in symbols:
            self.subscriptions.add(symbol)
            
        if self.ws:
            subscribe_msg = {
                "op": "subscribe",
                "args": [f"tickers.{s}" for s in symbols]
            }
            await self._send(subscribe_msg)
    
    async def unsubscribe(self, symbols: list):
        """Отписаться от тикеров"""
        for symbol in symbols:
            self.subscriptions.discard(symbol)
            
        if self.ws:
            unsubscribe_msg = {
                "op": "unsubscribe",
                "args": [f"tickers.{s}" for s in symbols]
            }
            await self._send(unsubscribe_msg)
    
    async def _send(self, message: dict):
        """Отправить сообщение"""
        if self.ws:
            try:
                await self.ws[1].write(json.dumps(message).encode())
            except Exception as e:
                logger.error(f"Failed to send: {e}")
    
    async def listen(self):
        """Слушать сообщения"""
        self._running = True
        
        while self._running:
            try:
                if not self.ws:
                    connected = await self.connect()
                    if not connected:
                        await asyncio.sleep(self._reconnect_delay)
                        continue
                    
                    # Переподписка
                    if self.subscriptions:
                        await self.subscribe(list(self.subscriptions))
                
                # Читаем данные
                data = await self.ws[1].read(4096)
                if not data:
                    continue
                    
                message = json.loads(data.decode())
                await self._handle_message(message)
                
            except asyncio.TimeoutError:
                # Ping/pong для поддержания соединения
                await self._send({"op": "ping"})
            except Exception as e:
                logger.error(f"WebSocket error: {e}")
                self.ws = None
                await asyncio.sleep(self._reconnect_delay)
    
    async def _handle_message(self, message: dict):
        """Обработать сообщение"""
        # Проверка на pong
        if message.get("op") == "pong":
            return
            
        # Обработка данных тикера
        topic = message.get("topic", "")
        if topic.startswith("tickers."):
            symbol = topic.replace("tickers.", "")
            data = message.get("data", {})
            
            # Вызов callback
            if symbol in self.callbacks:
                await self.callbacks[symbol]({
                    "symbol": symbol,
                    "price": float(data.get("lastPrice", 0)),
                    "price_24h_pcnt": float(data.get("price24hPcnt", 0)),
                    "volume_24h": float(data.get("volume24h", 0)),
                    "turnover_24h": float(data.get("turnover24h", 0)),
                    "bid1_price": float(data.get("bid1Price", 0)),
                    "ask1_price": float(data.get("ask1Price", 0)),
                    "timestamp": message.get("timestampE6", 0)
                })
    
    def on_price_update(self, symbol: str, callback: Callable):
        """Установить callback для обновления цены"""
        self.callbacks[symbol] = callback
        
    async def close(self):
        """Закрыть соединение"""
        self._running = False
        if self.ws:
            await self.ws[1].close()
            self.ws = None


class RealTimeMonitor:
    """Мониторинг цен в реальном времени с анализом"""
    
    def __init__(self):
        self.ws = PriceWebSocket()
        self.price_history: Dict[str, list] = {}
        
    async def on_token_update(self, symbol: str, data: Dict):
        """Обработка обновления цены"""
        price = data.get("price", 0)
        
        # Сохраняем в историю
        if symbol not in self.price_history:
            self.price_history[symbol] = []
            
        self.price_history[symbol].append({
            "price": price,
            "timestamp": data.get("timestamp", 0)
        })
        
        # Ограничиваем историю 1000 записей
        if len(self.price_history[symbol]) > 1000:
            self.price_history[symbol] = self.price_history[symbol][-1000:]
        
        # Анализ
        await self.analyze_price_movement(symbol)
    
    async def analyze_price_movement(self, symbol: str):
        """Анализ движения цены"""
        history = self.price_history.get(symbol, [])
        if len(history) < 10:
            return
            
        prices = [h["price"] for h in history[-20:]]
        
        # Вычисляем волатильность
        if prices[0] > 0:
            change_1min = ((prices[-1] - prices[0]) / prices[0]) * 100
            
            # Алерт на резкое движение
            if abs(change_1min) > 5:
                logger.warning(
                    f"⚠️ {symbol}: {change_1min:+.2f}% за 20 тиков"
                )
    
    async def start_monitoring(self, symbols: list):
        """Начать мониторинг"""
        # Установка callbacks
        for symbol in symbols:
            self.ws.on_price_update(symbol, lambda d, s=symbol: self.on_token_update(s, d))
        
        # Подписка
        await self.ws.subscribe(symbols)
        
        # Запуск
        await self.ws.listen()
    
    async def stop(self):
        """Остановить мониторинг"""
        await self.ws.close()
