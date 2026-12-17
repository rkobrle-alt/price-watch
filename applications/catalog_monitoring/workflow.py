"""Bounded Application orchestration for catalog discovery and refresh."""

from datetime import datetime
from collections.abc import Callable
from typing import cast

from applications.catalog_monitoring.batch import CatalogBatchSynchronizer
from applications.catalog_monitoring.result import CatalogMonitoringResult
from applications.synchronization import SynchronizationResult
from core.catalog import (
    CatalogError,
    CatalogRefreshStore,
    CatalogStore,
    ProductCatalog,
    ProductReference,
    MissingProductPageStore,
)
from core.domain import ProviderId, Rule
from core.recovery import retry_batch


class CatalogMonitoringWorkflow:
    """Coordinate discovery and one bounded serial synchronization batch."""

    def __init__(
        self,
        catalog: ProductCatalog,
        catalog_store: CatalogStore,
        refresh_store: CatalogRefreshStore,
        batch_synchronizer: CatalogBatchSynchronizer,
        provider_id: ProviderId,
        batch_size: int,
        *,
        missing_page_store: MissingProductPageStore | None = None,
        seed_references: tuple[ProductReference, ...] = (),
        priority_ids: Callable[[], set[str]] | None = None,
        due_urls: Callable[[datetime], set[str]] | None = None,
        accepts_url: Callable[[str], bool] | None = None,
    ) -> None:
        """Validate and retain injected catalog monitoring dependencies."""
        _validate_dependency(catalog, ("discover",), "catalog")
        _validate_dependency(
            catalog_store,
            ("record_discovery", "list_entries"),
            "catalog_store",
        )
        _validate_dependency(
            refresh_store,
            ("list_refresh_batch", "record_refresh_attempt"),
            "refresh_store",
        )
        _validate_dependency(
            batch_synchronizer,
            ("synchronize",),
            "batch_synchronizer",
        )
        if not isinstance(provider_id, ProviderId):
            raise TypeError("provider_id must be a ProviderId")
        if isinstance(batch_size, bool) or not isinstance(batch_size, int):
            raise TypeError("batch_size must be an int")
        if batch_size <= 0:
            raise ValueError("batch_size must be greater than zero")

        self._catalog = cast(ProductCatalog, catalog)
        self._catalog_store = cast(CatalogStore, catalog_store)
        self._refresh_store = cast(CatalogRefreshStore, refresh_store)
        self._batch_synchronizer = cast(
            CatalogBatchSynchronizer,
            batch_synchronizer,
        )
        self._provider_id = provider_id
        self._batch_size = batch_size
        self._missing_page_store = missing_page_store
        _validate_reference_result(seed_references, "seed references")
        if any(r.provider_id != provider_id for r in seed_references) or len({r.external_id for r in seed_references}) != len(seed_references):
            raise ValueError("seed references must have unique identities for this provider")
        self._seed_references = tuple(r for r in seed_references if accepts_url is None or accepts_url(r.url))
        self._priority_ids = priority_ids
        self._due_urls = due_urls
        self._accepts_url = accepts_url

    def run(
        self,
        rules: tuple[Rule, ...],
        timestamp: datetime,
        discover: bool = True,
    ) -> CatalogMonitoringResult:
        """Run optional discovery followed by one bounded refresh batch."""
        _validate_run_arguments(rules, timestamp, discover)
        discovered_references: tuple[ProductReference, ...] = ()
        new_references: tuple[ProductReference, ...] = ()
        catalog_error: CatalogError | None = None

        seeded = ()
        if self._seed_references:
            known = {entry.reference.external_id for entry in self._catalog_store.list_entries(self._provider_id)}
            missing_seeds = tuple(r for r in self._seed_references if r.external_id not in known)
            if missing_seeds:
                seeded = self._catalog_store.record_discovery(missing_seeds, timestamp)
                _validate_reference_result(seeded, "seed catalog store")

        if discover:
            try:
                discovered_references = self._catalog.discover()
            except CatalogError as error:
                catalog_error = error
            else:
                _validate_reference_result(
                    discovered_references,
                    "catalog discover",
                )
                new_references = self._catalog_store.record_discovery(
                    discovered_references,
                    timestamp,
                )
                _validate_reference_result(
                    new_references,
                    "catalog store",
                )

        new_references = tuple({(r.provider_id, r.external_id): r for r in (*seeded, *new_references)}.values())
        selection_limit = self._batch_size
        blocked: set[str] = set()
        if self._missing_page_store is not None:
            blocked = {
                p.url for p in self._missing_page_store.load()
                if p.provider_id == self._provider_id and timestamp < p.retry_at
            }
        if self._missing_page_store is not None or self._accepts_url is not None:
            selection_limit = max(selection_limit, len(self._catalog_store.list_entries(self._provider_id)))
        refresh_references = self._refresh_store.list_refresh_batch(
            self._provider_id,
            selection_limit,
        )
        _validate_reference_result(refresh_references, "refresh store")
        available = tuple(
            r for r in refresh_references
            if r.url not in blocked and (self._accepts_url is None or self._accepts_url(r.url))
        )
        if self._priority_ids is not None and self._batch_size > 1:
            ids = self._priority_ids()
            first = tuple(r for r in available if r.external_id in ids)[:max(1, self._batch_size // 5)]
            available = first + tuple(r for r in available if r not in first)
        due = self._due_urls(timestamp) if self._due_urls else set()
        refresh_references = retry_batch(available, due, self._batch_size)
        synchronization: SynchronizationResult | None = None
        if refresh_references:
            synchronization = self._batch_synchronizer.synchronize(
                refresh_references,
                rules,
                timestamp,
            )
            if not isinstance(synchronization, SynchronizationResult):
                raise TypeError(
                    "batch synchronizer must return a SynchronizationResult"
                )
            self._refresh_store.record_refresh_attempt(
                refresh_references,
                timestamp,
            )

        return CatalogMonitoringResult(
            discovered_references=discovered_references,
            new_references=new_references,
            refresh_references=refresh_references,
            synchronization=synchronization,
            catalog_error=catalog_error,
        )


def _validate_dependency(
    dependency: object,
    methods: tuple[str, ...],
    name: str,
) -> None:
    for method in methods:
        if not callable(getattr(dependency, method, None)):
            raise TypeError(f"{name} must expose a callable {method} method")


def _validate_run_arguments(
    rules: object,
    timestamp: object,
    discover: object,
) -> None:
    if not isinstance(rules, tuple) or not all(
        isinstance(rule, Rule) for rule in rules
    ):
        raise TypeError("rules must be a tuple of Rule instances")
    if not isinstance(timestamp, datetime):
        raise TypeError("timestamp must be a datetime")
    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise ValueError("timestamp must be timezone-aware")
    if not isinstance(discover, bool):
        raise TypeError("discover must be a bool")


def _validate_reference_result(value: object, source: str) -> None:
    if not isinstance(value, tuple) or not all(
        isinstance(reference, ProductReference) for reference in value
    ):
        raise TypeError(
            f"{source} must return a tuple of ProductReference values"
        )
