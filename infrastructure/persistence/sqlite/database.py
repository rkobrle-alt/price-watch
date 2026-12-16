"""Private versioned SQLite database lifecycle for durable stores."""

import sqlite3
from contextlib import closing
from pathlib import Path
from hashlib import file_digest
from tempfile import NamedTemporaryFile

SCHEMA_VERSION = 9

_CATALOG_COLUMNS_V1 = (
    "sequence",
    "provider_id",
    "external_id",
    "url",
    "first_seen_at",
    "last_seen_at",
)
_CATALOG_COLUMNS = _CATALOG_COLUMNS_V1 + ("last_refresh_attempt_at",)
_OBSERVATION_COLUMNS = ("sequence", "product_id", "snapshot")
_RESERVATION_COLUMNS = (
    "product_id",
    "rule_type",
    "currency",
    "price_amount",
    "reserved_at",
)
_DIGEST_RESERVATION_COLUMNS = ("calendar_date", "reserved_at")
_OPERATIONAL_STATE_COLUMNS = ("id", "payload")
_DIGEST_BASELINE_COLUMNS = ("calendar_date", "product_ids")
_WEEKLY_OPERATIONAL_COLUMNS = ("period_start", "payload")
_LEGACY_TABLES = {"catalog_entries", "observations"}
_VERSION_THREE_TABLES = _LEGACY_TABLES | {"notification_reservations"}
_VERSION_FOUR_TABLES = _VERSION_THREE_TABLES | {"daily_digest_reservations"}
_VERSION_FIVE_TABLES = _VERSION_FOUR_TABLES | {"operational_state"}
_VERSION_SIX_TABLES = _VERSION_FIVE_TABLES | {"daily_digest_baselines"}
_VERSION_SEVEN_TABLES = _VERSION_SIX_TABLES | {"weekly_operational_summaries"}
_VERSION_EIGHT_TABLES = _VERSION_SEVEN_TABLES | {"missing_product_pages"}
_REQUIRED_TABLES = _VERSION_EIGHT_TABLES | {"digest_delivery_attempts"}


class SqlitePersistenceError(Exception):
    """Report an internal SQLite lifecycle or schema failure."""


class SqliteDatabase:
    """Open, initialize, migrate, validate and close one Price Watch database."""

    def __init__(self, path: Path, timeout_seconds: int) -> None:
        """Retain already validated connection configuration."""
        self._path = path
        self._timeout_seconds = timeout_seconds

    def open(self) -> sqlite3.Connection:
        """Open and validate a connection, initializing an empty database."""
        connection: sqlite3.Connection | None = None
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            connection = sqlite3.connect(
                self._path,
                timeout=self._timeout_seconds,
            )
            self._initialize(connection)
            return connection
        except (OSError, sqlite3.Error, SqlitePersistenceError) as error:
            if connection is not None:
                _close_after_failed_open(connection)
            if isinstance(error, SqlitePersistenceError):
                raise
            raise SqlitePersistenceError("failed to open SQLite database") from error

    def close(self, connection: sqlite3.Connection) -> None:
        """Close one operation connection and translate close failures."""
        try:
            connection.close()
        except sqlite3.Error as error:
            raise SqlitePersistenceError("failed to close SQLite database") from error

    def _initialize(self, connection: sqlite3.Connection) -> None:
        version = _read_user_version(connection)
        tables = _user_tables(connection)
        if 1 <= version < SCHEMA_VERSION:
            _backup_before_upgrade(connection, self._path, version)
        if version == 0:
            if tables:
                raise SqlitePersistenceError(
                    "unversioned SQLite database contains user tables"
                )
            _create_schema(connection)
        elif version == 1:
            _validate_schema_columns(
                connection,
                _CATALOG_COLUMNS_V1,
                _LEGACY_TABLES,
                False,
            )
            _migrate_version_one(connection)
            _validate_schema_columns(
                connection,
                _CATALOG_COLUMNS,
                _LEGACY_TABLES,
                False,
            )
            _migrate_version_two(connection)
            _validate_schema_columns(
                connection,
                _CATALOG_COLUMNS,
                _VERSION_THREE_TABLES,
                True,
                False,
            )
            _migrate_version_three(connection)
            _validate_schema_columns(
                connection,
                _CATALOG_COLUMNS,
                _VERSION_FOUR_TABLES,
                True,
                True,
                False,
            )
            _migrate_version_four(connection)
            _validate_schema_columns(
                connection,
                _CATALOG_COLUMNS,
                _VERSION_FIVE_TABLES,
                True,
                True,
                True,
                False,
            )
            _migrate_version_five(connection)
        elif version == 2:
            _validate_schema_columns(
                connection,
                _CATALOG_COLUMNS,
                _LEGACY_TABLES,
                False,
            )
            _migrate_version_two(connection)
            _validate_schema_columns(
                connection,
                _CATALOG_COLUMNS,
                _VERSION_THREE_TABLES,
                True,
                False,
            )
            _migrate_version_three(connection)
            _validate_schema_columns(
                connection,
                _CATALOG_COLUMNS,
                _VERSION_FOUR_TABLES,
                True,
                True,
                False,
            )
            _migrate_version_four(connection)
            _validate_schema_columns(
                connection,
                _CATALOG_COLUMNS,
                _VERSION_FIVE_TABLES,
                True,
                True,
                True,
                False,
            )
            _migrate_version_five(connection)
        elif version == 3:
            _validate_schema_columns(
                connection,
                _CATALOG_COLUMNS,
                _VERSION_THREE_TABLES,
                True,
                False,
            )
            _migrate_version_three(connection)
            _validate_schema_columns(
                connection,
                _CATALOG_COLUMNS,
                _VERSION_FOUR_TABLES,
                True,
                True,
                False,
            )
            _migrate_version_four(connection)
            _validate_schema_columns(
                connection,
                _CATALOG_COLUMNS,
                _VERSION_FIVE_TABLES,
                True,
                True,
                True,
                False,
            )
            _migrate_version_five(connection)
        elif version == 4:
            _validate_schema_columns(
                connection,
                _CATALOG_COLUMNS,
                _VERSION_FOUR_TABLES,
                True,
                True,
                False,
            )
            _migrate_version_four(connection)
            _validate_schema_columns(
                connection,
                _CATALOG_COLUMNS,
                _VERSION_FIVE_TABLES,
                True,
                True,
                True,
                False,
            )
            _migrate_version_five(connection)
        elif version == 5:
            _validate_schema_columns(
                connection,
                _CATALOG_COLUMNS,
                _VERSION_FIVE_TABLES,
                True,
                True,
                True,
                False,
            )
            _migrate_version_five(connection)
        elif version == 6:
            _validate_schema_columns(
                connection,
                _CATALOG_COLUMNS,
                _VERSION_SIX_TABLES,
                True,
                True,
                True,
                True,
            )
        elif version not in {7, 8, SCHEMA_VERSION}:
            raise SqlitePersistenceError(
                f"unsupported SQLite schema version: {version}"
            )
        if 1 <= version <= 6:
            _migrate_version_six(connection)
        if 1 <= version <= 7:
            _validate_schema_columns(connection, _CATALOG_COLUMNS, _VERSION_SEVEN_TABLES, True, True, True, True, True)
            try:
                with connection:
                    connection.execute("BEGIN IMMEDIATE")
                    _create_missing_page_table(connection)
                    _validate_missing_page_schema(connection)
                    connection.execute("PRAGMA user_version = 8")
            except sqlite3.Error as error:
                raise SqlitePersistenceError("failed to migrate missing-page schema") from error
        if 1 <= version <= 8:
            _validate_schema_columns(connection, _CATALOG_COLUMNS, _VERSION_EIGHT_TABLES, True, True, True, True, True)
            _validate_missing_page_schema(connection)
            try:
                with connection:
                    connection.execute("BEGIN IMMEDIATE")
                    _create_digest_delivery_table(connection)
                    _validate_digest_delivery_schema(connection)
                    connection.execute("PRAGMA user_version = 9")
            except sqlite3.Error as error:
                raise SqlitePersistenceError("failed to migrate digest delivery schema") from error
        _validate_schema(connection)


def _backup_before_upgrade(connection, path, version):
    directory = path.parent / "migration-backups"
    directory.mkdir(exist_ok=True)
    with NamedTemporaryFile(dir=directory, suffix=".tmp", delete=False) as handle:
        temp = Path(handle.name)
    try:
        with closing(sqlite3.connect(temp)) as copy:
            connection.backup(copy)
            if copy.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                raise SqlitePersistenceError("pre-migration backup check failed")
        with temp.open("rb") as stream:
            fingerprint = file_digest(stream, "sha256").hexdigest()
        temp.replace(directory / f"{path.name}.v{version}.{fingerprint}.sqlite3")
    finally:
        temp.unlink(missing_ok=True)


def validate_store_configuration(path: object, timeout_seconds: object) -> Path:
    """Validate shared public SQLite constructor arguments."""
    if not isinstance(path, Path):
        raise TypeError("path must be a Path")
    if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, int):
        raise TypeError("timeout_seconds must be an int")
    if timeout_seconds <= 0:
        raise ValueError("timeout_seconds must be greater than zero")
    return path


def _read_user_version(connection: sqlite3.Connection) -> int:
    row = connection.execute("PRAGMA user_version").fetchone()
    if row is None or len(row) != 1 or not isinstance(row[0], int):
        raise SqlitePersistenceError("invalid SQLite schema version result")
    return row[0]


def _user_tables(connection: sqlite3.Connection) -> set[str]:
    rows = connection.execute(
        "SELECT name FROM sqlite_master "
        "WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
    ).fetchall()
    return {row[0] for row in rows}


def _create_schema(connection: sqlite3.Connection) -> None:
    try:
        with connection:
            connection.execute(
                "CREATE TABLE catalog_entries ("
                "sequence INTEGER PRIMARY KEY AUTOINCREMENT, "
                "provider_id TEXT NOT NULL, "
                "external_id TEXT NOT NULL, "
                "url TEXT NOT NULL, "
                "first_seen_at TEXT NOT NULL, "
                "last_seen_at TEXT NOT NULL, "
                "last_refresh_attempt_at TEXT, "
                "UNIQUE(provider_id, external_id)"
                ")"
            )
            connection.execute(
                "CREATE TABLE observations ("
                "sequence INTEGER PRIMARY KEY AUTOINCREMENT, "
                "product_id TEXT NOT NULL, "
                "snapshot TEXT NOT NULL"
                ")"
            )
            connection.execute(
                "CREATE INDEX observations_product_sequence "
                "ON observations(product_id, sequence)"
            )
            _create_refresh_index(connection)
            _create_reservation_table(connection)
            _create_digest_reservation_table(connection)
            _create_operational_state_table(connection)
            _create_digest_baseline_table(connection)
            _create_weekly_operational_table(connection)
            _create_missing_page_table(connection)
            _create_digest_delivery_table(connection)
            connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
    except sqlite3.Error as error:
        raise SqlitePersistenceError("failed to initialize SQLite schema") from error


def _migrate_version_one(connection: sqlite3.Connection) -> None:
    try:
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                "ALTER TABLE catalog_entries "
                "ADD COLUMN last_refresh_attempt_at TEXT"
            )
            _create_refresh_index(connection)
            connection.execute("PRAGMA user_version = 2")
    except sqlite3.Error as error:
        raise SqlitePersistenceError("failed to migrate SQLite schema") from error


def _migrate_version_five(connection: sqlite3.Connection) -> None:
    try:
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            _create_digest_baseline_table(connection)
            connection.execute("PRAGMA user_version = 6")
    except sqlite3.Error as error:
        raise SqlitePersistenceError("failed to migrate SQLite schema") from error


def _migrate_version_six(connection: sqlite3.Connection) -> None:
    try:
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            _create_weekly_operational_table(connection)
            connection.execute("PRAGMA user_version = 7")
    except sqlite3.Error as error:
        raise SqlitePersistenceError("failed to migrate SQLite schema") from error


def _migrate_version_two(connection: sqlite3.Connection) -> None:
    try:
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            _create_reservation_table(connection)
            connection.execute("PRAGMA user_version = 3")
    except sqlite3.Error as error:
        raise SqlitePersistenceError("failed to migrate SQLite schema") from error


def _migrate_version_three(connection: sqlite3.Connection) -> None:
    try:
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            _create_digest_reservation_table(connection)
            connection.execute("PRAGMA user_version = 4")
    except sqlite3.Error as error:
        raise SqlitePersistenceError("failed to migrate SQLite schema") from error


def _migrate_version_four(connection: sqlite3.Connection) -> None:
    try:
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            _create_operational_state_table(connection)
            connection.execute("PRAGMA user_version = 5")
    except sqlite3.Error as error:
        raise SqlitePersistenceError("failed to migrate SQLite schema") from error


def _create_refresh_index(connection: sqlite3.Connection) -> None:
    connection.execute(
        "CREATE INDEX catalog_refresh_order ON catalog_entries("
        "provider_id, last_refresh_attempt_at, sequence"
        ")"
    )


def _create_reservation_table(connection: sqlite3.Connection) -> None:
    connection.execute(
        "CREATE TABLE notification_reservations ("
        "product_id TEXT NOT NULL, "
        "rule_type TEXT NOT NULL, "
        "currency TEXT NOT NULL, "
        "price_amount TEXT NOT NULL, "
        "reserved_at TEXT NOT NULL, "
        "PRIMARY KEY(product_id, rule_type, currency, price_amount)"
        ")"
    )


def _create_digest_reservation_table(connection: sqlite3.Connection) -> None:
    connection.execute(
        "CREATE TABLE daily_digest_reservations ("
        "calendar_date TEXT PRIMARY KEY, "
        "reserved_at TEXT NOT NULL"
        ")"
    )


def _create_operational_state_table(connection: sqlite3.Connection) -> None:
    connection.execute(
        "CREATE TABLE operational_state ("
        "id INTEGER PRIMARY KEY CHECK(id = 1), "
        "payload TEXT NOT NULL"
        ")"
    )


def _create_digest_baseline_table(connection: sqlite3.Connection) -> None:
    connection.execute(
        "CREATE TABLE daily_digest_baselines ("
        "calendar_date TEXT PRIMARY KEY, "
        "product_ids TEXT NOT NULL"
        ")"
    )


def _create_weekly_operational_table(connection: sqlite3.Connection) -> None:
    connection.execute(
        "CREATE TABLE weekly_operational_summaries ("
        "period_start TEXT PRIMARY KEY, "
        "payload TEXT NOT NULL"
        ")"
    )


def _create_missing_page_table(connection: sqlite3.Connection) -> None:
    connection.execute(
        "CREATE TABLE IF NOT EXISTS missing_product_pages (provider_id TEXT NOT NULL, "
        "url TEXT NOT NULL, failures INTEGER NOT NULL, checked_at TEXT NOT NULL, "
        "retry_at TEXT NOT NULL, PRIMARY KEY(provider_id, url))"
    )


def _validate_missing_page_schema(connection: sqlite3.Connection) -> None:
    if _table_columns(connection, "missing_product_pages") != (
        "provider_id", "url", "failures", "checked_at", "retry_at"
    ):
        raise SqlitePersistenceError("missing_product_pages schema is incompatible")


def _create_digest_delivery_table(connection: sqlite3.Connection) -> None:
    connection.execute(
        "CREATE TABLE IF NOT EXISTS digest_delivery_attempts (calendar_date TEXT PRIMARY KEY, "
        "phase TEXT NOT NULL, updated_at TEXT NOT NULL, product_count INTEGER NOT NULL, "
        "promotion_included INTEGER NOT NULL, promotion_missing INTEGER NOT NULL)"
    )
    connection.execute(
        "INSERT OR IGNORE INTO digest_delivery_attempts "
        "SELECT calendar_date, 'legacy_reserved', reserved_at, 0, 0, 0 FROM daily_digest_reservations"
    )


def _validate_digest_delivery_schema(connection: sqlite3.Connection) -> None:
    if _table_columns(connection, "digest_delivery_attempts") != (
        "calendar_date", "phase", "updated_at", "product_count", "promotion_included", "promotion_missing"
    ):
        raise SqlitePersistenceError("digest_delivery_attempts schema is incompatible")


def _validate_schema(connection: sqlite3.Connection) -> None:
    _validate_missing_page_schema(connection)
    _validate_digest_delivery_schema(connection)
    _validate_schema_columns(
        connection,
        _CATALOG_COLUMNS,
        _REQUIRED_TABLES,
        True,
        True,
        True,
        True,
        True,
    )


def _validate_schema_columns(
    connection: sqlite3.Connection,
    catalog_columns: tuple[str, ...],
    required_tables: set[str],
    validate_reservations: bool,
    validate_digest_reservations: bool = False,
    validate_operational_state: bool = False,
    validate_digest_baselines: bool = False,
    validate_weekly_operational: bool = False,
) -> None:
    tables = _user_tables(connection)
    if not required_tables.issubset(tables):
        raise SqlitePersistenceError("SQLite schema is missing required tables")
    if _table_columns(connection, "catalog_entries") != catalog_columns:
        raise SqlitePersistenceError("catalog_entries schema is incompatible")
    if _table_columns(connection, "observations") != _OBSERVATION_COLUMNS:
        raise SqlitePersistenceError("observations schema is incompatible")
    if validate_reservations and (
        _table_columns(connection, "notification_reservations")
        != _RESERVATION_COLUMNS
    ):
        raise SqlitePersistenceError(
            "notification_reservations schema is incompatible"
        )
    if validate_digest_reservations and (
        _table_columns(connection, "daily_digest_reservations")
        != _DIGEST_RESERVATION_COLUMNS
    ):
        raise SqlitePersistenceError(
            "daily_digest_reservations schema is incompatible"
        )
    if validate_operational_state and (
        _table_columns(connection, "operational_state")
        != _OPERATIONAL_STATE_COLUMNS
    ):
        raise SqlitePersistenceError("operational_state schema is incompatible")
    if validate_digest_baselines and (
        _table_columns(connection, "daily_digest_baselines")
        != _DIGEST_BASELINE_COLUMNS
    ):
        raise SqlitePersistenceError(
            "daily_digest_baselines schema is incompatible"
        )
    if validate_weekly_operational and (
        _table_columns(connection, "weekly_operational_summaries")
        != _WEEKLY_OPERATIONAL_COLUMNS
    ):
        raise SqlitePersistenceError(
            "weekly_operational_summaries schema is incompatible"
        )


def _table_columns(
    connection: sqlite3.Connection,
    table: str,
) -> tuple[str, ...]:
    rows = connection.execute(f"PRAGMA table_info({table})").fetchall()
    return tuple(row[1] for row in rows)


def _close_after_failed_open(connection: sqlite3.Connection) -> None:
    try:
        connection.close()
    except sqlite3.Error:
        return
