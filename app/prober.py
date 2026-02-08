"""
Service protocol detection and HTTP metadata probing.
Probes open ports to identify protocols and fetch web page titles/favicons.
"""

import asyncio
import ssl
from typing import Optional
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup


# Create a permissive SSL context for probing local services
_ssl_ctx = ssl.create_default_context()
_ssl_ctx.check_hostname = False
_ssl_ctx.verify_mode = ssl.CERT_NONE


async def probe_service(host: str, port: int, timeout: float = 2.0) -> dict:
    """
    Probe a port to detect its protocol and fetch metadata.
    Returns dict with: protocol, title, favicon, banner
    """
    result = {
        "protocol": "TCP",
        "title": None,
        "favicon": None,
        "banner": None,
    }

    # Try HTTP(S) first (most common for dev services)
    http_result = await _probe_http(host, port, timeout)
    if http_result:
        result.update(http_result)
        return result

    # Try banner grabbing for other protocols
    banner_result = await _grab_banner(host, port, timeout)
    if banner_result:
        result.update(banner_result)

    return result


async def _probe_http(host: str, port: int, timeout: float) -> Optional[dict]:
    """Try to connect via HTTP and HTTPS, fetch title and favicon."""

    for scheme in ["http", "https"]:
        try:
            verify = False if scheme == "https" else True
            async with httpx.AsyncClient(
                verify=False,
                timeout=httpx.Timeout(timeout),
                follow_redirects=True,
                max_redirects=3,
            ) as client:
                url = f"{scheme}://{host}:{port}/"
                resp = await client.get(url)

                if resp.status_code >= 600:
                    continue

                result = {
                    "protocol": scheme.upper(),
                    "title": None,
                    "favicon": None,
                }

                content_type = resp.headers.get("content-type", "")

                # Parse HTML for title and favicon
                if "text/html" in content_type or "application/xhtml" in content_type:
                    try:
                        soup = BeautifulSoup(resp.text[:10000], "html.parser")

                        # Extract title
                        title_tag = soup.find("title")
                        if title_tag and title_tag.string:
                            result["title"] = title_tag.string.strip()[:100]

                        # Extract favicon URL
                        favicon_url = _extract_favicon(soup, f"{scheme}://{host}:{port}")
                        result["favicon"] = favicon_url

                    except Exception:
                        pass

                elif resp.status_code < 400:
                    # Non-HTML response, still HTTP
                    result["title"] = f"{scheme.upper()} service ({resp.status_code})"

                # If no favicon found from HTML, try default location
                if not result["favicon"]:
                    result["favicon"] = f"{scheme}://{host}:{port}/favicon.ico"

                return result

        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout,
                httpx.RemoteProtocolError, httpx.UnsupportedProtocol,
                ssl.SSLError, OSError, Exception):
            continue

    return None


def _extract_favicon(soup: BeautifulSoup, base_url: str) -> Optional[str]:
    """Extract favicon URL from parsed HTML."""
    # Look for link tags with rel containing "icon"
    for link in soup.find_all("link", rel=True):
        rels = link.get("rel", [])
        if isinstance(rels, str):
            rels = [rels]
        for rel in rels:
            if "icon" in rel.lower():
                href = link.get("href")
                if href:
                    if href.startswith("//"):
                        return "http:" + href
                    elif href.startswith("/"):
                        return base_url + href
                    elif href.startswith("http"):
                        return href
                    else:
                        return base_url + "/" + href
    return None


async def _grab_banner(host: str, port: int, timeout: float) -> Optional[dict]:
    """Try to grab a banner from a TCP service."""
    try:
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(host, port), timeout=timeout
        )

        # Some protocols send a banner immediately (SSH, SMTP, FTP, etc.)
        try:
            data = await asyncio.wait_for(reader.read(512), timeout=1.0)
        except asyncio.TimeoutError:
            data = b""

        writer.close()
        try:
            await asyncio.wait_for(writer.wait_closed(), timeout=0.5)
        except asyncio.TimeoutError:
            pass

        if data:
            banner = data.decode("utf-8", errors="replace").strip()

            # Detect known protocols from banner
            if banner.startswith("SSH-"):
                return {"protocol": "SSH", "banner": banner[:80]}
            elif banner.startswith("220 "):
                if "ftp" in banner.lower():
                    return {"protocol": "FTP", "banner": banner[:80]}
                else:
                    return {"protocol": "SMTP", "banner": banner[:80]}
            elif banner.startswith("+OK"):
                return {"protocol": "POP3", "banner": banner[:80]}
            elif banner.startswith("* OK"):
                return {"protocol": "IMAP", "banner": banner[:80]}
            elif "redis" in banner.lower() or banner.startswith("-"):
                return {"protocol": "Redis", "banner": banner[:80]}
            elif "mysql" in banner.lower() or (len(data) > 4 and data[4] == 0x0a):
                return {"protocol": "MySQL", "banner": None}
            elif "postgresql" in banner.lower() or banner.startswith("E"):
                return {"protocol": "PostgreSQL", "banner": None}
            else:
                return {"protocol": "TCP", "banner": banner[:80]}

    except (asyncio.TimeoutError, ConnectionRefusedError, OSError):
        pass

    return None


async def batch_probe(host: str, ports: list[int], timeout: float = 2.0) -> dict[int, dict]:
    """Probe multiple ports concurrently."""
    sem = asyncio.Semaphore(20)  # Limit concurrent probes

    async def _probe_one(port: int) -> tuple[int, dict]:
        async with sem:
            result = await probe_service(host, port, timeout)
            return port, result

    tasks = [_probe_one(p) for p in ports]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    probe_map = {}
    for item in results:
        if isinstance(item, tuple):
            port, data = item
            probe_map[port] = data
        # Skip exceptions silently
    return probe_map
