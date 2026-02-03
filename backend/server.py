from fastapi import FastAPI, APIRouter, HTTPException
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional, Dict
import uuid
from datetime import datetime, timezone

# Import VPN models and manager
from models import (
    VPNClient, VPNClientCreate, VPNClientResponse, 
    ConnectionLog, ServerStats,
    PeerHealthStatus, IPPoolStatus, MTURecommendation, PortConfig  # V3: New models
)
from wireguard_manager import WireGuardManager

# V3: Import new services
from mtu_tuner import MTUTuner
from ip_scrubber import IPScrubber
from health_monitor import HealthMonitor


ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# Initialize WireGuard Manager
# In production, set SERVER_ENDPOINT to your public IP/domain
SERVER_ENDPOINT = os.environ.get('WG_SERVER_ENDPOINT', '0.0.0.0')
SERVER_PORT = int(os.environ.get('WG_SERVER_PORT', '51820'))
VPN_NETWORK = os.environ.get('VPN_NETWORK', '10.8.0.0/24')

# V3: Port randomization configuration
ENABLE_PORT_RANDOMIZATION = os.environ.get('ENABLE_PORT_RANDOMIZATION', 'false').lower() == 'true'
PORT_RANGE_START = int(os.environ.get('PORT_RANGE_START', '51820'))
PORT_RANGE_END = int(os.environ.get('PORT_RANGE_END', '51920'))

wg_manager = WireGuardManager(
    server_endpoint=SERVER_ENDPOINT,
    server_port=SERVER_PORT,
    vpn_network=VPN_NETWORK,
    enable_port_randomization=ENABLE_PORT_RANDOMIZATION,
    port_range_start=PORT_RANGE_START,
    port_range_end=PORT_RANGE_END
)

# V3: Initialize enhancement services
mtu_tuner = MTUTuner(SERVER_ENDPOINT)
ip_scrubber = IPScrubber(interface='wg0')
health_monitor = HealthMonitor(interface='wg0')

# Create the main app without a prefix
app = FastAPI(title="SecureVPN Control Plane API")

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")


# Define Models
class StatusCheck(BaseModel):
    model_config = ConfigDict(extra="ignore")  # Ignore MongoDB's _id field
    
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    client_name: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class StatusCheckCreate(BaseModel):
    client_name: str

# Add your routes to the router instead of directly to app
@api_router.get("/")
async def root():
    return {"message": "Hello World"}

@api_router.post("/status", response_model=StatusCheck)
async def create_status_check(input: StatusCheckCreate):
    status_dict = input.model_dump()
    status_obj = StatusCheck(**status_dict)
    
    # Convert to dict and serialize datetime to ISO string for MongoDB
    doc = status_obj.model_dump()
    doc['timestamp'] = doc['timestamp'].isoformat()
    
    _ = await db.status_checks.insert_one(doc)
    return status_obj

@api_router.get("/status", response_model=List[StatusCheck])
async def get_status_checks():
    # Exclude MongoDB's _id field from the query results
    status_checks = await db.status_checks.find({}, {"_id": 0}).to_list(1000)
    
    # Convert ISO string timestamps back to datetime objects
    for check in status_checks:
        if isinstance(check['timestamp'], str):
            check['timestamp'] = datetime.fromisoformat(check['timestamp'])
    
    return status_checks


# ============================================================================
# VPN CLIENT MANAGEMENT ENDPOINTS
# ============================================================================

@api_router.post("/clients", response_model=VPNClientResponse, status_code=201)
async def create_vpn_client(client_data: VPNClientCreate):
    """
    Create a new VPN client:
    1. Generate WireGuard keypair
    2. Allocate VPN IP address
    3. Store metadata in MongoDB
    4. Add peer to WireGuard server
    """
    try:
        # Check if client name already exists
        existing = await db.vpn_clients.find_one({"name": client_data.name}, {"_id": 0})
        if existing:
            raise HTTPException(status_code=400, detail="Client name already exists")
        
        # Generate WireGuard keypair
        keypair = wg_manager.generate_keypair()
        
        # Generate preshared key for additional security
        preshared_key = wg_manager.generate_preshared_key()
        
        # Get all existing IPs to allocate new one
        existing_clients = await db.vpn_clients.find({}, {"vpn_ip": 1, "_id": 0}).to_list(1000)
        existing_ips = [c['vpn_ip'] for c in existing_clients]
        
        # V3: Allocate IP with random selection for privacy
        vpn_ip = wg_manager.allocate_ip(existing_ips, prefer_random=True)
        
        # V3: Calculate optimal MTU
        try:
            mtu = mtu_tuner.get_recommended_mtu()
            logger.info(f"Calculated optimal MTU: {mtu}")
        except Exception as e:
            logger.warning(f"MTU calculation failed, using default: {e}")
            mtu = 1420  # Conservative default
        
        # V3: Get effective port (supports randomization)
        custom_port = wg_manager.get_effective_port() if ENABLE_PORT_RANDOMIZATION else None
        
        # Create client object
        vpn_client = VPNClient(
            name=client_data.name,
            email=client_data.email,
            public_key=keypair['public_key'],
            private_key=keypair['private_key'],
            preshared_key=preshared_key,
            vpn_ip=vpn_ip,
            notes=client_data.notes,
            mtu=mtu,  # V3: Store MTU
            custom_port=custom_port  # V3: Store port if randomized
        )
            preshared_key=preshared_key,
            vpn_ip=vpn_ip,
            notes=client_data.notes
        )
        
        # Store in MongoDB
        doc = vpn_client.model_dump()
        doc['created_at'] = doc['created_at'].isoformat()
        await db.vpn_clients.insert_one(doc)
        
        # Add peer to WireGuard server (if running)
        try:
            server_pubkey = wg_manager.get_server_public_key()
            wg_manager.add_peer_to_server(
                keypair['public_key'],
                vpn_ip,
                preshared_key
            )
        except Exception as e:
            logger.warning(f"Could not add peer to running server: {e}")
            # Don't fail the request - server might not be set up yet
        
        # Log connection event
        log_entry = ConnectionLog(
            client_id=vpn_client.id,
            event_type="client_created",
            timestamp=datetime.now(timezone.utc)
        )
        log_doc = log_entry.model_dump()
        log_doc['timestamp'] = log_doc['timestamp'].isoformat()
        await db.connection_logs.insert_one(log_doc)
        
        logger.info(f"Created VPN client: {client_data.name} with IP {vpn_ip}")
        
        # Return response without sensitive keys
        return VPNClientResponse(**vpn_client.model_dump())
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to create VPN client: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to create client: {str(e)}")


@api_router.get("/clients", response_model=List[VPNClientResponse])
async def list_vpn_clients(active_only: bool = False):
    """
    List all VPN clients (metadata only, no private keys).
    """
    try:
        query = {"is_active": True} if active_only else {}
        clients = await db.vpn_clients.find(query, {"_id": 0}).to_list(1000)
        
        # Convert ISO string timestamps back to datetime objects
        for client in clients:
            if isinstance(client.get('created_at'), str):
                client['created_at'] = datetime.fromisoformat(client['created_at'])
            if client.get('last_handshake') and isinstance(client['last_handshake'], str):
                client['last_handshake'] = datetime.fromisoformat(client['last_handshake'])
            if client.get('revoked_at') and isinstance(client['revoked_at'], str):
                client['revoked_at'] = datetime.fromisoformat(client['revoked_at'])
        
        return [VPNClientResponse(**client) for client in clients]
    except Exception as e:
        logger.error(f"Failed to list clients: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve clients")


@api_router.get("/clients/{client_id}", response_model=VPNClientResponse)
async def get_vpn_client(client_id: str):
    """
    Get specific VPN client details (metadata only).
    """
    try:
        client = await db.vpn_clients.find_one({"id": client_id}, {"_id": 0})
        if not client:
            raise HTTPException(status_code=404, detail="Client not found")
        
        # Convert timestamps
        if isinstance(client.get('created_at'), str):
            client['created_at'] = datetime.fromisoformat(client['created_at'])
        if client.get('last_handshake') and isinstance(client['last_handshake'], str):
            client['last_handshake'] = datetime.fromisoformat(client['last_handshake'])
        if client.get('revoked_at') and isinstance(client['revoked_at'], str):
            client['revoked_at'] = datetime.fromisoformat(client['revoked_at'])
        
        return VPNClientResponse(**client)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get client: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve client")


@api_router.get("/clients/{client_id}/config")
async def get_client_config(client_id: str):
    """
    Get WireGuard configuration file for client.
    This is what the client downloads to connect to the VPN.
    """
    try:
        # Get client from database
        client = await db.vpn_clients.find_one({"id": client_id}, {"_id": 0})
        if not client:
            raise HTTPException(status_code=404, detail="Client not found")
        
        if not client['is_active']:
            raise HTTPException(status_code=403, detail="Client has been revoked")
        
        # Get server public key
        server_pubkey = wg_manager.get_server_public_key()
        
        # V3: Generate client configuration with MTU and custom port
        config_content = wg_manager.generate_client_config(
            client_private_key=client['private_key'],
            client_ip=client['vpn_ip'],
            server_public_key=server_pubkey,
            preshared_key=client.get('preshared_key'),
            mtu=client.get('mtu'),  # V3: Use stored MTU
            custom_port=client.get('custom_port')  # V3: Use custom port if set
        )
        )
        
        logger.info(f"Client {client['name']} downloaded config")
        
        return {
            "client_id": client_id,
            "client_name": client['name'],
            "config": config_content,
            "instructions": "Save this configuration as a .conf file and import it into your WireGuard client."
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to generate config: {e}")
        raise HTTPException(status_code=500, detail="Failed to generate configuration")


@api_router.delete("/clients/{client_id}")
async def revoke_vpn_client(client_id: str):
    """
    Revoke a VPN client:
    1. Mark as inactive in database
    2. Remove peer from WireGuard server
    """
    try:
        # Get client
        client = await db.vpn_clients.find_one({"id": client_id}, {"_id": 0})
        if not client:
            raise HTTPException(status_code=404, detail="Client not found")
        
        if not client['is_active']:
            raise HTTPException(status_code=400, detail="Client already revoked")
        
        # Update database
        await db.vpn_clients.update_one(
            {"id": client_id},
            {
                "$set": {
                    "is_active": False,
                    "revoked_at": datetime.now(timezone.utc).isoformat()
                }
            }
        )
        
        # Remove from WireGuard server
        try:
            wg_manager.remove_peer_from_server(client['public_key'])
        except Exception as e:
            logger.warning(f"Could not remove peer from server: {e}")
        
        # Log event
        log_entry = ConnectionLog(
            client_id=client_id,
            event_type="client_revoked",
            timestamp=datetime.now(timezone.utc)
        )
        log_doc = log_entry.model_dump()
        log_doc['timestamp'] = log_doc['timestamp'].isoformat()
        await db.connection_logs.insert_one(log_doc)
        
        logger.info(f"Revoked VPN client: {client['name']}")
        
        return {"message": "Client revoked successfully", "client_id": client_id}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to revoke client: {e}")
        raise HTTPException(status_code=500, detail="Failed to revoke client")


@api_router.get("/stats", response_model=ServerStats)
async def get_server_stats():
    """
    Get server statistics (metadata only).
    """
    try:
        # Count clients
        total_clients = await db.vpn_clients.count_documents({})
        active_clients = await db.vpn_clients.count_documents({"is_active": True})
        revoked_clients = total_clients - active_clients
        
        # Calculate total bandwidth
        clients = await db.vpn_clients.find({}, {"_id": 0}).to_list(1000)
        total_rx = sum(c.get('total_rx_bytes', 0) for c in clients)
        total_tx = sum(c.get('total_tx_bytes', 0) for c in clients)
        
        # Get WireGuard interface stats
        wg_stats = wg_manager.get_interface_stats()
        
        return ServerStats(
            total_clients=total_clients,
            active_clients=active_clients,
            revoked_clients=revoked_clients,
            total_bandwidth_rx=total_rx,
            total_bandwidth_tx=total_tx,
            server_uptime=None  # TODO: Calculate from server start time
        )
    except Exception as e:
        logger.error(f"Failed to get stats: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve statistics")


@api_router.get("/server/status")
async def get_server_status():
    """
    Get WireGuard server status and interface information.
    """
    try:
        stats = wg_manager.get_interface_stats()
        return {
            "status": "running" if stats.get('interface') else "not_configured",
            "stats": stats
        }
    except Exception as e:
        logger.warning(f"Could not get server status: {e}")
        return {
            "status": "not_configured",
            "message": "WireGuard server not set up yet. Run setup script."
        }


# ============================================================================
# V3: HARDENING ENHANCEMENT ENDPOINTS
# ============================================================================

@api_router.get("/health/peers", response_model=Dict)
async def get_peer_health():
    """
    V3: Get health status of all peers.
    Includes handshake age, traffic status, and health alerts.
    """
    try:
        health_data = health_monitor.get_current_health()
        if health_data is None:
            # Run health check if no recent data
            health_data = health_monitor.run_once()
        
        return health_data
    except Exception as e:
        logger.error(f"Failed to get peer health: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve peer health data")


@api_router.get("/health/peer/{client_id}")
async def get_client_health(client_id: str):
    """
    V3: Get health status for a specific client.
    """
    try:
        # Get client to find public key
        client = await db.vpn_clients.find_one({"id": client_id}, {"_id": 0})
        if not client:
            raise HTTPException(status_code=404, detail="Client not found")
        
        # Get current health data
        health_data = health_monitor.get_current_health()
        if health_data is None:
            health_data = health_monitor.run_once()
        
        # Find peer in health data
        peer_health = None
        for peer in health_data.get('peers', []):
            if peer['public_key'] == client['public_key']:
                peer_health = peer
                break
        
        if peer_health is None:
            return {
                "client_id": client_id,
                "health_status": "disconnected",
                "message": "No health data available for this peer"
            }
        
        return {
            "client_id": client_id,
            "client_name": client['name'],
            "vpn_ip": client['vpn_ip'],
            **peer_health
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get client health: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve client health")


@api_router.post("/admin/scrub-ips")
async def trigger_ip_scrubbing():
    """
    V3: Manually trigger IP scrubbing operation.
    Removes endpoint IPs from WireGuard memory for privacy.
    """
    try:
        stats = ip_scrubber.run_once()
        return {
            "message": "IP scrubbing completed",
            "stats": stats
        }
    except Exception as e:
        logger.error(f"Failed to scrub IPs: {e}")
        raise HTTPException(status_code=500, detail="Failed to perform IP scrubbing")


@api_router.get("/admin/scrubber-stats")
async def get_scrubber_stats():
    """
    V3: Get IP scrubber statistics and history.
    """
    try:
        stats = ip_scrubber.get_stats_summary()
        if stats is None:
            return {
                "message": "No scrubbing history available",
                "summary": {}
            }
        return stats
    except Exception as e:
        logger.error(f"Failed to get scrubber stats: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve scrubber statistics")


@api_router.get("/admin/ip-pool")
async def get_ip_pool_status():
    """
    V3: Get IP pool allocation status.
    Shows available IPs, utilization, etc.
    """
    try:
        # Get all allocated IPs
        clients = await db.vpn_clients.find({}, {"vpn_ip": 1, "_id": 0}).to_list(1000)
        allocated_ips = [c['vpn_ip'] for c in clients]
        
        # Calculate pool status
        total_ips = wg_manager.vpn_network.num_addresses - 2  # Exclude network and broadcast
        allocated_count = len(allocated_ips)
        available_count = total_ips - allocated_count
        utilization = (allocated_count / total_ips * 100) if total_ips > 0 else 0
        
        return IPPoolStatus(
            total_ips=total_ips,
            allocated_ips=allocated_count,
            available_ips=available_count,
            utilization_percent=round(utilization, 2),
            reserved_ips=list(wg_manager.ip_pool_reserved)
        )
    except Exception as e:
        logger.error(f"Failed to get IP pool status: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve IP pool status")


@api_router.post("/admin/rotate-ip/{client_id}")
async def rotate_client_ip(client_id: str):
    """
    V3: Rotate a client's IP address.
    Allocates a new random IP for enhanced privacy.
    """
    try:
        # Get client
        client = await db.vpn_clients.find_one({"id": client_id}, {"_id": 0})
        if not client:
            raise HTTPException(status_code=404, detail="Client not found")
        
        if not client['is_active']:
            raise HTTPException(status_code=400, detail="Cannot rotate IP for revoked client")
        
        # Get all existing IPs
        all_clients = await db.vpn_clients.find({}, {"vpn_ip": 1, "_id": 0}).to_list(1000)
        existing_ips = [c['vpn_ip'] for c in all_clients]
        
        # Rotate IP
        old_ip = client['vpn_ip']
        new_ip = wg_manager.rotate_client_ip(old_ip, existing_ips)
        
        # Update database
        await db.vpn_clients.update_one(
            {"id": client_id},
            {"$set": {"vpn_ip": new_ip}}
        )
        
        # Remove old peer from server
        try:
            wg_manager.remove_peer_from_server(client['public_key'])
        except Exception as e:
            logger.warning(f"Could not remove old peer: {e}")
        
        # Add peer with new IP
        try:
            wg_manager.add_peer_to_server(
                client['public_key'],
                new_ip,
                client.get('preshared_key')
            )
        except Exception as e:
            logger.warning(f"Could not add peer with new IP: {e}")
        
        logger.info(f"Rotated IP for client {client['name']}: {old_ip} -> {new_ip}")
        
        return {
            "message": "IP rotation successful",
            "client_id": client_id,
            "old_ip": old_ip,
            "new_ip": new_ip,
            "note": "Client must download new configuration"
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to rotate IP: {e}")
        raise HTTPException(status_code=500, detail="Failed to rotate client IP")


@api_router.get("/admin/mtu-recommendation")
async def get_mtu_recommendation():
    """
    V3: Get MTU recommendation for the server.
    """
    try:
        mtu_calc = mtu_tuner.calculate_optimal_mtu()
        return MTURecommendation(
            interface_mtu=mtu_calc['interface_mtu'],
            path_mtu=mtu_calc['path_mtu'],
            wireguard_overhead=mtu_calc['wireguard_overhead'],
            recommended_mtu=mtu_calc['recommended_mtu']
        )
    except Exception as e:
        logger.error(f"Failed to calculate MTU: {e}")
        raise HTTPException(status_code=500, detail="Failed to calculate MTU recommendation")


@api_router.get("/admin/port-config")
async def get_port_configuration():
    """
    V3: Get current port configuration.
    Shows whether randomization is enabled and port range.
    """
    return PortConfig(
        port=SERVER_PORT,
        randomized=ENABLE_PORT_RANDOMIZATION,
        port_range_start=PORT_RANGE_START if ENABLE_PORT_RANDOMIZATION else None,
        port_range_end=PORT_RANGE_END if ENABLE_PORT_RANDOMIZATION else None
    )


@api_router.get("/v3/features")
async def get_v3_features():
    """
    V3: Get information about v3 hardening features.
    """
    return {
        "version": "v3",
        "features": {
            "ip_scrubbing": {
                "enabled": True,
                "description": "Periodic removal of endpoint IPs from memory",
                "interval_seconds": 300
            },
            "health_monitoring": {
                "enabled": True,
                "description": "Real-time peer health monitoring with alerts",
                "check_interval_seconds": 30,
                "stale_threshold_seconds": 180
            },
            "mtu_auto_tuning": {
                "enabled": True,
                "description": "Automatic MTU optimization for stability"
            },
            "port_randomization": {
                "enabled": ENABLE_PORT_RANDOMIZATION,
                "description": "Configurable WireGuard port randomization",
                "port_range": f"{PORT_RANGE_START}-{PORT_RANGE_END}" if ENABLE_PORT_RANDOMIZATION else None
            },
            "dynamic_ip_allocation": {
                "enabled": True,
                "description": "Random IP allocation and rotation support"
            }
        },
        "endpoints": {
            "health": "/api/health/peers",
            "ip_scrubbing": "/api/admin/scrub-ips",
            "ip_pool": "/api/admin/ip-pool",
            "ip_rotation": "/api/admin/rotate-ip/{client_id}",
            "mtu": "/api/admin/mtu-recommendation",
            "port_config": "/api/admin/port-config"
        }
    }


# Include the router in the main app
app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()