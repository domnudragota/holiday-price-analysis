from unittest.mock import Mock

import pytest
import requests

from holiday_scraper.http import HttpClient, RequestBudgetExceeded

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


def test_request_budget(client, monkeypatch):
    client.max_requests = 2

    request = Mock(return_value=make_response())
    monkeypatch.setattr(client.session, "get", request)

    client.get(URL, params={"page": 1})
    client.get(URL, params={"page": 2})

    with pytest.raises(RequestBudgetExceeded):
        client.get(URL, params={"page": 3})

    assert client.request_count == 2
    assert request.call_count == 2


def test_cache_hit_after_budget_exhaustion(client, monkeypatch):
    client.max_requests = 1

    request = Mock(return_value=make_response())
    monkeypatch.setattr(client.session, "get", request)

    first = client.get(URL)
    second = client.get(URL)

    assert first == second
    assert client.request_count == 1
    assert client.cache_hits == 1

    request.assert_called_once()


def test_failed_request_consumes_budget(client, monkeypatch):
    client.max_requests = 1

    request = Mock(return_value=make_response(status=429))
    monkeypatch.setattr(client.session, "get", request)

    with pytest.raises(requests.HTTPError):
        client.get(URL)

    with pytest.raises(RequestBudgetExceeded):
        client.get(URL)

    assert client.request_count == 1
    assert client.cache_hits == 0

    request.assert_called_once()


def test_invalid_request_budget(tmp_path):
    with pytest.raises(ValueError, match="Request budget"):
        HttpClient(cache_dir=tmp_path, max_requests=0)


def test_snapshot_provenance(client, monkeypatch):
    request = Mock(return_value=make_response())
    monkeypatch.setattr(client.session, "get", request)

    client.get(URL)
    client.get(URL)

    first, second = client.access_log

    assert first["fetched_at"] is not None
    assert first["fetched_at"] == second["fetched_at"]
    assert first["from_cache"] is False
    assert second["from_cache"] is True

    request.assert_called_once()


def test_legacy_cache_provenance(client, monkeypatch):
    request = Mock(return_value=make_response())
    monkeypatch.setattr(client.session, "get", request)

    client.get(URL)

    for path in (client.cache_dir / ".metadata").iterdir():
        path.unlink()

    client.offline = True
    client.get(URL)

    assert client.access_log[-1]["fetched_at"] is None
    assert client.access_log[-1]["from_cache"] is True

    request.assert_called_once()
