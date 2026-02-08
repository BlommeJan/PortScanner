# Port Scanner — Local Services Dashboard

> A lightweight, local-first developer utility that shows **"what is running on my machine right now"** — fully Dockerized and optimized for daily developer use.

[![Docker](https://img.shields.io/badge/Docker-Ready-blue)](https://www.docker.com/)
[![Python](https://img.shields.io/badge/Python-3.12-blue)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.109-green)](https://fastapi.tiangolo.com/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

## 🎯 Overview

Port Scanner is a fast, honest, developer-focused dashboard that answers one question instantly: **"What is running on my machine right now?"**

It automatically detects your host environment and adapts its behavior:
- **Full Host Mode** (Linux): Scans all open TCP ports + Docker containers
- **Docker-Only Mode** (Windows/macOS): Inspects Docker containers only

Perfect for developers who want a quick overview of their local development environment without complex setup or cloud dependencies.

## ✨ Features

### 🔍 **Smart Detection**
- **Auto-detects runtime mode** based on host OS and Docker configuration
- **Port scanning** (Linux only) via `/proc/net/tcp` for instant results
- **Docker container inspection** via Docker API
- **Protocol detection** (HTTP, HTTPS, SSH, TCP, Redis, MySQL, PostgreSQL, etc.)
- **Service origin detection** (Docker, Node/NPM, Python, Java, Go, Ruby, System)

### 🌐 **Web Metadata**
- **Page title extraction** for HTTP(S) services
- **Favicon detection** and display
- **Banner grabbing** for non-HTTP services
- **Clickable service links** (opens in browser)

### 🎨 **Modern UI**
- **Clean, dark-themed dashboard** optimized for clarity
- **Color-coded rows** by service source (Docker=Blue, Node=Gold, Python=Green, etc.)
- **Sortable columns** (Port, Service, Protocol, Source, Status)
- **Real-time filtering** with instant search
- **Auto-refresh** every 10 seconds
- **Responsive design** for all screen sizes

### ⚡ **Performance**
- **Fast port scanning** using `/proc/net/tcp` (Linux)
- **Concurrent probing** with rate limiting
- **Smart caching** (8-second TTL) to avoid constant rescans
- **Graceful timeouts** for network operations
- **Deduplication** of IPv4/IPv6 bindings

### 🐳 **Docker-First**
- **Single container** deployment
- **Zero configuration** required
- **Health checks** included
- **Works on Linux, Windows, and macOS**

## 📸 Screenshots

### Main Dashboard (Docker-Only Mode)
![Dashboard Main View](docs/dashboard-main.png)

The dashboard shows all detected services with:
- Port numbers
- Service names and page titles
- Protocol badges (HTTP, TCP, etc.)
- Source indicators (Docker, Node, Python, etc.)
- Status indicators

### Filtering
![Filtered View](docs/dashboard-filtered.png)

Real-time filtering helps you quickly find specific services by name, port, or protocol.

## 🚀 Quick Start

### Prerequisites
- **Docker** and **Docker Compose** installed
- **Docker socket** accessible (for container inspection)

### Windows / macOS (Docker-Only Mode)

```bash
# Clone the repository
git clone https://github.com/BlommeJan/PortScanner
cd PortScanner

# Build and run
docker compose up --build

# Open in browser
# http://localhost:8000
```

### Linux (Full Host Mode)

For full port scanning capabilities on Linux:

```bash
# Clone the repository
git clone https://github.com/BlommeJan/PortScanner
cd PortScanner

# Build and run with host networking
docker compose -f docker-compose.yml -f docker-compose.linux.yml up --build

# Open in browser
# http://localhost:8000
```

**Note:** Full Host Mode requires:
- Linux host OS
- `network_mode: host` (configured in `docker-compose.linux.yml`)
- Docker socket mounted (automatic)

## 📖 Usage

### Accessing the Dashboard

Once the container is running, open your browser to:
```
http://localhost:8000
```

### Dashboard Features

1. **View Services**: The table shows all detected services with their details
2. **Filter**: Type in the search box to filter by service name, port, protocol, or source
3. **Sort**: Click column headers to sort by Port, Service, Protocol, Source, or Status
4. **Open Services**: Click on HTTP(S) service rows to open them in a new browser tab
5. **Refresh**: Click the "Refresh" button or wait for auto-refresh (every 10 seconds)

### Runtime Modes

#### Full Host Mode (Linux)
- ✅ Scans all open TCP ports on localhost
- ✅ Detects services inside and outside Docker
- ✅ Protocol detection and web metadata fetching
- ✅ Service origin detection (Docker, Node, Python, System, etc.)
- ✅ Best-effort process detection via `/proc`

#### Docker-Only Mode (Windows/macOS)
- ✅ Inspects Docker containers via Docker socket
- ✅ Lists running containers with port mappings
- ✅ Probes HTTP(S) ports via `host.docker.internal`
- ✅ Fetches page titles and favicons
- ⚠️ No full host port scanning (Docker Desktop limitation)

The UI clearly indicates which mode is active with a banner at the top.

## 🏗️ Architecture

### Project Structure

```
PortScanner/
├── app/
│   ├── __init__.py
│   ├── main.py              # FastAPI app, routes, mode detection
│   ├── scanner.py            # Port scanning logic (/proc/net/tcp)
│   ├── docker_client.py      # Docker container inspection
│   ├── prober.py             # Protocol detection & HTTP metadata
│   └── static/
│       └── index.html        # Dashboard UI
├── docker-compose.yml        # Windows/macOS configuration
├── docker-compose.linux.yml  # Linux override (host networking)
├── Dockerfile
├── requirements.txt
└── README.md
```

### Technology Stack

- **Backend**: Python 3.12 + FastAPI
- **Frontend**: Vanilla JavaScript (no frameworks)
- **Container**: Docker with multi-stage builds
- **Dependencies**:
  - `fastapi` - Web framework
  - `uvicorn` - ASGI server
  - `docker` - Docker SDK
  - `httpx` - Async HTTP client
  - `beautifulsoup4` - HTML parsing

### API Endpoints

- `GET /` - Dashboard UI
- `GET /api/mode` - Get current runtime mode
- `GET /api/scan` - Get scan results (cached, use `?force=true` to bypass)
- `GET /api/containers` - Get raw Docker container list

## 🔧 Configuration

### Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `SCAN_MODE` | `auto` | Force mode: `auto`, `full`, or `docker-only` |

### Docker Compose Files

- **`docker-compose.yml`**: Default configuration for Windows/macOS
  - Port mapping: `8000:8000`
  - Docker socket mount: `/var/run/docker.sock`
  - Network: Bridge mode

- **`docker-compose.linux.yml`**: Linux override
  - `network_mode: host` (enables full port scanning)
  - Same Docker socket mount

## 🛠️ Development

### Building Locally

```bash
# Build the Docker image
docker build -t portscanner .

# Run the container
docker run -p 8000:8000 -v /var/run/docker.sock:/var/run/docker.sock:ro portscanner
```

### Running Tests

```bash
# Test the API endpoints
curl http://localhost:8000/api/mode
curl http://localhost:8000/api/scan
```

### Modifying the UI

Edit `app/static/index.html` and rebuild the container:

```bash
docker compose up --build
```

## 📋 Requirements

- **Docker** 20.10+
- **Docker Compose** 2.0+
- **Python** 3.12+ (for local development only)

## ⚠️ Limitations

### Windows / macOS
- **No full host port scanning** - Docker Desktop networking limitations prevent scanning all host ports
- **Docker containers only** - Only services running in Docker containers are visible
- **Probing via `host.docker.internal`** - HTTP(S) services are probed through Docker Desktop's special hostname

### Linux
- **Requires host networking** - Must use `network_mode: host` for full port scanning
- **Requires `/proc/net/tcp` access** - Needs read access to `/proc` for port discovery

### General
- **Local-only** - Designed for localhost scanning, not remote hosts
- **No authentication** - Intended for local development use only
- **Best-effort detection** - Service origin detection may not be 100% accurate

## 🤝 Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

1. Fork the repository
2. Create your feature branch (`git checkout -b feature/AmazingFeature`)
3. Commit your changes (`git commit -m 'Add some AmazingFeature'`)
4. Push to the branch (`git push origin feature/AmazingFeature`)
5. Open a Pull Request

## 📝 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## 🙏 Acknowledgments

- Built with [FastAPI](https://fastapi.tiangolo.com/)
- Docker integration via [docker-py](https://github.com/docker/docker-py)
- UI inspired by modern developer tools

## 📧 Support

For issues, questions, or suggestions, please open an issue on GitHub.

---

**Made with ❤️ for developers who want to know what's running on their machine.**
