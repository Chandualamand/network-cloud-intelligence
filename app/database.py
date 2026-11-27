
import sqlite3
from pathlib import Path

DB_PATH = (
    Path(__file__).resolve().parent.parent
    / "data"
    / "monitoring.db"
)


def initialize_database():
    """Create monitoring, alert, network, and incident tables."""

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(DB_PATH) as connection:

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS monitoring_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                cpu_usage_percent REAL NOT NULL,
                memory_usage_percent REAL NOT NULL,
                disk_usage_percent REAL NOT NULL,
                bytes_sent INTEGER NOT NULL,
                bytes_received INTEGER NOT NULL
            )
            """
        )

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS alert_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                metric TEXT NOT NULL,
                severity TEXT NOT NULL,
                value REAL NOT NULL,
                threshold REAL NOT NULL,
                message TEXT NOT NULL
            )
            """
        )

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS network_check_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                target_name TEXT NOT NULL,
                ip_address TEXT NOT NULL,
                reachable INTEGER NOT NULL,
                latency_ms REAL,
                error TEXT
            )
            """
        )

        # New table for network incident detection
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS network_incident_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                incident_type TEXT NOT NULL,
                severity TEXT NOT NULL,
                target_name TEXT NOT NULL,
                ip_address TEXT NOT NULL,
                description TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'OPEN',
                occurrence_count INTEGER NOT NULL DEFAULT 1,
                last_occurrence TEXT NOT NULL,
                resolved_at TEXT
            )
            """
        )

        connection.commit()


def save_monitoring_sample(
    timestamp,
    cpu_usage_percent,
    memory_usage_percent,
    disk_usage_percent,
    bytes_sent,
    bytes_received,
):
    """Save one system monitoring sample."""

    with sqlite3.connect(DB_PATH) as connection:
        connection.execute(
            """
            INSERT INTO monitoring_history (
                timestamp,
                cpu_usage_percent,
                memory_usage_percent,
                disk_usage_percent,
                bytes_sent,
                bytes_received
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                timestamp,
                cpu_usage_percent,
                memory_usage_percent,
                disk_usage_percent,
                bytes_sent,
                bytes_received,
            ),
        )

        connection.commit()


def get_monitoring_history(limit=100):
    """Return recent samples from oldest to newest."""

    with sqlite3.connect(DB_PATH) as connection:
        connection.row_factory = sqlite3.Row

        rows = connection.execute(
            """
            SELECT
                timestamp,
                cpu_usage_percent,
                memory_usage_percent,
                disk_usage_percent,
                bytes_sent,
                bytes_received
            FROM monitoring_history
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    rows = list(reversed(rows))

    return [dict(row) for row in rows]


def save_alert(
    timestamp,
    metric,
    severity,
    value,
    threshold,
    message,
):
    """Save one monitoring alert."""

    with sqlite3.connect(DB_PATH) as connection:
        connection.execute(
            """
            INSERT INTO alert_history (
                timestamp,
                metric,
                severity,
                value,
                threshold,
                message
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                timestamp,
                metric,
                severity,
                value,
                threshold,
                message,
            ),
        )

        connection.commit()


def get_alert_history(limit=100):
    """Return recent alerts from newest to oldest."""

    with sqlite3.connect(DB_PATH) as connection:
        connection.row_factory = sqlite3.Row

        rows = connection.execute(
            """
            SELECT
                id,
                timestamp,
                metric,
                severity,
                value,
                threshold,
                message
            FROM alert_history
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    return [dict(row) for row in rows]


def save_network_check(
    timestamp,
    target_name,
    ip_address,
    reachable,
    latency_ms=None,
    error=None,
):
    """Save one network connectivity measurement."""

    with sqlite3.connect(DB_PATH) as connection:
        connection.execute(
            """
            INSERT INTO network_check_history (
                timestamp,
                target_name,
                ip_address,
                reachable,
                latency_ms,
                error
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                timestamp,
                target_name,
                ip_address,
                int(reachable),
                latency_ms,
                error,
            ),
        )

        connection.commit()


def get_network_check_history(limit=100):
    """Return recent network checks from oldest to newest."""

    with sqlite3.connect(DB_PATH) as connection:
        connection.row_factory = sqlite3.Row

        rows = connection.execute(
            """
            SELECT
                timestamp,
                target_name,
                ip_address,
                reachable,
                latency_ms,
                error
            FROM network_check_history
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    rows = list(reversed(rows))

    return [dict(row) for row in rows]


def get_network_checks_since(start_timestamp):
    """Return all network checks recorded since a UTC timestamp."""

    with sqlite3.connect(DB_PATH) as connection:
        connection.row_factory = sqlite3.Row

        rows = connection.execute(
            """
            SELECT
                timestamp,
                target_name,
                ip_address,
                reachable,
                latency_ms,
                error
            FROM network_check_history
            WHERE timestamp >= ?
            ORDER BY timestamp ASC, id ASC
            """,
            (start_timestamp,),
        ).fetchall()

    return [dict(row) for row in rows]


def save_network_incident(
    timestamp,
    incident_type,
    severity,
    target_name,
    ip_address,
    description,
):
    """
    Save a network incident.

    If the same incident is already open for the target,
    update its occurrence count instead of creating duplicates.
    """

    with sqlite3.connect(DB_PATH) as connection:
        connection.row_factory = sqlite3.Row

        existing = connection.execute(
            """
            SELECT id, occurrence_count
            FROM network_incident_history
            WHERE incident_type = ?
              AND target_name = ?
              AND ip_address = ?
              AND status = 'OPEN'
            ORDER BY id DESC
            LIMIT 1
            """,
            (
                incident_type,
                target_name,
                ip_address,
            ),
        ).fetchone()

        if existing:
            connection.execute(
                """
                UPDATE network_incident_history
                SET
                    timestamp = ?,
                    severity = ?,
                    description = ?,
                    occurrence_count = occurrence_count + 1,
                    last_occurrence = ?
                WHERE id = ?
                """,
                (
                    timestamp,
                    severity,
                    description,
                    timestamp,
                    existing["id"],
                ),
            )

            incident_id = existing["id"]

        else:
            cursor = connection.execute(
                """
                INSERT INTO network_incident_history (
                    timestamp,
                    incident_type,
                    severity,
                    target_name,
                    ip_address,
                    description,
                    status,
                    occurrence_count,
                    last_occurrence,
                    resolved_at
                )
                VALUES (?, ?, ?, ?, ?, ?, 'OPEN', 1, ?, NULL)
                """,
                (
                    timestamp,
                    incident_type,
                    severity,
                    target_name,
                    ip_address,
                    description,
                    timestamp,
                ),
            )

            incident_id = cursor.lastrowid

        connection.commit()

    return incident_id


def get_network_incident_history(limit=100):
    """Return recent network incidents, newest first."""

    with sqlite3.connect(DB_PATH) as connection:
        connection.row_factory = sqlite3.Row

        rows = connection.execute(
            """
            SELECT
                id,
                timestamp,
                incident_type,
                severity,
                target_name,
                ip_address,
                description,
                status,
                occurrence_count,
                last_occurrence,
                resolved_at
            FROM network_incident_history
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    return [dict(row) for row in rows]


def get_open_network_incidents(limit=100):
    """Return currently open network incidents."""

    with sqlite3.connect(DB_PATH) as connection:
        connection.row_factory = sqlite3.Row

        rows = connection.execute(
            """
            SELECT
                id,
                timestamp,
                incident_type,
                severity,
                target_name,
                ip_address,
                description,
                status,
                occurrence_count,
                last_occurrence,
                resolved_at
            FROM network_incident_history
            WHERE status = 'OPEN'
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    return [dict(row) for row in rows]


def update_network_incident_status(
    incident_id,
    status,
    timestamp,
):
    """Update an incident status to OPEN or RESOLVED."""

    status = status.upper()

    if status not in ("OPEN", "RESOLVED"):
        raise ValueError("Status must be OPEN or RESOLVED")

    resolved_at = timestamp if status == "RESOLVED" else None

    with sqlite3.connect(DB_PATH) as connection:
        cursor = connection.execute(
            """
            UPDATE network_incident_history
            SET
                status = ?,
                resolved_at = ?
            WHERE id = ?
            """,
            (
                status,
                resolved_at,
                incident_id,
            ),
        )

        connection.commit()

        return cursor.rowcount
