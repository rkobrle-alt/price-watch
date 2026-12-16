"""Coordinate missing-page evidence using the deterministic Core policy."""

from collections.abc import Callable
from datetime import datetime

from core.catalog import MissingPagePolicy, MissingProductPage, MissingProductPageStore
from core.domain import Product, ProviderId
from core.provider import ProviderError, ProviderProductNotFoundError
from core.state import LatestSnapshotReader, StateSnapshot


class ProductPageTracker:
    """Share durable missing-page outcomes between normal and digest refresh."""

    def __init__(self, store: MissingProductPageStore) -> None:
        """Retain an injected persistence boundary."""
        self.store = store

    def record(
        self, provider_id: ProviderId, products: tuple[Product, ...],
        errors: tuple[ProviderError, ...], timestamp: datetime,
    ) -> None:
        """Clear successful resources and advance only typed missing failures."""
        pages = {(p.provider_id, p.url): p for p in self.store.load()}
        for product in products:
            pages.pop((product.provider_id, product.url), None)
        for error in errors:
            if isinstance(error, ProviderProductNotFoundError):
                key = (provider_id, error.url)
                pages[key] = MissingPagePolicy().record(provider_id, error.url, timestamp, pages.get(key))
        self.store.save(tuple(pages.values()))


class PageAwareSnapshotReader:
    """Exclude known missing URLs without mutating historical observations."""

    def __init__(self, reader: LatestSnapshotReader, store: MissingProductPageStore,
                 page_key: Callable[[str], str] = str) -> None:
        """Retain explicit observation and lifecycle readers."""
        self._reader = reader
        self._store = store
        self._page_key = page_key

    def latest_snapshots(self) -> tuple[StateSnapshot, ...]:
        """Return latest observations for resources not currently missing."""
        return self.visible(self._reader.latest_snapshots(), self._store.load(), self._page_key)

    @staticmethod
    def visible(snapshots: tuple[StateSnapshot, ...], pages: tuple[MissingProductPage, ...],
                page_key: Callable[[str], str]) -> tuple[StateSnapshot, ...]:
        """Select current page evidence without rewriting any SKU's history."""
        missing = {}
        for page in pages:
            key = page.provider_id, page_key(page.url)
            missing[key] = max(page.checked_at, missing.get(key, page.checked_at))
        latest = {}
        for snapshot in snapshots:
            product = snapshot.product
            key = product.provider_id, page_key(product.url)
            if key in missing and missing[key] >= snapshot.timestamp:
                continue
            if key not in latest or snapshot.timestamp > latest[key].timestamp:
                latest[key] = snapshot
        return tuple(latest.values())
