/* The Innovation — AI Detection module (Editorial Integrity). Talks to /api/ai-detection; mounted by app.js as the
   "ai-detection" view. Output is a triage signal for editors, never a verdict on authorship. */

(() => {
  "use strict";

  const API = "/api/ai-detection";

  window.I18N.extend({
    en: {
      navSectionIntegrity: "EDITORIAL INTEGRITY",
      pillarAiDetection: "AI Detection",
      aidTitle: "AI Detection",
      aidSubtitle: "Screens manuscripts for AI-generated text and citation problems. A triage signal for editors, never a verdict.",
      aidKpiAnalysed: "Manuscripts Analysed",
      aidKpiAnalysedSub: (n) => (n ? `${n} in progress` : "All analyses complete"),
      aidKpiElevated: "Elevated",
      aidKpiModerate: "Moderate",
      aidKpiShareSub: (pct) => `${pct} of analysed manuscripts`,
      aidKpiCitations: "Citation Flags",
      aidKpiCitationsSub: "2 or more references point to a different or non-existent work",
      aidTipAnalysed: "Manuscripts that finished analysis. Each is scored section by section against human papers from the same section type.",
      aidTipElevated: "At least one section scored above the Elevated threshold, set so that about 1% of human-written papers reach it. Review recommended.",
      aidTipModerate: "Highest section between the Moderate and Elevated thresholds (about 5% of human-written papers reach Moderate or higher).",
      aidTipCitations: "Raised separately from the writing-style score when 2 or more references fail verification against CrossRef, OpenAlex and Semantic Scholar.",
      aidNewTitle: "New Analysis",
      aidNewDesc: "Upload a manuscript (PDF, LaTeX or plain text) or paste its text",
      aidModeFile: "Upload File",
      aidModeText: "Paste Text",
      aidDropTitle: "Drop a manuscript here or click to browse",
      aidDropHint: ".pdf · .tex · .txt — scanned PDFs need OCR first",
      aidPastePlaceholder: "Paste the manuscript text here...",
      aidDiscipline: "Discipline (optional)",
      aidDisciplinePh: "e.g. ecology",
      aidDoi: "DOI (optional)",
      aidAnalyse: "Analyse Manuscript",
      aidUploading: "Uploading...",
      aidNeedInput: "Choose a file or paste some text first.",
      aidHealthTitle: "Detection Engine",
      aidHealthDesc: "Detectors loaded on this server and the calibration in use",
      aidHealthProfile: (p, d, n) => `Profile ${p} · ${d} · ${n} threads`,
      aidHealthBaseline: (v) => `Calibrated baseline ${v}`,
      aidHealthProvisional: "No calibrated baseline: provisional thresholds in use",
      aidHealthError: "Detection engine unavailable",
      aidDetectorOff: "unavailable",
      aidQueueTitle: "Triage Queue",
      aidQueueDesc: "Highest-risk manuscripts first. Click a row to open its report.",
      aidFilterAll: "All",
      aidFilterElevated: "Elevated",
      aidFilterModerate: "Moderate",
      aidFilterLow: "Low",
      aidFilterCitation: "Citation Flag",
      thAidManuscript: "Manuscript",
      thAidSubmitted: "Submitted",
      thAidBand: "Band",
      thAidScore: "Highest Score",
      thAidHighShare: "Elevated Text",
      thAidRefs: "References",
      aidQueueEmpty: "No analyses yet. Upload a manuscript to start.",
      aidQueueEmptyFilter: "No analyses match this filter.",
      aidPageInfo: (p, n, total) => `Page ${p} of ${n} · ${total} analyses`,
      aidPastedText: "Pasted text",
      aidBandLow: "Low",
      aidBandModerate: "Moderate",
      aidBandElevated: "Elevated",
      aidNotScored: "Not scored",
      aidTooShort: "Too short",
      aidStatusQueued: "Queued",
      aidStatusRunning: "Analysing",
      aidStatusFailed: "Failed",
      aidStatusDone: "Done",
      aidBack: "← Back to queue",
      aidCaveat: "Indicator only: statistical signals that warrant a human read. Not proof of AI authorship, and never a reason to reject on its own.",
      aidDetailBand: "Highest Section Band",
      aidDetailScore: "Highest Section Score",
      aidDetailHighShare: "Text in Elevated Passages",
      aidDetailWords: "Scored / Total Words",
      aidDetailRefs: "References",
      aidDetailRefsSub: (v, u, m, c) => `${v} verified · ${u} unverified · ${m} mismatch${c ? ` · ${c} unchecked` : ""}`,
      aidCitationFlag: "Citation flag",
      aidMeta: (parser, profile, baseline) => `Parser ${parser} · profile ${profile} · ${baseline}`,
      aidMetaProvisional: "provisional thresholds",
      aidMetaBaseline: (v) => `baseline ${v}`,
      aidHeatmapTitle: "Section Scores",
      aidHeatmapDesc: "Each section is compared with human papers of the same section type. Click a section to jump to it.",
      aidCi: (lo, hi) => `90% range ${lo}–${hi}`,
      aidSingleChunk: "single passage",
      aidWords: (n) => `${n} words`,
      aidDocTitle: "Manuscript Text",
      aidDocDesc: "Shaded passages scored Moderate (amber) or Elevated (rose). Hover a score badge for its detector breakdown.",
      aidLegendModerate: "Moderate passage",
      aidLegendElevated: "Elevated passage",
      aidLegendUnscored: "Not scored (too short)",
      aidChunkTip: (score, band, words) => `Fused score ${score} · ${band} · ${words} words`,
      aidChunkTipUnscored: (words) => `Not scored: ${words} words is too short to judge`,
      aidTextPurged: "Manuscript text was deleted under the retention policy; scores are kept.",
      aidRefsTitle: "Reference Check",
      aidRefsDesc: "Each reference is looked up in CrossRef, OpenAlex and Semantic Scholar",
      aidRefsNote: "Unverified means not found or only partly matching: books, proceedings, websites and non-English sources are often not indexed. Mismatch means the DOI points to a different work, is not registered, or the title exists with different authors and year. The citation flag is separate from the writing-style score.",
      aidRefsNone: "No reference list found.",
      thAidRefStatus: "Status",
      thAidRefText: "Reference",
      aidRefVerified: "Verified",
      aidRefUnverified: "Unverified",
      aidRefMismatch: "Mismatch",
      aidRefUnchecked: "Unchecked",
      aidRefRecord: "Found instead:",
      aidRefUncheckedOld: "Not checked: this analysis was made before reference checking was added, or with lookups switched off. Upload the manuscript again to check its references.",
      aidProgressTitle: (id) => `Analysis #${id}`,
      aidProgressQueued: "Waiting for the worker...",
      aidProgressRunning: "Reading sections, scoring passages and checking references. Long papers with many references take a few minutes.",
      aidFailedTitle: "The analysis could not be completed",
      aidLoadError: "Could not load this analysis.",
      secAbstract: "Abstract",
      secIntroduction: "Introduction",
      secLiteratureReview: "Literature Review",
      secMethods: "Methods",
      secResults: "Results",
      secDiscussion: "Discussion",
      secConclusion: "Conclusion",
      secBody: "Body Text",
      secFrontMatter: "Front Matter",
      secBackMatter: "Back Matter",
      secReferences: "References",
    },
    zh: {
      navSectionIntegrity: "学术诚信",
      pillarAiDetection: "AI 文本检测",
      aidTitle: "AI 文本检测",
      aidSubtitle: "筛查稿件中的 AI 生成文本与引用问题。仅供编辑分诊参考，绝非定论。",
      aidKpiAnalysed: "已分析稿件",
      aidKpiAnalysedSub: (n) => (n ? `${n} 篇分析中` : "全部分析已完成"),
      aidKpiElevated: "高",
      aidKpiModerate: "中",
      aidKpiShareSub: (pct) => `占已分析稿件的 ${pct}`,
      aidKpiCitations: "引用警示",
      aidKpiCitationsSub: "2 条及以上参考文献指向其他或不存在的文献",
      aidTipAnalysed: "已完成分析的稿件。每个章节都与同类型章节的人工撰写论文进行比较评分。",
      aidTipElevated: "至少一个章节超过“高”阈值（约 1% 的人工撰写论文会达到）。建议人工复核。",
      aidTipModerate: "最高章节得分介于“中”与“高”阈值之间（约 5% 的人工撰写论文达到“中”或以上）。",
      aidTipCitations: "与写作风格评分相互独立：当 2 条及以上参考文献无法在 CrossRef、OpenAlex 和 Semantic Scholar 中核实时触发。",
      aidNewTitle: "新建分析",
      aidNewDesc: "上传稿件（PDF、LaTeX 或纯文本）或粘贴全文",
      aidModeFile: "上传文件",
      aidModeText: "粘贴文本",
      aidDropTitle: "将稿件拖到此处，或点击选择文件",
      aidDropHint: ".pdf · .tex · .txt — 扫描版 PDF 需先进行 OCR",
      aidPastePlaceholder: "在此粘贴稿件全文...",
      aidDiscipline: "学科（可选）",
      aidDisciplinePh: "例如：生态学",
      aidDoi: "DOI（可选）",
      aidAnalyse: "开始分析",
      aidUploading: "上传中...",
      aidNeedInput: "请先选择文件或粘贴文本。",
      aidHealthTitle: "检测引擎",
      aidHealthDesc: "本服务器已加载的检测器及当前使用的校准基线",
      aidHealthProfile: (p, d, n) => `配置 ${p} · ${d} · ${n} 线程`,
      aidHealthBaseline: (v) => `已校准基线 ${v}`,
      aidHealthProvisional: "暂无校准基线：使用临时阈值",
      aidHealthError: "检测引擎不可用",
      aidDetectorOff: "不可用",
      aidQueueTitle: "分诊队列",
      aidQueueDesc: "风险最高的稿件排在最前。点击任一行查看报告。",
      aidFilterAll: "全部",
      aidFilterElevated: "高",
      aidFilterModerate: "中",
      aidFilterLow: "低",
      aidFilterCitation: "引用警示",
      thAidManuscript: "稿件",
      thAidSubmitted: "提交时间",
      thAidBand: "等级",
      thAidScore: "最高得分",
      thAidHighShare: "高风险文本占比",
      thAidRefs: "参考文献",
      aidQueueEmpty: "暂无分析记录。上传一篇稿件即可开始。",
      aidQueueEmptyFilter: "没有符合该筛选条件的分析。",
      aidPageInfo: (p, n, total) => `第 ${p} / ${n} 页 · 共 ${total} 条`,
      aidPastedText: "粘贴的文本",
      aidBandLow: "低",
      aidBandModerate: "中",
      aidBandElevated: "高",
      aidNotScored: "未评分",
      aidTooShort: "文本过短",
      aidStatusQueued: "排队中",
      aidStatusRunning: "分析中",
      aidStatusFailed: "失败",
      aidStatusDone: "完成",
      aidBack: "← 返回队列",
      aidCaveat: "仅为参考指标：提示需要人工阅读的统计信号。不能证明由 AI 撰写，也不应单独作为拒稿理由。",
      aidDetailBand: "最高章节等级",
      aidDetailScore: "最高章节得分",
      aidDetailHighShare: "高风险段落占比",
      aidDetailWords: "已评分 / 总词数",
      aidDetailRefs: "参考文献",
      aidDetailRefsSub: (v, u, m, c) => `${v} 已核实 · ${u} 未核实 · ${m} 不匹配${c ? ` · ${c} 未检查` : ""}`,
      aidCitationFlag: "引用警示",
      aidMeta: (parser, profile, baseline) => `解析器 ${parser} · 配置 ${profile} · ${baseline}`,
      aidMetaProvisional: "临时阈值",
      aidMetaBaseline: (v) => `基线 ${v}`,
      aidHeatmapTitle: "章节得分",
      aidHeatmapDesc: "每个章节都与同类型章节的人工撰写论文比较。点击章节可跳转至正文。",
      aidCi: (lo, hi) => `90% 区间 ${lo}–${hi}`,
      aidSingleChunk: "单个段落",
      aidWords: (n) => `${n} 词`,
      aidDocTitle: "稿件正文",
      aidDocDesc: "着色段落的评分为“中”（琥珀色）或“高”（玫红色）。将鼠标悬停在得分标签上可查看各检测器得分。",
      aidLegendModerate: "中风险段落",
      aidLegendElevated: "高风险段落",
      aidLegendUnscored: "未评分（过短）",
      aidChunkTip: (score, band, words) => `综合得分 ${score} · ${band} · ${words} 词`,
      aidChunkTipUnscored: (words) => `未评分：${words} 词过短，无法判断`,
      aidTextPurged: "根据数据保留政策，稿件正文已删除，仅保留评分。",
      aidRefsTitle: "参考文献核查",
      aidRefsDesc: "每条参考文献均在 CrossRef、OpenAlex 和 Semantic Scholar 中检索",
      aidRefsNote: "“未核实”表示未找到或仅部分匹配：图书、会议论文、网站和非英文文献常未被收录。“不匹配”表示 DOI 指向其他文献、DOI 未注册，或题名存在但作者与年份不同。引用警示与写作风格评分相互独立。",
      aidRefsNone: "未找到参考文献列表。",
      thAidRefStatus: "状态",
      thAidRefText: "参考文献",
      aidRefVerified: "已核实",
      aidRefUnverified: "未核实",
      aidRefMismatch: "不匹配",
      aidRefUnchecked: "未检查",
      aidRefRecord: "实际检索到：",
      aidRefUncheckedOld: "未检查：该分析早于参考文献核查功能上线，或当时已关闭检索。请重新上传稿件以核查参考文献。",
      aidProgressTitle: (id) => `分析 #${id}`,
      aidProgressQueued: "等待处理...",
      aidProgressRunning: "正在识别章节、为段落评分并核查参考文献。篇幅较长、参考文献较多的论文需要几分钟。",
      aidFailedTitle: "分析未能完成",
      aidLoadError: "无法加载该分析。",
      secAbstract: "摘要",
      secIntroduction: "引言",
      secLiteratureReview: "文献综述",
      secMethods: "方法",
      secResults: "结果",
      secDiscussion: "讨论",
      secConclusion: "结论",
      secBody: "正文",
      secFrontMatter: "前置信息",
      secBackMatter: "后置信息",
      secReferences: "参考文献",
    },
  });

  const t = (key, ...args) => window.I18N.t(key, ...args);
  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => Array.from(document.querySelectorAll(sel));
  const esc = (v) =>
    v === null || v === undefined
      ? ""
      : String(v).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const fmtScore = (v) => (v === null || v === undefined ? "—" : Number(v).toFixed(2));
  const fmtPct = (v) => (v === null || v === undefined ? "—" : `${(Number(v) * 100).toFixed(1)}%`);
  const fmtNum = (n) => (n === null || n === undefined ? "—" : Number(n).toLocaleString("en-US"));
  const fmtDate = (s) => (s ? String(s).slice(0, 16).replace("T", " ") : "—");

  const SECTION_KEYS = {
    abstract: "secAbstract", introduction: "secIntroduction", literature_review: "secLiteratureReview",
    methods: "secMethods", results: "secResults", discussion: "secDiscussion", conclusion: "secConclusion",
    body: "secBody", front_matter: "secFrontMatter", back_matter: "secBackMatter", references: "secReferences",
  };
  const BAND_KEYS = { low: "aidBandLow", moderate: "aidBandModerate", elevated: "aidBandElevated" };
  const BAND_CHIP = { low: "chip-blue", moderate: "chip-amber", elevated: "chip-rose" };
  const STATUS_KEYS = { queued: "aidStatusQueued", running: "aidStatusRunning", failed: "aidStatusFailed", done: "aidStatusDone" };
  const REF_KEYS = { verified: "aidRefVerified", unverified: "aidRefUnverified", mismatch: "aidRefMismatch", unchecked: "aidRefUnchecked" };
  const REF_ORDER = { mismatch: 0, unverified: 1, unchecked: 2, verified: 3 };
  const UNSCORED_TYPES = new Set(["front_matter", "back_matter", "references"]);

  const st = {
    bound: false,
    mode: "file",
    file: null,
    filter: "",
    page: 1,
    pageSize: 12,
    openId: null,
    refFilter: "",
    detail: null,
    timer: null,
  };

  const sectionName = (s) => t(SECTION_KEYS[s.section_type] || "secBody");
  const bandLabel = (b) => (b ? t(BAND_KEYS[b]) : t("aidNotScored"));
  const bandChip = (b, extra = "") =>
    b ? `<span class="aid-chip ${BAND_CHIP[b]} ${extra}">${esc(bandLabel(b))}</span>` : `<span class="aid-chip aid-chip-muted ${extra}">${esc(t("aidNotScored"))}</span>`;
  const statusChip = (s) =>
    `<span class="aid-chip ${s === "failed" ? "chip-rose" : "aid-chip-muted"}">${s === "running" || s === "queued" ? '<span class="aid-spin"></span>' : ""}${esc(t(STATUS_KEYS[s] || "aidStatusQueued"))}</span>`;
  const isActive = () => Boolean($("#panel-ai-detection")?.classList.contains("active"));
  const dyn = (text) => window.I18N.dyn(text);

  async function api(path, opts) {
    const resp = await fetch(`${API}${path}`, opts);
    const body = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      const detail = body && body.detail;
      throw new Error(typeof detail === "string" ? detail : detail ? JSON.stringify(detail) : resp.statusText);
    }
    return body;
  }

  function stopTimer() {
    if (st.timer) clearTimeout(st.timer);
    st.timer = null;
  }

  function schedule(fn, ms) {
    stopTimer();
    st.timer = setTimeout(() => {
      st.timer = null;
      if (isActive()) fn();
    }, ms);
  }

  // Server-side warnings are English; in Chinese mode run them through the dashboard's cached translator.
  async function translateDynamic(texts) {
    if (window.I18N.lang === "en" || !texts.length) return;
    try {
      await window.I18N.translateTexts(texts);
    } catch (_err) {
      /* keep English */
    }
  }

  // ==================== HOME: KPIs, upload, engine, queue ====================
  async function showHome() {
    st.openId = null;
    st.detail = null;
    $("#aid-home").hidden = false;
    $("#aid-detail").hidden = true;
    await Promise.all([loadKpis(), loadHealth(), loadQueue()]);
  }

  async function count(params) {
    const q = new URLSearchParams({ page_size: "1", ...params });
    try {
      return (await api(`/analyses?${q}`)).total;
    } catch (_err) {
      return null;
    }
  }

  async function loadKpis() {
    const [done, elevated, moderate, flags, queued, running] = await Promise.all([
      count({ status: "done" }), count({ status: "done", band: "elevated" }), count({ status: "done", band: "moderate" }),
      count({ status: "done", citation_flag: "true" }), count({ status: "queued" }), count({ status: "running" }),
    ]);
    const share = (n) => (done ? `${((100 * (n || 0)) / done).toFixed(1)}%` : "—");
    $("#aid-kpis").innerHTML = `
      <div class="kpi-card kpi-card-featured" data-tip="${esc(t("aidTipAnalysed"))}">
        <div class="kpi-label"><span>${esc(t("aidKpiAnalysed"))}<i class="info-dot">i</i></span></div>
        <div class="kpi-value">${fmtNum(done)}</div>
        <div class="kpi-sub">${esc(t("aidKpiAnalysedSub", (queued || 0) + (running || 0)))}</div>
      </div>
      <div class="kpi-card" data-tip="${esc(t("aidTipElevated"))}">
        <div class="kpi-label"><span>${esc(t("aidKpiElevated"))}<i class="info-dot">i</i></span><span class="kpi-chip chip-rose">${esc(share(elevated))}</span></div>
        <div class="kpi-value">${fmtNum(elevated)}</div>
        <div class="kpi-sub">${esc(t("aidKpiShareSub", share(elevated)))}</div>
      </div>
      <div class="kpi-card" data-tip="${esc(t("aidTipModerate"))}">
        <div class="kpi-label"><span>${esc(t("aidKpiModerate"))}<i class="info-dot">i</i></span><span class="kpi-chip chip-amber">${esc(share(moderate))}</span></div>
        <div class="kpi-value">${fmtNum(moderate)}</div>
        <div class="kpi-sub">${esc(t("aidKpiShareSub", share(moderate)))}</div>
      </div>
      <div class="kpi-card" data-tip="${esc(t("aidTipCitations"))}">
        <div class="kpi-label"><span>${esc(t("aidKpiCitations"))}<i class="info-dot">i</i></span><span class="kpi-chip chip-rose">${esc(share(flags))}</span></div>
        <div class="kpi-value">${fmtNum(flags)}</div>
        <div class="kpi-sub">${esc(t("aidKpiCitationsSub"))}</div>
      </div>`;
  }

  async function loadHealth() {
    const el = $("#aid-health");
    try {
      const h = await api("/health/models");
      el.innerHTML = `
        <div class="aid-health-line">${esc(t("aidHealthProfile", h.profile, h.device, h.torch_threads))}</div>
        <ul class="aid-detector-list">
          ${h.detectors
            .map(
              (d) => `<li><span class="aid-dot ${d.available ? "on" : ""}"></span><strong>${esc(d.name)}</strong>
                <span class="aid-muted" title="${esc(d.available ? d.version : d.reason)}">${esc(d.available ? d.version : `${t("aidDetectorOff")}: ${d.reason}`)}</span></li>`,
            )
            .join("")}
        </ul>
        <div class="aid-baseline ${h.calibrated ? "" : "warn"}">${esc(h.calibrated ? t("aidHealthBaseline", h.baseline_version) : t("aidHealthProvisional"))}</div>`;
    } catch (err) {
      el.innerHTML = `<div class="aid-baseline warn">${esc(t("aidHealthError"))}: ${esc(err.message)}</div>`;
    }
  }

  async function loadQueue() {
    const params = new URLSearchParams({ page: String(st.page), page_size: String(st.pageSize) });
    if (st.filter === "citation") params.set("citation_flag", "true");
    else if (st.filter) params.set("band", st.filter);
    const tbody = $("#aid-queue-table tbody");
    let data;
    try {
      data = await api(`/analyses?${params}`);
    } catch (err) {
      tbody.innerHTML = `<tr><td colspan="7" class="aid-empty">${esc(t("aidHealthError"))}: ${esc(err.message)}</td></tr>`;
      return;
    }
    const pages = Math.max(1, Math.ceil(data.total / st.pageSize));
    if (st.page > pages) {
      st.page = pages;
      return loadQueue();
    }
    tbody.innerHTML = data.items.length
      ? data.items
          .map((a) => {
            const done = a.status === "done";
            const cc = a.citation_counts || {};
            const refs = done
              ? `${fmtNum(a.reference_count ?? 0)}${a.citation_flag ? ` <span class="aid-chip chip-rose aid-chip-xs">${esc(t("aidCitationFlag"))}</span>` : cc.mismatch ? ` <span class="aid-muted">· ${cc.mismatch} ${esc(t("aidRefMismatch").toLowerCase())}</span>` : ""}`
              : "—";
            return `<tr class="clickable" data-id="${a.id}">
              <td class="num aid-muted">${a.id}</td>
              <td><div class="aid-file">${esc(a.title || a.filename || t("aidPastedText"))}</div>
                ${a.discipline ? `<div class="aid-muted aid-small">${esc(a.discipline)}</div>` : ""}</td>
              <td class="aid-muted">${esc(fmtDate(a.created_at))}</td>
              <td>${done ? bandChip(a.overall_band) : statusChip(a.status)}</td>
              <td class="num">${done ? fmtScore(a.overall_score) : "—"}</td>
              <td class="num">${done ? fmtPct(a.high_share) : "—"}</td>
              <td class="num">${refs}</td>
            </tr>`;
          })
          .join("")
      : `<tr><td colspan="7" class="aid-empty">${esc(t(st.filter ? "aidQueueEmptyFilter" : "aidQueueEmpty"))}</td></tr>`;
    $("#aid-page-info").textContent = t("aidPageInfo", st.page, pages, fmtNum(data.total));
    $("#aid-prev").disabled = st.page <= 1;
    $("#aid-next").disabled = st.page >= pages;
    // Keep the queue live while anything is still being analysed.
    if (data.items.some((a) => a.status === "queued" || a.status === "running")) {
      schedule(() => Promise.all([loadQueue(), loadKpis()]), 4000);
    }
  }

  function setMode(mode) {
    st.mode = mode;
    $$("#aid-mode-toggle .seg-btn").forEach((b) => b.classList.toggle("active", b.dataset.mode === mode));
    $("#aid-drop").hidden = mode !== "file";
    $("#aid-text").hidden = mode !== "text";
  }

  function setFile(file) {
    st.file = file || null;
    const name = $("#aid-drop-file");
    name.textContent = file ? `${file.name} · ${(file.size / 1024).toFixed(0)} KB` : "";
    name.hidden = !file;
    $("#aid-drop").classList.toggle("has-file", Boolean(file));
  }

  async function submit(ev) {
    ev.preventDefault();
    const msg = $("#aid-form-msg");
    const fd = new FormData();
    if (st.mode === "file" && st.file) fd.append("file", st.file);
    else if (st.mode === "text" && $("#aid-text").value.trim()) fd.append("text", $("#aid-text").value);
    else {
      msg.textContent = t("aidNeedInput");
      msg.classList.add("error");
      return;
    }
    for (const key of ["discipline", "doi"]) {
      const v = $(`#aid-${key}`).value.trim();
      if (v) fd.append(key, v);
    }
    const btn = $("#aid-submit");
    btn.disabled = true;
    msg.classList.remove("error");
    msg.textContent = t("aidUploading");
    try {
      const created = await api("/analyses", { method: "POST", body: fd });
      msg.textContent = "";
      setFile(null);
      $("#aid-file").value = "";
      $("#aid-text").value = "";
      await openAnalysis(created.id);
    } catch (err) {
      msg.textContent = err.message;
      msg.classList.add("error");
    } finally {
      btn.disabled = false;
    }
  }

  // ==================== DETAIL: one analysis ====================
  async function openAnalysis(id) {
    stopTimer();
    st.openId = id;
    st.refFilter = "";
    $("#aid-home").hidden = true;
    $("#aid-detail").hidden = false;
    window.scrollTo({ top: 0, behavior: "smooth" });
    await showDetail(id);
  }

  async function showDetail(id) {
    const root = $("#aid-detail-body");
    let a;
    try {
      a = await api(`/analyses/${id}`);
    } catch (err) {
      root.innerHTML = `<div class="card card-elevated"><div class="aid-banner rose">${esc(t("aidLoadError"))} ${esc(err.message)}</div></div>`;
      return;
    }
    if (st.openId !== id) return;
    if (a.status === "queued" || a.status === "running") {
      root.innerHTML = `
        <div class="card card-elevated aid-progress">
          <div class="aid-progress-head"><span class="aid-spin lg"></span>
            <div><h2 class="card-title">${esc(t("aidProgressTitle", a.id))} · ${esc(a.filename || t("aidPastedText"))}</h2>
            <p class="card-desc">${esc(t(a.status === "queued" ? "aidProgressQueued" : "aidProgressRunning"))}</p></div>
          </div>
          <div class="aid-progress-track"><div class="aid-progress-bar"></div></div>
        </div>`;
      schedule(() => showDetail(id), 2000);
      return;
    }
    if (a.status === "failed") {
      await translateDynamic([a.error_message || ""]);
      root.innerHTML = `
        <div class="card card-elevated">
          <div class="card-header"><div><h2 class="card-title">${esc(a.filename || t("aidPastedText"))}</h2></div>${statusChip("failed")}</div>
          <div class="aid-banner rose"><strong>${esc(t("aidFailedTitle"))}</strong><br />${esc(dyn(a.error_message || ""))}</div>
        </div>`;
      return;
    }
    st.detail = a;
    const warnings = [...(a.warnings || []), ...a.sections.flatMap((s) => s.warnings || [])];
    await translateDynamic(warnings);
    if (st.openId !== id) return;
    renderDetail(a);
  }

  function renderDetail(a) {
    const cc = a.citation_counts || {};
    const scoredSections = a.sections.filter((s) => !UNSCORED_TYPES.has(s.section_type));
    const baseline = a.baseline_version ? t("aidMetaBaseline", a.baseline_version) : t("aidMetaProvisional");
    $("#aid-detail-body").innerHTML = `
      <div class="card card-elevated">
        <div class="card-header">
          <div>
            <h2 class="card-title aid-detail-title">${esc(a.title || a.filename || t("aidPastedText"))} ${bandChip(a.overall_band, "aid-chip-lg")}</h2>
            <p class="card-desc">#${a.id} · ${esc(fmtDate(a.created_at))} · ${esc(t("aidMeta", a.parser || "—", a.profile || "—", baseline))}</p>
          </div>
        </div>
        <div class="aid-banner info">${esc(t("aidCaveat"))}</div>
        <div class="kpi-grid aid-kpi-5">
          <div class="kpi-card"><div class="kpi-label"><span>${esc(t("aidDetailBand"))}</span></div>
            <div class="kpi-value aid-kpi-band">${bandChip(a.overall_band, "aid-chip-lg")}</div></div>
          <div class="kpi-card"><div class="kpi-label"><span>${esc(t("aidDetailScore"))}</span></div>
            <div class="kpi-value">${fmtScore(a.overall_score)}</div></div>
          <div class="kpi-card"><div class="kpi-label"><span>${esc(t("aidDetailHighShare"))}</span></div>
            <div class="kpi-value">${fmtPct(a.high_share)}</div></div>
          <div class="kpi-card"><div class="kpi-label"><span>${esc(t("aidDetailWords"))}</span></div>
            <div class="kpi-value aid-kpi-sm">${fmtNum(a.scored_word_count)} <span class="aid-muted">/ ${fmtNum(a.word_count)}</span></div></div>
          <div class="kpi-card"><div class="kpi-label"><span>${esc(t("aidDetailRefs"))}</span>
            ${a.citation_flag ? `<span class="kpi-chip chip-rose">${esc(t("aidCitationFlag"))}</span>` : ""}</div>
            <div class="kpi-value">${fmtNum(a.reference_count ?? 0)}</div>
            <div class="kpi-sub">${esc(t("aidDetailRefsSub", cc.verified ?? 0, cc.unverified ?? 0, cc.mismatch ?? 0, cc.unchecked ?? 0))}</div></div>
        </div>
        ${(a.warnings || []).map((w) => `<div class="aid-banner amber">${esc(dyn(w))}</div>`).join("")}
      </div>

      ${
        scoredSections.length
          ? `<div class="card card-elevated">
        <div class="card-header"><div><h2 class="card-title">${esc(t("aidHeatmapTitle"))}</h2>
          <p class="card-desc">${esc(t("aidHeatmapDesc"))}</p></div></div>
        <div class="aid-heatmap">${scoredSections
          .map(
            (s) => `<button type="button" class="aid-cell band-${s.band || "none"}" data-target="aid-sec-${s.id}">
              <span class="aid-cell-name">${esc(s.heading && s.section_type === "body" ? s.heading : sectionName(s))}</span>
              <span class="aid-cell-score">${s.scored ? fmtScore(s.score) : "—"} ${s.scored ? bandChip(s.band, "aid-chip-xs") : `<span class="aid-chip aid-chip-muted aid-chip-xs">${esc(t("aidTooShort"))}</span>`}</span>
              <span class="aid-cell-sub">${esc(s.ci_low != null ? t("aidCi", fmtScore(s.ci_low), fmtScore(s.ci_high)) : t("aidSingleChunk"))} · ${esc(t("aidWords", fmtNum(s.word_count)))}</span>
            </button>`,
          )
          .join("")}</div>
      </div>`
          : ""
      }

      <div class="card card-elevated">
        <div class="card-header"><div><h2 class="card-title">${esc(t("aidDocTitle"))}</h2>
          <p class="card-desc">${esc(t("aidDocDesc"))}</p></div>
          <div class="aid-legend"><span><i class="sw moderate"></i>${esc(t("aidLegendModerate"))}</span>
            <span><i class="sw elevated"></i>${esc(t("aidLegendElevated"))}</span>
            <span><i class="sw unscored"></i>${esc(t("aidLegendUnscored"))}</span></div>
        </div>
        ${a.text_purged ? `<div class="aid-banner amber">${esc(t("aidTextPurged"))}</div>` : ""}
        <div class="aid-doc">${a.sections
          .filter((s) => s.section_type !== "references")
          .map((s) => {
            const title = `${esc(s.heading || sectionName(s))}
                ${s.heading ? `<span class="aid-muted aid-small">${esc(sectionName(s))}</span>` : ""}
                ${s.scored ? `${bandChip(s.band, "aid-chip-xs")} <span class="aid-muted aid-small">${fmtScore(s.score)}</span>` : `<span class="aid-chip aid-chip-muted aid-chip-xs">${esc(UNSCORED_TYPES.has(s.section_type) ? t("aidNotScored") : t("aidTooShort"))}</span>`}`;
            const warns = (s.warnings || []).map((w) => `<div class="aid-sec-warn">${esc(dyn(w))}</div>`).join("");
            // Front and back matter are never scored: folded away so the scored text comes first.
            if (UNSCORED_TYPES.has(s.section_type)) {
              return `<details class="aid-sec aid-sec-fold" id="aid-sec-${s.id}">
                <summary class="aid-sec-title">${title} <span class="aid-muted aid-small">${esc(t("aidWords", fmtNum(s.word_count)))}</span></summary>
                ${warns}<div class="aid-sec-text dim">${renderSectionText(s)}</div></details>`;
            }
            return `<section class="aid-sec" id="aid-sec-${s.id}"><h3 class="aid-sec-title">${title}</h3>${warns}
              <div class="aid-sec-text">${renderSectionText(s)}</div></section>`;
          })
          .join("")}</div>
      </div>

      <div class="card card-elevated" id="aid-refs-card">${renderReferences(a)}</div>`;

    $$("#aid-detail-body .aid-cell").forEach((el) =>
      el.addEventListener("click", () => document.getElementById(el.dataset.target)?.scrollIntoView({ behavior: "smooth", block: "start" })),
    );
    bindRefFilter();
  }

  function chunkTip(c) {
    if (!c.scored) return t("aidChunkTipUnscored", c.word_count);
    const lines = [t("aidChunkTip", fmtScore(c.fused_score), bandLabel(c.band), c.word_count)];
    for (const [k, v] of Object.entries(c.detector_scores || {})) if (v !== null && v !== undefined) lines.push(`${k}: ${fmtScore(v)}`);
    const f = c.features || {};
    const pick = [["stylometry.sent_len_cv", "sentence-length CV"], ["stylometry.marker_rate", "LLM markers /1k words"], ["stylometry.mtld", "MTLD"]];
    for (const [k, label] of pick) if (k in f) lines.push(`${label}: ${fmtScore(f[k])}`);
    return lines.join("\n");
  }

  function renderSectionText(s) {
    const text = s.text || "";
    if (!s.chunks || !s.chunks.length) return esc(text);
    let out = "";
    let pos = 0;
    for (const c of s.chunks) {
      if (c.start_char > pos) out += esc(text.slice(pos, c.start_char));
      const cls = !c.scored ? "unscored" : c.band === "elevated" ? "elevated" : c.band === "moderate" ? "moderate" : "low";
      const badge = c.scored
        ? `<span class="aid-badge ${cls}" data-tip="${esc(chunkTip(c))}">${fmtScore(c.fused_score)}</span>`
        : `<span class="aid-badge unscored" data-tip="${esc(chunkTip(c))}">—</span>`;
      out += `<span class="aid-chunk ${cls}">${badge}${esc(text.slice(c.start_char, c.end_char))}</span>`;
      pos = Math.max(pos, c.end_char);
    }
    return out + esc(text.slice(pos));
  }

  function renderReferences(a) {
    const cites = [...(a.citations || [])].sort((x, y) => REF_ORDER[x.status] - REF_ORDER[y.status] || x.position - y.position);
    const header = `<div class="card-header"><div><h2 class="card-title">${esc(t("aidRefsTitle"))} <span class="aid-muted">(${cites.length})</span></h2>
      <p class="card-desc">${esc(t("aidRefsDesc"))}</p></div>
      ${
        cites.length
          ? `<div class="segmented" id="aid-ref-filter" role="group">
        ${["", "mismatch", "unverified", "verified"]
          .map((f) => {
            const n = f ? cites.filter((c) => c.status === f).length : cites.length;
            return `<button type="button" class="seg-btn ${st.refFilter === f ? "active" : ""}" data-ref="${f}">${esc(f ? t(REF_KEYS[f]) : t("aidFilterAll"))} · ${n}</button>`;
          })
          .join("")}</div>`
          : ""
      }</div>`;
    if (!cites.length) return `${header}<div class="aid-empty">${esc(t("aidRefsNone"))}</div>`;
    const shown = st.refFilter ? cites.filter((c) => c.status === st.refFilter) : cites;
    const record = (m) =>
      m && m.title
        ? `<div class="aid-ref-record"><span>${esc(t("aidRefRecord"))}</span> “${esc(m.title)}” · ${esc((m.authors || []).slice(0, 3).join(", "))}${(m.authors || []).length > 3 ? " et al." : ""} · ${esc(m.year ?? "n.d.")}${m.doi ? ` · <a href="https://doi.org/${encodeURI(m.doi)}" target="_blank" rel="noopener">${esc(m.doi)}</a>` : ""} <span class="aid-muted">(${esc(m.source)})</span></div>`
        : "";
    return `${header}
      <div class="table-wrap"><table class="data-table aid-ref-table">
        <thead><tr><th class="num">#</th><th>${esc(t("thAidRefStatus"))}</th><th>DOI</th><th>${esc(t("thAidRefText"))}</th></tr></thead>
        <tbody>${shown
          .map(
            (c) => `<tr class="ref-${esc(c.status)}">
              <td class="num aid-muted">${c.position + 1}</td>
              <td><span class="aid-chip ${c.status === "mismatch" ? "chip-rose" : c.status === "verified" ? "chip-blue" : "aid-chip-muted"}">${esc(t(REF_KEYS[c.status]))}</span></td>
              <td class="aid-doi">${c.doi ? `<a href="https://doi.org/${encodeURI(c.doi)}" target="_blank" rel="noopener">${esc(c.doi)}</a>` : "—"}</td>
              <td>${esc(c.raw_text)}${c.reason ? `<div class="aid-ref-reason">${esc(c.reason)}</div>` : c.status === "unchecked" ? `<div class="aid-ref-reason">${esc(t("aidRefUncheckedOld"))}</div>` : ""}${c.status !== "verified" ? record(c.matched) : ""}</td>
            </tr>`,
          )
          .join("")}</tbody>
      </table></div>
      <p class="aid-note">${esc(t("aidRefsNote"))}</p>`;
  }

  function bindRefFilter() {
    $$("#aid-ref-filter .seg-btn").forEach((b) =>
      b.addEventListener("click", () => {
        st.refFilter = b.dataset.ref;
        $("#aid-refs-card").innerHTML = renderReferences(st.detail);
        bindRefFilter();
      }),
    );
  }

  // ==================== Wiring ====================
  function bindOnce() {
    if (st.bound) return;
    st.bound = true;

    $$("#aid-mode-toggle .seg-btn").forEach((b) => b.addEventListener("click", () => setMode(b.dataset.mode)));
    $("#aid-file").addEventListener("change", (e) => setFile(e.target.files[0]));
    const drop = $("#aid-drop");
    ["dragenter", "dragover"].forEach((ev) =>
      drop.addEventListener(ev, (e) => {
        e.preventDefault();
        drop.classList.add("dragging");
      }),
    );
    ["dragleave", "drop"].forEach((ev) => drop.addEventListener(ev, () => drop.classList.remove("dragging")));
    drop.addEventListener("drop", (e) => {
      e.preventDefault();
      if (e.dataTransfer.files[0]) setFile(e.dataTransfer.files[0]);
    });
    $("#aid-form").addEventListener("submit", submit);

    $$("#aid-queue-filter .seg-btn").forEach((b) =>
      b.addEventListener("click", () => {
        st.filter = b.dataset.filter;
        st.page = 1;
        $$("#aid-queue-filter .seg-btn").forEach((x) => x.classList.toggle("active", x === b));
        loadQueue();
      }),
    );
    $("#aid-prev").addEventListener("click", () => {
      if (st.page > 1) {
        st.page -= 1;
        loadQueue();
      }
    });
    $("#aid-next").addEventListener("click", () => {
      st.page += 1;
      loadQueue();
    });
    $("#aid-queue-table tbody").addEventListener("click", (e) => {
      const row = e.target.closest("tr[data-id]");
      if (row) openAnalysis(Number(row.dataset.id));
    });
    $("#aid-back").addEventListener("click", () => {
      stopTimer();
      showHome();
    });
  }

  // Called by app.js whenever the view is shown or must re-render (theme / language change).
  async function load() {
    bindOnce();
    stopTimer();
    if (st.openId) {
      if (st.detail && st.detail.id === st.openId) {
        await translateDynamic([...(st.detail.warnings || []), ...st.detail.sections.flatMap((s) => s.warnings || [])]);
        renderDetail(st.detail);
      } else await showDetail(st.openId);
    } else await showHome();
  }

  window.AIDetection = { load, open: openAnalysis };
})();
