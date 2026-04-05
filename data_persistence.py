"""
Сохранение и загрузка данных пользователей
"""
import json
import os
from datetime import datetime
from typing import Dict, Any

DATA_FILE = "user_data.json"


def save_data(user_data: Dict[int, Dict]) -> None:
    """Сохранить данные в файл"""
    try:
        # Сериализуем данные
        serializable_data = {}
        for user_id, data in user_data.items():
            serializable_data[str(user_id)] = data
        
        with open(DATA_FILE, 'w', encoding='utf-8') as f:
            json.dump(serializable_data, f, indent=2, ensure_ascii=False, default=str)
    except Exception as e:
        print(f"Error saving data: {e}")


def load_data() -> Dict[int, Dict]:
    """Загрузить данные из файла"""
    try:
        if os.path.exists(DATA_FILE):
            with open(DATA_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            # Конвертируем ключи обратно в int
            result = {}
            for user_id_str, user_info in data.items():
                try:
                    user_id = int(user_id_str)
                    result[user_id] = user_info
                except:
                    pass
            return result
    except Exception as e:
        print(f"Error loading data: {e}")
    return {}


def backup_data(user_data: Dict[int, Dict]) -> None:
    """Создать бэкап данных"""
    try:
        backup_file = f"user_data_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        
        serializable_data = {}
        for user_id, data in user_data.items():
            serializable_data[str(user_id)] = data
        
        with open(backup_file, 'w', encoding='utf-8') as f:
            json.dump(serializable_data, f, indent=2, ensure_ascii=False, default=str)
    except Exception as e:
        print(f"Error creating backup: {e}")
