
import os
import re
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv


# --------------------------------------------------
# Configuration
# --------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent

load_dotenv(PROJECT_ROOT / ".env")

SNMP_TARGET = os.getenv("SNMP_TARGET", "127.0.0.1")
SNMP_COMMUNITY = os.getenv("SNMP_COMMUNITY", "")
SNMP_TIMEOUT = float(os.getenv("SNMP_TIMEOUT", "2"))
SNMP_RETRIES = int(os.getenv("SNMP_RETRIES", "1"))

SNMP_INTERFACE_INDEX = int(
    os.getenv("SNMP_INTERFACE_INDEX", "2")
)

# Multiple targets separated by commas.
SNMP_DEVICES = [
    device.strip()
    for device in os.getenv(
        "SNMP_DEVICES",
        SNMP_TARGET,
    ).split(",")
    if device.strip()
]

SYSTEM_OID = ".1.3.6.1.2.1.1"
INTERFACE_TABLE_OID = ".1.3.6.1.2.1.2.2.1"

IF_DESCR = ".1.3.6.1.2.1.2.2.1.2"
IF_OPER_STATUS = ".1.3.6.1.2.1.2.2.1.8"
IF_IN_OCTETS = ".1.3.6.1.2.1.2.2.1.10"
IF_OUT_OCTETS = ".1.3.6.1.2.1.2.2.1.16"

# Traffic counters are tracked separately for each device.
# Key format: (target, interface_index)
_previous_counters = {}


# --------------------------------------------------
# SNMP command helper
# --------------------------------------------------

def snmp_walk(oid, target=None):
    """Execute snmpwalk against a specified SNMP target."""

    if not SNMP_COMMUNITY:
        raise RuntimeError(
            "SNMP_COMMUNITY is missing from the .env file"
        )

    device_target = target or SNMP_TARGET

    command = [
        "snmpwalk",
        "-On",
        "-v2c",
        "-c",
        SNMP_COMMUNITY,
        "-t",
        str(SNMP_TIMEOUT),
        "-r",
        str(SNMP_RETRIES),
        device_target,
        oid,
    ]

    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        timeout=SNMP_TIMEOUT * (SNMP_RETRIES + 1) + 5,
        check=False,
    )

    if result.returncode != 0:
        error_message = (
            result.stderr.strip()
            or result.stdout.strip()
        )

        raise RuntimeError(
            f"SNMP query failed for {device_target}, "
            f"OID {oid}: {error_message}"
        )

    return result.stdout.splitlines()


# --------------------------------------------------
# SNMP output parsing
# --------------------------------------------------

def parse_snmp_lines(lines):
    """Convert snmpwalk output into OID-value pairs."""

    parsed = {}

    for line in lines:
        match = re.match(
            r"^\s*\.?(\d+(?:\.\d+)+)\s+=\s+(.*)$",
            line,
        )

        if not match:
            continue

        oid = "." + match.group(1)
        value = match.group(2).strip()

        parsed[oid] = value

    return parsed


def clean_snmp_value(value):
    """Remove the SNMP data type prefix and quotes."""

    if ": " in value:
        value = value.split(": ", 1)[1]

    value = value.strip()

    if value.startswith('"') and value.endswith('"'):
        value = value[1:-1]

    return value


def get_integer(value):
    """Extract an integer from an SNMP value."""

    cleaned = clean_snmp_value(value)

    match = re.search(r"-?\d+", cleaned)

    if match:
        return int(match.group(0))

    return None


# --------------------------------------------------
# Interface traffic rate
# --------------------------------------------------

def calculate_traffic_rates(
    target,
    interface_index,
    bytes_received,
    bytes_sent,
):
    """Calculate upload and download rates in Mbps."""

    now = time.monotonic()

    counter_key = (target, interface_index)

    previous = _previous_counters.get(counter_key)

    _previous_counters[counter_key] = {
        "bytes_received": bytes_received,
        "bytes_sent": bytes_sent,
        "time": now,
    }

    if previous is None:
        return {
            "download_mbps": None,
            "upload_mbps": None,
        }

    elapsed = now - previous["time"]

    if elapsed <= 0:
        return {
            "download_mbps": None,
            "upload_mbps": None,
        }

    received_delta = (
        bytes_received - previous["bytes_received"]
    )

    sent_delta = bytes_sent - previous["bytes_sent"]

    # Counter32 wraps at 2^32.
    if received_delta < 0:
        received_delta += 2 ** 32

    if sent_delta < 0:
        sent_delta += 2 ** 32

    download_mbps = (
        received_delta * 8 / elapsed / 1_000_000
    )

    upload_mbps = (
        sent_delta * 8 / elapsed / 1_000_000
    )

    return {
        "download_mbps": round(download_mbps, 3),
        "upload_mbps": round(upload_mbps, 3),
    }


# --------------------------------------------------
# Single-device SNMP monitoring
# --------------------------------------------------

def collect_snmp_metrics(target=None):
    """
    Collect system and interface metrics from one device.

    If target is omitted, use the existing SNMP_TARGET.
    """

    device_target = target or SNMP_TARGET

    system_data = parse_snmp_lines(
        snmp_walk(SYSTEM_OID, device_target)
    )

    interface_data = parse_snmp_lines(
        snmp_walk(
            INTERFACE_TABLE_OID,
            device_target,
        )
    )

    system_name = clean_snmp_value(
        system_data.get(
            ".1.3.6.1.2.1.1.5.0",
            "STRING: Unknown",
        )
    )

    system_description = clean_snmp_value(
        system_data.get(
            ".1.3.6.1.2.1.1.1.0",
            "STRING: Unknown",
        )
    )

    system_uptime = clean_snmp_value(
        system_data.get(
            ".1.3.6.1.2.1.1.3.0",
            "Unknown",
        )
    )

    interfaces = {}

    # Discover interfaces.
    for oid, value in interface_data.items():
        if not oid.startswith(IF_DESCR + "."):
            continue

        interface_index = int(
            oid.rsplit(".", 1)[1]
        )

        interfaces[interface_index] = {
            "index": interface_index,
            "name": clean_snmp_value(value),
        }

    # Collect interface operational status.
    for oid, value in interface_data.items():
        if oid.startswith(IF_OPER_STATUS + "."):
            interface_index = int(
                oid.rsplit(".", 1)[1]
            )

            if interface_index in interfaces:
                status_value = get_integer(value)

                interfaces[interface_index]["status"] = (
                    "UP"
                    if status_value == 1
                    else "DOWN"
                )

    # Collect received and transmitted counters.
    for oid, value in interface_data.items():
        if oid.startswith(IF_IN_OCTETS + "."):
            interface_index = int(
                oid.rsplit(".", 1)[1]
            )

            if interface_index in interfaces:
                interfaces[interface_index][
                    "bytes_received"
                ] = get_integer(value) or 0

        elif oid.startswith(IF_OUT_OCTETS + "."):
            interface_index = int(
                oid.rsplit(".", 1)[1]
            )

            if interface_index in interfaces:
                interfaces[interface_index][
                    "bytes_sent"
                ] = get_integer(value) or 0

    interface_results = []

    for interface_index, interface in interfaces.items():
        bytes_received = interface.get(
            "bytes_received",
            0,
        )

        bytes_sent = interface.get(
            "bytes_sent",
            0,
        )

        rates = calculate_traffic_rates(
            device_target,
            interface_index,
            bytes_received,
            bytes_sent,
        )

        interface_results.append({
            "index": interface_index,
            "name": interface["name"],
            "status": interface.get(
                "status",
                "UNKNOWN",
            ),
            "bytes_received": bytes_received,
            "bytes_sent": bytes_sent,
            "download_mbps": rates["download_mbps"],
            "upload_mbps": rates["upload_mbps"],
        })

    selected_interface = next(
        (
            interface
            for interface in interface_results
            if interface["index"] == SNMP_INTERFACE_INDEX
        ),
        None,
    )

    return {
        "status": "SUCCESS",
        "protocol": "SNMPv2c",
        "target": device_target,
        "system_name": system_name,
        "system_description": system_description,
        "system_uptime": system_uptime,
        "interface_count": len(interface_results),
        "interfaces": interface_results,
        "selected_interface": selected_interface,
        "timestamp": datetime.now(
            timezone.utc
        ).isoformat(),
    }


# --------------------------------------------------
# Multi-device SNMP monitoring
# --------------------------------------------------

def collect_all_snmp_metrics():
    """
    Collect SNMP metrics from all configured devices.

    One failed device does not prevent collection
    from the other configured devices.
    """

    devices = []
    errors = []

    for target in SNMP_DEVICES:
        try:
            metrics = collect_snmp_metrics(target)
            devices.append(metrics)

        except Exception as error:
            errors.append({
                "target": target,
                "error": str(error),
            })

    if devices and errors:
        overall_status = "PARTIAL"

    elif devices:
        overall_status = "SUCCESS"

    else:
        overall_status = "FAILED"

    return {
        "status": overall_status,
        "protocol": "SNMPv2c",
        "device_count": len(devices),
        "total_interfaces": sum(
            device["interface_count"]
            for device in devices
        ),
        "devices": devices,
        "errors": errors,
        "timestamp": datetime.now(
            timezone.utc
        ).isoformat(),
    }
