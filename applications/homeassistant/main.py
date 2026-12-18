"""Home Assistant App process boundary and outcome mapping."""

import os
import sys
from contextlib import nullcontext
from infrastructure.dashboard import serve_dashboard
from collections.abc import Callable, Mapping
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from typing import TextIO
from uuid import UUID, uuid4

from applications.homeassistant.composition import (
    _HomeAssistantComposition,
    _compose_homeassistant,
)
from applications.homeassistant.command_listener import (
    _MaintenanceCommandListener,
)
from applications.homeassistant.configuration import parse_homeassistant_options
from applications.homeassistant.cycle import (
    execute_catalog_cycle as _execute_catalog_cycle,
    execute_explicit_cycle as _execute_cycle,
    publish_maintenance_status as _publish_maintenance_status,
    publish_storage_warning as _publish_storage_warning,
)
from applications.homeassistant.lifecycle import (
    _TerminationRequested,
    _termination_signal_handler,
)
from applications.homeassistant.maintenance_command import (
    MaintenanceCommandProcessor,
)
from applications.scheduler import IntervalScheduler
from applications.version import VERSION
from core.catalog import CatalogStoreError
from core.configuration import ConfigurationError
from core.notifications import (
    DailyDigestReservationError,
    NotificationError,
    NotificationReservationError,
)
from core.operations import OperationalStateError
from core.rules import RuleError
from core.scheduler import Delay, SchedulerError
from core.state import StateStoreError
from infrastructure.configuration.json import JsonConfigurationLoader
from infrastructure.scheduler import SystemDelay
from infrastructure.persistence.sqlite import (
    TimestampedRetentionBackupFileFactory,
)
from infrastructure.persistence.migration import (
    MigrationArchiveError,
    ZipMigrationArchive,
)

_DATA_DIRECTORY = Path("/data")
_OPTIONS_PATH = _DATA_DIRECTORY / "options.json"
_MIGRATION_DIRECTORY = Path("/share/price-watch-migration")


def _configure_mail(composition, options):
    if composition.dashboard and options.get("receipt_imap_user"):
        composition.dashboard.shopping.mail_settings = (
            options.get("receipt_imap_host", "imap.gmail.com"), options["receipt_imap_user"],
            options.get("receipt_imap_secret"), options.get("receipt_imap_folder", "PriceWatch"),
        )


def run(
    options: Mapping[str, object],
    access_token: str,
    stdout: TextIO,
    stderr: TextIO,
    clock: Callable[[], datetime],
    notification_id_factory: Callable[[], UUID],
    delay: Delay,
    *,
    data_directory: Path = _DATA_DIRECTORY,
    max_cycles: int | None = None,
    command_input: TextIO | None = None,
    migration_directory: Path = _MIGRATION_DIRECTORY,
) -> int:
    """Run the Supervisor-hosted monitor with explicit process dependencies."""
    _validate_dependencies(
        options,
        access_token,
        stdout,
        stderr,
        clock,
        notification_id_factory,
        delay,
        data_directory,
        max_cycles,
        command_input,
        migration_directory,
    )
    if not access_token.strip():
        _write(stderr, "error: SUPERVISOR_TOKEN cannot be blank\n")
        return 2
    try:
        config = parse_homeassistant_options(options, data_directory)
        migration_archive = ZipMigrationArchive(migration_directory)
        if config.migration_import is not None:
            migration_archive.import_state(
                config.migration_import.archive_file,
                config.migration_import.archive_sha256,
                data_directory,
                options,
            )
            _write(
                stdout,
                "migration import complete: "
                f"file={config.migration_import.archive_file} "
                f"sha256={config.migration_import.archive_sha256}\n",
            )
        composition = _compose_homeassistant(
            config,
            access_token,
            clock,
            notification_id_factory,
        )
        _configure_mail(composition, options)
    except (ConfigurationError, ValueError) as error:
        _write(stderr, f"error: {error}\n")
        return 2
    except MigrationArchiveError as error:
        _write(stderr, f"error: {error}\n")
        return 1

    operation_lock = Lock()
    maintenance_context = composition.maintenance_status
    if command_input is not None and maintenance_context is not None:
        maintenance_context = replace(
            maintenance_context,
            apply_available=True,
        )
        composition = replace(
            composition,
            maintenance_status=maintenance_context,
        )

    completed = 0
    provider_error_cycles = 0
    catalog_error_cycles = 0
    status_error_cycles = 0

    def cycle() -> None:
        nonlocal completed, provider_error_cycles
        nonlocal catalog_error_cycles, status_error_cycles
        with operation_lock:
            timestamp = clock()
            if composition.catalog_workflow is None:
                result, status_published = _execute_cycle(
                    composition,
                    stdout,
                    stderr,
                    timestamp,
                )
                has_provider_errors = bool(result.provider_errors)
                has_catalog_error = False
            else:
                try:
                    catalog_result, status_published = _execute_catalog_cycle(
                        composition,
                        stdout,
                        stderr,
                        timestamp,
                        completed % composition.discovery_interval_cycles == 0,
                    )
                except (
                    CatalogStoreError,
                    DailyDigestReservationError,
                    NotificationReservationError,
                    OperationalStateError,
                    StateStoreError,
                ):
                    _publish_storage_warning(composition, timestamp, stderr)
                    raise
                synchronization = catalog_result.synchronization
                has_provider_errors = bool(
                    synchronization is not None
                    and synchronization.provider_errors
                )
                has_catalog_error = catalog_result.catalog_error is not None
            completed += 1
            if has_provider_errors:
                provider_error_cycles += 1
            if has_catalog_error:
                catalog_error_cycles += 1
            if not status_published:
                status_error_cycles += 1

    if command_input is not None:
        processor = None
        publish_preview = None
        if maintenance_context is not None:
            processor = MaintenanceCommandProcessor(
                maintenance_context.retention_manager,
                maintenance_context.retention_days,
                TimestampedRetentionBackupFileFactory(
                    data_directory / "retention-backups"
                ),
            )
            publish_preview = lambda timestamp: _publish_maintenance_status(
                composition,
                timestamp,
                stderr,
            )
        _MaintenanceCommandListener(
            command_input,
            stdout,
            stderr,
            clock,
            operation_lock,
            processor,
            publish_preview,
            lambda timestamp: migration_archive.export(
                data_directory,
                options,
                timestamp,
                VERSION,
            ),
        ).start()

    scheduler = IntervalScheduler(cycle, delay)
    try:
        listener = (serve_dashboard(composition.dashboard)
                    if composition.dashboard is not None and max_cycles is None else nullcontext())
        actions = (composition.mobile.listen(access_token)
                   if composition.mobile is not None and max_cycles is None else nullcontext())
        with listener, actions:
            result = scheduler.run(composition.interval, max_cycles)
    except _TerminationRequested:
        _write_watch_outcome(
            stdout,
            "watch stopped",
            completed,
            provider_error_cycles,
            catalog_error_cycles,
            status_error_cycles,
            composition.catalog_workflow is not None,
        )
        return 0
    except KeyboardInterrupt:
        _write_watch_outcome(
            stdout,
            "watch stopped",
            completed,
            provider_error_cycles,
            catalog_error_cycles,
            status_error_cycles,
            composition.catalog_workflow is not None,
        )
        return 130
    except (
        CatalogStoreError,
        DailyDigestReservationError,
        StateStoreError,
        RuleError,
        NotificationError,
        NotificationReservationError,
        OperationalStateError,
        SchedulerError,
    ) as error:
        _write(stderr, f"error: {error}\n")
        return 1

    _write_watch_outcome(
        stdout,
        "watch complete",
        result.cycles_completed,
        provider_error_cycles,
        catalog_error_cycles,
        status_error_cycles,
        composition.catalog_workflow is not None,
    )
    return 1 if (
        provider_error_cycles or catalog_error_cycles or status_error_cycles
    ) else 0


def main() -> int:
    """Run from Supervisor-managed options, token and process facilities."""
    access_token = os.environ.get("SUPERVISOR_TOKEN")
    if access_token is None or not access_token.strip():
        _write(sys.stderr, "error: SUPERVISOR_TOKEN is required\n")
        return 2
    try:
        options = JsonConfigurationLoader().load(_OPTIONS_PATH)
    except ConfigurationError as error:
        _write(sys.stderr, f"error: {error}\n")
        return 2
    with _termination_signal_handler():
        try:
            return run(
                options,
                access_token,
                sys.stdout,
                sys.stderr,
                lambda: datetime.now(UTC),
                uuid4,
                SystemDelay(),
                data_directory=_DATA_DIRECTORY,
                command_input=sys.stdin,
                migration_directory=_MIGRATION_DIRECTORY,
            )
        except _TerminationRequested:
            _write(sys.stdout, "shutdown complete: before monitoring\n")
            return 0


def _write_watch_outcome(
    stream: TextIO,
    label: str,
    cycles: int,
    provider_error_cycles: int,
    catalog_error_cycles: int,
    status_error_cycles: int,
    catalog_mode: bool,
) -> None:
    catalog_text = (
        f"catalog_error_cycles={catalog_error_cycles} " if catalog_mode else ""
    )
    _write(
        stream,
        f"{label}: cycles={cycles} "
        f"provider_error_cycles={provider_error_cycles} "
        f"{catalog_text}"
        f"status_error_cycles={status_error_cycles}\n",
    )


def _validate_dependencies(
    options: object,
    access_token: object,
    stdout: object,
    stderr: object,
    clock: object,
    notification_id_factory: object,
    delay: object,
    data_directory: object,
    max_cycles: object,
    command_input: object,
    migration_directory: object,
) -> None:
    if not isinstance(options, Mapping):
        raise TypeError("options must be a Mapping")
    if not isinstance(access_token, str):
        raise TypeError("access_token must be a string")
    _validate_stream(stdout, "stdout")
    _validate_stream(stderr, "stderr")
    if not callable(clock):
        raise TypeError("clock must be callable")
    if not callable(notification_id_factory):
        raise TypeError("notification_id_factory must be callable")
    if not callable(getattr(delay, "wait", None)):
        raise TypeError("delay must expose a callable wait method")
    if not isinstance(data_directory, Path):
        raise TypeError("data_directory must be a Path")
    if max_cycles is not None:
        if isinstance(max_cycles, bool) or not isinstance(max_cycles, int):
            raise TypeError("max_cycles must be an int or None")
        if max_cycles <= 0:
            raise ValueError("max_cycles must be positive")
    if command_input is not None and not callable(
        getattr(command_input, "readline", None)
    ):
        raise TypeError(
            "command_input must expose a callable readline method or be None"
        )
    if not isinstance(migration_directory, Path):
        raise TypeError("migration_directory must be a Path")


def _validate_stream(stream: object, name: str) -> None:
    if not callable(getattr(stream, "write", None)) or not callable(
        getattr(stream, "flush", None)
    ):
        raise TypeError(f"{name} must expose callable write and flush methods")


def _write(stream: TextIO, text: str) -> None:
    stream.write(text)
    stream.flush()
