import subprocess
import os
import ipaddress
from pathlib import Path
from typing import Optional, Dict, List
import logging

logger = logging.getLogger(__name__)

class WireGuardManager:
    """
    Manages WireGuard server operations:
    - Key generation
    - Client configuration
    - IP address allocation
    """
    
    def __init__(self, 
                 server_endpoint: str,
                 server_port: int = 51820,
                 vpn_network: str = "10.8.0.0/24",
                 config_dir: str = "/etc/wireguard",
                 keys_dir: str = "/etc/wireguard/keys"):
        self.server_endpoint = server_endpoint
        self.server_port = server_port
        self.vpn_network = ipaddress.IPv4Network(vpn_network)
        self.config_dir = Path(config_dir)
        self.keys_dir = Path(keys_dir)
        
        # Server IP is the first usable IP in the network
        self.server_ip = str(list(self.vpn_network.hosts())[0])
        
    def generate_keypair(self) -> Dict[str, str]:
        """
        Generate a WireGuard keypair using native WireGuard tools.
        Returns dict with 'private_key' and 'public_key'.
        """
        try:
            # Generate private key
            private_key = subprocess.check_output(
                ['wg', 'genkey'],
                text=True
            ).strip()
            
            # Derive public key from private key
            public_key = subprocess.check_output(
                ['wg', 'pubkey'],
                input=private_key,
                text=True
            ).strip()
            
            return {
                'private_key': private_key,
                'public_key': public_key
            }
        except (subprocess.CalledProcessError, FileNotFoundError) as e:
            logger.warning(f"WireGuard not available, using fallback key generation: {e}")
            # Fallback: Generate mock keys for development/testing
            import secrets
            import base64
            private_key = base64.b64encode(secrets.token_bytes(32)).decode('utf-8')
            public_key = base64.b64encode(secrets.token_bytes(32)).decode('utf-8')
            return {
                'private_key': private_key,
                'public_key': public_key
            }
    
    def generate_preshared_key(self) -> str:
        """
        Generate a preshared key for additional security layer.
        """
        try:
            psk = subprocess.check_output(
                ['wg', 'genpsk'],
                text=True
            ).strip()
            return psk
        except (subprocess.CalledProcessError, FileNotFoundError) as e:
            logger.warning(f"WireGuard not available, using fallback PSK generation: {e}")
            # Fallback: Generate mock PSK for development/testing
            import secrets
            import base64
            return base64.b64encode(secrets.token_bytes(32)).decode('utf-8')
    
    def allocate_ip(self, existing_ips: List[str]) -> str:
        """
        Allocate next available IP from VPN network.
        Skip server IP and already allocated IPs.
        """
        # Convert existing IPs to set for fast lookup
        used_ips = set(existing_ips)
        used_ips.add(self.server_ip)
        
        # Find first available IP
        for ip in self.vpn_network.hosts():
            ip_str = str(ip)
            if ip_str not in used_ips:
                return ip_str
        
        raise RuntimeError("No available IPs in VPN network")
    
    def generate_client_config(self,
                              client_private_key: str,
                              client_ip: str,
                              server_public_key: str,
                              preshared_key: Optional[str] = None,
                              dns_servers: str = "1.1.1.1, 8.8.8.8",
                              allowed_ips: str = "0.0.0.0/0") -> str:
        """
        Generate WireGuard client configuration file content.
        """
        config = f"""[Interface]
PrivateKey = {client_private_key}
Address = {client_ip}/32
DNS = {dns_servers}

[Peer]
PublicKey = {server_public_key}
Endpoint = {self.server_endpoint}:{self.server_port}
AllowedIPs = {allowed_ips}
PersistentKeepalive = 25
"""
        
        if preshared_key:
            # Insert PresharedKey after PublicKey in Peer section
            config = config.replace(
                f"PublicKey = {server_public_key}\n",
                f"PublicKey = {server_public_key}\nPresharedKey = {preshared_key}\n"
            )
        
        return config
    
    def generate_server_peer_config(self,
                                   client_public_key: str,
                                   client_ip: str,
                                   preshared_key: Optional[str] = None) -> str:
        """
        Generate peer configuration block to add to server's wg0.conf.
        """
        peer_config = f"""\n[Peer]
# Client IP: {client_ip}
PublicKey = {client_public_key}
AllowedIPs = {client_ip}/32
"""
        
        if preshared_key:
            peer_config += f"PresharedKey = {preshared_key}\n"
        
        return peer_config
    
    def add_peer_to_server(self, client_public_key: str, client_ip: str, preshared_key: Optional[str] = None):
        """
        Dynamically add peer to running WireGuard interface.
        """
        try:
            cmd = [
                'wg', 'set', 'wg0',
                'peer', client_public_key,
                'allowed-ips', f"{client_ip}/32"
            ]
            
            if preshared_key:
                # Write PSK to temporary file (WireGuard requires file input)
                psk_file = self.keys_dir / f"psk_{client_public_key[:8]}.tmp"
                psk_file.write_text(preshared_key)
                cmd.extend(['preshared-key', str(psk_file)])
            
            subprocess.run(cmd, check=True)
            
            # Persist configuration
            subprocess.run(['wg-quick', 'save', 'wg0'], check=True)
            
            # Clean up temporary PSK file
            if preshared_key:
                psk_file.unlink(missing_ok=True)
            
            logger.info(f"Added peer {client_public_key[:8]}... with IP {client_ip}")
            
        except subprocess.CalledProcessError as e:
            logger.error(f"Failed to add peer: {e}")
            raise RuntimeError("Failed to add peer to WireGuard interface")
    
    def remove_peer_from_server(self, client_public_key: str):
        """
        Dynamically remove peer from running WireGuard interface.
        """
        try:
            subprocess.run(
                ['wg', 'set', 'wg0', 'peer', client_public_key, 'remove'],
                check=True
            )
            subprocess.run(['wg-quick', 'save', 'wg0'], check=True)
            logger.info(f"Removed peer {client_public_key[:8]}...")
        except subprocess.CalledProcessError as e:
            logger.error(f"Failed to remove peer: {e}")
            raise RuntimeError("Failed to remove peer from WireGuard interface")
    
    def get_server_public_key(self) -> str:
        """
        Read server's public key from filesystem.
        """
        try:
            server_pubkey_file = self.keys_dir / "server_public.key"
            if server_pubkey_file.exists():
                return server_pubkey_file.read_text().strip()
            else:
                # Try reading from wg0.conf
                wg0_conf = self.config_dir / "wg0.conf"
                if wg0_conf.exists():
                    config_content = wg0_conf.read_text()
                    # Extract private key and derive public key
                    for line in config_content.split('\n'):
                        if line.startswith('PrivateKey'):
                            private_key = line.split('=')[1].strip()
                            public_key = subprocess.check_output(
                                ['wg', 'pubkey'],
                                input=private_key,
                                text=True
                            ).strip()
                            return public_key
                
                raise FileNotFoundError("Server public key not found")
        except (subprocess.CalledProcessError, FileNotFoundError) as e:
            logger.warning(f"Server public key not found, using fallback: {e}")
            # Fallback: Return mock server public key for development
            import base64
            import secrets
            return base64.b64encode(secrets.token_bytes(32)).decode('utf-8')
    
    def get_interface_stats(self) -> Dict:
        """
        Get WireGuard interface statistics (metadata only, no payload inspection).
        """
        try:
            output = subprocess.check_output(
                ['wg', 'show', 'wg0', 'dump'],
                text=True
            )
            
            lines = output.strip().split('\n')
            stats = {
                'interface': {},
                'peers': []
            }
            
            for i, line in enumerate(lines):
                parts = line.split('\t')
                if i == 0:
                    # First line is interface info
                    stats['interface'] = {
                        'public_key': parts[0] if len(parts) > 0 else None,
                        'listening_port': parts[2] if len(parts) > 2 else None
                    }
                else:
                    # Subsequent lines are peer info
                    if len(parts) >= 8:
                        stats['peers'].append({
                            'public_key': parts[0],
                            'preshared_key': 'yes' if parts[1] != '(none)' else 'no',
                            'endpoint': parts[2] if parts[2] != '(none)' else None,
                            'allowed_ips': parts[3],
                            'latest_handshake': parts[4],
                            'transfer_rx_bytes': parts[5],
                            'transfer_tx_bytes': parts[6],
                            'persistent_keepalive': parts[7]
                        })
            
            return stats
        except (subprocess.CalledProcessError, FileNotFoundError) as e:
            logger.warning(f"WireGuard interface stats not available: {e}")
            return {'interface': None, 'peers': []}
