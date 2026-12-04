import platform
from types import SimpleNamespace

import psutil
import pytest
from fastapi.testclient import TestClient

from app.services.system import resources


@pytest.fixture
def fake_host(monkeypatch: pytest.MonkeyPatch) -> None:
    """Deterministic Apple Silicon host with 24 GiB, 8 GiB available."""
    monkeypatch.setattr(platform, "system", lambda: "Darwin")
    monkeypatch.setattr(platform, "machine", lambda: "arm64")
    monkeypatch.setattr(platform, "mac_ver", lambda: ("27.2.1", ("", "", ""), ""))
    monkeypatch.setattr(resources, "detect_chip", lambda: "Apple M4")
    monkeypatch.setattr(
        psutil,
        "virtual_memory",
        lambda: SimpleNamespace(total=24 * 1024**3, available=8 * 1024**3, percent=66.7),
    )


@pytest.mark.usefixtures("fake_host")
def test_resources_reports_platform_and_memory(client: TestClient) -> None:
    response = client.get("/api/v1/system/resources")

    assert response.status_code == 200
    body = response.json()
    assert body["platform"] == {
        "os": "macOS",
        "os_version": "27.2.1",
        "architecture": "arm64",
        "chip": "Apple M4",
        "apple_silicon": True,
        "python_version": body["platform"]["python_version"],
    }
    assert body["memory"] == {
        "total_bytes": 24 * 1024**3,
        "available_bytes": 8 * 1024**3,
        "used_percent": 66.7,
    }


def test_resources_on_real_host_are_consistent(client: TestClient) -> None:
    memory = client.get("/api/v1/system/resources").json()["memory"]

    assert memory["total_bytes"] > 0
    assert 0 <= memory["available_bytes"] <= memory["total_bytes"]
    assert 0 <= memory["used_percent"] <= 100


def test_non_mac_host_is_not_apple_silicon(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(platform, "system", lambda: "Linux")
    monkeypatch.setattr(platform, "machine", lambda: "aarch64")
    monkeypatch.setattr(platform, "release", lambda: "6.8.0")
    monkeypatch.setattr(resources, "detect_chip", lambda: None)

    info = resources.get_platform_info()

    assert info.os == "Linux"
    assert info.os_version == "6.8.0"
    assert info.apple_silicon is False
    assert info.chip is None
