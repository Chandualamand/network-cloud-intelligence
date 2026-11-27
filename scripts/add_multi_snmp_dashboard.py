
from pathlib import Path

dashboard_path = Path("app/dashboard.html")

if not dashboard_path.exists():
    raise FileNotFoundError(
        "app/dashboard.html was not found. "
        "Run this script from the project root."
    )

html = dashboard_path.read_text(encoding="utf-8")

# --------------------------------------------------
# 1. Add multi-device SNMP HTML section
# --------------------------------------------------

section_marker = "        <!-- Footer -->"

multi_device_section = """
        <!-- Multi-Device SNMP Monitoring -->

        <section class="alert-section">

            <h2>Multi-Device SNMP Monitoring</h2>
            <p>
                Monitoring status and interface traffic
                collected from configured SNMP devices
            </p>

            <div id="multiSnmpStatus" class="alert-note">
                Loading multi-device SNMP data...
            </div>

            <div class="alert-table-wrap">
                <table class="alert-table">

                    <thead>
                        <tr>
                            <th>Device IP</th>
                            <th>System Name</th>
                            <th>Status</th>
                            <th>Interfaces</th>
                        </tr>
                    </thead>

                    <tbody id="multiSnmpDeviceBody">
                        <tr>
                            <td colspan="4" class="alert-empty">
                                Loading devices...
                            </td>
                        </tr>
                    </tbody>

                </table>
            </div>

            <h2 style="margin-top: 22px;">
                Device Interface Details
            </h2>

            <div class="alert-table-wrap">
                <table class="alert-table">

                    <thead>
                        <tr>
                            <th>Device IP</th>
                            <th>Interface</th>
                            <th>Status</th>
                            <th>Received</th>
                            <th>Sent</th>
                            <th>Download</th>
                            <th>Upload</th>
                        </tr>
                    </thead>

                    <tbody id="multiSnmpInterfaceBody">
                        <tr>
                            <td colspan="7" class="alert-empty">
                                Loading interfaces...
                            </td>
                        </tr>
                    </tbody>

                </table>
            </div>

        </section>

"""

if 'id="multiSnmpDeviceBody"' not in html:
    if section_marker not in html:
        raise RuntimeError(
            "Could not find the dashboard footer marker. "
            "No changes were made."
        )

    html = html.replace(
        section_marker,
        multi_device_section + section_marker,
        1,
    )


# --------------------------------------------------
# 2. Add multi-device SNMP JavaScript function
# --------------------------------------------------

function_marker = (
    "        // --------------------------------------------------\n"
    "        // Initial dashboard loading\n"
)

multi_device_function = """
        // --------------------------------------------------
        // Multi-device SNMP monitoring
        // --------------------------------------------------

        async function loadMultiDeviceSNMP() {
            const status =
                document.getElementById("multiSnmpStatus");

            const deviceBody =
                document.getElementById("multiSnmpDeviceBody");

            const interfaceBody =
                document.getElementById("multiSnmpInterfaceBody");

            try {
                const response = await fetch(
                    "/monitoring/snmp/devices"
                );

                if (!response.ok) {
                    throw new Error(
                        "Multi-device SNMP API status: " +
                        response.status
                    );
                }

                const data = await response.json();

                const devices = data.devices || [];

                status.textContent =
                    "SNMP " +
                    (data.protocol || "Unknown") +
                    " · Devices: " +
                    (data.device_count || 0) +
                    " · Interfaces: " +
                    (data.total_interfaces || 0) +
                    " · Collection: " +
                    (data.status || "UNKNOWN") +
                    " · Refreshed: " +
                    new Date().toLocaleTimeString();

                status.classList.toggle(
                    "error",
                    data.status === "FAILED"
                );

                deviceBody.replaceChildren();
                interfaceBody.replaceChildren();

                if (devices.length === 0) {
                    const row = document.createElement("tr");
                    const cell = document.createElement("td");

                    cell.colSpan = 4;
                    cell.className = "alert-empty";
                    cell.textContent =
                        "No SNMP devices were successfully collected.";

                    row.appendChild(cell);
                    deviceBody.appendChild(row);

                    const interfaceRow =
                        document.createElement("tr");

                    const interfaceCell =
                        document.createElement("td");

                    interfaceCell.colSpan = 7;
                    interfaceCell.className = "alert-empty";
                    interfaceCell.textContent =
                        "No interface data available.";

                    interfaceRow.appendChild(interfaceCell);
                    interfaceBody.appendChild(interfaceRow);

                    return;
                }

                let interfaceRowsAdded = 0;

                devices.forEach(device => {
                    // Device summary row

                    const deviceRow =
                        document.createElement("tr");

                    const deviceValues = [
                        device.target || "Unknown",
                        device.system_name || "Unknown",
                        device.status || "UNKNOWN",
                        device.interface_count ?? 0
                    ];

                    deviceValues.forEach((value, index) => {
                        const cell =
                            document.createElement("td");

                        if (index === 2) {
                            const badge =
                                document.createElement("span");

                            const deviceStatus =
                                String(value).toUpperCase();

                            let statusClass = "warning";

                            if (deviceStatus === "SUCCESS") {
                                statusClass = "up";
                            } else if (
                                deviceStatus === "FAILED"
                            ) {
                                statusClass = "down";
                            }

                            badge.className =
                                "severity " + statusClass;

                            badge.textContent = deviceStatus;

                            cell.appendChild(badge);

                        } else {
                            cell.textContent = value;
                        }

                        deviceRow.appendChild(cell);
                    });

                    deviceBody.appendChild(deviceRow);

                    // Interface rows

                    const interfaces =
                        device.interfaces || [];

                    interfaces.forEach(item => {
                        const row =
                            document.createElement("tr");

                        const downloadRate =
                            Number(item.download_mbps);

                        const uploadRate =
                            Number(item.upload_mbps);

                        const values = [
                            device.target || "Unknown",
                            item.name || "Unknown",
                            item.status || "UNKNOWN",
                            formatBytes(item.bytes_received),
                            formatBytes(item.bytes_sent),

                            Number.isFinite(downloadRate)
                                ? downloadRate.toFixed(3) +
                                  " Mbps"
                                : "N/A",

                            Number.isFinite(uploadRate)
                                ? uploadRate.toFixed(3) +
                                  " Mbps"
                                : "N/A"
                        ];

                        values.forEach((value, index) => {
                            const cell =
                                document.createElement("td");

                            if (index === 2) {
                                const badge =
                                    document.createElement("span");

                                const interfaceStatus =
                                    String(value).toUpperCase();

                                let statusClass = "warning";

                                if (
                                    interfaceStatus === "UP"
                                ) {
                                    statusClass = "up";
                                } else if (
                                    interfaceStatus === "DOWN"
                                ) {
                                    statusClass = "down";
                                }

                                badge.className =
                                    "severity " + statusClass;

                                badge.textContent =
                                    interfaceStatus;

                                cell.appendChild(badge);

                            } else {
                                cell.textContent = value;
                            }

                            row.appendChild(cell);
                        });

                        interfaceBody.appendChild(row);
                        interfaceRowsAdded++;
                    });
                });

                if (interfaceRowsAdded === 0) {
                    const row = document.createElement("tr");
                    const cell = document.createElement("td");

                    cell.colSpan = 7;
                    cell.className = "alert-empty";
                    cell.textContent =
                        "No interfaces returned by the devices.";

                    row.appendChild(cell);
                    interfaceBody.appendChild(row);
                }

                if (data.errors && data.errors.length > 0) {
                    status.textContent +=
                        " · Device errors: " +
                        data.errors.length;
                }

            } catch (error) {
                status.textContent =
                    "Multi-device SNMP unavailable: " +
                    error.message;

                status.classList.add("error");

                deviceBody.replaceChildren();
                interfaceBody.replaceChildren();

                const deviceRow =
                    document.createElement("tr");

                const deviceCell =
                    document.createElement("td");

                deviceCell.colSpan = 4;
                deviceCell.className =
                    "alert-empty error";

                deviceCell.textContent =
                    "Unable to load SNMP devices.";

                deviceRow.appendChild(deviceCell);
                deviceBody.appendChild(deviceRow);

                const interfaceRow =
                    document.createElement("tr");

                const interfaceCell =
                    document.createElement("td");

                interfaceCell.colSpan = 7;
                interfaceCell.className =
                    "alert-empty error";

                interfaceCell.textContent =
                    "Unable to load interface data.";

                interfaceRow.appendChild(interfaceCell);
                interfaceBody.appendChild(interfaceRow);

                console.error(
                    "Multi-device SNMP error:",
                    error
                );
            }
        }

"""

if "async function loadMultiDeviceSNMP()" not in html:
    if function_marker not in html:
        raise RuntimeError(
            "Could not find the JavaScript loading marker. "
            "No changes were made."
        )

    html = html.replace(
        function_marker,
        multi_device_function + function_marker,
        1,
    )


# --------------------------------------------------
# 3. Add initial function call
# --------------------------------------------------

initial_call = "        loadMultiDeviceSNMP();"

if initial_call not in html:
    initial_marker = "        loadSNMP();"

    if initial_marker not in html:
        raise RuntimeError(
            "Could not find the initial SNMP call. "
            "No changes were made."
        )

    html = html.replace(
        initial_marker,
        initial_marker + "\n" + initial_call,
        1,
    )


# --------------------------------------------------
# 4. Add automatic refresh
# --------------------------------------------------

refresh_call = (
    "        setInterval(loadMultiDeviceSNMP, 10000);"
)

if refresh_call not in html:
    refresh_marker = "        setInterval(loadSNMP, 10000);"

    if refresh_marker not in html:
        raise RuntimeError(
            "Could not find the SNMP refresh timer. "
            "No changes were made."
        )

    html = html.replace(
        refresh_marker,
        refresh_marker + "\n" + refresh_call,
        1,
    )


# --------------------------------------------------
# 5. Save updated dashboard
# --------------------------------------------------

dashboard_path.write_text(
    html,
    encoding="utf-8",
)

print("Multi-device SNMP dashboard update completed.")
print("Updated file: app/dashboard.html")
print("Existing dashboard sections were preserved.")
