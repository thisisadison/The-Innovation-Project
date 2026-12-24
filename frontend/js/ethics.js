/* The Innovation — Manuscript Ethics & Declarations Pre-Check (Editorial Integrity).
   Talks to /api/ethics; mounted by app.js as the "ethics-check" view. */

(() => {
  "use strict";

  const API = "/api/ethics";

  window.I18N.extend({
    en: {
      pillarEthicsCheck: "Ethics Check",
      ethTitle: "Ethics & Declarations Pre-Check",
      ethSubtitle: "Auto-fills a 10-item Cell Press / The Innovation compliance checklist from any uploaded manuscript or AI Detection entry.",
      ethPastePlaceholder: "Paste manuscript text (Methods, Ethics, Declarations, Data/Code Availability)...",
      ethDropTitle: "Drop a manuscript file, or click to browse",
      ethDropHint: ".pdf · .docx · .tex · .txt",
      ethTitlePlaceholder: "Optional manuscript label / title",
      ethRunCheck: "Run Ethics Pre-Check",
      ethRunning: "Scanning manuscript...",
      ethNeedInput: "Paste manuscript text or select a file first.",
      ethLocalNote: "100% local · no API key required",
      ethReuseLabel: "Or reuse from AI Detection:",
      ethReuseBtn: "Check Selected",
      ethReusePlaceholder: "Choose an uploaded manuscript...",
      ethHistoryTitle: "Recent Ethics Pre-Checks",
      ethHistoryDesc: "Click any row to review extracted quotes, override statuses, or copy an author revision request.",
      ethHistoryEmpty: "No ethics pre-checks yet. Upload a manuscript or paste text above.",
      ethThManuscript: "Manuscript",
      ethThSource: "Source",
      ethThSummary: "Checklist",
      ethThReadiness: "Status",
      ethThChecked: "Checked",
      ethBack: "← Back",
      ethCopyEn: "Copy Request (EN)",
      ethCopyZh: "Copy Request (ZH)",
      ethExportCsv: "Export CSV",
      ethDelete: "Delete",
      ethDeleteConfirm: "Delete this ethics pre-check report?",
      ethCopiedEn: "Copied EN revision request",
      ethCopiedZh: "Copied ZH revision request",
      ethSaved: "Saved",
      ethOverrideAuto: (lbl) => `Auto (${lbl})`,
      ethOverridden: "Edited",
      ethNotePlaceholder: "Add editor note (included in revision request)...",
      ethCatEthics: "Ethics & Subject Protection",
      ethCatDeclarations: "Declarations & Transparency",
      ethStatPass: "Passed",
      ethStatReview: "Needs Review",
      ethStatMissing: "Missing",
      ethStatNa: "N/A",
      ethStatusPass: "Pass",
      ethStatusReview: "Needs Review",
      ethStatusMissing: "Missing",
      ethStatusNa: "N/A",
      ethReadyReady: "Ready",
      ethReadyNeedsReview: "Needs Review",
      ethReadyActionRequired: "Action Required",
      ethSourceUpload: "Upload",
      ethSourceText: "Pasted text",
      ethSourceAi: "AI Detection",
      ethWordsUnit: (n) => `${n.toLocaleString()} words`,
      ethItemHumanEthics: "Human Subjects & IRB Approval",
      ethItemInformedConsent: "Informed Consent",
      ethItemClinicalTrial: "Clinical Trial Registration",
      ethItemAnimalEthics: "Animal Welfare & IACUC",
      ethItemAiDeclaration: "Declaration of Generative AI",
      ethItemCompetingInterests: "Competing Interests (COI)",
      ethItemFunding: "Funding & Grants",
      ethItemDataAvailability: "Data Availability",
      ethItemCodeAvailability: "Code Availability",
      ethItemAuthorContributions: "Author Contributions (CRediT)",
      ethTriggersLabel: "Triggers:",
      ethErrorPrefix: (msg) => `Error: ${msg}`,
    },
    zh: {
      pillarEthicsCheck: "伦理预审清单",
      ethTitle: "伦理与声明预审清单",
      ethSubtitle: "基于上传稿件或已上传的 AI 检测稿件，自动提取 10 项 Cell Press / The Innovation 投稿合规检查项及原文引证。",
      ethPastePlaceholder: "在此粘贴稿件文本（方法、伦理审批、声明、数据/代码可用性等章节）...",
      ethDropTitle: "拖拽稿件文件至此，或点击选择",
      ethDropHint: ".pdf · .docx · .tex · .txt",
      ethTitlePlaceholder: "可选：稿件标题或备注编号",
      ethRunCheck: "开始伦理预审",
      ethRunning: "正在扫描稿件...",
      ethNeedInput: "请先粘贴文本或选择稿件文件。",
      ethLocalNote: "完全本地解析 · 无需 API Key",
      ethReuseLabel: "或直接复用 AI 检测已上传稿件：",
      ethReuseBtn: "预审所选稿件",
      ethReusePlaceholder: "选择一份已上传的稿件...",
      ethHistoryTitle: "历史预审记录",
      ethHistoryDesc: "点击任意行查看原文引证、手动调整状态或一键复制返修清单。",
      ethHistoryEmpty: "暂无预审记录，请在上方上传稿件或粘贴文本。",
      ethThManuscript: "稿件",
      ethThSource: "来源",
      ethThSummary: "检查概况",
      ethThReadiness: "状态",
      ethThChecked: "检查时间",
      ethBack: "← 返回列表",
      ethCopyEn: "复制返修函 (EN)",
      ethCopyZh: "复制返修函 (ZH)",
      ethExportCsv: "导出 CSV",
      ethDelete: "删除",
      ethDeleteConfirm: "确认删除这条伦理预审记录？",
      ethCopiedEn: "已复制英文返修清单",
      ethCopiedZh: "已复制中文返修清单",
      ethSaved: "已保存",
      ethOverrideAuto: (lbl) => `自动（${lbl}）`,
      ethOverridden: "已手动调整",
      ethNotePlaceholder: "添加编辑备注（会附带在返修清单中）...",
      ethCatEthics: "伦理审批与受试者保护",
      ethCatDeclarations: "声明与科研透明度",
      ethStatPass: "已通过",
      ethStatReview: "待人工复核",
      ethStatMissing: "缺失项",
      ethStatNa: "不适用",
      ethStatusPass: "通过",
      ethStatusReview: "待复核",
      ethStatusMissing: "缺失",
      ethStatusNa: "N/A",
      ethReadyReady: "可进入下一步",
      ethReadyNeedsReview: "待人工复核",
      ethReadyActionRequired: "需作者补充",
      ethSourceUpload: "文件上传",
      ethSourceText: "粘贴文本",
      ethSourceAi: "复用 AI 检测",
      ethWordsUnit: (n) => `${n.toLocaleString()} 词`,
      ethItemHumanEthics: "人体研究与伦理委员会审批 (IRB)",
      ethItemInformedConsent: "知情同意说明",
      ethItemClinicalTrial: "临床试验注册号",
      ethItemAnimalEthics: "动物福利与 IACUC 审批",
      ethItemAiDeclaration: "生成式 AI 使用声明",
      ethItemCompetingInterests: "利益冲突声明 (COI)",
      ethItemFunding: "基金资助与项目编号",
      ethItemDataAvailability: "数据可用性声明",
      ethItemCodeAvailability: "代码可用性声明",
      ethItemAuthorContributions: "作者贡献声明 (CRediT)",
      ethTriggersLabel: "触发词：",
      ethErrorPrefix: (msg) => `操作失败：${msg}`,
    },
  });

  const ITEM_KEY_TO_I18N = {
    human_ethics: "ethItemHumanEthics",
    informed_consent: "ethItemInformedConsent",
    clinical_trial: "ethItemClinicalTrial",
    animal_ethics: "ethItemAnimalEthics",
    ai_declaration: "ethItemAiDeclaration",
    competing_interests: "ethItemCompetingInterests",
    funding: "ethItemFunding",
    data_availability: "ethItemDataAvailability",
    code_availability: "ethItemCodeAvailability",
    author_contributions: "ethItemAuthorContributions",
  };

  const state = {
    bound: false,
    selectedFile: null,
    activeCheck: null,
    history: [],
    reusableAi: [],
  };

  const $ = (sel) => document.querySelector(sel);
  const t = (key, ...args) => window.I18N.t(key, ...args);
  const esc = (s) =>
    String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");

  function statusLabel(st) {
    if (st === "pass") return t("ethStatusPass");
    if (st === "review") return t("ethStatusReview");
    if (st === "missing") return t("ethStatusMissing");
    return t("ethStatusNa");
  }

  function readinessLabel(r) {
    if (r === "ready") return t("ethReadyReady");
    if (r === "action_required") return t("ethReadyActionRequired");
    return t("ethReadyNeedsReview");
  }

  function sourceLabel(kind) {
    if (kind === "ai_detection") return t("ethSourceAi");
    if (kind === "text") return t("ethSourceText");
    return t("ethSourceUpload");
  }

  function fmtDate(raw) {
    if (!raw) return "—";
    const iso = String(raw).includes("T") ? raw : `${raw}Z`;
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return String(raw);
    return d.toLocaleString(window.I18N.lang === "zh" ? "zh-CN" : "en-US", {
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    });
  }

  async function apiJson(url, opts = {}) {
    const res = await fetch(url, { cache: "no-store", ...opts });
    if (res.status === 204) return null;
    if (!res.ok) {
      let detail = `HTTP ${res.status}`;
      try {
        const body = await res.json();
        if (body && body.detail) detail = body.detail;
      } catch (_e) {
        // ignore JSON parse failure
      }
      throw new Error(detail);
    }
    return res.json();
  }

  function showFormMsg(text, isError = false) {
    const el = $("#eth-form-msg");
    if (!el) return;
    el.textContent = text || "";
    el.classList.toggle("is-error", Boolean(isError));
  }

  function flashToast(text) {
    const el = $("#eth-report-toast");
    if (!el) return;
    el.textContent = text;
    clearTimeout(flashToast._timer);
    flashToast._timer = setTimeout(() => {
      el.textContent = "";
    }, 2600);
  }

  function setSelectedFile(file) {
    state.selectedFile = file || null;
    const chip = $("#eth-selected-file");
    const nameEl = $("#eth-selected-name");
    const textEl = $("#eth-text");
    if (state.selectedFile) {
      if (chip) chip.hidden = false;
      if (nameEl) nameEl.textContent = `${state.selectedFile.name} (${(state.selectedFile.size / 1024).toFixed(0)} KB)`;
      if (textEl) textEl.disabled = true;
    } else {
      if (chip) chip.hidden = true;
      if (nameEl) nameEl.textContent = "";
      if (textEl) textEl.disabled = false;
      const input = $("#eth-file");
      if (input) input.value = "";
    }
  }

  function bindOnce() {
    if (state.bound) return;
    state.bound = true;

    const form = $("#eth-form");
    const fileInput = $("#eth-file");
    const dropWrap = $("#eth-inputs");
    const clearFileBtn = $("#eth-selected-clear");
    const reuseBtn = $("#btn-eth-reuse");
    const backBtn = $("#eth-back");
    const historyBody = $("#eth-history-table tbody");

    fileInput?.addEventListener("change", () => {
      const f = fileInput.files && fileInput.files[0];
      if (f) setSelectedFile(f);
    });

    clearFileBtn?.addEventListener("click", () => setSelectedFile(null));

    if (dropWrap) {
      ["dragenter", "dragover"].forEach((evt) => {
        dropWrap.addEventListener(evt, (e) => {
          e.preventDefault();
          dropWrap.classList.add("dragging");
        });
      });
      ["dragleave", "drop"].forEach((evt) => {
        dropWrap.addEventListener(evt, (e) => {
          e.preventDefault();
          dropWrap.classList.remove("dragging");
        });
      });
      dropWrap.addEventListener("drop", (e) => {
        const f = e.dataTransfer?.files?.[0];
        if (f) setSelectedFile(f);
      });
    }

    form?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const textVal = ($("#eth-text")?.value || "").trim();
      const titleVal = ($("#eth-title-input")?.value || "").trim();
      if (!state.selectedFile && !textVal) {
        showFormMsg(t("ethNeedInput"), true);
        return;
      }
      const btn = $("#eth-submit");
      if (btn) btn.disabled = true;
      showFormMsg(t("ethRunning"), false);
      try {
        const fd = new FormData();
        if (state.selectedFile) fd.append("file", state.selectedFile);
        else fd.append("text", textVal);
        if (titleVal) fd.append("title", titleVal);
        const detail = await apiJson(`${API}/checks`, { method: "POST", body: fd });
        setSelectedFile(null);
        if ($("#eth-text")) $("#eth-text").value = "";
        if ($("#eth-title-input")) $("#eth-title-input").value = "";
        showFormMsg("");
        openReport(detail);
        refreshHomeData();
      } catch (err) {
        showFormMsg(t("ethErrorPrefix", err.message || String(err)), true);
      } finally {
        if (btn) btn.disabled = false;
      }
    });

    reuseBtn?.addEventListener("click", async () => {
      const sel = $("#eth-reuse-select");
      const id = sel ? Number(sel.value) : 0;
      if (!id) return;
      reuseBtn.disabled = true;
      showFormMsg(t("ethRunning"), false);
      try {
        const detail = await apiJson(`${API}/checks/from-ai-detection/${id}`, { method: "POST" });
        showFormMsg("");
        openReport(detail);
        refreshHomeData();
      } catch (err) {
        showFormMsg(t("ethErrorPrefix", err.message || String(err)), true);
      } finally {
        reuseBtn.disabled = false;
      }
    });

    historyBody?.addEventListener("click", async (e) => {
      const delBtn = e.target.closest(".eth-row-delete");
      if (delBtn) {
        e.stopPropagation();
        const delId = Number(delBtn.dataset.deleteId);
        if (!delId || !window.confirm(t("ethDeleteConfirm"))) return;
        delBtn.disabled = true;
        try {
          await apiJson(`${API}/checks/${delId}`, { method: "DELETE" });
          await refreshHomeData();
        } catch (err) {
          showFormMsg(t("ethErrorPrefix", err.message || String(err)), true);
          delBtn.disabled = false;
        }
        return;
      }
      const tr = e.target.closest("tr[data-check-id]");
      if (!tr) return;
      const id = Number(tr.dataset.checkId);
      try {
        const detail = await apiJson(`${API}/checks/${id}`);
        openReport(detail);
      } catch (err) {
        showFormMsg(t("ethErrorPrefix", err.message || String(err)), true);
      }
    });

    backBtn?.addEventListener("click", () => {
      state.activeCheck = null;
      $("#eth-report").hidden = true;
      $("#eth-home").hidden = false;
      refreshHomeData();
    });

    $("#eth-copy-en")?.addEventListener("click", () => copyRevisionRequest("en"));
    $("#eth-copy-zh")?.addEventListener("click", () => copyRevisionRequest("zh"));
    $("#eth-export-csv")?.addEventListener("click", exportReportCsv);
    $("#eth-delete")?.addEventListener("click", async () => {
      const c = state.activeCheck;
      if (!c) return;
      if (!window.confirm(t("ethDeleteConfirm"))) return;
      try {
        await apiJson(`${API}/checks/${c.id}`, { method: "DELETE" });
        state.activeCheck = null;
        $("#eth-report").hidden = true;
        $("#eth-home").hidden = false;
        refreshHomeData();
      } catch (err) {
        flashToast(t("ethErrorPrefix", err.message || String(err)));
      }
    });

    const checklistBody = $("#eth-checklist-body");
    checklistBody?.addEventListener("change", async (e) => {
      const sel = e.target.closest(".eth-status-select");
      if (!sel || !state.activeCheck) return;
      const itemKey = sel.dataset.itemKey;
      const row = sel.closest(".eth-item");
      const noteEl = row?.querySelector(".eth-note-input");
      await saveItemOverride(itemKey, sel.value || null, noteEl ? noteEl.value : null, row);
    });
    checklistBody?.addEventListener("blur", async (e) => {
      const noteEl = e.target.closest(".eth-note-input");
      if (!noteEl || !state.activeCheck) return;
      const itemKey = noteEl.dataset.itemKey;
      const existing = (state.activeCheck.items || []).find((it) => it.item_key === itemKey);
      if (!existing || existing.editor_note === noteEl.value) return;
      const row = noteEl.closest(".eth-item");
      const sel = row?.querySelector(".eth-status-select");
      await saveItemOverride(itemKey, sel ? sel.value || null : existing.editor_status, noteEl.value, row);
    }, true);
  }

  async function saveItemOverride(itemKey, editorStatus, editorNote, rowEl) {
    const c = state.activeCheck;
    if (!c) return;
    try {
      const updated = await apiJson(`${API}/checks/${c.id}/items/${encodeURIComponent(itemKey)}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          editor_status: editorStatus || null,
          editor_note: editorNote ?? "",
        }),
      });
      state.activeCheck = updated;
      renderReportHeaderAndKpis(updated);
      const updatedItem = (updated.items || []).find((it) => it.item_key === itemKey);
      if (rowEl && updatedItem) {
        rowEl.className = `eth-item status-${updatedItem.effective_status}`;
        const pill = rowEl.querySelector(".eth-item-pill");
        if (pill) {
          pill.className = `eth-pill eth-item-pill eth-pill-${updatedItem.effective_status}`;
          pill.textContent = statusLabel(updatedItem.effective_status);
        }
        const ovTag = rowEl.querySelector(".eth-override-tag");
        if (ovTag) ovTag.hidden = !updatedItem.editor_status;
        const savedEl = rowEl.querySelector(".eth-save-state");
        if (savedEl) {
          savedEl.textContent = t("ethSaved");
          setTimeout(() => {
            if (savedEl.textContent === t("ethSaved")) savedEl.textContent = "";
          }, 1800);
        }
      }
    } catch (err) {
      flashToast(t("ethErrorPrefix", err.message || String(err)));
    }
  }

  async function refreshHomeData() {
    try {
      const [hist, aiSrc] = await Promise.all([
        apiJson(`${API}/checks?limit=50`),
        apiJson(`${API}/sources/ai-detection?limit=40`),
      ]);
      state.history = hist?.items || [];
      state.reusableAi = aiSrc?.items || [];
      renderHistory();
      renderReusableAiBar();
    } catch (err) {
      console.error("Failed to load ethics check data:", err);
    }
  }

  function renderReusableAiBar() {
    const bar = $("#eth-reuse-bar");
    const sel = $("#eth-reuse-select");
    if (!bar || !sel) return;
    if (!state.reusableAi.length) {
      bar.hidden = true;
      return;
    }
    bar.hidden = false;
    sel.innerHTML = [
      `<option value="">${esc(t("ethReusePlaceholder"))}</option>`,
      ...state.reusableAi.map(
        (a) => `<option value="${a.id}">${esc(a.title)} (${esc(a.source_type.toUpperCase())})</option>`
      ),
    ].join("");
  }

  function renderHistory() {
    const tbody = $("#eth-history-table tbody");
    if (!tbody) return;
    if (!state.history.length) {
      tbody.innerHTML = `<tr><td colspan="6" style="text-align:center;color:var(--text-muted);padding:26px;">${esc(t("ethHistoryEmpty"))}</td></tr>`;
      return;
    }
    tbody.innerHTML = state.history
      .map(
        (row) => `
          <tr data-check-id="${row.id}">
            <td>
              <strong>${esc(row.title)}</strong>
              ${row.filename ? `<div class="aid-muted aid-small">${esc(row.filename)}</div>` : ""}
            </td>
            <td><span class="tag">${esc(sourceLabel(row.origin_kind))}</span></td>
            <td>
              <div class="eth-row-counts">
                <span class="eth-mini-count eth-mini-pass" title="${esc(t("ethStatPass"))}">✓ ${row.pass_count}</span>
                <span class="eth-mini-count eth-mini-review" title="${esc(t("ethStatReview"))}">! ${row.review_count}</span>
                <span class="eth-mini-count eth-mini-missing" title="${esc(t("ethStatMissing"))}">✕ ${row.missing_count}</span>
                <span class="eth-mini-count eth-mini-na" title="${esc(t("ethStatNa"))}">${row.na_count} N/A</span>
              </div>
            </td>
            <td><span class="eth-pill eth-pill-${esc(row.readiness)}">${esc(readinessLabel(row.readiness))}</span></td>
            <td style="color:var(--text-muted);font-size:12px;white-space:nowrap;">${esc(fmtDate(row.created_at))}</td>
            <td><button type="button" class="btn btn-danger-ghost btn-xs eth-row-delete" data-delete-id="${row.id}" aria-label="${esc(t("ethDelete"))}">${esc(t("ethDelete"))}</button></td>
          </tr>
        `
      )
      .join("");
  }

  function openReport(detail) {
    state.activeCheck = detail;
    $("#eth-home").hidden = true;
    $("#eth-report").hidden = false;
    renderReportHeaderAndKpis(detail);
    renderChecklistItems(detail);
  }

  function renderReportHeaderAndKpis(c) {
    const headEl = $("#eth-report-head");
    if (headEl) {
      headEl.innerHTML = `
        <div>
          <h2 class="eth-report-title">${esc(c.title)}</h2>
          <div class="eth-report-meta">
            <span class="tag">${esc(sourceLabel(c.origin_kind))}</span>
            ${c.filename ? `<span>${esc(c.filename)}</span><span>·</span>` : ""}
            <span>${esc(t("ethWordsUnit", c.word_count || 0))}</span>
            <span>·</span>
            <span>${esc(fmtDate(c.created_at))}</span>
          </div>
        </div>
        <span class="eth-pill eth-pill-${esc(c.readiness)}" style="font-size:12px;padding:5px 12px;">${esc(readinessLabel(c.readiness))}</span>
      `;
    }
    const warnEl = $("#eth-report-warnings");
    if (warnEl) {
      const warnings = c.warnings || [];
      warnEl.hidden = !warnings.length;
      warnEl.textContent = warnings.join(" · ");
    }
    const kpisEl = $("#eth-kpis");
    if (kpisEl) {
      kpisEl.innerHTML = `
        <div class="kpi-card"><div class="kpi-label">${esc(t("ethStatPass"))}</div><div class="kpi-value eth-kpi-pass">${c.pass_count}</div></div>
        <div class="kpi-card"><div class="kpi-label">${esc(t("ethStatReview"))}</div><div class="kpi-value eth-kpi-review">${c.review_count}</div></div>
        <div class="kpi-card"><div class="kpi-label">${esc(t("ethStatMissing"))}</div><div class="kpi-value eth-kpi-missing">${c.missing_count}</div></div>
        <div class="kpi-card"><div class="kpi-label">${esc(t("ethStatNa"))}</div><div class="kpi-value eth-kpi-na">${c.na_count}</div></div>
      `;
    }
  }

  function renderChecklistItems(c) {
    const body = $("#eth-checklist-body");
    if (!body) return;
    const isZh = window.I18N.lang === "zh";
    const groups = [
      { key: "ethics", title: t("ethCatEthics") },
      { key: "declarations", title: t("ethCatDeclarations") },
    ];
    body.innerHTML = groups
      .map((grp) => {
        const items = (c.items || []).filter((it) => it.category === grp.key);
        const rowsHtml = items
          .map((it) => {
            const label = t(ITEM_KEY_TO_I18N[it.item_key] || it.item_key);
            const summary = isZh ? it.summary_zh : it.summary_en;
            const idChips = (it.extracted_ids || [])
              .map((val) => {
                if (/^https?:\/\//i.test(val)) {
                  return `<a class="eth-id-chip" href="${esc(val)}" target="_blank" rel="noopener">${esc(val)} ↗</a>`;
                }
                return `<span class="eth-id-chip">${esc(val)}</span>`;
              })
              .join("");
            const trigChips = (it.triggered_by || [])
              .map((tr) => `<span class="eth-trigger-chip">${esc(tr)}</span>`)
              .join("");
            const evHtml = (it.evidence || [])
              .map((q) => `<blockquote class="eth-evidence-quote">${esc(q)}</blockquote>`)
              .join("");
            const autoLbl = statusLabel(it.auto_status);
            return `
              <div class="eth-item status-${esc(it.effective_status)}">
                <div class="eth-item-top">
                  <div class="eth-item-left">
                    <div class="eth-item-title-row">
                      <span class="eth-item-title">${esc(label)}</span>
                      <span class="eth-pill eth-item-pill eth-pill-${esc(it.effective_status)}">${esc(statusLabel(it.effective_status))}</span>
                      <span class="eth-override-tag" ${it.editor_status ? "" : "hidden"}>${esc(t("ethOverridden"))}</span>
                    </div>
                    <p class="eth-item-summary">${esc(summary)}</p>
                  </div>
                </div>
                ${idChips || trigChips ? `<div class="eth-item-chips">${idChips}${trigChips ? `<span class="aid-muted aid-small">${esc(t("ethTriggersLabel"))}</span>${trigChips}` : ""}</div>` : ""}
                ${evHtml ? `<div class="eth-evidence-list">${evHtml}</div>` : ""}
                <div class="eth-item-controls">
                  <select class="inline-select eth-status-select" data-item-key="${esc(it.item_key)}" aria-label="Override status">
                    <option value="" ${!it.editor_status ? "selected" : ""}>${esc(t("ethOverrideAuto", autoLbl))}</option>
                    <option value="pass" ${it.editor_status === "pass" ? "selected" : ""}>${esc(t("ethStatusPass"))}</option>
                    <option value="review" ${it.editor_status === "review" ? "selected" : ""}>${esc(t("ethStatusReview"))}</option>
                    <option value="missing" ${it.editor_status === "missing" ? "selected" : ""}>${esc(t("ethStatusMissing"))}</option>
                    <option value="na" ${it.editor_status === "na" ? "selected" : ""}>${esc(t("ethStatusNa"))}</option>
                  </select>
                  <input type="text" class="form-input eth-note-input" data-item-key="${esc(it.item_key)}" value="${esc(it.editor_note || "")}" placeholder="${esc(t("ethNotePlaceholder"))}" />
                  <span class="eth-save-state" aria-live="polite"></span>
                </div>
              </div>
            `;
          })
          .join("");
        return `
          <div class="card card-elevated eth-group-card">
            <div class="eth-group-header">
              <h3>${esc(grp.title)}</h3>
              <span class="aid-muted aid-small">${items.length}</span>
            </div>
            ${rowsHtml}
          </div>
        `;
      })
      .join("");
  }

  function buildRevisionRequestText(lang) {
    const c = state.activeCheck;
    if (!c) return "";
    const dict = window.I18N.dicts?.[lang] || {};
    const getLbl = (k) => dict[ITEM_KEY_TO_I18N[k]] || k;
    const actionItems = (c.items || []).filter(
      (it) => it.effective_status === "missing" || it.effective_status === "review"
    );
    if (lang === "zh") {
      if (!actionItems.length) {
        return `尊敬的作者：\n\n您的稿件《${c.title}》已通过编辑部伦理与声明预审，暂无需要补充的合规项。\n\n此致\n《The Innovation》编辑部`;
      }
      const lines = actionItems.map((it, idx) => {
        const tag = it.effective_status === "missing" ? "缺失" : "待核实";
        const note = it.editor_note ? `（备注：${it.editor_note}）` : "";
        return `${idx + 1}. [${tag}] ${getLbl(it.item_key)}：${it.summary_zh}${note}`;
      });
      return `尊敬的作者：\n\n在您的稿件《${c.title}》伦理与声明预审中，请协助补充或核实以下事项：\n\n${lines.join("\n")}\n\n感谢配合！\n《The Innovation》编辑部`;
    }
    if (!actionItems.length) {
      return `Dear Authors,\n\nYour manuscript "${c.title}" has passed our initial Ethics & Declarations pre-check with no missing items.\n\nBest regards,\nThe Innovation Editorial Office`;
    }
    const lines = actionItems.map((it, idx) => {
      const tag = it.effective_status === "missing" ? "MISSING" : "PLEASE VERIFY";
      const note = it.editor_note ? ` (Editor note: ${it.editor_note})` : "";
      return `${idx + 1}. [${tag}] ${getLbl(it.item_key)}: ${it.summary_en}${note}`;
    });
    return `Dear Authors,\n\nDuring the initial Ethics & Declarations pre-check of "${c.title}", please address the following items:\n\n${lines.join("\n")}\n\nThank you for your cooperation.\nThe Innovation Editorial Office`;
  }

  async function copyRevisionRequest(lang) {
    const text = buildRevisionRequestText(lang);
    if (!text) return;
    try {
      await navigator.clipboard.writeText(text);
    } catch (_err) {
      const ta = document.createElement("textarea");
      ta.value = text;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      ta.remove();
    }
    flashToast(lang === "zh" ? t("ethCopiedZh") : t("ethCopiedEn"));
  }

  function exportReportCsv() {
    const c = state.activeCheck;
    if (!c) return;
    const csvEsc = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
    const headers = [
      "Category",
      "Checklist Item",
      "Effective Status",
      "Auto Status",
      "Editor Override",
      "Summary",
      "Extracted IDs / Links",
      "Evidence Quote",
      "Editor Note",
    ];
    const isZh = window.I18N.lang === "zh";
    const rows = (c.items || []).map((it) =>
      [
        it.category,
        t(ITEM_KEY_TO_I18N[it.item_key] || it.item_key),
        it.effective_status,
        it.auto_status,
        it.editor_status || "",
        isZh ? it.summary_zh : it.summary_en,
        (it.extracted_ids || []).join("; "),
        (it.evidence || []).join(" | "),
        it.editor_note || "",
      ]
        .map(csvEsc)
        .join(",")
    );
    const csv = "\uFEFF" + [headers.map(csvEsc).join(","), ...rows].join("\n");
    const slug = (c.title || "manuscript")
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-+|-+$/g, "")
      .slice(0, 40) || "manuscript";
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `ethics-checklist-${slug}.csv`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  async function load() {
    bindOnce();
    if (!state.activeCheck) {
      $("#eth-home").hidden = false;
      $("#eth-report").hidden = true;
      await refreshHomeData();
    }
  }

  function refreshLanguage() {
    if (state.activeCheck && !$("#eth-report").hidden) {
      renderReportHeaderAndKpis(state.activeCheck);
      renderChecklistItems(state.activeCheck);
    } else if ($("#eth-history-table")) {
      renderHistory();
      renderReusableAiBar();
    }
  }

  window.EthicsCheck = { load, refreshLanguage };
})();
