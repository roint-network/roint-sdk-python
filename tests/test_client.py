import io
import json
import urllib.error

import pytest

import roint
from roint import Client, RointError


class FakeResponse(io.BytesIO):
    def __init__(self, body, headers=None):
        super().__init__(json.dumps(body).encode())
        self.headers = headers or {}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_pages_are_followed_and_limits_remembered(monkeypatch):
    calls = []

    def fake(request, timeout):
        calls.append(request.full_url)
        page = int(request.full_url.split("page=")[1].split("&")[0])
        return FakeResponse({"data": [{"id": f"n{page}"}], "page": {"number": page, "size": 1, "total": 3, "pages": 3}}, {"X-RateLimit-Remaining": "41", "X-ROInt-Tier": "free"})

    monkeypatch.setattr(roint.client.urllib.request, "urlopen", fake)
    client = Client(api_key="roint_x", base_url="https://example.org/v1")
    assert [node["id"] for node in client.nodes(origin="real")] == ["n1", "n2", "n3"]
    assert "origin=real" in calls[0]
    assert client.rate_limit.remaining == 41 and client.rate_limit.tier == "free"


def test_errors_and_rate_limit_retry(monkeypatch):
    attempts = {"n": 0}

    def fake(request, timeout):
        attempts["n"] += 1
        if attempts["n"] == 1:
            raise urllib.error.HTTPError(request.full_url, 429, "Too Many", {"Retry-After": "0"}, io.BytesIO(b"{}"))
        raise urllib.error.HTTPError(request.full_url, 404, "Not Found", {}, io.BytesIO(json.dumps({"error": {"code": "not_found", "message": "Node not found."}}).encode()))

    monkeypatch.setattr(roint.client.urllib.request, "urlopen", fake)
    with pytest.raises(RointError) as caught:
        Client().node("0000000000000000")
    assert caught.value.status == 404 and caught.value.code == "not_found"
    assert attempts["n"] == 2


def test_rejects_non_http_base_url():
    with pytest.raises(ValueError):
        Client(base_url="file:///etc/passwd")
