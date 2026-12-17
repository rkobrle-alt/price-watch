"""Concrete Home Assistant workflow composition."""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from decimal import Decimal
from typing import cast
from uuid import UUID

from applications.catalog_monitoring import (
    CatalogMonitoringWorkflow,
    ProductPageTracker, PageAwareSnapshotReader,
    CatalogMonitoringConfig,
)
from applications.daily_digest import DailyDigestConfig, DailyDigestWorkflow
from applications.homeassistant.digest import compose_daily_digest
from applications.homeassistant.watch_options import _PersonalWatchOptions
from infrastructure.dashboard import Dashboard
from infrastructure.smart_alerts import MobilePush, SmartAlerts
from infrastructure.notifications.homeassistant import HomeAssistantDailyDiscountDigestChannel
from applications.homeassistant.digest_refresh import _LidlDigestRefresher
from applications.homeassistant.configuration import HomeAssistantConfig
from applications.operational_monitoring import (
    OperationalMonitoringWorkflow,
    WeeklyOperationalSummaryWorkflow,
)
from applications.configuration import ApplicationConfig
from applications.synchronization import SynchronizationResult, SynchronizationWorkflow
from applications.version import VERSION
from core.catalog import CatalogStatisticsReader, ProductReference, MissingProductPageStore
from core.domain import Percentage, ProviderId, Rule, RuleType
from core.notifications import (
    NotificationChannel,
    NotificationEngine,
    NotificationReservationStore,
    PriceDropReservationPolicy,
    DigestDeliveryStore,
)
from core.operations import OperationalHealthEngine, WeeklyOperationalSummaryEngine
from core.rules import EvaluatorRegistry, PriceReferencePolicy, RuleEngine
from core.rules.evaluators import BackInStockEvaluator, PriceDropEvaluator
from core.state import (
    LatestSnapshotReader,
    ObservationHistory,
    ObservationRetentionManager,
    ObservationStatisticsReader,
    StateStore,
)
from infrastructure.homeassistant import (
    HomeAssistantCatalogStatusPublisher,
    HomeAssistantMaintenanceStatusPublisher,
    HomeAssistantOperationalNotificationChannel,
    HomeAssistantOperationalStatusPublisher,
    HomeAssistantWeeklyOperationalSummaryChannel,
    HomeAssistantStatusPublisher,
    HomeAssistantStorageStatusPublisher,
    UrllibHomeAssistantClient,
)
from infrastructure.http import (
    TextHttpClient,
    UrllibBinaryHttpClient,
    UrllibTextHttpClient,
)
from infrastructure.notifications.homeassistant import HomeAssistantNotificationChannel
from infrastructure.persistence.json import JsonStateStore
from infrastructure.persistence.sqlite import (
    SqliteCatalogStore,
    SqliteMissingProductPageStore,
    SqliteDigestDeliveryStore,
    SqliteNotificationReservationStore,
    SqliteObservationRetentionManager,
    SqliteOperationalStateStore,
    SqliteStateStore,
    SqliteWeeklyOperationalSummaryStore,
)
from infrastructure.providers.lidl import (
    LidlMarketingPromotionSource,
    LidlParksideCatalog,
    LidlParksideProvider,
)

_SUPERVISOR_CORE_API = "http://supervisor/core/api"
_PRICE_DROP_RULE_ID = UUID("70000000-0000-4000-8000-000000000001")
_BACK_IN_STOCK_RULE_ID = UUID("70000000-0000-4000-8000-000000000002")


@dataclass(frozen=True, slots=True)
class _HomeAssistantComposition:
    """Hold one explicit or catalog monitoring composition."""

    workflow: SynchronizationWorkflow | None
    status_publisher: HomeAssistantStatusPublisher
    rules: tuple[Rule, ...]
    interval: timedelta
    catalog_workflow: CatalogMonitoringWorkflow | None = None
    discovery_interval_cycles: int = 1
    daily_digest_workflow: DailyDigestWorkflow | None = None
    catalog_status: "_CatalogStatusComposition | None" = None
    storage_status: "_StorageStatusComposition | None" = None
    maintenance_status: "_MaintenanceStatusComposition | None" = None
    operational: "_OperationalComposition | None" = None
    dashboard: Dashboard | None = None
    mobile: MobilePush | None = None
    diagnostic_client: UrllibHomeAssistantClient | None = None

    def __post_init__(self) -> None:
        if (self.workflow is None) == (self.catalog_workflow is None):
            raise ValueError("composition must contain exactly one workflow")
        if self.daily_digest_workflow is not None and self.catalog_workflow is None:
            raise ValueError("daily digest requires catalog workflow")
        if (self.catalog_status is None) != (self.catalog_workflow is None):
            raise ValueError("catalog status requires catalog workflow")
        if (self.storage_status is None) != (self.catalog_workflow is None):
            raise ValueError("storage status requires catalog workflow")
        if self.maintenance_status is not None and self.catalog_workflow is None:
            raise ValueError("maintenance status requires catalog workflow")
        if (self.operational is None) != (self.catalog_workflow is None):
            raise ValueError("operational monitoring requires catalog workflow")


@dataclass(frozen=True, slots=True)
class _CatalogStatusComposition:
    """Hold collaborators for aggregate catalog status publication."""

    publisher: HomeAssistantCatalogStatusPublisher
    statistics_reader: CatalogStatisticsReader
    snapshot_reader: LatestSnapshotReader
    provider_id: ProviderId
    minimum_discount: Percentage | None
    missing_page_store: MissingProductPageStore | None = None


@dataclass(frozen=True, slots=True)
class _StorageStatusComposition:
    """Hold collaborators for observation storage-health publication."""

    publisher: HomeAssistantStorageStatusPublisher
    statistics_reader: ObservationStatisticsReader


@dataclass(slots=True)
class _PreviewSchedule:
    """Retain the last successfully published preview in this process."""

    last_published_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class _MaintenanceStatusComposition:
    """Hold collaborators for observation-retention status and commands."""

    publisher: HomeAssistantMaintenanceStatusPublisher
    retention_manager: ObservationRetentionManager
    retention_days: int
    apply_available: bool = False
    preview_schedule: _PreviewSchedule = field(default_factory=_PreviewSchedule, compare=False)

    def __post_init__(self) -> None:
        if isinstance(self.retention_days, bool) or not isinstance(
            self.retention_days,
            int,
        ):
            raise TypeError("retention_days must be an int")
        if self.retention_days <= 0:
            raise ValueError("retention_days must be positive")
        if not isinstance(self.apply_available, bool):
            raise TypeError("apply_available must be a bool")


@dataclass(frozen=True, slots=True)
class _OperationalComposition:
    """Hold operational workflow and Home Assistant state publisher."""

    workflow: OperationalMonitoringWorkflow
    publisher: HomeAssistantOperationalStatusPublisher
    weekly_workflow: WeeklyOperationalSummaryWorkflow | None = None
    weekly_delivery_time: time | None = None
    delivery_store: DigestDeliveryStore | None = None

    def __post_init__(self) -> None:
        if (self.weekly_workflow is None) != (self.weekly_delivery_time is None):
            raise ValueError("weekly workflow and delivery time must be configured together")


class _LidlCatalogBatchSynchronizer:
    """Adapt selected Lidl references to the existing synchronization workflow."""

    def __init__(
        self,
        http_client: TextHttpClient,
        clock: Callable[[], datetime],
        state_store: StateStore,
        rule_engine: RuleEngine,
        notification_engine: NotificationEngine,
        notification_channel: NotificationChannel,
        notification_id_factory: Callable[[], UUID],
        observation_history: ObservationHistory,
        price_reference_policy: PriceReferencePolicy,
        notification_reservation_store: NotificationReservationStore,
        price_drop_reservation_policy: PriceDropReservationPolicy,
        page_tracker: ProductPageTracker | None = None,
        smart_alerts: SmartAlerts | None = None,
        observe_batch: Callable | None = None,
        capture_label: Callable | None = None,
    ) -> None:
        self._capture_label = capture_label
        self._page_tracker = page_tracker
        self._smart_alerts = smart_alerts
        self._observe_batch = observe_batch
        self._http_client = http_client
        self._clock = clock
        self._state_store = state_store
        self._rule_engine = rule_engine
        self._notification_engine = notification_engine
        self._notification_channel = notification_channel
        self._notification_id_factory = notification_id_factory
        self._observation_history = observation_history
        self._price_reference_policy = price_reference_policy
        self._notification_reservation_store = notification_reservation_store
        self._price_drop_reservation_policy = price_drop_reservation_policy

    def synchronize(
        self,
        references: tuple[ProductReference, ...],
        rules: tuple[Rule, ...],
        timestamp: datetime,
    ) -> SynchronizationResult:
        """Create one standard Lidl provider and synchronize its selected URLs."""
        provider = LidlParksideProvider(
            tuple(reference.url for reference in references),
            self._http_client,
            self._clock,
            self._capture_label,
        )
        workflow = SynchronizationWorkflow(
            providers=(provider,),
            state_store=self._state_store,
            rule_engine=self._rule_engine,
            notification_engine=self._notification_engine,
            notification_channel=self._notification_channel,
            notification_id_factory=self._notification_id_factory,
            observation_history=self._observation_history,
            price_reference_policy=self._price_reference_policy,
            notification_reservation_store=self._notification_reservation_store,
            price_drop_reservation_policy=self._price_drop_reservation_policy,
        )
        result = workflow.run(rules, timestamp)
        products = tuple(product for fetched in result.fetch_results for product in fetched.products)
        if self._page_tracker is not None:
            self._page_tracker.record(provider.id, products, result.provider_errors, timestamp)
        if self._observe_batch is not None:
            self._observe_batch(references, products, result.provider_errors, timestamp)
        if self._smart_alerts is not None and result.snapshots:
            self._smart_alerts.process(result.snapshots, self._clock())
        return result


def _compose_homeassistant(
    config: HomeAssistantConfig,
    access_token: str,
    clock: Callable[[], datetime],
    notification_id_factory: Callable[[], UUID],
) -> _HomeAssistantComposition:
    """Compose the concrete Supervisor-hosted monitoring stack."""
    _validate_composition_arguments(
        config,
        access_token,
        clock,
        notification_id_factory,
    )
    timeout_seconds = _timeout_seconds(config)
    homeassistant_client = UrllibHomeAssistantClient(
        _SUPERVISOR_CORE_API,
        access_token,
        timeout_seconds=timeout_seconds,
        user_agent=f"PriceWatch/{VERSION}",
    )
    status_publisher = HomeAssistantStatusPublisher(homeassistant_client, VERSION)
    notification_channel = HomeAssistantNotificationChannel(
        homeassistant_client,
        config.notify_entity,
        config.notification_title,
    )
    registry = EvaluatorRegistry()
    registry.register(PriceDropEvaluator())
    registry.register(BackInStockEvaluator())
    rule_engine = RuleEngine(registry)
    notification_engine = NotificationEngine()

    if config.catalog is not None:
        return _compose_catalog(
            config.catalog,
            status_publisher,
            notification_channel,
            rule_engine,
            notification_engine,
            homeassistant_client,
            config.notify_entity,
            config.notification_title,
            config.daily_digest,
            config.individual_notifications_enabled,
            config.immediate_operational_notifications_enabled,
            config.weekly_operational_summary_time,
            config.retention_preview_days,
            clock,
            notification_id_factory,
            personal_watch=config.personal_watch,
            daily_digest_html=config.daily_digest_html,
            dashboard_url=config.dashboard_url,
            smart_alerts_enabled=config.smart_alerts_enabled,
            mobile_notify_services=config.mobile_notify_services,
            exceptional_discount_percent=config.exceptional_discount_percent,
        )
    application = cast(ApplicationConfig, config.application)
    provider = LidlParksideProvider(
        application.product_urls,
        UrllibTextHttpClient(
            timeout_seconds=application.timeout_seconds,
            user_agent=f"PriceWatch/{VERSION}",
        ),
        clock,
    )
    rules = _create_rules(
        application.price_drop_percentage,
        application.price_drop_amount,
    )
    workflow = SynchronizationWorkflow(
        providers=(provider,),
        state_store=JsonStateStore(application.state_file),
        rule_engine=rule_engine,
        notification_engine=notification_engine,
        notification_channel=notification_channel,
        notification_id_factory=notification_id_factory,
    )
    interval = application.interval
    if interval is None:
        raise ValueError("application interval is required")
    return _HomeAssistantComposition(
        workflow=workflow,
        status_publisher=status_publisher,
        rules=rules,
        interval=interval,
    )


def _compose_catalog(
    catalog_config: CatalogMonitoringConfig,
    status_publisher: HomeAssistantStatusPublisher,
    notification_channel: NotificationChannel,
    rule_engine: RuleEngine,
    notification_engine: NotificationEngine,
    homeassistant_client: UrllibHomeAssistantClient,
    notify_entity: str,
    notification_title: str,
    daily_digest_config: DailyDigestConfig | None,
    individual_notifications_enabled: bool,
    immediate_operational_notifications_enabled: bool,
    weekly_operational_summary_time: time | None,
    retention_preview_days: int | None,
    clock: Callable[[], datetime],
    notification_id_factory: Callable[[], UUID],
    personal_watch: _PersonalWatchOptions | None = None,
    daily_digest_html: bool = False,
    dashboard_url: str = "",
    smart_alerts_enabled: bool = False,
    mobile_notify_services: tuple[str, ...] = (),
    exceptional_discount_percent: int = 40,
) -> _HomeAssistantComposition:
    text_client = UrllibTextHttpClient(
        timeout_seconds=catalog_config.timeout_seconds,
        user_agent=f"PriceWatch/{VERSION}",
    )
    binary_client = UrllibBinaryHttpClient(
        timeout_seconds=catalog_config.timeout_seconds,
        user_agent=f"PriceWatch/{VERSION}",
    )
    watch_source = None if personal_watch is None else personal_watch.source()
    catalog = LidlParksideCatalog(binary_client)
    catalog_store = SqliteCatalogStore(catalog_config.database_file)
    state_store = SqliteStateStore(catalog_config.database_file)
    page_store = SqliteMissingProductPageStore(catalog_config.database_file)
    snapshot_reader = PageAwareSnapshotReader(state_store, page_store, LidlParksideCatalog.page_key)
    dashboard = Dashboard(catalog_config.database_file, snapshot_reader,
                          watch_source or _PersonalWatchOptions().source(),
                          notify_entity if daily_digest_config and daily_digest_html else None,
                          campaign_client=text_client, shop_client=text_client, dashboard_url=dashboard_url)
    alerts = None
    mobile = None
    if smart_alerts_enabled:
        if mobile_notify_services:
            mobile = MobilePush(homeassistant_client, mobile_notify_services, dashboard, clock)
        alerts = SmartAlerts(
            catalog_config.database_file, dashboard,
            HomeAssistantDailyDiscountDigestChannel(
                homeassistant_client, notify_entity, notification_title, html_enabled=daily_digest_html,
                dashboard_url=dashboard_url,
            ),
            Percentage(Decimal(exceptional_discount_percent)),
            mobile=mobile,
        )
    reservation_store = SqliteNotificationReservationStore(
        catalog_config.database_file
    )
    batch_synchronizer = _LidlCatalogBatchSynchronizer(
        text_client,
        clock,
        state_store,
        rule_engine,
        notification_engine,
        notification_channel,
        notification_id_factory,
        state_store,
        PriceReferencePolicy(),
        reservation_store,
        PriceDropReservationPolicy(),
        ProductPageTracker(page_store),
        smart_alerts=alerts,
        observe_batch=dashboard.diagnostics.observe,
        capture_label=dashboard.capture_label,
    )
    catalog_workflow = CatalogMonitoringWorkflow(
        catalog,
        catalog_store,
        catalog_store,
        batch_synchronizer,
        LidlParksideCatalog.id,
        catalog_config.batch_size,
        missing_page_store=page_store,
        seed_references=() if watch_source is None else watch_source.seed_references(),
        priority_ids=dashboard.target_ids if alerts is not None else None,
        due_urls=dashboard.diagnostics.due,
        accepts_url=LidlParksideCatalog.accepts_brand_prefix,
    )
    return _HomeAssistantComposition(
        workflow=None,
        catalog_workflow=catalog_workflow,
        dashboard=dashboard,
        diagnostic_client=homeassistant_client,
        mobile=mobile,
        status_publisher=status_publisher,
        rules=(
            _create_rules(
                catalog_config.price_drop_percentage,
                catalog_config.price_drop_amount,
                available_only=True,
            )
            if individual_notifications_enabled
            else ()
        ),
        interval=catalog_config.interval,
        discovery_interval_cycles=catalog_config.discovery_interval_cycles,
        daily_digest_workflow=compose_daily_digest(
            daily_digest_config,
            snapshot_reader,
            catalog_config.database_file,
            homeassistant_client,
            notify_entity,
            notification_title,
            LidlMarketingPromotionSource(text_client),
            catalog_config.timeout_seconds,
            _LidlDigestRefresher(batch_synchronizer),
            watch_preference_source=dashboard,
            html_enabled=daily_digest_html,
            dashboard_url=dashboard_url,
        ),
        catalog_status=_CatalogStatusComposition(
            publisher=HomeAssistantCatalogStatusPublisher(
                homeassistant_client,
                VERSION,
            ),
            statistics_reader=catalog_store,
            snapshot_reader=state_store,
            missing_page_store=page_store,
            provider_id=LidlParksideCatalog.id,
            minimum_discount=(
                None
                if catalog_config.price_drop_percentage is None
                else Percentage(catalog_config.price_drop_percentage)
            ),
        ),
        storage_status=_StorageStatusComposition(
            publisher=HomeAssistantStorageStatusPublisher(
                homeassistant_client,
                VERSION,
            ),
            statistics_reader=state_store,
        ),
        maintenance_status=(
            None
            if retention_preview_days is None
            else _MaintenanceStatusComposition(
                publisher=HomeAssistantMaintenanceStatusPublisher(
                    homeassistant_client,
                    VERSION,
                ),
                retention_manager=SqliteObservationRetentionManager(
                    catalog_config.database_file
                ),
                retention_days=retention_preview_days,
            )
        ),
        operational=_OperationalComposition(
            delivery_store=None if daily_digest_config is None else SqliteDigestDeliveryStore(catalog_config.database_file),
            workflow=OperationalMonitoringWorkflow(
                SqliteOperationalStateStore(catalog_config.database_file),
                OperationalHealthEngine(),
                HomeAssistantOperationalNotificationChannel(
                    homeassistant_client,
                    notify_entity,
                    notification_title,
                ),
                notifications_enabled=immediate_operational_notifications_enabled,
            ),
            publisher=HomeAssistantOperationalStatusPublisher(
                homeassistant_client,
                VERSION,
            ),
            weekly_workflow=(
                None
                if weekly_operational_summary_time is None
                else WeeklyOperationalSummaryWorkflow(
                    SqliteWeeklyOperationalSummaryStore(
                        catalog_config.database_file
                    ),
                    WeeklyOperationalSummaryEngine(),
                    HomeAssistantWeeklyOperationalSummaryChannel(
                        homeassistant_client,
                        notify_entity,
                        notification_title,
                    ),
                )
            ),
            weekly_delivery_time=weekly_operational_summary_time,
        ),
    )


def _timeout_seconds(config: HomeAssistantConfig) -> int:
    if config.catalog is not None:
        return config.catalog.timeout_seconds
    if config.application is None:
        raise ValueError("monitoring configuration is required")
    return config.application.timeout_seconds


def _validate_composition_arguments(
    config: object,
    access_token: object,
    clock: object,
    notification_id_factory: object,
) -> None:
    if not isinstance(config, HomeAssistantConfig):
        raise TypeError("config must be a HomeAssistantConfig")
    if not isinstance(access_token, str):
        raise TypeError("access_token must be a string")
    if not access_token.strip():
        raise ValueError("access_token cannot be blank")
    if not callable(clock):
        raise TypeError("clock must be callable")
    if not callable(notification_id_factory):
        raise TypeError("notification_id_factory must be callable")


def _create_rules(
    percentage: Decimal | None,
    amount: Decimal | None,
    *,
    available_only: bool = False,
) -> tuple[Rule, ...]:
    parameters: dict[str, Decimal | bool] = {}
    if percentage is not None:
        parameters["percentage"] = percentage
    if amount is not None:
        parameters["fixed_amount"] = amount
    if available_only:
        parameters["available_only"] = True
    return (
        Rule(
            id=_PRICE_DROP_RULE_ID,
            name="Price Watch price drop",
            enabled=True,
            rule_type=RuleType.PRICE_DROP,
            parameters=parameters,
        ),
        Rule(
            id=_BACK_IN_STOCK_RULE_ID,
            name="Price Watch back in stock",
            enabled=True,
            rule_type=RuleType.BACK_IN_STOCK,
        ),
    )
