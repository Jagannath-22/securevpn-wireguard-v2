# Production Deployment Guide

This guide covers deploying SecureVPN on a real Linux server with WireGuard support.

## Prerequisites

- Ubuntu 22.04 LTS (or similar)
- Root/sudo access
- Public IP address or domain name
- Open UDP port 51820 (WireGuard)
- MongoDB installed
- Python 3.8+, Node.js 16+

## Step-by-Step Deployment

### 1. Server Preparation

```bash
# Update system
sudo apt update && sudo apt upgrade -y

# Install required packages
sudo apt install -y git mongodb python3-pip nodejs npm

# Install Yarn
npm install -g yarn

# Clone repository
cd /opt
git clone https://github.com/Jagannath-22/securevpn-wireguard-v2.git
cd securevpn-wireguard-v2
```

### 2. WireGuard Server Setup

```bash
cd backend

# Run setup script (installs WireGuard, generates keys, configures interface)
sudo bash setup_wireguard_server.sh

# Verify WireGuard is running
sudo wg show wg0
```

### 3. Backend Configuration

```bash
# Install Python dependencies
pip3 install -r requirements.txt

# Configure environment
nano .env
```

Update `.env`:
```bash
MONGO_URL="mongodb://localhost:27017"
DB_NAME="securevpn"
CORS_ORIGINS="*"

# IMPORTANT: Set your public IP or domain
WG_SERVER_ENDPOINT="YOUR_PUBLIC_IP_OR_DOMAIN"
WG_SERVER_PORT="51820"
VPN_NETWORK="10.8.0.0/24"
```

### 4. Start Backend

#### Option A: Using systemd (recommended)

Create `/etc/systemd/system/securevpn-backend.service`:

```ini
[Unit]
Description=SecureVPN Backend API
After=network.target mongodb.service wg-quick@wg0.service

[Service]
Type=simple
User=root
WorkingDirectory=/opt/securevpn-wireguard-v2/backend
Environment="PATH=/usr/local/bin:/usr/bin:/bin"
ExecStart=/usr/bin/python3 -m uvicorn server:app --host 0.0.0.0 --port 8001
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

Enable and start:
```bash
sudo systemctl daemon-reload
sudo systemctl enable securevpn-backend
sudo systemctl start securevpn-backend
sudo systemctl status securevpn-backend
```

#### Option B: Using screen (quick testing)

```bash
cd /opt/securevpn-wireguard-v2/backend
screen -S vpn-backend
python3 -m uvicorn server:app --host 0.0.0.0 --port 8001
# Press Ctrl+A, then D to detach
```

### 5. Frontend Deployment

#### Build frontend

```bash
cd /opt/securevpn-wireguard-v2/frontend

# Install dependencies
yarn install

# Update backend URL
nano .env
```

Update `.env`:
```bash
REACT_APP_BACKEND_URL=http://YOUR_DOMAIN_OR_IP:8001
```

Build:
```bash
yarn build
```

#### Serve with Nginx

Install nginx:
```bash
sudo apt install -y nginx
```

Create `/etc/nginx/sites-available/securevpn`:

```nginx
server {
    listen 80;
    server_name YOUR_DOMAIN_OR_IP;
    
    # Frontend
    location / {
        root /opt/securevpn-wireguard-v2/frontend/build;
        try_files $uri /index.html;
    }
    
    # Backend API
    location /api {
        proxy_pass http://localhost:8001;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    }
}
```

Enable site:
```bash
sudo ln -s /etc/nginx/sites-available/securevpn /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl reload nginx
```

### 6. Firewall Configuration

```bash
# Allow WireGuard
sudo ufw allow 51820/udp

# Allow HTTP (for admin interface)
sudo ufw allow 80/tcp

# Allow HTTPS (if using SSL)
sudo ufw allow 443/tcp

# Enable firewall
sudo ufw enable
```

### 7. SSL/TLS Setup (Optional but recommended)

```bash
# Install certbot
sudo apt install -y certbot python3-certbot-nginx

# Get certificate
sudo certbot --nginx -d your-domain.com

# Auto-renewal is configured automatically
```

### 8. Verify Deployment

```bash
# Check WireGuard
sudo wg show wg0

# Check backend
curl http://localhost:8001/api/

# Check frontend
curl http://YOUR_DOMAIN_OR_IP/

# Check server status
cd /opt/securevpn-wireguard-v2/backend
export BACKEND_URL="http://localhost:8001/api"
python3 vpn_admin.py status
```

## Creating Your First Client

### Using CLI

```bash
cd /opt/securevpn-wireguard-v2/backend
export BACKEND_URL="http://localhost:8001/api"

# Create client
python3 vpn_admin.py create john-laptop --email john@example.com

# Get configuration
python3 vpn_admin.py config {CLIENT_ID} --output john.conf

# Download to client device
scp john.conf user@client-device:~/
```

### Using Web Interface

1. Open http://YOUR_DOMAIN_OR_IP
2. Navigate to "Clients"
3. Click "Create Client"
4. Fill in details and submit
5. Click "Get Config" to download configuration

### Using API

```bash
# Create client
curl -X POST http://YOUR_DOMAIN_OR_IP/api/clients \
  -H "Content-Type: application/json" \
  -d '{"name": "john-laptop", "email": "john@example.com"}'

# Get configuration
curl http://YOUR_DOMAIN_OR_IP/api/clients/{CLIENT_ID}/config
```

## Client Connection

### Desktop (Windows/Mac/Linux)

1. Install WireGuard: https://www.wireguard.com/install/
2. Import configuration file
3. Activate tunnel

### Mobile (iOS/Android)

1. Install WireGuard app
2. Generate QR code:
   ```bash
   apt install qrencode
   python3 vpn_admin.py config {CLIENT_ID} | qrencode -t ansiutf8
   ```
3. Scan QR code in app

## Monitoring

### View logs

```bash
# Backend logs
sudo journalctl -u securevpn-backend -f

# WireGuard logs
sudo journalctl -u wg-quick@wg0 -f

# Nginx logs
sudo tail -f /var/log/nginx/access.log
```

### View statistics

```bash
cd /opt/securevpn-wireguard-v2/backend
export BACKEND_URL="http://localhost:8001/api"
python3 vpn_admin.py stats
```

### Check connections

```bash
# WireGuard interface
sudo wg show wg0

# Active peers
sudo wg show wg0 peers
```

## Backup and Maintenance

### Backup WireGuard keys

```bash
# Backup keys
sudo tar -czf wireguard-keys-backup.tar.gz /etc/wireguard/keys/

# Store securely offsite
```

### Backup MongoDB

```bash
# Create backup
mongodump --db securevpn --out /backup/mongodb/

# Restore
mongorestore --db securevpn /backup/mongodb/securevpn/
```

### Update application

```bash
cd /opt/securevpn-wireguard-v2
git pull

# Restart services
sudo systemctl restart securevpn-backend
sudo systemctl reload nginx
```

## Security Hardening

### 1. MongoDB Authentication

```bash
# Enable MongoDB auth
sudo nano /etc/mongod.conf
# Add:
# security:
#   authorization: enabled

# Create admin user
mongosh
use admin
db.createUser({
  user: "admin",
  pwd: "STRONG_PASSWORD",
  roles: ["root"]
})

# Update .env
MONGO_URL="mongodb://admin:STRONG_PASSWORD@localhost:27017/securevpn?authSource=admin"
```

### 2. API Authentication (TODO)

Consider adding JWT authentication to API endpoints for production use.

### 3. Rate Limiting

Configure nginx rate limiting:

```nginx
http {
    limit_req_zone $binary_remote_addr zone=api:10m rate=10r/s;
    
    server {
        location /api {
            limit_req zone=api burst=20;
            # ... rest of config
        }
    }
}
```

### 4. Fail2ban

```bash
sudo apt install -y fail2ban

# Configure for nginx/API
```

## Troubleshooting

### Backend won't start

```bash
# Check logs
sudo journalctl -u securevpn-backend -n 50

# Check port
sudo netstat -tulpn | grep 8001

# Test manually
cd /opt/securevpn-wireguard-v2/backend
python3 -m uvicorn server:app --host 0.0.0.0 --port 8001
```

### WireGuard not working

```bash
# Check interface
sudo wg show wg0

# Check if enabled
sudo systemctl status wg-quick@wg0

# Restart
sudo systemctl restart wg-quick@wg0

# Check IP forwarding
sysctl net.ipv4.ip_forward
# Should be 1

# Check NAT rules
sudo iptables -t nat -L
```

### Client can't connect

1. Verify client config has correct server endpoint
2. Check firewall allows UDP 51820
3. Verify WireGuard server is running
4. Check server logs
5. Verify client is not revoked

### Database errors

```bash
# Check MongoDB status
sudo systemctl status mongodb

# Check connection
mongosh --eval "db.adminCommand('ping')"

# View logs
sudo tail -f /var/log/mongodb/mongod.log
```

## Performance Tuning

### WireGuard

```bash
# Increase UDP buffer sizes
sudo sysctl -w net.core.rmem_max=26214400
sudo sysctl -w net.core.wmem_max=26214400

# Make persistent
echo "net.core.rmem_max=26214400" | sudo tee -a /etc/sysctl.conf
echo "net.core.wmem_max=26214400" | sudo tee -a /etc/sysctl.conf
```

### Backend

Use multiple workers:

```ini
# In systemd service file
ExecStart=/usr/bin/python3 -m uvicorn server:app --host 0.0.0.0 --port 8001 --workers 4
```

## Support

For issues:
1. Check logs (backend, WireGuard, nginx)
2. Review troubleshooting section
3. Check GitHub issues
4. Review WireGuard documentation

## License

Research and educational use. Review security considerations before production deployment.
