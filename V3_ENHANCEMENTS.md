# SecureVPN v3 Hardening Enhancements

This document describes the v3 hardening enhancements added to SecureVPN WireGuard system.

## Overview

v3 adds production-grade operational enhancements while maintaining full backward compatibility with v2:

1. **IP Scrubbing** - Periodic removal of endpoint IPs from memory
2. **Dynamic IP Pool** - Random IP allocation and rotation
3. **Health Monitoring** - Real-time peer health tracking with alerts
4. **MTU Auto-tuning** - Automatic MTU optimization for stability
5. **Port Randomization** - Configurable WireGuard port support

## Features

### 1. IP Scrubbing Service

Periodically removes client endpoint IPs from WireGuard's memory for enhanced privacy.

**Configuration:**
```bash
SCRUB_INTERVAL=300  # Scrub every 5 minutes (in seconds)
```

**How it works:**
- Runs every 5 minutes (configurable)
- Removes endpoint IPs from WireGuard interface
- VPN connectivity remains intact
- WireGuard re-learns endpoints on next handshake
- Tracks scrubbing statistics

**API Endpoints:**
```bash
# Manual trigger
POST /api/admin/scrub-ips

# Get statistics
GET /api/admin/scrubber-stats
```

### 2. Dynamic IP Pool Management

Enhanced IP allocation with privacy-focused features.

**Features:**
- Random IP selection (vs sequential)
- IP rotation for active clients
- Pool utilization tracking
- Reserved IP management

**API Endpoints:**
```bash
# Get pool status
GET /api/admin/ip-pool

# Rotate client IP
POST /api/admin/rotate-ip/{client_id}
```

**Response:**
```json
{
  "total_ips": 254,
  "allocated_ips": 10,
  "available_ips": 244,
  "utilization_percent": 3.94,
  "reserved_ips": ["10.8.0.1"]
}
```

### 3. Health Monitoring Service

Real-time monitoring of peer health with alerts.

**Monitoring Criteria:**
- Handshake age (fresh/stale/expired)
- Traffic activity (active/idle)
- Connection status

**Health Levels:**
- **Healthy**: Handshake < 90 seconds, has traffic
- **Warning**: Handshake 90-180 seconds, or no recent traffic
- **Critical**: Handshake > 180 seconds (3 minutes)
- **Disconnected**: No handshake recorded

**Configuration:**
```bash
HEALTH_CHECK_INTERVAL=30  # Check every 30 seconds
WARNING_THRESHOLD=90       # Warning at 90 seconds
STALE_THRESHOLD=180        # Critical at 180 seconds (3 minutes)
```

**API Endpoints:**
```bash
# All peers health
GET /api/health/peers

# Specific client health
GET /api/health/peer/{client_id}
```

**Response:**
```json
{
  "timestamp": "2025-01-15T10:30:00Z",
  "total_peers": 10,
  "healthy": 7,
  "warning": 2,
  "critical": 1,
  "disconnected": 0,
  "peers": [
    {
      "public_key": "abc123...",
      "allowed_ips": "10.8.0.2/32",
      "health_status": "healthy",
      "handshake_age_status": "fresh",
      "latest_handshake_seconds": 45,
      "traffic_status": "active",
      "issues": []
    }
  ]
}
```

### 4. MTU Auto-tuning

Automatically calculates optimal MTU for each client.

**How it works:**
- Probes path MTU to server
- Accounts for WireGuard overhead (60 bytes IPv4, 80 bytes IPv6)
- Provides conservative MTU recommendation
- Applied automatically to new clients
- Improves stability and reduces fragmentation

**API Endpoint:**
```bash
GET /api/admin/mtu-recommendation
```

**Response:**
```json
{
  "interface_mtu": 1500,
  "path_mtu": 1500,
  "wireguard_overhead": 60,
  "recommended_mtu": 1440,
  "timestamp": "2025-01-15T10:30:00Z"
}
```

**Client Config:**
```ini
[Interface]
PrivateKey = ...
Address = 10.8.0.2/32
DNS = 1.1.1.1, 8.8.8.8
MTU = 1440  # Auto-calculated optimal MTU
```

### 5. Port Randomization

Configurable WireGuard port support for avoiding blocking.

**Modes:**
- **Fixed**: Traditional single port (default: 51820)
- **Server-wide Random**: All clients use same random port
- **Per-client**: Each client gets different port (future)

**Configuration (backend/.env):**
```bash
ENABLE_PORT_RANDOMIZATION=false  # Set to 'true' to enable
PORT_RANGE_START=51820
PORT_RANGE_END=51920
```

**API Endpoint:**
```bash
GET /api/admin/port-config
```

**Response:**
```json
{
  "port": 51820,
  "randomized": false,
  "port_range_start": null,
  "port_range_end": null
}
```

## Installation

### 1. Run v3 Setup Script

```bash
cd /app/securevpn-wireguard-v2
sudo bash setup_v3_services.sh
```

This script:
- Creates log directories
- Installs Python dependencies
- Configures supervisor for background services
- Starts IP scrubber and health monitor
- Verifies services are running

### 2. Restart Backend

```bash
sudo supervisorctl restart backend
```

### 3. Verify Installation

```bash
# Check v3 features
curl http://localhost:8001/api/v3/features

# Check peer health
curl http://localhost:8001/api/health/peers

# Check background services
sudo supervisorctl status vpn_background_services
```

## Service Management

### Background Services

```bash
# Check status
sudo supervisorctl status vpn_background_services

# Start
sudo supervisorctl start vpn_background_services

# Stop
sudo supervisorctl stop vpn_background_services

# Restart
sudo supervisorctl restart vpn_background_services

# View logs
sudo supervisorctl tail -f vpn_background_services
```

### Log Files

```bash
# Main service log
tail -f /var/log/supervisor/vpn_background_services.log

# IP Scrubber logs
tail -f /var/log/vpn/ip_scrubber.log

# Health Monitor logs
tail -f /var/log/vpn/health_monitor.log
```

## API Reference

### Health Monitoring

#### Get All Peer Health
```bash
GET /api/health/peers
```
Returns health status for all peers.

#### Get Client Health
```bash
GET /api/health/peer/{client_id}
```
Returns health status for specific client.

### IP Management

#### Get IP Pool Status
```bash
GET /api/admin/ip-pool
```
Returns IP pool allocation statistics.

#### Rotate Client IP
```bash
POST /api/admin/rotate-ip/{client_id}
```
Allocates new random IP for client. Client must download new config.

### IP Scrubbing

#### Trigger Manual Scrub
```bash
POST /api/admin/scrub-ips
```
Manually trigger IP scrubbing operation.

#### Get Scrubber Stats
```bash
GET /api/admin/scrubber-stats
```
Returns IP scrubbing statistics and history.

### MTU & Port

#### Get MTU Recommendation
```bash
GET /api/admin/mtu-recommendation
```
Returns optimal MTU calculation.

#### Get Port Configuration
```bash
GET /api/admin/port-config
```
Returns current port configuration.

### v3 Info

#### Get v3 Features
```bash
GET /api/v3/features
```
Returns overview of all v3 features and endpoints.

## Configuration Reference

### Environment Variables (backend/.env)

```bash
# WireGuard Core (v2)
WG_SERVER_ENDPOINT="your.server.ip"
WG_SERVER_PORT="51820"
VPN_NETWORK="10.8.0.0/24"

# v3: Port Randomization
ENABLE_PORT_RANDOMIZATION=false
PORT_RANGE_START=51820
PORT_RANGE_END=51920

# v3: Background Services (set in supervisor config)
SCRUB_INTERVAL=300           # IP scrubbing interval (seconds)
HEALTH_CHECK_INTERVAL=30     # Health check interval (seconds)
WARNING_THRESHOLD=90         # Warning threshold (seconds)
STALE_THRESHOLD=180          # Critical threshold (seconds)
```

## Monitoring & Alerts

### Health Alerts

The health monitor automatically logs warnings and critical issues:

```
WARNING: Peer abc123... (10.8.0.2/32): Handshake aging (95s > 90s)
CRITICAL: Peer def456... (10.8.0.3/32): Handshake expired (200s > 180s)
```

### Scrubbing Statistics

Track scrubbing operations:

```json
{
  "scrub_history": [...],
  "summary": {
    "total_scrubs": 48,
    "last_scrub": "2025-01-15T10:30:00Z",
    "total_endpoints_scrubbed": 240
  }
}
```

## Backward Compatibility

v3 is fully backward compatible with v2:

- ✅ Existing clients continue to work
- ✅ No changes to WireGuard crypto
- ✅ v2 API endpoints unchanged
- ✅ Optional v3 features (can be disabled)
- ✅ No database migrations required

New fields in client records are optional and don't affect v2 clients.

## Testing v3 Features

### 1. Create New Client (with v3 enhancements)

```bash
curl -X POST http://localhost:8001/api/clients \
  -H "Content-Type: application/json" \
  -d '{"name": "test-client", "email": "test@example.com"}'
```

Client will automatically get:
- Random IP allocation
- Optimal MTU configuration
- Random port (if enabled)

### 2. Check Client Health

```bash
curl http://localhost:8001/api/health/peer/{client_id}
```

### 3. Rotate Client IP

```bash
curl -X POST http://localhost:8001/api/admin/rotate-ip/{client_id}
```

### 4. Monitor IP Scrubbing

```bash
# Trigger manual scrub
curl -X POST http://localhost:8001/api/admin/scrub-ips

# Check stats
curl http://localhost:8001/api/admin/scrubber-stats
```

## Troubleshooting

### Background Services Not Running

```bash
# Check supervisor status
sudo supervisorctl status vpn_background_services

# Check logs
sudo supervisorctl tail vpn_background_services

# Restart services
sudo supervisorctl restart vpn_background_services
```

### Health Monitor Shows All Peers as Disconnected

- Verify WireGuard is running: `wg show wg0`
- Check WireGuard has active peers: `wg show wg0 dump`
- Ensure clients are actually connected

### IP Scrubbing Not Working

- Verify service is running: `supervisorctl status vpn_background_services`
- Check logs: `tail -f /var/log/vpn/ip_scrubber.log`
- Ensure script has root privileges

### MTU Issues

If clients experience connectivity issues:
- Check MTU recommendation: `GET /api/admin/mtu-recommendation`
- Try lower MTU values (1280, 1420)
- Verify path MTU to server

## Performance Impact

v3 enhancements have minimal performance impact:

- **IP Scrubbing**: ~0.1s per operation (every 5 minutes)
- **Health Monitoring**: ~0.05s per check (every 30 seconds)
- **MTU Calculation**: Only on client creation (~2s)
- **Memory**: ~10MB additional for background services

## Security Considerations

### What v3 Adds

✅ Enhanced privacy (endpoint IP scrubbing)
✅ Better operational visibility (health monitoring)
✅ Improved stability (MTU optimization)
✅ Port randomization support

### What v3 Does NOT Change

- WireGuard cryptography (unchanged)
- Packet encryption/decryption (unchanged)
- Key management (unchanged)
- No new logging of payload data

## Credits

v3 enhancements developed for production-grade VPN operations while maintaining the security and simplicity of v2.
