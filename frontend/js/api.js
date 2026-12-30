/**
 * ResearchLens — API Client
 * Centralized API communication layer
 */

const API_BASE = '';

class ApiClient {
  constructor() {
    this._token = localStorage.getItem('rl_token');
  }

  setToken(token) {
    this._token = token;
    if (token) localStorage.setItem('rl_token', token);
    else localStorage.removeItem('rl_token');
  }

  getToken() { return this._token; }

  _headers(extra = {}) {
    const h = { 'Content-Type': 'application/json', ...extra };
    if (this._token) h['Authorization'] = `Bearer ${this._token}`;
    return h;
  }

  async _request(method, path, body = null, isFormData = false) {
    const opts = {
      method,
      headers: isFormData
        ? (this._token ? { 'Authorization': `Bearer ${this._token}` } : {})
        : this._headers(),
    };
    if (body && !isFormData) opts.body = JSON.stringify(body);
    if (body && isFormData) opts.body = body;

    const res = await fetch(`${API_BASE}${path}`, opts);

    if (res.status === 401) {
      this.setToken(null);
      window.location.href = '/pages/login.html';
      throw new Error('Unauthorized');
    }

    let data;
    const contentType = res.headers.get('content-type');
    if (contentType && contentType.includes('application/json')) {
      data = await res.json();
    } else if (contentType && contentType.includes('application/pdf')) {
      return res; // Return raw response for file downloads
    } else {
      data = await res.text();
    }

    if (!res.ok) {
      const msg = data?.detail || data?.message || `Request failed (${res.status})`;
      throw new Error(Array.isArray(msg) ? msg.map(e => e.msg).join(', ') : msg);
    }
    return data;
  }

  get(path) { return this._request('GET', path); }
  post(path, body) { return this._request('POST', path, body); }
  put(path, body) { return this._request('PUT', path, body); }
  delete(path) { return this._request('DELETE', path); }

  async upload(path, formData) {
    return this._request('POST', path, formData, true);
  }

  // ---- Auth ----
  async login(usernameOrEmail, password) {
    const fd = new URLSearchParams();
    fd.append('username', usernameOrEmail);
    fd.append('password', password);
    const res = await fetch(`${API_BASE}/api/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: fd.toString(),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Login failed');
    this.setToken(data.access_token);
    return data;
  }

  async register(email, username, fullName, password) {
    return this.post('/api/auth/register', { email, username, full_name: fullName, password });
  }

  async getMe() { return this.get('/api/auth/me'); }
  logout() { this.setToken(null); }

  // ---- Documents ----
  async uploadDocument(file) {
    const fd = new FormData();
    fd.append('file', file);
    return this.upload('/api/documents/upload', fd);
  }

  async getDocuments(skip = 0, limit = 20, search = '') {
    const q = new URLSearchParams({ skip, limit });
    if (search) q.set('search', search);
    return this.get(`/api/documents/?${q}`);
  }

  async getDocument(id) { return this.get(`/api/documents/${id}`); }
  async getDocumentStatus(id) { return this.get(`/api/documents/${id}/status`); }
  async retryDocumentAnalysis(id) { return this.post(`/api/documents/${id}/retry`, {}); }
  async deleteDocument(id) { return this.delete(`/api/documents/${id}`); }
  async getCitations(id) { return this.get(`/api/documents/${id}/citations`); }
  async getSectionContent(docId, sectionId) {
    return this.get(`/api/documents/${docId}/sections/${sectionId}/content`);
  }

  // ---- Q&A ----
  async askQuestion(docId, question, topK = 5) {
    return this.post(`/api/qa/${docId}/ask`, { question, top_k: topK });
  }

  async getQAHistory(docId) { return this.get(`/api/qa/${docId}/history`); }

  // ---- Compare ----
  async compareDocuments(docId1, docId2) {
    return this.post('/api/compare/', { document_id_1: docId1, document_id_2: docId2 });
  }

  async getComparisonHistory() { return this.get('/api/compare/history'); }
  async getComparison(id) { return this.get(`/api/compare/${id}`); }

  // ---- Reports ----
  async generateReport(docId) { return this.post(`/api/reports/${docId}/generate`, {}); }
  async getReports() { return this.get('/api/reports/'); }

  async downloadReport(reportId) {
    const res = await fetch(`${API_BASE}/api/reports/${reportId}/download`, {
      headers: { 'Authorization': `Bearer ${this._token}` }
    });
    if (!res.ok) throw new Error('Download failed');
    return res.blob();
  }

  // ---- Dashboard ----
  async getDashboardStats() { return this.get('/api/dashboard/stats'); }
}

window.api = new ApiClient();
