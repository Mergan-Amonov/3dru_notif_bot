"""Tests for auth flow: login, token refresh, get_valid_token."""
import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

# Add parent to path so we can import main
import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

import main


class TestLogin:
    def test_login_success(self, tmp_path, monkeypatch):
        monkeypatch.setattr(main, 'TOKENS_PATH', tmp_path / 'tokens.json')
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {'token': 'abc123', 'refresh_token': 'refresh456'}

        with patch('main.requests.post', return_value=mock_resp):
            token, refresh = main.login()

        assert token == 'abc123'
        assert refresh == 'refresh456'
        saved = json.loads((tmp_path / 'tokens.json').read_text())
        assert saved['token'] == 'abc123'

    def test_login_http_error_raises(self, monkeypatch):
        mock_resp = MagicMock()
        mock_resp.status_code = 403
        mock_resp.text = 'Forbidden'

        with patch('main.requests.post', return_value=mock_resp):
            with pytest.raises(RuntimeError, match='Login failed HTTP 403'):
                main.login()

    def test_login_no_token_raises(self, monkeypatch):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {'error': 'bad credentials'}

        with patch('main.requests.post', return_value=mock_resp):
            with pytest.raises(RuntimeError, match='No token'):
                main.login()

    def test_login_access_token_field(self, tmp_path, monkeypatch):
        """Some JWT servers return 'access_token' instead of 'token'."""
        monkeypatch.setattr(main, 'TOKENS_PATH', tmp_path / 'tokens.json')
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {'access_token': 'xyz', 'refreshToken': 'rr'}

        with patch('main.requests.post', return_value=mock_resp):
            token, refresh = main.login()

        assert token == 'xyz'
        assert refresh == 'rr'


class TestRefresh:
    def test_refresh_success(self, tmp_path, monkeypatch):
        monkeypatch.setattr(main, 'TOKENS_PATH', tmp_path / 'tokens.json')
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {'token': 'newtoken', 'refresh_token': 'newrefresh'}

        with patch('main.requests.post', return_value=mock_resp):
            token, refresh = main.do_refresh('oldrefresh')

        assert token == 'newtoken'
        assert refresh == 'newrefresh'

    def test_refresh_failure_raises(self):
        mock_resp = MagicMock()
        mock_resp.status_code = 401

        with patch('main.requests.post', return_value=mock_resp):
            with pytest.raises(RuntimeError, match='Refresh failed'):
                main.do_refresh('badrefresh')


class TestGetValidToken:
    def test_uses_refresh_when_available(self, tmp_path, monkeypatch):
        monkeypatch.setattr(main, 'TOKENS_PATH', tmp_path / 'tokens.json')
        (tmp_path / 'tokens.json').write_text(
            json.dumps({'token': 'old', 'refresh_token': 'r123'})
        )

        with patch('main.do_refresh', return_value=('fresh', 'newr')) as mock_refresh:
            token, _ = main.get_valid_token()

        mock_refresh.assert_called_once_with('r123')
        assert token == 'fresh'

    def test_falls_back_to_login_if_refresh_fails(self, tmp_path, monkeypatch):
        monkeypatch.setattr(main, 'TOKENS_PATH', tmp_path / 'tokens.json')
        (tmp_path / 'tokens.json').write_text(
            json.dumps({'token': 'old', 'refresh_token': 'r123'})
        )

        with patch('main.do_refresh', side_effect=RuntimeError('expired')):
            with patch('main.login', return_value=('logintoken', 'loginrefresh')) as mock_login:
                token, _ = main.get_valid_token()

        mock_login.assert_called_once()
        assert token == 'logintoken'

    def test_no_refresh_token_goes_straight_to_login(self, tmp_path, monkeypatch):
        monkeypatch.setattr(main, 'TOKENS_PATH', tmp_path / 'tokens.json')

        with patch('main.login', return_value=('t', 'r')) as mock_login:
            main.get_valid_token()

        mock_login.assert_called_once()
