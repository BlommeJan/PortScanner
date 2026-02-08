"""
Port scanning logic for Full Host Mode.
Reads /proc/net/tcp to discover open listening ports,
then verifies them with async socket connections.
"""

import asyncio
import re
from typing import Set

# Common developer ports to always check even if /proc/net/tcp is unavailable
COMMON_PORTS = [
    21, 22, 25, 53, 80, 443, 2375, 2376,
    3000, 3001, 3306, 4200, 4433,
    5000, 5001, 5173, 5432, 5500, 5555,
    6379, 6380,
    8000, 8001, 8080, 8081, 8443, 8888,
    9000, 9090, 9200, 9300,
    27017, 27018,
]

# Well-known service names by port
PORT_SERVICE_NAMES = {
    21: "FTP",
    22: "SSH",
    25: "SMTP",
    53: "DNS",
    80: "HTTP Server",
    443: "HTTPS Server",
    2375: "Docker API",
    2376: "Docker API (TLS)",
    3000: "Dev Server (3000)",
    3001: "Dev Server (3001)",
    3306: "MySQL",
    4200: "Angular CLI",
    4433: "Dev Server (4433)",
    5000: "Dev Server (5000)",
    5001: "Dev Server (5001)",
    5173: "Vite",
    5432: "PostgreSQL",
    5500: "Live Server",
    5555: "Dev Server (5555)",
    6379: "Redis",
    6380: "Redis (alt)",
    8000: "Dev Server (8000)",
    8001: "Dev Server (8001)",
    8080: "HTTP Proxy",
    8081: "Dev Server (8081)",
    8443: "HTTPS Alt",
    8888: "Jupyter Notebook",
    9000: "Dev Server (9000)",
    9090: "Prometheus",
    9200: "Elasticsearch",
    9300: "Elasticsearch (transport)",
    27017: "MongoDB",
    27018: "MongoDB (alt)",
}


def parse_proc_net_tcp() -> Set[int]:
    """Parse /proc/net/tcp and /proc/net/tcp6 to find listening ports on host."""
    ports: Set[int] = set()
    for path in ["/proc/net/tcp", "/proc/net/tcp6"]:
        try:
            with open(path, "r") as f:
                for line in f.readlines()[1:]:  # skip header
                    parts = line.strip().split()
                    if len(parts) >= 4:
                        state = parts[3]
                        if state == "0A":  # TCP LISTEN
                            local_addr = parts[1]
                            hex_port = local_addr.split(":")[1]
                            port = int(hex_port, 16)
                            if port > 0:
                                ports.add(port)
        except (FileNotFoundError, PermissionError, IOError):
            pass
    return ports


async def check_port_open(host: str, port: int, timeout: float = 1.0) -> bool:
    """Check if a single TCP port is open."""
    try:
        _, writer = await asyncio.wait_for(
            asyncio.open_connection(host, port), timeout=timeout
        )
        writer.close()
        await writer.wait_closed()
        return True
    except (asyncio.TimeoutError, ConnectionRefusedError, OSError):
        return False


async def scan_ports(host: str = "127.0.0.1", use_proc: bool = True) -> list[int]:
    """
    Scan for open ports. In full host mode, reads /proc/net/tcp first
    for instant results, then verifies. Falls back to common port scanning.
    """
    candidate_ports: Set[int] = set()

    # If we can read /proc/net/tcp, get all listening ports instantly
    if use_proc:
        proc_ports = parse_proc_net_tcp()
        candidate_ports.update(proc_ports)

    # Always include common developer ports for probing
    candidate_ports.update(COMMON_PORTS)

    # Filter out our own port (8000) to avoid self-scanning
    candidate_ports.discard(8000)

    # Verify ports concurrently with a semaphore to limit concurrency
    sem = asyncio.Semaphore(100)
    open_ports: list[int] = []

    async def _check(port: int):
        async with sem:
            if await check_port_open(host, port, timeout=0.5):
                open_ports.append(port)

    await asyncio.gather(*[_check(p) for p in candidate_ports])
    return sorted(open_ports)


def guess_service_name(port: int) -> str:
    """Best-effort guess of service name from port number."""
    return PORT_SERVICE_NAMES.get(port, f"Port {port}")


def detect_source_from_process(port: int) -> str | None:
    """
    Try to detect the source of a service by reading /proc to find the
    process owning the port. Returns 'node', 'python', 'docker', or None.
    """
    try:
        # Find the inode for this port in /proc/net/tcp
        inode = None
        for path in ["/proc/net/tcp", "/proc/net/tcp6"]:
            try:
                with open(path, "r") as f:
                    for line in f.readlines()[1:]:
                        parts = line.strip().split()
                        if len(parts) >= 10:
                            local_addr = parts[1]
                            hex_port = local_addr.split(":")[1]
                            p = int(hex_port, 16)
                            if p == port and parts[3] == "0A":
                                inode = parts[9]
                                break
                if inode:
                    break
            except (FileNotFoundError, PermissionError):
                continue

        if not inode:
            return None

        # Search /proc/*/fd/ for the matching inode
        import os
        import glob

        for fd_dir in glob.glob("/proc/[0-9]*/fd"):
            pid = fd_dir.split("/")[2]
            try:
                for fd in os.listdir(fd_dir):
                    try:
                        link = os.readlink(os.path.join(fd_dir, fd))
                        if f"socket:[{inode}]" in link:
                            # Found the process, read cmdline
                            with open(f"/proc/{pid}/cmdline", "r") as cf:
                                cmdline = cf.read().replace("\x00", " ").lower()
                            if "node" in cmdline or "npm" in cmdline or "yarn" in cmdline or "bun" in cmdline:
                                return "node"
                            elif "python" in cmdline or "pip" in cmdline or "uvicorn" in cmdline or "gunicorn" in cmdline:
                                return "python"
                            elif "docker" in cmdline:
                                return "docker"
                            elif "java" in cmdline:
                                return "java"
                            elif "ruby" in cmdline:
                                return "ruby"
                            elif "go" in cmdline or "golang" in cmdline:
                                return "go"
                            else:
                                return "system"
                    except (OSError, PermissionError):
                        continue
            except (OSError, PermissionError):
                continue

    except Exception:
        pass

    return None
