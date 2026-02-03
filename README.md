# SecureVPN - WireGuard Control Plane

A production-ready VPN system built with WireGuard, FastAPI, and React. This system provides a complete control plane for managing VPN clients with automatic key generation, configuration delivery, and metadata-only logging.

## Architecture

- **WireGuard**: Industry-standard VPN protocol (ChaCha20-Poly1305 + Curve25519)
- **FastAPI Backend**: REST API for client management and key operations
- **MongoDB**: Metadata storage (no payload inspection)
- **React Frontend**: Modern admin dashboard
- **Security**: No crypto reinvention, metadata-only visibility

## Features

### Control Plane
- ✓ Automatic WireGuard keypair generation
- ✓ Dynamic IP allocation from VPN network
- ✓ Client onboarding via REST API
- ✓ One-click configuration download
- ✓ Client revocation and key rotation
- ✓ Metadata logging (connections, bandwidth)

### Security
- ✓ WireGuard's proven cryptography (no custom crypto)
- ✓ Preshared keys for additional security layer
- ✓ Admin sees metadata only (no packet inspection)
- ✓ Key lifecycle management
- ✓ Ethical, research-grade VPN system

## Quick Start

### Prerequisites
- Ubuntu 22.04 or similar Linux distribution
- Root/sudo access
- MongoDB installed and running
- Node.js 16+ and Yarn
- Python 3.8+

### 1. Server Setup

```bash
# Clone the repository
cd /app

# Set up WireGuard server
cd backend
sudo bash setup_wireguard_server.sh

# Update .env with your public IP/domain
nano .env
# Set WG_SERVER_ENDPOINT to your server's public IP or domain
```

### 2. Backend Setup

```bash
cd /app/backend

# Install Python dependencies
pip install -r requirements.txt

# Start the backend (via supervisor)
sudo supervisorctl restart backend

# Verify backend is running
curl http://localhost:8001/api/
```

### 3. Frontend Setup

```bash
cd /app/frontend

# Install dependencies
yarn install

# Start frontend (via supervisor)
sudo supervisorctl restart frontend

# Access at http://localhost:3000
```

## API Endpoints

### Client Management

#### Create Client
```bash
POST /api/clients
{
  "name": "john-laptop",
  "email": "john@example.com",
  "notes": "John's work laptop"
}

Response:
{
  "id": "abc123...",
  "name": "john-laptop",
  "vpn_ip": "10.8.0.2",
  "created_at": "2025-01-01T00:00:00Z",
  "is_active": true,
  ...
}
```

#### List Clients
```bash
GET /api/clients?active_only=true

Response: Array of client objects (without private keys)
```

#### Get Client Config
```bash
GET /api/clients/{client_id}/config

Response:
{
  "client_id": "abc123...",
  "client_name": "john-laptop",
  "config": "[Interface]\nPrivateKey = ...\n...",
  "instructions": "Save this as a .conf file..."
}
```

#### Revoke Client
```bash
DELETE /api/clients/{client_id}

Response:
{
  "message": "Client revoked successfully",
  "client_id": "abc123..."
}
```

#### Server Statistics
```bash
GET /api/stats

Response:
{
  "total_clients": 10,
  "active_clients": 8,
  "revoked_clients": 2,
  "total_bandwidth_rx": 1073741824,
  "total_bandwidth_tx": 536870912
}
```

## Admin CLI Tool

For easier management, use the included CLI tool:

```bash
cd /app/backend

# Make CLI executable
chmod +x vpn_admin.py

# Create a client
python vpn_admin.py create john-laptop --email john@example.com

# List all clients
python vpn_admin.py list

# Get client configuration
python vpn_admin.py config {client_id} --output john-laptop.conf

# Get client details
python vpn_admin.py info john-laptop

# Revoke a client
python vpn_admin.py revoke {client_id}

# View server stats
python vpn_admin.py stats

# Check server status
python vpn_admin.py status
```

## Client Setup

### On Desktop (Windows/Mac/Linux)

1. Install WireGuard: https://www.wireguard.com/install/

2. Get your configuration:
   ```bash
   curl http://your-server/api/clients/{your_id}/config > myvpn.conf
   ```

3. Import configuration into WireGuard app

4. Activate the tunnel

### On Mobile (iOS/Android)

1. Install WireGuard app from App Store / Play Store

2. Generate QR code from configuration:
   ```bash
   # Install qrencode
   apt-get install qrencode
   
   # Generate QR code
   curl http://your-server/api/clients/{your_id}/config | qrencode -t ansiutf8
   ```

3. Scan QR code in WireGuard app

## Configuration

### Backend Environment Variables

Edit `/app/backend/.env`:

```bash
# MongoDB
MONGO_URL="mongodb://localhost:27017"
DB_NAME="securevpn"

# CORS
CORS_ORIGINS="*"

# WireGuard Configuration
WG_SERVER_ENDPOINT="your.public.ip.or.domain"  # IMPORTANT: Set this!
WG_SERVER_PORT="51820"
VPN_NETWORK="10.8.0.0/24"
```

### WireGuard Server

Configuration file: `/etc/wireguard/wg0.conf`

- Server automatically managed by control plane
- Peers added dynamically via API
- Keys stored in `/etc/wireguard/keys/`

## Security Considerations

### What This System Does
✓ Provides secure VPN connectivity using WireGuard
✓ Manages client keys and configurations
✓ Logs connection metadata (timestamps, bandwidth)
✓ Admin has visibility into connection patterns

### What This System Does NOT Do
✗ Does NOT inspect packet contents (metadata only)
✗ Does NOT claim anonymity (admin sees metadata)
✗ Does NOT implement custom cryptography
✗ Does NOT provide censorship resistance guarantees

### Use Cases
- Research and educational VPN system
- Trusted operator scenarios
- Corporate/organizational VPN
- Understanding VPN control plane architecture

### NOT Suitable For
- Adversarial environments requiring strong anonymity
- Users who need censorship resistance
- Scenarios where admin trust is impossible

## Deployment to Production

### 1. Secure the Server

```bash
# Update firewall
ufw allow 51820/udp  # WireGuard
ufw allow 8001/tcp   # API (if exposing)
ufw enable

# Use Let's Encrypt for HTTPS
apt-get install certbot
certbot certonly --standalone -d yourdomain.com
```

### 2. Database Security

```bash
# Secure MongoDB
# - Enable authentication
# - Use strong passwords
# - Restrict network access
```

### 3. API Security

Consider adding:
- JWT authentication for API endpoints
- Rate limiting
- HTTPS/TLS for API
- API key management

### 4. Key Protection

In production:
- Encrypt private keys at rest
- Use secure key storage (HSM, Vault)
- Implement key rotation policies
- Audit key access

## Testing Locally

### 1. Start Services

```bash
# Start MongoDB
sudo systemctl start mongodb

# Start backend
sudo supervisorctl restart backend

# Start frontend
sudo supervisorctl restart frontend
```

### 2. Create Test Client

```bash
cd /app/backend

# Create client
python vpn_admin.py create test-client --email test@example.com

# Get configuration
python vpn_admin.py config {client_id} --output test.conf
```

### 3. Test Connection

```bash
# On client machine with WireGuard installed
wg-quick up test.conf

# Test connectivity
ping 10.8.0.1

# Check your public IP (should be server's IP)
curl ifconfig.me

# Disconnect
wg-quick down test.conf
```

## Monitoring

### Check WireGuard Status

```bash
# Show interface
wg show wg0

# Show detailed stats
wg show wg0 dump

# Check logs
journalctl -u wg-quick@wg0
```

### Check Backend Logs

```bash
# Via supervisor
tail -f /var/log/supervisor/backend.*.log

# Or directly
sudo supervisorctl tail -f backend
```

### Monitor Connections

```bash
# Using CLI tool
python vpn_admin.py stats

# Or via API
curl http://localhost:8001/api/stats
```

## Troubleshooting

### WireGuard Not Starting

```bash
# Check configuration
wg-quick up wg0

# View errors
journalctl -u wg-quick@wg0 -n 50

# Verify IP forwarding
sysctl net.ipv4.ip_forward
# Should be 1

# Check NAT rules
iptables -t nat -L
```

### Client Can't Connect

1. Verify server endpoint in .env is correct (public IP/domain)
2. Check firewall allows UDP port 51820
3. Verify client configuration is correct
4. Check server logs for peer addition

### API Errors

```bash
# Check backend is running
sudo supervisorctl status backend

# View logs
tail -n 100 /var/log/supervisor/backend.*.log

# Test API
curl http://localhost:8001/api/
```

## Development

### Project Structure

```
/app/
├── backend/
│   ├── server.py              # FastAPI application
│   ├── models.py              # Pydantic models
│   ├── wireguard_manager.py   # WireGuard operations
│   ├── vpn_admin.py           # CLI tool
│   ├── setup_wireguard_server.sh  # Server setup script
│   ├── requirements.txt       # Python dependencies
│   └── .env                   # Configuration
├── frontend/
│   ├── src/
│   │   ├── App.js            # Main React component
│   │   └── ...
│   ├── package.json          # Node dependencies
│   └── .env                  # Frontend config
└── README.md                 # This file
```

### Adding Features

To add new features:

1. Update models in `models.py`
2. Add WireGuard operations in `wireguard_manager.py`
3. Create API endpoints in `server.py`
4. Update CLI tool in `vpn_admin.py`
5. Build frontend UI in React

## License

Research and educational use. Review security considerations before production use.

## Credits

- WireGuard: https://www.wireguard.com/
- FastAPI: https://fastapi.tiangolo.com/
- React: https://react.dev/

## Support

For issues and questions:
1. Check the troubleshooting section
2. Review WireGuard documentation
3. Check backend logs
4. Verify network configuration
