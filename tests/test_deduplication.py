"""Tests for deduplication: notification_key, SQLite seen/mark."""
import hashlib
from pathlib import Path

import pytest

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

import main


class TestNotificationKey:
    def test_id_key(self):
        item = {'id': 101, 'text': 'anything'}
        assert main.notification_key(item) == 'id:101'

    def test_id_zero_treated_as_falsy_uses_hash(self):
        # id=0 is falsy in Python — falls back to hash
        item = {'id': 0, 'text': 'hello', 'title': ''}
        key = main.notification_key(item)
        assert key.startswith('hash:')

    def test_hash_fallback_no_id(self):
        item = {'text': 'hello world', 'title': ''}
        key = main.notification_key(item)
        expected_hash = hashlib.md5(('hello world' + '').encode()).hexdigest()
        assert key == f'hash:{expected_hash}'

    def test_hash_is_stable(self):
        item = {'text': 'same text', 'title': 'same title'}
        assert main.notification_key(item) == main.notification_key(item)

    def test_different_text_different_hash(self):
        a = {'text': 'model sotildi'}
        b = {'text': 'moderatsiyadan o\'tdi'}
        assert main.notification_key(a) != main.notification_key(b)


class TestDatabase:
    def test_not_seen_initially(self, tmp_path):
        import sqlite3
        conn = sqlite3.connect(tmp_path / 'test.db')
        conn.execute('CREATE TABLE seen_ids (id TEXT PRIMARY KEY, seen_at TEXT)')
        conn.commit()

        assert not main.is_seen(conn, 'id:999')
        conn.close()

    def test_mark_then_seen(self, tmp_path):
        import sqlite3
        conn = sqlite3.connect(tmp_path / 'test.db')
        conn.execute('CREATE TABLE seen_ids (id TEXT PRIMARY KEY, seen_at TEXT)')
        conn.commit()

        main.mark_seen(conn, 'id:999')
        assert main.is_seen(conn, 'id:999')
        conn.close()

    def test_mark_idempotent(self, tmp_path):
        """INSERT OR IGNORE — double-mark should not raise."""
        import sqlite3
        conn = sqlite3.connect(tmp_path / 'test.db')
        conn.execute('CREATE TABLE seen_ids (id TEXT PRIMARY KEY, seen_at TEXT)')
        conn.commit()

        main.mark_seen(conn, 'id:1')
        main.mark_seen(conn, 'id:1')  # should not raise
        conn.close()

    def test_init_db_creates_table(self, tmp_path, monkeypatch):
        monkeypatch.setattr(main, 'DB_PATH', tmp_path / 'seen_ids.db')
        conn = main.init_db()
        # Should be able to query without error
        result = conn.execute('SELECT count(*) FROM seen_ids').fetchone()
        assert result[0] == 0
        conn.close()

    def test_different_keys_independent(self, tmp_path):
        import sqlite3
        conn = sqlite3.connect(tmp_path / 'test.db')
        conn.execute('CREATE TABLE seen_ids (id TEXT PRIMARY KEY, seen_at TEXT)')
        conn.commit()

        main.mark_seen(conn, 'id:1')
        assert main.is_seen(conn, 'id:1')
        assert not main.is_seen(conn, 'id:2')
        conn.close()
