
# Network & Cloud Intelligence

## Intelligent Network and Cloud Infrastructure Monitoring and Automation System

![Network Cloud Intelligence Dashboard](docs/screenshots/dashboard.png)

### Enterprise Network Topology

![Packet Tracer Enterprise Network Topology](docs/screenshots/topology.png)

---

## Project Overview

This project demonstrates network engineering, infrastructure monitoring, and automation concepts through a practical lab environment.

The project combines:

- Enterprise network design and configuration
- Cisco router and switch configuration
- Dynamic routing using OSPF
- Network connectivity verification
- Network failure and recovery testing
- Python-based infrastructure monitoring
- REST API development using FastAPI
- Web-based monitoring dashboard

The objective is to build a practical portfolio project demonstrating skills relevant to Network Engineer, NOC Engineer, Network Operations, and Infrastructure Support roles.

---

## 1. Project Architecture

The project currently contains two independent practical components:

1. An enterprise network lab created and tested in Cisco Packet Tracer.
2. A Python-based monitoring application that monitors the local system and network connectivity.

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
        E["Local System and Network"]
        F["Python Monitoring Backend"]
        G["FastAPI REST API"]
        H["Web Monitoring Dashboard"]
        E --> F
        F --> G
        G --> H
    end
```

**Current implementation:** The Packet Tracer network and FastAPI monitoring application are separate. Direct monitoring of Packet Tracer devices through the FastAPI application is planned as a future enhancement.

---

## 2. Enterprise Network Lab

### Network Topology

The Packet Tracer network consists of:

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

## 3. Routing Configuration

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

The following commands were used to verify the network.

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

Result:

- 4 packets transmitted
- 4 packets received
- 0% packet loss

This confirmed connectivity between LAN 1 and Server1 on LAN 2.

---

## 5. Link Failure and Recovery Test

A controlled link failure and recovery test was performed on the R1-to-R2 connection.

### Test Procedure

1. A continuous ping was initiated from PC1 to Server1.
2. The router-to-router interface on R1 was shut down.
3. The interface was restored using the `no shutdown` command.
4. Connectivity was tested again.

### Recovery Result

After restoring the interface, PC1 successfully reached Server1.

The final connectivity test recorded:

- 4 successful replies
- 0% packet loss

This demonstrated successful restoration of network connectivity after the link was brought back up.

**Note:** This topology has a single inter-router path. The test demonstrates link failure and recovery, not automatic failover through a redundant path.

---

## 6. Infrastructure Monitoring API

The project also includes a Python-based monitoring application developed using FastAPI.

### Technologies

- Python
- FastAPI
- Uvicorn
- psutil
- HTML
- REST API

### Monitoring Features

| Endpoint | Function |
|---|---|
| `/health` | Application health check |
| `/monitoring/server` | CPU, memory, disk, OS, and hostname |
| `/monitoring/alerts` | Resource threshold alerts |
| `/monitoring/network` | TCP reachability and latency checks |
| `/monitoring/interfaces` | Network interface information |
| `/monitoring/traffic` | Network traffic rate calculation |
| `/monitoring/overview` | Combined monitoring information |
| `/dashboard` | Web-based monitoring dashboard |

### Run the Application

```bash
cd ~/network-cloud-intelligence
source .venv/bin/activate
uvicorn app.main:app --reload
```

Open the dashboard:

[http://localhost:8000/dashboard](http://localhost:8000/dashboard)

Open the API documentation:

[http://localhost:8000/docs](http://localhost:8000/docs)

---

## 7. Dashboard Screenshot

The monitoring dashboard provides a visual overview of system resources, network connectivity, interface statistics, traffic, and alerts.

![Network Cloud Intelligence Dashboard](docs/screenshots/dashboard.png)

---

## 8. Packet Tracer Lab Download

Download the Cisco Packet Tracer enterprise network lab file:

[Download Network Cloud Intelligence Packet Tracer Lab](docs/network-cloud-intelligence.pkt)

The lab includes:

- Two Cisco 1941 routers
- Two Cisco 2960 switches
- Four PCs and one server
- Two LANs connected through a point-to-point router link
- OSPF routing in Area 0
- End-to-end connectivity verification

---

## 9. Project Structure

```text
network-cloud-intelligence/
│
├── app/
│   ├── __init__.py
│   ├── main.py
│   └── dashboard.html
│
├── docs/
│   ├── screenshots/
│   │   ├── dashboard.png
│   │   └── topology.png
│   └── network-cloud-intelligence.pkt
│
├── .gitignore
├── Readme.md
└── ...
```

---

## 10. Project Learning Outcomes

Through this project, the following practical concepts were implemented:

- IPv4 addressing and subnetting
- Router and switch configuration
- OSPF dynamic routing
- Routing table verification
- Network troubleshooting
- Link failure and recovery
- Network performance monitoring
- Python scripting
- REST API development
- Infrastructure monitoring

---

## 11. Future Enhancements

Planned enhancements include:

- Monitoring Cisco devices through SNMP
- Integrating network-device monitoring with the Python API
- Adding historical monitoring data
- Developing more advanced alerting
- Extending the monitoring system toward cloud infrastructure

---

## Project Status

The initial enterprise network lab is configured and tested.

The FastAPI monitoring application and dashboard are operational.

This project is being developed incrementally as a practical network engineering and infrastructure automation portfolio.

---

## Author

**Chandra Sekhar Alamanda**

B.Tech in Electronics and Communication Engineering

GitHub: [Chandualamand](https://github.com/Chandualamand)
