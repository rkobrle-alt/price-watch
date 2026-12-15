"""Shared catalog dashboard and Supervisor ingress boundary."""

from infrastructure.dashboard.catalog import Dashboard
from infrastructure.dashboard.server import serve_dashboard

__all__ = ["Dashboard", "serve_dashboard"]
