
import asyncio
import platform
import psutil
import socket
import time

from contextlib import asynccontextmanager, suppress
from datetime import datetime, timezone

from fastapi import FastAPI, Query
from fastapi.responses import FileResponse

from app.database import (
    initialize_database,
    save_monitoring_sample,
    get_monitoring_history,
    save_alert,
    get_alert_history,
)


# --------------------------------------------------
# Alert configuration
# --------------------------------------------------

ALERT_THRESHOLDS = {
    "CPU": {
        "warning": 80,
        "critical": 90,
    },
    "Memory": {
        "warning": 80,
        "critical": 90,
    },
    "Disk": {
        "warning": 85,
        "critical": 95,
    },
}

# Stores the last alert severity for each metric.
# This prevents duplicate alerts every 30 seconds.
last_alert_severity = {
    "CPU": None,
    "Memory": None,
    "Disk": None,
}


def get_metric_severity(metric, value):
    """Return the severity and threshold for a metric."""

    thresholds = ALERT_THRESHOLDS[metric]

    if value >= thresholds["critical"]:
        return "CRITICAL", thresholds["critical"]

    if value >= thresholds["warning"]:
        return "WARNING", thresholds["warning"]

    return None, None


def process_metric_alerts(
    timestamp,
    cpu_usage,
    memory_usage,
    disk_usage,
):
    """Save alerts only when severity changes."""

    metrics = {
        "CPU": cpu_usage,
        "Memory": memory_usage,
        "Disk": disk_usage,
    }

    for metric, value in metrics.items():
        severity, threshold = get_metric_severity(
            metric,
            value,
        )

        previous_severity = last_alert_severity[metric]

        # Metric returned to normal.
        if severity is None:
            last_alert_severity[metric] = None
            continue

        # Do not save the same severity repeatedly.
        if severity == previous_severity:
            continue

        message = (
            f"{metric} utilization is {severity.lower()}: "
            f"{value:.1f}%"
        )

        save_alert(
            timestamp=timestamp,
            metric=metric,
            severity=severity,
            value=value,
            threshold=threshold,
            message=message,
        )

        last_alert_severity[metric] = severity


# --------------------------------------------------
# Historical monitoring collection
# --------------------------------------------------

def collect_and_save_monitoring_sample():
    """Collect system metrics and save them to SQLite."""

    cpu_usage = psutil.cpu_percent(interval=1)
    memory_usage = psutil.virtual_memory().percent
    disk_usage = psutil.disk_usage("/").percent

    network_counters = psutil.net_io_counters()

    bytes_sent = (
        network_counters.bytes_sent
        if network_counters
        else 0
    )

    bytes_received = (
        network_counters.bytes_recv
        if network_counters
        else 0
    )

    timestamp = datetime.now(timezone.utc).isoformat()

    save_monitoring_sample(
        timestamp=timestamp,
        cpu_usage_percent=cpu_usage,
        memory_usage_percent=memory_usage,
        disk_usage_percent=disk_usage,
        bytes_sent=bytes_sent,
        bytes_received=bytes_received,
    )

    # Check and save threshold alerts.
    process_metric_alerts(
        timestamp=timestamp,
        cpu_usage=cpu_usage,
        memory_usage=memory_usage,
        disk_usage=disk_usage,
    )


async def monitoring_history_loop():
    """Collect one sample every 30 seconds."""

    while True:
        try:
            await asyncio.to_thread(
                collect_and_save_monitoring_sample
            )

        except Exception as error:
            print(
                f"Historical monitoring sample failed: {error}"
            )

        await asyncio.sleep(30)


# --------------------------------------------------
# Application startup and shutdown
# --------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize database and start background monitoring."""

    initialize_database()

    monitoring_task = asyncio.create_task(
        monitoring_history_loop()
    )

    yield

    monitoring_task.cancel()

    with suppress(asyncio.CancelledError):
        await monitoring_task


app = FastAPI(
    title="Network & Cloud Intelligence",
    description="Cloud Infrastructure Monitoring and Automation System",
    version="1.2.0",
    lifespan=lifespan,
)


# --------------------------------------------------
# General endpoints
# --------------------------------------------------

@app.get("/", tags=["General"])
def home():
    return {
        "message": "Network & Cloud Intelligence API is running",
        "version": "1.2.0",
    }


@app.get("/health", tags=["Monitoring"])
def health_check():
    return {
        "status": "healthy",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


# --------------------------------------------------
# Server monitoring
# --------------------------------------------------

@app.get("/monitoring/server", tags=["Monitoring"])
def server_monitoring():
    cpu_usage = psutil.cpu_percent(interval=1)
    memory = psutil.virtual_memory()
    disk = psutil.disk_usage("/")

    return {
        "hostname": platform.node(),
        "operating_system": platform.system(),
        "os_version": platform.release(),
        "cpu_usage_percent": cpu_usage,
        "memory_usage_percent": memory.percent,
        "memory_total_gb": round(
            memory.total / (1024 ** 3), 2
        ),
        "disk_usage_percent": disk.percent,
        "disk_total_gb": round(
            disk.total / (1024 ** 3), 2
        ),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


# --------------------------------------------------
# Current alert status
# --------------------------------------------------

@app.get("/monitoring/alerts", tags=["Monitoring"])
def monitoring_alerts():
    cpu_usage = psutil.cpu_percent(interval=1)
    memory_usage = psutil.virtual_memory().percent
    disk_usage = psutil.disk_usage("/").percent

    metrics = {
        "CPU": cpu_usage,
        "Memory": memory_usage,
        "Disk": disk_usage,
    }

    alerts = []

    for metric, value in metrics.items():
        severity, threshold = get_metric_severity(
            metric,
            value,
        )

        if severity is None:
            continue

        alerts.append({
            "resource": metric,
            "usage_percent": value,
            "threshold_percent": threshold,
            "severity": severity,
            "message": (
                f"High {metric.lower()} utilization detected"
            ),
        })

    if any(
        alert["severity"] == "CRITICAL"
        for alert in alerts
    ):
        status = "CRITICAL"
    elif alerts:
        status = "WARNING"
    else:
        status = "HEALTHY"

    return {
        "alert_count": len(alerts),
        "status": status,
        "alerts": alerts,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


# --------------------------------------------------
# Alert history
# --------------------------------------------------

@app.get("/monitoring/alerts/history", tags=["Monitoring"])
def monitoring_alert_history(
    limit: int = Query(
        default=100,
        ge=1,
        le=1000,
    )
):
    """Return historical alerts stored in SQLite."""

    records = get_alert_history(limit=limit)

    return {
        "record_count": len(records),
        "records": records,
    }


# --------------------------------------------------
# Network connectivity monitoring
# --------------------------------------------------

@app.get("/monitoring/network", tags=["Monitoring"])
def network_monitoring():
    targets = {
        "Cloudflare": "1.1.1.1",
        "Google DNS": "8.8.8.8",
    }

    results = []

    for name, ip_address in targets.items():
        start_time = time.perf_counter()

        try:
            connection = socket.create_connection(
                (ip_address, 443),
                timeout=3,
            )

            connection.close()

            latency_ms = round(
                (time.perf_counter() - start_time) * 1000,
                2,
            )

            results.append({
                "name": name,
                "ip_address": ip_address,
                "reachable": True,
                "tcp_connection_latency_ms": latency_ms,
            })

        except OSError as error:
            results.append({
                "name": name,
                "ip_address": ip_address,
                "reachable": False,
                "error": str(error),
            })

    reachable_count = sum(
        1 for result in results
        if result["reachable"]
    )

    return {
        "status": (
            "HEALTHY"
            if reachable_count == len(targets)
            else "WARNING"
        ),
        "targets_checked": len(targets),
        "targets_reachable": reachable_count,
        "results": results,
    }


# --------------------------------------------------
# Network interface monitoring
# --------------------------------------------------

@app.get("/monitoring/interfaces", tags=["Monitoring"])
def network_interface_monitoring():
    interface_stats = psutil.net_if_stats()
    interface_counters = psutil.net_io_counters(
        pernic=True
    )

    interfaces = []

    for interface_name, stats in interface_stats.items():
        counters = interface_counters.get(interface_name)

        interfaces.append({
            "interface": interface_name,
            "status": "UP" if stats.isup else "DOWN",
            "speed_mbps": stats.speed,
            "mtu": stats.mtu,
            "bytes_sent": (
                counters.bytes_sent if counters else 0
            ),
            "bytes_received": (
                counters.bytes_recv if counters else 0
            ),
            "packets_sent": (
                counters.packets_sent if counters else 0
            ),
            "packets_received": (
                counters.packets_recv if counters else 0
            ),
            "errors_in": (
                counters.errin if counters else 0
            ),
            "errors_out": (
                counters.errout if counters else 0
            ),
            "drops_in": (
                counters.dropin if counters else 0
            ),
            "drops_out": (
                counters.dropout if counters else 0
            ),
        })

    return {
        "interface_count": len(interfaces),
        "interfaces": interfaces,
    }


# --------------------------------------------------
# Network traffic monitoring
# --------------------------------------------------

@app.get("/monitoring/traffic", tags=["Monitoring"])
def network_traffic_monitoring():
    start_counters = psutil.net_io_counters(
        pernic=True
    )

    start_time = time.perf_counter()

    time.sleep(1)

    end_counters = psutil.net_io_counters(
        pernic=True
    )

    elapsed_seconds = (
        time.perf_counter() - start_time
    )

    interfaces = []

    for interface_name, end in end_counters.items():
        start = start_counters.get(interface_name)

        if start is None:
            continue

        bytes_sent = end.bytes_sent - start.bytes_sent
        bytes_received = (
            end.bytes_recv - start.bytes_recv
        )

        upload_mbps = (
            bytes_sent
            * 8
            / elapsed_seconds
            / 1_000_000
        )

        download_mbps = (
            bytes_received
            * 8
            / elapsed_seconds
            / 1_000_000
        )

        interfaces.append({
            "interface": interface_name,
            "upload_mbps": round(upload_mbps, 3),
            "download_mbps": round(download_mbps, 3),
            "bytes_sent_during_sample": bytes_sent,
            "bytes_received_during_sample": (
                bytes_received
            ),
        })

    return {
        "measurement_interval_seconds": round(
            elapsed_seconds, 2
        ),
        "interfaces": interfaces,
    }


# --------------------------------------------------
# Infrastructure overview
# --------------------------------------------------

@app.get("/monitoring/overview", tags=["Monitoring"])
def infrastructure_overview():
    cpu_usage = psutil.cpu_percent(interval=1)
    memory = psutil.virtual_memory()
    disk = psutil.disk_usage("/")

    interface_stats = psutil.net_if_stats()
    interface_counters = psutil.net_io_counters(
        pernic=True
    )

    total_bytes_sent = sum(
        counters.bytes_sent
        for counters in interface_counters.values()
    )

    total_bytes_received = sum(
        counters.bytes_recv
        for counters in interface_counters.values()
    )

    interfaces_up = sum(
        1 for stats in interface_stats.values()
        if stats.isup
    )

    interfaces_down = sum(
        1 for stats in interface_stats.values()
        if not stats.isup
    )

    return {
        "system": {
            "hostname": platform.node(),
            "operating_system": platform.system(),
        },
        "resource_usage": {
            "cpu_percent": cpu_usage,
            "memory_percent": memory.percent,
            "disk_percent": disk.percent,
        },
        "network": {
            "interfaces_total": len(interface_stats),
            "interfaces_up": interfaces_up,
            "interfaces_down": interfaces_down,
            "total_bytes_sent": total_bytes_sent,
            "total_bytes_received": (
                total_bytes_received
            ),
        },
        "timestamp": datetime.now(
            timezone.utc
        ).isoformat(),
    }


# --------------------------------------------------
# Monitoring history
# --------------------------------------------------

@app.get("/monitoring/history", tags=["Monitoring"])
def monitoring_history(
    limit: int = Query(
        default=100,
        ge=1,
        le=1000,
    )
):
    """Return historical monitoring measurements."""

    records = get_monitoring_history(limit=limit)

    return {
        "record_count": len(records),
        "sampling_interval_seconds": 30,
        "records": records,
    }


# --------------------------------------------------
# Dashboard
# --------------------------------------------------

@app.get("/dashboard", tags=["Dashboard"])
def dashboard():
    return FileResponse("app/dashboard.html")


# --------------------------------------------------
# SNMP monitoring
# --------------------------------------------------

@app.get("/monitoring/snmp", tags=["Monitoring"])
def get_snmp_monitoring():
    """Collect SNMP metrics and process interface alerts."""

    from fastapi import HTTPException
    from app.snmp_monitor import collect_snmp_metrics
    from app.snmp_alerts import process_snmp_alerts

    try:
        metrics = collect_snmp_metrics()

        process_snmp_alerts(metrics)

        return metrics

    except Exception as error:
        print(f"SNMP collection failed: {error}")

        raise HTTPException(
            status_code=503,
            detail=(
                "SNMP collection failed. "
                "Check the SNMP agent and configuration."
            ),
        )


# --------------------------------------------------
# Multi-device SNMP monitoring
# --------------------------------------------------

@app.get(
    "/monitoring/snmp/devices",
    tags=["Monitoring"],
)
def get_snmp_devices_monitoring():
    """Collect SNMP metrics from all configured devices."""

    from fastapi import HTTPException
    from app.snmp_monitor import collect_all_snmp_metrics
    from app.snmp_alerts import process_snmp_alerts

    try:
        metrics = collect_all_snmp_metrics()

        # Process alerts for all successfully collected devices.
        process_snmp_alerts(metrics)

        # Return collection status, device metrics,
        # and any device-specific errors.
        return metrics

    except Exception as error:
        print(
            f"Multi-device SNMP collection failed: {error}"
        )

        raise HTTPException(
            status_code=503,
            detail=(
                "Multi-device SNMP collection failed. "
                "Check the SNMP configuration."
            ),
        )
