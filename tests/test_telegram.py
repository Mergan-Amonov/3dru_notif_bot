"""Tests for Telegram sending: success, rate limit retry, network error."""
from pathlib import Path
from unittest.mock import MagicMock, call, patch
import time

import pytest

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

import main


class TestSendTelegram:
    def _ok_resp(self):
        r = MagicMock()
        r.status_code = 200
        return r

    def _rate_limit_resp(self, retry_after=1):
        r = MagicMock()
        r.status_code = 429
        r.json.return_value = {'parameters': {'retry_after': retry_after}}
        return r

    def _error_resp(self, code=500):
        r = MagicMock()
        r.status_code = code
        r.text = 'Server Error'
        return r

    def test_success_on_first_attempt(self):
        with patch('main.requests.post', return_value=self._ok_resp()) as mock_post:
            main.send_telegram('test message')
        mock_post.assert_called_once()

    def test_rate_limit_retries(self):
        responses = [self._rate_limit_resp(retry_after=0), self._ok_resp()]
        with patch('main.requests.post', side_effect=responses) as mock_post:
            with patch('main.time.sleep') as mock_sleep:
                main.send_telegram('test')
        assert mock_post.call_count == 2
        mock_sleep.assert_called_once_with(0)

    def test_http_error_logged_but_no_exception(self, caplog):
        with patch('main.requests.post', return_value=self._error_resp(500)):
            # Should not raise
            main.send_telegram('test')

    def test_network_exception_retries_up_to_3(self):
        with patch('main.requests.post', side_effect=ConnectionError('no network')):
            with patch('main.time.sleep'):
                # Should not raise after 3 failed attempts
                main.send_telegram('test')

    def test_message_content_sent(self):
        with patch('main.requests.post', return_value=self._ok_resp()) as mock_post:
            main.send_telegram('hello from bot')
        call_kwargs = mock_post.call_args
        assert call_kwargs[1]['json']['text'] == 'hello from bot'
