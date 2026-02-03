#!/usr/bin/env python3
"""
MTU Auto-Tuner - V3 Hardening Enhancement

Automatically detects and configures optimal MTU for WireGuard connections.
Improves real-world stability by avoiding fragmentation.

MTU Calculation:
- Detects path MTU to server
- Accounts for WireGuard overhead (60 bytes for IPv4, 80 for IPv6)
- Provides conservative MTU for client configs
"""

import subprocess
import logging
import socket
import struct
from typing import Optional, Dict
import re

logger = logging.getLogger(__name__)

class MTUTuner:
    """
    Handles MTU detection and optimization for WireGuard.
    
    WireGuard Overhead:
    - IPv4: 60 bytes (20 IP + 8 UDP + 32 WireGuard)
    - IPv6: 80 bytes (40 IP + 8 UDP + 32 WireGuard)
    
    Common MTU values:
    - Ethernet: 1500
    - PPPoE: 1492
    - VPN/Tunnel: 1420-1440
    - Conservative: 1280 (IPv6 minimum)
    """
    
    def __init__(self, server_endpoint: str, use_ipv6: bool = False):
        self.server_endpoint = server_endpoint
        self.use_ipv6 = use_ipv6
        self.wireguard_overhead = 80 if use_ipv6 else 60
        self.default_mtu = 1280  # Conservative default
        self.max_mtu = 1500
    
    def get_interface_mtu(self, interface: str = None) -> Optional[int]:
        """
        Get MTU of network interface.
        If no interface specified, gets default route interface.
        """
        try:
            if interface is None:
                # Get default interface
                result = subprocess.check_output(
                    ['ip', 'route', 'show', 'default'],
                    text=True
                )
                match = re.search(r'dev (\S+)', result)
                if match:
                    interface = match.group(1)
                else:
                    return None
            
            # Get interface MTU
            result = subprocess.check_output(
                ['ip', 'link', 'show', interface],
                text=True
            )
            match = re.search(r'mtu (\d+)', result)
            if match:
                return int(match.group(1))
            
            return None
        except (subprocess.CalledProcessError, FileNotFoundError) as e:
            logger.warning(f"Could not get interface MTU: {e}")
            return None
    
    def probe_path_mtu(self, target: str, max_mtu: int = 1500) -> int:
        """
        Probe path MTU using ping with varying packet sizes.
        Returns the maximum MTU that doesn't fragment.
        """
        # Start with conservative value and work up
        mtu_values = [1280, 1400, 1450, 1480, 1492, 1500]
        mtu_values = [m for m in mtu_values if m <= max_mtu]
        
        working_mtu = self.default_mtu
        
        for test_mtu in mtu_values:
            # Calculate ping size (MTU - IP header - ICMP header)
            ping_size = test_mtu - 28
            
            try:
                # Try ping with Don't Fragment flag
                result = subprocess.run(
                    ['ping', '-c', '1', '-W', '2', '-M', 'do', '-s', str(ping_size), target],
                    capture_output=True,
                    timeout=3
                )
                
                if result.returncode == 0:
                    working_mtu = test_mtu
                    logger.debug(f"MTU {test_mtu} works for {target}")
                else:
                    # This MTU is too large, stop here
                    logger.debug(f"MTU {test_mtu} too large for {target}")
                    break
            except (subprocess.TimeoutExpired, subprocess.CalledProcessError) as e:
                logger.debug(f"MTU probe {test_mtu} failed: {e}")
                break
        
        return working_mtu
    
    def calculate_optimal_mtu(self) -> Dict[str, int]:
        """
        Calculate optimal MTU for WireGuard tunnel.
        Returns dict with interface MTU, path MTU, and recommended WireGuard MTU.
        """
        # Get local interface MTU
        interface_mtu = self.get_interface_mtu()
        if interface_mtu is None:
            interface_mtu = self.max_mtu
        
        # Extract hostname from endpoint if it includes port
        endpoint = self.server_endpoint.split(':')[0] if ':' in self.server_endpoint else self.server_endpoint
        
        # Probe path MTU to server
        try:
            path_mtu = self.probe_path_mtu(endpoint, interface_mtu)
        except Exception as e:
            logger.warning(f"Path MTU probe failed, using conservative default: {e}")
            path_mtu = self.default_mtu
        
        # Calculate WireGuard MTU (path MTU - WireGuard overhead)
        wireguard_mtu = path_mtu - self.wireguard_overhead
        
        # Ensure minimum MTU (IPv6 requires minimum 1280)
        if wireguard_mtu < 1280:
            wireguard_mtu = 1280
            logger.warning(f"Calculated MTU too low, using minimum: {wireguard_mtu}")
        
        result = {
            'interface_mtu': interface_mtu,
            'path_mtu': path_mtu,
            'wireguard_overhead': self.wireguard_overhead,
            'recommended_mtu': wireguard_mtu
        }
        
        logger.info(
            f"MTU calculation: Interface={interface_mtu}, Path={path_mtu}, "
            f"Recommended WireGuard MTU={wireguard_mtu}"
        )
        
        return result
    
    def get_recommended_mtu(self) -> int:
        """
        Get recommended MTU value for client configuration.
        This is a convenience method that returns just the final value.
        """
        try:
            result = self.calculate_optimal_mtu()
            return result['recommended_mtu']
        except Exception as e:
            logger.error(f"Failed to calculate MTU, using conservative default: {e}")
            return self.default_mtu
    
    @staticmethod
    def apply_mtu_to_interface(interface: str, mtu: int) -> bool:
        """
        Apply MTU setting to a WireGuard interface.
        Requires root/sudo privileges.
        """
        try:
            subprocess.run(
                ['ip', 'link', 'set', 'dev', interface, 'mtu', str(mtu)],
                check=True
            )
            logger.info(f"Applied MTU {mtu} to interface {interface}")
            return True
        except subprocess.CalledProcessError as e:
            logger.error(f"Failed to apply MTU to {interface}: {e}")
            return False


if __name__ == "__main__":
    # Test MTU tuning
    logging.basicConfig(level=logging.INFO)
    
    import sys
    
    if len(sys.argv) < 2:
        print("Usage: python mtu_tuner.py <server_endpoint>")
        sys.exit(1)
    
    tuner = MTUTuner(sys.argv[1])
    result = tuner.calculate_optimal_mtu()
    
    print("\nMTU Analysis Results:")
    print(f"  Interface MTU: {result['interface_mtu']}")
    print(f"  Path MTU: {result['path_mtu']}")
    print(f"  WireGuard Overhead: {result['wireguard_overhead']}")
    print(f"  Recommended WireGuard MTU: {result['recommended_mtu']}")
