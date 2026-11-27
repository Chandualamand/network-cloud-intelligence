
import asyncio
import platform
import psutil
import socket
import time

from contextlib import asynccontextmanager, suppress
from datetime import datetime, timezone, timedelta

from fastapi import FastAPI, Query, HTTPException
from fastapi.responses import FileResponse

from app.database import (
    initialize_database,
    save_monitoring_sample,
    get_monitoring_history,
    save_alert,
    get_alert_history,
    save_network_check,
    get_network_check_history,
    get_network_checks_since,
    save_network_incident,
    get_network_incident_history,
    get_open_network_incidents,
    update_network_incident_status,
)


# --------------------------------------------------
# Alert configuration
# --------------------------------------------------

ALERT_THRESHOLDS = {
    "CPU": {"warning": 80, "critical": 90},
    "Memory": {"warning": 80, "critical": 90},
    "Disk": {"warning": 85, "critical": 95},
}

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
            metric, value
        )

        previous_severity = last_alert_severity[metric]

        if severity is None:
            last_alert_severity[metric] = None
            continue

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
# Network health score calculation
# --------------------------------------------------

def calculate_latency_score(latency_ms):
    """
    Convert average latency into a score out of 100.

    These are configurable lab thresholds, not
    universal network performance standards.
    """

    if latency_ms <= 50:
        return 100

    if latency_ms <= 100:
        return 90

    if latency_ms <= 200:
        return 75

    if latency_ms <= 300:
        return 60

    return 40


def get_network_health_status(score):
    """Convert a numerical score into a health status."""

    if score >= 90:
        return "EXCELLENT"

    if score >= 75:
        return "GOOD"

    if score >= 60:
        return "DEGRADED"

    return "CRITICAL"


def calculate_network_health(availability, average_latency):
    """
    Calculate network health using:
    Availability: 70%
    Latency: 30%

    When latency is unavailable, use availability alone.
    """

    if availability is None:
        return None, None

    if average_latency is None:
        return round(availability, 2), None

    latency_score = calculate_latency_score(
        average_latency
    )

    health_score = (
        availability * 0.70
        + latency_score * 0.30
    )

    return round(health_score, 2), latency_score


# --------------------------------------------------
# Network incident detection
# --------------------------------------------------

def process_network_incident(
    timestamp,
    target_name,
    ip_address,
    reachable,
    latency_ms=None,
    error=None,
):
    """
    Detect network incidents using the latest three checks.

    Connectivity failure:
        Three consecutive failed checks.

    High latency:
        Three consecutive successful checks above 200 ms.

    Existing incidents are updated rather than duplicated.
    """

    recent_records = get_network_check_history(
        limit=100
    )

    target_records = [
        record
        for record in recent_records
        if record["target_name"] == target_name
    ]

    latest_checks = target_records[-3:]

    open_incidents = get_open_network_incidents(
        limit=100
    )

    target_open_incidents = [
        incident
        for incident in open_incidents
        if (
            incident["target_name"] == target_name
            and incident["ip_address"] == ip_address
        )
    ]

    # Resolve connectivity incidents after recovery.
    if reachable:
        for incident in target_open_incidents:
            if (
                incident["incident_type"]
                == "CONNECTIVITY_FAILURE"
            ):
                update_network_incident_status(
                    incident_id=incident["id"],
                    status="RESOLVED",
                    timestamp=timestamp,
                )

    # Resolve high-latency incidents when latency improves.
    if (
        reachable
        and latency_ms is not None
        and latency_ms <= 200
    ):
        for incident in target_open_incidents:
            if (
                incident["incident_type"]
                == "HIGH_LATENCY"
            ):
                update_network_incident_status(
                    incident_id=incident["id"],
                    status="RESOLVED",
                    timestamp=timestamp,
                )

    if len(latest_checks) < 3:
        return

    # Check for three consecutive failures.
    all_failed = all(
        not bool(record["reachable"])
        for record in latest_checks
    )

    if all_failed:
        save_network_incident(
            timestamp=timestamp,
            incident_type="CONNECTIVITY_FAILURE",
            severity="CRITICAL",
            target_name=target_name,
            ip_address=ip_address,
            description=(
                f"{target_name} ({ip_address}) failed "
                "three consecutive connectivity checks. "
                f"Latest error: "
                f"{error or 'Unknown error'}"
            ),
        )

        return

    # Check for three consecutive high-latency results.
    all_high_latency = all(
        bool(record["reachable"])
        and record["latency_ms"] is not None
        and record["latency_ms"] > 200
        for record in latest_checks
    )

    if all_high_latency:
        average_latency = sum(
            record["latency_ms"]
            for record in latest_checks
        ) / 3

        save_network_incident(
            timestamp=timestamp,
            incident_type="HIGH_LATENCY",
            severity="WARNING",
            target_name=target_name,
            ip_address=ip_address,
            description=(
                f"{target_name} ({ip_address}) has "
                "high TCP connection latency. "
                f"Latest three-check average: "
                f"{average_latency:.2f} ms"
            ),
        )


# --------------------------------------------------
# Historical system monitoring
# --------------------------------------------------

def collect_and_save_monitoring_sample():
    """Collect system metrics and save them to SQLite."""

    cpu_usage = psutil.cpu_percent(interval=1)
    memory_usage = psutil.virtual_memory().percent
    disk_usage = psutil.disk_usage("/").percent

    network_counters = psutil.net_io_counters()

    bytes_sent = (
        network_counters.bytes_sent
        if network_counters else 0
    )

    bytes_received = (
        network_counters.bytes_recv
        if network_counters else 0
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

    process_metric_alerts(
        timestamp=timestamp,
        cpu_usage=cpu_usage,
        memory_usage=memory_usage,
        disk_usage=disk_usage,
    )


async def monitoring_history_loop():
    """Collect one system sample every 30 seconds."""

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
    version="1.5.0",
    lifespan=lifespan,
)


# --------------------------------------------------
# General endpoints
# --------------------------------------------------

@app.get("/", tags=["General"])
def home():
    return {
        "message": "Network & Cloud Intelligence API is running",
        "version": "1.5.0",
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
            metric, value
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
    limit: int = Query(default=100, ge=1, le=1000)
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
    """Check external connectivity and save results."""

    targets = {
        "Cloudflare": "1.1.1.1",
        "Google DNS": "8.8.8.8",
    }

    results = []

    for name, ip_address in targets.items():
        start_time = time.perf_counter()
        timestamp = datetime.now(timezone.utc).isoformat()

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

            save_network_check(
                timestamp=timestamp,
                target_name=name,
                ip_address=ip_address,
                reachable=True,
                latency_ms=latency_ms,
                error=None,
            )

            process_network_incident(
                timestamp=timestamp,
                target_name=name,
                ip_address=ip_address,
                reachable=True,
                latency_ms=latency_ms,
                error=None,
            )

            results.append({
                "name": name,
                "ip_address": ip_address,
                "reachable": True,
                "tcp_connection_latency_ms": latency_ms,
            })

        except OSError as error:
            error_message = str(error)

            save_network_check(
                timestamp=timestamp,
                target_name=name,
                ip_address=ip_address,
                reachable=False,
                latency_ms=None,
                error=error_message,
            )

            process_network_incident(
                timestamp=timestamp,
                target_name=name,
                ip_address=ip_address,
                reachable=False,
                latency_ms=None,
                error=error_message,
            )

            results.append({
                "name": name,
                "ip_address": ip_address,
                "reachable": False,
                "error": error_message,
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
# Network connectivity history
# --------------------------------------------------

@app.get(
    "/monitoring/network/history",
    tags=["Monitoring"],
)
def network_check_history(
    limit: int = Query(default=100, ge=1, le=1000)
):
    """Return historical network connectivity checks."""

    records = get_network_check_history(limit=limit)

    return {
        "record_count": len(records),
        "records": records,
    }


# --------------------------------------------------
# Network uptime and availability monitoring
# --------------------------------------------------

@app.get(
    "/monitoring/network/availability",
    tags=["Monitoring"],
)
def network_availability(
    hours: int = Query(default=24, ge=1, le=720)
):
    """Calculate observed network availability."""

    end_time = datetime.now(timezone.utc)
    start_time = end_time - timedelta(hours=hours)

    records = get_network_checks_since(
        start_timestamp=start_time.isoformat()
    )

    targets = {}

    for record in records:
        name = record["target_name"]

        if name not in targets:
            targets[name] = {
                "target_name": name,
                "ip_address": record["ip_address"],
                "total_checks": 0,
                "successful_checks": 0,
                "failed_checks": 0,
                "latencies": [],
                "first_check": record["timestamp"],
                "last_check": record["timestamp"],
            }

        target = targets[name]

        target["total_checks"] += 1
        target["last_check"] = record["timestamp"]

        if record["reachable"]:
            target["successful_checks"] += 1

            if record["latency_ms"] is not None:
                target["latencies"].append(
                    record["latency_ms"]
                )
        else:
            target["failed_checks"] += 1

    results = []

    for target in targets.values():
        total = target["total_checks"]
        successful = target["successful_checks"]

        availability = (
            successful / total * 100
            if total > 0 else None
        )

        latencies = target.pop("latencies")

        average_latency = (
            round(sum(latencies) / len(latencies), 2)
            if latencies else None
        )

        results.append({
            **target,
            "availability_percent": (
                round(availability, 2)
                if availability is not None else None
            ),
            "average_latency_ms": average_latency,
        })

    return {
        "time_window_hours": hours,
        "period_start": start_time.isoformat(),
        "period_end": end_time.isoformat(),
        "total_records": len(records),
        "targets_monitored": len(results),
        "targets": results,
        "calculation_method": (
            "Successful recorded checks / total recorded checks * 100"
        ),
        "note": (
            "Availability represents observed recorded checks, "
            "not continuous uptime."
        ),
    }


# --------------------------------------------------
# Network health score
# --------------------------------------------------

@app.get(
    "/monitoring/network/health",
    tags=["Monitoring"],
)
def network_health_score(
    hours: int = Query(default=24, ge=1, le=720)
):
    """
    Calculate a network health score for each monitored target.

    Availability contributes 70%.
    Latency contributes 30%.
    """

    end_time = datetime.now(timezone.utc)
    start_time = end_time - timedelta(hours=hours)

    records = get_network_checks_since(
        start_timestamp=start_time.isoformat()
    )

    targets = {}

    for record in records:
        name = record["target_name"]

        if name not in targets:
            targets[name] = {
                "target_name": name,
                "ip_address": record["ip_address"],
                "total_checks": 0,
                "successful_checks": 0,
                "failed_checks": 0,
                "latencies": [],
            }

        target = targets[name]
        target["total_checks"] += 1

        if record["reachable"]:
            target["successful_checks"] += 1

            if record["latency_ms"] is not None:
                target["latencies"].append(
                    record["latency_ms"]
                )
        else:
            target["failed_checks"] += 1

    results = []

    for target in targets.values():
        total = target["total_checks"]
        successful = target["successful_checks"]
        failed = target["failed_checks"]
        latencies = target.pop("latencies")

        availability = (
            successful / total * 100
            if total else None
        )

        average_latency = (
            round(sum(latencies) / len(latencies), 2)
            if latencies else None
        )

        health_score, latency_score = (
            calculate_network_health(
                availability,
                average_latency,
            )
        )

        health_status = (
            get_network_health_status(health_score)
            if health_score is not None
            else "NO DATA"
        )

        results.append({
            **target,
            "failed_checks": failed,
            "availability_percent": (
                round(availability, 2)
                if availability is not None else None
            ),
            "average_latency_ms": average_latency,
            "latency_score": latency_score,
            "network_health_score": health_score,
            "health_status": health_status,
        })

    scored_targets = [
        target["network_health_score"]
        for target in results
        if target["network_health_score"] is not None
    ]

    overall_score = (
        round(
            sum(scored_targets) / len(scored_targets),
            2,
        )
        if scored_targets else None
    )

    overall_status = (
        get_network_health_status(overall_score)
        if overall_score is not None
        else "NO DATA"
    )

    return {
        "time_window_hours": hours,
        "period_start": start_time.isoformat(),
        "period_end": end_time.isoformat(),
        "overall_network_health_score": overall_score,
        "overall_health_status": overall_status,
        "targets_monitored": len(results),
        "targets_with_data": len(scored_targets),
        "targets": results,
        "scoring_weights": {
            "availability_percent": 70,
            "latency_score": 30,
        },
        "latency_scoring": {
            "50_ms_or_less": 100,
            "51_to_100_ms": 90,
            "101_to_200_ms": 75,
            "201_to_300_ms": 60,
            "above_300_ms": 40,
        },
        "status_ranges": {
            "EXCELLENT": "90-100",
            "GOOD": "75-89.99",
            "DEGRADED": "60-74.99",
            "CRITICAL": "Below 60",
        },
        "calculation_note": (
            "The overall score is the average of the individual "
            "target scores. If latency data is unavailable, "
            "availability alone determines that target's score."
        ),
        "data_note": (
            "This is a lab health indicator calculated from "
            "recorded checks, not an SLA or continuous uptime guarantee."
        ),
    }


# --------------------------------------------------
# Network incident history and management
# --------------------------------------------------

@app.get(
    "/monitoring/network/incidents/history",
    tags=["Monitoring"],
)
def network_incidents_history(
    limit: int = Query(default=100, ge=1, le=1000)
):
    """Return recent network incidents."""

    records = get_network_incident_history(
        limit=limit
    )

    return {
        "record_count": len(records),
        "records": records,
    }


@app.get(
    "/monitoring/network/incidents/open",
    tags=["Monitoring"],
)
def network_open_incidents(
    limit: int = Query(default=100, ge=1, le=1000)
):
    """Return currently open network incidents."""

    records = get_open_network_incidents(
        limit=limit
    )

    return {
        "open_incident_count": len(records),
        "records": records,
    }


@app.patch(
    "/monitoring/network/incidents/{incident_id}/status",
    tags=["Monitoring"],
)
def update_network_incident(
    incident_id: int,
    status: str = Query(...),
):
    """Manually open or resolve a network incident."""

    status = status.upper()

    if status not in ("OPEN", "RESOLVED"):
        raise HTTPException(
            status_code=400,
            detail="Status must be OPEN or RESOLVED.",
        )

    timestamp = datetime.now(timezone.utc).isoformat()

    updated_rows = update_network_incident_status(
        incident_id=incident_id,
        status=status,
        timestamp=timestamp,
    )

    if updated_rows == 0:
        raise HTTPException(
            status_code=404,
            detail="Network incident not found.",
        )

    return {
        "incident_id": incident_id,
        "status": status,
        "updated": True,
        "timestamp": timestamp,
    }


# --------------------------------------------------
# Network interface monitoring
# --------------------------------------------------

@app.get("/monitoring/interfaces", tags=["Monitoring"])
def network_interface_monitoring():
    interface_stats = psutil.net_if_stats()
    interface_counters = psutil.net_io_counters(pernic=True)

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
    start_counters = psutil.net_io_counters(pernic=True)
    start_time = time.perf_counter()

    time.sleep(1)

    end_counters = psutil.net_io_counters(pernic=True)

    elapsed_seconds = (
        time.perf_counter() - start_time
    )

    interfaces = []

    for interface_name, end in end_counters.items():
        start = start_counters.get(interface_name)

        if start is None:
            continue

        bytes_sent = end.bytes_sent - start.bytes_sent
        bytes_received = end.bytes_recv - start.bytes_recv

        upload_mbps = (
            bytes_sent * 8 / elapsed_seconds / 1_000_000
        )

        download_mbps = (
            bytes_received * 8 / elapsed_seconds / 1_000_000
        )

        interfaces.append({
            "interface": interface_name,
            "upload_mbps": round(upload_mbps, 3),
            "download_mbps": round(download_mbps, 3),
            "bytes_sent_during_sample": bytes_sent,
            "bytes_received_during_sample": bytes_received,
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
    interface_counters = psutil.net_io_counters(pernic=True)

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
            "total_bytes_received": total_bytes_received,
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
    limit: int = Query(default=100, ge=1, le=1000)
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

    from app.snmp_monitor import collect_all_snmp_metrics
    from app.snmp_alerts import process_snmp_alerts

    try:
        metrics = collect_all_snmp_metrics()
        process_snmp_alerts(metrics)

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
