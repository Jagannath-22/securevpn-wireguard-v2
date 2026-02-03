from fastapi import FastAPI, APIRouter, HTTPException
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional
import uuid
from datetime import datetime, timezone

# Import VPN models and manager
from models import (
    VPNClient, VPNClientCreate, VPNClientResponse, 
    ConnectionLog, ServerStats
)
from wireguard_manager import WireGuardManager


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

wg_manager = WireGuardManager(
    server_endpoint=SERVER_ENDPOINT,
    server_port=SERVER_PORT,
    vpn_network=VPN_NETWORK
)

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
        
        # Allocate IP
        vpn_ip = wg_manager.allocate_ip(existing_ips)
        
        # Create client object
        vpn_client = VPNClient(
            name=client_data.name,
            email=client_data.email,
            public_key=keypair['public_key'],
            private_key=keypair['private_key'],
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
        
        # Generate client configuration
        config_content = wg_manager.generate_client_config(
            client_private_key=client['private_key'],
            client_ip=client['vpn_ip'],
            server_public_key=server_pubkey,
            preshared_key=client.get('preshared_key')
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