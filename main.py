"""
3ddd.ru Telegram Notification Bot
Polls /api/notifier/list and forwards new notifications to Telegram.
Run every 5 minutes via Windows Task Scheduler.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import sqlite3
import sys
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path

import psutil
import requests
from dotenv import load_dotenv

# ── Paths (all absolute — Task Scheduler CWD is not the script dir) ──────────
BASE = Path(__file__).parent
DB_PATH     = BASE / 'seen_ids.db'
TOKENS_PATH = BASE / 'tokens.json'
LOG_PATH    = BASE / 'bot.log'
LOCK_PATH   = BASE / 'bot.lock'

# ── Config ────────────────────────────────────────────────────────────────────
load_dotenv(BASE / '.env')
LOGIN          = os.environ['LOGIN']
PASSWORD       = os.environ['PASSWORD']
TELEGRAM_TOKEN = os.environ['TELEGRAM_TOKEN']
CHAT_ID        = os.environ['CHAT_ID']

BASE_URL          = 'https://3ddd.ru'
AUTH_URL          = 'https://auth.3ddd.ru'
NOTIFIER_URL      = 'https://notifier.3ddd.ru'
HEADERS = {
    'User-Agent': (
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
        'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36'
    ),
    'Content-Type': 'application/json',
    'Accept': 'application/json, text/plain, */*',
    'Origin': BASE_URL,
    'Referer': f'{BASE_URL}/auth/login',
}

# ── Logging ───────────────────────────────────────────────────────────────────
_handler = RotatingFileHandler(LOG_PATH, maxBytes=1_000_000, backupCount=3, encoding='utf-8')
logging.basicConfig(
    handlers=[_handler],
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
)
log = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# Lock file — prevents two instances running at the same time.
# Handles stale locks left by a killed/hibernated process via PID check.
# ─────────────────────────────────────────────────────────────────────────────
def acquire_lock() -> bool:
    if LOCK_PATH.exists():
        try:
            pid = int(LOCK_PATH.read_text().strip())
            if psutil.pid_exists(pid):
                log.info('Another instance is running (PID %d). Exiting.', pid)
                return False
            log.warning('Stale lock (PID %d not alive). Removing.', pid)
            LOCK_PATH.unlink()
        except (ValueError, OSError):
            LOCK_PATH.unlink(missing_ok=True)
    LOCK_PATH.write_text(str(os.getpid()))
    return True


def release_lock() -> None:
    LOCK_PATH.unlink(missing_ok=True)


# ─────────────────────────────────────────────────────────────────────────────
# SQLite — seen notification IDs so we never send duplicates.
# ─────────────────────────────────────────────────────────────────────────────
def init_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        'CREATE TABLE IF NOT EXISTS seen_ids (id TEXT PRIMARY KEY, seen_at TEXT)'
    )
    conn.commit()
    return conn


def is_seen(conn: sqlite3.Connection, key: str) -> bool:
    return conn.execute('SELECT 1 FROM seen_ids WHERE id=?', (key,)).fetchone() is not None


def mark_seen(conn: sqlite3.Connection, key: str) -> None:
    conn.execute('INSERT OR IGNORE INTO seen_ids VALUES (?, datetime("now"))', (key,))
    conn.commit()


# ─────────────────────────────────────────────────────────────────────────────
# JWT token storage
# ─────────────────────────────────────────────────────────────────────────────
def load_tokens() -> dict:
    try:
        if TOKENS_PATH.exists():
            return json.loads(TOKENS_PATH.read_text())
    except Exception:
        pass
    return {}


def save_tokens(token: str, refresh: str) -> None:
    existing = load_tokens()
    TOKENS_PATH.write_text(json.dumps({
        'token': token,
        'refresh_token': refresh,
        'cookies': existing.get('cookies', {}),
    }, indent=2))


def load_cookies() -> dict:
    return load_tokens().get('cookies', {})


# ─────────────────────────────────────────────────────────────────────────────
# Auth — login + token refresh
# ─────────────────────────────────────────────────────────────────────────────
def login() -> tuple[str, str]:
    """POST /api/auth/login_check → (token, refresh_token). Raises on failure."""
    log.info('Logging in...')
    resp = requests.post(
        f'{AUTH_URL}/api/auth/login_check',
        headers=HEADERS,
        json={'email': LOGIN, 'password': PASSWORD},
        timeout=15,
    )
    if resp.status_code not in (200, 201):
        raise RuntimeError(f'Login failed HTTP {resp.status_code}: {resp.text[:300]}')
    data = resp.json()
    token   = data.get('token') or data.get('access_token', '')
    refresh = data.get('refresh_token') or data.get('refreshToken', '')
    if not token:
        raise RuntimeError(f'No token in login response: {data}')
    save_tokens(token, refresh)
    log.info('Login OK.')
    return token, refresh


def do_refresh(refresh: str) -> tuple[str, str]:
    """POST /api/token/refresh → (token, refresh_token). Raises on failure."""
    log.info('Refreshing token...')
    resp = requests.post(
        f'{AUTH_URL}/api/token/refresh',
        headers=HEADERS,
        cookies=load_cookies(),
        json={'refresh_token': refresh},
        timeout=15,
    )
    if resp.status_code not in (200, 201):
        raise RuntimeError(f'Refresh failed HTTP {resp.status_code}')
    data = resp.json()
    token      = data.get('token') or data.get('access_token', '')
    new_refresh = data.get('refresh_token') or data.get('refreshToken', refresh)
    save_tokens(token, new_refresh)
    log.info('Token refreshed OK.')
    return token, new_refresh


def get_valid_token() -> tuple[str, str]:
    """Return a fresh (token, refresh_token), trying refresh before full login."""
    tokens = load_tokens()
    if not tokens.get('token') and not tokens.get('refresh_token'):
        raise RuntimeError(
            'tokens.json topilmadi. Brauzerdan tokenni oling:\n'
            '  python get_token.py'
        )
    if tokens.get('refresh_token'):
        try:
            return do_refresh(tokens['refresh_token'])
        except Exception as exc:
            log.warning('Refresh failed (%s). Mavjud tokenni ishlatamiz.', exc)
    # refresh ishlamasa — mavjud tokenni to'g'ridan-to'g'ri ishlatamiz
    return tokens['token'], tokens.get('refresh_token', '')


# ─────────────────────────────────────────────────────────────────────────────
# Notifications
# ─────────────────────────────────────────────────────────────────────────────
def fetch_notifications(token: str) -> list[dict]:
    """POST /api/notifier/list → list of notification dicts."""
    resp = requests.post(
        f'{NOTIFIER_URL}/api/notifier/list',
        headers={**HEADERS, 'Authorization': f'Bearer {token}'},
        cookies=load_cookies(),
        json={},
        timeout=15,
    )
    if resp.status_code == 401:
        raise PermissionError('Token expired (401)')
    if resp.status_code != 200:
        raise RuntimeError(f'Notifier API error {resp.status_code}: {resp.text[:200]}')
    data = resp.json()
    if isinstance(data, list):
        return data
    # Handle {"items": [...]} or {"notifications": [...]} wrapper
    return data.get('items') or data.get('notifications') or []


def notification_key(item: dict) -> str:
    """Stable dedup key. Uses 'id' if present, else MD5 of text."""
    if item.get('id'):
        return f'id:{item["id"]}'
    text = str(item.get('text', '')) + str(item.get('title', ''))
    return f'hash:{hashlib.md5(text.encode()).hexdigest()}'


def notification_text(item: dict) -> str:
    """Strip HTML tags from notification text for Telegram display."""
    raw = item.get('text', '') or item.get('title', '') or f'Yangi xabar (ID: {item.get("id", "?")})'
    return re.sub(r'<[^>]+>', '', raw).strip()


def mark_read(token: str, notif_id: object) -> None:
    try:
        requests.post(
            f'{NOTIFIER_URL}/api/notifier/mark',
            headers={**HEADERS, 'Authorization': f'Bearer {token}'},
            json={'id': notif_id},
            timeout=10,
        )
    except Exception as exc:
        log.warning('Could not mark notification %s as read: %s', notif_id, exc)


# ─────────────────────────────────────────────────────────────────────────────
# Telegram
# ─────────────────────────────────────────────────────────────────────────────
def send_telegram(text: str) -> None:
    url = f'https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage'
    for attempt in range(3):
        try:
            r = requests.post(
                url,
                json={'chat_id': CHAT_ID, 'text': text},
                timeout=15,
            )
            if r.status_code == 429:
                wait = r.json().get('parameters', {}).get('retry_after', 30)
                log.warning('Telegram rate limit — waiting %ds...', wait)
                time.sleep(wait)
                continue
            if r.status_code != 200:
                log.error('Telegram HTTP %d: %s', r.status_code, r.text[:200])
            return
        except Exception as exc:
            log.error('Telegram send attempt %d failed: %s', attempt + 1, exc)
            time.sleep(5)


def send_error(msg: str) -> None:
    try:
        send_telegram(f'Bot xatosi: {msg}')
    except Exception:
        pass


# ─────────────────────────────────────────────────────────────────────────────
# Main
# ─────────────────────────────────────────────────────────────────────────────
def run() -> None:
    log.info('=== run started ===')

    # Auth
    try:
        token, _ = get_valid_token()
    except Exception as exc:
        log.error('Auth failed: %s', exc)
        send_error(f'Login xatosi: {exc}')
        return

    # Fetch
    try:
        notifications = fetch_notifications(token)
    except PermissionError:
        log.info('Token expired during fetch — re-logging in...')
        try:
            token, _ = login()
            notifications = fetch_notifications(token)
        except Exception as exc:
            log.error('Re-auth failed: %s', exc)
            send_error(f'Qayta login xatosi: {exc}')
            return
    except Exception as exc:
        log.error('Fetch error: %s', exc)
        send_error(f'Xabarlarni olishda xato: {exc}')
        return

    log.info('API returned %d notification(s).', len(notifications))

    # Dedup + send
    conn = init_db()
    sent = 0

    for item in notifications:
        key = notification_key(item)
        if is_seen(conn, key):
            continue
        text = notification_text(item)

        # Atomic order: mark DB first, then send Telegram.
        # If Telegram fails the notification stays seen — avoids double-send.
        mark_seen(conn, key)
        send_telegram(f'3ddd.ru:\n{text}')
        mark_read(token, item.get('id', ''))
        sent += 1
        log.info('Sent: %s', key)

    conn.close()
    log.info('%d new notification(s) sent. === run done ===', sent)


if __name__ == '__main__':
    if not acquire_lock():
        sys.exit(0)
    try:
        run()
    except Exception as exc:
        log.exception('Unhandled error: %s', exc)
        send_error(str(exc))
    finally:
        release_lock()
