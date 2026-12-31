/* The Innovation — Spotify-Inspired White & Blue Analytics Frontend (Bilingual EN / 简体中文) */

(() => {
  "use strict";

  // White & Blue UI Anchor + Perceptually Distinct Scientific Data Visualization Palette
  const PALETTE = {
    navy: "#0B2253",
    primary: "#1E4FD8",
    electric: "#2563EB",
    sky: "#60A5FA",
    cerulean: "#0284C7",
    amber: "#D97706",
    coral: "#EA580C",
    teal: "#0D9488",
    violet: "#7C3AED",
    slate: "#94A3B8",
    mutedBar: "#C7D8F4",
    macro: {
      "Original Research": "#0B2253",
      "Review & Synthesis": "#2563EB",
      "Opinion & Commentary": "#F59E0B",
      "News & Features": "#7C3AED",
      Other: "#94A3B8",
    },
    // Perceptually distinct 15-color palette so multi-journal trajectories never blur together
    series: [
      "#1E4FD8", "#EA580C", "#0D9488", "#7C3AED", "#D97706",
      "#E11D48", "#0284C7", "#4F46E5", "#059669", "#DB2777",
      "#65A30D", "#0891B2", "#9333EA", "#CA8A04", "#475569",
    ],
  };

  const ALL_VIEWS = [
    "overview",
    "journals",
    "collections",
    "catalog",
    "cit-overview",
    "cit-drivers",
    "cit-papers",
    "cit-geography",
    "promo-platforms",
    "promo-x",
    "wechat",
    "trend-preprints",
    "trend-global",
    "trend-cns",
    "trend-internal",
    "weekly-brief",
    "cns-h2h",
    "cns-papers",
    "ai-detection",
    "ethics-check",
  ];

  const VIEW_TO_PILLAR = {
    overview: "innovation",
    journals: "innovation",
    collections: "innovation",
    catalog: "innovation",
    "cit-overview": "citations",
    "cit-drivers": "citations",
    "cit-papers": "citations",
    "cit-geography": "citations",
    "promo-platforms": "promotion",
    "promo-x": "promotion",
    wechat: "promotion",
    "trend-preprints": "trends",
    "trend-global": "trends",
    "trend-cns": "trends",
    "trend-internal": "trends",
    "weekly-brief": "weekly-brief",
    "cns-h2h": "cns-h2h",
    "cns-papers": "cns-papers",
    "ai-detection": "ai-detection",
    "ethics-check": "ethics-check",
  };

  const CNS_VIEWS = new Set(["cns-h2h", "trend-preprints", "trend-global", "trend-cns", "cns-papers"]);

  const CNS_COLORS = {
    XINN: "#1E4FD8",
    CELL: "#7C3AED",
    NATURE: "#EA580C",
    SCIENCE: "#0D9488",
  };

  const state = {
    activePillar: "innovation",
    activeSubtab: {
      innovation: "overview",
      citations: "cit-overview",
      promotion: "promo-platforms",
      trends: "trend-global",
      "weekly-brief": "weekly-brief",
      "cns-h2h": "cns-h2h",
      "cns-papers": "cns-papers",
      "ai-detection": "ai-detection",
      "ethics-check": "ethics-check",
    },
    activeView: "overview",
    filterOptions: null,
    filters: {
      monthFrom: "",
      monthTo: "",
      scope: "ALL",
      includePlanned: true,
    },
    journalSort: { key: "total_publications", dir: "desc" },
    journalData: null,
    categoryData: null,
    leftJournalMode: "ranking",
    rightJournalMode: "mix_pct",
    internalTopics: {
      sortBy: "cites_ytd",
      field: "",
      q: "",
      page: 1,
      pageSize: 20,
      lineMode: "cites",
      data: null,
    },
    weeklyBrief: {
      window: "7d",
      weekCode: "",
    },
    catalogView: "papers",
    wechatData: null,
    wechatQueueMode: "pending",
    wechatQueuePage: 1,
    wechatQueuePageSize: 20,
    qualityData: null,
    qualityPage: 1,
    qualityPageSize: 20,
    // Citations & Impact state
    citStatus: null,
    citSyncPollTimer: null,
    citOverviewData: null,
    citJournalMode: "ytd",
    citEstIfData: null,
    citEstIfMode: "all",
    citScorecardSort: { key: "total_citations", dir: "desc" },
    citDriversData: null,
    citDriverCatStat: "avg",
    citDriverVcStat: "avg",
    citGeoData: null,
    citGeoCountryMode: "partners",
    citGeoInstSort: "avg_citations",
    citGeoInstMinPapers: 5,
    citGeoAuthorRole: "lead",
    citGeoAuthorSort: { key: "avg_citations", dir: "desc" },
    citGeoAuthorMinPapers: 3,
    citGeoAuthorPage: 1,
    citGeoAuthorPageSize: 20,
    citPaperState: {
      mode: "spikes",
      window: "14d",
      pubAge: "all",
      q: "",
      category: "",
      internationalOnly: false,
      page: 1,
      pageSize: 20,
    },
    pubState: {
      q: "",
      journal: "",
      category: "",
      collection: "",
      wechatStatus: "",
      page: 1,
      pageSize: 25,
    },
    drawer: {
      journal: null,
      q: "",
      page: 1,
      pageSize: 20,
    },
    topicAuthors: {
      topicId: "",
      topicName: "",
      fieldName: "",
      scope: "global",
      authors: [],
      summary: {},
      filter: "all",
      sortBy: "topic_citations",
      cached: false,
      fetchedAt: "",
      worksScanned: 0,
    },
    editor: {
      editId: null,
      mode: "single",
      citationRecord: null,
      batchItems: [],
    },
    // Isolated CNS Benchmarks state
    cnsStatus: null,
    cnsSyncPollTimer: null,
    cnsH2hData: null,
    cnsLeftMode: "cited50",
    cnsRightMode: "collab",
    cnsH2hFilters: {
      yearFrom: "2020",
      yearTo: "",
      competitors: ["CELL", "NATURE", "SCIENCE"],
    },
    trendPreprintsFilters: {
      window: "14d",
      sortBy: "momentum",
      server: "ALL",
      field: "",
      onlyGaps: false,
      page: 1,
      pageSize: 20,
      data: null,
    },
    trendGlobalFilters: {
      window: "30d",
      sortBy: "momentum",
      field: "",
      onlyGaps: false,
      lineMode: "shares",
      page: 1,
      pageSize: 20,
      data: null,
    },
    cnsFrontiersFilters: {
      window: "12m",
      journal: "ALL",
      field: "",
      onlyWhitespace: false,
      page: 1,
      pageSize: 20,
      data: null,
    },
    cnsPaperState: {
      window: "3m",
      q: "",
      journal: "ALL",
      year: "",
      field: "",
      page: 1,
      pageSize: 20,
    },
    charts: {},
    dirtyViews: new Set(ALL_VIEWS),
  };

  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => Array.from(document.querySelectorAll(sel));
  const t = (key, ...args) => window.I18N.t(key, ...args);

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

  function setSortHeaders(tableSel, activeKey, activeDir) {
    $$(`${tableSel} th[data-sort]`).forEach((th) => {
      const isAct = th.dataset.sort === activeKey;
      th.classList.toggle("sort-asc", isAct && activeDir === "asc");
      th.classList.toggle("sort-desc", isAct && activeDir === "desc");
      th.setAttribute("aria-sort", isAct ? (activeDir === "asc" ? "ascending" : "descending") : "none");
    });
  }

  // Keyboard access: sort headers, clickable rows and insight cards take Tab focus,
  // and Enter or Space on them does what a click does
  const KEY_CLICK_SEL = "th[data-sort], tr.clickable[tabindex], .insight-card[data-insight]";
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Enter" && e.key !== " ") return;
    const el = e.target;
    if (!(el instanceof Element) || !el.matches(KEY_CLICK_SEL)) return;
    e.preventDefault();
    el.click();
  });

  function isDarkTheme() {
    return document.documentElement.dataset.theme === "dark";
  }

  function adaptChartOptionForTheme(opt) {
    if (!opt || typeof opt !== "object") return opt;
    const dark = isDarkTheme();
    const saveBg = dark ? "#121418" : "#FFFFFF";

    // Clone shallowly along paths we mutate (preserving formatter functions intact)
    const walk = (node, parentKey = "") => {
      if (Array.isArray(node)) return node.map((item) => walk(item, parentKey));
      if (!node || typeof node !== "object") return node;
      const out = {};
      for (const [k, v] of Object.entries(node)) {
        if (dark && typeof v === "string") {
          const up = v.toUpperCase();
          if (k === "color" && parentKey === "itemStyle") {
            if (up === "#0B2253") out[k] = "#1E40AF";
            else if (up === "#2563EB") out[k] = "#3B82F6";
            else if (up === "#C7D8F4") out[k] = "#282C36";
            else out[k] = v;
          } else if (k === "borderColor" && up === "#FFFFFF") {
            out[k] = "#121418";
          } else if (k === "borderColor" && up === "#6C7D99") {
            out[k] = "#8A92A3";
          } else if (k === "color") {
            if (up === "#1A2332" || up === "#0B2253") out[k] = "#F3F4F6";
            else if (up === "#475874") out[k] = "#A1A8B6";
            else if (up === "#6C7D99") out[k] = "#788090";
            else if (up === "#D6E2F5") out[k] = "#2C303A";
            else if (up === "#EEF3FA") out[k] = "#1F222A";
            else out[k] = v;
          } else {
            out[k] = v;
          }
        } else if (dark && k === "inRange" && v && Array.isArray(v.color) && v.color[0] === "#F8FBFF") {
          out[k] = { ...v, color: ["#14161B", "#172554", "#1E3A8A", "#1D4ED8", "#3B82F6", "#93C5FD"] };
        } else {
          out[k] = walk(v, k);
        }
      }
      return out;
    };

    const adapted = walk(opt);
    if (adapted.toolbox?.feature?.saveAsImage) {
      adapted.toolbox.feature.saveAsImage = {
        ...adapted.toolbox.feature.saveAsImage,
        backgroundColor: saveBg,
      };
    }
    if (dark) {
      if (adapted.tooltip) {
        adapted.tooltip = {
          backgroundColor: "#0B0C0F",
          borderColor: "#2E3340",
          borderWidth: 1,
          textStyle: { color: "#F4F5F7", fontSize: 12.5 },
          ...adapted.tooltip,
        };
      }
      if (adapted.visualMap) {
        adapted.visualMap = {
          ...adapted.visualMap,
          textStyle: { color: "#A1A8B6" },
        };
      }
    }
    return adapted;
  }

  // Every chart gets its "Save PNG" button in the card's top-right corner instead of
  // ECharts' in-canvas toolbox, which overlapped axis and data labels.
  const chartSaveNames = {};
  const headerSaveButton = (chartId) => document.querySelector(`.chart-save-btn[data-chart-id="${chartId}"]`);

  function mountHeaderSaveButton(chartEl, chartId) {
    const card = chartEl.closest(".card");
    if (!card) return;
    const existing = headerSaveButton(chartId);
    if (existing) {
      existing.hidden = false;
      return;
    }
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "icon-btn chart-save-btn";
    btn.dataset.chartId = chartId;
    btn.dataset.i18nTitle = "savePng";
    btn.title = t("savePng");
    btn.setAttribute("aria-label", t("savePng"));
    btn.innerHTML =
      '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3v12m0 0l-4-4m4 4l4-4M4 17v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2"/></svg>';
    btn.addEventListener("click", () => exportChartPng(chartId, chartSaveNames[chartId] || chartId));
    card.classList.add("has-chart-save");
    card.appendChild(btn);
  }

  function getChart(id) {
    const el = document.getElementById(id);
    if (!el) return null;
    if (!state.charts[id]) {
      const ch = window.echarts.init(el);
      const rawSetOption = ch.setOption.bind(ch);
      ch.setOption = (option, ...rest) => {
        const save = option?.toolbox?.feature?.mySavePng;
        if (save) {
          chartSaveNames[id] = save.__filename || id;
          mountHeaderSaveButton(el, id);
        } else if (rest[0] === true && headerSaveButton(id)) {
          headerSaveButton(id).hidden = true; // full redraw without an export name = empty "no data" chart
        }
        return rawSetOption(adaptChartOptionForTheme(option), ...rest);
      };
      state.charts[id] = ch;
    }
    return state.charts[id];
  }

  function xAxisTitle(name, gap = 26) {
    return {
      name,
      nameLocation: "middle",
      nameGap: gap,
      nameTextStyle: { fontSize: 11.5, fontWeight: 600, color: "#6C7D99" },
    };
  }

  function getActiveFilterSummaryText() {
    if (CNS_VIEWS.has(state.activeView)) {
      const comps = (state.cnsH2hFilters?.competitors || []).join(", ");
      if (state.activeView === "cns-h2h") {
        const yEnd = state.cnsH2hFilters.yearTo || state.cnsH2hData?.ytd_year || new Date().getFullYear();
        return `Cell · Nature · Science · ${state.cnsH2hFilters.yearFrom}–${yEnd} · The Innovation vs ${comps}`;
      }
      if (state.activeView === "trend-preprints") {
        const win = state.trendPreprintsFilters?.window || "30d";
        const srv = state.trendPreprintsFilters?.server || "ALL";
        const fld = state.trendPreprintsFilters?.field || t("cnsOptAllFields");
        return `Trends · Preprints (${win} · ${srv}) · ${fld}`;
      }
      if (state.activeView === "trend-global") {
        const win = state.trendGlobalFilters?.window || "6m";
        const fld = state.trendGlobalFilters?.field || t("cnsOptAllFields");
        return `Trends · Global Science (${win}) · ${fld}`;
      }
      if (state.activeView === "trend-cns") {
        const jr = $("#cns-fr-journal")?.value || "ALL";
        const fld = $("#cns-fr-field")?.value || t("cnsOptAllFields");
        return `Trends · Cell / Nature / Science (${state.cnsFrontiersFilters?.window || "12m"}) · ${jr} · ${fld}`;
      }
      return "Cell · Nature · Science · Top Papers";
    }
    const mf = state.filters.monthFrom || "—";
    const mt = state.filters.monthTo || "—";
    const scEl = $("#flt-journal-scope");
    const scLabel =
      scEl && scEl.selectedIndex >= 0 ? scEl.options[scEl.selectedIndex].text : t("exportScopeAll");
    const pl = state.filters.includePlanned ? "" : ` · Excl. ${t("filterPlanned")}`;
    return `${mf} – ${mt} · ${t("filterScope")}: ${scLabel}${pl}`;
  }

  function exportChartPng(chartDomId, filename) {
    const ch = state.charts[chartDomId];
    const el = document.getElementById(chartDomId);
    if (!ch || !el) return;

    const dark = isDarkTheme();
    const bg = dark ? "#121418" : "#FFFFFF";
    const titleColor = dark ? "#F4F5F7" : "#0B2253";
    const subColor = dark ? "#A1A8B6" : "#475874";
    const mutedColor = dark ? "#717888" : "#6C7D99";
    const borderColor = dark ? "#23262E" : "#E5ECF6";

    const card = el.closest(".card");
    const titleText = card?.querySelector(".card-title")?.textContent?.trim() || filename;
    const descText = card?.querySelector(".card-desc")?.textContent?.trim() || "";
    const scopeText = getActiveFilterSummaryText();
    const todayStr = new Date().toISOString().slice(0, 10);
    const footerText = t("exportSourceLine", todayStr);

    const chartDataUrl = ch.getDataURL({
      type: "png",
      pixelRatio: 2,
      backgroundColor: bg,
      excludeComponents: ["toolbox"],
    });

    const img = new Image();
    img.onload = () => {
      const padX = 48;
      const padTop = 44;
      const padBottom = 38;
      const headerW = Math.max(img.width, 900);
      const maxTextW = headerW - padX * 2;

      const tmpCanvas = document.createElement("canvas");
      const tmpCtx = tmpCanvas.getContext("2d");
      const fontFamily =
        '"Plus Jakarta Sans", "Inter", -apple-system, "PingFang SC", "Microsoft YaHei", sans-serif';

      const wrapLines = (text, font, maxWidth) => {
        if (!text) return [];
        tmpCtx.font = font;
        const words = text.split(/\s+/);
        const lines = [];
        let cur = "";
        for (const w of words) {
          const cand = cur ? `${cur} ${w}` : w;
          if (tmpCtx.measureText(cand).width <= maxWidth) {
            cur = cand;
          } else {
            if (cur) lines.push(cur);
            if (tmpCtx.measureText(w).width > maxWidth) {
              // CJK or unbroken long token wrap by char
              let slice = "";
              for (const chChar of w) {
                if (tmpCtx.measureText(slice + chChar).width > maxWidth) {
                  lines.push(slice);
                  slice = chChar;
                } else {
                  slice += chChar;
                }
              }
              cur = slice;
            } else {
              cur = w;
            }
          }
        }
        if (cur) lines.push(cur);
        return lines;
      };

      const titleFont = `800 32px ${fontFamily}`;
      const subFont = `500 22px ${fontFamily}`;
      const footerFont = `600 18px ${fontFamily}`;

      const titleLines = wrapLines(titleText, titleFont, maxTextW);
      const subFull = descText ? `${descText}  ·  ${scopeText}` : scopeText;
      const subLines = wrapLines(subFull, subFont, maxTextW);

      const headerH =
        padTop +
        titleLines.length * 42 +
        (subLines.length ? 8 + subLines.length * 30 : 0) +
        20;
      const footerH = 44 + padBottom;
      const totalW = headerW;
      const totalH = headerH + img.height + footerH;

      const canvas = document.createElement("canvas");
      canvas.width = totalW;
      canvas.height = totalH;
      const ctx = canvas.getContext("2d");

      ctx.fillStyle = bg;
      ctx.fillRect(0, 0, totalW, totalH);

      let y = padTop + 28;
      ctx.fillStyle = titleColor;
      ctx.font = titleFont;
      for (const line of titleLines) {
        ctx.fillText(line, padX, y);
        y += 42;
      }

      if (subLines.length) {
        y -= 4;
        ctx.fillStyle = subColor;
        ctx.font = subFont;
        for (const line of subLines) {
          ctx.fillText(line, padX, y);
          y += 30;
        }
      }

      const divY = headerH - 8;
      ctx.strokeStyle = borderColor;
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(padX, divY);
      ctx.lineTo(totalW - padX, divY);
      ctx.stroke();

      const imgX = Math.round((totalW - img.width) / 2);
      ctx.drawImage(img, imgX, headerH);

      const footDivY = headerH + img.height + 12;
      ctx.strokeStyle = borderColor;
      ctx.beginPath();
      ctx.moveTo(padX, footDivY);
      ctx.lineTo(totalW - padX, footDivY);
      ctx.stroke();

      ctx.fillStyle = mutedColor;
      ctx.font = footerFont;
      ctx.fillText(footerText, padX, footDivY + 30);

      const link = document.createElement("a");
      link.download = `${filename}.png`;
      link.href = canvas.toDataURL("image/png");
      document.body.appendChild(link);
      link.click();
      link.remove();
    };
    img.src = chartDataUrl;
  }

  // Marks a chart as exportable; getChart() reads the filename and mounts the card's Save PNG button.
  function toolboxSave(filename) {
    return { show: false, feature: { mySavePng: { show: false, __filename: filename } } };
  }

  function buildSparklineSvg(values, { stroke = "#2563EB", fill = "rgba(37, 99, 235, 0.12)" } = {}) {
    const nums = (values || []).filter((v) => typeof v === "number" && !Number.isNaN(v));
    if (nums.length < 2) return "";
    const w = 180;
    const h = 30;
    const padY = 4;
    const min = Math.min(...nums);
    const max = Math.max(...nums);
    const span = max - min || 1;
    const pts = nums.map((v, i) => {
      const x = (i / (nums.length - 1)) * w;
      const y = h - padY - ((v - min) / span) * (h - padY * 2);
      return [Number(x.toFixed(1)), Number(y.toFixed(1))];
    });
    const lineD = pts.map(([x, y], i) => `${i === 0 ? "M" : "L"}${x} ${y}`).join(" ");
    const areaD = `${lineD} L${w} ${h} L0 ${h} Z`;
    const [lastX, lastY] = pts[pts.length - 1];
    return `
      <svg class="kpi-sparkline" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" aria-hidden="true">
        <path d="${areaD}" fill="${fill}"></path>
        <path d="${lineD}" fill="none" stroke="${stroke}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"></path>
        <circle cx="${lastX}" cy="${lastY}" r="2.8" fill="${stroke}"></circle>
      </svg>
    `;
  }

  function animateCounters(container) {
    if (!container) return;
    container.querySelectorAll("[data-count-to]").forEach((el) => {
      const target = Number(el.dataset.countTo);
      if (Number.isNaN(target)) return;
      const decimals = Number(el.dataset.countDecimals || 0);
      const suffix = el.dataset.countSuffix || "";
      const duration = 420;
      const start = performance.now();
      const tick = (now) => {
        const progress = Math.min((now - start) / duration, 1);
        const eased = 1 - Math.pow(1 - progress, 3);
        const current = target * eased;
        el.textContent =
          decimals > 0
            ? `${current.toFixed(decimals)}${suffix}`
            : `${Math.round(current).toLocaleString("en-US")}${suffix}`;
        if (progress < 1) requestAnimationFrame(tick);
      };
      requestAnimationFrame(tick);
    });
  }

  function buildFilterParams() {
    const params = new URLSearchParams();
    if (state.filters.monthFrom) params.set("month_from", state.filters.monthFrom);
    if (state.filters.monthTo) params.set("month_to", state.filters.monthTo);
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

  // ---- Motion: sidebar lists slide open and shut, the page header fades in with the page ----
  const MOTION_EASE = "cubic-bezier(0.22, 1, 0.36, 1)";
  const prefersReducedMotion = () => Boolean(window.matchMedia?.("(prefers-reduced-motion: reduce)").matches);

  function isNavSubOpen(el) {
    return el.dataset.open ? el.dataset.open === "true" : !el.hidden;
  }

  // Open or close one sidebar list of sub-tabs; a list already moving turns around from where it is
  function setNavSubOpen(el, open) {
    if (!el || isNavSubOpen(el) === open) return;
    el.dataset.open = String(open);
    const still = prefersReducedMotion() || !el.animate || $("#app-shell").classList.contains("sidebar-collapsed");
    const fromHeight = el.hidden ? 0 : el.getBoundingClientRect().height;
    if (el._navAnim) {
      el._navAnim.cancel();
      el._navAnim = null;
    }
    if (still) {
      el.hidden = !open;
      return;
    }
    el.hidden = false;
    const cs = getComputedStyle(el);
    const full = { height: `${el.scrollHeight}px`, marginTop: cs.marginTop, marginBottom: cs.marginBottom, opacity: 1 };
    const shut = { height: "0px", marginTop: "0px", marginBottom: "0px", opacity: 0 };
    const start = { ...(open ? shut : full), height: `${fromHeight}px` };
    el.style.overflow = "hidden";
    const anim = el.animate([start, open ? full : shut], { duration: 220, easing: MOTION_EASE });
    el._navAnim = anim;
    anim.onfinish = () => {
      el._navAnim = null;
      el.style.overflow = "";
      if (!open) el.hidden = true;
    };
  }

  function fadeInEl(el) {
    if (!el || !el.animate || prefersReducedMotion()) return;
    el.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 240, easing: MOTION_EASE });
  }

  // Journal codes inside the current Scope (all journals when Scope is All)
  function scopeJournalCodes() {
    const all = state.filterOptions?.journals || [];
    const scope = state.filters.scope || "ALL";
    if (scope === "ALL") return all.map((j) => j.short_code);
    if (scope === "FLAGSHIP") return all.filter((j) => j.is_flagship).map((j) => j.short_code);
    if (scope === "SISTER") return all.filter((j) => !j.is_flagship).map((j) => j.short_code);
    return all.some((j) => j.short_code === scope) ? [scope] : [];
  }

  // Catalog journal dropdown lists only journals inside the Scope; a choice outside it goes back to "All"
  function fillPubJournalFilter() {
    const sel = $("#pub-journal-filter");
    if (!sel || !state.filterOptions) return;
    const codes = new Set(scopeJournalCodes());
    if (state.pubState.journal && !codes.has(state.pubState.journal)) state.pubState.journal = "";
    sel.innerHTML =
      `<option value="">${esc(t("optAllJournals"))}</option>` +
      state.filterOptions.journals
        .filter((j) => codes.has(j.short_code))
        .map((j) => `<option value="${esc(j.short_code)}">${esc(j.short_code)} — ${esc(j.name.replace("The Innovation ", ""))}</option>`)
        .join("");
    sel.value = state.pubState.journal;
  }

  // Clear the Catalog's own filters (journal, category, collection, WeChat status)
  function clearCatalogFilters() {
    Object.assign(state.pubState, { journal: "", category: "", collection: "", wechatStatus: "", page: 1 });
    ["#pub-journal-filter", "#pub-cat-filter", "#pub-vc-filter", "#pub-wechat-filter"].forEach((sel) => {
      const el = $(sel);
      if (el) el.value = "";
    });
  }

  // Escape closes only the window on top (pop-ups sit above side panels; a later panel sits above an earlier one)
  const escapeLayers = [];
  function closeOnEscape(el, close) {
    escapeLayers.push({ el, close });
  }
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    const open = escapeLayers.filter((l) => !l.el.hidden);
    if (!open.length) return;
    const z = (el) => Number.parseInt(getComputedStyle(el).zIndex, 10) || 0;
    open.sort((a, b) => z(a.el) - z(b.el) || (a.el.compareDocumentPosition(b.el) & Node.DOCUMENT_POSITION_FOLLOWING ? -1 : 1));
    open[open.length - 1].close();
  });

  async function apiGet(path, params) {
    const qs = params ? `?${params.toString()}` : "";
    const resp = await fetch(`${path}${qs}`, { cache: "no-store" });
    if (resp.status === 401 && path !== "/api/auth/me") {
      showAuthGate();
      throw new Error("Authentication required.");
    }
    if (!resp.ok) {
      const txt = await resp.text();
      throw new Error(`API ${path} failed (${resp.status}): ${txt}`);
    }
    return resp.json();
  }

  function getTimeGreeting() {
    const hr = new Date().getHours();
    if (hr < 12) return t("greetMorning");
    if (hr < 18) return t("greetAfternoon");
    return t("greetEvening");
  }

  function updateHeroHeader() {
    const v = state.activeView;
    const titleEl = $("#page-title");
    const subEl = $("#page-subtitle");
    if (v === "overview") {
      titleEl.textContent = getTimeGreeting();
      subEl.textContent = t("greetSubtitle");
    } else if (v === "journals") {
      titleEl.textContent = t("subtabJournals");
      subEl.textContent = t("cardScorecardDesc");
    } else if (v === "collections") {
      titleEl.textContent = t("subtabCollections");
      subEl.textContent = t("cardVcHeatmapDesc");
    } else if (v === "catalog") {
      titleEl.textContent = t("subtabCatalog");
      subEl.textContent = t("pillarInnovationSub");
    } else if (v === "cit-overview") {
      titleEl.textContent = `${t("pillarCitations")} · ${t("subtabCitOverview")}`;
      subEl.textContent = t("citOverviewSub");
    } else if (v === "cit-drivers") {
      titleEl.textContent = `${t("pillarCitations")} · ${t("subtabCitDrivers")}`;
      subEl.textContent = t("citDriversSub");
    } else if (v === "cit-papers") {
      titleEl.textContent = `${t("pillarCitations")} · ${t("subtabCitPapers")}`;
      subEl.textContent = t("citPapersSub");
    } else if (v === "cit-geography") {
      titleEl.textContent = `${t("pillarCitations")} · ${t("subtabCitGeography")}`;
      subEl.textContent = t("citGeoSub");
    } else if (v === "promo-platforms") {
      titleEl.textContent = `${t("pillarPromotion")} · ${t("subtabPromoPlatforms")}`;
      subEl.textContent = t("promoPlatformsSub");
    } else if (v === "promo-x") {
      titleEl.textContent = `${t("pillarPromotion")} · ${t("subtabPromoX")}`;
      subEl.textContent = t("promoXSub");
    } else if (v === "wechat") {
      titleEl.textContent = `${t("pillarPromotion")} · ${t("subtabWechat")}`;
      subEl.textContent = t("promoSubtitle");
    } else if (v === "trend-preprints") {
      titleEl.textContent = `${t("navSectionTrends")} · ${t("subtabTrendPreprints")}`;
      subEl.textContent = t("trendPreprintsSub");
    } else if (v === "trend-global") {
      titleEl.textContent = `${t("navSectionTrends")} · ${t("subtabTrendGlobal")}`;
      subEl.textContent = t("trendGlobalSub");
    } else if (v === "trend-cns") {
      titleEl.textContent = `${t("navSectionTrends")} · ${t("subtabTrendCns")}`;
      subEl.textContent = t("cnsFrontiersSub");
    } else if (v === "trend-internal") {
      titleEl.textContent = `${t("navSectionTrends")} · ${t("subtabTrendInternal")}`;
      subEl.textContent = t("trendInternalSub");
    } else if (v === "weekly-brief") {
      titleEl.textContent = t("pillarWeeklyBrief");
      subEl.textContent = t("pillarWeeklyBriefSub");
    } else if (v === "cns-h2h") {
      titleEl.textContent = `${t("navSectionCns")} · ${t("pillarCnsH2h")}`;
      subEl.textContent = t("cnsH2hSub");
    } else if (v === "cns-papers") {
      titleEl.textContent = `${t("navSectionCns")} · ${t("pillarCnsPapers")}`;
      subEl.textContent = t("cnsPapersSub");
    } else if (v === "ai-detection") {
      titleEl.textContent = t("aidTitle");
      subEl.textContent = t("aidSubtitle");
    } else if (v === "ethics-check") {
      titleEl.textContent = t("ethTitle");
      subEl.textContent = t("ethSubtitle");
    }
  }

  function updateJournalChartHeaders() {
    const isRank = state.leftJournalMode === "ranking";
    $("#left-journal-chart-title").textContent = isRank ? t("cardLeftRankingTitle") : t("cardLeftTrajTitle");
    $("#left-journal-chart-desc").textContent = isRank ? t("cardLeftRankingDesc") : t("cardLeftTrajDesc");

    const isCat = state.rightJournalMode === "categories";
    $("#right-journal-chart-title").textContent = isCat ? t("cardRightCatsTitle") : t("cardRightMixTitle");
    $("#right-journal-chart-desc").textContent = isCat ? t("cardRightCatsDesc") : t("cardRightMixDesc");
  }

  function getThemePref() {
    const saved = window.localStorage.getItem("innovation_theme");
    return saved === "dark" || saved === "light" || saved === "system" ? saved : "light";
  }

  function resolveDarkFromPref(pref) {
    if (pref === "dark") return true;
    if (pref === "system") {
      return Boolean(window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches);
    }
    return false;
  }

  function applyTheme(pref, { rerender = true } = {}) {
    const mode = pref === "dark" || pref === "light" || pref === "system" ? pref : "light";
    window.localStorage.setItem("innovation_theme", mode);
    const dark = resolveDarkFromPref(mode);
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    $$("#theme-toggle .seg-btn").forEach((b) => b.classList.toggle("active", b.dataset.themePref === mode));
    if (rerender) {
      ALL_VIEWS.forEach((v) => state.dirtyViews.add(v));
      renderActiveView();
    }
  }

  function syncLanguageUI() {
    const lang = window.I18N.lang;
    $$("#lang-toggle .seg-btn").forEach((b) => b.classList.toggle("active", b.dataset.lang === lang));
    $$("[data-auth-lang]").forEach((b) => b.classList.toggle("active", b.dataset.authLang === lang));
    window.I18N.applyStatic();
    updateHeroHeader();
    updateJournalChartHeaders();
    if (state.auth) applyAuthUI(state.auth);
    if (state.citStatus) renderLiveSyncStatus(state.citStatus);
    if (state.cnsStatus) renderCnsSyncStatus(state.cnsStatus);
    if (window.Promotion?.loadStatus) window.Promotion.loadStatus();
    if (state.filterOptions) {
      renderFilterDropdowns(state.filterOptions);
      renderSidebarMeta(state.filterOptions);
    }
    if (state.drawer.journal && !$("#journal-drawer").hidden) {
      renderJournalDrawerHeader(state.drawer.journal);
      loadDrawerPublications();
    }
    if (!$("#topic-authors-drawer").hidden && state.topicAuthors.authors.length) {
      renderTopicAuthorsHeader();
      renderTopicAuthorsList();
    }
    if (!$("#settings-drawer").hidden) {
      loadSettingsI18nStatus();
    }
    if (window.EthicsCheck?.refreshLanguage) window.EthicsCheck.refreshLanguage();
  }

  function setSidebarCollapsed(collapsed) {
    const shell = $("#app-shell");
    shell.classList.toggle("sidebar-collapsed", collapsed);
    window.localStorage.setItem("innovation_sidebar_collapsed", collapsed ? "1" : "0");
    const chk = $("#chk-compact-sidebar");
    if (chk) chk.checked = collapsed;
    setTimeout(() => Object.values(state.charts).forEach((c) => c && c.resize()), 240);
  }

  async function loadSettingsI18nStatus() {
    const el = $("#settings-i18n-status");
    if (!el) return;
    try {
      const st = await apiGet("/api/i18n/status");
      const labels = {
        azure: "Azure AI Translator F0",
        deepl: "DeepL API Free",
        mymemory: "MyMemory NMT (Free)",
        disabled: "Glossary Only",
      };
      const prov = labels[st.provider] || st.provider;
      el.textContent = t("settingsI18nStatus", prov, fmtNum(st.cache?.cached_count ?? 0));
    } catch (_err) {
      el.textContent = t("settingsI18nLoading");
    }
  }

  function openSettingsDrawer() {
    $("#settings-drawer").hidden = false;
    loadSettingsI18nStatus();
  }

  function closeSettingsDrawer() {
    $("#settings-drawer").hidden = true;
  }

  let dashboardBooted = false;
  let authUiBound = false;

  async function checkAuthState() {
    try {
      const resp = await fetch("/api/auth/me", { cache: "no-store" });
      if (!resp.ok) return { auth_enabled: false, authenticated: true, role: "admin" };
      return await resp.json();
    } catch {
      return { auth_enabled: false, authenticated: true, role: "admin" };
    }
  }

  function applyAuthUI(auth) {
    state.auth = auth;
    const rolePill = $("#auth-role-pill");
    const logoutBtn = $("#btn-logout");
    const isViewer = auth?.auth_enabled && auth?.role === "viewer";
    document.body.classList.toggle("role-viewer", Boolean(isViewer));

    if (auth?.auth_enabled && auth?.authenticated) {
      if (rolePill) {
        rolePill.hidden = false;
        rolePill.className = `auth-role-pill ${auth.role === "admin" ? "role-admin" : "role-viewer"}`;
        rolePill.textContent = auth.role === "admin" ? t("authRoleAdmin") : t("authRoleViewer");
      }
      if (logoutBtn) logoutBtn.hidden = false;
    } else {
      if (rolePill) rolePill.hidden = true;
      if (logoutBtn) logoutBtn.hidden = true;
    }
  }

  function showAuthGate(errMsg) {
    const gate = $("#auth-gate");
    const errEl = $("#auth-login-error");
    document.body.classList.add("auth-locked");
    if (gate) gate.hidden = false;
    if (errEl) {
      errEl.textContent = errMsg || "";
      errEl.hidden = !errMsg;
    }
    setTimeout(() => $("#auth-password-input")?.focus(), 40);
  }

  function hideAuthGate() {
    const gate = $("#auth-gate");
    const errEl = $("#auth-login-error");
    document.body.classList.remove("auth-locked");
    if (gate) gate.hidden = true;
    if (errEl) {
      errEl.textContent = "";
      errEl.hidden = true;
    }
  }

  async function bootDashboard() {
    if (dashboardBooted) return;
    dashboardBooted = true;
    if (document.body.classList.contains("role-viewer") && (state.activeView === "ai-detection" || state.activeView === "ethics-check")) {
      state.activeView = "overview";
      state.activePillar = "innovation";
    }
    bindUI();
    syncLanguageUI();
    await Promise.all([loadFilterOptions(), loadCitationStatus(), loadCnsStatus()]);
    await renderActiveView();
  }

  function bindAuthUI() {
    if (authUiBound) return;
    authUiBound = true;

    $$("[data-auth-lang]").forEach((btn) => {
      btn.addEventListener("click", () => {
        if (btn.dataset.authLang === window.I18N.lang) return;
        window.I18N.setLang(btn.dataset.authLang);
        syncLanguageUI();
      });
    });

    $("#auth-login-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const input = $("#auth-password-input");
      const btn = $("#btn-auth-submit");
      const errEl = $("#auth-login-error");
      const password = input?.value || "";
      if (!password) return;

      btn.disabled = true;
      btn.textContent = t("authSigningIn");
      errEl.hidden = true;
      try {
        const resp = await fetch("/api/auth/login", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ password }),
        });
        if (resp.status === 429) {
          showAuthGate(t("authRateLimited"));
          return;
        }
        if (!resp.ok) {
          showAuthGate(t("authInvalidPassword"));
          if (input) input.select();
          return;
        }
        const auth = await resp.json();
        if (input) input.value = "";
        applyAuthUI(auth);
        hideAuthGate();
        if (!dashboardBooted) {
          await bootDashboard();
        } else {
          await Promise.all([loadFilterOptions(), loadCitationStatus(), loadCnsStatus()]);
          ALL_VIEWS.forEach((v) => state.dirtyViews.add(v));
          await renderActiveView();
        }
      } catch {
        showAuthGate(t("authInvalidPassword"));
      } finally {
        btn.disabled = false;
        btn.textContent = t("authSignIn");
      }
    });

    $("#btn-logout")?.addEventListener("click", async () => {
      try {
        await fetch("/api/auth/logout", { method: "POST" });
      } finally {
        window.location.reload();
      }
    });
  }

  async function init() {
    $$("th[data-sort]").forEach((th) => {
      th.tabIndex = 0;
    });

    // Restore theme preference before rendering charts
    const themePref = getThemePref();
    applyTheme(themePref, { rerender: false });
    if (window.matchMedia) {
      window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
        if (getThemePref() === "system") applyTheme("system", { rerender: true });
      });
    }

    // Restore collapsed sidebar state
    const isCollapsed = window.localStorage.getItem("innovation_sidebar_collapsed") === "1";
    if (isCollapsed) $("#app-shell").classList.add("sidebar-collapsed");
    const chkCompact = $("#chk-compact-sidebar");
    if (chkCompact) chkCompact.checked = isCollapsed;

    bindAuthUI();
    syncLanguageUI();
    const auth = await checkAuthState();
    applyAuthUI(auth);
    if (auth.auth_enabled && !auth.authenticated) {
      showAuthGate();
      return;
    }
    hideAuthGate();
    await bootDashboard();
  }

  function bindUI() {
    // Collapsible sidebar
    $("#btn-collapse-sidebar").addEventListener("click", () => {
      setSidebarCollapsed(!$("#app-shell").classList.contains("sidebar-collapsed"));
    });

    // Settings Slide-Over Drawer (top-right gear icon)
    $("#btn-open-settings").addEventListener("click", openSettingsDrawer);
    $("#btn-close-settings").addEventListener("click", closeSettingsDrawer);
    $("#settings-drawer").addEventListener("click", (e) => {
      if (e.target === $("#settings-drawer")) closeSettingsDrawer();
    });
    closeOnEscape($("#settings-drawer"), closeSettingsDrawer);

    // Theme segmented control inside Settings
    $$("#theme-toggle .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => applyTheme(btn.dataset.themePref));
    });

    $("#chk-compact-sidebar").addEventListener("change", (e) => {
      setSidebarCollapsed(e.target.checked);
    });

    // Sidebar top-level pillar navigation
    $$(".nav-item[data-pillar]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const list = btn.hasAttribute("aria-controls") ? document.getElementById(btn.getAttribute("aria-controls")) : null;
        // Clicking the page you are already on opens or closes its list of sub-tabs, without changing the view
        if (list && state.activePillar === btn.dataset.pillar) {
          const open = !isNavSubOpen(list);
          setNavSubOpen(list, open);
          btn.setAttribute("aria-expanded", String(open));
          return;
        }
        switchPillar(btn.dataset.pillar);
        if (!list) $("#sidebar").classList.remove("open");
      });
    });

    // Horizontal sub-tabs inside each pillar (shown on top only while the sidebar is collapsed to icons)
    $$(".subtab-pill-btn[data-subtab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        switchView(btn.dataset.subtab);
      });
    });

    // The same sub-tabs listed under their page in the sidebar
    $$(".nav-subitem[data-subtab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        switchView(btn.dataset.subtab);
        $("#sidebar").classList.remove("open");
      });
    });

    $("#mobile-menu-btn").addEventListener("click", () => {
      $("#sidebar").classList.toggle("open");
    });

    // Top-bar quick search -> jumps straight to Catalog Explorer
    $("#quick-search-input").addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        const q = e.target.value.trim();
        clearCatalogFilters();
        state.pubState.q = q;
        state.pubState.page = 1;
        $("#pub-search").value = q;
        setCatalogMode("papers");
        state.dirtyViews.add("catalog");
        switchView("catalog");
      }
    });

    // Language toggle (inside Settings)
    $$("#lang-toggle .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        if (btn.dataset.lang === window.I18N.lang) return;
        window.I18N.setLang(btn.dataset.lang);
        syncLanguageUI();
        ALL_VIEWS.forEach((v) => state.dirtyViews.add(v));
        renderActiveView();
      });
    });

    // Global filters (month-precision YYYY-MM)
    $("#flt-month-from").addEventListener("change", (e) => {
      state.filters.monthFrom = e.target.value;
      if (state.filters.monthTo && state.filters.monthFrom > state.filters.monthTo) {
        state.filters.monthTo = state.filters.monthFrom;
        $("#flt-month-to").value = state.filters.monthTo;
      }
      invalidateAllAndRender();
    });
    $("#flt-month-to").addEventListener("change", (e) => {
      state.filters.monthTo = e.target.value;
      if (state.filters.monthFrom && state.filters.monthTo < state.filters.monthFrom) {
        state.filters.monthFrom = state.filters.monthTo;
        $("#flt-month-from").value = state.filters.monthFrom;
      }
      invalidateAllAndRender();
    });
    $("#flt-journal-scope").addEventListener("change", (e) => {
      state.filters.scope = e.target.value;
      state.internalTopics.field = "";
      fillPubJournalFilter();
      invalidateAllAndRender();
    });
    $("#flt-include-planned").addEventListener("change", (e) => {
      state.filters.includePlanned = e.target.checked;
      invalidateAllAndRender();
    });
    $("#btn-reset-filters").addEventListener("click", () => {
      const months = state.filterOptions?.months || [];
      state.filters.monthFrom = months.length ? months[0] : "";
      state.filters.monthTo = months.length ? months[months.length - 1] : "";
      state.filters.scope = "ALL";
      state.filters.includePlanned = true;
      clearCatalogFilters();
      state.pubState.q = "";
      state.internalTopics.field = "";
      state.trendPreprintsFilters.field = "";
      state.trendGlobalFilters.field = "";
      state.cnsFrontiersFilters.field = "";
      $("#flt-month-from").value = state.filters.monthFrom;
      $("#flt-month-to").value = state.filters.monthTo;
      $("#flt-journal-scope").value = "ALL";
      $("#flt-include-planned").checked = true;
      fillPubJournalFilter();
      $("#pub-search").value = "";
      $("#quick-search-input").value = "";
      invalidateAllAndRender();
    });

    // Journals chart switchers
    $$("#left-journal-mode .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        $$("#left-journal-mode .seg-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.leftJournalMode = btn.dataset.mode;
        const isRank = state.leftJournalMode === "ranking";
        $("#journal-metric-select").hidden = !isRank;
        $("#wrap-flagship-toggle").hidden = isRank;
        updateJournalChartHeaders();
        if (state.journalData) renderLeftJournalChart();
      });
    });

    $("#journal-metric-select").addEventListener("change", () => {
      if (state.journalData) renderLeftJournalChart();
    });
    $("#toggle-include-flagship-lines").addEventListener("change", () => {
      if (state.journalData) renderLeftJournalChart();
    });

    $$("#right-journal-mode .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        $$("#right-journal-mode .seg-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.rightJournalMode = btn.dataset.mode;
        updateJournalChartHeaders();
        if (state.categoryData) renderRightJournalChart();
      });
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

    // Internal Trending Topics controls (under TRENDS -> The Innovation)
    $$("#internal-topics-sort-toggle .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        $$("#internal-topics-sort-toggle .seg-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.internalTopics.sortBy = btn.dataset.sort || "cites_ytd";
        state.internalTopics.page = 1;
        loadInternalTopicsPanel();
      });
    });

    $$("#trend-internal-line-mode .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        $$("#trend-internal-line-mode .seg-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.internalTopics.lineMode = btn.dataset.mode || "cites";
        if (state.internalTopics.data) renderInternalTopicsLineChart(state.internalTopics.data);
      });
    });

    let intTopicsSearchTimer = null;
    $("#internal-topics-search").addEventListener("input", (e) => {
      clearTimeout(intTopicsSearchTimer);
      intTopicsSearchTimer = setTimeout(() => {
        state.internalTopics.q = e.target.value;
        state.internalTopics.page = 1;
        loadInternalTopicsPanel();
      }, 240);
    });

    $("#internal-topics-field").addEventListener("change", (e) => {
      state.internalTopics.field = e.target.value;
      state.internalTopics.page = 1;
      loadInternalTopicsPanel();
    });

    $("#int-topics-prev").addEventListener("click", () => {
      if (state.internalTopics.page > 1) {
        state.internalTopics.page -= 1;
        loadInternalTopicsPanel();
      }
    });
    $("#int-topics-next").addEventListener("click", () => {
      state.internalTopics.page += 1;
      loadInternalTopicsPanel();
    });

    // Catalog inline toggle
    $$("#catalog-view-toggle .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        setCatalogMode(btn.dataset.view);
        if (state.catalogView === "hygiene") loadQualityData();
      });
    });

    // WeChat queue toggle & pagination
    $$("#wechat-queue-toggle .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        $$("#wechat-queue-toggle .seg-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.wechatQueueMode = btn.dataset.queue;
        state.wechatQueuePage = 1;
        if (state.wechatData) renderWeChatQueueTable(state.wechatData);
      });
    });
    $("#wc-queue-prev").addEventListener("click", () => {
      if (state.wechatQueuePage > 1) {
        state.wechatQueuePage -= 1;
        if (state.wechatData) renderWeChatQueueTable(state.wechatData);
      }
    });
    $("#wc-queue-next").addEventListener("click", () => {
      state.wechatQueuePage += 1;
      if (state.wechatData) renderWeChatQueueTable(state.wechatData);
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
    $("#pub-journal-filter").addEventListener("change", (e) => {
      state.pubState.journal = e.target.value;
      state.pubState.page = 1;
      loadPublications();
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
      if (state.pubState.journal) p.set("journals", state.pubState.journal);
      if (state.pubState.q) p.set("q", state.pubState.q);
      if (state.pubState.category) p.set("category", state.pubState.category);
      if (state.pubState.collection) p.set("collection", state.pubState.collection);
      if (state.pubState.wechatStatus) p.set("wechat_status", state.pubState.wechatStatus);
      window.location.href = `/api/dashboard/publications/export.csv?${p.toString()}`;
    });

    $("#dq-severity-filter").addEventListener("change", () => {
      state.qualityPage = 1;
      if (state.qualityData) renderQualityTable(state.qualityData);
    });
    $("#dq-prev").addEventListener("click", () => {
      if (state.qualityPage > 1) {
        state.qualityPage -= 1;
        if (state.qualityData) renderQualityTable(state.qualityData);
      }
    });
    $("#dq-next").addEventListener("click", () => {
      state.qualityPage += 1;
      if (state.qualityData) renderQualityTable(state.qualityData);
    });

    // Live Refresh & Citation controls
    $("#btn-refresh-live").addEventListener("click", triggerFullLiveRefresh);
    $("#btn-sync-empty-cta").addEventListener("click", triggerFullLiveRefresh);

    $$("#cit-journal-mode-toggle .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        $$("#cit-journal-mode-toggle .seg-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.citJournalMode = btn.dataset.mode;
        if (state.citOverviewData) renderCitByJournalChart(state.citOverviewData);
      });
    });

    $$("#cit-estif-mode-toggle .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        $$("#cit-estif-mode-toggle .seg-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.citEstIfMode = btn.dataset.mode;
        if (state.citEstIfData) renderCitEstIfChart(state.citEstIfData);
      });
    });

    $$("#table-cit-scorecard th[data-sort]").forEach((th) => {
      th.addEventListener("click", () => {
        const key = th.dataset.sort;
        if (state.citScorecardSort.key === key) {
          state.citScorecardSort.dir = state.citScorecardSort.dir === "desc" ? "asc" : "desc";
        } else {
          state.citScorecardSort.key = key;
          state.citScorecardSort.dir = key === "name" ? "asc" : "desc";
        }
        if (state.citOverviewData) renderCitScorecardTable(state.citOverviewData);
      });
    });

    $$("#driver-cat-stat-toggle .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        $$("#driver-cat-stat-toggle .seg-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.citDriverCatStat = btn.dataset.stat;
        if (state.citDriversData) renderCitDriverCategoryChart(state.citDriversData);
      });
    });

    $$("#driver-vc-stat-toggle .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        $$("#driver-vc-stat-toggle .seg-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.citDriverVcStat = btn.dataset.stat;
        if (state.citDriversData) renderCitDriverCollectionChart(state.citDriversData);
      });
    });

    $$("#cit-paper-mode-toggle .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        $$("#cit-paper-mode-toggle .seg-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.citPaperState.mode = btn.dataset.mode || "spikes";
        state.citPaperState.page = 1;
        syncGlobalFilterBarMode();
        loadCitTopPapers();
      });
    });
    $$("#cit-spike-window-toggle .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        $$("#cit-spike-window-toggle .seg-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.citPaperState.window = btn.dataset.window || "14d";
        state.citPaperState.page = 1;
        loadCitTopPapers();
      });
    });

    let citPaperSearchTimer = null;
    $("#cit-paper-search").addEventListener("input", (e) => {
      clearTimeout(citPaperSearchTimer);
      citPaperSearchTimer = setTimeout(() => {
        state.citPaperState.q = e.target.value;
        state.citPaperState.page = 1;
        loadCitTopPapers();
      }, 240);
    });
    $("#cit-paper-cat-filter").addEventListener("change", (e) => {
      state.citPaperState.category = e.target.value;
      state.citPaperState.page = 1;
      loadCitTopPapers();
    });
    $("#cit-paper-intl-only").addEventListener("change", (e) => {
      state.citPaperState.internationalOnly = e.target.checked;
      state.citPaperState.page = 1;
      loadCitTopPapers();
    });
    $("#cit-paper-prev").addEventListener("click", () => {
      if (state.citPaperState.page > 1) {
        state.citPaperState.page -= 1;
        loadCitTopPapers();
      }
    });
    $("#cit-paper-next").addEventListener("click", () => {
      state.citPaperState.page += 1;
      loadCitTopPapers();
    });

    $$("#geo-country-mode-toggle .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        $$("#geo-country-mode-toggle .seg-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.citGeoCountryMode = btn.dataset.mode;
        if (state.citGeoData) renderCitGeoCountriesChart(state.citGeoData);
      });
    });

    $$("#geo-inst-sort-toggle .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        $$("#geo-inst-sort-toggle .seg-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.citGeoInstSort = btn.dataset.sort;
        if (state.citGeoData) renderCitGeoInstitutionsChart(state.citGeoData);
      });
    });
    $("#geo-inst-min-papers").addEventListener("change", (e) => {
      state.citGeoInstMinPapers = Number(e.target.value) || 1;
      if (state.citGeoData) renderCitGeoInstitutionsChart(state.citGeoData);
    });

    $$("#geo-author-role-toggle .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        $$("#geo-author-role-toggle .seg-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.citGeoAuthorRole = btn.dataset.role;
        state.citGeoAuthorPage = 1;
        if (state.citGeoData) renderCitGeoAuthorsTable(state.citGeoData);
      });
    });
    $$("#table-top-authors th[data-sort]").forEach((th) => {
      th.addEventListener("click", () => {
        const key = th.dataset.sort;
        if (state.citGeoAuthorSort.key === key) {
          state.citGeoAuthorSort.dir = state.citGeoAuthorSort.dir === "desc" ? "asc" : "desc";
        } else {
          state.citGeoAuthorSort.key = key;
          state.citGeoAuthorSort.dir = key === "name" ? "asc" : "desc";
        }
        state.citGeoAuthorPage = 1;
        if (state.citGeoData) renderCitGeoAuthorsTable(state.citGeoData);
      });
    });
    $("#geo-author-min-papers").addEventListener("change", (e) => {
      state.citGeoAuthorMinPapers = Number(e.target.value) || 2;
      state.citGeoAuthorPage = 1;
      if (state.citGeoData) renderCitGeoAuthorsTable(state.citGeoData);
    });
    $("#geo-authors-prev").addEventListener("click", () => {
      if (state.citGeoAuthorPage > 1) {
        state.citGeoAuthorPage -= 1;
        if (state.citGeoData) renderCitGeoAuthorsTable(state.citGeoData);
      }
    });
    $("#geo-authors-next").addEventListener("click", () => {
      state.citGeoAuthorPage += 1;
      if (state.citGeoData) renderCitGeoAuthorsTable(state.citGeoData);
    });

    bindTooltips();
    bindJournalDrawer();
    bindTopicAuthorsDrawer();
    bindExcelMenu();
    bindPaperEditorModal();
    bindCnsControls();
    bindUploadModal();

    window.addEventListener("resize", () => {
      Object.values(state.charts).forEach((ch) => ch && ch.resize());
    });
  }

  function setCatalogMode(mode) {
    state.catalogView = mode;
    $$("#catalog-view-toggle .seg-btn").forEach((b) => b.classList.toggle("active", b.dataset.view === mode));
    $("#catalog-papers-view").hidden = mode !== "papers";
    $("#catalog-hygiene-view").hidden = mode !== "hygiene";
  }

  // Catalog data-quality count: on the top sub-tab and on the sidebar item
  function setDqCount(n) {
    $("#subtab-dq-pill").textContent = n;
    $$("[data-dq-count]").forEach((el) => {
      el.textContent = n;
    });
  }

  function switchPillar(pillar) {
    state.activePillar = pillar;
    const defaults = {
      innovation: "overview",
      citations: "cit-overview",
      promotion: "wechat",
      trends: "trend-global",
      "weekly-brief": "weekly-brief",
      "cns-h2h": "cns-h2h",
      "cns-papers": "cns-papers",
      "ai-detection": "ai-detection",
      "ethics-check": "ethics-check",
    };
    const sub = state.activeSubtab[pillar] || defaults[pillar] || "overview";
    switchView(sub);
  }

  function switchView(view) {
    const pillar = VIEW_TO_PILLAR[view] || "innovation";
    const viewChanged = state.activeView !== view;
    state.activePillar = pillar;
    state.activeSubtab[pillar] = view;
    state.activeView = view;

    const isCns = CNS_VIEWS.has(view);
    const isBrief = view === "weekly-brief";
    const isAid = view === "ai-detection" || view === "ethics-check"; // Editorial Integrity: no catalog filters or citation sync widgets

    $$(".nav-item[data-pillar]").forEach((b) => b.classList.toggle("active", b.dataset.pillar === pillar));
    $$(".nav-item[aria-controls]").forEach((b) => b.setAttribute("aria-expanded", String(b.dataset.pillar === pillar)));
    $$(".nav-sub").forEach((el) => setNavSubOpen(el, el.id === `nav-sub-${pillar}`));
    $$(".nav-subitem[data-subtab]").forEach((b) => {
      const on = b.dataset.subtab === view;
      b.classList.toggle("active", on);
      if (on) b.setAttribute("aria-current", "page");
      else b.removeAttribute("aria-current");
    });
    $("#subtabs-innovation").hidden = pillar !== "innovation";
    $("#subtabs-citations").hidden = pillar !== "citations";
    $("#subtabs-trends").hidden = pillar !== "trends";
    $("#subtabs-promotion").hidden = pillar !== "promotion";

    const hasSubtabs = pillar === "innovation" || pillar === "citations" || pillar === "trends" || pillar === "promotion";
    $("#toolbar-subtabs-slot").hidden = !hasSubtabs;
    $("#hero-toolbar-row").classList.toggle("no-subtabs", !hasSubtabs);

    // Strictly separate Internal vs. CNS sync widgets & filter bars
    const isPromo = pillar === "promotion";
    const isX = view === "promo-x";
    $("#live-sync-widget").hidden = isCns || isAid || isPromo;
    $("#cns-sync-widget").hidden = !isCns;
    $("#promo-sync-widget").hidden = !isPromo || isX;
    if (isPromo && !isX && window.Promotion) window.Promotion.loadStatus();
    if (isCns) $("#sync-progress-strip").hidden = true;
    else $("#cns-progress-strip").hidden = true;

    $("#global-filter-bar").hidden = isCns || isBrief || isAid || isX;
    syncGlobalFilterBarMode();
    $("#cns-h2h-filter-bar").hidden = view !== "cns-h2h";
    $("#trend-preprints-filter-bar").hidden = view !== "trend-preprints";
    $("#trend-global-filter-bar").hidden = view !== "trend-global";
    $("#cns-frontiers-filter-bar").hidden = view !== "trend-cns";
    $("#x-filter-bar").hidden = !isX;
    $("#hero-toolbar-row").hidden = view === "cns-papers" || isBrief || isAid;

    $$(".subtab-pill-btn[data-subtab]").forEach((b) => b.classList.toggle("active", b.dataset.subtab === view));

    $$(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === `panel-${view}`));
    updateHeroHeader();
    if (viewChanged) fadeInEl($(".hero-banner")); // the header and filters change with the page, not before it
    return renderActiveView();
  }

  function syncGlobalFilterBarMode() {
    const isCitPillar = VIEW_TO_PILLAR[state.activeView] === "citations";
    const isCitSpikes = state.activeView === "cit-papers" && (state.citPaperState.mode || "spikes") === "spikes";
    const isRadar = state.activeView === "promo-platforms";
    const hidePlanned = isCitSpikes || isRadar;
    const prefixEl = $("#flt-date-prefix");
    const dateGroupEl = $("#flt-date-range-group");
    const plannedGroupEl = $("#flt-planned-group");
    const mentionsGroupEl = $("#flt-mentions-group");
    // On Radar & Platforms two dates sit side by side, so name both: when mentioned, when published
    if (prefixEl) prefixEl.hidden = !isCitPillar && !isRadar;
    if (mentionsGroupEl) mentionsGroupEl.hidden = !isRadar;
    if (dateGroupEl) dateGroupEl.hidden = false;
    if (plannedGroupEl) plannedGroupEl.hidden = hidePlanned;
  }

  function invalidateAllAndRender() {
    syncFilterNarrowedState();
    ALL_VIEWS.forEach((v) => state.dirtyViews.add(v));
    state.pubState.page = 1;
    state.citPaperState.page = 1;
    state.internalTopics.page = 1;
    state.journalData = null;
    state.qualityData = null;
    renderActiveView();
  }

  function bindTooltips() {
    const tipEl = document.createElement("div");
    tipEl.className = "ui-tooltip";
    tipEl.setAttribute("role", "tooltip");
    document.body.appendChild(tipEl);

    let activeTarget = null;

    const positionTip = (target) => {
      const text = target.dataset.tip;
      if (!text) return;
      tipEl.textContent = text;
      tipEl.classList.add("visible");

      const rect = target.getBoundingClientRect();
      const tipRect = tipEl.getBoundingClientRect();
      const margin = 10;

      let left = rect.left + rect.width / 2 - tipRect.width / 2;
      left = Math.max(margin, Math.min(left, window.innerWidth - tipRect.width - margin));

      let top = rect.top - tipRect.height - 8;
      if (top < margin) top = rect.bottom + 8;

      tipEl.style.left = `${Math.round(left)}px`;
      tipEl.style.top = `${Math.round(top)}px`;
    };

    const hideTip = () => {
      activeTarget = null;
      tipEl.classList.remove("visible");
    };

    document.addEventListener("pointerover", (e) => {
      const target = e.target.closest("[data-tip]");
      if (!target || !target.dataset.tip) {
        if (activeTarget) hideTip();
        return;
      }
      if (target !== activeTarget) {
        activeTarget = target;
        positionTip(target);
      }
    });

    document.addEventListener("pointerout", (e) => {
      if (!activeTarget) return;
      const related = e.relatedTarget;
      if (!related || !activeTarget.contains(related)) hideTip();
    });

    window.addEventListener("scroll", hideTip, true);
    window.addEventListener("resize", hideTip);
  }

  function bindJournalDrawer() {
    const backdrop = $("#journal-drawer");
    const closeDrawer = () => {
      backdrop.hidden = true;
      state.drawer.journal = null;
      $$("#table-journal-scorecard tbody tr").forEach((tr) => tr.classList.remove("row-selected"));
    };

    $("#btn-close-drawer").addEventListener("click", closeDrawer);
    backdrop.addEventListener("click", (e) => {
      if (e.target === backdrop) closeDrawer();
    });
    closeOnEscape(backdrop, closeDrawer);

    let drawerSearchTimer = null;
    $("#drawer-pub-search").addEventListener("input", (e) => {
      clearTimeout(drawerSearchTimer);
      drawerSearchTimer = setTimeout(() => {
        state.drawer.q = e.target.value;
        state.drawer.page = 1;
        loadDrawerPublications();
      }, 220);
    });

    $("#drawer-prev").addEventListener("click", () => {
      if (state.drawer.page > 1) {
        state.drawer.page -= 1;
        loadDrawerPublications();
      }
    });
    $("#drawer-next").addEventListener("click", () => {
      state.drawer.page += 1;
      loadDrawerPublications();
    });

    $("#btn-drawer-open-catalog").addEventListener("click", () => {
      const j = state.drawer.journal;
      if (!j) return;
      const code = j.short_code;
      closeDrawer();
      state.pubState.journal = code;
      state.pubState.page = 1;
      $("#pub-journal-filter").value = code;
      setCatalogMode("papers");
      state.dirtyViews.add("catalog");
      switchView("catalog");
    });
  }

  function openJournalDrawer(journal) {
    state.drawer.journal = journal;
    state.drawer.q = "";
    state.drawer.page = 1;
    $("#drawer-pub-search").value = "";
    renderJournalDrawerHeader(journal);
    $("#journal-drawer").hidden = false;
    loadDrawerPublications();
  }

  function renderJournalDrawerHeader(j) {
    const badge = $("#drawer-journal-code");
    badge.textContent = j.short_code;
    badge.className = `journal-badge${j.is_flagship ? " flagship" : ""}`;
    $("#drawer-journal-name").textContent = j.name;
    $("#drawer-journal-sub").textContent = t("drawerMeta", j.launch_year, j.issue_count, j.avg_per_issue);
    $("#drawer-journal-stats").innerHTML = `
      <div class="drawer-stat" data-tip="${esc(t("tipDrawerPapers"))}">
        <div class="drawer-stat-label">${esc(t("thPapers"))}<i class="info-dot">i</i></div>
        <div class="drawer-stat-val">${fmtNum(j.total_publications)}</div>
      </div>
      <div class="drawer-stat" data-tip="${esc(t("tipDrawerResearch"))}">
        <div class="drawer-stat-label">${esc(t("thResearchPct"))}<i class="info-dot">i</i></div>
        <div class="drawer-stat-val">${fmtPct(j.original_research_pct)}</div>
      </div>
      <div class="drawer-stat" data-tip="${esc(t("tipDrawerReview"))}">
        <div class="drawer-stat-label">${esc(t("thReviewPct"))}<i class="info-dot">i</i></div>
        <div class="drawer-stat-val">${fmtPct(j.review_pct)}</div>
      </div>
      <div class="drawer-stat" data-tip="${esc(t("tipDrawerWechat"))}">
        <div class="drawer-stat-label">${esc(t("thWechatPct"))}<i class="info-dot">i</i></div>
        <div class="drawer-stat-val">${fmtPct(j.wechat_rate_pct)}</div>
      </div>
    `;
  }

  // After a paper is saved or deleted: reload this journal's totals so the panel's header matches its list
  async function refreshJournalDrawer() {
    const cur = state.drawer.journal;
    if (!cur || $("#journal-drawer").hidden) return;
    try {
      const jr = await apiGet("/api/dashboard/journals", buildFilterParams());
      const fresh = jr.journals.find((j) => j.short_code === cur.short_code);
      // A journal with no papers left in the range is not in the reply: show zeros, not the old totals
      state.drawer.journal = fresh || {
        ...cur,
        total_publications: 0,
        issue_count: 0,
        avg_per_issue: 0,
        original_research_pct: 0,
        review_pct: 0,
        wechat_rate_pct: 0,
      };
      renderJournalDrawerHeader(state.drawer.journal);
    } catch (err) {
      console.error(err);
    }
    loadDrawerPublications();
  }

  async function loadDrawerPublications() {
    const j = state.drawer.journal;
    if (!j) return;
    const p = buildFilterParams();
    p.set("journals", j.short_code);
    p.set("include_undated", "false"); // match the header's date-range totals
    if (state.drawer.q) p.set("q", state.drawer.q);
    p.set("page", String(state.drawer.page));
    p.set("page_size", String(state.drawer.pageSize));

    const data = await apiGet("/api/dashboard/publications", p);
    $("#drawer-pub-count").textContent = `${fmtNum(data.total)} ${t("papersUnit")}`;
    $("#drawer-page-info").textContent = t("pageInfo", data.page, data.total_pages);
    $("#drawer-prev").disabled = data.page <= 1;
    $("#drawer-next").disabled = data.page >= data.total_pages;

    const listEl = $("#drawer-pub-list");
    if (!data.items.length) {
      listEl.innerHTML = `<div style="text-align:center;color:#6c7d99;padding:28px;">${esc(t("emptyPublications"))}</div>`;
      return;
    }

    listEl.innerHTML = data.items
      .map((r) => {
        const wcLabel =
          r.wechat_status === "promoted"
            ? r.wechat_date || t("statusPromoted")
            : r.wechat_status === "pending"
            ? r.wechat_raw || t("statusPending")
            : t("statusNotPromoted");
        return `
          <div class="drawer-pub-item">
            <div class="drawer-pub-meta">
              <span>V${r.volume}·I${r.issue}</span>
              <span>·</span>
              ${r.issue_year == null ? `<span class="tag tag-warning">${esc(t("badgeNoDate"))}</span>` : `<span>${esc(r.issue_date || "—")}</span>`}
              ${r.is_planned ? `<span class="tag tag-planned">${esc(t("badgePlanned"))}</span>` : ""}
              <span class="tag">${esc(r.category)}</span>
              <span class="tag tag-${esc(r.wechat_status)}">${esc(wcLabel)}</span>
              <button type="button" class="btn btn-ghost btn-xs btn-edit-pub" data-pub-id="${r.id}" style="margin-left:auto;">${esc(t("btnEdit"))}</button>
            </div>
            <div class="pub-title">
              ${r.doi_url ? `<a href="${esc(r.doi_url)}" target="_blank" rel="noopener">${esc(r.title)}</a>` : esc(r.title)}
            </div>
            ${r.chinese_title ? `<div class="pub-zh">${esc(r.chinese_title)}</div>` : ""}
          </div>
        `;
      })
      .join("");

    listEl.querySelectorAll(".btn-edit-pub").forEach((btn) => {
      btn.addEventListener("click", () => openEditPaperModal(Number(btn.dataset.pubId)));
    });
  }

  function bindTopicAuthorsDrawer() {
    const backdrop = $("#topic-authors-drawer");
    if (!backdrop) return;
    const clearSelection = () => {
      $$("#table-cns-frontiers tbody tr, #table-trend-preprints tbody tr, #table-trend-global tbody tr").forEach((tr) =>
        tr.classList.remove("row-selected")
      );
    };
    const close = () => {
      backdrop.hidden = true;
      clearSelection();
    };
    $("#btn-close-topic-authors").addEventListener("click", close);
    backdrop.addEventListener("click", (e) => {
      if (e.target === backdrop) close();
    });
    closeOnEscape(backdrop, close);
    $("#btn-refresh-topic-authors").addEventListener("click", () => {
      if (state.topicAuthors.topicId) {
        openTopicAuthorsDrawer({ ...state.topicAuthors, refresh: true });
      }
    });
    const filterWrap = $("#ta-filter-toggle");
    if (filterWrap) {
      filterWrap.addEventListener("click", (e) => {
        const btn = e.target.closest(".seg-btn");
        if (!btn) return;
        state.topicAuthors.filter = btn.dataset.filter || "all";
        $$("#ta-filter-toggle .seg-btn").forEach((b) =>
          b.classList.toggle("active", b.dataset.filter === state.topicAuthors.filter)
        );
        renderTopicAuthorsList();
      });
    }
    const sortSel = $("#ta-sort-select");
    if (sortSel) {
      sortSel.addEventListener("change", (e) => {
        state.topicAuthors.sortBy = e.target.value || "topic_citations";
        renderTopicAuthorsList();
      });
    }
    const exportBtn = $("#btn-export-topic-authors");
    if (exportBtn) {
      exportBtn.addEventListener("click", exportTopicAuthorsCsv);
    }
    ["#table-cns-frontiers", "#table-trend-preprints", "#table-trend-global"].forEach((sel) => {
      const tbl = $(sel);
      if (!tbl) return;
      tbl.addEventListener("click", (e) => {
        const row = e.target.closest("tr.topic-author-row");
        if (!row) return;
        tbl.querySelectorAll("tbody tr").forEach((tr) => tr.classList.remove("row-selected"));
        row.classList.add("row-selected");
        openTopicAuthorsDrawer({
          topicId: row.dataset.topicId,
          topicName: row.dataset.topicName,
          fieldName: row.dataset.fieldName,
          scope: row.dataset.scope || "global",
          refresh: false,
        });
      });
    });
  }

  function _getFilteredSortedTopicAuthors() {
    const authors = state.topicAuthors.authors || [];
    const filter = state.topicAuthors.filter || "all";
    const sortBy = state.topicAuthors.sortBy || "topic_citations";
    const filtered = authors.filter((a) => {
      if (filter === "new") return Boolean(a.is_new_target);
      if (filter === "past") return !a.is_new_target;
      return true;
    });
    return filtered.slice().sort((a, b) => {
      if (sortBy === "h_index") {
        return (b.h_index ?? -1) - (a.h_index ?? -1) || (b.topic_citations || 0) - (a.topic_citations || 0);
      }
      if (sortBy === "career_citations") {
        return (b.career_citations || 0) - (a.career_citations || 0) || (b.h_index ?? -1) - (a.h_index ?? -1);
      }
      return (
        (b.topic_citations || 0) - (a.topic_citations || 0) ||
        (b.topic_works_count || 0) - (a.topic_works_count || 0) ||
        (b.h_index ?? -1) - (a.h_index ?? -1)
      );
    });
  }

  function _taSkeletonHtml() {
    return Array.from({ length: 3 })
      .map(
        () => `
          <div class="ta-skeleton-card" aria-hidden="true">
            <div class="ta-skel-line w-45"></div>
            <div class="ta-skel-line w-65"></div>
            <div class="ta-skel-grid">
              <div class="ta-skel-box"></div>
              <div class="ta-skel-box"></div>
              <div class="ta-skel-box"></div>
              <div class="ta-skel-box"></div>
            </div>
            <div class="ta-skel-line" style="width:90%"></div>
          </div>
        `
      )
      .join("");
  }

  function renderTopicAuthorsHeader() {
    const ta = state.topicAuthors;
    const scopeKey = ta.scope === "cns" ? "taScopeCns" : ta.scope === "preprints" ? "taScopePreprints" : "taScopeGlobal";
    $("#ta-drawer-scope").textContent = t(scopeKey);
    $("#ta-drawer-title").textContent = window.I18N.dyn(ta.topicName || ta.topicId);
    const fetchedLabel = ta.fetchedAt ? formatLocalSyncTime(ta.fetchedAt) : "";
    const months = ta.lookbackMonths || (ta.scope === "preprints" ? 12 : 24);
    $("#ta-drawer-sub").textContent = ta.cached
      ? t("taSubCached", fmtNum(ta.worksScanned || 0), fetchedLabel, months)
      : t("taSubLive", fmtNum(ta.worksScanned || 0), months);
    const oaLink = $("#btn-ta-openalex");
    if (oaLink) {
      const isUrl = ta.topicId && String(ta.topicId).startsWith("http");
      oaLink.hidden = !isUrl;
      if (isUrl) oaLink.href = ta.topicId;
    }

    const sum = ta.summary || {};
    const totalCount = sum.total_authors ?? ta.authors.length;
    const newCount = sum.new_targets ?? ta.authors.filter((a) => a.is_new_target).length;
    const pastCount = sum.past_innovation_authors ?? ta.authors.filter((a) => !a.is_new_target).length;

    $("#ta-drawer-stats").innerHTML = `
      <div class="drawer-stat">
        <div class="drawer-stat-label">${esc(t("taStatAuthors"))}</div>
        <div class="drawer-stat-val">${fmtNum(totalCount)}</div>
      </div>
      <div class="drawer-stat">
        <div class="drawer-stat-label">${esc(t("taStatNew"))}</div>
        <div class="drawer-stat-val drawer-stat-val-amber">${fmtNum(newCount)}</div>
      </div>
      <div class="drawer-stat">
        <div class="drawer-stat-label">${esc(t("taStatPast"))}</div>
        <div class="drawer-stat-val drawer-stat-val-blue">${fmtNum(pastCount)}</div>
      </div>
    `;

    $$("#ta-filter-toggle .seg-btn").forEach((b) => {
      const f = b.dataset.filter;
      const base = f === "new" ? t("taFilterNew") : f === "past" ? t("taFilterPast") : t("taFilterAll");
      const cnt = f === "new" ? newCount : f === "past" ? pastCount : totalCount;
      b.textContent = `${base} (${fmtNum(cnt)})`;
      b.classList.toggle("active", f === ta.filter);
    });
    const sortSel = $("#ta-sort-select");
    if (sortSel) sortSel.value = ta.sortBy || "topic_citations";
  }

  function renderTopicAuthorsList() {
    const listEl = $("#ta-drawer-list");
    if (!state.topicAuthors.authors.length) {
      listEl.innerHTML = `<div class="author-status-msg">${esc(t("taEmpty"))}</div>`;
      return;
    }
    const items = _getFilteredSortedTopicAuthors();
    if (!items.length) {
      listEl.innerHTML = `<div class="author-status-msg">${esc(t("taFilterEmpty"))}</div>`;
      return;
    }
    listEl.innerHTML = items
      .map((a, idx) => {
        const jChips = (a.innovation_journals || [])
          .slice(0, 3)
          .map((jc) => `<span class="journal-badge ta-journal-chip ${jc === "XINN" ? "flagship" : ""}">${esc(jc)}</span>`)
          .join("");
        const badge = a.is_new_target
          ? `<span class="tag tag-signal-gap">${esc(t("taBadgeNew"))}</span>`
          : `<span class="tag tag-signal-strong_presence">${esc(t("taBadgePast", a.innovation_papers))}</span>${jChips}`;
        const nameHtml = a.author_id
          ? `<a href="${esc(a.author_id)}" target="_blank" rel="noopener">${esc(a.name)}</a>`
          : esc(a.name);
        const orcidHtml = a.orcid
          ? `<a href="${esc(a.orcid)}" target="_blank" rel="noopener" class="ta-orcid-link">ORCID ↗</a>`
          : "";
        const affilText = a.institution || "—";
        const countryHtml = a.country ? `<span class="ta-country-pill">${esc(a.country)}</span>` : "";
        const hVal = a.h_index !== null && a.h_index !== undefined ? fmtNum(a.h_index) : "—";
        const careerVal = a.career_citations ? fmtNum(a.career_citations) : "—";
        const papersHtml = (a.recent_papers || [])
          .map((rp) => {
            const titleHtml = rp.doi_url
              ? `<a href="${esc(rp.doi_url)}" target="_blank" rel="noopener">${esc(rp.title)}</a>`
              : esc(rp.title);
            const venueYear = [rp.venue, rp.year].filter(Boolean).join(" · ");
            const citesChip = `<span class="ta-cite-chip">${esc(t("taCitesSuffix", fmtNum(rp.cited_by_count || 0)))}</span>`;
            return `
              <div class="author-paper-row">
                <div class="author-paper-title">${titleHtml}</div>
                <div class="author-paper-meta">${venueYear ? `<span>${esc(venueYear)}</span>` : ""}${citesChip}</div>
              </div>
            `;
          })
          .join("");
        return `
          <div class="author-invite-card">
            <div class="author-card-head">
              <div class="author-card-identity">
                <span class="ta-rank-badge">#${idx + 1}</span>
                <div class="author-card-name">${nameHtml}</div>
                ${orcidHtml}
              </div>
              <div class="author-card-badges">${badge}</div>
            </div>
            <div class="author-card-affil">
              <span>${esc(affilText)}</span>
              ${countryHtml}
            </div>
            <div class="ta-metrics-grid">
              <div class="ta-metric-box">
                <div class="ta-metric-label">${esc(t("taMetricPapers"))}</div>
                <div class="ta-metric-val">${fmtNum(a.topic_works_count || 0)}</div>
              </div>
              <div class="ta-metric-box">
                <div class="ta-metric-label">${esc(t("taMetricTopicCites"))}</div>
                <div class="ta-metric-val">${fmtNum(a.topic_citations || 0)}</div>
              </div>
              <div class="ta-metric-box">
                <div class="ta-metric-label">${esc(t("taMetricHIndex"))}</div>
                <div class="ta-metric-val">${hVal}</div>
              </div>
              <div class="ta-metric-box">
                <div class="ta-metric-label">${esc(t("taMetricCareerCites"))}</div>
                <div class="ta-metric-val">${careerVal}</div>
              </div>
            </div>
            ${papersHtml ? `<div class="author-paper-list"><div class="ta-papers-heading">${esc(t("taRecentPapersLabel"))}</div>${papersHtml}</div>` : ""}
          </div>
        `;
      })
      .join("");
  }

  function exportTopicAuthorsCsv() {
    const items = _getFilteredSortedTopicAuthors();
    if (!items.length) return;
    const csvEsc = (v) => {
      const s = v === null || v === undefined ? "" : String(v);
      return `"${s.replace(/"/g, '""')}"`;
    };
    const headers = [
      "Rank",
      "Name",
      "Institution",
      "Country",
      "Status",
      "Innovation Papers",
      "Innovation Journals",
      "Topic Papers",
      "Topic Citations",
      "h-index",
      "Career Citations",
      "ORCID",
      "OpenAlex URL",
      "Top Paper Title",
      "Top Paper DOI",
    ];
    const rows = items.map((a, idx) => {
      const top = (a.recent_papers || [])[0] || {};
      return [
        idx + 1,
        a.name || "",
        a.institution || "",
        a.country || "",
        a.is_new_target ? "New Target" : "Published w/ Innovation",
        a.innovation_papers || 0,
        (a.innovation_journals || []).join("; "),
        a.topic_works_count || 0,
        a.topic_citations || 0,
        a.h_index ?? "",
        a.career_citations || 0,
        a.orcid || "",
        a.author_id || "",
        top.title || "",
        top.doi_url || "",
      ]
        .map(csvEsc)
        .join(",");
    });
    const csvContent = "\uFEFF" + [headers.map(csvEsc).join(","), ...rows].join("\n");
    const slug = (state.topicAuthors.topicName || state.topicAuthors.topicId || "topic")
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-+|-+$/g, "")
      .slice(0, 48) || "topic";
    const blob = new Blob([csvContent], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `topic-authors-${slug}.csv`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  async function openTopicAuthorsDrawer({ topicId, topicName, fieldName, scope, refresh = false }) {
    const backdrop = $("#topic-authors-drawer");
    if (!backdrop || !topicId) return;
    const prevFilter = refresh ? state.topicAuthors.filter || "all" : "all";
    const prevSort = refresh ? state.topicAuthors.sortBy || "topic_citations" : "topic_citations";
    state.topicAuthors = {
      topicId,
      topicName,
      fieldName,
      scope,
      authors: [],
      summary: {},
      filter: prevFilter,
      sortBy: prevSort,
      cached: false,
      fetchedAt: "",
      worksScanned: 0,
    };
    const scopeKey = scope === "cns" ? "taScopeCns" : scope === "preprints" ? "taScopePreprints" : "taScopeGlobal";
    $("#ta-drawer-scope").textContent = t(scopeKey);
    $("#ta-drawer-title").textContent = window.I18N.dyn(topicName || topicId);
    $("#ta-drawer-sub").textContent = t("taLoading");
    const oaLink = $("#btn-ta-openalex");
    if (oaLink) {
      const isUrl = topicId && String(topicId).startsWith("http");
      oaLink.hidden = !isUrl;
      if (isUrl) oaLink.href = topicId;
    }
    $("#ta-drawer-stats").innerHTML = "";
    const toolbar = $("#ta-drawer-toolbar");
    if (toolbar) toolbar.hidden = true;
    $("#ta-drawer-list").innerHTML = _taSkeletonHtml();
    $("#btn-refresh-topic-authors").disabled = true;
    backdrop.hidden = false;

    try {
      const p = new URLSearchParams({
        topic_id: topicId,
        scope: scope || "global",
      });
      if (topicName) p.set("topic_name", topicName);
      if (fieldName) p.set("field_name", fieldName);
      if (refresh) p.set("refresh", "true");
      const data = await apiGet("/api/cns/topic-authors", p);
      state.topicAuthors.authors = data.authors || [];
      state.topicAuthors.summary = data.summary || {};
      state.topicAuthors.cached = Boolean(data.cached);
      state.topicAuthors.fetchedAt = data.fetched_at || "";
      state.topicAuthors.worksScanned = data.works_scanned || 0;
      state.topicAuthors.lookbackMonths = data.lookback_months || 0;

      renderTopicAuthorsHeader();
      if (toolbar) toolbar.hidden = !state.topicAuthors.authors.length;
      renderTopicAuthorsList();
    } catch (err) {
      $("#ta-drawer-sub").textContent = "—";
      if (toolbar) toolbar.hidden = true;
      $("#ta-drawer-list").innerHTML = `<div class="author-status-msg" style="color:var(--rose)">${esc(t("taError", err.message || String(err)))}</div>`;
    } finally {
      $("#btn-refresh-topic-authors").disabled = false;
    }
  }

  function bindUploadModal() {
    const modal = $("#upload-modal");
    const fileInput = $("#upload-file-input");
    const dropzone = $("#upload-dropzone");
    const submitBtn = $("#btn-submit-upload");
    const confirmCheck = $("#upload-confirm-overwrite");
    const nameEl = $("#upload-selected-name");
    const statusEl = $("#upload-status");
    let chosenFile = null;

    const updateSubmitState = () => {
      submitBtn.disabled = !(chosenFile && confirmCheck.checked);
    };

    const resetModal = () => {
      chosenFile = null;
      fileInput.value = "";
      confirmCheck.checked = false;
      nameEl.textContent = "";
      submitBtn.disabled = true;
      submitBtn.textContent = t("btnImport");
      statusEl.hidden = true;
      statusEl.className = "upload-status";
    };

    const setFile = (file) => {
      if (!file) return;
      if (!file.name.toLowerCase().endsWith(".xlsx")) {
        statusEl.hidden = false;
        statusEl.className = "upload-status err";
        statusEl.textContent = t("onlyXlsxErr");
        return;
      }
      chosenFile = file;
      nameEl.textContent = t("selectedFile", file.name, (file.size / 1024 / 1024).toFixed(2));
      updateSubmitState();
      statusEl.hidden = true;
    };

    confirmCheck.addEventListener("change", updateSubmitState);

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
      if (!chosenFile || !confirmCheck.checked) return;
      submitBtn.disabled = true;
      submitBtn.textContent = t("btnImporting");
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
        statusEl.textContent = t(
          "importOk",
          fmtNum(s.publication_count),
          s.journal_count,
          s.collection_count,
          s.quality_issue_count
        );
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
        submitBtn.textContent = t("btnImport");
      }
    });
  }

  function renderFilterDropdowns(data) {
    const scopeSel = $("#flt-journal-scope");
    const currentScope = state.filters.scope || "ALL";
    scopeSel.innerHTML = [
      `<option value="ALL">${esc(t("scopeAll", data.journals.length))}</option>`,
      `<option value="FLAGSHIP">${esc(t("scopeFlagship"))}</option>`,
      `<option value="SISTER">${esc(t("scopeSister", Math.max(data.journals.length - 1, 0)))}</option>`,
      `<optgroup label="${esc(t("scopeIndividualGroup"))}">`,
      ...data.journals.map(
        (j) => `<option value="${esc(j.short_code)}">${esc(j.short_code)} — ${esc(j.name.replace("The Innovation ", ""))}</option>`
      ),
      `</optgroup>`,
    ].join("");
    scopeSel.value = currentScope;

    fillPubJournalFilter();

    const curCat = state.pubState.category;
    const catOptionsHtml =
      `<option value="">${esc(t("optAllCategories"))}</option>` +
      data.categories.map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join("");
    $("#pub-cat-filter").innerHTML = catOptionsHtml;
    $("#pub-cat-filter").value = curCat;

    const citCatSel = $("#cit-paper-cat-filter");
    if (citCatSel) {
      citCatSel.innerHTML = catOptionsHtml;
      citCatSel.value = state.citPaperState.category;
    }

    const curVc = state.pubState.collection;
    $("#pub-vc-filter").innerHTML =
      `<option value="">${esc(t("optAllVcs"))}</option>` +
      data.collections
        .map((v) => `<option value="${esc(v.code)}">${esc(v.code)} · ${esc(window.I18N.vcName(v))}</option>`)
        .join("");
    $("#pub-vc-filter").value = curVc;
  }

  function renderSidebarMeta(data) {
    const imp = data.latest_import;
    const live = data.catalog_counts;
    if (live && live.publications > 0) {
      $("#sidebar-dataset-meta").innerHTML = `
        <strong>${esc(t("sidebarPubs", fmtNum(live.publications)))}</strong>
        <div>${esc(t("sidebarMeta", live.journals, live.collections))}</div>
        ${imp ? `<div>${esc(t("sidebarCollecting", imp.collecting_date || "N/A"))}</div>` : ""}
      `;
      setDqCount(imp ? imp.quality_issue_count : 0);
      $("#hygiene-count-inline").textContent = imp ? imp.quality_issue_count : 0;
    } else if (imp) {
      $("#sidebar-dataset-meta").innerHTML = `
        <strong>${esc(t("sidebarPubs", fmtNum(imp.publication_count)))}</strong>
        <div>${esc(t("sidebarMeta", imp.journal_count, imp.collection_count))}</div>
        <div>${esc(t("sidebarCollecting", imp.collecting_date || "N/A"))}</div>
      `;
      setDqCount(imp.quality_issue_count);
      $("#hygiene-count-inline").textContent = imp.quality_issue_count;
    } else {
      $("#sidebar-dataset-meta").innerHTML = `<strong>${esc(t("sidebarNoWorkbook"))}</strong><div>${esc(t("sidebarUploadHint"))}</div>`;
      setDqCount("0");
      $("#hygiene-count-inline").textContent = "0";
    }
  }

  function renderMonthSelects() {
    const months = state.filterOptions?.months || [];
    const optHtml = buildMonthOptionsHtml(months);
    $("#flt-month-from").innerHTML = optHtml;
    $("#flt-month-to").innerHTML = optHtml;
    if (state.filters.monthFrom) $("#flt-month-from").value = state.filters.monthFrom;
    if (state.filters.monthTo) $("#flt-month-to").value = state.filters.monthTo;
  }

  // Tint any filter that is narrower than "everything", so a filtered view is obvious at a glance
  function syncFilterNarrowedState() {
    const months = state.filterOptions?.months || [];
    if (!months.length) return;
    const fromNarrowed = !!state.filters.monthFrom && state.filters.monthFrom !== months[0];
    const toNarrowed = !!state.filters.monthTo && state.filters.monthTo !== months[months.length - 1];
    const scopeNarrowed = !!state.filters.scope && state.filters.scope !== "ALL";
    const plannedNarrowed = !state.filters.includePlanned;
    $("#flt-month-from").classList.toggle("is-narrowed", fromNarrowed);
    $("#flt-month-to").classList.toggle("is-narrowed", toNarrowed);
    $("#flt-journal-scope").classList.toggle("is-narrowed", scopeNarrowed);
    $("#flt-include-planned").closest(".filter-check")?.classList.toggle("is-narrowed", plannedNarrowed);
    $("#btn-reset-filters").classList.toggle("is-active", fromNarrowed || toNarrowed || scopeNarrowed || plannedNarrowed);
  }

  function buildMonthOptionsHtml(months) {
    const byYear = new Map();
    for (const ym of months) {
      const yr = ym.slice(0, 4);
      if (!byYear.has(yr)) byYear.set(yr, []);
      byYear.get(yr).push(ym);
    }
    let html = "";
    for (const [yr, list] of byYear.entries()) {
      html += `<optgroup label="${esc(yr)}">`;
      html += list.map((ym) => `<option value="${esc(ym)}">${esc(ym)}</option>`).join("");
      html += `</optgroup>`;
    }
    return html;
  }

  async function loadFilterOptions() {
    const data = await apiGet("/api/dashboard/filters");
    const before = state.filterOptions?.months || [];
    state.filterOptions = data;

    // An end of the range that covered the whole catalogue keeps doing so when papers are added, imported or deleted;
    // otherwise a paper outside the old range stays hidden. A range the user narrowed is left alone.
    const months = data.months || [];
    if (months.length) {
      const { monthFrom, monthTo } = state.filters;
      if (!monthFrom || monthFrom === before[0]) state.filters.monthFrom = months[0];
      if (!monthTo || monthTo === before[before.length - 1]) state.filters.monthTo = months[months.length - 1];
    }
    renderMonthSelects();

    renderFilterDropdowns(data);
    syncFilterNarrowedState();
    renderSidebarMeta(data);
  }

  async function renderActiveView() {
    const v = state.activeView;
    if (v !== "weekly-brief" && !state.dirtyViews.has(v)) {
      setTimeout(() => Object.values(state.charts).forEach((c) => c && c.resize()), 30);
      return;
    }
    state.dirtyViews.delete(v);
    try {
      if (v === "overview") await loadOverviewPanel();
      else if (v === "journals") await loadJournalsPanel();
      else if (v === "collections") await loadCollectionsPanel();
      else if (v === "catalog") {
        await loadPublications();
        if (state.catalogView === "hygiene") await loadQualityData();
      } else if (v === "cit-overview") await loadCitOverviewPanel();
      else if (v === "cit-drivers") await loadCitDriversPanel();
      else if (v === "cit-papers") await loadCitTopPapers();
      else if (v === "cit-geography") await loadCitGeographyPanel();
      else if (v === "promo-platforms" && window.Promotion) await window.Promotion.load(v);
      else if (v === "promo-x" && window.XAnalytics) await window.XAnalytics.load();
      else if (v === "wechat") await loadWeChatPanel();
      else if (v === "trend-preprints") await loadPreprintTopicsPanel();
      else if (v === "trend-global") await loadGlobalHotTopicsPanel();
      else if (v === "trend-cns") await loadCnsFrontiersPanel();
      else if (v === "trend-internal") await loadInternalTopicsPanel();
      else if (v === "weekly-brief") await loadWeeklyBriefPanel();
      else if (v === "cns-h2h") await loadCnsH2hPanel();
      else if (v === "cns-papers") await loadCnsTopPapersPanel();
      else if (v === "ai-detection" && window.AIDetection) await window.AIDetection.load();
      else if (v === "ethics-check" && window.EthicsCheck) await window.EthicsCheck.load();
    } catch (err) {
      console.error(err);
    }
    setTimeout(() => Object.values(state.charts).forEach((c) => c && c.resize()), 40);
  }

  // ==================== VIEW 1: OVERVIEW ====================
  async function loadOverviewPanel() {
    const p = buildFilterParams();
    const [ov, tr, jr, wc, cat, cols] = await Promise.all([
      apiGet("/api/dashboard/overview", p),
      apiGet("/api/dashboard/trends", p),
      apiGet("/api/dashboard/journals", p),
      apiGet("/api/dashboard/wechat", p),
      apiGet("/api/dashboard/categories", p),
      apiGet("/api/dashboard/collections", p),
    ]);

    state.journalData = jr;
    state.wechatData = wc;
    state.categoryData = cat;

    const k = ov.kpis;
    setDqCount(k.quality_issues_total);
    $("#hygiene-count-inline").textContent = k.quality_issues_total;

    const yp = k.yoy_period;
    const yoyPeriodText = yp ? t("yoyPeriod", yp.year, yp.prev_year, yp.month_from, yp.month_to) : "";
    const yoyBadge =
      k.yoy_growth_pct !== null
        ? `<span class="kpi-chip ${k.yoy_growth_pct >= 0 ? "chip-blue" : "chip-rose"}">${k.yoy_growth_pct >= 0 ? "↗ +" : "↘ "}${k.yoy_growth_pct}%</span>`
        : `<span class="kpi-chip chip-blue">${esc(k.year_span)}</span>`;

    // Real annual series for KPI sparklines
    const sparkTotal = tr.annual.map((d) => d.total);
    const sparkJournals = tr.annual.map((d) => d.active_journals);
    const sparkResearch = cat.by_year.map((y) => y.pcts["Original Research"] || 0);
    const sparkWechat = wc.by_year.map((y) => y.recorded_rate_pct || 0);
    const sparkMultiCollection = tr.annual.map((d) => d.multi_collection_pct || 0);

    const undatedNote = $("#overview-undated-note");
    undatedNote.hidden = !k.undated_count;
    undatedNote.textContent = k.undated_count ? t("undatedNote", k.undated_count) : "";

    const kpiContainer = $("#overview-kpis");
    kpiContainer.innerHTML = `
      <div class="kpi-card kpi-card-featured" data-tip="${esc(t("tipTotalPubs", yoyPeriodText))}">
        <div class="kpi-label"><span>${esc(t("kpiTotalPubs"))}<i class="info-dot">i</i></span>${yoyBadge}</div>
        <div class="kpi-value" data-count-to="${k.total_publications}" data-count-decimals="0">${fmtNum(k.total_publications)}</div>
        <div class="kpi-sub">${esc(t("kpiIssuesSub", fmtNum(k.total_issues), k.avg_articles_per_issue, k.planned_count))}</div>
        ${buildSparklineSvg(sparkTotal, { stroke: "#93C5FD", fill: "rgba(147, 197, 253, 0.22)" })}
      </div>
      <div class="kpi-card" data-tip="${esc(t("tipActiveJournals"))}">
        <div class="kpi-label"><span>${esc(t("kpiActiveJournals"))}<i class="info-dot">i</i></span><span class="kpi-chip chip-blue">${esc(k.year_span)}</span></div>
        <div class="kpi-value" data-count-to="${k.active_journals}" data-count-decimals="0">${k.active_journals}</div>
        <div class="kpi-sub">${esc(t("kpiFlagshipSisterSub", fmtPct(k.flagship_share_pct), fmtPct(k.sister_share_pct)))}</div>
        ${buildSparklineSvg(sparkJournals, { stroke: "#1E4FD8", fill: "rgba(30, 79, 216, 0.12)" })}
      </div>
      <div class="kpi-card" data-tip="${esc(t("tipOriginalResearch"))}">
        <div class="kpi-label"><span>${esc(t("kpiOriginalResearch"))}<i class="info-dot">i</i></span><span class="kpi-chip chip-navy">${fmtNum(k.original_research_count)}</span></div>
        <div class="kpi-value" data-count-to="${k.original_research_pct}" data-count-decimals="1" data-count-suffix="%">${fmtPct(k.original_research_pct)}</div>
        <div class="kpi-sub">${esc(t("kpiResearchSub", fmtNum(k.original_research_count), fmtPct(k.review_pct), fmtPct(k.commentary_pct)))}</div>
        ${buildSparklineSvg(sparkResearch, { stroke: "#0B2253", fill: "rgba(11, 34, 83, 0.09)" })}
      </div>
      <div class="kpi-card" data-tip="${esc(t("tipWechatCoverage"))}">
        <div class="kpi-label"><span>${esc(t("kpiWechatCoverage"))}<i class="info-dot">i</i></span><span class="kpi-chip chip-sky">${fmtNum(k.wechat_promoted_count)}</span></div>
        <div class="kpi-value" data-count-to="${k.wechat_rate_pct}" data-count-decimals="1" data-count-suffix="%">${fmtPct(k.wechat_rate_pct)}</div>
        <div class="kpi-sub">${esc(t("kpiWechatSub", fmtNum(k.wechat_promoted_count), k.wechat_pending_count))}</div>
        ${buildSparklineSvg(sparkWechat, { stroke: "#0D9488", fill: "rgba(13, 148, 136, 0.13)" })}
      </div>
      <div class="kpi-card" data-tip="${esc(t("tipInterdisciplinary"))}">
        <div class="kpi-label"><span>${esc(t("kpiInterdisciplinary"))}<i class="info-dot">i</i></span><span class="kpi-chip chip-blue">${esc(t("kpiVcsTag", k.virtual_collections_count))}</span></div>
        <div class="kpi-value" data-count-to="${k.multi_collection_pct}" data-count-decimals="1" data-count-suffix="%">${fmtPct(k.multi_collection_pct)}</div>
        <div class="kpi-sub">${esc(t("kpiInterdiscSub", fmtNum(k.multi_collection_count)))}</div>
        ${buildSparklineSvg(sparkMultiCollection, { stroke: "#7C3AED", fill: "rgba(124, 58, 237, 0.12)" })}
      </div>
    `;
    animateCounters(kpiContainer);

    // Automatically switch Overview charts to monthly bars when user filters to a <=18-month slice
    const useMonthly = tr.monthly.length > 0 && tr.monthly.length <= 18 && tr.annual.length <= 2;
    const growthDescEl = $("#card-growth-desc");
    if (growthDescEl) {
      growthDescEl.textContent = useMonthly ? t("cardGrowthDescMonthly") : t("cardGrowthDesc");
    }
    const xLabels = useMonthly ? tr.monthly.map((d) => d.period) : tr.annual.map((d) => String(d.year));
    const growthSeries = [
      {
        name: t("seriesFlagship"),
        type: "bar",
        stack: "total",
        barMaxWidth: 38,
        itemStyle: { color: PALETTE.navy },
        data: (useMonthly ? tr.monthly : tr.annual).map((d) => d.flagship),
      },
      {
        name: t("seriesSisters"),
        type: "bar",
        stack: "total",
        barMaxWidth: 38,
        itemStyle: { color: PALETTE.electric, borderRadius: [6, 6, 0, 0] },
        data: (useMonthly ? tr.monthly : tr.annual).map((d) => d.sister),
      },
      {
        name: useMonthly ? t("seriesMom") : t("seriesYoy"),
        type: "line",
        yAxisIndex: 1,
        smooth: true,
        symbolSize: 8,
        itemStyle: { color: PALETTE.amber, borderColor: "#FFFFFF", borderWidth: 2 },
        lineStyle: { width: 2.8, color: PALETTE.amber },
        data: useMonthly ? tr.monthly.map((d) => d.mom_growth_pct) : tr.annual.map((d) => d.yoy_growth_pct),
      },
    ];

    getChart("chart-overview-growth").setOption({
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
      legend: { bottom: 0, itemWidth: 14, itemHeight: 10, itemGap: 14, textStyle: { fontSize: 11.5, color: "#475874" } },
      toolbox: toolboxSave("innovation_portfolio_growth"),
      grid: { top: 44, left: 56, right: 62, bottom: useMonthly ? 84 : 78 },
      xAxis: {
        type: "category",
        data: xLabels,
        ...xAxisTitle(useMonthly ? t("axisMonth") : t("axisYear"), useMonthly && xLabels.length > 8 ? 38 : 26),
        axisLine: { lineStyle: { color: "#D6E2F5" } },
        axisLabel: { color: "#475874", rotate: useMonthly && xLabels.length > 8 ? 30 : 0 },
      },
      yAxis: [
        { type: "value", name: t("axisPapers"), nameGap: 14, nameTextStyle: { align: "left", padding: [0, 0, 0, -28], color: "#6C7D99" }, splitLine: { lineStyle: { color: "#EEF3FA" } }, axisLabel: { color: "#6C7D99" } },
        { type: "value", name: useMonthly ? t("axisMom") : t("axisYoy"), nameGap: 14, nameTextStyle: { align: "right", padding: [0, -28, 0, 0], color: "#6C7D99" }, axisLabel: { formatter: "{value}%", color: "#6C7D99" }, splitLine: { show: false } },
      ],
      series: growthSeries,
    }, true);

    renderEditorialInsights(k, jr, wc, cols);
  }

  function renderEditorialInsights(k, jr, wc, cols) {
    const sisters = jr.journals.filter((j) => !j.is_flagship).sort((a, b) => b.total_publications - a.total_publications);
    const topSister = sisters[0] || jr.journals[0];
    const topIsFlagship = Boolean(topSister && topSister.is_flagship);
    const topVc = [...(cols?.collections || [])].sort((a, b) => b.count - a.count)[0];

    const grid = $("#overview-insights");
    grid.innerHTML = `
      <article class="insight-card" role="button" tabindex="0" data-insight="top-sister">
        <div class="insight-top">
          <span class="insight-icon">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"></polygon></svg>
          </span>
          <span class="insight-tag">${esc(t(topIsFlagship ? "insFlagshipTag" : "insTopSisterTag"))}</span>
        </div>
        <h3 class="insight-title">${esc(topSister ? t("insTopSisterTitle", topSister.name) : "—")}</h3>
        <p class="insight-desc">${esc(topSister ? t("insTopSisterDesc", fmtNum(topSister.total_publications), topSister.avg_per_issue, fmtPct(topSister.wechat_rate_pct)) : "")}</p>
        <div class="insight-cta">${esc(t("insActionInspect"))}</div>
      </article>

      <article class="insight-card" role="button" tabindex="0" data-insight="momentum">
        <div class="insight-top">
          <span class="insight-icon">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><polyline points="23 6 13.5 15.5 8.5 10.5 1 18"></polyline><polyline points="17 6 23 6 23 12"></polyline></svg>
          </span>
          <span class="insight-tag">${esc(t("insMomentumTag"))}</span>
        </div>
        <h3 class="insight-title">${esc(t("insMomentumTitle", fmtPct(k.sister_share_pct)))}</h3>
        <p class="insight-desc">${esc(t("insMomentumDesc", fmtNum(k.sister_count), fmtNum(k.flagship_count)))}</p>
        <div class="insight-cta">${esc(t("insActionInspect"))}</div>
      </article>

      <article class="insight-card" role="button" tabindex="0" data-insight="top-vc">
        <div class="insight-top">
          <span class="insight-icon">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><polygon points="12 2 2 7 12 12 22 7 12 2"></polygon><polyline points="2 17 12 22 22 17"></polyline><polyline points="2 12 12 17 22 12"></polyline></svg>
          </span>
          <span class="insight-tag">${esc(t("insTopVcTag"))}</span>
        </div>
        <h3 class="insight-title">${esc(topVc ? t("insTopVcTitle", window.I18N.vcLabel(topVc)) : "—")}</h3>
        <p class="insight-desc">${esc(topVc ? t("insTopVcDesc", fmtNum(topVc.count), fmtNum(topVc.flagship_count), fmtNum(topVc.sister_count)) : "")}</p>
        <div class="insight-cta">${esc(t("insActionInspect"))}</div>
      </article>

      <article class="insight-card" role="button" tabindex="0" data-insight="attention">
        <div class="insight-top">
          <span class="insight-icon">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M22 2L11 13"></path><polygon points="22 2 15 22 11 13 2 9 22 2"></polygon></svg>
          </span>
          <span class="insight-tag">${esc(t("insAttentionTag"))}</span>
        </div>
        <h3 class="insight-title">${esc(t("insAttentionTitle", k.wechat_pending_count, wc.summary.blank_published ?? wc.summary.blank ?? 0))}</h3>
        <p class="insight-desc">${esc(t("insAttentionDesc", fmtNum(wc.summary.blank_published ?? wc.summary.blank ?? 0)))}</p>
        <div class="insight-cta">${esc(t("insActionInspect"))}</div>
      </article>
    `;

    grid.querySelector('[data-insight="top-sister"]').addEventListener("click", () => {
      if (topSister) openJournalDrawer(topSister);
    });
    grid.querySelector('[data-insight="momentum"]').addEventListener("click", () => switchView("journals"));
    grid.querySelector('[data-insight="top-vc"]').addEventListener("click", () => switchView("collections"));
    grid.querySelector('[data-insight="attention"]').addEventListener("click", () => switchView("wechat"));
  }

  // ==================== VIEW 2: JOURNALS ====================
  async function loadJournalsPanel() {
    const p = buildFilterParams();
    const [jr, cat] = await Promise.all([
      apiGet("/api/dashboard/journals", p),
      apiGet("/api/dashboard/categories", p),
    ]);
    state.journalData = jr;
    state.categoryData = cat;

    renderJournalScorecardTable(jr);
    renderLeftJournalChart();
    renderRightJournalChart();
  }

  function renderLeftJournalChart() {
    const data = state.journalData;
    const ch = getChart("chart-journal-left");
    const trajNote = $("#journal-trajectories-note");
    if (trajNote) trajNote.hidden = true;
    if (state.leftJournalMode === "ranking") {
      const selEl = $("#journal-metric-select");
      const metric = selEl.value;
      const metricLabel = selEl.options[selEl.selectedIndex]?.text || metric;
      const isPct = metric.endsWith("_pct");
      const sorted = [...data.journals].sort((a, b) => (a[metric] ?? -1) - (b[metric] ?? -1));
      ch.setOption({
        tooltip: {
          trigger: "axis",
          axisPointer: { type: "shadow" },
          valueFormatter: (v) => (isPct ? `${v}%` : fmtNum(v)),
        },
        toolbox: toolboxSave(`journal_benchmark_${metric}`),
        grid: { top: 24, left: 138, right: 56, bottom: 52 },
        xAxis: {
          type: "value",
          max: isPct ? 100 : null,
          ...xAxisTitle(metricLabel, 28),
          splitLine: { lineStyle: { color: "#EEF3FA" } },
          axisLabel: { formatter: isPct ? "{value}%" : "{value}", color: "#6C7D99" },
        },
        yAxis: {
          type: "category",
          data: sorted.map((j) => (j.is_flagship ? t("flagshipStar") : j.short_name)),
          axisLabel: { fontSize: 11.5, color: "#1A2332" },
          axisLine: { lineStyle: { color: "#D6E2F5" } },
        },
        series: [
          {
            type: "bar",
            barMaxWidth: 20,
            label: {
              show: true,
              position: "right",
              fontSize: 11,
              color: "#0B2253",
              formatter: (p) => (isPct ? `${p.value}%` : fmtNum(p.value)),
            },
            data: sorted.map((j) => ({
              value: j[metric] ?? 0,
              itemStyle: {
                color: j.is_flagship ? PALETTE.navy : PALETTE.electric,
                borderRadius: [0, 6, 6, 0],
              },
            })),
          },
        ],
      }, true);
    } else {
      const includeFlagship = $("#toggle-include-flagship-lines").checked;
      const MIN_PAPERS = 20;
      const total = (s) => s.counts.reduce((acc, v) => acc + v, 0);
      const shown = data.annual_series.filter((s) => includeFlagship || !s.is_flagship);
      const seriesList = shown.filter((s) => total(s) >= MIN_PAPERS);
      const hidden = shown.filter((s) => total(s) < MIN_PAPERS);
      if (trajNote) {
        trajNote.hidden = !hidden.length;
        trajNote.textContent = hidden.length
          ? t("trajHiddenNote", hidden.map((s) => `${s.short_code} (${fmtNum(total(s))})`).join(", "), MIN_PAPERS)
          : "";
      }
      ch.setOption({
        title: seriesList.length
          ? { show: false }
          : { text: t(includeFlagship ? "trajEmpty" : "trajEmptySister", MIN_PAPERS), left: "center", top: "middle", textStyle: { fontSize: 13, fontWeight: 500, color: "#6C7D99" } },
        tooltip: { trigger: "axis" },
        legend: { type: "scroll", bottom: 0, textStyle: { fontSize: 11.5, color: "#475874" } },
        toolbox: toolboxSave("journal_trajectories"),
        grid: { top: 44, left: 56, right: 24, bottom: 76 },
        xAxis: {
          type: "category",
          data: data.years.map(String),
          ...xAxisTitle(t("axisYear"), 26),
          axisLine: { lineStyle: { color: "#D6E2F5" } },
          axisLabel: { color: "#475874" },
        },
        yAxis: {
          type: "value",
          name: t("axisPapersPerYear"),
          nameGap: 16,
          nameTextStyle: { align: "left", padding: [0, 0, 0, -32], color: "#6C7D99" },
          splitLine: { lineStyle: { color: "#EEF3FA" } },
          axisLabel: { color: "#6C7D99" },
        },
        series: seriesList.map((s, idx) => ({
          name: s.short_code,
          type: "line",
          smooth: true,
          symbolSize: 7,
          lineStyle: { width: s.is_flagship ? 3.5 : 2.3 },
          itemStyle: { color: PALETTE.series[idx % PALETTE.series.length] },
          data: s.counts,
        })),
      }, true);
    }
  }

  function renderRightJournalChart() {
    const data = state.categoryData;
    const ch = getChart("chart-journal-right");
    if (state.rightJournalMode === "categories") {
      const topCats = data.detailed.slice(0, 12).reverse();
      ch.setOption({
        tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
        toolbox: toolboxSave("editorial_detailed_categories"),
        grid: { top: 18, left: 135, right: 48, bottom: 52 },
        xAxis: { type: "value", ...xAxisTitle(t("axisPapers"), 28), splitLine: { lineStyle: { color: "#EEF3FA" } }, axisLabel: { color: "#6C7D99" } },
        yAxis: { type: "category", data: topCats.map((c) => c.category), axisLabel: { fontSize: 11.5, color: "#1A2332" }, axisLine: { lineStyle: { color: "#D6E2F5" } } },
        series: [
          {
            type: "bar",
            barMaxWidth: 20,
            itemStyle: { color: PALETTE.primary, borderRadius: [0, 6, 6, 0] },
            label: { show: true, position: "right", fontSize: 11, color: "#0B2253" },
            data: topCats.map((c) => c.count),
          },
        ],
      }, true);
    } else {
      const isPct = state.rightJournalMode === "mix_pct";
      const journals = data.by_journal;
      ch.setOption({
        tooltip: {
          trigger: "axis",
          axisPointer: { type: "shadow" },
          valueFormatter: (v) => (isPct ? `${v}%` : fmtNum(v)),
        },
        legend: { bottom: 0, itemWidth: 14, itemHeight: 10, itemGap: 10, textStyle: { fontSize: 11.5, color: "#475874" } },
        toolbox: toolboxSave("editorial_mix_by_journal"),
        grid: { top: 24, left: 138, right: 32, bottom: 104 },
        xAxis: {
          type: "value",
          max: isPct ? 100 : null,
          ...xAxisTitle(isPct ? t("axisSharePct") : t("axisPapers"), 26),
          splitLine: { lineStyle: { color: "#EEF3FA" } },
          axisLabel: { formatter: isPct ? "{value}%" : "{value}", color: "#6C7D99" },
        },
        yAxis: {
          type: "category",
          inverse: true,
          data: journals.map((j) => `${j.short_name} (${j.journal_code})`),
          axisLabel: { fontSize: 11, color: "#1A2332" },
          axisLine: { lineStyle: { color: "#D6E2F5" } },
        },
        series: data.macro_order.map((m) => ({
          name: window.I18N.macro(m),
          type: "bar",
          stack: "j",
          barMaxWidth: 20,
          itemStyle: { color: PALETTE.macro[m] || PALETTE.slate },
          data: journals.map((j) => (isPct ? j.pcts[m] || 0 : j.counts[m] || 0)),
        })),
      }, true);
    }
  }

  function renderJournalScorecardTable(data) {
    const { key, dir } = state.journalSort;
    setSortHeaders("#table-journal-scorecard", key, dir);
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
        const yoyHtml = j.yoy_new
          ? `<span class="kpi-chip chip-blue" title="${esc(t("yoyNewTip"))}">${esc(t("yoyNew"))}</span>`
          : j.yoy_growth_pct === null
            ? `<span style="color:#94a3b8">—</span>`
            : `<span class="kpi-chip ${j.yoy_growth_pct >= 0 ? "chip-blue" : "chip-rose"}">${j.yoy_growth_pct >= 0 ? "+" : ""}${j.yoy_growth_pct}%</span>`;

        return `
          <tr class="clickable" tabindex="0" data-journal-code="${esc(j.short_code)}" title="${esc(t("rowClickInspect", j.name))}">
            <td>
              <span class="journal-badge ${j.is_flagship ? "flagship" : ""}">${esc(j.short_code)}</span>
              <strong>${esc(j.is_flagship ? j.name : j.short_name)}</strong>
            </td>
            <td class="num">${j.launch_year || "—"}</td>
            <td class="num"><strong>${fmtNum(j.total_publications)}</strong></td>
            <td class="num">${j.issue_count}</td>
            <td class="num">${j.avg_per_issue}</td>
            <td class="num">
              <div class="mini-bar-cell">
                <span>${fmtPct(j.original_research_pct)}</span>
                <span class="mini-bar-track"><span class="mini-bar-fill" style="width:${j.original_research_pct}%;background:#0B2253"></span></span>
              </div>
            </td>
            <td class="num">${fmtPct(j.review_pct)}</td>
            <td class="num">${fmtPct(j.commentary_pct)}</td>
            <td class="num">
              <div class="mini-bar-cell">
                <span>${fmtPct(j.wechat_rate_pct)}</span>
                <span class="mini-bar-track"><span class="mini-bar-fill" style="width:${j.wechat_rate_pct}%;background:#2563EB"></span></span>
              </div>
            </td>
            <td class="num">${fmtPct(j.multi_vc_pct)}</td>
            <td class="num">${yoyHtml}</td>
          </tr>
        `;
      })
      .join("");

    tbody.querySelectorAll("tr[data-journal-code]").forEach((tr) => {
      tr.addEventListener("click", () => {
        const code = tr.dataset.journalCode;
        const journal = data.journals.find((j) => j.short_code === code);
        if (!journal) return;
        tbody.querySelectorAll("tr").forEach((el) => el.classList.remove("row-selected"));
        tr.classList.add("row-selected");
        openJournalDrawer(journal);
      });
    });
  }

  // ==================== VIEW 3: COLLECTIONS ====================
  function _topicLinkHtml(topicId, label) {
    if (topicId && String(topicId).startsWith("http")) {
      return `<a href="${esc(topicId)}" target="_blank" rel="noopener">${esc(label)}</a>`;
    }
    return esc(label);
  }

  async function loadCollectionsPanel() {
    const data = await apiGet("/api/dashboard/collections", buildFilterParams());
    if (window.I18N.lang === "zh") {
      const untranslatedVcs = (data.collections || []).filter((v) => !v.name_zh).map((v) => v.name_en);
      if (untranslatedVcs.length) await window.I18N.translateTexts(untranslatedVcs);
    }

    const vcs = [...data.collections].sort((a, b) => a.count - b.count);
    getChart("chart-vc-bars").setOption({
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
      legend: { bottom: 0, itemWidth: 14, itemHeight: 10, itemGap: 14, textStyle: { fontSize: 11.5, color: "#475874" } },
      toolbox: toolboxSave("virtual_collections_breakdown"),
      grid: { top: 20, left: 175, right: 44, bottom: 78 },
      xAxis: { type: "value", ...xAxisTitle(t("axisPapers"), 26), splitLine: { lineStyle: { color: "#EEF3FA" } }, axisLabel: { color: "#6C7D99" } },
      yAxis: {
        type: "category",
        data: vcs.map((v) => window.I18N.vcLabel(v)),
        axisLabel: { fontSize: 11.5, color: "#1A2332" },
        axisLine: { lineStyle: { color: "#D6E2F5" } },
      },
      series: [
        {
          name: t("legendFlagship"),
          type: "bar",
          stack: "vc",
          barMaxWidth: 20,
          itemStyle: { color: PALETTE.navy },
          data: vcs.map((v) => v.flagship_count),
        },
        {
          name: t("legendSister"),
          type: "bar",
          stack: "vc",
          barMaxWidth: 20,
          itemStyle: { color: PALETTE.electric, borderRadius: [0, 6, 6, 0] },
          data: vcs.map((v) => v.sister_count),
        },
      ],
    }, true);

    const hm = data.heatmap;
    const xLabels = hm.x_labels.map((lbl) => window.I18N.vcLabelFromEnString(lbl));
    const maxVal = Math.max(1, ...hm.data.map((d) => d[2]));
    getChart("chart-vc-heatmap").setOption({
      tooltip: {
        position: "top",
        formatter: (p) => {
          const [xi, yi, val] = p.value;
          return `<strong>${esc(hm.y_labels[yi])} (${esc(hm.y_codes[yi])})</strong><br/>
            ${esc(xLabels[xi])}: <b>${val}</b> ${esc(t("papersUnit"))}`;
        },
      },
      toolbox: toolboxSave("journal_collection_heatmap"),
      grid: { top: 26, left: 125, right: 24, bottom: 116 },
      xAxis: {
        type: "category",
        data: xLabels,
        splitArea: { show: true },
        axisLabel: { rotate: 35, fontSize: 11, color: "#1A2332" },
      },
      yAxis: {
        type: "category",
        name: t("thJournal"),
        nameGap: 10,
        nameTextStyle: { align: "left", padding: [0, 0, 0, -40], color: "#6C7D99", fontSize: 11 },
        inverse: true,
        data: hm.y_labels,
        splitArea: { show: true },
        axisLabel: { fontSize: 11.5, color: "#1A2332" },
      },
      visualMap: {
        min: 0,
        max: maxVal,
        calculable: true,
        orient: "horizontal",
        left: "center",
        bottom: 4,
        inRange: {
          color: ["#F8FBFF", "#DBEAFE", "#93C5FD", "#3B82F6", "#1E4FD8", "#0B2253"],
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
          emphasis: { itemStyle: { shadowBlur: 6, shadowColor: "rgba(11, 34, 83, 0.25)" } },
        },
      ],
    }, true);
  }

  function renderTopicTrendLinesChart(
    domId,
    xLabels,
    seriesList,
    { valueKey, xAxisName, yAxisName, filename, valueFormatter, emptyText }
  ) {
    const ch = getChart(domId);
    if (!ch) return;
    if (!xLabels || !xLabels.length || !seriesList || !seriesList.length) {
      ch.setOption(
        {
          title: {
            text: emptyText || t("emptyTrendLines"),
            left: "center",
            top: "middle",
            textStyle: { fontSize: 13, fontWeight: 500, color: "#6C7D99" },
          },
          xAxis: { show: false },
          yAxis: { show: false },
          series: [],
        },
        true
      );
      return;
    }

    const fmtVal = valueFormatter || ((v) => fmtNum(v));
    ch.setOption(
      {
        tooltip: {
          trigger: "axis",
          valueFormatter: (v) => fmtVal(v),
        },
        legend: {
          bottom: 0,
          type: "scroll",
          itemWidth: 14,
          itemHeight: 8,
          itemGap: 14,
          textStyle: { fontSize: 11.5, color: "#475874" },
        },
        toolbox: toolboxSave(filename),
        grid: { top: 38, left: 60, right: 24, bottom: 78 },
        xAxis: {
          type: "category",
          data: xLabels.map(String),
          ...xAxisTitle(xAxisName, 26),
          axisLine: { lineStyle: { color: "#D6E2F5" } },
          axisLabel: { fontSize: 11, color: "#475874" },
        },
        yAxis: {
          type: "value",
          name: yAxisName,
          nameGap: 14,
          nameTextStyle: { align: "left", padding: [0, 0, 0, -24], color: "#6C7D99" },
          splitLine: { lineStyle: { color: "#EEF3FA" } },
          axisLabel: { color: "#6C7D99", formatter: (v) => fmtVal(v) },
        },
        series: seriesList.map((s, idx) => {
          const color = PALETTE.series[idx % PALETTE.series.length];
          return {
            name: window.I18N.dyn(s.topic_name),
            type: "line",
            smooth: 0.25,
            symbol: "circle",
            symbolSize: 6,
            itemStyle: { color, borderColor: "#FFFFFF", borderWidth: 1.5 },
            lineStyle: { width: 2.5, color },
            data: s[valueKey] || [],
          };
        }),
      },
      true
    );
  }

  function renderInternalTopicsLineChart(data) {
    const tl = data?.trend_lines || { years: [], series: [] };
    const isPapers = state.internalTopics.lineMode === "papers";
    renderTopicTrendLinesChart("chart-trend-internal-lines", tl.years || [], tl.series || [], {
      valueKey: isPapers ? "papers" : "cites",
      xAxisName: t("axisYear"),
      yAxisName: isPapers ? t("axisLineAnnualPapers") : t("axisLineAnnualCites"),
      filename: `innovation_topics_trajectory_${state.internalTopics.lineMode}`,
      valueFormatter: (v) => fmtNum(v),
      emptyText: t("emptyTrendLinesFilter"),
    });
  }

  async function loadInternalTopicsPanel() {
    const p = buildFilterParams();
    p.set("sort_by", state.internalTopics.sortBy || "cites_ytd");
    p.set("page", String(state.internalTopics.page || 1));
    p.set("page_size", String(state.internalTopics.pageSize || 20));
    if (state.internalTopics.field) p.set("field", state.internalTopics.field);
    if (state.internalTopics.q) p.set("q", state.internalTopics.q);

    const data = await apiGet("/api/citations/topics", p);
    state.internalTopics.data = data;
    const isZh = window.I18N.lang === "zh";
    if (isZh) {
      const chartNames = (data.top_chart_topics || data.topics || []).map((r) => r.topic_name);
      const lineNames = (data.trend_lines?.series || []).map((r) => r.topic_name);
      const toTranslate = [
        ...(data.fields || []),
        ...chartNames,
        ...lineNames,
        ...(data.topics || []).map((r) => r.topic_name),
        data.summary?.top_ytd_topic,
        data.summary?.fastest_topic,
      ].filter(Boolean);
      if (toTranslate.length) await window.I18N.translateTexts(toTranslate);
    }

    $("#internal-topics-sync-hint").hidden = Boolean(data.topics_synced);

    const fSel = $("#internal-topics-field");
    let curF = state.internalTopics.field;
    if (curF && !(data.fields || []).includes(curF)) {
      state.internalTopics.field = "";
      return loadInternalTopicsPanel();
    }
    fSel.innerHTML =
      `<option value="">${esc(t("cnsOptAllFields"))}</option>` +
      (data.fields || []).map((f) => `<option value="${esc(f)}">${esc(window.I18N.dyn(f))}</option>`).join("");
    fSel.value = curF;

    const ytdYr = data.years?.ytd_year || new Date().getFullYear();
    const s = data.summary || {};
    const totalTopics = data.total ?? (s.total_topics || 0);
    const curPage = data.page || 1;
    const totalPages = data.total_pages || 1;
    $("#th-int-topic-ytd").textContent = t("thYtdCites", ytdYr);
    $("#internal-topics-count").textContent = t(
      "internalTopicsShowing",
      fmtNum((data.topics || []).length),
      fmtNum(totalTopics)
    );
    $("#int-topics-page-info").textContent = t("pageInfo", curPage, totalPages);
    $("#int-topics-prev").disabled = curPage <= 1;
    $("#int-topics-next").disabled = curPage >= totalPages;

    const topYtdLbl = s.top_ytd_topic ? window.I18N.dyn(s.top_ytd_topic) : "—";
    const fastLbl = s.fastest_topic ? window.I18N.dyn(s.fastest_topic) : "—";
    const kpiBox = $("#internal-topics-kpis");
    kpiBox.innerHTML = `
      <div class="kpi-card kpi-card-featured">
        <div class="kpi-label"><span>${esc(t("kpiIntTopYtd"))}</span><span class="kpi-chip">${fmtNum(s.top_ytd_cites || 0)} (${ytdYr})</span></div>
        <div class="kpi-value" style="font-size:18px;line-height:1.25;" title="${esc(s.top_ytd_topic || "")}">${esc(topYtdLbl)}</div>
        <div class="kpi-sub">${esc(t("kpiIntTopYtdSub", ytdYr))}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label"><span>${esc(t("kpiIntTopicsTotal"))}</span><span class="kpi-chip chip-blue">OpenAlex</span></div>
        <div class="kpi-value" data-count-to="${totalTopics}" data-count-decimals="0">${fmtNum(totalTopics)}</div>
        <div class="kpi-sub">${esc(t("kpiIntTopicsSub", fmtNum(s.cross_journal_topics || 0)))}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label"><span>${esc(t("kpiIntFastest"))}</span><span class="kpi-chip chip-amber">${s.fastest_growth_pct !== null && s.fastest_growth_pct !== undefined ? `${s.fastest_growth_pct >= 0 ? "+" : ""}${s.fastest_growth_pct}%` : "—"}</span></div>
        <div class="kpi-value" style="font-size:18px;line-height:1.25;" title="${esc(s.fastest_topic || "")}">${esc(fastLbl)}</div>
        <div class="kpi-sub">${esc(t("kpiIntFastestSub"))}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label"><span>${esc(t("kpiIntCoverage"))}</span><span class="kpi-chip chip-sky">2+</span></div>
        <div class="kpi-value">${fmtNum(s.cross_journal_topics || 0)} / ${fmtNum(totalTopics)}</div>
        <div class="kpi-sub">${esc(t("kpiIntCoverageSub"))}</div>
      </div>
    `;
    animateCounters(kpiBox);

    const sortKey = state.internalTopics.sortBy || "cites_ytd";
    const fieldMap = {
      cites_ytd: "cites_ytd",
      recent_12m: "recent_12m_papers",
      avg_citations: "avg_citations",
      papers: "papers",
    };
    const metricKey = fieldMap[sortKey] || "cites_ytd";
    const axisLabelMap = {
      cites_ytd: t("thYtdCites", ytdYr),
      recent_12m: t("thRecent12mPapers"),
      avg_citations: t("axisAvgCites"),
      papers: t("axisPapers"),
    };
    const top15 = [...(data.top_chart_topics || data.topics || [])].slice(0, 15).reverse();
    getChart("chart-internal-topics").setOption({
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        formatter: (items) => {
          const r = top15[items[0].dataIndex];
          if (!r) return "";
          const lbl = window.I18N.dyn(r.topic_name);
          const sub = isZh && lbl !== r.topic_name ? `<br/><span style="color:#6c7d99;font-size:11px;">${esc(r.topic_name)}</span>` : "";
          return `<strong>${esc(lbl)}</strong>${sub}<br/>
            ${esc(t("thPapers"))}: <b>${fmtNum(r.papers)}</b> (${esc(t("thRecent12mPapers"))}: <b>${r.recent_12m_papers}</b>)<br/>
            ${esc(t("thYtdCites", ytdYr))}: <b>${fmtNum(r.cites_ytd)}</b> · ${esc(t("thAvgCites"))}: <b>${r.avg_citations}</b>`;
        },
      },
      toolbox: toolboxSave(`innovation_hot_topics_${sortKey}`),
      grid: { top: 18, left: 300, right: 64, bottom: 54 },
      xAxis: { type: "value", ...xAxisTitle(axisLabelMap[sortKey] || t("axisCitations"), 28), splitLine: { lineStyle: { color: "#EEF3FA" } }, axisLabel: { color: "#6C7D99" } },
      yAxis: {
        type: "category",
        data: top15.map((r) => window.I18N.dyn(r.topic_name)),
        axisLabel: { fontSize: 11, color: "#1A2332", width: 280, overflow: "truncate" },
        axisLine: { lineStyle: { color: "#D6E2F5" } },
      },
      series: [
        {
          type: "bar",
          barMaxWidth: 20,
          itemStyle: { color: PALETTE.primary, borderRadius: [0, 6, 6, 0] },
          label: { show: true, position: "right", fontSize: 11, fontWeight: 700, color: PALETTE.navy, formatter: (p) => fmtNum(p.value) },
          data: top15.map((r) => r[metricKey] ?? 0),
        },
      ],
    }, true);

    renderInternalTopicsLineChart(data);

    const tbody = $("#table-internal-topics tbody");
    const rows = data.topics || [];
    if (!rows.length) {
      tbody.innerHTML = `<tr><td colspan="9" style="text-align:center;color:#6c7d99;padding:28px;">${esc(t("emptyInternalTopics"))}</td></tr>`;
      return;
    }
    tbody.innerHTML = rows
      .map((r) => {
        const lbl = window.I18N.dyn(r.topic_name);
        const showEnSub = isZh && lbl !== r.topic_name;
        const jBadges = (r.journals || [])
          .slice(0, 3)
          .map((jc) => `<span class="journal-badge ${jc === "XINN" ? "flagship" : ""}" style="font-size:10px;padding:1px 5px;margin-right:3px;">${esc(jc)}</span>`)
          .join("");
        const extraJ = (r.journals || []).length > 3 ? `<span class="tag">+${r.journals.length - 3}</span>` : "";
        let trendHtml = `<span style="color:#94a3b8">—</span>`;
        if (r.growth_pct !== null) {
          trendHtml = `<span class="kpi-chip ${r.growth_pct >= 0 ? "chip-blue" : "chip-rose"}">${r.growth_pct >= 0 ? "+" : ""}${r.growth_pct}%</span>`;
        } else if (r.is_new_surge) {
          trendHtml = `<span class="tag tag-promoted">${esc(t("newSurgeBadge"))}</span>`;
        }
        return `
          <tr>
            <td>
              <strong>${_topicLinkHtml(r.topic_id, lbl)}</strong>
              ${showEnSub ? `<div class="pub-zh">${esc(r.topic_name)}</div>` : ""}
            </td>
            <td><span class="tag">${esc(window.I18N.dyn(r.field_name))}</span></td>
            <td>${jBadges}${extraJ}</td>
            <td class="num"><strong>${fmtNum(r.papers)}</strong></td>
            <td class="num">${fmtNum(r.recent_12m_papers)}</td>
            <td class="num">${trendHtml}</td>
            <td class="num"><span class="cite-count-pill ${r.cites_ytd >= 100 ? "high" : ""}">${fmtNum(r.cites_ytd)}</span></td>
            <td class="num">${r.avg_citations}</td>
            <td class="num">${fmtNum(r.total_citations)}</td>
          </tr>
        `;
      })
      .join("");
  }

  // ==================== VIEW 5: PROMOTION -> WECHAT ====================
  async function loadWeChatPanel() {
    const data = await apiGet("/api/dashboard/wechat", buildFilterParams());
    state.wechatData = data;
    const s = data.summary;

    const wcKpis = $("#wechat-kpis");
    wcKpis.innerHTML = `
      <div class="kpi-card kpi-card-featured" data-tip="${esc(t("tipWechatRate"))}">
        <div class="kpi-label"><span>${esc(t("kpiWechatRate"))}<i class="info-dot">i</i></span><span class="kpi-chip">${fmtNum(s.promoted)} / ${fmtNum(s.total - s.blank)}</span></div>
        <div class="kpi-value" data-count-to="${s.recorded_rate_pct}" data-count-decimals="1" data-count-suffix="%">${fmtPct(s.recorded_rate_pct)}</div>
        <div class="kpi-sub">${esc(t("wcKpiRateSub"))}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label"><span>${esc(t("wcKpiPendingOnlyTitle"))}</span><span class="kpi-chip chip-amber">待推送</span></div>
        <div class="kpi-value" data-count-to="${s.pending}" data-count-decimals="0">${fmtNum(s.pending)}</div>
        <div class="kpi-sub">${esc(t("wcKpiPendingOnlySub"))}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label"><span>${esc(t("wcKpiMarkedTitle"))}</span><span class="kpi-chip chip-sky">${fmtPct(s.total - s.blank ? (s.marked_not_promoted / (s.total - s.blank)) * 100 : 0)}</span></div>
        <div class="kpi-value" data-count-to="${s.marked_not_promoted}" data-count-decimals="0">${fmtNum(s.marked_not_promoted)}</div>
        <div class="kpi-sub">${esc(t("wcKpiMarkedSub"))}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label"><span>${esc(t("wcKpiBlankTitle"))}</span><span class="kpi-chip chip-sky">${fmtPct(s.total ? (s.blank / s.total) * 100 : 0)}</span></div>
        <div class="kpi-value" data-count-to="${s.blank}" data-count-decimals="0">${fmtNum(s.blank)}</div>
        <div class="kpi-sub">${esc(t("wcKpiBlankSub"))}</div>
      </div>
    `;
    animateCounters(wcKpis);

    const wcJournals = [...data.by_journal].sort(
      (a, b) => (a.recorded_rate_pct - b.recorded_rate_pct) || (a.promoted - b.promoted)
    );
    getChart("chart-wechat-journal").setOption({
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        formatter: (items) => {
          const j = wcJournals[items[0].dataIndex];
          return `<strong>${esc(j.journal_name)} (${esc(j.journal_code)})</strong><br/>
            <b>${fmtPct(j.recorded_rate_pct)}</b> · ${esc(t("tooltipRateRecorded", fmtNum(j.promoted), fmtNum(j.total - j.blank), fmtNum(j.blank)))}`;
        },
      },
      toolbox: toolboxSave("wechat_by_journal"),
      grid: { top: 18, left: 138, right: 54, bottom: 52 },
      xAxis: {
        type: "value",
        max: 100,
        ...xAxisTitle(t("axisPromotionRatePct"), 28),
        splitLine: { lineStyle: { color: "#EEF3FA" } },
        axisLabel: { formatter: "{value}%", color: "#6C7D99" },
      },
      yAxis: {
        type: "category",
        data: wcJournals.map((j) =>
          j.journal_code === "XINN"
            ? t("flagshipStar")
            : j.journal_name.replace("The Innovation ", "")
        ),
        axisLabel: { fontSize: 11.5, color: "#1A2332" },
        axisLine: { lineStyle: { color: "#D6E2F5" } },
      },
      series: [
        {
          name: t("seriesCoveragePct"),
          type: "bar",
          barMaxWidth: 20,
          label: { show: true, position: "right", fontSize: 11, fontWeight: 700, color: "#0B2253", formatter: "{c}%" },
          data: wcJournals.map((j) => ({
            value: j.recorded_rate_pct,
            itemStyle: {
              color: j.journal_code === "XINN" ? PALETTE.navy : PALETTE.teal,
              borderRadius: [0, 6, 6, 0],
            },
          })),
        },
      ],
    }, true);

    const cats = [...data.by_category].sort((a, b) => a.recorded_rate_pct - b.recorded_rate_pct);
    getChart("chart-wechat-category").setOption({
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        formatter: (items) => {
          const c = cats[items[0].dataIndex];
          return `<strong>${esc(c.category)}</strong><br/><b>${fmtPct(c.recorded_rate_pct)}</b> · ${esc(t("tooltipRateRecorded", fmtNum(c.promoted), fmtNum(c.total - c.blank), fmtNum(c.blank)))}`;
        },
      },
      toolbox: toolboxSave("wechat_by_category"),
      grid: { top: 18, left: 132, right: 48, bottom: 52 },
      xAxis: { type: "value", max: 100, ...xAxisTitle(t("axisPromotionRatePct"), 28), splitLine: { lineStyle: { color: "#EEF3FA" } }, axisLabel: { formatter: "{value}%", color: "#6C7D99" } },
      yAxis: { type: "category", data: cats.map((c) => c.category), axisLabel: { fontSize: 11.5, color: "#1A2332" }, axisLine: { lineStyle: { color: "#D6E2F5" } } },
      series: [
        {
          type: "bar",
          barMaxWidth: 20,
          itemStyle: { color: PALETTE.primary, borderRadius: [0, 6, 6, 0] },
          label: { show: true, position: "right", fontSize: 11, color: "#0B2253", formatter: "{c}%" },
          data: cats.map((c) => c.recorded_rate_pct),
        },
      ],
    }, true);

    state.wechatQueuePage = 1;
    renderWeChatQueueTable(data);
  }

  function paginateSlice(items, page, pageSize, prevSel, infoSel, nextSel) {
    const total = items.length;
    const prevBtn = $(prevSel);
    const infoEl = $(infoSel);
    const nextBtn = $(nextSel);
    if (!total) {
      if (infoEl) infoEl.textContent = t("pageInfo", 1, 1);
      if (prevBtn) prevBtn.disabled = true;
      if (nextBtn) nextBtn.disabled = true;
      return { page: 1, slice: [] };
    }
    const totalPages = Math.max(1, Math.ceil(total / pageSize));
    const curPage = Math.max(1, Math.min(page || 1, totalPages));
    if (infoEl) infoEl.textContent = `${t("pageInfo", curPage, totalPages)} · ${fmtNum(total)}`;
    if (prevBtn) prevBtn.disabled = curPage <= 1;
    if (nextBtn) nextBtn.disabled = curPage >= totalPages;
    const start = (curPage - 1) * pageSize;
    return { page: curPage, slice: items.slice(start, start + pageSize) };
  }

  function renderWeChatQueueTable(data) {
    const isPendingTab = state.wechatQueueMode === "pending";
    const items = (isPendingTab ? data.pending_queue : data.recent_unpromoted) || [];
    const { page, slice } = paginateSlice(
      items,
      state.wechatQueuePage,
      state.wechatQueuePageSize,
      "#wc-queue-prev",
      "#wc-queue-page-info",
      "#wc-queue-next"
    );
    state.wechatQueuePage = page;
    const tbody = $("#table-wechat-queue tbody");
    if (!slice.length) {
      tbody.innerHTML = `<tr><td colspan="6" style="text-align:center;color:#6c7d99;padding:22px;">${esc(t("emptyQueue"))}</td></tr>`;
      return;
    }
    tbody.innerHTML = slice
      .map(
        (r) => `
        <tr data-wc-pub-id="${r.id}">
          <td><span class="journal-badge ${r.journal_code === "XINN" ? "flagship" : ""}">${esc(r.journal_code)}</span></td>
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

  // ==================== VIEW 4: CATALOG (EXPLORER + HYGIENE) ====================
  async function loadPublications() {
    const p = buildFilterParams();
    if (state.pubState.journal && scopeJournalCodes().includes(state.pubState.journal)) p.set("journals", state.pubState.journal);
    if (state.pubState.q) p.set("q", state.pubState.q);
    if (state.pubState.category) p.set("category", state.pubState.category);
    if (state.pubState.collection) p.set("collection", state.pubState.collection);
    if (state.pubState.wechatStatus) p.set("wechat_status", state.pubState.wechatStatus);
    p.set("page", String(state.pubState.page));
    p.set("page_size", String(state.pubState.pageSize));

    const data = await apiGet("/api/dashboard/publications", p);
    $("#pub-count-label").textContent = t("explorerShowing", data.items.length, fmtNum(data.total));
    $("#pub-page-info").textContent = t("pageInfo", data.page, data.total_pages);
    $("#pub-prev").disabled = data.page <= 1;
    $("#pub-next").disabled = data.page >= data.total_pages;

    const tbody = $("#table-publications tbody");
    if (!data.items.length) {
      tbody.innerHTML = `<tr><td colspan="7" style="text-align:center;color:#6c7d99;padding:28px;">${esc(t("emptyPublications"))}</td></tr>`;
      return;
    }

    const isZh = window.I18N.lang === "zh";
    if (isZh) {
      const missingTitles = data.items.filter((r) => !r.chinese_title && r.title).map((r) => r.title);
      if (missingTitles.length) await window.I18N.translateTexts(missingTitles);
    }

    tbody.innerHTML = data.items
      .map((r) => {
        const wcLabel =
          r.wechat_status === "promoted"
            ? r.wechat_date || t("statusPromoted")
            : r.wechat_status === "pending"
            ? r.wechat_raw || t("statusPending")
            : t("statusNotPromoted");
        const vcTags = r.collections
          .map((c) => `<span class="tag">${esc(window.I18N.vcLabelFromEnString(c))}</span>`)
          .join("");
        const zhSub = r.chinese_title || (isZh && window.I18N.dyn(r.title) !== r.title ? window.I18N.dyn(r.title) : "");

        return `
          <tr>
            <td style="white-space:nowrap">
              <span class="journal-badge ${r.journal_code === "XINN" ? "flagship" : ""}">${esc(r.journal_code)}</span>
            </td>
            <td style="white-space:nowrap">
              <div>V${r.volume}·I${r.issue}</div>
              <div class="pub-zh">${r.issue_year == null ? `<span class="tag tag-warning">${esc(t("badgeNoDate"))}</span>` : esc(r.issue_date || "—")}${r.is_planned ? ` <span class="tag tag-planned">${esc(t("badgePlanned"))}</span>` : ""}</div>
            </td>
            <td>
              <div class="pub-title">
                ${r.doi_url ? `<a href="${esc(r.doi_url)}" target="_blank" rel="noopener">${esc(r.title)}</a>` : esc(r.title)}
              </div>
              ${zhSub ? `<div class="pub-zh">${esc(zhSub)}</div>` : ""}
              ${r.doi ? `<div class="pub-zh" style="font-family:monospace;font-size:11px;">${esc(r.doi)}</div>` : ""}
            </td>
            <td style="white-space:nowrap"><span class="tag">${esc(r.category)}</span></td>
            <td><div class="tag-list">${vcTags || `<span style="color:#94a3b8">—</span>`}</div></td>
            <td style="white-space:nowrap">
              <span class="tag tag-${esc(r.wechat_status)}">${esc(wcLabel)}</span>
            </td>
            <td class="num">
              <button type="button" class="btn btn-ghost btn-xs btn-edit-pub" data-pub-id="${r.id}">${esc(t("btnEdit"))}</button>
            </td>
          </tr>
        `;
      })
      .join("");

    tbody.querySelectorAll(".btn-edit-pub").forEach((btn) => {
      btn.addEventListener("click", () => openEditPaperModal(Number(btn.dataset.pubId)));
    });
  }

  async function loadQualityData() {
    if (!state.qualityData) {
      state.qualityData = await apiGet("/api/dashboard/quality");
    }
    const data = state.qualityData;
    setDqCount(data.total);
    $("#hygiene-count-inline").textContent = data.total;

    $("#quality-kpis").innerHTML = `
      <div class="kpi-card kpi-card-featured" data-tip="${esc(t("tipDqTotal"))}">
        <div class="kpi-label"><span>${esc(t("dqKpiTotal"))}<i class="info-dot">i</i></span><span class="kpi-chip">${esc(t("dqKpiAutoTag"))}</span></div>
        <div class="kpi-value">${fmtNum(data.total)}</div>
        <div class="kpi-sub">${esc(t("dqKpiTotalSub"))}</div>
      </div>
      <div class="kpi-card" data-tip="${esc(t("tipDqErrors"))}">
        <div class="kpi-label"><span>${esc(t("dqKpiErrors"))}<i class="info-dot">i</i></span><span class="kpi-chip chip-rose">${esc(t("dqKpiErrorsTag"))}</span></div>
        <div class="kpi-value">${fmtNum(data.by_severity.error)}</div>
        <div class="kpi-sub">${esc(t("dqKpiErrorsSub"))}</div>
      </div>
      <div class="kpi-card" data-tip="${esc(t("tipDqWarnings"))}">
        <div class="kpi-label"><span>${esc(t("dqKpiWarnings"))}<i class="info-dot">i</i></span><span class="kpi-chip chip-amber">${esc(t("dqKpiWarningsTag"))}</span></div>
        <div class="kpi-value">${fmtNum(data.by_severity.warning)}</div>
        <div class="kpi-sub">${esc(t("dqKpiWarningsSub"))}</div>
      </div>
      <div class="kpi-card" data-tip="${esc(t("tipDqInfo"))}">
        <div class="kpi-label"><span>${esc(t("dqKpiInfo"))}<i class="info-dot">i</i></span><span class="kpi-chip chip-blue">${esc(t("dqKpiInfoTag"))}</span></div>
        <div class="kpi-value">${fmtNum(data.by_severity.info)}</div>
        <div class="kpi-sub">${esc(t("dqKpiInfoSub"))}</div>
      </div>
    `;

    state.qualityPage = 1;
    renderQualityTable(data);
  }

  function renderQualityTable(data) {
    const sev = $("#dq-severity-filter").value;
    const allRows = data.issues || [];
    const rows = sev ? allRows.filter((i) => i.severity === sev) : allRows;
    const { page, slice } = paginateSlice(
      rows,
      state.qualityPage,
      state.qualityPageSize,
      "#dq-prev",
      "#dq-page-info",
      "#dq-next"
    );
    state.qualityPage = page;
    const tbody = $("#table-quality tbody");
    if (!slice.length) {
      tbody.innerHTML = `<tr><td colspan="7" style="text-align:center;color:#6c7d99;padding:24px;">${esc(t("emptyQuality"))}</td></tr>`;
      return;
    }
    tbody.innerHTML = slice
      .map(
        (i) => `
        <tr>
          <td><span class="tag tag-${esc(i.severity)}">${esc(window.I18N.severity(i.severity))}</span></td>
          <td style="white-space:nowrap"><code>${esc(i.issue_type)}</code></td>
          <td style="white-space:nowrap"><strong>${esc(i.sheet_name)}</strong> · ${esc(t("rowLabel", i.sheet_row))}</td>
          <td><code>${esc(i.field_name)}</code></td>
          <td><code>${esc(i.raw_value || "—")}</code></td>
          <td><code>${esc(i.normalized_value || "—")}</code></td>
          <td>${esc(i.message)}</td>
        </tr>
      `
      )
      .join("");
  }

  // ==================== LIVE SYNC & FULL REFRESH ====================
  function formatLocalSyncTime(rawUtc) {
    if (!rawUtc) return "—";
    try {
      const iso = rawUtc.includes("T") ? rawUtc : `${rawUtc.replace(" ", "T")}Z`;
      const d = new Date(iso);
      if (Number.isNaN(d.getTime())) return rawUtc;
      const locale = window.I18N.lang === "zh" ? "zh-CN" : "en-US";
      return d.toLocaleString(locale, {
        month: "short",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
        hour12: false,
      });
    } catch {
      return rawUtc;
    }
  }

  // Every sync runs daily, so data older than 36 h means at least one scheduled run was missed
  const STALE_SYNC_HOURS = 36;
  function isSyncStale(rawUtc) {
    if (!rawUtc) return false;
    const iso = rawUtc.includes("T") ? rawUtc : `${rawUtc.replace(" ", "T")}Z`;
    const d = new Date(iso);
    return !Number.isNaN(d.getTime()) && Date.now() - d.getTime() > STALE_SYNC_HOURS * 3600 * 1000;
  }

  // Amber dot plus a short reason when the shown data is old or the latest run failed
  function syncWarnSuffix(lastSyncedAt, run) {
    if (run && run.status === "failed") return ` · ${t("syncLatestFailed")}`;
    if (run && run.status === "partial") return ` · ${t("syncLatestPartial")}`;
    if (run && run.status === "interrupted") return ` · ${t("syncLatestInterrupted")}`;
    if (isSyncStale(lastSyncedAt)) return ` · ${t("syncOutOfDate")}`;
    return "";
  }

  function formatNextSyncSuffix(autoSync) {
    if (!autoSync) return "";
    if (!autoSync.enabled) return ` · ${t("syncAutoOff")}`;
    if (autoSync.next_sync_at) return ` · ${t("syncNextAt", formatLocalSyncTime(autoSync.next_sync_at))}`;
    if (autoSync.due_soon) return ` · ${t("syncNextDueSoon")}`;
    return "";
  }

  function renderLiveSyncStatus(st) {
    state.citStatus = st;
    const dot = $("#live-sync-dot");
    const statusText = $("#live-sync-status-text");
    const btn = $("#btn-refresh-live");
    const btnLbl = $("#btn-refresh-live-label");
    const strip = $("#sync-progress-strip");
    const run = st.latest_run;
    const cache = st.cache || {};

    if (st.is_running) {
      const total = run?.total_dois || cache.catalog_dois || 0;
      const done = run?.processed_dois || 0;
      const matched = run?.matched_dois || 0;
      const pct = total > 0 ? Math.min(100, Math.round((done / total) * 100)) : 0;

      dot.className = "live-dot syncing";
      statusText.textContent = t("syncStatusRunning", fmtNum(done), fmtNum(total));
      btn.disabled = true;
      btn.classList.add("is-syncing");
      btnLbl.textContent = t("btnRefreshingLive");

      strip.hidden = false;
      $("#sync-progress-label").textContent = t("syncProgressText", fmtNum(done), fmtNum(total), fmtNum(matched));
      $("#sync-progress-pct").textContent = `${pct}%`;
      $("#sync-progress-fill").style.width = `${pct}%`;
      return;
    }

    btn.disabled = false;
    btn.classList.remove("is-syncing");
    btnLbl.textContent = t("btnRefreshLive");
    strip.hidden = true;
    statusText.title = run?.error_message || "";

    if (run && run.status === "failed" && !cache.matched_dois) {
      dot.className = "live-dot idle";
      statusText.textContent = t("syncStatusFailed");
    } else if (cache.last_synced_at && cache.matched_dois > 0) {
      const warn = syncWarnSuffix(cache.last_synced_at, run);
      dot.className = warn ? "live-dot stale" : "live-dot";
      statusText.textContent =
        t("syncStatusSynced", formatLocalSyncTime(cache.last_synced_at), cache.coverage_pct) +
        warn +
        formatNextSyncSuffix(st.auto_sync);
    } else {
      dot.className = "live-dot idle";
      statusText.textContent = t("syncStatusNever") + formatNextSyncSuffix(st.auto_sync);
    }
  }

  async function loadCitationStatus() {
    try {
      const st = await apiGet("/api/citations/status");
      renderLiveSyncStatus(st);
      if (st.is_running && !state.citSyncPollTimer) {
        startCitationSyncPolling();
      }
    } catch (err) {
      console.error("Failed to fetch citation status:", err);
    }
  }

  function startCitationSyncPolling() {
    if (state.citSyncPollTimer) clearInterval(state.citSyncPollTimer);
    state.citSyncPollTimer = setInterval(async () => {
      try {
        const st = await apiGet("/api/citations/status");
        renderLiveSyncStatus(st);
        if (!st.is_running) {
          clearInterval(state.citSyncPollTimer);
          state.citSyncPollTimer = null;
          await loadFilterOptions();
          invalidateAllAndRender();
        }
      } catch (err) {
        console.error("Sync polling error:", err);
      }
    }, 1200);
  }

  async function triggerFullLiveRefresh() {
    const btn = $("#btn-refresh-live");
    btn.disabled = true;
    btn.classList.add("is-syncing");
    $("#btn-refresh-live-label").textContent = t("btnRefreshingLive");
    $("#live-sync-dot").className = "live-dot syncing";
    $("#sync-progress-strip").hidden = false;

    try {
      const resp = await fetch("/api/citations/sync", { method: "POST" });
      if (!resp.ok) throw new Error(`Sync failed (${resp.status})`);
      await loadCitationStatus();
      startCitationSyncPolling();
    } catch (err) {
      console.error(err);
      btn.disabled = false;
      btn.classList.remove("is-syncing");
      $("#btn-refresh-live-label").textContent = t("btnRefreshLive");
      $("#sync-progress-strip").hidden = true;
      $("#live-sync-dot").className = "live-dot idle";
      $("#live-sync-status-text").textContent = t("syncStatusFailed");
    }
  }

  // ==================== PILLAR 2: CITATIONS & IMPACT ====================
  async function loadCitOverviewPanel() {
    const [data, estIf] = await Promise.all([
      apiGet("/api/citations/overview", buildFilterParams()),
      apiGet("/api/citations/impact-factor", buildFilterParams()).catch((err) => {
        console.error(err);
        return null;
      }),
    ]);
    state.citOverviewData = data;
    state.citEstIfData = estIf;
    // Attach each journal's latest full-year estimate so the scorecard can show and sort by it
    const estById = new Map((estIf?.journals || []).map((j) => [j.journal_id, j]));
    (data.journals_scorecard || []).forEach((row) => {
      const est = estById.get(row.journal_id);
      row.est_if_latest = est?.latest?.est_if ?? null;
      row.est_if_change_pct = est?.change_pct ?? null;
      row.est_if_early = est?.latest ? !est.latest.window_complete : false;
    });
    if (data.status) renderLiveSyncStatus(data.status);

    $("#cit-empty-banner").hidden = data.has_citations;

    const k = data.kpis;
    const fullYr = data.ref_years.full_year;
    const ytdYr = data.ref_years.ytd_year;

    $("#th-cit-ytd").textContent = t("thYtdCitesCol", ytdYr);
    $("#th-cit-estif").textContent = t("thEstIf", estIf?.ref_years?.full_year ?? fullYr);
    const ytdToggleBtn = $("#cit-journal-mode-toggle [data-mode='ytd']");
    if (ytdToggleBtn) ytdToggleBtn.textContent = t("segCitYtdDyn", ytdYr);

    const hasMature = k.uncited_mature_pct !== null && k.uncited_mature_pct !== undefined;
    const citedMaturePct = hasMature ? Number((100 - k.uncited_mature_pct).toFixed(1)) : null;
    const uncitedChipTxt = hasMature ? t("kpiUncitedChip", Number(k.uncited_mature_pct).toFixed(1)) : t("badgeNewJournal", ytdYr);
    const avgCitesSubTxt = hasMature ? t("kpiAvgCitesSub", k.median_citations, citedMaturePct) : t("kpiAvgCitesSubNew", k.median_citations, ytdYr);

    const annual = data.citations_by_year || [];
    let runningTotal = 0;
    const sparkCumulative = annual.map((d) => {
      runningTotal += d.citations;
      return runningTotal;
    });
    const sparkAnnual = annual.map((d) => d.citations);

    const kpiContainer = $("#cit-overview-kpis");
    kpiContainer.innerHTML = `
      <div class="kpi-card kpi-card-featured" data-tip="${esc(t("tipCitTotal"))}">
        <div class="kpi-label"><span>${esc(t("kpiTotalCites"))}<i class="info-dot">i</i></span><span class="kpi-chip">${esc(t("kpiIndexedTag", k.coverage_pct))}</span></div>
        <div class="kpi-value" data-count-to="${k.total_citations}" data-count-decimals="0">${fmtNum(k.total_citations)}</div>
        <div class="kpi-sub">${esc(t("kpiTotalCitesSub", fmtNum(k.matched_papers), fmtNum(k.filtered_papers)))}</div>
        ${buildSparklineSvg(sparkCumulative, { stroke: "#93C5FD", fill: "rgba(147, 197, 253, 0.22)" })}
      </div>
      <div class="kpi-card" data-tip="${esc(t("tipCitYtd"))}">
        <div class="kpi-label"><span>${esc(t("kpiYtdCitesLabel", ytdYr))}<i class="info-dot">i</i></span></div>
        <div class="kpi-value" data-count-to="${k.cites_ytd}" data-count-decimals="0">${fmtNum(k.cites_ytd)}</div>
        <div class="kpi-sub">${esc(t("kpiYtdCitesSub", fullYr, fmtNum(k.cites_prev_year)))}</div>
        ${buildSparklineSvg(sparkAnnual, { stroke: "#1E4FD8", fill: "rgba(30, 79, 216, 0.12)" })}
      </div>
      <div class="kpi-card" data-tip="${esc(t("tipCitAvg"))}">
        <div class="kpi-label"><span>${esc(t("kpiAvgCites"))}<i class="info-dot">i</i></span><span class="kpi-chip chip-sky">${esc(uncitedChipTxt)}</span></div>
        <div class="kpi-value" data-count-to="${k.avg_citations_per_paper}" data-count-decimals="1">${k.avg_citations_per_paper.toFixed(1)}</div>
        <div class="kpi-sub">${esc(avgCitesSubTxt)}</div>
      </div>
      <div class="kpi-card" data-tip="${esc(t("tipCitHighly"))}">
        <div class="kpi-label"><span>${esc(t("kpiHighlyCited"))}<i class="info-dot">i</i></span><span class="kpi-chip chip-navy">${esc(t("kpiHighlyCited100Tag", fmtNum(k.highly_cited_100)))}</span></div>
        <div class="kpi-value" data-count-to="${k.highly_cited_50}" data-count-decimals="0">${fmtNum(k.highly_cited_50)}</div>
        <div class="kpi-sub">${esc(t("kpiHighlyCitedSub"))}</div>
      </div>
      <div class="kpi-card" data-tip="${esc(t("tipCitIntl"))}">
        <div class="kpi-label"><span>${esc(t("kpiIntlReach"))}<i class="info-dot">i</i></span><span class="kpi-chip chip-blue">${esc(t("kpiNonCnTag"))}</span></div>
        <div class="kpi-value" data-count-to="${k.international_reach_pct}" data-count-decimals="1" data-count-suffix="%">${fmtPct(k.international_reach_pct)}</div>
        <div class="kpi-sub">${esc(t("kpiIntlReachSub", fmtNum(k.international_papers_count), fmtNum(k.affiliated_papers_count)))}</div>
      </div>
    `;
    animateCounters(kpiContainer);

    // Chart 1: Exact Annual OpenAlex Citations (Flagship vs. Sister Journals)
    getChart("chart-cit-annual").setOption({
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        formatter: (items) => {
          const row = annual[items[0].dataIndex];
          if (!row) return "";
          return `<strong>${row.year}${row.is_ytd ? t("ytdSuffix") : ""}</strong><br/>
            ${esc(t("seriesAnnualCites"))}: <b>${fmtNum(row.citations)}</b><br/>
            ${esc(t("seriesFlagship"))}: <b>${fmtNum(row.flagship)}</b><br/>
            ${esc(t("seriesSisters"))}: <b>${fmtNum(row.sister)}</b>`;
        },
      },
      legend: { bottom: 0, itemWidth: 14, itemHeight: 10, itemGap: 14, textStyle: { fontSize: 11.5, color: "#475874" } },
      toolbox: toolboxSave("innovation_annual_citations"),
      grid: { top: 44, left: 62, right: 24, bottom: 78 },
      xAxis: {
        type: "category",
        data: annual.map((d) => (d.is_ytd ? `${d.year}${t("ytdSuffix")}` : String(d.year))),
        ...xAxisTitle(t("axisYear"), 26),
        axisLine: { lineStyle: { color: "#D6E2F5" } },
        axisLabel: { interval: 0, fontSize: 11.5, color: "#475874" },
      },
      yAxis: {
        type: "value",
        name: t("axisCitations"),
        nameGap: 14,
        nameTextStyle: { align: "left", padding: [0, 0, 0, -28], color: "#6C7D99" },
        splitLine: { lineStyle: { color: "#EEF3FA" } },
        axisLabel: { color: "#6C7D99" },
      },
      series: [
        {
          name: t("seriesFlagship"),
          type: "bar",
          stack: "cites",
          barMaxWidth: 40,
          itemStyle: { color: PALETTE.navy },
          data: annual.map((d) => d.flagship),
        },
        {
          name: t("seriesSisters"),
          type: "bar",
          stack: "cites",
          barMaxWidth: 40,
          label: {
            show: true,
            position: "top",
            fontSize: 11,
            fontWeight: 700,
            color: PALETTE.navy,
            formatter: (p) => {
              const tot = annual[p.dataIndex]?.citations || 0;
              return tot > 0 ? fmtNum(tot) : "";
            },
          },
          data: annual.map((d) => ({
            value: d.sister,
            itemStyle: {
              color: d.is_ytd ? PALETTE.sky : PALETTE.electric,
              borderRadius: [6, 6, 0, 0],
            },
          })),
        },
      ],
    }, true);

    // Chart 2: Exact Citations by Journal (2026 YTD vs. All-Time)
    renderCitByJournalChart(data);

    renderCitScorecardTable(data);
    renderCitEstIfChart(estIf);
  }

  // Estimated two-year impact factor trend per journal (OpenAlex; not Clarivate's JIF)
  function renderCitEstIfChart(estIf) {
    const card = $("#cit-estif-card");
    const journals = (estIf?.journals || []).filter((j) => j.years.length);
    card.hidden = !journals.length;
    if (!journals.length) return;

    const citableOnly = state.citEstIfMode === "citable";
    const field = citableOnly ? "est_if_citable_only" : "est_if";
    const ytdYr = estIf.ref_years.ytd_year;
    const minYear = Math.min(...journals.map((j) => j.years[0].year));
    const years = [];
    for (let y = minYear; y <= ytdYr; y++) years.push(y);

    const series = journals.map((j, idx) => {
      const byYear = new Map(j.years.map((y) => [y.year, y]));
      const color = j.is_flagship ? PALETTE.navy : PALETTE.series[(idx + 1) % PALETTE.series.length];
      return {
        name: j.is_flagship ? t("flagshipStar") : j.short_name,
        type: "line",
        connectNulls: false,
        symbolSize: j.is_flagship ? 8 : 6,
        lineStyle: { width: j.is_flagship ? 3 : 2, color },
        itemStyle: { color },
        data: years.map((yr) => {
          const row = byYear.get(yr);
          if (!row) return null;
          // Hollow point: only one publication year behind the estimate (Clarivate would not publish one yet)
          return { value: row[field], symbol: row.window_complete ? "circle" : "emptyCircle", row };
        }),
      };
    });

    getChart("chart-cit-estif").setOption({
      tooltip: {
        trigger: "item",
        formatter: (p) => {
          const row = p.data?.row;
          if (!row) return "";
          const tags = [row.is_partial_year ? t("estIfYtdTag") : "", row.window_complete ? "" : t("estIfEarlyTag")]
            .filter(Boolean)
            .join(" · ");
          return `<strong>${esc(p.seriesName)} · ${row.year}</strong>${tags ? ` <span style="color:#6c7d99">(${esc(tags)})</span>` : ""}<br/>
            ${esc(t("estIfAll"))}: <b>${row.est_if ?? "—"}</b><br/>
            ${esc(t("estIfCitableOnly"))}: <b>${row.est_if_citable_only ?? "—"}</b><br/>
            ${esc(t("estIfCitations", row.year))}: <b>${fmtNum(row.citations)}</b><br/>
            ${esc(t("estIfCitableItems", row.year - 2, row.year - 1))}: <b>${fmtNum(row.citable_items)}</b> / ${fmtNum(row.total_items)}<br/>
            ${esc(t("estIfNonCitableShare"))}: <b>${fmtPct(row.non_citable_share_pct)}</b><br/>
            ${esc(t("estIfCoverage"))}: <b>${fmtPct(row.coverage_pct)}</b>`;
        },
      },
      legend: { bottom: 0, type: "scroll", itemWidth: 14, itemHeight: 10, textStyle: { fontSize: 11.5, color: "#475874" } },
      toolbox: toolboxSave(`estimated_impact_factor_${state.citEstIfMode}`),
      grid: { top: 40, left: 56, right: 28, bottom: 70 },
      xAxis: {
        type: "category",
        data: years.map((y) => (y === ytdYr ? `${y}${t("ytdSuffix")}` : String(y))),
        ...xAxisTitle(t("axisYear"), 26),
        axisLine: { lineStyle: { color: "#D6E2F5" } },
        axisLabel: { interval: 0, fontSize: 11.5, color: "#475874" },
      },
      yAxis: {
        type: "value",
        name: citableOnly ? t("estIfCitableOnly") : t("estIfAll"),
        nameGap: 14,
        nameTextStyle: { align: "left", padding: [0, 0, 0, -28], color: "#6C7D99" },
        splitLine: { lineStyle: { color: "#EEF3FA" } },
        axisLabel: { color: "#6C7D99" },
      },
      series,
    }, true);

    $("#cit-estif-note").textContent = t("estIfNote", ytdYr);
  }

  function renderCitByJournalChart(data) {
    const isYtd = state.citJournalMode === "ytd";
    const field = isYtd ? "cites_ytd" : "total_citations";
    const ytdYr = data.ref_years?.ytd_year || new Date().getFullYear();
    const rows = [...(data.journals_scorecard || [])].sort((a, b) => (a[field] || 0) - (b[field] || 0));

    getChart("chart-cit-by-journal").setOption({
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        formatter: (items) => {
          const j = rows[items[0].dataIndex];
          if (!j) return "";
          return `<strong>${esc(j.name)} (${esc(j.short_code)})</strong><br/>
            ${esc(t("thYtdCitesCol", ytdYr))}: <b>${fmtNum(j.cites_ytd)}</b><br/>
            ${esc(t("thAllTimeCites"))}: <b>${fmtNum(j.total_citations)}</b><br/>
            ${esc(t("thAvgCites"))}: <b>${j.avg_citations.toFixed(1)}</b> · ${esc(t("thMedianCites"))}: <b>${j.median_citations.toFixed(1)}</b>`;
        },
      },
      toolbox: toolboxSave(`citations_by_journal_${state.citJournalMode}`),
      grid: { top: 18, left: 142, right: 64, bottom: 52 },
      xAxis: {
        type: "value",
        ...xAxisTitle(isYtd ? t("thYtdCitesCol", ytdYr) : t("thAllTimeCites"), 28),
        splitLine: { lineStyle: { color: "#EEF3FA" } },
        axisLabel: { color: "#6C7D99" },
      },
      yAxis: {
        type: "category",
        data: rows.map((j) => (j.is_flagship ? t("flagshipStar") : j.short_name)),
        axisLabel: { fontSize: 11.5, color: "#1A2332" },
        axisLine: { lineStyle: { color: "#D6E2F5" } },
      },
      series: [
        {
          type: "bar",
          barMaxWidth: 20,
          label: {
            show: true,
            position: "right",
            fontSize: 11,
            fontWeight: 700,
            color: PALETTE.navy,
            formatter: (p) => fmtNum(p.value),
          },
          data: rows.map((j) => ({
            value: j[field] || 0,
            itemStyle: {
              color: j.is_flagship ? PALETTE.navy : PALETTE.electric,
              borderRadius: [0, 6, 6, 0],
            },
          })),
        },
      ],
    }, true);
  }

  function estIfCellHtml(j) {
    if (j.est_if_latest === null || j.est_if_latest === undefined) {
      return `<span style="color:#94a3b8" title="${esc(t("estIfTooNew"))}">—</span>`;
    }
    const chg = j.est_if_change_pct;
    const chgHtml =
      chg === null || chg === undefined
        ? ""
        : ` <span class="estif-delta ${chg >= 0 ? "up" : "down"}">${chg >= 0 ? "▲" : "▼"} ${Math.abs(chg).toFixed(1)}%</span>`;
    const early = j.est_if_early ? ` <span class="tag" title="${esc(t("estIfEarlyTip"))}">${esc(t("estIfEarlyTag"))}</span>` : "";
    return `<strong>${Number(j.est_if_latest).toFixed(1)}</strong>${chgHtml}${early}`;
  }

  function renderCitScorecardTable(data) {
    const { key, dir } = state.citScorecardSort;
    setSortHeaders("#table-cit-scorecard", key, dir);
    const rows = [...(data.journals_scorecard || [])].sort((a, b) => {
      const av = a[key];
      const bv = b[key];
      if (av === null || av === undefined) return 1;
      if (bv === null || bv === undefined) return -1;
      if (typeof av === "string") return dir === "asc" ? av.localeCompare(bv) : bv.localeCompare(av);
      return dir === "asc" ? av - bv : bv - av;
    });

    const tbody = $("#table-cit-scorecard tbody");
    tbody.innerHTML = rows
      .map((j) => {
        const uncitedHtml =
          j.uncited_mature_pct !== null
            ? fmtPct(j.uncited_mature_pct)
            : `<span class="tag">${esc(t("badgeNewJournal", j.launch_year || new Date().getFullYear()))}</span>`;
        const intlHtml =
          j.international_reach_pct !== null
            ? `<div class="mini-bar-cell"><span>${fmtPct(j.international_reach_pct)}</span><span class="mini-bar-track"><span class="mini-bar-fill" style="width:${j.international_reach_pct}%;background:#0D9488"></span></span></div>`
            : `<span style="color:#94a3b8">—</span>`;

        return `
          <tr class="clickable" tabindex="0" data-cit-journal-code="${esc(j.short_code)}">
            <td>
              <span class="journal-badge ${j.is_flagship ? "flagship" : ""}">${esc(j.short_code)}</span>
              <strong>${esc(j.is_flagship ? j.name : j.short_name)}</strong>
            </td>
            <td class="num">${fmtNum(j.matched_papers)} <span style="color:#6c7d99;font-size:11.5px;">/ ${fmtNum(j.publications)}</span></td>
            <td class="num"><strong>${fmtNum(j.total_citations)}</strong></td>
            <td class="num"><span class="cite-count-pill ${j.cites_ytd >= 1000 ? "high" : ""}">${fmtNum(j.cites_ytd)}</span></td>
            <td class="num">${estIfCellHtml(j)}</td>
            <td class="num">${j.avg_citations.toFixed(1)}</td>
            <td class="num">${j.median_citations.toFixed(1)}</td>
            <td class="num">${fmtNum(j.highly_cited_50)}</td>
            <td class="num">${uncitedHtml}</td>
            <td class="num">${intlHtml}</td>
          </tr>
        `;
      })
      .join("");

    tbody.querySelectorAll("tr[data-cit-journal-code]").forEach((tr) => {
      tr.addEventListener("click", async () => {
        const code = tr.dataset.citJournalCode;
        if (!state.journalData) {
          state.journalData = await apiGet("/api/dashboard/journals", buildFilterParams());
        }
        const journal = state.journalData.journals.find((j) => j.short_code === code);
        if (journal) openJournalDrawer(journal);
      });
    });
  }

  // ==================== VIEW 6: CITATIONS -> IMPACT DRIVERS ====================
  async function loadCitDriversPanel() {
    const data = await apiGet("/api/citations/drivers", buildFilterParams());
    state.citDriversData = data;
    renderCitDriverCategoryChart(data);
    renderCitDriverCollectionChart(data);
  }

  function renderCitDriverCategoryChart(data) {
    const useMed = state.citDriverCatStat === "median";
    const field = useMed ? "median_citations" : "avg_citations";
    const rows = [...(data.by_category || [])].sort((a, b) => a[field] - b[field]);
    getChart("chart-cit-driver-cat").setOption({
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        formatter: (items) => {
          const r = rows[items[0].dataIndex];
          return `<strong>${esc(r.category)}</strong> (${fmtNum(r.matched_papers)} ${esc(t("papersUnit"))})<br/>
            ${esc(t("segAverage"))}: <b>${r.avg_citations}</b> · ${esc(t("segMedian"))}: <b>${r.median_citations}</b><br/>
            ${esc(t("thTotalCites"))}: <b>${fmtNum(r.total_citations)}</b>`;
        },
      },
      toolbox: toolboxSave("citations_by_category"),
      grid: { top: 18, left: 140, right: 56, bottom: 52 },
      xAxis: { type: "value", ...xAxisTitle(useMed ? t("axisMedianCites") : t("axisAvgCites"), 28), splitLine: { lineStyle: { color: "#EEF3FA" } }, axisLabel: { color: "#6C7D99" } },
      yAxis: {
        type: "category",
        data: rows.map((r) => r.category),
        axisLabel: { fontSize: 11.5, color: "#1A2332" },
        axisLine: { lineStyle: { color: "#D6E2F5" } },
      },
      series: [
        {
          type: "bar",
          barMaxWidth: 20,
          label: { show: true, position: "right", fontSize: 11, fontWeight: 700, color: PALETTE.navy },
          data: rows.map((r) => ({
            value: r[field],
            itemStyle: {
              color: PALETTE.macro[r.macro_category] || PALETTE.primary,
              borderRadius: [0, 6, 6, 0],
            },
          })),
        },
      ],
    }, true);
  }

  function renderCitDriverCollectionChart(data) {
    const useMed = state.citDriverVcStat === "median";
    const field = useMed ? "median_citations" : "avg_citations";
    const rows = [...(data.by_collection || [])].sort((a, b) => a[field] - b[field]);
    getChart("chart-cit-driver-vc").setOption({
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        formatter: (items) => {
          const r = rows[items[0].dataIndex];
          return `<strong>${esc(window.I18N.vcLabel(r))}</strong> (${fmtNum(r.matched_papers)} ${esc(t("papersUnit"))})<br/>
            ${esc(t("segAverage"))}: <b>${r.avg_citations}</b> · ${esc(t("segMedian"))}: <b>${r.median_citations}</b><br/>
            ${esc(t("thTotalCites"))}: <b>${fmtNum(r.total_citations)}</b>`;
        },
      },
      toolbox: toolboxSave("citations_by_collection"),
      grid: { top: 18, left: 175, right: 56, bottom: 52 },
      xAxis: { type: "value", ...xAxisTitle(useMed ? t("axisMedianCites") : t("axisAvgCites"), 28), splitLine: { lineStyle: { color: "#EEF3FA" } }, axisLabel: { color: "#6C7D99" } },
      yAxis: {
        type: "category",
        data: rows.map((r) => window.I18N.vcLabel(r)),
        axisLabel: { fontSize: 11.5, color: "#1A2332" },
        axisLine: { lineStyle: { color: "#D6E2F5" } },
      },
      series: [
        {
          type: "bar",
          barMaxWidth: 20,
          itemStyle: { color: PALETTE.electric, borderRadius: [0, 6, 6, 0] },
          label: { show: true, position: "right", fontSize: 11, fontWeight: 700, color: PALETTE.navy },
          data: rows.map((r) => r[field]),
        },
      ],
    }, true);
  }

  // ==================== VIEW 7: CITATIONS -> TOP CITED PAPERS & SPIKES ====================
  function _milestoneBadgeHtml(milestone) {
    if (!milestone) return "";
    const keyMap = {
      crossed_100: "milestone100",
      crossed_50: "milestone50",
      first_cited: "milestoneFirst",
    };
    const key = keyMap[milestone];
    if (!key) return "";
    return `<span class="milestone-badge ${esc(milestone)}">${esc(t(key))}</span>`;
  }

  async function loadCitTopPapers() {
    const mode = state.citPaperState.mode || "spikes";
    const isSpikes = mode === "spikes";
    syncGlobalFilterBarMode();

    const p = buildFilterParams();
    if (isSpikes) {
      p.set("window", state.citPaperState.window || "14d");
    }
    if (state.citPaperState.q) p.set("q", state.citPaperState.q);
    if (state.citPaperState.category) p.set("category", state.citPaperState.category);
    if (state.citPaperState.internationalOnly) p.set("international_only", "true");
    p.set("page", String(state.citPaperState.page));
    p.set("page_size", String(state.citPaperState.pageSize));

    const data = await apiGet(isSpikes ? "/api/citations/spikes" : "/api/citations/top-papers", p);
    const ytdYr = data.years?.ytd_year || new Date().getFullYear();
    const isCitingLive = isSpikes && data.mode === "citing_works";
    const isUninitialized = isSpikes && data.mode === "uninitialized";
    const period = data.period || {};
    const days = period.days || (state.citPaperState.window === "7d" ? 7 : 14);

    $("#cit-spike-window-toggle").hidden = !isSpikes;
    const bannerEl = $("#cit-spikes-banner");
    if (isCitingLive) {
      const sum = data.summary || {};
      bannerEl.hidden = false;
      bannerEl.textContent = t(
        "spikesBannerCiting",
        period.start,
        period.end,
        days,
        fmtNum(sum.spiking_papers || 0),
        fmtNum(sum.total_new_citations || 0)
      );
      $("#th-top-ytd-cites").textContent = t("thCitesWindow", days);
      const span = `${period.start} → ${period.end}`;
      $("#cit-paper-count-label").textContent = t(
        "citSpikesShowing",
        data.items.length,
        fmtNum(data.total),
        fmtNum(sum.total_new_citations || 0),
        span
      );
    } else if (isUninitialized) {
      bannerEl.hidden = false;
      bannerEl.textContent = t("spikesBannerUninitialized");
      $("#th-top-ytd-cites").textContent = t("thCitesWindow", days);
      $("#cit-paper-count-label").textContent = t("citSpikesShowing", 0, 0, 0, `${days}d`);
    } else {
      bannerEl.hidden = true;
      $("#th-top-ytd-cites").textContent = t("thYtdCites", ytdYr);
      $("#cit-paper-count-label").textContent = t("citShowing", data.items.length, fmtNum(data.total));
    }

    $("#cit-paper-page-info").textContent = t("pageInfo", data.page, data.pages);
    $("#cit-paper-prev").disabled = data.page <= 1;
    $("#cit-paper-next").disabled = data.page >= data.pages;

    const tbody = $("#table-top-cited tbody");
    if (!data.items.length) {
      const emptyKey = isUninitialized ? "emptySpikesSync" : isSpikes ? "emptySpikes" : "emptyTopCited";
      tbody.innerHTML = `<tr><td colspan="8" style="text-align:center;color:#6c7d99;padding:28px;">${esc(t(emptyKey))}</td></tr>`;
      return;
    }

    const isZh = window.I18N.lang === "zh";
    if (isZh) {
      const missingTitles = data.items.filter((r) => !r.chinese_title && r.title).map((r) => r.title);
      if (missingTitles.length) await window.I18N.translateTexts(missingTitles);
    }
    tbody.innerHTML = data.items
      .map((r) => {
        const regionTags = (r.countries || [])
          .slice(0, 4)
          .map((c) => `<span class="tag ${c.code !== "CN" ? "tag-promoted" : ""}">${esc(isZh ? c.name_zh : c.code)}</span>`)
          .join("");
        const extraCountries = (r.countries || []).length > 4 ? `<span class="tag">+${r.countries.length - 4}</span>` : "";
        const instLine = (r.institutions || []).slice(0, 2).join(" · ");
        const zhSub = r.chinese_title || (isZh && window.I18N.dyn(r.title) !== r.title ? window.I18N.dyn(r.title) : "");

        const metricCellHtml = isCitingLive
          ? `<span class="spike-delta-pill">+${fmtNum(r.cites_in_window || 0)}</span>`
          : `<span class="cite-count-pill soft">${fmtNum(r.cites_ytd_year)}</span>`;

        return `
          <tr>
            <td class="num" style="color:#6c7d99;font-weight:700;">${r.rank}</td>
            <td style="white-space:nowrap">
              <span class="journal-badge ${r.journal_code === "XINN" ? "flagship" : ""}">${esc(r.journal_code)}</span>
            </td>
            <td style="white-space:nowrap">
              <div>${r.issue_year || "—"}</div>
              <div class="pub-zh">V${r.volume}·I${r.issue}</div>
            </td>
            <td>
              <div class="pub-title">
                ${r.doi_url ? `<a href="${esc(r.doi_url)}" target="_blank" rel="noopener">${esc(r.title)}</a>` : esc(r.title)}
              </div>
              ${zhSub ? `<div class="pub-zh">${esc(zhSub)}</div>` : ""}
              ${instLine ? `<div class="pub-inst">${esc(instLine)}</div>` : ""}
            </td>
            <td style="white-space:nowrap"><span class="tag">${esc(r.category)}</span></td>
            <td><div class="tag-list">${regionTags}${extraCountries || (!regionTags ? `<span style="color:#94a3b8">—</span>` : "")}</div></td>
            <td class="num">${metricCellHtml}</td>
            <td class="num"><span class="cite-count-pill ${r.cited_by_count >= 100 ? "high" : ""}">${fmtNum(r.cited_by_count)}</span></td>
          </tr>
        `;
      })
      .join("");
  }

  // ==================== VIEW 8: CITATIONS -> GLOBAL REACH ====================
  async function loadCitGeographyPanel() {
    const data = await apiGet("/api/citations/geography", buildFilterParams());
    state.citGeoData = data;
    state.citGeoAuthorPage = 1;
    const s = data.summary;

    const kpiBox = $("#cit-geo-kpis");
    kpiBox.innerHTML = `
      <div class="kpi-card kpi-card-featured" data-tip="${esc(t("tipCitIntl"))}">
        <div class="kpi-label"><span>${esc(t("kpiGeoIntl"))}<i class="info-dot">i</i></span><span class="kpi-chip">${esc(t("kpiNonCnTag"))}</span></div>
        <div class="kpi-value" data-count-to="${s.international_pct}" data-count-decimals="1" data-count-suffix="%">${fmtPct(s.international_pct)}</div>
        <div class="kpi-sub">${esc(t("kpiGeoIntlSub", fmtNum(s.international_papers), fmtNum(s.affiliated_papers)))}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label"><span>${esc(t("kpiGeoMulti"))}</span><span class="kpi-chip chip-blue">${fmtNum(s.multi_country_papers)}</span></div>
        <div class="kpi-value" data-count-to="${s.multi_country_pct}" data-count-decimals="1" data-count-suffix="%">${fmtPct(s.multi_country_pct)}</div>
        <div class="kpi-sub">${esc(t("kpiGeoMultiSub"))}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label"><span>${esc(t("kpiGeoCountries"))}</span><span class="kpi-chip chip-sky">ISO</span></div>
        <div class="kpi-value" data-count-to="${s.unique_countries}" data-count-decimals="0">${fmtNum(s.unique_countries)}</div>
        <div class="kpi-sub">${esc(t("kpiGeoCountriesSub"))}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label"><span>${esc(t("kpiGeoInsts"))}</span><span class="kpi-chip chip-navy">OpenAlex</span></div>
        <div class="kpi-value" data-count-to="${s.unique_institutions}" data-count-decimals="0">${fmtNum(s.unique_institutions)}</div>
        <div class="kpi-sub">${esc(t("kpiGeoInstsSub"))}</div>
      </div>
    `;
    animateCounters(kpiBox);

    // Chart 1: International Co-Authorship % by Journal
    const jRows = [...(data.by_journal || [])].sort((a, b) => a.international_pct - b.international_pct);
    getChart("chart-cit-geo-journal").setOption({
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        formatter: (items) => {
          const j = jRows[items[0].dataIndex];
          return `<strong>${esc(j.journal_name)}</strong><br/>
            ${esc(t("kpiGeoIntl"))}: <b>${fmtPct(j.international_pct)}</b> (${j.international_papers}/${j.affiliated_papers})<br/>
            ${esc(t("kpiGeoMulti"))}: <b>${fmtPct(j.multi_country_pct)}</b>`;
        },
      },
      toolbox: toolboxSave("international_coauthorship_by_journal"),
      grid: { top: 18, left: 142, right: 56, bottom: 52 },
      xAxis: { type: "value", max: 100, ...xAxisTitle(t("axisIntlCoauthPct"), 28), splitLine: { lineStyle: { color: "#EEF3FA" } }, axisLabel: { formatter: "{value}%", color: "#6C7D99" } },
      yAxis: {
        type: "category",
        data: jRows.map((j) => (j.is_flagship ? t("flagshipStar") : j.short_name)),
        axisLabel: { fontSize: 11.5, color: "#1A2332" },
        axisLine: { lineStyle: { color: "#D6E2F5" } },
      },
      series: [
        {
          type: "bar",
          barMaxWidth: 20,
          label: { show: true, position: "right", fontSize: 11, fontWeight: 700, color: PALETTE.navy, formatter: "{c}%" },
          data: jRows.map((j) => ({
            value: j.international_pct,
            itemStyle: {
              color: j.is_flagship ? PALETTE.navy : PALETTE.teal,
              borderRadius: [0, 6, 6, 0],
            },
          })),
        },
      ],
    }, true);

    renderCitGeoCountriesChart(data);
    renderCitGeoInstitutionsChart(data);
    renderCitGeoAuthorsTable(data);
  }

  function renderCitGeoInstitutionsChart(data) {
    const sortKey = state.citGeoInstSort || "avg_citations";
    const minPapers = state.citGeoInstMinPapers || 1;
    const pool = data.institutions || data.top_institutions || [];
    let filtered = pool.filter((inst) => (inst.papers || 0) >= minPapers);
    if (!filtered.length && pool.length) filtered = [...pool];

    const insts = [...filtered]
      .sort((a, b) => ((b[sortKey] ?? 0) - (a[sortKey] ?? 0)) || ((b.total_citations ?? 0) - (a.total_citations ?? 0)))
      .slice(0, 15)
      .reverse();

    const axisLabelMap = {
      avg_citations: t("axisAvgCites"),
      median_citations: t("axisMedianCites"),
      total_citations: t("thTotalCites"),
      papers: t("axisMatchedPapers"),
    };
    const xName = axisLabelMap[sortKey] || t("axisAvgCites");

    getChart("chart-cit-geo-institutions").setOption({
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        formatter: (items) => {
          const inst = insts[items[0].dataIndex];
          if (!inst) return "";
          return `<strong>${esc(inst.name)}</strong><br/>
            ${esc(t("thPapers"))}: <b>${fmtNum(inst.papers)}</b><br/>
            ${esc(t("thAvgCites"))}: <b>${inst.avg_citations}</b> · ${esc(t("thMedianCites"))}: <b>${inst.median_citations}</b><br/>
            ${esc(t("thHigh50"))}: <b>${fmtNum(inst.highly_cited_50)}</b> (${fmtPct(inst.hit_50_pct)}) · ${esc(t("thTotalCites"))}: <b>${fmtNum(inst.total_citations)}</b>`;
        },
      },
      toolbox: toolboxSave(`top_contributing_institutions_${sortKey}`),
      grid: { top: 18, left: 276, right: 72, bottom: 52 },
      xAxis: { type: "value", ...xAxisTitle(xName, 28), splitLine: { lineStyle: { color: "#EEF3FA" } }, axisLabel: { color: "#6C7D99" } },
      yAxis: {
        type: "category",
        data: insts.map((i) => i.name),
        axisLabel: { fontSize: 11.5, color: "#1A2332", width: 244, overflow: "truncate" },
        axisLine: { lineStyle: { color: "#D6E2F5" } },
      },
      series: [
        {
          type: "bar",
          barMaxWidth: 20,
          itemStyle: { color: PALETTE.primary, borderRadius: [0, 6, 6, 0] },
          label: { show: true, position: "right", fontSize: 11, fontWeight: 700, color: PALETTE.navy, formatter: (p) => fmtNum(p.value) },
          data: insts.map((i) => i[sortKey] ?? 0),
        },
      ],
    }, true);
  }

  function renderCitGeoAuthorsTable(data) {
    const isSynced = Boolean(data.summary?.authors_synced);
    $("#geo-authors-sync-hint").hidden = isSynced;

    const { key: sortKey, dir: sortDir } = state.citGeoAuthorSort;
    setSortHeaders("#table-top-authors", sortKey, sortDir);

    const tbody = $("#table-top-authors tbody");
    const pool = data.top_authors || [];
    if (!pool.length) {
      $("#geo-authors-page-info").textContent = t("pageInfo", 1, 1);
      $("#geo-authors-prev").disabled = true;
      $("#geo-authors-next").disabled = true;
      tbody.innerHTML = `<tr><td colspan="9" style="text-align:center;color:var(--text-muted);padding:28px;">${esc(t("emptyTopAuthors"))}</td></tr>`;
      return;
    }

    const isLead = state.citGeoAuthorRole !== "all";
    const minPapers = state.citGeoAuthorMinPapers || 2;
    const isZh = window.I18N.lang === "zh";

    const mapped = pool
      .map((a) => ({
        raw: a,
        name: a.name || "",
        papers: isLead ? a.lead_papers : a.papers,
        total_citations: isLead ? a.lead_total_citations : a.total_citations,
        avg_citations: isLead ? a.lead_avg_citations : a.avg_citations,
        median_citations: isLead ? a.lead_median_citations : a.median_citations,
        highly_cited_50: isLead ? a.lead_highly_cited_50 : a.highly_cited_50,
        hit_50_pct: isLead ? a.lead_hit_50_pct : a.hit_50_pct,
        max_citations: isLead ? a.lead_max_citations : a.max_citations,
      }))
      .filter((row) => row.papers >= minPapers)
      .sort((a, b) => {
        if (sortKey === "name") {
          const cmp = sortDir === "asc" ? a.name.localeCompare(b.name) : b.name.localeCompare(a.name);
          if (cmp !== 0) return cmp;
        } else {
          const av = a[sortKey] ?? 0;
          const bv = b[sortKey] ?? 0;
          const cmp = sortDir === "asc" ? av - bv : bv - av;
          if (cmp !== 0) return cmp;
        }
        return ((b.total_citations ?? 0) - (a.total_citations ?? 0)) || ((b.papers ?? 0) - (a.papers ?? 0));
      });

    if (!mapped.length) {
      $("#geo-authors-page-info").textContent = t("pageInfo", 1, 1);
      $("#geo-authors-prev").disabled = true;
      $("#geo-authors-next").disabled = true;
      tbody.innerHTML = `<tr><td colspan="9" style="text-align:center;color:var(--text-muted);padding:28px;">${esc(t("emptyTopAuthors"))}</td></tr>`;
      return;
    }

    const pageSize = state.citGeoAuthorPageSize || 20;
    const total = mapped.length;
    const totalPages = Math.max(1, Math.ceil(total / pageSize));
    const curPage = Math.max(1, Math.min(state.citGeoAuthorPage || 1, totalPages));
    state.citGeoAuthorPage = curPage;
    $("#geo-authors-page-info").textContent = `${t("pageInfo", curPage, totalPages)} · ${fmtNum(total)}`;
    $("#geo-authors-prev").disabled = curPage <= 1;
    $("#geo-authors-next").disabled = curPage >= totalPages;

    const start = (curPage - 1) * pageSize;
    const pageRows = mapped.slice(start, start + pageSize);

    tbody.innerHTML = pageRows
      .map((row, idx) => {
        const a = row.raw;
        const oid = a.openalex_id && a.openalex_id.startsWith("http") ? a.openalex_id : null;
        const nameHtml = oid
          ? `<a href="${esc(oid)}" target="_blank" rel="noopener">${esc(a.name)}</a>`
          : esc(a.name);
        const jBadges = (a.journals || [])
          .slice(0, 3)
          .map((jc) => `<span class="journal-badge ${jc === "XINN" ? "flagship" : ""}" style="font-size:10px;padding:1px 5px;margin-right:3px;">${esc(jc)}</span>`)
          .join("");
        const extraJ = (a.journals || []).length > 3 ? `<span class="tag">+${a.journals.length - 3}</span>` : "";
        const reg = a.primary_country
          ? `<span class="tag ${a.primary_country.code !== "CN" ? "tag-promoted" : ""}">${esc(isZh ? a.primary_country.name_zh : a.primary_country.code)}</span>`
          : "";
        const papersSub = !isLead && a.lead_papers > 0 ? `<div class="pub-zh">${esc(t("leadPapersSub", a.lead_papers))}</div>` : "";
        return `
          <tr>
            <td class="num" style="color:var(--text-muted);font-weight:700;">${start + idx + 1}</td>
            <td>
              <div class="pub-title">${nameHtml}</div>
              <div style="margin-top:4px;">${jBadges}${extraJ}</div>
            </td>
            <td>
              <div>${esc(a.primary_institution || "—")}</div>
              ${reg ? `<div style="margin-top:3px;">${reg}</div>` : ""}
            </td>
            <td class="num"><strong>${fmtNum(row.papers)}</strong>${papersSub}</td>
            <td class="num">${fmtNum(row.total_citations)}</td>
            <td class="num"><span class="cite-count-pill ${row.avg_citations >= 50 ? "high" : ""}">${row.avg_citations.toFixed(1)}</span></td>
            <td class="num">${row.median_citations.toFixed(1)}</td>
            <td class="num">${fmtNum(row.highly_cited_50)} <span style="color:var(--text-muted);font-size:11px;">(${fmtPct(row.hit_50_pct)})</span></td>
            <td class="num">${fmtNum(row.max_citations)}</td>
          </tr>
        `;
      })
      .join("");
  }

  function renderCitGeoCountriesChart(data) {
    const isZh = window.I18N.lang === "zh";
    const list = state.citGeoCountryMode === "all" ? data.top_countries : data.top_non_cn_countries;
    const rows = [...(list || [])].reverse();
    getChart("chart-cit-geo-countries").setOption({
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        formatter: (items) => {
          const c = rows[items[0].dataIndex];
          const label = isZh ? c.name_zh : c.name_en;
          return `<strong>${esc(label)}</strong><br/>
            ${esc(t("thPapers"))}: <b>${fmtNum(c.papers)}</b> (${fmtPct(c.pct_of_affiliated)})<br/>
            ${esc(t("thAvgCites"))}: <b>${c.avg_citations}</b>`;
        },
      },
      toolbox: toolboxSave("top_contributing_regions"),
      grid: { top: 18, left: 145, right: 56, bottom: 52 },
      xAxis: { type: "value", ...xAxisTitle(t("axisMatchedPapers"), 28), splitLine: { lineStyle: { color: "#EEF3FA" } }, axisLabel: { color: "#6C7D99" } },
      yAxis: {
        type: "category",
        data: rows.map((c) => (isZh ? c.name_zh : c.name_en)),
        axisLabel: { fontSize: 11.5, color: "#1A2332" },
        axisLine: { lineStyle: { color: "#D6E2F5" } },
      },
      series: [
        {
          type: "bar",
          barMaxWidth: 20,
          label: { show: true, position: "right", fontSize: 11, fontWeight: 700, color: PALETTE.navy, formatter: (p) => fmtNum(p.value) },
          data: rows.map((c) => ({
            value: c.papers,
            itemStyle: {
              color: c.code === "CN" ? PALETTE.navy : PALETTE.electric,
              borderRadius: [0, 6, 6, 0],
            },
          })),
        },
      ],
    }, true);
  }

  // ==================== EXCEL DROPDOWN & EDITORIAL MANAGER MODAL ====================
  const STANDARD_CATEGORIES = [
    "Article",
    "Review",
    "Report",
    "Letter",
    "Commentary",
    "Perspective",
    "Editorial",
    "News & Buzz",
    "Out-of-the-Box",
    "Guideline",
    "Guideline Snapshot",
    "Roadmap",
    "Deep Review",
    "Evidence Review",
    "Express Review",
    "Methods Review",
    "Correspondence",
    "Inauguration",
    "Translational Patent",
    "Illustration",
    "Innovation Points",
    "Obituary",
  ];

  function bindExcelMenu() {
    const btn = $("#btn-excel-menu");
    const menu = $("#excel-dropdown-menu");
    const closeMenu = () => {
      menu.hidden = true;
      btn.setAttribute("aria-expanded", "false");
    };
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      const willOpen = menu.hidden;
      menu.hidden = !willOpen;
      btn.setAttribute("aria-expanded", String(willOpen));
    });
    $("#btn-export-excel").addEventListener("click", () => {
      closeMenu();
      window.location.href = "/api/dashboard/export.xlsx";
    });
    $("#btn-open-upload").addEventListener("click", closeMenu);
    document.addEventListener("click", (e) => {
      if (!menu.hidden && !$("#excel-menu-wrap").contains(e.target)) closeMenu();
    });
  }

  function populateEditorOptions() {
    const opts = state.filterOptions;
    if (!opts) return;
    const jHtml = opts.journals
      .map((j) => `<option value="${esc(j.short_code)}">${esc(j.short_code)} — ${esc(j.name)}</option>`)
      .join("");
    $("#ed-journal").innerHTML = jHtml;
    $("#batch-journal").innerHTML = jHtml;

    const allCats = Array.from(new Set([...STANDARD_CATEGORIES, ...(opts.categories || [])]));
    $("#ed-category").innerHTML = allCats.map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join("");

    $("#ed-vc-grid").innerHTML = (opts.collections || [])
      .map(
        (v) => `
        <label class="vc-check-chip">
          <input type="checkbox" value="${esc(v.code)}" />
          <span>${esc(window.I18N.vcLabel(v))}</span>
        </label>
      `
      )
      .join("");
  }

  function setEditorMode(mode) {
    state.editor.mode = mode;
    $$("#editor-mode-toggle .seg-btn").forEach((b) => b.classList.toggle("active", b.dataset.mode === mode));
    $("#single-paper-form").hidden = mode !== "single";
    $("#batch-issue-pane").hidden = mode !== "batch";
    $("#btn-save-paper").hidden = mode !== "single";
    $("#btn-save-batch").hidden = mode !== "batch";
  }

  function openAddPaperModal() {
    populateEditorOptions();
    state.editor.editId = null;
    state.editor.citationRecord = null;
    state.editor.batchItems = [];

    $("#editor-modal-title").textContent = t("editorTitleAdd");
    $("#editor-modal-sub").textContent = t("editorSubAdd");
    $("#editor-mode-toggle").hidden = false;
    $("#btn-delete-paper").hidden = true;
    setEditorMode("single");

    const todayIso = new Date().toISOString().slice(0, 10);
    $("#single-paper-form").reset();
    $("#ed-issue-date").value = todayIso;
    $("#ed-volume").value = "1";
    $("#ed-issue").value = "1";
    $("#ed-category").value = "Article";
    $("#ed-wechat-status").value = "not_promoted";
    $("#ed-wechat-date-wrap").hidden = true;
    $("#ed-autofill-status").hidden = true;
    $("#editor-form-status").hidden = true;

    $("#batch-issue-date").value = todayIso;
    $("#batch-doi-input").value = "";
    $("#batch-fetch-summary").textContent = "";
    $("#batch-preview-wrap").hidden = true;
    $("#batch-form-status").hidden = true;
    $("#btn-save-batch").disabled = true;
    $("#btn-save-batch").textContent = t("btnSaveBatch");

    $("#paper-editor-modal").hidden = false;
  }

  async function openEditPaperModal(pubId) {
    populateEditorOptions();
    const pub = await apiGet(`/api/dashboard/publications/${pubId}`);
    state.editor.editId = pub.id;
    state.editor.citationRecord = null;

    $("#editor-modal-title").textContent = t("editorTitleEdit");
    $("#editor-modal-sub").textContent = t("editorSubEdit");
    $("#editor-mode-toggle").hidden = true;
    $("#btn-delete-paper").hidden = false;
    setEditorMode("single");

    $("#ed-doi").value = pub.doi || "";
    $("#ed-journal").value = pub.journal_code || "XINN";
    $("#ed-volume").value = pub.volume || 1;
    $("#ed-issue").value = pub.issue || 1;
    $("#ed-issue-date").value = pub.issue_date || "";
    $("#ed-planned").checked = Boolean(pub.is_planned);
    $("#ed-category").value = pub.category || "Article";
    $("#ed-title").value = pub.title || "";
    $("#ed-zh-title").value = pub.chinese_title || "";
    $("#ed-disciplines").value = pub.discipline_raw || (pub.disciplines || []).join(" | ");
    $("#ed-source").value = pub.source_citation || "";
    $("#ed-wechat-status").value = pub.wechat_status || "not_promoted";
    const isProm = pub.wechat_status === "promoted";
    $("#ed-wechat-date-wrap").hidden = !isProm;
    $("#ed-wechat-date").value = pub.wechat_date && pub.wechat_date.length === 10 ? pub.wechat_date : "";

    const selectedVcs = new Set(pub.collection_codes || []);
    $$("#ed-vc-grid input[type='checkbox']").forEach((cb) => {
      cb.checked = selectedVcs.has(cb.value);
    });

    $("#ed-autofill-status").hidden = true;
    $("#editor-form-status").hidden = true;
    $("#paper-editor-modal").hidden = false;
  }

  function bindPaperEditorModal() {
    const modal = $("#paper-editor-modal");
    const closeModal = () => {
      modal.hidden = true;
    };

    $("#btn-open-editor").addEventListener("click", openAddPaperModal);
    $("#btn-close-editor").addEventListener("click", closeModal);
    $("#btn-cancel-editor").addEventListener("click", closeModal);
    modal.addEventListener("click", (e) => {
      if (e.target === modal) closeModal();
    });
    closeOnEscape(modal, closeModal);

    $$("#editor-mode-toggle .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => setEditorMode(btn.dataset.mode));
    });

    $("#ed-wechat-status").addEventListener("change", (e) => {
      const isProm = e.target.value === "promoted";
      $("#ed-wechat-date-wrap").hidden = !isProm;
      if (isProm && !$("#ed-wechat-date").value) {
        $("#ed-wechat-date").value = new Date().toISOString().slice(0, 10);
      }
    });

    // Single DOI Auto-Fill
    $("#btn-ed-autofill").addEventListener("click", async () => {
      const raw = $("#ed-doi").value.trim();
      const fb = $("#ed-autofill-status");
      if (!raw) return;
      const btn = $("#btn-ed-autofill");
      btn.disabled = true;
      btn.textContent = t("btnAutoFilling");
      fb.hidden = true;
      fb.className = "autofill-feedback";

      try {
        const resp = await fetch("/api/dashboard/publications/lookup-doi", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text: raw }),
        });
        const payload = await resp.json();
        if (!resp.ok) throw new Error(payload.detail || "DOI lookup failed");
        const item = payload.items?.[0];
        if (!item) throw new Error("No valid DOI found");

        $("#ed-doi").value = item.doi;
        if (item.title) $("#ed-title").value = item.title;
        if (item.suggested_journal_code && $("#ed-journal").querySelector(`option[value="${item.suggested_journal_code}"]`)) {
          $("#ed-journal").value = item.suggested_journal_code;
        }
        if (item.volume) $("#ed-volume").value = String(item.volume);
        if (item.issue) $("#ed-issue").value = String(item.issue);
        if (item.issue_date) $("#ed-issue-date").value = item.issue_date;
        if (item.suggested_category) $("#ed-category").value = item.suggested_category;
        state.editor.citationRecord = item.citation_record || null;

        fb.hidden = false;
        if (item.already_exists && (!state.editor.editId || item.existing_publication?.id !== state.editor.editId)) {
          fb.className = "autofill-feedback warn";
          fb.textContent = t("autofillDuplicate", item.existing_publication.journal_code, item.existing_publication.id);
        } else if (item.found && item.source_api === "openalex") {
          fb.textContent = t("autofillFoundOa", fmtNum(item.cited_by_count));
        } else if (item.found && item.source_api === "crossref") {
          fb.textContent = t("autofillFoundCr");
        } else {
          fb.className = "autofill-feedback warn";
          fb.textContent = t("autofillNotFound");
        }
      } catch (err) {
        fb.hidden = false;
        fb.className = "autofill-feedback err";
        fb.textContent = err.message;
      } finally {
        btn.disabled = false;
        btn.textContent = t("btnAutoFillDoi");
      }
    });

    // Save Single Paper (Create or Update)
    $("#btn-save-paper").addEventListener("click", async () => {
      const form = $("#single-paper-form");
      if (!form.reportValidity()) return;

      const saveBtn = $("#btn-save-paper");
      const statusEl = $("#editor-form-status");
      saveBtn.disabled = true;
      saveBtn.textContent = t("btnSaving");
      statusEl.hidden = true;

      const selectedVcs = $$("#ed-vc-grid input[type='checkbox']:checked").map((cb) => cb.value);
      const body = {
        journal_code: $("#ed-journal").value,
        volume: Number($("#ed-volume").value),
        issue: Number($("#ed-issue").value),
        issue_date: $("#ed-issue-date").value || null,
        is_planned: $("#ed-planned").checked,
        title: $("#ed-title").value.trim(),
        chinese_title: $("#ed-zh-title").value.trim() || null,
        category: $("#ed-category").value,
        doi: $("#ed-doi").value.trim() || null,
        discipline_raw: $("#ed-disciplines").value.trim() || null,
        source_citation: $("#ed-source").value.trim() || null,
        collection_codes: selectedVcs,
        wechat_status: $("#ed-wechat-status").value,
        wechat_date: $("#ed-wechat-status").value === "promoted" ? $("#ed-wechat-date").value || null : null,
        citation_record: state.editor.citationRecord,
      };

      const isEdit = state.editor.editId !== null;
      const url = isEdit ? `/api/dashboard/publications/${state.editor.editId}` : "/api/dashboard/publications";
      const method = isEdit ? "PUT" : "POST";

      try {
        const resp = await fetch(url, {
          method,
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        });
        const payload = await resp.json();
        if (!resp.ok) throw new Error(payload.detail || "Save failed");

        await loadFilterOptions();
        invalidateAllAndRender();
        refreshJournalDrawer();
        closeModal();
      } catch (err) {
        statusEl.hidden = false;
        statusEl.className = "upload-status err";
        statusEl.textContent = err.message;
      } finally {
        saveBtn.disabled = false;
        saveBtn.textContent = t("btnSavePaper");
      }
    });

    // Delete Paper
    $("#btn-delete-paper").addEventListener("click", async () => {
      if (!state.editor.editId) return;
      const title = $("#ed-title").value.trim();
      if (!window.confirm(t("confirmDeletePaper", title))) return;

      const resp = await fetch(`/api/dashboard/publications/${state.editor.editId}`, { method: "DELETE" });
      if (!resp.ok) {
        const payload = await resp.json();
        const statusEl = $("#editor-form-status");
        statusEl.hidden = false;
        statusEl.className = "upload-status err";
        statusEl.textContent = payload.detail || "Delete failed";
        return;
      }
      await loadFilterOptions();
      invalidateAllAndRender();
      refreshJournalDrawer();
      closeModal();
    });

    // Batch Add Issue: Fetch Metadata for All DOIs
    $("#btn-batch-fetch").addEventListener("click", async () => {
      const rawText = $("#batch-doi-input").value.trim();
      const statusEl = $("#batch-form-status");
      statusEl.hidden = true;
      if (!rawText) return;

      const btn = $("#btn-batch-fetch");
      btn.disabled = true;
      btn.textContent = t("batchFetching");

      try {
        const resp = await fetch("/api/dashboard/publications/lookup-doi", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text: rawText }),
        });
        const payload = await resp.json();
        if (!resp.ok) throw new Error(payload.detail || "Lookup failed");

        const items = payload.items || [];
        state.editor.batchItems = items;
        const foundCnt = items.filter((i) => i.found).length;
        const dupCnt = items.filter((i) => i.already_exists).length;
        $("#batch-fetch-summary").textContent = t("batchSummary", items.length, foundCnt, dupCnt);

        // Auto-detect common journal/vol/issue from first matched item if present
        const first = items.find((i) => i.found);
        if (first?.suggested_journal_code && $("#batch-journal").querySelector(`option[value="${first.suggested_journal_code}"]`)) {
          $("#batch-journal").value = first.suggested_journal_code;
        }
        if (first?.volume) $("#batch-volume").value = String(first.volume);
        if (first?.issue) $("#batch-issue").value = String(first.issue);
        if (first?.issue_date) $("#batch-issue-date").value = first.issue_date;

        renderBatchPreviewTable(items);
        $("#batch-preview-wrap").hidden = items.length === 0;
        updateBatchSaveCount();
      } catch (err) {
        statusEl.hidden = false;
        statusEl.className = "upload-status err";
        statusEl.textContent = err.message;
      } finally {
        btn.disabled = false;
        btn.textContent = t("btnBatchFetch");
      }
    });

    // Batch Save
    $("#btn-save-batch").addEventListener("click", async () => {
      const rows = $$("#table-batch-preview tbody tr");
      const journalCode = $("#batch-journal").value;
      const volume = Number($("#batch-volume").value) || 1;
      const issue = Number($("#batch-issue").value) || 1;
      const issueDate = $("#batch-issue-date").value || new Date().toISOString().slice(0, 10);
      const isPlanned = $("#batch-planned").checked;
      const defaultWc = $("#batch-default-wechat").value;

      const itemsToCreate = [];
      rows.forEach((tr) => {
        const cb = tr.querySelector(".batch-row-check");
        if (!cb || !cb.checked) return;
        const idx = Number(tr.dataset.batchIdx);
        const orig = state.editor.batchItems[idx];
        const title = tr.querySelector(".batch-row-title").value.trim();
        if (!title) return;
        itemsToCreate.push({
          journal_code: journalCode,
          volume,
          issue,
          issue_date: issueDate,
          is_planned: isPlanned,
          title,
          chinese_title: tr.querySelector(".batch-row-zh").value.trim() || null,
          category: tr.querySelector(".batch-row-cat").value,
          doi: orig?.doi || null,
          wechat_status: defaultWc,
          citation_record: orig?.citation_record || null,
        });
      });

      if (!itemsToCreate.length) return;
      const btn = $("#btn-save-batch");
      const statusEl = $("#batch-form-status");
      btn.disabled = true;
      btn.textContent = t("btnSaving");
      statusEl.hidden = true;

      try {
        const resp = await fetch("/api/dashboard/publications/batch", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ items: itemsToCreate }),
        });
        const payload = await resp.json();
        if (!resp.ok) throw new Error(payload.detail || "Batch save failed");

        statusEl.hidden = false;
        statusEl.className = "upload-status ok";
        statusEl.textContent = t("batchSavedMsg", payload.created_count, payload.skipped_count);
        await loadFilterOptions();
        invalidateAllAndRender();
        setTimeout(closeModal, 1100);
      } catch (err) {
        statusEl.hidden = false;
        statusEl.className = "upload-status err";
        statusEl.textContent = err.message;
        updateBatchSaveCount();
      }
    });
  }

  function renderBatchPreviewTable(items) {
    const catOpts = STANDARD_CATEGORIES.map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join("");
    const tbody = $("#table-batch-preview tbody");
    tbody.innerHTML = items
      .map((item, idx) => {
        const badge = item.already_exists
          ? `<span class="tag tag-warning">${esc(t("tagDuplicate"))}</span>`
          : item.found
          ? `<span class="tag tag-promoted">${esc(item.source_api)}</span>`
          : `<span class="tag">${esc(t("tagManual"))}</span>`;
        return `
          <tr data-batch-idx="${idx}">
            <td><input type="checkbox" class="batch-row-check" ${item.already_exists ? "" : "checked"} /></td>
            <td>
              <input type="text" class="form-input batch-row-title" value="${esc(item.title || "")}" placeholder="Article title..." />
              <div class="pub-zh" style="font-family:monospace;font-size:10.5px;">${esc(item.doi)}</div>
            </td>
            <td><input type="text" class="form-input batch-row-zh" placeholder="中文标题..." /></td>
            <td><select class="form-select batch-row-cat">${catOpts}</select></td>
            <td>${badge}</td>
          </tr>
        `;
      })
      .join("");

    tbody.querySelectorAll("tr").forEach((tr) => {
      const idx = Number(tr.dataset.batchIdx);
      const cat = items[idx]?.suggested_category || "Article";
      const sel = tr.querySelector(".batch-row-cat");
      if (sel) sel.value = cat;
      tr.querySelector(".batch-row-check").addEventListener("change", updateBatchSaveCount);
    });
  }

  function updateBatchSaveCount() {
    const checked = $$("#table-batch-preview .batch-row-check:checked").length;
    const btn = $("#btn-save-batch");
    btn.disabled = checked === 0;
    btn.textContent = checked > 0 ? t("btnSaveBatchCount", checked) : t("btnSaveBatch");
  }

  // ==================== ISOLATED CNS BENCHMARKS MODULE ====================
  function cnsBadgeClass(code) {
    if (code === "XINN") return "flagship";
    if (code === "CELL") return "cns-cell";
    if (code === "NATURE") return "cns-nature";
    if (code === "SCIENCE") return "cns-science";
    return "";
  }

  function cnsSignalLabel(sig) {
    if (sig === "gap") return t("sigGap");
    if (sig === "early_coverage") return t("sigEarlyCoverage");
    return t("sigStrongPresence");
  }

  function bindCnsControls() {
    $("#btn-refresh-cns").addEventListener("click", triggerCnsRefresh);
    $("#btn-sync-cns-empty").addEventListener("click", triggerCnsRefresh);

    // Head-to-Head filters
    $("#cns-year-from").addEventListener("change", (e) => {
      state.cnsH2hFilters.yearFrom = e.target.value;
      if (Number(state.cnsH2hFilters.yearFrom) > Number(state.cnsH2hFilters.yearTo)) {
        state.cnsH2hFilters.yearTo = state.cnsH2hFilters.yearFrom;
        $("#cns-year-to").value = state.cnsH2hFilters.yearTo;
      }
      state.dirtyViews.add("cns-h2h");
      loadCnsH2hPanel();
    });
    $("#cns-year-to").addEventListener("change", (e) => {
      state.cnsH2hFilters.yearTo = e.target.value;
      if (Number(state.cnsH2hFilters.yearTo) < Number(state.cnsH2hFilters.yearFrom)) {
        state.cnsH2hFilters.yearFrom = state.cnsH2hFilters.yearTo;
        $("#cns-year-from").value = state.cnsH2hFilters.yearFrom;
      }
      state.dirtyViews.add("cns-h2h");
      loadCnsH2hPanel();
    });
    $$(".cns-comp-check").forEach((cb) => {
      cb.addEventListener("change", () => {
        const checked = $$(".cns-comp-check:checked").map((el) => el.value);
        if (!checked.length) {
          cb.checked = true;
          return;
        }
        state.cnsH2hFilters.competitors = checked;
        state.dirtyViews.add("cns-h2h");
        loadCnsH2hPanel();
      });
    });

    $$("#cns-left-mode-toggle .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        $$("#cns-left-mode-toggle .seg-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.cnsLeftMode = btn.dataset.mode;
        if (state.cnsH2hData) renderCnsLeftChart(state.cnsH2hData);
      });
    });

    $$("#cns-right-mode-toggle .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        $$("#cns-right-mode-toggle .seg-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.cnsRightMode = btn.dataset.mode;
        if (state.cnsH2hData) renderCnsRightChart(state.cnsH2hData);
      });
    });

    // Preprint Radar Trends filters
    $$("#preprint-window-toggle .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        $$("#preprint-window-toggle .seg-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.trendPreprintsFilters.window = btn.dataset.window || "30d";
        state.trendPreprintsFilters.field = "";
        loadPreprintTopicsPanel();
      });
    });
    $$("#preprint-sort-toggle .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        $$("#preprint-sort-toggle .seg-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.trendPreprintsFilters.sortBy = btn.dataset.sort || "momentum";
        loadPreprintTopicsPanel();
      });
    });
    $("#trend-preprints-server").addEventListener("change", (e) => {
      state.trendPreprintsFilters.server = e.target.value || "ALL";
      state.trendPreprintsFilters.field = "";
      loadPreprintTopicsPanel();
    });
    $("#trend-preprints-field").addEventListener("change", (e) => {
      state.trendPreprintsFilters.field = e.target.value;
      loadPreprintTopicsPanel();
    });
    $("#trend-preprints-gaps").addEventListener("change", (e) => {
      state.trendPreprintsFilters.onlyGaps = e.target.checked;
      loadPreprintTopicsPanel();
    });
    $("#trend-preprints-prev").addEventListener("click", () => {
      if (state.trendPreprintsFilters.page > 1) {
        state.trendPreprintsFilters.page -= 1;
        if (state.trendPreprintsFilters.data) renderPreprintTopicsTable(state.trendPreprintsFilters.data);
      }
    });
    $("#trend-preprints-next").addEventListener("click", () => {
      state.trendPreprintsFilters.page += 1;
      if (state.trendPreprintsFilters.data) renderPreprintTopicsTable(state.trendPreprintsFilters.data);
    });

    // Global Science Trends filters
    $$("#cns-global-window-toggle .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        $$("#cns-global-window-toggle .seg-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.trendGlobalFilters.window = btn.dataset.window || "6m";
        state.trendGlobalFilters.field = "";
        loadGlobalHotTopicsPanel();
      });
    });
    $$("#cns-global-sort-toggle .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        $$("#cns-global-sort-toggle .seg-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.trendGlobalFilters.sortBy = btn.dataset.sort || "momentum";
        loadGlobalHotTopicsPanel();
      });
    });
    $("#trend-global-field").addEventListener("change", (e) => {
      state.trendGlobalFilters.field = e.target.value;
      loadGlobalHotTopicsPanel();
    });
    $("#trend-global-gaps").addEventListener("change", (e) => {
      state.trendGlobalFilters.onlyGaps = e.target.checked;
      loadGlobalHotTopicsPanel();
    });
    $$("#trend-global-line-mode .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        $$("#trend-global-line-mode .seg-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.trendGlobalFilters.lineMode = btn.dataset.mode || "shares";
        if (state.trendGlobalFilters.data) renderGlobalTrendLinesChart(state.trendGlobalFilters.data);
      });
    });
    $("#trend-global-prev").addEventListener("click", () => {
      if (state.trendGlobalFilters.page > 1) {
        state.trendGlobalFilters.page -= 1;
        if (state.trendGlobalFilters.data) renderGlobalTopicsTable(state.trendGlobalFilters.data);
      }
    });
    $("#trend-global-next").addEventListener("click", () => {
      state.trendGlobalFilters.page += 1;
      if (state.trendGlobalFilters.data) renderGlobalTopicsTable(state.trendGlobalFilters.data);
    });

    // Weekly Brief: the queue list lives on the WeChat tab only
    $("#btn-wb-open-wechat").addEventListener("click", async () => {
      await switchView("wechat");
      $("#table-wechat-queue")?.closest(".card")?.scrollIntoView({ behavior: "smooth", block: "start" });
    });

    // Weekly Brief PDF export — always re-fetch latest DB state before printing
    $("#btn-export-weekly-pdf").addEventListener("click", async () => {
      const btn = $("#btn-export-weekly-pdf");
      btn.disabled = true;
      const prevTitle = document.title;
      try {
        await loadWeeklyBriefPanel();
        document.title = state.weeklyBrief.weekCode
          ? `The_Innovation_Weekly_Brief_${state.weeklyBrief.weekCode}`
          : "The_Innovation_Weekly_Brief";
        window.print();
      } finally {
        document.title = prevTitle;
        btn.disabled = false;
      }
    });

    // Cell / Nature / Science Frontiers filters
    $$("#cns-fr-window-toggle .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        $$("#cns-fr-window-toggle .seg-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.cnsFrontiersFilters.window = btn.dataset.window || "12m";
        state.cnsFrontiersFilters.field = "";
        loadCnsFrontiersPanel();
      });
    });
    $("#cns-fr-journal").addEventListener("change", (e) => {
      state.cnsFrontiersFilters.journal = e.target.value;
      loadCnsFrontiersPanel();
    });
    $("#cns-fr-field").addEventListener("change", (e) => {
      state.cnsFrontiersFilters.field = e.target.value;
      loadCnsFrontiersPanel();
    });
    $("#cns-fr-whitespace").addEventListener("change", (e) => {
      state.cnsFrontiersFilters.onlyWhitespace = e.target.checked;
      loadCnsFrontiersPanel();
    });
    $("#cns-fr-prev").addEventListener("click", () => {
      if (state.cnsFrontiersFilters.page > 1) {
        state.cnsFrontiersFilters.page -= 1;
        if (state.cnsFrontiersFilters.data) renderCnsFrontiersTable(state.cnsFrontiersFilters.data);
      }
    });
    $("#cns-fr-next").addEventListener("click", () => {
      state.cnsFrontiersFilters.page += 1;
      if (state.cnsFrontiersFilters.data) renderCnsFrontiersTable(state.cnsFrontiersFilters.data);
    });

    // CNS Top Papers filters
    $$("#cns-paper-window-toggle .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        $$("#cns-paper-window-toggle .seg-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.cnsPaperState.window = btn.dataset.window || "6m";
        state.cnsPaperState.year = "";
        state.cnsPaperState.field = "";
        state.cnsPaperState.page = 1;
        loadCnsTopPapersPanel();
      });
    });
    let cnsSearchTimer = null;
    $("#cns-paper-search").addEventListener("input", (e) => {
      clearTimeout(cnsSearchTimer);
      cnsSearchTimer = setTimeout(() => {
        state.cnsPaperState.q = e.target.value;
        state.cnsPaperState.page = 1;
        loadCnsTopPapersPanel();
      }, 240);
    });
    $("#cns-paper-journal").addEventListener("change", (e) => {
      state.cnsPaperState.journal = e.target.value;
      state.cnsPaperState.page = 1;
      loadCnsTopPapersPanel();
    });
    $("#cns-paper-year").addEventListener("change", (e) => {
      state.cnsPaperState.year = e.target.value;
      state.cnsPaperState.page = 1;
      loadCnsTopPapersPanel();
    });
    $("#cns-paper-field").addEventListener("change", (e) => {
      state.cnsPaperState.field = e.target.value;
      state.cnsPaperState.page = 1;
      loadCnsTopPapersPanel();
    });
    $("#cns-paper-prev").addEventListener("click", () => {
      if (state.cnsPaperState.page > 1) {
        state.cnsPaperState.page -= 1;
        loadCnsTopPapersPanel();
      }
    });
    $("#cns-paper-next").addEventListener("click", () => {
      state.cnsPaperState.page += 1;
      loadCnsTopPapersPanel();
    });
  }

  function renderCnsSyncStatus(st) {
    state.cnsStatus = st;
    const dot = $("#cns-sync-dot");
    const statusText = $("#cns-sync-status-text");
    const btn = $("#btn-refresh-cns");
    const btnLbl = $("#btn-refresh-cns-label");
    const strip = $("#cns-progress-strip");
    const run = st.latest_run;
    const cache = st.cache || {};
    const inCns = CNS_VIEWS.has(state.activeView);

    if (st.is_running) {
      const pct = run?.progress_pct ?? 10;
      dot.className = "live-dot syncing";
      statusText.textContent = t("cnsSyncRunning", run?.step_label);
      btn.disabled = true;
      btn.classList.add("is-syncing");
      btnLbl.textContent = t("btnRefreshingCns");
      strip.hidden = !inCns;
      $("#cns-progress-label").textContent = t("cnsSyncRunning", run?.step_label);
      $("#cns-progress-pct").textContent = `${pct}%`;
      $("#cns-progress-fill").style.width = `${pct}%`;
      return;
    }

    btn.disabled = false;
    btn.classList.remove("is-syncing");
    btnLbl.textContent = t("btnRefreshCns");
    strip.hidden = true;
    statusText.title = run?.error_message || "";

    if (run && run.status === "failed" && !cache.journals_count) {
      dot.className = "live-dot idle";
      statusText.textContent = t("cnsSyncFailed");
    } else if (cache.last_synced_at && cache.journals_count > 0) {
      const warn = syncWarnSuffix(cache.last_synced_at, run);
      dot.className = warn ? "live-dot stale" : "live-dot";
      statusText.textContent =
        t(
          "cnsSyncSynced",
          formatLocalSyncTime(cache.last_synced_at),
          fmtNum(cache.census_papers_count || 0),
          cache.topics_count,
          cache.top_papers_count
        ) +
        warn +
        formatNextSyncSuffix(st.auto_sync);
    } else {
      dot.className = "live-dot idle";
      statusText.textContent = t("cnsSyncNever") + formatNextSyncSuffix(st.auto_sync);
    }
  }

  async function loadCnsStatus() {
    try {
      const st = await apiGet("/api/cns/status");
      renderCnsSyncStatus(st);
      if (st.is_running && !state.cnsSyncPollTimer) startCnsPolling();
    } catch (err) {
      console.error("Failed to fetch CNS status:", err);
    }
  }

  function startCnsPolling() {
    if (state.cnsSyncPollTimer) clearInterval(state.cnsSyncPollTimer);
    state.cnsSyncPollTimer = setInterval(async () => {
      try {
        const st = await apiGet("/api/cns/status");
        renderCnsSyncStatus(st);
        if (!st.is_running) {
          clearInterval(state.cnsSyncPollTimer);
          state.cnsSyncPollTimer = null;
          CNS_VIEWS.forEach((v) => state.dirtyViews.add(v));
          state.dirtyViews.add("weekly-brief");
          if (CNS_VIEWS.has(state.activeView) || state.activeView === "weekly-brief") renderActiveView();
        }
      } catch (err) {
        console.error("CNS polling error:", err);
      }
    }, 1000);
  }

  async function triggerCnsRefresh() {
    const btn = $("#btn-refresh-cns");
    btn.disabled = true;
    btn.classList.add("is-syncing");
    $("#btn-refresh-cns-label").textContent = t("btnRefreshingCns");
    $("#cns-sync-dot").className = "live-dot syncing";
    if (CNS_VIEWS.has(state.activeView)) $("#cns-progress-strip").hidden = false;

    try {
      const resp = await fetch("/api/cns/sync", { method: "POST" });
      if (!resp.ok) throw new Error(`CNS sync failed (${resp.status})`);
      await loadCnsStatus();
      startCnsPolling();
    } catch (err) {
      console.error(err);
      btn.disabled = false;
      btn.classList.remove("is-syncing");
      $("#btn-refresh-cns-label").textContent = t("btnRefreshCns");
      $("#cns-progress-strip").hidden = true;
      $("#cns-sync-dot").className = "live-dot idle";
      $("#cns-sync-status-text").textContent = t("cnsSyncFailed");
    }
  }

  // ==================== VIEW 10: CNS -> HEAD-TO-HEAD ====================
  async function loadCnsH2hPanel() {
    const p = new URLSearchParams({
      year_from: state.cnsH2hFilters.yearFrom,
      competitors: state.cnsH2hFilters.competitors.join(","),
    });
    if (state.cnsH2hFilters.yearTo) p.set("year_to", state.cnsH2hFilters.yearTo);
    const data = await apiGet("/api/cns/head-to-head", p);
    state.cnsH2hData = data;
    if (data.status) renderCnsSyncStatus(data.status);

    const availYears = data.available_years || data.years || [];
    if (availYears.length) {
      const fromSel = $("#cns-year-from");
      const toSel = $("#cns-year-to");
      const availStrs = availYears.map(String);
      if (!availStrs.includes(String(state.cnsH2hFilters.yearFrom))) {
        state.cnsH2hFilters.yearFrom = availStrs[0];
      }
      if (!state.cnsH2hFilters.yearTo || !availStrs.includes(String(state.cnsH2hFilters.yearTo))) {
        state.cnsH2hFilters.yearTo = availStrs[availStrs.length - 1];
      }
      fromSel.innerHTML = availStrs.map((y) => `<option value="${y}">${y}</option>`).join("");
      toSel.innerHTML = availStrs.map((y) => `<option value="${y}">${y}</option>`).join("");
      fromSel.value = String(state.cnsH2hFilters.yearFrom);
      toSel.value = String(state.cnsH2hFilters.yearTo);
    }

    $("#cns-empty-banner").hidden = data.has_data;
    const k = data.kpis;
    const span = data.mature_span || "";

    $("#th-cns-c50").textContent = t("thCnsHigh50", span);
    $("#th-cns-c100").textContent = t("thCnsHigh100", span);

    const kpiBox = $("#cns-h2h-kpis");
    kpiBox.innerHTML = `
      <div class="kpi-card kpi-card-featured" data-tip="${esc(t("tipCnsHigh50"))}">
        <div class="kpi-label"><span>${esc(t("kpiCnsCited50", span))}<i class="info-dot">i</i></span><span class="kpi-chip">${esc(t("kpiCnsChip", k.cns_cited_50_pct))}</span></div>
        <div class="kpi-value" data-count-to="${k.xinn_cited_50_pct}" data-count-decimals="1" data-count-suffix="%">${fmtPct(k.xinn_cited_50_pct)}</div>
        <div class="kpi-sub">${esc(t("kpiCnsCited50Sub", fmtNum(k.xinn_cited_50_count), fmtNum(k.xinn_mature_total)))}</div>
      </div>
      <div class="kpi-card" data-tip="${esc(t("tipCnsHigh100"))}">
        <div class="kpi-label"><span>${esc(t("kpiCnsCited100", span))}<i class="info-dot">i</i></span><span class="kpi-chip chip-navy">${esc(t("kpiCnsChip", k.cns_cited_100_pct))}</span></div>
        <div class="kpi-value" data-count-to="${k.xinn_cited_100_pct}" data-count-decimals="1" data-count-suffix="%">${fmtPct(k.xinn_cited_100_pct)}</div>
        <div class="kpi-sub">${esc(t("kpiCnsCited100Sub", fmtNum(k.xinn_cited_100_count), fmtNum(k.xinn_mature_total)))}</div>
      </div>
      <div class="kpi-card" data-tip="${esc(t("tipCnsCollab"))}">
        <div class="kpi-label"><span>${esc(t("kpiCnsCollab"))}<i class="info-dot">i</i></span><span class="kpi-chip chip-sky">${esc(t("kpiCnsCollabChip", k.cns_multi_country_pct))}</span></div>
        <div class="kpi-value" data-count-to="${k.xinn_multi_country_pct}" data-count-decimals="1" data-count-suffix="%">${fmtPct(k.xinn_multi_country_pct)}</div>
        <div class="kpi-sub">${esc(t("kpiCnsCollabSub"))}</div>
      </div>
      <div class="kpi-card" data-tip="${esc(t("tipCnsOa"))}">
        <div class="kpi-label"><span>${esc(t("kpiCnsOa"))}<i class="info-dot">i</i></span><span class="kpi-chip chip-blue">${esc(t("kpiCnsOaChip", k.cns_oa_pct))}</span></div>
        <div class="kpi-value" data-count-to="${k.xinn_oa_pct}" data-count-decimals="1" data-count-suffix="%">${fmtPct(k.xinn_oa_pct)}</div>
        <div class="kpi-sub">${esc(t("kpiCnsOaSub"))}</div>
      </div>
    `;
    animateCounters(kpiBox);

    renderCnsLeftChart(data);
    renderCnsRightChart(data);

    // Exact Full-Census Scorecard Table
    const tbody = $("#table-cns-scorecard tbody");
    tbody.innerHTML = (data.scorecard || [])
      .map(
        (s) => `
        <tr class="${s.is_innovation ? "row-selected" : ""}">
          <td style="white-space:nowrap">
            <span class="journal-badge ${cnsBadgeClass(s.code)}">${esc(s.code)}</span>
            <strong>${esc(s.name)}</strong>
          </td>
          <td class="num">${fmtNum(s.avg_annual_papers)}</td>
          <td class="num">${fmtNum(s.peer_reviewed_total)}</td>
          <td class="num" title="${fmtNum(s.cited_50_count)} / ${fmtNum(s.mature_peer_reviewed)}">
            <span class="cite-count-pill ${s.is_innovation ? "high" : ""}">${fmtPct(s.cited_50_pct)}</span>
            <span style="color:#6c7d99;font-size:11px;">(${fmtNum(s.cited_50_count)})</span>
          </td>
          <td class="num" title="${fmtNum(s.cited_100_count)} / ${fmtNum(s.mature_peer_reviewed)}">
            <strong>${fmtPct(s.cited_100_pct)}</strong>
            <span style="color:#6c7d99;font-size:11px;">(${fmtNum(s.cited_100_count)})</span>
          </td>
          <td class="num">
            <div class="mini-bar-cell">
              <span>${fmtPct(s.multi_country_pct)}</span>
              <span class="mini-bar-track"><span class="mini-bar-fill" style="width:${s.multi_country_pct}%;background:${CNS_COLORS[s.code] || "#1E4FD8"}"></span></span>
            </div>
          </td>
          <td class="num">${fmtPct(s.oa_pct)}</td>
          <td class="num">${s.h_index !== null && s.h_index !== undefined ? fmtNum(s.h_index) : "—"}</td>
        </tr>
      `
      )
      .join("");
  }

  function renderCnsLeftChart(data) {
    const is100 = state.cnsLeftMode === "cited100";
    $("#cns-left-chart-title").textContent = is100 ? t("cardCnsHigh100Title") : t("cardCnsHighImpactTitle");
    $("#cns-left-chart-desc").textContent = is100 ? t("cardCnsHigh100Desc") : t("cardCnsHighImpactDesc");

    const years = (data.mature_years || []).map(String);
    const seriesList = is100 ? data.cited100_series || [] : data.cited50_series || [];

    getChart("chart-cns-if-trend").setOption({
      tooltip: { trigger: "axis", valueFormatter: (v) => `${v}%` },
      legend: { bottom: 0, itemWidth: 14, itemHeight: 10, itemGap: 16, textStyle: { fontSize: 11.5, color: "#475874" } },
      toolbox: toolboxSave(is100 ? "cns_100plus_cited_share" : "cns_50plus_cited_share"),
      grid: { top: 44, left: 52, right: 28, bottom: 78 },
      xAxis: { type: "category", data: years, ...xAxisTitle(t("axisCohortYear"), 26), axisLine: { lineStyle: { color: "#D6E2F5" } }, axisLabel: { interval: 0, fontSize: 11.5, color: "#475874" } },
      yAxis: {
        type: "value",
        name: is100 ? t("segCns100") : t("segCns50"),
        nameGap: 14,
        nameTextStyle: { align: "left", padding: [0, 0, 0, -24], color: "#6C7D99" },
        max: 100,
        splitLine: { lineStyle: { color: "#EEF3FA" } },
        axisLabel: { formatter: "{value}%", color: "#6C7D99" },
      },
      series: seriesList.map((s) => ({
        name: s.name,
        type: "line",
        smooth: false,
        symbolSize: s.is_innovation ? 9 : 7,
        itemStyle: { color: CNS_COLORS[s.code] || PALETTE.primary, borderColor: "#FFFFFF", borderWidth: 2 },
        lineStyle: { width: s.is_innovation ? 3.5 : 2.5, color: CNS_COLORS[s.code] || PALETTE.primary },
        data: s.values,
      })),
    }, true);
  }

  function renderCnsRightChart(data) {
    const isCollab = state.cnsRightMode === "collab";
    $("#cns-right-chart-title").textContent = isCollab ? t("cardCnsCollabTitle") : t("cardCnsVolTitle");
    $("#cns-right-chart-desc").textContent = isCollab ? t("cardCnsCollabDesc") : t("cardCnsVolDesc");

    const years = (data.years || []).map(String);
    const ch = getChart("chart-cns-right");
    if (isCollab) {
      ch.setOption({
        tooltip: { trigger: "axis", valueFormatter: (v) => `${v}%` },
        legend: { bottom: 0, itemWidth: 14, itemHeight: 10, itemGap: 16, textStyle: { fontSize: 11.5, color: "#475874" } },
        toolbox: toolboxSave("cns_multi_country_collab"),
        grid: { top: 44, left: 52, right: 24, bottom: 78 },
        xAxis: { type: "category", data: years, ...xAxisTitle(t("axisYear"), 26), axisLine: { lineStyle: { color: "#D6E2F5" } }, axisLabel: { interval: 0, fontSize: 11.5, color: "#475874" } },
        yAxis: {
          type: "value",
          name: t("axisMultiCountryPct"),
          nameGap: 14,
          nameTextStyle: { align: "left", padding: [0, 0, 0, -24], color: "#6C7D99" },
          max: 100,
          splitLine: { lineStyle: { color: "#EEF3FA" } },
          axisLabel: { formatter: "{value}%", color: "#6C7D99" },
        },
        series: (data.collab_series || []).map((s) => ({
          name: s.name,
          type: "line",
          smooth: true,
          symbolSize: s.is_innovation ? 9 : 7,
          itemStyle: { color: CNS_COLORS[s.code] || PALETTE.primary },
          lineStyle: { width: s.is_innovation ? 3.5 : 2.3, color: CNS_COLORS[s.code] || PALETTE.primary },
          data: s.values,
        })),
      }, true);
    } else {
      ch.setOption({
        tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
        legend: { bottom: 0, itemWidth: 14, itemHeight: 10, itemGap: 16, textStyle: { fontSize: 11.5, color: "#475874" } },
        toolbox: toolboxSave("cns_annual_volume"),
        grid: { top: 44, left: 56, right: 24, bottom: 78 },
        xAxis: { type: "category", data: years, ...xAxisTitle(t("axisYear"), 26), axisLine: { lineStyle: { color: "#D6E2F5" } }, axisLabel: { interval: 0, fontSize: 11.5, color: "#475874" } },
        yAxis: {
          type: "value",
          name: t("axisPapers"),
          nameGap: 14,
          nameTextStyle: { align: "left", padding: [0, 0, 0, -24], color: "#6C7D99" },
          splitLine: { lineStyle: { color: "#EEF3FA" } },
          axisLabel: { color: "#6C7D99" },
        },
        series: (data.volume_series || []).map((s) => ({
          name: s.name,
          type: "bar",
          barMaxWidth: 18,
          itemStyle: { color: CNS_COLORS[s.code] || PALETTE.primary, borderRadius: [4, 4, 0, 0] },
          data: s.values,
        })),
      }, true);
    }
  }

  // ==================== VIEW 11: TRENDS -> CELL / NATURE / SCIENCE ====================
  async function loadCnsFrontiersPanel() {
    const win = state.cnsFrontiersFilters.window || "12m";
    const p = new URLSearchParams({
      window: win,
      journal: state.cnsFrontiersFilters.journal,
      only_whitespace: String(state.cnsFrontiersFilters.onlyWhitespace),
    });
    if (state.cnsFrontiersFilters.field) p.set("field", state.cnsFrontiersFilters.field);

    const data = await apiGet("/api/cns/frontiers", p);
    state.cnsFrontiersFilters.data = data;
    state.cnsFrontiersFilters.page = 1;
    const activeWin = data.window || win;
    const isZh = window.I18N.lang === "zh";
    if (isZh) {
      const toTranslate = [
        ...(data.fields || []),
        ...(data.topics || []).map((r) => r.topic_name),
        ...(data.trend_lines?.series || []).map((r) => r.topic_name),
        data.summary?.fastest_topic,
      ].filter(Boolean);
      if (toTranslate.length) await window.I18N.translateTexts(toTranslate);
    }

    // 3y is the last 1,095 days, so show its months, not calendar years
    const meta3y = activeWin === "3y" ? data.window_meta : null;
    const monthYear = (iso) =>
      new Date(`${iso.slice(0, 10)}T00:00:00Z`).toLocaleDateString(isZh ? "zh-CN" : "en-US", {
        year: "numeric",
        month: "short",
        timeZone: "UTC",
      });
    const span3y = meta3y?.period_start && meta3y?.period_end
      ? `${monthYear(meta3y.period_start)} – ${monthYear(meta3y.period_end)}`
      : t("segCnsWin3yShort");
    const frCfgMap = {
      "3m": {
        title: "cardCnsTopicsTitle3m",
        tableDesc: "cardCnsTopicsTableDesc3m",
        thRecent: "thCnsRecent3m",
        thGrowth: "thCnsGrowth3m",
        tag: t("kpiFrTag3m"),
        totalSub: "kpiFrTotalSub3m",
        fastestSub: "kpiFrFastestSub3m",
        axis: "axisCnsRecent3m",
      },
      "6m": {
        title: "cardCnsTopicsTitle6m",
        tableDesc: "cardCnsTopicsTableDesc6m",
        thRecent: "thCnsRecent6m",
        thGrowth: "thCnsGrowth6m",
        tag: t("kpiFrTag6m"),
        totalSub: "kpiFrTotalSub6m",
        fastestSub: "kpiFrFastestSub6m",
        axis: "axisCnsRecent6m",
      },
      "12m": {
        title: "cardCnsTopicsTitle12m",
        tableDesc: "cardCnsTopicsTableDesc12m",
        thRecent: "thCnsRecent12m",
        thGrowth: "thCnsGrowth12m",
        tag: t("kpiFrTag12m"),
        totalSub: "kpiFrTotalSub12m",
        fastestSub: "kpiFrFastestSub12m",
        axis: "axisCnsRecent12m",
      },
      "3y": {
        title: "cardCnsTopicsTitle",
        tableDesc: "cardCnsTopicsTableDesc",
        thRecent: "thCnsRecent",
        thGrowth: "thCnsGrowth",
        tag: span3y,
        totalSub: "kpiFrTotalSub",
        fastestSub: "kpiFrFastestSub",
        axis: "axisCnsRecent",
      },
    };
    const frCfg = frCfgMap[activeWin] || frCfgMap["3y"];

    const jKey = (state.cnsFrontiersFilters.journal || "ALL").toUpperCase();
    const jDisplayMap = { CELL: "Cell", NATURE: "Nature", SCIENCE: "Science" };
    const jDisplay = jDisplayMap[jKey];

    $("#cns-fr-topics-title").textContent = t(frCfg.title);
    $("#cns-fr-table-desc").textContent = t(frCfg.tableDesc);
    const thRecentText = t(frCfg.thRecent);
    $("#cns-fr-th-recent").textContent = jDisplay ? thRecentText.replace(/^CNS\b/, jDisplay) : thRecentText;
    $("#cns-fr-th-growth").textContent = t(frCfg.thGrowth);

    // Populate Field filter dropdown preserving selection (resetting if journal change invalidates field)
    const fSel = $("#cns-fr-field");
    const curF = state.cnsFrontiersFilters.field;
    if (curF && !(data.fields || []).includes(curF)) {
      state.cnsFrontiersFilters.field = "";
      return loadCnsFrontiersPanel();
    }
    fSel.innerHTML =
      `<option value="">${esc(t("cnsOptAllFields"))}</option>` +
      (data.fields || []).map((f) => `<option value="${esc(f)}">${esc(window.I18N.dyn(f))}</option>`).join("");
    fSel.value = curF;

    const s = data.summary;
    const fastestDisplay = s.fastest_topic ? window.I18N.dyn(s.fastest_topic) : "—";
    const frTag = frCfg.tag;
    const frTotalSub = t(frCfg.totalSub);
    const frFastestSub = t(frCfg.fastestSub);
    const fChipClass = s.fastest_growth_pct !== null && s.fastest_growth_pct < 0 ? "chip-rose" : "chip-amber";
    const fChipTxt = s.fastest_growth_pct !== null ? `${s.fastest_growth_pct >= 0 ? "+" : ""}${s.fastest_growth_pct}%` : "—";
    const kpiBox = $("#cns-frontiers-kpis");
    kpiBox.innerHTML = `
      <div class="kpi-card kpi-card-featured">
        <div class="kpi-label"><span>${esc(t("kpiFrWhitespace"))}</span><span class="kpi-chip">${esc(t("kpiFrWhitespaceTag"))}</span></div>
        <div class="kpi-value" data-count-to="${s.whitespace_count}" data-count-decimals="0">${fmtNum(s.whitespace_count)}</div>
        <div class="kpi-sub">${esc(t("kpiFrWhitespaceSub"))}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label"><span>${esc(t("kpiFrTotal"))}</span><span class="kpi-chip chip-blue">${esc(frTag)}</span></div>
        <div class="kpi-value" data-count-to="${s.total_topics}" data-count-decimals="0">${fmtNum(s.total_topics)}</div>
        <div class="kpi-sub">${esc(frTotalSub)}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label"><span>${esc(t("kpiFrFastest"))}</span><span class="kpi-chip ${fChipClass}">${esc(fChipTxt)}</span></div>
        <div class="kpi-value" style="font-size:18px;line-height:1.25;" title="${esc(s.fastest_topic || "")}">${esc(fastestDisplay)}</div>
        <div class="kpi-sub">${esc(frFastestSub)}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label"><span>${esc(t("kpiFrCovered"))}</span><span class="kpi-chip chip-sky">XINN</span></div>
        <div class="kpi-value">${s.covered_count} / ${s.total_topics}</div>
        <div class="kpi-sub">${esc(t("kpiFrCoveredSub"))}</div>
      </div>
    `;
    animateCounters(kpiBox);

    // Chart 1: Top 15 Hottest CNS Research Frontiers (single-journal bar when filtered, else stacked Cell / Nature / Science)
    const top15 = (data.topics || []).slice(0, 15).reverse();
    const chartSeries = jDisplay
      ? [
          {
            name: jDisplay,
            type: "bar",
            barMaxWidth: 18,
            itemStyle: { color: CNS_COLORS[jKey] || PALETTE.primary, borderRadius: [0, 5, 5, 0] },
            data: top15.map((r) => r.active_cns_count),
          },
        ]
      : [
          { name: "Cell", type: "bar", stack: "cns", barMaxWidth: 18, itemStyle: { color: CNS_COLORS.CELL }, data: top15.map((r) => r.cell_count) },
          { name: "Nature", type: "bar", stack: "cns", barMaxWidth: 18, itemStyle: { color: CNS_COLORS.NATURE }, data: top15.map((r) => r.nature_count) },
          { name: "Science", type: "bar", stack: "cns", barMaxWidth: 18, itemStyle: { color: CNS_COLORS.SCIENCE, borderRadius: [0, 5, 5, 0] }, data: top15.map((r) => r.science_count) },
        ];
    getChart("chart-cns-topics").setOption({
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        formatter: (items) => {
          const r = top15[items[0].dataIndex];
          if (!r) return "";
          const label = window.I18N.dyn(r.topic_name);
          const sub = isZh && label !== r.topic_name ? `<br/><span style="color:#6c7d99;font-size:11px;">${esc(r.topic_name)}</span>` : "";
          return `<strong>${esc(label)}</strong>${sub}<br/>
            Cell: <b>${r.cell_count}</b> · Nature: <b>${r.nature_count}</b> · Science: <b>${r.science_count}</b>`;
        },
      },
      legend: { bottom: 0, itemWidth: 14, itemHeight: 10, itemGap: 14, textStyle: { fontSize: 11.5, color: "#475874" } },
      toolbox: toolboxSave(`cns_top_research_frontiers_${win}_${jKey.toLowerCase()}`),
      grid: { top: 18, left: 300, right: 32, bottom: 78 },
      xAxis: { type: "value", ...xAxisTitle(t(frCfg.axis), 26), splitLine: { lineStyle: { color: "#EEF3FA" } }, axisLabel: { color: "#6C7D99" } },
      yAxis: {
        type: "category",
        data: top15.map((r) => window.I18N.dyn(r.topic_name)),
        axisLabel: { fontSize: 11, color: "#1A2332", width: 280, overflow: "truncate" },
        axisLine: { lineStyle: { color: "#D6E2F5" } },
      },
      series: chartSeries,
    }, true);

    // Chart 2: 12-Month Trajectory line chart
    const cnsTl = data.trend_lines || { months: [], series: [] };
    renderTopicTrendLinesChart("chart-trend-cns-lines", cnsTl.months || [], cnsTl.series || [], {
      valueKey: "counts",
      xAxisName: t("axisMonth"),
      yAxisName: t("axisLineMonthlyPapers"),
      filename: "cns_frontiers_12m_trajectory",
      valueFormatter: (v) => fmtNum(v),
      emptyText: jDisplay
        ? t("emptyTrendLinesCnsSingle", jDisplay)
        : (data.topics?.length || state.cnsFrontiersFilters.field ? t("emptyTrendLinesFilter") : t("emptyTrendLines")),
    });

    // Table
    renderCnsFrontiersTable(data);
  }

  function renderCnsFrontiersTable(data) {
    const win = state.cnsFrontiersFilters.window || "12m";
    const isZh = window.I18N.lang === "zh";
    const tbody = $("#table-cns-frontiers tbody");
    const frRows = data?.topics || [];
    const { page, slice } = paginateSlice(
      frRows,
      state.cnsFrontiersFilters.page,
      state.cnsFrontiersFilters.pageSize,
      "#cns-fr-prev",
      "#cns-fr-page-info",
      "#cns-fr-next"
    );
    state.cnsFrontiersFilters.page = page;
    if (!slice.length) {
      const msg = !(data?.available_windows || []).includes(win) ? t("emptyCnsWindowResync") : t("promoNoData");
      tbody.innerHTML = `<tr><td colspan="7" style="text-align:center;color:#6c7d99;padding:28px;">${esc(msg)}</td></tr>`;
      return;
    }
    tbody.innerHTML = slice
      .map((r) => {
        const gHtml =
          r.growth_pct === null
            ? `<span style="color:#94a3b8">—</span>`
            : `<span class="kpi-chip ${r.growth_pct >= 0 ? "chip-blue" : "chip-rose"}">${r.growth_pct >= 0 ? "+" : ""}${r.growth_pct}%</span>`;
        const tLabel = window.I18N.dyn(r.topic_name);
        const showEnSub = isZh && tLabel !== r.topic_name;
        return `
          <tr class="clickable topic-author-row" tabindex="0" data-topic-id="${esc(r.topic_id || "")}" data-topic-name="${esc(r.topic_name || "")}" data-field-name="${esc(r.field_name || "")}" data-scope="cns" title="${esc(t("rowClickTopicAuthors", tLabel))}">
            <td>
              <strong class="topic-name-cell">${esc(tLabel)}</strong>
              ${showEnSub ? `<div class="pub-zh">${esc(r.topic_name)}</div>` : ""}
            </td>
            <td><span class="tag">${esc(window.I18N.dyn(r.field_name))}</span></td>
            <td class="num"><strong>${fmtNum(r.active_cns_count)}</strong></td>
            <td class="num">${gHtml}</td>
            <td class="num" style="color:var(--text-secondary);font-size:12px;">${r.cell_count} / ${r.nature_count} / ${r.science_count}</td>
            <td class="num"><strong>${r.xinn_count}</strong></td>
            <td><div class="signal-cell-inner"><span class="tag tag-signal-${esc(r.signal)}">${esc(cnsSignalLabel(r.signal))}</span><span class="row-chevron" aria-hidden="true">›</span></div></td>
          </tr>
        `;
      })
      .join("");
  }

  async function loadPreprintTopicsPanel() {
    const win = state.trendPreprintsFilters.window || "30d";
    const sortBy = state.trendPreprintsFilters.sortBy || "momentum";
    const srv = state.trendPreprintsFilters.server || "ALL";
    const p = new URLSearchParams({
      window: win,
      server: srv,
      sort_by: sortBy,
      only_gaps: String(state.trendPreprintsFilters.onlyGaps),
    });
    if (state.trendPreprintsFilters.field) p.set("field", state.trendPreprintsFilters.field);

    const data = await apiGet("/api/cns/preprint-topics", p);
    state.trendPreprintsFilters.data = data;
    state.trendPreprintsFilters.page = 1;
    const isZh = window.I18N.lang === "zh";
    if (isZh) {
      const toTranslate = [
        ...(data.fields || []),
        ...(data.topics || []).map((r) => r.topic_name),
        data.summary?.fastest_topic,
      ].filter(Boolean);
      if (toTranslate.length) await window.I18N.translateTexts(toTranslate);
    }

    const winLblKey = `segCnsWin${win}`;
    const winLbl = t(winLblKey);
    const srvLabelMap = { ALL: "ALL", ARXIV: "arXiv", BIORXIV: "bioRxiv", MEDRXIV: "medRxiv", CHEMRXIV: "ChemRxiv" };
    const srvLbl = srvLabelMap[srv] || srv;
    const preVol = sortBy === "volume";
    $("#trend-preprints-chart-title").textContent = t(preVol ? "cardPreprintTopicsVolTitle" : "cardPreprintTopicsTitle", winLbl, srvLbl);
    const preDescEl = $("#trend-preprints-chart-desc");
    if (preDescEl) preDescEl.textContent = t(preVol ? "cardPreprintTopicsVolDesc" : "cardPreprintTopicsDesc");
    $("#trend-preprints-th-papers").textContent = t("thPreprintCount", winLbl);

    const fSel = $("#trend-preprints-field");
    const curF = state.trendPreprintsFilters.field;
    if (curF && !(data.fields || []).includes(curF)) {
      state.trendPreprintsFilters.field = "";
      return loadPreprintTopicsPanel();
    }
    fSel.innerHTML =
      `<option value="">${esc(t("cnsOptAllFields"))}</option>` +
      (data.fields || []).map((f) => `<option value="${esc(f)}">${esc(window.I18N.dyn(f))}</option>`).join("");
    fSel.value = curF;

    const s = data.summary || {};
    const fastLbl = s.fastest_topic ? window.I18N.dyn(s.fastest_topic) : "—";
    const meta = data.window_meta;
    const spanSub = meta?.prior_start && meta?.period_end
      ? t("kpiGlFastestSub", meta.prior_start, meta.period_end)
      : t("kpiGlFastestSub", winLbl, "Now");

    const kpiBox = $("#trend-preprints-kpis");
    kpiBox.innerHTML = `
      <div class="kpi-card kpi-card-featured">
        <div class="kpi-label"><span>${esc(t("kpiPreGaps"))}</span><span class="kpi-chip">${esc(t("kpiPreGapsTag"))}</span></div>
        <div class="kpi-value" data-count-to="${s.gap_count || 0}" data-count-decimals="0">${fmtNum(s.gap_count || 0)}</div>
        <div class="kpi-sub">${esc(t("kpiPreGapsSub"))}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label"><span>${esc(t("kpiPreSurging"))}</span><span class="kpi-chip chip-blue">${esc(winLbl)}</span></div>
        <div class="kpi-value" data-count-to="${s.total_topics || 0}" data-count-decimals="0">${fmtNum(s.total_topics || 0)}</div>
        <div class="kpi-sub">${esc(t("kpiPreSurgingSub", fmtNum(s.total_recent_preprints || 0)))}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label"><span>${esc(t("kpiPreFastest"))}</span><span class="kpi-chip chip-amber">${s.fastest_momentum_pct !== null && s.fastest_momentum_pct !== undefined ? `${s.fastest_momentum_pct >= 0 ? "+" : ""}${s.fastest_momentum_pct}%` : "—"}</span></div>
        <div class="kpi-value" style="font-size:18px;line-height:1.25;" title="${esc(s.fastest_topic || "")}">${esc(fastLbl)}</div>
        <div class="kpi-sub">${esc(spanSub)}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label"><span>${esc(t("kpiPreCovered"))}</span><span class="kpi-chip chip-sky">${esc(t("kpiGlCoveredTag"))}</span></div>
        <div class="kpi-value">${s.covered_count || 0} / ${s.total_topics || 0}</div>
        <div class="kpi-sub">${esc(t("kpiPreCoveredSub"))}</div>
      </div>
    `;
    animateCounters(kpiBox);

    const useVol = (data.effective_sort || sortBy) === "volume";
    const chartRows = (data.topics || []).filter((r) => useVol || r.share_momentum_pct !== null);
    const top15 = chartRows.slice(0, 15).reverse();
    getChart("chart-trend-preprints").setOption({
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        formatter: (items) => {
          const hit = (Array.isArray(items) ? items : [items]).find((x) => x.value !== null && x.value !== undefined) || items[0];
          const r = hit ? top15[hit.dataIndex] : null;
          if (!r) return "";
          const lbl = window.I18N.dyn(r.topic_name);
          const sub = isZh && lbl !== r.topic_name ? `<br/><span style="color:#6c7d99;font-size:11px;">${esc(r.topic_name)}</span>` : "";
          const momTxt = r.share_momentum_pct !== null ? `${r.share_momentum_pct >= 0 ? "+" : ""}${r.share_momentum_pct}%` : "—";
          return `<strong>${esc(lbl)}</strong>${sub}<br/>
            ${esc(t("thPreprintCount", winLbl))}: <b>${fmtNum(r.active_preprint_count)}</b> (prev: ${fmtNum(r.prev_count)})<br/>
            arXiv: <b>${r.arxiv_count}</b> · bioRxiv: <b>${r.biorxiv_count}</b> · medRxiv: <b>${r.medrxiv_count}</b> · ChemRxiv: <b>${r.chemrxiv_count}</b><br/>
            ${esc(t("thGlobalMomentum"))}: <b>${momTxt}</b> · ${esc(t("thInnPortfolio"))}: <b>${r.innovation_papers}</b> ${esc(t("papersUnit"))}`;
        },
      },
      legend: { bottom: 0, itemWidth: 14, itemHeight: 10, itemGap: 18, textStyle: { fontSize: 11.5, color: "#475874" } },
      toolbox: toolboxSave(`preprint_hot_topics_${win}_${srv}_${sortBy}`),
      grid: { top: 18, left: 300, right: 68, bottom: 78 },
      xAxis: {
        type: "value",
        ...xAxisTitle(useVol ? t("axisPreprintPapers") : t("axisPreprintMomentumPct"), 28),
        splitLine: { lineStyle: { color: "#EEF3FA" } },
        axisLabel: { formatter: useVol ? "{value}" : "{value}%", color: "#6C7D99" },
      },
      yAxis: {
        type: "category",
        data: top15.map((r) => window.I18N.dyn(r.topic_name)),
        axisLabel: { fontSize: 11, color: "#1A2332", width: 280, overflow: "truncate" },
        axisLine: { lineStyle: { color: "#D6E2F5" } },
      },
      series: [
        {
          name: t("legendGap0"),
          type: "bar",
          stack: "cov",
          barMaxWidth: 20,
          itemStyle: { color: "#D97706", borderRadius: [0, 6, 6, 0] },
          label: {
            show: true,
            position: "right",
            fontSize: 11,
            fontWeight: 700,
            color: PALETTE.navy,
            formatter: (p) => (p.value === null || p.value === undefined ? "" : useVol ? fmtNum(p.value) : `${p.value >= 0 ? "+" : ""}${p.value}%`),
          },
          data: top15.map((r) => (r.innovation_papers === 0 ? (useVol ? r.active_preprint_count : r.share_momentum_pct) : null)),
        },
        {
          name: t("legendCovered1p"),
          type: "bar",
          stack: "cov",
          barMaxWidth: 20,
          itemStyle: { color: PALETTE.primary, borderRadius: [0, 6, 6, 0] },
          label: {
            show: true,
            position: "right",
            fontSize: 11,
            fontWeight: 700,
            color: PALETTE.navy,
            formatter: (p) => (p.value === null || p.value === undefined ? "" : useVol ? fmtNum(p.value) : `${p.value >= 0 ? "+" : ""}${p.value}%`),
          },
          data: top15.map((r) => (r.innovation_papers > 0 ? (useVol ? r.active_preprint_count : r.share_momentum_pct) : null)),
        },
      ],
    }, true);

    renderPreprintTopicsTable(data);
  }

  function renderPreprintTopicsTable(data) {
    const win = state.trendPreprintsFilters.window || "30d";
    const isZh = window.I18N.lang === "zh";
    const tbody = $("#table-trend-preprints tbody");
    const pRows = data?.topics || [];
    const { page, slice } = paginateSlice(
      pRows,
      state.trendPreprintsFilters.page,
      state.trendPreprintsFilters.pageSize,
      "#trend-preprints-prev",
      "#trend-preprints-page-info",
      "#trend-preprints-next"
    );
    state.trendPreprintsFilters.page = page;
    if (!slice.length) {
      const msg = !(data?.available_windows || []).includes(win) ? t("emptyCnsWindowResync") : t("promoNoData");
      tbody.innerHTML = `<tr><td colspan="7" style="text-align:center;color:#6c7d99;padding:28px;">${esc(msg)}</td></tr>`;
      return;
    }
    tbody.innerHTML = slice
      .map((r) => {
        const momHtml =
          r.share_momentum_pct === null
            ? `<span style="color:#94a3b8">—</span>`
            : `<span class="kpi-chip ${r.share_momentum_pct >= 0 ? "chip-blue" : "chip-rose"}">${r.share_momentum_pct >= 0 ? "+" : ""}${r.share_momentum_pct}%</span>`;
        const tLabel = window.I18N.dyn(r.topic_name);
        const showEnSub = isZh && tLabel !== r.topic_name;
        const jTags = (r.innovation_journals || [])
          .slice(0, 3)
          .map((jc) => `<span class="journal-badge ${jc === "XINN" ? "flagship" : ""}" style="font-size:10px;padding:1px 5px;margin-right:3px;">${esc(jc)}</span>`)
          .join("");
        const extraJ = (r.innovation_journals || []).length > 3 ? `<span class="tag">+${r.innovation_journals.length - 3}</span>` : "";
        return `
          <tr class="clickable topic-author-row" tabindex="0" data-topic-id="${esc(r.topic_id || "")}" data-topic-name="${esc(r.topic_name || "")}" data-field-name="${esc(r.field_name || "")}" data-scope="preprints" title="${esc(t("rowClickTopicAuthors", tLabel))}">
            <td>
              <strong class="topic-name-cell">${esc(tLabel)}</strong>
              ${showEnSub ? `<div class="pub-zh">${esc(r.topic_name)}</div>` : ""}
            </td>
            <td><span class="tag">${esc(window.I18N.dyn(r.field_name))}</span></td>
            <td class="num"><strong>${fmtNum(r.active_preprint_count)}</strong></td>
            <td class="num">${momHtml}</td>
            <td class="num" style="color:var(--text-secondary);font-size:12px;">${r.arxiv_count} / ${r.biorxiv_count} / ${r.medrxiv_count} / ${r.chemrxiv_count}</td>
            <td class="num"><strong>${fmtNum(r.innovation_papers)}</strong> ${jTags}${extraJ}</td>
            <td><div class="signal-cell-inner"><span class="tag tag-signal-${esc(r.signal)}">${esc(cnsSignalLabel(r.signal))}</span><span class="row-chevron" aria-hidden="true">›</span></div></td>
          </tr>
        `;
      })
      .join("");
  }

  function renderGlobalTrendLinesChart(data) {
    const tl = data?.trend_lines || { months: [], series: [] };
    const isCounts = state.trendGlobalFilters.lineMode === "counts";
    renderTopicTrendLinesChart("chart-trend-global-lines", tl.months || [], tl.series || [], {
      valueKey: isCounts ? "counts" : "shares",
      xAxisName: t("axisMonth"),
      yAxisName: isCounts ? t("axisLineMonthlyPapers") : t("axisLineSharePct"),
      filename: `global_science_12m_trajectory_${state.trendGlobalFilters.lineMode}`,
      valueFormatter: (v) => (isCounts ? fmtNum(v) : `${Number(v).toFixed(3)}%`),
      emptyText: data?.topics?.length || state.trendGlobalFilters.field ? t("emptyTrendLinesFilter") : t("emptyTrendLines"),
    });
  }

  async function loadGlobalHotTopicsPanel() {
    const win = state.trendGlobalFilters.window || "6m";
    const sortBy = state.trendGlobalFilters.sortBy || "momentum";
    const p = new URLSearchParams({
      window: win,
      sort_by: sortBy,
      only_gaps: String(state.trendGlobalFilters.onlyGaps),
    });
    if (state.trendGlobalFilters.field) p.set("field", state.trendGlobalFilters.field);

    const data = await apiGet("/api/cns/global-topics", p);
    state.trendGlobalFilters.data = data;
    state.trendGlobalFilters.page = 1;
    const isZh = window.I18N.lang === "zh";
    if (isZh) {
      const toTranslate = [
        ...(data.fields || []),
        ...(data.topics || []).map((r) => r.topic_name),
        ...(data.trend_lines?.series || []).map((r) => r.topic_name),
        data.summary?.fastest_topic,
      ].filter(Boolean);
      if (toTranslate.length) await window.I18N.translateTexts(toTranslate);
    }

    const winLblKey = `segCnsWin${win.charAt(0).toUpperCase()}${win.slice(1)}`;
    const winLbl = t(winLblKey);
    const glVol = sortBy === "volume";
    $("#trend-global-chart-title").textContent = t(glVol ? "cardGlobalTopicsVolTitle" : "cardGlobalTopicsTitle", winLbl);
    const glDescEl = $("#trend-global-chart-desc");
    if (glDescEl) glDescEl.textContent = t(glVol ? "cardGlobalTopicsVolDesc" : "cardGlobalTopicsDesc");
    $("#trend-global-th-papers").textContent = t("thGlobalPapers", winLbl);

    const fSel = $("#trend-global-field");
    const curF = state.trendGlobalFilters.field;
    if (curF && !(data.fields || []).includes(curF)) {
      state.trendGlobalFilters.field = "";
      return loadGlobalHotTopicsPanel();
    }
    fSel.innerHTML =
      `<option value="">${esc(t("cnsOptAllFields"))}</option>` +
      (data.fields || []).map((f) => `<option value="${esc(f)}">${esc(window.I18N.dyn(f))}</option>`).join("");
    fSel.value = curF;

    const s = data.summary || {};
    const fastLbl = s.fastest_topic ? window.I18N.dyn(s.fastest_topic) : "—";
    const meta = data.window_meta;
    const spanSub = meta?.prior_start && meta?.period_end
      ? t("kpiGlFastestSub", meta.prior_start, meta.period_end)
      : t("kpiGlFastestSub", winLbl, "Now");

    const kpiBox = $("#trend-global-kpis");
    kpiBox.innerHTML = `
      <div class="kpi-card kpi-card-featured">
        <div class="kpi-label"><span>${esc(t("kpiGlGaps"))}</span><span class="kpi-chip">${esc(t("kpiGlGapsTag"))}</span></div>
        <div class="kpi-value" data-count-to="${s.gap_count || 0}" data-count-decimals="0">${fmtNum(s.gap_count || 0)}</div>
        <div class="kpi-sub">${esc(t("kpiGlGapsSub"))}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label"><span>${esc(t("kpiGlSurging"))}</span><span class="kpi-chip chip-blue">${esc(winLbl)}</span></div>
        <div class="kpi-value" data-count-to="${s.total_topics || 0}" data-count-decimals="0">${fmtNum(s.total_topics || 0)}</div>
        <div class="kpi-sub">${esc(t("kpiGlSurgingSub", fmtNum(s.total_recent_global || 0)))}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label"><span>${esc(t("kpiGlFastest"))}</span><span class="kpi-chip chip-amber">${s.fastest_momentum_pct !== null && s.fastest_momentum_pct !== undefined ? `${s.fastest_momentum_pct >= 0 ? "+" : ""}${s.fastest_momentum_pct}%` : "—"}</span></div>
        <div class="kpi-value" style="font-size:18px;line-height:1.25;" title="${esc(s.fastest_topic || "")}">${esc(fastLbl)}</div>
        <div class="kpi-sub">${esc(spanSub)}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label"><span>${esc(t("kpiGlCovered"))}</span><span class="kpi-chip chip-sky">${esc(t("kpiGlCoveredTag"))}</span></div>
        <div class="kpi-value">${s.covered_count || 0} / ${s.total_topics || 0}</div>
        <div class="kpi-sub">${esc(t("kpiGlCoveredSub"))}</div>
      </div>
    `;
    animateCounters(kpiBox);

    const useVol = sortBy === "volume";
    const chartRows = (data.topics || []).filter((r) => useVol || r.share_momentum_pct !== null);
    const top15 = chartRows.slice(0, 15).reverse();
    getChart("chart-trend-global").setOption({
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        formatter: (items) => {
          const hit = (Array.isArray(items) ? items : [items]).find((x) => x.value !== null && x.value !== undefined) || items[0];
          const r = hit ? top15[hit.dataIndex] : null;
          if (!r) return "";
          const lbl = window.I18N.dyn(r.topic_name);
          const sub = isZh && lbl !== r.topic_name ? `<br/><span style="color:#6c7d99;font-size:11px;">${esc(r.topic_name)}</span>` : "";
          const momTxt = r.share_momentum_pct !== null ? `${r.share_momentum_pct >= 0 ? "+" : ""}${r.share_momentum_pct}%` : "—";
          return `<strong>${esc(lbl)}</strong>${sub}<br/>
            ${esc(t("thGlobalPapers", winLbl))}: <b>${fmtNum(r.recent_count)}</b> (prev: ${fmtNum(r.prev_count)})<br/>
            ${esc(t("thGlobalMomentum"))}: <b>${momTxt}</b> · ${esc(t("thGlobalShare"))}: <b>${r.recent_share_pct}%</b><br/>
            ${esc(t("thInnPortfolio"))}: <b>${r.innovation_papers}</b> ${esc(t("papersUnit"))}`;
        },
      },
      legend: { bottom: 0, itemWidth: 14, itemHeight: 10, itemGap: 18, textStyle: { fontSize: 11.5, color: "#475874" } },
      toolbox: toolboxSave(`global_science_hot_topics_${win}_${sortBy}`),
      grid: { top: 18, left: 300, right: 68, bottom: 78 },
      xAxis: {
        type: "value",
        ...xAxisTitle(useVol ? t("axisGlobalPapers") : t("axisGlobalMomentumPct"), 28),
        splitLine: { lineStyle: { color: "#EEF3FA" } },
        axisLabel: { formatter: useVol ? "{value}" : "{value}%", color: "#6C7D99" },
      },
      yAxis: {
        type: "category",
        data: top15.map((r) => window.I18N.dyn(r.topic_name)),
        axisLabel: { fontSize: 11, color: "#1A2332", width: 280, overflow: "truncate" },
        axisLine: { lineStyle: { color: "#D6E2F5" } },
      },
      series: [
        {
          name: t("legendGap0"),
          type: "bar",
          stack: "cov",
          barMaxWidth: 20,
          itemStyle: { color: "#D97706", borderRadius: [0, 6, 6, 0] },
          label: {
            show: true,
            position: "right",
            fontSize: 11,
            fontWeight: 700,
            color: PALETTE.navy,
            formatter: (p) => (p.value === null || p.value === undefined ? "" : useVol ? fmtNum(p.value) : `${p.value >= 0 ? "+" : ""}${p.value}%`),
          },
          data: top15.map((r) => (r.innovation_papers === 0 ? (useVol ? r.recent_count : r.share_momentum_pct) : null)),
        },
        {
          name: t("legendCovered1p"),
          type: "bar",
          stack: "cov",
          barMaxWidth: 20,
          itemStyle: { color: PALETTE.primary, borderRadius: [0, 6, 6, 0] },
          label: {
            show: true,
            position: "right",
            fontSize: 11,
            fontWeight: 700,
            color: PALETTE.navy,
            formatter: (p) => (p.value === null || p.value === undefined ? "" : useVol ? fmtNum(p.value) : `${p.value >= 0 ? "+" : ""}${p.value}%`),
          },
          data: top15.map((r) => (r.innovation_papers > 0 ? (useVol ? r.recent_count : r.share_momentum_pct) : null)),
        },
      ],
    }, true);

    renderGlobalTrendLinesChart(data);
    renderGlobalTopicsTable(data);
  }

  function renderGlobalTopicsTable(data) {
    const win = state.trendGlobalFilters.window || "6m";
    const isZh = window.I18N.lang === "zh";
    const tbody = $("#table-trend-global tbody");
    const gRows = data?.topics || [];
    const { page, slice } = paginateSlice(
      gRows,
      state.trendGlobalFilters.page,
      state.trendGlobalFilters.pageSize,
      "#trend-global-prev",
      "#trend-global-page-info",
      "#trend-global-next"
    );
    state.trendGlobalFilters.page = page;
    if (!slice.length) {
      const msg = !(data?.available_windows || []).includes(win) ? t("emptyCnsWindowResync") : t("promoNoData");
      tbody.innerHTML = `<tr><td colspan="7" style="text-align:center;color:#6c7d99;padding:28px;">${esc(msg)}</td></tr>`;
      return;
    }
    tbody.innerHTML = slice
      .map((r) => {
        const momHtml =
          r.share_momentum_pct === null
            ? `<span style="color:#94a3b8">—</span>`
            : `<span class="kpi-chip ${r.share_momentum_pct >= 0 ? "chip-blue" : "chip-rose"}">${r.share_momentum_pct >= 0 ? "+" : ""}${r.share_momentum_pct}%</span>`;
        const tLabel = window.I18N.dyn(r.topic_name);
        const showEnSub = isZh && tLabel !== r.topic_name;
        const jTags = (r.innovation_journals || [])
          .slice(0, 3)
          .map((jc) => `<span class="journal-badge ${jc === "XINN" ? "flagship" : ""}" style="font-size:10px;padding:1px 5px;margin-right:3px;">${esc(jc)}</span>`)
          .join("");
        const extraJ = (r.innovation_journals || []).length > 3 ? `<span class="tag">+${r.innovation_journals.length - 3}</span>` : "";
        return `
          <tr class="clickable topic-author-row" tabindex="0" data-topic-id="${esc(r.topic_id || "")}" data-topic-name="${esc(r.topic_name || "")}" data-field-name="${esc(r.field_name || "")}" data-scope="global" title="${esc(t("rowClickTopicAuthors", tLabel))}">
            <td>
              <strong class="topic-name-cell">${esc(tLabel)}</strong>
              ${showEnSub ? `<div class="pub-zh">${esc(r.topic_name)}</div>` : ""}
            </td>
            <td><span class="tag">${esc(window.I18N.dyn(r.field_name))}</span></td>
            <td class="num"><strong>${fmtNum(r.recent_count)}</strong></td>
            <td class="num">${momHtml}</td>
            <td class="num">${r.recent_share_pct}%</td>
            <td class="num"><strong>${fmtNum(r.innovation_papers)}</strong> ${jTags}${extraJ}</td>
            <td><div class="signal-cell-inner"><span class="tag tag-signal-${esc(r.signal)}">${esc(cnsSignalLabel(r.signal))}</span><span class="row-chevron" aria-hidden="true">›</span></div></td>
          </tr>
        `;
      })
      .join("");
  }

  // ==================== VIEW 12: CNS -> TOP PAPERS WATCHLIST ====================
  async function loadCnsTopPapersPanel() {
    const win = state.cnsPaperState.window || "6m";
    const p = new URLSearchParams({
      window: win,
      journal: state.cnsPaperState.journal,
      page: String(state.cnsPaperState.page),
      page_size: String(state.cnsPaperState.pageSize),
    });
    if (state.cnsPaperState.q) p.set("q", state.cnsPaperState.q);
    if (state.cnsPaperState.year) p.set("year", state.cnsPaperState.year);
    if (state.cnsPaperState.field) p.set("field", state.cnsPaperState.field);

    const data = await apiGet("/api/cns/top-papers", p);
    const isZh = window.I18N.lang === "zh";
    if (isZh) {
      const toTranslate = [
        ...(data.fields || []),
        ...(data.items || []).map((r) => r.title),
        ...(data.items || []).map((r) => r.topic_name),
      ].filter(Boolean);
      if (toTranslate.length) await window.I18N.translateTexts(toTranslate);
    }

    const yrSel = $("#cns-paper-year");
    const curYr = state.cnsPaperState.year;
    yrSel.innerHTML =
      `<option value="">${esc(t("cnsOptAllYears"))}</option>` +
      (data.years || []).map((y) => `<option value="${y}">${y}</option>`).join("");
    yrSel.value = curYr;

    const fSel = $("#cns-paper-field");
    const curF = state.cnsPaperState.field;
    fSel.innerHTML =
      `<option value="">${esc(t("cnsOptAllFields"))}</option>` +
      (data.fields || []).map((f) => `<option value="${esc(f)}">${esc(window.I18N.dyn(f))}</option>`).join("");
    fSel.value = curF;

    const meta = data.window_meta;
    const ytdYr = data.ytd_year || new Date().getFullYear();
    const spanLabel = meta?.period_start && meta?.period_end
      ? `${meta.period_start} – ${meta.period_end}`
      : t(`segCnsWin${win.charAt(0).toUpperCase()}${win.slice(1)}`);
    $("#th-cns-paper-ytd").textContent = t("thYtdCites", ytdYr);
    $("#cns-paper-count-label").textContent = t("cnsShowingWindow", data.items.length, fmtNum(data.total), spanLabel);
    $("#cns-paper-page-info").textContent = t("pageInfo", data.page, data.pages);
    $("#cns-paper-prev").disabled = data.page <= 1;
    $("#cns-paper-next").disabled = data.page >= data.pages;

    const tbody = $("#table-cns-papers tbody");
    if (!data.items.length) {
      const needsSync = !(data.available_windows || []).includes(win);
      tbody.innerHTML = `<tr><td colspan="7" style="text-align:center;color:#6c7d99;padding:28px;">${esc(needsSync ? t("emptyCnsWindowResync") : t("emptyCnsPapers"))}</td></tr>`;
      return;
    }

    tbody.innerHTML = data.items
      .map((r) => {
        const regTags = (r.countries || [])
          .slice(0, 3)
          .map((c) => `<span class="tag">${esc(isZh ? c.name_zh : c.code)}</span>`)
          .join("");
        const extra = (r.countries || []).length > 3 ? `<span class="tag">+${r.countries.length - 3}</span>` : "";
        const insts = (r.institutions || []).slice(0, 2).join(" · ");
        const zhTitle = isZh && window.I18N.dyn(r.title) !== r.title ? window.I18N.dyn(r.title) : "";
        const topicLabel = r.topic_name ? window.I18N.dyn(r.topic_name) : "";
        return `
          <tr>
            <td class="num" style="color:#6c7d99;font-weight:700;">${r.rank}</td>
            <td style="white-space:nowrap"><span class="journal-badge ${cnsBadgeClass(r.journal_code)}">${esc(r.journal_name)}</span></td>
            <td style="white-space:nowrap">${esc(r.publication_date || r.publication_year || "—")}</td>
            <td>
              <div class="pub-title">
                ${r.doi_url ? `<a href="${esc(r.doi_url)}" target="_blank" rel="noopener">${esc(r.title)}</a>` : esc(r.title)}
              </div>
              ${zhTitle ? `<div class="pub-zh" style="margin-bottom:3px;color:var(--text-secondary);">${esc(zhTitle)}</div>` : ""}
              <div class="pub-zh">
                ${topicLabel ? `<span class="tag tag-info">${esc(topicLabel)}</span>` : ""}
                ${insts ? ` <span class="pub-inst" style="display:inline;margin-left:6px;">${esc(insts)}</span>` : ""}
              </div>
            </td>
            <td><div class="tag-list">${regTags}${extra || (!regTags ? "—" : "")}</div></td>
            <td class="num"><span class="cite-count-pill soft">${fmtNum(r.cites_ytd)}</span></td>
            <td class="num"><span class="cite-count-pill ${r.cited_by_count >= 500 ? "high" : ""}">${fmtNum(r.cited_by_count)}</span></td>
          </tr>
        `;
      })
      .join("");
  }

  // ==================== VIEW 13: THE INNOVATION -> WEEKLY BRIEF ====================
  async function loadWeeklyBriefPanel() {
    const data = await apiGet("/api/dashboard/weekly-brief", new URLSearchParams({ window: "7d" }));
    const isZh = window.I18N.lang === "zh";
    if (isZh) {
      const toTranslate = [
        ...(data.global_gaps || []).map((g) => g.topic_name),
        ...(data.global_gaps || []).map((g) => g.field_name),
        ...(data.cns_breakthroughs || []).map((c) => c.title),
        ...(data.cns_breakthroughs || []).map((c) => c.topic_name),
        ...(data.cns_breakthroughs || []).map((c) => c.field_name),
        ...(data.rising_papers || []).filter((p) => !p.chinese_title).map((p) => p.title),
      ].filter(Boolean);
      if (toTranslate.length) await window.I18N.translateTexts(toTranslate);
    }

    const fr = data.freshness || {};
    const s = data.summary || {};
    const rp = data.report_period || {};
    state.weeklyBrief.weekCode = rp.week_code || "";
    const periodText =
      rp.iso_year && rp.iso_week && rp.start_date && rp.end_date
        ? t("wbPeriodLabel", rp.iso_year, rp.iso_week, rp.start_date, rp.end_date)
        : "";
    const citSynced = fr.citations_last_synced ? formatLocalSyncTime(fr.citations_last_synced) : "—";
    const cnsSynced = fr.cns_last_synced ? formatLocalSyncTime(fr.cns_last_synced) : "—";
    const metaTop = periodText
      ? `${periodText} · ${t("wbMetaGenerated", data.generated_at || "")}`
      : t("wbMetaGenerated", data.generated_at || "");
    $("#wb-masthead-meta").innerHTML = `
      <div><strong>${esc(metaTop)}</strong></div>
      <div>${esc(t("wbMetaSyncs", citSynced, cnsSynced))}</div>
    `;

    const rMeta = data.rising_window_meta || {};
    const isWeeklyReady = rMeta.mode === "weekly_citing_works";
    $("#wb-status-note").textContent =
      isWeeklyReady && rMeta.period_start && rMeta.period_end
        ? t("wbStatusWeeklyLive", rMeta.period_start, rMeta.period_end, fmtNum(s.new_citations_total || 0), fmtNum(s.spiking_papers || 0))
        : t("wbStatusWeeklyPending");

    // 1. Most Cited Innovation Papers (Last 14 Days)
    $("#wb-sec-spikes-desc").textContent =
      isWeeklyReady && rMeta.period_start && rMeta.period_end
        ? t("wbSecSpikesDescSpan", rMeta.period_start, rMeta.period_end)
        : t("wbSecSpikesDesc");
    const spBody = $("#table-wb-spikes tbody");
    const spikes = data.rising_papers || [];
    spBody.innerHTML = spikes.length
      ? spikes
          .map((r) => {
            const deltaTxt = `+${fmtNum(r.cites_window ?? r.cites_14d ?? r.cites_7d ?? 0)}`;
            const zhTitle = r.chinese_title || (isZh && window.I18N.dyn(r.title) !== r.title ? window.I18N.dyn(r.title) : "");
            return `
              <tr>
                <td class="num">${r.rank}</td>
                <td><span class="journal-badge ${r.journal_code === "XINN" ? "flagship" : ""}">${esc(r.journal_code)}</span></td>
                <td>
                  <div class="pub-title">${r.doi_url ? `<a href="${esc(r.doi_url)}" target="_blank" rel="noopener">${esc(r.title)}</a>` : esc(r.title)}</div>
                  ${zhTitle ? `<div class="pub-zh">${esc(zhTitle)}</div>` : ""}
                </td>
                <td><span class="tag">${esc(r.category || "Article")}</span></td>
                <td class="num"><span class="spike-delta-pill">${esc(deltaTxt)}</span></td>
                <td class="num"><strong>${fmtNum(r.cited_by_count)}</strong></td>
              </tr>
            `;
          })
          .join("")
      : `<tr><td colspan="6" style="text-align:center;color:#6c7d99;padding:18px;">${esc(isWeeklyReady ? t("wbEmptySpikes") : t("wbEmptySpikesSync"))}</td></tr>`;

    // 2. Surging Global Gaps (7d)
    const gMeta = data.global_window_meta;
    $("#wb-sec-gaps-desc").textContent =
      gMeta?.period_start && gMeta?.period_end
        ? t("wbSecGapsDescSpan", gMeta.period_start, gMeta.period_end)
        : t("wbSecGapsDesc");
    const gBody = $("#table-wb-gaps tbody");
    const gaps = data.global_gaps || [];
    gBody.innerHTML = gaps.length
      ? gaps
          .map((g) => {
            const lbl = window.I18N.dyn(g.topic_name);
            const showEn = isZh && lbl !== g.topic_name;
            const mom = g.share_momentum_pct !== null && g.share_momentum_pct !== undefined
              ? `<span class="kpi-chip ${g.share_momentum_pct >= 0 ? "chip-blue" : "chip-rose"}">${g.share_momentum_pct >= 0 ? "+" : ""}${g.share_momentum_pct}%</span>`
              : "—";
            return `
              <tr>
                <td>
                  <strong>${_topicLinkHtml(g.topic_id, lbl)}</strong>
                  ${showEn ? `<div class="pub-zh">${esc(g.topic_name)}</div>` : ""}
                </td>
                <td><span class="tag">${esc(window.I18N.dyn(g.field_name))}</span></td>
                <td class="num"><strong>${fmtNum(g.recent_count)}</strong></td>
                <td class="num">${mom}</td>
                <td class="num"><strong>${fmtNum(g.innovation_papers)}</strong></td>
                <td><span class="tag tag-signal-${esc(g.signal)}">${esc(cnsSignalLabel(g.signal))}</span></td>
              </tr>
            `;
          })
          .join("")
      : `<tr><td colspan="6" style="text-align:center;color:#6c7d99;padding:18px;">${esc(t("wbEmptyGaps"))}</td></tr>`;

    // 3. New in Cell / Nature / Science (Last 30 Days)
    const cMeta = data.cns_window_meta;
    $("#wb-sec-cns-desc").textContent =
      cMeta?.period_start && cMeta?.period_end
        ? t("wbSecCnsDescSpan", cMeta.period_start, cMeta.period_end)
        : t("wbSecCnsDesc");
    const cBody = $("#table-wb-cns tbody");
    const cnsList = data.cns_breakthroughs || [];
    cBody.innerHTML = cnsList.length
      ? cnsList
          .map((c) => {
            const topicLbl = c.topic_name ? window.I18N.dyn(c.topic_name) : "";
            const insts = (c.institutions || []).slice(0, 2).join(" · ");
            return `
              <tr>
                <td class="num">${c.rank}</td>
                <td style="white-space:nowrap"><span class="journal-badge ${cnsBadgeClass(c.journal_code)}">${esc(c.journal_name)}</span></td>
                <td style="white-space:nowrap">${esc(c.publication_date || c.publication_year || "—")}</td>
                <td>
                  <div class="pub-title">${c.doi_url ? `<a href="${esc(c.doi_url)}" target="_blank" rel="noopener">${esc(c.title)}</a>` : esc(c.title)}</div>
                  <div class="pub-zh">${topicLbl ? `<span class="tag tag-info">${esc(topicLbl)}</span>` : ""} ${esc(insts)}</div>
                </td>
                <td><span class="tag">${esc(window.I18N.dyn(c.field_name || "Multidisciplinary"))}</span></td>
              </tr>
            `;
          })
          .join("")
      : `<tr><td colspan="5" style="text-align:center;color:#6c7d99;padding:18px;">${esc(t("wbEmptyCns"))}</td></tr>`;

    // 4. Editorial & WeChat Queue: summary line on screen + full lists rendered for PDF print
    const pendList = data.wechat_pending_queue || [];
    const recentUnpromList = data.wechat_recent_unpromoted || [];
    const pendN = s.wechat_pending_count ?? pendList.length;
    $("#wb-wechat-line").innerHTML = t(
      "wbWechatLine",
      `<strong>${fmtNum(pendN)}</strong>`,
      `<strong>${fmtNum(s.wechat_recent_unpromoted_count ?? recentUnpromList.length)}</strong>`,
      pendN
    );

    const renderWbWechatRows = (items, emptyKey) =>
      items.length
        ? items
            .map(
              (r) => `
              <tr>
                <td><span class="journal-badge ${r.journal_code === "XINN" ? "flagship" : ""}">${esc(r.journal_code)}</span></td>
                <td style="white-space:nowrap">Vol ${r.volume} Iss ${r.issue}</td>
                <td style="white-space:nowrap">${esc(r.issue_date || "—")}</td>
                <td><span class="tag">${esc(r.category)}</span></td>
                <td>
                  <div class="pub-title">${r.doi_url ? `<a href="${esc(r.doi_url)}" target="_blank" rel="noopener">${esc(r.title)}</a>` : esc(r.title)}</div>
                  ${r.chinese_title ? `<div class="pub-zh">${esc(r.chinese_title)}</div>` : ""}
                </td>
                <td><span class="tag tag-${esc(r.wechat_status)}">${esc(r.wechat_raw || r.wechat_status)}</span></td>
              </tr>`
            )
            .join("")
        : `<tr><td colspan="6" style="text-align:center;color:#6c7d99;padding:14px;">${esc(t(emptyKey))}</td></tr>`;

    $("#wb-print-pending-title").textContent = t("wbSubPending", pendList.length);
    $("#table-wb-wechat-pending tbody").innerHTML = renderWbWechatRows(pendList, "wbEmptyPending");
    $("#wb-print-unpromoted-title").textContent = t("wbSubUnpromoted", recentUnpromList.length);
    $("#table-wb-wechat-unpromoted tbody").innerHTML = renderWbWechatRows(recentUnpromList, "wbEmptyUnpromoted");
  }

  // Shared helpers for feature modules that render inside a dashboard view (e.g. js/promotion.js)
  window.DashboardKit = {
    PALETTE,
    isSyncStale,
    t,
    esc,
    fmtNum,
    fmtPct,
    setSortHeaders,
    apiGet,
    buildFilterParams,
    getChart,
    toolboxSave,
    xAxisTitle,
    animateCounters,
    isActiveView: (view) => state.activeView === view,
    markDirty: (views) => (views || []).forEach((v) => state.dirtyViews.add(v)),
    rerender: () => renderActiveView(),
  };

  document.addEventListener("DOMContentLoaded", init);
})();
