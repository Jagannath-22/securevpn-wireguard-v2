#!/bin/bash

###############################################################################
# SecureVPN Quick Start Script
# 
# This script helps you quickly test the VPN control plane locally
# For production deployment, see README.md
###############################################################################

set -e

echo "======================================"
echo "SecureVPN - Quick Start"
echo "======================================"
echo ""

# Check if running in the container environment
if [ -f "/etc/supervisor/supervisord.conf" ]; then
    echo "✓ Running in development environment"
    
    # Check backend status
    echo ""
    echo "Checking backend status..."
    if sudo supervisorctl status backend | grep -q "RUNNING"; then
        echo "✓ Backend is running"
    else
        echo "✗ Backend is not running. Starting..."
        sudo supervisorctl start backend
        sleep 3
    fi
    
    # Check frontend status  
    echo ""
    echo "Checking frontend status..."
    if sudo supervisorctl status frontend | grep -q "RUNNING"; then
        echo "✓ Frontend is running"
    else
        echo "✗ Frontend is not running. Starting..."
        sudo supervisorctl start frontend
        sleep 3
    fi
    
    # Test API
    echo ""
    echo "Testing API endpoint..."
    if curl -s http://localhost:8001/api/ | grep -q "Hello World"; then
        echo "✓ API is responding"
    else
        echo "✗ API is not responding"
        exit 1
    fi
    
    echo ""
    echo "======================================"
    echo "Environment is ready!"
    echo "======================================"
    echo ""
    echo "Access the dashboard:"
    echo "  Frontend: http://localhost:3000"
    echo "  API Docs: http://localhost:8001/docs"
    echo ""
    echo "Try the CLI tool:"
    echo "  cd /app/backend"
    echo "  export BACKEND_URL='http://localhost:8001/api'"
    echo "  python vpn_admin.py list"
    echo ""
    echo "Create a test client:"
    echo "  python vpn_admin.py create my-client --email user@example.com"
    echo ""
    echo "Note: WireGuard is not installed in the container."
    echo "For full VPN functionality, deploy on a real Linux server."
    echo ""
    
else
    # Production server deployment
    echo "This appears to be a production server."
    echo ""
    echo "Follow these steps:"
    echo ""
    echo "1. Install dependencies:"
    echo "   cd /app/backend"
    echo "   pip install -r requirements.txt"
    echo ""
    echo "2. Set up WireGuard server:"
    echo "   sudo bash setup_wireguard_server.sh"
    echo ""
    echo "3. Update .env file:"
    echo "   nano .env"
    echo "   # Set WG_SERVER_ENDPOINT to your public IP/domain"
    echo ""
    echo "4. Start services:"
    echo "   # Backend (choose one):"
    echo "   uvicorn server:app --host 0.0.0.0 --port 8001"
    echo "   # or use systemd/supervisor"
    echo ""
    echo "5. Frontend:"
    echo "   cd /app/frontend"
    echo "   yarn install"
    echo "   yarn build"
    echo "   # Serve with nginx or similar"
    echo ""
    echo "See README.md for detailed instructions."
    echo ""
fi
