"""Select due references without bypassing the caller's eligibility rules."""

from core.catalog import ProductReference


def retry_batch(available: tuple[ProductReference, ...], due: set[str],
                size: int) -> tuple[ProductReference, ...]:
    """Reserve up to a fifth for retries while leaving room for regular checks."""
    if size < 3 or not due:
        return available[:size]
    chosen = tuple(r for r in available if r.url in due)[:max(1, size // 5)]
    return (chosen + tuple(r for r in available if r not in chosen))[:size]
