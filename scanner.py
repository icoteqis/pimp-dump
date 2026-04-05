"""
Скрипт для поиска и анализа Pump & Dump токенов с DexScreener
Запускать отдельно: python scanner.py
"""
import asyncio
from typing import List, Dict
from loguru import logger
from dexscreener import DexScreenerAnalyzer, KNOWN_TOKEN_ADDRESSES
from telegram_bot import TelegramNotifier
import config


async def scan_known_tokens():
    """Сканирование известных токенов"""
    analyzer = DexScreenerAnalyzer()
    results = []
    
    logger.info("Scanning known tokens...")
    
    for chain, tokens in KNOWN_TOKEN_ADDRESSES.items():
        for symbol, address in tokens.items():
            try:
                async with analyzer.api:
                    analysis = await analyzer.analyze_token(address, chain)
                    
                if analysis.get("is_pump_dump_risk"):
                    risk_score = analyzer.calculate_risk_score(analysis)
                    analysis["risk_score"] = risk_score
                    results.append(analysis)
                    logger.warning(f"⚠️ {symbol}: Risk Score = {risk_score}")
                    
            except Exception as e:
                logger.error(f"Error scanning {symbol}: {e}")
    
    return results


async def scan_bybit_top():
    """Сканирование топов Bybit с анализом DexScreener"""
    from bybit_monitor import BybitMonitor
    
    analyzer = DexScreenerAnalyzer()
    monitor = BybitMonitor()
    results = []
    
    async with monitor:
        # Получаем топы Bybit
        gainers = await monitor.get_top_gainers()
        
        for g in gainers[:10]:
            symbol = g.get("symbol", "")
            
            # Пытаемся найти на DexScreener
            search_results = await analyzer.api.search_tokens(symbol)
            
            if search_results:
                pair_address = search_results[0].get("pairAddress")
                if pair_address:
                    pair_data = await analyzer.api.get_pair_data(pair_address)
                    if pair_data:
                        analysis = analyzer._parse_pair_data(pair_data)
                        analysis["bybit_price"] = g.get("lastPrice")
                        analysis["bybit_change_24h"] = g.get("price24hPcnt")
                        
                        # Проверяем риск
                        risk_score = analyzer.calculate_risk_score(analysis)
                        analysis["risk_score"] = risk_score
                        
                        if risk_score > 50:
                            results.append(analysis)
                            logger.warning(f"⚠️ HIGH RISK: {symbol} (Score: {risk_score})")
    
    return results


async def send_alerts_to_telegram(alerts: List[Dict]):
    """Отправить алерты в Telegram"""
    if not config.TELEGRAM_BOT_TOKEN or not config.TELEGRAM_CHAT_ID:
        logger.warning("Telegram not configured")
        return
    
    notifier = TelegramNotifier(config.TELEGRAM_BOT_TOKEN, config.TELEGRAM_CHAT_ID)
    
    for alert in alerts:
        # Форматируем данные для алерта
        token_data = {
            "symbol": alert.get("symbol", ""),
            "price": alert.get("bybit_price", 0),
            "price_24h_change_pct": alert.get("bybit_change_24h", 0) * 100,
            "volume_24h": alert.get("volume_24h", 0)
        }
        
        await notifier.send_alert(token_data, "gainer", alert)


async def main():
    """Главная функция сканирования"""
    logger.add("logs/scanner_{time}.log", rotation="1 day", level="INFO")
    
    logger.info("=== Starting Pump & Dump Scanner ===")
    
    # Сканируем Bybit топы + DexScreener
    results = await scan_bybit_top()
    
    if results:
        logger.info(f"Found {len(results)} high risk tokens")
        
        # Отправляем в Telegram
        await send_alerts_to_telegram(results)
    else:
        logger.info("No high risk tokens found")


if __name__ == "__main__":
    asyncio.run(main())
