from unittest.mock import Mock

import pytest
import requests

from holiday_scraper.http import HttpClient

URL = "https://example.com/data"


def make_response(
    content: bytes = b'{"value": 42}',
    status: int = 200,
) -> requests.Response:
    response = requests.Response()
    response.status_code = status
    response._content = content
    response.url = URL

    return response


@pytest.fixture
def client(tmp_path):
    client = HttpClient(
        cache_dir=tmp_path,
        delay=0,
        offline=False,
        allowed_origins={"https://example.com"},
    )

    yield client

    client.close()


def test_offline_cache_miss(client, monkeypatch):
    client.offline = True

    request = Mock()
    monkeypatch.setattr(client.session, "get", request)

    with pytest.raises(FileNotFoundError):
        client.get(URL)

    request.assert_not_called()


def test_disabled_source(client, monkeypatch):
    request = Mock()
    monkeypatch.setattr(client.session, "get", request)

    with pytest.raises(PermissionError):
        client.get("https://other.example.com/data")

    request.assert_not_called()


def test_cache_hit(client, monkeypatch):
    request = Mock(return_value=make_response())
    monkeypatch.setattr(client.session, "get", request)

    first = client.get_json(URL)

    client.offline = True

    second = client.get_json(URL)

    assert first == second == {"value": 42}
    request.assert_called_once()


def test_cache_different_parameters(client, monkeypatch):
    request = Mock(
        side_effect=[
            make_response(b"Page 1"),
            make_response(b"Page 2"),
        ]
    )

    monkeypatch.setattr(client.session, "get", request)

    first = client.get_html(URL, params={"page": 1})
    second = client.get_html(URL, params={"page": 2})
    cached = client.get_html(URL, params={"page": 1})

    assert first == cached == "Page 1"
    assert second == "Page 2"
    assert request.call_count == 2


@pytest.mark.parametrize("status", [403, 429, 302])
def test_http_errors(client, monkeypatch, status):
    request = Mock(return_value=make_response(status=status))
    monkeypatch.setattr(client.session, "get", request)

    with pytest.raises(requests.HTTPError):
        client.get(URL)

    request.assert_called_once()

    assert list(client.cache_dir.iterdir()) == []


def test_request_delay(client, monkeypatch):
    client.delay = 1.0

    clock = Mock(side_effect=[100.0, 100.25, 101.0])
    sleep = Mock()

    monkeypatch.setattr("holiday_scraper.http.time.monotonic", clock)
    monkeypatch.setattr("holiday_scraper.http.time.sleep", sleep)

    client._wait()
    client._wait()

    sleep.assert_called_once_with(0.75)
