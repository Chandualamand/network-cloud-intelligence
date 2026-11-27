
import sqlite3
from pathlib import Path

DB_PATH = (
    Path(__file__).resolve().parent.parent
    / "data"
    / "monitoring.db"
)


def initialize_database():
    """Create monitoring and alert history tables."""

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(DB_PATH) as connection:

        # Monitoring samples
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

        # Alert history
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

        connection.commit()


def save_monitoring_sample(
    timestamp,
    cpu_usage_percent,
    memory_usage_percent,
    disk_usage_percent,
    bytes_sent,
    bytes_received,
):
    """Save one monitoring sample."""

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
