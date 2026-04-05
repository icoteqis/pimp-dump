"""
Проверка точности данных через реальные API
"""
import aiohttp
from typing import Dict, Optional
from loguru import logger


class DataValidator:
    """Проверка данных через несколько источников"""
    
    def __init__(self):
        self.session: Optional[aiohttp.ClientSession] = None
    
    async def __aenter__(self):
        self.session = aiohttp.ClientSession()
        return self
    
    async def __aexit__(self, *args):
        if self.session:
            await self.session.close()
    
    async def get_bybit_price(self, symbol: str) -> Optional[Dict]:
        """
        Получить точную цену с Bybit API
        Это 100% точные данные с биржи
        """
        try:
            url = "https://api.bybit.com/v5/market/tickers"
            params = {
                "category": "linear",
                "symbol": symbol
            }
            
            async with self.session.get(url, params=params) as resp:
                data = await resp.json()
                
                if data.get("retCode") == 0:
                    result = data.get("result", {}).get("list", [])
                    if result:
                        ticker = result[0]
                        return {
                            "symbol": ticker.get("symbol"),
                            "price": float(ticker.get("lastPrice", 0)),
                            "high_24h": float(ticker.get("highPrice24h", 0)),
                            "low_24h": float(ticker.get("lowPrice24h", 0)),
                            "volume_24h": float(ticker.get("volume24h", 0)),
                            "turnover_24h": float(ticker.get("turnover24h", 0)),
                            "price_change_24h": float(ticker.get("price24hPcnt", 0)) * 100,
                            "open_interest": float(ticker.get("openInterest", 0)),
                            "funding_rate": float(ticker.get("fundingRate", 0)),
                            "bid_price": float(ticker.get("bid1Price", 0)),
                            "ask_price": float(ticker.get("ask1Price", 0)),
                            "timestamp": ticker.get("time", 0),
                            "source": "bybit_api"
                        }
                return None
        except Exception as e:
            logger.error(f"Bybit API error: {e}")
            return None
    
    async def get_orderbook(self, symbol: str) -> Optional[Dict]:
        """Получить стакан ордеров для проверки ликвидности"""
        try:
            url = "https://api.bybit.com/v5/market/orderbook"
            params = {
                "category": "linear",
                "symbol": symbol,
                "limit": 25
            }
            
            async with self.session.get(url, params=params) as resp:
                data = await resp.json()
                
                if data.get("retCode") == 0:
                    result = data.get("result", {})
                    bids = result.get("b", [])
                    asks = result.get("a", [])
                    
                    # Суммарный объём в стакане
                    total_bid_volume = sum(float(b[1]) for b in bids[:10])
                    total_ask_volume = sum(float(a[1]) for a in asks[:10])
                    
                    # Спред
                    best_bid = float(bids[0][0]) if bids else 0
                    best_ask = float(asks[0][0]) if asks else 0
                    spread = (best_ask - best_bid) / best_bid * 100 if best_bid > 0 else 0
                    
                    return {
                        "best_bid": best_bid,
                        "best_ask": best_ask,
                        "spread_pct": spread,
                        "bid_volume": total_bid_volume,
                        "ask_volume": total_ask_volume,
                        "imbalance": (total_bid_volume - total_ask_volume) / (total_bid_volume + total_ask_volume + 1)
                    }
                return None
        except Exception as e:
            logger.error(f"Orderbook error: {e}")
            return None
    
    async def validate_analysis(self, symbol: str, analysis_data: Dict) -> Dict:
        """
        Проверить данные анализа через API
        Возвращает подтверждённые данные
        """
        # Получаем реальные данные с Bybit
        real_data = await self.get_bybit_price(symbol)
        
        if not real_data:
            logger.warning(f"Could not validate {symbol}")
            return analysis_data
        
        # Проверяем расхождения
        price_diff = abs(real_data["price"] - analysis_data.get("price", 0)) / real_data["price"] * 100
        
        if price_diff > 1:
            logger.warning(f"{symbol}: Price discrepancy {price_diff:.2f}%")
        
        # Обновляем данные на реальные
        validated = analysis_data.copy()
        validated["price"] = real_data["price"]
        validated["high_24h"] = real_data["high_24h"]
        validated["low_24h"] = real_data["low_24h"]
        validated["volume_24h"] = real_data["volume_24h"]
        validated["change_24h"] = real_data["price_change_24h"]
        validated["validated"] = True
        validated["data_source"] = "bybit_api"
        
        return validated
