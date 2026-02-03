#!/usr/bin/env python3
"""
Background Services Coordinator - V3 Hardening Enhancement

Manages and coordinates background enhancement services:
- IP Scrubber (every 5 minutes)
- Health Monitor (every 30 seconds)

Can run as a single daemon process or individual services.
"""

import logging
import threading
import time
import signal
import sys
import os
from typing import List

from ip_scrubber import IPScrubber
from health_monitor import HealthMonitor

logger = logging.getLogger(__name__)

class BackgroundServices:
    """
    Coordinator for v3 background enhancement services.
    Runs multiple services in separate threads with graceful shutdown.
    """
    
    def __init__(self):
        self.interface = os.environ.get('WG_INTERFACE', 'wg0')
        self.services = []
        self.threads = []
        self.running = False
        
        # Initialize services
        self.ip_scrubber = IPScrubber(
            interface=self.interface,
            scrub_interval=int(os.environ.get('SCRUB_INTERVAL', '300'))  # 5 minutes
        )
        
        self.health_monitor = HealthMonitor(
            interface=self.interface,
            check_interval=int(os.environ.get('HEALTH_CHECK_INTERVAL', '30')),  # 30 seconds
            stale_threshold=int(os.environ.get('STALE_THRESHOLD', '180')),  # 3 minutes
            warning_threshold=int(os.environ.get('WARNING_THRESHOLD', '90'))  # 1.5 minutes
        )
        
    def start_all(self):
        """
        Start all background services in separate threads.
        """
        logger.info("Starting all v3 background services...")
        self.running = True
        
        # Start IP Scrubber thread
        scrubber_thread = threading.Thread(
            target=self._run_service,
            args=(self.ip_scrubber, "IP Scrubber"),
            daemon=True
        )
        scrubber_thread.start()
        self.threads.append(scrubber_thread)
        logger.info("IP Scrubber thread started")
        
        # Start Health Monitor thread
        monitor_thread = threading.Thread(
            target=self._run_service,
            args=(self.health_monitor, "Health Monitor"),
            daemon=True
        )
        monitor_thread.start()
        self.threads.append(monitor_thread)
        logger.info("Health Monitor thread started")
        
        logger.info(f"All services started. {len(self.threads)} threads running.")
    
    def _run_service(self, service, service_name: str):
        """
        Run a service in a thread with error handling.
        """
        logger.info(f"{service_name} thread running")
        try:
            service.run_daemon()
        except Exception as e:
            logger.error(f"{service_name} thread crashed: {e}")
            raise
    
    def stop_all(self):
        """
        Stop all background services gracefully.
        """
        logger.info("Stopping all v3 background services...")
        self.running = False
        
        # Wait for threads to finish (with timeout)
        for thread in self.threads:
            thread.join(timeout=5)
        
        logger.info("All services stopped")
    
    def run_forever(self):
        """
        Run services and block until interrupted.
        """
        # Set up signal handlers for graceful shutdown
        def signal_handler(sig, frame):
            logger.info(f"Received signal {sig}, shutting down...")
            self.stop_all()
            sys.exit(0)
        
        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)
        
        # Start services
        self.start_all()
        
        # Keep main thread alive
        try:
            while self.running:
                time.sleep(1)
                
                # Check if any thread has died
                for i, thread in enumerate(self.threads):
                    if not thread.is_alive():
                        logger.error(f"Thread {i} died unexpectedly!")
        except KeyboardInterrupt:
            logger.info("Keyboard interrupt received")
            self.stop_all()


if __name__ == "__main__":
    # Configure logging
    log_format = '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    logging.basicConfig(
        level=logging.INFO,
        format=log_format,
        handlers=[
            logging.FileHandler('/var/log/vpn/background_services.log'),
            logging.StreamHandler()
        ]
    )
    
    logger.info("="*60)
    logger.info("SecureVPN v3 Background Services")
    logger.info("="*60)
    
    # Create and run coordinator
    coordinator = BackgroundServices()
    
    try:
        coordinator.run_forever()
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        sys.exit(1)
