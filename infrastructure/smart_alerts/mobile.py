"""Companion price notifications with single-use preference actions."""

import json
import logging
import re
from contextlib import contextmanager
from http.client import HTTPException
from secrets import token_hex
from threading import Event, RLock, Thread
from urllib.request import Request, urlopen

from core.advice import recommend
from core.state import StateStoreError
from core.watch import DigestWatchPolicy, DigestWatchPreferences
from infrastructure.homeassistant import HomeAssistantError

_EVENT = "mobile_app_notification_action"
_LOG = logging.getLogger(__name__)
_LOG.setLevel(logging.INFO)
_LOG.addHandler(logging.StreamHandler())


class MobilePush:
    """Deliver to explicit Companion targets and apply only issued actions."""

    def __init__(self, client, services, dashboard, clock):
        """Share the installed dashboard's preference store and injected time."""
        self.client = client
        self.services = services
        self.dashboard = dashboard
        self.clock = clock
        self.file = dashboard.path.with_name("mobile-actions.json")
        self.lock = RLock()

    def _active(self):
        now = self.clock().timestamp()
        saved = json.loads(self.file.read_text("utf8")) if self.file.exists() else {}
        if not isinstance(saved, dict):
            raise ValueError("Invalid mobile action store")
        return {key: value for key, value in saved.items()
                if isinstance(value, list) and len(value) == 2 and value[1] > now}

    def _save(self, active):
        temp = self.file.with_suffix(".tmp")
        temp.write_text(json.dumps(active), encoding="utf8")
        temp.replace(self.file)

    def send_alert(self, digest, heading):
        """Send a single product card per service. Never retry ambiguous calls."""
        policy = DigestWatchPolicy(digest.watch_preferences or DigestWatchPreferences())
        for p, history in zip(digest.products, digest.price_assessments, strict=True):
            token = token_hex(16)
            key = str(p.id.value)
            with self.lock:
                active = {k: v for k, v in self._active().items() if v[0] != key}
                active[token] = [key, self.clock().timestamp() + 86400]
                self._save(active)
            actions = []
            if re.fullmatch(r"https://(?:www\.)?lidl\.cz/p/[\w-]+/p[0-9]+", p.url):
                actions.append({"action": "URI", "title": "Koupit", "uri": p.url})
            actions.extend([
                {"action": "PW_F_" + token, "title": "Sledovat"},
                {"action": "PW_H_" + token, "title": "Skrýt"},
            ])
            tip = recommend(history)
            score = "" if tip.score is None else f"{tip.score}/100 · "
            price = str(p.current_price.amount).replace(".", ",")
            discount = f"{p.discount_percent.value:.1f}".replace(".", ",")
            rule = policy.preference(p)
            target = rule and rule.target_price
            goal = ""
            if target:
                goal = f" · cíl {str(target.amount).replace('.', ',')} {target.currency.value}"
            payload = {
                "title": "Price Watch · " + heading,
                "message": f"{p.name[:140]}\n{price} {p.currency.value}{goal} · sleva {discount} %\n{score}{tip.action}",
                "data": {"actions": actions, "tag": "price-watch-" + key, "group": "price-watch"},
            }
            for service in self.services:
                try:
                    self.client.call_service("notify", service.removeprefix("notify."), payload)
                except HomeAssistantError:
                    _LOG.warning("Mobile push failed or uncertain")
                else:
                    _LOG.info("Mobile push accepted by HA")

    def handle(self, event):
        """Acknowledge one choice per alert, including across restarts."""
        if not isinstance(event, dict) or event.get("event_type") != _EVENT:
            return
        data = event.get("data")
        action = data.get("action") if isinstance(data, dict) else None
        match = re.fullmatch(r"PW_([FH])_([a-f0-9]{32})", str(action))
        if not match:
            return
        with self.lock:
            active = self._active()
            entry = active.pop(match[2], None)
            if entry is None:
                return
            self._save(active)
            field = "favorite" if match[1] == "F" else "hidden"
            self.dashboard.edit(dict(id=entry[0], field=field, value=True))
            _LOG.info("Mobile preference saved")

    def _listen(self, token, stop):
        request = Request("http://supervisor/core/api/stream?restrict=" + _EVENT,
                          headers={"Authorization": "Bearer " + token, "Accept": "text/event-stream"})
        while not stop.is_set():
            try:
                with urlopen(request, timeout=85) as stream:
                    connected = False
                    for raw in stream:
                        if stop.is_set():
                            return
                        if raw.startswith(b"data: "):
                            value = raw[6:].strip()
                            if value != b"ping":
                                self.handle(json.loads(value))
                            elif not connected:
                                _LOG.info("Price Watch mobile actions connected")
                                connected = True
            except (HTTPException, OSError, ValueError, TypeError, StateStoreError):
                _LOG.warning("Mobile action stream interrupted, reconnecting")
            stop.wait(5)

    @contextmanager
    def listen(self, token):
        """Run the filtered event listener only while the app is running."""
        stop = Event()
        worker = Thread(target=self._listen, args=(token, stop), daemon=True)
        worker.start()
        try:
            yield
        finally:
            stop.set()
