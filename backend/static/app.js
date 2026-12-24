(() => {
  "use strict";

  const state = {
    sessionId: null,
    analysis: null,
    plan: null,
    lastRequest: null,
    selectedNodeId: null,
  };

  const el = (id) => document.getElementById(id);
  const esc = (value) =>
    String(value ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");

  // Safe inline formatter: escapes ALL HTML first, then wraps `backticked` symbols in <code>.
  const formatBackticks = (text) =>
    esc(text).replace(/`([^`]+)`/g, "<code>$1</code>");

  // Allow clean wrapping after `/` or `.` without breaking mid-identifier.
  const escPath = (value) =>
    esc(value).replace(/\//g, "/<wbr>").replace(/\./g, ".<wbr>");

  // Allow long evidence tokens like `[calls/field_type/instantiates]` to wrap cleanly.
  const escReason = (value) =>
    esc(value).replace(/\//g, "/<wbr>");

  function setStatus(id, kind, msg) {
    const box = el(id);
    if (!msg) {
      box.className = "status-box hidden";
      box.textContent = "";
      return;
    }
    box.className = `status-box ${kind}`;
    box.textContent = msg;
  }

  function show(id, visible) {
    el(id).classList.toggle("hidden", !visible);
  }

  async function apiJson(url, opts = {}) {
    const resp = await fetch(url, opts);
    let data = null;
    try {
      data = await resp.json();
    } catch {
      data = null;
    }
    if (!resp.ok) {
      const detail = (data && (data.detail || data.message)) || `Request failed (HTTP ${resp.status}).`;
      throw new Error(detail);
    }
    return data;
  }

  // Tabs
  document.querySelectorAll(".tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab").forEach((b) => {
        b.classList.remove("active");
        b.setAttribute("aria-selected", "false");
      });
      btn.classList.add("active");
      btn.setAttribute("aria-selected", "true");
      const target = btn.dataset.tab;
      show("tab-path", target === "path");
      show("tab-upload", target === "upload");
      setStatus("repo-status", "", "");
    });
  });

  // Analyze handlers
  function onRepositoryLoaded(data) {
    state.sessionId = data.session_id;
    state.analysis = data;
    state.plan = null;
    state.selectedNodeId = null;

    show("empty-hint", false);
    show("step-overview", true);
    show("step-change", true);
    show("step-graph", true);
    show("step-clarify", false);
    show("step-results", false);
    setStatus("plan-status", "", "");

    el("repo-name").textContent = data.repo_name;
    const gitBadge = el("repo-git-badge");
    if (data.is_git_repo) {
      gitBadge.className = "pill pill-ok";
      gitBadge.textContent = "Git Repo (co-change enabled)";
    } else {
      gitBadge.className = "pill pill-warn";
      gitBadge.textContent = "Non-Git (no co-change history)";
    }

    const s = data.summary || {};
    const kpis = [
      ["Java Files", s.java_files_parsed ?? data.java_files_found ?? 0],
      ["Prod Classes", s.num_prod_classes ?? 0],
      ["Test Classes", s.num_test_classes ?? 0],
      ["Class Edges", s.num_class_edges ?? 0],
      ["Packages", s.num_packages ?? 0],
      ["Co-Change Edges", s.num_co_change_edges ?? 0],
    ];
    el("repo-kpis").innerHTML = kpis
      .map(([lbl, val]) => `<div class="kpi"><div class="kpi-label">${esc(lbl)}</div><div class="kpi-value">${esc(val)}</div></div>`)
      .join("");

    const warnBox = el("repo-warnings");
    if (data.warnings && data.warnings.length) {
      warnBox.innerHTML = data.warnings.map((w) => `<div>• ${esc(w)}</div>`).join("");
      show("repo-warnings", true);
    } else {
      show("repo-warnings", false);
    }

    renderGraph();
    setStatus("repo-status", "ok", `Analyzed "${data.repo_name}" successfully.`);
  }

  el("form-path").addEventListener("submit", async (evt) => {
    evt.preventDefault();
    const repoPath = el("input-repo-path").value.trim();
    if (!repoPath) {
      setStatus("repo-status", "error", "Please enter a local Java repository path.");
      return;
    }
    const btn = el("btn-analyze-path");
    btn.disabled = true;
    setStatus("repo-status", "loading", "Scanning Java files and building architecture graph...");
    try {
      const data = await apiJson("/api/analyze/path", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ repo_path: repoPath }),
      });
      onRepositoryLoaded(data);
    } catch (err) {
      setStatus("repo-status", "error", err.message);
    } finally {
      btn.disabled = false;
    }
  });

  el("form-upload").addEventListener("submit", async (evt) => {
    evt.preventDefault();
    const fileInput = el("input-repo-zip");
    if (!fileInput.files || !fileInput.files.length) {
      setStatus("repo-status", "error", "Please choose a .zip file first.");
      return;
    }
    const fd = new FormData();
    fd.append("file", fileInput.files[0]);
    const btn = el("btn-analyze-upload");
    btn.disabled = true;
    setStatus("repo-status", "loading", "Validating ZIP archive safely and analyzing Java files...");
    try {
      const data = await apiJson("/api/analyze/upload", { method: "POST", body: fd });
      onRepositoryLoaded(data);
    } catch (err) {
      setStatus("repo-status", "error", err.message);
    } finally {
      btn.disabled = false;
    }
  });

  // Plan submission (reusable for candidate override click)
  async function submitPlan(targetClasses = null) {
    if (!state.sessionId) return;
    const change = el("input-change").value.trim();
    if (!change) {
      setStatus("plan-status", "error", "Please describe the planned code change.");
      return;
    }
    const reqBody = {
      change,
      max_hops: Number(el("select-hops").value),
      include_inferred: el("check-inferred").checked,
      target_classes: targetClasses,
    };
    state.lastRequest = reqBody;

    const btn = el("btn-plan");
    btn.disabled = true;
    setStatus("plan-status", "loading", "Matching targets and tracing dependencies...");
    show("step-clarify", false);
    show("step-results", false);
    try {
      const data = await apiJson(`/api/sessions/${state.sessionId}/plan`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(reqBody),
      });
      state.plan = data;
      if (data.analysis_status === "complete") {
        setStatus("plan-status", "ok", "Impact analysis complete.");
        if (data.direct_targets && data.direct_targets.length) {
          state.selectedNodeId = data.direct_targets[0].qualified_name;
          inspectNode(state.selectedNodeId);
        }
        renderResults(data);
      } else {
        setStatus("plan-status", "", "");
        renderClarification(data);
      }
      renderGraph();
    } catch (err) {
      setStatus("plan-status", "error", err.message);
    } finally {
      btn.disabled = false;
    }
  }

  el("form-plan").addEventListener("submit", (evt) => {
    evt.preventDefault();
    submitPlan(null);
  });

  function renderClarification(data) {
    show("step-clarify", true);
    el("clarify-message").innerHTML = formatBackticks(
      data.clarification_message || "Please pick the target class you plan to modify."
    );
    const list = el("clarify-candidates");
    const cands = (data.match_result && data.match_result.candidates) || [];
    if (!cands.length) {
      list.innerHTML = `<p class="empty-row">No matching classes found. Mention a Java class or method name (e.g., <code>AuthService</code>).</p>`;
      return;
    }
    list.innerHTML = cands
      .map(
        (c) => `
        <div class="candidate-row">
          <div>
            <strong><code class="mono">${esc(c.qualified_name)}</code></strong>
            <span class="pill ${c.confidence === "high" ? "pill-ok" : "pill-warn"}">${esc(c.confidence)} (${Number(c.score).toFixed(2)})</span>
            ${c.is_test_class ? '<span class="pill pill-test">test</span>' : ""}
            <div class="hint">${esc(c.file_path)} — ${esc((c.reasons || []).join("; "))}</div>
          </div>
          <button type="button" class="btn btn-secondary btn-sm btn-pick-target" data-cls="${esc(c.qualified_name)}">Use This Class</button>
        </div>`
      )
      .join("");
    list.querySelectorAll(".btn-pick-target").forEach((btn) => {
      btn.addEventListener("click", () => submitPlan([btn.dataset.cls]));
    });
  }

  function renderResults(plan) {
    show("step-results", true);
    const pr = plan.propagation_risk ? Number(plan.propagation_risk.score).toFixed(2) : "n/a";
    const pkgs = (plan.affected_packages || []).map((p) => p || "<default>").join(", ") || "none";
    const overrideBadge =
      plan.target_source === "explicit_override"
        ? `<span class="pill pill-target">Manual Target Selected</span>`
        : `<span class="pill pill-ok">Matched Automatically</span>`;
    el("results-summary-bar").innerHTML = `
      ${overrideBadge}
      <span><strong>Targets:</strong> ${esc((plan.direct_targets || []).length)}</span>
      <span><strong>Direct syntax:</strong> ${esc((plan.syntax_direct_impacts || []).length)}</span>
      <span><strong>Inferred:</strong> ${esc((plan.inferred_heuristic_impacts || []).length)}</span>
      <span><strong>Co-change (separate):</strong> ${esc((plan.historical_co_change || []).length)}</span>
      <span><strong>Recommended tests:</strong> ${esc((plan.recommended_tests || []).length)}</span>
      <span><strong>Propagation risk proxy:</strong> <code>${esc(pr)}</code></span>
      <span><strong>Packages:</strong> <code>${esc(pkgs)}</code></span>
    `;

    // Direct targets
    el("section-targets").innerHTML =
      `<h3><span class="pill pill-target">Target</span> Directly Targeted Components</h3>` +
      (plan.direct_targets || [])
        .map(
          (t) => `
          <div class="status-box" style="margin-top:6px">
            <strong><code>${esc(t.qualified_name)}</code></strong> <span class="muted">(${esc(t.file_path)})</span>
            · Baseline risk proxy: <code>${Number(t.component_risk.score).toFixed(2)}</code>
            <div class="hint">${esc((t.component_risk.evidence_reasons || []).join("; ") || "Minimal structural signals")}.
            Missing: ${esc((t.component_risk.missing_inputs || []).join(", ") || "none")}.</div>
          </div>`
        )
        .join("");

    // Syntax direct
    el("section-syntax").innerHTML =
      `<h3><span class="pill pill-syntax">syntax_direct</span> Direct Syntax Dependencies</h3>` +
      buildImpactTable(plan.syntax_direct_impacts, "No direct syntax dependents found within the configured hop limit.");

    // Inferred
    el("section-inferred").innerHTML =
      `<h3><span class="pill pill-inferred">inferred_heuristic</span> Inferred Heuristic Relationships (Verify Manually)</h3>` +
      buildImpactTable(plan.inferred_heuristic_impacts, "No inferred heuristic relationships found (or disabled).");

    // Co-change
    const cc = plan.historical_co_change || [];
    el("section-cochange").innerHTML =
      `<h3><span class="pill pill-cochange">historical_cochange</span> Historical Git Co-Change (Separate From Code Dependencies)</h3>` +
      (cc.length
        ? `<div class="table-wrap"><table><thead><tr><th>Class</th><th>File</th><th>Related Target</th><th>Commits</th><th>Jaccard</th><th>Note</th></tr></thead><tbody>` +
          cc
            .map(
              (c) => `<tr><td><code>${escPath(c.qualified_name)}</code></td><td><code>${escPath(c.file_path)}</code></td><td><code>${escPath(c.related_changed_class)}</code></td><td>${esc(c.co_change_count)}</td><td>${Number(c.jaccard).toFixed(2)}</td><td>${esc(c.note)}</td></tr>`
            )
            .join("") +
          `</tbody></table></div>`
        : `<p class="empty-row">${state.analysis.is_git_repo ? "No repeated Git co-changes met threshold." : "Unavailable (not a Git repository)."}</p>`);

    // Tests
    const tests = plan.recommended_tests || [];
    el("section-tests").innerHTML = tests.length
      ? `<div class="table-wrap"><table><thead><tr><th>Rank</th><th>Test Class</th><th>File</th><th>Tier</th><th>Provenance</th><th>Reason</th></tr></thead><tbody>` +
        tests
          .map((t) => {
            const pill =
              t.provenance === "syntax_direct"
                ? "pill-syntax"
                : t.provenance === "inferred_heuristic"
                ? "pill-inferred"
                : "pill-warn";
            return `<tr><td>${esc(t.rank)}</td><td><code>${escPath(t.test_name)}</code></td><td><code>${escPath(t.file_path)}</code></td><td><code>${esc(t.tier_label)}</code></td><td><span class="pill ${pill}">${esc(t.provenance)}</span></td><td class="reason-cell">${escReason(t.reason)}</td></tr>`;
          })
          .join("") +
        `</tbody></table></div>`
      : `<p class="empty-row">No relevant test classes could be mapped automatically.</p>`;

    el("section-test-notes").innerHTML = (plan.test_mapping_notes || []).map((n) => `<div>• ${esc(n)}</div>`).join("");
    el("section-limitations").innerHTML = (plan.limitations || []).map((l) => `<li>${esc(l)}</li>`).join("");
    el("raw-markdown").textContent = plan.markdown_report || "";
  }

  function buildImpactTable(items, emptyText) {
    if (!items || !items.length) return `<p class="empty-row">${esc(emptyText)}</p>`;
    return (
      `<div class="table-wrap"><table><thead><tr><th>Class</th><th>File</th><th>Hop</th><th>Tier</th><th>Traceable Evidence Path</th></tr></thead><tbody>` +
      items
        .map(
          (i) => `<tr><td><code>${escPath(i.qualified_name)}</code></td><td><code>${escPath(i.file_path)}</code></td><td>${esc(i.distance)}</td><td><code>${esc(i.impact_tier)}</code></td><td class="reason-cell">${escReason(i.reason)}</td></tr>`
        )
        .join("") +
      `</tbody></table></div>`
    );
  }

  // Downloads
  async function downloadReport(format) {
    if (!state.sessionId || !state.lastRequest) return;
    try {
      const resp = await fetch(`/api/sessions/${state.sessionId}/report`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...state.lastRequest, format }),
      });
      if (!resp.ok) throw new Error(`Download failed (HTTP ${resp.status})`);
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `codeguard-${state.analysis.repo_name}-report.${format === "json" ? "json" : "md"}`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setStatus("plan-status", "error", err.message);
    }
  }
  el("btn-download-md").addEventListener("click", () => downloadReport("markdown"));
  el("btn-download-json").addEventListener("click", () => downloadReport("json"));

  // Interactive SVG graph (deterministic layered layout, zero external libs)
  ["toggle-tests", "toggle-inferred", "toggle-cochange"].forEach((id) =>
    el(id).addEventListener("change", renderGraph)
  );

  function nodeRole(id, node) {
    if (!state.plan || state.plan.analysis_status !== "complete") {
      return node.is_test ? "test" : "neutral";
    }
    const targetIds = new Set((state.plan.direct_targets || []).map((t) => t.qualified_name));
    const synIds = new Set((state.plan.syntax_direct_impacts || []).map((t) => t.qualified_name));
    const infIds = new Set((state.plan.inferred_heuristic_impacts || []).map((t) => t.qualified_name));
    const recIds = new Set((state.plan.recommended_tests || []).map((t) => t.test_name));
    if (targetIds.has(id)) return "target";
    if (synIds.has(id)) return "syntax";
    if (infIds.has(id)) return "inferred";
    if (recIds.has(id)) return "test-rec";
    return node.is_test ? "test" : "neutral";
  }

  function renderGraph() {
    const svg = el("arch-svg");
    if (!state.analysis || !state.analysis.graph) {
      svg.innerHTML = "";
      return;
    }
    const showTests = el("toggle-tests").checked;
    const showInferred = el("toggle-inferred").checked;
    const showCoChange = el("toggle-cochange").checked;
    const g = state.analysis.graph;
    const maxDisplay = 40;
    const allNodes = g.nodes.filter((n) => showTests || !n.is_test).slice(0, maxDisplay);
    const nodeIds = new Set(allNodes.map((n) => n.id));
    const hasPlan = !!(state.plan && state.plan.analysis_status === "complete");

    // Deterministic column placement:
    // - After plan: group by impact role (target -> syntax -> inferred -> neutral -> test)
    // - Initial view (pre-plan): group production classes by package so edges spread horizontally
    let columns = [];
    if (hasPlan) {
      const buckets = { target: [], syntax: [], inferred: [], neutral: [], test: [] };
      allNodes.forEach((n) => {
        const r = nodeRole(n.id, n);
        if (r === "target") buckets.target.push(n);
        else if (r === "syntax") buckets.syntax.push(n);
        else if (r === "inferred") buckets.inferred.push(n);
        else if (r === "test" || r === "test-rec") buckets.test.push(n);
        else buckets.neutral.push(n);
      });
      columns = [buckets.target, buckets.syntax, buckets.inferred, buckets.neutral, buckets.test].filter(
        (b) => b.length > 0
      );
    } else {
      const byPkg = new Map();
      const tests = [];
      allNodes.forEach((n) => {
        if (n.is_test) {
          tests.push(n);
        } else {
          const pkg = n.package || "<default>";
          if (!byPkg.has(pkg)) byPkg.set(pkg, []);
          byPkg.get(pkg).push(n);
        }
      });
      columns = [...byPkg.keys()].sort().map((k) => byPkg.get(k));
      if (tests.length) columns.push(tests);
    }

    const width = Math.max(820, columns.length * 195);
    const maxColLen = Math.max(...columns.map((c) => c.length), 1);
    const height = Math.max(360, maxColLen * 72 + 70);
    svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
    svg.style.height = `${Math.min(height, 560)}px`;

    // Lightweight neighbor-barycenter sort inside each column to reduce edge crossings
    const colOf = {};
    columns.forEach((col, ci) => col.forEach((n) => { colOf[n.id] = ci; }));
    const initialY = {};
    columns.forEach((col) => {
      col.forEach((n, ri) => { initialY[n.id] = (ri + 0.5) / col.length; });
    });
    const adj = {};
    allNodes.forEach((n) => { adj[n.id] = []; });
    g.edges.forEach((e) => {
      if (nodeIds.has(e.source) && nodeIds.has(e.target) && colOf[e.source] !== colOf[e.target]) {
        adj[e.source].push(e.target);
        adj[e.target].push(e.source);
      }
    });
    columns.forEach((col) => {
      col.sort((a, b) => {
        const score = (n) => {
          const nbrs = adj[n.id];
          if (!nbrs.length) return initialY[n.id];
          return nbrs.reduce((s, id) => s + initialY[id], 0) / nbrs.length;
        };
        return score(a) - score(b) || a.label.localeCompare(b.label);
      });
    });

    const pos = {};
    columns.forEach((col, ci) => {
      const x = ((ci + 0.5) * width) / columns.length;
      col.forEach((n, ri) => {
        const y = ((ri + 0.5) * (height - 46)) / col.length + 23;
        pos[n.id] = { x, y, node: n, role: nodeRole(n.id, n), col: ci };
      });
    });

    const colorMap = {
      target: "#4338ca",
      syntax: "#047857",
      inferred: "#b45309",
      "test-rec": "#0369a1",
      test: "#64748b",
      neutral: "#334155",
    };

    const parts = [
      `<defs><marker id="arrow" markerWidth="7" markerHeight="6" refX="7" refY="3" orient="auto"><path d="M0,0 L7,3 L0,6 Z" fill="#64748b"/></marker></defs>`,
    ];

    const curvePath = (a, b, idx) => {
      const dx = b.x - a.x;
      const dy = b.y - a.y;
      const spread = ((idx % 3) - 1) * 18;
      if (Math.abs(a.col - b.col) === 0) {
        // Same-column edge bows gently to the right to avoid cutting through sibling nodes
        const cx = a.x + 92 + Math.abs(dy) * 0.14;
        const cy = (a.y + b.y) / 2;
        return `M${a.x + 62},${a.y} Q${cx},${cy} ${b.x + 62},${b.y}`;
      }
      const goRight = dx >= 0;
      const x1 = goRight ? a.x + 62 : a.x - 62;
      const x2 = goRight ? b.x - 62 : b.x + 62;
      const mx = (x1 + x2) / 2;
      // Arc multi-column jumps gently above/below intermediate columns
      const hopArc = Math.abs(a.col - b.col) > 1 ? -46 - Math.abs(spread) : spread;
      const my = (a.y + b.y) / 2 + hopArc;
      return `M${x1},${a.y} Q${mx},${my} ${x2},${b.y}`;
    };

    // Structural & inferred edges (drawn beneath nodes)
    g.edges.forEach((e, idx) => {
      if (!nodeIds.has(e.source) || !nodeIds.has(e.target)) return;
      if (e.provenance === "inferred_heuristic" && !showInferred) return;
      const a = pos[e.source];
      const b = pos[e.target];
      const stroke = e.provenance === "inferred_heuristic" ? "#d97706" : "#64748b";
      const dash = e.provenance === "inferred_heuristic" ? `stroke-dasharray="5,4"` : "";
      parts.push(
        `<path d="${curvePath(a, b, idx)}" fill="none" stroke="${stroke}" stroke-width="1.5" ${dash} marker-end="url(#arrow)" opacity="0.78"/>`
      );
    });

    // Historical co-change edges (dashed violet, no arrow)
    if (showCoChange) {
      (g.co_change_edges || []).forEach((e, idx) => {
        if (!nodeIds.has(e.source) || !nodeIds.has(e.target)) return;
        const a = pos[e.source];
        const b = pos[e.target];
        parts.push(
          `<path d="${curvePath(a, b, idx + 1)}" fill="none" stroke="#7c3aed" stroke-width="1.6" stroke-dasharray="3,4" opacity="0.82"/>`
        );
      });
    }

    // Nodes
    Object.values(pos).forEach(({ x, y, node, role }) => {
      const fill = colorMap[role] || "#334155";
      const isSel = state.selectedNodeId === node.id;
      const label = node.label.length > 18 ? node.label.slice(0, 16) + "…" : node.label;
      parts.push(
        `<g class="graph-node" data-id="${esc(node.id)}" style="cursor:pointer">` +
          `<rect x="${x - 62}" y="${y - 16}" width="124" height="32" rx="7" fill="${fill}" stroke="${isSel ? "#111827" : "#ffffff"}" stroke-width="${isSel ? 3 : 1.5}"/>` +
          `<text x="${x}" y="${y + 4}" text-anchor="middle" fill="#ffffff" font-size="11" font-weight="600">${esc(label)}</text>` +
          `</g>`
      );
    });

    if (g.nodes.length > maxDisplay) {
      parts.push(
        `<text x="12" y="${height - 10}" fill="#64748b" font-size="11">Showing first ${maxDisplay} of ${g.nodes.length} classes for clarity.</text>`
      );
    }

    svg.innerHTML = parts.join("");
    svg.querySelectorAll(".graph-node").forEach((gn) => {
      gn.addEventListener("click", () => {
        state.selectedNodeId = gn.dataset.id;
        inspectNode(gn.dataset.id);
        renderGraph();
      });
    });
  }

  function inspectNode(nodeId) {
    const g = state.analysis.graph;
    const node = g.nodes.find((n) => n.id === nodeId);
    if (!node) return;
    const incoming = g.edges.filter((e) => e.target === nodeId);
    const outgoing = g.edges.filter((e) => e.source === nodeId);
    const co = (g.co_change_edges || []).filter((e) => e.source === nodeId || e.target === nodeId);
    const fmtEdge = (e, label) =>
      `<li><code>${esc(label.split(".").pop())}</code> <span class="muted">(${esc(e.provenance)})</span></li>`;

    el("node-inspector").innerHTML = `
      <h3><code>${esc(node.label)}</code></h3>
      <div><strong>Qualified:</strong> <code>${escPath(node.id)}</code></div>
      <div><strong>File:</strong> <code>${escPath(node.file_path)}</code></div>
      <div><strong>Role:</strong> ${node.is_test ? "Test class" : "Production class"}</div>
      <div><strong>Coupling:</strong> Ca=${esc(node.ca)}, Ce=${esc(node.ce)}, Methods=${esc(node.methods_count)}</div>
      <div style="margin-top:8px"><strong>Dependents (${incoming.length}):</strong>
        ${incoming.length ? `<ul>${incoming.map((e) => fmtEdge(e, e.source)).join("")}</ul>` : '<span class="muted"> none</span>'}
      </div>
      <div style="margin-top:6px"><strong>Depends on (${outgoing.length}):</strong>
        ${outgoing.length ? `<ul>${outgoing.map((e) => fmtEdge(e, e.target)).join("")}</ul>` : '<span class="muted"> none</span>'}
      </div>
      <div style="margin-top:6px"><strong>Co-change (${co.length}):</strong>
        ${co.length ? `<ul>${co.map((e) => `<li><code>${esc((e.source === nodeId ? e.target : e.source).split(".").pop())}</code> (${esc(e.co_change_count)} commits)</li>`).join("")}</ul>` : '<span class="muted"> none</span>'}
      </div>
    `;
  }
})();
