import os as _os
_BOT_DIR = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_SSD_DIR = _os.path.dirname(_BOT_DIR)
import os
import logging
import requests

OPENROUTER_API_KEY = os.environ.get('OPENROUTER_API_KEY', '')
logger = logging.getLogger(__name__)

# Функция для распознавания голосовых сообщений через OpenRouter API

def transcribe_voice(file_path):
    try:
        # Проверка ключа и файла
        if not OPENROUTER_API_KEY:
            return "Error: OPENROUTER_API_KEY is not set"
        if not os.path.isfile(file_path):
            return f"Error: file not found: {file_path}"
        # Чтение аудиофайла
        with open(file_path, 'rb') as audio_file:
            audio_data = audio_file.read()

        # Отправка запроса на OpenRouter API
        response = requests.post(
            'https://openrouter.ai/api/v1/transcribe',
            headers={'Authorization': f'Bearer {OPENROUTER_API_KEY}'},
            files={'file': ('audio.m4a', audio_data, 'audio/mp4')},
            timeout=60
        )

        # Проверка ответа
        if response.status_code == 200:
            return response.json().get('text', 'Transcription failed')
        else:
            logger.warning('Transcription HTTP %s: %s', response.status_code, response.text[:200])
            return f"Error: {response.status_code} {response.text[:200]}"
    except Exception as e:
        logger.exception('Transcription failed')
        return f"Error in transcription: {str(e)}"

# Пример использования
if __name__ == "__main__":
    test_file = f"{_SSD_DIR}/vocechat/data/upload/file/2026/12/4/049439cb-1d40-42aa-9538-4a05fe9cf671"
    print(transcribe_voice(test_file))