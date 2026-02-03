#!/bin/bash

###############################################################################
# WireGuard VPN Server Setup Script
# 
# This script sets up a WireGuard VPN server on Ubuntu 22.04
# - Installs WireGuard
# - Generates server keypair
# - Creates wg0.conf configuration
# - Enables IP forwarding and NAT
# - Starts WireGuard interface
###############################################################################

set -e  # Exit on error

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Configuration
WG_CONFIG_DIR="/etc/wireguard"
WG_KEYS_DIR="/etc/wireguard/keys"
WG_INTERFACE="wg0"
WG_PORT="${WG_PORT:-51820}"
VPN_NETWORK="${VPN_NETWORK:-10.8.0.0/24}"
SERVER_IP="${SERVER_IP:-10.8.0.1}"

echo -e "${GREEN}=== SecureVPN WireGuard Server Setup ===${NC}"
echo ""

# Check if running as root
if [[ $EUID -ne 0 ]]; then
   echo -e "${RED}Error: This script must be run as root${NC}"
   echo "Usage: sudo bash setup_wireguard_server.sh"
   exit 1
fi

# Detect network interface
DEFAULT_INTERFACE=$(ip route | grep default | awk '{print $5}' | head -n1)
if [ -z "$DEFAULT_INTERFACE" ]; then
    echo -e "${RED}Error: Could not detect default network interface${NC}"
    exit 1
fi

echo -e "${YELLOW}Configuration:${NC}"
echo "  WireGuard Port: $WG_PORT"
echo "  VPN Network: $VPN_NETWORK"
echo "  Server IP: $SERVER_IP"
echo "  Network Interface: $DEFAULT_INTERFACE"
echo ""

# Step 1: Install WireGuard
echo -e "${GREEN}[1/7] Installing WireGuard...${NC}"
if ! command -v wg &> /dev/null; then
    apt-get update -qq
    apt-get install -y wireguard wireguard-tools iptables
    echo "  ✓ WireGuard installed"
else
    echo "  ✓ WireGuard already installed"
fi

# Step 2: Create directories
echo -e "${GREEN}[2/7] Creating directories...${NC}"
mkdir -p "$WG_CONFIG_DIR"
mkdir -p "$WG_KEYS_DIR"
chmod 700 "$WG_KEYS_DIR"
echo "  ✓ Directories created"

# Step 3: Generate server keys
echo -e "${GREEN}[3/7] Generating server keypair...${NC}"
if [ ! -f "$WG_KEYS_DIR/server_private.key" ]; then
    wg genkey | tee "$WG_KEYS_DIR/server_private.key" | wg pubkey > "$WG_KEYS_DIR/server_public.key"
    chmod 600 "$WG_KEYS_DIR/server_private.key"
    chmod 644 "$WG_KEYS_DIR/server_public.key"
    echo "  ✓ Server keys generated"
else
    echo "  ✓ Server keys already exist"
fi

SERVER_PRIVATE_KEY=$(cat "$WG_KEYS_DIR/server_private.key")
SERVER_PUBLIC_KEY=$(cat "$WG_KEYS_DIR/server_public.key")

# Step 4: Create WireGuard configuration
echo -e "${GREEN}[4/7] Creating WireGuard configuration...${NC}"
cat > "$WG_CONFIG_DIR/$WG_INTERFACE.conf" <<EOF
# SecureVPN WireGuard Server Configuration
# Generated: $(date)

[Interface]
Address = $SERVER_IP/24
ListenPort = $WG_PORT
PrivateKey = $SERVER_PRIVATE_KEY

# Firewall rules
PostUp = iptables -A FORWARD -i %i -j ACCEPT; iptables -A FORWARD -o %i -j ACCEPT; iptables -t nat -A POSTROUTING -o $DEFAULT_INTERFACE -j MASQUERADE
PostDown = iptables -D FORWARD -i %i -j ACCEPT; iptables -D FORWARD -o %i -j ACCEPT; iptables -t nat -D POSTROUTING -o $DEFAULT_INTERFACE -j MASQUERADE

# Peers will be added here dynamically by the control plane
EOF

chmod 600 "$WG_CONFIG_DIR/$WG_INTERFACE.conf"
echo "  ✓ Configuration file created: $WG_CONFIG_DIR/$WG_INTERFACE.conf"

# Step 5: Enable IP forwarding
echo -e "${GREEN}[5/7] Enabling IP forwarding...${NC}"
if ! grep -q "^net.ipv4.ip_forward=1" /etc/sysctl.conf; then
    echo "net.ipv4.ip_forward=1" >> /etc/sysctl.conf
fi
sysctl -p > /dev/null 2>&1
echo "  ✓ IP forwarding enabled"

# Step 6: Configure firewall (if ufw is active)
echo -e "${GREEN}[6/7] Configuring firewall...${NC}"
if command -v ufw &> /dev/null && ufw status | grep -q "Status: active"; then
    ufw allow $WG_PORT/udp comment "WireGuard VPN"
    echo "  ✓ Firewall rule added (ufw)"
else
    echo "  ⚠ UFW not active, skipping firewall configuration"
fi

# Step 7: Start WireGuard
echo -e "${GREEN}[7/7] Starting WireGuard interface...${NC}"
if systemctl is-active --quiet wg-quick@$WG_INTERFACE; then
    echo "  ✓ WireGuard already running, restarting..."
    systemctl restart wg-quick@$WG_INTERFACE
else
    systemctl enable wg-quick@$WG_INTERFACE
    systemctl start wg-quick@$WG_INTERFACE
    echo "  ✓ WireGuard started and enabled"
fi

# Verify WireGuard is running
if wg show $WG_INTERFACE &> /dev/null; then
    echo ""
    echo -e "${GREEN}=== Setup Complete! ===${NC}"
    echo ""
    echo -e "${GREEN}Server Public Key:${NC}"
    echo "$SERVER_PUBLIC_KEY"
    echo ""
    echo -e "${GREEN}WireGuard Interface Status:${NC}"
    wg show $WG_INTERFACE
    echo ""
    echo -e "${YELLOW}Next Steps:${NC}"
    echo "1. Update backend/.env with your public IP or domain as WG_SERVER_ENDPOINT"
    echo "2. Restart the FastAPI backend"
    echo "3. Use the API to create clients and generate configurations"
    echo ""
    echo -e "${GREEN}API Endpoints:${NC}"
    echo "  POST   /api/clients           - Create new VPN client"
    echo "  GET    /api/clients           - List all clients"
    echo "  GET    /api/clients/{id}/config - Get client configuration"
    echo "  DELETE /api/clients/{id}      - Revoke client access"
    echo ""
else
    echo -e "${RED}Error: WireGuard interface failed to start${NC}"
    echo "Check logs: journalctl -u wg-quick@$WG_INTERFACE"
    exit 1
fi
