/* RFID Parcel Tracking — live dashboard.
 *
 * The dashboard is server-rendered on first load; this script then polls
 * /api/dashboard/stats every 10 seconds and re-renders the KPIs, status bar,
 * activity chart and recent-scans table in place.
 */
(function () {
  'use strict';

  var REFRESH_MS = 10000;

  var STATUS_LABELS = {
    registered: 'Registered',
    in_transit: 'In Transit',
    out_for_delivery: 'Out for Delivery',
    delivered: 'Delivered',
    exception: 'Exception'
  };
  var STATUS_ORDER = ['registered', 'in_transit', 'out_for_delivery', 'delivered', 'exception'];

  function byId(id) { return document.getElementById(id); }

  function setText(id, value) {
    var el = byId(id);
    if (el) { el.textContent = value; }
  }

  function escapeHtml(text) {
    return String(text == null ? '' : text)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function parseDbTimestamp(value) {
    if (!value) { return null; }
    var match = /^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2}):(\d{2})/.exec(value);
    if (!match) { return null; }
    return new Date(Date.UTC(+match[1], +match[2] - 1, +match[3], +match[4], +match[5], +match[6]));
  }

  function formatTime(value) {
    var date = parseDbTimestamp(value);
    if (!date) { return value || '—'; }
    return date.toLocaleString(undefined, {
      day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit'
    });
  }

  function timeAgo(value) {
    var date = parseDbTimestamp(value);
    if (!date) { return 'never'; }
    var seconds = Math.max(0, Math.floor((Date.now() - date.getTime()) / 1000));
    if (seconds < 60) { return 'just now'; }
    var minutes = Math.floor(seconds / 60);
    if (minutes < 60) { return minutes + 'm ago'; }
    var hours = Math.floor(minutes / 60);
    if (hours < 24) { return hours + 'h ago'; }
    var days = Math.floor(hours / 24);
    if (days < 30) { return days + 'd ago'; }
    return Math.floor(days / 30) + 'mo ago';
  }

  function renderKpis(stats) {
    var byStatus = stats.by_status || {};
    setText('stat-total', stats.total_parcels);
    setText('foot-registered', byStatus.registered || 0);
    setText('stat-active', stats.active_parcels);
    setText('stat-stale', stats.stale_parcels);
    setText('stat-delivered', byStatus.delivered || 0);
    setText('stat-rate', stats.delivery_rate);
    setText('stat-today', stats.scans_today);
    setText('stat-scans-total', stats.scans_total);
  }

  function renderStatusBar(stats) {
    var bar = byId('status-bar');
    if (!bar) { return; }
    var total = stats.total_parcels || 0;
    var byStatus = stats.by_status || {};
    bar.innerHTML = '';
    STATUS_ORDER.forEach(function (status) {
      var count = byStatus[status] || 0;
      if (!total || !count) { return; }
      var segment = document.createElement('div');
      segment.className = 'status-seg seg-' + status;
      segment.style.width = (count / total * 100).toFixed(2) + '%';
      segment.title = STATUS_LABELS[status] + ': ' + count;
      bar.appendChild(segment);
    });
    STATUS_ORDER.forEach(function (status) {
      var legend = document.querySelector('[data-legend="' + status + '"]');
      if (legend) { legend.textContent = byStatus[status] || 0; }
    });
  }

  function renderActivity(stats) {
    var chart = byId('activity-chart');
    if (!chart) { return; }
    var activity = stats.activity || [];
    var peak = activity.reduce(function (max, day) { return Math.max(max, day.count); }, 0);
    chart.innerHTML = '';
    activity.forEach(function (day) {
      var pct = peak ? Math.max(day.count / peak * 100, 3) : 3;
      var column = document.createElement('div');
      column.className = 'chart-col';
      column.innerHTML =
        '<span class="chart-value">' + day.count + '</span>' +
        '<div class="chart-bar" data-date="' + escapeHtml(day.date) +
        '" style="height:' + pct.toFixed(1) + '%"></div>' +
        '<span class="chart-label" data-label="' + escapeHtml(day.date) + '">' +
        escapeHtml(day.label) + '</span>';
      chart.appendChild(column);
    });
  }

  function renderRecentScans(stats) {
    var body = byId('recent-scans-body');
    if (!body) { return; }
    var scans = stats.recent_scans || [];
    if (!scans.length) {
      body.innerHTML = '<tr><td colspan="6" class="empty">No scans yet. Point an ESP32 ' +
        'scanner at a tagged parcel, or record one from a parcel page.</td></tr>';
      return;
    }
    body.innerHTML = scans.map(function (scan) {
      var statusLabel = STATUS_LABELS[scan.status] || scan.status;
      return '<tr>' +
        '<td class="nowrap">' + escapeHtml(formatTime(scan.scanned_at)) +
        ' <span class="muted">(' + escapeHtml(timeAgo(scan.scanned_at)) + ')</span></td>' +
        '<td><a class="mono" href="/parcels/' + encodeURIComponent(scan.tracking_number) + '">' +
        escapeHtml(scan.tracking_number) + '</a></td>' +
        '<td>' + escapeHtml(scan.recipient_name) + '</td>' +
        '<td>' + escapeHtml(scan.location_name || '—') + '</td>' +
        '<td class="mono muted">' + escapeHtml(scan.device_id) + '</td>' +
        '<td><span class="badge badge-' + escapeHtml(scan.status) + '">' +
        escapeHtml(statusLabel) + '</span></td>' +
        '</tr>';
    }).join('');
  }

  function render(stats) {
    renderKpis(stats);
    renderStatusBar(stats);
    renderActivity(stats);
    renderRecentScans(stats);
    setText('last-updated', 'Updated ' + new Date().toLocaleTimeString());
  }

  function refresh() {
    fetch('/api/dashboard/stats', { headers: { Accept: 'application/json' }, cache: 'no-store' })
      .then(function (response) {
        if (!response.ok) { throw new Error('HTTP ' + response.status); }
        return response.json();
      })
      .then(render)
      .catch(function (error) {
        console.error('Dashboard refresh failed:', error);
        setText('last-updated', 'Refresh failed — retrying');
      });
  }

  document.addEventListener('DOMContentLoaded', function () {
    var initial = byId('initial-stats');
    if (initial) {
      try { render(JSON.parse(initial.textContent)); }
      catch (error) { console.error('Could not parse initial stats', error); }
    }
    window.setInterval(refresh, REFRESH_MS);
  });
})();
