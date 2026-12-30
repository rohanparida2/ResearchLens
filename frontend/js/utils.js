/**
 * ResearchLens — Utility Functions
 */

// ---- Toast Notifications ----
function showToast(message, type = 'info', duration = 4000) {
  let container = document.getElementById('toast-container');
  if (!container) {
    container = document.createElement('div');
    container.id = 'toast-container';
    container.className = 'toast-container';
    document.body.appendChild(container);
  }

  const icons = { success: '✓', error: '✕', info: 'ℹ', warning: '⚠' };
  const toast = document.createElement('div');
  toast.className = `toast ${type}`;
  toast.innerHTML = `
    <span style="font-size:1.1rem;font-weight:700">${icons[type] || 'ℹ'}</span>
    <span style="flex:1">${escapeHtml(message)}</span>
    <button onclick="this.parentElement.remove()" style="background:none;border:none;cursor:pointer;color:#64748b;padding:0 0.25rem;">✕</button>
  `;
  container.appendChild(toast);
  setTimeout(() => toast.remove(), duration);
}

// ---- Loading Overlay ----
function showLoading(message = 'Loading...') {
  let overlay = document.getElementById('loading-overlay');
  if (!overlay) {
    overlay = document.createElement('div');
    overlay.id = 'loading-overlay';
    overlay.className = 'loading-overlay';
    overlay.innerHTML = `<div class="spinner spinner-lg"></div><p id="loading-msg"></p>`;
    document.body.appendChild(overlay);
  }
  document.getElementById('loading-msg').textContent = message;
  overlay.style.display = 'flex';
}

function hideLoading() {
  const overlay = document.getElementById('loading-overlay');
  if (overlay) overlay.style.display = 'none';
}

// ---- Auth Guard ----
function requireAuth() {
  if (!window.api.getToken()) {
    window.location.href = '/pages/login.html';
    return false;
  }
  return true;
}

// ---- HTML Escape ----
function escapeHtml(str) {
  if (!str) return '';
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

// ---- Format date ----
function formatDate(isoString) {
  if (!isoString) return '—';
  return new Date(isoString).toLocaleDateString('en-US', {
    year: 'numeric', month: 'short', day: 'numeric'
  });
}

function formatDateTime(isoString) {
  if (!isoString) return '—';
  return new Date(isoString).toLocaleString('en-US', {
    year: 'numeric', month: 'short', day: 'numeric',
    hour: '2-digit', minute: '2-digit'
  });
}

// ---- Format file size ----
function formatFileSize(mb) {
  if (!mb) return '—';
  if (mb < 1) return `${Math.round(mb * 1024)} KB`;
  return `${mb.toFixed(1)} MB`;
}

// ---- Status Badge ----
function statusBadge(status) {
  const map = {
    uploaded: ['muted', 'Uploaded'],
    processing: ['warning', '⏳ Processing'],
    analyzed: ['success', '✓ Analyzed'],
    error: ['danger', '✕ Error'],
  };
  const [type, label] = map[status] || ['muted', status];
  return `<span class="badge badge-${type}">${label}</span>`;
}

// ---- Tabs ----
function initTabs(containerSelector) {
  const container = typeof containerSelector === 'string'
    ? document.querySelector(containerSelector)
    : containerSelector;
  if (!container) return;

  const buttons = container.querySelectorAll('.tab-btn');
  buttons.forEach(btn => {
    btn.addEventListener('click', () => {
      const target = btn.dataset.tab;
      buttons.forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      container.querySelectorAll('.tab-panel').forEach(p => p.classList.remove('active'));
      const panel = container.querySelector(`[data-panel="${target}"]`);
      if (panel) panel.classList.add('active');
    });
  });

  // Activate first tab
  if (buttons.length > 0) buttons[0].click();
}

// ---- Modal ----
function openModal(id) {
  const overlay = document.getElementById(id);
  if (overlay) overlay.classList.remove('hidden');
}

function closeModal(id) {
  const overlay = document.getElementById(id);
  if (overlay) overlay.classList.add('hidden');
}

// Close modal on overlay click
document.addEventListener('click', e => {
  if (e.target.classList.contains('modal-overlay')) {
    e.target.classList.add('hidden');
  }
});

// ---- Poll document status ----
async function pollDocumentStatus(docId, onComplete, intervalMs = 3000) {
  const interval = setInterval(async () => {
    try {
      const data = await window.api.getDocumentStatus(docId);
      if (data.status === 'analyzed' || data.status === 'error') {
        clearInterval(interval);
        onComplete(data);
      }
    } catch (e) {
      clearInterval(interval);
    }
  }, intervalMs);
  return interval;
}

// ---- Debounce ----
function debounce(fn, delay = 300) {
  let timer;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), delay);
  };
}

// ---- Truncate text ----
function truncate(str, maxLen = 150) {
  if (!str) return '';
  return str.length > maxLen ? str.substring(0, maxLen) + '...' : str;
}

// ---- Render user initials avatar ----
function userInitials(name) {
  if (!name) return 'U';
  const parts = name.trim().split(' ');
  if (parts.length >= 2) return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
  return name[0].toUpperCase();
}

// ---- Populate navbar user info ----
async function initNavUser() {
  try {
    const user = await window.api.getMe();
    const navUser = document.getElementById('nav-user');
    if (navUser) {
      navUser.textContent = userInitials(user.full_name || user.username);
      navUser.title = user.full_name || user.username;
    }
    const navUsername = document.getElementById('nav-username');
    if (navUsername) navUsername.textContent = user.full_name || user.username;
    return user;
  } catch (e) {
    window.api.logout();
    window.location.href = '/pages/login.html';
  }
}

// ---- Export blob as file ----
function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

// ---- Create chart wrappers using Chart.js ----
function createBarChart(canvasId, labels, data, label, color = '#1a56db') {
  const ctx = document.getElementById(canvasId);
  if (!ctx) return;
  if (ctx._chart) ctx._chart.destroy();
  ctx._chart = new Chart(ctx, {
    type: 'bar',
    data: {
      labels,
      datasets: [{ label, data, backgroundColor: color + 'cc', borderColor: color, borderWidth: 1.5, borderRadius: 4 }]
    },
    options: {
      responsive: true,
      plugins: { legend: { display: false } },
      scales: { y: { beginAtZero: true, ticks: { precision: 0 } } }
    }
  });
  return ctx._chart;
}

function createDoughnutChart(canvasId, labels, data, colors) {
  const ctx = document.getElementById(canvasId);
  if (!ctx) return;
  if (ctx._chart) ctx._chart.destroy();
  const defaultColors = ['#1a56db','#7c3aed','#0ea5e9','#16a34a','#d97706','#dc2626','#64748b'];
  ctx._chart = new Chart(ctx, {
    type: 'doughnut',
    data: {
      labels,
      datasets: [{
        data,
        backgroundColor: colors || defaultColors.slice(0, data.length),
        borderWidth: 2,
        borderColor: '#fff'
      }]
    },
    options: {
      responsive: true,
      plugins: {
        legend: { position: 'bottom', labels: { boxWidth: 12, font: { size: 11 } } }
      },
      cutout: '60%'
    }
  });
  return ctx._chart;
}

function createLineChart(canvasId, labels, data, label, color = '#1a56db') {
  const ctx = document.getElementById(canvasId);
  if (!ctx) return;
  if (ctx._chart) ctx._chart.destroy();
  ctx._chart = new Chart(ctx, {
    type: 'line',
    data: {
      labels,
      datasets: [{
        label,
        data,
        borderColor: color,
        backgroundColor: color + '22',
        tension: 0.35,
        fill: true,
        pointRadius: 3,
        pointBackgroundColor: color
      }]
    },
    options: {
      responsive: true,
      plugins: { legend: { display: false } },
      scales: { y: { beginAtZero: true, ticks: { precision: 0 } } }
    }
  });
  return ctx._chart;
}
