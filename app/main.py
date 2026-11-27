from datetime import datetime, timezone
import platform
import psutil
import socket
import time

from fastapi import FastAPI
from fastapi.responses import FileResponse
app = FastAPI(
    title="Network & Cloud Intelligence",
    description="Cloud Infrastructure Monitoring and Automation System",
    version="1.0.0"
)


@app.get("/", tags=["General"])
def home():
    return {
        "message": "Network & Cloud Intelligence API is running",
        "version": "1.0.0"
    }


@app.get("/health", tags=["Monitoring"])
def health_check():
    return {
        "status": "healthy",
        "timestamp": datetime.now(timezone.utc).isoformat()
    }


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
        "memory_total_gb": round(memory.total / (1024 ** 3), 2),
        "disk_usage_percent": disk.percent,
        "disk_total_gb": round(disk.total / (1024 ** 3), 2),
        "timestamp": datetime.now(timezone.utc).isoformat()
    }


@app.get("/monitoring/alerts", tags=["Monitoring"])
def monitoring_alerts():
    cpu_usage = psutil.cpu_percent(interval=1)
    memory_usage = psutil.virtual_memory().percent
    disk_usage = psutil.disk_usage("/").percent

    alerts = []

    if cpu_usage > 80:
        alerts.append({
            "resource": "CPU",
            "usage_percent": cpu_usage,
            "severity": "WARNING",
            "message": "High CPU utilization detected"
        })

    if memory_usage > 80:
        alerts.append({
            "resource": "Memory",
            "usage_percent": memory_usage,
            "severity": "WARNING",
            "message": "High memory utilization detected"
        })

    if disk_usage > 85:
        alerts.append({
            "resource": "Disk",
            "usage_percent": disk_usage,
            "severity": "WARNING",
            "message": "High disk utilization detected"
        })

    return {
        "alert_count": len(alerts),
        "status": "WARNING" if alerts else "HEALTHY",
        "alerts": alerts,
        "timestamp": datetime.now(timezone.utc).isoformat()
    }


@app.get("/monitoring/network", tags=["Monitoring"])
def network_monitoring():
    targets = {
        "Cloudflare": "1.1.1.1",
        "Google DNS": "8.8.8.8"
    }

    results = []

    for name, ip_address in targets.items():
        start_time = time.perf_counter()

        try:
            connection = socket.create_connection(
                (ip_address, 443),
                timeout=3
            )
            connection.close()

            latency_ms = round(
                (time.perf_counter() - start_time) * 1000,
                2
            )

            results.append({
                "name": name,
                "ip_address": ip_address,
                "reachable": True,
                "tcp_connection_latency_ms": latency_ms
            })

        except OSError as error:
            results.append({
                "name": name,
                "ip_address": ip_address,
                "reachable": False,
                "error": str(error)
            })

    reachable_count = sum(
        1 for result in results if result["reachable"]
    )

    return {
        "status": (
            "HEALTHY"
            if reachable_count == len(targets)
            else "WARNING"
        ),
        "targets_checked": len(targets),
        "targets_reachable": reachable_count,
        "results": results
    }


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
            "bytes_sent": counters.bytes_sent if counters else 0,
            "bytes_received": counters.bytes_recv if counters else 0,
            "packets_sent": counters.packets_sent if counters else 0,
            "packets_received": counters.packets_recv if counters else 0,
            "errors_in": counters.errin if counters else 0,
            "errors_out": counters.errout if counters else 0,
            "drops_in": counters.dropin if counters else 0,
            "drops_out": counters.dropout if counters else 0
        })

    return {
        "interface_count": len(interfaces),
        "interfaces": interfaces
    }

@app.get("/monitoring/traffic", tags=["Monitoring"])
def network_traffic_monitoring():
    start_counters = psutil.net_io_counters(pernic=True)
    start_time = time.perf_counter()

    time.sleep(1)

    end_counters = psutil.net_io_counters(pernic=True)
    elapsed_seconds = time.perf_counter() - start_time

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
            "bytes_received_during_sample": bytes_received
        })

    return {
        "measurement_interval_seconds": round(elapsed_seconds, 2),
        "interfaces": interfaces
    }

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
            "operating_system": platform.system()
        },
        "resource_usage": {
            "cpu_percent": cpu_usage,
            "memory_percent": memory.percent,
            "disk_percent": disk.percent
        },
        "network": {
            "interfaces_total": len(interface_stats),
            "interfaces_up": interfaces_up,
            "interfaces_down": interfaces_down,
            "total_bytes_sent": total_bytes_sent,
            "total_bytes_received": total_bytes_received
        },
        "timestamp": datetime.now(timezone.utc).isoformat()
    }

@app.get("/dashboard", tags=["Dashboard"])
def dashboard():
    return FileResponse("app/dashboard.html")
