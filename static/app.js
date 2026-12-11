
let currentCategory = 'All';
let mapInstance = null;
const $ = (id) => document.getElementById(id);

function toast(message) {
  const element = $('toast');
  if (!element) return;
  element.textContent = message;
  element.classList.add('show');
  window.setTimeout(() => element.classList.remove('show'), 2800);
}

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, (char) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  })[char]);
}

async function api(url, options = {}) {
  const response = await fetch(url, options);
  let payload;
  try { payload = await response.json(); } catch { payload = {}; }
  if (!response.ok) {
    const detail = payload.detail || payload.message || `Request failed (${response.status})`;
    throw new Error(detail);
  }
  return payload;
}

function showPage(page) {
  const target = $(page);
  if (!target) {
    console.error(`EcoTrack: page section "${page}" was not found.`);
    return;
  }
  document.querySelectorAll('.page').forEach((section) => section.classList.remove('active'));
  target.classList.add('active');
  document.querySelectorAll('.nav').forEach((nav) => {
    nav.classList.toggle('active', nav.dataset.page === page);
  });

  const titles = {
    overview: 'Good evening 🌿',
    explore: 'Find the right way to dispose',
    schedule: 'Stay one step ahead',
    map: 'Find a better drop-off',
    reports: 'Your community matters',
    admin: 'EcoTrack operations center'
  };

  $('pageTitle').textContent = titles[page] || 'EcoTrack';

  if (page === 'map') setTimeout(() => initMap(), 120);
  if (page === 'reports') loadReports();
  if (page === 'admin') openAdminPage();

  if (page === 'schedule') {
    loadSchedule().catch((error) => toast(error.message));
    loadPickupRequests();
  }

  window.scrollTo({ top: 0, behavior: 'instant' });
}

document.querySelectorAll('.nav').forEach((nav) => {
  nav.addEventListener('click', () => showPage(nav.dataset.page));
});

async function init() {
  try {
    const stats = await api('/api/stats');
    $('statItems').textContent = stats.items;
    $('statReports').textContent = stats.reports;
    $('statPending').textContent = stats.pending;
    $('statCats').textContent = stats.categories.length;

    const schedules = await api('/api/schedule');
    $('nextSchedule').innerHTML = schedules.slice(0, 3).map((item, index) => `
      <div class="mini-row">
        <div class="day-badge">${['DAILY', 'WED / SAT', 'MONTHLY'][index] || 'SCHEDULE'}</div>
        <div><b>${escapeHtml(item.waste_type)}</b><small>${escapeHtml(item.days)} · ${escapeHtml(item.time)}</small></div>
      </div>`).join('');

    await loadCategories();
    await loadItems();
    await loadSchedule();
    await loadReports();
  } catch (error) {
    console.error('EcoTrack initialization failed:', error);
    toast(error.message);
  }
}

async function loadCategories() {
  const categories = await api('/api/categories');
  $('categoryFilters').innerHTML = categories.map((category) => `
    <button class="filter ${category === currentCategory ? 'active' : ''}"
      onclick="setCategory('${escapeHtml(category)}')">${escapeHtml(category)}</button>`).join('');
}

function setCategory(category) {
  currentCategory = category;
  loadCategories().catch((error) => toast(error.message));
  loadItems();
}

async function loadItems() {
  try {
    const query = encodeURIComponent($('itemSearch')?.value || '');
    const category = encodeURIComponent(currentCategory);
    const data = await api(`/api/items?q=${query}&category=${category}`);

    $('itemsGrid').innerHTML = data.length ? data.map((item) => `
      <article class="item-card">
        <span class="cat">${escapeHtml(item.category)}</span>
        <h4>${escapeHtml(item.name)}</h4>
        <p>${escapeHtml(item.instructions)}</p>
        <small>ⓘ ${escapeHtml(item.note)}</small>
      </article>`).join('') : '<div class="empty">No matching items. Try another search.</div>';
  } catch (error) {
    console.error(error);
    toast(error.message);
  }
}

async function loadSchedule() {
  const data = await api('/api/schedule');

  $('scheduleGrid').innerHTML = data.map((item, index) => `
    <div class="schedule-card">
      <div class="schedule-icon">${['◉', '♧', '▣', '✿'][index] || '♻'}</div>
      <div><h3>${escapeHtml(item.waste_type)}</h3>
        <div class="days">${escapeHtml(item.days)} · ${escapeHtml(item.time)}</div>
        <p>${escapeHtml(item.details)}</p>
      </div>
    </div>`).join('');
}

async function loadReports() {
  try {
    const data = await api('/api/reports');

    $('reportsList').innerHTML = data.length ? data.map((report) => `
      <div class="report-entry"><div class="report-dot">⚑</div><div>
        <b>${escapeHtml(report.type)} <span style="color:#29945f;font-size:9px;font-weight:500">· ${escapeHtml(report.status)}</span></b>
        <p>${escapeHtml(report.description)}</p>
        <small>${escapeHtml(report.created_at)} · Ref ${escapeHtml(report.id)}</small>
      </div></div>`).join('') : '<div class="empty">No reports yet. Be the first to help your community.</div>';
  } catch (error) {
    console.error('Could not load reports:', error);
  }
}

$('reportForm').addEventListener('submit', async (event) => {
  event.preventDefault();

  try {
    const result = await api('/api/reports', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        type: $('reportType').value,
        description: $('reportDescription').value,
        lat: Number($('reportLat').value),
        lng: Number($('reportLng').value)
      })
    });

    toast(`Report submitted · ${result.id}`);
    $('reportDescription').value = '';
    await loadReports();

    const stats = await api('/api/stats');
    $('statReports').textContent = stats.reports;
    $('statPending').textContent = stats.pending;
  } catch (error) {
    toast(error.message);
  }
});

$('locateBtn').addEventListener('click', () => {
  if (!navigator.geolocation) return toast('Location is not available in this browser.');

  navigator.geolocation.getCurrentPosition((position) => {
    $('reportLat').value = position.coords.latitude.toFixed(6);
    $('reportLng').value = position.coords.longitude.toFixed(6);
    toast('Location added to report.');
  }, () => toast('Could not access location. Please enter coordinates manually.'));
});

$('photoInput').addEventListener('change', async (event) => {
  const file = event.target.files[0];
  if (!file) return;

  const box = $('photoResult');
  box.className = 'photo-result show';
  box.textContent = 'Uploading image…';

  const formData = new FormData();
  formData.append('file', file);

  try {
    const result = await api('/api/classify', { method: 'POST', body: formData });

    box.innerHTML = `<b>Photo received</b><p>${escapeHtml(result.message)}</p>
      ${result.image_url ? `<img src="${escapeHtml(result.image_url)}" alt="Uploaded waste item" style="max-width:110px;max-height:90px;border-radius:8px;margin:5px 0">` : ''}
      <p>Suggested next step: search for the item by name below.</p>`;
  } catch (error) {
    box.textContent = error.message;
  }
});

async function initMap() {
  const mapElement = $('mapView');

  if (mapInstance) {
    mapInstance.invalidateSize();
    return;
  }

  if (!window.L) {
    mapElement.innerHTML = 'Map library unavailable. Check your internet connection.';
    return;
  }

  try {
    mapInstance = L.map('mapView').setView([26.5900, 74.8600], 13);

    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '© OpenStreetMap contributors'
    }).addTo(mapInstance);

    const points = await api('/api/dropoffs');

    points.forEach((point) => {
      L.marker([point.lat, point.lng]).addTo(mapInstance)
        .bindPopup(`<b>${escapeHtml(point.name)}</b><br>${escapeHtml(point.type)}<br><small>${escapeHtml(point.note)}</small>`);
    });

    $('dropoffList').innerHTML = points.map((point) => `
      <div class="dropoff"><b>${escapeHtml(point.name)}</b>
        <small>${escapeHtml(point.type)}</small><small>${escapeHtml(point.note)}</small>
      </div>`).join('');
  } catch (error) {
    console.error('Map could not load:', error);
    mapElement.innerHTML = `Map could not load: ${escapeHtml(error.message)}`;
  }
}

/* Pickup scheduler */
function setPickupDateMinimum() {
  const dateInput = $('pickupDate');
  if (!dateInput) return;

  const today = new Date();
  const localDate = new Date(today.getTime() - today.getTimezoneOffset() * 60000)
    .toISOString().slice(0, 10);

  dateInput.min = localDate;
}

setPickupDateMinimum();

$('pickupForm').addEventListener('submit', async (event) => {
  event.preventDefault();

  const confirmation = $('pickupConfirmation');
  confirmation.className = 'pickup-confirmation';
  confirmation.textContent = 'Submitting your demo request…';

  try {
    const result = await api('/api/pickup-requests', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        waste_type: $('pickupWasteType').value,
        preferred_date: $('pickupDate').value,
        address: $('pickupAddress').value.trim(),
        contact: $('pickupContact').value.trim(),
        notes: $('pickupNotes').value.trim()
      })
    });

    const requestId = result.request_id || result.id;

    confirmation.className = 'pickup-confirmation success';
    confirmation.innerHTML = `Request created successfully. Your tracking ID is <strong>${escapeHtml(requestId)}</strong>. Status: ${escapeHtml(result.status || 'Requested')}.`;

    $('trackRequestId').value = requestId;
    $('pickupForm').reset();
    setPickupDateMinimum();

    await loadPickupRequests();
    await trackPickupRequest();

    toast(`Pickup request created · ${requestId}`);
  } catch (error) {
    confirmation.className = 'pickup-confirmation error';
    confirmation.textContent = error.message;
  }
});

async function trackPickupRequest() {
  const requestId = $('trackRequestId').value.trim().toUpperCase();
  const resultBox = $('pickupTrackingResult');

  if (!requestId) {
    resultBox.textContent = 'Enter your tracking ID first.';
    return;
  }

  resultBox.textContent = 'Looking up request…';

  try {
    const request = await api(`/api/pickup-requests/${encodeURIComponent(requestId)}`);

    resultBox.innerHTML = `<div class="tracking-card">
      <b>${escapeHtml(request.id)}</b><span class="status-pill">${escapeHtml(request.status)}</span>
      <p><strong>Waste:</strong> ${escapeHtml(request.waste_type)}</p>
      <p><strong>Preferred date:</strong> ${escapeHtml(request.preferred_date)}</p>
      <p><strong>Address:</strong> ${escapeHtml(request.address)}</p>
      <small>Created: ${escapeHtml(request.created_at)}</small>
    </div>`;
  } catch (error) {
    resultBox.textContent = error.message;
  }
}

async function loadPickupRequests() {
  const contact = $('pickupContact').value.trim();
  const list = $('myPickupRequests');

  if (!contact) {
    list.innerHTML = '<div class="empty">Enter the same contact used for your request to view its history.</div>';
    return;
  }

  try {
    const requests = await api(`/api/pickup-requests?contact=${encodeURIComponent(contact)}`);

    list.innerHTML = requests.length ? requests.map((request) => `
      <button class="pickup-history-item" type="button" data-request-id="${escapeHtml(request.id)}">
        <span><b>${escapeHtml(request.id)}</b><small>${escapeHtml(request.waste_type)} · ${escapeHtml(request.preferred_date)}</small></span>
        <span class="status-pill">${escapeHtml(request.status)}</span>
      </button>`).join('') : '<div class="empty">No requests found for this contact.</div>';

    list.querySelectorAll('[data-request-id]').forEach((button) => {
      button.addEventListener('click', () => {
        $('trackRequestId').value = button.dataset.requestId;
        trackPickupRequest();
      });
    });
  } catch (error) {
    list.innerHTML = `<div class="empty">${escapeHtml(error.message)}</div>`;
  }
}

$('trackPickupBtn').addEventListener('click', trackPickupRequest);
$('refreshPickupBtn').addEventListener('click', loadPickupRequests);
$('pickupContact').addEventListener('change', loadPickupRequests);

$('trackRequestId').addEventListener('keydown', (event) => {
  if (event.key === 'Enter') {
    event.preventDefault();
    trackPickupRequest();
  }
});

init();

/* Admin authentication */
let adminAuthenticated = false;

async function openAdminPage() {
  const loginPanel = $('adminLoginPanel');
  const dashboard = $('adminDashboardContent');

  if (!loginPanel || !dashboard) return;

  loginPanel.hidden = false;
  dashboard.hidden = true;

  try {
    const session = await api('/api/admin/me');

    adminAuthenticated = true;
    loginPanel.hidden = true;
    dashboard.hidden = false;

    toast(`Signed in as ${session.username}`);
    await loadAdminDashboard();
  } catch (_) {
    adminAuthenticated = false;
    loginPanel.hidden = false;
    dashboard.hidden = true;
  }
}

$('adminLoginForm')?.addEventListener('submit', async (event) => {
  event.preventDefault();

  const button = $('adminLoginBtn');
  const message = $('adminLoginMessage');

  button.disabled = true;
  message.textContent = 'Signing in…';

  try {
    const result = await api('/api/admin/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        username: $('adminUsername').value.trim(),
        password: $('adminPassword').value
      })
    });

    adminAuthenticated = true;
    $('adminPassword').value = '';
    $('adminLoginPanel').hidden = true;
    $('adminDashboardContent').hidden = false;
    message.textContent = '';

    toast(`Welcome, ${result.username}`);
    await loadAdminDashboard();
  } catch (error) {
    message.textContent = error.message;
  } finally {
    button.disabled = false;
  }
});

$('adminLogoutBtn')?.addEventListener('click', async () => {
  try {
    await api('/api/admin/logout', { method: 'POST' });
  } catch (error) {
    toast(error.message);
  }

  adminAuthenticated = false;
  $('adminDashboardContent').hidden = true;
  $('adminLoginPanel').hidden = false;
  $('adminPassword').value = '';

  toast('You have been logged out.');
});

/* Admin dashboard */
const ADMIN_PICKUP_STATUSES = ['Requested', 'Scheduled', 'Collected', 'Cancelled'];
const ADMIN_REPORT_STATUSES = ['Received', 'Under Review', 'Resolved', 'Rejected'];

function statusOptions(status, options) {
  return options.map((value) =>
    `<option value="${value}" ${value === status ? 'selected' : ''}>${value}</option>`
  ).join('');
}

async function loadAdminDashboard() {
  if (!adminAuthenticated) return;

  const pickupRows = $('adminPickupRows');
  const reportRows = $('adminReportRows');

  if (!pickupRows || !reportRows) return;

  pickupRows.innerHTML = '<tr><td colspan="5" class="empty">Loading…</td></tr>';
  reportRows.innerHTML = '<tr><td colspan="5" class="empty">Loading…</td></tr>';

  try {
    const data = await api('/api/admin/summary');
    const c = data.counts;

    $('adminTotalPickups').textContent = c.total_pickups;
    $('adminRequested').textContent = c.requested_pickups;
    $('adminScheduled').textContent = c.scheduled_pickups;
    $('adminCollected').textContent = c.collected_pickups;
    $('adminTotalReports').textContent = c.total_reports;
    $('adminOpenReports').textContent = c.open_reports;

    pickupRows.innerHTML = data.pickups.length ? data.pickups.map((item) => `
      <tr><td><b>${escapeHtml(item.id)}</b><small>${escapeHtml(item.created_at)}</small></td>
      <td>${escapeHtml(item.waste_type)}<small>${escapeHtml(item.preferred_date)}</small></td>
      <td>${escapeHtml(item.address)}<small>${escapeHtml(item.contact)}</small></td>
      <td><span class="status-pill">${escapeHtml(item.status)}</span></td>
      <td><select class="admin-status-select" data-kind="pickup" data-id="${escapeHtml(item.id)}" aria-label="Update pickup status">${statusOptions(item.status, ADMIN_PICKUP_STATUSES)}</select></td></tr>`
    ).join('') : '<tr><td colspan="5" class="empty">No pickup requests have been submitted yet.</td></tr>';

    reportRows.innerHTML = data.reports.length ? data.reports.map((item) => `
      <tr><td><b>${escapeHtml(item.id)}</b><small>${escapeHtml(item.created_at)}</small></td>
      <td>${escapeHtml(item.type)}</td>
      <td>${escapeHtml(item.description)}<small>${escapeHtml(item.lat)}, ${escapeHtml(item.lng)}</small></td>
      <td><span class="status-pill">${escapeHtml(item.status)}</span></td>
      <td><select class="admin-status-select" data-kind="report" data-id="${escapeHtml(item.id)}" aria-label="Update report status">${statusOptions(item.status, ADMIN_REPORT_STATUSES)}</select></td></tr>`
    ).join('') : '<tr><td colspan="5" class="empty">No community reports have been submitted yet.</td></tr>';

    const maxCount = Math.max(1, ...data.waste_breakdown.map((x) => x.count));

    $('adminWasteBreakdown').innerHTML = data.waste_breakdown.length ? data.waste_breakdown.map((item) => `
      <div class="breakdown-row">
        <div><span>${escapeHtml(item.waste_type)}</span><b>${item.count}</b></div>
        <div class="breakdown-track"><i style="width:${Math.round(item.count / maxCount * 100)}%"></i></div>
      </div>`).join('') : '<div class="empty">No pickup data yet.</div>';

    document.querySelectorAll('.admin-status-select').forEach((select) =>
      select.addEventListener('change', () => updateAdminStatus(select))
    );
  } catch (error) {
    pickupRows.innerHTML = `<tr><td colspan="5" class="empty">${escapeHtml(error.message)}</td></tr>`;
    reportRows.innerHTML = '<tr><td colspan="5" class="empty">Dashboard data could not be loaded.</td></tr>';
    toast(`Admin dashboard: ${error.message}`);
  }
}

async function updateAdminStatus(select) {
  const kind = select.dataset.kind;
  const id = select.dataset.id;
  const status = select.value;

  const endpoint = kind === 'pickup'
    ? `/api/pickup-requests/${encodeURIComponent(id)}/status`
    : `/api/reports/${encodeURIComponent(id)}/status`;

  select.disabled = true;

  try {
    await api(endpoint, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ status })
    });

    toast(`${kind === 'pickup' ? 'Pickup' : 'Report'} ${id} updated to ${status}.`);
    await loadAdminDashboard();
  } catch (error) {
    toast(error.message);
    select.disabled = false;
    await loadAdminDashboard();
  }
}

$('refreshAdminBtn')?.addEventListener('click', loadAdminDashboard);
