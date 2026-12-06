// Dashboard live refresh: poll the JSON API every 5 seconds and update
// the stat cards + latest-scans table without a manual page reload.
// Does nothing on pages that don't have those elements.
(function () {
  var scansBody = document.getElementById('recent-scans-body');
  if (!scansBody) return;

  function esc(text) {
    var div = document.createElement('div');
    div.textContent = text == null ? '' : String(text);
    return div.innerHTML;
  }

  function renderScans(scans) {
    if (!scans.length) {
      scansBody.innerHTML =
        '<tr><td colspan="5" class="text-center text-muted py-4">No scans yet.</td></tr>';
      return;
    }
    scansBody.innerHTML = scans.map(function (s) {
      var parcelCell = s.parcel_id
        ? '<a href="/parcels/' + s.parcel_id + '">' + esc(s.parcel_code) + '</a><br>' +
          '<span class="text-muted small">' + esc(s.recipient_name) + '</span>'
        : '<span class="text-danger">— unknown —</span>';
      var badge = s.status === 'unknown'
        ? '<span class="badge bg-danger">Unknown tag</span>'
        : '<span class="badge bg-success">Registered</span>';
      return '<tr><td class="text-nowrap">' + esc(s.scanned_at) + '</td>' +
        '<td>' + parcelCell + '</td>' +
        '<td class="font-monospace">' + esc(s.rfid_uid_display) + '</td>' +
        '<td>' + esc(s.checkpoint) + '</td>' +
        '<td>' + badge + '</td></tr>';
    }).join('');
  }

  function refresh() {
    fetch('/api/scans?limit=10')
      .then(function (r) { return r.json(); })
      .then(function (data) { renderScans(data.scans || []); })
      .catch(function () { /* server busy - keep showing last data */ });

    fetch('/api/stats')
      .then(function (r) { return r.json(); })
      .then(function (s) {
        var map = {
          'stat-total-parcels': s.total_parcels,
          'stat-scans-today': s.scans_today,
          'stat-parcels-today': s.parcels_scanned_today,
          'stat-unknown': s.unknown_tags
        };
        Object.keys(map).forEach(function (id) {
          var el = document.getElementById(id);
          if (el) el.textContent = map[id];
        });
      })
      .catch(function () {});
  }

  setInterval(refresh, 5000);
})();
