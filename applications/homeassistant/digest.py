"""Home Assistant composition helper for the optional daily digest."""

from pathlib import Path
from zoneinfo import ZoneInfo

from applications.daily_digest import (
    DailyDigestConfig,
    DailyDigestWorkflow,
)
from core.notifications import DailyDiscountDigestEngine, DigestProductRefresher
from core.promotions import DailyPromotionSource
from core.state import LatestSnapshotReader
from core.watch import DigestWatchPreferenceSource
from infrastructure.homeassistant import HomeAssistantClient
from infrastructure.notifications.homeassistant import (
    HomeAssistantDailyDiscountDigestChannel,
)
from infrastructure.persistence.sqlite import (
    SqliteDailyDigestBaselineStore,
    SqliteDailyDigestReservationStore,
    SqliteDigestDeliveryStore,
    SqlitePriceHistoryAssessmentSource,
)


def compose_daily_digest(
    config: DailyDigestConfig | None,
    state_store: LatestSnapshotReader,
    database_file: Path,
    client: HomeAssistantClient,
    notify_entity: str,
    notification_title: str,
    promotion_source: DailyPromotionSource | None = None,
    timeout_seconds: int = 5,
    product_refresher: DigestProductRefresher | None = None,
    watch_preference_source: DigestWatchPreferenceSource | None = None,
    html_enabled: bool = False,
    dashboard_url: str = "",
) -> DailyDigestWorkflow | None:
    """Compose the optional catalog digest with shared durable state."""
    if config is None:
        return None
    channel = HomeAssistantDailyDiscountDigestChannel(
        client,
        notify_entity,
        f"{notification_title} Daily Digest",
        html_enabled=html_enabled,
        dashboard_url=dashboard_url,
    )
    return DailyDigestWorkflow(
        state_store,
        SqliteDailyDigestReservationStore(database_file),
        DailyDiscountDigestEngine(),
        channel,
        config,
        _prague_timezone(),
        promotion_source=promotion_source,
        product_refresher=product_refresher,
        watch_preference_source=watch_preference_source,
        delivery_store=SqliteDigestDeliveryStore(database_file, timeout_seconds),
        price_history_source=SqlitePriceHistoryAssessmentSource(database_file, _prague_timezone(), timeout_seconds),
        baseline_store=SqliteDailyDigestBaselineStore(
            database_file,
            timeout_seconds,
        ),
    )


def _prague_timezone() -> ZoneInfo:
    return ZoneInfo("Europe/Prague")
