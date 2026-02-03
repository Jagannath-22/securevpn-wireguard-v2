#!/usr/bin/env python3
"""
IP Scrubber Service - V3 Hardening Enhancement

Periodically scrubs endpoint IP addresses from WireGuard's memory
to enhance privacy. This removes real client IPs from system memory
while keeping the VPN tunnel functional.

Scrubbing frequency: every 5 minutes (configurable)
"""

import subprocess
import logging
import time
import os
from typing import List, Dict, Optional
from pathlib import Path
import json
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

class IPScrubber:
    """
    Manages periodic scrubbing of endpoint IP addresses from WireGuard interface.
    
    This service enhances privacy by removing client endpoint IPs from memory
    while maintaining VPN connectivity. WireGuard will re-learn endpoints on
    next handshake.
    """
    
    def __init__(self, 
                 interface: str = "wg0",
                 scrub_interval: int = 300,  # 5 minutes
                 log_dir: str = "/var/log/vpn"):
        self.interface = interface
        self.scrub_interval = scrub_interval
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.scrub_log_file = self.log_dir / "ip_scrubber.log"
        self.stats_file = self.log_dir / "scrubber_stats.json"
        
    def get_peer_endpoints(self) -> Dict[str, Optional[str]]:
        """
        Get current endpoint IPs for all peers.
        Returns dict: {public_key: endpoint_ip}
        """
        try:
            output = subprocess.check_output(
                ['wg', 'show', self.interface, 'endpoints'],
                text=True,
                stderr=subprocess.DEVNULL
            )
            
            endpoints = {}
            for line in output.strip().split('\n'):
                if '\t' in line:
                    parts = line.split('\t')
                    if len(parts) >= 2:
                        pubkey = parts[0]
                        endpoint = parts[1] if parts[1] != '(none)' else None
                        endpoints[pubkey] = endpoint
            
            return endpoints
        except (subprocess.CalledProcessError, FileNotFoundError) as e:
            logger.warning(f"Could not get peer endpoints: {e}")
            return {}
    
    def scrub_peer_endpoint(self, public_key: str) -> bool:
        """
        Scrub (remove) the endpoint IP for a specific peer.
        The peer can still send packets, and WireGuard will re-learn
        the endpoint on next handshake.
        """
        try:
            # Remove endpoint by setting it to empty
            subprocess.run(
                ['wg', 'set', self.interface, 'peer', public_key, 'endpoint', ''],
                check=False,  # Don't fail if already empty
                stderr=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL
            )
            return True
        except Exception as e:
            logger.error(f"Failed to scrub endpoint for peer {public_key[:8]}...: {e}")
            return False
    
    def scrub_all_endpoints(self) -> Dict[str, any]:
        """
        Scrub endpoint IPs for all peers.
        Returns statistics about the scrubbing operation.
        """
        start_time = time.time()
        endpoints_before = self.get_peer_endpoints()
        
        scrubbed_count = 0
        failed_count = 0
        
        for pubkey, endpoint in endpoints_before.items():
            if endpoint:  # Only scrub if endpoint exists
                if self.scrub_peer_endpoint(pubkey):
                    scrubbed_count += 1
                    logger.debug(f"Scrubbed endpoint for peer {pubkey[:8]}...: {endpoint}")
                else:
                    failed_count += 1
        
        duration = time.time() - start_time
        
        stats = {
            'timestamp': datetime.now(timezone.utc).isoformat(),
            'total_peers': len(endpoints_before),
            'endpoints_scrubbed': scrubbed_count,
            'failed': failed_count,
            'duration_seconds': round(duration, 3)
        }
        
        logger.info(
            f"IP scrubbing complete: {scrubbed_count} endpoints scrubbed, "
            f"{failed_count} failed, {duration:.2f}s"
        )
        
        return stats
    
    def save_stats(self, stats: Dict[str, any]):
        """
        Save scrubbing statistics to file for monitoring.
        """
        try:
            # Load existing stats
            if self.stats_file.exists():
                with open(self.stats_file, 'r') as f:
                    all_stats = json.load(f)
            else:
                all_stats = {'scrub_history': []}
            
            # Append new stats
            all_stats['scrub_history'].append(stats)
            
            # Keep only last 100 entries
            all_stats['scrub_history'] = all_stats['scrub_history'][-100:]
            
            # Calculate summary
            all_stats['summary'] = {
                'total_scrubs': len(all_stats['scrub_history']),
                'last_scrub': stats['timestamp'],
                'total_endpoints_scrubbed': sum(s['endpoints_scrubbed'] for s in all_stats['scrub_history'])
            }
            
            # Save to file
            with open(self.stats_file, 'w') as f:
                json.dump(all_stats, f, indent=2)
                
        except Exception as e:
            logger.error(f"Failed to save scrubber stats: {e}")
    
    def run_once(self):
        """
        Perform a single scrubbing operation.
        """
        logger.info("Starting IP scrubbing operation...")
        stats = self.scrub_all_endpoints()
        self.save_stats(stats)
        return stats
    
    def run_daemon(self):
        """
        Run as a daemon service, scrubbing periodically.
        """
        logger.info(
            f"IP Scrubber daemon starting. Interface: {self.interface}, "
            f"Interval: {self.scrub_interval}s"
        )
        
        while True:
            try:
                self.run_once()
            except Exception as e:
                logger.error(f"Error in scrubbing cycle: {e}")
            
            time.sleep(self.scrub_interval)
    
    def get_stats_summary(self) -> Optional[Dict]:
        """
        Get summary of scrubbing statistics.
        """
        try:
            if self.stats_file.exists():
                with open(self.stats_file, 'r') as f:
                    return json.load(f)
            return None
        except Exception as e:
            logger.error(f"Failed to read scrubber stats: {e}")
            return None


if __name__ == "__main__":
    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler('/var/log/vpn/ip_scrubber.log'),
            logging.StreamHandler()
        ]
    )
    
    # Create and run scrubber
    scrubber = IPScrubber(
        interface=os.environ.get('WG_INTERFACE', 'wg0'),
        scrub_interval=int(os.environ.get('SCRUB_INTERVAL', '300'))
    )
    
    scrubber.run_daemon()
