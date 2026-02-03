#!/usr/bin/env python3
"""
Health Monitor Service - V3 Hardening Enhancement

Monitors WireGuard peer health:
- Handshake age (detect stale connections)
- Traffic flow (RX/TX activity)
- Connection status
- Alerts for unhealthy peers

Monitoring frequency: every 30 seconds (configurable)
Stale handshake threshold: 3 minutes (180 seconds)
"""

import subprocess
import logging
import time
import os
from typing import List, Dict, Optional
from pathlib import Path
import json
from datetime import datetime, timezone, timedelta
from dataclasses import dataclass, asdict

logger = logging.getLogger(__name__)

@dataclass
class PeerHealthStatus:
    """Health status for a single peer"""
    public_key: str
    allowed_ips: str
    latest_handshake_seconds: Optional[int]
    transfer_rx_bytes: int
    transfer_tx_bytes: int
    endpoint: Optional[str]
    health_status: str  # 'healthy', 'warning', 'critical', 'disconnected'
    handshake_age_status: str  # 'fresh', 'stale', 'expired'
    traffic_status: str  # 'active', 'idle'
    last_checked: str
    issues: List[str]

class HealthMonitor:
    """
    Monitors WireGuard peer health and connection quality.
    
    Health Status Levels:
    - healthy: Handshake < 90 seconds, has traffic
    - warning: Handshake 90-180 seconds, or no recent traffic
    - critical: Handshake > 180 seconds (3 minutes)
    - disconnected: No handshake ever
    """
    
    def __init__(self,
                 interface: str = "wg0",
                 check_interval: int = 30,  # 30 seconds
                 stale_threshold: int = 180,  # 3 minutes
                 warning_threshold: int = 90,  # 1.5 minutes
                 log_dir: str = "/var/log/vpn"):
        self.interface = interface
        self.check_interval = check_interval
        self.stale_threshold = stale_threshold
        self.warning_threshold = warning_threshold
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.health_log_file = self.log_dir / "health_monitor.log"
        self.health_data_file = self.log_dir / "health_status.json"
        
        # Track previous state for traffic detection
        self.previous_traffic = {}
    
    def get_peer_stats(self) -> List[Dict]:
        """
        Get raw WireGuard peer statistics.
        """
        try:
            output = subprocess.check_output(
                ['wg', 'show', self.interface, 'dump'],
                text=True,
                stderr=subprocess.DEVNULL
            )
            
            lines = output.strip().split('\n')
            peers = []
            
            for i, line in enumerate(lines):
                if i == 0:  # Skip interface line
                    continue
                    
                parts = line.split('\t')
                if len(parts) >= 8:
                    peers.append({
                        'public_key': parts[0],
                        'preshared_key': parts[1] != '(none)',
                        'endpoint': parts[2] if parts[2] != '(none)' else None,
                        'allowed_ips': parts[3],
                        'latest_handshake': int(parts[4]),
                        'transfer_rx_bytes': int(parts[5]),
                        'transfer_tx_bytes': int(parts[6]),
                        'persistent_keepalive': parts[7]
                    })
            
            return peers
        except (subprocess.CalledProcessError, FileNotFoundError) as e:
            logger.warning(f"Could not get peer stats: {e}")
            return []
    
    def analyze_peer_health(self, peer: Dict) -> PeerHealthStatus:
        """
        Analyze health status for a single peer.
        """
        pubkey = peer['public_key']
        handshake_age = peer['latest_handshake']
        rx_bytes = peer['transfer_rx_bytes']
        tx_bytes = peer['transfer_tx_bytes']
        
        issues = []
        
        # Analyze handshake age
        if handshake_age == 0:
            handshake_status = 'never'
            health_status = 'disconnected'
            issues.append('No handshake recorded')
        elif handshake_age > self.stale_threshold:
            handshake_status = 'expired'
            health_status = 'critical'
            issues.append(f'Handshake expired ({handshake_age}s > {self.stale_threshold}s)')
        elif handshake_age > self.warning_threshold:
            handshake_status = 'stale'
            health_status = 'warning'
            issues.append(f'Handshake aging ({handshake_age}s > {self.warning_threshold}s)')
        else:
            handshake_status = 'fresh'
            health_status = 'healthy'
        
        # Analyze traffic
        prev_rx = self.previous_traffic.get(pubkey, {}).get('rx', 0)
        prev_tx = self.previous_traffic.get(pubkey, {}).get('tx', 0)
        
        has_new_traffic = (rx_bytes > prev_rx) or (tx_bytes > prev_tx)
        
        if rx_bytes == 0 and tx_bytes == 0:
            traffic_status = 'idle'
            if handshake_status != 'never':
                issues.append('No traffic recorded')
        elif has_new_traffic:
            traffic_status = 'active'
        else:
            traffic_status = 'idle'
            if health_status == 'healthy':
                health_status = 'warning'
                issues.append('No new traffic in monitoring period')
        
        # Update traffic tracking
        self.previous_traffic[pubkey] = {'rx': rx_bytes, 'tx': tx_bytes}
        
        return PeerHealthStatus(
            public_key=pubkey,
            allowed_ips=peer['allowed_ips'],
            latest_handshake_seconds=handshake_age if handshake_age > 0 else None,
            transfer_rx_bytes=rx_bytes,
            transfer_tx_bytes=tx_bytes,
            endpoint=peer['endpoint'],
            health_status=health_status,
            handshake_age_status=handshake_status,
            traffic_status=traffic_status,
            last_checked=datetime.now(timezone.utc).isoformat(),
            issues=issues
        )
    
    def check_all_peers(self) -> Dict[str, any]:
        """
        Check health of all peers and return summary.
        """
        peers = self.get_peer_stats()
        
        health_statuses = [self.analyze_peer_health(peer) for peer in peers]
        
        # Generate summary
        summary = {
            'timestamp': datetime.now(timezone.utc).isoformat(),
            'total_peers': len(health_statuses),
            'healthy': len([p for p in health_statuses if p.health_status == 'healthy']),
            'warning': len([p for p in health_statuses if p.health_status == 'warning']),
            'critical': len([p for p in health_statuses if p.health_status == 'critical']),
            'disconnected': len([p for p in health_statuses if p.health_status == 'disconnected']),
            'peers': [asdict(p) for p in health_statuses]
        }
        
        # Log issues
        critical_peers = [p for p in health_statuses if p.health_status == 'critical']
        if critical_peers:
            for peer in critical_peers:
                logger.warning(
                    f"CRITICAL: Peer {peer.public_key[:8]}... ({peer.allowed_ips}): "
                    f"{', '.join(peer.issues)}"
                )
        
        warning_peers = [p for p in health_statuses if p.health_status == 'warning']
        if warning_peers:
            for peer in warning_peers:
                logger.info(
                    f"WARNING: Peer {peer.public_key[:8]}... ({peer.allowed_ips}): "
                    f"{', '.join(peer.issues)}"
                )
        
        logger.info(
            f"Health check complete: {summary['healthy']} healthy, "
            f"{summary['warning']} warning, {summary['critical']} critical, "
            f"{summary['disconnected']} disconnected"
        )
        
        return summary
    
    def save_health_data(self, health_data: Dict[str, any]):
        """
        Save health data to file for API access.
        """
        try:
            with open(self.health_data_file, 'w') as f:
                json.dump(health_data, f, indent=2)
        except Exception as e:
            logger.error(f"Failed to save health data: {e}")
    
    def run_once(self) -> Dict[str, any]:
        """
        Perform a single health check.
        """
        logger.debug("Running health check...")
        health_data = self.check_all_peers()
        self.save_health_data(health_data)
        return health_data
    
    def run_daemon(self):
        """
        Run as a daemon service, checking periodically.
        """
        logger.info(
            f"Health Monitor daemon starting. Interface: {self.interface}, "
            f"Interval: {self.check_interval}s, Stale threshold: {self.stale_threshold}s"
        )
        
        while True:
            try:
                self.run_once()
            except Exception as e:
                logger.error(f"Error in health check cycle: {e}")
            
            time.sleep(self.check_interval)
    
    def get_current_health(self) -> Optional[Dict]:
        """
        Get most recent health data.
        """
        try:
            if self.health_data_file.exists():
                with open(self.health_data_file, 'r') as f:
                    return json.load(f)
            return None
        except Exception as e:
            logger.error(f"Failed to read health data: {e}")
            return None


if __name__ == "__main__":
    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler('/var/log/vpn/health_monitor.log'),
            logging.StreamHandler()
        ]
    )
    
    # Create and run monitor
    monitor = HealthMonitor(
        interface=os.environ.get('WG_INTERFACE', 'wg0'),
        check_interval=int(os.environ.get('HEALTH_CHECK_INTERVAL', '30')),
        stale_threshold=int(os.environ.get('STALE_THRESHOLD', '180')),
        warning_threshold=int(os.environ.get('WARNING_THRESHOLD', '90'))
    )
    
    monitor.run_daemon()
