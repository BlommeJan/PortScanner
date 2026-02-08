"""
Port Scanner Dashboard — Main FastAPI Application

Auto-detects host environment and provides either:
  - Full Host Mode (Linux with host networking): full port scan + Docker
  - Docker-Only Mode (Windows/macOS): Docker container inspection only
"""

import asyncio
import os
import socket
import time
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.scanner import scan_ports, guess_service_name, detect_source_from_process
from app.docker_client import DockerInspector
from app.prober import batch_probe

# ─── App Setup ────────────────────────────────────────────────────────────────

app = FastAPI(title="Port Scanner Dashboard", version="1.0.0")
docker_inspector = DockerInspector()

STATIC_DIR = Path(__file__).parent / "static"

# ─── Mode Detection ──────────────────────────────────────────────────────────

def detect_mode() -> dict:
    """
    Detect the runtime mode based on environment.
    Returns dict with mode name, capabilities, and probe host.
    """
    env_mode = os.environ.get("SCAN_MODE", "auto")

    has_docker = docker_inspector.available
    has_proc_net = os.path.exists("/proc/net/tcp")

    # Check for Docker Desktop (host.docker.internal resolves on Win/Mac)
    is_docker_desktop = False
    try:
        socket.getaddrinfo("host.docker.internal", None)
        is_docker_desktop = True
    except (socket.gaierror, OSError):
        pass

    if env_mode == "full" or (env_mode == "auto" and has_proc_net and not is_docker_desktop):
        return {
            "mode": "full",
            "label": "Full Host Mode",
            "description": "Scanning all host ports and Docker containers.",
            "probe_host": "127.0.0.1",
            "can_scan_ports": True,
            "has_docker": has_docker,
        }
    else:
        probe_host = "host.docker.internal" if is_docker_desktop else "127.0.0.1"
        return {
            "mode": "docker-only",
            "label": "Docker-Only Mode",
            "description": (
                "Only Docker containers are visible. "
                "Full host scanning is available on Linux with network_mode: host."
            ),
            "probe_host": probe_host,
            "can_scan_ports": False,
            "has_docker": has_docker,
        }


# Cache the mode at startup (won't change during container lifetime)
RUNTIME_MODE = detect_mode()

# ─── Scan Cache ──────────────────────────────────────────────────────────────

_scan_cache: dict = {
    "data": None,
    "timestamp": 0.0,
    "ttl": 8,  # seconds
}
_scan_lock = asyncio.Lock()


# ─── API Routes ──────────────────────────────────────────────────────────────

@app.get("/")
async def root():
    """Serve the dashboard UI."""
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/mode")
async def get_mode():
    """Return the current runtime mode and capabilities."""
    return JSONResponse(RUNTIME_MODE)


@app.get("/api/scan")
async def get_scan(force: bool = False):
    """
    Return scan results. Uses cache unless force=True or cache is stale.
    """
    now = time.time()

    if (
        not force
        and _scan_cache["data"] is not None
        and (now - _scan_cache["timestamp"]) < _scan_cache["ttl"]
    ):
        return JSONResponse({
            "mode": RUNTIME_MODE,
            "services": _scan_cache["data"],
            "cached": True,
            "scan_time": _scan_cache["timestamp"],
        })

    # Perform a new scan (with lock to prevent concurrent scans)
    async with _scan_lock:
        # Double-check cache after acquiring lock
        now2 = time.time()
        if (
            not force
            and _scan_cache["data"] is not None
            and (now2 - _scan_cache["timestamp"]) < _scan_cache["ttl"]
        ):
            return JSONResponse({
                "mode": RUNTIME_MODE,
                "services": _scan_cache["data"],
                "cached": True,
                "scan_time": _scan_cache["timestamp"],
            })

        services = await perform_scan()
        _scan_cache["data"] = services
        _scan_cache["timestamp"] = time.time()

    return JSONResponse({
        "mode": RUNTIME_MODE,
        "services": services,
        "cached": False,
        "scan_time": _scan_cache["timestamp"],
    })


@app.get("/api/containers")
async def get_containers():
    """Return raw Docker container list."""
    containers = docker_inspector.list_containers()
    return JSONResponse({"containers": containers})


# ─── Scan Logic ──────────────────────────────────────────────────────────────

async def perform_scan() -> list[dict]:
    """
    Perform a full scan based on the current mode.
    Returns a list of service dicts ready for the frontend.
    """
    mode = RUNTIME_MODE
    services: list[dict] = []
    probe_host = mode["probe_host"]

    # Get Docker container port mapping
    docker_port_map = docker_inspector.get_port_container_map()
    docker_containers = docker_inspector.list_containers()

    if mode["can_scan_ports"]:
        # ── Full Host Mode ────────────────────────────────────────────
        open_ports = await scan_ports(host="127.0.0.1", use_proc=True)

        # Probe all open ports for protocol detection
        probe_results = await batch_probe(probe_host, open_ports, timeout=2.0)

        for port in open_ports:
            probe = probe_results.get(port, {})
            docker_info = docker_port_map.get(port)

            # Determine source
            if docker_info:
                source = "docker"
                service_name = docker_info["container_name"]
                image = docker_info["image"]
            else:
                # Try process-level detection
                proc_source = detect_source_from_process(port)
                source = proc_source if proc_source else "system"
                service_name = guess_service_name(port)
                image = None

            services.append({
                "port": port,
                "service": service_name,
                "protocol": probe.get("protocol", "TCP"),
                "source": source,
                "status": "active",
                "title": probe.get("title"),
                "favicon": probe.get("favicon"),
                "banner": probe.get("banner"),
                "image": image,
                "url": _build_url(probe.get("protocol", "TCP"), port),
            })
    else:
        # ── Docker-Only Mode ──────────────────────────────────────────
        # Only list Docker containers with port mappings
        seen_ports = set()

        for container in docker_containers:
            for port_info in container["ports"]:
                host_port = port_info.get("host_port")
                if host_port and host_port not in seen_ports:
                    seen_ports.add(host_port)

        # Probe Docker-mapped ports
        ports_to_probe = sorted(seen_ports)
        probe_results = await batch_probe(probe_host, ports_to_probe, timeout=2.5)

        for container in docker_containers:
            for port_info in container["ports"]:
                host_port = port_info.get("host_port")
                if not host_port:
                    continue

                probe = probe_results.get(host_port, {})

                services.append({
                    "port": host_port,
                    "service": container["name"],
                    "protocol": probe.get("protocol", "TCP"),
                    "source": "docker",
                    "status": container["status"],
                    "title": probe.get("title"),
                    "favicon": probe.get("favicon"),
                    "banner": probe.get("banner"),
                    "image": container["image"],
                    "url": _build_url(probe.get("protocol", "TCP"), host_port),
                    "container_id": container["id"],
                })

    # Sort by port number
    services.sort(key=lambda s: s["port"])
    return services


def _build_url(protocol: str, port: int) -> str | None:
    """Build a clickable URL if the service is HTTP(S)."""
    if protocol in ("HTTP", "HTTPS"):
        scheme = protocol.lower()
        return f"{scheme}://localhost:{port}"
    return None


# ─── Static Files ────────────────────────────────────────────────────────────

# Mount static files last so API routes take priority
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
