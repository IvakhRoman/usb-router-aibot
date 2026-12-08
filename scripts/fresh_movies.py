import os as _os
_BOT_DIR = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_SSD_DIR = _os.path.dirname(_BOT_DIR)
import sys; sys.path.insert(0, f'{_BOT_DIR}'); from addons.error_logger import log_error
import requests

def get_new_movies():
    url = 'https://new-rutor.org'
    try:
        response = requests.get(url)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as e:
        print(f'Ошибка при получении данных: {e}'); log_error(e)