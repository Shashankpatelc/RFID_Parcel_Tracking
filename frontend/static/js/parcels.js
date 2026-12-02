/* RFID Parcel Tracking — parcel list: row selection and bulk delete.
 *
 * Every row checkbox belongs to the external #bulk-delete-form via the HTML5
 * `form` attribute, so per-row delete buttons can keep their own forms
 * without nesting. The red bulk bar appears as soon as at least one parcel is
 * ticked.
 */
(function () {
  'use strict';

  var selectAll = document.getElementById('select-all');
  var checks = Array.prototype.slice.call(document.querySelectorAll('.row-check'));
  var bar = document.getElementById('bulk-bar');
  var count = document.getElementById('bulk-count');
  var deleteBtn = document.getElementById('bulk-delete-btn');
  var clearBtn = document.getElementById('bulk-clear');

  if (!checks.length && !selectAll) { return; }

  function selected() {
    return checks.filter(function (checkbox) { return checkbox.checked; });
  }

  function update() {
    var total = selected().length;
    if (bar) { bar.hidden = total === 0; }
    if (count) { count.textContent = total + ' selected'; }
    if (deleteBtn) { deleteBtn.disabled = total === 0; }
    if (selectAll) {
      selectAll.checked = checks.length > 0 && total === checks.length;
      selectAll.indeterminate = total > 0 && total < checks.length;
    }
  }

  if (selectAll) {
    selectAll.addEventListener('change', function () {
      checks.forEach(function (checkbox) { checkbox.checked = selectAll.checked; });
      update();
    });
  }

  checks.forEach(function (checkbox) {
    checkbox.addEventListener('change', update);
  });

  if (clearBtn) {
    clearBtn.addEventListener('click', function () {
      checks.forEach(function (checkbox) { checkbox.checked = false; });
      update();
    });
  }

  if (deleteBtn) {
    deleteBtn.addEventListener('click', function (event) {
      var total = selected().length;
      if (!total) {
        event.preventDefault();
        return;
      }
      var message = 'Delete ' + total + ' selected parcel' + (total === 1 ? '' : 's') +
                    ' and their scan history? This cannot be undone.';
      if (!window.confirm(message)) {
        event.preventDefault();
      }
    });
  }

  update();
})();
