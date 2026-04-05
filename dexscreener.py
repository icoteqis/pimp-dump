"""
DexScreener API интеграция
Позволяет получать данные о ликвидности, объёмах, транзакциях
"""
import aiohttp
from typing import Optional, List, Dict
from loguru import logger


class DexScreenerAPI:
    """API для работы с DexScreener"""
    
    BASE_URL = "https://api.dexscreener.com/latest"
    
    def __init__(self):
        self.session: Optional[aiohttp.ClientSession] = None
    
    async def __aenter__(self):
        self.session = aiohttp.ClientSession()
        return self
    
    async def __aexit__(self, *args):
        if self.session:
            await self.session.close()
    
    async def get_token_data(self, token_address: str, chain: str = "solana") -> Optional[Dict]:
        """
        Получить данные токена по адресу
        chain: solana, ethereum, bsc, polygon, avalanche, arbitrum, base
        """
        try:
            url = f"{self.BASE_URL}/dex/tokens/{chain}/{token_address}"
            async with self.session.get(url) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return data.get("pair")
                return None
        except Exception as e:
            logger.error(f"DexScreener error: {e}")
            return None
    
    async def get_pair_data(self, pair_address: str) -> Optional[Dict]:
        """Получить данные по адресу пула"""
        try:
            url = f"{self.BASE_URL}/dex/pairs/{pair_address}"
            async with self.session.get(url) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return data.get("pair")
                return None
        except Exception as e:
            logger.error(f"DexScreener pair error: {e}")
            return None
    
    async def search_tokens(self, query: str) -> List[Dict]:
        """Поиск токенов по названию/символу"""
        try:
            url = f"{self.BASE_URL}/search"
            params = {"q": query}
            async with self.session.get(url, params=params) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return data.get("pairs", [])
                return []
        except Exception as e:
            logger.error(f"DexScreener search error: {e}")
            return []
    
    async def get_token_orders(self, pair_address: str) -> Optional[Dict]:
        """Получить ордера (ликвидность)"""
        try:
            url = f"{self.BASE_URL}/orders/{pair_address}"
            async with self.session.get(url) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return data
                return None
        except Exception as e:
            logger.error(f"DexScreener orders error: {e}")
            return None
    
    async def get_recent_orders(self, pair_address: str, limit: int = 50) -> List[Dict]:
        """Получить последние ордера (покупки/продажи)"""
        try:
            url = f"{self.BASE_URL}/orders/{pair_address}"
            params = {"limit": limit}
            async with self.session.get(url, params=params) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return data.get("orders", [])
                return []
        except Exception as e:
            logger.error(f"DexScreener recent orders error: {e}")
            return []


class DexScreenerAnalyzer:
    """Анализ данных DexScreener для детекции Pump & Dump"""
    
    def __init__(self):
        self.api = DexScreenerAPI()
    
    async def analyze_token(self, token_address: str, chain: str = "solana") -> Dict:
        """Полный анализ токена"""
        pair = await self.api.get_token_data(token_address, chain)
        
        if not pair:
            return {"error": "Token not found"}
        
        return self._parse_pair_data(pair)
    
    def _parse_pair_data(self, pair: Dict) -> Dict:
        """Парсинг данных пула"""
        base_token = pair.get("baseToken", {})
        quote_token = pair.get("quoteToken", {})
        liquidity = pair.get("liquidity", {})
        txns = pair.get("txns", {})
        
        # Анализ транзакций
        buys_5m = txns.get("h5", {}).get("buys", 0)
        sells_5m = txns.get("h5", {}).get("sells", 0)
        buys_1h = txns.get("h1", {}).get("buys", 0)
        sells_1h = txns.get("h1", {}).get("sells", 0)
        
        # Соотношение покупок/продаж
        buy_sell_ratio_5m = buys_5m / (sells_5m + 1)
        buy_sell_ratio_1h = buys_1h / (sells_1h + 1)
        
        # Детекция паттернов
        signals = []
        
        if buy_sell_ratio_5m > 3:
            signals.append("strong_buy_pressure_5m")
        if buy_sell_ratio_5m < 0.33:
            signals.append("strong_sell_pressure_5m")
        if buy_sell_ratio_1h > 2:
            signals.append("strong_buy_pressure_1h")
        if buy_sell_ratio_1h < 0.5:
            signals.append("strong_sell_pressure_1h")
            
        # Низкая ликвидность
        usd_liquidity = liquidity.get("usd", 0)
        if usd_liquidity < 10000:
            signals.append("low_liquidity")
        elif usd_liquidity < 50000:
            signals.append("medium_liquidity")
            
        # Высокий объём
        volume_24h = pair.get("volume", {}).get("h24", 0)
        if volume_24h > 100000:
            signals.append("high_volume")
            
        return {
            "symbol": base_token.get("symbol", ""),
            "name": base_token.get("name", ""),
            "address": base_token.get("address", ""),
            "price": pair.get("price", {}).get("raw", 0),
            "price_change_5m": pair.get("priceChange", {}).get("m5", 0),
            "price_change_1h": pair.get("priceChange", {}).get("h1", 0),
            "price_change_24h": pair.get("priceChange", {}).get("h24", 0),
            "liquidity_usd": usd_liquidity,
            "liquidity_quote": liquidity.get("quoteToken", 0),
            "volume_24h": volume_24h,
            "txns_5m": {"buys": buys_5m, "sells": sells_5m},
            "txns_1h": {"buys": buys_1h, "sells": sells_1h},
            "buy_sell_ratio_5m": buy_sell_ratio_5m,
            "buy_sell_ratio_1h": buy_sell_ratio_1h,
            "pair_address": pair.get("pairAddress", ""),
            "dex_id": pair.get("dexId", ""),
            "signals": signals,
            "is_pump_dump_risk": len(signals) >= 2 and usd_liquidity < 50000
        }
    
    async def get_top_pairs(self, chain: str = "solana", limit: int = 20) -> List[Dict]:
        """Получить топ пар по объёму"""
        try:
            # Используем поиск, чтобы получить популярные пары
            # Для реального API нужно использовать их endpoints
            url = f"{self.BASE_URL}/tokens/{chain}"
            async with self.session.get(url) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    pairs = data.get("pairs", [])[:limit]
                    return [self._parse_pair_data(p) for p in pairs]
                return []
        except Exception as e:
            logger.error(f"Error getting top pairs: {e}")
            return []
    
    async def find_new_pairs(self, chain: str = "solana") -> List[Dict]:
        """Найти новые пары (недавно созданные)"""
        # Сортируем по возрасту пула
        pairs = await self.get_top_pairs(chain, limit=50)
        return [p for p in pairs if p.get("age") == "new"]
    
    def calculate_risk_score(self, analysis: Dict) -> int:
        """
        Расчёт уровня риска (0-100)
        Используется для оценки Pump & Dump вероятности
        """
        score = 0
        
        signals = analysis.get("signals", [])
        
        # Паттерны повышают риск
        if "strong_buy_pressure_5m" in signals:
            score += 20
        if "strong_sell_pressure_5m" in signals:
            score += 25
        if "low_liquidity" in signals:
            score += 30
        if "medium_liquidity" in signals:
            score += 15
        if analysis.get("price_change_5m", 0) > 20:
            score += 20
        if analysis.get("price_change_5m", 0) < -20:
            score += 25
            
        return min(score, 100)


# Утилиты для поиска токенов
CHAIN_MAPPINGS = {
    "solana": "solana",
    "ethereum": "ethereum", 
    "bsc": "bsc",
    "polygon": "polygon",
    "avalanche": "avalanche",
    "arbitrum": "arbitrum",
    "base": "base"
}

# Популярные свап-токены (для примера)
KNOWN_TOKEN_ADDRESSES = {
    "solana": {
        "BONK": "DezXAZ8z7PnrnzjzT21F4s1Tw4vCxgFwh5a9hN1xKM3",
        "WIF": "85VBFQZC9TZkfaptBWqv14ALD9fJNUKtWA41kh69teRP", 
        "PEPE": "EdAhRaSyG2J1fR3x6xVVD1q4xjuM3xq3vKf7p4xYvK3M",
        "BOOK OF MEME": "AMpC4x7wXP4kYpP8xVvJ2zK3yN5mP6qR1tU9wXyZ4vW3F",
    }
}
