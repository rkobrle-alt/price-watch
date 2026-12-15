"""Public API and architecture tests for Home Assistant delivery."""

import ast
import inspect
from collections.abc import Mapping
from pathlib import Path

import infrastructure.homeassistant as homeassistant_api
import infrastructure.notifications.homeassistant as notification_api
from infrastructure.homeassistant import (
    CatalogStatus,
    HomeAssistantCatalogStatusPublisher,
    HomeAssistantClient,
    HomeAssistantError,
    HomeAssistantMaintenanceStatusPublisher,
    HomeAssistantStateClient,
    HomeAssistantStatusPublisher,
    HomeAssistantStorageStatusPublisher,
    HomeAssistantWeeklyOperationalSummaryChannel,
    MaintenanceStatus,
    StorageStatus,
    UrllibHomeAssistantClient,
)
from infrastructure.notifications.homeassistant import (
    HomeAssistantDailyDiscountDigestChannel,
    HomeAssistantNotificationChannel,
)


class FakeServiceClient:
    """Structurally implement the Home Assistant service client contract."""

    def call_service(
        self,
        domain: str,
        service: str,
        data: Mapping[str, object],
    ) -> None:
        """Accept one service call."""


class FakeStateClient:
    """Structurally implement the Home Assistant state client contract."""

    def set_state(
        self,
        entity_id: str,
        state: str,
        attributes: Mapping[str, object],
    ) -> None:
        """Accept one state update."""


def test_homeassistant_public_apis_are_explicit_and_documented() -> None:
    assert homeassistant_api.__all__ == [
        "CatalogStatus",
        "HomeAssistantClient",
        "HomeAssistantCatalogStatusPublisher",
        "HomeAssistantError",
        "HomeAssistantRequestRejectedError",
        "HomeAssistantMaintenanceStatusPublisher",
        "HomeAssistantOperationalNotificationChannel",
        "HomeAssistantOperationalStatusPublisher",
        "HomeAssistantWeeklyOperationalSummaryChannel",
        "HomeAssistantStateClient",
        "HomeAssistantStatusPublisher",
        "HomeAssistantStorageStatusPublisher",
        "MaintenanceStatus",
        "StorageStatus",
        "UrllibHomeAssistantClient",
    ]
    assert notification_api.__all__ == [
        "HomeAssistantDailyDiscountDigestChannel",
        "HomeAssistantNotificationChannel",
    ]
    assert homeassistant_api.HomeAssistantClient is HomeAssistantClient
    assert homeassistant_api.HomeAssistantError is HomeAssistantError
    assert homeassistant_api.HomeAssistantStateClient is HomeAssistantStateClient
    assert (
        homeassistant_api.CatalogStatus is CatalogStatus
    )
    assert (
        homeassistant_api.HomeAssistantCatalogStatusPublisher
        is HomeAssistantCatalogStatusPublisher
    )
    assert (
        homeassistant_api.HomeAssistantStatusPublisher
        is HomeAssistantStatusPublisher
    )
    assert homeassistant_api.UrllibHomeAssistantClient is UrllibHomeAssistantClient
    assert (
        homeassistant_api.HomeAssistantStorageStatusPublisher
        is HomeAssistantStorageStatusPublisher
    )
    assert homeassistant_api.StorageStatus is StorageStatus
    assert homeassistant_api.MaintenanceStatus is MaintenanceStatus
    assert (
        homeassistant_api.HomeAssistantMaintenanceStatusPublisher
        is HomeAssistantMaintenanceStatusPublisher
    )
    assert (
        notification_api.HomeAssistantDailyDiscountDigestChannel
        is HomeAssistantDailyDiscountDigestChannel
    )
    assert (
        notification_api.HomeAssistantNotificationChannel
        is HomeAssistantNotificationChannel
    )
    assert isinstance(FakeServiceClient(), HomeAssistantClient)
    assert isinstance(FakeStateClient(), HomeAssistantStateClient)
    client = UrllibHomeAssistantClient("http://homeassistant.local/api", "token")
    assert isinstance(client, HomeAssistantClient)
    assert isinstance(client, HomeAssistantStateClient)
    for public_object in (
        CatalogStatus,
        HomeAssistantClient,
        HomeAssistantCatalogStatusPublisher,
        HomeAssistantError,
        HomeAssistantStateClient,
        HomeAssistantStatusPublisher,
        HomeAssistantMaintenanceStatusPublisher,
        HomeAssistantStorageStatusPublisher,
        HomeAssistantWeeklyOperationalSummaryChannel,
        MaintenanceStatus,
        StorageStatus,
        UrllibHomeAssistantClient,
        HomeAssistantDailyDiscountDigestChannel,
        HomeAssistantNotificationChannel,
    ):
        assert inspect.getdoc(public_object)


def test_homeassistant_dependency_direction_and_secret_boundary() -> None:
    root = Path(__file__).parents[3]
    homeassistant = root / "infrastructure" / "homeassistant"
    notification = root / "infrastructure" / "notifications" / "homeassistant"
    imports = _package_imports(homeassistant)
    notification_imports = _package_imports(notification)

    assert not any(name.startswith("applications") for name in imports)
    core_imports = {name for name in imports if name.startswith("core")}
    assert core_imports == {"core.domain", "core.notifications", "core.operations", "core.state"}
    assert not any(name.startswith("applications") for name in notification_imports)
    for package in (homeassistant, notification):
        for module in package.rglob("*.py"):
            source = module.read_text(encoding="utf-8")
            assert "SUPERVISOR_TOKEN" not in source
            assert "os.environ" not in source
            # ADR-0042 allows only the HA service domain, never an SMTP client.
            if module == notification / "digest_channel.py":
                source = source.replace('call_service("smtp" if self._html_enabled else "notify", "send_message", data)', "")
            assert "smtp" not in source.casefold()


def _package_imports(package: Path) -> set[str]:
    imports: set[str] = set()
    for module in package.rglob("*.py"):
        tree = ast.parse(module.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module is not None:
                imports.add(node.module)
    return imports
