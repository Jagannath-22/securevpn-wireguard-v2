#!/usr/bin/env python3
"""
SecureVPN Admin CLI Tool

Command-line interface for managing VPN clients without needing to use the API directly.
"""

import typer
import requests
import json
from typing import Optional
from rich.console import Console
from rich.table import Table
from rich import print as rprint
import os

app = typer.Typer(help="SecureVPN Admin CLI - Manage VPN clients")
console = Console()

# Backend API URL
API_BASE = os.environ.get('BACKEND_URL', 'http://localhost:8001/api')


@app.command()
def create(
    name: str = typer.Argument(..., help="Client name/identifier"),
    email: Optional[str] = typer.Option(None, "--email", "-e", help="Client email"),
    notes: Optional[str] = typer.Option(None, "--notes", "-n", help="Admin notes")
):
    """Create a new VPN client"""
    try:
        payload = {"name": name}
        if email:
            payload["email"] = email
        if notes:
            payload["notes"] = notes
        
        response = requests.post(f"{API_BASE}/clients", json=payload)
        response.raise_for_status()
        
        data = response.json()
        console.print(f"\n✓ Client created successfully!", style="green bold")
        console.print(f"  ID: {data['id']}")
        console.print(f"  Name: {data['name']}")
        console.print(f"  VPN IP: {data['vpn_ip']}")
        console.print(f"\nTo get configuration:")
        console.print(f"  vpn-admin config {data['id']}", style="cyan")
        
    except requests.exceptions.RequestException as e:
        console.print(f"✗ Error: {e}", style="red bold")
        if hasattr(e.response, 'text'):
            console.print(f"  {e.response.text}", style="red")
        raise typer.Exit(1)


@app.command()
def list(
    active_only: bool = typer.Option(False, "--active", "-a", help="Show only active clients")
):
    """List all VPN clients"""
    try:
        params = {"active_only": active_only} if active_only else {}
        response = requests.get(f"{API_BASE}/clients", params=params)
        response.raise_for_status()
        
        clients = response.json()
        
        if not clients:
            console.print("No clients found", style="yellow")
            return
        
        table = Table(title="VPN Clients")
        table.add_column("Name", style="cyan")
        table.add_column("VPN IP", style="magenta")
        table.add_column("Email", style="green")
        table.add_column("Status", style="yellow")
        table.add_column("Created", style="blue")
        
        for client in clients:
            status = "Active" if client['is_active'] else "Revoked"
            status_style = "green" if client['is_active'] else "red"
            
            table.add_row(
                client['name'],
                client['vpn_ip'],
                client.get('email', '-'),
                f"[{status_style}]{status}[/{status_style}]",
                client['created_at'][:10]
            )
        
        console.print(table)
        console.print(f"\nTotal: {len(clients)} clients")
        
    except requests.exceptions.RequestException as e:
        console.print(f"✗ Error: {e}", style="red bold")
        raise typer.Exit(1)


@app.command()
def config(
    client_id: str = typer.Argument(..., help="Client ID"),
    output: Optional[str] = typer.Option(None, "--output", "-o", help="Save to file")
):
    """Get WireGuard configuration for a client"""
    try:
        response = requests.get(f"{API_BASE}/clients/{client_id}/config")
        response.raise_for_status()
        
        data = response.json()
        config_content = data['config']
        
        if output:
            with open(output, 'w') as f:
                f.write(config_content)
            console.print(f"✓ Configuration saved to: {output}", style="green bold")
        else:
            console.print("\n" + "="*60, style="cyan")
            console.print(f"Configuration for: {data['client_name']}", style="cyan bold")
            console.print("="*60 + "\n", style="cyan")
            console.print(config_content)
            console.print("\n" + "="*60, style="cyan")
            console.print("\nSave this to a .conf file and import into WireGuard client", style="yellow")
        
    except requests.exceptions.RequestException as e:
        console.print(f"✗ Error: {e}", style="red bold")
        if hasattr(e.response, 'text'):
            try:
                error_data = e.response.json()
                console.print(f"  {error_data.get('detail', e.response.text)}", style="red")
            except:
                console.print(f"  {e.response.text}", style="red")
        raise typer.Exit(1)


@app.command()
def info(
    client_id: str = typer.Argument(..., help="Client ID or name")
):
    """Get detailed information about a client"""
    try:
        # Try as ID first
        response = requests.get(f"{API_BASE}/clients/{client_id}")
        
        if response.status_code == 404:
            # Try searching by name
            all_clients = requests.get(f"{API_BASE}/clients").json()
            matching = [c for c in all_clients if c['name'] == client_id]
            if not matching:
                console.print(f"✗ Client not found: {client_id}", style="red bold")
                raise typer.Exit(1)
            client = matching[0]
        else:
            response.raise_for_status()
            client = response.json()
        
        console.print("\n" + "="*60, style="cyan")
        console.print("CLIENT INFORMATION", style="cyan bold")
        console.print("="*60, style="cyan")
        
        console.print(f"\nName:         {client['name']}", style="bold")
        console.print(f"ID:           {client['id']}")
        console.print(f"VPN IP:       {client['vpn_ip']}", style="magenta")
        console.print(f"Email:        {client.get('email', 'N/A')}")
        
        status = "Active ✓" if client['is_active'] else "Revoked ✗"
        status_style = "green" if client['is_active'] else "red"
        console.print(f"Status:       [{status_style}]{status}[/{status_style}]")
        
        console.print(f"\nCreated:      {client['created_at']}")
        if client.get('revoked_at'):
            console.print(f"Revoked:      {client['revoked_at']}", style="red")
        
        console.print(f"\nBandwidth:")
        console.print(f"  RX: {client['total_rx_bytes']:,} bytes")
        console.print(f"  TX: {client['total_tx_bytes']:,} bytes")
        console.print(f"  Connections: {client['connection_count']}")
        
        if client.get('notes'):
            console.print(f"\nNotes:        {client['notes']}", style="yellow")
        
        console.print("\n" + "="*60 + "\n", style="cyan")
        
    except requests.exceptions.RequestException as e:
        console.print(f"✗ Error: {e}", style="red bold")
        raise typer.Exit(1)


@app.command()
def revoke(
    client_id: str = typer.Argument(..., help="Client ID"),
    confirm: bool = typer.Option(False, "--yes", "-y", help="Skip confirmation")
):
    """Revoke a VPN client (disable access)"""
    try:
        if not confirm:
            typer.confirm(f"Are you sure you want to revoke client {client_id}?", abort=True)
        
        response = requests.delete(f"{API_BASE}/clients/{client_id}")
        response.raise_for_status()
        
        console.print(f"✓ Client revoked successfully", style="green bold")
        
    except requests.exceptions.RequestException as e:
        console.print(f"✗ Error: {e}", style="red bold")
        if hasattr(e.response, 'text'):
            try:
                error_data = e.response.json()
                console.print(f"  {error_data.get('detail', e.response.text)}", style="red")
            except:
                console.print(f"  {e.response.text}", style="red")
        raise typer.Exit(1)


@app.command()
def stats():
    """Show server statistics"""
    try:
        response = requests.get(f"{API_BASE}/stats")
        response.raise_for_status()
        
        data = response.json()
        
        console.print("\n" + "="*60, style="cyan")
        console.print("SERVER STATISTICS", style="cyan bold")
        console.print("="*60, style="cyan")
        
        console.print(f"\nClients:")
        console.print(f"  Total:     {data['total_clients']}")
        console.print(f"  Active:    [green]{data['active_clients']}[/green]")
        console.print(f"  Revoked:   [red]{data['revoked_clients']}[/red]")
        
        console.print(f"\nBandwidth (Total):")
        console.print(f"  RX: {data['total_bandwidth_rx']:,} bytes ({data['total_bandwidth_rx'] / (1024**3):.2f} GB)")
        console.print(f"  TX: {data['total_bandwidth_tx']:,} bytes ({data['total_bandwidth_tx'] / (1024**3):.2f} GB)")
        
        console.print("\n" + "="*60 + "\n", style="cyan")
        
    except requests.exceptions.RequestException as e:
        console.print(f"✗ Error: {e}", style="red bold")
        raise typer.Exit(1)


@app.command()
def status():
    """Check WireGuard server status"""
    try:
        response = requests.get(f"{API_BASE}/server/status")
        response.raise_for_status()
        
        data = response.json()
        
        console.print("\n" + "="*60, style="cyan")
        console.print("WIREGUARD SERVER STATUS", style="cyan bold")
        console.print("="*60, style="cyan")
        
        status = data.get('status', 'unknown')
        if status == 'running':
            console.print("\nStatus: [green bold]RUNNING ✓[/green bold]")
            
            stats = data.get('stats', {})
            interface = stats.get('interface', {})
            peers = stats.get('peers', [])
            
            if interface:
                console.print(f"\nInterface:")
                console.print(f"  Public Key: {interface.get('public_key', 'N/A')[:16]}...")
                console.print(f"  Port:       {interface.get('listening_port', 'N/A')}")
            
            console.print(f"\nConnected Peers: {len(peers)}")
            
        else:
            console.print(f"\nStatus: [red bold]NOT CONFIGURED[/red bold]")
            console.print("\nRun the setup script:")
            console.print("  sudo bash backend/setup_wireguard_server.sh", style="cyan")
        
        console.print("\n" + "="*60 + "\n", style="cyan")
        
    except requests.exceptions.RequestException as e:
        console.print(f"✗ Error: {e}", style="red bold")
        raise typer.Exit(1)


if __name__ == "__main__":
    app()
