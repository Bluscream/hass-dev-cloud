"""Tests for starting from the last snapshot instead of waiting for a full fetch.

Setup used to await the first complete poll of every account, which took minutes on a large
account and held up Home Assistant's whole startup (247 s measured). Now a usable snapshot is
served as current data and the poll runs in the background; only an account without any
snapshot still waits.
"""

from __future__ import annotations

from typing import Any

import pytest
from dev_cloud import coordinator as coordinator_module
from dev_cloud import storage
from dev_cloud.coordinator import DevCloudCoordinator
from dev_cloud.models import DevCloudData, ProfileData, RepoData


class _Provider:
    """Records restores; fetching is never expected in these tests."""

    def __init__(self) -> None:
        self.restored: Any = None

    def restore(self, snapshot: Any) -> None:
        self.restored = snapshot

    async def async_fetch(self) -> DevCloudData:
        raise AssertionError("restoring must not fetch")


def _coordinator() -> Any:
    coordinator = DevCloudCoordinator.__new__(DevCloudCoordinator)
    coordinator.provider = _Provider()
    coordinator.platform_id = "github"
    coordinator.account_name = "Bluscream"
    coordinator.hass = None
    coordinator._restored = False
    coordinator._previous = None
    coordinator.last_updated = None
    coordinator.data = None
    return coordinator


def _snapshot() -> dict[str, Any]:
    data = DevCloudData(
        profile=ProfileData(username="Bluscream", followers=7),
        repos=[
            RepoData(
                name="ha-browser-control",
                full_name="Bluscream/ha-browser-control",
                url="https://github.com/Bluscream/ha-browser-control",
            )
        ],
    )
    return storage.build_snapshot("github", "Bluscream", data)


def _serve(monkeypatch: pytest.MonkeyPatch, snapshot: dict[str, Any] | None) -> None:
    async def _load(*_args: Any) -> dict[str, Any] | None:
        return snapshot

    monkeypatch.setattr(coordinator_module, "async_load_dev_cloud_json", _load)


async def test_a_snapshot_becomes_the_current_data(monkeypatch: pytest.MonkeyPatch) -> None:
    _serve(monkeypatch, _snapshot())
    coordinator = _coordinator()

    assert await coordinator.async_restore_snapshot() is True

    assert coordinator.data.profile.username == "Bluscream"
    assert coordinator.data.profile.followers == 7
    assert [repo.name for repo in coordinator.data.repos] == ["ha-browser-control"]
    assert coordinator.totals is not None
    # The same snapshot stays the baseline for change detection.
    assert coordinator._previous is not None


async def test_without_a_snapshot_setup_must_wait(monkeypatch: pytest.MonkeyPatch) -> None:
    _serve(monkeypatch, None)
    coordinator = _coordinator()

    assert await coordinator.async_restore_snapshot() is False
    assert coordinator.data is None


async def test_an_unusable_snapshot_falls_back_to_waiting(monkeypatch: pytest.MonkeyPatch) -> None:
    # A snapshot from another schema: restore() tolerates it, but it is not usable as data.
    _serve(monkeypatch, {"platform": "github", "account": "Bluscream", "profile": "not a dict"})
    coordinator = _coordinator()

    assert await coordinator.async_restore_snapshot() is False
    assert coordinator.data is None
