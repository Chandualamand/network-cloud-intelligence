
import os

from app.database import save_alert


# --------------------------------------------------
# SNMP alert configuration
# --------------------------------------------------

SNMP_TRAFFIC_WARNING_MBPS = float(
    os.getenv("SNMP_TRAFFIC_WARNING_MBPS", "80")
)

# Alert states are tracked independently per device.
# Key format: (target, interface_index, alert_type)
_last_alert_state = {}


# --------------------------------------------------
# Alert processing
# --------------------------------------------------

def process_snmp_alerts(snmp_data):
    """
    Process alerts for either one device or multiple devices.
    """

    if not isinstance(snmp_data, dict):
        return

    # Multi-device response.
    if "devices" in snmp_data:
        for device_data in snmp_data.get("devices", []):
            process_snmp_alerts(device_data)

        return

    # Single-device response.
    if snmp_data.get("status") != "SUCCESS":
        return

    target = snmp_data.get("target", "Unknown")
    timestamp = snmp_data.get("timestamp")

    interfaces = snmp_data.get("interfaces", [])

    for interface in interfaces:
        interface_index = interface.get("index")
        interface_name = interface.get("name", "Unknown")
        interface_status = interface.get("status", "UNKNOWN")

        # --------------------------------------------------
        # Interface status alert
        # --------------------------------------------------

        status_key = (
            target,
            interface_index,
            "status",
        )

        metric = (
            f"SNMP {target} Interface {interface_name} "
            f"(index {interface_index}) Status"
        )

        if interface_status == "DOWN":
            severity = "CRITICAL"

            message = (
                f"SNMP device {target}: interface "
                f"{interface_name} (index {interface_index}) "
                f"is DOWN"
            )

            previous_severity = _last_alert_state.get(
                status_key
            )

            if previous_severity != severity:
                save_alert(
                    timestamp=timestamp,
                    metric=metric,
                    severity=severity,
                    value=0.0,
                    threshold=1.0,
                    message=message,
                )

                _last_alert_state[status_key] = severity

        elif interface_status == "UP":
            # Reset state after interface recovery.
            _last_alert_state[status_key] = None

        # UNKNOWN status is ignored.
        # It does not generate an alert or clear existing state.

        # --------------------------------------------------
        # Interface traffic alert
        # --------------------------------------------------

        download_mbps = interface.get("download_mbps")
        upload_mbps = interface.get("upload_mbps")

        if download_mbps is None or upload_mbps is None:
            continue

        download_mbps = float(download_mbps)
        upload_mbps = float(upload_mbps)

        highest_rate = max(
            download_mbps,
            upload_mbps,
        )

        traffic_key = (
            target,
            interface_index,
            "traffic",
        )

        traffic_metric = (
            f"SNMP {target} Interface {interface_name} "
            f"(index {interface_index}) Traffic"
        )

        if highest_rate >= SNMP_TRAFFIC_WARNING_MBPS:
            severity = "WARNING"

            message = (
                f"SNMP device {target}: interface "
                f"{interface_name} (index {interface_index}) "
                f"traffic is high. "
                f"Download {download_mbps:.3f} Mbps, "
                f"Upload {upload_mbps:.3f} Mbps"
            )

            previous_severity = _last_alert_state.get(
                traffic_key
            )

            if previous_severity != severity:
                save_alert(
                    timestamp=timestamp,
                    metric=traffic_metric,
                    severity=severity,
                    value=highest_rate,
                    threshold=SNMP_TRAFFIC_WARNING_MBPS,
                    message=message,
                )

                _last_alert_state[traffic_key] = severity

        else:
            # Reset after traffic returns below threshold.
            _last_alert_state[traffic_key] = None
