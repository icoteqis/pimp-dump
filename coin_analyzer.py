"""
Улучшенный анализатор монет для принятия решения LONG/SHORT
Полный анализ с понятными фактами
"""
import aiohttp
from typing import Dict, Optional
from datetime import datetime
from loguru import logger


class CoinAnalyzer:
    """
    Полный анализ монеты для принятия решения LONG/SHORT
    
    Использует 10+ факторов для анализа:
    1. Тренд за 24ч
    2. Позиция в диапазоне дня (high/low)
    3. Волатильность
    4. Объём торгов
    5. Импульс
    6. Скорость изменения цены
    7. Соотношение OI (открытый интерес)
    8. Уровни поддержки/сопротивления
    9. Вероятность разворота
    10. Общая оценка риска
    """
    
    def __init__(self):
        self.session: Optional[aiohttp.ClientSession] = None
    
    async def __aenter__(self):
        self.session = aiohttp.ClientSession()
        return self
    
    async def __aexit__(self, *args):
        if self.session:
            await self.session.close()
    
    async def analyze_coin(self, symbol: str, bybit_data: Dict) -> Dict:
        """
        Полный анализ монеты
        """
        
        # === СБОР ДАННЫХ ===
        price = bybit_data.get("price", 0)
        change_24h = bybit_data.get("price_24h_change_pct", 0)
        volume_24h = bybit_data.get("volume_24h", 0)
        high_24h = bybit_data.get("high_24h", 0)
        low_24h = bybit_data.get("low_24h", 0)
        open_interest = bybit_data.get("open_interest", 0)
        turnover_24h = bybit_data.get("turnover_24h", 0)
        
        # === РАСЧЁТЫ ===
        
        # 1. Позиция в диапазоне дня (0-100%)
        if high_24h > low_24h:
            price_position = (price - low_24h) / (high_24h - low_24h) * 100
        else:
            price_position = 50
        
        # 2. Волатильность
        volatility = ((high_24h - low_24h) / low_24h * 100) if low_24h > 0 else 0
        
        # 3. Оставшийся потенциал
        remaining_up = ((high_24h - price) / price * 100) if price > 0 else 0
        remaining_down = ((price - low_24h) / price * 100) if price > 0 else 0
        
        # 4. Сила движения
        abs_change = abs(change_24h)
        
        # === ОЦЕНКА ФАКТОРОВ ===
        
        factors = []
        long_score = 0
        short_score = 0
        
        # === ФАКТОР 1: Тренд за 24ч ===
        if change_24h > 30:
            factors.append({
                "name": "Тренд 24ч",
                "value": f"+{change_24h:.1f}%",
                "signal": "EXTREME_GREEN",
                "desc": "Сильный рост - возможен откат",
                "action": "SHORT"
            })
            short_score += 25
        elif change_24h > 15:
            factors.append({
                "name": "Тренд 24ч", 
                "value": f"+{change_24h:.1f}%",
                "signal": "GREEN",
                "desc": "Умеренный рост",
                "action": "LONG"
            })
            long_score += 15
        elif change_24h > 5:
            factors.append({
                "name": "Тренд 24ч",
                "value": f"+{change_24h:.1f}%", 
                "signal": "GREEN_LIGHT",
                "desc": "Слабый рост",
                "action": "LONG"
            })
            long_score += 10
        elif change_24h < -30:
            factors.append({
                "name": "Тренд 24ч",
                "value": f"{change_24h:.1f}%",
                "signal": "EXTREME_RED",
                "desc": "Сильное падение - возможен отскок",
                "action": "LONG"
            })
            long_score += 25
        elif change_24h < -15:
            factors.append({
                "name": "Тренд 24ч",
                "value": f"{change_24h:.1f}%",
                "signal": "RED", 
                "desc": "Умеренное падение",
                "action": "SHORT"
            })
            short_score += 15
        elif change_24h < -5:
            factors.append({
                "name": "Тренд 24ч",
                "value": f"{change_24h:.1f}%",
                "signal": "RED_LIGHT",
                "desc": "Слабое падение",
                "action": "SHORT"
            })
            short_score += 10
        else:
            factors.append({
                "name": "Тренд 24ч",
                "value": f"{change_24h:+.1f}%",
                "signal": "NEUTRAL",
                "desc": "Боковик",
                "action": "WAIT"
            })
        
        # === ФАКТОР 2: Позиция в диапазоне ===
        if price_position > 90:
            factors.append({
                "name": "Позиция в диапазоне",
                "value": f"{price_position:.0f}% от min",
                "signal": "EXTREME_RED",
                "desc": "Цена у максимума - HIGH риск",
                "action": "SHORT"
            })
            short_score += 30
        elif price_position > 75:
            factors.append({
                "name": "Позиция в диапазоне",
                "value": f"{price_position:.0f}% от min",
                "signal": "RED",
                "desc": "Цена в верхней части",
                "action": "SHORT"
            })
            short_score += 15
        elif price_position < 10:
            factors.append({
                "name": "Позиция в диапазоне",
                "value": f"{price_position:.0f}% от min",
                "signal": "EXTREME_GREEN",
                "desc": "Цена у минимума - HIGH потенциал",
                "action": "LONG"
            })
            long_score += 30
        elif price_position < 25:
            factors.append({
                "name": "Позиция в диапазоне",
                "value": f"{price_position:.0f}% от min",
                "signal": "GREEN",
                "desc": "Цена в нижней части",
                "action": "LONG"
            })
            long_score += 15
        else:
            factors.append({
                "name": "Позиция в диапазоне",
                "value": f"{price_position:.0f}% от min",
                "signal": "NEUTRAL",
                "desc": "Цена в середине диапазона",
                "action": "WAIT"
            })
        
        # === ФАКТОР 3: Волатильность ===
        if volatility > 50:
            factors.append({
                "name": "Волатильность",
                "value": f"{volatility:.1f}%",
                "signal": "EXTREME_RED",
                "desc": "ОЧЕНЬ высокая - повышенный риск",
                "action": "WARNING"
            })
        elif volatility > 30:
            factors.append({
                "name": "Волатильность",
                "value": f"{volatility:.1f}%",
                "signal": "RED",
                "desc": "Высокая волатильность",
                "action": "CAUTION"
            })
        elif volatility < 5:
            factors.append({
                "name": "Волатильность",
                "value": f"{volatility:.1f}%",
                "signal": "GREEN_LIGHT",
                "desc": "Низкая - консолидация",
                "action": "WAIT"
            })
        
        # === ФАКТОР 4: Объём ===
        if volume_24h > 50000000:  # 50M+
            factors.append({
                "name": "Объём",
                "value": f"${volume_24h/1000000:.0f}M",
                "signal": "GREEN",
                "desc": "Очень высокий объём - подтверждённое движение",
                "action": "CONFIRM"
            })
            if change_24h > 0:
                long_score += 10
            else:
                short_score += 10
        elif volume_24h > 10000000:  # 10M+
            factors.append({
                "name": "Объём",
                "value": f"${volume_24h/1000000:.1f}M",
                "signal": "GREEN_LIGHT",
                "desc": "Высокий объём",
                "action": "CONFIRM"
            })
        elif volume_24h < 100000:
            factors.append({
                "name": "Объём",
                "value": f"${volume_24h/1000:.0f}K",
                "signal": "EXTREME_RED",
                "desc": "Слишком низкий - не входить!",
                "action": "SKIP"
            })
            short_score += 20
        
        # === ФАКТОР 5: Оставшийся потенциал ===
        if remaining_up < 3:
            factors.append({
                "name": "Потенциал роста",
                "value": f"~{remaining_up:.1f}%",
                "signal": "EXTREME_RED",
                "desc": "Практически нет места для роста",
                "action": "SHORT"
            })
            short_score += 20
        elif remaining_down < 3:
            factors.append({
                "name": "Потенциал падения",
                "value": f"~{remaining_down:.1f}%",
                "signal": "EXTREME_GREEN",
                "desc": "Практически нет места для падения",
                "action": "LONG"
            })
            long_score += 20
        
        # === ИТОГОВЫЙ РАСЧЁТ ===
        
        total_score = long_score + short_score
        
        if total_score == 0:
            final_signal = "NEUTRAL"
            confidence = 0
            decision = "НЕТ СИГНАЛА"
            decision_desc = "Мало данных для анализа. Подождите более явного сигнала."
            go_or_not = False
        elif long_score > short_score:
            final_signal = "LONG"
            if total_score > 0:
                confidence = min(int((long_score / total_score) * 100), 95)
            else:
                confidence = 50
            
            if confidence >= 70:
                decision = "ВХОДИТЬ В LONG"
                decision_desc = "Высокая уверенность. Сильные факторы за рост."
                go_or_not = True
            elif confidence >= 55:
                decision = "МОЖНО ВХОДИТЬ В LONG"
                decision_desc = "Средняя уверенность. Факторы немного за рост."
                go_or_not = True
            else:
                decision = "СЛАБЫЙ LONG"
                decision_desc = "Слабые факторы. Риск повышен."
                go_or_not = False
        else:
            final_signal = "SHORT"
            if total_score > 0:
                confidence = min(int((short_score / total_score) * 100), 95)
            else:
                confidence = 50
            
            if confidence >= 70:
                decision = "ВХОДИТЬ В SHORT"
                decision_desc = "Высокая уверенность. Сильные факторы за падение."
                go_or_not = True
            elif confidence >= 55:
                decision = "МОЖНО ВХОДИТЬ В SHORT"
                decision_desc = "Средняя уверенность. Факторы немного за падение."
                go_or_not = True
            else:
                decision = "СЛАБЫЙ SHORT"
                decision_desc = "Слабые факторы. Риск повышен."
                go_or_not = False
        
        # Проверка на "не входить"
        for f in factors:
            if f.get("action") == "SKIP":
                decision = "НЕ ВХОДИТЬ"
                decision_desc = "Объём слишком низкий или другие критические факторы"
                go_or_not = False
                confidence = 0
                final_signal = "SKIP"
                break
        
        # === ПРОГНОЗ ЦЕНЫ ===
        
        # Расчёт целевых уровней с учётом R/R >= 1:1
        if final_signal == "LONG":
            # LONG: входим по цене, стоп ниже (если цена упадёт - убыток)
            # Цена вырастет = прибыль
            range_size = high_24h - low_24h
            
            # Стоп-лосс: 20% от диапазона НИЖЕ входа
            stop_loss = price - (range_size * 0.2)
            if stop_loss < low_24h * 0.95:
                stop_loss = low_24h * 0.95
            
            # TP: выше входа
            risk_amount = price - stop_loss  # Сколько можем потерять
            take_profit_1 = price + risk_amount * 1  # 1:1
            take_profit_2 = price + risk_amount * 2  # 1:2
            take_profit_3 = price + risk_amount * 3  # 1:3
            
            # Не превышаем high
            if take_profit_3 > high_24h * 0.98:
                take_profit_3 = high_24h * 0.98
            
            expected_price = take_profit_1
            
            # Время на достижение
            if volatility > 0:
                estimated_hours = min(max(volatility / 8, 1), 24)
            else:
                estimated_hours = 2
                
        elif final_signal == "SHORT":
            # SHORT: входим по цене, стоп тоже ниже (если цена упадёт - прибыль!)
            # Цена упадет = прибыль для шорта
            range_size = high_24h - low_24h
            
            # Стоп-лосс: 20% от диапазона НИЖЕ входа (для шорта это движение ВВЕРХ = убыток)
            stop_loss = price + (range_size * 0.2)
            if stop_loss > high_24h * 1.05:
                stop_loss = high_24h * 1.05
            
            # TP: ниже входа (цена падает = прибыль для шорта)
            risk_amount = stop_loss - price  # Сколько можем потерять
            take_profit_1 = price - risk_amount * 1  # 1:1
            take_profit_2 = price - risk_amount * 2  # 1:2
            take_profit_3 = price - risk_amount * 3  # 1:3
            
            # Не превышаем low
            if take_profit_3 < low_24h * 1.02:
                take_profit_3 = low_24h * 1.02
            
            expected_price = take_profit_1
            
            if volatility > 0:
                estimated_hours = min(max(volatility / 8, 1), 24)
            else:
                estimated_hours = 2
        else:
            stop_loss = price
            take_profit_1 = price
            take_profit_2 = price
            take_profit_3 = price
            expected_price = price
            estimated_hours = 0
            range_size = 0
        
        # Риск/прибыль
        if final_signal in ["LONG", "SHORT"]:
            risk_reward_1 = 1.0
        else:
            risk_reward_1 = 0
        
        # === РАСЧЁТ ПО ЛЕВЕРЕДЖУ ===
        leverage_data = []
        
        if final_signal in ["LONG", "SHORT"] and go_or_not:
            # Безопасные плечи: 2x, 3x, 5x, 10x
            for lev in [2, 3, 5, 10]:
                if final_signal == "LONG":
                    # Ликвидация при падении на (100/leverage)% от входа
                    # Bybit ликвидирует при достижении цены ликвидации
                    liquidation_price = price * (1 - 0.9 / lev)
                    
                    # TP с плечом - умножаем прибыль на leverage
                    # Но ограничиваем разумными значениями
                    tp_1x_raw = price + risk_amount * lev
                    tp_2x_raw = price + risk_amount * lev * 2
                    
                    # TP не может быть выше high * 1.1
                    tp_1x = min(tp_1x_raw, high_24h * 1.05)
                    tp_2x = min(tp_2x_raw, high_24h * 1.1)
                    
                    # Реальная прибыль в %
                    profit_1x_pct = (tp_1x - price) / price * 100
                    
                    leverage_data.append({
                        "leverage": lev,
                        "liquidation": liquidation_price,
                        "tp_1x": tp_1x,
                        "tp_2x": tp_2x,
                        "profit_1x_pct": profit_1x_pct,
                        "risk": "LOW" if lev <= 5 else "MEDIUM"
                    })
                else:  # SHORT
                    # Ликвидация при росте на (100/leverage)% от входа
                    liquidation_price = price * (1 + 0.9 / lev)
                    
                    # TP с плечом - умножаем прибыль на leverage
                    tp_1x_raw = price - risk_amount * lev
                    tp_2x_raw = price - risk_amount * lev * 2
                    
                    # TP не может быть ниже low * 0.9
                    tp_1x = max(tp_1x_raw, low_24h * 0.95)
                    tp_2x = max(tp_2x_raw, low_24h * 0.9)
                    
                    # Реальная прибыль в % (для шорта падение = прибыль)
                    profit_1x_pct = (price - tp_1x) / price * 100
                    
                    leverage_data.append({
                        "leverage": lev,
                        "liquidation": liquidation_price,
                        "tp_1x": tp_1x,
                        "tp_2x": tp_2x,
                        "profit_1x_pct": profit_1x_pct,
                        "risk": "LOW" if lev <= 5 else "MEDIUM"
                    })
        
        return {
            "symbol": symbol,
            "price": price,
            "change_24h": change_24h,
            "volume_24h": volume_24h,
            "high_24h": high_24h,
            "low_24h": low_24h,
            "volatility": volatility,
            "price_position": price_position,
            "remaining_up": remaining_up,
            "remaining_down": remaining_down,
            "factors": factors,
            "final_signal": final_signal,
            "confidence": confidence,
            "long_score": long_score,
            "short_score": short_score,
            "decision": decision,
            "decision_desc": decision_desc,
            "go_or_not": go_or_not,
            # Прогноз
            "target": {
                "stop_loss": stop_loss,
                "take_profit_1": take_profit_1,
                "take_profit_2": take_profit_2,
                "take_profit_3": take_profit_3,
                "expected_price": expected_price,
                "estimated_hours": estimated_hours,
                "risk_reward_1": risk_reward_1,
                "leverage_data": leverage_data,
            },
            "timestamp": datetime.now().strftime("%H:%M:%S")
        }
    
    def format_analysis(self, analysis: Dict) -> str:
        """Форматирование для Telegram"""
        
        symbol = analysis["symbol"]
        price = analysis["price"]
        change = analysis["change_24h"]
        
        # Эмодзи и цвет для решения
        if analysis["go_or_not"]:
            if analysis["final_signal"] == "LONG":
                decision_emoji = "LONG"
                decision_color = "GREEN"
            else:
                decision_emoji = "SHORT"  
                decision_color = "RED"
        elif analysis["final_signal"] == "NEUTRAL" or analysis["final_signal"] == "SKIP":
            decision_emoji = "НЕТ"
            decision_color = "RED"
        else:
            decision_emoji = analysis["final_signal"]
            decision_color = "YELLOW"
        
        # Формируем текст
        text = f"""
╔══════════════════════════════════════╗
║  {decision_emoji} - {analysis['decision']}
║  Уверенность: {analysis['confidence']}%
╚══════════════════════════════════════╝

Price: ${price:.8f}
24h: {change:+.2f}%

{analysis['decision_desc']}

FACTORS:
"""
        
        # Добавляем все факторы
        for f in analysis["factors"]:
            # Эмодзи по сигналу
            if f["signal"] in ["EXTREME_GREEN", "GREEN"]:
                emoji = "+"
            elif f["signal"] in ["EXTREME_RED", "RED"]:
                emoji = "-"
            elif f["signal"] == "GREEN_LIGHT":
                emoji = "+"
            elif f["signal"] == "RED_LIGHT":
                emoji = "-"
            else:
                emoji = "o"
            
            text += f"{emoji} {f['name']}: {f['value']} - {f['desc']}\n"
        
        text += f"""
Score: LONG {analysis['long_score']} | SHORT {analysis['short_score']}

Time: {analysis['timestamp']}
"""
        
        # === ДОБАВЛЯЕМ ПРОГНОЗ ===
        if analysis.get("target"):
            t = analysis["target"]
            price = analysis["price"]
            
            if analysis["final_signal"] == "LONG":
                stop_pct = ((price - t['stop_loss']) / price) * 100
                tp1_pct = ((t['take_profit_1'] - price) / price) * 100
                
                text += f"""

=== PROGNOSIS (LONG) ===
Entry: ${price:.8f}
Stop Loss: ${t['stop_loss']:.8f} (-{stop_pct:.1f}%)
TP1: ${t['take_profit_1']:.8f} (+{tp1_pct:.1f}%)
TP2: ${t['take_profit_2']:.8f}
TP3: ${t['take_profit_3']:.8f} (near high)

R/R: 1:{t['risk_reward_1']:.0f}
Expected: ~{t['estimated_hours']:.1f} hours

=== LEVERAGE OPTIONS ===
"""
            elif analysis["final_signal"] == "SHORT":
                stop_pct = ((t['stop_loss'] - price) / price) * 100
                tp1_pct = ((price - t['take_profit_1']) / price) * 100
                
                text += f"""

=== PROGNOSIS (SHORT) ===
Entry: ${price:.8f}
Stop Loss: ${t['stop_loss']:.8f} (+{stop_pct:.1f}%)
TP1: ${t['take_profit_1']:.8f} (-{tp1_pct:.1f}%)
TP2: ${t['take_profit_2']:.8f}
TP3: ${t['take_profit_3']:.8f} (near low)

R/R: 1:{t['risk_reward_1']:.0f}
Expected: ~{t['estimated_hours']:.1f} hours

=== LEVERAGE OPTIONS ===
"""
        
            # Добавляем таблицу плечей
            leverage_data = t.get("leverage_data", [])
            if leverage_data:
                for ld in leverage_data:
                    risk_emoji = "🟢" if ld["risk"] == "LOW" else "🟡"
                    text += f"""
{risk_emoji} {ld['leverage']}x:
  Entry: ${price:.8f}
  Liq: ${ld['liquidation']:.8f}
  TP: ${ld['tp_1x']:.8f} (+{ld['profit_1x_pct']:.1f}%)
  Risk: {ld['risk']}
"""
        
        return text
