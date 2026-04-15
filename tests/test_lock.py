"""Tests for lock file: parallel block, stale PID cleanup."""
import os
from pathlib import Path
from unittest.mock import patch

import pytest

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

import main


class TestLock:
    def test_acquires_when_no_lock(self, tmp_path, monkeypatch):
        lock = tmp_path / 'bot.lock'
        monkeypatch.setattr(main, 'LOCK_PATH', lock)
        assert main.acquire_lock() is True
        assert lock.exists()
        assert lock.read_text().strip() == str(os.getpid())
        main.release_lock()

    def test_blocks_when_live_pid(self, tmp_path, monkeypatch):
        lock = tmp_path / 'bot.lock'
        monkeypatch.setattr(main, 'LOCK_PATH', lock)
        # Write our own PID — we are definitely alive
        lock.write_text(str(os.getpid()))

        with patch('main.psutil.pid_exists', return_value=True):
            result = main.acquire_lock()

        assert result is False

    def test_removes_stale_lock(self, tmp_path, monkeypatch):
        lock = tmp_path / 'bot.lock'
        monkeypatch.setattr(main, 'LOCK_PATH', lock)
        lock.write_text('99999999')  # very unlikely real PID

        with patch('main.psutil.pid_exists', return_value=False):
            result = main.acquire_lock()

        assert result is True
        # New PID should be written
        assert lock.read_text().strip() == str(os.getpid())
        main.release_lock()

    def test_corrupt_lock_removed(self, tmp_path, monkeypatch):
        lock = tmp_path / 'bot.lock'
        monkeypatch.setattr(main, 'LOCK_PATH', lock)
        lock.write_text('not-a-pid')

        result = main.acquire_lock()
        assert result is True
        main.release_lock()

    def test_release_removes_lock(self, tmp_path, monkeypatch):
        lock = tmp_path / 'bot.lock'
        monkeypatch.setattr(main, 'LOCK_PATH', lock)
        main.acquire_lock()
        assert lock.exists()
        main.release_lock()
        assert not lock.exists()

    def test_release_idempotent(self, tmp_path, monkeypatch):
        lock = tmp_path / 'bot.lock'
        monkeypatch.setattr(main, 'LOCK_PATH', lock)
        # release when no lock — should not raise
        main.release_lock()
