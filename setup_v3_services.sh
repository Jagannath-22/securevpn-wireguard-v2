#!/bin/bash

###############################################################################
# SecureVPN v3 Hardening Setup Script
#
# Sets up v3 enhancement services:
# - IP Scrubbing service
# - Health Monitoring service
# - Background services coordinator
###############################################################################

set -e

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

echo -e "${GREEN}=== SecureVPN v3 Hardening Setup ===${NC}"
echo ""

# Check if running as root
if [[ $EUID -ne 0 ]]; then
   echo -e "${RED}Error: This script must be run as root${NC}"
   echo "Usage: sudo bash setup_v3_services.sh"
   exit 1
fi

# Step 1: Create log directory
echo -e "${GREEN}[1/5] Creating log directory...${NC}"
mkdir -p /var/log/vpn
chmod 755 /var/log/vpn
echo "  ✓ Log directory created: /var/log/vpn"

# Step 2: Install Python dependencies
echo -e "${GREEN}[2/5] Checking Python dependencies...${NC}"
cd /app/securevpn-wireguard-v2/backend

# Check if requirements already satisfied
if python3 -c "import motor, fastapi, pydantic" 2>/dev/null; then
    echo "  ✓ Python dependencies already installed"
else
    echo "  Installing Python dependencies..."
    pip3 install -q -r requirements.txt
    echo "  ✓ Python dependencies installed"
fi

# Step 3: Set up supervisor configuration
echo -e "${GREEN}[3/5] Setting up supervisor configuration...${NC}"
SUPERVISOR_CONF="/etc/supervisor/conf.d/vpn_background_services.conf"

if [ -f "$SUPERVISOR_CONF" ]; then
    echo "  ⚠ Supervisor config already exists, updating..."
    rm -f "$SUPERVISOR_CONF"
fi

cp /app/securevpn-wireguard-v2/supervisor_vpn_services.conf "$SUPERVISOR_CONF"
echo "  ✓ Supervisor configuration installed"

# Step 4: Reload supervisor and start services
echo -e "${GREEN}[4/5] Starting background services...${NC}"
supervisorctl reread
supervisorctl update

# Wait a moment for services to start
sleep 2

# Check status
if supervisorctl status vpn_background_services | grep -q "RUNNING"; then
    echo "  ✓ Background services started successfully"
else
    echo -e "  ${YELLOW}⚠ Background services may not have started correctly${NC}"
    echo "  Check logs: tail -f /var/log/supervisor/vpn_background_services.log"
fi

# Step 5: Verify services are working
echo -e "${GREEN}[5/5] Verifying v3 services...${NC}"

# Check if log files are being created
sleep 3

if [ -f "/var/log/vpn/ip_scrubber.log" ]; then
    echo "  ✓ IP Scrubber service running"
else
    echo "  ⚠ IP Scrubber logs not found yet"
fi

if [ -f "/var/log/vpn/health_monitor.log" ]; then
    echo "  ✓ Health Monitor service running"
else
    echo "  ⚠ Health Monitor logs not found yet"
fi

echo ""
echo -e "${GREEN}=== v3 Hardening Setup Complete! ===${NC}"
echo ""
echo -e "${GREEN}Active Services:${NC}"
echo "  - IP Scrubber (scrubs endpoint IPs every 5 minutes)"
echo "  - Health Monitor (checks peer health every 30 seconds)"
echo ""
echo -e "${GREEN}Service Management:${NC}"
echo "  Status:  sudo supervisorctl status vpn_background_services"
echo "  Start:   sudo supervisorctl start vpn_background_services"
echo "  Stop:    sudo supervisorctl stop vpn_background_services"
echo "  Restart: sudo supervisorctl restart vpn_background_services"
echo "  Logs:    sudo supervisorctl tail -f vpn_background_services"
echo ""
echo -e "${GREEN}Log Files:${NC}"
echo "  Main:    /var/log/supervisor/vpn_background_services.log"
echo "  Scrubber: /var/log/vpn/ip_scrubber.log"
echo "  Health:   /var/log/vpn/health_monitor.log"
echo ""
echo -e "${GREEN}New API Endpoints:${NC}"
echo "  GET  /api/health/peers              - Peer health status"
echo "  GET  /api/health/peer/{client_id}   - Individual client health"
echo "  POST /api/admin/scrub-ips           - Manual IP scrubbing"
echo "  GET  /api/admin/scrubber-stats      - IP scrubber statistics"
echo "  GET  /api/admin/ip-pool             - IP pool status"
echo "  POST /api/admin/rotate-ip/{id}      - Rotate client IP"
echo "  GET  /api/admin/mtu-recommendation  - MTU recommendation"
echo "  GET  /api/admin/port-config         - Port configuration"
echo "  GET  /api/v3/features               - v3 features overview"
echo ""
echo -e "${YELLOW}Configuration (backend/.env):${NC}"
echo "  ENABLE_PORT_RANDOMIZATION=false  # Set to 'true' to enable"
echo "  PORT_RANGE_START=51820           # Port range start"
echo "  PORT_RANGE_END=51920             # Port range end"
echo ""
echo -e "${GREEN}Next Steps:${NC}"
echo "1. Restart backend to load v3 enhancements:"
echo "   sudo supervisorctl restart backend"
echo ""
echo "2. Test v3 features:"
echo "   curl http://localhost:8001/api/v3/features"
echo "   curl http://localhost:8001/api/health/peers"
echo ""
echo "3. Monitor background services:"
echo "   tail -f /var/log/vpn/*.log"
echo ""
