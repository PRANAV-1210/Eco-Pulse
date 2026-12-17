
/* OWNER: Pranav - EcoPulse Frontend
   Plain JavaScript + Leaflet
   Synthetic sample result for frontend demo.
*/

(function () {
  const DEFAULT_CENTER = [17.4990, 78.3160];

  const page = document.body.dataset.page;
  const statusEl = document.getElementById("status-msg");
  const mapEl = document.getElementById("map");

  let map = null;
  let reportLayer = null;
  let waterwayLayer = null;
  let analysisLayer = null;
  let selectedLocationMarker = null;
  let lastReportCoords = [];
  let demoSeeded = false;

  // --------------------------------------------------
  // HELPERS
  // --------------------------------------------------

  function escapeHtml(value) {
    return String(value ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function setStatus(message) {
    if (statusEl) {
      statusEl.textContent = message;
    }
  }

  function setSelectedLocation(lat, lon, label, options) {
    if (!Number.isFinite(lat) || !Number.isFinite(lon)) {
      return;
    }

    const latInput = document.getElementById("lat");
    const lonInput = document.getElementById("lon");
    if (latInput && lonInput) {
      latInput.value = lat.toFixed(6);
      lonInput.value = lon.toFixed(6);
    }

    if (map && typeof L !== "undefined") {
      const popupHtml = `<strong>${escapeHtml(label || "Selected location")}</strong><br>${lat.toFixed(5)}, ${lon.toFixed(5)}`;
      if (!selectedLocationMarker) {
        selectedLocationMarker = L.marker([lat, lon]).addTo(map);
      } else {
        selectedLocationMarker.setLatLng([lat, lon]);
      }
      selectedLocationMarker.bindPopup(popupHtml).openPopup();

      if (options && options.fly) {
        map.flyTo([lat, lon], 15);
      }
    }
  }

  // --------------------------------------------------
  // MAP INITIALIZATION
  // --------------------------------------------------

  if (mapEl && typeof L !== "undefined") {
    map = L.map("map").setView(DEFAULT_CENTER, 13);

    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 19
    }).addTo(map);

    reportLayer = L.layerGroup().addTo(map);
    waterwayLayer = L.layerGroup().addTo(map);
    analysisLayer = L.layerGroup().addTo(map);

    // Citizen report map click moves single marker and fills coordinates
    if (page === "index") {
      map.on("click", function (event) {
        setSelectedLocation(
          event.latlng.lat,
          event.latlng.lng,
          "Selected report location"
        );
      });
    }
  }

  // --------------------------------------------------
  // API HELPER
  // --------------------------------------------------

  async function fetchJson(url, options) {
    const response = await fetch(url, options);
    const data = await response.json();

    if (!response.ok) {
      const base = data.error || `Request failed (${response.status})`;
      const details = Array.isArray(data.details)
        ? data.details.join("; ")
        : (data.details || "");
      throw new Error(details ? `${base}: ${details}` : base);
    }

    return data;
  }

  // --------------------------------------------------
  // LOAD AND RENDER CITIZEN REPORTS
  // --------------------------------------------------

  function renderReports(reports) {
    if (!Array.isArray(reports)) {
      reports = [];
    }

    const reportCoords = [];

    if (reportLayer) {
      reportLayer.clearLayers();

      reports.forEach(function (report) {
        const lat = Number(report.lat);
        const lon = Number(report.lon);

        if (!Number.isFinite(lat) || !Number.isFinite(lon)) {
          return;
        }

        reportCoords.push([lat, lon]);

        L.circleMarker([lat, lon], {
          radius: 7,
          color: "#1f6f50",
          fillColor: "#2d936c",
          fillOpacity: 0.85
        })
          .bindPopup(
            `<strong>${escapeHtml(report.id)}</strong><br>
             ${escapeHtml(report.category)} (${escapeHtml(report.symptom)})<br>
             ${escapeHtml(report.description || "")}`
          )
          .addTo(reportLayer);
      });
    }

    const countEl = document.getElementById("report-count");
    const deskCountEl = document.getElementById("desk-report-count");
    const listEl = document.getElementById("report-list");

    if (countEl) {
      countEl.textContent = String(reports.length);
    }

    if (deskCountEl) {
      deskCountEl.textContent = `${reports.length} report${reports.length === 1 ? "" : "s"}`;
    }

    updateDataSourceBadge(reports);

    if (listEl) {
      listEl.innerHTML = "";

      reports.forEach(function (report) {
        const li = document.createElement("li");

        li.textContent =
          `${report.id} | ${report.category} | ${report.symptom} | ` +
          `(${Number(report.lat).toFixed(4)}, ${Number(report.lon).toFixed(4)})`;

        listEl.appendChild(li);
      });
    }

    lastReportCoords = reportCoords;

    // Fit map to all citizen report markers
    if (map && reportCoords.length > 0) {
      map.fitBounds(L.latLngBounds(reportCoords), {
        padding: [35, 35],
        maxZoom: 13
      });
    }
  }

  // --------------------------------------------------
  // LOAD REPORTS AND WATERWAY
  // --------------------------------------------------

  async function loadReportsAndWaterway() {
    try {
      const [reports, waterway] = await Promise.all([
        fetchJson("/api/reports"),
        fetchJson("/api/waterway")
      ]);

      renderReports(reports);

      if (map && waterwayLayer && Array.isArray(waterway)) {
        waterwayLayer.clearLayers();
        const coords = [];

        waterway.forEach(function (node) {
          if (!node || typeof node !== "object") return;
          const lat = Number(node.lat);
          const lon = Number(node.lon);

          if (Number.isFinite(lat) && Number.isFinite(lon)) {
            coords.push([lat, lon]);

            L.circleMarker([lat, lon], {
              radius: 5,
              color: "#2b6cb0",
              fillColor: "#63b3ed",
              fillOpacity: 0.8
            })
              .bindPopup(`Waterway Node: ${escapeHtml(node.name || node.node_id || "node")}`)
              .addTo(waterwayLayer);
          }
        });

        if (coords.length > 1) {
          L.polyline(coords, {
            color: "#2b6cb0",
            weight: 2,
            dashArray: "4 4"
          }).addTo(waterwayLayer);
        }
      }
    } catch (error) {
      setStatus("Could not load reports: " + error.message);
    }
  }

  // --------------------------------------------------
  // SEED SYNTHETIC REPORTS
  // --------------------------------------------------

  function updateDataSourceBadge(reports) {
    const badge = document.getElementById("data-source-badge");
    if (!badge) return;

    const hasDemoIds =
      Array.isArray(reports) &&
      reports.some(function (r) {
        return r && String(r.id || "").startsWith("R0");
      });

    if (demoSeeded || hasDemoIds) {
      badge.textContent = "SYNTHETIC DEMO DATA";
      badge.classList.add("synthetic-badge");
      badge.classList.remove("live-badge");
    } else {
      badge.textContent = "LIVE CITIZEN REPORTS";
      badge.classList.remove("synthetic-badge");
      badge.classList.add("live-badge");
    }
  }

  async function seedDemo() {
    try {
      const result = await fetchJson("/api/demo/seed", {
        method: "POST"
      });

      demoSeeded = true;
      setStatus(`Loaded ${result.seeded} synthetic demo reports.`);

      await loadReportsAndWaterway();
    } catch (error) {
      setStatus("Demo loading failed: " + error.message);
    }
  }

  // --------------------------------------------------
  // SAMPLE ENGINE RESULT
  // --------------------------------------------------

  function setFallbackBanner(visible, message) {
    let banner = document.getElementById("fallback-banner");
    if (!banner && visible) {
      banner = document.createElement("div");
      banner.id = "fallback-banner";
      banner.className = "fallback-banner";
      banner.setAttribute("role", "alert");
      if (statusEl && statusEl.parentNode) {
        statusEl.parentNode.insertBefore(banner, statusEl);
      }
    }
    if (!banner) return;
    if (visible) {
      banner.textContent = message || "Backend unavailable: showing sample data";
      banner.classList.remove("hidden");
    } else {
      banner.classList.add("hidden");
    }
  }

  function setMockBanner(visible) {
    const banner = document.getElementById("mock-banner");
    if (!banner) return;
    if (visible) {
      banner.textContent = "Engine fallback result (mock)";
      banner.classList.remove("hidden");
    } else {
      banner.classList.add("hidden");
    }
  }

  async function loadSampleResult() {
    const result = await fetchJson("/static/sample_result.json");

    renderEngineResult(result);
    setFallbackBanner(true, "Backend unavailable: showing sample data");
    setStatus("Backend unavailable: showing sample data");
    return result;
  }

  // --------------------------------------------------
  // INCIDENT OVERVIEW
  // --------------------------------------------------

  function renderIncidentOverview(result) {
    const box = document.getElementById("incident-summary-box");

    if (!box) return;

    const clusters = result.clusters || [];
    const candidates = result.candidates || [];

    const totalReports = clusters.reduce(function (total, cluster) {
      return total + (cluster.report_ids || []).length;
    }, 0);

    box.innerHTML = `
      <div class="metric-grid">
        <div class="metric">
          <span class="metric-label">Suspected Clusters</span>
          <strong>${clusters.length}</strong>
        </div>

        <div class="metric">
          <span class="metric-label">Reports Grouped</span>
          <strong>${totalReports}</strong>
        </div>

        <div class="metric">
          <span class="metric-label">Candidate Leads</span>
          <strong>${candidates.length}</strong>
        </div>
      </div>

      <p>
        ${totalReports} citizen reports were grouped into ${clusters.length} suspected clusters for human investigation.
      </p>

      <p class="warning-text">
        These are screening results only. No source or contamination has
        been confirmed.
      </p>
    `;
  }

  // --------------------------------------------------
  // PRIORITY SCORE AND FACTORS
  // --------------------------------------------------

  function renderPriority(result) {
    const box = document.getElementById("priority-box");

    if (!box) return;

    const priority = result.priority || {
      score: 0,
      level: "Low",
      factors: []
    };

    const score = Number(priority.score) || 0;
    const factors = priority.factors || [];

    const factorHTML = factors.map(function (factor) {
      return `
        <div class="factor-row">
          <div class="factor-header">
            <strong>${escapeHtml(factor.name)}</strong>
            <span>+${escapeHtml(factor.points)}</span>
          </div>

          <p>${escapeHtml(factor.explanation)}</p>
        </div>
      `;
    }).join("");

    box.innerHTML = `
      <div class="priority-score">
        <div>
          <span class="muted">Screening Priority</span>
          <h2>${escapeHtml(score)}<span>/100</span></h2>
        </div>

        <span class="priority-level">${escapeHtml(priority.level)}</span>
      </div>

      <div class="score-track">
        <div class="score-fill" style="width:${Math.max(0, Math.min(100, score))}%"></div>
      </div>

      <p class="muted">
        Operational screening score — not a probability of pollution.
      </p>

      <h4>Priority Factors</h4>

      ${factorHTML || "<p>No priority factors returned.</p>"}
    `;
  }

  // --------------------------------------------------
  // INCIDENT CLUSTERS
  // --------------------------------------------------

  function renderClusters(result) {
    const box = document.getElementById("clusters-box");

    if (!box) return;

    const clusters = result.clusters || [];

    if (clusters.length === 0) {
      box.innerHTML = "<p>No suspected clusters returned.</p>";
      return;
    }

    box.innerHTML = clusters.map(function (cluster) {
      const reportIDs = cluster.report_ids || [];
      const connectedReasons = cluster.why_connected || [];

      return `
        <div class="cluster-card">
          <div class="cluster-header">
            <strong>${escapeHtml(cluster.cluster_id)}</strong>
            <span class="suspected-label">SUSPECTED</span>
          </div>

          <p><strong>Category:</strong> ${escapeHtml(cluster.category_group)}</p>

          <p><strong>Reports:</strong> ${reportIDs.length}</p>

          <p><strong>Start:</strong> ${escapeHtml(formatDate(cluster.start))}</p>

          <p><strong>End:</strong> ${escapeHtml(formatDate(cluster.end))}</p>

          <h4>Why connected?</h4>

          <ul>
            ${connectedReasons.map(reason => `<li>${escapeHtml(reason)}</li>`).join("")}
          </ul>
        </div>
      `;
    }).join("");
  }

  // --------------------------------------------------
  // CANDIDATE SOURCE COMPARISON
  // --------------------------------------------------

  function renderCandidates(result) {
    const box = document.getElementById("candidates-box");

    if (!box) return;

    const candidates = result.candidates || [];

    if (candidates.length === 0) {
      box.innerHTML = "<p>No suspected source candidates returned.</p>";
      return;
    }

    // Rank by score, highest first
    const ranked = [...candidates].sort(function (a, b) {
      return Number(b.score) - Number(a.score);
    });

    box.innerHTML = ranked.map(function (candidate, index) {
      const explains = candidate.explained_report_ids || [];
      const contradicts = candidate.contradicting_report_ids || [];
      const reasons = candidate.reasons || [];

      return `
        <div class="candidate-card">

          <div class="candidate-header">
            <div>
              <span class="candidate-rank">#${index + 1} Investigation Lead</span>
              <h3>${escapeHtml(candidate.name)}</h3>
              <span class="suspected-label">SUSPECTED — NOT CONFIRMED</span>
            </div>

            <div class="candidate-score">
              ${escapeHtml(candidate.score)}<span>/100</span>
            </div>
          </div>

          <p><strong>Node:</strong> ${escapeHtml(candidate.node_id)}</p>

          <p>
            <strong>Coordinates:</strong>
            ${Number(candidate.lat).toFixed(4)},
            ${Number(candidate.lon).toFixed(4)}
          </p>

          <h4>Reasons supporting this lead</h4>

          <ul>
            ${reasons.map(reason => `<li>${escapeHtml(reason)}</li>`).join("")}
          </ul>

          <div class="evidence-grid">
            <div class="evidence-positive">
              <h4>Evidence explained</h4>
              <p>${explains.length ? escapeHtml(explains.join(", ")) : "No reports explained."}</p>
            </div>

            <div class="evidence-negative">
              <h4>Evidence not explained / contradicting</h4>
              <p>${contradicts.length ? escapeHtml(contradicts.join(", ")) : "No contradicting reports listed."}</p>
            </div>
          </div>

        </div>
      `;
    }).join("");
  }

  // --------------------------------------------------
  // TIMELINE
  // --------------------------------------------------

  function renderTimeline(result) {
    const box = document.getElementById("timeline-box");

    if (!box) return;

    const clusters = result.clusters || [];

    const events = [];

    clusters.forEach(function (cluster) {
      (cluster.timeline || []).forEach(function (event) {
        events.push({
          ...event,
          cluster_id: cluster.cluster_id
        });
      });
    });

    events.sort(function (a, b) {
      return new Date(a.timestamp) - new Date(b.timestamp);
    });

    if (events.length === 0) {
      box.innerHTML = "<p>No timeline events available.</p>";
      return;
    }

    box.innerHTML = `
      <div class="timeline">
        ${events.map(function (event) {
          return `
            <div class="timeline-event">
              <div class="timeline-marker"></div>

              <div class="timeline-content">
                <span class="timeline-time">${escapeHtml(formatDate(event.timestamp))}</span>

                <strong>${escapeHtml(event.report_id)}</strong>

                <p>${escapeHtml(event.summary)}</p>

                <span class="muted">
                  Cluster: ${escapeHtml(event.cluster_id)}
                </span>
              </div>
            </div>
          `;
        }).join("")}
      </div>
    `;
  }

  // --------------------------------------------------
  // EXPOSURE SCENARIO
  // --------------------------------------------------

  function renderExposure(result) {
    const box = document.getElementById("exposure-box");

    if (!box) return;

    const exposure = result.exposure || {};
    const downstream = exposure.downstream_node_ids || [];
    const assumptions = exposure.assumptions || [];

    box.innerHTML = `
      <h4>Potential Downstream Nodes</h4>

      ${
        downstream.length
          ? `<ul>${downstream.map(node => `<li>${escapeHtml(node)}</li>`).join("")}</ul>`
          : "<p>No downstream nodes listed.</p>"
      }

      <h4>Scenario Assumptions</h4>

      ${
        assumptions.length
          ? `<ul>${assumptions.map(item => `<li>${escapeHtml(item)}</li>`).join("")}</ul>`
          : "<p>No exposure assumptions returned.</p>"
      }

      <p class="warning-text">
        This is a screening scenario, not verified hydrological modelling
        or a real exposure prediction.
      </p>
    `;
  }

  // --------------------------------------------------
  // REPORT QUALITY
  // --------------------------------------------------

  function renderAssessments(result) {
    const box = document.getElementById("assessments-box");

    if (!box) return;

    const assessments = result.report_assessments || [];

    if (assessments.length === 0) {
      box.innerHTML = "<p>No report quality assessments returned.</p>";
      return;
    }

    box.innerHTML = assessments.map(function (assessment) {
      const flags = assessment.flags || [];

      return `
        <div class="assessment-row">
          <div>
            <strong>${escapeHtml(assessment.report_id)}</strong>

            <p class="muted">
              ${flags.length ? escapeHtml(flags.join(", ")) : "No flags"}
            </p>

            ${
              assessment.duplicate_of
                ? `<p>Possible duplicate of ${escapeHtml(assessment.duplicate_of)}</p>`
                : ""
            }
          </div>

          <div class="quality-score">
            ${escapeHtml(assessment.quality_score)}<span>/100</span>
          </div>
        </div>
      `;
    }).join("");
  }

  // --------------------------------------------------
  // WARNINGS AND ASSUMPTIONS
  // --------------------------------------------------

  function renderNotes(result) {
    const box = document.getElementById("notes-box");

    if (!box) return;

    const assumptions = result.assumptions || [];
    const warnings = result.warnings || [];

    box.innerHTML = `
      <h4>Assumptions (${assumptions.length})</h4>

      ${
        assumptions.length
          ? `<ul>${assumptions.map(item => `<li>${escapeHtml(item)}</li>`).join("")}</ul>`
          : "<p>None returned.</p>"
      }

      <h4>Warnings (${warnings.length})</h4>

      ${
        warnings.length
          ? `<ul class="warning-list">${warnings.map(item => `<li>${escapeHtml(item)}</li>`).join("")}</ul>`
          : "<p>None returned.</p>"
      }
    `;
  }

  // --------------------------------------------------
  // DATE FORMATTING
  // --------------------------------------------------

  function formatDate(value) {
    if (!value) return "Unknown time";

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) {
      return value;
    }

    return date.toLocaleString();
  }

  // --------------------------------------------------
  // MAP ANALYSIS LAYER
  // --------------------------------------------------

  function renderAnalysisMap(result) {
    if (!map || !analysisLayer) return;

    analysisLayer.clearLayers();

    const analysisCoords = [];

    // Draw suspected incident clusters
    (result.clusters || []).forEach(function (cluster) {
      const hotspot = cluster.hotspot;

      if (!hotspot) return;

      const lat = Number(hotspot.lat);
      const lon = Number(hotspot.lon);

      if (!Number.isFinite(lat) || !Number.isFinite(lon)) return;

      analysisCoords.push([lat, lon]);

      L.circle([lat, lon], {
        radius: 250,
        color: "#c05621",
        fillColor: "#ed8936",
        fillOpacity: 0.30,
        weight: 3
      })
        .bindPopup(`
          <strong>Suspected Cluster ${escapeHtml(cluster.cluster_id)}</strong><br>
          Category: ${escapeHtml(cluster.category_group)}<br>
          Reports: ${(cluster.report_ids || []).length}<br>
          <em>Investigation lead only</em>
        `)
        .addTo(analysisLayer);
    });

    // Draw suspected source candidates
    (result.candidates || []).forEach(function (candidate) {
      const lat = Number(candidate.lat);
      const lon = Number(candidate.lon);

      if (!Number.isFinite(lat) || !Number.isFinite(lon)) return;

      analysisCoords.push([lat, lon]);

      L.circleMarker([lat, lon], {
        radius: 10,
        color: "#702459",
        fillColor: "#b83280",
        fillOpacity: 0.95,
        weight: 3
      })
        .bindPopup(`
          <strong>Suspected Source Lead</strong><br>
          ${escapeHtml(candidate.name)}<br>
          Score: ${escapeHtml(candidate.score)}/100<br>
          <em>Not a confirmed polluter</em>
        `)
        .addTo(analysisLayer);
    });

    // Fit map bounds to reports and candidates (plus cluster hotspots)
    const boundsCoords = lastReportCoords.concat(analysisCoords);
    if (map && boundsCoords.length > 0) {
      map.fitBounds(L.latLngBounds(boundsCoords), {
        padding: [45, 45],
        maxZoom: 14
      });
    }
  }

  // --------------------------------------------------
  // RENDER COMPLETE ENGINE RESULT
  // --------------------------------------------------

  function renderEngineResult(result) {
    renderIncidentOverview(result);
    renderPriority(result);
    renderClusters(result);
    renderCandidates(result);
    renderTimeline(result);
    renderExposure(result);
    renderAssessments(result);
    renderNotes(result);
    renderAnalysisMap(result);
  }

  // --------------------------------------------------
  // RECONSTRUCTION BUTTON
  // --------------------------------------------------

  async function runReconstruction() {
    try {
      setFallbackBanner(false);
      setMockBanner(false);
      setStatus("Refreshing reports and running incident reconstruction...");

      await loadReportsAndWaterway();

      const result = await fetchJson("/api/reconstruct", {
        method: "POST"
      });

      const hasMockWarning = (result.warnings || []).some(function (w) {
        return String(w).toLowerCase().includes("mock");
      });
      setMockBanner(hasMockWarning);

      renderEngineResult(result);
      setStatus("Incident reconstruction complete.");
      return result;
    } catch (error) {
      try {
        return await loadSampleResult();
      } catch (sampleError) {
        setStatus("Reconstruction failed: " + error.message);
      }
    }
  }

  // --------------------------------------------------
  // BUTTON LISTENERS
  // --------------------------------------------------

  const seedBtn = document.getElementById("seed-demo-btn");

  if (seedBtn) {
    seedBtn.addEventListener("click", seedDemo);
  }

  const reconstructBtn = document.getElementById("reconstruct-btn");

  if (reconstructBtn) {
    reconstructBtn.addEventListener("click", runReconstruction);
  }

  // --------------------------------------------------
  // CITIZEN REPORT FORM
  // --------------------------------------------------

  const REPORTER_STORAGE_KEY = "ecopulse_reporter_id";

  function getOrCreateReporterId() {
    let saved = "";
    try {
      saved = (localStorage.getItem(REPORTER_STORAGE_KEY) || "").trim();
    } catch (e) {
      saved = "";
    }

    if (saved) {
      return saved;
    }

    const chars = "abcdefghijklmnopqrstuvwxyz0123456789";
    let suffix = "";
    for (let i = 0; i < 4; i++) {
      suffix += chars.charAt(Math.floor(Math.random() * chars.length));
    }
    const generated = `citizen-${suffix}`;

    try {
      localStorage.setItem(REPORTER_STORAGE_KEY, generated);
    } catch (e) {
      // Ignore storage errors (e.g. private browsing)
    }

    return generated;
  }

  const reporterIdInput = document.getElementById("reporter_id");
  if (reporterIdInput && !reporterIdInput.value.trim()) {
    reporterIdInput.value = getOrCreateReporterId();
  }

  const form = document.getElementById("report-form");

  if (form) {
    form.addEventListener("submit", async function (event) {
      event.preventDefault();

      if (reporterIdInput && !reporterIdInput.value.trim()) {
        reporterIdInput.value = getOrCreateReporterId();
      }

      const latRaw = document.getElementById("lat").value.trim();
      const lonRaw = document.getElementById("lon").value.trim();
      const latVal = parseFloat(latRaw);
      const lonVal = parseFloat(lonRaw);

      if (latRaw === "" || lonRaw === "" || !Number.isFinite(latVal) || !Number.isFinite(lonVal)) {
        setStatus("Click the map or search a location first");
        return;
      }

      const severityRaw = document.getElementById("severity").value;

      const payload = {
        reporter_id: reporterIdInput ? reporterIdInput.value.trim() : getOrCreateReporterId(),
        lat: latVal,
        lon: lonVal,
        category: document.getElementById("category").value,
        symptom: document.getElementById("symptom").value,
        severity: severityRaw === "" ? null : parseInt(severityRaw, 10),
        description: document.getElementById("description").value,
        has_photo: document.getElementById("has_photo").checked
      };

      try {
        const created = await fetchJson("/api/reports", {
          method: "POST",
          headers: {
            "Content-Type": "application/json"
          },
          body: JSON.stringify(payload)
        });

        setStatus(`Saved report ${created.id}.`);

        document.getElementById("description").value = "";

        await loadReportsAndWaterway();
      } catch (error) {
        setStatus("Report submission failed: " + error.message);
      }
    });
  }

  // --------------------------------------------------
  // LOCATION SEARCH & GEOLOCATION (INDEX PAGE)
  // --------------------------------------------------

  const OFFLINE_PRESETS = [
    { name: "Woxsen University (Kamkole)", lat: 17.6435, lon: 77.8012 },
    { name: "Hitech City, Hyderabad", lat: 17.4435, lon: 78.3772 },
    { name: "Gachibowli, Hyderabad", lat: 17.4401, lon: 78.3489 },
    { name: "Hussain Sagar, Hyderabad", lat: 17.4239, lon: 78.4738 },
    { name: "Secunderabad, Telangana", lat: 17.4399, lon: 78.4983 },
    { name: "Charminar, Hyderabad", lat: 17.3616, lon: 78.4747 }
  ];

  const locationInput = document.getElementById("location-search");
  const locationBtn = document.getElementById("location-search-btn");
  const locationResultsEl = document.getElementById("location-results");
  const useMyLocationBtn = document.getElementById("use-my-location-btn");

  function renderLocationResults(items) {
    if (!locationResultsEl) return;

    locationResultsEl.innerHTML = "";
    if (!items || items.length === 0) {
      locationResultsEl.classList.add("hidden");
      return;
    }

    items.slice(0, 5).forEach(function (item) {
      const li = document.createElement("li");
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "location-result-btn";
      btn.textContent = item.label;

      btn.addEventListener("click", function () {
        setSelectedLocation(item.lat, item.lon, item.label, { fly: true });
        locationResultsEl.classList.add("hidden");
        setStatus(`Selected location: ${item.label}`);
      });

      li.appendChild(btn);
      locationResultsEl.appendChild(li);
    });

    locationResultsEl.classList.remove("hidden");
  }

  async function runLocationSearch() {
    if (!locationInput) return;

    const query = locationInput.value.trim();
    if (!query) {
      renderLocationResults([]);
      setStatus("Enter a place name to search.");
      return;
    }

    const qLower = query.toLowerCase();
    const presetMatches = OFFLINE_PRESETS.filter(function (preset) {
      return preset.name.toLowerCase().includes(qLower);
    }).map(function (preset) {
      return { label: `${preset.name} (offline preset)`, lat: preset.lat, lon: preset.lon };
    });

    if (presetMatches.length > 0) {
      renderLocationResults(presetMatches);
      setStatus(`Found ${presetMatches.length} offline preset location(s). Select one below.`);
      return;
    }

    if (locationBtn) {
      locationBtn.disabled = true;
    }
    setStatus("Searching location...");
    renderLocationResults([]);

    try {
      const url =
        "https://nominatim.openstreetmap.org/search?format=jsonv2" +
        `&q=${encodeURIComponent(query)}` +
        "&limit=5&countrycodes=in&viewbox=78.20,17.60,78.60,17.25&bounded=0";

      const response = await fetch(url, {
        headers: { Accept: "application/json" }
      });

      if (!response.ok) {
        throw new Error(`HTTP ${response.status}`);
      }

      const data = await response.json();
      const results = (Array.isArray(data) ? data : [])
        .slice(0, 5)
        .map(function (entry) {
          return {
            label: entry.display_name || `${entry.lat}, ${entry.lon}`,
            lat: Number(entry.lat),
            lon: Number(entry.lon)
          };
        })
        .filter(function (entry) {
          return Number.isFinite(entry.lat) && Number.isFinite(entry.lon);
        });

      if (results.length === 0) {
        renderLocationResults([]);
        setStatus("No matching locations found. Try another search or click the map.");
        return;
      }

      renderLocationResults(results);
      setStatus(`Found ${results.length} location(s). Select one below.`);
    } catch (error) {
      renderLocationResults([]);
      setStatus(
        "Location search failed (offline or service unavailable). " +
        "Try an offline preset (Woxsen, Hitech City, Gachibowli, Hussain Sagar, Secunderabad, Charminar) or click the map."
      );
    } finally {
      if (locationBtn) {
        locationBtn.disabled = false;
      }
    }
  }

  if (locationBtn) {
    locationBtn.addEventListener("click", runLocationSearch);
  }

  if (locationInput) {
    locationInput.addEventListener("keydown", function (event) {
      if (event.key === "Enter") {
        event.preventDefault();
        runLocationSearch();
      }
    });
  }

  if (useMyLocationBtn) {
    useMyLocationBtn.addEventListener("click", function () {
      if (!navigator.geolocation) {
        setStatus("Geolocation is not supported by your browser. Please click the map.");
        return;
      }

      setStatus("Requesting your current location...");
      navigator.geolocation.getCurrentPosition(
        function (pos) {
          setSelectedLocation(
            pos.coords.latitude,
            pos.coords.longitude,
            "Your current location",
            { fly: true }
          );
          if (locationResultsEl) {
            locationResultsEl.classList.add("hidden");
          }
          setStatus("Using your current location.");
        },
        function (err) {
          if (err && err.code === 1) {
            setStatus("Location permission denied. Please allow access or click the map.");
          } else {
            setStatus("Could not determine your location. Please click the map.");
          }
        },
        { enableHighAccuracy: true, timeout: 10000 }
      );
    });
  }

  // --------------------------------------------------
  // INITIAL LOAD
  // --------------------------------------------------

  loadReportsAndWaterway();

})();
