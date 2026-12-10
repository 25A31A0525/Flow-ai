/* ==========================================================================
   FIXFLOW AI — Live Problem Map & GPS Location Picker (Leaflet + OpenStreetMap)
   ========================================================================== */

function escapeHtml(value) {
  const div = document.createElement("div");
  div.textContent = value == null ? "" : String(value);
  return div.innerHTML;
}

function isValidLatLng(lat, lng) {
  if (lat === null || lng === null || lat === "" || lng === "") return false;
  const la = Number(lat);
  const ln = Number(lng);
  if (!Number.isFinite(la) || !Number.isFinite(ln)) return false;
  if (la < -90 || la > 90 || ln < -180 || ln > 180) return false;
  if (Math.abs(la) < 1e-6 && Math.abs(ln) < 1e-6) return false;
  return true;
}

function getCategorySvg(category) {
  switch (category) {
    case "Pothole":
    case "Road Damage":
      // Road / pothole hazard icon
      return `<svg viewBox="0 0 24 24" fill="none" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 19L8 5h8l4 14"/><path d="M12 8v3m0 4v2"/></svg>`;
    case "Water Leakage":
      // Droplet icon
      return `<svg viewBox="0 0 24 24" fill="none" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2.69l5.66 5.66a8 8 0 1 1-11.31 0z"/></svg>`;
    case "Garbage Overflow":
      // Trash / bin icon
      return `<svg viewBox="0 0 24 24" fill="none" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14H6L5 6"/><path d="M10 11v6m4-6v6"/></svg>`;
    case "Streetlight Failure":
      // Lamp / bulb icon
      return `<svg viewBox="0 0 24 24" fill="none" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18h6m-5 4h4"/><path d="M15.09 14c.18-.98.65-1.74 1.41-2.5A4.65 4.65 0 0 0 18 8 6 6 0 0 0 6 8c0 1 .23 2.23 1.5 3.5A4.61 4.61 0 0 1 8.91 14"/></svg>`;
    case "Drainage Blockage":
      // Waves / drainage flow icon
      return `<svg viewBox="0 0 24 24" fill="none" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M2 8c2-2 4-2 6 0s4 2 6 0 4-2 6 0"/><path d="M2 14c2-2 4-2 6 0s4 2 6 0 4-2 6 0"/><path d="M2 20c2-2 4-2 6 0s4 2 6 0 4-2 6 0"/></svg>`;
    case "Water Supply Problem":
      // Supply tap / pipe icon
      return `<svg viewBox="0 0 24 24" fill="none" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 10h11a4 4 0 0 1 4 4v2"/><path d="M9 6h6m-3 0v4"/><circle cx="18" cy="20" r="1.5"/></svg>`;
    default:
      // Other infrastructure wrench/alert icon
      return `<svg viewBox="0 0 24 24" fill="none" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>`;
  }
}

function getStatusClass(statusGroup) {
  if (statusGroup === "Resolved") return "status-resolved";
  if (statusGroup === "In Progress") return "status-in-progress";
  return "status-pending";
}

function createComplaintDivIcon(category, statusGroup) {
  const svg = getCategorySvg(category);
  const cls = getStatusClass(statusGroup);
  return L.divIcon({
    className: "fx-marker-wrap",
    iconSize: [34, 40],
    iconAnchor: [17, 38],
    popupAnchor: [0, -34],
    html: `<div class="fx-marker-pin ${cls}" title="${escapeHtml(category)} (${escapeHtml(statusGroup)})">${svg}</div>`,
  });
}

/* --------------------------------------------------------------------------
   1. Live Problem Map Page (/map)
   -------------------------------------------------------------------------- */
function initLiveProblemMap() {
  const mapEl = document.getElementById("liveProblemMap");
  if (!mapEl) return;

  if (typeof L === "undefined") {
    mapEl.innerHTML = `<div style="padding:32px;text-align:center;color:#94a3b8;">Leaflet map library could not be loaded (check internet connection to OpenStreetMap/CDN). Complaint data remains available in Dashboard &amp; Tracking.</div>`;
    return;
  }

  const isAdmin = mapEl.getAttribute("data-is-admin") === "true";
  const statuses = ["Submitted", "Under Review", "Assigned", "In Progress", "Resolved", "Reopened", "Rejected"];

  const map = L.map("liveProblemMap", { zoomControl: true }).setView([17.385, 78.4867], 7);
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: "&copy; OpenStreetMap contributors",
  }).addTo(map);

  const markerLayer = L.layerGroup().addTo(map);
  const catFilter = document.getElementById("mapCategoryFilter");
  const statusFilter = document.getElementById("mapStatusFilter");
  const resetBtn = document.getElementById("mapResetBtn");
  const fitBtn = document.getElementById("mapFitBtn");

  let lastBounds = null;

  function buildPopupHtml(c) {
    const prio = c.priority || c.severity;
    const statusBadgeCls = "badge-" + c.status.toLowerCase().replace(/\s+/g, "-");
    const sevBadgeCls = "badge-" + prio.toLowerCase();
    const reportsBadge = c.report_count > 1 ? `<span class="badge badge-high">${c.report_count} Reports</span>` : "";

    let adminHtml = "";
    if (isAdmin) {
      const opts = statuses
        .map((st) => `<option value="${escapeHtml(st)}" ${st === c.status ? "selected" : ""}>${escapeHtml(st)}</option>`)
        .join("");
      adminHtml = `
        <div style="margin-top:10px;padding-top:9px;border-top:1px solid rgba(148,163,184,0.2);">
          <div style="font-size:0.72rem;font-weight:700;color:#22d3ee;text-transform:uppercase;margin-bottom:5px;">Admin Quick Status Update</div>
          <div style="display:flex;gap:6px;align-items:center;">
            <select class="form-select map-admin-status-select" data-code="${escapeHtml(c.complaint_code)}" data-dept="${escapeHtml(c.assigned_department)}" style="padding:5px 8px;font-size:0.78rem;flex:1;">
              ${opts}
            </select>
            <button type="button" class="btn btn-primary btn-sm map-admin-save-btn" data-code="${escapeHtml(c.complaint_code)}" style="padding:5px 10px;font-size:0.76rem;">Save</button>
          </div>
        </div>
      `;
    }

    return `
      <div style="font-size:0.83rem;line-height:1.45;">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;flex-wrap:wrap;margin-bottom:6px;">
          <strong class="mono" style="color:#22d3ee;font-size:0.9rem;">${escapeHtml(c.complaint_code)}</strong>
          <div style="display:flex;gap:4px;flex-wrap:wrap;">
            <span class="badge ${sevBadgeCls}" style="font-size:0.68rem;padding:2px 7px;">${escapeHtml(prio)}</span>
            <span class="badge ${statusBadgeCls}" style="font-size:0.68rem;padding:2px 7px;">${escapeHtml(c.status)}</span>
            ${reportsBadge}
          </div>
        </div>
        <div style="font-weight:700;color:#ffffff;margin-bottom:4px;">${escapeHtml(c.category)}</div>
        <div style="font-size:0.78rem;color:#94a3b8;margin-bottom:6px;"><strong>Location:</strong> ${escapeHtml(c.location)}</div>
        <div style="font-size:0.8rem;color:#cbd5e1;margin-bottom:8px;">${escapeHtml(c.description)}</div>
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
          <span style="font-size:0.72rem;color:#64748b;">${escapeHtml(c.assigned_department)}</span>
          <a href="/tracking?code=${encodeURIComponent(c.complaint_code)}" style="font-size:0.78rem;font-weight:700;color:#60a5fa;">Track Details →</a>
        </div>
        ${adminHtml}
      </div>
    `;
  }

  async function loadMapComplaints(autoFit = true) {
    const cat = catFilter ? catFilter.value : "All";
    const st = statusFilter ? statusFilter.value : "All";
    const params = new URLSearchParams();
    if (cat && cat !== "All") params.set("category", cat);
    if (st && st !== "All") params.set("status", st);

    try {
      const res = await fetch(`/api/map/complaints?${params.toString()}`);
      const data = await res.json();
      if (!res.ok) return;

      const list = (data.complaints || []).filter((c) => isValidLatLng(c.latitude, c.longitude));
      const counts = data.counts || { total: list.length, Pending: 0, "In Progress": 0, Resolved: 0 };

      const setText = (id, val) => {
        const el = document.getElementById(id);
        if (el) el.textContent = val;
      };
      setText("mapTotalCount", counts.total);
      setText("mapPendingCount", counts.Pending || 0);
      setText("mapProgressCount", counts["In Progress"] || 0);
      setText("mapResolvedCount", counts.Resolved || 0);

      markerLayer.clearLayers();
      const latLngs = [];

      list.forEach((c) => {
        const ll = [Number(c.latitude), Number(c.longitude)];
        latLngs.push(ll);
        const marker = L.marker(ll, {
          icon: createComplaintDivIcon(c.category, c.status_group),
        });
        marker.bindPopup(buildPopupHtml(c), { maxWidth: 320 });
        markerLayer.addLayer(marker);
      });

      if (latLngs.length > 0) {
        lastBounds = L.latLngBounds(latLngs);
        if (autoFit) {
          map.fitBounds(lastBounds, { padding: [40, 40], maxZoom: 14 });
        }
      } else {
        lastBounds = null;
      }
    } catch (err) {
      if (typeof showToast === "function") {
        showToast("Unable to load map complaint markers.", "danger");
      }
    }
  }

  // Handle Admin quick status update inside Leaflet popup
  map.on("popupopen", (e) => {
    const popupEl = e.popup.getElement();
    if (!popupEl) return;
    const saveBtn = popupEl.querySelector(".map-admin-save-btn");
    if (!saveBtn) return;

    saveBtn.addEventListener("click", async () => {
      const code = saveBtn.getAttribute("data-code");
      const select = popupEl.querySelector(".map-admin-status-select");
      if (!code || !select) return;
      const newStatus = select.value;
      const dept = select.getAttribute("data-dept");

      saveBtn.disabled = true;
      saveBtn.textContent = "...";
      try {
        const res = await fetch(`/api/admin/complaints/${encodeURIComponent(code)}/update`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            status: newStatus,
            assigned_department: dept,
            resolution_notes: `Status updated to ${newStatus} from Live Problem Map.`,
          }),
        });
        const data = await res.json();
        if (!res.ok) {
          if (typeof showToast === "function") showToast(data.error || "Update failed.", "danger");
          saveBtn.disabled = false;
          saveBtn.textContent = "Save";
          return;
        }
        map.closePopup();
        await loadMapComplaints(false);
        if (typeof showToast === "function") {
          showToast(`Updated ${code} to ${newStatus}.`, "success");
        }
      } catch (err) {
        if (typeof showToast === "function") showToast("Network error while updating status.", "danger");
        saveBtn.disabled = false;
        saveBtn.textContent = "Save";
      }
    });
  });

  if (catFilter) catFilter.addEventListener("change", () => loadMapComplaints(true));
  if (statusFilter) statusFilter.addEventListener("change", () => loadMapComplaints(true));
  if (resetBtn) {
    resetBtn.addEventListener("click", () => {
      if (catFilter) catFilter.value = "All";
      if (statusFilter) statusFilter.value = "All";
      loadMapComplaints(true);
    });
  }
  if (fitBtn) {
    fitBtn.addEventListener("click", () => {
      if (lastBounds) map.fitBounds(lastBounds, { padding: [40, 40], maxZoom: 14 });
    });
  }

  loadMapComplaints(true);
}

/* --------------------------------------------------------------------------
   2. Submission Form GPS & Manual Map Location Picker (/submit)
   -------------------------------------------------------------------------- */
function initLocationPicker() {
  const pickerEl = document.getElementById("locationPickerMap");
  if (!pickerEl) return;

  const latInput = document.getElementById("latitudeInput");
  const lngInput = document.getElementById("longitudeInput");
  const locInput = document.getElementById("locationInput");
  const gpsBtn = document.getElementById("useGpsBtn");
  const clearPinBtn = document.getElementById("clearPinBtn");
  const coordDisplay = document.getElementById("coordDisplayText");

  if (typeof L === "undefined") {
    pickerEl.innerHTML = `<div style="padding:20px;text-align:center;font-size:0.82rem;color:#94a3b8;">Map preview unavailable offline. You can still type your location or use GPS.</div>`;
  }

  let map = null;
  let pinMarker = null;

  const initialLat = latInput && latInput.value ? Number(latInput.value) : null;
  const initialLng = lngInput && lngInput.value ? Number(lngInput.value) : null;
  const hasInit = isValidLatLng(initialLat, initialLng);

  if (typeof L !== "undefined") {
    map = L.map("locationPickerMap").setView(
      hasInit ? [initialLat, initialLng] : [17.44, 78.42],
      hasInit ? 15 : 11
    );
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: "&copy; OpenStreetMap",
    }).addTo(map);

    map.on("click", (e) => {
      setCoordinates(e.latlng.lat, e.latlng.lng, "Selected on Map");
    });
  }

  function updateCoordUI(lat, lng, sourceLabel) {
    if (isValidLatLng(lat, lng)) {
      const fLat = Number(lat).toFixed(6);
      const fLng = Number(lng).toFixed(6);
      if (latInput) latInput.value = fLat;
      if (lngInput) lngInput.value = fLng;
      if (coordDisplay) coordDisplay.textContent = `${sourceLabel}: ${fLat}, ${fLng}`;
      if (clearPinBtn) clearPinBtn.style.display = "inline-flex";
    } else {
      if (latInput) latInput.value = "";
      if (lngInput) lngInput.value = "";
      if (coordDisplay) coordDisplay.textContent = "Click map or use GPS to attach exact coordinates (optional)";
      if (clearPinBtn) clearPinBtn.style.display = "none";
    }
  }

  async function reverseGeocode(lat, lng) {
    try {
      const res = await fetch(
        `https://nominatim.openstreetmap.org/reverse?format=jsonv2&lat=${encodeURIComponent(lat)}&lon=${encodeURIComponent(lng)}`
      );
      if (!res.ok) return null;
      const data = await res.json();
      return data.display_name ? data.display_name.split(",").slice(0, 3).join(",").trim() : null;
    } catch (_err) {
      return null;
    }
  }

  async function setCoordinates(lat, lng, sourceLabel) {
    if (!isValidLatLng(lat, lng)) {
      if (typeof showToast === "function") showToast("Invalid coordinates selected.", "danger");
      return;
    }
    const fLat = Number(lat);
    const fLng = Number(lng);
    updateCoordUI(fLat, fLng, sourceLabel);

    if (map) {
      if (!pinMarker) {
        pinMarker = L.marker([fLat, fLng], { draggable: true }).addTo(map);
        pinMarker.on("dragend", (ev) => {
          const pos = ev.target.getLatLng();
          setCoordinates(pos.lat, pos.lng, "Dragged Pin");
        });
      } else {
        pinMarker.setLatLng([fLat, fLng]);
      }
      map.setView([fLat, fLng], Math.max(map.getZoom(), 15));
    }

    if (locInput && !locInput.value.trim()) {
      const place = await reverseGeocode(fLat, fLng);
      if (place) {
        locInput.value = place;
      } else {
        locInput.value = `${sourceLabel} (${fLat.toFixed(4)}, ${fLng.toFixed(4)})`;
      }
    }
  }

  if (hasInit) {
    setCoordinates(initialLat, initialLng, "Saved Coordinates");
  }

  if (gpsBtn) {
    gpsBtn.addEventListener("click", () => {
      if (!navigator.geolocation) {
        if (typeof showToast === "function") showToast("GPS geolocation is not supported by this browser.", "warning");
        return;
      }
      const orig = gpsBtn.innerHTML;
      gpsBtn.disabled = true;
      gpsBtn.innerHTML = `<span class="spinner"></span> Locating...`;
      navigator.geolocation.getCurrentPosition(
        async (pos) => {
          await setCoordinates(pos.coords.latitude, pos.coords.longitude, "GPS");
          gpsBtn.disabled = false;
          gpsBtn.innerHTML = orig;
          if (typeof showToast === "function") showToast("GPS coordinates captured!", "success");
        },
        (err) => {
          gpsBtn.disabled = false;
          gpsBtn.innerHTML = orig;
          const msg =
            err.code === 1
              ? "Location permission denied. Click on the map or type your address manually."
              : "Could not read GPS fix. Click on the map or enter your landmark manually.";
          if (typeof showToast === "function") showToast(msg, "warning");
        },
        { enableHighAccuracy: true, timeout: 10000 }
      );
    });
  }

  if (clearPinBtn) {
    clearPinBtn.addEventListener("click", () => {
      if (pinMarker && map) {
        map.removeLayer(pinMarker);
        pinMarker = null;
      }
      updateCoordUI(null, null, "");
    });
  }
}

document.addEventListener("DOMContentLoaded", () => {
  initLiveProblemMap();
  initLocationPicker();
});
