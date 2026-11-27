# Network & Cloud Intelligence

## Intelligent Network and Cloud Infrastructure Monitoring and Automation System

![Network Cloud Intelligence Dashboard](docs/screenshots/dashboard.png)

**Enterprise Network Topology**

![Packet Tracer Enterprise Network Topology](docs/screenshots/topology.png)

---

## Project Overview

Network & Cloud Intelligence is a practical network engineering and infrastructure monitoring project developed to demonstrate enterprise networking, system monitoring, network traffic analysis, SNMP-based device monitoring, and infrastructure automation concepts.

The project combines two practical components:

1. An enterprise network lab designed and tested using Cisco Packet Tracer.
2. A Python-based infrastructure monitoring application with a FastAPI backend and web dashboard.

The objective is to develop a portfolio project demonstrating skills relevant to Network Engineer, NOC Engineer, Network Operations, and Infrastructure Support roles.

### Key Features

- Enterprise network design using Cisco routers and switches
- IPv4 addressing and subnetting
- Dynamic routing using OSPF
- Network connectivity and link recovery testing
- CPU, memory, and disk monitoring
- Network interface and traffic monitoring
- TCP connectivity checks
- SNMP system and interface monitoring
- Multi-device SNMP collection support
- Threshold-based alert processing
- Historical monitoring data stored in SQLite
- Web-based infrastructure monitoring dashboard
- REST API developed using FastAPI

---

## 1. Project Architecture

The project currently contains two independent practical components.

```mermaid
flowchart TD
    subgraph LAB["Enterprise Network Lab"]
        A["Cisco Packet Tracer"]
        B["Cisco Routers and Switches"]
        C["PCs and Server"]
        D["OSPF Area 0"]

        A --> B
        B --> C
        B --> D
    end

    subgraph MON["Infrastructure Monitoring Application"]
        E["Local Linux System"]
        F["SNMP Agents"]
        G["Python Monitoring Backend"]
        H["FastAPI REST API"]
        I["SQLite Database"]
        J["Web Monitoring Dashboard"]

        E --> G
        F --> G
        G --> H
        G --> I
        H --> J
    end
```

**Current implementation:** The Packet Tracer network and FastAPI monitoring application operate independently. The monitoring application currently collects data from the local WSL Linux system through SNMP. It supports configuring additional reachable SNMP agents.

Direct live monitoring of the Packet Tracer routers and switches has not yet been integrated.

---

## 2. Enterprise Network Lab

### Network Topology

The Packet Tracer network includes:

- 2 Cisco 1941 routers
- 2 Cisco 2960 switches
- 4 client PCs
- 1 server

The network contains two LANs connected through an inter-router link.

### IP Addressing Plan

| Device | Interface | IP Address | Network |
|---|---|---|---|
| R1 | G0/0 | 192.168.10.1/24 | LAN 1 |
| R1 | G0/1 | 10.0.0.1/30 | Router Link |
| R2 | G0/0 | 10.0.0.2/30 | Router Link |
| R2 | G0/1 | 192.168.20.1/24 | LAN 2 |
| PC1 | NIC | 192.168.10.10/24 | LAN 1 |
| PC2 | NIC | 192.168.10.11/24 | LAN 1 |
| PC3 | NIC | 192.168.20.10/24 | LAN 2 |
| PC4 | NIC | 192.168.20.11/24 | LAN 2 |
| Server1 | NIC | 192.168.20.100/24 | LAN 2 |

### Default Gateways

- PC1 and PC2: `192.168.10.1`
- PC3, PC4, and Server1: `192.168.20.1`

---

## 3. Dynamic Routing Configuration

OSPF (Open Shortest Path First) was configured to dynamically exchange routing information between R1 and R2.

### R1 OSPF Configuration

```text
router ospf 1
network 192.168.10.0 0.0.0.255 area 0
network 10.0.0.0 0.0.0.3 area 0
```

### R2 OSPF Configuration

```text
router ospf 1
network 192.168.20.0 0.0.0.255 area 0
network 10.0.0.0 0.0.0.3 area 0
```

R1's router-to-router interface was configured with OSPF priority 0 to allow R2 to become the designated router on the shared link.

The OSPF adjacency reached the FULL state.

---

## 4. Network Verification

The following Cisco IOS commands were used to verify the network configuration.

### Interface Status

```text
show ip interface brief
```

Purpose: Verify interface IP addresses and operational status.

### OSPF Neighbor Verification

```text
show ip ospf neighbor
```

Purpose: Verify the OSPF neighbor relationship and adjacency state.

### Routing Table

```text
show ip route
```

Purpose: Verify dynamically learned OSPF routes.

### Connectivity Test

From PC1:

```text
ping 192.168.20.100
```

The network lab was tested for end-to-end connectivity. Successful replies confirmed communication between the two LANs.

---

## 5. Link Failure and Recovery Test

A controlled link failure and recovery test was performed on the R1-to-R2 connection.

### Test Procedure

1. A continuous ping was initiated from PC1 to Server1.
2. The router-to-router interface on R1 was shut down.
3. The interface was restored using the `no shutdown` command.
4. Connectivity was tested again.

After restoring the interface, connectivity was successfully verified.

**Limitation:** The topology has a single inter-router path. This test demonstrates link failure and recovery, not automatic failover through a redundant path.

---

## 6. Infrastructure Monitoring Application

The project includes a Python-based infrastructure monitoring application developed using FastAPI.

### Technology Stack

| Technology | Purpose |
|---|---|
| Python | Monitoring logic and backend |
| FastAPI | REST API |
| Uvicorn | Application server |
| psutil | System resource and network metrics |
| Net-SNMP | SNMP data collection |
| SQLite | Historical data and alert storage |
| HTML, CSS, JavaScript | Monitoring dashboard |

### System Monitoring

The application monitors:

- CPU utilization
- Memory utilization
- Disk utilization
- Operating system and hostname
- Network interface information
- Network traffic counters
- Sampled upload and download rates

### Network Monitoring

The application performs TCP connectivity checks against configured external endpoints and displays connectivity and latency information.

### Historical Monitoring

Monitoring data is stored in SQLite and displayed through historical charts.

The dashboard includes saved history for:

- CPU utilization
- Memory utilization
- Disk utilization
- Network traffic

### Alert Processing

The application includes threshold-based alert processing for system resources and SNMP interfaces.

Configured system thresholds:

| Metric | Warning | Critical |
|---|---:|---:|
| CPU | 80% | 90% |
| Memory | 80% | 90% |
| Disk | 85% | 95% |

SNMP alert processing supports interface status changes and high traffic conditions.

Alert history is stored in SQLite and displayed on the dashboard.

---

## 7. SNMP Device Monitoring

The application uses SNMPv2c to collect system and interface information from configured SNMP agents.

### SNMP Monitoring Features

- System hostname and description
- Interface discovery
- Interface operational status
- Received and transmitted byte counters
- Sampled interface traffic rates
- Multi-device SNMP collection
- Device-level collection status
- SNMP interface alert processing

### Multi-Device Support

The collector supports multiple SNMP targets configured through the environment settings.

Example configuration:

```env
SNMP_TARGET=127.0.0.1
SNMP_COMMUNITY=nci-lab
SNMP_VERSION=2c
SNMP_TIMEOUT=2
SNMP_RETRIES=1
SNMP_INTERFACE_INDEX=2
SNMP_DEVICES=127.0.0.1
```

The current lab configuration monitors the local WSL Linux SNMP agent at `127.0.0.1`.

Additional devices can be configured by providing their reachable IP addresses in `SNMP_DEVICES`, separated by commas, provided that the devices have SNMP enabled and are accessible from the monitoring application.

**Security note:** SNMPv2c uses a community string that is not encrypted. The current configuration is intended for a local lab environment, not production deployment. Production environments should use secure SNMP configurations such as SNMPv3 where supported.

---

## 8. Monitoring API

The FastAPI application exposes REST endpoints for system, network, traffic, alert, history, and SNMP monitoring.

| Endpoint | Function |
|---|---|
| `/health` | Application health check |
| `/monitoring/server` | CPU, memory, disk, OS, and hostname |
| `/monitoring/overview` | Combined monitoring information |
| `/monitoring/network` | TCP connectivity and latency checks |
| `/monitoring/interfaces` | Network interface information |
| `/monitoring/traffic` | Network traffic information |
| `/monitoring/alerts` | Current resource alerts |
| `/monitoring/alerts/history` | Saved alert history |
| `/monitoring/history` | Historical monitoring data |
| `/monitoring/snmp` | Single-agent SNMP monitoring |
| `/monitoring/snmp/devices` | Multi-device SNMP monitoring |
| `/dashboard` | Web-based monitoring dashboard |

The listed endpoints were verified to return HTTP 200 during project testing.

### Run the Application

From the WSL Ubuntu terminal:

```bash
cd ~/network-cloud-intelligence
source .venv/bin/activate
uvicorn app.main:app --reload
```

Open the dashboard:

[http://localhost:8000/dashboard](http://localhost:8000/dashboard)

Open the interactive API documentation:

[http://localhost:8000/docs](http://localhost:8000/docs)

---

## 9. Dashboard

The web dashboard provides a visual overview of system resources, network connectivity, interface statistics, traffic, historical metrics, and alerts.

### Dashboard Screenshot

![Network Cloud Intelligence Dashboard](docs/screenshots/dashboard.png)

The dashboard includes:

- CPU, memory, and disk utilization cards
- Network interface status
- Total transmitted and received data
- Upload and download rates
- Historical resource charts
- Network traffic history
- Alert history
- Single-agent SNMP interface monitoring
- Multi-device SNMP monitoring

---

## 10. Packet Tracer Lab Download

Download the Cisco Packet Tracer enterprise network lab:

[Download Network Cloud Intelligence Packet Tracer Lab](docs/network-cloud-intelligence.pkt)

The lab includes:

- Two Cisco 1941 routers
- Two Cisco 2960 switches
- Four PCs and one server
- Two LANs connected through a router link
- OSPF routing in Area 0
- Network connectivity verification

---

## 11. Project Structure

```text
network-cloud-intelligence/
│
├── app/
│   ├── __init__.py
│   ├── main.py
│   ├── database.py
│   ├── snmp_monitor.py
│   ├── snmp_alerts.py
│   └── dashboard.html
│
├── data/
│   └── monitoring.db
│
├── docs/
│   ├── screenshots/
│   │   ├── dashboard.png
│   │   └── topology.png
│   └── network-cloud-intelligence.pkt
│
├── scripts/
│   └── add_multi_snmp_dashboard.py
│
├── .env
├── .gitignore
└── Readme.md
```

Local environment configuration and monitoring database files are excluded from version control.

---

## 12. Project Learning Outcomes

This project demonstrates practical implementation of:

- IPv4 addressing and subnetting
- Cisco router and switch configuration
- OSPF dynamic routing
- Routing table verification
- Network troubleshooting
- Link failure and recovery testing
- System resource monitoring
- Network interface and traffic monitoring
- SNMP-based device monitoring
- Python scripting
- REST API development
- SQLite data storage
- Threshold-based alert processing
- Web dashboard development

---

## 13. Current Limitations

The following limitations are acknowledged in the current implementation:

- Packet Tracer devices are not directly integrated with the live SNMP monitoring application.
- The current SNMP configuration monitors the local WSL Linux agent.
- Additional SNMP devices must be reachable and have an SNMP agent enabled.
- SNMPv2c is used for the lab configuration.
- SNMP alert state is maintained in memory and resets when the application restarts.
- The Packet Tracer topology does not include a redundant inter-router path for automatic failover.

---

## 14. Future Enhancements

Potential future improvements include:

- Integration with reachable physical or virtual network devices
- Secure SNMPv3 support
- Persistent SNMP alert state
- Improved device availability monitoring
- Cloud infrastructure monitoring
- Authentication and role-based access control
- Containerized deployment
- Advanced network automation

---

## Project Status

The enterprise network lab has been configured and tested.

The FastAPI monitoring application and dashboard are operational. System monitoring, historical data collection, alert processing, and SNMP monitoring are implemented.

The multi-device SNMP collector and dashboard have been integrated and verified with the currently configured local SNMP agent.

This project is developed as a practical network engineering and infrastructure monitoring portfolio.

---

## Author

**Chandra Sekhar Alamanda**

B.Tech in Electronics and Communication Engineering

GitHub: [Chandualamand](https://github.com/Chandualamand)

Project Repository: [Network & Cloud Intelligence](https://github.com/Chandualamand/network-cloud-intelligence)
