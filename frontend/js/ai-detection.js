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
      aidSubtitle: "Checks whether a manuscript is likely human, AI-polished or AI-written, passage by passage, and checks its references.",
      aidDropTitle: "Drop one or more files, or click to browse",
      aidDropHint: ".pdf · .tex · .txt — scanned PDFs need OCR first",
      aidPastePlaceholder: "Paste the text to check here, or add files...",
      aidAnalyse: "Check for AI",
      aidUploading: (i, n) => (n > 1 ? `Uploading ${i} of ${n}...` : "Uploading..."),
      aidNeedInput: "Paste some text or add a file first.",
      aidHealthBaseline: (v) => `Detector ready · calibrated ${v}`,
      aidHealthProvisional: "Not calibrated: results are provisional",
      aidHealthError: "Detection engine unavailable",
      aidDetectorOff: "unavailable",
      aidQueueTitle: "Checked Manuscripts",
      aidQueueDesc: "Most likely AI first. Click a row to open its report, or tick rows to re-run or delete them.",
      aidFilterAll: "All",
      aidFilterElevated: "Likely AI",
      aidFilterModerate: "Possibly AI",
      aidFilterLow: "Likely human",
      aidFilterCitation: "Reference problems",
      thAidManuscript: "Manuscript",
      thAidSubmitted: "Checked",
      thAidRefs: "References",
      aidQueueEmpty: "Nothing checked yet. Paste text or add files above to start.",
      aidQueueEmptyFilter: "No manuscripts match this filter.",
      aidPageInfo: (p, n, total) => `Page ${p} of ${n} · ${total} ${total === 1 ? "manuscript" : "manuscripts"}`,
      aidPastedText: "Pasted text",
      aidNotScored: "Not scored",
      aidTooShort: "Too short",
      aidStatusQueued: "Queued",
      aidStatusRunning: "Analysing",
      aidStatusFailed: "Failed",
      aidStatusDone: "Done",
      aidBack: "← Back to all manuscripts",
      aidDelete: "Delete",
      aidDeleteNamed: (name) => `Delete ${name}`,
      aidDeleteConfirm: (name) => `Delete "${name}"? Its result and the uploaded file will be removed. This cannot be undone.`,
      aidDeleteConfirmMany: (n) => `Delete ${n} manuscripts? Their results and uploaded files will be removed. This cannot be undone.`,
      aidSelectAll: "Select all on this page",
      aidSelectRow: (name) => `Select ${name}`,
      aidSelected: (n) => `${n} selected`,
      aidClearSelection: "Clear",
      aidBulkDeleted: (ok, skipped) => `Deleted ${ok}.${skipped ? ` ${skipped} not deleted: being analysed right now, or already gone.` : ""}`,
      aidBulkRerun: (ok, skipped) => `Re-running ${ok}.${skipped ? ` ${skipped} skipped: already in the queue, or the file is no longer stored.` : ""}`,
      aidCaveat: "\"Likely\" is not proof. Read the flagged passages before acting, and never reject on this result alone.",
      aidHeatmapTitle: "Scores by section",
      aidHeatmapDesc: "Average AI score of each section. Click a section to jump to it.",
      aidWords: (n) => `${n} words`,
      aidDocTitle: "Manuscript Text",
      aidDocDesc: "Each passage starts with its AI score. Shaded passages are flagged.",
      aidLegendUnscored: "Not scored (too short)",
      aidChunkTip: (score, label, words) => `AI score ${score} · ${label} · ${words} words`,
      aidChunkTipUnscored: (words) => `Not scored: ${words} words is too short to judge`,
      aidTextPurged: "Manuscript text was deleted under the retention policy; scores are kept.",
      aidRefsTitle: "Reference Check",
      aidRefsDesc: "Each reference is looked up in CrossRef, OpenAlex and Semantic Scholar",
      aidRefsNote: "Unverified means not found or only partly matching: books, proceedings, websites and non-English sources are often not indexed. Mismatch means the DOI points to a different work, is not registered, or the title exists with different authors and year. Reference problems never change the AI result.",
      aidRefsNone: "No reference list found.",
      thAidRefStatus: "Status",
      thAidRefText: "Reference",
      aidRefVerified: "Verified",
      aidRefUnverified: "Unverified",
      aidRefMismatch: "Mismatch",
      aidRefUnchecked: "Unchecked",
      aidRefRecord: "Found instead:",
      aidRefUncheckedOld: "Not checked: reference lookups were off, or this result is from before they were added. Re-run to check its references.",
      aidProgressTitle: (id) => `Analysis #${id}`,
      aidProgressQueued: "Waiting for the worker...",
      aidProgressRunning: "Reading sections and scoring passages. This usually takes a few seconds.",
      aidFailedTitle: "The analysis could not be completed",
      aidLoadError: "Could not load this analysis.",
      aidLoading: "Loading...",
      aidRetrying: "Trying again every few seconds.",
      aidTextUnused: "Files are selected, so pasted text is not used. Remove them to check text instead.",
      aidFileRemove: "Remove",
      aidFileRejected: "Not checked",
      aidBatchName: "Batch name",
      aidBatchDefault: (d) => `Batch ${d}`,
      aidBatchAll: "All batches",
      aidBatchOption: (name, done, total) => `${name} (${done < total ? `${done} of ${total} done` : total})`,
      aidBatchQueued: (n, bad) => `${n} ${n === 1 ? "file" : "files"} queued${bad ? `, ${bad} could not be checked (see above)` : ""}.`,
      aidHealthNoType: "cannot tell AI-written from AI-polished on this server",
      aidFilterCheck: "Passages to check",
      thAidResult: "Result",
      thAidFlagged: "Flagged passages",
      aidVHuman: "Likely human",
      aidVHumanCheck: (n) => `Mostly human, ${n} ${n === 1 ? "passage" : "passages"} to check`,
      aidVPartsPossible: { written: "Parts possibly AI-written", polished: "Parts possibly AI-polished", any: "Parts possibly AI" },
      aidVPartsLikely: { written: "Parts likely AI-written", polished: "Parts likely AI-polished", any: "Parts likely AI" },
      aidVPossible: { written: "Possibly AI-written", polished: "Possibly AI-polished", any: "Possibly AI" },
      aidVLikely: { written: "Likely AI-written", polished: "Likely AI-polished", any: "Likely AI" },
      aidVNone: "Not enough English text to judge",
      aidLabelHuman: "Likely human",
      aidLabelPossible: "Possibly AI",
      aidLabelAiWritten: "Likely AI-written",
      aidLabelAiPolished: "Likely AI-polished",
      aidLabelAiUnclear: "Likely AI",
      aidLabelAiUnclearLong: "Likely AI, written or polished unclear",
      aidFlaggedOf: (n, total) => `${n} of ${total}`,
      aidFlaggedLine: (n, total) => (n ? `${n} of ${total} ${total === 1 ? "passage" : "passages"} flagged` : `No passage flagged out of ${total}`),
      aidRefsProblems: (n) => `${n} ${n === 1 ? "problem" : "problems"}`,
      aidRefsFine: (v, total) => `${v} of ${total} verified`,
      aidRefsNoneShort: "None found",
      aidRefsChecking: "Checking...",
      aidRefsCheckingLong: (n) => `Looking up ${n} ${n === 1 ? "reference" : "references"}. The AI result above is complete; long lists can take a few minutes.`,
      aidRefsLink: "Check references:",
      aidOutdated: "Outdated",
      aidOutdatedTip: "This result came from an older version of the detector and may differ from what it would say now.",
      aidOutdatedBanner: "This result came from an older version of the detector and may differ from what it would say now. Re-run it before relying on it.",
      aidRerun: "Re-run",
      aidLimits: "The AI score runs from 0 to 100: under 50 is likely human, 50 to 79 possibly AI, 80 or more likely AI. It is not a percentage or a probability. Light AI editing is often missed, human text translated by AI is sometimes flagged, some AI-written text is labelled AI-polished, and text under 150 words is less reliable.",
      aidMetaLine: (words, scored) => `${words} words, ${scored} of them scored`,
      aidFlagsTitle: "Passages to check",
      aidFlagsDesc: "Highest AI score first. Click one to jump to it.",
      aidWhyNote: "The reasons are writing patterns the detector reacts to. They explain only part of the score, and people write this way too.",
      aidWhyNone: "No single pattern stands out; flagged on overall style.",
      aidWhyCount: (n, usual) => `${n} here, ${usual < 0.5 ? "rare" : `about ${Math.round(usual)}`} in human papers`,
      aidWhyLetters: (v, usual) => `${v.toFixed(1)} letters on average, ${usual.toFixed(1)} in human papers`,
      aidWhyVaried: (v, usual) => `${Math.round(v * 50)} of every 50 words differ, ${Math.round(usual * 50)} in human papers`,
      aidWhyEven: (v, usual) => `sentence length varies by ${Math.round(v * 100)}%, ${Math.round(usual * 100)}% in human papers`,
      aidWhy: { ai_words: "Words AI tools overuse", ing_clause: "Clauses added with \", ...ing\"", triads: "Lists of three", this_noun: "\"This\" or \"these\" plus a noun", long_words: "Long words", varied_words: "Little word repetition", linking: "Linking words", em_dash: "Long dashes (—)", even_sentences: "Sentences of similar length" },
      aidFlagsNone: "No passage was flagged.",
      aidLegendPossible: "Possibly AI",
      aidLegendLikely: "Likely AI",
      aidChunkTipRaw: (raw) => `Raw detector score ${raw}`,
      aidShareBar: "Share of the scored text",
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
      aidSubtitle: "逐段判断稿件更可能是人工撰写、AI 润色还是 AI 撰写，并核查参考文献。",
      aidDropTitle: "拖入一个或多个文件，或点击选择",
      aidDropHint: ".pdf · .tex · .txt — 扫描版 PDF 需先进行 OCR",
      aidPastePlaceholder: "在此粘贴要检测的文本，或添加文件...",
      aidAnalyse: "检测 AI 文本",
      aidUploading: (i, n) => (n > 1 ? `正在上传第 ${i} / ${n} 个...` : "上传中..."),
      aidNeedInput: "请先粘贴文本或添加文件。",
      aidHealthBaseline: (v) => `检测器就绪 · 校准基线 ${v}`,
      aidHealthProvisional: "尚未校准：结果仅供参考",
      aidHealthError: "检测引擎不可用",
      aidDetectorOff: "不可用",
      aidQueueTitle: "已检测稿件",
      aidQueueDesc: "最可能为 AI 的稿件排在最前。点击任一行查看报告，或勾选稿件后重新检测或删除。",
      aidFilterAll: "全部",
      aidFilterElevated: "很可能为 AI",
      aidFilterModerate: "可能为 AI",
      aidFilterLow: "很可能为人工",
      aidFilterCitation: "参考文献问题",
      thAidManuscript: "稿件",
      thAidSubmitted: "检测时间",
      thAidRefs: "参考文献",
      aidQueueEmpty: "暂无检测记录。在上方粘贴文本或添加文件即可开始。",
      aidQueueEmptyFilter: "没有符合该筛选条件的稿件。",
      aidPageInfo: (p, n, total) => `第 ${p} / ${n} 页 · 共 ${total} 篇稿件`,
      aidPastedText: "粘贴的文本",
      aidNotScored: "未评分",
      aidTooShort: "文本过短",
      aidStatusQueued: "排队中",
      aidStatusRunning: "分析中",
      aidStatusFailed: "失败",
      aidStatusDone: "完成",
      aidBack: "← 返回全部稿件",
      aidDelete: "删除",
      aidDeleteNamed: (name) => `删除 ${name}`,
      aidDeleteConfirm: (name) => `确定删除「${name}」吗？检测结果和上传的文件都将被删除，此操作不可撤销。`,
      aidDeleteConfirmMany: (n) => `确定删除这 ${n} 篇稿件吗？检测结果和上传的文件都将被删除，此操作不可撤销。`,
      aidSelectAll: "全选本页",
      aidSelectRow: (name) => `选择 ${name}`,
      aidSelected: (n) => `已选 ${n} 篇`,
      aidClearSelection: "取消选择",
      aidBulkDeleted: (ok, skipped) => `已删除 ${ok} 篇。${skipped ? `${skipped} 篇未删除：正在分析或已不存在。` : ""}`,
      aidBulkRerun: (ok, skipped) => `已重新提交 ${ok} 篇。${skipped ? `${skipped} 篇已跳过：已在队列中或原文件已不再保存。` : ""}`,
      aidCaveat: "“很可能”并非证据。请先阅读被标记的段落，切勿仅凭此结果拒稿。",
      aidHeatmapTitle: "各章节得分",
      aidHeatmapDesc: "各章节的平均 AI 得分。点击章节可跳转至正文。",
      aidWords: (n) => `${n} 词`,
      aidDocTitle: "稿件正文",
      aidDocDesc: "每个段落开头为其 AI 得分，着色段落为被标记的段落。",
      aidLegendUnscored: "未评分（过短）",
      aidChunkTip: (score, label, words) => `AI 得分 ${score} · ${label} · ${words} 词`,
      aidChunkTipUnscored: (words) => `未评分：${words} 词过短，无法判断`,
      aidTextPurged: "根据数据保留政策，稿件正文已删除，仅保留评分。",
      aidRefsTitle: "参考文献核查",
      aidRefsDesc: "每条参考文献均在 CrossRef、OpenAlex 和 Semantic Scholar 中检索",
      aidRefsNote: "“未核实”表示未找到或仅部分匹配：图书、会议论文、网站和非英文文献常未被收录。“不匹配”表示 DOI 指向其他文献、DOI 未注册，或题名存在但作者与年份不同。参考文献问题不会影响 AI 检测结果。",
      aidRefsNone: "未找到参考文献列表。",
      thAidRefStatus: "状态",
      thAidRefText: "参考文献",
      aidRefVerified: "已核实",
      aidRefUnverified: "未核实",
      aidRefMismatch: "不匹配",
      aidRefUnchecked: "未检查",
      aidRefRecord: "实际检索到：",
      aidRefUncheckedOld: "未检查：当时参考文献检索已关闭，或该结果早于此功能上线。重新检测即可核查。",
      aidProgressTitle: (id) => `分析 #${id}`,
      aidProgressQueued: "等待处理...",
      aidProgressRunning: "正在识别章节并为段落评分，通常只需数秒。",
      aidFailedTitle: "分析未能完成",
      aidLoadError: "无法加载该分析。",
      aidLoading: "加载中…",
      aidRetrying: "每隔几秒会自动重试。",
      aidTextUnused: "已选择文件，粘贴的文本不会被检测。如需检测文本，请先移除文件。",
      aidFileRemove: "移除",
      aidFileRejected: "未检测",
      aidBatchName: "批次名称",
      aidBatchDefault: (d) => `批次 ${d}`,
      aidBatchAll: "全部批次",
      aidBatchOption: (name, done, total) => `${name}（${done < total ? `已完成 ${done} / ${total}` : total}）`,
      aidBatchQueued: (n, bad) => `${n} 个文件已加入队列${bad ? `，${bad} 个无法检测（见上方）` : ""}。`,
      aidHealthNoType: "本服务器无法区分 AI 撰写与 AI 润色",
      aidFilterCheck: "有段落需核查",
      thAidResult: "结果",
      thAidFlagged: "标记段落",
      aidVHuman: "很可能为人工撰写",
      aidVHumanCheck: (n) => `大部分为人工撰写，${n} 个段落需核查`,
      aidVPartsPossible: { written: "部分内容可能由 AI 撰写", polished: "部分内容可能经 AI 润色", any: "部分内容可能为 AI 文本" },
      aidVPartsLikely: { written: "部分内容很可能由 AI 撰写", polished: "部分内容很可能经 AI 润色", any: "部分内容很可能为 AI 文本" },
      aidVPossible: { written: "可能由 AI 撰写", polished: "可能经 AI 润色", any: "可能为 AI 文本" },
      aidVLikely: { written: "很可能由 AI 撰写", polished: "很可能经 AI 润色", any: "很可能为 AI 文本" },
      aidVNone: "英文文本不足，无法判断",
      aidLabelHuman: "很可能为人工",
      aidLabelPossible: "可能为 AI",
      aidLabelAiWritten: "很可能由 AI 撰写",
      aidLabelAiPolished: "很可能经 AI 润色",
      aidLabelAiUnclear: "很可能为 AI",
      aidLabelAiUnclearLong: "很可能为 AI，撰写或润色不明",
      aidFlaggedOf: (n, total) => `${n} / ${total}`,
      aidFlaggedLine: (n, total) => (n ? `${total} 个段落中有 ${n} 个被标记` : `${total} 个段落均未被标记`),
      aidRefsProblems: (n) => `${n} 个问题`,
      aidRefsFine: (v, total) => `已核实 ${v} / ${total}`,
      aidRefsNoneShort: "未找到",
      aidRefsChecking: "核查中...",
      aidRefsCheckingLong: (n) => `正在检索 ${n} 条参考文献。上方的 AI 检测结果已完成；参考文献较多时可能需要几分钟。`,
      aidRefsLink: "核查参考文献：",
      aidOutdated: "已过期",
      aidOutdatedTip: "该结果来自旧版检测器，可能与当前版本的判断不同。",
      aidOutdatedBanner: "该结果来自旧版检测器，可能与当前版本的判断不同。使用前请重新检测。",
      aidRerun: "重新检测",
      aidLimits: "AI 得分范围为 0 至 100：低于 50 很可能为人工，50 至 79 可能为 AI，80 及以上很可能为 AI。它不是百分比，也不是概率。轻度 AI 润色常被漏检，经 AI 翻译的人工文本有时会被标记，部分 AI 撰写的文本会被标为 AI 润色，少于 150 词的文本可靠性较低。",
      aidMetaLine: (words, scored) => `共 ${words} 词，其中 ${scored} 词已评分`,
      aidFlagsTitle: "需核查的段落",
      aidFlagsDesc: "按 AI 得分从高到低排列。点击可跳转至该段落。",
      aidWhyNote: "所列原因是检测器会作出反应的写作特征，只能解释部分得分，人工写作中也会出现。",
      aidWhyNone: "没有特别突出的单一特征，根据整体文风标记。",
      aidWhyCount: (n, usual) => `此处 ${n} 次，人工论文中${usual < 0.5 ? "少见" : `约 ${Math.round(usual)} 次`}`,
      aidWhyLetters: (v, usual) => `平均 ${v.toFixed(1)} 个字母，人工论文为 ${usual.toFixed(1)} 个`,
      aidWhyVaried: (v, usual) => `每 50 个词中有 ${Math.round(v * 50)} 个不重复，人工论文为 ${Math.round(usual * 50)} 个`,
      aidWhyEven: (v, usual) => `句子长度变化幅度为 ${Math.round(v * 100)}%，人工论文为 ${Math.round(usual * 100)}%`,
      aidWhy: { ai_words: "AI 工具偏爱的词语", ing_clause: "以“, ...ing”附加的从句", triads: "三项并列", this_noun: "“this / these”加名词", long_words: "长单词较多", varied_words: "用词重复少", linking: "连接词", em_dash: "破折号（—）", even_sentences: "句子长度相近" },
      aidFlagsNone: "没有段落被标记。",
      aidLegendPossible: "可能为 AI",
      aidLegendLikely: "很可能为 AI",
      aidChunkTipRaw: (raw) => `检测器原始得分 ${raw}`,
      aidShareBar: "占已评分文本的比例",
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
  const fmtNum = (n) => (n === null || n === undefined ? "—" : Number(n).toLocaleString("en-US"));
  const localTime = (d) => {
    const two = (n) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())} ${two(d.getHours())}:${two(d.getMinutes())}`;
  };
  const fmtDate = (s) => (s ? localTime(new Date(`${String(s).slice(0, 19).replace(" ", "T")}Z`)) : "—"); // stored in UTC

  const SECTION_KEYS = {
    abstract: "secAbstract", introduction: "secIntroduction", literature_review: "secLiteratureReview",
    methods: "secMethods", results: "secResults", discussion: "secDiscussion", conclusion: "secConclusion",
    body: "secBody", front_matter: "secFrontMatter", back_matter: "secBackMatter", references: "secReferences",
  };
  // Colour follows the band: human = blue, possibly AI = amber, likely AI = rose.
  const BAND_CHIP = { low: "chip-blue", moderate: "chip-amber", elevated: "chip-rose" };
  const LABEL_KEYS = {
    human: "aidLabelHuman", possible: "aidLabelPossible", ai_polished: "aidLabelAiPolished",
    ai_unclear: "aidLabelAiUnclear", ai_written: "aidLabelAiWritten",
  };
  const BAND_LABEL = { low: "human", moderate: "possible", elevated: "ai_unclear" };
  const VERDICT_KEYS = {
    parts_possible: "aidVPartsPossible", parts_likely: "aidVPartsLikely", possible: "aidVPossible", likely: "aidVLikely",
  };
  const FILTERS = {
    elevated: { band: "elevated" }, moderate: { band: "moderate" }, check: { verdict: "human_check" },
    human: { verdict: "human" }, citation: { reference_problems: "true" },
  };
  const STATUS_KEYS = { queued: "aidStatusQueued", running: "aidStatusRunning", failed: "aidStatusFailed", done: "aidStatusDone" };
  const REF_KEYS = { verified: "aidRefVerified", unverified: "aidRefUnverified", mismatch: "aidRefMismatch", unchecked: "aidRefUnchecked" };
  const REF_ORDER = { mismatch: 0, unverified: 1, unchecked: 2, verified: 3 };
  const UNSCORED_TYPES = new Set(["front_matter", "back_matter", "references"]);

  const st = {
    bound: false,
    files: [], // {file, error}: waiting to be sent, or refused by the server
    busy: false,
    batch: "",
    filter: "",
    page: 1,
    queueRequest: 0, // number of the latest list request: older answers are ignored
    pageSize: 12,
    openId: null,
    refFilter: "",
    detail: null,
    timer: null,
    selected: new Set(), // ticked analysis ids on the current page
    rows: new Map(), // id -> analysis, for the rows on screen
    bulkBusy: false,
  };

  const RETRY_MS = 5000; // after a lost connection
  const MIN_SCORED_WORDS = 50; // shorter passages are never scored
  const unscoredText = (s) => t(!UNSCORED_TYPES.has(s.section_type) && s.word_count < MIN_SCORED_WORDS ? "aidTooShort" : "aidNotScored");
  const sectionName = (s) => t(SECTION_KEYS[s.section_type] || "secBody");
  const labelOf = (c) => c.label || BAND_LABEL[c.band]; // results from before labels existed have only a band
  const labelText = (c) => (labelOf(c) ? t(LABEL_KEYS[labelOf(c)]) : t("aidNotScored"));
  const bandChip = (s, extra = "") =>
    `<span class="aid-chip ${BAND_CHIP[s.band] || "aid-chip-muted"} ${extra}">${esc(s.band ? t(LABEL_KEYS[BAND_LABEL[s.band]]) : t("aidNotScored"))}</span>`;
  function verdictText(a) {
    if (!a.overall_band) return t("aidVNone");
    if (!a.verdict) return t(LABEL_KEYS[BAND_LABEL[a.overall_band]]);
    if (a.verdict === "human") return t("aidVHuman");
    if (a.verdict === "human_check") return t("aidVHumanCheck", a.flagged_chunks);
    return t(VERDICT_KEYS[a.verdict])[a.verdict_type || "any"];
  }
  const statusChip = (s) =>
    `<span class="aid-chip ${s === "failed" ? "chip-rose" : "aid-chip-muted"}">${s === "running" || s === "queued" ? '<span class="aid-spin"></span>' : ""}${esc(t(STATUS_KEYS[s] || "aidStatusQueued"))}</span>`;
  const isActive = () => Boolean($("#panel-ai-detection")?.classList.contains("active"));

  // Server messages with fixed wording. Translated here, not by the online translator, so the references of a
  // manuscript are not sent to it.
  const SERVER_ZH = [
    [/; lookup failed: (.+)$/, "；检索失败：$1"],
    [/ \(books, proceedings and non-English sources are often not indexed\)/, "（图书、会议论文集和非英文文献常未被收录）"],
    [/^(DOI|arXiv:\S+) resolves to the cited work \((.+)\)$/, "$1 指向所引文献（$2）"],
    [/^(DOI|arXiv:\S+) resolves to a different work: /, "$1 指向另一篇文献："],
    [/^(DOI|arXiv:\S+) resolves, but the reference only partly matches its record/, "$1 有效，但该条参考文献与其记录仅部分相符"],
    [/^Found by title \((.+)\)$/, "按标题找到（$1）"],
    [/^This title exists, but by different authors and year \((.+)\)$/, "该标题存在，但作者和年份不同（$1）"],
    [/^Not found in /, "未在以下数据库中找到："],
    [/^Could not check the DOI/, "无法核查该 DOI"],
    [/^DOI is registered \(not indexed by (.+)\); found by title \((.+)\)$/, "DOI 已注册（$1 未收录）；按标题找到（$2）"],
    [/^DOI is registered at doi\.org but not indexed by /, "DOI 已在 doi.org 注册，但以下数据库未收录："],
    [/^DOI (\S+) is not registered; the cited work is (.+) \(probably a typo in the DOI\)$/, "DOI $1 未注册；所引文献的 DOI 为 $2（可能是 DOI 笔误）"],
    [/^DOI (\S+) is not registered; the cited work's real DOI is different$/, "DOI $1 未注册，与所引文献的真实 DOI 不同"],
    [/^DOI (\S+) is not registered; the cited work's real DOI is (.+)$/, "DOI $1 未注册；所引文献的真实 DOI 为 $2"],
    [/^DOI (\S+) is not registered at doi\.org and the title was not found/, "DOI $1 未在 doi.org 注册，且未找到该标题"],
    [/^DOI (\S+) is not registered at doi\.org/, "DOI $1 未在 doi.org 注册"],
    [/^Not checked: over the limit of (\d+) references$/, "未检查：超出 $1 条参考文献的上限"],
    [/^Not checked: citation lookups are switched off on this server$/, "未检查：本服务器已关闭参考文献检索"],
    [/^Not checked: the citation check failed for this analysis.*$/, "未检查：本次参考文献核查失败（见提示）；重新检测即可重试"],
    [/^This PDF is password-protected\..*$/, "该 PDF 有密码保护。请另存为无密码的副本后重新上传。"],
    [/^This PDF is damaged.*$/, "该 PDF 已损坏，无法打开。请重新导出后上传新文件。"],
    [/^The stored file is no longer available.*$/, "原文件已不再保存，请重新上传稿件。"],
    [/^Something went wrong during this check\..*$/, "本次检测出错。请重新检测；如再次失败，详情见服务器日志。"],
    [/^This manuscript is already being analysed\.$/, "该稿件正在检测中。"],
  ];
  const fixedZh = (text) => SERVER_ZH.reduce((out, [pattern, zh]) => out.replace(pattern, zh), text);
  function dyn(text) {
    if (!text || window.I18N.lang === "en") return text || "";
    const fixed = fixedZh(text);
    return fixed === text ? window.I18N.dyn(text) : fixed;
  }

  async function api(path, opts) {
    const resp = await fetch(`${API}${path}`, opts);
    const body = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      const detail = body && body.detail;
      const err = new Error(typeof detail === "string" ? detail : detail ? JSON.stringify(detail) : resp.statusText);
      err.status = resp.status;
      throw err;
    }
    return body;
  }

  function stopTimer() {
    if (st.timer) clearTimeout(st.timer);
    st.timer = null;
  }

  // While another tab is open it waits instead of fetching, so the page catches up when the editor comes back.
  function schedule(fn, ms) {
    stopTimer();
    st.timer = setTimeout(() => {
      st.timer = null;
      if (isActive()) fn();
      else schedule(fn, ms);
    }, ms);
  }

  // Server-side warnings are English; in Chinese mode run them through the dashboard's cached translator.
  async function translateDynamic(texts) {
    const unknown = texts.filter((text) => fixedZh(text) === text);
    if (window.I18N.lang === "en" || !unknown.length) return;
    try {
      await window.I18N.translateTexts(unknown);
    } catch (_err) {
      /* keep English */
    }
  }

  // ==================== HOME: input, batches, list ====================
  async function showHome() {
    st.openId = null;
    st.detail = null;
    $("#aid-home").hidden = false;
    $("#aid-detail").hidden = true;
    renderFiles();
    await refreshHome();
  }

  const refreshHome = () => Promise.all([loadHealth(), loadBatches(), loadQueue()]);

  async function loadHealth() {
    const el = $("#aid-health");
    try {
      const h = await api("/health/models");
      const typed = h.detectors.find((d) => d.name === "ai_type")?.available;
      const line = h.calibrated ? t("aidHealthBaseline", h.baseline_version) : t("aidHealthProvisional");
      el.textContent = typed ? line : `${line} · ${t("aidHealthNoType")}`;
      el.classList.toggle("warn", !h.calibrated);
      el.dataset.tip = h.detectors
        .map((d) => `${d.name}: ${d.available ? d.version : `${t("aidDetectorOff")} (${d.reason})`}`)
        .concat(`${h.profile} · ${h.device}`)
        .join("\n");
    } catch (err) {
      el.textContent = `${t("aidHealthError")}: ${err.message}`;
      el.classList.add("warn");
    }
  }

  async function loadBatches() {
    const sel = $("#aid-batch-filter");
    let batches;
    try {
      batches = await api("/batches");
    } catch (_err) {
      return; // the list still works without the batch filter
    }
    if (st.batch && !batches.some((b) => b.name === st.batch)) st.batch = "";
    sel.hidden = !batches.length;
    sel.setAttribute("aria-label", t("aidBatchName"));
    sel.innerHTML = [`<option value="">${esc(t("aidBatchAll"))}</option>`]
      .concat(batches.map((b) => `<option value="${esc(b.name)}">${esc(t("aidBatchOption", b.name, b.finished, b.total))}</option>`))
      .join("");
    sel.value = st.batch;
  }

  const rerunButton = (id) => `<button type="button" class="btn btn-secondary btn-sm" data-rerun="${id}">${esc(t("aidRerun"))}</button>`;
  const manuscriptName = (a) => a.title || a.filename || t("aidPastedText");
  // Running analyses cannot be deleted (the server refuses): the button appears once the check has finished.
  const deleteButton = (a) =>
    a.status === "running"
      ? ""
      : `<button type="button" class="btn btn-danger-ghost btn-sm" data-delete="${a.id}" data-name="${esc(manuscriptName(a))}"
          aria-label="${esc(t("aidDeleteNamed", manuscriptName(a)))}">${esc(t("aidDelete"))}</button>`;

  function refsText(a) {
    const cc = a.citation_counts || {};
    if (!a.reference_count) return t("aidRefsNoneShort");
    if (a.refs_pending) return t("aidRefsChecking");
    if (cc.mismatch) return t("aidRefsProblems", cc.mismatch);
    return cc.unchecked === a.reference_count ? t("aidRefUnchecked") : t("aidRefsFine", cc.verified ?? 0, a.reference_count);
  }

  async function loadQueue() {
    st.queueRequest += 1;
    const request = st.queueRequest;
    const superseded = () => st.openId || request !== st.queueRequest; // a newer filter, page or an open report
    const params = new URLSearchParams({ page: String(st.page), page_size: String(st.pageSize) });
    Object.entries(FILTERS[st.filter] || {}).forEach(([k, v]) => params.set(k, v));
    if (st.batch) params.set("batch", st.batch);
    const tbody = $("#aid-queue-table tbody");
    let data;
    try {
      data = await api(`/analyses?${params}`);
    } catch (err) {
      if (superseded()) return;
      tbody.innerHTML = `<tr><td colspan="6" class="aid-empty">${esc(t("aidHealthError"))}: ${esc(err.message)}. ${esc(t("aidRetrying"))}</td></tr>`;
      schedule(refreshHome, RETRY_MS);
      return;
    }
    if (superseded()) return;
    const pages = Math.max(1, Math.ceil(data.total / st.pageSize));
    if (st.page > pages) {
      st.page = pages;
      return loadQueue();
    }
    // Ticks apply to the rows on screen: a new page or filter, or a row that started running, drops them.
    st.rows = new Map(data.items.map((a) => [a.id, a]));
    st.selected = new Set([...st.selected].filter((id) => st.rows.has(id) && selectable(st.rows.get(id))));
    tbody.innerHTML = data.items.length
      ? data.items
          .map((a) => {
            const done = a.status === "done";
            const result = done
              ? `<span class="aid-chip ${a.outdated ? "aid-chip-muted" : BAND_CHIP[a.overall_band] || "aid-chip-muted"}">${esc(verdictText(a))}</span>`
              : statusChip(a.status);
            const old = done && a.outdated ? `<span class="aid-outdated" data-tip="${esc(t("aidOutdatedTip"))}">${esc(t("aidOutdated"))}</span>` : "";
            const problems = done && (a.citation_counts || {}).mismatch;
            const ticked = st.selected.has(a.id);
            return `<tr class="clickable${ticked ? " row-selected" : ""}" data-id="${a.id}">
              <td class="aid-check"><input type="checkbox" data-select="${a.id}" ${ticked ? "checked" : ""}
                ${selectable(a) ? "" : "disabled"} aria-label="${esc(t("aidSelectRow", manuscriptName(a)))}" /></td>
              <td><button type="button" class="aid-file">${esc(manuscriptName(a))}</button>
                ${a.batch && !st.batch ? `<div class="aid-muted aid-small">${esc(a.batch)}</div>` : ""}</td>
              <td><div class="aid-result">${result}${old}</div></td>
              <td class="num">${done && a.scored_chunks ? esc(t("aidFlaggedOf", a.flagged_chunks, a.scored_chunks)) : "—"}</td>
              <td>${done ? `<span class="${problems ? `aid-chip ${a.citation_flag ? "chip-rose" : "chip-amber"}` : "aid-muted"}">${esc(refsText(a))}</span>` : "—"}</td>
              <td class="aid-muted">${esc(fmtDate(a.updated_at || a.created_at))}</td>
            </tr>`;
          })
          .join("")
      : `<tr><td colspan="6" class="aid-empty">${esc(t(st.filter || st.batch ? "aidQueueEmptyFilter" : "aidQueueEmpty"))}</td></tr>`;
    $("#aid-page-info").textContent = t("aidPageInfo", st.page, pages, fmtNum(data.total));
    $("#aid-prev").disabled = st.page <= 1;
    $("#aid-next").disabled = st.page >= pages;
    renderBulk();
    // Keep the queue live while anything is still being analysed.
    if (data.items.some((a) => a.status === "queued" || a.status === "running" || a.refs_pending)) {
      schedule(() => Promise.all([loadQueue(), loadBatches()]), 3000);
    }
  }

  const rerun = (id) => api(`/analyses/${id}/rerun`, { method: "POST" });
  const selectable = (a) => a.status !== "running"; // a running check can be neither re-run nor deleted

  function renderBulk(message = null) {
    if (message !== null) $("#aid-bulk-msg").textContent = message;
    const n = st.selected.size;
    const msg = $("#aid-bulk-msg").textContent;
    $("#aid-bulk").hidden = !n && !msg;
    $("#aid-bulk-count").textContent = n ? t("aidSelected", n) : "";
    ["#aid-bulk-rerun", "#aid-bulk-delete", "#aid-bulk-clear"].forEach((sel) => {
      $(sel).hidden = !n;
      $(sel).disabled = st.bulkBusy;
    });
    const boxes = $$("#aid-queue-table tbody [data-select]:not(:disabled)");
    const all = $("#aid-select-all");
    all.setAttribute("aria-label", t("aidSelectAll"));
    all.disabled = !boxes.length;
    all.checked = boxes.length > 0 && boxes.every((b) => b.checked);
    all.indeterminate = !all.checked && boxes.some((b) => b.checked);
  }

  function tick(id, on) {
    if (on) st.selected.add(id);
    else st.selected.delete(id);
    const box = $(`#aid-queue-table tbody [data-select="${id}"]`);
    if (box) {
      box.checked = on;
      box.closest("tr").classList.toggle("row-selected", on);
    }
  }

  // One request per manuscript, so one the server refuses (e.g. it just started running) does not stop the rest.
  async function bulk(action) {
    const ids = [...st.selected];
    if (!ids.length || st.bulkBusy) return;
    if (action === "delete") {
      const ask = ids.length === 1 ? t("aidDeleteConfirm", manuscriptName(st.rows.get(ids[0]))) : t("aidDeleteConfirmMany", ids.length);
      if (!window.confirm(ask)) return;
    }
    st.bulkBusy = true;
    renderBulk("");
    let ok = 0;
    for (const id of ids) {
      try {
        await (action === "delete" ? api(`/analyses/${id}`, { method: "DELETE" }) : rerun(id));
        ok += 1;
      } catch (_err) {
        /* counted as skipped below */
      }
    }
    st.bulkBusy = false;
    st.selected.clear();
    renderBulk(t(action === "delete" ? "aidBulkDeleted" : "aidBulkRerun", ok, ids.length - ok));
    await Promise.all([loadBatches(), loadQueue()]);
  }

  // Asks first; true once the manuscript is gone. Errors are left to the caller to show.
  async function deleteAnalysis(btn) {
    if (!window.confirm(t("aidDeleteConfirm", btn.dataset.name))) return false;
    btn.disabled = true;
    try {
      await api(`/analyses/${btn.dataset.delete}`, { method: "DELETE" });
      return true;
    } catch (err) {
      btn.disabled = false;
      throw err;
    }
  }

  function setMessage(text, isError = false) {
    const msg = $("#aid-form-msg");
    msg.textContent = text;
    msg.classList.toggle("error", isError);
  }

  function addFiles(list) {
    st.files = st.files.filter((f) => !f.error).concat(Array.from(list, (file) => ({ file, error: "" })));
    setMessage("");
    renderFiles();
  }

  function renderFiles() {
    const waiting = st.files.filter((f) => !f.error);
    const list = $("#aid-files");
    list.hidden = !st.files.length;
    list.innerHTML = st.files
      .map(
        (f, i) => `<li class="${f.error ? "error" : ""}"><span class="aid-files-name">${esc(f.file.name)}</span>
          <span class="aid-muted">${f.error ? `${esc(t("aidFileRejected"))}: ${esc(dyn(f.error))}` : `${fmtNum(Math.ceil(f.file.size / 1024))} KB`}</span>
          <button type="button" data-remove="${i}" aria-label="${esc(`${t("aidFileRemove")}: ${f.file.name}`)}">×</button></li>`,
      )
      .join("");
    const text = $("#aid-text");
    text.disabled = waiting.length > 0;
    text.title = waiting.length ? t("aidTextUnused") : "";
    const batch = $("#aid-batch");
    $("#aid-batch-field").hidden = waiting.length < 2;
    if (waiting.length < 2) batch.value = "";
    else if (!batch.value) batch.value = t("aidBatchDefault", localTime(new Date()));
  }

  // Files go up one by one, so a file the server refuses does not stop the rest of the batch.
  async function sendFiles(files, batch) {
    const ids = [];
    for (const [i, f] of files.entries()) {
      setMessage(t("aidUploading", i + 1, files.length));
      const fd = new FormData();
      fd.append("file", f.file);
      if (batch) fd.append("batch", batch);
      try {
        ids.push((await api("/analyses", { method: "POST", body: fd })).id);
      } catch (err) {
        f.error = err.message;
      }
    }
    st.files = files.filter((f) => f.error);
    await translateDynamic(st.files.map((f) => f.error));
    renderFiles();
    return ids;
  }

  async function submit(ev) {
    ev.preventDefault();
    if (st.busy) return;
    const files = st.files.filter((f) => !f.error);
    const text = $("#aid-text").value;
    if (!files.length && !text.trim()) {
      setMessage(t("aidNeedInput"), true);
      return;
    }
    const btn = $("#aid-submit");
    st.busy = btn.disabled = true;
    try {
      if (files.length > 1) {
        const batch = $("#aid-batch").value.trim() || t("aidBatchDefault", localTime(new Date()));
        const ids = await sendFiles(files, batch);
        setMessage(t("aidBatchQueued", ids.length, st.files.length), !ids.length);
        if (ids.length) {
          st.batch = batch;
          setFilter("");
          await Promise.all([loadBatches(), loadQueue()]);
        }
      } else if (files.length) {
        const ids = await sendFiles(files, "");
        setMessage("");
        if (ids.length) await openNew(ids[0]);
      } else {
        setMessage(t("aidUploading", 1, 1));
        const fd = new FormData();
        fd.append("text", text);
        const created = await api("/analyses", { method: "POST", body: fd });
        $("#aid-text").value = "";
        setMessage("");
        await openNew(created.id);
      }
    } catch (err) {
      setMessage(err.message, true);
    } finally {
      st.busy = btn.disabled = false;
    }
  }

  function setFilter(filter) {
    st.filter = filter;
    st.page = 1;
    $$("#aid-queue-filter .seg-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.filter === filter);
      b.setAttribute("aria-pressed", String(b.dataset.filter === filter));
    });
  }

  // Back must lead to a list that includes the new manuscript.
  function openNew(id) {
    st.batch = "";
    setFilter("");
    return openAnalysis(id);
  }

  // ==================== DETAIL: one analysis ====================
  async function openAnalysis(id) {
    stopTimer();
    st.openId = id;
    st.detail = null;
    st.refFilter = "";
    $("#aid-detail-actions").innerHTML = "";
    $("#aid-detail-body").innerHTML = `<div class="card card-elevated aid-empty" role="status"><span class="aid-spin"></span> ${esc(t("aidLoading"))}</div>`;
    $("#aid-home").hidden = true;
    $("#aid-detail").hidden = false;
    $("#aid-back").focus({ preventScroll: true }); // the clicked row is gone
    window.scrollTo({ top: 0, behavior: "smooth" });
    await showDetail(id);
  }

  // Outdated and failed results have their Re-run button next to the message that asks for it.
  function renderActions(a) {
    const again = a.status === "done" && !a.outdated && !a.text_purged;
    $("#aid-detail-actions").innerHTML = (again ? rerunButton(a.id) : "") + deleteButton(a);
  }

  async function rerunOpen(btn) {
    const id = Number(btn.dataset.rerun);
    btn.parentElement.querySelector(".aid-form-msg")?.remove();
    btn.disabled = true;
    try {
      await rerun(id);
    } catch (err) {
      await translateDynamic([err.message]);
      btn.insertAdjacentHTML("afterend", `<span class="aid-form-msg error">${esc(dyn(err.message))}</span>`);
      btn.disabled = false;
      return;
    }
    if (st.openId !== id) return;
    st.detail = null;
    await showDetail(id);
  }

  async function showDetail(id) {
    const root = $("#aid-detail-body");
    let a;
    try {
      a = await api(`/analyses/${id}`);
    } catch (err) {
      if (st.openId !== id) return;
      const refused = err.status >= 400 && err.status < 500; // e.g. deleted meanwhile: asking again will not help
      root.innerHTML = `<div class="card card-elevated"><div class="aid-banner rose">${esc(t("aidLoadError"))} ${esc(err.message)}${refused ? "" : `. ${esc(t("aidRetrying"))}`}</div></div>`;
      if (!refused) schedule(() => showDetail(id), RETRY_MS);
      return;
    }
    if (st.openId !== id) return;
    renderActions(a);
    if (a.status === "queued" || a.status === "running") {
      root.innerHTML = `
        <div class="card card-elevated aid-progress">
          <div class="aid-progress-head"><span class="aid-spin lg"></span>
            <div><h2 class="card-title">${esc(t("aidProgressTitle", a.id))} · ${esc(a.filename || t("aidPastedText"))}</h2>
            <p class="card-desc">${esc(t(a.status === "queued" ? "aidProgressQueued" : "aidProgressRunning"))}</p></div>
          </div>
          <div class="aid-progress-track"><div class="aid-progress-bar"></div></div>
        </div>`;
      schedule(() => showDetail(id), 1000);
      return;
    }
    if (a.status === "failed") {
      await translateDynamic([a.error_message || ""]);
      if (st.openId !== id) return;
      root.innerHTML = `
        <div class="card card-elevated">
          <div class="card-header"><div><h2 class="card-title">${esc(a.filename || t("aidPastedText"))}</h2></div>${statusChip("failed")}</div>
          <div class="aid-banner rose"><strong>${esc(t("aidFailedTitle"))}</strong><br />${esc(dyn(a.error_message || ""))}</div>
          <div class="aid-actions">${rerunButton(a.id)}</div>
        </div>`;
      return;
    }
    st.detail = a;
    const warnings = [...(a.warnings || []), ...a.sections.flatMap((s) => s.warnings || [])];
    await translateDynamic(warnings);
    if (st.openId !== id) return;
    renderDetail(a);
    if (a.refs_pending) schedule(() => refreshReferences(id), 3000);
  }

  // The AI result is shown at once; the reference lookups finish later and only their parts of the page change.
  async function refreshReferences(id) {
    const a = await api(`/analyses/${id}`).catch(() => null);
    if (st.openId !== id || !st.detail) return;
    if (!a || a.refs_pending) return schedule(() => refreshReferences(id), 3000);
    st.detail = a;
    $("#aid-refs-link").outerHTML = refsLink(a);
    $("#aid-refs-card").innerHTML = renderReferences(a);
    bindRefFilter();
  }

  function refsLink(a) {
    if (!a.reference_count) return "";
    const bad = (a.citation_counts || {}).mismatch ? "bad" : "";
    return `<button type="button" class="aid-refs-link" id="aid-refs-link" data-target="aid-refs-card">${a.refs_pending ? '<span class="aid-spin"></span> ' : ""}${esc(t("aidRefsLink"))} <strong class="${bad}">${esc(refsText(a))}</strong></button>`;
  }

  // Share of the scored words per label, always in the same order from human to AI-written.
  function shareBar(a) {
    const shares = Object.keys(LABEL_KEYS)
      .map((k) => [k, (a.label_shares || {})[k] || 0])
      .filter(([, v]) => v > 0);
    if (!shares.length) return "";
    const pct = (v) => (v < 0.01 ? "<1%" : `${Math.round(v * 100)}%`);
    const name = (k) => t(k === "ai_unclear" ? "aidLabelAiUnclearLong" : LABEL_KEYS[k]);
    const spoken = shares.map(([k, v]) => `${name(k)} ${pct(v)}`).join(", ");
    return `<div class="aid-share">
      <div class="aid-share-bar" role="img" aria-label="${esc(`${t("aidShareBar")}: ${spoken}`)}">
        ${shares.map(([k, v]) => `<i class="lab-${k}" style="flex-grow:${v}" data-tip="${esc(`${name(k)} · ${pct(v)}`)}"></i>`).join("")}</div>
      <div class="aid-share-key"><span class="aid-muted">${esc(t("aidShareBar"))}</span>
        ${shares.map(([k, v]) => `<span><i class="lab-${k}"></i>${esc(name(k))} <strong>${esc(pct(v))}</strong></span>`).join("")}</div>
    </div>`;
  }

  // Why a passage was flagged. Nothing for results from before reasons existed (reasons: null).
  function renderReasons(c, s) {
    if (!c.reasons) return "";
    if (!c.reasons.length) return `<p class="aid-why aid-muted">${esc(t("aidWhyNone"))}</p>`;
    return `<ul class="aid-why">${c.reasons
      .map((r) => {
        const fact = t({ long_words: "aidWhyLetters", varied_words: "aidWhyVaried", even_sentences: "aidWhyEven" }[r.key] || "aidWhyCount", r.value, r.usual);
        const phrases = s.text ? [...new Set(r.spans.map(([from, to]) => s.text.slice(from, to).replace(/\s+/g, " ")))].slice(0, 3) : [];
        return `<li><strong>${esc(t("aidWhy")[r.key] || r.key)}</strong>: ${esc(fact)}${phrases.length ? `<q>${phrases.map(esc).join("</q><q>")}</q>` : ""}</li>`;
      })
      .join("")}</ul>`;
  }

  function renderFlags(a) {
    const flags = a.sections
      .flatMap((s) => (s.chunks || []).filter((c) => c.band && c.band !== "low").map((c) => ({ c, s })))
      .sort((x, y) => (y.c.ai_score ?? y.c.fused_score) - (x.c.ai_score ?? x.c.fused_score));
    if (!flags.length) return `<div class="aid-empty">${esc(t("aidFlagsNone"))}</div>`;
    return `<ol class="aid-flags">${flags
      .map(
        ({ c, s }) => `<li><button type="button" data-target="aid-chunk-${c.id}">
          <span class="aid-flag-score ${c.band}">${c.ai_score ?? "—"}</span>
          <span><strong>${esc(labelText(c))}</strong><span class="aid-muted aid-small">${esc(s.heading || sectionName(s))} · ${esc(t("aidWords", fmtNum(c.word_count)))}</span></span>
        </button>${renderReasons(c, s)}</li>`,
      )
      .join("")}</ol>${flags.some(({ c }) => c.reasons?.length) ? `<p class="aid-note">${esc(t("aidWhyNote"))}</p>` : ""}`;
  }

  function renderDetail(a) {
    const scoredSections = a.sections.filter((s) => !UNSCORED_TYPES.has(s.section_type));
    $("#aid-detail-body").innerHTML = `
      <div class="card card-elevated aid-summary band-${a.overall_band || "none"}">
        <div class="aid-summary-top">
          <div>
            <p class="aid-summary-file">${esc(a.title || a.filename || t("aidPastedText"))}</p>
            <h2 class="aid-verdict">${esc(verdictText(a))}</h2>
            <p class="card-desc">${a.scored_chunks ? `${esc(t("aidFlaggedLine", a.flagged_chunks, a.scored_chunks))} · ` : ""}${esc(t("aidMetaLine", fmtNum(a.word_count), fmtNum(a.scored_word_count)))}</p>
          </div>
          ${refsLink(a)}
        </div>
        ${a.outdated ? `<div class="aid-banner amber aid-banner-row"><span>${esc(t("aidOutdatedBanner"))}</span>${rerunButton(a.id)}</div>` : ""}
        ${shareBar(a)}
        <div class="aid-banner info">${esc(t("aidCaveat"))}</div>
        ${(a.warnings || []).map((w) => `<div class="aid-banner amber">${esc(dyn(w))}</div>`).join("")}
        <p class="aid-note">${esc(t("aidLimits"))}</p>
      </div>

      <div class="aid-report">
        <div class="card card-elevated aid-side">
          <h2 class="card-title">${esc(t("aidFlagsTitle"))}</h2>
          <p class="card-desc">${esc(t("aidFlagsDesc"))}</p>
          ${renderFlags(a)}
        </div>
        <div class="card card-elevated aid-main">
          <div class="card-header"><div><h2 class="card-title">${esc(t("aidDocTitle"))}</h2>
            <p class="card-desc">${esc(t("aidDocDesc"))}</p></div>
            <div class="aid-legend"><span><i class="sw moderate"></i>${esc(t("aidLegendPossible"))}</span>
              <span><i class="sw elevated"></i>${esc(t("aidLegendLikely"))}</span>
              <span><i class="sw unscored"></i>${esc(t("aidLegendUnscored"))}</span></div>
          </div>
          ${a.text_purged ? `<div class="aid-banner amber">${esc(t("aidTextPurged"))}</div>` : ""}
          <div class="aid-doc">${a.sections
            .filter((s) => s.section_type !== "references")
            .map((s) => {
              const unscored = UNSCORED_TYPES.has(s.section_type);
              const title = `${esc(s.heading || sectionName(s))}
                ${s.scored ? "" : `<span class="aid-chip aid-chip-muted aid-chip-xs">${esc(unscoredText(s))}</span>`}`;
              const warns = (s.warnings || []).map((w) => `<div class="aid-sec-warn">${esc(dyn(w))}</div>`).join("");
              // Front and back matter are never scored: folded away so the scored text comes first.
              if (unscored) {
                return `<details class="aid-sec aid-sec-fold" id="aid-sec-${s.id}">
                  <summary class="aid-sec-title">${title} <span class="aid-muted aid-small">${esc(t("aidWords", fmtNum(s.word_count)))}</span></summary>
                  ${warns}<div class="aid-sec-text dim">${renderSectionText(s)}</div></details>`;
              }
              return `<section class="aid-sec" id="aid-sec-${s.id}"><h3 class="aid-sec-title">${title}</h3>${warns}
                <div class="aid-sec-text">${renderSectionText(s)}</div></section>`;
            })
            .join("")}</div>
        </div>
      </div>

      ${
        scoredSections.length
          ? `<details class="card card-elevated aid-sections">
        <summary><span class="card-title">${esc(t("aidHeatmapTitle"))}</span></summary>
        <p class="card-desc">${esc(t("aidHeatmapDesc"))}</p>
        <div class="aid-heatmap">${scoredSections
          .map(
            (s) => `<button type="button" class="aid-cell band-${s.band || "none"}" data-target="aid-sec-${s.id}">
              <span class="aid-cell-name">${esc(s.heading || sectionName(s))}</span>
              <span class="aid-cell-score">${s.ai_score ?? "—"} ${s.scored ? bandChip(s, "aid-chip-xs") : `<span class="aid-chip aid-chip-muted aid-chip-xs">${esc(unscoredText(s))}</span>`}</span>
              <span class="aid-cell-sub">${esc(t("aidWords", fmtNum(s.word_count)))}</span>
            </button>`,
          )
          .join("")}</div>
      </details>`
          : ""
      }

      <div class="card card-elevated" id="aid-refs-card">${renderReferences(a)}</div>`;
    bindRefFilter();
  }

  function jumpTo(id) {
    const el = document.getElementById(id);
    if (!el) return;
    el.scrollIntoView({ behavior: "smooth", block: "start" });
    $$(".aid-chunk.target").forEach((x) => x.classList.remove("target"));
    if (el.classList.contains("aid-chunk")) el.classList.add("target");
  }

  function chunkTip(c) {
    if (!c.scored || !c.band) return t("aidChunkTipUnscored", c.word_count);
    const label = labelOf(c) === "ai_unclear" ? t("aidLabelAiUnclearLong") : labelText(c);
    return `${t("aidChunkTip", c.ai_score ?? "—", label, c.word_count)}\n${t("aidChunkTipRaw", fmtScore(c.fused_score))}`;
  }

  // Every passage shows its score; flagged ones also say what they are likely to be.
  function badgeText(c) {
    if (!c.scored || !c.band) return "—";
    if (c.ai_score == null) return labelText(c); // older result: no comparable score
    return c.band === "low" ? String(c.ai_score) : `${c.ai_score} · ${labelText(c)}`;
  }

  function renderSectionText(s) {
    const text = s.text || "";
    if (!s.chunks || !s.chunks.length) return esc(text);
    let out = "";
    let pos = 0;
    for (const c of s.chunks) {
      if (c.start_char > pos) out += esc(text.slice(pos, c.start_char));
      const cls = c.scored && c.band ? c.band : "unscored";
      out += `<span class="aid-chunk ${cls}" id="aid-chunk-${c.id}"><span class="aid-badge ${cls}" data-tip="${esc(chunkTip(c))}">${esc(badgeText(c))}</span>${esc(text.slice(c.start_char, c.end_char))}</span>`;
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
        ${["", "mismatch", "unverified", "verified", "unchecked"]
          .map((f) => {
            const n = f ? cites.filter((c) => c.status === f).length : cites.length;
            if (f === "unchecked" && (!n || a.refs_pending)) return "";
            return `<button type="button" class="seg-btn ${st.refFilter === f ? "active" : ""}" aria-pressed="${st.refFilter === f}" data-ref="${f}">${esc(f ? t(REF_KEYS[f]) : t("aidFilterAll"))} · ${n}</button>`;
          })
          .join("")}</div>`
          : ""
      }</div>`;
    if (!cites.length) return `${header}<div class="aid-empty">${esc(t("aidRefsNone"))}</div>`;
    if (a.refs_pending) return `${header}<div class="aid-empty"><span class="aid-spin"></span> ${esc(t("aidRefsCheckingLong", cites.length))}</div>`;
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
              <td>${esc(c.raw_text)}${c.reason ? `<div class="aid-ref-reason">${esc(dyn(c.reason))}</div>` : c.status === "unchecked" ? `<div class="aid-ref-reason">${esc(t("aidRefUncheckedOld"))}</div>` : ""}${c.status !== "verified" ? record(c.matched) : ""}</td>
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
        $("#aid-ref-filter .active")?.focus();
      }),
    );
  }

  // ==================== Wiring ====================
  function bindOnce() {
    if (st.bound) return;
    st.bound = true;
    setFilter(st.filter);

    $("#aid-file").addEventListener("change", (e) => {
      addFiles(e.target.files);
      e.target.value = ""; // choosing the same file again must fire "change"
    });
    $("#aid-files").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-remove]");
      if (!btn || st.busy) return;
      st.files.splice(Number(btn.dataset.remove), 1);
      renderFiles();
    });
    const drop = $("#aid-drop");
    ["dragenter", "dragover"].forEach((ev) =>
      drop.addEventListener(ev, (e) => {
        e.preventDefault();
        drop.classList.add("dragging");
      }),
    );
    drop.addEventListener("dragleave", (e) => {
      if (!drop.contains(e.relatedTarget)) drop.classList.remove("dragging");
    });
    drop.addEventListener("drop", (e) => {
      e.preventDefault();
      drop.classList.remove("dragging");
      if (e.dataTransfer.files.length && !st.busy) addFiles(e.dataTransfer.files);
    });
    $("#aid-form").addEventListener("submit", submit);

    $$("#aid-queue-filter .seg-btn").forEach((b) =>
      b.addEventListener("click", () => {
        setFilter(b.dataset.filter);
        loadQueue();
      }),
    );
    $("#aid-batch-filter").addEventListener("change", (e) => {
      st.batch = e.target.value;
      st.page = 1;
      loadQueue();
    });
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
      const cell = e.target.closest(".aid-check");
      if (cell) {
        // the whole cell toggles, not just the small box; never opens the report
        const box = cell.querySelector("[data-select]");
        if (box && e.target !== box && !box.disabled) tick(Number(box.dataset.select), !box.checked);
        else if (box && e.target === box) tick(Number(box.dataset.select), box.checked);
        renderBulk("");
        return;
      }
      const row = e.target.closest("tr[data-id]");
      if (row) openAnalysis(Number(row.dataset.id));
    });
    $("#aid-detail").addEventListener("click", (e) => {
      const again = e.target.closest("[data-rerun]");
      if (again) {
        rerunOpen(again);
        return;
      }
      const jump = e.target.closest("[data-target]");
      if (jump) jumpTo(jump.dataset.target);
    });
    $("#aid-select-all").addEventListener("change", (e) => {
      $$("#aid-queue-table tbody [data-select]:not(:disabled)").forEach((b) => tick(Number(b.dataset.select), e.target.checked));
      renderBulk("");
    });
    $("#aid-bulk-rerun").addEventListener("click", () => bulk("rerun"));
    $("#aid-bulk-delete").addEventListener("click", () => bulk("delete"));
    $("#aid-bulk-clear").addEventListener("click", () => {
      [...st.selected].forEach((id) => tick(id, false));
      renderBulk("");
    });
    $("#aid-back").addEventListener("click", async () => {
      const id = st.openId;
      stopTimer();
      await showHome();
      $(`#aid-queue-table tr[data-id="${id}"] .aid-file`)?.focus();
    });
    $("#aid-detail-actions").addEventListener("click", async (e) => {
      const del = e.target.closest("[data-delete]");
      if (!del) return;
      $("#aid-detail-actions .aid-form-msg")?.remove();
      try {
        if (!(await deleteAnalysis(del))) return;
        stopTimer();
        await showHome();
      } catch (err) {
        await translateDynamic([err.message]);
        del.insertAdjacentHTML("beforebegin", `<span class="aid-form-msg error">${esc(dyn(err.message))}</span>`);
      }
    });
  }

  // Called by app.js whenever the view is shown or must re-render (theme / language change).
  async function load() {
    bindOnce();
    stopTimer();
    if (st.openId) {
      const a = st.detail;
      if (a && a.id === st.openId) {
        await translateDynamic([...(a.warnings || []), ...a.sections.flatMap((s) => s.warnings || [])]);
        if (st.detail !== a) return; // the user went back meanwhile
        renderActions(a);
        renderDetail(a);
        if (a.refs_pending) schedule(() => refreshReferences(a.id), 3000);
      } else await showDetail(st.openId);
    } else await showHome();
  }

  window.AIDetection = { load, open: openAnalysis };
})();
