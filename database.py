"""
SQLite база данных для сохранения состояния бота
"""
import sqlite3
import threading
import os
from typing import Dict, Any, Optional, List
from datetime import datetime
import json

DB_FILE = "bot_data.db"


class Database:
    """Потокобезопасная SQLite база данных"""
    
    def __init__(self, db_file: str = DB_FILE):
        self.db_file = db_file
        self.lock = threading.Lock()
        self._init_db()
    
    def _init_db(self):
        """Создать таблицы если не существуют"""
        with self.lock:
            conn = sqlite3.connect(self.db_file, check_same_thread=False)
            cursor = conn.cursor()
            
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    balance REAL DEFAULT 1000.0,
                    initial_balance REAL DEFAULT 1000.0,
                    bybit_api_key TEXT,
                    bybit_api_secret TEXT,
                    monitoring INTEGER DEFAULT 0,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS positions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    symbol TEXT,
                    direction TEXT,
                    entry_price REAL,
                    stake REAL,
                    leverage INTEGER,
                    take_profit REAL,
                    stop_loss REAL,
                    liquidation REAL,
                    open_time TEXT,
                    status TEXT DEFAULT 'OPEN',
                    alerts_sent TEXT,
                    FOREIGN KEY (user_id) REFERENCES users(user_id)
                )
            """)
            
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS trades (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    symbol TEXT,
                    direction TEXT,
                    entry_price REAL,
                    exit_price REAL,
                    stake REAL,
                    leverage INTEGER,
                    pnl REAL,
                    close_reason TEXT,
                    close_time TEXT,
                    FOREIGN KEY (user_id) REFERENCES users(user_id)
                )
            """)
            
            conn.commit()
            conn.close()
    
    def get_user(self, user_id: int) -> Optional[Dict]:
        with self.lock:
            conn = sqlite3.connect(self.db_file, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
            row = cursor.fetchone()
            conn.close()
            if row:
                return dict(row)
            return None
    
    def create_user(self, user_id: int, balance: float = 1000.0) -> None:
        with self.lock:
            conn = sqlite3.connect(self.db_file, check_same_thread=False)
            cursor = conn.cursor()
            cursor.execute("""
                INSERT OR IGNORE INTO users (user_id, balance, initial_balance)
                VALUES (?, ?, ?)
            """, (user_id, balance, balance))
            conn.commit()
            conn.close()
    
    def update_user_balance(self, user_id: int, balance: float) -> None:
        with self.lock:
            conn = sqlite3.connect(self.db_file, check_same_thread=False)
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE users SET balance = ?, updated_at = CURRENT_TIMESTAMP
                WHERE user_id = ?
            """, (balance, user_id))
            conn.commit()
            conn.close()
    
    def save_position(self, user_id: int, position: Dict) -> int:
        with self.lock:
            conn = sqlite3.connect(self.db_file, check_same_thread=False)
            cursor = conn.cursor()
            alerts_json = json.dumps(position.get("alerts_sent", []))
            cursor.execute("""
                INSERT INTO positions (user_id, symbol, direction, entry_price,
                stake, leverage, take_profit, stop_loss, liquidation, open_time,
                status, alerts_sent)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                user_id, position["symbol"], position["direction"],
                position["entry_price"], position["stake"], position["leverage"],
                position["take_profit"], position["stop_loss"], position["liquidation"],
                position["open_time"], position["status"], alerts_json
            ))
            position_id = cursor.lastrowid
            conn.commit()
            conn.close()
            return position_id
    
    def update_position_status(self, position_id: int, status: str) -> None:
        with self.lock:
            conn = sqlite3.connect(self.db_file, check_same_thread=False)
            cursor = conn.cursor()
            cursor.execute("UPDATE positions SET status = ? WHERE id = ?", (status, position_id))
            conn.commit()
            conn.close()
    
    def delete_position(self, position_id: int) -> None:
        with self.lock:
            conn = sqlite3.connect(self.db_file, check_same_thread=False)
            cursor = conn.cursor()
            cursor.execute("DELETE FROM positions WHERE id = ?", (position_id,))
            conn.commit()
            conn.close()
    
    def get_open_positions(self, user_id: int) -> List[Dict]:
        with self.lock:
            conn = sqlite3.connect(self.db_file, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM positions WHERE user_id = ? AND status = 'OPEN'", (user_id,))
            rows = cursor.fetchall()
            conn.close()
            result = []
            for row in rows:
                pos = dict(row)
                if pos.get("alerts_sent"):
                    pos["alerts_sent"] = json.loads(pos["alerts_sent"])
                else:
                    pos["alerts_sent"] = []
                result.append(pos)
            return result
    
    def save_trade(self, user_id: int, trade: Dict) -> None:
        with self.lock:
            conn = sqlite3.connect(self.db_file, check_same_thread=False)
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO trades (user_id, symbol, direction, entry_price,
                exit_price, stake, leverage, pnl, close_reason, close_time)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                user_id, trade["symbol"], trade["direction"],
                trade["entry_price"], trade["exit_price"], trade["stake"],
                trade["leverage"], trade["pnl"], trade["close_reason"],
                trade["close_time"]
            ))
            conn.commit()
            conn.close()
    
    def get_trades(self, user_id: int, limit: int = 10) -> List[Dict]:
        with self.lock:
            conn = sqlite3.connect(self.db_file, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM trades WHERE user_id = ?
                ORDER BY close_time DESC LIMIT ?
            """, (user_id, limit))
            rows = cursor.fetchall()
            conn.close()
            return [dict(row) for row in rows]
    
    def get_all_users(self) -> List[int]:
        with self.lock:
            conn = sqlite3.connect(self.db_file, check_same_thread=False)
            cursor = conn.cursor()
            cursor.execute("SELECT user_id FROM users")
            rows = cursor.fetchall()
            conn.close()
            return [row[0] for row in rows]
    
    def get_user_data(self, user_id: int) -> Dict:
        user = self.get_user(user_id)
        if not user:
            self.create_user(user_id)
            user = self.get_user(user_id)
        user["open_positions"] = self.get_open_positions(user_id)
        user["trades"] = self.get_trades(user_id)
        return user


db = Database()
