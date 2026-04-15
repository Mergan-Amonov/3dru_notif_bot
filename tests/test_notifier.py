"""Tests for notification fetching and text parsing."""
import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

import main


FIXTURES = Path(__file__).parent / 'fixtures' / 'notifications_sample.json'


class TestFetchNotifications:
    def _mock_get(self, payload, status=200):
        mock_resp = MagicMock()
        mock_resp.status_code = status
        mock_resp.json.return_value = payload
        mock_resp.text = str(payload)
        return mock_resp

    def test_returns_list_directly(self):
        data = [{'id': 1, 'text': 'hello'}]
        with patch('main.requests.get', return_value=self._mock_get(data)):
            result = main.fetch_notifications('token')
        assert result == data

    def test_unwraps_items_key(self):
        data = {'items': [{'id': 2, 'text': 'world'}]}
        with patch('main.requests.get', return_value=self._mock_get(data)):
            result = main.fetch_notifications('token')
        assert result == data['items']

    def test_unwraps_notifications_key(self):
        data = {'notifications': [{'id': 3, 'text': 'test'}]}
        with patch('main.requests.get', return_value=self._mock_get(data)):
            result = main.fetch_notifications('token')
        assert result == data['notifications']

    def test_401_raises_permission_error(self):
        with patch('main.requests.get', return_value=self._mock_get({}, status=401)):
            with pytest.raises(PermissionError):
                main.fetch_notifications('bad_token')

    def test_500_raises_runtime_error(self):
        with patch('main.requests.get', return_value=self._mock_get({}, status=500)):
            with pytest.raises(RuntimeError):
                main.fetch_notifications('token')

    def test_fixture_parses_correctly(self):
        """Smoke test: fixture JSON loads and matches expected shape."""
        items = json.loads(FIXTURES.read_text())
        assert len(items) == 3
        assert all('id' in item and 'text' in item for item in items)


class TestNotificationText:
    def test_strips_html_tags(self):
        item = {'id': 1, 'text': '<p>Sizning <strong>model</strong> sotildi.</p>'}
        result = main.notification_text(item)
        assert result == 'Sizning model sotildi.'
        assert '<' not in result

    def test_uses_title_fallback(self):
        item = {'id': 1, 'title': 'Yangi xabar'}
        result = main.notification_text(item)
        assert result == 'Yangi xabar'

    def test_fallback_to_id_when_no_text(self):
        item = {'id': 42}
        result = main.notification_text(item)
        assert '42' in result

    def test_whitespace_stripped(self):
        item = {'text': '  \n  hello  \n  '}
        result = main.notification_text(item)
        assert result == 'hello'
