"""Проверка /api/health и формата конверта."""

from __future__ import annotations


def test_health_returns_200_and_envelope(client):
    """Health отвечает 200 и строго в конверте."""
    response = client.get("/api/health")

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["data"]["status"] == "ok"
    assert body["data"]["database"] == "ok"
    assert body["message"] == "OK"
    assert body["error_code"] is None
