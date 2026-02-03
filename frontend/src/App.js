import { useState, useEffect } from 'react';
import '@/App.css';
import { BrowserRouter, Routes, Route, Link } from 'react-router-dom';
import axios from 'axios';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

// Dashboard Component
const Dashboard = () => {
  const [stats, setStats] = useState(null);
  const [serverStatus, setServerStatus] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetchDashboardData();
  }, []);

  const fetchDashboardData = async () => {
    try {
      const [statsRes, statusRes] = await Promise.all([
        axios.get(`${API}/stats`),
        axios.get(`${API}/server/status`)
      ]);
      setStats(statsRes.data);
      setServerStatus(statusRes.data);
    } catch (error) {
      console.error('Error fetching dashboard data:', error);
    } finally {
      setLoading(false);
    }
  };

  const formatBytes = (bytes) => {
    if (bytes === 0) return '0 Bytes';
    const k = 1024;
    const sizes = ['Bytes', 'KB', 'MB', 'GB', 'TB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return Math.round((bytes / Math.pow(k, i)) * 100) / 100 + ' ' + sizes[i];
  };

  if (loading) {
    return <div className="loading" data-testid="dashboard-loading">Loading dashboard...</div>;
  }

  return (
    <div className="dashboard" data-testid="dashboard">
      <h1>SecureVPN Dashboard</h1>
      
      {/* Server Status */}
      <div className="status-card" data-testid="server-status-card">
        <h2>Server Status</h2>
        <div className="status-indicator">
          <span className={`status-dot ${serverStatus?.status === 'running' ? 'active' : 'inactive'}`}></span>
          <span data-testid="server-status-text">
            {serverStatus?.status === 'running' ? 'Running' : 'Not Configured'}
          </span>
        </div>
        {serverStatus?.status !== 'running' && (
          <p className="status-message" data-testid="setup-message">
            Run setup script: <code>sudo bash backend/setup_wireguard_server.sh</code>
          </p>
        )}
      </div>

      {/* Statistics */}
      {stats && (
        <div className="stats-grid">
          <div className="stat-card" data-testid="total-clients-card">
            <h3>Total Clients</h3>
            <p className="stat-value" data-testid="total-clients-value">{stats.total_clients}</p>
          </div>
          <div className="stat-card" data-testid="active-clients-card">
            <h3>Active Clients</h3>
            <p className="stat-value active" data-testid="active-clients-value">{stats.active_clients}</p>
          </div>
          <div className="stat-card" data-testid="revoked-clients-card">
            <h3>Revoked Clients</h3>
            <p className="stat-value revoked" data-testid="revoked-clients-value">{stats.revoked_clients}</p>
          </div>
          <div className="stat-card" data-testid="bandwidth-rx-card">
            <h3>Total Download</h3>
            <p className="stat-value" data-testid="bandwidth-rx-value">{formatBytes(stats.total_bandwidth_rx)}</p>
          </div>
          <div className="stat-card" data-testid="bandwidth-tx-card">
            <h3>Total Upload</h3>
            <p className="stat-value" data-testid="bandwidth-tx-value">{formatBytes(stats.total_bandwidth_tx)}</p>
          </div>
        </div>
      )}
    </div>
  );
};

// Clients List Component
const ClientsList = () => {
  const [clients, setClients] = useState([]);
  const [loading, setLoading] = useState(true);
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [formData, setFormData] = useState({ name: '', email: '', notes: '' });
  const [selectedConfig, setSelectedConfig] = useState(null);

  useEffect(() => {
    fetchClients();
  }, []);

  const fetchClients = async () => {
    try {
      const response = await axios.get(`${API}/clients`);
      setClients(response.data);
    } catch (error) {
      console.error('Error fetching clients:', error);
    } finally {
      setLoading(false);
    }
  };

  const handleCreateClient = async (e) => {
    e.preventDefault();
    try {
      await axios.post(`${API}/clients`, formData);
      setFormData({ name: '', email: '', notes: '' });
      setShowCreateForm(false);
      fetchClients();
      alert('Client created successfully!');
    } catch (error) {
      console.error('Error creating client:', error);
      alert('Error creating client: ' + (error.response?.data?.detail || error.message));
    }
  };

  const handleGetConfig = async (clientId, clientName) => {
    try {
      const response = await axios.get(`${API}/clients/${clientId}/config`);
      setSelectedConfig({ name: clientName, config: response.data.config });
    } catch (error) {
      console.error('Error fetching config:', error);
      alert('Error fetching config: ' + (error.response?.data?.detail || error.message));
    }
  };

  const handleRevokeClient = async (clientId, clientName) => {
    if (!window.confirm(`Are you sure you want to revoke ${clientName}?`)) return;
    
    try {
      await axios.delete(`${API}/clients/${clientId}`);
      fetchClients();
      alert('Client revoked successfully!');
    } catch (error) {
      console.error('Error revoking client:', error);
      alert('Error revoking client: ' + (error.response?.data?.detail || error.message));
    }
  };

  const downloadConfig = (clientName, config) => {
    const blob = new Blob([config], { type: 'text/plain' });
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${clientName}.conf`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    window.URL.revokeObjectURL(url);
  };

  if (loading) {
    return <div className="loading" data-testid="clients-loading">Loading clients...</div>;
  }

  return (
    <div className="clients-page" data-testid="clients-page">
      <div className="page-header">
        <h1>VPN Clients</h1>
        <button 
          className="btn btn-primary" 
          onClick={() => setShowCreateForm(!showCreateForm)}
          data-testid="create-client-button"
        >
          {showCreateForm ? 'Cancel' : 'Create Client'}
        </button>
      </div>

      {/* Create Form */}
      {showCreateForm && (
        <div className="create-form-card" data-testid="create-client-form">
          <h2>Create New Client</h2>
          <form onSubmit={handleCreateClient}>
            <div className="form-group">
              <label htmlFor="name">Client Name *</label>
              <input
                id="name"
                type="text"
                value={formData.name}
                onChange={(e) => setFormData({ ...formData, name: e.target.value })}
                required
                placeholder="john-laptop"
                data-testid="client-name-input"
              />
            </div>
            <div className="form-group">
              <label htmlFor="email">Email</label>
              <input
                id="email"
                type="email"
                value={formData.email}
                onChange={(e) => setFormData({ ...formData, email: e.target.value })}
                placeholder="john@example.com"
                data-testid="client-email-input"
              />
            </div>
            <div className="form-group">
              <label htmlFor="notes">Notes</label>
              <textarea
                id="notes"
                value={formData.notes}
                onChange={(e) => setFormData({ ...formData, notes: e.target.value })}
                placeholder="Additional notes about this client"
                data-testid="client-notes-input"
              />
            </div>
            <button type="submit" className="btn btn-primary" data-testid="submit-create-client">Create Client</button>
          </form>
        </div>
      )}

      {/* Config Modal */}
      {selectedConfig && (
        <div className="modal-overlay" onClick={() => setSelectedConfig(null)} data-testid="config-modal">
          <div className="modal-content" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <h2>Configuration: {selectedConfig.name}</h2>
              <button className="modal-close" onClick={() => setSelectedConfig(null)} data-testid="close-modal-button">×</button>
            </div>
            <div className="modal-body">
              <pre data-testid="config-content">{selectedConfig.config}</pre>
              <button 
                className="btn btn-primary" 
                onClick={() => downloadConfig(selectedConfig.name, selectedConfig.config)}
                data-testid="download-config-button"
              >
                Download Configuration
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Clients Table */}
      <div className="clients-table-container">
        {clients.length === 0 ? (
          <p className="no-clients" data-testid="no-clients-message">No clients yet. Create your first client!</p>
        ) : (
          <table className="clients-table" data-testid="clients-table">
            <thead>
              <tr>
                <th>Name</th>
                <th>VPN IP</th>
                <th>Email</th>
                <th>Status</th>
                <th>Created</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {clients.map((client) => (
                <tr key={client.id} data-testid={`client-row-${client.id}`}>
                  <td data-testid={`client-name-${client.id}`}>{client.name}</td>
                  <td data-testid={`client-ip-${client.id}`}>{client.vpn_ip}</td>
                  <td data-testid={`client-email-${client.id}`}>{client.email || '-'}</td>
                  <td>
                    <span className={`status-badge ${client.is_active ? 'active' : 'revoked'}`} data-testid={`client-status-${client.id}`}>
                      {client.is_active ? 'Active' : 'Revoked'}
                    </span>
                  </td>
                  <td data-testid={`client-created-${client.id}`}>{new Date(client.created_at).toLocaleDateString()}</td>
                  <td>
                    <div className="action-buttons">
                      <button 
                        className="btn btn-small btn-secondary" 
                        onClick={() => handleGetConfig(client.id, client.name)}
                        data-testid={`get-config-button-${client.id}`}
                      >
                        Get Config
                      </button>
                      {client.is_active && (
                        <button 
                          className="btn btn-small btn-danger" 
                          onClick={() => handleRevokeClient(client.id, client.name)}
                          data-testid={`revoke-button-${client.id}`}
                        >
                          Revoke
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
};

// Main App Component
function App() {
  return (
    <div className="App" data-testid="app">
      <BrowserRouter>
        <nav className="navbar" data-testid="navbar">
          <div className="nav-brand">
            <h1>SecureVPN</h1>
            <span className="nav-subtitle">WireGuard Control Plane</span>
          </div>
          <div className="nav-links">
            <Link to="/" data-testid="nav-dashboard">Dashboard</Link>
            <Link to="/clients" data-testid="nav-clients">Clients</Link>
          </div>
        </nav>
        
        <main className="main-content">
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/clients" element={<ClientsList />} />
          </Routes>
        </main>
      </BrowserRouter>
    </div>
  );
}

export default App;
