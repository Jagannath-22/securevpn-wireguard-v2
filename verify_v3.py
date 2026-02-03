#!/usr/bin/env python3
"""
V3 Enhancement Verification Script

Tests all v3 hardening features to ensure they're working correctly.
"""

import requests
import json
import sys
import time
from datetime import datetime

# Configuration
API_BASE = "http://localhost:8001/api"
COLORS = {
    'GREEN': '\033[92m',
    'RED': '\033[91m',
    'YELLOW': '\033[93m',
    'BLUE': '\033[94m',
    'END': '\033[0m'
}

def print_status(message, status='INFO'):
    """Print colored status message"""
    color = COLORS.get(status, '')
    print(f"{color}{message}{COLORS['END']}")

def test_endpoint(name, method, endpoint, expected_status=200):
    """Test an API endpoint"""
    url = f"{API_BASE}{endpoint}"
    try:
        if method == 'GET':
            response = requests.get(url, timeout=5)
        elif method == 'POST':
            response = requests.post(url, timeout=5)
        else:
            return False, "Unknown method"
        
        if response.status_code == expected_status:
            return True, response.json() if response.content else {}
        else:
            return False, f"Status {response.status_code}"
    except requests.exceptions.ConnectionError:
        return False, "Connection failed (is backend running?)"
    except Exception as e:
        return False, str(e)

def main():
    print_status("="*60, 'BLUE')
    print_status("SecureVPN v3 Enhancement Verification", 'BLUE')
    print_status("="*60, 'BLUE')
    print()
    
    all_passed = True
    
    # Test 1: V3 Features Endpoint
    print_status("[1/8] Testing v3 features endpoint...", 'BLUE')
    success, data = test_endpoint("v3 features", "GET", "/v3/features")
    if success:
        print_status("  ✓ v3 features endpoint working", 'GREEN')
        features = data.get('features', {})
        print(f"    - IP Scrubbing: {features.get('ip_scrubbing', {}).get('enabled', False)}")
        print(f"    - Health Monitoring: {features.get('health_monitoring', {}).get('enabled', False)}")
        print(f"    - MTU Auto-tuning: {features.get('mtu_auto_tuning', {}).get('enabled', False)}")
        print(f"    - Port Randomization: {features.get('port_randomization', {}).get('enabled', False)}")
    else:
        print_status(f"  ✗ Failed: {data}", 'RED')
        all_passed = False
    print()
    
    # Test 2: Health Monitoring
    print_status("[2/8] Testing health monitoring...", 'BLUE')
    success, data = test_endpoint("peer health", "GET", "/health/peers")
    if success:
        print_status("  ✓ Health monitoring endpoint working", 'GREEN')
        print(f"    - Total peers: {data.get('total_peers', 0)}")
        print(f"    - Healthy: {data.get('healthy', 0)}")
        print(f"    - Warning: {data.get('warning', 0)}")
        print(f"    - Critical: {data.get('critical', 0)}")
        print(f"    - Disconnected: {data.get('disconnected', 0)}")
    else:
        print_status(f"  ✗ Failed: {data}", 'RED')
        all_passed = False
    print()
    
    # Test 3: IP Pool Status
    print_status("[3/8] Testing IP pool management...", 'BLUE')
    success, data = test_endpoint("IP pool", "GET", "/admin/ip-pool")
    if success:
        print_status("  ✓ IP pool endpoint working", 'GREEN')
        print(f"    - Total IPs: {data.get('total_ips', 0)}")
        print(f"    - Allocated: {data.get('allocated_ips', 0)}")
        print(f"    - Available: {data.get('available_ips', 0)}")
        print(f"    - Utilization: {data.get('utilization_percent', 0)}%")
    else:
        print_status(f"  ✗ Failed: {data}", 'RED')
        all_passed = False
    print()
    
    # Test 4: MTU Recommendation
    print_status("[4/8] Testing MTU auto-tuning...", 'BLUE')
    success, data = test_endpoint("MTU recommendation", "GET", "/admin/mtu-recommendation")
    if success:
        print_status("  ✓ MTU calculation working", 'GREEN')
        print(f"    - Interface MTU: {data.get('interface_mtu', 0)}")
        print(f"    - Path MTU: {data.get('path_mtu', 0)}")
        print(f"    - Recommended MTU: {data.get('recommended_mtu', 0)}")
    else:
        print_status(f"  ✗ Failed: {data}", 'RED')
        all_passed = False
    print()
    
    # Test 5: Port Configuration
    print_status("[5/8] Testing port configuration...", 'BLUE')
    success, data = test_endpoint("port config", "GET", "/admin/port-config")
    if success:
        print_status("  ✓ Port configuration endpoint working", 'GREEN')
        print(f"    - Port: {data.get('port', 0)}")
        print(f"    - Randomized: {data.get('randomized', False)}")
    else:
        print_status(f"  ✗ Failed: {data}", 'RED')
        all_passed = False
    print()
    
    # Test 6: IP Scrubber Stats
    print_status("[6/8] Testing IP scrubber...", 'BLUE')
    success, data = test_endpoint("scrubber stats", "GET", "/admin/scrubber-stats")
    if success:
        print_status("  ✓ IP scrubber endpoint working", 'GREEN')
        summary = data.get('summary', {})
        if summary:
            print(f"    - Total scrubs: {summary.get('total_scrubs', 0)}")
            print(f"    - Last scrub: {summary.get('last_scrub', 'N/A')}")
        else:
            print("    - No scrubbing history yet (service may be starting)")
    else:
        print_status(f"  ✗ Failed: {data}", 'RED')
        all_passed = False
    print()
    
    # Test 7: Manual IP Scrubbing
    print_status("[7/8] Testing manual IP scrubbing trigger...", 'BLUE')
    success, data = test_endpoint("manual scrub", "POST", "/admin/scrub-ips")
    if success:
        print_status("  ✓ Manual IP scrubbing working", 'GREEN')
        stats = data.get('stats', {})
        print(f"    - Endpoints scrubbed: {stats.get('endpoints_scrubbed', 0)}")
        print(f"    - Duration: {stats.get('duration_seconds', 0)}s")
    else:
        print_status(f"  ✗ Failed: {data}", 'RED')
        all_passed = False
    print()
    
    # Test 8: Backward Compatibility (v2 endpoints)
    print_status("[8/8] Testing backward compatibility...", 'BLUE')
    success, data = test_endpoint("v2 clients", "GET", "/clients")
    if success:
        print_status("  ✓ v2 endpoints still working", 'GREEN')
        print(f"    - Total clients: {len(data)}")
    else:
        print_status(f"  ✗ Failed: {data}", 'RED')
        all_passed = False
    print()
    
    # Summary
    print_status("="*60, 'BLUE')
    if all_passed:
        print_status("✓ All v3 enhancement tests passed!", 'GREEN')
        print()
        print_status("Next steps:", 'BLUE')
        print("1. Check background services:")
        print("   sudo supervisorctl status vpn_background_services")
        print()
        print("2. Monitor logs:")
        print("   tail -f /var/log/vpn/*.log")
        print()
        print("3. Create a test client and check health:")
        print("   curl -X POST http://localhost:8001/api/clients \\")
        print("     -H 'Content-Type: application/json' \\")
        print("     -d '{\"name\":\"test-v3\",\"email\":\"test@example.com\"}'")
        return 0
    else:
        print_status("✗ Some tests failed. Check logs for details.", 'RED')
        print()
        print("Troubleshooting:")
        print("1. Ensure backend is running:")
        print("   sudo supervisorctl status backend")
        print()
        print("2. Check backend logs:")
        print("   tail -f /var/log/supervisor/backend.*.log")
        print()
        print("3. Restart services:")
        print("   sudo supervisorctl restart backend")
        print("   sudo supervisorctl restart vpn_background_services")
        return 1

if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print()
        print_status("Test interrupted by user", 'YELLOW')
        sys.exit(1)
