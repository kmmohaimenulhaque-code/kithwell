/* Kithwell frontend: works standalone when /api is unavailable.
   All data falls back to browser localStorage. No external requests. */
(function () {
  "use strict";
  var LS_KEY = "kithwell-local-v1";
  var FSA_CAP_CENTS = 750000;
  var apiAvailable = false;

  function loadLocal() {
    try {
      var raw = localStorage.getItem(LS_KEY);
      if (raw) { return JSON.parse(raw); }
    } catch (e) { /* storage unavailable: start empty */ }
    return { medications: [], handoffs: [], fsa: [], doses: [] };
  }
  function saveLocal(data) {
    try { localStorage.setItem(LS_KEY, JSON.stringify(data)); } catch (e) { /* ignore */ }
  }
  var local = loadLocal();

  function el(id) { return document.getElementById(id); }
  function text(parent, value) {
    var node = document.createTextNode(value == null ? "" : String(value));
    parent.appendChild(node);
    return parent;
  }
  function clear(node) { while (node.firstChild) { node.removeChild(node.firstChild); } }
  function setText(node, value) { clear(node); text(node, value); }

  function api(path, options) {
    return fetch(path, options).then(function (res) {
      if (!res.ok) { throw new Error("HTTP " + res.status); }
      var ct = res.headers.get("content-type") || "";
      if (ct.indexOf("application/json") !== -1) { return res.json(); }
      return res.text();
    });
  }

  function setStatus(msg) { setText(el("api-status"), msg); }

  function renderMeds(meds, warnings) {
    var list = el("med-list");
    clear(list);
    meds.forEach(function (med) {
      var li = document.createElement("li");
      var span = document.createElement("span");
      text(span, (med.name || "") + " — " + (med.dose || "") + " — " + (med.schedule || ""));
      li.appendChild(span);
      var btn = document.createElement("button");
      btn.type = "button";
      btn.className = "btn";
      text(btn, "Log dose taken");
      btn.addEventListener("click", function () { logDose(med); });
      li.appendChild(btn);
      list.appendChild(li);
    });
    var warn = el("ddi-warnings");
    clear(warn);
    (warnings || []).forEach(function (w) {
      var p = document.createElement("p");
      text(p, "Interaction warning: " + w.drugs.join(" + ") + " — " + w.risk + " See: " + (w.citation || ""));
      warn.appendChild(p);
    });
  }

  function loadMeds() {
    api("/api/medications").then(function (data) {
      apiAvailable = true;
      setStatus("Connected to local server");
      renderMeds(data.medications || [], data.ddi_warnings || []);
    }).catch(function () {
      apiAvailable = false;
      setStatus("Offline demo mode — data saved in this browser");
      renderMeds(local.medications, localDdiWarnings());
    });
  }

  function localDdiWarnings() {
    var names = local.medications.map(function (m) { return (m.name || "").toLowerCase(); });
    var pairs = [["warfarin", "ibuprofen"], ["warfarin", "aspirin"], ["sertraline", "tramadol"], ["metoprolol", "verapamil"]];
    var out = [];
    pairs.forEach(function (pair) {
      if (names.indexOf(pair[0]) !== -1 && names.indexOf(pair[1]) !== -1) {
        out.push({ drugs: pair, risk: "Known high-priority interaction — confirm with a pharmacist.", citation: "https://dailymed.nlm.nih.gov/dailymed/" });
      }
    });
    return out;
  }

  function logDose(med) {
    if (apiAvailable && med.id) {
      api("/api/medications/" + med.id + "/dose", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ status: "taken" }) })
        .then(function () { setStatus("Dose logged"); })
        .catch(function () { setStatus("Dose could not be logged on the server"); });
    } else {
      local.doses.push({ name: med.name, status: "taken", at: new Date().toISOString() });
      saveLocal(local);
      setStatus("Dose logged in this browser");
    }
  }

  function parseMedLines(value) {
    return value.split("\n").map(function (line) {
      var parts = line.split(/—| - /);
      return { name: (parts[0] || "").trim(), dose: (parts[1] || "").trim() };
    }).filter(function (m) { return m.name; });
  }

  function localDiff(home, discharge) {
    var homeNames = home.map(function (m) { return m.name.toLowerCase(); });
    var discNames = discharge.map(function (m) { return m.name.toLowerCase(); });
    function byName(list, name) { return list.filter(function (m) { return m.name.toLowerCase() === name; })[0] || {}; }
    var added = discharge.filter(function (m) { return homeNames.indexOf(m.name.toLowerCase()) === -1; });
    var silent = home.filter(function (m) { return discNames.indexOf(m.name.toLowerCase()) === -1; });
    var modified = discharge.filter(function (m) {
      var h = byName(home, m.name.toLowerCase());
      return h.name && (h.dose || "").toLowerCase() !== (m.dose || "").toLowerCase();
    });
    return { added: added, modified: modified, stopped_held: [], silent_omissions: silent, unchanged: [], checklist_72h: [
      { hour: "0-24", task: "Confirm every Silent Omission with the discharging clinician or pharmacist.", done: false },
      { hour: "0-24", task: "Fill new (Added) prescriptions.", done: false },
      { hour: "48-72", task: "Complete the first 72-hour dose log.", done: false }
    ] };
  }

  function renderDiff(diff) {
    var box = el("diff-result");
    clear(box);
    ["added", "modified", "stopped_held", "silent_omissions", "unchanged"].forEach(function (key) {
      var h = document.createElement("h3");
      text(h, key.replace(/_/g, " ") + " (" + ((diff[key] || []).length) + ")");
      box.appendChild(h);
      (diff[key] || []).forEach(function (item) {
        var p = document.createElement("p");
        var label = item.name || (item.discharge && item.discharge.name) || JSON.stringify(item);
        text(p, label + (item.dose ? " — " + item.dose : ""));
        box.appendChild(p);
      });
    });
    var ch = document.createElement("h3");
    text(ch, "72-hour checklist");
    box.appendChild(ch);
    (diff.checklist_72h || []).forEach(function (item) {
      var p = document.createElement("p");
      text(p, item.hour + ": " + item.task);
      box.appendChild(p);
    });
  }

  function renderHandoffs(items) {
    var list = el("handoff-list");
    clear(list);
    items.forEach(function (h) {
      var li = document.createElement("li");
      text(li, "I-PASS: " + (h.illness || "") + " | " + (h.patient || "") + " | " + (h.action || ""));
      list.appendChild(li);
    });
  }

  function renderFsa(entries, spent) {
    var list = el("fsa-list");
    clear(list);
    entries.forEach(function (e) {
      var li = document.createElement("li");
      var amount = e.amount_cents != null ? e.amount_cents / 100 : e.amount;
      text(li, (e.label || "") + " — $" + Number(amount || 0).toFixed(2));
      list.appendChild(li);
    });
    var remaining = (FSA_CAP_CENTS - (spent || 0)) / 100;
    setText(el("fsa-summary"), "Spent $" + ((spent || 0) / 100).toFixed(2) + " of $7,500. Remaining $" + remaining.toFixed(2) + ".");
  }

  function loadHandoffs() {
    api("/api/handoff").then(function (d) { renderHandoffs(d.handoffs || []); })
      .catch(function () { renderHandoffs(local.handoffs); });
  }
  function loadFsa() {
    api("/api/fsa").then(function (d) { renderFsa(d.entries || [], d.spent_cents || 0); })
      .catch(function () {
        var spent = local.fsa.reduce(function (s, e) { return s + Math.round(Number(e.amount || 0) * 100); }, 0);
        renderFsa(local.fsa.map(function (e) { return { label: e.label, amount_cents: Math.round(Number(e.amount || 0) * 100) }; }), spent);
      });
  }

  function extractiveSummary(notes) {
    var emergency = ["chest pain", "cannot breathe", "unconscious", "severe bleeding", "stroke", "overdose"];
    var lower = notes.toLowerCase();
    for (var i = 0; i < emergency.length; i++) {
      if (lower.indexOf(emergency[i]) !== -1) { return "Emergency: call 911 now."; }
    }
    if (/should i (take|stop|start)|what dose should|diagnos/i.test(notes)) {
      return "I cannot give diagnosis or treatment advice. Please ask your clinician or pharmacist.";
    }
    var sentences = notes.split(/(?<=[.!?])\s+/).filter(function (s) { return s.trim(); });
    return sentences.slice(0, 3).join(" ");
  }

  document.addEventListener("DOMContentLoaded", function () {
    var savedTheme = null, savedPersona = null;
    try { savedTheme = localStorage.getItem("kithwell-theme"); savedPersona = localStorage.getItem("kithwell-persona"); } catch (e) {}
    if (savedTheme) { document.documentElement.setAttribute("data-theme", savedTheme); el("theme-select").value = savedTheme; }
    if (savedPersona) { document.documentElement.setAttribute("data-persona", savedPersona); }

    el("theme-select").addEventListener("change", function (ev) {
      document.documentElement.setAttribute("data-theme", ev.target.value);
      try { localStorage.setItem("kithwell-theme", ev.target.value); } catch (e) {}
    });
    el("persona-care").addEventListener("click", function () {
      document.documentElement.setAttribute("data-persona", "care");
      setText(el("mode-note"), "Care Circle Command Center: full controls.");
      try { localStorage.setItem("kithwell-persona", "care"); } catch (e) {}
    });
    el("persona-senior").addEventListener("click", function () {
      document.documentElement.setAttribute("data-persona", "senior");
      setText(el("mode-note"), "Senior Dignity Mode: one primary action per screen, large targets.");
      try { localStorage.setItem("kithwell-persona", "senior"); } catch (e) {}
    });

    el("med-form").addEventListener("submit", function (ev) {
      ev.preventDefault();
      var med = { name: el("med-name").value.trim(), dose: el("med-dose").value.trim(), schedule: el("med-schedule").value.trim() };
      if (!med.name) { return; }
      if (apiAvailable) {
        api("/api/medications", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(med) })
          .then(function () { loadMeds(); }).catch(function () { setStatus("Could not save on the server"); });
      } else {
        local.medications.push(med);
        saveLocal(local);
        renderMeds(local.medications, localDdiWarnings());
      }
      ev.target.reset();
    });

    el("diff-btn").addEventListener("click", function () {
      var home = parseMedLines(el("home-meds").value);
      var discharge = parseMedLines(el("discharge-meds").value);
      if (apiAvailable) {
        api("/api/discharge/diff", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ home_meds: home, discharge_meds: discharge }) })
          .then(renderDiff).catch(function () { renderDiff(localDiff(home, discharge)); });
      } else { renderDiff(localDiff(home, discharge)); }
    });

    el("scribe-btn").addEventListener("click", function () {
      var notes = el("visit-notes").value;
      if (apiAvailable) {
        api("/api/visits", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ title: "Visit", notes: notes }) })
          .then(function (d) { setText(el("scribe-result"), (d.visit && d.visit.scribe && d.visit.scribe.summary) || ""); })
          .catch(function () { setText(el("scribe-result"), extractiveSummary(notes)); });
      } else { setText(el("scribe-result"), extractiveSummary(notes)); }
    });

    el("handoff-form").addEventListener("submit", function (ev) {
      ev.preventDefault();
      var h = { illness: el("h-illness").value, patient: el("h-patient").value, action: el("h-action").value, situation: el("h-situation").value, synthesis: el("h-synthesis").value };
      if (apiAvailable) {
        api("/api/handoff", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(h) })
          .then(function () { loadHandoffs(); }).catch(function () { setStatus("Could not save handoff"); });
      } else { local.handoffs.push(h); saveLocal(local); renderHandoffs(local.handoffs); }
      ev.target.reset();
    });

    el("fsa-form").addEventListener("submit", function (ev) {
      ev.preventDefault();
      var label = el("fsa-label").value.trim();
      var amount = Number(el("fsa-amount").value);
      if (!label || !(amount > 0)) { return; }
      if (apiAvailable) {
        api("/api/fsa", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ label: label, amount_cents: Math.round(amount * 100) }) })
          .then(function () { loadFsa(); }).catch(function () { setStatus("Could not save FSA entry"); });
      } else {
        local.fsa.push({ label: label, amount: amount });
        saveLocal(local);
        loadFsa();
      }
      ev.target.reset();
    });

    function doExport(format) {
      if (apiAvailable) {
        api("/api/export?format=" + format).then(function (data) {
          setText(el("export-output"), typeof data === "string" ? data : JSON.stringify(data, null, 2));
        }).catch(function () { setText(el("export-output"), "Export failed."); });
      } else {
        var meds = local.medications;
        if (format === "csv") {
          setText(el("export-output"), "name,dose,schedule\n" + meds.map(function (m) { return [m.name, m.dose, m.schedule].join(","); }).join("\n"));
        } else if (format === "markdown") {
          setText(el("export-output"), "# Kithwell Care Binder\n\n" + meds.map(function (m) { return "- " + m.name + " " + (m.dose || ""); }).join("\n"));
        } else {
          setText(el("export-output"), JSON.stringify({ resourceType: "Bundle", type: "collection", entry: meds.map(function (m) { return { resource: { resourceType: "MedicationStatement", status: "active", medicationCodeableConcept: { text: m.name } } }; }) }, null, 2));
        }
      }
    }
    el("export-fhir").addEventListener("click", function () { doExport("fhir"); });
    el("export-md").addEventListener("click", function () { doExport("markdown"); });
    el("export-csv").addEventListener("click", function () { doExport("csv"); });

    loadMeds();
    loadHandoffs();
    loadFsa();

    if ("serviceWorker" in navigator) {
      navigator.serviceWorker.register("sw.js").catch(function () { /* offline demo: ignore */ });
    }
  });
})();
