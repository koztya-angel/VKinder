import os
from dotenv import load_dotenv

load_dotenv()

GROUP_TOKEN = os.getenv('GROUP_TOKEN')
USER_TOKEN = os.getenv('USER_TOKEN')
GROUP_ID_STR = os.getenv('GROUP_ID')

if not GROUP_TOKEN:
    raise ValueError("❌ Отсутствует GROUP_TOKEN в .env")
if not USER_TOKEN:
    raise ValueError("❌ Отсутствует USER_TOKEN в .env")
if not GROUP_ID_STR:
    raise ValueError("❌ Отсутствует GROUP_ID в .env")

try:
    GROUP_ID = int(GROUP_ID_STR)
except ValueError:
    raise ValueError("❌ GROUP_ID должен быть целым числом")