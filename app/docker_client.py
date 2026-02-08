"""
Docker container inspection via the Docker Engine API.
Lists running containers with their names, images, ports, and status.
"""

import docker
from docker.errors import DockerException
from typing import Optional


class DockerInspector:
    """Inspects Docker containers via the Docker socket."""

    def __init__(self):
        self._client: Optional[docker.DockerClient] = None
        self._available = False
        self._connect()

    def _connect(self):
        """Try to connect to the Docker daemon."""
        try:
            self._client = docker.from_env()
            self._client.ping()
            self._available = True
        except (DockerException, Exception):
            self._client = None
            self._available = False

    @property
    def available(self) -> bool:
        return self._available

    def list_containers(self) -> list[dict]:
        """
        List all running Docker containers with relevant info.
        Returns a list of dicts with keys:
            - id, name, image, status, state
            - ports: list of {host_port, container_port, protocol}
        """
        if not self._available or not self._client:
            return []

        try:
            containers = self._client.containers.list(all=False)
        except (DockerException, Exception):
            # Try to reconnect once
            self._connect()
            if not self._available:
                return []
            try:
                containers = self._client.containers.list(all=False)
            except Exception:
                return []

        results = []
        for c in containers:
            ports = self._extract_ports(c)
            results.append({
                "id": c.short_id,
                "name": c.name,
                "image": self._get_image_name(c),
                "status": c.status,
                "state": c.attrs.get("State", {}).get("Status", "unknown"),
                "ports": ports,
                "created": c.attrs.get("Created", ""),
            })
        return results

    def _extract_ports(self, container) -> list[dict]:
        """Extract port mappings from a container, deduplicating IPv4/IPv6."""
        ports = []
        seen_host_ports: set[int] = set()
        port_bindings = container.attrs.get("NetworkSettings", {}).get("Ports", {})

        if not port_bindings:
            return ports

        for container_port_proto, bindings in port_bindings.items():
            parts = container_port_proto.split("/")
            container_port = int(parts[0])
            proto = parts[1] if len(parts) > 1 else "tcp"

            if bindings:
                for binding in bindings:
                    host_port = int(binding.get("HostPort", 0))
                    if host_port > 0 and host_port not in seen_host_ports:
                        seen_host_ports.add(host_port)
                        ports.append({
                            "host_port": host_port,
                            "container_port": container_port,
                            "protocol": proto,
                        })
            else:
                # Exposed but not bound to host
                ports.append({
                    "host_port": None,
                    "container_port": container_port,
                    "protocol": proto,
                })

        return ports

    def _get_image_name(self, container) -> str:
        """Get the image name, handling cases where tags may be missing."""
        try:
            tags = container.image.tags
            if tags:
                return tags[0]
        except Exception:
            pass
        return container.attrs.get("Config", {}).get("Image", "unknown")

    def get_port_container_map(self) -> dict[int, dict]:
        """
        Returns a mapping of host_port -> container info for quick lookup.
        """
        containers = self.list_containers()
        port_map = {}
        for c in containers:
            for p in c["ports"]:
                if p["host_port"] is not None:
                    port_map[p["host_port"]] = {
                        "container_name": c["name"],
                        "container_id": c["id"],
                        "image": c["image"],
                        "container_port": p["container_port"],
                        "status": c["status"],
                    }
        return port_map
