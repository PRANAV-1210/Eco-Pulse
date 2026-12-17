/* OWNER: Pranav - plain JS + Leaflet */
(function () {
  const DEFAULT_CENTER = [12.9716, 77.5946];
  const page = document.body.dataset.page;
  const statusEl = document.getElementById("status-msg");

  function setStatus(msg) {
    if (statusEl) {
      statusEl.textContent = msg;
    }
  }

  const mapEl = document.getElementById("map");
  let map = null;
  let reportLayer = null;
  let analysisLayer = null;

  if (mapEl && typeof L !== "undefined") {
    map = L.map("map").setView(DEFAULT_CENTER, 14);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 19,
    }).addTo(map);
    reportLayer = L.layerGroup().addTo(map);
    analysisLayer = L.layerGroup().addTo(map);

    if (page === "index") {
      map.on("click", (evt) => {
        const latInput = document.getElementById("lat");
        const lonInput = document.getElementById("lon");
        if (latInput && lonInput) {
          latInput.value = evt.latlng.lat.toFixed(6);
          lonInput.value = evt.latlng.lng.toFixed(6);
        }
      });
    }
  }

  async function fetchJson(url, options) {
    const res = await fetch(url, options);
    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.error || `Request failed (${res.status})`);
    }
    return data;
  }

  function renderReports(reports) {
    if (reportLayer) {
      reportLayer.clearLayers();
      reports.forEach((rep) => {
        L.circleMarker([rep.lat, rep.lon], {
          radius: 7,
          color: "#1f6f50",
          fillColor: "#2d936c",
          fillOpacity: 0.85,
        })
          .bindPopup(
            `<strong>${rep.id}</strong><br>${rep.category} (${rep.symptom})<br>${rep.description || ""}`
          )
          .addTo(reportLayer);
      });
    }

    const countEl = document.getElementById("report-count");
    const listEl = document.getElementById("report-list");
    if (countEl) {
      countEl.textContent = String(reports.length);
    }
    if (listEl) {
      listEl.innerHTML = "";
      reports.forEach((rep) => {
        const li = document.createElement("li");
        li.textContent = `${rep.id} | ${rep.category} | ${rep.symptom} | (${rep.lat.toFixed(4)}, ${rep.lon.toFixed(4)})`;
        listEl.appendChild(li);
      });
    }
  }

  async function loadReportsAndWaterway() {
    try {
      const [reports, waterway] = await Promise.all([
        fetchJson("/api/reports"),
        fetchJson("/api/waterway"),
      ]);
      renderReports(reports);

      if (map && Array.isArray(waterway) && waterway.length > 0) {
        const coords = [];
        waterway.forEach((node) => {
          if (typeof node.lat === "number" && typeof node.lon === "number") {
            coords.push([node.lat, node.lon]);
            L.circleMarker([node.lat, node.lon], {
              radius: 5,
              color: "#2b6cb0",
              fillColor: "#63b3ed",
              fillOpacity: 0.8,
            })
              .bindPopup(`Waterway Node: ${node.name || node.node_id || "node"}`)
              .addTo(map);
          }
        });
        if (coords.length > 1) {
          L.polyline(coords, { color: "#2b6cb0", weight: 2, dashArray: "4 4" }).addTo(map);
        }
      }
    } catch (err) {
      setStatus(err.message);
    }
  }

  async function seedDemo() {
    try {
      const res = await fetchJson("/api/demo/seed", { method: "POST" });
      setStatus(`Loaded ${res.seeded} synthetic demo reports.`);
      await loadReportsAndWaterway();
    } catch (err) {
      setStatus(err.message);
    }
  }

  function renderEngineResult(result) {
    const priorityBox = document.getElementById("priority-box");
    const clustersBox = document.getElementById("clusters-box");
    const candidatesBox = document.getElementById("candidates-box");
    const notesBox = document.getElementById("notes-box");

    if (priorityBox) {
      const p = result.priority || { score: 0, level: "Low", factors: [] };
      const factorItems = (p.factors || [])
        .map((f) => `<li>${f.name} (+${f.points}): ${f.explanation}</li>`)
        .join("");
      priorityBox.innerHTML = `
        <p><strong>Priority Level:</strong> ${p.level} (${p.score}/100) &mdash; <em>Engine ${result.engine_version}</em></p>
        ${factorItems ? `<ul>${factorItems}</ul>` : "<p>No priority factors returned yet.</p>"}
      `;
    }

    if (clustersBox) {
      const clusters = result.clusters || [];
      clustersBox.innerHTML = clusters.length
        ? clusters
            .map(
              (c) =>
                `<div><strong>${c.cluster_id}</strong> (${c.category_group}) — ${c.report_ids.length} reports</div>`
            )
            .join("")
        : "<p>No suspected clusters returned (0 clusters).</p>";
    }

    if (candidatesBox) {
      const candidates = result.candidates || [];
      candidatesBox.innerHTML = candidates.length
        ? candidates
            .map(
              (cand) =>
                `<div><strong>${cand.name}</strong> (${cand.node_id}) — Score ${cand.score}/100</div>`
            )
            .join("")
        : "<p>No candidate source locations returned (0 candidates).</p>";
    }

    if (notesBox) {
      const assumptions = result.assumptions || [];
      const warnings = result.warnings || [];
      notesBox.innerHTML = `
        <p><strong>Assumptions (${assumptions.length}):</strong> ${assumptions.join("; ") || "None"}</p>
        <p><strong>Warnings (${warnings.length}):</strong> ${warnings.join("; ") || "None"}</p>
      `;
    }

    if (analysisLayer) {
      analysisLayer.clearLayers();
      (result.clusters || []).forEach((c) => {
        if (c.hotspot && typeof c.hotspot.lat === "number" && typeof c.hotspot.lon === "number") {
          L.circle([c.hotspot.lat, c.hotspot.lon], {
            radius: 180,
            color: "#c05621",
            fillColor: "#ed8936",
            fillOpacity: 0.25,
          })
            .bindPopup(`Suspected Cluster ${c.cluster_id} (${c.category_group})`)
            .addTo(analysisLayer);
        }
      });
      (result.candidates || []).forEach((cand) => {
        L.marker([cand.lat, cand.lon])
          .bindPopup(`Candidate Lead: ${cand.name} (Score ${cand.score}/100)`)
          .addTo(analysisLayer);
      });
    }
  }

  async function runReconstruction() {
    try {
      const result = await fetchJson("/api/reconstruct", { method: "POST" });
      renderEngineResult(result);
      setStatus(`Reconstruction complete (engine ${result.engine_version}).`);
    } catch (err) {
      setStatus(err.message);
    }
  }

  const seedBtn = document.getElementById("seed-demo-btn");
  if (seedBtn) {
    seedBtn.addEventListener("click", seedDemo);
  }

  const reconstructBtn = document.getElementById("reconstruct-btn");
  if (reconstructBtn) {
    reconstructBtn.addEventListener("click", runReconstruction);
  }

  const form = document.getElementById("report-form");
  if (form) {
    form.addEventListener("submit", async (evt) => {
      evt.preventDefault();
      const severityRaw = document.getElementById("severity").value;
      const payload = {
        reporter_id: document.getElementById("reporter_id").value,
        lat: parseFloat(document.getElementById("lat").value),
        lon: parseFloat(document.getElementById("lon").value),
        category: document.getElementById("category").value,
        symptom: document.getElementById("symptom").value,
        severity: severityRaw === "" ? null : parseInt(severityRaw, 10),
        description: document.getElementById("description").value,
        has_photo: document.getElementById("has_photo").checked,
      };
      try {
        const created = await fetchJson("/api/reports", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        setStatus(`Saved report ${created.id}.`);
        document.getElementById("description").value = "";
        await loadReportsAndWaterway();
      } catch (err) {
        setStatus(err.message);
      }
    });
  }

  loadReportsAndWaterway();
})();
