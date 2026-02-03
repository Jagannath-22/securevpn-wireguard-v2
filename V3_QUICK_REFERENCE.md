# SecureVPN v3 Quick Reference

## Installation
```bash
cd /app/securevpn-wireguard-v2
sudo bash setup_v3_services.sh
sudo supervisorctl restart backend
python3 verify_v3.py
```

## Service Management
```bash
# Status
sudo supervisorctl status vpn_background_services

# Restart
sudo supervisorctl restart vpn_background_services

# Logs
sudo supervisorctl tail -f vpn_background_services
tail -f /var/log/vpn/*.log
```

## API Endpoints

### Health Monitoring
```bash
# All peers
curl http://localhost:8001/api/health/peers

# Specific client
curl http://localhost:8001/api/health/peer/{client_id}
```

### IP Management
```bash
# Pool status
curl http://localhost:8001/api/admin/ip-pool

# Rotate IP
curl -X POST http://localhost:8001/api/admin/rotate-ip/{client_id}
```

### IP Scrubbing
```bash
# Manual scrub
curl -X POST http://localhost:8001/api/admin/scrub-ips

# Statistics
curl http://localhost:8001/api/admin/scrubber-stats
```

### Configuration
```bash
# MTU recommendation
curl http://localhost:8001/api/admin/mtu-recommendation

# Port config
curl http://localhost:8001/api/admin/port-config

# v3 features
curl http://localhost:8001/api/v3/features
```

## Environment Variables (.env)
```bash
# Port Randomization
ENABLE_PORT_RANDOMIZATION=false
PORT_RANGE_START=51820
PORT_RANGE_END=51920
```

## Configuration (Supervisor)
```bash
SCRUB_INTERVAL=300           # 5 minutes
HEALTH_CHECK_INTERVAL=30     # 30 seconds
WARNING_THRESHOLD=90         # 1.5 minutes
STALE_THRESHOLD=180          # 3 minutes
```

## Log Files
```bash
/var/log/vpn/ip_scrubber.log
/var/log/vpn/health_monitor.log
/var/log/vpn/background_services.log
/var/log/supervisor/vpn_background_services.log
```

## Health Status Levels
- **healthy**: Handshake < 90s, has traffic
- **warning**: Handshake 90-180s or no traffic
- **critical**: Handshake > 180s
- **disconnected**: No handshake

## Testing
```bash
# Verify v3
python3 verify_v3.py

# Create test client
curl -X POST http://localhost:8001/api/clients \
  -H "Content-Type: application/json" \
  -d '{"name":"test","email":"test@example.com"}'
```

## Troubleshooting
```bash
# Check all services
sudo supervisorctl status

# Restart everything
sudo supervisorctl restart backend
sudo supervisorctl restart vpn_background_services

# View logs
tail -f /var/log/supervisor/*.log
tail -f /var/log/vpn/*.log
```

## Features
1. ✅ IP Scrubbing (every 5 min)
2. ✅ Dynamic IP Pool (random allocation)
3. ✅ Health Monitoring (every 30 sec)
4. ✅ MTU Auto-tuning (on client creation)
5. ✅ Port Randomization (configurable)

## Backward Compatible
- All v2 endpoints work
- Existing clients unchanged
- No database migrations
- Optional v3 features
