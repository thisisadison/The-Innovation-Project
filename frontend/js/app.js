/* The Innovation — Editorial Analytics Frontend (Lean Zero-Repetition Edition) */

(() => {
  "use strict";

  const PALETTE = {
    teal: "#0d9488",
    blue: "#2563eb",
    indigo: "#4f46e5",
    amber: "#d97706",
    rose: "#e11d48",
    emerald: "#059669",
    slate: "#64748b",
    macro: {
      "Original Research": "#0d9488",
      "Review & Synthesis": "#2563eb",
      "Opinion & Commentary": "#f59e0b",
      "News & Features": "#8b5cf6",
      Other: "#94a3b8",
    },
    series: [
      "#0d9488", "#2563eb", "#f59e0b", "#e11d48", "#7c3aed",
      "#059669", "#0891b2", "#ea580c", "#4f46e5", "#db2777",
      "#65a30d", "#0284c7", "#9333ea", "#ca8a04", "#475569",
    ],
  };

  const TAB_META = {
    overview: {
      title: "Overview",
      subtitle: "Portfolio growth and headline KPIs across The Innovation family",
    },
    journals: {
      title: "Journal Comparison",
      subtitle: "Side-by-side internal benchmarks and editorial mix across all 15 journals",
    },
    collections: {
      title: "Collections & Themes",
      subtitle: "Curated Virtual Collections (I–XV) and Journal × Collection heatmap",
    },
    wechat: {
      title: "WeChat Dissemination",
      subtitle: "Promotion coverage, release timing, and actionable editorial queue",
    },
    publications: {
      title: "Publications Explorer",
      subtitle: "Search, filter, and export the full catalog with clickable DOIs",
    },
    quality: {
      title: "Data Quality Audit",
      subtitle: "Normalized Excel anomalies pinned to exact sheet & row numbers",
    },
  };

  const state = {
    activeTab: "overview",
    filterOptions: null,
    filters: {
      yearFrom: "",
      yearTo: "",
      scope: "ALL",
      includePlanned: true,
    },
    journalSort: { key: "total_publications", dir: "desc" },
    journalData: null,
    categoryData: null,
    catMode: "pct",
    wechatData: null,
    wechatQueueMode: "pending",
    qualityData: null,
    pubState: {
      q: "",
      category: "",
      collection: "",
      wechatStatus: "",
      page: 1,
      pageSize: 25,
    },
    charts: {},
    dirtyTabs: new Set(Object.keys(TAB_META)),
  };

  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => Array.from(document.querySelectorAll(sel));

  function esc(val) {
    if (val === null || val === undefined) return "";
    return String(val)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  }

  function fmtNum(n) {
    if (n === null || n === undefined) return "—";
    return Number(n).toLocaleString("en-US");
  }

  function fmtPct(n) {
    if (n === null || n === undefined) return "—";
    return `${Number(n).toFixed(1)}%`;
  }

  function getChart(id) {
    const el = document.getElementById(id);
    if (!el) return null;
    if (!state.charts[id]) {
      state.charts[id] = window.echarts.init(el);
    }
    return state.charts[id];
  }

  function toolboxSave(filename) {
    return {
      right: 6,
      top: 0,
      feature: {
        saveAsImage: {
          title: "Save PNG",
          name: filename,
          pixelRatio: 2,
        },
      },
    };
  }

  function buildFilterParams() {
    const params = new URLSearchParams();
    if (state.filters.yearFrom) params.set("year_from", state.filters.yearFrom);
    if (state.filters.yearTo) params.set("year_to", state.filters.yearTo);
    params.set("include_planned", String(state.filters.includePlanned));

    const scope = state.filters.scope;
    if (scope === "FLAGSHIP") {
      params.set("journals", "XINN");
    } else if (scope === "SISTER" && state.filterOptions) {
      const sisters = state.filterOptions.journals
        .filter((j) => !j.is_flagship)
        .map((j) => j.short_code);
      if (sisters.length) params.set("journals", sisters.join(","));
    } else if (scope && scope !== "ALL") {
      params.set("journals", scope);
    }
    return params;
  }

  async function apiGet(path, params) {
    const qs = params ? `?${params.toString()}` : "";
    const resp = await fetch(`${path}${qs}`);
    if (!resp.ok) {
      const txt = await resp.text();
      throw new Error(`API ${path} failed (${resp.status}): ${txt}`);
    }
    return resp.json();
  }

  async function init() {
    bindUI();
    await loadFilterOptions();
    await renderActiveTab();
  }

  function bindUI() {
    $$(".nav-item[data-tab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        switchTab(btn.dataset.tab);
        $("#sidebar").classList.remove("open");
      });
    });

    $("#mobile-menu-btn").addEventListener("click", () => {
      $("#sidebar").classList.toggle("open");
    });

    // Global filters
    $("#flt-year-from").addEventListener("change", (e) => {
      state.filters.yearFrom = e.target.value;
      invalidateAllAndRender();
    });
    $("#flt-year-to").addEventListener("change", (e) => {
      state.filters.yearTo = e.target.value;
      invalidateAllAndRender();
    });
    $("#flt-journal-scope").addEventListener("change", (e) => {
      state.filters.scope = e.target.value;
      invalidateAllAndRender();
    });
    $("#flt-include-planned").addEventListener("change", (e) => {
      state.filters.includePlanned = e.target.checked;
      invalidateAllAndRender();
    });
    $("#btn-reset-filters").addEventListener("click", () => {
      const years = state.filterOptions?.years || [];
      state.filters.yearFrom = years.length ? String(years[0]) : "";
      state.filters.yearTo = years.length ? String(years[years.length - 1]) : "";
      state.filters.scope = "ALL";
      state.filters.includePlanned = true;
      $("#flt-year-from").value = state.filters.yearFrom;
      $("#flt-year-to").value = state.filters.yearTo;
      $("#flt-journal-scope").value = "ALL";
      $("#flt-include-planned").checked = true;
      invalidateAllAndRender();
    });

    // Journal Comparison controls
    $("#journal-metric-select").addEventListener("change", () => {
      if (state.journalData) renderJournalMetricChart(state.journalData);
    });
    $("#toggle-include-flagship-lines").addEventListener("change", () => {
      if (state.journalData) renderJournalLinesChart(state.journalData);
    });
    $$("#table-journal-scorecard th[data-sort]").forEach((th) => {
      th.addEventListener("click", () => {
        const key = th.dataset.sort;
        if (state.journalSort.key === key) {
          state.journalSort.dir = state.journalSort.dir === "desc" ? "asc" : "desc";
        } else {
          state.journalSort.key = key;
          state.journalSort.dir = key === "name" ? "asc" : "desc";
        }
        if (state.journalData) renderJournalScorecardTable(state.journalData);
      });
    });

    // Editorial mix toggle inside Journal Comparison
    $$("#cat-mode-toggle .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        $$("#cat-mode-toggle .seg-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.catMode = btn.dataset.mode;
        if (state.categoryData) renderCategoriesByJournalChart(state.categoryData);
      });
    });

    // WeChat queue toggle
    $$("#wechat-queue-toggle .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        $$("#wechat-queue-toggle .seg-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.wechatQueueMode = btn.dataset.queue;
        if (state.wechatData) renderWeChatQueueTable(state.wechatData);
      });
    });

    // Explorer controls
    let searchTimer = null;
    $("#pub-search").addEventListener("input", (e) => {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(() => {
        state.pubState.q = e.target.value;
        state.pubState.page = 1;
        loadPublications();
      }, 240);
    });
    $("#pub-cat-filter").addEventListener("change", (e) => {
      state.pubState.category = e.target.value;
      state.pubState.page = 1;
      loadPublications();
    });
    $("#pub-vc-filter").addEventListener("change", (e) => {
      state.pubState.collection = e.target.value;
      state.pubState.page = 1;
      loadPublications();
    });
    $("#pub-wechat-filter").addEventListener("change", (e) => {
      state.pubState.wechatStatus = e.target.value;
      state.pubState.page = 1;
      loadPublications();
    });
    $("#pub-prev").addEventListener("click", () => {
      if (state.pubState.page > 1) {
        state.pubState.page -= 1;
        loadPublications();
      }
    });
    $("#pub-next").addEventListener("click", () => {
      state.pubState.page += 1;
      loadPublications();
    });
    $("#btn-export-csv").addEventListener("click", () => {
      const p = buildFilterParams();
      if (state.pubState.q) p.set("q", state.pubState.q);
      if (state.pubState.category) p.set("category", state.pubState.category);
      if (state.pubState.collection) p.set("collection", state.pubState.collection);
      if (state.pubState.wechatStatus) p.set("wechat_status", state.pubState.wechatStatus);
      window.location.href = `/api/dashboard/publications/export.csv?${p.toString()}`;
    });

    // Quality filter
    $("#dq-severity-filter").addEventListener("change", () => {
      if (state.qualityData) renderQualityTable(state.qualityData);
    });

    bindUploadModal();

    window.addEventListener("resize", () => {
      Object.values(state.charts).forEach((ch) => ch && ch.resize());
    });
  }

  function bindUploadModal() {
    const modal = $("#upload-modal");
    const fileInput = $("#upload-file-input");
    const dropzone = $("#upload-dropzone");
    const submitBtn = $("#btn-submit-upload");
    const nameEl = $("#upload-selected-name");
    const statusEl = $("#upload-status");
    let chosenFile = null;

    const resetModal = () => {
      chosenFile = null;
      fileInput.value = "";
      nameEl.textContent = "";
      submitBtn.disabled = true;
      submitBtn.textContent = "Import & Refresh Dashboard";
      statusEl.hidden = true;
      statusEl.className = "upload-status";
    };

    const setFile = (file) => {
      if (!file) return;
      if (!file.name.toLowerCase().endsWith(".xlsx")) {
        statusEl.hidden = false;
        statusEl.className = "upload-status err";
        statusEl.textContent = "Only .xlsx Excel workbooks are supported.";
        return;
      }
      chosenFile = file;
      nameEl.textContent = `Selected: ${file.name} (${(file.size / 1024 / 1024).toFixed(2)} MB)`;
      submitBtn.disabled = false;
      statusEl.hidden = true;
    };

    $("#btn-open-upload").addEventListener("click", () => {
      resetModal();
      modal.hidden = false;
    });
    $("#btn-close-upload").addEventListener("click", () => (modal.hidden = true));
    $("#btn-cancel-upload").addEventListener("click", () => (modal.hidden = true));
    modal.addEventListener("click", (e) => {
      if (e.target === modal) modal.hidden = true;
    });

    fileInput.addEventListener("change", (e) => setFile(e.target.files[0]));
    dropzone.addEventListener("dragover", (e) => {
      e.preventDefault();
      dropzone.classList.add("dragover");
    });
    dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
    dropzone.addEventListener("drop", (e) => {
      e.preventDefault();
      dropzone.classList.remove("dragover");
      if (e.dataTransfer.files.length) setFile(e.dataTransfer.files[0]);
    });

    submitBtn.addEventListener("click", async () => {
      if (!chosenFile) return;
      submitBtn.disabled = true;
      submitBtn.textContent = "Importing workbook...";
      statusEl.hidden = true;

      const fd = new FormData();
      fd.append("file", chosenFile);

      try {
        const resp = await fetch("/api/dashboard/import", { method: "POST", body: fd });
        const payload = await resp.json();
        if (!resp.ok) throw new Error(payload.detail || "Import failed");
        const s = payload.summary;
        statusEl.hidden = false;
        statusEl.className = "upload-status ok";
        statusEl.textContent = `Imported ${fmtNum(s.publication_count)} publications across ${s.journal_count} journals and ${s.collection_count} Virtual Collections (${s.quality_issue_count} hygiene notes).`;
        await loadFilterOptions();
        invalidateAllAndRender();
        setTimeout(() => {
          modal.hidden = true;
        }, 1200);
      } catch (err) {
        statusEl.hidden = false;
        statusEl.className = "upload-status err";
        statusEl.textContent = err.message;
        submitBtn.disabled = false;
        submitBtn.textContent = "Import & Refresh Dashboard";
      }
    });
  }

  async function loadFilterOptions() {
    const data = await apiGet("/api/dashboard/filters");
    state.filterOptions = data;

    const years = data.years || [];
    const fromSel = $("#flt-year-from");
    const toSel = $("#flt-year-to");
    fromSel.innerHTML = years.map((y) => `<option value="${y}">${y}</option>`).join("");
    toSel.innerHTML = years.map((y) => `<option value="${y}">${y}</option>`).join("");
    if (years.length) {
      if (!state.filters.yearFrom) state.filters.yearFrom = String(years[0]);
      if (!state.filters.yearTo) state.filters.yearTo = String(years[years.length - 1]);
      fromSel.value = state.filters.yearFrom;
      toSel.value = state.filters.yearTo;
    }

    const scopeSel = $("#flt-journal-scope");
    const currentScope = state.filters.scope || "ALL";
    scopeSel.innerHTML = [
      `<option value="ALL">All ${data.journals.length} Journals</option>`,
      `<option value="FLAGSHIP">Flagship Only (XINN)</option>`,
      `<option value="SISTER">Sister Journals Only (${Math.max(data.journals.length - 1, 0)})</option>`,
      `<optgroup label="Individual Journals">`,
      ...data.journals.map(
        (j) => `<option value="${esc(j.short_code)}">${esc(j.short_code)} — ${esc(j.name.replace("The Innovation ", ""))}</option>`
      ),
      `</optgroup>`,
    ].join("");
    scopeSel.value = currentScope;

    $("#pub-cat-filter").innerHTML =
      `<option value="">All Categories</option>` +
      data.categories.map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join("");
    $("#pub-vc-filter").innerHTML =
      `<option value="">All Virtual Collections</option>` +
      data.collections.map((v) => `<option value="${esc(v.code)}">${esc(v.code)} · ${esc(v.name_en)}</option>`).join("");

    const imp = data.latest_import;
    if (imp) {
      $("#sidebar-dataset-meta").innerHTML = `
        <strong>${fmtNum(imp.publication_count)} Publications</strong>
        <div>${imp.journal_count} journals · ${imp.collection_count} collections</div>
        <div>Collecting date: ${esc(imp.collecting_date || "N/A")}</div>
      `;
      $("#nav-dq-badge").textContent = imp.quality_issue_count;
    } else {
      $("#sidebar-dataset-meta").innerHTML = `<strong>No workbook loaded</strong><div>Click Upload Excel to begin</div>`;
      $("#nav-dq-badge").textContent = "0";
    }
  }

  function switchTab(tab) {
    state.activeTab = tab;
    $$(".nav-item[data-tab]").forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
    $$(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === `panel-${tab}`));
    const meta = TAB_META[tab] || { title: tab, subtitle: "" };
    $("#page-title").textContent = meta.title;
    $("#page-subtitle").textContent = meta.subtitle;
    renderActiveTab();
  }

  function invalidateAllAndRender() {
    Object.keys(TAB_META).forEach((t) => state.dirtyTabs.add(t));
    state.pubState.page = 1;
    renderActiveTab();
  }

  async function renderActiveTab() {
    const tab = state.activeTab;
    if (!state.dirtyTabs.has(tab)) {
      setTimeout(() => Object.values(state.charts).forEach((c) => c && c.resize()), 30);
      return;
    }
    state.dirtyTabs.delete(tab);
    try {
      if (tab === "overview") await loadOverviewTab();
      else if (tab === "journals") await loadJournalsTab();
      else if (tab === "collections") await loadCollectionsTab();
      else if (tab === "wechat") await loadWeChatTab();
      else if (tab === "publications") await loadPublications();
      else if (tab === "quality") await loadQualityTab();
    } catch (err) {
      console.error(err);
    }
    setTimeout(() => Object.values(state.charts).forEach((c) => c && c.resize()), 40);
  }

  // ==================== TAB 1: OVERVIEW ====================
  async function loadOverviewTab() {
    const p = buildFilterParams();
    const [ov, tr] = await Promise.all([
      apiGet("/api/dashboard/overview", p),
      apiGet("/api/dashboard/trends", p),
    ]);

    const k = ov.kpis;
    $("#nav-dq-badge").textContent = k.quality_issues_total;

    const yoyBadge =
      k.yoy_growth_pct !== null
        ? `<span class="kpi-chip ${k.yoy_growth_pct >= 0 ? "chip-green" : "chip-rose"}">${k.yoy_growth_pct >= 0 ? "+" : ""}${k.yoy_growth_pct}% ${esc(k.yoy_label)}</span>`
        : `<span class="kpi-chip chip-blue">${esc(k.year_span)}</span>`;

    $("#overview-kpis").innerHTML = `
      <div class="kpi-card">
        <div class="kpi-label"><span>Total Publications</span>${yoyBadge}</div>
        <div class="kpi-value">${fmtNum(k.total_publications)}</div>
        <div class="kpi-sub">${fmtNum(k.total_issues)} issues · ${k.avg_articles_per_issue} avg/issue${k.planned_count ? ` · ${k.planned_count} planned` : ""}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label"><span>Active Journals</span><span class="kpi-chip chip-teal">${esc(k.year_span)}</span></div>
        <div class="kpi-value">${k.active_journals}</div>
        <div class="kpi-sub">Flagship ${fmtPct(k.flagship_share_pct)} · Sisters ${fmtPct(k.sister_share_pct)}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label"><span>Original Research</span><span class="kpi-chip chip-teal">Article · Report · Letter</span></div>
        <div class="kpi-value">${fmtPct(k.original_research_pct)}</div>
        <div class="kpi-sub">${fmtNum(k.original_research_count)} papers · Reviews ${fmtPct(k.review_pct)} · Opinion ${fmtPct(k.commentary_pct)}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label"><span>WeChat Coverage</span><span class="kpi-chip chip-green">${k.wechat_median_lag_days !== null ? `Med ${k.wechat_median_lag_days}d` : "—"}</span></div>
        <div class="kpi-value">${fmtPct(k.wechat_rate_pct)}</div>
        <div class="kpi-sub">${fmtNum(k.wechat_promoted_count)} promoted · ${k.wechat_pending_count} pending</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label"><span>Interdisciplinary</span><span class="kpi-chip chip-blue">${k.virtual_collections_count} VCs</span></div>
        <div class="kpi-value">${fmtPct(k.multi_collection_pct)}</div>
        <div class="kpi-sub">${fmtNum(k.multi_collection_count)} papers span 2+ Virtual Collections</div>
      </div>
    `;

    const years = tr.annual.map((d) => String(d.year));

    // Chart 1: Flagship vs Sister Growth + YoY %
    const chGrowth = getChart("chart-overview-growth");
    chGrowth.setOption({
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
      legend: { bottom: 0, textStyle: { fontSize: 12 } },
      toolbox: toolboxSave("innovation_portfolio_growth"),
      grid: { top: 32, left: 48, right: 52, bottom: 44 },
      xAxis: { type: "category", data: years },
      yAxis: [
        { type: "value", name: "Papers" },
        { type: "value", name: "YoY %", axisLabel: { formatter: "{value}%" }, splitLine: { show: false } },
      ],
      series: [
        {
          name: "Flagship (The Innovation)",
          type: "bar",
          stack: "total",
          barMaxWidth: 40,
          itemStyle: { color: PALETTE.teal },
          data: tr.annual.map((d) => d.flagship),
        },
        {
          name: "Sister Journals (14)",
          type: "bar",
          stack: "total",
          barMaxWidth: 40,
          itemStyle: { color: PALETTE.blue, borderRadius: [4, 4, 0, 0] },
          data: tr.annual.map((d) => d.sister),
        },
        {
          name: "YoY Growth %",
          type: "line",
          yAxisIndex: 1,
          smooth: true,
          symbolSize: 7,
          itemStyle: { color: PALETTE.amber },
          lineStyle: { width: 2.5 },
          data: tr.annual.map((d) => d.yoy_growth_pct),
        },
      ],
    }, true);

    // Chart 2: Active Journals & Issues expansion
    const chExp = getChart("chart-overview-expansion");
    chExp.setOption({
      tooltip: { trigger: "axis" },
      legend: { bottom: 0, textStyle: { fontSize: 12 } },
      toolbox: toolboxSave("innovation_expansion"),
      grid: { top: 32, left: 46, right: 48, bottom: 44 },
      xAxis: { type: "category", data: years },
      yAxis: [
        { type: "value", name: "Issues" },
        { type: "value", name: "Journals", minInterval: 1, splitLine: { show: false } },
      ],
      series: [
        {
          name: "Issues Published",
          type: "bar",
          barMaxWidth: 38,
          itemStyle: { color: "#6366f1", borderRadius: [4, 4, 0, 0] },
          data: tr.annual.map((d) => d.issues_count),
        },
        {
          name: "Active Journals",
          type: "line",
          yAxisIndex: 1,
          smooth: false,
          symbolSize: 8,
          itemStyle: { color: PALETTE.teal },
          lineStyle: { width: 3 },
          label: { show: true, position: "top", fontWeight: 700 },
          data: tr.annual.map((d) => d.active_journals),
        },
      ],
    }, true);
  }

  // ==================== TAB 2: JOURNAL COMPARISON ====================
  async function loadJournalsTab() {
    const p = buildFilterParams();
    const [jr, cat] = await Promise.all([
      apiGet("/api/dashboard/journals", p),
      apiGet("/api/dashboard/categories", p),
    ]);
    state.journalData = jr;
    state.categoryData = cat;

    renderJournalScorecardTable(jr);
    renderJournalMetricChart(jr);
    renderJournalLinesChart(jr);
    renderCategoriesByJournalChart(cat);
    renderDetailedCategoriesChart(cat);
  }

  function renderJournalMetricChart(data) {
    const metric = $("#journal-metric-select").value;
    const isPct = metric.endsWith("_pct");
    const sorted = [...data.journals].sort((a, b) => (a[metric] ?? -1) - (b[metric] ?? -1));
    const ch = getChart("chart-journal-metric");
    ch.setOption({
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        valueFormatter: (v) => (isPct ? `${v}%` : fmtNum(v)),
      },
      toolbox: toolboxSave(`journal_benchmark_${metric}`),
      grid: { top: 14, left: 132, right: 56, bottom: 24 },
      xAxis: {
        type: "value",
        max: isPct ? 100 : null,
        axisLabel: { formatter: isPct ? "{value}%" : "{value}" },
      },
      yAxis: {
        type: "category",
        data: sorted.map((j) => (j.is_flagship ? "The Innovation ★" : j.short_name)),
        axisLabel: { fontSize: 11.5 },
      },
      series: [
        {
          type: "bar",
          barMaxWidth: 20,
          label: {
            show: true,
            position: "right",
            fontSize: 11,
            formatter: (p) => (isPct ? `${p.value}%` : fmtNum(p.value)),
          },
          data: sorted.map((j) => ({
            value: j[metric] ?? 0,
            itemStyle: {
              color: j.is_flagship ? PALETTE.teal : PALETTE.blue,
              borderRadius: [0, 4, 4, 0],
            },
          })),
        },
      ],
    }, true);
  }

  function renderJournalLinesChart(data) {
    const includeFlagship = $("#toggle-include-flagship-lines").checked;
    const seriesList = data.annual_series
      .filter((s) => includeFlagship || !s.is_flagship)
      .filter((s) => s.counts.reduce((acc, v) => acc + v, 0) >= 20);

    const ch = getChart("chart-journal-lines");
    ch.setOption({
      tooltip: { trigger: "axis" },
      legend: { type: "scroll", bottom: 0, textStyle: { fontSize: 11.5 } },
      toolbox: toolboxSave("journal_trajectories"),
      grid: { top: 20, left: 46, right: 24, bottom: 48 },
      xAxis: { type: "category", data: data.years.map(String) },
      yAxis: { type: "value", name: "Papers / Year" },
      series: seriesList.map((s, idx) => ({
        name: s.short_code,
        type: "line",
        smooth: true,
        symbolSize: 6,
        lineStyle: { width: s.is_flagship ? 3.5 : 2.2 },
        itemStyle: { color: PALETTE.series[idx % PALETTE.series.length] },
        data: s.counts,
      })),
    }, true);
  }

  function renderCategoriesByJournalChart(data) {
    const isPct = state.catMode === "pct";
    const ch = getChart("chart-cat-by-journal");
    const journals = data.by_journal;
    ch.setOption({
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        valueFormatter: (v) => (isPct ? `${v}%` : fmtNum(v)),
      },
      legend: { bottom: 0, textStyle: { fontSize: 11.5 } },
      toolbox: toolboxSave("editorial_mix_by_journal"),
      grid: { top: 14, left: 132, right: 26, bottom: 44 },
      xAxis: {
        type: "value",
        max: isPct ? 100 : null,
        axisLabel: { formatter: isPct ? "{value}%" : "{value}" },
      },
      yAxis: {
        type: "category",
        inverse: true,
        data: journals.map((j) => `${j.short_name} (${j.journal_code})`),
        axisLabel: { fontSize: 11 },
      },
      series: data.macro_order.map((m) => ({
        name: m,
        type: "bar",
        stack: "j",
        barMaxWidth: 20,
        itemStyle: { color: PALETTE.macro[m] || PALETTE.slate },
        data: journals.map((j) => (isPct ? j.pcts[m] || 0 : j.counts[m] || 0)),
      })),
    }, true);
  }

  function renderDetailedCategoriesChart(data) {
    const topCats = data.detailed.slice(0, 12).reverse();
    const ch = getChart("chart-cat-detailed");
    ch.setOption({
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
      toolbox: toolboxSave("editorial_detailed_categories"),
      grid: { top: 14, left: 135, right: 48, bottom: 24 },
      xAxis: { type: "value" },
      yAxis: { type: "category", data: topCats.map((c) => c.category), axisLabel: { fontSize: 11.5 } },
      series: [
        {
          type: "bar",
          barMaxWidth: 20,
          itemStyle: { color: PALETTE.blue, borderRadius: [0, 4, 4, 0] },
          label: { show: true, position: "right", fontSize: 11 },
          data: topCats.map((c) => c.count),
        },
      ],
    }, true);
  }

  function renderJournalScorecardTable(data) {
    const { key, dir } = state.journalSort;
    const rows = [...data.journals].sort((a, b) => {
      const av = a[key];
      const bv = b[key];
      if (av === null || av === undefined) return 1;
      if (bv === null || bv === undefined) return -1;
      if (typeof av === "string") return dir === "asc" ? av.localeCompare(bv) : bv.localeCompare(av);
      return dir === "asc" ? av - bv : bv - av;
    });

    const tbody = $("#table-journal-scorecard tbody");
    tbody.innerHTML = rows
      .map((j) => {
        const yoyHtml =
          j.yoy_growth_pct === null
            ? `<span style="color:#94a3b8">—</span>`
            : `<span class="kpi-chip ${j.yoy_growth_pct >= 0 ? "chip-green" : "chip-rose"}">${j.yoy_growth_pct >= 0 ? "+" : ""}${j.yoy_growth_pct}%</span>`;

        return `
          <tr class="clickable" data-journal-code="${esc(j.short_code)}" title="Click to inspect ${esc(j.name)} publications">
            <td>
              <span class="journal-badge ${j.is_flagship ? "flagship" : ""}">${esc(j.short_code)}</span>
              <strong>${esc(j.name)}</strong>
            </td>
            <td class="num">${j.launch_year || "—"}</td>
            <td class="num"><strong>${fmtNum(j.total_publications)}</strong></td>
            <td class="num">${j.issue_count}</td>
            <td class="num">${j.avg_per_issue}</td>
            <td class="num">
              <div class="mini-bar-cell">
                <span>${fmtPct(j.original_research_pct)}</span>
                <span class="mini-bar-track"><span class="mini-bar-fill" style="width:${j.original_research_pct}%"></span></span>
              </div>
            </td>
            <td class="num">${fmtPct(j.review_pct)}</td>
            <td class="num">${fmtPct(j.commentary_pct)}</td>
            <td class="num">
              <div class="mini-bar-cell">
                <span>${fmtPct(j.wechat_rate_pct)}</span>
                <span class="mini-bar-track"><span class="mini-bar-fill" style="width:${j.wechat_rate_pct}%;background:#059669"></span></span>
              </div>
            </td>
            <td class="num">${j.median_wechat_lag !== null ? j.median_wechat_lag : "—"}</td>
            <td class="num">${fmtPct(j.multi_vc_pct)}</td>
            <td class="num">${yoyHtml}</td>
          </tr>
        `;
      })
      .join("");

    tbody.querySelectorAll("tr[data-journal-code]").forEach((tr) => {
      tr.addEventListener("click", () => {
        state.filters.scope = tr.dataset.journalCode;
        $("#flt-journal-scope").value = state.filters.scope;
        Object.keys(TAB_META).forEach((t) => state.dirtyTabs.add(t));
        switchTab("publications");
      });
    });
  }

  // ==================== TAB 3: COLLECTIONS & THEMES ====================
  async function loadCollectionsTab() {
    const data = await apiGet("/api/dashboard/collections", buildFilterParams());

    const vcs = [...data.collections].sort((a, b) => a.count - b.count);
    const chVc = getChart("chart-vc-bars");
    chVc.setOption({
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
      legend: { bottom: 0, textStyle: { fontSize: 12 } },
      toolbox: toolboxSave("virtual_collections_breakdown"),
      grid: { top: 14, left: 175, right: 44, bottom: 42 },
      xAxis: { type: "value" },
      yAxis: {
        type: "category",
        data: vcs.map((v) => `${v.code} ${v.name_en}`),
        axisLabel: { fontSize: 11.5 },
      },
      series: [
        {
          name: "Flagship",
          type: "bar",
          stack: "vc",
          barMaxWidth: 20,
          itemStyle: { color: PALETTE.teal },
          data: vcs.map((v) => v.flagship_count),
        },
        {
          name: "Sister Journals",
          type: "bar",
          stack: "vc",
          barMaxWidth: 20,
          itemStyle: { color: PALETTE.blue, borderRadius: [0, 4, 4, 0] },
          data: vcs.map((v) => v.sister_count),
        },
      ],
    }, true);

    const hm = data.heatmap;
    const maxVal = Math.max(1, ...hm.data.map((d) => d[2]));
    const chHm = getChart("chart-vc-heatmap");
    chHm.setOption({
      tooltip: {
        position: "top",
        formatter: (p) => {
          const [xi, yi, val] = p.value;
          return `<strong>${esc(hm.y_labels[yi])} (${esc(hm.y_codes[yi])})</strong><br/>
            ${esc(hm.x_labels[xi])}: <b>${val}</b> papers`;
        },
      },
      toolbox: toolboxSave("journal_collection_heatmap"),
      grid: { top: 14, left: 125, right: 24, bottom: 112 },
      xAxis: {
        type: "category",
        data: hm.x_labels,
        splitArea: { show: true },
        axisLabel: { rotate: 35, fontSize: 11 },
      },
      yAxis: {
        type: "category",
        inverse: true,
        data: hm.y_labels,
        splitArea: { show: true },
        axisLabel: { fontSize: 11.5 },
      },
      visualMap: {
        min: 0,
        max: maxVal,
        calculable: true,
        orient: "horizontal",
        left: "center",
        bottom: 4,
        inRange: {
          color: ["#f8fafc", "#ccfbf1", "#5eead4", "#14b8a6", "#0f766e", "#115e59"],
        },
      },
      series: [
        {
          type: "heatmap",
          data: hm.data,
          label: {
            show: true,
            fontSize: 10.5,
            formatter: (p) => (p.value[2] > 0 ? String(p.value[2]) : ""),
          },
          emphasis: { itemStyle: { shadowBlur: 6, shadowColor: "rgba(0,0,0,0.25)" } },
        },
      ],
    }, true);
  }

  // ==================== TAB 4: WECHAT DISSEMINATION ====================
  async function loadWeChatTab() {
    const data = await apiGet("/api/dashboard/wechat", buildFilterParams());
    state.wechatData = data;
    const s = data.summary;

    $("#wechat-kpis").innerHTML = `
      <div class="kpi-card">
        <div class="kpi-label"><span>WeChat Coverage</span><span class="kpi-chip chip-green">${fmtNum(s.promoted)} / ${fmtNum(s.total)}</span></div>
        <div class="kpi-value">${fmtPct(s.rate_pct)}</div>
        <div class="kpi-sub">Published papers with recorded WeChat release</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label"><span>Median Release Lag</span><span class="kpi-chip chip-blue">Mean ${s.mean_lag_days ?? "—"}d</span></div>
        <div class="kpi-value">${s.median_lag_days !== null ? `${s.median_lag_days}d` : "—"}</div>
        <div class="kpi-sub">Days from issue date to WeChat push (negative = pre-issue)</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label"><span>Promoted Within 7 Days</span><span class="kpi-chip chip-teal">Timeliness</span></div>
        <div class="kpi-value">${fmtPct(s.within_7d_pct)}</div>
        <div class="kpi-sub">Promoted ahead of print or within launch week</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label"><span>Pending / Unpromoted</span><span class="kpi-chip chip-amber">${s.pending} pending</span></div>
        <div class="kpi-value">${fmtNum(s.not_promoted)}</div>
        <div class="kpi-sub">${s.pending} marked 待推送/定稿待推 · ${fmtNum(s.not_promoted)} missing/NA</div>
      </div>
    `;

    const chJ = getChart("chart-wechat-journal");
    chJ.setOption({
      tooltip: { trigger: "axis" },
      legend: { bottom: 0, textStyle: { fontSize: 12 } },
      toolbox: toolboxSave("wechat_by_journal"),
      grid: { top: 28, left: 48, right: 48, bottom: 72 },
      xAxis: {
        type: "category",
        data: data.by_journal.map((j) => j.journal_code),
        axisLabel: { rotate: 30, fontSize: 11 },
      },
      yAxis: [
        { type: "value", name: "Rate %", max: 100, axisLabel: { formatter: "{value}%" } },
        { type: "value", name: "Med Lag (d)", splitLine: { show: false } },
      ],
      series: [
        {
          name: "Coverage %",
          type: "bar",
          barMaxWidth: 26,
          itemStyle: { color: PALETTE.emerald, borderRadius: [4, 4, 0, 0] },
          data: data.by_journal.map((j) => j.rate_pct),
        },
        {
          name: "Median Lag (days)",
          type: "line",
          yAxisIndex: 1,
          symbolSize: 7,
          itemStyle: { color: PALETTE.amber },
          lineStyle: { width: 2.5 },
          data: data.by_journal.map((j) => j.median_lag_days),
        },
      ],
    }, true);

    const cats = [...data.by_category].sort((a, b) => a.rate_pct - b.rate_pct);
    const chCat = getChart("chart-wechat-category");
    chCat.setOption({
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        formatter: (items) => {
          const c = cats[items[0].dataIndex];
          return `<strong>${esc(c.category)}</strong><br/>Coverage: <b>${fmtPct(c.rate_pct)}</b> (${c.promoted}/${c.total})`;
        },
      },
      toolbox: toolboxSave("wechat_by_category"),
      grid: { top: 14, left: 132, right: 48, bottom: 24 },
      xAxis: { type: "value", max: 100, axisLabel: { formatter: "{value}%" } },
      yAxis: { type: "category", data: cats.map((c) => c.category), axisLabel: { fontSize: 11.5 } },
      series: [
        {
          type: "bar",
          barMaxWidth: 20,
          itemStyle: { color: PALETTE.teal, borderRadius: [0, 4, 4, 0] },
          label: { show: true, position: "right", fontSize: 11, formatter: "{c}%" },
          data: cats.map((c) => c.rate_pct),
        },
      ],
    }, true);

    renderWeChatQueueTable(data);
  }

  function renderWeChatQueueTable(data) {
    const items = state.wechatQueueMode === "pending" ? data.pending_queue : data.recent_unpromoted;
    const tbody = $("#table-wechat-queue tbody");
    if (!items.length) {
      tbody.innerHTML = `<tr><td colspan="6" style="text-align:center;color:#64748b;padding:22px;">No items in this queue for the current filter.</td></tr>`;
      return;
    }
    tbody.innerHTML = items
      .map(
        (r) => `
        <tr>
          <td><span class="journal-badge">${esc(r.journal_code)}</span></td>
          <td style="white-space:nowrap">Vol ${r.volume} Iss ${r.issue}</td>
          <td style="white-space:nowrap">${esc(r.issue_date || "—")}</td>
          <td><span class="tag">${esc(r.category)}</span></td>
          <td>
            <div class="pub-title">
              ${r.doi_url ? `<a href="${esc(r.doi_url)}" target="_blank" rel="noopener">${esc(r.title)}</a>` : esc(r.title)}
            </div>
            ${r.chinese_title ? `<div class="pub-zh">${esc(r.chinese_title)}</div>` : ""}
          </td>
          <td><span class="tag tag-${esc(r.wechat_status)}">${esc(r.wechat_raw || r.wechat_status)}</span></td>
        </tr>
      `
      )
      .join("");
  }

  // ==================== TAB 5: PUBLICATIONS EXPLORER ====================
  async function loadPublications() {
    const p = buildFilterParams();
    if (state.pubState.q) p.set("q", state.pubState.q);
    if (state.pubState.category) p.set("category", state.pubState.category);
    if (state.pubState.collection) p.set("collection", state.pubState.collection);
    if (state.pubState.wechatStatus) p.set("wechat_status", state.pubState.wechatStatus);
    p.set("page", String(state.pubState.page));
    p.set("page_size", String(state.pubState.pageSize));

    const data = await apiGet("/api/dashboard/publications", p);
    $("#pub-count-label").textContent = `Showing ${data.items.length} of ${fmtNum(data.total)} matching publications`;
    $("#pub-page-info").textContent = `Page ${data.page} of ${data.total_pages}`;
    $("#pub-prev").disabled = data.page <= 1;
    $("#pub-next").disabled = data.page >= data.total_pages;

    const tbody = $("#table-publications tbody");
    if (!data.items.length) {
      tbody.innerHTML = `<tr><td colspan="6" style="text-align:center;color:#64748b;padding:28px;">No publications match your search and filter criteria.</td></tr>`;
      return;
    }

    tbody.innerHTML = data.items
      .map((r) => {
        const wcLabel =
          r.wechat_status === "promoted"
            ? r.wechat_date || "Promoted"
            : r.wechat_status === "pending"
            ? r.wechat_raw || "Pending"
            : "Not promoted";
        const vcTags = r.collections
          .map((c) => `<span class="tag">${esc(c)}</span>`)
          .join("");

        return `
          <tr>
            <td style="white-space:nowrap">
              <span class="journal-badge ${r.journal_code === "XINN" ? "flagship" : ""}">${esc(r.journal_code)}</span>
            </td>
            <td style="white-space:nowrap">
              <div>V${r.volume}·I${r.issue}</div>
              <div class="pub-zh">${esc(r.issue_date || "—")}${r.is_planned ? ` <span class="tag tag-planned">Planned</span>` : ""}</div>
            </td>
            <td>
              <div class="pub-title">
                ${r.doi_url ? `<a href="${esc(r.doi_url)}" target="_blank" rel="noopener">${esc(r.title)}</a>` : esc(r.title)}
              </div>
              ${r.chinese_title ? `<div class="pub-zh">${esc(r.chinese_title)}</div>` : ""}
              ${r.doi ? `<div class="pub-zh" style="font-family:monospace;font-size:11px;">${esc(r.doi)}</div>` : ""}
            </td>
            <td style="white-space:nowrap"><span class="tag">${esc(r.category)}</span></td>
            <td><div class="tag-list">${vcTags || `<span style="color:#94a3b8">—</span>`}</div></td>
            <td style="white-space:nowrap">
              <span class="tag tag-${esc(r.wechat_status)}">${esc(wcLabel)}</span>
            </td>
          </tr>
        `;
      })
      .join("");
  }

  // ==================== TAB 6: DATA QUALITY ====================
  async function loadQualityTab() {
    const data = await apiGet("/api/dashboard/quality");
    state.qualityData = data;
    $("#nav-dq-badge").textContent = data.total;

    $("#quality-kpis").innerHTML = `
      <div class="kpi-card">
        <div class="kpi-label"><span>Total Anomalies Caught</span><span class="kpi-chip chip-teal">Auto-Normalized</span></div>
        <div class="kpi-value">${fmtNum(data.total)}</div>
        <div class="kpi-sub">Detected across all 16 sheets during Excel import</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label"><span>Errors</span><span class="kpi-chip chip-rose">Fix Priority</span></div>
        <div class="kpi-value">${fmtNum(data.by_severity.error)}</div>
        <div class="kpi-sub">Missing or unparseable DOIs</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label"><span>Warnings</span><span class="kpi-chip chip-amber">Review</span></div>
        <div class="kpi-value">${fmtNum(data.by_severity.warning)}</div>
        <div class="kpi-sub">Date typos, malformed DOIs, unusual WeChat cells</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label"><span>Info / Standardized</span><span class="kpi-chip chip-blue">Cleaned</span></div>
        <div class="kpi-value">${fmtNum(data.by_severity.info)}</div>
        <div class="kpi-sub">Category spelling &amp; capitalization variants</div>
      </div>
    `;

    renderQualityTable(data);
  }

  function renderQualityTable(data) {
    const sev = $("#dq-severity-filter").value;
    const rows = sev ? data.issues.filter((i) => i.severity === sev) : data.issues;
    const tbody = $("#table-quality tbody");
    if (!rows.length) {
      tbody.innerHTML = `<tr><td colspan="7" style="text-align:center;color:#64748b;padding:24px;">No issues in this severity bucket.</td></tr>`;
      return;
    }
    tbody.innerHTML = rows
      .map(
        (i) => `
        <tr>
          <td><span class="tag tag-${esc(i.severity)}">${esc(i.severity.toUpperCase())}</span></td>
          <td style="white-space:nowrap"><code>${esc(i.issue_type)}</code></td>
          <td style="white-space:nowrap"><strong>${esc(i.sheet_name)}</strong> · Row ${i.sheet_row}</td>
          <td><code>${esc(i.field_name)}</code></td>
          <td><code>${esc(i.raw_value || "—")}</code></td>
          <td><code>${esc(i.normalized_value || "—")}</code></td>
          <td>${esc(i.message)}</td>
        </tr>
      `
      )
      .join("");
  }

  document.addEventListener("DOMContentLoaded", init);
})();
