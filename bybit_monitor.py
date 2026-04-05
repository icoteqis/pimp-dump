"""Модуль мониторинга Bybit API"""
import asyncio
import aiohttp
from typing import List, Dict, Optional
from loguru import logger
import config


class BybitMonitor:
    """Мониторинг токенов на Bybit"""
    
    BASE_URL = "https://api.bybit.com"
    
    def __init__(self):
        self.session: Optional[aiohttp.ClientSession] = None
        self._last_prices: Dict[str, float] = {}
        
    async def __aenter__(self):
        self.session = aiohttp.ClientSession()
        return self
        
    async def __aexit__(self, *args):
        if self.session:
            await self.session.close()
    
    async def get_futures_leaders(self, category: str = "linear") -> List[Dict]:
        """
        Получить лидеров фьючерсов
        category: linear (фьючерсы USDT), inverse
        """
        try:
            url = f"{self.BASE_URL}/v5/market/tickers"
            params = {
                "category": category,
                "limit": 50
            }
            
            async with self.session.get(url, params=params) as resp:
                data = await resp.json()
                
            if data.get("retCode") == 0:
                return data.get("result", {}).get("list", [])
            else:
                logger.error(f"Bybit API error: {data}")
                return []
                
        except Exception as e:
            logger.error(f"Error fetching futures leaders: {e}")
            return []
    
    async def get_top_gainers(self, category: str = "linear") -> List[Dict]:
        """Получить топ роста за 24ч"""
        tickers = await self.get_futures_leaders(category)
        
        # Сортируем по change rate (24h)
        gainers = [
            t for t in tickers 
            if float(t.get("price24hPcnt", 0)) > 0
        ]
        gainers.sort(
            key=lambda x: float(x.get("price24hPcnt", 0)), 
            reverse=True
        )
        return gainers
    
    async def get_top_losers(self, category: str = "linear") -> List[Dict]:
        """Получить топ падения за 24ч"""
        tickers = await self.get_futures_leaders(category)
        
        losers = [
            t for t in tickers 
            if float(t.get("price24hPcnt", 0)) < 0
        ]
        losers.sort(
            key=lambda x: float(x.get("price24hPcnt", 0))
        )
        return losers
    
    async def get_ticker_price(self, symbol: str, category: str = "linear") -> Optional[Dict]:
        """Получить данные по конкретному тикеру"""
        try:
            url = f"{self.BASE_URL}/v5/market/tickers"
            params = {
                "category": category,
                "symbol": symbol
            }
            
            async with self.session.get(url, params=params) as resp:
                data = await resp.json()
                
            if data.get("retCode") == 0:
                result = data.get("result", {}).get("list", [])
                return result[0] if result else None
            return None
            
        except Exception as e:
            logger.error(f"Error fetching ticker {symbol}: {e}")
            return None
    
    async def get_real_time_price(self, symbol: str) -> Optional[float]:
        """Получить цену в реальном времени через WebSocket"""
        # Реализация WebSocket мониторинга
        pass
    
    async def get_order_book(self, symbol: str, category: str = "linear") -> Optional[Dict]:
        """Получить стакан ордеров"""
        try:
            url = f"{self.BASE_URL}/v5/market/orderbook"
            params = {
                "category": category,
                "symbol": symbol,
                "limit": 20
            }
            
            async with self.session.get(url, params=params) as resp:
                data = await resp.json()
                
            if data.get("retCode") == 0:
                return data.get("result", {})
            return None
            
        except Exception as e:
            logger.error(f"Error fetching orderbook {symbol}: {e}")
            return None
    
    async def get_recent_trades(self, symbol: str, category: str = "linear", limit: int = 50) -> List[Dict]:
        """Получить последние сделки"""
        try:
            url = f"{self.BASE_URL}/v5/market/recent-trade"
            params = {
                "category": category,
                "symbol": symbol,
                "limit": limit
            }
            
            async with self.session.get(url, params=params) as resp:
                data = await resp.json()
                
            if data.get("retCode") == 0:
                return data.get("result", {}).get("list", [])
            return []
            
        except Exception as e:
            logger.error(f"Error fetching trades {symbol}: {e}")
            return []
    
    def parse_ticker_data(self, ticker: Dict) -> Dict:
        """Парсинг данных тикера в удобный формат"""
        return {
            "symbol": ticker.get("symbol", ""),
            "price": float(ticker.get("lastPrice", 0)),
            "price_24h_change_pct": float(ticker.get("price24hPcnt", 0)) * 100,
            "volume_24h": float(ticker.get("volume24h", 0)),
            "turnover_24h": float(ticker.get("turnover24h", 0)),
            "high_24h": float(ticker.get("highPrice24h", 0)),
            "low_24h": float(ticker.get("lowPrice24h", 0)),
            "open_interest": float(ticker.get("openInterest", 0)),
            "funding_rate": float(ticker.get("fundingRate", 0)),
            "next_funding_time": ticker.get("nextFundingTime", ""),
        }
