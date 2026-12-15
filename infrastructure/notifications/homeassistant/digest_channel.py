"""Daily discount digest delivery through Home Assistant."""

import re
from infrastructure.notifications.homeassistant.html_digest import _render_html, _DASHBOARD
from typing import cast

from core.notifications import (
    DailyDiscountDigest,
    NotificationError,
    NotificationDeliveryRejectedError,
)
from infrastructure.homeassistant import HomeAssistantClient, HomeAssistantError, HomeAssistantRequestRejectedError

_ENTITY_PATTERN = re.compile(r"notify\.[a-z0-9_]+")


class HomeAssistantDailyDiscountDigestChannel:
    """Delegate daily discount digests to a Home Assistant notify entity."""

    def __init__(
        self,
        client: HomeAssistantClient,
        entity_id: str,
        title: str = "Price Watch Daily Digest",
        *,
        html_enabled: bool = False,
    ) -> None:
        """Configure the client, destination entity and message title."""
        if not callable(getattr(client, "call_service", None)):
            raise TypeError("client must expose a callable call_service method")
        if not isinstance(entity_id, str):
            raise TypeError("entity_id must be a string")
        if _ENTITY_PATTERN.fullmatch(entity_id) is None:
            raise ValueError("entity_id must match notify.<object_id>")
        if not isinstance(title, str):
            raise TypeError("title must be a string")
        if not title.strip():
            raise ValueError("title cannot be blank")
        self._client = cast(HomeAssistantClient, client)
        self._entity_id = entity_id
        self._title = title
        if not isinstance(html_enabled, bool):
            raise TypeError("html_enabled must be a boolean")
        self._html_enabled = html_enabled

    def send(self, digest: DailyDiscountDigest) -> None:
        """Dispatch exactly one HA action with the selected presentation."""
        if not isinstance(digest, DailyDiscountDigest):
            raise TypeError("digest must be a DailyDiscountDigest")
        data = {"entity_id": self._entity_id, "title": self._title, "message": digest.message}
        if self._html_enabled:
            data["html"] = _render_html(digest)
            data["message"] = f"Dashboard Price Watch · {_DASHBOARD}\n\n{digest.message}"
        try:
            self._client.call_service("smtp" if self._html_enabled else "notify", "send_message", data)
        except HomeAssistantRequestRejectedError as error:
            raise NotificationDeliveryRejectedError("Home Assistant rejected the daily digest request before execution") from error
        except HomeAssistantError as error:
            raise NotificationError(
                "Home Assistant daily digest delivery failed"
            ) from error
