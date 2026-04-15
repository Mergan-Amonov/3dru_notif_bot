"""
.env faylini xavfsiz yaratish uchun yordamchi script.
Terminalda ishlatiladi: python setup_env.py
Kredensialllar ekranda ko'rinmaydi (getpass ishlatiladi).
"""
import getpass
from pathlib import Path

BASE = Path(__file__).parent
ENV_PATH = BASE / '.env'

if ENV_PATH.exists():
    print(f'.env allaqachon mavjud: {ENV_PATH}')
    overwrite = input('Qayta yozasizmi? (y/N): ').strip().lower()
    if overwrite != 'y':
        print('Bekor qilindi.')
        raise SystemExit

print('\n3ddd.ru Telegram Bot — .env sozlash\n')
login    = input('3ddd.ru email: ').strip()
password = getpass.getpass('3ddd.ru parol (ko\'rinmaydi): ')
tg_token = getpass.getpass('Telegram bot token (ko\'rinmaydi): ')
chat_id  = input('Telegram chat ID: ').strip()

ENV_PATH.write_text(
    f'LOGIN={login}\n'
    f'PASSWORD={password}\n'
    f'TELEGRAM_TOKEN={tg_token}\n'
    f'CHAT_ID={chat_id}\n',
    encoding='utf-8',
)
print(f'\n.env yaratildi: {ENV_PATH}')
print('Endi: python main.py')
