from pydantic import BaseModel, Field, ConfigDict
from typing import Optional, List
from datetime import datetime, timezone
import uuid

class VPNClient(BaseModel):
    """VPN Client metadata stored in MongoDB"""
    model_config = ConfigDict(extra="ignore")
    
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str = Field(description="Client identifier/name")
    email: Optional[str] = Field(default=None, description="Client email")
    
    # WireGuard keys
    public_key: str = Field(description="Client's WireGuard public key")
    private_key: str = Field(description="Client's WireGuard private key (encrypted in production)")
    preshared_key: Optional[str] = Field(default=None, description="Preshared key for additional security")
    
    # Network configuration
    vpn_ip: str = Field(description="Assigned VPN IP address")
    
    # V3: Enhanced configuration
    mtu: Optional[int] = Field(default=None, description="Configured MTU for this client")
    custom_port: Optional[int] = Field(default=None, description="Custom WireGuard port for this client")
    
    # Metadata
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    last_handshake: Optional[datetime] = Field(default=None, description="Last successful handshake")
    is_active: bool = Field(default=True, description="Client is active and can connect")
    revoked_at: Optional[datetime] = Field(default=None, description="When client was revoked")
    
    # Connection statistics (metadata only)
    total_rx_bytes: int = Field(default=0, description="Total bytes received")
    total_tx_bytes: int = Field(default=0, description="Total bytes transmitted")
    connection_count: int = Field(default=0, description="Number of connections")
    
    # V3: Health status
    health_status: Optional[str] = Field(default=None, description="Current health status: healthy, warning, critical, disconnected")
    last_health_check: Optional[datetime] = Field(default=None, description="Last health check timestamp")
    
    # Notes
    notes: Optional[str] = Field(default=None, description="Admin notes about this client")

class VPNClientCreate(BaseModel):
    """Request model for creating a new VPN client"""
    name: str = Field(description="Client identifier/name")
    email: Optional[str] = Field(default=None, description="Client email")
    notes: Optional[str] = Field(default=None, description="Admin notes")

class VPNClientResponse(BaseModel):
    """Response model for VPN client (without sensitive keys)"""
    model_config = ConfigDict(extra="ignore")
    
    id: str
    name: str
    email: Optional[str]
    vpn_ip: str
    created_at: datetime
    last_handshake: Optional[datetime]
    is_active: bool
    revoked_at: Optional[datetime]
    total_rx_bytes: int
    total_tx_bytes: int
    connection_count: int
    notes: Optional[str]
    
    # V3: Enhanced fields
    mtu: Optional[int] = None
    custom_port: Optional[int] = None
    health_status: Optional[str] = None
    last_health_check: Optional[datetime] = None

class ConnectionLog(BaseModel):
    """Connection event log (metadata only - no payload inspection)"""
    model_config = ConfigDict(extra="ignore")
    
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    client_id: str = Field(description="VPN Client ID")
    event_type: str = Field(description="connect, disconnect, handshake")
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    client_ip: Optional[str] = Field(default=None, description="Client's real IP address")
    bytes_transferred: Optional[int] = Field(default=None, description="Bytes in this session")

class ServerStats(BaseModel):
    """Server statistics"""
    total_clients: int
    active_clients: int
    revoked_clients: int
    total_bandwidth_rx: int
    total_bandwidth_tx: int
    server_uptime: Optional[str] = None


# V3: New models for hardening enhancements

class PeerHealthStatus(BaseModel):
    """Health status for a peer - V3 Enhancement"""
    public_key: str
    vpn_ip: Optional[str] = None
    health_status: str  # 'healthy', 'warning', 'critical', 'disconnected'
    handshake_age_seconds: Optional[int] = None
    handshake_age_status: str  # 'fresh', 'stale', 'expired', 'never'
    traffic_status: str  # 'active', 'idle'
    total_rx_bytes: int = 0
    total_tx_bytes: int = 0
    last_seen: Optional[datetime] = None
    issues: List[str] = Field(default_factory=list)
    last_checked: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class IPPoolStatus(BaseModel):
    """IP pool allocation status - V3 Enhancement"""
    total_ips: int
    allocated_ips: int
    available_ips: int
    utilization_percent: float
    reserved_ips: List[str] = Field(default_factory=list)

class MTURecommendation(BaseModel):
    """MTU recommendation - V3 Enhancement"""
    interface_mtu: int
    path_mtu: int
    wireguard_overhead: int
    recommended_mtu: int
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class PortConfig(BaseModel):
    """Port configuration - V3 Enhancement"""
    port: int
    randomized: bool = False
    port_range_start: Optional[int] = None
    port_range_end: Optional[int] = None

