"""
3ddd.ru tokenini va cookie larni brauzerdan olib tokens.json ga saqlash.

Ishlatish:
  python get_token.py
"""
import json
from pathlib import Path

BASE = Path(__file__).parent
TOKENS_PATH = BASE / 'tokens.json'

print("""
=== 3ddd.ru Token Setup ===

1. Brauzerda https://3ddd.ru ga kiring (login qiling)
2. F12 → Console tab
3. Quyidagi buyruqlarni yozing va Enter bosing:

   localStorage.getItem('skyAuthToken')

   localStorage.getItem('skyRefreshToken')

   document.cookie

4. Har birining natijasini nusxa oling (tirnoqsiz)
""")

token   = input("skyAuthToken   : ").strip().strip('"').strip("'")
refresh = input("skyRefreshToken: ").strip().strip('"').strip("'")
raw_cookie = input("document.cookie: ").strip().strip('"').strip("'")

if not token:
    print("Token bo'sh. Qayta urinib ko'ring.")
    raise SystemExit(1)

# Parse cookie string into dict
cookies = {}
for part in raw_cookie.split(';'):
    part = part.strip()
    if '=' in part:
        k, _, v = part.partition('=')
        cookies[k.strip()] = v.strip()

TOKENS_PATH.write_text(json.dumps({
    'token': token,
    'refresh_token': refresh,
    'cookies': cookies,
}, indent=2))

print(f"\nSaqlandi: {TOKENS_PATH}")
print(f"Cookie lar: {list(cookies.keys())}")
print("Endi bot ishlaydi: python main.py")
